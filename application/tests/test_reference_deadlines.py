"""New synthetic development cases for unresolved deadline references."""
import unittest

from clause_links import ClauseLinks
from documents import parse
from evidence import choose_evidence, guarded_evidence


class ReferenceDeadlineTests(unittest.TestCase):
    question = "구매자의 정밀 점검표 제출 기한은?"
    source = "제6조 (검사) 구매자는 2091-08-07까지 정밀 점검표를 제출한다."

    def blocks(self, *paragraphs):
        return parse("fiction.txt", "\n".join(paragraphs).encode())[0]

    def test_demonstrative_obligation_or_deadline_exception_prevents_a_short_quote(self):
        for referent in ("위 의무", "이 기한", "해당 제출 의무", "상기 의무"):
            with self.subTest(referent=referent):
                blocks = self.blocks(self.source, f"다만 정전이 발생한 경우 {referent}를 적용하지 않는다.")
                offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
                self.assertEqual(offers, [])
                self.assertEqual([block["id"] for block in review], [1, 2])

    def test_explicitly_different_action_or_target_remains_answerable(self):
        for exception in ("다만 정전이 발생한 경우 위 보관 의무를 면제한다.",
                          "다만 정전이 발생한 경우 예비 장비를 반납하지 않는다."):
            with self.subTest(exception=exception):
                blocks = self.blocks(self.source, exception)
                offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
                self.assertEqual([offer["quote"] for offer in offers], ["2091-08-07까지"])
                self.assertEqual(review, [])

    def test_demonstrative_exception_does_not_cross_an_unreferenced_article(self):
        blocks = self.blocks(self.source, "제7조 (보관) 다만 정전이 발생한 경우 위 의무를 면제한다.")
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual([offer["quote"] for offer in offers], ["2091-08-07까지"])
        self.assertEqual(review, [])

    def test_duplicate_referenced_titles_defer_with_all_relevant_source_paragraphs(self):
        blocks = self.blocks(self.source + " 「제출 정지」에 따른다.",
                             "제7조 (제출 정지) 정전인 경우 정밀 점검표를 제출하지 않는다.",
                             "제8조 (제출 정지) 폐업인 경우 정밀 점검표를 제출하지 않는다.")
        self.assertEqual(ClauseLinks(blocks).ambiguous_titles([{"id": 1}]), ["제출 정지"])
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2, 3])

    def test_a_preceding_demonstrative_exception_does_not_refer_forward(self):
        blocks = self.blocks("구매자는 예비 장비를 보관한다.",
                             "다만 정전이 발생한 경우 위 의무를 면제한다.",
                             "구매자는 2091-08-07까지 정밀 점검표를 제출한다.")
        offers, review = guarded_evidence(self.question, blocks[2:], source_blocks=blocks)
        self.assertEqual([offer["quote"] for offer in offers], ["2091-08-07까지"])
        self.assertEqual(review, [])

    def test_safety_review_is_not_limited_to_twelve_ui_suggestions(self):
        paragraphs = [self.source]
        for number in range(12):
            paragraphs.append(f"제{number + 10}조 구매자는 정전인 경우 간이 점검표를 제출하지 않는다.")
        paragraphs.append("제40조 구매자는 정전인 경우 정밀 점검표를 제출하지 않는다.")
        blocks = self.blocks(*paragraphs)
        self.assertEqual(len(ClauseLinks(blocks).candidates([{"id": 1}])), 12)
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 14])

    def test_unresolved_reference_never_reaches_model_selection(self):
        class MustNotChoose:
            def choose(self, *_):
                raise AssertionError("An unresolved exception must not reach the model")
        blocks = self.blocks(self.source, "다만 정전이 발생한 경우 위 의무를 면제한다.")
        quote, review = choose_evidence(MustNotChoose(), self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(quote, "")
        self.assertEqual([block["id"] for block in review], [1, 2])

    def test_non_temporal_inspection_remains_available(self):
        blocks = self.blocks(self.source, "다만 정전이 발생한 경우 위 의무를 면제한다.")
        offers, review = guarded_evidence("정밀 점검표 관련 원문", blocks, source_blocks=blocks)
        self.assertTrue(offers)
        self.assertEqual(review, [])
