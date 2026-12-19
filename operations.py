"""Follow-up records. Advice is recorded separately from bank confirmation."""
import io, re, zipfile, json, hashlib
from datetime import datetime
from datetime import date
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from decimal import Decimal
from fastapi import Request, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from app import app, db, rows
from problems import audit
from intake import ROW, historical_rows, accounting
from upload_workspace import get_review
from updates import DOCS, document_access

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS tickets(
      ticket TEXT PRIMARY KEY, problem INTEGER REFERENCES po_problems(id), gr TEXT,
      submitted TEXT, followup TEXT, review INTEGER UNIQUE);
    CREATE TABLE IF NOT EXISTS gr_files(
      number TEXT PRIMARY KEY, document INTEGER UNIQUE, evidence_only INTEGER);
    CREATE TABLE IF NOT EXISTS advice_sources(batch INTEGER PRIMARY KEY, review INTEGER UNIQUE);
    CREATE TABLE IF NOT EXISTS allocation(
      payment TEXT, doc TEXT, invoice TEXT, reference TEXT, posting TEXT, issued TEXT,
      bank_date TEXT, confirmed_by TEXT, PRIMARY KEY(payment,doc,invoice));
    CREATE TABLE IF NOT EXISTS bills(
      po_id INTEGER, invoice TEXT, due INTEGER, adjustment INTEGER DEFAULT 0,
      reason TEXT DEFAULT '', PRIMARY KEY(po_id,invoice));
    """)


def require(ok, message):
    if not ok:
        raise HTTPException(409,message)


class MailTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('tr','p','br'):self.parts.append('\n')
        if tag in ('td','th'):self.parts.append(' ')
    def handle_data(self,data):
        self.parts.append(data.replace('\n',' '))


def email_text(content):
    part=BytesParser(policy=policy.default).parsebytes(content).get_body(('html','plain'))
    require(part,'Missing email body')
    if part.get_content_type()=='text/plain':return part.get_content()
    parser=MailTable()
    parser.feed(part.get_content())
    return ''.join(parser.parts)


def ticket_info(text):
    def find(pattern):
        values=set(re.findall(pattern,text,re.I))
        return values.pop() if len(values)==1 else ''
    return dict(ticket=find(r'(?:ticket\s*(?:ID)?\s*[:# ]*|tickets/)(\d{3,12})\b'),
                po=find(r'\b(?:PO|purchase order)\s*[:# ]*(\d{10})\b'),
                gr=find(r'\bGR\s*(?:document)?\s*[:# ]*(\d{10})\b'))


class Ticket(BaseModel):
    ticket:str
    po:str
    gr:str=''
    remarks:str
    submitted:date
    followup:date
    review:int|None=None
    problem:int|None=None


@app.post('/api/problems/sada/link')
def link_ticket(v:Ticket,request:Request):
    ticket=v.ticket.strip().rstrip('/').split('/')[-1].lstrip('#')
    require(re.fullmatch('[0-9]{3,12}',ticket) and v.remarks.strip(),'Check ticket and description')
    require(not v.gr or re.fullmatch('[0-9]{10}',v.gr),'Check GR')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        po=c.execute('SELECT id FROM pos WHERE number=?',(v.po,)).fetchone()
        require(po,'Unknown PO')
        require(not c.execute('SELECT 1 FROM tickets WHERE ticket=?',(ticket,)).fetchone(),'Ticket already linked')
        pid=v.problem
        if pid:
            require(c.execute('SELECT 1 FROM po_problems WHERE id=? AND po_id=? AND status!="resolved"',(pid,po[0])).fetchone(),'Check open problem')
            c.execute("UPDATE po_problems SET status='awaiting_nupco' WHERE id=?",(pid,))
        else:
            pid=c.execute("""INSERT INTO po_problems(po_id,category,severity,status,remarks)
                 VALUES(?,?,'medium','awaiting_nupco',?)""",(po[0],'delivery' if v.gr else 'manual',v.remarks)).lastrowid
        if v.review:
            r=get_review(c,v.review,request.state.user)
            require(r['state']!='completed','Already attached')
            info=ticket_info(r['extracted'])
            require(info['po'] in ('',v.po) and info['ticket'] in ('',ticket),'Check ticket source')
            c.execute('INSERT INTO problem_files(problem_id,filename,content) VALUES(?,?,?)',(pid,r['filename'],r['content']))
            c.execute("UPDATE upload_reviews SET state='completed',po_id=?,kind='SADA',result=? WHERE id=?",(po[0],ticket,v.review))
        c.execute('INSERT INTO tickets VALUES(?,?,?,?,?,?)',(ticket,pid,v.gr,str(v.submitted),str(v.followup),v.review))
        audit(c,request,pid,'ticket',v.model_dump(mode='json'))
        return {'id':pid}


@app.get('/api/documents/archive/{po_id}/zip')
def archive(po_id:int,request:Request):
    buf=io.BytesIO()
    with db() as c,zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for d in c.execute('SELECT id FROM po_documents WHERE po_id=? AND deleted_at IS NULL',(po_id,)):
            row=document_access(c,d[0],request)
            path=DOCS/row['stored_name']
            require(path.is_file(),'Missing original file')
            z.write(path,str(d[0])+'_'+re.sub(r'[/\\]','_',row['filename']))
    return Response(buf.getvalue(),media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="PO-{po_id}.zip"'})


def parse_advice(r):
    if r['filename'].lower().endswith('.xlsx'):
        for p,d,i,a,c,n,_ in historical_rows(r['content']):
            require(str(c).upper()=='SAR','Only SAR supported')
            yield [str(p),str(d),str(i),str(a),str(n),'','','']
        return
    for raw in r['extracted'].splitlines():
        line=' '.join(raw.replace('|',' ').split())
        m=ROW.fullmatch(line)
        if m:
            p,d,i,a,_,n=m.groups()
            yield [p,d,i,a,n,*line.split()[4:7]]
        elif re.search(r'^20\d\d\s+\d|\bSAR\s+\d',line,re.I):
            raise HTTPException(422,'Unreadable payment row. Use original email or spreadsheet.')


def cents(value):
    s=str(value).strip()
    require(re.fullmatch(r'(?:\d{1,10}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d{1,2})?',s),'Check SAR amount')
    return int(Decimal(s.replace(',',''))*100)


def preview(c,r):
    output=[]
    seen=set()
    for p,d,i,a,n,posting,issued,ref in parse_advice(r):
        key=(p,d,i)
        require(all(re.fullmatch('[0-9]{10}',x) for x in (*key,n)) and cents(a)>0,'Check identifiers and amount')
        po=c.execute('SELECT * FROM pos WHERE number=?',(n,)).fetchone()
        prior=c.execute('SELECT * FROM advice_receipts WHERE payment_doc=? AND document_no=? AND invoice_no=?',key).fetchone()
        require(key not in seen,'Repeated payment row')
        seen.add(key)
        if prior:
            require(po and prior['po_id']==po['id'] and prior['cents']==cents(a),'Conflicting receipt')
            continue
        require(po,'Unknown PO '+n)
        bill=c.execute('SELECT due FROM bills WHERE po_id=? AND invoice=?',(po['id'],i)).fetchone()
        found=c.execute("SELECT value FROM invoices WHERE po_id=? AND number IN (?,?) AND value>0",(po['id'],i,ref)).fetchall()
        due=bill[0] if bill else round(found[0][0]*100) if len(found)==1 else None
        output.append(dict(payment=p,document=d,invoice=i,amount=cents(a),po=n,pid=po['id'],posting=posting,issued=issued,reference=ref,due=due))
    require(output,'Duplicate advice or no readable rows')
    return output


@app.get('/api/payment-advice/review/{rid}')
def payment_preview(rid:int,request:Request):
    accounting(request.state.user)
    with db() as c:return preview(c,get_review(c,rid,request.state.user))


def discrepancy(c,pid,i,request):
    due=c.execute('SELECT due-adjustment FROM bills WHERE po_id=? AND invoice=?',(pid,i)).fetchone()[0]
    paid=c.execute('SELECT sum(cents) FROM advice_receipts WHERE po_id=? AND invoice_no=?',(pid,i)).fetchone()[0]
    key=f'advice:{pid}:{i}'
    if paid!=due:
        c.execute("""INSERT INTO po_problems(po_id,category,severity,remarks,source_key)
          VALUES(?,'payment','high',?,?) ON CONFLICT(source_key) DO UPDATE SET
          status=CASE WHEN status='resolved' THEN 'open' ELSE status END,resolved_at=NULL""",(pid,'Invoice '+i,key))
    problem=c.execute('SELECT id FROM po_problems WHERE source_key=?',(key,)).fetchone()
    if problem:
        c.execute("UPDATE po_problems SET expected=?,actual=?,impact=? WHERE id=?",(str(due/100),str(paid/100),(due-paid)/100,problem[0]))
        audit(c,request,problem[0],'payment',dict(expected=due,paid=paid))


@app.post('/api/payment-advice/review/{rid}')
def approve(rid:int,values:list[dict],request:Request):
    accounting(request.state.user)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=get_review(c,rid,request.state.user)
        require(r['state']!='completed','Already approved')
        remaining=[]
        digest=r['sha256']
        if values and 'index' in values[0]:
            lines=payment_lines(c,r)
            ids=[x['index'] for x in values]
            require(len(set(ids))==len(ids) and all(isinstance(i,int) and 0<=i<len(lines) for i in ids),'Check selection')
            selected=[lines[i] for i in ids]
            remaining=[s for i,s in enumerate(lines) if i not in ids]
            require(all(ROW.fullmatch(s) for s in selected),'Check payment fields')
            require(not r['filename'].lower().endswith('.xlsx'),'Use workbook preview')
            for s in selected:
                try:
                    for dt in s.split()[4:6]:datetime.strptime(dt.replace('/','.'),'%d.%m.%Y')
                except ValueError:raise HTTPException(422,'Check date')
            r=dict(r,extracted='\n'.join(selected))
            digest=hashlib.sha256((digest+r['extracted']).encode()).hexdigest()
        records=preview(c,r)
        require(len(records)==len(values),'Refresh payment preview')
        batch=c.execute('INSERT OR IGNORE INTO advice_batches(actor_id,sha256) VALUES(?,?)',(request.state.user['id'],digest))
        require(batch.rowcount,'Duplicate payment')
        bid=batch.lastrowid
        if c.execute('SELECT 1 FROM advice_sources WHERE review=?',(rid,)).fetchone():
            c.execute('INSERT INTO extra_sources VALUES(?,?)',(bid,rid))
        else:c.execute('INSERT INTO advice_sources VALUES(?,?)',(bid,rid))
        touched=set()
        for x,value in zip(records,values):
            p,d,i,pid=x['payment'],x['document'],x['invoice'],x['pid']
            require(value.get('row')==x,'Payment changed. Refresh')
            due=cents(value.get('due'))
            require(due and (not x['due'] or x['due']==due),'Check invoice payable amount')
            c.execute('INSERT OR IGNORE INTO bills(po_id,invoice,due) VALUES(?,?,?)',(pid,i,due))
            require(c.execute('SELECT due FROM bills WHERE po_id=? AND invoice=?',(pid,i)).fetchone()[0]==due,'Conflicting invoice totals')
            c.execute('INSERT INTO advice_receipts VALUES(?,?,?,?,?,NULL,?)',(p,d,i,pid,x['amount'],bid))
            c.execute('INSERT INTO allocation VALUES(?,?,?,?,?,?,NULL,NULL)',(p,d,i,x['reference'],x['posting'],x['issued']))
            touched.add((pid,i))
        for pid,i in touched:discrepancy(c,pid,i,request)
        for pid in {x[0] for x in touched}:
            po=c.execute('SELECT * FROM pos WHERE id=?',(pid,)).fetchone()
            total,old=c.execute('SELECT sum(cents),sum(CASE WHEN batch_id!=? THEN cents ELSE 0 END) FROM advice_receipts WHERE po_id=?',(bid,pid)).fetchone()
            require(round((po['paid_amount'] or 0)*100)==old and (old or po['invoice_status']!='paid'),'Reconcile previous payments first')
            target=round((po['value'] or 0)*100)-c.execute('SELECT coalesce(sum(adjustment),0) FROM bills WHERE po_id=?',(pid,)).fetchone()[0]
            state='paid' if target and total>=target else 'partially_paid'
            c.execute('UPDATE pos SET paid_amount=?,invoice_status=? WHERE id=?',(total/100,state,pid))
        if remaining:
            c.execute('INSERT OR REPLACE INTO payment_drafts VALUES(?,?)',(rid,json.dumps(remaining)))
            c.execute("UPDATE upload_reviews SET kind='payment' WHERE id=?",(rid,))
        else:c.execute("UPDATE upload_reviews SET state='completed',kind='payment',result='Approved' WHERE id=?",(rid,))
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'payment:approved',str(bid)))
        return {'posted':len(records),'remaining':len(remaining)}


@app.get('/api/payment-advice/ledger/list')
def ledger(request:Request):
    accounting(request.state.user)
    with db() as c:
        return rows(c,"""SELECT r.*,p.number,s.review,a.reference,a.posting,a.issued,a.bank_date,b.due,b.adjustment,b.reason
          FROM advice_receipts r JOIN pos p ON p.id=r.po_id
          LEFT JOIN (SELECT * FROM advice_sources UNION ALL SELECT * FROM extra_sources) s ON s.batch=r.batch_id
          LEFT JOIN allocation a ON a.payment=r.payment_doc AND a.doc=r.document_no AND a.invoice=r.invoice_no
          LEFT JOIN bills b ON b.po_id=r.po_id AND b.invoice=r.invoice_no ORDER BY r.batch_id DESC""")


@app.get('/api/payment-advice/source/{rid}')
def payment_source(rid:int,request:Request):
    accounting(request.state.user)
    with db() as c:
        r=c.execute('SELECT content,filename FROM upload_reviews JOIN advice_sources ON review=id WHERE id=?',(rid,)).fetchone()
        require(r,'Missing evidence')
        from urllib.parse import quote
        return Response(r[0],media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(r[1])})


@app.post('/api/payment-advice/bank/{batch}')
def confirm_bank(batch:int,when:date,request:Request):
    accounting(request.state.user)
    from app import business_today
    require(when<=business_today(),'Future bank date')
    with db() as c:
        change=c.execute("""UPDATE allocation SET bank_date=?,confirmed_by=? WHERE bank_date IS NULL AND
             (payment,doc,invoice) IN (SELECT payment_doc,document_no,invoice_no FROM advice_receipts WHERE batch_id=?)""",
             (str(when),request.state.user['username'],batch))
        require(change.rowcount,'No pending bank confirmation')
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'bank:confirmed',str(batch)))
        return {'confirmed':change.rowcount}


@app.post('/api/payment-advice/adjust/{pid}/{invoice}')
def adjust(pid:int,invoice:str,v:dict,request:Request):
    require(request.state.user['is_admin'],'Admin required')
    reason=str(v.get('reason','')).strip()
    amount=cents(v.get('amount'))
    with db() as c:
        cur=c.execute('UPDATE bills SET adjustment=?,reason=? WHERE po_id=? AND invoice=? AND due>=?',(amount,reason,pid,invoice,amount))
        require(cur.rowcount and reason,'Check deduction and reason')
        discrepancy(c,pid,invoice,request)
        c.execute('''UPDATE pos SET invoice_status=CASE WHEN value>0 AND round(paid_amount*100)+
            (SELECT sum(adjustment) FROM bills WHERE po_id=?)>=round(value*100) THEN 'paid' ELSE 'partially_paid' END WHERE id=?''',(pid,pid))
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'payment:adjust',f'{pid}/{invoice}/{amount}/{reason}'))
        return {'saved':True}


@app.get('/api/uploads/special/{rid}/fields')
def fields(rid:int,request:Request):
    from upload_workspace import access
    access(request)
    with db() as c:return ticket_info(get_review(c,rid,request.state.user)['extracted'])


@app.get('/api/payment-advice/reports/collections.xlsx')
def collections_export(request:Request,po_id:int|None=None):
    from openpyxl import Workbook
    from app import business_today
    from datetime import datetime
    book=Workbook()
    detail=book.active
    detail.title='Payments'
    detail.append(['PO','Invoice','Reference','Payment document','Document','Posting date','Advice SAR','Bank date'])
    summary=book.create_sheet('Invoices')
    summary.append(['PO','Invoice','Document date','Payable SAR','Deductions SAR','Advice SAR','Gap SAR','Age in days'])
    groups={}
    for row in ledger(request):
        if po_id is not None and row['po_id']!=po_id:continue
        detail.append([row['number'],row['invoice_no'],row['reference'],row['payment_doc'],row['document_no'],
                       row['posting'],row['cents']/100,row['bank_date']])
        key=(row['po_id'],row['invoice_no'])
        group=groups.setdefault(key,dict(row,total=0))
        group['total']+=row['cents']
    for row in groups.values():
        due=row['due']
        gap=None if due is None else due-row['adjustment']-row['total']
        age=None
        if gap and gap>0 and row['issued']:
            try:age=(business_today()-datetime.strptime(row['issued'].replace('/','.'),'%d.%m.%Y').date()).days
            except ValueError:pass
        summary.append([row['number'],row['invoice_no'],row['issued'],None if due is None else due/100,
                        (row['adjustment'] or 0)/100,row['total']/100,None if gap is None else gap/100,age])
    for sheet in book:
        sheet.freeze_panes='A2'
        sheet.auto_filter.ref=sheet.dimensions
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width=22
            for cell in col:
                if cell.data_type=='f':cell.data_type='s'
    output=io.BytesIO()
    book.save(output)
    return Response(output.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition':'attachment; filename="collections.xlsx"'})


def payment_lines(c,r):
    draft=c.execute('SELECT lines FROM payment_drafts WHERE review=?',(r['id'],)).fetchone()
    if draft:return json.loads(draft[0])
    lines=[' '.join(s.replace('|',' ').split()) for s in r['extracted'].splitlines()]
    return [s for s in lines if re.search(r'\d{6}|\bSAR\s+\d|^20\d\d\s+\d',s,re.I)] or ['']


@app.post('/api/payment-advice/rows/{rid}')
def check_rows(request:Request,rid:int,v:dict):
    accounting(request.state.user)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=get_review(c,rid,request.state.user)
        require(r['state']!='completed','Already approved')
        lines=payment_lines(c,r)
        if 'lines' in v:
            require(v.get('prior')==lines and len(v['lines'])>=len(lines),'Refresh review')
            lines=v['lines']
            require(all(isinstance(s,str) and len(s)<=3000 and '\n' not in s for s in lines),'Check rows')
            c.execute('INSERT OR REPLACE INTO payment_drafts VALUES(?,?)',(rid,json.dumps(lines)))
            c.execute("UPDATE upload_reviews SET kind='payment' WHERE id=?",(rid,))
        out=[]
        for s in lines:
            try:
                require(ROW.fullmatch(s),'Check row')
                for dt in s.split()[4:6]:datetime.strptime(dt.replace('/','.'),'%d.%m.%Y')
                out.append(preview(c,dict(r,extracted=s))[0])
            except ValueError:out.append({'error':'Check date'})
            except HTTPException as exc:out.append({'error':exc.detail})
        return dict(lines=lines,rows=out)
