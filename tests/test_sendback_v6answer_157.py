# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (GitHub #286, torettosek, Windows, PS5 on 14.40): the PS5 asks for the newer kind of answer (its data over
IPv6). With Send over IPv4 on it got the older answer and turned it down (NW-102265-6, the #7 pattern); with it off the
answer gave the computer's link-local IPv6 address and no data connection came (the #56 pattern, which a global IPv6
address fixed). On a network where the computer has no global IPv6 address there is no send-back path known to work.

No transport change (the newer answer with an IPv4-mapped address was tried on a PS5 Pro in #7 and failed with
NW-102222-9, no data connection; see dev_scratch/research/v6answer-157.md). What changes is what the player is told:

- dt_source says, with the link-local answer, when the adapter facing the PS5 has no global IPv6 address either;
- job_upload shows the ipv6_no_global card once the PS5 shows it is stuck there (its control connection closes, the 30 s
  watch, or the 20 s IPv4 fallback), and the card no longer steers to Send over IPv4;
- a PS5 that stalled on link-local is remembered (config.json ipv6Answer), and the Send back step says so before the
  delete step while this computer still has no global IPv6 address (state.console.ipv6Path)."""
import io
import json
import os
import re
import struct
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
from poc import dt_source  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NUM = re.compile(r'(?<![A-Za-z0-9.])[-+]?\$?\d(?:[\d,]*\d)?(?:\.\d+)?%?(?![A-Za-z0-9])')   # i18n.js's NUM
CONSOLE = {'hostId': 'AABBCCDDEEFF', 'host': '127.0.0.1', 'firmware': '14400005', 'name': 'PS5'}
LINK_LOCAL = bytes.fromhex('fe800000000000000000000000000001')

TCP = "[tcp] connection from ('192.0.2.2', 50000)"
ASKED = '[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys'
NO_GLOBAL = '[compat] this computer has no global IPv6 address on the adapter facing the PS5, only link-local'
LL = '[compat] console info advertises data address IPv6 link-local fe80::1 port 1005'
CLOSED = '[cmd] session ended: connection closed after 0/24 bytes'
DATA = "[data] connection from ('fe80::2%3', 50001, 0, 3)"
REACHED = "[compat] the data connection reached this PC's link-local IPv6 address"
FALLBACK = '[fallback] {"issue": "ipv6_stall", "advertised": "link-local", "seconds": 20, "to": "ipv4"}'
V4_AGAIN = ('[compat] IPv4 fallback: the PS5 asked for the newer console info and gets the legacy one, so its data comes '
            'over IPv4')


def key(text):
    n = iter(range(99))
    return NUM.sub(lambda m: '{%d}' % next(n), ' '.join(text.split()))


class Adapters:
    """dt_source.adapter_addresses for a fake command connection on 192.0.2.10."""

    @staticmethod
    def sock():
        sock = Mock()
        sock.getsockname.return_value = ('192.0.2.10', 1004)
        sock.getpeername.return_value = ('192.0.2.2', 50000)
        return sock


class NoGlobalLine(unittest.TestCase):
    def note(self, adapters):
        out = io.StringIO()
        with patch.object(dt_source, 'adapter_addresses', **adapters), redirect_stdout(out):
            said = dt_source.note_no_global_ipv6(Adapters.sock())
        return said, out.getvalue()

    def test_only_link_local_says_so(self):
        said, out = self.note({'return_value': {'Wi-Fi': ['192.0.2.10', 'fe80::1%12']}})
        self.assertTrue(said)
        self.assertIn(NO_GLOBAL, out)

    def test_a_global_address_says_nothing(self):
        said, out = self.note({'return_value': {'Wi-Fi': ['192.0.2.10', 'fe80::1%12', '2001:db8::10']}})
        self.assertFalse(said)
        self.assertEqual(out, '')

    def test_unique_local_fd_addresses_are_not_global(self):
        # GitHub #291 (CFI-1116A on Wi-Fi, FRITZ!Box): fe80 and two fd12 addresses, no global one
        said, out = self.note({'return_value': {'WLAN': ['192.0.2.10', 'fe80::1%12', 'fd12:3456:789a::10',
                                                         'fd12:3456:789a::1d2e']}})
        self.assertTrue(said)
        self.assertIn(NO_GLOBAL, out)

    def test_unreadable_adapters_say_nothing(self):
        said, out = self.note({'side_effect': ValueError('could not read Windows network adapters')})
        self.assertFalse(said)
        self.assertEqual(out, '')

    def test_the_engine_reads_it_as_a_show_details_line(self):
        self.assertEqual(app.data_address_note(NO_GLOBAL),
                         'This computer has no global IPv6 address on the network the PS5 uses, only a link-local one.')


class LocalOnlyIsNotGlobal(unittest.TestCase):
    """#291: a unique local address (fc00::/7) is local-only. 1.56.0 called fd12 "global IPv6" and answered with it."""
    FD12 = ['192.0.2.10', 'fe80::1%12', 'fd12:3456:789a::10', 'fd12:3456:789a::1d2e']

    def test_the_main_ipv6_switch_never_picks_it(self):
        with patch.object(dt_source, 'adapter_addresses', return_value={'WLAN': self.FD12}):
            with self.assertRaises(dt_source.LocalIPv6Unavailable):
                dt_source.local_global_ipv6(Adapters.sock())
        with patch.object(dt_source, 'adapter_addresses', return_value={'WLAN': self.FD12 + ['2001:db8::7']}):
            self.assertEqual(dt_source.local_global_ipv6(Adapters.sock()), bytes.fromhex('20010db8' + '0' * 23 + '7'))

    def test_show_details_says_local_only(self):
        packed = bytes.fromhex('fd123456789a00000000000000000010')
        self.assertEqual(dt_source.address_kind(packed), 'local-only')
        self.assertEqual(dt_source.format_data_address(packed), 'IPv6 local-only fd12:3456:789a::10')
        self.assertEqual(dt_source.address_kind(bytes.fromhex('20010db8000000000000000000000010')), 'global')
        line = '[compat] console info advertises data address IPv6 local-only fd12:3456:789a::10 port 1005'
        self.assertEqual(app.data_address_note(line),
                         "The answer points the PS5 at this computer's local-only IPv6 (fd..) address, port 1005.")
        self.assertEqual(app.data_address_note("[compat] the data connection reached this PC's local-only IPv6 address"),
                         "The data connection reached this computer's local-only IPv6 address.")


