// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's idle animation (lane A, driven by viewer.js; since 1.64.0 also shared by the editor's Body sliders
// 3D preview, slideranim-164, so that preview breathes like the Wardrobe): Lucia and Jason breathe, shift
// their weight from hip to hip and move their head and arms a little, instead of holding the game's idle frame stiffly.
// It is made here, procedurally, over the standing pose (viewer-stances.js): a few smooth waves (CHANNELS) turn a few
// bones (RIG) by at most a degree or two, so the outfit stays easy to look at.
//
// How a bone turns: every RIG line names a bone, an axis in the character's own space (x to the character's left, y up,
// z towards the front) and how far a channel turns it. The axis is put into the space of the bone's parent once, when
// the rig is bound (bind), so each frame is one small turn put in front of the bone's standing rotation, with no new
// objects made (apply). The thighs turn back by what the pelvis turned (COUNTER), so the feet stay where they stand.
// Skinned clothes follow by themselves: they are bound to the body's own bones (Viewer.bindToBase). A piece's own copy
// of a body bone (a grafted bone, same name, another rest pose) is turned as the body's is. What isn't skinned (strand
// hair, a few accessories) is carried by the bone it sits on (bind's `loose`: the head for most), as viewer.js does for
// the standing pose.
//
// The face has no eyelid bones the body's skin uses (the head's eyelids are not rigged in our export), so there is no
// blink. three.js comes in as an argument; no DOM, so Node can import and test this file.
export const NAME = 'viewer-idle';
export const LANE = 'A';
export const IDLE = Object.freeze({
  // frames a second while only the idle animation moves (the view draws nothing in between): a desktop, a phone or
  // Simple quality, a software graphics driver
  fps: Object.freeze({desktop: 30, phone: 24, slow: 12}),
  inMs: 1400,          // the motion fades in from the still pose
  outMs: 450,          // and back to it when it is turned off
  resumeMs: 1200,      // after the camera stopped moving, the motion waits this long before it carries on
  maxStepMs: 100,      // a long frame (a busy page, a tab back from the background) moves the clock this much at most
  duty: 4,             // where an idle frame costs much, the next comes this many frame times later (a quarter of the time)
});
// the waves, each between -1 and 1 (periods in seconds, never a common multiple, so the whole never visibly repeats)
export const CHANNELS = Object.freeze(['breath', 'shift', 'sway', 'turn', 'nod', 'armL', 'armR', 'foreL', 'foreR']);
const TAU = Math.PI * 2;
const wave = (t, p, ph = 0) => Math.sin(TAU * t / p + ph);
// the channels at time t (seconds) into out (a Float32Array of CHANNELS.length): smooth and continuous for any t
export function channels(t, out = new Float32Array(CHANNELS.length)) {
  const breath = wave(t, 4.8) * 0.85 + wave(t, 2.4, 1.2) * 0.15;
  const arm = (tt, ph) => (wave(tt, 4.8) * 0.85 + wave(tt, 2.4, 1.2) * 0.15) * 0.55 + wave(tt, 6.3, ph) * 0.45;
  out[0] = breath;
  out[1] = wave(t, 11.3) * 0.8 + wave(t, 4.1, 1.1) * 0.2;                 // weight from one hip to the other
  out[2] = wave(t, 13.7, 0.6);                                             // the hips turning a little
  out[3] = wave(t, 9.3, 2.0) * 0.72 + wave(t, 3.7, 0.3) * 0.28;            // the head turning
  out[4] = wave(t, 7.1, 0.9) * 0.8 + breath * 0.2;                         // the head nodding, with the breath
  out[5] = arm(t, 0);
  out[6] = arm(t, 1.7);
  out[7] = arm(t - 0.45, 0);                                               // the forearms follow a moment later
  out[8] = arm(t - 0.45, 1.7);
  return out;
}
const CH = Object.fromEntries(CHANNELS.map((c, i) => [c, i]));
// [bone, axis, [[channel, radians at full motion], ...]]. Axes are the character's: x its left, y up, z its front;
// a turn about x tips the bone's top forwards, about z lifts its left side, about y turns it to its left
export const RIG = Object.freeze([
  ['SKEL_Pelvis', 'z', [['shift', 0.014]]],
  ['SKEL_Pelvis', 'y', [['sway', 0.012]]],
  ['SKEL_Spine_Root', 'z', [['shift', 0.008]]],
  ['SKEL_Spine_Root', 'y', [['sway', 0.008]]],
  ['SKEL_Spine3', 'z', [['shift', -0.014]]],
  ['SKEL_Spine4', 'x', [['breath', -0.006]]],
  ['SKEL_Spine5', 'x', [['breath', -0.007]]],
  ['SKEL_Spine6', 'x', [['breath', -0.005]]],
  ['SKEL_Neck0', 'x', [['breath', 0.008]]],
  ['SKEL_Neck1', 'y', [['turn', 0.014]]],
  ['SKEL_Neck1', 'z', [['shift', 0.006]]],
  ['SKEL_Head', 'y', [['turn', 0.026]]],
  ['SKEL_Head', 'x', [['nod', 0.014], ['breath', 0.004]]],
  ['SKEL_L_Clavicle', 'z', [['breath', 0.018]]],
  ['SKEL_R_Clavicle', 'z', [['breath', -0.018]]],
  ['SKEL_L_UpperArm', 'z', [['breath', -0.016]]],
  ['SKEL_R_UpperArm', 'z', [['breath', 0.016]]],
  ['SKEL_L_UpperArm', 'x', [['armL', 0.02]]],
  ['SKEL_R_UpperArm', 'x', [['armR', 0.02]]],
  ['SKEL_L_Forearm', 'x', [['foreL', -0.024]]],
  ['SKEL_R_Forearm', 'x', [['foreR', -0.024]]],
]);
// [bone, the parent whose turn it takes back]: the legs keep their direction in the world, so the feet stay planted
export const COUNTER = Object.freeze([['SKEL_L_Thigh', 'SKEL_Pelvis'], ['SKEL_R_Thigh', 'SKEL_Pelvis']]);
const AXES = {x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1]};
// how much of the motion shows at a share k (0..1) of its fade: eased at both ends
export const ease = k => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));

