# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.1 (internalopen-160, Discord 13 Dec 2026, two Windows players on 1.60.0 with a PS5): "Problem: internal / Error
code: internal" as the app opened, with nothing else under Show details.

What made that card empty: an exception in a GET handler (no handler of its own caught it) closed the connection with no
answer, so the page's fetch failed with "TypeError: Failed to fetch", which has no code (so 'internal') and no detail;
and a POST's 'internal' detail was the bare repr, never scrubbed. Now every request that fails unexpectedly answers 500
internal with the step (method and path, never the query), the exception's class and the function it was raised in,
scrubbed of folders and user names; a job's 'internal' says its kind too; and the page says which request got no answer
and why. Also checked here: the Origins the Windows app and the zip's browser send are still taken (secapp-160)."""
import email.message
import io
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
import nodescript  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WIN_HOME = 'C:\\Users\\Alice Smith'


def request(method, path, headers=(), body=b'', port=7283, broken=None):
    """A request to the app's handler, without a socket, from this computer: (HTTP status, headers, answer bytes)."""
    h = app.H.__new__(app.H)
    h.server = type('S', (), {'server_address': ('127.0.0.1', port)})()
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = '127.0.0.1:%d' % port
    for k, v in headers:
        h.headers[k] = v
    h.rfile, h.wfile = io.BytesIO(body), broken or io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    if broken is not None:
        return None, {}, b''
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    if not head:
        return None, {}, b''
    lines = head.decode('latin-1').split('\r\n')
    return int(lines[0].split()[1]), dict(x.split(': ', 1) for x in lines[1:]), answer


def library_fails():
    raise RuntimeError('could not list %s\\AppData\\Local\\SaveGarage\\decrypted-edits' % WIN_HOME)


class GetAnswersInternal(unittest.TestCase):
    def test_an_exception_in_a_get_is_a_500_with_the_step_and_class(self):
        with patch.object(app, 'TOKEN', ''), patch.object(app, 'local_edit_files', library_fails), \
                patch.object(app, 'say_log') as said:
            code, _, answer = request('GET', '/api/local-library?sg_token=secret-token')
        self.assertEqual(code, 500)                       # before: no answer at all ("Failed to fetch" on the page)
        detail = json.loads(answer)
        self.assertEqual(detail['error'], 'internal')
        d = detail['detail']
        for want in ('GET /api/local-library', 'RuntimeError', 'library_fails', 'test_internalopen_1601.py'):
            self.assertIn(want, d)
        for never in ('Alice', 'secret-token', 'sg_token', str(ROOT)):
            self.assertNotIn(never, d)
        self.assertIn('<user>', d)
        self.assertTrue(said.called)                      # and in the app's log
        self.assertNotIn('Alice', said.call_args[0][0])

    def test_an_exception_before_the_handler_is_answered_too(self):
        # _local_only runs before any handler's own try: an exception there closed the connection as well
        with patch.object(app, 'TOKEN', ''), patch.object(app, 'same_origin', side_effect=TypeError('bad origin')), \
                patch.object(app, 'say_log'):
            code, _, answer = request('POST', '/api/network', [('Origin', 'http://127.0.0.1:7283'), ('Content-Length', '2'),
                                                               ('Content-Type', 'application/json')], b'{}')
        self.assertEqual(code, 500)
        d = json.loads(answer)['detail']
        self.assertIn('POST /api/network', d)
        self.assertIn('TypeError', d)

    def test_a_client_that_went_away_gets_nothing_more(self):
        class Gone(io.BytesIO):
            def write(self, b):
                raise ConnectionAbortedError(10053, 'aborted')
        with patch.object(app, 'TOKEN', ''), patch.object(app, 'say_log') as said:
            request('GET', '/api/local-library', broken=Gone())      # raises nothing
        self.assertFalse(said.called)

    def test_known_answers_unchanged(self):
        with patch.object(app, 'TOKEN', ''):
            code, _, answer = request('GET', '/api/nothing-here')
        self.assertEqual((code, json.loads(answer)['error']), (404, 'not_found'))


class PostAnswersInternal(unittest.TestCase):
    def test_post_internal_detail_is_scrubbed_with_the_step(self):
        boom = RuntimeError('no route from %s\\AppData' % WIN_HOME)
        with patch.object(app, 'TOKEN', ''), patch.object(app.G, 'reachable', side_effect=boom):
            code, _, answer = request('POST', '/api/network', [('Content-Type', 'application/json'), ('Content-Length', '2')],
                                      b'{}')
        self.assertEqual(code, 500)
        d = json.loads(answer)['detail']
        self.assertTrue(d.startswith('POST /api/network: RuntimeError'), d)
        self.assertNotIn('Alice', d)
        self.assertLessEqual(len(d), 300)


