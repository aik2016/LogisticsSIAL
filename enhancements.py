"""Reviewed stock corrections, reservation edits, and scoped activity notifications."""
import json
from fastapi import Request, HTTPException
from pydantic import BaseModel, Field
from app import app, db, outstanding_by_line

with db() as c:
    c.executescript('''
    CREATE TABLE IF NOT EXISTS activity_notifications (
      id INTEGER PRIMARY KEY, actor_id INTEGER, title TEXT NOT NULL, detail TEXT DEFAULT '',
      po_id INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS notification_reads (
      user_id INTEGER, notification_id INTEGER, PRIMARY KEY(user_id,notification_id));
    CREATE TABLE IF NOT EXISTS stock_counts (
      item_code TEXT PRIMARY KEY REFERENCES items(code), boxes INTEGER, pallets INTEGER);
    ''')
    if 'tender_number' not in [r['name'] for r in c.execute('PRAGMA table_info(pos)')]:
        c.execute("ALTER TABLE pos ADD COLUMN tender_number TEXT DEFAULT ''")


def permitted(user, *permissions):
    if not user['is_admin'] and not set(permissions).intersection(user['permissions'].split(',')):
        raise HTTPException(403, 'You do not have permission for this action')


def record(c, user, title, detail, po_id=None):
    c.execute('INSERT INTO activity_notifications(actor_id,title,detail,po_id) VALUES(?,?,?,?)',
              (user['id'], title, detail, po_id))
    c.execute('INSERT INTO audit(user_id,action,target) VALUES(?,?,?)', (user['id'], title, detail))


def notification_filter(user,prefs):
    if prefs['recipients'] is not None and user['username'] not in prefs['recipients']:return '0',[]
    events=prefs['events']
    if not events:return '0',[]
    base,args=visible(user)
    group="""CASE
      WHEN n.title LIKE '%problem%' OR n.title LIKE '%issue%' THEN 'problems'
      WHEN n.title LIKE '%assignment%' OR n.title LIKE 'Task%' THEN 'tasks'
      WHEN n.title LIKE 'PO %' OR n.title LIKE 'Tender%' THEN 'orders'
      WHEN n.title LIKE 'Booking%' OR n.title LIKE 'Invoice%' THEN 'bookings'
      WHEN n.title LIKE 'Document%' THEN 'documents'
      WHEN n.title LIKE 'Inventory%' OR n.title LIKE 'Packing%' THEN 'inventory'
      WHEN n.title LIKE 'User%' THEN 'accounts' ELSE 'other' END"""
    return f"({base}) AND ({group}) IN ({','.join('?' for _ in events)})",[*args,*events]

def visible(user):
    # Administrators see all activity. Staff see their actions and assigned POs.
    if user['is_admin']: return '1=1', []
    return "(n.actor_id=? OR n.po_id IN (SELECT po_id FROM tasks WHERE assigned_to=?))", [user['id'], user['username']]


@app.get('/api/notifications')
def notifications(request: Request):
    clause, args = notification_filter(request.state.user,request.state.preferences)
    with db() as c:
        return [dict(r) for r in c.execute(f'''SELECT n.*,COALESCE(u.username,'System') actor,
          p.number po_number, r.notification_id IS NOT NULL AS is_read
          FROM activity_notifications n LEFT JOIN users u ON u.id=n.actor_id
          LEFT JOIN pos p ON p.id=n.po_id
          LEFT JOIN notification_reads r ON r.notification_id=n.id AND r.user_id=?
          WHERE {clause} ORDER BY n.id DESC LIMIT 200''', [request.state.user['id'], *args])]


@app.post('/api/notifications/read')
def read_notifications(request: Request):
    clause, args = notification_filter(request.state.user,request.state.preferences)
    with db() as c:
        c.execute(f'''INSERT OR IGNORE INTO notification_reads(user_id,notification_id)
          SELECT ?,n.id FROM activity_notifications n WHERE {clause}''', [request.state.user['id'], *args])
    return {'ok': True}


