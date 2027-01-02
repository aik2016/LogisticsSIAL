"""Versioned organization preferences. Only the primary administrator manages policy."""
import json
import re
from typing import Literal
from fastapi import Request, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app import app, db, rows

SECTIONS = ['summary','del','orders','gr','proof','issues','stock','notes','plans','asns','created','team','uploads','added','amended','adjustments']
NAV = ['reports','nup','mail','search','ngh','open','inventory','imports','merge']
CARDS = ['orders','overdue','documents','shortages']
EVENTS = ['orders','bookings','documents','inventory','problems','accounts','other','overdue','missing','low']
ACTIONS = ['approve','reject','edit','export']

class POStage(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,str_strip_whitespace=True)
    key:str=Field(pattern=r'^[a-z0-9_]{2,48}$')
    en:str=Field(min_length=1,max_length=48)
    ar:str=Field(min_length=1,max_length=48)
    color:str=Field(pattern='^#[a-fA-F0-9]{6}$')
    scope:Literal['','300','460']=''
    action:Literal['note','delivered','uploaded']='note'
    active:bool=True
    reason:bool=False
    ticket:bool=False
    follow:bool=False

BUILTIN=[
 ('delivered','Delivered','تم التسليم'),('dispatched','Dispatched','تم الشحن'),
 ('booked','Booked','محجوز'),('asn','ASN created','تم إنشاء الشحنة'),
 ('cancelled','Dispatch cancelled','إلغاء الشحن'),('cancel_line','Cancel remaining quantity','إلغاء الكمية المتبقية'),
 ('gr_issued','GR issued','صدر الاستلام'),('uploaded','Invoice uploaded','تم رفع الفاتورة'),
 ('mp_delivered','MP delivered','تم التسليم في المنصة'),('mrr_pending','MRR pending','بانتظار MRR'),
 ('mrr_received','MRR received','استلام MRR'),('mrr_returned','MRR returned','إرجاع MRR'),
 ('returned','Returned','مرتجع'),('pending','Pending','معلق'),('partial','Partial','جزئي')]
BASE={k for k,_,_ in BUILTIN}
STAGES=[POStage(key=k,en=en,ar=ar,scope='300' if k.startswith(('mp_','mrr_')) else '',
 color='#b44724' if k in ('returned','mrr_returned','cancelled') else '#4248b8' if k in ('dispatched','booked','asn') else '#146553') for k,en,ar in BUILTIN]

