# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Save Garage line (engine/saveline.py; dev_scratch/research/queue/01-design.md): the app takes a ticket before a
GarlicSaves job, beats while it waits, goes to GarlicSaves itself once admitted, and says how the job went.

  * Off by default, and fail-open: a line that is off, old, full, refusing or unreachable never holds anyone up; the
    app goes direct, exactly as before, and doesn't ask the line again for a while.
  * Cancel and "don't wait" leave the line at once; the place survives an app restart (the stored ticket).
  * A per-key 429 is the player's own limit and is reported as such, never as GarlicSaves being busy.
  * A save job that an outage ends goes back into the line at its place instead of failing.
  * Requests are signed exactly as the line service checks them.

The line and GarlicSaves are both faked. Nothing goes to the network."""
import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import garlic  # noqa: E402
import installtoken  # noqa: E402
import saveline  # noqa: E402

TOKEN = 'a' * 64
IID = '0123456789abcdef0123456789abcdef'
IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'G' * (0x2000 - 12)


class FakeLine:
    """Stands in for curl_transport. script: answers for join/beat in order (a dict, an HTTP status, or 'down' for no
    answer); after it, `then`. Every call is kept (path, body, headers); done/leave answer {'ok': True}."""

    def __init__(self, script=(), then=None):
        self.script, self.then = list(script), then
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, url, body, headers):
        what = url.rsplit('/', 1)[1]
        with self.lock:
            self.calls.append((what, json.loads(body), dict(headers)))
            if what in ('done', 'leave'):
                return 200, b'{"ok":true,"mode":"on"}'
            plan = self.script.pop(0) if self.script else self.then
        if plan == 'down':
            raise saveline.LineDown('curl 7')
        if isinstance(plan, int):
            return plan, b'{"error":"x"}'
        return 200, json.dumps(plan).encode()

    def said(self, what):
        return [b for w, b, _ in self.calls if w == what]


def ans(state='waiting', position=3, eta=40, poll=0.01, mode='on', ticket='q1.t.' + '0' * 64, **kw):
    d = {'mode': mode, 'state': state, 'position': position, 'eta': eta, 'poll': poll, 'ticket': ticket, 'lane': 'normal',
         'install': False}
    if state == 'admitted':
        d.update(go='q1.g.' + '1' * 64, position=0, eta=0)
    d.update(kw)
    return d


def make_line(fake, on=True, data=None, token=TOKEN, **kw):
    saveline.POLL_MIN = 0.01
    kw.setdefault('fetch', lambda url: (404, b''))           # the public status: none unless a test gives one
    kw.setdefault('healthy', lambda: True)                   # GarlicSaves fine by the app's timings (no spread wait)
    ln = saveline.Line(lambda: installtoken.Signer(token) if token else None, lambda: IID, data_dir=data,
                       enabled=lambda: on, version='1.57.0', transport=fake, **kw)
    return ln


class FailOpen(unittest.TestCase):
    def test_off_by_default_sends_nothing(self):
        fake = FakeLine()
        p = make_line(fake, on=False).wait_turn('normal', 'decrypt')
        self.assertFalse(p.real)
        self.assertEqual(fake.calls, [])

    def test_a_build_without_a_token_is_never_in_the_line(self):
        fake = FakeLine()
        self.assertFalse(make_line(fake, token=None).wait_turn('normal', 'decrypt').real)
        self.assertEqual(fake.calls, [])

    def test_no_answer_goes_direct_and_stops_asking_for_a_while(self):
        for plan in ('down', 404, 502, 403, 401):
            fake = FakeLine([plan])
            ln = make_line(fake)
            self.assertFalse(ln.wait_turn('normal', 'decrypt').real, plan)
            self.assertFalse(ln.usable())                       # OPEN_FOR: no retry storm on our own service
            self.assertEqual(len(fake.calls), 1)
            self.assertFalse(ln.wait_turn('normal', 'decrypt').real)
            self.assertEqual(len(fake.calls), 1)

    def test_a_line_that_is_off_or_full_says_so(self):
        for mode in ('off', 'full'):
            fake = FakeLine([{'mode': mode, 'state': 'admitted', 'recheck': 600}])
            ln = make_line(fake)
            self.assertFalse(ln.wait_turn('normal', 'decrypt').real)
            self.assertFalse(ln.usable())

    def test_two_missed_heartbeats_go_direct(self):
        fake = FakeLine([ans(), 'down', 'down'])
        ln = make_line(fake)
        self.assertFalse(ln.wait_turn('normal', 'decrypt').real)
        self.assertIsNone(ln.public())

    def test_malformed_answers_go_direct(self):
        for bad in (b'not json', b'[1,2]'):
            ln = make_line(lambda url, body, headers, bad=bad: (200, bad))
            self.assertFalse(ln.wait_turn('normal', 'decrypt').real)


class Waiting(unittest.TestCase):
    def test_waits_for_its_turn_then_beats_in_the_background(self):
        fake = FakeLine([ans(position=3), ans(position=2), ans(state='next', position=1)], then=ans(state='admitted'))
        ln = make_line(fake)
        seen = []
        saveline.BEAT_ADMITTED, old = 0.02, saveline.BEAT_ADMITTED
        try:
            p = ln.wait_turn('normal', 'decrypt', on_wait=seen.append)
            self.assertTrue(p.real)
            self.assertEqual([v['position'] for v in seen], [3, 2, 1])
            self.assertEqual(seen[-1]['state'], 'next')
            time.sleep(0.15)
            beats = len(fake.said('beat'))
            self.assertGreater(beats, 3)                        # keeps its slot while the job runs
            p.progress({'status': 'running', 'waited': 12.5})
            p.done('ok')
            time.sleep(0.06)
            self.assertLessEqual(len(fake.said('beat')), beats + 2)     # and stops once it reported (+ the running beat)
        finally:
            saveline.BEAT_ADMITTED = old
        self.assertEqual(fake.said('done')[-1], {'ticket': ans()['ticket'], 'outcome': 'ok', 'queued': 12.5})
        self.assertEqual(fake.said('join')[0], {'install': IID, 'lane': 'normal', 'op': 'decrypt'})
        self.assertIsNone(ln.public())

    def test_cancel_leaves_the_line(self):
        stop = threading.Event()
        fake = FakeLine(then=ans(poll=0.3))
        ln = make_line(fake)
        threading.Timer(0.05, stop.set).start()
        with self.assertRaises(garlic.Cancelled):
            ln.wait_turn('normal', 'decrypt', stop=stop)
        self.assertEqual(len(fake.said('leave')), 1)

    def test_dont_wait_leaves_the_line_for_the_fallback(self):
        fake = FakeLine(then=ans(poll=0.3))
        ln = make_line(fake)
        threading.Timer(0.05, ln.skip.set).start()
        with self.assertRaises(saveline.LineSkipped) as got:
            ln.wait_turn('normal', 'decrypt')
        self.assertIsInstance(got.exception, garlic.Unavailable)    # so FailoverGarlic hands it to the fallback
        self.assertEqual(len(fake.said('leave')), 1)

    def test_the_queue_wait_limit_ends_the_wait_and_goes_direct(self):
        fake = FakeLine(then=ans(poll=0.02))
        ln = make_line(fake)
        p = ln.wait_turn('normal', 'decrypt', limit=0.05)
        self.assertFalse(p.real)
        self.assertEqual(len(fake.said('leave')), 1)

    def test_the_place_survives_an_app_restart(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeLine([ans(ticket='q1.mine.' + 'a' * 64)], then='down')
            make_line(fake, data=d).wait_turn('normal', 'decrypt')
            stored = Path(d) / saveline.TICKET_FILE
            self.assertTrue(stored.exists())
            if os.name != 'nt':
                self.assertEqual(stored.stat().st_mode & 0o777, 0o600)
            fake2 = FakeLine([ans(state='admitted', ticket='q1.mine.' + 'a' * 64)])
            p = make_line(fake2, data=d).wait_turn('normal', 'decrypt')      # the app restarted
            self.assertEqual(fake2.said('join')[0]['ticket'], 'q1.mine.' + 'a' * 64)
            p.done('ok')
            self.assertFalse(stored.exists())                   # done: nothing kept
            fake3 = FakeLine([ans(state='admitted')])
            make_line(fake3, data=d).wait_turn('transfer', 'keys')
            self.assertNotIn('ticket', fake3.said('join')[0])

    def test_again_keeps_the_place_for_the_next_wait(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeLine([ans(state='admitted', ticket='q1.keep.' + 'b' * 64)], then=ans(state='admitted'))
            ln = make_line(fake, data=d)
            p = ln.wait_turn('normal', 'decrypt')
            p.done('down', again=True)
            self.assertEqual(fake.said('done')[-1]['again'], True)
            ln.wait_turn('normal', 'decrypt')
            self.assertEqual(fake.said('join')[1]['ticket'], 'q1.keep.' + 'b' * 64)

    def test_requests_are_signed_as_the_line_checks_them(self):
        fake = FakeLine([ans(state='admitted')])
        make_line(fake).wait_turn('transfer', 'keys')
        what, body, headers = fake.calls[0]
        raw = json.dumps(body, separators=(',', ':'), sort_keys=True).encode()
        canon = (b'sg-queue-v1\n/queue/v1/join\n' + headers['X-SG-Time'].encode() + b'\n'
                 + hashlib.sha256(raw).hexdigest().encode())
        self.assertEqual(headers['X-SG-Auth'], hmac.new(bytes.fromhex(TOKEN), canon, hashlib.sha256).hexdigest())
        self.assertNotIn('X-SG-Install', headers)               # the shared token until the line says it checks per install
        self.assertNotIn(TOKEN, json.dumps(fake.calls))

    def test_per_install_signer_only_once_the_line_verifies_them(self):
        tok = 'c' * 64
        fake = FakeLine([ans(install=True)], then=ans(state='admitted', install=True))
        ln = make_line(fake, per_install=lambda: installtoken.Signer(tok, IID))
        ln.wait_turn('normal', 'decrypt')
        self.assertNotIn('X-SG-Install', fake.calls[0][2])
        self.assertEqual(fake.calls[1][2]['X-SG-Install'], IID)

    def test_a_transfer_turn_says_when_data_transfer_began(self):
        fake = FakeLine([ans(state='admitted', startIn=180, lane='transfer')])
        ln = make_line(fake)
        p = ln.wait_turn('transfer', 'keys')
        self.assertIs(ln.current('transfer'), p)
        self.assertEqual(ln.public()['startIn'], 180)
        p.mark_started()
        p.mark_started()
        time.sleep(0.05)
        self.assertEqual([b.get('started') for b in fake.said('beat')], [True])
        p.done('ok')
        self.assertIsNone(ln.current('transfer'))


class SlowLine(FakeLine):
    """A FakeLine whose every answer takes `delay` seconds (a slow network to savegarage.dev)."""

    def __init__(self, script=(), then=None, delay=0.4):
        super().__init__(script, then)
        self.delay = delay

    def __call__(self, url, body, headers):
        time.sleep(self.delay)
        return super().__call__(url, body, headers)


class Green(unittest.TestCase):
    """03-smart-line.md: no added wait while GarlicSaves is healthy."""

    def green_line(self, fake, **kw):
        ln = make_line(fake, **kw)
        ln._note_light({'light': {'open': True, 'garlic': 'ok'}})
        return ln

    def test_a_green_light_goes_at_once_and_joins_in_parallel(self):
        fake = SlowLine([ans(state='admitted', light={'open': True, 'garlic': 'ok'})])
        ln = self.green_line(fake)
        t0 = time.monotonic()
        p = ln.wait_turn('normal', 'decrypt')
        self.assertLess(time.monotonic() - t0, 0.3)             # no round trip (0.4 s here) on the happy path
        self.assertTrue(p.express)
        self.assertTrue(p.real)                                 # waits for the parallel join's ticket
        self.assertEqual(fake.said('join')[0]['express'], True)
        p.done('ok')

    def test_a_red_or_stale_light_joins_the_ordinary_way(self):
        fake = FakeLine([ans(state='admitted')])
        ln = make_line(fake)
        ln._note_light({'light': {'open': False, 'garlic': 'busy'}})
        p = ln.wait_turn('normal', 'decrypt')
        self.assertFalse(p.express)
        self.assertNotIn('express', fake.said('join')[0])
        clock = [1000.0]
        ln2 = make_line(FakeLine([ans(state='admitted')]), clock=lambda: clock[0])
        ln2._note_light({'light': {'open': True, 'garlic': 'ok'}})
        clock[0] += saveline.LIGHT_FRESH + 1
        self.assertFalse(ln2.green('normal'))

    def test_quick_and_transfer_go_unless_garlicsaves_is_down_or_holding(self):
        ln = make_line(FakeLine())
        ln._note_light({'light': {'open': False, 'garlic': 'busy'}})
        self.assertTrue(ln.green('quick'))                      # reserve slots: never behind big jobs
        self.assertTrue(ln.green('transfer'))
        self.assertFalse(ln.green('normal'))
        ln._note_light({'light': {'open': False, 'garlic': 'down'}})
        self.assertFalse(ln.green('quick'))
        ln._note_light({'open': False, 'garlic': {'state': 'ok'}, 'holding': 30})     # the public status's shape
        self.assertFalse(ln.green('transfer'))

    def test_warm_reads_the_public_status_in_the_background(self):
        fetched = []

        def fetch(url):
            fetched.append(url)
            return 200, json.dumps({'v': 1, 'mode': 'on', 'open': True, 'garlic': {'state': 'ok'}, 'holding': 0}).encode()
        ln = make_line(FakeLine(), fetch=fetch)
        ln.warm()
        for _ in range(50):
            if ln.light:
                break
            time.sleep(0.01)
        self.assertEqual(fetched, [saveline.URL + '/status'])
        self.assertTrue(ln.green('normal'))
        ln.warm()                                               # fresh: not asked again
        time.sleep(0.05)
        self.assertEqual(len(fetched), 1)
        off = make_line(FakeLine(), fetch=lambda url: (200, b'{"mode":"off"}'))
        off.warm()
        time.sleep(0.05)
        self.assertFalse(off.usable())                          # a line that is off: go direct
        nothing = make_line(FakeLine(), on=False, fetch=lambda url: fetched.append(url))
        nothing.warm()
        time.sleep(0.05)
        self.assertEqual(len(fetched), 1)                       # the line off in the app: nothing is asked

    def test_reports_never_wait_for_a_slow_express_join(self):
        fake = SlowLine([ans(state='admitted')], delay=0.5)
        ln = self.green_line(fake)
        p = ln.wait_turn('transfer', 'keys')
        t0 = time.monotonic()
        p.mark_started()                                        # inside a key request: must not block
        p.done('ok')                                            # right before the result download: must not block
        self.assertLess(time.monotonic() - t0, 0.3)             # far less than the 0.5 s join it would otherwise wait for
        for _ in range(60):                                     # the join (0.5 s), then the report (0.5 s)
            if fake.said('done'):
                break
            time.sleep(0.05)
        self.assertEqual([d['outcome'] for d in fake.said('done')], ['ok'])     # reported once the join answered
        self.assertFalse((Path(ln.data_dir or '.') / saveline.TICKET_FILE).exists() if ln.data_dir else False)

    def test_running_and_garlicsaves_eta_are_told_to_the_line(self):
        fake = FakeLine([ans(state='admitted')])
        ln = make_line(fake)
        saveline.BEAT_ADMITTED, old = 0.05, saveline.BEAT_ADMITTED
        try:
            p = ln.wait_turn('normal', 'decrypt')
            p.progress({'status': 'queued', 'eta': 240, 'waited': 3})
            time.sleep(0.12)
            self.assertTrue(any(b.get('garlicEta') == 240 for b in fake.said('beat')))
            p.progress({'status': 'running', 'waited': 12.5})
            time.sleep(0.05)
            self.assertTrue(any(b.get('running') is True and b.get('queued') == 12.5 for b in fake.said('beat')))
            p.done('ok')
        finally:
            saveline.BEAT_ADMITTED = old

    def test_a_job_on_a_green_light_reaches_garlicsaves_before_the_line_answers(self):
        gs = FakeGarlicSaves()
        slow = SlowLine([ans(state='admitted')], delay=0.3)

        def line(url, body, headers):
            r = slow(url, body, headers)
            gs.order.append('line:' + url.rsplit('/', 1)[1])
            return r
        g = fast_garlic(gs)
        g.line = self.green_line(line)
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'w.zip'
            src.write_bytes(b'PK')
            g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'))
        self.assertEqual(gs.order[0], 'garlic')                 # GarlicSaves first: the join ran in parallel
        for _ in range(60):
            if 'line:join' in gs.order:
                break
            time.sleep(0.05)
        self.assertIn('line:join', gs.order)

    def test_a_short_check_goes_in_the_quick_lane(self):
        gs = FakeGarlicSaves()
        fake = FakeLine([ans(state='admitted')])
        g = fast_garlic(gs)
        g.line = make_line(fake)
        g.line_lane = 'quick'
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'w.zip'
            src.write_bytes(b'PK')
            g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'))
        self.assertEqual(fake.said('join')[0]['lane'], 'quick')


class OwnerSwitch(unittest.TestCase):
    """The owner's kill switch: apps see 'off' within about 10 s and go straight to GarlicSaves, and see 'on' again."""

    def test_a_waiting_app_leaves_when_the_line_is_switched_off(self):
        fake = FakeLine(then=ans(poll=60))                    # a long poll: the next beat would be a minute away
        status = {'mode': 'on'}
        ln = make_line(fake, fetch=lambda url: (200, json.dumps(status).encode()))
        saveline.STATUS_EVERY, old = 0.05, saveline.STATUS_EVERY
        try:
            threading.Timer(0.1, lambda: status.update(mode='off')).start()
            t0 = time.monotonic()
            p = ln.wait_turn('normal', 'decrypt')
        finally:
            saveline.STATUS_EVERY = old
        self.assertFalse(p.real)                              # straight in, as without the line
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(len(fake.said('leave')), 1)
        self.assertFalse(ln.usable())

    def test_off_is_asked_again_after_ten_seconds(self):
        clock = [1000.0]
        fake = FakeLine([{'mode': 'off', 'state': 'admitted', 'recheck': 10}], then=ans(state='admitted'))
        ln = make_line(fake, clock=lambda: clock[0])
        self.assertFalse(ln.wait_turn('normal', 'decrypt').real)
        self.assertFalse(ln.usable())
        clock[0] += 11
        self.assertTrue(ln.usable())                          # switched on again: seen at the next job
        self.assertTrue(ln.wait_turn('normal', 'decrypt').real)

    def test_garlicsaves_position_goes_to_the_line(self):
        fake = FakeLine([ans(state='admitted')])
        ln = make_line(fake)
        saveline.BEAT_ADMITTED, old = 0.05, saveline.BEAT_ADMITTED
        try:
            p = ln.wait_turn('normal', 'decrypt')
            p.progress({'status': 'queued', 'position': 37, 'waited': 2})
            time.sleep(0.12)
            p.done('ok')
        finally:
            saveline.BEAT_ADMITTED = old
        self.assertTrue(any(b.get('garlicPos') == 37 for b in fake.said('beat')))


