import io,json,re
from datetime import datetime
from fastapi import Request,HTTPException,UploadFile
from fastapi.responses import Response
from openpyxl import Workbook,load_workbook
from app import app,db,rows

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS wording(label TEXT PRIMARY KEY,translation TEXT);
    CREATE TABLE IF NOT EXISTS wording_log(id INTEGER PRIMARY KEY,label TEXT,prior TEXT,current TEXT,actor TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS activity_log(id INTEGER PRIMARY KEY,po INTEGER,source TEXT,prior TEXT,current TEXT,day TEXT);
    CREATE TRIGGER IF NOT EXISTS po_activity AFTER UPDATE OF status ON pos WHEN OLD.status<>NEW.status BEGIN
    INSERT INTO activity_log(po,source,prior,current,day) VALUES(NEW.id,'PO',OLD.status,NEW.status,date('now','+3 hours')); END;
    CREATE TRIGGER IF NOT EXISTS invoice_activity AFTER UPDATE OF status ON invoices WHEN OLD.status<>NEW.status BEGIN
    INSERT INTO activity_log(po,source,prior,current,day) VALUES(NEW.po_id,NEW.number,OLD.status,NEW.status,date('now','+3 hours')); END;
    CREATE TABLE IF NOT EXISTS delivery_price(line INTEGER PRIMARY KEY REFERENCES po_lines(id) ON DELETE CASCADE,sku TEXT,price REAL);
    CREATE TABLE IF NOT EXISTS payment_drafts(review INTEGER PRIMARY KEY,lines TEXT);
    CREATE TABLE IF NOT EXISTS extra_sources(batch INTEGER PRIMARY KEY,review INTEGER);
    """)

def admin(request):
    if not request.state.user['is_admin']:raise HTTPException(403,'Admin only')

@app.get('/api/wording')
def wording(request:Request):
    with db() as c:
        return dict(labels=dict(c.execute('SELECT * FROM wording')),history=rows(c,'SELECT * FROM wording_log ORDER BY id DESC LIMIT 300') if request.state.user['is_admin'] and request.state.user['username']=='admin' else [])

@app.post('/api/wording')
def save_words(request:Request,values:dict[str,str]):
    admin(request)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        for key,val in values.items():
            val=val.strip()
            if not re.search('[ء-ي]',key) or max(len(key),len(val))>500:raise HTTPException(422,'Check label')
            old=c.execute('SELECT translation FROM wording WHERE label=?',(key,)).fetchone()
            prior=old[0] if old else key
            val=val or key
            if prior==val:continue
            c.execute('INSERT INTO wording_log(label,prior,current,actor) VALUES(?,?,?,?)',(key,prior,val,request.state.user['username']))
            c.execute('INSERT OR REPLACE INTO wording VALUES(?,?)',(key,val))
    return wording(request)

@app.post('/api/wording/import')
def read_words(request:Request,file:UploadFile):
    admin(request)
    try:
        book=load_workbook(file.file,read_only=True)
        return {str(a):str(b or '') for a,b in book.active.iter_rows(min_row=2,max_row=5001,max_col=2,values_only=True) if a}
    except Exception:raise HTTPException(422,'Invalid Excel')

@app.post('/api/studio/excel')
def excel(request:Request,values:list[list[str|float|int]]):
    book=Workbook()
    for row in values:
        book.active.append(row)
    for col in book.active.columns:
        book.active.column_dimensions[col[0].column_letter].width=30
        for cell in col:
            if cell.data_type=='f':cell.data_type='s'
    from release_ops import format_sheet
    format_sheet(book.active,any(re.search('[ء-ي]',str(x.value)) for x in book.active[1]))
    out=io.BytesIO()
    book.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.post('/api/reports/price')
def price(request:Request,v:dict):
    admin(request)
    price=float(v['price'])
    if not 0<=price<1e9:raise HTTPException(422,'Invalid price')
    with db() as c:
        from pricing import save
        line=c.execute('SELECT * FROM po_lines WHERE id=?',(v['line'],)).fetchone()
        if not line:raise HTTPException(404,'Line missing')
        save(c,line['po_id'],line,str(price),'','Manual '+request.state.user['username'])
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'report price',json.dumps(v)))
    return True

@app.get('/api/reports/activity')
def activity():
    with db() as c:
        return rows(c,"""SELECT p.number po_number,coalesce(nullif(p.region,''),'Unassigned') region,coalesce(nullif(l.address,''),p.address) address,
            l.item_code item,l.id line,i.number source,sum(d.quantity) quantity,b.price,coalesce(nullif(n.received,''),i.delivered_at) date,'delivered' kind
            FROM invoices i JOIN invoice_lines d ON d.invoice_id=i.id JOIN po_lines l ON l.id=d.po_line_id JOIN pos p ON p.id=i.po_id
            LEFT JOIN receipt_note n ON n.invoice=i.id LEFT JOIN delivery_price b ON b.line=l.id AND b.sku=l.item_code
            WHERE i.status IN ('delivered','gr_issued','uploaded','paid') GROUP BY i.id,l.id""")+rows(c,"""SELECT p.number po_number,coalesce(nullif(p.region,''),'Unassigned') region,p.address,
            a.day date,a.prior,a.current,a.source,'changes' kind FROM activity_log a JOIN pos p ON p.id=a.po""")
