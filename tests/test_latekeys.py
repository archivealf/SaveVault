"""latekeys: a send-back whose transfer keys came after the PS5's ~30 s (KEY_WAIT) is marked keyBusy like one whose
keys never came, so when the PS5 stops before any file the Send back step says the keys were late. Before, a late
answer ("Key service: answered in 120.4 s") didn't mark the job, and the player was told the PS5 refused the save
because a GTA VI save was still on it, and to delete a save that wasn't there."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


class Marks(unittest.TestCase):
    def busy_after(self, msg, kind='upload'):
        with mock.patch.dict(app.JOB, {'kind': kind, 'status': 'running', 'keyBusy': False}), \
                mock.patch.object(app, 'log', lambda *a, **k: None):
            app.key_line(msg)
            return app.JOB['keyBusy']

    def test_a_late_answer_marks_the_send(self):
        self.assertTrue(self.busy_after('Key service: answered in %.1f s (1 request)' % (app.KEY_WAIT + 90.4)))

    def test_an_answer_in_time_does_not(self):
        self.assertFalse(self.busy_after('Key service: answered in 3.2 s (1 request)'))
        self.assertFalse(self.busy_after('Key service: answered in %d s (1 request)' % app.KEY_WAIT))

    def test_no_answer_still_marks_it(self):
        self.assertTrue(self.busy_after('Key service: no worker free after 30 s (2 requests queued)'))

    def test_only_a_send_back(self):
        self.assertFalse(self.busy_after('Key service: answered in 120.4 s (1 request)', kind='download'))


class Card(unittest.TestCase):
    def test_the_refusal_carries_it(self):
        self.assertIn('return {hint: job.hint, keysLate: !!job.keyBusy};', JS)

    def test_the_card_says_the_keys_were_late_and_nothing_to_delete(self):
        fn = JS[JS.index('function uploadNoFilesHelp(hint, seen) {'):]
        fn = fn[:fn.index('const lead = ')]
        self.assertIn("hint === 'upload_no_files_yet' && seen?.keysLate", fn)
        self.assertIn('The PS5 gave up waiting for its transfer keys', fn)
        self.assertIn('there is nothing to delete', fn)


if __name__ == '__main__':
    unittest.main()
