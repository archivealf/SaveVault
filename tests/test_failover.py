"""Key failover (private, 1.38.0): OracleRelay(local=...) serves transfer keys from GarlicSaves when it is healthy and
from the local worker when GarlicSaves is rate limited, busy or too slow. Nothing goes to a network: a fake GarlicSaves
(Garlic.derive stubbed) and a fake local worker stand in."""
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic
import localworker
import xboxsave
import os
import tempfile
import zipfile

LOCAL = b'L' * 40
REMOTE = b'R' * 40


class FakeLocal:
    def __init__(self):
        self.calls = 0

    def derive(self, c, s, wanted=None):
        self.calls += 1
        return LOCAL


class Relay:
    """An OracleRelay wrapping a real Garlic whose derive/limited/health we drive."""
    def __init__(self, **g):
        self.gar = garlic.Garlic('https://x', 'k' * 32, '')
        self.behave = g
        self.local = FakeLocal()
        self.r = garlic.OracleRelay(self.gar, wait=30, local=self.local)

    def ask(self):
        c = socket.create_connection(('127.0.0.1', self.r.port), timeout=5)
        c.sendall(b'\0' * 32)
        out = b''
        while len(out) < 40:
            b = c.recv(40 - len(out))
            if not b:
                break
            out += b
        c.close()
        return out


class Failover(unittest.TestCase):
    def relay(self):
        return Relay()

    def test_healthy_uses_garlicsaves(self):
        R = self.relay()
        with patch.object(R.gar, 'derive', return_value=REMOTE):
            self.assertEqual(R.ask(), REMOTE)
        self.assertEqual(R.local.calls, 0)

    def test_rate_limited_uses_the_local_worker(self):
        R = self.relay()
        R.gar.limited_until = time.monotonic() + 3600
        with patch.object(R.gar, 'derive', side_effect=AssertionError('must not ask GarlicSaves while limited')):
            self.assertEqual(R.ask(), LOCAL)
        self.assertEqual((R.local.calls, R.r.local_keys), (1, 1))

    def test_a_failed_attempt_falls_over_and_the_next_goes_local_first(self):
        R = self.relay()
        with patch.object(R.gar, 'derive', side_effect=garlic.GarlicError('derive failed: timeout')):
            self.assertEqual(R.ask(), LOCAL)                 # first: GarlicSaves fails, local serves
        self.assertEqual(R.gar.health.state()['state'], 'busy')
        with patch.object(R.gar, 'derive', side_effect=AssertionError('next should go local first')):
            self.assertEqual(R.ask(), LOCAL)                 # second: health busy, straight to local
        self.assertEqual(R.local.calls, 2)

    def test_a_refusal_also_falls_over(self):
        R = self.relay()
        with patch.object(R.gar, 'derive', side_effect=garlic.RateLimited(429, 3600)):
            self.assertEqual(R.ask(), LOCAL)
        self.assertEqual(R.local.calls, 1)

    def test_without_a_local_worker_nothing_changes(self):
        gar = garlic.Garlic('https://x', 'k' * 32, '')
        r = garlic.OracleRelay(gar, wait=30)                 # no local
        with patch.object(gar, 'derive', return_value=REMOTE):
            c = socket.create_connection(('127.0.0.1', r.port), timeout=5)
            c.sendall(b'\0' * 32)
            out = b''
            while len(out) < 40:
                b = c.recv(40 - len(out))
                if not b:
                    break
                out += b
            c.close()
        self.assertEqual(out, REMOTE)


class Recorder:
    """Stands in for GarlicSaves or a worker: each op returns a tag, or raises what it was told to."""

    def __init__(self, tag, raise_on=None):
        self.tag, self.raise_on, self.calls = tag, raise_on or {}, []

    def _do(self, op, a, k):
        self.calls.append((op, a, k))
        if op in self.raise_on:
            raise self.raise_on[op]
        return '%s:%s' % (self.tag, op)

    def decrypt(self, *a, **k):
        return self._do('decrypt', a, k)

    def encrypt(self, *a, **k):
        return self._do('encrypt', a, k)

    def resign(self, *a, **k):
        return self._do('resign', a, k)

    def reachable(self):
        return True

    greeting = 'hello'                                    # a passthrough attribute


