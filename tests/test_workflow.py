import io
import os
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook
from fastapi.testclient import TestClient

os.environ['LOGISTICS_DB'] = tempfile.mktemp(suffix='.db')
from app import app, db, regional_item_quantities
from auth import hash_password


def workbook(sheets):
    w=Workbook();w.remove(w.active)
    for name,lines in sheets.items():
        s=w.create_sheet(name)
        for line in lines:s.append(line)
    out=io.BytesIO();w.save(out);return out.getvalue()


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=TestClient(app)
        with db() as c:c.execute('INSERT INTO users(username,password_hash,is_admin) VALUES(?,?,1)',('admin',hash_password('secure password 123')))
        assert cls.client.post('/api/auth/login',json={'username':'admin','password':'secure password 123'}).status_code==200
        cls.headers={'X-Logistics-Request':'1'}

    def call(self,path,body):
        r=self.client.post('/api/'+path,json=body,headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def test_auth_and_inventory_transition(self):
        self.assertEqual(TestClient(app).get('/api/dashboard').status_code,401)
        self.call('items',{'code':'CTND-200','pcs_per_box':250,'boxes_per_pallet':12})
        b=self.call('batches',{'item_code':'CTND-200','batch_no':'B1','quantity':1000})['id']
        p=self.call('pos',{'number':'4300007810','kind':'tender'})['id']
        line=self.call(f'pos/{p}/lines',{'line_no':'0010','item_code':'CTND-200','quantity':800,'due_date':'2027-01-01'})['id']
        inv=self.call('invoices',{'number':'T0001','po_id':p,'lines':[{'po_line_id':line,'batch_id':b,'quantity':500}]})['id']
        stock=self.client.get('/api/dashboard').json()['stock'][0]
        self.assertEqual((stock['physical'],stock['booked'],stock['free']),(1000,500,500))
        for status in ('dispatched','delivered','gr_issued'):
            r=self.client.patch(f'/api/invoices/{inv}/status',json={'status':status,'confirmed':True},headers=self.headers)
            self.assertEqual(r.status_code,200,r.text)
        stock=self.client.get('/api/dashboard').json()['stock'][0]
        self.assertEqual((stock['physical'],stock['booked'],stock['free']),(500,0,500))
        self.call(f'invoices/{inv}/returns',{'batch_id':b,'quantity':200,'confirmed':True})
        self.assertEqual(self.client.get('/api/dashboard').json()['stock'][0]['physical'],700)

    def test_po_journey_uses_linked_documents_without_equating_delivery_note_to_gr(self):
        po=self.call('pos',{'number':'3001335983','kind':'marketplace'})['id']
        self.call(f'pos/{po}/lines',{'line_no':'0010','item_code':'CTND-200','quantity':2200,'due_date':'2027-01-01'})
        with db() as c:
            c.execute('INSERT INTO po_documents(po_id,filename,stored_name,document_type) VALUES(?,?,?,?)',(po,'delivery-note.pdf',f'test-delivery-{po}.pdf','Delivery Note'))
        journey=self.client.get(f'/api/po-workflow/{po}').json()
        self.assertEqual((journey['ordered'],journey['remaining']),(2200,2200))
        self.assertTrue(journey['has_delivery_note'])
        self.assertFalse(journey['has_gr'])
        self.assertTrue(journey['has_rcv'])
        self.assertTrue(journey['partial_receipt_evidence'])
        self.assertEqual(journey['status'],'Partial RCV documented')
        self.assertFalse(journey['steps'][2]['done'])
        with db() as c:
            c.execute('INSERT INTO po_documents(po_id,filename,stored_name,document_type) VALUES(?,?,?,?)',(po,'goods-receipt.pdf',f'test-gr-{po}.pdf','GR'))
        journey=self.client.get(f'/api/po-workflow/{po}').json()
        self.assertTrue(journey['has_gr'])
        self.assertIsNone(journey['next_document'])

    def test_admin_can_set_tender_stages_without_changing_marketplace_stages(self):
        before=self.client.get('/api/workflow-stages/marketplace').json()['stages']
        stages=[{'key':'PO','label':'Purchase order'},{'key':'ASN','label':'ASN ready'},
                {'key':'custom-quality','label':'Quality check'},{'key':'GR','label':'Goods receipt'}]
        changed=self.client.put('/api/workflow-stages/tender',json={'stages':stages},headers=self.headers)
        self.assertEqual(changed.status_code,200,changed.text)
        self.assertEqual(self.client.get('/api/workflow-stages/tender').json()['stages'],stages)
        self.assertEqual(self.client.get('/api/workflow-stages/marketplace').json()['stages'],before)
        po=self.call('pos',{'number':'4600111222','kind':'tender'})['id']
        self.assertFalse(next(s for s in self.client.get(f'/api/po-workflow/{po}').json()['steps'] if s['key']=='custom-quality')['done'])
        marked=self.client.put(f'/api/po-workflow/{po}/stages/custom-quality',json={'done':True},headers=self.headers)
        self.assertEqual(marked.status_code,200,marked.text)
        self.assertTrue(next(s for s in self.client.get(f'/api/po-workflow/{po}').json()['steps'] if s['key']=='custom-quality')['done'])

    def test_nupco_change_table_identifies_deleted_line(self):
        from pdf_extract import amendment_changes
        first='''Following changes are done in PO:
                      New Line                        Price                         Material Code       Delivery Date.   Delivery Address
      Item#                        Line Deleted                    Qty Changed
      00010                             Yes
'''
        self.assertEqual(amendment_changes(first),[{'line_no':'0010','change':'Line Deleted'}])

    def test_masterlist_continuation_and_sial_value(self):
        master=workbook({'Tender':[['PO Number','Item Code','Qty','Due Date','Delivery Address','Total Value'],['4600999999','RIM-70',200,'01.12.2026','Riyadh',100]],'Marketplace':[['PO Number','Item Code','Qty','Due Date','Delivery Address','Total Value'],['3001999999','RIMZP-45',100,'01.12.2026','Dammam',300],[None,'RIMZP-50',100,'15.12.2026','Dammam',300]]})
        r=self.client.post('/api/import/masterlist/preview',files={'file':('master.xlsx',master)},headers=self.headers)
        self.assertEqual((r.json()['rows'],r.json()['distinct_pos'],r.json()['error_count']),(3,2,0))
        r=self.client.post('/api/import/masterlist/apply',files={'file':('master.xlsx',master)},headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        r=self.client.post('/api/import/masterlist/apply',files={'file':('master.xlsx',master)},headers=self.headers)
        self.assertTrue(r.json()['already_imported'])
        sial=workbook({'Tender':[['heading']]*8+[['4600999999',120,'','','','','Outstanding','','','']], 'Marketplace':[['heading']]*8+[['3001999999',400,'','','','','Outstanding','','','']], 'Outstanding':[['heading']]*8})
        r=self.client.post('/api/import/sial/apply',files={'file':('sial.xlsx',sial)},headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        with db() as c:
            po=c.execute("SELECT value FROM pos WHERE number='3001999999'").fetchone()
            lines=c.execute("SELECT COUNT(*) n FROM po_lines WHERE po_id=(SELECT id FROM pos WHERE number='3001999999')").fetchone()
            self.assertEqual(po['value'],400)
            self.assertEqual(lines['n'],2)
            packs={r['code']:r['boxes_per_pallet'] for r in c.execute("SELECT code,boxes_per_pallet FROM items WHERE code IN ('RIM-70','RIMZP-45','RIMZP-50')")}
            self.assertEqual(packs,{'RIM-70':9,'RIMZP-45':14,'RIMZP-50':14})

    def test_operational_status_and_primary_admin_protection(self):
        p=self.call('pos',{'number':'3001888888','kind':'marketplace'})['id']
        r=self.client.post(f'/api/pos/{p}/operational-status',data={'status':'gr_issued','confirmed':'true'},headers=self.headers)
        self.assertEqual(r.status_code,400)
        r=self.client.post(f'/api/pos/{p}/operational-status',data={'status':'asn_booked','confirmed':'true','asn_number':'ASN-42','asn_date':'2026-11-24'},headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        r=self.client.patch(f'/api/pos/{p}/marketplace-stage',json={'status':'rcv_returned','confirmed':True},headers=self.headers)
        self.assertEqual(r.status_code,400)
        r=self.client.patch(f'/api/pos/{p}/marketplace-stage',json={'status':'rcv_returned','reason':'Wrong delivery address','confirmed':True},headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        helper=self.call('auth/users',{'username':'helper','password':'temporary helper password','is_admin':True})['id']
        other=TestClient(app)
        self.assertEqual(other.post('/api/auth/login',json={'username':'helper','password':'temporary helper password'}).status_code,200)
        r=other.patch('/api/auth/users/1',json={'password':'cannot change owner password'},headers=self.headers)
        self.assertEqual(r.status_code,403)
        self.assertNotEqual(helper,1)

    def test_regional_balance_excludes_unlisted_items_and_keeps_old_invoice(self):
        self.assertEqual(regional_item_quantities('RIM 75,65','1000.8'),[('RIM-75',1000),('RIM-65',800)])
        self.call('items',{'code':'RIM-65','pcs_per_box':200,'boxes_per_pallet':9})
        self.call('items',{'code':'RIM-75','pcs_per_box':200,'boxes_per_pallet':9})
        po=self.call('pos',{'number':'4600999988','kind':'tender'})['id']
        self.call(f'pos/{po}/lines',{'line_no':'0010','item_code':'RIM-65','quantity':800,'due_date':'2027-01-01'})
        self.call(f'pos/{po}/lines',{'line_no':'0020','item_code':'RIM-75','quantity':1000,'due_date':'2027-01-01'})
        with db() as c:
            c.execute('INSERT INTO po_remaining_snapshot(po_id,item_code,remaining_qty,source_name) VALUES(?,?,?,?)',(po,'RIM-75',300,'due_region:test'))
            c.execute('INSERT INTO regional_po_rows(source_name,sheet,row_number,po_number,region,invoice_reference) VALUES(?,?,?,?,?,?)',('due_region:test','RUH',1,'4600999988','Riyadh','N0120'))
        record=next(p for p in self.client.get('/api/dashboard').json()['pos'] if p['id']==po)
        self.assertEqual(record['remaining_qty'],300)
        self.assertEqual(self.client.get('/api/invoices/next-number',params={'po_id':po}).json()['next_number'],'N0120')

    def test_starting_stock_import_is_idempotent(self):
        content=workbook({'Stock':[['Item Code','Batch No','Quantity','Manufacturing Date','Expiry Date'],['RIB-35','LOT-1',600,'01.01.2026','01.01.2029']]})
        r=self.client.post('/api/inventory/starting-preview',files={'file':('stock.xlsx',content)},headers=self.headers)
        self.assertEqual((r.status_code,r.json()['rows'],r.json()['error_count']),(200,1,0))
        fingerprint=r.json()['fingerprint']
        for expected in (False,True):
            r=self.client.post('/api/inventory/starting-apply',data={'fingerprint':fingerprint},files={'file':('stock.xlsx',content)},headers=self.headers)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()['already_imported'],expected)
        with db() as c:self.assertEqual(c.execute("SELECT quantity FROM batches WHERE batch_no='LOT-1'").fetchone()[0],600)


if __name__=='__main__':unittest.main()
