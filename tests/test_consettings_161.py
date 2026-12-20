# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""consettings-161 (GitHub #436 "PS5 Bricked", #244, the 1.60.0 no game sound reports): with Console Settings ticked in
Data Transfer the PS5 asks the source for its console settings (0xB4, after the last save file). The send tool answered
every one with zeros (1 for key 0x02020000), and the PS5 took them as its own settings. Now it sends nothing for them:
no response, no descriptor, no value. It ends the transfer (both connections) and says console_settings_ticked, which
the send-back ends with, and the page has a card for it in all 14 languages. A User data only transfer is answered as
before, byte for byte."""
import io
import json
import re
import struct
import sys
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
from poc import dt_source  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
SRC = (ROOT / 'vendor' / 'poc' / 'dt_source.py').read_text(encoding='utf-8')
LANGS = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
GRP5 = struct.pack('<I', 0x35505247)            # the magic of the old answer's descriptor


def header(cmd, sub, size=0, version=0x140):
    return struct.pack('<BBHIQ', cmd, sub, version, 0, size)


def setting(key, size=4):
    """A 0xB4 request body as #244's PS5 sent them: the key, its type, the value's size."""
    return struct.pack('<IIQ', key, 1, size)


class FakePS5(unittest.TestCase):
    def serve(self, run, records, control=None, data=None):
        """Run serve_command or serve_data over a handshake and these decrypted records from a fake PS5: what the source
        sent back, its log lines, and the other connection's socket (shut down when the source ends the transfer)."""
        records, sent, out = list(records), [], io.StringIO()
        keep = lambda sock, key, nonce, sequence, payload: sent.append(payload)
        control = control or Mock()
        with ExitStack() as stack:
            for name, value in (('recv_exact', bytes(64)), ('derive_session', (b'k', b'k', b'n', b'n'))):
                stack.enter_context(patch.object(dt_source, name, return_value=value))
            stack.enter_context(patch.object(dt_source, 'recv_record', side_effect=lambda *args: records.pop(0)))
            stack.enter_context(patch.object(dt_source, 'send_record', side_effect=keep))
            stack.enter_context(patch.object(dt_source, 'send_command_record', side_effect=keep))
            stack.enter_context(patch.object(dt_source, 'send_save_chunks', side_effect=lambda *a: a[3] + 3))
            stack.enter_context(patch.dict(dt_source.COMMAND_STATE, sock=control, active=True))
            stack.enter_context(patch.dict(dt_source.CONNECTIONS, data=data))
            stack.enter_context(redirect_stdout(out))
            run(Mock(), 'oracle', 0)
        self.assertEqual(records, [], 'the source stopped reading at the request it refuses')
        return sent, out.getvalue().splitlines()

    def refusal(self, lines):
        events = [json.loads(line[len('[refused] '):]) for line in lines if line.startswith('[refused] ')]
        self.assertEqual(len(events), 1, lines)
        return events[0]


