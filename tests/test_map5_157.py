# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Teleport map, owner round 5 (1.57.0): the Map and Night looks are drawn from the game's own pause-map shapes
(ui/map/minimap.bin.gz, tools/gen_minimap.py, from levels.rpf levels/americas/map/minimap.rpf), not from the game's
occlusion boxes (visibility volumes that span streets) and the AI road graph's lane lines. The game draws its own map from
these shapes, so no building sits on a road and every road has its own width. See
dev_scratch/research/map3d/05-buildings-roads.md in the outer repo."""
import gzip
import importlib.util
import json
import pathlib
import shutil
import struct
import subprocess
import unittest

import numpy as np
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAP = ROOT / 'ui' / 'map'
M3 = ROOT / 'ui' / 'map3d'
SRC = {f.name: f.read_text('utf-8') for f in M3.glob('*.js')}
KINDS = {'shallow1': 1, 'shallow2': 2, 'water': 3, 'rural': 4, 'farm': 5, 'wetland': 6, 'town': 7, 'sand': 8, 'park': 9,
         'river': 10, 'runway': 11, 'minor': 20, 'street': 21, 'main': 22, 'motorway': 23, 'rail': 24, 'building': 30}


def load_tool():
    spec = importlib.util.spec_from_file_location('gen_minimap', ROOT / 'tools' / 'gen_minimap.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse(b):
    """minimap.bin as data.js parseMinimap reads it: {(col, row): {kind: [[ring (n, 2) array, ...], ...]}, heights}"""
    assert b[:4] == b'SGMM'
    ver, ns = struct.unpack_from('<HI', b, 4)
    assert ver == 1
    o, out, heights = 10, {}, []
    for _ in range(ns):
        col, row, nl = struct.unpack_from('<hhH', b, o)
        o += 6
        sq = out.setdefault((col, row), {})
        for _ in range(nl):
            kind, npoly = struct.unpack_from('<BI', b, o)
            o += 5
            polys = sq.setdefault(kind, [])
            for _ in range(npoly):
                nr = b[o]
                o += 1
                rings = []
                for _ in range(nr):
                    m = struct.unpack_from('<H', b, o)[0]
                    o += 2
                    d = np.frombuffer(b, '<i2', 2 * m, o).reshape(m, 2).astype(np.int64)
                    o += 4 * m
                    rings.append((np.cumsum(d, 0) + [col * 4096, row * 4096]) / 4.0)
                polys.append(rings)
                if kind == KINDS['building']:
                    h, base = struct.unpack_from('<Hh', b, o)
                    o += 4
                    heights.append((h / 10, base / 10))
    assert o == len(b), 'trailing bytes'
    return out, heights


MM_RAW = gzip.decompress((MAP / 'minimap.bin.gz').read_bytes())
MM, HEIGHTS = parse(MM_RAW)


def raster(sq, kinds, x0, y0, mpp=0.5, size=1024):
    n = int(size / mpp)
    im = Image.new('1', (n, n), 0)
    dr = ImageDraw.Draw(im)
    for k in kinds:
        for rings in sq.get(KINDS[k], []):
            for i, r in enumerate(rings):
                dr.polygon([((x - x0) / mpp, (y0 + size - y) / mpp) for x, y in r], fill=1 if i == 0 else 0)
    return np.array(im, bool)


class MinimapFile(unittest.TestCase):
    def test_whole_map(self):
        self.assertEqual(len(MM), 504)                                    # 24 x 21 squares of 1024 m
        cols = {c for c, r in MM}
        rows = {r for c, r in MM}
        self.assertEqual((min(cols), max(cols), min(rows), max(rows)), (-14, 6, -11, 12))
        count = {k: sum(len(s.get(v, [])) for s in MM.values()) for k, v in KINDS.items()}
        for k in KINDS:
            self.assertGreater(count[k], 0, k)
        self.assertGreater(count['building'], 25000)
        self.assertGreater(count['street'], 1500)
        self.assertLess(len((MAP / 'minimap.bin.gz').read_bytes()), 2400 * 1024)

    def test_building_heights(self):
        h = np.array([a for a, b in HEIGHTS])
        self.assertGreater((h >= 10).mean(), 0.3)
        self.assertLess(h.max(), 420)                                     # the tallest tower, not a stray vertex
        self.assertGreater(h.max(), 200)

    def test_downtown_has_its_towers_and_roads(self):
        sq = MM[(-1, -1)]                                                 # Vice City downtown: x -1024..0, y -1024..0
        self.assertGreater(len(sq[KINDS['building']]), 600)
        for k in ('motorway', 'main', 'street', 'rail', 'river'):
            self.assertIn(KINDS[k], sq, k)

    def test_no_building_on_a_road(self):
        """In the city the buildings and the streets never share ground. Left out of this check: motorways and rail (a
        flyover may pass over a roof) and the service lanes (a hotel's drive or a car park's ramp runs under a canopy,
        and the game's own map draws it so)."""
        for key in ((-1, -1), (-2, -1), (-1, 0), (0, -1), (1, 1), (-3, 3), (-7, 3)):
            sq = MM[key]
            x0, y0 = key[0] * 1024, key[1] * 1024
            B = raster(sq, ['building'], x0, y0)
            R = raster(sq, ['street', 'main'], x0, y0)
            if B.sum() < 1000:
                continue
            self.assertLess((B & R).sum() / B.sum(), 0.01, key)          # (the shared edge pixels are most of it)

    def test_roads_have_width(self):
        """roads are areas at their real width (not centre lines): a downtown street is several metres across"""
        sq = MM[(-1, -1)]
        R = raster(sq, ['street', 'main'], -1024, -1024)
        # most road pixels have a road pixel 2 m (4 px) away on both sides along x or y
        inner = R[4:-4, 4:-4] & ((R[:-8, 4:-4] & R[8:, 4:-4]) | (R[4:-4, :-8] & R[4:-4, 8:]))
        self.assertGreater(inner.sum() / max(1, R[4:-4, 4:-4].sum()), 0.5)


class Tool(unittest.TestCase):
    def test_round_trip(self):
        gm = load_tool()
        src = {'tiles': {'s01w01': {'box': [-1024, -1024, 0, 0], 'areas': {'town': [[[-1000.0, -1000.0, -10.0, -1000.0, -10.0, -10.0, -1000.0, -10.0]]],
                                                                          'street': [[[-500.0, -900.0, -490.0, -900.0, -490.0, -100.0, -500.0, -100.0]]]},
                                    'buildings': [[[[-300.0, -300.0, -280.0, -300.0, -280.0, -280.0, -300.0, -280.0],
                                                    [-295.0, -295.0, -290.0, -295.0, -290.0, -290.0, -295.0, -290.0]], 54.3, 2.1]]}}}
        raw, stats = gm.build(src)
        out, hs = parse(raw)
        self.assertEqual(stats, {'town': 1, 'street': 1, 'building': 1})
        sq = out[(-1, -1)]
        self.assertEqual(sq[KINDS['street']][0][0].tolist(), [[-500, -900], [-490, -900], [-490, -100], [-500, -100]])
        self.assertEqual(len(sq[KINDS['building']][0]), 2)                 # the hole kept
        self.assertEqual(hs, [(52.2, 2.1)])                                # height over the base, base z

    def test_no_occluder_footprints(self):
        self.assertFalse((MAP / 'footprints.bin.gz').exists())
        tool = (ROOT / 'tools' / 'gen_map3d.py').read_text('utf-8')
        self.assertNotIn("footprints.bin.gz')", tool)
        self.assertNotIn('def footprints(', tool)


class Page(unittest.TestCase):
    def test_map_look_draws_the_game_shapes(self):
        p = SRC['paint.js']
        self.assertIn('function paintMinimap(ctx, mm, q, one, night, blocks)', p)
        self.assertIn('if (!terrain && P.mm) {', p)
        self.assertNotIn('P.fp', p)
        for f in ('scene.js', 'flat.js'):
            self.assertIn('P.mm = (await opts.loadMinimap?.()) || null', SRC[f], f)
            self.assertNotIn('loadFootprints', SRC[f], f)
        self.assertIn('loadMinimap: () => loadMinimap(B)', SRC['map3d.js'])
        self.assertNotIn('footprints.bin', SRC['data.js'])

    def test_3d_buildings_are_the_game_outlines(self):
        sc = SRC['scene.js']
        self.assertIn('function mmBuildingsFor(key)', sc)
        self.assertIn('THREE.ShapeUtils.triangulateShape(contour, holes)', sc)
        self.assertIn('Math.max(0, heightAt(cx, cy)) * MAP_ZK', sc)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_page_parser_agrees(self):
        js = """
import {readFileSync} from 'fs'; import {gunzipSync} from 'zlib';
const {parseMinimap, MM_KIND} = await import(%s);
const b = gunzipSync(readFileSync(%s));
const mm = parseMinimap(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
const sq = mm.squares.get('-1_-1');
console.log(JSON.stringify({n: mm.n, squares: mm.squares.size, kind: MM_KIND, bld: sq.bld.polys.length, street: sq.kinds.get(MM_KIND.street).polys.length}));
""" % (json.dumps((M3 / 'data.js').as_uri()), json.dumps(str(MAP / 'minimap.bin.gz')))
        r = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertEqual(o['kind'], KINDS)
        self.assertEqual(o['squares'], len(MM))
        self.assertEqual(o['n'], sum(len(p) for s in MM.values() for p in s.values()))
        self.assertEqual(o['bld'], len(MM[(-1, -1)][KINDS['building']]))
        self.assertEqual(o['street'], len(MM[(-1, -1)][KINDS['street']]))


if __name__ == '__main__':
    unittest.main()
