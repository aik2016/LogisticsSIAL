"""Persisted upload review. Parsing is read-only; submission is explicit and idempotent."""
import hashlib
import goods_receipt
import io
import json
import re
import secrets
from pathlib import Path
from fastapi import File, UploadFile, Request, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from app import app, db, business_today
from intake import read_upload, extract_text, identify_document
from enhancements import permitted, record

with db() as c:
    c.execute('''CREATE TABLE IF NOT EXISTS upload_reviews (
      id INTEGER PRIMARY KEY, actor_id INTEGER NOT NULL, filename TEXT NOT NULL,
      sha256 TEXT NOT NULL, content BLOB NOT NULL, extracted TEXT NOT NULL DEFAULT '',
      kind TEXT DEFAULT '', po_id INTEGER, state TEXT DEFAULT 'review', result TEXT DEFAULT '',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(actor_id,sha256))''')
    c.execute("""CREATE TABLE IF NOT EXISTS gr_postings (
        number TEXT PRIMARY KEY, document INTEGER UNIQUE REFERENCES po_documents(id),
        invoice INTEGER UNIQUE REFERENCES invoices(id), supplier_ref TEXT NOT NULL, posting_date TEXT NOT NULL)""")
    for table in ('upload_reviews','po_documents'):
        if 'deleted_at' not in [row['name'] for row in c.execute(f'PRAGMA table_info({table})')]:
            c.execute(f'ALTER TABLE {table} ADD COLUMN deleted_at TEXT')
    if 'delivery_reply' not in [row['name'] for row in c.execute('PRAGMA table_info(upload_reviews)')]:
        c.execute("ALTER TABLE upload_reviews ADD COLUMN delivery_reply TEXT DEFAULT ''")


def access(request):
    permitted(request.state.user,'imports_apply','pos_edit','invoice_edit','accounting_edit')


def get_review(c,review_id,user):
    row=c.execute('SELECT * FROM upload_reviews WHERE id=?',(review_id,)).fetchone()
    if not row or row['deleted_at'] or (not user['is_admin'] and row['actor_id']!=user['id']):raise HTTPException(404,'Upload not found')
    return row


def closed_lines(c,gr):
    from po_workflow import open_lines
    po=c.execute('SELECT id FROM pos WHERE number=?',(gr['po'],)).fetchone()
    if not po or not gr['items']:return False
    lines=open_lines(c,po[0])
    for item in gr['items']:
        matches=[l for l in lines if l['item_code'].upper()==item['sku'] and l['line_no'].strip().lstrip('0')==item['line']]
        if len(matches)!=1 or matches[0]['remaining'] or matches[0]['reserved']:return False
    return True


def gr_preview(c,row):
    gr=goods_receipt.parse(row['extracted'])
    if gr:
        for item in gr['items']:
            matches=goods_receipt.batch_candidates(c,item['sku'],item['batch'])
            if len(matches)==1 and goods_receipt.day(matches[0]['expiry_date'])==item['expiry']:
                item['inventory_batch']=matches[0]['batch_no']
        gr['closed']=closed_lines(c,gr)
        gr['attached_only']=bool(not c.execute('SELECT 1 FROM gr_files WHERE number=?',(gr['number'],)).fetchone() and row['state']=='completed' and row['kind']=='GR' and
            c.execute("""SELECT 1 FROM po_documents WHERE sha256=? AND document_type='GR'
                AND deleted_at IS NULL AND id NOT IN (SELECT document FROM receipt_gr)""",(row['sha256'],)).fetchone()
            and not c.execute('SELECT 1 FROM gr_postings WHERE number=?',(gr['number'],)).fetchone())
    return gr


