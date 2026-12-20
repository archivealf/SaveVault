# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch macblank-157; Discord, 10 Dec 2026, 3 users of the 1.56.0 Mac app): the window opened, but its middle
was empty, with no Connect step. ui/app.js and ui/i18n.js each held a regular expression with lookbehind ((?<= and
(?<!), which Safari and WKWebView before WebKit 16.4 (macOS 11 and 12 without the Safari updates) refuse at parse
time, so neither file ran and only index.html's header and footer showed. Now:

- no script the page loads at start has lookbehind, nor the other syntax WebKit 14 lacks;
- ui/boot-check.js runs first: stand-ins for .at(), Object.hasOwn, AbortSignal.timeout and structuredClone, and a
  watchdog that fills an empty page with the reason, Open in browser (the Mac app) and Reload;
- its words are translated in all 14 languages.

The stand-ins and the watchdog themselves are checked under Node (tests/boot_check.test.mjs, run from here)."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
from test_page_version import get

UI = ROOT / 'ui'
INDEX = (UI / 'index.html').read_text('utf-8')
BOOT = (UI / 'boot-check.js').read_text('utf-8')
APP_JS = (UI / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}
# the scripts index.html loads (not the 3D views and the map, which are imported when they open)
START_SCRIPTS = re.findall(r'<script\b[^>]*\bsrc="([^"?]+\.js)"', INDEX)


def code_only(js):
    """js without its comments and the text of its strings (rough, but enough for these files)."""
    js = re.sub(r"'(?:\\.|[^'\\\n])*'", "''", js)
    js = re.sub(r'"(?:\\.|[^"\\\n])*"', '""', js)
    js = re.sub(r'/\*.*?\*/', '', js, flags=re.S)
    return re.sub(r'(^|[^:\\])//[^\n]*', r'\1', js)


class StartScripts(unittest.TestCase):
    def test_boot_check_loads_first_and_is_not_deferred(self):
        self.assertEqual(START_SCRIPTS[0], 'boot-check.js', START_SCRIPTS)
        self.assertIn('<script src="boot-check.js"></script>', INDEX)       # runs before the others are even read
        self.assertIn('app.js', START_SCRIPTS)
        self.assertIn('i18n.js', START_SCRIPTS)

    def test_no_start_script_has_lookbehind(self):
        for name in START_SCRIPTS:
            src = (UI / name).read_text('utf-8')
            if name == 'boot-check.js':                 # its own probe, in a string inside try: the one allowed
                src = src.replace("new RegExp('(?<=a)b')", '')
            self.assertIsNone(re.search(r'\(\?<[=!]', src), name)

    def test_no_start_script_has_class_static_blocks(self):
        # the other syntax WebKit added late (16.4) that a page script could pick up without anyone noticing
        for name in START_SCRIPTS:
            self.assertIsNone(re.search(r'\bstatic\s*\{', code_only((UI / name).read_text('utf-8'))), name)

    def test_boot_check_is_old_javascript(self):
        src = code_only(BOOT)
        for what, pattern in [('arrow', r'=>'), ('const/let', r'\b(?:const|let)\s'), ('optional chaining', r'\?\.'),
                              ('??', r'\?\?'), ('template literal', r'`'), ('class', r'\bclass\s'), ('spread', r'\.\.\.')]:
            self.assertIsNone(re.search(pattern, src), what)

    def test_app_js_reports_to_the_watchdog(self):
        top = APP_JS[:APP_JS.index('const $ = ')]
        self.assertIn('window.SGBoot?.start();', top)    # the first thing it does
        poll = APP_JS[APP_JS.index('async function poll()'):]
        poll = poll[:poll.index('finally')]
        self.assertIn('window.SGBoot?.problem(e);', poll)  # a drawing that throws on every poll leaves the page empty

    def test_served_with_the_version_and_under_the_same_policy(self):
        status, headers, body = get('/')
        self.assertEqual(status, 200)
        html = body.decode('utf-8')
        self.assertIn('<script src="boot-check.js?v=%s"></script>' % app.VERSION, html)
        csp = headers['Content-Security-Policy']
        script_src = re.search(r"script-src ([^;]+)", csp).group(1)
        self.assertNotIn('unsafe-inline', script_src)    # boot-check.js is a file: no inline script needed
        status, headers, body = get('/boot-check.js?v=' + app.VERSION)
        self.assertEqual(status, 200)
        self.assertTrue(headers['Content-Type'].startswith('text/javascript'), headers)
        self.assertNotRegex(BOOT, r'\bon[a-z]+\s*=\s*["\']')  # no inline handlers (the page's CSP refuses them)


class CardWords(unittest.TestCase):
    def test_every_card_text_is_translated(self):
        card = BOOT[BOOT.index('  function card(kind)'):BOOT.index('  // what the card should say now')]
        card = re.sub(r'//[^\n]*', '', card)            # its comments
        texts = [t for t in re.findall(r"'([^'\n]*)'", card) if re.search(r'[A-Z][a-z]', t) and not t.startswith(('sg-app:', 'data-'))]
        self.assertGreaterEqual(len(texts), 11, texts)
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for t in texts:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('\u2014', d[t], (code, t))
        for t in texts:
            self.assertNotIn('\u2014', t)

    def test_the_mac_hint_names_the_apps_own_menu(self):
        # desktop/macos AppDelegate: View > Open in Browser, Shift-Command-O; sg-app://browser opens it signed in
        self.assertIn('View, then Open in Browser (Shift-Command-O)', BOOT)
        self.assertIn("'sg-app://browser'", BOOT)

    def test_the_windows_hint_names_the_tray_menu(self):
        # winstart-157: desktop/windows MainForm.TrayMenu has "Open in your browser"; WebHost catches sg-app://browser
        # in a window whose user agent ends with SaveGarage/<version>
        self.assertIn('right-click the Save Garage icon by the clock and choose Open in your browser', BOOT)
        self.assertIn('function inWinApp()', BOOT)


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class UnderNode(unittest.TestCase):
    def test_node_suite(self):
        out = subprocess.run(['node', '--test', str(ROOT / 'tests' / 'boot_check.test.mjs')],
                             capture_output=True, text=True, encoding='utf-8', timeout=300)
        self.assertEqual(out.returncode, 0, out.stdout[-4000:] + out.stderr[-2000:])

    def test_start_scripts_parse(self):
        for name in START_SCRIPTS:
            out = subprocess.run(['node', '--check', str(UI / name)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
            self.assertEqual(out.returncode, 0, (name, out.stderr))


if __name__ == '__main__':
    unittest.main()
