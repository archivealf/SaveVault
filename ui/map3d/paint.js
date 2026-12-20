// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Leonida 3D map: the ground's picture, painted on a 2D canvas for any part of the map, in either style and by day
// or night. The 3D map lays it on its terrain (the whole map once, and the part round the camera again, sharper); the
// flat map (no WebGL) draws it in tiles.
//   Map      the game's own pause-map shapes (minimap.bin, the Map and Night looks): the land by kind, the shallow sea,
//            rivers and canals, the buildings and every road at its real width, white with outlines and warm motorways;
//            the same shapes the game draws its map from, so nothing overlaps. Without minimap.bin, our older shapes
//            (gamemap.bin) and the road graph's lines (world.bin)
//   Terrain  our own relief picture (land.webp: water by depth, sand, grass, tree tops, roofs), with the roads on it
// Nothing here is a game picture: it is all drawn here from shapes and heights read from the game's data.
import {GM_KIND, MM_KIND} from './data.js';

// The Map look's palette: warm light land, water a soft blue that deepens offshore, woods and parks two greens, the
// buildings a shade darker than the land, the roads white with pale casings and the big roads warm (main, then
// motorway); Night the same in the dark. Road widths: their real width on the ground when zoomed in, never thinner
// than px CSS pixels (wider for the bigger roads), and each class shown only up to far metres a pixel.
export const PAL = {
  deep: '#78b2d4', depth: ['#7fb8d7', '#87bfdb', '#90c5df', '#99cbe3', '#a2d1e7', '#aad6ea', '#b2daec'], land: '#f2f0ea', sand: '#f3e9cf', wild: '#e1ead6',
  park: '#cde7c4', block: '#e2ddd3', blockEdge: '#cdc6b8', blockSide: '#d3ccbf',
};
export const PAL_NIGHT = {
  deep: '#0a1220', depth: ['#0b1424', '#0c1627', '#0d182a', '#0e1a2e', '#101d32', '#112036', '#13233b'], land: '#1b202b', sand: '#222632', wild: '#19231f',
  park: '#1a2b25', block: '#2f3647', blockEdge: '#3a4357', blockSide: '#272e3d',
  roads: {track: {fill: '#2b303b'}, rail: {fill: '#3a4050'}, minor: {fill: '#2a3040', edge: null}, street: {fill: '#353d51', edge: '#171b25'},
    main: {fill: '#4d5670', edge: '#161a24'}, motorway: {fill: '#a37a45', edge: '#3a2a14'}},
};
// The Map and Night looks from the game's own pause-map shapes (minimap.bin, MM_KIND): the land by kind, the shallow sea,
// rivers and canals, runways, the buildings and every road at its real width, a road never thinner than px CSS pixels and
// each class shown up to far metres a pixel
export const MM_PAL = {
  sea: '#7db6d6', area: {shallow1: '#8fc3df', shallow2: '#a0cde6', water: '#93c6e1', rural: '#e8ecdd', farm: '#ecebd9', wetland: '#dce8d3',
    town: '#f2f0ea', sand: '#f3e9cf', park: '#cfe6c3', river: '#9ccbe5', runway: '#dcd8cd'},
  bld: '#dcd5c8', bldEdge: '#c7beae', bldSide: '#cbc2b2', rail: '#aaa49a',
  road: {minor: {w: 4, fill: '#ffffff', px: 0.6, far: 4}, street: {w: 6, fill: '#ffffff', edge: '#d8d1c3', px: 0.8, far: 9},
    main: {w: 9, fill: '#fff6d8', edge: '#e2cc95', px: 1.2, far: 30}, motorway: {w: 10, fill: '#fccf86', edge: '#d8a052', px: 1.8, far: Infinity}},
};
export const MM_PAL_NIGHT = {
  sea: '#0a1220', area: {shallow1: '#0d1829', shallow2: '#101d31', water: '#0e1a2d', rural: '#191e27', farm: '#1b1f28', wetland: '#172120',
    town: '#1d222e', sand: '#232631', park: '#182a24', river: '#12223a', runway: '#272c38'},
  bld: '#2e3546', bldEdge: '#3b4458', bldSide: '#242a37', rail: '#4a5063',
  road: {minor: {w: 4, fill: '#2c3343', px: 0.6, far: 4}, street: {w: 6, fill: '#38415a', edge: '#141821', px: 0.8, far: 9},
    main: {w: 9, fill: '#4f5a77', edge: '#141821', px: 1.2, far: 30}, motorway: {w: 10, fill: '#a8793f', edge: '#38270f', px: 1.8, far: Infinity}},
};
const MM_AREAS = ['shallow1', 'shallow2', 'water', 'rural', 'farm', 'wetland', 'town', 'sand', 'park', 'river', 'runway'];
const MM_ROADS = ['minor', 'street', 'main', 'motorway'];
function polysPath(layer) {
  if (layer.path) return layer.path;
  const p = new Path2D();
  for (const rings of layer.polys) for (const r of rings) {
    p.moveTo(r[0], r[1]);
    for (let j = 2; j < r.length; j += 2) p.lineTo(r[j], r[j + 1]);
    p.closePath();
  }
  return (layer.path = p);
}
// the game's map shapes in the box q, the transform already world metres; one: metres a CSS pixel
function paintMinimap(ctx, mm, q, one, night, blocks) {
  const pal = night ? MM_PAL_NIGHT : MM_PAL, sq = [];
  for (const s of mm.squares.values()) if (hits(s.box, q, 8)) sq.push(s);
  for (const name of MM_AREAS) {
    ctx.fillStyle = pal.area[name];
    for (const s of sq) { const L = s.kinds.get(MM_KIND[name]); if (L && hits(L.box, q, 2)) ctx.fill(polysPath(L), 'evenodd'); }
  }
  // the buildings: flat, a hairline edge close in; a faint texture far out; none at the overview
  if (blocks !== false && one < 12) {
    ctx.fillStyle = pal.bld; ctx.strokeStyle = pal.bldEdge; ctx.lineWidth = Math.min(one * 0.9, 0.8);
    ctx.globalAlpha = one > 6 ? 0.55 : 1;
    for (const s of sq) {
      const L = s.bld;
      if (!L || !hits(L.box, q, 2)) continue;
      const p = polysPath(L);
      ctx.fill(p, 'nonzero');
      if (one < 1.2) ctx.stroke(p);
    }
    ctx.globalAlpha = 1;
  }
  // the roads at their real width: every casing, then every fill, the small roads first (crossings join); far out, an
  // outline of the fill colour keeps a road px CSS pixels wide
  const shown = MM_ROADS.filter(k => one <= pal.road[k].far);
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  for (const pass of ['edge', 'fill']) for (const k of shown) {
    const st = pal.road[k], code = MM_KIND[k];
    if (pass === 'edge' && (!st.edge || one > 3)) continue;
    const grow = Math.max(0, st.px * one - st.w);                 // how much wider than its own width it must be drawn
    for (const s of sq) {
      const L = s.kinds.get(code);
      if (!L || !hits(L.box, q, 12)) continue;
      const p = polysPath(L);
      if (pass === 'edge') { ctx.strokeStyle = st.edge; ctx.lineWidth = Math.max(one * 1.1, 0.5) + grow; ctx.stroke(p); continue; }
      ctx.fillStyle = st.fill; ctx.fill(p, 'nonzero');
      if (grow > 0) { ctx.strokeStyle = st.fill; ctx.lineWidth = grow; ctx.stroke(p); }
    }
  }
  if (one <= 20) {
    ctx.fillStyle = pal.rail;
    for (const s of sq) { const L = s.kinds.get(MM_KIND.rail); if (L && hits(L.box, q, 2)) { const p = polysPath(L); ctx.fill(p, 'nonzero'); if (one > 1.5) { ctx.strokeStyle = pal.rail; ctx.lineWidth = Math.min(one * 0.8, 3); ctx.stroke(p); } } }
  }
}
// roads: metres wide, the fewest CSS pixels, the fill, the outline, shown up to this many metres a pixel, dashed
const RS = {
  track: {w: 3, px: 0.7, fill: '#e4dbc6', far: 4, dash: [5, 4]},
  rail: {w: 2.5, px: 0.9, fill: '#b9b3aa', far: 20, dash: [8, 5]},
  minor: {w: 4.5, px: 0.6, fill: '#ffffff', edge: null, far: 3.2},
  street: {w: 6, px: 0.9, fill: '#ffffff', edge: '#dcd6ca', far: 9},
  main: {w: 8, px: 1.3, fill: '#fff7dc', edge: '#e6d3a0', far: 30},
  motorway: {w: 11, px: 2, fill: '#fcd08a', edge: '#dba659', far: Infinity},
};
// the Terrain style's roads: thinner, over the picture
const RS_TERRAIN = {
  track: {fill: 'rgba(222,206,170,0.8)'}, rail: {fill: 'rgba(70,64,58,0.9)'}, minor: {fill: 'rgba(240,236,226,0.85)', edge: null},
  street: {fill: '#f3f0e8', edge: 'rgba(60,56,50,0.35)'}, main: {fill: '#fffaf0', edge: 'rgba(60,56,50,0.5)'}, motorway: {fill: '#f6c75a', edge: '#8f6418'},
};
const RS_TERRAIN_NIGHT = {
  track: {fill: 'rgba(90,80,60,0.6)'}, rail: {fill: 'rgba(120,110,100,0.7)'}, minor: {fill: 'rgba(150,130,90,0.55)', edge: null},
  street: {fill: 'rgba(214,170,96,0.8)', edge: null}, main: {fill: '#e9b45c', edge: 'rgba(0,0,0,0.5)'}, motorway: {fill: '#ffc861', edge: '#3a2508'},
};
export const ROAD_ORDER = ['track', 'rail', 'minor', 'street', 'main', 'motorway'];
const PAD = 24;

