# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (Discord, a Mac on 1.56.0 with a PS5; GitHub #265): the PS5 connected, was told to fetch the save from this
computer's link-local IPv6 address on port 1005, and no data connection ever came; afterwards Send over IPv4 stayed
greyed out, as the send was still counted as running.

- The automatic IPv4 fallback (dt_source V4_FALLBACK): no data connection 20 s after an IPv6 answer ends that try and
  gives every later answer the IPv4 address the PS5 reached; the engine says so, and remembers IPv4 for that PS5.
- A send that hears nothing from the PS5 for UPLOAD_IDLE ends (upload_no_ps5); Cancel ends it as cancelled; a job whose
  worker is gone, or that sits far too long, is ended by the stale-job check (reap_stale_job).
- The waiting page names the likely causes and offers Send over IPv4, in all 14 languages.

The network cases run the real dt_source against tests/sendback_sim.py's simulated PS5 over loopback sockets; their
lines then go through the real job_upload. Nothing goes to a network."""
import json
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(ROOT / 'tests')]
import app  # noqa: E402
import sendback_sim as sim  # noqa: E402
from poc import dt_source  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
CONSOLE = {'hostId': 'AABBCCDDEEFF', 'host': '127.0.0.1', 'firmware': '14400005', 'name': 'PS5'}
SIM_PATHS = {name: ('/user/home/%s/savedata_prospero/%s/%s' % (sim.PS5_OWNER, sim.PS5_TITLE, name), size)
             for name, size in sim.PS5_FILES.items()}


def ipv6_loopback():
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.bind(('::1', 0))
        return True
    except OSError:
        return False


def reset_dt():
    dt_source.POWER_REQUESTS.clear()
    dt_source.DATA_SEEN.clear()
    dt_source.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
    dt_source.V4_FALLBACK.update(on=False, since=None, address=None)


class Lines:
    """A transfer tool's stdout: these lines, then (hold=True) nothing more for as long as the test runs, as a dt_source
    still waiting for the PS5."""

    def __init__(self, lines, hold=False):
        self.lines, self.hold, self.done = lines, hold, threading.Event()

    def __iter__(self):
        yield from (line + '\n' for line in self.lines)
        if self.hold:
            self.done.wait(10)


class Upload(unittest.TestCase):
    """The real job_upload over a transfer tool's lines, with what it reaches outside stubbed."""

    def setUp(self):
        self.cfg = {}
        self.addCleanup(app.CANCEL.clear)

    def save_config(self, remove=(), **changes):
        self.cfg.update(changes)
        for k in remove:
            self.cfg.pop(k, None)
        app.CFG.update(changes)
        for k in remove:
            app.CFG.pop(k, None)

    def upload(self, lines, paths=None, error=None, cfg=None, **kw):
        """Run job_upload over lines. Returns (stage calls, log lines, the spawn env); checks the error code."""
        paths = paths or {'save0': ('save0', 8)}
        stdout = lines if isinstance(lines, Lines) else Lines(lines)
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            records = [{'path': path, 'size': size} for path, size in paths.values()]
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'137': {'files': records}}))
            state = {'session': directory, 'console': dict(CONSOLE), 'title': 'game', 'slots': [],
                     'user': {'name': 'example', 'id': '1'}, 'entryId': 137}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB, {'log': []}))
            stack.enter_context(patch.dict(app.CFG, cfg or {}, clear=False))
            for k in ('sendIpv4',):
                if k not in (cfg or {}):
                    app.CFG.pop(k, None)
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'save_config', side_effect=self.save_config))
            logged = stack.enter_context(patch.object(app, 'log'))
            stack.enter_context(patch.object(app.time, 'sleep'))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=stdout)))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            try:
                if error is None:
                    app.job_upload(**kw)
                else:
                    with self.assertRaises(app.Fail) as failure:
                        app.job_upload(**kw)
                    self.assertEqual(failure.exception.code, error, failure.exception.detail)
                    self.failure = failure.exception
            finally:
                stdout.done.set()
                self.remembered = app.CFG.get('sendIpv4')
                self.ps5 = app.JOB.get('ps5')
        return stages.call_args_list, [c.args[0] for c in logged.call_args_list], spawn.call_args.kwargs['env']


