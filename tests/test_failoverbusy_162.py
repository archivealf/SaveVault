# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.63.0 (failoverbusy-162; GitHub #463): the backup-first race could strand a save on GarlicSaves alone.

When Save Garage sends a job to the backup first (right after it did one for a backed-up GarlicSaves queue), the backup
starts as an early hedge before GarlicSaves' own try. If that hedge comes back busy before GarlicSaves' try has started,
the finished hedge is left in the race. GarlicSaves then starts, is rate-limited on a free account with the free queue
closed, and waits out its limit without ending. Before this fix the free-wait rescue and the re-hedge were both gated on
"no backup yet", so with the finished-busy hedge sitting there neither fired, and GarlicSaves was never joined by the
backup again. With the queue-wait setting at "no limit" (the deadline is only enforced once a free wait has started), the
job stalled forever on GarlicSaves alone.

Now a hedge that finished busy lets the free wait start all the same, so the backup re-enters at its own rhythm and the
first good result wins (or the job ends cleanly once the queue-wait setting is used up).

Builds on test_freewait_1594's harness: GarlicSaves faked in Garlic._curl's place, the backup a stand-in, waits scaled."""
import math
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_freewait_1594 as fw  # noqa: E402  (imports app with the test data folder)
import garlic  # noqa: E402
import relayworker  # noqa: E402


class IdleThenBusy:
    """The backup service as FailoverGarlic sees it in the backup-first case: its status reads idle, so an early hedge
    starts before GarlicSaves' own try, but every encrypt is busy (HTTP 503) until `frees` seconds from the start, then
    it does the job. Records each try's time and the busy_tries it was asked with (1 for a hedge or a free-wait try)."""
    BUSY_TRIES = 4
    STOPPABLE = True
    SERVICE = "Save Garage's backup service"

    def __init__(self, frees=math.inf, delay=0.02):
        self.frees, self.delay, self.t0 = frees, delay, time.monotonic()
        self.calls, self.tries, self.active, self.most = [], [], 0, 0
        self.lock = threading.Lock()

    def status(self):
        return 'idle'

    def encrypt(self, ws, account, out, on_status=None, *, busy_tries=None, stop=None):
        with self.lock:
            self.calls.append(time.monotonic() - self.t0)
            self.tries.append(busy_tries)
            self.active += 1
            self.most = max(self.most, self.active)
        try:
            if on_status:
                on_status("Save Garage's backup service is busy, trying again in 30 s")
            if stop is not None and stop.wait(self.delay):
                raise garlic.Cancelled()
            if time.monotonic() - self.t0 >= self.frees:
                Path(out).write_bytes(fw.gd.B_IMAGE)
                return out
            raise relayworker.BackupUnavailable(503, 'busy')
        finally:
            with self.lock:
                self.active -= 1


class EarlyBusyHedge(fw.gd.Folder):
    """A backup-first race whose early hedge comes back busy before GarlicSaves' try starts."""

    garlic = fw.FreeWaitRace.garlic
    router = fw.FreeWaitRace.router
    run_encrypt = fw.FreeWaitRace.run_encrypt
    phases = fw.FreeWaitRace.phases

    def setUp(self):
        super().setUp()
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)    # a 429 without Retry-After: 0.3 s here (60 s in the app)
        p.start()
        self.addCleanup(p.stop)

    def backup_first(self, gs, backup, wait):
        g = self.garlic(gs, wait=wait)
        g.set_queue_busy(True)          # the next job goes to the backup first: it hedges before GarlicSaves' own try
        return self.router(g, backup, gs.stats)

    def test_the_early_hedge_fires_before_garlicsaves(self):
        # the reason the stall is reachable at all: the backup goes first (an early hedge) and GarlicSaves' try has not
        # started yet when it comes back busy
        gs = fw.FreeQueue(opens=0.3, answer=429)        # opens soon: GarlicSaves finishes the job once its queue opens
        backup = IdleThenBusy(frees=math.inf)
        r = self.backup_first(gs, backup, wait=3.0)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)
        self.assertGreaterEqual(len(backup.calls), 1)
        self.assertEqual(backup.tries[0], 1)            # the first try was an early hedge (one look only)
        self.assertLess(backup.calls[0], 0.3)           # it ran before GarlicSaves had opened its queue

    def test_no_limit_wait_does_not_strand_on_garlicsaves_and_the_backup_wins(self):
        # the exact #463 case: GarlicSaves always 429s a free account (free queue closed), queue-wait set to "no limit".
        # Before the fix the finished-busy hedge blocked the free wait, so GarlicSaves was waited on alone forever. Now
        # the free wait starts, the backup re-enters at its rhythm, and once it frees it wins.
        gs = fw.FreeQueue(opens=math.inf, answer=429)
        backup = IdleThenBusy(frees=0.6)
        r = self.backup_first(gs, backup, wait=math.inf)
        t0 = time.monotonic()
        self.assertEqual(self.run_encrypt(r), fw.gd.B_IMAGE)
        self.assertLess(time.monotonic() - t0, 5.0)             # it completes, it does not hang
        self.assertIn('wait', self.phases())                    # a free wait did start
        self.assertGreaterEqual(len(backup.calls), 2)           # the hedge, then re-entered in the free wait
        self.assertTrue(all(t == 1 for t in backup.tries), backup.tries)
        self.assertEqual(backup.most, 1)                        # never two backup requests at once

    def test_a_limit_wait_in_the_backup_first_case_ends_cleanly_with_freewaitover(self):
        # the backup stays busy for good and the queue-wait setting is finite: the backup-first early-busy path still
        # re-enters the backup within a free wait and ends cleanly with FreeWaitOver once the setting is used up (a
        # finite setting self-heals even on the old code when GarlicSaves' own try ends; the no-limit case above is the
        # one that stalled forever). A regression guard that this path keeps the free wait's behaviour.
        gs = fw.FreeQueue(opens=math.inf, answer=429)
        backup = IdleThenBusy(frees=math.inf)
        r = self.backup_first(gs, backup, wait=1.0)
        t0 = time.monotonic()
        with self.assertRaises(garlic.FreeWaitOver):
            self.run_encrypt(r)
        took = time.monotonic() - t0
        self.assertGreaterEqual(took, 0.95)                     # it waited the queue-wait setting out, did not fail early
        self.assertLess(took, 3.0)                              # and it did not stall past it
        self.assertIn('wait', self.phases())
        self.assertGreaterEqual(len(backup.calls), 2)           # re-entered: the hedge, then at least one wait try
        self.assertTrue(issubclass(garlic.FreeWaitOver, garlic.QueueWaitOver))


if __name__ == '__main__':
    unittest.main()
