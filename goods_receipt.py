"""NUPCO GR acknowledgements. Always reconcile the immutable source in the upload transaction."""
import re
from collections import Counter
from batch_dates import day, repair_inventory
from datetime import date
from fastapi import HTTPException
from app import Invoice, Status, reserve_invoice, transition_invoice, business_today


def parse(text):
    def one(pattern, source):
        values = re.findall(pattern, source, re.I | re.M)
        if len(values) != 1:
            raise ValueError
        return values[0]

    try:
        number = one(r'^[ \t]*(5\d{9})[ \t]*$', text)
        header = ' '.join(text.split())
        posting = one(r'Posting date.*?(\d{4}-\d\d-\d\d)', header)
        date.fromisoformat(posting)
        po = one(r'PO No\..*?\b((?:300\d|4[36]00)\d{6})\b', header)
        ref_field = one(r'Supplier Ref\.(.*?)Storage\.Loc', header)
        invoice = one(r'\b([TM]-INV-\d{4,}(?:-\d+)?|NP?\d{2,}|[TM]\d{4,})\b', ref_field).upper()
        table = text.split('Trade Item No.')[-1]
        rows = list(re.finditer(r'^[ \t]*(\d+)\s+(\d+)\s+(\d+)\b(.*)$', table, re.M))
        items = []
        for index, row in enumerate(rows):
            if int(row[1]) != index + 1:
                raise ValueError
            if row[3] == '20041' and 'Delivery Charges' in row[4]:
                continue
            qty, batch, expiry = one(
                r'\s(\d+|\d{1,3}(?:,\d{3})+)\s+EA\s+[\d,.]+\s+[\d,.]+\s+([\w/-]+)\s+(\d{4}-\d\d-\d\d)\s*$', row[4])
            date.fromisoformat(expiry)
            # Descriptions often wrap the SKU onto the next line.
            desc = re.split(r'\s+EA\s+', row[4])[0]
            following = table[row.end():rows[index+1].start() if index+1<len(rows) else None]
            sku = one(r'\b([A-Z][A-Z0-9]*-\d+[A-Z]*)\b', desc+' '+following)
            amount=re.search(r'\sEA\s+[\d,.]+\s+([\d,.]+)\s+',row[4])
            items.append(dict(amount=amount[1].replace(',','') if amount else None,line=str(int(row[2])), sku=sku.upper(), batch=batch,
                              expiry=expiry, quantity=int(qty.replace(',',''))))
        if not items or len(items) != len(re.findall(r'\bEA\b', table)) or re.search(r'Page\s+\d+\s+of\s+(?!1\b)\d+',header):
            return None
        return dict(number=number, invoice=invoice, po=po, posting=posting, items=items)
    except (ValueError, IndexError):
        return None


def require(ok, message):
    if not ok:
        raise HTTPException(409, 'GR · '+message)


def batch_candidates(c, sku, batch):
    # NUPCO GRs can omit the terminal E. Prefer the literal inventory lot.
    def lookup(code):
        return c.execute("""SELECT id,batch_no,expiry_date FROM batches
            WHERE item_code=? AND upper(trim(batch_no))=upper(trim(?))""",
            (sku,code)).fetchall()

    matches = lookup(batch)
    if not matches and re.fullmatch(r'[0-9]+',batch):
        matches = lookup(batch+'E')
    return matches


def match_batch(c, sku, batch, expiry):
    def block(reason, **details):
        raise HTTPException(409, dict(problem=reason, sku=sku, batch=batch, expiry=expiry, **details))

    matches = batch_candidates(c,sku,batch)
    if not matches:
        similar = [r[0] for r in c.execute("""SELECT batch_no FROM batches WHERE item_code=?
            AND substr(upper(trim(batch_no)),1,length(?))=upper(?) ORDER BY batch_no LIMIT 3""",
            (sku,batch,batch))] if len(batch)>=5 else []
        block('missing_batch', similar=similar)
    if len(matches)>1:
        block('ambiguous_batch')
    bid = matches[0]['id']
    repair_inventory(c,bid)
    stock = c.execute('SELECT * FROM batches WHERE id=?',(bid,)).fetchone()
    if day(stock['expiry_date']) != expiry:
        block('expiry_conflict', inventory=stock['expiry_date'])
    return stock


