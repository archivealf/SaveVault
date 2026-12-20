# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.0 (GitHub #333, jamjam915, 1.58.0, Windows, PS5): Send back ended with upload_failed and the card blamed the
network, but the send tool had stopped on "PermissionError: [Errno 13] Permission denied" while it waited for the PS5,
and the log didn't say what was refused. These tests run the real dt_source with a refusal at bind and at the opening
of its log, read its output the way job_upload does, and check:
- the send ends with send_permission, not upload_failed, with what was refused (the port, or the file, scrubbed) in the
  error and in the job's log, and the traceback's frames in the log too;
- the issue's own 1.58.0 output (no setup line) is send_permission too, and a port in use stays port_in_use;
- the card (ui/app.js sendPermCard) says nothing was sent and what was refused, has steps for the cause on each system,
  no network steps and no command to paste on Windows or a Mac, and every text of it is in all 14 languages."""
import json
import os
import subprocess
import sys
import tempfile
import shutil
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(Path(__file__).resolve().parent)]
import app  # noqa: E402
import test_problem_cards as cards  # noqa: E402  (its node() runs the page's problem cards under Node)

# the send tool with one step refused: bind on a port, or opening a file, as Windows refuses them (#333)
WRAPPER = r'''
import builtins, errno, os, socket, sys
sys.path[:0] = [sys.argv[1]]
what, target = sys.argv[2], sys.argv[3]
if what == 'bind':
    real_bind = socket.socket.bind
    def bind(self, address):
        if address[1] == int(target):
            e = PermissionError(errno.EACCES, 'An attempt was made to access a socket in a way forbidden by its access permissions')
            e.winerror = 10013
            raise e
        return real_bind(self, address)
    socket.socket.bind = bind
else:
    real_open = builtins.open
    def opened(file, *a, **k):
        if str(file) == target:
            raise PermissionError(errno.EACCES, 'Permission denied', str(file))
        return real_open(file, *a, **k)
    builtins.open = opened
sys.argv = ['poc.dt_source']
from poc import dt_source
dt_source.main()
'''


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def run_tool(what, target, log_path, ports):
    """The real dt_source's output, with what ('bind' or 'open') refused for target (a port, or a file's path)."""
    with tempfile.TemporaryDirectory() as d:
        script = Path(d) / 'refused_tool.py'
        script.write_text(WRAPPER, 'utf-8')
        env = dict(os.environ, DT_LOG=str(log_path), DT_PORT=str(ports[0]), DT_DATA_PORT=str(ports[1]),
                   DT_DISCOVERY_PORT=str(ports[2]), DT_ORACLE_HOST='127.0.0.1', DT_ORACLE_PORT='9', PYTHONUNBUFFERED='1')
        r = subprocess.run([sys.executable, '-u', str(script), str(ROOT / 'vendor'), what, str(target)], env=env, cwd=d,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    assert r.returncode != 0, r.stdout
    return r.stdout.splitlines(keepends=True)


class Engine(unittest.TestCase):
    def upload(self, lines):
        """job_upload over these lines of the send tool: the Fail it ends with, the job's log and its error for the page."""
        logged = []
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': [{'path': 'save0', 'size': 8}]}}))
            state = {'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '14.40'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'need_room', 'encrypt_for_send'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'key_service_state', return_value={'ready': True}))
            stack.enter_context(patch.object(app, 'log', side_effect=lambda m: logged.append(app.scrub(m))))
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=iter(lines))))
            with self.assertRaises(app.Fail) as failure:
                app.job_upload()
        return failure.exception, logged

    def page_error(self, fail):
        """What the page gets for this Fail (start_job's failed)."""
        with patch.dict(app.JOB, {'id': 99, 'status': 'idle', 'log': []}), patch.object(app, 'line_turn_end'), \
                patch.object(app.LINE, 'warm', create=True), patch.object(app, 'remember_stage_times'):
            def boom():
                raise fail
            done = __import__('threading').Event()
            with patch.object(app.threading, 'Thread', side_effect=lambda target, **k: SimpleNamespace(start=lambda: (target(), done.set()))):
                app.start_job('upload', boom)
            return dict(app.JOB['error'])

    def test_a_port_refused_at_bind(self):
        ports = [free_port(), free_port(), free_port()]
        with tempfile.TemporaryDirectory() as d:
            lines = run_tool('bind', ports[1], Path(d) / 'dt-source.log', ports)
        self.assertTrue(any(l.startswith(('[setup] ', '[dt] [setup] ')) for l in lines), lines)   # its prompt can come first
        self.assertTrue(any('Traceback (most recent call last)' in l for l in lines), lines)
        fail, logged = self.upload(lines)
        self.assertEqual(fail.code, 'send_permission')
        self.assertNotEqual(fail.code, 'upload_failed')
        refused = fail.info['refused']
        self.assertEqual((refused['kind'], refused['op'], refused['port'], refused['proto'], refused['role']), ('port', 'bind', ports[1], 'tcp', 'data'))
        self.assertEqual((refused['errno'], refused['winerror']), (13, 10013))
        self.assertIn('bind refused on port TCP %d (the data port): [Errno 13], [WinError 10013]' % ports[1], fail.detail)
        text = '\n'.join(logged)
        self.assertIn('The send tool on this computer was refused: bind refused on port TCP %d' % ports[1], text)
        self.assertIn('in open_data_listener', text)        # the traceback's frames are in the log now
        self.assertIn('in listen_socket', text)
        error = self.page_error(fail)
        self.assertEqual(error['code'], 'send_permission')
        self.assertEqual(error['refused']['port'], ports[1])
        self.assertEqual(error['refused']['kind'], 'port')

    def test_the_log_file_refused_at_open(self):
        ports = [free_port(), free_port(), free_port()]
        path = app.DATA / 'sessions' / 'sendperm-test' / 'upload' / 'dt-source.log'
        lines = run_tool('open', path, path, ports)
        self.assertFalse(path.exists())
        fail, logged = self.upload(lines)
        self.assertEqual(fail.code, 'send_permission')
        refused = fail.info['refused']
        self.assertEqual((refused['kind'], refused['op'], refused['role'], refused['errno']), ('file', 'open', 'log', 13))
        self.assertEqual(refused['path'], app.scrub(str(path)))
        self.assertTrue(refused['path'].startswith('<data>'), refused['path'])     # the data folder's path is scrubbed
        self.assertIn('open refused on file <data>', '\n'.join(logged))
        self.assertNotIn(str(app.DATA), '\n'.join(logged) + fail.detail)

    def test_the_issue_333_output_without_a_setup_line(self):
        lines = ['[oracle] deriving command and data keys via 127.0.0.1:9022\n',
                 '[dt] Traceback (most recent call last):\n',
                 '  File "main.py", line 85, in <module>\n',
                 '  File "poc\\dt_source.py", line 1118, in main\n',
                 'PermissionError: [Errno 13] Permission denied\n',
                 "[PYI-1738:ERROR] Failed to execute script 'main' due to unhandled exception!\n",
                 "Fatal Python error: _enter_buffered_busy: could not acquire lock for <_io.BufferedReader name='<stdin>'> at interpreter shutdown, possibly due to daemon threads\n"]
        fail, logged = self.upload(lines)
        self.assertEqual(fail.code, 'send_permission')
        self.assertEqual(fail.info['refused']['kind'], 'unknown')
        self.assertEqual(fail.info['refused']['errno'], 13)
        self.assertIn('File "poc\\dt_source.py", line 1118, in main', logged)          # the frames are kept

    def test_a_file_refused_in_a_session(self):
        lines = ['[tcp] connection from (\'192.0.2.7\', 50000)\n',
                 "[data] connection ended: PermissionError: [Errno 13] Permission denied: 'lib/SARC0001'\n",
                 '[cmd] session ended: connection closed\n']
        fail, logged = self.upload(lines)
        self.assertEqual(fail.code, 'send_permission')
        self.assertEqual(fail.info['refused']['kind'], 'file')
        self.assertTrue(fail.info['refused']['path'].endswith('SARC0001'))

    def test_other_ends_stay_as_they_were(self):
        busy = '[setup] ' + json.dumps({'op': 'bind', 'role': 'data', 'proto': 'tcp', 'port': 1005, 'address': '0.0.0.0', 'type': 'OSError',
                                        'errno': 10048, 'winerror': 10048, 'message': 'Only one usage of each socket address is normally permitted'})
        self.assertIsNone(app.send_denied(busy))
        fail, _ = self.upload([busy + '\n', 'OSError: [WinError 10048] Only one usage of each socket address\n'])
        self.assertEqual(fail.code, 'port_in_use')
        fail, _ = self.upload(['[dt] Traceback (most recent call last):\n', '  File "x", line 1, in main\n', 'ValueError: boom\n'])
        self.assertEqual(fail.code, 'upload_failed')
        self.assertIsNone(app.send_denied('[data] GFP5 chunk id=1 offset=13 bytes=13'))


