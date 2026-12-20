// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Garage's 3D editor (1.51.0): what to load for a car of the Save Garage 3D assets, read from their manifest.json
// (format "save-garage-web3d/1", made by the web3d export from the game's own files), with the mods and the livery the
// player picks. No three.js here: app.js reads the manifest with readGarage() and hands assemble()'s answer to the
// Showroom (viewer3d.js), which loads the files.
//
// THE FORMAT (vehicles, keyed by the model hash):
//   body: [{file, bytes}]          the car's body, always shown
//   pieces: {key: {file, bytes, role, part}}   wheels, brakes, switchable parts; role is part, switch, wheel or brake
//   palettes: [[#rrggbb, ...]]     the game's colour lists for the model
//   configurations: {n: {colour_rgb, paint_linear, pieces: [key], body_hidden: [node], emergency, exact}}
//                                  the game's configurations (carvariations): which pieces, which body nodes to hide,
//                                  the paint; emergency: a police or emergency configuration (lamps with siren patterns)
//   mods: {part: {slot, pieces: [key], hides: [node]}}  every mod part of the model: its slot (joaat of the slot name,
//                                  mod_slots at the top names them), the pieces it shows and the body nodes it hides
//   decals: {part: {file, bytes, hd, slot}}  the stickers a part puts on the car (a livery), as decal meshes; slot: the
//                                  slot it goes in (a livery that is only stickers has no mods entry: it gets one here)
//   configurations[n].implied      parts the configuration's part groups bring for slots it names nothing in (the
//                                  Police Tempesta's livery): their decals are shown with its own parts'
//   configurations[n].parts / .slots  the configuration's part words, and its part in each mod slot (its stock parts)
//   configurations[n].hd: {file, bytes}  the whole configuration in high detail, every part fitted (LOD0, full maps)
//   pieces[key].hd: {file, bytes}  a piece in high detail, where the export made one
//   pieces[key].origin             the export pass that added the piece after the rest (gaps157): a configuration's
//                                  whole-car high-detail file was made before it, so hasn't got it
//   mods[part].brackets: [key]     MOUNT BRACKETS (1.57.0): the part's pieces the game fits only when an accessory
//                                  hangs on them (a light bar's mount on a bumper), never with the part on its own
//   mods[part].switches: [{default, options: {key: [piece]}}]  the game's switches the part owns: per switch, the
//                                  pieces of the option whose key another fitted part gives (the brackets are options)
//   mods[part].pieces_with: {owner: [piece]}  pieces shown while this part and the owner part are both fitted: the
//                                  options of the owner's switches that this part's key picks
//   hdcar (1.60.0, hdcars-160): {format: 1, body: [{file, bytes}], joints: [bone hash], geoms: {web body node: [joint
//                                  index]}, nodes: {hd body node: [joint index]}, hides: {part: [joint index]}}
//                                  the car's body in high detail (LOD 0, the game's own texture sizes), cut by the bones
//                                  parts hide, so an edited car stays in high detail (before it, the hd tier drew an
//                                  edited car on the web body). See hdHidden. Versions before 1.60.0 don't read it.
// COLOURS: the game stores a car's colours (colour_rgb, the palettes) as linear RGB, which is why they all read dark;
// this hands the Showroom sRGB, so a configuration's silver is silver (GTA VI Explorer shows the '19 Buffalo so).
// A MOD in the editor is a part in one of the model's slots (one part per slot, as the game fits them): assemble()
// takes the configuration's pieces, drops those of the part it had in that slot, adds the new part's and its decals.
// BRACKETS: the game picks a bracket by key. A switch of the part (a bumper, a truck-bed rack) has an option per key;
// a fitted part that gives the key (a light bar, a tow hitch) picks that option. The manifest has no table of the keys
// a part gives, so readGarage reads them off the switches and pieces_with it has (partKeys): one switch option of the
// owner and this part's pieces_with for that owner all in it, never one shared with another option. Per switch one
// bracket (the first option whose key a fitted part gives), none when no fitted part gives one of its keys.

export const HEX = /^[0-9a-f]{8}$/;
const FILE = /^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./@-]{0,200}\.glb$/;
const RGB = /^#[0-9a-fA-F]{6}$/;
const KEY = /^[0-9a-z_@-]{1,60}$/i;
const MAX_CONFIGS = 200, MAX_PIECES = 2000, MAX_MODS = 600;