class FakeClock:
    """A clock the line's spread sleep advances (no real waiting in the tests)."""

    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t

    def sleep(self, sec):
        self.t += max(sec, 0.01)


class Research(unittest.TestCase):
    """02-research.md: one wait in all, orphaned jobs cancelled, a spread fallback, drain, a steady ETA."""

    def test_the_line_wait_counts_towards_the_limit_never_a_fresh_hold(self):
        gs = FakeGarlicSaves(checks=['queued'] * 100000)          # GarlicSaves never gets to it
        t_admit = time.monotonic() + 0.3

        def line(url, body, headers):
            what = url.rsplit('/', 1)[1]
            if what in ('done', 'leave'):
                return 200, b'{"ok":true}'
            st = 'admitted' if time.monotonic() >= t_admit else 'waiting'
            return 200, json.dumps(ans(state=st, poll=0.01)).encode()
        g = fast_garlic(gs, wait=0.6)
        g.line = make_line(line)
        t0 = time.monotonic()
        with self.assertRaises(garlic.QueueWaitOver):
            self.encrypt(g)
        self.assertLess(time.monotonic() - t0, 0.95)              # 0.6 s in all: the line's 0.3 s counted
        self.assertEqual(gs.made, 1)

    def test_a_wait_used_up_in_the_line_ends_with_still_busy_and_sends_nothing(self):
        gs = FakeGarlicSaves()
        g = fast_garlic(gs, wait=0.2)
        g.line = make_line(FakeLine(then=ans(poll=0.01)))        # never our turn
        with self.assertRaises(garlic.QueueWaitOver) as got:
            self.encrypt(g)
        self.assertEqual(gs.sent, 0)                              # nothing went to GarlicSaves after the wait ran out
        self.assertIsInstance(got.exception, garlic.JobTimedOut)

    def encrypt(self, g):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'w.zip'
            src.write_bytes(b'PK')
            g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'))

    def test_a_job_whose_wait_ran_out_is_kept_not_cancelled(self):
        # 1.59.1: GarlicSaves may still finish it ("done" on its site): kept for Try again, never DELETEd
        deletes = []
        gs = FakeGarlicSaves(checks=['queued'] * 100000)

        def curl(args, timeout=320, key=True, data=None, stall=None, floor=1, stop=None):
            if args[:2] == ['-X', 'DELETE']:
                deletes.append(args[2])
                return 404, {}, b''
            return gs(args, timeout, key, data, stall)
        old = garlic.Garlic.cancel_supported
        garlic.Garlic.cancel_supported = True
        try:
            g = fast_garlic(gs, wait=0.15)
            g._curl = curl
            with tempfile.TemporaryDirectory() as folder:
                src = Path(folder) / 'w.zip'
                src.write_bytes(b'PK')
                with self.assertRaises(garlic.QueueWaitOver):
                    g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'))
                time.sleep(0.1)
                self.assertEqual(deletes, [])
                self.assertEqual(g.kept_for('encrypt', (str(src), 'aa' * 8))['job'], 'job1')
            self.assertTrue(garlic.Garlic.cancel_supported)
        finally:
            garlic.Garlic.cancel_supported = old

    def test_a_cancelled_job_is_kept_for_try_again_not_cancelled_at_garlicsaves(self):
        # 1.59.1: Cancel, then Try again, picks up the same job (no DELETE, no second job)
        deletes = []
        gs = FakeGarlicSaves(checks=['queued'] * 30)

        def curl(args, timeout=320, key=True, data=None, stall=None, floor=1, stop=None):
            if args[:2] == ['-X', 'DELETE']:
                deletes.append(args[2])
                return 204, {}, b''
            return gs(args, timeout, key, data, stall)
        old = garlic.Garlic.cancel_supported
        garlic.Garlic.cancel_supported = True
        try:
            g = fast_garlic(gs)
            g._curl = curl
            with tempfile.TemporaryDirectory() as folder:
                src = Path(folder) / 'w.zip'
                src.write_bytes(b'PK')
                threading.Timer(0.1, g.stop.set).start()
                with self.assertRaises(garlic.Cancelled):
                    g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'))
                time.sleep(0.1)
                self.assertEqual(deletes, [])
                g.stop.clear()
                g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'))     # Try again: the same job
                self.assertEqual(gs.made, 1)
                self.assertEqual(deletes, [])
        finally:
            garlic.Garlic.cancel_supported = old

    def spread_line(self, fake, healthy=False, **kw):
        clock = FakeClock()
        return make_line(fake, clock=clock, sleep=clock.sleep, healthy=lambda: healthy, **kw), clock

    def test_a_failing_line_spreads_the_fallback_over_two_minutes(self):
        ln, clock = self.spread_line(FakeLine([ans(poll=0.01)], then='down'))
        with unittest.mock.patch.object(saveline.random, 'uniform', lambda a, b: 50.0):
            t0 = clock.t
            p = ln.wait_turn('normal', 'decrypt')
        self.assertFalse(p.real)
        self.assertGreaterEqual(clock.t - t0, 50)                 # not all at once
        ln2, clock2 = self.spread_line(FakeLine([ans(poll=0.01)], then='down'), healthy=True)
        t0 = clock2.t
        ln2.wait_turn('normal', 'decrypt')
        self.assertLess(clock2.t - t0, 5)                         # GarlicSaves fine by our own timings: go at once

    def test_switched_off_while_waiting_also_spreads(self):
        ln, clock = self.spread_line(FakeLine([ans(poll=0.01), {'mode': 'off', 'state': 'admitted', 'recheck': 10,
                                                                 'spread': 120}]))
        with unittest.mock.patch.object(saveline.random, 'uniform', lambda a, b: b):
            t0 = clock.t
            self.assertFalse(ln.wait_turn('normal', 'decrypt').real)
        self.assertGreaterEqual(clock.t - t0, 120)

    def test_drain_sends_new_jobs_direct_for_a_while(self):
        clock = FakeClock()
        ln = make_line(FakeLine([{'mode': 'drain', 'state': 'admitted', 'recheck': 600}]), clock=clock)
        self.assertFalse(ln.wait_turn('normal', 'decrypt').real)
        self.assertFalse(ln.usable())
        clock.t += 601
        self.assertTrue(ln.usable())
        st = make_line(FakeLine(), clock=clock, fetch=lambda url: (200, b'{"mode":"drain"}'))
        st.warm()
        for _ in range(50):
            if not st.usable():
                break
            time.sleep(0.01)
        self.assertFalse(st.usable())

    def test_those_already_waiting_keep_waiting_through_a_drain(self):
        fake = FakeLine([ans(poll=0.01), ans(poll=0.01, mode='drain'), ans(state='admitted', mode='drain')])
        self.assertTrue(make_line(fake).wait_turn('normal', 'decrypt').real)

    def test_the_shown_eta_rises_only_slowly_and_says_why(self):
        ln = make_line(FakeLine())
        steps = [(600, 600, False), (500, 500, False), (700, 500, False), (700, 700, True), (650, 650, True)]
        for raw, want, rose in steps:
            shown, r = ln._steady_eta(1.0, raw)
            self.assertEqual((shown, r), (want, rose), raw)
        self.assertEqual(ln._steady_eta(1.0, None), (None, False))   # paused: no number

    def test_send_back_turns_carry_key_timings(self):
        fake = FakeLine([ans(state='admitted')])
        ln = make_line(fake, key_seconds=lambda: 23.4)
        p = ln.wait_turn('transfer', 'keys')
        self.assertEqual(fake.said('join')[0]['keySeconds'], 23.4)
        p.done('timeout', key_seconds=31.0)
        self.assertEqual(fake.said('done')[-1]['keySeconds'], 31.0)
        ln.wait_turn('normal', 'decrypt')
        self.assertNotIn('keySeconds', fake.said('join')[-1])


