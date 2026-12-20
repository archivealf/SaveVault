"""GitHub #363 (1.59.6): a 1.59.5 decrypt of a big save (sent in parts through GarlicSaves' upload API, pull request
#357) ended with "Problem: internal" and GarlicError('GarlicSaves upload: HTTP 409') while GarlicSaves was busy. A 409 to
a part was tried 4 times like any other answer and then raised as a plain GarlicError, which the failover took for a
problem with the save (the backup never took the job) and the page showed as "internal" with a traceback. Now:

  * a 409 to a part whose earlier try got no answer, was cut or got a 5xx means GarlicSaves has that part already: the
    upload goes on with the next part;
  * any other 409 (or a 404/410: no such upload), to a part, init or complete, starts the whole upload again once with a
    fresh init;
  * a second one, a 400 or any other answer the upload API has no meaning for, is an UploadFailed: an Unavailable, so
    the backup service takes the job and the page shows GarlicSaves' problem card (garlic_unavailable), never "internal";
  * a save of CHUNK_SIZE or less still goes in the job's request and never touches the upload API.

The last class runs the real curl against a fake GarlicSaves on 127.0.0.1. Nothing goes to the network."""
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))
import garlic
from test_garlicpr_357 import JSON, PAYLOAD, Base, FakeCurl

CONFLICT = (409, JSON, b'{"error": "conflict"}')
OK = (200, JSON, b'{"ok": true}')


def lost_once(key):
    """A FakeCurl `during` hook: the first request whose path ends with key reaches GarlicSaves, but its answer is lost
    (curl 28, no answer in time)."""
    seen = []

    def during(path):
        if path.endswith(key) and not seen:
            seen.append(path)
            raise garlic.NetworkError('network: timeout', 28, 'timeout')
    return during


class LostAnswer(Base):
    def test_a_409_after_no_answer_counts_the_part_as_received(self):
        curl = FakeCurl({'/chunk/1': [CONFLICT]}, during=lost_once('/chunk/1'))
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual(curl.paths(), ['/api/upload/init', '/api/upload/u1/chunk/0', '/api/upload/u1/chunk/1',
                                        '/api/upload/u1/chunk/1', '/api/upload/u1/chunk/2', '/api/upload/u1/complete',
                                        '/api/v1/jobs'])
        self.assertIn('upload_ids=["u1"]', curl.calls[-1][1])
        self.assertNoPartsLeft()

    def test_a_409_after_a_5xx_counts_the_part_as_received(self):
        curl = FakeCurl({'/chunk/0': [(502, {}, b''), CONFLICT]})
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual([i for i, _b in curl.parts], ['0', '0', '1', '2'])
        self.assertEqual(curl.paths().count('/api/upload/init'), 1)

    def test_cloudflares_check_is_not_an_answer_that_was_lost(self):
        page = (403, {'cf-mitigated': 'challenge', 'content-type': 'text/html'}, b'<html>Just a moment...</html>')
        curl = FakeCurl({'/chunk/0': [page, CONFLICT, OK]})
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual(curl.paths().count('/api/upload/init'), 2)     # the 409 restarted it


class Restart(Base):
    def test_a_409_to_a_part_sent_once_starts_the_upload_again_with_a_fresh_init(self):
        trouble = []
        curl = FakeCurl({'/init': [(200, JSON, b'{"upload_id": "u1"}'), (200, JSON, b'{"upload_id": "u2"}')],
                         '/chunk/1': [CONFLICT, OK]})
        self.assertEqual(self.submit(curl, on_trouble=trouble.append), 'j1')
        self.assertEqual(curl.paths(), ['/api/upload/init', '/api/upload/u1/chunk/0', '/api/upload/u1/chunk/1',
                                        '/api/upload/init', '/api/upload/u2/chunk/0', '/api/upload/u2/chunk/1',
                                        '/api/upload/u2/chunk/2', '/api/upload/u2/complete', '/api/v1/jobs'])
        self.assertEqual(b''.join(b for _i, b in curl.parts[2:]), PAYLOAD)
        self.assertIn('upload_ids=["u2"]', curl.calls[-1][1])
        self.assertEqual([type(t) for t in trouble], [garlic.UploadConflict])   # the backup may step in meanwhile
        self.assertNoPartsLeft()

    def test_a_409_to_init_or_complete_starts_again_too(self):
        for key in ('/init', '/complete'):
            with self.subTest(key=key):
                first = CONFLICT if key == '/complete' else (409, JSON, b'{}')
                then = (200, JSON, b'{"upload_id": "u1"}') if key == '/init' else OK
                curl = FakeCurl({key: [first, then]})
                self.assertEqual(self.submit(curl), 'j1')
                self.assertEqual(curl.paths().count('/api/upload/init'), 2)
                self.assertEqual(curl.paths()[-1], '/api/v1/jobs')

    def test_a_409_to_complete_after_no_answer_still_starts_again(self):
        curl = FakeCurl({'/complete': [CONFLICT, OK]}, during=lost_once('/complete'))
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual(curl.paths().count('/api/upload/init'), 2)

    def test_an_upload_that_is_gone_starts_again(self):
        for status in (404, 410):
            with self.subTest(status=status):
                curl = FakeCurl({'/chunk/2': [(status, JSON, b'{}'), OK]})
                self.assertEqual(self.submit(curl), 'j1')
                self.assertEqual(curl.paths().count('/api/upload/init'), 2)


