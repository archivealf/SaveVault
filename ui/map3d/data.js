// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Leonida 3D map: the data (no three.js here, so Node can test it). Everything is our own: the files tools/gen_teleportmap.py
// and tools/gen_map3d.py write from map data derived from the game's files, and the places file.
//
//   loadBase(base, opts)  the bundled files: leonida.json, world.bin.gz, map3d.json, places.json (and, when asked,
//                         ground.bin.gz and gamemap.bin.gz); every one the map needs to work with no connection
//   createTiles(B, opts)  the 1024 m squares at 8 m: from the higher-detail tile set when its manifest can be read
//                         (opts.remote: a base URL ending in '/'), else built here from the bundled ground grid
//                         (localTile), else none (the coarse squares stay)
// World positions are metres: x east, y north, z up (as a save's).

export const TILE_FORMAT = 'sg-map3d-tiles/1';

// a picture, decoded, tried again when its download was cut short
export async function loadImage(url, tries = 3) {
  for (let k = 0; ; k++) {
    try {
      const r = await fetch(url, {credentials: 'same-origin'});
      if (!r.ok) throw new Error(url + ': HTTP ' + r.status);
      return await createImageBitmap(await r.blob());
    } catch (e) { if (k + 1 >= tries) throw e; await new Promise(r2 => setTimeout(r2, 300 * (k + 1))); }
  }
}
// a module loaded on demand, tried again (under a new address, as a browser keeps a failed one) when a dropped
// connection lost it; spec: a relative path from this folder ('./scene.js') or an import-map name
export async function importAgain(spec, tries = 3) {
  for (let k = 0; ; k++) {
    try { return await import(k ? spec + '?again=' + k : spec); }
    catch (e) { if (k + 1 >= tries) throw e; await new Promise(r => setTimeout(r, 250 * (k + 1))); }
  }
}

export async function gunzip(buf) {
  const b = new Uint8Array(buf);
  if (b.length < 2 || b[0] !== 0x1f || b[1] !== 0x8b) return buf;
  return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}
const magic = (buf, m) => buf.byteLength >= 4 && String.fromCharCode(...new Uint8Array(buf, 0, 4)) === m;

// ------------------------------------------------------------------------------------------------- the ground grid
// ground.bin (tools/gen_teleportmap.py, GROUND): 'SGGR', u16 version 2, cell, width, height, i32 x_min, y_max, then
// STREET, DOWN and UP, each n u16 as two byte planes
export function parseGround(buf) {
  if (!magic(buf, 'SGGR')) throw new Error('ground grid: not SGGR');
  const dv = new DataView(buf), w = dv.getUint16(8, true), h = dv.getUint16(10, true), n = w * h;
  if (dv.getUint16(4, true) !== 2 || buf.byteLength !== 20 + 6 * n) throw new Error('ground grid: not version 2');
  const plane = k => {
    const lo = new Uint8Array(buf, 20 + 2 * n * k, n), hi = new Uint8Array(buf, 20 + 2 * n * k + n, n), out = new Uint16Array(n);
    for (let i = 0; i < n; i++) out[i] = lo[i] | (hi[i] << 8);
    return out;
  };
  return {cell: dv.getUint16(6, true), w, h, xMin: dv.getInt32(12, true), yMax: dv.getInt32(16, true), street: plane(0), down: plane(1), up: plane(2)};
}
const zOf = v => (v - 4000) / 10;
// the cell's surfaces at x, y: {street, low, high, water, deck} (null where none), or null off the grid
export function cellAt(G, x, y) {
  if (!G) return null;
  const c = Math.floor((x - G.xMin) / G.cell), r = Math.floor((G.yMax - y) / G.cell);
  if (c < 0 || r < 0 || c >= G.w || r >= G.h) return null;
  const i = r * G.w + c, s = G.street[i], d = G.down[i], u = G.up[i] & 0x7fff, deck = (G.up[i] & 0x8000) !== 0;
  if (s === 1) return {street: null, low: null, high: u ? zOf(u) : null, water: true, deck};
  if (s === 0) return {street: null, low: null, high: null, water: false, deck: false, none: true};
  return {street: zOf(s), low: d ? zOf(s - d) : null, high: u ? zOf(s + u) : null, water: false, deck};
}

