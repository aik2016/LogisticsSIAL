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
    url='http://127.0.0.1:8225'
    def start():
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port','8225','--log-level','warning'],cwd=root)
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
            page.evaluate("go('admin')")
            page.wait_for_selector('[onclick="editWords()"]')
            page.evaluate("editWords(AR.control)")
            page.fill('#wordRows input >> nth=0','اختبار')
            page.click('#wordEditor .primary')
            page.wait_for_selector('#wordEditor',state='hidden')
            page.evaluate("go('reports')")
            page.wait_for_selector('#studioResult table')
            assert '4600175724' in page.inner_text('#studioResult')
            page.select_option('#studioFilters select[name=kind]','delivered')
            page.evaluate('toggleLang()')
            page.select_option('#studioFilters select[name=kind]','changes')
            page.evaluate("go('imports')")
            sample=browser.new_page(viewport={'width':1800,'height':140})
            sample.set_content('<div style="font:26px Arial;padding:22px">Payment Advice<br>2026 2002498461 5101832596 5107439538 10.09.2026 10.07.2026 N006 81.25 SAR 4600175724 N006</div>')
            page.set_input_files('#fq input[type=file]',dict(name='test.png',mimeType='image/png',buffer=sample.screenshot()))
            page.locator('.doc-entry-row button').first.click()
            page.wait_for_selector('#payrows textarea')
            page.fill('#payrows textarea','2026 2002498461 5101832596 5107439538 10.09.2026 10.07.2026 N006 81.25 SAR 4600175724 N006')
            page.click('#reRead')
            page.check('#payrows [type=checkbox]')
            page.fill('#payrows [type=number]','100')
            page.click('#postRows')
            page.wait_for_selector('#ledger[open] tbody tr')
            assert not errors,errors
            browser.close()
    finally:
        proc.terminate()
        proc.wait()
