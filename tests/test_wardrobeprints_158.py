# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.58.0 wardrobe colours and prints.

Colours: the new Wardrobe's default mood (Neutral, the studio) drew every garment too light and too warm: exposure
1.6 over a warm key, fill and studio key panel, so a light gray T-shirt (shop swatch 186,186,186) came out as an
off-white (229,221,214 on the chest) and every neutral colour leaned orange. The mood is now white balanced on the
front and exposed so a front-lit fabric shows about its own colour (research/wardrobeprints-158).

Prints: garments whose item's prints (ped decorations: logos, writing, all-over graphics) are baked into their own
file (manifest entry with 'prints', colours_baked true, its own web and hd files) are drawn as they are: no tint,
the hd file named in full, no HD+ file (High shows the printed hd file)."""
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
NODE = shutil.which('node')
LIGHTING = json.dumps((UI / 'wardrobe' / 'lighting.js').as_uri())


def node(script):
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def rgb(c):
    if isinstance(c, str):
        return [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return list(c)


def balance(c):
    """how far a light colour is from white: the smallest channel over the largest (1 = neutral)"""
    x = rgb(c)
    return min(x) / max(x)


def facing(az, el):
    """how much of a light at (az, el) degrees reaches a surface facing the camera (Lambert cosine)"""
    return max(0.0, math.cos(math.radians(az)) * math.cos(math.radians(el)))


@unittest.skipUnless(NODE, 'Node.js is not installed')
class NeutralMood(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = node('const L = await import(%s); console.log(JSON.stringify(L.RIGS.neutral));' % LIGHTING)

    def test_front_lights_are_white_balanced(self):
        # the lights that reach the front (the key, the fill, the top light) are near white: a gray garment stays gray
        front = [l for l in self.R['lights'] if abs(l['az']) < 90]
        self.assertGreaterEqual(len(front), 3)
        for l in front:
            self.assertGreaterEqual(balance(l['c']), 0.9, l)
        total = [sum(rgb(l['c'])[i] * l['i'] * facing(l['az'], l['el']) for l in front) for i in range(3)]
        self.assertGreaterEqual(min(total) / max(total), 0.95, total)
        # and the key and the fill lean opposite ways, so the front's sum is closer to white than either
        key, fill = front[0], front[1]
        k, f = rgb(key['c']), rgb(fill['c'])
        self.assertGreaterEqual(k[0], k[2])
        self.assertGreaterEqual(f[2], f[0])

    def test_front_is_not_blown_out(self):
        # the direct light on a front-facing fabric, times the exposure (three.js: radiance = albedo x intensity x
        # cos / pi): the image-based light adds about half as much again, so above 0.85 a light gray turns white
        # (1.57.0's mood gave 1.09; the chest of a 186 gray T-shirt measured 229)
        direct = sum(l['i'] * facing(l['az'], l['el']) for l in self.R['lights']) / math.pi
        gain = direct * self.R['exposure']
        self.assertLess(gain, 0.85, gain)
        self.assertGreater(gain, 0.5, 'not so dark that the shadows close')
        self.assertTrue(0.5 <= self.R['exposure'] <= 2)

    def test_studio_panels_are_white_balanced(self):
        src = (UI / 'viewer3d.js').read_text('utf-8')
        block = src[src.index('export const STUDIO_PANELS'):]
        block = block[:block.index(']);')]
        panels = [(float(a), float(e), [float(x) for x in c.split(',')]) for a, e, c in
                  re.findall(r'az: (-?[\d.]+), el: (-?[\d.]+),[^\]]*c: \[([^\]]+)\]', block)]
        self.assertEqual(len(panels), 5)
        # the panels the front of a garment sees: each no more than a tint, and their light together white
        front = [(az, el, c) for az, el, c in panels if abs(az) < 90 and facing(az, el) > 0.5]
        self.assertGreaterEqual(len(front), 2)
        for az, el, c in front:
            self.assertGreaterEqual(min(c) / max(c), 0.85, (az, el, c))
        total = [sum(c[i] * facing(az, el) for az, el, c in front) for i in range(3)]
        self.assertGreaterEqual(min(total) / max(total), 0.95, total)

    def test_moods_still_differ(self):
        out = node('const L = await import(%s); console.log(JSON.stringify(Object.fromEntries(Object.entries(L.RIGS).map(([k, r]) => [k, r.exposure]))));' % LIGHTING)
        self.assertEqual(len(set(json.dumps(v) for v in out.values())) > 1, True)
        self.assertTrue(all(0.5 <= v <= 2 for v in out.values()))


sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'engine'))
import split_wardrobe_manifest as SPLIT  # noqa: E402


def garment(iid, file, rgb_, baked, **x):
    g = {'item_id': iid, 'character': 'jason', 'drawable_guid': 'a120a65935bc9340', 'drawable_hash': '0d4a9e3c', 'kind': 'clothing',
         'slot': 'top', 'strand_hair': False, 'layer': '15793985', 'file': file, 'bytes': 1000, 'preset_rgb': list(rgb_),
         'colours_baked': baked, 'outfits': [], 'origin': 'garm'}
    g.update(x)
    return g


class PrintedFiles(unittest.TestCase):
    """two colourways of one T-shirt model: one still the shared, tinted file; one with its own printed file"""
    PLAIN, PRINTED = '5ccac468', '37b17a36'

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='wdx-prints-'))
        G = [garment(cls.PLAIN, 'wardrobe/jason/m/a120a65935bc9340.n1.glb', (33, 33, 33), False,
                     hd={'file': 'hd/wardrobe/jason/m/a120a65935bc9340.n1.glb', 'bytes': 5000},
                     hdp={'file': 'hdp/wardrobe/jason/m/a120a65935bc9340.glb', 'bytes': 9000}),
             garment(cls.PRINTED, 'prints/jason/37b17a36.n1.glb', (33, 33, 33), True, prints=['5d727c5a'], preset='53ada272',
                     hd={'file': 'prints/hd/jason/37b17a36.n1.glb', 'bytes': 700200})]
        M = {'format': 'save-garage-web3d/1', 'generated': '2026-12-11T00:00:00Z', 'garments': G,
             'garments_by_item': {f"jason:{g['item_id']}": [i] for i, g in enumerate(G)},
             'characters': {'jason': {'model': 'player_story000_01', 'base': {'file': 'characters/jason/base.glb', 'bytes': 1}}},
             'looks': {'jason': []}, 'hdplus': {'format': 'save-garage-hdplus/1'}}
        (cls.tmp / 'thumbs').mkdir()
        (cls.tmp / 'manifest.json').write_text(json.dumps(M))
        r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'split_wardrobe_manifest.py'), str(cls.tmp / 'manifest.json'), str(cls.tmp),
                            '--thumbs', str(cls.tmp / 'thumbs'), '--stamp', '2026-12-11T01:00:00Z'], capture_output=True, text=True, timeout=600)
        if r.returncode:
            raise AssertionError(r.stderr[-3000:])
        cls.doc = json.loads((cls.tmp / 'wardrobe' / 'jason.json').read_text())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_split_draws_the_printed_file_as_it_is(self):
        it = self.doc['items']
        self.assertEqual(it[self.PLAIN]['tint'], '#212121', 'the shared file still takes its colour')
        p = it[self.PRINTED]
        self.assertNotIn('tint', p, 'the printed file has its own colours')
        self.assertEqual(p['w'], ['prints/jason/37b17a36.n1.glb', 1000])
        self.assertEqual(p['h'], ['prints/hd/jason/37b17a36.n1.glb', 700200], 'the hd file is not hd/ + the web one: named in full')
        self.assertNotIn('hp', p, 'no HD+ file: High shows the printed hd file')
        # both listed as garment models (the game's garment family groups colourways, not the file)
        listed = {i for _, ids in self.doc['models'] for i in ids}
        self.assertTrue({self.PLAIN, self.PRINTED} <= listed)

    def test_page_reads_no_tint_for_printed_files(self):
        # ui/app.js: a garment's tint is its preset colour only when colours_baked is false
        src = (UI / 'app.js').read_text('utf-8')
        self.assertIn("tint: e.colours_baked === false ? rgb(e.preset_rgb) : null", src)


if __name__ == '__main__':
    unittest.main()