// ------------------------------------------------------------------------------------------------------ world.bin
// world.bin (tools/gen_teleportmap.py, WORLD): 'SGWD', u16 version 2, the terrain (39 m), the coastline, the road
// layers (with heights), the county borders and the building boxes on the 8 m grid
export const ROAD_KINDS = ['motorway', 'main', 'street', 'minor', 'rail', 'track'];
export function parseWorld(buf) {
  if (!magic(buf, 'SGWD')) throw new Error('world: not SGWD');
  const dv = new DataView(buf);
  if (dv.getUint16(4, true) !== 2) throw new Error('world: not version 2');
  let o = 6;
  const tw = dv.getUint16(o, true), th = dv.getUint16(o + 2, true);
  const terrain = {w: tw, h: th, x0: dv.getFloat32(o + 4, true), y0: dv.getFloat32(o + 8, true), step: dv.getFloat32(o + 12, true)};
  o += 16;
  terrain.v = new Uint16Array(buf.slice(o, o + 2 * tw * th));
  o += 2 * tw * th;
  const lines = dims => {
    const ox = dv.getInt32(o, true), oy = dv.getInt32(o + 4, true), n = dv.getUint32(o + 8, true);
    o += 12;
    const counts = [];
    for (let k = 0; k < n; k++) counts.push(dv.getUint16(o + 2 * k, true));
    o += 2 * n;
    const out = [];
    for (const m of counts) {
      let x = ox, y = oy;
      const pts = new Float64Array(dims * m);
      for (let k = 0; k < m; k++) {
        x += dv.getInt16(o, true); y += dv.getInt16(o + 2, true); o += 4;
        pts[dims * k] = x; pts[dims * k + 1] = y;
        if (dims === 3) { pts[dims * k + 2] = dv.getInt16(o, true) / 10; o += 2; }
      }
      out.push(pts);
    }
    return out;
  };
  const coast = lines(2), roads = {};
  const nl = dv.getUint8(o); o += 1;
  for (let k = 0; k < nl; k++) { const kind = dv.getUint8(o); o += 1; roads[ROAD_KINDS[kind] || 'k' + kind] = lines(3); }
  const borders = lines(2);
  const bx = dv.getInt32(o, true), by = dv.getInt32(o + 4, true), bn = dv.getUint32(o + 8, true);
  o += 12;
  const col = (T, size) => { const a = new T(buf.slice(o, o + size * bn)); o += size * bn; return a; };
  const buildings = {xMin: bx, yMax: by, cell: 8, n: bn, r: col(Uint16Array, 2), c: col(Uint16Array, 2), rows: col(Uint8Array, 1),
    cols: col(Uint8Array, 1), height: col(Uint8Array, 1), base: col(Int16Array, 2)};
  return {terrain, coast, roads, borders, buildings};
}

// the terrain's height at x, y (bilinear between its 39 m vertices); seabed for water vertices; null off the mesh
export function terrainZ(T, x, y) {
  const fx = (x - T.x0) / T.step, fy = (T.y0 - y) / T.step, c = Math.floor(fx), r = Math.floor(fy);
  if (c < 0 || r < 0 || c >= T.w - 1 || r >= T.h - 1) return null;
  const at = (cc, rr) => { const v = T.v[rr * T.w + cc]; return v ? (v & 0x7fff) / 20 - 100 : null; };
  const a = at(c, r), b = at(c + 1, r), d = at(c, r + 1), e = at(c + 1, r + 1);
  const ok = [a, b, d, e].filter(v => v !== null);
  if (!ok.length) return null;
  if (ok.length < 4) return Math.max(...ok);
  const u = fx - c, t = fy - r;
  return (a * (1 - u) + b * u) * (1 - t) + (d * (1 - u) + e * u) * t;
}
// is the terrain water at x, y (its nearest vertex)? off the mesh is the open sea
export function terrainWet(T, x, y) {
  const c = Math.round((x - T.x0) / T.step), r = Math.round((T.y0 - y) / T.step);
  if (c < 0 || r < 0 || c >= T.w || r >= T.h) return true;
  const v = T.v[r * T.w + c];
  return !v || (v & 0x8000) !== 0;
}