class StockCorrection(BaseModel):
    quantity: int = Field(ge=0, strict=True)
    previous: int = Field(ge=0, strict=True)
    reason: str = Field(min_length=1, max_length=500)


@app.patch('/api/inventory/batches/{batch_id}')
def correct_batch(batch_id: int, value: StockCorrection, request: Request):
    permitted(request.state.user, 'inventory_edit')
    if not value.reason.strip(): raise HTTPException(422, 'Enter an adjustment reason')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        batch = c.execute('SELECT * FROM batches WHERE id=?', (batch_id,)).fetchone()
        if not batch: raise HTTPException(404, 'Batch not found')
        if batch['quantity'] != value.previous: raise HTTPException(409, 'Stock changed. Refresh before editing.')
        reserved = c.execute("SELECT COALESCE(SUM(l.quantity),0) FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id WHERE l.batch_id=? AND i.status IN ('booked','dispatched')", (batch_id,)).fetchone()[0]
        if value.quantity < reserved: raise HTTPException(409, 'Physical stock cannot be lower than booked quantities. Adjust the booking first.')
        c.execute('UPDATE batches SET quantity=? WHERE id=?', (value.quantity, batch_id))
        c.execute("INSERT INTO movements(batch_id,quantity,type) VALUES(?,?,'adjustment')", (batch_id, value.quantity-value.previous))
        record(c, request.state.user, 'Inventory adjusted', f"{batch['item_code']} · {batch['batch_no']}: {value.previous} → {value.quantity} pcs. {value.reason}")
    return {'ok': True}


@app.get('/api/inventory/reservations')
def reservations(request: Request, item: str):
    permitted(request.state.user, 'pos_view', 'pos_edit', 'invoice_edit')
    with db() as c:
        return [dict(r) for r in c.execute('''SELECT l.id,l.quantity,i.number invoice_number,i.status,
          p.number po_number,p.id po_id,b.batch_no,b.item_code FROM invoice_lines l
          JOIN invoices i ON i.id=l.invoice_id JOIN pos p ON p.id=i.po_id
          JOIN batches b ON b.id=l.batch_id WHERE b.item_code=? AND i.status IN ('booked','dispatched')
          ORDER BY p.number''', (item,))]


@app.patch('/api/inventory/reservations/{line_id}')
def edit_reservation(line_id: int, value: StockCorrection, request: Request):
    permitted(request.state.user, 'pos_edit', 'invoice_edit')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('''SELECT l.*,i.status,i.po_id,b.quantity stock,b.item_code,p.number po_number
          FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id JOIN batches b ON b.id=l.batch_id
          JOIN pos p ON p.id=i.po_id WHERE l.id=?''', (line_id,)).fetchone()
        if not row: raise HTTPException(404, 'Reservation not found')
        if c.execute("SELECT 1 FROM tasks WHERE shipment_invoice_id=? AND task_type='warehouse_dispatch' AND status IN ('open','in_progress')", (row['invoice_id'],)).fetchone(): raise HTTPException(409, 'This shipment is assigned to the warehouse. Return it for correction before editing.')
        if row['status'] != 'booked': raise HTTPException(409, 'Dispatched quantities must use the return workflow.')
        if row['quantity'] != value.previous: raise HTTPException(409, 'Booking changed. Refresh before editing.')
        others = c.execute("SELECT COALESCE(SUM(l.quantity),0) FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id WHERE l.id<>? AND l.batch_id=? AND i.status IN ('booked','dispatched')", (line_id,row['batch_id'])).fetchone()[0]
        if others + value.quantity > row['stock']: raise HTTPException(409, 'Insufficient free batch stock')
        lines = [dict(r) for r in c.execute("SELECT l.*,COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE il.po_line_id=l.id AND i.status IN ('delivered','gr_issued','uploaded','paid')),0) delivered_qty FROM po_lines l WHERE l.po_id=?", (row['po_id'],))]
        remaining = outstanding_by_line(c, lines)[row['po_line_id']]
        line_reserved = c.execute("SELECT COALESCE(SUM(l.quantity),0) FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id WHERE l.id<>? AND l.po_line_id=? AND i.status IN ('booked','dispatched')", (line_id,row['po_line_id'])).fetchone()[0]
        if line_reserved + value.quantity > remaining: raise HTTPException(409, 'Quantity exceeds the remaining PO quantity')
        if value.quantity:
            c.execute('UPDATE invoice_lines SET quantity=? WHERE id=?', (value.quantity,line_id))
        else:
            c.execute('DELETE FROM invoice_lines WHERE id=?', (line_id,))
            if not c.execute('SELECT 1 FROM invoice_lines WHERE invoice_id=?', (row['invoice_id'],)).fetchone():
                c.execute("UPDATE invoices SET status='cancelled' WHERE id=?", (row['invoice_id'],))
                c.execute("UPDATE tasks SET status='open',shipment_invoice_id=NULL WHERE shipment_invoice_id=? AND task_type='asn_booking'", (row['invoice_id'],))
        if not c.execute("SELECT 1 FROM invoices WHERE po_id=? AND status IN ('booked','dispatched')", (row['po_id'],)).fetchone():
            c.execute("UPDATE pos SET status='open' WHERE id=? AND status='booked'", (row['po_id'],))
        record(c,request.state.user,'Booking adjusted',f"{row['po_number']} · {row['item_code']}: {value.previous} → {value.quantity} pcs. {value.reason}",row['po_id'])
    return {'ok': True}


