"""The engine changes Save Garage for Android and for iPhone need, each of which does nothing on a computer unless a
setting asks for it (so both apps build from this engine, unpatched):

- SAVEGARAGE_DATA names the data folder.
- SAVEGARAGE_DT_PORT, _DT_DATA_PORT and _DT_DISCOVERY_PORT name the Data Transfer ports (Android apps can't listen
  below 1024); with a discovery port other than 1006, or SAVEGARAGE_DT_ANNOUNCE=1, the pairing and the send-back announce
  themselves (DT_ANNOUNCE). SAVEGARAGE_DT_ADVERTISE pins the send-back's data address.
- SAVEGARAGE_PSN_ACCOUNT_ID (Experimental) stands in for a pairing: the prefix is SHA-256 of the 8-byte account ID.
- SAVEGARAGE_NETIFS=1: this device's addresses from getifaddrs() (engine/netifs.py), in app.local_ipv4s() and in
  dt_source.adapter_addresses() (no psutil on a phone).
- SHELL_OPEN lets the host app show a folder its own way.
- dt_pair takes commandPort, discoveryPort and announce, answers the PS5 without hearing its search, and stops
  announcing when the pairing ends.
- engine/curlshim.py answers curl's command lines only with SAVEGARAGE_HTTP=python, with TLS checked as curl does.
- engine/inproc.py (SAVEGARAGE_INPROC=1) runs the PS5 tools as threads: the engine's own pairing runs with process
  creation switched off.
- dt_source never tells the PS5 the 192.168.0.111 placeholder when no search was heard, and a pinned data address works
  for a PS5 that asks for the newer console info (IPv6 pinned: given; IPv4 pinned: the legacy info, as Send over IPv4)."""
import datetime
import hashlib
import http.server
import io
import ipaddress
import json
import os
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'vendor'), str(ROOT / 'engine' / 'workers'), str(ROOT / 'engine')]
PATHS = [str(ROOT / 'vendor'), str(ROOT / 'engine' / 'workers'), str(ROOT / 'engine')]


def clean_env(env):
    """This environment without any SAVEGARAGE_ or DT_ setting the test run may carry, plus env."""
    full = {k: v for k, v in os.environ.items() if not k.startswith(('SAVEGARAGE_', 'DT_'))}
    full.update(env)
    return full


