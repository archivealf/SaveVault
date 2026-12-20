// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The 3D viewer behind View in 3D, the Wardrobe's 3D outfit editor and the garage. app.js imports it only when a 3D
// view first opens. It uses three.js 0.170.0 (ui/vendor/three, MIT, unmodified) through the page's import map, and
// meshoptimizer's reference decoder (ui/vendor/meshoptimizer, MIT, unmodified: plain JavaScript, no WASM and no worker,
// so the page's Content-Security-Policy stays as it is) for the Save Garage assets' EXT_meshopt_compression.
//
// SOURCES. A model is {url, size} (or an ArrayBuffer). Only two kinds of address are ever fetched: this server's
// /api/models3d/file (GTA VI Explorer's files, which the engine fetches and checks, engine/models3d.py) and files of
// the Save Garage assets base the player set (the page's Content-Security-Policy allows that one origin and no other).
// Every file is checked before it is parsed (checkGlb, the same check as models3d.check_glb, plus meshopt, which this
// viewer decodes itself): a glTF 2.0 binary with all its buffers and images inside it. The loader's URL modifier
// refuses any other address on top, so a model can't make the page load anything from anywhere else. Pictures inside a
// model are read as <img> from blob: URLs (img-src), never fetched, so the demo's connect-src 'self' is enough.
//
// LOOK. Physically based materials as the files have them (normal maps, specular), image-based lighting from three.js's
// RoomEnvironment (made here, nothing downloaded), ACES tone mapping, sRGB output, a soft shadow on a floor, and
// either studio lights (key, fill, rim) or the room light alone. Phones get a lower pixel ratio.
//
// API (one Viewer per 3D view):
//   show(src)                       one model on its own (a garment, a vehicle), framed
//   loadBase(src, {meshLayers})     a character's skinned body: garments then attach to its skeleton
//   setSlot(slot, src, {tint, layer, hides, defer})  add or replace a piece (skinned pieces are bound to the base's
//                                   bones by name; bones the base lacks are grafted under their parent)
//   removeSlot(slot)                take a slot's piece off
//   cull()                          hide the triangles other worn pieces cover (the game's layer masks)
//   setTint(slot, rgb | null)       a garment's colour, multiplied into its material (the preset's RGB)
//   setPose(pose | null)            a body shape: {bones: {name: {t, r, s}}} over the base skeleton's rest pose
//   setStance(stance | null)        a standing pose over the body shape: {bones: {name: {r, t}}}, r a rotation from rest
//                                   (posed = shaped x r), t a move of the bone in its parent's space (the new Wardrobe)
//   highlight(slot | null)          make one piece stand out
//   setHidden(slot, hidden)         hide a piece from view only (its layer masks stop applying too)
//   preset(name)                    a camera preset on a character: front, back, left, right, face, torso, legs, feet,
//                                   hands or reset
//   hideBase(test)                  hide the base's meshes whose material name test(name) is true (a piece it wears)
//   loadVehicle(src, {paint})       a vehicle; paint: material-name parts that are its paint
//   setConfig(src)                  another configuration of the vehicle (its paint stays)
//   setPart(name, src | null)       add, replace or remove a part model
//   setPaint(rgb | null)            the paint colour, where the materials allow
//   setPieces(files)                a gun (1.57.0): its parts as pieces in the weapon's space; a later call swaps
//                                   only the pieces that changed (guns3d.js build and swap)
//   setLights('studio' | 'room'), setSpin(on), rotate(dx, dy), zoom(f), reset(), resize(), dispose()
//   useBase(obj, {meshLayers})      (1.57.0) loadBase for a body already read
//   replaceBase(obj, {meshLayers})  (1.57.0) the body's meshes from another tier of the same base (same bones, rest pose
//                                   and materials) on the skeleton already worn; answers {fresh, old}; dropMeshes(old)
//   renameSlot(from, to)            a slot's piece under another key (an HD copy taking the web copy's place)
//   setTier(q)                      'web' <-> 'hd' without a new view: pixel ratio, shadow map, texture filtering
// new Viewer(host, {view, quality, spin}): view is the direction the camera looks from; quality 'hd', 'web' or 'simple'
// 1.57.0 options for the new Wardrobe (ui/wardrobe/viewer.js), off unless asked: hair(line) makes strand hair itself
// (an Object3D in the line's place, false to keep the line as it is, null for the usual ribbons); onDemand: true draws
// at most once a frame, on the next animation frame after a change, with onTick(now) called first each frame (return
// true to be called again next frame: eased cameras, damping, a turntable); stats() then says what the last frame cost;
// backdropButton: false leaves out the view's own Simple background button, backdropAuto: false loads the game room
// only when setSimple(false) asks for it (the new Wardrobe's lighting controls own the backdrop choice).
//
// QUALITY (1.54.0, issue #172; ui/quality3d.js keeps the player's pick): 'hd' High, 'web' Normal, 'simple' Simple (the
// phone profile: no smoothing, a pixel ratio of 1, pictures at most SIMPLE_TEX pixels a side, smaller shadows and no
// game room behind the model). A graphics driver that draws in software gets Simple unless the player picked a quality.
// CONTEXT LOSS: when the browser takes a view's WebGL context away (the graphics memory ran out), the view stops
// drawing, the default (a page that can't get it back) is prevented, and the view's host gets an 'sg-3d-lost' event
// (bubbling): the page switches to Simple and shows the view again, so nothing ever reloads the page over it.
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {LineSegments2} from 'three/addons/lines/LineSegments2.js';
import {LineSegmentsGeometry} from 'three/addons/lines/LineSegmentsGeometry.js';
import {LineMaterial} from 'three/addons/lines/LineMaterial.js';
import {MeshoptDecoder} from './vendor/meshoptimizer/meshopt_decoder_reference.js';

export const MAX_BYTES = 64 << 20;
const OK_REQUIRED = new Set(['EXT_texture_webp', 'KHR_mesh_quantization', 'KHR_texture_transform',
  'KHR_materials_emissive_strength', 'KHR_materials_specular', 'KHR_materials_ior', 'KHR_materials_unlit',
  'KHR_materials_clearcoat', 'KHR_materials_sheen', 'KHR_materials_transmission', 'KHR_materials_volume',
  'KHR_materials_iridescence', 'KHR_materials_anisotropy', 'KHR_materials_dispersion',
  'KHR_materials_diffuse_transmission', 'KHR_materials_variants']);
const NEEDS_DECODER = ['KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression',
  'KHR_texture_basisu', 'EXT_texture_avif'];
// the bundled meshopt decoder (meshoptimizer's plain-JavaScript reference decoder, npm meshoptimizer 1.3.0, unmodified:
// no WASM, so the page's CSP needs no 'wasm-unsafe-eval', and no worker) reads these, for the Save Garage assets only
const DECODED = new Set(['EXT_meshopt_compression']);

export class ModelError extends Error {
  constructor(code, detail) { super(detail || code); this.code = code; }
}

// a glTF binary Save Garage may show: throws ModelError('bad') if not. meshopt: true lets EXT_meshopt_compression
// through, for the Save Garage assets only (the web3d export is meshopt-compressed; the decoder is bundled, above)
export function checkGlb(buf, {meshopt = false} = {}) {
  const bad = why => { throw new ModelError('bad', why); };
  if (!(buf instanceof ArrayBuffer) || buf.byteLength < 28) bad('too short');
  const v = new DataView(buf);
  if (v.getUint32(0, true) !== 0x46546c67 || v.getUint32(4, true) !== 2 || v.getUint32(8, true) !== buf.byteLength) bad('not glTF 2.0');
  const len = v.getUint32(12, true);
  if (v.getUint32(16, true) !== 0x4e4f534a || 20 + len > buf.byteLength) bad('no JSON chunk');
  let j;
  try { j = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(new Uint8Array(buf, 20, len))); } catch { bad('JSON chunk'); }
  if (!j || typeof j !== 'object' || !String(j.asset?.version || '').startsWith('2.')) bad('asset version');
  const used = new Set([...(j.extensionsUsed || []), ...(j.extensionsRequired || [])]);
  const decoded = x => meshopt && DECODED.has(x);
  if (NEEDS_DECODER.some(x => used.has(x) && !decoded(x))) bad('needs a decoder');
  if ((j.extensionsRequired || []).some(x => !OK_REQUIRED.has(x) && !decoded(x))) bad('required extension');
  for (const k of ['buffers', 'images']) for (const x of j[k] || []) if (!x || typeof x !== 'object' || 'uri' in x) bad(`${k} with a URI`);
  for (const x of j.images || []) if (!('bufferView' in x)) bad('image outside the file');
  return true;
}

// the files read lately, newest last, up to CACHE_BYTES: putting a garment back on (or opening the same outfit again)
// doesn't fetch it again. The bytes only: every use parses its own copy of the model
const CACHE_BYTES = 48 << 20, cache = new Map();
let cached = 0;
function remember(key, buf) {
  if (buf.byteLength > CACHE_BYTES / 4) return;
  if (cache.has(key)) { cached -= cache.get(key).byteLength; cache.delete(key); }
  cache.set(key, buf); cached += buf.byteLength;
  for (const [k, b] of cache) { if (cached <= CACHE_BYTES) break; cache.delete(k); cached -= b.byteLength; }
}
export function forget() { cache.clear(); cached = 0; }

// the bytes of a model, with progress (got, total); credentials only for this server's own address
export async function fetchModel(src, opts = {}) {
  if (src instanceof ArrayBuffer) return src;
  const key = new URL(src.url, location.href).href, hit = cache.get(key);
  if (hit) { cache.delete(key); cache.set(key, hit); opts.onProgress?.(hit.byteLength, hit.byteLength); return hit; }
  const buf = await download(src, opts);
  remember(key, buf);
  return buf;
}
async function download(src, {onProgress, signal} = {}) {
  const url = new URL(src.url, location.href);
  const same = url.origin === location.origin;
  let r;
  try {
    r = await fetch(url.href, {credentials: same ? 'same-origin' : 'omit', referrerPolicy: 'no-referrer', mode: same ? 'same-origin' : 'cors', signal});
  } catch (e) {
    if (e?.name === 'AbortError') throw e;
    throw new ModelError('offline', String(e?.message || e));
  }
  if (!r.ok) {
    let code = '';
    try { code = (await r.json()).error || ''; } catch { /* a file host's own error page */ }
    throw new ModelError(code === 'models3d_off' ? 'off' : r.status === 404 || code === 'models3d_unknown' ? 'none'
      : code === 'models3d_bad' ? 'bad' : code === 'models3d_too_large' ? 'large' : 'offline', `HTTP ${r.status}`);
  }
  const total = Number(r.headers.get('Content-Length')) || src.size || 0;
  if (total > MAX_BYTES) throw new ModelError('large');
  if (!r.body || !onProgress) return r.arrayBuffer();
  const reader = r.body.getReader(), parts = [];
  let got = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    got += value.byteLength;
    if (got > MAX_BYTES) { reader.cancel(); throw new ModelError('large'); }
    parts.push(value);
    onProgress(got, total);
  }
  const out = new Uint8Array(got);
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.byteLength; }
  return out.buffer;
}

