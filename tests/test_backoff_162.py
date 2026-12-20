# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.62.0 (backoff-162; savegarage.dev's analytics for 30 minutes on 14 Dec 2026: 97,064 POST /relay/crypt answered 503
"busy", carrying 51 GB of saves, and 44 jobs done). While GarlicSaves' free queue was closed and the backup service busy,
every waiting copy of 1.61.0 sent its whole save to the backup every 30 s (FailoverGarlic.BACKUP_EVERY, the 1.59.4 free
wait), only to be told busy: about 240 Mbit/s into the one home connection behind savegarage.dev. Now:

  * before each save it sends, RelayCrypto (and the pool's PoolCrypto) asks GET /relay/status, a few bytes; while it
    shows no free place (busy, queued behind a job, its worker down, or the status itself asking to slow down) nothing
    is sent, and the save goes as soon as a place is free;
  * while the backup stays busy the gap before the next look grows (30 s, 60 s, 120 s, up to 240 s), each gap stretched
    by a random 0 to 25 % of itself, never shorter than before; a Retry-After is waited out in full, also one over the
    old 60 s limit, without ending the job;
  * a status that can't be read sends the save as before, with the same growing gaps;
  * Cancel ends every wait at once; a waiting job never ends sooner than before; GarlicSaves' side is as it was;
  * the job card says "busy, checking again in N s", in 14 languages.

A fake relay on 127.0.0.1 answers /relay/status and /relay/crypt; GarlicSaves is faked in Garlic._curl's place
(test_freewait_1594); the race's waits are scaled down. Nothing goes to a network."""
import http.server
import json
import math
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
import test_backup_service as bs  # noqa: E402
import test_freewait_1594 as fw  # noqa: E402  (imports app with the test data folder)
import app  # noqa: E402
import garlic  # noqa: E402
import relayworker  # noqa: E402

ACCOUNT = bs.ACCOUNT
BUSY = {'crypt': 'busy', 'running': 1, 'waiting': 2, 'slots': 1, 'queue': 2}
QUEUED = {'crypt': 'queued', 'running': 1, 'waiting': 1, 'slots': 1, 'queue': 2}
IDLE = {'crypt': 'idle', 'running': 0, 'waiting': 0, 'slots': 1, 'queue': 2}


class Relay(bs.FakeCrypt):
    """bs.FakeCrypt (POST /relay/crypt, its script of answers first) with GET /relay/status: `status` is a function of
    the seconds since `t0` giving the JSON to answer (a dict), or (status, body, headers). Records every look and every
    save sent, with their times."""
    status = staticmethod(lambda t: IDLE)
    t0 = 0.0
    looks = []
    posts = []

    def do_GET(self):
        t = time.monotonic() - type(self).t0
        type(self).looks.append(t)
        if not self.path.split('?')[0].endswith('/relay/status'):
            return self.answer(404)
        got = type(self).status(t)
        if isinstance(got, tuple):
            return self.answer(*got)
        return self.answer(200, json.dumps(got).encode(), {'Content-Type': 'application/json'})

    def do_POST(self):
        type(self).posts.append(time.monotonic() - type(self).t0)
        return super().do_POST()


class Base(bs.Base):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Relay)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d/relay/crypt' % cls.srv.server_address[1]

    def setUp(self):
        super().setUp()
        Relay.script, Relay.seen, Relay.looks, Relay.posts = [], [], [], []
        Relay.t0 = time.monotonic()
        Relay.status = staticmethod(lambda t: IDLE)

    def crypto(self, token=bs.TOKEN, rand=0, cls=relayworker.RelayCrypto, **kw):
        c = cls(url=self.url, token=token, version='1.62.0', sleep=self.slept.append, **kw)
        c.rand = (lambda: rand) if rand is not None else None
        return c

    def resign(self, c, **kw):
        notes = []
        out = self.dir / 'res'
        c.resign(str(self.image), ACCOUNT, str(out), on_status=notes.append, **kw)
        return out.read_bytes(), notes