def upload_delivery(c,row):
    if row['kind']!='Full invoice' or not row['po_id'] or not row['result'].startswith(('Booked ','Already booked')):
        return {}
    comparison=__import__('full_invoice').compare_full_invoice(row['extracted'])
    invoice=c.execute('''SELECT i.id,i.status,i.asn_date,i.delivered_at,p.number po_number,p.status po_status,
        COALESCE((SELECT SUM(quantity) FROM invoice_lines WHERE invoice_id=i.id),0) booked_qty
        FROM invoices i JOIN pos p ON p.id=i.po_id
        WHERE i.po_id=? AND i.asn_number=? ORDER BY i.id DESC LIMIT 1''',(row['po_id'],comparison['asn'])).fetchone()
    if not invoice:return {}
    date=invoice['asn_date'] or comparison['asn_delivery_date']
    required=[]
    if invoice['status'] in ('delivered','gr_issued','uploaded','paid'):
        required=['GR'] if invoice['po_number'].startswith(('4300','4600')) else ['GR','MRR']
    elif invoice['status']=='cancelled' or row['delivery_reply'] in ('Rejected','Cancelled'):
        required=['Rejection Form']
    attached={r[0] for r in c.execute('SELECT document_type FROM po_documents WHERE po_id=? AND deleted_at IS NULL',(row['po_id'],))}
    attached.update(r[0] for r in c.execute("SELECT kind FROM upload_reviews WHERE po_id=? AND state='completed' AND deleted_at IS NULL",(row['po_id'],)))
    if not invoice['po_number'].startswith(('4300','4600')) and 'Delivery Note' in attached:
        required=[]  # A stamped partial delivery note is receiving evidence; ask for no duplicate receipt document.
    return {'invoice_id':invoice['id'],'invoice_status':invoice['status'],'asn_delivery_date':date,
            'delivery_reply':row['delivery_reply'] or '', 'po_status':invoice['po_status'],
            'po_number':invoice['po_number'],'booked_qty':invoice['booked_qty'],
            'missing_documents':[kind for kind in required if kind not in attached],
            'delivery_prompt':bool(date and date<=business_today().isoformat() and invoice['status'] in ('booked','dispatched'))}


@app.get('/api/uploads')
def list_uploads(request:Request,pending:bool=False):
    access(request)
    with db() as c:
        return [{k:r[k] for k in ('id','filename','kind','po_id','state','result','created_at')}|upload_delivery(c,r) for r in c.execute('''SELECT id,filename,kind,po_id,state,result,created_at,extracted,delivery_reply FROM upload_reviews
          WHERE deleted_at IS NULL AND (actor_id=? OR ?) AND (NOT ? OR state!='completed') ORDER BY id DESC LIMIT ?''',(request.state.user['id'],request.state.user['is_admin'],pending,-1 if pending else 100))]


