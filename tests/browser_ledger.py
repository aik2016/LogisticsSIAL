"""Exercise the actual UI, API and SQLite book in a disposable environment."""
import os, sys, tempfile, subprocess, time, urllib.request, shutil
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
with tempfile.TemporaryDirectory() as folder:
    os.environ.update(LOGISTICS_DB=folder+'/test.db', LOGISTICS_DOCUMENTS=folder+'/files', COOKIE_SECURE='0')
    import app, auth
    files = []
    with app.db() as c:
        c.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('demo',?,1)",(auth.hash_password('example-password'),))
        c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('4600175724','tender','Madinah',1)")
        c.execute("INSERT INTO items(code) VALUES('RIM-75')")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(1,'1','RIM-75',3000,'2029-01-01')")
        c.execute("UPDATE pos SET region='Riyadh',address='MOH Riyadh' WHERE id=1")
        for n in range(1):
            c.execute("INSERT INTO batches(item_code,batch_no,quantity,expiry_date,mfg_date) VALUES('RIM-75',?,100,'2030-02-01','2025-02-02')",(f'BB{n}',))
    url='http://127.0.0.1:8219'
    def start():
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port','8219','--log-level','warning'],cwd=root)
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
            page.wait_for_selector('[data-nav=imports]')
            page.evaluate('follow.inbox()')
            page.wait_for_selector('#fq')
            assert page.locator('html').get_attribute('dir')=='rtl'
            page.set_viewport_size({'width':390,'height':820})
            assert page.evaluate('document.documentElement.scrollWidth')<=390
            page.evaluate('toggleLang()')
            page.set_viewport_size({'width':1440,'height':900})
            page.set_default_timeout(6000)
            page.screenshot(path='/tmp/up10.png')
            page.evaluate("go('ledgerView')")
            page.screenshot(path="/tmp/led11.png")
            page.evaluate('openShortages()')
            page.wait_for_selector('.align11')
            assert '2,900' in page.locator('.align11').inner_text()
            page.screenshot(path='/tmp/gap11.png')
            page.evaluate("go('control')")
            page.screenshot(path='/tmp/home11.png')
            page.evaluate("go('ledgerView')")
            page.click('#ledger9 td:nth-child(4) button')
            page.fill('[aria-label="ASN ID"]','5060-000001')
            page.fill('[aria-label="ASN date"]','2028-10-02')
            page.click('[title=Save]')
            page.wait_for_selector('text=5060-000001')
            page.click('#ledger9 td:first-child button')
            page.fill('.ledgerForm10 [name=ref]','T0001')
            page.select_option('.ledgerForm10 [name=lot]',index=1)
            page.fill('.ledgerForm10 [name=qty]','100')
            page.click('.ledgerForm10 button')
            page.wait_for_selector('.ledgerForm10',state='hidden')
            assert '2,900' in page.locator('#ledger9 tbody').inner_text()
            assert '5060-000001' not in page.locator('#ledger9 tbody').inner_text()
            page.click('[data-tab="8"]')
            page.wait_for_selector('#ledger9 tbody tr')
            assert '2,900' in page.locator('#ledger9 tbody').inner_text()
            assert 'Partial' in page.locator('#ledger9 tbody').inner_text()
            page.click('#ledger9 td:nth-child(3) button')
            page.fill('textarea[name=remarks]','Check stamp')
            page.fill('input[name=ticket]','123456')
            page.click('#workspace-dialog form button')
            page.wait_for_selector('text=123456')
            page.evaluate("api('invoices/1/status','PATCH',{status:'gr_issued',confirmed:true}).then(refresh)")
            page.click('#ledger9 td:first-child button')
            page.click('.ledgerForm10 button')
            page.wait_for_selector('.ledgerForm10',state='hidden')
            page.click('[data-tab="9"]')
            page.wait_for_selector('#ledger9 tbody tr')
            assert '2,900' in page.locator('#ledger9 tbody').inner_text()
            assert '5060-000001' not in page.locator('#ledger9 tbody').inner_text()
            with app.db() as c:
                assert c.execute('SELECT quantity FROM batches').fetchone()[0]==0
                assert c.execute('SELECT status FROM invoices').fetchone()[0]=='uploaded'
    finally:
        proc.terminate()
        proc.wait()
