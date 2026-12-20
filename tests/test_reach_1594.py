# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.4: reachable() asks GarlicSaves' API (/api/v1/stats), not its home page. On 12 Dec 2026 Cloudflare kept its
browser check on the home page for hours after the API answered apps again, so the home-page probe said unreachable
and Save Garage showed the decryption service as offline and refused Try again while GarlicSaves worked."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garlic  # noqa: E402


def answer(status, headers):
    head = 'HTTP/2 %d\r\n' % status + ''.join('%s: %s\r\n' % kv for kv in headers.items()) + '\r\n'
    return head.encode()


class Reach(unittest.TestCase):
    def run_probe(self, status, headers):
        g = garlic.Garlic('https://garlicsaves.com')
        seen = {}

        def fake(cmd, **kw):
            seen['url'] = cmd[-1]
            return subprocess.CompletedProcess(cmd, 0, answer(status, headers) + b'\n%d' % status if False else answer(status, headers), b'')
        with patch.object(garlic.subprocess, 'run', side_effect=fake), patch.object(garlic, 'curl_exit', return_value=0), \
                patch.object(garlic, 'parse_response', return_value=(status, {k.lower(): v for k, v in headers.items()}, b'')):
            ok = g.reachable()
        return ok, seen['url']

    def test_asks_the_api_not_the_home_page(self):
        ok, url = self.run_probe(200, {'content-type': 'application/json'})
        self.assertTrue(ok)
        self.assertEqual(url, 'https://garlicsaves.com/api/v1/stats')

    def test_browser_check_on_the_api_is_unreachable(self):
        ok, _ = self.run_probe(403, {'content-type': 'text/html', 'cf-mitigated': 'challenge'})
        self.assertFalse(ok)

    def test_busy_is_reachable(self):
        ok, _ = self.run_probe(429, {'content-type': 'application/json'})
        self.assertTrue(ok)


if __name__ == '__main__':
    unittest.main()
