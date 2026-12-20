"""User registry values a destination PS5 asks the source for (0xB5), GitHub issue #43: a PS5 that takes only accounts
from Japan asks for key 0x8c0 and finds nothing to transfer while the answer is empty. The download reads that key from
the PS5 for each user and the upload's source answers with it."""
import io
import json
import os
import shutil
import socket
import sqlite3
import struct
import sys
import threading
import unittest
from contextlib import ExitStack, closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
from poc import dt_backend, dt_download, dt_source
from poc.dt_psk_client import recv_exact, recv_record, send_record

TEMPLATE = ROOT / 'vendor' / 'poc' / 'templates' / 'single-save.db'
FIRST, SECOND = 0x10000001, 0x10000002
KEYS = (bytes(range(16)), bytes(range(16, 32)), b'\x01\x02\x03\x04', b'\x05\x06\x07\x08')


def request(user_id, key, value_type=1, size=3):
    return struct.pack('<IIIIQ', user_id, key, value_type, 0, size)


def write_metadata(path, users):
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TEMPLATE, path)
    with closing(sqlite3.connect(path)) as db:
        db.execute('DELETE FROM user_info_tbl')
        for user_id in users:
            db.execute("INSERT INTO user_info_tbl VALUES (?, 'Player', 0, 0, 'player@example.com', 'Player', '', 'np', "
                       "1, 1, 0, '0011223344556677', 1, 1)", (user_id,))
        db.commit()


def write_registry(root, values):
    path = root / 'Transfer-Metadata' / 'user-registry.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values))


class UserRegistryValueTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        write_metadata(self.root / 'upload' / 'generated-metadata.db', [FIRST])
        for context in (patch.dict(os.environ, DT_ASSETS=str(self.root)),
                        patch.object(dt_source, 'METADATA_PATH', str(self.root / 'upload' / 'generated-metadata.db'))):
            context.start()
            self.addCleanup(context.stop)
        os.environ.pop('DT_USER_REGISTRY', None)

    def answer(self, body):
        out = io.StringIO()
        with redirect_stdout(out):
            value = dt_source.user_registry_value(body, 30)
        return value, out.getvalue()

    def test_0x8c0_is_the_value_the_ps5_gave_for_that_user_when_downloading(self):
        write_registry(self.root, {'10000001': {'0x8c0': b'jp\0'.hex()}, '10000002': {'0x8c0': b'gb\0'.hex()}})
        value, out = self.answer(request(FIRST, 0x8C0))
        self.assertEqual(value, b'jp\0')
        self.assertIn('registry value for user=0x10000001 key=0x8c0 type=1 from the download', out)
        self.assertNotIn('no registry value', out)
        self.assertEqual(self.answer(request(SECOND, 0x8C0))[0], b'gb\0')

    def test_0x8c0_fits_the_size_the_ps5_asks_for(self):
        write_registry(self.root, {'10000001': {'0x8c0': b'jp\0'.hex()}})
        self.assertEqual(self.answer(request(FIRST, 0x8C0, size=8))[0], b'jp' + bytes(6))
        self.assertEqual(self.answer(request(FIRST, 0x8C0, size=1))[0], b'j')

    def test_0x8c0_without_a_value_is_answered_as_before(self):
        cases = [
            ('no file', None, request(FIRST, 0x8C0)),
            ('another user', {'10000002': {'0x8c0': b'jp\0'.hex()}}, request(FIRST, 0x8C0)),
            ('another type', {'10000001': {'0x8c0': b'jp\0'.hex()}}, request(FIRST, 0x8C0, value_type=2)),
            ('unreadable file', 'not json', request(FIRST, 0x8C0)),
            ('not hex', {'10000001': {'0x8c0': 'jp'}}, request(FIRST, 0x8C0)),
        ]
        for name, registry, body in cases:
            with self.subTest(name):
                path = self.root / 'Transfer-Metadata' / 'user-registry.json'
                path.unlink(missing_ok=True)
                if isinstance(registry, str):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(registry)
                elif registry is not None:
                    write_registry(self.root, registry)
                value, out = self.answer(body)
                self.assertEqual(value, bytes(3))
                self.assertIn('no registry value for user=0x10000001 key=0x8c0', out)

    def test_other_keys_are_answered_as_before(self):
        write_registry(self.root, {'10000001': {'0x8c0': b'jp\0'.hex(), '0x8c1': b'jp\0'.hex()}})
        value, out = self.answer(request(FIRST, 0x8C1))
        self.assertEqual(value, bytes(3))
        self.assertIn('no registry value for user=0x10000001 key=0x8c1 type=1', out)
        self.assertEqual(self.answer(request(FIRST, 0x101, size=32))[0], b'player@example.com'.ljust(32, b'\0'))

    def test_the_values_of_another_download_when_the_app_names_them(self):
        other = self.root / 'other'
        write_registry(other, {'10000001': {'0x8c0': b'jp\0'.hex()}})
        with patch.dict(os.environ, DT_USER_REGISTRY=str(other / 'Transfer-Metadata' / 'user-registry.json')):
            self.assertEqual(self.answer(request(FIRST, 0x8C0))[0], b'jp\0')
        self.assertEqual(self.answer(request(FIRST, 0x8C0))[0], bytes(3))