class DataChannel(FakePS5):
    def test_a_console_setting_gets_no_value_and_ends_the_transfer(self):
        for key in (0x02020000, 0x0A000001):    # the key the old answer gave 1 for, and any other: zeros before
            with self.subTest(key=f'{key:#x}'):
                control = Mock()
                body = setting(key)
                sent, lines = self.serve(dt_source.serve_data, [b'', header(0xB4, 12, len(body)), body], control)
                self.assertEqual(sent, [], 'no response, no descriptor and no value for a console setting')
                self.assertEqual(self.refusal(lines), {'issue': 'console_settings_ticked', 'channel': 'data',
                                                       'cmd': '0xb4', 'files': 0})
                self.assertTrue(any(f'key={key:#x}' in line and 'Console Settings is ticked' in line for line in lines))
                control.shutdown.assert_called_once()           # the control connection ends too

    def test_after_the_save_files_as_in_244(self):
        # #244's 4:31 PM try: the files, then the PS5's settings reads (97 of them). Now the first one ends it.
        file_request = struct.pack('<II', 2, 53) + bytes(88)
        records = [b'', header(0xB1, 9, 8), bytes([8]) + bytes(7), header(0xB2, 10, len(file_request)), file_request,
                   header(0xB4, 20, 16), setting(0x02020000)]
        control = Mock()
        sent, lines = self.serve(dt_source.serve_data, records, control)
        self.assertEqual(sent, [struct.pack('<BBHIQ', 0xB1, 9, 0x140, 0, 0), struct.pack('<BBHIQ', 0xB2, 10, 0x140, 0, 0)])
        self.assertFalse([s for s in sent if s.startswith(GRP5)])
        self.assertEqual(self.refusal(lines)['files'], 1)
        control.shutdown.assert_called_once()

    def test_no_shutdown_of_a_control_connection_that_already_ended(self):
        body = setting(0x02020000)
        control = Mock()
        with patch.dict(dt_source.COMMAND_STATE, active=False):
            records, out = [b'', header(0xB4, 12, len(body)), body], io.StringIO()
            with ExitStack() as stack:
                for name, value in (('recv_exact', bytes(64)), ('derive_session', (b'k', b'k', b'n', b'n'))):
                    stack.enter_context(patch.object(dt_source, name, return_value=value))
                stack.enter_context(patch.object(dt_source, 'recv_record', side_effect=lambda *a: records.pop(0)))
                send = stack.enter_context(patch.object(dt_source, 'send_record'))
                stack.enter_context(patch.dict(dt_source.COMMAND_STATE, sock=control, active=False))
                stack.enter_context(redirect_stdout(out))
                dt_source.serve_data(Mock(), 'oracle', 0)
        send.assert_not_called()
        control.shutdown.assert_not_called()

    def test_user_data_only_is_answered_as_before(self):
        # Dec 8's send-back in #244 (User data only): 0xB1, the files, the registry value, 0xB3: the same bytes as 1.60
        file_request = struct.pack('<II', 2, 53) + bytes(88)
        registry = struct.pack('<IIIIQ', 0x10000001, 0x8C0, 1, 0, 3)
        records = [b'', header(0xB1, 9, 8), bytes([8]) + bytes(7), header(0xB2, 10, len(file_request)), file_request,
                   header(0xB5, 11, len(registry)), registry, header(0xB3, 12, 0)]
        with patch.object(dt_source, 'user_registry_value', return_value=b'jp\0'):
            sent, lines = self.serve(dt_source.serve_data, records)
        self.assertEqual(sent, [struct.pack('<BBHIQ', 0xB1, 9, 0x140, 0, 0), struct.pack('<BBHIQ', 0xB2, 10, 0x140, 0, 0),
                                struct.pack('<BBHIQ', 0xB5, 11, 0x140, 0, 0),
                                struct.pack('<I', 0x35525547) + registry[:12] + registry[16:], b'jp\0',
                                struct.pack('<BBHIQ', 0xB3, 12, 0x140, 0, 0)])
        self.assertFalse([line for line in lines if line.startswith('[refused] ')])


class ControlChannel(FakePS5):
    def test_a_console_setting_on_the_control_connection_gets_nothing_either(self):
        data = Mock()
        body = setting(0x02020000)
        sent, lines = self.serve(dt_source.serve_command, [b'', header(0xB4, 8, len(body)), body], data=data)
        self.assertEqual(sent, [], 'not even an empty answer with result 0')
        self.assertEqual(self.refusal(lines)['channel'], 'control')
        data.shutdown.assert_called_once()              # the data connection ends too
        self.assertFalse(dt_source.COMMAND_STATE['active'])

    def test_the_finish_is_answered_as_before(self):
        # 0xB3 (the PS5's finish, body 02) and 0xB0 still get their empty answer, then the source ends this connection
        for cmd in (0xB0, 0xB1, 0xB3):
            with self.subTest(cmd=hex(cmd)):
                sent, lines = self.serve(dt_source.serve_command, [b'', header(cmd, 11, 8), bytes([2]) + bytes(7)]
                                         + ([header(0x94, 12, 8), bytes([1]) + bytes(7)] if cmd == 0xB3 else []))
                self.assertEqual(sent[0], struct.pack('<BBHIQ', cmd, 11, 0x140, 0, 0))
                self.assertFalse([line for line in lines if line.startswith('[refused] ')])


class Source(unittest.TestCase):
    def test_no_made_up_settings_value_is_left(self):
        code = '\n'.join(line.split('#')[0] for line in SRC.splitlines())     # comments may tell the old answer
        self.assertNotIn('0x02020000', code)
        self.assertNotIn('bytes(value_size)', code)
        self.assertNotIn('0x35505247', SRC)             # the GRP5 descriptor of the old answer
        self.assertNotIn('(0xB0, 0xB1, 0xB3, 0xB4)', SRC)
        self.assertEqual(dt_source.CONSOLE_SETTINGS_REQUESTS, (0xB4,))


