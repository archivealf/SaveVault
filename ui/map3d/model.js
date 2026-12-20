// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Leonida 3D map: the map's state and its rules, with no page and no three.js (Node tests these): the places as one
// flat list, their levels, the filters and counts, found tracking, the search, the deep links, clustering and the
// camera's geometry.

// ------------------------------------------------------------------------------------------------------- levels
// a place's tier: the level rail's Above / Street / Below (a floor of an interior counts by its storey against the
// interior's street-level storey)
export const TIER = {street: 0, above: 1, below: 2};
export const TIER_NAMES = ['street', 'above', 'below'];
export const LEVELS = ['all', 'above', 'street', 'below'];
// the engine's teleport level for a tier (engine/teleport.py LEVELS)
export const TELEPORT_LEVEL = ['street', 'upper', 'lowest'];

// ------------------------------------------------------------------------------------------------------ the places
// buildPlaces(D, V, M3): every place of places.json (and places-vehicles.json when given) in one list:
//   cats [{id, name, group, color, icon, n, track, k (its index), first (its first place)}], groups [{id, name, cats}]
//   x, y, z (Float32Array), cat (Uint16Array), idx (its index in the category), tier (Uint8Array), inner (Int32Array:
//   the interior, -1 none), floor (Int8Array), ids [string], byId Map
export function buildPlaces(D, V, M3) {
  const cats = [], groups = (D.groups || []).map(g => ({id: g.id, name: g.name, cats: [...g.cats]}));
  const lists = [];
  for (const c of D.cats) {
    const P = (c.group === 'spawns' ? V?.pts : D.pts)?.[c.id];
    if (!P) continue;
    cats.push({id: c.id, name: c.name, group: c.group, color: c.color, icon: c.icon, n: P.id.length, track: c.track || null, desc: c.desc || '', k: cats.length, first: 0});
    lists.push(P);
  }
  let n = 0;
  for (const c of cats) { c.first = n; n += c.n; }
  const out = {cats, groups, n, x: new Float32Array(n), y: new Float32Array(n), z: new Float32Array(n), cat: new Uint16Array(n),
    idx: new Uint32Array(n), tier: new Uint8Array(n), inner: new Int32Array(n).fill(-1), floor: new Int8Array(n), lv: new Uint8Array(n),
    ids: new Array(n), byId: new Map(), P: lists, interiors: M3?.interiors || []};
  const I = out.interiors;
  cats.forEach((c, k) => {
    const P = lists[k], lv = M3?.levels?.[c.id] || '', ins = M3?.inside?.[c.id] || {};
    for (let i = 0; i < c.n; i++) {
      const g = c.first + i;
      out.x[g] = P.p[3 * i]; out.y[g] = P.p[3 * i + 1]; out.z[g] = P.p[3 * i + 2];
      out.cat[g] = k; out.idx[g] = i; out.ids[g] = String(P.id[i]); out.byId.set(out.ids[g], g);
      const ch = lv[i] || 's', hit = ins[i];
      out.lv[g] = 'sabf-'.indexOf(ch) < 0 ? 0 : 'sabf-'.indexOf(ch);
      if (hit) { out.inner[g] = hit[0]; out.floor[g] = hit[1]; }
      if (ch === 'f' && hit && I[hit[0]]) out.tier[g] = hit[1] > I[hit[0]][7] ? TIER.above : hit[1] < I[hit[0]][7] ? TIER.below : TIER.street;
      else out.tier[g] = ch === 'a' ? TIER.above : ch === 'b' ? TIER.below : TIER.street;
    }
  });
  return out;
}
// the place's title, subtitle and note (places.json: t titles, s subtitles, h notes, c codes)
export function placeText(PL, g) {
  const c = PL.cats[PL.cat[g]], P = PL.P[PL.cat[g]], i = PL.idx[g];
  const t = P.t?.[i], s = P.s?.[i];
  return {title: t || s || c.name, sub: t && s ? s : '', note: P.h?.[i] || (t || s ? '' : c.desc || ''), code: P.c?.[i] || '', cat: c};
}

// an interior's storey label: the street-level storey is the ground floor, the ones under it basements
export function floorLabel(inter, f) {
  const gf = inter[7], d = f - gf;
  if (d === 0) return {key: 'Ground floor', n: null};
  if (d < 0) return d === -1 ? {key: 'Basement', n: null} : {key: 'Basement {0}', n: -d};
  return {key: 'Floor {0}', n: d};
}
export const INTERIOR_KIND = {apt: 'Apartments', off: 'Offices', bank: 'Bank', gym: 'Gym', hotel: 'Hotel', bar: 'Bar', club: 'Club',
  garage: 'Garage', police: 'Police station', hospital: 'Hospital', bridge: 'Bridge', tunnel: 'Tunnel', metro: 'Metro', mall: 'Mall', '': 'Interior'};