class Outcomes(unittest.TestCase):
    def test_what_each_ending_means(self):
        o = saveline.outcome_of
        self.assertEqual(o(None), 'ok')
        self.assertEqual(o(garlic.RateLimited(429, 30)), 'rate_limited')     # the player's own limit: neutral
        self.assertEqual(o(garlic.Unavailable(503)), 'busy')
        self.assertEqual(o(garlic.Unavailable(502)), 'down')
        self.assertEqual(o(garlic.NetworkError('x')), 'down')
        self.assertEqual(o(garlic.QueueWaitOver(1800)), 'timeout')
        self.assertEqual(o(garlic.KeyDisabled(401)), 'refused')
        self.assertEqual(o(garlic.Cancelled()), 'cancelled')
        self.assertEqual(o(saveline.LineSkipped()), 'fallback')
        self.assertEqual(o(garlic.JobFailed('bad save')), 'failed')

    def test_env_setting(self):
        for v, want in (('1', True), ('on', True), ('0', False), ('', None), ('maybe', None)):
            os.environ[saveline.ENV] = v
            try:
                self.assertIs(saveline.env_setting(), want)
            finally:
                del os.environ[saveline.ENV]


# ---------------------------------------------------------------- a save job through the line (garlic.Garlic._job)
class FakeGarlicSaves:
    """posts: what each job request gets ('ok' or an HTTP status); checks: each status check; then 'done'."""

    def __init__(self, posts=(), checks=('running',)):
        self.posts, self.checks = list(posts), list(checks)
        self.sent = self.made = 0
        self.lock = threading.Lock()
        self.order = []

    def __call__(self, args, timeout=320, key=True, data=None, stall=None, floor=1, stop=None):
        url = next(a for a in reversed(args) if a.startswith('http'))
        h = {'content-type': 'application/json'}
        with self.lock:
            if args[:2] == ['-X', 'POST']:
                self.sent += 1
                self.order.append('garlic')
                plan = self.posts.pop(0) if self.posts else 'ok'
                if plan != 'ok':
                    return plan, h, b'{"error":"x"}'
                self.made += 1
                return 201, h, json.dumps({'job_id': 'job%d' % self.made, 'status': 'queued'}).encode()
            if url.endswith('/result'):
                with zipfile.ZipFile(args[args.index('-o') + 1], 'w') as z:
                    z.writestr('image', IMAGE)
                return 200, {}, b''
            plan = self.checks.pop(0) if self.checks else 'done'
        return 200, h, json.dumps({'status': plan}).encode()