class CheckFirst(Base):
    def test_no_save_is_sent_while_the_status_says_busy(self):
        for state in (BUSY, QUEUED, {'crypt': 'down'}, {'crypt': 'busy'}):
            Relay.status = staticmethod(lambda t, s=state: s)
            Relay.seen, Relay.looks, self.slept[:] = [], [], []
            notes = []
            with self.assertRaises(relayworker.BackupBusy) as got:
                self.crypto().resign(str(self.image), ACCOUNT, str(self.dir / 'res'), on_status=notes.append)
            self.assertEqual(Relay.seen, [], state)                             # not one byte of the save
            self.assertEqual(len(Relay.looks), relayworker.RelayCrypto.BUSY_TRIES)
            self.assertEqual(self.slept, [30, 60, 120])                          # growing gaps between the looks
            self.assertIn("Save Garage's backup service is busy, checking again in 30 s", notes)
            self.assertNotIn("sent to Save Garage's backup service", notes)
            e = got.exception
            # read as the busy answer it stands for: tried again in a free wait, the page's backup_busy card
            self.assertIsInstance(e, relayworker.BackupUnavailable)
            self.assertIsInstance(e, garlic.Unavailable)
            self.assertEqual(e.status, 503)
            self.assertRegex(str(e), r'backup service is busy\b')
            self.assertEqual(app.decrypt_error(e)['code'], 'garlic_unavailable')

    def test_a_hedge_looks_once_and_sends_nothing(self):
        Relay.status = staticmethod(lambda t: BUSY)
        with self.assertRaises(relayworker.BackupBusy):
            self.resign(self.crypto(), busy_tries=1)
        self.assertEqual((len(Relay.looks), Relay.seen, self.slept), (1, [], []))

    def test_the_save_goes_as_soon_as_a_place_is_free(self):
        looks = iter([BUSY, QUEUED, IDLE])
        Relay.status = staticmethod(lambda t: next(looks))
        got, notes = self.resign(self.crypto())
        self.assertEqual(got, bs.RESULT_IMAGE)
        self.assertEqual(len(Relay.seen), 1)                                     # sent once, at the free place
        self.assertEqual(len(Relay.looks), 3)
        self.assertEqual(self.slept, [30, 60])
        self.assertEqual(notes[-2:], ["sent to Save Garage's backup service", "done by Save Garage's backup service"])

    def test_a_newer_relays_free_count_is_used(self):
        looks = iter([dict(BUSY, free=0), dict(QUEUED, free=1)])
        Relay.status = staticmethod(lambda t: next(looks))
        self.assertEqual(self.resign(self.crypto())[0], bs.RESULT_IMAGE)
        self.assertEqual((len(Relay.looks), len(Relay.seen), self.slept), (2, 1, [30]))

    def test_a_free_place_sends_at_once_with_no_wait(self):
        got, _notes = self.resign(self.crypto())
        self.assertEqual(got, bs.RESULT_IMAGE)
        self.assertEqual((len(Relay.looks), len(Relay.seen), self.slept), (1, 1, []))

    def test_beaten_to_the_free_place_the_gaps_start_again(self):
        # the status said idle, another copy of Save Garage was quicker: the busy answer is waited out (its Retry-After,
        # at least the shortest gap), and as the next look shows a free place again the gaps don't grow
        Relay.script = [(503, b'busy', {'Retry-After': '30'})] * 2
        got, _notes = self.resign(self.crypto())
        self.assertEqual(got, bs.RESULT_IMAGE)
        self.assertEqual(self.slept, [30, 30])
        self.assertEqual(len(Relay.seen), 3)

    def test_a_hedge_right_after_the_races_look_uses_that_look(self):
        c = self.crypto()
        self.assertEqual(c.status(), 'idle')                             # FailoverGarlic's look before a hedge
        Relay.status = staticmethod(lambda t: BUSY)
        self.assertEqual(self.resign(c, busy_tries=1)[0], bs.RESULT_IMAGE)
        self.assertEqual((len(Relay.looks), len(Relay.seen)), (1, 1))     # not asked twice within a second
        c._heard = (time.monotonic() - 2 * c.PLACE_FRESH, c._heard[1])   # an older look is asked again
        with self.assertRaises(relayworker.BackupBusy):
            self.resign(c, busy_tries=1)
        self.assertEqual((len(Relay.looks), len(Relay.seen)), (2, 1))

    def test_switched_off_by_its_status_ends_as_the_relays_off_did(self):
        Relay.status = staticmethod(lambda t: {'crypt': 'off'})
        with self.assertRaises(relayworker.BackupUnavailable) as got:
            self.resign(self.crypto())
        self.assertIn('switched off', str(got.exception))
        self.assertEqual((Relay.seen, self.slept), ([], []))

    def test_a_status_asking_to_slow_down_is_a_wait_of_at_least_its_retry_after(self):
        Relay.status = staticmethod(lambda t: (429, b'rate_limited', {'Retry-After': '45'}))
        with self.assertRaises(relayworker.BackupBusy) as got:
            self.resign(self.crypto())
        self.assertEqual(Relay.seen, [])
        self.assertEqual(self.slept, [45, 60, 120])
        self.assertEqual(got.exception.retry_after, 45)

    def test_what_the_status_says_of_a_place(self):
        f = relayworker.RelayCrypto.free_place
        self.assertEqual(f(None), 'unknown')
        self.assertEqual(f(dict(IDLE)), 'free')
        self.assertEqual(f(dict(BUSY)), 'wait')
        self.assertEqual(f(dict(QUEUED)), 'wait')                     # the next slot is the waiting request's
        self.assertEqual(f({'crypt': 'down'}), 'wait')
        self.assertEqual(f({'crypt': 'off'}), 'off')
        self.assertEqual(f({'crypt': 'unknown', 'limited': True}), 'wait')
        # a status without a state it knows: its counts
        self.assertEqual(f({'crypt': 'unknown', 'running': 0, 'waiting': 0, 'slots': 1}), 'free')
        self.assertEqual(f({'crypt': 'unknown', 'running': 1, 'waiting': 0, 'slots': 2}), 'free')
        self.assertEqual(f({'crypt': 'unknown', 'running': 1, 'waiting': 0, 'slots': 1}), 'wait')
        self.assertEqual(f({'crypt': 'unknown', 'running': 0, 'waiting': 1, 'slots': 1}), 'wait')
        self.assertEqual(f({'crypt': 'unknown', 'running': None, 'waiting': None, 'slots': None}), 'unknown')
        # a newer relay's "free" (job slots free now) decides when given, except for off and down
        self.assertEqual(f(dict(QUEUED, free=1)), 'free')
        self.assertEqual(f(dict(IDLE, free=0)), 'wait')
        self.assertEqual(f({'crypt': 'down', 'free': 1}), 'wait')
        self.assertEqual(f({'crypt': 'off', 'free': 1}), 'off')
        self.assertEqual(f(dict(BUSY, free=True)), 'wait')                # not a count: the state decides

    def test_the_status_is_read_with_its_counts(self):
        Relay.status = staticmethod(lambda t: dict(QUEUED))
        info = self.crypto().status_info()
        self.assertEqual(info, dict(QUEUED))
        self.assertEqual(self.crypto().status(), 'queued')
        Relay.status = staticmethod(lambda t: dict(IDLE, free=1))
        self.assertEqual(self.crypto().status_info(), dict(IDLE, free=1))
        Relay.status = staticmethod(lambda t: dict(IDLE, free='x'))
        self.assertEqual(self.crypto().status_info(), dict(IDLE))          # a field it can't read is left out
        Relay.status = staticmethod(lambda t: (429, b'rate_limited', {'Retry-After': '9'}))
        self.assertEqual(self.crypto().status_info(), {'crypt': 'unknown', 'limited': True, 'retry_after': 9})
        self.assertEqual(self.crypto().status(), 'unknown')          # as before: the hedge's look can't tell
        Relay.status = staticmethod(lambda t: (200, b'[1, 2]', {}))
        self.assertIsNone(self.crypto().status_info())

    def test_the_pool_follows_the_same_rule(self):
        Relay.status = staticmethod(lambda t: BUSY)
        pool = self.crypto(cls=relayworker.PoolCrypto)
        with self.assertRaises(relayworker.BackupBusy):
            self.resign(pool)
        self.assertEqual(Relay.seen, [])
        self.assertEqual(self.slept, [30, 60, 120])
        Relay.status = staticmethod(lambda t: IDLE)
        self.assertEqual(self.resign(pool)[0], bs.RESULT_IMAGE)


