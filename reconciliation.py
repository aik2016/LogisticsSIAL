"""Dated, read-only source records. Only an explicit, revalidated submission
approval can advance a GR-issued invoice. Financial clearing stays separate."""
import hashlib, io, json, re, ssl, imaplib, email, email.policy, zipfile
from email.utils import parseaddr
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation

from urllib.parse import quote
from fastapi import Request, UploadFile, HTTPException
from fastapi.responses import Response
from openpyxl import load_workbook
from app import app, db, rows
from studio import admin
from followup import balances

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY,kind TEXT,name TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,
        actor TEXT,digest TEXT UNIQUE,raw BLOB,records TEXT);
    CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY,source INTEGER,idx INTEGER,signature TEXT,
        outcome TEXT,note TEXT,actor TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX IF NOT EXISTS decision_key ON decisions(signature);
    CREATE TABLE IF NOT EXISTS submissions(sap TEXT PRIMARY KEY,local_id INTEGER UNIQUE,source INTEGER,idx INTEGER);
    """)

formats={
 'Orders':('Purchasing_Document','Po_Item','Ordered_Quantity','Gr_Qty','Remaining_Qty','Procstate_name'),
 'Invoices':('Invoice_number','Supplier_invoice_number','Status','Invoice_Amount','Posting_Date'),
 'Receipts':('Gr_number','Po_number','Po_line_item','Quantity','Gr_type'),
 'Inventory':('Trade','Plant','Supplier_batch_number','ActualDeliveredQty','ConsumedQty','WH_ID'),
 'Accounts':('Document_number','Document_type','Clearing_status','Amount_in_local_currency','Reference'),
 'MGR':('Number','SAP Number','Combined IR number','PO Number','Invoice Status','Total Amount')
}
def digest(b):return hashlib.sha256(b).hexdigest()
def norm(v):return re.sub(r'[-/\s]','',v.upper())
def parse_book(raw):
    try:
        if sum(e.file_size for e in zipfile.ZipFile(io.BytesIO(raw)).infolist())>40000000:raise ValueError
        wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        it=wb.active.values
        headers=[str(v or '').strip() for v in next(it,())]
        kind=next((k for k,fields in formats.items() if set(fields)<=set(headers)),None)
        if not kind:return None,[]
        if len(set(filter(bool,headers)))!=sum(map(bool,headers)):raise ValueError
        result=[]
        for row in it:
            if not any(str(v).strip() for v in row if v is not None) or str(row[0]).startswith('©'):continue
            result.append({h:str(v if v is not None else '').strip() for h,v in zip(headers,row) if h})
            if len(result)>25000:raise ValueError
        if not result:raise ValueError
        return kind,result
    except Exception:raise HTTPException(422,'Invalid, empty or oversized workbook')

def store(c,kind,name,raw,records,user):
    if kind!='Mail':
        # XLSX ZIP timestamps and author metadata change across downloads.
        if not c.in_transaction: c.execute('BEGIN IMMEDIATE')
        previous=c.execute('SELECT id FROM evidence WHERE kind=? AND records=? LIMIT 1',(kind,json.dumps(records))).fetchone()
        if previous:return dict(id=previous[0],kind=kind,duplicate=True)
    key=digest(raw)
    cur=c.execute('INSERT OR IGNORE INTO evidence(kind,name,actor,digest,raw,records) VALUES(?,?,?,?,?,?)',
                  (kind,name,user,key,raw,json.dumps(records)))
    return dict(id=c.execute('SELECT id FROM evidence WHERE digest=?',(key,)).fetchone()[0],kind=kind,duplicate=not cur.rowcount)

@app.post('/api/reference')
def ingest(request:Request,file:UploadFile,force:bool=False):
    admin(request)
    raw=file.file.read(16000001)
    if len(raw)>16000000:raise HTTPException(413)
    if force and file.filename.lower().endswith('.eml'):
        if request.state.user['username']!='admin':raise HTTPException(403,'Primary admin only')
        try:kind,items='Mail',[mail_record(raw)]
        except Exception:raise HTTPException(422,'Check email format')
    else:kind,items=parse_book(raw)
    if not kind:
        if force:raise HTTPException(422,'Unknown NUPCO columns')
        return {}
    with db() as c:return store(c,kind,file.filename,raw,items,request.state.user['username'])

@app.get('/api/reference')
def library(request:Request):
    admin(request)
    with db() as c:
        files=rows(c,"""SELECT id,kind,name,actor,stamp,json_array_length(records) n,
         CASE WHEN kind='Mail' THEN json_extract(records,'$[0].Suggestion') END mail FROM evidence ORDER BY id DESC""")
        waiting=rows(c,"""SELECT p.number po,i.number invoice,g.number gr,i.gr_at,i.value
        FROM invoices i JOIN pos p ON p.id=i.po_id LEFT JOIN gr_postings g ON g.invoice=i.id
        WHERE i.status='gr_issued' ORDER BY i.gr_at""")
        history=rows(c,'SELECT * FROM decisions ORDER BY id DESC LIMIT 500')
        if request.state.user['username']!='admin':
            mail={x['id'] for x in files if x['kind']=='Mail'}
            files=[x for x in files if x['id'] not in mail]
            history=[x for x in history if x['source'] not in mail]
        return dict(files=files,waiting=waiting,history=history)

def source(c,key):
    r=c.execute('SELECT * FROM evidence WHERE id=?',(key,)).fetchone()
    if not r:raise HTTPException(404)
    return r

@app.get('/api/reference/{key}/file')
def download(key:int,request:Request):
    admin(request)
    with db() as c:
        r=source(c,key)
        return Response(r['raw'],media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(r['name'],safe='')})

def identity(k,r):
    fields={'Orders':['Purchasing_Document','Po_Item'],'Receipts':['Gr_number','Po_number','Po_line_item'],
        'Inventory':['Trade','Plant','Stor_Loc','WH_ID','Supplier_batch_number'],'Mail':['Message']}
    return tuple(r[x] for x in (fields[k] if k in fields else formats[k][:1]))

def compare(c,key):
    src=source(c,key)
    k=src['kind']
    items=json.loads(src['records'])
    prev=c.execute('SELECT id,records FROM evidence WHERE kind=? AND id<? ORDER BY id DESC LIMIT 1',(k,key)).fetchone() if k!='Mail' else None
    prior=defaultdict(list)
    if prev:
        for r in json.loads(prev[1]):prior[identity(k,r)].append(r)
    counts=Counter(identity(k,r) for r in items)
    refs=Counter(norm(r.get('Supplier_invoice_number','')) for r in items)
    decisions=dict(c.execute('SELECT signature,outcome FROM decisions ORDER BY id'))
    invoices=defaultdict(list)
    for i in rows(c,"""SELECT i.*,p.number po,g.number gr,g.supplier_ref,(SELECT amount/100.0 FROM gr_amounts WHERE invoice=i.id) gr_value FROM invoices i JOIN pos p ON p.id=i.po_id
        LEFT JOIN gr_postings g ON g.invoice=i.id WHERE i.status!='cancelled'"""):
        for ref in {norm(i['number']),norm(i['reference_number'] or ''),norm(i['supplier_ref'] or '')}:
            if ref:invoices[ref].append(i)
    lines=defaultdict(list)
    if k=='Orders':
        known={p[0] for p in c.execute('SELECT number FROM pos')}
        for l in balances(c)[0]:lines[l['number'],l['line_no'].split('-')[0].lstrip('0')].append(l)
    newer={}
    if k in ('Invoices','Mail'):
        for report in c.execute("SELECT records FROM evidence WHERE kind='Invoices' AND id>?",(key,)):
            for entry in json.loads(report[0]):newer[entry['Invoice_number']]=entry
    recorded=dict(c.execute('SELECT sap,local_id FROM submissions'))
    result=[]
    for idx,r in enumerate(items):
        ident=identity(k,r)
        old=prior.get(ident,[])
        change='Baseline' if not prev else 'New' if not old else 'Ambiguous' if len(old)>1 or counts[ident]>1 else 'Same' if old[0]==r else 'Changed'
        po=r.get('Purchasing_Document') or r.get('Po_number') or r.get('PO Number','')
        state='Reference'
        local=''
        target=None
        if k=='Inventory':
            state='Reference' if r.get('Status')=='Valid' else 'Review'
        if k=='Orders':
            group=lines[po,r['Po_Item'].lstrip('0')]
            if group:local=sum(l['remaining'] for l in group)
            try:
                sap=Decimal(r['Remaining_Qty'])
                if not sap.is_finite() or sap<0 or sap!=int(sap):state='Invalid quantity'
                elif 'reject' in r['Procstate_name'].lower():state='Rejected by SAP'
                elif not group:state='Missing line' if po in known else 'Missing PO'
                elif sap==local==0:state='Completed'
                elif any(l['archived'] or l['status'] in ('paid','cancelled') for l in group):state='Closed in Sial'
                elif sap==local:state='Match'
                elif sap<sum(l['reserved'] for l in group):state='Below reserved quantity'
                elif len(group)>1:state='Split schedule'
                elif r['Ordered_Quantity'] in ('1','1.000'):state='Check single unit'
                else:state='Difference'
            except InvalidOperation:state='Invalid quantity'
        elif k=='Receipts':
            matches=c.execute("""SELECT p.number,l.line_no,sum(il.quantity) FROM gr_postings g JOIN invoices i ON i.id=g.invoice
              JOIN pos p ON p.id=i.po_id JOIN invoice_lines il ON il.invoice_id=i.id JOIN po_lines l ON l.id=il.po_line_id
              WHERE g.number=? GROUP BY l.id""",(r['Gr_number'],))
            found=[q for num,line,q in matches if num==po and line.lstrip('0')==r['Po_line_item'].lstrip('0')]
            state='Missing line'
            if found:
                local=sum(found)
                try:state='Match' if Decimal(r['Quantity'])==local and r['Gr_type']=='GR' else 'Difference'
                except InvalidOperation:state='Review'
        elif k in ('Invoices','Mail','MGR','Accounts'):
            ref=norm(r.get('Supplier_invoice_number') or r.get('Combined IR number') or r.get('Reference',''))
            sap=r.get('Invoice_number','')
            candidates=invoices[ref]
            state='Review'
            if len(candidates)==1:
                i=candidates[0]
                local=f"{i['po']} · {i['number']} · {i['status']} · {i['gr_value'] or i['value']}"
                conflict=bool(po and po!=i['po'] or r.get('GR') and r['GR']!=i['gr'])
                po=po or i['po']
                if k=='Accounts':
                    state='Review' if r['Clearing_status']=='Cleared' and i['status']!='paid' else 'Reference'
                if k=='MGR' and not conflict:state='Reference'
                if not conflict and k in ('Invoices','Mail') and sap.isdigit() and r.get('Status')=='Submitted' and refs[ref]==1:
                    try:
                        valid=(k=='Mail' and bool(r['GR'] and r['PO Number'] and i['gr'])) or (k=='Invoices' and r.get('Vendor')=='401301' and Decimal(str(i['gr_value'] or i['value']))==Decimal(r['Invoice_Amount'])>0)
                    except InvalidOperation:valid=False
                    if sap in newer and newer[sap]!=r:state='Review'
                    elif recorded.get(sap)==i['id']:state='Recorded'
                    elif valid and i['status']=='gr_issued' and sap not in recorded and i['id'] not in recorded.values():
                        state='Ready'
                        target=i['id']
        if counts[ident]>1 or not all(ident):state='Review';target=None
        if k=='Orders':
            if counts[ident]>1:state='Duplicate SAP line'
            if not all(ident):state='Incomplete reference'
        sig=digest(json.dumps([k,r,local,state],sort_keys=True).encode())
        result.append(dict(idx=idx,row=r,change=change,prior=old[0] if change=='Changed' else {},po=po,local=local,state=state,target=target,sig=sig,decision=decisions.get(sig,'')))
        if k=='Orders' and group:
            result[-1]['sku']=', '.join(sorted(set(l['item_code'] for l in group)))
            if len(group)==1:result[-1]['line_id']=group[0]['id']
    return dict(items=result,previous=prev[0] if prev else None,absent=[r for ident,v in prior.items() if ident not in counts for r in v])

@app.get('/api/reference/{key}')
def inspect(key:int,request:Request):
    admin(request)
    with db() as c:return compare(c,key)

@app.post('/api/reference/{key}')
def decide(key:int,request:Request,v:dict):
    admin(request)
    outcome=v.get('outcome')
    if outcome not in ('Approve','Reject','Later','Investigate','Ignore','Verified'):raise HTTPException(422)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        from system_settings import allowed
        if not allowed(c,request.state.user,{'Approve':'approve','Reject':'reject'}.get(outcome,'edit')):
            raise HTTPException(403,'Review action restricted')
        reports={}
        for choice in v['choices']:
            selected=choice.get('source',key)
            if selected!=key and (source(c,key)['kind']!='Mail' or source(c,selected)['kind']!='Mail'):raise HTTPException(422)
            if selected not in reports:reports[selected]=compare(c,selected)['items']
            items=reports[selected]
            if not 0<=choice['idx']<len(items):raise HTTPException(422)
            x=items[choice['idx']]
            if x['sig']!=choice['sig'] or x['decision']!=choice['decision']:raise HTTPException(409,'Refresh comparison')
            if outcome=='Approve':
                if x['state']!='Ready' or x['decision'] in ('Reject','Ignore','Approve'):raise HTTPException(409)
                if c.execute("SELECT 1 FROM submissions WHERE sap=? OR local_id=?",(x['row']['Invoice_number'],x['target'])).fetchone():raise HTTPException(409,'Duplicate')
                if not c.execute("UPDATE invoices SET status='uploaded' WHERE id=? AND status='gr_issued'",(x['target'],)).rowcount:raise HTTPException(409)
                c.execute('INSERT INTO submissions VALUES(?,?,?,?)',(x['row']['Invoice_number'],x['target'],selected,x['idx']))
                c.execute("""UPDATE pos SET invoice_status='invoiced_up' WHERE number=? AND status='gr_issued' AND invoice_status NOT IN ('paid','partially_paid') AND NOT EXISTS
                 (SELECT 1 FROM invoices WHERE po_id=pos.id AND status IN ('gr_issued','delivered','booked','dispatched'))""",(x['po'],))
            c.execute('INSERT INTO decisions(source,idx,signature,outcome,note,actor) VALUES(?,?,?,?,?,?)',
                (selected,x['idx'],x['sig'],outcome,v.get('note',''),request.state.user['username']))
    return {'ok':True}

def mail_record(raw):
    from operations import email_text
    msg=email.message_from_bytes(raw,policy=email.policy.default)
    body=email_text(raw)
    subject=str(msg['Subject'] or '')
    def field(label,pattern=r'\d{10}'):
        values=re.findall(label+r'\s*:\s*('+pattern+r')(?!\w)',body,re.I)
        return values[0] if len(values)==1 else ''
    sap=field('NUPCO Invoice Number')
    ref=field('SUS Invoice Number',r'[\w/-]+')
    po=field('PO Number')
    gr=field('S4 HANA GR Number')
    confirmed=bool(sap and ref and gr and po and sap in subject and 'received your claim' in body.lower())
    action='Invoice submission' if confirmed else 'Review'
    if not confirmed:
        for token in ('SADA','Penalty','Payment','Invoice','GR','ASN','PO','Shipment'):
            if re.search(r'\b'+token+r'\b',subject+' '+body,re.I):action=token;break
        nums=set(re.findall(r'\b(?:300|460|430)\d{7}\b',subject+' '+body))
        if len(nums)==1 and not po:po=nums.pop()
    return dict(Message=str(msg['Message-ID'] or digest(raw)),Subject=subject,Sender=parseaddr(str(msg['From']))[1],
        Date=str(msg['Date']),Suggestion=action,Invoice_number=sap,Supplier_invoice_number=ref,
        GR=gr,Status='Submitted' if confirmed else '',Attachments=', '.join(p.get_filename() or '?' for p in msg.iter_attachments()),
        Body=body[:12000],**{'PO Number':po})

@app.post('/api/mail/sync')
def sync(request:Request,v:dict):
    admin(request)
    import os
    v=dict(address=os.getenv('TITAN_ACCOUNT'),password=os.getenv('TITAN_PASSWORD'),senders=os.getenv('TITAN_SENDERS',''))
    folder=os.getenv('TITAN_FOLDER','INBOX')
    senders={s.strip().lower() for s in v.get('senders','').split(',') if s.strip()}
    if any(not isinstance(v.get(field),str) or re.search(r'[\r\n]',v[field]) for field in ('address','password')):raise HTTPException(422,'Invalid credentials')
    if not senders or not re.fullmatch(r'[\w ./-]{1,100}',folder,re.ASCII):raise HTTPException(422,'Check folder and senders')
    imported=skipped=failed=0
    try:
        with imaplib.IMAP4_SSL('imap.titan.email',993,ssl_context=ssl.create_default_context(),timeout=15) as m:
            m.login(v['address'],v['password'])
            if m.select('"'+folder+'"',readonly=True)[0]!='OK':raise ValueError
            status,ids=m.uid('search',None,'ALL')
            if status!='OK':raise ValueError
            for uid in ids[0].split()[-100:]:
                try:
                    head=m.uid('fetch',uid,'(BODY.PEEK[HEADER.FIELDS (FROM)] RFC822.SIZE)')[1][0]
                    sender=parseaddr(str(email.message_from_bytes(head[1])['From']))[1].lower()
                    if sender not in senders and '@'+sender.split('@')[-1] not in senders:continue
                    if int(re.search(rb'RFC822.SIZE (\d+)',head[0])[1])>10000000:failed+=1;continue
                    raw=m.uid('fetch',uid,'(BODY.PEEK[])')[1][0][1]
                    r=mail_record(raw)
                    with db() as c:
                        entry=store(c,'Mail',r['Subject']+'.eml',raw,[r],request.state.user['username'])
                    if entry['duplicate']:skipped+=1
                    else:imported+=1
                except Exception:failed+=1
    except Exception:raise HTTPException(422,'Titan connection failed. Check IMAP access, account and folder.')
    return dict(imported=imported,duplicates=skipped,failed=failed)

@app.get('/api/reference/{key}/attachment/{idx}')
def attachment(key:int,idx:int,request:Request):
    admin(request)
    with db() as c:r=source(c,key)
    if r['kind']!='Mail':raise HTTPException(404)
    msg=email.message_from_bytes(r['raw'],policy=email.policy.default)
    parts=list(msg.iter_attachments())
    if not 0<=idx<len(parts):raise HTTPException(404)
    part=parts[idx]
    return Response(part.get_payload(decode=True) or b'',media_type='application/octet-stream',
        headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(part.get_filename() or 'attachment',safe='')})

@app.get('/api/review-board')
def board(request:Request,po:str=''):
    admin(request)
    with db() as c:
        waiting=rows(c,"""SELECT p.number PO,i.number Invoice,g.number GR,i.gr_at Day,coalesce(a.amount/100.0,nullif(i.value,0)) Amount
            FROM invoices i JOIN pos p ON p.id=i.po_id LEFT JOIN gr_amounts a ON a.invoice=i.id
            LEFT JOIN gr_postings g ON g.invoice=i.id WHERE i.status='gr_issued' ORDER BY i.gr_at""")
        mail=rows(c,"""SELECT id,name,stamp,json_extract(records,'$[0].Suggestion') action FROM evidence
         WHERE kind='Mail' AND (?='' OR json_extract(records,'$[0]."PO Number"')=?)
         AND (?<>'' OR NOT EXISTS(SELECT 1 FROM decisions WHERE source=evidence.id AND outcome NOT IN ('Later','Investigate')))
         ORDER BY id DESC""",(po,po,po))
        return dict(waiting=waiting,mail=mail if request.state.user['username']=='admin' else [])

@app.get('/api/mail/matches')
def mail_matches(request:Request):
    admin(request)
    with db() as c:
        result=[]
        for (key,) in c.execute("""SELECT id FROM evidence WHERE kind='Mail'
                AND json_extract(records,'$[0].Status')='Submitted' ORDER BY id DESC LIMIT 100"""):
            x=compare(c,key)['items'][0]
            if x['state']=='Ready' and not x['decision']:result.append(dict(x,source=key))
        count=Counter(x['target'] for x in result)
        sap=Counter(x['row']['Invoice_number'] for x in result)
        return [x for x in result if count[x['target']]==1 and sap[x['row']['Invoice_number']]==1]
