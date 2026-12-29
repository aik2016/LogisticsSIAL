"""Read NUPCO shipment evidence without treating a repeated upload as new stock demand."""
import json
import re
from datetime import datetime
from fastapi import HTTPException
from batch_dates import day, valid_pair


PENDING_STATUSES = {"creation pending", "approval pending"}


def status_key(source):
    return " ".join((source.get("status") or "").casefold().split())


def status_issue(source, config):
    status = status_key(source)
    if source.get("conflicting_statuses"):
        return "statusConflict"
    if status in PENDING_STATUSES:
        return None if config["pendingAsn"] else "pendingDisabled"
    if status != "approved":
        return "approvalMissing"


def booking_review(source, config, confirmed):
    issue = status_issue(source, config)
    if issue == "pendingDisabled":
        return "Review pending ASN settings with the administrator"
    if issue == "statusConflict":
        return "Review conflicting ASN statuses in the original document"
    if issue:
        return "Review ASN status: " + (source.get("status") or "unreadable")
    if not confirmed and status_key(source) in PENDING_STATUSES:
        return "Review pending ASN in Upload Center to approve and reserve stock"


def batch_review(batch, lot, years, delivery):
    mfg, expiry = day(lot["manufactured"]), day(lot["expires"])
    if not valid_pair(mfg, expiry, years):
        return f"Review ASN dates for {lot['batch']}. Shelf life is {years} years minus one day."
    if delivery and expiry < delivery:
        return "Review batch expiry before delivery: " + lot["batch"]
    if ((batch["mfg_date"] and day(batch["mfg_date"]) != mfg)
            or (batch["expiry_date"] and day(batch["expiry_date"]) != expiry)):
        return "Review inventory dates for batch " + lot["batch"] + " in Upload Center"


def field(text, name):
    match = re.search(r'(?im)^\s*' + name + r'\s*:\s*([^\n]+?)\s*(?: {2,}\S|$)', text)
    if not match:
        match = re.search(r'(?im)\b' + name + r'\s*:\s*([^\n]+?)\s*$', text)
    return match[1].strip() if match else ''

def read_asn(text):
    labels = {'asn':'ASN ID','po':'PO Number','invoice':'Invoice Number','status':'Status',
              'delivery':'Delivery Date','time':'Delivery Time','created':'Creation Date and Time',
              'pallets':'Pallet Count','destination':'Ship To'}
    record = {key:field(text,label) for key,label in labels.items()}
    statuses = {status_key({"status":field(line, "Status")}) for line in text.splitlines()
                if re.match(r"^\s*Status\s*:", line, re.I)}
    if len(statuses - {""}) > 1:
        record["conflicting_statuses"] = True
    record['lines'] = lines = []
    line = None
    code = ''
    for raw in text.splitlines():
        item = re.fullmatch(r'\s*((?:RIMZP|RIM|CTND|RIB)-\d+)\s*',raw)
        if item:code=item[1]
        parts = raw.split()
        if len(parts)==8 and re.fullmatch(r'\d{4,5}',parts[0]) and re.fullmatch(r'\d\d-\d\d-\d{4}',parts[4]) and all(re.fullmatch(r'[\d,]+',v) for v in parts[5:]):
            line=dict(number=parts[0],item=code,due=parts[4],ordered=int(parts[5].replace(',','')),booked=int(parts[6].replace(',','')),remaining=int(parts[7].replace(',','')),batches=[])
            lines.append(line)
        if line and len(parts)==6 and re.fullmatch(r'[\d,]+',parts[1]) and all(re.fullmatch(r'\d\d-\d\d-\d{4}',v) for v in parts[2:4]) and parts[5].endswith('%'):
            line['batches'].append(dict(batch=parts[0],quantity=int(parts[1].replace(',','')),manufactured=parts[2],expires=parts[3],unit=parts[4],shelf_life=parts[5]))
    return record

