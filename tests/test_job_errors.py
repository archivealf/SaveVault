"""How a job that fails ends (pull request #38): an unexpected error leaves its whole traceback in the job log,
scrubbed as every log entry is, and a GarlicSaves outage (an HTTP 5xx) ends it with garlic_unavailable."""
import os
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import garlic


def run_job(fn, kind='patch'):
    """Start a job that runs fn and wait for it to end: app.JOB as it ended."""
    app.start_job(kind, fn)
    deadline = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < deadline:
        time.sleep(0.01)
    return app.JOB


class FullTraceback(unittest.TestCase):
    def test_every_frame_and_the_whole_text_scrubbed(self):
        where = str(app.DATA / 'consoles' / 'C0151B94DE35' / 'sessions')
        text = 'cannot read %s/x %s' % (where, 'y' * 700)

        def frame(n):                   # two lines in turn: a traceback shortens a line repeated more than three times
            if n == 0:
                raise ValueError(text)
            if n % 2:
                frame(n - 1)
            else:
                frame(n - 1)
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = run_job(lambda: frame(30))
            entry = job['log'][-1]['m']
            self.assertEqual((job['status'], job['error']['code']), ('error', 'internal'))
        self.assertTrue(entry.startswith('Traceback (most recent call last):'), entry[:80])
        self.assertEqual(entry.count(', in frame'), 31)                    # every frame, the first one too
        self.assertTrue(entry.endswith('cannot read ' + os.sep.join(('<data>', 'consoles', '<console>', 'sessions')) + '/x ' + 'y' * 700), entry[-80:])
        self.assertNotIn(str(app.DATA), entry)
        if len(app.HOME) > 3:
            self.assertNotIn(app.HOME, entry)

    def test_a_very_long_text_is_cut(self):
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = run_job(lambda: (_ for _ in ()).throw(ValueError('z' * 50000)))
            entry = job['log'][-1]['m']
        self.assertIn('Traceback (most recent call last):', entry)
        self.assertLess(len(entry), app.TRACE_PART + 1000)
        self.assertTrue(entry.endswith('z…'))


class Answers:
    """Stands in for curl: each request gets the next (HTTP status, body) of answers; the last one is kept for the rest."""
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), 0

    def __call__(self, args, **kw):
        self.asked += 1
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if answer is SILENT:                # curl got no answer: on a result download, after writing part of the file
            if '-o' in args:
                Path(args[args.index('-o') + 1]).write_bytes(b'PK\x03\x04 part')
            raise garlic.NetworkError('network: curl: (28) Operation timed out after 50000 milliseconds with 0 bytes received')
        status, body = answer
        if '-o' in args:                    # a result download: the body goes to the file
            Path(args[args.index('-o') + 1]).write_bytes(body)
        return status, {'content-type': 'text/html' if body[:1] == b'<' else 'application/json'}, body


DOWN = (503, b'<html>Service Unavailable</html>')
SILENT = object()                       # no answer at all: curl fails (issue: a status check timed out mid-download)


