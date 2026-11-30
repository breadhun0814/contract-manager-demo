"""New fictional development cases, independent of the frozen evaluations."""
import unittest

from clause_links import ClauseLinks
from documents import parse
from evidence import guarded_candidates, guarded_evidence


class HandoffDevelopmentTests(unittest.TestCase):
    def test_compound_target_is_not_reduced_to_its_generic_suffix(self):
        hits = [
            {"id": 1, "text": "수탁자는 2089-03-18까지 저압 세척표를 제출한다."},
            {"id": 2, "text": "수탁자는 2089-03-23까지 고압세척표를 제출한다."},
        ]
        offers = guarded_candidates("수탁자의 고압 세척표 제출 기한은?", hits)
        self.assertEqual([(offer["id"], offer["quote"]) for offer in offers], [(2, "2089-03-23까지")])

    def test_related_exception_outside_search_hits_blocks_deadline_citation(self):
        scenario = "\n".join((
            "제12조 (검품) 운영사는 2088-04-04까지 압력 확인표를 제출한다.",
            "다만 시운전이 중단된 경우 압력 확인표를 제출하지 않는다.",
        ))
        blocks, _ = parse("fiction.txt", scenario.encode())
        question = "압력 확인표 제출 기한은?"
        self.assertTrue(guarded_candidates(question, blocks[:1]))
        self.assertEqual(guarded_candidates(question, blocks[:1], source_blocks=blocks), [])
        unrelated = scenario.replace("압력 확인표를 제출하지 않는다.", "냉각수 장부를 보관하지 않는다.")
        other_blocks, _ = parse("fiction.txt", unrelated.encode())
        self.assertTrue(guarded_candidates(question, other_blocks[:1], source_blocks=other_blocks))

    def test_invalid_calendar_date_is_not_quoted_as_a_general_deadline(self):
        hit = {"id": 1, "text": "구매자는 2087-02-29까지 시험판을 반환한다."}
        self.assertEqual(guarded_candidates("시험판 반환 기한은?", [hit]), [])
        negated = {"id": 1, "text": "구매자는 2088-02-29까지 시험판을 반환하지 않는다."}
        self.assertEqual(guarded_candidates("시험판 반환 기한은?", [negated]), [])

    def test_conflicting_deadline_outside_search_hits_blocks_citation(self):
        scenario = "\n".join((
            "제3조 (기록) 담당자는 2088-04-04까지 관측 기록표를 제출한다.",
            "제20조 (제출) 담당자는 2088-04-07까지 관측 기록표를 제출한다.",
        ))
        blocks, _ = parse("fiction.txt", scenario.encode())
        question = "관측 기록표 제출 기한은?"
        self.assertTrue(guarded_candidates(question, blocks[:1]))
        offers, review = guarded_evidence(question, blocks[:1], source_blocks=blocks)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2])
        self.assertEqual(guarded_evidence(question, blocks[:1], source_blocks=blocks[:1]),
                         (guarded_candidates(question, blocks[:1]), []))

    def test_same_calendar_date_in_two_formats_keeps_the_actual_source_quote(self):
        question = "측정 기록표 제출 기한은?"
        source = ("구매자는 2088년 4월 4일 까지 측정 기록표를 제출한다.\n"
                  "구매자는 2088-04-04까지 측정 기록표를 제출한다.")
        hits, _ = parse("fiction.txt", source.encode())
        offers, review = guarded_evidence(question, hits, source_blocks=hits)
        self.assertEqual([(offer["id"], offer["quote"]) for offer in offers], [(1, "2088년 4월 4일 까지")])
        self.assertEqual(review, [])
        hits[1]["text"] = hits[1]["text"].replace("까지", "이전")
        offers, review = guarded_evidence(question, hits[:1], source_blocks=hits)
        self.assertEqual(offers, [])
        self.assertEqual([block["id"] for block in review], [1, 2])

    def test_team_name_and_action_equivalence_keep_the_target(self):
        hits = [
            {"id": 1, "text": "동부 보전팀은 2086-04-03까지 필름 원본을 반환한다."},
            {"id": 2, "text": "서부 보전팀은 2086-04-08까지 필름 원본을 반환한다."},
            {"id": 3, "text": "동부 보전팀은 2086-04-09까지 대여 봉투를 반환한다."},
        ]
        offers = guarded_candidates("동부 보전팀의 필름 원본 반납 기한은?", hits)
        self.assertEqual([(offer["id"], offer["quote"]) for offer in offers], [(1, "2086-04-03까지")])
        self.assertEqual(guarded_candidates("남부 보전팀의 필름 원본 반납 기한은?", hits), [])
        self.assertEqual(guarded_candidates("필름 원본 반납 기한은?", hits), [])

    def test_actorless_exception_with_shared_topic_and_intervening_note(self):
        text = "\n".join((
            "제3조 (보관) 작업실은 빔 렌즈를 반환한다.",
            "사용 번호를 기록한다.",
            "빔 렌즈의 반납은 상자가 깨진 경우 제외한다.",
            "제4조 (폐기) 빔 렌즈 반납은 포장이 찢어진 경우 제외한다.",
        ))
        blocks, _ = parse("fiction.txt", text.encode())
        self.assertEqual([item["id"] for item in ClauseLinks(blocks).candidates([{"id": 1}])], [3])