// --------------------------------------------------------------------------------------------------- gamemap.bin
// gamemap.bin (tools/gen_teleportmap.py, gm_pack): 'SGGM', u16 version 1, i32 x_min, y_max, u16 chunk metres, u8 layer
// count; per layer u8 kind, u32 chunk count, per chunk u16 row, u16 column, u32 shapes, u16 rings per shape, u16 points
// per ring, then i16 dx, dy per point
export const GM_KIND = {depth: 1, land: 10, sand: 11, wild: 12, park: 13, building: 20};
export function parseGameMap(buf) {
  if (!magic(buf, 'SGGM')) throw new Error('game map: not SGGM');
  const dv = new DataView(buf);
  if (dv.getUint16(4, true) !== 1) throw new Error('game map: not version 1');
  const xMin = dv.getInt32(6, true), yMax = dv.getInt32(10, true), cm = dv.getUint16(14, true), nl = dv.getUint8(16);
  let o = 17;
  const layers = [];
  for (let l = 0; l < nl; l++) {
    const kind = dv.getUint8(o), nch = dv.getUint32(o + 1, true);
    o += 5;
    const chunks = [];
    for (let c = 0; c < nch; c++) {
      const cr = dv.getUint16(o, true), cc = dv.getUint16(o + 2, true), ns = dv.getUint32(o + 4, true);
      o += 8;
      const per = [];
      for (let k = 0; k < ns; k++) per.push(dv.getUint16(o + 2 * k, true));
      o += 2 * ns;
      const nr = per.reduce((a, b) => a + b, 0), counts = [];
      for (let k = 0; k < nr; k++) counts.push(dv.getUint16(o + 2 * k, true));
      o += 2 * nr;
      let x = xMin + cc * cm, y = yMax - cr * cm, ri = 0;
      const box = [Infinity, Infinity, -Infinity, -Infinity], shapes = [];
      for (const n of per) {
        const rings = [];
        for (let k = 0; k < n; k++, ri++) {
          const m = counts[ri], p = new Float32Array(2 * m);
          for (let j = 0; j < m; j++) {
            x += dv.getInt16(o, true); y += dv.getInt16(o + 2, true); o += 4;
            p[2 * j] = x; p[2 * j + 1] = y;
            if (x < box[0]) box[0] = x; if (x > box[2]) box[2] = x;
            if (y < box[1]) box[1] = y; if (y > box[3]) box[3] = y;
          }
          rings.push(p);
        }
        shapes.push(rings);
      }
      chunks.push({cr, cc, box, shapes, path: null});
    }
    layers.push({kind, chunks});
  }
  if (o !== buf.byteLength) throw new Error('game map: trailing bytes');
  return {xMin, yMax, chunkM: cm, layers};
}

// ---------------------------------------------------------------------------------------------------- minimap.bin
// minimap.bin (tools/gen_minimap.py): the game's own pause-map shapes. 'SGMM', u16 version 1, u32 square count, per square
// i16 col, row (x0 = col * 1024, y0 = row * 1024), u16 layer count, per layer u8 kind (MM_KIND), u32 polygon count, per
// polygon u8 ring count, per ring u16 point count and i16 dx, dy per point (0.25 m; the first from the square's south-west
// corner); a building polygon then has u16 height (0.1 m) and i16 base z (0.1 m). Returns {n, squares: Map '<col>_<row>'
// -> {box, kinds: Map kind -> {polys: [[Float32Array ring, ...]], box, path}, bld: {polys, h: Float32Array, base, box,
// path}}} (the same 1024 m keys as the 3D tiles: floor(x / 1024) + '_' + floor(y / 1024))
export const MM_KIND = {shallow1: 1, shallow2: 2, water: 3, rural: 4, farm: 5, wetland: 6, town: 7, sand: 8, park: 9, river: 10,
  runway: 11, minor: 20, street: 21, main: 22, motorway: 23, rail: 24, building: 30};