def run_python(env, script, timeout=120):
    """Run script in a fresh interpreter (these settings are read at import); its last line of output, as JSON."""
    out = subprocess.run([sys.executable, '-c', 'import sys; sys.path[:0] = %r\n' % PATHS + script], env=clean_env(env),
                         capture_output=True, text=True, timeout=timeout, cwd=str(ROOT))
    if out.returncode:
        raise AssertionError(out.stdout[-2000:] + out.stderr[-3000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


def engine_values(env, code):
    return run_python(env, 'import json, app\nprint(json.dumps(%s))' % code)


def free_ports(n=2):
    """n free ports on 127.0.0.1 (a UDP one first, then TCP ones)."""
    found = []
    for i in range(n):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM if i == 0 else socket.SOCK_STREAM)
        s.bind(('127.0.0.1', 0))
        found.append(s.getsockname()[1])
        s.close()
    return found


# ------------------------------------------------------------------ settings
class Settings(unittest.TestCase):
    def test_a_computer_sets_nothing_and_nothing_changes(self):
        got = engine_values({}, "[app.DT_PORTS, app.DT_ANNOUNCE == app.MAC, app.DT_ADVERTISE, app.NETIFS, app.INPROC, "
                                "app.PY == sys.executable, app.PSN_ACCOUNT_PREFIX, app.SHELL_OPEN, "
                                "app.garlic.subprocess is __import__('subprocess'), str(app.DATA) == str(app.ROOT / 'data'), "
                                "'inproc' in sys.modules]")
        self.assertEqual(got, [{'command': 1004, 'data': 1005, 'discovery': 1006}, True, '', False, False, True, None,
                               None, True, True, False])

    def test_ports_and_data_folder(self):
        with tempfile.TemporaryDirectory() as d:
            got = engine_values({'SAVEGARAGE_DATA': d, 'SAVEGARAGE_DT_PORT': '41004', 'SAVEGARAGE_DT_DATA_PORT': '41005',
                                 'SAVEGARAGE_DT_DISCOVERY_PORT': '41006'}, "[str(app.DATA), app.DT_PORTS, app.DT_ANNOUNCE]")
            self.assertEqual(got, [d, {'command': 41004, 'data': 41005, 'discovery': 41006}, True])

    def test_announce_follows_the_discovery_port_or_the_setting(self):
        got = engine_values({'SAVEGARAGE_DT_PORT': '41004', 'SAVEGARAGE_DT_DATA_PORT': '41005'},
                            "[app.DT_PORTS, app.DT_ANNOUNCE == app.MAC]")
        self.assertEqual(got, [{'command': 41004, 'data': 41005, 'discovery': 1006}, True])
        self.assertTrue(engine_values({'SAVEGARAGE_DT_ANNOUNCE': '1'}, "app.DT_ANNOUNCE"))

    def test_pinned_data_address(self):
        self.assertEqual(engine_values({'SAVEGARAGE_DT_ADVERTISE': ' 10.78.0.10 '}, "app.DT_ADVERTISE"), '10.78.0.10')
        self.assertEqual(engine_values({'SAVEGARAGE_DT_ADVERTISE': 'fd78::10'}, "app.DT_ADVERTISE"), 'fd78::10')
        self.assertEqual(engine_values({'SAVEGARAGE_DT_ADVERTISE': 'not an address'}, "app.DT_ADVERTISE"), '')

    def test_mobile_switches(self):
        got = engine_values({'SAVEGARAGE_NETIFS': '1', 'SAVEGARAGE_HTTP': 'python'},
                            "[app.NETIFS, type(app.garlic.subprocess).__name__]")
        self.assertEqual(got, [True, 'Subprocess'])

    def test_account_id_pairs_with_the_hash_the_ps5_sends(self):
        from poc.dt_backend import power_request_prefix
        import app
        for v in ('1', '1234567890123456789', str((1 << 64) - 1)):
            self.assertEqual(app.account_prefix(v), power_request_prefix(v))
            self.assertEqual(app.account_prefix(v), hashlib.sha256(int(v).to_bytes(8, 'big')).digest())
        for bad in ('', None, 'abc', '-1', str(1 << 64), '12 34'):
            self.assertIsNone(app.account_prefix(bad))

    def test_account_id_makes_the_console_paired(self):
        with tempfile.TemporaryDirectory() as d:
            code = ("(app.STATE.update(console={'host': '192.0.2.5', 'name': 'PS5', 'hostId': 'AABBCCDDEEFF', 'firmware': '0A4F0000'}),"
                    " app.refresh_paired(), [app.STATE['paired'], app.prefix_path().read_bytes().hex()])[-1]")
            got = engine_values({'SAVEGARAGE_DATA': d, 'SAVEGARAGE_PSN_ACCOUNT_ID': '1234567890123456789'}, code)
            self.assertEqual(got, [True, hashlib.sha256((1234567890123456789).to_bytes(8, 'big')).hexdigest()])
            got = engine_values({'SAVEGARAGE_DATA': tempfile.mkdtemp(dir=d)}, code.replace("app.prefix_path().read_bytes().hex()", "None"))
            self.assertEqual(got, [False, None])


# ------------------------------------------------------------------ the ports and settings reach the tools
CONSOLE = {'host': '192.0.2.5', 'name': 'PS5', 'hostId': 'AABBCCDDEEFF', 'firmware': '0A4F0000'}


class Jobs(unittest.TestCase):
    def pair_options(self, **settings):
        import app
        got = {}

        class Done:
            stdout = iter(['{"type": "paired"}\n'])

            def wait(self):
                return 0

        def fake_spawn(args, env=None, stdin_text=None):
            got.update(json.loads(stdin_text))
            return Done()
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            for name, value in dict(dict(DATA=Path(d), spawn=fake_spawn, relay=lambda: SimpleNamespace(port=1),
                                         refresh_paired=lambda: None, stage=lambda *a: None), **settings).items():
                stack.enter_context(patch.object(app, name, value))
            stack.enter_context(patch.dict(app.STATE, {'console': dict(CONSOLE)}))
            app.job_pair()
        return got

    def test_job_pair_passes_the_ports(self):
        got = self.pair_options(DT_PORTS={'command': 41004, 'data': 41005, 'discovery': 41006}, DT_ANNOUNCE=True, MAC=False)
        self.assertEqual((got['commandPort'], got['discoveryPort'], got['announce']), (41004, 41006, True))

    def test_job_pair_on_a_computer_is_unchanged(self):
        got = self.pair_options(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=False, MAC=False)
        self.assertFalse({'commandPort', 'discoveryPort', 'announce'} & set(got))

    def upload_env(self, **settings):
        """job_upload's environment for the send-back tool (as tests/test_user_registry.py's send_back)."""
        import app
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            session = Path(d) / 'session'
            (session / 'upload').mkdir(parents=True)
            (session / 'upload' / 'generated-upload-manifest.json').write_text(
                json.dumps({'1': {'files': [{'path': 'a', 'size': 8}]}}))
            stack.enter_context(patch.dict(app.STATE, {
                'session': str(session), 'console': dict(CONSOLE), 'title': 'game', 'slots': [],
                'user': {'name': 'Player', 'id': '10000001'}, 'entryId': 1}))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'stage', 'log'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app.slotreuse, 'invalidate_group'))
            for name, value in settings.items():
                stack.enter_context(patch.object(app, name, value))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=[])))
            with self.assertRaises(app.Fail):
                app.job_upload()
        return spawn.call_args.kwargs['env']

    def test_job_upload_passes_the_ports_announce_and_pin(self):
        env = self.upload_env(DT_PORTS={'command': 41004, 'data': 41005, 'discovery': 41006}, DT_ANNOUNCE=True,
                              DT_ADVERTISE='10.78.0.10')
        self.assertEqual([env[k] for k in ('DT_PORT', 'DT_DATA_PORT', 'DT_DISCOVERY_PORT', 'DT_CONSOLE_IP', 'DT_ADVERTISE')],
                         ['41004', '41005', '41006', '192.0.2.5', '10.78.0.10'])

    def test_job_upload_on_a_computer_is_unchanged(self):
        import app
        env = self.upload_env(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=app.MAC,
                              DT_ADVERTISE='')
        self.assertEqual([env[k] for k in ('DT_PORT', 'DT_DATA_PORT', 'DT_DISCOVERY_PORT')], ['1004', '1005', '1006'])
        self.assertNotIn('DT_ADVERTISE', env)
        self.assertEqual('DT_CONSOLE_IP' in env, app.MAC)


