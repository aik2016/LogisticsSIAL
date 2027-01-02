"""Run with PYTHONPATH=. python tests/release_checks.py on a disposable database."""
import io, os, tempfile
from openpyxl import Workbook,load_workbook
from fastapi.testclient import TestClient
from pypdf import PdfWriter

with tempfile.TemporaryDirectory() as d:
    os.environ.update(LOGISTICS_DB=d+'/test.db',LOGISTICS_DOCUMENTS=d+'/docs',COOKIE_SECURE='0')
    import app,auth,release_ops
    with app.db() as c:
        pw=auth.hash_password('test-release-password')
        for name in ('admin','helper'):
            c.execute('INSERT INTO users(username,is_admin,password_hash) VALUES(?,1,?)',(name,pw))
        c.executescript("""
        INSERT INTO items(code) VALUES('CTND-200');
        INSERT INTO batches(item_code,batch_no,quantity) VALUES('CTND-200','100E',25);
        INSERT INTO pos(number,kind,po_created_at,value,address) VALUES('3001000001','marketplace','2026-12-19',808.40,'MNGHA');
        INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(1,'0010','CTND-200',1000,'2026-12-20');
        INSERT INTO delivery_price VALUES(1,'CTND-200',0.8084);
        INSERT INTO invoices(number,po_id,status,delivered_at) VALUES('A',1,'delivered','2026-12-25'),('B',1,'booked',NULL);
        INSERT INTO invoice_lines(invoice_id,po_line_id,batch_id,quantity) VALUES(1,1,1,500),(2,1,1,10);
        INSERT INTO po_documents(po_id,filename,stored_name,document_type) VALUES(1,'GR.pdf','test','GR');
        INSERT INTO gr_postings VALUES('5000000000',1,1,'A','2026-12-25');
        """)
    def login(name):
        client=TestClient(app.app,headers={'X-Logistics-Request':'1'})
        assert client.post('/api/auth/login',json={'username':name,'password':'test-release-password'}).is_success
        return client
    admin=login('admin')
    helper=login('helper')
    for path in ['auth/users','admin/backups']:
        assert helper.get('/api/'+path).status_code==403
    for path in ['wording','auth/users','odoo','mail/sync']:
        assert helper.post('/api/'+path,json={}).status_code==403
    book=Workbook()
    book.active.append(['الموقع','المنتج','رقم الدفعة/الرقم التسلسلي','الكمية في المخزون','الوحدة'])
    for lot,q in [('100E',20),('100E',10),('101E',4),('100',55)]:
        book.active.append(['WH/A','[CTND-200] CTND-200','MFG Date:10-01-2025 Batch number:'+lot,q,'الوحدات'])
    buf=io.BytesIO()
    book.save(buf)
    def preview():
        return admin.post('/api/odoo',files={'file':('test.xlsx',buf.getvalue())}).json()
    upload=admin.post('/api/uploads/preview?route=true',files={'file':('stock.xlsx',buf.getvalue())}).json()
    assert upload['kind']=='odoo' and 'Batch number' not in upload['text']
    endpoint='/api/uploads/'+str(upload['id'])
    with app.db() as c:c.execute("UPDATE upload_reviews SET kind='inventory' WHERE id=?",(upload['id'],))
    assert admin.get(endpoint).json()['kind']=='odoo'
    assert admin.post(endpoint+'/workbook-submit',json={'kind':'inventory'}).status_code==422
    first=preview()
    assert [x['qty'] for x in first['rows']]==[30,4]
    assert first['rows'][0]['reserved']==10
    assert first['rows'][0]['expiry']=='2030-01-09'
    assert load_workbook(io.BytesIO(admin.get('/api/stock-export').content)).active['E2'].value==25
    with app.db() as c:c.execute('UPDATE batches SET quantity=24')
    assert admin.post('/api/odoo/'+first['token'],json=[0]).status_code==422
    token=preview()['token']
    assert admin.post('/api/odoo/'+token,json=[0,1]).json()==2
    assert admin.post('/api/odoo/'+token,json=[0]).status_code==422
    assert admin.get(endpoint).json()['state']=='completed'
    assert load_workbook(io.BytesIO(admin.get('/api/stock-export').content)).active['G2'].value==20
    for route in ('daily','tasks','warehouse-assignments','asn-assignments','assignees','work-files','reports/weekly','reports/daily-activity'):
        assert admin.get('/api/'+route).status_code==404,route
        assert admin.post('/api/'+route,json={}).status_code==404,route
