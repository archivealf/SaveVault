# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.4, the free wait (a live test of 1.59.3 on 12 Dec 2026 with a free GarlicSaves account: GarlicSaves up with 27
workers, its free queue closed with 308 waiting). GarlicSaves answered the decrypt with 429, the job log said "no answer
from it", the backup service was busy four times in a row and the job failed after about 4 minutes.

  * the job log names a 429 as GarlicSaves limiting requests (also a request cut short after a 429 came, and one with
    no answer while its limit is on), and the closed free queue when the stats say so;
  * GarlicSaves limiting requests or its free queue closed, with the backup service busy too: the job keeps waiting,
    trying both (the backup at its 30 s rhythm, GarlicSaves once its limit is over and its free queue is open), and the
    first good result wins; it fails (QueueWaitOver, garlic_queue_cap) only once the queue-wait setting is used up;
  * no request storm: one GarlicSaves request per limit window, one backup request at a time at its rhythm;
  * the decrypting panel and the send-back step say what is waited for, in 14 languages, never naming Priority;
  * a Priority account still goes straight to GarlicSaves.

GarlicSaves is faked in Garlic._curl's place, its stats and the backup service by stand-ins; every wait is scaled down."""
import json
import math
import re
import subprocess
import sys
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_garlicdone_1591 as gd  # noqa: E402  (imports app with the test data folder)
import app  # noqa: E402
import garlic  # noqa: E402
import garlicstats  # noqa: E402
import relayworker  # noqa: E402

IMAGE = gd.IMAGE
H = {'content-type': 'application/json'}
K = 100.0           # FailoverGarlic's waits scaled down: one second of the real race is 10 ms here
SCALED = ('EARLY_HOLD', 'HEDGE_AFTER', 'SEND_HEDGE', 'EARLY_AFTER', 'RUN_HEDGE', 'PRIMARY_DELAY', 'STATUS_EVERY',
          'SWITCH_AFTER', 'SWITCH_UNKNOWN', 'MIN_SIDE', 'UP_EVERY', 'BACKUP_EVERY', 'LIMIT_GAP', 'CLOSED_EVERY',
          'UNKNOWN_EVERY')


class FreeQueue:
    """GarlicSaves with its free queue closed until `opens` seconds from now: a job request then gets `answer` (429, with
    Retry-After `retry` when given, or 503), after it the job is taken and done at once. Its public stats say the same
    (closed, 308 waiting, 27 workers). Every job request's time is recorded."""

    def __init__(self, opens, answer=429, retry=None, reopen_in=False, lag=0.0):
        self.t0 = time.monotonic()
        self.opens, self.answer, self.retry, self.reopen_in, self.lag = opens, answer, retry, reopen_in, lag
        self.posts, self.stats_asked = [], 0
        self.lock = threading.Lock()

    def closed(self):
        return time.monotonic() - self.t0 < self.opens

    def stats(self):
        """Its public stats; lag: they still read closed that long after it opened. reopen_in: they say when it reopens
        (free_queue_reopen_in, counting down)."""
        self.stats_asked += 1
        t = time.monotonic() - self.t0
        closed = t < self.opens + self.lag
        return {'ok': True, 'closed': closed, 'cooldown': False,
                'reopenIn': max(0, int(math.ceil(self.opens - t))) if self.reopen_in and closed else None,
                'freeQueued': 308 if closed else 0, 'workers': 27, 'age': 0}

    def __call__(self, args, timeout=320, key=True, data=None, stall=None, cwd=None, floor=1, stop=None):
        url = next(a for a in reversed(args) if str(a).startswith('http'))
        if args[:2] == ['-X', 'POST']:
            with self.lock:
                self.posts.append(time.monotonic() - self.t0)
            if self.closed():
                h = dict(H, **({'retry-after': str(self.retry)} if self.retry is not None else {}))
                return self.answer, h, b'{"error": "free queue closed"}'
            return 201, H, json.dumps({'job_id': 'job1', 'status': 'queued'}).encode()
        if url.endswith('/result'):
            with zipfile.ZipFile(args[args.index('-o') + 1], 'w') as z:
                z.writestr('image', IMAGE)
            return 200, {}, b''
        return 200, H, json.dumps({'status': 'done'}).encode()