class FailoverRouting(unittest.TestCase):
    def test_primary_used_when_it_works(self):
        g, w = Recorder('G'), Recorder('W')
        f = garlic.FailoverGarlic(g, w)
        self.assertEqual(f.decrypt('img', 'out'), 'G:decrypt')
        self.assertEqual(w.calls, [])                     # the worker was never touched
        self.assertEqual(f.failovers, {'decrypt': 0, 'encrypt': 0, 'resign': 0})

    def test_fails_over_on_busy_down_or_unreachable(self):
        for err in (garlic.RateLimited(429, 30), garlic.Unavailable(503), garlic.NetworkError('none')):
            g = Recorder('G', {'decrypt': err})
            w = Recorder('W')
            f = garlic.FailoverGarlic(g, w)
            self.assertEqual(f.decrypt('img', 'out', on_status=None), 'W:decrypt')
            self.assertEqual(len(w.calls), 1)
            self.assertEqual(f.failovers['decrypt'], 1)

    def test_bad_save_errors_never_fail_over(self):
        for err in (garlic.BadRequest(400),):
            g = Recorder('G', {'encrypt': err})
            w = Recorder('W')
            f = garlic.FailoverGarlic(g, w)
            with self.assertRaises(type(err)):
                f.encrypt('ws', 'acct', 'out')
            self.assertEqual(w.calls, [])                 # a bad save is not retried on the worker
            self.assertEqual(f.failovers['encrypt'], 0)

    # keydis-161 (14 Dec 2026): GarlicSaves refused a player's key for encrypting (HTTP 403) and signing in again didn't
    # help; the backup doesn't use that key, so it does the job
    def test_a_refused_key_fails_over_for_every_op(self):
        args = {'decrypt': ('img', 'out'), 'encrypt': ('ws', 'acct', 'out'), 'resign': ('img', 'acct', 'out')}
        for op, status in (('decrypt', 401), ('encrypt', 403), ('resign', 403)):
            with self.subTest(op=op):
                seen = []
                g, w = Recorder('G', {op: garlic.KeyDisabled(status)}), Recorder('W')
                f = garlic.FailoverGarlic(g, w, notify=lambda *n: seen.append(n))
                self.assertEqual(getattr(f, op)(*args[op]), 'W:%s' % op)
                self.assertEqual(f.failovers[op], 1)
                self.assertEqual([n[1] for n in seen], ['start', 'done'])
                self.assertIsInstance(seen[0][2], garlic.KeyDisabled)

    def test_a_refused_key_with_the_backup_off_or_failing_ends_as_before(self):
        g, w = Recorder('G', {'encrypt': garlic.KeyDisabled(403)}), Recorder('W')
        f = garlic.FailoverGarlic(g, w, allowed=lambda: False)
        with self.assertRaises(garlic.KeyDisabled):
            f.encrypt('ws', 'acct', 'out')
        self.assertEqual(w.calls, [])
        w = Recorder('W', {'encrypt': garlic.Unavailable(503)})
        f = garlic.FailoverGarlic(g, w)
        with self.assertRaises(garlic.KeyDisabled):    # GarlicSaves' refusal names the trouble (garlic_key_disabled)
            f.encrypt('ws', 'acct', 'out')
        self.assertEqual(len(w.calls), 1)

    def test_no_fallback_reraises(self):
        g = Recorder('G', {'resign': garlic.Unavailable(503)})
        f = garlic.FailoverGarlic(g, None)
        with self.assertRaises(garlic.Unavailable):
            f.resign('img', 'acct', 'out')

    def test_other_attributes_pass_through_to_primary(self):
        f = garlic.FailoverGarlic(Recorder('G'), Recorder('W'))
        self.assertEqual(f.greeting, 'hello')
        self.assertTrue(f.reachable())

    def test_args_and_kwargs_reach_the_fallback_unchanged(self):
        g = Recorder('G', {'decrypt': garlic.NetworkError('none')})
        w = Recorder('W')
        garlic.FailoverGarlic(g, w).decrypt('image', 'outdir', on_status='cb')
        self.assertEqual(w.calls, [('decrypt', ('image', 'outdir'), {'on_status': 'cb'})])


