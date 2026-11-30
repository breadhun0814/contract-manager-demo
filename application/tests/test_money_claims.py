"""Bind monetary values to explicit fields and contract subjects."""
import unittest

from documents import parse
from evidence import amount_evidence, choose_evidence, guarded_evidence, money_claims
from evaluation.synthetic_money_claims import cases


class MoneyClaimTests(unittest.TestCase):
    question = "구매자의 보증금은 얼마인가요?"

    def inspect(self, text, question=None):
        blocks, _ = parse("synthetic.txt", text.encode())
        return guarded_evidence(question or self.question, blocks, source_blocks=blocks)

    def test_predeclared_development_bindings(self):
        for row in cases("development"):
            with self.subTest(case=row["name"]):
                offers, review = self.inspect(row["source"], row["question"])
                self.assertEqual([offer["quote"] for offer in offers],
                                 [row["expected_quote"]] if row["expected_quote"] else [])
                self.assertTrue(set(row["required_review_ids"]).issubset({ref["id"] for ref in review}))

    def test_only_an_explicitly_bound_value_satisfies_a_field(self):
        for tail in ("원본 수수료 100,000원", "계좌 잔액 100,000원", "배송비 100,000원"):
            self.assertFalse(amount_evidence("구매자의 보증금 검토 문서: " + tail, {"보증금"}))

    def test_reverse_payment_carries_its_named_subject(self):
        claims = money_claims("공급자는 12,000원을 보증금으로 납부한다.")
        self.assertEqual([(claim.field, claim.owners) for claim in claims], [("보증금", frozenset({"공급자"}))])
        self.assertFalse(self.inspect("공급자는 12,000원을 보증금으로 납부한다.")[0])
        self.assertTrue(self.inspect("구매자는 12,000원을 보증금으로 납부한다.")[0])

    def test_quoted_names_and_fields_preserve_the_owning_relation(self):
        raw = "「주식회사 가을상사」의 「보증금」은 12,000원이다."
        question = "「주식회사 가을상사」의 「보증금」은 얼마인가요?"
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, question)[0]], [raw])
        self.assertEqual(self.inspect(raw.replace("보증금", "위약금"), question)[0], [])

    def test_joint_and_multiple_subject_questions_are_not_allocated_implicitly(self):
        raw = "구매자와 공급자의 보증금은 12,000원이다."
        self.assertEqual(self.inspect(raw)[0], [])
        self.assertEqual(self.inspect(raw, "구매자와 공급자의 보증금은 얼마인가요?")[0], [])

    def test_unpriced_field_does_not_inherit_a_later_fee_value(self):
        raw = "구매자의 보증금은 별도로 정하며 수리비는 12,000원이다."
        self.assertEqual(self.inspect(raw)[0], [])
        self.assertTrue(self.inspect(raw, "구매자의 수리비는 얼마인가요?")[0])

    def test_conditions_and_conflicts_of_other_subjects_do_not_block_the_owner(self):
        raw = "구매자의 보증금은 12,000원이다.\n공급자의 보증금은 27,000원이다.\n다만 폐업한 경우 공급자의 보증금은 면제된다."
        blocks, _ = parse("synthetic.txt", raw.encode())
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual([offer["quote"] for offer in offers], [blocks[0]["text"]])
        self.assertEqual(review, [])

    def test_ownerless_conditions_remain_conservative(self):
        raw = "구매자의 보증금은 12,000원이다.\n다만 폐업한 경우 보증금은 면제된다."
        self.assertEqual(self.inspect(raw)[0], [])

    def test_subject_is_carried_only_inside_the_same_sentence(self):
        raw = "구매자는 보증금은 12,000원이며 수리비는 27,000원으로 정한다."
        self.assertTrue(self.inspect(raw)[0])
        self.assertTrue(self.inspect(raw, "구매자의 수리비는 얼마인가요?")[0])
        self.assertEqual(self.inspect("구매자는 영업한다. 보증금은 12,000원이다.")[0], [])

    def test_wrong_owner_never_reaches_model_selection(self):
        class MustNotChoose:
            def choose(self, *_):
                raise AssertionError("Other party amounts cannot be assigned to this party")
        blocks, _ = parse("synthetic.txt", "공급자의 보증금은 12,000원이다.".encode())
        self.assertEqual(choose_evidence(MustNotChoose(), self.question, blocks, source_blocks=blocks), ("", []))


if __name__ == "__main__":
    unittest.main()
