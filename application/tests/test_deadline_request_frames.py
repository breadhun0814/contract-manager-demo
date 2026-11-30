import unittest

from documents import parse
from evidence import content_words, guarded_evidence
from evaluation.synthetic_deadline_request_frames import cases


class DeadlineRequestFramesTests(unittest.TestCase):
    def test_predeclared_development(self):
        for row in cases('development'):
            with self.subTest(row['name']):
                blocks,_=parse('synthetic.txt',row['source'].encode())
                offers,_=guarded_evidence(row['question'],blocks,source_blocks=blocks)
                self.assertEqual([o['quote'] for o in offers],[row['expected_quote']] if row['expected_quote'] else [])

    def test_source_and_quoted_names_are_preserved(self):
        self.assertEqual(content_words('「뭔가요」',question=True),['뭔가요'])
        self.assertEqual(content_words('뭔가요'),['뭔가요'])
        self.assertEqual(content_words('뭔가요',question=True),['언제'])