// a geometry that shares a kept model's buffers (shareGeometry) gives back only what is its own: its index (and its
// vertex array bindings), never the kept model's buffers
function disposeGeometry(g) {
  if (g.userData?.sgShell) { g.attributes = {}; g.morphAttributes = {}; g.dispose(); return; }
  if (!g.userData?.sgCached) g.dispose();
}
export const disposeTree = root => root?.traverse(o => {
  if (o.geometry) disposeGeometry(o.geometry);
  for (const m of [].concat(o.material || [])) {
    for (const v of Object.values(m)) if (v && v.isTexture && !v.userData?.sgCached) v.dispose();
    m.dispose();
  }
});
// a kept model's shapes and pictures marked as shared, so taking a copy off never frees them (the cache owns them)
export function shareTree(root) {
  root?.traverse(o => {
    if (o.geometry) o.geometry.userData.sgCached = true;
    for (const m of [].concat(o.material || [])) for (const v of Object.values(m)) if (v && v.isTexture) v.userData.sgCached = true;
  });
  return root;
}
// a mesh's own geometry over a kept model's vertex buffers (the same data on the graphics card, no copy) with its own
// index, which cull() rewrites: two copies of one file (a colourway previewed beside the worn one) never cut each other
export function shareGeometry(root) {
  root?.traverse(o => {
    if (!o.isMesh || !o.geometry || o.geometry.userData?.sgShell || o.geometry.isInstancedBufferGeometry) return;
    const a = o.geometry, g = new THREE.BufferGeometry();
    if (a.index) g.setIndex(new THREE.BufferAttribute(a.index.array.slice(), 1));
    for (const [k, v] of Object.entries(a.attributes)) g.setAttribute(k, v);
    g.morphAttributes = a.morphAttributes; g.morphTargetsRelative = a.morphTargetsRelative;
    for (const x of a.groups) g.addGroup(x.start, x.count, x.materialIndex);
    g.boundingBox = a.boundingBox; g.boundingSphere = a.boundingSphere;
    g.userData = {sgShell: true};
    o.geometry = g;
  });
  return root;
}
// EXPCODES' FORK: FAST 3D. A car part file is read once: the ready model is kept and each new load gets a copy that shares
// its shapes and pictures (own materials), so putting a part on or off no longer re-reads every file of the car
const sceneCache = new Map(), SCENE_MAX = 160;
const boxCache = new Map();
function keepScene(key, obj) {
  obj.traverse(o => {
    if (o.geometry) { o.geometry.userData.sgCached = true; }
    for (const m of [].concat(o.material || [])) for (const v of Object.values(m)) if (v && v.isTexture) v.userData.sgCached = true;
  });
  sceneCache.set(key, obj);
  while (sceneCache.size > SCENE_MAX) {
    const [k, old] = sceneCache.entries().next().value;
    sceneCache.delete(k);
    old.traverse(o => { if (o.geometry) { delete o.geometry.userData.sgCached; o.geometry.dispose(); } for (const m of [].concat(o.material || [])) for (const v of Object.values(m)) if (v && v.isTexture) { delete v.userData.sgCached; v.dispose(); } });
  }
}
export function copyScene(obj) {
  const c = obj.clone(true);
  c.traverse(o => { if (o.material) o.material = Array.isArray(o.material) ? o.material.map(m => m.clone()) : o.material.clone(); });
  // a skinned mesh's copy kept the kept file's own bones, so moving the copy's bones (a ride height, a tilted car) left
  // the skin behind: each copy's skin goes on the copy's own bones (the two trees walked side by side). From expcodes'
  // fork (GPL-3.0), see CREDITS.md
  const map = new Map(), a = [], b = [];
  obj.traverse(o => a.push(o));
  c.traverse(o => b.push(o));
  if (a.length === b.length) a.forEach((o, i) => map.set(o, b[i]));
  for (const o of b) if (o.isSkinnedMesh && o.skeleton) {
    const bones = o.skeleton.bones.map(x => map.get(x) || x);
    if (bones.some((x, i) => x !== o.skeleton.bones[i])) o.bind(new THREE.Skeleton(bones, o.skeleton.boneInverses), o.bindMatrix);
  }
  return c;
}
const meshesOf = root => { const out = []; root?.traverse(o => { if (o.isMesh) out.push(o); }); return out; };
const matName = m => String(m?.name || '');
// each mesh its own materials, so a tint or a paint never reaches another piece that shared one
function ownMaterials(root) {
  for (const o of meshesOf(root)) {
    if (o.userData.sgOwn) continue;
    o.material = Array.isArray(o.material) ? o.material.map(m => m.clone()) : o.material.clone();
    for (const m of [].concat(o.material)) if (m.color) m.userData.sgBase = m.color.clone();
    o.userData.sgOwn = true;
  }
}
function colourOf(rgb) {
  if (rgb == null || rgb === '') return null;
  const c = new THREE.Color();
  if (Array.isArray(rgb)) c.setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
  else if (/^#[0-9a-f]{6}$/i.test(String(rgb))) c.set(String(rgb));
  else throw new ModelError('bad', 'colour');
  return c;
}
function tintTree(root, rgb, test = () => true) {
  const c = colourOf(rgb);
  ownMaterials(root);
  for (const o of meshesOf(root)) for (const m of [].concat(o.material)) {
    if (!m.color || !test(matName(m))) continue;
    m.color.copy(c || m.userData.sgBase || new THREE.Color(1, 1, 1));
    m.needsUpdate = true;
  }
}

// a phone, a small screen or a connection the browser says is slow or metered: the light settings
export function lowEnd() {
  const c = typeof navigator !== 'undefined' ? navigator.connection : null;
  return !!(c && (c.saveData || /(?:^|-)(?:2g|3g)$/.test(String(c.effectiveType || ''))))
    || (typeof matchMedia === 'function' && matchMedia('(max-width: 720px), (pointer: coarse)').matches);
}

// the graphics driver's name, where the browser tells it (for Simple on a driver that draws in software)
function gpuName(gl) {
  try {
    const x = gl.getExtension('WEBGL_debug_renderer_info');
    return String(gl.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || '');
  } catch { return ''; }
}
// a picture made smaller for Simple: at most max pixels a side (the shape kept), drawn into a canvas once loaded
export function shrinkTexture(tex, max) {
  const im = tex?.image, w = im?.naturalWidth || im?.width || 0, h = im?.naturalHeight || im?.height || 0;
  if (!w || !h || Math.max(w, h) <= max || typeof document === 'undefined') return false;
  const k = max / Math.max(w, h), c = document.createElement('canvas');
  c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
  try { c.getContext('2d').drawImage(im, 0, 0, c.width, c.height); } catch { return false; }
  tex.image = c;
  tex.needsUpdate = true;
  return true;
}

// ---- BACKDROPS (1.53.0): the game's own rooms around the subject, from the Save Garage assets (manifest.json
// "backdrops", tools' web3d export of two interiors, meshopt-compressed like the other files): the Y hotel safehouse's
// walk-in wardrobe, where the game's outfit menu stands the player, behind a character or a garment, and a mod shop's
// workshop around a car. Each file is cut into chunks (floor, ceiling, twelve slices around the spot in two rings), and
// the slices between the camera and the subject are hidden as it turns (a cut-away), so the whole room never blocks
// the view. The backdrop is fetched only after the model is on show, and anything wrong with it (no entry, offline, a
// bad file) leaves the plain background, silently. "Simple background" (a button over the view, remembered in
// localStorage) keeps the plain one: on by default with Data Saver, and on a phone or small screen whose first frames
// with the room are slow. Nothing in it moves, so reduced motion changes nothing here.
let backdropsOf = () => null;
// app.js: before a heavy load (the game room), guard(kind) answers a function to call once it is over (the page keeps
// its unsaved edits and marks the load, ui/quality3d.js begin())
let guardOf = () => () => {};
export function setGuard(f) { guardOf = typeof f === 'function' ? f : () => () => {}; }
const SIMPLE_TEX = 512;                   // Simple: no picture larger than this a side
const Q3 = () => (typeof window !== 'undefined' && window.SGQuality3D) || null;
// app.js: a function giving {wardrobe: src, garage: src} (manifest.json's backdrops), read each time a view is framed
export function setBackdrops(get) { backdropsOf = typeof get === 'function' ? get : () => get || null; }
const BD_PREF = 'sg.backdrop';            // '1' simple (picked), '0' the room (picked), 'auto' simple after slow frames
function bdPref() { try { return localStorage.getItem(BD_PREF) || ''; } catch { return ''; } }
function bdSetPref(v) { try { localStorage.setItem(BD_PREF, v); } catch { /* private mode: this page only */ } }
const saveData = () => !!(typeof navigator !== 'undefined' && navigator.connection?.saveData);
export function simpleBackground() { const p = bdPref(); return p === '1' || p === 'auto' || (!p && saveData()); }
// a car view's room (1.57.0): 'room' the game's mod shop (the default) or 'hall', the studio hall built in code (from
// expcodes' fork); remembered in localStorage for every car view. Simple background still wins over both
const BD_KIND = 'sg.backdrop.kind';
// what a car view shows while the player hasn't picked a background: the game's room, unless the page set the hall as
// the default (setBackdropDefault, the Workshop studio look). A pick in the Background menu is stored and always wins
let bdKindDefault = 'room';
export function backdropPicked() { try { const k = localStorage.getItem(BD_KIND); return k === 'hall' || k === 'room'; } catch { return false; } }
export function backdropStyle() { try { if (!backdropPicked()) return bdKindDefault; return localStorage.getItem(BD_KIND) === 'hall' ? 'hall' : 'room'; } catch { return bdKindDefault; } }
// app.js: the default background for car views ('room' or 'hall'); answers true when what the views show changes, so
// the page can reload their rooms (Showroom.bdReload)
export function setBackdropDefault(v) { const was = backdropStyle(); bdKindDefault = v === 'hall' ? 'hall' : 'room'; return backdropStyle() !== was; }
export function setBackdropStyle(v) { try { localStorage.setItem(BD_KIND, v === 'hall' ? 'hall' : 'room'); } catch { /* private mode: this page only */ } }
// per room: the clear colour around it, image-based light, the studio lights' colour and strength, the room's lamps
// (point lights from the file's own, hd only) and how much the room's materials are toned down, so the subject (lit by
// the key and a rim light) stays the brightest thing in view
const BD_LOOK = {
  wardrobe: {bg: 0x0c0806, env: 0.38, key: [0xffe6cc, 2.3], fill: [0xffd9b0, 0.5], rim: [0xffcf9a, 1.9], lamps: 3, lamp: 2.2, tone: 0.78},
  garage: {bg: 0x0a0b0d, env: 0.62, key: [0xffffff, 1.25], fill: [0xe4ecff, 0.35], rim: [0xd2deff, 0.8], lamps: 2, lamp: 6, tone: 0.82},
};
// the studio hall's own light (1.57.0, expcodes' fork's values for his hall): brighter image-based light from the hall
// itself, a warm key and a fuller fill, and its materials as built (no toning down)
const HALL_LOOK = {bg: 0x08090a, env: 1.7, key: [0xfff8ee, 1.5], fill: [0xffffff, 0.55], rim: [0xf2f5ff, 0.8], lamps: 0, lamp: 0, tone: 1};
// where a lone garment's body would stand: the floor under the skeleton's root, in the files' body space
const BODY_FLOOR = -1.03;

// a body mesh's or a garment's layer mask: 64 hex digits, bit n-1 for region n, highest digit first
function maskBits(mask) {
  const out = new Uint8Array(256);
  if (typeof mask !== 'string' || !/^[0-9a-f]{1,64}$/i.test(mask)) return out;
  for (let n = 1; n < 256; n++) {
    const bit = n - 1, i = bit >> 2;
    if (i < mask.length && (parseInt(mask[mask.length - 1 - i], 16) >> (bit & 3)) & 1) out[n] = 1;
  }
  return out;
}
const sameRest = (a, b) => a.position.distanceTo(b.position) < 1e-3 && a.scale.distanceTo(b.scale) < 1e-3
  && Math.abs(a.quaternion.dot(b.quaternion)) > 0.99999;
const HIGHLIGHT = new THREE.Color(0.22, 0.42, 1);

export class Viewer {
  // host: the element the canvas goes in. onChange(): after anything is drawn differently (for the page's status)
  // view: the direction the camera looks from, [x, y, z] (vehicles face -z, so they are looked at from the front)
  // quality: 'hd' (full pixel ratio, sharper shadows) or 'web' (phones). spin: turn slowly on its own (a turntable)
  // backdrop: 'wardrobe', 'garage' or null, the game room drawn around the subject (BACKDROPS below); a viewer with a
  // floor gets the wardrobe unless it says otherwise
  constructor(host, {onChange, view = [0.55, 0.28, 1], quality, spin = false, lights = 'studio', floor = true, backdrop, hair = null, onDemand = false, onTick = null, backdropButton = true, backdropAuto = true} = {}) {
    this.host = host;
    this.hairMaker = typeof hair === 'function' ? hair : null;
    this.onDemand = !!onDemand;
    this.onTick = typeof onTick === 'function' ? onTick : null;
    // the new Wardrobe picks its backdrop in its own controls: no "Simple background" button of the view's, and the
    // room loads only once setSimple(false) asks for it
    this.bdOwnButton = backdropButton !== false;
    this.bdAuto = backdropAuto !== false;
    this.bdWanted = false;
    this.drawRaf = 0;
    this.frameInfo = {ms: 0, calls: 0, triangles: 0, at: 0, frames: 0};
    this.view = new THREE.Vector3(...view).normalize();
    this.onChange = onChange || (() => {});
    this.quality = quality === 'simple' || quality === 'web' ? quality : quality !== 'hd' && lowEnd() ? 'web' : 'hd';
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({antialias: this.quality !== 'simple', alpha: true, powerPreference: this.quality === 'hd' ? 'default' : 'low-power'});
    } catch (e) { throw new ModelError('webgl', String(e?.message || e)); }
    if (!renderer.getContext()) throw new ModelError('webgl');
    // a driver that draws in software: Simple, unless the player picked a quality themselves
    this.gpu = gpuName(renderer.getContext());
    this.software = !!Q3()?.softwareGpu(this.gpu);
    if (this.software && this.quality === 'web' && !Q3()?.picked()) this.quality = 'simple';
    // the context taken away (graphics memory ran out): stop drawing and tell the page (CONTEXT LOSS above)
    this.lost = false;
    this.onLost = e => {
      e.preventDefault();
      if (this.disposing || this.lost) return;
      this.lost = true;
      cancelAnimationFrame(this.raf); this.raf = 0;
      if (this.bd) { this.bd.job++; cancelAnimationFrame(this.bd.timer); }
      try { host.dispatchEvent(new CustomEvent('sg-3d-lost', {bubbles: true, detail: {quality: this.quality}})); } catch { /* no DOM events */ }
    };
    renderer.domElement.addEventListener('webglcontextlost', this.onLost);
    renderer.setPixelRatio(this.mmRatio());
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.0;
    renderer.shadowMap.enabled = floor;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.domElement.setAttribute('aria-hidden', 'true');
    renderer.domElement.tabIndex = -1;
    host.append(renderer.domElement);
    this.renderer = renderer;
    this.anisotropy = this.quality === 'simple' ? 1 : Math.min(renderer.capabilities.getMaxAnisotropy?.() || 1, this.quality === 'hd' ? 8 : 4);
    this.scene = new THREE.Scene();
    // image-based light: three.js's room, made here (no picture downloaded), prefiltered once per viewer
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    this.envMap = pmrem.fromScene(room, 0.04).texture;
    room.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
    pmrem.dispose();
    this.scene.environment = this.envMap;
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.01, 1000);
    // three-point studio lights; the key casts the floor's shadow
    this.lights = new THREE.Group();
    this.key = new THREE.DirectionalLight(0xfff4e8, 2.2);
    this.key.position.set(2.2, 4.2, 3.2);
    this.key.castShadow = floor;
    const sm = {hd: 2048, web: 1024, simple: 512}[this.quality];
    this.key.shadow.mapSize.set(sm, sm);
    this.key.shadow.bias = -0.0004;
    this.key.shadow.normalBias = 0.02;
    this.key.shadow.radius = 4;
    this.fill = new THREE.DirectionalLight(0xdfe8ff, 0.7); this.fill.position.set(-3.5, 1.6, 2);
    this.rim = new THREE.DirectionalLight(0xc8d6ff, 1.4); this.rim.position.set(-1.5, 3, -4);
    this.lights.add(this.key, this.key.target, this.fill, this.rim);
    this.scene.add(this.lights);
    this.ground = null;                   // a shadow-catching floor under a character or a piece
    if (floor) {
      this.ground = new THREE.Mesh(new THREE.CircleGeometry(1, 64), new THREE.ShadowMaterial({opacity: 0.32}));
      this.ground.rotation.x = -Math.PI / 2;
      this.ground.receiveShadow = true;
      this.ground.visible = false;
      this.scene.add(this.ground);
    }
    this.setLights(lights, false);
    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.controls = new OrbitControls(this.camera, renderer.domElement);
    this.controls.enableDamping = false;
    this.controls.enablePan = false;
    this.controls.autoRotateSpeed = 1.6;
    this.controls.addEventListener('change', () => this.render());
    // a model's file holds every resource; anything else it might name is refused here as well
    const manager = new THREE.LoadingManager();
    manager.setURLModifier(u => (/^(blob|data):/.test(u) ? u : 'data:,'));
    this.loader = new GLTFLoader(manager);
    this.loader.setMeshoptDecoder(MeshoptDecoder);
    // pictures as <img> (img-src blob:) rather than fetch() + createImageBitmap, which needs connect-src blob:
    this.loader.register(parser => { parser.textureLoader = new THREE.TextureLoader(parser.options.manager); return {name: 'sg_img'}; });
    this.slots = new Map();               // slot -> {root, tint, bound, layer, hides}
    this.base = null;                     // {root, bones: Map name -> Bone, rest: Map name -> [p, q, s], layers}
    this.vehicle = null;                  // {root, paint: [name parts], colour}
    this.parts = new Map();               // vehicle part name -> root
    this.lit = null;                      // the highlighted slot
    this.home = null;                     // the framed view, for reset()
    this.raf = 0;
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.resize();
    if (spin) this.setSpin(true);
    this.bdInit(backdrop === undefined ? (floor ? 'wardrobe' : null) : backdrop);
  }

  // ---- loading. meshopt: the file is one of the Save Garage assets (fetched from the assets address, never from GTA VI
  // Explorer), so a meshopt-compressed one is decoded
  async parse(buf, {meshopt = false} = {}) {
    checkGlb(buf, {meshopt});
    const gltf = await new Promise((res, rej) => this.loader.parse(buf, '', res, e => rej(new ModelError('bad', String(e?.message || e)))));
    return this.prepare(gltf.scene);
  }
  async open(src, opts) { return this.parse(await fetchModel(src, opts), {meshopt: !!src?.meshopt}); }
  async openKept(src, opts = {}) {
    if (src instanceof ArrayBuffer || !src?.url) return this.open(src, opts);
    const key = new URL(src.url, location.href).href + (src.meshopt ? '#m' : '');
    let t = sceneCache.get(key);
    if (t) { sceneCache.delete(key); sceneCache.set(key, t); opts.onProgress?.(src.size || 1, src.size || 1); }
    else {
      let p = this.sgPending?.get(key);
      if (!p) { (this.sgPending ||= new Map()).set(key, p = this.open(src, opts).finally(() => this.sgPending.delete(key))); }
      t = await p;
      if (!sceneCache.has(key)) keepScene(key, t);
      t = sceneCache.get(key) || t;
    }
    return copyScene(t);
  }
  // shadows, sharper textures at an angle, and the room's light on every material. Strand hair (line segments, one
  // pixel wide in WebGL) becomes strands of a real width, with the file's own colours
  prepare(obj) {
    const lines = [];
    obj.traverse(o => { if ((o.isLineSegments || o.isLine) && !o.isLineSegments2) lines.push(o); });
    for (const o of lines) {
      if (this.hairMaker) {
        const made = this.hairMaker(o);
        if (made === false) continue;
        if (made) { made.name ||= o.name; o.parent.add(made); o.parent.remove(o); continue; }
      }
      const g = o.geometry, pos = g.getAttribute('position'), col = g.getAttribute('color');
      if (!pos) continue;
      const idx = g.index ? g.index.array : null, n = idx ? idx.length : pos.count;
      const seg = o.isLineSegments ? n - (n % 2) : Math.max(0, (n - 1) * 2);
      const at = k => (idx ? idx[k] : k), order = i => (o.isLineSegments ? at(i) : at((i >> 1) + (i & 1)));
      const P = new Float32Array(seg * 3), C = new Float32Array(seg * 3);
      for (let i = 0; i < seg; i++) {
        const v = order(i);
        P[i * 3] = pos.getX(v); P[i * 3 + 1] = pos.getY(v); P[i * 3 + 2] = pos.getZ(v);
        if (col) { C[i * 3] = col.getX(v); C[i * 3 + 1] = col.getY(v); C[i * 3 + 2] = col.getZ(v); }
      }
      let len = 0;
      for (let i = 0; i + 1 < seg; i += 2) len += Math.hypot(P[i * 3 + 3] - P[i * 3], P[i * 3 + 4] - P[i * 3 + 1], P[i * 3 + 5] - P[i * 3 + 2]);
      len /= Math.max(1, seg / 2);                 // brows and lashes have short segments: thinner strands
      const lg = new LineSegmentsGeometry();
      lg.setPositions(P);
      if (col) lg.setColors(C);
      const mat = new LineMaterial({color: col ? 0xffffff : 0x2a1a10, vertexColors: !!col, worldUnits: true,
        linewidth: /lash/i.test(o.name) ? 0.00025 : /brow/i.test(o.name) ? 0.0004
          : Math.max(0.00025, Math.min(this.quality === 'hd' ? 0.0011 : 0.0016, len * 0.12)), alphaToCoverage: false});
      mat.resolution.set(Math.max(1, this.host.clientWidth), Math.max(1, this.host.clientHeight));
      const ribbon = new LineSegments2(lg, mat);
      ribbon.name = o.name;
      ribbon.position.copy(o.position); ribbon.quaternion.copy(o.quaternion); ribbon.scale.copy(o.scale);
      o.parent.add(ribbon);
      o.parent.remove(o);
      g.dispose(); [].concat(o.material || []).forEach(m => m.dispose());
    }
    const small = new Set();
    obj.traverse(o => {
      if (o.isMesh) {
        o.castShadow = true;
        o.receiveShadow = true;
        for (const m of [].concat(o.material || [])) {
          if (this.quality === 'simple') for (const v of Object.values(m)) if (v?.isTexture && !small.has(v)) { small.add(v); shrinkTexture(v, SIMPLE_TEX); }
          for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'specularIntensityMap', 'specularColorMap']) if (m[k]) m[k].anisotropy = this.anisotropy;
          if ('envMapIntensity' in m) m.envMapIntensity = 1;
        }
      }
    });
    return obj;
  }

  clear() {
    for (const c of [...this.root.children]) { this.root.remove(c); disposeTree(c); }
    this.slots.clear(); this.parts.clear(); this.pieces?.clear();
    this.base = null; this.vehicle = null; this.lit = null; this.mmHov = null;
  }

  async show(src, opts) {
    const obj = await this.open(src, opts);
    this.clear();
    this.root.add(obj);
    this.frame();
    return obj;
  }

  // ---- characters
  // meshLayers: {mesh name prefix (the drawable's GUID): layer hash}, which of the other pieces' masks cover each mesh
  async loadBase(src, {meshLayers = {}, ...opts} = {}) {
    return this.useBase(await this.open(src, opts), {meshLayers});
  }
  // a body already read (the new Wardrobe reads and keeps its own copies) as the base, as loadBase does
  useBase(obj, {meshLayers = {}} = {}) {
    this.clear();
    const bones = new Map(), rest = new Map();
    obj.traverse(o => {
      if (!o.isBone || bones.has(o.name)) return;
      bones.set(o.name, o);
      rest.set(o.name, [o.position.clone(), o.quaternion.clone(), o.scale.clone()]);
    });
    for (const o of meshesOf(obj)) {
      const k = Object.keys(meshLayers).find(g => o.name.startsWith(g));
      if (k) o.userData.sgLayer = meshLayers[k];
    }
    this.root.add(obj);
    this.base = {root: obj, bones, rest, pose: null, stance: null};
    this.frame();
    return obj;
  }
  hideBase(test) {
    if (!this.base) return 0;
    let n = 0;
    for (const o of meshesOf(this.base.root)) {
      const hide = [].concat(o.material).some(m => test(matName(m)));
      o.userData.sgHidden = hide;
      o.visible = !hide;
      n += hide ? 1 : 0;
    }
    this.render();
    return n;
  }
  // a skinned piece's meshes take the base's bones of the same names. A bone the base lacks, or one whose rest pose
  // differs (a garment's own rig bones), is copied under the matching parent, so it follows the body. false: no base,
  // or nothing skinned
  bindToBase(obj) {
    if (!this.base) return false;
    const skinned = meshesOf(obj).filter(o => o.isSkinnedMesh);
    if (!skinned.length) return false;
    const B = this.base.bones, root = B.get('SKEL_ROOT') || this.base.root, mine = new Map(), grafted = [];
    // b: a joint, or a node above one (a parent the file keeps as a plain node because no vertex uses it)
    const pick = b => {
      if (mine.has(b)) return mine.get(b);
      const shared = B.get(b.name);
      if (b.name === 'SKEL_ROOT' && shared) { mine.set(b, shared); return shared; }
      const up = b.parent && !b.parent.isScene && b.parent !== obj && b.parent.parent ? b.parent : null;
      const par = up ? pick(up) : null;
      if (shared && (!par || (sameRest(shared, b) && par === shared.parent))) { mine.set(b, shared); return shared; }
      const nb = new THREE.Bone();
      nb.name = b.name;
      nb.position.copy(b.position); nb.quaternion.copy(b.quaternion); nb.scale.copy(b.scale);
      nb.userData.sgRest = [nb.position.clone(), nb.quaternion.clone(), nb.scale.clone()];
      (par || root).add(nb);
      grafted.push(nb);
      mine.set(b, nb);
      return nb;
    };
    for (const o of skinned) {
      const bones = o.skeleton.bones.map(pick);
      o.bind(new THREE.Skeleton(bones, o.skeleton.boneInverses.map(m => m.clone())), o.bindMatrix);
    }
    obj.userData.sgGrafted = grafted;
    if (this.base.pose || this.base.stance) this.poseGrafted(grafted, this.base.pose?.bones || {});
    return true;
  }
  // a piece's own copies of body bones (same name, another rest pose) take the body shape's change of that bone, and
  // the standing pose's turn of it
  poseGrafted(list, pose) {
    const rest = this.base.rest, q = new THREE.Quaternion(), st = this.base.stance?.bones || {};
    for (const b of list) {
      const [p0, q0, s0] = b.userData.sgRest || [];
      if (!p0) continue;
      b.position.copy(p0); b.quaternion.copy(q0); b.scale.copy(s0);
      const x = pose[b.name], r = rest.get(b.name);
      if (x && r) {
        if (Array.isArray(x.t) && x.t.length === 3) b.position.add(new THREE.Vector3().fromArray(x.t).sub(r[0]));
        if (Array.isArray(x.r) && x.r.length === 4) b.quaternion.premultiply(q.fromArray(x.r).normalize().multiply(r[1].clone().invert()));
        if (Array.isArray(x.s) && x.s.length === 3) b.scale.multiply(new THREE.Vector3().fromArray(x.s).divide(r[2]));
      }
      const y = st[b.name];
      if (y && Array.isArray(y.r) && y.r.length === 4) b.quaternion.multiply(q.fromArray(y.r).normalize());
    }
  }
  async setSlot(slot, src, {tint = null, layer = '', hides = [], defer = false, ...opts} = {}) {
    const obj = await this.open(src, opts);
    if (opts.signal?.aborted) { disposeTree(obj); throw new DOMException('aborted', 'AbortError'); }
    return this.putSlot(slot, obj, {tint, layer, hides, defer});
  }
  // a parsed piece into a slot (setSlot, or the page's own loading of several at once)
  putSlot(slot, obj, {tint = null, layer = '', hides = [], defer = false} = {}) {
    this.removeSlot(slot, false);
    const bound = this.bindToBase(obj);
    (bound ? this.base.root : this.root).add(obj);
    for (const o of meshesOf(obj)) o.userData.sgLayer = typeof layer === 'string' ? layer : '';
    this.slots.set(slot, {root: obj, tint: null, bound, layer, hides: Array.isArray(hides) ? hides : []});
    if (tint != null) this.setTint(slot, tint, false);
    if (this.lit === slot) this.highlight(slot, false);
    if (defer) return obj;
    if (this.base) this.cull();
    if (!this.base && this.slots.size === 1) this.frame(); else this.render();
    return obj;
  }
  removeSlot(slot, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    s.root.parent?.remove(s.root);
    for (const b of s.root.userData.sgGrafted || []) b.parent?.remove(b);
    disposeTree(s.root);
    this.slots.delete(slot);
    if (draw) { if (this.base) this.cull(); this.render(); }
    return true;
  }
  // a slot's piece under another key (an HD copy that faded in takes the web copy's place); false when there is none
  renameSlot(from, to) {
    const s = this.slots.get(from);
    if (!s || from === to) return false;
    this.removeSlot(to, false);
    this.slots.delete(from);
    this.slots.set(to, s);
    if (this.lit === from) this.lit = to;
    return true;
  }
  // the body's meshes from another tier of the same base (1.57.0, the hd and HD+ bases: same bone names, joint order,
  // rest pose and materials) on the skeleton already worn, so the garments bound to it stay as they are. The old meshes
  // stay until dropMeshes(old) (the caller fades one into the other). Answers {fresh, old} or null without a base
  replaceBase(obj, {meshLayers = {}} = {}) {
    if (!this.base) return null;
    const old = meshesOf(this.base.root).filter(o => !this.isSlotMesh(o));
    const fresh = meshesOf(obj);
    for (const o of fresh) {
      const k = Object.keys(meshLayers).find(g => o.name.startsWith(g));
      o.userData.sgLayer = k ? meshLayers[k] : '';
      const was = old.find(x => x.name === o.name);
      if (was) o.userData.sgHidden = was.userData.sgHidden;
    }
    const wrap = new THREE.Group();
    for (const o of fresh) wrap.add(o);
    // the same binding as a garment's: each skinned mesh on the worn skeleton's bones of the same names
    this.bindToBase(wrap);
    for (const o of fresh) this.base.root.add(o);
    obj.traverse(o => { if (o.isMesh && !fresh.includes(o)) disposeTree(o); });
    return {fresh, old};
  }
  isSlotMesh(o) {
    for (let p = o; p && p !== this.base?.root; p = p.parent) for (const s of this.slots.values()) if (s.root === p) return true;
    return false;
  }
  dropMeshes(list = []) {
    for (const o of list) { o.parent?.remove(o); disposeTree(o); }
    if (this.base) this.cull(false);
    this.render();
  }
  // 'web' <-> 'hd' in place (Simple needs a new view: its smoothing is set when the view is made)
  setTier(q) {
    if (!this.renderer || (q !== 'web' && q !== 'hd') || this.quality === 'simple' || this.quality === q) return false;
    this.quality = q;
    this.renderer.setPixelRatio(this.mmRatio());
    this.anisotropy = Math.min(this.renderer.capabilities.getMaxAnisotropy?.() || 1, q === 'hd' ? 8 : 4);
    const sm = q === 'hd' ? 2048 : 1024;
    this.key.shadow.mapSize.set(sm, sm);
    this.key.shadow.map?.dispose(); this.key.shadow.map = null;
    this.resize();
    return true;
  }
  // the game's layer rule: a triangle of a mesh on layer L is hidden when its three vertices' regions (COLOR_1's first
  // byte) are all in the masks other worn pieces give for L. An inner garment the outer ones cover mostly goes whole,
  // so it can't poke through
  cull(draw = true) {
    const owners = [{root: this.base?.root, base: true}, ...[...this.slots.entries()].filter(([, s]) => !s.hidden).map(([k, s]) => ({...s, key: k}))];
    for (const own of owners) {
      if (!own.root) continue;
      for (const o of meshesOf(own.root)) {
        const g = o.geometry, layer = o.userData.sgLayer;
        if (!g.index) continue;
        // the kept triangles are written to the front of the mesh's own index and only those are drawn (draw range):
        // no new index buffer per change, so trying many pieces on never piles buffers up on the graphics card
        const U = g.userData;
        if (!U.sgAll) U.sgAll = g.index.array.slice();
        const all = U.sgAll, keep = g.index.array, reg = g.getAttribute('color_1');
        const masks = layer && reg ? owners.filter(x => x !== own).flatMap(x => (x.hides || []).filter(h => Array.isArray(h) && h[0] === layer).map(h => h[1])) : [];
        // sgCover (the new Wardrobe): per vertex, 1 where another worn piece's surface lies over it; a triangle with all
        // three covered goes too (where the masks stop short), but doesn't count towards hiding the whole piece
        const cov = o.userData.sgCover instanceof Uint8Array && o.userData.sgCover.length === (g.getAttribute('position')?.count ?? -1) ? o.userData.sgCover : null;
        o.visible = o.userData.sgHidden !== true;
        if (!masks.length && !cov) {
          if (U.sgCount != null) { keep.set(all); g.index.needsUpdate = true; g.setDrawRange(0, Infinity); U.sgCount = null; }
          continue;
        }
        const hide = new Uint8Array(256);
        for (const m of masks) { const b = maskBits(m); for (let n = 1; n < 256; n++) hide[n] |= b[n]; }
        const r = reg ? i => Math.round(reg.getX(i) * 255) : () => 0;
        let k = 0, byMask = 0;
        for (let t = 0; t < all.length; t += 3) {
          const a = all[t], b = all[t + 1], c = all[t + 2];
          if (masks.length && hide[r(a)] && hide[r(b)] && hide[r(c)]) { byMask++; continue; }
          if (cov && cov[a] && cov[b] && cov[c]) continue;
          keep[k++] = a; keep[k++] = b; keep[k++] = c;
        }
        g.index.needsUpdate = true;
        g.setDrawRange(0, k);
        U.sgCount = k;
        if (!own.base && (all.length / 3 - byMask) * 3 < all.length * 0.5) o.visible = false;
      }
    }
    if (draw) this.render();
  }
  setTint(slot, rgb, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    tintTree(s.root, rgb);
    s.tint = rgb ?? null;
    if (draw) this.render();
    return true;
  }
  // a body shape: per bone glTF TRS (absolute) over the rest pose; null goes back to the base's own shape
  setPose(pose, draw = true) {
    if (!this.base) return false;
    this.base.pose = pose || null;
    this.posed();
    if (draw) this.render();
    return true;
  }
  // a standing pose over the body shape (the new Wardrobe's idle): per bone a rotation from rest, r (posed = shaped x r),
  // and a move, t, in the parent's space; null: the bind pose (arms out)
  setStance(stance, draw = true) {
    if (!this.base) return false;
    this.base.stance = stance && typeof stance.bones === 'object' ? stance : null;
    this.posed();
    if (draw) this.render();
    return true;
  }
  posed() {
    const {bones, rest, pose, stance} = this.base, list = pose && typeof pose.bones === 'object' ? pose.bones : {};
    for (const [name, b] of bones) { const r = rest.get(name); b.position.copy(r[0]); b.quaternion.copy(r[1]); b.scale.copy(r[2]); }
    const num = v => Array.isArray(v) && v.every(Number.isFinite);
    for (const [name, x] of Object.entries(list)) {
      const b = bones.get(name);
      if (!b || !x) continue;
      if (num(x.t) && x.t.length === 3) b.position.fromArray(x.t);
      if (num(x.r) && x.r.length === 4) b.quaternion.fromArray(x.r).normalize();
      if (num(x.s) && x.s.length === 3) b.scale.fromArray(x.s);
    }
    const q = new THREE.Quaternion();
    for (const [name, x] of Object.entries(stance?.bones || {})) {
      const b = bones.get(name);
      if (!b || !x) continue;
      if (num(x.r) && x.r.length === 4) b.quaternion.multiply(q.fromArray(x.r).normalize());
      if (num(x.t) && x.t.length === 3) b.position.add(new THREE.Vector3().fromArray(x.t));
    }
    for (const sl of this.slots.values()) this.poseGrafted(sl.root.userData.sgGrafted || [], list);
  }
  // a piece hidden from view (a preview only: the outfit keeps it); the body under it shows again
  setHidden(slot, hidden, draw = true) {
    const s = this.slots.get(slot);
    if (!s || !!s.hidden === !!hidden) return false;
    s.hidden = !!hidden;
    s.root.visible = !hidden;
    if (this.base) this.cull(false);
    if (draw) this.render();
    return true;
  }
  // camera presets on a character: the whole body from four sides, or close on the face, torso, legs, feet or hands
  preset(name) {
    if (name === 'reset' || !this.base || !this.home) { this.reset(); return; }
    this.base.root.updateMatrixWorld(true);
    const at = n => { const b = this.base.bones.get(n); return b ? b.getWorldPosition(new THREE.Vector3()) : null; };
    const far = this.home.position.distanceTo(this.home.target), c = this.home.target.clone();
    const dirs = {front: [0, 0.08, 1], back: [0, 0.08, -1], left: [1, 0.08, 0], right: [-1, 0.08, 0]};
    let target = c, dir = dirs[name], dist = far;
    const close = {face: [['SKEL_Head'], 0.22, [0.15, 0.05, 1]], torso: [['SKEL_Spine3', 'SKEL_Spine2'], 0.5, [0.2, 0.05, 1]],
      legs: [['SKEL_L_Calf', 'SKEL_R_Calf'], 0.62, [0.2, 0.05, 1]], feet: [['SKEL_L_Foot', 'SKEL_R_Foot'], 0.34, [0.3, 0.35, 1]],
      hands: [['SKEL_R_Hand'], 0.3, [-0.55, 0.15, 1]]}[name];
    if (close) {
      const ps = close[0].map(at).filter(Boolean);
      if (!ps.length) return;
      target = ps.reduce((a, p) => a.add(p), new THREE.Vector3()).divideScalar(ps.length);
      if (name === 'legs' || name === 'feet') { const l = at('SKEL_L_Foot'), r = at('SKEL_R_Foot'); if (l && r) target.x = (l.x + r.x) / 2; }
      dist = far * close[1];
      dir = close[2];
    }
    if (!dir) return;
    this.controls.target.copy(target);
    this.camera.position.copy(target).addScaledVector(new THREE.Vector3(...dir).normalize(), Math.max(dist, this.controls.minDistance));
    this.controls.update();
  }
  // one piece glows faintly in the page's accent colour; null: none
  highlight(slot, draw = true) {
    for (const [k, s] of this.slots) {
      const on = k === slot;
      ownMaterials(s.root);
      for (const o of meshesOf(s.root)) for (const m of [].concat(o.material)) {
        if (!m.emissive) continue;
        if (!m.userData.sgEmissive) m.userData.sgEmissive = [m.emissive.clone(), m.emissiveIntensity];
        if (on) { m.emissive.copy(HIGHLIGHT); m.emissiveIntensity = 0.7; }
        else { m.emissive.copy(m.userData.sgEmissive[0]); m.emissiveIntensity = m.userData.sgEmissive[1]; }
      }
    }
    this.lit = this.slots.has(slot) ? slot : null;
    if (draw) this.render();
    return this.lit != null;
  }

  // ---- vehicles
  async loadVehicle(src, {paint = [], ...opts} = {}) {
    const obj = await this.open(src, opts);
    const keep = this.vehicle?.colour ?? null;
    this.clear();
    this.root.add(obj);
    this.vehicle = {root: obj, paint: paint.filter(p => typeof p === 'string' && p), colour: null};
    if (keep != null) this.setPaint(keep, false);
    this.frame();
    return obj;
  }
  async setConfig(src, opts) {
    if (!this.vehicle) throw new ModelError('none');
    const {paint, colour} = this.vehicle, parts = [...this.parts.keys()];
    const obj = await this.open(src, opts);
    this.root.remove(this.vehicle.root); disposeTree(this.vehicle.root);
    for (const k of parts) this.setPart(k, null);
    this.root.add(obj);
    this.vehicle = {root: obj, paint, colour: null};
    if (colour != null) this.setPaint(colour, false);
    this.render();
    return obj;
  }
  async setPart(name, src, opts) {
    const old = this.parts.get(name);
    if (old) { old.parent?.remove(old); disposeTree(old); this.parts.delete(name); }
    if (src == null) { this.render(); return null; }
    const obj = await this.open(src, opts);
    (this.vehicle?.root || this.root).add(obj);
    this.parts.set(name, obj);
    if (this.vehicle?.colour != null) tintTree(obj, this.vehicle.colour, n => this.vehicle.paint.some(p => n.includes(p)));
    this.render();
    return obj;
  }
  setPaint(rgb, draw = true) {
    if (!this.vehicle || !this.vehicle.paint.length) return false;
    const test = n => this.vehicle.paint.some(p => n.includes(p));
    tintTree(this.vehicle.root, rgb, test);
    for (const p of this.parts.values()) tintTree(p, rgb, test);
    this.vehicle.colour = rgb ?? null;
    if (draw) this.render();
    return true;
  }

  // ---- a gun (1.57.0, guns3d.js build): its parts as pieces, every file in the weapon's own space, so they are only
  // added to the scene. files [{key, src}]: the pieces of the build. A piece already on show with the same file stays,
  // one the build no longer has goes, the new ones load (an attachment swap reads one file); a failed load leaves the
  // gun as it was. The first build is framed
  async setPieces(files = [], {signal, onProgress} = {}) {
    const P = this.pieces ||= new Map();
    const want = new Set(files.map(f => f.key));
    const add = files.filter(f => P.get(f.key)?.userData.sgUrl !== f.src.url);
    const got = add.map(() => 0), total = add.reduce((a, f) => a + (f.src.size || 0), 0);
    const res = await Promise.allSettled(add.map((f, i) => this.openKept(f.src, {signal, onProgress: g => { got[i] = g; onProgress?.(got.reduce((a, b) => a + b, 0), total); }})));
    const bad = res.find(r => r.status === 'rejected');
    if (bad || signal?.aborted) {
      for (const r of res) if (r.status === 'fulfilled') disposeTree(r.value);
      throw signal?.aborted ? new DOMException('aborted', 'AbortError') : bad.reason;
    }
    const first = !P.size;
    for (const [k, o] of [...P]) if (!want.has(k) || add.some(f => f.key === k)) { o.parent?.remove(o); disposeTree(o); P.delete(k); }
    add.forEach((f, i) => { const o = res[i].value; o.userData.sgUrl = f.src.url; o.userData.sgPiece = f.key; this.root.add(o); P.set(f.key, o); });
    if (first) this.frame(); else this.render();
    return P.size;
  }


  // ---- view
  // studio: key, fill and rim lights over the room's light; room: the room's light alone (softer, flatter)
  setLights(mode, draw = true) {
    this.lightMode = mode === 'room' ? 'room' : 'studio';
    const studio = this.lightMode === 'studio';
    this.fill.visible = this.rim.visible = studio;
    this.key.intensity = studio ? 2.2 : 0.9;
    this.scene.environmentIntensity = studio ? 0.7 : 1.15;
    if (this.bd?.on) this.bdLook(true, true);
    if (draw) this.render();
  }
  // a slow turn, for a piece on its own; stops for good with dispose()
  setSpin(on) {
    this.controls.autoRotate = !!on;
    cancelAnimationFrame(this.raf);
    this.raf = 0;
    if (!on) return;
    let last = performance.now();
    const tick = now => {
      if (!this.renderer || !this.controls.autoRotate) return;
      this.controls.update((now - last) / 1000);
      last = now;
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }
  frame() {
    this.root.updateMatrixWorld(true);
    // only what is on show: a hidden piece (a replaced stock part, a reference wheel kept hidden) doesn't widen the
    // frame (from expcodes' fork); with nothing visible, the whole tree as before
    const box = new THREE.Box3(), one = new THREE.Box3(), from = this.base?.root || this.root;
    from.traverseVisible(o => { if (o.isMesh && o.geometry && !o.userData.sgRef) { one.makeEmpty(); one.expandByObject(o, true); box.union(one); } });
    if (box.isEmpty()) box.setFromObject(from, true);
    if (box.isEmpty()) { this.render(); return; }
    const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
    const r = Math.max(size.length() / 2, 0.05);
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    // a standing character (arms out, so not much taller than wide): its height and width fit the view with a margin;
    // anything else its bounding sphere
    const tall = size.y > Math.max(size.x, size.z) * 1.2;
    const t = Math.tan(fov / 2);
    const dist = tall ? Math.max(size.y * 0.54 / t, size.x * 0.54 / (t * this.camera.aspect)) + size.z / 2
      : r / Math.sin(Math.min(fov, fov * this.camera.aspect) / 2) * 1.05;
    this.controls.target.copy(centre);
    this.camera.near = Math.max(dist / 200, 0.005);
    this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();
    this.camera.position.copy(centre).addScaledVector(this.view, dist);
    this.controls.minDistance = dist * 0.12;
    this.controls.maxDistance = dist * 4;
    this.controls.update();
    this.home = {target: centre.clone(), position: this.camera.position.clone()};
    // the floor under it, the key light's shadow fitted around it
    if (this.ground) {
      this.ground.position.set(centre.x, box.min.y - 0.002, centre.z);
      this.ground.scale.setScalar(Math.max(size.x, size.z) * 1.6 + 0.4);
      this.ground.visible = true;
      const k = this.key, sc = k.shadow.camera, ext = Math.max(size.x, size.y, size.z) * 0.75;
      k.target.position.copy(centre);
      k.position.copy(centre).add(new THREE.Vector3(2.2, 4.2, 3.2).normalize().multiplyScalar(ext * 4));
      sc.left = sc.bottom = -ext; sc.right = sc.top = ext;
      sc.near = ext * 0.5; sc.far = ext * 8;
      sc.updateProjectionMatrix();
    }
    this.bdSchedule();
    this.render();
  }
  reset() {
    if (!this.home) return;
    this.controls.target.copy(this.home.target);
    this.camera.position.copy(this.home.position);
    this.controls.update();
  }
  // turn around the target: dx left/right, dy up/down, in radians
  rotate(dx, dy = 0) {
    const off = this.camera.position.clone().sub(this.controls.target);
    const s = new THREE.Spherical().setFromVector3(off);
    s.theta -= dx;
    s.phi = THREE.MathUtils.clamp(s.phi - dy, 0.05, Math.PI - 0.05);
    off.setFromSpherical(s);
    this.camera.position.copy(this.controls.target).add(off);
    this.controls.update();
  }
  // f < 1 comes closer, f > 1 moves away, within the distances frame() set
  zoom(f) {
    const off = this.camera.position.clone().sub(this.controls.target);
    const d = THREE.MathUtils.clamp(off.length() * f, this.controls.minDistance, this.controls.maxDistance);
    this.camera.position.copy(this.controls.target).add(off.setLength(d));
    this.controls.update();
  }
  // the drawing's pixel ratio: 1 on Simple, else the screen's, up to 1.5 (Normal) or 2 (High, not on a weak graphics
  // chip). The car views draw finer on High (Showroom.mmRatio)
  mmRatio() { return this.quality === 'simple' ? 1 : Math.min(window.devicePixelRatio || 1, this.quality === 'hd' && !lowEnd() ? 2 : 1.5); }
  resize() {
    if (!this.renderer) return;
    const w = Math.max(1, this.host.clientWidth), h = Math.max(1, this.host.clientHeight);
    this.renderer.setPixelRatio(this.mmRatio());
    this.renderer.setSize(w, h, false);
    this.root.traverse(o => { if (o.isLineSegments2) o.material.resolution.set(w, h); });
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.bd?.btn?.classList.toggle('is-compact', w < 760);
    this.render();
  }
  // ---- backdrop (BACKDROPS above). kind: 'wardrobe' or 'garage'
  bdInit(kind) {
    this.bd = {kind: BD_LOOK[kind] ? kind : null, root: null, chunks: [], lamps: [], on: false, state: 'idle', job: 0, btn: null,
      saved: null, colours: [this.key.color.clone(), this.fill.color.clone(), this.rim.color.clone()], timer: 0};
  }
  // the room's look (BD_LOOK); the Showroom's studio hall has its own
  get bdL() { return BD_LOOK[this.bd?.kind] || BD_LOOK.garage; }
  get bdSrc() {
    if (!this.bd?.kind) return null;
    let all = null;
    try { all = backdropsOf(); } catch { all = null; }
    const s = all?.[this.bd.kind];
    return s && typeof s.url === 'string' ? s : null;
  }
  // the toggle over the view, once there is a backdrop to show
  bdButton() {
    if (!this.bdOwnButton || !this.bd?.kind || !this.host || !this.bdSrc) return;
    let b = this.bd.btn;
    if (!b) {
      b = this.bd.btn = document.createElement('button');
      b.type = 'button';
      b.className = 'bd3-toggle';
      b.title = 'Show a plain background instead of the game’s room';
      const box = document.createElement('span'); box.className = 'bd3-box'; box.setAttribute('aria-hidden', 'true');
      const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg'), path = document.createElementNS(NS, 'path');
      svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('class', 'bd3-icon'); svg.setAttribute('aria-hidden', 'true');
      path.setAttribute('d', 'M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5');    // a picture: the plain background
      svg.append(path);
      const txt = document.createElement('span'); txt.className = 'bd3-label'; txt.textContent = 'Simple background';
      b.append(box, svg, txt);
      b.addEventListener('click', () => this.setSimple(!simpleBackground(), true));
      this.host.append(b);
    }
    b.setAttribute('aria-pressed', String(simpleBackground()));
    b.classList.toggle('is-compact', this.host.clientWidth < 760);   // beside a view's own camera buttons: the icon only
    b.classList.toggle('is-loading', this.bd.state === 'loading');
    b.hidden = this.bd.state === 'failed' || this.quality === 'simple';   // no room to switch off (Simple has none): no button
  }
  // the plain background (true) or the room (false); byUser: remembered for every 3D view
  setSimple(simple, byUser = false) {
    if (!this.bd?.kind) return;
    this.bdWanted = !simple;
    if (byUser) bdSetPref(simple ? '1' : '0');
    if (simple) this.bdShow(false);
    else if (this.bd.root) this.bdShow(true);
    else if (this.bd.state !== 'loading') { this.bd.state = 'idle'; this.bdSync(); }
    this.bdButton();
    this.render();
  }
  // after frame(): place the room under the subject, loading it first (in an idle moment after the model is drawn)
  // (a microtask: a subclass's frame() finishes setting the camera first)
  bdSchedule() {
    if (!this.bd?.kind || this.bd.queued) return;
    this.bd.queued = true;
    queueMicrotask(() => { this.bd.queued = false; this.bdSync(); });
  }
  bdSync() {
    if (!this.bd?.kind || !this.renderer) return;
    this.bdButton();
    if (this.quality === 'simple' || this.lost || simpleBackground() || !this.bdSrc || (!this.bdAuto && !this.bdWanted)) { if (this.bd.on) { this.bdShow(false); this.render(); } return; }
    if (this.bd.root) {
      this.bdPlace();
      if (this.bd.on) { this.bd.saved.far = this.controls.maxDistance; this.bdLook(true); } else this.bdShow(true);
      this.render();
      return;
    }
    if (this.bd.state !== 'idle') return;
    this.bd.state = 'loading';
    const job = ++this.bd.job;
    const later = typeof requestIdleCallback === 'function' ? f => requestIdleCallback(f, {timeout: 1500}) : f => setTimeout(f, 300);
    later(() => this.bdLoad(job));
  }
  async bdLoad(job) {
    const src = this.bdSrc;
    let done = () => {};
    try {
      if (!src) throw new ModelError('none');
      if (job !== this.bd.job || !this.renderer) return;
      try { done = (await guardOf('backdrop', this.quality)) || done; } catch { /* the page's guard: never in the way */ }
      if (job !== this.bd.job || !this.renderer) return;
      const obj = await this.parse(await fetchModel(src), {meshopt: true});
      if (job !== this.bd.job || !this.renderer) { disposeTree(obj); return; }
      this.bdAdopt(obj);
      this.bd.state = 'ready';
      if (simpleBackground()) { this.bdButton(); return; }
      this.bdPlace();
      this.bdShow(true);
      this.render();
      this.bdButton();
      this.bdCheckSpeed();
      if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => requestAnimationFrame(() => done()));
      else done();
    } catch {
      done();
      if (job === this.bd.job) { this.bd.state = 'failed'; this.bdButton(); }   // the plain background stays
    } finally {
      if (job !== this.bd.job || !this.renderer) done();
    }
  }
  // the file's chunks: floor and ceiling always drawn (the ceiling not from above it), the slices cut away towards the
  // camera; nothing in the room casts a shadow or takes the studio's shadow map (the floor shadow is the Viewer's own)
  bdAdopt(obj) {
    const L = this.bdL, root = new THREE.Group();
    root.name = 'backdrop';
    root.add(obj);
    obj.updateMatrixWorld(true);
    const chunks = [], tone = new THREE.Color(L.tone, L.tone, L.tone);
    let ceil = Infinity;
    obj.traverse(o => {
      if (!o.isMesh) return;
      o.castShadow = false; o.receiveShadow = false;
      rgbOnly(o.geometry);
      for (const m of [].concat(o.material)) {
        if (m.color) m.color.multiply(tone);
        if ('envMapIntensity' in m) m.envMapIntensity = 0.6;
        if (m.emissive && m.emissiveMap) m.emissiveIntensity = 1.4;
      }
      let n = ''; for (let p = o; p && !/^bd_/.test(n); p = p.parent) n = p.name || '';
      const box = new THREE.Box3().setFromObject(o, true), c = box.getCenter(new THREE.Vector3());
      const kind = /^bd_floor/.test(n) ? 'floor' : /^bd_ceil/.test(n) ? 'ceil' : 'slice';
      if (kind === 'ceil') ceil = Math.min(ceil, box.min.y);
      const dx = Math.max(box.min.x, 0, -box.max.x), dz = Math.max(box.min.z, 0, -box.max.z);
      chunks.push({o, kind, az: Math.atan2(c.x, c.z), r0: Math.hypot(dx, dz)});
    });
    this.bd.ceil = ceil;
    // the room's own lamps near the spot (hd: a few point lights, warm in the wardrobe)
    const lamps = (this.bdSrc?.lights || []).slice(0, this.quality === 'hd' ? L.lamps : 0);
    this.bd.lamps = lamps.map(l => {
      const p = new THREE.PointLight(new THREE.Color(l.colour || '#ffd2a0'), L.lamp, 6, 2);
      p.position.fromArray(l.p);
      root.add(p);
      return p;
    });
    root.visible = false;
    this.scene.add(root);
    this.bd.root = root; this.bd.chunks = chunks;
  }
  // the spot (the backdrop's origin) under the subject: on the floor it stands on, the room's open side towards the
  // camera's home side (+z for a character, -z for a car, which faces the camera from -z)
  bdPlace() {
    const r = this.bd.root;
    if (!r) return;
    this.root.updateMatrixWorld(true);
    const subject = this.base?.root || this.vehicle?.root || this.root, box = new THREE.Box3().setFromObject(subject, true);
    if (box.isEmpty()) return;
    const c = box.getCenter(new THREE.Vector3());
    let y = box.min.y;
    if (!this.base && !this.vehicle && this.bd.kind === 'wardrobe') y = Math.min(y, BODY_FLOOR);   // a garment on its own
    r.position.set(c.x, y, c.z);
    r.rotation.set(0, this.view.z >= 0 ? 0 : Math.PI, 0);
    r.updateMatrixWorld(true);
  }
  bdShow(on) {
    const B = this.bd;
    if (!B.root) { B.on = false; return; }
    B.on = !!on;
    B.root.visible = B.on;
    this.bdLook(B.on);
    this.onBackdrop?.(B.on);
  }
  // the room's light over the viewer's: base: the light settings just changed (setLights), take them as the new base
  bdLook(on, base = false) {
    const B = this.bd, L = this.bdL, c = this.controls;
    if (on) {
      if (!B.saved || base) B.saved = {bg: B.saved?.bg ?? this.scene.background, env: this.scene.environmentIntensity,
        key: this.key.intensity, fill: this.fill.intensity, rim: this.rim.intensity, fillOn: this.fill.visible, rimOn: this.rim.visible,
        polar: B.saved?.polar ?? c.maxPolarAngle, far: B.saved?.far ?? c.maxDistance};
      this.scene.background = new THREE.Color(L.bg);
      this.scene.environmentIntensity = L.env;
      this.key.color.setHex(L.key[0]); this.key.intensity = L.key[1];
      this.fill.color.setHex(L.fill[0]); this.fill.intensity = L.fill[1]; this.fill.visible = true;
      this.rim.color.setHex(L.rim[0]); this.rim.intensity = L.rim[1]; this.rim.visible = true;
      // the camera stays above the floor and inside the room's reach
      c.maxPolarAngle = Math.min(B.saved.polar, Math.PI / 2 - 0.04);
      if (this.home) c.maxDistance = Math.min(B.saved.far, Math.max(this.home.position.distanceTo(this.home.target) * 1.6, 4));
    } else if (B.saved) {
      const S = B.saved;
      this.scene.background = S.bg;
      this.scene.environmentIntensity = S.env;
      [this.key, this.fill, this.rim].forEach((l, i) => l.color.copy(B.colours[i]));
      this.key.intensity = S.key; this.fill.intensity = S.fill; this.rim.intensity = S.rim;
      this.fill.visible = S.fillOn; this.rim.visible = S.rimOn;
      c.maxPolarAngle = S.polar; c.maxDistance = S.far;
      B.saved = null;
    }
  }
  // the cut-away: slices within 62 degrees of the camera's side are hidden; the ceiling when the camera is above it
  bdCull() {
    const B = this.bd, r = B.root;
    if (!r?.visible) return;
    const p = r.worldToLocal(this.camera.position.clone()), az = Math.atan2(p.x, p.z), lim = THREE.MathUtils.degToRad(62);
    for (const ch of B.chunks) {
      if (ch.kind === 'floor') continue;
      if (ch.kind === 'ceil') { ch.o.visible = p.y < B.ceil - 0.05; continue; }
      let d = Math.abs(ch.az - az) % (Math.PI * 2);
      if (d > Math.PI) d = Math.PI * 2 - d;
      ch.o.visible = !(d < lim && ch.r0 < Math.hypot(p.x, p.z) + 0.5);
    }
  }
  // a phone or small screen that draws the room slowly (eight frames, median over 45 ms) goes back to the plain
  // background, and stays so ('auto') until the toggle is used
  bdCheckSpeed() {
    if (bdPref() || !lowEnd() || typeof requestAnimationFrame !== 'function') return;
    const times = [];
    let last = 0;
    const step = now => {
      if (!this.renderer || !this.bd.on) return;
      if (last) times.push(now - last);
      last = now;
      this.render();
      if (times.length < 8) { this.bd.timer = requestAnimationFrame(step); return; }
      times.sort((a, b) => a - b);
      if (times[4] > 45) { bdSetPref('auto'); this.setSimple(true); }
    };
    this.bd.timer = requestAnimationFrame(step);
  }
  bdDispose() {
    const B = this.bd;
    if (!B) return;
    B.job++;
    cancelAnimationFrame(B.timer);
    B.btn?.remove(); B.btn = null;
    if (B.root) { this.scene.remove(B.root); disposeTree(B.root); B.lamps.forEach(l => l.dispose?.()); }
    B.root = null; B.chunks = []; B.lamps = []; B.on = false;
  }
  render() {
    if (!this.renderer || this.lost) return;
    this.changedAt = typeof performance !== 'undefined' ? performance.now() : Date.now();
    if (this.onDemand) { this.dirty = true; this.wake(); return; }
    this.draw();
  }
  // onDemand: the next animation frame runs onTick(now) and draws once if anything changed
  wake() {
    if (this.drawRaf || !this.renderer || this.lost || typeof requestAnimationFrame !== 'function') return;
    this.drawRaf = requestAnimationFrame(now => {
      if (!this.renderer || this.lost) { this.drawRaf = 0; return; }
      let more = false;
      // a render() asked for by onTick (a camera move's 'change') is drawn below, in this frame: drawRaf stays set
      // until then, so it doesn't ask for another frame as well
      try { more = !!this.onTick?.(now); } catch (e) { console.error('3D view:', e); }
      this.drawRaf = 0;
      if (this.dirty) { this.dirty = false; this.draw(); }
      if (more) this.wake();
    });
  }
  draw() {
    if (!this.renderer || this.lost) return;
    if (this.bd?.on) this.bdCull();
    const t0 = performance.now();
    // drawHook (the new Wardrobe's still picture): draws the frame its own way and answers the scene pass's
    // {calls, triangles}, or nothing to have it drawn as usual
    let hooked = null;
    try { hooked = this.drawHook?.(this.renderer, this.scene, this.camera) || null; } catch (e) { console.error('3D view:', e); hooked = null; }
    if (!hooked) this.renderer.render(this.scene, this.camera);
    const f = this.frameInfo, info = hooked || this.renderer.info?.render;
    f.ms = performance.now() - t0; f.at = t0; f.frames++;
    if (info) { f.calls = info.calls; f.triangles = info.triangles; }
    this.onChange();
    this.aaKick(!hooked && !this.onDemand);
  }
  // EXPCODES' FORK: SMOOTH EDGES. The picture drawn once has stepped edges along every panel gap, spoke and thin line (the
  // screen's own smoothing takes four samples a pixel). So once the view stands still it is drawn again 16 times (8 on
  // Normal), each time moved by a part of a pixel, and the average is shown: every edge comes out soft, as on a
  // rendered picture. Two of them a frame, so it sharpens within a blink and costs nothing while the car turns: any
  // change draws the plain picture first and starts over. Off on Simple, and for good after any error.
  // The moved pictures go to a target the renderer treats as the screen (tone mapping and screen colours, the
  // isXRRenderTarget mark), so their average is the same picture, only smoother
  // (go false: a frame drawn by drawHook or for an on-demand view, which only stops a smoothing under way)
  aaKick(go = true) {
    const A = this.aa ||= {n: 0, timer: 0, raf: 0, off: false};
    clearTimeout(A.timer); A.timer = 0;
    if (A.raf) cancelAnimationFrame(A.raf);
    A.raf = 0; A.n = 0;
    if (!go || A.off || this.quality === 'simple' || this.raf || typeof requestAnimationFrame !== 'function') return;
    A.timer = setTimeout(() => { A.timer = 0; A.raf = requestAnimationFrame(() => this.aaStep()); }, 90);
  }
  aaStep() {
    const A = this.aa, r = this.renderer;
    if (!A) return;
    A.raf = 0;
    if (!r || this.lost || A.off || this.disposing || document.visibilityState === 'hidden') return;
    const N = this.quality === 'hd' ? 16 : 8;
    const halton = (i, b) => { let f = 1, x = 0; while (i > 0) { f /= b; x += f * (i % b); i = Math.floor(i / b); } return x; };
    const cam = this.camera, shadowAuto = r.shadowMap.autoUpdate, autoClear = r.autoClear;
    try {
      const size = r.getDrawingBufferSize(new THREE.Vector2()), W = size.x, H = size.y;
      if (!A.rt || A.rt.width !== W || A.rt.height !== H) {
        A.rt?.dispose(); A.acc?.dispose();
        A.rt = new THREE.WebGLRenderTarget(W, H, {type: THREE.HalfFloatType, samples: this.quality === 'hd' && r.getPixelRatio() <= (window.devicePixelRatio || 1) * 1.2 ? 4 : 0, depthBuffer: true});
        A.rt.isXRRenderTarget = true;
        A.rt.texture.colorSpace = THREE.SRGBColorSpace;
        A.acc = new THREE.WebGLRenderTarget(W, H, {type: THREE.HalfFloatType, depthBuffer: false});
        A.n = 0;
      }
      if (!A.mat) {
        A.mat = new THREE.ShaderMaterial({uniforms: {t: {value: null}, k: {value: 1}}, depthTest: false, depthWrite: false, toneMapped: false, premultipliedAlpha: true,
          vertexShader: ['varying vec2 vUv;', 'void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }'].join(' '),
          fragmentShader: ['uniform sampler2D t;', 'uniform float k;', 'varying vec2 vUv;', 'void main() { gl_FragColor = texture2D(t, vUv) * k; }'].join(' ')});
        A.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), A.mat);
        A.quad.frustumCulled = false;
        A.quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
      }
      const colour = r.getClearColor(new THREE.Color()), alpha = r.getClearAlpha();
      for (let k = 0; k < 2 && A.n < N; k++, A.n++) {
        cam.setViewOffset(W, H, halton(A.n + 1, 2) - 0.5, halton(A.n + 1, 3) - 0.5, W, H);
        r.shadowMap.autoUpdate = false;
        r.setRenderTarget(A.rt);
        r.render(this.scene, cam);
        r.setRenderTarget(A.acc);
        if (A.n === 0) { r.setClearColor(0x000000, 0); r.clear(); r.setClearColor(colour, alpha); }
        r.autoClear = false;
        A.mat.uniforms.t.value = A.rt.texture; A.mat.uniforms.k.value = 1 / N; A.mat.blending = THREE.AdditiveBlending;
        r.render(A.quad, A.quadCam);
        r.autoClear = autoClear;
      }
      cam.clearViewOffset();
      r.shadowMap.autoUpdate = shadowAuto;
      A.mat.uniforms.t.value = A.acc.texture; A.mat.uniforms.k.value = N / A.n; A.mat.blending = THREE.NoBlending;
      r.setRenderTarget(null);
      r.render(A.quad, A.quadCam);
    } catch (e) {
      A.off = true;
      try { cam.clearViewOffset(); r.shadowMap.autoUpdate = shadowAuto; r.autoClear = autoClear; r.setRenderTarget(null); r.render(this.scene, cam); } catch { /* the view is going away */ }
      return;
    }
    if (A.n < N) A.raf = requestAnimationFrame(() => this.aaStep());
  }
  aaDispose() {
    const A = this.aa;
    if (!A) return;
    clearTimeout(A.timer);
    if (A.raf) cancelAnimationFrame(A.raf);
    A.rt?.dispose(); A.acc?.dispose(); A.mat?.dispose(); A.quad?.geometry.dispose();
    this.aa = null;
  }
  // what the last frame cost: {ms (CPU time to submit it), calls, triangles, at, frames}
  stats() { return {...this.frameInfo}; }
  // the studio's image-based light (the new Wardrobe's neutral mood), made here on first use and kept: a dark room with
  // a large softbox (a touch warm) at the front left, a wide fill at the right, two rim strips behind and a soft top light, the
  // same places as its lights, so leather, eyes and skin reflect the lamps that light them
  studioEnv() {
    if (this.studioMap || !this.renderer) return this.studioMap || null;
    const pmrem = new THREE.PMREMGenerator(this.renderer), room = studioRoom();
    this.studioMap = pmrem.fromScene(room, 0.02).texture;
    room.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
    pmrem.dispose();
    return this.studioMap;
  }
  dispose() {
    cancelAnimationFrame(this.raf);
    if (this.drawRaf) { cancelAnimationFrame(this.drawRaf); this.drawRaf = 0; }
    this.studioMap?.dispose(); this.studioMap = null;
    this.aaDispose();
    this.bdDispose();
    this.ro?.disconnect();
    this.controls?.dispose();
    this.clear();
    this.envMap?.dispose();
    if (this.ground) { this.ground.geometry.dispose(); this.ground.material.dispose(); }
    this.key?.shadow?.map?.dispose();
    if (this.renderer) {
      this.disposing = true;                // forceContextLoss() fires webglcontextlost: not a lost context to report
      this.renderer.domElement.removeEventListener('webglcontextlost', this.onLost);
      this.renderer.dispose();
      if (!this.lost) this.renderer.forceContextLoss();   // a lost one has nothing left to give back
      this.renderer.domElement.remove();
    }
    this.renderer = null;
  }
}

