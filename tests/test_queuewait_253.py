# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #253, "No timeout for queue": while GarlicSaves is overloaded, Save Garage keeps its place in GarlicSaves' queue
instead of failing after a few seconds.

  * A decrypt, encrypt or re-sign job, and a set of transfer keys, is the same job, checked until it is done: never sent
    again, so it never goes to the back of the queue. A 429 is waited out (its Retry-After), a 503 to a status check is
    GarlicSaves busy, not down. A rate limit longer than the user lets Save Garage wait ends it at once.
  * The wait has a limit (config.json "queueWait", no limit by default from 1.61.0, 30 minutes before), with a clear error once it runs out,
    and Cancel stops it.
  * Refusals and a network that is really down still end it at once.
  * The fallbacks (the backup service, the pool, the user's own PS5) still step in as before.
  * A download whose PS5 gave up on slow keys tries again by itself, spaced out, until the limit.

GarlicSaves is faked in Garlic._curl's place and every wait is scaled down. Nothing goes to the network."""
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import garlic  # noqa: E402
from poc import dt_pair, dt_ppr_client  # noqa: E402
from test_failover import B_IMAGE, FakeBackup, FakeLocal, LOCAL  # noqa: E402

KEYS = {'key1': '11' * 16, 'key2': '22' * 16, 'nonce1': '33' * 4, 'nonce2': '44' * 4}
KEY_BYTES = bytes.fromhex(KEYS['key1'] + KEYS['key2'] + KEYS['nonce1'] + KEYS['nonce2'])
IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'G' * (0x2000 - 12)


def answer(obj, status=200, headers=None):
    h = {'content-type': 'application/json'}
    h.update(headers or {})
    return status, h, json.dumps(obj).encode()


class FakeGarlicSaves:
    """Stands in for curl. `posts`: what each request to make a job gets, in order ('ok', or an HTTP status such as 429
    with `retry` its Retry-After); then 'ok'. `checks`: what each status check gets, in order: a job status, an HTTP
    status (429, 503, 401), or 'silent' (no answer at all); after the list, `then`. A result is a ZIP of one save image
    for a save job, the four key values for a key job. Counts each kind of request and keeps when each check came."""

    def __init__(self, posts=(), checks=(), then='queued', retry=None):
        self.posts, self.checks, self.then, self.retry = list(posts), list(checks), then, retry
        self.made, self.sent, self.checked, self.results = 0, 0, [], 0
        self.lock = threading.Lock()

    def __call__(self, args, timeout=320, key=True, data=None, stall=None, floor=1, stop=None):
        url = next(a for a in reversed(args) if a.startswith('http'))
        with self.lock:
            if args[:2] == ['-X', 'POST']:
                self.sent += 1
                plan = self.posts.pop(0) if self.posts else 'ok'
                if plan != 'ok':
                    return answer({'error': 'no'}, plan, {'retry-after': str(self.retry)} if self.retry is not None else {})
                self.made += 1
                return answer({'job_id': 'job%d' % self.made, 'status': 'queued'}, 201)
            if url.endswith('/result'):
                self.results += 1
                if '-o' in args:            # a save job's result, downloaded to a file
                    with zipfile.ZipFile(args[args.index('-o') + 1], 'w') as z:
                        z.writestr('image', IMAGE)
                    return 200, {}, b''
                return answer(KEYS)
            self.checked.append(time.monotonic())
            plan = self.checks.pop(0) if self.checks else self.then
        if plan == 'silent':
            raise garlic.NetworkError('network: curl: (28) timed out')
        if isinstance(plan, int):
            return answer({'error': 'x'}, plan, {'retry-after': str(self.retry)} if plan == 429 and self.retry is not None else {})
        return answer({'status': plan})


def fast(g, wait=60):
    """A Garlic whose waits are short, waiting in the queue for `wait` seconds (0: off, None: no limit)."""
    g.queue_wait = wait
    g.CHECK_EVERY = ((None, 0.01),)
    g.RUNNING_EVERY = 0.01
    g.DOWN_WAITS = (0.01, 0.01, 0.01)
    g.HOLD_DOWN = (0.01, 0.02)
    g.POLL = 0.02
    g.TICK = 0.01
    return g


def new_garlic(wait=60, fake=None):
    g = fast(garlic.Garlic('https://garlic.invalid', 'k' * 32, ''), wait)
    g.stop = threading.Event()
    if fake is not None:
        g._curl = fake
    return g


# ---------------------------------------------------------------- save jobs (decrypt, encrypt, re-sign)
class SaveJobs(unittest.TestCase):
    def encrypt(self, g):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'workspace.zip'
            src.write_bytes(b'PK')
            out = Path(folder) / 'out.img'
            g.encrypt(str(src), 'aa' * 8, str(out))
            return out.read_bytes()

    def test_queued_many_times_then_done_is_one_job_and_no_resubmit(self):
        fake = FakeGarlicSaves(checks=['queued'] * 12 + ['running'], then='done')
        g = new_garlic(fake=fake)
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual((fake.sent, fake.made, fake.results), (1, 1, 1))     # one job, kept, never sent again
        self.assertGreaterEqual(len(fake.checked), 14)

    def test_the_wait_is_the_setting_not_the_old_twenty_minutes(self):
        fake = FakeGarlicSaves(then='queued')
        g = new_garlic(wait=0.4, fake=fake)
        g.SAVE_JOB_TIMEOUT = 0.05                    # the old budget, which no longer applies while waiting
        t0 = time.monotonic()
        with self.assertRaises(garlic.QueueWaitOver) as got:
            self.encrypt(g)
        self.assertGreaterEqual(time.monotonic() - t0, 0.4)
        self.assertIsInstance(got.exception, garlic.JobTimedOut)              # the backup may still take it
        self.assertIn("GarlicSaves' queue", str(got.exception))
        self.assertEqual(fake.made, 1)
        self.assertEqual(app.decrypt_error(got.exception)['code'], 'garlic_queue_cap')

    def test_off_is_exactly_as_before(self):
        fake = FakeGarlicSaves(then='queued')
        g = new_garlic(wait=0, fake=fake)
        g.SAVE_JOB_TIMEOUT = 0.2
        with self.assertRaises(garlic.JobTimedOut) as got:
            self.encrypt(g)
        self.assertNotIsInstance(got.exception, garlic.QueueWaitOver)
        fake = FakeGarlicSaves(checks=[429], then='done', retry=1)
        with self.assertRaises(garlic.RateLimited):                           # a 429 ends it, as before
            self.encrypt(new_garlic(wait=0, fake=fake))
        fake = FakeGarlicSaves(checks=[503] * 5, then='done')
        with self.assertRaises(garlic.Unavailable):                           # four 5xx end it, as before
            self.encrypt(new_garlic(wait=0, fake=fake))

    def test_a_429_to_a_status_check_honours_retry_after_and_keeps_the_job(self):
        fake = FakeGarlicSaves(checks=['queued', 429, 'queued'], then='done', retry=1)
        g = new_garlic(fake=fake)
        trouble = []
        self.assertEqual(g._job({'operation': 'encrypt'}, __file__, 'x', None, None, None, trouble.append), 'job1')
        gap = fake.checked[2] - fake.checked[1]
        self.assertGreaterEqual(gap, 0.95)                                    # nothing asked during the Retry-After
        self.assertEqual((fake.sent, fake.made), (1, 1))
        self.assertGreater(g.limited_until, 0)                                # recorded, so nothing new went out meanwhile
        self.assertIsInstance(trouble[0], garlic.RateLimited)                 # the backup may step in meanwhile

    def test_a_429_to_sending_the_save_is_waited_out_and_makes_one_job(self):
        fake = FakeGarlicSaves(posts=[429], then='done', retry=1)
        g = new_garlic(fake=fake)
        seen = []
        t0 = time.monotonic()
        self.assertEqual(g._job({'operation': 'encrypt'}, __file__, 'x', None, None, seen.append, None), 'job1')
        self.assertGreaterEqual(time.monotonic() - t0, 0.95)
        self.assertEqual((fake.sent, fake.made), (2, 1))                      # the 429 made no job
        self.assertIn('limited', [x['status'] for x in seen])                 # the page can say GarlicSaves asked to slow down

    def test_a_rate_limit_longer_than_the_setting_ends_it_at_once(self):
        fake = FakeGarlicSaves(posts=[429], retry=3600)
        g = new_garlic(wait=60, fake=fake)
        t0 = time.monotonic()
        with self.assertRaises(garlic.RateLimited):
            g._job({'operation': 'encrypt'}, __file__, 'x', None, None, None, None)
        self.assertLess(time.monotonic() - t0, 1)
        fake = FakeGarlicSaves()
        g = new_garlic(wait=60, fake=fake)
        g._note_limit(3600)                                                   # announced earlier (kept across a restart)
        with self.assertRaises(garlic.RateLimited):
            g._job({'operation': 'encrypt'}, __file__, 'x', None, None, None, None)
        self.assertEqual(fake.sent, 0)                                        # nothing goes out

    def test_a_503_while_queued_is_busy_not_down(self):
        fake = FakeGarlicSaves(checks=['queued'] + [503] * 6, then='done')
        g = new_garlic(fake=fake)
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual(fake.made, 1)

    def test_a_network_that_is_really_down_still_fails_fast(self):
        fake = FakeGarlicSaves(then='silent')
        g = new_garlic(fake=fake)
        t0 = time.monotonic()
        with self.assertRaises(garlic.NetworkError):
            self.encrypt(g)
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(len(fake.checked), garlic.DOWN_TRIES)

    def test_a_refusal_still_fails_fast(self):
        fake = FakeGarlicSaves(checks=['queued', 401], then='done')
        g = new_garlic(fake=fake)
        with self.assertRaises(garlic.KeyDisabled):
            self.encrypt(g)
        fake = FakeGarlicSaves(posts=[400])
        with self.assertRaises(garlic.BadRequest):                            # an invalid save: refused at once
            self.encrypt(new_garlic(fake=fake))
        self.assertEqual(fake.sent, 1)

    def test_cancel_stops_the_wait_cleanly(self):
        fake = FakeGarlicSaves(then='queued')
        g = new_garlic(wait=None, fake=fake)                                  # no limit: only Cancel ends it
        threading.Timer(0.3, g.stop.set).start()
        t0 = time.monotonic()
        with self.assertRaises(garlic.Cancelled):
            self.encrypt(g)
        self.assertLess(time.monotonic() - t0, 1.5)
        n = len(fake.checked)
        time.sleep(0.2)
        self.assertEqual(len(fake.checked), n)                                # nothing is asked after the Cancel
        self.assertEqual((fake.made, fake.results), (1, 0))

    def test_the_backup_still_steps_in_while_garlicsaves_is_waited_on(self):
        fake = FakeGarlicSaves(then='queued')
        g = new_garlic(wait=None, fake=fake)
        backup = FakeBackup(delay=0.05, state='idle')
        router = garlic.FailoverGarlic(g, backup)
        router.HEDGE_AFTER, router.TICK = 0.2, 0.005
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'out'
            self.assertEqual(router.encrypt('ws.zip', 'account', str(out)), str(out))
            self.assertEqual(out.read_bytes(), B_IMAGE)
        self.assertEqual(backup.calls[0][0], 'encrypt')
        self.assertEqual(fake.made, 1)


# ---------------------------------------------------------------- transfer keys (ppr_derive)
class Keys(unittest.TestCase):
    def derive(self, fake, wait=60, **kw):
        g = new_garlic(wait=wait, fake=fake)
        g.DERIVE_LIMIT = 0.3                         # the old limit, which no longer applies while waiting
        g.ANSWER, g.RESEND_AFTER = 0.2, 0.02
        seen = []
        try:
            out = g.derive('00' * 16, '11' * 16, on_status=lambda n, s, r: seen.append(s), **kw)
        except garlic.GarlicError as e:
            out = e
        return out, g, seen

    def test_a_queued_key_job_is_held_past_the_old_limit_and_never_sent_again(self):
        fake = FakeGarlicSaves(checks=['queued'] * 40 + ['running'], then='done')
        out, g, seen = self.derive(fake)
        self.assertEqual(out, KEY_BYTES)
        self.assertEqual((fake.sent, fake.made), (1, 1))
        self.assertIn('queued', seen)

    def test_off_gives_up_at_the_old_limit(self):
        fake = FakeGarlicSaves(then='queued')
        out, g, seen = self.derive(fake, wait=0)
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertEqual(fake.made, 1)

    def test_it_stops_asking_when_nobody_waits_any_more(self):
        fake = FakeGarlicSaves(then='queued')
        gone = time.monotonic() + 0.3
        out, g, seen = self.derive(fake, wait=None, wanted=lambda: time.monotonic() < gone)
        self.assertIsInstance(out, garlic.GarlicError)
        n = len(fake.checked)
        time.sleep(0.15)
        self.assertEqual(len(fake.checked), n)

    def test_a_429_to_a_check_is_waited_out_on_the_same_job(self):
        fake = FakeGarlicSaves(checks=['queued', 429, 'queued'], then='done', retry=1)
        out, g, seen = self.derive(fake)
        self.assertEqual(out, KEY_BYTES)
        self.assertGreaterEqual(fake.checked[2] - fake.checked[1], 0.95)
        self.assertEqual((fake.sent, fake.made), (1, 1))

    def test_a_429_to_the_request_is_waited_out_and_makes_one_job(self):
        fake = FakeGarlicSaves(posts=[429], then='done', retry=1)
        t0 = time.monotonic()
        out, g, seen = self.derive(fake)
        self.assertEqual(out, KEY_BYTES)
        self.assertGreaterEqual(time.monotonic() - t0, 0.95)
        self.assertEqual((fake.sent, fake.made), (2, 1))
        self.assertIn('rate_limited', seen)

    def test_a_refusal_still_ends_it_at_once(self):
        fake = FakeGarlicSaves(posts=[401])
        t0 = time.monotonic()
        out, g, seen = self.derive(fake)
        self.assertIsInstance(out, garlic.KeyDisabled)
        self.assertLess(time.monotonic() - t0, 1)

    def test_a_network_that_is_down_still_ends_it(self):
        fake = FakeGarlicSaves(checks=['queued'], then='silent')
        g = new_garlic(wait=None, fake=fake)
        g.HOLD_SILENT, g.RETRY_AFTER = 0.3, 0.05
        t0 = time.monotonic()
        with self.assertRaises(garlic.GarlicError):
            g.derive('00' * 16, '11' * 16)
        self.assertLess(time.monotonic() - t0, 2)


class Relay(unittest.TestCase):
    """The key relay (garlic.OracleRelay) while waiting in the queue: the fallback still steps in, GarlicSaves' job is no
    longer cut at FAILOVER_PRIMARY_WAIT, and a rate limit holds a request until it is over."""

    def ask(self, r, timeout=10):
        c = socket.create_connection(('127.0.0.1', r.port), timeout=timeout)
        c.sendall(b'\0' * 32)
        out = b''
        while len(out) < 40:
            b = c.recv(40 - len(out))
            if not b:
                break
            out += b
        c.close()
        return out

    def test_the_fallback_still_steps_in_beside_a_queued_garlicsaves(self):
        fake = FakeGarlicSaves(then='queued')
        g = new_garlic(wait=None, fake=fake)
        local = FakeLocal()
        r = garlic.OracleRelay(g, wait=120, local=local)
        r.KEY_HEDGE_AFTER = 0.2
        self.assertEqual(self.ask(r), LOCAL)
        self.assertEqual(local.calls, 1)
        self.assertEqual(fake.made, 1)

    def test_garlicsaves_is_still_waited_on_when_the_fallback_fails(self):
        class Failing:
            SERVICE = 'the Save Garage relay'

            def derive(self, c, s, wanted=None):
                raise garlic.GarlicError('busy too')
        fake = FakeGarlicSaves(checks=['queued'] * 30, then='done')     # well past FAILOVER_PRIMARY_WAIT below
        g = new_garlic(wait=None, fake=fake)
        r = garlic.OracleRelay(g, wait=120, local=Failing())
        r.KEY_HEDGE_AFTER, r.FAILOVER_PRIMARY_WAIT = 0.05, 0.1
        self.assertEqual(self.ask(r), KEY_BYTES)
        self.assertEqual(fake.made, 1)

    def test_a_rate_limit_holds_the_request_then_sends_it_once(self):
        fake = FakeGarlicSaves(then='done')
        g = new_garlic(wait=60, fake=fake)
        g._note_limit(1)
        r = garlic.OracleRelay(g, wait=120)
        t0 = time.monotonic()
        self.assertEqual(self.ask(r), KEY_BYTES)
        self.assertGreaterEqual(time.monotonic() - t0, 0.9)
        self.assertEqual((fake.sent, fake.made), (1, 1))
        g = new_garlic(wait=0, fake=FakeGarlicSaves(then='done'))            # off: refused at once, as before
        g._note_limit(60)
        self.assertEqual(self.ask(garlic.OracleRelay(g, wait=30)), b'')

    def test_the_page_sees_a_waiting_derivation(self):
        fake = FakeGarlicSaves(then='queued')
        g = new_garlic(wait=None, fake=fake)
        r = garlic.OracleRelay(g, wait=120)
        t0 = time.monotonic()
        c = socket.create_connection(('127.0.0.1', r.port), timeout=5)
        c.sendall(b'\0' * 32)
        try:
            deadline = time.monotonic() + 3
            live = None
            while time.monotonic() < deadline and not live:
                time.sleep(0.05)
                live = r.live(t0)
            self.assertEqual(live['status'], 'queued')
            self.assertGreaterEqual(live['started'], t0)
        finally:
            c.close()


# ---------------------------------------------------------------- the transfer code (vendor/poc)
class TransferCode(unittest.TestCase):
    def test_the_oracle_wait_comes_from_the_environment(self):
        with patch.dict(os.environ, {'DT_ORACLE_WAIT': '120'}):
            self.assertEqual(dt_ppr_client.oracle_wait(), 120)
        with patch.dict(os.environ, {'DT_ORACLE_WAIT': '5'}):
            self.assertEqual(dt_ppr_client.oracle_wait(), 30)                 # never less than before
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('DT_ORACLE_WAIT', None)
            self.assertEqual(dt_ppr_client.oracle_wait(), 30)

    def test_a_ps5_that_closes_ends_the_key_wait_at_once(self):
        oracle, oracle_far = socket.socketpair()
        ps5_near, ps5 = socket.socketpair()
        threading.Timer(0.2, ps5.close).start()
        t0 = time.monotonic()
        with self.assertRaises(dt_ppr_client.KeysAbandoned) as got:
            dt_ppr_client.recv_keys(oracle, time.monotonic() + 30, peer=ps5_near)
        self.assertLess(time.monotonic() - t0, 2)
        err = '%s: %s' % (type(got.exception).__name__, got.exception)
        self.assertEqual(app.download_error(err, 'connecting', ['late']), 'key_timeout')
        for s in (oracle, oracle_far, ps5_near):
            s.close()

    def test_keys_that_come_while_the_ps5_waits_are_used(self):
        oracle, oracle_far = socket.socketpair()
        ps5_near, ps5 = socket.socketpair()
        threading.Timer(0.2, lambda: oracle_far.sendall(KEY_BYTES)).start()
        self.assertEqual(dt_ppr_client.recv_keys(oracle, time.monotonic() + 5, peer=ps5_near), KEY_BYTES)
        for s in (oracle, oracle_far, ps5_near, ps5):
            s.close()


def free_port(kind):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Pairing(unittest.TestCase):
    """vendor/poc/dt_pair.py keyRetry: a PS5 that gives up while its keys are slow doesn't end the pairing."""

    def run_pair(self, key_retry):
        tcp = free_port(socket.SOCK_STREAM)
        oracle = socket.socket()
        oracle.bind(('127.0.0.1', 0))
        oracle.listen(4)

        def slow_oracle():                     # keys after 0.4 s, by then the PS5 is gone
            while True:
                try:
                    c, _ = oracle.accept()
                except OSError:
                    return
                c.recv(32)
                time.sleep(0.4)
                try:
                    c.sendall(b'\1' * 40)
                except OSError:
                    pass
                c.close()
        threading.Thread(target=slow_oracle, daemon=True).start()

        def ps5():
            time.sleep(0.3)
            with socket.create_connection(('127.0.0.1', tcp), timeout=3) as s:
                s.recv(64)
                s.sendall(b'\2' * 64)
                time.sleep(0.1)                # then gives up on its keys
        threading.Thread(target=ps5, daemon=True).start()
        with tempfile.TemporaryDirectory() as folder:
            opts = {'ps5Ip': '127.0.0.1', 'hostId': 'AABBCCDDEEFF', 'systemVersion': '14400005', 'oracleHost': '127.0.0.1',
                    'oraclePort': oracle.getsockname()[1], 'prefixPath': str(Path(folder) / 'prefix'), 'duration': 1.5}
            if key_retry:
                opts['keyRetry'] = key_retry
            out = io.StringIO()
            t0 = time.monotonic()
            with redirect_stdout(out), patch.object(dt_pair, 'KEY_SLOW', 0.2), patch.object(dt_pair, 'KEY_RETRY_WINDOW', 1.0):
                try:
                    dt_pair.pair(opts, discovery_port=free_port(socket.SOCK_DGRAM), command_port=tcp, bind_ip='127.0.0.1')
                    error = None
                except Exception as e:          # noqa: BLE001 - the error is what is checked
                    error = e
            took = time.monotonic() - t0
        oracle.close()
        return error, [json.loads(x) for x in out.getvalue().splitlines()], took

    def test_without_key_retry_it_ends_as_before(self):
        error, events, took = self.run_pair(0)
        self.assertIsInstance(error, (EOFError, OSError))
        self.assertNotIn('keywait', [e['type'] for e in events])
        self.assertLess(took, 1.4)

    def test_with_key_retry_it_keeps_listening(self):
        error, events, took = self.run_pair(30)
        self.assertIn('keywait', [e['type'] for e in events])
        self.assertIsInstance(error, TimeoutError)                            # the PS5 never came back here
        self.assertTrue(str(error).startswith('pairing timed out before the PS5 request arrived'))


# ---------------------------------------------------------------- the app: the setting, downloads, the page
class Derivation:
    """What job_download reads of a derivation that gave the transfer code no keys in time."""

    def __init__(self, why='no_worker'):
        self.why = why

    def late(self, wait):
        return True

    def report_unanswered(self):
        return None

    def reason(self, wait=None):
        return self.why

    def summary(self, wait=None):
        return 'Key service: no worker free after 120 s (1 request queued)'

    def limit_left(self, default):
        return 3600


class Download(unittest.TestCase):
    def run_job(self, wait, err='TimeoutError: timed out', why='no_worker', cancel_after=None):
        tries, stages = [], []

        def tried(opts):
            tries.append(opts)
            if cancel_after and len(tries) == cancel_after:
                threading.Timer(0.05, app.CANCEL.set).start()
            return {'entries': [], 'users': [], 'nosave': False, 'err': err, 'files': 0, 'chosen': None, 'stage': 'connecting'}

        class Keys:
            port = 9

            class derivations:
                @staticmethod
                def since(t0):
                    return [Derivation(why)]
        real_stage = app.stage
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': {'host': '192.168.1.5', 'hostId': 'AABBCCDDEEFF', 'firmware': '14400005'},
                                       'paired': True}), \
                patch.dict(app.JOB), patch.object(app.G, 'queue_wait', wait), \
                patch.object(app.G, 'reachable', return_value=True), patch.object(app, 'relay', return_value=Keys), \
                patch.object(app, 'download_try', side_effect=tried), patch.object(app, 'QUEUE_RETRY_WAITS', (0.05, 0.1)), \
                patch.object(app, 'KEY_RETRY_WAIT', 0.05), \
                patch.object(app, 'stage', side_effect=lambda s, **kw: (stages.append(s), real_stage(s, **kw))):
            app.CANCEL.clear()
            try:
                with self.assertRaises(app.Fail) as got:
                    app.job_download()
            finally:
                app.CANCEL.clear()
        return got.exception, len(tries), stages

    def test_it_keeps_trying_until_the_limit_then_says_so(self):
        fail, n, stages = self.run_job(wait=0.6)
        self.assertEqual(fail.code, 'key_queue_cap')
        self.assertIn("GarlicSaves' queue", fail.detail)
        self.assertGreater(n, 3)
        self.assertIn('key_queue_wait', stages)

    def test_off_is_one_more_try_as_before(self):
        fail, n, stages = self.run_job(wait=0)
        self.assertEqual((fail.code, n), ('key_timeout', 2))
        self.assertNotIn('key_queue_wait', stages)

    def test_cancel_stops_it(self):
        fail, n, stages = self.run_job(wait=None, cancel_after=2)
        self.assertEqual(fail.code, 'cancelled')
        self.assertEqual(n, 2)

    def test_a_rate_limit_longer_than_the_setting_ends_it_at_once(self):
        fail, n, stages = self.run_job(wait=600, why='rate_limited')
        self.assertEqual((fail.code, n), ('key_queue_cap', 1))

    def test_a_real_error_is_not_retried(self):
        fail, n, stages = self.run_job(wait=600, err='RuntimeError: client rejected Data Transfer with result 0x11 (AUTH_NO_ACCOUNT).')
        self.assertEqual((fail.code, n), ('console_rejected', 1))


