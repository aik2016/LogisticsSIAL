import sqlite3
import unittest

from batch_dates import correction, repair_inventory


class InventoryDates(unittest.TestCase):
    def test_reversals(self):
        self.assertEqual(correction("2026-07-13", "2031-12-07"), ("2026-07-13", "2031-07-12"))
        self.assertEqual(correction("2025-10-01", "2030-09-01"), ("2025-01-10", "2030-01-09"))
        self.assertEqual(correction("2025-10-01", "2030-01-09"), ("2025-01-10", "2030-01-09"))
        self.assertIsNone(correction(None, "2031-12-07"))
        self.assertIsNone(correction("2026-07-13", "2032-12-07"))
        self.assertIsNone(correction("2026-07-13", "2031-07-12"))

    def test_audit_and_repeat_scan(self):
        c = sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        c.executescript("""
            CREATE TABLE batches(id, mfg_date, expiry_date, quantity);
            CREATE TABLE batch_date_review(batch_id, actor, before_dates, after_dates);
            INSERT INTO batches VALUES(1,'2026-07-13','2031-12-07',2200),(2,'2025-10-01','2030-09-01',200);
        """)
        repair_inventory(c, 1)
        self.assertEqual(c.execute("SELECT count(*) FROM batch_date_review").fetchone()[0], 1)
        repair_inventory(c)
        repair_inventory(c)
        self.assertEqual(c.execute("SELECT count(*) FROM batch_date_review").fetchone()[0], 2)
        self.assertEqual(c.execute("SELECT * FROM batches ORDER BY id").fetchall(), [
            (1, "2026-07-13", "2031-07-12", 2200), (2, "2025-01-10", "2030-01-09", 200)
        ])
