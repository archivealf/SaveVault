# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (branch macstdio-160; Discord thread 1581186787345301596, macOS 10.12.6, the browser zip, 1.59.5 after an
automatic update from 1.57.0): clicking Send on Send back stopped at once with "Fatal Python error: init_sys_streams:
can't initialize sys standard streams / OSError: [Errno 9] Bad file descriptor".

Send back first runs dt_metadata through app.run_tool, the one tool start that gave the new Python no standard input
of its own: it got Save Garage's. When that is closed, or a descriptor macOS keeps for a Terminal that has gone, the new
Python stops before its first line. Now:
- every child Save Garage starts gets its standard input explicitly (subprocess.DEVNULL, or a pipe) and its output a
  pipe or os.devnull: run_tool, spawn, the curl and helper calls (the source is checked below);
- engine/stdfds.py repair() points a closed or dead descriptor 0, 1 or 2 at os.devnull, when Save Garage starts
  (main.py) and before it starts its next version (bootstrap.trial, bootstrap.restart, updater.restart_process), the
  starts that hand their own standard streams on on purpose.

Linux can't make the macOS dead Terminal descriptor, so these tests run the real children from a parent process whose
descriptors 0, 1 and 2 are closed, and with descriptor 0 a directory, which stops a new Python in the same
init_sys_streams step (shown first, with run_tool's old call)."""
import ast
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'engine'
sys.path[:0] = [str(ENGINE), str(ROOT / 'vendor')]
import stdfds  # noqa: E402

POSIX = os.name != 'nt'

# A parent process: puts its descriptors 0, 1 and 2 in `mode`, runs BODY, and writes `result` (a dict) as JSON to the
# file named first on its command line, since its own output may be gone.
PARENT = r'''
import json, os, sys, traceback
out, mode, root = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path[:0] = [os.path.join(root, 'engine'), os.path.join(root, 'vendor')]
result = {}

def bad_stdio():
    if mode == 'closed':
        for fd in (0, 1, 2):
            os.close(fd)
    elif mode == 'dir0':            # an inherited stdin a new Python can't set up (init_sys_streams)
        d = os.open(root, os.O_RDONLY)
        os.dup2(d, 0)
        os.close(d)

def fds_ok():
    ok = []
    for fd in (0, 1, 2):
        try:
            os.fstat(fd); ok.append(True)
        except OSError:
            ok.append(False)
    return ok

try:
%s
except BaseException as e:
    result['error'] = traceback.format_exc()[-1500:]
with open(out, 'w') as f:
    json.dump(result, f)
'''

# what a started child writes: whether its descriptors 0, 1 and 2 are usable and whether Python set up its streams
PROBE = ('import json, os, sys\n'
         'def ok(fd):\n'
         '    try:\n'
         '        os.fstat(fd); return True\n'
         '    except OSError:\n'
         '        return False\n'
         'json.dump({"fds": [ok(0), ok(1), ok(2)], "streams": [s is not None for s in (sys.stdin, sys.stdout, sys.stderr)]},'
         ' open(sys.argv[1], "w"))\n')


def indent(code):
    return '\n'.join('    ' + line for line in code.strip('\n').splitlines())


@unittest.skipUnless(POSIX, 'descriptors 0, 1 and 2 are what a POSIX child inherits')
class ChildStdioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='macstdio-'))
        self.addCleanup(__import__('shutil').rmtree, self.tmp, True)
        self.data = self.tmp / 'data'
        self.data.mkdir()

    def parent(self, mode, body, env=None, timeout=90, replaced=False):
        """Run BODY in a parent process with its descriptors 0, 1 and 2 in `mode`; its `result` (none when `replaced`:
        BODY ends in an exec)."""
        script = self.tmp / 'parent.py'
        script.write_text(PARENT % indent(body), encoding='utf-8')
        out = self.tmp / 'result.json'
        e = dict(os.environ, SAVEGARAGE_DATA=str(self.data), PYTHONDONTWRITEBYTECODE='1', **(env or {}))
        e.pop('SAVEGARAGE_DESKTOP', None)
        subprocess.run([sys.executable, str(script), str(out), mode, str(ROOT)], env=e, timeout=timeout,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if replaced:
            self.assertFalse(out.exists(), out.read_text('utf-8') if out.exists() else '')
            return None
        self.assertTrue(out.exists(), 'the parent process wrote no result')
        result = json.loads(out.read_text('utf-8'))
        self.assertNotIn('error', result, result.get('error'))
        return result

    # ------------------------------------------------------------------ Send back (app.run_tool, app.spawn)
    def test_the_failure_reproduces_with_the_old_run_tool_call(self):
        """Descriptor 0 a directory: dt_metadata started as 1.59.5's run_tool started it (no stdin) stops in
        init_sys_streams, as on the Mac; run_tool now starts it, and dt_metadata answers."""
        r = self.parent('dir0', '''
import subprocess, app
bad_stdio()
old = subprocess.run(app.py_cmd('poc.dt_metadata', '--help'), cwd=str(app.DATA), env=app.vendor_env(),
                     capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
result['old'] = [old.returncode, old.stdout + old.stderr]
try:
    result['now'] = app.run_tool(['poc.dt_metadata', '--help'], timeout=60)
except app.Fail as e:
    result['now_failed'] = '%s %s' % (e.code, e.detail)
''')
        self.assertNotEqual(r['old'][0], 0)
        self.assertIn('Fatal Python error: init_sys_streams', r['old'][1])
        self.assertNotIn('now_failed', r, r.get('now_failed'))
        self.assertIn('usage: dt_metadata', r['now'])

    def test_send_back_tools_start_with_0_1_and_2_closed(self):
        """Save Garage's descriptors 0, 1 and 2 closed while it runs: Send back's dt_metadata (run_tool) and a tool
        started the way dt_source is (spawn) both start and answer."""
        r = self.parent('closed', '''
import app
bad_stdio()
result['run_tool'] = app.run_tool(['poc.dt_metadata', '--help'], timeout=60)
p = app.spawn(['poc.dt_metadata', '--help'])
result['spawn'] = [p.stdout.read(), p.wait(60)]
''')
        self.assertIn('usage: dt_metadata', r['run_tool'])
        self.assertIn('usage: dt_metadata', r['spawn'][0])
        self.assertEqual(r['spawn'][1], 0)

    # ------------------------------------------------------------------ the engine's start (main.py)
    def test_main_repairs_0_1_and_2_before_a_tool_starts_a_child(self):
        """main.py started with descriptors 0, 1 and 2 closed (a detached start): they are os.devnull before anything
        runs, and a child that inherits them has all three streams."""
        mods = self.tmp / 'mods'
        mods.mkdir()
        (mods / 'macstdio_probe.py').write_text(
            'import json, os, subprocess, sys\n'
            'out = sys.argv[1]\n'
            'fds = []\n'
            'for fd in (0, 1, 2):\n'
            '    try:\n'
            '        os.fstat(fd); fds.append(True)\n'
            '    except OSError:\n'
            '        fds.append(False)\n'
            'probe = %r\n'
            'rc = subprocess.run([sys.executable, "-c", probe, out + ".child"], timeout=60).returncode\n'
            'json.dump({"fds": fds, "rc": rc}, open(out, "w"))\n' % PROBE, encoding='utf-8')
        out = self.tmp / 'main.json'
        env = dict(os.environ, PYTHONPATH=str(mods), SAVEGARAGE_DATA=str(self.data), PYTHONDONTWRITEBYTECODE='1')

        def close_std():
            for fd in (0, 1, 2):
                os.close(fd)
        subprocess.run([sys.executable, str(ENGINE / 'main.py'), '--mod', 'macstdio_probe', str(out)], env=env,
                       timeout=90, preexec_fn=close_std)
        r = json.loads(out.read_text('utf-8'))
        self.assertEqual(r['fds'], [True, True, True])
        self.assertEqual(r['rc'], 0)
        child = json.loads(Path(str(out) + '.child').read_text('utf-8'))
        self.assertEqual(child, {'fds': [True, True, True], 'streams': [True, True, True]})

    # ------------------------------------------------------------------ the next version (updater, bootstrap)
    def test_restart_after_an_update_hands_on_usable_descriptors(self):
        """Restart now (updater.restart_process) with descriptors 0, 1 and 2 gone meanwhile: the next start gets
        os.devnull for them, and its Python sets up all three streams."""
        child = self.tmp / 'restart.json'
        self.parent('closed', '''
import updater
bad_stdio()
updater.restart_command = lambda: [sys.executable, '-c', %r, %r]
updater.restart_process()
''' % (PROBE, str(child)), replaced=True)
        self.assertEqual(json.loads(child.read_text('utf-8')), {'fds': [True, True, True], 'streams': [True, True, True]})

    def test_trial_of_the_new_version_gets_usable_descriptors(self):
        """bootstrap.trial (the new version started after an install) with descriptors 0, 1 and 2 closed."""
        child = self.tmp / 'trial.json'
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        r = self.parent('closed', '''
import bootstrap
bad_stdio()
result['trial'] = bootstrap.trial([sys.executable, '-c', %r, %r], '9.9.9', timeout=60)[1]
''' % (PROBE, str(child)), env={'SAVEGARAGE_PORT': str(port)})
        self.assertEqual(r['trial'], 'it exited with code 0')
        self.assertEqual(json.loads(child.read_text('utf-8')), {'fds': [True, True, True], 'streams': [True, True, True]})


class RepairTests(unittest.TestCase):
    @unittest.skipUnless(POSIX, 'POSIX descriptors')
    def test_a_descriptor_that_answers_ebadf_becomes_devnull(self):
        """macOS keeps a descriptor for a Terminal that has gone, and fstat answers EBADF: it is replaced."""
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        real = os.fstat
        dead = {w}

        def fstat(fd):
            if fd in dead:
                raise OSError(9, 'Bad file descriptor')
            return real(fd)
        with patch.object(stdfds.os, 'fstat', fstat):
            self.assertTrue(stdfds.broken(w))
            self.assertEqual(stdfds.repair((w,)), [w])
        null = os.stat(os.devnull)
        now = os.fstat(w)
        self.assertEqual((now.st_dev, now.st_ino), (null.st_dev, null.st_ino))
        self.assertTrue(os.get_inheritable(w))

    @unittest.skipUnless(POSIX, 'POSIX descriptors')
    def test_usable_descriptors_are_left_alone(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        before = os.fstat(w)
        self.assertEqual(stdfds.repair((w,)), [])
        self.assertEqual(os.fstat(w).st_ino, before.st_ino)

    def test_windows_does_nothing(self):
        with patch.object(stdfds.os, 'name', 'nt'), patch.object(stdfds.os, 'dup2') as dup2:
            self.assertEqual(stdfds.repair(), [])
        dup2.assert_not_called()

    def test_it_never_raises(self):
        with patch.object(stdfds, 'broken', return_value=True), \
                patch.object(stdfds.os, 'open', side_effect=OSError(24, 'Too many open files')):
            self.assertEqual(stdfds.repair(), [])


# ---------------------------------------------------------------------- every child start in the source
def calls(path):
    """(function name, line, keyword names) of each subprocess.run / subprocess.Popen call in path."""
    tree = ast.parse(Path(path).read_text('utf-8'))
    found = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(fn):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('run', 'Popen')
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == 'subprocess'):
                found.append((fn.name, node.lineno, {k.arg for k in node.keywords}))
    return found


# children that keep Save Garage's own standard streams on purpose (the next version: its words in the same Terminal,
# a desktop app's lifeline), each after stdfds.repair()
INHERIT = {('bootstrap.py', 'trial'), ('bootstrap.py', 'restart'), ('updater.py', 'restart_process')}
# Windows only (PowerShell, the Xbox flow), where a child gets handles rather than these descriptors
WINDOWS_ONLY = {('xbox_cloud/native_bridge.py', 'run_launcher'), ('xbox_cloud/controller.py', 'choose_backup')}


class SourceTests(unittest.TestCase):
    FILES = ['app.py', 'bootstrap.py', 'updater.py', 'garlic.py', 'saveline.py', 'relayworker.py', 'assetgrant.py',
             'installtoken.py', 'keepawake.py', 'xbox_cloud/controller.py', 'xbox_cloud/native_bridge.py']

    def test_every_child_gets_its_standard_input(self):
        seen = 0
        for name in self.FILES:
            for fn, line, kws in calls(ENGINE / name):
                seen += 1
                if (name, fn) in INHERIT or (name, fn) in WINDOWS_ONLY:
                    continue
                self.assertTrue(kws & {'stdin', 'input'}, '%s:%d (%s) starts a child without stdin= or input='
                                % (name, line, fn))
        self.assertGreater(seen, 15)
        for fn, line, kws in calls(ROOT / 'vendor' / 'poc' / 'dt_resign.py'):
            self.assertTrue(kws & {'stdin', 'input'}, 'dt_resign.py:%d' % line)

    def test_the_starts_that_inherit_repair_first(self):
        for name, fn in INHERIT:
            src = ast.get_source_segment((ENGINE / name).read_text('utf-8'), next(
                n for n in ast.walk(ast.parse((ENGINE / name).read_text('utf-8')))
                if isinstance(n, ast.FunctionDef) and n.name == fn))
            self.assertIn('stdfds.repair()', src, '%s %s' % (name, fn))
            self.assertLess(src.index('stdfds.repair()'), min(i for i in (src.find('Popen('), src.find('execv'))
                                                              if i >= 0), '%s %s' % (name, fn))

    def test_main_repairs_first(self):
        src = (ENGINE / 'main.py').read_text('utf-8')
        block = src[src.index("if __name__ == '__main__':"):]
        self.assertLess(block.index('stdfds.repair()'), block.index('_fix_stdio()'))

    def test_run_tool_and_spawn_give_every_stream(self):
        import app
        seen = []

        def fake_run(cmd, **kw):
            seen.append(kw)
            return subprocess.CompletedProcess(cmd, 0, 'ok', '')

        class FakePopen:
            def __init__(self, cmd, **kw):
                seen.append(kw)
                self.stdin = None
        with patch.object(app.subprocess, 'run', fake_run), patch.object(app.subprocess, 'Popen', FakePopen), \
                patch.dict(app.PROC):
            app.run_tool(['poc.dt_metadata', '--help'])
            app.spawn(['poc.dt_source'])
        self.assertEqual(seen[0]['stdin'], subprocess.DEVNULL)
        self.assertTrue(seen[0]['capture_output'])
        self.assertEqual((seen[1]['stdin'], seen[1]['stdout'], seen[1]['stderr']),
                         (subprocess.PIPE, subprocess.PIPE, subprocess.STDOUT))


if __name__ == '__main__':
    unittest.main()
