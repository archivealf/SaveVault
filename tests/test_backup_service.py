"""Save Garage's backup service for the save crypto (1.49.0): relayworker.RelayCrypto, used by garlic.FailoverGarlic as
the fallback when GarlicSaves can't decrypt, encrypt or re-sign (busy, down or unreachable), in official builds only and
only while the user lets it. A fake relay on 127.0.0.1 stands in for savegarage.dev and checks the signature as the real
one does; GarlicSaves is stubbed. Nothing goes to a network."""
import email.message
import hashlib
import hmac
import http.server
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic
import relayworker

TOKEN = 'c' * 64
ACCOUNT = '0123456789abcdef'
NAME = 'sdimg_SAVEDATASARC0000'
IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'I' * (0x10000 - 12)      # PFS magic at 0x08, one 64 KiB block
RESULT_IMAGE = b'E' * 0x10000


def decrypt_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(NAME + '/SARC0000', b'JSAV' + b'j' * 100)
        z.writestr(NAME + '/chives.dat', b'SLAYER1\0' + b'c' * 50)
        z.writestr(NAME + '/sce_sys/param.sfo', b'\0PSF' + b's' * 40)
    return out.getvalue()


class FakeCrypt(http.server.BaseHTTPRequestHandler):
    """POST /relay/crypt as the relay answers it, with a script of answers to give first (status, body, headers)."""
    protocol_version = 'HTTP/1.1'
    script = []
    seen = []

    def log_message(self, *a):
        pass

    def answer(self, status, body=b'', headers=None):
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(n)
        h = self.headers
        op, name, account = h.get('X-SG-Op', ''), h.get('X-SG-Name', ''), h.get('X-SG-Account', '')
        when, auth = h.get('X-SG-Time', ''), h.get('X-SG-Auth', '')
        type(self).seen.append({'op': op, 'name': name, 'account': account, 'ctype': h.get('Content-Type'), 'size': n})
        msg = relayworker.crypt_message(op, name, account, when, hashlib.sha256(body).hexdigest())
        if not (when.isdigit() and abs(time.time() - int(when)) <= 90):
            return self.answer(401, b'unauthorized')                             # as the relay: the time first
        if not hmac.compare_digest(auth, hmac.new(bytes.fromhex(TOKEN), msg, hashlib.sha256).hexdigest()):
            return self.answer(403, b'forbidden')
        if type(self).script:
            return self.answer(*type(self).script.pop(0))
        if op == 'decrypt':
            return self.answer(200, decrypt_zip(), {'Content-Type': 'application/zip'})
        return self.answer(200, RESULT_IMAGE, {'Content-Type': 'application/octet-stream'})


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FakeCrypt)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d/relay/crypt' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        FakeCrypt.script, FakeCrypt.seen = [], []
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.image = self.dir / NAME
        self.image.write_bytes(IMAGE)
        self.ws = self.dir / 'ws.zip'
        with zipfile.ZipFile(self.ws, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr(NAME + '/SARC0000', b'JSAV' + b'j' * 100)
        self.slept = []

    def tearDown(self):
        self.tmp.cleanup()

    def crypto(self, token=TOKEN):
        c = relayworker.RelayCrypto(url=self.url, token=token, version='1.49.0', sleep=self.slept.append)
        c.rand = lambda: 0                      # 1.62.0: the backoff's gaps without their random stretch
        return c


class RelayCryptoClient(Base):
    def test_decrypt_gives_the_folder_as_garlic_does(self):
        out = self.dir / 'dec'
        steps = []
        top = self.crypto().decrypt(str(self.image), str(out), on_status=steps.append)
        self.assertEqual(Path(top), out / NAME)
        self.assertTrue((out / NAME / 'SARC0000').read_bytes().startswith(b'JSAV'))
        self.assertTrue((out / NAME / 'sce_sys' / 'param.sfo').is_file())
        self.assertEqual(sorted(p.name for p in out.iterdir()), [NAME])        # nothing else left behind
        self.assertEqual(FakeCrypt.seen[0], {'op': 'decrypt', 'name': NAME, 'account': '', 'size': len(IMAGE),
                                             'ctype': 'application/octet-stream'})
        self.assertIn("done by Save Garage's backup service", steps)

    def test_encrypt_and_resign_write_the_image(self):
        c = self.crypto()
        self.assertEqual(c.encrypt(str(self.ws), ACCOUNT, str(self.dir / 'enc' / NAME)), str(self.dir / 'enc' / NAME))
        self.assertEqual((self.dir / 'enc' / NAME).read_bytes(), RESULT_IMAGE)
        self.assertEqual(FakeCrypt.seen[0]['op'], 'encrypt')
        self.assertEqual(FakeCrypt.seen[0]['ctype'], 'application/zip')
        self.assertEqual((FakeCrypt.seen[0]['name'], FakeCrypt.seen[0]['account']), ('', ACCOUNT))
        c.resign(str(self.image), ACCOUNT, str(self.dir / 'res' / NAME))
        self.assertEqual((self.dir / 'res' / NAME).read_bytes(), RESULT_IMAGE)
        self.assertEqual((FakeCrypt.seen[1]['op'], FakeCrypt.seen[1]['name']), ('resign', NAME))
        self.assertEqual(sorted(os.listdir(self.dir / 'res')), [NAME])

    def test_no_token_sends_nothing(self):
        c = self.crypto(token='')
        self.assertFalse(c.available())
        with self.assertRaises(garlic.NotSignedIn):
            c.decrypt(str(self.image), str(self.dir / 'dec'))
        with self.assertRaises(garlic.NotSignedIn):
            c.encrypt(str(self.ws), ACCOUNT, str(self.dir / 'out'))
        self.assertEqual(FakeCrypt.seen, [])

    def test_a_wrong_token_is_refused_and_is_not_a_sign_in_problem(self):
        with self.assertRaises(relayworker.BackupError) as e:
            self.crypto(token='d' * 64).decrypt(str(self.image), str(self.dir / 'dec'))
        self.assertNotIsInstance(e.exception, garlic.GarlicRefused)              # never "Sign in again" for this
        self.assertNotIsInstance(e.exception, tuple(garlic.FailoverGarlic.RETRYABLE))
        self.assertIsInstance(e.exception, relayworker.BackupRefused)
        self.assertIn('HTTP 403', str(e.exception))
        self.assertIn("isn't an official release or is too old", str(e.exception))

    def test_a_clock_out_of_the_window_is_named_with_how_far(self):
        # the relay answers 401 when X-SG-Time is more than TIME_WINDOW seconds from its own clock: this computer's clock
        slow = SimpleNamespace(time=lambda: time.time() - 7 * 60, sleep=time.sleep, monotonic=time.monotonic)
        with patch.object(relayworker, 'time', slow):                           # this computer's clock only, not the relay's
            with self.assertRaises(relayworker.BackupClockError) as e:
                self.crypto().decrypt(str(self.image), str(self.dir / 'dec'))
        self.assertNotIsInstance(e.exception, garlic.GarlicRefused)              # never "Sign in again" for this
        self.assertNotIsInstance(e.exception, tuple(garlic.FailoverGarlic.RETRYABLE))
        self.assertEqual(e.exception.status, 401)
        self.assertAlmostEqual(e.exception.skew, 7 * 60, delta=5)               # from the answer's Date header
        self.assertIn("date and time look wrong", str(e.exception))
        self.assertIn('(HTTP 401, the clock is about 7 minutes behind)', str(e.exception))

    def test_clock_skew_from_a_date_header(self):
        now = 1_800_000_000.0                                                    # 2027-01-15 08:00:00 UTC
        self.assertEqual(relayworker.clock_skew('Fri, 15 Jan 2027 08:10:00 GMT', now), 600)
        self.assertEqual(relayworker.clock_skew('Fri, 15 Jan 2027 07:57:00 -0000', now), -180)
        for bad in (None, '', 'yesterday', 'Fri, 99 Foo 2027 08:00:00 GMT'):
            self.assertIsNone(relayworker.clock_skew(bad, now), bad)
        d = relayworker.describe_skew
        self.assertEqual([d(None), d(30), d(-90)], [None, None, None])          # inside the window: not what was refused
        self.assertEqual(d(91), '2 minutes behind')
        self.assertEqual(d(-7 * 60), '7 minutes ahead')
        self.assertEqual(d(5 * 3600 + 600), '5 hours behind')
        self.assertEqual(d(-400 * 86400), '400 days ahead')
        e = relayworker.RelayCrypto._error(401, 'unauthorized')                   # no Date: still the clock, without how far
        self.assertIsInstance(e, relayworker.BackupClockError)
        self.assertIsNone(e.skew)
        self.assertTrue(str(e).endswith('refused the request (HTTP 401)'))

    def test_busy_waits_for_retry_after_then_goes_on(self):
        # 1.62.0: this fake has no /relay/status, so the save is sent each time as before, the waits growing (backoff-162):
        # its Retry-After, or the backoff's gap (30 s, then 60 s) when that is longer
        FakeCrypt.script = [(503, b'busy', {'Retry-After': '30'}), (429, b'rate_limited', {'Retry-After': '12'})]
        self.crypto().resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertEqual(self.slept, [30, 60])
        self.assertEqual(len(FakeCrypt.seen), 3)

    def test_busy_for_too_long_gives_up_as_unavailable(self):
        FakeCrypt.script = [(503, b'busy', {'Retry-After': '30'})] * 10
        with self.assertRaises(relayworker.BackupUnavailable) as e:
            self.crypto().resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertIsInstance(e.exception, garlic.Unavailable)
        self.assertEqual(len(FakeCrypt.seen), relayworker.RelayCrypto.BUSY_TRIES)
        self.assertIn("backup service is busy", str(e.exception))
        self.assertFalse((self.dir / 'res').exists())

    def test_a_failed_job_is_about_this_file(self):
        FakeCrypt.script = [(422, b'job_failed', {})]
        with self.assertRaises(garlic.JobFailed):
            self.crypto().decrypt(str(self.image), str(self.dir / 'dec'))
        FakeCrypt.script = [(504, b'worker_timeout', {})]
        with self.assertRaises(garlic.Unavailable):
            self.crypto().decrypt(str(self.image), str(self.dir / 'dec'))
        self.assertEqual([p for p in os.listdir(self.dir / 'dec')], [])           # no partial result left

    def test_a_bad_account_is_refused_before_anything_is_sent(self):
        with self.assertRaises(relayworker.BackupError):
            self.crypto().encrypt(str(self.ws), 'not-an-account', str(self.dir / 'out'))
        self.assertEqual(FakeCrypt.seen, [])

    def test_the_account_and_signature_never_go_on_curls_command_line(self):
        real = relayworker.subprocess.run
        seen = []

        def spy(cmd, **kw):
            seen.append(' '.join(map(str, cmd)))
            return real(cmd, **kw)
        with patch.object(relayworker.subprocess, 'run', spy):
            self.crypto().encrypt(str(self.ws), ACCOUNT, str(self.dir / 'out'))
        self.assertTrue(seen)
        self.assertFalse(any(ACCOUNT in c or TOKEN in c or 'X-SG-Auth' in c for c in seen))

    def test_no_answer_is_a_network_error(self):
        c = relayworker.RelayCrypto(url='http://127.0.0.1:9/relay/crypt', token=TOKEN, sleep=self.slept.append)
        with self.assertRaises(garlic.NetworkError):
            c.decrypt(str(self.image), str(self.dir / 'dec'))


class Stub:
    """GarlicSaves (or a fallback), stubbed: each op raises what it is told to, else returns a tag."""

    def __init__(self, tag, raise_on=None):
        self.tag, self.raise_on, self.calls = tag, raise_on or {}, []

    def _do(self, op, a, k):
        self.calls.append(op)
        if op in self.raise_on:
            raise self.raise_on[op]
        return '%s:%s' % (self.tag, op)

    def decrypt(self, *a, **k):
        return self._do('decrypt', a, k)

    def encrypt(self, *a, **k):
        return self._do('encrypt', a, k)

    def resign(self, *a, **k):
        return self._do('resign', a, k)


class FailoverToTheBackup(Base):
    def failover(self, err, allowed=None, notify=None):
        g = Stub('G', {'decrypt': err, 'encrypt': err, 'resign': err})
        return g, garlic.FailoverGarlic(g, self.crypto(), allowed=allowed, notify=notify)

    def test_busy_down_or_unreachable_goes_to_the_backup(self):
        for err in (garlic.RateLimited(429, 30), garlic.Unavailable(503), garlic.NetworkError('network: none')):
            FakeCrypt.seen = []
            heard = []
            g, f = self.failover(err, notify=lambda *a: heard.append(a[:2]))
            out = self.dir / ('dec-%s' % type(err).__name__)
            self.assertEqual(Path(f.decrypt(str(self.image), str(out))), out / NAME)
            self.assertEqual(g.calls, ['decrypt'])                               # GarlicSaves had the first try
            self.assertEqual([s['op'] for s in FakeCrypt.seen], ['decrypt'])
            self.assertEqual(heard, [('decrypt', 'start'), ('decrypt', 'done')])
            self.assertEqual(f.failovers['decrypt'], 1)

    def test_a_refused_key_goes_to_the_backup(self):
        # keydis-161 (14 Dec 2026): GarlicSaves turned a player's key down for encrypting (HTTP 403) and signing in again
        # didn't help; the backup service doesn't use that key, so it does the job
        for err in (garlic.KeyDisabled(403), garlic.KeyDisabled(401)):
            FakeCrypt.seen = []
            g, f = self.failover(err)
            out = self.dir / ('enc-%d' % err.status)
            self.assertEqual(Path(f.encrypt(str(self.ws), ACCOUNT, str(out))), out)
            self.assertEqual([s['op'] for s in FakeCrypt.seen], ['encrypt'])
            self.assertEqual(f.failovers['encrypt'], 1)
        g, f = self.failover(garlic.KeyDisabled(403), allowed=lambda: False)
        FakeCrypt.seen = []
        with self.assertRaises(garlic.KeyDisabled):
            f.encrypt(str(self.ws), ACCOUNT, str(self.dir / 'off'))
        self.assertEqual(FakeCrypt.seen, [])

    def test_a_refusal_never_goes_to_the_backup(self):
        for err in (garlic.BadRequest(400), garlic.JobFailed('failed'),
                    garlic.NotSignedIn(), garlic.GarlicError('unsafe archive')):
            FakeCrypt.seen = []
            g, f = self.failover(err)
            with self.assertRaises(type(err)):
                f.encrypt(str(self.ws), ACCOUNT, str(self.dir / 'out'))
            self.assertEqual(FakeCrypt.seen, [], err)                            # nothing of the save left the computer
            self.assertEqual(f.failovers['encrypt'], 0)

    def test_switched_off_keeps_garlicsaves_error_and_sends_nothing(self):
        on = {'v': False}
        g, f = self.failover(garlic.Unavailable(503), allowed=lambda: on['v'])
        with self.assertRaises(garlic.Unavailable) as e:
            f.resign(str(self.image), ACCOUNT, str(self.dir / 'out'))
        self.assertNotIsInstance(e.exception, relayworker.BackupError)          # GarlicSaves' own error stands
        self.assertEqual(FakeCrypt.seen, [])
        on['v'] = True                                                           # switched back on: used again
        f.resign(str(self.image), ACCOUNT, str(self.dir / 'out'))
        self.assertEqual([s['op'] for s in FakeCrypt.seen], ['resign'])

    def test_no_token_means_no_fallback(self):
        g = Stub('G', {'decrypt': garlic.Unavailable(503)})
        f = garlic.FailoverGarlic(g, self.crypto(token=''))
        with self.assertRaises(garlic.NotSignedIn):                              # the backup refuses before sending
            f.decrypt(str(self.image), str(self.dir / 'dec'))
        self.assertEqual(FakeCrypt.seen, [])

    def test_the_backups_own_failure_is_reported(self):
        FakeCrypt.script = [(502, b'worker_unreachable', {})]
        heard = []
        g, f = self.failover(garlic.Unavailable(502), notify=lambda op, phase, e: heard.append((op, phase, type(e))))
        with self.assertRaises(relayworker.BackupUnavailable):
            f.decrypt(str(self.image), str(self.dir / 'dec'))
        self.assertEqual(heard, [('decrypt', 'start', garlic.Unavailable),
                                 ('decrypt', 'failed', relayworker.BackupUnavailable)])

    def test_a_notify_that_fails_changes_nothing(self):
        def boom(*a):
            raise RuntimeError('log broke')
        g, f = self.failover(garlic.NetworkError('network: none'), notify=boom)
        self.assertEqual(Path(f.decrypt(str(self.image), str(self.dir / 'dec'))), self.dir / 'dec' / NAME)


class EarlyTryAndABusyRelay(Base):
    """Pull request #122 (1.50.0), kept by 1.51.0's race: a GarlicSaves job still queued tries the backup early (after
    EARLY_AFTER seconds when the relay can't say whether it is free, as this fake can't). The relay has one worker
    console (one job at a time, a queue of 2, 4 requests a minute from one address): a busy (503) or rate-limited (429)
    answer to an early try is not waited for, the job carries on with GarlicSaves, and no early try goes to the relay for
    a while after. Every wait is scaled down by K."""
    K = 200.0

    def setUp(self):
        super().setUp()
        K = self.K
        self.t0 = time.monotonic()
        self.done_at = 240
        g = self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g.CHECK_EVERY = ((None, 1.5 / K),)
        g.RUNNING_EVERY = 1.5 / K
        g.DOWN_WAITS = (3 / K, 6 / K, 9 / K)
        g.SAVE_JOB_TIMEOUT = 20 * 60 / K
        g.QUEUE_BACKOFF = 120 / K
        g.OUTAGE_BACKOFF = 600 / K
        g.stop = threading.Event()
        g._submit = Mock(return_value='j1')
        g._json = Mock(side_effect=lambda *a, **k: {'status': 'queued' if self.v() < self.done_at else 'done'})
        g._result = Mock(side_effect=self.garlic_result)
        self.heard = []
        self.w = garlic.FailoverGarlic(self.g, self.crypto(), allowed=lambda: True,
                                       notify=lambda op, phase, e: self.heard.append((op, phase)))
        for name in ('EARLY_HOLD', 'HEDGE_AFTER', 'SEND_HEDGE', 'EARLY_AFTER', 'RUN_HEDGE', 'PRIMARY_DELAY', 'STATUS_EVERY'):
            setattr(self.w, name, getattr(garlic.FailoverGarlic, name) / K)
        self.w.TICK = 0.002

    def v(self):
        return (time.monotonic() - self.t0) * self.K

    @staticmethod
    def garlic_result(job_id, dest, stop=None):
        with zipfile.ZipFile(dest, 'w') as z:
            z.writestr('image', b'G' * 0x1000)

    def encrypt(self, name='out'):
        out = self.dir / name
        self.assertEqual(self.w.encrypt(str(self.ws), ACCOUNT, str(out)), str(out))
        return out.read_bytes()

    def check_busy_early_try(self, answer):
        FakeCrypt.script = [answer] * 4
        self.assertEqual(self.encrypt(), b'G' * 0x1000)                         # GarlicSaves' own result
        self.assertEqual(len(FakeCrypt.seen), 1)                                # asked once, never again for it
        self.assertEqual(self.slept, [])                                        # its Retry-After isn't waited out
        self.assertEqual(self.heard, [('encrypt', 'start'), ('encrypt', 'failed'), ('encrypt', 'resume')])
        self.g._result.assert_called_once()
        self.assertFalse(self.g.queue_busy())
        # the next job, queued past EARLY_AFTER, doesn't go to the relay while it is held off
        self.done_at = self.v() + 90
        self.assertEqual(self.encrypt('out2'), b'G' * 0x1000)
        self.assertEqual(len(FakeCrypt.seen), 1)
        # once the hold is over, an early try is made again, and this time the relay does it
        FakeCrypt.script = []
        time.sleep(garlic.FailoverGarlic.EARLY_HOLD / self.K)
        self.done_at = self.v() + 600
        self.assertEqual(self.encrypt('out3'), RESULT_IMAGE)
        self.assertEqual(len(FakeCrypt.seen), 2)
        self.assertEqual(sorted(os.listdir(self.dir)), ['out', 'out2', 'out3', NAME, 'ws.zip'])   # nothing else left

    def test_a_busy_relay_ends_the_early_try_at_once_and_garlicsaves_finishes(self):
        self.check_busy_early_try((503, b'busy', {'Retry-After': '30'}))

    def test_a_rate_limited_relay_ends_the_early_try_at_once_and_garlicsaves_finishes(self):
        self.check_busy_early_try((429, b'rate_limited', {'Retry-After': '12'}))

    def test_a_busy_relay_in_the_backup_first_window_sends_the_job_to_garlicsaves(self):
        self.g.set_queue_busy(True)
        FakeCrypt.script = [(503, b'busy', {'Retry-After': '5'})]
        self.done_at = 30
        self.assertEqual(self.encrypt(), b'G' * 0x1000)
        self.assertEqual(len(FakeCrypt.seen), 1)
        self.g._submit.assert_called_once()
        self.assertFalse(self.g.queue_busy())

    def test_a_busy_relay_after_garlicsaves_fails_is_still_waited_for(self):
        g = Stub('G', {'resign': garlic.Unavailable(503)})
        f = garlic.FailoverGarlic(g, self.crypto())
        FakeCrypt.script = [(503, b'busy', {'Retry-After': '30'})]
        f.resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertEqual(self.slept, [30])                                      # the usual patience there
        self.assertEqual(len(FakeCrypt.seen), 2)

    def test_switched_off_sends_nothing_early_or_late(self):
        self.w.allowed = lambda: False
        self.g.set_queue_busy(True)
        self.g.SAVE_JOB_TIMEOUT = 300 / self.K
        self.done_at = 2000
        with self.assertRaises(garlic.JobTimedOut):
            self.encrypt()
        self.assertEqual(FakeCrypt.seen, [])


def post(app, path, body):
    data = json.dumps(body).encode()
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'POST', 'HTTP/1.1'
    h.requestline = 'POST %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    h.do_POST()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class AppSetting(unittest.TestCase):
    """engine/app.py: which builds get the backup service, and the user's switch."""

    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.patches = [patch.object(self.app, 'DATA', self.data), patch.dict(self.app.CFG, {}, clear=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_only_an_official_build_without_a_worker_of_its_own_gets_it(self):
        app = self.app
        with patch.dict(os.environ, {relayworker.RELAY_TOKEN_ENV: ''}), \
                patch.object(relayworker, 'load_token', return_value=None):
            self.assertIsNone(app._backup_service())                             # a source build or a fork: no token
        with patch.object(relayworker, 'load_token', return_value=TOKEN):
            b = app._backup_service()
            self.assertIsInstance(b, relayworker.RelayCrypto)
            app.CFG['worker'] = {'mode': 'local', 'host': '192.0.2.9'}
            self.assertIsNone(app._backup_service())                             # the user's own worker comes first

    def test_on_by_default_and_the_switch_is_saved(self):
        app = self.app
        self.assertTrue(app.backup_on())
        status, body = post(app, '/api/backup/settings', {'on': False})
        self.assertEqual(status, 200)
        self.assertEqual(body['on'], False)
        self.assertFalse(app.backup_on())
        self.assertIs(json.loads((self.data / 'config.json').read_text('utf-8'))['backupService'], False)
        status, body = post(app, '/api/backup/settings', {'on': True})
        self.assertEqual((status, body['on']), (200, True))
        self.assertNotIn('backupService', json.loads((self.data / 'config.json').read_text('utf-8')))
        self.assertTrue(app.backup_on())
        status, body = post(app, '/api/backup/settings', {'on': 'yes'})
        self.assertEqual((status, body.get('error')), (400, 'bad_request'))

    def test_a_backup_step_is_logged_and_marked_on_the_job(self):
        app = self.app
        fake = type('B', (), {'SERVICE': "Save Garage's backup service"})()
        w = garlic.FailoverGarlic(Stub('G'), fake)
        # no stats of GarlicSaves here: an earlier test's page may have asked for them (GET /api/garlic/stats, from
        # tests/test_autosavebig_157.py), and while its free queue is closed garlic_why adds that to each reason
        with patch.object(app, 'W', w), patch.object(app, 'BACKUP', fake), patch.object(app.GARLIC_STATS, 'peek', lambda: {}), \
                patch.dict(app.JOB, {'status': 'running', 'log': [], 'backup': []}):
            app.crypto_failover('encrypt', 'start', garlic.NetworkError('network: none'))
            app.crypto_failover('encrypt', 'failed', relayworker.BackupUnavailable(503, 'busy'))
            self.assertEqual(app.JOB['backup'], [])                              # a failed attempt isn't "done by it"
            app.crypto_failover('decrypt', 'start', garlic.Unavailable(503))
            app.crypto_failover('decrypt', 'done', None)
            app.crypto_failover('decrypt', 'start', garlic.RateLimited(429, 10))
            app.crypto_failover('decrypt', 'done', None)
            self.assertEqual(app.JOB['backup'], ['decrypt'])
            text = '\n'.join(l['m'] for l in app.JOB['log'])
            self.assertIn("GarlicSaves couldn't decrypt this save (it is down or overloaded (HTTP 503)), so Save "
                          "Garage's backup service is doing it", text)
            self.assertIn("Save Garage's backup service: decrypt finished", text)
            self.assertIn("Save Garage's backup service couldn't encrypt it either: Save Garage's backup service is busy "
                          "(HTTP 503)", text)
            self.assertTrue(app.public_state()['backupService'] == app.backup_state())

    def test_an_early_try_is_logged_and_so_is_garlicsaves_going_on(self):
        app = self.app
        fake = type('B', (), {'SERVICE': "Save Garage's backup service"})()
        w = garlic.FailoverGarlic(Stub('G'), fake)
        with patch.object(app, 'W', w), patch.object(app, 'BACKUP', fake), \
                patch.dict(app.JOB, {'status': 'running', 'log': [], 'backup': []}):
            app.crypto_failover('encrypt', 'start', garlic.QueueBusy('still queued after 180 s'))
            app.crypto_failover('encrypt', 'failed', relayworker.BackupUnavailable(503, 'busy'))
            app.crypto_failover('encrypt', 'resume', None)
            app.crypto_failover('resign', 'start', garlic.QueueBusy('still queued after 181 s'))
            app.crypto_failover('resign', 'done', None)
            text = '\n'.join(l['m'] for l in app.JOB['log'])
            self.assertIn("GarlicSaves hasn't finished this encrypt yet (still queued after 180 s), so Save Garage's backup "
                          "service is trying it too; the first good result is used, and only that one", text)
            self.assertIn('Waiting for GarlicSaves to encrypt it instead', text)
            self.assertIn("Save Garage's backup service: resign finished", text)
            self.assertEqual(app.JOB['backup'], ['resign'])


if __name__ == '__main__':
    unittest.main()
