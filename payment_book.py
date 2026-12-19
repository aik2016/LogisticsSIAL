"""NUPCO Excel payment advice. Keep source coordinates for every decision."""
import io,re
from collections import defaultdict
from datetime import date
from decimal import Decimal,InvalidOperation
from fastapi import HTTPException
from openpyxl import load_workbook

FIELDS={
 'payment':('paymentdocument','paymentdoc','paymentdocumentno'),
 'document':('documentno','documentnumber','document'),
 'invoice':('invoiceno','invoicenumber','invoice'),
 'po':('purchasedoc','purchasedocument','purchaseorder','pono','po','purchaseordernumber'),
 'amount':('amount','amountsar','amountinlocalcurrency'),
 'currency':('currency','curr','currencykey'),
 'reference':('reference','ref','text'),
 'posting':('postingdate',),'issued':('documentdate',)
}

def columns(row):
    names=[re.sub('[^a-z0-9]','',str(v).lower()) for v in row]
    return {k:next(names.index(a) for a in aliases if a in names)
            for k,aliases in FIELDS.items() if any(a in names for a in aliases)}

def matches(row):
    return {'payment','document','invoice','po','amount','currency'}<=columns(row).keys()

def display(cell):
    v=cell.value
    if isinstance(v,date):return v.strftime('%d.%m.%Y')
    if isinstance(v,(int,float)) and int(v)==v:
        return str(int(v)).zfill(len(cell.number_format) if re.fullmatch('0+',cell.number_format or '') else 0)
    return str(v if v is not None else '').strip()

def read(content):
    book=load_workbook(io.BytesIO(content),read_only=True,data_only=True)
    try:
        for sheet in book:
            idx=None
            for n,row in enumerate(sheet.rows,1):
                if n>100000:raise HTTPException(422,'Too many worksheet rows')
                if matches([x.value for x in row]):
                    idx=columns([x.value for x in row])
                    continue
                if not idx:continue
                x={k:display(row[i]) if i<len(row) else '' for k,i in idx.items()}
                if not any(x.values()):continue
                x.update(sheet=sheet.title,line=n)
                for k in ('posting','issued','reference'):x.setdefault(k,'')
                yield x
    finally:book.close()

def review(c,r):
    if not r['filename'].lower().endswith('.xlsx'):raise HTTPException(422,'Upload the NUPCO Excel workbook (.xlsx)')
    try:data=list(read(r['content']))
    except HTTPException:raise
    except Exception as exc:raise HTTPException(422,'Cannot read Excel workbook') from exc
    if not data:raise HTTPException(422,'Required Excel columns: Payment Document, Document No, Invoice No, Amount, Currency, Purchase Doc.')
    groups=defaultdict(list)
    for x in data:
        try:
            a=Decimal(x['amount'].replace(',',''))
            if not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',x['amount']) or not 0<a<=10**9 or a!=a.quantize(Decimal('.01')):raise ValueError()
            if x['currency'].upper()!='SAR' or not all(re.fullmatch('[0-9]{10}',x[k]) for k in ('payment','invoice','document','po')):raise ValueError()
        except (InvalidOperation,ValueError):
            x['state']='invalid'
            continue
        x['amount']=int(a*100)
        groups[x['payment'],x['document'],x['invoice']].append(x)
    totals={}
    for key,group in groups.items():
        x=group[0]
        old=c.execute('SELECT po_id,cents FROM advice_receipts WHERE payment_doc=? AND document_no=? AND invoice_no=?',key).fetchone()
        po=c.execute('SELECT * FROM pos WHERE number=?',(x['po'],)).fetchone()
        if len({(y['po'],y['amount']) for y in group})>1:state='conflict'
        elif old:state='duplicate' if po and tuple(old)==(po['id'],x['amount']) else 'conflict'
        elif not po:state='unknown'
        else:
            pid=po['id']
            baseline=c.execute('SELECT coalesce(sum(cents),0) FROM advice_receipts WHERE po_id=?',(pid,)).fetchone()[0]
            if baseline!=round((po['paid_amount'] or 0)*100) or not baseline and po['invoice_status'] in ('paid','partially_paid'):
                state='legacy'
            else:
                state='accumulate' if baseline or pid in totals else 'new'
                totals[pid]=totals.get(pid,baseline)+x['amount']
                bill=c.execute('SELECT due FROM bills WHERE po_id=? AND invoice=?',(pid,x['invoice'])).fetchone()
                found=c.execute("SELECT value FROM invoices WHERE po_id=? AND (number=? OR (number=? AND number!='')) AND value>0 AND status!='cancelled'",(pid,x['invoice'],x['reference'])).fetchall()
                x.update(pid=pid,cumulative=totals[pid],due=bill[0] if bill else round(found[0][0]*100) if len(found)==1 else None)
        x['state']=state
        for y in group[1:]:y['state']='conflict' if state=='conflict' else 'duplicate'
    return data