K = 100.0          # the race's waits are scaled: one second of the real job is 10 ms here


class FakeBackup:
    """The fallback for the race tests: writes its own image (or folder) to the path it is given, after `delay` real
    seconds, or raises what it is told to. status: what it says of itself (None: it can't say)."""
    BUSY_TRIES = 4
    STOPPABLE = True

    def __init__(self, delay=0.0, raise_on=None, state=None):
        self.delay, self.raise_on, self.state = delay, raise_on or {}, state
        self.calls, self.stops, self.active, self.most = [], [], 0, 0
        self.lock = threading.Lock()

    def status(self):
        return self.state or 'unknown'

    def _do(self, op, out, kw, write):
        with self.lock:
            self.calls.append((op, kw.get('busy_tries')))
            self.active += 1
            self.most = max(self.most, self.active)
        stop = kw.get('stop')
        self.stops.append(stop)
        try:
            if stop is not None and stop.wait(self.delay) or stop is None and time.sleep(self.delay):
                raise garlic.Cancelled()
            err = self.raise_on.get(op)
            if err is not None:
                raise err() if callable(err) and isinstance(err, type) else err
            return write(out)
        finally:
            with self.lock:
                self.active -= 1

    def encrypt(self, ws, account, out, on_status=None, **kw):
        return self._do('encrypt', out, kw, lambda p: Path(p).write_bytes(B_IMAGE) and p)

    def resign(self, image, account, out, on_status=None, **kw):
        return self._do('resign', out, kw, lambda p: Path(p).write_bytes(B_IMAGE) and p)

    def decrypt(self, image, out_dir, on_status=None, **kw):
        def write(d):
            (Path(d) / 'slot').mkdir(parents=True, exist_ok=True)
            (Path(d) / 'slot' / 'test.txt').write_text('backup')
            return str(Path(d) / 'slot')
        return self._do('decrypt', out_dir, kw, write)


G_IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'G' * (0x10000 - 12)
B_IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'B' * (0x10000 - 12)


def pfs_check(path):
    if Path(path).is_file() and Path(path).read_bytes()[8:12] != b'\x0b\x2a\x33\x01':
        raise ValueError('not a save image')


class SuccessfulRaceResult(unittest.TestCase):
    def test_success_is_kept_while_other_result_is_being_handled(self):
        for winner in ('garlic', 'backup'):
            with self.subTest(winner=winner), tempfile.TemporaryDirectory() as folder:
                started, release, published = (threading.Event() for _ in range(3))

                def encrypt(service, path):
                    if service == 'garlic':
                        started.set()
                    if service != winner:
                        self.assertTrue(started.wait(3))
                        raise garlic.NetworkError('service failed')
                    self.assertTrue(release.wait(3))
                    Path(path).write_bytes(G_IMAGE)
                    return path

                def finish_other():
                    release.set()
                    self.assertTrue(published.wait(3))

                def observe(runner, attr, value):
                    object.__setattr__(runner, attr, value)
                    if attr == 'outcome' and value and runner.name == winner and value[0] == 'ok':
                        published.set()

                def notify(_op, phase, _error):
                    if winner == 'garlic' and phase == 'failed':
                        finish_other()

                primary = SimpleNamespace(queue_busy=lambda: True, set_queue_busy=lambda _: None,
                                          encrypt=lambda _ws, _acct, out, **_: encrypt('garlic', out))
                backup = FakeBackup()
                backup.encrypt = lambda _ws, _acct, out, **_: encrypt('backup', out)
                router = garlic.FailoverGarlic(primary, backup, notify=notify)
                router.PRIMARY_DELAY = 0
                if winner == 'backup':
                    original = router._failover_error

                    def failover_error(error):
                        finish_other()
                        return original(error)

                    router._failover_error = failover_error
                dest = Path(folder) / 'result'
                with patch.object(garlic._Runner, '__setattr__', observe):
                    result = router._race('encrypt', ['workspace', 'account', str(dest)], {}, pfs_check, None)
                self.assertEqual(result, str(dest))
                self.assertEqual(dest.read_bytes(), G_IMAGE)


