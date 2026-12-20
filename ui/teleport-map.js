// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Teleport tab's map (an ES module, loaded by app.js when the tab first opens).
//
// The data (ui/map/, written by tools/gen_teleportmap.py from map data derived from the game's files):
//   ground.bin.gz  the 16 m ground grid engine/teleport.py reads too: each cell's lowest and highest walkable surface,
//                  water marked; groundAt() below works out a marker's height exactly as teleport.ground() does
//   world.bin.gz   the terrain heights (a 39 m grid), the coastline, the roads (with heights), the county borders and
//                  the buildings
//   land.webp      the map's picture from above (water by depth, beaches, grass, trees, roofs), 8 m a pixel: the 3D
//                  map's ground and water, and the 2D map shown when WebGL isn't available
//   leonida.json   the boxes, the rough area names, the game's place names and where to write them
// World positions are metres, x east, y north, z up (as in a save). three.js is y-up, so the scene has x east, y up
// (heights drawn VEX times taller) and z south, around the middle of the map (the floats stay small).
//
// createMap(host, data, opts) draws it and returns
//   {mode: 'game2d' | 'game3d' | '3d' | '2d', setMarker({x, y, z, bad} | null), setNow({x, y, z} | null),
//    setSpots([{id, x, y, z, kind}]), view('all' | 'top' | 'now'), zoom(f), centre(x, y), step(): metres an arrow key
//    moves the marker, where(): {x, y, span} (the middle and the metres seen top to bottom), resize(), dispose()}
// opts.view picks it: 'game2d' and 'game3d' are the pause-menu style maps (teleport-gamemap.js, gamemap.bin.gz), 'dark'
// the flat one in a dark palette,
// 'detail' the detailed 3D map below (three.js, ui/vendor/three/); the flat relief picture is the last fallback.
// opts.start {x, y, span} opens it on a place (the view the last one showed).
// and calls opts.onPick(x, y) for a click or tap on the map, opts.onSpot(id) for one on a named spot's pin,
// opts.onArrow(dx, dy, big) for the arrow keys.
// Every view's controller also has project(x, y) (where a world point is on the map, in pixels; NaN when it can't be
// seen) and redraw(); opts.onFrame() runs after each drawing and opts.onTap(px, py, pointerType) first on a click or
// tap, true meaning it was taken (the places over the map: ui/teleport-places.js). opts.assetsBase: the Save Garage assets address, whose map/ tiles
// (the game's distant city models) the 3D map loads near the camera when there are any.

const WATER = 1;
export const LIFT = 1.5, SHORE_Z = 1.0, SHORE_CELLS = 2;   // as engine/teleport.py
const VEX = 1.5;                                          // heights drawn this many times taller

async function gunzip(buf) {
  const b = new Uint8Array(buf);
  if (b[0] !== 0x1f || b[1] !== 0x8b) return buf;
  return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}
const magic = (buf, m) => String.fromCharCode(...new Uint8Array(buf, 0, 4)) === m;

// the ground grid (tools/gen_teleportmap.py, GROUND): 'SGGR', u16 version 2, cell, width, height, i32 x_min, y_max,
// then STREET, DOWN and UP, each n u16 stored as two byte planes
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
export const groundBounds = G => ({x: [G.xMin, G.xMin + G.w * G.cell], y: [G.yMax - G.h * G.cell, G.yMax]});
const zOf = v => Math.round(v - 4000) / 10;
const r2 = v => Math.round(v * 100) / 100;

// where a marker at x, y puts the player at a level ('street', 'lowest' or 'upper'): teleport.ground() in
// engine/teleport.py, step for step
export function groundAt(G, x, y, level = 'street') {
  const B = groundBounds(G);
  if (!(Number.isFinite(x) && Number.isFinite(y)) || !['street', 'lowest', 'upper'].includes(level)) return {problem: 'bad_request'};
  if (!(B.x[0] <= x && x < B.x[1] && B.y[0] < y && y <= B.y[1])) return {problem: 'out_of_range'};
  const c = Math.floor((x - G.xMin) / G.cell), r = Math.floor((G.yMax - y) / G.cell), i = r * G.w + c;
  const s = G.street[i], d = G.down[i], deck = (G.up[i] & 0x8000) !== 0, u = G.up[i] & 0x7fff;   // bit 15: a motorway or main road runs through
  let street, low, high;
  if (s === WATER) {
    if (level !== 'upper' || !u) return {problem: 'teleport_water'};
    street = null; low = null; high = zOf(u);
  } else if (s === 0) return {problem: 'teleport_no_ground'};
  else { street = zOf(s); low = d ? zOf(s - d) : null; high = u ? zOf(s + u) : null; }
  const want = {street, lowest: low, upper: high}[level], same = want === null, surface = same ? street : want;
  let confidence = 'ground';
  if (level === 'upper' && !same) confidence = deck ? 'deck' : 'upper';
  else if (level === 'lowest' && !same) confidence = 'lower';
  else if (surface <= SHORE_Z && nearWater(G, c, r)) confidence = 'shore';
  return {x, y, level, surface, z: r2(surface + LIFT), street, low, high, deck: deck && high !== null, confidence, same};
}
function nearWater(G, c, r) {
  const k = SHORE_CELLS;
  for (let rr = Math.max(0, r - k); rr <= Math.min(G.h - 1, r + k); rr++)
    for (let cc = Math.max(0, c - k); cc <= Math.min(G.w - 1, c + k); cc++) if (G.street[rr * G.w + cc] === WATER) return true;
  return false;
}

// teleportdata.area_of: the rough area names (engine/teleportdata.py, AREAS)
export function areaOf(x, y) {
  if (y < -4500) return 'Leonida Keys';
  if (x < -5400 && y > 2200 && y < 4600) return 'Port Gellhorn';
  if (x > -3000 && y > -2600 && y < 1700) return 'Vice City';
  if (y >= 4600) return 'North Leonida';
  if (x <= -4500) return 'West Leonida';
  return 'Central Leonida';
}

