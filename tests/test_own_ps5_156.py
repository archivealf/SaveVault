# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.56.0, GitHub #200: "Use my own jailbroken PS5 (GarlicTransfer helper)" on the Sign in step. The player's own PS5,
running GarlicTransfer's save helper (engine/localworker.py), gives the transfer keys and does the save crypto, asked
first ("Use it first": GarlicSaves, then Save Garage's relay, step in when it fails) or only when GarlicSaves is busy
(as before). Set in the page (POST /api/worker/settings), checked with Test connection (POST /api/worker/test), used
without a restart. The helper is faked (tests/fake_helper.py) or stubbed; nothing goes to a network or a PS5."""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
import localworker  # noqa: E402
import relayworker  # noqa: E402
from fake_helper import HELLO, Helper, closed_port  # noqa: E402
from test_backup_service import post  # noqa: E402
from test_key_backup import LOCAL, REMOTE, FakeRelayKeys, ask, slow_garlic  # noqa: E402

TOKEN = 'ab' * 32
OWN = b'O' * 40
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')


def snapshot():
    """The services app uses now, to put back after a test changed them (app._use_backends)."""
    return {'own': app.OWN, 'use': app.OWN_USE, 'local': app.LOCAL_WORKER, 'crypto': app._CRYPTO_FALLBACK,
            'backup': app.BACKUP, 'fallback': app._FALLBACK, 'W': app.W}


class AppCase(unittest.TestCase):
    """A data folder and config.json of its own, no key relay running, and app's services put back afterwards."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        saved = snapshot()
        self.patches = [patch.object(app, 'DATA', self.data), patch.dict(app.CFG, {}, clear=True),
                        patch.dict(app.RELAY, {'r': None}), patch.dict(app.OWN_CHECK, {'result': None, 'at': None, 'setting': None}),
                        patch.dict(app.JOB, {'status': 'idle', 'log': []}), patch.dict(app.OWN_STATS)]
        for p in self.patches:
            p.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(lambda: [p.stop() for p in reversed(self.patches)])
        self.addCleanup(app._use_backends, saved)

    def official(self, codec=True):
        """An official build (the relay token) with the codec keys (the key file) when codec. The token goes through the
        environment, which load_token reads first, so it holds whichever relayworker module app imports (tests that reload
        the engine, like test_sendback_sim, replace it in sys.modules)."""
        for p in (patch.dict(os.environ, {relayworker.RELAY_TOKEN_ENV: TOKEN}),
                  patch.object(app, '_codec_keys', return_value=object() if codec else None)):
            p.start()
            self.addCleanup(p.stop)

    def use(self, setting):
        app.CFG['worker'] = setting
        app.apply_worker_setting()


class Validation(AppCase):
    def test_the_address_and_ports_are_checked(self):
        good = [({'host': ' 192.168.1.50 '}, ('192.168.1.50', 9022, 9023, 'first')),
                ({'host': '10.0.0.7', 'keyPort': 19022, 'jobPort': 19023, 'use': 'busy'}, ('10.0.0.7', 19022, 19023, 'busy')),
                ({'host': 'ps5.lan'}, ('ps5.lan', 9022, 9023, 'first')),
                ({'host': 'fe80::1'}, ('fe80::1', 9022, 9023, 'first')),
                ({'host': '172.16.4.2', 'keyPort': 1, 'jobPort': 65535}, ('172.16.4.2', 1, 65535, 'first'))]
        for body, want in good:
            f = app.worker_form(body)
            self.assertEqual((f['host'], f['keyPort'], f['jobPort'], f['use']), want, body)
        bad = [({}, 'worker_host', 'empty'), ({'host': '  '}, 'worker_host', 'empty'),
               ({'host': 'http://192.168.1.50'}, 'worker_host', 'url'), ({'host': '192.168.1.50/x'}, 'worker_host', 'url'),
               ({'host': 'https:192.168.1.50'}, 'worker_host', 'url'),
               ({'host': '192.168.1.50:9022'}, 'worker_host', 'invalid'), ({'host': 'a b'}, 'worker_host', 'invalid'),
               ({'host': 8}, 'worker_host', 'empty'),
               ({'host': '8.8.8.8'}, 'worker_host', 'not_lan'), ({'host': '0.0.0.0'}, 'worker_host', 'not_lan'),
               ({'host': '2001:4860::8888'}, 'worker_host', 'not_lan'), ({'host': '224.0.0.1'}, 'worker_host', 'not_lan'),
               ({'host': '192.168.1.50', 'keyPort': 0}, 'worker_port', 'keyPort'),
               ({'host': '192.168.1.50', 'jobPort': 65536}, 'worker_port', 'jobPort'),
               ({'host': '192.168.1.50', 'keyPort': '9022'}, 'worker_port', 'keyPort'),
               ({'host': '192.168.1.50', 'jobPort': True}, 'worker_port', 'jobPort'),
               ({'host': '192.168.1.50', 'keyPort': 9022.5}, 'worker_port', 'keyPort'),
               ({'host': '192.168.1.50', 'use': 'always'}, 'worker_use', 'first or busy')]
        for body, code, detail in bad:
            with self.assertRaises(app.Fail, msg=body) as e:
                app.worker_form(body)
            self.assertEqual((e.exception.code, e.exception.detail), (code, detail), body)

    def test_a_host_name_that_stands_for_an_address_outside_the_home_network_is_refused(self):
        with patch.object(localworker.socket, 'getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 9023))]):
            status, body = post(app, '/api/worker/test', {'host': 'example.org'})
        self.assertEqual((status, body['error'], body['detail']), (409, 'worker_host', 'not_lan'))

    def test_the_settings_endpoint_refuses_what_it_cant_use_and_saves_nothing(self):
        for body, code in (({'on': True, 'host': 'http://192.168.1.5'}, 'worker_host'),
                           ({'on': True, 'host': '192.168.1.5', 'jobPort': 70000}, 'worker_port')):
            status, ans = post(app, '/api/worker/settings', body)
            self.assertEqual((status, ans['error']), (409, code))
        status, ans = post(app, '/api/worker/settings', {'on': 'yes'})
        self.assertEqual((status, ans['error']), (400, 'bad_request'))
        self.assertFalse((self.data / 'config.json').exists())
        self.assertIsNone(app.OWN)

    def test_only_this_computer_may_use_the_endpoints(self):
        h = app.H.__new__(app.H)
        for path in ('/api/worker/test', '/api/worker/settings'):
            h.client_address, h.path, h.command = ('192.168.1.20', 50000), path, 'POST'
            h.headers = {'Host': 'localhost'}
            self.assertFalse(h._local_only())


class TestConnection(AppCase):
    """The Test connection button: both ports, a short timeout, and what failed in plain words (codes the page names)."""

    def probe(self, key_port, job_port):
        status, body = post(app, '/api/worker/test', {'host': '127.0.0.1', 'keyPort': key_port, 'jobPort': job_port})
        self.assertEqual(status, 200, body)
        return body

    def test_both_ports_answer(self):
        helper = Helper(self, lambda peer: (peer.send(HELLO), peer.wait_for_close()))
        self.assertEqual(self.probe(helper.key_port, helper.job_port),
                         {'ok': True, 'jobs': True, 'keys': True, 'jobsWhy': None, 'keysWhy': None, 'hello': None})
        self.assertEqual(helper.requests, [])                  # no keys asked for, no job sent
        self.assertEqual(helper.jobs, 1)

    def test_something_else_on_the_job_port(self):
        helper = Helper(self, lambda peer: (peer.send(dict(HELLO, protocol='garlic-local-v2', platform='ps4')),
                                            peer.wait_for_close()))
        r = self.probe(helper.key_port, helper.job_port)
        self.assertEqual((r['ok'], r['jobs'], r['jobsWhy'], r['keys']), (False, False, 'not_helper', True))
        self.assertEqual(r['hello'], {'type': 'hello', 'protocol': 'garlic-local-v2', 'platform': 'ps4'})

    def test_nothing_listening(self):
        port = closed_port()
        r = self.probe(port, port)
        self.assertEqual((r['ok'], r['jobsWhy'], r['keysWhy']), (False, 'refused', 'refused'))

    def test_a_job_port_that_never_greets_and_one_that_hangs_up(self):
        silent = Helper(self, lambda peer: peer.wait_for_close())
        with patch.object(localworker, 'CHECK_TIMEOUT', 0.3):
            t0 = time.monotonic()
            r = localworker.diagnose('127.0.0.1', silent.key_port, silent.job_port, timeout=0.3)
        self.assertLess(time.monotonic() - t0, 3)
        self.assertEqual((r['jobsWhy'], r['keys']), ('no_greeting', True))
        rude = Helper(self, lambda peer: None)                  # closes at once
        r = localworker.diagnose('127.0.0.1', rude.key_port, rude.job_port, timeout=1)
        self.assertEqual(r['jobsWhy'], 'closed')
        junk = Helper(self, lambda peer: (peer.write(b'\xff\xff\xff\xff'), peer.wait_for_close()))
        self.assertEqual(localworker.diagnose('127.0.0.1', junk.key_port, junk.job_port, timeout=1)['jobsWhy'], 'bad_frame')

    def test_no_answer_and_a_name_that_isnt_found(self):
        for exc, why in ((socket.timeout(), 'timeout'), (socket.gaierror(), 'not_found'),
                         (OSError(101, 'Network is unreachable'), 'unreachable')):
            with patch.object(localworker.socket, 'create_connection', side_effect=exc):
                r = localworker.diagnose('192.168.1.50', 1, 2, timeout=0.2)
            self.assertEqual((r['jobsWhy'], r['keysWhy']), (why, why))
        with patch.object(localworker.socket, 'getaddrinfo', side_effect=socket.gaierror()):
            status, r = post(app, '/api/worker/test', {'host': 'no-such-ps5.lan'})
        self.assertEqual((status, r['ok'], r['jobsWhy'], r['keysWhy']), (200, False, 'not_found', 'not_found'))

    def test_the_answer_is_kept_for_the_worker_in_use(self):
        helper = Helper(self, lambda peer: (peer.send(HELLO), peer.wait_for_close()))
        self.use({'mode': 'local', 'host': '127.0.0.1', 'keyPort': helper.key_port, 'jobPort': helper.job_port})
        self.probe(helper.key_port, helper.job_port)
        last = app.own_state()['last']
        self.assertEqual((last['ok'], last['keys']), (True, True))
        self.probe(closed_port(), helper.job_port)               # another address: not this worker's answer
        self.assertTrue(app.own_state()['last']['ok'])


class Settings(AppCase):
    def test_saved_to_config_json_and_used_at_once(self):
        self.official()
        status, body = post(app, '/api/worker/settings', {'on': True, 'host': '192.168.1.50', 'use': 'first'})
        self.assertEqual(status, 200, body)
        cfg = json.loads((self.data / 'config.json').read_text('utf-8'))
        self.assertEqual(cfg['worker'], {'mode': 'local', 'host': '192.168.1.50', 'keyPort': 9022, 'jobPort': 9023,
                                         'use': 'first'})
        if os.name != 'nt':
            self.assertEqual((self.data / 'config.json').stat().st_mode & 0o777, 0o600)
        self.assertEqual(body, {'on': True, 'host': '192.168.1.50', 'keyPort': 9022, 'jobPort': 9023, 'use': 'first',
                                'crypto': True, 'alone': True, 'last': None})
        self.assertIsInstance(app.OWN, localworker.LocalWorker)
        self.assertTrue(isinstance(app.W, garlic.FailoverGarlic) and app.W.first and app.W.primary is app.OWN)
        self.assertEqual(app.public_state()['ownPs5'], body)

    def test_switched_off_the_address_is_kept_for_the_form(self):
        self.official()
        post(app, '/api/worker/settings', {'on': True, 'host': '192.168.1.50', 'jobPort': 19023, 'use': 'busy'})
        status, body = post(app, '/api/worker/settings', {'on': False})
        self.assertEqual(status, 200)
        cfg = json.loads((self.data / 'config.json').read_text('utf-8'))
        self.assertNotIn('worker', cfg)
        self.assertEqual(cfg['workerLast'], {'host': '192.168.1.50', 'keyPort': 9022, 'jobPort': 19023, 'use': 'busy'})
        self.assertEqual(body, {'on': False, 'host': '192.168.1.50', 'keyPort': 9022, 'jobPort': 19023, 'use': 'busy',
                                'crypto': None, 'alone': False, 'last': None})
        self.assertIsNone(app.OWN)
        post(app, '/api/worker/settings', {'on': True, 'host': '192.168.1.51'})
        self.assertNotIn('workerLast', json.loads((self.data / 'config.json').read_text('utf-8')))

    def test_refused_while_a_job_or_a_decrypt_runs(self):
        with patch.dict(app.JOB, {'status': 'running'}):
            status, body = post(app, '/api/worker/settings', {'on': True, 'host': '192.168.1.50'})
        self.assertEqual((status, body['error']), (409, 'busy'))
        with patch.dict(app.DECRYPTS, {'workers': 1}):
            status, body = post(app, '/api/worker/settings', {'on': True, 'host': '192.168.1.50'})
        self.assertEqual((status, body['error']), (409, 'busy'))
        self.assertIsNone(app.OWN)

    def test_a_running_key_relay_is_told_at_once(self):
        self.official()
        r = app.relay()
        self.addCleanup(r.sock.close)
        self.assertIsNone(r.first)
        post(app, '/api/worker/settings', {'on': True, 'host': '192.168.1.50'})
        self.assertIs(r.first, app.OWN)
        self.assertIsInstance(r.local, relayworker.RelayWorker)   # the relay behind GarlicSaves ("first")
        post(app, '/api/worker/settings', {'on': True, 'host': '192.168.1.50', 'use': 'busy'})
        self.assertIs(r.local, app.OWN)                          # the worker in the relay's place ("busy")
        post(app, '/api/worker/settings', {'on': False})
        self.assertIsNone(r.first)
        self.assertIsInstance(r.local, relayworker.RelayWorker)


class Order(AppCase):
    """Who is asked, in order: the user's worker ("first"), GarlicSaves, then Save Garage's relay (backup switch on).
    With "busy" the worker takes the relay's place, as before 1.56.0; with none, nothing changes."""

    def test_no_worker_builds_what_it_did_before(self):
        self.official()
        b = app.build_backends()
        self.assertIsNone(b['own'])
        self.assertIsInstance(b['local'], relayworker.RelayWorker)
        self.assertIsInstance(b['backup'], relayworker.RelayCrypto)
        self.assertIsNone(b['crypto'])
        w = b['W']
        self.assertTrue(isinstance(w, garlic.FailoverGarlic) and w.primary is app.G and w.fallback is b['backup'])
        self.assertIsNone(w.first)
        self.assertIs(w.allowed, app.backup_on)
        self.assertIs(w.notify, app.crypto_failover)
        with patch.object(relayworker, 'load_token', return_value=None):      # a source build: GarlicSaves alone
            b = app.build_backends()
        self.assertEqual((b['local'], b['backup'], b['W']), (None, None, app.G))

    def test_use_it_first(self):
        self.official()
        self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'first'})
        self.assertIs(app.W.primary, app.OWN)
        side = app.W.fallback
        self.assertTrue(isinstance(side, garlic.FailoverGarlic) and side.primary is app.G and side.fallback is app.BACKUP)
        self.assertIsInstance(app.BACKUP, relayworker.RelayCrypto)
        self.assertIsInstance(app.LOCAL_WORKER, relayworker.RelayWorker)
        self.assertTrue(app.own_first_now())
        self.assertEqual(app.backup_state(), {'available': True, 'on': True})

    def test_only_when_garlicsaves_is_busy(self):
        self.official()
        self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'busy'})
        self.assertIsNone(app.BACKUP)
        self.assertIs(app.LOCAL_WORKER, app.OWN)
        side = app.W.fallback
        self.assertTrue(side.primary is app.G and side.fallback is app.OWN and side.allowed is None)
        with patch.object(app.G, 'key', 'k' * 32):
            self.assertFalse(app.own_first_now())
        with patch.object(app.G, 'key', None):                 # without a sign-in nothing else could: asked first
            self.assertTrue(app.own_first_now())

    def test_a_setting_without_use_is_busy(self):
        self.official()
        self.use({'mode': 'local', 'host': '192.168.1.50'})
        self.assertEqual(app.OWN_USE, 'busy')
        self.assertIsNone(app._backup_service())

    def test_a_worker_without_the_codec_gives_keys_only(self):
        self.official(codec=False)
        self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'first'})
        self.assertIsNone(app._CRYPTO_FALLBACK)
        self.assertTrue(isinstance(app.W, garlic.FailoverGarlic) and app.W.primary is app.G and not app.W.first)
        self.assertFalse(app.own_state()['alone'])

    def test_the_key_file_arriving_lets_the_worker_do_the_crypto_too(self):
        with patch.object(relayworker, 'load_token', return_value=TOKEN), patch.object(app, '_codec_keys', return_value=None):
            self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'first'})
        self.assertIsNone(app._CRYPTO_FALLBACK)
        with patch.object(relayworker, 'load_token', return_value=TOKEN), \
                patch.object(app, '_codec_keys', return_value=object()):
            with patch.dict(app.JOB, {'status': 'running'}):
                app.own_keys_changed()                          # not while a job runs
            self.assertIsNone(app._CRYPTO_FALLBACK)
            app.own_keys_changed()
        self.assertIs(app._CRYPTO_FALLBACK, app.OWN)
        self.assertIs(app.W.primary, app.OWN)

    def make_relay(self, first, local, first_allowed=None, local_allowed=None):
        self.lines = []
        g = garlic.Garlic('https://x', 'k' * 32, '')
        r = garlic.OracleRelay(g, self.lines.append, wait=30, local=local, local_allowed=local_allowed, first=first,
                               first_allowed=first_allowed)
        self.addCleanup(r.sock.close)
        r.KEY_HEDGE_AFTER, r.TICK = 0.3, 0.01
        return g, r

    def test_keys_first_from_the_worker_and_garlicsaves_is_never_asked(self):
        helper = Helper(self, keys=lambda peer, req: OWN)
        relay = FakeRelayKeys()
        g, r = self.make_relay(helper.worker, relay)
        with patch.object(g, 'derive', side_effect=AssertionError('GarlicSaves asked')) as gd:
            self.assertEqual(ask(r), OWN)
        self.assertEqual((gd.call_count, relay.calls, r.first_keys, r.local_keys), (0, 0, 1, 0))
        time.sleep(0.05)
        self.assertTrue(any(l.startswith('Key service: your PS5 answered in') for l in self.lines), self.lines)

    def test_keys_go_to_garlicsaves_then_the_relay_when_the_worker_fails(self):
        dead = localworker.LocalWorker('127.0.0.1', closed_port(), closed_port())
        relay = FakeRelayKeys()
        g, r = self.make_relay(dead, relay)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.05)):
            self.assertEqual(ask(r), REMOTE)                    # GarlicSaves, second
        self.assertEqual(relay.calls, 0)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.2, fail_first=True,
                                                                error=garlic.NetworkError('network: none'))):
            self.assertEqual(ask(r), LOCAL)                     # the relay, third
        self.assertEqual(relay.calls, 1)
        self.assertTrue(any(l.startswith('Your PS5 gave no keys (no connection to the local worker') for l in self.lines),
                        self.lines)
        self.assertFalse(any('127.0.0.1' in l for l in self.lines))

    def test_the_relay_switched_off_is_never_asked_after_the_worker(self):
        dead = localworker.LocalWorker('127.0.0.1', closed_port(), closed_port())
        relay = FakeRelayKeys()
        g, r = self.make_relay(dead, relay, local_allowed=lambda: False)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.1, error=garlic.NetworkError('network: none'))):
            self.assertEqual(ask(r), b'')
        self.assertEqual(relay.calls, 0)

    def test_busy_mode_keys_garlicsaves_first_and_the_worker_asked_once_without_a_sign_in(self):
        helper = Helper(self, keys=lambda peer, req: OWN)
        g, r = self.make_relay(helper.worker, helper.worker, first_allowed=lambda: False)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.05)):
            self.assertEqual(ask(r), REMOTE)
        self.assertEqual(len(helper.requests), 0)
        dead = localworker.LocalWorker('127.0.0.1', closed_port(), closed_port())
        g, r = self.make_relay(dead, dead)                     # first allowed (no sign-in): asked once, not again
        calls = []
        with patch.object(dead, 'derive', side_effect=lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(
                localworker.LocalNetworkError('network: none'))), \
                patch.object(g, 'derive', side_effect=garlic.NotSignedIn()):
            self.assertEqual(ask(r), b'')
        self.assertEqual(len(calls), 1)


