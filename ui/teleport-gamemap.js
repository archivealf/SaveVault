// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Teleport tab's "Game map" views (an ES module, loaded by teleport-map.js when one is chosen): Leonida drawn in
// the style of the game's pause-menu map. Light grey land, turquoise water that deepens away from the shore, green
// parks, white streets and pale yellow highways with outlines, light blue-grey building blocks and the place names.
//
// The data: ui/map/gamemap.bin.gz (tools/gen_teleportmap.py, GAMEMAP): the water's depth bands, the land, sand, woods
// and parks, and the building blocks at six heights, as shapes filed by 1 km square; the roads come from world.bin.
// Nothing in it is a game picture: it is all drawn here from shapes made from the game's height data.
//
// createGameMap(host, D, opts) with opts.view 'game2d' (flat, top down: a canvas drawn in tiles, sharp at any zoom),
// 'dark' (the same, in a calm dark palette: the Teleport tab's default since 1.53.0, under the places from GTAVIMap) or
// 'game3d' (three.js: the same drawing as the ground, the blocks raised a little, a tilted camera). It returns the
// same controller as teleport-map.js's createMap: {mode, setMarker, setNow, setSpots, view, zoom, centre, keepInView,
// step, where, project, redraw, resize, dispose}. opts.onFrame() runs after each drawing (the places are drawn then) and
// opts.onTap(px, py) first on a click or tap: true means it was a place and the map does nothing more.

import {shell, keys, clicks, groundBounds, reduceMotion} from './teleport-map.js';

