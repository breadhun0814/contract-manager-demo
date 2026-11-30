"""Behavioral regressions for dates owned by coordinated affirmative duties."""
import unittest

from documents import parse
from evidence import choose_evidence, guarded_evidence
from evaluation.synthetic_coordination import cases


class CoordinationTests(unittest.TestCase):
    question = "임차인의 점유 증서를 송부하는 기한은?"
    source = "임차인은 2124-04-12까지 점유 증서를 송부하고 2124-05-19까지 인도 명부를 반환한다."

    def inspect(self, source, question=None, first_only=False):
        blocks, _ = parse("synthetic.txt", source.encode())
        return guarded_evidence(question or self.question, blocks[:1] if first_only else blocks, source_blocks=blocks)

    def test_predeclared_development_expectations(self):
        for case in cases("development"):
            with self.subTest(case=case["name"]):
                offers, _ = self.inspect(case["source"], case["question"])
                self.assertEqual([offer["quote"] for offer in offers],
                                 [case["expected_quote"]] if case["expected_quote"] else [])

    def test_conflict_outside_search_results_blocks_newly_scoped_date(self):
        offers, review = self.inspect(self.source + "\n임차인은 2124-06-22까지 점유 증서를 송부한다.", first_only=True)
        self.assertEqual(offers, [])
        self.assertEqual([ref["id"] for ref in review], [1, 2])

    def test_denial_outside_search_results_blocks_model_selection(self):
        blocks, _ = parse("synthetic.txt", (self.source + "\n임차인은 점유 증서를 송부하지 않는다.").encode())
        class MustNotChoose:
            def choose(self, *args):
                raise AssertionError("A known matching denial must be reviewed first")
        quote, review = choose_evidence(MustNotChoose(), self.question, blocks[:1], source_blocks=blocks)
        self.assertEqual(quote, "")
        self.assertIn(2, [ref["id"] for ref in review])

    def test_related_exception_still_blocks_a_split_sentence(self):
        for suffix in (" 다만 분실된 경우 점유 증서를 송부하지 않는다.",
                       "\n다만 분실된 경우 이 의무는 면제된다."):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.inspect(self.source + suffix)[0], [])

    def test_actor_free_queries_do_not_gain_new_date_disambiguation(self):
        for question in ("점유 증서 송부 기한은?", "새봄회사의 점유 증서 송부 기한은?",
                         "임차인의 송부 기한은?"):
            self.assertEqual(self.inspect(self.source, question)[0], [])

    def test_later_recipient_is_not_an_inherited_subject(self):
        raw = "임차인은 인도 명부를 반환하고 임대인에게 2124-05-19까지 점유 증서를 송부한다."
        self.assertEqual([offer["quote"] for offer in self.inspect(raw)[0]], ["2124-05-19까지"])
        self.assertEqual(self.inspect(raw, "임대인의 점유 증서 송부 기한은?")[0], [])

    def test_another_object_in_unretrieved_coordinated_source_is_not_a_conflict(self):
        raw = "임차인은 2124-04-12까지 점유 증서를 송부한다.\n" + self.source
        self.assertEqual([offer["quote"] for offer in self.inspect(raw, first_only=True)[0]], ["2124-04-12까지"])

    def test_selected_quotes_are_verbatim_and_original_context_is_preserved(self):
        class FirstOffer:
            def choose(self, prompt, labels):
                return "B"
        blocks, _ = parse("synthetic.txt", self.source.encode())
        quote, refs = choose_evidence(FirstOffer(), self.question, blocks, source_blocks=blocks)
        self.assertEqual(quote, "2124-04-12까지")
        self.assertEqual(refs, blocks)
        self.assertIn(quote, refs[0]["text"])

    def test_truncated_questions_remain_conservative(self):
        for source in (self.source.replace("반환한다.", "반환하고"),
                       self.source.replace("반환한다.", "반환한다?")):
            self.assertEqual(self.inspect(source)[0], [])

    def test_literal_action_like_object_names_keep_their_own_duty(self):
        source = self.source.replace("점유 증서", "보관 증서")
        question = self.question.replace("점유 증서", "보관 증서")
        self.assertEqual([offer["quote"] for offer in self.inspect(source, question)[0]], ["2124-04-12까지"])
        self.assertEqual(self.inspect(source.replace("보관 증서", "수거 증서"), question)[0], [])
