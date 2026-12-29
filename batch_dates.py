"""Shared inventory and ASN shelf-life rule."""
from calendar import isleap
import json
from datetime import date, datetime, timedelta


def day(s):
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(s), fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def valid_pair(mfg, expiry, years=5):
    try:
        made = date.fromisoformat(day(mfg))
        # Clamp 29 February to the last day of February before subtracting a day.
        anniversary = made.replace(year=made.year + years, day=28 if (made.month, made.day) == (2, 29) and not isleap(made.year + years) else made.day)
        return day(expiry) == (anniversary - timedelta(days=1)).isoformat()
    except ValueError:
        return False


def orientations(value):
    iso = day(value)
    if not iso:
        return set()
    year, month, number = iso.split("-")
    return {iso, day(f"{year}-{number}-{month}")} - {""}


def correction(mfg, expiry):
    if valid_pair(mfg, expiry):
        return None
    matches = [(m, e) for m in orientations(mfg) for e in orientations(expiry) if valid_pair(m, e)]
    return matches[0] if len(matches) == 1 else None


def repair_inventory(c, batch_id=None):
    """Run within the caller's transaction. Never derive a missing date or change a year."""
    sql = "SELECT id, mfg_date, expiry_date FROM batches"
    if batch_id is not None:
        sql += " WHERE id=?"
    for bid, mfg, expiry in c.execute(sql, () if batch_id is None else (batch_id,)).fetchall():
        pair = correction(mfg, expiry)
        if pair:
            c.execute(
                "INSERT INTO batch_date_review(batch_id,actor,before_dates,after_dates) VALUES(?,?,?,?)",
                (bid, "system:day-month", json.dumps([mfg, expiry]), json.dumps(pair)),
            )
            c.execute("UPDATE batches SET mfg_date=?,expiry_date=? WHERE id=?", (*pair, bid))