def fast_garlic(fake, wait=60):
    g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
    g.queue_wait = wait
    g.CHECK_EVERY = ((None, 0.01),)
    g.RUNNING_EVERY = 0.01
    g.DOWN_WAITS = (0.01, 0.01, 0.01)
    g.stop = threading.Event()
    g._curl = fake
    return g


class ThroughTheLine(unittest.TestCase):
    def encrypt(self, g):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'workspace.zip'
            src.write_bytes(b'PK')
            out = Path(folder) / 'out.img'
            g.encrypt(str(src), 'aa' * 8, str(out))
            return out.read_bytes()

    def test_garlicsaves_is_asked_only_once_admitted(self):
        gs = FakeGarlicSaves()
        fake = FakeLine([ans(position=2), ans(position=1)], then=ans(state='admitted'))
        orig = fake.__call__

        def line(url, body, headers):
            gs.order.append('line:' + url.rsplit('/', 1)[1])
            return orig(url, body, headers)
        g = fast_garlic(gs)
        g.line = make_line(line)
        progress = []
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'w.zip'
            src.write_bytes(b'PK')
            g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'), on_progress=progress.append)
        self.assertEqual(gs.order[:4], ['line:join', 'line:beat', 'line:beat', 'garlic'])
        self.assertEqual(fake.said('done')[-1]['outcome'], 'ok')
        waiting = [p for p in progress if p.get('line')]
        self.assertTrue(waiting and all(p['status'] == 'sending' for p in waiting))   # FailoverGarlic's hedge still works

    def test_an_outage_puts_the_job_back_in_line_instead_of_failing(self):
        gs = FakeGarlicSaves(posts=[503, 503, 503, 503])        # all DOWN_TRIES tries of the first turn get a 503
        fake = FakeLine(then=ans(state='admitted'))
        g = fast_garlic(gs)
        g.line = make_line(fake)
        trouble = []
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'w.zip'
            src.write_bytes(b'PK')
            g.encrypt(str(src), 'aa' * 8, str(Path(folder) / 'o.img'), on_trouble=trouble.append)
        outcomes = [(d['outcome'], d.get('again')) for d in fake.said('done')]
        self.assertEqual(outcomes, [('busy', True), ('ok', None)])
        self.assertEqual(gs.made, 1)
        self.assertTrue(any(isinstance(e, garlic.Unavailable) for e in trouble))

    def test_a_refusal_is_reported_as_such_and_never_requeued(self):
        gs = FakeGarlicSaves(posts=[400])
        fake = FakeLine(then=ans(state='admitted'))
        g = fast_garlic(gs)
        g.line = make_line(fake)
        with self.assertRaises(garlic.BadRequest):
            self.encrypt(g)
        self.assertEqual(fake.said('done')[-1]['outcome'], 'refused')
        self.assertNotIn('again', fake.said('done')[-1])

    def test_queue_waiting_off_means_no_line(self):
        gs = FakeGarlicSaves()
        fake = FakeLine(then=ans(state='admitted'))
        g = fast_garlic(gs, wait=0)
        g.line = make_line(fake)
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual(fake.calls, [])

    def test_line_down_is_exactly_as_before(self):
        gs = FakeGarlicSaves()
        g = fast_garlic(gs)
        g.line = make_line(FakeLine(['down']))
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual(gs.made, 1)


