"""Natural amount requests preserve field identity and do not accept a date instead."""
import unittest
from documents import parse
from evidence import guarded_evidence
from evaluation.synthetic_money_requests import cases


class MoneyRequestTests(unittest.TestCase):
    def test_predeclared_development_requests(self):
        for row in cases("development"):
            blocks,_=parse("synthetic.txt",row["source"].encode())
            with self.subTest(case=row["name"]):
                offers,_=guarded_evidence(row["question"],blocks,source_blocks=blocks)
                self.assertEqual([offer["quote"] for offer in offers],[row["expected_quote"]] if row["expected_quote"] else [])

    def test_contract_total_noun_is_not_the_deposit_fee(self):
        blocks,_=parse("synthetic.txt","구매자의 계약금은 18,000원이다.".encode())
        self.assertEqual(guarded_evidence("구매자의 계약금액은 얼마인가요?",blocks,source_blocks=blocks)[0],[])

    def test_source_context_does_not_turn_an_amount_request_into_inspection(self):
        blocks,_=parse("synthetic.txt","구매자는 2293-04-17까지 보증금을 납부한다.".encode())
        self.assertEqual(guarded_evidence("원문에서 구매자의 보증금 금액 알려줘",blocks,source_blocks=blocks)[0],[])


if __name__=="__main__":
    unittest.main()