class BusyBackup:
    """Save Garage's backup service, one console, busy: each try says "busy, trying again in 30 s" and ends busy (HTTP
    503) after `delay` seconds, or does the job once `frees` seconds have gone. Counts its tries and how many at once."""
    BUSY_TRIES = 4
    STOPPABLE = True
    SERVICE = "Save Garage's backup service"

    def __init__(self, delay=0.05, frees=math.inf):
        self.delay, self.frees, self.t0 = delay, frees, time.monotonic()
        self.calls, self.active, self.most = [], 0, 0
        self.lock = threading.Lock()

    def status(self):
        return 'busy'

    def encrypt(self, ws, account, out, on_status=None, *, busy_tries=None, stop=None):
        with self.lock:
            self.calls.append(time.monotonic() - self.t0)
            self.active += 1
            self.most = max(self.most, self.active)
        try:
            if on_status:
                on_status("Save Garage's backup service is busy, trying again in 30 s")
            if stop.wait(self.delay):
                raise garlic.Cancelled()
            if time.monotonic() - self.t0 >= self.frees:
                Path(out).write_bytes(gd.B_IMAGE)
                return out
            raise relayworker.BackupUnavailable(503, 'busy')
        finally:
            with self.lock:
                self.active -= 1


class FreeWaitRace(gd.Folder):
    def setUp(self):
        super().setUp()
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)    # a 429 without Retry-After: 0.3 s here (60 s in the app)
        p.start()
        self.addCleanup(p.stop)

    def garlic(self, gs, wait=5.0):
        g = gd.fast(gs)
        g.SAVE_JOB_TIMEOUT = 5
        g.queue_wait = wait                 # the queue-wait setting, in seconds (30 min in the app)
        return g

    def router(self, g, backup, stats, priority=lambda: False):
        r = garlic.FailoverGarlic(g, backup, notify=lambda op, phase, e: self.events.append((phase, e)),
                                  garlic_up=lambda: None, priority=priority, garlic_stats=stats)
        for name in SCALED:
            setattr(r, name, getattr(garlic.FailoverGarlic, name) / K)
        r.TICK = 0.002
        return r

    def run_encrypt(self, r):
        out = self.dir / 'out.img'
        return Path(r.encrypt(str(self.ws), 'aa' * 8, str(out), on_status=self.notes.append,
                              on_progress=self.seen.append)).read_bytes()

    def phases(self):
        return [p for p, e in self.events]

    def test_the_live_case_waits_and_then_succeeds_through_garlicsaves(self):
        # GarlicSaves answers 503 while its free queue is closed (its try ends), the backup is busy: before 1.59.4 the
        # job failed here; now it waits, trying both, and GarlicSaves takes it once its stats say the queue is open
        gs = FreeQueue(opens=1.2, answer=503)
        backup = BusyBackup()
        r = self.router(self.garlic(gs), backup, gs.stats)
        t0 = time.monotonic()
        self.assertEqual(self.run_encrypt(r), IMAGE)
        self.assertGreaterEqual(time.monotonic() - t0, 1.2)
        self.assertIn('wait', self.phases())
        self.assertIn('again', self.phases())
        self.assertNotIn('waitover', self.phases())
        self.assertGreaterEqual(len(backup.calls), 3)                       # the backup asked again at its rhythm
        self.assertEqual(backup.most, 1)
        wait = next(str(e) for p, e in self.events if p == 'wait')
        self.assertIn("GarlicSaves' free queue is closed (308 waiting) and Save Garage's backup service is busy too", wait)
        self.assertIn('the first good result is used', wait)
        self.assertTrue(any(isinstance(x.get('wait'), dict) and x['wait'] == {'why': 'closed', 'waiting': 308}
                            for x in self.seen))

    def test_a_429_while_holding_waits_out_its_limit_and_the_backup_is_tried_meanwhile(self):
        gs = FreeQueue(opens=1.5, answer=429, retry=1)
        backup = BusyBackup()
        g = self.garlic(gs)
        r = self.router(g, backup, gs.stats)
        self.assertEqual(self.run_encrypt(r), IMAGE)
        self.assertIn('wait', self.phases())
        self.assertGreaterEqual(len(backup.calls), 2)
        # its try waiting out the 429 was parked while the free queue read closed: GarlicSaves wasn't asked on each 429,
        # only again once its limit was over and its stats said the queue is open
        self.assertIn('park', self.phases())
        self.assertEqual(len(gs.posts), 2, gs.posts)
        self.assertGreaterEqual(gs.posts[1], 1.5)
        gaps = [b - a for a, b in zip(gs.posts, gs.posts[1:])]
        self.assertTrue(all(x >= 0.9 for x in gaps), gs.posts)             # never twice within a limit window

    def test_garlicsaves_is_asked_when_its_free_queue_is_due_to_reopen(self):
        gs = FreeQueue(opens=1.0, answer=503, reopen_in=True, lag=10)    # the stats lag: still "closed", reopening now
        r = self.router(self.garlic(gs), BusyBackup(), gs.stats)
        t0 = time.monotonic()
        self.assertEqual(self.run_encrypt(r), IMAGE)
        self.assertLess(time.monotonic() - t0, 2.5)                         # not the 3 s CLOSED_EVERY
        self.assertIn(('again', garlic.AGAIN_WHY['reopening']), [(p, str(e)) for p, e in self.events])

    def test_it_fails_only_once_the_queue_wait_setting_is_used_up(self):
        gs = FreeQueue(opens=math.inf, answer=503)
        backup = BusyBackup()
        r = self.router(self.garlic(gs, wait=1.5), backup, gs.stats)
        t0 = time.monotonic()
        with self.assertRaises(garlic.QueueWaitOver) as got:
            self.run_encrypt(r)
        took = time.monotonic() - t0
        self.assertGreaterEqual(took, 1.45)
        self.assertLess(took, 3.0)
        self.assertIsInstance(got.exception, garlic.FreeWaitOver)
        self.assertIn("for GarlicSaves' free queue to reopen and for Save Garage's backup service, which stayed busy",
                      str(got.exception))
        self.assertEqual(self.phases().count('waitover'), 1)
        # no storm: GarlicSaves' first try (its DOWN_TRIES), then none while its queue reads closed (CLOSED_EVERY 3 s
        # here); the backup once per BACKUP_EVERY at most
        self.assertLessEqual(len(gs.posts), garlic.DOWN_TRIES)
        self.assertLessEqual(len(backup.calls), 1.5 / (garlic.FailoverGarlic.BACKUP_EVERY / K) + 2)
        self.assertEqual(backup.most, 1)

    def test_the_backup_freeing_first_wins(self):
        gs = FreeQueue(opens=math.inf, answer=503)
        backup = BusyBackup(frees=0.5)
        r = self.router(self.garlic(gs), backup, gs.stats)
        self.assertEqual(self.run_encrypt(r), gd.B_IMAGE)
        self.assertIn('wait', self.phases())

    def test_queue_wait_off_fails_as_before(self):
        gs = FreeQueue(opens=math.inf, answer=503)
        r = self.router(self.garlic(gs, wait=0), BusyBackup(), gs.stats)
        t0 = time.monotonic()
        with self.assertRaises(garlic.Unavailable):
            self.run_encrypt(r)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertNotIn('wait', self.phases())

    def test_garlicsaves_is_asked_again_only_when_it_may_be(self):
        r = self.router(self.garlic(FreeQueue(opens=0)), BusyBackup(), None)
        r.LIMIT_GAP, r.CLOSED_EVERY, r.UNKNOWN_EVERY = 60, 300, 120
        now = time.monotonic()
        closed = {'closed': True, 'waiting': 308, 'reopen_at': None}
        self.assertIsNone(r._garlic_again(now, now - 30, {'closed': False}))                 # within one limit window
        self.assertEqual(r._garlic_again(now, now - 61, {'closed': False}), 'open')
        self.assertIsNone(r._garlic_again(now, now - 61, closed))                            # closed, no reopen time
        self.assertEqual(r._garlic_again(now, now - 301, closed), 'closed')                  # every 5 minutes
        self.assertEqual(r._garlic_again(now, now - 61, dict(closed, reopen_at=now - 1)), 'reopening')
        self.assertIsNone(r._garlic_again(now, now - 61, None))
        self.assertEqual(r._garlic_again(now, now - 121, None), 'unknown')
        r.primary.limited_until = now + 100                                                  # Retry-After / garlic-limits.json
        self.assertIsNone(r._garlic_again(now, now - 1000, {'closed': False}))
        r.primary.limited_until = 0.0
        r.priority = lambda: True
        self.assertEqual(r._garlic_again(now, now - 61, closed), 'priority')

    def test_a_priority_account_goes_straight_to_garlicsaves(self):
        gs = FreeQueue(opens=0)
        backup = BusyBackup()
        g = self.garlic(gs)
        g.set_queue_busy(True)                                              # the backup would go first for a free account
        r = self.router(g, backup, gs.stats, priority=lambda: True)
        self.assertEqual(self.run_encrypt(r), IMAGE)
        self.assertEqual(backup.calls, [])
        self.assertEqual(len(gs.posts), 1)
        self.assertNotIn('wait', self.phases())


