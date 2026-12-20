# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Display settings (ui/appearance.js, ui/appearance.css): an optional Light or System theme and a larger text size
(125% to 200%), from the Display button in the top bar.

- Default changes nothing: Dark and 100% are what the page always was, every rule waits for a choice, and the page
  draws the same pixels with and without the two files;
- the theme is set before the first frame (no flash of the wrong one), System follows the computer's setting while the
  page is open, and both choices are kept across restarts, survive values that aren't a choice, and Reset forgets them;
- no filter, transform or zoom over the page: game colours (paint, liveries, clothing swatches, pictures, the 3D views)
  keep theirs, and the places drawn over the game's art keep the night colours they were made for;
- Light's words and shapes reach WCAG 2.2 AA contrast on its surfaces (4.5:1 for text, 3:1 for shapes and the focus
  ring), and the colour-vision sets keep their states apart on light too. Automated checks like these are not a WCAG
  conformance claim: people who use these settings still need to try them;
- larger text grows the buttons and fields with it, wraps rather than clips, and keeps every screen inside the window
  without side scrolling, on a phone and a desktop, in every language the page offers (right to left included);
- the dialog works with the keyboard and screen readers, and its words are in every language the page offers.

The browser part runs tests/appearance_browser.mjs in headless Chromium (Playwright for Node) against Save Garage's own
server and tests/fixtures/appearance_fixture.html (synthetic stand-ins for game colours); it is skipped where Node or
Playwright isn't installed. Set SG_SHOTS to a folder to keep its screenshots."""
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
from colourvision_math import contrast, hex_rgb, min_pair_distance, simulate  # noqa: E402

