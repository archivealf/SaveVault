# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (Discord, on 1.59.5, after the 13:58Z relay deploy): "Save Garage's backup service couldn't encrypt it either:
network: backup service: curl 28". curl 28 is curl's own time limit. Save Garage gave a whole /relay/crypt request 300 s
(curl --max-time 300: the upload, the wait for a work place, the job and the answer's download), while the relay's own
limits could add up to more before its answer even started: up to 210 s to send the body, then up to 90 s for the wait
and the job.

Now the relay starts every answer within 240 s of the request's arrival (SG_RELAY_CRYPT_TOTAL, the relay's side, which
1.59.x gets too) and gives the answer's write 180 s; Save Garage gives a whole request 420 s, and gives up a request
that moves no byte for STALL_TIME seconds (longer than the relay is ever silent while it works).

A real curl against a fake relay on 127.0.0.1 checks the stall limit both ways; nothing goes to a network."""
import http.server
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import garlic  # noqa: E402
import relayworker  # noqa: E402

TOKEN = 'c' * 64
ACCOUNT = '0123456789abcdef'
NAME = 'sdimg_SAVEDATASARC0000'
IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'I' * (0x10000 - 12)
RESULT = b'N' * 0x10000

# The relay's limits (savegarage-site relay/server.py, from the relaytime-160 change), and 1.59.x's whole request.
RELAY_TOTAL = 240           # SG_RELAY_CRYPT_TOTAL: the answer starts within this of the request's arrival
RELAY_ANSWER = 180          # ANSWER_SECONDS: the answer's write, in all
RELAY_SILENT = 90 + 15      # SG_RELAY_CRYPT_DEADLINE once the body is in, and the codec's own seconds
OLD_CLIENT = 300            # RelayCrypto.TIMEOUT up to 1.59.5


class Limits(unittest.TestCase):
    def test_the_whole_request_outlasts_the_relay(self):
        c = relayworker.RelayCrypto
        self.assertGreaterEqual(c.TIMEOUT, RELAY_TOTAL + RELAY_ANSWER)
        self.assertGreater(c.TIMEOUT, OLD_CLIENT)
        self.assertGreater(c.STALL_TIME, RELAY_SILENT)      # the relay working is never taken for a dead connection
        self.assertLess(c.STALL_TIME, c.TIMEOUT)
        self.assertLessEqual(RELAY_TOTAL + 60, OLD_CLIENT)  # and 1.59.x keeps a minute for its download

    def test_the_command_line_carries_them(self):
        seen = []

        def run(cmd, stdin, timeout, stop=None, cwd=None):
            seen.append((cmd, timeout))
            return b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n', b'', 0
        real = relayworker.run_stoppable
        relayworker.run_stoppable = run
        try:
            with tempfile.TemporaryDirectory() as d:
                src = Path(d) / NAME
                src.write_bytes(IMAGE)
                c = relayworker.RelayCrypto(url='http://127.0.0.1:1/relay/crypt', token=TOKEN, version='1.60.0')
                c.curl = 'curl'
                c._post('resign', str(src), 'application/octet-stream', NAME, ACCOUNT, '0' * 64, str(Path(d) / 'out'))
        finally:
            relayworker.run_stoppable = real
        cmd, timeout = seen[0]
        arg = lambda flag: cmd[cmd.index(flag) + 1]
        self.assertEqual((arg('-m'), arg('--connect-timeout'), arg('--speed-limit'), arg('--speed-time')),
                         ('420', '10', '1', '150'))
        self.assertEqual(timeout, 420 + 15)


class Relay(http.server.BaseHTTPRequestHandler):
    """Reads the whole body, stays silent for `silent` seconds as the relay does while its job runs, then answers."""
    silent = 0.0

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        while n > 0:
            n -= len(self.rfile.read(min(n, 65536)))
        time.sleep(self.silent)
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(RESULT)))
            self.end_headers()
            self.wfile.write(RESULT)
        except OSError:
            pass


@unittest.skipUnless(shutil.which('curl'), 'needs curl')
class Stall(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Relay)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name) / NAME
        self.src.write_bytes(IMAGE)
        self.c = relayworker.RelayCrypto(url='http://127.0.0.1:%d/relay/crypt' % self.srv.server_address[1],
                                         token=TOKEN, version='1.60.0', sleep=lambda s: None)
        self.c.TIMEOUT, self.c.STALL_TIME = 20, 3

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def test_a_relay_at_work_is_waited_for(self):
        Relay.silent = 1.5                                  # shorter than STALL_TIME: the job running, not a dead line
        out = Path(self.tmp.name) / 'out.img'
        self.assertEqual(self.c.resign(str(self.src), ACCOUNT, str(out)), str(out))
        self.assertEqual(out.read_bytes(), RESULT)

    def test_a_dead_connection_ends_at_the_stall_limit_not_the_whole_limit(self):
        # nothing moves: given up after about 3 s (curl's speed is an average over its last 5 s, so up to 5 s more),
        # not after the whole 20
        Relay.silent = 18
        t = time.monotonic()
        with self.assertRaises(relayworker.BackupNetworkError) as e:
            self.c.resign(str(self.src), ACCOUNT, str(Path(self.tmp.name) / 'out.img'))
        self.assertEqual(str(e.exception), 'network: backup service: curl 28')
        self.assertIsInstance(e.exception, garlic.NetworkError)
        self.assertLess(time.monotonic() - t, 12)


if __name__ == '__main__':
    unittest.main()