// is a place on the active level? level: 'all' | 'above' | 'street' | 'below' | {inner, floor}
export function onLevel(PL, g, level) {
  if (!level || level === 'all') return true;
  if (typeof level === 'object') return PL.inner[g] === level.inner && PL.floor[g] === level.floor;
  return TIER_NAMES[PL.tier[g]] === level;
}

// ----------------------------------------------------------------------------------------------- filters and found
export const FOUND_MODES = ['show', 'fade', 'hide'];
// counts per category and group from one place: shown, found (of the category's places), total
export function counts(PL, found) {
  const cat = PL.cats.map(c => ({n: c.n, found: 0}));
  if (found?.size) for (const id of found) { const g = PL.byId.get(id); if (g !== undefined) cat[PL.cat[g]].found++; }
  const byId = new Map(PL.cats.map((c, k) => [c.id, cat[k]]));
  const group = new Map();
  for (const gr of PL.groups) {
    let n = 0, f = 0;
    for (const id of gr.cats) { const c = byId.get(id); if (c) { n += c.n; f += c.found; } }
    group.set(gr.id, {n, found: f});
  }
  return {cat, byId, group};
}
// a group's checkbox: 'on', 'off' or 'mixed'
export function groupState(gr, on) {
  const k = gr.cats.filter(id => on.has(id)).length;
  return k === 0 ? 'off' : k === gr.cats.length ? 'on' : 'mixed';
}
// the next (dir 1) or previous (-1) place of the category not found yet, after g (wrapping); null when all are found
export function nextUnfound(PL, g, dir, found) {
  const c = PL.cats[PL.cat[g]];
  for (let k = 1; k <= c.n; k++) {
    const i = ((PL.idx[g] + dir * k) % c.n + c.n) % c.n, h = c.first + i;
    if (h !== g && !found.has(PL.ids[h])) return h;
  }
  return null;
}
// found progress as a file: {format, found: [ids]} (also moves progress between the app and the site)
export const FOUND_FORMAT = 'sg-map3d-found/1';
export function exportFound(found) { return JSON.stringify({format: FOUND_FORMAT, found: [...found].sort()}); }
export function importFound(text, PL) {
  let j;
  try { j = JSON.parse(text); } catch { return null; }
  if (j?.format !== FOUND_FORMAT || !Array.isArray(j.found)) return null;
  return new Set(j.found.filter(id => typeof id === 'string' && (!PL || PL.byId.has(id))).slice(0, 100000));
}

