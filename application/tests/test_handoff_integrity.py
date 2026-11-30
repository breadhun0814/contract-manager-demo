import hashlib
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.verify_handoff import main, verify


class HandoffIntegrityTests(unittest.TestCase):
    def test_text_line_endings_can_differ_but_content_cannot(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            path=root/'source.py'
            path.write_bytes(b'x = 1\r\n')
            entries={'source.py':{'normalization':'lf','sha256':hashlib.sha256(b'x = 1\n').hexdigest()}}
            self.assertEqual(verify(root,entries),[])
            path.write_bytes(b'x = 2\r\n')
            self.assertEqual(verify(root,entries),[{'file':'source.py','reason':'content_mismatch'}])

    def test_binary_bytes_are_never_normalized(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'weights.bin').write_bytes(b'\x00\r\n\xff')
            entries={'weights.bin':{'normalization':'raw','sha256':hashlib.sha256(b'\x00\n\xff').hexdigest()}}
            self.assertEqual(verify(root,entries)[0]['reason'],'content_mismatch')

    def test_missing_and_outside_paths_are_reported_without_reading_them(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            entries={name:{'normalization':'raw','sha256':'unused'} for name in ('missing.py','../outside.txt')}
            results=verify(root,entries)
            self.assertEqual([row['reason'] for row in results],['missing','unreadable_or_outside_root'])

    def test_manifest_has_only_explicit_files_and_never_scans_database(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'data.sqlite').write_bytes(b'private-placeholder')
            (root/'source.py').write_bytes(b'pass\n')
            entries={'source.py':{'normalization':'lf','sha256':hashlib.sha256(b'pass\n').hexdigest()}}
            self.assertEqual(verify(root,entries),[])
            self.assertEqual((root/'data.sqlite').read_bytes(),b'private-placeholder')

    def test_optional_models_keep_source_text_normalization_for_tracked_adapter(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'adapter.json').write_bytes(b'{"r":8}\r\n')
            digest=hashlib.sha256(b'{"r":8}\n').hexdigest()
            manifest={'schema':'contract-manager-handoff-v1','app_commit':'synthetic',
                      'files':{'adapter.json':{'normalization':'lf','sha256':digest}},
                      'local_models':{'adapter.json':{'normalization':'raw','sha256':digest}}}
            path=root/'manifest.json'
            path.write_text(json.dumps(manifest),encoding='utf-8')
            output=io.StringIO()
            with patch('sys.argv',['verify_handoff','--root',str(root),'--manifest',str(path),'--check-models']), redirect_stdout(output):
                self.assertEqual(main(),0)
            self.assertEqual(json.loads(output.getvalue())['checked_files'],1)