class SaveQueueFailover(unittest.TestCase):
    """garlic.FailoverGarlic's race (1.51.0): GarlicSaves first, the backup too once GarlicSaves is slow or in trouble,
    the first good result used and only it. GarlicSaves' requests are stubbed; every wait is scaled down by K."""

    def setUp(self):
        self.t0 = time.monotonic()
        self.status = lambda: 'queued'
        self.result = G_IMAGE
        g = self.primary = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g.CHECK_EVERY = ((None, 1.5 / K),)
        g.RUNNING_EVERY = 1.5 / K
        g.DOWN_WAITS = (3 / K, 6 / K, 9 / K)
        g.SAVE_JOB_TIMEOUT = 20 * 60 / K
        g.QUEUE_BACKOFF = 120 / K
        g.OUTAGE_BACKOFF = 600 / K
        g.stop = threading.Event()
        g._submit = Mock(return_value='j1')
        g._json = Mock(side_effect=lambda *a, **k: {'status': self.status()})
        g._result = Mock(side_effect=self.write_result)
        g.cancel_job = Mock()       # 02-research 2.7.2: a job the backup won is cancelled at GarlicSaves; stubbed like the
                                    # other requests here (a real curl would skew these 100x-scaled timings)
        self.backup = FakeBackup(delay=7 / K)
        self.notes = []
        self.router = self.make(self.backup)
        out = tempfile.TemporaryDirectory()
        self.addCleanup(out.cleanup)
        self.out = Path(out.name)

    def make(self, backup, **kw):
        r = garlic.FailoverGarlic(self.primary, backup, notify=lambda *note: self.notes.append(note[:2]), **kw)
        for name in ('EARLY_HOLD', 'HEDGE_AFTER', 'SEND_HEDGE', 'EARLY_AFTER', 'RUN_HEDGE', 'PRIMARY_DELAY', 'STATUS_EVERY'):
            setattr(r, name, getattr(garlic.FailoverGarlic, name) / K)
        r.TICK = 0.002
        return r

    def v(self):
        """Seconds of the real job since the test started."""
        return (time.monotonic() - self.t0) * K

    def write_result(self, job_id, dest, stop=None):
        with zipfile.ZipFile(dest, 'w') as z:
            if dest.endswith('image.zip'):
                z.writestr('slot/test.txt', 'garlic')
            else:
                z.writestr('image', self.result)

    def encrypt(self, name='out', router=None, **kw):
        out = self.out / name
        self.assertEqual((router or self.router).encrypt('ws.zip', 'account', str(out), **kw), str(out))
        return out.read_bytes()

    def decrypt(self):
        return self.router.decrypt('image', str(self.out))

    def leftovers(self):
        return sorted(p for p in os.listdir(self.out) if p.startswith('.'))

    # ---- when the backup starts
    def test_a_backup_that_cant_say_is_tried_once_queued_a_minute_and_the_next_job_goes_backup_first(self):
        self.assertEqual(self.encrypt(), B_IMAGE)
        self.assertGreaterEqual(self.v(), 60)
        self.assertLess(self.v(), 100)
        self.assertEqual(self.backup.calls, [('encrypt', 1)])               # an early try asks once
        self.assertEqual(self.notes[0], ('encrypt', 'start'))
        self.primary._result.assert_not_called()                           # GarlicSaves' result is never fetched
        self.assertTrue(self.primary.queue_busy())
        self.assertEqual(self.encrypt('out2'), B_IMAGE)                    # the window: the backup first
        self.primary._submit.assert_called_once()
        time.sleep(130 / K)
        self.status = lambda: 'done'
        self.assertEqual(self.encrypt('out3'), G_IMAGE)
        self.assertEqual(self.primary._submit.call_count, 2)
        self.assertEqual(self.leftovers(), [])

    def test_an_idle_backup_starts_after_fifteen_seconds(self):
        self.backup.state = 'idle'
        self.assertEqual(self.encrypt(), B_IMAGE)
        self.assertGreaterEqual(self.v(), 15 + 7)
        self.assertLess(self.v(), 45)

    def test_a_busy_backup_gets_no_hedge_and_garlicsaves_finishes(self):
        self.backup.state = 'busy'
        self.status = lambda: 'queued' if self.v() < 200 else 'done'
        self.assertEqual(self.encrypt(), G_IMAGE)
        self.assertEqual(self.backup.calls, [])

    def test_a_long_queue_by_garlicsaves_own_numbers_starts_the_backup_at_once(self):
        self.backup.state = 'idle'
        self.primary._json = Mock(side_effect=lambda *a, **k: {'status': 'queued', 'queue_position': 12})
        self.assertEqual(self.encrypt(), B_IMAGE)
        self.assertLess(self.v(), 15)
        self.assertIn(('encrypt', 'start'), self.notes)

    def test_a_5xx_from_garlicsaves_starts_the_backup_at_once_while_garlicsaves_is_asked_again(self):
        answers = iter([garlic.Unavailable(503)] + [{'status': 'queued'}] * 10000)

        def poll(*a, **k):
            x = next(answers)
            if isinstance(x, Exception):
                raise x
            return x
        self.primary._json = Mock(side_effect=poll)
        self.assertEqual(self.encrypt(), B_IMAGE)
        self.assertLess(self.v(), 15)
        self.assertGreater(self.primary._json.call_count, 1)               # GarlicSaves was asked again meanwhile

    def test_a_running_job_goes_to_the_backup_at_the_deadline(self):
        self.primary.SAVE_JOB_TIMEOUT = 300 / K             # 20 minutes in the app; shorter here
        self.status = lambda: 'running'
        self.assertEqual(self.encrypt(), B_IMAGE)
        self.assertGreaterEqual(self.v(), 300)
        self.assertEqual(self.backup.calls, [('encrypt', None)])            # after GarlicSaves failed: the usual patience
        self.assertEqual(self.router.failovers['encrypt'], 1)
        self.primary._result.assert_not_called()
        self.assertFalse(self.primary.queue_busy())

    # ---- one result
    def test_garlicsaves_finishing_while_the_backup_runs_wins_and_the_backup_is_called_off(self):
        self.backup.delay = 1000 / K
        self.status = lambda: 'queued' if self.v() < 80 else 'done'
        self.assertEqual(self.encrypt(), G_IMAGE)
        self.assertLess(self.v(), 120)                                     # not held up by the backup
        self.assertTrue(self.backup.stops[0].is_set())                     # its request was cut
        self.assertIn(('encrypt', 'superseded'), self.notes)
        time.sleep(0.05)
        self.assertEqual(self.leftovers(), [])
        self.primary._result.assert_called_once()

    def test_the_backup_finishing_first_means_garlicsaves_result_is_never_fetched(self):
        self.status = lambda: 'queued' if self.v() < 300 else 'done'
        self.assertEqual(self.encrypt(), B_IMAGE)
        time.sleep(0.05)
        self.primary._result.assert_not_called()
        self.assertEqual(sorted(os.listdir(self.out)), ['out'])

    def test_both_finishing_at_once_use_exactly_one_result(self):
        for i in range(25):
            self.primary.set_queue_busy(False)
            barrier = threading.Barrier(2)
            self.backup.state = 'idle'
            self.backup.delay = 0
            orig_result = self.write_result

            def garlic_result(job_id, dest, stop=None):
                orig_result(job_id, dest, stop)
                barrier.wait(5)
            self.primary._result = Mock(side_effect=garlic_result)
            gate = {'go': False}
            self.status = lambda: 'done' if gate['go'] else 'queued'
            real = self.backup.encrypt

            def backup_encrypt(*a, **kw):
                gate['go'] = True
                barrier.wait(5)                                             # both have their result at the same moment
                return real(*a, **kw)
            b = FakeBackup(state='idle')
            b.encrypt = backup_encrypt
            router = self.make(b)
            data = self.encrypt('slot%d' % i, router=router)
            self.assertIn(data, (G_IMAGE, B_IMAGE))
            time.sleep(0.02)
            self.assertEqual(sorted(p for p in os.listdir(self.out) if p.startswith('slot%d' % i) or p.startswith('.slot%d' % i)),
                             ['slot%d' % i])
        self.assertEqual(self.leftovers(), [])

    def test_each_save_gets_its_own_result(self):
        self.backup.state = 'idle'

        class Own(FakeBackup):
            def encrypt(self, ws, account, out, on_status=None, **kw):
                return self._do('encrypt', out, kw, lambda p: Path(p).write_bytes(ws.encode() * 0x4000) and p)
        router = self.make(Own(delay=7 / K, state='idle'))
        a, b = self.out / 'SARC0000', self.out / 'SARC0001'
        outs = {}
        ts = [threading.Thread(target=lambda n, p: outs.__setitem__(n, router.encrypt(n, 'account', str(p))), args=x)
              for x in (('A', a), ('B', b))]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        self.assertEqual((a.read_bytes()[:1], b.read_bytes()[:1]), (b'A', b'B'))
        self.assertEqual(router.fallback.most, 1)                          # one backup request at a time, never two

    def test_a_wrong_result_from_garlicsaves_goes_to_the_backup(self):
        self.status = lambda: 'done'
        self.result = b'X' * 0x10000                                       # no PFS magic: the app's check refuses it
        self.assertEqual(self.encrypt(check=pfs_check), B_IMAGE)
        self.assertEqual(self.backup.calls, [('encrypt', None)])
        self.assertEqual(self.leftovers(), [])

    def test_a_wrong_result_from_both_raises_the_checks_own_error(self):
        self.status = lambda: 'done'
        self.result = b'X' * 0x10000

        class Wrong(FakeBackup):
            def encrypt(self, ws, account, out, on_status=None, **kw):
                return self._do('encrypt', out, kw, lambda p: Path(p).write_bytes(b'Y' * 0x10000) and p)
        with self.assertRaises(ValueError):
            self.encrypt(router=self.make(Wrong()), check=pfs_check)
        time.sleep(0.02)
        self.assertEqual(os.listdir(self.out), [])

    # ---- when the backup fails
    def test_a_failed_hedge_lets_garlicsaves_go_on_with_the_same_job(self):
        self.backup.raise_on['decrypt'] = garlic.Unavailable(503)
        self.status = lambda: 'pending' if self.v() < 210 else 'done'
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual((self.out / 'slot' / 'test.txt').read_text(), 'garlic')
        self.assertEqual(len(self.backup.calls), 1)
        self.primary._submit.assert_called_once()
        self.primary._result.assert_called_once()
        self.assertEqual([n[1] for n in self.notes], ['start', 'failed', 'resume'])
        self.assertEqual(self.leftovers(), [])

    def test_a_failed_backup_first_try_sends_the_job_to_garlicsaves(self):
        self.primary.set_queue_busy(True)
        self.backup.raise_on['decrypt'] = garlic.NetworkError('network: no answer')
        self.status = lambda: 'done'
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(len(self.backup.calls), 1)
        self.primary._submit.assert_called_once()

    def test_a_busy_hedge_gets_one_more_try_once_garlicsaves_fails(self):
        tries = iter([relayworker_busy(), None])

        class Once(FakeBackup):
            def encrypt(self, ws, account, out, on_status=None, **kw):
                e = next(tries)
                if e:
                    self.calls.append(('encrypt', kw.get('busy_tries')))
                    raise e
                return super().encrypt(ws, account, out, **kw)
        router = self.make(Once(state='idle'))
        self.primary._json = Mock(side_effect=lambda *a, **k: {'status': 'queued'} if self.v() < 40 else
                                  (_ for _ in ()).throw(garlic.Unavailable(503)))
        self.assertEqual(self.encrypt(router=router), B_IMAGE)
        self.assertEqual(router.fallback.calls, [('encrypt', 1), ('encrypt', None)])

    def test_any_error_from_a_hedge_leaves_the_job_to_garlicsaves(self):
        self.backup.raise_on['decrypt'] = OSError('disk full')
        self.status = lambda: 'queued' if self.v() < 100 else 'done'
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(len(self.backup.calls), 1)

    def test_a_bad_request_from_garlicsaves_ends_the_race_and_never_uses_the_backup(self):
        self.backup.state = 'idle'
        self.backup.delay = 1000 / K
        self.primary._json = Mock(side_effect=lambda *a, **k: {'status': 'queued'} if self.v() < 30 else
                                  (_ for _ in ()).throw(garlic.BadRequest(400)))
        with self.assertRaises(garlic.BadRequest):
            self.encrypt()
        self.assertTrue(self.backup.stops[0].is_set())
        time.sleep(0.05)
        self.assertEqual(os.listdir(self.out), [])

    def test_a_bad_request_at_once_never_reaches_the_backup(self):
        self.primary._submit = Mock(side_effect=garlic.BadRequest(400))
        with self.assertRaises(garlic.BadRequest):
            self.encrypt()
        self.assertEqual(self.backup.calls, [])
        self.assertEqual(self.router.failovers['encrypt'], 0)

    # ---- keydis-161: GarlicSaves turned the worker key down (401/403): the backup does the job
    def test_a_key_refusal_goes_to_the_backup_for_encrypt_decrypt_and_resign(self):
        for op in ('encrypt', 'decrypt', 'resign'):
            with self.subTest(op=op):
                self.notes.clear()
                self.backup.calls.clear()
                self.primary._submit = Mock(side_effect=garlic.KeyDisabled(403))
                router = self.make(self.backup)
                if op == 'encrypt':
                    self.assertEqual(self.encrypt('out-' + op, router=router), B_IMAGE)
                elif op == 'decrypt':
                    self.assertEqual(router.decrypt('image', str(self.out)), str(self.out / 'slot'))
                else:
                    out = self.out / 'resigned'
                    self.assertEqual(router.resign('image', 'account', str(out)), str(out))
                    self.assertEqual(out.read_bytes(), B_IMAGE)
                self.assertEqual(self.backup.calls, [(op, None)])
                self.assertEqual(router.failovers[op], 1)
                self.assertEqual(self.notes, [(op, 'start'), (op, 'done')])
                self.primary._submit.assert_called_once()     # GarlicSaves asked once, never again for this job

    def test_a_key_refusal_after_queueing_hands_the_job_to_the_backup(self):
        self.primary._json = Mock(side_effect=lambda *a, **k: {'status': 'queued'} if self.v() < 5 else
                                  (_ for _ in ()).throw(garlic.KeyDisabled(401)))
        self.assertEqual(self.encrypt(), B_IMAGE)
        self.assertEqual(self.router.failovers['encrypt'], 1)

    def test_a_key_refusal_with_the_backup_off_ends_with_key_disabled(self):
        self.router.allowed = lambda: False
        self.primary._submit = Mock(side_effect=garlic.KeyDisabled(403))
        with self.assertRaises(garlic.KeyDisabled):
            self.encrypt()
        self.assertEqual(self.backup.calls, [])
        self.assertEqual(self.notes, [])

    def test_a_key_refusal_with_the_backup_failing_too_ends_with_key_disabled(self):
        for err in (garlic.Unavailable(503), garlic.JobFailed('backup: no')):
            with self.subTest(err=type(err).__name__):
                self.backup.raise_on['encrypt'] = err
                self.primary._submit = Mock(side_effect=garlic.KeyDisabled(403))
                with self.assertRaises(garlic.KeyDisabled):
                    self.encrypt()
                self.assertEqual(self.leftovers(), [])

    def test_a_cow_failure_goes_to_the_backup_and_garlicsaves_error_stands_if_it_fails_too(self):
        self.status = lambda: 'done'
        self.primary._json = Mock(return_value={'status': 'failed', 'error': 'Cannot finalize the populated CoW image'})
        self.assertEqual(self.encrypt(), B_IMAGE)
        self.backup.raise_on['encrypt'] = garlic.JobFailed('backup: no')
        with self.assertRaises(garlic.JobFailed) as e:
            self.encrypt('out2')
        self.assertIn('CoW', str(e.exception))

    # ---- the setting and Cancel
    def test_switched_off_nothing_goes_to_the_backup_early_or_late(self):
        self.router.allowed = lambda: False
        self.primary.set_queue_busy(True)
        self.primary.SAVE_JOB_TIMEOUT = 300 / K
        with self.assertRaises(garlic.JobTimedOut):
            self.encrypt()
        self.assertGreaterEqual(self.v(), 300)
        self.primary._submit.assert_called_once()
        self.assertEqual(self.backup.calls, [])

    def test_switched_off_while_the_job_waits_sends_nothing(self):
        on = {'v': True}
        self.router.allowed = lambda: on['v']
        self.status = lambda: on.update(v=self.v() < 10) or ('queued' if self.v() < 400 else 'done')
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(self.backup.calls, [])
        self.assertEqual(self.notes, [])

    def test_cancel_stops_both_at_once_and_leaves_nothing(self):
        self.backup.state = 'idle'
        self.backup.delay = 1000 / K
        threading.Timer(40 / K, self.primary.stop.set).start()
        with self.assertRaises(garlic.Cancelled):
            self.encrypt()
        self.assertLess(self.v(), 60)
        self.assertTrue(self.backup.stops[0].is_set())
        time.sleep(0.05)
        self.assertEqual(os.listdir(self.out), [])
        self.assertNotIsInstance(garlic.Cancelled(), garlic.GarlicError)

    def test_the_backup_first_window_runs_from_when_the_backup_finished(self):
        self.backup.delay = 100 / K
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertTrue(self.primary.queue_busy())
        time.sleep(130 / K)
        self.assertFalse(self.primary.queue_busy())
        self.primary.set_queue_busy(True)
        self.primary.key = None                             # signed out: GarlicSaves' window means nothing
        self.assertFalse(self.primary.queue_busy())

    def test_a_resign_still_queued_goes_to_the_backup_once(self):
        out = self.out / 'resigned'
        self.assertEqual(self.router.resign('image', 'account', str(out)), str(out))
        self.assertEqual(out.read_bytes(), B_IMAGE)
        self.primary._result.assert_not_called()
        self.assertEqual(self.router.failovers['resign'], 1)