// ---------------------------------------------------------------------------------------------------------- search
export const fold = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[’']/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
const grams = s => { const t = '  ' + s + ' ', out = new Set(); for (let i = 0; i < t.length - 2; i++) out.add(t.slice(i, i + 3)); return out; };
function similar(a, b) {
  const A = grams(a), B = grams(b);
  let k = 0;
  for (const g of A) if (B.has(g)) k++;
  return k / Math.max(1, A.size + B.size - k);
}
// "512 -88", "512, -88, 14", "x 512 y -88": a position, or null
export function parseCoords(q) {
  const s = String(q || '').trim().replace(/\b[xyz]\s*[:=]?\s*/gi, ' ');
  const m = /^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)(?:\s*[, ]\s*(-?\d+(?:\.\d+)?))?\s*$/.exec(s);
  if (!m) return null;
  const x = +m[1], y = +m[2], z = m[3] !== undefined ? +m[3] : null;
  if (Math.abs(x) > 20000 || Math.abs(y) > 20000) return null;
  return {x, y, z};
}
// the index: [{kind: 'place'|'cat'|'marker'|'interior'|'spot', key, label, sub, text (folded), x, y, g, cat}]
export function buildIndex(PL, meta, extra = []) {
  const out = [];
  for (const p of meta?.places || []) out.push({kind: 'place', key: 'p:' + p.name, label: p.name, sub: p.kind, text: fold(p.name), x: p.x, y: p.y, rank: {town: 0, county: 1, area: 2}[p.kind] ?? 3});
  for (const a of meta?.areas || []) if (!out.some(o => o.label === a.name)) out.push({kind: 'place', key: 'a:' + a.name, label: a.name, sub: 'area', text: fold(a.name), x: a.x, y: a.y, rank: 3});
  for (const c of PL.cats) out.push({kind: 'cat', key: 'c:' + c.id, label: c.name, text: fold(c.name + ' ' + c.id.replace(/-/g, ' ')), cat: c.id, n: c.n});
  const seen = new Set();
  for (let g = 0; g < PL.n; g++) {
    const c = PL.cats[PL.cat[g]], P = PL.P[PL.cat[g]], i = PL.idx[g], t = P.t?.[i] || P.s?.[i];
    if (!t) continue;
    const key = c.id + '|' + t;
    if (seen.has(key) && c.group === 'spawns') continue;
    seen.add(key);
    out.push({kind: 'marker', key: 'm:' + PL.ids[g], label: t, text: fold(t + ' ' + (P.s?.[i] || '')), g, cat: c.id});
  }
  PL.interiors.forEach((b, i) => out.push({kind: 'interior', key: 'i:' + i, label: '', ikind: b[8], place: meta?.places?.[b[9]]?.name || '', text: fold((INTERIOR_KIND[b[8]] || 'Interior') + ' interior ' + (meta?.places?.[b[9]]?.name || '')), x: (b[0] + b[2]) / 2, y: (b[1] + b[3]) / 2, i}));
  for (const e of extra) out.push({...e, text: fold(e.label + ' ' + (e.sub || ''))});
  return out;
}
const ORDER = ['coords', 'place', 'cat', 'marker', 'spot', 'interior'];
// search(index, q) -> {groups: [{kind, items, more}], total}: prefix and word matches first, then close spellings
export function search(index, q, per = 8) {
  const f = fold(q), out = new Map();
  const c = parseCoords(q);
  if (c) out.set('coords', [{kind: 'coords', key: 'xy', x: c.x, y: c.y, z: c.z, score: 9}]);
  if (f.length >= 2) {
    const words = f.split(' ');
    for (const e of index) {
      let s = 0;
      if (e.text.startsWith(f)) s = 5;
      else if (words.every(w => e.text.includes(w))) s = e.text.split(' ').some(t => t.startsWith(words[0])) ? 4 : 3;
      else if (f.length >= 4) {                          // a close spelling, at the start of any word
        let k = 0;
        for (let i = 0; i < e.text.length && k < 0.9; i = e.text.indexOf(' ', i) + 1 || e.text.length) k = Math.max(k, similar(f, e.text.slice(i, i + f.length + 1)));
        if (k >= 0.34) s = 1 + k;
      }
      if (!s) continue;
      s -= (e.rank || 0) * 0.01;
      let a = out.get(e.kind);
      if (!a) out.set(e.kind, a = []);
      a.push({...e, score: s});
    }
  }
  const groups = [];
  let total = 0;
  for (const k of ORDER) {
    const a = out.get(k);
    if (!a?.length) continue;
    a.sort((p, q2) => q2.score - p.score || String(p.label).localeCompare(String(q2.label)));
    total += a.length;
    groups.push({kind: k, items: a.slice(0, per), more: Math.max(0, a.length - per)});
  }
  return {groups, total};
}