class RetryAfter(Base):
    def test_a_retry_after_over_60_s_is_waited_out_not_the_end(self):
        # before 1.62.0 a Retry-After over BUSY_WAIT (60 s) ended the try at once
        Relay.script = [(503, b'busy', {'Retry-After': '120'})]
        got, notes = self.resign(self.crypto())
        self.assertEqual(got, bs.RESULT_IMAGE)
        self.assertEqual(self.slept, [120])
        self.assertIn("Save Garage's backup service is busy, checking again in 120 s", notes)
        self.assertGreater(relayworker.RelayCrypto.BUSY_WAIT, 60)

    def test_one_longer_than_a_request_waits_is_handed_to_the_free_wait(self):
        Relay.script = [(429, b'rate_limited', {'Retry-After': '900'})]
        with self.assertRaises(relayworker.BackupUnavailable) as got:
            self.resign(self.crypto())
        self.assertEqual(got.exception.retry_after, 900)                 # the free wait waits it out (FreeWait below)
        self.assertTrue(got.exception.after_free)
        self.assertEqual(self.slept, [])


class StatusUnread(Base):
    def test_no_status_sends_the_save_as_before_with_growing_gaps(self):
        for status in ((404, b'', {}), (200, b'not json', {}), (502, b'', {})):
            Relay.status = staticmethod(lambda t, s=status: s)
            Relay.seen, self.slept[:] = [], []
            Relay.script = [(503, b'busy', {'Retry-After': '30'})] * 10
            with self.assertRaises(relayworker.BackupUnavailable) as got:
                self.resign(self.crypto())
            self.assertNotIsInstance(got.exception, relayworker.BackupBusy)
            self.assertEqual(len(Relay.seen), relayworker.RelayCrypto.BUSY_TRIES)   # sent each time, as before
            self.assertEqual(self.slept, [30, 60, 120])                                # but further apart

    def test_no_answer_to_the_status_sends_the_save(self):
        c = self.crypto()
        c.status_url = lambda: 'http://127.0.0.1:9/relay/status'
        self.assertEqual(self.resign(c)[0], bs.RESULT_IMAGE)
        self.assertEqual(len(Relay.seen), 1)


