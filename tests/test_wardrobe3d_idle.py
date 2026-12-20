# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's idle animation (wardroberedo-162; ui/wardrobe/viewer-idle.js, private to viewer.js): Lucia and
Jason breathe, shift their weight and move their head and arms a little over the standing pose instead of holding it
stiffly. Checked here, in Node with the page's own three.js (no DOM, no WebGL):
- the waves are smooth, bounded and never jump (a loop with no seam), and the motion stays small (a few degrees);
- the rig turns the body's bones and gives the standing pose back exactly; the thighs keep their direction in the world
  (the feet stay planted) while the pelvis moves;
- skinned clothes follow: a garment bound to the body's own bones moves with them, and a piece's own copy of a body bone
  (a grafted bone) turns as the body's does; an unskinned piece (strand hair) is carried by its bone;
- nothing is made per frame (no new Vector3, Quaternion or Matrix4 in apply);
- viewer.js wires it as asked: a gentle frame rate, held while the camera moves, the still pose for photos and pictures
  (holdPose, renderTo, lighting.capture, Photo mode), off with prefers-reduced-motion, paused while the tab is hidden or
  the stage is off the screen, and the camera bar's "Idle animation" switch (ctx.prefs 'idle'), on by default."""
import json
import re
import unittest
from pathlib import Path

from test_wardrobe3d_viewer import NODE, ROOT, UI, WD, Sandbox, node, url

IDLE = (WD / 'viewer-idle.js').read_text('utf-8')
VIEWER = (WD / 'viewer.js').read_text('utf-8')
LIGHTING = (WD / 'lighting.js').read_text('utf-8')
EM = '—'

