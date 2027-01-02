"""Exercise the actual UI, API and SQLite book in a disposable environment."""
import os, sys, tempfile, subprocess, time, urllib.request, shutil
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
with tempfile.TemporaryDirectory() as folder:
    os.environ.update(LOGISTICS_DB=folder+'/test.db', LOGISTICS_DOCUMENTS=folder+'/files', COOKIE_SECURE='0')
    import app, auth
    files = []
    with app.db() as c:
        c.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('demo',?,1)",(auth.hash_password('example-password'),))
        c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('3000175724','tender','Madinah',1)")
        c.execute("INSERT INTO items(code) VALUES('RIM-75')")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(1,'1','RIM-75',3000,'2029-01-01')")
        c.execute("UPDATE pos SET region='Riyadh',address='MOH Riyadh' WHERE id=1")
        c.execute("INSERT INTO batches(item_code,batch_no,quantity,expiry_date,mfg_date) VALUES('RIM-75','B',300,'2030-02-01','2025-02-02')")
    import main
    from types import SimpleNamespace as NS
    request=NS(state=NS(user={'username':'demo','id':1,'is_admin':1}))
    def change(op, iid=0, **kw):
        with app.db() as c:
            table='invoices' if iid else 'pos'
            row=c.execute(f'SELECT status,asn_number,asn_date FROM {table} WHERE id=?',(iid or 1,)).fetchone()
        v=app.LedgerChange(operation=op,previous='|'.join(x or '' for x in row),invoice_id=iid,confirmed=True,**kw)
        app.edit_ledger(1,v,request)
    def balance(left,reserved,stock):
        d=app.dashboard_data()
        line=d['lines'][0]
        assert (line['outstanding_qty'],line['reserved_qty'],d['batches'][0]['quantity'])==(left,reserved,stock)
    def blocked(*args,**kw):
        try:change(*args,**kw)
        except app.HTTPException:return
        raise AssertionError(args)
    change('dispatched',booking=dict(po_id=1,number='M0001',lines=[dict(batch_id=1,po_line_id=1,quantity=200)]))
    balance(3000,200,300)
    change('delivered',1,expected=200,amounts={'1':80})
    blocked('delivered',1,expected=200,amounts={'1':80})
    balance(2920,120,220)
    change('cancelled',1,reason='Delayed')
    balance(2920,0,220)
    change('mp_delivered',2)
    blocked('mrr_returned',2)
    change('mrr_returned',2,reason='Missing attachment')
    change('returned',2,qty=40,batch=1,reason='Damaged box')
    blocked('returned',2,qty=50,batch=1,reason='Duplicate')
    balance(2960,0,260)
    import shipment_workflow as sw
    order=sw.RegionalOrder(po_id=1,shipment_date='2028-04-01',lines=[dict(po_line_id=1,batch_id=1,quantity=100)])
    sw.regional_booking(sw.RegionalBooking(region='Riyadh',orders=[order]),request)
    balance(2960,100,260)
    with app.db() as c:
        assert c.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]==0
