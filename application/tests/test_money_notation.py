import unittest

from documents import parse
from evidence import _money_value_key, complete_money_quote, guarded_evidence
from evaluation.synthetic_money_notation import cases


class MoneyNotationTests(unittest.TestCase):
    def test_predeclared_development(self):
        for row in cases('development'):
            with self.subTest(row['name']):
                blocks, _ = parse('synthetic.txt', row['source'].encode())
                offers, review = guarded_evidence(row['question'], blocks, source_blocks=blocks)
                self.assertEqual([o['quote'] for o in offers], [row['expected_quote']] if row['expected_quote'] else [])
                self.assertTrue(set(row['required_review_ids']).issubset(r['id'] for r in review))

    def test_exact_strings_do_not_round_large_numbers_or_convert_scale(self):
        left = '1234567890123456789012345678901234567890'
        self.assertEqual(_money_value_key(left+'원'), _money_value_key('KRW +00'+left+'.000'))
        self.assertNotEqual(_money_value_key(left+'원'), _money_value_key(left[:-1]+'1원'))
        self.assertNotEqual(_money_value_key('1만원'), _money_value_key('10000원'))
        self.assertNotEqual(_money_value_key('$125'), _money_value_key('125USD'))

    def test_clipping_cannot_reuse_equivalent_but_incomplete_fraction(self):
        raw = '구매자의 보증금은 $125.500000이다.'
        self.assertFalse(complete_money_quote(raw.split('000')[0], raw))
        self.assertTrue(complete_money_quote(raw, raw))
        self.assertTrue(complete_money_quote(raw.strip(), '  '+raw))

    def test_formula_base_and_nonzero_sign_remain_distinct(self):
        self.assertNotEqual(_money_value_key('5%', '대금의'), _money_value_key('5퍼센트', '잔금의'))
        self.assertNotEqual(_money_value_key('-125원'), _money_value_key('+125원'))
        self.assertEqual(_money_value_key('-0.00원'), _money_value_key('KRW +000'))
