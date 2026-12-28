"""Daily updates belong to the author. Only the primary administrator sees the team."""
from datetime import date,timedelta
from fastapi import Request,HTTPException
from pydantic import BaseModel,Field
from app import app,db,rows,business_today

with db() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS daily_log(
        member INTEGER, day TEXT, done TEXT, blockers TEXT, plans TEXT,
        updated TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(member,day))""")

class Entry(BaseModel):
    day: date
    done: str=Field(min_length=1,max_length=1200)
    blockers: str=Field(default='',max_length=800)
    plans: str=Field(default='',max_length=800)

def owner(user):
    return user['is_admin'] and user['username']=='admin'

@app.get('/api/daily')
def daily(request:Request,day:date|None=None):
    user=request.state.user
    today=business_today()
    selected=day or today
    with db() as c:
        people=rows(c,"""SELECT u.username,l.done,l.blockers,l.plans,l.updated
            FROM users u LEFT JOIN daily_log l ON l.member=u.id AND l.day=?
            WHERE u.active=1 AND (? OR u.id=?) ORDER BY u.username""",(str(selected),bool(owner(user)),user['id']))
    return dict(day=selected,today=today,people=people,required=selected.weekday()!=4)

@app.post('/api/daily')
def submit(request:Request,v:Entry):
    if v.day>business_today() or v.day.weekday()==4 or not v.done.strip():
        raise HTTPException(422,'Enter an accomplishment for a working day')
    with db() as c:
        c.execute("""INSERT INTO daily_log(member,day,done,blockers,plans) VALUES(?,?,?,?,?)
            ON CONFLICT(member,day) DO UPDATE SET done=excluded.done,blockers=excluded.blockers,
            plans=excluded.plans,updated=CURRENT_TIMESTAMP""",
            (request.state.user['id'],str(v.day),v.done.strip(),v.blockers.strip(),v.plans.strip()))
    return {'ok':True}

def activity(c,start,user):
    span=(str(start),str(start+timedelta(days=7)))
    result=dict(asns=rows(c,"""SELECT i.asn_number asn,p.number po,count(*) revisions
        FROM appointment a JOIN invoices i ON i.id=a.invoice JOIN pos p ON p.id=i.po_id
        WHERE date(a.created,'+3 hours')>=? AND date(a.created,'+3 hours')<?
        GROUP BY i.asn_number,p.number""",span))
    if owner(user):
        result['team']=rows(c,"""SELECT u.username,l.day,l.done,l.blockers,l.plans
          FROM daily_log l JOIN users u ON u.id=l.member WHERE l.day>=? AND l.day<? ORDER BY day DESC,u.username""",span)
    if user['is_admin'] or 'issue_edit' in user['permissions'].split(','):
        result['created']=rows(c,"""SELECT p.number po,r.remarks,r.status FROM po_problems r JOIN pos p ON r.po_id=p.id
          WHERE date(r.detected_at,'+3 hours')>=? AND date(r.detected_at,'+3 hours')<?""",span)
    return result
