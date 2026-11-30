"""New synthetic development cases for review-only implicit clause suggestions."""
import unittest

from clause_links import ClauseLinks


def blocks(*lines):
    return [{"id": index, "text": line, "page": None, "box": None}
            for index, line in enumerate(lines, 1)]


class ImplicitClauseTests(unittest.TestCase):
    def candidates(self, *lines, ref=1):
        return ClauseLinks(blocks(*lines)).candidates([{"id": ref}])

    def test_adjacent_condition_in_same_article_is_a_review_candidate(self):
        found = self.candidates(
            "제3조 (반납) 임차인은 2072-03-18까지 보관함을 반환한다.",
            "다만 현장 점검이 완료된 경우에만 이 의무를 이행한다.",
        )
        self.assertEqual([(item["id"], item["kind"]) for item in found], [(2, "adjacent")])
        self.assertIn("명시적 참조 없음", found[0]["reason"])

    def test_unheaded_neighbor_and_preceding_condition_are_supported(self):
        found = self.candidates("다만 검수가 완료된 경우에만 아래 의무를 이행한다.",
                                "구매자는 2072-03-18까지 대금을 지급한다.", ref=2)
        self.assertEqual([item["id"] for item in found], [1])

    def test_separate_article_requires_same_actor_and_specific_topic(self):
        found = self.candidates(
            "제3조 (정산) 구매자는 2072-03-18까지 대금을 지급한다.",
            "제6조 (보관) 운영자는 장부를 보관한다.",
            "제9조 (보류) 구매자는 검수 미완료 시 대금 지급을 보류한다.",
        )
        self.assertEqual([(item["id"], item["kind"]) for item in found], [(3, "topic")])
        self.assertIn("구매자", found[0]["reason"])
        self.assertIn("대금", found[0]["reason"])

    def test_other_actor_with_the_same_action_is_not_suggested(self):
        self.assertEqual(self.candidates(
            "제3조 (정산) 구매자는 대금을 지급한다.",
            "제9조 (보류) 공급자는 검수 미완료 시 대금 지급을 보류한다.",
        ), [])

    def test_shared_dates_and_generic_words_do_not_establish_a_topic(self):
        self.assertEqual(self.candidates(
            "제3조 (정산) 구매자는 2072-03-18까지 대금을 지급한다.",
            "제9조 (보류) 구매자는 2072-03-18까지 검수 미완료 시 보증금을 지급한다.",
        ), [])

    def test_plain_repeated_duties_without_qualifiers_are_not_candidates(self):
        self.assertEqual(self.candidates(
            "제3조 (정산) 구매자는 대금을 지급한다.",
            "제9조 (별도 정산) 구매자는 추가 대금을 지급한다.",
        ), [])

    def test_qualifier_in_a_heading_alone_is_not_an_implicit_condition(self):
        self.assertEqual(self.candidates(
            "제3조 (정산 예외)", "구매자는 대금을 지급한다.", ref=2,
        ), [])

    def test_explicit_reference_to_another_article_prevents_implicit_guess(self):
        self.assertEqual(self.candidates(
            "제3조 (정산) 구매자는 대금을 지급한다.",
            "제9조 (보류) 제17조에도 불구하고 구매자는 대금 지급에서 제외한다.",
        ), [])

    def test_ambiguous_article_numbers_do_not_gain_implicit_links(self):
        self.assertEqual(self.candidates(
            "제3조 (정산) 구매자는 대금을 지급한다.",
            "제3조 (다른 정산) 구매자는 검수 미완료 시 대금 지급을 보류한다.",
        ), [])

    def test_pdf_page_order_controls_adjacency(self):
        material = blocks("제3조 (정산) 구매자는 대금을 지급한다.",
                          "다만 검수 완료 시 이 의무를 이행한다.", "계약 관리 안내")
        material[0].update(page=1, box=[0, 10, 100, 20])
        material[1].update(page=1, box=[0, 30, 100, 40])
        material[2].update(page=2, box=[0, 10, 100, 20])
        found = ClauseLinks([material[2], material[0], material[1]]).candidates([{"id": 1}])
        self.assertEqual([item["id"] for item in found], [2])

    def test_distant_subjectless_condition_is_not_linked_by_proximity(self):
        self.assertEqual(self.candidates(
            "구매자는 대금을 지급한다.", "다른 의무의 설명", "검수가 완료된 경우에만 이행한다.",
        ), [])

    def test_added_candidate_is_not_suggested_again(self):
        links = ClauseLinks(blocks("제3조 (정산) 구매자는 대금을 지급한다.",
                                  "다만 검수가 완료된 경우에만 이행한다."))
        self.assertEqual(links.candidates([{"id": 1}, {"id": 2}]), [])

    def test_explicit_candidates_take_priority_over_implicit_limit(self):
        lines = ["제3조 (정산) 구매자는 대금을 지급한다. 제99조를 따른다."]
        lines.extend(f"제{number}조 (보류) 구매자는 검수 미완료 시 대금 지급을 보류한다."
                     for number in range(10, 25))
        lines.append("제99조 (승인) 승인이 확인된 경우에는 이행한다.")
        found = self.candidates(*lines)
        self.assertEqual(len(found), 12)
        self.assertEqual(found[0]["id"], len(lines))
        self.assertEqual(found[0]["kind"], "reference")
