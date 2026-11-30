"""Fresh development regressions for actor and condition ambiguity, without model calls."""
import unittest

from evidence import choose_evidence, guarded_candidates


class EvidenceScopeTests(unittest.TestCase):
    def setUp(self):
        self.hit = {"id": 1, "text": "해든센터는 2071-04-18까지 점검표를 제출한다."}

    def test_possessive_actor_must_match_the_source_subject(self):
        for question in ("은솔센터의 점검표 제출 기한은?", "은솔센터 담당자의 점검표 제출 기한은?"):
            with self.subTest(question=question):
                self.assertEqual(guarded_candidates(question, [self.hit]), [])
        offers = guarded_candidates("해든센터의 점검표 제출 기한은?", [self.hit])
        self.assertEqual([offer["quote"] for offer in offers], ["2071-04-18까지"])

    def test_organization_suffix_is_not_an_actor_match(self):
        hit = {"id": 2, "text": "은솔해든센터는 2071-04-18까지 점검표를 제출한다."}
        for question in ("해든센터가 점검표를 제출하는 기한은?", "해든센터의 점검표 제출 기한은?"):
            with self.subTest(question=question):
                self.assertEqual(guarded_candidates(question, [hit]), [])

    def test_two_subjects_in_one_sentence_defer_even_with_only_one_date(self):
        hit = {"id": 2, "text": "은솔센터는 점검표를 검토하고 해든센터는 2071-04-18까지 점검표를 제출한다."}
        for question in ("은솔센터가 점검표를 제출하는 기한은?", "점검표 제출 기한은?"):
            with self.subTest(question=question):
                self.assertEqual(guarded_candidates(question, [hit]), [])

    def test_separate_sentences_keep_their_own_subjects(self):
        hit = {"id": 2, "text": "은솔센터는 점검표를 검토한다. 해든센터는 2071-04-18까지 점검표를 제출한다."}
        self.assertEqual(guarded_candidates("은솔센터의 점검표 제출 기한은?", [hit]), [])
        offers = guarded_candidates("해든센터의 점검표 제출 기한은?", [hit])
        self.assertEqual([offer["quote"] for offer in offers], ["2071-04-18까지"])

    def test_conditional_questions_defer_without_deciding_applicability(self):
        for branch in ("검수에 불합격한 경우", "검수 불합격 시", "검수에 불합격하면", "검수하지 않았을 때"):
            with self.subTest(branch=branch):
                question = f"{branch} 해든센터가 점검표를 제출하는 기한은?"
                self.assertEqual(guarded_candidates(question, [self.hit]), [])

    def test_conditional_source_does_not_become_an_unqualified_deadline(self):
        for raw in (
            "해든센터는 검수에 합격한 경우 2071-04-18까지 점검표를 제출한다.",
            "해든센터는 2071-04-18까지 점검표를 제출한다. 다만 검수 불합격 시 제출하지 않는다.",
            "검수에 합격하면 해든센터는 2071-04-18까지 점검표를 제출한다.",
        ):
            with self.subTest(raw=raw):
                self.assertEqual(guarded_candidates("해든센터의 점검표 제출 기한은?", [{"id": 2, "text": raw}]), [])

    def test_spaced_exemption_requests_defer(self):
        for phrase in ("면제 받은 대상의", "면제 된 대상의", "예외 적용 대상의"):
            with self.subTest(phrase=phrase):
                self.assertEqual(guarded_candidates(f"{phrase} 점검표 제출 기한은?", [self.hit]), [])

    def test_unconditional_relative_deadlines_still_offer_verbatim_quotes(self):
        hit = {"id": 2, "text": "해든센터는 검수 완료 후 6영업일 이내 점검표를 제출한다."}
        offers = guarded_candidates("해든센터의 점검표 제출 기한은?", [hit])
        self.assertEqual([offer["quote"] for offer in offers], ["6영업일 이내"])

    def test_ambiguous_evidence_never_reaches_model_selection(self):
        class MustNotChoose:
            def choose(self, prompt, labels):
                raise AssertionError("An ambiguous deadline must not reach the model")

        self.assertEqual(choose_evidence(MustNotChoose(), "은솔센터의 점검표 제출 기한은?", [self.hit]), ("", []))

    def test_non_temporal_source_inspection_remains_available(self):
        hit = {"id": 2, "text": "해든센터는 검수에 합격한 경우 점검표를 제출한다."}
        self.assertTrue(guarded_candidates("점검표 관련 원문", [hit]))


class EvidenceDutyScopeTests(unittest.TestCase):
    def test_same_actor_does_not_make_another_duty_relevant(self):
        hit = {"id": 1, "text": "매수인은 2074-05-16까지 대금을 지급한다."}
        for question in ("매수인의 장비 반환 기한은?", "매수인의 보증금 지급 기한은?"):
            with self.subTest(question=question):
                self.assertEqual(guarded_candidates(question, [hit]), [])

    def test_same_object_with_a_different_action_defers(self):
        hit = {"id": 1, "text": "매수인은 2074-05-16까지 점검표를 보관한다."}
        self.assertEqual(guarded_candidates("매수인의 점검표 제출 기한은?", [hit]), [])

    def test_shared_place_does_not_replace_the_requested_object(self):
        hit = {"id": 1, "text": "매수인은 2074-05-16까지 중앙 창고 출입증을 반환한다."}
        self.assertEqual(guarded_candidates("매수인의 중앙 창고 열쇠 반환 기한은?", [hit]), [])

    def test_duty_inflections_and_question_modifiers_are_supported(self):
        hit = {"id": 1, "text": "매수인은 2074-05-16까지 보증금을 지급한다."}
        for question in ("매수인이 보증금을 지급해야 하는 정확한 기한은?", "보증금을 지급할 날짜는?",
                         "매수인이 보증금을 지급하는 기한은?", "보증금을 지급하는지 기한을 알려줘"):
            with self.subTest(question=question):
                self.assertEqual([offer["quote"] for offer in guarded_candidates(question, [hit])], ["2074-05-16까지"])

    def test_coordinated_duties_do_not_share_a_single_date_implicitly(self):
        hit = {"id": 1, "text": "매수인은 보관함을 반환하고 2074-05-16까지 대금을 지급한다."}
        self.assertEqual(guarded_candidates("매수인의 보관함 반환 기한은?", [hit]), [])

    def test_actor_only_deadline_question_has_no_duty_scope(self):
        hit = {"id": 1, "text": "매수인은 2074-05-16까지 대금을 지급한다."}
        self.assertEqual(guarded_candidates("매수인의 기한은?", [hit]), [])

    def test_action_only_question_keeps_an_unambiguous_match(self):
        hit = {"id": 1, "text": "매수인은 2074-05-16까지 대금을 지급한다."}
        self.assertEqual([offer["quote"] for offer in guarded_candidates("매수인의 지급 기한은?", [hit])], ["2074-05-16까지"])

    def test_unqualified_actor_does_not_block_an_exact_object_and_action(self):
        hit = {"id": 1, "text": "납품자는 2074-05-16까지 접수증을 교부한다."}
        self.assertEqual([offer["quote"] for offer in guarded_candidates("접수증 교부 기한은?", [hit])], ["2074-05-16까지"])
