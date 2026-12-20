"""1.53.0, #160 (and the same text on Discord): "Check Xbox Account" failed with "Native broker initialization failed:
0x80131501 / System.Management.Automation.RuntimeException / Native server profile verification failed" and the page
said no account was signed in (xbox_signed_out). 0x80131501 is the HRESULT of any PowerShell throw; the reason means an
account WAS signed in and the Xbox app signed the request, but Xbox Live answered the profile check with something other
than 200. Now: the broker asks again (new token after a 401/403, a pause after 429/5xx or a dropped send), writes the
status and x-err into its state, Save Garage starts a new broker once more for such a failure, the page says what to do
(xbox_profile_check_failed), and leftover session folders are cleared. Synthetic only: never starts PowerShell or
contacts Xbox."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'vendor'))
from xbox_cloud import errors, native_bridge

PS = (ROOT / 'engine/xbox_cloud/windows/native_storage_broker.ps1').read_text('utf-8')
JS = (ROOT / 'ui/xbox-download.js').read_text('utf-8')
REASON = 'Native server profile verification failed'
# what the broker wrote for #160, plus what 1.53.0's broker adds
REPORTED = {'errorType': 'System.Management.Automation.RuntimeException', 'hresult': '0x80131501', 'reason': REASON}


def failing_state(**more):
    return dict(REPORTED, complete=True, ready=False, languageMode='FullLanguage', stage='ProfileCheck',
                requestStage='HttpSend', errorLine=110, profileAttempts=3, **more)


class Codes(unittest.TestCase):
    def test_the_reported_failure_is_not_signed_out(self):
        self.assertEqual(errors.broker_init(REPORTED), 'xbox_profile_check_failed')
        self.assertEqual(errors.broker_init(failing_state(profileStatus=401)), 'xbox_profile_check_failed')
        self.assertEqual(errors.broker_init(failing_state(profileStatus=403)), 'xbox_profile_check_failed')
        self.assertEqual(errors.broker_init(failing_state(profileStatus=302)), 'xbox_profile_check_failed')
        # really no account: still signed out
        self.assertEqual(errors.broker_init(dict(REPORTED, reason='No Xbox app account is signed in')), 'xbox_signed_out')

    def test_a_busy_service_says_so(self):
        for status in (429, 500, 503, '503'):
            self.assertEqual(errors.broker_init(failing_state(profileStatus=status)), 'xbox_service_busy', status)
        self.assertEqual(errors.broker_init(failing_state(profileStatus='junk')), 'xbox_profile_check_failed')

    def test_the_profile_requests_own_failure(self):
        # the request never got an answer: the Xbox app wouldn't sign it, or the network dropped it
        base = {'errorType': 'System.Exception', 'hresult': '0x80004005', 'stage': 'ProfileCheck'}
        self.assertEqual(errors.broker_init(dict(base, requestStage='GetNativeCredentials')), 'xbox_signin_expired')
        self.assertEqual(errors.broker_init(dict(base, requestStage='HttpSend')), 'xbox_network')
        self.assertEqual(errors.broker_init(dict(base, stage='SignIn')), 'xbox_broker_failed')
        # a known signed-out HRESULT still wins
        self.assertEqual(errors.broker_init(dict(base, hresult='0x8015DC09', requestStage='GetNativeCredentials')), 'xbox_signed_out')

    def test_detail_says_how_far_it_got(self):
        d = errors.broker_detail(failing_state(profileStatus=401, profileXErr='2148916233', forceRefresh=True))
        self.assertTrue(d.startswith('Native broker initialization failed: 0x80131501 / System.Management.Automation.RuntimeException / ' + REASON))
        for part in ('HTTP 401', 'x-err 2148916233', 'tries 3 (new token)', 'ProfileCheck line 110'):
            self.assertIn(part, d)
        self.assertNotIn('HttpSend', d)              # the request was answered; the reason says the rest
        self.assertNotIn('FullLanguage', d)
        self.assertLess(len(d), 300)                 # the job keeps 300 characters
        clm = errors.broker_detail({'errorType': 'System.Management.Automation.PSNotSupportedException', 'hresult': '0x80131515',
                                    'stage': 'LoadXboxApp', 'errorLine': 120, 'languageMode': 'ConstrainedLanguage'})
        self.assertIn('LoadXboxApp line 120', clm)
        self.assertIn('PowerShell ConstrainedLanguage', clm)
        # the 1.52.0 broker's state (no new fields) still reads as before
        self.assertEqual(errors.broker_detail(REPORTED), 'Native broker initialization failed: 0x80131501 / '
                         'System.Management.Automation.RuntimeException / ' + REASON)

    def test_connect_reports_the_new_code(self):
        b = native_bridge.NativeBroker.__new__(native_bridge.NativeBroker)
        b.target, b.stream = {'xuid': ''}, None
        with tempfile.TemporaryDirectory() as d:
            ready = Path(d) / 'state.json'
            ready.write_text(json.dumps(failing_state(profileStatus=401)))
            with self.assertRaises(errors.CodedError) as e:
                b._connect(ready)
        self.assertEqual(e.exception.code, 'xbox_profile_check_failed')
        self.assertIn('HTTP 401', e.exception.detail)

    def test_waits_long_enough_for_the_brokers_retries(self):
        # the silent sign-in may take 30 s and the profile check's retries stop by ~25 s
        budget = [int(x) for x in re.findall(r'TotalSeconds[^0-9\n]*-gt (\d+)', PS)]
        self.assertTrue(budget and max(budget) <= 25, budget)
        self.assertGreaterEqual(native_bridge.STARTUP_SECONDS, 30 + max(budget) + 30)


class FakeBroker:
    """Stands in for NativeBroker: fails with the queued codes, then starts."""
    def __init__(self, *codes):
        self.codes, self.calls = list(codes), []

    def __call__(self, target=None, *, data_dir, scripts_dir):
        self.calls.append((target, data_dir, scripts_dir))
        if self.codes:
            raise errors.CodedError(self.codes.pop(0), 'detail %d' % len(self.calls))
        return 'broker'


class Retry(unittest.TestCase):
    def run_start(self, fake):
        logged = []
        with patch.object(native_bridge, 'NativeBroker', fake), patch.object(native_bridge.time, 'sleep') as sleep:
            try:
                return native_bridge.start({'t': 1}, data_dir='d', scripts_dir='s', log=logged.append), logged, sleep
            except errors.CodedError as e:
                return e, logged, sleep

    def test_one_more_go_after_a_refused_profile_check(self):
        fake = FakeBroker('xbox_profile_check_failed')
        got, logged, sleep = self.run_start(fake)
        self.assertEqual(got, 'broker')
        self.assertEqual(fake.calls, [({'t': 1}, 'd', 's')] * 2)
        sleep.assert_called_once_with(native_bridge.RETRY_PAUSE)
        self.assertEqual(len(logged), 1)
        self.assertIn('xbox_profile_check_failed: detail 1', logged[0])

    def test_only_once(self):
        fake = FakeBroker('xbox_broker_failed', 'xbox_profile_check_failed')
        got, logged, _ = self.run_start(fake)
        self.assertIsInstance(got, errors.CodedError)
        self.assertEqual((got.code, got.detail), ('xbox_profile_check_failed', 'detail 2'))   # the last try's reason
        self.assertEqual(len(fake.calls), 2)

    def test_no_retry_where_the_person_has_to_act_or_it_already_waited(self):
        for code in ('xbox_signed_out', 'xbox_account_changed', 'xbox_app_missing', 'xbox_helper_failed', 'xbox_gaming_services',
                     'xbox_broker_timeout', 'xbox_service_busy', 'xbox_windows_arm'):
            fake = FakeBroker(code)
            got, logged, sleep = self.run_start(fake)
            self.assertEqual(got.code, code)
            self.assertEqual(len(fake.calls), 1, code)
            self.assertEqual(logged, [])
            sleep.assert_not_called()

    def test_controller_starts_brokers_through_start(self):
        sys.path.insert(0, str(ROOT / 'engine'))
        import app
        from xbox_cloud.controller import Controller
        c = Controller(app)
        seen = {}
        def fake_start(target=None, **kw):
            seen.update(kw, target=target)
            return 'broker'
        with patch.object(native_bridge, 'start', fake_start):
            self.assertEqual(c.broker_for(), 'broker')
        self.assertIs(seen['log'], app.log)
        self.assertIsNone(seen['target'])
        self.assertEqual(Path(seen['scripts_dir']).name, 'windows')


class StaleSessions(unittest.TestCase):
    def test_only_old_session_folders_go(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / 'broker'
            old, new = root / ('a' * 32), root / ('b' * 32)
            for p in (old, new):
                p.mkdir(parents=True)
                (p / 'state.json').write_text('{"xuid": "1"}')
            other = root / 'keep-me'
            other.mkdir()
            (root / ('c' * 32)).write_text('a file')
            past = 1_000_000_000
            for p in (old, other, root / ('c' * 32)):
                os.utime(p, (past, past))
            os.utime(new, (past + 7200, past + 7200))
            self.assertEqual(native_bridge.clear_stale_sessions(root, now=past + 7200), 1)
            self.assertEqual(sorted(p.name for p in root.iterdir()), sorted(['b' * 32, 'c' * 32, 'keep-me']))
            self.assertEqual(native_bridge.clear_stale_sessions(Path(d) / 'missing'), 0)

    @unittest.skipIf(os.name == 'nt', 'symlinks need rights on Windows')
    def test_a_link_is_not_followed(self):
        with tempfile.TemporaryDirectory() as d:
            outside = Path(d) / 'outside'
            outside.mkdir()
            (outside / 'precious').write_text('x')
            root = Path(d) / 'broker'
            root.mkdir()
            link = root / ('d' * 32)
            link.symlink_to(outside, target_is_directory=True)
            os.utime(link, (0, 0), follow_symlinks=False)
            native_bridge.clear_stale_sessions(root, now=10 ** 10)
            self.assertTrue((outside / 'precious').is_file())

    def test_a_new_broker_clears_leftovers(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / 'data'
            left = data / 'broker' / ('e' * 32)
            left.mkdir(parents=True)
            os.utime(left, (0, 0))
            scripts = Path(d) / 'scripts'
            scripts.mkdir()
            (scripts / 'launch_xbox_app_broker.ps1').write_text('')
            with patch.object(native_bridge, 'os', SimpleNamespace(name='nt', environ={})), \
                 patch.object(native_bridge, 'native_machine', lambda: 'AMD64'), \
                 patch.object(native_bridge, 'broker_command', lambda *a: ['x']), \
                 patch.object(native_bridge.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=1)):
                with self.assertRaises(errors.CodedError):
                    native_bridge.NativeBroker(data_dir=data, scripts_dir=scripts)
            self.assertEqual(list((data / 'broker').iterdir()), [])


class BrokerScript(unittest.TestCase):
    """The PowerShell can't run here; these hold the parts Save Garage relies on."""
    def body(self, name):
        i = PS.index('function ' + name)
        return PS[i:PS.index('\n}\n', i)]

    def test_profile_check_asks_again(self):
        f = self.body('Confirm-ServerProfile')
        self.assertIn('$attempt -le 3', f)
        self.assertIn("-in @(401, 403)", f)                       # refused: again with a new token
        self.assertIn('$reply.status -eq 429 -or $reply.status -ge 500', f)
        self.assertIn("retry-after", f)
        self.assertIn("$script:requestStage -ne 'HttpSend'", f)   # a token the Xbox app wouldn't give is not retried
        self.assertIn('$script:state.profileStatus = [int]$reply.status', f)
        self.assertTrue(f.rstrip().endswith("throw '" + REASON + "'"))
        self.assertIn("Confirm-ServerProfile 'https://profile.xboxlive.com/users/me/profile/settings?settings=Gamertag'", PS)

    def test_force_refresh_only_where_the_library_has_it(self):
        f = self.body('Get-Credentials')
        self.assertIn("$requestType.GetProperty('ForceRefresh')", f)
        self.assertIn('$null -ne $refresh -and $refresh.CanWrite', f)

    def test_state_names_match_what_errors_reads(self):
        for stage in ('LoadXboxApp', 'SignIn', 'ProfileCheck', 'Pipe'):
            self.assertIn("$state.stage = '%s'" % stage, PS)
        self.assertIn("$script:requestStage = 'GetNativeCredentials'", PS)
        self.assertIn("$script:requestStage = 'HttpSend'", PS)
        self.assertIn('$state.languageMode = [string]$ExecutionContext.SessionState.LanguageMode', PS)
        self.assertIn('$state.requestStage = $script:requestStage', PS)

    def test_state_holds_no_token(self):
        written = set(re.findall(r'\$(?:script:)?state\.([A-Za-z_]+)\s*=', PS))
        self.assertLessEqual(written, {'languageMode', 'stage', 'forceRefresh', 'profileAttempts', 'profileStatus', 'profileXErr',
                                       'ready', 'xuid', 'gamertag', 'server_profile_verified', 'errorType', 'hresult',
                                       'errorLine', 'requestStage', 'reason', 'complete', 'arch',
                                       'pid', 'elevated'})      # 1.57.0 (#264): the process id, and whether it runs elevated
        self.assertIn("$xerr -match '^-?[0-9]{1,12}$|^0x[0-9A-Fa-f]{1,8}$'", PS)   # only a number gets through
        # 'arch' is the architecture report (1.55.0): processor names, PowerShell version, library file names; no credentials
        report = PS[PS.index('function Get-PeMachine'):PS.index('function Test-BrokerUrl')]
        for word in ('Token', 'Signature', 'Credentials', 'Xuid', 'Gamertag', '$user', '$manager'):
            self.assertNotIn(word, report)
        self.assertIn("throw '" + REASON + "'", PS)


class Page(unittest.TestCase):
    def text(self):
        i = JS.index("    xbox_profile_check_failed:'") + len("    xbox_profile_check_failed:'")
        return JS[i:JS.index("'", i)]

    def test_message_says_what_to_do(self):
        t = self.text()
        for words in ('The Xbox app is signed in', 'sign out, sign back in', 'sets the time automatically', 'restart the PC',
                      'wait an hour'):
            self.assertIn(words, t)
        self.assertNotIn('—', t)

    def test_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            raw = f.read_text('utf-8')
            value = json.loads(raw).get(self.text())
            self.assertTrue(value, f.name)
            self.assertNotIn('—', value)
            self.assertEqual(sum(1 for line in raw.splitlines() if line.startswith(json.dumps(self.text(), ensure_ascii=False))), 1)


if __name__ == '__main__':
    unittest.main()
