"""GarlicSaves answers HTTP 429 when its queue is full (backpressure, to let its workers drain), not because it is down.
Save Garage must read a 429 as "busy, it will retry shortly", never as the service being unreachable: reachable() stays
true on a 429 (and records the Retry-After as the rate limit GarlicSaves announced), and key_service_check reports
'limited' with the wait left, not 'unreachable'. The installation id GarlicSaves gives at sign-in rides every
worker-key request in the X-Installation-Id header (garlicsaves.com/api/docs), sent only when there is one, so today's
keys that have none still work exactly as before.

The real curl runs against a fake GarlicSaves on 127.0.0.1. Nothing goes to the network."""
import http.server
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garlic


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class FakeGarlicSaves(http.server.ThreadingHTTPServer):
    """Answers requests with a chosen status (and a Retry-After for a 429), with optional per-path overrides, and keeps
    the paths and headers each request carried, so a test can see what Save Garage sent."""

    def __init__(self, status=200, retry_after=None, statuses=None):
        self.status, self.retry_after, self.statuses = status, retry_after, statuses or {}
        self.seen, self.paths = [], []           # the headers and path of each request, in order
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def _answer(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                outer.seen.append(dict(self.headers))
                outer.paths.append(self.path)
                body = b'{}'
                status = outer.statuses.get(self.path, outer.status)
                self.send_response(status)
                if status == 429 and outer.retry_after is not None:
                    self.send_header('Retry-After', str(outer.retry_after))
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_GET = do_POST = _answer

            def log_message(self, *a):
                pass
        super().__init__(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Reachable(unittest.TestCase):
    def test_200_is_reachable_and_not_limited(self):
        srv = FakeGarlicSaves(200)
        try:
            g = garlic.Garlic(srv.url)
            self.assertTrue(g.reachable())
            self.assertFalse(g.limited())
        finally:
            srv.shutdown()

    def test_429_is_reachable_not_down(self):
        srv = FakeGarlicSaves(429, retry_after=120)
        try:
            g = garlic.Garlic(srv.url)
            self.assertTrue(g.reachable())                      # busy, not unreachable
            self.assertTrue(g.limited())                        # recorded as the rate limit it announced
            self.assertLessEqual(abs(g.limit_left() - 120), 3)  # the Retry-After it gave
        finally:
            srv.shutdown()

    def test_429_without_retry_after_uses_the_window(self):
        srv = FakeGarlicSaves(429)
        try:
            g = garlic.Garlic(srv.url)
            self.assertTrue(g.reachable())
            self.assertTrue(g.limited())
            self.assertLessEqual(abs(g.limit_left() - garlic.RATE_WINDOW), 3)
        finally:
            srv.shutdown()

    def test_5xx_is_not_reachable(self):
        srv = FakeGarlicSaves(503)
        try:
            g = garlic.Garlic(srv.url)
            self.assertFalse(g.reachable())
            self.assertFalse(g.limited())
        finally:
            srv.shutdown()

    def test_no_server_is_not_reachable(self):
        self.assertFalse(garlic.Garlic('http://127.0.0.1:%d' % free_port()).reachable())


class ChunkedUpload429(unittest.TestCase):
    """Pull request #357: a 429 to the upload API's first request (a save over CHUNK_SIZE) is GarlicSaves' rate limit,
    as a 429 to the job's request is: recorded with its Retry-After, and nothing more is sent while not holding."""

    def test_429_to_the_upload_is_the_rate_limit(self):
        import tempfile
        srv = FakeGarlicSaves(200, retry_after=90, statuses={'/api/upload/init': 429})
        try:
            g = garlic.Garlic(srv.url, key='w' * 40)
            g.CHUNK_SIZE = 16
            with tempfile.TemporaryDirectory() as folder:
                save = Path(folder) / 'save.bin'
                save.write_bytes(b'x' * 40)
                with self.assertRaises(garlic.RateLimited) as c:
                    g._submit({'operation': 'decrypt'}, str(save), 'save.bin')
            self.assertEqual(c.exception.retry_after, 90)
            self.assertTrue(g.limited())
            self.assertEqual(srv.paths, ['/api/upload/init'])
        finally:
            srv.shutdown()


class KeyServiceCheck(unittest.TestCase):
    """app.key_service_check (GET /api/key-check) classifies a GarlicSaves that answers only 429 as busy, not down."""

    def _check(self, g):
        import app
        with patch.object(app, 'G', g), patch.object(app, 'OWN', None), \
                patch.object(app, 'key_fallback_ready', lambda: False):
            return app.key_service_check()

    def test_429_reads_as_limited_not_unreachable(self):
        srv = FakeGarlicSaves(429, retry_after=90)
        try:
            st = self._check(garlic.Garlic(srv.url, key='k' * 40, install_id='inst-abc'))
            self.assertFalse(st['ready'])
            self.assertEqual(st['why'], 'limited')              # the busy card, not "Can't reach GarlicSaves"
            self.assertTrue(st['seconds'])
        finally:
            srv.shutdown()

    def test_a_truly_unreachable_service_still_reads_as_unreachable(self):
        st = self._check(garlic.Garlic('http://127.0.0.1:%d' % free_port(), key='k' * 40))
        self.assertFalse(st['ready'])
        self.assertEqual(st['why'], 'unreachable')


class InstallIdHeader(unittest.TestCase):
    def test_header_name_matches_the_docs(self):
        self.assertEqual(garlic.INSTALL_HEADER, 'X-Installation-Id')

    def test_sent_beside_the_key_when_present(self):
        srv = FakeGarlicSaves(200)
        try:
            g = garlic.Garlic(srv.url, key='w' * 40, install_id='inst-123')
            status, _headers, _body = g._curl([srv.url + '/x'], timeout=20)
            self.assertEqual(status, 200)
            sent = srv.seen[-1]
            self.assertEqual(sent.get('X-Worker-Key'), 'w' * 40)
            self.assertEqual(sent.get(garlic.INSTALL_HEADER), 'inst-123')
        finally:
            srv.shutdown()

    def test_absent_is_safe_and_sends_no_header(self):
        srv = FakeGarlicSaves(200)
        try:
            g = garlic.Garlic(srv.url, key='w' * 40)            # a key from before installation ids
            g._curl([srv.url + '/x'], timeout=20)
            sent = srv.seen[-1]
            self.assertEqual(sent.get('X-Worker-Key'), 'w' * 40)
            self.assertNotIn(garlic.INSTALL_HEADER, sent)
        finally:
            srv.shutdown()

    def test_an_invalid_install_id_is_dropped(self):
        g = garlic.Garlic('http://127.0.0.1:9', key='w' * 40, install_id='bad id with spaces')
        self.assertIsNone(g.install_id)

    def test_set_signin_pairs_key_and_install_and_clears_on_sign_out(self):
        g = garlic.Garlic('http://127.0.0.1:9')
        g.set_signin('w' * 40, 'inst-9')
        self.assertEqual((g.key, g.install_id), ('w' * 40, 'inst-9'))
        g.set_signin(None, 'inst-9')                            # signed out: no key, so no install id rides anything
        self.assertEqual((g.key, g.install_id), (None, None))


if __name__ == '__main__':
    unittest.main()
