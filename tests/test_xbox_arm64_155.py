"""1.55.0, GitHub #187: Xbox cloud sign-in on Windows 11 ARM64 (0x800700C1). The broker launcher is started as a native
ARM64 process through CreateProcessW with PROC_THREAD_ATTRIBUTE_MACHINE_TYPE; an Intel or AMD PC starts it exactly as
before, and any refusal falls back to that plain start. Every Windows call is a fake kernel32 that checks each argument
against the argtypes Save Garage declared: never starts a process or contacts Xbox."""
import ctypes
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'vendor'))
from xbox_cloud import errors, native_bridge as nb   # noqa: E402

COMMAND = [r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe', '-NoProfile', '-File', r'C:\Save Garage\launch.ps1']


class FakeKernel32:
    """kernel32 for run_as_arm64 and native_machine_info. Each function is a plain function (so .argtypes can be set on
    it) that converts every argument with the declared argtypes first, as ctypes would on Windows."""
    def __init__(self, *, update_ok=True, create_ok=True, wait=0, exit_code=0, exit_ok=True, native=0xAA64, wow_ok=True):
        self.calls = []
        self.attribute = None
        live = {'lists': 0, 'handles': set()}
        self.live = live

        def fn(name, body):
            def call(*args):
                types = getattr(call, 'argtypes', None)
                assert types is not None, name + ' has no argtypes'
                assert len(types) == len(args), name
                for t, a in zip(types, args):
                    t.from_param(a)
                self.calls.append(name)
                return body(*args)
            return call

        def init_list(lst, count, flags, size):
            assert (count, flags) == (1, 0)
            if lst is None:
                size._obj.value = 48
                return 0
            assert size._obj.value == 48
            live['lists'] += 1
            return 1

        def update(lst, flags, attribute, value, size, prev, ret):
            self.attribute = (attribute, value._obj.value, size, type(value._obj))
            return 1 if update_ok else 0

        def delete(lst):
            live['lists'] -= 1

        def create(app, line, pa, ta, inherit, flags, env, cwd, startup, info):
            self.create = SimpleNamespace(app=app, line=line.value, inherit=inherit, flags=flags,
                                          attributes=startup._obj.lpAttributeList, cb=startup._obj.StartupInfo.cb,
                                          size=ctypes.sizeof(startup._obj))
            if not create_ok:
                return 0
            info._obj.hProcess, info._obj.hThread = 0x111, 0x222
            live['handles'].update({0x111, 0x222})
            return 1

        def get_exit(h, code):
            assert h == 0x111
            code._obj.value = exit_code
            return 1 if exit_ok else 0

        def close(h):
            live['handles'].discard(h)
            return 1

        def wow(h, proc, machine):
            proc._obj.value, machine._obj.value = 0, native
            return 1 if wow_ok else 0

        self.InitializeProcThreadAttributeList = fn('InitializeProcThreadAttributeList', init_list)
        self.UpdateProcThreadAttribute = fn('UpdateProcThreadAttribute', update)
        self.DeleteProcThreadAttributeList = fn('DeleteProcThreadAttributeList', delete)
        self.CreateProcessW = fn('CreateProcessW', create)
        self.WaitForSingleObject = fn('WaitForSingleObject', lambda h, ms: wait)
        self.GetExitCodeProcess = fn('GetExitCodeProcess', get_exit)
        self.TerminateProcess = fn('TerminateProcess', lambda h, c: 1)
        self.CloseHandle = fn('CloseHandle', close)
        self.GetCurrentProcess = fn('GetCurrentProcess', lambda: -1)
        self.IsWow64Process2 = fn('IsWow64Process2', wow)


def windows(k):
    """ctypes as on Windows: WinDLL('kernel32') is k, and WinError / get_last_error exist."""
    def windll(name, use_last_error=False):
        assert name == 'kernel32' and use_last_error
        return k
    return [patch('ctypes.WinDLL', windll, create=True), patch('ctypes.get_last_error', lambda: 87, create=True),
            patch('ctypes.WinError', lambda code: OSError(22, 'The parameter is incorrect', None, code), create=True)]


def run(k, *args):
    ps = windows(k)
    for p in ps:
        p.start()
    try:
        return nb.run_as_arm64(*args)
    finally:
        for p in ps:
            p.stop()


class RunAsArm64(unittest.TestCase):
    def test_starts_it_as_arm64_and_cleans_up(self):
        k = FakeKernel32(exit_code=0)
        result = run(k, COMMAND, 30)
        self.assertEqual(result.returncode, 0)
        attribute, machine, size, kind = k.attribute
        self.assertEqual(attribute, 0x00020019)                     # PROC_THREAD_ATTRIBUTE_MACHINE_TYPE
        self.assertEqual(machine, 0xAA64)                           # IMAGE_FILE_MACHINE_ARM64
        self.assertEqual(size, 2)                                   # a USHORT, as the attribute wants
        self.assertEqual(ctypes.sizeof(kind), 2)
        c = k.create
        self.assertEqual(c.app, COMMAND[0])                         # the full path: CreateProcess never searches
        self.assertEqual(c.line, subprocess.list2cmdline(COMMAND))  # quoted as subprocess.run quotes it
        self.assertIn('"C:\\Save Garage\\launch.ps1"', c.line)
        self.assertFalse(c.inherit)
        self.assertEqual(c.flags, nb.CREATE_NO_WINDOW | nb.EXTENDED_STARTUPINFO_PRESENT)
        self.assertTrue(c.attributes)
        self.assertEqual(c.cb, c.size)                              # cb is STARTUPINFOEXW's size, not STARTUPINFOW's
        self.assertEqual(k.live, {'lists': 0, 'handles': set()})    # list deleted, both handles closed

    def test_exit_code_passes_through(self):
        self.assertEqual(run(FakeKernel32(exit_code=3), COMMAND, 30).returncode, 3)
        self.assertEqual(run(FakeKernel32(exit_code=0, exit_ok=False), COMMAND, 30).returncode, 1)

    def test_refused_attribute_starts_nothing(self):
        k = FakeKernel32(update_ok=False)                           # Windows too old for the machine type
        with self.assertRaises(OSError):
            run(k, COMMAND, 30)
        self.assertNotIn('CreateProcessW', k.calls)
        self.assertEqual(k.live['lists'], 0)

    def test_refused_start_leaks_nothing(self):
        k = FakeKernel32(create_ok=False)
        with self.assertRaises(OSError):
            run(k, COMMAND, 30)
        self.assertNotIn('CloseHandle', k.calls)                    # there were no handles
        self.assertEqual(k.live['lists'], 0)

    def test_timeout_stops_the_launcher(self):
        k = FakeKernel32(wait=nb.WAIT_TIMEOUT)
        with self.assertRaises(subprocess.TimeoutExpired):
            run(k, COMMAND, 30)
        self.assertIn('TerminateProcess', k.calls)
        self.assertEqual(k.live, {'lists': 0, 'handles': set()})

    def test_a_failed_wait_is_not_a_refusal(self):
        # the launcher is running: a plain start now would start a second broker for the same session
        k = FakeKernel32(wait=0xFFFFFFFF)
        with self.assertRaises(nb.LauncherStarted):
            run(k, COMMAND, 30)
        self.assertIn('TerminateProcess', k.calls)
        self.assertEqual(k.live, {'lists': 0, 'handles': set()})

    @unittest.skipIf(sys.platform == 'win32', 'checks what happens off Windows (no ctypes.WinDLL)')
    def test_not_windows_is_a_refusal(self):
        with self.assertRaises(AttributeError):                     # no ctypes.WinDLL here
            nb.run_as_arm64(COMMAND, 30)


class Detection(unittest.TestCase):
    def info(self, k, registry=None, environ=None):
        reg = None
        if registry:
            reg = SimpleNamespace(HKEY_LOCAL_MACHINE=1, KEY_READ=1, KEY_WOW64_64KEY=0x100, OpenKey=lambda *a: object(),
                                  QueryValueEx=lambda key, name: (registry, 1), CloseKey=lambda key: None)
        ps = windows(k) + [patch.dict(sys.modules, {'winreg': reg}),
                           patch.object(nb, 'os', SimpleNamespace(environ=environ or {'PROCESSOR_ARCHITECTURE': 'AMD64'}))]
        for p in ps:
            p.start()
        try:
            return nb.native_machine_info()
        finally:
            for p in ps:
                p.stop()

    def test_arm64_pc_seen_from_emulated_x64(self):
        k = FakeKernel32(native=0xAA64)
        self.assertEqual(self.info(k, 'AMD64'), ('ARM64', 'IsWow64Process2'))
        self.assertEqual(k.calls, ['GetCurrentProcess', 'IsWow64Process2'])   # both with declared argtypes
        self.assertIs(k.GetCurrentProcess.restype, ctypes.c_void_p)            # the pseudo-handle stays pointer-sized

    def test_intel_and_amd_pcs(self):
        self.assertEqual(self.info(FakeKernel32(native=0x8664)), ('AMD64', 'IsWow64Process2'))
        self.assertEqual(self.info(FakeKernel32(native=0x014C)), ('x86', 'IsWow64Process2'))

    def test_refused_call_then_registry_then_environment(self):
        self.assertEqual(self.info(FakeKernel32(wow_ok=False), 'ARM64'), ('ARM64', 'registry'))
        self.assertEqual(self.info(FakeKernel32(native=0x1234), 'AMD64'), ('AMD64', 'registry'))
        self.assertEqual(self.info(FakeKernel32(wow_ok=False)), ('AMD64', 'environment'))


def broker(machine, *, arm=None, plain_code=1, connect=None):
    """NativeBroker on a PC whose processor is `machine`; arm is run_as_arm64's result or exception. Returns (broker or
    CodedError, plain subprocess.run calls, run_as_arm64 calls, leftover session folders)."""
    plain, arm_calls = [], []

    def fake_plain(*a, **kw):
        plain.append((a, kw))
        return SimpleNamespace(returncode=plain_code)

    def fake_arm(*a):
        arm_calls.append(a)
        if isinstance(arm, BaseException):
            raise arm
        return arm

    with tempfile.TemporaryDirectory() as d:
        scripts = Path(d) / 'scripts'
        scripts.mkdir()
        (scripts / 'launch_xbox_app_broker.ps1').write_text('')
        with patch.object(nb, 'os', SimpleNamespace(name='nt', environ={})), \
             patch.object(nb, 'native_machine_info', lambda: (machine, 'registry')), \
             patch.object(nb, 'native_machine', lambda: machine), \
             patch.object(nb, 'xbox_app_installed', lambda: False), \
             patch.object(nb, 'broker_command', lambda *a: COMMAND), \
             patch.object(nb, 'run_as_arm64', fake_arm), \
             patch.object(nb.subprocess, 'run', fake_plain), \
             patch.object(nb.NativeBroker, '_connect', connect or (lambda self, ready: None)):
            try:
                got = nb.NativeBroker(data_dir=Path(d) / 'data', scripts_dir=scripts)
            except errors.CodedError as e:
                got = e
            return got, plain, arm_calls, list((Path(d) / 'data' / 'broker').iterdir())


class Broker(unittest.TestCase):
    def test_intel_and_amd_pcs_start_it_exactly_as_before(self):
        for machine in ('AMD64', 'x86', ''):
            got, plain, arm, _ = broker(machine, plain_code=0)
            self.assertIsInstance(got, nb.NativeBroker)
            self.assertEqual(arm, [])
            self.assertEqual(plain, [((COMMAND,), {'capture_output': True, 'timeout': 30, 'creationflags': nb.CREATE_NO_WINDOW})])

    def test_intel_failure_keeps_its_code(self):
        got, plain, arm, left = broker('AMD64', plain_code=1)
        self.assertEqual(got.code, 'xbox_app_missing')
        self.assertIn('PC AMD64 via registry; plain start', got.detail)
        self.assertEqual((len(plain), arm, left), (1, [], []))

    def test_arm64_pc_starts_it_as_arm64(self):
        got, plain, arm, _ = broker('ARM64', arm=SimpleNamespace(returncode=0))
        self.assertIsInstance(got, nb.NativeBroker)
        self.assertEqual(arm, [(COMMAND, 30)])
        self.assertEqual(plain, [])

    def test_arm64_refusal_falls_back_once(self):
        got, plain, arm, left = broker('ARM64', arm=OSError(22, 'The parameter is incorrect'), plain_code=0)
        self.assertIsInstance(got, nb.NativeBroker)
        self.assertEqual((len(arm), len(plain)), (1, 1))
        self.assertEqual(plain[0][1]['creationflags'], nb.CREATE_NO_WINDOW)

    def test_arm64_failure_reports_the_launch(self):
        def connect(self, ready):
            raise errors.CodedError('xbox_gaming_services', 'Native broker initialization failed: 0x800700C1')
        got, plain, arm, left = broker('ARM64', arm=OSError(22, 'The parameter is incorrect'), plain_code=0, connect=connect)
        self.assertEqual(got.code, 'xbox_windows_arm')
        self.assertIn('ARM64 start refused', got.detail)
        self.assertIn('plain start', got.detail)
        self.assertIn('xbox_gaming_services, Windows on ARM', got.detail)
        self.assertEqual(left, [])

    def test_arm64_timeout_is_not_retried_plainly(self):
        got, plain, arm, _ = broker('ARM64', arm=subprocess.TimeoutExpired(COMMAND, 30))
        self.assertEqual(got.code, 'xbox_windows_arm')
        self.assertIn('xbox_broker_timeout', got.detail)
        self.assertIn('ARM64 launcher timed out', got.detail)
        self.assertEqual(plain, [])

    def test_started_launcher_is_never_started_twice(self):
        got, plain, arm, _ = broker('ARM64', arm=nb.LauncherStarted('wait failed (6)'))
        self.assertEqual(got.code, 'xbox_windows_arm')
        self.assertIn('xbox_broker_failed', got.detail)
        self.assertEqual(plain, [])


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    """ui/app.js: xbox_windows_arm has its own card, and the launch note in the details picks the Windows update one."""
    def test_cards(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from test_problem_cards import node
        # the job log's detail for each case, as NativeBroker writes it
        refused = ('Native broker initialization failed: 0x800700C1 / System.BadImageFormatException / LoadXboxApp line 130 / '
                   'arch: broker X64; OS X64; powershell.exe ARM64 0xAA64 / PC ARM64 via registry; ARM64 start refused '
                   '(WinError 87 The parameter is incorrect.), plain start (xbox_gaming_services, Windows on ARM)')
        started = refused.replace('ARM64 start refused (WinError 87 The parameter is incorrect.), plain start', 'launcher started as ARM64')
        out = node('console.log(JSON.stringify([%s]));' % ', '.join(
            "problemOf({code: 'xbox_windows_arm', detail: %s}, {kind: 'xbox', errText: c => 'ERR ' + c})" % json.dumps(d)
            for d in (refused, started, '')))
        self.assertEqual([p['key'] for p in out], ['xbox_windows_arm_update', 'xbox_windows_arm', 'xbox_windows_arm'])
        self.assertEqual([p['code'] for p in out], ['xbox_windows_arm'] * 3)
        self.assertEqual(out[0]['title'], 'Windows needs an update for Xbox cloud saves')
        self.assertIn('Windows Update', ' '.join(out[0]['steps']))
        self.assertEqual(out[1]['title'], 'The Xbox app’s sign-in didn’t start on this ARM PC')   # not the generic xbox_ card
        self.assertEqual(out[1]['why'], 'ERR xbox_windows_arm')                                    # the Xbox flow's own words
        for p in out[:2]:
            self.assertIn('arch: broker X64', p['raw'])                    # the report stays under Show details
        for p in out:
            self.assertNotIn('—', p['title'] + p['why'] + ' '.join(p['steps']))

    def test_message(self):
        xb = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
        text = xb[xb.index("xbox_windows_arm:'") + 18:]
        text = text[:text.index("'")]
        self.assertNotIn('aren’t tested on ARM', text)
        self.assertIn('Install the latest Windows updates', text)


if __name__ == '__main__':
    unittest.main()
