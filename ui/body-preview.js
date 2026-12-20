// Save Garage - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
import * as THREE from 'three';
import * as hair from './wardrobe/viewer-hair.js';
import * as look from './wardrobe/viewer-look.js';
import {greenUp} from './wardrobe/avatar-stream.js';
import * as npc from './wardrobe/viewer-npc.js';
import {bodyPose} from './body3d.js';

// The Wardrobe's +1/-1 files are absolute local transforms, each exported
// against neutral. Subtract neutral first: applying a whole file directly
// would reset unrelated parts of Lucia's or Jason's preset.
export function controlName(label) {
  const [group, part] = label.split(': ');
  if (group === 'Muscle' || group === 'Weight') {
    return 'gc' + group.toLowerCase() + (part === 'obliques' ? 'muffin' : part.replaceAll(' ', ''));
  }
  return ({
    'Chest: height': 'gcchestheight', 'Chest: lift': 'gcbreastheight',
    'Breasts: spacing': 'gcbreastspacing', 'Breasts: plastic': 'gcplasticbreasts',
    'Belly: roundness': 'gcbellyround', 'Chest: volume': 'gcbreasts', 'Butt: shape': 'gcbutt',
    'Hip: height': 'gchipheight', 'Thigh: upper width': 'gchipwidth'
  })[label];
}

export function poseDelta(rest, neutral, target) {
  const changes = new Map();
  for (const key of new Set([...Object.keys(neutral), ...Object.keys(target)])) {
    const home = rest.get(key);
    if (!home) continue;
    const read = (pose, field, i) => {
      const v = pose[key]?.[field];
      if (!v) return home[i].clone();
      if (!Array.isArray(v) || v.length !== (i === 1 ? 4 : 3) || !v.every(Number.isFinite)) throw new Error('Invalid pose');
      return home[i].clone().fromArray(v);
    };
    const t = read(target, 't', 0).sub(read(neutral, 't', 0));
    const r = read(target, 'r', 1).normalize().multiply(read(neutral, 'r', 1).normalize().invert());
    const s = read(target, 's', 2).divide(read(neutral, 's', 2));
    if (!s.toArray().every(x => Number.isFinite(x) && x > 0)) continue;
    if (t.lengthSq() < 1e-12 && Math.abs(r.w) > 1 - 1e-12 && s.toArray().every(x => Math.abs(x - 1) < 1e-6)) continue;
    changes.set(key, {t, r, s});
  }
  return changes;
}

export function blendPose(rest, deltas, amounts) {
  const mixed = new Map(), fallback = {};
  // Fixed order makes overlapping rotations independent of the drag order.
  for (const label of Object.keys(amounts).sort()) {
    const value = amounts[label], control = controlName(label);
    if (!control || !Number.isFinite(value) || !value || Math.abs(value) > 1) continue;
    const minus = value < 0 && deltas.has(control + '-1');
    const delta = deltas.get(control + (minus ? '-1' : '+1'));
    if (!delta?.size) { fallback[label] = value; continue; }
    const w = minus ? -value : value;
    for (const [key, change] of delta) {
      if (!rest.has(key)) continue;
      if (!mixed.has(key)) mixed.set(key, rest.get(key).map(v => v.clone()));
      const [t, r, s] = mixed.get(key);
      t.addScaledVector(change.t, w);
      const q = new THREE.Quaternion().slerp(change.r, Math.abs(w));
      r.premultiply(w < 0 ? q.invert() : q);
      // When only +1 exists, mirror the relative scale by its reciprocal.
      const scale = new THREE.Vector3(1, 1, 1).lerp(change.s, Math.abs(w));
      if (w < 0) s.divide(scale); else s.multiply(scale);
    }
  }
  const bones = {};
  for (const [key, [t, r, s]] of mixed) bones[key] = {t: t.toArray(), r: r.toArray(), s: s.toArray()};
  return {bones, fallback};
}

