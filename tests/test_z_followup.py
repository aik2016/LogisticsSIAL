import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from datetime import timedelta
from openpyxl import load_workbook
from fastapi.testclient import TestClient

os.environ.setdefault("LOGISTICS_DB", tempfile.mktemp(suffix=".db"))
from app import app, db, business_today
from auth import hash_password


class FollowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, headers={"X-Logistics-Request": "1"})
        with db() as c:
            c.execute(
                "INSERT INTO users(username,password_hash,is_admin) VALUES('follow-test',?,1)",
                (hash_password("example-password"),),
            )
            cls.po = c.execute(
                "INSERT INTO pos(number,kind,added_from_pdf,region) VALUES('4600999763','tender',1,'West')"
            ).lastrowid
            for n in (1, 2):
                sku = "RIM-" + str(800 + n)
                c.execute("INSERT INTO items(code) VALUES(?)", (sku,))
                bid = c.execute(
                    "INSERT INTO batches(item_code,batch_no,expiry_date,quantity) VALUES(?,?,'2031-04-24',100)",
                    (sku, f"B{n}"),
                ).lastrowid
                lid = c.execute(
                    "INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(?,?,?,?,?)",
                    (cls.po, str(n), sku, 200, (business_today() + timedelta(days=2)).isoformat()),
                ).lastrowid
                c.executemany("INSERT INTO location VALUES(?,?,'WH')", [("batch", bid), ("line", lid)])
        cls.client.post(
            "/api/auth/login", json={"username": "follow-test", "password": "example-password"}
        ).raise_for_status()

    def post(self, path, v):
        r = self.client.post("/api/" + path, json=v)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def preview(self, n=1, days=-2):
        d = (business_today() + timedelta(days=days)).strftime("%d-%m-%Y")
        text = f"""ASN ID: 5060-123456-00000{n}
Status: Approved
PO Number: 4600999763
Invoice Number: T-INV-2026-0000{n}
Ship To: Madinah
Warehouse: WH
Delivery Date: {d}
RIM-80{n}
0000{n} x x x 01-02-2027 200 60 140
B{n} 60 25-04-2026 24-04-2031 EA 100%"""
        with patch("followup.extract_text", return_value=text):
            return self.client.post(
                "/api/follow/read", files={"file": ("sample.pdf", b"%PDF-" + text.encode())}
            ).json()

    def inspect(self, v, confirm=""):
        return self.post("follow/check/" + str(v["id"]) + "?confirm=" + confirm, v)

    def overview(self):
        return self.client.get("/api/follow/overview").json()

    def test_approval_gate(self):
        with patch("followup.extract_text", return_value="ASN ID: 001-001-001\nStatus: Creation Pending"):
            draft = self.client.post("/api/follow/read", files={"file": ("pending.pdf", b"%PDF-pending")}).json()
        draft["status"] = "Approved"
        self.assertIn("approvalMissing", self.inspect(draft)["issues"])
        history = self.client.get("/api/follow/inbox?q=pending.pdf").json()
        self.assertEqual(history["records"][0]["id"], draft["id"])
        self.assertFalse(history["records"][0]["saved"])

    def test_book(self):
        v = self.preview()
        self.assertEqual(self.inspect(v)["kind"], "partial")
        self.assertTrue(self.inspect(v)["automatic"])
        iid = self.inspect(v, "automatic")["saved"]
        self.assertEqual(self.inspect(self.preview())["kind"], "duplicate")
        change = self.preview(days=-1)
        result = self.inspect(change)
        self.assertEqual(result["kind"], "rescheduled")
        self.assertEqual(self.inspect(dict(change, previous=result["previous"]), "rescheduled")["saved"], iid)
        other = self.preview(2)
        self.inspect(other, "partial")
        s = [s for s in self.overview()["shipments"] if s["po_id"] == self.po]
        self.assertEqual(len(s), 2)
        self.assertEqual({x["lots"][0]["sku"] for x in s}, {"RIM-801", "RIM-802"})
        first = next(x for x in s if x["id"] == iid)
        self.assertEqual(len(first["history"]), 2)
        self.assertEqual(first["state"], "overdue")
        self.assertEqual(first["lots"][0]["need"], 140)
        proof = dict(
            received=business_today().isoformat(),
            note="Proof 3",
            previous=60,
            amounts={str(first["lots"][0]["id"]): 20},
        )
        self.post("follow/receive/" + str(iid), proof)
        self.assertEqual(self.client.post("/api/follow/receive/" + str(iid), json=proof).status_code, 409)
        part = next(x for x in self.overview()["shipments"] if x["id"] == iid)
        self.assertEqual(part["parts"][0]["lots"][0]["qty"], 20)
        self.assertEqual(part["lots"][0]["qty"], 40)
        self.assertEqual(part["lots"][0]["need"], 140)
        self.assertEqual(part["state"], "overdue")
        with db() as c:
            for digest, text in [("po-only", "4600999763"), ("specific", first["asn"])]:
                doc = c.execute(
                    "INSERT INTO po_documents(po_id,filename,stored_name,sha256,document_type) VALUES(?,?,?,?, 'GR')",
                    (self.po, digest, digest, digest),
                ).lastrowid
                c.execute(
                    "INSERT INTO upload_reviews(actor_id,filename,sha256,content,extracted,kind,po_id,state) VALUES(1,?,?,?,?,'GR',?,'completed')",
                    (digest, digest, b"pdf", text, self.po),
                )
        matched = next(x for x in self.overview()["shipments"] if x["id"] == iid)
        self.assertEqual([x["id"] for x in matched["gr"]], [doc])
        self.post("follow/receive/" + str(iid), dict(received=business_today().isoformat(), gr=doc))
        self.assertTrue(
            any(
                x["partial"] and x["state"] == "received"
                for x in self.overview()["shipments"]
                if x["id"] == iid
            )
        )

        revision = self.preview(2, days=4)
        revision["warehouse"] = ""
        lot = revision["lots"][0]
        self.assertEqual(lot["manufactured"], "2026-04-25")
        lot["qty"] = 101
        self.assertIn("stock", self.inspect(revision)["issues"])
        lot["qty"] = 90
        result = self.inspect(revision)
        self.assertEqual(result["kind"], "revision")
        self.assertEqual(result["warehouse"], "Sial")
        revision.update(previous=result["previous"], version=result["version"])
        saved = self.inspect(revision, "revision")["saved"]
        revised = next(x for x in self.overview()["shipments"] if x["id"] == saved)
        self.assertEqual(len(revised["history"]), 2)
        self.assertEqual(revised["lots"][0]["need"], 110)
        self.assertEqual(self.inspect(self.preview(2))["kind"], "duplicate")

    def test_date_reversal(self):
        text = """ASN ID: 5060-123456-000003
Status: Approved
PO Number: 4600999763
Invoice Number: TEST-03
Ship To: Madinah
Delivery Date: 14-12-2026
RIM-802
00002 x x x 01-02-2027 200 0 200
B3 10 10-01-2025 09-01-2030 EA 100%"""
        with db() as c:
            bid = c.execute(
                "INSERT INTO batches(item_code,batch_no,mfg_date,expiry_date,quantity) VALUES('RIM-802','B3','2025-10-01','2030-09-01',20)"
            ).lastrowid
        with patch("followup.extract_text", return_value=text):
            v = self.client.post(
                "/api/follow/read", files={"file": ("test.pdf", b"%PDF-" + text.encode())}
            ).json()
        result = self.inspect(v)
        self.assertEqual(result["kind"], "review")
        self.assertTrue(result["checks"][0]["swapped"])
        path = "follow/stock/date-review/" + str(v["id"])
        data = dict(batch_id=bid, before=["2025-10-01", "2030-09-01"], after=["2025-01-10", "2030-01-09"])
        self.post(path, data)
        self.assertEqual(self.client.post("/api/" + path, json=data).status_code, 409)
        self.assertEqual(self.inspect(v)["kind"], "partial")
        with db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM batch_date_review WHERE batch_id=?", (bid,)).fetchone()[0], 1
            )

    def test_anniversary(self):
        from followup import valid_pair

        self.assertTrue(valid_pair("2026-07-13", "2031-07-12"))
        self.assertTrue(valid_pair("2025-01-01", "2029-12-31"))
        self.assertTrue(valid_pair("2023-03-01", "2028-02-29"))
        self.assertFalse(valid_pair("2026-07-13", "2031-12-07"))

        self.assertTrue(valid_pair("2024-02-29", "2029-02-27"))
        self.assertFalse(valid_pair("2026-07-13", "2030-07-12"))
        self.assertFalse(valid_pair("2026-07-13", "2032-07-12"))

    def test_shelf_life_blocks_approval(self):
        v = self.preview(days=1)
        v["lots"][0]["manufactured"] = "2025-04-25"
        self.assertIn("anniversary", self.inspect(v)["issues"])
        v["lots"][0]["manufactured"] = ""
        self.assertIn("manufactured", self.inspect(v)["issues"])

    def test_expiry(self):
        v = self.preview(days=1)
        v["lots"][0]["expiry"] = "2031-04-25"
        self.assertIn("expiry", self.inspect(v)["issues"])

    def test_incoming(self):
        p = "follow/stock/inbound"
        key = self.post(
            p,
            dict(
                origin="Poland",
                sku="RIM-801",
                warehouse="WH",
                qty=100,
                state="awaiting",
                source="supplier",
                day="",
            ),
        )["id"]
        risk = lambda: next(x for x in self.overview()["risk"] if x["item_code"] == "RIM-801")
        self.assertEqual(risk()["gap"], 100)
        self.post(
            p,
            dict(
                id=key,
                state="estimated",
                source="supplier",
                day=(business_today() + timedelta(days=3)).isoformat(),
            ),
        )
        self.assertEqual(risk()["state"], "late")
        self.assertEqual(risk()["gap"], 100)
        self.post(p, dict(id=key, batch="B1", qty=20, previous=0))
        self.assertEqual(risk()["gap"], 80)
        self.assertEqual(risk()["state"], "late")

    def test_exports(self):
        for path in ["export/masterlist.xlsx", "reports/workbook.xlsx"]:
            workbook = load_workbook(io.BytesIO(self.client.get("/api/" + path).content))
            sheet = "Tender" if "masterlist" in path else "Due and Region"
            self.assertTrue(any("4600999763" in row for row in workbook[sheet].values))

    def test_compact_summary(self):
        from followup import documents

        docs = documents("""ASN Delivery Summary – MOH Madinah
5060-261212-639540 4600175724 14.12.2026 RIM-75 2,200 262607007E T-INV-2026-00020
5060-261212-639541 4600175724 14.12.2026 RIM-65 1,200 262509036E N0159
5060-261212-639543 4600196306 16.12.2026 CTND-200 20,000 122509090E NP165
5060-261212-639546 4600196306 14.12.2026 RIB-50 200 262501032E T-INV-2026-00021
5060-261212-639546 4600196306 14.12.2026 RIB-35 400 262501033E T-INV-2026-00021""")
        self.assertEqual(len(docs), 4)
        self.assertEqual(docs[0]["destination"], "MOH Madinah")
        self.assertEqual(docs[2]["lots"][0]["qty"], 20000)
        self.assertEqual([x["qty"] for x in docs[-1]["lots"]], [200, 400])
        self.assertEqual(docs[0]["lots"][0]["expiry"], "")

    def test_permissions(self):
        with db() as c:
            c.execute(
                "INSERT INTO users(username,password_hash,permissions) VALUES('follow-view',?,'pos_view')",
                (hash_password("example-password"),),
            )
        client = TestClient(app, headers={"X-Logistics-Request": "1"})
        client.post(
            "/api/auth/login", json={"username": "follow-view", "password": "example-password"}
        ).raise_for_status()
        self.assertEqual(client.get("/api/follow/overview").json()["batches"], [])
        for path in ["follow/read", "follow/stock/location", "follow/receive/1"]:
            self.assertEqual(client.post("/api/" + path).status_code, 403)
