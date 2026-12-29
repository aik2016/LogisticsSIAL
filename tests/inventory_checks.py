"""PYTHONPATH=. python tests/inventory_checks.py. Uses synthetic lots in a temporary DB."""
import io
import os
import tempfile

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook


def stock_file():
    book = Workbook()
    book.active.append(['الموقع', 'المنتج', 'رقم الدفعة/الرقم التسلسلي', 'الكمية في المخزون', 'الوحدة'])
    for lot, qty in [('101E', 30), ('101E', 10), ('102Z', 70), ('103', 400)]:
        book.active.append(['WH/A', '[CTND] CTND', f'MFG Date:29-02-2024 Batch number:{lot}', qty, 'الوحدات'])
    buf = io.BytesIO()
    book.save(buf)
    return {'file': ('example.xlsx', buf.getvalue())}


with tempfile.TemporaryDirectory() as folder:
    os.environ.update(LOGISTICS_DB=folder+'/test.db', LOGISTICS_DOCUMENTS=folder+'/files', COOKIE_SECURE='0')
    import app
    import auth

    password = 'test-inventory-password'
    with app.db() as c:
        pw = auth.hash_password(password)
        for name, owner, access in [('admin', 1, ''), ('editor', 0, 'inventory_edit'), ('viewer', 0, 'inventory_view')]:
            c.execute('INSERT INTO users(username,password_hash,is_admin,permissions) VALUES(?,?,?,?)',
                      (name, pw, owner, access))
        c.execute("INSERT INTO items(code) VALUES('CTND')")
        c.execute("INSERT INTO batches(item_code,batch_no,quantity) VALUES('CTND','101E',10)")

    def login(name):
        client = TestClient(app.app, headers={'X-Logistics-Request':'1'})
        assert client.post('/api/auth/login', json={'username':name, 'password':password}).is_success
        return client

    owner, editor, viewer = map(login, ['admin', 'editor', 'viewer'])

    def settings(**changes):
        current = owner.get('/api/admin/settings').json()
        change = dict(version=current['version'], values={**current['values'], **changes})
        return owner.put('/api/admin/settings', json=change)

    def preview(account):
        return account.post('/api/odoo', files=stock_file())

    assert preview(viewer).status_code == preview(editor).status_code == 403
    assert settings(odooUsers=['viewer']).status_code == 422
    assert settings(odooUsers=['editor']).is_success
    first = preview(editor).json()
    line, = first['rows']
    assert (line['batch'], line['qty'], line['expiry']) == ('101E', 40, '2029-02-27')
    with app.db() as c:
        assert c.execute('SELECT quantity FROM batches').fetchone()[0] == 10
    assert settings(shelfYears=4).is_success
    assert editor.post('/api/odoo/'+first['token'], json=[0]).status_code == 422
    second = preview(editor).json()
    assert second['rows'][0]['expiry'] == '2028-02-28'
    assert settings(batchSuffix='Z').is_success
    assert editor.post('/api/odoo/'+second['token'], json=[0]).status_code == 422
    third = preview(editor).json()
    assert [x['batch'] for x in third['rows']] == ['102Z']
    url = '/api/odoo/'+third['token']
    assert owner.post(url, json=[0]).status_code == 422
    assert settings(blocked={'editor':['approve','export']}).is_success
    assert editor.post(url, json=[0]).status_code == 403

    report = dict(ar=True, title='النقص · تراكمي', grid=[
        ['الصنف','المطلوب','المغطى','2027-01','2027-02','النقص النهائي'],
        ['=1+2',3500,500,1000,3000,3000], ['الإجمالي',3500,500,1000,3000,3000]])
    export = '/api/shortages/export.xlsx'
    assert editor.post(export, json=report).status_code == 403
    assert viewer.post(export, json={**report,'title':'bad\x00'}).status_code == 422
    res = viewer.post(export, json=report)
    assert res.is_success
    sheet = load_workbook(io.BytesIO(res.content)).active
    assert sheet.sheet_view.rightToLeft and sheet.freeze_panes == 'B3'
    assert sheet['A3'].data_type == 's' and sheet['A3'].value == '=1+2'
    assert sheet['F4'].value == 3000 and sheet['F4'].number_format == '#,##0'
    assert settings(blocked={}).is_success
    assert editor.post(url, json=[0]).json() == 1
    assert editor.post(url, json=[0]).status_code == 422
    with app.db() as c:
        assert dict(c.execute('SELECT batch_no,quantity FROM batches')) == {'101E':10,'102Z':70}
    assert settings(odooUsers=[]).is_success
    assert preview(editor).status_code == 403
    print('Inventory settings, Odoo scope and access, shortage workbook passed')
