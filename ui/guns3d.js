// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The guns in 3D (1.57.0): what to load for a gun of the Save Garage 3D assets with the parts fitted to it, read from
// the "weapons" section of their manifest.json (format "save-garage-weapons/1", made by the web3d export from the
// game's own weapon family files). No three.js here: app.js reads the section with readWeapons() and hands build()'s
// answer to the Viewer (viewer3d.js setPieces), which loads the files.
//
// Only Save Garage 1.57.0 and later read the section: older pages read the manifest keys they know and never look at
// this one, so they have no 3D button for guns.
//
// THE FORMAT:
//   models: {key: {model, model_hash, pieces, slots}}   one per weapon family (key: the w_* model name)
//     pieces: {piece: {file, bytes, hd: {file, bytes}}}   piece: 8 hex digits (the part's model hash, joaat of its w_*
//            name). Every file is in the weapon's own space: a build is its pieces loaded together, nothing moved
//     slots: {slot: {default: [piece], mods: {mod: [piece, ...]}}}   the game's slots of the weapon; mod: the weapon
//            mod's item id (what the save and the Wardrobe and gear list hold), its pieces in that slot (a mod can be
//            in two slots); default: the piece shown while no mod of the slot is fitted (none for an attachment slot)
//   guns: {spec: {model, kit, factory: [mod], pieces?}}   per weapon id its family and its standard kit's mods; pieces:
//            the gun's own files of pieces that hang on a barrel or receiver its kit changes (the model's otherwise)
// ONE PART PER SLOT, as the game fits them: build() takes the factory mods, then the mods fitted in the save, then the
// parts picked on the page, a later one replacing an earlier one of the same slot. Camos and finishes are not models:
// the game draws them with its layered materials, so every part shows its factory finish.

export const HEX = /^[0-9a-f]{8}$/;
const FILE = /^(?!.*\.\.)(?:hd\/)?weapons\/[0-9a-f]{8}\/(?:[0-9a-f]{8}\/)?(?:p_)?[0-9a-f]{8}\.glb$/;
const MKEY = /^w_[a-z0-9_]{1,40}(?:@c[0-9a-f]{1,8})?$/;
const MAX_MODELS = 120, MAX_GUNS = 200, MAX_PIECES = 200, MAX_SLOTS = 60, MAX_MODS = 80;

// a file of the section as a model source under the assets address, or null: no other address is ever made
export function srcOf(x, base) {
  if (!x || typeof x.file !== 'string' || !FILE.test(x.file)) return null;
  const url = new URL(x.file, base).href;
  if (!url.startsWith(base)) return null;
  const n = Number(x.bytes);
  return {url, size: Number.isFinite(n) && n > 0 ? n : 0, meshopt: true};
}
const hexes = (a, max) => (Array.isArray(a) ? a : []).filter(k => typeof k === 'string' && HEX.test(k)).slice(0, max);

