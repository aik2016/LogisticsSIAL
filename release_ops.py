"""Owner-approved inventory snapshots and operational exports."""
import io, re, json, hashlib, secrets
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zipfile import ZipFile
from fastapi import Request, UploadFile, HTTPException
from fastapi.responses import Response
from openpyxl import load_workbook, Workbook
from openpyxl.styles import PatternFill, Font, Alignment
from openpyxl.utils import get_column_letter
from app import app, db, rows
from followup import balances
from batch_dates import day

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS stock_review(token TEXT PRIMARY KEY,digest TEXT,actor TEXT,payload TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,applied TEXT);
    CREATE TABLE IF NOT EXISTS invoice_answers(
        gr TEXT, po TEXT, invoice TEXT, answer TEXT, actor TEXT, revision INTEGER,
        stamp TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(gr,po,invoice,revision));
    CREATE TABLE IF NOT EXISTS weekly_archive(week TEXT PRIMARY KEY,content TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS weekly_books(week TEXT PRIMARY KEY,en BLOB,ar BLOB);
    CREATE TABLE IF NOT EXISTS booking_file(task INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,kind TEXT,document INTEGER);
    CREATE TABLE IF NOT EXISTS file_work(id INTEGER PRIMARY KEY,po INTEGER REFERENCES pos(id),assignee INTEGER REFERENCES users(id) ON DELETE SET NULL,kind TEXT,source INTEGER REFERENCES po_documents(id),actor TEXT,output INTEGER REFERENCES po_documents(id),created TEXT DEFAULT CURRENT_TIMESTAMP,done TEXT);
    """)

def check(ok, message):
    if not ok:
        raise HTTPException(422,message)

@app.get('/api/assignees')
def people(request:Request):
    if not request.state.user['is_admin']:
        raise HTTPException(403)
    with db() as c:
        return rows(c,"SELECT username,role,active FROM users WHERE active=1 ORDER BY username")

def format_sheet(ws, ar=False):
    ws.sheet_view.rightToLeft=ar
    ws.sheet_view.showGridLines=False
    ws.freeze_panes='A2'
    ws.auto_filter.ref=ws.dimensions
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.orientation='landscape'
    ws.page_setup.fitToWidth=1
    ws.page_setup.fitToHeight=0
    ws.print_title_rows='1:1'
    ws.oddFooter.right.text='SIAL   |   &P / &N'
    for j,col in enumerate(ws.columns,1):
        width=min(48,max(15,max(len(str(x.value or '')) for x in col)+5))
        ws.column_dimensions[get_column_letter(j)].width=width
        for x in col:
            if x.data_type=='f': x.data_type='s'
            h=x.row==1
            x.fill=PatternFill('solid',fgColor='143864' if h else ('EFF6FA' if x.row%2==0 else 'FFFFFF'))
            x.font=Font(name='Arial',size=11,bold=h,color='FFFFFF' if h else '173452')
            numeric=isinstance(x.value,(float,int))
            x.alignment=Alignment(vertical='center',horizontal='right' if numeric or ar else 'left',wrap_text=True)
            if numeric:
                x.number_format='#,##0.00####' if isinstance(x.value,float) else '#,##0'
            height=18*(1+len(str(x.value or ''))//max(10,width-5))
            ws.row_dimensions[x.row].height=max(ws.row_dimensions[x.row].height or 25,min(240,height))

def excel(sheets,name,ar=False):
    book=Workbook()
    book.remove(book.active)
    for title,table in sheets.items():
        ws=book.create_sheet(title[:31])
        for row in table: ws.append(row)
        format_sheet(ws,ar)
    out=io.BytesIO()
    book.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition':f'attachment; filename="Sial-{name}.xlsx"'})

@app.get('/api/stock-export')
def stock_export(ar:bool=False):
    with db() as c:
        stock=balances(c)[1]
    fields=['الصنف','الدفعة','تاريخ الإنتاج','تاريخ الانتهاء','الكمية الفعلية','المحجوز','المتاح'] if ar else ['Item','Batch','Manufactured','Expiry','On hand','Reserved','Available']
    table=[fields]+[[b['item_code'],b['batch_no'],b['mfg_date'],b['expiry_date'],b['quantity'],b['quantity']-b['free'],b['free']] for b in sorted(stock,key=lambda b:(b['item_code'],b['batch_no']))]
    return excel({'المخزون' if ar else 'Inventory':table},'inventory',ar)

def odoo_header(row):
    labels={str(v or '').strip() for v in row}
    return {'الموقع','المنتج','رقم الدفعة/الرقم التسلسلي'}<=labels

def odoo_source(raw):
    try:
        book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        try:return odoo_header(next(book.active.values,()))
        finally:book.close()
    except Exception:return False

def parse_stock(raw, suffix='E', years=5):
    """Only lots within the configured product scope participate in reconciliation."""
    from calendar import monthrange
    with ZipFile(io.BytesIO(raw)) as z:
        check(sum(x.file_size for x in z.infolist())<45000000,'Workbook too large')
    book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    try:
        data=book.active.values
        header=[str(k or '').strip() for k in next(data)]
        cols=[header.index(k) for k in ['الموقع','المنتج','رقم الدفعة/الرقم التسلسلي','الكمية في المخزون','الوحدة']]
        result={}
        lot_pattern=re.compile(r'batch\s+number:\s*(\d+'+re.escape(suffix)+r')$',re.IGNORECASE)
        for i,row in enumerate(data,2):
            check(i<=30000,'Too many rows')
            location,product,lot,q,unit=[row[j] for j in cols]
            lot=str(lot or '').strip()
            if not lot.endswith(suffix): continue
            sku=re.match(r'\[([^\]]+)\]',str(product))
            batch=lot_pattern.search(lot)
            stamp=re.search(r'[0-9]{2}-[0-9]{2}-[0-9]{4}',lot)
            made=day(stamp[0]) if stamp else ''
            check(str(location).startswith('WH/') and sku and batch and made and unit=='الوحدات' and type(q) in (int,float) and 0<=q<=10**9 and int(q)==q,f'Check Odoo row {i}')
            d=date.fromisoformat(made)
            expiry=d.replace(year=d.year+years,day=min(d.day,monthrange(d.year+years,d.month)[1]))-timedelta(days=1)
            key=sku[1].strip(),batch[1]
            v=result.setdefault(key,dict(item=key[0],batch=key[1],mfg=made,expiry=str(expiry),qty=0))
            check(v['mfg']==made,f'Conflicting manufacture dates at row {i}')
            v['qty']+=int(q)
    finally:
        book.close()
    check(result,f'No batches ending in {suffix}. Check the lot column.')
    return result

def compare_stock(c,source,suffix='E'):
    existing={(b['item_code'],b['batch_no']):b for b in balances(c)[1] if b['batch_no'].endswith(suffix)}
    items={r[0] for r in c.execute('SELECT code FROM items')}
    result=[]
    pending={(x[0],x[1]):x[2] for x in c.execute('SELECT sku,batch,sum(quantity) FROM asn_stock_adjustment WHERE reconciled IS NULL GROUP BY sku,batch')}
    for key in sorted(existing.keys()|source.keys()):
        b=existing.get(key)
        v=source.get(key)
        old=b['quantity'] if b else None
        reserved=old-b['free'] if b else 0
        state='Missing in Odoo' if not v else 'Unknown item' if key[0] not in items else 'Below reserved' if v['qty']<reserved else 'New batch' if not b else 'Date conflict' if (b['mfg_date'] and b['mfg_date']!=v['mfg']) or (b['expiry_date'] and b['expiry_date']!=v['expiry']) else 'Match' if old==v['qty'] else 'Change'
        result.append(dict(item=key[0],batch=key[1],old=old,reserved=reserved,state=state,adjustment=pending.get(key,0),**{k:(v or {}).get(k) for k in ('mfg','expiry','qty')}))
    return result

def odoo_scope(prefs):
    return dict(suffix=prefs['batchSuffix'],years=prefs['shelfYears'])

@app.post('/api/odoo')
def preview_stock(file:UploadFile,request:Request):
    from system_settings import odoo_allowed,settings
    prefs=settings()
    if not odoo_allowed(request.state.user,prefs):
        raise HTTPException(403,'Odoo comparison access required')
    scope=odoo_scope(prefs)
    raw=file.file.read(8000001)
    check(len(raw)<=8000000,'Workbook too large')
    try: source=parse_stock(raw,**scope)
    except HTTPException: raise
    except Exception: raise HTTPException(422,'Use the original Odoo stock.quant workbook')
    token=secrets.token_hex(20)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        current=settings(c)
        if not odoo_allowed(request.state.user,current):
            raise HTTPException(403,'Odoo comparison access required')
        check(scope==odoo_scope(current),'Inventory settings changed. Compare again.')
        data=compare_stock(c,source,scope['suffix'])
        payload=json.dumps(dict(scope=scope,rows=data))
        c.execute("INSERT INTO stock_review(token,digest,actor,payload) VALUES(?,?,?,?)",(token,hashlib.sha256(raw).hexdigest(),request.state.user['username'],payload))
    return dict(token=token,rows=data,scope=scope)

@app.post('/api/odoo/{token}')
def approve_stock(token:str,request:Request,selected:list[int]):
    from system_settings import allowed,odoo_allowed,settings
    user=request.state.user
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        prefs=settings(c)
        if not odoo_allowed(user,prefs) or not allowed(c,user,'approve'):
            raise HTTPException(403,'Odoo approval access required')
        s=c.execute("SELECT * FROM stock_review WHERE token=? AND actor=? AND applied IS NULL AND created>=datetime('now','-1 hour')",(token,user['username'])).fetchone()
        check(s and selected,'Preview expired or already applied')
        payload=json.loads(s['payload'])
        scope=odoo_scope(prefs)
        check(isinstance(payload,dict) and payload.get('scope')==scope,'Inventory settings changed. Compare again.')
        data=payload['rows']
        source={(x['item'],x['batch']):x for x in data if x['qty'] is not None}
        check(data==compare_stock(c,source,scope['suffix']),'Stock changed. Compare again.')
        for i in set(selected):
            check(0<=i<len(data) and data[i]['state'] in ('Change','New batch') or (0<=i<len(data) and data[i]['state']=='Match' and data[i]['adjustment']),'Review blocked rows')
            x=data[i]
            c.execute("""INSERT INTO batches(item_code,batch_no,mfg_date,expiry_date,quantity) VALUES(:item,:batch,:mfg,:expiry,:qty)
            ON CONFLICT(item_code,batch_no) DO UPDATE SET quantity=excluded.quantity""",x)
        for index,x in enumerate(data):
            if index in selected:
                c.execute("""UPDATE asn_stock_adjustment SET reconciled=CURRENT_TIMESTAMP, review=?
                    WHERE sku=? AND batch=? AND reconciled IS NULL AND created<=?""",
                    (token,x['item'],x['batch'],s['created']))
        c.execute("UPDATE stock_review SET applied=? WHERE token=?",(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(),rows=selected)),token))
        c.execute("UPDATE upload_reviews SET kind='odoo',state='completed',result=? WHERE sha256=? AND state!='completed' AND deleted_at IS NULL",
                  (f'Odoo · {len(set(selected))} batches updated',s['digest']))
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(user['id'],'Odoo stock approval',token))
    return len(set(selected))

@app.post('/api/shortages/export.xlsx')
def shortage_excel(request:Request,payload:dict):
    """Format the displayed shortage snapshot without re-aggregating its running balances."""
    from system_settings import allowed
    with db() as c:
        if not allowed(c,request.state.user,'export'):
            raise HTTPException(403,'Export access required')
    grid=payload.get('grid')
    title=payload.get('title')
    ar=payload.get('ar') is True
    def valid_text(value,limit):
        # Excel cannot encode control characters in XML.
        return isinstance(value,str) and 0<len(value)<=limit and not re.search(r'[\x00-\x1f\ud800-\udfff\ufffe\uffff]',value)
    check(valid_text(title,250),'Invalid title')
    check(isinstance(grid,list) and 3<=len(grid)<=5000 and isinstance(grid[0],list),'Invalid data')
    width=len(grid[0])
    check(4<=width<=240 and width*len(grid)<=200000,'Choose a shorter period')
    check(all(isinstance(row,list) and len(row)==width and
              all(valid_text(v,150) if not i or not j else type(v)==int and 0<=v<=10**15
                  for j,v in enumerate(row)) for i,row in enumerate(grid)),'Invalid data')
    book=Workbook()
    ws=book.active
    ws.title='النقص' if ar else 'Shortages'
    ws.sheet_view.rightToLeft=ar
    ws.sheet_view.showGridLines=False
    ws.freeze_panes='B3'
    ws.print_title_rows='1:2'
    ws.print_title_cols='A:A'
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.orientation='landscape'
    ws.page_setup.fitToWidth=max(1,(width+9)//10)
    ws.page_setup.fitToHeight=0
    ws.oddFooter.right.text='SIAL   |   &P / &N'
    ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=width)
    ws['A1']='SIAL MEDICAL    /    '+title
    ws['A1'].font=Font(name='Avenir Next',size=16,bold=True,color='064832')
    ws['A1'].alignment=Alignment(horizontal='right' if ar else 'left',vertical='center',wrap_text=True)
    ws.row_dimensions[1].height=52
    for col in range(1,width+1):
        ws.column_dimensions[get_column_letter(col)].width=24 if col in (1,width) else 18
    for y,row in enumerate(grid,2):
        header,total=y==2,y==len(grid)+1
        ws.row_dimensions[y].height=34 if header else 26
        for x,value in enumerate(row,1):
            cell=ws.cell(y,x,value)
            if cell.data_type=='f':cell.data_type='s'
            cell.fill=PatternFill('solid',fgColor='074732' if header else 'CFF2DF' if total else 'F2F7F5' if y%2==1 else 'FFFFFF')
            cell.font=Font(name='Avenir Next',size=11,bold=header or total or x in (1,width),
                           color='FFFFFF' if header else '933518' if x==width else '153E36')
            cell.alignment=Alignment(horizontal='right' if ar or x>1 else 'left',vertical='center',wrap_text=True)
            if type(value)==int:cell.number_format='#,##0'
    out=io.BytesIO()
    book.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition':'attachment; filename="Sial-shortages.xlsx"'})

from pricing import money
from summaries import financial
import asyncio, logging

def week_boundary(day, report_day):
    """The most recent configured reporting day, using ISO weekday numbers."""
    return day - timedelta(days=(day.isoweekday() - report_day) % 7)

def completed_week(config):
    # Thursday covers Thursday through Wednesday, Saturday covers Saturday through Friday.
    return week_boundary(saudi_today(), config['reportDay']) - timedelta(days=7)

def saudi_today():
    return datetime.now(timezone(timedelta(hours=3))).date()

def weekly(c,start):
    stop=start+timedelta(days=7)
    interval=(str(start),str(stop))
    delivered=rows(c,"""WITH d AS (
      SELECT COALESCE(NULLIF(n.received,''),NULLIF(i.delivered_at,''),g.posting_date) day,p.number po,
      p.region,l.item_code item,l.id line,i.number invoice,sum(il.quantity) qty,b.price
      FROM invoices i JOIN invoice_lines il ON il.invoice_id=i.id JOIN po_lines l ON l.id=il.po_line_id
      JOIN pos p ON p.id=i.po_id LEFT JOIN receipt_note n ON n.invoice=i.id
      LEFT JOIN gr_postings g ON g.invoice=i.id LEFT JOIN delivery_price b ON b.line=l.id AND b.sku=l.item_code
      WHERE i.status IN ('delivered','gr_issued','uploaded','paid') GROUP BY i.id,l.id)
      SELECT * FROM d WHERE substr(day,1,10)>=? AND substr(day,1,10)<? ORDER BY day,po,item""",interval)
    receipts=rows(c,"""SELECT g.number gr,g.posting_date day,p.number po,p.address,g.supplier_ref invoice
      FROM gr_postings g JOIN invoices i ON i.id=g.invoice JOIN pos p ON p.id=i.po_id
      WHERE g.posting_date>=? AND g.posting_date<? ORDER BY day,gr""",interval)
    # Evidence-only receipts count once but cannot post another delivery.
    receipts+=rows(c,'''SELECT DISTINCT f.number gr,json_extract(r.details,'$[0].Posting') day,
        p.number po,p.address,json_extract(r.details,'$[0].Invoice') invoice
        FROM gr_files f JOIN po_documents d ON d.id=f.document JOIN pos p ON p.id=d.po_id
        JOIN run_results r ON r.digest=d.sha256
        WHERE f.evidence_only=1 AND json_extract(r.details,'$[0].GR')=f.number
        AND json_extract(r.details,'$[0].Posting')>=? AND json_extract(r.details,'$[0].Posting')<?
        AND NOT EXISTS(SELECT 1 FROM gr_postings g WHERE g.number=f.number)''',interval)
    receipts=list({x['gr']:x for x in receipts}.values())
    # Manual GR status changes may not have a numbered GR document yet.
    manual=rows(c,"""SELECT '' gr,substr(i.gr_at,1,10) day,p.number po,p.address,i.number invoice
       FROM invoices i JOIN pos p ON p.id=i.po_id WHERE i.gr_at>=? AND i.gr_at<?
       AND i.status IN ('gr_issued','uploaded','paid')
       AND NOT EXISTS(SELECT 1 FROM gr_postings g WHERE g.invoice=i.id)""",interval)
    linked={(x['po'],x['invoice']) for x in receipts}
    receipts.extend(x for x in manual if (x['po'],x['invoice']) not in linked)
    orders=rows(c,"""SELECT number po,po_created_at day,region,address,kind,value FROM pos
      WHERE po_created_at>=? AND po_created_at<? ORDER BY day,po""",interval)
    details=rows(c,"""SELECT p.number po,l.item_code item,l.quantity qty,coalesce(nullif(l.address,''),p.address) address
      FROM pos p JOIN po_lines l ON p.id=l.po_id WHERE p.po_created_at>=? AND p.po_created_at<? ORDER BY po,item""",interval)
    items=defaultdict(int)
    demand=defaultdict(int)
    values=defaultdict(Decimal)
    missing=set()
    for x in delivered:
        items[x['item']]+=x['qty']
        amount=money(x['price'],x['qty'])
        if amount is None: missing.add(x['item'])
        else: values[x['item']]+=Decimal(amount)
        x['amount']=float(amount) if amount else None
    for x in details: demand[x['item']]+=x['qty']
    summary=dict(types=len(items),pieces=sum(items.values()),sar=float(sum(values.values())),unpriced=len(missing),
                 grs=len(receipts),orders=len(orders),ordered=sum(demand.values()),
                 value=float(sum(Decimal(str(x['value'] or 0)) for x in orders)),no_value=sum(not x['value'] for x in orders))
    return dict(start=str(start),end=str(stop-timedelta(days=1)),summary=summary,
                items=[dict(item=k,qty=v,amount=None if k in missing else float(values[k])) for k,v in sorted(items.items())],
                demand=[dict(item=k,qty=v) for k,v in sorted(demand.items())],deliveries=delivered,receipts=receipts,orders=orders,details=details)

def archive_week():
    from system_settings import settings
    with db() as c:
        config=settings(c)
        if not config['weekly']:return
        start=completed_week(config)
        key=(str(start),)
        if c.execute('SELECT 1 FROM weekly_books WHERE week=?',key).fetchone():return
        c.execute('BEGIN')
        saved=c.execute('SELECT content FROM weekly_archive WHERE week=?',key).fetchone()
        report=json.loads(saved[0]) if saved else weekly(c,start)
    books=[excel(weekly_tables(report,ar),'weekly',ar).body for ar in (False,True)]
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        config=settings(c)
        if not config['weekly'] or start!=completed_week(config):return
        c.execute('INSERT OR IGNORE INTO weekly_archive(week,content) VALUES(?,?)',(*key,json.dumps(report)))
        c.execute('INSERT OR IGNORE INTO weekly_books VALUES(?,?,?)',(*key,*books))

async def scheduler():
    while True:
        try: await asyncio.to_thread(archive_week)
        except Exception: logging.exception('Weekly archive failed')
        await asyncio.sleep(900)

@app.on_event('startup')
async def start_archive():
    app.state.week_job=asyncio.create_task(scheduler())

@app.on_event('shutdown')
async def stop_archive():
    app.state.week_job.cancel()

def invoice_checks(c,receipts):
    # One answer per PO and supplier invoice, even for multiple receipts.
    # Without an invoice reference keep each numbered receipt separate.
    grouped=defaultdict(list)
    for row in receipts:
        invoice=(row['invoice'] or '').strip()
        grouped[row['po'],invoice,'' if invoice else row['gr']].append(row['gr'])
    checks=[]
    for (po,invoice,key),numbers in grouped.items():
        gr=', '.join(sorted(set(filter(None,numbers))))
        answer=c.execute("""SELECT answer,actor,revision FROM invoice_answers
            WHERE gr=? AND po=? AND invoice=? ORDER BY revision DESC LIMIT 1""",(key,po,invoice)).fetchone()
        match=c.execute("""SELECT DISTINCT s.sap FROM submissions s JOIN invoices i ON i.id=s.local_id
            LEFT JOIN gr_postings g ON g.invoice=i.id JOIN pos p ON p.id=i.po_id
            WHERE p.number=? AND ((?<>'' AND (g.supplier_ref=? OR (g.number IS NULL AND i.number=?)))
                OR (?<>'' AND g.number=?))""",(po,invoice,invoice,invoice,key,key)).fetchall()
        checks.append(dict(gr=gr,po=po,invoice=invoice,sap=match[0][0] if len(match)==1 else '',
                           **(dict(answer) if answer else dict(answer='',actor='',revision=0))))
    return checks

from typing import Literal
from pydantic import BaseModel

class InvoiceAnswer(BaseModel):
    week:date
    live:bool
    gr:str
    po:str
    invoice:str
    revision:int
    answer:Literal['yes','no','']

@app.put('/api/reports/weekly/invoice')
def answer_invoice(v:InvoiceAnswer,request:Request):
    from system_settings import primary,settings
    if not primary(request.state.user):raise HTTPException(403,'Primary admin only')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not settings(c)['weekly']:raise HTTPException(403,'Weekly reporting is turned off')
        if v.week>date.max-timedelta(days=7):raise HTTPException(422,'Invalid week')
        saved=c.execute('SELECT content FROM weekly_archive WHERE week=?',(str(v.week),)).fetchone()
        report=json.loads(saved[0]) if saved and not v.live else weekly(c,v.week)
        def current():
            return next((x for x in invoice_checks(c,report['receipts'])
                         if (x['gr'],x['po'],x['invoice'])==(v.gr,v.po,v.invoice)),None)
        old=current()
        if not old:raise HTTPException(409,'Receipt changed. Reload report.')
        if old['revision']!=v.revision:raise HTTPException(409,'Answer changed. Reload report.')
        if old['answer']!=v.answer:
            c.execute("""INSERT INTO invoice_answers(gr,po,invoice,answer,actor,revision)
                         VALUES(?,?,?,?,?,?)""",('' if v.invoice else v.gr,v.po,v.invoice,v.answer,request.state.user['username'],v.revision+1))
        return current()

@app.get('/api/reports/weekly')
def weekly_report(request:Request,week:date|None=None,live:bool=False,ar:bool|None=None,rolling:bool=False):
    if not financial(request): raise HTTPException(403,'Financial access required')
    from system_settings import settings
    live=live or rolling
    with db() as c:
        c.execute('BEGIN')
        config=settings(c)
        if not config['weekly']:raise HTTPException(403,'Weekly reporting is turned off')
        if ar is None:ar=config['reportLanguage']=='ar'
        if week and not date.min+timedelta(days=6)<=week<=date.max-timedelta(days=7):
            raise HTTPException(422,'Choose a valid reporting week')
        if not week:
            start=completed_week(config)
        elif rolling or c.execute('SELECT 1 FROM weekly_archive WHERE week=?',(str(week),)).fetchone():
            # Keep old reporting periods addressable when the admin switches weekdays.
            start=week
        else:
            start=week_boundary(week,config['reportDay'])
        saved=c.execute('SELECT * FROM weekly_archive WHERE week=?',(str(start),)).fetchone()
        report=json.loads(saved['content']) if saved and not live else weekly(c,start)
        from team_log import activity
        from summaries import accepted
        approved=accepted(c,str(start),report['end'])
        adjustments=rows(c,"SELECT sku,batch,quantity,asn FROM asn_stock_adjustment WHERE reconciled IS NULL ORDER BY id")
        checks=invoice_checks(c,report['receipts'])
        tables=weekly_tables(report,ar)
        if checks:
            answers={'yes':'تم الرفع','no':'لم يتم الرفع','':'دون إجابة'} if ar else {'yes':'Uploaded','no':'Not uploaded','':'Unanswered'}
            tables['رفع الفواتير' if ar else 'Invoice uploads']=[
              ['أمر الشراء','إشعار الاستلام','الفاتورة','رقم فاتورة نوبكو المطابق','إجابة المسؤول الحالية'] if ar else
              ['PO','GR','Invoice','Matched NUPCO invoice','Current admin answer'],
              *[[x['po'],x['gr'],x['invoice'],x['sap'],answers[x['answer']]] for x in checks]]
        for kind,title,subset in [
            ('asn','إشعارات الشحن المعتمدة' if ar else 'Accepted ASNs',[x for x in approved if x.get('ASN')]),
            ('po','الأوامر المضافة' if ar else 'Added POs',[x for x in approved if x.get('Event')=='PO']),
            ('changes','التعديلات' if ar else 'Amended POs',[x for x in approved if x.get('Event')=='Revision'])]:
            if subset:
                headers=['الأمر','البند','الصنف','الوصف','الكمية','التاريخ','الوجهة','الإشعار','السعر','القيمة','المستخدم'] if ar else ['PO','Line','SKU','Name','Qty','Delivery','Destination','ASN','Price','Value','By']
                tables[title]=[headers]+[[x.get(k) for k in ('PO','Line','SKU','Name','Quantity' if kind=='asn' else 'Ordered','Delivery' if kind=='asn' else 'Due','Destination','ASN','Price','Amount','By')] for x in subset]
                if kind=='changes':
                    tables[title]=[['الأمر','البند','التغيير','قبل','بعد'] if ar else ['PO','Line','Change','Before','After']]+[[x.get(k) for k in ('PO','Line','Change','Before','After')] for x in subset]
        if adjustments:tables['تسويات' if ar else 'Stock adjustments']=[['الصنف','الدفعة','الكمية','الإشعار'] if ar else ['SKU','Batch','Qty','ASN']]+[list(x.values()) for x in adjustments]
        return dict(**report,accepted=approved,adjustments=adjustments,invoiceChecks=checks,activity=activity(c,start,request.state.user,include_team=config['daily']),
                    language='ar' if ar else 'en',tables=tables,
                    saved=saved['created'] if saved and not live else None,
                    archive=[r[0] for r in c.execute('SELECT week FROM weekly_archive ORDER BY week DESC')])

@app.get('/api/reports/weekly.xlsx')
def weekly_excel(request:Request,week:date|None=None,live:bool=False,ar:bool|None=None,rolling:bool=False):
    r=weekly_report(request,week,live,ar,rolling)
    ar=r['language']=='ar'
    if r['saved'] and not (r['invoiceChecks'] or r['accepted'] or r['adjustments']):
        with db() as c:
            book=c.execute('SELECT en,ar FROM weekly_books WHERE week=?',(r['start'],)).fetchone()
            if book:
                return Response(book[int(ar)],media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition':'attachment; filename="Sial-weekly-'+r['start']+'.xlsx"'})
    return excel(r['tables'],'weekly-'+r['start'],ar)

def weekly_tables(r,ar):
    names='Summary|Delivered items|Ordered items|Delivery detail|Goods receipts|New orders|Order lines'.split('|') if not ar else 'الملخص|الأصناف المسلمة|الأصناف المطلوبة|تفاصيل التسليم|إشعارات الاستلام|الأوامر الجديدة|بنود الأوامر'.split('|')
    en='Delivered SKUs|Delivered units|Priced deliveries SAR|SKUs missing prices|GRs issued|New POs|Ordered units|PO value SAR|POs missing values|Item|Qty|Value SAR|Date|PO|Region|Invoice|Unit price|GR|Destination|Type|PO value SAR'
    arabic='عدد الأصناف المسلمة|القطع المسلمة|قيمة التسليم المسعر بالريال|أصناف بلا سعر|إشعارات الاستلام|أوامر جديدة|القطع المطلوبة|قيمة الأوامر بالريال|أوامر بلا قيمة|الصنف|الكمية|القيمة بالريال|التاريخ|الأمر|المنطقة|الفاتورة|سعر الوحدة|الاستلام|الوجهة|النوع|قيمة الأمر بالريال'
    labels=dict(zip('types pieces sar unpriced grs orders ordered value no_value item qty amount day po region invoice price gr address kind order_value'.split(),(arabic if ar else en).split('|')))
    tables={names[0]:[['SIAL  •  '+r['start'],r['end']]]+[[labels[k],v] for k,v in r['summary'].items()]}
    for name,k in zip(names[1:],['items','demand','deliveries','receipts','orders','details']):
        if not r[k]: continue
        keys=[j for j in r[k][0] if j!='line']
        tables[name]=[[labels[j] for j in keys]]+[[row[j] if row[j] is not None else '—' for j in keys] for row in r[k]]
    return tables

from updates import DOCS
from pathlib import Path
from pydantic import BaseModel

class FileJob(BaseModel):
    po:int
    kind:str
    assignee:str
    source:int|None=None

@app.get('/api/work-files')
def work_files(request:Request):
    u=request.state.user
    with db() as c:
        tasks=rows(c,"""SELECT w.*,p.number,coalesce(u.username,'Unassigned') username FROM file_work w JOIN pos p ON p.id=w.po
          LEFT JOIN users u ON u.id=w.assignee WHERE ? OR w.assignee=? ORDER BY w.done IS NOT NULL,w.id DESC""",(u['is_admin'],u['id']))
        grs=rows(c,"""SELECT d.id,d.po_id,d.filename,coalesce(g.number,f.number) gr FROM po_documents d
          LEFT JOIN gr_postings g ON g.document=d.id LEFT JOIN gr_files f ON f.document=d.id
          WHERE d.document_type='GR' AND d.deleted_at IS NULL ORDER BY d.id DESC""") if u['is_admin'] else []
    return dict(tasks=tasks,grs=grs)

@app.post('/api/work-files')
def create_work(request:Request,v:FileJob):
    u=request.state.user
    if not u['is_admin']: raise HTTPException(403)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        p=c.execute('SELECT * FROM pos WHERE id=?',(v.po,)).fetchone()
        who=c.execute("SELECT id FROM users WHERE username=? AND active=1 AND role!='warehouse'",(v.assignee,)).fetchone()
        check(p and who and v.kind in ('ASN','Invoice','Final invoice','MRR','RCV'),'Check assignment')
        address=(str(p['address'])+' '+str(p['address_ar'])).lower()
        if v.kind=='Final invoice':
            check(c.execute("SELECT 1 FROM po_documents WHERE po_id=? AND id=? AND document_type='GR' AND deleted_at IS NULL",(v.po,v.source)).fetchone(),'Choose a GR')
        else:
            check(v.source is None,'Unexpected GR')
        if v.kind in ('MRR','RCV'):
            check('nupco' not in address and 'نوبكو' not in address,'NUPCO destination requires booking')
            if v.kind=='MRR':
                check(re.search('mngh|ngha|national guard|الحرس الوطني',address),'Select an MNGH destination')
        check(not c.execute('SELECT 1 FROM file_work WHERE po=? AND kind=? AND source IS ? AND (done IS NULL OR source IS NOT NULL)',(v.po,v.kind,v.source)).fetchone(),'Already assigned')
        return c.execute('INSERT INTO file_work(po,kind,assignee,source,actor) VALUES(?,?,?,?,?)',(v.po,v.kind,who[0],v.source,u['username'])).lastrowid

@app.post('/api/work-files/{key}')
def complete_work(key:int,request:Request,file:UploadFile):
    raw=file.file.read(15000001)
    check(raw.startswith(b'%PDF-') and len(raw)<=15000000,'Attach a PDF up to 15 MB')
    from pypdf import PdfReader
    try: valid=len(PdfReader(io.BytesIO(raw)).pages)>0
    except Exception:valid=False
    check(valid,'Unreadable PDF')
    digest=hashlib.sha256(raw).hexdigest()
    name=secrets.token_hex(18)+'.pdf'
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        t=c.execute('SELECT * FROM file_work WHERE id=? AND assignee=? AND done IS NULL',(key,request.state.user['id'])).fetchone()
        check(t,'Not assigned or already completed')
        check(not c.execute('SELECT 1 FROM po_documents WHERE sha256=?',(digest,)).fetchone(),'Already uploaded')
        kind='Invoice' if t['kind']=='Final invoice' else t['kind']
        doc=c.execute('INSERT INTO po_documents(po_id,filename,stored_name,sha256,document_type) VALUES(?,?,?,?,?)',(t['po'],Path(file.filename or 'file.pdf').name[:120],name,digest,kind)).lastrowid
        c.execute('UPDATE file_work SET output=?,done=CURRENT_TIMESTAMP WHERE id=?',(doc,key))
        (DOCS/name).write_bytes(raw)
    return doc

HEADINGS = {
    'PO':'رقم الأمر','PO Number':'رقم الأمر','Item':'الصنف','Item Code':'رمز الصنف','SKU':'الرمز',
    'Qty':'الكمية','Due Date':'تاريخ الاستحقاق','Due date':'الاستحقاق','Delivery Address':'عنوان التسليم',
    'Total Value':'قيمة الأمر','Creation Date':'تاريخ الإصدار','Open Qty':'المتبقي','Region':'المنطقة',
    'Line':'البند','Ordered (net)':'صافي المطلوب','Ordered':'المطلوب','Remaining':'المتبقي','Booked':'المحجوز',
    'Unbooked':'غير المحجوز','Address':'العنوان','Required pieces':'القطع المطلوبة','Pieces':'القطع',
    'Boxes':'الكراتين','Pallets':'المنصات','Batches':'الدفعات','Company-wide measure':'المؤشر','Value (SAR)':'القيمة بالريال',
    'Category':'الفئة','PO count':'عدد الأوامر','Ordered pieces':'القطع المطلوبة','Customer PO':'أمر العميل',
    'Type':'النوع','Tender':'المنافسة','Created':'تاريخ الإصدار','Status':'الحالة','Value SAR':'القيمة بالريال',
    'Pending unbooked':'المتبقي للحجز','Pending pieces':'القطع المتبقية','Due month':'شهر الاستحقاق',
    'Required (pcs)':'المطلوب','Free (pcs)':'المتاح','Short (pcs)':'العجز','Invoice':'الفاتورة',
    'Reference':'المرجع','Payment document':'مستند الدفع','Document':'المستند','Posting date':'تاريخ القيد',
    'Advice SAR':'الدفعة بالريال','Bank date':'تاريخ البنك','Document date':'تاريخ المستند','Payable SAR':'المستحق بالريال',
    'Deductions SAR':'الخصومات بالريال','Gap SAR':'الفرق بالريال','Age in days':'العمر بالأيام',
    'po_number':'رقم الأمر','category':'الفئة','severity':'الأهمية','status':'الحالة','item_codes':'رموز الأصناف',
    'expected':'المتوقع','actual':'الفعلي','impact':'الأثر','assignee':'المكلف','remarks':'الملاحظات',
    'notes':'التفاصيل','detected_at':'تاريخ الرصد','resolved_at':'تاريخ الحل',
}
def style_export(book,ar,summary=None):
    for ws in book:
        idx=5 if ws is summary else 1
        if ar:
            for x in ws[idx]:
                x.value=HEADINGS.get(x.value,x.value)
        if ws is summary:
            ws.sheet_view.rightToLeft=ar
            if ar:
                for i,title in enumerate(['سيال · الأوامر الواردة','الفترة','المنافسة','المصدر'],1):
                    ws.cell(i,1,title)
                ws['B4']='تاريخ إصدار الأمر، مع استبعاد الأوامر غير المؤرخة عند تصفية الفترة'
                ws.column_dimensions['B'].width=46
            continue
        format_sheet(ws,ar)

def require_booking_file(c,key):
    missing=c.execute("""SELECT f.kind FROM booking_file f LEFT JOIN po_documents d ON d.id=f.document AND d.deleted_at IS NULL
        WHERE f.task=? AND d.id IS NULL""",(key,)).fetchone()
    if missing:raise HTTPException(422,'Attach PDF · '+missing[0])

@app.post('/api/shipment-booking/{key}/attachment')
def attach_booking(key:int,request:Request,file:UploadFile):
    from shipment_workflow import assignment
    raw=file.file.read(15000001)
    check(raw.startswith(b'%PDF-') and len(raw)<=15000000,'Attach a PDF up to 15 MB')
    from pypdf import PdfReader
    try: valid=len(PdfReader(io.BytesIO(raw)).pages)>0
    except Exception:valid=False
    check(valid,'Unreadable PDF')
    digest=hashlib.sha256(raw).hexdigest()
    name=secrets.token_hex(18)+'.pdf'
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        t=assignment(c,key,request.state.user)
        check(t['status'] in ('open','returned','in_progress','submitted'),'Booking closed')
        f=c.execute('SELECT * FROM booking_file WHERE task=? AND document IS NULL',(key,)).fetchone()
        check(f,'File not requested or already attached')
        existing=c.execute('SELECT * FROM po_documents WHERE sha256=?',(digest,)).fetchone()
        if existing:
            check(existing['po_id']==t['po_id'] and existing['document_type']==f['kind'] and not existing['deleted_at'],'Document already in use')
            doc=existing['id']
        else:
            doc=c.execute('INSERT INTO po_documents(po_id,filename,stored_name,sha256,document_type) VALUES(?,?,?,?,?)',(t['po_id'],Path(file.filename or 'file.pdf').name[:120],name,digest,f['kind'])).lastrowid
            (DOCS/name).write_bytes(raw)
        c.execute('UPDATE booking_file SET document=? WHERE task=?',(doc,key))
        return doc