def apply_full_invoice(c, doc_id, po_id, text, user, comparison=None):
    """Reserve approved ASN batch allocations only after the merged invoice matches."""
    from app import Invoice, InvoiceLine, reserve_invoice
    from full_invoice import compare_full_invoice
    from system_settings import allowed, settings
    from followup import fully_issued
    comparison = comparison or compare_full_invoice(text)
    def finish(result):
        evidence={**comparison,'result':result,'delivery_confirmed':False}
        c.execute('UPDATE po_documents SET evidence=? WHERE id=?',(json.dumps(evidence),doc_id))
        return result
    if not comparison['matched']:return finish('Review differences: '+'; '.join(comparison['issues']))
    if not allowed(c, user, "approve"):return finish("Review with a user who can approve bookings")
    config = settings(c)
    issue = booking_review({"status": comparison["asn_status"], "conflicting_statuses": comparison.get("conflicting_statuses")}, config, True)
    if issue:return finish(issue)
    if not comparison['asn'] or not comparison['asn_delivery_date']:return finish('Review ASN ID or planned delivery date')
    po=c.execute('SELECT number,status,archived FROM pos WHERE id=?',(po_id,)).fetchone()
    if not po or po['archived'] or po['status'] not in ('open','pending','booked','asn_booked'):
        return finish('Review current PO status before booking')
    existing=c.execute('SELECT id,status FROM invoices WHERE po_id=? AND asn_number=?',(po_id,comparison['asn'])).fetchall()
    if existing:
        if len(existing)==1 and existing[0]['status'] in ('booked','dispatched','delivered','gr_issued','uploaded','paid'):
            return finish('Already booked · ASN '+comparison['asn'])
        return finish('Review previous booking for this ASN')
    allocations=[]
    for line in comparison['asn_lines']:
        matches=c.execute("SELECT id,item_code FROM po_lines WHERE po_id=? AND ltrim(line_no,'0')=?",(po_id,line['number'].lstrip('0'))).fetchall()
        if len(matches)!=1 or matches[0]['item_code']!=line['item']:return finish('Review ASN PO line '+line['number'])
        if fully_issued(c, matches[0]['id']):return finish('Review · GRs created in full for the item line.')
        for lot in line['batches']:
            batch=c.execute('SELECT id,mfg_date,expiry_date FROM batches WHERE batch_no=? AND item_code=?',(lot['batch'],line['item'])).fetchone()
            if not batch or lot['unit']!='EA' or lot['quantity']<=0:return finish('Review stock batch '+lot['batch'])
            issue = batch_review(batch, lot, config['shelfYears'], comparison['asn_delivery_date'])
            if issue:return finish(issue)
            allocations.append(InvoiceLine(po_line_id=matches[0]['id'],batch_id=batch['id'],quantity=lot['quantity']))
    if not allocations:return finish('Review ASN batch allocations')
    reference=(comparison['asn_invoice'] or '').strip().upper()
    if not reference:return finish('Review supplier invoice number on ASN')
    c.execute('SAVEPOINT full_invoice_booking')
    try:
        booking=reserve_invoice(Invoice(number=reference,po_id=po_id,lines=allocations,asn_number=comparison['asn'],asn_date=comparison['asn_delivery_date']),c)
    except HTTPException as error:
        c.execute('ROLLBACK TO full_invoice_booking')
        return finish('Review booking: '+str(error.detail))
    finally:c.execute('RELEASE full_invoice_booking')
    c.execute("UPDATE pos SET status='booked',asn_number=?,asn_date=? WHERE id=?",(comparison['asn'],comparison['asn_delivery_date'],po_id))
    c.execute("INSERT INTO po_status_events(po_id,status,reason,user_id) VALUES(?,'booked',?,?)",(po_id,'Matched full invoice and ASN '+comparison['asn'],user['id']))
    return finish(f"Booked {comparison['asn_total']:,} pcs · PO status Booked · ASN delivery planned {comparison['asn_delivery_date']} · delivery not confirmed")

