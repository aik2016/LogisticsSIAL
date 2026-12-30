"""Shipment appointments use the existing invoice and its reservation for their whole lifetime."""

import json, re, hashlib, secrets
from collections import defaultdict
from batch_dates import day, valid_pair
from system_settings import allowed, primary, settings
from starlette.concurrency import run_in_threadpool
from fastapi import Request, UploadFile, HTTPException, Response
from app import (
    app,
    db,
    rows,
    business_today,
    outstanding_by_line,
    Invoice,
    reserve_invoice,
    transition_invoice,
    Status,
)
from booking_documents import PENDING_STATUSES, read_asn, field, status_key, status_issue
from intake import extract_text

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS asn_file(digest TEXT PRIMARY KEY,original BLOB);
    CREATE TABLE IF NOT EXISTS appointment(id INTEGER PRIMARY KEY,invoice INTEGER REFERENCES invoices(id),
      filename TEXT,digest TEXT REFERENCES asn_file(digest),payload TEXT,sequence INTEGER,actor TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX IF NOT EXISTS appointment_invoice ON appointment(invoice);
    CREATE TABLE IF NOT EXISTS receipt_note(invoice INTEGER PRIMARY KEY REFERENCES invoices(id),actor TEXT,note TEXT,received TEXT);
    CREATE TABLE IF NOT EXISTS receipt_part(invoice INTEGER PRIMARY KEY REFERENCES invoices(id),parent INTEGER REFERENCES invoices(id));
    CREATE TABLE IF NOT EXISTS receipt_gr(invoice INTEGER PRIMARY KEY REFERENCES invoices(id), document INTEGER UNIQUE REFERENCES po_documents(id));
    CREATE TABLE IF NOT EXISTS asn_stock_adjustment(
        id INTEGER PRIMARY KEY, appointment INTEGER REFERENCES appointment(id),sku TEXT,batch TEXT,
        quantity INTEGER,actor TEXT,asn TEXT,po TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,
        reconciled TEXT,review TEXT,UNIQUE(appointment,sku,batch));
    CREATE TABLE IF NOT EXISTS batch_date_review(appointment_id INTEGER, batch_id INTEGER, actor TEXT, reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP, before_dates TEXT, after_dates TEXT);
    CREATE TABLE IF NOT EXISTS location(kind TEXT,entity INTEGER,warehouse TEXT,PRIMARY KEY(kind,entity));
    CREATE TABLE IF NOT EXISTS inbound(id INTEGER PRIMARY KEY,origin TEXT,warehouse TEXT,sku TEXT REFERENCES items(code),qty INTEGER,received INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS eta(id INTEGER PRIMARY KEY,inbound_id INTEGER REFERENCES inbound(id),day TEXT,state TEXT,source TEXT,actor TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS arrival(id INTEGER PRIMARY KEY,inbound_id INTEGER REFERENCES inbound(id),batch INTEGER REFERENCES batches(id),qty INTEGER,actor TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    """)

    c.execute("CREATE TABLE IF NOT EXISTS rejected_asn(id INTEGER PRIMARY KEY REFERENCES appointment(id), actor TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP)")


def conflicts(source):
    # Earlier imports flagged Approval Pending as a conflict. Preserve the
    # uploaded payload and continue enforcing any other conflicting fields.
    items = source.get("conflicts", [])
    if status_key(source) in PENDING_STATUSES:
        return [x for x in items if x.casefold() != "status " + source["status"].casefold()]
    return items


def require_action(c, request, action):
    if not allowed(c, request.state.user, action):
        raise HTTPException(403, "Forbidden")


@app.post("/api/follow/reject/{key}")
def reject_asn(key:int,request:Request):
    actor=access(request,"invoice_edit")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_action(c, request, "reject")
        check(c.execute("""INSERT OR IGNORE INTO rejected_asn(id,actor)
            SELECT id,actor FROM appointment WHERE id=? AND actor=? AND invoice IS NULL""",(key,actor)).rowcount,"conflict")
    return {"ok":True}


def can_correct(x, b, years):
    return (b.get("id") is not None and valid_pair(x.get("manufactured"), x.get("expiry"), years)
            and not valid_pair(b.get("mfg_date"), b.get("expiry_date"), years))


def source_dates(source, batch, config):
    """Only correct inventory from one unambiguous date pair on the original ASN."""
    if not batch or conflicts(source) or status_issue(source, config):
        return None
    pairs = {(x.get("manufactured"), x.get("expiry")) for x in source.get("lots", [])
             if x.get("sku") == batch["item_code"] and x.get("batch") == batch["batch_no"]}
    if len(pairs) != 1:
        return None
    mfg, expiry = pairs.pop()
    if can_correct({"manufactured": mfg, "expiry": expiry}, batch, config["shelfYears"]):
        return [mfg, expiry]


def check(ok, reason="review"):
    if not ok:
        raise HTTPException(409, reason)


def access(request, *rights):
    u = request.state.user
    if not u["is_admin"] and not set(u["permissions"].split(",")).intersection(rights):
        raise HTTPException(403, "Forbidden")
    return u["username"]


def documents(text):
    """Group repeated SKU rows by ASN, never by purchase order alone."""
    summary = re.findall(
        r"(?m)^\s*(\d+-\d+-\d+)\s+(\d{10})\s+(\d{2}\.\d{2}\.\d{4})\s+(\S+)\s+([\d,]+)\s+(\S+)\s+(\S+)\s*$",
        text,
    )
    if not summary:
        return [extract(text)]
    groups = {}
    destination = re.search(r"(?im)^\s*ASN Delivery Summary[ \t]*[-–—][ \t]*(.+)$", text)
    for a, p, d, sku, q, b, i in summary:
        v = groups.setdefault(
            a,
            dict(
                asn=a,
                po=p,
                delivery=day(d),
                invoice=i,
                supply="",
                warehouse="",
                destination=destination[1].strip() if destination else "",
                lots=[],
                conflicts=[],
            ),
        )
        for k, value in [("po", p), ("delivery", day(d)), ("invoice", i)]:
            if v[k] != value:
                v[k] = ""
                v["conflicts"].append(k)
        v["lots"].append(dict(line="", sku=sku, batch=b, qty=int(q.replace(",", "")), expiry=""))
    return list(groups.values())


def extract(text):
    r = read_asn(text)
    out = {k: r[k] for k in ("asn", "po", "invoice", "destination")}
    out.update(
        delivery=day(r["delivery"]),
        supply=day(field(text, "Supply Date")),
        warehouse=field(text, "Warehouse"),
        lots=[],
        conflicts=[],
    )
    out["status"] = r["status"]
    if r.get("conflicting_statuses"):
        out["conflicting_statuses"] = True
    out["created"] = r.get("created", "")
    statuses = {m.strip().casefold() for m in re.findall(r"(?im)^\s*Status[ \t]*:[ \t]*([^\n]+)", text)}
    out["auto_eligible"] = bool(
        statuses == {"approved"} and r["status"].casefold() == "approved"
        and len(set(re.findall(r"(?i)ASN ID\s*:\s*([\w-]+)", text))) == 1
        and r["lines"] and all(line["booked"] > 0 and
            sum(b["quantity"] for b in line["batches"]) == line["booked"] for line in r["lines"])
    )
    if r["status"] and status_key(r) not in PENDING_STATUSES | {"approved"}:
        out["conflicts"].append("Status " + r["status"])
    for label in (
        "ASN ID",
        "PO Number",
        "Invoice Number",
        "Delivery Date",
        "Ship To",
        "Warehouse",
        "Supply Date",
    ):
        vals = {field(line, label) for line in text.splitlines()} - {""}
        if label == "ASN ID":
            vals = {m.group() for val in vals if (m := re.search(r"\d+-\d+-\d+", val))}
        if len(vals) > 1:
            out["conflicts"].append(label)
    if not r["lines"] and any(field(text, k) for k in ("SKU", "Item Code", "Batch Number")):
        qty = field(text, r"(?:Quantity|Qty)").replace(",", "")
        out["lots"].append(
            dict(
                line=field(text, "PO Line"),
                sku=field(text, "SKU") or field(text, "Item Code"),
                qty=qty if qty.isdigit() else "",
                batch=field(text, "Batch Number"),
                expiry=day(field(text, "Expiry Date")),
                manufactured=day(field(text, "MFG Date") or field(text, "Manufacturing Date")),
            )
        )
    for line in r["lines"]:
        for b in line["batches"] or [{}]:
            if b and b.get("unit") != "EA":
                out["conflicts"].append("Unit")
            out["lots"].append(
                dict(
                    line=line["number"],
                    sku=line["item"],
                    batch=b.get("batch", ""),
                    qty=b.get("quantity", ""),
                    expiry=day(b.get("expires")),
                    manufactured=day(b.get("manufactured")),
                )
            )
    return out


@app.post("/api/follow/read")
async def read(file: UploadFile, request: Request):
    content = await file.read(16000001)
    check(0 < len(content) <= 16000000 and content.startswith(b"%PDF-"), "pdf")
    try:
        text=await run_in_threadpool(extract_text, content)
        from goods_receipt import parse
        if parse(text):return dict(receipt=True)
        parsed = documents(text)
    except (ValueError, RuntimeError, HTTPException):
        parsed = [extract("")]
    return stage_asns(parsed,content,file.filename,request)


def stage_asns(parsed,content,filename,request):
    check(len(parsed) <= 100, "pdf")
    result = []
    with db() as c:
        digest = hashlib.sha256(content).hexdigest()
        c.execute("INSERT OR IGNORE INTO asn_file VALUES(?,?)", (digest, content))
        for v in parsed:
            key = c.execute(
                "INSERT INTO appointment(filename,digest,actor,payload) VALUES(?,?,?,?)",
                (filename, digest, request.state.user["username"], json.dumps(v)),
            ).lastrowid
            result.append(dict(id=key, **v))
    return dict(**result[0], others=result[1:])


@app.get("/api/follow/file/{key}")
def original(key: int, request: Request):
    actor = access(request, "reports_view", "pos_view", "pos_edit", "invoice_edit")
    with db() as c:
        r = c.execute("SELECT * FROM appointment JOIN asn_file USING(digest) WHERE id=?", (key,)).fetchone()
        check(r and (r["invoice"] or actor == r["actor"]))
        return Response(
            r["original"], media_type="application/pdf", headers={"Cache-Control": "private, no-store"}
        )


def balances(c):
    lines = rows(
        c,
        """SELECT l.*,p.number,p.archived,p.status,w.warehouse,
      coalesce(sum(CASE WHEN i.status IN ('booked','dispatched') THEN il.quantity END),0) reserved,
      coalesce(sum(CASE WHEN i.status IN ('delivered','gr_issued','uploaded','paid') THEN il.quantity END),0) delivered_qty
      FROM po_lines l JOIN pos p ON p.id=l.po_id LEFT JOIN invoice_lines il ON il.po_line_id=l.id
      LEFT JOIN invoices i ON i.id=il.invoice_id LEFT JOIN location w ON w.kind='line' AND w.entity=l.id
      GROUP BY l.id ORDER BY l.due_date,l.id""",
    )
    left = outstanding_by_line(c, lines)
    for l in lines:
        l["remaining"] = left[l["id"]]
        l["need"] = max(0, l["remaining"] - l["reserved"])
    batches = rows(
        c,
        """SELECT b.*,w.warehouse,b.quantity-coalesce(sum(CASE WHEN i.status IN ('booked','dispatched') THEN il.quantity END),0) free
      FROM batches b LEFT JOIN invoice_lines il ON il.batch_id=b.id LEFT JOIN invoices i ON i.id=il.invoice_id
      LEFT JOIN location w ON w.kind='batch' AND w.entity=b.id GROUP BY b.id""",
    )
    return lines, batches


def signature(v):
    return sorted(
        (x["line"].lstrip("0"), x["sku"], x["batch"], x["expiry"], int(x["qty"])) for x in v["lots"]
    )


def reversal(lot, batch, years):
    m, e = lot.get("manufactured"), lot.get("expiry")
    if not valid_pair(m, e, years) or not batch.get("expiry_date"):
        return False
    changed = False
    for raw, expected in [(batch.get("mfg_date"), m), (batch["expiry_date"], e)]:
        if not raw or day(raw) == expected:
            continue
        if day(raw) != expected[:5] + expected[8:] + "-" + expected[5:7]:
            return False
        changed = True
    return changed and not valid_pair(batch.get("mfg_date"), batch["expiry_date"], years)


@app.post("/api/follow/stock/date-review/{key}")
def review_dates(key: int, v: dict, request: Request):
    actor = request.state.user["username"]
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        config = settings(c)
        require_action(c, request, "edit")
        if config["ownerDateFix"] and not primary(request.state.user):
            raise HTTPException(403, "Primary admin only")
        doc = c.execute(
            "SELECT payload FROM appointment WHERE id=? AND actor=? AND invoice IS NULL AND id NOT IN (SELECT id FROM rejected_asn)", (key, actor)
        ).fetchone()
        check(doc)
        batch = c.execute("SELECT * FROM batches WHERE id=?", (v.get("batch_id"),)).fetchone()
        check(batch, "batch")
        before = [batch["mfg_date"], batch["expiry_date"]]
        check(before == v.get("before"), "conflict")
        source = json.loads(doc["payload"])
        after = source_dates(source, dict(batch), config)
        check(after and after == v.get("after"), "conflict")
        c.execute(
            "INSERT INTO batch_date_review(appointment_id,batch_id,actor,before_dates,after_dates) VALUES(?,?,?,?,?)",
            (key, batch["id"], actor, json.dumps(before), json.dumps(after)),
        )
        c.execute("UPDATE batches SET mfg_date=?,expiry_date=? WHERE id=?", (*after, batch["id"]))
    return {"ok": True}


def fully_issued(c,line):
    return c.execute('''SELECT coalesce(sum(il.quantity),0)>=l.quantity-coalesce(l.cancelled_qty,0)
      AND count(il.id)>0 FROM po_lines l JOIN invoice_lines il ON il.po_line_id=l.id
      JOIN invoices i ON i.id=il.invoice_id WHERE l.id=? AND i.status IN ('gr_issued','uploaded','paid')''',(line,)).fetchone()[0]

def evaluate(c, v, doc):
    source = json.loads(doc["payload"])
    config = settings(c)
    errors = []
    for k in ("po", "asn", "invoice", "destination", "delivery", "lots"):
        if not v.get(k):
            errors.append(k)
    if (
        day(v.get("delivery")) != v.get("delivery")
        or not day(v.get("delivery"))
        or v.get("supply")
        and not day(v["supply"])
    ):
        errors.append("dates")
    if conflicts(source) and not v.get("verified"):
        errors.append("conflict")
    issue = status_issue(source, config)
    if issue:
        errors.append(issue)
    years = config["shelfYears"]
    lines, batches = balances(c)
    indexed = {(x["item_code"], x["batch_no"]): x for x in batches}
    stock = [indexed.get((x.get("sku"), x.get("batch"))) or {} for x in v["lots"]]
    v["warehouse"] = "Sial"
    v["checks"] = [
        dict(
            batch_id=b.get("id"),
            swapped=reversal(x, b, years),
            bad_asn=not valid_pair(x.get("manufactured") or b.get("mfg_date"),x.get("expiry"),years),
            fix_stock=source_dates(source,b,config) == [x.get("manufactured"), x.get("expiry")],
            date_conflict=valid_pair(b.get("mfg_date"),b.get("expiry_date"),years) and
                valid_pair(x.get("manufactured"),x.get("expiry"),years) and day(b.get("expiry_date"))!=x.get("expiry"),
            expiry=b.get("expiry_date"),
            manufactured=b.get("mfg_date"),
            free=b.get("free"),
        )
        for x, b in zip(v["lots"], stock)
    ]
    allocations = []
    used = defaultdict(int)
    demand = defaultdict(int)
    for x in v.get("lots", []):
        for k in ("sku", "batch", "expiry", "qty"):
            if not x.get(k):
                errors.append(k)
        if not re.fullmatch("[1-9][0-9]{0,8}", str(x.get("qty", ""))):
            errors.append("qty")
            continue
        match = [
            l
            for l in lines
            if l["number"] == v.get("po")
            and l["item_code"] == x.get("sku")
            and (not x.get("line") or l["line_no"].lstrip("0") == x["line"].lstrip("0"))
        ]
        if len(match) != 1:
            errors.append("line")
            continue
        l = match[0]
        if fully_issued(c,l['id']):
            errors.append('grFull')
            x['blocked']=True
            continue
        x["line"] = l["line_no"]
        b = next((b for b in batches if b["item_code"] == x["sku"] and b["batch_no"] == x.get("batch")), None)
        if not b:
            errors.append("batch")
            continue
        mfg = x.get("manufactured") or b["mfg_date"]
        if not mfg:
            errors.append("manufactured")
        elif x.get("expiry") and not valid_pair(mfg, x["expiry"], years):
            errors.append("anniversary")
        if (
            not day(x.get("expiry"))
            or day(b["expiry_date"]) != x["expiry"]
            or x["expiry"] < v.get("delivery", "")
        ):
            errors.append("expiry")
        if x.get("manufactured") and (
            not day(x["manufactured"])
            or (b["mfg_date"] and day(b["mfg_date"]) != x["manufactured"])
            or x["manufactured"] >= x["expiry"]
        ):
            errors.append("manufactured")
        q = int(x["qty"])
        used[b["id"]] += q
        demand[l["id"]] += q
        allocations.append(dict(batch_id=b["id"], po_line_id=l["id"], quantity=q))
    if len(set((x["po_line_id"], x["batch_id"]) for x in allocations)) != len(allocations):
        errors.append("conflict")
    if errors:
        return dict(kind="review", issues=sorted(set(errors)))
    po = l["po_id"]
    if l["archived"] or l["status"] in ("cancelled", "paid", "gr_issued"):
        return dict(kind="review", issues=["history"])
    candidates = rows(
        c,
        """SELECT i.*,a.payload FROM invoices i LEFT JOIN appointment a ON a.sequence=
        (SELECT max(sequence) FROM appointment WHERE invoice=i.id)
        WHERE i.status!='cancelled' AND (i.asn_number=? OR i.po_id=?)""",
        (v["asn"], po),
    )
    same = [i for i in candidates if i["asn_number"] == v["asn"]]
    if same:
        actual = sorted(
            tuple(x)
            for x in c.execute(
                "SELECT po_line_id,batch_id,quantity FROM invoice_lines WHERE invoice_id=?", (same[0]["id"],)
            )
        )
        i = same[0]
        old = json.loads(i["payload"] or "{}")
        if len(same) != 1 or not old:
            return dict(kind="review", issues=["conflict"], mismatch=["booking"])
        mismatch=[k for k in ("po","destination","invoice") if old.get(k)!=v[k]]
        correcting = mismatch == ["invoice"]
        if mismatch and not correcting:
            return dict(kind="review", issues=["conflict"], mismatch=mismatch)

        def identity(record):
            return (
                signature(record),
                sorted((x["batch"], x.get("manufactured", "")) for x in record["lots"]),
                record["delivery"],
            )

        if correcting:
            ref=v["invoice"].upper()
            prefix="M" if v["po"].startswith("300") else "T"
            if not re.fullmatch(r"(?:0\d{2,}|N\d{2,}|NP\d+|[MT]-INV-\d{4}-\d+|"+prefix+r"(?:\d{4,}|-INV-\d{4,}))",ref):
                return dict(kind="review",issues=["invoice"])
            if (c.execute("SELECT 1 FROM invoices WHERE id!=? AND (upper(reference_number)=? OR upper(number)=?)",(i["id"],ref,ref)).fetchone()
                or c.execute("SELECT 1 FROM po_invoice_numbers WHERE number=? AND po_id!=?",(ref,po)).fetchone()):
                return dict(kind="review",issues=["invoice"])
            if (identity(old)[:2]!=identity(v)[:2] or actual!=sorted((x["po_line_id"],x["batch_id"],x["quantity"]) for x in allocations)
                or (i["reference_number"] or "").upper()!=old["invoice"].upper() or source.get("invoice")!=v["invoice"]):
                return dict(kind="review",issues=["conflict"],mismatch=["invoice","booking"])
        if not correcting and identity(old) == identity(v) and i["asn_date"] == v["delivery"]:
            return dict(kind="duplicate", issues=["identical"])
        history = rows(
            c, "SELECT sequence,payload FROM appointment WHERE invoice=? ORDER BY sequence DESC", (i["id"],)
        )
        if (
            i["status"] != "booked"
            or any(identity(json.loads(h["payload"])) == identity(v) and (not correcting or json.loads(h["payload"]).get("invoice")==v["invoice"]) for h in history)
            or c.execute("SELECT 1 FROM receipt_part WHERE parent=?", (i["id"],)).fetchone()
        ):
            return dict(kind="review", issues=["history"])
        if {x[0] for x in actual} != {x["po_line_id"] for x in allocations}:
            return dict(kind="review", issues=["conflict"])
        for line, batch, q in actual:
            used[batch] -= q
            demand[line] -= q
        if any(used[b["id"]] > max(0,b["free"]) for b in batches if b["id"] in used):
            errors.append("stock")
        if any(demand[l["id"]] > max(0,l["need"]) for l in lines if l["id"] in demand):
            errors.append("balance")
        if errors:
            return dict(kind="review", issues=errors)
        moved = identity(old)[:2] == identity(v)[:2]
        if moved and actual != sorted((x["po_line_id"],x["batch_id"],x["quantity"]) for x in allocations):
            return dict(kind="review",issues=["conflict"])
        return dict(
            kind="correction" if correcting else "rescheduled" if moved else "revision",
            prior_reference=old["invoice"],
            issues=["dateOnly" if moved else "revision"],
            previous=i["asn_date"],
            version=history[0]["sequence"],
            before=old["lots"],
            invoice_id=i["id"],
            po_id=po,
            allocations=allocations,
        )
    for i in candidates:
        if i["status"] in ("booked","dispatched") and i["asn_number"] and i["reference_number"] and i["reference_number"].upper()==v["invoice"].upper():
            return dict(kind="review",issues=["linkedInvoice"],linked=i["asn_number"])
        if i["payload"]:
            old = json.loads(i["payload"])
            if signature(old) == signature(v):
                return dict(kind="review", issues=["conflict"], linked=i["asn_number"])
        elif i["reference_number"] == v["invoice"] or sorted(
            tuple(x)
            for x in c.execute(
                "SELECT po_line_id,batch_id,quantity FROM invoice_lines WHERE invoice_id=?", (i["id"],)
            )
        ) == sorted((x["po_line_id"], x["batch_id"], x["quantity"]) for x in allocations):
            return dict(kind="review", issues=["conflict"])
    if c.execute(
        "SELECT 1 FROM invoices WHERE reference_number=? AND po_id!=?", (v["invoice"].upper(), po)
    ).fetchone():
        errors.append("invoice")
    if any(used[b["id"]] > max(0,b["free"]) for b in batches if b["id"] in used):
        errors.append("stock")
    relevant = [l for l in lines if l["po_id"] == po]
    if any(demand[l["id"]] > max(0,l["need"]) for l in relevant):
        errors.append("balance")
    if errors:
        return dict(kind="review", issues=errors)
    partial = bool(candidates) or any(demand[l["id"]] < l["need"] for l in relevant)
    return dict(
        kind="partial" if partial else "new",
        issues=["split" if partial else "unique"],
        po_id=po,
        allocations=allocations,
    )


@app.get("/api/follow/inbox")
def inbox(request: Request, before: int = 0, q: str = ""):
    actor = access(request, "invoice_edit")
    with db() as c:
        records = rows(c, """SELECT id,filename,created,invoice,payload FROM appointment
            WHERE actor=? AND id NOT IN (SELECT id FROM rejected_asn) AND (?=0 OR id<?)
            AND (instr(lower(filename),lower(?)) OR instr(lower(payload),lower(?)))
            ORDER BY id DESC LIMIT 51""", (actor, before, before, q[:120], q[:120]))
    return {"more": len(records)>50, "records": [
        {**json.loads(row["payload"]), "id": row["id"], "name": row["filename"],
         "saved": row["invoice"], "uploaded": row["created"]} for row in records[:50]]}


@app.get("/api/inventory/asn-adjustments")
def adjustments(request:Request):
    access(request,'inventory_edit','inventory_view')
    with db() as c:
        return rows(c,'SELECT * FROM asn_stock_adjustment WHERE reconciled IS NULL ORDER BY id DESC')

def shortage_plan(c,v):
    demand=defaultdict(int)
    dates={}
    for lot in v['lots']:
        k=lot['sku'],lot['batch']
        pair=lot.get('manufactured'),lot.get('expiry')
        if not all(k) or not valid_pair(*pair,settings(c)['shelfYears']) or dates.setdefault(k,pair)!=pair:
            return []
        demand[k]+=int(lot['qty'])
    stock={(b['item_code'],b['batch_no']):b for b in balances(c)[1]}
    plan=[]
    for (sku,batch),qty in demand.items():
        b=stock.get((sku,batch))
        free=b['free'] if b else 0
        if free<0:return []
        if qty>free:
            made,expires=dates[sku,batch]
            plan.append(dict(sku=sku,batch=batch,need=qty,free=free,add=qty-free,new=b is None,
                             manufactured=made,expiry=expires))
    return plan

def add_missing(c,plan):
    for x in plan:
        c.execute("""INSERT INTO batches(item_code,batch_no,quantity,mfg_date,expiry_date)
            VALUES(:sku,:batch,:add,:manufactured,:expiry)
            ON CONFLICT(item_code,batch_no) DO UPDATE SET quantity=quantity+:add""",x)

@app.post("/api/follow/check/{key}")
def inspect(key: int, v: dict, request: Request, confirm: str = ""):
    actor = request.state.user["username"]
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        doc = c.execute(
            "SELECT * FROM appointment WHERE id=? AND actor=? AND invoice IS NULL AND id NOT IN (SELECT id FROM rejected_asn)", (key, actor)
        ).fetchone()
        check(doc)
        source = json.loads(doc["payload"])
        if confirm:
            require_action(c, request, "approve")
        if confirm == "automatic":
            # Rebuild from the actor's stored original. Client edits require explicit review.
            v = json.loads(doc["payload"])
        if c.execute(
            "SELECT 1 FROM appointment WHERE digest=? AND invoice IS NOT NULL AND json_extract(payload, '$.asn')=?",
            (doc["digest"], v.get("asn")),
        ).fetchone():
            return dict(kind="duplicate", issues=["identical"])
        for k in ("asn", "invoice", "po", "warehouse", "destination", "delivery", "supply"):
            check(isinstance(v.get(k, ""), str), k)
            v[k] = v.get(k, "").strip()
        if not isinstance(v.get("lots"), list) or not all(isinstance(x, dict) for x in v["lots"]):
            raise HTTPException(422, "lots")
        for lot in v["lots"]:
            for k in ("sku", "line", "batch", "expiry", "manufactured"):
                check(isinstance(lot.get(k, ""), str), k)
                lot[k] = lot.get(k, "").strip()
        approved_plan=v.get("adjustment")
        # Only persisted review fields form the immutable shipment history.
        v = {
            k: v[k]
            for k in (
                "asn",
                "invoice",
                "po",
                "warehouse",
                "destination",
                "delivery",
                "supply",
                "lots",
                "verified",
                "previous",
                "version",
            )
            if k in v
        }
        if confirm and (v.get("verified") or v["lots"] != source["lots"] or any(
            v.get(k) != source.get(k, "") for k in ("asn","invoice","po","destination","delivery","supply")
        )):
            require_action(c, request, "edit")
        result = evaluate(c, v, doc)
        applied=[]
        if primary(request.state.user) and result['kind']=='review' and set(result['issues'])<={'stock','batch'}:
            # Run every normal booking check against the proposed stock before offering it.
            import copy
            plan=shortage_plan(c,v)
            if plan:
                c.execute('SAVEPOINT proposed')
                add_missing(c,plan)
                trial=copy.deepcopy(v)
                candidate=evaluate(c,trial,doc)
                eligible=candidate['kind'] in ('new','partial')
                if confirm=='adjust' and eligible:
                    check(plan==approved_plan,'Stock changed. Recheck the ASN.')
                    applied=plan
                    v,result=trial,candidate
                    confirm=result['kind']
                else:
                    c.execute('ROLLBACK TO proposed')
                    if eligible:result['adjustment']=plan
                c.execute('RELEASE proposed')
        auto = bool(status_key(source) == "approved" and source.get("auto_eligible") and not conflicts(source)
                    and result["kind"] in ("new", "partial")
                    and all(x.get("manufactured") and x.get("line") for x in source["lots"]))
        if 'grFull' in result.get('issues',[]):
            result['excluded']=[n for n,x in enumerate(v['lots']) if x.get('blocked')]
            result['reason']='GRs created in full for the item line.'
        if not confirm:
            return dict(**result, automatic=auto, warehouse=v["warehouse"], checks=v["checks"],
                        pending=status_key(source) in PENDING_STATUSES, conflicts=conflicts(source))
        if confirm == "automatic":
            check(auto, "conflict")
            confirm = result["kind"]
            v["automatic"] = True
        v["status"] = source.get("status", "")
        v["created"] = source.get("created", "")
        check(
            confirm == result["kind"] and confirm in ("new", "partial", "rescheduled", "revision", "correction"), "conflict"
        )
        po = result["po_id"]
        if confirm in ("rescheduled", "revision", "correction"):
            iid = result["invoice_id"]
            check(v.get("previous") == result["previous"], "conflict")
            if confirm == "correction":
                check(v.get("version")==result["version"],"conflict")
                ref=v["invoice"].upper()
                c.execute("UPDATE invoices SET reference_number=? WHERE id=?",(ref,iid))
                c.execute("UPDATE tasks SET invoice_number=? WHERE shipment_invoice_id=? AND upper(invoice_number)=?",(ref,iid,result["prior_reference"].upper()))
            if confirm == "revision":
                check(v.get("version") == result["version"], "conflict")
                c.execute("DELETE FROM invoice_lines WHERE invoice_id=?", (iid,))
                c.executemany(
                    "INSERT INTO invoice_lines(invoice_id,po_line_id,batch_id,quantity) VALUES(?,?,?,?)",
                    [(iid, x["po_line_id"], x["batch_id"], x["quantity"]) for x in result["allocations"]],
                )
            c.execute("UPDATE invoices SET asn_date=? WHERE id=?", (v["delivery"], iid))
            c.execute(
                "UPDATE tasks SET planned_delivery_date=?,asn_date=? WHERE shipment_invoice_id=?",
                (v["delivery"], v["delivery"], iid),
            )
        else:
            iid = reserve_invoice(
                Invoice(
                    number=v["invoice"],
                    po_id=po,
                    asn_number=v["asn"],
                    asn_date=v["delivery"],
                    lines=result["allocations"],
                ),
                c,
                reviewed_asn=True,
            )["id"]
        c.execute(
            "UPDATE pos SET status=CASE WHEN status='open' THEN 'booked' ELSE status END,asn_number=?,asn_date=? WHERE id=?",
            (v["asn"], v["delivery"], po),
        )
        c.execute(
            "INSERT INTO po_status_events(po_id,status,reason,user_id) VALUES(?,?,?,?)",
            (po, "booked", (result["prior_reference"]+" → "+v["invoice"]+" · " if confirm=="correction" else "") + confirm + " ASN " + v["asn"] + " " + v["delivery"], request.state.user["id"]),
        )
        c.execute(
            "UPDATE appointment SET sequence=(SELECT coalesce(max(sequence),0)+1 FROM appointment),invoice=?,payload=? WHERE id=?",
            (iid, json.dumps(v), key),
        )
        from summaries import operational
        for x in applied:
            c.execute("""INSERT INTO asn_stock_adjustment(appointment,sku,batch,quantity,actor,asn,po)
                VALUES(?,?,?,?,?,?,?)""",(key,x['sku'],x['batch'],x['add'],actor,v['asn'],v['po']))
            c.execute("""INSERT INTO movements(batch_id,invoice_id,quantity,type)
                SELECT id,?,?,'ASN stock correction' FROM batches WHERE item_code=? AND batch_no=?""",
                (iid,x['add'],x['sku'],x['batch']))
        operational(c,doc['digest'],actor,v['po'],confirm,asn=v)
        return dict(saved=iid)


def split_receipt(c, inv, lots):
    iid = inv["id"]
    parent = iid
    iid = c.execute(
        """INSERT INTO invoices(number,reference_number,po_id,status,asn_date,dispatched_at)
        VALUES(?,?,?,?,?,?)""",
        (
            inv["number"] + "#RCV-" + secrets.token_hex(5),
            inv["reference_number"],
            inv["po_id"],
            inv["status"],
            inv["asn_date"],
            inv["dispatched_at"],
        ),
    ).lastrowid
    c.execute("INSERT INTO receipt_part VALUES(?,?)", (iid, parent))
    for x in lots:
        if not x["take"]:
            continue
        if x["take"] == x["quantity"]:
            c.execute("UPDATE invoice_lines SET invoice_id=? WHERE id=?", (iid, x["id"]))
        else:
            c.execute("UPDATE invoice_lines SET quantity=quantity-? WHERE id=?", (x["take"], x["id"]))
            c.execute(
                "INSERT INTO invoice_lines(invoice_id,po_line_id,batch_id,quantity) VALUES(?,?,?,?)",
                (iid, x["po_line_id"], x["batch_id"], x["take"]),
            )
    return iid


def matched_gr(c):
    # A PO-level attachment alone cannot confirm any of its shipments.
    found = defaultdict(list)
    for doc in rows(
        c,
        """SELECT d.id,d.po_id,d.filename,r.extracted FROM po_documents d
          JOIN upload_reviews r ON r.sha256=d.sha256 AND r.po_id=d.po_id
          WHERE d.document_type='GR' AND d.deleted_at IS NULL AND r.deleted_at IS NULL
          AND r.kind='GR' AND r.state='completed' AND d.id NOT IN (SELECT document FROM receipt_gr)
          GROUP BY d.id""",
    ):
        tokens = set(re.findall(r"[A-Z0-9]+(?:[-/][A-Z0-9]+)*", doc["extracted"].upper()))
        candidates = [
            i
            for i in c.execute(
                "SELECT * FROM invoices WHERE po_id=? AND status!='cancelled' AND id NOT IN (SELECT invoice FROM receipt_part)",
                (doc["po_id"],),
            )
            if i["asn_number"] in tokens or i["reference_number"] in tokens
        ]
        if len(candidates) == 1:
            found[candidates[0]["id"]].append(dict(id=doc["id"], name=doc["filename"]))
    return found


@app.post("/api/follow/receive/{iid}")
def receive(iid: int, v: dict, request: Request):
    check(
        day(v.get("received")) == v.get("received")
        and day(v.get("received"))
        and v["received"] <= business_today().isoformat(),
        "proof",
    )
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        # Split only the proved quantities off the active reservation. The original
        # ASN and its full allocation remain immutable in appointment history.
        inv = c.execute(
            "SELECT * FROM invoices WHERE id=? AND status IN ('booked','dispatched')", (iid,)
        ).fetchone()
        check(inv, "history")
        lots = rows(c, "SELECT * FROM invoice_lines WHERE invoice_id=?", (iid,))
        check(lots, "lots")
        amounts = v.get("amounts")
        if amounts is not None:
            check(isinstance(amounts, dict) and set(amounts) == {str(x["id"]) for x in lots}, "balance")
            for x in lots:
                q = amounts[str(x["id"])]
                check(type(q) is int and 0 <= q <= x["quantity"], "balance")
                x["take"] = q
            check(any(x["take"] for x in lots), "qty")
        note = v.get("note", "").strip()
        if v.get("gr"):
            gr = int(v["gr"])
            check(any(x["id"] == gr for x in matched_gr(c)[iid]), "conflict")
            note = f"GR #{gr} " + note
        check(note, "proof")
        if amounts:
            check(int(v.get("previous", -1)) == sum(x["quantity"] for x in lots), "balance")
        if amounts and any(x["take"] != x["quantity"] for x in lots):
            check(c.execute("SELECT 1 FROM appointment WHERE invoice=?", (iid,)).fetchone(), "review")
            iid = split_receipt(c, inv, lots)
        if v.get("gr"):
            c.execute("INSERT INTO receipt_gr VALUES(?,?)", (iid, gr))
        transition_invoice(c, iid, Status(status="delivered", confirmed=True, when=v["received"]))
        c.execute(
            "INSERT INTO receipt_note VALUES(?,?,?,?)",
            (iid, request.state.user["username"], note, v["received"]),
        )
    return {"ok": True}


@app.post("/api/follow/stock/location")
def locate(v: dict):
    k = v["kind"]
    check(k in ("batch", "line") and v["warehouse"].strip(), "warehouse")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        table = "batches" if k == "batch" else "po_lines"
        check(c.execute(f"SELECT id FROM {table} WHERE id=?", (v["id"],)).fetchone())
        check(
            not c.execute("SELECT 1 FROM location WHERE kind=? AND entity=?", (k, v["id"])).fetchone(),
            "conflict",
        )
        c.execute("INSERT INTO location VALUES(?,?,?)", (k, v["id"], v["warehouse"].strip()))
    return {"ok": True}


def forecast(lines, batches, inbound, today):
    # Consume each free piece once, in PO due order. Past unreceived ETAs need reconfirmation.
    pools = defaultdict(list)
    for b in sorted(batches, key=lambda b: b["expiry_date"] or "9999"):
        if b["free"] > 0 and (not b["expiry_date"] or day(b["expiry_date"]) >= today):
            pools[b["item_code"]].append(["", b["free"], day(b["expiry_date"])])
    for r in sorted(inbound, key=lambda r: r["day"]):
        if r["day"] >= today and r["received"] < r["qty"]:
            pools[r["sku"]].append([r["day"], r["qty"] - r["received"], None])
    out = []
    for l in lines:
        if (
            not l["need"]
            or l["archived"]
            or l["status"] in ("cancelled", "paid", "gr_issued", "delivered", "uploaded")
        ):
            continue
        now = soon = late = 0
        nxt = ""
        left = l["need"]
        for slot in pools[l["item_code"]]:
            eta, qty, expiry = slot
            if not left:
                break
            if not qty or expiry and expiry < l["due_date"]:
                continue
            take = min(left, qty)
            slot[1] -= take
            left -= take
            if not eta:
                now += take
            else:
                nxt = nxt or eta
                if eta <= l["due_date"]:
                    soon += take
                else:
                    late += take
        state = "short" if left else "late" if late else "covered"
        out.append(dict(**l, now=now, soon=soon, gap=left + late, next=nxt, state=state))
    return out


@app.get("/api/follow/overview")
def overview(request: Request):
    access(
        request, "reports_view", "pos_view", "pos_edit", "invoice_edit", "inventory_view", "inventory_edit"
    )
    rights = set(request.state.user["permissions"].split(","))
    full = request.state.user["is_admin"] or "reports_view" in rights
    today = business_today().isoformat()
    result = dict(shipments=[], risk=[], inbound=[], batches=[])
    with db() as c:
        c.execute("BEGIN")
        lines, batches = balances(c)
        if full or rights & {"inventory_view", "inventory_edit"}:
            incoming = []
            result.update(inbound=incoming, batches=batches)
            if full or rights & {"pos_view", "pos_edit", "invoice_edit"}:
                result["risk"] = forecast(lines, batches, incoming, today)
        if full or rights & {"pos_view", "pos_edit", "invoice_edit"}:
            gr = matched_gr(c)
            partial_pos = {l["po_id"] for l in lines if l["remaining"]} & {
                l["po_id"] for l in lines if l["delivered_qty"]
            }
            history = defaultdict(list)
            for a in rows(
                c,
                "SELECT id,invoice,filename,payload FROM appointment WHERE invoice IS NOT NULL ORDER BY sequence DESC",
            ):
                history[a["invoice"]].append(
                    dict(
                        id=a["id"],
                        filename=a["filename"],
                        **{
                            k: v
                            for k, v in json.loads(a["payload"]).items()
                            if k in ("delivery", "destination", "warehouse", "supply", "status")
                        },
                    )
                )
            lots = defaultdict(list)
            byid = {l["id"]: l for l in lines}
            for x in rows(
                c,
                "SELECT il.*,b.batch_no batch,b.expiry_date expiry FROM invoice_lines il JOIN batches b ON b.id=il.batch_id",
            ):
                l = byid[x["po_line_id"]]
                lots[x["invoice_id"]].append(
                    dict(
                        id=x["id"],
                        line=l["line_no"],
                        sku=l["item_code"],
                        qty=x["quantity"],
                        batch=x["batch"],
                        expiry=x["expiry"],
                        due=l["due_date"],
                        remaining=l["remaining"],
                        need=l["need"],
                    )
                )
            parts = defaultdict(list)
            for receipt in rows(
                c, "SELECT p.parent,n.* FROM receipt_part p JOIN receipt_note n ON n.invoice=p.invoice"
            ):
                parts[receipt["parent"]].append(dict(**receipt, lots=lots[receipt["invoice"]]))
            for i in rows(
                c,
                """SELECT i.id,i.po_id,p.number po,i.asn_number asn,i.asn_date delivery,i.reference_number invoice,
                i.delivered_at received,i.status,n.note FROM invoices i JOIN pos p ON p.id=i.po_id
                LEFT JOIN receipt_note n ON n.invoice=i.id WHERE i.status NOT IN ('cancelled','returned') AND i.asn_number<>'' ORDER BY i.asn_date""",
            ):
                h = history[i["id"]]
                i.update(history=h, parts=parts[i["id"]], lots=lots[i["id"]], changed=len(h) > 1)
                if i["status"] in ("delivered", "gr_issued", "uploaded", "paid"):
                    i["state"] = "received"
                else:
                    d = day(i["delivery"])
                    i["state"] = (
                        "review"
                        if not d
                        else (
                            "today"
                            if d == today
                            else "overdue" if d < today else "rescheduled" if i["changed"] else "scheduled"
                        )
                    )
                i.update(partial=i["po_id"] in partial_pos, gr=gr[i["id"]])
                result["shipments"].append(i)
    return result

@app.post("/api/follow/outcome/{iid}")
def shipment_outcome(iid:int,v:dict,request:Request):
    today=business_today().isoformat()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_action(c,request,"approve")
        i=c.execute("SELECT * FROM invoices WHERE id=? AND status IN ('booked','dispatched') AND asn_number<>''",(iid,)).fetchone()
        check(i and day(i["asn_date"]) and i["asn_date"]==v.get("previous")<today and v.get("confirmed") is True,"Refresh the shipment")
        po=i["po_id"]
        reason=str(v.get("reason") or "").strip()
        check(reason and len(reason)<=300,"Provide a reason")
        if v.get("decision")=="delay":
            new=v.get("delivery")
            check(new and day(new)==new and new>=today,"Choose today or later")
            check(not c.execute("SELECT 1 FROM invoice_lines l JOIN batches b ON b.id=l.batch_id WHERE l.invoice_id=? AND b.expiry_date<?",(iid,new)).fetchone(),"Batch expires before delivery")
            c.execute("UPDATE invoices SET asn_date=? WHERE id=?",(new,iid))
            c.execute("UPDATE tasks SET planned_delivery_date=?,asn_date=? WHERE shipment_invoice_id=?",(new,new,iid))
            c.execute("UPDATE pos SET asn_date=? WHERE id=? AND asn_number=?",(new,po,i["asn_number"]))
            event="delayed"
            reason+=" → "+new
        else:
            check(v.get("decision")=="cancel" and i["status"]=="booked","Return dispatched goods before cancelling")
            transition_invoice(c,iid,Status(status="cancelled",confirmed=True))
            active=c.execute("SELECT asn_number,asn_date FROM invoices WHERE po_id=? AND status IN ('booked','dispatched') ORDER BY asn_date LIMIT 1",(po,)).fetchone()
            c.execute("UPDATE pos SET asn_number=?,asn_date=?,status=CASE WHEN status='booked' AND ?=0 THEN 'open' ELSE status END WHERE id=? AND asn_number=?",(*(tuple(active) if active else ('','')),int(bool(active)),po,i["asn_number"]))
            event="shipment_cancelled"
        c.execute("INSERT INTO po_status_events(po_id,status,reason,user_id) VALUES(?,?,?,?)",(po,event,i["asn_number"]+" · "+i["asn_date"]+" · "+reason,request.state.user["id"]))
        return {"ok":True}
