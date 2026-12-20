import io
import ipaddress
import json
import os
import re
from pathlib import Path
import socket
import struct
import sys
import threading
import time
from tempfile import TemporaryDirectory
from contextlib import ExitStack, redirect_stdout
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
from poc import dt_source


class LocalIPv6Tests(unittest.TestCase):
    def setUp(self):
        self.sock = Mock()
        self.sock.getsockname.return_value = ('192.0.2.1', 1234)
        self.adapters = {
            'Wi-Fi': [SimpleNamespace(family=socket.AF_INET, address='192.0.2.1')],
            'VPN': [SimpleNamespace(family=socket.AF_INET6, address='fe80::1%9')],
        }

    def test_reconnect_after_enabling_ipv6_on_the_selected_adapter(self):
        with patch('psutil.net_if_addrs', return_value=self.adapters):
            with self.assertRaises(dt_source.LocalIPv6Unavailable) as failure:
                dt_source.local_link_local(self.sock)
            event = json.dumps({'issue': 'local_ipv6', 'adapter': failure.exception.adapter})
            self.assertEqual(app.upload_network_hint('[network] ' + event),
                             {'code': 'local_ipv6', 'adapter': 'Wi-Fi', 'platform': sys.platform})
            self.adapters['Wi-Fi'].append(SimpleNamespace(family=socket.AF_INET6, address='fe80::2%5'))
            self.assertEqual(dt_source.local_link_local(self.sock), ipaddress.IPv6Address('fe80::2').packed)

    def test_retry_uses_another_address_and_keeps_it_on_reconnect(self):
        adapters = {'Wi-Fi': ['192.0.2.1', 'fe80::4%5', 'fe80::2%5'], 'VPN': ['fe80::1%9']}
        self.sock.getpeername.return_value = ('192.0.2.2', 41234)
        attempts = {}
        with patch.object(dt_source, 'adapter_addresses', return_value=adapters):
            for retry, expected in [(0, 'fe80::2'), (1, 'fe80::4'), (None, 'fe80::4'), (2, 'fe80::2')]:
                self.assertEqual(dt_source.select_link_local(self.sock, attempts, retry),
                                 ipaddress.IPv6Address(expected).packed)
            self.sock.getpeername.return_value = ('192.0.2.3', 52345)
            self.assertEqual(dt_source.select_link_local(self.sock, attempts), ipaddress.IPv6Address('fe80::2').packed)

    def test_windows_fallback_without_psutil_uses_only_the_connected_adapter(self):
        rows = [{"InterfaceAlias": "VPN", "IPAddress": "fe80::1"},
                {"InterfaceAlias": "家庭网络", "IPAddress": "192.0.2.1"}]
        with patch.dict(sys.modules, psutil=None), patch.object(sys, 'platform', 'win32'), \
                patch.dict(dt_source.os.environ, SystemRoot='C:/Windows'), \
                patch.object(dt_source.subprocess, 'run') as query:
            query.return_value.stdout = json.dumps(rows)
            with self.assertRaises(dt_source.LocalIPv6Unavailable) as failure:
                dt_source.local_link_local(self.sock)
            self.assertEqual(failure.exception.adapter, '家庭网络')
            rows.append({"InterfaceAlias": "家庭网络", "IPAddress": "fe80::2%5"})
            query.return_value.stdout = json.dumps(rows)
            self.assertEqual(dt_source.local_link_local(self.sock), ipaddress.IPv6Address('fe80::2').packed)
            query.side_effect = OSError('unavailable')
            with self.assertRaisesRegex(ValueError, 'could not read Windows network adapters'):
                dt_source.local_link_local(self.sock)

    def upload_stages(self, lines, ended=True, error='upload_failed', count=1, paths=None):
        with TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            records = [{'path': path, 'size': 8} for path in paths or ['save' + str(i) for i in range(count)]]
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': records}}))
            state = {'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request'):
                stack.enter_context(patch.object(app, name))
            self.log = stack.enter_context(patch.object(app, 'log'))         # the job's details (Show details)
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=lines)))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            if ended:
                app.job_upload()
            else:
                with self.assertRaises(app.Fail) as failure:
                    app.job_upload()
                self.assertEqual(failure.exception.code, error)
                self.failure = failure.exception
                self.assertFalse((Path(directory) / 'uploaded').exists())
        return stages.call_args_list

    def test_empty_control_close_waits_without_prompting_to_delete(self):
        close = '[cmd] response complete cmd=0x94'
        calls = self.upload_stages([close], ended=False)
        self.assertEqual(calls[-1].args, ('waiting_console',))
        self.assertEqual(calls[-1].kwargs, {'hint': 'upload_no_files_yet'})

    def test_empty_finished_session_still_prompts_retry(self):
        stages = self.upload_stages(['response complete cmd=0xb3', 'response complete cmd=0x94'], ended=False)
        self.assertEqual(stages[-1].kwargs.get('hint'), 'upload_no_files_yet')

    def test_reconnect_after_finished_files_keeps_receipts(self):
        stages = self.upload_stages(['GFP5 file complete id=1 bytes=8 path=save0',
                                    'response complete cmd=0xb3', '[tcp] connection from console',
                                    'response complete cmd=0x94'])
        self.assertEqual(stages[-1].args, ('uploaded',))

    def test_file_activity_clears_empty_close_hint_on_retry(self):
        lines = ['[cmd] response complete cmd=0x94', '[data] GFP5 id=1 type=0 path=save size=8',
                 '[data] GFP5 file complete id=1 bytes=8 path=save0', '[cmd] response complete cmd=0xb3',
                 '[cmd] response complete cmd=0x94']
        calls = self.upload_stages(lines)
        self.assertTrue(any(c.args == ('transferring',) and c.kwargs == {'hint': None, 'keyBusy': False} for c in calls))
        self.assertEqual(calls[-1].args, ('uploaded',))

    def test_repeated_control_disconnects_then_data_connection(self):
        retry = ['[tcp] connection from console', '[compat] the PS5 asked for the newer console info',
                 '[cmd] session ended: connection closed after 0/24 bytes']
        lines = retry * 2 + ['[cmd] response complete cmd=0x94', '[data] connection from console'] + retry * 2
        lines += ['GFP5 file complete id=1 bytes=8 path=save0', 'response complete cmd=0xb3', 'response complete cmd=0x94']
        calls = self.upload_stages(lines)
        warnings = [i for i, call in enumerate(calls) if isinstance(call.kwargs.get('hint'), dict)
                    and call.kwargs['hint'].get('code') == 'ipv6_data_unreached']
        self.assertEqual(len(warnings), 1)
        self.assertFalse(any(call.kwargs.get('hint') == 'upload_no_files_yet' for call in calls))
        self.assertTrue(any(call.args == ('console_connected',) and call.kwargs == {'hint': None}
                            for call in calls[warnings[0]+1:]))
        self.assertEqual(calls[-1].args, ('uploaded',))

    def test_duplicate_completion_cannot_cover_a_missing_slot(self):
        complete = 'GFP5 file complete id=1 bytes=8 path=save0'
        self.upload_stages([complete, complete, 'response complete cmd=0xb3', 'response complete cmd=0x94'],
                           ended=False, error='upload_incomplete', count=2)

    def test_short_file_cannot_complete_transfer(self):
        self.upload_stages(['GFP5 file complete id=1 bytes=7 path=save0'], ended=False, error='upload_incomplete')

    # a PS5 path holds the user's ID in its folders: the detail, which people paste into bug reports, names the file only
    SAVE = '/user/home/1447854d/savedata_prospero/PPSA01547/sdimg_SAVEDATASARC000%d'

    def test_incomplete_detail_names_the_file_and_its_bytes(self):
        self.upload_stages(['GFP5 file complete id=1 bytes=7 path=' + self.SAVE % 1], ended=False, error='upload_incomplete',
                           paths=[self.SAVE % 1])
        self.assertEqual(self.failure.detail, 'sdimg_SAVEDATASARC0001: 7 bytes arrived, 8 expected')
        self.upload_stages(['GFP5 file complete id=1 bytes=8 path=' + self.SAVE % 9], ended=False, error='upload_incomplete',
                           paths=[self.SAVE % 1])
        self.assertEqual(self.failure.detail, 'sdimg_SAVEDATASARC0009: 8 bytes arrived, not one of the files sent')

    def test_incomplete_detail_names_the_missing_files(self):
        paths = [self.SAVE % i for i in range(7)]
        self.upload_stages(['GFP5 file complete id=1 bytes=8 path=' + paths[3], 'response complete cmd=0xb3',
                            'response complete cmd=0x94'], ended=False, error='upload_incomplete', paths=paths)
        self.assertEqual(self.failure.detail, '1 of 7 files arrived; missing sdimg_SAVEDATASARC0000, sdimg_SAVEDATASARC0001, '
                                              'sdimg_SAVEDATASARC0002, sdimg_SAVEDATASARC0004 and 2 more')
        self.upload_stages(['GFP5 file complete id=1 bytes=8 path=' + paths[0], 'response complete cmd=0xb3'], ended=False,
                           error='upload_unconfirmed', paths=paths[:1])
        self.assertEqual(self.failure.detail, '1 of 1 files arrived; the PS5 didn\'t finish the transfer')
        self.assertNotIn('1447854d', self.failure.detail)

    def test_final_file_can_be_logged_after_control_closes(self):
        calls = self.upload_stages(['GFP5 file complete id=1 bytes=8 path=save0',
                                    'response complete cmd=0xb3', 'response complete cmd=0x94',
                                    'GFP5 file complete id=1 bytes=8 path=save1'], count=2)
        self.assertEqual(calls[-1].args, ('uploaded',))

    def test_retry_after_partial_transfer_verifies_a_fresh_manifest(self):
        first = ['GFP5 file complete id=1 bytes=8 path=save0', 'response complete cmd=0x94',
                 '[tcp] connection from console']
        last = ['GFP5 file complete id=1 bytes=8 path=save1', 'response complete cmd=0xb3',
                'response complete cmd=0x94']
        self.upload_stages(first + last, ended=False, error='upload_incomplete', count=2)
        calls = self.upload_stages(first + [first[0]] + last, count=2)
        self.assertEqual(calls[-1].args, ('uploaded',))

    def test_complete_send_does_not_wait_for_receipts(self):
        # every file and the finish are in when the PS5 closes: no "Waiting for the remaining files" (and its Cancel)
        # during the last seconds; the page stays on "Sending your save" until "Your save is back on the PS5"
        calls = self.upload_stages(['GFP5 file complete id=1 bytes=8 path=save0', 'GFP5 file complete id=1 bytes=8 path=save1',
                                    'response complete cmd=0xb3', 'response complete cmd=0x94'], count=2)
        self.assertNotIn(('waiting_receipts',), [c.args for c in calls])
        self.assertEqual([c.args for c in calls[-2:]], [('transferring',), ('uploaded',)])

    def test_close_before_the_finish_waits_for_it(self):
        calls = self.upload_stages(['GFP5 file complete id=1 bytes=8 path=save0', 'response complete cmd=0x94',
                                    'response complete cmd=0xb3'])
        self.assertIn(('waiting_receipts',), [c.args for c in calls])
        self.assertEqual(calls[-1].args, ('uploaded',))

    def test_a_file_after_an_empty_close_clears_its_hint(self):
        # the PS5 closed before any file was confirmed, then the receipts came late: "The PS5 stopped before any file
        # arrived" goes, and the job waits for the rest as after any close
        calls = self.upload_stages(['response complete cmd=0x94', 'GFP5 file complete id=1 bytes=8 path=save0',
                                    'GFP5 file complete id=1 bytes=8 path=save1', 'response complete cmd=0xb3'], count=2)
        hint = next(i for i, c in enumerate(calls) if c.kwargs.get('hint') == 'upload_no_files_yet')
        self.assertEqual((calls[hint + 1].args, calls[hint + 1].kwargs), (('waiting_receipts',), {'hint': None}))
        self.assertEqual(calls[-1].args, ('uploaded',))

    def test_the_last_file_after_an_empty_close_clears_its_hint(self):
        calls = self.upload_stages(['response complete cmd=0xb3', 'response complete cmd=0x94',
                                    'GFP5 file complete id=1 bytes=8 path=save0'])
        hint = next(i for i, c in enumerate(calls) if c.kwargs.get('hint') == 'upload_no_files_yet')
        self.assertEqual([(c.args, c.kwargs) for c in calls[hint + 1:]], [(('transferring',), {'hint': None, 'keyBusy': False}), (('uploaded',), {})])

    # pull request #40, from Isaac吃人's report (GitHub issue #43): a request the transfer code had no answer for, then a
    # close before any file. The source ends the control connection after a control request it doesn't support, so the
    # PS5's close comes on a new connection.
    UNSUPPORTED = ['[tcp] connection from console', '[compat] unsupported control request cmd=0xc0 sub=8 size=0',
                   '[cmd] response complete cmd=0xc0', '[tcp] connection from console']
    NO_VALUE = '[compat] no registry value cmd=0xb5 sub=30 key=0x8c0 type=1 size=3'

    def test_a_close_after_an_unsupported_request_adds_the_note(self):
        calls = self.upload_stages(self.UNSUPPORTED + ['[cmd] response complete cmd=0x94'], ended=False)
        self.assertEqual((calls[-1].args, calls[-1].kwargs), (('waiting_console',), {'hint': 'upload_no_files_unsupported'}))
        self.assertIn(self.UNSUPPORTED[1], [c.args[0] for c in self.log.call_args_list])

    def test_a_registry_key_without_a_value_adds_the_note(self):
        calls = self.upload_stages(['[data] connection from console', self.NO_VALUE, '[cmd] response complete cmd=0x94'],
                                   ended=False)
        self.assertEqual(calls[-1].kwargs, {'hint': 'upload_no_files_unsupported'})
        self.assertIn(self.NO_VALUE, [c.args[0] for c in self.log.call_args_list])

    def test_the_note_goes_once_a_file_starts(self):
        # the PS5 went on after the request: a close while the first file is still on its way says nothing about it
        calls = self.upload_stages([self.NO_VALUE, '[data] GFP5 id=1 type=2 path=save0 size=8', 'response complete cmd=0x94'],
                                   ended=False)
        self.assertEqual(calls[-1].kwargs, {'hint': 'upload_no_files_yet'})

    def test_the_note_is_only_for_the_close_after_the_request(self):
        # the PS5 tried again and stopped once more without asking: the hint of pull request #32 alone
        lines = self.UNSUPPORTED + ['[cmd] response complete cmd=0x94', '[tcp] connection from console',
                                    '[cmd] response complete cmd=0x94']
        calls = self.upload_stages(lines, ended=False)
        hints = [c.kwargs['hint'] for c in calls if c.args == ('waiting_console',) and 'hint' in c.kwargs]
        self.assertEqual(hints, ['upload_no_files_unsupported', 'upload_no_files_yet'])

    def test_the_wait_after_a_late_first_file_runs_out(self):
        gate = threading.Event()

        def stream():                   # the PS5 sends nothing more after the first file
            yield 'response complete cmd=0x94'
            yield 'GFP5 file complete id=1 bytes=8 path=save0'
            gate.wait(10)
        t0 = time.monotonic()
        try:
            with patch.object(app, 'UPLOAD_RECEIPT_WAIT', 0.2):
                self.upload_stages(stream(), ended=False, error='upload_incomplete', count=2)
        finally:
            gate.set()
        self.assertLess(time.monotonic() - t0, 5)

    def test_eof_before_console_close_preserves_retry(self):
        # every file arrived but the PS5 never closed: not "only part of the save" (#125), still not marked sent
        self.upload_stages(['GFP5 file complete id=1 bytes=8 path=save0', 'response complete cmd=0xb3'],
                           ended=False, error='upload_unconfirmed')

    def test_all_files_without_finish_is_unconfirmed(self):
        # GitHub issue #125: 9 of 9 files arrived, the PS5 closed, but its finish (0xb3) never came
        paths = [self.SAVE % i for i in range(3)]
        lines = ['GFP5 file complete id=1 bytes=8 path=' + p for p in paths]
        with patch.object(app, 'UPLOAD_RECEIPT_WAIT', 0.05):
            self.upload_stages(lines + ['response complete cmd=0x94'], ended=False, error='upload_unconfirmed', paths=paths)
        self.assertEqual(self.failure.detail, '3 of 3 files arrived; the PS5 didn\'t finish the transfer')
        # one file short is still upload_incomplete
        self.upload_stages(lines[:2] + ['response complete cmd=0xb3', 'response complete cmd=0x94'], ended=False,
                           error='upload_incomplete', paths=paths)

    def test_unconfirmed_message_in_every_language(self):
        repo = Path(__file__).resolve().parents[1]
        js = (repo / 'ui' / 'app.js').read_text(encoding='utf-8')
        text = re.search(r"\n    upload_unconfirmed: '([^']+)',", js)[1]
        self.assertIn('Save Garage sent every file', text)
        self.assertNotIn('—', text)
        files = sorted((repo / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            self.assertTrue(d.get(text), f.name)
            self.assertNotIn('—', d[text])

    def test_quit_waits_for_the_last_receipts(self):
        # the PS5 is still getting the last files: closing Save Garage now would cut them off
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), '/api/quit', 'POST', 'HTTP/1.1'
        h.requestline, h.headers = 'POST /api/quit HTTP/1.1', {'Host': 'localhost', 'Content-Length': '0'}
        h.rfile, h.wfile = io.BytesIO(), io.BytesIO()
        with patch.dict(app.JOB, status='running', stage='waiting_receipts'), patch.object(app.threading, 'Thread') as exit_later:
            h.do_POST()
        self.assertIn(b'"error": "busy"', h.wfile.getvalue())
        exit_later.assert_not_called()

    def test_unknown_interface_and_unrelated_messages(self):
        with patch('psutil.net_if_addrs', return_value={}):
            with self.assertRaises(dt_source.LocalIPv6Unavailable) as failure:
                dt_source.local_link_local(self.sock)
            self.assertIsNone(failure.exception.adapter)
        for line in ('[cmd] session ended: timed out', '[network] invalid', '[network] {}'):
            self.assertIsNone(app.upload_network_hint(line))


class UnansweredRequestLineTests(unittest.TestCase):
    """dt_source's [compat] line for a request it has no answer for (pull request #40, GitHub issue #43): the command, the
    PS5's running number for the request (sub) and the size, never the payload or the PS5 user's ID. The answers stay
    as they were."""
    USER = 0x1234abcd                   # a made-up PS5 user ID, which no [compat] line may show

    def serve(self, run, records):
        """Run serve_command or serve_data over a handshake and these decrypted records, keeping what they send back."""
        records, sent, out = list(records), [], io.StringIO()
        keep = lambda sock, key, nonce, sequence, data: sent.append(data)
        with patch.object(dt_source, 'recv_exact', return_value=bytes(64)), \
                patch.object(dt_source, 'derive_session', return_value=(b'k', b'k', b'n', b'n')), \
                patch.object(dt_source, 'recv_record', side_effect=lambda *args: records.pop(0)), \
                patch.object(dt_source, 'send_record', side_effect=keep), \
                patch.object(dt_source, 'send_command_record', side_effect=keep), redirect_stdout(out):
            run(Mock(), 'oracle', 0)
        self.assertEqual(records, [])
        return sent, out.getvalue().splitlines()

    def test_unknown_control_request(self):
        # result 2 with no body, then the source ends the control connection, as before
        sent, lines = self.serve(dt_source.serve_command, [b'', struct.pack('<BBHIQ', 0xc0, 8, 0x140, 0, 0)])
        self.assertEqual(sent, [struct.pack('<BBHIQ', 0xc0, 8, 0x140, 2, 0)])
        self.assertIn('[compat] unsupported control request cmd=0xc0 sub=8 size=0', lines)

    def test_unknown_data_request(self):
        # no answer, and the data connection ends, as before
        sent, lines = self.serve(dt_source.serve_data, [b'', struct.pack('<BBHIQ', 0xc1, 9, 0x140, 0, 0)])
        self.assertEqual(sent, [])
        self.assertIn('[compat] unsupported data request cmd=0xc1 sub=9 size=0', lines)

    def test_registry_key_without_a_value(self):
        # issue #43: a Japanese PS5 asked for user registry key 0x8c0 (type 1, 3 bytes) before the send-back failed; it gets
        # three zero bytes, as before
        body = struct.pack('<IIIIQ', self.USER, 0x8c0, 1, 0, 3)
        sent, lines = self.serve(dt_source.serve_data, [b'', struct.pack('<BBHIQ', 0xb5, 30, 0x140, 0, len(body)), body,
                                                        struct.pack('<BBHIQ', 0xb3, 31, 0x140, 0, 0)])
        self.assertEqual(sent[:3], [struct.pack('<BBHIQ', 0xb5, 30, 0x140, 0, 0),
                                    struct.pack('<I', 0x35525547) + body[:12] + body[16:], bytes(3)])
        self.assertIn('[compat] no registry value cmd=0xb5 sub=30 key=0x8c0 type=1 size=3', lines)
        compat = [line for line in lines if line.startswith('[compat]')]
        self.assertFalse([line for line in compat if '%x' % self.USER in line.lower()])


class IPv4SendBackTests(unittest.TestCase):
    """IPv4 send-back (issue #48): with DT_FORCE_LEGACY=1 a PS5 that asks for the newer console info (01000000 at bytes
    52-55 of its power request) gets the legacy one, the reply every console got in 1.30.0, so its data comes over IPv4;
    without it the newer reply and the IPv6 data listener, as before."""
    LINK_LOCAL = bytes.fromhex('fe80000000000000' + '0000000000000001')

    def setUp(self):
        dt_source.POWER_REQUESTS.clear()
        dt_source.DATA_SEEN.clear()
        dt_source.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
        dt_source.V4_FALLBACK.update(on=False, since=None, address=None)

    @staticmethod
    def power_request(extended=True):
        body = bytearray(88)
        struct.pack_into('<I', body, 44, 3)                 # hardware 3, as a PS5 Pro or Slim on 14.23
        struct.pack_into('<I', body, 48, 0x292)
        if extended:
            body[52:56] = dt_source.EXTENDED_FLAG
        struct.pack_into('<I', body, 76, 0x14230000)
        struct.pack_into('<I', body, 84, 1)
        return bytes(body)

    def serve(self, env, extended=True):
        """serve_command over a 0x93 power request and a 0x92 that ends it: what it sent, its lines, the IPv6 listener's
        preparation and the link-local pick (both mocks)."""
        records = [b'', struct.pack('<BBHIQ', 0x93, 5, 0x140, 0, 88), self.power_request(extended),
                   struct.pack('<BBHIQ', 0x92, 6, 0x140, 0, 0)]
        sent, out, prepare = [], io.StringIO(), Mock()
        keep = lambda sock, key, nonce, sequence, data: sent.append(data)
        environ = {k: v for k, v in os.environ.items() if k != 'DT_FORCE_LEGACY'}
        environ.update(env)
        with patch.dict(os.environ, environ, clear=True), \
                patch.object(dt_source, 'recv_exact', return_value=bytes(64)), \
                patch.object(dt_source, 'derive_session', return_value=(b'k', b'k', b'n', b'n')), \
                patch.object(dt_source, 'recv_record', side_effect=lambda *args: records.pop(0)), \
                patch.object(dt_source, 'send_command_record', side_effect=keep), \
                patch.object(dt_source, 'watch_data_connection'), \
                patch.object(dt_source, 'select_link_local', return_value=self.LINK_LOCAL) as pick, redirect_stdout(out):
            sock = Mock()
            sock.getpeername.return_value = ('fe80::abcd%3', 1234)
            sock.getsockname.return_value = ('fe80::1%3', 1005)
            dt_source.serve_command(sock, 'oracle', 0, prepare, {})
        self.assertEqual(records, [])
        return sent, out.getvalue().splitlines(), prepare, pick

    def test_forced_gives_the_legacy_console_info(self):
        sent, lines, prepare, pick = self.serve({'DT_FORCE_LEGACY': '1'})
        self.assertEqual(sent[0], struct.pack('<BBHIQ', 0x93, 5, 0x140, 0, 72))
        info = sent[1]
        self.assertEqual(struct.unpack_from('<I', info, 40)[0], 1)                 # the legacy layout
        self.assertEqual(info[48:64], dt_source.DATA_ADDRESS)                       # the IPv4 data address
        prepare.assert_not_called()
        pick.assert_not_called()
        self.assertIn('[compat] IPv4 send-back: the PS5 asked for the newer console info and gets the legacy one', lines)
        self.assertNotIn('[compat] legacy console info and data listener', lines)

    def test_not_forced_gives_the_newer_console_info(self):
        sent, lines, prepare, pick = self.serve({})
        self.assertEqual(sent[1][56:72], self.LINK_LOCAL)
        prepare.assert_called_once()
        pick.assert_called_once()
        self.assertIn('[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys', lines)

    def test_auto_fallback_advertises_global_after_repeated_power_requests(self):
        # issue #56: after the console has re-sent the power request without opening a data connection, advertise a
        # global IPv6 instead of link-local. Pre-seed one below the threshold so this request crosses it.
        GLOBAL = bytes.fromhex('20010db8000000000000000000000abc')
        dt_source.POWER_REQUESTS['fe80::abcd%3'] = dt_source.AUTO_GLOBAL_AFTER - 1
        with patch.object(dt_source, 'local_global_ipv6', return_value=GLOBAL) as glob:
            sent, lines, prepare, pick = self.serve({})
        glob.assert_called_once()
        pick.assert_not_called()
        self.assertEqual(sent[1][56:72], GLOBAL)
        self.assertTrue(any('advertising a global IPv6 data address' in l for l in lines))

    def test_a_working_console_with_a_data_connection_stays_on_link_local(self):
        # a console that already opened a data connection is never auto-switched, even past the threshold
        dt_source.POWER_REQUESTS['fe80::abcd%3'] = dt_source.AUTO_GLOBAL_AFTER + 5
        dt_source.DATA_SEEN.add('fe80::abcd%3')
        sent, lines, prepare, pick = self.serve({})
        pick.assert_called_once()
        self.assertEqual(sent[1][56:72], self.LINK_LOCAL)

    def test_a_console_that_asks_for_the_legacy_info_is_unchanged(self):
        for env in ({}, {'DT_FORCE_LEGACY': '1'}):
            sent, lines, prepare, pick = self.serve(env, extended=False)
            self.assertEqual(sent[1][48:64], dt_source.DATA_ADDRESS)
            self.assertIn('[compat] legacy console info and data listener', lines)
            prepare.assert_not_called()


class TransferPathNoteTests(unittest.TestCase):
    """The Show details lines for how far the PS5 got (issue #48): it searched, and which answer it got."""

    def test_the_answer_the_ps5_got(self):
        note = app.transfer_path_note
        self.assertEqual(note('[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys'),
                         'The PS5 asked for the newer kind of answer: its data comes over IPv6.')
        self.assertEqual(note('[compat] IPv4 send-back: the PS5 asked for the newer console info and gets the legacy one'),
                         'The PS5 asked for the newer kind of answer and got the older one (IPv4 send-back): '
                         'its data comes over IPv4.')
        self.assertEqual(note('[compat] legacy console info and data listener'),
                         'The PS5 got the older kind of answer: its data comes over IPv4.')
        for other in ('[cmd] 0x91 sub=1 version=0x140 body=88', '[compat] unsupported control request cmd=0xc0 sub=8 size=0',
                      '[ddp] 192.168.1.20: SRCH', ''):
            self.assertIsNone(note(other))

    def test_the_search_line(self):
        self.assertTrue(app.SEARCH_LINE.match('[ddp] 192.168.1.20: srch'))
        self.assertTrue(app.SEARCH_LINE.match('[ddp] fe80::1%4: srch'))
        self.assertFalse(app.SEARCH_LINE.match('[ddp] advertising data address 192.168.1.5 (route toward 192.168.1.20), '
                                               'data port 1005'))
        self.assertFalse(app.SEARCH_LINE.match('[ddp] 192.168.1.20: launch4'))


class ShouldAdvertiseGlobalTests(unittest.TestCase):
    """The send-back global-IPv6 decision (issue #56): forced by DT_ADVERTISE=global, or auto after repeated power
    requests with no data connection; never when the console has already opened a data connection."""

    def setUp(self):
        dt_source.POWER_REQUESTS.clear()
        dt_source.DATA_SEEN.clear()
        dt_source.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
        dt_source.V4_FALLBACK.update(on=False, since=None, address=None)
        for k in ('DT_ADVERTISE', 'DT_NO_AUTO_GLOBAL'):
            os.environ.pop(k, None)

    tearDown = setUp

    def test_off_by_default(self):
        self.assertEqual(dt_source.should_advertise_global('2001:db8::5'), (False, None))

    def test_forced_by_env(self):
        os.environ['DT_ADVERTISE'] = 'global'
        want, why = dt_source.should_advertise_global('2001:db8::5')
        self.assertTrue(want); self.assertEqual(why, 'DT_ADVERTISE=global')

    def test_auto_after_threshold_with_no_data(self):
        ip = '2001:db8::5'
        dt_source.POWER_REQUESTS[ip] = dt_source.AUTO_GLOBAL_AFTER - 1
        self.assertEqual(dt_source.should_advertise_global(ip)[0], False)
        dt_source.POWER_REQUESTS[ip] = dt_source.AUTO_GLOBAL_AFTER
        self.assertTrue(dt_source.should_advertise_global(ip)[0])

    def test_never_once_a_data_connection_opened(self):
        ip = '2001:db8::5'
        dt_source.POWER_REQUESTS[ip] = dt_source.AUTO_GLOBAL_AFTER + 5
        dt_source.DATA_SEEN.add(ip)
        self.assertEqual(dt_source.should_advertise_global(ip)[0], False)

    def test_auto_can_be_disabled_but_force_still_wins(self):
        ip = '2001:db8::5'
        dt_source.POWER_REQUESTS[ip] = dt_source.AUTO_GLOBAL_AFTER + 1
        os.environ['DT_NO_AUTO_GLOBAL'] = '1'
        self.assertEqual(dt_source.should_advertise_global(ip)[0], False)
        os.environ['DT_ADVERTISE'] = 'global'
        self.assertTrue(dt_source.should_advertise_global(ip)[0])


class AdvertiseSettingTests(unittest.TestCase):
    """--advertise-address / DT_ADVERTISE parsing (issue #56): 'global' is a keyword, not a literal IP."""

    def test_global_keyword_is_not_pinned(self):
        self.assertEqual(dt_source.advertise_setting('global'), ('global', None))
        self.assertEqual(dt_source.advertise_setting('  GLOBAL '), ('global', None))

    def test_empty_means_auto(self):
        self.assertEqual(dt_source.advertise_setting(''), ('auto', None))
        self.assertEqual(dt_source.advertise_setting(None), ('auto', None))

    def test_a_literal_ip_is_pinned(self):
        mode, packed = dt_source.advertise_setting('192.168.0.5')
        self.assertEqual(mode, 'pin')
        self.assertEqual(packed, ipaddress.ip_address('::ffff:192.168.0.5').packed)
        self.assertEqual(dt_source.advertise_setting('fe80::1')[0], 'pin')

    def test_a_bad_value_raises(self):
        with self.assertRaises(ValueError):
            dt_source.advertise_setting('notanip')


class LocalGlobalIPv6Tests(unittest.TestCase):
    """The experimental DT_ADVERTISE=global send-back path (issue #56): advertise a global IPv6 on the peer's
    prefix instead of the PC's link-local address."""

    def setUp(self):
        self.sock = Mock()
        self.sock.getsockname.return_value = ('192.0.2.1', 1234)

    def test_prefers_a_global_address_on_the_peers_prefix(self):
        self.sock.getpeername.return_value = ('2001:db8:1::5', 41234)
        adapters = {'Wi-Fi': ['192.0.2.1', 'fe80::2%5', '2001:db8:9::a', '2001:db8:1::b'],
                    'VPN': ['2001:db8:1::c']}
        with patch.object(dt_source, 'adapter_addresses', return_value=adapters):
            self.assertEqual(dt_source.local_global_ipv6(self.sock),
                             ipaddress.IPv6Address('2001:db8:1::b').packed)

    def test_falls_back_to_any_global_when_no_prefix_match(self):
        self.sock.getpeername.return_value = ('198.51.100.9', 41234)   # IPv4 peer: no prefix to match
        adapters = {'Wi-Fi': ['192.0.2.1', 'fe80::2%5', '2001:db8:9::a']}
        with patch.object(dt_source, 'adapter_addresses', return_value=adapters):
            self.assertEqual(dt_source.local_global_ipv6(self.sock),
                             ipaddress.IPv6Address('2001:db8:9::a').packed)

    def test_raises_when_only_link_local_is_available(self):
        self.sock.getpeername.return_value = ('2001:db8:1::5', 41234)
        adapters = {'Wi-Fi': ['192.0.2.1', 'fe80::2%5']}
        with patch.object(dt_source, 'adapter_addresses', return_value=adapters):
            with self.assertRaises(dt_source.LocalIPv6Unavailable):
                dt_source.local_global_ipv6(self.sock)


class FormatDataAddressTests(unittest.TestCase):
    """The send-back diagnostic that logs the data address the console is told to use (issue #56)."""

    def test_ipv4_mapped(self):
        packed = bytes.fromhex("00000000000000000000ffffc0a8006f")
        self.assertEqual(dt_source.format_data_address(packed), "IPv4 192.168.0.111")

    def test_ipv6_link_local_is_flagged(self):
        packed = ipaddress.ip_address("fe80::a1b:2c3d:4e5f:6071").packed
        self.assertEqual(dt_source.format_data_address(packed), "IPv6 link-local fe80::a1b:2c3d:4e5f:6071")

    def test_ipv6_global(self):
        packed = ipaddress.ip_address("2001:db8::abcd").packed
        self.assertEqual(dt_source.format_data_address(packed), "IPv6 2001:db8::abcd")
