"""Assignment cancellation and per-user daily work summaries."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request
from app import app, db, rows

with db() as c:
    c.execute('CREATE TABLE IF NOT EXISTS assignment_lines(task_id INTEGER NOT NULL,po_line_id INTEGER NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(task_id,po_line_id))')


@app.post('/api/assignments/{task_id}/cancel')
def cancel_assignment(task_id:int,request:Request):
    user=request.state.user
    if not user['is_admin']:raise HTTPException(403,'Admin only')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        task=c.execute("SELECT * FROM tasks WHERE id=? AND task_type='asn_booking'",(task_id,)).fetchone()
        if not task:raise HTTPException(404,'Assignment not found')
        if task['status'] not in ('open','in_progress','returned','submitted','booked'):
            raise HTTPException(409,'Dispatched assignments cannot be cancelled here')
        if task['shipment_invoice_id']:
            if not c.execute("UPDATE invoices SET status='cancelled' WHERE id=? AND status='booked'",(task['shipment_invoice_id'],)).rowcount:
                raise HTTPException(409,'The shipment is no longer editable')
        c.execute("UPDATE tasks SET status='cancelled' WHERE id=?",(task_id,))
        c.execute("INSERT INTO audit(user_id,action,target) VALUES(?,'assignment_cancelled',?)",(user['id'],str(task_id)))
    return {'status':'cancelled'}


@app.get('/api/reports/daily-activity')
def daily_activity(request:Request,day:date|None=None,username:str=''):
    user=request.state.user
    chosen=day or datetime.now(ZoneInfo('Asia/Riyadh')).date()
    if not user['is_admin']:username=user['username']
    with db() as c:
        people=rows(c,'SELECT id,username FROM users WHERE active=1 ORDER BY username') if user['is_admin'] else [{'id':user['id'],'username':user['username']}]
        if username:people=[p for p in people if p['username']==username]
        output=[]
        for person in people:
            actions=rows(c,"""SELECT action title,target detail,created_at FROM audit
                WHERE user_id=? AND date(datetime(created_at,'+3 hours'))=? ORDER BY created_at DESC,id DESC""",(person['id'],chosen.isoformat()))
            completed=rows(c,"""SELECT t.id,t.title,t.task_type,t.po_id,p.number po_number,t.status,t.submitted_at,t.reviewed_at
                FROM tasks t LEFT JOIN pos p ON p.id=t.po_id WHERE t.assigned_to=? AND
                ((t.submitted_at IS NOT NULL AND date(datetime(t.submitted_at,'+3 hours'))=?) OR
                 (t.reviewed_at IS NOT NULL AND date(datetime(t.reviewed_at,'+3 hours'))=?))
                ORDER BY t.id DESC""",(person['username'],chosen.isoformat(),chosen.isoformat()))
            output.append({'username':person['username'],'actions':actions,'completed_tasks':completed,
                           'action_count':len(actions),'completed_count':len(completed)})
    return {'date':chosen.isoformat(),'people':output}
