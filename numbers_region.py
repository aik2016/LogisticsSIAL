"""Read the Due and Region Apple Numbers template without executing formulas."""
import io
import tempfile
import zipfile
from fastapi import HTTPException
from openpyxl import Workbook

def convert(raw):
    from numbers_parser import Document
    from updates import REGION_SHEETS
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if len(archive.infolist())>3000 or sum(x.file_size for x in archive.infolist())>64_000_000:
                raise ValueError()
        with tempfile.NamedTemporaryFile(suffix='.numbers') as file:
            file.write(raw)
            file.flush()
            doc=Document(file.name)
            book=Workbook()
            book.remove(book.active)
            for sheet in doc.sheets:
                title=sheet.name.strip()
                if title=='INV-UP':title='INVOICED UP'
                if title not in REGION_SHEETS and title!='INVOICED UP' and not title.startswith('Done'):continue
                if len(sheet.tables)!=1:raise ValueError()
                table=sheet.tables[0]
                if table.num_cols>60 or table.num_rows>20000:raise ValueError()
                ws=book.create_sheet(title)
                for values in table.rows(values_only=True):
                    ws.append([int(x) if isinstance(x,float) and x.is_integer() else x for x in values])
                    for cell in ws[ws.max_row]:
                        if cell.data_type=='f':cell.data_type='s'
            if not set(REGION_SHEETS).union({'INVOICED UP'})<=set(book.sheetnames):raise ValueError()
        output=io.BytesIO()
        book.save(output)
        return output.getvalue()
    except Exception as e:
        raise HTTPException(422,'Check the Due and Region sheets or export from Numbers as Excel.') from e