// a file of the manifest as a model source under the assets address, or null: no other address is ever made
export function srcOf(x, base) {
  if (!x || typeof x.file !== 'string' || !FILE.test(x.file)) return null;
  const url = new URL(x.file, base).href;
  if (!url.startsWith(base)) return null;
  const n = Number.isFinite(x.bytes) ? x.bytes : x.size;
  return {url, size: Number.isFinite(n) && n > 0 ? n : 0, meshopt: true};
}
const hexList = (a, max = 400) => (Array.isArray(a) ? a : []).filter(k => typeof k === 'string' && HEX.test(k.toLowerCase())).map(k => k.toLowerCase()).slice(0, max);
function tierOf(t, base) {
  if (!t || typeof t !== 'object') return null;
  const body = (Array.isArray(t.body) ? t.body : []).map(b => srcOf(b, base)).filter(Boolean).slice(0, 8);
  if (!body.length) return null;
  const pieces = {};
  for (const [k, p] of Object.entries(t.pieces || {}).slice(0, MAX_PIECES)) {
    const s = srcOf(p, base);
    if (s && KEY.test(k)) pieces[k] = {src: s, hd: srcOf(p.hd, base), role: typeof p.role === 'string' ? p.role.slice(0, 20) : '',
      part: typeof p.part === 'string' && HEX.test(p.part) ? p.part : null, late: typeof p.origin === 'string'};
  }
  return {body, pieces};
}

// THE HD BODY (1.60.0): a vehicle's hdcar, checked: {body: [src], geoms, nodes, hides} with bone hashes for indexes, or null
const MAX_HD_NODES = 4000;
function hdCarOf(x, base) {
  if (!x || typeof x !== 'object' || x.format !== 1) return null;
  const body = (Array.isArray(x.body) ? x.body : []).map(b => srcOf(b, base)).filter(Boolean).slice(0, 8);
  const J = Array.isArray(x.joints) ? x.joints.slice(0, 4000) : [];
  if (!body.length || !J.every(j => typeof j === 'string' && HEX.test(j))) return null;
  const bones = a => (Array.isArray(a) ? [...new Set(a.filter(i => Number.isInteger(i) && i >= 0 && i < J.length).map(i => J[i]))] : []).slice(0, 64);
  const map = (o, keyOk) => {
    const out = {};
    for (const [k, a] of Object.entries(o && typeof o === 'object' && !Array.isArray(o) ? o : {}).slice(0, MAX_HD_NODES)) {
      const b = keyOk(k) ? bones(a) : [];
      if (b.length) out[k] = b;
    }
    return out;
  };
  return {body, geoms: map(x.geoms, k => k.length <= 160), nodes: map(x.nodes, k => k.length <= 160), hides: map(x.hides, k => HEX.test(k))};
}
// the HD body's nodes to hide: SixNG drops a body triangle when the first joints of its three corners are all bones the
// fitted parts hide. The bones: those each fitted part hides (hdcar.hides), and those of the web body's nodes the
// configuration or a part leaves out (hidden: every triangle of such a node went, so all its corners' bones are hidden).
// An HD node goes when all its bones are among them. [hd node name]
export function hdHidden(hc, parts = [], hidden = []) {
  if (!hc) return [];
  const H = new Set();
  for (const p of parts) for (const b of hc.hides[p] || []) H.add(b);
  for (const n of hidden) for (const b of hc.geoms[n] || []) H.add(b);
  if (!H.size) return [];
  return Object.entries(hc.nodes).filter(([, bs]) => bs.every(b => H.has(b))).map(([n]) => n);
}
export const hasHdBody = v => !!v?.hdcar;

