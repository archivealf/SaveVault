"""The link to the Xbox app and Run as administrator, 1.57.0.

GitHub #264 (AsWePass, KarmaNyx, Save Garage 1.56.0): "ListContainers: network failure (OSError)" on Download and the
same at Send. Both got past it by running Save Garage as administrator. The OSError was the write to the broker's pipe
failing (the broker had already stopped) on the first request after the link sat unused (Connect, then Download;
editing, then Send). 1.57.0 starts a new broker then (test_xbox_net_157); this adds:
- the failure's details say whether Save Garage runs as administrator (and whether the broker did);
- a lost link says what became of the broker: how long the link sat unused, and whether the broker ended itself (its
  state file, complete, with what it threw) or its process ended without a word;
- when the link kept stopping even on a new link each try, the card's last step on Windows is to start Save Garage once
  with Run as administrator, unless the details say it already runs that way.
Also jaycippedits (Discord, 1.56.0): Open Xbox app with no Xbox app installed was "Problem: internal ...
FileNotFoundError(2, ...)"; now xbox_app_not_found, naming what Windows couldn't open.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
import json
import re
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import test_problem_cards as PC                           # noqa: E402
import test_xbox_net_157 as NET                           # noqa: E402
from xbox_cloud import errors, native_bridge               # noqa: E402
from xbox_cloud.common import LinkLost, ToolError          # noqa: E402
from xbox_cloud.controller import Controller               # noqa: E402

app = TX.app
ROOT = Path(__file__).resolve().parents[1]
ADMIN_STEP = 'If it keeps failing, close Save Garage and start it once with Run as administrator.'
ADMIN_HOW = ('Right-click Save Garage on the desktop or in the Start menu, then choose Run as administrator. '
             'In the Start menu it can be under More.')


class AdminLine(unittest.TestCase):
    def test_off_windows_it_cannot_tell(self):
        self.assertIsNone(native_bridge.elevated())
        self.assertIsNone(native_bridge.process_state(1234))
        self.assertEqual(native_bridge.admin_line(), 'Save Garage as administrator: unknown')

    def test_each_answer(self):
        for value, word in ((True, 'yes'), (False, 'no'), (None, 'unknown')):
            with patch.object(native_bridge, 'elevated', lambda v=value: v):
                self.assertEqual(native_bridge.admin_line(), 'Save Garage as administrator: ' + word)

    def test_the_brokers_own_answer_when_it_gave_one(self):
        with patch.object(native_bridge, 'elevated', lambda: False):
            broker = SimpleNamespace(state={'xuid': '1', 'elevated': False})
            self.assertEqual(native_bridge.admin_line(broker),
                             'Save Garage as administrator: no; Xbox app link as administrator: no')
            for odd in ({}, {'elevated': 'yes'}, None):           # an older broker, or nonsense: left out
                self.assertEqual(native_bridge.admin_line(SimpleNamespace(state=odd)), 'Save Garage as administrator: no')

    def test_a_failed_xbox_job_logs_it(self):
        c = Controller(app)
        logs = []
        fake_os = SimpleNamespace(name='nt', startfile=lambda p: None)

        def lost():
            raise errors.NetFailure('link', 'ListContainers', 'OSError, errno 22', 3, 'a new link to the Xbox app for each try')
        with patch('xbox_cloud.controller.os', fake_os), patch.object(app, 'start_job', lambda kind, fn: fn()), \
             patch.object(app, 'log', logs.append), patch.object(native_bridge, 'elevated', lambda: False), \
             patch.object(c, 'download', lost):
            with self.assertRaises(app.Fail) as e:
                c.dispatch('download', {})
        self.assertEqual(e.exception.code, 'xbox_broker_closed')
        self.assertIn('Save Garage as administrator: no', logs)

    def test_a_log_that_fails_never_hides_the_error(self):
        c = Controller(app)
        fake_os = SimpleNamespace(name='nt', startfile=lambda p: None)

        def boom(*a):
            raise RuntimeError('x')
        with patch('xbox_cloud.controller.os', fake_os), patch.object(app, 'start_job', lambda kind, fn: fn()), \
             patch.object(native_bridge, 'admin_line', boom), \
             patch.object(c, 'download', lambda: (_ for _ in ()).throw(ToolError('xbox_signed_out'))):
            with self.assertRaises(app.Fail) as e:
                c.dispatch('download', {})
        self.assertEqual(e.exception.code, 'xbox_signed_out')


class LossNote(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.job = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def broker(self, pipe, state=None, pid=4242, used=0.0):
        b = NET.make_broker(pipe)
        b.job, b.pid, b.used = self.job, pid, used
        if state is not None:
            (self.job / 'state.json').write_text(json.dumps(state), 'utf-8')
        return b

    def lost(self, b):
        with self.assertRaises(LinkLost) as e:
            b.exchange({'command': 'http', 'method': 'GET', 'url': 'x'})
        return e.exception

    def test_a_broker_that_ended_itself_says_what_it_threw(self):
        state = {'ready': True, 'complete': True, 'errorType': 'System.IO.IOException', 'hresult': '0x80131620',
                 'errorLine': 240, 'xuid': '1000', 'gamertag': 'Tester'}
        with patch.object(native_bridge.time, 'monotonic', lambda: 245.4):
            e = self.lost(self.broker(NET.Pipe(fail_write=OSError(22, 'Invalid argument')), state))
        self.assertFalse(e.sent)
        self.assertEqual(e.kind, 'OSError, errno 22; unused for 245 s; the broker ended itself '
                                 '(System.IO.IOException 0x80131620 at line 240)')
        self.assertNotIn('Tester', e.kind)

    def test_a_broker_whose_process_ended_without_a_word(self):
        state = {'ready': True, 'complete': False, 'pid': 4242}
        with patch.object(native_bridge, 'process_state', lambda pid: 'ended' if pid == 4242 else None):
            e = self.lost(self.broker(NET.Pipe(fail_write=OSError(22, 'x')), state, used=None))
        self.assertEqual(e.kind, "OSError, errno 22; the broker's process ended without finishing (closed from outside, or crashed)")

    def test_a_broker_that_is_stopping_gets_a_moment_to_say_so(self):
        pipe = NET.Pipe(fail_read=OSError(22, 'x'))
        b = self.broker(pipe, {'ready': True, 'complete': False}, used=None)
        waits = []

        def wait(s):                    # the broker writes its state during the pause
            waits.append(s)
            (self.job / 'state.json').write_text(json.dumps({'complete': True}), 'utf-8')
        with patch.object(native_bridge, 'process_state', lambda pid: 'running'), patch.object(native_bridge.time, 'sleep', wait):
            e = self.lost(b)
        self.assertTrue(e.sent)
        self.assertEqual(waits, [native_bridge.LOSS_GRACE])
        self.assertEqual(e.kind, 'OSError, errno 22; the broker ended itself, with no error')

    def test_a_broker_that_still_runs(self):
        with patch.object(native_bridge, 'process_state', lambda pid: 'running'), patch.object(native_bridge.time, 'sleep', lambda s: None):
            e = self.lost(self.broker(NET.Pipe(fail_read=OSError(22, 'x')), {'ready': True}, used=None))
        self.assertEqual(e.kind, "OSError, errno 22; the broker's process is still running")

    def test_nothing_known_adds_nothing(self):
        b = NET.make_broker(NET.Pipe(fail_write=OSError(22, 'x')))   # no session folder, no process id, never used
        self.assertEqual(self.lost(b).kind, 'OSError, errno 22')

    def test_an_answer_marks_the_link_used(self):
        b = NET.make_broker(NET.Pipe())
        b.used = None
        with patch.object(native_bridge.time, 'monotonic', lambda: 77.0):
            b.exchange({'command': 'http', 'method': 'GET', 'url': 'https://titlestorage.xboxlive.com/connectedstorage/x?maxItems=1'})
        self.assertEqual(b.used, 77.0)

    def test_the_failure_after_every_try_carries_it(self):
        pipes = [NET.Pipe(fail_write=OSError(22, 'Invalid argument')) for _ in range(3)]
        broker = NET.make_broker(*pipes)
        broker.used = None
        s, logs = NET.make_storage(broker)
        with patch.object(native_bridge, 'process_state', lambda pid: 'ended'):
            broker.pid = 7
            with self.assertRaises(errors.NetFailure) as e:
                s.list_containers()
        code, detail = errors.classify(e.exception)
        self.assertEqual(code, 'xbox_broker_closed')
        self.assertIn("ListContainers, try 1 of 3: lost the link to the Xbox app on this PC (OSError, errno 22; the broker's "
                      "process ended without finishing (closed from outside, or crashed)); starting the link", '\n'.join(logs))
        self.assertTrue(detail.endswith('3 tries, a new link to the Xbox app for each try'), detail)
        self.assertLess(len(detail), 300)                     # the job's error keeps 300 characters: the note survives


class BrokerScript(unittest.TestCase):
    def test_it_gives_its_process_id_and_elevation_when_ready(self):
        ps = (ROOT / 'engine/xbox_cloud/windows/native_storage_broker.ps1').read_text('utf-8')
        ready = ps[ps.index('$state.server_profile_verified = $true'):ps.index('$connecting = $pipe.WaitForConnectionAsync()')]
        self.assertIn('$state.pid = [int]$PID', ready)
        self.assertIn('WindowsBuiltInRole]::Administrator', ready)
        self.assertLess(ready.index('$state.pid'), ready.index('Save-State'))
        self.assertIn('try { $state.elevated', ready)          # never stops the broker

    def test_a_ready_state_gives_the_process_id(self):
        b = native_bridge.NativeBroker.__new__(native_bridge.NativeBroker)
        b.target, b.pipe_name = {'xuid': '1000'}, 'XboxSaveTransfer-' + '0' * 32
        for given, kept in ((4242, 4242), (True, None), ('4242', None), (-1, None), (None, None)):
            with tempfile.TemporaryDirectory() as d:
                ready = Path(d) / 'state.json'
                ready.write_text(json.dumps({'ready': True, 'xuid': '1000', 'server_profile_verified': True, 'pid': given}))
                with patch('builtins.open', lambda *a, **k: SimpleNamespace(readable=lambda: True)), \
                     patch.object(native_bridge.io, 'BufferedRWPair', lambda r, w, n: SimpleNamespace()):
                    b._connect(ready)
                self.assertEqual(b.pid, kept, given)
                self.assertIsNotNone(b.used)


@unittest.skipUnless(PC.shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    def cards(self):
        return PC.node("""
          const kept = 'ListContainers: lost the link to the Xbox app on this PC (OSError, errno 22); 3 tries, a new link to the Xbox app for each try';
          const x = (code, detail, os, log) => problemOf({code, detail, log: log || []}, {kind: 'xbox', os, retry: ['download', 'Try again']}).steps;
          console.log(JSON.stringify({
            win: x('xbox_broker_closed', kept, 'win', [{m: 'Save Garage as administrator: no'}]),
            unknown: x('xbox_broker_closed', kept, 'win'),
            inLog: x('xbox_broker_closed', 'x', 'win', [{m: 'FAIL xbox_broker_closed ' + kept}]),
            already: x('xbox_broker_closed', kept, 'win', [{m: 'Save Garage as administrator: yes'}]),
            once: x('xbox_broker_closed', 'AcquireLock: lost the link to the Xbox app on this PC (OSError); 1 try, not sent again: it may have reached Xbox cloud storage', 'win'),
            mac: x('xbox_broker_closed', kept, 'mac'),
            none: x('xbox_broker_closed', kept),
            other: x('xbox_network', kept, 'win'),
            notXbox: problemOf({code: 'xbox_broker_closed', detail: kept}, {kind: 'download', os: 'win'}).steps}));""")

    def test_on_windows_after_a_new_link_each_try(self):
        out = self.cards()
        for k in ('win', 'unknown', 'inLog'):
            self.assertEqual(out[k][-1], [ADMIN_STEP, ADMIN_HOW], k)
            self.assertEqual(out[k][:-1], out['mac'], k)                 # the card's own steps first, as they were
            self.assertEqual(sum(1 for s in out[k] if s == [ADMIN_STEP, ADMIN_HOW]), 1, k)

    def test_never_elsewhere(self):
        out = self.cards()
        for k in ('already', 'once', 'mac', 'none', 'other', 'notXbox'):
            self.assertNotIn(ADMIN_STEP, json.dumps(out[k], ensure_ascii=False), k)

    def test_no_command_to_paste(self):
        text = json.dumps([ADMIN_STEP, ADMIN_HOW])
        for word in ('PowerShell', 'cmd', 'iex', 'irm', 'Start-Process', 'runas'):
            self.assertNotIn(word, text)

    def test_the_xbox_flow_says_its_system(self):
        xb = PC.XB
        call = xb[xb.index('return P.card(e,{level,ctx:{'):]
        self.assertIn("os:cloud().supported?'win':''", call[:200])


class XboxAppNotFound(unittest.TestCase):
    """jaycippedits (Discord, 1.56.0): Open Xbox app gave "Problem: internal ... FileNotFoundError(2, 'The system cannot
    find the file specified')": Windows has no Xbox app for this Windows user. Now its own card, naming what Windows
    couldn't open."""
    def open_app(self, startfile):
        c = Controller(app)
        with patch('xbox_cloud.controller.os', SimpleNamespace(name='nt', startfile=startfile)):
            return c.dispatch('app', {})

    def test_a_missing_xbox_app_is_named(self):
        def missing(path):
            e = FileNotFoundError(2, 'The system cannot find the file specified')
            e.winerror = 2
            raise e
        with self.assertRaises(app.Fail) as e:
            self.open_app(missing)
        self.assertEqual(e.exception.code, 'xbox_app_not_found')
        self.assertEqual(e.exception.detail, 'Windows could not open the Xbox app (FileNotFoundError, errno 2, winerror 2): '
                                             r'shell:AppsFolder\Microsoft.GamingApp_8wekyb3d8bbwe!Microsoft.Xbox.App')

    def test_any_refusal_to_open_it(self):
        def refused(path):
            raise OSError(1155, 'No application is associated')
        with self.assertRaises(app.Fail) as e:
            self.open_app(refused)
        self.assertEqual(e.exception.code, 'xbox_app_not_found')

    def test_an_installed_app_opens(self):
        opened = []
        self.assertEqual(self.open_app(opened.append), {'opened': True})
        self.assertEqual(opened, [r'shell:AppsFolder\Microsoft.GamingApp_8wekyb3d8bbwe!Microsoft.Xbox.App'])

    def test_a_pipe_that_isnt_there_is_the_brokers_failure(self):
        b = native_bridge.NativeBroker.__new__(native_bridge.NativeBroker)
        b.target, b.pipe_name, b.job, b.used = {'xuid': '1000'}, 'XboxSaveTransfer-' + '0' * 32, None, None
        with tempfile.TemporaryDirectory() as d:
            ready = Path(d) / 'state.json'
            ready.write_text(json.dumps({'ready': True, 'xuid': '1000', 'server_profile_verified': True}))

            def gone(*a, **k):
                raise FileNotFoundError(2, 'No such file or directory')
            with patch('builtins.open', gone):
                with self.assertRaises(errors.CodedError) as e:
                    b._connect(ready)
        self.assertEqual(e.exception.code, 'xbox_broker_failed')       # start() tries once more
        self.assertIn('Could not open the broker pipe (FileNotFoundError, errno 2)', e.exception.detail)
        self.assertIn('xbox_broker_failed', native_bridge.RETRY_START)

    @unittest.skipUnless(PC.shutil.which('node'), 'Node.js is not installed')
    def test_the_card(self):
        out = PC.node("""console.log(JSON.stringify(problemOf({code: 'xbox_app_not_found',
          detail: 'Windows could not open the Xbox app (FileNotFoundError, errno 2, winerror 2): shell:AppsFolder\\\\Microsoft.GamingApp_8wekyb3d8bbwe!Microsoft.Xbox.App'},
          {kind: 'xbox', os: 'win'})));""")
        self.assertEqual(out['title'], 'Windows couldn’t find the Xbox app')
        self.assertNotEqual(out['key'], 'internal')
        text = json.dumps(out['steps'], ensure_ascii=False)
        self.assertIn('Gaming Services', text)
        self.assertIn('Microsoft Store', text)
        self.assertNotIn('PowerShell', text + out['why'])
        self.assertIn('Microsoft.GamingApp_8wekyb3d8bbwe', out['raw'])            # Show details names what was missing
        self.assertEqual(out['fix'], {'xboxAct': 'app', 'label': 'Open Xbox app'})

    def test_its_message_and_card_in_every_language(self):
        import test_xbox_errors
        message = test_xbox_errors.ui_errors()['xbox_app_not_found']
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        block = js[js.index('    xbox_app_not_found: {'):js.index('    xbox_app_missing: {')]
        keys = {message} | {k for k in re.findall(r"'([^']+)'", block) if ' ' in k}
        self.assertEqual(len(keys), 9)                  # title, why, 5 steps, the fix's label, the message
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('\u2014', d[k])


class Translations(unittest.TestCase):
    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertGreaterEqual(len(files), 12)
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for k in (ADMIN_STEP, ADMIN_HOW):
            self.assertIn("'%s'" % k, js)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in (ADMIN_STEP, ADMIN_HOW):
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('—', d[k], f.stem)
                self.assertIn('Save Garage', d[k], f.stem)
                self.assertNotIn('PowerShell', d[k], f.stem)


if __name__ == '__main__':
    unittest.main()
