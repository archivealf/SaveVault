// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Body sliders' "View in 3D" preview (GitHub #465) shapes the SAME real character body the Wardrobe's 3D view uses:
// app.js loads Lucia's or Jason's base model through the models3d plumbing (viewer3d.js loadBase), then hands this
// module's bodyPose() to viewer.setPose(). Nothing is downloaded or embedded here; this file is pure maths, no three.js
// and no game asset. It turns the Body slider amounts into a body shape {bones: {name: {s}}} the viewer lays over the
// base skeleton's rest pose, so the real mesh morphs the way the game's body sliders do. Since 1.64.0 the preview runs
// the Wardrobe's own idle animation (ui/wardrobe/viewer-idle.js) over this shape, so the body breathes and shifts while
// a slider reshapes it; the idle only turns bones (quaternions), this only scales them, so the two never fight.
//
// APPROXIMATE. The game's body sliders are blend shapes on its own rig; here we scale the matching skeleton bones, which
// is an honest approximation of that blend on the real body (the section's banner says so). A slider left alone (absent)
// contributes nothing, so a region no slider touched comes out at its rest size and is left out of the pose, never
// guessed. Weight and Chest: volume axes run -1 to +1, Muscle 0 to 1, Butt: shape and Thigh: upper width 0 to 1 (the
// same names the sliders carry, see app.js CL_SLIDER_HELP). Region names that are not in the dict keep the bone at rest.
//
// Every size (girth) slider maps to a bone scale here: the twelve Weight axes, the fourteen Muscle axes, Chest: volume,
// Butt: shape and Thigh: upper width. The three vertical-position sliders (Chest: height, Chest: lift, Hip: height) move
// a feature up or down, which the game does with blend shapes; the shared body rig has no bone to scale for them (and a
// setPose translation would need each bone's rest position, which a body shape does not carry), so they are left at
// rest here rather than faked. The banner over the preview frames the whole thing as approximate.
//
// WHY UNIFORM SCALE. Each bone is scaled the same on x, y and z. Uniform scale commutes with a bone's rest rotation, so
// there is no shear where the skeleton turns (the spine into an arm, the pelvis into a splayed thigh) and no axis to get
// backwards. A girth change grows its segment a touch in length too, which reads as a bigger or smaller person; the game
// blend is finer, but this stays smooth and can never spike, invert or go NaN. Each bone's LOCAL scale is its intended
// world girth over its parent's, down the standard RAGE skeleton (SKEL_Pelvis -> SKEL_Spine_Root -> SKEL_Spine0..6, and
// the limbs off those), so one region's size does not cascade into the next, and the head, hands and feet are held at
// their own size over the neck, forearms and calves.

const clamp = (v, lo, hi) => (Number.isFinite(v) ? (v < lo ? lo : v > hi ? hi : v) : lo);

// the lowest and highest world girth a region may reach, so a maxed slider is clearly visible but still a body
export const BODY_MIN = 0.80;
export const BODY_MAX = 1.34;

