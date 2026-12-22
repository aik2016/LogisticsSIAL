"""Review and apply revised NUPCO purchase orders without losing prior versions."""
import hashlib
import json
import secrets
from datetime import datetime
from pathlib import Path

from fastapi import File, Form, HTTPException, Request, UploadFile

from app import app, db, rows
from updates import DOCS, region_from_address

with db() as c:
    c.execute('''CREATE TABLE IF NOT EXISTS po_revisions (
      id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL REFERENCES pos(id),
      previous_snapshot TEXT NOT NULL, new_snapshot TEXT NOT NULL,
      previous_document_ids TEXT NOT NULL DEFAULT '[]', new_document_id INTEGER REFERENCES po_documents(id),
      changed_by INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')


def fail(message, code=400):
    raise HTTPException(code, message)


def normalized(result):
    output=[]
    for item in result['items']:
        line=item.get('line_no') or f"{item['page']*10:04d}"
        for index,schedule in enumerate(item['schedules'],1):
            try: due=datetime.strptime(schedule['due_date'],'%d/%m/%Y').date().isoformat()
            except ValueError: fail(f"{line}: invalid due date")
            output.append({'line_no':line+(f'-{index}' if len(item['schedules'])>1 else ''),
                           'item_code':item['item_code'], 'quantity':int(schedule['quantity']),
                           'due_date':due,'address':item.get('address') or ''})
    if len({x['line_no'] for x in output})!=len(output):fail('Repeated item line numbers; review the PDF manually')
    return output


def snapshot(c, po_id):
    po=c.execute('SELECT * FROM pos WHERE id=?',(po_id,)).fetchone()
    if not po:fail('Matching PO does not exist',404)
    return {'po':dict(po),'lines':rows(c,'SELECT * FROM po_lines WHERE po_id=? ORDER BY line_no',(po_id,))}


def compare(previous, current):
    old={x['line_no']:x for x in previous['lines']};new={x['line_no']:x for x in current['lines']}
    changes=[]
    for line in sorted(old.keys()|new.keys()):
        if line not in old:changes.append({'line':line,'change':'Added','before':None,'after':new[line]})
        elif line not in new:changes.append({'line':line,'change':'Removed','before':old[line],'after':None})
        else:
            fields=[field for field in ('item_code','quantity','due_date','address') if old[line][field]!=new[line][field]]
            if fields:changes.append({'line':line,'change':', '.join(fields),'before':old[line],'after':new[line]})
    for field in ('value','address','region'):
        before=previous['po'].get(field);after=current['po'].get(field)
        if before!=after:changes.append({'line':'PO','change':field,'before':before,'after':after})
    return changes


def proposal(c, content):
    from pdf_extract import extract
    result=extract(content)
    if not result['po_number'] or not result['items'] or result['warnings']:
        fail('PDF reading needs review: '+', '.join(result['warnings']))
    po=c.execute('SELECT id FROM pos WHERE number=?',(result['po_number'],)).fetchone()
    if not po:fail('This PO is not in Sial yet. Use the new PO upload.',404)
    prior=snapshot(c,po['id']);lines=normalized(result)
    deleted={flag['line_no'] for flag in result['amendment_changes'] if flag['change']=='Line Deleted'}
    lines=[line for line in lines if line['line_no'][-4:] not in deleted]
    address=next((x['address'] for x in lines if x['address']),prior['po']['address'])
    region=region_from_address(address) or prior['po']['region']
    updated={'po':{'number':result['po_number'],'value':result['value'] if result['value'] is not None else prior['po']['value'],
                   'address':address,'region':region,'customer':result['customer'] or prior['po']['customer']},'lines':lines}
    updated['prices']={k:result.get(k,[] if k!='contract' else '') for k in ('contract','items','amendment_changes')}
    changes=compare(prior,updated)
    return prior,updated,changes,result['amendment_changes']


@app.post('/api/po-amendments/preview')
async def amendment_preview(request:Request,file:UploadFile=File(...)):
    if not request.state.user['is_admin']:fail('Admin only',403)
    content=await file.read()
    if not (file.filename or '').lower().endswith('.pdf') or not content.startswith(b'%PDF-') or len(content)>15_000_000:
        fail('Choose a readable PDF under 15 MB')
    with db() as c: prior,current,changes,announced=proposal(c,content)
    return {'fingerprint':hashlib.sha256(content).hexdigest(),'po_id':prior['po']['id'],
            'po_number':current['po']['number'],'changes':changes,'announced_changes':announced,'current':current,
            'previous':{'po':{k:prior['po'].get(k) for k in ('number','value','address','region')},'lines':prior['lines']}}


@app.post('/api/po-amendments/apply')
async def amendment_apply(request:Request,file:UploadFile=File(...),fingerprint:str=Form(...),reviewed:bool=Form(False)):
    if not request.state.user['is_admin']:fail('Admin only',403)
    if not reviewed:fail('Review the changes before applying them')
    content=await file.read()
    if hashlib.sha256(content).hexdigest()!=fingerprint:fail('PDF changed since preview',409)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        prior,current,changes,announced=proposal(c,content)
        po_id=prior['po']['id'];old={x['line_no']:x for x in prior['lines']}
        old_prices=dict(c.execute('SELECT l.line_no,d.price FROM delivery_price d JOIN po_lines l ON d.line=l.id WHERE l.po_id=?',(po_id,)))
        new={x['line_no']:x for x in current['lines']}
        for line_no,old_line in old.items():
            shipped=c.execute("""SELECT
                COALESCE(SUM(CASE WHEN i.status IN ('delivered','gr_issued','uploaded','paid') THEN il.quantity ELSE 0 END),0) delivered,
                COALESCE(SUM(CASE WHEN i.status IN ('booked','dispatched') THEN il.quantity ELSE 0 END),0) reserved
                FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE il.po_line_id=?""",(old_line['id'],)).fetchone()
            if line_no not in new:
                if shipped['reserved']:fail(f'{line_no}: release booked quantities before removing this line',409)
                c.execute('UPDATE po_lines SET cancelled_qty=quantity-? WHERE id=?',(shipped['delivered'],old_line['id']))
                continue
            revised=new[line_no]
            if old_line['item_code']!=revised['item_code'] and (shipped['delivered'] or shipped['reserved']):
                fail(f'{line_no}: item changed after booking or delivery; review the shipment first',409)
            if revised['quantity']<shipped['delivered']+shipped['reserved']:
                fail(f'{line_no}: amended quantity is below already delivered or booked quantity',409)
            c.execute('''UPDATE po_lines SET item_code=?,quantity=?,due_date=?,address=?,cancelled_qty=0 WHERE id=?''',
                      (revised['item_code'],revised['quantity'],revised['due_date'],revised['address'],old_line['id']))
        for line_no,revised in new.items():
            if line_no in old:continue
            code=revised['item_code'];pack=250 if code=='CTND-200' else 100 if code.startswith('RIMZP-') else 200 if code.startswith(('RIM-','RIB-')) else 1
            from app import pallet_size
            c.execute('INSERT INTO items(code,pcs_per_box,boxes_per_pallet) VALUES(?,?,?) ON CONFLICT(code) DO NOTHING',(code,pack,pallet_size(code)))
            c.execute('INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date,address) VALUES(?,?,?,?,?,?)',
                      (po_id,line_no,code,revised['quantity'],revised['due_date'],revised['address']))
        c.execute('UPDATE pos SET value=?,address=?,region=?,customer=?,added_from_pdf=1 WHERE id=?',
                  (current['po']['value'],current['po']['address'],current['po']['region'],current['po']['customer'],po_id))
        codes={x['item_code'] for x in prior['lines']}|{x['item_code'] for x in current['lines']}
        for code in codes:
            total=sum(x['quantity'] for x in current['lines'] if x['item_code']==code)
            c.execute('''INSERT INTO po_remaining_snapshot(po_id,item_code,remaining_qty,source_name) VALUES(?,?,?,?)
                ON CONFLICT(po_id,item_code) DO UPDATE SET remaining_qty=excluded.remaining_qty,source_name=excluded.source_name''',
                (po_id,code,total,'amended PO '+current['po']['number']))
        previous_docs=[x['id'] for x in rows(c,"SELECT id FROM po_documents WHERE po_id=? AND document_type='PO' AND deleted_at IS NULL",(po_id,))]
        if previous_docs:c.execute("UPDATE po_documents SET document_type='Superseded PO' WHERE po_id=? AND document_type='PO' AND deleted_at IS NULL",(po_id,))
        digest=hashlib.sha256(content).hexdigest()
        existing=c.execute('SELECT id FROM po_documents WHERE po_id=? AND sha256=?',(po_id,digest)).fetchone()
        if existing:doc_id=existing['id'];c.execute("UPDATE po_documents SET document_type='PO' WHERE id=?",(doc_id,))
        else:
            stored=secrets.token_hex(16)+'.pdf';(DOCS/stored).write_bytes(content)
            doc_id=c.execute('INSERT INTO po_documents(po_id,filename,stored_name,sha256,document_type) VALUES(?,?,?,?,?)',
                             (po_id,Path(file.filename or 'Amended PO.pdf').name[:120],stored,digest,'PO')).lastrowid
        c.execute("UPDATE upload_reviews SET state='completed',kind='PO',po_id=?,result='PO saved' WHERE sha256=? AND deleted_at IS NULL",(po_id,digest))
        from pricing import apply_prices
        apply_prices(c,po_id,current['prices'],'PDF '+str(doc_id),True)
        new_prices=dict(c.execute('SELECT l.line_no,d.price FROM delivery_price d JOIN po_lines l ON d.line=l.id WHERE l.po_id=?',(po_id,)))
        for line in old_prices.keys()|new_prices.keys():
            if old_prices.get(line)!=new_prices.get(line):
                changes.append(dict(line=line,change='Price',before=old_prices.get(line),after=new_prices.get(line)))
        from summaries import operational
        operational(c,digest,request.state.user['username'],current['po']['number'],'Revision',changes=changes)
        revision=c.execute('''INSERT INTO po_revisions(po_id,previous_snapshot,new_snapshot,previous_document_ids,new_document_id,changed_by)
            VALUES(?,?,?,?,?,?)''',(po_id,json.dumps(prior,ensure_ascii=False),json.dumps(current,ensure_ascii=False),
                                    json.dumps(previous_docs),doc_id,request.state.user['id'])).lastrowid
        c.execute("INSERT INTO audit(user_id,action,target) VALUES(?,'po_amended',?)",(request.state.user['id'],current['po']['number']))
    return {'revision_id':revision,'po_id':po_id,'po_number':current['po']['number'],'changes':len(changes)}


@app.get('/api/po-amendments/{po_id}')
def amendment_history(po_id:int,request:Request):
    with db() as c:
        return rows(c,'''SELECT r.id,r.created_at,r.previous_snapshot,r.new_snapshot,r.previous_document_ids,r.new_document_id,
            COALESCE(u.username,'System') changed_by FROM po_revisions r LEFT JOIN users u ON u.id=r.changed_by
            WHERE r.po_id=? ORDER BY r.id DESC''',(po_id,))
