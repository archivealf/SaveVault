# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Colour vision (ui/colour-vision.js, ui/colour-vision.css): an optional set of interface colours for protanopia,
deuteranopia or tritanopia, or high contrast, from the Colours button in the top bar.

- Default changes nothing: every rule that changes the page waits for a set to be chosen, and the page draws the same
  pixels with and without the two files;
- no filter over the page, and game colours (paint, liveries, clothing swatches, pictures, the 3D views) keep theirs;
- each set keeps ok, waiting and problem apart under the deficiency it is for (Machado 2009 simulation, CIEDE2000),
  and its colours reach WCAG 2.2 AA contrast on the night surfaces (3:1 for shapes, 4.5:1 for text). Automated checks
  like these are not a WCAG conformance claim: people with each deficiency still need to try it;
- status dots, stages, selected items, problem panels and the Teleport marker show shapes as well as colours;
- the choice applies at once, is kept across restarts, survives values that aren't a set, and Reset forgets it; a
  system that asks for more contrast gets High contrast until something is chosen;
- the dialog works with the keyboard and screen readers, on a phone and a desktop;
- its words are in every language the page offers.

The browser part runs tests/colourvision_browser.mjs in headless Chromium (Playwright for Node) against Save Garage's
own server and tests/fixtures/colourvision_fixture.html (synthetic stand-ins for game colours); it is skipped where
Node or Playwright isn't installed. Set SG_SHOTS to a folder to keep its screenshots."""
import functools
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from colourvision_math import ciede2000, contrast, hex_rgb, min_pair_distance, simulate  # noqa: E402

