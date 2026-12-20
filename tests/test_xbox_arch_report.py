"""The broker's architecture report reaches the job log (1.55.0: 0x800700C1 on Windows on ARM64)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
from xbox_cloud import errors   # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), '..')

FAILED = {'errorType': 'System.BadImageFormatException', 'hresult': '0x800700C1', 'stage': 'LoadXboxApp', 'errorLine': 130}


class ArchReport(unittest.TestCase):
    def test_no_report_changes_nothing(self):
        self.assertEqual(errors.broker_detail(FAILED),
                         'Native broker initialization failed: 0x800700C1 / System.BadImageFormatException / LoadXboxApp line 130')

    def test_report_is_in_the_detail(self):
        arch = {'process': 'Arm64', 'os': 'Arm64', 'hostMachine': 'ARM64 0xAA64', 'powershell': '5.1.26100.1',
                'libraries': ['Microsoft.GamePlatform.Services.dll: x64 or ARM64EC 0x8664']}
        d = errors.broker_detail(dict(FAILED, arch=arch))
        self.assertIn('broker Arm64', d)
        self.assertIn('powershell.exe ARM64 0xAA64', d)
        self.assertIn('Microsoft.GamePlatform.Services.dll: x64 or ARM64EC 0x8664', d)

    def test_single_library_string_and_empty_list(self):
        self.assertIn('libraries a.dll: x86', errors.arch_summary({'process': 'X64', 'libraries': 'a.dll: x86 0x014C'.replace(' 0x014C', '')}))
        self.assertIn('no sign-in library found', errors.arch_summary({'process': 'Arm64', 'libraries': []}))

    def test_report_text_is_stripped(self):
        d = errors.arch_summary({'process': 'Arm64\r\n<script>', 'libraries': ['x' * 500]})
        self.assertNotIn('\n', d)
        self.assertNotIn('<', d)
        self.assertLess(len(d), 250)

    def test_junk_is_ignored(self):
        self.assertEqual(errors.arch_summary('nope'), '')
        self.assertEqual(errors.arch_summary({}), '')

    def test_classification_is_unchanged(self):
        self.assertEqual(errors.broker_init(dict(FAILED, arch={'process': 'Arm64'})), 'xbox_gaming_services')


class NativeMachineDetection(unittest.TestCase):
    """1.55.0: a Windows on ARM PC was reported as AMD64 (the error stayed xbox_gaming_services and never became
    xbox_windows_arm), because an emulated x64 Save Garage reads AMD64 from its environment when IsWow64Process2 fails."""
    def setUp(self):
        from unittest.mock import patch, MagicMock
        from types import SimpleNamespace
        from xbox_cloud import native_bridge
        self.nb, self.patch, self.mock, self.ns = native_bridge, patch, MagicMock, SimpleNamespace
        # no IsWow64Process2 unless a test gives one: on Windows the real call would answer first (GitHub #280)
        no_kernel32 = patch('ctypes.WinDLL', create=True, side_effect=OSError('no kernel32 in this test'))
        no_kernel32.start()
        self.addCleanup(no_kernel32.stop)

    def fake_winreg(self, value):
        def query(key, name):
            self.assertEqual(name, 'PROCESSOR_ARCHITECTURE')
            return (value, 1)
        return self.ns(HKEY_LOCAL_MACHINE=1, KEY_READ=1, KEY_WOW64_64KEY=0x100, OpenKey=lambda *a: object(),
                       QueryValueEx=query, CloseKey=lambda k: None)

    def test_registry_beats_an_emulated_environment(self):
        env = self.ns(environ={'PROCESSOR_ARCHITECTURE': 'AMD64'})
        with self.patch.object(self.nb, 'os', env), self.patch.dict(sys.modules, {'winreg': self.fake_winreg('ARM64')}):
            self.assertEqual(self.nb.native_machine_info(), ('ARM64', 'registry'))
        with self.patch.object(self.nb, 'os', env), self.patch.dict(sys.modules, {'winreg': self.fake_winreg('AMD64')}):
            self.assertEqual(self.nb.native_machine_info(), ('AMD64', 'registry'))

    def test_is_wow64_process2_comes_first(self):
        k = self.mock()
        def call(handle, proc, machine):
            machine._obj.value = 0xAA64
            return 1
        k.IsWow64Process2.side_effect = call
        with self.patch('ctypes.WinDLL', return_value=k, create=True), \
                self.patch.dict(sys.modules, {'winreg': self.fake_winreg('AMD64')}):
            self.assertEqual(self.nb.native_machine_info(), ('ARM64', 'IsWow64Process2'))

    def test_a_failed_call_falls_through(self):
        k = self.mock()
        k.IsWow64Process2.return_value = 0
        with self.patch('ctypes.WinDLL', return_value=k, create=True), \
                self.patch.dict(sys.modules, {'winreg': self.fake_winreg('ARM64')}):
            self.assertEqual(self.nb.native_machine_info(), ('ARM64', 'registry'))

    def test_environment_is_the_last_resort(self):
        env = self.ns(environ={'PROCESSOR_ARCHITEW6432': 'ARM64', 'PROCESSOR_ARCHITECTURE': 'x86'})
        with self.patch.object(self.nb, 'os', env), self.patch.dict(sys.modules, {'winreg': None}):
            self.assertEqual(self.nb.native_machine_info(), ('ARM64', 'environment'))
        env = self.ns(environ={})
        with self.patch.object(self.nb, 'os', env), self.patch.dict(sys.modules, {'winreg': None}):
            self.assertEqual(self.nb.native_machine_info()[0], '')

    def test_native_machine_is_the_first_part(self):
        with self.patch.object(self.nb, 'native_machine_info', lambda: ('ARM64', 'registry')):
            self.assertEqual(self.nb.native_machine(), 'ARM64')


class LauncherStartsAsArm64(unittest.TestCase):
    """1.55.0: on a Windows on ARM PC the launcher is started as an ARM64 process (the broker had run as x64 with an ARM64
    powershell.exe, so the Xbox app's ARM64 sign-in library failed with 0x800700C1), and anything else is as before."""
    def setUp(self):
        from unittest.mock import patch
        from xbox_cloud import native_bridge
        self.nb, self.patch = native_bridge, patch

    def pc(self, machine, how='registry'):
        return self.patch.object(self.nb, 'native_machine_info', lambda: (machine, how))

    def test_constants(self):
        self.assertEqual(self.nb.IMAGE_FILE_MACHINE_ARM64, 0xAA64)
        number, input_flag = 25, 0x00020000          # ProcThreadAttributeMachineType, PROC_THREAD_ATTRIBUTE_INPUT
        self.assertEqual(self.nb.PROC_THREAD_ATTRIBUTE_MACHINE_TYPE, number | input_flag)

    def test_arm64_pc_starts_it_as_arm64(self):
        notes = []
        with self.pc('ARM64'), self.patch.object(self.nb, 'run_as_arm64', return_value='started') as arm, \
                self.patch.object(self.nb.subprocess, 'run') as plain:
            self.assertEqual(self.nb.run_launcher(['powershell.exe', '-File', 'x.ps1'], 30, notes), 'started')
        arm.assert_called_once_with(['powershell.exe', '-File', 'x.ps1'], 30)
        plain.assert_not_called()
        self.assertEqual(notes, ['PC ARM64 via registry', 'launcher started as ARM64'])

    def test_falls_back_to_the_plain_start_when_windows_refuses(self):
        for refusal in (OSError(87, 'invalid parameter'), AttributeError('no windll'), ValueError('x')):
            notes = []
            with self.pc('ARM64'), self.patch.object(self.nb, 'run_as_arm64', side_effect=refusal), \
                    self.patch.object(self.nb.subprocess, 'run', return_value='plain') as plain:
                self.assertEqual(self.nb.run_launcher(['p'], 30, notes), 'plain')
            plain.assert_called_once_with(['p'], capture_output=True, timeout=30, creationflags=self.nb.CREATE_NO_WINDOW)
            self.assertIn('ARM64 start refused', notes[-1])
            self.assertIn('plain start', notes[-1])

    def test_a_timeout_is_reported_not_retried(self):
        import subprocess
        notes = []
        with self.pc('ARM64'), self.patch.object(self.nb, 'run_as_arm64', side_effect=subprocess.TimeoutExpired(['p'], 30)), \
                self.patch.object(self.nb.subprocess, 'run') as plain:
            with self.assertRaises(subprocess.TimeoutExpired):
                self.nb.run_launcher(['p'], 30, notes)
        plain.assert_not_called()
        self.assertEqual(notes[-1], 'ARM64 launcher timed out')

    def test_other_pcs_are_untouched(self):
        for machine in ('AMD64', 'x86', ''):
            notes = []
            with self.pc(machine, 'environment'), self.patch.object(self.nb, 'run_as_arm64') as arm, \
                    self.patch.object(self.nb.subprocess, 'run', return_value='plain') as plain:
                self.assertEqual(self.nb.run_launcher(['p'], 30, notes), 'plain')
            arm.assert_not_called()
            plain.assert_called_once_with(['p'], capture_output=True, timeout=30, creationflags=self.nb.CREATE_NO_WINDOW)
            self.assertEqual(notes[-1], 'plain start')

    def test_broker_start_goes_through_run_launcher_and_reports_it(self):
        with open(self.nb.__file__, encoding='utf-8') as f:
            text = f.read()
        self.assertIn('launched = run_launcher(command, 30, self.launch_notes)', text)
        self.assertNotIn('launched = subprocess.run', text)
        self.assertIn("e.detail = (e.detail + ' / ' + '; '.join(self.launch_notes))[:1500]", text)


if __name__ == '__main__':
    unittest.main()
