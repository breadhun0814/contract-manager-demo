import unittest

from documents import parse
from evidence import guarded_evidence
from evaluation.synthetic_nonbinding import cases


class NonbindingTests(unittest.TestCase):
    def inspect(self, raw, question="임차인의 교신 명부 제출일은?"):
        blocks, _ = parse("synthetic.txt", raw.encode())
        return guarded_evidence(question, blocks, source_blocks=blocks)

    def test_development_predicates(self):
        for case in cases("development"):
            with self.subTest(case=case["name"]):
                offers, _ = self.inspect(case["source"], case["question"])
                self.assertEqual([offer["quote"] for offer in offers],
                                 [case["expected_quote"]] if case["expected_quote"] else [])

    def test_permission_does_not_hide_a_conflicting_date(self):
        raw = ("임차인은 2222-03-24까지 교신 명부를 제출한다.\n"
               "임차인은 2222-04-25까지 교신 명부를 제출할 권리가 있다.")
        self.assertEqual(self.inspect(raw)[0], [])

    def test_an_object_modifier_is_not_the_actual_predicates_modality(self):
        raw = "임차인은 2222-03-24까지 제출 가능 보고서를 보관한다."
        offers, _ = self.inspect(raw, "임차인의 보고서 보관일은?")
        self.assertEqual([offer["quote"] for offer in offers], ["2222-03-24까지"])

    def test_non_temporal_rights_source_inspection_is_preserved(self):
        raw = "임차인은 2222-03-24까지 교신 명부를 제출할 권리가 있다."
        self.assertTrue(self.inspect(raw, "교신 명부 관련 권리 원문")[0])