function grow(b, x, y) { if (x < b[0]) b[0] = x; if (x > b[2]) b[2] = x; if (y < b[1]) b[1] = y; if (y > b[3]) b[3] = y; }
const hits = (b, q, m = 0) => b[0] - m <= q[2] && b[2] + m >= q[0] && b[1] - m <= q[3] && b[3] + m >= q[1];

// the roads cut into squares of cm metres (a line goes on in the next square as a new piece)
export function prepareRoads(world, xMin, yMax, cm = 1024) {
  const key = (x, y) => Math.floor((yMax - y) / cm) * 4096 + Math.floor((x - xMin) / cm), roads = {};
  for (const kind of ROAD_ORDER) {
    const sq = new Map();
    for (const L of world.roads[kind] || []) {
      const m = L.length / 3;
      let cur = null, curKey = -1;
      for (let k = 1; k < m; k++) {
        const ax = L[3 * k - 3], ay = L[3 * k - 2], bx = L[3 * k], by = L[3 * k + 1], kk = key((ax + bx) / 2, (ay + by) / 2);
        if (kk !== curKey) {
          let s = sq.get(kk);
          if (!s) sq.set(kk, s = {pts: [], box: [Infinity, Infinity, -Infinity, -Infinity], path: null});
          cur = s; curKey = kk;
          s.pts.push(NaN, NaN, ax, ay);
          grow(s.box, ax, ay);
        }
        cur.pts.push(bx, by);
        grow(cur.box, bx, by);
      }
    }
    roads[kind] = [...sq.values()];
  }
  return roads;
}
// a ring's corners rounded off: corner cutting (Chaikin) three times, each cut at most CUT_M metres from the corner, so
// the 8 m steps the shapes were traced on become smooth curves while long straight edges (a chunk's own edge, which
// its neighbour overlaps) keep their ends where they were
const CUT_M = 5, SIMPLIFY_M = 4.5;
// Douglas-Peucker on a closed ring (x, y pairs): the points within tol metres of the line they sit between go
function simplifyRing(r, tol) {
  const n = r.length / 2;
  if (n < 8) return r;
  // split at the point farthest from the first, then simplify both halves
  let far = 0, fd = -1;
  for (let i = 1; i < n; i++) { const d = (r[2 * i] - r[0]) ** 2 + (r[2 * i + 1] - r[1]) ** 2; if (d > fd) { fd = d; far = i; } }
  const keep = new Uint8Array(n);
  keep[0] = keep[far] = 1;
  const stack = [[0, far], [far, n]];
  while (stack.length) {
    const [i0, i1] = stack.pop(), j1 = i1 % n;
    const ax = r[2 * i0], ay = r[2 * i0 + 1], bx = r[2 * j1], by = r[2 * j1 + 1], dx = bx - ax, dy = by - ay, L = Math.hypot(dx, dy) || 1e-9;
    let best = -1, bd = tol;
    for (let i = i0 + 1; i < i1; i++) { const d = Math.abs((r[2 * i] - ax) * dy - (r[2 * i + 1] - ay) * dx) / L; if (d > bd) { bd = d; best = i; } }
    if (best >= 0) { keep[best] = 1; stack.push([i0, best], [best, i1]); }
  }
  let m = 0;
  for (let i = 0; i < n; i++) m += keep[i];
  if (m < 4) return r;
  const out = new Float32Array(2 * m);
  for (let i = 0, k = 0; i < n; i++) if (keep[i]) { out[k++] = r[2 * i]; out[k++] = r[2 * i + 1]; }
  return out;
}
export function smoothRing(r, rounds = 3) {
  let a = simplifyRing(r, SIMPLIFY_M);
  for (let k = 0; k < rounds; k++) {
    const n = a.length / 2, out = new Float32Array(4 * n);
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, ax = a[2 * i], ay = a[2 * i + 1], bx = a[2 * j], by = a[2 * j + 1];
      const len = Math.hypot(bx - ax, by - ay) || 1, f = Math.min(0.25, CUT_M / len);
      out[4 * i] = ax + (bx - ax) * f; out[4 * i + 1] = ay + (by - ay) * f;
      out[4 * i + 2] = bx - (bx - ax) * f; out[4 * i + 3] = by - (by - ay) * f;
    }
    a = out;
  }
  return a;
}
function areaPath(c) {
  if (c.path) return c.path;
  const p = new Path2D();
  for (const s of c.shapes) for (const r0 of s) {
    const r = r0.length >= 6 ? smoothRing(r0) : r0;
    p.moveTo(r[0], r[1]);
    for (let j = 2; j < r.length; j += 2) p.lineTo(r[j], r[j + 1]);
    p.closePath();
  }
  return (c.path = p);
}
function roadPath(s) {
  if (s.path) return s.path;
  const p = new Path2D(), a = s.pts;
  for (let j = 0; j < a.length; j += 2) {
    if (Number.isNaN(a[j])) { p.moveTo(a[j + 2], a[j + 3]); j += 2; } else p.lineTo(a[j], a[j + 1]);
  }
  return (s.path = p);
}