// the studio room behind studioEnv(): emissive panels (brighter than white: the environment is drawn in linear light)
// (1.58: the key and top panels near white, so a gray garment stays gray in the reflections and the soft light)
// in a dark grey room. Directions as the new Wardrobe's lights give them: az degrees around the character from its
// front (+z), positive to the camera's right, el degrees up
export const STUDIO_PANELS = Object.freeze([
  {az: -42, el: 28, w: 1.7, h: 2.1, c: [1, 0.98, 0.95], i: 7},       // key, front left
  {az: 55, el: 8, w: 2.6, h: 2.2, c: [0.86, 0.92, 1], i: 1.7},        // fill, right
  {az: -135, el: 18, w: 0.55, h: 2.4, c: [0.7, 0.82, 1], i: 4.5},     // rim, behind left (cool)
  {az: 138, el: 16, w: 0.55, h: 2.4, c: [1, 0.8, 0.68], i: 3.8},      // rim, behind right (warm)
  {az: 0, el: 78, w: 1.6, h: 1.6, c: [1, 1, 1], i: 1.6},              // top
]);
function studioRoom() {
  const scene = new THREE.Scene();
  const box = new THREE.Mesh(new THREE.BoxGeometry(12, 8, 12), new THREE.MeshBasicMaterial({color: new THREE.Color(0.03, 0.032, 0.038), side: THREE.BackSide}));
  box.position.y = 2.5;
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(12, 12), new THREE.MeshBasicMaterial({color: new THREE.Color(0.05, 0.05, 0.055)}));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -1.4;
  scene.add(box, floor);
  for (const p of STUDIO_PANELS) {
    const a = THREE.MathUtils.degToRad(p.az), e = THREE.MathUtils.degToRad(p.el), d = 4.2;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(p.w, p.h), new THREE.MeshBasicMaterial({color: new THREE.Color(...p.c).multiplyScalar(p.i), side: THREE.DoubleSide}));
    m.position.set(Math.sin(a) * Math.cos(e) * d, Math.sin(e) * d, Math.cos(a) * Math.cos(e) * d);
    m.lookAt(0, 0, 0);
    scene.add(m);
  }
  return scene;
}

// ---- the showroom (1.51.0): the Garage's 3D editor, and View in 3D for a vehicle. A Viewer with a studio look: a
// neutral studio environment (three.js's RoomEnvironment, made here: no file, nothing fetched), ACES tone
// mapping, soft key light, a contact shadow under the car, on the high-detail setting a real shadow
// on a dark floor, clear-coated paint, see-through glass, chrome, matte tyres, decals (the stickers a livery
// part puts on the car), a slow turntable and, on police and emergency cars, flashing light bars.
//   loadAssembly({files, hidden, paint}, opts)  a car from several files (body, parts, decals) as one model
//   setQuality('hd' | 'web')    pixel ratio, shadows, texture filtering (the files are the caller's choice)
//   setSpin(on), setSirens(on)  the turntable; the light bars (steady when the system asks for reduced motion)
//   setSirenPattern(p)          'patrol' (red and blue), 'amber' or 'steady' (pull request #132 by NexusRisen); each
//                               flashing one changes at most about 3 times a second (WCAG 2.3.1), and none flashes
//                               with reduced motion on
//   setSirenAudio(m)            a siren tone made here (Web Audio, nothing fetched): 'off' (always the start),
//                               'wail' or 'yelp'; only on the user's pick, only while the bars are on and the page shows
//   setPaint(rgb)               the body paint, '#rrggbb' sRGB (materials named '#paint', the web3d export's convention)
//
// WHAT THE EXPORT'S FILES NEED (checked on the Police '19 Buffalo, 5 Dec 2026):
// * every material is double-sided in the files, and a car's panels are modelled as overlapping shells: drawn from both
//   sides, the inner faces show through with their normals turned away from the light (the near-black, blotchy paint
//   with blown-out patches). Opaque materials are drawn front-side only; only cut-out ones (grilles, mesh) stay two-sided.
// * COLOR_0 holds the part colours the export baked (black plastic, grey trim, white where the paint goes) in RGB and
//   another of the game's masks in alpha. three.js multiplies alpha into the material's, which cut holes in the
//   alpha-tested trims (the screen-door pattern): only RGB is kept.
// * the body's own primary paint shader is the one to repaint: other '#paint' materials (a secondary paint, such as the
//   black door panels of a patrol car) keep the colour the export gave them.
const REDUCED = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const GLASS = /glass|window|windscreen|screen_[fr]/i;
const SIREN = /siren|lightbar|light_bar|beacon|#siren|#light|emissive/i;
const LAMP = /#lamp|#siren/;
// EXPCODES' FORK: what a mesh of a high-quality car is to the game's tints, by the name after its '@' (mmTints): lf lr the
// front and rear lamps, if ir the front and rear indicators (the side repeaters with the front), ws fs rs rw the
// windscreen, the front side windows, the rear side windows and the rear window
const mmTintKind = name => {
  const n = String(name || '').split('@')[1] || '';
  if (!n || /^headlightcase/.test(n)) return null;
  if (/^windscreen_r/.test(n)) return 'rw';
  if (/^windscreen/.test(n)) return 'ws';
  if (/^window(_quarter)?_[lr]f/.test(n)) return 'fs';
  if (/^window/.test(n)) return 'rs';
  if (/^(headlight|foglight|extralight|drlight(_glass)?_[lrm]f)/.test(n)) return 'lf';
  if (/^(taillight|brakelight|reversinglight|drlight(_glass)?_[lrm]r)/.test(n)) return 'lr';
  if (/^indicator(_glass)?_[lr][fm]/.test(n)) return 'if';
  if (/^indicator(_glass)?_[lr]r/.test(n)) return 'ir';
  return null;
};
const shaderOf = n => (/shader\d+_([0-9a-f]{8})/.exec(n) || [])[1] || '';