// The rig over one body. bind(base, {grafted, loose}) reads the bones' standing pose (which must be on them then);
// apply(t, amp) poses them at time t (seconds) with amp (0..1) of the motion; neutral() puts the standing pose back.
// base: {root, bones: Map(name -> Bone)} (Viewer.base); grafted: [Bone] (the pieces' own copies of body bones);
// loose: [{root, bone}] (an unskinned piece's root and the body bone it follows)
export function createIdle(THREE) {
  const q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), qa = new THREE.Quaternion(), qb = new THREE.Quaternion();
  const ax = new THREE.Vector3(), m = new THREE.Matrix4(), m2 = new THREE.Matrix4();
  const ch = new Float32Array(CHANNELS.length);
  let targets = [], counters = [], loose = [], base = null, posed = false;
  // a bone's parent's rotation in the character's space (the base root's)
  function parentRot(b, rootInv, out) {
    if (!b.parent) return out.identity();
    b.parent.updateWorldMatrix(true, false);
    m.multiplyMatrices(rootInv, b.parent.matrixWorld);
    const p = new THREE.Vector3(), s = new THREE.Vector3();
    m.decompose(p, out, s);
    return out;
  }
  // (whoever binds puts the standing pose back first, with neutral(), or knows the bones were posed afresh: forget())
  function bind(b, {grafted = [], loose: free = []} = {}) {
    posed = false;
    base = b;
    targets = []; counters = []; loose = [];
    if (!b?.bones || !b.root) return api;
    b.root.updateWorldMatrix(true, false);
    const rootInv = new THREE.Matrix4().copy(b.root.matrixWorld).invert();
    const byName = new Map();
    for (const g of grafted) if (g?.isBone || g?.isObject3D) (byName.get(g.name) || byName.set(g.name, []).get(g.name)).push(g);
    const rigFor = (bone, name) => {
      const lines = RIG.filter(r => r[0] === name);
      if (!lines.length) return;
      const pr = parentRot(bone, rootInv, new THREE.Quaternion()).invert();
      targets.push({bone, rest: bone.quaternion.clone(), turns: lines.map(([, a, list]) => ({
        axis: new THREE.Vector3(...AXES[a]).applyQuaternion(pr).normalize(), ch: Int8Array.from(list.map(x => CH[x[0]])), gain: Float32Array.from(list.map(x => x[1]))}))});
    };
    for (const name of new Set(RIG.map(r => r[0]))) {
      const bone = b.bones.get(name);
      if (bone) rigFor(bone, name);
      for (const g of byName.get(name) || []) rigFor(g, name);
    }
    for (const [name, parent] of COUNTER) {
      const p = b.bones.get(parent), pt = targets.find(x => x.bone === p);
      if (!pt) continue;
      for (const bone of [b.bones.get(name), ...(byName.get(name) || [])].filter(Boolean)) {
        if (bone.parent !== p) continue;                // a grafted copy hung elsewhere keeps its own direction
        counters.push({bone, rest: bone.quaternion.clone(), parent: pt, restInv: pt.rest.clone().invert()});
      }
    }
    for (const x of free) {
      if (!x?.root || !x.bone) continue;
      x.bone.updateWorldMatrix(true, false);
      x.root.updateWorldMatrix(true, false);
      const P = x.root.parent ? x.root.parent.matrixWorld.clone() : new THREE.Matrix4();
      loose.push({root: x.root, bone: x.bone, rest: x.root.matrix.clone(), boneInv: x.bone.matrixWorld.clone().invert(), P, Pinv: P.clone().invert()});
    }
    return api;
  }
  // the pose at time t with amp of the motion; answers whether anything was turned
  function apply(t, amp = 1) {
    if (!targets.length) return false;
    if (!(amp > 0)) { neutral(); return false; }
    channels(t, ch);
    // plain index loops: nothing is made per frame
    for (let i = 0; i < targets.length; i++) {
      const T = targets[i];
      q.copy(T.rest);
      for (let j = 0; j < T.turns.length; j++) {
        const turn = T.turns[j];
        let a = 0;
        for (let k = 0; k < turn.ch.length; k++) a += ch[turn.ch[k]] * turn.gain[k];
        q2.setFromAxisAngle(turn.axis, a * amp);
        q.premultiply(q2);
      }
      T.bone.quaternion.copy(q);
    }
    // the parent turned by A (its new rotation times its standing one's inverse): the child takes rest^-1 A^-1 rest
    for (let i = 0; i < counters.length; i++) {
      const C = counters[i];
      qa.copy(C.parent.bone.quaternion).multiply(C.restInv).invert();
      qb.copy(C.restInv).multiply(qa).multiply(C.parent.rest);
      C.bone.quaternion.copy(qb).multiply(C.rest);
    }
    if (loose.length) {
      for (let i = 0; i < loose.length; i++) {
        const L = loose[i];
        L.bone.updateWorldMatrix(true, false);
        // the bone's move in the world since the standing pose, in the piece's parent's space, in front of the piece
        m.multiplyMatrices(L.bone.matrixWorld, L.boneInv);
        m2.multiplyMatrices(L.Pinv, m).multiply(L.P).multiply(L.rest);
        L.root.matrix.copy(m2);
        L.root.matrix.decompose(L.root.position, L.root.quaternion, L.root.scale);
        L.root.matrixWorldNeedsUpdate = true;
      }
    }
    posed = true;
    return true;
  }
  // the standing pose again (bones and loose pieces as bind found them)
  function neutral() {
    if (!posed) return false;
    for (const T of targets) T.bone.quaternion.copy(T.rest);
    for (const C of counters) C.bone.quaternion.copy(C.rest);
    for (const L of loose) { L.root.matrix.copy(L.rest); L.root.matrix.decompose(L.root.position, L.root.quaternion, L.root.scale); L.root.matrixWorldNeedsUpdate = true; }
    posed = false;
    return true;
  }
  // drop the rig without touching the bones (they were posed afresh, Viewer.setStance)
  function forget() { posed = false; targets = []; counters = []; loose = []; base = null; }
  function dispose() { neutral(); forget(); }
  const api = {bind, apply, neutral, forget, dispose, get posed() { return posed; }, get base() { return base; },
    stats: () => ({bones: targets.length, counters: counters.length, loose: loose.length})};
  return api;
}