class Setting(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for p in (patch.object(app, 'DATA', Path(folder.name)), patch.object(app.G, 'queue_wait', app.G.queue_wait),
                  patch.dict(app.CFG, {}, clear=False)):
            p.start()
            self.addCleanup(p.stop)
        app.CFG.pop(app.QUEUE_SETTING, None)
        self.config = Path(folder.name) / 'config.json'

    def test_on_by_default_with_no_limit(self):                              # nolimit-161: it was 30 minutes
        self.assertEqual(app.queue_state(), {'on': True, 'minutes': None, 'default': None})
        app.apply_queue_wait()
        self.assertIsNone(app.G.queue_wait)
        self.assertTrue(app.G.holds())
        self.assertEqual(app.G.hold_limit(), float('inf'))

    def test_an_untouched_old_default_now_waits_with_no_limit(self):
        # before 1.61.0 the 30-minute default (and a 30 picked) left queueWait out of config.json
        self.config.write_text(json.dumps({'autoUpdate': True}))
        app.CFG.update(json.loads(self.config.read_text()))
        self.assertIsNone(app.queue_wait_minutes())
        app.apply_queue_wait()
        self.assertIsNone(app.G.queue_wait)

    def test_an_explicit_choice_is_kept(self):
        for m in (10, 30, 60, 120, 0):
            app.CFG[app.QUEUE_SETTING] = m                                     # a config.json written by a choice
            self.assertEqual(app.queue_wait_minutes(), m)
            self.assertEqual(app.set_queue_wait({'minutes': m})['minutes'], m)
            self.assertEqual(json.loads(self.config.read_text())['queueWait'], m)   # written, 30 too: the mark of a choice
        app.set_queue_wait({'minutes': None})                                  # no limit picked: written as null
        self.assertIn('queueWait', json.loads(self.config.read_text()))
        self.assertIsNone(json.loads(self.config.read_text())['queueWait'])
        app.set_queue_wait({'minutes': 30})
        app.CFG.clear(); app.CFG.update(json.loads(self.config.read_text()))   # as at the next start
        self.assertEqual(app.queue_wait_minutes(), 30)
        self.assertEqual(app.queue_state(), {'on': True, 'minutes': 30, 'default': None})

    def test_the_page_turns_it_on_with_the_engine_default(self):
        js = (Path(app.__file__).resolve().parent.parent / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("(b.checked ? ('default' in q ? q.default : null) : 0)", js)   # not 30 when it is turned back on
        self.assertIn("[null, 'No limit']]", js)                                      # the choices are unchanged
        self.assertIn("[[10, '10 minutes'], [30, '30 minutes'], [60, '1 hour'], [120, '2 hours'],", js)

    def test_changes_are_saved_and_used_at_once(self):
        self.assertEqual(app.set_queue_wait({'minutes': 120})['minutes'], 120)
        self.assertEqual(json.loads(self.config.read_text())['queueWait'], 120)
        self.assertEqual(app.G.queue_wait, 7200)
        self.assertEqual(app.set_queue_wait({'minutes': None}), {'on': True, 'minutes': None, 'default': None})
        self.assertIsNone(app.G.queue_wait)
        self.assertEqual(app.G.hold_limit(), float('inf'))
        self.assertEqual(app.set_queue_wait({'minutes': 0})['on'], False)
        self.assertFalse(app.G.holds())
        self.assertEqual(app.key_wait(), app.KEY_WAIT)
        self.assertEqual(app.oracle_env(), {})                               # the transfer code waits as before
        app.set_queue_wait({'minutes': 30})                                   # kept, though it was the default before 1.61.0
        self.assertEqual(json.loads(self.config.read_text())['queueWait'], 30)
        self.assertEqual(app.oracle_env(), {'DT_ORACLE_WAIT': str(app.KEY_HOLD)})

    def test_bad_values_are_refused(self):
        for body in ({}, {'minutes': -1}, {'minutes': 'ten'}, {'minutes': True}, {'minutes': 99999}, {'minutes': 2.5}):
            with self.assertRaises(ValueError, msg=body):
                app.set_queue_wait(body)

    def test_a_bad_value_in_config_reads_as_the_default(self):
        app.CFG[app.QUEUE_SETTING] = 'forever'
        self.assertIsNone(app.queue_wait_minutes())


class PageState(unittest.TestCase):
    def test_between_tries_the_page_says_it_is_waiting_in_the_queue(self):
        now = time.monotonic()
        job = {'status': 'running', 'kind': 'download', 'stage': 'key_queue_wait', 'wait': 12, 'startedMono': now - 200,
               'queueWait': {'since': now - 190, 'tries': 3}}
        with patch.object(app.G, 'queue_wait', 1800), patch.dict(app.RELAY, {'r': None}):
            q = app.job_queue(job)
        self.assertEqual((q['status'], q['retryIn'], q['tries'], q['limit']), ('retry', 12, 3, None))   # the default, no limit (nolimit-161)
        self.assertGreaterEqual(q['waited'], 190)

    def test_nothing_while_off_or_not_waiting(self):
        job = {'status': 'running', 'kind': 'download', 'stage': 'key_queue_wait', 'startedMono': time.monotonic()}
        with patch.object(app.G, 'queue_wait', 0), patch.dict(app.RELAY, {'r': None}):
            self.assertIsNone(app.job_queue(job))
        with patch.object(app.G, 'queue_wait', 1800), patch.dict(app.RELAY, {'r': None}):
            self.assertIsNone(app.job_queue(dict(job, stage='connecting')))
            self.assertIsNone(app.job_queue(dict(job, stage='downloading')))

    def test_the_public_state_has_the_setting_and_no_private_times(self):
        st = app.public_state()
        self.assertIn('queueWait', st)
        self.assertNotIn('startedMono', st['job'])
        self.assertNotIn('queueWait', st['job'])


# ---------------------------------------------------------------- the page's words, in every language
UI = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
STRINGS = ['Waiting in the GarlicSaves queue', 'Select Save Garage Pairing on the PS5 again', 'GarlicSaves didn’t get to you in time',
           'Try again later, when GarlicSaves is less busy.', 'Or let Save Garage wait longer: Sign in step, Advanced options.',
           'GarlicSaves asked Save Garage to slow down, so it waits before asking again.',
           'Save Garage is pausing its requests for a moment, so it doesn’t add to the queue.',
           'A GarlicSaves console has your request now.', 'The PS5 stopped waiting, so Save Garage asks again by itself.',
           'On the PS5, select Save Garage Pairing again. Save Garage keeps listening.', 'Asking again in {0} s',
           'Waited {0} min {1} s', 'Waited {0} s', 'GarlicSaves is overloaded right now. This isn’t your PS5 or your network.',
           'Keep this page open. Save Garage keeps your place and carries on by itself.',
           'Save Garage stops waiting after {0} minutes.', 'Save Garage keeps waiting until you cancel.',
           'You can change this on the Sign in step, under Advanced options.',
           'GarlicSaves asked Save Garage to slow down, so it waits its turn', 'Wait in the GarlicSaves queue when it is busy',
           'When GarlicSaves is overloaded, Save Garage keeps your place in its queue and carries on by itself, instead of '
           'stopping after a few seconds. Leave the page open while it waits. Cancel stops it at any time.',
           'Stop waiting after', '{0} minutes', '{0} hour', '{0} hours', 'No limit',
           'GarlicSaves is overloaded right now. This isn’t your PS5 or your network. Keep this page open. Save Garage keeps your '
           'place and carries on by itself.',
           'Save Garage waited in the GarlicSaves queue for as long as you let it, and GarlicSaves still didn’t get to it. '
           'GarlicSaves is overloaded. Nothing is wrong with your PS5 or your network.']
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']


class Words(unittest.TestCase):
    def test_every_new_text_in_every_language_without_an_em_dash(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for t in STRINGS:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('—', d[t], (code, t))
        for t in STRINGS:
            self.assertNotIn('—', t)

    def test_the_page_has_the_waiting_state_cancel_and_the_setting(self):
        for needle in ("const queueBox = job =>", "${queueBox(job)}", "job.queue || [", "data-act=\"queue-wait\"",
                       "data-act=\"queue-cap\"", "api('/api/queue/settings', {minutes})", "key_queue_cap: {tone: 'warn'",
                       "garlic_queue_cap: {tone: 'warn'", "queueWaitSetting(st) + lineToggle(st) + backupToggle(st)"):
            self.assertIn(needle, UI)


if __name__ == '__main__':
    unittest.main()