@app.post('/api/uploads/preview')
async def preview_upload(request:Request,file:UploadFile=File(...), route:bool=False, dedup:bool=False):
    access(request)
    content=await read_upload(file)
    filename=Path(file.filename or 'document').name[:180]
    digest=hashlib.sha256(content).hexdigest()
    workbook=filename.lower().endswith('.xlsx')
    if workbook:
        from openpyxl import load_workbook
        try:
            book=load_workbook(io.BytesIO(content),read_only=True,data_only=True)
            from payment_book import matches as payment_header
            first=next(book.active.values,())
            is_payment=False
            parts=[]
            for sheet in book:
                values=[]
                for i,row in enumerate(sheet.iter_rows(values_only=True)):
                    if i>=100:break
                    if payment_header(row):is_payment=True
                    values.append(' | '.join(str(x or '') for x in row[:20]))
                parts.append(sheet.title+'\n'+'\n'.join(values))
            book.close()
            text='\n\n'.join(parts)
        except Exception:raise HTTPException(422,'Workbook cannot be read')
        low=text.lower()
        from release_ops import odoo_header
        kind='odoo' if odoo_header(first) or 'stock.quant' in filename.lower() else 'payment' if is_payment or 'payment document' in low else 'inventory' if any(x in low for x in ('زاريس','batch','expiry','مخزون')) else 'due_region' if any(x in low for x in ('invoiced up','riyadh','الرياض')) else 'masterlist'
    else:
        from starlette.concurrency import run_in_threadpool
        from operations import email_text
        text=email_text(content) if filename.lower().endswith('.eml') else await run_in_threadpool(extract_text,content)
        kind=identify_document(text) or ''
        if 'ASN Number' in text and ('Tax Invoice' in text or 'Invoice Number : T-INV' in text):kind='Full invoice'
        elif kind in ('','ASN') and re.search(r'\bASN\s+(?:ID\b|Delivery Summary\b)',text,re.I):kind='ASN'
        elif 'delivery note' in filename.lower() and kind not in ('GR','MRR','RCV'):kind='Delivery Note'
        elif filename.lower().startswith('nupco po') and kind in ('','PO'):kind='PO'
        if re.search(r"following\s+changes\s+are\s+done\s+in\s+PO",text,re.I):
            kind="PO"
        if re.search(r'payment\s+advice|payment\s+document.*invoice|20\d\d\s+\d{10}\s+\d{10}\s+\d{10}',text,re.I):kind='payment'
        elif re.search(r'ticket\s*(id|details)|sada.nupco.com/tickets',text,re.I):kind='SADA'
        if goods_receipt.parse(text) or (kind in ('','ASN','Other','GR') and re.match(r'^(?:ASN[ _-]+)?GR[ _-]*ACK',filename,re.I)):kind='GR'
        if route and content.startswith(b"%PDF-") and kind=="ASN":
            from followup import stage_asns, documents
            account=request.state.user
            if account["is_admin"] or "invoice_edit" in account["permissions"].split(","):
                return {"shipment":stage_asns(documents(text),content,filename,request)}
    if kind=='odoo':text='Odoo stock.quant'
    matches=set(re.findall(r'\b(?:300\d{7}|4[36]00\d{6})\b',text))
    with db() as c:
        duplicate=c.execute("SELECT po_id FROM upload_reviews WHERE sha256=? AND state='completed' AND deleted_at IS NULL LIMIT 1",(digest,)).fetchone()
        if (route or dedup) and not duplicate:
            duplicate=c.execute('SELECT po_id FROM po_documents WHERE sha256=? AND deleted_at IS NULL LIMIT 1',(digest,)).fetchone()
            gr=goods_receipt.parse(text) if kind=='GR' else None
            if gr and not duplicate:
                duplicate=c.execute('''SELECT po_id FROM po_documents WHERE id IN (
                    SELECT document FROM gr_files WHERE number=? UNION SELECT document FROM gr_postings WHERE number=?)''',
                    (gr['number'],gr['number'])).fetchone()
        if (route or dedup) and duplicate:return {'duplicate':True,'po_id':duplicate[0]}
        po_ids={r['id'] for number in matches for r in c.execute('SELECT id FROM pos WHERE number=?',(number,))}
        if not matches:
            refs=set(re.findall(r'\b(?:N\d{2,}|[MT]\d{3,})\b',text,re.I))
            for ref in refs:
                po_ids.update(r[0] for r in c.execute('''SELECT po_id FROM po_invoice_numbers WHERE number=?
                  UNION SELECT p.id FROM pos p JOIN source_status s ON s.po_number=p.number WHERE s.invoice_reference=?''',(ref.upper(),ref.upper())))
        po_id=next(iter(po_ids)) if len(po_ids)==1 and len(matches)<=1 else None
        if kind=='Full invoice':
            detected=__import__('full_invoice').compare_full_invoice(text)['po']
            labeled=c.execute('SELECT id FROM pos WHERE number=?',(detected,)).fetchone()
            if labeled:po_id=labeled['id'];po_ids.add(po_id)
        candidates=[dict(x) for x in c.execute('SELECT id,number,region FROM pos WHERE id IN ('+','.join('?' for _ in po_ids)+') LIMIT 12',tuple(po_ids))] if po_ids else []
        c.execute('INSERT OR IGNORE INTO upload_reviews(actor_id,filename,sha256,content,extracted,kind,po_id) VALUES(?,?,?,?,?,?,?)',(request.state.user['id'],filename,digest,content,text,kind,po_id))
        row=c.execute('SELECT * FROM upload_reviews WHERE actor_id=? AND sha256=?',(request.state.user['id'],digest)).fetchone()
        if kind=='odoo' and row['kind']!='odoo' and row['state']!='completed':
            c.execute("UPDATE upload_reviews SET kind='odoo',extracted=?,po_id=NULL WHERE id=?",(text,row['id']))
            row=c.execute('SELECT * FROM upload_reviews WHERE id=?',(row['id'],)).fetchone()
        if row['deleted_at']:
            c.execute("UPDATE upload_reviews SET deleted_at=NULL,state='review',result='',filename=?,content=?,extracted=?,kind=?,po_id=? WHERE id=?",(filename,content,text,kind,po_id,row['id']))
            row=c.execute('SELECT * FROM upload_reviews WHERE id=?',(row['id'],)).fetchone()
        return {'gr':gr_preview(c,row) if not workbook else None,'id':row['id'],'filename':filename,'kind':row['kind'],'po_id':row['po_id'],'text':row['extracted'],'state':row['state'],'workbook':workbook,'comparison':__import__('full_invoice').compare_full_invoice(text) if kind=='Full invoice' else None,'candidates':candidates,'references':sorted(refs) if not matches else sorted(matches)}


