# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.58.0 (GitHub #305, userr377, Linux, 1.57.0): the "PS5 connected, but the transfer hasn't started" checklist
(renderStall) always ended with "turn on Send over IPv4", also when Send over IPv4 was on and the PS5, which asked for the
newer kind of answer (its data over IPv6), turned the IPv4 answer down. The checklist now takes its advice from what the
send shows:

- the engine says which answer the PS5 got (state.job.ps5Answer: 'newer', 'older' or 'legacy', from the transfer tool's
  lines) and, while a send-back runs, whether this computer has a main IPv6 address on the network it uses for the PS5
  (state.console.globalIpv6). What is sent doesn't change;
- IPv4 off and nothing says the PS5 needs IPv6: turn on Send over IPv4, as before;
- IPv4 on and the PS5 got the IPv4 answer to its IPv6 request and opened no data connection: IPv4 is the wrong switch,
  get a main IPv6 address (2 or 3...), the PS5 fully off and on, then IPv4 off and main IPv6 on;
- no main IPv6 address on this computer: said plainly.

The page's logic runs in node with the rest of the page stubbed."""
import json
import re
import shutil
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import nodescript  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NUM = re.compile(r'(?<![A-Za-z0-9.])[-+]?\$?\d(?:[\d,]*\d)?(?:\.\d+)?%?(?![A-Za-z0-9])')   # i18n.js's NUM

REFUSED = ('Send over IPv4 is already on, but this PS5 asks for the save over IPv6 and doesn’t take the IPv4 answer. '
           'IPv4 is the wrong switch for this PS5.')
NO_V6 = 'This computer has no main IPv6 address on the network it uses for the PS5.'
GET_V6 = ('This computer needs a main IPv6 address, one that starts with 2 or 3. To get one, set the network’s IPv6 to '
          'Automatic, turn IPv6 on in the router, plug this computer into your internet provider’s router, or use a phone '
          'hotspot.')
SWITCHES = ('Then choose Cancel here, turn Send over IPv4 off and Send over your main IPv6 address on under If sending '
            'fails, and send again.')
NEW = (REFUSED, NO_V6, GET_V6, SWITCHES, 'Send over your main IPv6 address')
# reused, already in every language
REUSED = ('Send over IPv4 is already on for this send-back.', 'This PS5 needs IPv6 on your network to take the save back.',
          'Back out of Data Transfer on the PS5, then turn the PS5 off fully and on again.',
          'Power, then Turn Off PS5. Not rest mode.',
          'After the change, choose Cancel here, turn on Send over your main IPv6 address under If sending fails, and send '
          'again.')
TURN_ON = 'If it still fails, turn on Send over IPv4 on the Send back step and try again.'
RESTART = 'Back out of Data Transfer on the PS5, then turn the PS5 off fully and on again.'


def key(text):
    n = iter(range(99))
    return NUM.sub(lambda m: '{%d}' % next(n), ' '.join(text.split()))


def block(start, end):
    a = JS.index(start)
    return JS[a:JS.index(end, a)]


class TheAnswer(unittest.TestCase):
    """ps5_answer: the transfer tool's line for the answer the PS5 got (vendor/poc/dt_source.py prints them)."""

    def test_each_line(self):
        for line, want in (('[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys', 'newer'),
                           ('[compat] IPv4 send-back: the PS5 asked for the newer console info and gets the legacy one', 'older'),
                           ('[compat] IPv4 fallback: the PS5 asked for the newer console info and gets the legacy one, so '
                            'its data comes over IPv4', 'older'),
                           ('[compat] pinned IPv4 data address: the PS5 asked for the newer console info and gets the '
                            'legacy one, so its data comes over IPv4 (as Send over IPv4)', 'older'),
                           ('[compat] legacy console info and data listener', 'legacy'),
                           ('[compat] console info advertises data address IPv4 192.0.2.10 port 1005', None),
                           ("[tcp] connection from ('192.0.2.2', 50000)", None), ('', None)):
            self.assertEqual(app.ps5_answer(line.lower()), want, line)

    def test_the_lines_are_the_transfer_tools(self):
        src = (ROOT / 'vendor' / 'poc' / 'dt_source.py').read_text('utf-8')
        for text in ('"[compat] the PS5 asked for the newer console info', '"[compat] IPv4 fallback: the PS5 asked',
                     '"[compat] IPv4 send-back: the PS5 asked', '"[compat] pinned IPv4 data address: the PS5 asked',
                     '"[compat] legacy console info'):
            self.assertIn(text, src)

    def test_a_new_job_starts_without_one(self):
        with patch.dict(app.JOB, {'status': 'idle', 'ps5Answer': 'older'}), patch.object(app.threading, 'Thread'), \
                patch.object(app, 'LINE'):
            app.start_job('upload', lambda: None)
            self.assertIsNone(app.JOB['ps5Answer'])