// Fetch the same controls regardless of a save's contents. Prioritise chest
// controls, limit concurrent downloads and cancel on character change.
const controlCache = new Map();
async function loadControls(urls, rest, signal, ready) {
  if (!urls?.neutral) return;
  async function read(url) {
    if (controlCache.has(url)) return controlCache.get(url);
    const response = await fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', signal});
    if (!response.ok) throw new Error('Pose unavailable');
    const {bones} = await response.json();
    if (!bones || typeof bones !== 'object') throw new Error('Missing pose bones');
    if (controlCache.size >= 128) controlCache.delete(controlCache.keys().next().value);
    controlCache.set(url, bones);
    return bones;
  }
  const neutral = await read(urls.neutral);
  const keys = Object.keys(urls).filter(k => /^gc(?:weight[a-z]+|muscle[a-z]+|chestheight|breastheight|breasts|breastspacing|plasticbreasts|bellyround|butt|hipheight|hipwidth)[+-]1$/.test(k))
    .sort((a, b) => Number(/chest|breast/.test(b)) - Number(/chest|breast/.test(a)));
  async function next() {
    while (keys.length && !signal.aborted) {
      const key = keys.shift();
      try {
        const delta = poseDelta(rest, neutral, await read(urls[key]));
        if (!signal.aborted) ready(key, delta);
      } catch { /* Missing files retain the geometric estimate. */ }
    }
  }
  await Promise.all(Array.from({length: 4}, next));
}

const clamp = x => Math.max(0, Math.min(1, x));

// Some garments carry almost none of the fine chest weights. For close-fitting
// tops, transfer the underlying surface weights once in bind space. Retain the
// original rig at hems and wherever the fabric is far from the skin.
function fitChest(root, garments, rig = null) {
  const cell = .045, grid = new Map();
  const key = (x, y, z) => (x * 1024 + y) * 1024 + z;
  const index = p => [p.x, p.y, p.z].map(x => Math.floor(x / cell));
  const point = (o, i) => new THREE.Vector3().fromBufferAttribute(o.geometry.attributes.position, i).applyMatrix4(o.bindMatrix);
  root.traverse(o => {
    if (!o.isSkinnedMesh || ![].concat(o.material).some(look.isSkin)) return;
    const {skinIndex, skinWeight, position} = o.geometry.attributes;
    const flags = o.skeleton.bones.map(b => /Breast|Pectoralis|Cleavage|Sternum|BraStrap|PecUpper/.test(b.name));
    for (let i = 0; i < position.count; i++) {
      let w = 0;
      for (let k = 0; k < 4; k++) if (flags[skinIndex.getComponent(i, k)]) w += skinWeight.getComponent(i, k);
      if (w < .01) continue;
      const p = point(o, i), id = key(...index(p));
      if (Math.abs(p.x) > .155 || p.z < .035) continue;
      if (!grid.has(id)) grid.set(id, []);
      grid.get(id).push({p, i, skinIndex, skinWeight, skeleton: o.skeleton});
    }
  });
  if (!grid.size) return;
  for (const garment of garments) garment.traverse(o => {
    if (!o.isSkinnedMesh) return;
    if (rig && ![].concat(o.material).some(look.isSkin)) return;
    const g = o.geometry, {skinIndex, skinWeight, position} = g.attributes;
    const bones = [...o.skeleton.bones], inverses = [...o.skeleton.boneInverses];
    const ids = new Map(), indices = new Uint16Array(position.count * 4), weights = new Float32Array(indices.length);
    for (let i = 0; i < position.count; i++) {
      const p = point(o, i), [a, b, c] = index(p), nearby = [];
      for (let x = a - 1; x <= a + 1; x++) for (let y = b - 1; y <= b + 1; y++) for (let z = c - 1; z <= c + 1; z++) {
        const group = grid.get(key(x, y, z));
        if (group) for (const v of group) {
          const d = v.p.distanceToSquared(p);
          if (d < cell * cell) nearby.push({v, d});
        }
      }
      const mix = new Map();
      const add = (id, w) => mix.set(id, (mix.get(id) || 0) + w);
      const closest = nearby.sort((x, y) => x.d - y.d).slice(0, 4);
      const f = closest.length ? clamp((cell - Math.sqrt(closest[0].d)) / .022) *
        clamp((.172 - Math.abs(p.x)) / .035) : 0;
      for (let k = 0; k < 4; k++) add(skinIndex.getComponent(i, k), (1 - f) * skinWeight.getComponent(i, k));
      const sum = closest.reduce((s, x) => s + 1 / (x.d + 1e-5), 0);
      for (const {v, d} of closest) for (let k = 0; k < 4; k++) {
        const j = v.skinIndex.getComponent(v.i, k), source = v.skeleton.bones[j];
        const bone = rig ? rig.get(source.name) : source;
        if (!bone) continue;
        if (!ids.has(bone)) {
          ids.set(bone, bones.length);
          bones.push(bone);
          inverses.push(rig ? bone.matrixWorld.clone().invert() : v.skeleton.boneInverses[j]);
        }
        add(ids.get(bone), f * v.skinWeight.getComponent(v.i, k) / ((d + 1e-5) * sum));
      }
      const top = [...mix].sort((x, y) => y[1] - x[1]).slice(0, 4);
      const total = top.reduce((s, pair) => s + pair[1], 0);
      if (!(total > 0)) {
        for (let k = 0; k < 4; k++) {
          indices[i * 4 + k] = skinIndex.getComponent(i, k);
          weights[i * 4 + k] = skinWeight.getComponent(i, k);
        }
        continue;
      }
      top.forEach(([id, w], k) => { indices[i * 4 + k] = id; weights[i * 4 + k] = w / total; });
    }
    if (!ids.size) return;
    g.setAttribute('skinIndex', new THREE.BufferAttribute(indices, 4));
    g.setAttribute('skinWeight', new THREE.BufferAttribute(weights, 4));
    o.bind(new THREE.Skeleton(bones, inverses), o.bindMatrix);
  });
}