class TheAnswerIsUnchanged(unittest.TestCase):
    """serve_command's newer answer still gives the link-local address, byte for byte; only the line is new."""

    def setUp(self):
        dt_source.POWER_REQUESTS.clear()
        dt_source.DATA_SEEN.clear()
        dt_source.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
        dt_source.V4_FALLBACK.update(on=False, since=None, address=None)

    def serve(self, adapters):
        body = bytearray(88)
        struct.pack_into('<I', body, 44, 3)
        struct.pack_into('<I', body, 48, 0x28f)
        body[52:56] = dt_source.EXTENDED_FLAG
        struct.pack_into('<I', body, 76, 0x14400000)
        struct.pack_into('<I', body, 84, 0x14400005)
        records = [b'', struct.pack('<BBHIQ', 0x93, 5, 0x140, 0, 88), bytes(body), struct.pack('<BBHIQ', 0x92, 6, 0x140, 0, 0)]
        sent, out = [], io.StringIO()
        environ = {k: v for k, v in os.environ.items() if not k.startswith('DT_')}
        with patch.dict(os.environ, environ, clear=True), \
                patch.object(dt_source, 'recv_exact', return_value=bytes(64)), \
                patch.object(dt_source, 'derive_session', return_value=(b'k', b'k', b'n', b'n')), \
                patch.object(dt_source, 'recv_record', side_effect=lambda *a: records.pop(0)), \
                patch.object(dt_source, 'send_command_record', side_effect=lambda s, k, n, q, d: sent.append(d)), \
                patch.object(dt_source, 'watch_data_connection'), patch.object(dt_source, 'arm_v4_fallback'), \
                patch.object(dt_source, 'select_link_local', return_value=LINK_LOCAL), \
                patch.object(dt_source, 'adapter_addresses', return_value=adapters), redirect_stdout(out):
            dt_source.serve_command(Adapters.sock(), 'oracle', 0, Mock(), {})
        return sent[1], out.getvalue().splitlines()

    def test_no_global_the_same_answer_and_the_line(self):
        info, lines = self.serve({'Wi-Fi': ['192.0.2.10', 'fe80::1%12']})
        self.assertEqual(info[56:72], LINK_LOCAL)
        self.assertEqual(struct.unpack_from('<I', info, 48)[0], 1)          # the newer layout
        self.assertIn(NO_GLOBAL, lines)

    def test_fd12_only_gets_link_local_and_the_line(self):
        # #291's adapter: the newer answer gives link-local (never an fd12 address) and says there is no global one
        info, lines = self.serve({'WLAN': LocalOnlyIsNotGlobal.FD12})
        self.assertEqual(info[56:72], LINK_LOCAL)
        self.assertIn(NO_GLOBAL, lines)

    def test_with_a_global_address_no_line(self):
        info, lines = self.serve({'Wi-Fi': ['192.0.2.10', 'fe80::1%12', '2001:db8::10']})
        self.assertEqual(info[56:72], LINK_LOCAL)
        self.assertNotIn(NO_GLOBAL, lines)