class TheSend(unittest.TestCase):
    """The real job_upload over a transfer tool's lines: the answer goes in state.job, nothing else changes."""

    def upload(self, lines, ipv4=False):
        cfg = {}
        with ExitStack() as stack:
            import tempfile
            directory = stack.enter_context(tempfile.TemporaryDirectory())
            up = Path(directory) / 'upload'
            up.mkdir()
            (up / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': [{'path': 'save0', 'size': 8}]}}))
            state = {'session': directory, 'console': {'hostId': 'AABBCCDDEEFF', 'host': '127.0.0.1', 'firmware': '14400005'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB, {'log': [], 'ps5Answer': None}))
            stack.enter_context(patch.dict(app.CFG, cfg))
            for k in ('sendIpv4', 'ipv6Answer'):
                app.CFG.pop(k, None)
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'save_config'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'ipv6_path', return_value=None))
            stack.enter_context(patch.object(app, 'log'))
            stack.enter_context(patch.object(app.time, 'sleep'))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=[l + '\n' for l in lines])))
            with self.assertRaises(app.Fail):
                app.job_upload(ipv4=ipv4)
            return app.JOB.get('ps5Answer'), spawn.call_args.kwargs['env']

    TCP = "[tcp] connection from ('192.0.2.2', 50000)"

    def test_ipv4_on_and_the_ps5_asked_for_ipv6(self):
        answer, env = self.upload([self.TCP, '[compat] IPv4 send-back: the PS5 asked for the newer console info and gets '
                                   'the legacy one', '[compat] console info advertises data address IPv4 192.0.2.10 port 1005'],
                                  ipv4=True)
        self.assertEqual(answer, 'older')
        self.assertEqual(env.get('DT_FORCE_LEGACY'), '1')                # the send itself is as before

    def test_the_newer_answer(self):
        answer, env = self.upload([self.TCP, '[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys'])
        self.assertEqual(answer, 'newer')
        self.assertNotIn('DT_FORCE_LEGACY', env)

    def test_a_ps5_that_asks_for_the_older_answer(self):
        self.assertEqual(self.upload([self.TCP, '[compat] legacy console info and data listener'], ipv4=True)[0], 'legacy')

    def test_nothing_said_nothing_set(self):
        self.assertIsNone(self.upload([self.TCP])[0])


class TheState(unittest.TestCase):
    """state.console.globalIpv6: only while a send-back runs, from computer_ipv6 (the same test as ipv6Path's)."""

    def state(self, job, net):
        con = {'hostId': 'AABBCCDDEEFF', 'host': '192.0.2.2', 'firmware': '14400005'}
        with ExitStack() as stack:
            stack.enter_context(patch.dict(app.STATE, {'console': con, 'slots': [], 'session': None}))
            stack.enter_context(patch.dict(app.JOB, job))
            for name in ('reap_stale_job', 'requeue_lost_decrypts'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'same_subnet', return_value=True))
            stack.enter_context(patch.object(app, 'ipv6_path', return_value=None))
            seen = stack.enter_context(patch.object(app, 'computer_ipv6', return_value=net))
            st = app.public_state()
        return st['console'], seen.call_count

    RUNNING = {'kind': 'upload', 'status': 'running', 'stage': 'console_connected', 'log': []}

    def test_while_a_send_back_runs(self):
        con, _ = self.state(self.RUNNING, {'adapter': 'wlp13s0', 'global': False, 'linkLocal': True})
        self.assertIs(con['globalIpv6'], False)
        con, _ = self.state(self.RUNNING, {'adapter': 'wlp13s0', 'global': True, 'linkLocal': True})
        self.assertIs(con['globalIpv6'], True)
        con, _ = self.state(self.RUNNING, None)                         # can't tell
        self.assertIn('globalIpv6', con)
        self.assertIsNone(con['globalIpv6'])

    def test_not_otherwise(self):
        for job in ({'kind': 'upload', 'status': 'done', 'stage': 'uploaded', 'log': []},
                    {'kind': 'download', 'status': 'running', 'stage': 'downloading', 'log': []},
                    {'kind': None, 'status': 'idle', 'stage': None, 'log': []}):
            con, calls = self.state(job, {'adapter': 'eth0', 'global': False, 'linkLocal': True})
            self.assertNotIn('globalIpv6', con, job)
            self.assertEqual(calls, 0, job)