@unittest.skipUnless(ipv6_loopback(), 'needs an IPv6 loopback address')
class SimulatedPS5(Upload):
    """tests/sendback_sim.py's PS5 scenarios, end to end: the real dt_source, then the real job_upload over its lines."""
    SCALE = 20

    def run_sim(self, name):
        r = sim.ps5_run(name, self.SCALE)
        self.assertEqual(r['outcome'], sim.PS5_SCENARIOS[name][3], '\n'.join(r['lines'][-40:]))
        return r

    def test_ipv6_stall_falls_back_to_ipv4_and_the_files_arrive(self):
        r = self.run_sim('v6_stall_fallback')
        self.assertEqual([kind for kind, _ in r['answers']], ['extended', 'legacy', 'legacy'])
        self.assertEqual(r['answers'][1:], [('legacy', '127.0.0.1')] * 2)      # the IPv4 address the PS5 reached
        self.assertEqual(r['data_targets'], ['IPv4', 'IPv4'])
        self.assertEqual(r['closed_by_save_garage'], 1)                        # the try that stalled was ended
        self.assertEqual(r['files'], sorted(sim.PS5_FILES))
        events = [json.loads(l[len('[fallback] '):]) for l in r['lines'] if l.startswith('[fallback] ')]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['to'], 'ipv4')
        # the same lines through the engine: the switch said and remembered, then a send-back that ends well
        lines = [l for l in r['lines'] if 'gfp5 chunk' not in l.lower()]
        stages, logs, env = self.upload(lines, paths=SIM_PATHS)
        self.assertEqual(stages[-1].args, ('uploaded',))
        hints = [c.kwargs.get('hint') for c in stages]
        self.assertIn({'code': 'ipv4_fallback', 'platform': sys.platform}, hints)
        self.assertTrue(any(l.startswith('No data connection came 1 s after the PS5 was told to fetch the save over '
                                         'IPv6') and 'switched this send to IPv4' in l for l in logs), logs)
        self.assertIn('The PS5 opened its data connection over IPv4 after the switch.', logs)
        self.assertIn('The PS5 asked for the newer kind of answer and got the older one (the IPv4 fallback): its data '
                      'comes over IPv4.', logs)
        self.assertEqual(self.remembered, {CONSOLE['hostId']: {'at': self.remembered[CONSOLE['hostId']]['at'],
                                                               'worked': True}})
        self.assertNotIn('DT_FORCE_LEGACY', env)
        self.assertFalse([l for l in logs if '—' in l])

    def test_no_ipv4_path_no_switch(self):
        r = self.run_sim('v6_stall_no_ipv4')
        events = [json.loads(l[len('[fallback] '):]) for l in r['lines'] if l.startswith('[fallback] ')]
        self.assertEqual([e['to'] for e in events], [None])
        self.assertEqual((r['data_targets'], r['closed_by_save_garage']), ([], 0))
        stages, logs, env = self.upload(Lines(r['lines'], hold=False), error='upload_failed')
        self.assertIn({'code': 'ipv6_data_unreached', 'platform': sys.platform}, [c.kwargs.get('hint') for c in stages])
        self.assertTrue(any('no IPv4 address to switch to' in l for l in logs))
        self.assertIsNone(self.remembered)

    def test_the_remembered_ipv4_send_starts_on_ipv4(self):
        r = self.run_sim('v4_remembered')
        self.assertEqual([kind for kind, _ in r['answers']], ['legacy', 'legacy'])
        lines = [l for l in r['lines'] if 'gfp5 chunk' not in l.lower()]
        cfg = {'sendIpv4': {CONSOLE['hostId']: {'at': 1, 'worked': False}}}
        stages, logs, env = self.upload(lines, paths=SIM_PATHS, cfg=cfg)
        self.assertEqual(env.get('DT_FORCE_LEGACY'), '1')
        self.assertTrue(any(l.startswith('Sending over IPv4 for this PS5') for l in logs[:3]), logs[:3])
        self.assertEqual(stages[-1].args, ('uploaded',))
        self.assertEqual(self.remembered[CONSOLE['hostId']]['worked'], True)