// the guns of a manifest's weapons section, checked: {guns: {spec: {key, model, factory, pieces, slots, modSlot}}},
// or null when the manifest has none (an older assets copy). pieces {piece: {web, hd}}; modSlot {mod: [slot]}: a mod
// can fit an element in two slots (a sight mod: the front and the rear sight)
export function readWeapons(j, base) {
  const W = j && typeof j === 'object' ? j.weapons : null;
  if (!W || typeof W !== 'object' || W.format !== 'save-garage-weapons/1') return null;
  const models = {};
  for (const [key, m] of Object.entries(W.models || {}).slice(0, MAX_MODELS)) {
    if (!MKEY.test(key) || !m || typeof m !== 'object') continue;
    const pieces = {};
    for (const [k, p] of Object.entries(m.pieces || {}).slice(0, MAX_PIECES)) {
      const web = HEX.test(k) && srcOf(p, base);
      if (web) pieces[k] = {web, hd: srcOf(p.hd, base) || web};
    }
    const slots = {}, modSlot = {};
    for (const [sl, s] of Object.entries(m.slots || {}).slice(0, MAX_SLOTS)) {
      if (!HEX.test(sl) || !s || typeof s !== 'object') continue;
      const mods = {};
      for (const [md, ks] of Object.entries(s.mods || {}).slice(0, MAX_MODS)) {
        const list = hexes(ks, 8).filter(k => pieces[k]);
        if (HEX.test(md) && list.length) { mods[md] = list; (modSlot[md] ||= []).push(sl); }
      }
      slots[sl] = {default: hexes(s.default, 8).filter(k => pieces[k]), mods};
    }
    if (Object.keys(pieces).length) models[key] = {model: typeof m.model === 'string' ? m.model.slice(0, 60) : '', pieces, slots, modSlot};
  }
  const guns = {};
  for (const [sp, g] of Object.entries(W.guns || {}).slice(0, MAX_GUNS)) {
    const m = HEX.test(sp) && g && models[g.model];
    if (!m) continue;
    // the gun's own copies of the pieces that hang on its barrel, handguard, receiver, slide or frame (the Kozlov
    // Hind's short barrel puts its muzzle devices further back), in place of the model's
    const own = {};
    for (const [k, p] of Object.entries(g.pieces && typeof g.pieces === 'object' ? g.pieces : {}).slice(0, MAX_PIECES)) {
      const web = m.pieces[k] && srcOf(p, base);
      if (web) own[k] = {web, hd: srcOf(p.hd, base) || web};
    }
    guns[sp] = {key: g.model, ...m, pieces: {...m.pieces, ...own}, factory: hexes(g.factory, 60)};
  }
  return Object.keys(guns).length ? {guns} : null;
}

export const hasGun = (W, spec) => !!W?.guns?.[spec];

// the mod in each slot: the factory mods, then fitted (the save's), then picks (the page's), later ones replacing
// earlier ones of their slot. {slot: mod}; mods of another gun, camos and finishes are left out (no slot here)
export function fitted(g, {fitted: inSave = [], picks = []} = {}) {
  const out = {};
  for (const list of [g?.factory || [], inSave, picks]) for (const md of list) for (const sl of g?.modSlot?.[md] || []) out[sl] = md;
  return out;
}

// what the Viewer loads for gun spec at a tier with the fitted mods: {files: [{key, slot, mod, src}], mods: {slot: mod},
// missing: [mods picked or fitted that have no 3D model here], bytes}, or null when the assets have no model of the gun.
// A piece two slots show (a grip in two finishes is one model) is loaded once.
export function build(W, spec, tier = 'web', state = {}) {
  const g = W?.guns?.[spec];
  if (!g) return null;
  const mods = fitted(g, state), files = [], seen = new Set();
  const missing = [...new Set([...(state.fitted || []), ...(state.picks || [])])].filter(md => HEX.test(md) && !g.modSlot[md]);
  for (const [sl, s] of Object.entries(g.slots)) {
    const md = mods[sl], keys = md ? s.mods[md] : s.default;
    for (const k of keys || []) {
      if (seen.has(k)) continue;
      seen.add(k);
      const p = g.pieces[k];
      files.push({key: k, slot: sl, mod: md || null, src: tier === 'hd' ? p.hd : p.web});
    }
  }
  return {files, mods, missing, tier: tier === 'hd' ? 'hd' : 'web', bytes: files.reduce((a, f) => a + (f.src.size || 0), 0)};
}

// the change from one build to the next (an attachment picked or taken off): {add: [file], remove: [key], keep: [key]}.
// A piece stays when the same file is wanted again, so a swap loads only the new part
export function swap(before, after) {
  const was = new Map((before?.files || []).map(f => [f.key, f.src.url])), now = new Map((after?.files || []).map(f => [f.key, f]));
  const add = [], remove = [], keep = [];
  for (const [k, url] of was) { if (now.get(k)?.src.url === url) keep.push(k); else remove.push(k); }
  for (const [k, f] of now) if (!keep.includes(k)) add.push(f);
  return {add, remove, keep};
}