// Read only the Wardrobe's validated character assets. A staged player-model
// hash may identify the same entry as a named Character look.
let indexCache;
async function resolveCharacter(character, who, assets, model) {
  if (model === 'own') return character;
  if (!assets?.base || model === 'mixed') return null;
  const path = /^(?!.*\.\.)[A-Za-z0-9_./-]+\.json$/.test(assets.npc) ? assets.npc : npc.INDEX;
  const url = new URL(path, assets.base).href;
  if (!url.startsWith(assets.base)) return null;
  if (indexCache?.url !== url) {
    const data = fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout?.(20000)})
      .then(r => { if (!r.ok) throw new Error('No NPC index'); return r.json(); }).then(doc => ({doc, parsed: npc.readIndex(doc, assets.base)}));
    indexCache = {url, data};
  }
  const current = indexCache;
  const {doc, parsed} = await current.data.catch(error => {
    if (indexCache === current) indexCache = null;
    throw error;
  });
  let id = model;
  if (model.startsWith('#')) {
    const hash = model.slice(1).toLowerCase().replace(/^0x/, '');
    id = Object.keys(parsed?.[who] || {}).find(k => doc.looks[who][k].hash === hash);
  }
  const selected = npc.charFor(character, parsed?.[who]?.[id]);
  // Several NPC exports have only eyebrows. Keep those and attach just the
  // player's scalp strands in that case.
  if (selected && !doc.looks[who][id].hair?.pieces?.some(p => p.slot === 'hair')) {
    selected.scalp = character.hair;
  }
  return selected;
}

