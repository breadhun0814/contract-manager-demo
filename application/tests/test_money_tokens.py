"""Money tokens must remain complete in both source and bounded quote."""
import unittest

from documents import parse
from evidence import guarded_evidence, money_claims
from evaluation.synthetic_money_tokens import cases


class MoneyTokenTests(unittest.TestCase):
    def inspect(self, source):
        blocks, _ = parse("synthetic.txt", source.encode())
        return guarded_evidence("구매자의 보증금은 얼마인가요?", blocks, source_blocks=blocks)[0]

    def test_predeclared_development_tokens(self):
        for row in cases("development"):
            blocks, _ = parse("synthetic.txt", row["source"].encode())
            with self.subTest(case=row["name"]):
                offers, _ = guarded_evidence(row["question"], blocks, source_blocks=blocks)
                self.assertEqual([offer["quote"] for offer in offers], [row["expected_quote"]] if row["expected_quote"] else [])

    def test_currency_prefixes_do_not_hide_bad_grouping_or_identifier_suffixes(self):
        for value in ("₩12,50", "$12.50.75", "USD 12,50", "€12ABC", "$12이벤트", "₩12분류", "12,000원칙", "$12%"):
            with self.subTest(value=value):
                self.assertEqual(self.inspect("구매자의 보증금은 " + value + "이다."), [])

    def test_a_quote_cannot_shrink_a_long_currency_value(self):
        prefix = "구매자의 보증금은 "
        for value in ("₩" + "7" * 20, "USD " + "8" * 20, "$" + "9" * 12 + ".75"):
            padding = ("대조기록 " * 90)[:347 - len(prefix)] + " "
            raw = padding + prefix + value + "이다."
            self.assertEqual(len(money_claims(raw)), 1)
            self.assertEqual(self.inspect(raw), [])

    def test_complete_values_before_the_quote_limit_remain_verbatim(self):
        raw = "구매자의 보증금은 $123.75이다. " + "원본 대조 기록 " * 80
        offers = self.inspect(raw)
        self.assertEqual([offer["quote"] for offer in offers], ["구매자의 보증금은 $123.75이다."])

    def test_original_currency_particle_and_formula_forms_remain_available(self):
        for value in ("12,500원이다", "12,500원입니다", "12,500원정", "12,500원씩", "12,500원 이상이다",
                      "$12.50이다", "250USD이다", "기준금액의 5%로 정한다"):
            with self.subTest(value=value):
                self.assertTrue(self.inspect("구매자의 보증금은 " + value + "."))


if __name__ == "__main__":
    unittest.main()