def send_back(test, session, lines, user_id='10000001'):
    """job_upload on a session folder, with the transfer tool's output replaced by lines. Returns its spawn and log."""
    import app
    with ExitStack() as stack:
        upload = Path(session) / 'upload'
        upload.mkdir(parents=True, exist_ok=True)
        (upload / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': [{'path': 'a', 'size': 8}]}}))
        stack.enter_context(patch.dict(app.STATE, {
            'session': str(session), 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'},
            'title': 'game', 'slots': [], 'user': {'name': 'Player', 'id': user_id}, 'entryId': 1}))
        stack.enter_context(patch.dict(app.JOB))
        for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'stage'):
            stack.enter_context(patch.object(app, name))
        stack.enter_context(patch.object(app.slotreuse, 'invalidate_group'))
        log = stack.enter_context(patch.object(app, 'log'))
        spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=lines)))
        with test.assertRaises(app.Fail):
            app.job_upload()
    return spawn, log


class SendBackRegistryTests(unittest.TestCase):
    """Send back gives the transfer tool this download's account registry values, else the newest download's from this
    console that holds the PS5 user: a save deleted from the PS5 can't be downloaded again (issue #43)."""

    def setUp(self):
        import app
        self.app = app
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sessions = Path(folder.name) / 'consoles' / 'id' / 'sessions'
        for context in (patch.object(app, 'DATA', Path(folder.name)),
                        patch.dict(app.STATE, {'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'}})):
            context.start()
            self.addCleanup(context.stop)

    def session(self, name, registry=None):
        (self.sessions / name / 'lib').mkdir(parents=True)
        if registry is not None:
            write_registry(self.sessions / name / 'lib', registry)
        return self.sessions / name

    def registry(self, session):
        return session / 'lib' / 'Transfer-Metadata' / 'user-registry.json'

    def test_this_download_first_then_the_newest_that_holds_the_user(self):
        value = {'0x8c0': b'jp\0'.hex()}
        before = self.session('20261130-180000')            # downloaded before 1.37.0, then deleted from the PS5
        self.assertIsNone(self.app.account_registry(before, '10000001'))
        older = self.session('20261201-090000', {'10000001': value})
        newer = self.session('20261202-090000', {'10000001': value})
        other_user = self.session('20261203-090000', {'10000002': value})
        self.assertEqual(self.app.account_registry(before, '10000001'), self.registry(newer))
        self.assertEqual(self.app.account_registry(before, '10000001'.upper()), self.registry(newer))
        self.assertEqual(self.app.account_registry(older, '10000001'), self.registry(older))
        self.assertEqual(self.app.account_registry(before, '10000002'), self.registry(other_user))
        self.assertIsNone(self.app.account_registry(before, '10000003'))

    def test_send_back_names_the_file_for_the_transfer_tool(self):
        before = self.session('20261130-180000')
        spawn, _ = send_back(self, before, ['[cmd] response complete cmd=0x94'])
        self.assertNotIn('DT_USER_REGISTRY', spawn.call_args.kwargs['env'])
        newer = self.session('20261202-090000', {'10000001': {'0x8c0': b'jp\0'.hex()}})
        spawn, _ = send_back(self, before, ['[cmd] response complete cmd=0x94'])
        self.assertEqual(spawn.call_args.kwargs['env']['DT_USER_REGISTRY'], str(self.registry(newer)))


class FakeSource:
    """A source console on a local socket: dt_source's own data handler, or a handler that declines or hangs up."""

    def __init__(self, test, handler=None):
        self.listener = socket.create_server(('127.0.0.1', 0))
        self.port = self.listener.getsockname()[1]
        self.handler = handler or (lambda client: dt_source.serve_data(client, '127.0.0.1', 0))
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()
        test.addCleanup(self.listener.close)

    def serve(self):
        client, _ = self.listener.accept()
        with client:
            try:
                self.handler(client)
            except (OSError, EOFError, ValueError):
                pass


def handshake(client):
    """The source side of the channel handshake with the test keys; returns the source's next receive sequence."""
    recv_exact(client, 64)
    client.sendall(bytes(64))
    recv_key, _, recv_nonce, _ = KEYS
    recv_record(client, recv_key, recv_nonce, 0)
    return 1


def declining(client):
    """Answers every request with result 2, until the download hangs up."""
    sequence, sent = handshake(client), 0
    while True:
        header = recv_record(client, KEYS[0], KEYS[2], sequence)
        recv_record(client, KEYS[0], KEYS[2], sequence + 1)
        sequence += 2
        cmd, sub, version, _, _ = struct.unpack('<BBHIQ', header)
        send_record(client, KEYS[1], KEYS[3], sent, struct.pack('<BBHIQ', cmd, sub, version, 2, 0))
        sent += 1