# ---------------------------------------------------------------- the app's wiring
class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app

    def test_off_by_default_and_the_setting(self):
        app = self.app
        saved = dict(app.CFG)
        try:
            app.CFG.pop(app.LINE_SETTING, None)
            self.assertFalse(app.line_on())
            self.assertIs(app.G.line, app.LINE)
            with unittest.mock.patch.object(app, 'save_config', lambda remove=(), **kw: (
                    app.CFG.update(kw), [app.CFG.pop(k, None) for k in remove])):
                self.assertTrue(app.set_line({'on': True})['on'])
                self.assertTrue(app.line_on())
                self.assertFalse(app.set_line({'on': False})['on'])
                with self.assertRaises(ValueError):
                    app.set_line({'on': 'yes'})
            os.environ[saveline.ENV] = '1'
            try:
                st = app.line_state()
                self.assertTrue(st['on'] and st['forced'])
            finally:
                del os.environ[saveline.ENV]
        finally:
            app.CFG.clear()
            app.CFG.update(saved)

    def test_a_transfer_turn_is_reported_when_the_job_ends(self):
        app = self.app
        reports = []

        class Turn:
            started = True

            def done(self, outcome, key_seconds=None):
                reports.append(outcome)
        for status, code, want in (('done', None, 'ok'), ('error', 'key_timeout', 'timeout'),
                                   ('error', 'key_rate_limited', 'rate_limited'), ('error', 'console_rejected', 'unused')):
            app.TURN['p'] = Turn()
            with unittest.mock.patch.dict(app.JOB, {'status': status, 'error': {'code': code} if code else None}):
                app.line_turn_end()
            self.assertEqual(reports[-1], want)
            self.assertIsNone(app.TURN['p'])

    def test_slow_keys_skip_the_turn_when_another_key_source_can_serve(self):
        app = self.app
        with unittest.mock.patch.object(app.LINE, 'usable', lambda: True), \
                unittest.mock.patch.object(app.G, 'holds', lambda: True), \
                unittest.mock.patch.object(app, 'own_first_now', lambda: False), \
                unittest.mock.patch.object(app, 'keys_slow', lambda: True), \
                unittest.mock.patch.object(app, 'line_can_skip', lambda lane: True), \
                unittest.mock.patch.object(app.LINE, 'wait_turn', lambda *a, **k: self.fail('no turn while keys are slow')), \
                unittest.mock.patch.dict(app.JOB, {}):
            self.assertIsNone(app.line_reserve('upload'))
            self.assertEqual(app.JOB['keyNote'], 'sources')

    def test_a_reservation_that_used_up_the_wait_ends_still_busy(self):
        app = self.app
        clock = [1000.0]
        direct = saveline.Pass(app.LINE, 'transfer')

        def wait_turn(*a, **k):
            clock[0] += 31 * 60
            return direct
        with unittest.mock.patch.object(app.LINE, 'usable', lambda: True), \
                unittest.mock.patch.object(app.G, 'holds', lambda: True), \
                unittest.mock.patch.object(app.G, 'hold_limit', lambda: 30 * 60), \
                unittest.mock.patch.object(app, 'own_first_now', lambda: False), \
                unittest.mock.patch.object(app, 'keys_slow', lambda: False), \
                unittest.mock.patch.object(app, 'stage', lambda *a, **k: None), \
                unittest.mock.patch.object(app.time, 'monotonic', lambda: clock[0]), \
                unittest.mock.patch.object(app.LINE, 'wait_turn', wait_turn):
            with self.assertRaises(app.Fail) as got:
                app.line_reserve('download')
        self.assertEqual(got.exception.code, 'key_queue_cap')
        app.TURN.update(p=None, since=None)

    def test_line_view_only_while_waiting(self):
        app = self.app
        with unittest.mock.patch.object(app.LINE, 'public', lambda: {'lane': 'normal', 'state': 'waiting', 'position': 4,
                                                                     'eta': 60, 'startIn': None, 'garlic': 'busy', 'waited': 3}):
            v = app.line_view({'status': 'running'})
            self.assertEqual(v['position'], 4)
            self.assertEqual(v['limit'], app.queue_wait_minutes())   # the page warns when the ETA is past it
            self.assertIn('canSkip', v)
            self.assertIsNone(app.line_view({'status': 'done'}))
        with unittest.mock.patch.object(app.LINE, 'public', lambda: {'lane': 'normal', 'state': 'admitted', 'position': 0,
                                                                     'eta': 0, 'startIn': None, 'garlic': 'ok', 'waited': 3}):
            self.assertIsNone(app.line_view({'status': 'running'}))      # its turn: the job goes on as usual


