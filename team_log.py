"""Daily updates belong to the author. Only the primary administrator sees the team."""
from datetime import date,datetime,timedelta
from fastapi import Request,HTTPException
from pydantic import BaseModel,Field
from app import app,db,rows,business_today,SAUDI_TZ

with db() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS daily_log(
        member INTEGER, day TEXT, done TEXT, blockers TEXT, plans TEXT,
        updated TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(member,day))""")

def owner(user):
    return user['is_admin'] and user['username']=='admin'

def activity(c,start,user,include_team=True):
    span=(str(start),str(start+timedelta(days=7)))
    result=dict(asns=rows(c,"""SELECT i.asn_number asn,p.number po,count(*) revisions
        FROM appointment a JOIN invoices i ON i.id=a.invoice JOIN pos p ON p.id=i.po_id
        WHERE date(a.created,'+3 hours')>=? AND date(a.created,'+3 hours')<?
        GROUP BY i.asn_number,p.number""",span))
    if include_team and owner(user):
        result['team']=rows(c,"""SELECT u.username,l.day,l.done,l.blockers,l.plans
          FROM daily_log l JOIN users u ON u.id=l.member WHERE l.day>=? AND l.day<? ORDER BY day DESC,u.username""",span)
    if user['is_admin'] or 'issue_edit' in user['permissions'].split(','):
        result['created']=rows(c,"""SELECT p.number po,r.remarks,r.status FROM po_problems r JOIN pos p ON r.po_id=p.id
          WHERE date(r.detected_at,'+3 hours')>=? AND date(r.detected_at,'+3 hours')<?""",span)
    return result
