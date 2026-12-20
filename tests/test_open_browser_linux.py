"""The page opens in the browser on Linux from the packaged app (app.open_browser; Discord, gumpton on a Steam Deck,
1.51.0: kde-open loaded the app's bundled libssl through the inherited LD_LIBRARY_PATH and failed). The opener gets the
library path the app was started with, and the app's own is put back afterwards."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import os
import unittest
import webbrowser
from unittest.mock import patch

import synth  # noqa: F401  (puts engine on sys.path)
import app

BUNDLE = '/home/deck/Downloads/SaveGarage/_internal'


class OpenBrowser(unittest.TestCase):
    def opened_with(self, env, frozen=True, platform='linux'):
        seen = {}

        def fake_open(url):
            seen['url'], seen['ld'] = url, os.environ.get('LD_LIBRARY_PATH')
            return True
        with patch.dict(os.environ, env, clear=False), patch.object(sys, 'platform', platform), \
                patch.object(sys, 'frozen', frozen, create=True), patch.object(webbrowser, 'open', fake_open):
            for k in ('LD_LIBRARY_PATH', 'LD_LIBRARY_PATH_ORIG'):
                if k not in env:
                    os.environ.pop(k, None)
            self.assertTrue(app.open_browser('http://127.0.0.1:8765'))
            after = os.environ.get('LD_LIBRARY_PATH')
        return seen['ld'], after

    def test_bundle_path_not_passed_on(self):
        self.assertEqual(self.opened_with({'LD_LIBRARY_PATH': BUNDLE}), (None, BUNDLE))

    def test_the_users_own_path_is_kept(self):
        got = self.opened_with({'LD_LIBRARY_PATH': BUNDLE + ':/opt/lib', 'LD_LIBRARY_PATH_ORIG': '/opt/lib'})
        self.assertEqual(got, ('/opt/lib', BUNDLE + ':/opt/lib'))

    def test_not_packaged_or_not_linux_unchanged(self):
        self.assertEqual(self.opened_with({'LD_LIBRARY_PATH': '/x'}, frozen=False), ('/x', '/x'))
        self.assertEqual(self.opened_with({'LD_LIBRARY_PATH': '/x'}, platform='darwin'), ('/x', '/x'))


if __name__ == '__main__':
    unittest.main()
