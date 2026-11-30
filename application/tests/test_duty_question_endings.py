import unittest

from documents import parse
from evidence import content_words, guarded_evidence
from evaluation.synthetic_duty_question_endings import cases


class DutyQuestionEndingsTests(unittest.TestCase):
    def test_predeclared_development(self):
        for row in cases('development'):
            with self.subTest(row['name']):
                blocks,_=parse('synthetic.txt',row['source'].encode())
                offers,_=guarded_evidence(row['question'],blocks,source_blocks=blocks)
                self.assertEqual([o['quote'] for o in offers],[row['expected_quote']] if row['expected_quote'] else [])

    def test_source_interrogatives_are_not_rewritten_as_affirmative_duties(self):
        self.assertNotIn('제출',content_words('제출해야하나'))
        self.assertIn('제출',content_words('제출해야하나',question=True))
        raw='구매자는 2298-10-17까지 보고서를 제출해야하나?'
        blocks,_=parse('synthetic.txt',raw.encode())
        offers,_=guarded_evidence('구매자의 보고서 제출기한은?',blocks,source_blocks=blocks)
        self.assertEqual(offers,[])