# ---------------------------------------------------------------- the page and its 14 languages
LANGS = ('de', 'nl', 'fr', 'es', 'pt-BR', 'it', 'pl', 'ru', 'ar', 'ja', 'ko', 'zh-CN', 'zh-TW', 'tr')
EM = '\u2014'
KEYS = ['Waiting in the Save Garage line', 'Wait in the Save Garage line when GarlicSaves is busy',
        'When GarlicSaves is overloaded or coming back from an outage, Save Garage players take turns instead of all asking at once, so it doesn’t get swamped and everyone gets through sooner. Only a ticket goes to savegarage.dev: no save, no key request, no account and no sign-in. If the line can’t be reached, Save Garage goes to GarlicSaves directly, as before.',
        'This works together with waiting in the GarlicSaves queue, so that needs to be on too.',
        'It’s your turn. Start Data Transfer on your PS5 now.', 'It’s your turn. Save Garage is connecting to your PS5.',
        'Save Garage holds your turn for {0} more minutes.', 'You’re number {0} in line', 'Get your PS5 ready, you’re next.',
        'Turn it on and open Data Transfer, but wait for Save Garage before you start it.', 'Make sure it is on.',
        'GarlicSaves isn’t answering right now. Save Garage starts you as soon as it’s back, in your place.',
        'The line keeps Save Garage players from all asking GarlicSaves at once, so it doesn’t get swamped and everyone gets through sooner.',
        'Keep this page open. Your place is kept, even if you restart Save Garage within {0} minutes.',
        'Don’t wait, start now', 'Use the backup service now']


