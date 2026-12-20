"""1.51.0: the Xbox cloud branch's common failures get their own codes and messages, not xbox_cloud_failed.

Synthetic only: never contacts Xbox, starts PowerShell or uses player data."""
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
import app
from xbox_cloud import errors, native_bridge
from xbox_cloud.common import ToolError
from xbox_cloud.controller import Controller
from xbox_cloud.transport import ServiceError

CODES = ['xbox_app_missing', 'xbox_gaming_services', 'xbox_signed_out', 'xbox_account_changed', 'xbox_broker_timeout',
         'xbox_broker_failed', 'xbox_broker_closed', 'xbox_signin_expired', 'xbox_cloud_denied', 'xbox_cloud_not_found',
         'xbox_cloud_changed', 'xbox_service_busy', 'xbox_network', 'xbox_windows_arm', 'xbox_profile_check_failed',
         'xbox_cloud_locked', 'xbox_cloud_timeout', 'xbox_connection_dropped', 'xbox_helper_failed']
# the controller's own (1.57.0, xboxmeta-157): an account with no GTA VI, a confirm with no account checked
CONTROLLER_CODES = ['xbox_game_not_played', 'xbox_game_missing']


def ui_errors():
    js = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
    table = js[js.index('const errors={'):]
    table = table[:table.index('};')]
    return dict(re.findall(r"\n\s*(xbox_[a-z_]+):'([^']*)'", table))


class Classify(unittest.TestCase):
    def test_service_status(self):
        for status, code in ((401, 'xbox_cloud_denied'), (403, 'xbox_cloud_denied'), (404, 'xbox_cloud_not_found'),
                             (409, 'xbox_cloud_changed'), (412, 'xbox_cloud_changed'), (429, 'xbox_service_busy'),
                             (500, 'xbox_service_busy'), (503, 'xbox_service_busy')):
            e = ServiceError('List containers', status, 'SomeCode')
            got, detail = errors.classify(e)
            self.assertEqual(got, code, status)
            self.assertIn(str(status), detail)                 # the job log keeps the real reason
        self.assertEqual(errors.classify(ServiceError('x', 400))[0], 'xbox_cloud_failed')
        # discovery says "returned HTTP <n>" in a plain ToolError
        self.assertEqual(errors.classify(ToolError('Game discovery returned HTTP 401'))[0], 'xbox_cloud_denied')

    def test_messages(self):
        for text, code in (('List containers: network failure (ConnectionResetError)', 'xbox_network'),
                           ('Cloud save changed since download; download a fresh copy before editing', 'xbox_cloud_changed'),
                           ('Concurrent cloud modification; no further save will be written', 'xbox_cloud_changed'),
                           ('Native request failed: 0x8015DC0B / GetNativeCredentials / System.Exception / x', 'xbox_signin_expired'),
                           ('Native request failed: 0x80072EE7 / HttpSend / HttpRequestException / x', 'xbox_network'),
                           ('Native broker disconnected; inspect the upload journal before retrying', 'xbox_broker_closed'),
                           ('Native broker session is not authenticated', 'xbox_broker_closed'),
                           ('Backup integrity mismatch: a/b', 'xbox_cloud_failed')):
            self.assertEqual(errors.classify(ToolError(text)), (code, text))

    def test_existing_codes_and_coded_errors_pass_through(self):
        self.assertEqual(errors.classify(ToolError('xbox_game_missing')), ('xbox_game_missing', ''))
        self.assertEqual(errors.classify(ToolError('busy')), ('busy', ''))
        self.assertEqual(errors.classify(errors.CodedError('xbox_app_missing', 'exit 1')), ('xbox_app_missing', 'exit 1'))

    def test_broker_init(self):
        for state, code in (({'errorType': 'System.Management.Automation.RuntimeException', 'reason': 'No Xbox app account is signed in'}, 'xbox_signed_out'),
                            ({'reason': 'Native server profile verification failed'}, 'xbox_profile_check_failed'),   # #160
                            ({'reason': 'Selected Xbox app account mismatch'}, 'xbox_account_changed'),
                            ({'reason': 'Native authentication timed out'}, 'xbox_broker_timeout'),
                            ({'errorType': 'System.TypeLoadException', 'hresult': '0x80131522'}, 'xbox_gaming_services'),
                            ({'errorType': 'System.Runtime.InteropServices.COMException', 'hresult': '0x80040154'}, 'xbox_gaming_services'),
                            ({'errorType': 'System.Exception', 'hresult': '0x8015dc09'}, 'xbox_signed_out'),
                            ({'errorType': 'System.Exception', 'hresult': '0x80004005'}, 'xbox_broker_failed'),
                            ({'errorType': 'System.Exception', 'reason': 'something we did not write'}, 'xbox_broker_failed')):
            self.assertEqual(errors.broker_init(state), code, state)

    def test_broker_reports_its_state(self):
        b = native_bridge.NativeBroker.__new__(native_bridge.NativeBroker)
        b.target, b.stream = {'xuid': ''}, None
        with tempfile.TemporaryDirectory() as d:
            ready = Path(d) / 'state.json'
            ready.write_text(json.dumps({'errorType': 'System.Management.Automation.RuntimeException', 'hresult': '0x80131501',
                                         'reason': 'No Xbox app account is signed in'}))
            with self.assertRaises(errors.CodedError) as e:
                b._connect(ready)
            self.assertEqual(e.exception.code, 'xbox_signed_out')
            self.assertIn('0x80131501', e.exception.detail)
            with patch.object(native_bridge.time, 'monotonic', side_effect=[0, native_bridge.STARTUP_SECONDS + 1]):
                ready.unlink()
                with self.assertRaises(errors.CodedError) as e:
                    b._connect(ready)
                self.assertEqual(e.exception.code, 'xbox_broker_timeout')

    def test_launcher_failure_means_the_xbox_app(self):
        with tempfile.TemporaryDirectory() as d:
            scripts = Path(d) / 'scripts'
            scripts.mkdir()
            (scripts / 'launch_xbox_app_broker.ps1').write_text('')
            with patch.object(native_bridge, 'os', SimpleNamespace(name='nt', environ={})), \
                 patch.object(native_bridge, 'broker_command', lambda *a: ['x']), \
                 patch.object(native_bridge, 'xbox_app_installed', lambda: False), \
                 patch.object(native_bridge.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=1)):
                with self.assertRaises(errors.CodedError) as e:
                    native_bridge.NativeBroker(data_dir=Path(d) / 'data', scripts_dir=scripts)
            self.assertEqual(e.exception.code, 'xbox_app_missing')     # only when Windows says it isn't installed (#376)
            self.assertEqual(list((Path(d) / 'data' / 'broker').iterdir()), [])    # session folder still removed

    def test_controller_fails_with_the_specific_code(self):
        c = Controller(app)
        fake_os = SimpleNamespace(name='nt', startfile=lambda p: None)
        def denied():
            raise ServiceError('List containers', 403, 'Forbidden')
        with patch('xbox_cloud.controller.os', fake_os), patch.object(app, 'start_job', lambda kind, fn: fn()), \
             patch.object(c, 'sign_in', denied):
            with self.assertRaises(app.Fail) as e:
                c.dispatch('signin', {})
        self.assertEqual(e.exception.code, 'xbox_cloud_denied')
        self.assertIn('HTTP 403', e.exception.detail)
        with patch('xbox_cloud.controller.os', fake_os), patch.object(app, 'start_job', lambda kind, fn: fn()), \
             patch.object(c, 'sign_in', lambda: (_ for _ in ()).throw(ToolError('Backup integrity mismatch: x'))):
            with self.assertRaises(app.Fail) as e:
                c.dispatch('signin', {})
        self.assertEqual((e.exception.code, e.exception.detail), ('xbox_cloud_failed', 'Backup integrity mismatch: x'))


