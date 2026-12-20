# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Send back, 1.51.0: what the page says when the PS5 asks for IPv6 and this computer has none on that adapter
(rando4949), and when the PS5 stops before any file, its "no data to transfer" CE-120064-3 (exho.service)."""
import json
import re
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
NUM = re.compile(r'(?<![A-Za-z0-9.])[-+]?\$?\d(?:[\d,]*\d)?(?:\.\d+)?%?(?![A-Za-z0-9])')   # i18n.js's NUM


def key(text):
    """The translation key of a text as i18n.js makes it: numbers become {0}, {1}, ..."""
    n = iter(range(99))
    return NUM.sub(lambda m: '{%d}' % next(n), ' '.join(text.split()))


def translated(text):
    """The languages missing a translation of text, as a whole or sentence by sentence (i18n.js's units)."""
    t = key(text)
    parts = [key(p) for p in re.split(r'(?<=[.!?…:])\s+(?=[A-Z0-9"“\'‘$(¡¿])', ' '.join(text.split()))]
    out = []
    for f in LANGS:
        d = json.loads(f.read_text(encoding='utf-8'))
        if not (d.get(t) or all(d.get(p) for p in parts)):
            out.append(f.name)
        for p in [t] + parts:
            if d.get(p):
                assert '—' not in d[p], (f.name, p)
    return out


class Uploads(unittest.TestCase):
    def run_upload(self, lines, overwrite=False):
        """job_upload over the transfer tool's lines: the stage calls and the log."""
        with TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': [{'path': 'save0', 'size': 8}]}}))
            state = {'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request'):
                stack.enter_context(patch.object(app, name))
            if overwrite:
                stack.enter_context(patch.object(app, 'prepare_overwrite_upload', return_value=(0, 1, 1)))
            logs = []
            stack.enter_context(patch.object(app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(app.time, 'sleep'))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=lines)))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            with self.assertRaises(app.Fail):
                app.job_upload(overwrite=overwrite)
            self.env = spawn.call_args.kwargs.get('env') or {}
        return [c.kwargs.get('hint') for c in stages.call_args_list], logs


class NoFilesTests(Uploads):
    CATALOGUE = ["[tcp] connection from ('192.0.2.2', 50000)", "[data] connection from ('192.0.2.2', 50001)",
                 '[data] cmd=0xb2 sub=1 version=0x130 body=8', '[data] body (8 bytes): 0100000001000000']
    HEADERS = ['[data] cmd=0xb2 sub=2 version=0x130 body=8', '[data] body (8 bytes): 0300000089000000']
    CLOSE = '[cmd] response complete cmd=0x94'

    def test_save_list_read_then_close_is_the_save_still_on_the_ps5(self):
        # exho.service (1.50.0): CE-120064-3, "no data to transfer", a GTA VI save still on the PS5
        for lines in (self.CATALOGUE, self.CATALOGUE + self.HEADERS):
            hints, logs = self.run_upload(lines + [self.CLOSE])
            self.assertEqual(hints[-1], 'upload_save_on_ps5')
            self.assertTrue(any('CE-120064-3' in m and 'Delete it on the PS5' in m for m in logs), logs)

    def test_a_close_before_the_save_list_keeps_the_older_hint(self):
        hints, _ = self.run_upload(["[tcp] connection from ('192.0.2.2', 50000)", self.CLOSE])
        self.assertEqual(hints[-1], 'upload_no_files_yet')

    def test_with_replace_without_deleting_it_stays_overwrite_rejected(self):
        hints, _ = self.run_upload(self.CATALOGUE + [self.CLOSE], overwrite=True)
        self.assertEqual(hints[-1], 'upload_overwrite_rejected')

    def test_the_page_leads_with_deleting_the_save(self):
        body = JS[JS.index('function uploadNoFilesHelp('):]
        body = body[:body.index('\n  }\n')]
        for hint in ('upload_no_files_yet', 'upload_no_files_unsupported', 'upload_save_on_ps5', 'upload_overwrite_rejected'):
            self.assertIn("'%s'" % hint, JS[JS.index('const NO_FILES'):JS.index('function uploadNoFilesHelp(')])
        self.assertIn("'Delete the GTA VI save on the PS5.', AFTER_DELETE", body)
        self.assertIn('callout danger', body)
        self.assertIn("${noFiles ? uploadNoFilesHelp(refusal.hint, refusal) : ''}", JS)   # keynote-157: it stays after a reconnect

    def test_its_texts_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        texts = ['The PS5 read the save list and stopped without taking the save, likely because the existing GTA VI save is still on the PS5.',
                 'The PS5 read the save list and stopped before any file. A GTA VI save is most likely still on the PS5, so it has nothing to receive (CE-120064-3, no data to transfer).',
                 'The PS5 stopped before any file arrived. If it says there is no data to transfer (CE-120064-3), a GTA VI save is still on the PS5.',
                 'Turn off “Try replacing without deleting the save on the PS5” on the Send back step.',
                 'Delete the GTA VI save on the PS5.', 'Turn off auto-sync for GTA VI, so PS Plus doesn’t put the save back.',
                 'Start Data Transfer on the PS5 again and pick Save Garage.',
                 'If the PS5 is still transferring, wait.', 'Keep this page open: it waits for the PS5.',
                 'The PS5 requested information this version could not supply. Show details lists the request.']
        for t in texts:
            self.assertIn(t.split(' (CE-')[0], JS)
            self.assertNotIn('—', t)
            self.assertEqual(translated(t), [], t)