class Wording(unittest.TestCase):
    def log_of(self, *calls, stats=None, limited=0.0):
        fake = type('B', (), {'SERVICE': "Save Garage's backup service"})()
        w = garlic.FailoverGarlic(app.G, fake)
        peek = stats or garlicstats.failed()
        with patch.object(app, 'W', w), patch.object(app, 'BACKUP', fake), \
                patch.object(app.GARLIC_STATS, 'peek', lambda: peek), patch.object(app, 'account_priority', lambda: False), \
                patch.object(app.G, 'limited_until', time.monotonic() + limited if limited else 0.0), \
                patch.dict(app.JOB, {'status': 'running', 'log': [], 'backup': [], 'accountSaid': True}):
            for c in calls:
                app.crypto_failover(*c)
            return '\n'.join(l['m'] for l in app.JOB['log'])

    CLOSED = {'ok': True, 'closed': True, 'cooldown': False, 'reopenIn': None, 'freeQueued': 308, 'workers': 27,
              'queued': 400, 'decryptRate': None, 'encryptRate': None, 'age': 3}

    def test_a_429_is_named_as_limiting_requests_with_the_closed_free_queue(self):
        text = self.log_of(('decrypt', 'start', garlic.RateLimited(429, 120)), stats=self.CLOSED, limited=120)
        self.assertIn("GarlicSaves couldn't decrypt this save (it is limiting requests, for about 120 s more; its free "
                      "queue is closed (308 waiting)), so Save Garage's backup service is doing it", text)
        self.assertNotIn('no answer from it', text)

    def test_no_answer_while_its_limit_is_on_is_the_limit(self):
        text = self.log_of(('decrypt', 'start', garlic.NetworkError('network: curl: (55) Failed sending data', 55)),
                           limited=90)
        self.assertIn("GarlicSaves couldn't decrypt this save (it is limiting requests, for about 90 s more)", text)
        self.assertIn('no answer from it', self.log_of(('decrypt', 'start', garlic.NetworkError('network: none'))))

    def test_the_free_wait_lines(self):
        text = self.log_of(
            ('decrypt', 'wait', garlic.FreeWait("GarlicSaves' free queue is closed (308 waiting) and Save Garage's backup "
                                                "service is busy too, so this decrypt keeps waiting")),
            ('decrypt', 'busy', relayworker.BackupUnavailable(503, 'busy')),
            ('decrypt', 'start', garlic.FreeWait("still waiting for GarlicSaves' free queue to reopen, 308 waiting in it")),
            ('decrypt', 'again', garlic.FreeWait(garlic.AGAIN_WHY['open'])),
            ('decrypt', 'held', garlic.RateLimited(429, 60)),
            ('decrypt', 'waitover', garlic.FreeWaitOver(1800)))
        self.assertIn("GarlicSaves' free queue is closed (308 waiting) and Save Garage's backup service is busy too", text)
        self.assertIn("Save Garage's backup service is busy too (Save Garage's backup service is busy (HTTP 503)), trying it "
                      "again in 30 s", text)
        self.assertIn("Trying Save Garage's backup service again for this decrypt (still waiting for GarlicSaves' free "
                      "queue to reopen, 308 waiting in it)", text)
        self.assertIn('Asking GarlicSaves again: its limit is over and its free queue is open (decrypt)', text)
        self.assertIn("GarlicSaves couldn't take this decrypt yet (it is limiting requests", text)
        self.assertIn("Stopped waiting: waited 30 min for GarlicSaves' free queue to reopen", text)
        self.assertNotRegex(text, r'(?i)priority|buy|upgrade')
        self.assertTrue(issubclass(garlic.FreeWaitOver, garlic.QueueWaitOver))     # garlic_queue_cap, as #253's wait

    def test_a_429_cut_short_by_curl_is_still_a_429(self):
        out = b'HTTP/2 429\r\nretry-after: 120\r\ncontent-type: application/json\r\n\r\n'
        self.assertEqual(garlic.cut_answer(55, out), 429)
        self.assertEqual(garlic.cut_answer(92, b'HTTP/2 503\r\n\r\n'), 503)
        self.assertIsNone(garlic.cut_answer(55, b'HTTP/2 200\r\n\r\n'))     # a 2xx is never taken from a cut request
        self.assertIsNone(garlic.cut_answer(28, out))                       # a timeout is no answer
        self.assertIsNone(garlic.cut_answer(55, b''))
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        done = subprocess.CompletedProcess([], 55, out, b'curl: (55) Failed sending data to the peer')
        with patch.object(garlic.subprocess, 'run', lambda *a, **k: done):
            with self.assertRaises(garlic.RateLimited) as got:
                g._json(['-X', 'POST', g.server + '/api/v1/jobs'])
        self.assertEqual(got.exception.retry_after, 120)
        self.assertTrue(g.limited())
        self.assertTrue(any('curl exit 55 after GarlicSaves answered HTTP 429' in n for n in garlic.http_notes()))