# ------------------------------------------------------------------ this device's addresses
class Host(unittest.TestCase):
    def test_local_ipv4s_asks_the_interfaces_when_asked(self):
        import app
        with patch.object(app, 'NETIFS', True), patch.object(app, 'MAC', False), \
                patch('socket.gethostbyname_ex', side_effect=socket.gaierror(7, 'No address associated with hostname')), \
                patch('netifs.ipv4_with_broadcast', return_value=[('192.168.1.20', '192.168.1.255')]):
            self.assertEqual(app.local_ipv4s(), [('192.168.1.20', '192.168.1.255')])
        with patch.object(app, 'NETIFS', True), patch.object(app, 'MAC', False), \
                patch('socket.gethostbyname_ex', return_value=('localhost', [], ['127.0.0.1'])), \
                patch('netifs.ipv4_with_broadcast', side_effect=OSError('no getifaddrs')):
            self.assertEqual(app.local_ipv4s(), [('127.0.0.1', '127.0.0.255')])

    def test_local_ipv4s_on_a_computer_is_unchanged(self):
        import app
        with patch.object(app, 'NETIFS', False), patch.object(app, 'MAC', False), \
                patch('socket.gethostbyname_ex', return_value=('pc', [], ['127.0.1.1'])), \
                patch('netifs.ipv4_with_broadcast') as asked:
            self.assertEqual(app.local_ipv4s(), [('127.0.1.1', '127.0.1.255')])
        asked.assert_not_called()

    def test_netifs_matches_psutil(self):
        import netifs
        try:
            import psutil
        except ImportError:
            self.skipTest('psutil not installed')
        ours = {n: sorted(a.address for a in rows) for n, rows in netifs.addresses().items()}
        theirs = {n: sorted(a.address for a in rows if a.family in (socket.AF_INET, socket.AF_INET6))
                  for n, rows in psutil.net_if_addrs().items()}
        self.assertEqual(ours, {k: v for k, v in theirs.items() if v})

    def test_netifs_broadcast_and_loopback(self):
        import netifs
        rows = {'lo': [netifs.Address(socket.AF_INET, '127.0.0.1', '255.0.0.0', None)],
                'wlan0': [netifs.Address(socket.AF_INET, '10.1.2.3', '255.255.0.0', None),
                          netifs.Address(socket.AF_INET6, 'fe80::1%wlan0', 'ffff:ffff:ffff:ffff::', None)],
                'eth0': [netifs.Address(socket.AF_INET, '192.168.5.9', '255.255.255.0', '192.168.5.255')]}
        with patch.object(netifs, 'addresses', return_value=rows):
            self.assertEqual(sorted(netifs.ipv4_with_broadcast()), [('10.1.2.3', '10.1.255.255'), ('192.168.5.9', '192.168.5.255')])
        own = netifs.addresses()
        self.assertTrue(any(a.address == '127.0.0.1' for rows in own.values() for a in rows))

    ADAPTERS = ("import builtins, json\nreal = builtins.__import__\n"
                "def no_psutil(name, *a, **k):\n"
                "    if name == 'psutil': raise ImportError('no psutil')\n"
                "    return real(name, *a, **k)\n"
                "builtins.__import__ = no_psutil\n"
                "from poc import dt_source\nimport netifs\n"
                "try:\n    got = dt_source.adapter_addresses()\nexcept ValueError as e:\n    got = str(e)\n"
                "print(json.dumps([got, {n: [a.address for a in rows] for n, rows in netifs.addresses().items()}]))\n")

    def test_adapter_addresses_without_psutil(self):
        got, own = run_python({'SAVEGARAGE_NETIFS': '1'}, self.ADAPTERS)
        self.assertEqual(got, own)

    def test_adapter_addresses_without_psutil_on_a_computer_is_unchanged(self):
        got, own = run_python({}, self.ADAPTERS)
        self.assertIn('the psutil package is missing', got)

    def test_shell_open_replaces_the_file_manager(self):
        import app
        seen = []
        with patch.object(app, 'SHELL_OPEN', seen.append), patch('subprocess.run') as run:
            app.open_folder('/some/folder')
        self.assertEqual(seen, ['/some/folder'])
        run.assert_not_called()


