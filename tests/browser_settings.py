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
        c.execute("DELETE FROM users WHERE username='admin'")
        c.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('admin',?,1)",(auth.hash_password('example-password'),))
        c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('4600175724','tender','Madinah',1)")
        c.execute("INSERT INTO items(code) VALUES('RIM-75')")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(1,'1','RIM-75',3000,'2029-01-01')")
        c.execute("UPDATE po_lines SET due_date='2020-01-01'")
        c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('4600175725','tender','West',1)")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(2,'1','RIM-75',500,'2020-01-02')")
        import release_ops
        day=str(release_ops.completed_week(__import__('system_settings').settings(c)))
        c.execute("INSERT INTO invoices(number,po_id,status) VALUES('TEST-INV',1,'gr_issued')")
        c.execute("INSERT INTO gr_postings(number,invoice,supplier_ref,posting_date) VALUES('5001234567',1,'TEST-INV',?)",(day,))
    url='http://127.0.0.1:8224'
    def start():
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port','8224','--log-level','warning'],cwd=root)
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
            page.fill('[name=username]','admin')
            page.fill('[name=password]','example-password')
            page.press('[name=password]','Enter')
            page.wait_for_selector('[data-nav=imports]')
            page.set_default_timeout(4000)

            page.on('response',lambda r: print('failed',r.status,r.url) if r.status>=400 else None)
            def run(js):
                page.evaluate(js)
                page.wait_for_timeout(350)

            run("if(lang!=='en')toggleLang();go('admin')")
            page.click('[onclick="systemPreferences()"]')
            page.wait_for_selector('#settings5 [data-key=weekly]')
            page.screenshot(path='/tmp/settings5.png')
            for key in ['asn','inventory','layout','alerts','access','history','reports']:
                page.click('#settings5 [data-tab='+key+']')
            page.click('[data-key=weekly]')
            page.click('[data-save]')
            page.wait_for_function("!policy().weekly")
            assert page.evaluate("api('reports/weekly').then(()=>false).catch(()=>true)")
            run("toggleLang();go('admin')")
            page.set_viewport_size({'width':390,'height':844})
            page.click('[onclick="systemPreferences()"]')
            page.click('[data-key=weekly]')
            page.screenshot(path='/tmp/mobile5.png')
            page.click('[data-save]')
            page.wait_for_function("policy().weekly")
            run('weeklyPage()')
            page.click('.invoice5 summary')
            page.select_option('.invoice5 select','no')
            page.wait_for_selector('.invoice5 select:enabled')
            run('weeklyPage()')
            page.click('.invoice5 summary')
            assert page.input_value('.invoice5 select')=='no'
            assert page.evaluate("api('reports/weekly?ar=false').then(r=>r.tables['Invoice uploads'][1][4])")=='Not uploaded'
            with app.db() as c:
                assert c.execute('SELECT status FROM invoices').fetchone()[0]=='gr_issued'
            with page.expect_download() as dl:
                page.click('#pdf')
            assert dl.value.path().read_bytes().startswith(b'%PDF')
            assert not errors,errors
    finally:
        proc.terminate()
        proc.wait()
