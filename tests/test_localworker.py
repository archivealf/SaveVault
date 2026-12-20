"""The local worker client (engine/localworker.py) against a fake helper on 127.0.0.1 (fake_helper.py) that speaks
garlic-local-v1 as GarlicTransfer's electron/local_worker.cjs and its tests expect: a key request, decrypt, encrypt and
resign round trips with stored ZIPs, and the frames, sizes, timeouts and archives it must turn down without leaving a
file behind."""
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
import uuid
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))  # fake_helper.py, when run on its own
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic
import localworker
from fake_helper import HELLO, Helper, closed_port, entries_of, frame, keys_for, zip_of

ACCOUNT = '0833114e9585c53c'
IMAGE = 'sdimg_SAVEDATASARC0001'
FOLDER = {IMAGE + '/SARC0001': b'JSAV' + bytes(range(256)) * 16, IMAGE + '/sce_sys/param.sfo': b'\0PSF' + bytes(60),
          IMAGE + '/sce_sys/keystone': bytes(96)}
CLIENT, SERVER = '00112233445566778899aabbccddeeff', 'ffeeddccbbaa99887766554433221100'


def files_in(folder):
    return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob('*'))


class Folder(unittest.TestCase):
    """A save image to send, and an empty folder to decrypt it into."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = self.root / IMAGE
        self.image.write_bytes(b'GFP5' + os.urandom(64 * 1024))
        self.out = self.root / 'work' / 'dec'

    def answer(self, result):
        """A script that takes the input, sends `result` and ends the job with done."""
        def script(peer):
            job = peer.begin()
            peer.input(job)
            peer.result(job, result)
            peer.status(job, 'done')
        return script

    def refused(self, helper, pattern, error=localworker.LocalWorkerError):
        """Decrypting through helper fails with `error` matching `pattern`, and leaves nothing in or next to out. Returns
        the error."""
        with self.assertRaisesRegex(error, pattern) as caught:
            helper.worker.decrypt(str(self.image), str(self.out))
        self.assertEqual(files_in(self.root), sorted([IMAGE, 'work', os.path.join('work', 'dec')]))
        return caught.exception


class KeyRequest(unittest.TestCase):
    def derive(self, worker, **kw):
        self.seen, self.sent = [], []
        return worker.derive(CLIENT, SERVER, on_request=lambda: self.sent.append(1),
                             on_status=lambda n, s, wait: self.seen.append((n, s, wait)), **kw)

    def test_32_bytes_out_and_40_back(self):
        helper = Helper(self)
        keys = self.derive(helper.worker)
        request = bytes.fromhex(CLIENT + SERVER)
        self.assertEqual(helper.requests, [request])
        self.assertEqual(keys, keys_for(request))
        self.assertEqual(len(keys), 40)
        self.assertEqual(self.seen, [(0, 'running', None), (0, 'done', None)])      # as garlic.OracleRelay counts them
        self.assertEqual(self.sent, [1])

    def test_no_keys_in_time(self):
        helper = Helper(self, keys=lambda peer, request: peer.wait_for_close())
        start = time.monotonic()
        with self.assertRaisesRegex(localworker.LocalWorkerError, 'no keys from the local worker within 0.3 s'):
            self.derive(helper.worker, timeout=0.3)
        self.assertLess(time.monotonic() - start, 2)
        self.assertEqual(self.seen, [(0, 'running', None)])         # the relay's log: the worker took too long

    def test_too_few_bytes(self):
        helper = Helper(self, keys=lambda peer, request: peer.write(bytes(39)))
        with self.assertRaisesRegex(localworker.LocalNetworkError, '^network: the local worker closed the connection'):
            self.derive(helper.worker)
        self.assertEqual(self.seen, [(0, 'running', None), (0, 'failed', None)])

    def test_nothing_on_the_key_port(self):
        worker = localworker.LocalWorker('127.0.0.1', closed_port(), closed_port())
        with self.assertRaisesRegex(garlic.NetworkError, "^network: no connection to the local worker's key port "
                                                         r"\(connection refused\)$"):
            self.derive(worker)
        self.assertEqual(self.seen, [(0, 'network', None)])

    def test_nothing_is_asked_once_nobody_waits(self):
        helper = Helper(self)
        with self.assertRaisesRegex(localworker.LocalWorkerError, 'nobody waits for the keys'):
            self.derive(helper.worker, wanted=lambda: False)
        self.assertEqual((helper.requests, self.sent, self.seen), ([], [], []))
        self.assertEqual(self.derive(helper.worker, wanted=lambda: True), keys_for(bytes.fromhex(CLIENT + SERVER)))

    def test_values_that_are_not_16_bytes_are_not_sent(self):
        helper = Helper(self)
        for client, server in ((CLIENT[:-2], SERVER), (CLIENT, SERVER + '00'), ('zz' * 16, SERVER), (None, SERVER)):
            with self.assertRaisesRegex(localworker.LocalWorkerError, '16 bytes each'):
                helper.worker.derive(client, server)
        self.assertEqual(helper.requests, [])


class RoundTrips(Folder):
    def test_decrypt(self):
        image = self.image.read_bytes()

        def script(peer):
            hello = frame(HELLO)
            for part in (hello[:2], hello[2:9], hello[9:]):     # in pieces, as GarlicTransfer's test sends it
                peer.write(part)
                time.sleep(0.01)
            job = peer.message()
            # the whole sce_sys back: without include_sce_sys the helper drops the keystone, and a PS5 deletes an image
            # sealed without it as corrupted (seen on a jailbroken PS5, 2 Dec 2026)
            self.assertEqual((job['type'], job['operation'], job['params']), ('job', 'decrypt', {'include_sce_sys': True}))
            self.assertEqual(str(uuid.UUID(job['id'])), job['id'])
            peer.write(frame({'type': 'log', 'job_id': job['id'], 'msg': 'Processing locally'})
                       + frame({'type': 'file_request', 'job_id': job['id']}))
            header = peer.message()
            self.assertEqual(header, {'type': 'file_data', 'job_id': job['id'], 'size': header['size']})
            self.assertEqual(entries_of(peer.read(header['size'])), {IMAGE: (image, zipfile.ZIP_STORED)})
            peer.status(job, 'running')
            result = zip_of(FOLDER)
            head = frame({'type': 'result_start', 'job_id': job['id'], 'size': len(result)})
            peer.write(head[:3])
            time.sleep(0.01)
            peer.write(head[3:] + result[:11])
            for at in range(11, len(result), 1000):
                peer.write(result[at:at + 1000])
            self.assertEqual(peer.message(), {'type': 'result_ok', 'job_id': job['id']})
            peer.status(job, 'done')

        helper = Helper(self, script)
        statuses = []
        top = helper.worker.decrypt(str(self.image), str(self.out), on_status=statuses.append)
        self.assertEqual(top, str(self.out / IMAGE))                # what Garlic.decrypt returns: the top-level folder
        for name, data in FOLDER.items():
            self.assertEqual((self.out / name).read_bytes(), data)
        self.assertEqual(statuses, ['running', 'done'])
        self.assertEqual(os.listdir(self.out), [IMAGE])             # no input, result or staging files left
        self.assertEqual(self.image.read_bytes(), image)

    def test_decrypt_replaces_an_earlier_copy(self):
        stale = self.out / IMAGE / 'stale.bin'
        stale.parent.mkdir(parents=True)
        stale.write_bytes(b'from before')
        self.assertEqual(Helper(self, self.answer(zip_of(FOLDER))).worker.decrypt(str(self.image), str(self.out)),
                         str(self.out / IMAGE))
        self.assertEqual(files_in(self.out / IMAGE), ['SARC0001', 'sce_sys', os.path.join('sce_sys', 'keystone'),
                                                      os.path.join('sce_sys', 'param.sfo')])

    def test_encrypt(self):
        workspace = self.root / 'workspace.zip'
        with zipfile.ZipFile(workspace, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:    # as engine/app.py packs it
            for name, data in FOLDER.items():
                zf.writestr(name, data)
        packed = workspace.read_bytes()
        image = b'\x01' + os.urandom(0x2000)

        def script(peer):
            job = peer.begin()
            self.assertEqual((job['operation'], job['params']), ('encrypt', {'account_id': ACCOUNT}))
            self.assertEqual(entries_of(peer.input(job)), {n: (d, zipfile.ZIP_STORED) for n, d in FOLDER.items()})
            peer.result(job, zip_of({IMAGE: image}))
            peer.status(job, 'done')

        helper = Helper(self, script)
        out = self.root / 'enc' / IMAGE
        statuses = []
        self.assertEqual(helper.worker.encrypt(str(workspace), ACCOUNT, str(out), on_status=statuses.append), str(out))
        self.assertEqual(out.read_bytes(), image)
        self.assertEqual(statuses, ['running', 'done'])
        self.assertEqual(os.listdir(self.root / 'enc'), [IMAGE])
        self.assertEqual(workspace.read_bytes(), packed)

    def test_resign(self):
        image = self.image.read_bytes()
        signed = b'\x02' + os.urandom(0x1fff)

        def script(peer):
            job = peer.begin()
            self.assertEqual((job['operation'], job['params']), ('resign', {'account_id': ACCOUNT}))
            self.assertEqual(entries_of(peer.input(job)), {IMAGE: (image, zipfile.ZIP_STORED)})
            peer.result(job, zip_of({IMAGE: signed}, zipfile.ZIP_DEFLATED))
            peer.status(job, 'done')

        out = self.root / 'copy' / IMAGE
        self.assertEqual(Helper(self, script).worker.resign(str(self.image), ACCOUNT, str(out)), str(out))
        self.assertEqual(out.read_bytes(), signed)
        self.assertEqual(os.listdir(self.root / 'copy'), [IMAGE])

    def test_an_image_result_is_checked_as_garlic_checks_it(self):
        out = self.root / 'enc' / IMAGE
        out.parent.mkdir()
        out.write_bytes(b'the copy from before')
        for result, pattern in ((zip_of({'a': b'\1' * 0x1000, 'b': b'\1' * 0x1000}), 'unexpected resign result'),
                                (zip_of({IMAGE: b'\1' * 0xfff}), 'resign result is not a save image'),
                                (zip_of({IMAGE: b'PK' + bytes(0x1000)}), 'resign result is not a save image'),
                                (b'PK\3\4 not really a zip', 'not a ZIP archive')):
            with self.subTest(pattern):
                with self.assertRaisesRegex(localworker.LocalWorkerError, pattern):
                    Helper(self, self.answer(result)).worker.resign(str(self.image), ACCOUNT, str(out))
                self.assertEqual(os.listdir(out.parent), [IMAGE])
                self.assertEqual(out.read_bytes(), b'the copy from before')

    def test_an_account_that_is_not_16_hex_digits_is_not_sent(self):
        helper = Helper(self)
        for account in ('0833114e9585c53', '0833114e9585c53cc', '0833114e9585c53g', 833114, None):
            with self.assertRaisesRegex(localworker.LocalWorkerError, 'account ID'):
                helper.worker.resign(str(self.image), account, str(self.root / 'x'))
        self.assertEqual(helper.jobs, 0)


class Frames(Folder):
    def test_malformed_frames(self):
        for name, data in (('not JSON', frame(b'bad')), ('not UTF-8', frame(b'{"type": "\xff"}')),
                           ('NaN', frame(b'{"type": "hello", "n": NaN}')), ('an array', frame(b'["hello"]')),
                           ('no type', frame({'protocol': 'garlic-local-v1'})), ('a type that is not text', frame({'type': 5})),
                           ('nested too deep', frame(b'[' * 60000))):
            with self.subTest(name):
                helper = Helper(self, lambda peer, data=data: (peer.write(data), peer.wait_for_close()))
                self.assertNotIsInstance(self.refused(helper, '^local worker: invalid frame'), garlic.NetworkError)

        def mid_job(peer):                                  # the same once the job runs
            peer.begin()
            peer.write(frame(b'{"type": "status", "job_id": '))
            peer.wait_for_close()
        self.refused(Helper(self, mid_job), r'^local worker: invalid frame \(not JSON\)$')

    def test_oversized_frames(self):
        for name, head in (('128 KiB', struct.pack('>I', 128 * 1024)), ('4 GiB', b'\xff\xff\xff\xff'),
                           ('one byte too many', struct.pack('>I', localworker.MAX_FRAME + 1)), ('empty', bytes(4))):
            with self.subTest(name):
                helper = Helper(self, lambda peer, head=head: (peer.write(head + b'{'), peer.wait_for_close()))
                start = time.monotonic()
                self.refused(helper, r'^local worker: invalid frame size \(\d+ bytes\)$')
                self.assertLess(time.monotonic() - start, 1)            # at once, without waiting for that many bytes

        def mid_job(peer):
            job = peer.begin()
            peer.input(job)
            peer.write(struct.pack('>I', 1 << 20))
            peer.wait_for_close()
        self.refused(Helper(self, mid_job), 'invalid frame size')

    def test_the_largest_frame_is_taken(self):
        def script(peer):
            job = peer.begin()
            msg = {'type': 'log', 'job_id': job['id'], 'msg': ''}
            msg['msg'] = 'x' * (localworker.MAX_FRAME - len(frame(msg)) + 4)
            self.assertEqual(len(frame(msg)), localworker.MAX_FRAME + 4)
            peer.send(msg)
            peer.input(job)
            peer.result(job, zip_of(FOLDER))
            peer.status(job, 'done')
        self.assertEqual(Helper(self, script).worker.decrypt(str(self.image), str(self.out)), str(self.out / IMAGE))

    def test_the_greeting_must_be_the_helpers(self):
        for hello in ({'type': 'hello', 'protocol': 'different-helper', 'platform': 'ps5'},
                      {'type': 'hello', 'protocol': 'garlic-local-v1', 'platform': 'ps4'},
                      {'type': 'welcome', 'protocol': 'garlic-local-v1', 'platform': 'ps5'}):
            with self.subTest(hello):
                received = []

                def script(peer, hello=hello):
                    peer.send(hello)
                    try:                                    # the client sends no job and no input, and hangs up
                        while True:
                            data = peer.sock.recv(65536)
                            if not data:
                                break
                            received.append(data)
                    except OSError:
                        pass
                self.refused(Helper(self, script), "isn't the Garlic local save helper")
                self.assertEqual(received, [])

    def test_frames_for_another_job(self):
        for msg in ({'type': 'file_request'}, {'type': 'log', 'msg': 'wrong job'}, {'type': 'result_start', 'size': 10},
                    {'type': 'status', 'status': 'done'}, {'type': 'other'}):
            with self.subTest(msg['type']):
                def script(peer, msg=msg):
                    peer.begin()
                    peer.send(dict(msg, job_id='not-this-job'))
                    peer.wait_for_close()
                self.refused(Helper(self, script), '^local worker: a frame for another job$')

    def test_frames_out_of_order(self):
        def result_first(peer):
            job = peer.begin()
            peer.send({'type': 'result_start', 'job_id': job['id'], 'size': 5})
            peer.wait_for_close()

        def input_twice(peer):
            job = peer.begin()
            peer.input(job)
            peer.send({'type': 'file_request', 'job_id': job['id']})
            peer.wait_for_close()

        def two_results(peer):
            job = peer.begin()
            peer.input(job)
            peer.result(job, zip_of(FOLDER))
            peer.send({'type': 'result_start', 'job_id': job['id'], 'size': 5})
            peer.wait_for_close()
        for script, pattern in ((result_first, 'before the input'), (input_twice, 'asked for the input twice'),
                                (two_results, 'a second one')):
            with self.subTest(pattern):
                self.refused(Helper(self, script), pattern)

    def test_unexpected_frames_and_a_done_without_a_result(self):
        for msg, pattern in (({'type': 'other'}, 'unexpected frame type'), ({'type': 'status', 'status': 'queued'},
                             'unexpected job status'), ({'type': 'status', 'status': 'done'}, 'without a complete result'),
                             ({'type': 'log', 'msg': 5}, 'invalid log frame')):
            with self.subTest(msg):
                def script(peer, msg=msg):
                    job = peer.begin()
                    peer.send(dict(msg, job_id=job['id']))
                    peer.wait_for_close()
                self.refused(Helper(self, script), pattern)

    def test_result_sizes(self):
        for size in (0, -1, 1.5, localworker.MAX_ARCHIVE + 1, 0x100000000, None, True, '10'):
            with self.subTest(size):
                def script(peer, size=size):
                    job = peer.begin()
                    peer.input(job)
                    peer.send({'type': 'result_start', 'job_id': job['id'], 'size': size})
                    peer.wait_for_close()
                self.refused(Helper(self, script), '^local worker: invalid result archive size$')

    def test_a_failed_job(self):
        def script(peer):
            job = peer.begin()
            peer.input(job)
            peer.result(job, zip_of(FOLDER))                # a result that came, then the job failed: it isn't used
            peer.status(job, 'failed', error='Mount \x1b[31mvalidation​ failed\n')
            peer.wait_for_close()
        self.refused(Helper(self, script), r'^local worker: Mount \[31mvalidation failed$')

    def test_a_result_without_done_is_not_used(self):
        def script(peer):
            job = peer.begin()
            peer.input(job)
            peer.result(job, zip_of(FOLDER))
        self.refused(Helper(self, script), '^network: the local worker closed the connection', localworker.LocalNetworkError)

    def test_a_cut_off_result(self):
        def script(peer):
            job = peer.begin()
            peer.input(job)
            peer.write(frame({'type': 'result_start', 'job_id': job['id'], 'size': 100}) + b'short')
        self.refused(Helper(self, script), 'closed the connection', localworker.LocalNetworkError)

    def test_data_after_done(self):
        def script(peer):
            job = peer.begin()
            peer.input(job)
            peer.result(job, zip_of(FOLDER))
            peer.write(frame({'type': 'status', 'job_id': job['id'], 'status': 'done'}) + b'more')
            peer.wait_for_close()
        self.refused(Helper(self, script), 'data after the job finished')


class Timeouts(Folder):
    def test_a_helper_that_never_greets(self):
        helper = Helper(self, lambda peer: peer.wait_for_close())
        helper.worker.connect_timeout = 0.2
        start = time.monotonic()
        self.refused(helper, "^network: the local worker's job port didn't greet within 0.2 s$", localworker.LocalNetworkError)
        self.assertLess(time.monotonic() - start, 2)

    def test_a_job_that_stalls(self):
        def stalls(peer):
            peer.begin()
            peer.wait_for_close()

        def stalls_in_the_result(peer):
            job = peer.begin()
            peer.input(job)
            peer.write(frame({'type': 'result_start', 'job_id': job['id'], 'size': 1000}) + bytes(10))
            peer.wait_for_close()
        for script in (stalls, stalls_in_the_result):
            with self.subTest(script.__name__):
                helper = Helper(self, script)
                helper.worker.job_timeout = 0.3
                start = time.monotonic()
                with self.assertRaisesRegex(localworker.LocalWorkerError, '^local worker: the job timed out after 0.3 s$') as e:
                    helper.worker.decrypt(str(self.image), str(self.out))
                self.assertNotIsInstance(e.exception, garlic.NetworkError)     # it answered: a job that failed
                self.assertLess(time.monotonic() - start, 2)
                self.assertEqual(os.listdir(self.out), [])

    def test_nothing_on_the_job_port(self):
        worker = localworker.LocalWorker('127.0.0.1', closed_port(), closed_port())
        with self.assertRaisesRegex(garlic.NetworkError, "^network: no connection to the local worker's job port"):
            worker.decrypt(str(self.image), str(self.out))
        self.assertEqual(os.listdir(self.out), [])


class Archives(Folder):
    def test_a_zip_entry_trying_to_leave_the_folder(self):
        outside = self.root / 'escaped.txt'
        for bad in ('../escaped.txt', '../../escaped.txt', IMAGE + '/../../../escaped.txt', str(outside),
                    'C:escaped.txt', '..\\..\\escaped.txt', IMAGE + '/./x', IMAGE + '//x', 'a./b', 'x?y'):
            with self.subTest(bad):
                self.refused(Helper(self, self.answer(zip_of(dict(FOLDER, **{bad: b'escaped'})))), '^local worker: unsafe archive$')
                self.assertFalse(outside.exists())

    def test_an_archive_too_big_or_too_strange(self):
        too_many = {'%s/%d' % (IMAGE, n): b'' for n in range(localworker.MAX_ENTRIES + 1)}
        encrypted = bytearray(zip_of(FOLDER))
        encrypted[6] |= 1                                       # the first local header's "encrypted" flag
        at = encrypted.index(b'PK\1\2')
        encrypted[at + 8] |= 1                                  # and its central directory's
        for result, pattern in ((zip_of(too_many), 'too big'), (zip_of({}), 'empty'),
                                (zip_of(FOLDER, zipfile.ZIP_BZIP2), 'packed in a way'), (bytes(encrypted), 'packed in a way'),
                                (b'not a zip at all', 'not a ZIP archive')):
            with self.subTest(pattern):
                self.refused(Helper(self, self.answer(result)), pattern)

    def test_unpacked_size_is_limited(self):
        with patch.object(localworker, 'MAX_UNPACKED', 1000):
            self.refused(Helper(self, self.answer(zip_of(FOLDER))), 'too big')

    def test_a_damaged_entry_leaves_nothing(self):
        result = bytearray(zip_of(FOLDER))
        at = result.index(b'JSAV')
        result[at] ^= 0xff                                      # the CRC no longer matches
        self.refused(Helper(self, self.answer(bytes(result))), 'not a usable ZIP archive')


class RunJob(Folder):
    """run_job as GarlicTransfer's runLocalWorkerJob: the result replaces the file only after done."""

    def test_the_result_replaces_the_file_only_after_done(self):
        result, archive = self.root / 'result.zip', self.root / 'input.zip'
        result.write_bytes(b'existing result')
        archive.write_bytes(zip_of({IMAGE: b'x'}))
        came, go = threading.Event(), threading.Event()

        def script(peer):
            job = peer.begin()
            peer.input(job)
            peer.result(job, b'PK\3\4complete')
            came.set()
            go.wait(5)
            peer.status(job, 'done')
        helper = Helper(self, script)
        answers = []
        t = threading.Thread(target=lambda: answers.append(localworker.run_job(
            '127.0.0.1', helper.job_port, 'decrypt', {}, str(archive), str(result), connect_timeout=2, timeout=5)))
        t.start()
        self.assertTrue(came.wait(5))
        self.assertEqual(result.read_bytes(), b'existing result')
        go.set()
        t.join(5)
        self.assertEqual(len(answers), 1)
        self.assertEqual(result.read_bytes(), b'PK\3\4complete')
        self.assertEqual(sorted(os.listdir(self.root)), sorted([IMAGE, 'input.zip', 'result.zip']))

    def test_bad_requests_fail_before_connecting(self):
        helper = Helper(self)
        archive, result = self.root / 'input.zip', self.root / 'result.zip'
        archive.write_bytes(b'')
        for kw, pattern in (({}, 'input must be'), ({'host': ''}, 'no valid address'), ({'host': None}, 'no valid address'),
                            ({'port': 70000}, 'invalid port'), ({'operation': 'unrecognized'}, 'unsupported'),
                            ({'params': []}, 'invalid job parameters'), ({'timeout': 0}, 'invalid timeout')):
            with self.subTest(kw):
                args = dict(host='127.0.0.1', port=helper.job_port, operation='decrypt', params={}, archive=str(archive),
                            result=str(result))
                args.update(kw)
                with self.assertRaisesRegex(localworker.LocalWorkerError, pattern):
                    localworker.run_job(**args)
        self.assertEqual(helper.jobs, 0)
        self.assertFalse(result.exists())

    def test_its_own_frames_are_limited_too(self):
        archive = self.root / 'input.zip'
        archive.write_bytes(zip_of({IMAGE: b'x'}))
        helper = Helper(self, lambda peer: (peer.send(HELLO), peer.wait_for_close()))
        with self.assertRaisesRegex(localworker.LocalWorkerError, 'too large'):
            localworker.run_job('127.0.0.1', helper.job_port, 'decrypt', {'x': 'y' * localworker.MAX_FRAME}, str(archive),
                                str(self.root / 'result.zip'))


