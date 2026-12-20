// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's camera (lane A, private to viewer.js): where each preset looks from, worked out from the body's
// own bones and size (so it fits Lucia and Jason and any body shape), and eased moves between views that orbit around
// the character instead of cutting through it. three.js comes in as an argument; no DOM, so Node can test it.
export const NAME = 'viewer-camera';
export const LANE = 'A';

// preset -> [the bones it frames, the height of the frame in metres (null: the whole body), the direction it looks
// from, relative to the character facing the camera (+z), x to the character's left]
const SPEC = {
  full: [null, null, [0, 0.05, 1]],
  'three-quarter': [null, null, [0.62, 0.1, 1]],
  back: [null, null, [0.05, 0.06, -1]],
  upper: [['SKEL_Head', 'SKEL_Spine3', 'SKEL_Spine1'], 0.95, [0.32, 0.06, 1]],
  face: [['SKEL_Head'], 0.34, [0.18, 0.03, 1]],
  hands: [['SKEL_R_Hand'], 0.34, [-0.55, 0.3, 1]],
  feet: [['SKEL_L_Foot', 'SKEL_R_Foot'], 0.55, [0.3, 0.42, 1]],
};
export const PRESETS = Object.freeze(Object.keys(SPEC));
export const EASE_MS = 520;
export const easeInOut = t => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

// the view of a preset: {target, position} (Vector3s). at(boneName) -> world Vector3 | null; box: the body's world
// Box3 (arms out); fov in degrees; aspect width/height; side: 'R' or 'L' for hands (the other hand mirrors)
// inset: the share of the view's height covered at the bottom and top (the camera bar), kept clear of the subject
export function presetView(THREE, name, {at, box, fov = 30, aspect = 1, side = 'R', inset = {bottom: 0, top: 0}} = {}) {
  const spec = SPEC[name] || SPEC['three-quarter'];
  const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
  const t = Math.tan(THREE.MathUtils.degToRad(fov) / 2);
  let [bones, h, dir] = spec, target = centre.clone(), w = 0;
  dir = new THREE.Vector3(...dir);
  if (name === 'hands' && side === 'L') { bones = ['SKEL_L_Hand']; dir.x = -dir.x; }
  if (bones) {
    const ps = bones.map(b => at(b)).filter(Boolean);
    if (ps.length) {
      target = ps.reduce((a, p) => a.add(p), new THREE.Vector3()).divideScalar(ps.length);
      if (name === 'face') target.y += 0.06;
      if (name === 'hands') target.y -= 0.03;
      if (name === 'feet') target.y = Math.max(box.min.y + 0.12, target.y);
      if (name === 'upper') {
        const head = at('SKEL_Head'), pelvis = at('SKEL_Pelvis');
        if (head && pelvis) { target.y = (head.y + 0.12 + pelvis.y) / 2; h = Math.max(0.6, (head.y + 0.16 - pelvis.y) * 1.15); }
      }
      w = h * 0.8;
    } else { h = null; dir = new THREE.Vector3(...SPEC['three-quarter'][2]); }
  }
  if (h == null) {
    // the whole body: its height with a margin, and its width as seen from that side (arms out from the front)
    h = size.y * 1.1;
    const side3 = Math.abs(dir.x) / Math.hypot(dir.x, dir.z);
    w = (size.x * (1 - side3 * 0.45) + size.z * side3) * 1.05;
    target.y = box.min.y + size.y * 0.5;
  }
  const lo = Math.min(0.4, Math.max(0, inset.bottom || 0)), hi = Math.min(0.3, Math.max(0, inset.top || 0)), free = 1 - lo - hi;
  const hv = h / free;
  target.y -= hv * (lo - hi) / 2;               // the subject centred in the part of the view left clear
  const dist = Math.max(hv / 2 / t, w / 2 / (t * Math.max(0.2, aspect)));
  const position = target.clone().addScaledVector(dir.normalize(), dist);
  return {target, position, dist};
}

// a move from one view to another along the orbit: the target slides, the camera turns around it (the shorter way)
// and comes closer or goes back. Answers f(k) for k in 0..1 -> {target, position}
export function orbitPath(THREE, from, to) {
  const s0 = new THREE.Spherical().setFromVector3(from.position.clone().sub(from.target));
  const s1 = new THREE.Spherical().setFromVector3(to.position.clone().sub(to.target));
  let dt = s1.theta - s0.theta;
  while (dt > Math.PI) dt -= Math.PI * 2;
  while (dt < -Math.PI) dt += Math.PI * 2;
  const s = new THREE.Spherical();
  return k => {
    const target = from.target.clone().lerp(to.target, k);
    s.radius = Math.exp(Math.log(Math.max(1e-4, s0.radius)) * (1 - k) + Math.log(Math.max(1e-4, s1.radius)) * k);
    s.theta = s0.theta + dt * k;
    s.phi = s0.phi + (s1.phi - s0.phi) * k;
    return {target, position: new THREE.Vector3().setFromSpherical(s).add(target)};
  };
}
