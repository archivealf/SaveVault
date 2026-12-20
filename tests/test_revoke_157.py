"""1.57.0 Windows sign-in bug (bozedd, Dutch Windows, curl 8.18.0 with Schannel): the sign-in failed with
signin_unreachable and Show details read "curl exit code: 35 ... curl: (35) schannel: next InitializeSecurityContext
failed: CRYPT_E_NO_REVOCATION_CHECK (0x80092012)". Windows' curl checks a certificate's revocation and, by default, fails
the whole connection when the revocation server (CRL or OCSP) can't be reached: a firewall, antivirus, proxy or a
school, work or ISP network that blocks it is enough. CRYPT_E_REVOCATION_OFFLINE (0x80092013) is the same thing.

Every curl Save Garage runs on Windows now gets --ssl-revoke-best-effort (curl 7.70+), asked of curl --version once and
kept (garlic.revoke_args): the certificate is still checked and a revoked one still refused; only an unreachable
revocation server no longer ends the connection. Never --ssl-no-revoke, never -k. An older curl that still fails that
way gives a clear error, tls_revocation_check, instead of signin_unreachable / garlic_unreachable / xbox_keys_download.
macOS and Linux are unchanged. These tests build the real curl argv each call site hands subprocess."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garlic
import installtoken
import relayworker
import updater

FLAG = '--ssl-revoke-best-effort'
NEVER = ('--ssl-no-revoke', '-k', '--insecure')
NO_PROXY_ENV = {n: '' for n in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY',
                                'no_proxy', 'NO_PROXY')}
NEW = b'curl 8.18.0 (Windows) libcurl/8.18.0 Schannel zlib/1.3.1 WinIDN\r\nRelease-Date: 2025-12-03\r\n'
EDGE = b'curl 7.70.0 (x86_64-pc-win32) libcurl/7.70.0 Schannel\r\n'
OLD = b'curl 7.55.1 (Windows) libcurl/7.55.1 WinSSL\r\n'
# what the Windows curl said in the report, and its CRYPT_E_REVOCATION_OFFLINE twin
SAID = ('curl: (35) schannel: next InitializeSecurityContext failed: CRYPT_E_NO_REVOCATION_CHECK (0x80092012) - '
        'De intrekkingsfunctie kan de intrekking niet controleren omdat de intrekkingsserver offline is.')
SAID_OFFLINE = ('curl: (35) schannel: next InitializeSecurityContext failed: Unknown error (0x80092013) - '
                'The revocation function was unable to check revocation because the revocation server was offline.')
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']


class Curl:
    """A stand-in for subprocess.run: answers curl --version with `version` and counts it; any other command is kept
    and ends as `rc` with `stderr` (no network)."""

    def __init__(self, version=NEW, rc=None, stderr=b''):
        self.version, self.rc, self.stderr = version, rc, stderr
        self.probes, self.cmds = 0, []

    def __call__(self, cmd, **kw):
        if cmd[1:] == ['--version']:
            self.probes += 1
            return subprocess.CompletedProcess(cmd, 0, self.version, b'')
        self.cmds.append(cmd)
        if self.rc is None:
            raise OSError(2, 'No such file or directory')    # stop before any network, keep the built argv
        return subprocess.CompletedProcess(cmd, self.rc, b'', self.stderr)


class FakeProc:
    """A stand-in for the Popen Fetcher.get reads: no output, exit rc, stderr err."""

    def __init__(self, rc, err):
        import io
        self.rc, self.stdout, self.stderr = rc, io.BytesIO(b''), io.BytesIO(err)

    def wait(self, timeout=None):
        return self.rc

    def poll(self):
        return self.rc

    def kill(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        garlic._REVOKE.clear()                  # what revoke_args learnt about a curl, per test
        self.addCleanup(garlic._REVOKE.clear)

    def windows(self, on=True):
        p = patch.object(garlic, 'schannel', lambda: on)
        p.start()
        self.addCleanup(p.stop)

    def assert_safe(self, cmd):
        for bad in NEVER:
            self.assertNotIn(bad, cmd, 'never %s: %r' % (bad, cmd))
        self.assertEqual(cmd[1], '-q', '-q must stay first so ~/.curlrc is kept out')

    def garlic_cmds(self, fake):
        """The sign-in's and the reachability probe's curl commands, built for real."""
        with patch.dict(os.environ, NO_PROXY_ENV):
            g = garlic.Garlic('https://127.0.0.1:9')
        g.user_agent = garlic.user_agent('1.57.0')
        g.curl = 'curl'                         # the same curl as fetcher_cmd's, as on Windows (System32's)
        g._curl_version = 'curl (test)'         # Show details' own curl --version (diagnose) is not what is counted here
        with patch.object(garlic.subprocess, 'run', fake):
            with self.assertRaises(garlic.SignInError):
                g._device('/api/v1/device/code', {'name': 'Save Garage'})
            g.reachable()
        return fake.cmds

    def fetcher_cmd(self, fake_run):
        seen = []

        def popen(cmd, **kw):
            seen.append(cmd)
            raise OSError(2, 'No such file or directory')
        f = updater.Fetcher(proxy='', curl='curl', user_agent='test')
        with patch.object(garlic.subprocess, 'run', fake_run), patch.object(updater.subprocess, 'Popen', popen):
            with self.assertRaises(updater.UpdateError):
                f.get('https://api.github.com/repos/NotHGM/save-garage/releases/latest', limit=1 << 20, timeout=10)
        self.assertTrue(seen, 'Fetcher.get built no curl command')
        return seen[0]


class Argv(Base):
    def test_windows_with_a_new_curl_gets_the_flag_everywhere(self):
        self.windows()
        fake = Curl(NEW)
        cmds = self.garlic_cmds(fake)
        self.assertEqual(len(cmds), 2)
        cmds.append(self.fetcher_cmd(fake))
        for cmd in cmds:
            self.assertIn(FLAG, cmd)
            self.assertEqual(cmd[1:4], ['-q', '-sS', FLAG])
            self.assert_safe(cmd)

    def test_curl_7_70_is_new_enough(self):
        self.windows()
        for cmd in self.garlic_cmds(Curl(EDGE)):
            self.assertIn(FLAG, cmd)

    def test_an_older_windows_curl_gets_nothing_it_would_refuse(self):
        self.windows()
        for version in (OLD, b'', b'not curl at all\n', b'curl 7.69.1 (Windows) libcurl/7.69.1 Schannel\n'):
            garlic._REVOKE.clear()
            fake = Curl(version)
            cmds = self.garlic_cmds(fake) + [self.fetcher_cmd(fake)]
            for cmd in cmds:
                self.assertNotIn(FLAG, cmd, version)
                self.assert_safe(cmd)

    def test_a_curl_that_cannot_run_gets_no_flag(self):
        self.windows()

        def broken(cmd, **kw):
            raise OSError(2, 'No such file or directory')
        with patch.object(garlic.subprocess, 'run', broken):
            self.assertEqual(garlic.revoke_args('curl'), [])

    def test_macos_and_linux_are_unchanged(self):
        self.windows(False)
        fake = Curl(NEW)
        cmds = self.garlic_cmds(fake) + [self.fetcher_cmd(fake)]
        for cmd in cmds:
            self.assertNotIn(FLAG, cmd)
            self.assert_safe(cmd)
        self.assertEqual(fake.probes, 0, 'curl --version is not even asked off Windows')

    def test_the_real_platform_check(self):
        self.assertEqual(garlic.schannel(), os.name == 'nt')

    def test_relay_and_enrol_curls_get_it_too(self):
        self.windows()
        fake = Curl(NEW)
        cmds = []

        def run(cmd, **kw):
            if cmd[1:] == ['--version']:
                return fake(cmd, **kw)
            cmds.append(cmd)
            raise OSError(2, 'No such file or directory')
        with patch.object(garlic.subprocess, 'run', run), patch.object(relayworker.subprocess, 'run', run), \
                patch.object(installtoken.subprocess, 'run', run):
            rw = relayworker.RelayCrypto(url='https://127.0.0.1:9/crypt', token='0' * 64)
            self.assertEqual(rw.status(), 'unknown')
            with self.assertRaises(OSError):
                installtoken.enroll('0' * 64, 'a' * 32, 'https://127.0.0.1:9/enroll', curl='curl')
        self.assertEqual(len(cmds), 2)
        for cmd in cmds:
            self.assertIn(FLAG, cmd)
            self.assert_safe(cmd)

    def test_no_call_site_can_turn_the_check_off(self):
        # in the source itself: no curl line anywhere passes --ssl-no-revoke, -k or --insecure
        for name in ('garlic.py', 'updater.py', 'relayworker.py', 'installtoken.py', 'app.py'):
            text = (ROOT / 'engine' / name).read_text(encoding='utf-8')
            self.assertNotIn("'--ssl-no-revoke'", text, name)
            self.assertNotIn("'--insecure'", text, name)
            self.assertNotRegex(text, r"""['"]-k['"]""", name)
        # every curl command line the engine builds goes through revoke_args
        for name in ('garlic.py', 'updater.py', 'relayworker.py', 'installtoken.py'):
            text = (ROOT / 'engine' / name).read_text(encoding='utf-8')
            for m in re.finditer(r"\[[\w.]*curl, '-q', '-sS'(.{0,40})", text):
                self.assertTrue(m.group(1).startswith('] + garlic.revoke_args(') or m.group(1).startswith('] + revoke_args(')
                                or m.group(1).startswith('] + self._garlic.revoke_args('), (name, m.group(0)))