class Check(unittest.TestCase):
    def test_both_ports_answer(self):
        helper = Helper(self, lambda peer: (peer.send(HELLO), peer.wait_for_close()))
        self.assertEqual(localworker.check('127.0.0.1', helper.key_port, helper.job_port),
                         {'ok': True, 'jobs': True, 'keys': True, 'error': None})
        self.assertTrue(helper.worker.reachable())
        self.assertEqual(helper.requests, [])                  # nothing was asked of the key port

    def test_what_does_not_answer(self):
        helper = Helper(self, lambda peer: (peer.send(dict(HELLO, protocol='other')), peer.wait_for_close()))
        with socket.socket() as unused:                        # bound, never listening: nobody else can be given this port
            unused.bind(('127.0.0.1', 0))
            port = unused.getsockname()[1]
            self.assertEqual(localworker.check('127.0.0.1', port, helper.job_port, timeout=0.5),
                             {'ok': False, 'jobs': False, 'keys': False, 'error': localworker.NOT_HELPER})
            got = localworker.check('127.0.0.1', helper.key_port, port, timeout=0.5)
        self.assertEqual((got['ok'], got['jobs'], got['keys']), (False, False, True))
        self.assertIn(got['error'], ("network: no connection to the local worker's job port (connection refused)",
                                     "network: the local worker's job port didn't answer within 0.5 s"))

    def test_a_job_port_that_cannot_be_reached(self):
        for exc, error in ((ConnectionRefusedError(), "no connection to the local worker's job port (connection refused)"),
                           (socket.timeout(), "the local worker's job port didn't answer within 0.5 s"),
                           (socket.gaierror(), "no connection to the local worker's job port (address not found)"),
                           (OSError(101, 'Network is unreachable'),
                            "no connection to the local worker's job port (Network is unreachable)"),
                           (OSError(), "no connection to the local worker's job port (OSError)")):
            with self.subTest(exc=exc), patch.object(localworker.socket, 'create_connection',
                                                     side_effect=[exc, MagicMock()]):
                self.assertEqual(localworker.check('127.0.0.1', 1, 2, timeout=0.5),
                                 {'ok': False, 'jobs': False, 'keys': True, 'error': 'network: ' + error})

    def test_the_job_port_error_comes_first(self):
        with patch.object(localworker.socket, 'create_connection',
                          side_effect=[ConnectionRefusedError(), socket.timeout()]):
            got = localworker.check('127.0.0.1', 1, 2, timeout=0.5)
        self.assertEqual(got, {'ok': False, 'jobs': False, 'keys': False,
                               'error': "network: no connection to the local worker's job port (connection refused)"})

    def test_a_silent_job_port(self):
        helper = Helper(self, lambda peer: peer.wait_for_close())
        start = time.monotonic()
        got = localworker.check('127.0.0.1', helper.key_port, helper.job_port, timeout=0.2)
        self.assertLess(time.monotonic() - start, 2)
        self.assertEqual((got['ok'], got['jobs'], got['keys']), (False, False, True))
        self.assertIn("didn't greet within 0.2 s", got['error'])


