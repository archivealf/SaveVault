# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""review2-160: bugs found reviewing the 1.60.0 merges before release.

1. engine/sendtool.py (portleft-160) took a running copy's send tool for an orphan when that copy's engine ran main.py
   by another path than this engine's (run_from_source.sh starts `.venv/bin/python engine/main.py`, relative), or when
   the system wouldn't say what its parent was: End it and try again (and every send-back's sweep) ended another copy's
   live send. Now a parent that is this program, or names main.py, or can't be read, is never taken for gone.
2. Send it back unchanged (nostory-160) showed on Send back's "Nothing to send yet" whenever no edits were waiting, also
   after a send-back in this run (readyToUpload false, every edited save still modified): one click ran job_restore,
   which deletes every save's saved edits, without the Undo all edits question. Now only with no edits saved.
3. Share with the page's Garage edit (truckcode-160) caught only FeatureError from garage.apply: a KeyError, ValueError,
   TypeError, IndexError or SaveError, which Save turns into bad_request, failed the whole Share request (an
   internal error) where Share worked before. Now the cars are shared as saved, with editsLeftOut.

Every process these tests end is one they started themselves, by its PID. Nothing goes to a network."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(HERE)]
import sendtool  # noqa: E402
import nodescript  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


def body(start, end):
    i = JS.index(start)
    return JS[i:JS.index(end, i) + len(end)]


def node(script):
    r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])

try:
    import psutil
except ImportError:                             # pragma: no cover
    psutil = None

FAKE_MAIN = textwrap.dedent('''\
    import os, socket, subprocess, sys, time
    if '--mod' in sys.argv:
        s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('127.0.0.1', int(os.environ['PORT']))); s.listen(1)
        print('listening', flush=True); time.sleep(120)
    else:
        p = subprocess.Popen([sys.executable, '-u', os.path.abspath(__file__), '--mod', 'poc.dt_source'], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, cwd=os.environ['DATA'])
        print(p.pid, flush=True); time.sleep(120)
''')


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class AccessDenied(Exception):
    pass


class NoSuchProcess(Exception):
    pass


class FakeProc(SimpleNamespace):
    def cmdline(self):
        if isinstance(self.cmd, Exception):
            raise self.cmd
        return self.cmd

    def exe(self):
        if isinstance(self.prog, Exception):
            raise self.prog
        return self.prog

    def parent(self):
        if isinstance(self.up, Exception):
            raise self.up
        return self.up


class AnotherCopysSend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.main = Path(self.tmp.name) / 'main.py'
        self.owner = sendtool.Owner([sys.executable], self.main, Path(self.tmp.name), engine=os.getpid())
        self.tool_cmd = [sys.executable, '-u', str(self.main), '--mod', sendtool.MOD]

    def test_an_engine_by_a_relative_path_or_unreadable_is_alive(self):
        for engine in (FakeProc(pid=10, cmd=['.venv/bin/python', 'engine/main.py', '--open'], prog=sys.executable, up=None),
                       FakeProc(pid=10, cmd=['python3', 'main.py'], prog=AccessDenied(), up=None),
                       FakeProc(pid=10, cmd=AccessDenied(), prog=AccessDenied(), up=None)):
            tool = FakeProc(pid=11, cmd=self.tool_cmd, prog=sys.executable, up=engine)
            self.assertFalse(sendtool.left_over(tool, self.owner), engine.cmd)

    def test_a_parent_the_system_wont_name_is_not_gone(self):
        tool = FakeProc(pid=11, cmd=self.tool_cmd, prog=sys.executable, up=AccessDenied())
        self.assertFalse(sendtool.left_over(tool, self.owner))
        tool = FakeProc(pid=11, cmd=self.tool_cmd, prog=sys.executable, up=NoSuchProcess())
        self.assertTrue(sendtool.left_over(tool, self.owner))

    def test_an_orphan_adopted_by_init_is_still_left_over(self):
        for init in (FakeProc(pid=1, cmd=['/sbin/init'], prog=AccessDenied(), up=None),
                     FakeProc(pid=1, cmd=['/lib/systemd/systemd', '--user'], prog='/lib/systemd/systemd', up=None)):
            tool = FakeProc(pid=11, cmd=self.tool_cmd, prog=sys.executable, up=init)
            self.assertTrue(sendtool.left_over(tool, self.owner))

    @unittest.skipUnless(psutil is not None and sys.platform.startswith('linux'), 'needs psutil and Linux')
    def test_a_live_copy_started_with_a_relative_main_py(self):
        data = Path(self.tmp.name) / 'data'
        data.mkdir()
        self.main.write_text(FAKE_MAIN)
        port = free_port()
        owner = sendtool.Owner([sys.executable], self.main, data, engine=os.getpid())
        ports = {'tcp': [port], 'udp': []}
        # the other copy: started in its own folder as `python -u main.py` (relative), as run_from_source.sh does
        engine = subprocess.Popen([sys.executable, '-u', 'main.py'], cwd=self.tmp.name, stdout=subprocess.PIPE,
                                  stdin=subprocess.DEVNULL, text=True, env=dict(os.environ, PORT=str(port), DATA=str(data)))
        tool_pid = int(engine.stdout.readline())

        def end(pid):                           # only the processes this test started, by PID
            try:
                psutil.Process(pid).kill()
            except psutil.Error:
                pass
        self.addCleanup(lambda: (end(tool_pid), end(engine.pid), engine.wait(10), engine.stdout.close()))
        deadline = time.monotonic() + 10
        while not sendtool.holders(ports) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(sendtool.holders(ports), {tool_pid})
        self.assertNotEqual(os.getcwd(), self.tmp.name)
        self.assertEqual(sendtool.leftovers(owner, ports), [])          # its engine is alive: never touched
        self.assertEqual(sendtool.end([psutil.Process(tool_pid)], owner), [])
        self.assertTrue(psutil.pid_exists(tool_pid))


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class SendUnchanged(unittest.TestCase):
    def test_never_with_edits_saved(self):
        fn = body('function sendUnchangedCard(st) {', '\n  }\n')
        base = {'hasSession': True, 'localEdit': False, 'readyToUpload': False}
        cases = [dict(base, slots=[{'file': 'a', 'modified': False}]),
                 dict(base, slots=[{'file': 'a', 'modified': False}, {'file': 'b', 'modified': True}]),
                 dict(base, slots=[])]
        got = node('const running = () => false, ic = () => "";\n' + fn +
                   '\nconsole.log(JSON.stringify(%s.map(st => sendUnchangedCard(st).includes("send-unchanged"))));' % json.dumps(cases))
        self.assertEqual(got, [True, False, False])
        click = body("if (a === 'send-unchanged')", 'return;\n    }')
        self.assertIn('(S.state.slots || []).some(x => x.modified)', click)


class ShareWithABrokenEdit(unittest.TestCase):
    def test_the_cars_as_saved(self):
        import money
        import vehicleshare as vs
        import test_vehicle_share as tv
        b, key = tv.car_save(), '00001001'
        saved = vs.export(b, key)['car']
        for err, code in ((KeyError('x'), 'bad_request'), (TypeError('x'), 'bad_request'), (IndexError(), 'bad_request'),
                          (money.SaveError('verify_failed'), 'verify_failed')):
            with patch.object(vs.g, 'apply', side_effect=err):
                r = vs.share(b, [key], {'mods': [{'key': key, 'set': {}}]})
            self.assertEqual(r['edits'], code)
            self.assertEqual(r['cars'][0]['car'], saved)
            self.assertEqual(r['cars'][0]['editsLeftOut'], code)


if __name__ == '__main__':
    unittest.main()