DEFAULT_WHY = "problemOf({code: 'send_permission', detail: 'PermissionError: [Errno 13] Permission denied'}, {kind: 'upload', os: 'win', perm: true})"


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    def cards(self):
        """The card for every system and every kind of refusal."""
        return cards.node("""const out = {};
          for (const os of ['win', 'mac', 'linux', ''])
            for (const [k, r] of Object.entries({port: {kind: 'port', port: 1005, op: 'bind'}, file: {kind: 'file', path: '<data>/sessions/x/upload/dt-source.log'}, unknown: {kind: 'unknown'}, none: null}))
              out[os + '/' + k] = problemOf({code: 'send_permission', detail: 'bind refused on port TCP 1005 (the data port): [Errno 13], [WinError 10013] PermissionError',
                refused: r, log: [{m: 'The send tool on this computer was refused: bind refused on port TCP 1005 (the data port)'}]}, {kind: 'upload', os, firmware: '14.40', perm: true});
          out.old = problemOf({code: 'upload_failed', detail: 'process ended'}, {kind: 'upload', os: 'win'});
          out.html = problemCard(out['win/file']);
          console.log(JSON.stringify(out));""")

    def test_the_card(self):
        out = self.cards()
        old = out.pop('old')
        html = out.pop('html')
        network = [s for s in old['steps'] if 'guest Wi-Fi' in json.dumps(s)]
        self.assertTrue(network)                                    # what the old card said (#333)
        for name, p in out.items():
            steps = json.dumps(p['steps'])
            self.assertEqual(p['key'], 'send_permission', name)     # never the old card, nor the Linux port card
            self.assertTrue(p['why'].startswith('Nothing was sent, and your save is safe on this computer.'), name)
            self.assertIn('a cable or another Wi-Fi won’t help', p['why'])
            self.assertNotIn('guest Wi-Fi', steps, name)
            self.assertNotIn('14.40', steps, name)                  # the firmware note is the network card's
            self.assertNotRegex(steps + p['why'], r'(?i)powershell|netsh|net stop|cmd\.exe', name)
            if not name.startswith('linux/'):
                self.assertNotIn('sudo', steps, name)
            self.assertLessEqual(len(p['steps']), 5, name)
            self.assertEqual(p['fix'], {'act': 'upload', 'label': 'Send again'}, name)
            self.assertIn('Error code: send_permission', p['raw'])
            self.assertIn('bind refused on port TCP 1005', p['raw'])
        self.assertEqual(out['win/port']['title'], 'Windows blocked Save Garage’s send tool')
        self.assertEqual(out['mac/port']['title'], 'This computer blocked Save Garage’s send tool')
        self.assertIn('Windows refused Save Garage’s send tool access to network port 1005.', out['win/port']['why'])
        self.assertIn('Windows refused Save Garage’s send tool access to a file in its data folder.', out['win/file']['why'])
        self.assertIn('a network port or a file it needs', out['win/unknown']['why'])
        self.assertIn('a network port or a file it needs', out['win/none']['why'])
        win_port = json.dumps(out['win/port']['steps'])
        for words in ('Close every other copy of Save Garage, then restart the PC.', 'may be using port 1005', 'reserved the port',
                      'Hyper-V, WSL and Docker', 'Windows NAT service'):
            self.assertIn(words, win_port)
        win_file = json.dumps(out['win/file']['steps'])
        self.assertIn('antivirus', win_file)
        self.assertIn('Controlled folder access', win_file)
        self.assertNotIn('port', win_file)
        self.assertEqual(out['win/file']['refusedPath'], '<data>/sessions/x/upload/dt-source.log')
        self.assertIn('The file it was refused:', html)
        self.assertIn('<code dir="ltr" data-no-i18n>&lt;data&gt;/sessions/x/upload/dt-source.log</code>', html)
        self.assertIn('Local Network', json.dumps(out['mac/port']['steps']))
        self.assertIn('Files and Folders', json.dumps(out['mac/file']['steps']))
        self.assertIn('sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004', json.dumps(out['linux/port']['steps']))
        self.assertTrue(out['linux/port']['cmd'])
        self.assertIn('started once with sudo', json.dumps(out['linux/file']['steps']))

    def test_a_named_refusal_is_never_the_linux_port_card(self):
        out = cards.node("""console.log(JSON.stringify([
          problemOf({code: 'data_folder_denied', detail: "PermissionError(13, 'Permission denied')"}, {kind: 'download', os: 'win', perm: true}).key,
          problemOf({code: 'pair_failed', detail: 'PermissionError: [Errno 13] Permission denied'}, {kind: 'pair', os: 'linux', perm: true}).key]));""")
        self.assertEqual(out, ['data_folder_denied', 'permission'])

    def test_every_text_in_every_language(self):
        out = self.cards()
        out.pop('html')
        out.pop('old')
        tpl = (cards.between(cards.I18N, '  const NUM =', '  const SPLIT') + cards.between(cards.I18N, '  const SPLIT', '  const norm =')
               + cards.between(cards.I18N, '  const norm =', '  // the units a text') + cards.between(cards.I18N, '  // the units a text', '  // placeholders numbered')
               + cards.between(cards.I18N, '  // placeholders numbered', '\n  let lang'))
        texts = set()
        for p in out.values():
            texts.update([p['title'], p['why']] + [x for s in p['steps'] for x in (s if isinstance(s, list) else [s]) if not x.startswith('sudo ')])
        texts.add('The file it was refused:')
        texts.add(cards.node('console.log(JSON.stringify(ERR.send_permission))'))
        units = cards.node(tpl + 'console.log(JSON.stringify(%s.map(units)));' % json.dumps(sorted(texts)))
        self.assertEqual(len(cards.LANGS), 15)
        for text, keys in zip(sorted(texts), units):
            whole = keys[0]
            for code, d in cards.LANGS.items():
                # the page translates a text whole, or sentence by sentence (i18n.js tr)
                ok = bool(d.get(whole)) or all(d.get(k) for k in keys[1:]) and len(keys) > 1
                self.assertTrue(ok, (code, text))
                for k in keys:
                    if d.get(k):
                        self.assertNotIn('\u2014', d[k], (code, k))


if __name__ == '__main__':
    unittest.main()