// A body shape for viewer3d's setPose, from the Body slider amounts. regions: {sliderName: amount}. Returns
// {bones: {boneName: {s: [x, y, z]}}} with only the bones that move; an untouched region is left out (rest pose).
export function bodyPose(regions) {
  regions = regions || {};
  const w = n => clamp(regions[n] ?? 0, -1, 1);       // Weight / Chest / Hip axes, -1 to +1
  const m = n => clamp(regions[n] ?? 0, 0, 1);        // Muscle axes, 0 to 1
  const p = n => clamp(regions[n] ?? 0, 0, 1);        // Butt: shape, Thigh: upper width, 0 to 1 (absent is 0 = base)
  const F = x => clamp(x, BODY_MIN, BODY_MAX);        // a region's world girth: never collapses or spikes

  // the world girth of each region (1 is rest). An absent slider adds 0, so a region with no slider touched is 1.
  // Weight axes run slim (-1) to full (+1); Muscle axes 0 to 1 always ADD girth (more muscle = a fuller segment, the
  // honest read of a bone scale); Chest: volume is the headline chest/bust slider, so it carries the most weight on the
  // upper chest. Abs/obliques muscle adds only a touch (a firmed stomach is not a round one). The girth of butt and
  // hips sits on the pelvis, and feeds a little into the thigh tops so the seat and the legs grow together.
  const hip = F(1 + 0.16 * w('Weight: hip') + 0.10 * m('Muscle: hip')
    + 0.13 * p('Butt: shape') + 0.13 * w('Weight: butt') + 0.09 * m('Muscle: butt'));
  const lowBelly = F(1 + 0.18 * w('Weight: belly') + 0.10 * w('Weight: obliques')
    + 0.03 * m('Muscle: belly') + 0.03 * m('Muscle: obliques'));
  const waist = F(1 + 0.12 * w('Weight: belly') + 0.13 * w('Weight: obliques')
    + 0.02 * m('Muscle: belly') + 0.04 * m('Muscle: obliques'));
  const chest = F(1 + 0.20 * w('Chest: volume') + 0.13 * w('Weight: chest') + 0.10 * w('Weight: back')
    + 0.15 * m('Muscle: chest') + 0.11 * m('Muscle: back'));
  const neck = F(1 + 0.15 * w('Weight: neck') + 0.13 * m('Muscle: neck'));
  const shoulder = F(1 + 0.16 * w('Weight: shoulder') + 0.16 * m('Muscle: shoulder'));
  const armBulk = Math.max(m('Muscle: upper arm'), m('Muscle: biceps'), m('Muscle: triceps'));
  const upperArm = F(1 + 0.16 * w('Weight: upper arm') + 0.18 * armBulk);
  const forearm = F(1 + 0.15 * w('Weight: forearm') + 0.15 * m('Muscle: forearm'));
  const thigh = F(1 + 0.16 * w('Weight: thigh') + 0.15 * m('Muscle: thigh') + 0.13 * p('Thigh: upper width')
    + 0.05 * p('Butt: shape') + 0.05 * w('Weight: butt'));
  const calf = F(1 + 0.15 * w('Weight: calf') + 0.14 * m('Muscle: calf'));

  const bones = {};
  // local = this region's world girth over its parent's; skip a bone that would sit at its parent's size (no change
  // from rest down this chain), so an untouched region never writes a bone
  const set = (name, world, parentWorld) => {
    const local = world / parentWorld;
    if (!Number.isFinite(local) || Math.abs(local - 1) < 1e-3) return;
    bones[name] = {s: [local, local, local]};
  };
  // trunk, bottom to top: pelvis (hips), the lower spine (belly), the mid spine (waist), the upper spine (chest). The
  // spine bones above the one set here inherit its size, so the chest size reaches the clavicles and neck that hang off
  // the top of the spine, whichever spine bone that is.
  set('SKEL_Pelvis', hip, 1);
  set('SKEL_Spine_Root', lowBelly, hip);
  set('SKEL_Spine1', waist, lowBelly);
  set('SKEL_Spine2', chest, waist);
  // neck over the chest, and the head held at its own size over the neck
  set('SKEL_Neck0', neck, chest);
  set('SKEL_Head', 1, neck);
  // both sides: shoulder off the chest, the arm down from it, and the hand held at its own size; the leg down from the
  // hip, and the foot held at its own size
  for (const s of ['L', 'R']) {
    set(`SKEL_${s}_Clavicle`, shoulder, chest);
    set(`SKEL_${s}_UpperArm`, upperArm, shoulder);
    set(`SKEL_${s}_Forearm`, forearm, upperArm);
    set(`SKEL_${s}_Hand`, 1, forearm);
    set(`SKEL_${s}_Thigh`, thigh, hip);
    set(`SKEL_${s}_Calf`, calf, thigh);
    set(`SKEL_${s}_Foot`, 1, calf);
  }
  return {bones};
}

export default bodyPose;