// a soft round shadow, and the floor's fade at its edge, each drawn once on a canvas
function radial(stops) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [at, col] of stops) r.addColorStop(at, col);
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}
const contactShadow = () => Object.assign(radial([[0, 'rgba(0,0,0,0.62)'], [0.55, 'rgba(0,0,0,0.3)'], [1, 'rgba(0,0,0,0)']]), {colorSpace: THREE.SRGBColorSpace});
const floorFade = () => radial([[0, '#fff'], [0.45, '#fff'], [1, '#000']]);
// COLOR_0 without its alpha (see above); geometry shared by two meshes is changed once
function rgbOnly(geo) {
  const a = geo?.attributes?.color;
  if (!a || a.itemSize !== 4) return;
  const out = new a.array.constructor(a.count * 3);
  for (let i = 0; i < a.count; i++) { out[i * 3] = a.array[i * 4]; out[i * 3 + 1] = a.array[i * 4 + 1]; out[i * 3 + 2] = a.array[i * 4 + 2]; }
  geo.setAttribute('color', new THREE.BufferAttribute(out, 3, a.normalized));
}

// the pieces of an assembled car that don't touch its body at all (a switch piece whose mount bone the file lacks
// comes out at the skeleton's rest pose, floating beside the car: the self-check found one on the Lure Predator's
// configuration 19, where SixNG's whole-car file has it on the bow). Wheels and decals are left to their own checks.
export function unattached(car, margin = 0.15) {
  car.updateMatrixWorld(true);
  const body = new THREE.Box3(), out = [];
  for (const o of car.children) if (o.userData.sgRole === 'body') body.union(new THREE.Box3().setFromObject(o, true));
  if (body.isEmpty()) return out;
  body.expandByScalar(margin);
  for (const o of car.children) {
    if (['body', 'wheel', 'decal'].includes(o.userData.sgRole) || o.userData.sgForeign) continue;
    const b = new THREE.Box3().setFromObject(o, true);
    if (!b.isEmpty() && !b.intersectsBox(body)) out.push(o);
  }
  return out;
}

// a node of a part from another car (garage3d.js foreignFiles)
function isForeign(o) {
  for (let x = o; x; x = x.parent) if (x.userData?.sgForeign) return true;
  return false;
}
// PARTS FROM OTHER CARS (1.55.0, experimental): the game fits a part on the car's own bones of the names the part is
// modelled around, so each bone of another car's part that this car has by name is put where this car's is (top down,
// so a bone's children follow it). EXPCODES' FORK: a part's own mount point (the topmost bone its shape hangs on) that this
// car hasn't got goes on the car's origin: the game knows the place only by that name, and a part's shape is kept
// around its mount point, so without one it is drawn around the middle of the car (a helicopter's rocket pods on a
// car). Before, such a part stayed where it sat on its own model. Answers how many foreign files found none of
// their bones here
export function fitForeign(car) {
  car.updateMatrixWorld(true);
  const own = new Map();
  for (const c of car.children) if (!c.userData.sgForeign) c.traverse(o => { if (o.isBone && o.name && !own.has(o.name)) own.set(o.name, o); });
  const inv = new THREE.Matrix4(), m = new THREE.Matrix4();
  const origin = own.get('chassis')?.matrixWorld || car.matrixWorld;
  let lost = 0;
  // the bones a piece's shape hangs on: those its skinned meshes are weighted to, and the bone a plain mesh is under
  const mounts = root => {
    const used = new Set();
    root.traverse(o => {
      if (o.isSkinnedMesh && o.skeleton && o.geometry?.attributes?.skinIndex) {
        const si = o.geometry.attributes.skinIndex, sw = o.geometry.attributes.skinWeight;
        const seen = new Set();
        for (let i = 0; i < si.count; i++) for (let k = 0; k < 4; k++) if (!sw || sw.getComponent(i, k) > 0.01) seen.add(si.getComponent(i, k));
        for (const k of seen) if (o.skeleton.bones[k]) used.add(o.skeleton.bones[k]);
      } else if (o.isMesh) { for (let q = o.parent; q && q !== root.parent; q = q.parent) if (q.isBone) { used.add(q); break; } }
    });
    const top = new Set();
    for (const b of used) { let under = false; for (let q = b.parent; q && q !== root.parent; q = q.parent) if (used.has(q)) { under = true; break; } if (!under) top.add(b); }
    return top;
  };
  const walk = (o, hit, top) => {
    const t = o.isBone ? own.get(o.name) || (top.has(o) ? origin : null) : null;
    if (t) {
      m.copy(inv.copy(o.parent.matrixWorld).invert()).multiply(t.isObject3D ? t.matrixWorld : t);
      m.decompose(o.position, o.quaternion, o.scale);
      o.updateMatrixWorld(true);
      hit.n++;
    }
    for (const c of o.children) walk(c, hit, top);
  };
  for (const c of car.children) {
    if (!c.userData.sgForeign) continue;
    const hit = {n: 0};
    walk(c, hit, mounts(c));
    if (!hit.n) lost++;
    // a skinned piece's bounds follow its bones, so it isn't culled where it used to be
    else c.traverse(o => { if (o.isSkinnedMesh) { o.computeBoundingBox(); o.computeBoundingSphere(); } });
  }
  return lost;
}

// ---- THE STUDIO HALL (1.57.0, garagefeel): a workshop hall built in code, from expcodes' fork (https://github.com/expcodes/save-garage, ui/viewer3d.js garageRoom, GPL-3.0, credited in CREDITS.md), kept
// as he wrote it. Nothing is fetched: a concrete floor, panelled walls with roller doors, steel columns, a dark ceiling
// with rows of strip lights and a few props, its pictures drawn on canvases. It is the "Studio hall" choice of a car
// view's background (backdropStyle below); the game's own mod shop room stays the default. The hall is also what the
// paint reflects while it shows (Showroom.bdLoad). Its groups are named like the room file's chunks (bd_floor,
// bd_ceil, bd_wall), so the cut-away towards the camera works the same.
const HALL_SRC = {url: 'built:hall', lights: []};
// EXPCODES' FORK: CARBON. The weave drawn in the shader where a vertex's finish says carbon (mmFin.z: 1 twill, 2 plain, 3 forged,
// +0.5 for the large weaves): tows 7 mm wide (14 mm large; large plain 2.5 times plain, the ratio of the game's own
// tiling numbers) laid over the surface by its facing, near black, the tows
// one way glossier than the other so the weave shows in the reflections as it does on the cars; it fades to an even
// dark grey before it gets finer than the screen can draw. Forged: chopped chips, each a long cell around a random
// point with its own fibre direction and its own shine (some near black, some bright), darker along the chip edges.
// The game draws its weaves from pictures in a texture array this code cannot address yet, so the patterns are
// drawn here; their sizes follow the game's numbers
// EXPCODES' FORK: PAINT FINISHES AS THE GAME HAS THEM (app.js mmHqPaint, from the record's paint words). vMmFx: the clear
// coat (1 gloss, less for satin, 0 matte; -1: as the material is), the coat's roughness, the flake size (0 none, 1 to
// 3) and the pearl strength. vMmSpec: the paint's highlight colour (-1: none).
// Flakes: metal flakes lie under the lacquer at slightly different angles, so the base coat's normal is turned a
// little per flake (the lacquer on top stays smooth); they fade into an even sheen where a flake is smaller than a
// pixel, which keeps a turning car from flickering
const MM_FLAKE = `if (vMmFx.z > 0.5) {
  float mmCell = 0.0011 * vMmFx.z;
  vec3 mmQf = floor(vMmPos / mmCell);
  vec3 mmRf = fract(sin(vec3(dot(mmQf, vec3(127.1, 311.7, 74.7)), dot(mmQf, vec3(269.5, 183.3, 246.1)), dot(mmQf, vec3(113.5, 271.9, 124.6)))) * 43758.5453) - 0.5;
  float mmPx = max(length(dFdx(vMmPos)), length(dFdy(vMmPos)));
  float mmSee = clamp(mmCell / max(mmPx, 0.000001), 0.25, 1.0);
  normal = normalize(normal + mmRf * (0.16 + 0.07 * vMmFx.z) * mmSee);
}
`;
// The coat and the highlight colour: a metallic paint's reflections lean towards its highlight colour, and a pearl
// turns to it where the surface is seen at a glancing angle (head-on it stays its own colour). The falloff 2.3 is
// the game's own number for its pearl finishes
const MM_COAT = `#ifdef USE_CLEARCOAT
if (vMmFx.x >= 0.0) {
  material.clearcoat = clamp(vMmFx.x, 0.0, 1.0);
  material.clearcoatRoughness = clamp(vMmFx.y, 0.0525, 1.0);
}
#endif
if (vMmSpec.x >= 0.0) {
  float mmEdge = pow(1.0 - clamp(dot(normalize(normal), normalize(vViewPosition)), 0.0, 1.0), 2.3);
  float mmPearl = clamp(vMmFx.w * 0.26 * mmEdge, 0.0, 0.8);
  material.specularColor = mix(material.specularColor, vMmSpec, clamp(metalnessFactor * 0.3 + mmPearl, 0.0, 1.0));
  material.diffuseColor = mix(material.diffuseColor, vMmSpec * (1.0 - metalnessFactor * 0.5), mmPearl);
}
`;
const MM_CARBON = `if (vMmFin.z > 0.5) {
  vec3 mmA = abs(vMmNrm);
  vec2 mmC = (mmA.x > mmA.y && mmA.x > mmA.z) ? vMmPos.zy : (mmA.y > mmA.z ? vMmPos.xz : vMmPos.xy);
  float mmT = floor(vMmFin.z + 0.01);
  vec2 mmQ = mmC * (fract(vMmFin.z) > 0.25 ? (mmT > 1.5 && mmT < 2.5 ? 56.0 : 70.0) : 140.0);
  float mmW = max(length(dFdx(mmQ)), length(dFdy(mmQ)));
  float mmVis = 1.0 - smoothstep(0.1, 0.28, mmW);
  float mmV;
  if (mmT > 2.5) {
    vec2 mmG = mmQ * 0.3, mmI = floor(mmG), mmFr = fract(mmG), mmId = vec2(0.0);
    float mmBest = 9.0, mmNext = 9.0;
    for (int mmJ = -1; mmJ <= 1; mmJ++) for (int mmK = -1; mmK <= 1; mmK++) {
      vec2 mmO = vec2(float(mmK), float(mmJ)), mmCid = mmI + mmO;
      vec2 mmP = fract(sin(vec2(dot(mmCid, vec2(127.1, 311.7)), dot(mmCid, vec2(269.5, 183.3)))) * 43758.5453);
      float mmAn = fract(sin(dot(mmCid, vec2(74.7, 173.3))) * 43758.5453) * 3.14159;
      vec2 mmDv = mmO + mmP - mmFr, mmR = vec2(cos(mmAn) * mmDv.x + sin(mmAn) * mmDv.y, cos(mmAn) * mmDv.y - sin(mmAn) * mmDv.x);
      float mmDs = length(mmR * vec2(0.8, 1.9));
      if (mmDs < mmBest) { mmNext = mmBest; mmBest = mmDs; mmId = mmCid; } else if (mmDs < mmNext) mmNext = mmDs;
    }
    float mmH = fract(sin(dot(mmId, vec2(74.7, 173.3))) * 43758.5453) * 3.14159, mmH2 = fract(sin(dot(mmId, vec2(41.3, 289.1))) * 43758.5453);
    float mmFib = 0.8 + 0.2 * sin(dot(mmG, vec2(cos(mmH), sin(mmH))) * 55.0);
    mmV = (0.06 + 0.94 * mmH2 * mmH2) * mmFib * (0.35 + 0.65 * smoothstep(0.0, 0.07, mmNext - mmBest));
  } else {
    vec2 mmI = floor(mmQ), mmF = fract(mmQ);
    float mmM = mmT > 1.5 ? mod(mmI.x + mmI.y, 2.0) : step(2.0, mod(mmI.x + mmI.y, 4.0));
    float mmTow = sin((mmM > 0.5 ? mmF.x : mmF.y) * 3.14159);
    mmV = mmM > 0.5 ? 0.35 + 0.65 * mmTow : 0.05 + 0.25 * mmTow;
  }
  mmCarb = mix(0.4, mmV, mmVis);
  diffuseColor.rgb = mix(vec3(0.004), vec3(mmT > 2.5 ? 0.11 : 0.055), mmCarb);
}`;
// EXPCODES' FORK: PRINTS (Showroom mmPrints). A print is a picture laid on a mesh through one of its UV sets: its square is
// scaled by sx, sy around the centre (0.5 - ox, 0.5 - oy) and turned by rot degrees. These two are plain functions so
// they can be checked without a browser. The two rows of the matrix that takes a UV (u, v, 1) into the picture (0..1 inside it):
export function mmPrintXf(sx, sy, ox, oy, rot) {
  const a = rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), cx = 0.5 - ox, cy = 0.5 - oy;
  return [sx * c, sx * s, 0.5 - sx * (c * cx + s * cy), -sy * s, sy * c, 0.5 - sy * (-s * cx + c * cy)];
}
// the triangles a print can touch, as a corner list: all three corners in its zones (zone(i) is a vertex's zone; with
// no zone function every triangle counts) and the triangle's UV box over the picture's square (for a turned square
// the box around it). Triangles without UV area are left out. uv has getX/getY (a BufferAttribute)
export function mmPrintTris(index, count, zone, uv, zones, sx, sy, ox, oy, rot) {
  if (!sx || !sy) return [];
  const a = rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), cx = 0.5 - ox, cy = 0.5 - oy;
  const ex = (Math.abs(c / sx) + Math.abs(s / sy)) / 2, ey = (Math.abs(s / sx) + Math.abs(c / sy)) / 2;
  const Z = new Set(zones || []), out = [], n = index ? index.length : count;
  for (let t = 0; t + 2 < n; t += 3) {
    const i = index ? index[t] : t, j = index ? index[t + 1] : t + 1, k = index ? index[t + 2] : t + 2;
    if (zone && !(Z.has(zone(i)) && Z.has(zone(j)) && Z.has(zone(k)))) continue;
    const u0 = uv.getX(i), u1 = uv.getX(j), u2 = uv.getX(k), v0 = uv.getY(i), v1 = uv.getY(j), v2 = uv.getY(k);
    if (Math.max(u0, u1, u2) < cx - ex || Math.min(u0, u1, u2) > cx + ex || Math.max(v0, v1, v2) < cy - ey || Math.min(v0, v1, v2) > cy + ey) continue;
    if (Math.abs((u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0)) < 1e-12) continue;
    out.push(i, j, k);
  }
  return out;
}
// the print's colour in place of the material's: outside the picture's square nothing (no repeat). A mask's R, G and B
// are each laid on in their tint with its opacity, one after the other (mmPrT[0..2]: linear colour, opacity); a
// picture in its own colours is drawn as it is, through its alpha
const MM_PRINT_FRAG = `vec2 mmQ = (mmPrXf * vec3(vMmPrUv, 1.0)).xy;
if (mmQ.x < 0.0 || mmQ.x >= 1.0 || mmQ.y < 0.0 || mmQ.y >= 1.0) discard;
vec4 mmPx = texture2D(mmPrTex, mmQ);
if (mmPrKind > 0.5) diffuseColor = mmPx;
else {
  float mmM1 = mmPx.r * mmPrT[0].a, mmM2 = mmPx.g * mmPrT[1].a, mmM3 = mmPx.b * mmPrT[2].a;
  float mmAl = 1.0 - (1.0 - mmM1) * (1.0 - mmM2) * (1.0 - mmM3);
  vec3 mmCo = mmPrT[0].rgb * mmM1 * (1.0 - mmM2) * (1.0 - mmM3) + mmPrT[1].rgb * mmM2 * (1.0 - mmM3) + mmPrT[2].rgb * mmM3;
  diffuseColor = vec4(mmAl > 0.0 ? mmCo / mmAl : vec3(0.0), mmAl);
}
if (diffuseColor.a < 0.004) discard;`;
function garageRoom(aniso = 1, texSize = 1024) {
  let seed = 20261209;
  const rnd = () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const tex = (w, h, draw, rx = 1, ry = 1) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    draw(c.getContext('2d'), w, h);
    const t = new THREE.CanvasTexture(c);
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = aniso;
    return t;
  };
  const X = 11, Z = 13, H = 6.2, TILE = 5.5, FLOOR = 70;
  // poured concrete: one slab per tile, its joint on two edges; mottled, fine-grained, a few old stains
  const concrete = tex(texSize, texSize, (g, w, h) => {
    g.fillStyle = '#6f7275'; g.fillRect(0, 0, w, h);
    const blot = (x, y, r, col) => { for (const ox of [-w, 0, w]) for (const oy of [-h, 0, h]) {
      const q = g.createRadialGradient(x + ox, y + oy, 0, x + ox, y + oy, r); q.addColorStop(0, col); q.addColorStop(1, 'rgba(0,0,0,0)');
      g.fillStyle = q; g.fillRect(x + ox - r, y + oy - r, r * 2, r * 2); } };
    for (let i = 0; i < 180; i++) blot(rnd() * w, rnd() * h, w * (0.04 + rnd() * 0.2), rnd() < 0.5 ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.07)');
    for (let i = 0; i < 9; i++) blot(rnd() * w, rnd() * h, w * (0.015 + rnd() * 0.05), 'rgba(20,18,15,0.22)');
    const im = g.getImageData(0, 0, w, h), d = im.data;
    for (let i = 0; i < d.length; i += 4) { const n = (rnd() - 0.5) * 18; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
    g.putImageData(im, 0, 0);
    const j = Math.max(2, Math.round(w / 340));
    g.fillStyle = 'rgba(0,0,0,0.5)'; g.fillRect(0, 0, w, j); g.fillRect(0, 0, j, h);
    g.fillStyle = 'rgba(255,255,255,0.1)'; g.fillRect(0, j, w, 1); g.fillRect(j, 0, 1, h);
  }, FLOOR / TILE, FLOOR / TILE);
  // ribbed wall cladding: eight ribs a tile, each a soft light-to-shade roll
  const ribs = tex(512, 64, (g, w, h) => {
    for (let k = 0; k < 8; k++) { const x = k * w / 8, q = g.createLinearGradient(x, 0, x + w / 8, 0);
      q.addColorStop(0, '#7f8388'); q.addColorStop(0.45, '#a3a7ac'); q.addColorStop(0.8, '#8a8e93'); q.addColorStop(1, '#5d6064');
      g.fillStyle = q; g.fillRect(x, 0, w / 8 + 1, h); }
  });
  // a roller door's slats
  const slats = tex(64, 64, (g, w, h) => { const q = g.createLinearGradient(0, 0, 0, h);
    q.addColorStop(0, '#3b3e42'); q.addColorStop(0.12, '#8d9196'); q.addColorStop(0.7, '#74787d'); q.addColorStop(1, '#2c2e31');
    g.fillStyle = q; g.fillRect(0, 0, w, h); });
  const hazard = tex(256, 256, (g, w, h) => { g.fillStyle = '#d9a514'; g.fillRect(0, 0, w, h); g.fillStyle = '#17181a';
    for (let k = -2; k < 4; k++) { g.beginPath(); g.moveTo(k * w / 2, h); g.lineTo(k * w / 2 + w / 4, h); g.lineTo(k * w / 2 + w / 4 + w, 0); g.lineTo(k * w / 2 + w, 0); g.fill(); } });
  const std = o => new THREE.MeshStandardMaterial(o);
  const M = {
    floor: std({map: concrete, roughness: 0.42, metalness: 0}),
    clad: std({map: ribs, roughness: 0.55, metalness: 0.35}),
    band: std({color: 0x3b3f45, roughness: 0.7, metalness: 0}),
    stripe: std({color: 0x9c1f1f, roughness: 0.5, metalness: 0}),
    steel: std({color: 0x1d2024, roughness: 0.5, metalness: 0.6}),
    ceil: std({color: 0x1b1e22, roughness: 0.9, metalness: 0}),
    door: std({map: slats, roughness: 0.45, metalness: 0.6}),
    hazard: std({map: hazard, roughness: 0.6, metalness: 0}),
    lamp: std({color: 0x000000, emissive: 0xfff6e8, emissiveIntensity: 16, roughness: 1, metalness: 0}),
    red: std({color: 0xa11d1d, roughness: 0.38, metalness: 0.4}),
    rubber: std({color: 0x0e0e0f, roughness: 0.92, metalness: 0}),
    blue: std({color: 0x1d477c, roughness: 0.45, metalness: 0.5}),
    bench: std({color: 0x34373b, roughness: 0.6, metalness: 0.3}),
  };
  const root = new THREE.Group(); root.name = 'garage_room';
  const grp = (n, to = root) => { const g = new THREE.Group(); g.name = n; to.add(g); return g; };
  const put = (to, geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); to.add(m); return m; };
  const box = (to, mat, w, h, d, x, y, z) => put(to, new THREE.BoxGeometry(w, h, d), mat, x, y, z);
  // the floor runs on past the walls: with a wall cut away the hall still ends in floor, not in nothing
  const fl = put(grp('bd_floor'), new THREE.PlaneGeometry(FLOOR, FLOOR), M.floor, 0, 0, 0); fl.rotation.x = -Math.PI / 2;
  const cg = grp('bd_ceil');
  const ce = put(cg, new THREE.PlaneGeometry(X * 2, Z * 2), M.ceil, 0, H, 0); ce.rotation.x = Math.PI / 2;
  for (let z = -Z + 1.6; z < Z; z += 3.25) box(cg, M.steel, X * 2, 0.26, 0.14, 0, H - 0.3, z);
  for (const z of [-9.6, -4.8, 0, 4.8, 9.6]) for (const x of [-6.4, 0, 6.4]) {
    box(cg, M.lamp, 2.7, 0.05, 0.3, x, H - 0.95, z);
    box(cg, M.steel, 2.8, 0.1, 0.4, x, H - 0.87, z);
  }
  // a wall, looked at from inside: x along it, the hall on its +z side
  const wall = (len, x, z, ry, doors) => {
    const g = grp('bd_wall'); g.position.set(x, 0, z); g.rotation.y = ry;
    const clad = M.clad.clone(); clad.map = ribs.clone(); clad.map.repeat.set(len / 1.6, 1); clad.map.needsUpdate = true;
    put(g, new THREE.PlaneGeometry(len, H - 1.2), clad, 0, 1.2 + (H - 1.2) / 2, 0);
    put(g, new THREE.PlaneGeometry(len, 1.2), M.band, 0, 0.6, 0);
    put(g, new THREE.PlaneGeometry(len, 0.16), M.stripe, 0, 1.3, 0.004);
    for (let c = -len / 2 + TILE / 2; c < len / 2; c += TILE) {
      if (doors && Math.abs(Math.abs(c) - 2.75) < 0.1) continue;
      box(g, M.steel, 0.3, H, 0.3, c, H / 2, 0.15);
      box(g, M.hazard, 0.32, 0.9, 0.32, c, 0.45, 0.15);
    }
    if (doors) for (const dx of [-5.5, 5.5]) {
      const dm = M.door.clone(); dm.map = slats.clone(); dm.map.repeat.set(1, 38); dm.map.needsUpdate = true;
      put(g, new THREE.PlaneGeometry(4.4, 3.8), dm, dx, 1.9, 0.02);
      box(g, M.steel, 0.16, 3.96, 0.2, dx - 2.28, 1.98, 0.08); box(g, M.steel, 0.16, 3.96, 0.2, dx + 2.28, 1.98, 0.08);
      box(g, M.steel, 4.72, 0.4, 0.34, dx, 4.0, 0.15);
      box(g, M.hazard, 4.4, 0.12, 0.04, dx, 0.06, 0.04);
    }
    return g;
  };
  wall(X * 2, 0, -Z, 0, true); wall(X * 2, 0, Z, Math.PI, true);
  wall(Z * 2, -X, 0, Math.PI / 2, false); wall(Z * 2, X, 0, -Math.PI / 2, false);
  // along the side walls: tool chests and a bench, drums, stacked tyres
  const pg = grp('props');
  for (const z of [-7.2, -5.8, 6.4]) { box(pg, M.red, 0.62, 0.98, 1.25, -X + 0.55, 0.49, z); box(pg, M.steel, 0.66, 0.05, 1.29, -X + 0.55, 1.0, z); }
  box(pg, M.bench, 0.85, 0.06, 3.2, -X + 0.6, 0.92, 1.4); for (const z of [-0.1, 2.9]) box(pg, M.steel, 0.75, 0.9, 0.08, -X + 0.6, 0.45, z);
  const drum = new THREE.CylinderGeometry(0.29, 0.29, 0.88, 28), tyre = new THREE.CylinderGeometry(0.34, 0.34, 0.23, 32);
  for (const z of [1.2, 1.9, 2.6]) put(pg, drum, z === 1.9 ? M.red : M.blue, X - 0.6, 0.44, z);
  for (const [z, n] of [[-6.6, 5], [-5.8, 4], [-5.0, 5], [7.4, 3]]) for (let k = 0; k < n; k++) put(pg, tyre, M.rubber, X - 0.7, 0.115 + k * 0.235, z);
  return root;
}

export class Showroom extends Viewer {
  constructor(host, {quality = 'web', spin, ...o} = {}) {
    // the Viewer's own floor stays off: the showroom has its own (stage()); quality is set below, by setQuality
    super(host, {view: [-0.62, 0.28, -1], backdrop: 'garage', ...o, quality, floor: false});
    const r = this.renderer;
    // a car's paint keeps its colour in the light (the filmic curve turned a dark red salmon): the neutral curve where
    // this three.js has it (from expcodes' fork), else THREE.ACESFilmicToneMapping as before
    r.toneMapping = THREE.NeutralToneMapping || THREE.ACESFilmicToneMapping;
    r.toneMappingExposure = 1.0;
    r.shadowMap.type = THREE.PCFSoftShadowMap;
    // the Viewer's neutral studio (three.js's RoomEnvironment, made here) lights the car; of its key, fill and rim
    // lights only soft ones stay, as a car's clear coat shows a strong light as a blown-out hot spot
    this.setLights('studio', false);
    this.key.intensity = 1.1; this.fill.intensity = 0.3; this.rim.intensity = 0.55;
    this.scene.environmentIntensity = 0.9;
    this.floor = new THREE.Group();
    this.scene.add(this.floor);
    this.shadowTex = contactShadow();
    this.fadeTex = floorFade();
    this.quality = this.quality === 'hd' && quality === 'hd' ? 'hd' : this.quality === 'simple' ? 'simple' : 'web';
    this.spin = !REDUCED();
    this.sirens = {on: false, pattern: 'patrol', audio: 'off', ac: null, osc: null, lfo: null, gain: null, meshes: [], lights: [], t0: 0};
    this.mirror = null;
    this.raf = 0;
    this.controls.autoRotateSpeed = 1.2;
    this.controls.addEventListener('start', () => { if (this.spin) this.setSpin(false, true); });
    this.vis = () => {
      const ac = this.sirens.ac;                    // no siren tone from a page nobody is looking at
      if (ac) { if (document.visibilityState === 'hidden') ac.suspend().catch(() => {}); else if (this.sirens.osc) ac.resume().catch(() => {}); }
      this.tick();
    };
    document.addEventListener('visibilitychange', this.vis);
    // the dark studio disc gives way to the garage's own floor while the backdrop shows (the contact shadow stays)
    this.onBackdrop = on => { for (const c of this.floor.children) if (c.userData.sgDisc) c.visible = !on; };
    this.setQuality(this.quality);
  }