# ------------------------------------------------------------------ the curl shim
def make_certs(folder):
    """A test CA and three server certificates it signed, for 127.0.0.1: valid, expired, and for another host name."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    now = datetime.datetime.now(datetime.timezone.utc)
    day = datetime.timedelta(days=1)

    def name(cn):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = (x509.CertificateBuilder().subject_name(name('Save Garage test CA')).issuer_name(name('Save Garage test CA'))
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - 30 * day).not_valid_after(now + 30 * day)
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
                                       key_encipherment=False, data_encipherment=False, key_agreement=False,
                                       encipher_only=False, decipher_only=False), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))
    (folder / 'ca.pem').write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    paths = {}
    for kind, host, start, end in (('valid', '127.0.0.1', now - day, now + 10 * day),
                                   ('expired', '127.0.0.1', now - 10 * day, now - day),
                                   ('otherhost', 'example.invalid', now - day, now + 10 * day)):
        key = ec.generate_private_key(ec.SECP256R1())
        san = x509.IPAddress(ipaddress.ip_address(host)) if host[0].isdigit() else x509.DNSName(host)
        cert = (x509.CertificateBuilder().subject_name(name(host)).issuer_name(ca.subject).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(end)
                .add_extension(x509.SubjectAlternativeName([san]), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
                .sign(ca_key, hashes.SHA256()))
        path = folder / ('%s.pem' % kind)
        path.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        paths[kind] = path
    return folder / 'ca.pem', paths


class _Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/missing':
            self.send_response(404)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        body = b'hello from the test server'
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class CurlShim(unittest.TestCase):
    """curl's command lines answered with urllib: TLS verification always on, refusing an expired certificate, a
    certificate for another host and one no trusted CA signed, with curl's exit codes; a good one answers as curl."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.ca, certs = make_certs(Path(cls.folder.name))
        cls.servers, cls.urls = [], {}
        for kind, path in certs.items():
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(path))
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Answer)
            server.daemon_threads = True
            server.socket = ctx.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.servers.append(server)
            cls.urls[kind] = 'https://127.0.0.1:%d/' % server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        for server in cls.servers:
            server.shutdown()
            server.server_close()
        cls.folder.cleanup()

    def curl(self, *args, trust_ca=True):
        import curlshim
        context = [ssl.create_default_context(cafile=str(self.ca))] if trust_ca else []
        with patch.object(curlshim, '_CONTEXT', context), patch.dict(os.environ, {'no_proxy': '*', 'NO_PROXY': '*'}):
            return curlshim.run(['curl', '-sS', '-D', '-', '-w', '%{http_code}', '-m', '20', *args], capture_output=True)

    def test_the_context_always_checks(self):
        import curlshim
        with patch.object(curlshim, '_CONTEXT', []):
            ctx = curlshim.tls_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        for insecure in ('-k', '--insecure'):
            with self.assertRaises(curlshim.CurlFailed) as refused:
                curlshim.parse([insecure, 'https://example.invalid/'])
            self.assertEqual(refused.exception.code, 2)

    def test_a_good_certificate(self):
        r = self.curl(self.urls['valid'])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith(b'HTTP/1.1 200'))
        self.assertTrue(r.stdout.endswith(b'\r\n\r\nhello from the test server200'))

    def test_an_expired_certificate_is_refused(self):
        r = self.curl(self.urls['expired'])
        self.assertEqual(r.returncode, 60)
        self.assertIn(b'curl: (60) SSL certificate problem: certificate has expired', r.stderr)
        self.assertNotIn(b'hello', r.stdout)

    def test_a_certificate_for_another_host_is_refused(self):
        r = self.curl(self.urls['otherhost'])
        self.assertEqual(r.returncode, 60)
        self.assertNotIn(b'hello', r.stdout)

    def test_an_untrusted_issuer_is_refused(self):
        r = self.curl(self.urls['valid'], trust_ca=False)
        self.assertEqual(r.returncode, 60)
        self.assertIn(b'curl: (60) SSL certificate problem', r.stderr)

    def test_fail_on_an_http_error(self):
        r = self.curl('-f', self.urls['valid'] + 'missing')
        self.assertEqual(r.returncode, 22)
        self.assertIn(b'curl: (22) The requested URL returned error: 404', r.stderr)

    def test_no_connection(self):
        port = free_ports(2)[1]
        r = self.curl('https://127.0.0.1:%d/' % port)
        self.assertEqual(r.returncode, 7)

    def test_used_only_when_asked(self):
        import curlshim
        for setting in ('', 'curl'):
            with patch.dict(os.environ, {'SAVEGARAGE_HTTP': setting}):
                self.assertIs(curlshim.subprocess_for_curl(), subprocess)
            with patch.dict(os.environ, {'SAVEGARAGE_HTTP': setting}), patch('shutil.which', return_value=None):
                self.assertIs(curlshim.subprocess_for_curl(), subprocess)       # no curl: as before, not the shim
        with patch.dict(os.environ, {'SAVEGARAGE_HTTP': 'python'}):
            shim = curlshim.subprocess_for_curl()
        self.assertIsInstance(shim, curlshim.Subprocess)
        self.assertIs(shim.PIPE, subprocess.PIPE)
        self.assertEqual(shim.run([sys.executable, '-c', 'print(42)'], capture_output=True, text=True).stdout, '42\n')

    def test_curl_config_on_standard_input(self):
        import curlshim
        o = curlshim.parse(['-K', '-', 'https://example.invalid/'],
                           b'header = "X-Worker-Key: a\\"b"\nheader = "X-Installation-Id: c"\ndata-raw = "{\\"k\\": \\"v\\\\n\\"}"\n')
        self.assertEqual(o['headers'], ['X-Worker-Key: a"b', 'X-Installation-Id: c'])
        self.assertEqual(o['data'], '{"k": "v\\n"}')