@app.get('/api/uploads/{review_id}')
def review_detail(review_id:int,request:Request):
    access(request)
    with db() as c:
        r=get_review(c,review_id,request.state.user)
        if r['filename'].lower().endswith('.xlsx'):
            from release_ops import odoo_source
            if r['kind']=='odoo' or odoo_source(r['content']):
                return dict(id=r['id'],filename=r['filename'],kind='odoo',state=r['state'],workbook=True)
        return {'gr':gr_preview(c,r),**{k:r[k] for k in ('id','filename','kind','po_id','extracted','state','result')}, **upload_delivery(c,r), 'comparison':__import__('full_invoice').compare_full_invoice(r['extracted']) if r['kind']=='Full invoice' else None, 'candidates':[dict(x) for x in c.execute('SELECT id,number,region FROM pos WHERE id=?',(r['po_id'],))] if r['po_id'] else []}


class DeliveryReply(BaseModel):
    delivered:bool|None=None
    outcome:str|None=None


@app.post('/api/uploads/{review_id}/delivery')
def confirm_upload_delivery(review_id:int,value:DeliveryReply,request:Request):
    access(request)
    with db() as c:
        row=get_review(c,review_id,request.state.user)
        delivery=upload_delivery(c,row)
        if not delivery or not delivery['asn_delivery_date'] or delivery['asn_delivery_date']>business_today().isoformat():
            raise HTTPException(409,'This ASN delivery date has not arrived or the shipment was not booked')
        if delivery['invoice_status'] not in ('booked','dispatched'):
            raise HTTPException(409,'Shipment status has already changed')
        outcome=value.outcome or ('delivered' if value.delivered else 'not_yet')
        if outcome not in ('delivered','not_yet','cancelled','rejected'):
            raise HTTPException(422,'Choose a delivery outcome')
        if outcome=='delivered':
            from app import invoice_status, Status
            invoice_status(delivery['invoice_id'],Status(status='delivered',confirmed=True))
            reply='Delivered'
        elif outcome in ('cancelled','rejected'):
            from app import invoice_status, Status
            invoice_status(delivery['invoice_id'],Status(status='cancelled',confirmed=True))
            reply=outcome.title()
            c.execute('UPDATE pos SET status=? WHERE id=?',('asn_cancelled' if outcome=='cancelled' else 'asn_rejected',row['po_id']))
        else:reply='Not delivered'
        c.execute('UPDATE upload_reviews SET delivery_reply=? WHERE id=?',(reply,review_id))
        record(c,request.state.user,'ASN delivery checked',f"{row['filename']}: {reply} for planned date {delivery['asn_delivery_date']}",row['po_id'])
        return {'result':reply,'invoice_id':delivery['invoice_id']}