class Fallback(unittest.TestCase):
    """dt_source's side, with the sockets stubbed."""

    def setUp(self):
        reset_dt()
        self.addCleanup(reset_dt)

    def sock(self, peer, own):
        s = Mock()
        s.getpeername.return_value = peer
        s.getsockname.return_value = own
        return s

    def test_the_ipv4_address_is_the_one_the_ps5_reached(self):
        self.assertEqual(dt_source.control_ipv4(self.sock(('192.168.1.20', 5000), ('192.168.1.5', 1004))),
                         dt_source.ipv4_mapped('192.168.1.5'))
        self.assertEqual(dt_source.control_ipv4(self.sock(('::ffff:192.168.1.20', 5000, 0, 0), ('::ffff:192.168.1.5', 1004, 0, 0))),
                         dt_source.ipv4_mapped('192.168.1.5'))
        self.assertIsNone(dt_source.control_ipv4(self.sock(('fe80::2%4', 5000, 0, 4), ('fe80::1%4', 1004, 0, 4))))
        broken = Mock()
        broken.getpeername.side_effect = OSError('not connected')
        self.assertIsNone(dt_source.control_ipv4(broken))

    def due(self, sock, seconds=0.05):
        out = []
        with patch('builtins.print', side_effect=lambda *a, **k: out.append(' '.join(map(str, a)))):
            timer = dt_source.arm_v4_fallback(sock, bytes.fromhex('fe80' + '00' * 13 + '01'), seconds=seconds)
            if timer:
                timer.join(2)
        return timer, out

    def test_a_stall_switches_to_ipv4_and_ends_the_try(self):
        sock = self.sock(('192.168.1.20', 5000), ('192.168.1.5', 1004))
        timer, out = self.due(sock)
        self.assertTrue(dt_source.V4_FALLBACK['on'])
        self.assertEqual(dt_source.V4_FALLBACK['address'], dt_source.ipv4_mapped('192.168.1.5'))
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)
        self.assertEqual(json.loads(out[0][len('[fallback] '):]),
                         {'issue': 'ipv6_stall', 'advertised': 'link-local', 'seconds': 0, 'to': 'ipv4'})
        self.assertEqual(app.upload_fallback_event(out[0])['to'], 'ipv4')
        self.assertIsNone(dt_source.arm_v4_fallback(sock, bytes(16)))          # once switched, nothing more to watch

    def test_a_data_connection_in_time_keeps_ipv6(self):
        sock = self.sock(('192.168.1.20', 5000), ('192.168.1.5', 1004))
        with patch('builtins.print'):
            timer = dt_source.arm_v4_fallback(sock, bytes(16), seconds=0.1)
            dt_source.V4_FALLBACK['since'] = None                              # what data_server does on a connection
            timer.join(2)
        self.assertFalse(dt_source.V4_FALLBACK['on'])
        sock.shutdown.assert_not_called()

    def test_no_ipv4_path_says_so_and_keeps_the_try(self):
        sock = self.sock(('fe80::2%4', 5000, 0, 4), ('fe80::1%4', 1004, 0, 4))
        timer, out = self.due(sock)
        self.assertFalse(dt_source.V4_FALLBACK['on'])
        sock.shutdown.assert_not_called()
        self.assertIsNone(app.upload_fallback_event(out[0])['to'])

    def test_off_when_pinned_or_turned_off(self):
        sock = self.sock(('192.168.1.20', 5000), ('192.168.1.5', 1004))
        with patch.object(dt_source, 'ADDRESS_PINNED', True):
            self.assertIsNone(dt_source.arm_v4_fallback(sock, bytes(16)))
        with patch.dict(dt_source.os.environ, {'DT_NO_V4_FALLBACK': '1'}):
            self.assertIsNone(dt_source.arm_v4_fallback(sock, bytes(16)))

    def test_the_wait_counts_from_the_first_unanswered_answer(self):
        # a PS5 that asks again every few seconds (issue #56) doesn't put the switch off for ever
        sock = self.sock(('192.168.1.20', 5000), ('192.168.1.5', 1004))
        with patch('builtins.print'):
            first = dt_source.arm_v4_fallback(sock, bytes(16), seconds=0.2)
            time.sleep(0.1)
            again = dt_source.arm_v4_fallback(sock, bytes(16), seconds=0.2)
            t0 = time.monotonic()
            again.join(2)
            first.join(2)
        self.assertLess(time.monotonic() - t0, 0.18)
        self.assertTrue(dt_source.V4_FALLBACK['on'])
        sock.shutdown.assert_called_once()

    def test_the_answer_after_the_switch_is_the_legacy_one(self):
        records = [b'', struct.pack('<BBHIQ', 0x93, 7, 0x140, 0, 88)]
        body = bytearray(88)
        struct.pack_into('<I', body, 44, 3)
        body[52:56] = dt_source.EXTENDED_FLAG
        records += [bytes(body), struct.pack('<BBHIQ', 0x92, 8, 0x140, 0, 0)]
        sent = []
        dt_source.V4_FALLBACK.update(on=True, address=dt_source.ipv4_mapped('10.0.0.9'))
        sock = self.sock(('192.168.1.20', 5000), ('192.168.1.5', 1004))
        with patch.object(dt_source, 'recv_exact', return_value=bytes(64)), \
                patch.object(dt_source, 'derive_session', return_value=(b'k', b'k', b'n', b'n')), \
                patch.object(dt_source, 'recv_record', side_effect=lambda *a: records.pop(0)), \
                patch.object(dt_source, 'send_command_record', side_effect=lambda s, k, n, q, d: sent.append(d)), \
                patch.object(dt_source, 'arm_v4_fallback') as arm, patch('builtins.print'):
            dt_source.serve_command(sock, 'oracle', 0, Mock(), {})
        info = sent[1]
        self.assertEqual(struct.unpack_from('<H', info, 16)[0], 1)              # the legacy layout
        self.assertEqual(info[48:64], dt_source.ipv4_mapped('192.168.1.5'))      # the address this PS5 reached
        arm.assert_not_called()