// paint(ctx, P, x0, y1, mpp, w, h, px, look): the box from x0 (west), y1 (north), mpp metres a canvas pixel, w x h
// pixels; px canvas pixels a CSS pixel; look {style: 'map' | 'terrain', night, blocks (false: no building blocks)}.
// P: {game (gamemap.bin, the Map style), land (the relief picture and its box, the Terrain style), roads}
export function paint(ctx, P, x0, y1, mpp, w, h, px = 1, look = {}) {
  const night = !!look.night, terrain = look.style === 'terrain' && P.land;
  const pal = night ? PAL_NIGHT : PAL;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.globalAlpha = 1;
  ctx.filter = 'none';
  ctx.fillStyle = terrain ? (night ? '#08101c' : '#174a7c') : pal.deep;
  ctx.fillRect(0, 0, w, h);
  const q = [x0, y1 - h * mpp, x0 + w * mpp, y1], one = mpp / px;
  if (look.style === 'terrain' && P.sat) {                // the map art's picture: the roads are in it
    ctx.fillStyle = look.night ? '#08101c' : P.sat.S.sea;
    ctx.fillRect(0, 0, w, h);
    if (P.land) {                                       // our relief under it, so land never shows as sea while tiles come
      const L = P.land, k = L.img.width / (L.xMax - L.xMin);
      try { ctx.drawImage(L.img, (x0 - L.xMin) * k, (L.yMax - y1) * k, w * mpp * k, h * mpp * k, 0, 0, w, h); } catch { /* off the picture */ }
    }
    const done = P.sat.draw(ctx, x0, y1, mpp, w, h, look.satBias ?? 0.4);
    if (look.night) { ctx.globalCompositeOperation = 'multiply'; ctx.fillStyle = '#3a4a6e'; ctx.fillRect(0, 0, w, h); ctx.globalCompositeOperation = 'source-over'; }
    return done;
  }
  if (terrain) {
    const L = P.land, img = L.img, k = img.width / (L.xMax - L.xMin);
    const sx = (x0 - L.xMin) * k, sy = (L.yMax - y1) * k, sw = w * mpp * k, sh = h * mpp * k;
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
    if (night) ctx.filter = 'brightness(0.42) saturate(0.6) hue-rotate(-12deg)';
    try { ctx.drawImage(img, sx, sy, sw, sh, 0, 0, w, h); } catch { /* the box is off the picture */ }
    ctx.filter = 'none';
  }
  ctx.setTransform(1 / mpp, 0, 0, -1 / mpp, -x0 / mpp, y1 / mpp);
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  if (!terrain && P.mm) {                                // the game's own map shapes (the Map and Night looks)
    ctx.fillStyle = (night ? MM_PAL_NIGHT : MM_PAL).sea;
    ctx.fillRect(x0, y1 - h * mpp, w * mpp, h * mpp);
    paintMinimap(ctx, P.mm, q, one, night, look.blocks);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    return;
  }
  if (!terrain && P.game) for (const L of P.game.layers) {
    if (L.kind >= GM_KIND.building) {
      if (L.kind !== GM_KIND.building || look.blocks === false || one > 30) continue;
      ctx.fillStyle = pal.block; ctx.strokeStyle = pal.blockEdge; ctx.lineWidth = Math.min(one * 0.8, 1.2);
      for (const c of L.chunks) if (hits(c.box, q, 2)) { const p = areaPath(c); ctx.fill(p, 'evenodd'); if (one < 3) ctx.stroke(p); }
      continue;
    }
    ctx.fillStyle = L.kind < GM_KIND.land ? pal.depth[L.kind - GM_KIND.depth] || pal.deep
      : {[GM_KIND.land]: pal.land, [GM_KIND.sand]: pal.sand, [GM_KIND.wild]: pal.wild, [GM_KIND.park]: pal.park}[L.kind] || pal.land;
    for (const c of L.chunks) if (hits(c.box, q, PAD)) ctx.fill(areaPath(c), 'evenodd');
  }
  // the roads: every outline, then every fill, the minor ones first, so crossings join
  if (P.roads) {
    const over = terrain ? (night ? RS_TERRAIN_NIGHT : RS_TERRAIN) : pal.roads;
    const shown = ROAD_ORDER.filter(k => one <= RS[k].far * (terrain ? 0.6 : 1) && P.roads[k]?.length);
    for (const pass of ['edge', 'fill']) for (const k of shown) {
      const st = over ? {...RS[k], ...over[k]} : RS[k];
      if (pass === 'edge' && !st.edge) continue;
      // fill: its width on the ground, at least px CSS pixels; casing: a pixel and a bit either side (none when tiny)
      const wFill = Math.max(st.w * (terrain ? 0.8 : 1), st.px * one), wEdge = wFill + Math.max(st.w * 0.18, (wFill / one > 1.6 ? 1.2 : 0.8) * one);
      ctx.lineWidth = pass === 'edge' ? wEdge : wFill;
      ctx.strokeStyle = pass === 'edge' ? st.edge : st.fill;
      ctx.setLineDash(st.dash && pass === 'fill' ? st.dash.map(v => v * Math.max(one, 1)) : []);
      ctx.lineCap = st.dash ? 'butt' : 'round';
      for (const s of P.roads[k]) if (hits(s.box, q, 20)) ctx.stroke(roadPath(s));
    }
    ctx.setLineDash([]);
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}
// the sky and sea colours behind the map, per look
export function backdrop(look) {
  if (look.style === 'terrain') return look.night ? {sky: '#070b14', sea: '#08101c', haze: '#0b1424'} : {sky: '#a9c9e2', sea: '#174a7c', haze: '#b9d3e6'};
  return look.night ? {sky: '#070b14', sea: PAL_NIGHT.deep, haze: '#0c1422'} : {sky: '#cfe6f2', sea: PAL.deep, haze: '#dcebf3'};
}

// The map art's top-down picture (data.js parseSat): createSat(S, onLoad) -> {draw(ctx, x0, y1, mpp, w, h): true when
// every tile it wanted was there}. Draws on ctx in its own pixels (no transform) the box from x0 (west), y1 (north) at mpp
// metres a pixel: the pyramid level whose pixels are as fine as the canvas's, each tile drawn when it has come, the
// nearest coarser one standing in meanwhile; a tile that isn't there (open sea) leaves the sea colour. Tiles load a few
// at a time, nearest the middle first, and the least used are let go; onLoad() runs as each one comes.
export function createSat(S, onLoad, keep = 320) {
  const cache = new Map();
  let flight = 0;
  const queue = [];
  function want(z, x, y, pri) {
    const key = z + '/' + x + '/' + y;
    let t = cache.get(key);
    if (t) { t.used = performance.now(); return t.st === 2 && t.img?.width ? t : null; }
    cache.set(key, t = {st: 0, img: null, used: performance.now(), z, x, y, pri});
    queue.push(t);
    return null;
  }
  function pump() {
    queue.sort((a, b) => a.z - b.z || a.pri - b.pri);
    while (flight < 8 && queue.length) {
      const t = queue.shift();
      if (t.st !== 0) continue;
      t.st = 1; flight++;
      const yi = S.southFirst ? 2 ** t.z - 1 - t.y : t.y;
      fetch(S.path.replace('{z}', t.z).replace('{x}', t.x).replace('{y}', yi), {credentials: 'omit', mode: 'cors', cache: 'force-cache'})
        .then(r => { if (r.status === 404) { t.sea = true; throw new Error('none'); } if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
        .then(b => createImageBitmap(b))
        .then(img => { t.img = img; t.st = 2; }, () => {
          // no tile there is the open sea; a download cut short is tried again a little later
          if (t.sea || (t.tries = (t.tries || 0) + 1) > 4) { t.st = 3; return; }
          t.st = 4;
          setTimeout(() => { if (cache.get(t.z + '/' + t.x + '/' + t.y) === t) { t.st = 0; queue.push(t); pump(); } }, 1500 * t.tries);
        })
        .finally(() => { flight--; if (t.st === 2 || t.st === 3) onLoad?.(t); pump(); });
    }
    if (cache.size > keep) {
      const now = performance.now();
      const old = [...cache.values()].filter(t => t.st >= 2 && now - t.used > 3000).sort((a, b) => a.used - b.used).slice(0, cache.size - keep);
      for (const t of old) { cache.delete(t.z + '/' + t.x + '/' + t.y); t.st = 5; t.img?.close?.(); t.img = null; }
    }
  }
  // where tile t goes on a canvas drawn by draw() with x0, y1, mpp: [dx, dy, size] in its pixels
  const place = (t, x0, y1, mpp) => { const ts = (S.box[2] - S.box[0]) / 2 ** t.z; return [(S.box[0] + t.x * ts - x0) / mpp, (y1 - (S.box[3] - t.y * ts)) / mpp, ts / mpp + 0.6]; };
  const api = {
    S, z: null, place,
    peek(z, x, y) { const t = cache.get(z + '/' + x + '/' + y); return t && t.st === 2 && t.img?.width ? t : null; },
    draw(ctx, x0, y1, mpp, w, h, bias = 0.4) {
      const side = S.box[2] - S.box[0];
      const z = Math.max(S.zmin, Math.min(S.zmax, Math.ceil(Math.log2(side / (S.tile * mpp)) + bias)));   // never coarser than the screen
      const n = 2 ** z, ts = side / n, px = ts / mpp;
      api.z = z;
      const c0 = Math.max(0, Math.floor((x0 - S.box[0]) / ts)), c1 = Math.min(n - 1, Math.floor((x0 + w * mpp - S.box[0]) / ts));
      const r0 = Math.max(0, Math.floor((S.box[3] - y1) / ts)), r1 = Math.min(n - 1, Math.floor((S.box[3] - (y1 - h * mpp)) / ts));
      const cx = (c0 + c1) / 2, cy = (r0 + r1) / 2;
      let done = true;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
        const dx = (S.box[0] + c * ts - x0) / mpp, dy = (y1 - (S.box[3] - r * ts)) / mpp;
        const t = want(z, c, r, Math.hypot(c - cx, r - cy));
        if (t) { ctx.drawImage(t.img, dx, dy, px + 0.6, px + 0.6); continue; }
        if (cache.get(z + '/' + c + '/' + r)?.st === 3) { ctx.fillStyle = S.sea; ctx.fillRect(dx, dy, px + 0.6, px + 0.6); continue; }   // none there: the sea
        done = false;
        const za = Math.max(S.zmin, Math.min(z - 1, 2));  // a coarse stand-in, asked for first (the queue goes coarse first),
        if (za < z) want(za, c >> (z - za), r >> (z - za), 0);   // so a gap is never another picture
        for (let up = 1; up <= 6 && z - up >= S.zmin; up++) {
          const f = 2 ** up, pc = Math.floor(c / f), pr = Math.floor(r / f), p = cache.get((z - up) + '/' + pc + '/' + pr);
          if (!p || p.st !== 2 || !p.img?.width) continue;
          const m = p.img.width / f;
          ctx.drawImage(p.img, (c - pc * f) * m, (r - pr * f) * m, m, m, dx, dy, px + 0.6, px + 0.6);
          break;
        }
      }
      pump();
      return done;
    },
    dispose() { for (const t of cache.values()) t.img?.close?.(); cache.clear(); queue.length = 0; },
  };
  return api;
}
