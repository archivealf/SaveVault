# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.58.0 (GitHub #309, Windows 11 in mainland China, 1.57.0): "Sign in to GarlicSaves" failed with signin_unreachable,
curl exit 43. Their curl (C:\\Windows\\System32\\curl.exe 8.8.0, Schannel) refused -w itself: the same POST was answered
201 without -w and failed with exit 43 with -w "%{http_code}\\n", or even -w "hello\\n". Every curl Save Garage ran
passed -w to read the HTTP status. Now none does: the status comes from the response headers curl prints with -D -
(garlic.ANSWER_ARGS, read by garlic.parse_response, the last header block's status line).

Each caller is run against a fake curl that behaves as the reporter's did (exit 43 on any -w, an answer without it).
Nothing goes to the network: the curlshim check talks to 127.0.0.1."""
import http.server
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import assetgrant
import curlshim
import garlic
import installtoken
import relayworker
import saveline
from test_garlic190_signin import NO_PROXY_ENV, first_code, free_port

TOKEN = 'c' * 64
IID = 'a' * 32
KEY = 'sgk_' + 'k' * 40

# The fake curl: exit 43 on -w / --write-out as the reporter's curl did, else the answer in answer.json beside it:
# its header blocks to standard output for -D -, its body to -o's file (standard output for -o - or no -o), then the
# exit code it says (0 unless given: 43 after the whole answer is the reporter's VPN case). Every command line it gets
# goes to calls.jsonl.
FAKE = r'''#!%s
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
with open(os.path.join(here, 'calls.jsonl'), 'a') as f:
    f.write(json.dumps(args) + '\n')
if '-K' in args or '@-' in args:
    sys.stdin.buffer.read()
if any(a in ('-w', '--write-out') or a.startswith('--write-out=') for a in args):
    sys.stderr.write('curl: (43) A libcurl function was given a bad argument\n')
    sys.exit(43)
with open(os.path.join(here, 'answer.json')) as f:
    a = json.load(f)
out = sys.stdout.buffer
if '-D' in args and args[args.index('-D') + 1] == '-':
    out.write(a['head'].encode('latin-1'))
body = a['body'].encode('latin-1')
dest = args[args.index('-o') + 1] if '-o' in args else '-'
if dest == '-':
    out.write(body)
elif dest != os.devnull:
    with open(dest, 'wb') as f:
        f.write(body)
out.flush()
if a.get('exit'):
    sys.stderr.write('curl: (%%d) A libcurl function was given a bad argument\n' %% a['exit'])
sys.exit(a.get('exit', 0))
''' % sys.executable


def head(status, reason='', headers=(), version='HTTP/1.1', before=''):
    lines = ['%s %d%s' % (version, status, ' ' + reason if reason else '')] + ['%s: %s' % h for h in headers]
    return before + '\r\n'.join(lines) + '\r\n\r\n'


class ParseResponse(unittest.TestCase):
    def test_a_single_block(self):
        out = head(201, 'Created', [('Content-Type', 'application/json'), ('X-Thing', ' a: b ')]).encode() + b'{"x":1}'
        self.assertEqual(garlic.parse_response(out), (201, {'content-type': 'application/json', 'x-thing': 'a: b'}, b'{"x":1}'))

    def test_100_continue_first(self):
        out = head(100, 'Continue', before='') + head(200, 'OK', [('Retry-After', '5')])
        status, headers, body = garlic.parse_response(out.encode() + b'key')
        self.assertEqual((status, headers, body), (200, {'retry-after': '5'}, b'key'))

    def test_a_proxy_connect_then_the_real_status(self):
        for real in (201, 404, 429, 503):
            out = (head(200, 'Connection established') + head(real, '', [('Content-Type', 'text/plain')], 'HTTP/2')).encode()
            self.assertEqual(garlic.parse_response(out + b'body'), (real, {'content-type': 'text/plain'}, b'body'), real)
        # a proxy that adds headers to its CONNECT answer, and a 100 Continue after it
        out = (head(200, 'Connection established', [('Proxy-Agent', 'p')]) + head(100, 'Continue') + head(202, 'Accepted')).encode()
        self.assertEqual(garlic.parse_response(out), (202, {}, b''))

    def test_an_http2_status_line(self):
        for line in (b'HTTP/2 201\r\n', b'HTTP/2 201 \r\n', b'HTTP/3 201\r\n', b'HTTP/1.0 201 Created\r\n', b'HTTP/2 201\n'):
            status, headers, body = garlic.parse_response(line + b'content-type: application/json\r\n\r\n{}')
            self.assertEqual((status, headers, body), (201, {'content-type': 'application/json'}, b'{}'), line)

    def test_no_status(self):
        self.assertEqual(garlic.parse_response(b''), (0, {}, b''))
        self.assertEqual(garlic.parse_response(b'{"not": "headers"}'), (0, {}, b'{"not": "headers"}'))
        self.assertEqual(garlic.parse_response(b'HTTP/1.1 abc\r\n\r\nx'), (0, {}, b'x'))
        self.assertEqual(garlic.parse_response(b'HTTP/1.1 2000 OK\r\n\r\n')[0], 0)
        self.assertEqual(garlic.parse_response(b'HTTP/1.1 200 OK\r\nX: y\r\n')[0], 0)    # cut off before its end

    def test_the_body_is_left_as_it_is(self):
        body = b'\r\n\r\nHTTP/1.1 500 x\r\n\r\n\n200'      # what follows the headers is the body, even if it looks like more
        self.assertEqual(garlic.parse_response(head(200).encode() + body), (200, {}, body))


class FakeCurl:
    def __init__(self, test, status=200, body=b'', headers=(), version='HTTP/1.1', before=''):
        self.dir = tempfile.mkdtemp()
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, 'curl')
        with open(self.path, 'w') as f:
            f.write(FAKE)
        os.chmod(self.path, os.stat(self.path).st_mode | stat.S_IEXEC)
        self.answer(status, body, headers, version, before)

    def answer(self, status, body=b'', headers=(), version='HTTP/1.1', before='', exit=0):
        with open(os.path.join(self.dir, 'answer.json'), 'w') as f:
            json.dump({'head': head(status, '', headers, version, before), 'body': body.decode('latin-1'), 'exit': exit}, f)

    def calls(self):
        try:
            with open(os.path.join(self.dir, 'calls.jsonl')) as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []

    def assert_no_w(self, test):
        calls = self.calls()
        test.assertTrue(calls)
        for c in calls:
            test.assertNotIn('-w', c)
            test.assertNotIn('--write-out', c)
            test.assertTrue(any(c[i:i + 2] == ['-D', '-'] for i in range(len(c))), c)


CONNECT = head(200, 'Connection established')


@unittest.skipIf(os.name == 'nt', 'the fake curl is a script run by its #! line')
class EveryCallerWithoutW(unittest.TestCase):
    """Each caller against a curl that refuses -w (exit 43) and answers without it."""

    def setUp(self):
        p = patch.dict(os.environ, NO_PROXY_ENV)
        p.start()
        self.addCleanup(p.stop)

    def garlic(self, curl):
        g = garlic.Garlic('http://127.0.0.1:%d' % free_port())
        g.curl = curl.path
        return g

    def test_the_fake_refuses_w(self):
        c = FakeCurl(self)
        r = garlic.subprocess.run([c.path, '-sS', '-w', 'hello\n', 'http://127.0.0.1/'], capture_output=True)
        self.assertEqual(r.returncode, 43)
        r = garlic.subprocess.run([c.path, '-sS', '-D', '-', 'http://127.0.0.1/'], capture_output=True)
        self.assertEqual(r.returncode, 0)

    def test_sign_in(self):
        ans = json.dumps({'device_code': 'dc_' + 'x' * 20, 'user_code': 'ABCD-EFGH', 'interval': 3, 'expires_in': 600,
                          'verification_uri': 'https://garlicsaves.com/device'}).encode()
        for before in ('', CONNECT, head(100, 'Continue')):
            c = FakeCurl(self, 201, ans, [('Content-Type', 'application/json')], 'HTTP/2', before)
            self.assertEqual(first_code(self.garlic(c)), 'ABCD-EFGH')
            c.assert_no_w(self)
            self.assertIn('/api/v1/device/code', c.calls()[0][-1])

    def test_sign_in_rate_limited_and_down(self):
        for status, why in ((429, 'rate_limited'), (503, 'unavailable')):
            # 1.59.0: a Retry-After of at most 60 s to a 429 is waited out once (test_garlicacct_159); this one is longer
            c = FakeCurl(self, status, b'{}', [('Retry-After', '600')], before=CONNECT)
            with self.assertRaises(garlic.SignInError) as e:
                first_code(self.garlic(c))
            self.assertEqual(e.exception.code, why)

    def test_reachable(self):
        c = FakeCurl(self, 200, b'<html>')
        g = self.garlic(c)
        self.assertTrue(g.reachable())
        c.assert_no_w(self)
        self.assertNotIn('-o', c.calls()[0])          # 1.59.5: the stats' body is read for its health
        c.answer(429, b'busy', [('Retry-After', '120')], before=CONNECT)
        self.assertTrue(g.reachable())
        self.assertTrue(g.limited())
        self.assertGreater(g.limit_left(), 100)
        c.answer(502, b'x')
        self.assertFalse(g.reachable())

    def test_a_job_request_with_the_key(self):
        c = FakeCurl(self, 200, b'{"id": "j1"}', [('Content-Type', 'application/json')], before=head(100, 'Continue'))
        g = self.garlic(c)
        g.set_signin(KEY)
        self.assertTrue(garlic.valid_key(g.key))
        self.assertEqual(g._json(['http://127.0.0.1:1/api/v1/jobs']), {'id': 'j1'})
        c.assert_no_w(self)
        c.answer(429, b'{}', [('Retry-After', '60')])
        with self.assertRaises(garlic.RateLimited):
            g._json(['http://127.0.0.1:1/api/v1/jobs'])

    def test_a_download_to_a_file(self):
        c = FakeCurl(self, 200, b'PK\x03\x04zip')
        g = self.garlic(c)
        dest = os.path.join(c.dir, 'out.zip')
        status, headers, body = g._curl(['-o', dest, 'http://127.0.0.1:1/r'], key=False)
        self.assertEqual((status, body), (200, b''))
        with open(dest, 'rb') as f:
            self.assertEqual(f.read(), b'PK\x03\x04zip')
        c.assert_no_w(self)

    def test_curl_refused_names_no_w(self):
        # exit 43 still names the argument: with -w gone, the output options are -D alone
        c = FakeCurl(self)
        with open(c.path, 'w') as f:
            f.write('#!/bin/sh\ncat >/dev/null\nfor a in "$@"; do case "$a" in -D) exit 43;; esac; done\nexit 7\n')
        with self.assertRaises(garlic.SignInError) as e:
            first_code(self.garlic(c))
        self.assertIn('curl exit code: 43', e.exception.detail)
        self.assertIn('curl refused: the output options (-D)', e.exception.detail)
        self.assertNotIn('-w', e.exception.detail)

    def test_saveline(self):
        c = FakeCurl(self, 200, b'{"open": true}', [('Content-Type', 'application/json')], before=CONNECT)
        with patch.dict(os.environ, {'PATH': c.dir + os.pathsep + os.environ.get('PATH', '')}):
            self.assertEqual(saveline.curl_fetch('http://127.0.0.1:1/line/status'), (200, b'{"open": true}'))
            c.answer(503, b'{"busy": 1}', version='HTTP/2')
            self.assertEqual(saveline.curl_transport('http://127.0.0.1:1/line/join', b'{}', {'X-A': 'b'}), (503, b'{"busy": 1}'))
        c.assert_no_w(self)
        self.assertIn('X-A: b', c.calls()[1])

    def test_installtoken_enroll(self):
        c = FakeCurl(self, 200, json.dumps({'token': 'b' * 64, 'install_id': IID}).encode(), before=CONNECT)
        self.assertEqual(installtoken.enroll(TOKEN, IID, 'http://127.0.0.1:1/enroll', curl=c.path), 'b' * 64)
        c.assert_no_w(self)
        c.answer(403, b'{}')
        with self.assertRaisesRegex(OSError, 'HTTP 403'):
            installtoken.enroll(TOKEN, IID, 'http://127.0.0.1:1/enroll', curl=c.path)

    def test_assetgrant_ask(self):
        grant = '1999999999.' + 'A' * 22
        body = json.dumps({'grant': grant, 'expires': 1999999999, 'window': 3600}).encode()
        c = FakeCurl(self, 200, body, before=head(100, 'Continue'))
        self.assertEqual(assetgrant.ask(TOKEN, '1.58.0', url='http://127.0.0.1:1/grant', curl=c.path), (grant, 1999999999, 3600))
        c.assert_no_w(self)
        c.answer(429, b'')
        with self.assertRaises(assetgrant.GrantError) as e:
            assetgrant.ask(TOKEN, '1.58.0', url='http://127.0.0.1:1/grant', curl=c.path)
        self.assertEqual(e.exception.state, 'busy')

    def test_relayworker_key(self):
        key = bytes(range(40))
        c = FakeCurl(self, 200, key, [('Content-Type', 'application/octet-stream')], before=CONNECT)
        w = relayworker.RelayWorker(url='http://127.0.0.1:1/relay/keys', token=TOKEN, version='1.58.0')
        w.curl = c.path
        self.assertEqual(w.derive('00' * 16, '11' * 16), key)
        c.assert_no_w(self)
        c.answer(429, b'')
        with self.assertRaises(garlic.RateLimited):
            w.derive('00' * 16, '11' * 16)

    def test_relaycrypto_status_and_job(self):
        c = FakeCurl(self, 200, b'{"crypt": "idle"}', version='HTTP/2')
        rc = relayworker.RelayCrypto(url='http://127.0.0.1:1/relay/crypt', token=TOKEN, version='1.58.0')
        rc.curl = c.path
        self.assertEqual(rc.status(), 'idle')
        src, dest = os.path.join(c.dir, 'in.bin'), os.path.join(c.dir, 'out.zip')
        with open(src, 'wb') as f:
            f.write(b'save')
        c.answer(200, b'PK result', [('X-SG-Code', 'ok')], before=head(100, 'Continue'))
        status, headers, body = rc._post('decrypt', src, 'application/octet-stream', 'x.bin', '', '0' * 64, dest)
        self.assertEqual((status, headers, body), (200, {'x-sg-code': 'ok'}, b''))
        with open(dest, 'rb') as f:
            self.assertEqual(f.read(), b'PK result')
        c.answer(503, b'busy')
        status, _h, body = rc._post('decrypt', src, 'application/octet-stream', 'x.bin', '', '0' * 64, dest)
        self.assertEqual((status, body), (503, b'busy'))
        c.assert_no_w(self)


def sized(body, *more):
    return [('Content-Length', str(len(body)))] + list(more)


class CompleteResponse(unittest.TestCase):
    """What counts as a whole answer when curl ends with exit 43 (garlic.complete_response, garlic.curl_exit)."""

    def setUp(self):
        garlic._NOTES.clear()
        self.addCleanup(garlic._NOTES.clear)

    def test_by_content_length(self):
        self.assertTrue(garlic.complete_response(head(201, '', sized(b'{"a":1}')).encode() + b'{"a":1}'))
        self.assertFalse(garlic.complete_response(head(201, '', [('Content-Length', '20')]).encode() + b'{"a":1}'))
        self.assertTrue(garlic.complete_response(head(200, '', sized(b'\x00' * 40), 'HTTP/2', CONNECT).encode() + b'\x00' * 40))
        self.assertFalse(garlic.complete_response(head(200, '', [('Content-Length', 'x')]).encode()))

    def test_without_a_length(self):
        chunked = [('Transfer-Encoding', 'chunked')]
        self.assertTrue(garlic.complete_response(head(200, '', chunked).encode() + b'{"device_code": "x"}'))
        self.assertFalse(garlic.complete_response(head(200, '', chunked).encode() + b'{"device_code": "x'))
        self.assertFalse(garlic.complete_response(head(200, '', chunked).encode() + b'<html>'))
        self.assertTrue(garlic.complete_response(head(204).encode()))
        self.assertFalse(garlic.complete_response(head(200).encode()))

    def test_no_whole_status(self):
        self.assertFalse(garlic.complete_response(b''))
        self.assertFalse(garlic.complete_response(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n'))    # headers cut off
        self.assertFalse(garlic.complete_response(head(100, 'Continue').encode()))              # only the interim one
        self.assertFalse(garlic.complete_response(head(200, 'Connection established').encode() + b'\x16\x03'))

    def test_a_body_in_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'b')
            with open(p, 'wb') as f:
                f.write(b'PK zip')
            self.assertTrue(garlic.complete_response(head(200, '', sized(b'PK zip')).encode(), p))
            self.assertFalse(garlic.complete_response(head(200, '', [('Content-Length', '99')]).encode(), p))
            self.assertFalse(garlic.complete_response(head(200, '', sized(b'PK zip')).encode(), os.path.join(d, 'none')))
            self.assertTrue(garlic.complete_response(head(429, '', [('Content-Length', '99')]).encode(), os.devnull))
            # curl_exit finds the file from -o, relative to the folder curl ran in
            out = head(200, '', sized(b'PK zip')).encode()
            self.assertEqual(garlic.curl_exit(43, out, ['curl', '-o', 'b', 'http://x/'], d), 0)
            self.assertEqual(garlic.curl_exit(43, out, ['curl', '-o', 'none', 'http://x/'], d), 43)

    def test_curl_exit(self):
        whole = head(201, '', sized(b'{}')).encode() + b'{}'
        self.assertEqual(garlic.curl_exit(7, whole), 7)
        self.assertEqual(garlic.curl_exit(43, whole[:-1]), 43)
        self.assertEqual(garlic.http_notes(), [])
        self.assertEqual(garlic.curl_exit(43, whole, ['curl', '-o', '-', 'http://x/']), 0)
        self.assertEqual(garlic.curl_exit(0, whole), 0)
        self.assertEqual(garlic.http_notes(), [garlic.EXIT43_USED])


@unittest.skipIf(os.name == 'nt', 'the fake curl is a script run by its #! line')
class Exit43AfterTheAnswer(unittest.TestCase):
    """The reporter's VPN in TUN mode: curl prints the whole answer, then ends with exit 43. Every caller uses it."""

    def setUp(self):
        p = patch.dict(os.environ, NO_PROXY_ENV)
        p.start()
        self.addCleanup(p.stop)
        garlic._NOTES.clear()
        self.addCleanup(garlic._NOTES.clear)

    def garlic(self, curl):
        g = garlic.Garlic('http://127.0.0.1:%d' % free_port())
        g.curl = curl.path
        return g

    def test_sign_in_and_show_details(self):
        ans = json.dumps({'device_code': 'dc_' + 'x' * 20, 'user_code': 'ABCD-EFGH', 'interval': 3, 'expires_in': 600,
                          'verification_uri': 'https://garlicsaves.com/device'}).encode()
        c = FakeCurl(self)
        c.answer(201, ans, sized(ans, ('Content-Type', 'application/json')), 'HTTP/2', CONNECT, exit=43)
        g = self.garlic(c)
        self.assertEqual(first_code(g), 'ABCD-EFGH')
        self.assertIn('http: curl exit 43 after a complete response, used', g.diagnose(garlic.NetworkError('network: x', 7, 'no')))
        # chunked: no length, the JSON parses
        c.answer(201, ans, [('Transfer-Encoding', 'chunked')], exit=43)
        self.assertEqual(first_code(g), 'ABCD-EFGH')

    def test_a_cut_answer_still_fails(self):
        ans = b'{"device_code": "dc_xxxxxxxxxxxxxxxxxxxx", "user_'
        c = FakeCurl(self)
        c.answer(201, ans, [('Content-Length', '200')], exit=43)
        g = self.garlic(c)
        with patch.object(garlic.Garlic, 'rejected_argument', lambda self: 'none'):
            with self.assertRaises(garlic.SignInError) as e:
                first_code(g)
        self.assertEqual(e.exception.code, 'unreachable')
        self.assertIn('curl exit code: 43', e.exception.detail)
        self.assertNotIn('after a complete response', e.exception.detail)
        self.assertEqual(garlic.http_notes(), [])

    def test_reachable(self):
        c = FakeCurl(self)
        c.answer(200, b'<html>', exit=43)               # a whole status and headers are enough (the body is only its health)
        self.assertTrue(self.garlic(c).reachable())
        c.answer(200, b'', exit=43, before='')
        with open(os.path.join(c.dir, 'answer.json')) as f:
            a = json.load(f)
        a['head'] = 'HTTP/1.1 200 OK\r\nServer: x\r\n'      # headers cut off before their end
        with open(os.path.join(c.dir, 'answer.json'), 'w') as f:
            json.dump(a, f)
        self.assertFalse(self.garlic(c).reachable())

    def test_a_download_to_a_file(self):
        c = FakeCurl(self)
        c.answer(200, b'PK\x03\x04zip', sized(b'PK\x03\x04zip'), exit=43)
        dest = os.path.join(c.dir, 'out.zip')
        self.assertEqual(self.garlic(c)._curl(['-o', dest, 'http://127.0.0.1:1/r'], key=False)[0], 200)

    def test_saveline_enroll_grant(self):
        body = b'{"open": true}'
        c = FakeCurl(self)
        c.answer(200, body, sized(body), exit=43)
        with patch.dict(os.environ, {'PATH': c.dir + os.pathsep + os.environ.get('PATH', '')}):
            self.assertEqual(saveline.curl_fetch('http://127.0.0.1:1/s'), (200, body))
            self.assertEqual(saveline.curl_transport('http://127.0.0.1:1/j', b'{}', {}), (200, body))
        tok = json.dumps({'token': 'b' * 64}).encode()
        c.answer(200, tok, [('Transfer-Encoding', 'chunked')], exit=43)
        self.assertEqual(installtoken.enroll(TOKEN, IID, 'http://127.0.0.1:1/enroll', curl=c.path), 'b' * 64)
        grant = '1999999999.' + 'A' * 22
        g = json.dumps({'grant': grant, 'expires': 1999999999}).encode()
        c.answer(200, g, sized(g), exit=43)
        self.assertEqual(assetgrant.ask(TOKEN, url='http://127.0.0.1:1/grant', curl=c.path)[0], grant)
        c.answer(200, g, [('Content-Length', '999')], exit=43)
        with self.assertRaises(assetgrant.GrantError) as e:
            assetgrant.ask(TOKEN, url='http://127.0.0.1:1/grant', curl=c.path)
        self.assertEqual(e.exception.state, 'network')

    def test_relay(self):
        key = bytes(range(40))
        c = FakeCurl(self)
        c.answer(200, key, sized(key), exit=43)
        w = relayworker.RelayWorker(url='http://127.0.0.1:1/relay/keys', token=TOKEN, version='1.58.0')
        w.curl = c.path
        self.assertEqual(w.derive('00' * 16, '11' * 16), key)
        c.answer(200, key[:30], [('Content-Length', '40')], exit=43)
        with self.assertRaises(garlic.NetworkError):
            w.derive('00' * 16, '11' * 16)
        rc = relayworker.RelayCrypto(url='http://127.0.0.1:1/relay/crypt', token=TOKEN, version='1.58.0')
        rc.curl = c.path
        c.answer(200, b'{"crypt": "busy"}', [('Transfer-Encoding', 'chunked')], exit=43)
        self.assertEqual(rc.status(), 'busy')
        src, dest = os.path.join(c.dir, 'in.bin'), os.path.join(c.dir, 'out.zip')
        with open(src, 'wb') as f:
            f.write(b'save')
        c.answer(200, b'PK result', sized(b'PK result'), exit=43)
        self.assertEqual(rc._post('decrypt', src, 'application/octet-stream', 'x.bin', '', '0' * 64, dest)[0], 200)
        c.answer(200, b'PK res', [('Content-Length', '9')], exit=43)
        with self.assertRaises(relayworker.BackupNetworkError):
            rc._post('decrypt', src, 'application/octet-stream', 'x.bin', '', '0' * 64, dest)


class CurlshimTakesTheNewCommandLines(unittest.TestCase):
    """engine/curlshim.py (SAVEGARAGE_HTTP=python, the mobile builds) answers the -D - command lines as curl does."""

    @classmethod
    def setUpClass(cls):
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                body = b'{"user_code": "ABCD-EFGH"}'
                self.send_response(201)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.send_response(429)
                self.send_header('Retry-After', '7')
                self.send_header('Content-Length', '4')
                self.end_headers()
                self.wfile.write(b'busy')

            def log_message(self, *a):
                pass
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d/' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def run_shim(self, args, conf=b''):
        with patch.dict(os.environ, dict(NO_PROXY_ENV, no_proxy='*', NO_PROXY='*')):
            return curlshim.run(['curl', '-q', '-sS', '-m', '10'] + list(garlic.ANSWER_ARGS) + args, input=conf, capture_output=True)

    def test_body_on_standard_output(self):
        r = self.run_shim(['-K', '-', '-X', 'POST', '-H', 'Content-Type: application/json', self.url + 'api/v1/device/code'],
                          b'data-raw = "{}"\n')
        self.assertEqual(r.returncode, 0)
        status, headers, body = garlic.parse_response(r.stdout)
        self.assertEqual((status, headers['content-type'], body), (201, 'application/json', b'{"user_code": "ABCD-EFGH"}'))

    def test_body_to_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_shim(['-o', os.path.join(d, 'b'), self.url])
            status, headers, body = garlic.parse_response(r.stdout)
            self.assertEqual((status, headers['retry-after'], body), (429, '7', b''))
            with open(os.path.join(d, 'b'), 'rb') as f:
                self.assertEqual(f.read(), b'busy')

    def test_garlic_through_the_shim(self):
        g = garlic.Garlic(self.url.rstrip('/'))
        with patch.object(garlic, 'subprocess', curlshim.Subprocess()), patch.dict(os.environ, dict(NO_PROXY_ENV, no_proxy='*')):
            self.assertTrue(g.reachable())          # 429: up but busy
            self.assertTrue(g.limited())
            status, headers, ans = g._device('/api/v1/device/code', {'name': 'x'})
        self.assertEqual((status, ans), (201, {'user_code': 'ABCD-EFGH'}))


if __name__ == '__main__':
    unittest.main()
