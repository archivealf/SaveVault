"""The Save Garage CLIENT side of the volunteer PS5 pool (poolclient-156): per-install tokens (installtoken), the pool
key/crypt services and their signing (relayworker.PoolWorker/PoolCrypto), consent gating and routing (poolrouting),
and that with the pool off the behaviour is byte-for-byte today's. A fake pool coordinator stands in for
pool.savegarage.dev on 127.0.0.1: it verifies the shared-token or per-install signature exactly as the real relay
would, issues a deterministic per-install token on enrol, and never touches the network beyond localhost."""
import hashlib
import hmac
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic
import installtoken
import poolrouting
import relayworker

SHARED = 'a' * 64                 # the shared release token (relay.token)
OTHER = 'c' * 64                  # a different release token (a rotation)
KEY = b'K' * 40                   # the 40-byte key material the pool returns for ppr_derive
IMAGE = b'\x00PS5SAVE' + b'\x11' * 0x2000     # a fake encrypt/resign result (>= 0x1000, not a ZIP)


def issue(shared, iid):
    """The per-install token the fake coordinator hands out for an install: deterministic from the shared token and the
    install id, so the fake needs no state. 64 hex."""
    return hmac.new(bytes.fromhex(shared), ('install:' + iid).encode(), hashlib.sha256).hexdigest()


class FakePool(http.server.BaseHTTPRequestHandler):
    shared = SHARED

    def log_message(self, *a):
        pass

    def _verify(self, message, when, auth, iid):
        """Check the HMAC as the coordinator would. `message` is already the full canonical bytes the client signs (for
        keys and enrol the body followed by the timestamp; for crypt the crypt_message, which carries the timestamp
        inside it). Per-install requests fold the install line in and key the HMAC with the per-install token."""
        if not (when.isdigit() and abs(time.time() - int(when)) <= relayworker.TIME_WINDOW):
            return None                                     # the time: this computer's clock
        if iid:
            token = issue(self.shared, iid)
            signed = installtoken.Signer.PREFIX + iid.encode() + b'\n' + message
        else:
            token, signed = self.shared, message
        return hmac.compare_digest(auth, hmac.new(bytes.fromhex(token), signed, hashlib.sha256).hexdigest())

    def do_GET(self):
        if self.path.endswith('/status'):
            body = json.dumps({'crypt': 'idle'}).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
            return
        self.send_response(404); self.end_headers()

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        when = self.headers.get('X-SG-Time', '')
        auth = self.headers.get('X-SG-Auth', '')
        iid = self.headers.get('X-SG-Install', '')
        if self.path.endswith('/enroll'):
            # enrolment is signed with the SHARED token only, never per-install (there is no per-install token yet)
            ok = self._verify(body + when.encode(), when, auth, '')
            eid = self.headers.get('X-SG-Enroll', '')
            if ok is None:
                return self._status(401)
            if not ok or not installtoken.INSTALL_RE.match(eid or ''):
                return self._status(403)
            out = json.dumps({'install_id': eid, 'token': issue(self.shared, eid)}).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)
            return
        if self.path.endswith('/keys'):
            message = body + when.encode()
            ok = self._verify(message, when, auth, iid)
            if ok is None:
                return self._status(401)
            if not ok or len(body) != 32:
                return self._status(403)
            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(KEY))); self.end_headers(); self.wfile.write(KEY)
            return
        if self.path.endswith('/crypt'):
            op = self.headers.get('X-SG-Op', '')
            name = self.headers.get('X-SG-Name', '')
            account = self.headers.get('X-SG-Account', '')
            digest = hashlib.sha256(body).hexdigest()
            message = relayworker.crypt_message(op, name, account, int(when) if when.isdigit() else 0, digest)
            ok = self._verify(message, when, auth, iid)
            if ok is None:
                return self._status(401)
            if not ok:
                return self._status(403)
            out = IMAGE
            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)
            return
        self._status(404)

    def _status(self, code):
        self.send_response(code); self.end_headers()


class PoolServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FakePool)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = 'http://127.0.0.1:%d' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()


# ----------------------------------------------------------------- per-install token (installtoken) ----------------
class Signing(unittest.TestCase):
    def test_shared_signing_is_byte_for_byte_todays(self):
        # a Signer with no install id signs exactly as relayworker.sign did before (migration: today's relay accepts it)
        s = installtoken.Signer(SHARED)
        when = 1700000000
        body = b'\x00' * 16 + b'\x11' * 16
        self.assertEqual(s.sign(body + str(when).encode()), relayworker.sign(SHARED, body, when))
        self.assertEqual(s.headers(), {})

    def test_per_install_signing_differs_and_carries_the_install_id(self):
        iid = 'd' * 32
        s = installtoken.Signer(issue(SHARED, iid), iid)
        when = 1700000000
        body = b'\x00' * 16 + b'\x11' * 16
        self.assertNotEqual(s.sign(body + str(when).encode()), relayworker.sign(SHARED, body, when))
        self.assertEqual(s.headers(), {'X-SG-Install': iid})

    def test_install_id_is_stable_and_private(self):
        tmp = tempfile.mkdtemp()
        a = installtoken.install_id(tmp)
        self.assertTrue(installtoken.INSTALL_RE.match(a))
        self.assertEqual(a, installtoken.install_id(tmp))                 # made once, kept
        if os.name != 'nt':
            self.assertEqual(os.stat(Path(tmp) / installtoken.INSTALL_FILE).st_mode & 0o077, 0)


