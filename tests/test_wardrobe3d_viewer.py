# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's 3D stage (lane A; ui/wardrobe/CONTRACT.md "viewer.js"): ui/wardrobe/viewer.js and its private
parts (avatar-stream.js: tiers, HD order, the abortable fetch queue, the byte-bounded cache, the frame slicer;
viewer-hair.js: strand hair as width-true shaded ribbons; viewer-look.js: normal map convention, skin light, seam
normals, cross-fades; viewer-camera.js: presets from the bones, eased orbit moves) and the Viewer class additions in
ui/viewer3d.js (culling that rewrites one index in place, copies that share a kept model's buffers, the base swapped
for another tier on the same skeleton, render on demand). The JavaScript runs in Node with the page's own three.js
(ui/vendor/three) where it needs real geometry; no DOM, no WebGL."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
WD = UI / 'wardrobe'
NODE = shutil.which('node')
MINE = ['viewer.js', 'avatar-stream.js', 'viewer-hair.js', 'viewer-look.js', 'viewer-camera.js']
EM = '—'


def node(script, cwd=None):
    # --preserve-symlinks: three.js's add-ons (linked into the sandbox) find the sandbox's 'three'
    r = nodescript.run([NODE, '--preserve-symlinks', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=120, cwd=cwd)
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


def url(name):
    return json.dumps((WD / name).as_uri())


class Sandbox:
    """a folder where `import 'three'` is the page's vendored three.js, and viewer3d.js can be imported as is"""
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        t = d / 'node_modules' / 'three'
        t.mkdir(parents=True)
        (t / 'build').symlink_to(UI / 'vendor' / 'three' / 'build')
        (t / 'examples').symlink_to(UI / 'vendor' / 'three' / 'examples')
        (t / 'package.json').write_text(json.dumps({'name': 'three', 'type': 'module', 'exports': {
            '.': './build/three.module.min.js', './addons/*': './examples/jsm/*'}}), 'utf-8')
        (d / 'package.json').write_text('{"type": "module"}', 'utf-8')
        (d / 'vendor').mkdir()
        (d / 'vendor' / 'meshoptimizer').symlink_to(UI / 'vendor' / 'meshoptimizer')
        (d / 'viewer3d.js').write_text((UI / 'viewer3d.js').read_text('utf-8'), 'utf-8')
        self.dir = d
        return d

    def __exit__(self, *a):
        self.tmp.cleanup()


class Files(unittest.TestCase):
    def test_lane_files_keep_the_rules(self):
        for name in MINE:
            src = (WD / name).read_text('utf-8')
            with self.subTest(name):
                self.assertTrue(src.startswith('// Save Garage - Copyright (C) 2026 NotHGM'))
                self.assertNotRegex(src, r'(?m)^\s*import\s', 'only import() inside functions')
                self.assertNotRegex(src, r'\bnew\s+(Shared)?Worker\b|serviceWorker|WebAssembly|\beval\s*\(|new\s+Function\b')
                self.assertNotIn(EM, src)
                self.assertRegex(src, r"export const LANE = 'A'")
        css = (WD / 'viewer.css').read_text('utf-8')
        self.assertNotIn(EM, css)
        css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
        # logical properties only (Arabic mirrors by itself)
        self.assertNotRegex(css, r'(?<![-\w])(left|right|margin-left|margin-right|padding-left|padding-right|text-align:\s*(left|right))\s*:')
        for sel in re.findall(r'(?:^|[{}])\s*([^{}]+?)\s*\{', css):
            if sel.startswith('@'):
                continue
            for part in sel.split(','):
                part = part.strip()
                if part and not part.startswith(('from', 'to', '[dir')):
                    self.assertTrue(part.startswith('.wdx'), part)

    def test_private_parts_are_loaded_by_the_module_only(self):
        js = (WD / 'viewer.js').read_text('utf-8')
        for name in MINE[1:]:
            self.assertIn(f"import(`./{name}${{v}}`)", js)
        for f in WD.glob('*.js'):
            if f.name in MINE:
                continue
            src = f.read_text('utf-8')
            for name in MINE[1:]:
                self.assertNotIn(name, src, f'{f.name} must not reach lane A\'s private {name}')

    def test_old_views_unchanged_by_default(self):
        """the Viewer's new options are off unless asked: the old Outfit editor and the Garage draw as before"""
        js = (UI / 'viewer3d.js').read_text('utf-8')
        self.assertIn("hair = null, onDemand = false, onTick = null, backdropButton = true, backdropAuto = true} = {}) {", js)
        # lane B owns the backdrop in the new editor: the room is there for it, without the view's own button
        wjs = (WD / 'viewer.js').read_text('utf-8')
        self.assertIn("backdrop: 'wardrobe', backdropButton: false, backdropAuto: false", wjs)
        self.assertIn("if (!this.bdOwnButton || !this.bd?.kind", js)
        self.assertIn("(!this.bdAuto && !this.bdWanted)", js)
        self.assertIn("if (this.onDemand) { this.dirty = true; this.wake(); return; }", js)
        self.assertIn('this.draw();', js)
        # Showroom keeps its own tick(): the new hook has another name
        self.assertIn('  tick() {', js)
        self.assertNotIn('this.tick = ', js)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Stream(unittest.TestCase):
    def test_tiers_and_order(self):
        out = node('''
const S = await import(%s);
const src = {web: {url: 'w.glb'}, hd: {url: 'h.glb'}, hdp: {url: 'hdp/p.glb'}};
console.log(JSON.stringify({
  web: S.tiersFor(src, 'web').map(x => x.tier), simple: S.tiersFor(src, 'simple').map(x => x.tier),
  hd: S.tiersFor(src, 'hd').map(x => x.tier), hdNoPlus: S.tiersFor(src, 'hd', {hdplus: false}).map(x => x.tier),
  hdOnly: S.tiersFor({web: {url: 'w'}, hd: {url: 'h'}}, 'hd').map(x => x.tier), none: S.tiersFor(null, 'hd'),
  order: S.hdOrder([{kind: 'hair'}, {kind: 'garment', id: 'small', area: 0.2}, {kind: 'face'}, {kind: 'garment', id: 'big', area: 0.9}, {kind: 'base'}]).map(j => j.id || j.kind),
  green: ['characters/lucia/base.glb', 'characters/lucia/base.n1.glb', 'https://x/assets3d/hdp/wardrobe/lucia/a.glb', 'hd/characters/jason/base.glb', 'hd/wardrobe/x.glb?v=1'].map(S.greenUp),
  plus: [S.hdplusOk({}), S.hdplusOk({hdplus: {format: 'save-garage-hdplus/1'}}), S.hdplusOk({hdplus: {format: 'save-garage-hdplus/2'}})],
  covers: [S.covers('full'), S.covers('top'), S.covers('feet'), S.covers('')]}));''' % url('avatar-stream.js'))
        self.assertEqual(out['web'], ['web'])
        self.assertEqual(out['simple'], ['web'])
        self.assertEqual(out['hd'], ['web', 'hdp'], 'High shows the web file first, then HD+ where there is one')
        self.assertEqual(out['hdNoPlus'], ['web', 'hd'])
        self.assertEqual(out['hdOnly'], ['web', 'hd'])
        self.assertEqual(out['none'], [])
        self.assertEqual(out['order'], ['base', 'big', 'small', 'face', 'hair'])
        self.assertEqual(out['green'], [False, True, True, True, False])
        self.assertEqual(out['plus'], [True, True, False])
        self.assertEqual(out['covers'][0], ['top', 'bottom', 'outer', 'full'])
        self.assertEqual(out['covers'][2], ['feet'])
        self.assertEqual(out['covers'][3], [])

    def test_lru_bounded_by_bytes_and_pins(self):
        out = node('''
const S = await import(%s);
const gone = [];
const c = new S.ByteLRU(100, {onEvict: (v, k) => gone.push(k)});
c.set('a', 1, 40); c.set('b', 2, 40); c.pin('a'); c.get('b'); c.set('c', 3, 40);
const afterC = {keys: c.keys(), bytes: c.bytes, gone: [...gone]};
c.unpin('a'); c.set('d', 4, 50);
console.log(JSON.stringify({afterC, keys: c.keys(), bytes: c.bytes, gone, big: (c.set('e', 5, 500), c.has('e'))}));''' % url('avatar-stream.js'))
        self.assertEqual(out['afterC']['gone'], ['b'], 'b was the least recently used one not worn; a is pinned')
        self.assertEqual(out['afterC']['keys'], ['a', 'c'])
        self.assertEqual(out['gone'][:2], ['b', 'a'])
        self.assertLessEqual(out['bytes'], 100)
        self.assertFalse(out['big'], 'a file bigger than the whole cache is not kept')

    def test_queue_dedups_orders_limits_and_aborts(self):
        out = node('''
const S = await import(%s);
const started = [], resolvers = new Map(), aborted = [];
const fetch = (src, {signal}) => new Promise((res, rej) => {
  started.push(src.url);
  resolvers.set(src.url, () => res(new ArrayBuffer(src.size || 1)));
  signal.addEventListener('abort', () => { aborted.push(src.url); rej(Object.assign(new Error('a'), {name: 'AbortError'})); });
});
const q = S.createQueue({fetch, parallel: {web: 2, hd: 1}});
const tick = () => new Promise(r => setTimeout(r, 0));
const c1 = new AbortController(), c2 = new AbortController(), c3 = new AbortController();
const a1 = q.get({url: 'a', size: 5}, {priority: 5});
const a2 = q.get({url: 'a', size: 5}, {priority: 5});
const b = q.get({url: 'b'}, {priority: 9, signal: c1.signal}).catch(e => e.name);
const c = q.get({url: 'c'}, {priority: 1});
const h1 = q.get({url: 'h1'}, {tier: 'hd', signal: c2.signal}).catch(e => e.name);
const h2 = q.get({url: 'h2'}, {tier: 'hd', signal: c3.signal}).catch(e => e.name);
await tick();
const first = [...started];
c1.abort();                                   // b never started: dropped
c3.abort();                                   // h2 waits behind h1: dropped
const bErr = await b;
resolvers.get('a')(); const [x1, x2] = await Promise.all([a1, a2]);
await tick();
const second = [...started];
c2.abort();                                   // h1 running and nobody else wants it: stopped
const hErr = await h1;
resolvers.get('c')(); await c;
await tick();
console.log(JSON.stringify({first, second, bErr, same: x1 === x2, hErr, aborted, h2: await h2, stats: q.stats()}));''' % url('avatar-stream.js'))
        self.assertEqual(out['first'], ['h1', 'c', 'a'], 'priority order, 2 web and 1 hd at a time, one fetch for two askers')
        self.assertEqual(out['bErr'], 'AbortError')
        self.assertTrue(out['same'])
        self.assertNotIn('b', out['second'])
        self.assertNotIn('h2', out['second'])
        self.assertEqual(out['hErr'], 'AbortError')
        self.assertEqual(out['aborted'], ['h1'])
        self.assertEqual(out['h2'], 'AbortError')
        self.assertEqual(out['stats']['done'], 2)
        self.assertEqual(out['stats']['failed'], 0)

    def test_slicer_and_bytes(self):
        out = node('''
const S = await import(%s);
let now = 0, frames = 0;
const raf = f => setTimeout(() => { frames++; f(); }, 0);
const s = S.createSlicer({budget: 8, now: () => now, raf});
const a = await s.yield();             // within the budget: no wait
now = 20;
const b = await s.yield();             // over: the next frame
const c = await s.yield();             // a new frame's budget
const geo = {index: {array: new Uint16Array(30)}, attributes: {position: {array: new Float32Array(30)}, normal: {array: new Int8Array(40)}}};
const tex = {isTexture: true, image: {width: 64, height: 32}};
const mesh = {geometry: geo, material: {map: tex, normalMap: tex}, children: []};
const root = {children: [mesh, {geometry: geo, material: {map: tex}, children: []}]};
console.log(JSON.stringify({a, b, c, frames, bytes: S.estimateBytes(root)}));''' % url('avatar-stream.js'))
        self.assertEqual([out['a'], out['b'], out['c']], [False, True, False])
        self.assertEqual(out['frames'], 1)
        # each buffer and picture once: 60 + 120 + 40 bytes, and 64 x 32 x 4 x 4/3
        self.assertEqual(out['bytes'], 220 + round(64 * 32 * 4 * 4 / 3))


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Hair(unittest.TestCase):
    def test_strands_and_ribbons(self):
        with Sandbox() as d:
            out = node('''
const THREE = await import('three');
const H = await import(%s);
// two strands: 0-1-2-3 and 4-5-6 (segments k, k+1, as the export writes them)
const idx = new Uint16Array([0, 1, 1, 2, 2, 3, 4, 5, 5, 6]);
const sp = H.strandParams(idx, 7);
const pos = new THREE.Float32BufferAttribute([0, 0, 0, 0, -0.01, 0, 0, -0.02, 0, 0, -0.03, 0, 0.01, 0, 0, 0.01, -0.01, 0, 0.01, -0.02, 0], 3);
const geoOf = (col) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', pos); if (col) g.setAttribute('color', col); g.setIndex(new THREE.BufferAttribute(idx, 1)); return g; };
// HD+: width in COLOR_0's alpha (unsigned short, normalized): 9824 / 65535 x 2 mm
const a16 = new Uint16Array(7 * 4); for (let i = 0; i < 7; i++) { a16[i * 4] = 2000; a16[i * 4 + 3] = 9824; }
const hdp = new THREE.LineSegments(geoOf(new THREE.BufferAttribute(a16, 4, true)));
hdp.name = 'hair_0'; hdp.userData = {slot: 'hair', width_in_colour_alpha_max_m: 0.002, points: 4};
const web = new THREE.LineSegments(geoOf(new THREE.BufferAttribute(new Uint8Array(28).fill(255), 4, true)));
web.name = 'brows_6';
const shared = H.sharedUniforms(THREE);
const m1 = await H.buildHair(THREE, hdp, {shared, tier: 'hdp'}), m2 = await H.buildHair(THREE, web, {shared, tier: 'web', msaa: false});
const W1 = m1.geometry.getAttribute('iW'), W2 = m2.geometry.getAttribute('iW');
const root = new THREE.Group(); root.add(new THREE.LineSegments(geoOf(null)));
const n = H.countSegments(root), built = await H.buildAll(THREE, root, {shared});
// a pick on the ribbons is tested against the strands' own lines
const ray = new THREE.Raycaster(new THREE.Vector3(0, -0.015, 1), new THREE.Vector3(0, 0, -1));
m1.updateMatrixWorld(true);
const copy = m1.clone(); copy.raycast = H.hairRaycast(THREE); copy.updateMatrixWorld(true);
console.log(JSON.stringify({t: [...sp.t].map(x => +x.toFixed(3)), strands: sp.strands, segs: m1.geometry.instanceCount,
  w1: +W1.getX(0).toFixed(6), t1: [W1.getZ(0), W1.getW(2)], w2: W2.getX(0), slot2: m2.userData.sgHair, slot1: m1.userData.sgHair,
  a2c: [m1.material.alphaToCoverage, m2.material.alphaToCoverage, !!m2.material.defines.SG_HASHED], lights: m1.material.lights,
  width: [m1.material.defines.SG_CLONES, m2.material.defines.SG_CLONES, (await H.buildHair(THREE, Object.assign(new THREE.LineSegments(geoOf(null)), {name: 'hair_1'}), {shared, tier: 'web'})).geometry.instanceCount], sharedRes: m1.material.uniforms.sgRes === shared.sgRes,
  n, built, left: root.children.map(o => o.type), hits: ray.intersectObject(copy).length,
  // the triangle budget: a big web style loses children first, never strands; phones get less
  cap: [H.clonesWithin('web', 30000), H.clonesWithin('web', 42000), H.clonesWithin('web', 42000, {phone: true}), H.clonesWithin('web', 900000),
        H.clonesWithin('hd', 100000), H.clonesWithin('hdp', 5000000)]}));''' % url('viewer-hair.js'), cwd=d)
        self.assertEqual(out['t'], [0, 0.333, 0.667, 1, 0, 0.5, 1])
        self.assertEqual(out['strands'], 2)
        self.assertEqual(out['segs'], 5)                        # HD+ draws every strand once
        self.assertAlmostEqual(out['w1'], 9824 / 65535 * 0.002, places=6)
        self.assertEqual(out['t1'], [0, 1])
        self.assertAlmostEqual(out['w2'], 0.00034, places=6)          # brows: the fixed width (web has none in the file)
        self.assertEqual(out['slot2'], 'brows')
        self.assertEqual(out['slot1'], 'hair')
        self.assertEqual(out['a2c'], [True, False, True], 'alpha to coverage when smoothed, a hashed alpha test on Simple')
        self.assertTrue(out['lights'])
        self.assertEqual(out['width'][:2], [1, 1], 'HD+ hair and brows: each strand once')
        self.assertEqual(out['width'][2], 15, 'web scalp hair keeps a quarter of the strands: two children each (5 x 3)')
        self.assertTrue(out['sharedRes'])
        self.assertEqual(out['n'], 5)
        self.assertEqual(out['built'], 5)
        self.assertEqual(out['left'], ['Mesh'])
        self.assertGreater(out['hits'], 0)
        self.assertEqual(out['cap'], [3, 2, 1, 1, 2, 1], 'children dropped to stay under HAIR_TRIS, at least the strand itself')


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Look(unittest.TestCase):
    def test_patches_normals_and_seams(self):
        with Sandbox() as d:
            out = node('''
const THREE = await import('three');
const L = await import(%s);
const U = L.pieceUniforms(THREE);
const skin = new THREE.MeshPhysicalMaterial({name: '8b77064d/shader00_379efcef'}), cloth = new THREE.MeshStandardMaterial({name: 'x/shader01_12345678'});
const eye = new THREE.MeshStandardMaterial({name: 'x/shader00_89a1cf72'});
const sh = m => { const s = {uniforms: {}, fragmentShader: THREE.ShaderLib.physical.fragmentShader, vertexShader: ''}; m.onBeforeCompile(s); return s; };
L.patchMaterial(THREE, skin, U, {skin: true}); L.patchMaterial(THREE, cloth, U);
const a = sh(skin), b = sh(cloth);
// normals: a pre-1.57 file is turned over once, a fixed one never
const tex = new THREE.Texture();
const g0 = new THREE.Group(), m0 = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({normalMap: tex})); g0.add(m0);
const f1 = L.fixNormals(g0, false), f2 = L.fixNormals(g0, false);
const g1 = new THREE.Group(), m1 = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({normalMap: tex})); g1.add(m1);
L.fixNormals(g1, true);
// two skin meshes meeting at one vertex (a neck): their normals become the mean there, the rest stay
const mk = (pts, n) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(Array(pts.length / 3).fill(n).flat(), 3)); return new THREE.Mesh(g, skin); };
const head = mk([0, 1.5, 0, 0.1, 1.6, 0], [0, 1, 0]), body = mk([0, 1.5, 0, 0, 1.2, 0], [1, 0, 0]);
const root = new THREE.Group(); root.add(head, body);
const welded = L.weldSeams(THREE, root);
const nh = head.geometry.getAttribute('normal'), nb = body.geometry.getAttribute('normal');
console.log(JSON.stringify({
  keys: [skin.customProgramCacheKey(), cloth.customProgramCacheKey()], skinScatter: a.fragmentShader.includes('sgBand') && 'sgScatter' in a.uniforms,
  clothScatter: b.fragmentShader.includes('sgBand'), fade: [a.fragmentShader.includes('discard'), b.fragmentShader.includes('sgRim *')],
  shared: a.uniforms.sgFade === U.sgFade && b.uniforms.sgRim === U.sgRim, env: skin.envMapIntensity,
  isSkin: [L.isSkin(skin), L.isSkin(cloth), L.isSkin(eye), L.isSkin({userData: {sg_skin: {}}})],
  flip: [f1, f2, m0.material.normalScale.y, m1.material.normalScale.y], welded,
  nh: [nh.getX(0), nh.getY(0)].map(v => +v.toFixed(4)), nb: [nb.getX(0), nb.getY(0)].map(v => +v.toFixed(4)), rest: [nh.getY(1), nb.getX(1)]}));''' % url('viewer-look.js'), cwd=d)
        self.assertEqual(out['keys'], ['sgwdx-skin-2', 'sgwdx-2'], 'skin and cloth compile to two programs, not one')
        self.assertTrue(out['skinScatter'])
        self.assertFalse(out['clothScatter'])
        self.assertEqual(out['fade'], [True, True])
        self.assertTrue(out['shared'])
        self.assertEqual(out['env'], 0.65)
        self.assertEqual(out['isSkin'], [True, False, False, True])
        self.assertEqual(out['flip'], [1, 0, -1, 1])
        self.assertEqual(out['welded'], 2)
        self.assertEqual(out['nh'], [0.7071, 0.7071])
        self.assertEqual(out['nb'], [0.7071, 0.7071])
        self.assertEqual(out['rest'], [1, 1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Camera(unittest.TestCase):
    def test_presets_from_bones(self):
        with Sandbox() as d:
            out = node('''
const THREE = await import('three');
const C = await import(%s);
const bones = {SKEL_Head: [0, 1.6, 0], SKEL_Spine3: [0, 1.35, 0], SKEL_Spine1: [0, 1.15, 0], SKEL_Pelvis: [0, 0.98, 0],
  SKEL_R_Hand: [-0.75, 1.3, 0.05], SKEL_L_Hand: [0.75, 1.3, 0.05], SKEL_L_Foot: [0.1, 0.08, 0], SKEL_R_Foot: [-0.1, 0.08, 0]};
const at = n => bones[n] ? new THREE.Vector3(...bones[n]) : null;
const box = new THREE.Box3(new THREE.Vector3(-0.8, 0, -0.15), new THREE.Vector3(0.8, 1.75, 0.15));
const v = n => C.presetView(THREE, n, {at, box, fov: 30, aspect: 0.8});
const r = {};
for (const n of C.PRESETS) { const x = v(n); r[n] = {t: x.target.toArray().map(a => +a.toFixed(2)), p: x.position.toArray().map(a => +a.toFixed(2)), d: +x.dist.toFixed(2)}; }
const left = C.presetView(THREE, 'hands', {at, box, side: 'L'});
const inset = C.presetView(THREE, 'full', {at, box, fov: 30, aspect: 0.8, inset: {bottom: 0.2, top: 0}});
// an orbit from the front to the back turns around the body (never through it)
const path = C.orbitPath(THREE, {target: new THREE.Vector3(0, 1, 0), position: new THREE.Vector3(0, 1, 3)}, {target: new THREE.Vector3(0, 1, 0), position: new THREE.Vector3(0, 1, -3)});
const mid = path(0.5);
console.log(JSON.stringify({r, left: [left.target.x > 0, left.position.x > left.target.x], inset: [+inset.target.y.toFixed(3), +inset.dist.toFixed(2)],
  mid: +mid.position.distanceTo(mid.target).toFixed(3), end: path(1).position.toArray().map(a => +a.toFixed(3)), ease: [C.easeInOut(0), C.easeInOut(0.5), C.easeInOut(1)]}));''' % url('viewer-camera.js'), cwd=d)
        r = out['r']
        self.assertEqual(set(r), {'full', 'three-quarter', 'back', 'upper', 'face', 'hands', 'feet'})
        self.assertLess(r['face']['d'], r['upper']['d'])
        self.assertLess(r['upper']['d'], r['full']['d'])
        self.assertGreater(r['face']['t'][1], 1.6, 'the face, above the head bone')
        self.assertLess(r['feet']['t'][1], 0.3)
        self.assertLess(r['back']['p'][2], 0, 'Back looks from behind')
        self.assertGreater(r['full']['p'][2], 0)
        self.assertGreater(r['three-quarter']['p'][0], 0.5, 'three-quarter looks from the side')
        self.assertLess(r['hands']['t'][0], -0.5, 'the right hand first')
        self.assertEqual(out['left'], [True, True], 'the other hand, mirrored')
        self.assertLess(out['inset'][0], r['full']['t'][1], 'the camera bar keeps the feet in view: the body sits higher')
        self.assertGreater(out['inset'][1], r['full']['d'])
        self.assertAlmostEqual(out['mid'], 3, places=2)
        self.assertEqual(out['end'], [0, 1, -3])
        self.assertEqual(out['ease'], [0, 0.5, 1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class ViewerClass(unittest.TestCase):
    def test_cull_rewrites_one_index_and_copies_share_buffers(self):
        with Sandbox() as d:
            out = node('''
globalThis.window = globalThis; globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
const THREE = await import('three');
const V = await import('./viewer3d.js');
// a body mesh on layer L with regions 1 and 2 (COLOR_1 byte 0), and a garment that hides region 1 on L
const g = new THREE.BufferGeometry();
g.setAttribute('position', new THREE.Float32BufferAttribute(Array(18).fill(0), 3));
const reg = new Uint8Array(6 * 4); [1, 1, 1, 2, 2, 2].forEach((r, i) => { reg[i * 4] = r; });
g.setAttribute('color_1', new THREE.BufferAttribute(reg, 4, true));
g.setIndex([0, 1, 2, 3, 4, 5]);
const body = new THREE.Mesh(g, new THREE.MeshStandardMaterial()); body.userData.sgLayer = 'aaaaaaaa';
const baseRoot = new THREE.Group(); baseRoot.add(body);
const shirt = new THREE.Group();
const fake = {base: {root: baseRoot}, slots: new Map([['s', {root: shirt, hides: [['aaaaaaaa', '1']]}]]), render() {}};
const idx0 = g.index;
V.Viewer.prototype.cull.call(fake, false);
const cut = {same: g.index === idx0, range: g.drawRange.count, first: [...g.index.array.slice(0, 3)]};
fake.slots.clear();
V.Viewer.prototype.cull.call(fake, false);
const back = {same: g.index === idx0, range: g.drawRange.count, arr: [...g.index.array]};
// a copy of a kept model: own index, the same vertex buffers; taking it off frees only its own
const kept = new THREE.Group(), km = new THREE.Mesh(g, new THREE.MeshStandardMaterial()); kept.add(km);
V.shareTree(kept);
const copy = V.copyScene(kept); V.shareGeometry(copy);
const cm = copy.children[0];
let disposedKept = 0, disposedCopy = 0;
g.addEventListener('dispose', () => disposedKept++); cm.geometry.addEventListener('dispose', () => disposedCopy++);
const sharedAttr = cm.geometry.getAttribute('position') === g.getAttribute('position'), ownIndex = cm.geometry.index !== g.index;
V.disposeTree(copy);
// renameSlot keeps the piece and its highlight
const rn = {slots: new Map([['a#hd', {root: 1}]]), lit: 'a#hd', removeSlot(k) { this.slots.delete(k); }};
V.Viewer.prototype.renameSlot.call(rn, 'a#hd', 'a');
console.log(JSON.stringify({cut, back, sharedAttr, ownIndex, disposedKept, disposedCopy, keptAttrs: Object.keys(g.attributes).length,
  renamed: [...rn.slots.keys()], lit: rn.lit}));''', cwd=d)
        self.assertTrue(out['cut']['same'], 'no new index buffer per change')
        self.assertEqual(out['cut']['range'], 3)
        self.assertEqual(out['cut']['first'], [3, 4, 5])
        self.assertTrue(out['back']['same'])
        self.assertEqual(out['back']['arr'], [0, 1, 2, 3, 4, 5])
        self.assertIsNone(out['back']['range'])                  # Infinity (null in JSON): all of it
        self.assertTrue(out['sharedAttr'])
        self.assertTrue(out['ownIndex'])
        self.assertEqual(out['disposedKept'], 0, "the kept model's buffers stay")
        self.assertEqual(out['disposedCopy'], 1)
        self.assertEqual(out['keptAttrs'], 2)
        self.assertEqual(out['renamed'], ['a'])
        self.assertEqual(out['lit'], 'a')

    def test_base_swap_keeps_the_skeleton(self):
        with Sandbox() as d:
            out = node('''
globalThis.window = globalThis; globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
const THREE = await import('three');
const V = await import('./viewer3d.js');
const rig = () => { const root = new THREE.Bone(); root.name = 'SKEL_ROOT'; const head = new THREE.Bone(); head.name = 'SKEL_Head'; head.position.y = 1.6; root.add(head); return [root, head]; };
const skinned = (name, bones) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 0, 1, 0, 1, 0, 0], 3));
  g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], 4)); g.setAttribute('skinWeight', new THREE.Float32BufferAttribute([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], 4));
  const m = new THREE.SkinnedMesh(g, new THREE.MeshStandardMaterial()); m.name = name; m.bind(new THREE.Skeleton(bones)); return m; };
const [r0, h0] = rig(); const web = new THREE.Group(); web.add(r0); const wm = skinned('5e93d79d/geom00_0', [r0, h0]); web.add(wm);
const [r1, h1] = rig(); const hd = new THREE.Group(); hd.add(r1); const hm = skinned('5e93d79d/geom00_0', [r1, h1]); hd.add(hm);
const fake = Object.create(V.Viewer.prototype);
Object.assign(fake, {root: new THREE.Group(), slots: new Map(), parts: new Map(), lit: null, render() {}, frame() {}, clear() {}});
fake.useBase(web, {meshLayers: {'5e93d79d': 'b4d9d470'}});
const coat = new THREE.Group(); fake.slots.set('coat', {root: coat}); fake.base.root.add(coat);
const res = fake.replaceBase(hd, {meshLayers: {'5e93d79d': 'b4d9d470'}});
const onWorn = res.fresh[0].skeleton.bones[1] === h0;
fake.cull = () => {};
fake.dropMeshes(res.old);
console.log(JSON.stringify({fresh: res.fresh.length, old: res.old.map(o => o.name), coatKept: fake.base.root.children.includes(coat), onWorn,
  layer: res.fresh[0].userData.sgLayer, oldGone: !wm.parent, sameBase: fake.base.root === web}));''', cwd=d)
        self.assertEqual(out['fresh'], 1)
        self.assertEqual(out['old'], ['5e93d79d/geom00_0'], "the garments' meshes are not the body's")
        self.assertTrue(out['coatKept'])
        self.assertTrue(out['onWorn'], 'the HD body is bound to the bones already worn')
        self.assertEqual(out['layer'], 'b4d9d470')
        self.assertTrue(out['oldGone'])
        self.assertTrue(out['sameBase'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Module(unittest.TestCase):
    def test_module_without_a_page(self):
        out = node('''
const V = await import(%s), B = await import(%s), S = await import(%s);
const bus = B.create(), seen = [];
bus.on('*', (n, d) => seen.push(n));
const store = S.create({bus, session: null});
let disposed = 0;
const ctx = {bus, store, host: {}, t: s => s, prefs: {get: (k, d) => d, set() {}}};
const v = V.create(ctx);
v.mount(null);
v.camera('face');
v.camera('hands'); v.camera('nope');
const st = v.stats();
v.setStage({apply() {}, dispose() { disposed++; }}); v.setStage({apply() {}, dispose() {}});
const off = v.on('pick', () => {});
await v.preview('0263cef9', {delay: 0}); v.endPreview(); await v.dress([{id: '0263cef9'}]); v.highlight('0263cef9'); v.setHidden('0263cef9', true);
const pic = await v.renderTo(100, 100);
const look = [await v.showLook(null), await v.showLook({id: 'story:12345678', who: 'lucia'})];
console.log(JSON.stringify({cams: V.CAMERAS, auto: V.AUTO_FRAME, seen, preset: store.get().camera.preset, st: Object.keys(st).sort(), three: v.three(), disposed, pic,
  offFn: typeof off, look, keys: Object.keys(v).sort()}));
v.dispose();''' % (url('viewer.js'), url('bus.js'), url('store.js')))
        self.assertEqual(out['cams'], ['full', 'upper', 'face', 'hands', 'feet', 'back', 'three-quarter'])
        self.assertEqual(out['auto']['shoes'], 'feet')
        self.assertEqual(out['seen'].count('camera:change'), 2)
        self.assertEqual(out['preset'], 'hands')
        for k in ('fps', 'frameMs', 'drawCalls', 'triangles', 'gpuBytes', 'hd', 'tier'):
            self.assertIn(k, out['st'])
        self.assertIsNone(out['three'])
        self.assertEqual(out['disposed'], 1, "a replaced stage is given back")
        self.assertIsNone(out['pic'])
        self.assertEqual(out['offFn'], 'function')
        self.assertEqual(out['look'], [True, False], 'showLook(null) clears; no model, no look')
        for k in ('mount', 'setCharacter', 'dress', 'preview', 'endPreview', 'camera', 'highlight', 'setHidden', 'setQuality', 'setStage',
                  'renderTo', 'stats', 'three', 'dispose', 'showLook', 'on', 'wear'):
            self.assertIn(k, out['keys'])


class StaleLoads(unittest.TestCase):
    """1.60.0 (wdxnext, players: "it glitched a lot when enabling and disabling pieces"): a dress() works out its steps
    from what is drawn, loading and wanted (dressPlan), and a take-off left over from an older dress() removes only what
    nobody wants any more (stillGone), so a fast undo or a piece put back on while another loaded stays on the model."""
    def test_plan_and_stale_take_off(self):
        out = node('''
const V = await import(%s);
const P = (d, l, w, m) => V.dressPlan(d, l, w, m);
const A = 'aaaaaaaa', B = 'bbbbbbbb', C = 'cccccccc', D = 'dddddddd', E = 'eeeeeeee';
const out = {};
// B replaces C (C stays drawn until B is), D comes on at once
out.swap = P([{id: C, hidden: false}], [], [{id: B}, {id: D}]);
// B still loading, the person hides A and wants B: B is waited for, never loaded twice
out.wait = P([{id: A, hidden: false}], [B], [{id: A, hidden: true}, {id: B}]);
// taken off before it arrived: the load stops, nothing comes off
out.stop = P([{id: A, hidden: false}], [B], [{id: A}]);
// no 3D file: nothing to load
out.no3d = P([], [], [{id: E}], id => id !== E);
// the 1.59 bug: job 2 (D on, C to come off when B and D are drawn) is still waiting when job 3 puts C back on; job 2's
// late take-off must leave C on, and still take off what nobody wants
out.stale = V.stillGone([C, A], [{id: C}, {id: D}]);
out.fresh = V.stillGone([C], [{id: B}]);
out.consts = [V.BUSY_DELAY, V.PREFETCH_MAX];
console.log(JSON.stringify(out));''' % url('viewer.js'))
        self.assertEqual(out['swap'], {'hide': [], 'stop': [], 'gone': ['cccccccc'], 'add': ['bbbbbbbb', 'dddddddd'], 'wait': []})
        self.assertEqual(out['wait'], {'hide': [['aaaaaaaa', True]], 'stop': [], 'gone': [], 'add': [], 'wait': ['bbbbbbbb']})
        self.assertEqual(out['stop'], {'hide': [], 'stop': ['bbbbbbbb'], 'gone': [], 'add': [], 'wait': []})
        self.assertEqual(out['no3d']['add'], [])
        self.assertEqual(out['stale'], ['aaaaaaaa'], 'a piece wanted again is never taken off by an older dress()')
        self.assertEqual(out['fresh'], ['cccccccc'])
        self.assertEqual(out['consts'], [300, 8])

    def test_take_off_uses_still_gone_and_loads_check_want(self):
        src = (WD / 'viewer.js').read_text('utf-8')
        body = src[src.index('async function dressNow('):src.index('// one piece\'s web file onto the body')]
        self.assertIn('stillGone(', body, 'the take-off asks what is still unwanted')
        self.assertIn('progress === prog', body, 'an older dress() never moves the newer one\'s count')
        put = src[src.index('async function putOn('):]
        self.assertRegex(put[:600], r'!want\.some\(x => x\.id === p\.id\)', 'a load whose piece is no longer wanted never lands')
        self.assertIn("'item:preview-end'", src)
        self.assertIn('handoff', src, 'a previewed piece put on hands the preview over, no frame of the old piece')

    def test_module_has_quick_mode_and_prefetch(self):
        out = node('''
const V = await import(%s), B = await import(%s), S = await import(%s);
const bus = B.create(), store = S.create({bus, session: null});
const v = V.create({bus, store, host: {}, t: s => s, prefs: {get: (k, d) => d, set() {}}});
v.mount(null);
await v.pause(true); await v.dress([{id: '0263cef9'}]); const st = v.stats();
const n = v.prefetch(['0263cef9']);
await v.pause(false);
console.log(JSON.stringify({paused: st.paused, pieces: st.pieces, n, keys: Object.keys(v)}));
v.dispose();''' % (url('viewer.js'), url('bus.js'), url('store.js')))
        self.assertTrue(out['paused'])
        self.assertEqual(out['pieces'], [])
        self.assertEqual(out['n'], 0, 'nothing fetched ahead without a view or in Quick mode')
        for k in ('prefetch', 'pause'):
            self.assertIn(k, out['keys'])


class Words(unittest.TestCase):
    def test_every_new_word_in_thirteen_languages(self):
        delta = ROOT.parent / 'dev_scratch' / 'i18n' / 'delta_158_wdx_a.py'
        js = (WD / 'viewer.js').read_text('utf-8')
        langs = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}
        self.assertEqual(len(langs), 15)
        words = ['Upper body', 'Three-quarter', 'HD {0} of {1}', 'High detail: {0} of {1} pieces loaded',
                 '3D view. Drag or use the arrow keys to turn, plus and minus to zoom, 1 to 7 for camera presets, R to reset.',
                 'The 3D view ran out of memory, so it’s on Simple quality now.',
                 # used as they are in the page already
                 'Full body', 'Face', 'Hands', 'Feet', 'Back', 'Turn left', 'Turn right', 'Zoom in', 'Zoom out', 'Turntable',
                 'Reset view', 'Preview', 'Show in 3D', '3D view controls', 'Loading the 3D model…',
                 'This browser can’t show 3D models (WebGL is off or not supported).', 'The 3D viewer couldn’t start in this browser.',
                 'Couldn’t get the model. Check your internet connection and try again.',
                 'The 3D view ran out of memory. Close other programs or browser tabs, then load it again.']
        for w in words:
            self.assertIn(w, js)
            for code, tr in langs.items():
                with self.subTest(word=w, lang=code):
                    self.assertIn(w, tr)
                    self.assertNotIn(EM, tr[w])
                    self.assertEqual(sorted(re.findall(r'\{\d\}', w)), sorted(re.findall(r'\{\d\}', tr[w])))
        if delta.is_file():
            self.assertNotIn(EM, delta.read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
