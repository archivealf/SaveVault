# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""portleft-160 (Discord, Windows, 1.59.5, awaytohouse): a send-back stayed on "PS5 connected, keep this page open"
for 13 minutes after the PS5 had taken the save and restarted ("Save Garage is still busy"). After restarting things,
the next send-back ended with port_in_use: "[data] connection ended: OSError: [WinError 10048] Only one usage of each
socket address", with Send over IPv4 on.

What was wrong, and what these tests hold the engine to:
1. Once every file had arrived whole, job_upload still waited up to UPLOAD_STALL_FILES (30 min) for the PS5's finish
   (0xB3) and close (0x94), and a PS5 that came back after its restart put the page back at console_connected. Now it
   waits UPLOAD_SETTLE at most: with the finish in, a missing close is counted as sent; without it, upload_unconfirmed.
   A new attempt that sends files again keeps its own limits.
2. The send tool (dt_source) was started without a window and kept running when the engine ended from outside, with
   TCP 1004/1005 and UDP 1006. It now ends with its standard input (DT_EXIT_ON_EOF, the engine holding the other end),
   kill_proc ends it with Python when taskkill didn't and waits for it to go, and a send-back first ends Save Garage's
   own left-over send tool (engine/sendtool.py: by PID, only once checked to be this engine's program, command line and
   data folder, and started by nothing alive but this engine; never another program, never by name).
3. An address-in-use error is port_in_use only for a listener of the tool ([setup] line, or outside a connection's
   end): the issue's line was a connection the tool made, and the send now goes on. The card says it may be an earlier
   Save Garage send, and offers End it and try again when the engine found its own (error.ownTool).

