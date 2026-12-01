import unittest
from full_invoice import compare_full_invoice


class FullInvoiceComparisonTest(unittest.TestCase):
    def test_separate_odoo_lot_line_is_recognized_without_inventing_values(self):
        text = '''ASN ID: 5060-261130-625858
PO Number: 3001402439
CTND-200
00010 x x x 01-12-2026 39500 39500 0
BATCH NUMBER MANUFACTURING DATE
122604011E 39500 25-04-2026 24-04-2031 EA 100%
\fSial Medical Tax Invoice INV/2026/00005
PO Number: 3001402439
Product: CTND-200
Lot number: 122604011E
'''
        result = compare_full_invoice(text)
        self.assertEqual(result['invoice_lots'][0]['batch'], '122604011E')
        self.assertNotIn('Could not verify batch 122604011E', ' '.join(result['issues']))
        self.assertTrue(any('quantity could not be read' in issue for issue in result['issues']))

    def test_asn_only_batch_is_not_mistaken_for_invoice_evidence(self):
        text = '''ASN ID: 5060-261130-625858
PO Number: 3001402439
CTND-200
00010 x x x 01-12-2026 39500 39500 0
BATCH NUMBER MANUFACTURING DATE
122604011E 39500 25-04-2026 24-04-2031 EA 100%
\fSial Medical Tax Invoice INV/2026/00005
PO Number: 3001402439
'''
        result = compare_full_invoice(text)
        self.assertTrue(any('Could not verify batch 122604011E' in issue for issue in result['issues']))


if __name__ == '__main__':
    unittest.main()