class Upload(unittest.TestCase):
    """The real job_upload over a transfer tool's lines, config.json kept in memory."""

    def save_config(self, remove=(), **changes):
        app.CFG.update(changes)
        for k in remove:
            app.CFG.pop(k, None)

    def upload(self, lines, cfg=None, path=None):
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
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'save_config', side_effect=self.save_config))
            stack.enter_context(patch.object(app, 'ipv6_path', return_value=path))
            logs = []
            stack.enter_context(patch.object(app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=[l + '\n' for l in lines])))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            with self.assertRaises(app.Fail):
                app.job_upload()
            self.remembered = app.CFG.get('ipv6Answer')
        return [c.kwargs.get('hint') for c in stages.call_args_list], logs


class TheCard(Upload):
    CARD = {'code': 'ipv6_no_global', 'platform': sys.platform}

    def test_stuck_on_link_local_with_no_global_shows_the_card(self):
        hints, logs = self.upload([TCP, NO_GLOBAL, ASKED, LL, CLOSED])
        self.assertEqual(hints[-1], self.CARD)
        said = [m for m in logs if 'no global IPv6' in m and 'NW-102265-6' in m]
        self.assertEqual(len(said), 1, logs)
        self.assertIn('rarely helps', said[0])
        self.assertIn('phone hotspot', said[0])
        self.assertIn('Nothing is lost', said[0])
        self.assertEqual(self.remembered[CONSOLE['hostId']]['linkLocal'], 'stalled')

    def test_no_flash_while_the_ps5_may_still_connect(self):
        hints, _ = self.upload([TCP, NO_GLOBAL, ASKED, LL])
        self.assertNotIn(self.CARD, hints)

    def test_a_ps5_that_reaches_link_local_never_sees_it(self):
        hints, logs = self.upload([TCP, NO_GLOBAL, ASKED, LL, DATA, REACHED, '[cmd] response complete cmd=0x94'])
        self.assertNotIn(self.CARD, hints)
        self.assertIsNone(self.remembered)          # nothing written for a PS5 that just works

    def test_reached_later_updates_the_record(self):
        cfg = {'ipv6Answer': {CONSOLE['hostId']: {'at': 1, 'linkLocal': 'stalled'}}}
        self.upload([TCP, NO_GLOBAL, ASKED, LL, DATA, REACHED, '[cmd] response complete cmd=0x94'], cfg=cfg)
        self.assertEqual(self.remembered[CONSOLE['hostId']]['linkLocal'], 'reached')

    def test_with_a_global_address_the_generic_hints_stay(self):
        hints, _ = self.upload([TCP, ASKED, LL, CLOSED, TCP, ASKED, LL, CLOSED])
        self.assertNotIn(self.CARD, hints)
        self.assertEqual(hints[-1], {'code': 'ipv6_data_unreached', 'platform': sys.platform})
        self.assertEqual(self.remembered[CONSOLE['hostId']]['linkLocal'], 'stalled')

    def test_the_ipv4_fallback_keeps_the_card_and_says_ipv4_was_tried(self):
        hints, logs = self.upload([TCP, NO_GLOBAL, ASKED, LL, FALLBACK, TCP, V4_AGAIN])
        self.assertNotIn({'code': 'ipv4_fallback', 'platform': sys.platform}, hints)
        self.assertEqual(hints[-1], dict(self.CARD, ipv4Tried=True))
        self.assertTrue(any('switched this send to IPv4' in m for m in logs))     # the switch itself is unchanged

    def test_the_ipv4_fallback_without_the_line_is_unchanged(self):
        hints, _ = self.upload([TCP, ASKED, LL, FALLBACK])
        self.assertEqual(hints[-1], {'code': 'ipv4_fallback', 'platform': sys.platform})

    def test_a_stall_on_a_local_only_answer_counts_too(self):
        # an fd... answer (pinned, or reached earlier) that gets no data connection is remembered like link-local
        fd = '[compat] console info advertises data address IPv6 local-only fd12::10 port 1005'
        hints, _ = self.upload([TCP, NO_GLOBAL, ASKED, fd, CLOSED])
        self.assertEqual(hints[-1], self.CARD)
        self.assertEqual(self.remembered[CONSOLE['hostId']]['linkLocal'], 'stalled')

    def test_the_30_s_watch_counts_as_stuck(self):
        watch = ('[compat] no data connection 30 s after the answer: it advertised a link-local IPv6 address (no earlier '
                 'data connection), port 1005; IPv6 data listener open; 0 data connections so far')
        hints, _ = self.upload([TCP, NO_GLOBAL, ASKED, LL, watch])
        self.assertEqual(hints[-1], self.CARD)

    def test_the_send_starts_by_saying_what_the_step_showed(self):
        _, logs = self.upload([TCP], path={'adapter': 'Wi-Fi'})
        self.assertTrue(any(m.startswith('This PS5 asked for the newer kind of answer before') and '(Wi-Fi)' in m
                            for m in logs), logs)


