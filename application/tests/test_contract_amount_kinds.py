"""Do not collapse distinct named contract prices, deposits, and billing values."""
import unittest
from documents import parse
from evidence import guarded_evidence
from evaluation.synthetic_contract_amount_kinds import cases


class ContractAmountKindTests(unittest.TestCase):
    def test_predeclared_development_contract_amounts(self):
        for row in cases('development'):
            blocks,_=parse('synthetic.txt',row['source'].encode())
            with self.subTest(case=row['name']):
                offers,_=guarded_evidence(row['question'],blocks,source_blocks=blocks)
                self.assertEqual([offer['quote'] for offer in offers],[row['expected_quote']] if row['expected_quote'] else [])

    def test_contract_price_is_not_a_deposit_and_neither_implies_tax_calculation(self):
        blocks,_=parse('synthetic.txt','구매자의 계약금액은 180,000원이다.'.encode())
        for question in ('구매자의 계약금은 얼마인가요?','구매자의 부가세를 더한 계약금액은 얼마인가요?'):
            self.assertEqual(guarded_evidence(question,blocks,source_blocks=blocks)[0],[])

    def test_named_billing_values_need_their_own_stated_label(self):
        blocks,_=parse('synthetic.txt','구매자의 공급가액은 180,000원이다.'.encode())
        self.assertEqual(guarded_evidence('구매자의 부가세액은 얼마인가요?',blocks,source_blocks=blocks)[0],[])


if __name__=='__main__':
    unittest.main()
