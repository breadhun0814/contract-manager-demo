"""Recover bounded source quotes only for explicitly bound monetary questions."""
import unittest

from documents import parse
from evidence import choose_evidence, guarded_evidence
from evaluation.synthetic_money_retrieval import cases


class MoneyRetrievalTests(unittest.TestCase):
    question = "구매자의 보증금은 얼마인가요?"
    quote = "구매자의 보증금은 17,000원이다."

    def test_predeclared_development_quotes_survive_retrieval_omission(self):
        for row in cases("development"):
            blocks, _ = parse("synthetic.txt", row["source"].encode())
            # Deliberately omit the annotated answer; no model/embedding shortcut.
            hits = [block for block in blocks if block["id"] not in row["expected_ref_ids"]][:4]
            with self.subTest(case=row["name"]):
                offers, _ = guarded_evidence(row["question"], hits, source_blocks=blocks)
                self.assertEqual([(offer["quote"], offer["id"]) for offer in offers],
                                 [(row["expected_quote"], row["expected_ref_ids"][0])] if row["expected_quote"] else [])

    def test_a_supplemented_quote_keeps_its_source_metadata(self):
        class SelectQuote:
            def choose(self, *_):
                return "B"
        note = {"id": 1, "text": "보증금 원문 분류 번호는 N001이다."}
        source = {"id": 29, "text": self.quote, "page": 3, "source": "ocr_corrected", "correction_id": 4}
        self.assertEqual(choose_evidence(SelectQuote(), self.question, [note], source_blocks=[note, source]),
                         (self.quote, [source]))

    def test_generic_or_ownerless_questions_do_not_expand_retrieval(self):
        note = {"id": 1, "text": "보증금 관련 원문 분류를 기록한다."}
        source = {"id": 2, "text": self.quote}
        for question in ("보증금은 얼마인가요?", "구매자의 금액은 얼마인가요?"):
            self.assertEqual(guarded_evidence(question, [note], source_blocks=[note, source])[0], [])
        self.assertEqual(guarded_evidence(self.question, [note])[0], [])

    def test_supplementation_keeps_owner_condition_and_conflict_guards(self):
        note = {"id": 1, "text": "보증금 원문 분류를 기록한다."}
        source = {"id": 2, "text": self.quote}
        for tail in ("구매자의 보증금은 29,000원이다.", "다만 파산한 경우 구매자의 보증금은 면제된다."):
            blocks = [note, source, {"id": 3, "text": tail}]
            offers, refs = guarded_evidence(self.question, [note], source_blocks=blocks)
            self.assertEqual(offers, [])
            self.assertIn(2, [ref["id"] for ref in refs])
            self.assertIn(3, [ref["id"] for ref in refs])
        other = {"id": 3, "text": self.quote.replace("구매자", "공급자")}
        self.assertEqual(guarded_evidence(self.question, [note], source_blocks=[note, other])[0], [])

    def test_time_and_literal_inspection_queries_do_not_gain_a_money_fallback(self):
        blocks, _ = parse("synthetic.txt", "보증금 원문 분류를 기록한다.\n구매자는 2249-04-12까지 보증금을 납부한다.".encode())
        note, source = blocks
        for question in ("구매자의 보증금 납부 기한은?", "구매자의 보증금 원문을 보여줘"):
            offers, _ = guarded_evidence(question, [note], source_blocks=[note, source])
            self.assertTrue(all(offer["id"] == 1 for offer in offers))


if __name__ == "__main__":
    unittest.main()