class Gaps(unittest.TestCase):
    def test_growth_and_cap(self):
        b = garlic.Backoff(30, 240, 0.25, rand=lambda: 0)
        self.assertEqual([b.next() for _ in range(7)], [30, 60, 120, 240, 240, 240, 240])
        b.reset()
        self.assertEqual(b.next(), 30)
        b = garlic.Backoff(30, 240, 0.25, rand=lambda: 1)
        self.assertEqual([b.next() for _ in range(5)], [37.5, 75, 150, 300, 300])

    def test_jitter_stays_within_its_bounds_and_spreads(self):
        b = garlic.Backoff(30, 240, 0.25)
        for _ in range(200):
            b.reset()
            for nominal in (30, 60, 120, 240, 240):
                g = b.next()
                self.assertGreaterEqual(g, nominal)                     # never sooner than the gap before 1.62.0
                self.assertLessEqual(g, nominal * 1.25)
        firsts = set()
        for _ in range(50):
            b.reset()
            firsts.add(round(b.next(), 3))
        self.assertGreater(len(firsts), 10)                              # thousands of copies don't ask in step

    def test_the_services_numbers(self):
        r, f = relayworker.RelayCrypto, garlic.FailoverGarlic
        self.assertEqual((r.BUSY_EVERY, r.BUSY_EVERY_MAX), (30, 240))
        self.assertEqual(f.BACKUP_EVERY, 30)
        self.assertTrue(180 <= f.BACKUP_EVERY * f.BACKUP_CAP <= 300)
        self.assertLessEqual(f.BACKUP_EVERY * f.BACKUP_CAP * (1 + f.BACKUP_JITTER), 300)


class StandIn(fw.BusyBackup):
    """The backup service as FailoverGarlic sees it: busy (BackupBusy, nothing sent) until `frees` seconds, then done;
    each busy answer may carry a Retry-After (`retry`, scaled down). Records each try's time and busy_tries."""

    def __init__(self, frees=math.inf, retry=None, delay=0.01):
        super().__init__(delay=delay, frees=frees)
        self.retry, self.tries = retry, []

    def encrypt(self, ws, account, out, on_status=None, *, busy_tries=None, stop=None):
        self.tries.append(busy_tries)
        with self.lock:
            self.calls.append(time.monotonic() - self.t0)
        if stop.wait(self.delay):
            raise garlic.Cancelled()
        if time.monotonic() - self.t0 >= self.frees:
            Path(out).write_bytes(fw.gd.B_IMAGE)
            return out
        raise relayworker.BackupBusy(self.retry)


