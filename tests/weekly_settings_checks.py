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
    for client in (owner,other):
        policy=client.get('/api/auth/me').json()['policy']
        assert not policy['weekly'] and not policy['daily']
        assert client.get(weekly).status_code==404
        assert client.put(weekly+'/invoice',json={}).status_code==404

if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(LOGISTICS_DB=tmp+'/test.db', LOGISTICS_DOCUMENTS=tmp+'/files',COOKIE_SECURE='0')
        check_reports()
        print('Weekly and daily settings checks passed')