  // THE STUDIO HALL (1.57.0): with "Studio hall" picked, the room is the hall built in code (garageRoom above, from
  // expcodes' fork), not the game's mod shop file; the hall then becomes what the paint reflects, seen from a car's
  // height in the hall's own light, as in his fork
  get bdSrc() { return this.bd?.kind === 'garage' && backdropStyle() === 'hall' ? HALL_SRC : super.bdSrc; }
  get bdL() { return this.bdSrc === HALL_SRC ? HALL_LOOK : super.bdL; }
  async bdLoad(job) {
    if (this.bdSrc !== HALL_SRC) return super.bdLoad(job);
    try {
      if (job !== this.bd.job || !this.renderer) return;
      const hd = this.quality === 'hd', room = garageRoom(hd ? this.anisotropy : Math.min(this.anisotropy, 4), hd && !this.phone ? 2048 : 1024);
      const sc = new THREE.Scene(), pm = new THREE.PMREMGenerator(this.renderer);
      room.position.y = -1.1; sc.add(room, new THREE.AmbientLight(0xffffff, 2.4));
      this.bd.env = pm.fromScene(sc, 0.02, 0.1, 120).texture;
      pm.dispose(); sc.remove(room); room.position.y = 0;
      if (job !== this.bd.job || !this.renderer) { disposeTree(room); return; }
      this.bdAdopt(room);
      this.bd.state = 'ready';
      if (simpleBackground()) { this.bdButton(); return; }
      this.bdPlace(); this.bdShow(true); this.render(); this.bdButton(); this.bdCheckSpeed();
    } catch { if (job === this.bd.job) { this.bd.state = 'failed'; this.bdButton(); } }
  }
  bdLook(on, base) {
    super.bdLook(on, base);
    this.scene.environment = on && this.bd.env ? this.bd.env : this.envMap;
  }
  // a vehicle too long for the hall (an airliner, a train): the hall grows with it
  bdPlace() {
    super.bdPlace();
    const r = this.bd.root, car = this.vehicle?.root;
    if (!r || !car || this.bdSrc !== HALL_SRC) return;
    const size = new THREE.Box3().setFromObject(car, true).getSize(new THREE.Vector3());
    r.scale.setScalar(Math.max(1, Math.max(size.x, size.z) / 13, size.y / 4.6));
    r.updateMatrixWorld(true);
  }
  bdDispose() { this.bd?.env?.dispose(); if (this.bd) this.bd.env = null; super.bdDispose(); }
  // the background picked again (the game's room or the studio hall): the room in view now goes, the new one loads
  setBackdropStyle(v) {
    setBackdropStyle(v);
    this.bdReload();
  }
  // the room in view goes and the one backdropStyle() answers now loads (a pick, or a changed default)
  bdReload() {
    const B = this.bd;
    if (!B?.kind || !this.renderer) return;
    if (B.on) this.bdShow(false);
    B.job++;
    if (B.root) { this.scene.remove(B.root); disposeTree(B.root); B.lamps.forEach(l => l.dispose?.()); }
    B.env?.dispose(); B.env = null;
    B.root = null; B.chunks = []; B.lamps = []; B.state = 'idle';
    this.scene.environment = this.envMap;
    this.bdSync();
    this.render();
  }
  get phone() { return typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches; }
  // EXPCODES' FORK: SMOOTH EDGES WHILE THE CAR TURNS. High draws the picture one and a half times finer than the screen and
  // the browser scales it down: an edge that moves has no time to be averaged over many pictures (aaStep), so it is
  // drawn finer instead. Not above nine million points (a big window on a fine screen), not on a phone or a weak
  // graphics chip, and never coarser than before
  mmRatio() {
    const dpr = window.devicePixelRatio || 1;
    if (this.quality === 'simple') return 1;
    if (this.quality !== 'hd' || this.phone || lowEnd()) return Math.min(dpr, this.quality === 'hd' && !this.phone && !lowEnd() ? 2 : 1.5);
    const w = Math.max(1, this.host?.clientWidth || 1), h = Math.max(1, this.host?.clientHeight || 1);
    return Math.max(Math.min(dpr, 2), Math.min(dpr * 1.5, 3, Math.sqrt(9e6 / (w * h))));
  }
  // 'simple' keeps a view made on Simple as it is (its smoothing is set when it is made: the page makes a new one)
  setQuality(q) {
    this.quality = q === 'hd' ? 'hd' : q === 'simple' || (this.software && !Q3()?.picked()) ? 'simple' : 'web';
    if (this.lost) return;
    this.renderer.setPixelRatio(this.mmRatio());
    this.renderer.shadowMap.enabled = this.quality === 'hd';
    if (this.key) {
      this.key.castShadow = this.quality === 'hd';
      this.key.shadow.mapSize.set(2048, 2048);
      this.key.shadow.bias = -0.0003;
      this.key.shadow.radius = 6;
    }
    this.renderer.shadowMap.needsUpdate = true;
    if (this.vehicle) this.filter(this.vehicle.root);
    this.stage();
    this.resize();
    if (this.vehicle) this.bdSync();        // Simple: the game room goes; Normal and High: it comes back
  }
  // anisotropic filtering on the high-detail setting on a desktop (textures seen at a slant, the side of a car, stay sharp)
  filter(root) {
    const a = this.quality === 'hd' && !this.phone ? this.anisotropy : 1;
    root.traverse(o => { if (o.isMesh) for (const m of [].concat(o.material)) for (const v of Object.values(m)) if (v?.isTexture && v.anisotropy !== a) { v.anisotropy = a; v.needsUpdate = true; } });
  }

