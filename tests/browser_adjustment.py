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
    moved = []
    with app.db() as c:
        c.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('admin',?,1)",(auth.hash_password('example-password'),))
        c.execute("INSERT INTO pos(number,kind,region,added_from_pdf) VALUES('4600175724','tender','Madinah',1)")
        c.execute("INSERT INTO items(code) VALUES('RIM-75')")
        c.execute("INSERT INTO po_lines(po_id,line_no,item_code,quantity,due_date) VALUES(1,'1','RIM-75',3000,'2029-01-01')")
        for n in range(2):
            c.execute("INSERT INTO batches(item_code,batch_no,quantity,expiry_date,mfg_date) VALUES('RIM-75',?,30,'2030-02-01','2025-02-02')",(f'BB{n}',))
            files.append(f'{folder}/shipment-{n}.pdf')
            pdf=Canvas(files[-1])
            lines=f"""ASN ID: 5060-261212-6395{n:02}
Status: Approved
PO Number: 4600175724
Ship To: MOH Madinah
Delivery Date: 14-12-2028
Invoice Number: T-INV-2026-{n:05}
RIM-75
00001 x x x 01-01-2029 3000 100 2900
BB{n} 100 02-02-2025 01-02-2030 EA 100%"""
            for j,line in enumerate(lines.splitlines()):
                pdf.drawString(50,750-j*18,line)
            pdf.save()
            moved.append(f'{folder}/new-{n}.pdf')
            pdf=Canvas(moved[-1])
            for j,line in enumerate(lines.replace('14-12-2028','16-12-2028').splitlines()):
                pdf.drawString(50,750-j*18,line)
            pdf.save()
        c.execute("DELETE FROM batches WHERE batch_no='BB1'")
    url='http://127.0.0.1:8236'
    def start():
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port','8236','--log-level','warning'],cwd=root)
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
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(url)
            page.fill('[name=username]','admin')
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

            page.set_default_timeout(9000)
            page.screenshot(path='/tmp/desk6.png')
            page.set_input_files('#fq input[type=file]',files)
            page.wait_for_selector('#fq input[type=file]:enabled',state='attached')
            page.screenshot(path='/tmp/desk6b.png',full_page=True)
            for idx in [0,1]:
                page.click('[onclick="follow.expand8('+str(idx)+')"] >> nth=0')
                page.click('[onclick="follow.resolve('+str(idx)+')"]')
                page.check('.check6 input')
                page.click('#workspace-dialog .primary')
                page.wait_for_selector('[onclick="follow.resolve('+str(idx)+')"]',state='detached')
                page.wait_for_selector('#fq input[type=file]:enabled',state='attached')
            assert page.evaluate("view")=='imports'
            with app.db() as c:
                assert sum(x[0] for x in c.execute('select quantity from batches'))==200
                assert sum(x[0] for x in c.execute('select quantity from asn_stock_adjustment'))==170
                assert sum(x[0] for x in c.execute('select quantity from invoice_lines'))==200
            page.set_input_files('#fq input[type=file]',moved)
            page.wait_for_function("document.querySelectorAll('.record8 .state5').length===2")
            page.once('dialog',lambda x:x.accept())
            page.click('[onclick="follow.approve(-2)"]')
            page.wait_for_selector('[onclick="follow.approve(-2)"]',state='detached')
            page.wait_for_selector('#fq input[type=file]:enabled',state='attached')
            with app.db() as c:
                assert c.execute("select count(*) from invoices where asn_date='2028-12-16'").fetchone()[0]==2
                assert c.execute("select sum(quantity) from invoice_lines").fetchone()[0]==200
                assert c.execute("select sum(quantity) from asn_stock_adjustment").fetchone()[0]==170
            page.evaluate('desk6.activity()')
            page.wait_for_selector('.export6 button')
            with page.expect_download() as dl:
                page.locator('.export6 button').first.click()
            dl.value.save_as('/tmp/asns6.png')
            page.keyboard.press('Escape')
            assert page.evaluate("api('reports/weekly?rolling=true&week='+data.today).then(r=>r.accepted.filter(x=>x.ASN).length)") == 2
            page.route('**/api/po-pdf/bulk-approve',lambda route:route.fulfill(json={'po_count':1,'po_numbers':['4600175724'],'documents_added':1,'duplicates_skipped':0}))
            page.once('dialog',lambda x:x.accept())
            page.evaluate("async()=>{previewState={kind:'pdf',files:[new File(['x'],'po.pdf')],fingerprints:[]}; await approvePDFs()}")
            page.wait_for_selector('.receipt6')
            assert page.evaluate('view')=='imports'
            page.evaluate("go('ledgerView')")
            page.wait_for_selector('#ledger9 tbody td')
            for width in (1440,1280,390):
                page.set_viewport_size({'width':width,'height':850})
                assert page.evaluate('document.documentElement.scrollWidth')<=width
                assert page.locator('#ledger9 tbody').inner_text().count('5060-261212-6395')==2
                assert '16.12.2028' in page.locator('#ledger9 tbody').inner_text()
            page.set_viewport_size({'width':1440,'height':900})
            page.evaluate("go('inventory')")
            page.wait_for_selector('.plan6')
            with app.db() as c:
                c.execute("UPDATE invoices SET asn_date='2020-01-05'")
            page.evaluate("go('control')")
            page.wait_for_selector('#due7 button')
            page.click('#due7 button')
            page.wait_for_selector('.fbox summary')
            page.locator('.fbox summary').first.click()
            page.locator('[onclick*="follow.outcome"]').first.click()
            page.fill('#workspace-dialog [name=delivery]','2029-01-02')
            page.fill('#workspace-dialog [name=reason]','New appointment')
            page.click('#workspace-dialog form button')
            page.wait_for_selector('#workspace-dialog',state='hidden')
            page.wait_for_function("document.querySelectorAll('[onclick*=outcome]').length===2")
            page.evaluate("api('follow/outcome/2','POST',{previous:'2020-01-05',decision:'cancel',confirmed:true,reason:'Test'})")
            with app.db() as c:
                assert c.execute('select asn_date from invoices where id=1').fetchone()[0]=='2029-01-02'
                assert c.execute('select status from invoices where id=2').fetchone()[0]=='cancelled'
                assert c.execute('select sum(quantity) from batches').fetchone()[0]==200
            assert not errors,errors
    finally:
        proc.terminate()
        proc.wait()