class Cached(Base):
    def test_curl_version_is_asked_once(self):
        self.windows()
        fake = Curl(NEW)
        for _ in range(3):
            self.garlic_cmds(fake)
            self.fetcher_cmd(fake)
        self.assertEqual(fake.probes, 1)
        self.assertEqual(len(fake.cmds), 6)
        self.assertTrue(all(FLAG in c for c in fake.cmds))

    def test_an_old_curl_is_asked_once_too(self):
        self.windows()
        fake = Curl(OLD)
        with patch.object(garlic.subprocess, 'run', fake):
            for _ in range(3):
                self.assertEqual(garlic.revoke_args('curl'), [])
        self.assertEqual(fake.probes, 1)

    def test_each_curl_is_asked_for_itself(self):
        self.windows()
        fake = Curl(NEW)
        with patch.object(garlic.subprocess, 'run', fake):
            self.assertEqual(garlic.revoke_args('a'), [FLAG])
            self.assertEqual(garlic.revoke_args('b'), [FLAG])
            self.assertEqual(garlic.revoke_args('a'), [FLAG])
        self.assertEqual(fake.probes, 2)


class Classified(Base):
    def test_revocation_failure(self):
        for said in (SAID, SAID_OFFLINE, 'CRYPT_E_REVOCATION_OFFLINE', 'failed: crypt_e_no_revocation_check',
                     '... (0x80092012) ...'):
            self.assertTrue(garlic.revocation_failure(35, said), said)
        self.assertFalse(garlic.revocation_failure(35, 'curl: (35) schannel: failed to receive handshake'))
        self.assertFalse(garlic.revocation_failure(60, SAID))
        self.assertFalse(garlic.revocation_failure(7, SAID))
        self.assertFalse(garlic.revocation_failure(None, SAID))
        self.assertFalse(garlic.revocation_failure(35, None))
        self.assertTrue(garlic.revocation_error(garlic.NetworkError('network: x', 35, SAID)))
        self.assertFalse(garlic.revocation_error(garlic.NetworkError('network: x', 7, 'curl: (7) refused')))
        self.assertFalse(garlic.revocation_error(OSError(SAID)))

    def test_sign_in_exit_35_with_that_text_is_tls_revocation_check(self):
        for said in (SAID, SAID_OFFLINE):
            fake = Curl(OLD, rc=35, stderr=said.encode('utf-8'))
            with patch.dict(os.environ, NO_PROXY_ENV):
                g = garlic.Garlic('https://127.0.0.1:9')
            with patch.object(garlic.subprocess, 'run', fake):
                with self.assertRaises(garlic.SignInError) as cm:
                    g._device('/api/v1/device/code', {'name': 'Save Garage'})
                self.assertEqual(cm.exception.code, 'tls_revocation_check')
                self.assertIn('curl exit code: 35', cm.exception.detail)        # Show details still has what curl said
                self.assertIn('0x8009201', cm.exception.detail)
                self.assertFalse(g.reachable())
                self.assertTrue(g.tls_revocation)

    def test_other_failures_stay_unreachable(self):
        for rc, said in ((35, 'curl: (35) schannel: failed to receive handshake, SSL/TLS connection failed'),
                         (7, 'curl: (7) Failed to connect'), (6, 'curl: (6) Could not resolve host')):
            fake = Curl(OLD, rc=rc, stderr=said.encode('utf-8'))
            with patch.dict(os.environ, NO_PROXY_ENV):
                g = garlic.Garlic('https://127.0.0.1:9')
            with patch.object(garlic.subprocess, 'run', fake):
                with self.assertRaises(garlic.SignInError) as cm:
                    g._device('/api/v1/device/code', {'name': 'Save Garage'})
                self.assertEqual(cm.exception.code, 'unreachable')
                self.assertFalse(g.reachable())
                self.assertFalse(g.tls_revocation)

    def test_a_download_ends_with_tls_revocation_check(self):
        f = updater.Fetcher(proxy='', curl='curl', user_agent='test')
        for rc, said, want in ((35, SAID, 'tls_revocation_check'), (35, SAID_OFFLINE, 'tls_revocation_check'),
                               (35, 'curl: (35) handshake failed', 'network'), (7, 'curl: (7) refused', 'network')):
            with patch.object(updater.subprocess, 'Popen', lambda cmd, **kw: FakeProc(rc, said.encode('utf-8'))):
                with self.assertRaises(updater.UpdateError) as cm:
                    f.get('https://raw.githubusercontent.com/x/y', limit=1 << 20, timeout=10)
            self.assertEqual(cm.exception.code, want, said)
            self.assertTrue(cm.exception.detail.startswith('curl exit %d: ' % rc))