class FakeOwn:
    """The user's worker's save jobs: writes a folder or an image into the path it is given, or raises `error`."""
    SERVICE = 'the local worker'

    def __init__(self, error=None, delay=0.0):
        self.error, self.delay, self.calls = error, delay, []

    def _go(self, op, path):
        self.calls.append((op, path))
        time.sleep(self.delay)
        if self.error:
            raise self.error

    def decrypt(self, image, out_dir, on_status=None):
        self._go('decrypt', out_dir)
        top = Path(out_dir) / 'SARC0000'
        top.mkdir(parents=True)
        (top / 'save').write_bytes(b'own')
        return str(top)

    def encrypt(self, z, account, out_path, on_status=None):
        self._go('encrypt', out_path)
        Path(out_path).write_bytes(b'own image')
        return out_path


class FakeGarlicSide:
    """GarlicSaves' side behind the worker: records what it was given."""

    def __init__(self):
        self.calls, self.stop = [], threading.Event()

    def decrypt(self, image, out_dir, on_status=None, **kw):
        self.calls.append(('decrypt', kw))
        top = Path(out_dir) / 'SARC0000'
        top.mkdir(parents=True, exist_ok=True)
        (top / 'save').write_bytes(b'garlic')
        if kw.get('check'):
            kw['check'](str(top))
        return str(top)

    def encrypt(self, z, account, out_path, on_status=None, **kw):
        self.calls.append(('encrypt', kw))
        Path(out_path).write_bytes(b'garlic image')
        return out_path