export function parseMinimap(buf) {
  if (!magic(buf, 'SGMM')) throw new Error('minimap: not SGMM');
  const dv = new DataView(buf);
  if (dv.getUint16(4, true) !== 1) throw new Error('minimap: not version 1');
  const ns = dv.getUint32(6, true), squares = new Map();
  let o = 10, total = 0;
  for (let s = 0; s < ns; s++) {
    const col = dv.getInt16(o, true), row = dv.getInt16(o + 2, true), nl = dv.getUint16(o + 4, true);
    o += 6;
    const ox = col * 1024, oy = row * 1024, sq = {box: [ox, oy, ox + 1024, oy + 1024], kinds: new Map(), bld: null};
    for (let l = 0; l < nl; l++) {
      const kind = dv.getUint8(o), np = dv.getUint32(o + 1, true), isB = kind === MM_KIND.building;
      o += 5;
      const polys = [], box = [Infinity, Infinity, -Infinity, -Infinity], h = isB ? new Float32Array(np) : null, base = isB ? new Float32Array(np) : null;
      for (let p = 0; p < np; p++) {
        const nr = dv.getUint8(o++), rings = [];
        for (let r = 0; r < nr; r++) {
          const m = dv.getUint16(o, true), a = new Float32Array(2 * m);
          o += 2;
          let x = ox * 4, y = oy * 4;
          for (let j = 0; j < m; j++, o += 4) {
            x += dv.getInt16(o, true); y += dv.getInt16(o + 2, true);
            const wx = x / 4, wy = y / 4;
            a[2 * j] = wx; a[2 * j + 1] = wy;
            if (wx < box[0]) box[0] = wx; if (wx > box[2]) box[2] = wx;
            if (wy < box[1]) box[1] = wy; if (wy > box[3]) box[3] = wy;
          }
          rings.push(a);
        }
        polys.push(rings);
        if (isB) { h[p] = dv.getUint16(o, true) / 10; base[p] = dv.getInt16(o + 2, true) / 10; o += 4; }
      }
      total += np;
      const layer = {polys, box, path: null};
      if (isB) sq.bld = Object.assign(layer, {h, base}); else sq.kinds.set(kind, layer);
    }
    squares.set(col + '_' + row, sq);
  }
  if (o !== buf.byteLength) throw new Error('minimap: trailing bytes');
  return {n: total, squares};
}
export async function loadMinimap(B) {
  if (B.mm === undefined) {
    try { B.mm = parseMinimap(await gunzip(await get(B.base + 'minimap.bin.gz', 'arrayBuffer'))); } catch (e) { console.warn('map: minimap.bin', e?.message || e); B.mm = null; }
  }
  return B.mm;
}

// ------------------------------------------------------------------------------------------------------- loading
async function get(url, kind, opt = {}) {
  const r = await fetch(url, {cache: opt.cache || 'no-cache', credentials: 'same-origin', signal: opt.signal});
  if (!r.ok) throw new Error(url + ': HTTP ' + r.status);
  return r[kind]();
}
// The bundled base (all of it same-origin, all of it in the app): what the first view needs, nothing more
export async function loadBase(base = 'map/', opts = {}) {
  const want = [get(base + 'leonida.json', 'json'), get(base + 'world.bin.gz', 'arrayBuffer'), get(base + 'map3d.json', 'json'),
    opts.places ? Promise.resolve(opts.places) : get(base + 'places.json', 'json')];
  // opts.ground: the parsed ground grid, or a promise of it (null: this map loads its own when it needs it)
  const [meta, w, m3, places, ground] = await Promise.all([...want, Promise.resolve(opts.ground).catch(() => null)]);
  const B = {base, meta, world: parseWorld(await gunzip(w)), m3, places, vehicles: null, ground: ground || null, game: null};
  B.grid = m3.grid;
  return B;
}
export async function loadGround(B) {
  if (!B.ground) B.ground = parseGround(await gunzip(await get(B.base + 'ground.bin.gz', 'arrayBuffer')));
  return B.ground;
}
export async function loadGameMap(B) {
  if (!B.game) B.game = parseGameMap(await gunzip(await get(B.base + 'gamemap.bin.gz', 'arrayBuffer')));
  return B.game;
}
export async function loadVehicles(B) {
  if (!B.vehicles) B.vehicles = await get(B.base + 'places-vehicles.json', 'json');
  return B.vehicles;
}

