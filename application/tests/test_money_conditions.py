"""Monetary citations must retain explicit references and nearby amount changes."""
import unittest

from documents import parse
from evidence import guarded_evidence
from evaluation.synthetic_money_conditions import cases


class MoneyConditionTests(unittest.TestCase):
    query="구매자의 보증금은 얼마인가요?"

    def inspect(self,text):
        blocks,_=parse("synthetic.txt",text.encode())
        return guarded_evidence(self.query,blocks,source_blocks=blocks)

    def test_predeclared_development_references(self):
        for row in cases("development"):
            blocks,_=parse("synthetic.txt",row["source"].encode())
            with self.subTest(case=row["name"]):
                offers,refs=guarded_evidence(row["question"],blocks,source_blocks=blocks)
                self.assertEqual([offer["quote"] for offer in offers],[row["expected_quote"]] if row["expected_quote"] else [])
                self.assertTrue(set(row["required_review_ids"]).issubset({ref["id"] for ref in refs}))

    def test_missing_or_ambiguous_referenced_sections_require_review(self):
        source="제3조 (정산) 구매자의 보증금은 18,000원이다. 제8조를 적용한다."
        for tail in ("", "\n제8조 (특칙) 폐업한 경우 위 금액을 감액한다.\n제8조 (기타) 정전인 경우 위 금액을 감액한다."):
            offers,refs=self.inspect(source+tail)
            self.assertEqual(offers,[])
            self.assertTrue(refs)

    def test_missing_explicit_title_is_not_a_literal_title_mention(self):
        source="구매자의 보증금은 18,000원이다. 「가격 특칙」에 따른다."
        self.assertEqual(self.inspect(source)[0],[])
        literal=source.replace("에 따른다","라는 이름을 기록한다")
        self.assertTrue(self.inspect(literal)[0])

    def test_same_block_anaphora_and_duplicate_chains_preserve_the_antecedent(self):
        for join in (" ","\n"):
            source=join.join(["구매자의 보증금은 18,000원이다.","위 금액은 18,000원이다.","다만 폐업한 경우 위 금액을 감액한다."])
            self.assertEqual(self.inspect(source)[0],[])

    def test_an_unpriced_other_fee_breaks_anaphora_inheritance(self):
        source="구매자의 보증금은 18,000원이다.\n구매자의 수리비는 별도로 정한다.\n다만 폐업한 경우 위 금액을 감액한다."
        self.assertEqual([offer["quote"] for offer in self.inspect(source)[0]],[source.splitlines()[0]])

    def test_another_fee_adjustment_does_not_change_the_first_amount(self):
        source="구매자의 보증금은 18,000원이며 수리비는 3,000원 감액한다."
        self.assertTrue(self.inspect(source)[0])

    def test_a_component_adjustment_keeps_a_stated_total_under_review(self):
        source="구매자의 대금과 보증금의 합계는 18,000원이다.\n구매자는 보증금을 3,000원 감액한다."
        blocks,_=parse("synthetic.txt",source.encode())
        offers,refs=guarded_evidence("구매자의 대금과 보증금의 합계는 얼마인가요?",blocks,source_blocks=blocks)
        self.assertEqual(offers,[])
        self.assertEqual([ref["id"] for ref in refs],[1,2])


if __name__=="__main__":
    unittest.main()
