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
    mail='Content-Type: text/plain\n\n'+text
    advice=client.post('/api/uploads/preview?route=true',files={'file':('sample.eml',mail.encode())}).json()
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
    source=text.replace('2002498461','2002498462').replace('510743953','510743954')
    raw=source.splitlines()[1:]
    rid=upload(raw[0]+'\n'+raw[1].replace('SAR','S4R'))['id']
    check=f'payment-advice/rows/{rid}'
    path=f'payment-advice/review/{rid}'
    first=post(check,{})
    assert first['rows'][1]['error']
    assert post(path,[dict(index=0,row=first['rows'][0],due='100')])['remaining']==1
    second=post(check,{})
    fixed=post(check,dict(prior=second['lines'],lines=raw[1:]))
    assert post(path,[dict(index=0,row=fixed['rows'][0],due='3207.37')])['remaining']==0
    assert len(client.get('/api/payment-advice/ledger/list').json())==4
    print('Partial review passed')
