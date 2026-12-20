# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's strand hair pass (branch wdx-hair-157, dev_scratch/research/wardrobe3d/07-hair.md): strands in a
random order so the level of detail can draw a prefix, fewer and wider strands at a distance with the same coverage,
every strand at its own width close up, a cap while the view moves but none in the still picture, and the sub-pixel
coverage drawn per strand (independent random numbers) so dense hair fills up instead of staying one strand thin.
The JavaScript runs in Node with the page's own three.js; no DOM, no WebGL."""
import re
import unittest

from test_wardrobe3d_viewer import NODE, WD, Sandbox, node, url

EM = '—'

# a groom of N strands of 5 points (4 segments) hanging down from a ring, 0.3 mm wide (HD+: width in COLOR_0's alpha)
GROOM = '''
const THREE = await import('three');
const H = await import(%s);
const groom = (n, name, slot, alpha = 9830) => {
  const pos = [], col = [], idx = [];
  for (let s = 0; s < n; s++) {
    const a = s / n * Math.PI * 2, b = s * 5;
    for (let k = 0; k < 5; k++) { pos.push(Math.cos(a) * 0.08, 0.7 - k * 0.05, Math.sin(a) * 0.08); col.push(6000, 5000, 4000, alpha); }
    for (let k = 0; k < 4; k++) idx.push(b + k, b + k + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.BufferAttribute(new Uint16Array(col), 4, true));
  g.setIndex(new THREE.BufferAttribute(new Uint32Array(idx), 1));
  const o = new THREE.LineSegments(g); o.name = name;
  o.userData = {slot, width_in_colour_alpha_max_m: 0.002, points: 5};
  return o;
};
const shared = H.sharedUniforms(THREE);
shared.sgRes.value.set(1000, 1600);
const cam = new THREE.PerspectiveCamera(30, 1000 / 1600, 0.05, 50);
const at = d => { cam.position.set(0, 0.6, d); cam.lookAt(0, 0.6, 0); cam.updateMatrixWorld(true); };
'''


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Lod(unittest.TestCase):
    def test_share_numbers(self):
        out = node('''
const H = await import(%s);
console.log(JSON.stringify({far: H.lodShare(0.15), one: H.lodShare(H.LOD.px), near: H.lodShare(3), floor: H.lodShare(0.0001), none: H.lodShare(0),
  lod: H.LOD, live: H.LIVE_SEGS}));''' % url('viewer-hair.js'))
        self.assertAlmostEqual(out['far'], 0.15 / out['lod']['px'], places=6)
        self.assertEqual(out['one'], 1)
        self.assertEqual(out['near'], 1, 'close up every strand is drawn')
        self.assertEqual(out['floor'], out['lod']['min'], 'never fewer than the floor share')
        self.assertEqual(out['none'], 1)
        self.assertGreater(out['live']['desktop'], out['live']['phone'])

    def test_strands_shuffled_whole_and_drawn_by_distance(self):
        with Sandbox() as d:
            out = node(GROOM % url('viewer-hair.js') + '''
const m = await H.buildHair(THREE, groom(4000, 'hair_0', 'hair'), {shared, tier: 'hdp'});
const g = m.geometry, L = g.userData.sgLod, W = g.getAttribute('iW').array, P = g.getAttribute('iA').data.array;
// every strand still whole: its segments together, root first (t = 0), each starting where the last one ended
let whole = true, starts = 0;
for (let n = 0; n < L.strands; n++) {
  for (let q = L.cum[n]; q < L.cum[n + 1]; q++) {
    if (q === L.cum[n]) { starts++; if (W[q * 4 + 2] !== 0) whole = false; }
    else if (Math.hypot(P[q * 6] - P[(q - 1) * 6 + 3], P[q * 6 + 1] - P[(q - 1) * 6 + 4], P[q * 6 + 2] - P[(q - 1) * 6 + 5]) > 1e-6) whole = false;
  }
}
// shuffled: the first strands drawn are not the first strands of the file (those sit side by side on the ring)
const first = [0, 1, 2, 3].map(n => Math.atan2(P[L.cum[n] * 6 + 2], P[L.cum[n] * 6]));
const spread = Math.max(...first) - Math.min(...first);
const lod = H.hairLod(THREE), U = m.material.uniforms;
m.updateMatrixWorld(true);
const draw = (dist, still = 0) => { at(dist); U.sgStochastic.value = still; const s = lod.call(m, null, null, cam, g, m.material); U.sgStochastic.value = 0;
  return {share: +s.toFixed(4), inst: g.instanceCount, widen: +U.sgLodWidth.value.toFixed(4)}; };
console.log(JSON.stringify({strands: L.strands, segs: g.userData.sgHairSegments, cum: L.cum[L.strands], whole, starts, spread, on: L.on, cap: L.cap,
  far: draw(6), mid: draw(2.5), near: draw(0.35), stillNear: draw(0.35, 1)}));''', cwd=d)
        self.assertEqual(out['strands'], 4000)
        self.assertEqual(out['cum'], out['segs'])
        self.assertTrue(out['whole'], 'every strand drawn whole, root first')
        self.assertEqual(out['starts'], 4000)
        self.assertGreater(out['spread'], 0.5, 'the strands are in a random order')
        self.assertTrue(out['on'])
        far, mid, near = out['far'], out['mid'], out['near']
        self.assertLess(far['share'], mid['share'])
        self.assertLess(far['inst'], mid['inst'])
        self.assertEqual(near['share'], 1)
        self.assertEqual(near['inst'], out['segs'], 'close up: every strand')
        for x in (far, mid, near):
            # as much wider as there are fewer: the hair covers as much of the picture at any distance
            self.assertAlmostEqual(x['share'] * x['widen'], 1, places=3)
            self.assertEqual(x['inst'] % 4, 0, 'whole strands only (4 segments each)')

    def test_live_cap_and_still_and_small_objects(self):
        with Sandbox() as d:
            out = node(GROOM % url('viewer-hair.js') + '''
H.setLiveSegs(8000);                                    // a small budget so a test groom passes it
const big = await H.buildHair(THREE, groom(4000, 'hair_0', 'hair'), {shared, tier: 'hdp'});
H.setLiveSegs(0);
const brows = await H.buildHair(THREE, groom(300, 'brows_0', 'brows'), {shared, tier: 'hdp'});
const lashes = await H.buildHair(THREE, groom(3000, 'lashes_0', 'lashes'), {shared, tier: 'hdp'});
const stubble = await H.buildHair(THREE, groom(3000, 'brows_1', 'brows'), {shared, tier: 'hdp'});
const lod = H.hairLod(THREE);
at(0.35);
const run = (m, still = 0) => { m.updateMatrixWorld(true); m.material.uniforms.sgStochastic.value = still; lod.call(m, null, null, cam, m.geometry, m.material); m.material.uniforms.sgStochastic.value = 0; return m.geometry.instanceCount; };
const live = run(big), still = run(big, 1);
at(8);
console.log(JSON.stringify({cap: big.geometry.userData.sgLod.cap, live, still, segs: big.geometry.userData.sgHairSegments,
  brows: [brows.geometry.userData.sgLod.on, run(brows), brows.geometry.userData.sgHairSegments],
  lashes: [lashes.geometry.userData.sgLod.on, run(lashes), lashes.geometry.userData.sgHairSegments],
  stubble: [stubble.geometry.userData.sgLod.on, run(stubble), stubble.geometry.userData.sgHairSegments]}));''', cwd=d)
        self.assertAlmostEqual(out['cap'], 8000 / 16000, places=6)
        self.assertLessEqual(out['live'], 8000 + 4, 'while the view moves a big style stays inside its budget')
        self.assertEqual(out['still'], out['segs'], 'the still picture draws every strand')
        self.assertEqual(out['brows'][:2], [False, out['brows'][2]], 'a pair of brows is always drawn whole')
        self.assertEqual(out['lashes'][:2], [False, out['lashes'][2]])
        self.assertTrue(out['stubble'][0], "a big 'brows' object (Jason's buzz cut) thins like scalp hair")
        self.assertLess(out['stubble'][1], out['stubble'][2])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Coverage(unittest.TestCase):
    def test_each_strand_draws_its_own_random_cut(self):
        with Sandbox() as d:
            out = node(GROOM % url('viewer-hair.js') + '''
const a = H.hairMaterial(THREE, shared, {msaa: true}), b = H.hairMaterial(THREE, shared, {msaa: false});
console.log(JSON.stringify({frag: a.fragmentShader, vert: a.vertexShader, a2c: a.alphaToCoverage, hashed: !!b.defines.SG_HASHED, lodw: a.uniforms.sgLodWidth.value}));''', cwd=d)
        f, v = out['frag'], out['vert']
        # the random number of the coverage cut depends on the strand (vId) as well as the pixel, in every mode
        self.assertIn('float sgRand(vec2 p, float id, float seed)', f)
        self.assertIn('sgRand(gl_FragCoord.xy, vId,', f)
        self.assertNotIn('sgHash(gl_FragCoord.xy + 3.7)', f, 'no cut shared by every strand at a pixel')
        self.assertNotIn('sgHash(gl_FragCoord.yx + 17.0)', f)
        self.assertNotIn('sgHash(gl_FragCoord.xy + vec2(sgSeed', f)
        self.assertIn('varying float vId', v)
        self.assertIn('vId = fract(iR', v)
        self.assertIn('sgLodWidth', v)
        self.assertTrue(out['a2c'] and out['hashed'])
        self.assertEqual(out['lodw'], 1)

    def test_copies_get_the_level_of_detail(self):
        with Sandbox() as d:
            out = node('''
const THREE = await import('three');
const L = await import(%s);
const H = await import(%s);
const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 0, -0.1, 0], 3));
const line = new THREE.LineSegments(g); line.name = 'hair_0';
const m = await H.buildHair(THREE, line, {shared: H.sharedUniforms(THREE), tier: 'hdp'});
const root = new THREE.Group(); root.add(m);
const copy = root.clone(true);
const lod = H.hairLod(THREE), ray = H.hairRaycast(THREE);
const before = copy.children[0].onBeforeRender === lod;
L.patchTree(THREE, copy, L.pieceUniforms(THREE), {shared: H.sharedUniforms(THREE), raycast: ray, lod});
console.log(JSON.stringify({own: m.onBeforeRender !== THREE.Object3D.prototype.onBeforeRender, before, after: copy.children[0].onBeforeRender === lod}));''' % (url('viewer-look.js'), url('viewer-hair.js')), cwd=d)
        self.assertTrue(out['own'])
        self.assertFalse(out['before'])
        self.assertTrue(out['after'], 'patchTree gives every copy the level of detail')

    def test_file_keeps_the_rules(self):
        s = (WD / 'viewer-hair.js').read_text('utf-8')
        self.assertNotRegex(s, r'(?<![\w.$])eval\s*\(|new\s+Function|new\s+Worker|WebAssembly')
        self.assertNotIn(EM, s)
        self.assertTrue(re.search(r'export const LOD\b', s))


if __name__ == '__main__':
    unittest.main()
