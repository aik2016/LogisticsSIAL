"""Read and compare a merged NUPCO ASN and Sial invoice without booking stock."""
import re
from datetime import datetime
from booking_documents import read_asn

PO_RE = re.compile(r'\b(?:300\d{7}|4[36]00\d{6})\b')
DATE_RE = r'\d{2}-\d{2}-\d{4}'

def norm_date(value):
    try: return datetime.strptime(value, '%d-%m-%Y').date().isoformat()
    except ValueError: return value

def compare_full_invoice(text):
    pages=text.split('\f')
    asn_pages=[p for p in pages if 'BATCH NUMBER' in p.upper() and 'MANUFACTURING DATE' in p.upper()]
    invoice_pages=[p for p in pages if ('TAX INVOICE' in p.upper() or 'MFG DATE:' in p.upper() or ('MANUFACTURE' in p.upper() and 'BATCH NO' in p.upper()) or re.search(r'\b(?:INV/\d{4}/\d+|[MT]-INV-\d{4}-\d+)\b',p,re.I)) and not ('BATCH NUMBER' in p.upper() and 'MANUFACTURING DATE' in p.upper())]
    asn=read_asn('\n'.join(asn_pages)) if asn_pages else {'po':'','lines':[],'asn':''}
    all_pos=set(PO_RE.findall(text))
    # VAT and supplier identifiers can resemble PO numbers; rely on labeled ASN/PO fields.
    invoice_pos=set(PO_RE.findall('\n'.join(invoice_pages)))
    po=asn['po'] or (next(iter(all_pos)) if len(all_pos)==1 else '')
    asn_lots=[]
    for line in asn['lines']:
        for b in line['batches']:
            asn_lots.append({'item':line['item'],'batch':b['batch'],'quantity':b['quantity'],'manufactured':norm_date(b['manufactured']),'expires':norm_date(b['expires']),'line_booked':line['booked']})
    invoice_lots=[]
    for page in invoice_pages:
        for raw in page.splitlines():
            m=re.search(r'\b(\d{8,}[A-Z]?)\s+\d{4,5}\s+(?:\S*\s+)?('+DATE_RE+r')\s+('+DATE_RE+r')\s+\S+\s+([\d,]+)\s*/\s*EA\b',raw)
            if m:
                item_match=re.search(r'\b(?:RIMZP|RIM|RIB|CTND)-\d+\b',page,re.I)
                invoice_lots.append({'item':item_match[0].upper() if item_match else '', 'batch':m[1], 'manufactured':norm_date(m[2]),'expires':norm_date(m[3]),'quantity':int(m[4].replace(',',''))})
        for m in re.finditer(r'Batch No:\s*(\S+)\s*\|\s*MFG Date:\s*('+DATE_RE+r')\s*\|\s*Exp\.\s*Date:\s*('+DATE_RE+r')',page,re.I):
            if any(x['batch']==m[1] and x['quantity'] is not None for x in invoice_lots):continue
            item_match=re.search(r'\b(?:RIMZP|RIM|RIB|CTND)-\d+\b',page,re.I)
            qty_match=re.search(r'\b([\d,]+)(?:\.00)?\s*/\s*EA\b',page)
            invoice_lots.append({'item':item_match[0].upper() if item_match else '', 'batch':m[1],'manufactured':norm_date(m[2]),'expires':norm_date(m[3]),'quantity':int(qty_match[1].replace(',','')) if qty_match else None})
    invoice_lots=[x for x in invoice_lots if x['quantity'] is not None or not any(y['batch']==x['batch'] and y['quantity'] is not None for y in invoice_lots)]
    # Odoo invoices often put the lot number in a separate description line. Record
    # its presence on an invoice page even when OCR cannot read its dates or quantity.
    invoice_text='\n'.join(invoice_pages)
    for lot in asn_lots:
        batch=lot['batch']
        if not any(x['batch']==batch for x in invoice_lots) and re.search(r'(?<![A-Z0-9])'+re.escape(batch)+r'(?![A-Z0-9])',invoice_text,re.I):
            invoice_lots.append({'item':None,'batch':batch,'manufactured':None,'expires':None,'quantity':None})
    issues=[]
    if not asn_lots:issues.append('ASN batch lines could not be read')
    if not invoice_lots:issues.append('Sial invoice batch lines could not be read')
    if not po:issues.append('PO number is missing or ambiguous')
    if invoice_pos and po not in invoice_pos:issues.append('ASN and invoice PO numbers differ')
    for lot in asn_lots:
        matches=[x for x in invoice_lots if x['batch']==lot['batch']]
        if len(matches)!=1:issues.append(f"Could not verify batch {lot['batch']} on the Sial invoice from this PDF. Check the invoice page manually.");continue
        other=matches[0]
        for key in ('item','quantity','manufactured','expires'):
            if other[key] is None:issues.append(f"Batch {lot['batch']} appears on the Sial invoice, but its {key} could not be read. Check the invoice page.")
            elif lot[key]!=other[key]:issues.append(f"Batch {lot['batch']}: {key} differs (ASN {lot[key]}, invoice {other[key]})")
    for lot in invoice_lots:
        if not any(x['batch']==lot['batch'] for x in asn_lots):issues.append(f"Invoice batch {lot['batch']} is missing from ASN")
    # ASN 'Booked QTY' may be a pre-shipment PO balance; batch rows describe this shipment.
    return {'po':po,'asn':asn.get('asn',''),'asn_lots':asn_lots,'invoice_lots':invoice_lots,'issues':list(dict.fromkeys(issues)),'matched':not issues}
