"""One read model for PO progress, documents and shipment quantities."""
import json
from fastapi import HTTPException, Request
from pydantic import BaseModel, StrictInt
from app import app, db, rows, outstanding_by_line

STAGE_NAMES={'PO':'PO','ASN':'ASN','Dispatched':'Dispatched','Delivery':'Delivered',
             'Partial RCV':'Partial RCV','GR':'GR issued','RCV':'RCV'}
DEFAULT_STAGES={'tender':['PO','ASN','Dispatched','Delivery','GR'],
                'marketplace':['PO','ASN','Dispatched','Partial RCV','RCV']}
with db() as c:
    c.execute('''CREATE TABLE IF NOT EXISTS po_workflow_stages
      (kind TEXT PRIMARY KEY, stages_json TEXT NOT NULL, updated_by INTEGER, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS po_workflow_checks
      (po_id INTEGER NOT NULL REFERENCES pos(id), stage_key TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0,
       updated_by INTEGER, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(po_id,stage_key))''')


def stage_config(c,kind):
    row=c.execute('SELECT stages_json FROM po_workflow_stages WHERE kind=?',(kind,)).fetchone()
    values=json.loads(row['stages_json']) if row else DEFAULT_STAGES.get(kind,DEFAULT_STAGES['tender'])
    return [{'key':value,'label':STAGE_NAMES[value]} if isinstance(value,str) else value for value in values]


def open_lines(c,po_id):
    lines=rows(c,"""SELECT l.*,
        coalesce(sum(CASE WHEN i.status IN ('booked','dispatched') THEN il.quantity END),0) reserved,
        coalesce(sum(CASE WHEN i.status IN ('delivered','gr_issued','uploaded','paid') THEN il.quantity END),0) delivered_qty
        FROM po_lines l LEFT JOIN invoice_lines il ON il.po_line_id=l.id
        LEFT JOIN invoices i ON i.id=il.invoice_id WHERE l.po_id=? GROUP BY l.id ORDER BY l.due_date,l.id""",(po_id,))
    returns={}
    remaining=outstanding_by_line(c,lines,returns)
    for line in lines:
        received=max(0,line['delivered_qty']-returns.get(line['id'],0))
        line.update(received=received,remaining=remaining[line['id']],
                    ceiling=max(0,line['quantity']-(line['cancelled_qty'] or 0)-received))
    return lines


class OpenQuantity(BaseModel):
    previous: StrictInt
    quantity: StrictInt
    reason: str
    sku: str


@app.post('/api/pos/{po_id}/lines/{line_id}/open-quantity')
def correct_open(po_id:int,line_id:int,value:OpenQuantity,request:Request):
    user=request.state.user
    if not user['is_admin']:raise HTTPException(403,'Admin only')
    reason=value.reason.strip()
    if not 1<=len(reason)<=500:raise HTTPException(422,'Enter a reason (1–500 characters)')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        po=c.execute('SELECT * FROM pos WHERE id=?',(po_id,)).fetchone()
        line=next((x for x in open_lines(c,po_id) if x['id']==line_id),None)
        if not line:raise HTTPException(404,'Unknown PO line')
        if po['archived'] or po['status'] in ('paid','cancelled'):raise HTTPException(409,'Closed PO')
        if line['remaining']!=value.previous or line['item_code']!=value.sku:
            raise HTTPException(409,'Balance changed. Refresh before editing.')
        if not line['reserved']<=value.quantity<=line['ceiling']:
            raise HTTPException(409,'Check reservations and remaining undelivered quantity')
        if value.quantity==value.previous:raise HTTPException(422,'Quantity unchanged')
        baseline=value.quantity+line['received']+(line['cancelled_qty'] or 0)
        c.execute('UPDATE open_qty_history SET active=0 WHERE line_id=?',(line_id,))
        c.execute("""INSERT INTO open_qty_history(po_id,line_id,sku,previous,target,baseline,reason,actor)
            VALUES(?,?,?,?,?,?,?,?)""",(po_id,line_id,value.sku,value.previous,value.quantity,baseline,reason,user['username']))
        return {'remaining':value.quantity}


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
    for a in rows(c,"""SELECT a.id,a.filename,a.created FROM appointment a
        JOIN invoices i ON a.invoice=i.id JOIN asn_file f ON a.digest=f.digest
        WHERE i.po_id=? ORDER BY a.id DESC""",(po_id,)):
        docs.append(dict(id=None,appointment=a['id'],document_type='ASN',filename=a['filename'],uploaded_at=a['created']))
    totals=c.execute('''SELECT COALESCE(SUM(l.quantity-COALESCE(l.cancelled_qty,0)),0) ordered,
      COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id
        WHERE i.po_id=? AND i.status IN ('delivered','gr_issued','uploaded','paid')),0) delivered,
      COALESCE((SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id
        WHERE i.po_id=? AND i.status IN ('booked','dispatched')),0) booked
      FROM po_lines l WHERE l.po_id=?''',(po_id,po_id,po_id)).fetchone()
    ordered=int(totals['ordered']);delivered=int(totals['delivered']);booked=int(totals['booked'])
    lines=open_lines(c,po_id)
    remaining=sum(l['remaining'] for l in lines)
    delivered=sum(l['received'] for l in lines)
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
    if delivered and remaining:
        progress['Delivery']=(False,f'Partially delivered · {delivered:,} / {ordered:,}')
        if 'GR' in types:progress['GR']=(False,'GR attached · balance outstanding')
    manual={r['stage_key']:bool(r['done']) for r in c.execute('SELECT stage_key,done FROM po_workflow_checks WHERE po_id=?',(po_id,))}
    steps=[{'key':stage['key'],'name':stage['label'],'done':progress.get(stage['key'],(manual.get(stage['key'],False),''))[0],
            'detail':progress.get(stage['key'],(False,'Completed manually' if manual.get(stage['key']) else 'Awaiting update'))[1],
            'manual':stage['key'] not in progress} for stage in stage_config(c,po['kind'])]
    if delivered and remaining:label='Partially delivered'
    elif 'GR' in types and delivered and ordered and delivered>=ordered:label='Delivered · GR attached'
    elif 'GR' in types:label='GR attached'
    elif delivered_evidence:label='Partially delivered' if delivered and ordered and delivered<ordered else 'Delivered'
    elif po['kind']=='marketplace' and has_note:label='Partial RCV documented'
    elif has_note:label='Delivery note · confirm receipt'
    elif booked:label='Booked'
    else:label=po['status'].replace('_',' ').title()
    return {'po_id':po_id,'po_number':po['number'],'region':po['region'],'kind':po['kind'],'status':label,
      'ordered':ordered,'delivered':delivered,'booked':booked,'remaining':remaining,'balances':lines,
      'steps':steps,'documents':docs,'has_gr':'GR' in types,'has_rcv':has_rcv,
      'has_delivery_note':has_note,'partial_receipt_evidence':po['kind']=='marketplace' and has_note,
      'next_document':('GR' if delivered_evidence and 'GR' not in types else None) if po['kind']!='marketplace' else None}