class CryptoFirst(unittest.TestCase):
    def make(self, own, side=None, first=True):
        self.events = []
        side = side or FakeGarlicSide()
        f = garlic.FailoverGarlic(own, side, notify=lambda op, phase, e: self.events.append((op, phase, type(e).__name__)),
                                  first=first)
        f.TICK = 0.01
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(__import__('shutil').rmtree, self.tmp, True)
        return f, side

    def test_the_worker_does_it_and_garlicsaves_is_never_asked(self):
        own = FakeOwn()
        f, side = self.make(own)
        progress = []
        top = f.decrypt('img', str(self.tmp / 'dec'), check=lambda p: None, on_progress=progress.append)
        self.assertEqual(Path(top), self.tmp / 'dec' / 'SARC0000')
        self.assertEqual(Path(top, 'save').read_bytes(), b'own')
        self.assertEqual(side.calls, [])
        self.assertEqual(self.events, [('decrypt', 'own', 'NoneType')])
        self.assertEqual(progress[0]['service'], 'worker')
        self.assertEqual(sorted(os.listdir(self.tmp / 'dec')), ['SARC0000'])       # its own path is gone
        out = f.encrypt('ws.zip', '0' * 16, str(self.tmp / 'img'))
        self.assertEqual(Path(out).read_bytes(), b'own image')
        self.assertEqual(sorted(os.listdir(self.tmp)), ['dec', 'img'])                # nothing else left behind

    def test_a_worker_that_fails_or_times_out_hands_the_job_to_garlicsaves(self):
        for error in (localworker.LocalNetworkError('network: none'),
                      localworker.LocalWorkerError('local worker: the job timed out after 600 s'),
                      localworker.LocalJobFailed('local worker: Cannot mount')):
            own = FakeOwn(error=error)
            f, side = self.make(own)
            check = []
            top = f.decrypt('img', str(self.tmp / ('d%d' % id(error))), check=check.append, on_progress=lambda i: None)
            self.assertEqual(Path(top, 'save').read_bytes(), b'garlic')
            self.assertEqual(side.calls[0][0], 'decrypt')
            self.assertEqual(check, [top])                     # GarlicSaves' copy is checked too
            self.assertFalse(Path(own.calls[0][1]).exists())      # the worker's own path is gone
            self.assertEqual([e[1] for e in self.events], ['start', 'done'])
            self.assertEqual(f.failovers['decrypt'], 1)

    def test_garlicsaves_race_behind_it_gets_the_check_and_the_progress(self):
        class Side(garlic.FailoverGarlic):
            def decrypt(self, *a, **k):
                self.got = k
                return FakeGarlicSide.decrypt(self.primary, *a)
        side = Side(FakeGarlicSide(), None)
        f, _ = self.make(FakeOwn(error=localworker.LocalNetworkError('network: none')), side)
        check, progress = (lambda p: None), (lambda i: None)
        f.decrypt('img', str(self.tmp / 'dec'), check=check, on_progress=progress)
        self.assertIs(side.got['check'], check)
        self.assertIs(side.got['on_progress'], progress)

    def test_a_copy_the_check_turns_down_goes_to_garlicsaves(self):
        own = FakeOwn()
        f, side = self.make(own)
        seen = []

        def check(path):
            seen.append(Path(path, 'save').read_bytes())
            if seen[-1] == b'own':
                raise ValueError('damaged')
        top = f.decrypt('img', str(self.tmp / 'dec'), check=check)
        self.assertEqual(seen, [b'own', b'garlic'])
        self.assertEqual(Path(top, 'save').read_bytes(), b'garlic')
        self.assertEqual(self.events[0][1:], ('start', 'ResultRefused'))

    def test_when_it_says_no_the_job_goes_to_garlicsaves_side_alone(self):
        own = FakeOwn()
        f, side = self.make(own, first=lambda: False)
        f.encrypt('ws.zip', '0' * 16, str(self.tmp / 'img'), check=lambda p: None)
        self.assertEqual(own.calls, [])
        self.assertEqual([c[0] for c in side.calls], ['encrypt'])
        self.assertEqual(self.events, [])

    def test_cancel_ends_the_wait_and_leaves_nothing(self):
        own = FakeOwn(delay=0.5)
        f, side = self.make(own)
        threading.Timer(0.1, side.stop.set).start()
        with self.assertRaises(garlic.Cancelled):
            f.decrypt('img', str(self.tmp / 'dec'))
        time.sleep(0.7)
        self.assertEqual(os.listdir(self.tmp / 'dec') if (self.tmp / 'dec').exists() else [], [])
        self.assertEqual(side.calls, [])

    def test_other_attributes_are_garlicsaves_sides(self):
        side = FakeGarlicSide()
        side.key = 'k'
        f, _ = self.make(FakeOwn(), side)
        self.assertEqual(f.key, 'k')
        self.assertIs(f.stop, side.stop)