class Outage(unittest.TestCase):
    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        clock = patch.object(garlic, 'time', SimpleNamespace(time=time.time, monotonic=time.monotonic, sleep=lambda s: None))
        clock.start()                       # garlic's waits between tries take no time here
        self.addCleanup(clock.stop)

    def answers(self, *a):
        curl = Answers(*a)
        self.g._curl = curl
        return curl

    def test_a_5xx_is_unavailable(self):
        for status, body in (DOWN, (500, b'{"error": "boom"}'), (522, b'')):
            self.answers((status, body))
            with self.assertRaises(garlic.Unavailable) as e:
                self.g._json(['https://garlic.invalid/api/v1/jobs/1'])
            self.assertEqual((e.exception.status, str(e.exception)), (status, 'GarlicSaves is unavailable (HTTP %d)' % status))
        self.answers((429, b'{}'))
        self.assertRaises(garlic.RateLimited, self.g._json, ['x'])         # a refusal stays a refusal

    def test_a_job_is_sent_again_and_then_given_up(self):
        self.answers(DOWN, (200, b'{"job_id": "j1"}'))
        self.assertEqual(self.g._submit({'operation': 'decrypt'}, __file__, 'f'), 'j1')
        curl = self.answers(DOWN)
        self.assertRaises(garlic.Unavailable, self.g._submit, {'operation': 'decrypt'}, __file__, 'f')
        self.assertEqual(curl.asked, garlic.DOWN_TRIES)

    def test_a_running_job_is_asked_about_again_and_then_given_up(self):
        self.answers(*[DOWN] * (garlic.DOWN_TRIES - 1) + [(200, b'{"status": "done"}')])
        self.assertEqual(self.g._wait('j1')['status'], 'done')
        curl = self.answers(DOWN)
        self.assertRaises(garlic.Unavailable, self.g._wait, 'j1')
        self.assertEqual(curl.asked, garlic.DOWN_TRIES)

    def test_a_result_that_cannot_be_fetched(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'result.zip'
            self.answers((504, b'<html>Gateway Timeout</html>'))
            self.assertRaises(garlic.Unavailable, self.g._result, 'j1', str(out))
            self.assertFalse(out.exists())

    def test_a_status_check_without_an_answer_is_asked_again_and_then_given_up(self):
        notes = []
        self.answers(*[SILENT] * (garlic.DOWN_TRIES - 1) + [(200, b'{"status": "done"}')])
        self.assertEqual(self.g._wait('j1', on_status=notes.append)['status'], 'done')
        self.assertEqual(notes, ['no answer from GarlicSaves, asking again'] * (garlic.DOWN_TRIES - 1) + ['done'])
        self.answers(SILENT, DOWN, SILENT, (200, b'{"status": "done"}'))    # a 5xx and no answer count together
        self.assertEqual(self.g._wait('j1')['status'], 'done')
        curl = self.answers(SILENT)
        with self.assertRaises(garlic.NetworkError) as e:
            self.g._wait('j1')
        self.assertEqual(curl.asked, garlic.DOWN_TRIES)
        self.assertTrue(str(e.exception).startswith('network: curl: (28)'))
        self.assertIsInstance(e.exception, garlic.GarlicError)              # what callers that catch GarlicError expect

    def test_a_result_download_is_tried_again_and_leaves_no_part(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'result.zip'
            curl = self.answers(SILENT, DOWN, (200, b'PK whole result'))
            self.g._result('j1', str(out))
            self.assertEqual((out.read_bytes(), curl.asked), (b'PK whole result', 3))
            out.unlink()
            curl = self.answers(SILENT)
            self.assertRaises(garlic.NetworkError, self.g._result, 'j1', str(out))
            self.assertEqual(curl.asked, garlic.Garlic.RESULT_TRIES)         # 1.59.1: more tries than a status check
            self.assertFalse(out.exists())
            curl = self.answers((404, b'{"error": "no such job"}'))           # not a 5xx: no second try
            self.assertRaises(garlic.GarlicError, self.g._result, 'j1', str(out))
            self.assertEqual(curl.asked, 1)
            self.assertFalse(out.exists())

    def test_the_job_ends_with_garlic_unreachable(self):
        def decrypt():
            raise garlic.NetworkError('network: curl: (28) Operation timed out after 50000 milliseconds with 0 bytes received')
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = run_job(decrypt, 'download')
            self.assertEqual((job['status'], job['error']['code']), ('error', 'garlic_unreachable'))
            self.assertTrue(job['error']['detail'].startswith('network: curl: (28)'))
            self.assertNotIn('Traceback', ''.join(x['m'] for x in job['log']))

    def test_the_job_ends_with_garlic_unavailable(self):
        def decrypt():
            raise garlic.Unavailable(502)
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = run_job(decrypt, 'download')
            self.assertEqual((job['status'], job['error']), ('error', {'code': 'garlic_unavailable',
                                                                        'detail': 'GarlicSaves is unavailable (HTTP 502)'}))
            self.assertNotIn('Traceback', ''.join(x['m'] for x in job['log']))

    def test_a_save_job_timeout_is_reported_as_garlic_unavailable(self):
        def decrypt():
            raise garlic.JobTimedOut('the save job timed out after 1200 s')

        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = run_job(decrypt, 'download')
            self.assertEqual(job['error'], {'code': 'garlic_unavailable', 'detail': 'the save job timed out after 1200 s'})
            self.assertNotIn('Traceback', ''.join(x['m'] for x in job['log']))

    def test_cancel_while_a_save_job_waits_ends_the_job_as_cancelled(self):
        self.assertIs(app.G.stop, app.CANCEL)                      # /api/cancel reaches the wait for a GarlicSaves job

        def decrypt():
            raise garlic.Cancelled()

        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = run_job(decrypt, 'download')
            self.assertEqual(job['error'], {'code': 'cancelled', 'detail': ''})
            self.assertNotIn('Traceback', ''.join(x['m'] for x in job['log']))



class KeyBusy(unittest.TestCase):
    """A transfer key that came too late or not at all during a send-back marks the job for the Send back step's note
    (issue #48: the PS5 gives up after about 30 s and can show NW-102254-4); a key in time, or another job, doesn't."""

    def test_a_late_or_missing_key_marks_a_send_back(self):
        with patch.dict(app.JOB, {'kind': 'upload', 'status': 'running', 'keyBusy': False, 'log': []}):
            app.key_line('Key service: answered in 1.8 s (1 request)')
            self.assertFalse(app.JOB['keyBusy'])
            for line in ('Key service: answered too late, after 30.0 s (3 requests)',
                         'Key service: no worker free after 42 s (3 requests queued)',
                         'Key service: could not reach GarlicSaves (no keys after 42 s, 3 requests)'):
                app.JOB['keyBusy'] = False
                app.key_line(line)
                self.assertTrue(app.JOB['keyBusy'], line)
                self.assertEqual(app.JOB['log'][-1]['m'], line)

    def test_other_jobs_and_other_lines_are_not_marked(self):
        with patch.dict(app.JOB, {'kind': 'download', 'status': 'running', 'keyBusy': False, 'log': []}):
            app.key_line('Key service: worker took too long (running after 42 s, 3 requests)')
            self.assertFalse(app.JOB['keyBusy'])
        with patch.dict(app.JOB, {'kind': 'upload', 'status': 'running', 'keyBusy': False, 'log': []}):
            app.key_line('key relay: ConnectionResetError')
            self.assertFalse(app.JOB['keyBusy'])

    def test_a_new_job_starts_unmarked(self):
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            app.JOB['keyBusy'] = True
            job = run_job(lambda: None, 'upload')
            self.assertFalse(job['keyBusy'])



class LongRateLimit(unittest.TestCase):
    """Issue #49: GarlicSaves can ask a sign-in to wait an hour (Retry-After: 3600). While a limit it announced is on,
    nothing more goes out to it, and the job's error says when the limit ends, so the page can say for about how long."""

    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')

    def test_a_429_asking_for_an_hour_starts_the_limit(self):
        self.g._curl = lambda args, **kw: (429, {'retry-after': '3600', 'content-type': 'application/json'}, b'{}')
        with self.assertRaises(garlic.RateLimited) as e:
            self.g._json(['https://garlic.invalid/api/v1/jobs'])
        self.assertEqual(e.exception.retry_after, 3600)
        self.assertTrue(self.g.limited())
        self.assertTrue(3590 <= self.g.limit_left() <= 3600)

    def test_nothing_goes_out_while_limited(self):
        self.g.limited_until = time.monotonic() + 3600
        curl = Answers((200, b'{"job_id": "j1"}'))
        self.g._curl = curl
        seen = []
        with self.assertRaises(garlic.RateLimited) as e:
            self.g.derive('00' * 16, '11' * 16, on_status=lambda n, s, r: seen.append((n, s, r)))
        self.assertTrue(3590 <= e.exception.retry_after <= 3600)
        self.assertEqual(seen[0][:2], (0, 'rate_limited'))
        self.assertRaises(garlic.RateLimited, self.g._submit, {'operation': 'decrypt'}, __file__, 'f')
        self.assertEqual(curl.asked, 0)

    def test_the_limit_ends(self):
        self.g.limited_until = time.monotonic() - 1
        self.assertFalse(self.g.limited())
        self.assertEqual(self.g.limit_left(), 0)

    def test_the_error_says_when_the_limit_ends(self):
        def refused():
            raise app.Fail('key_rate_limited', 'Key service: rate limited by GarlicSaves (retry after 3600 s)')
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'), \
                patch.object(app.G, 'limited_until', time.monotonic() + 3600):
            job = run_job(refused, 'pair')
            self.assertEqual(job['error']['code'], 'key_rate_limited')
            self.assertTrue(time.time() + 3580 <= job['error']['until'] <= time.time() + 3601)
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'), patch.object(app.G, 'limited_until', 0.0):
            job = run_job(refused, 'pair')
            self.assertNotIn('until', job['error'])


if __name__ == '__main__':
    unittest.main()


class ClockFirst(unittest.TestCase):
    """1.55.0: once one of Save Garage's relays refused a request of the job for this computer's clock (HTTP 401, either
    the backup key service or the backup service for the save crypto), the job ends with backup_clock whatever failed
    after it, with the refusal's words (and how far off the clock is) as its detail. A Cancel, an ending about the
    player's own steps or the save, and a clock refusal from before the job stay as they are."""
    def clock(self, what='key request'):
        import relayworker
        return relayworker.clock_error('Mon, 01 Jan 2024 00:00:00 GMT', what)     # long ago: the clock is days ahead

    def test_garlicsaves_failing_too_ends_with_the_clock(self):
        def fn():
            self.clock()
            raise garlic.Unavailable(503)
        with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = run_job(fn, 'download')
            error, log = job['error'], [l['m'] for l in job['log']]
        self.assertEqual(error['code'], 'backup_clock')
        self.assertRegex(error['detail'], r"^backup service: this computer's date and time look wrong, so it refused the key "
                                          r"request \(HTTP 401, the clock is about \d+ days ahead\); then garlic_unavailable$")
        self.assertTrue(any(l.startswith('Ended with garlic_unavailable') for l in log), log)

    def test_any_ending_a_service_caused_and_an_internal_error(self):
        for raise_ in (lambda: (_ for _ in ()).throw(app.Fail('key_timeout', 'timed out')),
                       lambda: (_ for _ in ()).throw(app.Fail('download_failed', 'EOFError')),
                       lambda: (_ for _ in ()).throw(ValueError('boom'))):
            def fn():
                self.clock('request')
                raise_()
            with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
                job = run_job(fn, 'download')
                self.assertEqual(job['error']['code'], 'backup_clock')
                self.assertIn('(HTTP 401', job['error']['detail'])

    def test_what_stays_as_it_is(self):
        def cancelled():
            self.clock()
            raise garlic.Cancelled()

        def no_save():
            self.clock()
            raise app.Fail('no_gta_save')

        def refused():
            self.clock()
            raise app.Fail('save_bad_value', 'x')
        self.clock()                                    # before the job: not this job's
        time.sleep(0.01)
        for fn, code in ((cancelled, 'cancelled'), (no_save, 'no_gta_save'), (refused, 'save_bad_value'),
                         (lambda: (_ for _ in ()).throw(garlic.Unavailable(503)), 'garlic_unavailable')):
            if code == 'garlic_unavailable':
                time.sleep(0.01)
            with patch.dict(app.JOB), patch.object(app, 'kill_proc'):
                job = run_job(fn, 'download')
                self.assertEqual(job['error']['code'], code)


class ChunkedUpload(unittest.TestCase):
    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.g.CHUNK_SIZE = 16

    def test_large_file_uses_chunks_and_preserves_bytes(self):
        import tempfile
        payload = bytes(range(32))
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'save.bin'
            source.write_bytes(payload)
            calls, chunks = [], []
            def curl(args, **kwargs):
                calls.append(args)
                if '--data-binary' in args:
                    chunks.append(Path(args[args.index('--data-binary') + 1].lstrip('@')).read_bytes())
                if any(str(arg).endswith('/init') for arg in args):
                    return 200, {'content-type': 'application/json'}, b'{"upload_id": "u1"}'
                if any(str(arg).endswith('/complete') for arg in args):
                    return 200, {'content-type': 'application/json'}, b'{"ok": true}'
                if any(str(arg).endswith('/jobs') for arg in args):
                    return 201, {'content-type': 'application/json'}, b'{"job_id": "j1"}'
                return 200, {'content-type': 'application/json'}, b'{"ok": true}'
            self.g._curl = curl
            self.assertEqual(self.g._submit({'operation': 'decrypt'}, str(source), 'save.bin'), 'j1')
        self.assertEqual(b''.join(chunks), payload)
        self.assertEqual(len(chunks), 2)
        self.assertTrue(any('/api/upload/init' in arg for args in calls for arg in args))
        self.assertTrue(any('/api/upload/u1/chunk/0' in arg for args in calls for arg in args))
        self.assertTrue(any('/api/upload/u1/chunk/1' in arg for args in calls for arg in args))
        self.assertTrue(any('/api/upload/u1/complete' in arg for args in calls for arg in args))
        job = next(args for args in calls if any(str(arg).endswith('/jobs') for arg in args))
        self.assertIn('upload_ids=["u1"]', job)
        self.assertFalse(any(arg.startswith('files=@') for arg in job))

    def test_small_file_stays_multipart(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'save.bin'
            source.write_bytes(b'x' * 16)
            calls = []
            def curl(args, **kwargs):
                calls.append(args)
                return 201, {'content-type': 'application/json'}, b'{"job_id": "j1"}'
            self.g._curl = curl
            self.assertEqual(self.g._submit({'operation': 'decrypt'}, str(source), 'save.bin'), 'j1')
        self.assertEqual(len(calls), 1)
        self.assertFalse(any('/api/upload/init' in args for args in calls))
        self.assertTrue(any(arg.startswith('files=@') for arg in calls[0]))
