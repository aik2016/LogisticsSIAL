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
from intake import accounting
from payment_book import review as preview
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
        u=request.state.user
        if u['role']!='warehouse' and (u['is_admin'] or 'pos_edit' in u['permissions'].split(',')):
            for a in c.execute("""SELECT a.id,a.filename,f.original FROM appointment a JOIN invoices i
                ON a.invoice=i.id JOIN asn_file f ON f.digest=a.digest WHERE i.po_id=? GROUP BY a.digest""",(po_id,)):
                z.writestr('ASN_'+str(a[0])+'_'+re.sub(r'[/\\]','_',a[1] or 'ASN.pdf'),a[2])
    return Response(buf.getvalue(),media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="PO-{po_id}.zip"'})


def cents(value):
    s=str(value).strip()
    require(re.fullmatch(r'(?:\d{1,10}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d{1,2})?',s),'Check SAR amount')
    return int(Decimal(s.replace(',',''))*100)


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
        data=preview(c,r)
        records=[x for x in data if x['state'] in ('new','accumulate')]
        remaining=[x for x in data if x['state'] not in ('new','accumulate','duplicate')]
        require(records and len(records)==len(values),'Refresh payment preview')
        digest=hashlib.sha256((r['sha256']+json.dumps(records,sort_keys=True)).encode()).hexdigest()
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
            if x['due'] or value.get('due'):
                due=cents(value.get('due'))
                require(due and (not x['due'] or x['due']==due),'Check invoice payable amount')
                c.execute('INSERT OR IGNORE INTO bills(po_id,invoice,due) VALUES(?,?,?)',(pid,i,due))
                require(c.execute('SELECT due FROM bills WHERE po_id=? AND invoice=?',(pid,i)).fetchone()[0]==due,'Conflicting invoice totals')
                touched.add((pid,i))
            c.execute('INSERT INTO advice_receipts VALUES(?,?,?,?,?,NULL,?)',(p,d,i,pid,x['amount'],bid))
            c.execute('INSERT INTO allocation VALUES(?,?,?,?,?,?,NULL,NULL)',(p,d,i,x['reference'],x['posting'],x['issued']))
        for pid,i in touched:discrepancy(c,pid,i,request)
        for pid in {x['pid'] for x in records}:
            po=c.execute('SELECT * FROM pos WHERE id=?',(pid,)).fetchone()
            total,old=c.execute('SELECT sum(cents),sum(CASE WHEN batch_id!=? THEN cents ELSE 0 END) FROM advice_receipts WHERE po_id=?',(bid,pid)).fetchone()
            require(round((po['paid_amount'] or 0)*100)==old and (old or po['invoice_status']!='paid'),'Reconcile previous payments first')
            target=round((po['value'] or 0)*100)-c.execute('SELECT coalesce(sum(adjustment),0) FROM bills WHERE po_id=?',(pid,)).fetchone()[0]
            state='paid' if target and total>=target else 'partially_paid'
            c.execute('UPDATE pos SET paid_amount=?,invoice_status=? WHERE id=?',(total/100,state,pid))
        if remaining:
            c.execute("UPDATE upload_reviews SET kind='payment' WHERE id=?",(rid,))
        else:c.execute("UPDATE upload_reviews SET state='completed',kind='payment',result='Approved' WHERE id=?",(rid,))
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'payment:approved',str(bid)))
        from summaries import capture
        capture(c,c.execute('SELECT sha256 FROM upload_reviews WHERE id=?',(rid,)).fetchone()[0],request.state.user['username'],
            rows(c,"SELECT 'Payment' Event,p.number PO,a.invoice_no Invoice,a.payment_doc Payment,a.cents/100.0 Amount FROM advice_receipts a JOIN pos p ON p.id=a.po_id WHERE batch_id=?",(bid,)))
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
def collections_export(request:Request,po_id:int|None=None,ar:bool=False):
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
    from release_ops import style_export
    style_export(book,ar)
    book.save(output)
    return Response(output.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition':'attachment; filename="collections.xlsx"'})