  // a car from several files: files [{src, siren, role}] (the body first; role 'body', 'part', 'wheel', 'decal' ...),
  // hidden: body nodes this configuration or a mod leaves out (their names as the export wrote them), paint: '#rrggbb'
  // (sRGB) or [r, g, b] in linear RGB. Files are fetched four at a time; the previous car is disposed of only once the
  // new one is ready, so a failed load leaves it on show. keepView: the camera stays where it is (a mod or a livery
  // changed on the same car).
  async loadAssembly({files = [], hidden = [], paint = null} = {}, {onProgress, signal, keepView = false} = {}) {
    if (!files.length) throw new ModelError('none');
    const got = new Array(files.length).fill(0), size = files.map(f => f.src.size || 0), total = size.reduce((a, b) => a + b, 0);
    const prog = () => onProgress?.(got.reduce((a, b) => a + b, 0), total);
    const objs = new Array(files.length);
    let next = 0;
    const worker = async () => {
      while (next < files.length) {
        const i = next++;
        objs[i] = await this.openKept(files[i].src, {signal, onProgress: g => { got[i] = g; prog(); }});
        if (signal?.aborted) throw new DOMException('aborted', 'AbortError');
      }
    };
    try { await Promise.all(Array.from({length: Math.min(4, files.length)}, worker)); await this.fitForeign(files, objs, signal); }
    catch (e) { for (const o of objs) if (o) disposeTree(o); throw e; }
    const car = new THREE.Group();
    car.name = 'vehicle';
    objs.forEach((o, i) => { o.userData.sgSiren = !!files[i].siren; o.userData.sgRole = files[i].role || (i ? 'part' : 'body');
      o.userData.sgForeign = !!(files[i].foreign || files[i].fit); o.userData.sgRef = !!files[i].ref; o.userData.mm = files[i].mm || null; car.add(o); });
    // body geometry this configuration leaves out (three.js names a node without [ ] . : /)
    const hide = new Set(hidden.map(n => THREE.PropertyBinding.sanitizeNodeName(String(n))));
    if (hide.size) car.traverse(o => { if (hide.has(o.name) && !isForeign(o)) o.visible = false; });
    fitForeign(car);
    for (const o of unattached(car)) if (!o.userData.sgForeign) o.visible = false;
    for (const o of car.children) if (o.userData.sgRef) o.visible = false;
    const view = keepView && this.vehicle ? {t: this.controls.target.clone(), p: this.camera.position.clone(), home: this.home} : null;
    this.setSirens(false);
    // EXPCODES' FORK: FAST 3D. The old car is let go only after the new one is drawn, so its shaders are reused, not built again
    const oldKids = [...this.root.children];
    for (const c of oldKids) this.root.remove(c);
    this.clear();
    this.root.add(car);
    this.vehicle = {root: car, paint: ['#paint'], colour: null};
    this.dress(car);
    this.filter(car);
    if (paint != null) this.setPaint(Array.isArray(paint) ? '#' + new THREE.Color().setRGB(...paint, THREE.LinearSRGBColorSpace).getHexString() : paint, false);
    if (view) {
      this.controls.target.copy(view.t); this.camera.position.copy(view.p); this.home = view.home; this.controls.update();
    } else this.frame();
    this.stage();
    this.findSirens();
    this.tick();
    for (const c of oldKids) disposeTree(c);
    return car;
  }
  // EXPCODES' FORK: HIGH-QUALITY CARS. A car from the high-quality files on this PC (ui/mm-hq): the body, then each part's
  // pieces put on the body's own mount points (its bones, by name), and the body nodes those parts replace hidden.
  // spec: {body: src, pieces: [{src, mount}], hidden: [node names], paint: '#rrggbb' | null}. The old car stays on show
  // until the new one is ready; keepView keeps the camera (a part changed on the same car).
  async loadHQ({body, pieces = [], hidden = [], paint = null, look = null, extras = [], extrasRef = []} = {}, {onProgress, signal, keepView = false, wide = false} = {}) {
    if (!body) throw new ModelError('none');
    const srcs = [body, ...pieces.map(p => p.src)];
    const got = new Array(srcs.length).fill(0), total = srcs.reduce((a, s) => a + (s.size || 0), 0);
    const objs = new Array(srcs.length);
    let next = 0;
    const worker = async () => {
      while (next < srcs.length) {
        const i = next++;
        try { objs[i] = await this.openKept(srcs[i], {signal, onProgress: g => { got[i] = g; onProgress?.(got.reduce((a, b) => a + b, 0), total); }}); }
        catch (e) { if (!i || e?.name === 'AbortError') throw e; objs[i] = null; }   // a missing piece: the car without it
        if (signal?.aborted) throw new DOMException('aborted', 'AbortError');
      }
    };
    try { await Promise.all(Array.from({length: Math.min(6, srcs.length)}, worker)); }
    catch (e) { for (const o of objs) if (o) disposeTree(o); throw e; }
    // EXPCODES' FORK: each file's root keeps its file name (mm-hq/<file>): the tyre zones are listed per file (mmPrints)
    objs.forEach((o, i) => { const m = o && /^mm-hq\/([^/?#]+\.glb)$/.exec(String(srcs[i]?.url || '')); if (m) o.userData.mmFile = m[1]; });
    // EXPCODES' FORK: PLATES IN BOTH SIZES. A piece made from two files (app.js mmHqPlateAlt): the model of p.src with the
    // pictures of p.skin, material by material of the same name (plate_art). Without its pictures it is left off: no
    // plate rather than another design's
    for (let i = 0; i < pieces.length; i++) {
      const p = pieces[i], o = objs[i + 1];
      if (!p.skin || !o) continue;
      let sk = null;
      try { sk = await this.openKept(p.skin, {signal}); }
      catch (e) { if (e?.name === 'AbortError') { for (const x of objs) if (x) disposeTree(x); throw e; } }
      const from = new Map();
      sk?.traverse(x => { if (x.isMesh) for (const m of [].concat(x.material)) if (m?.name && !from.has(m.name) && Object.values(m).some(v => v && v.isTexture)) from.set(m.name, m); });
      let put = 0;
      o.traverse(x => { if (x.isMesh) for (const m of [].concat(x.material)) { const s = from.get(m?.name); if (!s) continue; for (const [k, v] of Object.entries(s)) if (v && v.isTexture) m[k] = v; m.needsUpdate = true; put++; } });
      if (sk) disposeTree(sk);
      if (!put) { disposeTree(o); objs[i + 1] = null; }
      if (signal?.aborted) { for (const x of objs) if (x) disposeTree(x); throw new DOMException('aborted', 'AbortError'); }
    }
    const car = new THREE.Group(), b = objs[0];
    car.name = 'vehicle';
    b.userData.sgRole = 'body';
    car.add(b);
    const nodes = new Map();
    b.traverse(o => { if (o.name && !nodes.has(o.name)) nodes.set(o.name, o); });
    // EXPCODES' FORK: a piece that hangs on another part's mount (luggage on a roof rack) goes on after the parts it hangs on
    const order = pieces.map((p, i) => i).sort((x, y) => (pieces[x].parentMount ? 1 : 0) - (pieces[y].parentMount ? 1 : 0));
    // EXPCODES' FORK: PLACEMENT AS THE GAME DOES IT (read from the game's part records, 2026-12-11). A part names its bone by
    // the hash of its name and nothing else (no offset, no parent, no default): the game looks for it on the car and on
    // the parts already fitted (a tow hook on the tow bar's own bone), and draws the part's model in its own space there.
    // One model listed on several bones (a plate on plate_r or plate_f) is drawn only where the bone exists. A bone
    // found nowhere: the car's root (chassis, the origin), which an in-game photo shows (rocket pods beside the sills)
    const sane = n => THREE.PropertyBinding.sanitizeNodeName(String(n || ''));
    const onBody = i => !!nodes.get(sane(pieces[i].mount));
    const altKey = p => `${p.asset || ''}|${p.from || ''}|${p.grp || ''}`;
    const placed = new Set(pieces.map((p, i) => (onBody(i) ? altKey(p) : null)).filter(Boolean));
    const fitted = [];
    const inParts = (name, self) => { for (const f of fitted) if (f !== self) { const n = f.getObjectByName(name); if (n && n !== f) return n; } return null; };
    order.sort((x, y) => (onBody(x) ? 0 : 1) - (onBody(y) ? 0 : 1) || (pieces[x].parentMount ? 1 : 0) - (pieces[y].parentMount ? 1 : 0));
    order.forEach(i => {
      const p = pieces[i], o = objs[i + 1];
      if (!o) return;
      o.userData.sgRole = 'part';
      if (p.asset) o.userData.mmAsset = p.asset;          // its own paint zones (partZoneMaps)
      if (p.rim) o.userData.mmRim = p.rim;                // a rim from the save: sized to the wheel below
      if (p.rimWord != null) o.userData.mmRimWord = p.rimWord;   // EXPCODES' FORK: which rim (the front and rear lists differ)
      if (p.from) o.userData.mmHq = {from: p.from, grp: p.grp || ''};   // a merged part: Parts only keeps it, a click picks it
      let at = nodes.get(THREE.PropertyBinding.sanitizeNodeName(String(p.mount || '')));
      if (p.parentMount?.assets?.length) {
        const bone = THREE.PropertyBinding.sanitizeNodeName(String(p.parentMount.bone || p.mount || ''));
        pieces.forEach((h, k) => {
          const ho = objs[k + 1];
          if (at?.userData?.mmHost || !ho || k === i || !p.parentMount.assets.some(a => h.asset === a || String(h.asset || '').startsWith(a + '_'))) return;
          const n = ho.getObjectByName(bone);
          if (n) { at = n; at.userData.mmHost = true; o.userData.mmOnHost = true; }
        });
      }
      // the piece's own place on its mount (tyres: scaled to the wheel, mirrored on the right side)
      if (Array.isArray(p.matrix) && p.matrix.length === 16) new THREE.Matrix4().fromArray(p.matrix).decompose(o.position, o.quaternion, o.scale);
      // EXPCODES' FORK: MERGE AS THE GAME DOES IT. A part of another car hangs on THIS car's mount point of the same name,
      // with its own offset from it: the game knows a part's place only by that name, so a part made for another
      // car lands wherever this car has it (a skull from a pick-up's bed stands over a sports car's rear). With no
      // mount point of that name on this car or its fitted parts it hangs on the car's root, as the game does (mmNoMount)
      if (!at && (p.donor || p.origin)) at = inParts(sane(p.mount), o);
      if (!at && (p.donor || p.origin) && placed.has(altKey(p))) { disposeTree(o); objs[i + 1] = null; return; }   // another copy of it found its bone
      if (at) { at.add(o); fitted.push(o); if (p.donor || p.origin) placed.add(altKey(p)); }
      else if (p.donor || p.origin) { (nodes.get('chassis') || b).add(o); fitted.push(o); o.userData.mmNoMount = String(p.mount || ''); }
      else { b.add(o); o.visible = false; }
    });
    // hidden: a mesh (name@bone) or a whole node (wheel_lf_stock_tyre)
    const hide = new Set(hidden.map(n => THREE.PropertyBinding.sanitizeNodeName(String(n))));
    if (hide.size) b.traverse(o => { if (hide.has(o.name) && (o.userData.sgRole || '') !== 'part') o.visible = false; });
    // EXPCODES' FORK: a part of another car hides this car's panels of the same names (app.js mmHqSpec, look.hideAt)
    if (look?.hideAt?.length) { const at = new Set(look.hideAt); b.traverse(o => { if (o.isMesh && at.has(o.name.split('@')[1]) && (o.userData.sgRole || '') !== 'part') o.visible = false; }); }
    // EXPCODES' FORK: DOORS OFF (app.js mmHqDoors, look.off). The game takes the named pieces off the car: a door goes with
    // all that hangs on it (its door card, mirror and glass), a window it names by itself
    if (look?.off?.length) { const off = new Set(look.off); b.traverse(o => { if (off.has(o.isMesh ? o.name.split('@')[1] : o.name)) o.visible = false; }); }
    // EXPCODES' FORK: the rims' paint zones (valve cap, bolts, barrel...): a zone per vertex from the rim's own zone file
    if (look?.rimZones) await this.mmLoadRimZones(b, look, signal);
    // EXPCODES' FORK: ONE-CLICK LOOKS ON A HIGH-QUALITY CAR (mmAddLooks)
    if (extras.length) {
      try { await this.mmAddLooks(car, b, extras, extrasRef, signal); }
      catch (e) { if (e?.name === 'AbortError' || signal?.aborted) { disposeTree(car); throw e; } }
    }
    // the body paint: the files name it paint_P (dress() takes a material ending in #paint for the paint)
    car.traverse(o => { if (o.isMesh) for (const m of [].concat(o.material)) if (m && /^paint_P/.test(m.name || '') && !m.name.endsWith('#paint')) m.name += '#paint'; });
    const view = keepView && this.vehicle ? {t: this.controls.target.clone(), p: this.camera.position.clone(), home: this.home} : null;
    this.setSirens(false);
    const oldKids = [...this.root.children];
    for (const c of oldKids) this.root.remove(c);
    this.clear();
    // these files point the other way from Save Garage's own models: turned to face the camera like them (the view
    // opened on the car's back)
    car.rotation.y = Math.PI;
    this.root.add(car);
    this.vehicle = {root: car, paint: ['#paint'], colour: null};
    this.dress(car);
    this.filter(car);
    this.mmLookState = null;
    this.mmFitRims(car);
    this.mmFitWheels(car, look);
    this.mmNeon(car, look);
    if (look) this.mmApplyLook(look, false);
    else if (paint != null) this.setPaint(paint, false);
    if (view) { this.controls.target.copy(view.t); this.camera.position.copy(view.p); this.home = view.home; this.controls.update(); }
    else {
      this.resize();                    // the canvas may have just moved into a bigger host: frame on its real size
      // the files' pieces are skinned: their bone matrices exist only after a render, so the box came out wrong
      // (the camera ended straight over the roof). Pose them now, then frame
      this.mmFrameHQ(car, wide);
      // EXPCODES' FORK: the posed size is only right after the first drawing (it came out 2.5 times too close): framed again
      // then, unless the camera was zoomed or moved meanwhile (the spin only turns it around)
      const t0 = this.controls.target.clone(), d0 = this.camera.position.distanceTo(t0);
      requestAnimationFrame(() => requestAnimationFrame(() => {
        if (this.vehicle?.root !== car || this.controls.target.distanceTo(t0) > 1e-4 || Math.abs(this.camera.position.distanceTo(t0) - d0) > 1e-3) return;
        this.mmFrameHQ(car, wide); this.stage(); this.render();
      }));
    }
    this.stage();
    this.findSirens();
    this.tick();
    for (const c of oldKids) disposeTree(c);
    return car;
  }
  // EXPCODES' FORK: ONE-CLICK LOOKS ON A HIGH-QUALITY CAR. A look's parts (a helicopter's rocket pods, a police kit) come from
  // Save Garage's own models, not from the high-quality files. The car used to be redrawn on its basic model while a
  // look was on, which showed none of the car's own high-quality parts. Now the look's files go on top of the
  // high-quality car: placed exactly as on the basic model (fitForeign, against this car's own basic body, loaded only
  // to measure and never shown), then hung on a holder turned half around (those models point the other way).
  // extras: [{src, fit, mm, siren}] (garage3d.js lookFiles), ref: the car's own basic body files
  async mmAddLooks(car, body, extras, ref, signal) {
    const files = [...ref.map(src => ({src, role: 'body'})), ...extras.filter(x => x.fit?.kind === 'part')];
    if (files.length === ref.length) return;
    const objs = [];
    try {
      for (const f of files) {
        let o = null;
        try { o = await this.openKept(f.src, {signal}); } catch (e) { if (e?.name === 'AbortError') throw e; }
        if (signal?.aborted) throw new DOMException('aborted', 'AbortError');
        objs.push(o);
      }
      const got = files.map((f, i) => i).filter(i => objs[i]);
      await this.fitForeign(got.map(i => files[i]), got.map(i => objs[i]), signal);
    } catch (e) { for (const o of objs) if (o) disposeTree(o); throw e; }
    const holder = new THREE.Group();
    holder.name = 'mm_looks';
    objs.forEach((o, i) => {
      if (!o) return;
      const x = files[i];
      o.userData.sgRole = x.fit ? 'part' : 'body'; o.userData.sgForeign = !!x.fit; o.userData.sgSiren = !!x.siren;
      // a click on it and Parts only treat it as a part from another car (mmPick, mmSolo)
      if (x.fit) o.userData.mmHq = {from: x.mm?.from || '', grp: `${x.mm?.from || ''}:${parseInt(x.mm?.w || '0', 16) >>> 0}:look`};
      holder.add(o);
    });
    // a part's bones this car has by name go where this car's are (the basic body's: the same skeleton)
    fitForeign(holder);
    // the basic body was only the measure: out. Where it and the high-quality body differ (another origin), the looks move
    // with the difference of the two bodies' middles on the ground
    const inPart = o => { for (let q = o; q && q !== body; q = q.parent) if (q.userData.sgRole === 'part') return true; return false; };
    body.updateMatrixWorld(true);
    body.traverse(o => { if (o.isSkinnedMesh) o.skeleton.update(); });
    const hb = new THREE.Box3(), rb = new THREE.Box3(), one = new THREE.Box3();
    body.traverse(o => { if (o.isMesh && o.geometry && this.mmShown(o, body) && !inPart(o)) { one.makeEmpty(); one.expandByObject(o, true); hb.union(one); } });
    objs.forEach((o, i) => { if (o && !files[i].fit) { rb.union(new THREE.Box3().setFromObject(o, true)); holder.remove(o); disposeTree(o); } });
    if (!hb.isEmpty() && !rb.isEmpty()) {
      const hc = hb.getCenter(new THREE.Vector3()), rc = rb.getCenter(new THREE.Vector3());
      const d = new THREE.Vector3(-hc.x - rc.x, hb.min.y - rb.min.y, -hc.z - rc.z);
      this.mmLooksOff = d.clone();
      if (d.length() > 0.25) holder.children.forEach(o => o.position.add(d));
    }
    holder.traverse(m => { if (m.isSkinnedMesh) { m.computeBoundingBox(); m.computeBoundingSphere(); } });
    holder.rotation.y = Math.PI;
    car.add(holder);
  }
  async mmFitDonor(body, pieces, objs, nodes, signal) {
    const inPart = (o, root) => { for (let q = o; q && q !== root; q = q.parent) if (q.userData.sgRole === 'part') return true; return false; };
    const boxOf = root => {
      root.updateMatrixWorld(true);
      root.traverse(o => { if (o.isSkinnedMesh) o.skeleton.update(); });
      const box = new THREE.Box3(), one = new THREE.Box3();
      root.traverse(o => { if (o.isMesh && o.geometry && !inPart(o, root)) { one.makeEmpty(); one.expandByObject(o, true); box.union(one); } });
      return box;
    };
    // the pieces of one part move together: grouped by the part they belong to
    const groups = new Map();
    pieces.forEach((p, i) => { if (p.donor && objs[i]) { const k = p.grp || String(i); if (!groups.has(k)) groups.set(k, {p, os: []}); groups.get(k).os.push(objs[i]); } });
    const mine = boxOf(body), donors = new Map();
    for (const {p, os} of groups.values()) {
      if (!donors.has(p.donor.url)) {
        let d = null;
        try { d = await this.openKept(p.donor, {signal}); } catch (e) { if (e?.name === 'AbortError') throw e; }
        const dn = new Map();
        d?.traverse(x => { if (x.name && !dn.has(x.name)) dn.set(x.name, x); });
        donors.set(p.donor.url, d ? {box: boxOf(d), nodes: dn, root: d} : null);
      }
      const D = donors.get(p.donor.url);
      if (!D || D.box.isEmpty() || mine.isEmpty()) continue;
      const key = THREE.PropertyBinding.sanitizeNodeName(String(p.mount || ''));
      const tm = nodes.get(key), dm = D.nodes.get(key);
      body.updateMatrixWorld(true);
      // the part's box as it sat on the donor: its box here, moved by the difference between the two mounts
      const now = new THREE.Box3();
      for (const o of os) now.union(new THREE.Box3().setFromObject(o, true));
      if (now.isEmpty()) continue;
      const tw = tm ? tm.getWorldPosition(new THREE.Vector3()) : new THREE.Vector3(), dw = dm ? dm.getWorldPosition(new THREE.Vector3()) : new THREE.Vector3();
      const c = now.getCenter(new THREE.Vector3()).add(dw).sub(tw), want = new THREE.Vector3();
      for (const k of ['x', 'y', 'z']) {
        const dMin = D.box.min[k], dMax = D.box.max[k], dMid = (dMin + dMax) / 2, size = dMax - dMin || 1;
        const tMin = mine.min[k], tMax = mine.max[k];
        // near the middle: the same share of the body; else the same distance from the nearer edge
        if (Math.abs(c[k] - dMid) < size * 0.2) want[k] = tMin + (c[k] - dMin) / size * (tMax - tMin);
        else if (c[k] > dMid) want[k] = tMax - (dMax - c[k]);
        else want[k] = tMin + (c[k] - dMin);
      }
      // a part above the body's middle (a roof rack, luggage): its gap to the surface under it kept, from this car's own
      // roof, found by a ray down
      const dMidY = (D.box.min.y + D.box.max.y) / 2;
      if (c.y > dMidY) {
        const gapD = this.mmDown(D.root, c.x, c.z, D.box.max.y + 1, null);
        const hitT = this.mmDown(body, want.x, want.z, mine.max.y + 1, o => this.mmShown(o, body));
        if (gapD != null && hitT != null) {
          const bottom = now.min.y + dw.y - tw.y, half = c.y - bottom;
          want.y = hitT + (bottom - gapD) + half;
        }
      }
      const shift = want.sub(now.getCenter(new THREE.Vector3()));
      for (const o of os) {
        const at = o.getWorldPosition(new THREE.Vector3());
        o.position.copy(o.parent.worldToLocal(at.add(shift)));
        o.visible = true;
        o.userData.mmFitted = true;
      }
    }
    for (const D of donors.values()) if (D?.root) disposeTree(D.root);
  }
  // the height of the first surface straight down from (x, top, z) on a model's own meshes (no parts), or null
  mmDown(root, x, z, top, keep) {
    const meshes = [];
    root.traverse(o => { if (o.isMesh && (!keep || keep(o))) { for (let q = o; q && q !== root; q = q.parent) if (q.userData.sgRole === 'part') return; meshes.push(o); } });
    const ray = new THREE.Raycaster(new THREE.Vector3(x, top, z), new THREE.Vector3(0, -1, 0));
    const hit = ray.intersectObjects(meshes, false)[0];
    return hit ? hit.point.y : null;
  }
  mmShown(o, root) { for (let q = o; q && q !== root; q = q.parent) if (!q.visible) return false; return true; }
  mmFrameHQ(car, wide) {
    car.updateMatrixWorld(true);
    car.traverse(o => { if (o.isSkinnedMesh) o.skeleton.update(); });
    this.frame();
    if (wide) {                       // the studio: a little air around the car (it stood at under half the view's width at 1.4)
      const off = this.camera.position.clone().sub(this.controls.target).multiplyScalar(1.02);
      this.camera.position.copy(this.controls.target).add(off);
      this.controls.update();
      this.home = {target: this.controls.target.clone(), position: this.camera.position.clone()};
    }
    // the garage room keeps the zoom limit it found first (4 before any car): this car's own limit from now on, or
    // the room pulls the camera in until it ends straight over the roof
    const far = Math.max(this.controls.maxDistance, this.home.position.distanceTo(this.home.target) * 1.6);
    this.controls.maxDistance = far;
    if (this.bd?.saved) this.bd.saved.far = far;
  }
  // EXPCODES' FORK: THE SAVE'S LOOK ON A HIGH-QUALITY CAR. Every vertex of these files names its paint zone (the alpha of its
  // _color_24 colour, 0-255). The car's data maps zones to regions (each part file may have its own map), and the
  // record's picks point each region at a colour key: a body paint layer (P S T Q V), a textile or rim colour, or a
  // colour of its own, with a finish (roughness, metalness) where it has one. Drawn as vertex colours, with the finish
  // per vertex (mmFin). look: {zones: {zone: region}, partZones: {asset: {region: [zones]}}, regions: {region: key},
  // colours: {key: 'rrggbb'}, finishes: {key: [roughness, metalness]}, meshPaint: {mesh name: 'P'|'S'|...}}
  async mmLoadRimZones(root, look, signal) {
    const want = [];
    // the same rim on the other three wheels: the loader numbers the repeated name (name_1, name_2), the file's own name is kept
    const zn = o => look.rimZones[o.name] ? o.name : look.rimZones[o.userData?.name] ? o.userData.name : o.name.replace(/_\d+$/, '');
    root.traverse(o => { if (o.isMesh && look.rimZones[zn(o)]) want.push(o); });
    this.mmRimFiles ||= new Map();
    for (const o of want) {
      const f = look.rimZones[zn(o)];
      if (!this.mmRimFiles.has(f)) this.mmRimFiles.set(f, fetch('mm-hq/' + f, {signal}).then(r => r.ok ? r.json() : null).catch(() => null));
      const d = await this.mmRimFiles.get(f);
      if (signal?.aborted) throw new DOMException('aborted', 'AbortError');
      const b64 = d?.meshes?.[zn(o)];
      if (!b64) continue;
      const bin = atob(b64), z = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) z[i] = bin.charCodeAt(i);
      if (z.length !== o.geometry.getAttribute('position').count) continue;
      let rw = look.rim;
      for (let q = o; q; q = q.parent) if (q.userData?.mmRimWord != null) { rw = q.userData.mmRimWord; break; }
      const pick = d.byComponent?.[String(rw)] ?? 0;
      o.userData.mmRimZ = z;
      o.userData.mmRimRegions = (d.regions || [])[pick] || (d.regions || [])[0] || {};
    }
  }
  // EXPCODES' FORK: RECOLOUR WITHOUT A REBUILD (app.js mmHqSpec lsig). Another look for the car that is loaded: its paint,
  // finishes, tints, bulbs and tyre pictures, on the same pieces
  mmRelook(look) {
    if (!this.vehicle?.root || !look) return;
    this.mmApplyLook(look, true);
  }
  mmApplyLook(look, draw = true) {
    const car = this.vehicle?.root;
    if (!car || !look) return;
    this.mmLookState = look;
    this.mmLookRoot = car;
    const LAYER = {P: '7ed76b9f', S: '4c440679', T: 'a16130b6', Q: '70decfae', V: '13c5157c'};
    const lin = {}, colOf = k => {
      if (!k) return null;
      if (!(k in lin)) { const h = look.colours[k]; lin[k] = /^[0-9a-f]{6}$/i.test(h || '') ? new THREE.Color('#' + h) : null; }
      return lin[k];
    };
    const slin = {}, specOf = k => {               // EXPCODES' FORK: a colour key's highlight colour (look.specs)
      if (!k || !look.specs) return null;
      if (!(k in slin)) { const h = look.specs[k]; slin[k] = /^[0-9a-f]{6}$/i.test(h || '') ? new THREE.Color('#' + h) : null; }
      return slin[k];
    };
    const inv = {};
    const zonesOf = asset => {
      if (!asset || !look.partZones?.[asset]) return look.zones;
      if (!inv[asset]) { inv[asset] = {...look.zones}; for (const [r, zs] of Object.entries(look.partZones[asset])) for (const z of zs) inv[asset][z] = r; }
      return inv[asset];
    };
    // the livery (the first decal of the record's livery picks): its texture over the paint of the zones it lists
    const dec = (look.decals || []).find(x => x?.asset && Array.isArray(x.layout));
    const decZones = new Set(dec ? dec.layout[6] || [] : []);
    if (dec && this.mmDecUrl !== dec.asset) {
      this.mmDecUrl = dec.asset;
      this.mmDecTex?.dispose();
      this.mmDecTex = new THREE.TextureLoader().load('mm-hq/' + dec.asset, () => this.render());
      this.mmDecTex.flipY = false;
      this.mmDecTex.colorSpace = THREE.SRGBColorSpace;
    }
    const decXf = dec ? [Number(dec.layout[1]) || 1, Number(dec.layout[2]) || 1, Number(dec.layout[3]) || 0, Number(dec.layout[4]) || 0] : [1, 1, 0, 0];
    car.traverse(o => {
      if (!o.isMesh || !o.geometry) return;
      let asset = null, role = '';
      for (let p = o; p; p = p.parent) { asset ||= p.userData.mmAsset || null; role ||= p.userData.sgRole || ''; }
      const mats = [].concat(o.material);
      const layerOf = m => { const x = /^paint_([pstqv])/i.exec(matName(m)); return x ? LAYER[x[1].toUpperCase()] : null; };
      const meshLayer = LAYER[look.meshPaint?.[o.name]] || null;
      const meshKey = (role === 'body' && look.meshKeys?.[o.name.split('@')[1] || '']) || null;   // a panel coloured as a whole (the roof's material)
      const z = o.geometry.getAttribute('_color_24'), zw = z?.itemSize === 4;   // the zone: the colour's fourth number (alpha)
      // a rim with its zone file: each zone's colour from the most specific of its regions the record colours
      // (the valve cap over the whole rim), else rim colour 1
      const rz = o.userData.mmRimZ, rimKey = rz ? new Array(256).fill('1') : null;
      if (rz) {
        const best = new Array(256).fill(Infinity);
        for (const [r, zs] of Object.entries(o.userData.mmRimRegions || {})) {
          const k = look.regions[r];
          if (k == null) continue;
          for (const zi of zs) if (zs.length < best[zi]) { best[zi] = zs.length; rimKey[zi] = k; }
        }
      }
      // a rim file without zones: the whole rim in the save's rim colour 1, gloss
      if (!z && !rz && mats.some(m => /^rim/.test(matName(m))) && colOf('1')) {
        for (const m of mats) if (m?.isMeshStandardMaterial && /^rim/.test(matName(m))) { m.color.copy(colOf('1')); m.metalness = 0.35; m.roughness = 0.28; m.needsUpdate = true; }
        return;
      }
      if (!z && !rz && !mats.some(layerOf) && !meshLayer) return;
      if (!o.userData.mmOwnGeo) { o.geometry = o.geometry.clone(); o.userData.mmOwnGeo = true; }   // the kept file's geometry stays as it is
      const g = o.geometry, n = g.getAttribute('position').count;
      const groups = g.groups.length ? g.groups : [{start: 0, count: g.index ? g.index.count : n, materialIndex: 0}];
      // each vertex's material (for its base colour and paint layer)
      const vm = new Int16Array(n).fill(0);
      if (g.groups.length) for (const gr of groups) for (let i = gr.start; i < gr.start + gr.count; i++) vm[g.index ? g.index.getX(i) : i] = gr.materialIndex || 0;
      const zones = zonesOf(asset);
      const cols = new Float32Array(n * 3), fin = new Float32Array(n * 3), decw = new Float32Array(n), fxs = new Float32Array(n * 4), spc = new Float32Array(n * 3);
      for (const m of mats) if (m && !m.userData.mmBase) m.userData.mmBase = m.color ? m.color.clone() : new THREE.Color(1, 1, 1);
      for (let i = 0; i < n; i++) {
        const m = mats[vm[i]] || mats[0];
        let key = null;
        if (rz) key = rimKey[rz[i]];
        else if (z) {
          const zi = Math.round((zw ? z.getW(i) : z.getZ(i)) * 255), region = zones[zi];
          key = region ? look.regions[region] ?? null : meshKey;
          if (role === 'body' && decZones.has(zi)) decw[i] = 1;
        }
        if (key == null) key = layerOf(m) || meshLayer;
        let c = colOf(key) || colOf(look.regions[key]);
        if (!c) c = layerOf(m) ? colOf(layerOf(m)) : null;
        c ||= m?.userData.mmBase || new THREE.Color(1, 1, 1);
        cols[i * 3] = c.r; cols[i * 3 + 1] = c.g; cols[i * 3 + 2] = c.b;
        const f = look.finishes?.[key];
        fin[i * 3] = Array.isArray(f) && Number.isFinite(f[0]) ? f[0] : -1;
        fin[i * 3 + 1] = Array.isArray(f) && Number.isFinite(f[1]) ? f[1] : -1;
        fin[i * 3 + 2] = Array.isArray(f) && Number.isFinite(f[2]) ? f[2] : 0;      // a carbon weave: 1 twill, 2 plain, 3 forged (+0.5: large)
        // EXPCODES' FORK: the paint's clear coat, its roughness, flake size and pearl (look.coats) and its highlight colour
        // (look.specs); a coat of -1 and a highlight of -1: as the material is
        const cf = look.coats?.[key], sp = specOf(key);
        fxs[i * 4] = Array.isArray(cf) ? cf[0] : -1; fxs[i * 4 + 1] = Array.isArray(cf) ? cf[1] : 0; fxs[i * 4 + 2] = Array.isArray(cf) ? cf[2] : 0; fxs[i * 4 + 3] = Array.isArray(cf) ? cf[3] : 0;
        spc[i * 3] = sp ? sp.r : -1; spc[i * 3 + 1] = sp ? sp.g : 0; spc[i * 3 + 2] = sp ? sp.b : 0;
      }
      g.setAttribute('color', new THREE.BufferAttribute(cols, 3));
      g.setAttribute('mmFin', new THREE.BufferAttribute(fin, 3));
      g.setAttribute('mmFx', new THREE.BufferAttribute(fxs, 4));
      g.setAttribute('mmSpec', new THREE.BufferAttribute(spc, 3));
      g.setAttribute('mmDec', new THREE.BufferAttribute(decw, 1));
      const uvd = g.getAttribute('uv2') || g.getAttribute('uv1') || g.getAttribute('uv');   // liveries are laid out on the files' third UV set
      g.setAttribute('mmUv', uvd || new THREE.BufferAttribute(new Float32Array(n * 2), 2));
      for (const m of mats) {
        if (!m || !m.isMeshStandardMaterial) continue;
        m.vertexColors = true;
        m.color?.setRGB(1, 1, 1);
        const U = m.userData.mmU ||= {mmDecTex: {value: null}, mmDecOn: {value: 0}, mmDecXf: {value: new THREE.Vector4(1, 1, 0, 0)}};
        U.mmDecTex.value = dec ? this.mmDecTex : null;
        U.mmDecOn.value = dec && uvd ? 1 : 0;
        U.mmDecXf.value.set(...decXf);
        if (!m.userData.mmFinPatched) {
          const prev = m.onBeforeCompile, prevKey = m.customProgramCacheKey?.bind(m);
          m.onBeforeCompile = (sh, r) => {
            prev?.call(m, sh, r);
            Object.assign(sh.uniforms, U);
            sh.vertexShader = 'attribute vec3 mmFin;\nattribute vec4 mmFx;\nattribute vec3 mmSpec;\nattribute float mmDec;\nattribute vec2 mmUv;\nvarying vec4 vMmFx;\nvarying vec3 vMmSpec;\nvarying vec3 vMmFin;\nvarying float vMmDec;\nvarying vec2 vMmUv;\nvarying vec3 vMmPos;\nvarying vec3 vMmNrm;\n'
              + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvMmFin = mmFin; vMmFx = mmFx; vMmSpec = mmSpec; vMmDec = mmDec; vMmUv = mmUv; vMmPos = position; vMmNrm = normal;');
            sh.fragmentShader = 'varying vec3 vMmFin;\nvarying vec4 vMmFx;\nvarying vec3 vMmSpec;\nvarying float vMmDec;\nvarying vec2 vMmUv;\nvarying vec3 vMmPos;\nvarying vec3 vMmNrm;\nuniform sampler2D mmDecTex;\nuniform float mmDecOn;\nuniform vec4 mmDecXf;\nfloat mmCarb = -1.0;\n' + sh.fragmentShader
              .replace('#include <color_fragment>', '#include <color_fragment>\nif (mmDecOn > 0.5 && vMmDec > 0.5) { vec4 dl = texture2D(mmDecTex, vMmUv * mmDecXf.xy + mmDecXf.zw); diffuseColor.rgb = mix(diffuseColor.rgb, dl.rgb, dl.a); }\n' + MM_CARBON)
              .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nif (vMmFin.x >= 0.0) roughnessFactor = vMmFin.x;\nif (mmCarb >= 0.0) roughnessFactor = clamp(roughnessFactor + (0.4 - mmCarb) * 0.14, 0.05, 1.0);')
              .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\nif (vMmFin.y >= 0.0) metalnessFactor = vMmFin.y;')
              .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n' + MM_FLAKE)
              .replace('#include <lights_physical_fragment>', '#include <lights_physical_fragment>\n' + MM_COAT);
          };
          m.customProgramCacheKey = () => (prevKey ? prevKey() : '') + '|mm-fin6';
          m.userData.mmFinPatched = true;
        }
        m.needsUpdate = true;
      }
    });
    this.mmTints();
    this.mmSurf();
    this.mmPrints();
    if (draw) this.render();
  }
  // EXPCODES' FORK: TYRE WALL AND TREAD PICTURES (look.surf: {sidewall, tread, rear_sidewall, rear_tread: file}; app.js
  // mmHqSurf). A Tyre wall or Tyre tread option is a relief picture (a normal map, surface_<id>_<code>.webp) that
  // takes the place of the tyre's own on its sidewall or tread mesh (material tyre, mesh ...@sidewall / ...@tread);
  // the rear_ ones are for the rear tyres alone. Without one a tyre keeps the relief its file came with
  mmSurf() {
    const car = this.vehicle?.root;
    if (!car) return;
    const s = (this.mmLookRoot === car && this.mmLookState?.surf) || null, cache = (this.mmSurfTex ||= new Map());
    const tex = (file, like) => {
      if (!/^surface_[0-9a-f]{16}_[0-9a-f]{8}\.webp$/.test(file || '')) return null;
      if (!cache.has(file)) {
        const t = new THREE.TextureLoader().load('mm-hq/' + file, () => this.render(), undefined, () => { cache.set(file, null); this.mmSurf(); this.render(); });
        t.flipY = false; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; t.anisotropy = 8;
        if (like) { t.repeat.copy(like.repeat); t.offset.copy(like.offset); t.channel = like.channel; }
        cache.set(file, t);
      }
      return cache.get(file);
    };
    car.traverse(o => {
      if (!o.isMesh) return;
      const kind = /^(sidewall|tread)/.exec(o.name.split('@')[1] || '')?.[1];
      if (!kind) return;
      let p = o, rear = false;
      while (p && p !== car) { const m = /^wheel_[lr]([frm])/.exec(p.name || ''); if (m) { rear = m[1] !== 'f'; break; } p = p.parent; }
      const file = (rear && s?.['rear_' + kind]) || s?.[kind] || null;
      for (const m of [].concat(o.material)) {
        if (!m || matName(m) !== 'tyre' || (!m.normalMap && !m.userData.mmSurf0)) continue;
        if (m.userData.mmSurf0 === undefined) m.userData.mmSurf0 = m.normalMap;
        const want = (file && tex(file, m.userData.mmSurf0)) || m.userData.mmSurf0;
        if (m.normalMap !== want) { m.normalMap = want; m.needsUpdate = true; }
      }
    });
  }
  // EXPCODES' FORK: PRINTS ON THE TYRES AND THE BODY (look.prints, app.js mmHqPrints): the tyre decals (Decal list of the
  // tyres) and the liveries of planes, helicopters and boats. Each print is a layer over each mesh it touches: a mesh
  // of its own (same corners, so skinned pieces move with it) with only the triangles the print can reach, drawn just
  // above the surface (polygon offset) in a lit material that shows the picture and nothing outside it.
  // Where it goes: a tyre print (on 't') on the tyre triangles whose three corners are in its zones (227 sidewall,
  // 226 tread, 63 rubber), each corner's zone the game's own (mmTyreZonesOf); where a file has no zone list, on the
  // tyre meshes whose name says the zone; a body print (on 'b') on the triangles whose three corners are in its print
  // zones (the alpha of _color_25; glass: the red of _color_24), never on the wheels. The UV set is uv, uv1, uv2 or uv3 (p.uv 0-3).
  // The layers are made again only when the list changes (a recolour of the paint keeps them)
  // EXPCODES' FORK: HOW MUCH OF A LIVERY SHOWS ON THIS CAR. A livery of another vehicle is a picture laid on this car's own
  // layout, so how much of it lands on the body differs from car to car: one covers the whole car, another leaves a
  // few scraps or nothing. This measures it on the car in view, the way the 3D view draws it, without drawing it:
  // the picture is read small (64 x 64) and looked up at the body's own corners (every nth, a few thousand).
  // items: [{id, d: {asset, xf: [sx, sy, ox, oy], z: [zones]}}] a car livery (as mmApplyLook lays it: the third UV
  // set, the paint zones it lists, the picture's alpha), or [{id, p: [look.prints entries]}] an aircraft or boat
  // livery (as mmPrints lays it). Returns {id: [share of the body it colours 0..1, 1 when it prints on the tyres]};
  // null when no car is in view. The share is of the body's corners, not of its area: a guide, not a measure
  async mmLiveryCover(items) {
    const car = this.vehicle?.root;
    if (!car || !Array.isArray(items)) return null;
    const meshes = [];
    let tyres = false, total = 0;
    car.traverse(o => {
      if (!o.isMesh || !o.geometry || o.userData.mmPrint) return;
      let role = '', wheel = false;
      for (let q = o; q && q !== car; q = q.parent) { role ||= q.userData.sgRole || ''; if (/^wheel_[lr][frm]/.test(q.name || '')) wheel = true; }
      if (role === 'decal') return;
      const mats = [].concat(o.material);
      if (mats.some(m => matName(m) === 'tyre')) { tyres = true; return; }
      if (wheel) return;
      const g = o.geometry, n = g.getAttribute('position')?.count || 0;
      if (!n) return;
      meshes.push({g, n, body: role === 'body', glass: mats.some(m => matName(m) === 'glass')});
      total += n;
    });
    if (!total) return null;
    const step = Math.max(1, Math.floor(total / 6000));
    const zoneOf = (a, ch) => {                            // a zone attribute's channel as whole numbers, or null
      if (!a) return null;
      const f = a.normalized ? 255 : 1, get = ch === 'w' ? (a.itemSize === 4 ? i => a.getW(i) : i => a.getZ(i)) : i => a.getX(i);
      const z = new Uint8Array(a.count);
      for (let i = 0; i < a.count; i++) z[i] = Math.round(get(i) * f);
      return z;
    };
    for (const m of meshes) {
      const c24 = m.g.getAttribute('_color_24'), c25 = m.g.getAttribute('_color_25');
      m.zd = m.body ? zoneOf(c24, 'w') : null;             // the paint zone a car livery goes by
      m.zp = m.glass ? (c24?.itemSize === 4 ? zoneOf(c24, 'x') : null) : (c25?.itemSize === 4 ? zoneOf(c25, 'w') : null);   // the print zone
      m.uv = [m.g.getAttribute('uv'), m.g.getAttribute('uv1'), m.g.getAttribute('uv2'), m.g.getAttribute('uv3')];
    }
    const N = meshes.reduce((n, m) => n + Math.ceil(m.n / step), 0);
    const pics = this.mmCoverPics ||= new Map();
    const pic = file => {                                  // a picture's 64 x 64 pixels (RGBA), or null
      if (!/^[a-z0-9_]+\.(webp|png)$/.test(file || '')) return Promise.resolve(null);
      if (!pics.has(file)) pics.set(file, new Promise(done => {
        const im = new Image();
        im.onload = () => {
          try {
            const c = document.createElement('canvas'); c.width = c.height = 64;
            const x = c.getContext('2d', {willReadFrequently: true});
            x.drawImage(im, 0, 0, 64, 64);
            done(x.getImageData(0, 0, 64, 64).data);
          } catch { done(null); }
        };
        im.onerror = () => done(null);
        im.src = 'mm-hq/' + file;
      }));
      return pics.get(file);
    };
    const at = (px, u, v) => (Math.min(63, Math.max(0, Math.floor(v * 64))) * 64 + Math.min(63, Math.max(0, Math.floor(u * 64)))) * 4;
    const out = {};
    for (const it of items) {
      if (car !== this.vehicle?.root) return null;         // another car came in meanwhile
      let hit = 0, tyre = 0;
      if (it.d) {
        const px = await pic(it.d.asset), Z = new Set(it.d.z || []), [sx, sy, ox, oy] = it.d.xf || [1, 1, 0, 0];
        if (px) for (const m of meshes) {
          const uv = m.uv[2] || m.uv[1] || m.uv[0];
          if (!m.zd || !uv) continue;
          for (let i = 0; i < m.n; i += step) if (Z.has(m.zd[i]) && px[at(px, uv.getX(i) * sx + ox, uv.getY(i) * sy + oy) + 3] > 40) hit++;
        }
      } else {
        const seen = new Map();                            // a corner counts once however many prints reach it
        for (const p of it.p || []) {
          if (!Array.isArray(p.m) || p.m.length !== 5 || p.on !== 'b') continue;
          const sign = !p.uv && (p.z || []).length > 0 && p.z.every(z => z >= 216 && z <= 227) && p.m[0] === 1 && p.m[1] === 1 && !p.m[2] && !p.m[3] && !p.m[4];
          if (sign && tyres) tyre = 1;
          const px = await pic(p.img);
          if (!px) continue;
          const xf = mmPrintXf(...p.m), Z = new Set(p.z || []), on = p.k ? (j => px[j + 3] > 40) : (j => Math.max(p.t?.[0] ? px[j] * p.t[0][1] : 0, p.t?.[1] ? px[j + 1] * p.t[1][1] : 0, p.t?.[2] ? px[j + 2] * p.t[2][1] : 0) > 40);
          meshes.forEach((m, mi) => {
            const uv = m.uv[p.uv || 0];
            if (!m.zp || !uv || uv.itemSize !== 2) return;
            for (let i = 0; i < m.n; i += step) {
              if (!Z.has(m.zp[i])) continue;
              const u = uv.getX(i), v = uv.getY(i), qx = xf[0] * u + xf[1] * v + xf[2], qy = xf[3] * u + xf[4] * v + xf[5];
              if (qx < 0 || qx >= 1 || qy < 0 || qy >= 1 || !on(at(px, qx, qy))) continue;
              const k = mi * 1e7 + i;
              if (!seen.has(k)) { seen.set(k, 1); hit++; }
            }
          });
        }
      }
      out[it.id] = [N ? hit / N : 0, tyre];
    }
    return out;
  }
  mmPrints() {
    const car = this.vehicle?.root;
    if (!car) return;
    const list = (this.mmLookRoot === car && this.mmLookState?.prints) || [], key = JSON.stringify(list);
    if (car.userData.mmPrKey === key) return;
    for (const o of car.userData.mmPrMeshes || []) { o.parent?.remove(o); o.geometry.dispose(); o.material.dispose(); }
    car.userData.mmPrKey = key;
    car.userData.mmPrMeshes = [];
    if (!list.length) return;
    // EXPCODES' FORK: an aircraft livery's callsign letter (zones 216-227, the first UV set, the whole square once) is
    // printed by the game on every tyre's sidewall too: the Mammatus's "N" makes the ring of white blocks seen in
    // game (photo, 2026-12-11)
    const isSign = p => p.on === 'b' && !p.uv && (p.z || []).length > 0 && p.z.every(z => z >= 216 && z <= 227)
      && p.m[0] === 1 && p.m[1] === 1 && !p.m[2] && !p.m[3] && !p.m[4];
    // EXPCODES' FORK: TYRE ZONES PER VERTEX. A tyre file's meshes are cut by bone, not by print zone: the muscle tyres have
    // no sidewall mesh, their sidewall is in the ...@rubber mesh. The game's zone of each vertex (mm-hq/tyrezones.json,
    // app.js look.tyreZones) is read once, the first time a look with tyre or callsign prints needs it; the prints
    // wait for it and are drawn when it is here (the car isn't loaded again). Without it: by the mesh names
    const tzWant = !!this.mmLookState?.tyreZones && list.some(p => p.on === 't' || (Array.isArray(p.m) && p.m.length === 5 && isSign(p)));
    if (tzWant && this.mmTzFiles === undefined) {
      if (!this.mmTzLoad) {
        this.mmTzLoad = fetch('mm-hq/tyrezones.json', {cache: 'no-store'}).then(r => (r.ok ? r.json() : null)).catch(() => null).then(j => {
          this.mmTzFiles = j && j.v === 1 && j.files && typeof j.files === 'object' ? j.files : null;
          const c = this.vehicle?.root;
          if (c) { c.userData.mmPrKey = null; this.mmPrints(); this.render(); }
        });
      }
      car.userData.mmPrKey = key + '|tz';
      return;
    }
    const tzFiles = tzWant ? this.mmTzFiles : null;
    const TZ = {sidewall: 227, tread: 226, rubber: 63}, meshes = [];
    car.traverse(o => {
      if (!o.isMesh || !o.geometry || o.userData.mmPrint) return;
      let role = '', wheel = false;
      for (let q = o; q && q !== car; q = q.parent) { role ||= q.userData.sgRole || ''; if (/^wheel_[lr][frm]/.test(q.name || '')) wheel = true; }
      if (role === 'decal') return;
      const mats = [].concat(o.material);
      const tyre = mats.some(m => matName(m) === 'tyre');
      meshes.push({o, wheel, tyre, glass: mats.some(m => matName(m) === 'glass'), kind: /^(sidewall|tread|rubber)/.exec(o.name.split('@')[1] || '')?.[1] || null, m0: mats[0],
        tz: tyre && tzFiles ? this.mmTyreZonesOf(o, car, tzFiles) : null});
    });
    // each vertex's print zone, once per geometry
    const zc = this.mmPrZones ||= new WeakMap();
    const zonesOf = (g, glass) => {
      let e = zc.get(g);
      if (!e) zc.set(g, e = {});
      const k = glass ? 'g' : 'b';
      if (!(k in e)) {
        const a = g.getAttribute(glass ? '_color_24' : '_color_25');
        if (!a || a.itemSize !== 4) e[k] = null;
        else {
          const z = new Uint8Array(a.count), f = a.normalized ? 255 : 1;
          for (let i = 0; i < a.count; i++) z[i] = Math.round((glass ? a.getX(i) : a.getW(i)) * f);
          e[k] = z;
        }
      }
      return e[k];
    };
    list.forEach((p, pi) => {
      const tex = this.mmPrTexOf(p.img, p.k);
      if (!tex || !Array.isArray(p.m) || p.m.length !== 5) return;
      const xf = mmPrintXf(...p.m);
      const tint = [0, 1, 2].map(i => {
        const x = p.t?.[i], c = x && /^[0-9a-f]{6}$/i.test(x[0] || '') ? new THREE.Color('#' + x[0]) : null;
        return new THREE.Vector4(c ? c.r : 0, c ? c.g : 0, c ? c.b : 0, c ? Math.min(1, Math.max(0, +x[1] || 0)) : 0);
      });
      const sign = isSign(p);
      for (const {o, wheel, tyre, glass, kind, m0, tz} of meshes) {
        let zone = null, zs = p.z;
        // a tyre print: on the triangles of its zones by the game's zone of each corner, or on the mesh its name says.
        // A callsign: its zones aren't the tyre's, so on the sidewall (zone 227) of every tyre
        if (p.on === 't' && tyre && tz) zone = tz;
        else if (p.on === 't') { if (!tyre || !kind || !(p.z || []).includes(TZ[kind])) continue; }
        else if (sign && tyre && tz) { zone = tz; zs = [227]; }
        else if (sign && tyre) { if (kind !== 'sidewall') continue; }
        else {
          if (wheel || tyre) continue;
          zone = zonesOf(o.geometry, glass);
          if (!zone) continue;
        }
        const g0 = o.geometry, uv = g0.getAttribute(p.uv ? 'uv' + p.uv : 'uv');
        if (!uv || uv.itemSize !== 2) continue;
        const tris = mmPrintTris(g0.index ? g0.index.array : null, g0.getAttribute('position').count, zone ? (i => zone[i]) : null, uv, zs, ...p.m);
        if (!tris.length) continue;
        const g = new THREE.BufferGeometry();
        // EXPCODES' FORK: the layer shares the mesh's own corner lists. three frees every list a geometry holds when it is
        // disposed, which would take them from the tyre or the body (and the cached copy of its file) as well, so
        // they are let go first and only the layer's own triangle list is freed
        const d0 = g.dispose.bind(g);
        g.dispose = () => { for (const k of Object.keys(g.attributes)) g.deleteAttribute(k); d0(); };
        for (const a of ['position', 'normal', 'skinIndex', 'skinWeight']) { const x = g0.getAttribute(a); if (x) g.setAttribute(a, x); }
        g.setAttribute('mmPrUv', uv);
        g.setIndex(tris);
        if (g0.boundingSphere) g.boundingSphere = g0.boundingSphere.clone();
        const mat = new THREE.MeshStandardMaterial({color: 0xffffff, roughness: Number.isFinite(m0?.roughness) ? m0.roughness : 0.5, metalness: Number.isFinite(m0?.metalness) ? m0.metalness : 0,
          side: m0?.side ?? THREE.FrontSide, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
          blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor});
        // EXPCODES' FORK: blended, but drawn with the solid meshes right after the one it lies on (renderOrder): in the
        // see-through pass the body hid every print (tested in the Studio, 2026-12-11)
        mat.name = 'mm_print';
        const U = {mmPrTex: {value: tex}, mmPrXf: {value: new THREE.Matrix3().set(...xf, 0, 0, 1)}, mmPrKind: {value: p.k ? 1 : 0}, mmPrT: {value: tint}};
        mat.onBeforeCompile = sh => {
          Object.assign(sh.uniforms, U);
          sh.vertexShader = 'attribute vec2 mmPrUv;\nvarying vec2 vMmPrUv;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvMmPrUv = mmPrUv;');
          sh.fragmentShader = 'uniform sampler2D mmPrTex;\nuniform mat3 mmPrXf;\nuniform float mmPrKind;\nuniform vec4 mmPrT[3];\nvarying vec2 vMmPrUv;\n'
            + sh.fragmentShader.replace('#include <map_fragment>', MM_PRINT_FRAG);
        };
        mat.customProgramCacheKey = () => 'mm-print-1';
        const x = o.isSkinnedMesh ? new THREE.SkinnedMesh(g, mat) : new THREE.Mesh(g, mat);
        if (o.isSkinnedMesh) { x.bind(o.skeleton, o.bindMatrix); x.bindMode = o.bindMode; }
        x.name = 'mm_print';
        x.userData.mmPrint = true;
        x.renderOrder = (glass ? 30 : 8) + 0.01 * pi;
        x.frustumCulled = o.frustumCulled;
        x.receiveShadow = o.receiveShadow;
        x.castShadow = false;
        o.add(x);
        car.userData.mmPrMeshes.push(x);
      }
    });
  }
  // EXPCODES' FORK: the game's print zone of each vertex of a tyre mesh (mm-hq/tyrezones.json: per file, per mesh name, a
  // base64 byte per vertex in the file's order), or null. The file is the nearest loaded root's (loadHQ mmFile: a
  // tyre piece's own file, or the car's for its stock tyres); the mesh by the name in the file (the loader numbers a
  // repeated name: name_1). Read once per geometry; a list of another length than the mesh's corners isn't used
  mmTyreZonesOf(o, car, files) {
    let file = null;
    for (let q = o; q && !file; q = q === car ? null : q.parent) file = q.userData.mmFile || null;
    const per = file && files[file];
    if (!per) return null;
    const g = o.geometry, zc = this.mmPrZones ||= new WeakMap();
    let e = zc.get(g);
    if (!e) zc.set(g, e = {});
    if (!('t' in e)) {
      const nm = [o.userData.name, o.name, o.name.replace(/_\d+$/, '')].find(n => n && typeof per[n] === 'string');
      let z = null;
      if (nm) {
        try {
          const bin = atob(per[nm]);
          z = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) z[i] = bin.charCodeAt(i);
        } catch { z = null; }
      }
      e.t = z && z.length === g.getAttribute('position')?.count ? z : null;
    }
    return e.t;
  }
  // a print's picture (mm-hq/<file>, kept for the next car): a mask holds weights (no colour space), a picture in its
  // own colours is sRGB. Not on the PC: null, and the print is left out
  mmPrTexOf(file, kind) {
    if (!/^(tyremask|airprint)_[0-9a-f]{16}\.png$/.test(file || '')) return null;
    const cache = this.mmPrTex ||= new Map(), k = file + (kind ? '|c' : '|m');
    if (!cache.has(k)) {
      const t = new THREE.TextureLoader().load('mm-hq/' + file, () => this.render(), undefined, () => { cache.set(k, null); });
      t.flipY = false;
      t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping;
      t.colorSpace = kind ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      t.anisotropy = 8;
      cache.set(k, t);
    }
    return cache.get(k);
  }
  // EXPCODES' FORK: LAMP AND WINDOW TINTS (look.tints, app.js mmHqTints: what each tint lets through, 'rrggbb' as fractions
  // of 255). The files mark neither the lamps nor the windows with a zone of their own (their vertices are all zone
  // 254), so a tint goes by the mesh's name (mmTintKind). A tint is a film: what is behind the glass is filtered
  // channel by channel (a constant blend colour, so a yellow film takes the blue out instead of only darkening) and
  // the glass's own shine stays on top; a lamp's lit surface behind it takes the colour too
  mmTints() {
    const car = this.vehicle?.root;
    if (!car) return;
    const t = (this.mmLookRoot === car && this.mmLookState?.tints) || null;
    const frac = h => (/^[0-9a-f]{6}$/i.test(h || '') ? [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255) : null);
    car.traverse(o => {
      if (!o.isMesh) return;
      const kind = mmTintKind(o.name) || mmTintKind(o.parent?.name);
      if (!kind) return;
      const T = frac(t?.[kind]);
      for (const m of [].concat(o.material)) {
        if (!m?.color) continue;
        const g = m.userData.sgGlass, lamp = !g && kind.length === 2 && 'li'.includes(kind[0]) && /^light_/.test(matName(m));
        if (!g && !lamp) continue;
        const b0 = m.userData.mmTint0;
        if (!T) {
          if (!b0) continue;                       // never tinted: left as it is (the Mod shop's shown-only tint stays)
          m.color.copy(b0.color); m.opacity = b0.opacity; if (b0.emissive) m.emissive.copy(b0.emissive);
          m.blending = THREE.NormalBlending; m.userData.mmTinted = false; m.needsUpdate = true;
          continue;
        }
        const b = b0 || (m.userData.mmTint0 = {color: m.color.clone(), opacity: g ? g.opacity : m.opacity, emissive: m.emissive ? (m.userData.mmBulb0?.e || m.emissive).clone() : null});
        if (g) {
          const clear = 1 - b.opacity;             // what the untinted glass lets through
          Object.assign(m, {blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.ConstantColorFactor,
            blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor});
          m.blendColor.setRGB(clear * T[0], clear * T[1], clear * T[2]);
          m.opacity = 1 - clear * (T[0] + T[1] + T[2]) / 3;
        } else {
          m.color.copy(b.color); m.color.r *= T[0]; m.color.g *= T[1]; m.color.b *= T[2];
          if (b.emissive) { m.emissive.copy(b.emissive); m.emissive.r *= T[0]; m.emissive.g *= T[1]; m.emissive.b *= T[2]; }
        }
        m.userData.mmTinted = true;
        m.needsUpdate = true;
      }
    });
    // EXPCODES' FORK: HEADLIGHT BULBS (look.tints.bulb 'rrggbb', the record's bulb option): the headlights' lit surface (the
    // material light_head on a headlight mesh) glows in the bulb's colour and its lens (lamp_lens, a material only
    // the headlight's own glass has) takes a weak glow of it, both through the tint film where there is one.
    // Without a bulb option the lamps stay as the file has them (unlit)
    const bulb = /^[0-9a-f]{6}$/i.test(t?.bulb || '') ? t.bulb : null, film = frac(t?.lf) || [1, 1, 1];
    car.traverse(o => {
      if (!o.isMesh || !/^headlight(?!case)/.test(o.name.split('@')[1] || '')) return;
      for (const m of [].concat(o.material)) {
        const lens = matName(m) === 'lamp_lens';
        if (!m?.emissive || (!lens && matName(m) !== 'light_head')) continue;
        const b0 = m.userData.mmBulb0 || (bulb ? (m.userData.mmBulb0 = {e: m.emissive.clone(), i: m.emissiveIntensity}) : null);
        if (!b0) continue;
        if (bulb) { m.emissive.setHex(parseInt(bulb, 16)); m.emissive.r *= film[0]; m.emissive.g *= film[1]; m.emissive.b *= film[2]; m.emissiveIntensity = lens ? 0.5 : 6; }
        else { m.emissive.copy(b0.e); m.emissiveIntensity = b0.i; delete m.userData.mmBulb0; }
        m.needsUpdate = true;
      }
    });
  }
  // EXPCODES' FORK: NEON. The record's neon colours (look.tints.neon: front, side, back) as lamps on the car's own neon mount
  // points (neon_f, neon_b, neon_l, neon_r: the bones the game hangs its neon lamps on). The game draws no tube, only
  // the light: a lamp at each point lights the underside and the wheels, and the glow on the floor is drawn with the
  // stage (mmNeonPool). A car without the mount points has no neon. How long each lamp is is not in the parts file:
  // half the distance between the front and back points along the sides, three quarters of the width at the ends
  mmNeon(car, look) {
    const n = look?.tints?.neon;
    car.userData.mmNeon = null;
    if (!n) return;
    car.updateMatrixWorld(true);
    const at = name => { let b = null; car.traverse(o => { if (!b && o.name === name) b = o; }); return b ? car.worldToLocal(b.getWorldPosition(new THREE.Vector3())) : null; };
    const pl = at('neon_l'), pr = at('neon_r'), pf = at('neon_f'), pb = at('neon_b');
    const len = pf && pb ? Math.abs(pf.z - pb.z) : 3.8, wid = pl && pr ? Math.abs(pl.x - pr.x) : 1.3;
    const lamps = [];
    for (const [p, col, along, L] of [[pl, n.side, 'z', len * 0.5], [pr, n.side, 'z', len * 0.5], [pf, n.front, 'x', wid * 0.75], [pb, n.back, 'x', wid * 0.75]]) {
      if (p && /^[0-9a-f]{6}$/i.test(col || '')) lamps.push({p, col, along, L});
    }
    if (!lamps.length) return;
    const g = new THREE.Group();
    g.name = 'mm_neon';
    for (const t of lamps) {
      const li = new THREE.PointLight(new THREE.Color('#' + t.col), 0.35, 2.2, 2);
      li.position.copy(t.p);
      g.add(li);
    }
    car.add(g);
    car.userData.mmNeon = lamps;
  }
  // the neon's glow on the floor: each lamp a line of light, strongest under it, gone about a metre out
  mmNeonPool(car, lamps, y, c, size) {
    const seg = [], col = [];
    for (const t of lamps.slice(0, 4)) {
      const h = t.L / 2, a = t.p.clone(), b = t.p.clone();
      if (t.along === 'z') { a.z -= h; b.z += h; } else { a.x -= h; b.x += h; }
      car.localToWorld(a); car.localToWorld(b);
      seg.push(new THREE.Vector4(a.x, a.z, b.x, b.z)); col.push(new THREE.Color('#' + t.col));
    }
    while (seg.length < 4) { seg.push(new THREE.Vector4(0, 0, 0, 0)); col.push(new THREE.Color(0, 0, 0)); }
    const mat = new THREE.ShaderMaterial({uniforms: {uSeg: {value: seg}, uCol: {value: col}}, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: ['varying vec2 vW;', 'void main() { vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xz; gl_Position = projectionMatrix * viewMatrix * w; }'].join('\n'),
      fragmentShader: ['uniform vec4 uSeg[4];', 'uniform vec3 uCol[4];', 'varying vec2 vW;',
        'float dseg(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / max(dot(ba, ba), 0.000001), 0.0, 1.0); return length(pa - ba * h); }',
        'void main() {', '  vec3 c = vec3(0.0);',
        '  for (int i = 0; i < 4; i++) { float d = dseg(vW, uSeg[i].xy, uSeg[i].zw); float k = 0.07 / (0.07 + d * d); c += uCol[i] * (k * k * 0.9 + k * 0.25); }',
        '  gl_FragColor = vec4(c, 1.0);', '  #include <tonemapping_fragment>', '  #include <colorspace_fragment>', '}'].join('\n')});
    const m = new THREE.Mesh(new THREE.PlaneGeometry(size.x + 5, size.z + 5), mat);
    m.rotation.x = -Math.PI / 2; m.position.set(c.x, y, c.z); m.renderOrder = 2;
    return m;
  }
  // EXPCODES' FORK: RIMS AS THE GAME FITS THEM. A rim from the save (rim_<option>.glb): in the stock rim's place at the stock
  // rim's own size. The game sizes a rim to its wheel with its width and its diameter apart (one size for both made a
  // wide wheel's rim stick out of its tyre), and each rim file says how it is turned on each corner (rim_mounts).
  // The stock rim is hidden. It faces out: mirrored when its own x points to the middle of the car. The size the save
  // gives the rim (rim ratio, rim scale) is set with the wheels (mmFitWheels)
  // a car's own rim that its file turns face-in on one side (the '90 Elegy's right wheels: the brake disc stood in
  // front of the spokes): turned half round so its face points out, like the tyre beside it
  mmFaceStockRims(car, body) {
    car.updateMatrixWorld(true);
    const inv = new THREE.Matrix4().copy(body.matrixWorld).invert();
    const xOf = o => o ? new THREE.Vector3().setFromMatrixPosition(o.matrixWorld).applyMatrix4(inv).x : null;
    for (const corner of ['lf', 'rf', 'lr', 'rr', 'lm', 'rm']) {
      const r = car.getObjectByName(`wheel_${corner}_stock_rim`), other = (corner[0] === 'l' ? 'r' : 'l') + corner.slice(1);
      if (!r || r.userData.mmFaced) continue;
      const a = xOf(car.getObjectByName(`wheel_${corner}`)), b = xOf(car.getObjectByName(`wheel_${other}`));
      if (a == null || b == null || Math.abs(a - b) < 0.3) continue;
      let link = null;
      r.traverse(o => { if (!link && o.userData?.hash === '92d5b7f1' && o.userData?.bone_index === 0) link = o; });
      if (!link) continue;
      const ax = new THREE.Vector3().setFromMatrixColumn(link.matrixWorld, 0).transformDirection(inv);
      r.userData.mmFaced = true;
      if (ax.x * Math.sign(a - b) < 0) { r.rotateY(Math.PI); r.updateMatrixWorld(true); }
    }
  }
  mmFitRims(car) {
    const rims = [];
    car.traverse(o => { if (o.userData.mmRim) rims.push(o); });
    const body = car.children[0];
    if (!body) return;
    this.mmFaceStockRims(car, body);
    if (!rims.length) return;
    for (const r of rims) {
      const corner = r.userData.mmRim, stock = car.getObjectByName(`wheel_${corner}_stock_rim`);
      let mounts = null;
      r.traverse(o => { mounts ||= o.userData?.rim_mounts || null; });
      const q = mounts?.[`wheel_${corner}`];
      if (stock) { r.position.copy(stock.position); r.quaternion.copy(stock.quaternion); r.scale.copy(stock.scale); stock.visible = false; }
      if (Array.isArray(q) && q.length === 4 && q.every(Number.isFinite)) r.quaternion.fromArray(q).normalize();
      r.userData.mmSwapRim = true;
    }
    car.updateMatrixWorld(true);
    const inv = new THREE.Matrix4().copy(body.matrixWorld).invert();
    const xOf = o => o ? new THREE.Vector3().setFromMatrixPosition(o.matrixWorld).applyMatrix4(inv).x : null;
    for (const r of rims) {
      const corner = r.userData.mmRim, other = (corner[0] === 'l' ? 'r' : 'l') + corner.slice(1);
      const a = xOf(car.getObjectByName(`wheel_${corner}`)), b = xOf(car.getObjectByName(`wheel_${other}`));
      if (a == null || b == null || Math.abs(a - b) < 0.3) continue;       // a bike: one wheel on the axle
      let link = null;
      r.traverse(o => { if (!link && o.userData?.hash === '92d5b7f1' && o.userData?.bone_index === 0) link = o; });
      const ax = new THREE.Vector3().setFromMatrixColumn((link || r).matrixWorld, 0).transformDirection(inv);
      if (ax.x * Math.sign(a - b) < 0) { r.scale.x *= -1; r.updateMatrixWorld(true); }
    }
  }
  // EXPCODES' FORK: WHEELS AS THE GAME SIZES THEM. look.fx: what the save's options do to the wheels (app.js mmHqWheelFx, from
  // the game's own fitment records), each {axle, property, value, factory, abs}: tyre width and radius in metres
  // (added to the car's own, or with abs the size itself: Tyre width 1 is a tyre one metre wide), spacing and rim
  // offset out along the axle, camber (its top to the middle of the car), the rim's size as a share of the tyre's
  // (rimRatio over the factory's, rimRatioDelta added, rimScale times the stock rim). Like the game the whole wheel is
  // stretched about its own centre, rim and tyre together; a rim of another size keeps the tyre's tread where it is
  // and moves the tyre's inner edge with it. look.fit: the ride height per axle moves each axle's suspension (its
  // top node under the chassis). Then the car is set back on the ground with both axles touching it (a raked or
  // slammed stance tilts the body)
  mmFitWheels(car, look) {
    const fit = look?.fit || {}, fx = Array.isArray(look?.fx) ? look.fx : [];
    if (!fx.length && !fit.f?.rideHeight && !fit.r?.rideHeight) return;
    const body = car.children[0];
    if (!body) return;
    car.updateMatrixWorld(true);
    const V = () => new THREE.Vector3(), M = () => new THREE.Matrix4();
    const wheels = ['lf', 'rf', 'lm', 'rm', 'lr', 'rr'].map(c => ({c, w: car.getObjectByName(`wheel_${c}`)})).filter(x => x.w);
    if (!wheels.length) return;
    const inCar = p => car.worldToLocal(p.clone());
    const shown = (o, top) => { for (let p = o; p && p !== top; p = p.parent) if (!p.visible) return false; return true; };
    const isTyre = o => /tyre|tire|rubber|tread|sidewall/i.test(o.name);
    // the ground test in the stage's space (the car itself is tilted and lifted in it: some of its skinned meshes
    // hang on bones outside the body node, so tilting the body alone split them)
    const inStage = p => car.parent.worldToLocal(p.clone());
    const bottoms = () => wheels.map(({c, w}) => {
      w.updateMatrixWorld(true);
      const b = new THREE.Box3();
      w.traverse(o => { if (o.isMesh && shown(o, w) && isTyre(o)) b.expandByObject(o, true); });
      if (b.isEmpty()) b.setFromObject(w, true);
      const lo = inStage(b.min), hi = inStage(b.max);
      return {c, y: Math.min(lo.y, hi.y), z: (lo.z + hi.z) / 2};
    });
    const ground = Math.min(...bottoms().map(x => x.y));
    // move a node by an offset given in the car's space
    const shift = (o, off) => { const wp = o.getWorldPosition(V()); const tp = car.localToWorld(inCar(wp).add(off)); o.position.copy(o.parent.worldToLocal(tp)); o.updateMatrixWorld(true); };
    // ride height: each axle's suspension root once (front wheels may share one), wheels up = body down
    const moved = new Set();
    for (const {c, w} of wheels) {
      const f = fit[c[1] === 'f' ? 'f' : 'r'] || {};
      if (!f.rideHeight) continue;
      let top = w;
      while (top.parent && top.parent !== body && !/^chassis$/.test(top.parent.name)) top = top.parent;
      if (top === w || moved.has(top)) { if (top === w) shift(w, new THREE.Vector3(0, -f.rideHeight, 0)); continue; }
      moved.add(top);
      shift(top, new THREE.Vector3(0, -f.rideHeight, 0));
    }
    car.updateMatrixWorld(true);
    const inv = M().copy(body.matrixWorld).invert();              // the stage -> the model's own space
    // a change given in the model's space put on a node (its children follow)
    const put = (node, m) => {
      if (node.matrixAutoUpdate) node.updateMatrix();
      const P = M().multiplyMatrices(inv, node.parent.matrixWorld);
      node.matrix.premultiply(M().copy(P).invert().multiply(m).multiply(P));
      node.matrixAutoUpdate = false;
      node.updateMatrixWorld(true);
    };
    // the box of some meshes in a node's own frame (a wheel's x is its axle)
    const boxIn = (frame, roots, test) => {
      const fi = M().copy(frame.matrixWorld).invert(), b = new THREE.Box3(), t = new THREE.Box3();
      for (const root of roots) root.traverse(o => {
        if (!o.isMesh || !o.geometry || !shown(o, frame) || (test && !test(o))) return;
        if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
        b.union(t.copy(o.geometry.boundingBox).applyMatrix4(M().multiplyMatrices(fi, o.matrixWorld)));
      });
      return b;
    };
    for (const {c, w} of wheels) {
      const axle = c[1] === 'f' ? 'front' : 'rear', mine = fx.filter(x => x && (x.axle === 'both' || x.axle === axle) && Number.isFinite(+x.value));
      if (!mine.length) continue;
      const ws = w.getWorldScale(V());
      let tb = boxIn(w, [w], isTyre);
      if (tb.isEmpty()) tb = boxIn(w, [w]);
      if (tb.isEmpty()) continue;
      const ts = tb.getSize(V()), w0 = ts.x * Math.abs(ws.x), r0 = Math.max(ts.y, ts.z) / 2 * Math.abs(ws.y);
      if (!(w0 > 0.01 && r0 > 0.02)) continue;
      const rims = w.children.filter(o => o.visible && (o.name === `wheel_${c}_stock_rim` || o.userData.mmSwapRim));
      const rb = rims.length ? boxIn(w, rims) : new THREE.Box3();
      const rim0 = rb.isEmpty() ? 0 : Math.max(rb.max.y - rb.min.y, rb.max.z - rb.min.z) / 2 * Math.abs(ws.y);
      let width = w0, radius = r0, spacing = 0, camber = 0, rimOffset = 0, rs = 1, ratioD = 0;
      for (const x of mine) if (x.abs) { if (x.property === 'width') width = +x.value; else if (x.property === 'radius') radius = +x.value; }
      for (const x of mine) {
        const v = +x.value, d = v - (+x.factory || 0);
        switch (x.property) {
          case 'width': if (!x.abs) width += d; break;
          case 'radius': if (!x.abs) radius += d; break;
          case 'spacing': spacing += d; break;
          case 'camber': camber += d; break;
          case 'rimOffset': rimOffset += d; break;
          case 'rimRatioDelta': ratioD += d; break;
          case 'rimRatio': if (rim0) rs *= v / (+x.factory || rim0 / r0); break;
          case 'rimScale': rs *= v; break;
        }
      }
      width = Math.max(0.01, width); radius = Math.max(0.02, radius);
      if (!rim0) rs = 1;
      else { rs += ratioD * r0 / rim0; if (rs !== 1) rs = Math.max(0.01, Math.min(rs, 0.98 * r0 / rim0)); }
      const pos = V().setFromMatrixPosition(w.matrixWorld).applyMatrix4(inv), side = Math.abs(pos.x) < 0.02 ? 0 : Math.sign(pos.x);
      const T = (x, y, z) => M().makeTranslation(x, y, z);
      if (rs !== 1 || rimOffset) {
        const m = T(side * rimOffset, 0, 0).multiply(T(pos.x, pos.y, pos.z)).multiply(M().makeScale(1, rs, rs)).multiply(T(-pos.x, -pos.y, -pos.z));
        for (const r of rims) put(r, m);
      }
      // the tyre follows a rim of another size: its inner edge with the rim, its tread where it was
      if (rs !== 1 && rim0 > 0 && rim0 < r0) {
        const edge = Math.max(rim0 + 0.85 * (r0 - rim0), Math.min(r0, rim0 * rs) + 0.0001), p = V();
        w.traverse(o => {
          if (!o.isMesh || o.isSkinnedMesh || !isTyre(o) || !shown(o, w) || !o.geometry?.attributes?.position) return;
          const g = o.geometry = o.geometry.clone(), at = g.attributes.position;
          const to = M().multiplyMatrices(inv, o.matrixWorld), from = M().copy(to).invert();
          for (let i = 0; i < at.count; i++) {
            p.fromBufferAttribute(at, i).applyMatrix4(to);
            const y = p.y - pos.y, z = p.z - pos.z, r = Math.hypot(y, z);
            const t = Math.min(1, Math.max(0, (edge - r) / (edge - rim0)));
            const k = r <= rim0 ? rs : 1 + rim0 * (rs - 1) * t / Math.max(r, 1e-8);
            if (k === 1) continue;
            p.y = pos.y + y * k; p.z = pos.z + z * k;
            p.applyMatrix4(from);
            at.setXYZ(i, p.x, p.y, p.z);
          }
          at.needsUpdate = true;
          g.computeBoundingBox(); g.computeBoundingSphere();
        });
      }
      if (width !== w0 || radius !== r0 || spacing || camber) {
        put(w, T(side * spacing, 0, 0).multiply(T(pos.x, pos.y, pos.z)).multiply(M().makeRotationZ(side * camber))
          .multiply(M().makeScale(width / w0, radius / r0, radius / r0)).multiply(T(-pos.x, -pos.y, -pos.z)));
        // EXPCODES' FORK: the wheel spacer beside the wheel (spacer_wheel_<corner>) goes out with it, as long as the spacing, so
        // the wheel doesn't float off the hub (a wide body kit's +8 cm)
        const sp = spacing ? car.getObjectByName(`spacer_wheel_${c}`) : null;
        if (sp) { let under = false; for (let q = sp.parent; q; q = q.parent) if (q === w) { under = true; break; } if (!under) put(sp, T(side * spacing, 0, 0)); }
      }
      w.updateMatrixWorld(true);
    }
    // back on the ground: both axles touching it
    const bt = bottoms(), fr = bt.filter(x => x.c[1] === 'f'), rr = bt.filter(x => x.c[1] !== 'f');
    if (fr.length && rr.length) {
      const yf = Math.min(...fr.map(x => x.y)), yr = Math.min(...rr.map(x => x.y));
      const zf = fr.reduce((a, x) => a + x.z, 0) / fr.length, zr = rr.reduce((a, x) => a + x.z, 0) / rr.length;
      if (Math.abs(zf - zr) > 0.1) {
        const slope = (yf - yr) / (zf - zr);            // the tilt that makes both bottoms level
        car.rotation.x += Math.atan(slope);
        car.updateMatrixWorld(true);
      }
    }
    const now = Math.min(...bottoms().map(x => x.y));
    car.position.y += ground - now;
    car.updateMatrixWorld(true);
  }
  // EXPCODES' FORK: PART MERGE (garage3d.js mergeAssembly). Files marked fit come from another car's model, in that car's
  // space: wheels onto this car's wheel spots by corner (read from its own wheel files, kept hidden as 'ref'), other
  // parts moved, at their own size, to the same place relative to the body, liveries stretched to the body
  async fitForeign(files, objs, signal) {
    if (!files.some(f => f.fit || f.ref)) return;
    const V = () => new THREE.Vector3(), box = o => { o.updateMatrixWorld(true); return new THREE.Box3().setFromObject(o, true); };
    const tb = new THREE.Box3();
    objs.forEach((o, i) => { if (files[i].role === 'body' && !files[i].fit) tb.union(box(o)); });
    const corner = n => (/@wheel_([lr][fmr])/.exec(n || '') || [])[1];
    const tw = {};
    objs.forEach((o, i) => { if (files[i].role === 'wheel' && !files[i].fit) { o.updateMatrixWorld(true); o.traverse(m => { const c = m.isMesh && corner(m.name); if (c && !tw[c]) tw[c] = new THREE.Box3().setFromObject(m, true).getCenter(V()); }); } });
    const boxes = new Map(), shift = new Map();
    for (const f of files) {
      if (!f.fit?.body?.length || boxes.has(f.fit.key) || f.fit.kind === 'wheel') continue;
      const b = new THREE.Box3();
      const bk = f.fit.body.map(x => x?.url || '').join('|');
      if (boxCache.has(bk)) { boxes.set(f.fit.key, boxCache.get(bk).clone()); continue; }
      for (const src of f.fit.body) { const o = await this.openKept(src, {signal}); b.union(box(o)); disposeTree(o); }
      boxCache.set(bk, b.clone());
      boxes.set(f.fit.key, b);
    }
    // the car's own tyres' lowest point (the ground), to lift the car onto bigger tyres from another car
    let ground = Infinity, low = Infinity;
    objs.forEach((o, i) => { if (files[i].role === 'wheel' && !files[i].fit) ground = Math.min(ground, box(o).min.y); });
    objs.forEach((o, i) => {
      const f = files[i];
      if (f.ref) { o.visible = false; o.userData.sgRef = true; return; }
      if (!f.fit) return;
      if (f.fit.kind === 'wheel') {
        if (!Object.keys(tw).length) return;
        o.updateMatrixWorld(true);
        o.traverse(m => {
          const c = m.isMesh && corner(m.name), to = c && (tw[c] || tw[c[0] + (c[1] === 'm' ? 'r' : c[1])]);
          if (!to) return;
          const at = new THREE.Box3().setFromObject(m, true).getCenter(V());
          const wp = m.getWorldPosition(V()).add(to.clone().sub(at));
          m.position.copy(m.parent.worldToLocal(wp)); m.updateMatrixWorld(true);
        });
        low = Math.min(low, box(o).min.y);
        return;
      }
      const db = boxes.get(f.fit.key);
      if (!db || db.isEmpty() || tb.isEmpty()) return;
      const ds = db.getSize(V()), ts = tb.getSize(V());
      if (f.fit.kind === 'scale') {
        const k = new THREE.Vector3(ts.x / (ds.x || 1), ts.y / (ds.y || 1), ts.z / (ds.z || 1));
        o.scale.multiply(k); o.position.copy(tb.min.clone().sub(db.min.clone().multiply(k)));
        return;
      }
      // EXPCODES' FORK: a part with bones is placed by them, as the game does it (fitForeign above): no moving by the two
      // bodies' sizes, which put it where the game doesn't. Only a piece without any bone is still moved that way
      let boned = false;
      o.traverse(x => { if (x.isBone) boned = true; });
      if (boned) return;
      // the pieces of one merge (a light bar of several pieces) move together: one shift from their joint box
      let sh = shift.get(f.fit.group);
      if (!sh) {
        const gb = new THREE.Box3();
        objs.forEach((x, j) => { if (files[j].fit?.group === f.fit.group && files[j].fit.kind === 'part') gb.union(box(x)); });
        const c = gb.getCenter(V());
        const to = tb.min.clone().add(c.clone().sub(db.min).divide(new THREE.Vector3(ds.x || 1, ds.y || 1, ds.z || 1)).multiply(ts));
        sh = to.sub(c); shift.set(f.fit.group, sh);
      }
      o.position.add(sh);
    });
    // bigger tyres than the car's own (a monster truck's on a Comet): the whole car goes up until they touch the ground
    if (Number.isFinite(ground) && Number.isFinite(low) && ground - low > 0.02) for (const o of objs) o.position.y += ground - low;
  }
  // a car fills more of a wide stage than a garment does: frame on its box, not its bounding sphere
  frame() {
    super.frame();
    const box = new THREE.Box3().setFromObject(this.root, true);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3()), fov = THREE.MathUtils.degToRad(this.camera.fov);
    const need = Math.max(size.y * 0.5 / Math.tan(fov / 2), Math.max(size.x, size.z) * 0.5 / Math.tan(Math.atan(Math.tan(fov / 2) * this.camera.aspect))) * 1.12;
    const off = this.camera.position.clone().sub(this.controls.target).setLength(Math.max(need, size.length() * 0.5));
    this.camera.position.copy(this.controls.target).add(off);
    this.controls.update();
    this.home = {target: this.controls.target.clone(), position: this.camera.position.clone()};
    this.render();
  }
  // a single-file vehicle (GTA VI Explorer's) gets the same treatment; show() is for vehicles here
  async show(src, o) { return this.loadVehicle(src, o); }
  async loadVehicle(src, o) { const r = await super.loadVehicle(src, o); this.dress(this.vehicle.root); this.filter(this.vehicle.root); this.stage(); this.findSirens(); this.tick(); return r; }