// linear RGB (0..1) as sRGB '#rrggbb'
export function linToHex(r, g, b) {
  const s = v => { v = Math.min(1, Math.max(0, v)); return Math.round(255 * (v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055)); };
  return '#' + [r, g, b].map(v => s(v).toString(16).padStart(2, '0')).join('');
}
// a colour the game stores ('#rrggbb' read as linear) as sRGB
export function gameColour(hex) {
  if (!RGB.test(hex || '')) return null;
  const n = parseInt(hex.slice(1), 16);
  return linToHex((n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255);
}

// the vehicles of a web3d manifest, checked: {hash: {name, make, tiers: {web, hd?}, palettes, configs, mods, decals,
// slotNames}}
// a part's switch options as {key: [piece]} lists (a switch the manifest repeats: its options in one list), and the
// options that are only brackets, one {key: [piece]} per switch
function switchesOf(m, web) {
  const all = {}, brackets = [];
  const br = new Set((Array.isArray(m.brackets) ? m.brackets : []).filter(k => typeof k === 'string' && web.pieces[k]).slice(0, 60));
  for (const s of (Array.isArray(m.switches) ? m.switches : []).slice(0, 40)) {
    const one = {};
    for (const [K, ks] of Object.entries(s?.options && typeof s.options === 'object' ? s.options : {}).slice(0, 40)) {
      if (!HEX.test(K) || !Array.isArray(ks)) continue;
      const x = ks.filter(k => typeof k === 'string' && KEY.test(k)).slice(0, 20);
      (all[K] ||= new Set()); for (const k of x) all[K].add(k);
      if (x.length && x.every(k => br.has(k))) one[K] = x;
    }
    if (Object.keys(one).length) brackets.push(one);
  }
  return {all, brackets, br};
}

export function readGarage(j, base) {
  const out = {};
  if (!j || typeof j !== 'object' || !String(j.format || '').startsWith('save-garage-web3d/')) return out;
  const slotNames = {}, partKeys = {};
  for (const [h, n] of Object.entries(j.mod_slots || {})) if (HEX.test(h) && typeof n === 'string' && /^[a-z0-9_]{1,40}$/.test(n)) slotNames[h] = n;
  for (const [h, x] of Object.entries(j.vehicles || {})) {
    if (!HEX.test(h) || !x || typeof x !== 'object') continue;
    const web = tierOf(x, base);
    if (!web) continue;
    const hd = tierOf(x.tiers?.hd || x.hd, base);
    const mods = {}, opts = {};
    for (const [p, m] of Object.entries(x.mods || {}).slice(0, MAX_MODS)) {
      if (!HEX.test(p) || !m || typeof m !== 'object' || !HEX.test(m.slot || '')) continue;
      const sw = switchesOf(m, web);
      opts[p] = sw.all;
      for (const k of sw.br) web.pieces[k].bracket = true;
      mods[p] = {slot: m.slot, pieces: (Array.isArray(m.pieces) ? m.pieces : []).filter(k => typeof k === 'string' && web.pieces[k] && !sw.br.has(k)).slice(0, 60),
        hides: (Array.isArray(m.hides) ? m.hides : []).filter(k => typeof k === 'string').map(k => k.slice(0, 120)).slice(0, 60)};
      if (sw.brackets.length) mods[p].brackets = sw.brackets;
    }
    // the keys a part gives, read off this car's switches: its pieces_with for an owner all in one option of the
    // owner's switches and in no other option (an option shared with another key, or its 'also' key, tells nothing)
    for (const [A, a] of Object.entries(x.mods || {}).slice(0, MAX_MODS)) {
      if (!HEX.test(A) || !a?.pieces_with || typeof a.pieces_with !== 'object') continue;
      for (const [O, ks] of Object.entries(a.pieces_with).slice(0, 200)) {
        const o = opts[O];
        if (!o || !Array.isArray(ks) || !ks.length) continue;
        const hit = Object.keys(o).filter(K => ks.some(k => o[K].has(k)));
        if (hit.length === 1 && ks.every(k => o[hit[0]].has(k))) (partKeys[A] ||= new Set()).add(hit[0]);
      }
    }
    // a piece the manifest names a part for, and the part not in the mods table: its slot is unknown, but its pieces are
    for (const [k, p] of Object.entries(web.pieces)) if (p.part && !p.bracket && mods[p.part] && !mods[p.part].pieces.includes(k) && !(x.mods?.[p.part]?.pieces)) mods[p.part].pieces.push(k);
    const decals = {};
    for (const [p, d] of Object.entries(x.decals || {}).slice(0, MAX_MODS)) {
      const s = HEX.test(p) && srcOf(d, base);
      if (!s) continue;
      decals[p] = {src: s, hd: srcOf(d.hd, base)};
      // a livery that is only stickers: a part of its slot all the same, so it can be picked and swapped
      if (!mods[p] && HEX.test(d.slot || '')) mods[p] = {slot: d.slot, pieces: [], hides: []};
    }
    const configs = {};
    for (const [n, c] of Object.entries(x.configurations || {}).slice(0, MAX_CONFIGS)) {
      if (!/^\d{1,3}$/.test(n) || !c || typeof c !== 'object') continue;
      const lin = Array.isArray(c.paint_linear) && c.paint_linear.length === 3 && c.paint_linear.every(v => Number.isFinite(v) && v >= 0 && v <= 1) ? c.paint_linear : null;
      const slots = {};
      for (const [sl, p] of Object.entries(c.slots || {})) if (HEX.test(sl) && HEX.test(p || '')) slots[sl] = p;
      const parts = hexList(c.parts, 600), implied = hexList(c.implied, 60).filter(p => !parts.includes(p));
      for (const p of [...parts, ...implied]) if (mods[p] && !slots[mods[p].slot]) slots[mods[p].slot] = p;
      configs[n] = {pieces: (Array.isArray(c.pieces) ? c.pieces : []).filter(k => typeof k === 'string' && (web.pieces[k] || hd?.pieces[k])).slice(0, MAX_PIECES),
        hidden: (Array.isArray(c.body_hidden) ? c.body_hidden : []).filter(k => typeof k === 'string').map(k => k.slice(0, 120)).slice(0, 400),
        paint: lin ? linToHex(...lin) : gameColour(c.colour_rgb), parts, implied, slots, hd: srcOf(c.hd, base),
        emergency: c.emergency === true, exact: c.exact !== false};
    }
    const palettes = (Array.isArray(x.palettes) ? x.palettes : []).slice(0, 8)
      .map(p => (Array.isArray(p) ? p : []).filter(c => RGB.test(c)).map(c => gameColour(c.toLowerCase())).slice(0, 160));
    const hdcar = hdCarOf(x.hdcar, base);
    out[h] = {name: typeof x.display_name === 'string' ? x.display_name.slice(0, 60) : '', make: typeof x.make === 'string' ? x.make.slice(0, 40) : '',
      tiers: hd ? {web, hd} : {web}, palettes, configs, mods, decals, slotNames, partKeys, ...(hdcar ? {hdcar} : {})};
  }
  // a part's word is the same on every car (the game's part keys agree across its vehicle records), so the keys read
  // off any car count on all of them: a part from another car picks this car's brackets too
  for (const [p, s] of Object.entries(partKeys)) partKeys[p] = [...s].sort();
  return out;
}

// THE CARGO SECTION (1.57.0): the game's truck-bed cargo props (boxes, coolers, tools, litter ...) as models of their
// own, from the web3d export of the game's prop models: cargo.props {key: {name, title, group, file, bytes, triangles,
// size: [x, y, z] metres (glTF axes), hd: {file, bytes, triangles}}}, key = joaat of the model name. Each prop sits at
// its own origin; nothing places it on a car yet. Versions before 1.57.0 read only format, mod_slots and vehicles, so
// they skip this section. readCargo(j, base): the props, checked ({key: {name, title, group, size, src, hd}})
const MAX_CARGO = 2000;
export function readCargo(j, base) {
  const out = {};
  if (!j || typeof j !== 'object' || !String(j.format || '').startsWith('save-garage-web3d/')) return out;
  const props = j.cargo?.props;
  if (!props || typeof props !== 'object' || Array.isArray(props)) return out;
  for (const [k, x] of Object.entries(props).slice(0, MAX_CARGO)) {
    if (!HEX.test(k) || !x || typeof x !== 'object') continue;
    const src = srcOf(x, base);
    if (!src) continue;
    const name = typeof x.name === 'string' && /^[a-z0-9_]{1,80}$/.test(x.name) ? x.name : '';
    const size = Array.isArray(x.size) && x.size.length === 3 && x.size.every(v => Number.isFinite(v) && v >= 0 && v < 100) ? x.size : null;
    out[k] = {name, title: typeof x.title === 'string' ? x.title.slice(0, 80) : name,
      group: typeof x.group === 'string' && /^[a-z0-9_ ]{1,40}$/.test(x.group) ? x.group : '', size, src, hd: srcOf(x.hd, base)};
  }
  return out;
}

// the pieces only a police or emergency configuration has (no civilian configuration of the model has them): its light
// bar, lamps and push bar. The viewer looks for the lamps among them.
export function sirenPieces(v, n) {
  const c = v?.configs?.[n];
  if (!c?.emergency) return new Set();
  const civil = new Set();
  for (const x of Object.values(v.configs)) if (!x.emergency) for (const k of x.pieces) civil.add(k);
  return new Set(c.pieces.filter(k => !civil.has(k)));
}

// the pieces of a part: the mods table's, else every piece the manifest marks with the part (never its brackets)
function piecesOf(v, part) {
  const m = v.mods?.[part];
  if (m?.pieces?.length) return m.pieces;
  return Object.entries(v.tiers.web.pieces).filter(([, p]) => p.part === part && !p.bracket).map(([k]) => k);
}

// BRACKETS: the bracket pieces of this car's parts `owners` that the parts `words` (every part fitted: this car's own
// and any from other cars) pick: per switch of an owner, the first option whose key one of them gives. [piece key]
export function bracketsFor(v, owners, words) {
  const have = new Set(), out = new Set(), K = v?.partKeys || {};
  for (const p of words || []) for (const k of K[p] || []) have.add(k);
  if (!have.size) return [];
  for (const p of owners || []) for (const sw of v.mods?.[p]?.brackets || []) {
    const k = Object.keys(sw).find(x => have.has(x));
    if (k) for (const x of sw[k]) out.add(x);
  }
  return [...out];
}

// the part in each slot for configuration n with the player's mods on top: {slot: part}; mods {slot: part | null},
// null (or a part not of that slot) leaving the configuration's own
export function fitted(v, n, mods = {}) {
  const c = v?.configs?.[String(n)];
  if (!c) return {};
  const out = {...c.slots};
  for (const [sl, p] of Object.entries(mods || {})) if (HEX.test(sl) && p && v.mods?.[p]?.slot === sl) out[sl] = p;
  return out;
}

// what the Showroom loads for configuration n at a tier with the player's mods ({slot: part}): {files: [{src, siren,
// role}], hidden, paint, tier, bytes, exact, missing}, or null when the configuration isn't in the manifest. missing:
// the mod parts picked that have no 3D model in the assets (the car is shown without them). clear (1.55.0): slots
// whose part comes from another car (foreignFiles): the configuration's own part of each comes off, nothing goes in;
// its wheels stay loaded but hidden (ref), as the bones the other car's wheels are put on. words (1.57.0): the parts
// from other cars fitted too, whose keys pick this car's brackets as its own parts' do. parts: the part words fitted
// (the configuration's with the mods on top), brackets: the bracket pieces they pick (bracketsFor)
export function assemble(v, n, tier = 'web', {mods = {}, clear = [], words = []} = {}) {
  const c = v?.configs?.[String(n)];
  if (!c) return null;
  const W = v.tiers.web, T = v.tiers.hd || W, siren = sirenPieces(v, String(n));
  const now = fitted(v, n, mods), drop = new Set(), add = [], parts = new Set([...c.parts, ...(c.implied || [])]), missing = [];
  let hidden = [...c.hidden];
  const refs = new Set();                                 // wheels taken off: kept hidden, their bones place the new ones
  for (const sl of clear) {
    const was = c.slots[sl];
    delete now[sl];
    if (!HEX.test(sl) || !was) continue;
    for (const k of piecesOf(v, was)) { drop.add(k); if (['wheel', 'brake'].includes(W.pieces[k]?.role)) refs.add(k); }
    parts.delete(was);
    const h = new Set(v.mods[was]?.hides || []); hidden = hidden.filter(x => !h.has(x));
  }
  // implied parts bring their decals: their models are in the configuration's own export already (SixNG fits a
  // configuration's part groups), so no piece is added for them
  for (const [sl, p] of Object.entries(now)) {
    const was = c.slots[sl];
    if (p === was) continue;
    if (was) { for (const k of piecesOf(v, was)) drop.add(k); parts.delete(was); const h = new Set(v.mods[was]?.hides || []); hidden = hidden.filter(x => !h.has(x)); }
    parts.add(p);
    const ks = piecesOf(v, p);
    if (!ks.length && !v.decals[p]) missing.push(p);
    add.push(...ks);
    hidden.push(...(v.mods[p]?.hides || []));
  }
  // the brackets the fitted parts pick: none on most cars, as no part of theirs gives a bracket's key
  const brackets = bracketsFor(v, parts, [...parts, ...hexList(words, 200)]);
  add.push(...brackets.filter(k => !c.pieces.includes(k) && !add.includes(k)));
  const changed = drop.size > 0 || add.length > 0 || clear.length > 0;
  const files = [];
  const hdTier = tier === 'hd';
  // high detail: the configuration's own whole-car file while nothing is changed, else the HD body (1.60.0, where the
  // export made one; else the web body) with each piece's high-detail file where the export made one, the web file
  // where not
  const hc = hdTier ? v.hdcar || null : null;
  let hdBody = false;
  if (hdTier && !changed && c.hd) {
    files.push({src: c.hd, siren: false, role: 'body'});
    hidden = [];
    // pieces a later export pass added to the configuration (the '90 Elegy's race seats): not in that file
    for (const k of c.pieces) { const p = W.pieces[k]; if (p?.late) files.push({src: p.hd || p.src, siren: siren.has(k), role: p.role === 'wheel' || p.role === 'brake' ? 'wheel' : 'part'}); }
  } else {
    for (const src of hc ? hc.body : (hdTier && v.tiers.hd ? T : W).body) files.push({src, siren: false, role: 'body'});
    // the web body's node names mean nothing on the HD body: what it leaves out is worked out by bone (hdHidden)
    // (implied parts aren't in the export, so they hide nothing, unless the player picked one: SixNG fits a
    // configuration's own part list, which is how the pilot cars' bodies were checked against it)
    if (hc) {
      const imp = new Set(c.implied || []), picked = new Set(Object.values(mods || {}));
      hidden = hdHidden(hc, [...parts].filter(p => !imp.has(p) || picked.has(p)), hidden); hdBody = true;
    }
    for (const k of new Set([...c.pieces.filter(k => !drop.has(k)), ...add])) {
      const p = (hdTier && v.tiers.hd?.pieces[k]) || W.pieces[k];
      if (!p) continue;
      files.push({src: hdTier && p.hd ? p.hd : p.src, siren: siren.has(k), role: p.role === 'wheel' || p.role === 'brake' ? 'wheel' : 'part'});
    }
    for (const k of refs) { const p = W.pieces[k]; if (p && !add.includes(k)) files.push({src: p.src, siren: false, role: 'wheel', ref: true}); }
  }
  for (const p of parts) { const d = v.decals[p]; if (d) files.push({src: hdTier && d.hd ? d.hd : d.src, siren: false, role: 'decal'}); }
  return {files, hidden, paint: c.paint, tier: hdTier ? 'hd' : 'web', hdBody, exact: c.exact, changed, missing, parts: [...parts], brackets,
    bytes: files.reduce((a, f) => a + (f.src.size || 0), 0)};
}

// PARTS FROM OTHER CARS (1.55.0, garage.py; experimental): the files of another model's part (v: that model's entry)
// to show on this car: its pieces and stickers, marked foreign. The game fits a part on the car's own bones of the
// names the part is modelled around, so the Showroom moves each of their bones onto this car's bone of that name
// (viewer3d.js fitForeign); a bone this car hasn't got leaves the piece where it sits on its own model. [] when the
// assets have no model of it. words (1.57.0): the other parts fitted on the car, whose keys pick the part's brackets
export function foreignFiles(v, part, tier = 'web', words = []) {
  if (!v || !HEX.test(part || '')) return [];
  const hd = tier === 'hd', out = [];
  for (const k of new Set([...piecesOf(v, part), ...bracketsFor(v, [part], [part, ...hexList(words, 200)])])) {
    const p = (hd && v.tiers.hd?.pieces[k]) || v.tiers.web.pieces[k];
    if (p) out.push({src: hd && p.hd ? p.hd : p.src, siren: false, role: p.role === 'wheel' || p.role === 'brake' ? 'wheel' : 'part', foreign: true});
  }
  const d = v.decals?.[part];
  if (d) out.push({src: hd && d.hd ? d.hd : d.src, siren: false, role: 'decal', foreign: true});
  return out;
}

// the configuration closest to a car's record (its part words, hex): most words shared, fewest left over
export function closestConfig(v, words) {
  const w = new Set(hexList(words, 2000));
  let best = null, score = -1;
  for (const [n, c] of Object.entries(v?.configs || {})) {
    if (!c.parts.length) continue;
    let both = 0;
    for (const p of c.parts) if (w.has(p)) both++;
    const s = both / (c.parts.length + w.size - both || 1);
    if (s > score) { score = s; best = n; }
  }
  return best ?? Object.keys(v?.configs || {})[0] ?? null;
}

// a car's mods as read from its record words: {slot: part} for every slot where the record's part isn't the
// configuration's own
export function modsFromWords(v, n, words) {
  const c = v?.configs?.[String(n)], out = {};
  if (!c) return out;
  for (const p of hexList(words, 2000)) { const sl = v.mods?.[p]?.slot; if (sl && c.slots[sl] !== p) out[sl] = p; }
  return out;
}

// the parts a slot can take on this model (the manifest's mods table), the configuration's own first
export function slotOptions(v, slot, n) {
  const own = v?.configs?.[String(n)]?.slots?.[slot];
  const all = Object.entries(v?.mods || {}).filter(([, m]) => m.slot === slot).map(([p]) => p);
  return own ? [own, ...all.filter(p => p !== own)] : all;
}
export const hasModel = (v, part) => !!(v && (piecesOf(v, part).length || v.decals?.[part]));

// the colours a car can be painted, from the game's palettes for the model: the configuration's own first, no repeats
export function swatches(v, n, max = 24) {
  const out = [], seen = new Set();
  const add = c => { if (c && !seen.has(c)) { seen.add(c); out.push(c); } };
  add(v?.configs?.[String(n)]?.paint);
  for (const p of v?.palettes || []) for (const c of p) { if (out.length >= max) break; add(c); }
  return out;
}

// the tier to start on: always the web tier. 1.51.0 to 1.53.1 started a desktop with a fast connection on high detail,
// which ran the Windows app's page out of memory in the Mod shop (issue #172); since 1.54.0 high detail loads only when
// the player picks High (ui/quality3d.js keeps the pick), so nothing starts on it. Kept for older callers.
export function defaultTier() {
  return 'web';
}

// ---- EXPCODES' FORK: PART MERGE. Parts of ANY car shown on the car in the Mod shop. A donor's piece is modelled in the
// donor's own space, so the Showroom fits it (viewer3d.js fitForeign): wheels go onto this car's own wheel spots
// (by corner, wheel_lf ...), other parts keep their size and move to the same place relative to the body (a roof bar
// stays on the roof), liveries stretch to the body. merges: [{from: donor model, slot, part} | {from, kit: config}]
// the marker and the tracker parts: never written (garage.py TRACKERS refuses them)
const NEVER = new Set(['41c9fac3', '3a402c7e', 'bcd8a25f', '499debec', '6cfddd3e', '24532939', '2650b00f']);
// EXPCODES' FORK: names for the slots Save Garage leaves unnamed, from rendering each slot's parts (12-07)
export const MM_SLOT_NAMES = {"626a2997": "cargo cage", "be7e6e4d": "boat motors", "ae14c0c5": "side gun mounts", "9a9019bc": "weapon mount", "c057654a": "side mounts", "9233ba5e": "roof rails", "075ae741": "wood side trim", "086fab61": "frame and rams", "86795afc": "hood scoop", "707a6c65": "roof beacons", "d628c6ad": "cargo shelves", "f6d94904": "ambulance box", "f301bb67": "bed rails", "428c78d4": "front push bar", "41842dc9": "seats", "2012e970": "chassis frame", "6c83dbdb": "loader crane", "f28477ce": "exhaust", "f1ea1f74": "light strip", "18729f39": "roof rack", "59635323": "helicopter rotor", "983ba8fd": "saddlebags", "75705483": "roll cage", "6e5e9918": "roof rack frame", "06def7cd": "windscreen", "3b15e7e2": "light bar", "6aa21b5a": "deck", "2c78798f": "front fairing", "e8ea14fc": "stake sides", "4e618bce": "racks", "a90bda68": "whip antennas", "795a553b": "digger claw", "7bd41e6f": "backrest", "70e9b2a7": "digger bucket", "5405652c": "roof box", "11e06ead": "gear lever", "3dafd9ee": "hidden lights", "5b2d3e8a": "bike lights", "a8c0c98e": "sleeper cab", "efb569f5": "handlebars", "3f347673": "cab roof", "487b1907": "tank fairing", "ac70878e": "warning lights", "00c20479": "digger boom", "54376a3c": "fenders", "f8b27977": "headlight fairing", "11480fe5": "seat frame", "b99a4692": "machine body", "4d2e23ea": "ladder", "3932473b": "small lights", "c8027e7e": "emergency lights", "7029e21b": "tube bar", "8d0cf489": "window louvres", "752c1a7b": "antenna", "74ad8e42": "mud flaps", "d57f5359": "hydraulic lines", "b32aea33": "mirrors", "232d2b5f": "ladder rack", "e91087d1": "nose pod", "5dcf79c3": "digger stick", "ac89920d": "antennas", "08c08bc7": "spotlight", "6da00764": "winch", "a239ac32": "badges", "c56221ac": "roof strip", "55d7632d": "antenna", "8a28644c": "spotlight arm", "050257b2": "tow hitch", "05b54c9b": "small part"};
export const slotLabel = (v, sl) => v?.slotNames?.[sl] ? v.slotNames[sl].replace(/_/g, ' ') : MM_SLOT_NAMES[sl] ? `${MM_SLOT_NAMES[sl]} (Save Garage name)` : `other parts ${sl}`;
// the donor's parts with something to show, by slot: [{slot, name, parts: [part]}], wheels first
export function donorSlots(d) {
  const by = {};
  for (const [p, m] of Object.entries(d?.mods || {})) if (hasModel(d, p)) (by[m.slot] ||= []).push(p);
  const order = s => /rims/.test(d.slotNames?.[s] || '') ? 0 : /siren|lights/.test(d.slotNames?.[s] || '') ? 1 : 2;
  return Object.entries(by).map(([slot, parts]) => ({slot, name: slotLabel(d, slot), parts}))
    .sort((a, b) => order(a.slot) - order(b.slot) || a.name.localeCompare(b.name));
}
// the donor's police and emergency kits: per emergency configuration its own pieces (light bar, lamps, push bar)
// and its part words no civilian configuration of the model has (what goes into the save)
export function donorKits(d) {
  const civil = new Set();
  for (const c of Object.values(d?.configs || {})) if (!c.emergency) for (const p of c.parts) civil.add(p);
  const wheel = k => ['wheel', 'brake'].includes(d.tiers.web.pieces[k]?.role);
  return Object.entries(d?.configs || {}).filter(([, c]) => c.emergency).map(([n, c]) => ({cfg: n, pieces: [...sirenPieces(d, n)].filter(k => !wheel(k)),
    // wheels are picked on their own (the Wheels row): a kit leaves its rims and tyres out
    words: [...new Set([...c.parts, ...(c.implied || [])])].filter(p => !civil.has(p) && !NEVER.has(p) && !/rims|tyres/.test(d.slotNames?.[d.mods?.[p]?.slot] || ''))}));
}
// assemble() with the merges on top: the donors' pieces (marked fit) added, this car's own pieces of each slot a merge
// fills taken out (its wheels kept hidden as 'ref': the Showroom reads the wheel spots from them)
export function mergeAssembly(asm, v, n, mods, merges, garage, tier = 'web') {
  if (!asm || !merges?.length) return asm;
  const hd = tier === 'hd', now = fitted(v, n, mods), out = {...asm, files: [...asm.files], foreign: 0};
  const srcOfPiece = (d, k) => { const p = (hd && d.tiers.hd?.pieces[k]) || d.tiers.web.pieces[k]; return p ? (hd && p.hd ? p.hd : p.src) : null; };
  const urls = (d, part) => new Set([...piecesOf(d, part).map(k => srcOfPiece(d, k)?.url), d.decals?.[part]?.src?.url, d.decals?.[part]?.hd?.url].filter(Boolean));
  // BRACKETS (1.57.0): every part now on the car, this car's own (less those a merge takes off) and the donors', picks
  // the brackets of this car's parts and of the donors' parts by its keys
  const own = new Set(asm.parts || []), words = new Set();
  for (const m of merges) {
    const d = garage?.[m.from];
    if (!d) continue;
    if (m.kit != null) { const off = new Set([...(m.offW || []), ...(m.goneW || [])]); for (const w of donorKits(d).find(k => k.cfg === String(m.kit))?.words || []) if (!off.has(w)) words.add(w); }
    else if (m.part) { words.add(m.part); if (now[m.slot]) own.delete(now[m.slot]); }
  }
  for (const w of own) words.add(w);
  for (const m of merges) {
    const d = garage?.[m.from];
    if (!d) continue;
    const group = `${m.from}:${m.kit ?? m.slot}`, fit = kind => ({kind, key: m.from, group, body: d.tiers.web.body});
    let add = [];
    if (m.kit != null) {
      const kit = donorKits(d).find(k => k.cfg === String(m.kit));
      // each kit piece placed on its own (a light bar on the roof, lamps in the grille), not the kit as one block
      const offP = new Set([...(m.offW || []), ...(m.goneW || [])].flatMap(w => piecesOf(d, w)));
      if (kit) add = kit.pieces.filter(k => !offP.has(k)).map(k => ({src: srcOfPiece(d, k), siren: true, role: 'part', fit: {...fit('part'), group: `${group}:${k}`}, mm: {from: m.from, kit: String(m.kit), w: d.tiers.web.pieces[k]?.part || ''}}));
    } else if (m.part) {
      add = piecesOf(d, m.part).map(k => { const p = d.tiers.web.pieces[k]; return {src: srcOfPiece(d, k), siren: false, role: p?.role === 'wheel' || p?.role === 'brake' ? 'wheel' : 'part', fit: fit(p?.role === 'wheel' ? 'wheel' : 'part'), mm: {from: m.from, slot: m.slot, w: m.part}}; });
      for (const k of bracketsFor(d, [m.part], words)) if (!piecesOf(d, m.part).includes(k)) add.push({src: srcOfPiece(d, k), siren: false, role: 'part', fit: fit('part'), mm: {from: m.from, slot: m.slot, w: m.part}});
      const dc = d.decals?.[m.part];
      if (dc) add.push({src: hd && dc.hd ? dc.hd : dc.src, siren: false, role: 'decal', fit: fit('scale'), mm: {from: m.from, slot: m.slot, w: m.part}});
      // this car's own part in that slot out; for wheels every own wheel file stays as a hidden reference
      // only the replaced part goes: a rim swap keeps the car's tyres. A rim with no known own part (the wheel files
      // aren't tied to a part) hides the car's own wheel files instead
      const cur = now[m.slot], isRim = /^rims/.test(v.slotNames?.[m.slot] || d.slotNames?.[m.slot] || '');
      const gone = cur ? urls(v, cur) : new Set();
      const blind = isRim && !out.files.some(f => f.role === 'wheel' && !f.fit && gone.has(f.src.url));
      out.files = out.files.map(f => f.role === 'wheel' && !f.fit && (gone.has(f.src.url) || blind) ? {...f, ref: true}
        : gone.has(f.src.url) ? null : f).filter(Boolean);
    }
    add = add.filter(f => f.src);
    out.files.push(...add);
    out.foreign += add.length;
  }
  // this car's own brackets again: off where their part or the part giving their key went, on where a donor's part
  // gives the key
  const want = bracketsFor(v, own, words), was = new Set((asm.brackets || []).filter(k => !want.includes(k)).map(k => srcOfPiece(v, k)?.url));
  out.files = out.files.filter(f => f.fit || !was.has(f.src.url));
  const have = new Set(out.files.map(f => f.src.url));
  for (const k of want) { const src = srcOfPiece(v, k); if (src && !have.has(src.url)) out.files.push({src, siren: false, role: 'part'}); }
  out.brackets = want;
  out.bytes = out.files.reduce((a, f) => a + (f.src.size || 0), 0);
  out.changed = true;
  return out;
}
// EXPCODES' FORK: ONE-CLICK LOOKS ON A HIGH-QUALITY CAR. The files mergeAssembly adds for merges, on their own: the car itself
// is drawn from the high-quality files (app.js mmHqSpec), these go on top of it (viewer3d.js mmAddLooks)
export const lookFiles = (merges, garage, tier = 'web') => (mergeAssembly({files: []}, {}, '', {}, merges, garage, tier)?.files || []).filter(f => f.fit);
// EXPCODES' FORK: the files a part's (or a kit's) thumbnail is drawn from: its pieces, else its stickers
export function partFiles(v, part) {
  const out = piecesOf(v, part).map(k => v.tiers.web.pieces[k]?.src).filter(Boolean);
  return out.length ? out : [v.decals?.[part]?.src].filter(Boolean);
}
export const kitFiles = (v, cfg) => (donorKits(v).find(k => k.cfg === String(cfg))?.pieces || []).map(k => v.tiers.web.pieces[k]?.src).filter(Boolean);