// ----------------------------------------------------------------------------------------------------------- tiles
// a tile (tools/gen_map3d.py, TILE): 'SGMT', u16 version 1, u8 lod, u8 flags, u16 col, row, i32 x0, y1, u16 size, n;
// the ground and the water surface (n x n u16 byte planes, code = (z + 100) * 20, 0: none), then the oriented building
// boxes, column by column. Returns {col, row, x0, y1, size, n, ground: Float32Array, water: Float32Array (NaN: none),
// bld: {n, x, y, base, h, l, w, yaw} (Float32Arrays, world metres and radians)}
export function decodeTile(buf) {
  if (!magic(buf, 'SGMT')) throw new Error('tile: not SGMT');
  const dv = new DataView(buf);
  if (dv.getUint16(4, true) !== 1) throw new Error('tile: not version 1');
  const col = dv.getUint16(8, true), row = dv.getUint16(10, true), x0 = dv.getInt32(12, true), y1 = dv.getInt32(16, true);
  const size = dv.getUint16(20, true), n = dv.getUint16(22, true), nn = n * n;
  let o = 24;
  const plane = () => {
    const lo = new Uint8Array(buf, o, nn), hi = new Uint8Array(buf, o + nn, nn), out = new Float32Array(nn);
    for (let i = 0; i < nn; i++) { const v = lo[i] | (hi[i] << 8); out[i] = v ? v / 20 - 100 : NaN; }
    o += 2 * nn;
    return out;
  };
  const ground = plane(), water = plane();
  const m = dv.getUint32(o, true); o += 4;
  const cols = [];
  for (const [T, sz, k] of [[Int16Array, 2, 0.25], [Int16Array, 2, 0.25], [Int16Array, 2, 0.1], [Uint16Array, 2, 0.1], [Uint16Array, 2, 0.1], [Uint16Array, 2, 0.1], [Uint8Array, 1, Math.PI / 256]]) {
    const a = new T(buf.slice(o, o + sz * m)), f = new Float32Array(m);
    for (let i = 0; i < m; i++) f[i] = a[i] * k;
    cols.push(f); o += sz * m;
  }
  if (o !== buf.byteLength) throw new Error('tile: trailing bytes');
  const [bx, by, base, h, l, w, yaw] = cols;
  for (let i = 0; i < m; i++) { bx[i] = x0 + bx[i]; by[i] = y1 - by[i]; }
  return {col, row, x0, y1, size, n, ground, water, bld: {n: m, x: bx, y: by, base, h, l, w, yaw}, source: 'remote'};
}

