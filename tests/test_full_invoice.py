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
        self.assertTrue(any('total quantity could not be read' in issue for issue in result['issues']))
        self.assertFalse(any('its item' in issue or 'its manufactured' in issue for issue in result['issues']))

    def test_total_matches_without_per_batch_invoice_quantities(self):
        text = '''ASN ID: 5060-261130-625858
PO Number: 3001402439
CTND-200
00010 x x x 01-12-2026 39500 39500 0
BATCH NUMBER MANUFACTURING DATE
122604011E 20000 25-04-2026 24-04-2031 EA 100%
122604012E 19500 25-04-2026 24-04-2031 EA 100%
\fSial Medical Tax Invoice INV/2026/00005
PO Number: 3001402439
SR 33,180.00 SR 0.00 SR 0.84 الوحدات39,500.00 [CTND-200]
Lot number: 122604011E
Lot number: 122604012E
'''
        result = compare_full_invoice(text)
        self.assertEqual((result['asn_total'], result['invoice_total']), (39500, 39500))
        self.assertTrue(result['matched'], result['issues'])

    def test_total_difference_is_reported_once(self):
        text = '''ASN ID: 5060-261130-625858
PO Number: 3001402439
CTND-200
00010 x x x 01-12-2026 39500 39500 0
BATCH NUMBER MANUFACTURING DATE
122604011E 39500 25-04-2026 24-04-2031 EA 100%
\fSial Medical Tax Invoice INV/2026/00005
PO Number: 3001402439
SR 33,180.00 SR 0.00 SR 0.84 الوحدات39,000.00 [CTND-200]
Lot number: 122604011E
'''
        result = compare_full_invoice(text)
        self.assertEqual([x for x in result['issues'] if 'quantity' in x.lower()], ['Total shipment quantity differs (ASN 39,500 pcs, Sial invoice 39,000 pcs)'])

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