class LocalIPv6Tests(unittest.TestCase):
    """rando4949 (1.50.0): the PS5 asked for the newer answer, IPv6 data, and the adapter has no IPv6. The page names the
    adapter and gives the two ways out in order, IPv6 on or the experimental IPv4 send-back, with a button for the latter."""

    def test_the_hint_names_the_adapter_and_both_ways(self):
        body = JS[JS.index('function uploadNetworkHelp('):]
        body = body[:body.index('\n  }\n')]
        self.assertIn('IPV6_HOW[hint.platform]', body)
        self.assertIn('esc(hint.adapter)', body)
        self.assertIn('ipv4Step(on)', body)
        step = JS[JS.index('function ipv4Step('):]
        self.assertIn('data-act="upload-ipv4"', step[:step.index('\n  }\n')])

    def test_the_button_sends_again_with_ipv4(self):
        h = JS[JS.index("if (a === 'upload-ipv4') {"):]
        h = h[:h.index('\n    }\n')]
        self.assertIn('localStorage.setItem(IPV4_KEY', h)
        self.assertIn("api('/api/cancel'", h)
        self.assertIn("act('/api/upload', {", h)
        self.assertIn('ipv4: true', h)

    def test_ipv4_send_back_reaches_the_transfer_tool(self):
        with TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': [{'path': 'save0', 'size': 8}]}}))
            stack.enter_context(patch.dict(app.STATE, {'session': directory, 'console': {'hostId': 'id', 'host': 'h', 'firmware': '0'},
                                                       'title': 'game', 'slots': [], 'user': {'name': 'n', 'id': '1'}, 'entryId': 1}))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'log'):
                stack.enter_context(patch.object(app, name))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=[])))
            with self.assertRaises(app.Fail):
                app.job_upload(ipv4=True)
            self.assertEqual(spawn.call_args.kwargs['env'].get('DT_FORCE_LEGACY'), '1')

    def test_its_texts_in_every_language(self):
        texts = ['This transfer needs IPv6 on the local network.',
                 'The PS5 asked to get the save over IPv6, and the network adapter this computer uses for the PS5 has no IPv6 address. Do one of these:',
                 'Turn on IPv6 for this network adapter:', 'Turn IPv6 on for the network adapter this computer uses.', 'Network adapter',
                 'Or switch on Send over IPv4 (Experimental).',
                 'It is the switch “Send over IPv4, the way older versions did” on this Send back step, under the steps and above Send save to PS5.',
                 'It gives the PS5 the answer older versions gave, so the save comes over IPv4.', 'Switch it on and send again',
                 'Send over IPv4 is already on for this send-back.', 'Send over IPv4, the way older versions did', 'Send save to PS5',
                 'Keep this page open. Search again on the PS5 and select Save Garage.']
        for t in texts:
            self.assertIn(t, JS)
            self.assertEqual(translated(t), [], t)
        for how in re.findall(r"^    (?:win32|darwin|linux): '([^']+)'", JS, re.M):
            self.assertEqual(translated(how), [], how)