# 03-smart-line.md: four v1 texts were reworded (still translated, see KEYS); the page now says these
REWORDED = {'Save Garage holds your turn for {0} more minutes.',
            'Turn it on and open Data Transfer, but wait for Save Garage before you start it.',
            'GarlicSaves isn’t answering right now. Save Garage starts you as soon as it’s back, in your place.',
            'Keep this page open. Your place is kept, even if you restart Save Garage within {0} minutes.',
            'When GarlicSaves is overloaded or coming back from an outage, Save Garage players take turns instead of all asking at once, so it doesn’t get swamped and everyone gets through sooner. Only a ticket goes to savegarage.dev: no save, no key request, no account and no sign-in. If the line can’t be reached, Save Garage goes to GarlicSaves directly, as before.'}
SMART = json.loads((Path('/home/helm/projects/gta-6-save/dev_scratch/i18n/smartline_157/keys.json')).read_text('utf-8')) \
    if Path('/home/helm/projects/gta-6-save/dev_scratch/i18n/smartline_157/keys.json').exists() else []


# 02-research.md: the ETA range, the limit warning, slow keys and the line-not-answering note
RESEARCH = json.loads(Path('/home/helm/projects/gta-6-save/dev_scratch/i18n/research_157/keys.json').read_text('utf-8')) \
    if Path('/home/helm/projects/gta-6-save/dev_scratch/i18n/research_157/keys.json').exists() else []