def apply_evidence(c,doc_id,po_id,kind,text,user,*,confirmed=False):
    from app import Invoice,InvoiceLine,reserve_invoice
    from system_settings import allowed, settings
    po=c.execute('SELECT * FROM pos WHERE id=?',(po_id,)).fetchone()
    def finish(reason):
        record['result']=reason
        c.execute('UPDATE po_documents SET evidence=? WHERE id=?',(json.dumps(record),doc_id))
        return reason
    if kind=='Odoo Invoice':
        refs=c.execute('SELECT number FROM po_invoice_numbers WHERE po_id=? UNION SELECT invoice_reference FROM source_status WHERE po_number=?',(po_id,po['number'])).fetchall()
        matched={r[0] for r in refs if r[0] and re.search(r'(?<!\w)'+re.escape(r[0])+r'(?!\w)',text,re.I)}
        record={'invoice':next(iter(matched)) if len(matched)==1 else '', 'po':po['number']}
        if not record['invoice']:return finish('Review invoice reference')
        numbers=set(re.findall(r'\b(?:300\d{7}|4[36]00\d{6})\b',text))
        if numbers and numbers!={po['number']}:return finish('Review invoice PO number')
        allocations=[]
        record['items']=[]
        for row in text.splitlines():
            codes=re.findall(r'\b(?:CTND|RIMZP|RIM|RIB)-\d+\b',row,re.I)
            if not codes:continue
            qty=re.search(r'(?<![\d.,])([\d,]+)(?:\.0+)?\s*(?:EA|Units?|pcs)\b',row,re.I)
            if len(codes)!=1 or not qty:return finish('Review invoice item quantity')
            item=codes[0].upper()
            amount=int(qty[1].replace(',',''))
            lots=[r for r in c.execute('SELECT id,batch_no FROM batches WHERE item_code=?',(item,)) if re.search(r'(?<!\w)'+re.escape(r['batch_no'])+r'(?!\w)',row)]
            lines=c.execute('SELECT id FROM po_lines WHERE po_id=? AND item_code=?',(po_id,item)).fetchall()
            record['items'].append(dict(item=item,quantity=amount))
            if len(lots)!=1 or len(lines)!=1 or not amount:return finish('Review invoice batch or PO line')
            allocations.append(InvoiceLine(po_line_id=lines[0]['id'],batch_id=lots[0]['id'],quantity=amount))
        record['asn']=po['asn_number'] or ''
        delivery=po['asn_date'] or ''
        needs_asn=not po['number'].startswith('300') or any(x in ((po['address'] or '')+(po['address_ar'] or '')).lower() for x in ('nupco','نوبكو'))
        if needs_asn and not record['asn']:return finish('Awaiting ASN')
    else:
        allocations=[]
        record=read_asn(text)
        if record['po']!=po['number'] or not record['asn']:
            raise HTTPException(422,'ASN does not identify this PO')
        config = settings(c)
        issue = booking_review(record, config, confirmed)
        if issue:return finish(issue)
        for line in record['lines']:
            lots=line['batches']
            if not lots or sum(b['quantity'] for b in lots)!=line['booked']:
                return finish('Review booked quantity against batch allocations')
            matches=c.execute("SELECT id,item_code FROM po_lines WHERE po_id=? AND ltrim(line_no,'0')=?",(po_id,line['number'].lstrip('0'))).fetchall()
            if len(matches)!=1 or matches[0]['item_code']!=line['item']:return finish('Review PO item match')
            from followup import fully_issued
            if fully_issued(c,matches[0]['id']):return finish('Review · GRs created in full for the item line.')
            for lot in lots:
                batch=c.execute('SELECT id,mfg_date,expiry_date FROM batches WHERE batch_no=? AND item_code=?',(lot['batch'],line['item'])).fetchone()
                if not batch or lot['unit']!='EA' or lot['quantity']<=0:return finish('Review batch or quantity')
                issue = batch_review(batch, lot, config['shelfYears'], day(record['delivery']))
                if issue:return finish(issue)
                allocations.append(InvoiceLine(po_line_id=matches[0]['id'],batch_id=batch['id'],quantity=lot['quantity']))
    if not allowed(c, user, "approve"):return finish("Review with a user who can approve bookings")
    if not user['is_admin'] and 'pos_edit' not in user['permissions'].split(',') and not c.execute("SELECT 1 FROM tasks WHERE po_id=? AND assigned_to=? AND task_type='asn_booking' AND status IN ('open','returned','in_progress')",(po_id,user['username'])).fetchone():return finish('Review shipment assignment')
    if not allocations or not record['invoice']:return finish('Review missing shipment details')
    if kind=='ASN':
        try:delivery=datetime.strptime(record['delivery'],'%d-%m-%Y').date().isoformat()
        except ValueError:return finish('Review delivery date')
    if po['archived'] or po['status'] not in ('open','pending','booked','asn_booked'):return finish('Review current shipment status')
    previous=c.execute("SELECT id,status FROM invoices WHERE po_id=? AND ((asn_number<>'' AND asn_number=?) OR number=? OR reference_number=?)",(po_id,record['asn'],record['invoice'],record['invoice'])).fetchall()
    tasks=c.execute("SELECT * FROM tasks WHERE po_id=? AND task_type='asn_booking' AND status IN ('open','in_progress','submitted','returned','booked','with_warehouse')",(po_id,)).fetchall()
    if len(tasks)>1 or tasks and (tasks[0]['status']=='with_warehouse' or tasks[0]['invoice_number']!=record['invoice']):return finish('Review shipment assignment')
    if not tasks and not user['is_admin'] and 'pos_edit' not in user['permissions'].split(','):return finish('Review shipment assignment')
    if previous:
        if len(previous)!=1 or previous[0]['status']!='booked':return finish('Review previous shipment')
        actual=sorted(tuple(r) for r in c.execute('SELECT po_line_id,batch_id,quantity FROM invoice_lines WHERE invoice_id=?',(previous[0]['id'],)))
        if actual!=sorted((a.po_line_id,a.batch_id,a.quantity) for a in allocations):return finish('Review existing reservation')
        shipment_id=previous[0]['id']
    else:
        c.execute('SAVEPOINT evidence_booking')
        try:shipment_id=reserve_invoice(Invoice(number=record['invoice'],po_id=po_id,lines=allocations,asn_number=record['asn'],asn_date=delivery),c)['id']
        except HTTPException as error:
            c.execute('ROLLBACK TO evidence_booking')
            return finish('Review booking · '+str(error.detail))
        finally:c.execute('RELEASE evidence_booking')
    task_id=tasks[0]['id'] if tasks else c.execute("INSERT INTO tasks(title,assigned_to,po_id,status,created_by,task_type,invoice_number) VALUES('Prepare shipment',?,?,'open',?,'asn_booking',?)",(user['username'],po_id,user['id'],record['invoice'])).lastrowid
    c.execute("UPDATE tasks SET status='booked',shipment_invoice_id=?,asn_number=?,asn_date=? WHERE id=?",(shipment_id,record['asn'],delivery,task_id))
    c.execute("INSERT INTO po_status_events(po_id,status,reason,user_id) VALUES(?,'booked',?,?)",(po_id,'Matched '+kind+' '+record['invoice'],user['id']))
    c.execute("UPDATE pos SET status='booked',asn_number=?,asn_date=? WHERE id=?",(record['asn'],delivery,po_id))
    return finish('Booked')