UI = ROOT / 'ui'
INDEX = (UI / 'index.html').read_text('utf-8')
CSS = (UI / 'appearance.css').read_text('utf-8')
JS = (UI / 'appearance.js').read_text('utf-8')
TOKENS = (UI / 'tokens.css').read_text('utf-8')
CV_CSS = (UI / 'colour-vision.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}

THEMES = ['dark', 'light', 'system']
SIZES = ['100', '125', '150', '175', '200']
CV_SETS = ['protanopia', 'deuteranopia', 'tritanopia', 'high-contrast']
TARGET = {'protanopia': ['protanopia'], 'deuteranopia': ['deuteranopia'], 'tritanopia': ['tritanopia'],
          'high-contrast': ['protanopia', 'deuteranopia', 'tritanopia']}
LIGHT = ':root[data-theme="light"]'
ISLAND = re.compile(r'^:root\[data-theme="light"\](\[data-cv="([\w-]+)"\])? :is\(')


def strip_comments(css):
    return re.sub(r'/\*.*?\*/', '', css, flags=re.S)


def decls(text):
    return {k.strip(): v.strip() for k, v in re.findall(r'(--[\w-]+|[\w-]+)\s*:\s*([^;]+);', text)}


def rules(css):
    """(media condition or '', selector, declarations) for every rule in css, one level of @media deep."""
    css = strip_comments(css)
    out, i = [], 0
    while i < len(css):
        j = css.find('{', i)
        if j < 0:
            break
        head = ' '.join(css[i:j].split())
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


def block(css, selector):
    """The declarations of the rule whose selector is exactly `selector`, as {property: value}."""
    for media, sel, decl in rules(css):
        if not media and sel == selector:
            return decls(decl)
    raise AssertionError('no rule for %s' % selector)


def islands(cv=None):
    """The declarations given to the places that stay night on Light (with a colour-vision set, or without)."""
    for media, sel, decl in rules(CSS):
        m = ISLAND.match(sel)
        if m and not media and m.group(2) == cv:
            return sel, decls(decl)
    raise AssertionError('no night places for %s' % cv)


NIGHT = block(TOKENS, ':root')
LIGHT_T = {**NIGHT, **block(CSS, LIGHT)}
STYLES = (UI / 'styles.css').read_text('utf-8')


def value(tokens, k):
    """A token's value with var() references followed (tokens.css names its roles after its primitives)."""
    v = tokens[k]
    while True:
        m = re.fullmatch(r'var\((--[\w-]+)\)', v)
        if not m:
            return ' '.join(v.split())
        v = tokens[m.group(1)]


def light_palette(cv=None):
    t = dict(LIGHT_T)
    if cv:
        t.update(block(CSS, '%s[data-cv="%s"]' % (LIGHT, cv)))
    return {k: value(t, k) for k in t}


def light_surfaces(t):
    return [t['--sg-bg'], t['--sg-surface-1'], t['--sg-surface-2'], t['--sg-surface-3'], t['--sg-surface-sunken']]


def over(rgba, bg):
    """An `rgb(r g b / a)` line colour drawn over a solid background, as the eye sees the result."""
    m = re.match(r'rgb\((\d+) (\d+) (\d+) / (\.\d+|[01])\)', rgba)
    c, a, b = [int(x) / 255 for x in m.groups()[:3]], float(m.group(4)), hex_rgb(bg)
    return tuple(a * c[i] + (1 - a) * b[i] for i in range(3))


# ====================================================================================================== the files
class Wiring(unittest.TestCase):
    def test_loaded_early_and_after_the_colour_settings(self):
        scripts = re.findall(r'<script\b[^>]*\bsrc="([^"?]+\.js)"', INDEX)
        self.assertEqual(scripts[:3], ['boot-check.js', 'colour-vision.js', 'appearance.js'], scripts)
        self.assertIn('<script src="appearance.js"></script>', INDEX)          # not deferred: before the first frame
        sheets = re.findall(r'<link rel="stylesheet" href="([^"?]+\.css)"', INDEX)
        # after colour-vision.css, so Light can give each colour-vision set its light colours
        self.assertEqual(sheets[sheets.index('colour-vision.css') + 1], 'appearance.css', sheets)

    def test_one_button_next_to_colours(self):
        m = re.search(r'<button[^>]*id="ap-pill"[^>]*>.*?</button>', INDEX, flags=re.S)
        self.assertTrue(m)
        b = m.group(0)
        for want in ('type="button"', 'aria-haspopup="dialog"', 'class="mast-pill ap-pill"', '>Display</span>', 'aria-hidden="true"', '#i-sun-moon'):
            self.assertIn(want, b)
        self.assertNotIn('data-act=', b)                       # ui/app.js's click handler leaves it alone
        self.assertLess(INDEX.index('id="cv-pill"'), INDEX.index('id="ap-pill"'))
        self.assertEqual(INDEX.count('<symbol id="i-sun-moon"'), 1)

    def test_the_choices_and_the_keys(self):
        self.assertIn("var THEME_KEY = 'save-garage-theme';", JS)
        self.assertIn("var SIZE_KEY = 'save-garage-text-size';", JS)
        self.assertIn("var THEMES = ['dark', 'light', 'system'];", JS)
        self.assertIn("var SIZES = ['100', '125', '150', '175', '200'];", JS)
        for s in SIZES[1:]:
            self.assertIn(':root[data-text-size="%s"]' % s, CSS)
        self.assertNotIn('[data-text-size="100"]', CSS)          # 100% is no attribute at all
        self.assertNotIn('[data-theme="dark"]', CSS)             # nor is Dark

    def test_the_browser_bar_colours_are_the_page_colours(self):
        self.assertIn("'dark': {scheme: 'dark', color: '%s'}" % value(NIGHT, '--sg-bg'), JS)
        self.assertIn("'light': {scheme: 'light', color: '%s'}" % value(LIGHT_T, '--sg-bg'), JS)

    def test_old_webkit_safe(self):
        # the rules tests/test_boot_check_157.py holds every start script to, here too
        JS = re.sub(r'^\s*//[^\n]*|  //[^\n]*', '', globals()['JS'], flags=re.M)     # without the comments
        self.assertIsNone(re.search(r'\(\?<[=!]', JS))
        self.assertIsNone(re.search(r'\bstatic\s*\{', JS))
        self.assertNotRegex(JS, r'\?\?=|\|\|=|&&=|\?\.|\?\?')
        self.assertNotRegex(JS, r'(?<![\w.])(let|const|class)\s')     # ES5, like the other start scripts' early paths
        self.assertNotRegex(JS, r'=>')
        self.assertNotRegex(JS, r'\bon[a-z]+\s*=\s*["\']')     # no inline handlers (the page's CSP refuses them)
        self.assertNotIn('setAttribute(\'style\'', JS)            # nor style attributes: CSSOM only
        # the dialog is built from this file's own fixed words (ui/colour-vision.js does the same); names go through esc()
        self.assertIn('esc(THEME_NAMES[v])', JS)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_parses(self):
        for f in (UI / 'appearance.js', HERE / 'appearance_browser.mjs'):
            r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)