UI = ROOT / 'ui'
INDEX = (UI / 'index.html').read_text('utf-8')
CSS = (UI / 'colour-vision.css').read_text('utf-8')
JS = (UI / 'colour-vision.js').read_text('utf-8')
TOKENS = (UI / 'tokens.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}

SETS = ['default', 'protanopia', 'deuteranopia', 'tritanopia', 'high-contrast']
TARGET = {'protanopia': ['protanopia'], 'deuteranopia': ['deuteranopia'], 'tritanopia': ['tritanopia'],
          'high-contrast': ['protanopia', 'deuteranopia', 'tritanopia']}
NIGHT = ['#100f27', '#1a1734', '#252142', '#302b50']   # tokens.css: bg, surface-1, -2, -3
KINDS = ['normal', 'protanopia', 'deuteranopia', 'tritanopia']


def strip_comments(css):
    return re.sub(r'/\*.*?\*/', '', css, flags=re.S)


def block(css, selector):
    """The declarations of the first rule whose selector is exactly `selector`, as {property: value}."""
    m = re.search(re.escape(selector) + r'\s*\{([^}]*)\}', strip_comments(css))
    if not m:
        raise AssertionError('no rule for %s' % selector)
    return {k.strip(): v.strip() for k, v in re.findall(r'(--[\w-]+|[\w-]+)\s*:\s*([^;]+);', m.group(1))}


def palette(name):
    """A set's road-sign colours (fill and text), and what it changes elsewhere; Default from tokens.css."""
    base = block(TOKENS, ':root')
    if name != 'default':
        base = {**base, **block(CSS, ':root[data-cv="%s"]' % name)}
    return {'ok': base['--sg-sign-green'], 'wait': base['--sg-sign-yellow'], 'bad': base['--sg-sign-red'],
            'okt': base['--sg-sign-green-text'], 'waitt': base['--sg-sign-yellow-text'], 'badt': base['--sg-sign-red-text'],
            'focus': base['--sg-focus'], 'tokens': base}


def surfaces(name):
    if name != 'high-contrast':
        return NIGHT
    t = palette(name)['tokens']
    return [t['--sg-bg'], t['--sg-surface-1'], t['--sg-surface-2'], t['--sg-surface-3']]


def rules(css):
    """(media condition or '', selector, declarations) for every rule in css, one level of @media deep."""
    css = strip_comments(css)
    out, i = [], 0
    while i < len(css):
        j = css.find('{', i)
        if j < 0:
            break
        head = css[i:j].strip()
        if head.startswith('@media') or head.startswith('@supports'):
            depth, k = 1, j + 1
            while depth:
                depth += {'{': 1, '}': -1}.get(css[k], 0)
                k += 1
            for _, sel, decl in rules(css[j + 1:k - 1]):
                out.append((head, sel, decl))
            i = k
            continue
        k = css.find('}', j)
        out.append(('', head, css[j + 1:k]))
        i = k + 1
    return out


def split_selectors(sel):
    parts, depth, cur = [], 0, ''
    for ch in sel:
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(cur.strip())
            cur = ''
        else:
            cur += ch
    parts.append(cur.strip())
    return [p for p in parts if p]


# ====================================================================================================== the files
class Wiring(unittest.TestCase):
    def test_loaded_early_and_after_the_page_styles(self):
        scripts = re.findall(r'<script\b[^>]*\bsrc="([^"?]+\.js)"', INDEX)
        self.assertEqual(scripts[:2], ['boot-check.js', 'colour-vision.js'], scripts)   # boot-check.js stays first
        self.assertIn('<script src="colour-vision.js"></script>', INDEX)                # not deferred: before the first frame
        sheets = re.findall(r'<link rel="stylesheet" href="([^"?]+\.css)"', INDEX)
        self.assertEqual(sheets[sheets.index('styles.css') + 1], 'colour-vision.css', sheets)

    def test_the_button(self):
        m = re.search(r'<button[^>]*id="cv-pill"[^>]*>.*?</button>', INDEX)
        self.assertTrue(m)
        b = m.group(0)
        for want in ('type="button"', 'aria-haspopup="dialog"', 'class="mast-pill cv-pill"', '>Colours</span>', 'aria-hidden="true"'):
            self.assertIn(want, b)
        self.assertNotIn('data-act=', b)          # ui/app.js's click handler leaves it alone

    def test_the_sets_and_the_key(self):
        self.assertIn("var KEY = 'save-garage-colour-vision';", JS)
        self.assertIn("var SETS = ['default', 'protanopia', 'deuteranopia', 'tritanopia', 'high-contrast'];", JS)
        for s in SETS[1:]:
            self.assertIn(':root[data-cv="%s"]' % s, CSS)

    def test_old_webkit_safe(self):
        # the rules tests/test_boot_check_157.py holds every start script to, here too
        self.assertIsNone(re.search(r'\(\?<[=!]', JS))
        self.assertIsNone(re.search(r'\bstatic\s*\{', JS))
        self.assertNotRegex(JS, r'\?\?=|\|\|=|&&=')
        self.assertNotRegex(JS, r'\bon[a-z]+\s*=\s*["\']')     # no inline handlers (the page's CSP refuses them)
        self.assertNotIn('setAttribute(\'style\'', JS)            # nor style attributes: CSSOM only

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_parses(self):
        for f in ('colour-vision.js',):
            r = subprocess.run(['node', '--check', str(UI / f)], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)


class DefaultUnchanged(unittest.TestCase):
    """Nothing in colour-vision.css applies to the page until a set is chosen, except its own dialog and button and
    the shapes for Windows contrast themes."""
    OWN = re.compile(r'^(?:\.cv-[\w-]+|#cv-[\w-]+)')

    def test_every_rule_waits_for_a_set(self):
        seen = 0
        for media, sel, decl in rules(CSS):
            for s in split_selectors(sel):
                seen += 1
                if s.startswith(':root[data-cv'):
                    continue
                if s == ':root':                        # the shapes, as custom properties only: nothing is drawn by them
                    props = re.findall(r'(?:^|;)\s*([\w-]+)\s*:', decl)
                    self.assertTrue(props and all(p.startswith('--sg-cv-') for p in props), props)
                    continue
                if self.OWN.match(s):
                    continue
                if 'forced-colors: active' in media:     # Windows contrast themes: the status dots' shapes
                    self.assertRegex(s, r'^(?:\.dot|\.job|\.stages)', s)
                    continue
                self.fail('%s {%s} applies with Default (%s)' % (s, decl.strip()[:60], media or 'no media'))
        self.assertGreater(seen, 40)

    def test_no_filter_over_the_page(self):
        css = strip_comments(CSS)
        self.assertNotRegex(css, r'(?<![\w-])filter\s*:')
        self.assertNotRegex(css, r'mix-blend-mode|backdrop-filter')
        self.assertNotIn('filter', JS.replace('Content-Security-Policy', ''))

    def test_game_colours_are_out_of_reach(self):
        # the classes that draw colours from the game: paint and swatch chips, liveries, pictures, 3D views, maps
        game = re.compile(r'swatch|paint|livery|gg3|gp-|tattoo|hair|barber|w3e-|wd3|lm3|m3d|opv|viewer|canvas|\bimg\b|model|tpm-relief|tpm-stage')
        for media, sel, decl in rules(CSS):
            for s in split_selectors(sel):
                if s.startswith('.cv-swatch') or self.OWN.match(s):
                    continue
                self.assertIsNone(game.search(s), s)

    def test_only_the_three_signs_are_touched_in_the_sprite(self):
        self.assertIn("['i-sign-tested', 'rect', '--sg-sign-green'], ['i-sign-caution', 'rect', '--sg-sign-yellow'], ['i-sign-danger', 'path', '--sg-sign-red']", JS)
        night = block(TOKENS, ':root')
        # their Default tokens are the very colours the sprite draws, so Default looks the same
        for sym, token in (('i-sign-tested', '--sg-sign-green'), ('i-sign-caution', '--sg-sign-yellow'), ('i-sign-danger', '--sg-sign-red')):
            m = re.search(r'<symbol id="%s"[^>]*>.*?fill="(#[0-9a-f]{6})"' % sym, INDEX)
            self.assertEqual(m.group(1), night[token], sym)


# ====================================================================================================== the colours
class Palettes(unittest.TestCase):
    def test_default_is_the_problem(self):
        # why the sets exist: Default's ok and problem fall together for deuteranopia (and its text colours more so)
        p = palette('default')
        self.assertLess(min_pair_distance({k: p[k] for k in ('ok', 'wait', 'bad')}, 'deuteranopia')[0], 12)
        self.assertLess(min_pair_distance({k: p[k] for k in ('okt', 'waitt', 'badt')}, 'deuteranopia')[0], 6)

    def test_states_stay_apart_for_the_vision_each_set_is_for(self):
        default = palette('default')
        for name, kinds in TARGET.items():
            p = palette(name)
            for kind in ['normal'] + kinds:
                with self.subTest(set=name, kind=kind):
                    fill, pair = min_pair_distance({k: p[k] for k in ('ok', 'wait', 'bad')}, kind)
                    text, tpair = min_pair_distance({k: p[k] for k in ('okt', 'waitt', 'badt')}, kind)
                    self.assertGreaterEqual(fill, 20, pair)
                    self.assertGreaterEqual(text, 12, tpair)
                    if kind != 'normal':     # and better than Default for that vision
                        was = min_pair_distance({k: default[k] for k in ('ok', 'wait', 'bad')}, kind)[0]
                        self.assertGreater(fill, min(was, 30), kind)

    def test_contrast_wcag_aa(self):
        for name in SETS:
            p, surf = palette(name), surfaces(name)
            for k in ('ok', 'wait', 'bad'):          # shapes and dots: 1.4.11 non-text contrast
                for s in surf:
                    with self.subTest(set=name, colour=k, on=s):
                        self.assertGreaterEqual(contrast(p[k], s), 3.0)
            for k in ('okt', 'waitt', 'badt'):       # words in the sign colours: 1.4.3 at body size
                for s in surf:
                    with self.subTest(set=name, colour=k, on=s):
                        self.assertGreaterEqual(contrast(p[k], s), 4.5)

    def test_focus_ring_for_the_vision_each_set_is_for(self):
        # 2.4.7 / 1.4.11: the focus ring against every surface, as the set's own vision sees it
        for name, kinds in TARGET.items():
            p, surf = palette(name), surfaces(name)
            for kind in ['normal'] + kinds:
                for s in surf:
                    with self.subTest(set=name, kind=kind, on=s):
                        self.assertGreaterEqual(contrast(simulate(p['focus'], kind), simulate(s, kind)), 3.0)

    def test_high_contrast_text_and_lines(self):
        t, surf = palette('high-contrast')['tokens'], surfaces('high-contrast')
        for k in ('--sg-text-1', '--sg-text-2', '--sg-text-3', '--sg-text-accent'):
            for s in surf:
                self.assertGreaterEqual(contrast(t[k], s), 7.0, (k, s))          # AAA for text
        a = float(re.match(r'rgb\(255 255 255 / (\.\d+)\)', t['--sg-line-control']).group(1))
        for s in surf:                                                           # a control's edge, over each surface
            bg = hex_rgb(s)
            edge = tuple(a + (1 - a) * c for c in bg)
            self.assertGreaterEqual(contrast(edge, bg), 3.0, s)

    def test_the_dialog_previews_match_the_sets(self):
        for name in SETS:
            p = palette(name)
            for k in ('ok', 'wait', 'bad'):
                self.assertIn('.cv-swatch[data-set="%s"] i.%s { --c: %s; }' % (name, k, p[k]), CSS, (name, k))


# ====================================================================================================== the words
TEXTS = [
    'Colours', 'Close', 'Colour vision', 'Default', 'Protanopia', 'Deuteranopia', 'Tritanopia', 'High contrast', 'Reset to default',
    'Choose the colours that work best for your eyes. This changes only Save Garage’s own screens: game colours such as paint, liveries and clothing always look as they do in the game. Your choice is kept on this computer.',
    'The standard Save Garage colours.',
    'For red-blind or red-weak vision: blue, yellow and bright orange, with shapes.',
    'For green-blind or green-weak vision: light blue, pale yellow and dark orange, with shapes.',
    'For blue-blind or blue-weak vision: cyan, light yellow and rose red, with shapes.',
    'Darker backgrounds, lighter text, stronger outlines and a yellow focus ring, with shapes.',
    'Your system asks for more contrast, so High contrast is on. Choose another set to change it.',
    'Status lights also show a tick, a diamond or a cross in every set except Default, so they don’t rely on colour alone.',
]


class Words(unittest.TestCase):
    def test_every_text_is_in_the_page(self):
        js = JS.replace('\\u2019', '’')
        for t in TEXTS:
            self.assertTrue(t in js or t in INDEX, t)

    def test_every_text_is_translated(self):
        offered = set(re.findall(r"\['([a-zA-Z]{2}(?:-[A-Z]{2})?)', '", (UI / 'i18n.js').read_text('utf-8'))) - {'en'}
        self.assertEqual(sorted(LANGS), sorted(offered))           # every language the page offers, no more, no fewer
        for code, d in LANGS.items():
            for t in TEXTS:
                with self.subTest(lang=code, text=t[:30]):
                    self.assertTrue(d.get(t), 'missing')
                    self.assertNotIn('—', d[t])
                    self.assertEqual(re.findall(r'\{\d+\}', d[t]), re.findall(r'\{\d+\}', t))
                    if 'Save Garage' in t:
                        self.assertIn('Save Garage', d[t])         # the name stays as it is


# ====================================================================================================== in a browser
def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _playwright_node():
    if not shutil.which('node'):
        return False
    r = subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60, cwd=str(HERE))
    return r.returncode == 0