class ThePathBeforeTheDelete(unittest.TestCase):
    def setUp(self):
        app._IPV6_SEEN.clear()
        self.addCleanup(app._IPV6_SEEN.clear)

    def path(self, rec, addresses):
        cfg = {'ipv6Answer': {CONSOLE['hostId']: rec}} if rec else {}
        with patch.dict(app.CFG, cfg), patch.object(app, 'interface_addresses', return_value=addresses):
            if not rec:
                app.CFG.pop('ipv6Answer', None)
            return app.ipv6_path(dict(CONSOLE))

    def test_stalled_and_no_global(self):
        self.assertEqual(self.path({'at': 1, 'linkLocal': 'stalled'}, {'lo': ['127.0.0.1', 'fe80::1%lo']}),
                         {'adapter': 'lo'})

    def test_a_global_address_clears_it(self):
        self.assertIsNone(self.path({'at': 1, 'linkLocal': 'stalled'}, {'lo': ['127.0.0.1', 'fe80::1%lo', '2001:db8::5']}))

    def test_fd12_only_is_no_global_address(self):
        # #291: fe80 and two fd12 addresses, so the card shows before the delete step
        self.assertEqual(self.path({'at': 1, 'linkLocal': 'stalled'},
                                   {'WLAN': ['127.0.0.1', 'fe80::1%12', 'fd12:3456:789a::10', 'fd12:3456:789a::1d2e']}),
                         {'adapter': 'WLAN'})

    def test_a_ps5_that_reached_link_local_or_is_unknown_gets_nothing(self):
        self.assertIsNone(self.path({'at': 1, 'linkLocal': 'reached'}, {'lo': ['127.0.0.1']}))
        self.assertIsNone(self.path(None, {'lo': ['127.0.0.1']}))

    def test_unreadable_adapters_get_nothing(self):
        self.assertIsNone(self.path({'at': 1, 'linkLocal': 'stalled'}, None))

    def test_the_answer_is_kept_a_while(self):
        calls = Mock(return_value={'lo': ['127.0.0.1']})
        with patch.object(app, 'interface_addresses', calls):
            app.computer_ipv6('127.0.0.1')
            app.computer_ipv6('127.0.0.1')
        self.assertEqual(calls.call_count, 1)


