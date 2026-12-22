"""End-to-end API checks using a disposable SQLite file and file store."""
import io, os, sys, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as temp:
    os.environ.update(LOGISTICS_DB=temp+'/db',LOGISTICS_DOCUMENTS=temp+'/docs',COOKIE_SECURE='0')
    import app,auth
    with app.db() as c:
        c.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('test',?,1)",(auth.hash_password('fixture-password'),))
        c.execute("INSERT INTO pos(number,kind,value,added_from_pdf) VALUES('4600123456','tender',4000,1)")
        c.execute("INSERT INTO items(code) VALUES('RIM-75')")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,cancelled_qty,due_date) VALUES(1,'0010','RIM-75',200,200,'2026-10-10')")
    client=TestClient(app.app,headers={'X-Logistics-Request':'1'})
    def post(path,payload):
        r=client.post('/api/'+path,json=payload)
        assert r.is_success,r.text
        return r.json()
    post('auth/login',dict(username='test',password='fixture-password'))
    from openpyxl import Workbook
    import reconciliation as ref
    import followup
    with app.db() as c:
        c.execute('UPDATE po_lines SET cancelled_qty=0')
        c.execute("INSERT INTO batches(item_code,batch_no,quantity) VALUES('RIM-75','123E',100)")
        c.execute("INSERT INTO invoices(number,po_id,status,value) VALUES('T-INV-2026-00021',1,'gr_issued',668.16)")
        c.execute('INSERT INTO invoice_lines(invoice_id,po_line_id,batch_id,quantity) VALUES(1,1,1,200)')
        v=dict(po='4600123456',asn='new',delivery='2027-01-01',invoice='T1',destination='South',
               lots=[dict(line='10',sku='RIM-75',batch='123E',qty=1,expiry='2030-12-12')])
        result=followup.evaluate(c,v,dict(payload='{"status":"Approved"}'))
        assert 'grFull' in result['issues']
    def report(amount):
        book=Workbook()
        book.active.append([*ref.formats['Invoices'],'Vendor'])
        book.active.append(['5107631111','T-INV/2026/00021','Submitted',amount,'22/12/2026','401301'])
        data=io.BytesIO()
        book.save(data)
        return client.post('/api/reference',files={'file':('report.xlsx',data.getvalue())}).json()
    a=report(668.16)
    assert report(668.16)['duplicate']
    path='reference/'+str(a['id'])
    x=client.get('/api/'+path).json()['items'][0]
    assert x['state']=='Ready',x
    with app.db() as c:
        assert c.execute('SELECT status FROM invoices').fetchone()[0]=='gr_issued'
    approve={'outcome':'Approve','choices':[x]}
    post(path,approve)
    assert client.post('/api/'+path,json=approve).status_code==409
    with app.db() as c:
        assert c.execute('SELECT status FROM invoices').fetchone()[0]=='uploaded'
        assert c.execute('SELECT quantity FROM batches').fetchone()[0]==100
    assert client.get('/api/outstanding').json()==[]
    msg=b"""From: vendor@example.org
Subject: Supplier Invoice no : 5107631111

We have received your claim
PO Number : 4600123456
SUS Invoice Number : T-INV/2026/00021
S4 HANA GR Number : 5002111434
NUPCO Invoice Number : 5107631111"""
    assert ref.mail_record(msg)['Status']=='Submitted'
    for f in Path('../attachments').glob('*/*.xlsx'):
        kind,records=ref.parse_book(f.read_bytes())
        if not kind:continue
        with app.db() as c:
            entry=ref.store(c,kind,f.name,f.read_bytes(),records,'test')
            out=ref.compare(c,entry['id'])
            print(kind,len(out['items']))
            if kind=='Invoices':
                from decimal import Decimal
                submitted=[r for r in records if r['Posting_Date']=='22/12/2026' and r['Status']=='Submitted']
                assert len(submitted)==28 and sum(Decimal(r['Invoice_Amount']) for r in submitted)==Decimal('120379.45')
