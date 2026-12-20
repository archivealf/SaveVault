# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch winstart-157; Discord, 10 Dec 2026, ttgem on Windows 11 with the 1.56.0 Windows app): the window
stayed on "Starting Save Garage" and gave up after 4 minutes, every time. The app's log said the engine was started on
port 51032 and nothing more: what the engine printed is in another file (engine.log), and nothing anywhere said which
step it was stuck at. The engine now says it itself:

- main.py arms a one-time stack dump (faulthandler): a start that hasn't opened its address after 45 s prints every
  thread's stack to stderr, which the desktop apps keep in engine.log. app.main() calls it off as soon as the server
  listens, and bootstrap.wait_and_exit() before it waits for an update's new version.
- GET /api/state and the page's own files answer at once. One that takes 10 s prints where it is waiting, and the
  stack of the thread holding LOCK when that is another one, once per request (slow_report).
- The page's start check (ui/boot-check.js) offers Open in browser in the Windows app too: tests/test_boot_check_157.py
  and tests/boot_check.test.mjs.

The Windows app's side (a card after 30 s when the engine listens but doesn't answer, or 90 s when it never opens its
address, with Open in your browser; the precise step in desktop.log) is in the outer repo, desktop/windows, tested on
Linux by desktop/windows/tests/run.sh and under Wine."""
import io
import os
import re
import socket
import subprocess
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'engine'
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
from test_page_version import get

MAIN = (ENGINE / 'main.py').read_text('utf-8')
APP = (ENGINE / 'app.py').read_text('utf-8')
BOOTSTRAP = (ENGINE / 'bootstrap.py').read_text('utf-8')


def run_py(code, env=None, timeout=60):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'SAVEGARAGE_'))}
    e.update(env or {})
    return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=timeout, env=e, cwd=str(ROOT))


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class StartDump(unittest.TestCase):
    def test_armed_before_the_update_step_and_called_off_once_listening(self):
        start = MAIN[MAIN.index("if __name__ == '__main__':"):]
        normal = start[start.index('else:'):]
        self.assertLess(normal.index('stack_dump_later()'), normal.index('import bootstrap'))
        self.assertNotIn('stack_dump_later', start[:start.index('else:')], 'not for --mod helpers')
        main = APP[APP.index('\ndef main():'):]
        bind = main.index('srv = ThreadingHTTPServer((BIND, PORT), H)')
        off = main.index('faulthandler.cancel_dump_traceback_later()')
        self.assertLess(bind, off)
        self.assertLess(off, main.index("print('Save Garage running: ' + url"))
        wait = BOOTSTRAP[BOOTSTRAP.index('def wait_and_exit(p):'):]
        self.assertLess(wait.index('cancel_dump_traceback_later()'), wait.index('p.wait()'))

    def test_a_start_that_hangs_says_where(self):
        out = run_py('import sys; sys.path.insert(0, %r)\n'
                     'import main, time\n'
                     'assert main.stack_dump_later(0.5)\n'
                     'def stuck_in_the_update_step():\n'
                     '    time.sleep(3)\n'
                     'stuck_in_the_update_step()\n' % str(ENGINE))
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertIn('Timeout (0:00:00.500000)!', out.stderr)
        self.assertIn('stuck_in_the_update_step', out.stderr)
        self.assertEqual(out.stderr.count('Timeout ('), 1, 'once, not every 45 s for ever')

    def test_no_dump_once_the_server_listens(self):
        # the real start: main's dump armed (1 s here), then app.main() opens its address and runs on past it
        port = free_port()
        code = ('import sys, threading, time, os; sys.path.insert(0, %r)\n'
                'import main\n'
                'main.stack_dump_later(1.5)\n'
                'import app\n'
                'threading.Thread(target=app.main, daemon=True).start()\n'
                'time.sleep(4)\n'
                'print("still running", flush=True)\n'
                'os._exit(0)\n' % str(ENGINE))
        import tempfile
        with tempfile.TemporaryDirectory() as home:
            out = run_py(code, env={'SAVEGARAGE_PORT': str(port), 'SAVEGARAGE_NO_BROWSER': '1', 'SAVEGARAGE_DESKTOP': '1',
                                    'HOME': home, 'XDG_DATA_HOME': home, 'LOCALAPPDATA': home,
                                    'SAVEGARAGE_UPDATE_SERVER': 'http://127.0.0.1:9'}, timeout=120)
        self.assertIn('Save Garage running: http://127.0.0.1:%d' % port, out.stdout, out.stderr[-3000:])
        self.assertIn('still running', out.stdout)
        self.assertNotIn('Timeout (', out.stderr, 'the dump was called off when the address opened')


class SlowAnswers(unittest.TestCase):
    def tearDown(self):
        with app._SLOW_GATE:
            app._SLOW.clear()

    def test_lock_owner(self):
        self.assertIsNone(app.lock_owner())
        with app.LOCK:
            self.assertEqual(app.lock_owner(), threading.get_ident())
        self.assertIsNone(app.lock_owner())

    def test_a_slow_answer_says_where_it_waits_and_who_holds_the_lock(self):
        held, release, waiting = threading.Event(), threading.Event(), threading.Event()

        def holding_the_lock_for_long():
            with app.LOCK:
                held.set()
                release.wait(10)

        def answering_state():
            with app.watch_slow('GET /api/state'):
                waiting.set()
                with app.LOCK:
                    pass

        holder = threading.Thread(target=holding_the_lock_for_long, name='settle-saves', daemon=True)
        holder.start()
        held.wait(5)
        asker = threading.Thread(target=answering_state, daemon=True)
        asker.start()
        waiting.wait(5)
        time.sleep(0.2)
        try:
            self.assertEqual(app.slow_report(limit=60), [], 'not before the limit')
            lines = app.slow_report(limit=0.1)
            text = '\n'.join(lines)
            self.assertRegex(lines[0], r'^slow answer: GET /api/state has taken \d+ s so far\. Where it is:$')
            self.assertIn('answering_state', text)
            self.assertIn('it waits for LOCK, held by settle-saves (%d):' % holder.ident, text)
            self.assertIn('holding_the_lock_for_long', text)
            self.assertEqual(app.slow_report(limit=0.1), [], 'each request once')
        finally:
            release.set()
            holder.join(5)
            asker.join(5)
        with app._SLOW_GATE:
            self.assertEqual(app._SLOW, {}, 'the request is no longer watched once it answered')

    def test_the_watch_prints_to_the_engine_output(self):
        release = threading.Event()
        old = app.SLOW_REQUEST
        app.SLOW_REQUEST = 0.2
        out = io.StringIO()

        def slow():
            with app.watch_slow('GET /app.js'):
                release.wait(10)

        t = threading.Thread(target=slow, daemon=True)
        try:
            with redirect_stdout(out):
                t.start()
                for _ in range(40):                         # the watch looks every 2 s
                    if 'slow answer' in out.getvalue():
                        break
                    time.sleep(0.25)
        finally:
            app.SLOW_REQUEST = old
            release.set()
            t.join(5)
        self.assertIn('slow answer: GET /app.js has taken', out.getvalue())

    def test_state_and_page_files_are_watched_and_let_go(self):
        seen = []
        real = app.watch_slow

        class spy(real):
            def __enter__(self):
                seen.append(self.what)
                return super().__enter__()

        app.watch_slow = spy
        try:
            self.assertEqual(get('/api/state')[0], 200)
            self.assertEqual(get('/boot-check.js?v=' + app.VERSION)[0], 200)
            get('/api/drafts?keys=')
        finally:
            app.watch_slow = real
        self.assertEqual(seen, ['GET /api/state', 'GET /boot-check.js'], 'the query (a token) is never in the name')
        with app._SLOW_GATE:
            self.assertEqual(app._SLOW, {})

    def test_nothing_on_the_page(self):
        # the report goes to the engine's output only: never log() (the page's job log)
        body = APP[APP.index('def slow_report('):APP.index('class watch_slow:')]
        self.assertNotRegex(body, r'\blog\(')
        self.assertFalse(re.search('\\u2014', APP[APP.index('# ---------------- slow answers'):APP.index('def already_running')]))


if __name__ == '__main__':
    unittest.main()