class ThePage(unittest.TestCase):

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_in_node(self):
        script = r'''
let S = {}; const esc = s => String(s); const ic = n => '';
const helpLink = (g, e, t) => `<a data-help="${g}" data-entry="${e}">${t}</a>`; const guideLink = t => `<a data-guide="${t}"></a>`;
const AGAIN = 'Keep this page open. Search again on the PS5 and select Save Garage.';
const NW_CHECKS = [['Update Save Garage.'], ['Turn IPv6 on for the network adapter this computer uses.'],
  ['If it still fails, turn on Send over IPv4 on the Send back step and try again.']];
const box = {dataset: {}, innerHTML: ''}; const $$ = () => [box]; const keepLogs = () => () => {};   // its logs kept: test_logscroll_158
''' + block('  const STALL_MS = 60000;', '  // a job\'s error, or one a request ended with') + r'''
const card = (state, extra = {}) => {
  S = {stall: {id: 1, since: Date.now() - 61000}, state, ...extra};
  box.dataset = {}; box.innerHTML = ''; renderStall(); return box.innerHTML;
};
const st = (job = {}, con = {}) => ({job: {id: 1, kind: 'upload', status: 'running', stage: 'console_connected', ps5: 'control', ...job},
  console: {host: '192.0.2.2', sendIpv4: null, ipv6Path: null, ...con}});
const out = {};
out.early = (() => { S = {stall: {id: 1, since: Date.now() - 5000}, state: st()}; box.dataset = {}; renderStall(); return box.innerHTML; })();
out.off = card(st({ps5Answer: 'legacy'}));
out.offNone = card(st());
out.offNewer = card(st({ps5Answer: 'newer'}, {globalIpv6: false}));
out.onLegacy = card(st({ps5Answer: 'legacy'}), {ipv4: true});
out.onData = card(st({ps5Answer: 'older', ps5: 'data'}), {ipv4: true});
out.refusedNoV6 = card(st({ps5Answer: 'older'}, {globalIpv6: false}), {ipv4: true});
out.refusedUnknown = card(st({ps5Answer: 'older'}, {globalIpv6: null}), {ipv4: true});
out.refusedHasV6 = card(st({ps5Answer: 'older'}, {globalIpv6: true}), {ipv4: true});
// #302: both switches on, IPv4 wins
out.refusedBoth = card(st({ps5Answer: 'older'}, {globalIpv6: false}), {ipv4: true, globalIpv6: true});
// the automatic fallback switched this PS5 to IPv4 (remembered), and it still asks for IPv6
out.refusedRemembered = card(st({ps5Answer: 'older'}, {sendIpv4: {worked: false}, ipv6Path: {adapter: 'wlp13s0'}}));
// remembered IPv4, but main IPv6 forced for this send: IPv4 isn't on, so not "already on"
out.rememberedV6 = card(st({ps5Answer: 'newer'}, {sendIpv4: {worked: false}}), {globalIpv6: true});
// IPv4 off, and this PS5 is known to need IPv6 (ipv6Path, #286)
out.path = card(st({ps5Answer: 'newer'}, {ipv6Path: {adapter: 'wlp13s0'}, globalIpv6: false}));
out.pathData = card(st({ps5Answer: 'newer', ps5: 'data'}, {ipv6Path: {adapter: 'wlp13s0'}}));
out.kinds = [stallIpv4(st({ps5Answer: 'older'})), stallIpv4(undefined), stallIpv4({})];
console.log(JSON.stringify(out));
'''
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertEqual(o['early'], '')
        # IPv4 off, nothing says the PS5 turns it down: as before
        for k in ('off', 'offNone', 'offNewer', 'rememberedV6'):
            self.assertIn(TURN_ON, o[k], k)
            self.assertIn('Update Save Garage.', o[k], k)
            self.assertNotIn(REFUSED, o[k], k)
            self.assertNotIn(RESTART, o[k], k)
        # IPv4 on, the PS5 didn't turn it down (or opened a data connection): no "turn on", the list stays
        for k in ('onLegacy', 'onData'):
            self.assertNotIn(TURN_ON, o[k], k)
            self.assertIn('Send over IPv4 is already on for this send-back.', o[k], k)
            self.assertIn('Update Save Garage.', o[k], k)
            self.assertNotIn(REFUSED, o[k], k)
        # IPv4 on and turned down: the wrong switch, never "turn on Send over IPv4"
        for k in ('refusedNoV6', 'refusedUnknown', 'refusedHasV6', 'refusedBoth', 'refusedRemembered'):
            h = o[k]
            self.assertIn(REFUSED, h, k)
            self.assertNotIn(TURN_ON, h, k)
            self.assertNotIn('Send over IPv4 is already on for this send-back.', h, k)
            self.assertIn(RESTART, h, k)
            self.assertIn('Power, then Turn Off PS5. Not rest mode.', h, k)
            self.assertIn(SWITCHES, h, k)
            self.assertLess(h.index(RESTART), h.index(SWITCHES), k)      # Cancel takes the card away: it comes last
            self.assertIn('data-guide="ipv6"', h, k)
            self.assertIn('data-entry="nw"', h, k)
        self.assertIn(NO_V6, o['refusedNoV6'])
        self.assertIn(GET_V6, o['refusedNoV6'])
        self.assertLess(o['refusedNoV6'].index(NO_V6), o['refusedNoV6'].index(GET_V6))
        self.assertNotIn(NO_V6, o['refusedUnknown'])                     # can't tell: not said
        self.assertIn(GET_V6, o['refusedUnknown'])
        self.assertNotIn(NO_V6, o['refusedHasV6'])                       # it has one: only the switches and the restart
        self.assertNotIn(GET_V6, o['refusedHasV6'])
        self.assertIn(NO_V6, o['refusedRemembered'])                     # ipv6Path: no main IPv6 address there
        # IPv4 off, known to need IPv6: no IPv4 advice, the main IPv6 switch
        h = o['path']
        self.assertIn('This PS5 needs IPv6 on your network to take the save back.', h)
        self.assertIn(NO_V6, h)
        self.assertIn(GET_V6, h)
        self.assertIn(REUSED[-1], h)
        self.assertNotIn(TURN_ON, h)
        self.assertNotIn(REFUSED, h)
        self.assertNotIn(SWITCHES, h)
        self.assertIn(TURN_ON, o['pathData'])                            # a data connection came: not the IPv6 problem
        self.assertEqual(o['kinds'], ['refused', 'ipv4', 'ipv4'])

    def test_the_help_list_is_unchanged(self):
        self.assertIn("['If it still fails, turn on Send over IPv4 on the Send back step and try again.',", JS)

    def test_every_text_is_on_the_page_and_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for t in NEW + REUSED:
            self.assertIn(t, JS)
            self.assertNotIn('—', t)
            for code, d in LANGS.items():
                v = d.get(key(t))
                self.assertTrue(v, (code, t))
                self.assertNotIn('—', v, code)
                self.assertEqual(sorted(re.findall(r'\{\d\}', v)), re.findall(r'\{\d\}', key(t)), (code, t))
        self.assertEqual(key(GET_V6).count('{'), 2)                    # 2 and 3 stay numbers in every language

    def test_every_language_has_the_same_keys(self):
        own = {'zh-CN': {'Windows could not list the network adapters. Extract the complete Windows package into a new folder and start the editor there.',
                         'The PS5 connected, but the IPv6 data connection has not reached TCP port 1005.',
                         'Press Win + R, open ncpa.cpl, open the adapter properties and check Internet Protocol Version 6 (TCP/IPv6).'}}
        keys = {code: set(d) - own.get(code, set()) for code, d in LANGS.items()}
        first = keys['de']
        for code, k in keys.items():
            self.assertEqual(k ^ first, set(), code)


if __name__ == '__main__':
    unittest.main()
