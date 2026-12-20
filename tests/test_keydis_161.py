# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""keydis-161 (player report, 14 Dec 2026): sending back failed with garlic_key_disabled, "GarlicSaves turned the request
down for this worker key (HTTP 403)", at the encrypting stage, and signing in again didn't help. GarlicSaves was refusing
the account's key, and FailoverGarlic never handed a 401/403 to the backup service, which doesn't use that key.

  * a KeyDisabled from GarlicSaves (decrypt, encrypt, resign) goes to the backup when it is allowed, like other failures;
  * a busy backup is waited for as after GarlicSaves' worker failed a job (1.60.0): the backup at its rhythm, GarlicSaves
    not asked again, and once the queue-wait setting is used up GarlicSaves' KeyDisabled ends it (garlic_key_disabled);
  * the backup off, or failing too: garlic_key_disabled, as before; a 400 still never goes to the backup;
  * the page's garlic_key_disabled words say to keep the backup service on when signing in again doesn't help.

GarlicSaves is faked in Garlic._curl's place, the backup service by a stand-in; every wait is scaled down."""
import json
import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_garlicdone_1591 as gd  # noqa: E402  (imports app with the test data folder)
import test_freewait_1594 as fw  # noqa: E402
import app  # noqa: E402
import garlic  # noqa: E402

H = {'content-type': 'application/json'}


class RefusingGarlicSaves:
    """GarlicSaves with its workers up and its free queue open that turns every job request down for the key (HTTP 403
    from its API, in JSON; `answer` 400 for an invalid request). Records every job request."""

    def __init__(self, answer=403):
        self.answer, self.t0, self.posts = answer, time.monotonic(), []
        self.lock = threading.Lock()

    def stats(self):
        return {'ok': True, 'closed': False, 'cooldown': False, 'reopenIn': None, 'freeQueued': 0, 'workers': 27, 'age': 0}

    def __call__(self, args, timeout=320, key=True, data=None, stall=None, cwd=None):
        with self.lock:
            self.posts.append(time.monotonic() - self.t0)
        return self.answer, H, json.dumps({'error': 'Forbidden'}).encode()


class KeyRefusedWait(gd.Folder):
    garlic, router, run_encrypt, phases = (fw.FreeWaitRace.garlic, fw.FreeWaitRace.router, fw.FreeWaitRace.run_encrypt,
                                           fw.FreeWaitRace.phases)

    def setUp(self):
        super().setUp()
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)
        p.start()
        self.addCleanup(p.stop)

    def setup_race(self, backup, wait=5.0, answer=403):
        gs = RefusingGarlicSaves(answer)
        return gs, self.router(self.garlic(gs, wait=wait), backup, gs.stats)

    def test_the_backup_does_the_job_when_garlicsaves_refuses_the_key(self):
        backup = fw.BusyBackup(frees=0)
        gs, r = self.setup_race(backup)
        self.assertEqual(self.run_encrypt(r), gd.B_IMAGE)
        self.assertEqual(len(backup.calls), 1)
        self.assertEqual(r.failovers['encrypt'], 1)
        start = [e for p, e in self.events if p == 'start']
        self.assertIsInstance(start[0], garlic.KeyDisabled)
        self.assertIn('done', self.phases())

    def test_a_busy_backup_is_waited_for_and_garlicsaves_is_not_asked_again(self):
        backup = fw.BusyBackup(frees=0.6)
        gs, r = self.setup_race(backup)
        self.assertEqual(self.run_encrypt(r), gd.B_IMAGE)
        self.assertGreaterEqual(len(backup.calls), 3)
        self.assertEqual(backup.most, 1)
        posts = len(gs.posts)
        self.assertLessEqual(posts, 2)                  # the one job request (an upload init and its job at most)
        self.assertIn('wait', self.phases())
        self.assertNotIn('again', self.phases())
        self.assertNotIn('back', self.phases())
        wait = next(str(e) for p, e in self.events if p == 'wait')
        self.assertIn('GarlicSaves turned down the sign-in for this encrypt (HTTP 403)', wait)
        self.assertIn("Save Garage's backup service is busy", wait)

    def test_garlicsaves_refusal_ends_it_once_the_queue_wait_setting_is_used_up(self):
        backup = fw.BusyBackup()
        gs, r = self.setup_race(backup, wait=1.0)
        t0 = time.monotonic()
        with self.assertRaises(garlic.KeyDisabled) as got:
            self.run_encrypt(r)
        self.assertGreaterEqual(time.monotonic() - t0, 0.95)
        self.assertLess(time.monotonic() - t0, 3.0)
        self.assertEqual(app.GARLIC_REFUSED[got.exception.reason], 'garlic_key_disabled')
        self.assertEqual(self.phases().count('waitover'), 1)

    def test_queue_wait_off_and_a_busy_backup_ends_with_key_disabled_at_once(self):
        backup = fw.BusyBackup()
        gs, r = self.setup_race(backup, wait=0)
        t0 = time.monotonic()
        with self.assertRaises(garlic.KeyDisabled):
            self.run_encrypt(r)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertEqual(len(backup.calls), 1)

    def test_backup_off_ends_with_key_disabled_and_sends_nothing(self):
        backup = fw.BusyBackup(frees=0)
        gs, r = self.setup_race(backup)
        r.allowed = lambda: False
        with self.assertRaises(garlic.KeyDisabled):
            self.run_encrypt(r)
        self.assertEqual(backup.calls, [])
        self.assertEqual(self.events, [])

    def test_a_bad_request_still_never_goes_to_the_backup(self):
        backup = fw.BusyBackup(frees=0)
        gs, r = self.setup_race(backup, answer=400)
        with self.assertRaises(garlic.GarlicError) as got:
            self.run_encrypt(r)
        self.assertNotIsInstance(got.exception, garlic.KeyDisabled)
        self.assertEqual(backup.calls, [])

    def test_the_job_log_names_the_refusal(self):
        self.assertIn('turned the request down for this sign-in (HTTP 403)', app.garlic_why(garlic.KeyDisabled(403)))


class Page(unittest.TestCase):
    STEP = ('If signing in again doesn’t help, keep Save Garage’s backup service on (Sign in step, Advanced options) and '
            'try again. GarlicSaves may be refusing your account right now.')

    def test_the_words_in_14_languages(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        m = re.search(r"garlic_key_disabled: '([^']*)'", js)
        self.assertTrue(m.group(1).endswith(self.STEP))
        self.assertIn("'Try once more.', '%s'" % self.STEP, js)       # the key_disabled card's steps
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for p in langs:
            d = json.loads(p.read_text('utf-8'))
            for k in (m.group(1), self.STEP):
                with self.subTest(lang=p.stem, key=k[:30]):
                    self.assertTrue(d.get(k))
                    self.assertIn('GarlicSaves', d[k])
                    self.assertIn('Save Garage', d[k])
                    self.assertNotIn(chr(0x2014), d[k])
                    self.assertNotIn(chr(0x2013), d[k])


if __name__ == '__main__':
    unittest.main()
