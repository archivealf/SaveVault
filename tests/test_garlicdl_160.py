# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""garlicdl-160 (GitHub #389, 1.59.5): "garlic_result_pending (curl 28)". GarlicSaves had finished the encrypt, but its
result came down at about 9 KB/s, and the download was cut at 320 s (SEND_TIMEOUT) with 2,932,377 of 8,388,768 bytes
received, on every try, each one starting from zero.

A result's download now has no fixed time of its own: it goes on while it moves, and is given up only when it stalls
(slower than RESULT_FLOOR bytes a second for RESULT_STALL_TIME seconds: curl --speed-limit/--speed-time, the same in
curlshim), or once its tries together have run RESULT_TIMEOUT seconds. A stall's error says it stalled and how much came
in. Cancel ends a download at once. It is not resumed (GarlicSaves' result endpoint isn't known to take a Range request).

Each case runs against a fake GarlicSaves on 127.0.0.1, through the computer's curl (skipped when there is none) and
through curlshim (Save Garage for Android and iPhone), with the limits scaled down to seconds. Nothing goes to a network."""
import http.server
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import curlshim
import garlic
from test_garlic190_signin import NO_PROXY_ENV

KEY = 'sgk_' + 'k' * 40


class Result(http.server.ThreadingHTTPServer):
    """GET /api/v1/jobs/<id>/result: `size` bytes with a Content-Length, `first` of them at once, then `chunk` bytes every
    `every` seconds; with `hang` it stops sending after `first` bytes and holds the connection until the test ends."""
    daemon_threads = True

    def __init__(self, size, first=0, chunk=100, every=0.05, hang=False):
        self.size, self.first, self.chunk, self.every, self.hang = size, first, chunk, every, hang
        self.closing = threading.Event()
        self.requests = []
        super().__init__(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d' % self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def body(self):
        return bytes(i % 251 for i in range(self.size))

    def close(self):
        self.closing.set()
        self.shutdown()
        self.server_close()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def do_GET(self):
        s = self.server
        s.requests.append((self.path, self.headers.get('Range'), self.headers.get('X-Worker-Key') == KEY))
        if not self.path.endswith('/result'):
            self.send_error(404)
            return
        body = s.body()
        self.send_response(200)
        self.send_header('Content-Type', 'application/zip')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body[:s.first])
            self.wfile.flush()
            if s.hang:
                s.closing.wait(60)
                return
            at = s.first
            while at < len(body) and not s.closing.is_set():
                time.sleep(s.every)
                self.wfile.write(body[at:at + s.chunk])
                self.wfile.flush()
                at += s.chunk
        except OSError:                         # the client gave up
            pass


class Download:
    """The cases, for a Garlic whose curl is the computer's (Curl) or curlshim's (Shim)."""
    subprocess = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = patch.dict(os.environ, NO_PROXY_ENV)
        env.start()
        self.addCleanup(env.stop)
        sub = patch.object(garlic, 'subprocess', self.subprocess)
        sub.start()
        self.addCleanup(sub.stop)
        self.out = os.path.join(self.tmp, 'job', 'image.zip')

    def serve(self, **kw):
        s = Result(**kw)
        self.addCleanup(s.close)
        g = garlic.Garlic(s.url, KEY, '')
        g.SEND_TIMEOUT = 1                      # the old fixed time for a result (320 s), scaled: never applies now
        g.RESULT_STALL_TIME = 1                 # curl's --speed-time is whole seconds
        g.RESULT_FLOOR = 400                    # bytes a second
        g.RESULT_TIMEOUT = 30
        g.RESULT_WAITS = (0.05,) * 5
        return s, g

    def test_a_slow_but_steady_result_runs_past_the_old_limit_and_comes_through(self):
        # 2,000 bytes a second (well above the floor) for about 3 s: three times SEND_TIMEOUT, which used to cut it
        s, g = self.serve(size=6000, chunk=100, every=0.05)
        t0 = time.monotonic()
        g._result('job1', self.out)
        took = time.monotonic() - t0
        self.assertGreater(took, 2 * g.SEND_TIMEOUT)
        self.assertEqual(Path(self.out).read_bytes(), s.body())
        self.assertEqual(len(s.requests), 1)    # one try, never cut and started again
        self.assertTrue(s.requests[0][2])       # with the worker key

    def test_a_stalled_result_fails_with_a_stall_error_saying_how_much_came(self):
        s, g = self.serve(size=10000, first=1000, hang=True)
        g.RESULT_TRIES = 2
        t0 = time.monotonic()
        with self.assertRaises(garlic.NetworkError) as c:
            g._result('job1', self.out)
        self.assertLess(time.monotonic() - t0, 15)          # given up at the stall, not at RESULT_TIMEOUT
        e = c.exception
        self.assertEqual(e.exit, 28)
        self.assertIn('the download stalled (under 400 bytes/s for 1 s) with 1,000 of 10,000 bytes received', str(e))
        self.assertFalse(os.path.exists(self.out))          # no part of it left
        self.assertEqual(len(s.requests), 2)                # tried again, as any download that didn't come through
        # not resumed: GarlicSaves' result endpoint isn't known to answer a Range request, so each try asks for it all
        self.assertEqual([r[1] for r in s.requests], [None, None])
        pending = garlic.ResultPending('job1', e)
        self.assertIn('stalled', str(pending))
        self.assertIn('1,000 of 10,000 bytes received', str(pending))

    def test_a_trickle_under_the_floor_is_a_stall_though_bytes_still_come(self):
        s, g = self.serve(size=20000, chunk=10, every=0.1)  # 100 bytes a second, under the 400 floor
        g.RESULT_TRIES = 1
        with self.assertRaises(garlic.NetworkError) as c:
            g._result('job1', self.out)
        self.assertIn('the download stalled', str(c.exception))
        self.assertIn('of 20,000 bytes received', str(c.exception))
        self.assertFalse(os.path.exists(self.out))

    def test_the_overall_upper_bound_still_ends_a_download(self):
        s, g = self.serve(size=20000, chunk=100, every=0.05)    # about 10 s at 2,000 bytes a second
        g.RESULT_TIMEOUT = 2
        t0 = time.monotonic()
        with self.assertRaises(garlic.NetworkError) as c:
            g._result('job1', self.out)
        self.assertLess(time.monotonic() - t0, 9)
        self.assertIn('the download ran out of time after', str(c.exception))
        self.assertIn('of 20,000 bytes received', str(c.exception))
        self.assertEqual(len(s.requests), 1)    # no time left for another try
        self.assertFalse(os.path.exists(self.out))

    def test_cancel_ends_a_long_download_at_once(self):
        s, g = self.serve(size=200000, chunk=100, every=0.05)   # about 100 s
        g.stop = threading.Event()
        threading.Timer(0.7, g.stop.set).start()
        t0 = time.monotonic()
        with self.assertRaises(garlic.Cancelled):
            g._result('job1', self.out)
        self.assertLess(time.monotonic() - t0, 5)
        self.assertFalse(os.path.exists(self.out))

    def test_the_result_download_tells_curl_the_floor_and_the_stall_time(self):
        seen = []

        def curl(args, **kw):
            seen.append(kw)
            return 200, {}, b''
        g = garlic.Garlic('https://garlic.invalid', KEY, '')
        g._curl = curl
        g._result('job1', self.out)
        self.assertEqual((seen[0]['stall'], seen[0]['floor']), (garlic.Garlic.RESULT_STALL_TIME, garlic.Garlic.RESULT_FLOOR))
        self.assertGreater(seen[0]['timeout'], garlic.Garlic.SEND_TIMEOUT)


@unittest.skipUnless(shutil.which('curl'), 'no curl on this computer')
class Curl(Download, unittest.TestCase):
    subprocess = __import__('subprocess')


class Shim(Download, unittest.TestCase):
    subprocess = curlshim.Subprocess()


class Limits(unittest.TestCase):
    def test_the_limits(self):
        G = garlic.Garlic
        self.assertEqual((G.RESULT_FLOOR, G.RESULT_STALL_TIME, G.RESULT_TIMEOUT), (1024, 60, 30 * 60))
        self.assertGreater(G.RESULT_TIMEOUT, G.SEND_TIMEOUT)
        # GitHub #389's result: 8,388,768 bytes at about 9 KB/s takes about 15 minutes, within RESULT_TIMEOUT
        self.assertLess(8388768 / (9 * 1024), G.RESULT_TIMEOUT)

    def test_the_upload_keeps_its_limits(self):
        G = garlic.Garlic
        self.assertEqual((G.SEND_TIMEOUT, G.STALL_TIME), (320, 15))

    def test_the_curl_line(self):
        g = garlic.Garlic('https://garlic.invalid', KEY, '')
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            return __import__('subprocess').CompletedProcess(cmd, 0, b'HTTP/1.1 200 OK\r\n\r\n', b'')
        with patch.object(garlic.subprocess, 'run', run), patch.object(garlic, 'revoke_args', return_value=[]):
            g._curl(['https://garlic.invalid/x'], timeout=1800, stall=60, floor=1024)
            g._curl(['https://garlic.invalid/y'], timeout=320, stall=15)
        arg = lambda cmd, name: cmd[cmd.index(name) + 1]
        self.assertEqual([arg(seen[0], n) for n in ('-m', '--speed-limit', '--speed-time')], ['1800', '1024', '60'])
        self.assertEqual([arg(seen[1], n) for n in ('-m', '--speed-limit', '--speed-time')], ['320', '1', '15'])

    def test_rate_and_span_words(self):
        self.assertEqual(garlic._rate_text(1024), '1 KB/s')
        self.assertEqual(garlic._rate_text(400), '400 bytes/s')
        self.assertEqual(garlic._span_text(1800), '30 min')
        self.assertEqual(garlic._span_text(60), '60 s')


class ShimFloor(unittest.TestCase):
    """curlshim's --speed-limit: above 1 a floor in bytes a second; at 1 (every other caller) nothing moving, as before."""

    def run_shim(self, server, limit, span):
        out = os.path.join(tempfile.mkdtemp(), 'x')
        self.addCleanup(shutil.rmtree, os.path.dirname(out), True)
        with patch.dict(os.environ, NO_PROXY_ENV):
            return curlshim.run(['curl', '-q', '-sS', '-m', '30', '--speed-limit', str(limit), '--speed-time', str(span),
                                 '-D', '-', '-o', out, server.url + '/api/v1/jobs/j/result'], capture_output=True)

    def test_a_slow_trickle_passes_at_one_byte_a_second_and_fails_a_floor(self):
        s = Result(size=300, chunk=10, every=0.1)       # 100 bytes a second for 3 s
        self.addCleanup(s.close)
        self.assertEqual(self.run_shim(s, 1, 1).returncode, 0)
        r = self.run_shim(s, 400, 1)
        self.assertEqual(r.returncode, 28)
        self.assertIn(b'Operation too slow', r.stderr)

    def test_its_max_time_says_how_much_came(self):
        s = Result(size=20000, chunk=100, every=0.05)
        self.addCleanup(s.close)
        with patch.dict(os.environ, NO_PROXY_ENV):
            r = curlshim.run(['curl', '-q', '-sS', '-m', '1', '-D', '-', '-o', os.devnull, s.url + '/api/v1/jobs/j/result'],
                             capture_output=True)
        self.assertEqual(r.returncode, 28)
        self.assertRegex(r.stderr.decode(), r'Operation timed out after \d+ milliseconds with \d+ out of 20000 bytes received')

    def test_its_popen_takes_the_config_on_standard_input_and_a_timeout(self):
        s = Result(size=3000, chunk=1000, every=0.3)
        self.addCleanup(s.close)
        sub = curlshim.Subprocess()
        with patch.dict(os.environ, NO_PROXY_ENV):
            p = sub.Popen(['curl', '-q', '-sS', '-D', '-', '-K', '-', s.url + '/api/v1/jobs/j/result'],
                          stdin=sub.PIPE, stdout=sub.PIPE, stderr=sub.PIPE)
            with self.assertRaises(sub.TimeoutExpired):
                p.communicate(('header = "X-Worker-Key: %s"\n' % KEY).encode(), timeout=0.1)
            out, err = p.communicate(None, timeout=10)
        self.assertEqual(p.returncode, 0)
        self.assertTrue(out.endswith(s.body()))
        self.assertTrue(s.requests[0][2])       # the key came on standard input


if __name__ == '__main__':
    unittest.main()
