# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Colour themes (ui/themes.css, and the Colour theme group of the Display dialog in ui/appearance.js): optional palettes
for the Dark theme (Midnight, Ocean, Sunset, Lavender, Midnight Tropical, Custom), Original being the default.

- Original changes nothing: no attribute, every rule in ui/themes.css waits for a palette (or styles the dialog's own
  parts), and the page draws the same pixels with and without the file;
- palettes are tokens only: they remap tokens.css's primitives, with no filter, blur, blend or glass effect over the
  page, and game colours keep theirs (the synthetic fixture's stand-ins draw the same pixels in every palette);
- every palette keeps tokens.css's words at 4.5:1 and its shapes and focus ring at 3:1 on all of its surfaces, the words
  on the accent at 4.5:1, and the colour-vision sets' road signs readable too (WCAG 2.2 AA; automated checks are not a
  conformance claim: people still need to try them);
- Custom works out a whole palette from three colours and keeps it readable whatever is chosen (checked on synthetic
  colours, from black to white and every hue);
- Light and High contrast keep their own colours; a colour-vision set keeps its road signs and focus ring;
- the choice is kept across restarts, ignores stored values that aren't a choice, follows other tabs, and Reset to
  default forgets it; the dialog's new parts work with the keyboard and screen readers, in every language the page offers.

The browser part runs tests/themes_browser.mjs in headless Chromium (Playwright for Node) against Save Garage's own
server and tests/fixtures/themes_fixture.html (a synthetic UI with made-up stand-ins for game colours, no save, no
account); it is skipped where Node or Playwright isn't installed. Set SG_SHOTS to a folder to keep its screenshots."""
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
import test_appearance as AP  # noqa: E402  (its helpers; imported as a module so its tests aren't collected twice)
from colourvision_math import contrast, hex_rgb, min_pair_distance  # noqa: E402
import nodescript  # noqa: E402

UI = ROOT / 'ui'
CSS = (UI / 'themes.css').read_text('utf-8')
JS = (UI / 'appearance.js').read_text('utf-8')
INDEX = (UI / 'index.html').read_text('utf-8')
NIGHT = AP.NIGHT
CV_CSS = AP.CV_CSS
LANGS = AP.LANGS

PALETTES = ['original', 'midnight', 'ocean', 'sunset', 'lavender', 'midnight-tropical', 'custom']
FIXED = PALETTES[1:-1]                      # the palettes with their own colours in ui/themes.css
GUARD = ':not([data-theme="light"], [data-cv="high-contrast"])'
NAMES = {'original': 'Original', 'midnight': 'Midnight', 'ocean': 'Ocean', 'sunset': 'Sunset', 'lavender': 'Lavender',
         'midnight-tropical': 'Midnight Tropical', 'custom': 'Custom'}

# what a palette must keep readable: tokens.css's words (4.5:1) and shapes (3:1), which no palette changes
WORDS = ['--sg-text-1', '--sg-text-2', '--sg-text-3', '--sg-text-accent', '--sg-text-projected', '--sg-shell', '--sg-haze',
         '--sg-smoke', '--sg-flamingo', '--sg-sun-gold', '--sg-orchid', '--sg-lagoon', '--sg-cash',
         '--sg-sign-green-text', '--sg-sign-yellow-text', '--sg-sign-red-text']
SHAPES = ['--sg-sign-green', '--sg-sign-yellow', '--sg-sign-red', '--sg-focus', '--sg-accent-solid']
SURFACES = ['--sg-bg', '--sg-surface-1', '--sg-surface-2', '--sg-surface-3', '--sg-surface-sunken']
ACCENT_FILLS = ['--sg-vice-magenta', '--sg-coral', '--sg-tangerine', '--sg-pal-hi-1', '--sg-pal-hi-2', '--sg-pal-hi-3']


def root_selector(name):
    return ':root:where([data-palette="%s"]%s)' % (name, GUARD)


def palette_rule(name):
    """The tokens ui/themes.css gives a palette on <html> (from every rule naming it), as {property: value}."""
    out = {}
    for media, sel, decl in AP.rules(CSS):
        if not media and root_selector(name) in AP.split_selectors(sel):
            out.update({k: v for k, v in AP.decls(decl).items() if k.startswith('--')})
    if not out:
        raise AssertionError('no rule for %s' % name)
    return out


SHARED = AP.block(CSS, ':root:where([data-palette]%s)' % GUARD)


