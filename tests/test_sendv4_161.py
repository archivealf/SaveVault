# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.61.0 (sendv4-161, 8 players: "can't transfer data", NW-102265-6, with Send over IPv4 on).

- Send over IPv4 gave the older answer to every PS5, and the PS5s that ask for the newer one (their data over IPv6) turn
  it down (#7, GitHub #286). Now such a PS5 gets the answer it would get with the switch off whenever this computer has
  an IPv6 address for it (link-local counts: the default answer gives it); with none at all the IPv4 answer stays and
  the IPv6 card shows at once. A PS5 that asks for the older answer gets it as before, and so does a PS5 the IPv4 answer
  is remembered for (the automatic fallback was needed for it: no DT_V6_FIRST).
- The Send over IPv4 switch says so under it, in 14 languages.
- Connect's PS5 IP address field keeps what is typed over the page's redraws (anime037, Mac)."""
import io
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(Path(__file__).resolve().parent)]
import app  # noqa: E402
import nodescript  # noqa: E402
from poc import dt_source  # noqa: E402
from test_problem_cards import JS, LANGS, between, node  # noqa: E402

HAVE_NODE = shutil.which('node') is not None
LINK_LOCAL = bytes.fromhex('fe800000000000000000000000000001')
CONSOLE = {'hostId': 'AABBCCDDEEFF', 'host': '127.0.0.1', 'firmware': '14400005', 'name': 'PS5'}
IGNORED = '[compat] send over ipv4 is on, but the PS5 asked over IPv6: the newer console info, as with the switch off'
NO_IPV6 = ('[compat] send over ipv4 is on and the PS5 asked over IPv6, but this computer has no IPv6 address on the '
           'adapter facing the PS5: the legacy console info')
LEGACY_FORCED = '[compat] IPv4 send-back: the PS5 asked for the newer console info and gets the legacy one'
ASKED = '[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys'
TCP = "[tcp] connection from ('192.0.2.2', 50000)"
DATA_V4 = "[data] connection from ('192.0.2.2', 50001)"
SWITCH_NOTE = 'Only for PS5s that ask over IPv4. If your PS5 asks over IPv6, Save Garage ignores this switch.'
CARD_TITLE = 'Send over IPv4 is on, but this PS5 asks for the save over IPv6.'


class TheAnswer(unittest.TestCase):
    """dt_source.serve_command over one power request, the adapters mocked (a command connection on 192.0.2.10). No search
    heard and nothing pinned (DATA_ADDRESS, ADDRESS_PINNED set in serve), whatever an earlier test left in the module."""

    def setUp(self):
        dt_source.POWER_REQUESTS.clear()
        dt_source.DATA_SEEN.clear()
        dt_source.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
        dt_source.V4_FALLBACK.update(on=False, since=None, address=None)

    def serve(self, env, adapters, extended=True):
        body = bytearray(88)
        struct.pack_into('<I', body, 44, 3)
        struct.pack_into('<I', body, 48, 0x28f)
        if extended:
            body[52:56] = dt_source.EXTENDED_FLAG
        struct.pack_into('<I', body, 76, 0x14400000)
        struct.pack_into('<I', body, 84, 0x14400005)
        records = [b'', struct.pack('<BBHIQ', 0x93, 5, 0x140, 0, 88), bytes(body), struct.pack('<BBHIQ', 0x92, 6, 0x140, 0, 0)]
        sent, out, prepare = [], io.StringIO(), Mock()
        environ = {k: v for k, v in os.environ.items() if not k.startswith('DT_')}
        environ.update(env)
        sock = Mock()
        sock.getsockname.return_value = ('192.0.2.10', 1004)
        sock.getpeername.return_value = ('192.0.2.2', 50000)
        adapter_mock = {'side_effect': adapters} if isinstance(adapters, Exception) else {'return_value': adapters}
        with patch.dict(os.environ, environ, clear=True), \
                patch.object(dt_source, 'recv_exact', return_value=bytes(64)), \
                patch.object(dt_source, 'derive_session', return_value=(b'k', b'k', b'n', b'n')), \
                patch.object(dt_source, 'recv_record', side_effect=lambda *a: records.pop(0)), \
                patch.object(dt_source, 'send_command_record', side_effect=lambda s, k, n, q, d: sent.append(d)), \
                patch.object(dt_source, 'watch_data_connection'), patch.object(dt_source, 'arm_v4_fallback'), \
                patch.object(dt_source, 'local_ipv4_toward', return_value='192.0.2.10'), \
                patch.object(dt_source, 'DATA_ADDRESS', dt_source.FALLBACK_ADDRESS), \
                patch.object(dt_source, 'ADDRESS_PINNED', False), \
                patch.object(dt_source, 'adapter_addresses', **adapter_mock), redirect_stdout(out):
            dt_source.serve_command(sock, 'oracle', 0, prepare, {})
        self.assertEqual(records, [])
        return sent[1], out.getvalue().splitlines(), prepare

    SWITCH = {'DT_FORCE_LEGACY': '1', 'DT_V6_FIRST': '1'}
    LL_ONLY = {'Wi-Fi': ['192.0.2.10', 'fe80::1%12']}
    NONE = {'Wi-Fi': ['192.0.2.10']}

    def newer(self, info):
        return struct.unpack_from('<I', info, 48)[0] == 1 and info[56:72] != bytes(16)

    def test_ipv6_asked_switch_on_and_a_link_local_path_gets_the_ipv6_answer(self):
        info, lines, prepare = self.serve(self.SWITCH, self.LL_ONLY)
        self.assertTrue(self.newer(info))
        self.assertEqual(info[56:72], LINK_LOCAL)                       # as the switch off gives it
        prepare.assert_called_once()
        self.assertIn(IGNORED, lines)
        self.assertIn(ASKED, lines)
        self.assertNotIn(LEGACY_FORCED, lines)
        off, off_lines, _ = self.serve({}, self.LL_ONLY)                 # byte for byte the answer with the switch off
        self.assertEqual(info, off)
        self.assertNotIn(IGNORED, off_lines)

    def test_a_global_address_counts_too(self):
        info, lines, _ = self.serve(self.SWITCH, {'Ethernet': ['192.0.2.10', 'fe80::1%4', '2001:db8::10']})
        self.assertEqual(info[56:72], LINK_LOCAL)
        self.assertIn(IGNORED, lines)

    def test_no_ipv6_path_keeps_the_ipv4_answer_and_says_so(self):
        info, lines, prepare = self.serve(self.SWITCH, self.NONE)
        self.assertEqual(struct.unpack_from('<I', info, 40)[0], 1)      # the legacy layout
        self.assertEqual(info[48:64], dt_source.ipv4_mapped('192.0.2.10'))
        prepare.assert_not_called()
        self.assertIn(NO_IPV6, lines)
        self.assertIn(LEGACY_FORCED, lines)
        self.assertNotIn(IGNORED, lines)

    def test_unreadable_adapters_keep_the_ipv4_answer(self):
        info, lines, prepare = self.serve(self.SWITCH, ValueError('could not read Windows network adapters'))
        prepare.assert_not_called()
        self.assertIn(LEGACY_FORCED, lines)
        self.assertTrue(any("network adapters couldn't be read" in l for l in lines), lines)

    def test_an_ipv4_asking_ps5_is_unchanged(self):
        for env in ({}, {'DT_FORCE_LEGACY': '1'}, self.SWITCH):
            info, lines, prepare = self.serve(env, self.LL_ONLY, extended=False)
            self.assertEqual(info[48:64], dt_source.ipv4_mapped('192.0.2.10'), env)
            self.assertIn('[compat] legacy console info and data listener', lines)
            self.assertFalse([l for l in lines if 'send over ipv4 is on' in l], env)
            prepare.assert_not_called()

    def test_a_remembered_ipv4_answer_is_unchanged(self):
        # the engine's ipv4_remembered: DT_FORCE_LEGACY without DT_V6_FIRST, for a PS5 that needed the IPv4 fallback
        info, lines, prepare = self.serve({'DT_FORCE_LEGACY': '1'}, self.LL_ONLY)
        prepare.assert_not_called()
        self.assertIn(LEGACY_FORCED, lines)
        self.assertFalse([l for l in lines if 'send over ipv4 is on' in l])


class ShowDetails(unittest.TestCase):
    def test_the_lines(self):
        note = app.transfer_path_note
        self.assertEqual(note(IGNORED), 'Send over IPv4 is on, but this PS5 asked over IPv6, so Save Garage answered over '
                         'IPv6 as it would with the switch off (IPv4 answers are turned down by PS5s like this).')
        said = note(NO_IPV6)
        for words in ('newer kind of answer', 'no global IPv6 address', 'IPv4 answer', 'NW-102265-6'):
            self.assertIn(words, said)                   # what the page's v6Need reads (pairhints-161)
        self.assertIsNone(app.ps5_answer(IGNORED.lower()))
        for text in (note(IGNORED), said):
            self.assertNotIn('—', text)


class Upload(unittest.TestCase):
    """The real job_upload over a transfer tool's lines (as test_sendback_v6answer_157)."""

    def upload(self, lines, ipv4=False, cfg=None):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': [{'path': 'save0', 'size': 8}]}}))
            state = {'session': directory, 'console': dict(CONSOLE), 'title': 'game', 'slots': [],
                     'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB, {'log': []}))
            stack.enter_context(patch.dict(app.CFG, {}))
            for k in ('sendIpv4', 'ipv6Answer'):
                app.CFG.pop(k, None)
            app.CFG.update(cfg or {})
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'save_config'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'ipv6_path', return_value=None))
            logs = []
            stack.enter_context(patch.object(app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(app.time, 'sleep'))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=[l + '\n' for l in lines])))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            with self.assertRaises(app.Fail):
                app.job_upload(ipv4=ipv4)
            hint = app.JOB.get('hint')
        return spawn.call_args.kwargs['env'], hint, [c.kwargs.get('hint') for c in stages.call_args_list], logs

    def test_the_switch_asks_for_ipv6_first(self):
        env, _, _, logs = self.upload([TCP], ipv4=True)
        self.assertEqual((env.get('DT_FORCE_LEGACY'), env.get('DT_V6_FIRST')), ('1', '1'))
        self.assertTrue(any(m.startswith('IPv4 send-back is on (Experimental)') for m in logs))
        env, _, _, _ = self.upload([TCP])
        self.assertNotIn('DT_FORCE_LEGACY', env)
        self.assertNotIn('DT_V6_FIRST', env)

    def test_a_remembered_ipv4_answer_is_not_the_switch(self):
        env, _, _, _ = self.upload([TCP], cfg={'sendIpv4': {CONSOLE['hostId']: {'at': 1, 'worked': True}}})
        self.assertEqual(env.get('DT_FORCE_LEGACY'), '1')
        self.assertNotIn('DT_V6_FIRST', env)

    def test_ipv6_path_logs_the_line_and_no_card(self):
        _, hint, hints, logs = self.upload([TCP, IGNORED, ASKED], ipv4=True)
        self.assertIn('Send over IPv4 is on, but this PS5 asked over IPv6, so Save Garage answered over IPv6 as it would '
                      'with the switch off (IPv4 answers are turned down by PS5s like this)', ' '.join(logs))
        self.assertNotIn({'code': 'ipv4_no_ipv6', 'platform': sys.platform}, hints)

    def test_no_path_shows_the_card_at_once_and_keeps_it(self):
        card = {'code': 'ipv4_no_ipv6', 'platform': sys.platform}
        _, hint, hints, logs = self.upload([TCP, NO_IPV6, LEGACY_FORCED,
                                            '[compat] console info advertises data address IPv4 192.0.2.10 port 1005',
                                            DATA_V4, TCP], ipv4=True)
        self.assertEqual(hint, card)                    # over the PS5's data connection and its next connection too
        self.assertEqual(hints[-2:], [card, card])
        self.assertTrue(any('no global IPv6 address' in m and 'newer kind of answer' in m for m in logs))


