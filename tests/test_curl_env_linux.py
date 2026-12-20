# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The packaged Linux app's curl for savegarage.dev (the key relay, the backup service, the 3D models' grant, the line
and enrolment) gets the library path the app was started with, as garlic.py's curl and the update check do
(garlic.curl_env).

Seen with the 1.63.1 Linux build on Kali Linux (curl 8.22.0, built for OpenSSL 3.6; the build carries OpenSSL 3.0):
these calls gave curl the app's own LD_LIBRARY_PATH, and curl ended before it sent anything, exit 1:
"curl: .../SaveGarage/_internal/libssl.so.3: version `OPENSSL_3.5.0' not found (required by .../libcurl.so.4)".
GET /api/models3d said gate "network", and nothing reached the grant's address (a listener on 127.0.0.1 in its place).

No curl runs here: subprocess.run and Popen are replaced, and what they were given is looked at."""
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import assetgrant  # noqa: E402
import garlic  # noqa: E402
import installtoken  # noqa: E402
import relayworker  # noqa: E402
import saveline  # noqa: E402

BUNDLE = '/home/deck/Downloads/SaveGarage/_internal'
TOKEN = 'c' * 64
URL = 'http://127.0.0.1:9/x'


class Refused(OSError):
    """What the stand-in for subprocess.run and Popen raises, once it has kept what it was given."""


class CurlEnvironment(unittest.TestCase):
    def given(self, call, env, frozen=True, platform='linux'):
        """The env= each curl started by call() was given: [None] for one that got none (this process's own)."""
        seen = []

        def fake(cmd, *args, **kw):
            seen.append(kw.get('env'))
            raise Refused('not started')
        with patch.dict(os.environ, env, clear=False), patch.object(sys, 'platform', platform), \
                patch.object(sys, 'frozen', frozen, create=True), patch.object(subprocess, 'run', fake), \
                patch.object(subprocess, 'Popen', fake):
            for k in ('LD_LIBRARY_PATH', 'LD_LIBRARY_PATH_ORIG'):
                if k not in env:
                    os.environ.pop(k, None)
            try:
                call()
            except (Refused, assetgrant.GrantError, saveline.LineDown, garlic.NetworkError):
                pass
        return seen

    CALLS = {
        'the 3D models\' grant': lambda: assetgrant.ask(TOKEN, '9.9.9', url=URL),
        'the line\'s status': lambda: saveline.curl_fetch(URL),
        'the line': lambda: saveline.curl_transport(URL, b'{}', {}),
        'the key relay': lambda: relayworker.RelayWorker(url=URL, token=TOKEN, version='9.9.9')._post(b'\0' * 32, 5),
        'the backup service\'s status': lambda: relayworker.RelayCrypto(url=URL, token=TOKEN)._status_info(['curl', URL]),
        'the backup service': lambda: relayworker.run_stoppable(['curl', URL], b'', 5),
        'the backup service, with Cancel': lambda: relayworker.run_stoppable(['curl', URL], b'', 5, threading.Event()),
        'enrolment': lambda: installtoken.enroll(TOKEN, 'a' * 32, URL),
    }

    def test_bundle_path_not_passed_on(self):
        for what, call in self.CALLS.items():
            seen = self.given(call, {'LD_LIBRARY_PATH': BUNDLE})
            self.assertEqual(len(seen), 1, what)
            self.assertIsNotNone(seen[0], what)
            self.assertNotIn('LD_LIBRARY_PATH', seen[0], what)

    def test_the_users_own_path_is_kept(self):
        for what, call in self.CALLS.items():
            seen = self.given(call, {'LD_LIBRARY_PATH': BUNDLE + ':/opt/lib', 'LD_LIBRARY_PATH_ORIG': '/opt/lib'})
            self.assertEqual([e and e.get('LD_LIBRARY_PATH') for e in seen], ['/opt/lib'], what)

    def test_not_packaged_or_not_linux_unchanged(self):
        for what, call in self.CALLS.items():
            self.assertEqual(self.given(call, {'LD_LIBRARY_PATH': '/x'}, frozen=False), [None], what)
            self.assertEqual(self.given(call, {'LD_LIBRARY_PATH': '/x'}, platform='darwin'), [None], what)


if __name__ == '__main__':
    unittest.main()