def palette(name, cv=None):
    """Every token as the page resolves it with this palette (and colour-vision set) chosen."""
    t = dict(NIGHT)
    if cv:
        t.update(AP.block(CV_CSS, ':root[data-cv="%s"]' % cv))     # one attribute more than a palette: it wins
    p = {**SHARED, **palette_rule(name)}
    for k, v in p.items():
        if cv and k in AP.block(CV_CSS, ':root[data-cv="%s"]' % cv):
            continue
        t[k] = v
    out = {}
    for k in t:
        try:
            out[k] = AP.value(t, k)
        except KeyError:
            pass
    return out


def strip(css):
    return AP.strip_comments(css)


# ====================================================================================================== the files
class Wiring(unittest.TestCase):
    def test_loaded_after_the_display_styles(self):
        sheets = re.findall(r'<link rel="stylesheet" href="([^"?]+\.css)"', INDEX)
        self.assertEqual(sheets[sheets.index('appearance.css') + 1], 'themes.css', sheets)
        # no script of its own: ui/appearance.js, already loaded before the first frame, sets the palette
        self.assertEqual(re.findall(r'<script\b[^>]*\bsrc="([^"?]+\.js)"', INDEX)[:3], ['boot-check.js', 'colour-vision.js', 'appearance.js'])

    def test_the_choices_and_the_keys(self):
        self.assertIn("var PALETTE_KEY = 'save-garage-palette';", JS)
        self.assertIn("var CUSTOM_KEY = 'save-garage-custom-colours';", JS)
        self.assertIn("var PALETTES = [%s];" % ', '.join("'%s'" % p for p in PALETTES), JS)
        in_css = sorted(set(re.findall(r'\[data-palette="([\w-]+)"\]', CSS)))
        self.assertEqual(in_css, sorted(PALETTES[1:]))                 # Original is no attribute at all
        self.assertNotIn('[data-palette="original"]', CSS)

    def test_the_browser_bar_follows_the_palette(self):
        for name in FIXED:
            self.assertIn("'%s': '%s'" % (name, palette(name)['--sg-bg']), JS)
        # Custom starts from Original's own colours
        self.assertIn("var CUSTOM_DEFAULT = {bg: '%s', surface: '%s', accent: '%s'};"
                      % (AP.value(NIGHT, '--sg-bg'), AP.value(NIGHT, '--sg-surface-1'), NIGHT['--sg-vice-magenta']), JS)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_parses(self):
        for f in (UI / 'appearance.js', HERE / 'themes_browser.mjs'):
            r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)


class DefaultUnchanged(unittest.TestCase):
    OWN = re.compile(r'^(?:\.ap-[\w-]+|#ap-[\w-]+)')

    def test_every_rule_waits_for_a_palette(self):
        seen = 0
        for media, sel, decl in AP.rules(CSS):
            for s in AP.split_selectors(sel):
                seen += 1
                if s.startswith(':root:where([data-palette') or self.OWN.match(s):
                    continue
                self.fail('%s {%s} applies with Original (%s)' % (s, decl.strip()[:60], media or 'no media'))
        self.assertGreater(seen, 15)

    def test_light_and_high_contrast_keep_their_own_colours(self):
        # every palette rule on <html> leaves out Light and High contrast, and weighs no more than tokens.css's :root, so
        # a colour-vision set (one attribute more) wins for what it sets
        for media, sel, decl in AP.rules(CSS):
            for s in AP.split_selectors(sel):
                if s.startswith(':root'):
                    with self.subTest(selector=s[:70]):
                        m = re.match(r'^:root:where\(\[data-palette(?:="[\w-]+")?\]' + re.escape(GUARD) + r'\)', s)
                        self.assertTrue(m, s)

    def test_no_filter_blur_glass_or_transform(self):
        # tokens only: nothing drawn over the page, and no Liquid Glass (blur, translucency over content, blending)
        css = strip(CSS)
        self.assertNotRegex(css, r'(?<![\w-])(filter|backdrop-filter|-webkit-backdrop-filter|transform|zoom|scale|mix-blend-mode|opacity)\s*:')
        self.assertNotRegex(css, r'\bblur\(|saturate\(|glass')
        js = re.sub(r'//[^\n]*|/\*.*?\*/', '', JS, flags=re.S)
        self.assertNotRegex(js, r'backdrop|blur|glass')

    def test_game_colours_are_out_of_reach(self):
        game = re.compile(r'swatch|paint|livery|gg3|gp-|tattoo|hair|barber|w3e-|wd3|lm3|m3d|opv|viewer|canvas|\bimg\b|model|tpm-|mast-art|(?<![a-z])pic')
        for media, sel, decl in AP.rules(CSS):
            for s in AP.split_selectors(sel):
                self.assertIsNone(game.search(s), s)

    def test_glows_only_change_colour(self):
        # the few styles.css rules named here get the same shadows and gradient with the palette's channels
        for sel in ('.btn.primary', '.route::after', '.sun', '.mast-pill[aria-current="page"]'):
            m = [d for media, s, d in AP.rules(CSS) if s.endswith(' ' + sel)]
            self.assertEqual(len(m), 1, sel)
            self.assertLessEqual(set(AP.decls(m[0])), {'box-shadow', 'background'}, sel)
            self.assertIn('var(--sg-pal-', m[0])


