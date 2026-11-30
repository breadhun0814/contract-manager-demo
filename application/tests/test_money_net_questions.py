import unittest

from documents import parse
from evidence import guarded_evidence
from evaluation.synthetic_money_net_questions import cases


class MoneyNetQuestionTests(unittest.TestCase):
    def test_predeclared_development(self):
        for row in cases('development'):
            with self.subTest(row['name']):
                blocks,_=parse('synthetic.txt',row['source'].encode())
                offers,_=guarded_evidence(row['question'],blocks,source_blocks=blocks)
                self.assertEqual([o['quote'] for o in offers],[row['expected_quote']] if row['expected_quote'] else [])

    def test_explicit_qualified_sum_and_difference_remain_available(self):
        for row in cases('development'):
            if row['name'] not in ('stated_sum','stated_difference'):
                continue
            for word in ('합계','차액'):
                if word in row['question']:
                    raw=row['source'].replace(word,'최종 '+word)
                    question=row['question'].replace(word,'최종 '+word)
                    blocks,_=parse('synthetic.txt',raw.encode())
                    offers,_=guarded_evidence(question,blocks,source_blocks=blocks)
                    self.assertEqual([offer['quote'] for offer in offers],[raw])