class FreeWait(Base):
    """The free wait (1.59.4) with the real RelayCrypto against the fake relay, or a stand-in; waits scaled by fw.K."""

    def setUp(self):
        super().setUp()
        self.events, self.seen, self.notes = [], [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)
        p.start()
        self.addCleanup(p.stop)
        import zipfile
        self.ws = self.dir / 'workspace.zip'
        with zipfile.ZipFile(self.ws, 'w') as z:
            z.writestr('SAVEDATA/sce_sys/param.sfo', b'sfo')
            z.writestr('SAVEDATA/save.dat', b'edited')

    garlic = fw.FreeWaitRace.garlic
    router = fw.FreeWaitRace.router
    run_encrypt = fw.FreeWaitRace.run_encrypt
    phases = fw.FreeWaitRace.phases

    def relay(self):
        c = self.crypto(rand=None)
        c.BUSY_TRIES = 1                    # the failover's own try ends at its first busy look; the wait does the rest
        c.PLACE_FRESH = c.PLACE_FRESH / fw.K    # scaled as the race's waits are
        return c

    def test_busy_all_along_sends_no_save_and_looks_less_often(self):
        Relay.status = staticmethod(lambda t: BUSY)
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        r = self.router(self.garlic(gs, wait=3.0), self.relay(), gs.stats)
        t0 = time.monotonic()
        with self.assertRaises(garlic.FreeWaitOver):
            self.run_encrypt(r)
        self.assertGreaterEqual(time.monotonic() - t0, 2.95)            # never sooner than the queue-wait setting
        self.assertEqual(Relay.seen, [])                                 # not one save sent to the busy backup
        self.assertEqual(Relay.posts, [])
        looks = Relay.looks
        self.assertGreaterEqual(len(looks), 4)
        gaps = [b - a for a, b in zip(looks[1:], looks[2:])]             # the wait's own gaps (after the failover's try)
        every = garlic.FailoverGarlic.BACKUP_EVERY / fw.K
        self.assertTrue(all(g >= every * 0.95 for g in gaps), gaps)
        self.assertGreater(gaps[-1], gaps[0] * 1.6, gaps)                # backing off
        self.assertLess(len(looks), 3.0 / every)                         # fewer looks than a 30 s rhythm made saves
        said = [x for p, x in self.events if p == 'busy']
        self.assertTrue(said)
        again = [x.again_in for x in said]
        self.assertTrue(all(isinstance(a, int) for a in again), again)
        # the card: busy, checking again in N s (backupIn), within the free wait's own view
        ins = [x['backupIn'] for x in self.seen if 'backupIn' in x]
        self.assertTrue(ins and all(isinstance(n, int) and n >= 0 for n in ins), ins)
        self.assertTrue(all(x['wait'] for x in self.seen if 'backupIn' in x))
        wait = next(str(e) for p, e in self.events if p == 'wait')
        self.assertIn('sending the save only once it has a free place', wait)

    def test_the_save_goes_once_the_backup_frees_and_wins(self):
        Relay.status = staticmethod(lambda t: BUSY if t < 1.0 else IDLE)
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        r = self.router(self.garlic(gs, wait=6.0), self.relay(), gs.stats)
        self.assertEqual(self.run_encrypt(r), bs.RESULT_IMAGE)
        self.assertEqual(len(Relay.posts), 1)
        self.assertGreaterEqual(Relay.posts[0], 1.0)
        self.assertNotIn('waitover', self.phases())

    def test_each_try_in_the_wait_looks_once(self):
        backup = StandIn(frees=1.2)
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        r = self.router(self.garlic(gs, wait=5.0), backup, gs.stats)
        self.assertEqual(self.run_encrypt(r), fw.gd.B_IMAGE)
        self.assertIsNone(backup.tries[0])                               # the failover's own try: its usual tries
        self.assertTrue(all(t == 1 for t in backup.tries[1:]), backup.tries)

    def test_a_long_retry_after_is_waited_out_in_the_free_wait_without_ending_it(self):
        backup = StandIn(frees=2.0, retry=0.9)                           # 90 s scaled down: over BACKUP_EVERY's 0.3
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        r = self.router(self.garlic(gs, wait=6.0), backup, gs.stats)
        self.assertEqual(self.run_encrypt(r), fw.gd.B_IMAGE)
        gaps = [b - a for a, b in zip(backup.calls, backup.calls[1:])]
        self.assertTrue(gaps and all(g >= 0.88 for g in gaps), gaps)
        self.assertNotIn('waitover', self.phases())

    def test_garlicsaves_side_is_as_it_was_and_the_first_good_result_wins(self):
        Relay.status = staticmethod(lambda t: BUSY)
        gs = fw.FreeQueue(opens=1.2, answer=503)
        r = self.router(self.garlic(gs), self.relay(), gs.stats)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)                  # GarlicSaves took it once its queue opened
        self.assertIn('again', self.phases())
        self.assertEqual(Relay.posts, [])

    def test_cancel_during_the_free_wait_ends_it_at_once(self):
        Relay.status = staticmethod(lambda t: BUSY)
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        g = self.garlic(gs, wait=30.0)
        r = self.router(g, self.relay(), gs.stats)
        threading.Timer(1.0, g.stop.set).start()
        t0 = time.monotonic()
        with self.assertRaises(garlic.Cancelled):
            self.run_encrypt(r)
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertEqual(Relay.posts, [])


