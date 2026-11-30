import unittest

from documents import parse
from evidence import amount_question, guarded_evidence
from evaluation.synthetic_money_units import cases


class MoneyUnitsTests(unittest.TestCase):
    def offers(self, source, question):
        blocks, _ = parse('synthetic.txt', source.encode())
        return guarded_evidence(question, blocks, source_blocks=blocks)[0]

    def test_predeclared_development(self):
        for row in cases('development'):
            with self.subTest(row['name']):
                offers = self.offers(row['source'], row['question'])
                self.assertEqual([offer['quote'] for offer in offers], [row['expected_quote']] if row['expected_quote'] else [])

    def test_generic_dollar_sign_does_not_establish_explicit_usd(self):
        raw = '구매자의 보증금은 $125.50이다.'
        self.assertTrue(self.offers(raw, '구매자의 보증금은 몇 달러인가요?'))
        self.assertFalse(self.offers(raw, '구매자의 보증금은 USD로 얼마인가요?'))

    def test_symbols_and_ratio_are_preserved_without_conversion(self):
        for value, unit in [('₩125,000', '원'), ('€125.50', '유로'), ('기준금액의 5%', '퍼센트')]:
            raw = f'구매자의 보증금은 {value}로 정한다.'
            question = f'구매자의 보증금은 몇 {unit}인가요?'
            self.assertTrue(amount_question(question))
            self.assertTrue(self.offers(raw, question))

    def test_unit_binding_ignores_unrelated_fee_and_source_requests(self):
        raw = '구매자의 보증금은 100 USD이며 수리비는 125,000원이다.'
        self.assertTrue(self.offers(raw, '구매자의 보증금은 몇 달러인가요?'))
        self.assertFalse(self.offers(raw, '구매자의 보증금은 몇 원인가요?'))
        self.assertFalse(amount_question('달러로 적힌 보증금 원문을 보여줘'))

    def test_multiple_requested_units_do_not_trigger_exchange(self):
        raw = '구매자의 보증금은 125,000원이다.'
        self.assertFalse(self.offers(raw, '구매자의 보증금은 몇 원이고 몇 달러인가요?'))
