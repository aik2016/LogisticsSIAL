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
        for n in range(30):
            c.execute("INSERT INTO batches(item_code,batch_no,quantity,expiry_date,mfg_date) VALUES('RIM-75',?,100,'2030-02-01','2025-02-02')",(f'BB{n}',))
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
            page.wait_for_selector('[data-nav=imports]')
            page.evaluate('follow.inbox()')
            page.wait_for_selector('#fq')
            assert page.locator('html').get_attribute('dir')=='rtl'
            page.set_viewport_size({'width':390,'height':820})
            assert page.evaluate('document.documentElement.scrollWidth')<=390
            page.evaluate('toggleLang()')
            page.set_viewport_size({'width':1440,'height':900})
            page.get_by_text('Review first',exact=True).click()
            page.set_input_files('#fq input[type=file]', files[:15])
            page.wait_for_selector('#fq input[type=file]:enabled',state='attached',timeout=90000)
            for w,h in [(1440,900),(1280,800),(390,820)]:
                page.set_viewport_size({'width':w,'height':h})
                if w>=1280:
                    assert page.evaluate("Array.from(document.querySelectorAll('.record8')).filter(e=>e.getBoundingClientRect().bottom<=innerHeight).length")>=10
                page.screenshot(path=f'/tmp/q{w}.png')
            page.set_viewport_size({'width':1440,'height':900})
            page.fill('#term8','639501')
            assert page.locator('.record8').count()==1
            page.fill('#term8','')
            page.evaluate('toggleLang()')
            page.wait_for_selector('.record8')
            page.screenshot(path='/tmp/ar8.png')
            page.evaluate('toggleLang()')
            page.get_by_text('Auto-approve verified',exact=True).click()
            page.set_input_files('#fq input[type=file]', files)
            page.wait_for_selector('#fq input[type=file]:enabled',state='attached',timeout=90000)
            print(page.locator('#fq').inner_text()[:1400],flush=True)
            assert page.locator('.asn-row.done').count()==0
            page.wait_for_function("document.querySelectorAll('.asn-row.done').length===0")
            page.wait_for_selector('#fq input[type=file]:enabled',state='attached')
            page.set_input_files('#fq input[type=file]',files[:1])
            page.wait_for_selector('.asn-row.duplicate')
            proc.terminate()
            proc.wait()
            proc=start()
            page.reload()
            page.wait_for_selector('[data-nav=imports]')
            page.evaluate('follow.inbox()')
            page.locator('[data-inbox] button').click()
            page.wait_for_function("document.querySelectorAll('.asn-row.done').length===0")
            from openpyxl import Workbook
            workbook=Workbook()
            workbook.active.append(['Item','Batch','Expiry','Quantity'])
            workbook.active.append(['RIM-75','BB1','2030-02-01',888])
            sheet=folder+'/sample.xlsx'
            workbook.save(sheet)
            with app.db() as c:
                c.execute("UPDATE pos SET customer='Manually edited',address='Protected site' WHERE id=1")
            assert page.locator('#fq input[type=file]').count()==1
            assert not page.locator('.upload-mode-switch').count()
            page.get_by_text('Review first',exact=True).click()
            page.set_input_files('#fq input[type=file]',[files[0],sheet])
            page.wait_for_selector('#fq input[type=file]:enabled',state='attached')
            page.wait_for_selector('.asn-row.duplicate')
            page.get_by_text('Open review',exact=True).click()
            page.wait_for_selector('#upload-review select')
            page.select_option('#dc-kind','GR')
            page.set_input_files('#fq input[type=file]',files[1])
            page.wait_for_selector('.dc-file select')
            assert page.locator('.dc-file select').input_value()=='GR'
            page.select_option('.dc-file select','ASN')
            page.wait_for_selector('.asn-row.duplicate')
            page.select_option('#dc-kind','')
            page.set_viewport_size({'width':390,'height':820})
            assert page.evaluate('document.documentElement.scrollWidth')<=390
            with app.db() as c:
                assert tuple(c.execute("SELECT customer,address FROM pos WHERE id=1").fetchone())==('Manually edited','Protected site')
                assert c.execute("SELECT count(*) FROM upload_reviews WHERE state!='completed'").fetchone()[0]==2
            amended=folder+'/change.pdf'
            pdf=Canvas(amended)
            pdf.drawString(50,750,'NUPCO PO 4600175724')
            pdf.drawString(50,710,'Following changes are done in PO:')
            pdf.save()
            page.set_input_files('#fq input[type=file]',amended)
            page.wait_for_selector('.dc-file select')
            assert page.locator('.dc-file select').input_value()=='revision'
            page.get_by_text('Open review',exact=True).click()
            page.wait_for_selector('#amendment-result')
            browser.close()
        with app.db() as c:
            assert c.execute('SELECT count(*) FROM invoices').fetchone()[0]==30
            assert c.execute('SELECT sum(quantity) FROM invoice_lines').fetchone()[0]==3000
            assert c.execute('SELECT sum(quantity) FROM batches').fetchone()[0]==3000
            assert c.execute('SELECT due_date FROM po_lines').fetchone()[0]=='2029-01-01'
    finally:
        proc.terminate()
        proc.wait()