  // the showroom materials (see WHAT THE EXPORT'S FILES NEED above): every mesh its own materials; clear-coated paint
  // on the body's primary paint shader, see-through glass, polished chrome, matte tyres, decals drawn over the paint
  dress(root) {
    const count = {};
    root.traverse(o => {
      if (!o.isMesh) return;
      let role = ''; for (let p = o; p && !role; p = p.parent) role = p.userData.sgRole || '';
      if (role === 'body') for (const m of [].concat(o.material)) if (matName(m).endsWith('#paint')) count[shaderOf(matName(m))] = (count[shaderOf(matName(m))] || 0) + 1;
    });
    const top = Math.max(0, ...Object.values(count)), primary = new Set(Object.keys(count).filter(k => count[k] === top));
    for (const o of meshesOf(root)) {
      let role = ''; for (let p = o; p && !role; p = p.parent) role = p.userData.sgRole || '';
      rgbOnly(o.geometry);
      const glassy = GLASS.test(o.name);
      const swap = m => {
        if (!m || !m.isMeshStandardMaterial) return m;
        const n = matName(m), cut = m.alphaTest > 0 && !m.transparent;
        if (n.endsWith('#paint') && role !== 'decal' && (!primary.size || primary.has(shaderOf(n)) || !shaderOf(n))) {
          const p = new THREE.MeshPhysicalMaterial();
          THREE.MeshStandardMaterial.prototype.copy.call(p, m);
          // the colour coat keeps its depth under the lacquer: its own white sheen turned down (a dark red came out salmon),
          // the sharp reflections are the clear coat's (from expcodes' fork)
          Object.assign(p, {metalness: 0.35, roughness: 0.42, specularIntensity: 0.3, clearcoat: 1, clearcoatRoughness: 0.035, envMapIntensity: 1, side: THREE.FrontSide});
          // a paint material's picture that is a colour strip (16 x 256: the game's trim palette, which the export
          // also binds to the paint) made a car's paint near-black on the panels whose UVs fall in its dark rows
          // (the Comet S2): the paint is the configuration's colour on its own, as GTA VI Explorer shows it
          const im = p.map?.image;
          if (im && Math.min(im.width || 0, im.height || 0) <= 32 && Math.max(im.width || 0, im.height || 0) >= 128) p.map = null;
          p.userData.sgPaint = true;
          m.dispose();
          return p;
        }
        const c = m.clone();
        c.side = cut ? THREE.DoubleSide : THREE.FrontSide;
        if (role === 'decal') {
          Object.assign(c, {transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4, side: THREE.FrontSide});
          if (c.isMeshPhysicalMaterial || 'clearcoat' in c) Object.assign(c, {clearcoat: 1, clearcoatRoughness: 0.03});
        } else if ((m.transparent && !LAMP.test(n)) || glassy) {
          // glass: see-through and glossy, tinted a little where the file gives it no picture
          Object.assign(c, {transparent: true, opacity: Math.min(c.opacity, 0.35), roughness: 0.02, metalness: 0, envMapIntensity: 1.2, depthWrite: false});
          if (!c.map) c.color.set(0x20262c);
          c.userData.sgGlass = {opacity: c.opacity, colour: c.color.clone()};
          // see-through glass lost its reflections with its opacity (the windscreen looked like a hole): what it reflects
          // stays as bright as it would on solid glass, as on the cars in the game (from expcodes' fork)
          const before = c.onBeforeCompile, key0 = c.customProgramCacheKey?.bind(c);
          c.onBeforeCompile = (sh, r) => {
            before?.call(c, sh, r);
            sh.fragmentShader = sh.fragmentShader.replace('#include <opaque_fragment>',
              'diffuseColor.a = clamp(max(diffuseColor.a, dot(reflectedLight.directSpecular + reflectedLight.indirectSpecular, vec3(0.3333)) * 1.8), 0.0, 1.0);\n#include <opaque_fragment>');
          };
          c.customProgramCacheKey = () => (key0 ? key0() : '') + '|sg-glass';
        } else if (m.transparent) {
          Object.assign(c, {opacity: Math.min(c.opacity, 0.7), roughness: 0.05, depthWrite: false});      // lamp lenses
        } else if (c.metalness >= 0.75) {
          Object.assign(c, {metalness: 1, roughness: Math.min(c.roughness, 0.15), envMapIntensity: 1.1});   // chrome
        } else if (role === 'wheel' && c.roughness >= 0.7) {
          Object.assign(c, {metalness: 0, roughness: 0.92, envMapIntensity: 0.4});                           // tyre rubber
        } else c.envMapIntensity = 0.9;
        m.dispose();
        return c;
      };
      o.material = Array.isArray(o.material) ? o.material.map(swap) : swap(o.material);
      for (const m of [].concat(o.material)) if (m.color) m.userData.sgBase = m.color.clone();
      o.userData.sgOwn = true;
      o.castShadow = role !== 'decal';
      o.receiveShadow = false;
      if (role === 'decal') o.renderOrder = 2;
    }
  }