class AppCodes(Base):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app

    def test_a_job_that_hits_it_says_so(self):
        app = self.app
        e = garlic.NetworkError('network: ' + SAID[:180], 35, SAID)
        self.assertEqual(app.decrypt_error(e)['code'], 'tls_revocation_check')
        e = garlic.NetworkError('network: curl: (7) refused', 7, 'curl: (7) refused')
        self.assertEqual(app.decrypt_error(e)['code'], 'garlic_unreachable')

    def test_an_unreachable_garlicsaves_says_which(self):
        app = self.app
        with patch.object(app.G, 'tls_revocation', True):
            self.assertEqual(app.unreachable_code(), 'tls_revocation_check')
        with patch.object(app.G, 'tls_revocation', False):
            self.assertEqual(app.unreachable_code(), 'garlic_unreachable')

    def test_the_key_file_download_says_so_and_is_not_retried(self):
        app = self.app
        gets = []

        class FakeFetcher:
            def __init__(self, proxy='', curl=None, user_agent=None):
                pass

            def get(self, *a, **kw):
                gets.append(a)
                raise updater.UpdateError('tls_revocation_check', 'curl exit 35: ' + SAID[:140])
        with patch.object(app.updater, 'Fetcher', FakeFetcher), patch.object(app, 'XBOX_KEYS_BACKOFF', 0):
            with self.assertRaises(app.Fail) as cm:
                app.xbox_fetch_keys()
        self.assertEqual(cm.exception.code, 'tls_revocation_check')
        self.assertIn('0x80092012', cm.exception.detail)
        self.assertEqual(len(gets), 1)              # a blocked revocation server stays blocked: no retry


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def strings(self):
        """The new English strings, as ui/app.js has them."""
        m = re.search(r"^    tls_revocation_check: '([^']+)',$", self.JS, re.M)
        self.assertTrue(m, 'ERR.tls_revocation_check')
        card = re.search(r"tls_revocation_check: \{title: '([^']+)',\s+why: '([^']+)',\s+steps: \[(.*?)\], fix: \{retry: true\}\}",
                         self.JS, re.S)
        self.assertTrue(card, 'PB.tls_revocation_check')
        steps = re.findall(r"'([^']+)'", card.group(3))
        upd = re.search(r"^    tls_revocation_check: '(Windows couldn’t check the download’s[^']+)'\};$", self.JS, re.M)
        self.assertTrue(upd, 'UPD_WHY.tls_revocation_check')
        return [m.group(1), card.group(1), card.group(2), upd.group(1)] + steps

    def test_wired_in_the_page(self):
        self.assertIn('tls_revocation_check: ERR.tls_revocation_check', self.JS)        # SIGNIN_ERR
        self.assertIn('signin_tls_revocation_check: PB.tls_revocation_check', self.JS)  # the sign-in's card
        self.assertEqual(len(self.strings()), 9)

    def test_no_em_dash(self):
        for s in self.strings():
            self.assertNotIn('\u2014', s)

    def test_translated_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.strings():
                self.assertIn(s, d, (code, s[:40]))
                self.assertTrue(d[s].strip(), (code, s[:40]))
                self.assertNotIn('\u2014', d[s], code)


if __name__ == '__main__':
    unittest.main()