@app.get('/api/uploads/{review_id}/source')
def source(review_id:int,request:Request):
    access(request)
    with db() as c:
        r=get_review(c,review_id,request.state.user)
        content=r['content']
        kind='application/pdf' if content.startswith(b'%PDF-') else 'image/png' if content.startswith(b'\x89PNG') else 'image/jpeg' if content.startswith(b'\xff\xd8') else 'application/octet-stream'
        return Response(content,media_type=kind,headers={'X-Content-Type-Options':'nosniff','Content-Disposition':'inline'})


class Approval(BaseModel):
    evidence_only:bool=False
    reconcile_attached:bool=False
    kind:str
    po_id:int
    text:str=Field(max_length=300000)


@app.post('/api/uploads/{review_id}/submit')
def submit(review_id:int,value:Approval,request:Request):
    access(request)
    from updates import DOCS
    from booking_documents import apply_evidence, apply_full_invoice, read_asn
    from system_settings import allowed as action_allowed
    allowed={'PO','GR','MRR','RCV','ASN','Invoice','Odoo Invoice','Rejection Form','Delivery Note','Full invoice','Other'}
    if value.kind not in allowed:raise HTTPException(422,'Choose a document type')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=get_review(c,review_id,request.state.user)
        retry_gr=value.kind=='GR' and value.reconcile_attached and (gr_preview(c,r) or {}).get('attached_only')
        if r['state']=='completed' and not retry_gr and (value.kind!='Full invoice' or r['result'].startswith(('Booked ','Already booked'))):return {'result':r['result'],'duplicate':True,'state':'completed'}
        po=c.execute('SELECT * FROM pos WHERE id=?',(value.po_id,)).fetchone()
        if not po:raise HTTPException(422,'Choose an existing PO. For a new PO, use Create PO from this file.')
        if value.kind=='MRR' and po['number'].startswith(('4300','4600')):raise HTTPException(422,'MRR is not required for this PO family')
        source_pos=set(re.findall(r'\b(?:300\d{7}|4[36]00\d{6})\b',r['extracted']))
        if source_pos and po['number'] not in source_pos:raise HTTPException(409,'Selected PO does not match the source document')
        if value.kind=='Full invoice':
            comparison=__import__('full_invoice').compare_full_invoice(value.text)
            if comparison['po'] and comparison['po']!=po['number']:raise HTTPException(409,'Full invoice PO number does not match selected PO')
        if value.kind in ('Full invoice','ASN','Odoo Invoice') and value.text != r['extracted']:
            if value.text.split()!=r['extracted'].split() and not action_allowed(c,request.state.user,'edit'):
                raise HTTPException(403,'Editing shipment details is disabled for this account')
            if value.kind == 'Full invoice':
                original = __import__('full_invoice').compare_full_invoice(r['extracted'])
                if original['asn_status'] != comparison['asn_status'] or original.get('conflicting_statuses'):
                    raise HTTPException(409,'Use the ASN status from the original document')
            elif value.kind == 'ASN':
                original = read_asn(r['extracted'])
                if original['status'] != read_asn(value.text)['status'] or original.get('conflicting_statuses'):
                    raise HTTPException(409,'Use the ASN status from the original document')
        existing=c.execute('SELECT id,po_id,document_type FROM po_documents WHERE sha256=? AND deleted_at IS NULL',(r['sha256'],)).fetchone()
        gr=goods_receipt.parse(r['extracted']) if value.kind=='GR' else None
        if value.evidence_only and (not gr or gr['po']!=po['number'] or not closed_lines(c,gr)):
            raise HTTPException(409,'Check the PO and open quantities')
        if gr:
            if c.execute('SELECT 1 FROM gr_files WHERE number=? UNION SELECT 1 FROM gr_postings WHERE number=?',(gr['number'],gr['number'])).fetchone():
                raise HTTPException(409,'GR already saved')
            permitted(request.state.user,'invoice_edit')
            if value.text!=r['extracted']:
                # Browser textareas normalize line endings and omit some control characters.
                if value.text.split()!=r['extracted'].split():
                    raise HTTPException(409,'Use the original GR text for automatic reconciliation')
        if existing:
            if existing['po_id']!=value.po_id:raise HTTPException(409,'This document is already attached to another PO')
            result='Already attached; no duplicate changes applied'
            if gr and existing['document_type']=='GR' and not c.execute('SELECT 1 FROM receipt_gr WHERE document=?',(existing['id'],)).fetchone():
                result='GR saved as evidence' if value.evidence_only else goods_receipt.reconcile(c,gr,po,existing['id'],request.state.user['username'])
                record(c,request.state.user,'GR reconciled',result,value.po_id)
            elif value.kind=='Full invoice' and r['result'] not in ('', 'Document attached') and not r['result'].startswith(('Booked ','Review','Comparison matched')):
                result=r['result']
            elif value.kind=='Full invoice':
                result=apply_full_invoice(c,existing['id'],value.po_id,value.text,request.state.user,comparison)
            elif r['state']=='needs_review' and value.kind in ('ASN','Odoo Invoice'):
                result=apply_evidence(c,existing['id'],value.po_id,value.kind,value.text,request.state.user,confirmed=True)
        else:
            content=r['content']
            if not content.startswith((b'%PDF-',b'\x89PNG',b'\xff\xd8')):raise HTTPException(422,'Use the workbook review workflow for Excel files')
            stored=secrets.token_hex(16)+('.pdf' if content.startswith(b'%PDF-') else '.png' if content.startswith(b'\x89PNG') else '.jpg')
            path=DOCS/stored
            path.write_bytes(content)
            try:
                doc_id=c.execute('INSERT INTO po_documents(po_id,filename,stored_name,sha256,document_type) VALUES(?,?,?,?,?)',(value.po_id,r['filename'],stored,r['sha256'],value.kind)).lastrowid
                result='Document attached'
                if gr:
                    result='GR saved as evidence' if value.evidence_only else goods_receipt.reconcile(c,gr,po,doc_id,request.state.user['username'])
                elif value.kind=='GR':
                    result='Document attached · GR quantities unverified'
                if value.kind in ('ASN','Odoo Invoice'):
                    result=apply_evidence(c,doc_id,value.po_id,value.kind,value.text,request.state.user,confirmed=True)
                if value.kind=='Full invoice':result=apply_full_invoice(c,doc_id,value.po_id,value.text,request.state.user,comparison)
                record(c,request.state.user,'Document submitted',f"{r['filename']}: {result}",value.po_id)
            except Exception:
                path.unlink(missing_ok=True)
                raise
        if gr:
            c.execute('INSERT INTO gr_files VALUES(?,?,?)',(gr['number'],existing['id'] if existing else doc_id,value.evidence_only))
        state = 'needs_review' if result.startswith(('Review','Awaiting')) else 'completed'
        c.execute("UPDATE upload_reviews SET state=?,kind=?,po_id=?,result=? WHERE id=?",(state,value.kind,value.po_id,result,review_id))
        if gr and state=='completed':
            from summaries import operational
            operational(c,r['sha256'],request.state.user['username'],po['number'],'Evidence' if value.evidence_only else 'GR',gr=gr)
        # Original extraction remains immutable; corrections are retained in the audit.
        if value.text!=r['extracted']:
            c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'upload:review_correction',json.dumps({'upload_id':review_id,'reviewed_text':value.text})))
    return {'result':result,'state':state}