class GivenUp(Base):
    def test_a_409_every_time_is_unavailable_after_one_restart(self):
        curl = FakeCurl({'/chunk/0': [CONFLICT]})
        with self.assertRaises(garlic.Unavailable) as c:
            self.submit(curl)
        self.assertIsInstance(c.exception, garlic.UploadFailed)
        self.assertEqual(c.exception.status, 409)
        self.assertEqual(str(c.exception), "GarlicSaves' upload didn't take the save (HTTP 409)")
        self.assertEqual(curl.paths(), ['/api/upload/init', '/api/upload/u1/chunk/0',
                                        '/api/upload/init', '/api/upload/u1/chunk/0'])
        self.assertNoPartsLeft()

    def test_a_409_is_not_sent_again_and_again(self):
        curl = FakeCurl({'/chunk/1': [CONFLICT]})
        with self.assertRaises(garlic.UploadFailed):
            self.submit(curl)
        self.assertEqual(curl.paths().count('/api/upload/u1/chunk/1'), 2)      # once per go, not DOWN_TRIES

    def test_any_other_answer_of_the_upload_api_is_unavailable_never_a_plain_error(self):
        for status, tries in ((400, 1), (413, garlic.DOWN_TRIES), (422, garlic.DOWN_TRIES), (302, garlic.DOWN_TRIES)):
            with self.subTest(status=status):
                curl = FakeCurl({'/chunk/0': [(status, JSON, b'{"error": "x"}')]})
                with self.assertRaises(garlic.UploadFailed) as c:
                    self.submit(curl)
                self.assertEqual(c.exception.status, status)
                self.assertNotIsInstance(c.exception, garlic.GarlicRefused)
                self.assertEqual(curl.paths().count('/api/upload/u1/chunk/0'), tries)
                self.assertNotIn('/api/v1/jobs', curl.paths())

    def test_no_upload_id_is_unavailable(self):
        curl = FakeCurl({'/init': [(200, JSON, b'{}')]})
        with self.assertRaises(garlic.UploadFailed):
            self.submit(curl)
        self.assertEqual(curl.paths(), ['/api/upload/init'])

    def test_refusals_keep_their_meaning(self):
        curl = FakeCurl({'/chunk/0': [(401, JSON, b'{"error": "bad key"}')]})
        with self.assertRaises(garlic.KeyDisabled):
            self.submit(curl)
        curl = FakeCurl({'/chunk/0': [(429, {'retry-after': '120'}, b'{}')]})
        with self.assertRaises(garlic.RateLimited):
            self.submit(curl)


class SmallSaves(Base):
    def test_a_small_save_never_touches_the_upload_api(self):
        self.save.write_bytes(b'x' * 16)
        curl = FakeCurl({'/jobs': [(409, JSON, b'{"error": "x"}'), (201, JSON, b'{"job_id": "j1"}')]})
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual(curl.paths(), ['/api/v1/jobs', '/api/v1/jobs'])
        self.assertTrue(all(any(str(a).startswith('files=@') for a in args) for _p, args, _k in curl.calls))


class Backup:
    """The save-crypto fallback: writes its own folder and says it is idle."""
    STOPPABLE = True

    def __init__(self):
        self.calls = []

    def status(self):
        return 'idle'

    def decrypt(self, image, out_dir, on_status=None, **kw):
        self.calls.append(image)
        (Path(out_dir) / 'slot').mkdir(parents=True, exist_ok=True)
        (Path(out_dir) / 'slot' / 'from.txt').write_text('backup')
        return str(Path(out_dir) / 'slot')