// Keep the shipped scale approximation for controls without a usable rig export.
// A control contributes through exactly one of the two paths, including while loading.
export function previewPose(rest, deltas, values) {
  const {bones, fallback} = blendPose(rest, deltas, values);
  for (const [name, {s}] of Object.entries(bodyPose(fallback).bones)) {
    if (bones[name]) bones[name].s = bones[name].s.map((v, i) => v * s[i]);
    else bones[name] = {s};
  }
  return {bones};
}

// The control files are sparse, absolute PLAYER poses. For a bone omitted by
// neutral, subtract the player's rest transform even when viewing an NPC.
// Otherwise the difference between two characters becomes part of the slider.
const referenceRigs = new WeakMap();
function rememberRig(root, player) {
  const reference = new Map();
  root.traverse(b => {
    if (b.isBone && !reference.has(b.name)) reference.set(b.name, [b.position.clone(), b.quaternion.clone(), b.scale.clone()]);
  });
  referenceRigs.set(player, reference);
  return reference;
}

async function referenceRig(viewer, player, signal, disposeTree) {
  if (referenceRigs.has(player)) return referenceRigs.get(player);
  const root = await viewer.open(player.base.web, {signal});
  try {
    return rememberRig(root, player);
  } finally { disposeTree(root); }
}

export function bindControls(viewer, player, signal, redraw, disposeTree) {
  const {rest} = viewer.base, deltas = new Map();
  let pending = false;
  referenceRig(viewer, player, signal, disposeTree).then(reference => loadControls(player.poses, reference, signal, (key, delta) => {
    deltas.set(key, delta);
    if (!pending) {
      pending = true;
      requestAnimationFrame(() => {
        pending = false;
        if (!signal.aborted) redraw();
      });
    }
  })).catch(() => {}); // No neutral file: retain bodyPose.
  return values => previewPose(rest, deltas, values);
}

// A long sleeve can leave the swapped model's upper arm visible around
// the silhouette. Use the viewer's coverage mask only inside the sleeve.
function coverSleeves(root, jacket) {
  const p = new THREE.Vector3(), bands = new Map();
  // In the bind pose the arms extend along X. Require fabric in every
  // 4 cm band from shoulder to forearm before treating one as a sleeve.
  jacket.traverse(o => {
    if (!o.isSkinnedMesh) return;
    const {position} = o.geometry.attributes;
    for (let i = 0; i < position.count; i++) {
      p.fromBufferAttribute(position, i).applyMatrix4(o.bindMatrix);
      if (p.y < 0) continue;
      const k = Math.round(p.x / .04);
      if (!bands.has(k)) bands.set(k, [Infinity, -Infinity]);
      const limits = bands.get(k);
      limits[0] = Math.min(limits[0], p.y);
      limits[1] = Math.max(limits[1], p.y);
    }
  });
  for (let k = 5; k <= 12; k++) if (!bands.has(k) || !bands.has(-k)) return;
  root.traverse(o => {
    if (!o.isSkinnedMesh || ![].concat(o.material).some(look.isSkin)) return;
    const {position} = o.geometry.attributes, mask = new Uint8Array(position.count);
    for (let i = 0; i < position.count; i++) {
      p.fromBufferAttribute(position, i).applyMatrix4(o.bindMatrix);
      if (p.y <= .04 || Math.abs(p.x) <= .17 || Math.abs(p.x) >= .47) continue;
      const band = bands.get(Math.round(p.x / .04));
      if (band && p.y > band[0] - .04 && p.y < band[1] + .04) mask[i] = 1;
    }
    o.userData.sgCover = mask;
  });
}

// A heel's shoe mesh already has an arch, but the exported bare foot is flat.
// Measure the sole below the ball of the foot in shared bind space. This also
// handles colour/print variants whose filenames are absent from HEELS.
export function heelDrop(sole, foot) {
  const gap = foot - sole;
  return gap > .032 && gap < .15 ? Math.min(.105, gap - .008) : 0;
}