def relayworker_busy():
    return garlic.Unavailable(503)


class SlayerCarrier(unittest.TestCase):
    """chives.dat keeps the original ASAV as the re-encode's template; the wrap must round-trip through xboxsave."""

    def test_wrap_round_trips(self):
        asav = b'ASAV' + bytes(500)                       # any blob starting with the ASAV magic
        chives = localworker._slayer_wrap('SARC0000', asav)
        self.assertTrue(chives.startswith(b'SLAYER1\0'))
        self.assertEqual(xboxsave.unwrap_slayer(chives), asav)

    def test_wrap_matches_the_name_and_size(self):
        asav = b'ASAV' + os.urandom(1234)
        chives = localworker._slayer_wrap('SARC0003', asav)
        self.assertIn(b'SARC0003', chives)
        self.assertEqual(xboxsave.unwrap_slayer(chives), asav)


class KeylessWorkerIsTransport(unittest.TestCase):
    """A worker with no codec keys leaves a decrypt folder as the helper gave it (the app never routes crypto to it)."""

    def test_decode_dir_is_skipped_without_the_magic(self):
        with tempfile.TemporaryDirectory() as d:
            # a folder with no ASAV file: _decode_dir must leave it untouched and add no chives.dat
            Path(d, 'SARC0000').write_bytes(b'JSAV' + bytes(40))
            Path(d, 'other').write_bytes(b'not a save')
            localworker._decode_dir(d, None if False else _dummy_keys())
            self.assertFalse(Path(d, 'chives.dat').exists())
            self.assertEqual(Path(d, 'SARC0000').read_bytes()[:4], b'JSAV')


def _dummy_keys():
    """A non-None keys object; _decode_dir only hands it to xboxsave for a real ASAV, so its value is never read here."""
    return object()


class PreflightReachable(unittest.TestCase):
    """A download or decrypt may go ahead when GarlicSaves is down but a crypto-capable worker can do the whole flow."""

    def test_backend_reachable(self):
        import app
        from unittest.mock import patch

        class R:
            def __init__(self, ok):
                self.ok = ok
                self.key = None     # a signed-out GarlicSaves stand-in; own_first_now reads G.key when a worker is present

            def reachable(self):
                return self.ok

        cases = [((True, None), True), ((False, None), False), ((False, R(True)), True), ((False, R(False)), False)]
        for (g_ok, worker), expected in cases:
            with patch.object(app, 'G', R(g_ok)), patch.object(app, '_CRYPTO_FALLBACK', worker):
                self.assertEqual(app.backend_reachable(), expected, (g_ok, worker))


if __name__ == '__main__':
    unittest.main()
