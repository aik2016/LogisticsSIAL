"""Exercise the actual UI, API and SQLite book in a disposable environment."""
import os, sys, tempfile, subprocess, time, urllib.request, shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
with tempfile.TemporaryDirectory() as folder:
    os.environ.update(LOGISTICS_DB=folder+'/test.db', LOGISTICS_DOCUMENTS=folder+'/files', COOKIE_SECURE='0')
    import app, auth

    with app.db() as c:
        c.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('demo',?,1)",(auth.hash_password('example-password'),))
        c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('4600175724','tender','Madinah',1)")
        c.execute("INSERT INTO items(code) VALUES('RIM-75')")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(1,'1','RIM-75',3000,'2029-01-01')")
        c.execute("UPDATE po_lines SET due_date='2020-01-01'")
        c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('4600175725','tender','West',1)")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(2,'1','RIM-75',500,'2020-01-02')")
    url='http://127.0.0.1:8202'
    def start():
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port','8202','--log-level','warning'],cwd=root)
        for _ in range(60):
            try:
                urllib.request.urlopen(url,timeout=1).close()
                return proc
            except OSError:
                time.sleep(.2)
        proc.terminate()
        raise RuntimeError("startup failed")
    proc=start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=shutil.which('google-chrome') or shutil.which('chromium'))
            page=browser.new_page()
            errors=[];page.on('pageerror',lambda e:(errors.append(str(e)),print(e)))
            page.goto(url)
            page.fill('[name=username]','demo')
            page.fill('[name=password]','example-password')
            page.press('[name=password]','Enter')
            page.wait_for_selector('[data-nav=imports]')
            page.set_default_timeout(4000)
            page.wait_for_selector('#today-board .fcards button')
            assert page.locator('html').get_attribute('dir')=='rtl'
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth')<=390
            page.evaluate('toggleLang()')
            page.evaluate("go('imports')")
            page.wait_for_selector('#fq')
            assert not page.locator('[data-nav=shipments]').count()
            page.locator('.workspace-tabs button').nth(1).click()
            page.wait_for_selector('#follow-main')
            page.go_back()
            page.wait_for_selector('#fq')
            from payment_fixture import sample
            page.set_input_files('#fq input[type=file]',dict(name='Nupco Payment File.xlsx',mimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer=sample))
            page.locator('.doc-entry-row button').first.click()
            page.fill('#special-body input','100')
            page.click('#special-body button')
            page.wait_for_selector('#ledger[open] tbody tr')
            assert '18.75' in page.locator('#ledger').inner_text()
            page.locator('#cases>summary').click()
            page.locator('.problem-record summary').first.click()
            page.locator('.problem-record .op-actions .primary').first.click()
            page.wait_for_function("problemData.problems[0].status==='resolved'")
            page.evaluate("go('reports')")
            page.evaluate("switchReport('inventory')")
            page.wait_for_selector('#s-report table')
            assert not page.locator('.report-tools').is_visible()
            page.evaluate("switchReport('orders')")
            page.wait_for_selector('.report-tools')
            page.evaluate("switchReport('payments')")
            page.wait_for_selector('#cash tbody tr')
            page.evaluate("go('open')")
            page.locator('.pq-order button').first.click()
            page.wait_for_selector('#connected-po-journey')
            page.go_back()
            page.wait_for_selector('.pq-order')
            page.go_forward()
            page.wait_for_selector('#connected-po-journey')
            assert not errors,errors
            browser.close()
    finally:
        proc.terminate()
        proc.wait()
