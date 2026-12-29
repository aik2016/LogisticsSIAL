"""Run with PYTHONPATH=. python tests/weekly_settings_checks.py. Uses a temporary database."""
import io
import os
import tempfile
from datetime import date, datetime
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook


def check_reports():
    import app, auth, release_ops
    with app.db() as c:
        for username in ('admin','assistant'):
            c.execute("INSERT INTO users(username,password_hash,is_admin) VALUES(?,?,1)",
                      (username, auth.hash_password('sample-password')))
        c.execute("INSERT INTO pos(number,kind,po_created_at) VALUES('3001234567','marketplace','2026-12-29')")

    def login(name):
        client = TestClient(app.app,headers={'X-Logistics-Request':'1'})
        assert client.post('/api/auth/login',json={'username':name,'password':'sample-password'}).is_success
        return client

    owner, other = login('admin'), login('assistant')

    def configure(**options):
        current = owner.get('/api/admin/settings').json()
        body = dict(version=current['version'],values={**current['values'],**options})
        response = owner.put('/api/admin/settings',json=body)
        assert response.is_success, response.text
        actual = other.get('/api/auth/me').json()['policy']
        assert all(actual[k]==v for k,v in options.items())

    assert other.get('/api/admin/settings').status_code==403
    base=owner.get('/api/admin/settings').json()
    assert other.put('/api/admin/settings',json=base).status_code==403
    weekly = '/api/reports/weekly'
    with patch('release_ops.saudi_today',return_value=date(2026,12,31)):
        release_ops.archive_week()
        old = owner.get(weekly).json()
        assert (old['start'],old['end'],old['summary']['orders'])==('2026-12-19','2026-12-25',0)
        configure(weekly=False,reportDay=4)
        assert owner.get(weekly).status_code==403
        assert owner.get(weekly+'.xlsx?week=2026-12-19').status_code==403
        release_ops.archive_week()
        with app.db() as c:
            for table in ('weekly_archive','weekly_books'):
                assert [x[0] for x in c.execute('SELECT week FROM '+table)]==['2026-12-19']
        configure(weekly=True,sections=['summary','orders','plans'],reportLanguage='ar')
        release_ops.archive_week()
        release_ops.archive_week()
        report = owner.get(weekly).json()
        assert report['language']=='ar' and 'الملخص' in report['tables']
        assert load_workbook(io.BytesIO(owner.get(weekly+'.xlsx').content)).active.sheet_view.rightToLeft
        assert (report['start'],report['end'],report['summary']['orders'])==('2026-12-24','2026-12-30',1)
        assert report['archive']==['2026-12-24','2026-12-19']
        assert owner.get(weekly+'?week=2026-12-19').json()['saved']==old['saved']
        assert owner.get(weekly+'?week=2026-12-28&live=true').json()['start']=='2026-12-24'
        rolling = owner.get(weekly+'?week=2026-12-28&rolling=true').json()
        assert (rolling['start'],rolling['end'],rolling['saved'])==('2026-12-28','2027-01-03',None)
        assert owner.get(weekly+'?week=9999-12-31').status_code==422
        for ar in (True,False):
            book = load_workbook(io.BytesIO(owner.get(weekly+'.xlsx',params={'ar':ar}).content))
            assert book.active.sheet_view.rightToLeft==ar
            assert book.active.title==('الملخص' if ar else 'Summary')
        configure(reportLanguage='en')
        assert 'Summary' in owner.get(weekly).json()['tables']

    day = date(2026,12,25)  # Friday is excluded by default.
    with patch('team_log.datetime') as clock, patch('team_log.business_today',return_value=day):
        def at(hour,minute):
            clock.now.return_value = datetime(2026,12,25,hour,minute,tzinfo=app.SAUDI_TZ)
            result = owner.get('/api/daily').json()
            clock.now.assert_called_with(app.SAUDI_TZ)
            return result

        entry = dict(day=str(day),done='Counted stock')
        assert not at(14,0)['required']
        assert other.post('/api/daily',json=entry).status_code==422
        configure(workingDays=[5],deadline='14:30')
        before = at(14,29)
        assert before['required'] and not before['pastDeadline'] and before['deadline']=='14:30'
        assert all(not p['overdue'] for p in before['people'])
        after = at(14,30)
        assert after['pastDeadline'] and all(p['overdue'] for p in after['people'])
        assert other.post('/api/daily',json=entry).is_success
        assert {p['username']:p['overdue'] for p in at(14,45)['people']}=={'admin':True,'assistant':False}
        assert len(other.get('/api/daily').json()['people'])==1
        assert other.post('/api/daily',json={**entry,'day':'2026-12-24'}).status_code==422
        assert other.post('/api/daily',json={**entry,'day':'2027-01-01'}).status_code==422
        period = weekly+'?week=2026-12-24'
        assert 'team' not in other.get(period).json()['activity']
        configure(daily=False)
        assert owner.get('/api/daily').status_code==403
        assert other.post('/api/daily',json=entry).status_code==403
        assert 'team' not in owner.get(period).json()['activity']
        configure(daily=True,reportLanguage='auto')
        assert owner.put('/api/admin/settings',json=base).status_code==409
        with app.db() as c:
            c.execute("INSERT INTO invoices(number,po_id,status,gr_at) VALUES('MANUAL',1,'gr_issued','2026-12-28')")
            pair=dict(invoice='TEST',po='3001234567')
            assert len(release_ops.invoice_checks(c,[dict(pair,gr='1'),dict(pair,gr='2')]))==1
        args=dict(week='2026-12-24',live=True,gr='',po='3001234567',invoice='MANUAL',revision=0,answer='yes')
        assert other.put(weekly+'/invoice',json=args).status_code==403
        result=owner.put(weekly+'/invoice',json=args)
        assert result.is_success,result.text
        assert owner.put(weekly+'/invoice',json=args).status_code==409
        assert owner.get(period+'&live=true').json()['invoiceChecks'][0]['answer']=='yes'
        assert owner.get(period).json()['activity']['team'][0]['done']==entry['done']


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(LOGISTICS_DB=tmp+'/test.db', LOGISTICS_DOCUMENTS=tmp+'/files',COOKIE_SECURE='0')
        check_reports()
        print('Weekly and daily settings checks passed')