  // the floor: a contact shadow always; on the high-detail setting a dark floor that takes the shadow
  stage() {
    for (const c of [...this.floor.children]) { this.floor.remove(c); if (c !== this.mirror) { c.geometry?.dispose(); c.material?.dispose(); } }
    this.mirror = null;
    const car = this.vehicle?.root;
    if (!car) { this.render(); return; }
    car.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(car, true);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3()), y = box.min.y;
    const blob = new THREE.Mesh(new THREE.PlaneGeometry(size.x * 1.5, size.z * 1.25),
      new THREE.MeshBasicMaterial({map: this.shadowTex, transparent: true, depthWrite: false, toneMapped: false}));
    blob.rotation.x = -Math.PI / 2; blob.position.set(c.x, y + 0.004, c.z); blob.renderOrder = 1;
    this.floor.add(blob);
    if (car.userData.mmNeon?.length) this.floor.add(this.mmNeonPool(car, car.userData.mmNeon, y + 0.003, c, size));   // EXPCODES' FORK: neon
    if (this.key) {
      // the key light high and to the front left, wide enough not to throw hard edges
      this.key.position.set(c.x + size.z * 0.5, y + size.z * 1.8, c.z + size.z * 0.8);
      this.key.target.position.copy(c);
      this.key.target.updateMatrixWorld();
    }
    if (this.quality === 'hd') {
      const r = Math.max(size.x, size.z) * 1.5;
      // no mirror image: the car's pieces are skinned, and a clone(true) of a skinned mesh keeps the original's bones, so
      // a flipped copy came out as wheels, suspension and panels scattered under the car (the owner's 5 Dec screenshots)
      // the floor is unlit (a spotlit disc under a key light looks like a stage, not a studio), the shadow a layer of its own
      const floor = new THREE.Mesh(new THREE.CircleGeometry(r, 64), new THREE.MeshBasicMaterial({color: 0x101116, transparent: true,
        opacity: 0.9, alphaMap: this.fadeTex, depthWrite: false}));
      floor.rotation.x = -Math.PI / 2; floor.position.set(c.x, y, c.z);
      floor.userData.sgDisc = true; floor.visible = !this.bd?.on;
      this.floor.add(floor);
      const shade = new THREE.Mesh(new THREE.CircleGeometry(r, 64), new THREE.ShadowMaterial({opacity: 0.45, depthWrite: false}));
      shade.rotation.x = -Math.PI / 2; shade.position.set(c.x, y + 0.002, c.z); shade.receiveShadow = true; shade.renderOrder = 1;
      this.floor.add(shade);
      if (this.key) {
        const s = this.key.shadow.camera, e = Math.max(size.x, size.z) * 0.9;
        Object.assign(s, {left: -e, right: e, top: e, bottom: -e, near: 0.1, far: size.z * 6});
        s.updateProjectionMatrix();
      }
    }
    this.bdSchedule();
    this.render();
  }

  // light bar lamps: the meshes of the files marked siren (the parts only this police or emergency configuration has)
  // that are lamps (see-through, emissive or named so), and any mesh or material named siren or light bar. Each takes
  // red or blue by its side of the car.
  findSirens() {
    const car = this.vehicle?.root, S = this.sirens;
    for (const l of S.lights) { l.parent?.remove(l); l.dispose?.(); }
    S.meshes = []; S.lights = [];
    if (!car) return;
    car.updateMatrixWorld(true);
    const cbox = new THREE.Box3().setFromObject(car, true), cx = cbox.getCenter(new THREE.Vector3()).x;
    car.traverse(o => {
      if (!o.isMesh || !o.visible) return;
      let fileSiren = false;
      for (let p = o; p && p !== car; p = p.parent) if (p.userData.sgSiren) fileSiren = true;
      const mats = [].concat(o.material);
      const lamp = mats.some(m => m.transparent || (m.emissive && m.emissive.getHex() !== 0) || SIREN.test(matName(m))) || SIREN.test(o.name);
      if (!(fileSiren && lamp) && !SIREN.test(o.name) && !mats.some(m => SIREN.test(matName(m)))) return;
      const b = new THREE.Box3().setFromObject(o, true), x = b.getCenter(new THREE.Vector3()).x;
      for (const m of mats) if (m.emissive) m.userData.sgEmissive = {c: m.emissive.clone(), i: m.emissiveIntensity};
      S.meshes.push({o, side: x < cx ? 0 : 1});
    });
    if (S.meshes.length) {
      const top = cbox.max.y + 0.15, c = cbox.getCenter(new THREE.Vector3()), w = (cbox.max.x - cbox.min.x) * 0.3;
      for (const [col, dx] of [[0xff2020, -w], [0x2050ff, w]]) {
        const l = new THREE.PointLight(col, 0, (cbox.max.z - cbox.min.z) * 1.4, 2);
        l.position.set(c.x + dx, top, c.z);
        this.root.add(l); S.lights.push(l);
      }
    }
    if (S.on) this.setSirens(true);
  }
  get hasSirens() { return this.sirens.meshes.length > 0; }
  setSirens(on) {
    const S = this.sirens;
    S.on = !!on && S.meshes.length > 0;
    S.t0 = performance.now();
    this.lightUp(S.on ? 0 : -1);
    if (!S.on) this.setSirenAudio('off');
    this.tick();
    return S.on;
  }
  setSirenPattern(pattern) {
    const ok = ['patrol', 'amber', 'steady'];
    this.sirens.pattern = ok.includes(pattern) ? pattern : 'patrol';
    this.sirens.t0 = performance.now();
    if (this.sirens.on) { this.lightUp(0); this.tick(); }
    return this.sirens.pattern;
  }
  setSirenAudio(mode) {
    const S = this.sirens;
    const ok = ['off', 'wail', 'yelp'];
    const m = ok.includes(mode) && S.on ? mode : 'off';
    if (S.osc) { try { S.osc.stop(); S.osc.disconnect(); } catch {} S.osc = null; }
    if (S.lfo) { try { S.lfo.stop(); S.lfo.disconnect(); } catch {} S.lfo = null; }
    if (S.gain) { try { S.gain.disconnect(); } catch {} S.gain = null; }
    S.audio = m;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (m === 'off' || !AC) { S.audio = 'off'; return 'off'; }
    try {
      if (!S.ac) S.ac = new AC();
      if (S.ac.state === 'suspended') S.ac.resume().catch(() => {});
      const osc = S.ac.createOscillator(), lfo = S.ac.createOscillator(), lfoGain = S.ac.createGain();
      const filter = S.ac.createBiquadFilter(), gain = S.ac.createGain();
      osc.type = 'sawtooth';
      filter.type = 'bandpass'; filter.frequency.value = 1150; filter.Q.value = 1.6;
      const cfg = m === 'wail' ? {base: 950, span: 380, rate: 0.28, wave: 'sine'} : {base: 1050, span: 420, rate: 2.6, wave: 'sine'};
      osc.frequency.value = cfg.base;
      lfo.type = cfg.wave; lfo.frequency.value = cfg.rate; lfoGain.gain.value = cfg.span;
      gain.gain.value = 0.045;
      lfo.connect(lfoGain); lfoGain.connect(osc.frequency);
      osc.connect(filter); filter.connect(gain); gain.connect(S.ac.destination);
      osc.start(); lfo.start();
      S.osc = osc; S.lfo = lfo; S.gain = gain;
    } catch { S.audio = 'off'; }
    return S.audio;
  }
  // phase -1: off (the lamps as the file has them); otherwise the left side lit in even phases, the right in odd ones
  // (red and blue, or both amber), both steady with reduced motion or the 'steady' pattern
  lightUp(phase) {
    const S = this.sirens, pat = S.pattern || 'patrol', steady = REDUCED() || pat === 'steady';
    const colors = pat === 'amber' ? [0xff9800, 0xffd166] : [0xff2020, 0x2050ff];
    for (const {o, side} of S.meshes) for (const m of [].concat(o.material)) {
      if (!m.emissive) continue;
      if (phase === -1) { const e = m.userData.sgEmissive; if (e) { m.emissive.copy(e.c); m.emissiveIntensity = e.i; } continue; }
      const lit = steady || (phase % 2) === side;
      m.emissive.set(colors[side]);
      m.emissiveIntensity = lit ? 6 : 0.15;
    }
    S.lights.forEach((l, i) => {
      if (phase < 0) { l.intensity = 0; return; }
      l.color.set(colors[i]);
      l.intensity = (steady || (phase % 2) === i) ? 4 : 0;
    });
  }
  setSpin(on, byUser = false) {
    this.spin = !!on;
    this.controls.autoRotate = this.spin;
    if (byUser) this.host.dispatchEvent(new CustomEvent('sg-spin', {detail: this.spin}));
    this.tick();
  }
  // the frame loop runs only while something moves (the turntable, flashing lamps) and the page is visible
  tick() {
    const moving = this.renderer && !this.lost && (this.spin || (this.sirens.on && !REDUCED() && this.sirens.pattern !== 'steady')) && document.visibilityState !== 'hidden';
    this.controls.autoRotate = !!this.spin;
    if (!moving) { if (this.raf) cancelAnimationFrame(this.raf); this.raf = 0; this.render(); return; }
    if (this.raf) return;
    const step = () => {
      this.raf = 0;
      if (!this.renderer) return;
      // each side lit for 320 ms, then the other: about 1.6 flashes a second a side, under WCAG 2.3.1's three
      if (this.sirens.on && !REDUCED()) this.lightUp(Math.floor((performance.now() - this.sirens.t0) / 160) % 4 < 2 ? 0 : 1);
      // one draw a frame (GitHub #299): a turn of the turntable draws through the controls' 'change' listener, so the
      // frame is drawn here only when it didn't (the light bars flashing on a car standing still)
      const drawn = this.frameInfo.frames;
      this.controls.update();
      if (this.frameInfo.frames === drawn) this.render();
      if ((this.spin || (this.sirens.on && !REDUCED() && this.sirens.pattern !== 'steady')) && document.visibilityState !== 'hidden') this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }
  // window tint, shown only (the game's five: stock, light smoke, dark smoke, limo, pure black): the glass dress() marked
  // EXPCODES' FORK: only the parts from other cars on show (the car's own body, wheels and parts hidden), and the part under
  // a click: {mm: {from, kit|slot, w}} for a part from another car, {own: true} for the car's own, else null
  mmSolo(on) {
    const car = this.vehicle?.root;
    this.mmSoloOn = !!on;
    if (!car) return;
    // the high-quality car: merged parts hang inside the body, so its own meshes are hidden one by one
    let hq = false;
    car.traverse(o => { if (o.userData.mmHq) hq = true; });
    if (hq || car.children.some(o => o.userData.mmSoloHq)) {
      car.traverse(o => {
        if (!o.isMesh || this.mmHqOf(o)) return;
        if (on && o.userData.mmVis === undefined) { o.userData.mmVis = o.visible; o.userData.mmSoloHq = true; }
        if (o.userData.mmVis !== undefined) { o.visible = on ? false : o.userData.mmVis; if (!on) delete o.userData.mmVis; }
      });
      this.render();
      return;
    }
    for (const o of car.children) {
      if (o.userData.sgForeign) continue;
      if (o.userData.mmVis === undefined) o.userData.mmVis = o.visible;
      o.visible = on ? false : o.userData.mmVis;
    }
    this.render();
  }
  mmHqOf(o) { for (let p = o; p; p = p.parent) if (p.userData?.mmHq) return p; return null; }
  mmPick(x, y) {
    const raw = this.mmTop(x, y, true), piece = raw && this.mmHqOf(raw);
    if (piece) return {hq: piece.userData.mmHq};
    const o = this.mmTop(x, y);
    if (!o) return null;
    if (o.userData.sgForeign) return {mm: o.userData.mm};
    return {own: true};
  }
  // EXPCODES' FORK: HOVER. The part from another car under the pointer glows yellow; the car's own parts do not
  mmHover(x, y) {
    const raw = x == null ? null : this.mmTop(x, y, true), piece = raw && this.mmHqOf(raw);
    let o = piece || (x == null ? null : this.mmTop(x, y));
    if (o && !piece && !o.userData.sgForeign) o = null;
    if (o === this.mmHov) return;
    const off = this.mmHov;
    if (off) off.traverse(m => { for (const mt of [].concat(m.material || [])) if (mt.userData.mmE) { mt.emissive.copy(mt.userData.mmE); mt.emissiveIntensity = mt.userData.mmI; delete mt.userData.mmE; } });
    this.mmHov = o;
    if (o) o.traverse(m => { if (!m.isMesh) return; for (const mt of [].concat(m.material || [])) if (mt.emissive && !mt.userData.mmE) { mt.userData.mmE = mt.emissive.clone(); mt.userData.mmI = mt.emissiveIntensity; mt.emissive.set(0xffc400); mt.emissiveIntensity = 0.85; } });
    this.render();
  }
  mmTop(x, y, raw) {
    const car = this.vehicle?.root;
    if (!car) return null;
    const r = this.renderer.domElement.getBoundingClientRect();
    if (!r.width || !r.height) return null;
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1), this.camera);
    // EXPCODES' FORK: FAST PICK. Only shown meshes, nearest box first, and stop once a box lies behind the best hit (a whole
    // car of triangles was tested before, which took seconds)
    const shown = o => { for (let p = o; p; p = p.parent) if (!p.visible) return false; return true; };
    car.updateMatrixWorld(true);
    const cand = [], bx = new THREE.Box3(), at = new THREE.Vector3();
    car.traverse(o => {
      if (!o.isMesh || !o.geometry) return;
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      bx.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld);
      const p = ray.ray.intersectBox(bx, at);
      if (p) cand.push({o, d: p.distanceTo(ray.ray.origin)});
    });
    cand.sort((a, b) => a.d - b.d);
    let best = null;
    for (const c of cand) {
      if (best && c.d > best.distance) break;
      if (!shown(c.o)) continue;
      const h = ray.intersectObject(c.o, false)[0];
      if (h && (!best || h.distance < best.distance)) best = h;
    }
    if (!best) return null;
    let o = best.object;
    if (raw) return o;
    while (o && o.parent !== car) o = o.parent;
    return o || null;
  }
  setWindowTint(level = 0, draw = true) {
    if (!this.vehicle) return;
    const k = [0, 0.3, 0.55, 0.75, 0.9][Math.max(0, Math.min(4, level | 0))];
    this.vehicle.root.traverse(o => {
      if (!o.isMesh) return;
      for (const m of [].concat(o.material)) {
        const g = m.userData.sgGlass;
        if (!g || m.userData.mmTinted) continue;         // EXPCODES' FORK: a tint of the save (mmTints) stays
        m.opacity = g.opacity + (0.97 - g.opacity) * k;
        m.color.copy(g.colour).lerp(new THREE.Color(0x050608), k);
      }
    });
    if (draw) this.render();
  }
  // the body paint: the materials dress() marked as the primary paint ('#rrggbb' sRGB, null for the file's own)
  setPaint(rgb, draw = true) {
    if (!this.vehicle) return false;
    if (this.mmLookState && this.mmLookRoot === this.vehicle.root) {   // EXPCODES' FORK: an HQ car's paint is part of its look (mmApplyLook)
      const L = this.mmLookState, c0 = colourOf(rgb);
      L.colours['7ed76b9f'] = c0 ? c0.getHexString(THREE.SRGBColorSpace) : L.factoryP || L.colours['7ed76b9f'];
      this.mmApplyLook(L, draw);
      this.vehicle.colour = rgb ?? null;
      return true;
    }
    const c = colourOf(rgb);
    let n = 0;
    this.vehicle.root.traverse(o => {
      if (!o.isMesh) return;
      for (const m of [].concat(o.material)) if (m.userData.sgPaint) { m.color.copy(c || m.userData.sgBase || new THREE.Color(1, 1, 1)); n++; }
    });
    this.vehicle.colour = rgb ?? null;
    if (draw) this.render();
    return n > 0;
  }
  clear() {
    if (this.sirens) this.setSirenAudio('off');
    if (this.mirror) { this.floor.remove(this.mirror); this.mirror = null; }
    for (const l of this.sirens?.lights || []) l.parent?.remove(l);
    if (this.sirens) { this.sirens.meshes = []; this.sirens.lights = []; }
    super.clear();
  }
  dispose() {
    this.setSirenAudio('off');
    if (this.sirens?.ac) { this.sirens.ac.close().catch(() => {}); this.sirens.ac = null; }
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    document.removeEventListener('visibilitychange', this.vis);
    this.clear();
    for (const c of [...this.floor.children]) { this.floor.remove(c); c.geometry?.dispose(); c.material?.dispose(); }
    this.shadowTex?.dispose(); this.fadeTex?.dispose();
    for (const t of this.mmPrTex?.values() || []) t?.dispose();   // EXPCODES' FORK: the print pictures (mmPrTexOf)
    super.dispose();
  }
}

// EXPCODES' FORK: PART THUMBNAILS. One small hidden renderer draws a still picture of a part (its pieces, from the same
// cached files the Showroom loads) for the Mod shop's part tiles, one at a time; a wheel file shows its front left wheel
export class Thumbs {
  constructor(size = 96) {
    this.cache = new Map(); this.chain = Promise.resolve();
    const r = this.renderer = new THREE.WebGLRenderer({antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: 'low-power'});
    r.setPixelRatio(1); r.setSize(size, size, false);
    r.outputColorSpace = THREE.SRGBColorSpace; r.toneMapping = THREE.ACESFilmicToneMapping;
    this.scene = new THREE.Scene();
    const pm = new THREE.PMREMGenerator(r), room = new RoomEnvironment();
    this.scene.environment = pm.fromScene(room, 0.04).texture;
    room.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); }); pm.dispose();
    const k = new THREE.DirectionalLight(0xffffff, 2); k.position.set(2, 4, -3);
    this.scene.add(k, new THREE.AmbientLight(0xffffff, 0.5));
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.001, 100);
    const manager = new THREE.LoadingManager();
    manager.setURLModifier(u => (/^(blob|data):/.test(u) ? u : 'data:,'));
    this.loader = new GLTFLoader(manager);
    this.loader.setMeshoptDecoder(MeshoptDecoder);
    this.loader.register(parser => { parser.textureLoader = new THREE.TextureLoader(parser.options.manager); return {name: 'sg_img'}; });
  }
  // a picture (data: URL) of the files' pieces together, or null; the same key is drawn once
  shot(key, srcs) {
    if (this.cache.has(key)) return this.cache.get(key);
    const p = this.chain = this.chain.then(() => this.draw(srcs)).catch(() => null);
    this.cache.set(key, p);
    return p;
  }
  async draw(srcs) {
    const g = new THREE.Group();
    try {
      for (const s of srcs) {
        const buf = await fetchModel(s);
        checkGlb(buf, {meshopt: !!s.meshopt});
        const gl = await new Promise((res, rej) => this.loader.parse(buf, '', res, rej));
        g.add(gl.scene);
      }
      let wheel = false;
      g.traverse(o => { if (o.isMesh && /@wheel_/.test(o.name)) wheel = true; });
      if (wheel) g.traverse(o => { if (o.isMesh && /@wheel_/.test(o.name) && !/@wheel_lf/.test(o.name)) o.visible = false; });
      g.traverse(o => { if (o.isMesh) for (const m of [].concat(o.material)) if (/#paint$/.test(m?.name || '') && m.color) m.color.set('#9aa3ad'); });
      g.updateMatrixWorld(true);
      const box = new THREE.Box3();
      g.traverse(o => { if (o.isMesh && o.visible) box.expandByObject(o, true); });
      if (box.isEmpty()) return null;
      const c = box.getCenter(new THREE.Vector3()), rad = Math.max(box.getSize(new THREE.Vector3()).length() / 2, 0.02);
      const dir = new THREE.Vector3(wheel ? -1 : -0.75, 0.45, wheel ? -0.15 : -1).normalize();
      this.camera.near = rad / 50; this.camera.far = rad * 50; this.camera.updateProjectionMatrix();
      this.camera.position.copy(c).addScaledVector(dir, rad / Math.sin(THREE.MathUtils.degToRad(15)) * 1.05);
      this.camera.lookAt(c);
      this.scene.add(g);
      this.renderer.render(this.scene, this.camera);
      return this.renderer.domElement.toDataURL('image/png');
    } finally { this.scene.remove(g); disposeTree(g); }
  }
}