class Provider(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_before_enrol_signs_with_the_shared_token(self):
        p = installtoken.TokenProvider(SHARED, self.tmp)
        self.assertTrue(p.available())
        self.assertFalse(p.enrolled())
        s = p.signer()
        self.assertIsNone(s.install_id)                                  # migration: the shared token, no install id
        self.assertEqual(s.token, SHARED)

    def test_after_store_signs_per_install(self):
        p = installtoken.TokenProvider(SHARED, self.tmp)
        tok = issue(SHARED, p.install_id())
        self.assertTrue(p.store(tok))
        self.assertTrue(p.enrolled())
        s = p.signer()
        self.assertEqual(s.token, tok)
        self.assertEqual(s.install_id, p.install_id())

    def test_a_token_rotation_falls_back_to_the_shared_token(self):
        # the stored per-install token was issued against SHARED; a build that now carries OTHER re-enrols (falls back)
        p = installtoken.TokenProvider(SHARED, self.tmp)
        p.store(issue(SHARED, p.install_id()))
        p2 = installtoken.TokenProvider(OTHER, self.tmp)
        self.assertFalse(p2.enrolled())
        self.assertIsNone(p2.signer().install_id)
        self.assertEqual(p2.signer().token, OTHER)

    def test_forget_drops_the_per_install_token(self):
        p = installtoken.TokenProvider(SHARED, self.tmp)
        p.store(issue(SHARED, p.install_id()))
        p.forget()
        self.assertFalse(p.enrolled())
        self.assertIsNone(p.signer().install_id)

    def test_no_shared_token_means_no_signer(self):
        p = installtoken.TokenProvider(None, self.tmp)
        self.assertFalse(p.available())
        self.assertFalse(p.signer().available())


class Enrol(PoolServer):
    def test_enrol_obtains_and_stores_a_per_install_token(self):
        p = installtoken.TokenProvider(SHARED, self.tmp, enroll_url=self.base + '/relay/enroll')
        self.assertTrue(p.ensure(version='1.56.0'))
        self.assertTrue(p.enrolled())
        self.assertEqual(p.signer().token, issue(SHARED, p.install_id()))

    def test_enrol_is_a_no_op_without_a_coordinator_url(self):
        p = installtoken.TokenProvider(SHARED, self.tmp, enroll_url=None)
        self.assertFalse(p.ensure())                                     # migration: keeps the shared token
        self.assertFalse(p.enrolled())

    def test_a_wrong_shared_token_cannot_enrol(self):
        p = installtoken.TokenProvider(OTHER, self.tmp, enroll_url=self.base + '/relay/enroll')
        with self.assertRaises(OSError):
            installtoken.enroll(OTHER, p.install_id(), self.base + '/relay/enroll')
        self.assertFalse(p.ensure())                                     # best effort: never raises, stays unenrolled


# ----------------------------------------------------------------- the pool services over the fake coordinator -------
class PoolKeys(PoolServer):
    def worker(self, signer):
        return relayworker.PoolWorker(url=self.base + '/relay/keys', token=SHARED, version='1.56.0', signer=signer)

    def test_keys_with_the_shared_token(self):
        self.assertEqual(self.worker(installtoken.Signer(SHARED)).derive('00' * 16, '11' * 16), KEY)

    def test_keys_with_a_per_install_token(self):
        p = installtoken.TokenProvider(SHARED, self.tmp)
        p.store(issue(SHARED, p.install_id()))
        self.assertEqual(self.worker(p.signer()).derive('00' * 16, '11' * 16), KEY)

    def test_the_service_name_is_a_community_console(self):
        self.assertIn('community console', relayworker.PoolWorker(token=SHARED).SERVICE)


class PoolCryptHTTP(PoolServer):
    def crypto(self, signer):
        return relayworker.PoolCrypto(url=self.base + '/relay/crypt', token=SHARED, version='1.56.0', signer=signer)

    def test_resign_through_the_pool_signs_and_returns_an_image(self):
        src = Path(self.tmp) / 'SAVE'
        src.write_bytes(b'\x7f' * 0x3000)
        out = Path(self.tmp) / 'out.bin'
        got = self.crypto(installtoken.Signer(SHARED)).resign(str(src), 'ab' * 8, str(out))
        self.assertEqual(Path(got).read_bytes(), IMAGE)

    def test_status_is_read_without_a_save(self):
        self.assertEqual(self.crypto(installtoken.Signer(SHARED)).status(), 'idle')


# ----------------------------------------------------------------- consent gating and routing (poolrouting) ---------
class FakeKeys:
    SERVICE = 'fake'

    def __init__(self, service, out=None, fail=None):
        self.SERVICE, self.out, self.fail, self.calls = service, out, fail, 0

    def available(self):
        return True

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None):
        self.calls += 1
        if self.fail is not None:
            raise self.fail
        return self.out


class FakeCrypt:
    STOPPABLE = True
    BUSY_TRIES = 4

    def __init__(self, service, out=None, fail=None):
        self.SERVICE, self.out, self.fail, self.calls = service, out, fail, 0

    def available(self):
        return True

    def status(self):
        return 'idle'

    def decrypt(self, image_path, out_dir, on_status=None, *, busy_tries=None, stop=None):
        self.calls += 1
        if self.fail is not None:
            raise self.fail
        return self.out