class DefaultUnchanged(unittest.TestCase):
    """Nothing in appearance.css applies to the page until Light or a larger size is chosen, except its own dialog and
    button."""
    OWN = re.compile(r'^(?:\.ap-[\w-]+|#ap-[\w-]+)')
    CHOSEN = re.compile(r'^:root(?:\[data-theme="light"\]|\[data-text-size(?:="\d+")?\]|:is\(\[data-text-size="\d+"\](?:, \[data-text-size="\d+"\])*\))')

    def test_every_rule_waits_for_a_choice(self):
        seen = 0
        for media, sel, decl in rules(CSS):
            for s in split_selectors(sel):
                seen += 1
                if self.CHOSEN.match(s) or self.OWN.match(s):
                    continue
                self.fail('%s {%s} applies with Dark at 100%% (%s)' % (s, decl.strip()[:60], media or 'no media'))
        self.assertGreater(seen, 60)

    def test_no_filter_transform_or_zoom_over_the_page(self):
        css = strip_comments(CSS)
        self.assertNotRegex(css, r'(?<![\w-])(filter|transform|zoom|scale)\s*:')
        self.assertNotRegex(css, r'mix-blend-mode|backdrop-filter|-webkit-text-size-adjust')
        js = re.sub(r'//[^\n]*|/\*.*?\*/', '', JS, flags=re.S)
        self.assertNotRegex(js, r'filter|zoom|transform')

    def test_text_size_is_the_root_size(self):
        # each size multiplies tokens.css's own root size (one rem), so everything sized in rem grows together
        root = re.search(r'^html \{\s*font-size: ([^;]+);', STYLES, flags=re.M).group(1)     # styles.css's own
        for s in SIZES[1:]:
            d = block(CSS, ':root[data-text-size="%s"]' % s)
            m = re.fullmatch(r'calc\((.+) \* ([\d.]+)\)', d['font-size'])
            self.assertTrue(m, d['font-size'])
            self.assertEqual(float(m.group(2)), int(s) / 100)
            self.assertEqual(m.group(1), root)

    def test_game_colours_are_out_of_reach(self):
        # the classes that draw colours from the game: paint and swatch chips, liveries, pictures, 3D views, maps. The
        # only rules that reach them are the night places on Light, and those set tokens only (the page's own words
        # and buttons over the art), never a colour, filter or picture of the game.
        game = re.compile(r'swatch|paint|livery|gg3|gp-|tattoo|hair|barber|w3e-|wd3|lm3|m3d|opv|viewer|canvas|\bimg\b|model|tpm-relief|tpm-stage')
        for media, sel, decl in rules(CSS):
            for s in split_selectors(sel):
                if s.startswith(LIGHT + ' .cv-swatch') or self.OWN.match(s) or not game.search(s):
                    continue
                with self.subTest(selector=s[:80]):
                    self.assertTrue(ISLAND.match(s), s)
                    props = [k for k in decls(decl) if k != 'color-scheme']
                    self.assertTrue(props and all(p.startswith('--sg-') for p in props), props)