class Messages(unittest.TestCase):
    def test_every_code_has_a_message_in_every_language(self):
        table = ui_errors()
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        langs = [json.loads(f.read_text('utf-8')) for f in files]
        for code in CODES + CONTROLLER_CODES:
            self.assertIn(code, table)
            text = table[code]
            self.assertNotIn('—', text)
            self.assertNotIn('Check the Xbox app account', text)
            for f, d in zip(files, langs):
                self.assertTrue(d.get(text), (f.name, code))
                self.assertNotIn('—', d[text])

    def test_classify_only_returns_known_codes(self):
        src = ''.join((ROOT / 'engine' / 'xbox_cloud' / f).read_text('utf-8') for f in ('errors.py', 'native_bridge.py'))
        returned = set(re.findall(r"'(xbox_[a-z_]+)'", src))
        self.assertEqual(returned - {'xbox_cloud_failed', 'xbox_windows_required'}, set(CODES))

    def test_broker_script_names_its_reasons(self):
        ps = (ROOT / 'engine/xbox_cloud/windows/native_storage_broker.ps1').read_text('utf-8')
        self.assertIn("throw 'No Xbox app account is signed in'", ps)
        block = ps[ps.index('$knownReasons'):]
        block = block[:block.index('if ($knownReasons')]
        self.assertEqual(set(re.findall(r"'([^']+)'", block)), set(errors.BROKER_REASONS))
        for reason in errors.BROKER_REASONS:
            self.assertIn("throw '" + reason + "'", ps)


if __name__ == '__main__':
    unittest.main()