class WithoutSignIn(AppCase):
    """No GarlicSaves sign-in and a worker that does the whole flow: pairing, downloads, saving edits and sending back
    are let through, and the worker is asked first whatever "use" says."""

    def test_the_jobs_are_let_through_and_the_page_isnt_sent_to_sign_in(self):
        self.official()
        with patch.object(app.G, 'key', None):
            self.assertFalse(app.own_alone())
            self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'busy'})
            self.assertTrue(app.own_alone())
            self.assertTrue(app.own_first_now())
            self.assertTrue(app.enc_crypto_ready())
            self.assertIs(app.enc_backend(), app._CRYPTO_FALLBACK)
            with patch.object(app, 'same_subnet', return_value=True):
                self.assertTrue(app.public_state()['ownPs5']['alone'])
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn('path in NEEDS_SIGNIN and not G.key and not own_alone()', src)
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('!st.garlic.signedIn && !st.ownPs5?.alone', js)

    def test_a_download_needs_the_worker_to_answer_first(self):
        self.official()
        self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'first'})
        with patch.object(app.G, 'key', None), patch.object(app.OWN, 'reachable', return_value=True), \
                patch.object(app.G, 'reachable', side_effect=AssertionError('GarlicSaves asked')):
            self.assertTrue(app.backend_reachable())