Every process these tests end is one they started themselves, by its PID. Nothing goes to a network: loopback only."""
import email.message
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(HERE)]
import app  # noqa: E402
import sendtool  # noqa: E402

try:
    import psutil
except ImportError:                             # pragma: no cover
    psutil = None

FILES = ["[tcp] connection from ('192.0.2.2', 50000)", "[data] connection from ('192.0.2.2', 50001)",
         '[data] GFP5 id=1 type=2 path=save0 size=8',
         '[data] GFP5 file complete id=1 bytes=8 path=save0', '[data] GFP5 file complete id=1 bytes=8 path=save1']
FINISH = ['[cmd] 0xb3 sub=10 version=0x140 body=8', '[cmd] body: 0200000000000000', '[cmd] response complete cmd=0xb3']
CLOSE = ['[cmd] 0x94 sub=11 version=0x140 body=8', '[cmd] body: 0100000000000000', '[cmd] response complete cmd=0x94']
GONE = ['[data] session ended: connection closed', '[cmd] session ended: connection closed',
        '[tcp] waiting for the next command connection on 1004']
AGAIN = "[tcp] connection from ('192.0.2.2', 50010)"
ISSUE = '[data] connection ended: OSError: [WinError 10048] Only one usage of each socket address (protocol/network address/port) is normally permitted'


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Send(unittest.TestCase):
    def send(self, lines, manifest=None, gate=None, **limits):
        """job_upload over the send tool's lines, then (gate) nothing more until the gate opens: (stage calls, log
        lines, the Fail or None, whether it was marked sent, seconds taken)."""
        manifest = manifest or {'1': {'files': [{'path': 'save0', 'size': 8}, {'path': 'save1', 'size': 8}]}}

        def stream():
            for line in lines:
                if callable(line):
                    line = line()
                    if line is None:
                        continue
                yield line
            if gate is not None:
                gate.wait(20)
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps(manifest))
            state = {'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'remember_recovery',
                         'need_room', 'encrypt_for_send', 'key_gate_wait', 'line_reserve'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'key_service_state', return_value={'ready': True}))
            stack.enter_context(patch.object(app, 'leftover_send_tools', return_value=[]))
            stack.enter_context(patch.object(app, 'source_snapshot', return_value=Path(directory)))
            logs = []
            stack.enter_context(patch.object(app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=stream())))
            for k, v in limits.items():
                stack.enter_context(patch.object(app, k, v))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            error = None
            t0 = time.monotonic()
            try:
                app.job_upload()
            except app.Fail as e:
                error = e
            took = time.monotonic() - t0
            sent = (Path(directory) / 'uploaded').exists()
        return stages.call_args_list, logs, error, sent, took


class AfterEveryFile(Send):
    """1. The PS5 took every file; the send ends within UPLOAD_SETTLE whatever it does next."""

    def setUp(self):
        self.gate = threading.Event()
        self.addCleanup(self.gate.set)

    def test_the_issue_every_file_and_finish_then_the_ps5_restarts(self):
        # the files and the finish, then the PS5 restarts: its connections end, it comes back, and nothing more comes
        calls, logs, error, sent, took = self.send(FILES + FINISH + GONE + [AGAIN], gate=self.gate, UPLOAD_SETTLE=0.4)
        self.assertIsNone(error)
        self.assertTrue(sent)
        self.assertLess(took, 5)
        self.assertGreaterEqual(took, 0.3)
        self.assertEqual(calls[-1].args, ('uploaded',))
        after = [c.args[0] for c in calls[[c.args for c in calls].index(('transferring',)):]]
        self.assertNotIn('console_connected', after)        # never back at "PS5 connected, keep this page open"
        self.assertTrue(any('connected again after every file' in m for m in logs), logs)
        self.assertTrue(any('Counted as sent' in m for m in logs), logs)

    def test_a_normal_end_needs_no_wait(self):
        calls, _, error, sent, took = self.send(FILES + FINISH + CLOSE, gate=self.gate, UPLOAD_SETTLE=30)
        self.assertIsNone(error)
        self.assertTrue(sent)
        self.assertLess(took, 5)

    def test_every_file_without_the_finish_is_unconfirmed_in_time(self):
        _, logs, error, sent, took = self.send(FILES + GONE, gate=self.gate, UPLOAD_SETTLE=0.3)
        self.assertEqual(error.code, 'upload_unconfirmed')
        self.assertFalse(sent)
        self.assertLess(took, 5)
        self.assertTrue(any(m.startswith('Stopped waiting: every file arrived whole') for m in logs), logs)

    def test_a_reconnect_after_every_file_without_the_finish(self):
        # the receipts of a new attempt start again (never pooled), but the send still ends in time, and says why
        _, logs, error, sent, took = self.send(FILES + GONE + [AGAIN], gate=self.gate, UPLOAD_SETTLE=0.3)
        self.assertEqual(error.code, 'upload_unconfirmed')
        self.assertIn('2 of 2 files arrived in an earlier try', error.detail)
        self.assertFalse(sent)
        self.assertLess(took, 5)

    def test_a_new_attempt_that_sends_again_keeps_its_own_limits(self):
        def later():
            threading.Event().wait(0.25)       # (time.sleep is the job's, patched)
            return '[data] GFP5 chunk id=1 offset=2097152 bytes=2097152'
        again = [AGAIN, "[data] connection from ('192.0.2.2', 50011)", '[data] GFP5 id=1 type=2 path=save0 size=8',
                 '[data] GFP5 file complete id=1 bytes=8 path=save0'] + [later] * 4 + \
                ['[data] GFP5 file complete id=1 bytes=8 path=save1'] + FINISH + CLOSE
        calls, _, error, sent, took = self.send(FILES + GONE + again, gate=self.gate, UPLOAD_SETTLE=0.3)
        self.assertIsNone(error)
        self.assertTrue(sent)
        self.assertGreaterEqual(took, 0.9)              # longer than UPLOAD_SETTLE: the new attempt wasn't cut

    def test_part_of_the_save_still_waits_as_before(self):
        # one file of two: not every file, so the settle wait doesn't apply (the stall watchdog does)
        lines = FILES[:-1]
        _, _, error, _, took = self.send(lines, gate=self.gate, UPLOAD_SETTLE=0.1, UPLOAD_STALL_FILES=0.8)
        self.assertEqual(error.code, 'upload_stalled')
        self.assertGreaterEqual(took, 0.7)

    def test_the_limit(self):
        self.assertEqual(app.UPLOAD_SETTLE, 120)
        self.assertLess(app.UPLOAD_SETTLE, app.UPLOAD_STALL)


class PortInUse(Send):
    """3. Which address-in-use lines are port_in_use, and what the page gets."""

    def test_the_issues_line_is_a_connection_not_a_listener(self):
        _, logs, error, _, _ = self.send(["[tcp] connection from ('192.0.2.2', 50000)", ISSUE])
        self.assertNotEqual(error.code, 'port_in_use')
        self.assertTrue(any("Save Garage's key relay" in m for m in logs), logs)

    def test_a_listener_in_use_is_port_in_use(self):
        busy = '[setup] ' + json.dumps({'op': 'bind', 'role': 'command', 'proto': 'tcp', 'port': 1004, 'address': '0.0.0.0',
                                        'type': 'OSError', 'errno': 10048, 'winerror': 10048})
        for tail in (['OSError: [WinError 10048] Only one usage of each socket address\n'], []):
            _, logs, error, _, _ = self.send([busy] + tail)
            self.assertEqual(error.code, 'port_in_use')
            self.assertEqual(error.info.get('port'), 1004)
            self.assertIn('The send tool could not open port TCP 1004 (the command port): it is already in use on this computer.', logs)
        # Linux words, and a session line after a listener's own setup line (the IPv6 data listener opened late)
        linux = busy.replace('10048, "winerror": 10048', '98')
        _, _, error, _, _ = self.send([linux, '[cmd] session ended: [Errno 98] Address already in use'])
        self.assertEqual(error.code, 'port_in_use')
        # an address-in-use line that isn't a connection's end stays port_in_use, as before
        _, _, error, _, _ = self.send(['OSError: [Errno 98] Address already in use'])
        self.assertEqual(error.code, 'port_in_use')

    def test_its_own_left_over_tool_goes_to_the_page(self):
        with patch.object(app, 'leftover_send_tools', return_value=[SimpleNamespace(pid=4321)]), \
                patch.object(app, 'log'):
            fail = app.port_in_use_fail('OSError: [WinError 10048]', {'port': 1005, 'role': 'data'})
        self.assertEqual(fail.code, 'port_in_use')
        self.assertEqual(fail.info, {'port': 1005, 'ownTool': {'pid': 4321}})
        with patch.dict(app.JOB, {'id': 99, 'status': 'idle', 'log': []}), patch.object(app, 'line_turn_end'), \
                patch.object(app.LINE, 'warm', create=True), patch.object(app, 'remember_stage_times'), \
                patch.object(app, 'kill_proc'):
            def boom():
                raise fail
            with patch.object(app.threading, 'Thread', side_effect=lambda target, **k: SimpleNamespace(start=target)):
                app.start_job('upload', boom)
            error = dict(app.JOB['error'])
        self.assertEqual((error['code'], error['port'], error['ownTool']), ('port_in_use', 1005, {'pid': 4321}))


class ToolEnv(unittest.TestCase):
    """2. The send tool ends with its standard input: the engine asks for it, and the tool does it."""

    def env(self, **settings):
        captured = {}
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            session = Path(d)
            (session / 'upload').mkdir()
            (session / 'upload' / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': [{'path': 'a', 'size': 8}]}}))
            stack.enter_context(patch.dict(app.STATE, {'session': d, 'console': {'hostId': 'id', 'host': '192.0.2.5', 'firmware': '0'},
                                                       'title': 'game', 'slots': [], 'user': {'name': 'P', 'id': '1'}, 'entryId': 1}))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'stage', 'log',
                         'need_room', 'encrypt_for_send', 'key_gate_wait', 'line_reserve'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'key_service_state', return_value={'ready': True}))
            ended = stack.enter_context(patch.object(app, 'end_leftover_send_tools', return_value=[]))
            for k, v in settings.items():
                stack.enter_context(patch.object(app, k, v))
            spawn = stack.enter_context(patch.object(app, 'spawn', side_effect=lambda *a, **k: (
                captured.update(order=ended.call_count), SimpleNamespace(stdout=[]))[1]))
            with self.assertRaises(app.Fail):
                app.job_upload()
        return spawn.call_args.kwargs['env'], captured['order']

    def test_the_engine_asks_for_it_and_sweeps_first(self):
        env, swept_before = self.env()
        self.assertEqual(env.get('DT_EXIT_ON_EOF'), '1')
        self.assertEqual(swept_before, 1)               # the left-over check ran before the tool started
        env, _ = self.env(INPROC=True)                  # in process there is no process to outlive anything
        self.assertNotIn('DT_EXIT_ON_EOF', env)

    def test_the_tool_ends_with_its_standard_input_and_frees_its_ports(self):
        ports = [free_port(), free_port(), free_port(socket.SOCK_DGRAM)]
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, DT_LOG=str(Path(d) / 'dt.log'), DT_PORT=str(ports[0]), DT_DATA_PORT=str(ports[1]),
                       DT_DISCOVERY_PORT=str(ports[2]), DT_ORACLE_HOST='127.0.0.1', DT_ORACLE_PORT='9', PYTHONUNBUFFERED='1',
                       DT_EXIT_ON_EOF='1')
            p = subprocess.Popen([sys.executable, '-u', str(ROOT / 'engine' / 'main.py'), '--mod', 'poc.dt_source'], cwd=d,
                                 env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.addCleanup(lambda: p.poll() is None and p.kill())     # ours, by its handle
            for line in p.stdout:
                if '[tcp] source listening' in line:      # (its "[dt] " prompt can come first)
                    break
            self.assertIsNone(p.poll())
            p.stdin.close()                             # what the engine's end does to it, however it ends
            self.assertEqual(p.wait(10), 0)
            p.stdout.close()
            with socket.socket() as s:                  # its command port is free again
                s.bind(('0.0.0.0', ports[0]))


class KillProc(unittest.TestCase):
    def test_it_ends_the_tool_and_waits_for_it(self):
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdin=subprocess.DEVNULL)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        with tempfile.TemporaryDirectory() as d, patch.object(app, 'DATA', Path(d)), patch.dict(app.PROC, {'p': p}):
            (Path(d) / sendtool.RECORD).write_text(json.dumps({'pid': p.pid}))
            app.kill_proc()
            self.assertIsNotNone(p.poll())              # gone when kill_proc returns
            self.assertFalse((Path(d) / sendtool.RECORD).exists())
            self.assertIsNone(app.PROC['p'])

    def test_python_ends_it_when_taskkill_did_not(self):
        killed = []
        fake = SimpleNamespace(pid=999999, poll=lambda: None if not killed else 0, kill=lambda: killed.append(1))
        with tempfile.TemporaryDirectory() as d, patch.object(app, 'DATA', Path(d)), patch.dict(app.PROC, {'p': fake}), \
                patch.object(app.os, 'name', 'nt'), patch.object(app.subprocess, 'run', side_effect=FileNotFoundError('taskkill')):
            app.kill_proc()
        self.assertEqual(killed, [1])


FAKE_MAIN = textwrap.dedent('''\
    import os, socket, subprocess, sys, time
    if '--mod' in sys.argv:                     # the "send tool": holds a TCP port, as dt_source holds 1004
        s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('127.0.0.1', int(os.environ['PORT']))); s.listen(1)
        print('listening', flush=True); time.sleep(120)
    else:                                       # the "engine": starts the tool, then waits
        p = subprocess.Popen([sys.executable, '-u', os.path.abspath(__file__), '--mod', 'poc.dt_source'], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL)
        print(p.pid, flush=True); time.sleep(120)
''')


@unittest.skipUnless(psutil is not None and sys.platform.startswith('linux'), 'needs psutil, and Linux for the orphan')
class LeftOver(unittest.TestCase):
    """2. engine/sendtool.py with real processes this test starts: an engine, its send tool, the engine gone."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / 'data'
        self.data.mkdir()
        self.main = Path(self.tmp.name) / 'main.py'
        self.main.write_text(FAKE_MAIN)
        self.port = free_port()
        self.owner = sendtool.Owner([sys.executable], self.main, self.data, engine=os.getpid())
        self.ports = {'tcp': [self.port], 'udp': []}
        self.started = []

    def start(self, cmd, **kw):
        p = subprocess.Popen(cmd, cwd=self.data, env=dict(os.environ, PORT=str(self.port)), stdout=subprocess.PIPE,
                             stdin=subprocess.DEVNULL, text=True, **kw)
        self.started.append(p.pid)
        self.addCleanup(lambda: (self._end(p.pid), p.wait(10), p.stdout.close()))
        return p

    def _end(self, pid):                        # only a process this test started, by its PID
        try:
            psutil.Process(pid).kill()
        except psutil.Error:
            pass

    def wait_listening(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if sendtool.holders(self.ports):
                return sendtool.holders(self.ports)
            time.sleep(0.05)
        self.fail('the tool never listened')

    def test_an_orphan_is_found_and_ended_and_another_copys_tool_is_not(self):
        engine = self.start([sys.executable, '-u', str(self.main)])
        tool_pid = int(engine.stdout.readline())
        self.started.append(tool_pid)
        self.addCleanup(self._end, tool_pid)
        self.assertEqual(self.wait_listening(), {tool_pid})
        # its engine is alive (another running copy of Save Garage): its send, never touched
        self.assertEqual(sendtool.leftovers(self.owner, self.ports), [])
        # the engine ends from outside (as a closed window or Task Manager ends it): its tool is left over
        engine.kill(); engine.wait(10); engine.stdout.close()
        found = sendtool.leftovers(self.owner, self.ports)
        self.assertEqual([p.pid for p in found], [tool_pid])
        # the current job's own tool is never left over
        self.assertEqual(sendtool.leftovers(self.owner, self.ports, current={tool_pid}), [])
        # another data folder's, or another main.py's: not ours
        self.assertEqual(sendtool.leftovers(sendtool.Owner([sys.executable], self.main, Path(self.tmp.name), os.getpid()), self.ports), [])
        self.assertEqual(sendtool.leftovers(sendtool.Owner([sys.executable], ROOT / 'engine' / 'main.py', self.data, os.getpid()), self.ports), [])
        self.assertEqual(sendtool.end(found, self.owner), [tool_pid])
        self.assertFalse(psutil.pid_exists(tool_pid) and psutil.Process(tool_pid).status() != psutil.STATUS_ZOMBIE)
        with socket.socket() as s:                  # the port is free again
            s.bind(('127.0.0.1', self.port))

    def test_a_tool_this_engine_started_earlier_is_left_over(self):
        tool = self.start([sys.executable, '-u', str(self.main), '--mod', 'poc.dt_source'])
        self.assertEqual(tool.stdout.readline().strip(), 'listening')
        tool.stdout.close()
        found = sendtool.leftovers(self.owner, self.ports)              # its parent is this process: owner.engine
        self.assertEqual([p.pid for p in found], [tool.pid])
        self.assertEqual(sendtool.leftovers(self.owner, self.ports, current={tool.pid}), [])
        sendtool.remember(self.data, tool)
        self.assertEqual(sendtool.recorded(self.data)['pid'], tool.pid)
        self.assertEqual(sendtool.end(found, self.owner), [tool.pid])
        self.assertIsNotNone(tool.wait(5))
        self.assertIsNone(sendtool.recorded(self.data))                 # its record goes with it

    def test_another_program_on_the_port_is_never_touched(self):
        other = self.start([sys.executable, '-u', '-c', textwrap.dedent('''\
            import os, socket, time
            s = socket.socket(); s.bind(('127.0.0.1', int(os.environ['PORT']))); s.listen(1)
            print('listening', flush=True); time.sleep(120)''')])
        self.assertEqual(other.stdout.readline().strip(), 'listening')
        other.stdout.close()
        self.assertEqual(self.wait_listening(), {other.pid})
        # even with a record that names it (a reused PID): its command line isn't the send tool's
        (self.data / sendtool.RECORD).write_text(json.dumps({'pid': other.pid}))
        self.assertEqual(sendtool.leftovers(self.owner, self.ports), [])
        self.assertEqual(sendtool.end([psutil.Process(other.pid)], self.owner), [])
        self.assertIsNone(other.poll())

    def test_the_engine_wiring(self):
        # app's owner: this program and main.py, its data folder; nothing in process-free mode
        owner = app.send_tool_owner()
        self.assertTrue(owner.program(sys.executable))
        self.assertEqual(owner.data, app.DATA)
        with patch.object(app, 'INPROC', True):
            self.assertEqual(app.leftover_send_tools(), [])
        self.assertEqual(app.send_ports()['udp'], [app.DT_PORTS['discovery']])


def post(path, body):
    data = json.dumps(body).encode()
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'POST', 'HTTP/1.1'
    h.requestline = 'POST %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    h.do_POST()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class EndItAndTryAgain(unittest.TestCase):
    def test_only_a_checked_left_over_is_ended(self):
        tool = SimpleNamespace(pid=4321)
        with patch.dict(app.JOB, {'status': 'idle', 'log': []}), \
                patch.object(app, 'leftover_send_tools', return_value=[tool]), \
                patch.object(app.sendtool, 'end', return_value=[4321]) as end:
            self.assertEqual(post('/api/send-tool/end', {'pid': 4321}), (200, {'found': True, 'ended': True}))
            self.assertEqual(end.call_args.args[0], [tool])
            end.reset_mock()
            self.assertEqual(post('/api/send-tool/end', {'pid': 1234}), (200, {'found': False, 'ended': False}))
            end.assert_not_called()                     # a PID the engine didn't find as its own is never ended
            self.assertNotEqual(post('/api/send-tool/end', {'pid': 'x'})[0], 200)
            self.assertNotEqual(post('/api/send-tool/end', {'pid': True})[0], 200)
        with patch.dict(app.JOB, {'status': 'running', 'log': []}), patch.object(app.sendtool, 'end') as end:
            self.assertNotEqual(post('/api/send-tool/end', {'pid': 4321})[0], 200)
            end.assert_not_called()


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    TEXTS = ['Another program is using the connection Save Garage needs for the PS5. It may be an earlier Save Garage send that is still running, another save tool, or a second copy of Save Garage. Only one can talk to the PS5 at a time.',
             'Still there? Restart this computer. That ends anything left from an earlier send.',
             'An earlier Save Garage send is still running',
             'A send that Save Garage started earlier is still running on this computer and holds the PS5 connection. Nothing was sent this time.',
             'Choose End it and try again. Save Garage ends only its own earlier send, never another program.',
             'End it and try again',
             'Save Garage couldn’t end its earlier send. Restart this computer, then try again.']

    def test_the_card(self):
        import test_problem_cards as cards
        out = cards.node("""console.log(JSON.stringify({
          plain: problemOf({code: 'port_in_use', detail: 'OSError: [WinError 10048]'}, {kind: 'upload', os: 'win'}),
          own: problemOf({code: 'port_in_use', ownTool: {pid: 4321}}, {kind: 'upload', os: 'win'}),
          bad: problemOf({code: 'port_in_use', ownTool: {pid: 'x'}}, {kind: 'upload', os: 'win'})}));""")
        plain, own, bad = out['plain'], out['own'], out['bad']
        self.assertIn('an earlier Save Garage send that is still running', plain['why'])
        self.assertEqual(plain['fix'], {'act': 'upload', 'label': 'Send again'})
        self.assertEqual(own['title'], 'An earlier Save Garage send is still running')
        self.assertEqual(own['fix'], {'act': 'end-send-tool', 'label': 'End it and try again', 'data': {'pid': '4321'}})
        self.assertEqual(bad['title'], plain['title'])
        self.assertEqual(cards.MODULE.count("act: 'end-send-tool'"), 1)

    def test_the_button(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        h = js[js.index("if (a === 'end-send-tool')"):]
        h = h[:h.index('\n    }\n')]
        self.assertIn("api('/api/send-tool/end', {pid: Number(b.dataset.pid)})", h)
        self.assertIn("act('/api/upload'", h)
        self.assertIn('END_SEND_STUCK', h)
        self.assertIn("const END_SEND_STUCK = '%s'" % self.TEXTS[-1], js)

    def test_every_text_in_every_language(self):
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for f in langs:
            d = json.loads(f.read_text('utf-8'))
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (f.name, t))
                self.assertNotIn('—', d[t])
                self.assertNotIn('—', t)


if __name__ == '__main__':
    unittest.main()