def hanging_up(client):
    """Reads the first request and closes the connection."""
    sequence = handshake(client)
    recv_record(client, KEYS[0], KEYS[2], sequence)
    recv_record(client, KEYS[0], KEYS[2], sequence + 1)


class DownloadReadsTheValueTests(unittest.TestCase):
    """The download asks the PS5 for 0x8c0 for each of its users (dt_backend.save_user_registry) and the upload's source
    gives the same bytes back. dt_source's own 0xB5 handler stands in for the PS5: a Japan-only PS5 took its answers."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.console = Path(folder.name) / 'console'
        self.download = Path(folder.name) / 'download'
        write_metadata(self.download / 'Transfer-Metadata' / 'metadata.db', [FIRST, SECOND])
        self.logs = []
        for context in (patch.object(dt_download, 'derive_with_oracle', return_value=KEYS),
                        patch.object(dt_source, 'derive_session', return_value=KEYS),
                        patch.object(dt_backend, 'emit', lambda kind, **v: self.logs.append(v.get('message'))),
                        patch.object(dt_backend, 'REGISTRY_TIMEOUT', 5),
                        patch.dict(os.environ, DT_ASSETS=str(self.console))):
            context.start()
            self.addCleanup(context.stop)

    def read_from(self, source):
        with redirect_stdout(io.StringIO()):
            channel = dt_download.DtChannel('127.0.0.1', source.port, '127.0.0.1', 0, version=0x140)
            try:
                dt_backend.save_user_registry(channel, self.download)
            finally:
                channel.close()
            source.thread.join(5)
        return json.loads((self.download / 'Transfer-Metadata' / 'user-registry.json').read_text())

    def test_the_value_read_while_downloading_is_given_back_on_send_back(self):
        write_registry(self.console, {'10000001': {'0x8c0': b'jp\0'.hex()}})
        self.assertEqual(self.read_from(FakeSource(self)), {'10000001': {'0x8c0': b'jp\0'.hex()}})
        self.assertEqual(self.logs, ['Account registry value 0x8c0: the PS5 gave it for 1 of 2 users'])
        os.environ['DT_ASSETS'] = str(self.download)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(dt_source.user_registry_value(request(FIRST, 0x8C0), 30), b'jp\0')
            self.assertEqual(dt_source.user_registry_value(request(SECOND, 0x8C0), 31), bytes(3))

    def test_a_ps5_that_declines_or_hangs_up_costs_only_the_value(self):
        for handler, problem in ((declining, ''), (hanging_up, ' (EOFError)')):
            with self.subTest(handler.__name__):
                self.logs.clear()
                self.assertEqual(self.read_from(FakeSource(self, handler)), {})
                self.assertEqual(self.logs, ['Account registry value 0x8c0: the PS5 gave it for 0 of 2 users'
                                             + problem])

    def test_only_text_values_are_kept(self):
        self.assertTrue(dt_backend.registry_text(b'jp\0'))
        for value in (b'', bytes(3), b'j\x01\0', b'jp\0x', b'\xe6\x97\xa5'):
            with self.subTest(value=value):
                self.assertFalse(dt_backend.registry_text(value))


class ShowDetailsTests(unittest.TestCase):
    """Send back's Show details names each registry value the PS5 asks for, never the PS5 user's ID."""

    def test_the_line_names_the_key_and_where_the_answer_came_from(self):
        import app
        self.assertEqual(app.registry_note('[data] no registry value for user=0x10000001 key=0x8c0 type=1'),
                         'The PS5 asked for account registry value 0x8c0 (type 1): the download has none, sent empty')
        self.assertEqual(app.registry_note('[data] registry value for user=0x10000001 key=0x8c0 type=1 from the '
                                           'download'),
                         'The PS5 asked for account registry value 0x8c0 (type 1): sent the one from the download')
        for line in ('[data] cmd=0xb5 sub=30 version=0x140 body=24', '[data] body (24 bytes): 0100001000000000',
                     '[data] GRP5 key=0x2020000 size=4'):
            with self.subTest(line=line):
                self.assertIsNone(app.registry_note(line))

    def test_a_send_back_the_ps5_found_nothing_in_says_what_it_asked_for(self):
        import app
        lines = ['[tcp] connection from (...)', '[data] connection from (...)',
                 '[data] cmd=0xb5 sub=30 version=0x140 body=24',
                 '[data] body (24 bytes): 01000010c008000001000000000000000300000000000000',
                 '[data] no registry value for user=0x10000001 key=0x8c0 type=1',
                 '[data] cmd=0x92 sub=31 version=0x140 body=4000000',
                 '[cmd] 0x94 sub=32 version=0x140 body=8', '[cmd] response complete cmd=0x94']
        with TemporaryDirectory() as directory, patch.object(app, 'DATA', Path(directory)):
            _, log = send_back(self, Path(directory) / 'session', lines)
        details = [call.args[0] for call in log.call_args_list]
        self.assertIn('The PS5 asked for account registry value 0x8c0 (type 1): the download has none, sent empty',
                      details)
        self.assertFalse([line for line in details if '10000001' in line])


if __name__ == '__main__':
    unittest.main()
