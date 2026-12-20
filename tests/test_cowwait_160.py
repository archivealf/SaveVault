# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (enc_cow_failed, 27 times on 1.59.3 to 1.59.5 for one Priority account): GarlicSaves' encrypt worker failed its
last step ("Cannot finalize the populated CoW image"), the job went to Save Garage's backup service, which said busy
four times, and the job failed there and then. A busy backup elsewhere keeps the job waiting (the free wait, 1.59.4;
backupcut-160), so now this one does too:

  * GarlicSaves' worker failed the CoW step and the backup service is busy: the job keeps waiting for the backup service,
    trying it every BACKUP_EVERY seconds, one request at a time, and its first good result is used;
  * GarlicSaves isn't asked again meanwhile (its worker failed the job, not its queue);
  * once the queue-wait setting is used up, GarlicSaves' own error ends the job (enc_cow_failed), as before;
  * with the queue-wait setting off, it fails at once, as before; a backup that fails the job itself isn't waited for.

GarlicSaves is faked in Garlic._curl's place, the backup service by a stand-in; every wait is scaled down."""
import json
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
import relayworker  # noqa: E402

COW = 'Cannot finalize the populated CoW image'
H = {'content-type': 'application/json'}


class CowGarlicSaves:
    """GarlicSaves with its workers up and its free queue open: every encrypt job is taken and then fails on its worker
    with the CoW error. Records every job request."""

    def __init__(self):
        self.t0, self.posts = time.monotonic(), []
        self.lock = threading.Lock()

    def stats(self):
        return {'ok': True, 'closed': False, 'cooldown': False, 'reopenIn': None, 'freeQueued': 0, 'workers': 27, 'age': 0}

    def __call__(self, args, timeout=320, key=True, data=None, stall=None, cwd=None):
        if args[:2] == ['-X', 'POST']:
            with self.lock:
                self.posts.append(time.monotonic() - self.t0)
            return 201, H, json.dumps({'job_id': 'job%d' % len(self.posts), 'status': 'queued'}).encode()
        return 200, H, json.dumps({'status': 'failed', 'error': COW}).encode()


class FailingBackup(fw.BusyBackup):
    """The backup service failing the job itself (its worker's CoW step too), never busy."""

    def status(self):
        return 'idle'

    def encrypt(self, ws, account, out, on_status=None, *, busy_tries=None, stop=None):
        with self.lock:
            self.calls.append(time.monotonic() - self.t0)
        raise relayworker.BackupJobFailed(COW)


class CowWait(gd.Folder):
    garlic, router, run_encrypt, phases = (fw.FreeWaitRace.garlic, fw.FreeWaitRace.router, fw.FreeWaitRace.run_encrypt,
                                           fw.FreeWaitRace.phases)

    def setUp(self):
        super().setUp()
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)
        p.start()
        self.addCleanup(p.stop)

    def setup_race(self, backup, wait=5.0):
        gs = CowGarlicSaves()
        r = self.router(self.garlic(gs, wait=wait), backup, gs.stats, priority=lambda: True)
        return gs, r

    def test_a_busy_backup_after_enc_cow_failed_is_waited_for(self):
        backup = fw.BusyBackup(frees=0.6)
        gs, r = self.setup_race(backup)
        self.assertEqual(self.run_encrypt(r), gd.B_IMAGE)
        self.assertGreaterEqual(len(backup.calls), 3)                       # asked again at its rhythm
        self.assertEqual(backup.most, 1)
        gaps = [b - a for a, b in zip(backup.calls, backup.calls[1:])]
        self.assertTrue(all(x >= garlic.FailoverGarlic.BACKUP_EVERY / fw.K * 0.9 for x in gaps), backup.calls)
        self.assertEqual(len(gs.posts), 1)                                  # GarlicSaves isn't asked again
        self.assertIn('wait', self.phases())
        self.assertNotIn('again', self.phases())
        wait = next(str(e) for p, e in self.events if p == 'wait')
        self.assertIn("GarlicSaves' worker couldn't finish this encrypt", wait)
        self.assertIn("Save Garage's backup service is busy", wait)
        self.assertNotIn('free queue', wait)
        again = [str(e) for p, e in self.events if p == 'start' and isinstance(e, garlic.FreeWait)]
        self.assertTrue(again)
        self.assertIn("still waiting for the backup service to be free, as GarlicSaves' worker couldn't finish this encrypt",
                      again[0])
        # the page hears the backup service has it, never a free-queue wait
        self.assertFalse(any(isinstance(x.get('wait'), dict) and x['wait'].get('why') in ('closed', 'limited')
                             for x in self.seen))

    def test_garlicsaves_own_error_ends_it_once_the_queue_wait_setting_is_used_up(self):
        backup = fw.BusyBackup()
        gs, r = self.setup_race(backup, wait=1.0)
        t0 = time.monotonic()
        with self.assertRaises(garlic.JobFailed) as got:
            self.run_encrypt(r)
        took = time.monotonic() - t0
        self.assertGreaterEqual(took, 0.95)
        self.assertLess(took, 3.0)
        self.assertIn(COW, str(got.exception))
        self.assertEqual(app.job_failed_code(got.exception), 'enc_cow_failed')
        self.assertEqual(self.phases().count('waitover'), 1)
        self.assertLessEqual(len(backup.calls), 1.0 / (garlic.FailoverGarlic.BACKUP_EVERY / fw.K) + 2)
        self.assertEqual(len(gs.posts), 1)

    def test_queue_wait_off_fails_at_once_as_before(self):
        backup = fw.BusyBackup()
        gs, r = self.setup_race(backup, wait=0)
        t0 = time.monotonic()
        with self.assertRaises(garlic.JobFailed) as got:
            self.run_encrypt(r)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertIn(COW, str(got.exception))
        self.assertEqual(len(backup.calls), 1)
        self.assertNotIn('wait', self.phases())

    def test_a_backup_that_fails_the_job_itself_is_not_waited_for(self):
        backup = FailingBackup()
        gs, r = self.setup_race(backup)
        t0 = time.monotonic()
        with self.assertRaises(garlic.JobFailed) as got:
            self.run_encrypt(r)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertIn(COW, str(got.exception))
        self.assertEqual(len(backup.calls), 1)
        self.assertNotIn('wait', self.phases())

    def test_backup_switched_off_during_the_job_ends_it_with_garlicsaves_error(self):
        # review-160: the backup allowed when the job starts, switched off before GarlicSaves' worker fails it: the race
        # read the backup's outcome with no backup try and threw UnboundLocalError (save_unexpected on the page)
        backup = fw.BusyBackup()
        gs, r = self.setup_race(backup)
        asked = []

        def allowed():
            asked.append(1)
            return len(asked) == 1
        r.allowed = allowed
        with self.assertRaises(garlic.JobFailed) as got:
            self.run_encrypt(r)
        self.assertIn(COW, str(got.exception))
        self.assertEqual(app.job_failed_code(got.exception), 'enc_cow_failed')
        self.assertEqual(backup.calls, [])
        self.assertEqual(len(gs.posts), 1)


if __name__ == '__main__':
    unittest.main()