@unittest.skipUnless(HAVE_NODE, 'Node.js is not installed')
class ThePage(unittest.TestCase):
    def test_the_note_under_the_switch(self):
        send = between(JS, 'data-ipv4-send aria-describedby="ipv4-help"', 'data-global-ipv6')
        self.assertIn(SWITCH_NOTE, send)

    def test_the_card(self):
        fn = between(JS, '  function uploadNetworkHelp(hint) {', '\n  // 1.57.0 (GitHub #286): the ways to')
        html = node("""const S = {ipv4: true}, ipv4Step = () => '', ipv6Ways = () => '', IPV6_HOW = {}, MAC_FIREWALL = '';
          %s
          console.log(JSON.stringify(uploadNetworkHelp({code: 'ipv4_no_ipv6', platform: 'win32'})));""" % fn)
        self.assertIn(CARD_TITLE, html)
        self.assertIn('IPv4 is the wrong switch', html)
        self.assertIn('Turn on IPv6 in your router', html)
        self.assertIn('role="status"', html)

    def test_the_final_card_names_the_wrong_switch(self):
        log = [{'m': 'IPv4 send-back is on (Experimental): a PS5 that asks for the older kind of answer gets its data over IPv4.'},
               {'m': app.transfer_path_note(NO_IPV6)}]
        p = node('console.log(JSON.stringify(problemOf(%s, {kind: "upload", os: "win"})));'
                 % json.dumps({'code': 'upload_no_ps5', 'detail': 'x', 'log': log}))
        self.assertIn('Send over IPv4 is already on, and this PS5 still didn’t take the save.', json.dumps(p['steps'], ensure_ascii=False))

    def test_translated(self):
        for code, d in LANGS.items():
            for k in (SWITCH_NOTE, CARD_TITLE):
                v = d.get(k)
                self.assertTrue(v and v != k, (code, k[:40]))
                self.assertNotIn('—', v)
                for name in ('PS5', 'IPv4', 'IPv6', 'Save Garage'):
                    if name in k:
                        self.assertIn(name, v, (code, name))
        self.assertEqual(len(LANGS), 15)