class PackingCount(BaseModel):
    boxes: int = Field(ge=0, strict=True)
    pallets: int = Field(ge=0, strict=True)


@app.get('/api/inventory/counts')
def counts(request: Request):
    permitted(request.state.user,'inventory_view','inventory_edit','invoice_edit')
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM stock_counts')]


@app.put('/api/inventory/counts/{item}')
def save_counts(item: str, value: PackingCount, request: Request):
    permitted(request.state.user,'inventory_edit')
    with db() as c:
        if not c.execute('SELECT 1 FROM items WHERE code=?',(item,)).fetchone(): raise HTTPException(404,'Item not found')
        c.execute('INSERT INTO stock_counts VALUES(?,?,?) ON CONFLICT(item_code) DO UPDATE SET boxes=excluded.boxes,pallets=excluded.pallets',(item,value.boxes,value.pallets))
        record(c,request.state.user,'Packing count updated',f'{item}: {value.boxes} boxes · {value.pallets} pallets')
    return {'ok':True}


class TenderReference(BaseModel):
    tender_number: str = Field(max_length=100)


@app.patch('/api/pos/{po_id}/tender')
def tender(po_id:int,value:TenderReference,request:Request):
    with db() as c:
        if not c.execute('SELECT 1 FROM pos WHERE id=?',(po_id,)).fetchone(): raise HTTPException(404,'PO not found')
        c.execute('UPDATE pos SET tender_number=? WHERE id=?',(value.tender_number.strip(),po_id))
        record(c,request.state.user,'Tender reference updated',value.tender_number,po_id)
    return {'ok':True}

