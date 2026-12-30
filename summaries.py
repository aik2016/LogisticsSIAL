import json,io
from datetime import date
from collections import defaultdict
from fastapi import Request,HTTPException
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
from app import db,app,rows,business_today
from followup import balances,forecast,access

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,actor TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,files TEXT);
    CREATE TABLE IF NOT EXISTS run_results(id INTEGER PRIMARY KEY,digest TEXT,actor TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,details TEXT);
    CREATE INDEX IF NOT EXISTS upload_day ON runs(date(created,'+3 hours'));
    CREATE INDEX IF NOT EXISTS accepted_day ON run_results(date(created,'+3 hours'));
    CREATE INDEX IF NOT EXISTS result_digest ON run_results(digest);
    """)

def orders(c):
    lines,batches=balances(c)
    prices=dict(c.execute('SELECT d.line,d.price FROM delivery_price d JOIN po_lines l ON l.id=d.line AND d.sku=l.item_code'))
    pos={p['id']:p for p in rows(c,'SELECT * FROM pos')}
    inbound=rows(c,'SELECT i.*,e.day,e.state FROM inbound i JOIN eta e ON e.id=(SELECT max(id) FROM eta WHERE inbound_id=i.id)')
    risk={l['id']:l for l in forecast(lines,batches,inbound,business_today().isoformat())}
    for l in lines:
        p=pos[l['po_id']]
        if p['archived'] or p['status']=='cancelled':continue
        f=risk.get(l['id'],{})
        yield dict(PO=p['number'],Region=p['region'],Destination=l['address'] or p['address'],Line=l['line_no'],
            SKU=l['item_code'],Due=l['due_date'],Ordered=l['quantity'],Outstanding=l['remaining'],Reserved=l['reserved'],
            Price=prices.get(l['id']),Available=f.get('now'),Incoming=f.get('soon'),Shortage=f.get('gap'))

@app.get('/api/outstanding')
def outstanding(request:Request):
    with db() as c:
        c.execute('BEGIN')
        pending={p['number'] for p in __import__('app').dashboard_data()['pos'] if p['is_pending']}
        result=[r for r in orders(c) if r['Outstanding'] and r['PO'] in pending]
        if not financial(request):
            for r in result:r.pop('Price')
        return result

def financial(request):
    u=request.state.user
    return u['is_admin'] or 'accounting_edit' in u['permissions'].split(',')

def capture(c,key,user,details):
    c.execute('INSERT INTO run_results(digest,actor,details) VALUES(?,?,?)',(key,user,json.dumps(details,default=str)))

def operational(c,key,user,po,event,asn=None,gr=None,changes=None):
    group=[r for r in orders(c) if r['PO']==po]
    details=[]
    if changes:
        for x in changes:
            before=x['before'] if isinstance(x['before'],dict) else {}
            after=x['after'] if isinstance(x['after'],dict) else {}
            details.append(dict(Event=event,PO=po,Line=x['line'],Change=x['change'],Before=str(x['before']),After=str(x['after']),
                SKU=(after or before).get('item_code',''),
                Old=before.get('quantity',0) if before or after else None,
                New=after.get('quantity',0) if before or after else None))
    if asn or gr:
        for x in asn['lots'] if asn else gr['items']:
            matches=[l for l in group if l['Line'].lstrip('0')==str(x['line']).lstrip('0') and l['SKU']==x['sku']]
            l=matches[0] if len(matches)==1 else {}
            qty=int(x.get('qty',x.get('quantity')))
            d=dict(Event=event,PO=po,**{k:l.get(k) for k in ('Region','Destination','Due','Outstanding','Reserved')},
                   Invoice=(asn or gr)['invoice'],Line=x['line'],SKU=x['sku'],Quantity=qty,Batch=x['batch'],Expiry=x['expiry'])
            if asn:
                box,pallet=c.execute('SELECT pcs_per_box,boxes_per_pallet FROM items WHERE code=?',(x['sku'],)).fetchone() or (0,0)
                d.update(Previous=asn.get('previous'),ASN=asn['asn'],Delivery=asn['delivery'],Destination=asn['destination'],Mfg=x.get('manufactured'),
                    Boxes=qty/box if box>1 else None,Pallets=qty/(box*pallet) if box>1 and pallet else None)
            else:
                d.update(Status='Complete' if l.get('Outstanding')==0 else 'Partial' if l else 'Review',GR=gr['number'],Posting=gr['posting'],Applied=0 if event=='Evidence' else qty,
                         Amount=x.get('amount'),Balance=l['Price']*l['Outstanding'] if l.get('Price') else None)
            details.append(d)
    elif changes is None:details.extend(dict(Event=event,**l,Amount=round(l['Ordered']*l['Price'],2) if l['Price'] else None) for l in group)
    for d in details:
        item=c.execute('SELECT description FROM items WHERE code=?',(d.get('SKU'),)).fetchone()
        d['Name']=item[0] if item and item[0] else d.get('SKU')
    capture(c,key,user,details or [dict(Event=event,PO=po)])

@app.post('/api/uploads/runs/log')
def register(request:Request,files:list[dict]):
    actor=access(request,'imports_apply','invoice_edit','accounting_edit','issue_edit','pos_edit')
    if not files or any(not isinstance(f.get('name'),str) or not isinstance(f.get('digest'),str) or not isinstance(f.get('cursor'),int) or f.get('state') not in ('Duplicate','Failed','Pending','Reference','Rejected') for f in files):
        raise HTTPException(422,'Invalid session')
    with db() as c:
        return c.execute('INSERT INTO runs(actor,files) VALUES(?,?)',(actor,json.dumps(files))).lastrowid

@app.get('/api/uploads/runs/list')
def archive(request:Request,day:str='',key:int=0):
    actor=access(request,'imports_apply','invoice_edit','accounting_edit','issue_edit','pos_edit','reports_view')
    with db() as c:
        runs=rows(c,"SELECT * FROM runs WHERE (actor=? OR ?) AND (?=0 OR id=?) AND (?='' OR date(created,'+3 hours')=?) ORDER BY id DESC",(actor,request.state.user['is_admin'],key,key,day,day))
        seen=set()
        for r in runs:
            files=json.loads(r.pop('files'))
            r['count']=len(files)
            r['names']=', '.join(f['name'] for f in files)
            if not (key or day):continue
            r['files']=files
            for f in files:
                f['details']=[]
                for entry in rows(c,"""SELECT * FROM run_results WHERE digest=? AND actor=? AND id>?
                    AND created<coalesce((SELECT min(created) FROM runs WHERE id>? AND actor=? AND EXISTS
                    (SELECT 1 FROM json_each(files) WHERE json_extract(value,'$.digest')=? AND json_extract(value,'$.state')!='Duplicate')),'9999')""",
                    (f.get('digest'),r['actor'],f.get('cursor',0),r['id'],r['actor'],f.get('digest'))):
                    if entry['id'] in seen or f.get('state')=='Duplicate':continue
                    seen.add(entry['id'])
                    for d in json.loads(entry['details']):
                        if not financial(request):
                            for field in ('Amount','Price','Balance','Before','After'):d.pop(field,None)
                        f['details'].append(d)
                review=c.execute('SELECT state,result FROM upload_reviews r JOIN users u ON u.id=r.actor_id WHERE u.username=? AND sha256=?',(r['actor'],f.get('digest'))).fetchone()
                if f['state'] not in ('Duplicate','Failed','Reference') and (f['details'] or review and review['state']=='completed'):
                    f['state']='Approved' if not review or review['state']=='completed' else 'Pending'
                    f['reason']=review['result'] if review else ''
        return runs

@app.get('/api/uploads/runs/start')
def start(request:Request):
    with db() as c:return c.execute('SELECT coalesce(max(id),0) FROM run_results').fetchone()[0]

@app.post('/api/uploads/runs/xlsx')
def workbook(request:Request,sheets:list[dict]):
    access(request,'reports_view','imports_apply','invoice_edit','accounting_edit','issue_edit','pos_edit')
    book=Workbook()
    book.remove(book.active)
    for spec in sheets:
        import re
        ws=book.create_sheet(re.sub(r'[\\/*?:\[\]]','_',spec['name'])[:28] or 'Report')
        ws.sheet_view.showGridLines=False
        ws.sheet_view.rightToLeft=spec.get('rtl',False)
        ws.sheet_properties.pageSetUpPr.fitToPage=True
        ws.page_setup.orientation='landscape'
        ws.page_setup.fitToWidth=1
        ws.page_setup.fitToHeight=0
        for j,part in enumerate(spec['tables']):
            start=1+3*j
            width=max(len(row) for row in part)
            for y,row in enumerate(part,1):
                if len(row)==1 and width>1:ws.merge_cells(start_row=y,end_row=y,start_column=start,end_column=start+width-1)
                for x,val in enumerate(row,start):
                    cell=ws.cell(y,x,val)
                    if cell.data_type=='f':cell.data_type='s'
                    dark=y in spec['headers']
                    total=spec.get('total') and y==len(part)
                    cell.font=Font(name='Arial',size=19 if y==1 else 12,bold=dark or total or y==1,color='FFFFFF' if dark else '0F2542')
                    cell.fill=PatternFill('solid',fgColor='123565' if dark else 'DCE5ED' if total else 'F2F7FB' if y%2 else 'FFFFFF')
                    if isinstance(val,(float,int)):cell.number_format='#,##0.00' if isinstance(val,float) else '#,##0'
                    cell.alignment=Alignment(vertical='center',wrap_text=True)
                    col=ws.column_dimensions[get_column_letter(x)]
                    col.width=max(col.width,31 if spec.get('total') else 20,min(52,len(str(val))+5))
                ws.row_dimensions[y].height=38 if y==1 else 30
        if spec.get('total'):
            for y in (1,2,3):
                for col in ('A','D'):ws.unmerge_cells(f'{col}{y}:{"B" if col=="A" else "E"}{y}')
                ws.merge_cells(start_row=y,end_row=y,start_column=1,end_column=5)
            ws.column_dimensions['C'].width=4
        ws.freeze_panes='A'+str(max(spec['headers'])+1)
    if not sheets:raise HTTPException(422)
    out=io.BytesIO();book.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

def accepted(c,start,end,actor=None,financial_access=True):
    groups={}
    for entry in rows(c,"""SELECT * FROM run_results WHERE date(created,'+3 hours') BETWEEN ? AND ?
            AND (? IS NULL OR actor=?) ORDER BY id""",(start,end,actor,actor)):
        lines=json.loads(entry['details'])
        if not lines:continue
        x=lines[0]
        if x.get('ASN'):key=('ASN',x['PO'],x['ASN'])
        elif x.get('Event')=='PO':key=('PO',x['PO'])
        elif x.get('Event')=='Revision':key=('Revision',entry['id'])
        elif x.get('GR'):key=('GR',x['GR'])
        else:continue
        if not financial_access:
            for line in lines:
                for k in ('Price','Amount','Balance','Before','After'):line.pop(k,None)
        booked=bool(x.get('ASN') and (x.get('Event') in ('new','partial') or any(z.get('BookedInPeriod') for z in groups.get(key,[]))))
        groups[key]=[dict(line,BookedInPeriod=booked,By=entry['actor'],Accepted=entry['created']) for line in lines]
    return [line for group in groups.values() for line in group]

@app.get('/api/uploads/runs/activity')
def activity_report(request:Request,start:date,end:date,member:str=''):
    actor=access(request,'imports_apply','invoice_edit','accounting_edit','issue_edit','pos_edit','reports_view')
    scope=(member or None) if request.state.user['is_admin'] else actor
    if start>end or (end-start).days>366:raise HTTPException(422,'Choose up to one year')
    with db() as c:
        result=accepted(c,str(start),str(end),scope,financial(request))
        sessions=rows(c,"""SELECT * FROM runs WHERE date(created,'+3 hours') BETWEEN ? AND ?
            AND (? IS NULL OR actor=?) ORDER BY id DESC""",(str(start),str(end),scope,scope))
        records=[]
        for session in sessions:
            for file in json.loads(session['files']):
                state=file['state']
                if state=='Pending':
                    found=c.execute("""SELECT 1 FROM run_results WHERE digest=? AND id>? AND actor=?
                        UNION ALL SELECT 1 FROM upload_reviews u JOIN users p ON p.id=u.actor_id
                        WHERE u.sha256=? AND u.state='completed' AND p.username=?""",
                        (file['digest'],file['cursor'],session['actor'],file['digest'],session['actor'])).fetchone()
                    if found:state='Approved'
                    elif c.execute('''SELECT 1 FROM appointment a JOIN rejected_asn r ON r.id=a.id
                        WHERE a.digest=? AND a.actor=? AND NOT EXISTS
                        (SELECT 1 FROM appointment b WHERE b.digest=a.digest AND b.actor=a.actor
                         AND b.id NOT IN (SELECT id FROM rejected_asn))''',(file['digest'],session['actor'])).fetchone():
                        state='Rejected'
                records.append(dict(session=session['id'],actor=session['actor'],name=file['name'],state=state))
        return dict(lines=result,files=records)