class KeyService(AppCase):
    """The key-service check before the delete step (garlicload-156) counts the user's worker as a key service."""

    def setUp(self):
        super().setUp()
        self.official()
        self.health = garlic.Health()
        for p in (patch.object(app.G, 'health', self.health), patch.object(app.G, 'limited_until', 0.0)):
            p.start()
            self.addCleanup(p.stop)

    def test_the_worker_answering_is_ready_even_while_garlicsaves_is_busy(self):
        helper = Helper(self, lambda peer: (peer.send(HELLO), peer.wait_for_close()))
        self.use({'mode': 'local', 'host': '127.0.0.1', 'keyPort': helper.key_port, 'jobPort': helper.job_port, 'use': 'busy'})
        self.health.keys(30.0, in_time=False)                   # GarlicSaves' last key request: "no worker free"
        with patch.object(app.G, 'reachable', side_effect=AssertionError('GarlicSaves asked')):
            self.assertEqual(app.key_service_check(), {'ready': True, 'why': None, 'seconds': None, 'worker': True})
        self.assertTrue(app.key_service_state()['ready'])
        self.assertEqual(helper.requests, [])

    def test_a_worker_that_doesnt_answer_leaves_it_to_garlicsaves(self):
        port = closed_port()
        self.use({'mode': 'local', 'host': '127.0.0.1', 'keyPort': port, 'jobPort': port, 'use': 'first'})
        with patch.object(app, 'backup_on', return_value=False), patch.object(app.G, 'key', 'k' * 32):
            self.health.keys(30.0, in_time=False)
            self.assertEqual(app.key_service_check(), {'ready': False, 'why': 'busy', 'seconds': None, 'worker': False})
            self.assertEqual(app.key_service_state()['why'], 'busy')     # its answer is remembered for a while
        with patch.object(app, 'backup_on', return_value=True), patch.object(app.G, 'key', 'k' * 32):
            self.assertTrue(app.key_service_check()['ready'])          # the relay behind GarlicSaves gives keys
        with patch.object(app.G, 'key', None):
            self.assertEqual(app.key_service_check(), {'ready': False, 'why': 'worker', 'seconds': None, 'worker': False})

    def test_without_a_worker_the_answers_are_as_before(self):
        with patch.object(app.G, 'reachable', return_value=False), patch.object(app, 'LOCAL_WORKER', None):
            self.assertEqual(app.key_service_check(), {'ready': False, 'why': 'unreachable', 'seconds': None})


