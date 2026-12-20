# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""blackpage-157 (Discord, 12 Dec 2026, lilbsad, Windows app and browser after updating to 1.59.4): a black window with
only a serif "Skip to content" link at the top and a thin line under it, every start. That is ui/index.html with none of
its stylesheets applied and app.js not run: the default dark background (color-scheme: dark), the icon sprite's empty
300x150 box, the skip link, then the header's first picture as an empty 1600x900 box (the line is its top edge). The
start check's card was there too, unstyled, below both pictures, out of sight. Now:

- engine/pagecheck.py: when index.html's own scripts and stylesheets are missing, empty or can't be read, the engine
  serves a page in its place that names them and says how to fix it (styled inline, no script), in the browser's
  language; the app's log says the same, and /api/state carries uiMissing;
- engine/bootstrap.py: the first start of a newly installed version that reports uiMissing counts as a failed start, so
  the old version is put back (an install never stays with half its page);
- ui/boot-check.js covers the window with an inline-styled card when the stylesheets didn't load (tests/
  boot_check.test.mjs), with the same steps, translated in all 14 languages."""
import email.message
import io
import json
import os
import re
import socket
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app
import bootstrap
import pagecheck

UI = ROOT / 'ui'
INDEX = (UI / 'index.html').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}


def fake_ui(td, missing=(), empty=(), langs=('de', 'ar')):
    """A ui folder with the real index.html, a small file for each of its scripts and stylesheets except `missing`,
    and some of the real translations."""
    ui = Path(td) / 'ui'
    ui.mkdir()
    (ui / 'index.html').write_text(INDEX, 'utf-8')
    for name in pagecheck.asset_names(INDEX):
        if name in missing:
            continue
        p = ui / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'' if name in empty else b'/* x */')
    (ui / 'i18n').mkdir()
    for code in langs:
        (ui / 'i18n' / (code + '.json')).write_text(json.dumps(LANGS[code], ensure_ascii=False), 'utf-8')
    return ui


def get(path, accept_language=None):
    """A GET to the app's handler, without a server, from this computer: (status, headers, body)."""
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = 'GET %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if accept_language:
        h.headers['Accept-Language'] = accept_language
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    headers = dict(line.split(': ', 1) for line in lines[1:] if ': ' in line)
    return int(lines[0].split()[1]), headers, body


class Check(unittest.TestCase):
    def test_the_files_index_html_loads(self):
        names = pagecheck.asset_names(INDEX)
        for want in ('boot-check.js', 'colour-vision.js', 'tokens.css', 'styles.css', 'i18n.js', 'app.js', 'map3d/map3d.css'):
            self.assertIn(want, names)
        self.assertEqual(names[:2], ['tokens.css', 'styles.css'])
        self.assertFalse([n for n in names if ':' in n or n.startswith(('/', '.'))], names)
        self.assertEqual(len(names), len(set(names)))

    def test_the_real_ui_folder_is_complete(self):
        self.assertEqual(pagecheck.check(UI), [])

    def test_missing_empty_and_unreadable(self):
        with tempfile.TemporaryDirectory() as td:
            ui = fake_ui(td, missing=('styles.css', 'app.js'), empty=('tokens.css',))
            self.assertEqual(pagecheck.check(ui), ['tokens.css (empty)', 'styles.css (missing)', 'app.js (missing)'])
            real_open = open

            def held(path, *a, **kw):                   # an antivirus holding the file
                if str(path).endswith('boot-check.js'):
                    raise PermissionError(13, 'Permission denied')
                return real_open(path, *a, **kw)
            with mock.patch('builtins.open', held):
                self.assertIn('boot-check.js (unreadable: Permission denied)', pagecheck.check(ui))
            os.unlink(ui / 'index.html')
            self.assertEqual(pagecheck.check(ui), ['index.html (missing)'])

    def test_results_are_reused_briefly_and_logged_once(self):
        with tempfile.TemporaryDirectory() as td:
            ui = fake_ui(td, missing=('app.js',))
            said = []
            self.assertEqual(pagecheck.problems(ui, fresh=True, say=said.append), ['app.js (missing)'])
            self.assertEqual(pagecheck.problems(ui, fresh=True, say=said.append), ['app.js (missing)'])
            self.assertEqual(len(said), 1, said)
            self.assertIn('app.js (missing)', said[0])
            (ui / 'app.js').write_bytes(b'x')
            self.assertEqual(pagecheck.problems(ui), ['app.js (missing)'], 'within RECHECK: the last answer')
            self.assertEqual(pagecheck.problems(ui, fresh=True), [])


