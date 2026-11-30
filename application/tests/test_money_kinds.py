"""Aggregate and return amounts require a stated answer kind and matching topics."""
import unittest

from documents import parse
from evidence import guarded_evidence
from evaluation.synthetic_money_kinds import cases


class MoneyKindTests(unittest.TestCase):
    def inspect(self, source, question):
        blocks, _ = parse("synthetic.txt",source.encode())
        return guarded_evidence(question,blocks,source_blocks=blocks)

    def test_predeclared_development_stated_kinds(self):
        for row in cases("development"):
            with self.subTest(case=row["name"]):
                offers,_=self.inspect(row["source"],row["question"])
                self.assertEqual([offer["quote"] for offer in offers],[row["expected_quote"]] if row["expected_quote"] else [])

    def test_refund_money_is_not_the_original_deposit_even_in_joint_questions(self):
        source="구매자의 보증금은 18,000원이며 구매자는 2289-04-17까지 보증금을 납부한다."
        for query in ("구매자의 보증금 반환금액은 얼마인가요?","구매자의 보증금 납부기한과 반환금액은?"):
            self.assertEqual(self.inspect(source,query)[0],[])

    def test_an_unstated_sum_or_difference_is_never_calculated(self):
        source="구매자의 대금은 18,000원이며 보증금은 3,000원이다."
        for query in ("구매자의 대금과 보증금을 더하면 얼마인가요?","구매자의 대금에서 보증금을 빼면 얼마인가요?"):
            self.assertEqual(self.inspect(source,query)[0],[])

    def test_conflicts_are_checked_even_when_later_kind_omits_its_topics(self):
        source="구매자의 보증금 반환액은 18,000원이다.\n구매자의 반환액은 29,000원이다."
        offers,refs=self.inspect(source,"구매자의 보증금 반환액은 얼마인가요?")
        self.assertEqual(offers,[])
        self.assertEqual([ref["id"] for ref in refs],[1,2])

    def test_multiple_fields_do_not_hide_a_later_partial_conflict(self):
        source="구매자의 대금은 18,000원이며 보증금은 3,000원이다.\n구매자의 보증금은 4,000원이다."
        self.assertEqual(self.inspect(source,"구매자의 대금과 보증금은 얼마인가요?")[0],[])

    def test_ownerless_or_differently_owned_topic_does_not_bind_to_an_aggregate(self):
        source="공급자의 보증금과 구매자의 대금 합계는 18,000원이다."
        self.assertEqual(self.inspect(source,"구매자의 보증금과 대금의 합계는 얼마인가요?")[0],[])


if __name__=="__main__":
    unittest.main()