class ThePage(unittest.TestCase):
    TEXTS = [
        'This PS5 wants the save over IPv6, and this computer has no main IPv6 address.',
        'The PS5 connected over IPv4, then asked for the newer kind of answer, which sends the save over IPv6. On this '
        'network this computer has only a link-local IPv6 address, and the PS5 is not reaching it.',
        'Save Garage also gave it the older IPv4 answer. PS5s that ask for the newer answer usually turn that down '
        '(NW-102265-6).',
        'Send over IPv4 rarely helps here: PS5s that ask for the newer answer usually turn the IPv4 answer down '
        '(NW-102265-6).',
        'Nothing is lost. Your edited save and the original stay on this computer, and you can send again from this page '
        'at any time.',
        'After the change, choose Cancel here, turn on Send over your main IPv6 address under If sending fails, and send '
        'again.',
        'What works is a network that gives this computer a main IPv6 address:',
        'Turn on IPv6 in your router.',
        'In the router’s settings, look for IPv6 and set it to Native, Auto or On. Save, then restart the router, the PS5 '
        'and this computer.',
        'Or connect this computer and the PS5 to the same phone hotspot that gives IPv6.',
        'Many mobile networks do. Some phones have an IPv6 setting for the hotspot.',
        'Or use another network that has IPv6.',
        'This PS5 needs IPv6 on your network to take the save back.',
        'Last time, this PS5 asked to get the save over IPv6 and didn’t fetch it from this computer’s link-local IPv6 '
        'address. This computer still has no main IPv6 address on the network it uses for the PS5, so the same is likely '
        'to happen again. PS5s like this turn the older IPv4 answer down too (NW-102265-6).',
        'Before you delete the save on the PS5, do one of these:',
        'Then turn on Send over your main IPv6 address under If sending fails. This message goes once this computer has '
        'a main IPv6 address.',
        'Nothing is lost while you sort this out: the save on the PS5 stays until you delete it, and your edits stay on '
        'this computer.',
    ]

    def test_every_text_is_on_the_page_and_in_every_language(self):
        for t in self.TEXTS:
            self.assertIn(t, JS)
            self.assertNotIn('—', t)
            for code, d in LANGS.items():
                self.assertTrue(d.get(key(t)), (code, t))
                self.assertNotIn('—', d[key(t)], code)
                self.assertEqual(re.findall(r'\{\d\}', d[key(t)]), re.findall(r'\{\d\}', key(t)), (code, t))

    def test_the_card_comes_before_the_delete_step(self):
        send = JS[JS.index('  function viewSend() {'):]
        send = send[:send.index('\n  }\n')]
        card = send.index("${uploading ? '' : ipv6PathCard(st)}")
        self.assertLess(card, send.index('sendMusts(total)'))
        self.assertLess(card, send.index('I deleted the GTA VI save on my PS5'))

    def test_the_card_needs_the_engine_path(self):
        fn = JS[JS.index('  function ipv6PathCard(st) {'):]
        fn = fn[:fn.index('\n  }\n')]
        self.assertIn('st.console?.ipv6Path', fn)
        self.assertIn("if (!path) return '';", fn)
        self.assertIn('data-no-i18n', fn)                               # the adapter's own name stays as it is

    def test_the_live_card_no_longer_steers_to_ipv4(self):
        fn = JS[JS.index("    if (hint?.code === 'ipv6_no_global') {"):]
        fn = fn[:fn.index("    if (hint?.code === 'ipv6_data_unreached') {")]
        self.assertNotIn('ipv4Step', fn)
        self.assertIn('ipv6Ways()', fn)
        self.assertIn('hint.ipv4Tried', fn)


if __name__ == '__main__':
    unittest.main()