// world.bin (tools/gen_teleportmap.py, WORLD): 'SGWD', u16 version 2, the terrain, the coastline, the road layers
// (with heights), the county borders and the building boxes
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
  const lines = dims => {                              // dims 2: x, y; dims 3: x, y, z (z in metres)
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

export async function loadData(base = 'map/') {
  const get = async (f, kind) => { const r = await fetch(base + f, {cache: 'no-store'}); if (!r.ok) throw new Error(f + ': HTTP ' + r.status); return r[kind](); };
  const [meta, g, w] = await Promise.all([get('leonida.json', 'json'), get('ground.bin.gz', 'arrayBuffer'), get('world.bin.gz', 'arrayBuffer')]);
  const ground = parseGround(await gunzip(g)), world = parseWorld(await gunzip(w));
  return {meta, ground, world, base};
}

// terrain height (world z) at x, y, bilinear between the vertices there (null off the mesh)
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

export function webglOK() {
  try {
    const c = document.createElement('canvas');
    return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')));
  } catch (e) { return false; }
}

export const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

// the map's own elements: the drawing (a canvas, or the relief picture), the area names, and the key handling
export function shell(host, opts, label) {
  const el = document.createElement('div');
  el.className = 'tpm-stage';
  const surface = document.createElement('div');
  surface.className = 'tpm-surface';
  surface.tabIndex = 0;
  surface.setAttribute('role', 'application');
  surface.setAttribute('aria-roledescription', label.role);
  surface.setAttribute('aria-label', label.name);
  if (opts.describedBy) surface.setAttribute('aria-describedby', opts.describedBy);
  const tags = document.createElement('div');
  tags.className = 'tpm-tags';
  tags.setAttribute('aria-hidden', 'true');
  tags.setAttribute('data-no-i18n', '');
  el.append(surface, tags);
  host.append(el);
  return {el, surface, tags};
}

export function keys(surface, ctl, opts) {
  surface.addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const dirs = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1]};
    if (dirs[e.key]) { e.preventDefault(); opts.onArrow?.(dirs[e.key][0], dirs[e.key][1], e.shiftKey); }
    else if (e.key === '+' || e.key === '=') { e.preventDefault(); ctl.zoom(1.5); }
    else if (e.key === '-' || e.key === '_') { e.preventDefault(); ctl.zoom(1 / 1.5); }
    else if (e.key === '0') { e.preventDefault(); ctl.view('all'); }
    else if (e.key === 't' || e.key === 'T') { e.preventDefault(); ctl.view('top'); }
  });
}

// a click or tap (not a drag): the pointer came up within 6 px of where it went down, alone
export function clicks(target, onClick) {
  let down = null, many = false;
  const ptrs = new Set();
  target.addEventListener('pointerdown', e => {
    ptrs.add(e.pointerId);
    if (ptrs.size > 1) many = true;
    if (ptrs.size === 1) { down = {x: e.clientX, y: e.clientY, t: performance.now()}; many = false; }
  });
  const up = e => {
    if (!ptrs.delete(e.pointerId)) return;
    if (e.type === 'pointerup' && down && !many && !ptrs.size && Math.hypot(e.clientX - down.x, e.clientY - down.y) < 6
        && performance.now() - down.t < 800 && (e.pointerType !== 'mouse' || e.button === 0)) onClick(e);
    if (!ptrs.size) down = null;
  };
  target.addEventListener('pointerup', up);
  target.addEventListener('pointercancel', up);
}

// opts.view: 'game2d' or 'game3d' (the pause-menu style maps, teleport-gamemap.js) or 'detail' (the 3D map below);
// a 3D view without WebGL, or a game view whose data can't be loaded, falls back to what can be shown
export async function createMap(host, D, opts = {}) {
  const gl = webglOK();
  if (opts.view === 'game2d' || opts.view === 'dark' || (opts.view === 'game3d' && gl) || (!gl && opts.view !== 'relief')) {
    try { const g = await import('./teleport-gamemap.js'); return await g.createGameMap(host, D, {...opts, view: gl || opts.view === 'dark' ? opts.view : 'game2d'}); }
    catch (e) { console.warn('Teleport map: the game map is unavailable', e); }
  }
  if (!opts.force2d && gl) {
    try { return await create3d(host, D, opts); } catch (e) { console.warn('Teleport map: 3D unavailable, showing the 2D map', e); }
  }
  return create2d(host, D, opts);
}

// ---------------------------------------------------------------------------------------------------------------- 3D
// The look: the map's picture (land.webp: the water by depth, sand, grass, trees, roofs and paved ground, shaded) laid
// on the terrain and on a sheet at sea level around it; the roads as ribbons at their own height (bridges stand over
// the water), never thinner than a pixel or two, the minor ones fading in as the camera comes down; the county
// borders; the buildings as boxes, built a square kilometre at a time near the camera; the game's place names; a
// soft sky and haze. With a Save Garage assets address that holds map/manifest.json, the game's own distant city
// models (GTA VI Explorer's world3d slod4 tiles) replace the boxes near the camera; without one, or offline, the
// boxes stay.
const SKY = 0xa9c9e2, DEEP = 0x174a7c;
const ROAD_STYLE = {                       // metres wide, the fewest pixels, colour, casing (a darker edge) and when shown
  motorway: {w: 11, px: 2.2, color: 0xf6c75a, edge: 0x8f6418, far: Infinity},     // each carriageway is a line of its own
  main: {w: 8, px: 1.4, color: 0xfffaf0, edge: 0x6f6b63, far: 30000},
  street: {w: 6, px: 1.0, color: 0xf2efe8, far: 9000},
  minor: {w: 4.5, px: 0.8, color: 0xe4e0d6, far: 5000},
  rail: {w: 3.5, px: 1.0, color: 0x4d4640, far: 16000},
  track: {w: 4, px: 0.9, color: 0xd2bd8f, far: 4500},
};
const DRAW_ORDER = ['track', 'minor', 'street', 'rail', 'main', 'motorway'];
const CHUNK = 128;                         // building chunks: 128 cells of 8 m
const BUILD_NEAR = 7500;                   // camera distance under which buildings show
const LABEL_RANGE = {county: [4500, Infinity], town: [900, 30000], area: [500, 12000]};

