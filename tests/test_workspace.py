import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
os.environ.setdefault('LOGISTICS_DB',tempfile.mktemp(suffix='.db'))
from app import app, db
from auth import hash_password

class WorkspaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=TestClient(app,headers={'X-Logistics-Request':'1'})
        with db() as c:
            c.execute("INSERT OR IGNORE INTO users(username,password_hash,is_admin) VALUES('workspace-admin',?,1)",(hash_password('workspace-password'),))
            c.execute("INSERT OR IGNORE INTO users(username,password_hash,permissions) VALUES('workspace-viewer',?,'inventory_view')",(hash_password('workspace-password'),))
            c.execute("INSERT OR IGNORE INTO items(code) VALUES('TEST-ITEM')")
            cls.batch=c.execute("INSERT INTO batches(item_code,batch_no,quantity) VALUES('TEST-ITEM','TEST-BATCH',1000)").lastrowid
            cls.po=c.execute("INSERT INTO pos(number,kind,added_from_pdf) VALUES('4600888001','tender',1)").lastrowid
            cls.line=c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(?,'10','TEST-ITEM',800,'2027-02-01')",(cls.po,)).lastrowid
        cls.client.post('/api/auth/login',json={'username':'workspace-admin','password':'workspace-password'})
        r=cls.client.post('/api/invoices',json={'number':'T8001','po_id':cls.po,'lines':[{'po_line_id':cls.line,'batch_id':cls.batch,'quantity':500}]})
        assert r.status_code==200,r.text
        with db() as c:cls.reservation=c.execute('SELECT id FROM invoice_lines WHERE invoice_id=?',(r.json()['id'],)).fetchone()[0]

    def test_inventory_guards_and_reservation_release(self):
        path=f'/api/inventory/batches/{self.batch}'
        bad=self.client.patch(path,json={'previous':1000,'quantity':400,'reason':'count'})
        self.assertEqual(bad.status_code,409)
        r=self.client.patch(f'/api/inventory/reservations/{self.reservation}',json={'previous':500,'quantity':300,'reason':'Partial booking'})
        self.assertEqual(r.status_code,200,r.text)
        r=self.client.patch(path,json={'previous':1000,'quantity':600,'reason':'Warehouse count'})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.client.patch(path,json={'previous':1000,'quantity':700,'reason':'stale'}).status_code,409)
        stock=next(x for x in self.client.get('/api/dashboard').json()['stock'] if x['code']=='TEST-ITEM')
        self.assertEqual((stock['physical'],stock['booked'],stock['free']),(600,300,300))
        viewer=TestClient(app,headers={'X-Logistics-Request':'1'})
        viewer.post('/api/auth/login',json={'username':'workspace-viewer','password':'workspace-password'})
        self.assertEqual(viewer.patch(path,json={'previous':600,'quantity':700,'reason':'unauthorized'}).status_code,403)
        self.assertEqual(viewer.get('/api/notifications').json(),[])
        rows=self.client.get('/api/notifications').json()
        self.assertTrue(any(r['title']=='Inventory adjusted' for r in rows))
        self.client.post('/api/notifications/read')
        self.assertTrue(all(r['is_read'] for r in self.client.get('/api/notifications').json()))

    def test_preview_has_no_effect_and_submit_is_idempotent(self):
        text='Goods receipt PO 4600888001'
        with patch('upload_workspace.extract_text',return_value=text):
            r=self.client.post('/api/uploads/preview',files={'file':('gr.pdf',b'%PDF-test-workspace')})
        self.assertEqual(r.status_code,200,r.text)
        upload=r.json()['id']
        with db() as c:
            self.assertFalse(c.execute("SELECT 1 FROM po_documents WHERE filename='gr.pdf'").fetchone())
        body={'kind':'GR','po_id':self.po,'text':text}
        r=self.client.post(f'/api/uploads/{upload}/submit',json=body)
        self.assertEqual(r.status_code,200,r.text)
        r=self.client.post(f'/api/uploads/{upload}/submit',json=body)
        self.assertTrue(r.json()['duplicate'])
        with db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM po_documents WHERE filename='gr.pdf'").fetchone()[0],1)

    def test_full_invoice_books_only_matched_approved_shipment(self):
        with db() as c:
            po=c.execute("INSERT INTO pos(number,kind,added_from_pdf) VALUES('3001999001','marketplace',1)").lastrowid
            c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(?,'00010','TEST-ITEM',800,'2027-02-01')",(po,))
        # Use an item supported by the ASN reader and matching warehouse stock.
        with db() as c:
            c.execute("INSERT OR IGNORE INTO items(code) VALUES('CTND-200')")
            c.execute("UPDATE po_lines SET item_code='CTND-200' WHERE po_id=?",(po,))
            c.execute("INSERT INTO batches(item_code,batch_no,quantity) VALUES('CTND-200','122604011E',1000)")
        source='''ASN ID: 5060-261130-625858
ASN Number: 5060-261130-625858
PO Number: 3001999001
Invoice Number: M-INV-00005
Status: Approved
Delivery Date: 05-12-2026
CTND-200
00010 x x x 01-02-2027 800 0 800
BATCH NUMBER MANUFACTURING DATE
122604011E 400 25-04-2026 24-04-2031 EA 100%
\fSial Medical Tax Invoice INV/2026/00005
PO Number: 3001999001
Related framework PO: 4600888001
SR 336.00 SR 0.00 SR 0.84 الوحدات400.00 [CTND-200]
Lot number: 122604011E
'''
        with patch('upload_workspace.extract_text',return_value=source):
            preview=self.client.post('/api/uploads/preview',files={'file':('matched-full.pdf',b'%PDF-matched-full-workspace')})
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertEqual(preview.json()['po_id'],po)
        self.assertEqual(preview.json()['comparison']['asn_delivery_date'],'2026-12-05')
        upload=preview.json()['id']
        result=self.client.post(f'/api/uploads/{upload}/submit',json={'kind':'Full invoice','po_id':po,'text':source})
        self.assertEqual(result.status_code,200,result.text)
        self.assertIn('Booked 400 pcs',result.json()['result'])
        self.assertIn('delivery not confirmed',result.json()['result'])
        self.assertEqual(self.client.post(f'/api/uploads/{upload}/submit',json={'kind':'Full invoice','po_id':po,'text':source}).json()['result'],result.json()['result'])
        with db() as c:
            self.assertEqual(c.execute('SELECT status FROM pos WHERE id=?',(po,)).fetchone()[0],'booked')
            self.assertEqual(c.execute('SELECT COUNT(*) FROM invoices WHERE po_id=?',(po,)).fetchone()[0],1)
            self.assertEqual(c.execute('SELECT SUM(il.quantity) FROM invoice_lines il JOIN invoices i ON i.id=il.invoice_id WHERE i.po_id=?',(po,)).fetchone()[0],400)
        dashboard=self.client.get('/api/dashboard').json()
        booked=next(p for p in dashboard['pos'] if p['id']==po)
        self.assertEqual((booked['booked_qty'],booked['unbooked_qty']),(400,400))

    def test_delivery_question_updates_booked_shipment(self):
        from datetime import timedelta
        from app import business_today
        due=(business_today()-timedelta(days=1)).strftime('%d-%m-%Y')
        with db() as c:
            po=c.execute("INSERT INTO pos(number,kind,added_from_pdf) VALUES('3001999002','marketplace',1)").lastrowid
            c.execute("INSERT OR IGNORE INTO items(code) VALUES('CTND-200')")
            c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(?,'00010','CTND-200',100,'2027-02-01')",(po,))
            c.execute("INSERT INTO batches(item_code,batch_no,quantity) VALUES('CTND-200','122604099E',100)")
        source=f'''ASN ID: 5060-261130-999999
ASN Number: 5060-261130-999999
PO Number: 3001999002
Invoice Number: M-INV-99999
Status: Approved
Delivery Date: {due}
CTND-200
00010 x x x 01-02-2027 100 0 100
BATCH NUMBER MANUFACTURING DATE
122604099E 100 25-04-2026 24-04-2031 EA 100%
\fSial Medical Tax Invoice INV/2026/99999
PO Number: 3001999002
SR 84.00 SR 0.00 SR 0.84 الوحدات100.00 [CTND-200]
Lot number: 122604099E
'''
        with patch('upload_workspace.extract_text',return_value=source):
            preview=self.client.post('/api/uploads/preview',files={'file':('delivery-full.pdf',b'%PDF-delivery-full-workspace')})
        upload=preview.json()['id']
        submitted=self.client.post(f'/api/uploads/{upload}/submit',json={'kind':'Full invoice','po_id':po,'text':source})
        self.assertIn('Booked 100 pcs',submitted.json()['result'])
        before_stock=next(x for x in self.client.get('/api/dashboard').json()['stock'] if x['code']=='CTND-200')
        row=next(x for x in self.client.get('/api/uploads').json() if x['id']==upload)
        self.assertTrue(row['delivery_prompt'])
        pending=self.client.post(f'/api/uploads/{upload}/delivery',json={'delivered':False})
        self.assertEqual(pending.json()['result'],'Not delivered')
        with db() as c:self.assertEqual(c.execute("SELECT status FROM invoices WHERE po_id=?",(po,)).fetchone()[0],'booked')
        confirmed=self.client.post(f'/api/uploads/{upload}/delivery',json={'delivered':True})
        self.assertEqual(confirmed.json()['result'],'Delivered')
        with db() as c:
            self.assertEqual(c.execute("SELECT status FROM invoices WHERE po_id=?",(po,)).fetchone()[0],'delivered')
            self.assertEqual(c.execute("SELECT quantity FROM batches WHERE batch_no='122604099E'").fetchone()[0],0)
        delivered_row=next(x for x in self.client.get('/api/uploads').json() if x['id']==upload)
        self.assertFalse(delivered_row['delivery_prompt'])
        self.assertEqual(delivered_row['invoice_status'],'delivered')
        self.assertEqual(delivered_row['po_status'],'delivered')
        self.assertEqual(delivered_row['missing_documents'],['GR','MRR'])
        po_row=next(x for x in self.client.get('/api/dashboard').json()['pos'] if x['id']==po)
        self.assertEqual(po_row['status'],'delivered')
        self.assertEqual((po_row['delivered_qty'],po_row['remaining_qty'],po_row['booked_qty']),(100,0,0))
        self.assertFalse(po_row['is_outstanding'])
        stock_row=next(x for x in self.client.get('/api/dashboard').json()['stock'] if x['code']=='CTND-200')
        self.assertEqual(stock_row['physical'],before_stock['physical']-100)
        self.assertEqual(stock_row['booked'],before_stock['booked']-100)
        self.assertEqual(stock_row['free'],before_stock['free'])

    def test_schedule_images_follow_booking_and_delivery(self):
        with db() as c:
            po=c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('4600999010','tender','East',1)").lastrowid
            c.execute("INSERT OR IGNORE INTO items(code,pcs_per_box,boxes_per_pallet) VALUES('SCHEDULE-ITEM',10,5)")
            line=c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(?,'10','SCHEDULE-ITEM',150,'2027-02-14')",(po,)).lastrowid
            batch=c.execute("INSERT INTO batches(item_code,batch_no,quantity) VALUES('SCHEDULE-ITEM','SCH-001',150)").lastrowid
        booked=self.client.post('/api/invoices',json={'number':'T990010','po_id':po,'asn_date':'2027-02-10','lines':[{'po_line_id':line,'batch_id':batch,'quantity':100}]})
        self.assertEqual(booked.status_code,200,booked.text)
        report=self.client.get('/api/reports/schedule-images').json()['rows']
        selected=[r for r in report if r['po_number']=='4600999010']
        self.assertEqual({(r['kind'],r['quantity'],r['date']) for r in selected},{('pending',50,'2027-02-14'),('booked',100,'2027-02-10')})
        delivered=self.client.patch(f"/api/invoices/{booked.json()['id']}/status",json={'status':'delivered','confirmed':True})
        self.assertEqual(delivered.status_code,200,delivered.text)
        report=self.client.get('/api/reports/schedule-images').json()['rows']
        selected=[r for r in report if r['po_number']=='4600999010']
        self.assertEqual([(r['kind'],r['quantity']) for r in selected],[('pending',50)])

    def test_rejected_delivery_releases_booking_and_requests_form(self):
        from datetime import timedelta
        from app import business_today
        due=(business_today()-timedelta(days=1)).strftime('%d-%m-%Y')
        with db() as c:
            po=c.execute("INSERT INTO pos(number,kind,added_from_pdf) VALUES('4600999003','tender',1)").lastrowid
            c.execute("INSERT OR IGNORE INTO items(code) VALUES('RIB-35')")
            c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(?,'00010','RIB-35',100,'2027-02-01')",(po,))
            c.execute("INSERT INTO batches(item_code,batch_no,quantity) VALUES('RIB-35','122604099R',100)")
        source=f'''ASN ID: 5060-261130-999998
ASN Number: 5060-261130-999998
PO Number: 4600999003
Invoice Number: T-INV-99998
Status: Approved
Delivery Date: {due}
RIB-35
00010 x x x 01-02-2027 100 0 100
BATCH NUMBER MANUFACTURING DATE
122604099R 100 25-04-2026 24-04-2031 EA 100%
\fSial Medical Tax Invoice INV/2026/99998
PO Number: 4600999003
SR 84.00 SR 0.00 SR 0.84 الوحدات100.00 [RIB-35]
Lot number: 122604099R
'''
        with patch('upload_workspace.extract_text',return_value=source):
            preview=self.client.post('/api/uploads/preview',files={'file':('rejected-full.pdf',b'%PDF-rejected-full-workspace')})
        upload=preview.json()['id']
        self.assertIn('Booked 100 pcs',self.client.post(f'/api/uploads/{upload}/submit',json={'kind':'Full invoice','po_id':po,'text':source}).json()['result'])
        response=self.client.post(f'/api/uploads/{upload}/delivery',json={'outcome':'rejected'})
        self.assertEqual(response.status_code,200,response.text)
        row=next(x for x in self.client.get('/api/uploads').json() if x['id']==upload)
        self.assertEqual((row['invoice_status'],row['po_status']),('cancelled','asn_rejected'))
        self.assertEqual(row['missing_documents'],['Rejection Form'])
        with db() as c:
            self.assertEqual(c.execute("SELECT quantity FROM batches WHERE batch_no='122604099R'").fetchone()[0],100)

    def test_received_report_dates_and_charts(self):
        import io
        from openpyxl import load_workbook
        with db() as c:
            c.execute("UPDATE pos SET po_created_at='2026-11-10',tender_number='T26' WHERE id=?",(self.po,))
        response=self.client.get('/api/reports/received.xlsx?month=2026-11&tender=T26')
        self.assertEqual(response.status_code,200,response.text[:100] if response.status_code!=200 else '')
        book=load_workbook(io.BytesIO(response.content))
        self.assertEqual(book['Overview']['B6'].value,1)
        self.assertEqual(book['Purchase orders']['D2'].value,'T26')
        self.assertEqual(len(book['Overview']._charts),1)
        self.assertEqual(self.client.get('/api/reports/received.xlsx?start=bad').status_code,422)
        self.assertEqual(self.client.get('/api/reports/received.xlsx?start=2026-12-01&end=2026-11-01').status_code,422)

    def test_remove_upload_hides_linked_document(self):
        with patch('upload_workspace.extract_text',return_value='Goods receipt PO 4600888001'):
            response=self.client.post('/api/uploads/preview',files={'file':('remove.pdf',b'%PDF-delete-workspace')})
        self.assertEqual(response.status_code,200,response.text)
        upload=response.json()['id']
        submitted=self.client.post(f'/api/uploads/{upload}/submit',json={'kind':'GR','po_id':self.po,'text':'Goods receipt PO 4600888001'})
        self.assertEqual(submitted.status_code,200,submitted.text)
        removed=self.client.delete(f'/api/uploads/{upload}')
        self.assertEqual(removed.status_code,200,removed.text)
        self.assertFalse(any(r['id']==upload for r in self.client.get('/api/uploads').json()))
        self.assertFalse(any(d['filename']=='remove.pdf' for d in self.client.get(f'/api/pos/{self.po}/documents').json()))

    def test_deleted_upload_can_be_uploaded_again(self):
        with patch('upload_workspace.extract_text',return_value='PO 4600888001'):
            first=self.client.post('/api/uploads/preview',files={'file':('again.pdf',b'%PDF-again-workspace')})
            self.assertEqual(first.status_code,200,first.text)
            self.assertEqual(self.client.delete(f"/api/uploads/{first.json()['id']}").status_code,200)
            second=self.client.post('/api/uploads/preview',files={'file':('again.pdf',b'%PDF-again-workspace')})
        self.assertEqual(second.status_code,200,second.text)
        self.assertEqual(second.json()['state'],'review')
        self.assertEqual(second.json()['id'],first.json()['id'])