class Consent(unittest.TestCase):
    def test_keys_reach_the_pool_only_with_keys_consent(self):
        allow = {'on': False}
        pool = FakeKeys('a community console in the Save Garage pool', out=KEY)
        maint = FakeKeys('the Save Garage relay', out=b'M' * 40)
        chain = poolrouting.KeyChain([poolrouting.Member(pool, lambda: allow['on']),
                                      poolrouting.Member(maint, lambda: True)])
        # consent off: the pool is skipped, the maintainer relay answers, and the pool was never asked
        self.assertEqual(chain.derive('00' * 16, '11' * 16), b'M' * 40)
        self.assertEqual(pool.calls, 0)
        # consent on: the pool is tried first
        allow['on'] = True
        self.assertEqual(chain.derive('00' * 16, '11' * 16), KEY)
        self.assertEqual(pool.calls, 1)
        self.assertIn('community console', chain.SERVICE)

    def test_a_save_reaches_the_pool_only_with_crypt_consent(self):
        allow = {'on': False}
        pool = FakeCrypt('a community console in the Save Garage pool', out='pool.bin')
        maint = FakeCrypt("Save Garage's backup service", out='maint.bin')
        chain = poolrouting.CryptChain([poolrouting.Member(pool, lambda: allow['on']),
                                        poolrouting.Member(maint, lambda: True)])
        self.assertEqual(chain.decrypt('img', '/out'), 'maint.bin')
        self.assertEqual(pool.calls, 0)                                  # no save to the pool without crypt consent
        allow['on'] = True
        self.assertEqual(chain.decrypt('img', '/out'), 'pool.bin')
        self.assertEqual(pool.calls, 1)

    def test_keys_consent_does_not_open_crypt(self):
        # the two consents are independent: keys on, crypt off -> keys route to the pool, saves do not
        import app
        with unittest.mock.patch.dict(app.CFG, {app.POOL_SETTING: {'keys': True}}, clear=False):
            self.assertTrue(app.pool_keys_allowed())
            self.assertFalse(app.pool_crypt_allowed())

    def test_both_consents_off_by_default(self):
        import app
        cfg = {k: v for k, v in app.CFG.items() if k != app.POOL_SETTING}
        with unittest.mock.patch.object(app, 'CFG', cfg):
            self.assertFalse(app.pool_keys_allowed())
            self.assertFalse(app.pool_crypt_allowed())


class DeleteStepGate(unittest.TestCase):
    """IH1: the Send-back "safe to delete your PS5 save" gate (key_service_check -> key_fallback_ready) must NOT promise
    keys on pool keys-consent alone. The pool is best-effort and fails safe to GarlicSaves, and PoolWorker.available()
    only checks a token exists, never that a keys worker is online, so consent is no guarantee keys can be obtained. The
    gate must exclude the pool and fall through to the GarlicSaves reachability probe. The own-worker and maintainer
    relay behaviour is unchanged."""

    def setUp(self):
        import app
        self.app = app
        self.health = garlic.Health()
        pool = object()                 # a pool keys service exists (official build) but nothing is reachable
        self.ctx = [unittest.mock.patch.object(app, 'OWN', None),
                    unittest.mock.patch.object(app, 'LOCAL_WORKER', None),
                    unittest.mock.patch.object(app, 'POOL_KEYS', pool),
                    unittest.mock.patch.dict(app.RELAY, {'r': None}),
                    unittest.mock.patch.object(app.G, 'health', self.health),
                    unittest.mock.patch.object(app.G, 'limited_until', 0.0),
                    unittest.mock.patch.object(app.G, 'reach_stats', None),   # 1.60.0: stats an earlier test cached
                    unittest.mock.patch.dict(app.CFG, {app.POOL_SETTING: {'keys': True}}, clear=False)]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])

    def test_pool_keys_consent_alone_does_not_make_the_gate_ready(self):
        app = self.app
        self.assertTrue(app.pool_keys_allowed())            # consent is on
        self.assertFalse(app.key_fallback_ready())          # yet the pool is not a ready key fallback on consent alone
        # GarlicSaves unreachable and nothing else can serve: the gate must NOT say ready, it reports unreachable
        with unittest.mock.patch.object(app.G, 'reachable', return_value=False):
            self.assertEqual(app.key_service_check(), {'ready': False, 'why': 'unreachable', 'seconds': None})

    def test_with_garlicsaves_reachable_the_gate_is_ready_as_before(self):
        app = self.app
        with unittest.mock.patch.object(app.G, 'reachable', return_value=True):
            self.assertEqual(app.key_service_check(), {'ready': True, 'why': None, 'seconds': None})

    def test_pool_consent_does_not_hide_a_busy_garlicsaves(self):
        app = self.app
        self.health.keys(30.0, in_time=False)               # GarlicSaves' last key request: "no worker free"
        self.assertEqual(app.key_service_check()['why'], 'busy')

    def test_the_maintainer_relay_still_makes_the_gate_ready(self):
        # unchanged #200 behaviour: a non-own maintainer key relay with the backup switch on is a ready key fallback
        app = self.app
        with unittest.mock.patch.object(app, 'LOCAL_WORKER', object()), \
                unittest.mock.patch.object(app, 'key_backup_allowed', return_value=True):
            self.assertTrue(app.key_fallback_ready())


