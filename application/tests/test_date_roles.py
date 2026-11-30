"""New regressions for documentary dates and explicit corporate subjects."""
import unittest

from documents import parse
from evidence import choose_evidence, explicit_actors, guarded_evidence
from evaluation.synthetic_date_roles import cases


class DateRoleTests(unittest.TestCase):
    question = "구매자의 성분 일람표 제출 기한은?"
    source = "구매자는 2162-03-12에 작성한 성분 일람표를 2162-05-21까지 제출한다."

    def inspect(self, text, question=None, first_only=False):
        blocks, _ = parse("synthetic.txt", text.encode())
        return guarded_evidence(question or self.question, blocks[:1] if first_only else blocks, source_blocks=blocks)

    def test_predeclared_development_expectations(self):
        for case in cases("development"):
            with self.subTest(case=case["name"]):
                offers, _ = self.inspect(case["source"], case["question"])
                self.assertEqual([offer["quote"] for offer in offers],
                                 [case["expected_quote"]] if case["expected_quote"] else [])

    def test_performance_dates_are_not_removed_as_past_document_events(self):
        for ending in ("제출한다", "제출합니다", "제출해야 한다", "제출하여야 한다"):
            raw = f"구매자는 2162-05-21에 성분 일람표를 {ending}."
            self.assertEqual([offer["quote"] for offer in self.inspect(raw)[0]], ["2162-05-21"])

    def test_unretrieved_document_metadata_is_not_a_conflicting_deadline(self):
        raw = (self.source + "\n구매자는 성분 일람표 제출 기한을 안내한 2162-02-13자 공문을 보관한다.")
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, first_only=True)[0]], ["2162-05-21까지"])

    def test_real_conflicts_and_denials_outside_hits_still_block_answers(self):
        for tail in ("구매자는 2162-06-25까지 성분 일람표를 제출한다.",
                     "구매자는 성분 일람표를 제출하지 않는다."):
            offers, review = self.inspect(self.source + "\n" + tail, first_only=True)
            self.assertEqual(offers, [])
            self.assertEqual([ref["id"] for ref in review], [1, 2])

    def test_documentary_date_does_not_bypass_related_conditions(self):
        for suffix in (" 다만 폐쇄된 경우 성분 일람표를 제출하지 않는다.",
                       "\n다만 이 기한은 별도 승인에 따른다."):
            self.assertEqual(self.inspect(self.source + suffix)[0], [])

    def test_company_recipients_do_not_become_additional_subjects(self):
        raw = "주식회사 자작정밀은 유한회사 하늘기술에게는 2162-05-21까지 성분 일람표를 제출한다."
        question = "주식회사 자작정밀의 성분 일람표 제출 기한은?"
        self.assertEqual(explicit_actors(raw), {"주식회사자작정밀"})
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, question)[0]], ["2162-05-21까지"])
        self.assertEqual(self.inspect(raw, "유한회사 하늘기술의 성분 일람표 제출 기한은?")[0], [])

    def test_company_names_must_match_whole_subjects_without_alias_guessing(self):
        raw = "주식회사 자작정밀은 2162-05-21까지 성분 일람표를 제출한다."
        for name in ("정밀회사", "주식회사 자작", "유한회사 자작정밀", "주식회사 새자작정밀"):
            self.assertEqual(self.inspect(raw, name + "의 성분 일람표 제출 기한은?")[0], [])

    def test_related_company_exception_is_reviewed_and_another_company_stays_separate(self):
        raw = "햇무리회사는 2162-05-21까지 성분 일람표를 제출한다."
        question = "햇무리회사의 성분 일람표 제출 기한은?"
        same = raw + "\n다만 폐쇄된 경우 햇무리회사는 성분 일람표를 제출하지 않는다."
        other = raw + "\n다만 폐쇄된 경우 구름회사는 성분 일람표를 제출하지 않는다."
        self.assertEqual(self.inspect(same, question)[0], [])
        self.assertEqual([offer["quote"] for offer in self.inspect(other, question)[0]], ["2162-05-21까지"])

    def test_selected_quote_preserves_full_original_documentary_context(self):
        class FirstOffer:
            def choose(self, prompt, labels):
                return "B"
        blocks, _ = parse("synthetic.txt", self.source.encode())
        quote, refs = choose_evidence(FirstOffer(), self.question, blocks, source_blocks=blocks)
        self.assertEqual(quote, "2162-05-21까지")
        self.assertEqual(refs, blocks)

    def test_non_temporal_document_inspection_remains_available(self):
        self.assertTrue(self.inspect("구매자는 2162-02-13자 성분 일람표 관련 공문을 보관한다.",
                                     "성분 일람표 관련 원문")[0])
