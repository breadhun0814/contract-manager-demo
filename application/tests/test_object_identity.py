"""Literal object names can differ in spacing, but not in their qualifiers."""
import unittest

from documents import parse
from evidence import choose_evidence, guarded_evidence
from evaluation.synthetic_object_identity import cases


class ObjectIdentityTests(unittest.TestCase):
    source = "임차인은 2212-03-24까지 해외 영업 검사 기록을 제출한다."
    question = "임차인의 해외영업검사기록 제출기한은?"

    def inspect(self, source, question=None, first_only=False):
        blocks, _ = parse("synthetic.txt", source.encode())
        return guarded_evidence(question or self.question, blocks[:1] if first_only else blocks, source_blocks=blocks)

    def test_predeclared_development_expectations(self):
        for case in cases("development"):
            with self.subTest(case=case["name"]):
                offers, _ = self.inspect(case["source"], case["question"])
                self.assertEqual([offer["quote"] for offer in offers],
                                 [case["expected_quote"]] if case["expected_quote"] else [])

    def test_an_unretrieved_spaced_matching_denial_is_not_lost(self):
        offers, review = self.inspect(self.source + "\n임차인은 해외 영업 검사 기록을 제출하지 않는다.", first_only=True)
        self.assertEqual(offers, [])
        self.assertIn(2, [ref["id"] for ref in review])

    def test_a_copy_or_variant_denial_remains_related(self):
        for noun in ("해외 영업 검사 기록 사본", "해외영업검사기록사본"):
            raw = self.source + f"\n다만 폐쇄된 경우 {noun}을 제출하지 않는다."
            self.assertEqual(self.inspect(raw)[0], [])

    def test_distant_matching_conditions_are_checked_even_when_spacing_differs(self):
        raw = (self.source.replace("해외 영업 검사 기록", "해외영업검사기록")
               + "\n제7조 (배선) 배선 공사는 담당자가 관리한다."
               + "\n제9조 (제출 예외) 다만 폐쇄된 경우 해외 영업 검사 기록을 제출하지 않는다.")
        self.assertEqual(self.inspect(raw, first_only=True)[0], [])

    def test_distant_unresolved_denials_do_not_acquire_an_assumed_object(self):
        for denial in ("임차인은 그 서류를 제출하지 않는다.", "임차인은 제출하지 않는다.",
                       "위 제출 의무는 면제된다."):
            raw = self.source + "\n별도 관리 업무를 기록한다.\n" + denial
            self.assertEqual(self.inspect(raw, first_only=True)[0], [])

    def test_another_fully_qualified_objects_denial_stays_separate(self):
        raw = self.source + " 임차인은 국내 영업 검사 기록을 제출하지 않는다."
        self.assertEqual([offer["quote"] for offer in self.inspect(raw)[0]], ["2212-03-24까지"])

    def test_actual_conflicts_across_spacing_remain_unresolved(self):
        raw = self.source + "\n임차인은 2212-06-27까지 해외영업검사기록을 제출한다."
        offers, review = self.inspect(raw, first_only=True)
        self.assertEqual(offers, [])
        self.assertEqual([ref["id"] for ref in review], [1, 2])

    def test_untyped_relative_deadline_is_still_checked_for_conflicts(self):
        raw = self.source + "\n임차인은 검수 후 5영업일 이내 해외 영업 검사 기록을 제출한다."
        self.assertEqual(self.inspect(raw, first_only=True)[0], [])

    def test_actor_free_queries_do_not_pick_between_two_actors_deadlines(self):
        raw = self.source + "\n임대인은 2212-06-27까지 해외영업검사기록을 제출한다."
        self.assertEqual(self.inspect(raw, "해외영업검사기록 제출일은?")[0], [])

    def test_objects_do_not_match_inside_a_longer_token(self):
        raw = "임차인은 2212-03-24까지 미수령확인서를 제출한다."
        self.assertEqual(self.inspect(raw, "임차인의 수령확인서 제출일은?")[0], [])

    def test_unknown_and_replacement_conditions_are_not_overridden(self):
        for suffix in (" 다만 이를 갈음하는 경우 임대인은 검사 명부를 반환한다.",
                       " 다만 폐쇄된 경우 제출하지 않는다.",
                       "\n다만 이 의무는 면제된다."):
            self.assertEqual(self.inspect(self.source + suffix)[0], [])

    def test_quoted_labels_and_past_or_permissive_predicates_are_not_duties(self):
        for raw in (self.source.replace("제출한다", "제출했다"),
                    self.source.replace("제출한다", "제출할 수 있다"),
                    "임차인은 2212-03-24까지 해외 영업 검사 기록에 「제출한다」 문구를 표기한다."):
            self.assertEqual(self.inspect(raw)[0], [])

    def test_original_source_and_quote_are_preserved(self):
        class FirstOffer:
            def choose(self, prompt, labels):
                return "B"
        blocks, _ = parse("synthetic.txt", self.source.encode())
        quote, refs = choose_evidence(FirstOffer(), self.question, blocks, source_blocks=blocks)
        self.assertEqual(quote, "2212-03-24까지")
        self.assertEqual(refs, blocks)