class Preferences(BaseModel):
    stages:list[POStage]=Field(default=STAGES,max_length=100)

    @field_validator('stages')
    @classmethod
    def check_stages(cls,v):
        keys={s.key for s in v}
        if len(v)!=len(keys) or not BASE<=keys or any(not k.startswith('custom_') for k in keys-BASE):
            raise ValueError('Invalid or duplicate status')
        return v

    model_config = ConfigDict(extra='forbid', strict=True)
    weekly: bool=True
    reportDay: Literal[4,6]=6
    daily: bool=False
    workingDays: list[int]=[1,2,3,4,6,7]
    deadline: str=Field(default='17:00',pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    reportLanguage: Literal['auto','en','ar']='auto'
    sections: list[str]=SECTIONS
    pendingAsn: bool=True
    autoReserve: bool=True
    shelfYears: int=Field(default=5,ge=1,le=20)
    ownerDateFix: bool=True
    shortageMode: Literal['monthly','cumulative']='cumulative'
    minimumStock: dict[str,int]={}
    batchSuffix: str=Field(default='E',pattern='^[A-Z0-9]{1,8}$')
    odooUsers: list[str]=[]
    hidden: list[str]=[]
    cards: list[str]=CARDS
    theme: Literal['light','dark','auto']='light'
    language: Literal['en','ar']='ar'
    fontSize: Literal[95,100,110,120]=100
    lateColor: str=Field(default='#f1bc32',pattern='^#[0-9a-fA-F]{6}$')
    problemColor: str=Field(default='#ec7140',pattern='^#[0-9a-fA-F]{6}$')
    events: list[str]=EVENTS
    recipients: list[str]|None=None
    overdueDays: int=Field(default=1,ge=1,le=365)
    sessionMinutes: Literal[15,30,60,120,240,480,720]=720
    blocked: dict[str,list[str]]={}

    @field_validator('workingDays','sections','hidden','cards','events','odooUsers','recipients')
    @classmethod
    def check_list(cls,v,info):
        if v is None:return v
        if len(set(v))!=len(v):raise ValueError('Duplicate selection')
        options=dict(workingDays=range(1,8),sections=SECTIONS,hidden=NAV,cards=CARDS,events=EVENTS)
        if info.field_name in options and set(v)-set(options[info.field_name]):
            raise ValueError('Invalid selection')
        if info.field_name=='workingDays' and not v:raise ValueError('Select at least one working day')
        return v

    @field_validator('minimumStock')
    @classmethod
    def quantities(cls,v):
        if len(v)>5000 or any(not k.strip() or len(k)>120 or not 0<=n<=10**9 for k,n in v.items()):
            raise ValueError('Invalid stock threshold')
        return v

    @field_validator('blocked')
    @classmethod
    def actions(cls,v):
        if 'admin' in v or any(set(a)-set(ACTIONS) for a in v.values()):
            raise ValueError('Invalid access restriction')
        return v

class Change(BaseModel):
    version: int=Field(ge=0,strict=True)
    values: Preferences

with db() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS settings_log(
        id INTEGER PRIMARY KEY, snapshot TEXT NOT NULL, changed TEXT NOT NULL, actor TEXT NOT NULL,
        stamp TEXT DEFAULT CURRENT_TIMESTAMP)""")

def latest(c):
    r=c.execute('SELECT id,snapshot FROM settings_log ORDER BY id DESC LIMIT 1').fetchone()
    defaults=Preferences().model_dump()
    if not r:return 0,defaults
    saved=json.loads(r[1])
    for k in ('events','hidden'):
        if k in saved:saved[k]=[x for x in saved[k] if x!='tasks']
    saved['daily']=False
    if saved.get('sections')==SECTIONS[:-3]:saved['sections']=SECTIONS
    return r[0],{**defaults,**saved}

def settings(c=None):
    if c is not None:return dict(latest(c)[1],weekly=False,daily=False)
    with db() as con:return settings(con)

def primary(user):
    return bool(user['is_admin'] and user['username']=='admin')

def allowed(c,user,action):
    return primary(user) or action not in settings(c)['blocked'].get(user['username'],[])

def odoo_allowed(user,opts=None):
    if primary(user):return True
    return bool(user['role']!='warehouse' and (user['is_admin'] or 'inventory_edit' in user['permissions'].split(','))
                and user['username'] in (opts or settings())['odooUsers'])

def client_policy(user,opts):
    name=user['username']
    public={k:v for k,v in opts.items() if k not in ('odooUsers','blocked','recipients')}
    public['denied']=[] if primary(user) else opts['blocked'].get(name,[])
    public['canOdoo']=odoo_allowed(user,opts)
    if opts['recipients'] is not None and name not in opts['recipients']:public['events']=[]
    if not user['is_admin'] and not {'inventory_view','inventory_edit'}.intersection(user['permissions'].split(',')):
        public['minimumStock']={}
    return public

def save(c,previous,values,actor):
    changed={k:[previous.get(k),v] for k,v in values.items() if previous.get(k)!=v}
    if changed:
        c.execute('INSERT INTO settings_log(snapshot,changed,actor) VALUES(?,?,?)',
                  (json.dumps(values),json.dumps(changed),actor))

def user_changed(c,old,new=None):
    # Do not grant a recycled username the previous account's privileges.
    opts=settings(c)
    updated=dict(opts)
    for k in ('odooUsers','recipients'):
        if opts[k] is not None:
            updated[k]=[new if x==old else x for x in opts[k] if x!=old or new]
    updated['blocked']={new if k==old else k:v for k,v in opts['blocked'].items() if k!=old or new}
    save(c,opts,updated,'admin')

def admin_page(c):
    version,values=latest(c)
    history=rows(c,'SELECT id,actor,stamp,changed FROM settings_log ORDER BY id DESC LIMIT 60')
    for row in history:row['changed']=json.loads(row['changed'])
    return dict(version=version,values=values,defaults=Preferences().model_dump(),history=history,
                people=rows(c,'SELECT username,role,is_admin,permissions,active FROM users ORDER BY username'),
                items=[x[0] for x in c.execute('SELECT code FROM items ORDER BY code')])

@app.get('/api/admin/settings')
def get_settings(request:Request):
    if not primary(request.state.user):raise HTTPException(403,'Primary admin only')
    with db() as c:return admin_page(c)

@app.put('/api/admin/settings')
def put_settings(request:Request,change:Change):
    if not primary(request.state.user):raise HTTPException(403,'Primary admin only')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        version,old=latest(c)
        if version!=change.version:raise HTTPException(409,'Settings changed. Reopen settings before saving.')
        v=change.values.model_dump()
        people={u['username']:u for u in rows(c,'SELECT * FROM users')}
        if (set(v['odooUsers'])|set(v['recipients'] or [])|set(v['blocked']))-people.keys():
            raise HTTPException(422,'Account changed. Reopen settings.')
        for name in set(v['odooUsers'])-set(old['odooUsers']):
            if not people[name]['active'] or not odoo_allowed(people[name],v):
                raise HTTPException(422,'Odoo requires inventory edit access')
        if set(v['minimumStock'])-set(old['minimumStock'])-{r[0] for r in c.execute('SELECT code FROM items')}:
            raise HTTPException(422,'Unknown item')
        save(c,old,v,request.state.user['username'])
        return admin_page(c)

def restriction(path,method,query):
    if path.endswith(('.csv','.xlsx','/xlsx','-export','/excel')) or path.startswith('/api/export/'):
        return 'export'
    if method not in ('POST','PUT','PATCH','DELETE'):return
    if path.startswith(('/api/auth/','/api/admin/','/api/notifications','/api/daily','/api/uploads/runs/')):return
    if path.startswith('/api/follow/check/'):return 'approve' if query.get('confirm') else None
    if path.startswith('/api/follow/reject/'):return 'reject'
    if path in ('/api/follow/read','/api/reference','/api/odoo','/api/po-pdf/merge') or path.endswith(('preview','/log')):return
    if re.fullmatch('/api/(reference|asn-assignments)/[0-9]+(/review)?',path):return
    if path.startswith(('/api/odoo/','/api/payment-advice/review/')) or path.endswith(('/apply','-apply','-approve','/submit','/workbook-submit')):
        return 'approve'
    return 'edit'
