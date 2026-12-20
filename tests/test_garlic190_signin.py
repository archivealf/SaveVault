"""GitHub #190: on a ChromeOS Linux container the sign-in said "Can't reach GarlicSaves" while curl in a terminal got its
device code, and Show details said nothing but the error code. Now an unreachable sign-in carries what curl did (exit
code, its words scrubbed, which curl and its version, whether a proxy was used), Save Garage sends its own User-Agent,
and the proxy taken from the environment is the one curl itself would use for HTTPS (https_proxy, never http_proxy).

The sign-in runs the real curl against a fake GarlicSaves on 127.0.0.1. Nothing goes to the network."""
import http.server
import json
import os
import shutil
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app
import garlic

NO_PROXY_ENV = {n: '' for n in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY',
                                'no_proxy', 'NO_PROXY')}


def proxy_env(**env):
    """NO_PROXY_ENV with env set, env's names last: on Windows https_proxy and HTTPS_PROXY are the same variable, and
    NO_PROXY_ENV's '' set after env's value would undo it (GitHub #280)."""
    out = {k: v for k, v in NO_PROXY_ENV.items() if k not in env}
    out.update(env)
    return out


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class FakeGarlicSaves(http.server.ThreadingHTTPServer):
    """Answers POST /api/v1/device/code with a device code and keeps each request's path and User-Agent."""

    def __init__(self):
        self.seen = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                outer.seen.append((self.path, self.headers.get('User-Agent')))
                out = json.dumps({'device_code': 'dc_' + 'x' * 20, 'user_code': 'ABCD-EFGH', 'interval': 3, 'expires_in': 600,
                                  'verification_uri': 'https://garlicsaves.com/device'}).encode()
                self.send_response(201)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass
        super().__init__(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()


def first_code(g):
    """Run the sign-in until it shows its code (then cancel it). Returns the code, or raises SignInError."""
    stop, got = threading.Event(), []

    def on_code(code, link, seconds):
        got.append(code)
        stop.set()
    try:
        g.sign_in(on_code, stop)
    except garlic.SignInError as e:
        if e.code != 'cancelled' or not got:
            raise
    return got[0]


@unittest.skipUnless(shutil.which('curl'), 'needs curl')
class RealCurl(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, NO_PROXY_ENV)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_sign_in_sends_save_garages_user_agent(self):
        srv = FakeGarlicSaves()
        self.addCleanup(srv.shutdown)
        g = garlic.Garlic(srv.url)
        g.user_agent = garlic.user_agent('1.56.0')
        self.assertEqual(first_code(g), 'ABCD-EFGH')
        self.assertEqual(srv.seen, [('/api/v1/device/code', 'SaveGarage/1.56.0 (+https://github.com/NotHGM/save-garage)')])

    def test_a_proxy_that_is_off_is_named_in_the_details(self):
        dead = free_port()
        g = garlic.Garlic('http://127.0.0.1:%d' % free_port(), proxy='http://user:secret@127.0.0.1:%d' % dead)
        with self.assertRaises(garlic.SignInError) as c:
            first_code(g)
        e = c.exception
        self.assertEqual(e.code, 'unreachable')
        self.assertNotIn('curl', str(e))                    # the error's text stays the code
        d = e.detail
        self.assertIn('curl exit code: 7', d)               # couldn't connect
        self.assertIn('curl said: curl: (7)', d)
        self.assertRegex(d, r'(?m)^curl: \S*curl(?:\.exe)? \(curl \d+\.\d+')  # Windows: ...\System32\curl.exe
        self.assertIn('proxy: yes, http, from config.json', d)
        for leak in ('127.0.0.1', 'secret', 'user:'):
            self.assertNotIn(leak, d)

    def test_no_proxy_said_so(self):
        g = garlic.Garlic('http://127.0.0.1:%d' % free_port())
        with self.assertRaises(garlic.SignInError) as c:
            first_code(g)
        self.assertIn('proxy: none', c.exception.detail)
        self.assertIn('curl exit code: 7', c.exception.detail)

    def test_curl_that_cannot_start(self):
        g = garlic.Garlic('http://127.0.0.1:%d' % free_port())
        g.curl = '/nonexistent/curl'
        with self.assertRaises(garlic.SignInError) as c:
            first_code(g)
        d = c.exception.detail
        # the reason is the system's words, in its language on Windows (GitHub #280): only Save Garage's part is fixed
        self.assertRegex(d, r'(?m)^curl exit code: none \(curl could not be started: [^\n]+\)$')
        if os.name != 'nt':
            self.assertIn('curl exit code: none (curl could not be started: No such file or directory)', d)
        self.assertIn('curl: /nonexistent/curl (curl --version gave nothing)', d)


class Proxy(unittest.TestCase):
    def detect(self, server='https://garlicsaves.com', **env):
        with patch.dict(os.environ, proxy_env(**env)):
            for k in [k for k, v in os.environ.items() if k.lower().endswith('_proxy') and not v]:
                del os.environ[k]
            return garlic.Garlic.detect_proxy(server, with_source=True)

    def test_http_proxy_is_not_used_for_https(self):
        # curl never uses http_proxy for an https:// address; before 1.56.0 Save Garage did (GitHub #190)
        self.assertEqual(self.detect(http_proxy='http://10.0.0.1:3128'), ('', None))
        self.assertEqual(self.detect(HTTP_PROXY='10.0.0.1:3128'), ('', None))

    def test_https_proxy_is_used_and_named(self):
        self.assertEqual(self.detect(https_proxy='10.0.0.1:3128'), ('http://10.0.0.1:3128', 'https_proxy'))
        self.assertEqual(self.detect(HTTPS_PROXY='socks5h://10.0.0.1:1080'), ('socks5h://10.0.0.1:1080', 'HTTPS_PROXY'))

    def test_an_http_server_uses_http_proxy(self):
        self.assertEqual(self.detect('http://127.0.0.1:8080', http_proxy='http://10.0.0.1:3128'),
                         ('http://10.0.0.1:3128', 'http_proxy'))

    def test_the_garlic_keeps_where_its_proxy_came_from(self):
        with patch.dict(os.environ, proxy_env(https_proxy='http://10.0.0.1:3128')):
            g = garlic.Garlic()
        self.assertEqual((g.proxy, g.proxy_from), ('http://10.0.0.1:3128', 'https_proxy'))
        self.assertEqual(garlic.Garlic(proxy='http://10.0.0.2:8080').proxy_from, 'config.json')
        with patch.dict(os.environ, NO_PROXY_ENV):
            self.assertEqual(garlic.Garlic(proxy='').proxy_from, None)


class Scrub(unittest.TestCase):
    def test_addresses_hosts_and_tokens_go(self):
        s = garlic.scrub_net('curl: (7) Failed to connect to 192.168.1.20 port 3128 after 3 ms; [fe80::1%eth0] and '
                             '2606:4700::6810:1 via proxy.example.lan, http://bob:pw@corp-proxy.net:8080/ dc_secretcode',
                             secrets=('dc_secretcode',))
        for leak in ('192.168', 'fe80', '2606', 'example.lan', 'corp-proxy', 'bob', 'pw@', 'dc_secretcode'):
            self.assertNotIn(leak, s)
        self.assertIn('<address>', s)
        self.assertIn('<host>', s)
        self.assertIn('<token>', s)
        self.assertIn('port 3128 after 3 ms', s)

    def test_what_helps_stays(self):
        for keep in ('curl: (6) Could not resolve host: garlicsaves.com',
                     'curl: (35) OpenSSL SSL_connect: SSL_ERROR_SYSCALL in connection to api.garlicsaves.com:443',
                     'curl: (77) error setting certificate file: /etc/ssl/certs/ca-certificates.crt',
                     'curl 7.88.1 (x86_64-pc-linux-gnu) libcurl/7.88.1 OpenSSL/3.0.20 zlib/1.2.13 nghttp2/1.52.0'):
            self.assertEqual(garlic.scrub_net(keep), keep)

    def test_windows_file_names_stay(self):
        # GitHub #280: a name after a backslash is a file, not a host; before 1.57.0 curl.exe became <host>
        for keep in (r'curl: C:\windows\System32\curl.exe (curl 8.9.1 (Windows) libcurl/8.9.1 Schannel zlib/1.3 WinIDN)',
                     r'curl: C:\Program Files\Git\mingw64\bin\curl.exe (curl 8.11.0)',
                     r'curl: \\?\C:\Tools\curl-8.11.0_1-win64-mingw\bin\curl.exe (curl 8.11.0)',
                     r'curl: (77) schannel: failed to open CA file C:\certs\ca-bundle.crt'):
            self.assertEqual(garlic.scrub_net(keep), keep)

    def test_a_windows_server_name_still_goes(self):
        for path in (r'\\fileserver.corp.lan\tools\curl.exe', r'\\?\UNC\fileserver.corp.lan\tools\curl.exe'):
            s = garlic.scrub_net('curl: %s (curl 8.11.0)' % path)
            self.assertNotIn('fileserver', s)
            self.assertIn('<host>', s)
            self.assertIn('tools\\curl.exe (curl 8.11.0)', s)
        self.assertEqual(garlic.scrub_net('via proxy.example.lan'), 'via <host>')

    def test_home_folder(self):
        home = os.path.expanduser('~')
        if len(home) > 3:
            self.assertEqual(garlic.scrub_net(home + '/bin/curl'), '~/bin/curl')


class UserAgent(unittest.TestCase):
    def test_versioned(self):
        self.assertEqual(garlic.user_agent('1.56.0'), 'SaveGarage/1.56.0 (+https://github.com/NotHGM/save-garage)')
        self.assertEqual(garlic.user_agent('1 2"x'), garlic.USER_AGENT)

    def test_the_app_sends_its_version(self):
        self.assertEqual(app.G.user_agent, 'SaveGarage/%s (+https://github.com/NotHGM/save-garage)' % app.VERSION)

    def test_every_garlicsaves_request_carries_it(self):
        g = garlic.Garlic('http://127.0.0.1:9')
        g.user_agent = 'SaveGarage/9.9.9 (+x)'
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            raise OSError(2, 'No such file or directory')
        with patch.object(garlic.subprocess, 'run', run):
            with self.assertRaises(garlic.SignInError):
                g._device('/api/v1/device/code', {'name': 'Save Garage'})
            g.reachable()
        for cmd in seen[:1] + seen[-1:]:
            self.assertEqual(cmd[1], '-q')
            self.assertEqual(cmd[cmd.index('-A') + 1], 'SaveGarage/9.9.9 (+x)')


class CurlEnv(unittest.TestCase):
    def test_not_frozen_inherits(self):
        with patch.object(garlic.sys, 'frozen', False, create=True):
            self.assertIsNone(garlic.curl_env())

    def test_packaged_linux_gets_the_systems_libraries(self):
        with patch.object(garlic.sys, 'frozen', True, create=True), patch.object(garlic.sys, 'platform', 'linux'):
            with patch.dict(os.environ, {'LD_LIBRARY_PATH': '/opt/SaveGarage/_internal', 'LD_LIBRARY_PATH_ORIG': '/usr/local/lib'}):
                self.assertEqual(garlic.curl_env()['LD_LIBRARY_PATH'], '/usr/local/lib')
            with patch.dict(os.environ, {'LD_LIBRARY_PATH': '/opt/SaveGarage/_internal'}):
                os.environ.pop('LD_LIBRARY_PATH_ORIG', None)
                self.assertNotIn('LD_LIBRARY_PATH', garlic.curl_env())


class AppState(unittest.TestCase):
    def test_detail_reaches_the_page_only_on_error(self):
        err = garlic.SignInError('unreachable', detail='curl exit code: 7\nproxy: none')
        with patch.object(app.G, 'sign_in', side_effect=err), patch.dict(app.SIGNIN), \
                patch('sys.stderr') as out:
            app.SIGNIN.update(run=5, status='starting')
            app.signin_run(5, threading.Event())
            s = app.garlic_state()['signin']
            self.assertEqual((s['status'], s['error'], s['detail']), ('error', 'unreachable', 'curl exit code: 7\nproxy: none'))
            self.assertIn('curl exit code: 7', ''.join(str(c) for c in out.mock_calls))     # and in the terminal
            app.SIGNIN.update(status='starting')
            self.assertIsNone(app.garlic_state()['signin']['detail'])


class Page(unittest.TestCase):
    STEPS = ('Save Garage used a proxy set on this computer (see Show details). If you don’t use a proxy, remove that setting and start Save Garage again.',
             'If websites open but this keeps happening, copy the details below and add them to your report.')

    def test_steps_and_details_on_the_card(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in self.STEPS:
            self.assertIn("'%s'" % s, js)
        self.assertIn("s.detail || ''", js)
        self.assertIn('steps: signinSteps(s)', js)

    def test_thirteen_languages(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for s in self.STEPS:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])


if __name__ == '__main__':
    unittest.main()