# ====================================================================================================== the colours
class PaletteColours(unittest.TestCase):
    def test_every_palette_names_its_primitives(self):
        want = {'--sg-night-950', '--sg-night-900', '--sg-night-850', '--sg-night-800', '--sg-night-750', '--sg-night-700',
                '--sg-vice-magenta', '--sg-coral', '--sg-tangerine', '--sg-pal-hi-1', '--sg-pal-hi-2', '--sg-pal-hi-3',
                '--sg-flamingo', '--sg-sunset-ink', '--sg-focus', '--sg-pal-bg', '--sg-pal-surface', '--sg-pal-a1', '--sg-pal-a2', '--sg-pal-a3'}
        for name in FIXED + ['custom']:
            with self.subTest(palette=name):
                self.assertEqual(set(palette_rule(name)) - {'--sg-pal-pattern'}, want)

    def test_channels_match_the_colours(self):
        for name in FIXED:
            p, t = palette_rule(name), palette(name)
            for ch, k in (('--sg-pal-bg', '--sg-night-900'), ('--sg-pal-surface', '--sg-night-850'), ('--sg-pal-a1', '--sg-vice-magenta'),
                          ('--sg-pal-a2', '--sg-coral'), ('--sg-pal-a3', '--sg-tangerine')):
                with self.subTest(palette=name, channel=ch):
                    self.assertEqual([int(x) for x in p[ch].split()], [round(c * 255) for c in hex_rgb(t[k])])

    def test_words_on_every_surface(self):
        for name in FIXED:
            t = palette(name)
            for k in WORDS:
                for s in SURFACES:
                    with self.subTest(palette=name, colour=k, on=s):
                        self.assertGreaterEqual(contrast(t[k], t[s]), 4.5)

    def test_shapes_focus_and_control_edges(self):
        for name in FIXED:
            t = palette(name)
            for s in SURFACES:
                for k in SHAPES:
                    with self.subTest(palette=name, colour=k, on=s):
                        self.assertGreaterEqual(contrast(t[k], t[s]), 3.0)
                with self.subTest(palette=name, edge='--sg-line-control', on=s):
                    self.assertGreaterEqual(contrast(AP.over(t['--sg-line-control'], t[s]), hex_rgb(t[s])), 3.0)

    def test_words_on_the_accent(self):
        # primary buttons, badges and counts: --sg-text-on-accent on every stop of the accent, at rest and on hover
        for name in FIXED:
            t = palette(name)
            for k in ACCENT_FILLS:
                with self.subTest(palette=name, fill=k):
                    self.assertGreaterEqual(contrast(t['--sg-text-on-accent'], t[k]), 4.5)

    def test_dark_and_different(self):
        bgs = set()
        for name in FIXED:
            t = palette(name)
            for s in SURFACES:
                self.assertGreater(contrast('#ffffff', t[s]), 12, (name, s))       # a night palette, as Dark is
            bgs.add(t['--sg-bg'])
        bgs.add(AP.value(NIGHT, '--sg-bg'))
        self.assertEqual(len(bgs), len(FIXED) + 1)                                  # each palette its own page

    def test_the_named_colours(self):
        # the hues the names promise (hue in degrees from the accent and the page)
        import colorsys
        hue = lambda c: colorsys.rgb_to_hls(*hex_rgb(c))[0] * 360
        sat = lambda c: colorsys.rgb_to_hls(*hex_rgb(c))[2]
        t = {n: palette(n) for n in FIXED}
        self.assertLess(sat(t['midnight']['--sg-bg']), .15)                          # near-black, graphite
        self.assertLess(sat(t['midnight']['--sg-vice-magenta']), .25)               # silver
        self.assertTrue(200 <= hue(t['ocean']['--sg-bg']) <= 230)                   # navy
        self.assertTrue(160 <= hue(t['ocean']['--sg-vice-magenta']) <= 180)         # turquoise
        self.assertTrue(140 <= hue(t['ocean']['--sg-tangerine']) <= 160)            # mint
        self.assertTrue(hue(t['sunset']['--sg-vice-magenta']) <= 10 or hue(t['sunset']['--sg-vice-magenta']) >= 350)   # coral
        self.assertTrue(20 <= hue(t['sunset']['--sg-coral']) <= 40)                 # orange
        self.assertTrue(270 <= hue(t['sunset']['--sg-bg']) <= 300)                  # purple
        self.assertTrue(240 <= hue(t['lavender']['--sg-vice-magenta']) <= 270)      # indigo to purple
        self.assertTrue(240 <= hue(t['lavender']['--sg-bg']) <= 260)
        self.assertLess(sat(t['midnight-tropical']['--sg-bg']), .2)                  # black, charcoal
        self.assertLess(sat(t['midnight-tropical']['--sg-vice-magenta']), .2)       # silver