# ====================================================================================================== the colours
class LightColours(unittest.TestCase):
    def test_words_on_every_surface(self):
        t = light_palette()
        for k in ('--sg-text-1', '--sg-text-2', '--sg-text-3', '--sg-text-accent', '--sg-text-projected',
                  '--sg-sign-green-text', '--sg-sign-yellow-text', '--sg-sign-red-text',
                  '--sg-shell', '--sg-haze', '--sg-smoke', '--sg-flamingo', '--sg-sun-gold', '--sg-orchid', '--sg-lagoon', '--sg-cash'):
            for s in light_surfaces(t):
                with self.subTest(colour=k, on=s):
                    self.assertGreaterEqual(contrast(t[k], s), 4.5)     # 1.4.3 at body size

    def test_shapes_focus_and_control_edges(self):
        t = light_palette()
        for k in ('--sg-sign-green', '--sg-sign-yellow', '--sg-sign-red', '--sg-focus'):
            for s in light_surfaces(t):
                with self.subTest(colour=k, on=s):
                    self.assertGreaterEqual(contrast(t[k], s), 3.0)     # 1.4.11 and 2.4.7
        for s in light_surfaces(t):                                     # a field's or button's edge
            with self.subTest(edge='--sg-line-control', on=s):
                self.assertGreaterEqual(contrast(over(t['--sg-line-control'], s), hex_rgb(s)), 3.0)

    def test_the_brand_is_kept(self):
        # pink and orange stay: the accent is the night magenta darkened to read on light, the solid accent its coral
        t = light_palette()
        r, g, b = hex_rgb(t['--sg-accent'] if '--sg-accent' in t else t['--sg-text-accent'])
        self.assertGreater(r, g + .4)
        self.assertGreater(r, b + .2)
        self.assertEqual(t['--sg-vice-magenta'], NIGHT['--sg-vice-magenta'])
        self.assertEqual(t['--sg-tangerine'], NIGHT['--sg-tangerine'])

    def test_light_is_light(self):
        t = light_palette()
        for s in light_surfaces(t):
            self.assertGreater(contrast(s, '#000000'), 15, s)          # off-white and white
        self.assertNotEqual(t['--sg-bg'].lower(), '#ffffff')           # the page off-white, cards white on it
        self.assertEqual(t['--sg-surface-1'].lower(), '#ffffff')


class LightWithColourVision(unittest.TestCase):
    def test_states_stay_apart_for_the_vision_each_set_is_for(self):
        for name, kinds in TARGET.items():
            t = light_palette(name)
            fills = {'ok': t['--sg-sign-green'], 'wait': t['--sg-sign-yellow'], 'bad': t['--sg-sign-red']}
            texts = {'ok': t['--sg-sign-green-text'], 'wait': t['--sg-sign-yellow-text'], 'bad': t['--sg-sign-red-text']}
            for kind in ['normal'] + kinds:
                with self.subTest(set=name, kind=kind):
                    fill, pair = min_pair_distance(fills, kind)
                    text, tpair = min_pair_distance(texts, kind)
                    self.assertGreaterEqual(fill, 20, pair)
                    self.assertGreaterEqual(text, 12, tpair)

    def test_contrast_on_light(self):
        for name, kinds in TARGET.items():
            t = light_palette(name)
            for s in light_surfaces(t):
                for k in ('--sg-sign-green', '--sg-sign-yellow', '--sg-sign-red'):
                    with self.subTest(set=name, colour=k, on=s):
                        self.assertGreaterEqual(contrast(t[k], s), 3.0)
                for k in ('--sg-sign-green-text', '--sg-sign-yellow-text', '--sg-sign-red-text', '--sg-text-accent', '--sg-text-3'):
                    with self.subTest(set=name, colour=k, on=s):
                        self.assertGreaterEqual(contrast(t[k], s), 4.5)
                for kind in ['normal'] + kinds:
                    with self.subTest(set=name, focus=kind, on=s):
                        self.assertGreaterEqual(contrast(simulate(t['--sg-focus'], kind), simulate(s, kind)), 3.0)

    def test_high_contrast_on_light(self):
        t = light_palette('high-contrast')
        for k in ('--sg-text-1', '--sg-text-2', '--sg-text-3', '--sg-text-accent'):
            for s in light_surfaces(t):
                self.assertGreaterEqual(contrast(t[k], s), 7.0, (k, s))          # AAA for text, as on night
        for s in light_surfaces(t):
            self.assertGreaterEqual(contrast(over(t['--sg-line-control'], s), hex_rgb(s)), 4.5, s)

    def test_the_dialog_previews_match(self):
        for name in ['default'] + CV_SETS:
            t = light_palette(None if name == 'default' else name)
            for k, token in (('ok', '--sg-sign-green'), ('wait', '--sg-sign-yellow'), ('bad', '--sg-sign-red')):
                self.assertIn('%s .cv-swatch[data-set="%s"] i.%s { --c: %s; }' % (LIGHT, name, k, t[token]), CSS, (name, k))

    def test_every_set_has_light_colours(self):
        for name in CV_SETS:
            self.assertIn(':root[data-cv="%s"]' % name, CV_CSS)
            block(CSS, '%s[data-cv="%s"]' % (LIGHT, name))