class Engine(unittest.TestCase):
    """job_upload over the send tool's lines: a [refused] line ends the send with console_settings_ticked."""

    def run_upload(self, lines):
        with TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'53': {'files': [
                {'path': 'sdimg_SAVEDATAPlayer', 'size': 8}, {'path': 'sdimg_sce_sdmemory', 'size': 8}]}}))
            state = {'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request'):
                stack.enter_context(patch.object(app, name))
            logs = []
            stack.enter_context(patch.object(app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=iter(lines))))
            with self.assertRaises(app.Fail) as failure:
                app.job_upload()
        return failure.exception, logs

    REFUSED = '[refused] {"issue": "console_settings_ticked", "channel": "data", "cmd": "0xb4", "files": %d}'

    def test_after_every_file(self):
        lines = ["[tcp] connection from ('192.0.2.2', 50000)", "[data] connection from ('192.0.2.2', 50001)",
                 '[data] GFP5 id=53 type=2 path=sdimg_SAVEDATAPlayer size=8',
                 '[data] GFP5 file complete id=53 bytes=8 path=sdimg_SAVEDATAPlayer',
                 '[data] GFP5 file complete id=53 bytes=8 path=sdimg_sce_sdmemory',
                 '[data] cmd=0xb4 sub=20 version=0x140 body=16', self.REFUSED % 2,
                 '[cmd] response complete cmd=0x94']
        fail, logs = self.run_upload(lines)
        self.assertEqual(fail.code, 'console_settings_ticked')
        self.assertEqual(fail.info, {'afterFiles': True, 'files': 2, 'total': 2})
        self.assertTrue(any('Console Settings is ticked' in m and 'after 2 of 2 save files' in m for m in logs), logs)

    def test_before_any_file(self):
        fail, logs = self.run_upload(["[tcp] connection from ('192.0.2.2', 50000)", self.REFUSED % 0])
        self.assertEqual(fail.code, 'console_settings_ticked')
        self.assertEqual(fail.info, {'afterFiles': False, 'files': 0, 'total': 2})
        self.assertTrue(any('before any save file' in m for m in logs), logs)

    def test_other_lines_are_not_a_refusal(self):
        for line in ('[refused] {}', '[refused] nope', '[fallback] {"issue": "console_settings_ticked"}',
                     '[data] GRP5 key=0x2020000 size=4'):
            self.assertIsNone(app.upload_settings_refused(line))
        self.assertIn('console_settings_ticked', app.CLOCK_KEEPS)


CARD = ['Console Settings is ticked on the PS5',
        'The PS5 asked for its console settings, because Console Settings is ticked in Data Transfer. Save Garage never sends console settings, so it stopped the transfer before any save file went across.',
        'The PS5 asked for its console settings after the save files had gone across, because Console Settings is ticked in Data Transfer. Save Garage never sends console settings, so it stopped the transfer there and sent none.',
        'On the PS5, untick Console Settings.', 'Tick only User data, then send again.',
        'If not, untick Console Settings on the PS5, tick only User data, and send again.',
        'On the PS5, untick Console Settings. Tick only User data, then send again. Save Garage never sends console settings.',
        'Send User data only, never Console Settings.',
        'When the PS5 asks what to transfer, tick User data and nothing else. If Console Settings is ticked, Save Garage stops the transfer and sends no settings.',
        'Load the save in GTA VI.', 'If your edits are there, you’re done.']


class Page(unittest.TestCase):
    def test_the_card_and_its_variant(self):
        pb = JS[JS.index('  const PB = {'):]
        self.assertIn("console_settings_ticked: {title: 'Console Settings is ticked on the PS5'", pb)
        self.assertIn("console_settings_ticked_after: {tone: 'warn', title: 'Console Settings is ticked on the PS5'", pb)
        self.assertIn("console_settings_ticked: '%s'," % CARD[6], JS)
        self.assertIn("if (raw === 'console_settings_ticked' && e.afterFiles) {", JS)
        for text in CARD[:6]:
            self.assertIn(text, JS)

    def test_the_job_box_says_user_data_only_while_the_ps5_is_on_data_transfer(self):
        box = JS[JS.index("${job.kind === 'upload' && ['waiting_console', 'console_connected'].includes(job.stage) && !noFiles"):]
        box = box[:box.index("` : ''}")]
        self.assertIn('<div class="callout danger user-data-only" role="note"><strong>${USER_DATA_ONLY}</strong>', box)
        self.assertLess(box.index('USER_DATA_ONLY'), box.index('NO_POWER'))

    def test_every_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for f in LANGS:
            d = json.loads(f.read_text(encoding='utf-8'))
            for text in CARD:
                self.assertNotIn('—', text)
                self.assertTrue(d.get(text), (f.name, text))
                self.assertNotIn('—', d[text])
                self.assertNotIn('–', d[text])
                self.assertEqual(re.findall(r'\{\d\}', text), re.findall(r'\{\d\}', d[text]))
                if 'Save Garage' in text:
                    self.assertIn('Save Garage', d[text], (f.name, text))


if __name__ == '__main__':
    unittest.main()