class WithColourVision(unittest.TestCase):
    def test_road_signs_and_focus_stay_readable(self):
        # a colour-vision set chosen with a palette keeps its own road signs (and focus ring), on the palette's surfaces
        for cv in ('protanopia', 'deuteranopia', 'tritanopia'):
            for name in FIXED:
                t = palette(name, cv)
                cvd = AP.block(CV_CSS, ':root[data-cv="%s"]' % cv)
                self.assertEqual(t['--sg-sign-green'], cvd['--sg-sign-green'])
                if '--sg-focus' in cvd:
                    self.assertEqual(t['--sg-focus'], cvd['--sg-focus'])
                for s in SURFACES:
                    for k in ('--sg-sign-green', '--sg-sign-yellow', '--sg-sign-red', '--sg-focus'):
                        with self.subTest(cv=cv, palette=name, colour=k, on=s):
                            self.assertGreaterEqual(contrast(t[k], t[s]), 3.0)
                    for k in ('--sg-sign-green-text', '--sg-sign-yellow-text', '--sg-sign-red-text'):
                        with self.subTest(cv=cv, palette=name, colour=k, on=s):
                            self.assertGreaterEqual(contrast(t[k], t[s]), 4.5)

    def test_the_states_stay_apart(self):
        # unchanged by a palette (the sets' own values), checked here as tests/test_colourvision.py does on night
        for cv, kinds in AP.TARGET.items():
            if cv == 'high-contrast':
                continue
            t = palette('ocean', cv)
            fills = {'ok': t['--sg-sign-green'], 'wait': t['--sg-sign-yellow'], 'bad': t['--sg-sign-red']}
            for kind in ['normal'] + kinds:
                self.assertGreaterEqual(min_pair_distance(fills, kind)[0], 20, (cv, kind))


class TropicalPattern(unittest.TestCase):
    def pattern(self):
        return palette_rule('midnight-tropical')['--sg-pal-pattern']

    def test_original_vector_art_only(self):
        p = self.pattern()
        self.assertTrue(p.startswith('url("data:image/svg+xml,'), p[:40])
        body = p.replace("xmlns='http://www.w3.org/2000/svg'", '')                         # the SVG namespace, not a fetch
        self.assertNotRegex(body, r'https?:|\.(png|jpe?g|webp|gif)|%3Cimage|href|font|text')     # drawn here, nothing fetched
        self.assertNotRegex(CSS, r'url\((?!"data:image/svg\+xml,)')
        self.assertIn("stroke-linecap='round'", p)
        self.assertIn("fill='none'", p)

    def test_faint_enough_to_read_over(self):
        p = self.pattern()
        colour = '#' + re.search(r"stroke='%23([0-9a-f]{6})'", p).group(1)
        alpha = float(re.search(r"stroke-opacity='([\d.]+)'", p).group(1))
        t = palette('midnight-tropical')
        bg = hex_rgb(t['--sg-bg'])
        line = tuple(alpha * a + (1 - alpha) * b for a, b in zip(hex_rgb(colour), bg))    # the brightest pattern pixel
        for k in WORDS:
            with self.subTest(colour=k):
                self.assertGreaterEqual(contrast(t[k], line), 4.5)
        self.assertLess(contrast(line, bg), 1.6)                                    # a texture, not a picture

    def test_only_on_the_page_and_off_for_reduced_transparency(self):
        on_root = [s for m, s, d in AP.rules(CSS) if 'background-image' in AP.decls(d) and not m]
        self.assertEqual(on_root, [root_selector('midnight-tropical')])
        off = [(m, AP.decls(d)) for m, s, d in AP.rules(CSS) if m]
        self.assertIn(('@media (prefers-reduced-transparency: reduce)', {'background-image': 'none'}), off)