# a small body: the bones the rig turns, in the game's hierarchy (the spine and the pelvis both hang from SKEL_ROOT)
BODY = r'''
const THREE = await import('three');
const I = await import(%s);
const bone = (name, parent, y = 0.1, x = 0) => { const b = new THREE.Bone(); b.name = name; b.position.set(x, y, 0); if (parent) parent.add(b); return b; };
function body() {
  const root = new THREE.Group(), R = bone('SKEL_ROOT', null, 1.0); root.add(R);
  const pel = bone('SKEL_Pelvis', R, 0), lt = bone('SKEL_L_Thigh', pel, -0.05, 0.09), rt = bone('SKEL_R_Thigh', pel, -0.05, -0.09);
  const lc = bone('SKEL_L_Calf', lt, -0.45), rc = bone('SKEL_R_Calf', rt, -0.45);
  const sr = bone('SKEL_Spine_Root', R, 0.05);
  let p = sr;
  for (const n of ['SKEL_Spine0', 'SKEL_Spine1', 'SKEL_Spine2', 'SKEL_Spine3', 'SKEL_Spine4', 'SKEL_Spine5', 'SKEL_Spine6']) p = bone(n, p, 0.06);
  const n0 = bone('SKEL_Neck0', p, 0.05), n1 = bone('SKEL_Neck1', n0, 0.04), n2 = bone('SKEL_Neck2', n1, 0.04), head = bone('SKEL_Head', n2, 0.05);
  const lcl = bone('SKEL_L_Clavicle', p, 0.02, 0.03), rcl = bone('SKEL_R_Clavicle', p, 0.02, -0.03);
  const lua = bone('SKEL_L_UpperArm', lcl, 0, 0.15), rua = bone('SKEL_R_UpperArm', rcl, 0, -0.15);
  const lfa = bone('SKEL_L_Forearm', lua, -0.28), rfa = bone('SKEL_R_Forearm', rua, -0.28);
  // a standing pose on top of the rest pose, as viewer-stances.js gives (small turns everywhere)
  for (const b of [pel, sr, head, lua, rua, lt]) b.quaternion.setFromEuler(new THREE.Euler(0.05, -0.08, 0.03));
  const bones = new Map();
  root.traverse(o => { if (o.isBone) bones.set(o.name, o); });
  root.updateMatrixWorld(true);
  return {root, bones};
}
const deg = q => 2 * Math.acos(Math.min(1, Math.abs(q.w))) * 180 / Math.PI;
const rel = (a, b) => a.clone().invert().multiply(b);          // the turn from a to b
'''


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Waves(unittest.TestCase):
    def test_smooth_bounded_and_seamless(self):
        out = node('''
const I = await import(%s);
const ch = new Float32Array(I.CHANNELS.length);
let max = 0, step = 0, prev = null, moved = new Set();
for (let i = 0; i <= 60000; i++) {
  const t = i / 100;                                   // ten minutes in 10 ms steps
  I.channels(t, ch);
  for (let k = 0; k < ch.length; k++) {
    max = Math.max(max, Math.abs(ch[k]));
    if (prev) { step = Math.max(step, Math.abs(ch[k] - prev[k])); if (Math.abs(ch[k] - prev[k]) > 1e-4) moved.add(k); }
  }
  prev = Float32Array.from(ch);
}
const a = I.channels(1234.5), b = I.channels(1234.5);
console.log(JSON.stringify({n: I.CHANNELS.length, max, step, moved: moved.size, same: [...a].every((x, i) => x === b[i]),
  ease: [I.ease(-1), I.ease(0), I.ease(0.5), I.ease(1), I.ease(2)], idle: I.IDLE}));''' % url('viewer-idle.js'))
        self.assertLessEqual(out['max'], 1.0001, 'every wave stays between -1 and 1')
        self.assertLess(out['step'], 0.025, 'no jump between frames 10 ms apart: the loop has no seam')
        self.assertEqual(out['moved'], out['n'], 'every channel moves')
        self.assertTrue(out['same'], 'the same moment gives the same pose')
        self.assertEqual(out['ease'], [0, 0, 0.5, 1, 1])
        F = out['idle']['fps']
        self.assertLessEqual(F['desktop'], 30, 'a gentle frame rate')
        self.assertLessEqual(F['phone'], F['desktop'])
        self.assertLessEqual(F['slow'], F['phone'])
        self.assertGreaterEqual(out['idle']['duty'], 2)
        self.assertGreater(out['idle']['inMs'], out['idle']['outMs'], 'it eases in slowly and settles back quicker')

    def test_rig_stays_subtle(self):
        out = node('''
const I = await import(%s);
const per = {};
for (const [b, axis, list] of I.RIG) per[b] = (per[b] || 0) + list.reduce((s, [, g]) => s + Math.abs(g), 0);
console.log(JSON.stringify({per, bones: [...new Set(I.RIG.map(r => r[0]))], counter: I.COUNTER, ch: I.CHANNELS,
  unknown: I.RIG.flatMap(r => r[2].map(x => x[0])).filter(c => !I.CHANNELS.includes(c))}));''' % url('viewer-idle.js'))
        self.assertEqual(out['unknown'], [])
        for b, total in out['per'].items():
            self.assertLess(total * 57.3, 3.5, '%s turns %.2f degrees at most' % (b, total * 57.3))
        for b in ('SKEL_Pelvis', 'SKEL_Head', 'SKEL_Spine5', 'SKEL_L_UpperArm', 'SKEL_R_Forearm', 'SKEL_L_Clavicle'):
            self.assertIn(b, out['bones'])
        self.assertEqual(sorted(x[0] for x in out['counter']), ['SKEL_L_Thigh', 'SKEL_R_Thigh'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Rig(unittest.TestCase):
    def test_turns_and_gives_the_pose_back(self):
        with Sandbox() as d:
            out = node(BODY % json.dumps((WD / 'viewer-idle.js').as_uri()) + '''
const B = body(), rig = I.createIdle(THREE);
const before = new Map([...B.bones].map(([n, b]) => [n, b.quaternion.clone()]));
const thighW = B.bones.get('SKEL_L_Thigh').getWorldQuaternion(new THREE.Quaternion());
const pelW = B.bones.get('SKEL_Pelvis').getWorldQuaternion(new THREE.Quaternion());
const calfW = B.bones.get('SKEL_L_Calf').getWorldPosition(new THREE.Vector3());
rig.bind(B);
let most = 0, thighOff = 0, pelMoved = 0, footSlide = 0;
for (let t = 0; t < 30; t += 0.25) {
  rig.apply(t, 1);
  B.root.updateMatrixWorld(true);
  for (const [n, b] of B.bones) most = Math.max(most, deg(rel(before.get(n), b.quaternion)));
  thighOff = Math.max(thighOff, deg(rel(thighW, B.bones.get('SKEL_L_Thigh').getWorldQuaternion(new THREE.Quaternion()))));
  pelMoved = Math.max(pelMoved, deg(rel(pelW, B.bones.get('SKEL_Pelvis').getWorldQuaternion(new THREE.Quaternion()))));
  footSlide = Math.max(footSlide, B.bones.get('SKEL_L_Calf').getWorldPosition(new THREE.Vector3()).distanceTo(calfW));
}
const posed = rig.posed;
rig.neutral();
const back = [...B.bones].every(([n, b]) => b.quaternion.equals(before.get(n)));
rig.apply(3, 1); rig.apply(3, 0);
const zero = [...B.bones].every(([n, b]) => b.quaternion.equals(before.get(n)));
rig.apply(5, 0.5);
const half = deg(rel(before.get('SKEL_Head'), B.bones.get('SKEL_Head').quaternion));
rig.apply(5, 1);
const full = deg(rel(before.get('SKEL_Head'), B.bones.get('SKEL_Head').quaternion));
rig.forget();
const kept = deg(rel(before.get('SKEL_Head'), B.bones.get('SKEL_Head').quaternion));
console.log(JSON.stringify({most, thighOff, pelMoved, footSlide, posed, back, zero, half, full, kept, stats: rig.stats()}));''', cwd=d)
        self.assertGreater(out['most'], 0.3, 'the body moves')
        self.assertLess(out['most'], 3.5, 'a few degrees at most: the outfit stays easy to look at')
        self.assertGreater(out['pelMoved'], 0.2, 'the weight shifts from hip to hip')
        self.assertLess(out['thighOff'], 1e-3, 'the thighs keep their direction in the world')
        self.assertLess(out['footSlide'], 0.004, 'the feet stay where they stand (millimetres)')
        self.assertTrue(out['posed'])
        self.assertTrue(out['back'], 'neutral() gives the standing pose back exactly')
        self.assertTrue(out['zero'], 'no motion at amp 0')
        self.assertAlmostEqual(out['half'] * 2, out['full'], delta=out['full'] * 0.05 + 1e-6)
        self.assertGreater(out['kept'], 0, 'forget() leaves the bones as they are (they were posed afresh)')
        self.assertEqual(out['stats']['bones'], 0)

    def test_clothes_follow_the_bones(self):
        with Sandbox() as d:
            out = node(BODY % json.dumps((WD / 'viewer-idle.js').as_uri()) + '''
const B = body(), scene = new THREE.Scene(), world = new THREE.Group();
scene.add(B.root, world);
B.root.updateMatrixWorld(true);
// a skinned body mesh and a skinned garment, both bound to the body's own bones (Viewer.bindToBase shares them)
const list = [...B.bones.values()];
const skinned = () => {
  const g = new THREE.BufferGeometry();
  const head = B.bones.get('SKEL_Head').getWorldPosition(new THREE.Vector3()), hand = B.bones.get('SKEL_L_Forearm').getWorldPosition(new THREE.Vector3());
  g.setAttribute('position', new THREE.Float32BufferAttribute([head.x + 0.08, head.y + 0.1, head.z + 0.05, hand.x, hand.y - 0.2, hand.z + 0.03], 3));
  g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute([list.indexOf(B.bones.get('SKEL_Head')), 0, 0, 0, list.indexOf(B.bones.get('SKEL_L_Forearm')), 0, 0, 0], 4));
  g.setAttribute('skinWeight', new THREE.Float32BufferAttribute([1, 0, 0, 0, 1, 0, 0, 0], 4));
  const m = new THREE.SkinnedMesh(g, new THREE.MeshBasicMaterial());
  B.root.add(m);
  m.bind(new THREE.Skeleton(list), new THREE.Matrix4());
  return m;
};
const bodyMesh = skinned(), garment = skinned();
// a piece's own copy of the head (another rest pose: a grafted bone, hung where the body's head hangs)
const own = new THREE.Bone(); own.name = 'SKEL_Head'; own.position.set(0, 0.05, 0.01); own.quaternion.setFromEuler(new THREE.Euler(0.2, 0, 0));
B.bones.get('SKEL_Neck2').add(own);
// strand hair: not skinned, under the view's own root, carried by the head
const hair = new THREE.Group(); hair.position.set(0, 1.7, 0); world.add(hair);
scene.updateMatrixWorld(true);
const vtx = (m, i) => { m.skeleton.update(); return m.getVertexPosition(i, new THREE.Vector3()).applyMatrix4(m.matrixWorld); };
const at0 = [vtx(bodyMesh, 0), vtx(garment, 0), vtx(bodyMesh, 1), vtx(garment, 1)];
const headW0 = B.bones.get('SKEL_Head').matrixWorld.clone(), ownW0 = own.getWorldQuaternion(new THREE.Quaternion());
const headQ0 = B.bones.get('SKEL_Head').getWorldQuaternion(new THREE.Quaternion()), hair0 = hair.matrixWorld.clone();
const rig = I.createIdle(THREE).bind(B, {grafted: [own], loose: [{root: hair, bone: B.bones.get('SKEL_Head')}]});
rig.apply(7.3, 1);
scene.updateMatrixWorld(true);
const at1 = [vtx(bodyMesh, 0), vtx(garment, 0), vtx(bodyMesh, 1), vtx(garment, 1)];
const headTurn = rel(headQ0, B.bones.get('SKEL_Head').getWorldQuaternion(new THREE.Quaternion()));
const ownTurn = rel(ownW0, own.getWorldQuaternion(new THREE.Quaternion()));
// the hair's world matrix: the head's move since the standing pose, in front of where it was
const D = B.bones.get('SKEL_Head').matrixWorld.clone().multiply(headW0.clone().invert());
const want = D.multiply(hair0), got = hair.matrixWorld;
const hairErr = Math.max(...want.elements.map((x, i) => Math.abs(x - got.elements[i])));
const hairMoved = Math.max(...hair0.elements.map((x, i) => Math.abs(x - got.elements[i])));
rig.neutral();
scene.updateMatrixWorld(true);
const hairBack = Math.max(...hair0.elements.map((x, i) => Math.abs(x - hair.matrixWorld.elements[i])));
console.log(JSON.stringify({moved: [at0[0].distanceTo(at1[0]), at0[2].distanceTo(at1[2])],
  same: [at1[0].distanceTo(at1[1]), at1[2].distanceTo(at1[3])], head: deg(headTurn), own: deg(ownTurn), turnDiff: deg(rel(headTurn, ownTurn)),
  hairErr, hairMoved, hairBack, stats: rig.stats()}));''', cwd=d)
        self.assertGreater(out['moved'][0], 1e-4, 'the body under the head moves')
        self.assertGreater(out['moved'][1], 1e-4, 'the arm moves')
        self.assertLess(max(out['same']), 1e-6, 'the garment moves exactly with the body (the same bones)')
        self.assertGreater(out['head'], 0.05)
        self.assertGreater(out['own'], 0.05, "a piece's own copy of a body bone turns too")
        self.assertLess(out['hairErr'], 1e-6, 'strand hair is carried by the head')
        self.assertGreater(out['hairMoved'], 1e-5)
        self.assertLess(out['hairBack'], 1e-9, 'and put back with the standing pose')
        self.assertEqual(out['stats']['loose'], 1)

    def test_nothing_made_per_frame(self):
        with Sandbox() as d:
            out = node(BODY % json.dumps((WD / 'viewer-idle.js').as_uri()) + '''
// count every Vector3, Quaternion, Matrix4 and Euler made while apply() runs
let made = 0;
const counting = C => class extends C { constructor(...a) { super(...a); made++; } };
const T = {...THREE, Vector3: counting(THREE.Vector3), Quaternion: counting(THREE.Quaternion), Matrix4: counting(THREE.Matrix4), Euler: counting(THREE.Euler)};
const B = body(), hair = new THREE.Group(), world = new THREE.Group(); world.add(hair);
const rig = I.createIdle(T).bind(B, {loose: [{root: hair, bone: B.bones.get('SKEL_Head')}]});
const afterBind = made;
const ch = new Float32Array(I.CHANNELS.length);
made = 0;
for (let i = 0; i < 500; i++) { rig.apply(i / 30, 0.8); I.channels(i / 30, ch); }
console.log(JSON.stringify({made, afterBind}));''', cwd=d)
        self.assertEqual(out['made'], 0, 'no Vector3, Quaternion or Matrix4 per frame')
        self.assertGreater(out['afterBind'], 0)


class Wiring(unittest.TestCase):
    """viewer.js and lighting.js use the rig as the owner asked (source checks; the browser harness drives the rest)."""
    def test_private_part_loaded_by_the_viewer(self):
        self.assertIn("import(`./viewer-idle.js${v}`)", VIEWER)
        self.assertNotRegex(IDLE, r'(?m)^\s*import\s')
        self.assertNotIn('document', re.sub(r'//[^\n]*', '', IDLE))
        self.assertNotIn('window', re.sub(r'//[^\n]*', '', IDLE))

    def test_paused_held_and_off(self):
        v = VIEWER
        tick = v[v.index('function idleTick('):v.index('function setIdle(')]
        # a gentle frame rate, the clock held while the camera moves, frozen while hidden or off the screen
        self.assertIn('idleGap()', tick)
        self.assertIn('I.IDLE.resumeMs', tick)
        self.assertIn('!idle.shown || !idle.seen', tick)
        self.assertIn("'visibilitychange'", v)
        self.assertIn('IntersectionObserver', v)
        self.assertIn("idleTick(now, cam.active || tween || (damped && !cam.turntable))", v)
        # off with reduced motion, Arms out, Quick mode, a whole look, Photo mode
        wanted = v[v.index('function idleWanted('):v.index('function idleFps(')]
        for k in ('calm()', 'armsOut', 'paused', 'lk', "ui?.photo", 'idle.holds === 0'):
            self.assertIn(k, wanted)
        self.assertIn("matchMedia('(prefers-reduced-motion: reduce)')", v)
        # the still pose for photos and pictures
        self.assertIn("bus.on('photo:open', () => holdPose(true))", v)
        self.assertIn("bus.on('photo:close', () => holdPose(false))", v)
        rt = v[v.index('async function renderTo('):v.index('async function renderNow(')]
        self.assertIn('holdPose(true)', rt)
        self.assertIn('holdPose(false)', rt)
        cap = LIGHTING[LIGHTING.index('async function capture('):LIGHTING.index('async function captureNow(')]
        self.assertIn('holdPose?.(true)', cap)
        self.assertIn('holdPose?.(false)', cap)
        # the still picture waits while it plays
        self.assertIn('|| idle.active;', v)

    def test_switch_on_by_default(self):
        v = VIEWER
        self.assertIn('data-wdx-idle', v)
        self.assertIn("'Idle animation'", v)
        self.assertIn("ctx.prefs?.set?.('idle', idle.pick)", v)
        self.assertIn("get on() { return this.pick ?? !view?.software; }", v, 'on unless set off (or a software driver draws)')
        self.assertIn("ib.setAttribute('aria-pressed'", v)
        self.assertIn('ib.disabled = rm', v, 'the switch is off and disabled with reduced motion')
        self.assertIn('holdPose, idle: setIdle', v)

    def test_no_em_dash(self):
        for name, text in (('viewer-idle.js', IDLE),):
            self.assertNotIn(EM, text, name)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Module(unittest.TestCase):
    def test_hold_and_switch_without_a_page(self):
        out = node('''
const V = await import(%s), B = await import(%s), S = await import(%s);
const bus = B.create(), store = S.create({bus, session: null}), kept = {};
const ctx = {bus, store, host: {}, t: s => s, prefs: {get: (k, d) => (k in kept ? kept[k] : d), set(k, x) { kept[k] = x; }}};
const v = V.create(ctx);
v.mount(null);
const holds = [v.holdPose(true), v.holdPose(true), v.holdPose(false), v.holdPose(false), v.holdPose(false)];
const st0 = v.stats().idle;
v.idle(false);
const st1 = v.stats().idle;
console.log(JSON.stringify({holds, st0, st1, kept}));
v.dispose();''' % (url('viewer.js'), url('bus.js'), url('store.js')))
        self.assertEqual(out['holds'], [1, 2, 1, 0, 0], 'holds count and never go under 0')
        self.assertTrue(out['st0']['on'], 'on by default')
        self.assertFalse(out['st0']['active'])
        self.assertFalse(out['st1']['on'])
        self.assertEqual(out['kept'], {'idle': False}, 'the switch is kept per browser (ctx.prefs)')


if __name__ == '__main__':
    unittest.main()