class NoGlobalIPv6Tests(Uploads):
    """ipv6detect (1.56.0, NW-102264-5): the PS5 asked for its data over IPv6, re-sent the power request without opening
    the data connection, and dt_source found no global IPv6 on the facing adapter (only a link-local one the console is
    not reaching, the CFI-71xx pattern). Save Garage recognises that from the tool's "wanted a global IPv6 ... found none"
    line and says so up front, well before the ~30 s timeout, without touching the transport. Since 1.57.0 (#286) the card
    says what is known to work (a network with IPv6) instead of steering to IPv4, which such PS5s turn down (#7)."""
    ASKED = '[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys'
    FOUND_NONE = '[compat] wanted a global IPv6 data address but found none; using link-local'
    STEER = {'code': 'ipv6_no_global', 'platform': sys.platform}

    def test_no_global_ipv6_fires_the_steer_card(self):
        hints, logs = self.run_upload(["[tcp] connection from ('192.0.2.2', 50000)", self.ASKED, self.FOUND_NONE])
        self.assertEqual(hints[-1], self.STEER)
        # 1.57.0 (#286): no longer "turn on Send over IPv4", which PS5s asking for the newer answer turn down (#7)
        self.assertTrue(any('no global IPv6 address' in m and 'rarely helps' in m and 'phone hotspot' in m for m in logs), logs)

    def test_global_ipv6_present_does_not_steer(self):
        # the console gets a global IPv6 and opens its data connection: a working send-back, never the steer
        hints, _ = self.run_upload(["[tcp] connection from ('192.0.2.2', 50000)", self.ASKED,
                                     '[compat] advertising a global IPv6 data address (DT_ADVERTISE=global)',
                                     "[data] connection from ('2001:db8::2', 50001)", '[cmd] response complete cmd=0x94'])
        self.assertNotIn(self.STEER, hints)

    def test_a_link_local_console_that_connects_is_untouched(self):
        # no "found none" line: the console reaches the link-local address and the send-back is byte-for-byte as before
        hints, _ = self.run_upload(["[tcp] connection from ('192.0.2.2', 50000)", self.ASKED,
                                     "[data] connection from ('fe80::2%eth0', 50001)", '[cmd] response complete cmd=0x94'])
        self.assertNotIn(self.STEER, hints)

    def test_the_generic_unreached_hint_does_not_replace_the_specific_one(self):
        # two control closes without a data connection would otherwise set ipv6_data_unreached; the specific steer wins
        lines = ["[tcp] connection from ('192.0.2.2', 50000)", self.ASKED, self.FOUND_NONE,
                 '[cmd] session ended: connection closed after 0/24 bytes',
                 "[tcp] connection from ('192.0.2.2', 50002)", self.ASKED, self.FOUND_NONE,
                 '[cmd] session ended: connection closed after 0/24 bytes']
        hints, _ = self.run_upload(lines)
        self.assertEqual(hints[-1], self.STEER)
        self.assertNotIn({'code': 'ipv6_data_unreached', 'platform': sys.platform}, hints)

    def test_the_card_handles_the_hint_and_says_what_works(self):
        # 1.57.0 (#286): the card says nothing is lost and what is known to work, not Send over IPv4 (#7)
        body = JS[JS.index("    if (hint?.code === 'ipv6_no_global') {"):]
        body = body[:body.index("    if (hint?.code === 'ipv6_data_unreached') {")]
        self.assertNotIn('ipv4Step(on)', body)
        self.assertIn('ipv6Ways()', body)

    def test_its_texts_in_every_language(self):
        texts = ['This PS5 wants the save over IPv6, and this computer has no main IPv6 address.',
                 'The PS5 connected over IPv4, then asked for the newer kind of answer, which sends the save over IPv6. '
                 'On this network this computer has only a link-local IPv6 address, and the PS5 is not reaching it.',
                 'Nothing is lost. Your edited save and the original stay on this computer, and you can send again from '
                 'this page at any time.']
        for t in texts:
            self.assertIn(t, JS)
            self.assertNotIn('—', t)
            self.assertEqual(translated(t), [], t)

if __name__ == '__main__':
    unittest.main()
