"""Shipment reservations and accountant-to-warehouse handoff."""
from datetime import date

from fastapi import HTTPException, Request
from pydantic import BaseModel

from app import Invoice, InvoiceLine, app, db, reserve_invoice, rows


def needs_asn(task):
    address=((task['address'] or '')+' '+(task['address_ar'] or '')).lower()
    return bool(task['po_asn'] or task['asn_number'] or not task['number'].startswith('300') or 'nupco' in address or 'نوبكو' in address)


def log(c, user, po_id, action, reason=''):
    c.execute('INSERT INTO po_status_events(po_id,status,reason,user_id) VALUES(?,?,?,?)',(po_id,action,reason,user['id']))


class Booking(BaseModel):
    lines:list[InvoiceLine]
    asn_number:str=''
    asn_date:date|None=None
    asn_link:str=''
    shipment_date:date|None=None
    remarks:str=''


class ReturnedShipment(BaseModel):
    quantities: dict[int,int]
    expected: dict[int,int]
    complete: bool
    replacement_invoice: str = ''
    rejection_document: int | None = None


@app.get('/api/pos/{po_id}/dispatch-lines')
def dispatch_lines(po_id:int):
    with db() as c:
        return rows(c, """SELECT il.id,il.quantity,l.item_code,b.batch_no,i.number,i.id invoice_id
            FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id
            JOIN po_lines l ON l.id=il.po_line_id JOIN batches b ON b.id=il.batch_id
            WHERE i.po_id=? AND i.status='dispatched' ORDER BY i.id,il.id""",(po_id,))


@app.post('/api/pos/{po_id}/dispatch-return/{invoice_id}')
def dispatch_return(po_id:int, invoice_id:int, value:ReturnedShipment, request:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        lines=rows(c,"""SELECT il.id,il.po_line_id,il.batch_id,il.quantity,i.number FROM invoice_lines il
            JOIN invoices i ON i.id=il.invoice_id WHERE i.status='dispatched' AND i.id=? AND i.po_id=?""",(invoice_id,po_id))
        current={r['id']:r['quantity'] for r in lines}
        if not current or current!=value.expected:raise HTTPException(409,'Shipment changed. Reopen the return.')
        qty=current if value.complete else value.quantities
        if not qty or not any(qty.values()) or any(k not in current or n<0 or n>current[k] for k,n in qty.items()):
            raise HTTPException(400,'Enter returned quantities within the dispatched amounts')
        if value.rejection_document and not c.execute('SELECT 1 FROM po_documents WHERE po_id=? AND id=?',(po_id,value.rejection_document)).fetchone():
            raise HTTPException(400,'Select a document on this PO')
        for r in lines:
            n=qty.get(r['id'],0)
            if not n:continue
            if n==r['quantity']:c.execute('DELETE FROM invoice_lines WHERE id=?',(r['id'],))
            else:c.execute('UPDATE invoice_lines SET quantity=quantity-? WHERE id=?',(n,r['id']))
        if sum(qty.values())==sum(current.values()):c.execute("UPDATE invoices SET status='returned' WHERE id=?",(invoice_id,))
        c.execute("UPDATE pos SET status='open',archived=0 WHERE id=?",(po_id,))
        import json
        reason=json.dumps(dict(invoice=lines[0]['number'],original_lines=lines,returned=qty,new_invoice=value.replacement_invoice.strip(),document=value.rejection_document))
        c.execute('INSERT INTO po_status_events(po_id,status,reason,user_id) VALUES(?,?,?,?)',(po_id,'shipment_returned',reason,request.state.user['id']))
    return {'ok':True}


class RegionalOrder(Booking):
    po_id:int

class RegionalBooking(BaseModel):
    region:str
    orders:list[RegionalOrder]

@app.post('/api/pos/regional-booking')
def regional_booking(value:RegionalBooking,request:Request):
    from updates import regional_references
    from app import dashboard_data
    user=request.state.user
    ids=[order.po_id for order in value.orders]
    if not ids or len(set(ids))!=len(ids):raise HTTPException(422,'Select distinct pending orders')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        eligible={p['id'] for p in dashboard_data()['pos'] if p['region']==value.region and p['is_pending']}
        if not set(ids)<=eligible:raise HTTPException(409,'Refresh the region to see current pending orders')
        refs=regional_references(c,ids,request)
        for order in value.orders:
            po,number=refs[order.po_id]
            asn=needs_asn(po)
            if asn and not (order.asn_number.strip() and order.asn_date):
                raise HTTPException(422,'Enter the ASN number and date')
            if not asn and not order.shipment_date:raise HTTPException(422,'Enter the shipment date')
            if asn and c.execute("SELECT 1 FROM invoices WHERE upper(asn_number)=upper(?) AND status!='cancelled'",(order.asn_number.strip(),)).fetchone():
                raise HTTPException(409,'ASN already booked')
            day=(order.asn_date if asn else order.shipment_date).isoformat()
            reserve_invoice(Invoice(number=number,po_id=order.po_id,lines=order.lines,
                asn_number=order.asn_number.strip() if asn else '',asn_date=day if asn else '',
                asn_link=order.asn_link if asn else '',asn_remarks=order.remarks),c)
            c.execute("UPDATE pos SET status='booked' WHERE id=?",(order.po_id,))
            log(c,user,order.po_id,'booked',day+' '+order.remarks)
    return {'booked':ids}
