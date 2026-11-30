import unittest

from documents import parse
from evidence import guarded_evidence, temporal_question
from evaluation.synthetic_attached_deadlines import cases


class AttachedDeadlinesTests(unittest.TestCase):
    def test_predeclared_development(self):
        for row in cases('development'):
            with self.subTest(row['name']):
                blocks,_=parse('synthetic.txt',row['source'].encode())
                offers,_=guarded_evidence(row['question'],blocks,source_blocks=blocks)
                self.assertEqual([o['quote'] for o in offers],[row['expected_quote']] if row['expected_quote'] else [])

    def test_literal_named_fields_and_other_object_modifiers_remain_distinct(self):
        self.assertFalse(temporal_question('「보고서제출일」 명칭을 보여줘'))
        self.assertFalse(temporal_question('보고서제출일지 원문을 보여줘'))
        raw='구매자는 2296-03-19까지 주간보고서를 제출한다.'
        blocks,_=parse('synthetic.txt',raw.encode())
        offers,_=guarded_evidence('구매자의 월간보고서제출기한은?',blocks,source_blocks=blocks)
        self.assertEqual(offers,[])