def reconcile(c, gr, po, document, actor):
    from followup import split_receipt
    pid, ref = po['id'], gr['invoice']
    require(gr['po']==po['number'], 'PO mismatch')
    require(gr['posting']<=business_today().isoformat(), 'Posting date is in the future')
    require(not po['archived'] and po['status'] not in ('cancelled','paid','uploaded'), 'Closed or cancelled PO')
    require(not c.execute('SELECT 1 FROM gr_postings WHERE number=? OR document=?',
                          (gr['number'],document)).fetchone(), 'Receipt already processed')
    wanted = Counter()
    for item in gr['items']:
        sku, batch = item['sku'], item['batch']
        lines = [r for r in c.execute('SELECT * FROM po_lines WHERE po_id=? AND upper(item_code)=?', (pid,sku))
                 if r['line_no'].strip().lstrip('0')==item['line']]
        require(len(lines)==1, f"Check PO line {item['line']} and {sku}")
        stock = match_batch(c, lines[0]['item_code'], batch, item['expiry'])
        require(item['quantity']>0, 'Invalid quantity')
        wanted[lines[0]['id'],stock['id']] += item['quantity']

    candidates = []
    for inv in c.execute("""SELECT * FROM invoices WHERE status!='cancelled'
            AND upper(coalesce(nullif(reference_number,''),number))=?""",(ref,)):
        require(inv['po_id']==pid, 'Invoice belongs to another PO')
        if c.execute('SELECT 1 FROM gr_postings WHERE invoice=?',(inv['id'],)).fetchone():
            continue
        lots = [dict(r) for r in c.execute('SELECT * FROM invoice_lines WHERE invoice_id=?',(inv['id'],))]
        available = Counter()
        for lot in lots:
            available[lot['po_line_id'],lot['batch_id']] += lot['quantity']
        if wanted <= available:
            candidates.append((inv,lots,available))
    require(len(candidates)<=1, 'Multiple possible shipments')
    if candidates:
        inv,lots,available = candidates[0]
        iid = inv['id']
        require(not c.execute('SELECT 1 FROM receipt_gr WHERE invoice=?',(iid,)).fetchone(), 'Already linked to a GR')
        if wanted != available:
            require(inv['status'] in ('booked','dispatched'), 'Partial match to a previous delivery')
            for lot in lots:
                key = lot['po_line_id'],lot['batch_id']
                lot['take'] = min(wanted[key],lot['quantity'])
                wanted[key] -= lot['take']
            iid = split_receipt(c,inv,lots)
    else:
        require(po['status'] not in ('delivered','gr_issued','uploaded','paid'), 'Check previous PO delivery')
        for line,batch in wanted:
            conflict = c.execute("""SELECT 1 FROM invoices i JOIN invoice_lines l ON l.invoice_id=i.id
                WHERE i.po_id=? AND i.status!='cancelled' AND i.id NOT IN (SELECT invoice FROM gr_postings)
                AND ((l.po_line_id=? AND l.batch_id=?) OR upper(coalesce(nullif(i.reference_number,''),i.number))=?)""",
                (pid,line,batch,ref)).fetchone()
            require(not conflict,'Check existing shipment and invoice reference')
        invoice = Invoice(number=ref,po_id=pid,lines=[
            dict(po_line_id=line,batch_id=batch,quantity=q) for (line,batch),q in wanted.items()])
        iid = reserve_invoice(invoice,c,reviewed_asn=True)['id']
    status = c.execute('SELECT status FROM invoices WHERE id=?',(iid,)).fetchone()[0]
    if status in ('booked','dispatched'):
        transition_invoice(c,iid,Status(status='delivered',confirmed=True,when=gr['posting']))
        c.execute('INSERT INTO receipt_note VALUES(?,?,?,?)',(iid,actor,'GR '+gr['number']+' · posting date',gr['posting']))
        status='delivered'
    if status=='delivered':
        transition_invoice(c,iid,Status(status='gr_issued',confirmed=True,when=gr['posting']))
        # Other invoices can still be awaiting their GR.
        if c.execute("SELECT 1 FROM invoices WHERE po_id=? AND status='delivered'",(pid,)).fetchone():
            c.execute("UPDATE pos SET status='delivered' WHERE id=? AND status='gr_issued'",(pid,))
    c.execute('INSERT INTO receipt_gr VALUES(?,?)',(iid,document))
    c.execute('INSERT INTO gr_postings VALUES(?,?,?,?,?)',(gr['number'],document,iid,ref,gr['posting']))
    from decimal import Decimal
    if all(i.get('amount') for i in gr['items']):
        amount=sum(Decimal(i['amount']) for i in gr['items'])
        c.execute('INSERT INTO gr_amounts VALUES(?,?)',(iid,round(amount*100)))
    total=sum(i['quantity'] for i in gr['items'])
    return f"GR {gr['number']} · {ref} · {total:,} pcs confirmed"
