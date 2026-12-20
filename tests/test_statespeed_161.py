"""statespeed-161 (1.60.1, Windows): "Error code: internal" and no save would load. The player's log had GET /api/state
taking 10 to 18 s, over and over: every poll (one a second) read every download's folder (snapshot_history, kept_send's
has_story_saves and recovery checks, offline_backups) and the page's own files (pagecheck), most of it under LOCK, and
choosing a PS5 read every download's folder under LOCK too (restore_session). On a slow disk (an antivirus scanning, a
OneDrive folder, a hard drive, many downloads) the polls queued up behind each other until the page's request gave up.

Now /api/state reads the folders outside LOCK and keeps what it read for a few seconds (scan_cached): a new download,
a job ending or a POST reads them again; a poll never waits for a folder to be read once there is a value. The page's
files are checked at start-up and when index.html is served, not on a poll. restore_session looks only into the folders
it needs. A /api/state that takes STATE_SLOW seconds says which part was slow, once a minute at most. On the page, a
request that timed out is "Save Garage is taking long to answer" with Show details, never "internal"."""
import contextlib
import inspect
import io
import json
import pathlib
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
import pagecheck
from test_recovery import CONSOLE, SLOT

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
MANY = 2000                                     # downloads of one PS5
DELAY = 0.0001                                  # seconds each is_dir takes: a slow disk
BUDGET = 0.25                                   # seconds a poll may take once the folders were read
REAL_IS_DIR = pathlib.Path.is_dir


def stamp(minutes_ago):
    return time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() - 40 * 86400 - minutes_ago * 60))


def fresh_scans():
    return {'gen': 0, 'entries': {}, 'busy': set()}


class Slow(unittest.TestCase):
    """A data folder with MANY downloads on a disk where every is_dir takes `delay` seconds (DELAY where the time
    matters; the others only count the calls)."""
    delay = DELAY

    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        cls.data = Path(cls.td.name)
        cls.sessions = cls.data / 'consoles' / CONSOLE['hostId'] / 'sessions'
        cls.names = [stamp(i) for i in range(MANY)]                # the newest first
        for name in cls.names:
            (cls.sessions / name / 'orig').mkdir(parents=True)
            (cls.sessions / name / 'orig' / SLOT).write_bytes(b'x')

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def setUp(self):
        self.calls = []
        test = self

        def slow_is_dir(path, *a, **kw):
            test.calls.append((threading.get_ident(), app.LOCK._is_owned()))
            if test.delay:
                time.sleep(test.delay)
            return REAL_IS_DIR(path, *a, **kw)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(app, 'DATA', self.data))
        stack.enter_context(patch.dict(app.STATE, {'console': dict(CONSOLE), 'session': None, 'localEdit': False,
                                                   'readyToUpload': False}))
        stack.enter_context(patch.object(app, 'SCANS', fresh_scans()))
        stack.enter_context(patch.object(pathlib.Path, 'is_dir', slow_is_dir))
        stack.enter_context(patch.dict(app._STATE_SLOW, {'said': time.monotonic()}))    # no slow-state lines here
        stack.enter_context(patch.dict(pagecheck._last, {'at': time.monotonic(), 'root': str(app.UI), 'problems': [],
                                                         'said': []}))
        app.REQUEST.loopback = True
        self.addCleanup(setattr, app.REQUEST, 'loopback', False)

    def timed(self, **kw):
        t = time.monotonic()
        s = app.public_state(**kw)
        return s, time.monotonic() - t

    def settle(self):
        """Wait for the threads that read the folders again."""
        end = time.monotonic() + 30
        while app.SCANS['busy'] and time.monotonic() < end:
            time.sleep(0.02)

    def edit(self, name):
        (self.sessions / name / 'mod').mkdir(exist_ok=True)
        (self.sessions / name / 'mod' / (SLOT + app.SAVED_EDITS[0])).write_text('{}')
        self.addCleanup(shutil.rmtree, self.sessions / name / 'mod', True)