@unittest.skipUnless(sys.platform != 'win32', 'the send-back simulation runs on Linux and macOS')
class CurlShimWithGarlic(unittest.TestCase):
    """The engine's own Garlic through the shim instead of curl, against tests/sendback_sim.py's fake GarlicSaves: the
    same outcome as with curl."""

    def setUp(self):
        # sendback_sim.load_engine re-imports garlic, relayworker and localworker fresh; put the modules (and sys.path)
        # back afterwards, or tests run later in the same process see a second copy of those modules
        self._mods = {m: sys.modules.get(m) for m in ('garlic', 'relayworker', 'localworker', 'curlshim', 'sendback_sim')}
        self._path = list(sys.path)

    def tearDown(self):
        for m, mod in self._mods.items():
            if mod is None:
                sys.modules.pop(m, None)
            else:
                sys.modules[m] = mod
        sys.path[:] = self._path

    def test_fast_and_one_5xx(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import sendback_sim as sim
        import curlshim
        engine = sim.load_engine(ROOT / 'engine')
        garlic = engine[0]
        for name in ('fast', '5xx_once'):
            what, sc, allowed, bound = sim.SCENARIOS[name]
            with patch.object(garlic, 'subprocess', curlshim.Subprocess()):
                r = sim.Sim(engine, sc, 40).run()
            with self.subTest(name):
                self.assertIn(r['outcome'], allowed, '%s: %s' % (what, r))
                self.assertEqual(r['files'], ['sdimg_SAVEDATASARC0000'] if r['outcome'] in ('garlic', 'backup') else [], r)


# ------------------------------------------------------------------ pairing on other ports, announced
def fake_oracle(key, nonce):
    oracle = socket.socket()
    oracle.bind(('127.0.0.1', 0))
    oracle.listen(4)

    def answer_keys():
        while True:
            try:
                c, _ = oracle.accept()
            except OSError:
                return
            with c:
                c.recv(32)
                c.sendall(key + bytes(16) + nonce + bytes(4))
    threading.Thread(target=answer_keys, daemon=True).start()
    return oracle


def ps5_socket():
    """A UDP socket on an ephemeral port, as a PS5 searches from."""
    ps5 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for port in [0] + [51000 + (os.getpid() + i) % 10000 for i in range(20)]:
        try:
            ps5.bind(('127.0.0.1', port))
        except OSError:
            continue
        if ps5.getsockname()[1] >= 49152:
            return ps5
        ps5.close()
        ps5 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    raise unittest.SkipTest('no ephemeral UDP port free')


def be_the_ps5(ps5, key, nonce, prefix, host_id, seen):
    """Wait for an announced answer, connect to its host-request-port and send the pairing request."""
    from poc.dt_psk_client import send_record
    data, sender = ps5.recvfrom(4096)
    fields = dict(line.split(':', 1) for line in data.decode().splitlines()[1:] if ':' in line)
    seen.update(sender=sender[1], port=int(fields['host-request-port']))
    t = socket.create_connection(('127.0.0.1', seen['port']), timeout=10)
    got = b''
    while len(got) < 64:
        got += t.recv(64 - len(got))
    t.sendall(os.urandom(16) + bytes(48))
    send_record(t, key, nonce, 0, b'')
    send_record(t, key, nonce, 1, struct.pack('<BBHIQ', 0x91, 1, 0x130, 0, 88))
    send_record(t, key, nonce, 2, prefix + host_id + bytes(50))
    time.sleep(0.5)
    t.close()


KEY, NONCE, PREFIX, HOST_ID = bytes(range(16)), b'\x01\x02\x03\x04', bytes(range(32)), bytes.fromhex('0123456789ab')


class Pairing(unittest.TestCase):
    """dt_pair on other ports, announcing itself: a stand-in PS5 searching from an ephemeral port gets the answer from
    the discovery port, connects to host-request-port and is read up to its power request."""

    def test_announced_pairing_on_other_ports(self):
        from poc import dt_pair
        oracle = fake_oracle(KEY, NONCE)
        self.addCleanup(oracle.close)
        ps5 = ps5_socket()
        self.addCleanup(ps5.close)
        ps5.settimeout(20)
        free = free_ports(2)
        seen = {}
        threading.Thread(target=be_the_ps5, args=(ps5, KEY, NONCE, PREFIX, HOST_ID, seen), daemon=True).start()
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / 'pairing.bin'
            opts = {'ps5Ip': '127.0.0.1', 'hostId': HOST_ID.hex(), 'systemVersion': '0A4F0000', 'oracleHost': '127.0.0.1',
                    'oraclePort': oracle.getsockname()[1], 'prefixPath': str(dest), 'duration': 30,
                    'discoveryPort': free[0], 'commandPort': free[1], 'announce': True}
            before = {t.ident for t in threading.enumerate()}
            with patch.object(dt_pair, 'emit'):
                dt_pair.pair(opts)
            self.assertEqual(dest.read_bytes(), PREFIX)
        self.assertEqual(seen, {'sender': free[0], 'port': free[1]})
        # the announcing ended with the pairing: no thread of it left, and nothing more reaches the PS5
        self.assertFalse([t for t in threading.enumerate() if t.ident not in before and t.is_alive()
                          and getattr(t, '_target', None) is dt_pair.announce])
        ps5.settimeout(0.2)
        try:
            while True:
                ps5.recvfrom(4096)                  # what was already on its way
        except OSError:
            pass
        ps5.settimeout(2.5)
        with self.assertRaises(socket.timeout):
            ps5.recvfrom(4096)

    def test_without_announce_nothing_is_sent_before_a_search(self):
        from poc import dt_pair
        ps5 = ps5_socket()
        self.addCleanup(ps5.close)
        ps5.settimeout(3)
        free = free_ports(2)
        opts = {'ps5Ip': '127.0.0.1', 'hostId': HOST_ID.hex(), 'systemVersion': '0A4F0000', 'oracleHost': '127.0.0.1',
                'oraclePort': 1, 'prefixPath': os.devnull, 'duration': 2.5, 'discoveryPort': free[0], 'commandPort': free[1]}
        with patch.object(dt_pair, 'emit'), self.assertRaises(TimeoutError):
            dt_pair.pair(opts)
        with self.assertRaises(socket.timeout):
            ps5.recvfrom(4096)

    def test_listen_ports(self):
        from poc import dt_pair
        self.assertEqual(dt_pair.listen_ports({}, 1006, 1004), [1006, 1004])
        self.assertEqual(dt_pair.listen_ports({'discoveryPort': 41006, 'commandPort': 41004}, 1006, 1004), [41006, 41004])
        with self.assertRaises(ValueError):
            dt_pair.listen_ports({'commandPort': 70000}, 1006, 1004)


# ------------------------------------------------------------------ the process-free mode
INPROC_SCRIPT = r'''
import json, os, socket, struct, threading, time, tempfile, _posixsubprocess
from pathlib import Path
from types import SimpleNamespace
import test_mobile_engine as t

def no_process(*a, **k):
    raise AssertionError('a process was started')
for mod, name in ((os, 'fork'), (os, 'posix_spawn'), (os, 'posix_spawnp'), (os, 'system'), (os, 'execv'),
                  (_posixsubprocess, 'fork_exec')):
    if hasattr(mod, name):
        setattr(mod, name, no_process)

import app, inproc, subprocess
out = {'py': app.PY == inproc.PYTHON, 'popen': subprocess.Popen is inproc.popen}
# a command line that isn't one of the engine's tools: as a missing program
try:
    subprocess.run(['ls'])
except FileNotFoundError:
    out['other'] = 'refused'
# a tool that fails: its message and exit code, as from a process
try:
    app.run_tool(['poc.dt_pair', 'not-a-dash'], timeout=30)
except app.Fail as e:
    out['fail'] = [e.code, 'usage: python -m poc.dt_pair' in e.detail]
# the engine's own pairing, the tool a thread of this process, on other ports, announced
oracle = t.fake_oracle(t.KEY, t.NONCE)
ps5 = t.ps5_socket(); ps5.settimeout(30)
seen = {}
threading.Thread(target=t.be_the_ps5, args=(ps5, t.KEY, t.NONCE, t.PREFIX, t.HOST_ID, seen), daemon=True).start()
app.relay = lambda: SimpleNamespace(port=oracle.getsockname()[1])
app.stage = lambda *a: None
app.refresh_paired = lambda: None
app.STATE['console'] = {'host': '127.0.0.1', 'name': 'PS5', 'hostId': t.HOST_ID.hex(), 'firmware': '0A4F0000'}
app.job_pair()
out['paired'] = app.prefix_path().read_bytes() == t.PREFIX
out['seen'] = seen == {'sender': app.DT_PORTS['discovery'], 'port': app.DT_PORTS['command']}
# a tool that is stopped while it waits: ends at once and frees its ports for the next run (other ports: the pairing's
# command port has its connection in TIME_WAIT for a minute)
again = t.free_ports(2)
p = app.spawn(['poc.dt_pair', '-'], stdin_text=json.dumps({'ps5Ip': '127.0.0.1', 'hostId': t.HOST_ID.hex(),
    'systemVersion': '0A4F0000', 'oracleHost': '127.0.0.1', 'oraclePort': 1, 'prefixPath': os.devnull, 'duration': 300,
    'discoveryPort': again[0], 'commandPort': again[1]}) + '\n')
first = p.stdout.readline()
t0 = time.monotonic(); app.kill_proc(); code = p.wait(10)
out['killed'] = [code, round(time.monotonic() - t0) < 3, 'Pairing listener ready' in first]
s = socket.socket(); s.bind(('127.0.0.1', again[1])); s.listen(1); s.close()
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind(('0.0.0.0', again[0])); u.close()
out['freed'] = True
for _ in range(60):
    if not inproc.running_tools():
        break
    time.sleep(0.05)
out['tools_left'] = inproc.running_tools()
print(json.dumps(out))
'''


@unittest.skipUnless(sys.platform.startswith('linux') or sys.platform == 'darwin', 'select.poll and fork_exec: POSIX')
class ProcessFree(unittest.TestCase):
    def test_off_unless_asked(self):
        self.assertEqual(engine_values({}, "[app.INPROC, 'inproc' in sys.modules, __import__('subprocess').Popen.__module__]"),
                         [False, False, 'subprocess'])

    def test_the_engines_pairing_with_no_process(self):
        free = free_ports(2)
        with tempfile.TemporaryDirectory() as d:
            got = run_python({'SAVEGARAGE_INPROC': '1', 'SAVEGARAGE_DATA': d, 'SAVEGARAGE_DT_PORT': str(free[1]),
                              'SAVEGARAGE_DT_DATA_PORT': str(free[1] + 1), 'SAVEGARAGE_DT_DISCOVERY_PORT': str(free[0]),
                              'PYTHONPATH': str(Path(__file__).resolve().parent)},
                             'import sys; sys.path.insert(0, %r)\n' % str(Path(__file__).resolve().parent) + INPROC_SCRIPT,
                             timeout=180)
        self.assertEqual(got, {'py': True, 'popen': True, 'other': 'refused', 'fail': ['tool_failed', True],
                               'paired': True, 'seen': True, 'killed': [-9, True, True], 'freed': True, 'tools_left': []})


# ------------------------------------------------------------------ the send-back's data address
class DataAddress(unittest.TestCase):
    """No search heard: the legacy console info gives the address of the interface that routes to the PS5, never the
    192.168.0.111 placeholder. A pinned address: IPv6 goes in the newer console info too, IPv4 gets the legacy one."""
    LINK_LOCAL = bytes.fromhex('fe800000000000000000000000000001')

    def setUp(self):
        from poc import dt_source
        self.dt = dt_source
        dt_source.POWER_REQUESTS.clear()
        dt_source.DATA_SEEN.clear()
        dt_source.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
        dt_source.V4_FALLBACK.update(on=False, since=None, address=None)

    def power_request(self, extended):
        body = bytearray(88)
        struct.pack_into('<I', body, 44, 3)
        struct.pack_into('<I', body, 48, 0x292)
        if extended:
            body[52:56] = self.dt.EXTENDED_FLAG
        struct.pack_into('<I', body, 76, 0x14230000)
        struct.pack_into('<I', body, 84, 1)
        return bytes(body)

    def serve(self, extended=False, peer=('192.0.2.5', 50000), local=('192.0.2.10', 41004), env=None, **state):
        dt = self.dt
        records = [b'', struct.pack('<BBHIQ', 0x93, 5, 0x140, 0, 88), self.power_request(extended),
                   struct.pack('<BBHIQ', 0x92, 6, 0x140, 0, 0)]
        sent, out, prepare = [], io.StringIO(), Mock()
        environ = clean_env(env or {})
        state = dict(dict(DATA_ADDRESS=dt.FALLBACK_ADDRESS, ADDRESS_PINNED=False), **state)
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, environ, clear=True))
            for name, value in dict(recv_exact=Mock(return_value=bytes(64)),
                                    derive_session=Mock(return_value=(b'k', b'k', b'n', b'n')),
                                    recv_record=Mock(side_effect=lambda *a: records.pop(0)),
                                    send_command_record=Mock(side_effect=lambda s, k, n, q, data: sent.append(data)),
                                    watch_data_connection=Mock(),
                                    select_link_local=Mock(return_value=self.LINK_LOCAL), **state).items():
                stack.enter_context(patch.object(dt, name, value))
            stack.enter_context(redirect_stdout(out))
            sock = Mock()
            sock.getpeername.return_value = peer
            sock.getsockname.return_value = local
            dt.serve_command(sock, 'oracle', 0, prepare, {})
        info = sent[1]
        return info, out.getvalue().splitlines(), prepare

    def test_no_search_heard_gives_the_route_toward_the_ps5(self):
        with patch.object(self.dt, 'local_ipv4_toward', return_value='192.0.2.10') as route:
            info, lines, _ = self.serve()
        route.assert_called_once_with('192.0.2.5')
        self.assertEqual(info[48:64], self.dt.ipv4_mapped('192.0.2.10'))
        self.assertNotEqual(info[48:64], self.dt.FALLBACK_ADDRESS)
        self.assertIn('[compat] console info advertises data address IPv4 192.0.2.10 port %d' % self.dt.DATA_PORT, lines)

    def test_no_route_takes_the_address_the_ps5_reached(self):
        with patch.object(self.dt, 'local_ipv4_toward', return_value=''):
            info, lines, _ = self.serve(peer=('::ffff:192.0.2.5', 50000, 0, 0), local=('::ffff:192.0.2.11', 41004, 0, 0))
        self.assertEqual(info[48:64], self.dt.ipv4_mapped('192.0.2.11'))

    def test_forced_ipv4_send_back_without_a_search_too(self):
        with patch.object(self.dt, 'local_ipv4_toward', return_value='192.0.2.10'):
            info, lines, prepare = self.serve(extended=True, env={'DT_FORCE_LEGACY': '1'})
        self.assertEqual(info[48:64], self.dt.ipv4_mapped('192.0.2.10'))
        prepare.assert_not_called()

    def test_a_search_heard_or_a_pin_is_kept(self):
        heard = self.dt.ipv4_mapped('192.168.1.50')
        with patch.object(self.dt, 'local_ipv4_toward', return_value='192.0.2.10') as route:
            info, _, _ = self.serve(DATA_ADDRESS=heard)
            self.assertEqual(info[48:64], heard)
            pinned = self.dt.ipv4_mapped('10.78.0.10')
            info, _, _ = self.serve(DATA_ADDRESS=pinned, ADDRESS_PINNED=True)
            self.assertEqual(info[48:64], pinned)
        route.assert_not_called()

    def test_pinned_ipv6_on_the_newer_console_info(self):
        pinned = ipaddress.ip_address('fd78::10').packed
        info, lines, prepare = self.serve(extended=True, DATA_ADDRESS=pinned, ADDRESS_PINNED=True)
        self.assertEqual(struct.unpack_from('<H', info, 16)[0], 0)          # the newer layout
        self.assertEqual(info[56:72], pinned)
        prepare.assert_called_once()
        self.assertIn('[compat] advertising the pinned IPv6 data address on the newer console info', lines)

    def test_pinned_ipv4_falls_back_to_send_over_ipv4(self):
        pinned = self.dt.ipv4_mapped('10.78.0.10')
        info, lines, prepare = self.serve(extended=True, DATA_ADDRESS=pinned, ADDRESS_PINNED=True)
        self.assertEqual(struct.unpack_from('<I', info, 40)[0], 1)          # the legacy layout
        self.assertEqual(info[48:64], pinned)
        prepare.assert_not_called()
        self.assertTrue(any('pinned IPv4 data address' in l and 'Send over IPv4' in l for l in lines), lines)

    def test_unpinned_newer_console_info_is_unchanged(self):
        info, lines, prepare = self.serve(extended=True)
        self.assertEqual(info[56:72], self.LINK_LOCAL)
        prepare.assert_called_once()

    def test_announcing_takes_the_route_toward_the_console_at_once(self):
        """discovery_server with DT_CONSOLE_IP (a Mac, or a phone that can't hear UDP 1006): the data address is set
        from the route toward the console before any search (and the LAUNCH4 answer gives it)."""
        dt = self.dt
        port = free_ports(1)[0]
        ps5 = ps5_socket()
        self.addCleanup(ps5.close)
        ps5.settimeout(10)
        out = io.StringIO()
        with patch.dict(os.environ, {'DT_CONSOLE_IP': '127.0.0.1'}), patch.object(dt, 'DATA_ADDRESS', dt.FALLBACK_ADDRESS), \
                patch.object(dt, 'advertise'), patch.object(dt, 'ADDRESS_PINNED', False), redirect_stdout(out):
            threading.Thread(target=dt.discovery_server, args=(port,), daemon=True).start()
            for _ in range(100):
                if 'route toward 127.0.0.1' in out.getvalue():
                    break
                time.sleep(0.05)
            self.assertEqual(dt.DATA_ADDRESS, dt.ipv4_mapped('127.0.0.1'))
            ps5.sendto(b'LAUNCH4 * HTTP/1.1\n', ('127.0.0.1', port))
            answer = ps5.recvfrom(4096)[0].decode()
        self.assertIn('host-address:' + dt.ipv4_mapped('127.0.0.1').hex(), answer)
        self.assertIn('advertising data address 127.0.0.1 (route toward 127.0.0.1)', out.getvalue())


if __name__ == '__main__':
    unittest.main()
