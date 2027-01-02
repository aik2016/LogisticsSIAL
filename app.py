import csv
import io
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager, nullcontext
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from batch_dates import valid_pair

ROOT = Path(__file__).parent
DB = Path(os.getenv('LOGISTICS_DB', ROOT / 'logistics.db'))
app = FastAPI(title='Logistics Control')
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
SAUDI_TZ = ZoneInfo('Asia/Riyadh')



def business_today():
    return datetime.now(SAUDI_TZ).date()


@contextmanager
def db():
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def init_db():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS items (code TEXT PRIMARY KEY, description TEXT DEFAULT '', pcs_per_box INTEGER NOT NULL DEFAULT 1, boxes_per_pallet INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, item_code TEXT NOT NULL REFERENCES items(code), batch_no TEXT NOT NULL, mfg_date TEXT, expiry_date TEXT, quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0), UNIQUE(item_code,batch_no));
        CREATE TABLE IF NOT EXISTS pos (id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, customer TEXT DEFAULT '', customer_po TEXT DEFAULT '', address TEXT DEFAULT '', region TEXT DEFAULT '', value REAL DEFAULT 0, status TEXT DEFAULT 'open', overdue_reason TEXT DEFAULT '', notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS po_lines (id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL REFERENCES pos(id), line_no TEXT NOT NULL, item_code TEXT NOT NULL REFERENCES items(code), quantity INTEGER NOT NULL CHECK(quantity>0), due_date TEXT NOT NULL, address TEXT DEFAULT '', UNIQUE(po_id,line_no));
        CREATE TABLE IF NOT EXISTS invoices (id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, po_id INTEGER NOT NULL REFERENCES pos(id), status TEXT NOT NULL DEFAULT 'booked', asn_number TEXT DEFAULT '', asn_date TEXT DEFAULT '', asn_link TEXT DEFAULT '', asn_remarks TEXT DEFAULT '', dispatched_at TEXT, delivered_at TEXT, gr_at TEXT, uploaded_at TEXT, payment_status TEXT DEFAULT 'waiting', payment_reason TEXT DEFAULT '', value REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS open_qty_history (
            id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL,line_id INTEGER NOT NULL,sku TEXT NOT NULL,
            previous INTEGER NOT NULL, target INTEGER NOT NULL, baseline INTEGER NOT NULL,
            reason TEXT NOT NULL, actor TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
            active INTEGER NOT NULL DEFAULT 1);
        CREATE UNIQUE INDEX IF NOT EXISTS active_open_qty ON open_qty_history(line_id) WHERE active=1;
        CREATE TRIGGER IF NOT EXISTS reset_open_qty AFTER UPDATE OF quantity,item_code ON po_lines
            WHEN NEW.quantity<>OLD.quantity OR NEW.item_code<>OLD.item_code
            BEGIN UPDATE open_qty_history SET active=0 WHERE line_id=OLD.id; END;
        CREATE TRIGGER IF NOT EXISTS retire_open_qty AFTER DELETE ON po_lines
            BEGIN UPDATE open_qty_history SET active=0 WHERE line_id=OLD.id; END;
        CREATE TABLE IF NOT EXISTS invoice_lines (id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id), po_line_id INTEGER NOT NULL REFERENCES po_lines(id), batch_id INTEGER NOT NULL REFERENCES batches(id), quantity INTEGER NOT NULL CHECK(quantity>0));
        CREATE TABLE IF NOT EXISTS issues (id INTEGER PRIMARY KEY, po_id INTEGER REFERENCES pos(id), invoice_id INTEGER REFERENCES invoices(id), type TEXT NOT NULL, description TEXT NOT NULL, ticket_no TEXT DEFAULT '', status TEXT DEFAULT 'open', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, assigned_to TEXT NOT NULL, po_id INTEGER REFERENCES pos(id), due_date TEXT, status TEXT DEFAULT 'open', details TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS movements (id INTEGER PRIMARY KEY, batch_id INTEGER NOT NULL REFERENCES batches(id), invoice_id INTEGER REFERENCES invoices(id), quantity INTEGER NOT NULL, type TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS source_rows (id INTEGER PRIMARY KEY, source_name TEXT NOT NULL, sheet TEXT NOT NULL, row_number INTEGER NOT NULL, row_json TEXT NOT NULL, imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(source_name,sheet,row_number));
        CREATE TABLE IF NOT EXISTS source_status (id INTEGER PRIMARY KEY, source_name TEXT NOT NULL, po_number TEXT NOT NULL, value REAL, status TEXT DEFAULT '', invoice_reference TEXT DEFAULT '', invoice_status TEXT DEFAULT '', remaining_detail TEXT DEFAULT '', remarks TEXT DEFAULT '', observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(source_name,po_number));
        CREATE TABLE IF NOT EXISTS po_documents (id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL REFERENCES pos(id), filename TEXT NOT NULL, stored_name TEXT NOT NULL UNIQUE, uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS po_status_events (id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL REFERENCES pos(id), status TEXT NOT NULL, reason TEXT DEFAULT '', user_id INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS invoice_number_transfers (id INTEGER PRIMARY KEY, number TEXT NOT NULL, from_po_id INTEGER NOT NULL, to_po_id INTEGER NOT NULL, user_id INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS po_remaining_snapshot (po_id INTEGER NOT NULL REFERENCES pos(id), item_code TEXT NOT NULL, remaining_qty INTEGER NOT NULL CHECK(remaining_qty>=0), source_name TEXT NOT NULL, PRIMARY KEY(po_id,item_code));
        CREATE TABLE IF NOT EXISTS regional_po_rows (id INTEGER PRIMARY KEY, source_name TEXT NOT NULL, sheet TEXT NOT NULL, row_number INTEGER NOT NULL, po_number TEXT NOT NULL, region TEXT NOT NULL, status TEXT DEFAULT '', invoice_reference TEXT DEFAULT '', asn_number TEXT DEFAULT '', asn_date TEXT DEFAULT '', item_text TEXT DEFAULT '', planned_qty TEXT DEFAULT '', left_qty TEXT DEFAULT '', due_date TEXT DEFAULT '', address TEXT DEFAULT '', customer_po TEXT DEFAULT '', UNIQUE(source_name,sheet,row_number));
        CREATE TABLE IF NOT EXISTS po_invoice_numbers (po_id INTEGER PRIMARY KEY REFERENCES pos(id), number TEXT NOT NULL UNIQUE, assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, assigned_by INTEGER);
        CREATE TABLE IF NOT EXISTS po_document_relinks (po_number TEXT NOT NULL,filename TEXT NOT NULL,stored_name TEXT NOT NULL UNIQUE,sha256 TEXT DEFAULT '',document_type TEXT DEFAULT 'PO',uploaded_at TEXT DEFAULT '');
        ''')
        if 'address' not in [r['name'] for r in c.execute('PRAGMA table_info(po_lines)')]:
            c.execute("ALTER TABLE po_lines ADD COLUMN address TEXT DEFAULT ''")
        if 'cancelled_qty' not in [r['name'] for r in c.execute('PRAGMA table_info(po_lines)')]:
            c.execute('ALTER TABLE po_lines ADD COLUMN cancelled_qty INTEGER DEFAULT 0')
        for column,definition in [('invoice_status',"TEXT DEFAULT ''"),('marketplace_status',"TEXT DEFAULT ''"),('marketplace_reason',"TEXT DEFAULT ''"),('archived',"INTEGER DEFAULT 0"),('asn_number',"TEXT DEFAULT ''"),('asn_date',"TEXT DEFAULT ''"),('asn_link',"TEXT DEFAULT ''"),('created_at',"TEXT DEFAULT ''"),('po_created_at',"TEXT DEFAULT ''"),('address_ar',"TEXT DEFAULT ''"),('added_from_pdf',"INTEGER DEFAULT 0"),('paid_amount',"REAL DEFAULT 0"),('payment_reason',"TEXT DEFAULT ''")]:
            if column not in [r['name'] for r in c.execute('PRAGMA table_info(pos)')]:
                c.execute(f'ALTER TABLE pos ADD COLUMN {column} {definition}')
        if 'reference_number' not in [r['name'] for r in c.execute('PRAGMA table_info(invoices)')]:
            c.execute("ALTER TABLE invoices ADD COLUMN reference_number TEXT DEFAULT ''")
            c.execute("UPDATE invoices SET reference_number=number WHERE reference_number='' OR reference_number IS NULL")
        if 'edited_remarks' not in [r['name'] for r in c.execute('PRAGMA table_info(pos)')]:
            c.execute("ALTER TABLE pos ADD COLUMN edited_remarks TEXT")
        if 'evidence' not in [r['name'] for r in c.execute('PRAGMA table_info(po_documents)')]:
            c.execute("ALTER TABLE po_documents ADD COLUMN evidence TEXT DEFAULT ''")
        if 'sha256' not in [r['name'] for r in c.execute('PRAGMA table_info(po_documents)')]:
            c.execute("ALTER TABLE po_documents ADD COLUMN sha256 TEXT DEFAULT ''")
        if 'document_type' not in [r['name'] for r in c.execute('PRAGMA table_info(po_documents)')]:
            c.execute("ALTER TABLE po_documents ADD COLUMN document_type TEXT DEFAULT 'PO'")
        for column,definition in [('created_by','INTEGER'),('task_type',"TEXT DEFAULT ''"),('invoice_number',"TEXT DEFAULT ''"),('asn_number',"TEXT DEFAULT ''"),('asn_date',"TEXT DEFAULT ''"),('asn_link',"TEXT DEFAULT ''"),('asn_remarks',"TEXT DEFAULT ''"),('planned_delivery_date',"TEXT DEFAULT ''"),('submitted_at','TEXT'),('reviewed_at','TEXT')]:
            if column not in [r['name'] for r in c.execute('PRAGMA table_info(tasks)')]:
                c.execute(f'ALTER TABLE tasks ADD COLUMN {column} {definition}')
        if 'package_id' not in [r['name'] for r in c.execute('PRAGMA table_info(tasks)')]:
            c.execute('ALTER TABLE tasks ADD COLUMN package_id INTEGER')
        if 'shipment_invoice_id' not in [r['name'] for r in c.execute('PRAGMA table_info(tasks)')]:
            c.execute('ALTER TABLE tasks ADD COLUMN shipment_invoice_id INTEGER')
        c.execute('''UPDATE tasks SET package_id=(
            SELECT MIN(d.id) FROM po_documents d WHERE d.po_id=tasks.po_id
              AND d.filename=tasks.invoice_number||'.pdf' AND d.document_type='Merged Invoice'
            HAVING COUNT(*)=1)
            WHERE package_id IS NULL AND task_type IN ('asn_booking','warehouse_dispatch')
              AND (task_type='warehouse_dispatch' OR status='done')''')
        c.execute('''UPDATE tasks SET shipment_invoice_id=(
            SELECT MIN(i.id) FROM invoices i WHERE i.po_id=tasks.po_id
              AND (i.number=tasks.invoice_number OR i.reference_number=tasks.invoice_number)
              AND i.status='booked' HAVING COUNT(*)=1)
            WHERE shipment_invoice_id IS NULL AND task_type='warehouse_dispatch'
              AND status IN ('open','in_progress')''')
        # Apply family defaults only to items whose pallet size is still unknown.
        c.execute("UPDATE items SET boxes_per_pallet=14 WHERE boxes_per_pallet=0 AND code LIKE 'RIMZP-%'")
        c.execute("UPDATE items SET boxes_per_pallet=9 WHERE boxes_per_pallet=0 AND (code LIKE 'RIM-%' OR code LIKE 'RIB-%')")
        c.execute("UPDATE items SET boxes_per_pallet=12 WHERE boxes_per_pallet=0 AND code LIKE 'CTND-%'")
        c.execute("UPDATE pos SET invoice_status='' WHERE invoice_status='rcv_needed' AND status='open' AND NOT EXISTS (SELECT 1 FROM invoices WHERE invoices.po_id=pos.id)")
        c.execute("UPDATE pos SET customer_po='' WHERE (number LIKE '4600%' OR number LIKE '4300%') AND customer_po<>''")


init_db()


def rows(c, sql, args=()):
    return [dict(x) for x in c.execute(sql, args).fetchall()]


def missing(message):
    raise HTTPException(400, message)


def outstanding_by_line(c, lines, returns=None):
    """Allocate report balances to the latest due lines, then account for new deliveries."""
    snapshots={(r['po_id'],r['item_code']):r['remaining_qty'] for r in rows(c,"SELECT po_id,item_code,remaining_qty FROM po_remaining_snapshot WHERE source_name NOT LIKE 'amended PO %'")}
    regional=rows(c,'''SELECT p.id po_id,r.item_text,r.left_qty,r.planned_qty FROM regional_po_rows r
        JOIN pos p ON p.number=r.po_number WHERE r.source_name=
        (SELECT source_name FROM regional_po_rows ORDER BY id DESC LIMIT 1)''')
    parsed_regional={}
    for row in regional:
        quantity=row['left_qty'] if row['left_qty']!='' else row['planned_qty']
        for code,count in regional_item_quantities(row['item_text'],quantity):
            key=(row['po_id'],code)
            parsed_regional[key]=parsed_regional.get(key,0)+count
    amended={(r['po_id'],r['item_code']) for r in rows(c,"SELECT po_id,item_code FROM po_remaining_snapshot WHERE source_name LIKE 'amended PO %'")}
    for key,count in parsed_regional.items():
        if key not in amended:snapshots.setdefault(key,count)
    snapshot_pos={po_id for po_id,_ in snapshots}
    grouped={}
    for line in lines:grouped.setdefault((line['po_id'],line['item_code']),[]).append(line)
    result={}
    for key,group in grouped.items():
        if key in amended:
            for line in group:result[line['id']]=max(0,line['quantity']-(line.get('delivered_qty') or 0)-(line.get('cancelled_qty') or 0))
        elif key in snapshots:
            remaining=snapshots[key]
            for line in sorted(group,key=lambda x:(x['due_date'],x['id']),reverse=True):
                base=min(line['quantity'],remaining)
                remaining-=base
                result[line['id']]=max(0,base-(line.get('delivered_qty') or 0)-(line.get('cancelled_qty') or 0))
        elif key[0] in snapshot_pos:
            for line in group:result[line['id']]=0
        else:
            for line in group:result[line['id']]=max(0,line['quantity']-(line.get('delivered_qty') or 0)-(line.get('cancelled_qty') or 0))
    po_ids={line['po_id'] for line in lines}
    edits={r['line_id']:r for r in rows(c,'SELECT * FROM open_qty_history WHERE active=1')}
    for line in lines:
        edit=edits.get(line['id'])
        if edit and edit['po_id']==line['po_id'] and edit['sku']==line['item_code']:
            result[line['id']]=edit['baseline']-(line.get('delivered_qty') or 0)-(line.get('cancelled_qty') or 0)
    returned=rows(c,"""SELECT invoice_id,batch_id,SUM(quantity) quantity FROM movements
        WHERE type='return' GROUP BY invoice_id,batch_id""")
    for entry in returned:
        quantity=entry['quantity']
        matched=rows(c,"""SELECT il.po_line_id,il.quantity,l.po_id FROM invoice_lines il
            JOIN po_lines l ON l.id=il.po_line_id WHERE il.invoice_id=? AND il.batch_id=? ORDER BY il.id""",
            (entry['invoice_id'],entry['batch_id']))
        for line in matched:
            allocated=min(quantity,line['quantity'])
            quantity-=allocated
            if line['po_id'] in po_ids and line['po_line_id'] in result:
                result[line['po_line_id']]+=allocated
                if returns is not None:
                    lid=line['po_line_id']
                    returns[lid]=returns.get(lid,0)+allocated
    for line in lines:
        key=line['id']
        result[key]=max(0,result[key])
    return result


def regional_item_quantities(item_text, quantity_text):
    """Read item quantities from the regional workbook, including its compact two-item rows."""
    text=str(item_text or '').strip().upper()
    raw=str(quantity_text or '').replace(',','').strip()
    code=re.search(r'\b(?:CTND|RIMZP|RIM|RIB)-\d+\b',text)
    if code and raw.isdigit():return [(code.group(),int(raw))]
    compact=re.fullmatch(r'(RIMZP|RIM|RIB)\s+(\d+),(\d+)',text)
    amounts=re.fullmatch(r'(\d+)\.(\d)',raw)
    if compact and amounts:
        family,first,second=compact.groups()
        return [(f'{family}-{first}',int(amounts.group(1))),
                (f'{family}-{second}',int(amounts.group(2))*100)]
    return []


class Item(BaseModel):
    code: str
    description: str = ''
    pcs_per_box: int = Field(gt=0)
    boxes_per_pallet: int = Field(ge=0)


def pallet_size(code: str) -> int:
    code = code.upper()
    if code.startswith('RIMZP-'): return 14
    if code.startswith(('RIM-', 'RIB-')): return 9
    if code.startswith('CTND-'): return 12
    return 0


class Batch(BaseModel):
    item_code: str
    batch_no: str
    mfg_date: str = ''
    expiry_date: str = ''
    quantity: int = Field(ge=0)


class PO(BaseModel):
    number: str
    kind: str = 'tender'
    customer: str = ''
    customer_po: str = ''
    address: str = ''
    region: str = ''
    value: float = 0
    notes: str = ''


class POLine(BaseModel):
    line_no: str
    item_code: str
    quantity: int = Field(gt=0)
    due_date: date
    address: str = ''


class InvoiceLine(BaseModel):
    po_line_id: int
    batch_id: int
    quantity: int = Field(gt=0)


class Invoice(BaseModel):
    number: str
    po_id: int
    value: float = 0
    asn_number: str = ''
    asn_date: str = ''
    asn_link: str = ''
    asn_remarks: str = ''
    lines: list[InvoiceLine]


class Status(BaseModel):
    status: str
    confirmed: bool = False
    when: str = ''


class Issue(BaseModel):
    po_id: int | None = None
    invoice_id: int | None = None
    type: str
    description: str
    ticket_no: str = ''



RELEASE='20270102-sial.12'

@app.get('/release')
def release():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(RELEASE, headers={'Cache-Control':'no-store'})

def is_direct_ngh(po):
    address=((po['address'] or '')+' '+(po['address_ar'] or '')).lower()
    customer=(po['customer'] or '').lower()
    return (po['number'].startswith('300') and not any(x in address for x in ('nupco','نوبكو'))
            and any(x in address+' '+customer for x in ('ngh','national guard','الحرس الوطني')))

@app.get('/')
def home():
    return FileResponse(ROOT / 'static' / 'index.html', headers={'Cache-Control': 'no-store, must-revalidate'})


def dashboard_data():
    today = business_today()
    with db() as c:
        pos = rows(c, '''SELECT p.*, MIN(l.due_date) due_date, SUM(l.quantity) ordered_qty,SUM(COALESCE(l.cancelled_qty,0)) cancelled_qty,
          (SELECT ss.status FROM source_status ss WHERE ss.po_number=p.number ORDER BY ss.id DESC LIMIT 1) source_status,
          (SELECT ss.invoice_status FROM source_status ss WHERE ss.po_number=p.number ORDER BY ss.id DESC LIMIT 1) source_invoice_status,
          (SELECT ss.remaining_detail FROM source_status ss WHERE ss.po_number=p.number ORDER BY ss.id DESC LIMIT 1) source_remaining,
          (SELECT ss.invoice_reference FROM source_status ss WHERE ss.po_number=p.number ORDER BY ss.id DESC LIMIT 1) source_invoice_reference,
          COALESCE(p.edited_remarks,(SELECT ss.remarks FROM source_status ss WHERE ss.po_number=p.number ORDER BY ss.id DESC LIMIT 1)) source_remarks,
          (SELECT ss.stage FROM source_status ss WHERE ss.po_number=p.number ORDER BY ss.id DESC LIMIT 1) source_stage,
          COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE i.po_id=p.id AND i.status IN ('delivered','gr_issued','uploaded','paid')),0) delivered_qty
          FROM pos p LEFT JOIN po_lines l ON l.po_id=p.id GROUP BY p.id ORDER BY due_date''')
        nupco_paid={r['number'] for r in rows(c,"""SELECT DISTINCT p.number
          FROM nupco_records n JOIN pos p ON p.number=n.po_number OR
            (n.po_number='' AND n.supplier_reference<>'' AND EXISTS (
              SELECT 1 FROM invoices i WHERE i.po_id=p.id AND
                (i.number=n.supplier_reference OR i.reference_number=n.supplier_reference)))
          WHERE n.kind IN ('invoicing','invoices') AND LOWER(TRIM(n.status))='paid'""")}
        for p in pos:
            due = date.fromisoformat(p['due_date']) if p['due_date'] else None
            p['days_to_due'] = (due-today).days if due else None
            source_done = (p['source_status'] or '').lower().startswith('delivered') and str(p['source_remaining'] or '').strip() in ('0','0.0','0.00')
            p['historical_only']=bool(source_done and not p['delivered_qty'])
            if p['historical_only']: p['delivered_qty'] = p['ordered_qty']
            outstanding = not source_done and ((p['delivered_qty'] or 0) < (p['ordered_qty'] or 0))
            p['urgent'] = bool(due and due < today and outstanding)
            p['reminder'] = p['days_to_due'] is not None and 0 <= p['days_to_due'] <= 14 and outstanding
        stock = rows(c, '''SELECT i.code,i.description,i.pcs_per_box,i.boxes_per_pallet,COALESCE(SUM(b.quantity),0) physical,
          COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices v ON v.id=il.invoice_id JOIN batches bx ON bx.id=il.batch_id WHERE bx.item_code=i.code AND v.status IN ('booked','dispatched')),0) booked
          FROM items i LEFT JOIN batches b ON b.item_code=i.code GROUP BY i.code ORDER BY i.code''')
        for s in stock: s['free'] = s['physical'] - s['booked']
        invoices = rows(c, '''SELECT i.*,p.number po_number,
          COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il WHERE il.invoice_id=i.id),0) quantity
          FROM invoices i JOIN pos p ON p.id=i.po_id ORDER BY i.id DESC''')
        # Link each invoice only to the actual item lines it covers.
        allocations={}
        for x in rows(c,"SELECT invoice_id,po_line_id,SUM(quantity) qty FROM invoice_lines GROUP BY invoice_id,po_line_id"):
            allocations.setdefault(x['invoice_id'],{})[x['po_line_id']]=x['qty']
        links={}
        shipments={}
        for inv in invoices:
            inv['line_qty']=allocations.get(inv['id'],{})
            if inv['status'] in ('booked','dispatched') and inv['asn_number']:
                links.setdefault(inv['po_id'],[]).append(inv)
                for line_id in inv['line_qty']:
                    shipments.setdefault(line_id,[]).append({key:inv[key] for key in ('asn_number','asn_date','status')})
        from ledger_actions import details
        details(c,invoices)
        unsafe={lot['po_line_id'] for i in invoices if i['status'] in ('booked','dispatched') for lot in i['lots'] if (lot['expiry_date'] or '') < max(today.isoformat(),i['asn_date'] or '')}
        consumed={(i['po_id'],i['asn_number']) for i in invoices if i['asn_number']}
        for order in pos:
            order['manual_asn']=bool(order['asn_number'] and (order['id'],order['asn_number']) not in consumed)
            linked=links.get(order['id'],[])
            if linked:
                order['active_asns']=[dict(number=i['asn_number'],date=i['asn_date']) for i in linked]
                order.update(asn_number=linked[0]['asn_number'],asn_date=linked[0]['asn_date'])
        raw_region_rows=rows(c,'''SELECT r.* FROM regional_po_rows r WHERE r.source_name=
          (SELECT source_name FROM regional_po_rows ORDER BY id DESC LIMIT 1) ORDER BY po_number,row_number''')
        region_rows=[]
        for row in raw_region_rows:
            quantity=row['left_qty'] if row['left_qty']!='' else row['planned_qty']
            parsed=regional_item_quantities(row['item_text'],quantity)
            if len(parsed)>1:
                for code,count in parsed:
                    expanded=dict(row);expanded['item_text']=code;expanded['planned_qty']=str(count)
                    expanded['left_qty']=str(count);region_rows.append(expanded)
            else:region_rows.append(row)
        regional_pos={r['po_number'] for r in region_rows}
        for p in pos:
            p['is_outstanding']=(p['number'] in regional_pos or bool(p['added_from_pdf'])) and not p['archived'] and p['status'] not in ('dispatched','delivered','gr_issued')
            p['is_ngh']=is_direct_ngh(p)
            cancelled=c.execute('SELECT COALESCE(SUM(cancelled_qty),0) FROM po_lines WHERE po_id=?',(p['id'],)).fetchone()[0]
            ordered=p['ordered_qty'] or 0
            p['payable_amount']=round((p['value'] or 0)*max(0,ordered-cancelled)/ordered,2) if ordered else p['value'] or 0
            if (p['source_stage']=='paid' or p['number'] in nupco_paid) and p['invoice_status']!='partially_paid':
                p['invoice_status']='paid'
            p['awaiting_payment_review']=False

        due_lines = rows(c, '''SELECT p.id po_id,p.number,p.customer,p.customer_po,p.region,p.value,p.status,p.overdue_reason,
           l.id,l.line_no,l.item_code,l.quantity,l.quantity ordered_qty,l.cancelled_qty,l.due_date,
           COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE il.po_line_id=l.id AND i.status IN ('delivered','gr_issued','uploaded','paid')),0) delivered_qty
           FROM po_lines l JOIN pos p ON p.id=l.po_id''')
        returns={}
        remaining=outstanding_by_line(c,due_lines,returns)
        net_delivered={l['id']:max(0,l['delivered_qty']-returns.get(l['id'],0)) for l in due_lines}
        status_by_id = {p['id']:p for p in pos}
        po_remaining={}
        for line in due_lines:
            line['outstanding_qty']=remaining[line['id']]
            pid=line['po_id']
            po_remaining[pid]=po_remaining.get(pid,0)+line['outstanding_qty']
        corrected={r[0] for r in c.execute('SELECT DISTINCT po_id FROM open_qty_history WHERE active=1')}
        reserved_by_po={row['po_id']:row['qty'] for row in rows(c,"""SELECT i.po_id,SUM(l.quantity) qty FROM invoices i
            JOIN invoice_lines l ON l.invoice_id=i.id WHERE i.status IN ('booked','dispatched') GROUP BY i.po_id""")}
        for p in pos:
            p['remaining_qty']=po_remaining.get(p['id'],0)
            p['booked_qty']=reserved_by_po.get(p['id'],0)
            p['unbooked_qty']=max(0,p['remaining_qty']-p['booked_qty'])
            tracked=p['number'] in regional_pos or p['added_from_pdf'] or p['id'] in corrected or p['booked_qty'] or not regional_pos
            p['is_pending']=bool(tracked and p['remaining_qty'] and not p['archived']
                and p['status'] not in ('paid','cancelled') and p['number'] not in ('4600137745','4600163415'))
            p['is_outstanding']=p['is_pending'] and p['unbooked_qty']>0 and p['status']!='dispatched'
            p['urgent']=p['reminder']=False
            if p['is_pending']:p['due_date']=None
        urgent=[];reminders=[]
        for line in due_lines:
            p=status_by_id[line['po_id']]
            if not p['is_pending'] or not line['outstanding_qty']:continue
            due=line['due_date']
            if not due:continue
            days=(date.fromisoformat(due)-today).days
            if not p['due_date'] or due<p['due_date']:
                p['due_date']=due
                p['days_to_due']=days
            line.update(days_to_due=days,urgent=days<0,source_status=p['source_status'])
            if days<0:
                urgent.append(line)
                p['urgent']=True
            elif days<=14:
                reminders.append(line)
                p['reminder']=True
        batch_rows=rows(c,'''SELECT b.*,b.quantity-COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE il.batch_id=b.id AND i.status IN ('booked','dispatched')),0) free_quantity FROM batches b ORDER BY b.id DESC''')
        years=system_settings.settings(c)["shelfYears"]
        for batch in batch_rows:
            batch["date_review"] = not valid_pair(batch["mfg_date"],batch["expiry_date"],years)
        for line in due_lines:
            po=status_by_id[line['po_id']]
            po['delivered_qty']=max(0,(po['delivered_qty'] or 0)-returns.get(line['id'],0))
        labels={}
        for entry in rows(c,'SELECT * FROM workbook_labels'):
            labels.setdefault(entry['line'],{})[entry['invoice']]=entry
        return {'today':today.isoformat(),'pos':pos,'stock':stock,'batches':batch_rows, 'invoices':invoices,
                'issues':rows(c,'SELECT * FROM issues ORDER BY id DESC'), 'tasks':[],
                'shipment_history':rows(c,"""SELECT e.po_id,e.status,e.reason,e.created_at,COALESCE(u.username,'') actor
                    FROM po_status_events e LEFT JOIN users u ON u.id=e.user_id
                    WHERE e.status IN ('booked','with_warehouse','returned_to_accountant','dispatched','due_rescheduled') ORDER BY e.id DESC"""),
                 'lines':[dict(line,labels=labels.get(line['id'],{}),returned_qty=returns.get(line['id'],0),reservation_issue=line['id'] in unsafe,shipments=shipments.get(line['id'],[]),outstanding_qty=remaining.get(line['id']),received_qty=net_delivered[line['id']]) for line in rows(c,"""SELECT l.*,p.number po_number,i.pcs_per_box,i.boxes_per_pallet,COALESCE(r.qty,0) reserved_qty
                    FROM po_lines l JOIN pos p ON p.id=l.po_id JOIN items i ON i.code=l.item_code
                    LEFT JOIN (SELECT il.po_line_id,SUM(il.quantity) qty FROM invoice_lines il
                    JOIN invoices v ON v.id=il.invoice_id WHERE v.status IN ('booked','dispatched')
                    GROUP BY il.po_line_id) r ON r.po_line_id=l.id ORDER BY l.due_date""")],
                'reminders':reminders, 'urgent':urgent,
                'documents':rows(c,'SELECT d.id,d.po_id,d.filename,d.document_type,d.uploaded_at,d.evidence FROM po_documents d WHERE d.deleted_at IS NULL ORDER BY d.id DESC'),
                'regional_rows':region_rows,
                'assigned_invoice_numbers':rows(c,'SELECT n.po_id,n.number FROM po_invoice_numbers n'),
                'status_options':rows(c,'SELECT key,value FROM settings WHERE key IN ("po_status_options","invoice_status_options")')}


@app.get('/api/dashboard')
def dashboard(request:Request):
    data=dashboard_data()
    user=request.state.user
    if user.get('role')=='warehouse':
        assigned={t['po_id'] for t in data['tasks'] if t['assigned_to']==user['username'] and t['po_id'] is not None and t.get('task_type')=='warehouse_dispatch'}
        data['pos']=[p for p in data['pos'] if p['id'] in assigned]
        numbers={p['number'] for p in data['pos']}
        data['lines']=[x for x in data['lines'] if x['po_number'] in numbers]
        packages={t['package_id'] for t in data['tasks'] if t['assigned_to']==user['username'] and t.get('task_type')=='warehouse_dispatch'}
        data['documents']=[x for x in data['documents'] if x['id'] in packages]
        data['tasks']=[x for x in data['tasks'] if x['assigned_to']==user['username'] and x.get('task_type')=='warehouse_dispatch']
        data['regional_rows']=[];data['reminders']=[];data['urgent']=[];data['issues']=[]
        data['shipment_history']=[];data['stock']=[];data['batches']=[];data['invoices']=[];data['assigned_invoice_numbers']=[]
        for p in data['pos']:p['value']=None
        return data
    if not user['is_admin']:data['shipment_history']=[]
    if user['is_admin'] or 'reports_view' in user['permissions'].split(','): return data
    perms=set(user['permissions'].split(','))
    if not perms & {'pos_view','pos_edit','invoice_edit','issue_edit','accounting_edit'}:
        assigned={t['po_id'] for t in data['tasks'] if t['assigned_to']==user['username'] and t['po_id'] is not None}
        data['pos']=[p for p in data['pos'] if p['id'] in assigned]
        numbers={p['number'] for p in data['pos']}
        data['lines']=[x for x in data['lines'] if x['po_number'] in numbers]
        data['reminders']=[x for x in data['reminders'] if x['po_id'] in assigned]
        data['urgent']=[x for x in data['urgent'] if x['po_id'] in assigned]
        data['regional_rows']=[x for x in data['regional_rows'] if x['po_number'] in numbers]
        data['assigned_invoice_numbers']=[x for x in data['assigned_invoice_numbers'] if x['po_id'] in assigned]
        data['documents']=[x for x in data['documents'] if x['po_id'] in assigned]
        for p in data['pos']:p['value']=None
    else:
        for p in data['pos']+data['lines']+data['reminders']+data['urgent']:p['value']=None
    if not perms & {'inventory_view','inventory_edit','invoice_edit'}:data['stock']=data['batches']=[]
    if 'invoice_edit' not in perms:data['invoices']=[]
    if 'issue_edit' not in perms:data['issues']=[]
    if 'task_edit' not in perms:data['tasks']=[]
    else:data['tasks']=[task for task in data['tasks'] if task['assigned_to']==user['username']]
    return data


@app.post('/api/items')
def add_item(v: Item):
    with db() as c:
        try: c.execute('INSERT INTO items(code,description,pcs_per_box,boxes_per_pallet) VALUES(?,?,?,?)',(v.code.upper(),v.description,v.pcs_per_box,v.boxes_per_pallet or pallet_size(v.code)))
        except sqlite3.IntegrityError as e: missing(str(e))
    return {'ok':True}


@app.post('/api/batches')
def add_batch(v: Batch):
    with db() as c:
        try:
            existing = c.execute('SELECT id FROM batches WHERE item_code=? AND batch_no=?',(v.item_code,v.batch_no)).fetchone()
            if existing:
                c.execute('UPDATE batches SET quantity=quantity+? WHERE id=?',(v.quantity,existing['id']))
                bid=existing['id']
            else:
                bid=c.execute('INSERT INTO batches(item_code,batch_no,mfg_date,expiry_date,quantity) VALUES(?,?,?,?,?)',tuple(v.model_dump().values())).lastrowid
            c.execute("INSERT INTO movements(batch_id,quantity,type) VALUES(?,?,'receipt')",(bid,v.quantity))
        except sqlite3.IntegrityError as e: missing(str(e))
    return {'id':bid}


@app.post('/api/pos')
def add_po(v: PO):
    if not (v.number.startswith('300') or v.number.startswith('4600') or v.number.startswith('4300')): missing('PO number must start with 300, 4300 or 4600')
    with db() as c:
        try: pid=c.execute('INSERT INTO pos(number,kind,customer,customer_po,address,region,value,notes) VALUES(?,?,?,?,?,?,?,?)',tuple(v.model_dump().values())).lastrowid
        except sqlite3.IntegrityError as e: missing(str(e))
    return {'id':pid}


@app.post('/api/pos/{po_id}/lines')
def add_line(po_id:int,v:POLine):
    with db() as c:
        try: lid=c.execute('INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date,address) VALUES(?,?,?,?,?,?)',(po_id,v.line_no,v.item_code,v.quantity,v.due_date.isoformat(),v.address)).lastrowid
        except sqlite3.IntegrityError as e: missing(str(e))
    return {'id':lid}


@app.patch('/api/pos/{po_id}')
async def update_po(po_id:int,request:Request):
    v=await request.json()
    allowed={'customer','customer_po','address','region','value','status','overdue_reason','notes'}
    updates={k:v[k] for k in v if k in allowed}
    if not updates: missing('No valid fields')
    with db() as c:
        c.execute('UPDATE pos SET '+','.join(f'{k}=?' for k in updates)+' WHERE id=?',(*updates.values(),po_id))
    return {'ok':True}


@app.post('/api/invoices')
def add_invoice(v:Invoice):
    return reserve_invoice(v)


def reserve_invoice(v:Invoice, connection=None, *, reviewed_asn=False):
    if not v.lines: missing('Invoice needs at least one line')
    with (db() if connection is None else nullcontext(connection)) as c:
        if connection is None:c.execute('BEGIN IMMEDIATE')
        po=c.execute('SELECT number,archived,status FROM pos WHERE id=?',(v.po_id,)).fetchone()
        if not po: missing('PO not found')
        if po['archived']: missing('Paid PO is archived; reopen it before booking a new invoice')
        if not v.number.strip(): missing('Invoice reference required')
        prefix = 'M' if po['number'].startswith('300') else 'T'
        reference=v.number.strip().upper()
        assigned=c.execute('SELECT number FROM po_invoice_numbers WHERE po_id=?',(v.po_id,)).fetchone()
        if assigned and reference!=assigned['number'] and not reviewed_asn:missing('Use the invoice number already assigned to this PO')
        legacy=bool(__import__('re').fullmatch(r'(?:0\d{2,}|N\d{2,})',reference))
        if reviewed_asn and re.fullmatch(r"(?:NP[0-9]+|[MT]-INV-[0-9]{4}-[0-9]+)",reference): legacy=True
        if not legacy and not __import__('re').fullmatch(prefix+r'(?:\d{4,}|-INV-\d{4,})',reference): missing(f'Invoice number must start with {prefix}, {prefix}-INV-, 000, or N00')
        reserved=c.execute('SELECT po_id FROM po_invoice_numbers WHERE number=?',(reference,)).fetchone()
        if reserved and reserved['po_id']!=v.po_id:raise HTTPException(409,{'message':'Invoice number assigned to another PO'})
        existing_number=c.execute('''SELECT i.id,i.po_id,p.number po_number FROM invoices i JOIN pos p ON p.id=i.po_id
          WHERE UPPER(COALESCE(NULLIF(i.reference_number,''),i.number))=? ORDER BY i.id''',(reference,)).fetchone()
        if existing_number and (existing_number['po_id']!=v.po_id or (connection is None and not po['number'].startswith('300'))):
            raise HTTPException(409,{'message':'Invoice number already booked','invoice_id':existing_number['id'],'po_number':existing_number['po_number']})
        po_lines=rows(c,'''SELECT l.id,l.po_id,l.item_code,l.quantity,l.cancelled_qty,l.due_date,
          COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id
            WHERE il.po_line_id=l.id AND i.status IN ('delivered','gr_issued','uploaded','paid')),0) delivered_qty
          FROM po_lines l WHERE l.po_id=?''',(v.po_id,))
        remaining=outstanding_by_line(c,po_lines)
        seen_lines = {}
        seen_batches = {}
        for line in v.lines:
            row=c.execute('''SELECT l.quantity,l.item_code,b.item_code batch_item,b.quantity stock,
              COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE il.po_line_id=l.id AND i.status IN ('booked','dispatched')),0) reserved_line,
              COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE il.batch_id=b.id AND i.status IN ('booked','dispatched')),0) reserved
              FROM po_lines l JOIN batches b ON b.id=? WHERE l.id=? AND l.po_id=?''',(line.batch_id,line.po_line_id,v.po_id)).fetchone()
            if not row or row['item_code']!=row['batch_item']: missing('Line and batch must belong to the same item and PO')
            seen_lines[line.po_line_id] = seen_lines.get(line.po_line_id, 0) + line.quantity
            seen_batches[line.batch_id] = seen_batches.get(line.batch_id, 0) + line.quantity
            if row['reserved_line']+seen_lines[line.po_line_id]>remaining.get(line.po_line_id,0): missing('Invoice quantity exceeds outstanding PO line quantity')
            if row['reserved']+seen_batches[line.batch_id]>row['stock']: missing('Insufficient free batch stock')
        try:
            internal=reference
            if existing_number:
                index=2
                while c.execute('SELECT 1 FROM invoices WHERE number=?',(f'{reference}#{index}',)).fetchone():index+=1
                internal=f'{reference}#{index}'
            c.execute('INSERT INTO po_invoice_numbers(po_id,number) VALUES(?,?) ON CONFLICT(po_id) DO NOTHING',(v.po_id,reference))
            iid=c.execute('INSERT INTO invoices(number,reference_number,po_id,value,asn_number,asn_date,asn_link,asn_remarks) VALUES(?,?,?,?,?,?,?,?)',(internal,reference,v.po_id,v.value,v.asn_number,v.asn_date,v.asn_link,v.asn_remarks)).lastrowid
            c.executemany('INSERT INTO invoice_lines(invoice_id,po_line_id,batch_id,quantity) VALUES(?,?,?,?)',[(iid,l.po_line_id,l.batch_id,l.quantity) for l in v.lines])
        except sqlite3.IntegrityError as e: missing(str(e))
    return {'id':iid,'status':'booked'}


@app.patch('/api/invoices/{invoice_id}/status')
def invoice_status(invoice_id:int,v:Status):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        return transition_invoice(c,invoice_id,v)


def transition_invoice(c,invoice_id,v):
    valid={'booked','dispatched','delivered','gr_issued','uploaded','paid','cancelled'}
    if v.status not in valid: missing('Unknown status')
    inv=c.execute('SELECT * FROM invoices WHERE id=?',(invoice_id,)).fetchone()
    if not inv: raise HTTPException(404,'Invoice not found')
    old=inv['status']
    allowed={'booked':{'dispatched','delivered','cancelled'},'dispatched':{'delivered','cancelled'},'delivered':{'gr_issued'},'gr_issued':{'uploaded'},'uploaded':{'paid'},'paid':set(),'cancelled':set()}
    if v.status not in allowed[old]: missing(f'Cannot move from {old} to {v.status}')
    if not v.confirmed: missing('Confirmation required for inventory or financial status changes')
    if v.status=='delivered':
        for line in rows(c,'SELECT batch_id,quantity FROM invoice_lines WHERE invoice_id=?',(invoice_id,)):
            stock=c.execute('SELECT quantity FROM batches WHERE id=?',(line['batch_id'],)).fetchone()['quantity']
            if stock<line['quantity']: missing('Insufficient batch stock to deliver')
            c.execute('UPDATE batches SET quantity=quantity-? WHERE id=?',(line['quantity'],line['batch_id']))
            c.execute("INSERT INTO movements(batch_id,invoice_id,quantity,type) VALUES(?,?,?,'delivery')",(line['batch_id'],invoice_id,-line['quantity']))
    column={'dispatched':'dispatched_at','delivered':'delivered_at','gr_issued':'gr_at','uploaded':'uploaded_at'}.get(v.status)
    if column: c.execute(f'UPDATE invoices SET status=?,{column}=? WHERE id=?',(v.status,v.when or business_today().isoformat(),invoice_id))
    else: c.execute('UPDATE invoices SET status=? WHERE id=?',(v.status,invoice_id))
    po_id=inv['po_id']
    if v.status=='cancelled' and not c.execute("SELECT 1 FROM invoices WHERE po_id=? AND status='dispatched'",(po_id,)).fetchone():
        c.execute("UPDATE pos SET status='dispatch_cancelled' WHERE id=? AND status='dispatched'",(po_id,))
    if v.status in ('dispatched','delivered','gr_issued'):
        totals=c.execute('''SELECT COALESCE(SUM(l.quantity-coalesce(l.cancelled_qty,0)),0) ordered,
          COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id
            WHERE i.po_id=? AND i.status IN ('delivered','gr_issued','uploaded','paid')),0) delivered
          FROM po_lines l WHERE l.po_id=?''',(po_id,po_id)).fetchone()
        if v.status=='dispatched':
            c.execute("UPDATE pos SET status='dispatched' WHERE id=? AND status IN ('open','asn_booked')",(po_id,))
        elif totals['ordered'] and totals['delivered']>=totals['ordered']:
            c.execute('UPDATE pos SET status=? WHERE id=?',(v.status,po_id))
        elif v.status=='delivered' and not c.execute("SELECT 1 FROM invoices WHERE po_id=? AND status='dispatched'",(po_id,)).fetchone():
            c.execute("UPDATE pos SET status=CASE WHEN EXISTS(SELECT 1 FROM invoices WHERE po_id=? AND status='booked') THEN 'booked' ELSE 'open' END WHERE id=?",(po_id,po_id))
    if v.status=='uploaded':c.execute("UPDATE pos SET invoice_status='invoiced_up' WHERE id=?",(po_id,))
    if v.status=='paid':
        remaining=c.execute("SELECT COUNT(*) FROM invoices WHERE po_id=? AND status!='paid'",(po_id,)).fetchone()[0]
        po=c.execute('SELECT status FROM pos WHERE id=?',(po_id,)).fetchone()
        if remaining==0 and po['status'] in ('delivered','gr_issued'):
            c.execute("UPDATE pos SET invoice_status='paid',archived=1 WHERE id=?",(po_id,))
    return {'ok':True}


@app.post('/api/invoices/{invoice_id}/returns')
async def return_stock(invoice_id:int,request:Request):
    v=await request.json(); batch_id=int(v.get('batch_id',0)); quantity=int(v.get('quantity',0))
    if not v.get('confirmed') or quantity<=0: missing('Positive quantity and confirmation required')
    with db() as c:
        delivered=c.execute("SELECT COALESCE(SUM(il.quantity),0) n FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE i.id=? AND il.batch_id=? AND i.status IN ('delivered','gr_issued','uploaded','paid')",(invoice_id,batch_id)).fetchone()['n']
        returned=c.execute("SELECT COALESCE(SUM(quantity),0) n FROM movements WHERE invoice_id=? AND batch_id=? AND type='return'",(invoice_id,batch_id)).fetchone()['n']
        if quantity>delivered-returned: missing('Return exceeds delivered quantity')
        c.execute('UPDATE batches SET quantity=quantity+? WHERE id=?',(quantity,batch_id))
        c.execute("INSERT INTO movements(batch_id,invoice_id,quantity,type) VALUES(?,?,?,'return')",(batch_id,invoice_id,quantity))
        c.execute("UPDATE pos SET status='open',archived=0 WHERE id=(SELECT po_id FROM invoices WHERE id=?) AND status IN ('delivered','gr_issued')",(invoice_id,))
    return {'ok':True}


@app.post('/api/issues')
def add_issue(v:Issue,request:Request):
    with db() as c:
        iid=c.execute('INSERT INTO issues(po_id,invoice_id,type,description,ticket_no) VALUES(?,?,?,?,?)',tuple(v.model_dump().values())).lastrowid
        problems.sync_legacy_problems(c,iid)
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'issue:create',str(iid)))
    return {'id':iid}



@app.get('/api/reports')
def reports():
    dashboard=dashboard_data()
    pos=dashboard['pos']
    metrics={'all_po_value':sum(p['value'] or 0 for p in pos),
             'outstanding_value':sum((p['value'] or 0)*(p['remaining_qty'] or 0)/(p['ordered_qty'] or 1) for p in pos if p['is_pending']),
             'paid_value':sum(p['paid_amount'] or 0 for p in pos),
             'marketplace_value':sum(p['value'] or 0 for p in pos if p['kind']=='marketplace'),
             'tender_value':sum(p['value'] or 0 for p in pos if p['kind']!='marketplace'),
             'uploaded_unpaid_value':0}
    with db() as c:
        uploaded=rows(c,"SELECT po_id,SUM(CASE WHEN payment_status!='paid' AND status!='paid' THEN value ELSE 0 END) unpaid FROM invoices WHERE uploaded_at IS NOT NULL OR status IN ('uploaded','paid') GROUP BY po_id")
        uploaded_by_po={row['po_id']:row['unpaid'] or 0 for row in uploaded}
        metrics['uploaded_unpaid_value']=sum(uploaded_by_po.values())+sum(
            p['payable_amount'] for p in pos if p['id'] not in uploaded_by_po and p['invoice_status']=='invoiced_up')
        return {'metrics':metrics,
                'by_region':rows(c,'SELECT region,COUNT(*) po_count,SUM(value) value FROM pos GROUP BY region'),
                'by_item':rows(c,'SELECT item_code,SUM(quantity) quantity FROM po_lines GROUP BY item_code'),
                'invoice_status':rows(c,'SELECT status,COUNT(*) count,SUM(value) value FROM invoices GROUP BY status'),
                'tasks':[],
                'dispatched_by_month':rows(c,"SELECT substr(COALESCE(dispatched_at,''),1,7) month,il.batch_id,b.item_code,b.batch_no,SUM(il.quantity) quantity FROM invoices i JOIN invoice_lines il ON il.invoice_id=i.id JOIN batches b ON b.id=il.batch_id WHERE i.dispatched_at IS NOT NULL GROUP BY month,il.batch_id,b.item_code ORDER BY month DESC")}


@app.get('/api/export/pos.csv')
def export_pos():
    data=dashboard_data()['pos']; output=io.StringIO()
    if data:
        writer=csv.DictWriter(output,data[0].keys()); writer.writeheader(); writer.writerows(data)
    return StreamingResponse(iter([output.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=pos.csv'})

import imports  # register workbook import routes

import auth  # register account routes and access control
import system_settings

import pdf_extract  # register review-only PDF extraction

import updates  # register operational workflows
import problems  # register independent exception workflows

import shipment_workflow
import intake

import enhancements

import upload_workspace
import report_images
import assignment_studio
import po_amendments
import po_workflow
import followup
import operations
import studio
import pricing
import reconciliation
import summaries
import release_ops
import team_log

with db() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS workbook_labels(
        line INTEGER REFERENCES po_lines(id) ON DELETE CASCADE, invoice INTEGER, stage TEXT, label TEXT, detail TEXT,
        PRIMARY KEY(line,invoice))""")
    c.execute("CREATE TABLE IF NOT EXISTS ledger_markers(invoice INTEGER PRIMARY KEY REFERENCES invoices(id),mp TEXT DEFAULT '',mrr TEXT DEFAULT '',reason TEXT DEFAULT '')")

class LedgerChange(BaseModel):
    stage:str=''
    ticket:str=Field(default='',max_length=80)
    follow:str=''
    expected:int=0
    amounts:dict[str,int]={}
    reason:str=Field(default='',max_length=500)
    batch:int=0
    qty:int=0
    line_id:int=0
    actor:str=''
    invoice_id:int=0
    previous:str
    operation:str
    number:str=Field(default='',max_length=80)
    delivery:str=''
    confirmed:bool=False
    booking:Invoice|None=None

@app.patch('/api/invoices/ledger/{po_id}')
def edit_ledger(po_id:int,v:LedgerChange,request:Request):
    from followup import require_action
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        require_action(c,request,'edit' if v.operation=='asn' else 'approve')
        po=c.execute('SELECT * FROM pos WHERE id=?',(po_id,)).fetchone()
        if not po or po['archived']:missing('Order unavailable')
        if v.operation=='cancel_line' and not request.state.user['is_admin']:raise HTTPException(403,'Admin only')
        iid=v.invoice_id
        row=c.execute('SELECT * FROM invoices WHERE id=? AND po_id=?',(iid,po_id)).fetchone() if iid else po
        if not row or v.previous!='|'.join(row[k] or '' for k in ('status','asn_number','asn_date')):
            raise HTTPException(409,'Shipment changed. Refresh the order.')
        if not iid and c.execute("SELECT 1 FROM invoices WHERE po_id=? AND status IN ('booked','dispatched')",(po_id,)).fetchone():
            missing('Select the existing booking first')
        config=system_settings.settings(c)
        choice=v.stage or v.operation
        option=next((o for o in config['stages'] if o['key']==choice),None)
        clearing=choice==v.operation=='clear_label'
        if clearing:option=dict(active=True,scope='',reason=False,ticket=False,follow=False,en='Cleared custom status')
        if not option or not clearing and (choice if choice in system_settings.BASE else option['action'])!=v.operation:
            missing('Unknown status')
        if v.operation!='asn':
            if not option['active'] or not po['number'].startswith(option['scope']):missing('Status unavailable')
            if option['reason'] and not v.reason.strip():missing('Enter a reason')
            if option['ticket'] and not v.ticket.strip():missing('Enter a ticket')
            if option['follow']:
                try:date.fromisoformat(v.follow)
                except ValueError:missing('Enter the follow-up date')
        extra=' · '.join(x for x in (v.reason.strip(),v.ticket.strip(),v.follow) if x)
        if clearing:
            if not v.confirmed or not c.execute('DELETE FROM workbook_labels WHERE invoice=? AND line=? AND line IN (SELECT id FROM po_lines WHERE po_id=?)',(iid,v.line_id,po_id)).rowcount:missing('Status changed. Refresh the order.')
            note=''
        elif v.operation=='note':
            if not v.confirmed or not c.execute('SELECT 1 FROM po_lines WHERE id=? AND po_id=?',(v.line_id,po_id)).fetchone():missing('Select a PO line')
            if iid and not c.execute('SELECT 1 FROM invoice_lines WHERE invoice_id=? AND po_line_id=?',(iid,v.line_id)).fetchone():missing('Check invoice line')
            c.execute('INSERT OR REPLACE INTO workbook_labels VALUES(?,?,?,?,?)',(v.line_id,iid,choice,option['en'],extra))
            note=option['en']
        elif v.operation in ('cancelled','returned','cancel_line','gr_issued','mrr_returned','mrr_received','mrr_pending','mp_delivered') or (iid and v.operation=='delivered'):
            from ledger_actions import act
            v.actor=request.state.user['username']
            iid,note=act(c,v,po,row)
        elif v.operation=='asn':
            if iid and row['status'] not in ('booked','dispatched'):missing('Shipment already closed')
            number=v.number.strip()
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]*',number):missing('Enter a valid ASN ID')
            try: day=date.fromisoformat(v.delivery).isoformat()
            except ValueError:missing('Choose an ASN date')
            if c.execute("SELECT 1 FROM invoices WHERE upper(asn_number)=upper(?) AND id<>? AND status!='cancelled' UNION ALL SELECT 1 FROM pos WHERE upper(asn_number)=upper(?) AND id<>?",(number,iid,number,po_id)).fetchone():missing('ASN already linked to another shipment')
            if iid:
                if c.execute("SELECT 1 FROM invoice_lines l JOIN batches b ON b.id=l.batch_id WHERE l.invoice_id=? AND b.expiry_date<?",(iid,day)).fetchone():missing('Batch expires before delivery')
                c.execute('UPDATE invoices SET asn_number=?,asn_date=? WHERE id=?',(number,day,iid))
            if not iid or po['asn_number']==row['asn_number'] or not po['asn_number']:
                c.execute('UPDATE pos SET asn_number=?,asn_date=? WHERE id=?',(number,day,po_id))
            note=f"ASN {row['asn_number']} {row['asn_date']} → {number} {day}"
        else:
            if not v.confirmed or v.operation not in ('booked','delivered','uploaded','dispatched'):missing('Confirm the status change')
            if not iid:
                if not v.booking or v.booking.po_id!=po_id or v.operation not in ('booked','delivered','dispatched'):missing('Choose the invoice and stock batch')
                if c.execute('SELECT 1 FROM invoices WHERE upper(coalesce(nullif(reference_number,\'\'),number))=upper(?)',(v.booking.number.strip(),)).fetchone():missing('Invoice already booked. Open the original invoice.')
                for line in v.booking.lines:
                    if not c.execute('SELECT 1 FROM batches WHERE id=? AND expiry_date>=?',(line.batch_id,business_today().isoformat())).fetchone():missing('Choose a valid batch')
                manual=po['asn_number'] and not c.execute("SELECT 1 FROM invoices WHERE asn_number=?",(po['asn_number'],)).fetchone()
                booking=Invoice(po_id=po_id,number=v.booking.number,lines=v.booking.lines,asn_number=po['asn_number'] if manual else '',asn_date=(po['asn_date'] or '') if manual else '')
                iid=reserve_invoice(booking,c)['id']
            if v.operation=='uploaded' and row['status']!='gr_issued':missing('Verify the goods receipt in Upload Center before marking this invoice uploaded.')
            if v.operation!='booked':transition_invoice(c,iid,Status(status=v.operation,confirmed=True))
            note=f"Invoice {iid} → {v.operation}"
        if v.operation not in ('note','clear_label'):
            if v.invoice_id:c.execute('DELETE FROM workbook_labels WHERE invoice=?',(v.invoice_id,))
            if v.line_id:c.execute('DELETE FROM workbook_labels WHERE line=? AND invoice=0',(v.line_id,))
            if choice.startswith('custom_'):
                for item in rows(c,'SELECT DISTINCT po_line_id FROM invoice_lines WHERE invoice_id=?',(iid,)):
                    c.execute('INSERT OR REPLACE INTO workbook_labels VALUES(?,?,?,?,?)',(item['po_line_id'],iid,choice,option['en'],extra))
        note=' · '.join(filter(None,(option['en'],note,extra)))
        c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)',(request.state.user['id'],'Ledger update',po['number']+' '+note))
        c.execute('INSERT INTO po_status_events(po_id,status,reason,user_id) VALUES(?,?,?,?)',(po_id,v.operation,note,request.state.user['id']))
    return {'saved':True}
