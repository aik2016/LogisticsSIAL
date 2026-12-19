"""Live operational rows for the shareable schedule images."""
from datetime import datetime

from app import app, db, dashboard_data, rows


def date_key(value):
    value = str(value or '').strip()[:10]
    for pattern in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%m/%d/%Y'):
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            pass
    return ''


@app.get('/api/reports/schedule-images')
def schedule_image_rows():
    dashboard = dashboard_data()
    pos = {po['id']: po for po in dashboard['pos']}
    line_by_id = {line['id']: line for line in dashboard['lines']}
    result = []
    for line in dashboard['lines']:
        po = pos[line['po_id']]
        if po['archived']:
            continue
        remaining = max(0, int(line['outstanding_qty'] or 0))
        unbooked = max(0, remaining - int(line['reserved_qty'] or 0))
        if unbooked:
            result.append({'po_number': po['number'], 'region': po['region'] or 'Unassigned',
                           'address':line.get('address') or po.get('address'),'item': line['item_code'], 'date': date_key(line['due_date']),
                           'quantity': unbooked, 'kind': 'pending',
                           'pcs_per_box': line['pcs_per_box'], 'boxes_per_pallet': line['boxes_per_pallet']})
    with db() as c:
        booked = rows(c, """SELECT i.po_id,i.asn_date,i.status,l.po_line_id,l.quantity
            FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id
            WHERE i.status IN ('booked','dispatched')""")
    for booking in booked:
        line = line_by_id.get(booking['po_line_id'])
        po = pos.get(booking['po_id'])
        if not line or not po or po['archived']:
            continue
        planned = date_key(booking['asn_date'])
        result.append({'po_number': po['number'], 'region': po['region'] or 'Unassigned',
                       'address':line.get('address') or po.get('address'),'item': line['item_code'], 'date': planned or date_key(line['due_date']),
                       'date_source': 'ASN planned delivery' if planned else 'PO due date',
                       'quantity': booking['quantity'], 'kind': 'booked',
                       'pcs_per_box': line['pcs_per_box'], 'boxes_per_pallet': line['boxes_per_pallet']})
    return {'rows': result}