// ------------------------------------------------------------------------------------------------------ deep links
// #@x,y,dist,tilt,bearing&lv=street|above|below|f:<interior>:<n>&p=<place id>&c=<cat,cat>&s=map|night&d=2 (s left
// out: Satellite; d=2: the 2D map)
export function formatHash(v) {
  const r = (a, k = 0) => Number(a).toFixed(k).replace(/\.0+$/, '');
  let h = '#@' + [r(v.x), r(v.y), r(v.dist), r(v.tilt, 1), r(v.bearing, 1)].join(',');
  if (v.level && v.level !== 'all') h += '&lv=' + (typeof v.level === 'object' ? 'f:' + v.level.inner + ':' + v.level.floor : v.level);
  if (v.place) h += '&p=' + encodeURIComponent(v.place);
  if (v.cats?.length) h += '&c=' + v.cats.map(encodeURIComponent).join(',');
  if (v.style === 'map') h += '&s=' + (v.night ? 'night' : 'map');
  if (v.flat) h += '&d=2';
  return h;
}
export function parseHash(h) {
  const s = String(h || '').replace(/^[^#]*#/, '');
  if (!s.startsWith('@')) return null;
  const [head, ...rest] = s.slice(1).split('&');
  const nums = head.split(',').map(Number);
  if (nums.length < 2 || !nums.slice(0, 2).every(Number.isFinite)) return null;
  const v = {x: nums[0], y: nums[1], dist: Number.isFinite(nums[2]) ? nums[2] : null, tilt: Number.isFinite(nums[3]) ? nums[3] : null,
    bearing: Number.isFinite(nums[4]) ? nums[4] : null, level: 'all', place: null, cats: null, style: 'sat', night: false, flat: false};
  for (const kv of rest) {
    const i = kv.indexOf('='), k = kv.slice(0, i), val = kv.slice(i + 1);
    if (k === 'lv') {
      const m = /^f:(\d+):(-?\d+)$/.exec(val);
      v.level = m ? {inner: +m[1], floor: +m[2]} : LEVELS.includes(val) ? val : 'all';
    } else if (k === 'p') v.place = decodeURIComponent(val);
    else if (k === 'c') v.cats = val ? val.split(',').map(decodeURIComponent).filter(Boolean) : [];
    else if (k === 's') { v.style = val === 'map' || val === 'night' ? 'map' : 'sat'; v.night = val === 'night'; }
    else if (k === 'n') { v.night = val === '1'; if (v.night) v.style = 'map'; }
    else if (k === 'd') v.flat = val === '2';
  }
  return v;
}

// ------------------------------------------------------------------------------------------------------ clustering
// points: [{sx, sy, g}] on the screen; cell: pixels. Returns [{sx, sy, n, members: [g]}], one per occupied cell
// (positioned at its members' mean), only for cells with two or more
export function cluster(points, cell) {
  const m = new Map();
  for (const p of points) {
    const k = Math.floor(p.sx / cell) + ':' + Math.floor(p.sy / cell);
    let c = m.get(k);
    if (!c) m.set(k, c = {sx: 0, sy: 0, n: 0, members: []});
    c.sx += p.sx; c.sy += p.sy; c.n++; c.members.push(p.g);
  }
  const cells = [...m.values()];
  for (const c of cells) { c.sx /= c.n; c.sy /= c.n; }
  // then the biggest first takes in any smaller one whose middle is closer than 0.7 of a cell (the squares' edges
  // otherwise split a group in two, side by side)
  cells.sort((a, b) => b.n - a.n);
  const out = [], r2 = (cell * 0.7) ** 2;
  for (const c of cells) {
    const into = out.find(o => (o.sx - c.sx) ** 2 + (o.sy - c.sy) ** 2 < r2);
    if (!into) { out.push(c); continue; }
    into.sx = (into.sx * into.n + c.sx * c.n) / (into.n + c.n); into.sy = (into.sy * into.n + c.sy * c.n) / (into.n + c.n);
    into.n += c.n; into.members.push(...c.members);
  }
  return out;
}

// ---------------------------------------------------------------------------------------------------------- camera
// The camera is {x, y (the world point looked at), dist (metres from it), tilt (degrees from straight down), bearing
// (degrees, the direction the screen's top faces, clockwise from north)}. The scene is three.js's y-up: x east, y up,
// z south.
export const TILT = {top: 0, map: 45, low: 70, max: 75, lowMax: 85};
export const DIST = {min: 60, max: 42000};
export function camPose(c, groundZ = 0, vex = 1) {
  const t = c.tilt * Math.PI / 180, b = c.bearing * Math.PI / 180;
  const h = Math.sin(t) * c.dist, up = Math.cos(t) * c.dist;
  // looking north at bearing 0: the camera is south of the target (world -y), its back to the south
  const ex = c.x - Math.sin(b) * h, ey = c.y - Math.cos(b) * h, ez = groundZ * vex + up;
  return {eye: [ex, ey, ez], target: [c.x, c.y, groundZ * vex]};
}
export const clampCam = (c, box, lowOK) => ({
  x: Math.min(box[2], Math.max(box[0], c.x)), y: Math.min(box[3], Math.max(box[1], c.y)),
  dist: Math.min(DIST.max, Math.max(DIST.min, c.dist)),
  tilt: Math.min(lowOK ? TILT.lowMax : TILT.max, Math.max(0, c.tilt)),
  bearing: ((c.bearing % 360) + 360) % 360,
});
// a fly-to: the camera state at e (0..1) on the way from a to b, rising over long moves ("up, over, down")
export function flyAt(a, b, e) {
  const d = Math.hypot(b.x - a.x, b.y - a.y), lift = Math.min(1.6, d / Math.max(a.dist, b.dist, 1) * 0.35);
  const arc = 1 + lift * Math.sin(Math.PI * e);
  let db = ((b.bearing - a.bearing + 540) % 360) - 180;
  return {x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, dist: Math.exp(Math.log(a.dist) + (Math.log(b.dist) - Math.log(a.dist)) * e) * arc,
    tilt: a.tilt + (b.tilt - a.tilt) * e, bearing: a.bearing + db * e};
}
export const flyMs = (a, b) => Math.round(Math.min(1200, Math.max(600, 600 + Math.hypot(b.x - a.x, b.y - a.y) / 20)));
export const ease = t => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

// a scale bar: the longest round length (1, 2 or 5 times a power of ten) that fits in maxPx at mpp metres a pixel
export function scaleBar(mpp, maxPx = 110) {
  const m = mpp * maxPx, p = Math.pow(10, Math.floor(Math.log10(m)));
  const v = [5, 2, 1].map(k => k * p).find(v2 => v2 <= m) || p;
  return {m: v, px: v / mpp, label: v >= 1000 ? v / 1000 + ' km' : v + ' m'};
}