class WorkbookApproval(BaseModel):
    kind:str
    counted_at:str=''
    fingerprint:str=''

@app.post('/api/uploads/{review_id}/workbook-submit')
async def submit_workbook(review_id:int,value:WorkbookApproval,request:Request):
    access(request)
    from updates import sync_inventory,seed_apply
    from intake import payment_advice
    from datetime import datetime
    from starlette.datastructures import UploadFile as StoredUpload
    with db() as c:
        row=get_review(c,review_id,request.state.user)
        if row['state']=='completed':return {'duplicate':True,'result':row['result']}
        content=row['content'];filename=row['filename']
    from release_ops import odoo_source
    if row['kind']=='odoo' or odoo_source(content):
        raise HTTPException(422,'Use Compare Odoo to review physical quantities before approval')
    upload=StoredUpload(io.BytesIO(content),filename=filename)
    if value.kind=='inventory':
        try:counted=datetime.fromisoformat(value.counted_at.replace('Z','+00:00'))
        except ValueError:raise HTTPException(422,'Enter the warehouse count time')
        result=await sync_inventory(request,upload,counted)
    elif value.kind=='payment':result=await payment_advice(request,upload)
    elif value.kind in ('due_region','masterlist','sial_formatted'):
        result=await seed_apply(value.kind,request,upload,value.fingerprint)
    else:raise HTTPException(422,'Unsupported workbook type')
    state='needs_review' if result.get('conflicts') else 'completed'
    with db() as c:
        c.execute('UPDATE upload_reviews SET kind=?,state=?,result=? WHERE id=?',(value.kind,state,json.dumps(result),review_id))
        record(c,request.state.user,'Workbook updated',filename+' · '+state)
    return result