class NightPlaces(unittest.TestCase):
    """The top bar, the BuckMe card and what is drawn over the game's art and on the 3D stages keep the night colours on
    Light: the same values as tokens.css (and colour-vision.css with a set), so they look exactly as on Dark."""

    def test_night_values(self):
        sel, d = islands()
        for k, v in d.items():
            if k == 'color-scheme':
                self.assertEqual(v, 'dark')
            elif k not in NIGHT:                        # named by styles.css only, with a night fallback there
                self.assertIn('var(%s, ' % k, STYLES, k)
            elif v.startswith('var('):
                self.assertEqual(v, NIGHT[k], k)        # the derived roles, named again so they resolve here
            else:
                self.assertEqual(' '.join(v.split()), value(NIGHT, k), k)

    def test_every_light_token_is_given_back(self):
        # each colour Light changes on the page is set back to night in these places (except the page-only ones)
        page_only = {'color-scheme', '--sg-scrim-floor', '--sg-accent', '--sg-on-accent'}
        _, d = islands()
        for k in block(CSS, LIGHT):
            if k not in page_only and k in NIGHT:
                self.assertIn(k, d, k)
        for k in ('--sg-ok', '--sg-wait', '--sg-bad', '--sg-input-border', '--sg-input-border-focus', '--sg-tube-lucia', '--sg-tube-jason'):
            self.assertIn(k, d, k)

    def test_with_a_colour_vision_set(self):
        sel0, _ = islands()
        places = sel0[sel0.index(':is('):]
        for name in CV_SETS:
            sel, d = islands(name)
            self.assertEqual(sel[sel.index(':is('):], places, name)          # the same places
            cv = block(CV_CSS, ':root[data-cv="%s"]' % name)
            for k, v in d.items():
                if k == '--sg-cv-select' and name != 'high-contrast':
                    continue
                with self.subTest(set=name, token=k):
                    self.assertEqual(v, cv[k])
            for k in ('--sg-sign-green', '--sg-sign-yellow', '--sg-sign-red'):
                self.assertIn(k, d, (name, k))


class LargerText(unittest.TestCase):
    def test_every_layout_rule_waits_for_a_size(self):
        # the rules that change layout (not colour) apply only with a size chosen
        for media, sel, decl in rules(CSS):
            props = set(decls(decl))
            if props & {'white-space', 'flex-wrap', 'grid-template-columns', 'overflow-wrap', 'position', 'inset', 'max-width', 'flex'}:
                for s in split_selectors(sel):
                    if DefaultUnchanged.OWN.match(s):
                        continue
                    self.assertRegex(s, r'^:root(\[data-text-size|:is\(\[data-text-size)', s)


    def test_phone_dialog_keeps_the_descriptions_wide(self):
        # regression: on a phone the Colours dialog's options go to two columns, and the theme preview took the second
        # row's first cell, squeezing each description to a word a line at 200% (Arabic most of all)
        phone = [(sel, decls(d)) for media, sel, d in rules(CSS) if media == '@media (max-width: 600px)']
        self.assertIn(('.ap-opt .ap-preview', {'grid-column': '2', 'justify-self': 'start'}), phone)
        self.assertIn((':root[data-text-size] .ap-opt .cv-opt-desc', {'grid-column': '1 / -1'}), phone)
        self.assertIn('.cv-opt { grid-template-columns: auto 1fr; }', CV_CSS)      # what it follows

