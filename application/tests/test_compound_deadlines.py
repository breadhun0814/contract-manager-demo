"""Compound temporal questions must retain actor, action and object boundaries."""
import unittest

from documents import parse
from evidence import content_words, guarded_evidence, temporal_question
from evaluation.synthetic_compound_deadlines import cases


class CompoundDeadlineTests(unittest.TestCase):
    question = "임대인의 교신 명부 제출일은?"
    raw = "임대인은 2192-03-23까지 교신 명부를 제출한다."

    def inspect(self, raw, question=None, first_only=False):
        blocks, _ = parse("synthetic.txt", raw.encode())
        return guarded_evidence(question or self.question, blocks[:1] if first_only else blocks, source_blocks=blocks)

    def test_predeclared_development_expectations(self):
        for case in cases("development"):
            with self.subTest(case=case["name"]):
                offers, _ = self.inspect(case["source"], case["question"])
                self.assertEqual([offer["quote"] for offer in offers],
                                 [case["expected_quote"]] if case["expected_quote"] else [])

    def test_additional_time_aliases_keep_dates_not_whole_paragraphs(self):
        for suffix in ("일자", "날짜", "시한", "시기", "기일", "마감"):
            question = self.question.replace("제출일", "제출" + suffix)
            self.assertEqual([offer["quote"] for offer in self.inspect(self.raw, question)[0]], ["2192-03-23까지"])

    def test_historical_or_permissive_source_does_not_gain_a_deadline(self):
        for ending in ("제출했다", "제출했습니다", "제출할 수 있다", "제출해도 된다"):
            self.assertEqual(self.inspect(self.raw.replace("제출한다", ending))[0], [])

    def test_unretrieved_conflicts_and_denials_remain_blocking(self):
        for suffix in ("임대인은 2192-04-25까지 교신 명부를 제출한다.", "임대인은 교신 명부를 제출하지 않는다."):
            offers, refs = self.inspect(self.raw + "\n" + suffix, first_only=True)
            self.assertEqual(offers, [])
            self.assertEqual([ref["id"] for ref in refs], [1, 2])

    def test_related_conditions_are_not_erased_by_question_normalization(self):
        raw = self.raw + " 다만 폐쇄된 경우 교신 명부를 제출하지 않는다."
        self.assertEqual(self.inspect(raw)[0], [])

    def test_source_labels_and_action_prefixed_nouns_are_not_normalized(self):
        labels = "제출일지 등록일정 발송일련번호 제출일"
        self.assertEqual(content_words(labels), labels.split())
        for question in ("제출일지 관련 원문", "등록일정 관련 원문", "「제출일」 문구를 보여줘"):
            self.assertFalse(temporal_question(question))

    def test_earlier_action_date_fields_remain_part_of_the_requested_object(self):
        raw = "임대인은 2192-03-23까지 반환일자 명부를 제출한다."
        for question in ("임대인의 반환일자 명부 제출일은?", "임대인이 반환일자 명부를 제출하는 기한은?"):
            self.assertEqual([offer["quote"] for offer in self.inspect(raw, question)[0]], ["2192-03-23까지"])
            self.assertEqual(self.inspect(raw.replace("반환일자", "발송일자"), question)[0], [])

    def test_object_and_recipient_cannot_replace_the_requested_actor(self):
        raw = "임대인은 임차인에게 2192-03-23까지 교신 명부를 제출한다."
        self.assertEqual([offer["quote"] for offer in self.inspect(raw)[0]], ["2192-03-23까지"])
        self.assertEqual(self.inspect(raw, self.question.replace("임대인", "임차인"))[0], [])
