"""One read model for PO progress, documents and shipment quantities."""
from fastapi import HTTPException, Request
from app import app, db, rows

STEPS=('PO','ASN','Delivery Note','GR','RCV')


def workflow(c, po_id):
    po=c.execute('SELECT id,number,status,region FROM pos WHERE id=?',(po_id,)).fetchone()
    if not po:raise HTTPException(404,'PO not found')
    docs=rows(c,'SELECT id,filename,document_type,uploaded_at FROM po_documents WHERE po_id=? AND deleted_at IS NULL ORDER BY id DESC',(po_id,))
    types={d['document_type'] for d in docs}
    reviews=rows(c,"SELECT id,filename,kind,created_at FROM upload_reviews WHERE po_id=? AND state='completed' AND deleted_at IS NULL ORDER BY id DESC",(po_id,))
    for r in reviews:
        if r['kind'] not in types:
            docs.append({'id':None,'filename':r['filename'],'document_type':r['kind'],'uploaded_at':r['created_at']})
            types.add(r['kind'])
    totals=c.execute('''SELECT COALESCE(SUM(l.quantity-COALESCE(l.cancelled_qty,0)),0) ordered,
      COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id
        WHERE i.po_id=? AND i.status IN ('delivered','gr_issued','uploaded','paid')),0) delivered,
      COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id
        WHERE i.po_id=? AND i.status IN ('booked','dispatched')),0) booked
      FROM po_lines l WHERE l.po_id=?''',(po_id,po_id,po_id)).fetchone()
    ordered=int(totals['ordered']);delivered=int(totals['delivered']);booked=int(totals['booked'])
    delivered_evidence=delivered>0 or po['status'] in ('delivered','gr_issued','uploaded','paid')
    steps=[
      {'name':'PO','done':True,'detail':'Order recorded'},
      {'name':'ASN','done':bool('ASN' in types or c.execute('SELECT 1 FROM invoices WHERE po_id=? AND asn_number IS NOT NULL AND asn_number<>\'\' LIMIT 1',(po_id,)).fetchone()),'detail':'Shipment scheduled'},
      {'name':'Delivery','done':delivered_evidence,'detail':f'{delivered:,} pcs confirmed' if delivered else 'Confirmation pending','evidence':bool('Delivery Note' in types)},
      {'name':'GR','done':'GR' in types,'detail':'GR attached' if 'GR' in types else 'Awaiting GR'},
      {'name':'RCV','done':'RCV' in types,'detail':'RCV attached' if 'RCV' in types else 'Awaiting RCV'}]
    if 'GR' in types:label='GR attached'
    elif delivered_evidence:label='Partially delivered' if delivered and ordered and delivered<ordered else 'Delivered'
    elif 'Delivery Note' in types:label='Delivery note · confirm receipt'
    elif booked:label='Booked'
    else:label=po['status'].replace('_',' ').title()
    return {'po_id':po_id,'po_number':po['number'],'region':po['region'],'status':label,
      'ordered':ordered,'delivered':delivered,'booked':booked,'remaining':max(0,ordered-delivered),
      'steps':steps,'documents':docs,'has_gr':'GR' in types,'has_rcv':'RCV' in types,
      'has_delivery_note':'Delivery Note' in types,
      'next_document':None if 'GR' in types else ('GR' if delivered_evidence else None)}


@app.get('/api/po-workflow/{po_id}')
def po_workflow(po_id:int,request:Request):
    if request.state.user['role']=='warehouse' and not c_has_assignment(po_id,request.state.user['username']):
        raise HTTPException(403,'PO not assigned to you')
    with db() as c:return workflow(c,po_id)


def c_has_assignment(po_id,username):
    with db() as c:return bool(c.execute('SELECT 1 FROM tasks WHERE po_id=? AND assigned_to=?',(po_id,username)).fetchone())
