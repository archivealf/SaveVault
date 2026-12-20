# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.63.0 (priobackup-162): an account with GarlicSaves Priority keeps to GarlicSaves and never takes a place on Save
Garage's one thin backup service, so that free pool is reserved for players without Priority.

A paying report: a Priority account got garlic_unavailable because GarlicSaves gave no answer on the job AND Save Garage's
backup service was busy, so the Priority user was competing with free users for the free pool. prioroute-160 already
makes a Priority account skip GarlicSaves' free queue line; this makes FailoverGarlic keep such an account on GarlicSaves
for the decrypt/encrypt/resign race too, instead of hedging or falling over to the backup when GarlicSaves is merely
busy, slow, rate-limited or not answering. GarlicSaves waits out a busy queue within the wait the player allows (its
queue wait, holds()). If GarlicSaves can't do it in that wait, GarlicSaves' own error ends the job (the page says
GarlicSaves is unavailable), never the free pool: the backup is NOT a last resort for Priority (the absolute choice, so
a misread "down vs busy" can never leak a Priority account onto the pool, and the thin one-console backup is never swamped
by paying users during a GarlicSaves outage). A free account's path is unchanged: the race with its hedge, fallback and
free wait.

Builds on test_freewait_1594's harness: GarlicSaves faked in Garlic._curl's place, the backup a stand-in, waits scaled."""
import math
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_freewait_1594 as fw  # noqa: E402  (imports app with the test data folder)
import garlic  # noqa: E402


class Priobackup(fw.gd.Folder):
    garlic = fw.FreeWaitRace.garlic
    router = fw.FreeWaitRace.router
    run_encrypt = fw.FreeWaitRace.run_encrypt
    phases = fw.FreeWaitRace.phases

    def setUp(self):
        fw.gd.Folder.setUp(self)
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)        # a 429 without Retry-After: 0.3 s here (60 s in the app)
        p.start()
        self.addCleanup(p.stop)

    # ---- a Priority account keeps to GarlicSaves and never touches the backup pool
    def test_priority_waits_out_a_busy_garlicsaves_and_never_uses_the_backup(self):
        # GarlicSaves rate-limits (free queue closed) until 0.6 s, then takes the job; the backup would be busy if asked.
        gs = fw.FreeQueue(opens=0.6, answer=429)
        backup = fw.BusyBackup(frees=math.inf)
        r = self.router(self.garlic(gs, wait=5.0), backup, gs.stats, priority=lambda: True)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)         # done through GarlicSaves
        self.assertEqual(backup.calls, [])                      # the free pool was never touched
        self.assertEqual(self.events, [])                       # no hedge, no fallback, no free wait: no backup notify
        self.assertTrue(any('GarlicSaves Priority' in n and 'does not use' in n for n in self.notes), self.notes)

    def test_priority_fails_on_garlicsaves_own_error_not_on_the_free_pool(self):
        # GarlicSaves never opens for this free-queue-closed account: a Priority account waits within its queue wait and
        # ends with GarlicSaves' own rate-limit error, never a busy-backup garlic_unavailable from the shared pool.
        gs = fw.FreeQueue(opens=math.inf, answer=429)
        backup = fw.BusyBackup(frees=math.inf)
        r = self.router(self.garlic(gs, wait=1.5), backup, gs.stats, priority=lambda: True)
        t0 = time.monotonic()
        with self.assertRaises(garlic.GarlicError) as got:
            self.run_encrypt(r)
        self.assertGreaterEqual(time.monotonic() - t0, 0.9)     # it waited out a limit window within the queue wait
        self.assertIsInstance(got.exception, garlic.RateLimited)
        self.assertEqual(backup.calls, [])                      # never the free pool, even as a last resort
        self.assertEqual(self.events, [])

    # ---- the same setup on a free account still uses the backup, exactly as before
    def test_a_free_account_still_hedges_and_falls_to_the_backup(self):
        gs = fw.FreeQueue(opens=0.6, answer=429)
        backup = fw.BusyBackup(frees=math.inf)
        r = self.router(self.garlic(gs, wait=5.0), backup, gs.stats, priority=lambda: False)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)         # GarlicSaves still wins here (backup stays busy)
        self.assertGreater(len(backup.calls), 0)                # but the backup WAS tried: the free path is unchanged
        self.assertIn('wait', self.phases())
        self.assertFalse(any('GarlicSaves Priority' in n for n in self.notes), self.notes)

    def test_a_free_account_backup_can_win(self):
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        backup = fw.BusyBackup(frees=0.4)
        r = self.router(self.garlic(gs, wait=5.0), backup, gs.stats, priority=lambda: False)
        self.assertEqual(self.run_encrypt(r), fw.gd.B_IMAGE)    # the backup freed first and did the job
        self.assertGreater(len(backup.calls), 0)


if __name__ == '__main__':
    unittest.main()