class Page(unittest.TestCase):
    NEW = ('Waiting for GarlicSaves’ free queue to reopen (closed now); Save Garage’s backup service is busy too, trying both',
           'Waiting for GarlicSaves’ free queue to reopen (closed now, {0} waiting); Save Garage’s backup service is busy too, trying both',
           'Waiting for GarlicSaves’ limit to pass; Save Garage’s backup service is busy too, trying both',
           'waiting for GarlicSaves’ free queue')

    def test_the_decrypting_panel_stage(self):
        info = {}
        app.decrypt_note(info, {'try': 1, 'tries': 3})
        app.decrypt_note(info, {'service': 'backup', 'status': None, 'wait': {'why': 'closed', 'waiting': 308}})
        self.assertEqual((info['stage'], info['waiting']), ('waitClosed', 308))
        slot = {'decrypt': 'running', 'decryptInfo': info, 'decryptAsked': 100.0}
        self.assertEqual(app.decrypt_info(slot, 400.0)['stage'], 'waitClosed')
        self.assertEqual(app.decrypt_info(slot, 400.0)['waiting'], 308)
        app.decrypt_note(info, {'service': 'garlic', 'status': 'limited', 'wait': {'why': 'limited', 'waiting': None}})
        self.assertEqual(info['stage'], 'waitLimited')
        app.decrypt_note(info, {'service': 'garlic', 'status': 'queued', 'position': 4})
        self.assertEqual((info['stage'], info['waiting']), ('queue', None))
        self.assertNotIn('waiting', app.decrypt_info(dict(slot, decryptInfo=info), 400.0))

    def test_the_send_back_step_hears_it(self):
        seen = []
        w = garlic.FailoverGarlic(app.G, BusyBackup())
        with patch.object(app, 'W', w), patch.dict(app.JOB, {'status': 'running', 'crypto': {}}):
            kw = app.crypto_kw('slot0', 'encrypt', report=seen.append, progress=False)
            kw['on_progress']({'service': 'backup', 'status': None, 'wait': {'why': 'closed', 'waiting': 308}})
            self.assertEqual(seen[-1]['wait'], {'why': 'closed', 'waiting': 308})
            kw = app.crypto_kw('slot0', 'encrypt')
            kw['on_progress']({'service': 'garlic', 'status': 'limited', 'wait': {'why': 'limited', 'waiting': None}})
            self.assertEqual(app.JOB['crypto']['slot0']['wait'], {'why': 'limited', 'waiting': None})
        src = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("c.wait && (c.wait.why === 'closed' || c.wait.why === 'limited')", src)
        self.assertIn('waitClosed:', src)
        self.assertIn("Waiting for GarlicSaves’ free queue to reopen (closed now, ${n} waiting); Save Garage’s backup "
                      "service is busy too, trying both", src)

    def test_every_new_text_in_14_languages_without_dashes_or_priority(self):
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for p in langs:
            d = json.loads(p.read_text('utf-8'))
            for k in self.NEW:
                self.assertIn(k, d, (p.name, k))
                v = d[k]
                self.assertNotIn('—', v)
                self.assertNotIn('–', v)
                self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', v), (p.name, k))
                self.assertNotRegex(v, r'(?i)priorit|buy|upgrade|https?:')
        for k in self.NEW:
            self.assertNotIn('—', k)
            self.assertNotRegex(k, r'(?i)priority')


if __name__ == '__main__':
    unittest.main()