class StageUpdate(BaseModel):
    stages:list[dict[str,str]]


class StageCheck(BaseModel):
    done:bool


@app.get('/api/workflow-stages/{kind}')
def get_workflow_stages(kind:str,request:Request):
    if kind not in DEFAULT_STAGES:raise HTTPException(404,'Unknown PO type')
    with db() as c:return {'kind':kind,'stages':stage_config(c,kind),'options':STAGE_NAMES}


@app.put('/api/workflow-stages/{kind}')
def update_workflow_stages(kind:str,value:StageUpdate,request:Request):
    if not request.state.user['is_admin']:raise HTTPException(403,'Admin only')
    if kind not in DEFAULT_STAGES:raise HTTPException(404,'Unknown PO type')
    keys=[s.get('key','') for s in value.stages]
    if not keys or keys[0]!='PO' or len(keys)>12 or len(keys)!=len(set(keys)) or any(
        not s.get('label','').strip() or len(s['label'])>40 or not (key in STAGE_NAMES or key.startswith('custom-') and len(key)<60)
        for key,s in zip(keys,value.stages)):
        raise HTTPException(400,'Choose up to 12 unique, named stages beginning with PO')
    with db() as c:
        c.execute('''INSERT INTO po_workflow_stages(kind,stages_json,updated_by) VALUES(?,?,?)
          ON CONFLICT(kind) DO UPDATE SET stages_json=excluded.stages_json,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP''',
          (kind,json.dumps(value.stages),request.state.user['id']))
    return {'kind':kind,'stages':value.stages}


@app.put('/api/po-workflow/{po_id}/stages/{key}')
def set_custom_stage(po_id:int,key:str,value:StageCheck,request:Request):
    if not request.state.user['is_admin']:raise HTTPException(403,'Admin only')
    with db() as c:
        po=c.execute('SELECT kind FROM pos WHERE id=?',(po_id,)).fetchone()
        if not po:raise HTTPException(404,'PO not found')
        if key in STAGE_NAMES or key not in [s['key'] for s in stage_config(c,po['kind'])]:
            raise HTTPException(422,'Choose a custom stage on this PO')
        c.execute('''INSERT INTO po_workflow_checks(po_id,stage_key,done,updated_by) VALUES(?,?,?,?)
          ON CONFLICT(po_id,stage_key) DO UPDATE SET done=excluded.done,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP''',
          (po_id,key,int(value.done),request.state.user['id']))
    return {'key':key,'done':value.done}


@app.get('/api/po-workflow/{po_id}')
def po_workflow(po_id:int,request:Request):
    if request.state.user['role']=='warehouse' and not c_has_assignment(po_id,request.state.user['username']):
        raise HTTPException(403,'PO not assigned to you')
    with db() as c:
        result=workflow(c,po_id)
        if request.state.user['is_admin']:
            result['edits']=rows(c,'SELECT * FROM open_qty_history WHERE po_id=? ORDER BY id DESC',(po_id,))
        return result


def c_has_assignment(po_id,username):
    with db() as c:return bool(c.execute('SELECT 1 FROM tasks WHERE po_id=? AND assigned_to=?',(po_id,username)).fetchone())