class EngineFallback(Upload):
    FALLBACK = '[fallback] {"issue": "ipv6_stall", "advertised": "link-local", "seconds": 20, "to": "ipv4"}'

    def test_the_switch_is_said_and_remembered(self):
        lines = ['[tcp] connection from (\'192.168.1.20\', 5000)', '[compat] the PS5 asked for the newer console info',
                 '[compat] console info advertises data address IPv6 link-local fe80::1 port 1005', self.FALLBACK,
                 '[cmd] session ended: connection closed after 0/24 bytes']
        stages, logs, env = self.upload(lines, error='upload_failed')
        self.assertEqual(stages[-1].kwargs, {'hint': {'code': 'ipv4_fallback', 'platform': sys.platform}})
        self.assertIn("No data connection came 20 s after the PS5 was told to fetch the save over IPv6 (this computer's "
                      "link-local address). Save Garage ended that try and switched this send to IPv4, and remembers "
                      "IPv4 for this PS5. If the PS5 shows an error, pick Save Garage on it again.", logs)
        self.assertEqual(self.remembered[CONSOLE['hostId']]['worked'], False)

    def test_a_remembered_ipv4_that_never_worked_is_forgotten_when_it_fails_again(self):
        cfg = {'sendIpv4': {CONSOLE['hostId']: {'at': 1, 'worked': False}}}
        lines = ['[tcp] connection from (\'192.168.1.20\', 5000)',
                 '[compat] IPv4 send-back: the PS5 asked for the newer console info and gets the legacy one',
                 '[compat] console info advertises data address IPv4 192.168.1.5 port 1005',
                 '[cmd] session ended: connection closed after 0/24 bytes']
        stages, logs, env = self.upload(lines, error='upload_failed', cfg=cfg)
        self.assertEqual(env['DT_FORCE_LEGACY'], '1')
        self.assertFalse(self.remembered)
        self.assertTrue(any(l.startswith('The PS5 opened no data connection over IPv4 either') for l in logs))

    def test_a_remembered_ipv4_that_worked_stays(self):
        cfg = {'sendIpv4': {CONSOLE['hostId']: {'at': 1, 'worked': True}}}
        lines = ['[compat] console info advertises data address IPv4 192.168.1.5 port 1005']
        self.upload(lines, error='upload_failed', cfg=cfg)
        self.assertEqual(self.remembered, cfg['sendIpv4'])

    def test_global_ipv6_asked_for_wins_over_the_remembered_ipv4(self):
        cfg = {'sendIpv4': {CONSOLE['hostId']: {'at': 1, 'worked': True}}}
        # this computer has a global IPv6 address on the adapter facing the PS5, so the asked-for global answer is used
        with patch.object(app, 'computer_ipv6', return_value={'adapter': 'Wi-Fi', 'global': True, 'linkLocal': True}):
            stages, logs, env = self.upload([], error='upload_failed', cfg=cfg, global_ipv6=True)
        self.assertNotIn('DT_FORCE_LEGACY', env)
        self.assertEqual(env['DT_ADVERTISE'], 'global')

    def test_global_ipv6_asked_for_without_a_global_address_uses_the_normal_answer(self):
        # youri041202: Send over global IPv6 on, but no global IPv6 on the network, so no dead 'global' address is
        # advertised; it still does not fall back to the remembered IPv4 (the player asked for IPv6)
        cfg = {'sendIpv4': {CONSOLE['hostId']: {'at': 1, 'worked': True}}}
        with patch.object(app, 'computer_ipv6', return_value={'adapter': 'Wi-Fi', 'global': False, 'linkLocal': True}):
            stages, logs, env = self.upload([], error='upload_failed', cfg=cfg, global_ipv6=True)
        self.assertNotIn('DT_FORCE_LEGACY', env)
        self.assertNotIn('DT_ADVERTISE', env)
        self.assertTrue(any('has no main (global) IPv6 address' in l for l in logs), logs)

    def test_nothing_from_the_ps5_ends_the_send(self):
        with patch.object(app, 'UPLOAD_IDLE', 0.3):
            t0 = time.monotonic()
            self.upload(Lines(['[ddp] listening on UDP 1006', '[ddp] 192.168.1.20: SRCH'], hold=True),
                        error='upload_no_ps5')
            self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual(self.failure.detail, 'nothing from the PS5 for 0 min; the PS5 searched for Save Garage but '
                                              'never connected')
        self.assertEqual(self.ps5, 'search')

    def test_a_connected_ps5_that_goes_quiet_before_the_data_ends_too(self):
        with patch.object(app, 'UPLOAD_IDLE', 0.3):
            self.upload(Lines(['[tcp] connection from (\'192.168.1.20\', 5000)'], hold=True), error='upload_no_ps5')
        self.assertTrue(self.failure.detail.endswith('the PS5 connected, but never opened the data connection'))

    def test_cancel_ends_as_cancelled(self):
        app.CANCEL.set()
        self.upload(['[tcp] connection from (\'192.168.1.20\', 5000)'], error='cancelled')

    def test_the_note_lines(self):
        self.assertIsNone(app.upload_fallback_event('[fallback] not json'))
        self.assertIsNone(app.upload_fallback_event('[network] {"issue": "local_ipv6"}'))
        self.assertIsNone(app.data_address_note('[compat] no data connection 20 s after the IPv6 answer: this try ends, '
                                                'and the next answer gives this PC\'s IPv4 data address'))
        self.assertEqual(app.idle_detail(20, None), 'nothing from the PS5 for 20 min; no PS5 connected')


