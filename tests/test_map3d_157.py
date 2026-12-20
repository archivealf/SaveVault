"""1.57.0, the Leonida 3D map (ui/map3d/, the Teleport tab; savegarage.dev/map will load the same folder): the data
tools/gen_map3d.py writes (ui/map/map3d.json: each place's level, the interiors and their floors), the map's own rules
(ui/map3d/model.js) and data readers (ui/map3d/data.js) run under Node, the higher-detail tile format both ways, the map
art manifests it reads, its texts in all 14 languages, and the rules it keeps: one folder with no outside imports, no
WebAssembly, workers or eval, no inline styles, no outside map site named, and the size budgets."""
import gzip
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'engine'))
import gen_map3d as gm                                          # noqa: E402

MAP, M3 = ROOT / 'ui' / 'map', ROOT / 'ui' / 'map3d'
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
J = json.loads((MAP / 'map3d.json').read_text('utf-8'))


def node(js, stdin=''):
    res = subprocess.run(['node', '--input-type=module', '-e', js], input=stdin, capture_output=True, text=True, timeout=120)
    if res.returncode:
        raise AssertionError(res.stderr[-3000:])
    return json.loads(res.stdout)


def mod(name):
    return json.dumps((M3 / name).as_uri())


class Data(unittest.TestCase):
    """ui/map/map3d.json, as tools/gen_map3d.py writes it from the bundled map data."""
    def test_up_to_date(self):
        for f, h in J['sources'].items():
            self.assertEqual(gm.sha(MAP / f), h, '%s changed: run python3 tools/gen_map3d.py' % f)

    def test_format_and_grid(self):
        self.assertEqual(J['format'], 'sg-map3d/1')
        g, G = J['grid'], gm.read_ground()
        self.assertEqual((g['size'], g['x0'] % 1024, g['y1'] % 1024), (1024, 0, 0))   # the game model tiles' cells
        self.assertLessEqual(g['x0'], G['x_min'])
        self.assertGreaterEqual(g['x0'] + g['cols'] * 1024, G['x_min'] + 8 * G['w'])
        self.assertGreaterEqual(g['y1'], G['y_max'])
        self.assertLessEqual(g['y1'] - g['rows'] * 1024, G['y_max'] - 8 * G['h'])
        self.assertEqual((J['floorM'], J['floorsMin']), (4.0, 2))

    def test_a_level_for_every_place(self):
        n = 0
        for f in ('places.json', 'places-vehicles.json'):
            D = json.loads((MAP / f).read_text('utf-8'))
            for cat, P in D['pts'].items():
                self.assertEqual(len(J['levels'][cat]), len(P['id']), cat)
                self.assertTrue(set(J['levels'][cat]) <= set('sabf-'), cat)
                for i, (k, fl) in J['inside'].get(cat, {}).items():
                    pass
                n += len(P['id'])
        self.assertEqual(sum(J['counts'].values()), n)
        self.assertEqual(J['levels']['underwater'], 'b' * len(J['levels']['underwater']))   # the underwater discoveries
        self.assertGreater(J['counts']['a'], 300)
        self.assertGreater(J['counts']['f'], 100)

    def test_levels_follow_the_rules(self):
        """A sample recomputed: classify() on the ground grid, the terrain and the building boxes; 'f' only in an
        interior with two floors or more, its floor its 4 m band."""
        G, W = gm.read_ground(), gm.read_world()
        tops = gm.building_tops(W['buildings'], G)
        D = json.loads((MAP / 'places.json').read_text('utf-8'))
        I = J['interiors']
        for cat in ('flamingos', 'hoops', 'safes', 'meteorites', 'cards'):
            P, lv, ins = D['pts'][cat], J['levels'][cat], J['inside'].get(cat, {})
            for i in range(len(P['id'])):
                x, y, z = P['p'][3 * i:3 * i + 3]
                if str(i) in ins:
                    k, f = ins[str(i)]
                    b = I[k]
                    self.assertTrue(b[0] <= x <= b[2] and b[1] <= y <= b[3] and b[4] - 1 <= z <= b[5] + 1, (cat, i))
                    self.assertEqual(f, min(b[6] - 1, max(0, int((z - b[4]) // 4))), (cat, i))
                    if b[6] >= 2:
                        self.assertEqual(lv[i], 'f', (cat, i))
                        continue
                self.assertEqual(lv[i], gm.classify(x, y, z, G, W['terrain'], tops), (cat, i))

    def test_interiors(self):
        I = J['interiors']
        self.assertGreater(len(I), 1000)
        kinds = set(gm.INTERIOR_KINDS) if hasattr(gm, 'INTERIOR_KINDS') else {k for _, k in gm.KINDS} | {''}
        meta = json.loads((MAP / 'leonida.json').read_text('utf-8'))
        for b in I:
            x0, y0, x1, y1, z0, z1, floors, gf, kind, near = b
            self.assertTrue(x1 - x0 >= 4 and y1 - y0 >= 4 and z1 - z0 >= 2.2, b)
            self.assertLessEqual(abs(floors - max(1, (z1 - z0) / 4)), 0.55, b)   # 4 m bands: the export has no room heights
            self.assertTrue(0 <= gf < floors, b)
            self.assertIn(kind, kinds)
            self.assertTrue(0 <= near < len(meta['places']))
        self.assertEqual(I, sorted(I, key=lambda b: (b[0], b[1], b[4])))

    def test_kinds_from_names(self):
        self.assertEqual(gm.kind_of('dn19_off1b_roomshell_1'), 'off')
        self.assertEqual(gm.kind_of('bk04_apt1b_roomshell_sauna_corridor001'), 'apt')
        self.assertEqual(gm.kind_of('dn34_bnk1b_roomshell_4'), 'bank')
        self.assertEqual(gm.kind_of('int_abd_1_gfa_rt_1_shl'), '')
        self.assertEqual(gm.kind_of('int_barrier_shell'), '')                # 'bar' only as its own word


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Model(unittest.TestCase):
    """ui/map3d/model.js under Node, on the real places."""
    @classmethod
    def setUpClass(cls):
        js = """
import fs from 'node:fs';
const m = await import(%s);
const D = JSON.parse(fs.readFileSync(%s, 'utf8')), M3 = JSON.parse(fs.readFileSync(%s, 'utf8')), meta = JSON.parse(fs.readFileSync(%s, 'utf8'));
const PL = m.buildPlaces(D, null, M3);
const out = {};
out.n = PL.n; out.cats = PL.cats.length;
out.ids = PL.ids.length === new Set(PL.ids).size;
const g0 = PL.byId.get(String(D.pts.flamingos.id[0]));
out.flamingo = [PL.x[g0], PL.y[g0], PL.z[g0], PL.cats[PL.cat[g0]].id];
const found = new Set([PL.ids[g0], PL.ids[g0 + 1]]);
const C = m.counts(PL, found);
out.countFl = C.byId.get('flamingos'); out.groupColl = C.group.get('collectibles');
out.next = PL.ids[m.nextUnfound(PL, g0, 1, found)]; out.prev = PL.ids[m.nextUnfound(PL, g0, -1, found)];
const all = new Set(Array.from({length: PL.cats.find(c => c.id === 'murals').n}, (_, k) => PL.ids[PL.cats.find(c => c.id === 'murals').first + k]));
out.noneLeft = m.nextUnfound(PL, PL.cats.find(c => c.id === 'murals').first, 1, all);
out.tiers = [0, 0, 0]; for (let g = 0; g < PL.n; g++) out.tiers[PL.tier[g]]++;
const gu = PL.cats.find(c => c.id === 'underwater').first;
out.under = [m.onLevel(PL, gu, 'below'), m.onLevel(PL, gu, 'street'), m.onLevel(PL, gu, 'all')];
const gf = Array.from({length: PL.n}, (_, g) => g).find(g => PL.lv[g] === 3);
out.floorOn = m.onLevel(PL, gf, {inner: PL.inner[gf], floor: PL.floor[gf]}) && !m.onLevel(PL, gf, {inner: PL.inner[gf], floor: PL.floor[gf] + 1});
out.floorLabels = [m.floorLabel([0,0,0,0,0,0,4,1], 1), m.floorLabel([0,0,0,0,0,0,4,1], 3), m.floorLabel([0,0,0,0,0,0,4,1], 0), m.floorLabel([0,0,0,0,0,0,5,3], 0)];
const ix = m.buildIndex(PL, meta, [{kind: 'spot', key: 's:1', label: 'Save spot: Slam Dunk', sub: 'West Leonida', x: 1, y: 2, id: 'x'}]);
const top = q => { const r = m.search(ix, q); return r.groups.map(g => [g.kind, g.items[0] && (g.items[0].label || g.items[0].key), g.items.length]); };
out.sVice = top('vice city'); out.sFlam = top('flamingo'); out.sXY = top('512, -88, 14'); out.sAcc = top('VÎCE CITY'); out.sTypo = top('flamngos');
out.sSpot = top('slam dunk'); out.sNone = m.search(ix, 'zzzqqq').total;
out.coords = [m.parseCoords('512 -88'), m.parseCoords('x 512 y -88 z 3'), m.parseCoords('hello'), m.parseCoords('99999 1')];
const v = {x: -1048.4, y: -552, dist: 1500, tilt: 45, bearing: 30.5, level: {inner: 12, floor: 2}, place: 'abc d', cats: ['flamingos', 'hoops'], style: 'map', night: true, flat: true};
out.hash = m.formatHash(v); out.back = m.parseHash('https://savegarage.dev/map' + out.hash);
out.hashSat = m.formatHash({x: 1, y: 2, dist: 3, tilt: 0, bearing: 0, level: 'below', style: 'sat'}); out.backSat = m.parseHash(out.hashSat);
out.bad = [m.parseHash(''), m.parseHash('#foo'), m.parseHash('#@a,b')];
out.exp = m.importFound(m.exportFound(found), PL).size; out.badImp = m.importFound('{"format":"x"}', PL);
out.clusters = m.cluster([{sx: 1, sy: 1, g: 1}, {sx: 5, sy: 9, g: 2}, {sx: 100, sy: 100, g: 3}], 64).map(c => [c.n, c.members]);
const a = {x: 0, y: 0, dist: 1000, tilt: 0, bearing: 350}, b = {x: 5000, y: 0, dist: 1000, tilt: 45, bearing: 10};
out.fly = [m.flyAt(a, b, 0), m.flyAt(a, b, 1), m.flyAt(a, b, 0.5).dist > 1000, m.flyAt(a, b, 0.5).bearing, m.flyMs(a, b), m.flyMs(a, a)];
out.clamp = m.clampCam({x: 1e6, y: -1e6, dist: 1, tilt: 89, bearing: -30}, [-10, -10, 10, 10], false);
out.clampLow = m.clampCam({x: 0, y: 0, dist: 500, tilt: 89, bearing: 0}, [-10, -10, 10, 10], true).tilt;
out.scale = [m.scaleBar(1), m.scaleBar(30)];
out.pose = m.camPose({x: 100, y: 200, dist: 1000, tilt: 90, bearing: 90});
console.log(JSON.stringify(out));
""" % (mod('model.js'), json.dumps(str(MAP / 'places.json')), json.dumps(str(MAP / 'map3d.json')), json.dumps(str(MAP / 'leonida.json')))
        cls.R = node(js)

    def test_places(self):
        D = json.loads((MAP / 'places.json').read_text('utf-8'))
        n = sum(len(P['id']) for c, P in D['pts'].items())
        self.assertEqual(self.R['n'], n)
        self.assertEqual(self.R['cats'], len([c for c in D['cats'] if c['group'] != 'spawns']))
        self.assertTrue(self.R['ids'])
        self.assertEqual(self.R['flamingo'][3], 'flamingos')
        self.assertAlmostEqual(self.R['flamingo'][0], D['pts']['flamingos']['p'][0], 2)

    def test_counts_and_unfound(self):
        self.assertEqual(self.R['countFl'], {'n': 125, 'found': 2})
        self.assertEqual(self.R['groupColl']['found'], 2)
        D = json.loads((MAP / 'places.json').read_text('utf-8'))
        ids = [str(i) for i in D['pts']['flamingos']['id']]
        self.assertEqual(self.R['next'], ids[2])                          # skips the found second one
        self.assertEqual(self.R['prev'], ids[-1])                         # wraps round
        self.assertIsNone(self.R['noneLeft'])

    def test_levels(self):
        t = self.R['tiers']
        self.assertTrue(t[0] > t[1] > 0 and t[2] > 0, t)
        self.assertEqual(self.R['under'], [True, False, True])
        self.assertTrue(self.R['floorOn'])
        self.assertEqual(self.R['floorLabels'], [{'key': 'Ground floor', 'n': None}, {'key': 'Floor {0}', 'n': 2},
                                                 {'key': 'Basement', 'n': None}, {'key': 'Basement {0}', 'n': 3}])

    def test_search(self):
        self.assertEqual(self.R['sVice'][0][:2], ['place', 'Vice City'])
        self.assertIn(['cat', 'Cocaine Flamingos'], [g[:2] for g in self.R['sFlam']])
        self.assertEqual(self.R['sXY'][0][0], 'coords')
        self.assertEqual(self.R['sAcc'][0][:2], ['place', 'Vice City'])     # accents and case ignored
        self.assertTrue(any(g[0] == 'cat' for g in self.R['sTypo']))      # a close spelling
        self.assertIn('spot', [g[0] for g in self.R['sSpot']])
        self.assertEqual(self.R['sNone'], 0)
        self.assertTrue(all(g[2] <= 8 for r in (self.R['sVice'], self.R['sFlam']) for g in r))
        self.assertEqual(self.R['coords'][:3], [{'x': 512, 'y': -88, 'z': None}, {'x': 512, 'y': -88, 'z': 3}, None])
        self.assertIsNone(self.R['coords'][3])

    def test_deep_links(self):
        self.assertEqual(self.R['hash'], '#@-1048,-552,1500,45,30.5&lv=f:12:2&p=abc%20d&c=flamingos,hoops&s=night&d=2')
        b = self.R['back']
        self.assertEqual((b['x'], b['y'], b['dist'], b['tilt'], b['bearing']), (-1048, -552, 1500, 45, 30.5))
        self.assertEqual((b['level'], b['place'], b['cats'], b['style'], b['night'], b['flat']),
                         ({'inner': 12, 'floor': 2}, 'abc d', ['flamingos', 'hoops'], 'map', True, True))
        self.assertEqual(self.R['hashSat'], '#@1,2,3,0,0&lv=below')
        self.assertEqual((self.R['backSat']['style'], self.R['backSat']['level']), ('sat', 'below'))
        self.assertEqual(self.R['bad'], [None, None, None])

    def test_found_files(self):
        self.assertEqual(self.R['exp'], 2)
        self.assertIsNone(self.R['badImp'])

    def test_clusters_and_camera(self):
        self.assertEqual(self.R['clusters'], [[2, [1, 2]], [1, [3]]])
        f0, f1, rises, mid, ms, ms0 = self.R['fly']
        self.assertEqual((f0['x'], f1['x'], f1['tilt'], round(f1['bearing']) % 360), (0, 5000, 45, 10))
        self.assertTrue(rises)                                             # up, over, down
        self.assertAlmostEqual(mid % 360, 0, 3)                            # the short way round
        self.assertTrue(600 <= ms0 <= ms <= 1200)
        self.assertEqual(self.R['clamp'], {'x': 10, 'y': -10, 'dist': 60, 'tilt': 75, 'bearing': 330})
        self.assertEqual(self.R['clampLow'], 85)
        self.assertEqual([s['label'] for s in self.R['scale']], ['100 m', '2 km'])
        e = self.R['pose']['eye']
        self.assertAlmostEqual(e[0], 100 - 1000, 3)                        # bearing 90: looking east, from the west
        self.assertAlmostEqual(e[1], 200, 3)


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Tiles(unittest.TestCase):
    """The higher-detail tile (TILE in tools/gen_map3d.py) written by Python and read by data.js, and the same square
    built from the bundled data (localTile)."""
    def test_python_tile_reads_in_the_page(self):
        import numpy as np
        n = 129
        ground = np.linspace(-20, 80, n * n).reshape(n, n)
        water = np.full((n, n), np.nan)
        water[:10, :] = 0.0
        bld = [(-2000.5, 1000.25, 3.0, 22.5, 30.0, 12.5, 0.5), (-1900.0, 900.0, -1.0, 4.0, 8.0, 8.0, math.pi + 0.25)]
        raw = gm.pack_tile(7, 9, -2048, 1024, ground, water, bld)
        back = gm.unpack_tile(raw)
        self.assertEqual((back['col'], back['row'], back['n']), (7, 9, 129))
        js = """
import fs from 'node:fs';
const m = await import(%s);
const b = fs.readFileSync(0); const t = m.decodeTile(b.buffer.slice(b.byteOffset, b.byteOffset + b.length));
console.log(JSON.stringify({col: t.col, row: t.row, x0: t.x0, y1: t.y1, n: t.n, g: [t.ground[0], t.ground[t.n * t.n - 1]], w: [t.water[0], Number.isNaN(t.water[20 * 129])],
  b: Array.from({length: t.bld.n}, (_, i) => [t.bld.x[i], t.bld.y[i], t.bld.base[i], t.bld.h[i], t.bld.l[i], t.bld.w[i], t.bld.yaw[i]])}));
""" % mod('data.js')
        res = subprocess.run(['node', '--input-type=module', '-e', js], input=raw, capture_output=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr[-2000:])
        r = json.loads(res.stdout)
        self.assertEqual((r['col'], r['row'], r['x0'], r['y1'], r['n']), (7, 9, -2048, 1024, 129))
        self.assertAlmostEqual(r['g'][0], -20, 1)
        self.assertAlmostEqual(r['g'][1], 80, 1)
        self.assertEqual(r['w'], [0, True])
        for got, want in zip(r['b'], bld):
            for a, b in zip(got[:6], want[:6]):
                self.assertAlmostEqual(a, b, 1)
            self.assertAlmostEqual(got[6], want[6] % math.pi, 1)

    def test_local_tile(self):
        js = """
import fs from 'node:fs'; import zlib from 'node:zlib';
const m = await import(%s);
const buf = f => { const b = zlib.gunzipSync(fs.readFileSync(f)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const B = {ground: m.parseGround(buf(%s)), world: m.parseWorld(buf(%s)), grid: JSON.parse(fs.readFileSync(%s, 'utf8')).grid};
const col = Math.floor((-1100 - B.grid.x0) / 1024), row = Math.floor((B.grid.y1 - (-500)) / 1024);
const t = m.localTile(B, col, row);
let wet = 0; for (const v of t.water) if (!Number.isNaN(v)) wet++;
const sea = m.localTile(B, 0, B.grid.rows - 1); let seaWet = 0; for (const v of sea.water) if (!Number.isNaN(v)) seaWet++;
const k = 64 * 129 + 64, x = t.x0 + 4 + 8 * 64, y = t.y1 - 4 - 8 * 64;
console.log(JSON.stringify({n: t.n, len: t.ground.length, bld: t.bld.n, wet, seaWet, mid: t.ground[k], cell: m.cellAt(B.ground, x, y), finite: t.ground.every(Number.isFinite)}));
""" % (mod('data.js'), json.dumps(str(MAP / 'ground.bin.gz')), json.dumps(str(MAP / 'world.bin.gz')), json.dumps(str(MAP / 'map3d.json')))
        r = node(js)
        self.assertEqual((r['n'], r['len']), (129, 129 * 129))
        self.assertTrue(r['finite'])
        self.assertGreater(r['bld'], 100)                                 # Vice City
        self.assertGreater(r['wet'], 0)
        self.assertEqual(r['seaWet'], 129 * 129)                           # the open sea, south-west
        if r['cell'] and r['cell']['street'] is not None:
            self.assertAlmostEqual(r['mid'], r['cell']['street'], 1)


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Art(unittest.TestCase):
    """The map art manifests data.js reads (the game's own models and pictures on the Save Garage assets site)."""
    def test_manifests(self):
        js = """
const m = await import(%s);
const grid = {x0: -10240, y1: 10240, size: 1024, cols: 13, rows: 18};
const base = 'https://savegarage.dev/assets3d/map/manifest.json';
const old = m.parseArt({format: 'savegarage-map/1', tiles: [{file: 'slod4/a.glb', box: [-1024, -1024, 0, 0]}, {file: '../x.glb', box: [0, 0, 1, 1]}, {file: 'b.exe', box: [0, 0, 1, 1]}]}, base, grid);
const ours = m.parseArt({format: 'sg-mapart/1', tiles: [{tier: 'overview', file: 'o/1.glb', box: [0, 0, 1024, 1024]}, {tier: 'near', file: 'n/1.glb', box: [0, 0, 1024, 1024]}],
  satellite: {path: 'sat/{z}/{x}/{y}.webp', tile: 256, box: [-11264, -9216, 9216, 11264], zmin: 0, zmax: 7, rows: 'south-first'}}, base, grid);
const game = m.parseArt({chunks: [{tier: 'slod4', file: 'tiles/slod4/c.glb', cell: [-1024, -1024, 0, 0]}, {tier: 'slod3', file: 'tiles/slod3/c.glb', cell: [-1024, -1024, 0, 0]}, {tier: 'slod2', file: 'tiles/slod2/c.glb', cell: [-1024, -1024, 0, 0]}]}, base, grid);
const none = m.parseArt({tiles: []}, base, grid);
const glb = (ext) => { const j = new TextEncoder().encode(JSON.stringify({asset: {version: '2.0'}, extensionsRequired: ext})); const pad = (4 - j.length %% 4) %% 4;
  const b = new ArrayBuffer(20 + j.length + pad), dv = new DataView(b); dv.setUint32(0, 0x46546c67, true); dv.setUint32(4, 2, true); dv.setUint32(8, b.byteLength, true);
  dv.setUint32(12, j.length + pad, true); dv.setUint32(16, 0x4e4f534a, true); new Uint8Array(b, 20).set(j); new Uint8Array(b, 20 + j.length).fill(32); return b; };
const ok = e => { try { m.checkGlb(glb(e)); return true; } catch { return false; } };
console.log(JSON.stringify({old: [...old.overview.values()].map(t => [t.key, t.file]), oldN: old.overview.size,
  ours: [[...ours.overview.keys()], [...ours.near.keys()], ours.sat],
  game: [[...game.overview.values()].map(t => t.file), [...game.near.values()].map(t => t.file)], none,
  glb: [ok(['KHR_mesh_quantization', 'KHR_texture_transform']), ok(['KHR_draco_mesh_compression']), ok(['EXT_meshopt_compression'])]}));
""" % mod('data.js')
        r = node(js)
        self.assertEqual(r['old'], [['9_10', 'https://savegarage.dev/assets3d/map/slod4/a.glb']])   # cell (-1024..0, -1024..0)
        self.assertEqual(r['oldN'], 1)                                     # '..' and non-GLB files refused
        self.assertEqual(r['ours'][0], ['10_9'])
        self.assertEqual(r['ours'][1], ['10_9'])
        self.assertEqual(r['ours'][2]['path'], 'https://savegarage.dev/assets3d/map/sat/{z}/{x}/{y}.webp')
        self.assertTrue(r['ours'][2]['southFirst'])
        self.assertEqual(r['game'], [['https://savegarage.dev/assets3d/map/tiles/slod4/c.glb'], ['https://savegarage.dev/assets3d/map/tiles/slod2/c.glb']])
        self.assertIsNone(r['none'])
        self.assertEqual(r['glb'], [True, False, False])                   # no decoder that needs WebAssembly


class Texts(unittest.TestCase):
    """Every text the map shows, in all 14 languages, with no em dash."""
    def texts(self):
        src = (M3 / 'map3d.js').read_text('utf-8') + (M3 / 'model.js').read_text('utf-8')
        out = set(re.findall(r"\bt\('((?:[^'\\]|\\.)*)'", src))
        kinds = re.search(r'export const INTERIOR_KIND = \{(.*?)\};', src, re.S).group(1)
        out |= set(re.findall(r":\s*'([^']+)'", kinds))
        out |= {'Ground floor', 'Basement', 'Basement {0}', 'Floor {0}'}
        groups = re.search(r'const GROUP_NAME = \{(.*?)\};', src, re.S).group(1)
        out |= set(re.findall(r":\s*'([^']+)'", groups))
        return out

    def test_every_text_in_every_language(self):
        texts = self.texts()
        self.assertGreater(len(texts), 120)
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for t in texts:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('—', d[t], (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[t])), sorted(re.findall(r'\{\d\}', t)), (code, t))
        for t in texts:
            self.assertNotIn('—', t)

    def test_the_tab_help_too(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        help_ = re.search(r"function tpHelp\(\) \{\s*return '([^']+)';", js).group(1)
        for d in LANGS.values():
            self.assertTrue(d.get(help_))


class Rules(unittest.TestCase):
    FILES = sorted(M3.glob('*'))

    def test_one_folder_no_outside_imports(self):
        for f in self.FILES:
            if f.suffix != '.js':
                continue
            src = f.read_text('utf-8')
            for spec in re.findall(r"(?:from\s+|import\()\s*'([^']+)'", src):
                self.assertTrue(spec.startswith('./') or spec in ('three',) or spec.startswith('three/addons/'), (f.name, spec))
                if spec.startswith('./'):
                    self.assertTrue((M3 / spec[2:]).is_file(), (f.name, spec))
            self.assertNotRegex(src, r'WebAssembly\.|new Worker\(|\beval\(|new Function\(|document\.write', f.name)
            self.assertNotIn(' style="', src, f.name)
            self.assertNotIn('innerHTML = `<style', src, f.name)

    def test_no_outside_map_site_named(self):
        bad = re.compile(r'gtabase|gta6map|stateofleonida|state of leonida|tarkov|mapgenie|map genie|jeanropke|gtavimap|six\.mics|'
                         r'mic scripts|gta vi explorer|collectors map|streets ?gl|cesium|mapbox|maplibre|leaflet|openlayers', re.I)
        for f in self.FILES + [ROOT / 'tools' / 'gen_map3d.py', MAP / 'map3d.json']:
            self.assertIsNone(bad.search(f.read_text('utf-8')), f.name)

    def test_csp_unchanged(self):
        import models3d
        html = (ROOT / 'ui' / 'index.html').read_bytes()
        csp = models3d.page_csp(html, {})
        self.assertIn("worker-src 'none'", csp)
        self.assertNotIn('wasm', csp)
        self.assertIn(b'<link rel="stylesheet" href="map3d/map3d.css" data-lm3-css>', html)

    def test_budgets(self):
        js = sum(len(gzip.compress(f.read_bytes(), 9)) for f in M3.glob('*.js')) + len(gzip.compress((M3 / 'map3d.css').read_bytes(), 9))
        self.assertLess(js, 120 * 1024, js)                               # the map's code, compressed
        first = sum((MAP / f).stat().st_size for f in ('world.bin.gz', 'gamemap.bin.gz'))
        first += sum(len(gzip.compress((MAP / f).read_bytes(), 9)) for f in ('leonida.json', 'map3d.json', 'places.json'))
        first += len(gzip.compress((ROOT / 'ui' / 'vendor' / 'three' / 'build' / 'three.module.min.js').read_bytes(), 9))
        self.assertLess(first + js, 3 * 1024 * 1024, first + js)           # the first usable view: at most 3 MB

    def test_no_drawn_boxes(self):
        """1.57.0 (owner): our 8 m boxes are data only (levels, picking), never drawn; the city is the game's own models
        and its picture draped on the terrain; no storey lines; the models' own ground gives way to the picture."""
        src = (M3 / 'scene.js').read_text('utf-8')
        self.assertNotIn('rebuildBuildings', src)
        self.assertNotIn('vH / 4.0', src)
        self.assertNotIn('BoxGeometry(1, 1, 1).translate', src)
        self.assertIn('function dropGround(m, dry)', src)
        self.assertIn("opts.nearArt === true", src)                       # the close game tier only when asked

    def test_tile_manifest_paths(self):
        src = (M3 / 'data.js').read_text('utf-8')
        self.assertIn("export const TILE_FORMAT = 'sg-map3d-tiles/1';", src)
        self.assertIn(r"/^l0\/\{c\}_\{r\}\.\{h\}\.bin\.gz$/", src)
        tool = (ROOT / 'tools' / 'gen_map3d.py').read_text('utf-8')
        self.assertIn("'lod0': {'n': n, 'cell': 8, 'path': 'l0/{c}_{r}.{h}.bin.gz'}", tool)


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class ArtFormats(unittest.TestCase):
    """The map art as it is staged and hosted: tiles/manifest.json (sg-slod-tiles/1, cells in map metres) and
    sat/meta.json (sg-sat/1)."""
    def test_slod_tiles_and_sat(self):
        js = """
const m = await import(%s);
const grid = {x0: -10240, y1: 10240, size: 1024, cols: 13, rows: 18};
const t = m.parseArt({format: 'sg-slod-tiles/1', tiles: [
  {key: '-1_0', tier: 'slod4', ix: -1, iy: 0, file: 'slod4/c_-1_0.glb', cell: [-1024, 0, 0, 1024]},
  {key: '-1_0', tier: 'slod3', ix: -1, iy: 0, file: 'slod3/c_-1_0.glb', cell: [-1024, 0, 0, 1024]}]}, 'https://x.test/assets3d/map/tiles/manifest.json', grid);
const sat = m.parseSat({format: 'sg-sat/1', x0: -20480, y1: 16384, side: 32768, tile: 256, minZoom: 0, maxZoom: 7, url: '{z}/{x}/{y}.webp', sea: '#265c78'},
  'https://x.test/assets3d/map/sat/meta.json');
const bad = [m.parseSat({format: 'sg-sat/1', x0: 0, y1: 0, side: 1, tile: 256, minZoom: 0, maxZoom: 7, url: '../{z}.webp'}, 'https://x.test/a/'), m.parseSat({format: 'x'}, 'https://x.test/a/')];
console.log(JSON.stringify({ov: [...t.overview.values()].map(x => [x.key, x.file]), near: [...t.near.values()].map(x => [x.key, x.file]), sat, bad}));
""" % mod('data.js')
        r = node(js)
        self.assertEqual(r['ov'], [['9_9', 'https://x.test/assets3d/map/tiles/slod4/c_-1_0.glb']])     # x -1024..0, y 0..1024
        self.assertEqual(r['near'], [['9_9', 'https://x.test/assets3d/map/tiles/slod3/c_-1_0.glb']])
        self.assertEqual(r['sat']['path'], 'https://x.test/assets3d/map/sat/{z}/{x}/{y}.webp')
        self.assertEqual(r['sat']['box'], [-20480, -16384, 12288, 16384])
        self.assertEqual((r['sat']['zmin'], r['sat']['zmax'], r['sat']['sea'], r['sat']['southFirst']), (0, 7, '#265c78', False))
        self.assertEqual(r['bad'], [None, None])

    def test_the_staged_art_reads(self):
        d = pathlib.Path('/home/helm/sandbox/gamefiles/web3d/state/mapart157')
        if not (d / 'tiles' / 'manifest.json').is_file():
            self.skipTest('no staged map art here')
        js = """
import fs from 'node:fs';
const m = await import(%s);
const grid = JSON.parse(fs.readFileSync(%s, 'utf8')).grid;
const a = m.parseArt(JSON.parse(fs.readFileSync(%s, 'utf8')), 'https://x.test/map/tiles/manifest.json', grid);
console.log(JSON.stringify({ov: a.overview.size, near: a.near.size}));
""" % (mod('data.js'), json.dumps(str(MAP / 'map3d.json')), json.dumps(str(d / 'tiles' / 'manifest.json')))
        r = node(js)
        self.assertGreater(r['ov'], 150)
        self.assertGreater(r['near'], 150)


class DevArt(unittest.TestCase):
    """SAVEGARAGE_MAP_ART_DIR (development only): a staged map art folder served at /mapart/ from the app's own address;
    without it /mapart/ is not there."""
    def get(self, path):
        import email.message
        import io
        import app
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
        h.requestline = 'GET %s HTTP/1.1' % path
        h.headers = email.message.Message()
        h.headers['Host'] = 'localhost'
        h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
        h.do_GET()
        head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
        return int(head.split()[1]), head, body

    def test_off_by_default(self):
        import app
        from unittest.mock import patch
        with patch.object(app, 'MAP_ART_DIR', None):
            self.assertEqual(self.get('/mapart/tiles/manifest.json')[0], 404)
            self.assertNotIn(b'mapArt', self.get('/api/models3d')[2])

    def test_served_when_set(self):
        import tempfile
        import app
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp) / 'art'
            (d / 'tiles').mkdir(parents=True)
            (d / 'tiles' / 'manifest.json').write_text('{"format": "sg-slod-tiles/1"}')
            (d / 'secret.txt').write_text('no')
            (pathlib.Path(tmp) / 'outside.json').write_text('{}')
            with patch.object(app, 'MAP_ART_DIR', d.resolve()):
                code, head, body = self.get('/mapart/tiles/manifest.json')
                self.assertEqual((code, json.loads(body)['format']), (200, 'sg-slod-tiles/1'))
                self.assertIn(b'application/json', head)
                self.assertEqual(self.get('/mapart/secret.txt')[0], 404)              # only the art's file types
                self.assertEqual(self.get('/mapart/../outside.json')[0], 404)         # nothing outside the folder
                self.assertEqual(self.get('/mapart/%2e%2e/outside.json')[0], 404)
                self.assertIn(b'"mapArt": "/mapart/"', self.get('/api/models3d')[2])


def _playwright():
    try:
        import playwright.sync_api                                     # noqa: F401
        return pathlib.Path('/usr/bin/chromium').is_file()
    except ImportError:
        return False


@unittest.skipUnless(_playwright() and shutil.which('node'), 'playwright and chromium are not installed')
class Page(unittest.TestCase):
    """The map in a browser (headless Chromium): Hide all unticks every category and leaves nothing shown, whatever the
    host carried over; Show all ticks them again."""
    def test_hide_all_and_show_all(self):
        import http.server
        import tempfile
        import threading
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp:
            (pathlib.Path(tmp) / 'ui').symlink_to(ROOT / 'ui')
            (pathlib.Path(tmp) / 'page.html').write_text("""<!doctype html><meta charset="utf-8">
<script type="importmap">{"imports": {"three": "./ui/vendor/three/build/three.module.min.js", "three/addons/": "./ui/vendor/three/examples/jsm/"}}</script>
<div id="h" style="position:absolute;inset:0"></div>
<script type="module">
import {createMap3d} from './ui/map3d/map3d.js';
window.got = [];
window.ctl = await createMap3d(document.getElementById('h'), {dataBase: 'ui/map/', mode: 'app', on: new Set(['flamingos', 'hoops', 'cards', 'meteorites']),
  onFilters: s => window.got.push([...s]), spots: [{id: 's1', label: 'Save spot 1', sub: 'Vice City', x: -1000, y: -300, z: 5}]});
window.ctl.setNow({x: -1100, y: -350, z: 5});
window.ready = true;
</script>""")
            handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=tmp, **k)
            srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as p:
                    b = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
                    pg = b.new_page(viewport={'width': 1280, 'height': 800})
                    pg.goto('http://127.0.0.1:%d/page.html' % srv.server_address[1])
                    pg.wait_for_function('window.ready === true', timeout=90000)
                    checked = "[...document.querySelectorAll('.lm3-tree input:checked')].length"
                    self.assertGreater(pg.evaluate(checked), 0)
                    self.assertIn('_spots', pg.evaluate("[...document.querySelectorAll('.lm3-tree [data-cat-on]')].map(i => i.dataset.catOn)"))
                    pg.click('[data-act=all-off]')
                    pg.wait_for_timeout(300)
                    # the host's own marks are in the list and go too
                    self.assertEqual(pg.evaluate("[...document.querySelectorAll('.lm3-tspot, .lm3-tnow')].filter(e => !e.hidden).length"), 0)
                    self.assertEqual(pg.evaluate(checked), 0)
                    self.assertEqual(pg.evaluate("[...document.querySelectorAll('.lm3-tree input')].filter(i => i.indeterminate).length"), 0)
                    self.assertEqual(pg.evaluate("document.querySelector('.lm3-shown').textContent"), '0 shown')
                    self.assertEqual(pg.evaluate('window.got.at(-1)'), [])
                    pg.click('[data-act=all-on]')
                    pg.wait_for_timeout(300)
                    groups = pg.evaluate("[...document.querySelectorAll('.lm3-tree [data-group-on]')].map(i => [i.dataset.groupOn, i.checked])")
                    self.assertTrue(all(c for g, c in groups if g != 'spawns'), groups)
                    self.assertNotIn('0 shown', pg.evaluate("document.querySelector('.lm3-shown').textContent"))
                    self.assertTrue(pg.evaluate("document.querySelector('[data-cat-on=_spots]').checked && document.querySelector('[data-cat-on=_now]').checked"))
                    b.close()
            finally:
                srv.shutdown()


if __name__ == '__main__':
    unittest.main()