class HandOver(Base):
    def test_a_persistent_409_hands_the_decrypt_to_the_backup(self):
        curl = FakeCurl({'/chunk/0': [CONFLICT]})
        self.g._curl = curl
        backup, notes = Backup(), []
        router = garlic.FailoverGarlic(self.g, backup, notify=lambda op, phase, err: notes.append((op, phase, err)))
        out = self.root / 'out'
        top = router.decrypt(str(self.save), str(out))
        self.assertEqual(Path(top, 'from.txt').read_text(), 'backup')
        self.assertEqual(backup.calls and len(backup.calls), 1)
        self.assertNotIn('/api/v1/jobs', curl.paths())
        # the backup starts at the first 409 (the restart's on_trouble: a hedge), or when the restart fails too
        starts = [e for op, phase, e in notes if phase == 'start']
        self.assertEqual(len(starts), 1, notes)
        self.assertTrue(isinstance(starts[0], garlic.UploadFailed) or 'HTTP 409' in str(starts[0]), notes)
        self.assertNotIn('failed', [phase for _op, phase, _e in notes])
        self.assertNoPartsLeft()

    def test_the_failover_takes_every_upload_failure(self):
        router = garlic.FailoverGarlic(self.g, Backup())
        for e in (garlic.UploadConflict(409), garlic.UploadFailed(400), garlic.UploadFailed(200, 'no upload ID')):
            self.assertTrue(router._failover_error(e), e)


class PageCard(unittest.TestCase):
    """What the page is told: GarlicSaves' problem card, never "internal"."""

    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app

    def test_a_background_decrypt_ends_with_garlic_unavailable(self):
        for e in (garlic.UploadConflict(409), garlic.UploadFailed(413), garlic.UploadFailed(200, 'no upload ID')):
            out = self.app.decrypt_error(e)
            self.assertEqual(out['code'], 'garlic_unavailable', e)
            self.assertNotIn('kept', out)

    def test_a_job_ends_with_garlic_unavailable(self):
        app = self.app

        def fail():
            raise garlic.UploadConflict(409)
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            app.start_job('patch', fail)
            deadline = time.time() + 10
            while app.JOB['status'] == 'running' and time.time() < deadline:
                time.sleep(0.01)
            self.assertEqual((app.JOB['status'], app.JOB['error']['code']), ('error', 'garlic_unavailable'))
            self.assertNotIn('Traceback', ' '.join(str(e.get('m')) for e in app.JOB['log']))


class FakeUploadAPI(http.server.ThreadingHTTPServer):
    """GarlicSaves' upload API. mode 'lost': the first chunk/1 is taken and the connection closed with no answer, then a
    409 for it (it has it already). mode 'conflict': chunk/0 is a 409 every time."""

    def __init__(self, mode):
        self.seen, self.inits = [], 0
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                outer.seen.append(self.path)
                status, answer = 200, {'ok': True}
                if self.path == '/api/upload/init':
                    outer.inits += 1
                    answer = {'upload_id': 'u%d' % outer.inits}
                elif self.path == '/api/v1/jobs':
                    status, answer = 201, {'job_id': 'j-363'}
                elif mode == 'lost' and self.path.endswith('/chunk/1'):
                    if outer.seen.count(self.path) == 1:
                        self.close_connection = True        # taken, but the answer never comes
                        return
                    status, answer = 409, {'error': 'chunk already received'}
                elif mode == 'conflict' and self.path.endswith('/chunk/0'):
                    status, answer = 409, {'error': 'upload conflict'}
                data = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        super().__init__(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()


class RealCurl(unittest.TestCase):
    def upload(self, mode):
        srv = FakeUploadAPI(mode)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        save = Path(folder.name) / 'sdimg_sce_sdmemory'
        save.write_bytes(PAYLOAD)
        g = garlic.Garlic(srv.url, key='w' * 40, install_id='inst-363')
        g.CHUNK_SIZE = 16
        g.DOWN_WAITS = (0, 0, 0)
        return srv, lambda: g._submit({'operation': 'decrypt'}, str(save), 'sdimg_sce_sdmemory')

    def test_a_lost_answer_then_409_goes_on(self):
        srv, submit = self.upload('lost')
        self.assertEqual(submit(), 'j-363')
        self.assertEqual(srv.seen, ['/api/upload/init', '/api/upload/u1/chunk/0', '/api/upload/u1/chunk/1',
                                    '/api/upload/u1/chunk/1', '/api/upload/u1/chunk/2', '/api/upload/u1/complete',
                                    '/api/v1/jobs'])

    def test_a_409_every_time_is_unavailable(self):
        srv, submit = self.upload('conflict')
        with self.assertRaises(garlic.UploadFailed):
            submit()
        self.assertEqual(srv.inits, 2)
        self.assertNotIn('/api/v1/jobs', srv.seen)


if __name__ == '__main__':
    unittest.main()