class Polls(Slow):
    def test_polls_are_fast_after_the_first(self):
        first, took = self.timed(polling=True)
        self.assertEqual(first['savesHere'], MANY)
        self.assertEqual(first['keptSend'], {'id': self.names[0], 'date': self.names[0], 'edited': False, 'sent': False})
        self.assertGreater(took, MANY * DELAY, 'the first one reads the folders')
        for _ in range(5):
            s, took = self.timed(polling=True)
            self.assertLess(took, BUDGET)
            self.assertEqual((s['savesHere'], s['keptSend']), (first['savesHere'], first['keptSend']))

    def test_polls_together_read_the_folders_once(self):
        took = []

        def one():
            app.REQUEST.loopback = True          # per thread, as each request's own
            took.append(self.timed(polling=True)[1])
        threads = [threading.Thread(target=one) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        together = len(self.calls)
        self.calls.clear()
        with patch.object(app, 'SCANS', fresh_scans()):
            one()
        self.assertLessEqual(together, len(self.calls) + 10, 'four polls at once read the folders as one does')

    def test_a_poll_after_the_time_is_up_does_not_wait(self):
        with patch.object(app, 'SCAN_TTL', 0.2):
            self.timed(polling=True)
            time.sleep(0.3)
            before = len(self.calls)
            s, took = self.timed(polling=True)
            self.assertLess(took, BUDGET, 'the last answer, while a thread reads the folders again')
            self.settle()
            self.assertGreater(len(self.calls), before, 'read again')
            self.assertEqual(s['savesHere'], MANY)

    def test_a_poll_after_a_change_does_not_wait_but_the_answer_to_the_post_has_it(self):
        self.timed(polling=True)
        app.scans_changed()                     # a POST or a job ended
        s, took = self.timed(polling=True)
        self.assertLess(took, BUDGET)
        self.settle()
        app.scans_changed()
        s, took = self.timed()                  # a POST's answer: reads them
        self.assertGreater(took, MANY * DELAY)


class Changes(Slow):
    delay = 0
    def test_a_new_download_is_seen_at_once(self):
        first = app.public_state(polling=True)
        newest = stamp(-5)
        (self.sessions / newest / 'orig').mkdir(parents=True)
        (self.sessions / newest / 'orig' / SLOT).write_bytes(b'x')
        self.addCleanup(shutil.rmtree, self.sessions / newest, True)
        self.edit(newest)
        app.scans_changed()                     # the download job ended
        s = app.public_state()
        self.assertNotEqual(first['keptSend'], s['keptSend'])
        self.assertEqual(s['keptSend'], {'id': newest, 'date': newest, 'edited': True, 'sent': False})
        self.assertEqual(s['savesHere'], MANY + 1)
        # a poll has it too, at the latest once the thread reading the folders is done
        app.public_state(polling=True)
        self.settle()
        self.assertEqual(app.public_state(polling=True)['keptSend']['id'], newest)

    def test_the_sessions_folder_changing_is_seen_without_being_told(self):
        app.public_state()
        newest = stamp(-6)
        (self.sessions / newest / 'orig').mkdir(parents=True)
        (self.sessions / newest / 'orig' / SLOT).write_bytes(b'x')
        self.addCleanup(shutil.rmtree, self.sessions / newest, True)
        self.assertEqual(app.public_state()['keptSend']['id'], newest)       # its change time is part of the key

    def test_a_change_inside_a_download_waits_for_the_generation(self):
        app.public_state()
        self.edit(self.names[3])
        self.assertFalse(app.public_state()['keptSend']['edited'], 'within SCAN_TTL and nothing said: the last answer')
        app.scans_changed()
        self.assertEqual(app.public_state()['keptSend'], {'id': self.names[3], 'date': self.names[3], 'edited': True,
                                                          'sent': False})

    def test_an_open_download_older_than_the_newest(self):
        app.STATE['session'] = str(self.sessions / self.names[5])
        with patch.object(app, 'backup_ready', return_value=False):
            s = app.public_state(polling=True)
            self.assertEqual(s['snapshot'], {'date': self.names[5], 'sent': False, 'older': True})
            self.assertLess(self.timed(polling=True)[1], BUDGET)

    def test_posts_and_jobs_start_over(self):
        h = app.H.__new__(app.H)
        h._do_post = lambda: None
        for path, bump in (('/api/local-delete', 2), ('/api/open-history', 2), ('/api/preview', 0), ('/api/discover', 0)):
            h.path = path
            gen = app.SCANS['gen']
            app.H.do_POST(h)
            self.assertEqual(app.SCANS['gen'] - gen, bump, path)
        run = inspect.getsource(app.start_job)
        self.assertIn('scans_changed()', run[run.index('def run():'):run.index('def run_job():')])


class Lock(Slow):
    delay = 0
    def test_lock_is_not_held_while_the_folders_are_read(self):
        app.public_state(polling=True)
        app.scans_changed()
        app.public_state()
        app.STATE['session'] = str(self.sessions / self.names[1])
        app.scans_changed()
        with patch.object(app, 'backup_ready', return_value=False):
            app.public_state()
        self.assertGreater(len(self.calls), 2 * MANY)
        held = [c for c in self.calls if c[1]]
        self.assertEqual(held, [], '%d of %d is_dir calls under LOCK' % (len(held), len(self.calls)))

    def test_choosing_a_ps5_looks_into_few_folders(self):
        app.restore_session()                   # what _select_console runs under LOCK
        self.assertLess(len(self.calls), 10)
        self.calls.clear()
        app.restore_session(self.names[7] + '/' + 'a' * 24)     # a recovery the player picked
        self.assertLess(len(self.calls), 10)

    def test_a_recovery_is_found_without_the_whole_list(self):
        name = self.names[2]
        copy = self.sessions / name / 'recoveries' / ('b' * 24)
        for part in ('before-recovery', 'lib'):
            (copy / part).mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.sessions / name / 'recoveries', True)
        key = name + '/' + 'b' * 24
        self.assertEqual(app.history_entry(key), {name: self.sessions / name})
        self.assertEqual(app.resolve_recovery(key, app.history_entry(key)), app.resolve_recovery(key, app.snapshot_history()))
        self.assertEqual(app.history_entry('29991231-000000/' + 'b' * 24), {})
        self.assertEqual(app.history_entry('../x'), {})