class Cancel(Base):
    def test_cancel_during_a_wait_between_two_looks(self):
        Relay.status = staticmethod(lambda t: BUSY)
        c = relayworker.RelayCrypto(url=self.url, token=bs.TOKEN, version='1.62.0')     # the real sleep
        c.BUSY_EVERY = 20
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        t0 = time.monotonic()
        with self.assertRaises(garlic.Cancelled):
            c.resign(str(self.image), ACCOUNT, str(self.dir / 'res'), stop=stop)
        self.assertLess(time.monotonic() - t0, 3.0)
        self.assertEqual(Relay.seen, [])

    def test_cancel_during_a_retry_after(self):
        Relay.script = [(503, b'busy', {'Retry-After': '120'})]
        c = relayworker.RelayCrypto(url=self.url, token=bs.TOKEN, version='1.62.0')
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        t0 = time.monotonic()
        with self.assertRaises(garlic.Cancelled):
            c.resign(str(self.image), ACCOUNT, str(self.dir / 'res'), stop=stop)
        self.assertLess(time.monotonic() - t0, 3.0)
        self.assertEqual(len(Relay.seen), 1)


class Wording(unittest.TestCase):
    NEW = ('Save Garage’s backup service is busy, checking again in {0} s',
           'The Save Garage pool is busy, checking again in {0} s')

    def test_the_card_says_when_it_checks_again(self):
        src = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('`Save Garage’s backup service is busy, checking again in ${againIn} s`', src)
        self.assertIn('`The Save Garage pool is busy, checking again in ${againIn} s`', src)
        self.assertIn('c.backupIn', src)

    def test_the_job_state_carries_it(self):
        w = garlic.FailoverGarlic(app.G, fw.BusyBackup())
        with patch.object(app, 'W', w), patch.dict(app.JOB, {'status': 'running', 'crypto': {}}):
            kw = app.crypto_kw('slot0', 'encrypt')
            kw['on_progress']({'service': 'garlic', 'status': 'limited', 'wait': {'why': 'closed', 'waiting': 308},
                               'backupIn': 57})
            self.assertEqual(app.JOB['crypto']['slot0']['backupIn'], 57)
            kw['on_progress']({'service': 'garlic', 'status': 'queued', 'backupIn': 57})     # no wait: not said
            self.assertNotIn('backupIn', app.JOB['crypto']['slot0'])

    def test_the_job_log_says_the_growing_gap(self):
        fake = type('B', (), {'SERVICE': "Save Garage's backup service"})()
        e = relayworker.BackupBusy()
        e.again_in = 128
        with patch.object(app, 'W', garlic.FailoverGarlic(app.G, fake)), \
                patch.dict(app.JOB, {'status': 'running', 'log': [], 'backup': [], 'accountSaid': True}):
            app.crypto_failover('decrypt', 'busy', e)
            text = '\n'.join(l['m'] for l in app.JOB['log'])
        self.assertIn('trying it again in 128 s', text)

    def test_every_new_text_in_14_languages_without_dashes(self):
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for p in langs:
            d = json.loads(p.read_text('utf-8'))
            for k in self.NEW:
                self.assertIn(k, d, (p.name, k))
                v = d[k]
                self.assertNotIn('—', v)
                self.assertNotIn('–', v)
                self.assertIn('Save Garage', v)
                self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', v), (p.name, k))
        for k in self.NEW:
            self.assertNotIn('—', k)


if __name__ == '__main__':
    unittest.main()