async function create3d(host, D, opts) {
  const THREE = await import('three');
  const {OrbitControls} = await import('three/addons/controls/OrbitControls.js');
  const G = D.ground, T = D.world.terrain, B = groundBounds(G), L = D.meta.land;
  const ox = Math.round((B.x[0] + B.x[1]) / 2), oy = Math.round((B.y[0] + B.y[1]) / 2);
  const S = (x, y, z) => new THREE.Vector3(x - ox, z * VEX, -(y - oy));        // world to scene
  const W = v => ({x: v.x + ox, y: -v.z + oy});                                 // scene to world (x, y)

  const {el, surface, tags} = shell(host, opts, opts.label || {role: 'map', name: 'Map'});
  const renderer = new THREE.WebGLRenderer({antialias: true, powerPreference: 'low-power', preserveDrawingBuffer: !!opts.keepFrame});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.domElement.className = 'tpm-canvas';
  surface.append(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(SKY);
  scene.fog = new THREE.Fog(SKY, 30000, 90000);
  const camera = new THREE.PerspectiveCamera(45, 1, 20, 200000);
  scene.add(new THREE.HemisphereLight(0xeaf3ff, 0x6d6a55, 1.55));
  const sun = new THREE.DirectionalLight(0xfff1dc, 1.25);
  sun.position.set(-0.55, 1.0, 0.35);                    // from the south-west, high: soft shadows on the north-east faces
  scene.add(sun);

  // the map's picture, on the sea sheet and the terrain
  const tex = await new Promise((ok, no) => new THREE.TextureLoader().load(D.base + 'land.webp', ok, undefined, no));
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  const uvOf = (x, y) => [(x - L.xMin) / (L.xMax - L.xMin), (y - L.yMin) / (L.yMax - L.yMin)];

  // the open sea beyond the picture, then the picture itself as a sheet at sea level (the water, by depth)
  const far = new THREE.Mesh(new THREE.PlaneGeometry(200000, 200000), new THREE.MeshLambertMaterial({color: DEEP}));
  far.rotation.x = -Math.PI / 2;
  far.position.y = -3 * VEX;
  scene.add(far);
  const sheetGeo = new THREE.PlaneGeometry(L.xMax - L.xMin, L.yMax - L.yMin, 1, 1);
  sheetGeo.rotateX(-Math.PI / 2);
  const sheet = new THREE.Mesh(sheetGeo, new THREE.MeshLambertMaterial({map: tex}));
  sheet.position.copy(S((L.xMin + L.xMax) / 2, (L.yMin + L.yMax) / 2, -1.5));
  scene.add(sheet);
  const sea = sheet;                                     // a click on the water lands here

  // the terrain: a vertex per grid point the mesh has, a triangle where its three vertices exist and not all are water
  const n = T.w * T.h, pos = new Float32Array(3 * n), uv = new Float32Array(2 * n), idx = [];
  for (let r = 0; r < T.h; r++) for (let c = 0; c < T.w; c++) {
    const i = r * T.w + c, v = T.v[i], wetV = (v & 0x8000) !== 0, x = T.x0 + c * T.step, y = T.y0 - r * T.step;
    const z = !v || wetV ? -6 : Math.max(0.4, (v & 0x7fff) / 20 - 100);   // land stays above the sea sheet (the wetlands lie at sea level); water goes under it
    const p = S(x, y, z);
    pos[3 * i] = p.x; pos[3 * i + 1] = p.y; pos[3 * i + 2] = p.z;
    const [u, w] = uvOf(x, y);
    uv[2 * i] = u; uv[2 * i + 1] = w;
  }
  const has = i => T.v[i] !== 0, wet = i => (T.v[i] & 0x8000) !== 0;
  for (let r = 0; r < T.h - 1; r++) for (let c = 0; c < T.w - 1; c++) {
    const a = r * T.w + c, b = a + 1, d = a + T.w, e = d + 1;
    if (has(a) && has(d) && has(b) && !(wet(a) && wet(d) && wet(b))) idx.push(a, d, b);
    if (has(b) && has(d) && has(e) && !(wet(b) && wet(d) && wet(e))) idx.push(b, d, e);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  geo.computeBoundingSphere();
  const land = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({map: tex, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2}));
  scene.add(land);

  // roads: ribbons along each line at the road's own height (or on the terrain where that is higher: the terrain mesh
  // is coarse), as wide as the road in metres but never thinner than a few pixels (the vertex shader widens them)
  const pxK = {value: 1}, fogU = {fogColor: {value: new THREE.Color(SKY)}, fogNear: {value: 1}, fogFar: {value: 2}};
  const ribbonMat = (color, wM, px, order) => {
    const m = new THREE.ShaderMaterial({
      uniforms: {color: {value: new THREE.Color(color)}, wM: {value: wM}, px: {value: px}, pxK, opacity: {value: 1}, ...fogU},
      vertexShader: `attribute vec3 side; uniform float wM; uniform float px; uniform float pxK; varying float vFog;
        void main() {
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          float hw = max(wM, px * -mv.z * pxK) * 0.5;
          vec3 p = position + vec3(side.x, 0.0, side.y) * hw * side.z;
          vec4 q = modelViewMatrix * vec4(p, 1.0);
          vFog = -q.z;
          gl_Position = projectionMatrix * q;
        }`,
      fragmentShader: `uniform vec3 color; uniform float opacity; uniform vec3 fogColor; uniform float fogNear; uniform float fogFar; varying float vFog;
        void main() {
          gl_FragColor = vec4(mix(color, fogColor, smoothstep(fogNear, fogFar, vFog)), opacity);
          #include <colorspace_fragment>
        }`,
      transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4 - order,
    });
    return m;
  };
  const ribbon = (sets, lift) => {
    const P = [], A = [], I = [];
    for (const Lp of sets) {
      const m = Lp.length / 3;
      if (m < 2) continue;
      const base = P.length / 3;
      for (let k = 0; k < m; k++) {
        const x = Lp[3 * k], y = Lp[3 * k + 1];
        const z = Math.max(Lp[3 * k + 2], terrainZ(T, x, y) ?? Lp[3 * k + 2], 0.3) + lift;
        // the direction here: along the line, the two sides' average at a joint (a mitre, limited)
        const k0 = Math.max(0, k - 1), k1 = Math.min(m - 1, k + 1);
        let ax = Lp[3 * k] - Lp[3 * k0], ay = Lp[3 * k + 1] - Lp[3 * k0 + 1], bx = Lp[3 * k1] - Lp[3 * k], by = Lp[3 * k1 + 1] - Lp[3 * k + 1];
        const la = Math.hypot(ax, ay), lb = Math.hypot(bx, by);
        if (la) { ax /= la; ay /= la; }
        if (lb) { bx /= lb; by /= lb; }
        if (!la) { ax = bx; ay = by; }
        if (!lb) { bx = ax; by = ay; }
        let tx = ax + bx, ty = ay + by, tl = Math.hypot(tx, ty);
        if (tl < 1e-6) { tx = bx; ty = by; tl = 1; }
        tx /= tl; ty /= tl;
        const nx = -ty, ny = tx, miter = 1 / Math.max(0.4, nx * -by + ny * bx);
        const p = S(x, y, z);
        // scene: x east, z south, so the world normal (nx, ny) is (nx, -ny) there
        P.push(p.x, p.y, p.z, p.x, p.y, p.z);
        A.push(nx, -ny, miter, -nx, ny, miter);
        if (k) { const a = base + 2 * (k - 1); I.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
    g.setAttribute('side', new THREE.Float32BufferAttribute(A, 3));
    g.setIndex(I);
    g.computeBoundingSphere();
    g.boundingSphere.radius += 100;
    return g;
  };
  const roadLayers = [];
  DRAW_ORDER.forEach((kind, i) => {
    const st = ROAD_STYLE[kind], sets = D.world.roads[kind];
    if (!sets?.length) return;
    const g = ribbon(sets, kind === 'rail' ? 1.2 : 1.6);
    const add = (mat, order) => { const m = new THREE.Mesh(g, mat); m.renderOrder = order; m.frustumCulled = false; scene.add(m); roadLayers.push({mesh: m, st}); return m; };
    if (st.edge) add(ribbonMat(st.edge, st.w + 2.5, st.px + 1.4, 2 * i), 10 + 2 * i);
    add(ribbonMat(st.color, st.w, st.px, 2 * i + 1), 11 + 2 * i);
  });
  // the coastline (a thin bright edge) and the county borders (dashed)
  const flat = (sets, z, dash) => {
    const v = [];
    for (const Lp of sets) for (let k = 0; k + 3 < Lp.length; k += 2) {
      const ax = Lp[k], ay = Lp[k + 1], bx = Lp[k + 2], by = Lp[k + 3], m = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / 60));
      for (let j = 0; j < m; j++) for (const t of [j / m, (j + 1) / m]) {
        const x = ax + (bx - ax) * t, y = ay + (by - ay) * t;
        const p = S(x, y, z ?? Math.max(0.6, terrainZ(T, x, y) ?? 0) + 6);
        v.push(p.x, p.y, p.z);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
    return g;
  };
  const coastLine = new THREE.LineSegments(flat(D.world.coast, 0.4), new THREE.LineBasicMaterial({color: 0xf4fbf8, transparent: true, opacity: 0.35}));
  scene.add(coastLine);
  const borderMat = new THREE.LineDashedMaterial({color: 0xffffff, dashSize: 90, gapSize: 70, transparent: true, opacity: 0.75, depthTest: false});
  const border = new THREE.LineSegments(flat(D.world.borders), borderMat);
  border.computeLineDistances();
  border.renderOrder = 30;
  scene.add(border);

  // buildings: the boxes of each 1 km square, built when the camera comes near it
  const BD = D.world.buildings, chunks = new Map();
  for (let i = 0; i < BD.n; i++) {
    const key = ((BD.r[i] / CHUNK) | 0) * 4096 + ((BD.c[i] / CHUNK) | 0);
    let ch = chunks.get(key);
    if (!ch) chunks.set(key, ch = {list: [], mesh: null, cx: BD.xMin + (((BD.c[i] / CHUNK) | 0) + 0.5) * CHUNK * BD.cell, cy: BD.yMax - (((BD.r[i] / CHUNK) | 0) + 0.5) * CHUNK * BD.cell});
    ch.list.push(i);
  }
  const bMat = new THREE.MeshLambertMaterial({vertexColors: true});
  const cLow = new THREE.Color(0xe6dfd0), cHigh = new THREE.Color(0xb7c6d6), cTmp = new THREE.Color();
  function buildChunk(ch) {
    const m = ch.list.length, P = new Float32Array(m * 20 * 3), N = new Float32Array(m * 20 * 3), C = new Float32Array(m * 20 * 3), I = new Uint32Array(m * 30);
    let v = 0, t = 0;
    const quad = (a, b, c, d, nx, ny, nz, col) => {
      for (const q of [a, b, c, d]) { P.set(q, 3 * v); N[3 * v] = nx; N[3 * v + 1] = ny; N[3 * v + 2] = nz; C[3 * v] = col.r; C[3 * v + 1] = col.g; C[3 * v + 2] = col.b; v++; }
      I.set([v - 4, v - 3, v - 2, v - 4, v - 2, v - 1], t); t += 6;
    };
    for (const i of ch.list) {
      const x0 = BD.xMin + BD.c[i] * BD.cell, x1 = x0 + BD.cols[i] * BD.cell, y1 = BD.yMax - BD.r[i] * BD.cell, y0 = y1 - BD.rows[i] * BD.cell;
      const g = BD.base[i] / 10, hgt = BD.height[i] * 2, z0 = (Math.max(0, g) - 3) * VEX, z1 = (Math.max(0, g) + hgt) * VEX;
      const X0 = x0 - ox, X1 = x1 - ox, Z0 = -(y0 - oy), Z1 = -(y1 - oy);          // scene: z south (y0 is the south edge)
      cTmp.copy(cLow).lerp(cHigh, Math.min(1, Math.max(0, (hgt - 12) / 90)));
      const wall = cTmp.clone().multiplyScalar(0.92);
      quad([X0, z1, Z0], [X1, z1, Z0], [X1, z1, Z1], [X0, z1, Z1], 0, 1, 0, cTmp);       // roof
      quad([X0, z0, Z0], [X1, z0, Z0], [X1, z1, Z0], [X0, z1, Z0], 0, 0, 1, wall);       // south
      quad([X1, z0, Z1], [X0, z0, Z1], [X0, z1, Z1], [X1, z1, Z1], 0, 0, -1, wall);      // north
      quad([X1, z0, Z0], [X1, z0, Z1], [X1, z1, Z1], [X1, z1, Z0], 1, 0, 0, wall);       // east
      quad([X0, z0, Z1], [X0, z0, Z0], [X0, z1, Z0], [X0, z1, Z1], -1, 0, 0, wall);      // west
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(P, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(N, 3));
    g.setAttribute('color', new THREE.BufferAttribute(C, 3));
    g.setIndex(new THREE.BufferAttribute(I, 1));
    g.computeBoundingSphere();
    ch.mesh = new THREE.Mesh(g, bMat);
    scene.add(ch.mesh);
  }

  // the game's own distant models (Save Garage assets: map/manifest.json and its tiles), when an address is set
  const tiles = new Map();
  let tileQueue = 0, gltf = null;
  if (opts.assetsBase) loadTileIndex(opts.assetsBase).catch(e => console.info('Teleport map: no map tiles at the assets address', e?.message || e));
  async function loadTileIndex(base) {
    const r = await fetch(new URL('map/manifest.json', base).href, {credentials: 'omit', referrerPolicy: 'no-referrer', mode: 'cors', signal: AbortSignal.timeout(15000)});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json();
    if (j?.format !== 'savegarage-map/1' || !Array.isArray(j.tiles)) throw new Error('not a map manifest');
    for (const t of j.tiles.slice(0, 4000)) {
      if (typeof t?.file !== 'string' || !/^[A-Za-z0-9_-]+\/[A-Za-z0-9_.-]+\.glb$/.test(t.file) || !Array.isArray(t.box) || t.box.length !== 4 || !t.box.every(Number.isFinite)) continue;
      const url = new URL('map/' + t.file, base).href;
      if (!url.startsWith(new URL('map/', base).href)) continue;
      tiles.set(t.file, {url, box: t.box, cx: (t.box[0] + t.box[2]) / 2, cy: (t.box[1] + t.box[3]) / 2, state: 0, obj: null});
    }
    const [{GLTFLoader}, {checkGlb}] = await Promise.all([import('three/addons/loaders/GLTFLoader.js'), import('./viewer3d.js')]);
    gltf = {loader: new GLTFLoader(), checkGlb};
    request();
  }
  async function loadTile(t) {
    t.state = 1; tileQueue++;
    try {
      const r = await fetch(t.url, {credentials: 'omit', referrerPolicy: 'no-referrer', mode: 'cors'});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const buf = await r.arrayBuffer();
      if (buf.byteLength > 16 << 20) throw new Error('too large');
      gltf.checkGlb(buf);
      const g = await gltf.loader.parseAsync(buf, '');
      const o = g.scene;
      o.position.set(-ox, 0, oy);
      o.scale.set(1, VEX, 1);
      const drop = [];
      o.traverse(m => {
        if (!m.isMesh) return;
        const old = m.material;
        if (/^(untextured|water)$/.test(old.name || '')) { drop.push(m); return; }   // the flat grey ground and the flat water: the map's own picture is better there
        // lit like the rest of the map, no shine
        m.material = new THREE.MeshLambertMaterial({map: old.map || null, color: old.color, side: THREE.DoubleSide,
          alphaTest: old.alphaTest || 0, transparent: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1});
        old.dispose?.();
      });
      for (const m of drop) { m.parent.remove(m); m.geometry.dispose(); m.material.dispose(); }
      t.obj = o; t.state = 2;
      if (!disposed) scene.add(o); else dropTile(t);
    } catch (e) { t.state = 3; console.info('Teleport map: tile', t.url, e?.message || e); }
    finally { tileQueue--; request(); }
  }
  function dropTile(t) {
    t.obj?.traverse(m => { if (m.isMesh) { m.geometry.dispose(); m.material.map?.dispose(); m.material.dispose(); } });
    if (t.obj) scene.remove(t.obj);
    t.obj = null; t.state = 0;
  }

  // the marks: where the save loads in now (a ring), the marker (a pin), the named spots (dots); kept the same size on
  // screen at any distance
  const marks = [];
  const mk = (obj, px) => { obj.userData.px = px; scene.add(obj); marks.push(obj); return obj; };
  const nowMark = mk(new THREE.Group(), 26);
  nowMark.add(new THREE.Mesh(new THREE.TorusGeometry(0.5, 0.12, 8, 32).rotateX(Math.PI / 2), new THREE.MeshBasicMaterial({color: 0x10c8b8, depthTest: false})));
  nowMark.add(new THREE.Mesh(new THREE.SphereGeometry(0.16, 12, 8), new THREE.MeshBasicMaterial({color: 0x10c8b8, depthTest: false})));
  nowMark.renderOrder = 40; nowMark.children.forEach(c => { c.renderOrder = 40; });
  nowMark.visible = false;
  const pin = mk(new THREE.Group(), 46);
  const pinMat = new THREE.MeshBasicMaterial({color: 0xff2e88, depthTest: false});
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.22, 16, 12), pinMat);
  head.position.y = 0.78;
  const stem = new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.62, 12).rotateX(Math.PI), pinMat);
  stem.position.y = 0.36;
  const dot = new THREE.Mesh(new THREE.SphereGeometry(0.07, 10, 8), new THREE.MeshBasicMaterial({color: 0x10122a, depthTest: false}));
  dot.position.set(0, 0.8, 0.2);
  pin.add(stem, head, dot);
  pin.children.forEach(c => { c.renderOrder = 41; });
  pin.visible = false;
  let spots = [], spotPts = null;
  const disc = document.createElement('canvas');                // a round dot with a dark edge, for the named spots
  disc.width = disc.height = 32;
  const g2 = disc.getContext('2d');
  g2.fillStyle = '#10122a'; g2.beginPath(); g2.arc(16, 16, 15, 0, 2 * Math.PI); g2.fill();
  g2.fillStyle = '#f6c945'; g2.beginPath(); g2.arc(16, 16, 11, 0, 2 * Math.PI); g2.fill();
  const spotMat = new THREE.PointsMaterial({size: 9, sizeAttenuation: false, depthTest: false, map: new THREE.CanvasTexture(disc), transparent: true, alphaTest: 0.4});

  // controls: drag to pan (two fingers on a touch screen to turn and zoom), right drag to turn, wheel to zoom
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.screenSpacePanning = false;
  controls.zoomToCursor = true;
  controls.minDistance = 150;
  controls.maxDistance = 42000;
  controls.maxPolarAngle = 1.3;
  controls.mouseButtons = {LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE};
  controls.touches = {ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE};
  controls.keys = {};                                   // the keys are ours (keys() above)

  // the game's place names: cities and towns bold, counties spaced out, the rest smaller; each shown in its range of
  // camera distances, towns first (then counties, then the rest; the larger first within each), and left out where it
  // would cover one already written or not fit on the map
  const rank = {town: 0, county: 1, area: 2};
  const labels = [...(D.meta.places || [])].sort((a, b) => (rank[a.kind] ?? 3) - (rank[b.kind] ?? 3)).map(a => {
    const s = document.createElement('span');
    s.className = 'tpm-place k-' + a.kind;
    s.textContent = a.name;
    s.style.display = 'none';
    tags.append(s);
    return {el: s, kind: a.kind, p: S(a.x, a.y, Math.max(2, terrainZ(T, a.x, a.y) ?? 0) + 20), w: 0, h: 0, on: false};
  });

  let frame = 0, w = 0, h = 0, anim = null, disposed = false;
  const v3 = new THREE.Vector3();
  function render() {
    frame = 0;
    if (!w || !h || disposed) return;
    if (anim) {
      const t = Math.min(1, (performance.now() - anim.t0) / anim.ms), e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      camera.position.lerpVectors(anim.p0, anim.p1, e);
      controls.target.lerpVectors(anim.q0, anim.q1, e);
      camera.lookAt(controls.target);
      if (t >= 1) { anim = null; controls.update(); } else request();
    }
    const d = dist(), near = Math.max(5, Math.min(400, d * 0.012));
    if (Math.abs(camera.near - near) > near * 0.1) { camera.near = near; camera.updateProjectionMatrix(); }
    // the haze: far enough that a view straight down is clear, closer as the camera tilts toward the horizon
    scene.fog.near = d * 1.6; scene.fog.far = d * 1.6 + Math.max(20000, d * 4);
    fogU.fogNear.value = scene.fog.near; fogU.fogFar.value = scene.fog.far;
    pxK.value = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) / h;
    for (const {mesh, st} of roadLayers) {
      const fade = st.far === Infinity ? 1 : Math.min(1, Math.max(0, (st.far - d) / (st.far * 0.35)));
      mesh.visible = fade > 0.02;
      mesh.material.uniforms.opacity.value = fade;
    }
    border.visible = d > 2500;
    borderMat.opacity = Math.min(0.75, (d - 2500) / 4000);
    coastLine.visible = d > 3000;
    const fovK = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) / h;
    for (const m of marks) if (m.visible) m.scale.setScalar(camera.position.distanceTo(m.position) * fovK * m.userData.px);
    nearWork(d);
    renderer.render(scene, camera);
    placeLabels(d);
    opts.onFrame?.();
  }
  // buildings and tiles near the camera's target, built or loaded a few at a time; far ones dropped again
  function nearWork(d) {
    const t = W(controls.target), reach = Math.min(6000, Math.max(2500, d * 1.8)), showB = d < BUILD_NEAR;   // a few km around the target: enough for a phone
    let built = 0;
    const tileOn = gltf && tiles.size;
    for (const ch of chunks.values()) {
      const inR = Math.hypot(ch.cx - t.x, ch.cy - t.y) < reach + 600;
      const tile = tileOn && [...tilesNear(ch.cx, ch.cy)].some(x => x.state === 2);
      if (showB && inR && !tile) {
        if (!ch.mesh && built < 3) { buildChunk(ch); built++; }
        if (ch.mesh) ch.mesh.visible = true;
      } else if (ch.mesh) {
        ch.mesh.visible = false;
        if (!inR || d > BUILD_NEAR * 1.6) { scene.remove(ch.mesh); ch.mesh.geometry.dispose(); ch.mesh = null; }
      }
    }
    if (tileOn) {
      for (const x of tiles.values()) {
        const inR = d < BUILD_NEAR * 1.4 && Math.hypot(x.cx - t.x, x.cy - t.y) < reach + 800;
        if (inR && x.state === 0 && tileQueue < 3) loadTile(x);
        else if (!inR && x.state === 2 && Math.hypot(x.cx - t.x, x.cy - t.y) > reach + 4000) dropTile(x);
        if (x.obj) x.obj.visible = d < BUILD_NEAR * 1.6;
      }
    }
    if (showB && built) request();
  }
  function* tilesNear(x, y) { for (const t of tiles.values()) if (x >= t.box[0] && x < t.box[2] && y >= t.box[1] && y < t.box[3]) yield t; }
  function placeLabels(d) {
    const taken = [];
    for (const a of labels) {
      const [lo, hi] = LABEL_RANGE[a.kind] || [0, Infinity];
      let on = d >= lo && d <= hi;
      if (on) {
        v3.copy(a.p).project(camera);
        on = v3.z < 1 && Math.abs(v3.x) < 1.02 && Math.abs(v3.y) < 1.02;
      }
      if (on) {
        if (!a.w) { a.el.style.display = ''; a.w = a.el.offsetWidth; a.h = a.el.offsetHeight; a.on = true; }
        const x = (v3.x + 1) / 2 * w, y = (1 - v3.y) / 2 * h, box = [x - a.w / 2 - 6, y - a.h / 2 - 4, x + a.w / 2 + 6, y + a.h / 2 + 4];
        on = box[0] >= 0 && box[2] <= w && box[1] >= 0 && box[3] <= h && !taken.some(b => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1]);
        if (on) { taken.push(box); a.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%)`; }
      }
      if (on !== a.on) { a.el.style.display = on ? '' : 'none'; a.on = on; }
    }
  }
  const request = () => { if (!frame && !disposed) frame = requestAnimationFrame(render); };
  controls.addEventListener('change', () => { clampTarget(); request(); });
  function clampTarget() {
    const t = controls.target, lo = S(B.x[0], B.y[0], 0), hi = S(B.x[1], B.y[1], 0);
    const cx = Math.min(hi.x, Math.max(lo.x, t.x)), cz = Math.min(lo.z, Math.max(hi.z, t.z));
    if (cx !== t.x || cz !== t.z || t.y !== 0) {
      const dx = cx - t.x, dz = cz - t.z, dy = -t.y;
      t.set(cx, 0, cz);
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
    for (const a of labels) a.w = 0;                    // the font may have changed size
    request();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(surface);

  // a camera looking at world x, y from dist metres away, tilt radians from straight down, north up
  function go(x, y, dist, tilt, now) {
    const q1 = S(x, y, 0);
    q1.y = 0;
    const p1 = q1.clone().add(new THREE.Vector3(0, Math.cos(tilt) * dist, Math.sin(tilt) * dist));
    if (now || reduceMotion()) { camera.position.copy(p1); controls.target.copy(q1); controls.update(); request(); return; }
    anim = {t0: performance.now(), ms: 450, p0: camera.position.clone(), p1, q0: controls.target.clone(), q1};
    request();
  }
  const fitDist = () => {
    const span = Math.max((B.x[1] - B.x[0]) * Math.max(1, (h || 1) / (w || 1)), (B.y[1] - B.y[0]) * 0.92);
    return Math.min(controls.maxDistance, span / 2 / Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) * 1.02);
  };
  const dist = () => camera.position.distanceTo(controls.target);
  const tiltNow = () => Math.acos(Math.min(1, Math.max(-1, (camera.position.y - controls.target.y) / dist())));
  let nowP = null;

  const ctl = {
    mode: '3d', el, surface,
    project(x, y) { v3.copy(S(x, y, Math.max(0.5, terrainZ(T, x, y) ?? 0))).project(camera); return v3.z > 1 ? [NaN, NaN] : [(v3.x + 1) / 2 * w, (1 - v3.y) / 2 * h]; },
    redraw: () => request(),
    setMarker(m) {
      pin.visible = !!m;
      if (m) { pin.position.copy(S(m.x, m.y, m.z ?? 0)); pinMat.color.set(m.bad ? 0x8a8fa8 : 0xff2e88); }
      request();
    },
    setNow(p) {
      nowP = p;
      nowMark.visible = !!p;
      if (p) nowMark.position.copy(S(p.x, p.y, (p.z ?? 1) - LIFT));
      request();
    },
    setSpots(list) {
      spots = list || [];
      if (spotPts) { scene.remove(spotPts); spotPts.geometry.dispose(); }
      const v = [];
      for (const s of spots) { const p = S(s.x, s.y, s.z); v.push(p.x, p.y + 6, p.z); }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
      spotPts = new THREE.Points(g, spotMat);
      spotPts.renderOrder = 35;
      scene.add(spotPts);
      request();
    },
    view(kind) {
      const t = W(controls.target);
      if (kind === 'top') go(t.x, t.y, dist(), 0.0001);
      else if (kind === 'now' && nowP) go(nowP.x, nowP.y, 1400, Math.min(Math.max(tiltNow(), 0.6), 0.9));
      else go((B.x[0] + B.x[1]) / 2, (B.y[0] + B.y[1]) / 2 - (kind === 'start' ? 900 : 0), fitDist() * (kind === 'start' ? 1.0 : 1), kind === 'start' ? 0.5 : Math.min(tiltNow(), 0.6), kind === 'start');
    },
    zoom(f) {
      const d = Math.min(controls.maxDistance, Math.max(controls.minDistance, dist() / f));
      camera.position.sub(controls.target).setLength(d).add(controls.target);
      controls.update();
      request();
    },
    centre(x, y, d) { go(x, y, d ? Math.min(dist(), d) : dist(), tiltNow()); },
    keepInView(x, y) {
      v3.copy(S(x, y, 0)).project(camera);
      if (Math.abs(v3.x) > 0.8 || Math.abs(v3.y) > 0.8 || v3.z > 1) ctl.centre(x, y);
    },
    look(x, y, d, tilt) { go(x, y, d, tilt, true); },
    where() { const t = W(controls.target); return {x: t.x, y: t.y, span: 2 * dist() * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2)}; },
    step() { return Math.max(4, Math.round(dist() / 60)); },
    resize,
    frame() { render(); return renderer.domElement; },
    dispose() {
      disposed = true;
      ro.disconnect(); controls.dispose(); cancelAnimationFrame(frame);
      for (const t of tiles.values()) if (t.obj) dropTile(t);
      scene.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
      tex.dispose();
      renderer.dispose(); renderer.forceContextLoss?.(); el.remove();
    },
  };

  // a click on the map: a named spot's dot within 12 px, else the point on the terrain (or the sea) under it
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  clicks(renderer.domElement, e => {
    const r = renderer.domElement.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
    if (opts.onTap?.(px, py, e.pointerType)) return;
    let best = null, bd = 12;
    for (const s of spots) {
      v3.copy(S(s.x, s.y, s.z)).project(camera);
      if (v3.z > 1) continue;
      const d = Math.hypot((v3.x + 1) / 2 * w - px, (1 - v3.y) / 2 * h - py);
      if (d < bd) { bd = d; best = s; }
    }
    if (best) { opts.onSpot?.(best.id); return; }
    ndc.set(px / w * 2 - 1, -(py / h) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObject(land, false)[0] || ray.intersectObject(sea, false)[0] || ray.intersectObject(far, false)[0];
    if (hit) { const p = W(hit.point); opts.onPick?.(p.x, p.y); }
  });
  keys(surface, ctl, opts);
  resize();
  camera.position.set(0, 30000, 1);
  controls.update();
  if (opts.start) go(opts.start.x, opts.start.y, Math.min(controls.maxDistance, opts.start.span / 2 / Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2)), 0.5, true);
  else ctl.view('start');
  return ctl;
}

// ---------------------------------------------------------------------------------------------------------------- 2D
// the map's picture (land.webp), moved and scaled with CSS; the marks and the place names are elements laid over it
function create2d(host, D, opts) {
  const G = D.ground, R = D.meta.land, B = groundBounds(G);
  const {el, surface, tags} = shell(host, opts, opts.label || {role: 'map', name: 'Map'});
  el.classList.add('is-2d');
  const img = document.createElement('img');
  img.className = 'tpm-relief';
  img.alt = '';
  img.draggable = false;
  img.src = D.base + 'land.webp';
  surface.append(img);
  const layer = document.createElement('div');
  layer.className = 'tpm-layer';
  surface.append(layer);
  const mpp = (R.xMax - R.xMin) / R.width;                 // metres per picture pixel
  let w = 0, h = 0, cx = (B.x[0] + B.x[1]) / 2, cy = (B.y[0] + B.y[1]) / 2, k = 20;   // k: metres per screen pixel
  let marker = null, now = null, spots = [];
  const toScreen = (x, y) => [(x - cx) / k + w / 2, (cy - y) / k + h / 2];
  const toWorld = (px, py) => ({x: cx + (px - w / 2) * k, y: cy - (py - h / 2) * k});
  const dotEl = cls => { const d = document.createElement('span'); d.className = cls; return d; };
  const pinEl = dotEl('tpm-pin2'), nowEl = dotEl('tpm-now2');
  layer.append(nowEl, pinEl);
  const areas = (D.meta.places || []).map(a => { const s = dotEl('tpm-place k-' + a.kind); s.textContent = a.name; tags.append(s); return {el: s, a}; });
  const RANGE2D = {county: [6, Infinity], town: [1.2, 40], area: [0.6, 14]};       // metres per screen pixel
  let spotEls = [];
  const place = (e, x, y) => { const [sx, sy] = toScreen(x, y); e.style.transform = `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px)`; };
  function draw() {
    const s = mpp / k;
    const [ix, iy] = toScreen(R.xMin, R.yMax);
    img.style.transform = `translate(${ix.toFixed(1)}px, ${iy.toFixed(1)}px) scale(${s})`;
    pinEl.hidden = !marker; if (marker) { place(pinEl, marker.x, marker.y); pinEl.classList.toggle('is-bad', !!marker.bad); }
    nowEl.hidden = !now; if (now) place(nowEl, now.x, now.y);
    spotEls.forEach((e, i) => place(e, spots[i].x, spots[i].y));
    for (const {el: e, a} of areas) {
      const [lo, hi] = RANGE2D[a.kind] || [0, Infinity];
      e.hidden = !(k >= lo && k <= hi);
      if (!e.hidden) { const [sx, sy] = toScreen(a.x, a.y); e.style.transform = `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px) translate(-50%, -50%)`; }
    }
    opts.onFrame?.();
  }
  const clamp = () => {
    cx = Math.min(B.x[1], Math.max(B.x[0], cx)); cy = Math.min(B.y[1], Math.max(B.y[0], cy));
    k = Math.min(fitK() * 1.6, Math.max(0.5, k));
  };
  const fitK = () => Math.max((B.x[1] - B.x[0]) / (w || 1), (B.y[1] - B.y[0]) / (h || 1));
  function resize() {
    const r = surface.getBoundingClientRect(), first = !w;
    w = r.width; h = r.height;
    if (first && w) k = fitK();
    clamp(); draw();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(surface);
  function zoomAt(f, px, py) {
    const p = toWorld(px ?? w / 2, py ?? h / 2);
    k /= f; clamp();
    const q = toWorld(px ?? w / 2, py ?? h / 2);
    cx += p.x - q.x; cy += p.y - q.y; clamp(); draw();
  }
  // drag to move, two fingers or the wheel to zoom
  const ptrs = new Map();
  surface.addEventListener('pointerdown', e => { surface.setPointerCapture?.(e.pointerId); ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY}); });
  surface.addEventListener('pointermove', e => {
    const prev = ptrs.get(e.pointerId);
    if (!prev) return;
    if (ptrs.size === 1) { cx -= (e.clientX - prev.x) * k; cy += (e.clientY - prev.y) * k; ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY}); clamp(); draw(); }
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
    let best = null, bd = 12;
    spots.forEach(s => { const [sx, sy] = toScreen(s.x, s.y), d = Math.hypot(sx - px, sy - py); if (d < bd) { bd = d; best = s; } });
    if (best) { opts.onSpot?.(best.id); return; }
    const p = toWorld(px, py);
    opts.onPick?.(p.x, p.y);
  });
  const ctl = {
    mode: '2d', el, surface,
    project: (x, y) => toScreen(x, y),
    redraw: () => draw(),
    setMarker(m) { marker = m; draw(); },
    setNow(p) { now = p; draw(); },
    setSpots(list) {
      spots = list || [];
      spotEls.forEach(e => e.remove());
      spotEls = spots.map(() => dotEl('tpm-spot2'));
      layer.prepend(...spotEls);
      draw();
    },
    view(kind) {
      if (kind === 'now' && now) { cx = now.x; cy = now.y; k = Math.min(k, 3); }
      else if (kind !== 'top') { cx = (B.x[0] + B.x[1]) / 2; cy = (B.y[0] + B.y[1]) / 2; k = fitK(); }
      clamp(); draw();
    },
    zoom(f) { zoomAt(f); },
    centre(x, y) { cx = x; cy = y; clamp(); draw(); },
    keepInView(x, y) { const [sx, sy] = toScreen(x, y); if (sx < w * 0.1 || sx > w * 0.9 || sy < h * 0.1 || sy > h * 0.9) ctl.centre(x, y); },
    step() { return Math.max(4, Math.round(k * 12)); },
    where() { return {x: cx, y: cy, span: k * (h || 1)}; },
    resize,
    dispose() { ro.disconnect(); el.remove(); },
  };
  keys(surface, ctl, opts);
  resize();
  return ctl;
}