// the same square built from the bundled data: the ground grid's street level at each cell centre (the terrain where
// the grid has no walkable ground; under water, the terrain's seabed, with the surface at sea level), and the world's
// building boxes whose centre is in the square (axis-aligned)
export function localTile(B, col, row) {
  const G = B.ground, T = B.world.terrain, g = B.grid, n = g.size / 8 + 1, nn = n * n;
  const x0 = g.x0 + col * g.size, y1 = g.y1 - row * g.size;
  const ground = new Float32Array(nn), water = new Float32Array(nn).fill(NaN);
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const x = x0 + 4 + 8 * i, y = y1 - 4 - 8 * j, k = j * n + i;
    const c = Math.floor((x - G.xMin) / 8), r = Math.floor((G.yMax - y) / 8);
    const s = c >= 0 && r >= 0 && c < G.w && r < G.h ? G.street[r * G.w + c] : 1;
    const tz = terrainZ(T, x, y);
    if (s === 1) { water[k] = 0; ground[k] = Math.min(tz ?? -20, -1.5); }
    else if (s === 0) { ground[k] = tz ?? 0; if (tz === null || terrainWet(T, x, y) && tz < 0.5) { water[k] = 0; ground[k] = Math.min(tz ?? -20, -1.5); } }
    else { const z = zOf(s); ground[k] = tz !== null && z > tz + 2.5 ? tz : z; }   // a walkable roof is not the ground
  }
  const W = B.world.buildings, list = [];
  const bx0 = x0, bx1 = x0 + g.size, by0 = y1 - g.size, by1 = y1;
  if (!B._bIndex) B._bIndex = buildingIndex(B);
  for (const i of B._bIndex.get(col + ',' + row) || []) list.push(i);
  const m = list.length, bld = {n: m, x: new Float32Array(m), y: new Float32Array(m), base: new Float32Array(m), h: new Float32Array(m),
    l: new Float32Array(m), w: new Float32Array(m), yaw: new Float32Array(m)};
  list.forEach((i, k) => {
    const xa = W.xMin + W.c[i] * 8, ya = W.yMax - W.r[i] * 8, wd = W.cols[i] * 8, ht = W.rows[i] * 8;
    bld.x[k] = xa + wd / 2; bld.y[k] = ya - ht / 2; bld.l[k] = wd; bld.w[k] = ht;
    bld.base[k] = Math.max(0, W.base[i] / 10) - 1; bld.h[k] = W.height[i] * 2 + 1;
  });
  void bx0; void bx1; void by0; void by1;
  return {col, row, x0, y1, size: g.size, n, ground, water, bld, source: 'local'};
}
// the world's building boxes by tile, by their centre
function buildingIndex(B) {
  const W = B.world.buildings, g = B.grid, out = new Map();
  for (let i = 0; i < W.n; i++) {
    const cx = W.xMin + (W.c[i] + W.cols[i] / 2) * 8, cy = W.yMax - (W.r[i] + W.rows[i] / 2) * 8;
    const k = Math.floor((cx - g.x0) / g.size) + ',' + Math.floor((g.y1 - cy) / g.size);
    let a = out.get(k);
    if (!a) out.set(k, a = []);
    a.push(i);
  }
  return out;
}

// The source of the 8 m squares: the remote set when its manifest reads (opts.remote), else the bundled ground grid.
// get(col, row) -> Promise of a tile or null (none there: open water, or nothing to build it from)
export function createTiles(B, opts = {}) {
  let manifest = null, remote = null, tried = false;
  const cache = new Map();
  async function readManifest() {
    if (tried) return manifest;
    tried = true;
    if (!opts.remote || (typeof navigator !== 'undefined' && navigator.onLine === false)) return null;
    try {
      remote = new URL(opts.remote, typeof location !== 'undefined' ? location.href : undefined).href;
      const r = await fetch(remote + 'manifest.json', {cache: 'no-cache', credentials: 'omit', mode: 'cors', signal: AbortSignal.timeout?.(8000)});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const j = await r.json();
      const g = j?.grid;
      if (j?.format !== TILE_FORMAT || !g || g.size !== B.grid.size || g.x0 !== B.grid.x0 || g.y1 !== B.grid.y1 || typeof j.tiles !== 'object') throw new Error('not a map tile manifest');
      if (!/^l0\/\{c\}_\{r\}\.\{h\}\.bin\.gz$/.test(j.lod0?.path || '')) throw new Error('unknown tile path');
      manifest = j;
    } catch (e) { opts.log?.('map tiles: using the bundled map (' + (e?.message || e) + ')'); }
    return manifest;
  }
  async function fetchRemote(col, row) {
    const h = manifest.tiles[col + '_' + row];
    if (!h || !/^[0-9a-f]{6,64}$/.test(h)) return null;
    const url = remote + manifest.lod0.path.replace('{c}', col).replace('{r}', row).replace('{h}', h);
    const r = await fetch(url, {cache: 'force-cache', credentials: 'omit', mode: 'cors'});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const buf = await r.arrayBuffer();
    if (buf.byteLength > 4 << 20) throw new Error('tile too large');
    const t = decodeTile(await gunzip(buf));
    if (t.col !== col || t.row !== row) throw new Error('tile mismatch');
    return t;
  }
  return {
    get manifest() { return manifest; },
    ready: readManifest,
    async get(col, row) {
      const key = col + '_' + row;
      if (cache.has(key)) return cache.get(key);
      const p = (async () => {
        await readManifest();
        if (manifest) {
          if (!manifest.tiles[key]) return null;
          try { return await fetchRemote(col, row); } catch (e) { opts.log?.('map tile ' + key + ': ' + (e?.message || e)); }
        }
        if (opts.ground !== false) {
          try { await (opts.loadGround ? opts.loadGround() : loadGround(B)); } catch (e) { return null; }
          return B.ground ? localTile(B, col, row) : null;
        }
        return null;
      })();
      cache.set(key, p);
      p.then(t => { if (t === undefined) cache.delete(key); }, () => cache.delete(key));
      return p;
    },
    forget(col, row) { cache.delete(col + '_' + row); },
  };
}