@unittest.skipUnless(_playwright_node(), 'node and Playwright for Node are not installed')
class InTheBrowser(unittest.TestCase):
    M = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        port = _free_port()
        env = {**os.environ, 'SAVEGARAGE_DATA': cls.tmp.name, 'SAVEGARAGE_NO_BROWSER': '1'}
        env.pop('SAVEGARAGE_DESKTOP', None)
        cls.app = subprocess.Popen([sys.executable, str(ROOT / 'engine' / 'main.py'), '--port', str(port)], cwd=str(ROOT), env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.static = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(_Quiet, directory=str(ROOT)))
        threading.Thread(target=cls.static.serve_forever, daemon=True).start()
        try:
            for _ in range(300):
                try:
                    socket.create_connection(('127.0.0.1', port), timeout=.2).close()
                    break
                except OSError:
                    time.sleep(.1)
            shots = os.environ.get('SG_SHOTS', '')
            r = subprocess.run(['node', str(HERE / 'colourvision_browser.mjs'), 'http://127.0.0.1:%d/' % port,
                                'http://127.0.0.1:%d/tests/fixtures/colourvision_fixture.html' % cls.static.server_address[1]] + ([shots] if shots else []),
                               capture_output=True, text=True, encoding='utf-8', timeout=600, cwd=str(HERE))
            if r.returncode != 0:
                raise AssertionError('colourvision_browser.mjs failed:\n' + r.stderr[-3000:])
            cls.M = json.loads(r.stdout)
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.static.shutdown()
        cls.app.terminate()
        try:
            cls.app.wait(10)
        except subprocess.TimeoutExpired:
            cls.app.kill()
        cls.tmp.cleanup()

    def test_default_appearance_unchanged(self):
        f = self.M['fresh']
        self.assertIsNone(f['attr'])
        self.assertIsNone(f['stored'])
        self.assertEqual(f['ok'], '#35c26d')
        self.assertTrue(self.M['fixture']['defaultIdentical'])           # same pixels with and without the files
        d = self.M['fixture']['sets']['default']
        self.assertEqual(d['dots'], ['none'] * 4)
        self.assertEqual(d['dotRadius'], '50%')
        self.assertEqual(d['selectedOutline'], 'none')

    def test_all_five_sets(self):
        want = {s: palette(s) for s in SETS}
        for s in SETS:
            got = self.M['sets'][s]
            with self.subTest(set=s):
                self.assertEqual(got['attr'], None if s == 'default' else s)
                self.assertEqual(got['pillSet'], s)
                self.assertEqual((got['ok'], got['wait'], got['bad']), (want[s]['ok'], want[s]['wait'], want[s]['bad']))
                px = self.M['fixture']['sets'][s]['px']                # what the browser drew
                for role in ('ok', 'wait', 'bad', 'focus'):
                    drawn = px['.cvx-block[data-role="%s"]' % role]
                    self.assertLessEqual(max(abs(a - round(b * 255)) for a, b in zip(drawn, hex_rgb(want[s][role]))), 2, role)

    def test_kept_across_restarts(self):
        for s in SETS:
            got = self.M['sets'][s]
            self.assertEqual(got['stored'], None if s == 'default' else s)   # Default chosen after a set: kept as Default
            self.assertEqual(got['afterReload'], None if s == 'default' else s)
        self.assertEqual(self.M['newTab'], 'high-contrast')
        self.assertEqual(self.M['otherTab'], 'tritanopia')

    def test_keyboard_and_screen_readers(self):
        k = self.M['keyboard']
        self.assertTrue(k['reachedPill'])
        o = k['open']
        self.assertTrue(o['modal'])
        self.assertEqual((o['labelledby'], o['title'], o['legend']), ('cv-title', 'Colours', 'Colour vision'))
        self.assertTrue(o['describedby'])
        self.assertEqual(o['focus'], 'default')                         # the keyboard starts on the set in use
        self.assertEqual([r['value'] for r in o['radios']], SETS)
        self.assertTrue(all(r['label'] and r['desc'] for r in o['radios']))
        self.assertEqual(o['status'], 'polite')
        self.assertEqual(k['afterArrow'], ['protanopia', 'protanopia'])  # an arrow key applies and keeps it at once
        self.assertEqual(k['announced'], 'Protanopia')
        self.assertEqual(k['tabOrder'], ['cv-reset', 'cv-close', 'radio:protanopia', 'cv-reset'])   # Tab stays in the dialog
        self.assertEqual(k['shiftTab'], 'cv-opt-protanopia')
        self.assertEqual(k['afterEscape'], {'open': False, 'focus': 'cv-pill'})
        self.assertEqual(k['afterReset'], {'attr': None, 'stored': None, 'checked': 'default'})

    def test_colour_independent_indicators(self):
        for s in SETS[1:]:
            st = self.M['fixture']['sets'][s]
            with self.subTest(set=s):
                self.assertNotIn('none', st['dots'])
                self.assertEqual(len(set(st['dots'][:3])), 3)            # ok, waiting and problem: three shapes
                self.assertEqual(len(set(st['jobs'])), 3)
                self.assertEqual(len(set(st['stages'])), 3)
                self.assertEqual(st['dots'][0], st['jobs'][1])           # the same tick for ok everywhere
                self.assertEqual(st['dots'][2], st['jobs'][2])
                self.assertEqual((st['selectedOutline'], st['unselectedOutline']), ('double', 'none'))
                self.assertEqual(st['dangerBorder'], 'double')
                self.assertNotEqual(st['pinCross'], 'none')
                # the dot by a character's name is that character's colour, not a status: left as it is
                self.assertEqual(st['charDot'], ['none', 'rgb(199, 151, 253)', '50%'])
        forced = self.M['forced']                                       # Windows contrast themes, any set
        self.assertNotIn('none', forced)
        self.assertEqual(len(set(forced)), 3)

    def test_simulated_vision_in_the_browser(self):
        # the drawn colours through the Machado matrix as an SVG filter (test only), then CIEDE2000 on the pixels
        def trio(px):
            return {r: tuple(v / 255 for v in px['.cvx-block[data-role="%s"]' % r]) for r in ('ok', 'wait', 'bad')}
        default = self.M['fixture']['sets']['default']['sim']
        for s, kinds in TARGET.items():
            sim = self.M['fixture']['sets'][s]['sim']
            for kind in kinds:
                with self.subTest(set=s, kind=kind):
                    d = min_pair_distance(trio(sim[kind]), 'normal')[0]
                    self.assertGreaterEqual(d, 20)
                    self.assertGreater(d, min(min_pair_distance(trio(default[kind]), 'normal')[0], 30))

    def test_game_colours_unchanged(self):
        self.assertEqual((self.M['fresh']['rootFilter'], self.M['fresh']['bodyFilter']), ('none', 'none'))
        want = {'#game [data-game="#b01e2e"]': '#b01e2e', '#game [data-game="#1e7a3c"]': '#1e7a3c', '#game [data-game="#f2c200"]': '#f2c200',
                '#game-img': '#2e7d32', '#game-canvas': '#c62828'}
        for s in SETS:
            st = self.M['fixture']['sets'][s]
            with self.subTest(set=s):
                self.assertEqual(st['gameBg'], ['rgb(176, 30, 46)', 'rgb(30, 122, 60)', 'rgb(242, 194, 0)'])
                self.assertEqual(set(st['filters']), {'none'})
                for sel, hx in want.items():
                    drawn = st['px'][sel]
                    self.assertLessEqual(max(abs(a - round(b * 255)) for a, b in zip(drawn, hex_rgb(hx))), 2, sel)

    def test_values_that_arent_a_set(self):
        self.assertEqual(len(self.M['invalid']), 9)
        for case in self.M['invalid']:
            self.assertIsNone(case['attr'], case['value'])
            self.assertIsNone(case['stored'], case['value'])           # removed, so it can't come back
        self.assertEqual(self.M['noStorage'], {'set': 'deuteranopia', 'attr': 'deuteranopia'})

    def test_system_asks_for_more_contrast(self):
        s = self.M['system']
        self.assertEqual(s['none'], 'high-contrast')
        self.assertTrue(s['note'])
        self.assertEqual(s['chosenDefault'], [None, False])           # choosing Default wins over the system
        self.assertEqual(s['afterReset'], 'high-contrast')           # Reset goes back to following it

    def test_repeated_switching(self):
        sw = self.M['switching']
        self.assertEqual(sw['last'], sw['want'])
        self.assertEqual(sw['attrs'], 1)
        self.assertLess(sw['p95'], 50)                                # ms for a switch and the style it causes
        self.assertEqual(self.M['dialogs']['opened'], [1] * 15)       # each click opens it, even right after Escape
        self.assertEqual(self.M['dialogs']['left'], 0)

    def test_phone_and_desktop(self):
        self.assertEqual(sorted(self.M['layout'], key=int), ['320', '360', '390', '768', '1280', '1920'])
        for w, l in self.M['layout'].items():
            with self.subTest(width=w):
                self.assertTrue(l['mast']['visible'] and l['mast']['inView'])
                self.assertEqual(l['mast']['overlaps'], [])
                self.assertGreaterEqual(min(l['mast']['size']), 24)  # 2.5.8 target size
                self.assertTrue(l['dlg']['fits'])
                self.assertTrue(l['dlg']['noSideScroll'])
                self.assertTrue(l['dlg']['closeReachable'])
                self.assertFalse(l['dlg']['pageSideScroll'])

    def test_no_errors(self):
        self.assertEqual(self.M['errors'], [])


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


if __name__ == '__main__':
    unittest.main()