class Detail(unittest.TestCase):
    def test_repr_of_a_windows_path_is_scrubbed(self):
        with patch.object(app, 'HOME', WIN_HOME), patch.object(app, 'DATA', Path('/nowhere/SaveGarage')):
            e = ValueError('bad file %r' % (WIN_HOME + '\\AppData\\Local\\SaveGarage\\x.json'))
            d = app.internal_detail(e, 'job download')
        self.assertTrue(d.startswith('job download: ValueError'), d)
        self.assertNotIn('Alice', d)

    def test_other_user_folders(self):
        for text in ('C:\\Users\\bob\\x', 'c:/Users/bob/x', 'C:\\\\Users\\\\bob\\\\x', '/home/bob/x', '/Users/bob/x'):
            self.assertNotIn('bob', app.scrub(text), text)
        self.assertEqual(app.scrub('C:\\Users\\<user>\\x'), 'C:\\Users\\<user>\\x')

    def test_where_it_was_raised(self):
        def step():
            raise KeyError('x')
        try:
            step()
        except KeyError as e:
            d = app.internal_detail(e, 'GET /api/state')
        self.assertIn('KeyError in step (test_internalopen_1601.py:', d)

    def test_a_job_that_fails_unexpectedly_says_its_kind_and_class(self):
        def fn():
            raise ZeroDivisionError('division by zero')
        with patch.dict(app.JOB, {'status': 'idle'}), patch.object(app.LINE, 'warm', lambda: None):
            app.start_job('download', fn)
            for _ in range(200):
                if app.JOB['status'] != 'running':
                    break
                import time
                time.sleep(0.01)
            err = dict(app.JOB.get('error') or {})
        self.assertEqual(err.get('code'), 'internal')
        self.assertIn('download: ZeroDivisionError in fn', err.get('detail', ''))


class WindowsOrigins(unittest.TestCase):
    """secapp-160 kept: the pages Save Garage itself opens are taken, other sites aren't."""
    def test_the_apps_own_pages(self):
        with patch.object(app, 'TOKEN', ''):
            for port, origin in ((7283, 'http://127.0.0.1:7283'), (7283, 'http://localhost:7283'),   # the zip's browser
                                 (51234, 'http://127.0.0.1:51234'), (7283, None)):               # the Windows app, none
                hdr = [('Origin', origin)] if origin else []
                code, _, _ = request('GET', '/api/local-library', hdr, port=port)
                self.assertEqual(code, 200, origin)
            for origin in ('http://127.0.0.1:3000', 'null', 'https://evil.example'):
                code, _, _ = request('GET', '/api/local-library', [('Origin', origin)])
                self.assertEqual(code, 403, origin)


def _between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def test_a_request_with_no_answer_says_which_and_why(self):
        mod = _between(self.JS, '  const noAnswer = ', '  async function api(')
        script = mod + """
          const a = noAnswer('GET', '/api/local-library?sg_token=abc', new TypeError('Failed to fetch'));
          const t = noAnswer('POST', '/api/discover', Object.assign(new Error('signal timed out'), {name: 'TimeoutError', code: 23}));
          console.log(JSON.stringify([a.name, a.code ?? null, a.detail, t.name, t.code ?? null, t.detail]));"""
        out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])
        got = json.loads(out.stdout)
        self.assertEqual(got[:3], ['TypeError', None, 'GET /api/local-library: TypeError: Failed to fetch'])
        # statespeed-161: a timeout is "Save Garage is taking long to answer" (slow_answer), with the same details
        self.assertEqual(got[3:], ['TimeoutError', 'slow_answer', 'POST /api/discover: TimeoutError: signal timed out'])

    def test_api_wraps_the_fetch(self):
        api = _between(self.JS, '  async function api(', '  async function act(')
        self.assertIn("catch (err) { throw noAnswer(post ? 'POST' : 'GET', path, err); }", api)

    def test_a_script_error_on_a_card_says_its_class(self):
        import test_problem_cards as pc
        out = pc.node("""const p = problemOf(new TypeError("Cannot read properties of undefined (reading 'split')"));
          const q = problemOf({code: 'internal', detail: 'GET /api/state: KeyError'});
          console.log(JSON.stringify([p.code, p.raw, q.raw]));""")
        self.assertEqual(out[0], 'internal')
        self.assertEqual(out[1], "Error code: internal\nTypeError: Cannot read properties of undefined (reading 'split')")
        self.assertEqual(out[2], 'Error code: internal\nGET /api/state: KeyError')


if __name__ == '__main__':
    unittest.main()
