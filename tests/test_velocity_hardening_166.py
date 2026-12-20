# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""velocity-hardening-166: the default-on Velocity crypt failover reads a remote server's response, so two guards from
engine/garlic.Garlic that the first cut missed are enforced here too (found in a post-release security review):
  * the raw HTTP body is read with a size cap (MAX_RESPONSE), so a hostile or broken server cannot make the app
    allocate an unbounded response before it is unpacked;
  * redirects are refused (like garlic), so a 3xx cannot bounce the request, with its bearer token, to localhost/LAN.
"""
import io
import sys
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import velocity  # noqa: E402


class CappedRead(unittest.TestCase):
    class _Stream:
        def __init__(self, total, chunk=4096):
            self.left, self.chunk = total, chunk

        def read(self, n):
            if self.left <= 0:
                return b''
            take = min(n, self.chunk, self.left)
            self.left -= take
            return b'x' * take

    def test_under_the_cap_reads_the_whole_body(self):
        data = velocity._read_capped(self._Stream(1000), 2000)
        self.assertEqual(data, b'x' * 1000)

    def test_at_the_cap_is_allowed(self):
        data = velocity._read_capped(self._Stream(2000), 2000)
        self.assertEqual(len(data), 2000)

    def test_over_the_cap_is_refused_without_reading_it_all(self):
        huge = self._Stream(10 ** 9)                       # a pretend multi-hundred-MB body
        with self.assertRaises(velocity.VelocityError):
            velocity._read_capped(huge, 2000)
        # it stopped at the cap: far more than cap+chunk is still unread, so nothing was fully materialised
        self.assertGreater(huge.left, 10 ** 9 - 10 ** 6)

    def test_the_response_cap_is_bounded_and_sane(self):
        self.assertLessEqual(velocity.MAX_RESPONSE, 1 << 30)   # under the unpacked cap, never unbounded
        self.assertLess(velocity.MAX_ERROR_BODY, velocity.MAX_RESPONSE)


class NoRedirect(unittest.TestCase):
    def test_redirect_request_returns_none(self):
        h = velocity._NoRedirect()
        self.assertIsNone(h.redirect_request(object(), io.BytesIO(b''), 302, 'Found',
                                             {}, 'http://127.0.0.1/evil'))

    def test_the_default_opener_refuses_redirects(self):
        vc = velocity.VelocityCrypt(base_url='https://api.vty.dev')
        redirectors = [h for h in vc._opener.handlers if isinstance(h, urllib.request.HTTPRedirectHandler)]
        self.assertTrue(redirectors)
        for h in redirectors:
            self.assertIsInstance(h, velocity._NoRedirect)
            self.assertIsNone(h.redirect_request(object(), io.BytesIO(b''), 302, 'Found', {}, 'http://127.0.0.1/evil'))


if __name__ == '__main__':
    unittest.main()
