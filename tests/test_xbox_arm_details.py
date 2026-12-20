"""1.51.0, Discord: "Xbox cloud operation failed" on an ARM laptop ("Powershell pops up for a second"), and "Where is the
error 'show details' here?". The broker runs the machine's own Windows PowerShell (Sysnative from a 32-bit process), a
broker that doesn't start on Windows on ARM gets its own message (xbox_windows_arm), the generic failure says to reopen
Save Garage and restart the PC, the Xbox page shows the failed job's detail and log behind Show details, and Show
details is drawn as a button everywhere. Synthetic only: never starts PowerShell or contacts Xbox."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'vendor'))
from xbox_cloud import errors, native_bridge


def launch_fails(machine, returncode=1):
    with tempfile.TemporaryDirectory() as d:
        scripts = Path(d) / 'scripts'
        scripts.mkdir()
        (scripts / 'launch_xbox_app_broker.ps1').write_text('')
        with patch.object(native_bridge, 'os', SimpleNamespace(name='nt', environ={})), \
             patch.object(native_bridge, 'native_machine', lambda: machine), \
             patch.object(native_bridge, 'xbox_app_installed', lambda: False), \
             patch.object(native_bridge, 'broker_command', lambda *a: ['x']), \
             patch.object(native_bridge.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=returncode)):
            try:
                native_bridge.NativeBroker(data_dir=Path(d) / 'data', scripts_dir=scripts)
            except errors.CodedError as e:
                return e, list((Path(d) / 'data' / 'broker').iterdir())


class Arm(unittest.TestCase):
    def test_arm_gets_its_own_message(self):
        e, left = launch_fails('ARM64')
        self.assertEqual(e.code, 'xbox_windows_arm')
        self.assertIn('xbox_app_missing', e.detail)
        self.assertIn('Windows on ARM', e.detail)
        self.assertEqual(left, [])                                  # the session folder still goes

    def test_intel_and_amd_keep_the_specific_code(self):
        for machine in ('AMD64', 'x86', ''):
            self.assertEqual(launch_fails(machine)[0].code, 'xbox_app_missing')

    def test_account_problems_are_not_blamed_on_arm(self):
        self.assertNotIn('xbox_signed_out', native_bridge.ARM_SUSPECT)
        self.assertNotIn('xbox_account_changed', native_bridge.ARM_SUSPECT)

    def test_machine_from_the_environment(self):
        # off Windows (no IsWow64Process2) it falls back to the environment; the real processor comes first. Windows'
        # own IsWow64Process2 and registry are taken away, so this runs the same there (GitHub #280)
        with patch('ctypes.WinDLL', create=True, side_effect=OSError('no kernel32 in this test')), \
                patch.dict(sys.modules, {'winreg': None}):
            with patch.object(native_bridge, 'os', SimpleNamespace(environ={'PROCESSOR_ARCHITECTURE': 'x86', 'PROCESSOR_ARCHITEW6432': 'ARM64'})):
                self.assertEqual(native_bridge.native_machine(), 'ARM64')
            with patch.object(native_bridge, 'os', SimpleNamespace(environ={'PROCESSOR_ARCHITECTURE': 'amd64'})):
                self.assertEqual(native_bridge.native_machine(), 'AMD64')

    def test_powershell_is_the_machines_own(self):
        with tempfile.TemporaryDirectory() as root:
            for folder in ('System32', 'Sysnative'):
                exe = Path(root) / folder / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
                exe.parent.mkdir(parents=True)
                exe.write_bytes(b'')
            with patch.dict('os.environ', {'SystemRoot': root}):
                with patch.object(native_bridge.sys, 'maxsize', 2 ** 63 - 1):
                    self.assertIn('System32', native_bridge.powershell())
                with patch.object(native_bridge.sys, 'maxsize', 2 ** 31 - 1):        # a 32-bit Save Garage
                    self.assertIn('Sysnative', native_bridge.powershell())


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')

    def test_messages(self):
        langs = [json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))]
        self.assertEqual(len(langs), 15)
        for code in ('xbox_windows_arm', 'xbox_cloud_failed'):
            i = self.JS.index('    %s:\'' % code) + len(code) + 6
            text = self.JS[i:self.JS.index("'", i)]
            self.assertNotIn('—', text)
            for d in langs:
                self.assertTrue(d.get(text), code)
                self.assertNotIn('—', d[text])
        failed = self.JS[self.JS.index("xbox_cloud_failed:'"):]
        failed = failed[:failed.index("',")]
        for words in ('close and reopen Save Garage', 'restart the PC', 'Show details'):
            self.assertIn(words, failed)

    def test_xbox_errors_have_show_details(self):
        body = self.JS[self.JS.index('function errorDetails()'):self.JS.index('function errorText()')]
        self.assertIn('j.error?.detail', body)
        self.assertIn('j.log', body)
        self.assertIn('<summary>Show details</summary>', body)
        # 1.53.0: the errors are the page's problem cards (their own Show details, with the job's detail and log);
        # errorDetails stays for a page without window.SGProblem
        self.assertIn("{code:j.error?.code||'xbox_cloud_failed',detail:j.error?.detail,log:j.log||[]}", self.JS)
        self.assertEqual(self.JS.count('${errorDetails()}'), 1)
        self.assertIn('${problemHtml()||problemHtml(', self.JS)          # under the send step's error
        self.assertIn('problem || `<p class="sgxb-message"', self.JS)    # and the other steps'

    def test_show_details_is_a_button(self):
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        rule = css[css.index('details.log > summary {'):]
        rule = rule[:rule.index('}')]
        for prop in ('border:', 'padding:', 'display: inline-flex'):
            self.assertIn(prop, rule)
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('<summary>${ic(\'chevron-down\')}<span>Show details</span></summary>', app)


if __name__ == '__main__':
    unittest.main()