class Status(AppCase):
    """Which service did each step: state.job.worker, the job log (Show details), state.job.crypto and the usage view."""

    def test_the_job_says_what_the_users_ps5_did(self):
        self.official()
        self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'first'})
        with patch.dict(app.JOB, {'status': 'running', 'log': [], 'kind': 'upload'}):
            app.key_line('Key service: your PS5 answered in 0.4 s (asked first)')
            app.own_first_notify('encrypt', 'own', None)
            app.own_first_notify('decrypt', 'start', localworker.LocalNetworkError(
                "network: no connection to the local worker's job port (connection refused)"))
            app.own_first_notify('decrypt', 'done', None)
            self.assertEqual(app.JOB['worker'], ['keys', 'encrypt'])
            self.assertFalse(app.JOB.get('keyBusy'))
            text = '\n'.join(l['m'] for l in app.JOB['log'])
        self.assertIn('Your PS5: encrypt finished', text)
        self.assertIn("Your PS5 couldn't decrypt this save (no connection to the local worker's job port (connection "
                      "refused)), so GarlicSaves is doing it", text)
        self.assertIn('GarlicSaves: decrypt finished', text)
        fo = app.failover_state()
        self.assertEqual((fo['kind'], fo['use'], fo['host'], fo['own']['keys'], fo['own']['encrypt']),
                         ('worker', 'first', '192.168.1.50', 1, 1))
        self.assertIn('toGarlic', fo)

    def test_the_page_names_the_worker_while_it_works(self):
        self.official()
        self.use({'mode': 'local', 'host': '192.168.1.50', 'use': 'busy'})
        with patch.dict(app.JOB, {'status': 'running', 'crypto': {}}):
            kw = app.crypto_kw('s', 'decrypt')
            kw['on_progress']({'service': 'backup', 'status': 'running'})
            self.assertEqual(app.JOB['crypto']['s']['service'], 'worker')
            kw['on_progress']({'service': 'both', 'status': 'queued'})
            self.assertEqual(app.JOB['crypto']['s']['service'], 'bothWorker')
            app.crypto_failover('decrypt', 'done', None)
            self.assertEqual(app.JOB['worker'], ['decrypt'])
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("c.service === 'worker' ? 'Your PS5 is working on it'", js)
        self.assertIn('${backupNote(job)}${workerNote(job)}', js)

    def test_a_new_job_starts_without_it(self):
        with patch.dict(app.JOB, {'status': 'idle', 'worker': ['keys']}):
            app.start_job('pair', lambda: None)
            app.JOB['status'] = 'idle'
            self.assertNotIn('worker', app.JOB)


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    WORDS = ['Use my own jailbroken PS5 (GarlicTransfer helper)', 'Use my own jailbroken PS5',
             'Your own PS5 works out the transfer keys, and can decrypt and encrypt saves, so GarlicSaves’ consoles have less to do. It needs GarlicTransfer’s helper running on that PS5, on the same home network as this computer.',
             'PS5 address', 'Key port', 'Job port', 'When to use it', 'Use it first',
             'GarlicSaves steps in only when your PS5 doesn’t answer or fails.', 'Only when GarlicSaves is busy',
             'GarlicSaves goes first, and your PS5 steps in when it is busy, slow or down.', 'Test connection', 'Testing…',
             'Your PS5 answered on both ports. GarlicTransfer’s helper is ready.',
             'Your PS5 didn’t answer as GarlicTransfer’s helper', 'Answered.',
             'The address wasn’t found. Check the PS5’s address.',
             'Nothing is listening there. Start GarlicTransfer’s helper on the PS5, and check the port.',
             'No answer. Check the PS5 is on, not in rest mode, and on the same network as this computer.',
             'This computer can’t reach that address. Check it is on the same network.',
             'It closed the connection before the helper said hello. Check the port.',
             'Something answered, but it didn’t greet like GarlicTransfer’s helper. Check the port.',
             'Something answered, but it isn’t GarlicTransfer’s helper for PS5. Check the port.',
             'Something answered, but not like GarlicTransfer’s helper. Check the port.',
             'Type your PS5’s IP address. The PS5 shows it in Settings, Network, Connection Status.',
             'Type the address only, without http:// or a slash.',
             'That isn’t an IP address or a computer name. Type the address only, without a port.',
             'That address isn’t on a home network. The helper isn’t encrypted, so Save Garage only uses it on your home network.',
             'The key port must be a whole number from {0} to {1}.', 'The job port must be a whole number from {0} to {1}.',
             'In use: Save Garage asks your PS5 first, and GarlicSaves steps in when it fails.',
             'In use: your PS5 steps in when GarlicSaves is busy, slow or down.',
             'This copy of Save Garage uses your PS5 for the transfer keys only, so decrypting and encrypting saves stay with GarlicSaves. With an official Save Garage download and the key file (Other platforms), your PS5 does those too.',
             'Saved. It is used from now on, no restart needed.',
             'The helper speaks plain TCP, without encryption or a password, so use it on your home network only.',
             'How to start the helper on your PS5 (GarlicTransfer’s README)',
             'Your own PS5 does the work, so you can carry on without signing in to GarlicSaves. Sign in too if you want GarlicSaves to step in when your PS5 can’t.',
             'Your PS5 is working on it', 'Trying your PS5 too',
             'Your own PS5 did part of this job. Show details says which steps.',
             'Your PS5’s helper isn’t answering',
             'Check GarlicTransfer’s helper is still running on your PS5, or sign in to GarlicSaves so it can step in.']

    def test_new_words_in_every_language(self):
        for w in self.WORDS:
            self.assertIn(w.replace('{0}', '1').replace('{1}', '65535'), self.JS, w)   # the page's words
        for lang in LANGS:
            table = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text('utf-8'))
            for w in self.WORDS:
                self.assertIn(w, table, (lang, w))
                self.assertTrue(table[w].strip(), (lang, w))
                self.assertNotIn(chr(0x2014), table[w])
                self.assertEqual(sorted(re.findall(r'\{\d\}', w)), sorted(re.findall(r'\{\d\}', table[w])), (lang, w))

    def test_no_em_dash_in_the_new_words(self):
        for w in self.WORDS:
            self.assertNotIn(chr(0x2014), w)

    def test_the_form_and_its_calls(self):
        self.assertIn("api('/api/worker/test', form())", self.JS)
        self.assertIn("api('/api/worker/settings', {on: true, ...form(), use: v.use === 'busy' ? 'busy' : 'first'})", self.JS)
        self.assertIn("api('/api/worker/settings', {on: false})", self.JS)
        self.assertIn('${ownFold(st)}', self.JS)
        self.assertIn("const GT_README = 'https://github.com/earthonion/GarlicTransfer#readme';", self.JS)


if __name__ == '__main__':
    unittest.main()