@app.get('/api/reports/received.xlsx')
def received_report(request:Request, month:str='', start:str='', end:str='', tender:str='',ar:bool=False):
    from datetime import date
    from app import dashboard_data
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.chart import BarChart, PieChart, Reference
    from fastapi.responses import Response
    import io
    permitted(request.state.user,'reports_view')
    for value in (start,end):
        if value:
            try:date.fromisoformat(value)
            except ValueError:raise HTTPException(422,'Invalid date')
    if month:
        try:date.fromisoformat(month+'-01')
        except ValueError:raise HTTPException(422,'Invalid month')
    if start and end and start>end:raise HTTPException(422,'From date must be before To date')
    snapshot=dashboard_data()
    pos=[p for p in snapshot['pos'] if (not month or (p['po_created_at'] or '').startswith(month))
         and (not start or (p['po_created_at'] or '')[:10]>=start)
         and (not end or bool(p['po_created_at']) and p['po_created_at'][:10]<=end)
         and (not tender or p['tender_number']==tender)]
    ids={p['id'] for p in pos}
    lines=[l for l in snapshot['lines'] if l['po_id'] in ids]
    book=Workbook();summary=book.active;summary.title='Overview'
    summary.append(['Sial Logistics · Received orders'])
    summary.append(['Period',month or f'{start or "Beginning"} – {end or "Present"}'])
    summary.append(['Tender',tender or 'All'])
    summary.append(['Source','PO creation date; undated POs excluded when filtering by date'])
    summary.append(['Category','PO count','Value (SAR)','Ordered pieces'])
    for name,items in [('All',pos),('Marketplace',[p for p in pos if p['kind']=='marketplace']),('Tender',[p for p in pos if p['kind']!='marketplace'])]:
        group={p['id'] for p in items}
        summary.append([name,len(items),sum(p['value'] or 0 for p in items),sum(l['quantity'] for l in lines if l['po_id'] in group)])
    orders=book.create_sheet('Purchase orders');orders.append(['PO','Customer PO','Type','Tender','Region','Created','Status','Value SAR'])
    for p in pos:orders.append([p['number'],p['customer_po'],p['kind'],p['tender_number'],p['region'],p['po_created_at'],p['status'],p['value']])
    detail=book.create_sheet('Item quantities');detail.append(['PO','Region','Item','Ordered','Remaining','Booked','Pending unbooked','Due date'])
    by_id={p['id']:p for p in pos}
    regions={}
    for l in lines:
        p=by_id[l['po_id']];pending=0 if p['archived'] else max(0,(l['outstanding_qty'] or 0)-l['reserved_qty'])
        detail.append([p['number'],p['region'],l['item_code'],l['quantity'],l['outstanding_qty'],l['reserved_qty'],pending,l['due_date']])
        regions[p['region'] or 'Unassigned']=regions.get(p['region'] or 'Unassigned',0)+pending
    regional=book.create_sheet('Pending by region');regional.append(['Region','Pending pieces'])
    for r,n in sorted(regions.items(),key=lambda x:-x[1]):regional.append([r,n])
    pie=PieChart();pie.title='PO mix';pie.add_data(Reference(summary,min_col=2,min_row=7,max_row=8));pie.set_categories(Reference(summary,min_col=1,min_row=7,max_row=8));summary.add_chart(pie,'F2')
    if regions:
        bars=BarChart();bars.type='bar';bars.title='Pending pieces by region';bars.add_data(Reference(regional,min_col=2,min_row=1,max_row=regional.max_row),titles_from_data=True);bars.set_categories(Reference(regional,min_col=1,min_row=2,max_row=regional.max_row));regional.add_chart(bars,'D2')
    for sheet in book:
        sheet.freeze_panes='A2';sheet.sheet_view.showGridLines=False
        sheet.auto_filter.ref=sheet.dimensions if sheet!=summary else 'A5:D8'
        for row in sheet:
            for cell in row:
                if isinstance(cell.value,str) and cell.value.startswith(('=','+','-','@')):cell.data_type='s'
                cell.font=Font(name='Calibri',size=11,color='172B4D')
                cell.alignment=Alignment(vertical='center')
                if cell.row%2==0:cell.fill=PatternFill('solid',fgColor='F0F4FC')
            sheet.row_dimensions[row[0].row].height=24
        header=5 if sheet==summary else 1
        for cell in sheet[header]:
            cell.fill=PatternFill('solid',fgColor='245CC0');cell.font=Font(name='Calibri',bold=True,color='FFFFFF')
        for column in sheet.columns:sheet.column_dimensions[column[0].column_letter].width=min(52,max(16,max(len(str(c.value or '')) for c in column)+2))
        sheet.sheet_properties.pageSetUpPr.fitToPage=True
        sheet.page_setup.orientation='landscape';sheet.page_setup.paperSize=sheet.PAPERSIZE_A4;sheet.page_setup.fitToWidth=1;sheet.page_setup.fitToHeight=0
    from release_ops import style_export
    style_export(book,ar,summary)
    output=io.BytesIO();book.save(output)
    return Response(output.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=Sial-received-orders.xlsx'})