// ------------------------------------------------------------------------------------------------------------ data
// gamemap.bin (tools/gen_teleportmap.py, gm_pack): 'SGGM', u16 version 1, i32 x_min, y_max, u16 chunk metres, u8 layer
// count; per layer u8 kind, u32 chunk count, then per chunk u16 row, u16 column, u32 shape count, u16 rings per shape,
// u16 points per ring, then i16 dx, dy per point (metres, from the one before; the first from the chunk's corner)
export const GM_KIND = {depth: 1, land: 10, sand: 11, wild: 12, park: 13, building: 20};
export function parseGameMap(buf) {
  if (String.fromCharCode(...new Uint8Array(buf, 0, 4)) !== 'SGGM') throw new Error('game map: not SGGM');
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

export async function loadGameMap(D) {
  if (D.game) return D.game;
  const r = await fetch(D.base + 'gamemap.bin.gz', {cache: 'no-store'});
  if (!r.ok) throw new Error('gamemap.bin.gz: HTTP ' + r.status);
  let buf = await r.arrayBuffer();
  const b = new Uint8Array(buf);
  if (b[0] === 0x1f && b[1] === 0x8b) buf = await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  D.game = prepare(parseGameMap(buf), D);
  return D.game;
}

// ------------------------------------------------------------------------------------------------------- the look
// The pause map's palette (from the owner's screenshots of the game's map, a little lighter: those are dimmed by the
// menu): water deepening from a light turquoise at the shore to a teal blue, grey-white land, blue-grey blocks
export const PAL = {
  deep: '#2a7b9c', depth: ['#2e84a4', '#338dac', '#3897b4', '#3fa2bd', '#47acc6', '#51b6ce', '#5fc0d5'], land: '#d3d7dc', sand: '#dedbcf', wild: '#c8d4c5',
  park: '#68ad85', block: '#a5b6cc', blockEdge: '#8a9db8', roof: ['#b4c3d6', '#adbdd2', '#a6b7cd', '#9fb1c9', '#99acc5', '#93a7c1'],
  wall: '#8497b3',
};
// the dark palette ('dark' view): night-blue water, slate land, muted parks and blocks, quiet roads with amber highways
export const PAL_DARK = {
  deep: '#0a1322', depth: ['#0c1728', '#0e1b2e', '#101f34', '#12233a', '#142740', '#172c47', '#1a324f'], land: '#1c212d', sand: '#252a33', wild: '#1a2723',
  park: '#1d3529', block: '#272e3d', blockEdge: '#323a4c',
  roads: {track: {fill: '#343a46'}, rail: {fill: '#4a5060'}, minor: {fill: '#2e3442', edge: null}, street: {fill: '#384052', edge: null},
    main: {fill: '#4a536b', edge: '#151923'}, motorway: {fill: '#86703f', edge: '#2a2519'}},
};
// roads: metres wide, the fewest CSS pixels, the fill, the outline, shown up to this many metres a pixel, dashed
const RS = {
  track: {w: 3, px: 0.8, fill: '#e6e0cf', far: 5, dash: [6, 5]},
  rail: {w: 2.5, px: 1, fill: '#a7aeb8', far: 24, dash: [9, 5]},
  minor: {w: 5, px: 0.9, fill: '#eef0f2', edge: '#b9c0c8', far: 4},
  street: {w: 7, px: 1.2, fill: '#f4f5f7', edge: '#b0b8c1', far: 10},
  main: {w: 10, px: 1.5, fill: '#f7f8f9', edge: '#a4adb8', far: 30},
  motorway: {w: 12, px: 2.2, fill: '#efe3a8', edge: '#b8a868', far: Infinity},
};
const PAL_LIGHT = PAL;
const ROAD_ORDER = ['track', 'rail', 'minor', 'street', 'main', 'motorway'];
const PAD = 24;                                            // metres a chunk's area shapes reach past its square

// the roads cut into 1 km squares (a line runs on into the next square as a new piece), each square's pieces one path
function prepare(G, D) {
  const cm = G.chunkM, key = (x, y) => Math.floor((G.yMax - y) / cm) * 4096 + Math.floor((x - G.xMin) / cm);
  G.roads = {};
  for (const kind of ROAD_ORDER) {
    const sq = new Map();
    for (const L of D.world.roads[kind] || []) {
      const m = L.length / 3;
      let cur = null, curKey = -1;
      for (let k = 1; k < m; k++) {
        const ax = L[3 * k - 3], ay = L[3 * k - 2], bx = L[3 * k], by = L[3 * k + 1], kk = key((ax + bx) / 2, (ay + by) / 2);
        if (kk !== curKey) {
          let s = sq.get(kk);
          if (!s) sq.set(kk, s = {pts: [], box: [Infinity, Infinity, -Infinity, -Infinity], path: null});
          cur = s; curKey = kk;
          s.pts.push(NaN, NaN, ax, ay);                 // NaN: a new piece
          grow(s.box, ax, ay);
        }
        cur.pts.push(bx, by);
        grow(cur.box, bx, by);
      }
    }
    G.roads[kind] = [...sq.values()];
  }
  G.blocks = new Map();                                  // the building blocks by square, every height (3D)
  for (const L of G.layers) if (L.kind >= GM_KIND.building) for (const c of L.chunks) {
    const k = c.cr * 4096 + c.cc;
    let b = G.blocks.get(k);
    if (!b) G.blocks.set(k, b = {list: [], box: [Infinity, Infinity, -Infinity, -Infinity], mesh: null, cx: G.xMin + (c.cc + 0.5) * cm, cy: G.yMax - (c.cr + 0.5) * cm});
    for (const s of c.shapes) b.list.push({level: L.kind - GM_KIND.building, rings: s});
    grow(b.box, c.box[0], c.box[1]); grow(b.box, c.box[2], c.box[3]);
  }
  return G;
}
function grow(b, x, y) { if (x < b[0]) b[0] = x; if (x > b[2]) b[2] = x; if (y < b[1]) b[1] = y; if (y > b[3]) b[3] = y; }
const hits = (b, q, m = 0) => b[0] - m <= q[2] && b[2] + m >= q[0] && b[1] - m <= q[3] && b[3] + m >= q[1];

function areaPath(c) {
  if (c.path) return c.path;
  const p = new Path2D();
  for (const s of c.shapes) for (const r of s) {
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

// Draws the map into ctx: the world box from x0 (west) and y1 (north), mpp metres a canvas pixel, w x h pixels; px:
// canvas pixels to a CSS pixel (the fewest-pixel widths). opt.blocks false leaves the buildings out (3D raises them).
export function drawRegion(ctx, G, x0, y1, mpp, w, h, px = 1, opt = {}) {
  const PAL = opt.pal || PAL_LIGHT;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = PAL.deep;
  ctx.fillRect(0, 0, w, h);
  ctx.setTransform(1 / mpp, 0, 0, -1 / mpp, -x0 / mpp, y1 / mpp);
  const q = [x0, y1 - h * mpp, x0 + w * mpp, y1], one = mpp / px;   // one: a CSS pixel in metres
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  for (const L of G.layers) {
    if (L.kind >= GM_KIND.building) {
      if (L.kind !== GM_KIND.building || opt.blocks === false || one > 30) continue;
      ctx.fillStyle = PAL.block;
      ctx.strokeStyle = PAL.blockEdge;
      ctx.lineWidth = Math.min(one * 0.8, 1.2);
      for (const c of L.chunks) if (hits(c.box, q, 2)) {
        const p = areaPath(c);
        ctx.fill(p, 'evenodd');
        if (one < 3) ctx.stroke(p);
      }
      continue;
    }
    ctx.fillStyle = L.kind < GM_KIND.land ? PAL.depth[L.kind - GM_KIND.depth] || PAL.deep
      : {[GM_KIND.land]: PAL.land, [GM_KIND.sand]: PAL.sand, [GM_KIND.wild]: PAL.wild, [GM_KIND.park]: PAL.park}[L.kind] || PAL.land;
    for (const c of L.chunks) if (hits(c.box, q, PAD)) ctx.fill(areaPath(c), 'evenodd');
  }
  // the roads: every outline, then every fill, the minor ones first, so crossings join
  const shown = ROAD_ORDER.filter(k => one <= RS[k].far && G.roads[k]?.length);
  for (const pass of ['edge', 'fill']) for (const k of shown) {
    const st = PAL.roads ? {...RS[k], ...PAL.roads[k]} : RS[k];
    if (pass === 'edge' && !st.edge) continue;
    const wFill = Math.max(st.w, st.px * one), wEdge = wFill + Math.max(2.2, 1.3 * one);
    ctx.lineWidth = pass === 'edge' ? wEdge : wFill;
    ctx.strokeStyle = pass === 'edge' ? st.edge : st.fill;
    ctx.setLineDash(st.dash && pass === 'fill' ? st.dash.map(v => v * Math.max(one, 1)) : []);
    ctx.lineCap = st.dash ? 'butt' : 'round';
    for (const s of G.roads[k]) if (hits(s.box, q, 20)) ctx.stroke(roadPath(s));
  }
  ctx.setLineDash([]);
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}

// the place names, as page elements over the map: placed, kept apart, and shown by zoom (metres a CSS pixel)
const PLACE_RANGE = {county: [7, Infinity], town: [1.1, 40], area: [0.5, 12]};
function placeNames(tags, places) {
  const rank = {town: 0, county: 1, area: 2};
  return [...(places || [])].sort((a, b) => (rank[a.kind] ?? 3) - (rank[b.kind] ?? 3)).map(a => {
    const s = document.createElement('span');
    s.className = 'tpm-place tpm-gplace k-' + a.kind;
    s.textContent = a.name;
    s.style.display = 'none';
    tags.append(s);
    return {el: s, a, w: 0, h: 0, on: false};
  });
}
function layoutNames(labels, k, w, h, toScreen) {
  const taken = [];
  for (const L of labels) {
    const [lo, hi] = PLACE_RANGE[L.a.kind] || [0, Infinity];
    let on = k >= lo && k <= hi, x = 0, y = 0;
    if (on) {
      [x, y] = toScreen(L.a.x, L.a.y);
      on = Number.isFinite(x) && x > -200 && x < w + 200 && y > -50 && y < h + 50;
    }
    if (on) {
      if (!L.w) { L.el.style.display = ''; L.w = L.el.offsetWidth; L.h = L.el.offsetHeight; L.on = true; }
      const box = [x - L.w / 2 - 6, y - L.h / 2 - 4, x + L.w / 2 + 6, y + L.h / 2 + 4];
      on = box[0] >= 0 && box[2] <= w && box[1] >= 0 && box[3] <= h && !taken.some(b => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1]);
      if (on) { taken.push(box); L.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%)`; }
    }
    if (on !== L.on) { L.el.style.display = on ? '' : 'none'; L.on = on; }
  }
}

// the marks, as page elements: the marker (a waypoint pin), where the save loads in now (the player's blip), the
// named spots (round icons)
function marksLayer(surface) {
  const layer = document.createElement('div');
  layer.className = 'tpm-layer';
  surface.append(layer);
  const make = cls => { const d = document.createElement('span'); d.className = cls; return d; };
  const pin = make('tpm-gpin'), now = make('tpm-gnow');
  pin.hidden = now.hidden = true;
  layer.append(now, pin);
  let spotEls = [];
  return {
    layer, pin, now,
    spots(list) {
      spotEls.forEach(e => e.remove());
      spotEls = list.map(s => make('tpm-gspot' + (s.kind === 'save' ? ' k-save' : '')));
      layer.prepend(...spotEls);
      return spotEls;
    },
  };
}
const put = (e, x, y) => { e.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`; };

export async function createGameMap(host, D, opts = {}) {
  const G = await loadGameMap(D);
  return opts.view === 'game3d' ? create3d(host, D, G, opts) : create2d(host, D, G, opts, opts.view === 'dark' ? PAL_DARK : null);
}

// -------------------------------------------------------------------------------------------------------------- 2D
// A canvas drawn in square tiles (256 CSS pixels, at the screen's pixel density), each zoom level twice the metres a
// pixel of the one before; a tile is drawn when first seen (a few each frame) and kept, so moving the map is only
// copying pictures. Until a tile is ready, the nearest coarser one stands in, scaled.
const TS = 256, ZMIN = -3, ZMAX = 6;
const keep = dpr => (dpr > 1.5 ? 64 : 160);              // tiles kept (a quarter or a whole megabyte each)
function create2d(host, D, G, opts, pal = null) {
  const B = groundBounds(D.ground), deep = (pal || PAL).deep;
  const {el, surface, tags} = shell(host, opts, opts.label || {role: 'map', name: 'Map'});
  el.classList.add('is-game');
  if (pal) el.classList.add('is-dark');
  const canvas = document.createElement('canvas');
  canvas.className = 'tpm-canvas';
  surface.append(canvas);
  const ctx = canvas.getContext('2d');
  const M = marksLayer(surface), labels = placeNames(tags, D.meta.places);
  let w = 0, h = 0, dpr = 1, cx = (B.x[0] + B.x[1]) / 2, cy = (B.y[0] + B.y[1]) / 2, k = 20;
  let marker = null, now = null, spots = [], spotEls = [], frame = 0, disposed = false;
  const tiles = new Map(), queue = [];
  const toScreen = (x, y) => [(x - cx) / k + w / 2, (cy - y) / k + h / 2];
  const toWorld = (px, py) => ({x: cx + (px - w / 2) * k, y: cy - (py - h / 2) * k});
  const level = () => Math.min(ZMAX, Math.max(ZMIN, Math.floor(Math.log2(k) + 0.35)));
  function tile(z, tx, ty) {
    const id = z + '/' + tx + '/' + ty;
    let t = tiles.get(id);
    if (t) { t.used = performance.now(); return t; }
    return null;
  }
  function makeTile(z, tx, ty) {
    const size = TS * 2 ** z, n = Math.round(TS * dpr), c = document.createElement('canvas');
    c.width = c.height = n;
    drawRegion(c.getContext('2d'), G, tx * size, -ty * size, size / n, n, n, n / TS, {pal});
    tiles.set(z + '/' + tx + '/' + ty, {c, used: performance.now()});
    if (tiles.size > keep(dpr)) {                         // the longest unused go
      const old = [...tiles.entries()].sort((a, b) => a[1].used - b[1].used).slice(0, tiles.size - keep(dpr));
      for (const [id] of old) tiles.delete(id);
    }
  }
  function draw() {
    frame = 0;
    if (!w || !h || disposed) return;
    const z = level(), size = TS * 2 ** z;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = deep;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
    const tx0 = Math.floor((cx - w / 2 * k) / size), tx1 = Math.floor((cx + w / 2 * k) / size);
    const ty0 = Math.floor(-(cy + h / 2 * k) / size), ty1 = Math.floor(-(cy - h / 2 * k) / size);
    const sx = x => Math.round(((x - cx) / k + w / 2) * dpr), sy = y => Math.round(((cy - y) / k + h / 2) * dpr);
    queue.length = 0;
    for (let ty = ty0; ty <= ty1; ty++) for (let tx = tx0; tx <= tx1; tx++) {
      const x0 = tx * size, y1 = -ty * size, dx = sx(x0), dy = sy(y1), dw = sx(x0 + size) - dx, dh = sy(y1 - size) - dy;
      const t = tile(z, tx, ty);
      if (t) { ctx.drawImage(t.c, dx, dy, dw, dh); continue; }
      queue.push([z, tx, ty, Math.hypot(x0 + size / 2 - cx, y1 - size / 2 - cy)]);
      for (let up = 1; up <= 4 && z + up <= ZMAX; up++) {   // a coarser tile meanwhile
        const f = 2 ** up, px = Math.floor(tx / f), py = Math.floor(ty / f), p = tile(z + up, px, py);
        if (!p) continue;
        const n = p.c.width / f;
        ctx.drawImage(p.c, (tx - px * f) * n, (ty - py * f) * n, n, n, dx, dy, dw, dh);
        break;
      }
    }
    // tiles not drawn yet: the nearest first, as many as fit in a few milliseconds, then the next frame
    if (queue.length) {
      queue.sort((a, b) => a[3] - b[3]);
      const t0 = performance.now();
      let made = 0;
      while (queue.length && (made === 0 || performance.now() - t0 < 14)) { const [z2, a, b] = queue.shift(); makeTile(z2, a, b); made++; }
      request();
    }
    // the marks and the names
    M.pin.hidden = !marker; if (marker) { put(M.pin, ...toScreen(marker.x, marker.y)); M.pin.classList.toggle('is-bad', !!marker.bad); }
    M.now.hidden = !now; if (now) put(M.now, ...toScreen(now.x, now.y));
    spotEls.forEach((e, i) => put(e, ...toScreen(spots[i].x, spots[i].y)));
    layoutNames(labels, k, w, h, toScreen);
    opts.onFrame?.();
  }
  const request = () => { if (!frame && !disposed) frame = requestAnimationFrame(draw); };
  const fitK = () => Math.max((B.x[1] - B.x[0]) / (w || 1), (B.y[1] - B.y[0]) / (h || 1)) * 0.92;
  const clamp = () => {
    cx = Math.min(B.x[1], Math.max(B.x[0], cx)); cy = Math.min(B.y[1], Math.max(B.y[0], cy));
    k = Math.min(fitK() * 1.6, Math.max(0.25, k));
  };
  function resize() {
    const r = surface.getBoundingClientRect(), first = !w;
    w = r.width; h = r.height;
    const d = Math.min(window.devicePixelRatio || 1, 2);
    if (d !== dpr) { dpr = d; tiles.clear(); }
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    if (first && w) {
      if (opts.start) { cx = opts.start.x; cy = opts.start.y; k = opts.start.span / (h || 1); } else k = fitK();
    }
    for (const L of labels) L.w = 0;
    clamp(); request();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(surface);
  let anim = null;
  function zoomAt(f, px, py) {
    const p = toWorld(px ?? w / 2, py ?? h / 2);
    k /= f; clamp();
    const q = toWorld(px ?? w / 2, py ?? h / 2);
    cx += p.x - q.x; cy += p.y - q.y; clamp(); request();
  }
  function glide(x, y, k1) {                             // a short move (none with reduced motion)
    if (reduceMotion()) { cx = x; cy = y; k = k1 ?? k; clamp(); request(); return; }
    const a = {x: cx, y: cy, k}, t0 = performance.now(), b = {x, y, k: k1 ?? k};
    cancelAnimationFrame(anim);
    const step = () => {
      const t = Math.min(1, (performance.now() - t0) / 380), e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      cx = a.x + (b.x - a.x) * e; cy = a.y + (b.y - a.y) * e; k = Math.exp(Math.log(a.k) + (Math.log(b.k) - Math.log(a.k)) * e);
      clamp(); draw();
      if (t < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  }
  // drag to move, two fingers or the wheel to zoom
  const ptrs = new Map();
  surface.addEventListener('pointerdown', e => { surface.setPointerCapture?.(e.pointerId); ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY}); cancelAnimationFrame(anim); });
  surface.addEventListener('pointermove', e => {
    const prev = ptrs.get(e.pointerId);
    if (!prev) return;
    if (ptrs.size === 1) { cx -= (e.clientX - prev.x) * k; cy += (e.clientY - prev.y) * k; ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY}); clamp(); request(); }
    else if (ptrs.size === 2) {
      const [a, b] = [...ptrs.values()], before = Math.hypot(a.x - b.x, a.y - b.y);
      ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY});
      const [c, d] = [...ptrs.values()], after = Math.hypot(c.x - d.x, c.y - d.y), r = surface.getBoundingClientRect();
      if (before > 0) zoomAt(after / before, (c.x + d.x) / 2 - r.left, (c.y + d.y) / 2 - r.top);
    }
  });
  const up = e => ptrs.delete(e.pointerId);
  surface.addEventListener('pointerup', up);
  surface.addEventListener('pointercancel', up);
  surface.addEventListener('wheel', e => {
    e.preventDefault();
    const r = surface.getBoundingClientRect();
    zoomAt(Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.0015)), e.clientX - r.left, e.clientY - r.top);
  }, {passive: false});
  clicks(surface, e => {
    const r = surface.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
    if (opts.onTap?.(px, py, e.pointerType)) return;
    let best = null, bd = 14;
    spots.forEach(s => { const [sx, sy] = toScreen(s.x, s.y), d = Math.hypot(sx - px, sy - py); if (d < bd) { bd = d; best = s; } });
    if (best) { opts.onSpot?.(best.id); return; }
    const p = toWorld(px, py);
    opts.onPick?.(p.x, p.y);
  });
  const ctl = {
    mode: pal ? 'dark' : 'game2d', el, surface,
    project: (x, y) => toScreen(x, y),
    redraw: () => request(),
    setMarker(m) { marker = m; request(); },
    setNow(p) { now = p; request(); },
    setSpots(list) { spots = list || []; spotEls = M.spots(spots); request(); },
    view(kind) {
      if (kind === 'now' && now) glide(now.x, now.y, Math.min(k, 2));
      else if (kind !== 'top') glide((B.x[0] + B.x[1]) / 2, (B.y[0] + B.y[1]) / 2, fitK());
    },
    zoom(f) { zoomAt(f); },
    centre(x, y, d) { glide(x, y, d && h ? Math.min(k, d / h) : k); },
    keepInView(x, y) { const [sx, sy] = toScreen(x, y); if (sx < w * 0.1 || sx > w * 0.9 || sy < h * 0.1 || sy > h * 0.9) glide(x, y); },
    look(x, y, span) { cx = x; cy = y; k = span / (h || 1); clamp(); request(); },
    where() { return {x: cx, y: cy, span: k * (h || 1)}; },
    step() { return Math.max(4, Math.round(k * 12)); },
    resize,
    frame() { draw(); return canvas; },
    dispose() { disposed = true; ro.disconnect(); cancelAnimationFrame(frame); cancelAnimationFrame(anim); tiles.clear(); el.remove(); },
  };
  keys(surface, ctl, opts);
  resize();
  return ctl;
}