class Setting(unittest.TestCase):
    def test_from_config(self):
        self.assertIsNone(localworker.from_config(None))
        worker = localworker.from_config({'mode': 'local', 'host': ' 192.168.1.30 '})
        self.assertEqual(worker.public(), {'mode': 'local', 'host': '192.168.1.30', 'keyPort': 9022, 'jobPort': 9023,
                                           'error': None})
        worker = localworker.from_config({'mode': 'local', 'host': 'ps5-helper.lan', 'keyPort': 19022, 'jobPort': 19023})
        self.assertEqual((worker.host, worker.key_port, worker.job_port, worker.problem), ('ps5-helper.lan', 19022, 19023, None))

    def test_a_setting_that_cannot_be_used_sends_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            image, out = Path(folder) / IMAGE, Path(folder) / 'out'
            image.write_bytes(b'x' * 100)
            for value in ('local', False, {}, {'mode': 'Local', 'host': '192.168.1.30'}, {'mode': 'local'},
                          {'mode': 'local', 'host': 'http://192.168.1.30'}, {'mode': 'local', 'host': '192.168.1.30:9023'},
                          {'mode': 'local', 'host': '192.168.1.30', 'jobPort': 0},
                          {'mode': 'local', 'host': '192.168.1.30', 'keyPort': '9022'},
                          {'mode': 'local', 'host': '192.168.1.30', 'keyPort': True}):
                with self.subTest(value):
                    worker = localworker.from_config(value)
                    self.assertTrue(worker.problem)
                    self.assertEqual(worker.public()['mode'], 'local')
                    self.assertIsNone(worker.public()['host'])
                    for call in (lambda: worker.decrypt(str(image), str(out)),
                                 lambda: worker.encrypt(str(image), ACCOUNT, str(out / 'e')),
                                 lambda: worker.resign(str(image), ACCOUNT, str(out / 'r')),
                                 lambda: worker.derive(CLIENT, SERVER)):
                        with self.assertRaisesRegex(localworker.LocalWorkerError, '^local worker: config.json'):
                            call()
                    self.assertFalse(worker.reachable())
                    self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