class Routing(unittest.TestCase):
    def test_order_and_failover(self):
        # the first open member that answers wins; one that cannot serve hands on to the next
        pool = FakeKeys('pool', fail=garlic.Unavailable(503))
        maint = FakeKeys('the Save Garage relay', out=KEY)
        chain = poolrouting.KeyChain([poolrouting.Member(pool, lambda: True),
                                      poolrouting.Member(maint, lambda: True)])
        self.assertEqual(chain.derive('00' * 16, '11' * 16), KEY)
        self.assertEqual((pool.calls, maint.calls), (1, 1))

    def test_a_wrong_clock_stops_the_chain(self):
        # a clock refusal is this computer's clock, the same for every member, so the chain does not try the next
        pool = FakeKeys('pool', fail=garlic.ClockRefused('clock'))
        maint = FakeKeys('the Save Garage relay', out=KEY)
        chain = poolrouting.KeyChain([poolrouting.Member(pool, lambda: True),
                                      poolrouting.Member(maint, lambda: True)])
        with self.assertRaises(garlic.ClockRefused):
            chain.derive('00' * 16, '11' * 16)
        self.assertEqual(maint.calls, 0)

    def test_single_member_chain_forwards_unchanged(self):
        # byte-for-byte: with the pool off and only the maintainer left, the chain just forwards to it
        maint = FakeKeys('the Save Garage relay', out=KEY)
        chain = poolrouting.KeyChain([poolrouting.Member(maint, lambda: True)])
        self.assertEqual(chain.derive('00' * 16, '11' * 16, timeout=20), KEY)
        self.assertEqual(maint.calls, 1)
        self.assertTrue(chain.any_allowed())

    def test_closed_chain_is_not_allowed(self):
        maint = FakeKeys('the Save Garage relay', out=KEY)
        chain = poolrouting.KeyChain([poolrouting.Member(maint, lambda: False)])
        self.assertFalse(chain.any_allowed())
        with self.assertRaises(garlic.NotSignedIn):
            chain.derive('00' * 16, '11' * 16)

    def test_service_name_before_a_run_is_the_first_open_member(self):
        # pool off: the chain names the maintainer backup (the member that will actually serve), not the gated-off pool
        allow = {'on': False}
        pool = FakeCrypt('a community console in the Save Garage pool')
        maint = FakeCrypt("Save Garage's backup service")
        chain = poolrouting.CryptChain([poolrouting.Member(pool, lambda: allow['on']),
                                        poolrouting.Member(maint, lambda: True)])
        self.assertEqual(chain.SERVICE, "Save Garage's backup service")
        allow['on'] = True
        self.assertEqual(chain.SERVICE, 'a community console in the Save Garage pool')

    def test_crypt_chain_drops_kwargs_a_member_cannot_take(self):
        # a LocalWorker-like member takes neither stop nor busy_tries; the chain must not pass them
        class OwnWorker:
            def __init__(self):
                self.kw = None
            def available(self):
                return True
            def decrypt(self, image_path, out_dir, on_status=None):
                self.kw = (image_path, out_dir, on_status)
                return 'own'
        own = OwnWorker()
        chain = poolrouting.CryptChain([poolrouting.Member(own, lambda: True)])
        self.assertEqual(chain.decrypt('img', '/out', busy_tries=1, stop=object()), 'own')
        self.assertEqual(chain.STOPPABLE, False)                         # a worker that cannot be cancelled


if __name__ == '__main__':
    import unittest.mock
    unittest.main()