@app.delete('/api/uploads/{review_id}')
def delete_upload(review_id:int,request:Request):
    access(request)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        review=get_review(c,review_id,request.state.user)
        linked=c.execute('SELECT id,document_type,evidence FROM po_documents WHERE sha256=? AND deleted_at IS NULL',(review['sha256'],)).fetchall()
        if linked and not request.state.user['is_admin']:
            raise HTTPException(403,'An admin must remove a file already attached to a PO')
        if c.execute('SELECT 1 FROM tickets WHERE review=? UNION SELECT 1 FROM advice_sources WHERE review=?',(review_id,review_id)).fetchone():
            raise HTTPException(409,'Linked evidence')
        if any(c.execute('SELECT 1 FROM receipt_gr WHERE document=? UNION SELECT 1 FROM gr_files WHERE document=?',(d['id'],d['id'])).fetchone() for d in linked):
            raise HTTPException(409,'This GR is linked to a recorded receipt')
        if any(d['document_type'] in ('ASN','Odoo Invoice') and d['evidence'] and 'Booked' in d['evidence'] for d in linked):
            raise HTTPException(409,'This file created a booking. Correct or return the booking before removing its evidence.')
        c.execute('UPDATE upload_reviews SET deleted_at=CURRENT_TIMESTAMP,state="deleted" WHERE id=?',(review_id,))
        for doc in linked:c.execute('UPDATE po_documents SET deleted_at=CURRENT_TIMESTAMP WHERE id=?',(doc['id'],))
        record(c,request.state.user,'Upload removed',review['filename']+' · hidden from active records',review['po_id'])
    return {'ok':True,'linked_documents':len(linked)}

@app.post('/api/uploads/convert-numbers')
async def convert_numbers(request:Request,file:UploadFile=File(...)):
    access(request)
    from numbers_region import convert
    from starlette.concurrency import run_in_threadpool
    result=await run_in_threadpool(convert,await read_upload(file))
    return Response(result,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