class Page(unittest.TestCase):
    def test_english_words_steps_and_links(self):
        html = pagecheck.page(['styles.css (missing)', 'app.js (missing)'])
        self.assertNotIn('<script', html.lower())
        self.assertNotIn('—', html)
        for s in (pagecheck.TITLE, pagecheck.LEAD, pagecheck.FIX) + pagecheck.STEPS:
            self.assertIn(s, html)
        self.assertIn('styles.css (missing), app.js (missing)', html)
        self.assertIn('href="https://savegarage.dev"', html)
        self.assertIn('href="https://github.com/NotHGM/save-garage/releases"', html)
        self.assertEqual(set(re.findall(r'href="(https?://[^"]+)"', html)),
                         {'https://savegarage.dev', 'https://github.com/NotHGM/save-garage/releases'})
        self.assertIn('href="/"', html)                                     # Reload, without a script
        self.assertIn('lang="en" dir="ltr"', html)

    def test_names_are_escaped(self):
        self.assertIn('&lt;b&gt;.js', pagecheck.page(['<b>.js (missing)']))

    def test_language_from_the_browser(self):
        with tempfile.TemporaryDirectory() as td:
            ui = fake_ui(td, langs=tuple(LANGS))
            for header, want in [('de-DE,de;q=0.9,en;q=0.8', 'de'), ('en-US,de;q=0.5', 'en'), ('pt-BR', 'pt-BR'),
                                 ('pt-PT,pt', 'pt-BR'), ('zh-TW', 'zh-TW'), ('zh-Hant-HK', 'zh-TW'), ('zh-CN', 'zh-CN'),
                                 ('zh', 'zh-CN'), ('ar-SA', 'ar'), ('sv-SE,fr;q=0.7', 'fr'), ('', 'en'), ('*', 'en'),
                                 ('xx', 'en')]:
                self.assertEqual(pagecheck.language(header, ui), want, header)
            de = pagecheck.page(['app.js (missing)'], 'de-DE', ui)
            self.assertIn(LANGS['de'][pagecheck.TITLE], de)
            self.assertIn(LANGS['de'][pagecheck.STEPS[1]], de)
            self.assertIn('lang="de"', de)
            self.assertIn('dir="rtl"', pagecheck.page(['app.js (missing)'], 'ar', ui))

    def test_every_word_is_translated_in_all_14_languages(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for s in (pagecheck.TITLE, pagecheck.LEAD, pagecheck.REASON, pagecheck.FIX, pagecheck.RELOAD) + pagecheck.STEPS:
                self.assertTrue(d.get(s), (code, s))
                self.assertNotIn('—', d[s], (code, s))
                if 'Save Garage' in s:
                    self.assertIn('Save Garage', d[s], (code, s))

    def test_the_card_and_the_page_say_the_same(self):
        boot = (UI / 'boot-check.js').read_text('utf-8')
        for s in (pagecheck.TITLE, pagecheck.LEAD, pagecheck.FIX) + pagecheck.STEPS:
            self.assertIn("'%s'" % s, boot)
        for u in (pagecheck.SITE, pagecheck.RELEASES):
            self.assertIn("'%s'" % u[0], boot)


class Served(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        pagecheck._last.update(at=0.0, root=None, problems=[], said=None)

    def tearDown(self):
        self.td.cleanup()
        pagecheck._last.update(at=0.0, root=None, problems=[], said=None)

    def test_a_complete_folder_serves_index_html(self):
        ui = fake_ui(self.td.name)
        with mock.patch.object(app, 'UI', ui):
            status, headers, body = get('/')
        self.assertEqual(status, 200)
        self.assertIn(b'<a class="skip" href="#main">', body)

    def test_missing_files_serve_the_page_that_says_so(self):
        ui = fake_ui(self.td.name, missing=('tokens.css', 'styles.css', 'boot-check.js', 'app.js'))
        out = io.StringIO()
        with mock.patch.object(app, 'UI', ui), mock.patch('sys.stdout', out):
            status, headers, body = get('/', accept_language='de-DE,de;q=0.9')
        self.assertEqual(status, 200)                    # 200: the Windows app's window shows it (WebHost.OnNavigated)
        html = body.decode('utf-8')
        self.assertNotIn('class="skip"', html)
        self.assertIn('tokens.css (missing), styles.css (missing), boot-check.js (missing), app.js (missing)', html)
        self.assertIn(LANGS['de'][pagecheck.TITLE], html)
        self.assertTrue(headers['Content-Type'].startswith('text/html'))
        self.assertEqual(headers['Cache-Control'], 'no-store')
        csp = headers['Content-Security-Policy']
        self.assertIn("default-src 'none'", csp)
        self.assertNotIn('script-src', csp)
        self.assertIn("the page's files are not all there: tokens.css (missing)", out.getvalue())
        # the other files are still served (a file that is there loads as before)
        with mock.patch.object(app, 'UI', ui):
            self.assertEqual(get('/i18n.js?v=' + app.VERSION)[0], 200)
            self.assertEqual(get('/app.js?v=' + app.VERSION)[0], 404)

    def test_state_carries_ui_missing(self):
        ui = fake_ui(self.td.name, missing=('app.js',))
        with mock.patch.object(app, 'UI', ui), mock.patch('sys.stdout', io.StringIO()):
            state = json.loads(get('/api/state')[2])
            self.assertEqual(state.get('uiMissing'), ['app.js (missing)'])
            (ui / 'app.js').write_bytes(b'x')
            get('/')                                     # index.html checks again at once
            self.assertNotIn('uiMissing', json.loads(get('/api/state')[2]))

    def test_an_unreadable_file_is_a_500_with_a_log_line_not_a_dropped_connection(self):
        ui = fake_ui(self.td.name)
        out = io.StringIO()
        real = Path.read_bytes

        def held(self_):
            if self_.name == 'styles.css':
                raise PermissionError(13, 'Permission denied')
            return real(self_)
        with mock.patch.object(app, 'UI', ui), mock.patch.object(Path, 'read_bytes', held), mock.patch('sys.stdout', out):
            status, _, body = get('/styles.css?v=' + app.VERSION)
        self.assertEqual(status, 500)
        self.assertEqual(json.loads(body)['error'], 'unreadable')
        self.assertIn('could not read the page file styles.css', out.getvalue())


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class UpdateTrial(unittest.TestCase):
    """The first start of a newly installed version: a server that answers with the new version but whose page files
    aren't all there is a failed start (bootstrap.trial), so _install puts the old version back."""

    def server(self, td, state):
        script = Path(td) / 'fake_engine.py'
        script.write_text(textwrap.dedent('''
            import http.server, json, os
            BODY = json.dumps(%r).encode()
            class H(http.server.BaseHTTPRequestHandler):
                def log_message(self, *a): pass
                def do_GET(self):
                    self.send_response(200); self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(BODY))); self.end_headers(); self.wfile.write(BODY)
            http.server.HTTPServer(('127.0.0.1', int(os.environ['SAVEGARAGE_PORT'])), H).serve_forever()
        ''' % (state,)), 'utf-8')
        return [sys.executable, str(script)]

    def run_trial(self, state):
        with tempfile.TemporaryDirectory() as td:
            port = _free_port()
            with mock.patch.dict(os.environ, {'SAVEGARAGE_PORT': str(port), 'SAVEGARAGE_HOST': '127.0.0.1'}):
                t0 = time.monotonic()
                child, why = bootstrap.trial(self.server(td, state), '1.59.5', timeout=20)
                try:
                    return child, why, port, time.monotonic() - t0
                finally:
                    if child is not None:
                        bootstrap.stop(child)

    def test_missing_page_files_fail_the_first_start(self):
        child, why, port, took = self.run_trial({'version': '1.59.5', 'uiMissing': ['styles.css (missing)', 'app.js (missing)']})
        self.assertIsNone(child)
        self.assertEqual(why, 'its page files are not all there (styles.css (missing), app.js (missing))')
        self.assertLess(took, 15)
        self.assertTrue(bootstrap.port_free('127.0.0.1', port), 'the new version was stopped')

    def test_a_complete_page_passes(self):
        child, why, _, _ = self.run_trial({'version': '1.59.5'})
        self.assertIsNone(why)
        self.assertIsNotNone(child)

    def test_probe_still_gives_the_version(self):
        with tempfile.TemporaryDirectory() as td:
            port = _free_port()
            with mock.patch.dict(os.environ, {'SAVEGARAGE_PORT': str(port)}):
                import subprocess
                p = subprocess.Popen(self.server(td, {'version': '1.59.5', 'uiMissing': ['x.js (missing)']}))
                try:
                    end = time.monotonic() + 10
                    got = None
                    while time.monotonic() < end and got is None:
                        got = bootstrap.probe('127.0.0.1', port)
                        time.sleep(0.1)
                    self.assertEqual(got, '1.59.5')
                    self.assertEqual(bootstrap.answer('127.0.0.1', port)['uiMissing'], ['x.js (missing)'])
                finally:
                    bootstrap.stop(p)

    def test_install_puts_the_old_version_back(self):
        # _install's own handling of a failed trial: undo, give up on that version, start the old one
        calls = []

        class Plan:
            def prepare(self, st): calls.append('prepare')
            def journal(self): return {'install': '/x'}
            def swap(self): calls.append('swap')
            def undo(self): calls.append('undo')
        with tempfile.TemporaryDirectory() as td:
            upd = Path(td)
            layout = mock.Mock(version='1.59.4', flavour='windows', install=Path(td))
            with mock.patch.object(bootstrap, 'plan_for', return_value=Plan()), \
                    mock.patch.object(bootstrap, 'trial', return_value=(None, 'its page files are not all there (app.js (missing))')), \
                    mock.patch.object(bootstrap, 'command', return_value=['x']), mock.patch('sys.stdout', io.StringIO()):
                bootstrap._install(layout, upd, {'version': '1.59.5', 'sha256': 'a'}, mock.Mock())
            self.assertEqual(calls, ['prepare', 'swap', 'undo'])
            log = (upd / 'update.log').read_text('utf-8')
            self.assertIn('1.59.5 given up: start_failed its page files are not all there (app.js (missing))', log)
            self.assertFalse((upd / 'journal.json').exists())


if __name__ == '__main__':
    unittest.main()
