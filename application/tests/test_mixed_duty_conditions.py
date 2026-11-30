"""Synthetic development checks for independent duties sharing one paragraph."""
import unittest

from documents import parse
from evidence import guarded_evidence


class MixedDutyConditionsTests(unittest.TestCase):
    question = "매수인의 교정 기록표 제출 기한은?"
    duty = "매수인은 2096-07-14까지 교정 기록표를 제출한다."

    def evaluate(self, text, question=None):
        blocks, _ = parse("fiction.txt", text.encode())
        return guarded_evidence(question or self.question, blocks, source_blocks=blocks)

    def test_explicit_other_objects_and_actions_do_not_block_the_requested_duty(self):
        for other in ("다만 포장이 손상된 경우 공급자는 예비 부품을 반환한다.",
                      "다만 영수증이 누락된 경우 매수인은 대여 보증금을 지급하지 않는다.",
                      "다만 장치가 고장난 경우 공급자는 배선 도면을 제출하지 않는다."):
            with self.subTest(other=other):
                offers, review = self.evaluate(self.duty + " " + other)
                self.assertEqual([offer["quote"] for offer in offers], ["2096-07-14까지"])
                self.assertEqual(review, [])

    def test_independent_condition_can_precede_the_unconditional_duty(self):
        offers, _ = self.evaluate("다만 장치가 고장난 경우 공급자는 배선 도면을 제출하지 않는다. " + self.duty)
        self.assertEqual([offer["quote"] for offer in offers], ["2096-07-14까지"])

    def test_a_condition_on_the_requested_duty_still_prevents_a_date_quote(self):
        for condition in ("다만 정전인 경우 교정 기록표를 제출하지 않는다.",
                          "다만 정전인 경우 교정 기록표 사본을 제출하지 않는다.",
                          "다만 정전인 경우 교정기록표를 제출하지 않는다."):
            with self.subTest(condition=condition):
                self.assertEqual(self.evaluate(self.duty + " " + condition)[0], [])

    def test_an_omitted_or_demonstrative_object_keeps_the_whole_paragraph_unresolved(self):
        for condition in ("다만 정전인 경우 제출하지 않는다.",
                          "다만 정전인 경우 이를 제출하지 않는다.",
                          "다만 정전인 경우 그 서류를 제출하지 않는다.",
                          "다만 정전인 경우 그서류를 제출하지 않는다.",
                          "다만 정전인 경우 해당 문서를 제출하지 않는다.",
                          "다만 정전인 경우 해당문서를 제출하지 않는다.",
                          "다만 정전인 경우 동일자료를 제출하지 않는다.",
                          "다만 정전인 경우 위 의무를 면제한다."):
            with self.subTest(condition=condition):
                self.assertEqual(self.evaluate(self.duty + " " + condition)[0], [])

    def test_an_explicitly_related_condition_is_not_dismissed_as_another_action(self):
        for condition in ("다만 교정 기록표가 훼손된 경우 예비 부품을 반환한다.",
                          "다만 정전인 경우 제출 기한은 다시 협의한다.",
                          "다만 정전인 경우 예비 부품을 반환하고 위 의무를 면제한다."):
            with self.subTest(condition=condition):
                self.assertEqual(self.evaluate(self.duty + " " + condition)[0], [])

    def test_condition_applicability_is_not_decided_from_the_question(self):
        source = self.duty + " 다만 정전인 경우 공급자는 예비 부품을 반환한다."
        self.assertEqual(self.evaluate(source, "정전인 경우 매수인의 교정 기록표 제출 기한은?")[0], [])

    def test_action_only_questions_keep_ambiguous_conditional_context(self):
        source = self.duty + " 다만 정전인 경우 공급자는 예비 부품을 반환한다."
        self.assertEqual(self.evaluate(source, "매수인의 제출 기한은?")[0], [])

    def test_an_independent_condition_does_not_supply_another_dutys_date(self):
        source = ("매수인은 교정 기록표를 제출한다. "
                  "다만 정전인 경우 공급자는 2096-07-18까지 예비 부품을 반환한다.")
        self.assertEqual(self.evaluate(source)[0], [])

    def test_unconditional_relative_deadlines_are_preserved(self):
        source = ("매수인은 인수 후 4영업일 이내 교정 기록표를 제출한다. "
                  "다만 정전인 경우 공급자는 예비 부품을 반환한다.")
        offers, _ = self.evaluate(source)
        self.assertEqual([offer["quote"] for offer in offers], ["4영업일 이내"])

    def test_source_inspection_still_shows_both_duties(self):
        source = self.duty + " 다만 정전인 경우 공급자는 예비 부품을 반환한다."
        offers, _ = self.evaluate(source, "교정 기록표와 예비 부품 관련 원문")
        self.assertEqual(len(offers), 2)

    def test_a_matching_explicit_denial_in_the_same_paragraph_keeps_it_unresolved(self):
        for denial in ("매수인은 교정 기록표 제출 의무를 면제받는다.",
                       "매수인은 교정 기록표를 제출할 필요가 없다.",
                       "매수인은 교정 기록표를 제출하지 않는다."):
            with self.subTest(denial=denial):
                self.assertEqual(self.evaluate(self.duty + " " + denial)[0], [])

    def test_a_matching_explicit_denial_outside_the_retrieved_hits_is_reviewed(self):
        text = self.duty + "\n매수인은 교정 기록표 제출 의무를 면제받는다."
        blocks, _ = parse("fiction.txt", text.encode())
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2])

    def test_another_actors_explicit_denial_does_not_cancel_the_requested_actor(self):
        offers, _ = self.evaluate(self.duty + " 공급자는 교정 기록표를 제출하지 않는다.")
        self.assertEqual([offer["quote"] for offer in offers], ["2096-07-14까지"])

    def test_another_objects_explicit_denial_does_not_cancel_the_requested_duty(self):
        offers, _ = self.evaluate(self.duty + " 매수인은 예비 부품을 반환하지 않는다.")
        self.assertEqual([offer["quote"] for offer in offers], ["2096-07-14까지"])

    def test_an_unresolved_denial_is_not_hidden_by_an_independent_condition(self):
        source = (self.duty + " 다만 정전인 경우 공급자는 예비 부품을 반환한다. "
                  "위 제출 의무는 면제한다.")
        self.assertEqual(self.evaluate(source)[0], [])

    def test_an_adjacent_omitted_object_is_not_assumed_to_be_unrelated(self):
        text = self.duty + "\n다만 정전인 경우 제출하지 않는다."
        blocks, _ = parse("fiction.txt", text.encode())
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2])

    def test_absence_and_prohibition_keep_conflicting_deadlines_unresolved(self):
        for denial in ("매수인은 교정 기록표 제출 의무가 없다.",
                       "매수인은 교정 기록표를 제출할 수 없다.",
                       "매수인은 교정 기록표를 제출해서는 안 된다.",
                       "매수인은 교정 기록표 제출을 금지한다."):
            with self.subTest(denial=denial):
                self.assertEqual(self.evaluate(self.duty + " " + denial)[0], [])

    def test_a_prohibition_end_date_is_not_presented_as_a_submission_deadline(self):
        for prohibition in ("제출할 수 없다", "제출해서는 안 된다", "제출하여서는 아니 된다",
                            "제출해서는 아니 된다", "제출을 금한다", "제출하지 아니한다"):
            with self.subTest(prohibition=prohibition):
                source = f"매수인은 2096-07-14까지 교정 기록표를 {prohibition}."
                self.assertEqual(self.evaluate(source)[0], [])

    def test_a_prohibition_question_does_not_reuse_an_unconditional_deadline(self):
        self.assertEqual(self.evaluate(self.duty, "매수인이 교정 기록표를 제출할 수 없는 날짜는?")[0], [])

    def test_formal_negation_outside_search_hits_is_returned_for_review(self):
        text = self.duty + "\n매수인은 교정 기록표를 제출하여서는 아니 된다."
        blocks, _ = parse("fiction.txt", text.encode())
        offers, review = guarded_evidence(self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2])

    def test_a_complete_prohibition_of_another_duty_can_remain_separate(self):
        source = self.duty + " 다만 정전인 경우 공급자는 예비 부품을 반환해서는 안 된다."
        offers, _ = self.evaluate(source)
        self.assertEqual([offer["quote"] for offer in offers], ["2096-07-14까지"])

    def test_replacement_or_backward_references_are_not_assumed_independent(self):
        for antecedent in ("이를 갈음하는 경우", "이에 해당하는 경우", "전항이 적용되는 경우", "제1항이 적용되는 경우"):
            with self.subTest(antecedent=antecedent):
                source = self.duty + f" 다만 {antecedent} 공급자는 예비 부품을 반환한다."
                self.assertEqual(self.evaluate(source)[0], [])

    def test_a_pronoun_inside_the_other_predicate_is_not_part_of_an_object_name(self):
        source = self.duty + " 다만 공급자는 이를 대신하여 예비부품을 반환한다."
        self.assertEqual(self.evaluate(source)[0], [])

    def test_a_party_name_containing_replacement_syllables_is_not_a_reference(self):
        source = self.duty + " 다만 정전인 경우 대신팀은 예비 부품을 반환한다."
        offers, _ = self.evaluate(source)
        self.assertEqual([offer["quote"] for offer in offers], ["2096-07-14까지"])
