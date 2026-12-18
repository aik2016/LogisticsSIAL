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
        c.execute("UPDATE pos SET address='MOH - Aseer Health Directorate - Asser'")
        for idx in range(2,5):
            c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(1,?,'RIM-75',1200,?)",(str(idx),f'2027-01-0{idx}'))
    url='http://127.0.0.1:8197'
    def start():
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port','8197','--log-level','warning'],cwd=root)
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
            page.on('pageerror', lambda error: print('JS:',error))
            page.goto(url)
            page.fill('[name=username]','demo')
            page.fill('[name=password]','example-password')
            page.press('[name=password]','Enter')
            page.wait_for_selector('[data-nav=shipments]')
            page.set_default_timeout(4000)
            page.wait_for_selector('#today-board .fcards button')
            assert page.locator('html').get_attribute('dir')=='rtl'
            page.evaluate("go('open')")
            page.wait_for_selector('.pq-order')
            for lang in ['ar','en']:
                for width in [1440,1024,390,320]:
                    page.set_viewport_size(dict(width=width,height=800))
                    page.wait_for_timeout(150)
                    check=page.locator('.pq input[type=checkbox]').first
                    check.check()
                    assert page.locator('.pq-assign').is_visible()
                    assert page.evaluate("document.documentElement.scrollWidth")<=width
                    assert page.evaluate("""[...document.querySelectorAll('.pq button')].every(b=>
                        b.scrollWidth<=b.clientWidth+2 && getComputedStyle(b).whiteSpace==='nowrap')""")
                    check.uncheck()
                    assert not page.locator('.pq-assign').is_visible()
                    page.locator('.pq-lines summary').click()
                    assert page.locator('.pq-line:visible').count()>=5
                    page.locator('.pq-lines summary').click()
                page.evaluate('toggleLang()')
            browser.close()
    finally:
        proc.terminate()
        proc.wait()