class PageFiles(unittest.TestCase):
    def test_checked_once_and_when_index_html_is_served_not_on_a_poll(self):
        seen = []
        with tempfile.TemporaryDirectory() as td, patch.dict(pagecheck._last, {'at': 0.0, 'root': None, 'problems': [],
                                                                                'said': None}), \
                patch.object(pagecheck, 'check', side_effect=lambda d: seen.append(d) or ['app.js (missing)']), \
                patch.object(app, 'UI', Path(td)), patch.object(app, 'say_log'):
            for _ in range(3):
                self.assertEqual(app.public_state()['uiMissing'], ['app.js (missing)'])
            self.assertEqual(len(seen), 1, 'nothing had checked it yet')
            pagecheck.problems(app.UI, fresh=True)          # index.html served
            with patch.object(pagecheck, 'RECHECK', 0.0):
                app.public_state()
                app.public_state()
            self.assertEqual(len(seen), 2)


class SlowStateLine(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(app._STATE_SLOW, {'said': None}))

    def test_names_the_slowest_parts_once_a_minute(self):
        p = app._Parts()
        p.start -= 3
        p.took = [('waiting for LOCK', 0.4), ('keptSend (kept_send)', 2.5), ('savesHere (offline_backups)', 0.1)]
        line = p.report()
        self.assertTrue(line.startswith('slow answer: /api/state took 3.0 s; the slowest parts: keptSend (kept_send) 2.5 s, '
                                        'waiting for LOCK 0.4 s'), line)
        q = app._Parts()
        q.start -= 5
        self.assertIsNone(q.report(), 'once a minute at most')
        fast = app._Parts()
        app._STATE_SLOW['said'] = None
        self.assertIsNone(fast.report(), 'under STATE_SLOW')

    def test_public_state_prints_it(self):
        out = io.StringIO()
        with patch.object(app, 'STATE_SLOW', 0.0), patch('sys.stdout', out), \
                patch.dict(app.STATE, {'console': None, 'session': None, 'localEdit': False}):
            app.public_state()
            app.public_state()
        self.assertEqual(out.getvalue().count('slow answer: /api/state took'), 1, out.getvalue())
        self.assertIn('the slowest parts: ', out.getvalue())


class Page(unittest.TestCase):
    NEW = ('Save Garage is taking long to answer', 'Save Garage is taking long to answer. Wait a moment, then try again.',
           'It didn’t answer in time. It is usually still working: a slow or busy drive (an antivirus scan, a cloud-synced '
           'folder, many downloads) can hold it up. Nothing in your saves was changed.',
           'Wait a moment, then try again.', 'If it keeps happening, close Save Garage completely and start it again.')

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_a_timed_out_request_is_its_own_card_with_details(self):
        import test_problem_cards as pc
        out = pc.node("""const p = problemOf({code: 'slow_answer', detail: 'GET /api/state: TimeoutError: signal timed out'});
          console.log(JSON.stringify([p.code, p.title, p.why, p.steps, p.raw]));""")
        self.assertEqual(out[0], 'slow_answer')
        self.assertEqual(out[1], 'Save Garage is taking long to answer')
        self.assertEqual(out[2], self.NEW[2])
        self.assertEqual(out[3][:2], [self.NEW[3], self.NEW[4]])
        self.assertEqual(out[4], 'Error code: slow_answer\nGET /api/state: TimeoutError: signal timed out')

    def test_the_poll_says_so(self):
        poll = JS[JS.index('  async function poll() {'):JS.index('  // ------------------------------------------------------------ header and route')]
        self.assertIn("if (e?.code === 'slow_answer') slowSay(e);", poll)
        self.assertIn('if (S.slow) slowClear();', poll)
        self.assertIn("problemToast({code: 'slow_answer', detail: e.detail || ''});", poll)
        status = JS[JS.index('  function renderStatus() {'):JS.index('  function renderRoute() {')]
        self.assertIn('<b>Save Garage is taking long to answer</b>', status)
        self.assertIn("err?.name === 'TimeoutError' ? {code: 'slow_answer'} : {}", JS)
        self.assertNotIn('—', JS[JS.index('  const SLOW_WHY'):JS.index('  const SLOW_WHY') + 600])

    def test_every_new_line_is_in_all_14_languages(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for s in self.NEW:
                self.assertTrue(d.get(s), (code, s))
                self.assertNotIn('—', d[s], (code, s))
                if 'Save Garage' in s:
                    self.assertIn('Save Garage', d[s], (code, s))


if __name__ == '__main__':
    unittest.main()
