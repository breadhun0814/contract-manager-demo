"""Composite financial questions require both validated values in one bounded quote."""
import unittest

from documents import parse
from evidence import guarded_evidence, mixed_money_question
from evaluation.synthetic_money_deadline import cases


class MoneyDeadlineTests(unittest.TestCase):
    def inspect(self, source, question):
        blocks, _ = parse("synthetic.txt", source.encode())
        return guarded_evidence(question, blocks, source_blocks=blocks)

    def test_predeclared_development_joint_answers(self):
        for row in cases("development"):
            with self.subTest(case=row["name"]):
                offers, refs = self.inspect(row["source"], row["question"])
                self.assertEqual([(offer["quote"], offer["id"]) for offer in offers],
                                 [(row["expected_quote"], row["expected_ref_ids"][0])] if row["expected_quote"] else [])
                self.assertTrue(set(row["required_review_ids"]).issubset({ref["id"] for ref in refs}))

    def test_time_windows_do_not_become_monetary_how_much_requests(self):
        for question in ("구매자의 보증금은 얼마 안에 납부하나요?", "구매자의 보증금 납부 기간은 얼마 동안인가요?",
                         "구매자의 보증금 납부 기한은?"):
            self.assertFalse(mixed_money_question(question))

    def test_separate_paragraphs_are_not_concatenated_into_an_invented_quote(self):
        source = "구매자의 보증금은 18,000원이다.\n구매자는 2289-04-17까지 보증금을 납부한다."
        self.assertEqual(self.inspect(source, "구매자의 보증금 금액과 납부기한은?")[0], [])

    def test_a_long_composite_paragraph_cannot_hide_a_date_outside_the_quote(self):
        source = "구매자의 보증금은 18,000원이다. " + "원본 대조 기록 " * 60 + "구매자는 2289-04-17까지 보증금을 납부한다."
        self.assertEqual(self.inspect(source, "구매자의 보증금 금액과 납부기한은?")[0], [])


if __name__ == "__main__":
    unittest.main()