@unittest.skipUnless(HAVE_NODE, 'Node.js is not installed')
class TheIpField(unittest.TestCase):
    """anime037 (Mac): what is typed in Connect's IP address field stays when the page draws Connect again."""

    def test_the_field_draws_what_was_typed(self):
        ps = between(JS, '  function viewPSConnect() {', '\n  const CAPS = [')
        self.assertIn('<input id="ip" class="ip" inputmode="decimal" autocomplete="off" placeholder="192.168.1.50" value="${esc(S.ipTyped || \'\')}">', ps)

    def test_typing_then_a_redraw_keeps_it_and_sending_checks_it(self):
        listeners = between(JS, "  document.addEventListener('input', e => { if (e.target.id === 'ip'", '\n  window.addEventListener(\'beforeunload\'')
        script = """
          const handlers = {input: [], submit: []};
          const document = {addEventListener: (t, f) => (handlers[t] = handlers[t] || []).push(f)};
          const window = {addEventListener: () => {}};
          const esc = s => String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
          const S = {}; const calls = [];
          const field = {id: 'ip', value: '', closest: q => q === '[data-form="ip"]' ? {} : null};
          const $ = q => q === '#ip' ? field : null;
          const act = (url, body) => calls.push(['act', body.host]);
          const renderJob = () => calls.push(['err', S.localError.code]);
          %s
          const type = text => { field.value = text; handlers.input.forEach(f => f({target: field})); };
          type('192.168.1'); type('192.168.1.5');                  // each keystroke: kept, nothing checked
          const drawn = `<input id="ip" value="${esc(S.ipTyped || '')}">`;   // Connect drawn again by a state poll
          const errorsWhileTyping = calls.length;
          const submit = () => handlers.submit.forEach(f => f({target: {dataset: {form: 'ip'}}, preventDefault() {}}));
          type('192.168.1.5x'); submit();
          type(' 192.168.1.50 '); submit();
          console.log(JSON.stringify({drawn, errorsWhileTyping, calls, kept: S.ipTyped}));""" % listeners
        out = json.loads(nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60).stdout)
        self.assertEqual(out['drawn'], '<input id="ip" value="192.168.1.5">')
        self.assertEqual(out['errorsWhileTyping'], 0)
        self.assertEqual(out['calls'], [['err', 'console_not_found'], ['act', '192.168.1.50']])
        self.assertEqual(out['kept'], ' 192.168.1.50 ')

    def test_a_redraw_puts_the_caret_back(self):
        render = between(JS, '  function renderMain() {', '\n  window.SGPlatformChoice.setRefresh(')
        self.assertIn("const caret = had && document.activeElement.matches?.(", render)
        self.assertIn('back.setSelectionRange(...caret)', render)
        self.assertTrue(re.search(r"'input', e => \{ if \(e\.target\.id === 'ip'", JS))


if __name__ == '__main__':
    unittest.main()
