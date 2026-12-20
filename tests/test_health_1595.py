"""1.59.5: reachable() reads GarlicSaves' own "health" in /api/v1/stats (added by GarlicSaves for apps)."""
import http.server
import json
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
import garlic  # noqa: E402


class Health(unittest.TestCase):
    def test_values(self):
        h = lambda d: garlic.stats_health(json.dumps(d).encode())
        self.assertTrue(h({'health': 'online', 'workers_online': 0}))
        self.assertTrue(h({'health': 'Online'}))
        self.assertFalse(h({'health': 'offline', 'workers_online': 26}))
        self.assertFalse(h({'health': 'maintenance'}))
        self.assertTrue(h({'health': 'busy', 'workers_online': 3}))
        self.assertFalse(h({'health': 'busy', 'workers_online': 0}))
        self.assertTrue(h({'workers_online': 26}))
        self.assertFalse(h({'workers_online': 0}))
        self.assertTrue(h({}))
        self.assertTrue(garlic.stats_health(b''))
        self.assertTrue(garlic.stats_health(b'not json'))
        self.assertTrue(garlic.stats_health(b'[1]'))


class Server(http.server.ThreadingHTTPServer):
    def __init__(self, body):
        outer = self
        self.body = body

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                b = outer.body
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        super().__init__(('127.0.0.1', 0), H)
        threading.Thread(target=self.serve_forever, daemon=True).start()
        self.url = 'http://127.0.0.1:%d' % self.server_address[1]


class Reachable(unittest.TestCase):
    def check(self, d):
        srv = Server(json.dumps(d).encode())
        try:
            return garlic.Garlic(srv.url).reachable()
        finally:
            srv.shutdown()

    def test_online(self):
        self.assertTrue(self.check({'health': 'online', 'workers_online': 26}))

    def test_offline(self):
        self.assertFalse(self.check({'health': 'offline', 'workers_online': 26}))

    def test_no_health(self):
        self.assertTrue(self.check({'workers_online': 2}))


if __name__ == '__main__':
    unittest.main()
