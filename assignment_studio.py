"""Retained schema for historical assignment records."""
from app import app, db, rows

with db() as c:
    c.execute('CREATE TABLE IF NOT EXISTS assignment_lines(task_id INTEGER NOT NULL,po_line_id INTEGER NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(task_id,po_line_id))')
