import os
import tempfile
import unittest
from fastapi import HTTPException
os.environ.setdefault('LOGISTICS_DB',tempfile.mktemp())
import app
from goods_receipt import parse, reconcile
from po_workflow import workflow

TEXT="""5002000011
Page 1 of 1
Posting date PO No.
2025-01-01 4600123456
Plant Info Supplier Ref.
MOH Riyadh T-INV-2025-00011
Storage.Loc. Info WMS Ref.
A-777777-666666
Trade Item No. Qty UOM
1 10 1234567891234 100 EA 1.00 100 ABC 2030-10-20
RIM-75
2 20 20041 Delivery Charges 1 AU 0.000 0
"""


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        ctx=app.db()
        self.c=c=ctx.__enter__()
        self.addCleanup(ctx.__exit__,None,None,None)
        c.execute('BEGIN')
        self.addCleanup(c.rollback)
        self.g=parse(TEXT)
        c.execute("INSERT OR IGNORE INTO items(code) VALUES('RIM-75')")
        self.bid=c.execute("INSERT INTO batches(item_code,batch_no,quantity,expiry_date) VALUES('RIM-75','ABC',300,'2030-10-20')").lastrowid
        self.pid=c.execute("INSERT INTO pos(number,kind) VALUES('4600123456','tender')").lastrowid
        self.po=c.execute('SELECT * FROM pos WHERE id=?',(self.pid,)).fetchone()
        self.line=c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(?,'00010','RIM-75',200,'2026-01-01')",(self.pid,)).lastrowid
        self.doc=c.execute("INSERT INTO po_documents(po_id,filename,stored_name,document_type) VALUES(?,'sample.pdf','sample.pdf','GR')",(self.pid,)).lastrowid

    def book(self,q):
        return app.reserve_invoice(app.Invoice(number=self.g['invoice'],po_id=self.pid,lines=[
            dict(po_line_id=self.line,batch_id=self.bid,quantity=q)]),self.c,reviewed_asn=True)['id']

    def apply(self):
        reconcile(self.c,self.g,self.po,self.doc,'tester')
        self.assertEqual(self.c.execute('SELECT quantity FROM batches WHERE id=?',(self.bid,)).fetchone()[0],200)
        self.assertEqual(workflow(self.c,self.pid)['remaining'],100)

    def test_direct_and_duplicate(self):
        self.assertEqual(self.g['invoice'],'T-INV-2025-00011')
        self.assertEqual(len(self.g['items']),1)
        self.apply()
        with self.assertRaises(HTTPException):
            reconcile(self.c,self.g,self.po,self.doc+1,'tester')

    def test_partial_booking(self):
        self.book(200)
        self.apply()
        self.assertEqual(workflow(self.c,self.pid)['booked'],100)

    def test_previously_delivered(self):
        iid=self.book(100)
        app.transition_invoice(self.c,iid,app.Status(status='delivered',confirmed=True))
        self.apply()
        self.assertEqual(self.c.execute('SELECT status FROM invoices WHERE id=?',(iid,)).fetchone()[0],'gr_issued')

    def test_mismatch(self):
        self.g['items'][0]['expiry']='2030-10-21'
        with self.assertRaises(HTTPException):
            reconcile(self.c,self.g,self.po,self.doc,'tester')
        self.assertIsNone(parse(TEXT.replace('T-INV-2025-00011','')))
        self.assertIsNone(parse(TEXT.replace('1 of 1','1 of 2')))

    def test_numeric_gr_matches_existing_e_booking(self):
        self.c.execute("UPDATE batches SET batch_no='262607007E' WHERE id=?", (self.bid,))
        self.g['items'][0]['batch']='262607007'
        self.book(100)
        self.apply()
        self.assertEqual(self.g['items'][0]['batch'],'262607007')
        self.assertEqual(workflow(self.c,self.pid)['booked'],0)

    def test_exact_lot_wins_and_expiry_is_checked(self):
        self.c.execute("UPDATE batches SET batch_no='262607007E' WHERE id=?", (self.bid,))
        self.g['items'][0]['batch']='262607007'
        self.c.execute("INSERT INTO batches(item_code,batch_no,quantity,expiry_date) VALUES('RIM-75','262607007',300,'2031-10-20')")
        with self.assertRaises(HTTPException) as error:
            reconcile(self.c,self.g,self.po,self.doc,'tester')
        self.assertEqual(error.exception.detail['problem'],'expiry_conflict')

    def test_other_suffix_is_only_a_suggestion(self):
        self.c.execute("UPDATE batches SET batch_no='262607007B' WHERE id=?", (self.bid,))
        self.g['items'][0]['batch']='262607007'
        with self.assertRaises(HTTPException) as error:
            reconcile(self.c,self.g,self.po,self.doc,'tester')
        self.assertEqual(error.exception.detail['problem'],'missing_batch')
        self.assertEqual(error.exception.detail['similar'],['262607007B'])
        self.assertFalse(self.c.execute('SELECT 1 FROM gr_postings WHERE document=?',(self.doc,)).fetchone())

    def test_expiry_conflict_and_retry(self):
        self.c.execute("UPDATE batches SET expiry_date='2030-10-21' WHERE id=?", (self.bid,))
        with self.assertRaises(HTTPException) as error:
            reconcile(self.c,self.g,self.po,self.doc,'tester')
        self.assertEqual(error.exception.detail['inventory'],'2030-10-21')
        self.assertEqual(error.exception.detail['expiry'],'2030-10-20')
        self.c.execute("UPDATE batches SET expiry_date='20.10.2030' WHERE id=?", (self.bid,))
        self.apply()

    def test_receipt_after_balance_correction(self):
        self.book(100)
        self.c.execute("""INSERT INTO open_qty_history(po_id,line_id,sku,previous,target,baseline,reason,actor)
                          VALUES(?,?,'RIM-75',200,150,150,'verified','test')""",(self.pid,self.line))
        self.assertEqual(workflow(self.c,self.pid)['remaining'],150)
        reconcile(self.c,self.g,self.po,self.doc,'tester')
        result=workflow(self.c,self.pid)
        self.assertEqual((result['remaining'],result['delivered'],result['booked']),(50,100,0))
        self.c.execute("UPDATE po_lines SET quantity=300 WHERE id=?",(self.line,))
        self.assertEqual(workflow(self.c,self.pid)['remaining'],200)
        self.assertEqual(self.c.execute('SELECT active FROM open_qty_history WHERE line_id=?',(self.line,)).fetchone()[0],0)
