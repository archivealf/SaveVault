"""Pull request #357 (earthonion, GarlicSaves): a save bigger than Garlic.CHUNK_SIZE (10 MiB) goes to GarlicSaves in
parts through its upload API (/api/upload/init, /api/upload/<id>/chunk/<n>, /api/upload/<id>/complete), then the job's
request names the upload in upload_ids instead of carrying the file. Reviewed and hardened before it went in:

  * every request of the upload is tried as _submit tries the job's: a 5xx or no answer again (DOWN_TRIES tries in all,
    on_trouble told), a 429 while holding waited out and the SAME part sent again (the pull request's loop went on to
    the next part after the wait, so that part never reached GarlicSaves), a 429 without holding and any other refusal
    at once, curl's exit 26 a LocalFileError sent once;
  * each part is written to a folder of its own in the temporary folder and given to curl as curl_file says, so on
    Windows curl reads it by its plain ASCII name from that folder (a user folder with other letters can't stop it),
    and that folder is removed however the upload ends: done, cancelled, refused or failed;
  * the upload ID GarlicSaves gives is checked before it goes into a path; a save that isn't there is still curl's
    LocalFileError, not Python's own error before anything is sent;
  * on_progress hears 'sending' after each part with the bytes sent so far.

The last class runs the real curl against a fake GarlicSaves on 127.0.0.1. Nothing goes to the network."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garlic

JSON = {'content-type': 'application/json'}
PAYLOAD = bytes(range(40))                      # three parts of 16, 16 and 8 bytes


class FakeCurl:
    """Stands in for Garlic._curl: answers by path (answers: path end -> a list of (status, headers, body) used in turn,
    the last kept), reads each part curl would send (from cwd when given) and keeps what it saw."""

    def __init__(self, answers=None, during=None):
        self.answers = {'/init': [(200, JSON, b'{"upload_id": "u1"}')], '/complete': [(200, JSON, b'{"ok": true}')],
                        '/jobs': [(201, JSON, b'{"job_id": "j1"}')]}
        self.answers.update(answers or {})
        self.calls, self.parts, self.cwds, self.names, self.folders = [], [], [], [], []
        self.during = during                    # called with each request's path before it is answered

    def __call__(self, args, **kw):
        url = next(a for a in args if str(a).startswith('https://'))
        path = url.split('garlic.invalid', 1)[1]
        self.calls.append((path, list(args), kw))
        if '--data-binary' in args:
            name = args[args.index('--data-binary') + 1][1:]
            self.names.append(name)
            self.cwds.append(kw.get('cwd'))
            full = os.path.join(kw['cwd'], name) if kw.get('cwd') else name
            self.folders.append(os.path.dirname(os.path.abspath(full)))
            self.parts.append((path.rsplit('/', 1)[1], Path(full).read_bytes()))
        if self.during:
            self.during(path)
        if '/chunk/' in path:
            key = '/chunk/' + path.rsplit('/', 1)[1]
            seq = self.answers.get(key) or self.answers.get('/chunk') or [(200, JSON, b'{"ok": true}')]
        else:
            seq = next(v for k, v in self.answers.items() if path.endswith(k))
        return seq.pop(0) if len(seq) > 1 else seq[0]

    def paths(self):
        return [p for p, _a, _k in self.calls]


class Base(unittest.TestCase):
    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.g.CHUNK_SIZE = 16
        self.g.DOWN_WAITS = (0, 0, 0)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.save = self.root / 'sdimg_sce_sdmemory'
        self.save.write_bytes(PAYLOAD)
        # the parts' folders go here, so a test can see none is left behind
        self.temp = self.root / 'temp'
        self.temp.mkdir()
        p = patch.object(tempfile, 'tempdir', str(self.temp))
        p.start()
        self.addCleanup(p.stop)

    def submit(self, curl, **kw):
        self.g._curl = curl
        return self.g._submit({'operation': 'decrypt'}, str(self.save), 'sdimg_sce_sdmemory', **kw)

    def assertNoPartsLeft(self):
        self.assertEqual(list(self.temp.iterdir()), [])


class Parts(Base):
    def test_every_part_in_order_then_the_job_names_the_upload(self):
        curl = FakeCurl()
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual(curl.paths(), ['/api/upload/init', '/api/upload/u1/chunk/0', '/api/upload/u1/chunk/1',
                                        '/api/upload/u1/chunk/2', '/api/upload/u1/complete', '/api/v1/jobs'])
        self.assertEqual([i for i, _b in curl.parts], ['0', '1', '2'])
        self.assertEqual(b''.join(b for _i, b in curl.parts), PAYLOAD)
        init = curl.calls[0]
        self.assertEqual(json.loads(init[2]['data']), {'filename': 'sdimg_sce_sdmemory', 'total_size': 40, 'chunk_size': 16})
        job = curl.calls[-1][1]
        self.assertIn('upload_ids=["u1"]', job)
        self.assertFalse(any(str(a).startswith('files=@') for a in job))
        self.assertNoPartsLeft()

    def test_the_callers_fields_are_left_as_they_were(self):
        fields = {'operation': 'encrypt'}       # job_key() reads them again after the job is sent
        self.g._curl = FakeCurl()
        self.g._submit(fields, str(self.save), 'workspace.zip')
        self.assertEqual(fields, {'operation': 'encrypt'})

    def test_a_save_of_chunk_size_or_less_goes_in_the_jobs_request(self):
        self.save.write_bytes(b'x' * 16)
        curl = FakeCurl()
        self.submit(curl)
        self.assertEqual(curl.paths(), ['/api/v1/jobs'])
        self.assertTrue(any(str(a).startswith('files=@') for a in curl.calls[0][1]))

    def test_a_save_that_isnt_there_is_still_curls_local_file_error(self):
        os.unlink(self.save)

        def curl(args, **kw):
            raise garlic.NetworkError('network: read error', 26, "curl: (26) Failed to open/read local data")
        with self.assertRaises(garlic.LocalFileError):
            self.submit(curl)

    def test_progress_after_each_part(self):
        seen = []
        self.submit(FakeCurl(), on_progress=seen.append)
        sent = [(p['status'], p['sent'], p['size']) for p in seen if 'sent' in p]
        self.assertEqual(sent, [('sending', 16, 40), ('sending', 32, 40), ('sending', 40, 40)])


class Retries(Base):
    def test_a_429_on_a_part_while_holding_sends_that_same_part_again(self):
        self.g.queue_wait = 30
        curl = FakeCurl({'/chunk/1': [(429, {'retry-after': '0'}, b'{}'), (200, JSON, b'{}')]})
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual([i for i, _b in curl.parts], ['0', '1', '1', '2'])
        got = {}
        for i, b in curl.parts:
            got[i] = b
        self.assertEqual(b''.join(got[i] for i in ('0', '1', '2')), PAYLOAD)
        self.assertNoPartsLeft()

    def test_a_429_without_holding_ends_it_at_once(self):
        curl = FakeCurl({'/chunk/0': [(429, {'retry-after': '120'}, b'{}')]})
        with self.assertRaises(garlic.RateLimited):
            self.submit(curl)
        self.assertEqual(curl.paths(), ['/api/upload/init', '/api/upload/u1/chunk/0'])
        self.assertTrue(self.g.limited())
        self.assertNoPartsLeft()

    def test_a_429_to_the_first_request_waits_too_while_holding(self):
        self.g.queue_wait = 30
        curl = FakeCurl({'/init': [(429, {'retry-after': '0'}, b'{}'), (200, JSON, b'{"upload_id": "u1"}')]})
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual(curl.paths()[:2], ['/api/upload/init', '/api/upload/init'])

    def test_a_5xx_is_tried_again_and_on_trouble_hears_it(self):
        trouble = []
        curl = FakeCurl({'/chunk/1': [(502, {}, b''), (503, {}, b''), (200, JSON, b'{}')],
                         '/complete': [(500, {}, b''), (200, JSON, b'{}')]})
        self.assertEqual(self.submit(curl, on_trouble=trouble.append), 'j1')
        self.assertEqual([i for i, _b in curl.parts], ['0', '1', '1', '1', '2'])
        self.assertEqual([type(t) for t in trouble], [garlic.Unavailable] * 3)

    def test_no_answer_is_tried_again(self):
        n = []

        def during(path):
            if path.endswith('/chunk/0') and not n:
                n.append(1)
                raise garlic.NetworkError('network: timeout', 28, 'timeout')
        curl = FakeCurl(during=during)
        self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual([i for i, _b in curl.parts], ['0', '0', '1', '2'])

    def test_a_5xx_every_time_ends_with_unavailable_after_down_tries(self):
        curl = FakeCurl({'/chunk/0': [(503, {}, b'')]})
        with self.assertRaises(garlic.Unavailable):
            self.submit(curl)
        self.assertEqual(len(curl.parts), garlic.DOWN_TRIES)
        self.assertNotIn('/api/v1/jobs', curl.paths())
        self.assertNoPartsLeft()

    def test_cloudflares_check_is_unavailable_too(self):
        page = (403, {'cf-mitigated': 'challenge', 'content-type': 'text/html'}, b'<html>Just a moment...</html>')
        curl = FakeCurl({'/chunk/0': [page]})
        with self.assertRaises(garlic.Challenged):
            self.submit(curl)

    def test_a_refused_key_ends_it_at_once(self):
        curl = FakeCurl({'/chunk/0': [(401, JSON, b'{"error": "bad key"}')]})
        with self.assertRaises(garlic.KeyDisabled):
            self.submit(curl)
        self.assertEqual(len(curl.parts), 1)
        self.assertNoPartsLeft()

    def test_a_part_curl_cant_read_is_a_local_file_error_sent_once(self):
        def during(path):
            if '/chunk/' in path:
                raise garlic.NetworkError('network: read error', 26, 'curl: (26) Failed to open/read local data')
        curl = FakeCurl(during=during)
        with self.assertRaises(garlic.LocalFileError) as c:
            self.submit(curl)
        self.assertEqual(len(curl.parts), 1)
        self.assertEqual(os.path.basename(c.exception.filename), 'part.bin')
        self.assertNoPartsLeft()

    def test_cancel_between_parts_stops_and_leaves_no_part(self):
        stop = threading.Event()

        def during(path):
            if path.endswith('/chunk/0'):
                stop.set()
        curl = FakeCurl(during=during)
        with self.assertRaises(garlic.Cancelled):
            self.submit(curl, stop=stop)
        self.assertEqual(curl.paths(), ['/api/upload/init', '/api/upload/u1/chunk/0'])
        self.assertNoPartsLeft()

    def test_an_unexpected_error_mid_part_leaves_no_part(self):
        def during(path):
            if path.endswith('/chunk/1'):
                raise RuntimeError('boom')
        with self.assertRaises(RuntimeError):
            self.submit(FakeCurl(during=during))
        self.assertNoPartsLeft()

    def test_an_upload_id_that_cant_go_in_a_path_sends_nothing_more(self):
        for body in (b'{}', b'{"upload_id": "../../api/v1/x"}', b'{"upload_id": ".."}', b'{"upload_id": 7}',
                     b'{"upload_id": "a b"}', b'[]', b'{"upload_id": "' + b'a' * 200 + b'"}'):
            curl = FakeCurl({'/init': [(200, JSON, body)]})
            with self.assertRaises(garlic.GarlicError, msg=body):
                self.submit(curl)
            self.assertEqual(curl.paths(), ['/api/upload/init'], body)
        self.assertNoPartsLeft()


class WindowsNames(Base):
    def test_on_windows_curl_gets_each_part_by_its_ascii_name_from_its_folder(self):
        temp = self.root / 'Usuário Ñandú 名前' / 'Temp'
        temp.mkdir(parents=True)
        curl = FakeCurl()
        with patch.object(garlic, 'CURL_RELATIVE', True), patch.object(tempfile, 'tempdir', str(temp)):
            self.assertEqual(self.submit(curl), 'j1')
        self.assertEqual(curl.names, ['part.bin'] * 3)
        self.assertTrue(all(c and Path(c).parent == temp and Path(c).name.startswith('sg-upload-') for c in curl.cwds))
        self.assertEqual(b''.join(b for _i, b in curl.parts), PAYLOAD)
        self.assertEqual(list(temp.iterdir()), [])

    def test_elsewhere_curl_gets_the_whole_path(self):
        curl = FakeCurl()
        with patch.object(garlic, 'CURL_RELATIVE', False):
            self.submit(curl)
        self.assertEqual(curl.cwds, [None] * 3)
        self.assertTrue(all(os.path.isabs(n) and n.endswith('/part.bin') for n in curl.names))


class FakeUploadAPI(http.server.ThreadingHTTPServer):
    """GarlicSaves' upload API and job request, as the pull request describes them, keeping what each request carried."""

    def __init__(self):
        self.seen = []                          # (method, path, headers, body)
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                outer.seen.append(('POST', self.path, dict(self.headers), body))
                status, answer = 200, {'ok': True}
                if self.path == '/api/upload/init':
                    answer = {'upload_id': 'u-357'}
                elif self.path == '/api/v1/jobs':
                    status, answer = 201, {'job_id': 'j-357'}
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
    def run_upload(self, relative):
        srv = FakeUploadAPI()
        self.addCleanup(srv.shutdown)
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder) / 'Usuário 名前'
            temp.mkdir()
            save = Path(folder) / 'sdimg_sce_sdmemory'
            save.write_bytes(PAYLOAD)
            g = garlic.Garlic(srv.url, key='w' * 40, install_id='inst-357')
            g.CHUNK_SIZE = 16
            with patch.object(garlic, 'CURL_RELATIVE', relative), patch.object(tempfile, 'tempdir', str(temp)):
                self.assertEqual(g._submit({'operation': 'decrypt'}, str(save), 'sdimg_sce_sdmemory'), 'j-357')
            self.assertEqual(list(temp.iterdir()), [])
        return srv.seen

    def check(self, seen):
        self.assertEqual([p for _m, p, _h, _b in seen],
                         ['/api/upload/init', '/api/upload/u-357/chunk/0', '/api/upload/u-357/chunk/1',
                          '/api/upload/u-357/chunk/2', '/api/upload/u-357/complete', '/api/v1/jobs'])
        for _m, _p, headers, _b in seen:            # the worker key and installation ID on every request
            self.assertEqual(headers.get('X-Worker-Key'), 'w' * 40)
            self.assertEqual(headers.get('X-Installation-Id'), 'inst-357')
            if hasattr(garlic, 'CLIENT_HEADER'):    # 1.59.4's X-Client, once that is in: on the upload's requests too
                self.assertTrue(headers.get(garlic.CLIENT_HEADER, '').startswith('SaveGarage'))
        self.assertEqual(json.loads(seen[0][3]), {'filename': 'sdimg_sce_sdmemory', 'total_size': 40, 'chunk_size': 16})
        self.assertEqual(seen[0][2].get('Content-Type'), 'application/json')
        self.assertEqual(b''.join(b for _m, _p, _h, b in seen[1:4]), PAYLOAD)
        self.assertTrue(all(h.get('Content-Type') == 'application/octet-stream' for _m, _p, h, _b in seen[1:4]))
        job = seen[-1][3]
        self.assertIn(b'name="upload_ids"', job)
        self.assertIn(b'["u-357"]', job)
        self.assertNotIn(b'name="files"', job)

    def test_the_whole_upload_through_curl(self):
        self.check(self.run_upload(False))

    def test_the_whole_upload_through_curl_by_name_from_the_parts_folder(self):
        self.check(self.run_upload(True))


if __name__ == '__main__':
    unittest.main()