# ====================================================================================================== Custom
NODE_DERIVE = r'''
const fs = require('fs');
const code = fs.readFileSync(process.argv[1], 'utf8');
const attrs = {}, styles = {};
const root = { getAttribute: k => (k in attrs ? attrs[k] : null), setAttribute: (k, v) => { attrs[k] = String(v); },
  removeAttribute: k => { delete attrs[k]; },
  style: { setProperty: (k, v) => { styles[k] = v; }, removeProperty: k => { delete styles[k]; }, getPropertyValue: k => styles[k] || '' } };
const store = {};
global.window = { localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
  matchMedia: () => ({ matches: false, addEventListener() {} }), addEventListener() {} };
global.document = { documentElement: root, readyState: 'complete', querySelector: () => null, getElementById: () => null, addEventListener() {} };
new Function(code)();
const A = window.SGAppearance, out = {};
const inputs = JSON.parse(process.argv[2]);
out.derived = inputs.map(v => A.derive(v));
// choosing: Custom's colours kept and set on <html>; Original takes them away again; bad values are refused
A.chooseCustom({ accent: '#22AA88' });
out.afterChoose = { palette: attrs['data-palette'], stored: store['save-garage-custom-colours'], kept: store['save-garage-palette'],
  a1: styles['--sg-custom-a1'] };
A.chooseCustom({ bg: 'red', surface: '#12345', accent: 'url(x)' });
out.afterBad = store['save-garage-custom-colours'];
A.choosePalette('original');
out.afterOriginal = { palette: attrs['data-palette'] || null, vars: Object.keys(styles).length, kept: store['save-garage-palette'] || null };
A.choosePalette('nope');
out.afterNope = attrs['data-palette'] || null;
A.choosePalette('ocean');
out.ocean = { palette: attrs['data-palette'], vars: Object.keys(styles).length };
A.reset();
out.afterReset = { palette: attrs['data-palette'] || null, store: Object.keys(store).sort() };
store['save-garage-custom-colours'] = '{"bg":"#000000","surface":"javascript:","accent":"#ffffff"}';
out.damaged = { current: A.current().custom, store: store['save-garage-custom-colours'] || null };
store['save-garage-custom-colours'] = 'not json';
out.notJson = { current: A.current().custom, store: store['save-garage-custom-colours'] || null };
process.stdout.write(JSON.stringify(out));
'''


