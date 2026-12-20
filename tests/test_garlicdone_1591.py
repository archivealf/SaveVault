# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.1: "on GarlicSaves it shows as done, but Save Garage says it failed".

  * a GarlicSaves job Save Garage gave up on (the wait ran out, the status checks got no answer, Cancel, the result
    didn't come through) is kept, never DELETEd, and the next try of the same save checks it and downloads its result:
    no new job (GarlicSaves allows two active save jobs per account);
  * a finished job's download is tried RESULT_TRIES times; when none comes through the job ends with
    garlic_result_pending and an honest card ("GarlicSaves finished, but the result didn't come through");
  * a job GarlicSaves no longer has, or that failed, is forgotten and the save sent again; another file, or another
    sign-in, never takes a kept job;
  * back to GarlicSaves (FailoverGarlic): while the backup service (one console) has the job alone and is busy, GarlicSaves
    gets it again when it looks usable (its kept job, or its stats), without flapping, the first good result winning;
  * the job log names each job and its last status; the new texts are in all 14 languages.

GarlicSaves is faked in Garlic._curl's place, the backup service by a stand-in; every wait is scaled down."""
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
import test_problem_cards as pc  # noqa: E402

IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'G' * (0x10000 - 12)
B_IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'B' * (0x10000 - 12)
H = {'content-type': 'application/json'}
CURL18 = garlic.NetworkError('network: curl: (18) transfer closed with outstanding read data remaining', 18)


class FakeGarlicSaves:
    """Stands in for Garlic._curl. Each job made has a plan: a function of the seconds since it was made giving its
    status ('queued', 'running', 'done', 'failed', 'silent' for no answer, 'gone' for a 404). results: what each result
    download gets in turn ('ok', 'silent' or an HTTP status), then 'ok'. Records every request."""

    def __init__(self, *plans, results=()):
        self.plans, self.results = list(plans), list(results)
        self.jobs, self.posts, self.checks, self.downloads, self.deletes = {}, 0, 0, 0, []
        self.lock = threading.Lock()

    def __call__(self, args, timeout=320, key=True, data=None, stall=None, cwd=None, floor=1, stop=None):
        url = next(a for a in reversed(args) if str(a).startswith('http'))
        with self.lock:
            if args[:2] == ['-X', 'DELETE']:
                self.deletes.append(url.rsplit('/', 1)[1])
                return 204, {}, b''
            if args[:2] == ['-X', 'POST']:
                self.posts += 1
                jid = 'job%d' % self.posts
                self.jobs[jid] = [time.monotonic(), self.plans.pop(0) if self.plans else (lambda t: 'done')]
                return 201, H, json.dumps({'job_id': jid, 'status': 'queued', 'job_token': 'secret-token'}).encode()
            jid = url.split('/api/v1/jobs/')[1].split('/')[0]
            if jid not in self.jobs:
                return 404, H, b'{"error": "not found"}'
            made, plan = self.jobs[jid]
            if url.endswith('/result'):
                self.downloads += 1
                how = self.results.pop(0) if self.results else 'ok'
                out = args[args.index('-o') + 1]
                if how == 'silent':
                    Path(out).write_bytes(b'PK\3\4 part')
                    raise CURL18
                if how != 'ok':
                    return how, {'content-type': 'text/html'}, b''
                with zipfile.ZipFile(out, 'w') as z:
                    z.writestr('image', IMAGE)
                return 200, {}, b''
            self.checks += 1
            status = plan(time.monotonic() - made)
        if status == 'silent':
            raise garlic.NetworkError('network: curl: (28) Operation timed out', 28)
        if status == 'gone':
            return 404, H, b'{"error": "not found"}'
        return 200, H, json.dumps({'status': status, 'error': 'worker said no' if status == 'failed' else None}).encode()

    def finish(self, jid, then='done'):
        """GarlicSaves finishes a job now (what its site then shows)."""
        with self.lock:
            self.jobs[jid][1] = lambda t: then


def fast(fake, key='k' * 32):
    g = garlic.Garlic('https://garlic.invalid', key, '')
    g.CHECK_EVERY = ((None, 0.01),)
    g.RUNNING_EVERY = 0.01
    g.DOWN_WAITS = (0.01, 0.01, 0.01)
    g.RESULT_WAITS = (0.01,) * 5
    g.SAVE_JOB_TIMEOUT = 0.3
    g.stop = threading.Event()
    g._curl = fake
    return g


class Folder(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.ws = self.dir / 'workspace.zip'
        with zipfile.ZipFile(self.ws, 'w') as z:
            z.writestr('SAVEDATA/sce_sys/param.sfo', b'sfo')
            z.writestr('SAVEDATA/save.dat', b'edited')
        self.notes = []

    def encrypt(self, g, name='out.img', ws=None):
        out = self.dir / name
        g.encrypt(str(ws or self.ws), 'aa' * 8, str(out), on_status=self.notes.append)
        return out.read_bytes()


class KeptJobs(Folder):
    def test_a_job_done_after_the_wait_ran_out_is_fetched_by_try_again_with_no_new_job(self):
        gs = FakeGarlicSaves(lambda t: 'queued')
        g = fast(gs)
        with self.assertRaises(garlic.JobTimedOut) as got:
            self.encrypt(g)
        time.sleep(0.05)
        self.assertEqual(gs.deletes, [])                                    # never cancelled: it may still finish
        self.assertEqual(got.exception.garlic_job, 'job1')
        self.assertTrue(g.holds_job('job1'))
        gs.finish('job1')                                                   # "done" on GarlicSaves' site
        self.assertEqual(self.encrypt(g), IMAGE)                            # Try again
        self.assertEqual(gs.posts, 1)                                       # the same job, no second one
        self.assertFalse(g.holds_job('job1'))                               # its result is here: forgotten
        log = '\n'.join(self.notes)
        self.assertIn('sent to GarlicSaves as job job1', log)
        self.assertIn('GarlicSaves job job1 kept (last status: queued)', log)
        self.assertIn('GarlicSaves job job1 from an earlier try (last status: queued): checking it first, no new job', log)
        self.assertNotIn('secret-token', log)
        self.assertNotIn('k' * 32, log)

    def test_status_checks_without_an_answer_keep_the_job_and_try_again_picks_it_up(self):
        gs = FakeGarlicSaves(lambda t: 'silent')
        g = fast(gs)
        with self.assertRaises(garlic.NetworkError) as got:
            self.encrypt(g)
        self.assertEqual(gs.checks, garlic.DOWN_TRIES)
        self.assertEqual((got.exception.garlic_job, got.exception.garlic_status), ('job1', None))
        gs.finish('job1')
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual(gs.posts, 1)

    def test_cancel_keeps_the_job_and_sends_no_delete(self):
        gs = FakeGarlicSaves(lambda t: 'running')
        g = fast(gs)
        g.SAVE_JOB_TIMEOUT = 30
        threading.Timer(0.1, g.stop.set).start()
        with self.assertRaises(garlic.Cancelled):
            self.encrypt(g)
        time.sleep(0.05)
        self.assertEqual(gs.deletes, [])
        g.stop.clear()
        gs.finish('job1')
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual(gs.posts, 1)

    def test_a_rebuilt_workspace_zip_of_the_same_folder_is_the_same_request(self):
        gs = FakeGarlicSaves(lambda t: 'queued')
        g = fast(gs)
        with self.assertRaises(garlic.JobTimedOut):
            self.encrypt(g)
        time.sleep(0.01)
        with zipfile.ZipFile(self.ws, 'w', zipfile.ZIP_DEFLATED) as z:     # written again, as encrypt_slot does each try
            z.writestr('SAVEDATA/sce_sys/param.sfo', b'sfo')
            z.writestr('SAVEDATA/save.dat', b'edited')
        gs.finish('job1')
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual(gs.posts, 1)

    def test_another_save_or_another_sign_in_never_takes_a_kept_job(self):
        gs = FakeGarlicSaves(lambda t: 'queued')
        g = fast(gs)
        with self.assertRaises(garlic.JobTimedOut):
            self.encrypt(g)
        other = self.dir / 'other.zip'
        with zipfile.ZipFile(other, 'w') as z:
            z.writestr('SAVEDATA/save.dat', b'other edits')
        self.assertEqual(self.encrypt(g, ws=other), IMAGE)
        self.assertEqual(gs.posts, 2)                                       # another file: its own job
        g.set_signin('m' * 32)
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual(gs.posts, 3)                                       # another sign-in: its own job

    def test_a_kept_job_garlicsaves_no_longer_has_or_that_failed_is_sent_again(self):
        for then, note in (('gone', 'GarlicSaves no longer has job job1, so the save is sent again'),
                           ('failed', 'GarlicSaves job job1 had failed (worker said no), so the save is sent again')):
            with self.subTest(then=then):
                self.notes = []
                gs = FakeGarlicSaves(lambda t: 'queued')
                g = fast(gs)
                with self.assertRaises(garlic.JobTimedOut):
                    self.encrypt(g)
                gs.finish('job1', then)
                self.assertEqual(self.encrypt(g), IMAGE)
                self.assertEqual(gs.posts, 2)
                self.assertIn(note, self.notes)

    def test_a_job_that_failed_is_not_kept(self):
        gs = FakeGarlicSaves(lambda t: 'failed')
        g = fast(gs)
        with self.assertRaises(garlic.JobFailed):
            self.encrypt(g)
        self.assertFalse(g.holds_job('job1'))


class ResultDownload(Folder):
    def test_a_download_that_fails_is_tried_again_with_no_new_job(self):
        gs = FakeGarlicSaves(lambda t: 'done', results=['silent', 502, 'silent'])
        g = fast(gs)
        self.assertEqual(self.encrypt(g), IMAGE)
        self.assertEqual((gs.posts, gs.downloads), (1, 4))
        self.assertIn("GarlicSaves finished job job1, but its result didn't come through (curl 18), downloading it again "
                      "in 0.01 s (try 2 of 6)", self.notes)
        self.assertIn('result of GarlicSaves job job1 downloaded', self.notes)

    def test_a_download_that_never_comes_ends_honestly_and_try_again_fetches_it(self):
        gs = FakeGarlicSaves(lambda t: 'done', results=['silent'] * garlic.Garlic.RESULT_TRIES)
        g = fast(gs)
        with self.assertRaises(garlic.ResultPending) as got:
            self.encrypt(g)
        self.assertEqual(gs.downloads, garlic.Garlic.RESULT_TRIES)
        self.assertEqual(got.exception.job_id, 'job1')
        self.assertTrue(str(got.exception).startswith("GarlicSaves finished job job1, but its result didn't come through"))
        self.assertIsInstance(got.exception, tuple(garlic.FailoverGarlic.RETRYABLE))    # the backup may still do it
        self.assertEqual(self.g_deletes(gs), [])
        self.assertEqual(self.encrypt(g), IMAGE)                            # Try again: fetched, no new job
        self.assertEqual(gs.posts, 1)

    def g_deletes(self, gs):
        time.sleep(0.05)
        return gs.deletes


class JobEnding(unittest.TestCase):
    """How a job ends for a kept GarlicSaves job: garlic_result_pending, and kept for the codes Try again picks up."""

    def run_job(self, fn, kind='upload'):
        app.start_job(kind, fn)
        deadline = time.time() + 10
        while app.JOB['status'] == 'running' and time.time() < deadline:
            time.sleep(0.01)
        return app.JOB

    def test_result_pending_and_kept(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g._keep_job('key', 'job7', 'done', 'done')
        pending = garlic.ResultPending('job7', CURL18)
        lost = garlic.NetworkError('network: curl: (28) timed out', 28)
        lost.garlic_job = 'job7'
        gone = garlic.Unavailable(503)
        gone.garlic_job = 'job8'                                          # not kept (forgotten): no "kept"
        with patch.object(app, 'G', g), patch.dict(app.JOB), patch.object(app, 'kill_proc'):
            job = self.run_job(lambda: (_ for _ in ()).throw(pending))
            self.assertEqual(job['error']['code'], 'garlic_result_pending')
            self.assertTrue(job['error']['kept'])
            self.assertIn('GarlicSaves job job7 is kept: Try again checks it first and sends no new job',
                          [x['m'] for x in job['log']])
            job = self.run_job(lambda: (_ for _ in ()).throw(lost))
            self.assertEqual((job['error']['code'], job['error'].get('kept')), ('garlic_unreachable', True))
            job = self.run_job(lambda: (_ for _ in ()).throw(gone))
            self.assertEqual(job['error']['code'], 'garlic_unavailable')
            self.assertNotIn('kept', job['error'])
            self.assertEqual(app.decrypt_error(pending)['code'], 'garlic_result_pending')
            self.assertTrue(app.decrypt_error(pending)['kept'])


# ---------------------------------------------------------------- back to GarlicSaves while the backup service is busy
K = 100.0       # FailoverGarlic's waits scaled down: one second of the real race is 10 ms here


class BusyRelay:
    """Save Garage's backup service, one console, busy: it says "busy, trying again in 30 s" and answers only after
    `delay` real seconds (B_IMAGE), or never while `stuck`. Counts its tries; at most one at a time."""
    BUSY_TRIES = 4
    STOPPABLE = True
    SERVICE = "Save Garage's backup service"

    def __init__(self, delay=10.0, state='busy'):
        self.delay, self.state = delay, state
        self.calls, self.active, self.most, self.stops = 0, 0, 0, []
        self.lock = threading.Lock()

    def status(self):
        return self.state

    def encrypt(self, ws, account, out, on_status=None, *, busy_tries=None, stop=None):
        with self.lock:
            self.calls += 1
            self.active += 1
            self.most = max(self.most, self.active)
        self.stops.append(stop)
        try:
            if on_status:
                on_status("Save Garage's backup service is busy, trying again in 30 s")
            if stop.wait(self.delay):
                raise garlic.Cancelled()
            Path(out).write_bytes(B_IMAGE)
            return out
        finally:
            with self.lock:
                self.active -= 1


class BackToGarlic(Folder):
    def setUp(self):
        super().setUp()
        self.events = []

    def router(self, g, relay, up=lambda: True):
        r = garlic.FailoverGarlic(g, relay, notify=lambda op, phase, e: self.events.append((phase, str(e or ''))), garlic_up=up)
        for name in ('EARLY_HOLD', 'HEDGE_AFTER', 'SEND_HEDGE', 'EARLY_AFTER', 'RUN_HEDGE', 'PRIMARY_DELAY', 'STATUS_EVERY',
                     'SWITCH_AFTER', 'MIN_SIDE', 'UP_EVERY'):
            setattr(r, name, getattr(garlic.FailoverGarlic, name) / K)
        r.TICK = 0.002
        return r

    def run_encrypt(self, r, progress=None):
        out = self.dir / 'out.img'
        kw = {'on_progress': progress} if progress else {}
        return Path(r.encrypt(str(self.ws), 'aa' * 8, str(out), on_status=self.notes.append, **kw)).read_bytes()

    def test_garlicsaves_lost_its_job_the_backup_is_busy_so_the_kept_job_is_checked_and_wins(self):
        gs = FakeGarlicSaves(lambda t: 'silent' if t < 0.5 else 'done')    # no answer at first, then done on its site
        g = fast(gs)
        g.SAVE_JOB_TIMEOUT = 30
        relay = BusyRelay(delay=30)
        seen = []
        self.assertEqual(self.run_encrypt(self.router(g, relay, up=lambda: False), seen.append), IMAGE)
        self.assertEqual(gs.posts, 1)                                       # the job from before: no second one
        self.assertEqual(relay.calls, 1)
        self.assertTrue(relay.stops[0].is_set())                            # the backup's request was called off
        backs = [e for p, e in self.events if p == 'back']
        self.assertEqual(backs, ["Save Garage's backup service is busy, so Save Garage went back to GarlicSaves, to check "
                                 "its job from before (no new job)"])
        self.assertTrue(any(x.get('back') for x in seen))                   # the page's stage: back at GarlicSaves
        self.assertEqual(relay.most, 1)
        time.sleep(0.05)
        self.assertEqual(gs.deletes, [])

    def test_with_no_kept_job_garlicsaves_gets_a_new_one_once_its_stats_say_it_takes_jobs(self):
        gs = FakeGarlicSaves(lambda t: 'failed', lambda t: 'done')
        g = fast(gs)
        relay = BusyRelay(delay=30)
        # a worker failure on its own console (WORKER_FAILED) sends the job to the backup and leaves nothing kept
        with patch.object(FakeGarlicSaves, '__call__', wraps_failed(FakeGarlicSaves.__call__)):
            self.assertEqual(self.run_encrypt(self.router(g, relay, up=lambda: True)), IMAGE)
        self.assertEqual(gs.posts, 2)
        self.assertIn(('back', "Save Garage's backup service is busy, so Save Garage went back to GarlicSaves, which is "
                               "taking jobs again"), self.events)

    def test_no_flapping_while_garlicsaves_does_not_look_usable(self):
        gs = FakeGarlicSaves(lambda t: 'failed')
        g = fast(gs)
        relay = BusyRelay(delay=150 / K)                                    # busy, but done after 150 s
        with patch.object(FakeGarlicSaves, '__call__', wraps_failed(FakeGarlicSaves.__call__)):
            self.assertEqual(self.run_encrypt(self.router(g, relay, up=lambda: False)), B_IMAGE)
        self.assertEqual(gs.posts, 1)                                       # GarlicSaves was never asked again
        self.assertNotIn('back', [p for p, e in self.events])

    def test_the_backup_finishing_first_wins_and_garlicsaves_job_is_dropped(self):
        gs = FakeGarlicSaves(lambda t: 'silent' if t < 0.3 else 'queued')  # back at GarlicSaves, but still queued there
        g = fast(gs)
        g.SAVE_JOB_TIMEOUT = 30
        relay = BusyRelay(delay=90 / K)
        self.assertEqual(self.run_encrypt(self.router(g, relay, up=lambda: True)), B_IMAGE)
        self.assertIn('back', [p for p, e in self.events])
        self.assertEqual(gs.posts, 1)
        time.sleep(0.05)
        self.assertFalse(g.holds_job('job1'))                               # the backup's result was used
        self.assertEqual(gs.deletes, ['job1'])                              # not done: freed at GarlicSaves (2-job limit)

    def test_at_most_two_goes_back_and_never_two_tries_at_garlicsaves_at_once(self):
        gs = FakeGarlicSaves(lambda t: 'silent')                            # GarlicSaves never answers
        g = fast(gs)
        g.SAVE_JOB_TIMEOUT = 30
        relay = BusyRelay(delay=400 / K)
        live, most = [0], [0]
        orig = garlic.Garlic.encrypt

        def counted(*a, **k):
            live[0] += 1
            most[0] = max(most[0], live[0])
            try:
                return orig(*a, **k)
            finally:
                live[0] -= 1
        with patch.object(g, 'encrypt', lambda *a, **k: counted(g, *a, **k)):
            self.assertEqual(self.run_encrypt(self.router(g, relay, up=lambda: True)), B_IMAGE)
        self.assertEqual([p for p, e in self.events].count('back'), garlic.FailoverGarlic.BACKS)   # twice, no more
        self.assertEqual(most[0], 1)
        self.assertEqual(gs.posts, 1)                                       # every go back checked the same job
        self.assertEqual(relay.most, 1)


def wraps_failed(call):
    """GarlicSaves' worker fails the job on its own console ('populated CoW image'): FailoverGarlic's WORKER_FAILED."""
    def wrapped(self, args, **kw):
        status, h, body = call(self, args, **kw)
        if body and b'"failed"' in body:
            body = json.dumps({'status': 'failed', 'error': 'Cannot finalize the populated CoW image'}).encode()
        return status, h, body
    return wrapped


class KeyRelay(unittest.TestCase):
    """ppr_derive: the busy relay console isn't asked as a mere slow-GarlicSaves hedge while GarlicSaves clearly works;
    GarlicSaves failing still asks it at once."""

    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.local = type('L', (), {'SERVICE': 'the Save Garage relay', 'calls': 0})()
        self.lines = []

    def relay(self, gderive):
        self.g.derive = gderive
        r = garlic.OracleRelay(self.g, log=self.lines.append, local=self.local)
        r.KEY_HEDGE_AFTER = 0.05
        r.garlic_up = lambda: True
        return r

    def local_derive(self, *a, **k):
        self.local.calls += 1
        return b'L' * 40

    def test_slow_garlicsaves_and_a_busy_relay(self):
        self.local.derive = self.local_derive

        def slow(*a, **k):
            time.sleep(0.3)
            return b'G' * 40
        r = self.relay(slow)
        r._local_failed(garlic.Unavailable(503))                            # the relay was busy a moment ago
        rec = garlic.Derivations().start()
        with patch.object(garlic, 'still_waiting', lambda c: True):
            self.assertEqual(r._race(None, b'\0' * 32, rec), b'G' * 40)
        self.assertEqual(self.local.calls, 0)
        self.assertTrue(any('only GarlicSaves is asked unless it fails' in x for x in self.lines))

    def test_garlicsaves_failing_still_asks_the_relay(self):
        self.local.derive = self.local_derive

        def fails(*a, **k):
            raise garlic.NetworkError('network: none')
        r = self.relay(fails)
        r._local_failed(garlic.Unavailable(503))
        rec = garlic.Derivations().start()
        with patch.object(garlic, 'still_waiting', lambda c: True):
            self.assertEqual(r._race(None, b'\0' * 32, rec), b'L' * 40)
        self.assertEqual(self.local.calls, 1)


class Page(unittest.TestCase):
    NEW = ('GarlicSaves finished, but the result didn’t come through. Press Try again to fetch it (no new job needed).',
           'GarlicSaves finished, but the result didn’t come through',
           'Press Try again to fetch it (no new job needed).',
           'GarlicSaves may still finish this job. Press Try again: Save Garage checks that job first instead of sending a new one.',
           'The backup service is busy, so Save Garage went back to GarlicSaves, which is taking jobs again',
           'back at GarlicSaves')

    def test_every_new_text_in_14_languages_without_dashes(self):
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for f in langs:
            d = json.loads(f.read_text('utf-8'))
            for k in self.NEW:
                self.assertIn(k, d, f.stem)
                self.assertNotIn(chr(0x2014), d[k])
                self.assertNotIn('riorit', d[k].lower())
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for k in self.NEW:
            self.assertIn(k.replace('’', '’'), js)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_cards(self):
        pending, kept, plain = pc.node(
            "console.log(JSON.stringify([problemOf({code: 'garlic_result_pending', kept: true}), "
            "problemOf({code: 'garlic_unavailable', kept: true}, {garlicStats: null}), "
            "problemOf({code: 'garlic_unavailable'}, {garlicStats: null})]));")
        self.assertEqual(pending['title'], 'GarlicSaves finished, but the result didn’t come through')
        self.assertEqual(pending['steps'], ['Press Try again to fetch it (no new job needed).'])
        self.assertEqual(pending['tone'], 'warn')
        self.assertEqual(kept['steps'][-1], 'GarlicSaves may still finish this job. Press Try again: Save Garage checks '
                                            'that job first instead of sending a new one.')
        self.assertNotIn('Try again.', kept['steps'])
        self.assertEqual(plain['steps'], ['Wait a few minutes.', 'Try again.'])


class DecryptStage(unittest.TestCase):
    def test_back_at_garlicsaves_is_its_own_stage(self):
        info = {}
        app.decrypt_note(info, {'try': 1, 'tries': 3})
        app.decrypt_note(info, {'service': 'garlic', 'status': 'sending'})
        app.decrypt_note(info, {'service': 'backup', 'status': None})
        self.assertEqual(info['stage'], 'backup')
        app.decrypt_note(info, {'service': 'both', 'status': 'queued', 'back': True})
        self.assertEqual(info['stage'], 'back')


if __name__ == '__main__':
    unittest.main()