class StaleJob(unittest.TestCase):
    def setUp(self):
        for ctx in (patch.dict(app.JOB), patch.dict(app.JOB_THREAD), patch.object(app, 'kill_proc')):
            self.kill = ctx.__enter__()
            self.addCleanup(ctx.__exit__, None, None, None)
        self.addCleanup(app.CANCEL.clear)

    def running(self, **kw):
        app.JOB.update({'id': 41, 'kind': 'upload', 'status': 'running', 'stage': 'waiting_console', 'log': [],
                        'error': None, 'activeMono': time.monotonic(), 'ps5': None, **kw})

    def test_a_job_whose_worker_is_gone_is_ended(self):
        self.running()
        dead = threading.Thread(target=lambda: None)
        dead.start()
        dead.join()
        app.JOB_THREAD.update(t=dead, id=41)
        self.assertEqual(app.reap_stale_job(), 'job_lost')
        self.assertEqual(app.JOB['status'], 'error')
        self.assertEqual(app.JOB['error'], {'code': 'job_lost', 'detail': 'the task stopped without finishing (at waiting_console)'})
        self.assertIn('ended by the stale-task check', app.JOB['log'][-1]['m'])
        self.kill.assert_called_once()

    def test_a_send_waiting_far_too_long_is_ended(self):
        self.running(ps5='control')
        alive = threading.Event()
        t = threading.Thread(target=alive.wait, args=(5,))
        t.start()
        self.addCleanup(alive.set)
        app.JOB_THREAD.update(t=t, id=41)
        self.assertIsNone(app.reap_stale_job())                                 # just now: nothing to do
        later = time.monotonic() + app.UPLOAD_IDLE + app.STALE_GRACE + 60
        self.assertEqual(app.reap_stale_job(now=later), 'upload_no_ps5')
        self.assertTrue(app.JOB['error']['detail'].endswith('the PS5 connected, but never opened the data connection'))
        self.assertTrue(app.CANCEL.is_set())

    def test_a_long_task_elsewhere_is_left_alone(self):
        self.running(stage='encrypting')
        app.JOB_THREAD.update(t=None, id=None)
        self.assertIsNone(app.reap_stale_job(now=time.monotonic() + 10 ** 6))
        self.assertEqual(app.JOB['status'], 'running')

    def test_a_job_whose_thread_is_stopped_still_ends(self):
        class Stopped(BaseException):
            pass

        def fn():
            raise Stopped()
        for ctx in (patch.object(app, 'line_turn_end'), patch.object(app.LINE, 'warm')):
            ctx.__enter__()
            self.addCleanup(ctx.__exit__, None, None, None)
        app.JOB.update(status='idle', log=[])
        app.start_job('upload', fn)
        deadline = time.time() + 5
        while app.JOB['status'] == 'running' and time.time() < deadline:
            time.sleep(0.01)
        self.assertEqual(app.JOB['status'], 'error')
        self.assertEqual(app.JOB['error']['code'], 'job_lost')

    def test_a_worker_back_after_the_check_changes_nothing(self):
        go = threading.Event()

        def fn():
            go.wait(5)
            raise app.Fail('upload_failed', 'process ended')
        for ctx in (patch.object(app, 'line_turn_end'), patch.object(app.LINE, 'warm')):
            ctx.__enter__()
            self.addCleanup(ctx.__exit__, None, None, None)
        app.JOB.update(status='idle', log=[])
        app.start_job('upload', fn)
        with app.LOCK:
            app.JOB.update(stage='waiting_console', activeMono=time.monotonic() - 10 ** 5)
        self.assertEqual(app.reap_stale_job(), 'upload_no_ps5')
        go.set()
        app.JOB_THREAD['t'].join(5)
        self.assertEqual(app.JOB['error']['code'], 'upload_no_ps5')


