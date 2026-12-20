# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""What "Your save is back on the PS5" proves (1.56.0), and the stall watchdog (GitHub #189).

rapidcarcano87 (1.55.0, Discord) pasted the job box of a send-back waiting at "Waiting for Data Transfer on the PS5"
after the PS5 read the save list and stopped (CE-120064-3). Its list of steps ended with the step still to come, "Your
save is back on the PS5", and he and the support bot read it as done. The engine never got there: its stage uploaded
needs every file of the manifest sent whole and the PS5's finish (0xB3) and close (0x94). These tests hold it to that,
over lines and over the real dt_source with a simulated PS5 (tests/test_sendback_second_session.py's, over loopback
sockets: nothing goes to a network), and check the steps to come now say they haven't happened.

#189 sat 297 minutes after "echo done": the PS5 never asked for the save. The watchdog ends such a send-back with
upload_stalled, whose card suggests Send over IPv4 and the hotspot test."""
import json
import re
import socket
import struct
import sys
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(HERE)]
import app  # noqa: E402
import test_sendback_second_session as sim  # noqa: E402
from test_send_back_hints import translated  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

CATALOGUE = ["[tcp] connection from ('192.0.2.2', 50000)", "[data] connection from ('192.0.2.2', 50001)",
             '[data] cmd=0xb2 sub=1 version=0x130 body=8', '[data] body (8 bytes): 0100000001000000']
ECHO = ['[data] cmd=0x92 sub=4 version=0x140 body=4000000', '[data] echo request: 4000000 bytes, flags=0x0',
        '[data] echo done: 4000000 bytes in 1 records, after 0.7 s']
FINISH = ['[cmd] 0xb3 sub=10 version=0x140 body=8', '[cmd] body: 0200000000000000', '[cmd] response complete cmd=0xb3']
CLOSE = ['[cmd] 0x94 sub=11 version=0x140 body=8', '[cmd] body: 0100000000000000', '[cmd] response complete cmd=0x94']


def done(path, size=8, entry=1):
    return '[data] GFP5 file complete id=%d bytes=%d path=%s' % (entry, size, path)


class Harness(unittest.TestCase):
    def send(self, lines, manifest=None, fail=True):
        """job_upload over the transfer tool's lines (a list, or a generator that may block): (stage calls, log lines,
        the Fail or None, whether the download was marked sent)."""
        manifest = manifest or {'1': {'files': [{'path': 'save0', 'size': 8}, {'path': 'save1', 'size': 8}]}}
        with TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps(manifest))
            state = {'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'remember_recovery'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'source_snapshot', return_value=Path(directory)))
            logs = []
            stack.enter_context(patch.object(app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=lines)))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            error = None
            try:
                app.job_upload()
            except app.Fail as e:
                error = e
            sent = (Path(directory) / 'uploaded').exists()
        if fail:
            self.assertIsNotNone(error, 'the send-back ended well')
            self.assertFalse(sent)
            self.assertNotIn(('uploaded',), [c.args for c in stages.call_args_list])
        return stages.call_args_list, logs, error, sent


class SuccessMeansTheFilesWent(Harness):
    def test_every_file_finish_and_close_is_success(self):
        calls, logs, error, sent = self.send(CATALOGUE + ECHO + [done('save0'), done('save1')] + FINISH + CLOSE, fail=False)
        self.assertIsNone(error)
        self.assertTrue(sent)
        self.assertEqual(calls[-1].args, ('uploaded',))
        self.assertIn('The PS5 ended the transfer session (0x94, body 0100000000000000).', logs)

    def test_the_catalogue_and_echo_alone_never_end_well(self):
        _, _, error, _ = self.send(CATALOGUE + ECHO)
        self.assertEqual(error.code, 'upload_failed')

    def test_a_finish_and_close_without_any_file_never_end_well(self):
        # the PS5's own "transfer complete" path, with no file taken from Save Garage
        calls, _, error, _ = self.send(CATALOGUE + ECHO + FINISH + CLOSE)
        self.assertEqual(error.code, 'upload_failed')
        self.assertEqual(calls[-1].kwargs.get('hint'), 'upload_save_on_ps5')

    def test_part_of_the_save_never_ends_well(self):
        _, _, error, _ = self.send(CATALOGUE + [done('save0')] + FINISH + CLOSE)
        self.assertEqual(error.code, 'upload_incomplete')
        self.assertIn('missing save1', error.detail)

    def test_a_file_cut_short_never_ends_well(self):
        _, _, error, _ = self.send(CATALOGUE + [done('save0'), done('save1', 7)] + FINISH + CLOSE)
        self.assertEqual(error.code, 'upload_incomplete')

    def test_files_of_another_save_never_end_well(self):
        # the PS5 taking another entry: its files aren't this upload's, whatever their names
        _, _, error, _ = self.send(CATALOGUE + [done('save0', entry=2), done('save1', entry=2)] + FINISH + CLOSE)
        self.assertEqual(error.code, 'upload_incomplete')
        self.assertIn('not one of the files sent', error.detail)

    def test_the_same_file_twice_never_covers_another(self):
        _, _, error, _ = self.send(CATALOGUE + [done('save0'), done('save0')] + FINISH + CLOSE)
        self.assertEqual(error.code, 'upload_incomplete')


class RealTransferCode(unittest.TestCase):
    """The real dt_source against a simulated PS5 on 14.40, its printed lines fed to job_upload."""

    @classmethod
    def setUpClass(cls):
        if not sim.ipv6_loopback():
            raise unittest.SkipTest('needs an IPv6 loopback address')

    def lines_of(self, ps5_class):
        case = sim.SecondDataSession('test_the_files_come_on_the_second_data_connection')
        case.setUp()
        try:
            with patch.object(sim, 'FakePS5', ps5_class):
                ps5, lines, error = case.send_back()
            manifest = json.loads(case.manifest.read_text())
        finally:
            case.doCleanups()
        return ps5, lines, error, manifest

    def outcome(self, lines, manifest):
        return Harness.send(self, lines, manifest, fail=False)

    def test_a_whole_transfer_is_success(self):
        ps5, lines, error, manifest = self.lines_of(sim.FakePS5)
        self.assertIsNone(error)
        self.assertEqual(sorted(ps5.files), sorted(p['path'] for p in manifest[str(sim.ENTRY)]['files']))
        calls, logs, failure, sent = self.outcome(lines, manifest)
        self.assertIsNone(failure)
        self.assertTrue(sent)
        self.assertEqual(calls[-1].args, ('uploaded',))
        self.assertTrue(any(m.startswith('The PS5 ended the transfer session (0x94, body 01') for m in logs), logs)

    def test_a_ps5_that_reads_the_list_and_says_complete_without_a_file(self):
        class NoFile(sim.FakePS5):
            def run(self):                  # catalogue and Echo, then its finish and close: no 0xb2 for the files
                ctl = sim.Channel(socket.create_connection(('127.0.0.1', self.command_port), timeout=10), data=False)
                self.answer(ctl, 0x91, 0)
                data = self.connect_data(self.advertised[-1])
                data.request(0xa0, 2, bytes.fromhex('0b00000000000000'))
                [data.header() for _ in range(7)]
                data.request(0xb2, 3, struct.pack('<II', 1, 1).ljust(96, b'\0'))
                h = data.header()
                got = 0
                while got < h.size:
                    got += len(data.recv())
                ctl.request(0xb3, 10, bytes.fromhex('0200000000000000'))
                ctl.header()
                ctl.request(0x94, 11, bytes.fromhex('0000000000000000'))
                ctl.header()
                data.sock.close()
                ctl.sock.close()
        ps5, lines, error, manifest = self.lines_of(NoFile)
        self.assertEqual(ps5.files, {})
        calls, _, failure, sent = self.outcome(lines, manifest)
        self.assertFalse(sent)
        self.assertNotIn(('uploaded',), [c.args for c in calls])
        self.assertIsNotNone(failure)

    def test_a_ps5_that_stops_part_way(self):
        class Partial(sim.FakePS5):
            def run(self):                  # the files' request on the first data connection, then it hangs up after
                ctl = sim.Channel(socket.create_connection(('127.0.0.1', self.command_port), timeout=10), data=False)
                self.answer(ctl, 0x91, 0)   # the first file, without its finish, and closes with a zero body
                data = self.connect_data(self.advertised[-1])
                data.request(0xb2, 9, struct.pack('<II', 2, sim.ENTRY).ljust(96, b'\0'))
                data.header()
                header = data.recv()
                size = struct.unpack_from('<Q', header, 240)[0]
                path = header[276:1300].split(b'\0', 1)[0].decode()
                got = bytearray()
                while len(got) < size:
                    got += data.recv()
                self.files[path] = bytes(got)
                data.sock.close()
                ctl.request(0x94, 11, bytes.fromhex('0000000000000000'))
                ctl.header()
                ctl.sock.close()
        ps5, lines, _, manifest = self.lines_of(Partial)
        self.assertEqual(len(ps5.files), 1)
        calls, _, failure, sent = self.outcome(lines, manifest)
        self.assertFalse(sent)
        self.assertNotIn(('uploaded',), [c.args for c in calls])
        # the PC may have handed the last file to the network before the PS5 hung up: then every file was sent, and
        # the missing finish still keeps it from success (upload_unconfirmed)
        self.assertIn(failure.code, ('upload_incomplete', 'upload_unconfirmed'))


class StallWatchdog(Harness):
    def blocking(self, lines, gate):
        def stream():
            yield from lines
            gate.wait(10)               # the PS5 sends nothing more
        return stream()

    def stalled(self, lines, limit=0.3, files_limit=5):
        gate = threading.Event()
        t0 = time.monotonic()
        try:
            with patch.object(app, 'UPLOAD_STALL', limit), patch.object(app, 'UPLOAD_STALL_FILES', files_limit):
                result = self.send(self.blocking(lines, gate))
        finally:
            gate.set()
        return result, time.monotonic() - t0

    def test_after_the_echo_it_stops_with_upload_stalled(self):
        # GitHub #189's log: catalogue, Echo, then nothing for 297 minutes
        (_, logs, error, _), took = self.stalled(CATALOGUE + ECHO)
        self.assertLess(took, 5)
        self.assertEqual(error.code, 'upload_stalled')
        self.assertIn('after the speed check (echo done)', error.detail)
        self.assertIn('0 of 2 files arrived', error.detail)
        self.assertTrue(any(m.startswith('Stopped waiting: nothing from the PS5') for m in logs), logs)

    def test_after_the_catalogue_alone(self):
        (_, _, error, _), _ = self.stalled(CATALOGUE)
        self.assertEqual(error.code, 'upload_stalled')
        self.assertIn('after the transfer catalogue', error.detail)

    def test_part_way_through_the_files_it_uses_the_longer_limit(self):
        lines = CATALOGUE + ['[data] GFP5 id=1 type=2 path=save0 size=8', done('save0')]
        (_, _, error, _), took = self.stalled(lines, limit=0.1, files_limit=0.6)
        self.assertEqual(error.code, 'upload_stalled')
        self.assertIn('after file 1 of 2', error.detail)
        self.assertGreaterEqual(took, 0.5)

    def test_not_armed_before_the_ps5_starts_on_the_data_connection(self):
        # waiting for the player to start Data Transfer on the PS5 is not a stall
        gate = threading.Event()
        threading.Timer(1.0, gate.set).start()
        with patch.object(app, 'UPLOAD_STALL', 0.1):
            _, _, error, _ = self.send(self.blocking(["[tcp] connection from ('192.0.2.2', 50000)"], gate))
        self.assertEqual(error.code, 'upload_failed')

    def test_not_armed_after_a_close_before_any_file(self):
        # CE-120064-3: the page shows "The PS5 didn't take the save" with its steps and waits for the player
        gate = threading.Event()
        threading.Timer(1.0, gate.set).start()
        with patch.object(app, 'UPLOAD_STALL', 0.1):
            calls, _, error, _ = self.send(self.blocking(CATALOGUE + ECHO + CLOSE + ['[data] session ended: connection closed'], gate))
        self.assertEqual(error.code, 'upload_failed')
        self.assertEqual(calls[-1].kwargs.get('hint'), 'upload_save_on_ps5')

    def test_data_keeps_it_from_firing(self):
        def stream():
            yield from CATALOGUE
            for _ in range(6):
                time.sleep(0.1)
                yield '[data] GFP5 chunk id=1 offset=2097152 bytes=2097152'
        with patch.object(app, 'UPLOAD_STALL', 0.25), patch.object(app, 'UPLOAD_STALL_FILES', 0.25):
            _, _, error, _ = self.send(stream())
        self.assertEqual(error.code, 'upload_failed')

    def test_the_limits(self):
        self.assertEqual((app.UPLOAD_STALL, app.UPLOAD_STALL_FILES), (900, 1800))


def body(name):
    b = JS[JS.index(name):]
    return b[:b.index('\n  }\n')]


class Page(unittest.TestCase):
    def test_steps_to_come_say_they_have_not_happened(self):
        src = body('function stageList(')
        self.assertIn('i > at', src)
        self.assertIn('STAGE_NEXT[k]', src)
        nxt = JS[JS.index('const STAGE_NEXT'):JS.index('function stageList(')]
        for k in ('console_connected', 'transferring', 'uploaded'):
            self.assertIn(k + ':', nxt)
        self.assertNotIn('back on the PS5', nxt)

    def test_success_only_for_a_send_back_that_ended_well(self):
        self.assertIn("const sentBack = job => job?.kind === 'upload' && job.stage === 'uploaded' && job.status === 'done';", JS)
        self.assertIn('const done = sentBack(job);', JS)
        self.assertNotIn("job.kind === 'upload' && job.stage === 'uploaded'", JS)

    def test_the_ps5_did_not_take_the_save_comes_first(self):
        render = body('function renderJob(')
        self.assertIn("${noFiles ? uploadNoFilesHelp(refusal.hint, refusal) : ''}", render)   # keynote-157: it stays after a reconnect
        self.assertLess(render.index('uploadNoFilesHelp'), render.index('stageList(job)'))
        # consettings-161: User data only first, then the power button, both only while no stop before any file is shown
        self.assertIn('&& !noFiles ? `<div class="callout danger user-data-only" role="note"><strong>${USER_DATA_ONLY}', render)
        self.assertIn('<div class="callout"><strong>${NO_POWER}', render)
        self.assertIn('The PS5 didn’t take the save', body('function uploadNoFilesHelp('))

    def test_the_stall_card(self):
        card = JS[JS.index('    upload_stalled: {'):]
        card = card[:card.index('\n    nothing_to_upload')]
        self.assertIn("fix: {act: 'upload-ipv4', label: 'Send again over IPv4'}", card)
        self.assertIn('phone hotspot', card)
        self.assertIn("help: ['send', 'nw']", card)

    def test_the_load_guide_warns_about_the_old_date(self):
        self.assertIn('Load Game may still show the old date', body('function loadGuide('))

    TEXTS = ['Next: the PS5 connects', 'Next: Save Garage sends your save', 'Last: the PS5 confirms it took every file',
             'The PS5 didn’t take the save',
             'The PS5 stopped asking for the save, so Save Garage stopped waiting. The PS5 didn’t take the save, and your edits are still on this computer.',
             'The PS5 connected and read the save list, then stopped asking for the save. Nothing came from it for several minutes, so Save Garage stopped waiting. Your edits are still on this computer.',
             'Back out of Data Transfer on the PS5, then turn the PS5 off fully and on again.', 'Power, then Turn Off PS5. Not rest mode.',
             'Turn on Send over IPv4 and send again.',
             'Some PS5s ask to get the save over IPv6, which some home networks block. The button below does both.',
             'If it stops again, try a phone hotspot.',
             'Connect the PS5 and this computer to the same phone hotspot and send once. If it works there, the router is the cause.',
             'Send again over IPv4',
             'Go by the save’s name, such as Manual save 2. Load Game may still show the old date: the PS5 can keep a replaced save’s old date in that list.']

    def test_texts_in_the_page_without_em_dashes(self):
        for t in self.TEXTS:
            self.assertIn(t, JS)
            self.assertNotIn('—', t)

    def test_texts_in_every_language(self):
        for t in self.TEXTS:
            self.assertEqual(translated(t), [], t)


if __name__ == '__main__':
    unittest.main()