def synthetic_colours():
    """Made-up custom choices: greys from black to white, every hue light and dark, and some odd pairs."""
    import colorsys
    greys = ['#%02x%02x%02x' % (v, v, v) for v in range(0, 256, 17)]
    hues = []
    for h in range(0, 360, 30):
        for l in (.1, .35, .5, .8):
            r, g, b = colorsys.hls_to_rgb(h / 360, l, .9)
            hues.append('#%02x%02x%02x' % (round(r * 255), round(g * 255), round(b * 255)))
    out = [{'bg': '#100f27', 'surface': '#1a1734', 'accent': '#fa2889'}]
    for i, c in enumerate(greys + hues):
        out.append({'bg': c, 'surface': (greys + hues)[(i * 7 + 3) % len(greys + hues)], 'accent': (greys + hues)[(i * 11 + 5) % len(greys + hues)]})
    out += [{'bg': '#ffffff', 'surface': '#ffffff', 'accent': '#ffffff'}, {'bg': '#000000', 'surface': '#000000', 'accent': '#000000'},
            {'bg': '#0a1628', 'surface': '#10213a', 'accent': '#ffff00'}, {'bg': '#000000', 'surface': '#ffffff', 'accent': '#0000ff'}]
    return out


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Custom(unittest.TestCase):
    R = None

    @classmethod
    def setUpClass(cls):
        cls.inputs = synthetic_colours()
        r = nodescript.run(['node', '-e', NODE_DERIVE, str(UI / 'appearance.js'), json.dumps(cls.inputs)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise AssertionError(r.stderr[-2000:])
        cls.R = json.loads(r.stdout)

    def test_always_readable(self):
        night = {k: AP.value(NIGHT, k) for k in NIGHT if not k.startswith('--sg-glow')}
        words = [night[k] for k in ('--sg-shell', '--sg-haze', '--sg-smoke', '--sg-sun-gold', '--sg-orchid', '--sg-lagoon', '--sg-cash',
                                    '--sg-sign-green-text', '--sg-sign-yellow-text', '--sg-sign-red-text')]
        shapes = [night[k] for k in ('--sg-sign-green', '--sg-sign-yellow', '--sg-sign-red')]
        self.assertGreater(len(self.R['derived']), 60)
        for v, d in zip(self.inputs, self.R['derived']):
            x = d['vars']
            surfaces = [x['--sg-custom-%s' % k] for k in ('950', '900', '850', '800', '750')]
            with self.subTest(chosen=v):
                for s in surfaces:
                    for c in words + [x['--sg-custom-accent-text']]:
                        self.assertGreaterEqual(contrast(c, s), 4.5, (c, s))
                    for c in shapes:
                        self.assertGreaterEqual(contrast(c, s), 3.0, (c, s))
                for k in ('a1', 'a2', 'a3', 'hi-1', 'hi-2', 'hi-3'):
                    self.assertGreaterEqual(contrast(x['--sg-custom-ink'], x['--sg-custom-' + k]), 4.5, k)
                for k, ch in (('900', 'bg-rgb'), ('850', 'surface-rgb'), ('a1', 'a1-rgb')):
                    self.assertEqual([int(n) for n in x['--sg-custom-' + ch].split()], [round(c * 255) for c in hex_rgb(x['--sg-custom-' + k])])

    def test_readable_choices_are_kept_as_chosen(self):
        first = self.R['derived'][0]                     # Original's own colours: nothing to adjust
        self.assertFalse(first['adjusted'])
        self.assertEqual(first['used'], self.inputs[0])
        self.assertEqual(first['vars']['--sg-custom-900'], '#100f27')
        self.assertEqual(first['vars']['--sg-custom-850'], '#1a1734')
        white = self.R['derived'][-4]
        self.assertTrue(white['adjusted'])               # white cards would hide the words: made dark enough to read on

    def test_every_variable_the_css_reads(self):
        read = set(re.findall(r'var\((--sg-custom-[\w-]+)\)', CSS))
        for d in self.R['derived'][:3]:
            self.assertEqual(set(d['vars']), read)

    def test_choosing(self):
        R = self.R
        self.assertEqual(R['afterChoose']['palette'], 'custom')
        self.assertEqual(json.loads(R['afterChoose']['stored']), {'bg': '#100f27', 'surface': '#1a1734', 'accent': '#22aa88'})
        self.assertEqual(R['afterChoose']['kept'], 'custom')
        self.assertEqual(R['afterChoose']['a1'], '#22aa88')
        self.assertEqual(R['afterBad'], R['afterChoose']['stored'])                     # values that aren't colours: refused
        self.assertEqual(R['afterOriginal'], {'palette': None, 'vars': 0, 'kept': None})
        self.assertIsNone(R['afterNope'])
        self.assertEqual(R['ocean'], {'palette': 'ocean', 'vars': 0})
        self.assertEqual(R['afterReset'], {'palette': None, 'store': []})
        for k in ('damaged', 'notJson'):
            self.assertEqual(R[k]['current'], {'bg': '#100f27', 'surface': '#1a1734', 'accent': '#fa2889'}, k)
            self.assertIsNone(R[k]['store'], k)                                         # removed, so it can't come back


# ====================================================================================================== the words
TEXTS = [
    'Colour theme', 'Original', 'Midnight', 'Ocean', 'Sunset', 'Lavender', 'Midnight Tropical', 'Custom', 'Custom colours',
    'Background', 'Cards and panels', 'Accent',
    'Save Garage’s own night colours, unchanged.',
    'Near-black and graphite, with cool silver highlights.',
    'Deep navy with turquoise and mint.',
    'Dusky purple with coral and orange.',
    'Soft purple and indigo.',
    'Black and charcoal with a faint pattern of leaves and silver details.',
    'Choose your own background, card and accent colours.',
    'Colour themes change the Dark theme, so they show while Dark is in use.',
    'High contrast is on under Colours, so its own colours are in use.',
    'Some colours were adjusted so text stays readable.',
]


class Words(unittest.TestCase):
    def test_every_text_is_in_the_page(self):
        for t in TEXTS:
            self.assertIn(t, JS)
        for k, v in NAMES.items():
            self.assertIn("'%s': '%s'" % (k, v), JS)

    def test_every_text_is_translated(self):
        for code, d in LANGS.items():
            for t in TEXTS:
                with self.subTest(lang=code, text=t[:30]):
                    self.assertTrue(d.get(t), 'missing')
                    self.assertNotIn('—', d[t])
                    if 'Save Garage' in t:
                        self.assertIn('Save Garage', d[t])

    def test_names_go_through_esc(self):
        self.assertIn('esc(PALETTE_NAMES[v])', JS)
        self.assertIn('esc(PALETTE_DESCS[v])', JS)
        self.assertIn('esc(CUSTOM_NAMES[k])', JS)


# ====================================================================================================== in a browser
@unittest.skipUnless(AP._playwright_node(), 'node and Playwright for Node are not installed')
class InTheBrowser(unittest.TestCase):
    M = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        port = AP._free_port()
        env = {**os.environ, 'SAVEGARAGE_DATA': cls.tmp.name, 'SAVEGARAGE_NO_BROWSER': '1'}
        env.pop('SAVEGARAGE_DESKTOP', None)
        cls.app = subprocess.Popen([sys.executable, str(ROOT / 'engine' / 'main.py'), '--port', str(port)], cwd=str(ROOT), env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.static = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(AP._Quiet, directory=str(ROOT)))
        threading.Thread(target=cls.static.serve_forever, daemon=True).start()
        try:
            for _ in range(300):
                try:
                    socket.create_connection(('127.0.0.1', port), timeout=.2).close()
                    break
                except OSError:
                    time.sleep(.1)
            shots = os.environ.get('SG_SHOTS', '')
            r = subprocess.run(['node', str(HERE / 'themes_browser.mjs'), 'http://127.0.0.1:%d/' % port,
                                'http://127.0.0.1:%d/tests/fixtures/themes_fixture.html' % cls.static.server_address[1]] + ([shots] if shots else []),
                               capture_output=True, text=True, encoding='utf-8', timeout=900, cwd=str(HERE))
            if r.returncode != 0:
                raise AssertionError('themes_browser.mjs failed:\n' + r.stderr[-3000:])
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

    def test_default_is_original(self):
        f = self.M['fresh']
        self.assertIsNone(f['palette'])
        self.assertIsNone(f['stored'])
        self.assertEqual(f['themeColor'], AP.value(NIGHT, '--sg-bg'))
        self.assertEqual(f['customVars'], 0)
        self.assertEqual(f['api'], PALETTES)

    def test_default_appearance_unchanged(self):
        # the same pixels with and without ui/themes.css, on the start screen and with the Display dialog open
        self.assertEqual(self.M['defaultIdentical'], {'start': True, 'phone': True})

    def test_no_flash_of_original(self):
        n = self.M['noFlash']
        self.assertEqual(n['palette'], 'ocean')
        self.assertEqual(n['bg'], 'rgb(10, 22, 40)')

    def test_each_palette_on_the_page(self):
        for name in PALETTES:
            p = self.M['palettes'][name]
            with self.subTest(palette=name):
                self.assertEqual(p['palette'], None if name == 'original' else name)
                if name in FIXED:
                    t = palette(name)
                    self.assertEqual(p['tokens'], [t[k] for k in ('--sg-bg', '--sg-surface-1', '--sg-text-accent', '--sg-vice-magenta', '--sg-text-on-accent')])
                    self.assertEqual(p['themeColor'], t['--sg-bg'])
                self.assertEqual(AP._problems(p['page']), [])
                self.assertEqual(AP._problems(p['dialog']), [])
                self.assertTrue(p['dialogFits'])
        self.assertEqual(self.M['palettes']['midnight-tropical']['pattern'], True)
        self.assertEqual(self.M['palettes']['ocean']['pattern'], False)

    def test_fixture_contrast_in_every_palette(self):
        for key, f in self.M['fixture'].items():
            with self.subTest(case=key):
                self.assertGreater(f['texts'], 10)
                self.assertEqual(f['fails'], [])

    def test_game_colours_unchanged(self):
        f = self.M['fixtureGame']
        base = f['original']
        for key, v in f.items():
            with self.subTest(case=key):
                self.assertEqual(v['px'], base['px'])
                self.assertEqual(set(v['filters']), {'none'})
        for sel, rgb in base['px'].items():
            m = re.search(r'#([0-9a-f]{6})', sel)
            if m:
                self.assertEqual(rgb, [int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)], sel)

    def test_kept_across_restarts_and_invalid_values(self):
        for name, p in self.M['persist'].items():
            with self.subTest(palette=name):
                self.assertEqual(p['palette'], None if name == 'original' else name)
                self.assertEqual(p['stored'], None if name == 'original' else name)
        self.assertGreaterEqual(len(self.M['invalid']), 8)
        for v in self.M['invalid']:
            self.assertEqual((v['palette'], v['stored']), (None, None), v)

    def test_light_and_high_contrast(self):
        L = self.M['light']
        self.assertEqual(L['theme'], 'light')
        self.assertEqual(L['palette'], 'ocean')                       # kept, for when Dark is back
        self.assertEqual(L['bg'], 'rgb(247, 244, 241)')               # Light's own page
        self.assertEqual(L['note'], 'Colour themes change the Dark theme, so they show while Dark is in use.')
        self.assertEqual(L['themeColor'], AP.value(AP.LIGHT_T, '--sg-bg'))
        H = self.M['highContrast']
        self.assertEqual(H['bg'], 'rgb(0, 0, 0)')                     # High contrast's own page and focus
        self.assertEqual(H['focus'], '#ffff00')
        self.assertEqual(H['note'], 'High contrast is on under Colours, so its own colours are in use.')
        P = self.M['protanopia']
        self.assertEqual(P['focus'], AP.block(CV_CSS, ':root[data-cv="protanopia"]')['--sg-focus'])
        self.assertEqual(P['bg'], 'rgb(10, 22, 40)')                  # with the palette's page
        self.assertEqual(P['signGreen'], AP.block(CV_CSS, ':root[data-cv="protanopia"]')['--sg-sign-green'])

    def test_custom_live(self):
        c = self.M['custom']
        self.assertEqual(c['shown'], True)                            # the colour fields appear with Custom
        self.assertEqual(c['live']['bg'], 'rgb(18, 52, 86)')          # the page follows as a colour is picked
        self.assertEqual(c['live']['accent'], '#33cc99')
        self.assertEqual(json.loads(c['stored']), {'bg': '#123456', 'surface': '#1a1734', 'accent': '#33cc99'})
        self.assertEqual(c['afterReload']['bg'], 'rgb(18, 52, 86)')
        self.assertEqual(c['afterReload']['field'], '#123456')
        self.assertEqual(c['adjustedNote'], 'Some colours were adjusted so text stays readable.')
        self.assertEqual(AP._problems(c['check']), [])
        self.assertEqual(c['preview'], '#123456')                      # the Custom preview shows the chosen colours

    def test_keyboard_and_screen_readers(self):
        k = self.M['keyboard']
        self.assertEqual(k['group'], 'Colour theme')
        self.assertEqual([o['value'] for o in k['options']], PALETTES)
        self.assertTrue(all(o['desc'] for o in k['options']))
        self.assertEqual(k['afterArrow'], 'midnight')                 # arrow keys choose, at once
        self.assertEqual(k['announced'], 'Midnight')
        self.assertEqual(k['customTabs'], ['ap-palette:custom', 'ap-custom-bg', 'ap-custom-surface', 'ap-custom-accent', 'ap-size:100'])
        self.assertEqual(k['fieldNames'], ['Background', 'Cards and panels', 'Accent'])
        self.assertEqual(k['afterReset'], {'palette': None, 'stored': None, 'custom': None, 'checked': 'original', 'customHidden': True})

    def test_other_windows_follow(self):
        self.assertEqual(self.M['otherTab'], {'palette': 'lavender', 'bg': 'rgb(22, 18, 45)'})

    def test_every_language(self):
        offered = sorted(['en'] + list(LANGS))
        self.assertEqual(sorted({k.split('/')[0] for k in self.M['languages']}), offered)
        for key, l in self.M['languages'].items():
            code = key.split('/')[0]
            with self.subTest(case=key):
                if code != 'en':
                    self.assertEqual(l['legend'], LANGS[code]['Colour theme'])
                    self.assertEqual([t for t in l['untranslated'] if LANGS[code].get(t) != t], [])
                self.assertEqual(AP._problems(l), [])

    def test_repeated_switching(self):
        self.assertLess(self.M['switching']['p95'], 100)

    def test_no_errors(self):
        self.assertEqual(self.M['errors'], [])


if __name__ == '__main__':
    unittest.main()