class Page(unittest.TestCase):
    NEW = [
        'The PS5 didn’t fetch the save over IPv6, so Save Garage switched to IPv4.',
        'The PS5 was told to fetch the save from this computer’s IPv6 address and didn’t connect within 20 seconds. Save Garage ended that try and now gives the PS5 its IPv4 address. It remembers this for this PS5.',
        'If the PS5 shows an error, choose OK, then search again on the PS5 and select Save Garage. Keep this page open.',
        'On a Mac, open System Settings, then Network, then Firewall, then Options, and allow incoming connections for Save Garage (for the browser version, for Python). Also allow Local Network for it in Privacy & Security.',
        'The PS5 found Save Garage but hasn’t connected to it.',
        'The PS5 connected, then stopped before the save.',
        'No PS5 has connected yet.',
        'The usual causes:',
        'The PS5 isn’t on the same network as this computer.',
        'No VPN on this computer.',
        'A firewall on this computer.',
        'Allow Save Garage through the firewall or antivirus on this computer for private networks.',
        'IPv6.',
        'On the PS5: Settings, then System, then System Software, then Data Transfer. Pick Save Garage when it appears.',
        'Nothing came from the PS5 for 20 minutes, so Save Garage stopped waiting. Your edits are still on this computer.',
        'This task stopped without finishing, so Save Garage ended it. Nothing was lost. Try again.',
        'The PS5 didn’t connect',
        'No VPN on this computer, and a cable helps.',
        'Allow Save Garage through the firewall on this computer.',
        'On a Mac: System Settings, then Network, then Firewall. Allow Local Network for it too.',
        'The task stopped',
        'On for this PS5: Save Garage switched to IPv4 by itself when a send over IPv6 got no data connection. Turn it off to try IPv6 again.',
        'To change this now, choose Cancel on the send first.',
    ]

    def test_every_new_text_is_on_the_page_and_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        transfer = re.search(r"const PS5_TRANSFER = '([^']*)'", JS)[1]
        for text in self.NEW:
            self.assertIn(text.replace(transfer, '${esc(PS5_TRANSFER)}'), JS)
            self.assertNotIn('—', text)
            key = re.sub(r'\b20\b', '{0}', text)
            for code, table in LANGS.items():
                self.assertTrue(table.get(key) or table.get(text), '%s: %s' % (code, text))
                self.assertNotIn('—', table.get(key) or table.get(text))

    def test_cancel_is_offered_while_the_ps5_is_connected(self):
        cancel = next(l for l in JS.splitlines() if 'data-act="cancel"' in l and 'waiting_console' in l)
        self.assertIn("'console_connected'", cancel)

    def test_the_ipv4_switch_shows_the_remembered_choice_and_can_forget_it(self):
        self.assertIn("${S.ipv4 || st.console?.sendIpv4 ? 'checked' : ''}", JS)
        self.assertIn("api('/api/upload/ipv4', {on: false})", JS)
        self.assertIn('${uploadWaitHelp(job)}', JS)
        self.assertIn("hint?.code === 'ipv4_fallback'", JS)


if __name__ == '__main__':
    unittest.main()