function fitFeet(root, shoes) {
  if (!shoes.length) return false;
  const p = new THREE.Vector3();
  let fitted = false;
  root.traverse(o => {
    if (!o.isSkinnedMesh || ![].concat(o.material).some(look.isSkin)) return;
    const joint = name => {
      const i = o.skeleton.bones.findIndex(b => b.name === name);
      return i < 0 ? null : new THREE.Vector3().setFromMatrixPosition(o.skeleton.boneInverses[i].clone().invert());
    };
    const ankle = joint('SKEL_L_Foot'), toe = joint('SKEL_L_Toe0');
    if (!ankle || !toe || toe.z <= ankle.z) return;
    const pos = o.geometry.attributes.position;
    let floor = Infinity, sole = Infinity;
    for (let i = 0; i < pos.count; i++) {
      p.fromBufferAttribute(pos, i).applyMatrix4(o.bindMatrix);
      if (Math.abs(p.z - toe.z) < .04) floor = Math.min(floor, p.y);
    }
    for (const shoe of shoes) shoe.traverse(mesh => {
      if (!mesh.isSkinnedMesh) return;
      const a = mesh.geometry.attributes.position;
      for (let i = 0; i < a.count; i++) {
        p.fromBufferAttribute(a, i).applyMatrix4(mesh.bindMatrix);
        if (Math.abs(p.z - toe.z) < .05) sole = Math.min(sole, p.y);
      }
    });
    const drop = heelDrop(sole, floor);
    if (!drop) return;
    const inverse = o.bindMatrix.clone().invert(), next = pos.clone();
    for (let i = 0; i < pos.count; i++) {
      p.fromBufferAttribute(pos, i).applyMatrix4(o.bindMatrix);
      if (p.y >= ankle.y + .03) continue;
      const t = THREE.MathUtils.smoothstep(p.z, ankle.z - .01, toe.z + .018) *
        (1 - THREE.MathUtils.smoothstep(p.y, toe.y, ankle.y + .03));
      p.y -= drop * t;
      p.z -= drop * .76 * t;
      p.applyMatrix4(inverse);
      next.setXYZ(i, p.x, p.y, p.z);
    }
    // Keep the authored split normals and seams on the rest of the leg.
    o.geometry.setAttribute('position', next);
    fitted = true;
  });
  return fitted;
}

// Exported helper meshes can push the bounds far beyond the visible figure.
// Aim at the posed skeleton so the full-body presets and reset agree.
export function frameBody(v) {
  v.frame();
  const at = name => v.base.bones.get('SKEL_' + name)?.getWorldPosition(new THREE.Vector3());
  const head = at('Head'), left = at('L_Foot'), right = at('R_Foot'), hips = at('Pelvis');
  if (!v.home || !head || !left || !right || !hips) return;
  const feet = left.add(right).multiplyScalar(.5);
  const height = head.y - feet.y;
  if (height < .5) return;
  const target = v.home.target;
  target.copy(hips).lerp(head, .25);
  target.y = feet.y + height * .52;
  const distance = height * Math.max(.68, .29 / v.camera.aspect) / Math.tan(THREE.MathUtils.degToRad(v.camera.fov / 2));
  v.home.position.copy(target).addScaledVector(v.view, distance);
}

