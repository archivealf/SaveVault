"""keepedits: "Send the originals, keep my edits" on the Send back step, and Undo all edits, first keep a copy of the
open download with its edits (app.stash_edits, POST /api/stash-edits), so putting the originals back never loses the
edits for good. The copy is a download of its own, never marked as sent."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


class Stash(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / 'sessions'
        self.src = root / '20261217-191206'
        for d in ('orig', 'mod', 'lib', 'upload'):
            (self.src / d).mkdir(parents=True)
        (self.src / 'mod' / 'sdimg_SAVEDATASARC0014.edits.json').write_text('{}')
        (self.src / 'uploaded').write_text('')
        (self.src / 'send-ready').write_text('')
        self.patches = [mock.patch.object(app, 'console_dir', lambda: Path(self.tmp.name)),
                        mock.patch.object(app, 'scans_changed', lambda: None),
                        mock.patch.dict(app.STATE, {'session': str(self.src), 'console': {'hostId': 'C0151B1E4588'}, 'localEdit': None,
                                                    'slots': [{'file': 'sdimg_SAVEDATASARC0014', 'modified': True}]}),
                        mock.patch.dict(app.JOB, {'status': 'idle'})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_a_copy_with_the_edits_and_never_sent(self):
        got = app.stash_edits()['id']
        copy = self.src.parent / got
        self.assertNotEqual(got, self.src.name)
        self.assertRegex(got, r'^[0-9]{8}-[0-9]{6}$')                # opened like any download (POST /api/open-history)
        self.assertTrue((copy / 'mod' / 'sdimg_SAVEDATASARC0014.edits.json').is_file())
        for gone in ('uploaded', 'send-ready', 'upload'):
            self.assertFalse((copy / gone).exists(), gone)
        self.assertEqual((copy / 'stashed-from.txt').read_text(), self.src.name)
        self.assertTrue((self.src / 'uploaded').exists())               # the open download is left as it was

    def test_two_copies_in_the_same_second_get_their_own_folders(self):
        self.assertNotEqual(app.stash_edits()['id'], app.stash_edits()['id'])

    def test_nothing_edited_is_refused(self):
        with mock.patch.dict(app.STATE, {'slots': [{'file': 'x', 'modified': False}]}):
            with self.assertRaises(app.Fail):
                app.stash_edits()

    def test_not_while_a_job_runs(self):
        with mock.patch.dict(app.JOB, {'status': 'running'}):
            with self.assertRaises(app.Fail):
                app.stash_edits()


class Page(unittest.TestCase):
    def test_the_route(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("if path == '/api/stash-edits':", src)

    def test_the_button_on_the_send_back_step(self):
        self.assertIn('data-act="stash-originals"', JS)
        self.assertIn('Send the originals, keep my edits', JS)

    def test_undo_keeps_a_copy_first(self):
        undo = JS[JS.index("if (a === 'restore') {"):]
        undo = undo[:undo.index('return;\n    }')]
        self.assertIn("api('/api/stash-edits'", undo)
        self.assertIn('undo()', undo)


if __name__ == '__main__':
    unittest.main()
