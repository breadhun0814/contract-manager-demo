"""Money questions require visible values for the requested monetary field."""
import unittest

from documents import parse
from evidence import amount_question, choose_evidence, guarded_evidence
from evaluation.synthetic_amount_evidence import cases


class AmountEvidenceTests(unittest.TestCase):
    question = "구매자의 보증금은 얼마인가요?"

    def inspect(self, source, question=None):
        blocks, _ = parse("synthetic.txt", source.encode())
        return guarded_evidence(question or self.question, blocks, source_blocks=blocks)

    def test_predeclared_development_cases(self):
        for case in cases("development"):
            with self.subTest(case=case["name"]):
                offers, _ = self.inspect(case["source"], case["question"])
                self.assertEqual([offer["quote"] for offer in offers],
                                 [case["expected_quote"]] if case["expected_quote"] else [])

    def test_time_and_nonmonetary_quantity_questions_keep_their_original_kind(self):
        source = "구매자는 2262-04-18까지 보증금을 납부한다."
        offers, _ = self.inspect(source, "구매자의 보증금 납부 기한은?")
        self.assertEqual([offer["quote"] for offer in offers], ["2262-04-18까지"])
        self.assertFalse(amount_question("보증금은 얼마 안에 납부하나요?"))
        raw = "구매자의 납품 수량은 30개이다."
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, "구매자의 납품 수량은 얼마인가요?")[0]], [raw])

    def test_source_and_literal_field_inspection_remain_available(self):
        raw = "구매자는 2262-04-18까지 보증금을 납부한다."
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, "보증금 금액 관련 원문")[0]], [raw])
        self.assertFalse(amount_question("「금액은」 문구를 보여줘"))

    def test_quoted_monetary_field_names_still_require_values(self):
        question = "구매자의 「보증금」은 얼마인가요?"
        self.assertEqual(self.inspect("구매자는 2262-04-18까지 보증금을 납부한다.", question)[0], [])
        raw = "구매자의 보증금은 350,000원이다."
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, question)[0]], [raw])

    def test_phone_identifiers_and_membership_words_are_not_values(self):
        for raw in ("구매자의 보증금 담당자 연락처는 010-1234-5678이다.",
                    "구매자의 보증금 문서 번호는 1000원본이다.",
                    "구매자는 보증금 협상단의 일원이다."):
            self.assertEqual(self.inspect(raw)[0], [])

    def test_progress_percent_does_not_define_a_missing_amount(self):
        raw = "구매자의 보증금은 미정이며 검사 완료율은 50%이다."
        self.assertEqual(self.inspect(raw)[0], [])

    def test_a_fee_formula_does_not_establish_its_base_amount(self):
        raw = "구매자의 수리비는 대금의 5%로 정한다."
        self.assertEqual(self.inspect(raw, "구매자의 대금은 얼마인가요?")[0], [])
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, "구매자의 수리비는 얼마인가요?")[0]], [raw])

    def test_an_unlabeled_payment_is_not_assumed_to_be_a_deposit(self):
        self.assertEqual(self.inspect("구매자는 350,000원을 납부한다.")[0], [])

    def test_partial_multi_field_answers_are_not_verified(self):
        raw = "구매자의 대금은 350,000원이며 보증금은 미정이다."
        self.assertEqual(self.inspect(raw, "구매자의 대금과 보증금은 얼마인가요?")[0], [])
        both = "구매자의 대금은 350,000원이며 보증금은 30,000원이다."
        self.assertEqual([offer["quote"] for offer in self.inspect(both, "구매자의 대금과 보증금은 얼마인가요?")[0]], [both])

    def test_signs_currency_and_korean_financial_numerals_stay_verbatim(self):
        for value in ("−125,000원", "+125,000원", "￦125,000", "$125.50", "250USD", "금일백만원", "일백만원"):
            raw = f"구매자의 보증금은 {value}이다."
            with self.subTest(value=value):
                self.assertEqual([offer["quote"] for offer in self.inspect(raw)[0]], [raw])

    def test_a_value_outside_the_truncated_quote_is_not_verified(self):
        raw = "구매자의 보증금은 " + "대조설명 " * 90 + "350,000원이다."
        self.assertEqual(self.inspect(raw)[0], [])

    def test_invalid_grouping_is_not_used_as_a_partial_value(self):
        for value in ("12,34원", "1,250,00원"):
            self.assertEqual(self.inspect(f"구매자의 보증금은 {value}이다.")[0], [])

    def test_missing_value_never_reaches_model_selection(self):
        class MustNotChoose:
            def choose(self, *args):
                raise AssertionError("A date cannot substitute for an amount")
        blocks, _ = parse("synthetic.txt", "구매자는 2262-04-18까지 보증금을 납부한다.".encode())
        self.assertEqual(choose_evidence(MustNotChoose(), self.question, blocks, source_blocks=blocks), ("", []))

    def test_an_unretrieved_different_amount_for_the_same_field_is_reviewed(self):
        blocks, _ = parse("synthetic.txt", "구매자의 보증금은 350,000원이다.\n구매자의 보증금은 470,000원이다.".encode())
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2])

    def test_unretrieved_related_conditions_and_uncertain_amounts_require_review(self):
        for tail in ("다만 검수에 불합격한 경우 보증금을 감액한다.", "구매자의 보증금은 확정되지 않았다."):
            blocks, _ = parse("synthetic.txt", ("구매자의 보증금은 350,000원이다.\n" + tail).encode())
            self.assertEqual(guarded_evidence(self.question, blocks[:1], source_blocks=blocks)[0], [])

    def test_other_fees_and_duplicate_formatting_do_not_create_false_conflicts(self):
        raw = "구매자의 보증금은 350,000원이다.\n구매자의 보증금은 350000원이다.\n구매자의 수리비는 470,000원이다."
        self.assertTrue(self.inspect(raw)[0])

    def test_different_formula_bases_are_not_equated_by_percent_alone(self):
        raw = "구매자의 보증금은 계약금액의 5%로 정한다.\n구매자의 보증금은 잔금의 5%로 정한다."
        self.assertEqual(self.inspect(raw)[0], [])
