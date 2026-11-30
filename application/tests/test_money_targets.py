"""Keep financial qualifiers and contrasted-away fields out of each other's values."""
import unittest

from documents import parse
from evidence import guarded_evidence
from evaluation.synthetic_money_targets import cases


class MoneyTargetTests(unittest.TestCase):
    def inspect(self, text, question):
        blocks, _ = parse("synthetic.txt", text.encode())
        return guarded_evidence(question, blocks, source_blocks=blocks)

    def test_predeclared_development_targets(self):
        for row in cases("development"):
            with self.subTest(case=row["name"]):
                offers, _ = self.inspect(row["source"], row["question"])
                self.assertEqual([(offer["quote"], offer["id"]) for offer in offers],
                                 [(row["expected_quote"], row["expected_ref_ids"][0])] if row["expected_quote"] else [])

    def test_qualified_questions_do_not_use_generic_conditions_as_evidence(self):
        source = "구매자의 추가 보증금은 18,000원이다.\n다만 폐업한 경우 구매자의 보증금은 면제된다."
        self.assertEqual(self.inspect(source, "구매자의 추가 보증금은 얼마인가요?")[0], [])
        distinct = source.replace("구매자의 보증금은 면제", "구매자의 기존 보증금은 면제")
        self.assertTrue(self.inspect(distinct, "구매자의 추가 보증금은 얼마인가요?")[0])

    def test_conflicts_remain_scoped_to_the_same_literal_qualified_field(self):
        source = "구매자의 추가 보증금은 18,000원이다.\n구매자의 추가보증금은 29,000원이다."
        offers, refs = self.inspect(source, "구매자의 추가 보증금은 얼마인가요?")
        self.assertEqual(offers, [])
        self.assertEqual([ref["id"] for ref in refs], [1, 2])

    def test_contrast_preserves_the_selected_owner_and_quoted_field(self):
        source = "구매자의 보증금은 18,000원이다.\n공급자의 수리비는 29,000원이다."
        query = "공급자의 수리비 말고 구매자의 「보증금」은 얼마인가요?"
        self.assertEqual([offer["quote"] for offer in self.inspect(source, query)[0]], [source.splitlines()[0]])

    def test_unknown_compound_fields_do_not_become_generic_amount_questions(self):
        source = "구매자의 보증금은 18,000원이다."
        self.assertEqual(self.inspect(source, "구매자의 특수가공보증금은 얼마인가요?")[0], [])


if __name__ == "__main__":
    unittest.main()
