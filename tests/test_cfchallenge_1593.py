# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.3: Cloudflare's browser check in front of GarlicSaves ("Just a moment...", HTTP 403, cf-mitigated: challenge,
an HTML page) is GarlicSaves being unavailable to apps (garlic.Challenged, an Unavailable, so the backup service gets
the job), not a sign-in refusal, not "internal" (12 Dec 2026: every request to garlicsaves.com got that page)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garlic  # noqa: E402

PAGE = b'<!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title></head></html>'
CF = {'content-type': 'text/html; charset=UTF-8', 'cf-mitigated': 'challenge', 'server': 'cloudflare'}


class Challenge(unittest.TestCase):
    def g(self, status=403, headers=CF, body=PAGE):
        g = garlic.Garlic.__new__(garlic.Garlic)
        g.key, g.refused_key, g.limited_until, g.server = 'k', None, 0.0, 'https://garlicsaves.com'
        g._curl = lambda *a, **k: (status, dict(headers), body)
        return g

    def test_detects_the_check(self):
        self.assertTrue(garlic._challenge(403, CF))
        self.assertTrue(garlic._challenge(503, {'cf-mitigated': 'challenge'}))
        self.assertTrue(garlic._challenge(403, {'content-type': 'text/html'}))
        self.assertFalse(garlic._challenge(403, {'content-type': 'application/json'}))
        self.assertFalse(garlic._challenge(200, {'content-type': 'text/html'}))

    def test_json_answer_is_unavailable_not_refused(self):
        g = self.g()
        with self.assertRaises(garlic.Challenged) as e:
            g._json(['x'])
        self.assertIsInstance(e.exception, garlic.Unavailable)
        self.assertIn(garlic.Unavailable, garlic.FailoverGarlic.RETRYABLE)
        self.assertIsNone(g.refused_key)            # the key isn't marked refused
        self.assertEqual(e.exception.status, 403)
        self.assertNotIn('Just a moment', str(e.exception))

    def test_api_403_in_json_is_still_a_refusal(self):
        g = self.g(headers={'content-type': 'application/json'}, body=b'{"error": "forbidden"}')
        with self.assertRaises(garlic.KeyDisabled):
            g._json(['x'])


if __name__ == '__main__':
    unittest.main()