class Page(unittest.TestCase):
    def test_the_page_says_each_line(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for k in [k for k in KEYS if k not in REWORDED] + SMART + [r.replace('{1}', '{0}') for r in RESEARCH]:
            if k.startswith(('Keep this page open', 'Your place is kept')):
                k = k.replace('{0}', '5')
            for part in k.split('{0}'):
                self.assertIn(part, js, k)
        for s in ("data-act=\"save-line\"", "data-act=\"line-skip\"", "'/api/line/settings'", "'/api/line/skip'",
                  "line_wait: 'Waiting in the Save Garage line'", '${lineBox(job)}'):
            self.assertIn(s, js)

    def test_translated_in_every_language(self):
        self.assertEqual((len(SMART), len(RESEARCH)), (36, 9))
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for k in KEYS + SMART + RESEARCH:
                self.assertIn(k, d, code)
                self.assertNotIn(EM, d[k], code)
                self.assertEqual((d[k].count('{0}'), d[k].count('{1}')), (k.count('{0}'), k.count('{1}')), (code, k))

    def test_no_em_dash(self):
        for p in ('engine/saveline.py', 'tests/test_saveline.py'):
            self.assertNotIn(EM, (ROOT / p).read_text(encoding='utf-8'), p)


import unittest.mock  # noqa: E402

if __name__ == '__main__':
    unittest.main()