// -------------------------------------------------------------------------------------------------------------- 3D
// The pause map's 3D mode: the same drawing as the 2D map laid flat as the ground (the whole map once, and the part
// round the camera again, sharper, whenever the camera settles somewhere new), the building blocks raised a little and
// softly lit, a tilted camera.
const LEVEL_H = [7, 15, 27, 44, 70, 105];                // metres each building layer stands (drawn GM_RAISE times)
const GM_RAISE = 0.6, BLOCKS_NEAR = 9000;
async function create3d(host, D, G, opts) {
  const THREE = await import('three');
  const {OrbitControls} = await import('three/addons/controls/OrbitControls.js');
  const B = groundBounds(D.ground), L = D.meta.land;
  const ox = Math.round((B.x[0] + B.x[1]) / 2), oy = Math.round((B.y[0] + B.y[1]) / 2);
  const S = (x, y, z = 0) => new THREE.Vector3(x - ox, z, -(y - oy));
  const W = v => ({x: v.x + ox, y: -v.z + oy});
  const {el, surface, tags} = shell(host, opts, opts.label || {role: 'map', name: 'Map'});
  el.classList.add('is-game');
  const renderer = new THREE.WebGLRenderer({antialias: true, powerPreference: 'low-power', preserveDrawingBuffer: !!opts.keepFrame});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.domElement.className = 'tpm-canvas';
  surface.append(renderer.domElement);
  const M = marksLayer(surface), labels = placeNames(tags, D.meta.places);
  const scene = new THREE.Scene();
  const deep = new THREE.Color(PAL.deep);
  scene.background = deep;
  scene.fog = new THREE.Fog(deep, 30000, 90000);
  const camera = new THREE.PerspectiveCamera(40, 1, 20, 200000);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8796ab, 2.0));
  const sun = new THREE.DirectionalLight(0xffffff, 1.1);
  sun.position.set(-0.5, 1.0, 0.65);                     // high in the south-west: the north and east faces a shade darker
  scene.add(sun);
  const small = Math.min(window.innerWidth, window.innerHeight) < 700;
  const maxTex = Math.min(renderer.capabilities.maxTextureSize, small ? 2048 : 4096);

  // the ground: the whole map once; a plane at sea level beyond it
  const texOf = c => { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); return t; };
  const sea = new THREE.Mesh(new THREE.PlaneGeometry(200000, 200000).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({color: deep}));
  sea.position.y = -0.5;
  scene.add(sea);
  const lw = L.xMax - L.xMin, lh = L.yMax - L.yMin, bm = Math.max(lw, lh) / maxTex;
  const baseC = document.createElement('canvas');
  baseC.width = Math.round(lw / bm); baseC.height = Math.round(lh / bm);
  drawRegion(baseC.getContext('2d'), G, L.xMin, L.yMax, bm, baseC.width, baseC.height, 1.4);
  const baseTex = texOf(baseC);
  const base = new THREE.Mesh(new THREE.PlaneGeometry(lw, lh).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({map: baseTex}));
  base.position.copy(S((L.xMin + L.xMax) / 2, (L.yMin + L.yMax) / 2, 0));
  scene.add(base);
  // the part round the camera, drawn again at the screen's sharpness
  const detC = document.createElement('canvas');
  detC.width = detC.height = small ? 1536 : 2048;
  const detTex = texOf(detC);
  const det = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({map: detTex, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4}));
  det.visible = false;
  scene.add(det);
  let detAt = null, detTimer = 0;
  function detail(force) {
    const t = W(controls.target), d = dist(), side = Math.min(18000, Math.max(900, d * 3.2));
    if (!force && detAt && Math.hypot(t.x - detAt.x, t.y - detAt.y) < detAt.side * 0.18 && side / detAt.side < 1.5 && detAt.side / side < 1.5) return;
    const x0 = t.x - side / 2, y1 = t.y + side / 2, mpp = side / detC.width;
    drawRegion(detC.getContext('2d'), G, x0, y1, mpp, detC.width, detC.height, 1.6, {});
    detTex.needsUpdate = true;
    det.scale.set(side, 1, side);
    det.position.copy(S(t.x, t.y, 0.3));
    det.visible = true;
    detAt = {x: t.x, y: t.y, side};
    request();
  }
  const detailSoon = () => { clearTimeout(detTimer); detTimer = setTimeout(() => detail(false), 140); };

  // the building blocks of each 1 km square near the camera: walls and a flat roof per block, each height its own
  const roofC = PAL.roof.map(c => new THREE.Color(c)), wallC = new THREE.Color(PAL.wall);
  function buildBlocks(sq) {
    const P = [], N = [], C = [], I = [];
    let v = 0;
    const vert = (x, y, z, nx, ny, nz, c) => { P.push(x - ox, z, -(y - oy)); N.push(nx, nz, -ny); C.push(c.r, c.g, c.b); return v++; };
    for (const {level, rings} of sq.list) {
      const top = LEVEL_H[level] * GM_RAISE, rc = roofC[level] || roofC[0];
      const outer = rings[0];
      let a = 0;
      for (let j = 0, n = outer.length / 2; j < n; j++) { const k = (j + 1) % n; a += outer[2 * j] * outer[2 * k + 1] - outer[2 * k] * outer[2 * j]; }
      const left = a > 0;                                // the block is on each ring's left (its outline runs anticlockwise)
      // the roof
      const contour = [], holes = [];
      for (let j = 0; j < outer.length; j += 2) contour.push(new THREE.Vector2(outer[j], outer[j + 1]));
      for (const r of rings.slice(1)) { const hh = []; for (let j = 0; j < r.length; j += 2) hh.push(new THREE.Vector2(r[j], r[j + 1])); holes.push(hh); }
      const tris = THREE.ShapeUtils.triangulateShape(contour, holes), all = contour.concat(...holes);
      const b0 = v;
      for (const p of all) vert(p.x, p.y, top, 0, 0, 1, rc);
      for (const [i, j, k] of tris) I.push(b0 + i, b0 + j, b0 + k);
      // the walls, from the ground up
      for (const r of rings) {
        const n = r.length / 2;
        for (let j = 0; j < n; j++) {
          const k = (j + 1) % n, ax = r[2 * j], ay = r[2 * j + 1], bx = r[2 * k], by = r[2 * k + 1];
          let nx = by - ay, ny = -(bx - ax);
          const l = Math.hypot(nx, ny) || 1;
          nx /= l; ny /= l;
          if (!left) { nx = -nx; ny = -ny; }
          const q = vert(ax, ay, 0, nx, ny, 0, wallC);
          vert(bx, by, 0, nx, ny, 0, wallC); vert(bx, by, top, nx, ny, 0, rc); vert(ax, ay, top, nx, ny, 0, rc);
          I.push(q, q + 1, q + 2, q, q + 2, q + 3);
        }
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    g.setIndex(v > 65535 ? new THREE.Uint32BufferAttribute(I, 1) : new THREE.Uint16BufferAttribute(I, 1));
    g.computeBoundingSphere();
    const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide}));
    sq.mesh = m;
    scene.add(m);
  }

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.screenSpacePanning = false;
  controls.zoomToCursor = true;
  controls.minDistance = 120;
  controls.maxDistance = 40000;
  controls.maxPolarAngle = 1.05;                          // tilted, never to the horizon (as the pause map)
  controls.mouseButtons = {LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE};
  controls.touches = {ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE};
  controls.keys = {};

  let frame = 0, w = 0, h = 0, anim = null, disposed = false, marker = null, now = null, spots = [], spotEls = [];
  const v3 = new THREE.Vector3();
  const toScreen = (x, y) => { v3.copy(S(x, y, 0)).project(camera); return v3.z > 1 ? [NaN, NaN] : [(v3.x + 1) / 2 * w, (1 - v3.y) / 2 * h]; };
  const dist = () => camera.position.distanceTo(controls.target);
  function render() {
    frame = 0;
    if (!w || !h || disposed) return;
    if (anim) {
      const t = Math.min(1, (performance.now() - anim.t0) / anim.ms), e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      camera.position.lerpVectors(anim.p0, anim.p1, e);
      controls.target.lerpVectors(anim.q0, anim.q1, e);
      camera.lookAt(controls.target);
      if (t >= 1) { anim = null; controls.update(); detailSoon(); } else request();
    }
    const d = dist(), near = Math.max(5, Math.min(400, d * 0.01));
    if (Math.abs(camera.near - near) > near * 0.1) { camera.near = near; camera.updateProjectionMatrix(); }
    scene.fog.near = d * 1.8; scene.fog.far = d * 1.8 + Math.max(20000, d * 4);
    // the blocks: built a few squares a frame near the target, dropped when far
    const t = W(controls.target), reach = Math.min(7000, Math.max(2200, d * 1.6));
    let built = 0;
    for (const sq of G.blocks.values()) {
      const inR = d < BLOCKS_NEAR && Math.hypot(sq.cx - t.x, sq.cy - t.y) < reach + 700;
      if (inR) { if (!sq.mesh && built < 3) { buildBlocks(sq); built++; } if (sq.mesh) sq.mesh.visible = true; }
      else if (sq.mesh) {
        sq.mesh.visible = false;
        if (Math.hypot(sq.cx - t.x, sq.cy - t.y) > reach + 4000 || d > BLOCKS_NEAR * 1.6) { scene.remove(sq.mesh); sq.mesh.geometry.dispose(); sq.mesh.material.dispose(); sq.mesh = null; }
      }
    }
    if (built) request();
    renderer.render(scene, camera);
    const at = (e, x, y) => { const [sx, sy] = toScreen(x, y); e.hidden = !Number.isFinite(sx); if (!e.hidden) put(e, sx, sy); };
    M.pin.hidden = !marker; if (marker) { at(M.pin, marker.x, marker.y); M.pin.classList.toggle('is-bad', !!marker.bad); }
    M.now.hidden = !now; if (now) at(M.now, now.x, now.y);
    spotEls.forEach((e, i) => at(e, spots[i].x, spots[i].y));
    layoutNames(labels, d / Math.max(1, h) * 1.15, w, h, toScreen);
    opts.onFrame?.();
  }
  const request = () => { if (!frame && !disposed) frame = requestAnimationFrame(render); };
  controls.addEventListener('change', () => { clampTarget(); request(); });
  controls.addEventListener('end', detailSoon);
  renderer.domElement.addEventListener('wheel', detailSoon, {passive: true});
  function clampTarget() {
    const tt = controls.target, lo = S(B.x[0], B.y[0]), hi = S(B.x[1], B.y[1]);
    const cxx = Math.min(hi.x, Math.max(lo.x, tt.x)), czz = Math.min(lo.z, Math.max(hi.z, tt.z));
    if (cxx !== tt.x || czz !== tt.z || tt.y !== 0) {
      const dx = cxx - tt.x, dz = czz - tt.z, dy = -tt.y;
      tt.set(cxx, 0, czz);
      camera.position.x += dx; camera.position.z += dz; camera.position.y += dy;
    }
  }
  function resize() {
    const r = surface.getBoundingClientRect();
    w = Math.round(r.width); h = Math.round(r.height);
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    for (const a of labels) a.w = 0;
    request();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(surface);
  const TILT = 0.62;
  const tilt = () => Math.acos(Math.min(1, Math.max(-1, (camera.position.y - controls.target.y) / dist())));
  function go(x, y, d, tl, now2) {
    const q1 = S(x, y, 0);
    const p1 = q1.clone().add(new THREE.Vector3(0, Math.cos(tl) * d, Math.sin(tl) * d));
    if (now2 || reduceMotion()) { camera.position.copy(p1); controls.target.copy(q1); controls.update(); request(); detail(false); return; }
    anim = {t0: performance.now(), ms: 450, p0: camera.position.clone(), p1, q0: controls.target.clone(), q1};
    request();
  }
  const spanToDist = span => span / 2 / Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2);
  const fitDist = () => Math.min(controls.maxDistance, spanToDist(Math.max((B.x[1] - B.x[0]) * Math.max(1, (h || 1) / (w || 1)), (B.y[1] - B.y[0]) * 0.92)) * 0.9);
  const ctl = {
    mode: 'game3d', el, surface,
    project: (x, y) => toScreen(x, y),
    redraw: () => request(),
    setMarker(m) { marker = m; request(); },
    setNow(p) { now = p; request(); },
    setSpots(list) { spots = list || []; spotEls = M.spots(spots); request(); },
    view(kind) {
      const t = W(controls.target);
      if (kind === 'top') go(t.x, t.y, dist(), 0.0001);
      else if (kind === 'now' && now) go(now.x, now.y, 1600, Math.max(tilt(), 0.45));
      else go((B.x[0] + B.x[1]) / 2, (B.y[0] + B.y[1]) / 2, fitDist(), Math.min(tilt(), 0.5));
    },
    zoom(f) {
      const d = Math.min(controls.maxDistance, Math.max(controls.minDistance, dist() / f));
      camera.position.sub(controls.target).setLength(d).add(controls.target);
      controls.update(); request(); detailSoon();
    },
    centre(x, y, d) { go(x, y, d ? Math.min(dist(), d) : dist(), tilt()); },
    keepInView(x, y) {
      v3.copy(S(x, y, 0)).project(camera);
      if (Math.abs(v3.x) > 0.8 || Math.abs(v3.y) > 0.8 || v3.z > 1) ctl.centre(x, y);
    },
    look(x, y, span, tl) { go(x, y, spanToDist(span), tl ?? TILT, true); },
    where() { const t = W(controls.target); return {x: t.x, y: t.y, span: 2 * dist() * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2)}; },
    step() { return Math.max(4, Math.round(dist() / 60)); },
    resize,
    frame() { render(); return renderer.domElement; },
    dispose() {
      disposed = true;
      clearTimeout(detTimer);
      ro.disconnect(); controls.dispose(); cancelAnimationFrame(frame);
      scene.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
      baseTex.dispose(); detTex.dispose();
      renderer.dispose(); renderer.forceContextLoss?.(); el.remove();
    },
  };
  // a click: a named spot within 14 px, else the point on the ground under it
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), ground = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), hit = new THREE.Vector3();
  clicks(renderer.domElement, e => {
    const r = renderer.domElement.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
    if (opts.onTap?.(px, py, e.pointerType)) return;
    let best = null, bd = 14;
    for (const s of spots) {
      const [sx, sy] = toScreen(s.x, s.y);
      const d = Math.hypot(sx - px, sy - py);
      if (d < bd) { bd = d; best = s; }
    }
    if (best) { opts.onSpot?.(best.id); return; }
    ndc.set(px / w * 2 - 1, -(py / h) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    if (ray.ray.intersectPlane(ground, hit)) { const p = W(hit); opts.onPick?.(p.x, p.y); }
  });
  keys(surface, ctl, opts);
  resize();
  camera.position.set(0, 30000, 1);
  controls.update();
  if (opts.start) go(opts.start.x, opts.start.y, spanToDist(opts.start.span), TILT, true);
  else go((B.x[0] + B.x[1]) / 2, (B.y[0] + B.y[1]) / 2 - 900, fitDist(), 0.5, true);
  return ctl;
}
