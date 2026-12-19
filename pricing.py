import re
from decimal import Decimal,ROUND_HALF_UP
from fastapi import Request
from app import app,db,rows
from studio import admin
from updates import DOCS

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS price_events(id INTEGER PRIMARY KEY,po INTEGER,line_no TEXT,sku TEXT,contract TEXT,price TEXT,source TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS gr_amounts(invoice INTEGER PRIMARY KEY,amount INTEGER);
    """)

def unit_price(page):
    prices=set()
    for m in re.finditer(r'\b(?:unit\s+price|price\s+per\s+unit|net\s+price)\b[ \t]*(?:\(SAR\)|SAR)?[ \t]*[:=]?[ \t]*(?:\r?\n[ \t]*)?([\d,]+\.\d{2,8})(?![\d.,/])',page,re.I):
        if re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)\.\d+',m[1]):
            prices.add(Decimal(m[1].replace(',','')))
    return str(prices.pop()) if len(prices)==1 else None

def save(c,pid,line,price,contract,source):
    if price is None:c.execute('DELETE FROM delivery_price WHERE line=?',(line['id'],))
    else:c.execute('INSERT OR REPLACE INTO delivery_price VALUES(?,?,?)',(line['id'],line['item_code'],float(price)))
    c.execute('INSERT INTO price_events(po,line_no,sku,contract,price,source) VALUES(?,?,?,?,?,?)',
              (pid,line['line_no'],line['item_code'],contract,price,source))

def apply_prices(c,pid,profile,source,amended=False):
    updated=0
    for line in c.execute('SELECT * FROM po_lines WHERE po_id=?',(pid,)).fetchall():
        num=line['line_no'].split('-')[0].lstrip('0')
        matches=[i for i in profile['items'] if num and str(i.get('line_no') or '').lstrip('0')==num and i['item_code']==line['item_code']]
        if len(matches)!=1:continue
        price=matches[0].get('unit_price')
        old=c.execute('SELECT price FROM delivery_price WHERE line=? AND sku=?',(line['id'],line['item_code'])).fetchone()
        if old and not amended:continue
        if price is None and not (amended and old and any('price' in f['change'].lower() and f['line_no'].lstrip('0')==num for f in profile.get('amendment_changes',[]))):continue
        save(c,pid,line,price,profile.get('contract',''),source)
        updated+=1
    return updated

@app.post('/api/reports/recover-prices')
def recover(request:Request,after:int=0):
    admin(request)
    from pdf_extract import extract
    with db() as c:
        docs=rows(c,"""SELECT d.*,p.number FROM po_documents d JOIN pos p ON d.po_id=p.id
            WHERE d.id>? AND d.document_type='PO' AND d.deleted_at IS NULL AND
            d.id=(SELECT max(id) FROM po_documents WHERE po_id=d.po_id AND document_type='PO' AND deleted_at IS NULL)
            ORDER BY d.id LIMIT 5""",(after,))
    count=failed=0
    for doc in docs:
        try:profile=extract((DOCS/doc['stored_name']).read_bytes())
        except Exception:
            failed+=1
            continue
        if profile['po_number']!=doc['number'] or profile['warnings']:
            failed+=1
            continue
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute("SELECT 1 FROM po_documents WHERE id=? AND document_type='PO' AND deleted_at IS NULL",(doc['id'],)).fetchone():
                count+=apply_prices(c,doc['po_id'],profile,'PDF '+str(doc['id']))
    return dict(updated=count,failed=failed,next=docs[-1]['id'] if len(docs)==5 else None)

def money(price,q):
    return str((Decimal(str(price))*q).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)) if price is not None else None

@app.get('/api/reports/prices/{pid}')
def values(pid:int):
    from po_workflow import open_lines
    with db() as c:
        prices={x['line']:x['price'] for x in c.execute('SELECT b.* FROM delivery_price b JOIN po_lines l ON l.id=b.line AND b.sku=l.item_code WHERE l.po_id=?',(pid,))}
        lines=open_lines(c,pid)
        for x in lines:
            price=prices.get(x['id'])
            x.update(price=price,ordered=money(price,x['quantity']),delivered=money(price,x['received']),balance=money(price,x['remaining']))
        checks=[]
        for inv in c.execute("SELECT i.*,g.amount FROM invoices i LEFT JOIN gr_amounts g ON g.invoice=i.id WHERE i.po_id=? AND i.status!='cancelled'",(pid,)):
            amounts=[money(prices.get(l),q) for l,q in c.execute('SELECT po_line_id,quantity FROM invoice_lines WHERE invoice_id=?',(inv['id'],))]
            if not amounts or None in amounts:continue
            expected=sum(Decimal(a) for a in amounts)
            gr=Decimal(inv['amount'])/100 if inv['amount'] is not None else None
            billed=Decimal(str(inv['value'])) if inv['value'] else None
            if any(x is not None and x!=expected for x in (gr,billed)):
                checks.append(dict(number=inv['number'],expected=expected,gr=gr,billed=billed))
        return dict(lines=lines,checks=checks,history=rows(c,'SELECT * FROM price_events WHERE po=? ORDER BY id DESC',(pid,)))
