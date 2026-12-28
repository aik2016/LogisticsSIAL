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

def parse_stock(raw):
    with ZipFile(io.BytesIO(raw)) as z:
        check(sum(x.file_size for x in z.infolist())<45000000,'Workbook too large')
    book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    data=book.active.values
    header=[str(k or '').strip() for k in next(data)]
    cols=[header.index(k) for k in ['الموقع','المنتج','رقم الدفعة/الرقم التسلسلي','الكمية في المخزون','الوحدة']]
    result={}
    for i,row in enumerate(data,2):
        check(i<=30000,'Too many rows')
        location,product,lot,q,unit=[row[j] for j in cols]
        lot=str(lot).strip()
        if not lot.endswith('E'): continue
        sku=re.match(r'\[([^\]]+)\]',str(product))
        batch=re.search(r'(?i)batch\s+number:\s*(\d+E)$',lot)
        stamp=re.search(r'[0-9]{2}-[0-9]{2}-[0-9]{4}',lot)
        made=day(stamp[0]) if stamp else ''
        check(str(location).startswith('WH/') and sku and batch and made and unit=='الوحدات' and type(q) in (int,float) and 0<=q<=10**9 and int(q)==q,f'Check Odoo row {i}')
        d=date.fromisoformat(made)
        expiry=d.replace(year=d.year+5,day=28 if (d.month,d.day)==(2,29) else d.day)-timedelta(days=1)
        key=sku[1].strip(),batch[1]
        v=result.setdefault(key,dict(item=key[0],batch=key[1],mfg=made,expiry=str(expiry),qty=0))
        check(v['mfg']==made,f'Conflicting manufacture dates at row {i}')
        v['qty']+=int(q)
    book.close()
    check(result,'No Zarys batches ending in E. Check the lot column.')
    return result

def compare_stock(c,source):
    existing={(b['item_code'],b['batch_no']):b for b in balances(c)[1] if b['batch_no'].endswith('E')}
    items={r[0] for r in c.execute('SELECT code FROM items')}
    result=[]
    for key in sorted(existing.keys()|source.keys()):
        b=existing.get(key)
        v=source.get(key)
        old=b['quantity'] if b else None
        reserved=old-b['free'] if b else 0
        state='Missing in Odoo' if not v else 'Unknown item' if key[0] not in items else 'Below reserved' if v['qty']<reserved else 'New batch' if not b else 'Date conflict' if (b['mfg_date'] and b['mfg_date']!=v['mfg']) or (b['expiry_date'] and b['expiry_date']!=v['expiry']) else 'Match' if old==v['qty'] else 'Change'
        result.append(dict(item=key[0],batch=key[1],old=old,reserved=reserved,state=state,**{k:(v or {}).get(k) for k in ('mfg','expiry','qty')}))
    return result

@app.post('/api/odoo')
def preview_stock(file:UploadFile,request:Request):
    raw=file.file.read(8000001)
    check(len(raw)<=8000000,'Workbook too large')
    try: source=parse_stock(raw)
    except HTTPException: raise
    except Exception: raise HTTPException(422,'Use the original Odoo stock.quant workbook')
    token=secrets.token_hex(20)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        data=compare_stock(c,source)
        c.execute("INSERT INTO stock_review(token,digest,actor,payload) VALUES(?,?,?,?)",(token,hashlib.sha256(raw).hexdigest(),request.state.user['username'],json.dumps(data)))
    return dict(token=token,rows=data)

@app.post('/api/odoo/{token}')
def approve_stock(token:str,request:Request,selected:list[int]):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        s=c.execute("SELECT * FROM stock_review WHERE token=? AND actor=? AND applied IS NULL AND created>=datetime('now','-1 hour')",(token,request.state.user['username'])).fetchone()
        check(s and selected,'Preview expired or already applied')
        data=json.loads(s['payload'])
        source={(x['item'],x['batch']):x for x in data if x['qty'] is not None}
        check(data==compare_stock(c,source),'Stock changed. Compare again.')
        for i in set(selected):
            check(0<=i<len(data) and data[i]['state'] in ('Change','New batch'),'Review blocked rows')
            x=data[i]
            c.execute("""INSERT INTO batches(item_code,batch_no,mfg_date,expiry_date,quantity) VALUES(:item,:batch,:mfg,:expiry,:qty)
            ON CONFLICT(item_code,batch_no) DO UPDATE SET quantity=excluded.quantity""",x)
        c.execute("UPDATE stock_review SET applied=? WHERE token=?",(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(),rows=selected)),token))
        c.execute("UPDATE upload_reviews SET kind='odoo',state='completed',result=? WHERE sha256=? AND state!='completed' AND deleted_at IS NULL",
                  (f'Odoo · {len(set(selected))} batches updated',s['digest']))
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'Odoo stock approval',token))
    return len(set(selected))

from pricing import money
from summaries import financial
import asyncio, logging

def saturday(today):
    return today-timedelta(days=(today.weekday()-5)%7)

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
    start=saturday(saudi_today())-timedelta(days=7)
    with db() as c:
        key=(str(start),)
        if c.execute('SELECT 1 FROM weekly_books WHERE week=?',key).fetchone():return
        c.execute('BEGIN')
        saved=c.execute('SELECT content FROM weekly_archive WHERE week=?',key).fetchone()
        report=json.loads(saved[0]) if saved else weekly(c,start)
    books=[excel(weekly_tables(report,ar),'weekly',ar).body for ar in (False,True)]
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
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

@app.get('/api/reports/weekly')
def weekly_report(request:Request,week:date|None=None,live:bool=False,ar:bool=False,rolling:bool=False):
    if not financial(request): raise HTTPException(403,'Financial access required')
    start=(week if rolling else saturday(week)) if week else saturday(saudi_today())-timedelta(days=7)
    live=live or rolling
    with db() as c:
        c.execute('BEGIN')
        saved=c.execute('SELECT * FROM weekly_archive WHERE week=?',(str(start),)).fetchone()
        report=json.loads(saved['content']) if saved and not live else weekly(c,start)
        from team_log import activity
        return dict(**report,activity=activity(c,start,request.state.user),tables=weekly_tables(report,ar),saved=saved['created'] if saved and not live else None,
                    archive=[r[0] for r in c.execute('SELECT week FROM weekly_archive ORDER BY week DESC')])

@app.get('/api/reports/weekly.xlsx')
def weekly_excel(request:Request,week:date|None=None,live:bool=False,ar:bool=False,rolling:bool=False):
    r=weekly_report(request,week,live,rolling=rolling)
    if r['saved']:
        with db() as c:
            book=c.execute('SELECT en,ar FROM weekly_books WHERE week=?',(r['start'],)).fetchone()
            if book:
                return Response(book[int(ar)],media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition':'attachment; filename="Sial-weekly-'+r['start']+'.xlsx"'})
    tables=weekly_tables(r,ar)
    return excel(tables,'weekly-'+r['start'],ar)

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