# ====================================================================================================== the words
TEXTS = [
    'Display', 'Theme', 'Dark', 'Light', 'System', 'Text size', 'Default', 'Reset to default', 'Close',
    'Choose the theme and text size that are easiest for you to read. Game colours such as paint, liveries and clothing always look as they do in the game. Your choices are kept on this computer.',
    'The standard Save Garage look, with night colours.',
    'Off-white backgrounds and dark text, for bright rooms.',
    'Follows your system’s light or dark setting.',
    'Your system is set to light right now.',
    'Your system is set to dark right now.',
    'Larger text makes buttons and fields larger too. Long lines wrap instead of being cut off.',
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

    def test_percentages_are_not_translated_text(self):
        # 125% etc. are shown as numbers (ui/i18n.js leaves them alone) and read left to right in Arabic too
        self.assertIn('data-no-i18n', JS)
        self.assertIn('.ap-size-name { direction: ltr; unicode-bidi: isolate; }', CSS)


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


def _problems(c):
    """What a layout and contrast check found: side scrolling, words cut off, words over each other, low contrast."""
    out = []
    if c.get('sideScroll'):
        out.append('side scroll')
    out += ['clipped: ' + x for x in c.get('clipped', [])]
    out += ['overlap: ' + x for x in c.get('overlaps', [])]
    out += ['contrast: %s' % (x,) for x in c.get('contrast', {}).get('fails', [])]
    return out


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
            r = subprocess.run(['node', str(HERE / 'appearance_browser.mjs'), 'http://127.0.0.1:%d/' % port,
                                'http://127.0.0.1:%d/tests/fixtures/appearance_fixture.html' % cls.static.server_address[1]] + ([shots] if shots else []),
                               capture_output=True, text=True, encoding='utf-8', timeout=900, cwd=str(HERE))
            if r.returncode != 0:
                raise AssertionError('appearance_browser.mjs failed:\n' + r.stderr[-3000:])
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

    def test_default_is_dark_at_100(self):
        for f in (self.M['fresh'], self.M['freshOnLightSystem']):     # a light system doesn't change the default
            self.assertIsNone(f['theme'])
            self.assertIsNone(f['size'])
            self.assertIsNone(f['storedTheme'])
            self.assertIsNone(f['storedSize'])
            self.assertEqual(f['scheme'], 'dark')
            self.assertEqual(f['themeColor'], value(NIGHT, '--sg-bg'))
            self.assertEqual(f['rootPx'], 16)
        self.assertEqual(self.M['fresh']['pillName'], 'Display')
        self.assertEqual(self.M['fresh']['api'], {'themes': THEMES, 'sizes': SIZES})

    def test_default_appearance_unchanged(self):
        # the same pixels with and without appearance.js and appearance.css, on the start screen and the Edit step
        self.assertEqual(self.M['defaultIdentical'], {'start': True, 'edit': True, 'editPhone': True})

    def test_no_flash_of_the_wrong_theme(self):
        n = self.M['noFlash']        # read the moment <body> is parsed, before any frame
        self.assertEqual((n['theme'], n['size']), ('light', '150'))
        self.assertEqual(n['bg'], 'rgb(247, 244, 241)')

    def test_kept_across_restarts(self):
        for key, p in self.M['persist'].items():
            theme, size = key.split('/')
            with self.subTest(choice=key):
                # what was chosen is kept; Dark and 100% may also be kept as nothing at all, which means the same
                self.assertIn(p['storedTheme'], (None, theme) if theme == 'dark' else (theme,))
                self.assertIn(p['storedSize'], (None, size) if size == '100' else (size,))
                if theme != 'system':                  # (System shows what the browser asks for)
                    self.assertEqual(p['theme'], 'light' if theme == 'light' else None)
                self.assertEqual(p['rootPx'], 16 * int(size) / 100)
                self.assertEqual(p['size'], None if size == '100' else size)
        self.assertEqual(len(self.M['persist']), 15)

    def test_other_windows_follow(self):
        o = self.M['otherTab']
        self.assertEqual((o['theme'], o['size'], o['rootPx'], o['scheme']), ('light', '175', 28, 'light'))
        r = self.M['otherTabAfterReset']
        self.assertEqual((r['theme'], r['size'], r['rootPx'], r['scheme']), (None, None, 16, 'dark'))

    def test_values_that_arent_a_choice(self):
        self.assertGreaterEqual(len(self.M['invalid']), 10)
        for v in self.M['invalid']:
            self.assertEqual((v['theme'], v['size'], v['storedTheme'], v['storedSize'], v['rootPx'], v['scheme']),
                             (None, None, None, None, 16, 'dark'), v)
        # and with storage refused (private windows, locked-down browsers) the choice still applies for the visit
        self.assertEqual(self.M['noStorage'], {'shown': 'light', 'theme': 'light', 'size': '200'})

    def test_system_follows_the_computer(self):
        s = self.M['system']
        self.assertEqual(s['start'], 'light')
        self.assertEqual(s['noteLight'], 'Your system is set to light right now.')
        self.assertIsNone(s['toDark']['theme'])                    # the computer changed to dark while the page was open
        self.assertEqual(s['toDark']['storedTheme'], 'system')
        self.assertEqual(s['toDark']['themeColor'], value(NIGHT, '--sg-bg'))
        self.assertEqual(s['noteDark'], 'Your system is set to dark right now.')
        self.assertEqual(s['backToLight'], 'light')
        self.assertIsNone(s['chosenDark'])                         # a chosen theme doesn't follow the computer
        self.assertTrue(s['noteHidden'])
        self.assertEqual(s['chosenLightOnDarkSystem'], 'light')

    def test_keyboard_and_screen_readers(self):
        k = self.M['keyboard']
        self.assertTrue(k['reachedPill'])
        o = k['open']
        self.assertTrue(o['modal'])
        self.assertEqual(o['title'], 'Display')
        self.assertTrue(o['describedby'])
        self.assertEqual(o['focus'], 'ap-theme:dark')              # focus starts on the chosen theme
        # the colour themes (ui/themes.css, tests/test_themes.py) sit between the two; Custom's colours are hidden until chosen
        self.assertEqual(o['legends'], ['Theme', 'Colour theme', 'Custom colours', 'Text size'])
        self.assertEqual([t['value'] for t in o['themes']], THEMES)
        self.assertTrue(all(t['desc'] for t in o['themes']))
        self.assertEqual([s['value'] for s in o['sizes']], SIZES)
        self.assertEqual(o['status'], 'polite')
        self.assertEqual(k['afterArrow']['theme'], 'light')       # arrow keys choose, at once
        self.assertEqual(k['announced'], 'Light')
        self.assertEqual(k['tabOrder'], ['ap-palette:original', 'ap-size:100', 'ap-reset', 'ap-close', 'ap-theme:light'])   # Tab stays in the dialog
        self.assertEqual(k['shiftTab'], 'ap-close')
        self.assertEqual(k['shiftTab2'], 'ap-reset')
        self.assertEqual(k['afterSizeArrows']['size'], '150')     # the same in the sizes
        self.assertEqual(k['afterSizeArrows']['rootPx'], 24)
        self.assertEqual(k['sizeAnnounced'], '150%')
        self.assertEqual(k['afterEscape'], {'open': False, 'focus': 'ap-pill'})     # Escape closes, focus back on the button
        r = k['afterReset']
        self.assertEqual((r['theme'], r['size'], r['storedTheme'], r['storedSize'], r['rootPx']), (None, None, None, None, 16))
        self.assertEqual(r['checked'], ['dark', '100'])
        self.assertEqual(k['resetAnnounced'], 'Reset to default')

    def test_every_theme_and_size(self):
        self.assertEqual(len(self.M['matrix']), len(THEMES) * len(SIZES) * 2)
        for key, m in self.M['matrix'].items():
            theme, size, width = key.split('/')
            with self.subTest(case=key):
                self.assertEqual(m['rootPx'], 16 * int(size) / 100)
                self.assertEqual(m['shown'], 'dark' if theme == 'dark' else 'light')   # the browser asks for light
                if width == '1280':
                    # body text and buttons grow with the size (buttons at least as tall as the text needs)
                    self.assertGreaterEqual(m['body'], 19 * int(size) / 100 - 1)
                    self.assertGreaterEqual(m['button'], 44 * int(size) / 100 - 1)
                for part in ('edit', 'dialog', 'help'):
                    self.assertEqual(_problems(m[part]), [], part)
                self.assertTrue(m['dialog']['fits'])
                self.assertTrue(m['dialog']['closeReachable'])

    def test_every_language(self):
        offered = sorted(['en'] + list(LANGS))
        self.assertEqual(sorted({k.split('/')[0] for k in self.M['languages']}), offered)
        for key, l in self.M['languages'].items():
            code = key.split('/')[0]
            with self.subTest(case=key):
                self.assertEqual(l['dir'], 'rtl' if code == 'ar' else 'ltr')
                self.assertTrue(l['radioAtStart'])                 # the radios on the reading side
                if code != 'en':
                    self.assertEqual(l['title'], LANGS[code]['Display'])
                    # nothing left in English, apart from words that are the same in both (System in German)
                    self.assertEqual([t for t in l['untranslated'] if LANGS[code].get(t) != t], [])
                self.assertEqual(_problems(l), [])

    def test_with_colour_vision(self):
        for key, c in self.M['colourVision'].items():
            name, theme = key.split('/')
            with self.subTest(case=key):
                self.assertEqual(c['cv'], name)
                if theme == 'light':
                    t = light_palette(name)
                    self.assertEqual(c['page'][:6], [t[k] for k in ('--sg-sign-green', '--sg-sign-yellow', '--sg-sign-red',
                                                                    '--sg-sign-green-text', '--sg-sign-yellow-text', '--sg-sign-red-text')])
                    cv = {**NIGHT, **block(CV_CSS, ':root[data-cv="%s"]' % name)}
                    self.assertEqual(c['mast'][:3], [cv['--sg-sign-green'], cv['--sg-sign-yellow'], cv['--sg-sign-red']])
                else:
                    self.assertEqual(c['page'][:3], c['mast'][:3])
                self.assertEqual(_problems(c['edit']), [])

    def test_game_colours_unchanged(self):
        f = self.M['fixture']
        base = f['dark/100']
        for key, v in f.items():
            with self.subTest(case=key):
                self.assertEqual(v['px'], base['px'])               # the same pixels in every theme and size
                self.assertEqual(set(v['filters']), {'none'})
                self.assertEqual(v['inline'], base['inline'])
                self.assertEqual(v['transform'][:2], ['none', 'none'])
        for sel, rgb in base['px'].items():
            m = re.search(r'#([0-9a-f]{6})', sel)
            if m:
                self.assertEqual(rgb, [int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)], sel)

    def test_repeated_switching(self):
        self.assertLess(self.M['switching']['p95'], 100)            # ms from a choice to the page drawn with it
        self.assertEqual(self.M['dialogs'], {'opened': [1] * 12, 'left': 0})

    def test_no_errors(self):
        self.assertEqual(self.M['errors'], [])


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


if __name__ == '__main__':
    unittest.main()
