"""New synthetic regressions for surface forms, without broadening duty identity."""
import unittest

from documents import parse
from evidence import content_words, guarded_evidence


class ActionFormsTests(unittest.TestCase):
    question = "운영자의 센서 배열도 등록 기한은?"
    duty = "운영자는 2093-09-23까지 센서 배열도를 등록한다."

    def inspect(self, source, question=None, retrieved_first_only=False):
        blocks, _ = parse("fiction.txt", source.encode())
        return guarded_evidence(question or self.question, blocks[:1] if retrieved_first_only else blocks,
                                source_blocks=blocks)

    def test_formal_present_and_attached_mandatory_predicates_keep_date_quotes(self):
        for ending in ("합니다", "해야한다", "하여야한다", "해야합니다", "하여야합니다"):
            with self.subTest(ending=ending):
                offers, _ = self.inspect(self.duty.replace("등록한다", "등록" + ending))
                self.assertEqual([offer["quote"] for offer in offers], ["2093-09-23까지"])

    def test_attached_polite_questions_match_the_same_duty(self):
        for ending in ("해야하나요", "합니까", "하나요", "하여야합니까", "해야합니까"):
            with self.subTest(ending=ending):
                offers, _ = self.inspect(self.duty, f"운영자는 센서 배열도를 언제까지 등록{ending}?")
                self.assertEqual([offer["quote"] for offer in offers], ["2093-09-23까지"])

    def test_attached_matching_denials_outside_search_hits_are_reviewed(self):
        for ending in ("하지않는다", "하지아니한다", "하지않습니다", "하여서는아니된다", "해서는안된다"):
            with self.subTest(ending=ending):
                offers, review = self.inspect(self.duty + f"\n운영자는 센서 배열도를 등록{ending}.",
                                               retrieved_first_only=True)
                self.assertEqual(offers, [])
                self.assertEqual([block["id"] for block in review], [1, 2])

    def test_a_newly_recognized_conflicting_date_outside_hits_is_not_hidden(self):
        offers, review = self.inspect(self.duty + "\n운영자는 2093-09-26까지 센서 배열도를 등록합니다.",
                                      retrieved_first_only=True)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2])

    def test_another_actors_or_objects_denial_remains_separate_in_the_same_paragraph(self):
        for other in ("공급자는 센서 배열도를 등록하지아니한다.",
                      "운영자는 대체 장치를 등록하지않습니다."):
            with self.subTest(other=other):
                offers, _ = self.inspect(self.duty + " " + other)
                self.assertEqual([offer["quote"] for offer in offers], ["2093-09-23까지"])

    def test_permissions_and_negative_questions_do_not_acquire_due_dates(self):
        for ending in ("할수있다", "해도된다"):
            self.assertEqual(self.inspect(self.duty.replace("등록한다", "등록" + ending))[0], [])
        self.assertEqual(self.inspect(self.duty, "운영자의 센서 배열도를 등록해서는안되는 날짜는?")[0], [])

    def test_action_prefixed_nouns_are_not_reduced_to_actions(self):
        nouns = ["등록번호", "보고서", "납품서", "상환금", "수리비"]
        self.assertEqual(content_words(" ".join(nouns)), nouns)
        source = "운영자는 2093-09-23까지 센서 배열도 등록번호를 안내한다."
        self.assertEqual(self.inspect(source)[0], [])

    def test_quoted_verb_labels_do_not_become_registration_duties(self):
        for opening, closing in (("「", "」"), ("『", "』"), ("“", "”"), ("‘", "’"), ('"', '"'), ("'", "'")):
            for wording in ("등록합니다", "등록한다"):
                with self.subTest(opening=opening, wording=wording):
                    source = f"운영자는 2093-09-23까지 센서 배열도에 {opening}{wording}{closing} 문구를 표기한다."
                    self.assertEqual(self.inspect(source)[0], [])
        unclosed = "운영자는 2093-09-23까지 센서 배열도에 「등록합니다 문구를 표기한다."
        self.assertEqual(self.inspect(unclosed)[0], [])
        for prefix, suffix in (("에", "라는"), ("에 ", "를"), ("에", "라는 ")):
            source = f"운영자는 2093-09-23까지 센서 배열도{prefix}'등록합니다'{suffix} 문구를 표기한다."
            self.assertEqual(self.inspect(source)[0], [])
        self.assertEqual(content_words("buyer's 등록합니다")[-1], "등록")

    def test_quoted_actor_and_object_names_keep_an_unquoted_duty(self):
        source = "“운영자”는 2093-09-23까지 「센서 배열도」를 등록합니다."
        offers, _ = self.inspect(source)
        self.assertEqual([offer["quote"] for offer in offers], ["2093-09-23까지"])

    def test_unknown_or_past_forms_are_not_guessed_as_current_duties(self):
        for ending in ("했습니다", "하였습니다", "예정입니다", "대상입니다"):
            with self.subTest(ending=ending):
                self.assertEqual(self.inspect(self.duty.replace("등록한다", "등록" + ending))[0], [])

    def test_related_conditions_and_unresolved_references_still_block_polite_queries(self):
        for condition in ("다만 정전인 경우 센서 배열도를 등록하지않습니다.",
                          "다만 이를 갈음하는 경우 공급자는 예비 부품을 반환합니다."):
            with self.subTest(condition=condition):
                self.assertEqual(self.inspect(self.duty + " " + condition,
                                              "운영자는 센서 배열도를 언제까지 등록해야하나요?")[0], [])

    def test_polite_questions_do_not_cross_actor_or_object_boundaries(self):
        for question in ("공급자는 센서 배열도를 언제까지 등록해야하나요?",
                         "운영자는 대체 장치를 언제까지 등록해야하나요?"):
            self.assertEqual(self.inspect(self.duty, question)[0], [])
