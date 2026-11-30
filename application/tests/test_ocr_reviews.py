import unittest

from ocr_reviews import review_context


class OcrReviewTests(unittest.TestCase):
    def context(self, *, corrections=(), refs=None, state="approved", history=(), source="ocr"):
        block = {"id": 1, "text": "원본 2077-03-01 · 사전 확인", "source": source,
                 "corrections": [{"id": index, "text": text} for index, text in enumerate(corrections, 1)]}
        item = {"state": state, "data": {"refs": refs or [{"id": 1, "quote": "2077-03-01"}]}, "history": list(history)}
        return review_context(item, [block])

    def test_original_without_correction_has_no_update(self):
        self.assertEqual(self.context(), ([], {}))

    def test_later_correction_requires_review_of_original_evidence(self):
        updates, versions = self.context(corrections=["원본 2077-03-08 · 사전 확인"])
        self.assertEqual(updates, [{"id": 1, "cited_correction_ids": [0], "latest_correction_id": 1}])
        self.assertEqual(versions, {1: 1})

    def test_pinned_older_correction_is_reported(self):
        updates, _ = self.context(corrections=["보정 하나", "보정 둘"], refs=[{"id": 1, "correction_id": 1}])
        self.assertEqual(updates[0]["cited_correction_ids"], [1])
        self.assertEqual(updates[0]["latest_correction_id"], 2)

    def test_current_correction_does_not_require_another_update_review(self):
        self.assertEqual(self.context(corrections=["보정 하나"], refs=[{"id": 1, "correction_id": 1}]), ([], {}))

    def test_reverting_to_the_pinned_original_text_clears_the_difference(self):
        self.assertEqual(self.context(corrections=["다른 문구", "원본 2077-03-01 · 사전 확인"]), ([], {}))

    def test_approved_acknowledgment_is_retained_after_progress_events(self):
        updates, versions = self.context(corrections=["다른 문구"], history=[
            {"action": "approved", "ocr_review_versions": {"1": 1}}, {"action": "doing"}])
        self.assertEqual(updates, [])
        self.assertEqual(versions, {1: 1})

    def test_another_correction_reopens_the_review(self):
        updates, _ = self.context(corrections=["보정 하나", "보정 둘"], history=[
            {"action": "approved", "ocr_review_versions": {"1": 1}}])
        self.assertEqual(updates[0]["latest_correction_id"], 2)

    def test_edited_draft_cannot_reuse_an_old_approval_acknowledgment(self):
        updates, _ = self.context(corrections=["다른 문구"], state="review", history=[
            {"action": "approved", "ocr_review_versions": {"1": 1}}])
        self.assertEqual(len(updates), 1)

    def test_repeated_evidence_in_the_same_block_is_deduplicated(self):
        updates, _ = self.context(corrections=["보정 하나", "보정 둘"], refs=[
            {"id": 1}, {"id": 1, "correction_id": 1}, {"id": 1}])
        self.assertEqual(updates[0]["cited_correction_ids"], [0, 1])

    def test_change_outside_the_cited_phrase_still_requires_context_review(self):
        updates, _ = self.context(corrections=["원본 2077-03-01 · 사후 확인"])
        self.assertEqual(len(updates), 1)

    def test_non_ocr_sources_are_not_treated_as_corrections(self):
        self.assertEqual(self.context(corrections=["다른 문구"], source="text"), ([], {}))

    def test_an_unrelated_block_does_not_inherit_correction_state(self):
        self.assertEqual(self.context(corrections=["다른 문구"], refs=[{"id": 2}]), ([], {}))
