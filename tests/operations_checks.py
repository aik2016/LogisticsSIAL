"""End-to-end API checks using a disposable SQLite file and file store."""
import io, os, sys, tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as temp:
    os.environ.update(LOGISTICS_DB=temp+'/db',LOGISTICS_DOCUMENTS=temp+'/docs',COOKIE_SECURE='0')
    import app,auth
    from test_goods_receipt import TEXT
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
    def upload(text,name='test.pdf'):
        with patch('upload_workspace.extract_text',return_value=text):
            r=client.post('/api/uploads/preview?route=true',files={'file':(name,b'%PDF-'+text.encode())})
            assert r.is_success,r.text
            return r.json()
    ticket=upload('Ticket ID #61162 GR document #5002000011 regarding the PO #4600123456')
    assert ticket['kind']=='SADA'
    fields=client.get('/api/uploads/special/1/fields').json()
    post('problems/sada/link',dict(**fields,review=1,submitted='2026-01-01',followup='2026-01-02',remarks='Missing receipt'))
    doc=upload(TEXT)
    assert doc['gr']['closed']
    post('uploads/2/submit',dict(evidence_only=True,po_id=1,kind='GR',text=TEXT))
    assert upload(TEXT,'renamed.pdf')['duplicate']
    assert upload(TEXT+'  ','rescan.pdf')['duplicate']
    assert client.get('/api/problems').json()['problems'][0]['received_gr']
    assert len(ZipFile(io.BytesIO(client.get('/api/documents/archive/1/zip').content)).namelist())==1
    with app.db() as c:assert not c.execute('select * from invoices').fetchone()
    text="""Payment Advice
2026 2002498461 5101832596 5107439538 10.09.2026 10.07.2026 N006 81.25 SAR 4600123456 N006
2026 2002498461 5101832597 5107439539 10.09.2026 10.07.2026 000327 3207.37 SAR 4600123456 000327"""
    from payment_fixture import workbook
    def excel(lines):
        blob=workbook([x.split() for x in lines])
        return client.post('/api/uploads/preview?route=true',files={'file':('Nupco Payment File.xlsx',blob)}).json()
    raw=text.splitlines()[1:]
    advice=excel(raw)
    assert advice['kind']=='payment',advice
    path='payment-advice/review/3'
    preview=client.get('/api/'+path).json()
    values=[dict(row=x,due=amount) for x,amount in zip(preview,['100','3207.37'])]
    assert post(path,values)['posted']==2
    assert client.post('/api/'+path,json=values).status_code==409
    assert client.get('/api/problems').json()['problems'][0]['impact']==18.75
    assert post('payment-advice/bank/1?when=2025-01-01',{})['confirmed']==2
    assert len(client.get('/api/payment-advice/ledger/list').json())==2
    with app.db() as c:assert c.execute('select paid_amount from pos').fetchone()[0]==3288.62
    from openpyxl import load_workbook
    book=load_workbook(io.BytesIO(client.get('/api/payment-advice/reports/collections.xlsx').content))
    assert book['Invoices']['G2'].value==18.75 and book['Payments'].max_row==3
    print('Operations checks passed')
    more=raw[0].replace('2002498461','2002498462').replace('5107439538','5107439540')
    x=excel(raw+[raw[0].replace('81.25','99.99'),more,more,more.replace('4600123456','4600999999').replace('2002498462','2002498463')])
    route='payment-advice/review/'+str(x['id'])
    data=client.get('/api/'+route).json()
    assert [x['state'] for x in data]==['conflict','duplicate','conflict','accumulate','duplicate','unknown'],data
    assert post(route,[dict(row=data[3],due='')])['posted']==1
    assert not any(x.get('pid') for x in client.get('/api/'+route).json())
    with app.db() as c:assert c.execute('select paid_amount from pos').fetchone()[0]==3369.87
    import pricing
    assert pricing.unit_price('Unit Price: 0.8084 SAR')=='0.8084'
    assert pricing.money('0.8084',39500)=='31931.80'
    with app.db() as c:
        profile=dict(contract='540000',items=[dict(line_no='00010',item_code='RIM-75',unit_price='0.8084')])
        assert pricing.apply_prices(c,1,profile,'original')==1
        profile['items'][0]['unit_price']='0.9095'
        assert pricing.apply_prices(c,1,profile,'recover')==0
        assert pricing.apply_prices(c,1,profile,'revision',True)==1
    v=client.get('/api/reports/prices/1').json()
    assert len(v['history'])==2 and v['lines'][0]['ordered']=='181.90',v
    print('History and prices passed')
    from pdf_extract import extract
    from types import SimpleNamespace
    pdf=b'PO 4600123456\nContract Number 5401234567\nItem Number 00010\nCatalog Number\nRIM-75\nUnit Price 0.8084 SAR\nQty: 200 Date: 01/01/2027'
    with patch('pdf_extract.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=pdf)):
        profile=extract(b'%PDF-example')
    assert profile['items'][0]['unit_price']=='0.8084' and profile['contract']=='5401234567'
    assert profile['items'][0]['line_no']=='0010'
    with app.db() as c:
        c.execute("UPDATE pos SET paid_amount=4500,invoice_status='paid' WHERE id=1")
    legacy=excel([more.replace('2002498462','2002498468')])
    assert client.get('/api/payment-advice/review/'+str(legacy['id'])).json()[0]['state']=='legacy'
    print('Legacy balance protection passed')
