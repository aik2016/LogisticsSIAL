from io import BytesIO
from openpyxl import Workbook

def workbook(rows):
    b=Workbook()
    s=b.create_sheet('History')
    s.append(['Payment Advice'])
    s.append(['Fiscal Year','Payment Document','Document NO','Invoice NO','Posting Date','Document Date','Reference','Amount','Currency','Purchase Doc.','Text'])
    for row in rows:s.append(row)
    buf=BytesIO()
    b.save(buf)
    return buf.getvalue()

sample=workbook([[2026,2002498461,5101832596,5107439538,'10.09.2026','10.07.2026','N006',81.25,'SAR',4600175724,'N006']])
