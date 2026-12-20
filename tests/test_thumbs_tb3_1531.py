"""1.53.1 (tb3): the garment pictures (Clothing & style, the Outfit editor's picker, What you're wearing, Saved outfits)
sit on a light studio backdrop, and a picture of a small item (a ring, a glove, a chain) is zoomed to what it shows.
tb3Scan and tb3Crop, from ui/app.js, run here on made-up pictures: the box of the non-transparent pixels, a pair drawn
far apart (gloves at the picture's sides) found as two, and the square the picture is drawn in (10% around the box,
centred, at most 3.5 times larger, a side the render cut kept at the square's edge). The rest: every garment picture is drawn by w3ePic
with crossorigin="anonymous" (the canvas can read it: the assets send Access-Control-Allow-Origin), the boxes are kept
per picture in memory and in this browser, a picture that can't be read gets a fixed zoom by its kind, and the CSS is
one marked block at the end of ui/styles.css."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

UI = pathlib.Path(__file__).resolve().parent.parent / 'ui'
APP = (UI / 'app.js').read_text(encoding='utf-8')
CSS = (UI / 'styles.css').read_text(encoding='utf-8')


def fn_source(name):
    i = APP.index(f'  function {name}(')
    return APP[i:APP.index('\n  }\n', i) + 4]


TEST = r"""
const W = 100, pic = rects => { const d = new Uint8ClampedArray(W * W * 4);
  for (const [x0, y0, x1, y1] of rects) for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) d[(y * W + x) * 4 + 3] = 255;
  return d; };
console.log(JSON.stringify({
  ring: tb3Scan(pic([[40, 45, 52, 55]]), W, W),                      // a small thing in the middle
  empty: tb3Scan(pic([]), W, W),
  gloves: tb3Scan(pic([[2, 40, 12, 60], [86, 38, 100, 62]]), W, W),    // two far apart: both, with where each ends
  shoes: tb3Scan(pic([[20, 50, 45, 70], [52, 50, 78, 70]]), W, W),     // two close together: one box
  crop: {
    ring: tb3Crop(40, 45, 52, 55, W, false, [false, false, false, false]),         // small: 3.5 times at most, centred
    chain: tb3Crop(30, 20, 70, 80, W, false, [false, false, false, false]),        // 60 high: 72 square, centred
    tee: tb3Crop(2, 3, 98, 97, W, false, [false, false, false, false]),            // fills its picture: left alone
    cut: tb3Crop(60, 30, 100, 70, W, false, [false, true, false, false]),          // cut at the right: kept at the edge
    pair: tb3Crop(0, 38, 28, 62, W, true, [false, true, false, false]),            // two gloves side by side, 28 wide
  },
  faint: tb3Scan((() => { const d = pic([[30, 30, 60, 60]]); for (let i = 3; i < d.length; i += 4) if (!d[i]) d[i] = 8; return d; })(), W, W),
}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Scan(unittest.TestCase):
    def test_boxes(self):
        r = nodescript.run(['node', '-e', fn_source('tb3Scan') + fn_source('tb3Crop') + TEST], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out['ring'], [40, 45, 52, 55, 100])
        self.assertEqual(out['empty'], [0, 0, 0, 0, 100])
        self.assertEqual(out['gloves'], [2, 38, 100, 62, 100, 12, 86])
        self.assertEqual(out['shoes'], [20, 50, 78, 70, 100])
        self.assertEqual(out['faint'], [30, 30, 60, 60, 100])       # a near-transparent haze doesn't count
        c = out['crop']
        self.assertAlmostEqual(c['ring'][2], 100 / 3.5)
        self.assertAlmostEqual(c['ring'][0], 46 - 50 / 3.5)
        self.assertEqual([round(v, 6) for v in c['chain']], [14, 14, 72])
        self.assertIsNone(c['tee'])
        self.assertEqual([round(v, 6) for v in c['cut']], [52, 26, 48])
        self.assertEqual([round(v, 6) for v in c['pair']], [-5.6, 33.2, 33.6])


class Wiring(unittest.TestCase):
    def test_every_garment_picture_is_readable_and_zoomed(self):
        pic = re.search(r'const w3ePic = .*?;\n  };?', APP, re.S) or re.search(r'const w3ePic = [^\n]*\n[^\n]*', APP)
        self.assertIn('crossorigin="anonymous"', pic.group(0))
        self.assertIn("tb3Src(S.models3d?.manifest?.thumbs?.[who]?.has(id)", APP)        # w3eThumb gives the zoomed copy
        self.assertIn("document.addEventListener('load', e => { if (e.target instanceof HTMLImageElement", APP)
        # each place draws its pictures with w3ePic: the picker's tiles and categories, What you're wearing, the
        # Clothing & style family cards, Saved outfits' previews
        for cls in ("'w3e-img gg3-img'", "'w3e-limg'", "'wd3-catpic'", "'gg3-img'", "'wd3-mos-img'", "'w3e-mimg'"):
            self.assertIn(f'w3ePic(', APP)
            self.assertRegex(APP, r'w3ePic\([^)]*' + re.escape(cls))
        # a colour swatch puts the zoomed copy of its picture in
        self.assertIn('const want = tb3Src(sw.dataset.gg3Pic);', APP)

    def test_boxes_kept_and_fallback(self):
        self.assertIn("const TB3_KEY = 'sg-tb3-box'", APP)
        fit = fn_source('tb3Fit')
        self.assertIn('TB3.box.get(k)', fit)
        self.assertIn('tb3Keep()', fit)
        self.assertIn('tb3Crop(x0, y0, x1, y1, w, !!a1, edges)', fit)
        self.assertIn('catch { tb3Fixed(img, k); return; }', fit)
        fixed = fn_source('tb3Fixed')
        self.assertIn("['gloves', 'ears'].includes(sub) || /glove|earring|piercing/.test(t) ? 0", fixed)   # at the sides
        self.assertIn("? 1.8 : 0", fixed)
        for sub in ('neck', 'wrist', 'glasses', 'masks'):
            self.assertIn(f"'{sub}'", fixed)
        self.assertIn('TB3.zoom.set(', fixed)                         # kept, so a redraw draws it zoomed again

    def test_css_block_at_the_end(self):
        i = CSS.index('/* ==== tb3 (1.53.1)')
        end = CSS.index('/* ==== end tb3 ==== */', i)   # later features (e.g. Merge Cars) may append CSS after this block
        self.assertGreater(end, i)                       # the tb3 block is intact and closed by its end marker
        block = CSS[i:end + len('/* ==== end tb3 ==== */')]
        self.assertIn('--tb3-sweep: radial-gradient(', block)
        for sel in ('.w3e-tpic', '.w3e-wpic', '.wd3-catpic', '.wd3-mos-img', '.gg3-pic'):
            self.assertIn(sel, block)
        self.assertIn('.tb3-zoom { transform: scale(var(--tb3-z, 1)); }', block)
        self.assertIn('forced-colors: active', block)
        self.assertNotIn('tb3', CSS[:i])


if __name__ == '__main__':
    unittest.main()
