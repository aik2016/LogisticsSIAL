"""Workbook operations share the invoice transaction and audit log."""
from app import rows, missing, business_today, Status, transition_invoice

def details(c,invoices):
    index={i['id']:i for i in invoices}
    for i in invoices:i['lots']=[]
    for part in rows(c,'SELECT invoice,parent FROM receipt_part'):
        i=index.get(part['invoice'])
        parent=index.get(part['parent'])
        if i and parent:i['parent_asn']=parent['asn_number']
    back={(r['invoice_id'],r['batch_id']):r['n'] for r in rows(c,"SELECT invoice_id,batch_id,sum(quantity) n FROM movements WHERE type='return' GROUP BY invoice_id,batch_id")}
    for lot in rows(c,'SELECT l.*,b.batch_no,b.expiry_date,b.item_code FROM invoice_lines l JOIN batches b ON l.batch_id=b.id ORDER BY l.id'):
        inv=index[lot['invoice_id']]
        key=inv['id'],lot['batch_id']
        n=min(lot['quantity'],back.get(key,0))
        back[key]=back.get(key,0)-n
        lot['available']=lot['quantity']-n
        inv['line_qty'][lot['po_line_id']]-=n
        inv['lots'].append(lot)
    for entry in rows(c,'SELECT * FROM ledger_markers'):
        if entry['invoice'] in index:index[entry['invoice']]['marker']=entry

def act(c,v,po,inv):
    from followup import split_receipt,matched_gr
    op=v.operation
    iid=v.invoice_id
    reason=v.reason.strip()
    if not v.confirmed:missing('Confirm your change')
    if op in ('cancelled','returned','mrr_returned','cancel_line') and not reason:missing('Enter a reason')
    if op=='cancel_line':
        line=c.execute('SELECT * FROM po_lines WHERE id=? AND po_id=?',(v.line_id,po['id'])).fetchone()
        if not line or iid:missing('Choose an unbooked order line')
        from app import outstanding_by_line
        ls=rows(c,"""SELECT l.*,coalesce((select sum(il.quantity) from invoice_lines il join invoices i on i.id=il.invoice_id where il.po_line_id=l.id and i.status in ('delivered','gr_issued','uploaded','paid')),0) delivered_qty from po_lines l where po_id=?""",(po['id'],))
        left=outstanding_by_line(c,ls)[v.line_id]
        if v.qty<1 or v.qty>left:missing('Check the remaining quantity')
        c.execute('UPDATE po_lines SET cancelled_qty=coalesce(cancelled_qty,0)+? WHERE id=?',(v.qty,v.line_id))
        return iid,f'Cancelled {v.qty} on line {line["line_no"]}: {reason}'
    if not iid:missing('Choose a shipment')
    if op=='cancelled':
        transition_invoice(c,iid,Status(status='cancelled',confirmed=True))
        c.execute("UPDATE pos SET asn_number='',asn_date='',status='dispatch_cancelled' WHERE id=? AND asn_number=? AND NOT EXISTS (SELECT 1 FROM invoices WHERE po_id=? AND status IN ('booked','dispatched'))",(po['id'],inv['asn_number'],po['id']))
    elif op=='returned':
        if inv['status'] not in ('delivered','gr_issued','uploaded'):missing('Choose a delivered invoice')
        available=c.execute("""SELECT coalesce(sum(quantity),0)-(SELECT coalesce(sum(quantity),0) FROM movements WHERE invoice_id=? AND batch_id=? AND type='return') FROM invoice_lines WHERE invoice_id=? AND batch_id=?""",(iid,v.batch,iid,v.batch)).fetchone()[0]
        if not 0<v.qty<=available:missing('Check the return quantity')
        c.execute('UPDATE batches SET quantity=quantity+? WHERE id=?',(v.qty,v.batch))
        c.execute("INSERT INTO movements(batch_id,invoice_id,quantity,type) VALUES(?,?,?,'return')",(v.batch,iid,v.qty))
        c.execute("UPDATE pos SET status='open' WHERE id=? AND status IN ('delivered','gr_issued')",(po['id'],))
        reason=f'{v.qty} pcs batch {v.batch} · {reason}'
    elif op=='gr_issued':
        match=matched_gr(c).get(iid,[])
        if len(match)!=1:missing('Upload a matching GR in Upload Center first.')
        transition_invoice(c,iid,Status(status=op,confirmed=True))
        c.execute('INSERT INTO receipt_gr VALUES(?,?)',(iid,match[0]['id']))
    elif op in ('mp_delivered','mrr_pending','mrr_received','mrr_returned'):
        if not po['number'].startswith('300') or inv['status'] not in ('delivered','gr_issued','uploaded'):missing('Select a delivered Marketplace order')
        key='mp' if op=='mp_delivered' else 'mrr'
        c.execute('INSERT OR IGNORE INTO ledger_markers(invoice) VALUES(?)',(iid,))
        c.execute('UPDATE ledger_markers SET '+key+'=? WHERE invoice=?',(op,iid))
        if key=='mrr':c.execute('UPDATE ledger_markers SET reason=? WHERE invoice=?',(reason,iid))
        if key=='mp':c.execute("UPDATE pos SET marketplace_status='delivered' WHERE id=?",(po['id'],))
    elif op=='delivered':
        if inv['status'] not in ('booked','dispatched'):missing('Choose a current shipment')
        lots=rows(c,'SELECT * FROM invoice_lines WHERE invoice_id=?',(iid,))
        if sum(x['quantity'] for x in lots)!=v.expected:missing('Booking changed. Refresh the order.')
        if set(v.amounts)!={str(x['id']) for x in lots}:missing('Check all quantities')
        for lot in lots:
            lot['take']=v.amounts[str(lot['id'])]
            if not 0<=lot['take']<=lot['quantity']:missing('Quantity exceeds the booking')
        total=sum(x['take'] for x in lots)
        if not total:missing('Enter a delivered quantity')
        if any(x['take']!=x['quantity'] for x in lots):iid=split_receipt(c,inv,lots)
        transition_invoice(c,iid,Status(status='delivered',confirmed=True))
        c.execute('INSERT INTO receipt_note VALUES(?,?,?,?)',(iid,v.actor,f'Workbook · {total} pcs',business_today().isoformat()))
        reason=f'{total} pcs'
    else:missing('Unknown status')
    return iid,f'Invoice {iid} · {op} · {reason}'
