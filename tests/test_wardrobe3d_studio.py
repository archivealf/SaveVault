# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's studio pass (branch wdx-studio-157, ui/wardrobe/CONTRACT.md "viewer.js", changelog): the game's
idle pose (viewer-stances.js, made by tools/gen_wardrobe_stances.py) and Viewer.setStance, the clothes inset and the
mask-gap cover in Viewer.cull, the still picture (viewer-still.js), strand hair self-shadowing and stochastic coverage,
the skin's per-channel wrap, the studio mood and environment. The JavaScript runs in Node with the page's own
three.js; no DOM, no WebGL."""
import json
import re
import shutil
import unittest
from pathlib import Path

from test_wardrobe3d_viewer import NODE, ROOT, UI, WD, Sandbox, node, url

EM = '—'


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Stances(unittest.TestCase):
    def test_poses_and_heels(self):
        out = node('''
const S = await import(%s);
const q = Object.entries(S.STANCES).flatMap(([w, m]) => Object.entries(m).flatMap(([k, st]) => Object.values(st.bones).filter(b => b.r).map(b => Math.hypot(...b.r))));
console.log(JSON.stringify({keys: Object.fromEntries(Object.entries(S.STANCES).map(([w, m]) => [w, Object.keys(m).sort()])),
  unit: q.every(n => Math.abs(n - 1) < 1e-3), n: q.length, root: S.STANCES.lucia.idle.bones.SKEL_ROOT,
  head: !!S.STANCES.jason.idle.bones.SKEL_Head, arms: !!S.STANCES.lucia.idle.bones.SKEL_L_UpperArm,
  helpers: Object.values(S.STANCES).some(m => Object.values(m).some(st => Object.keys(st.bones).some(n => /^(IK|PH|OH|WH|CH|XH)_/.test(n)))),
  heels: [...S.HEELS.mid, ...S.HEELS.high].every(g => /^[0-9a-f]{8,16}$/.test(g)), high: S.HEELS.high.length}));''' % url('viewer-stances.js'))
        self.assertEqual(out['keys'], {'lucia': ['heels', 'idle'], 'jason': ['idle']})
        self.assertTrue(out['unit'], 'every rotation is a unit quaternion')
        self.assertGreater(out['n'], 100)
        self.assertTrue(out['arms'] and out['head'])
        self.assertFalse(out['helpers'], 'no IK or attachment helpers')
        self.assertTrue(out['heels'])
        self.assertGreater(out['high'], 0)
        # the root keeps the rest pose's facing: only a small lean, no half turn
        self.assertGreater(abs(out['root']['r'][3]), 0.98)
        self.assertLess(max(abs(x) for x in out['root']['t']), 0.1)

    def test_set_stance_on_the_viewer(self):
        with Sandbox() as d:
            out = node('''
globalThis.window = globalThis; globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
const THREE = await import('three');
const V = await import('./viewer3d.js');
const root = new THREE.Bone(); root.name = 'SKEL_ROOT'; const arm = new THREE.Bone(); arm.name = 'SKEL_L_UpperArm'; arm.position.y = 1.4; root.add(arm);
const g = new THREE.Group(); g.add(root);
const fake = Object.create(V.Viewer.prototype);
Object.assign(fake, {root: new THREE.Group(), slots: new Map(), parts: new Map(), lit: null, render() {}, frame() {}, clear() {}});
fake.useBase(g);
const half = [0, 0, Math.SQRT1_2, Math.SQRT1_2];
fake.setPose({bones: {SKEL_L_UpperArm: {t: [0, 1.5, 0]}}}, false);
fake.setStance({bones: {SKEL_L_UpperArm: {r: half}, SKEL_ROOT: {t: [0.01, -0.02, 0]}}}, false);
const posed = {q: arm.quaternion.toArray().map(x => +x.toFixed(4)), p: arm.position.toArray(), root: root.position.toArray().map(x => +x.toFixed(4))};
fake.setPose(null, false);
const keptStance = arm.quaternion.toArray().map(x => +x.toFixed(4));
fake.setStance(null, false);
console.log(JSON.stringify({posed, keptStance, bind: arm.quaternion.toArray(), bindP: arm.position.toArray()}));''', cwd=d)
        self.assertEqual(out['posed']['q'], [0, 0, 0.7071, 0.7071])
        self.assertEqual(out['posed']['p'], [0, 1.5, 0], 'the body shape keeps its own bone lengths under the stance')
        self.assertEqual(out['posed']['root'], [0.01, -0.02, 0])
        self.assertEqual(out['keptStance'], [0, 0, 0.7071, 0.7071], 'a new body shape keeps the stance')
        self.assertEqual(out['bind'], [0, 0, 0, 1])
        self.assertEqual(out['bindP'], [0, 1.4, 0])

    def test_generator_reads_a_clip(self):
        src = (ROOT / 'tools/gen_wardrobe_stances.py').read_text('utf-8')
        self.assertIn('--anim-only --in-place', src)
        self.assertNotIn(EM, src)
        import importlib.util
        spec = importlib.util.spec_from_file_location('gws', ROOT / 'tools/gen_wardrobe_stances.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        r = m.qmul(m.qinv((0, 1, 0, 0)), (0, 1, 0, 0))
        self.assertAlmostEqual(abs(r[3]), 1, 6)
        self.assertAlmostEqual(m.qangle((0, 0, 0, 1), (0, 0, 0, 1)), 0, 6)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Cull(unittest.TestCase):
    def test_cover_hides_covered_triangles_only(self):
        with Sandbox() as d:
            out = node('''
globalThis.window = globalThis; globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
const THREE = await import('three');
const V = await import('./viewer3d.js');
const tri = () => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(new Array(18).fill(0), 3)); g.setIndex([0, 1, 2, 3, 4, 5]); return new THREE.Mesh(g, new THREE.MeshBasicMaterial()); };
const body = tri(), shirt = tri(), jacket = tri();
const base = new THREE.Group(); base.add(body);
const fake = Object.create(V.Viewer.prototype);
Object.assign(fake, {root: new THREE.Group(), slots: new Map(), parts: new Map(), lit: null, render() {}, frame() {}, clear() {}});
fake.useBase(base);
fake.slots.set('shirt', {root: shirt, hides: []}); fake.slots.set('jacket', {root: jacket, hides: []});
shirt.userData.sgCover = Uint8Array.from([1, 1, 1, 0, 1, 1]);
fake.cull(false);
const a = {count: shirt.geometry.drawRange.count, first: Array.from(shirt.geometry.index.array.slice(0, 3)), visible: shirt.visible};
shirt.userData.sgCover = Uint8Array.from([1, 1, 1, 1, 1, 1]);
fake.cull(false);
const b = {count: shirt.geometry.drawRange.count, visible: shirt.visible};
shirt.userData.sgCover = null; fake.cull(false);
console.log(JSON.stringify({a, b, back: shirt.geometry.drawRange.count}));''', cwd=d)
        self.assertEqual(out['a'], {'count': 3, 'first': [3, 4, 5], 'visible': True})
        self.assertEqual(out['b']['count'], 0)
        self.assertTrue(out['b']['visible'], 'covered triangles never hide the whole piece (an open jacket shows the shirt)')
        self.assertIsNone(out['back'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Shading(unittest.TestCase):
    def test_inset_skin_and_hair(self):
        with Sandbox() as d:
            out = node('''
const THREE = await import('three');
const L = await import(%s);
const H = await import(%s);
const U = L.pieceUniforms(THREE);
const cloth = L.patchMaterial(THREE, new THREE.MeshStandardMaterial(), U);
const skinM = new THREE.MeshStandardMaterial(); skinM.name = 'shader0_210fbc6a';
const skin = L.patchMaterial(THREE, skinM, U, {skin: true, base: true});
const sh = m => { const s = {uniforms: {}, vertexShader: THREE.ShaderLib.physical.vertexShader, fragmentShader: THREE.ShaderLib.physical.fragmentShader}; m.onBeforeCompile(s); return s; };
const c = sh(cloth), k = sh(skin);
// the body's inset mark: hands and head none, the rest pushed
const bones = ['SKEL_Spine3', 'SKEL_L_Hand', 'SKEL_Head'].map(n => { const b = new THREE.Bone(); b.name = n; return b; });
const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 0, 1, 0, 1, 0, 0], 3));
g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute([0, 0, 0, 0, 1, 0, 0, 0, 2, 0, 0, 0], 4)); g.setAttribute('skinWeight', new THREE.Float32BufferAttribute([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], 4));
const sm = new THREE.SkinnedMesh(g, new THREE.MeshStandardMaterial()); sm.bind(new THREE.Skeleton(bones));
const root = new THREE.Group(); root.add(sm);
L.markInset(THREE, root);
// hair: points inside the groom are darker than those on its shell
const pos = []; for (let s = 0; s < 40; s++) { const a = s / 40 * Math.PI * 2; for (const r of [0.08, 0.1]) pos.push(Math.cos(a) * r, 0, Math.sin(a) * r, Math.cos(a) * r, 0.01, Math.sin(a) * r); }
const lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
const line = new THREE.LineSegments(lg); line.name = 'hair_0';
const occ = (await H.shellOcclusion(THREE, [line])).get(line);
const hm = H.hairMaterial(THREE, H.sharedUniforms(THREE), {});
console.log(JSON.stringify({clothInset: c.uniforms.sgInset === U.sgInset, clothAll: c.uniforms.sgInsetAll.value, skinAll: k.uniforms.sgInsetAll.value,
  skinOwn: k.uniforms.sgInset !== U.sgInset, vert: c.vertexShader.includes('sgInset') && c.vertexShader.includes('gl_Position.z'),
  wrap: !!k.uniforms.sgWrap, flat: k.fragmentShader.includes('sgFlatN = nonPerturbedNormal'), mark: Array.from(g.getAttribute('sginset').array),
  inner: occ[0], outer: occ[2], stoch: 'sgStochastic' in hm.uniforms && hm.fragmentShader.includes('sgStochastic'), tt: hm.fragmentShader.includes('dot(-V, L)')}));''' % (url('viewer-look.js'), url('viewer-hair.js')), cwd=d)
        self.assertTrue(out['clothInset'])
        self.assertEqual((out['clothAll'], out['skinAll']), (1, 0), 'a garment moves whole, the body per vertex')
        self.assertTrue(out['skinOwn'], "each body material has its own inset")
        self.assertTrue(out['vert'])
        self.assertTrue(out['wrap'] and out['flat'])
        self.assertEqual(out['mark'], [255, 0, 0], 'the hands and the face are never inset')
        self.assertLess(out['inner'], out['outer'])
        self.assertTrue(out['stoch'] and out['tt'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Still(unittest.TestCase):
    def test_module_and_numbers(self):
        out = node('''
const S = await import(%s);
const THREE = {NeutralToneMapping: 7, ACESFilmicToneMapping: 4, NoToneMapping: 0, LinearToneMapping: 1};
const h = [1, 2, 3, 4].map(i => S.halton(i, 2));
console.log(JSON.stringify({h, passes: S.PASSES, delay: S.DELAY_MS, modes: [S.toneMode(THREE, {toneMapping: 7}), S.toneMode(THREE, {toneMapping: 4}), S.toneMode(THREE, {toneMapping: 0})],
  name: S.NAME, lane: S.LANE}));''' % url('viewer-still.js'))
        self.assertEqual(out['h'], [0.5, 0.25, 0.75, 0.125])
        self.assertEqual(out['modes'], [2, 1, 0])
        self.assertGreaterEqual(out['passes']['hd'], out['passes']['web'])
        self.assertEqual((out['name'], out['lane']), ('viewer-still', 'A'))

    def test_files_keep_the_rules(self):
        for name in ('viewer-still.js', 'viewer-stances.js'):
            s = (WD / name).read_text('utf-8')
            self.assertNotRegex(s, r'(?<![\w.$])eval\s*\(|new\s+Function|new\s+Worker|WebAssembly|^\s*import\s+[\w{*\'"]')
            self.assertNotIn(EM, s)
        v = (WD / 'viewer.js').read_text('utf-8')
        self.assertIn('viewer-still.js', v)
        self.assertIn("'still'", v, 'software drivers only on request')
        self.assertIn('data-wdx-arms', v)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Studio(unittest.TestCase):
    def test_neutral_mood_is_the_studio(self):
        out = node('''
const L = await import(%s);
const R = L.RIGS.neutral;
console.log(JSON.stringify({studio: R.studio, tone: R.tone, n: R.lights.length, keyAz: R.lights[0].az, def: L.DEFAULTS.backdrop}));''' % url('lighting.js'))
        self.assertEqual((out['studio'], out['tone']), (True, 'neutral'))
        self.assertGreaterEqual(out['n'], 4)
        self.assertLess(out['keyAz'], 0, 'the key at the front left')
        self.assertEqual(out['def'], 'gradient')
        src = (UI / 'viewer3d.js').read_text('utf-8')
        for k in ('studioEnv()', 'setStance(', 'drawHook', 'sgCover', 'STUDIO_PANELS'):
            self.assertIn(k, src)

    def test_words_are_translated(self):
        for code in ('de', 'nl', 'fr', 'es', 'pt-BR', 'it', 'pl', 'ru', 'ar', 'ja', 'ko', 'zh-CN', 'zh-TW', 'tr'):
            d = json.loads((UI / 'i18n' / ('%s.json' % code)).read_text('utf-8'))
            for k in ('Arms out, to check the fit', 'Standing pose'):
                self.assertIn(k, d, code)
                self.assertNotIn(EM, d[k])


if __name__ == '__main__':
    unittest.main()
