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
            run("go('outstanding')")
            page.select_option('#quantities select','2020-01')
            assert page.locator('#output tbody tr').count()==2
            page.locator('.regions12 label',has_text='West').click()
            assert page.locator('#output tbody tr').count()==1
            assert '500' in page.locator('#output').inner_text()
            with page.expect_download() as download:
                page.click('#quantities button:text-is("Excel")')
            import openpyxl
            with open(download.value.path(),'rb') as book:
                assert openpyxl.load_workbook(book).active.max_row==3
            with page.expect_download() as pdf:
                page.click('#quantities button:text-is("PDF")')
            assert pdf.value.path().read_bytes().startswith(b'%PDF')
            page.click('#quantities button:text-is("Image")')
            assert page.locator('.hpreview img').count()==1
            page.keyboard.press('Escape')
            page.locator('.regions12 label',has_text='Madinah').click()
            page.select_option('#quantities select','late')
            assert page.locator('#output tbody tr').count()==2
            page.select_option('#quantities select','soon')
            assert not page.locator('#output tbody tr').count()
            run("data.today='2020-01-02';go('outstanding')")
            assert page.locator('#output tbody tr').count()==1
            assert 'West' in page.locator('#output tbody').inner_text()
            page.select_option('#quantities select','late')
            assert 'Madinah' in page.locator('#output tbody').inner_text()
            run("refresh()")
            run("go('ledgerView');systemPreferences()")
            page.click('[data-tab=stages]')
            page.click('[data-new]')
            page.locator('[data-field=en]').first.fill('Waiting for site')
            page.locator('[data-field=ar]').first.fill('انتظار الموقع')
            page.locator('[data-field=ticket]').first.check()
            page.click('#settings5 [data-save]')
            page.wait_for_selector('#settings5',state='detached')
            page.locator('#ledger9 td:first-child button').first.click()
            page.fill('.ledgerForm10 input[name=ticket]','12345')
            page.click('.ledgerForm10 button')
            page.wait_for_selector('#ledger9 button:has-text("Waiting for site")')
            page.route('**/api/odoo',lambda route:route.fulfill(json={'scope':{'suffix':'E'},'rows':[dict(item='RIM-70',batch='B123',old=12345,qty=500,mfg='2026-01-01',expiry='2030-12-31',state='Change',reserved=30)],'total':500}))
            run("drawOdoo(document.querySelector('main'),new File(['sample'],'test.xlsx'))")
            page.wait_for_selector('.o-table th')
            for width in (1440,1920):
                page.set_viewport_size({'width':width,'height':900})
                assert page.evaluate("""[6,7,8,9].every(i=>{
                    let styles=s=>getComputedStyle(document.querySelector('.o-table '+s+':nth-child('+i+')')).textAlign;
                    return styles('th')===styles('td')
                })""")
            snap('odoo12')
            run("toggleLang()")
            run("drawOdoo(document.querySelector('main'),new File(['sample'],'test.xlsx'))")
            assert page.locator('.o-table th').count()==10
            assert page.evaluate("getComputedStyle(document.querySelector('.o-table th:nth-child(6)')).textAlign===getComputedStyle(document.querySelector('.o-table td:nth-child(6)')).textAlign")
            run("toggleLang()")
            run("go('reports')")
            snap('library4')
            from pypdf import PdfReader
            assert "Weekly report" not in page.locator("main").inner_text()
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
            assert not page.locator('#checkin4,.studio-side').count()
            run('openPO(1)')
            snap('po4')
            for k in ['orders','deliveries','inventory','overview','payments']:
                run("go('reports');switchReport('"+k+"')")
                print(k,page.locator('main').inner_text()[:120])
            for k in page.locator('[data-nav]').evaluate_all('els=>els.map(e=>e.dataset.nav)'):
                run("go('"+k+"')")
                print(k,page.locator('main').inner_text()[:110],flush=True)
            page.set_viewport_size({'width':390,'height':844})
            run("toggleLang();go('ledgerView')")
            snap("ar4")
            assert page.evaluate('document.documentElement.scrollWidth')<=390
            assert not errors,errors
    finally:
        proc.terminate()
        proc.wait()