// Load a complete outfit before swapping the visible body. Keep all geometry
// local to this viewer: fitting a top must never change the Wardrobe's cache.
export async function dress(viewer, player, {who, model, pieces, assets, baked, tier, signal, disposeTree}) {
  const C = await resolveCharacter(player, who, assets, model);
  const slots = new Set(pieces.map(g => g.slot));
  if (!C || (!baked && !slots.has('full') && !(slots.has('bottom') && (slots.has('top') || slots.has('outer'))))) {
    throw Object.assign(new Error('No complete model'), {code: 'none'});
  }
  const pending = new Set();
  async function open(src) {
    signal.throwIfAborted();
    const obj = await viewer.open(src, {signal});
    pending.add(obj);
    signal.throwIfAborted();
    look.fixNormals(obj, greenUp(src.url));
    return obj;
  }
  try {
    const root = await open(tier(baked?.src || C.base));
    const clothes = [];
    for (const g of pieces) clothes.push(await open(tier(g.src)));
    look.weldSeams(THREE, root);
    look.markInset(THREE, root);
    look.patchTree(THREE, root, look.pieceUniforms(THREE), {base: true});
    const heels = fitFeet(root, clothes.filter((_, i) => pieces[i].slot === 'feet'));
    viewer.useBase(root, {meshLayers: baked ? {} : C.layers});
    pending.delete(root);
    if (C === player && !baked) referenceRigs.set(player, viewer.base.rest);
    // Some swaps keep the same joints but weight the torso to a much coarser
    // set of bones. Transfer the player's finer weights in bind space without
    // replacing the swap's geometry, skeleton, textures or rest proportions.
    if (who === 'lucia' && C !== player && !baked) {
      try {
        const source = await open(tier(player.base));
        rememberRig(source, player);
        root.updateMatrixWorld(true);
        fitChest(source, [root], viewer.base.bones);
      } catch { signal.throwIfAborted(); }
    }
    const jacket = clothes[pieces.findIndex(g => g.slot === 'outer' || g.slot === 'full')];
    if (jacket) coverSleeves(root, jacket);
    const covered = new Set(pieces.flatMap(g => (g.hides || []).map(([layer]) => layer)));
    root.traverse(o => {
      if (covered.has(o.userData.sgLayer)) for (const m of [].concat(o.material || [])) {
        if (m.userData.sgInset) m.userData.sgInset.value = slots.has('outer') ? .044 : slots.has('full') ? .028 : .015;
      }
    });
    clothes.forEach((obj, i) => {
      const {layer, hides, tint} = pieces[i];
      const uniforms = look.pieceUniforms(THREE);
      // Move only covered inner layers behind the outer garment in depth.
      const coveredBy = pieces.filter(g => g !== pieces[i] && g.hides?.some(([id, mask]) => id === layer && /[1-9a-f]/i.test(mask)));
      uniforms.sgInset.value = coveredBy.length ? .032 : 0;
      viewer.putSlot('fit-' + i, obj, {layer, hides, tint, defer: true});
      // putSlot may clone tinted materials. Patch the final instances.
      look.patchTree(THREE, obj, uniforms);
      pending.delete(obj);
    });
    if (who === 'lucia') fitChest(root, clothes.filter((_, i) => ['top', 'outer', 'full'].includes(pieces[i].slot)));
    viewer.cull(false);
    const head = viewer.base.bones.get('SKEL_Head');
    // Parent strand files to the head in bind space so they follow stance and idle.
    const strands = baked ? baked.hair : C.hair;
    const face = strands?.hdp && tier(strands) === strands.hdp && strands.hdpFace;
    for (const files of [C.scalp, face && {web: face}, strands]) {
      if (!files || !head) continue;
      try {
        const src = tier(files), obj = await open(src);
        if (files === C.scalp) {
          const remove = [];
          obj.traverse(o => { if (o.isLine && hair.slotOf(o) !== 'hair') remove.push(o); });
          for (const line of remove) { line.removeFromParent(); disposeTree(line); }
        }
        const shared = hair.sharedUniforms(THREE);
        viewer.renderer.getDrawingBufferSize(shared.sgRes.value);
        await hair.buildAll(THREE, obj, {shared, tier: src === files.hdp ? 'hdp' : src === files.hd ? 'hd' : 'web',
          phone: viewer.quality !== 'hd', msaa: viewer.quality !== 'simple'});
        signal.throwIfAborted();
        look.patchTree(THREE, obj, look.pieceUniforms(THREE), {shared, lod: hair.hairLod(THREE)});
        head.attach(obj);
        pending.delete(obj);
      } catch { signal.throwIfAborted(); } // Hair is optional.
    }
    return heels;
  } finally {
    pending.forEach(disposeTree);
  }
}
