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
        import reconciliation,json
        def record(po,qty,status='Approved'):
            return dict(Purchasing_Document=str(po),Po_Item='0001',Remaining_Qty=str(qty),
                Gr_Qty='0',Ordered_Quantity='3000',Procstate_name=status)
        reconciliation.store(c,'Orders','SAP.xlsx',b'test',[
            record(4600175724,2000),record(4600175725,500),
            record(4600175726,0,'Rejected'),record(4600175727,4000)],'admin')
        c.execute("INSERT INTO batches(item_code,batch_no,mfg_date,expiry_date,quantity) VALUES('RIM-75','262605011E','2026-11-05','2031-12-05',800)")
        source=dict(asn="5060-261228-658735",po="4600175724",invoice="T-INV-00043",status="Creation Pending",
            warehouse="WH",destination="MOH",delivery="2026-12-31",supply="2026-12-28",conflicts=[],
            lots=[dict(line='1',sku="RIM-75",batch="262605011E",qty=800,manufactured="2026-05-13",expiry="2031-05-12")])
        c.execute("INSERT INTO asn_file VALUES('example',?)",(b'%PDF-1.0',))
        c.execute("INSERT INTO appointment(filename,digest,actor,payload) VALUES('example.pdf','example','admin',?)",(json.dumps(source),))
    url='http://127.0.0.1:8214'
    def start():
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port','8214','--log-level','warning'],cwd=root)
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
            def snap(name):
                print(name,page.locator('main').inner_text()[:240],flush=True)
                page.screenshot(path='/tmp/'+name+'.png')
            run("if(lang==='ar')toggleLang()")
            snap('home4')
            run("go('reports')")
            snap('library4')
            run("weeklyPage()")
            snap('week4')
            run('''missingProof=()=>Array.from({length:141},(_,i)=>({number:String(3000000000+i),destination:'University clinic '+i,kind:i%2?'MRR':'RCV'}));drawWeek()''')
            page.click('[data-edit=proof]')
            assert page.locator('.choices4 label').count()==141
            page.click('button[data-all="0"]')
            page.click('button[data-all="1"]')
            page.click('#workspace-dialog .primary')
            page.fill('#add-line textarea','Arrange delivery to Madinah on Thursday.')
            page.click('#add-line .primary')
            snap('brief4')
            with page.expect_download() as dl:
                page.click('#pdf')
            from pypdf import PdfReader
            assert len(PdfReader(dl.value.path()).pages)==1
            run('openShortages()')
            snap('stock4')
            with page.expect_download() as dl:
                page.locator('#needs').locator('..').locator('button',has_text="Excel").click()
            import openpyxl
            with open(dl.value.path(),'rb') as report:
                assert openpyxl.load_workbook(report).active.max_row>=3
            run("go('nup')")
            snap('sap4')
            assert 'Missing PO' in page.locator('#hr').inner_text()
            assert 'Rejected by SAP' in page.locator('#hr').inner_text()
            page.locator('#hr details summary').first.click()
            assert page.locator('#hr').get_by_text('Use SAP quantity').first.is_visible()
            with page.expect_download() as dl:
                page.evaluate('hub.print()')
            assert len(PdfReader(dl.value.path()).pages)>=1
            run("go('imports')")
            run("follow.history()")
            page.locator('.record8 .line8 button').first.click()
            snap('asn4')
            assert page.locator('button',has_text='Fix stock dates').count()==1
            run("follow.edit(0)")
            page.locator('.asn-edit').scroll_into_view_if_needed()
            snap('edit4')
            run('follow.edit(0)')
            page.once('dialog',lambda d:d.accept())
            page.locator('button',has_text='Fix stock dates').click()
            page.wait_for_function("!document.querySelector('[onclick*=\\\"follow.correct\\\"]')")
            with app.db() as c:
                batch=c.execute("SELECT mfg_date,expiry_date,quantity FROM batches WHERE batch_no='262605011E'").fetchone()
                assert tuple(batch)==('2026-05-13','2031-05-12',800)
                assert not c.execute("SELECT 1 FROM invoices").fetchone()
            run('dailyUpdate("2026-01-01")')
            page.fill('#daily4 textarea[name=done]','Checked orders')
            page.click('#daily4 .primary')
            run('openPO(1)')
            snap('po4')
            for k in ['orders','deliveries','inventory','overview','payments','team']:
                run("go('reports');switchReport('"+k+"')")
                print(k,page.locator('main').inner_text()[:120])
            for k in page.locator('[data-nav]').evaluate_all('els=>els.map(e=>e.dataset.nav)'):
                run("go('"+k+"')")
                print(k,page.locator('main').inner_text()[:110],flush=True)
            run("go('studio')")
            snap('assign4')
            page.set_viewport_size({'width':390,'height':844})
            run("toggleLang();weeklyPage()")
            snap("ar4")
            assert page.evaluate('document.documentElement.scrollWidth')<=390
            assert not errors,errors
    finally:
        proc.terminate()
        proc.wait()
