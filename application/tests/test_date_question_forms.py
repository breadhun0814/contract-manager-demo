import unittest

from documents import parse
from evidence import guarded_evidence, temporal_question
from evaluation.synthetic_date_question_forms import cases


class DateQuestionFormsTests(unittest.TestCase):
    def test_predeclared_development(self):
        for row in cases('development'):
            with self.subTest(row['name']):
                blocks,_=parse('synthetic.txt',row['source'].encode())
                offers,_=guarded_evidence(row['question'],blocks,source_blocks=blocks)
                self.assertEqual([o['quote'] for o in offers],[row['expected_quote']] if row['expected_quote'] else [])
        blocks,_=parse('synthetic.txt','구매자는 2293-06-17까지 보고서를 제출한다.'.encode())
        for ending in ('언제지','언제까지냐','언제니','언제까지지요'):
            offers,_=guarded_evidence('구매자의 보고서는 '+ending+'?',blocks,source_blocks=blocks)
            self.assertEqual([o['quote'] for o in offers],['2293-06-17까지'])

    def test_quoted_day_names_do_not_create_a_date_request(self):
        self.assertFalse(temporal_question('「제출날」 문구를 보여줘'))
        self.assertFalse(temporal_question('제출날인증명서 원문을 보여줘'))

    def test_literal_interrogative_object_names_are_not_discarded(self):
        raw='구매자는 2293-06-17까지 언제인가요명부를 제출한다.'
        blocks,_=parse('synthetic.txt',raw.encode())
        offers,_=guarded_evidence('구매자의 언제인가요명부 제출기한은?',blocks,source_blocks=blocks)
        self.assertEqual([o['quote'] for o in offers],['2293-06-17까지'])