// ------------------------------------------------------------------------------------------- the game's own visuals
// The map art (on the Save Garage assets site under map/; never bundled), made from the game's own files:
//   tiles/manifest.json  sg-slod-tiles/1: the game's textured low-detail world models as GLB tiles, one per 1024 m cell
//                        and tier ({key, tier: 'slod4' | 'slod3', file (from tiles/), cell: [x0, y0, x1, y1] map
//                        metres}); the coarser tier (slod4) for every cell in view, the finer one (slod3) near the
//                        camera; the same key in two tiers covers the same ground, so a cell shows one of them
//   sat/meta.json        sg-sat/1: the top-down picture rendered from them, 256 px WebP tiles {z}/{x}/{y}.webp: at
//                        zoom z the square from x0 (west), y1 (north) of side `side` splits into 2^z x 2^z tiles, row 0
//                        north; minZoom..maxZoom; `sea` fills where there is no tile
// readArt(base) -> {overview: Map key -> tile, near: Map key -> tile, sat: {path, tile, box, zmin, zmax, southFirst,
// sea} | null} or null, a tile being {key: '<col>_<row>' of our grid, file (absolute URL), box [x0, y0, x1, y1]}. Older
// single manifests (base + manifest.json: savegarage-map/1, or tiles/chunks with a tier and a box) are read too.
export const ART_TIERS = {overview: 'overview', near: 'near', slod4: 'overview', slod3: 'near', slod2: 'near', far: 'overview', close: 'near'};
export function parseArt(j, base, grid) {
  if (!j || typeof j !== 'object') return null;
  const list = Array.isArray(j.tiles) ? j.tiles : Array.isArray(j.chunks) ? j.chunks : null;
  const out = {base, overview: new Map(), near: new Map(), sat: null, format: String(j.format || '')};
  const tiersPresent = new Set((list || []).map(t => t?.tier || t?.lod).filter(Boolean));
  const mapCells = j.format === 'sg-slod-tiles/1';          // cell: [x0, y0, x1, y1] in map metres
  for (const t of (list || []).slice(0, 20000)) {
    if (!t || typeof t.file !== 'string' || !/^[A-Za-z0-9_./-]+\.glb$/.test(t.file) || t.file.includes('..')) continue;
    const name = t.tier || t.lod;
    let tier = ART_TIERS[name] || (tiersPresent.size ? null : 'overview');
    if (!tier && tiersPresent.size === 1) tier = 'overview';
    if (!tier) continue;
    if (name === 'slod3' && tiersPresent.has('slod2')) continue;     // with three game tiers: the farthest and the closest
    if (name === 'slod3' && !tiersPresent.has('slod4')) tier = 'overview';
    let b = null;
    if (Array.isArray(t.box) && t.box.length === 4 && t.box.every(Number.isFinite)) b = t.box;
    else if (Array.isArray(t.map_bounds) && t.map_bounds.length === 6) b = [t.map_bounds[0], t.map_bounds[1], t.map_bounds[3], t.map_bounds[4]];
    else if (Array.isArray(t.cell) && t.cell.length === 4 && t.cell.every(Number.isFinite)) b = mapCells ? t.cell : [t.cell[0], -t.cell[3], t.cell[2], -t.cell[1]];
    if (!b) continue;
    const cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2;
    const col = Math.floor((cx - grid.x0) / grid.size), row = Math.floor((grid.y1 - cy) / grid.size);
    const url = new URL(t.file, base).href;
    if (!url.startsWith(new URL('.', base).href)) continue;
    out[tier].set(col + '_' + row, {key: col + '_' + row, col, row, file: url, box: b, bytes: +t.bytes || 0, tier});
  }
  const s = j.satellite;
  if (s && typeof s.path === 'string' && /^[A-Za-z0-9_./{}-]+$/.test(s.path) && !s.path.includes('..') && Array.isArray(s.box) && s.box.length === 4 && s.box.every(Number.isFinite)) {
    out.sat = {path: new URL('.', base).href + s.path, tile: +s.tile || 256, box: s.box, zmin: +s.zmin || 0, zmax: Number.isFinite(+s.zmax) ? +s.zmax : 6,
      southFirst: s.rows === 'south-first', sea: '#265c78'};
  }
  return out.overview.size || out.near.size || out.sat ? out : null;
}
// sat/meta.json (sg-sat/1) as the pyramid parseArt describes; base: the meta file's own URL
export function parseSat(j, base) {
  if (j?.format !== 'sg-sat/1') return null;
  const ok = ['x0', 'y1', 'side', 'tile', 'minZoom', 'maxZoom'].every(k => Number.isFinite(+j[k]));
  const url = typeof j.url === 'string' ? j.url : '{z}/{x}/{y}.webp';
  if (!ok || !/^[A-Za-z0-9_./{}-]+$/.test(url) || url.includes('..') || !(+j.side > 0) || +j.maxZoom > 12) return null;
  return {path: new URL('.', base).href + url, tile: +j.tile, box: [+j.x0, +j.y1 - +j.side, +j.x0 + +j.side, +j.y1], zmin: +j.minZoom, zmax: +j.maxZoom,
    southFirst: false, sea: /^#[0-9a-f]{6}$/i.test(j.sea || '') ? j.sea : '#265c78', have: j.tiles || null};
}
async function getJson(url) {
  const r = await fetch(url, {cache: 'no-cache', credentials: 'omit', mode: 'cors', signal: AbortSignal.timeout?.(10000)});
  if (!r.ok) throw new Error(url + ': HTTP ' + r.status);
  return r.json();
}
export async function readArt(base, grid, log) {
  if (!base || (typeof navigator !== 'undefined' && navigator.onLine === false)) return null;
  base = new URL(base, typeof location !== 'undefined' ? location.href : undefined).href;
  const [tiles, sat, old] = await Promise.all([getJson(base + 'tiles/manifest.json').catch(() => null), getJson(base + 'sat/meta.json').catch(() => null),
    getJson(base + 'manifest.json').catch(() => null)]);
  let a = tiles ? parseArt(tiles, base + 'tiles/manifest.json', grid) : null;
  if (!a && old) a = parseArt(old, base + 'manifest.json', grid);
  const s = sat ? parseSat(sat, base + 'sat/meta.json') : null;
  if (s) a = a || {base, overview: new Map(), near: new Map(), sat: null, format: ''};
  if (a && s) a.sat = s;
  if (!a) log?.('map art: using the bundled map (no manifest at ' + base + ')');
  return a;
}
// a GLB worth handing to the loader: the glTF 2 binary container, a sane size, and only extensions three.js reads
// without a decoder (no Draco, no meshopt, no KTX2: those need WebAssembly)
const GLB_EXT_OK = new Set(['KHR_mesh_quantization', 'KHR_texture_transform', 'KHR_materials_unlit']);
export function checkGlb(buf, max = 48 << 20) {
  if (buf.byteLength < 20 || buf.byteLength > max) throw new Error('glb: bad size');
  const dv = new DataView(buf);
  if (dv.getUint32(0, true) !== 0x46546c67 || dv.getUint32(4, true) !== 2) throw new Error('glb: not glTF 2');
  const n = dv.getUint32(12, true);
  if (dv.getUint32(16, true) !== 0x4e4f534a || 20 + n > buf.byteLength) throw new Error('glb: no JSON');
  const j = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, n)));
  for (const e of j.extensionsRequired || []) if (!GLB_EXT_OK.has(e)) throw new Error('glb: needs ' + e);
  return j;
}

