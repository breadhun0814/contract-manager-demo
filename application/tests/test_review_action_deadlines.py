"""Fictional development probes for distinct actions on the same object."""
import unittest

from documents import parse
from evidence import guarded_candidates


class ReviewActionDeadlineTests(unittest.TestCase):
    def offers(self, question, *sentences):
        blocks, _ = parse("fiction.txt", "\n".join(sentences).encode())
        return [(offer["id"], offer["quote"])
                for offer in guarded_candidates(question, blocks, source_blocks=blocks)]

    def test_requested_confirmation_is_distinct_from_submission(self):
        submission = "구매자는 2161-02-19까지 체결 목록을 제출한다."
        confirmation = "구매자는 2161-02-23까지 체결 목록을 확인한다."
        question = "구매자의 체결 목록 확인 기한은?"
        self.assertEqual(self.offers(question, submission), [])
        self.assertEqual(self.offers(question, submission, confirmation), [(2, "2161-02-23까지")])

    def test_processing_requires_its_own_predicate(self):
        mention = "운영자는 2162-06-01까지 배정 명부 처리 결과를 제출한다."
        processing = "운영자는 2162-06-07까지 배정 명부를 처리한다."
        question = "운영자의 배정 명부 처리기한은?"
        self.assertEqual(self.offers(question, mention), [])
        self.assertEqual(self.offers(question, mention, processing), [(2, "2162-06-07까지")])

    def test_trailing_lookup_keeps_the_requested_submission(self):
        submission = "구매자는 2161-02-19까지 체결 목록을 제출한다."
        for question in ("구매자의 체결 목록 제출 기한을 확인해 주세요",
                         "구매자의 체결 목록 제출기한 확인"):
            with self.subTest(question=question):
                self.assertEqual(self.offers(question, submission), [(1, "2161-02-19까지")])

    def test_company_alias_requires_a_definition_in_the_source_version(self):
        question = "남솔회사의 습도 관측표 제출 기한은?"
        duty = "주식회사 새솔은 2173-09-14까지 습도 관측표를 제출한다."
        definition = '주식회사 새솔(이하 "남솔회사"라 한다).'
        self.assertEqual(self.offers(question, duty), [])
        self.assertEqual(self.offers(question, definition, duty), [(2, "2173-09-14까지")])
        quoted = '위탁자는 “주식회사 새솔(이하 "남솔회사"라 한다)”라는 표제를 사용한다.'
        self.assertEqual(self.offers(question, quoted, duty), [])
        conflicting = '주식회사 단솔(이하 "남솔회사"라 한다).'
        self.assertEqual(self.offers(question, definition, conflicting, duty), [])
        exception = "다만 일정이 취소된 경우 남솔회사는 습도 관측표를 제출하지 않는다."
        self.assertEqual(self.offers(question, definition, duty, exception), [])

    def test_separate_condition_cannot_borrow_an_action_mentioned_in_its_trigger(self):
        question = "매수인의 질소 관측표 제출 기한은?"
        duty = "매수인은 2181-04-06까지 질소 관측표를 제출한다."
        other = "다만 창고 장부 제출이 늦은 경우 매수인은 질소 관측표를 확인한다."
        self.assertEqual(self.offers(question, duty, other), [(1, "2181-04-06까지")])
        self.assertEqual(self.offers(question, duty, other.replace("확인한다", "제출한다")), [])
        self.assertEqual(self.offers(question, duty, other.replace("창고 장부", "질소 관측표")), [])

    def test_internal_noun_letters_are_preserved_in_an_exact_object(self):
        question = "매수인의 운영 차이 기록표 제출 기한은?"
        wanted = "매수인은 2182-05-06까지 운영 차이 기록표를 제출한다."
        other = "매수인은 2182-05-09까지 기존 기록표를 제출한다."
        self.assertEqual(self.offers(question, wanted, other), [(1, "2182-05-06까지")])
        self.assertEqual(self.offers(question, other), [])
        self.assertEqual(self.offers(question, wanted, wanted.replace("05-06", "05-10")), [])

    def test_receipt_and_approval_require_explicit_source_actions(self):
        receipt = "구매자는 2191-03-10까지 연마 도면을 수령한다."
        dispatch = "구매자는 2191-03-08까지 연마 도면을 발송한다."
        question = "구매자의 연마 도면 수령 기한은?"
        self.assertEqual(self.offers(question, dispatch), [])
        self.assertEqual(self.offers(question, dispatch, receipt), [(2, "2191-03-10까지")])
        approval = "매수인은 2192-03-10까지 생산 계획표를 승인한다."
        review = "매수인은 2192-03-08까지 생산 계획표를 검토한다."
        question = "매수인의 생산 계획표 승인 기한은?"
        self.assertEqual(self.offers(question, review), [])
        self.assertEqual(self.offers(question, review, approval), [(2, "2192-03-10까지")])

    def test_article_exception_applies_to_its_named_duty(self):
        question = "구매자의 교환 명부 제출 기한은?"
        source = "제9조 (재고) 구매자는 2194-05-06까지 교환 명부를 제출한다. 구매자는 예비 장부를 보관한다."
        exception = "제12조 (정전) 정전인 경우 제9조의 보관 의무를 면제한다."
        self.assertEqual(self.offers(question, source, exception), [(1, "2194-05-06까지")])
        self.assertEqual(self.offers(question, source, exception.replace("보관", "제출")), [])
        self.assertEqual(self.offers(question, source, exception.replace("보관 ", "")), [])
        self.assertEqual(self.offers(question, source, exception + " 제9조의 제출 의무도 적용하지 않는다."), [])
        self.assertEqual(self.offers(question, source.split(" 구매자는 예비")[0], exception), [])
        blanket = exception.replace("경우 ", "경우 전체 의무를 면제하고 ")
        self.assertEqual(self.offers(question, source, blanket), [])
