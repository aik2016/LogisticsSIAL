"""One read model for PO progress, documents and shipment quantities."""
import json
from fastapi import HTTPException, Request
from pydantic import BaseModel
from app import app, db, rows

STAGE_NAMES={'PO':'PO','ASN':'ASN','Dispatched':'Dispatched','Delivery':'Delivered',
             'Partial RCV':'Partial RCV','GR':'GR issued','RCV':'RCV'}
DEFAULT_STAGES={'tender':['PO','ASN','Dispatched','Delivery','GR'],
                'marketplace':['PO','ASN','Dispatched','Partial RCV','RCV']}
with db() as c:
    c.execute('''CREATE TABLE IF NOT EXISTS po_workflow_stages
      (kind TEXT PRIMARY KEY, stages_json TEXT NOT NULL, updated_by INTEGER, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)''')


def stage_config(c,kind):
    row=c.execute('SELECT stages_json FROM po_workflow_stages WHERE kind=?',(kind,)).fetchone()
    return json.loads(row['stages_json']) if row else DEFAULT_STAGES.get(kind,DEFAULT_STAGES['tender'])


def workflow(c, po_id):
    po=c.execute('SELECT id,number,status,region,kind FROM pos WHERE id=?',(po_id,)).fetchone()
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
    invoice_states={r['status'] for r in c.execute('SELECT status FROM invoices WHERE po_id=?',(po_id,))}
    delivered_evidence=delivered>0 or po['status'] in ('delivered','gr_issued','uploaded','paid')
    has_note='Delivery Note' in types
    has_rcv='RCV' in types or (po['kind']=='marketplace' and has_note)
    asn=bool('ASN' in types or c.execute('SELECT 1 FROM invoices WHERE po_id=? AND asn_number IS NOT NULL AND asn_number<>\'\' LIMIT 1',(po_id,)).fetchone())
    progress={
      'PO':(True,'Order recorded'),'ASN':(asn,'Shipment scheduled'),
      'Dispatched':('dispatched' in invoice_states or delivered_evidence,'Shipment sent' if 'dispatched' in invoice_states or delivered_evidence else 'Awaiting dispatch'),
      'Delivery':(delivered_evidence,f'{delivered:,} pcs confirmed' if delivered else 'Confirmation pending'),
      'Partial RCV':(has_note or has_rcv,'Stamped delivery note attached' if has_note else 'Awaiting receiving evidence'),
      'GR':('GR' in types,'GR attached' if 'GR' in types else 'Awaiting GR'),
      'RCV':('RCV' in types,'RCV attached' if 'RCV' in types else 'Awaiting RCV')}
    steps=[{'key':key,'name':STAGE_NAMES[key],'done':progress[key][0],'detail':progress[key][1]}
           for key in stage_config(c,po['kind'])]
    if 'GR' in types:label='GR attached'
    elif delivered_evidence:label='Partially delivered' if delivered and ordered and delivered<ordered else 'Delivered'
    elif po['kind']=='marketplace' and has_note:label='Partial RCV documented'
    elif has_note:label='Delivery note · confirm receipt'
    elif booked:label='Booked'
    else:label=po['status'].replace('_',' ').title()
    return {'po_id':po_id,'po_number':po['number'],'region':po['region'],'kind':po['kind'],'status':label,
      'ordered':ordered,'delivered':delivered,'booked':booked,'remaining':max(0,ordered-delivered),
      'steps':steps,'documents':docs,'has_gr':'GR' in types,'has_rcv':has_rcv,
      'has_delivery_note':has_note,'partial_receipt_evidence':po['kind']=='marketplace' and has_note,
      'next_document':('GR' if delivered_evidence and 'GR' not in types else None) if po['kind']!='marketplace' else None}


class StageUpdate(BaseModel):
    stages:list[str]


@app.get('/api/workflow-stages/{kind}')
def get_workflow_stages(kind:str,request:Request):
    if kind not in DEFAULT_STAGES:raise HTTPException(404,'Unknown PO type')
    with db() as c:return {'kind':kind,'stages':stage_config(c,kind),'options':STAGE_NAMES}


@app.put('/api/workflow-stages/{kind}')
def update_workflow_stages(kind:str,value:StageUpdate,request:Request):
    if not request.state.user['is_admin']:raise HTTPException(403,'Admin only')
    if kind not in DEFAULT_STAGES:raise HTTPException(404,'Unknown PO type')
    if not value.stages or value.stages[0]!='PO' or len(value.stages)!=len(set(value.stages)) or any(s not in STAGE_NAMES for s in value.stages):
        raise HTTPException(400,'Choose unique stages beginning with PO')
    with db() as c:
        c.execute('''INSERT INTO po_workflow_stages(kind,stages_json,updated_by) VALUES(?,?,?)
          ON CONFLICT(kind) DO UPDATE SET stages_json=excluded.stages_json,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP''',
          (kind,json.dumps(value.stages),request.state.user['id']))
    return {'kind':kind,'stages':value.stages}


@app.get('/api/po-workflow/{po_id}')
def po_workflow(po_id:int,request:Request):
    if request.state.user['role']=='warehouse' and not c_has_assignment(po_id,request.state.user['username']):
        raise HTTPException(403,'PO not assigned to you')
    with db() as c:return workflow(c,po_id)


def c_has_assignment(po_id,username):
    with db() as c:return bool(c.execute('SELECT 1 FROM tasks WHERE po_id=? AND assigned_to=?',(po_id,username)).fetchone())
