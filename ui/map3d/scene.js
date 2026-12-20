// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Leonida 3D map: the three.js scene (loaded by map3d.js only where WebGL works). One scene for both styles and both
// cameras (2D is the same scene from straight above, north up, the buildings laid flat).
//
//   terrain    1024 m squares, each drawn at one of three spacings (128, 32 or 8 m) chosen by its size on the screen;
//              one shared grid per spacing, instanced, its heights read in the vertex shader from a texture array (a
//              layer per square), with a skirt so neighbours at other spacings leave no gap. The 128 and 32 m heights
//              come from the bundled terrain; the 8 m squares from the tile source (data.js createTiles), loaded
//              near the camera, at most a few at a time, the least used dropped.
//   ground     the picture painted by paint.js: the whole map once, and the part round the camera again, sharper,
//              when the camera rests
//   buildings  the Map and Night looks in 3D: the game's own map buildings (minimap.bin) raised to their heights, a
//              mesh per 1024 m square round the camera
//   places     one instanced sprite per place (atlas from icons.js), the same size on the screen at any distance,
//              drawn twice: normally, then faintly where a hill or a building hides them
//   levels     Below makes the terrain and the buildings see-through ghosts and the water clear, and draws the roads
//              that run under the ground; a floor of an interior cuts its buildings at that floor
// It draws only when something changed (requestAnimationFrame on demand), drops its resolution while a slow device
// moves the camera, and reports a lost WebGL context to the page (which falls back to the flat map).
import * as THREE from 'three';
import {terrainZ, terrainWet, cellAt, importAgain, loadImage, GM_KIND} from './data.js';
import {paint, prepareRoads, backdrop, createSat, MM_PAL, MM_PAL_NIGHT} from './paint.js';

export const VEX = 1.2;                    // heights drawn this many times taller (the relief reads better)
const FOV = 40;
const LODS = [{n: 129, step: 8}, {n: 33, step: 32}, {n: 9, step: 128}];
const TAU = 14;                            // pixels a terrain spacing may cover before the next finer one is used
const SKIRT = 40;
const NONE = -9999;
const MAP_ZK = 0.25;                       // the Map and Night looks: the ground's heights this much (a calm, near-flat map
                                           // the buildings stand on); the levels Below and the floors use the real heights

const GLSL_FOG = `
  uniform vec3 fogColor; uniform float fogNear; uniform float fogFar;
  vec3 fogged(vec3 c, float d) { return mix(c, fogColor, smoothstep(fogNear, fogFar, d)); }`;

export async function createScene(stage, B, opts = {}) {
  const small = Math.min(innerWidth, innerHeight) < 700 || matchMedia?.('(pointer: coarse)').matches;
  const renderer = new THREE.WebGLRenderer({antialias: !small, powerPreference: 'low-power', preserveDrawingBuffer: !!opts.keepFrame, alpha: false});
  const baseDpr = Math.min(window.devicePixelRatio || 1, small ? 1.5 : 2);
  let dpr = baseDpr;
  renderer.setPixelRatio(dpr);
  renderer.domElement.className = 'lm3-canvas';
  stage.prepend(renderer.domElement);
  const gl = renderer.getContext();
  const g = B.grid, ox = g.x0 + g.cols * g.size / 2, oy = g.y1 - g.rows * g.size / 2;
  const S = (x, y, z) => new THREE.Vector3(x - ox, z * VEX, -(y - oy));
  const T = B.world.terrain, L = B.meta.land;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(FOV, 1, 1, 300000);
  camera.rotation.order = 'YXZ';
  let w = 1, h = 1, frame = 0, disposed = false, look = {style: 'map', night: false}, flat = false, level = 'all', floorBox = null;
  const listeners = {frame: opts.onFrame, lost: opts.onLost, rest: opts.onRest};

  // ----------------------------------------------------------------------------------------------------- the ground
  const maxTex = Math.min(renderer.capabilities.maxTextureSize, small ? 2048 : 3072);
  const P = {game: null, land: null, roads: prepareRoads(B.world, g.x0, g.y1)};
  const lw = L.xMax - L.xMin, lh = L.yMax - L.yMin, bm = Math.max(lw, lh) / maxTex;
  const baseC = document.createElement('canvas');
  baseC.width = Math.round(lw / bm); baseC.height = Math.round(lh / bm);
  baseC.getContext('2d', {willReadFrequently: true});     // kept in memory: it goes to a texture, never to the screen
  const tex = c => { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; return t; };
  const baseTex = tex(baseC);
  const detC = document.createElement('canvas');
  detC.width = detC.height = small ? 2048 : 2560;
  detC.getContext('2d', {willReadFrequently: true});
  const detTex = tex(detC);
  const groundU = {
    baseTex: {value: baseTex}, detTex: {value: detTex}, landBox: {value: new THREE.Vector4(L.xMin, L.yMin, lw, lh)},
    detBox: {value: new THREE.Vector4(0, 0, 1, 1)}, detOn: {value: 0}, relief: {value: 0.55}, ghost: {value: 0}, seabed: {value: 0},
    sun: {value: new THREE.Vector3(-0.45, 0.8, 0.4).normalize()}, ambient: {value: 0.62}, night: {value: 0},
    fogColor: {value: new THREE.Color()}, fogNear: {value: 1e5}, fogFar: {value: 2e5}, origin: {value: new THREE.Vector2(ox, oy)},
    vex: {value: VEX}, flatK: {value: 1}, waterCut: {value: 0},
  };
  let painted = '', detAt = null;
  const plook = () => ({style: look.style === 'sat' ? 'terrain' : 'map', night: look.night});
  async function paintBase() {
    const key = look.style + (look.night ? 'n' : 'd');
    const pl = plook();
    if (painted === key) return;
    if (pl.style === 'terrain' && !P.land) {
      const img = await loadImage(B.base + 'land.webp');
      P.land = {img, xMin: L.xMin, xMax: L.xMax, yMin: L.yMin, yMax: L.yMax};
    }
    if (pl.style === 'map' && !P.game && opts.loadGameMap) P.game = await opts.loadGameMap();
    if (pl.style === 'map' && P.mm === undefined) P.mm = (await opts.loadMinimap?.()) || null;   // the game's own map shapes
    if (key !== look.style + (look.night ? 'n' : 'd') || disposed) return;     // the look changed meanwhile: its own call paints
    paint(baseC.getContext('2d'), P.satBase ? {...P, sat: P.satBase} : P, L.xMin, L.yMax, bm, baseC.width, baseC.height, 1.3, {...pl, blocks: true, satBias: -0.2});
    baseAt = P.satBase ? {x0: L.xMin, y1: L.yMax, mpp: bm, z: P.satBase.z, sat: P.satBase} : null;
    seaPx = null;
    baseTex.needsUpdate = true;
    painted = key; detAt = null;
    paintDetail(true);
    request();
  }
  // the part round the camera, at the screen's sharpness, when the camera rests somewhere new
  function paintDetail(force) {
    if (!painted || painted !== look.style + (look.night ? 'n' : 'd')) return;
    const c = cam, side = Math.min(16000, Math.max(700, c.dist * (flat ? 2.2 : 2.3)));
    if (!force && detAt && detAt.key === painted && Math.hypot(c.x - detAt.x, c.y - detAt.y) < detAt.side * 0.2 && side / detAt.side < 1.45 && detAt.side / side < 1.45) return;
    if (side > 14000) { groundU.detOn.value = 0; detAt = null; request(); return; }
    const mpp = side / detC.width, x0 = c.x - side / 2, y1 = c.y + side / 2;
    paint(detC.getContext('2d'), P, x0, y1, mpp, detC.width, detC.height, 1.5, {...plook(), blocks: true});
    detTex.needsUpdate = true;
    groundU.detBox.value.set(x0, y1 - side, side, side);
    groundU.detOn.value = 1;
    detAt = {x: c.x, y: c.y, side, key: painted, x0, y1, mpp};
    request();
  }

  const groundFrag = `
    uniform sampler2D baseTex; uniform sampler2D detTex; uniform vec4 landBox; uniform vec4 detBox; uniform float detOn;
    uniform float relief; uniform vec3 sun; uniform float ambient; uniform float ghost; uniform float night; uniform float waterCut;
    varying vec2 vWorld; varying vec3 vNormal; varying float vDist; varying float vWet;
    ${GLSL_FOG}
    void main() {
      if (waterCut > 0.5 && vWet > 0.5) discard;          // the water plane shows there
      vec2 ub = (vWorld - landBox.xy) / landBox.zw;
      vec3 col = texture2D(baseTex, ub).rgb;
      if (detOn > 0.5) {
        vec2 ud = (vWorld - detBox.xy) / detBox.zw;
        vec2 e = min(ud, 1.0 - ud);
        float k = smoothstep(0.0, 0.12, min(e.x, e.y));
        if (k > 0.0) col = mix(col, texture2D(detTex, ud).rgb, k);
      }
      vec3 n = normalize(vNormal);
      float lit = ambient + (1.0 - ambient) * max(dot(n, sun), 0.0) * 1.25;
      col *= mix(1.0, lit, relief);
      col = fogged(col, vDist);
      gl_FragColor = vec4(col, ghost > 0.0 ? ghost : 1.0);
      #include <colorspace_fragment>
    }`;

  // ---------------------------------------------------------------------------------------------------- the terrain
  const nTiles = g.cols * g.rows;
  const tileBox = new Array(nTiles);                   // [zMin, zMax] per square (from the 32 m heights)
  const cpu1 = new Float32Array(nTiles * LODS[1].n * LODS[1].n * 2);   // the 32 m heights, for picking and the camera
  function fillCoarse(lod, arr) {
    const {n, step} = LODS[lod];
    for (let row = 0; row < g.rows; row++) for (let col = 0; col < g.cols; col++) {
      const t = row * g.cols + col, x0 = g.x0 + col * g.size + 4, y1 = g.y1 - row * g.size - 4;
      let lo = Infinity, hi = -Infinity;
      for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
        const x = x0 + i * step, y = y1 - j * step, k = ((t * n + j) * n + i) * 2;
        const tz = terrainZ(T, x, y), wet = terrainWet(T, x, y);
        const gz = tz ?? -20;
        arr[k] = wet ? Math.min(gz, -1.5) : Math.max(gz, 0.3);
        arr[k + 1] = wet ? 0 : NONE;
        lo = Math.min(lo, arr[k]); hi = Math.max(hi, wet ? 0 : arr[k]);
      }
      if (lod === 1) tileBox[t] = [lo, hi];
    }
  }
  const lodTex = LODS.map((L2, lod) => {
    const depth = lod === 0 ? (small ? 14 : 36) : nTiles;
    const data = lod === 1 ? cpu1 : new Float32Array(L2.n * L2.n * depth * 2);
    if (lod === 1) fillCoarse(1, data);
    if (lod === 2) fillCoarse(2, data);
    const t = new THREE.DataArrayTexture(data, L2.n, L2.n, depth);
    t.format = THREE.RGFormat; t.type = THREE.FloatType; t.internalFormat = 'RG32F';
    t.minFilter = t.magFilter = THREE.NearestFilter; t.generateMipmaps = false; t.needsUpdate = true;
    return t;
  });
  function gridGeo(n) {
    // the grid's vertices (i, j, 0) and a skirt round it (the edge's vertices again, flagged 1, pushed down)
    const v = [], idx = [];
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) v.push(i, j, 0);
    for (let j = 0; j < n - 1; j++) for (let i = 0; i < n - 1; i++) { const a = j * n + i, b = a + 1, c = a + n, d = c + 1; idx.push(a, c, b, b, c, d); }
    const edge = [];
    for (let i = 0; i < n - 1; i++) edge.push([i, 0]);
    for (let j = 0; j < n - 1; j++) edge.push([n - 1, j]);
    for (let i = n - 1; i > 0; i--) edge.push([i, n - 1]);
    for (let j = n - 1; j > 0; j--) edge.push([0, j]);
    const base = v.length / 3;
    edge.forEach(([i, j]) => v.push(i, j, 1));
    for (let k = 0; k < edge.length; k++) {
      const [i, j] = edge[k], [i2, j2] = edge[(k + 1) % edge.length];
      const a = j * n + i, b = j2 * n + i2, c = base + k, d = base + (k + 1) % edge.length;
      idx.push(a, c, b, b, c, d, a, b, c, b, d, c);
    }
    const geo = new THREE.InstancedBufferGeometry();
    geo.setAttribute('grid', new THREE.Float32BufferAttribute(v, 3));
    geo.setIndex(idx);
    return geo;
  }
  const terrainVert = n => `
    uniform highp sampler2DArray hmap; uniform vec2 origin; uniform float vex; uniform float seabed; uniform float flatK;
    attribute vec3 grid; attribute vec4 tile;
    varying vec2 vWorld; varying vec3 vNormal; varying float vDist; varying float vWet;
    const float N = ${n}.0; const float STEP = ${1024 / (n - 1)}.0;
    float hAt(int i, int j, int layer) {
      vec2 t = texelFetch(hmap, ivec3(clamp(i, 0, ${n - 1}), clamp(j, 0, ${n - 1}), layer), 0).rg;
      return (t.y > -9000.0 && seabed < 0.5) ? max(t.x, t.y) : t.x;
    }
    void main() {
      int i = int(grid.x), j = int(grid.y), layer = int(tile.z);
      float z = hAt(i, j, layer);
      vec2 raw = texelFetch(hmap, ivec3(i, j, layer), 0).rg;
      vWet = raw.y > -9000.0 && raw.y > raw.x + 0.3 ? 1.0 : 0.0;
      float dx = hAt(i + 1, j, layer) - hAt(i - 1, j, layer), dy = hAt(i, j - 1, layer) - hAt(i, j + 1, layer);
      vNormal = normalize(vec3(-dx * vex, 2.0 * STEP, dy * vex));
      vec2 w = vec2(${g.x0}.0 + tile.x * 1024.0 + 4.0 + grid.x * STEP, ${g.y1}.0 - tile.y * 1024.0 - 4.0 - grid.y * STEP);
      vWorld = w;
      z = z * flatK - grid.z * ${SKIRT}.0 + tile.w * 1.8;   // over the game models' own ground where they are shown: our picture
                                                              // is the ground, their buildings stand out of it
      vec4 mv = modelViewMatrix * vec4(w.x - origin.x, z * vex, -(w.y - origin.y), 1.0);
      vDist = -mv.z;
      gl_Position = projectionMatrix * mv;
    }`;
  const terrain = LODS.map((L2, lod) => {
    const geo = gridGeo(L2.n), cap = lod === 0 ? lodTex[0].image.depth : nTiles;
    const attr = new THREE.InstancedBufferAttribute(new Float32Array(cap * 4), 4);
    attr.setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute('tile', attr);
    geo.instanceCount = 0;
    const mat = new THREE.ShaderMaterial({uniforms: {...groundU, hmap: {value: lodTex[lod]}}, vertexShader: terrainVert(L2.n), fragmentShader: groundFrag,
      polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1});
    const mesh = new THREE.Mesh(geo, mat);
    mesh.frustumCulled = false;
    mesh.renderOrder = 1;
    scene.add(mesh);
    return {mesh, attr, cap};
  });
  // the sea round the map, and the map's own picture on the water beyond the squares
  const seaMat = new THREE.ShaderMaterial({uniforms: groundU, vertexShader: `
      varying vec2 vWorld; varying vec3 vNormal; varying float vDist; varying float vWet; uniform vec2 origin;
      void main() { vWet = 1.0; vec4 wp = modelMatrix * vec4(position, 1.0); vWorld = vec2(wp.x + origin.x, -wp.z + origin.y); vNormal = vec3(0.0, 1.0, 0.0);
        vec4 mv = viewMatrix * wp; vDist = -mv.z; gl_Position = projectionMatrix * mv; }`, fragmentShader: groundFrag, transparent: false});
  // the picture's edge runs on out to sea (the texture clamps), so the open sea is one colour with no seam
  const sea = new THREE.Mesh(new THREE.PlaneGeometry(lw + 300000, lh + 300000).rotateX(-Math.PI / 2), seaMat);
  sea.position.copy(S((L.xMin + L.xMax) / 2, (L.yMin + L.yMax) / 2, -0.6));
  sea.renderOrder = 0;
  scene.add(sea);
  const farMat = new THREE.MeshBasicMaterial({color: 0x174a7c, fog: true});
  const farSea = new THREE.Mesh(new THREE.PlaneGeometry(400000, 400000).rotateX(-Math.PI / 2), farMat);
  farSea.position.y = -40;                             // well under the ground: a near-flat map never shows it through
  farSea.renderOrder = -1;
  scene.add(farSea);
  scene.fog = new THREE.Fog(0x9fd0e0, 1e5, 2e5);

  // the 8 m squares: a texture layer each, the least recently used given up for a new one
  const res = new Map();                               // tile index -> {layer, used, data}
  const freeLayers = Array.from({length: lodTex[0].image.depth}, (_, k) => k);
  let inFlight = 0;
  const wanted = new Set();
  function upload(t, data) {
    let layer = freeLayers.pop();
    if (layer === undefined) {
      let old = null;
      for (const [k, v] of res) if (!wantedNow.has(k) && (!old || v.used < old[1].used)) old = [k, v];
      if (!old) return false;
      layer = old[1].layer; res.delete(old[0]);
    }
    const n = LODS[0].n, arr = lodTex[0].image.data, off = layer * n * n * 2;
    for (let k = 0; k < n * n; k++) { arr[off + 2 * k] = data.ground[k]; const wv = data.water[k]; arr[off + 2 * k + 1] = Number.isNaN(wv) ? NONE : wv; }
    lodTex[0].addLayerUpdate(layer);
    lodTex[0].needsUpdate = true;
    res.set(t, {layer, used: performance.now(), data});
    return true;
  }
  function loadSome() {
    if (!opts.tiles) return;
    const list = [...wanted].filter(t => !res.has(t) && !loading.has(t) && !noTile.has(t));
    list.sort((a, b) => tileDist(a) - tileDist(b));
    while (inFlight < 4 && list.length) {
      const t = list.shift(), col = t % g.cols, row = (t / g.cols) | 0;
      loading.add(t); inFlight++;
      opts.tiles.get(col, row).then(d => {
        if (disposed) return;
        if (d) { if (upload(t, d)) redraw(); } else noTile.add(t);
      }).catch(() => noTile.add(t)).finally(() => { inFlight--; loading.delete(t); if (!disposed) loadSome(); });
    }
  }
  const loading = new Set(), noTile = new Set();
  let wantedNow = new Set();
  const tileCentre = t => [g.x0 + ((t % g.cols) + 0.5) * g.size, g.y1 - (((t / g.cols) | 0) + 0.5) * g.size];
  const tileDist = t => { const [x, y] = tileCentre(t); return Math.hypot(x - cam.x, y - cam.y); };

  // ---------------------------------------------------------------------------------- the Map look's buildings (3D)
  // The game's own map buildings (minimap.bin, the same outlines painted flat on the ground) raised to their own heights,
  // one mesh per 1024 m square near the camera, in the Map and Night looks in 3D only: flat roofs a shade lighter than
  // the walls, the walls lit by their side to the sun, faded into the distance like the ground
  const bU = {roof: {value: new THREE.Color()}, wall: {value: new THREE.Color()}, alpha: {value: 1},
    fogColor: groundU.fogColor, fogNear: groundU.fogNear, fogFar: groundU.fogFar};
  const bMat = new THREE.ShaderMaterial({uniforms: bU, side: THREE.DoubleSide, vertexShader: `
      attribute float shade; varying float vShade; varying float vDist;
      void main() { vShade = shade; vec4 mv = modelViewMatrix * vec4(position, 1.0); vDist = -mv.z; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `
      uniform vec3 roof; uniform vec3 wall; uniform float alpha; varying float vShade; varying float vDist;
      ${GLSL_FOG}
      void main() {
        vec3 c = vShade > 1.5 ? roof : wall * vShade;
        gl_FragColor = vec4(fogged(c, vDist), alpha);
        #include <colorspace_fragment>
      }`});
  const bGroup = new THREE.Group();
  bGroup.renderOrder = 2;
  scene.add(bGroup);
  const bCells = new Map();                            // square key -> mesh (null: nothing there)
  const SUN2 = [-0.55, 0.83];                          // the light's direction on the ground (from the north-west)
  // the game's own map buildings (minimap.bin): each outline (a stepped tower is one outline per roof height) raised from
  // the calm ground by its own height, the roof cut into triangles (holes kept), a wall along every edge
  function mmBuildingsFor(key) {
    const L = P.mm.squares.get(key)?.bld;
    if (!L || !L.polys.length) { bCells.set(key, null); return null; }
    const pos = [], sh = [], idx = [];
    let v = 0;
    const put = (x, y, z, s2) => { pos.push(x - ox, z * VEX, -(y - oy)); sh.push(s2); return v++; };
    for (let f = 0; f < L.polys.length; f++) {
      const rings = L.polys[f], outer = rings[0];
      if (!outer || outer.length < 6) continue;
      let cx = 0, cy = 0;
      for (let k = 0; k < outer.length; k += 2) { cx += outer[k]; cy += outer[k + 1]; }
      cx /= outer.length / 2; cy /= outer.length / 2;
      const gz = Math.max(0, heightAt(cx, cy)) * MAP_ZK, z0 = gz - 1.5, z1 = gz + Math.max(2, Math.min(320, L.h[f]));
      const vec = r => { const a = []; for (let k = 0; k < r.length; k += 2) a.push(new THREE.Vector2(r[k], r[k + 1])); return a; };
      const contour = vec(outer), holes = rings.slice(1).filter(r => r.length >= 6).map(vec);
      let tris;
      try { tris = THREE.ShapeUtils.triangulateShape(contour, holes); } catch { continue; }
      const all = contour.concat(...holes), r0 = v;
      for (const p2 of all) put(p2.x, p2.y, z1, 2);
      for (const t of tris) idx.push(r0 + t[0], r0 + t[1], r0 + t[2]);
      for (const r of [outer, ...rings.slice(1)]) {
        const n = r.length / 2;
        let area = 0;
        for (let k = 0; k < n; k++) { const k2 = (k + 1) % n; area += r[2 * k] * r[2 * k2 + 1] - r[2 * k2] * r[2 * k + 1]; }
        const sgn = area >= 0 ? 1 : -1;
        for (let k = 0; k < n; k++) {
          const k2 = (k + 1) % n, ax = r[2 * k], ay = r[2 * k + 1], bx = r[2 * k2], by = r[2 * k2 + 1];
          const len = Math.hypot(bx - ax, by - ay) || 1, nx = sgn * (by - ay) / len, ny = -sgn * (bx - ax) / len;
          const lit = 0.74 + 0.2 * Math.max(-1, Math.min(1, -(nx * SUN2[0] + ny * SUN2[1])));
          const w0 = put(ax, ay, z0, lit), w1 = put(bx, by, z0, lit), w2 = put(bx, by, z1, lit), w3 = put(ax, ay, z1, lit);
          idx.push(w0, w1, w2, w0, w2, w3);
        }
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('shade', new THREE.Float32BufferAttribute(sh, 1));
    geo.setIndex(v > 65535 ? new THREE.Uint32BufferAttribute(idx, 1) : new THREE.Uint16BufferAttribute(idx, 1));
    geo.computeBoundingSphere();
    const m = new THREE.Mesh(geo, bMat);
    m.renderOrder = 2; m.visible = false;
    bGroup.add(m);
    bCells.set(key, m);
    return m;
  }
  function buildingsFor(key) {
    if (bCells.has(key)) return bCells.get(key);
    if (P.mm) return mmBuildingsFor(key);
    bCells.set(key, null);
    return null;
  }
  function buildingsChoose(visible) {
    for (const m of bCells.values()) if (m) m.visible = false;
    const on = look.style === 'map' && zk() === MAP_ZK && P.mm && cam.dist < 7000;
    bGroup.visible = !!on;
    if (!on) return;
    const mp = look.night ? MM_PAL_NIGHT : MM_PAL;
    bU.roof.value.set(mp.bld);
    bU.wall.value.set(mp.bldSide);
    let made = 0;
    for (const [t, d] of visible) {
      if (d > Math.max(2500, cam.dist * 1.4)) continue;
      const col = t % g.cols, row = (t / g.cols) | 0, key = Math.round((g.x0 + col * g.size) / 1024) + '_' + Math.round((g.y1 - (row + 1) * g.size) / 1024);
      if (!bCells.has(key)) { if (made >= 3) { redraw(); continue; } made++; }   // a few new squares a frame
      const m = buildingsFor(key);
      if (m) m.visible = true;
    }
  }

  // --------------------------------------------------------------------------------------------------- the places
  const mGeo = new THREE.InstancedBufferGeometry();
  mGeo.setAttribute('position', new THREE.Float32BufferAttribute([-0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0], 3));
  mGeo.setIndex([0, 1, 2, 0, 2, 3]);
  mGeo.instanceCount = 0;
  const mU = {atlas: {value: null}, cells: {value: new THREE.Vector2(16, 1)}, viewport: {value: new THREE.Vector2(1, 1)}, size: {value: 34},
    passAlpha: {value: 1}, vex: groundU.vex, flatK: groundU.flatK, ticks: {value: new THREE.Vector3(0, 0, 0)}};
  const mVert = `
    uniform vec2 viewport; uniform float size; uniform float vex; uniform float flatK;
    attribute vec3 iPos; attribute vec4 iState; attribute float iCell;
    varying vec2 vUv; varying float vAlpha; varying float vCell; varying float vBadge; varying float vSel;
    void main() {
      vUv = position.xy + vec2(0.5, 0.0);
      vCell = iCell; vBadge = iState.z; vSel = iState.w; vAlpha = iState.y;
      if (iState.x <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
      vec4 clip = projectionMatrix * modelViewMatrix * vec4(iPos.x, (iPos.y * flatK + 1.5) * vex, iPos.z, 1.0);
      float px = size * iState.x * (iState.w > 0.5 ? 1.25 : 1.0);
      clip.xy += position.xy * px * 2.0 / viewport * clip.w;
      clip.z -= 0.0015 * clip.w;
      gl_Position = clip;
    }`;
  const mFrag = `
    uniform sampler2D atlas; uniform vec2 cells; uniform float passAlpha; uniform vec3 ticks;
    varying vec2 vUv; varying float vAlpha; varying float vCell; varying float vBadge; varying float vSel;
    vec4 cellAt(float c, vec2 uv) {
      vec2 o = vec2(mod(c, cells.x), floor(c / cells.x));
      return texture2D(atlas, (o + vec2(uv.x, 1.0 - uv.y)) / cells);
    }
    void main() {
      vec4 col = cellAt(vCell, vUv);
      if (vSel > 0.5) {
        float d = distance(vUv, vec2(0.5, 0.594));
        float ring = smoothstep(0.36, 0.385, d) * (1.0 - smoothstep(0.45, 0.475, d));
        col = mix(col, vec4(1.0, 0.18, 0.53, 1.0), ring);
        col.a = max(col.a, ring);
      }
      if (vBadge > 0.5) {
        vec2 b = (vUv - vec2(0.62, 0.64)) / 0.36;
        if (b.x >= 0.0 && b.x <= 1.0 && b.y >= 0.0 && b.y <= 1.0) {
          float c = vBadge < 1.5 ? ticks.x : vBadge < 2.5 ? ticks.y : ticks.z;
          vec4 bc = cellAt(c, b);
          col = vec4(mix(col.rgb, bc.rgb, bc.a), max(col.a, bc.a));
        }
      }
      float a = col.a * vAlpha * passAlpha;
      if (a < 0.02) discard;
      gl_FragColor = vec4(col.rgb, a);
      #include <colorspace_fragment>
    }`;
  const mMat = new THREE.ShaderMaterial({uniforms: mU, vertexShader: mVert, fragmentShader: mFrag, transparent: true, depthWrite: false});
  const mGhostMat = new THREE.ShaderMaterial({uniforms: {...mU, passAlpha: {value: 0.28}}, vertexShader: mVert, fragmentShader: mFrag, transparent: true,
    depthWrite: false, depthFunc: THREE.GreaterDepth});
  const mMesh = new THREE.Mesh(mGeo, mMat), mGhost = new THREE.Mesh(mGeo, mGhostMat);
  mMesh.frustumCulled = mGhost.frustumCulled = false;
  mMesh.renderOrder = 20; mGhost.renderOrder = 19;
  scene.add(mGhost, mMesh);
  let mState = null;
  function setPlaces(PL, A, states) {
    const n = PL.n, pos = new Float32Array(3 * n), cell = new Float32Array(n);
    mState = new THREE.InstancedBufferAttribute(states || new Float32Array(4 * n), 4);
    mState.setUsage(THREE.DynamicDrawUsage);
    for (let i = 0; i < n; i++) {
      pos[3 * i] = PL.x[i] - ox; pos[3 * i + 1] = PL.z[i]; pos[3 * i + 2] = -(PL.y[i] - oy);
      cell[i] = A.index.get(PL.cats[PL.cat[i]].id) ?? 0;
    }
    mGeo.setAttribute('iPos', new THREE.InstancedBufferAttribute(pos, 3));
    mGeo.setAttribute('iCell', new THREE.InstancedBufferAttribute(cell, 1));
    mGeo.setAttribute('iState', mState);
    mGeo.instanceCount = n;
    const at = new THREE.CanvasTexture(A.canvas);
    at.colorSpace = THREE.SRGBColorSpace; at.flipY = false; at.generateMipmaps = true; at.minFilter = THREE.LinearMipmapLinearFilter;
    mU.atlas.value = at;
    mU.cells.value.set(A.cols, A.rows);
    mU.ticks.value.set(A.tick, A.up, A.down);
    request();
    return mState.array;
  }

  // ---------------------------------------------------------------------------------------- roads under the ground
  let underRoads = null;
  function buildUnderRoads() {
    const v = [];
    for (const kind of ['motorway', 'main', 'street', 'minor', 'rail']) for (const Lp of B.world.roads[kind] || []) {
      for (let k = 0; k + 5 < Lp.length; k += 3) {
        const ax = Lp[k], ay = Lp[k + 1], az = Lp[k + 2], bx = Lp[k + 3], by = Lp[k + 4], bz = Lp[k + 5];
        const ta = terrainZ(T, ax, ay), tb = terrainZ(T, bx, by);
        if (ta === null || tb === null || !(az < ta - 3 && bz < tb - 3)) continue;
        const p = S(ax, ay, az + 0.5), q = S(bx, by, bz + 0.5);
        v.push(p.x, p.y, p.z, q.x, q.y, q.z);
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
    underRoads = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({color: 0xffb547, transparent: true, opacity: 0.95, depthTest: false}));
    underRoads.renderOrder = 15;
    underRoads.visible = false;
    scene.add(underRoads);
  }
  // the interiors near the camera as outlined boxes; the chosen floor as a slab
  const iMat = new THREE.LineBasicMaterial({color: 0x7fd3ff, transparent: true, opacity: 0.7, depthTest: true});
  let iLines = null, iKey = '';
  const slab = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({color: 0xff2e88, transparent: true, opacity: 0.28, depthWrite: false}));
  slab.visible = false; slab.renderOrder = 16;
  scene.add(slab);
  function interiorsNear(list) {
    const key = list.join(',');
    if (key === iKey) return;
    iKey = key;
    if (iLines) { scene.remove(iLines); iLines.geometry.dispose(); iLines = null; }
    if (!list.length) return;
    const v = [];
    for (const k of list) {
      const b = B.m3.interiors[k], a = S(b[0], b[1], b[4]), c = S(b[2], b[3], b[5]);
      const xs = [a.x, c.x], ys = [a.y, c.y], zs = [a.z, c.z];
      for (const y of ys) for (const [p, q] of [[[0, 0], [1, 0]], [[1, 0], [1, 1]], [[1, 1], [0, 1]], [[0, 1], [0, 0]]]) v.push(xs[p[0]], y, zs[p[1]], xs[q[0]], y, zs[q[1]]);
      for (const xi of [0, 1]) for (const zi of [0, 1]) v.push(xs[xi], ys[0], zs[zi], xs[xi], ys[1], zs[zi]);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
    iLines = new THREE.LineSegments(geo, iMat);
    iLines.renderOrder = 14;
    scene.add(iLines);
  }

  // ------------------------------------------------------------------------------------------------------ the camera
  let cam = {x: (g.x0 + g.x0 + g.cols * g.size) / 2, y: oy, dist: 30000, tilt: 0, bearing: 0};
  const v3 = new THREE.Vector3(), euler = new THREE.Euler(0, 0, 0, 'YXZ');
  let pivotZ = 0;
  function heightAt(x, y) {
    const t = tileOf(x, y);
    if (t >= 0 && res.has(t)) {
      const r = res.get(t), d = r.data, n = d.n, fx = (x - d.x0 - 4) / 8, fy = (d.y1 - 4 - y) / 8;
      const i = Math.max(0, Math.min(n - 2, Math.floor(fx))), j = Math.max(0, Math.min(n - 2, Math.floor(fy))), u = Math.min(1, Math.max(0, fx - i)), v = Math.min(1, Math.max(0, fy - j));
      const at = (a, b) => { const k = b * n + a, gz = d.ground[k], wz = d.water[k]; return level === 'below' || Number.isNaN(wz) ? gz : Math.max(gz, wz); };
      return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v;
    }
    if (t >= 0) {
      const n = LODS[1].n, st = LODS[1].step, col = t % g.cols, row = (t / g.cols) | 0;
      const fx = (x - (g.x0 + col * g.size + 4)) / st, fy = (g.y1 - row * g.size - 4 - y) / st;
      const i = Math.max(0, Math.min(n - 2, Math.floor(fx))), j = Math.max(0, Math.min(n - 2, Math.floor(fy))), u = Math.min(1, Math.max(0, fx - i)), v = Math.min(1, Math.max(0, fy - j));
      const at = (a, b) => { const k = ((t * n + b) * n + a) * 2; return level === 'below' || cpu1[k + 1] <= NONE ? cpu1[k] : Math.max(cpu1[k], cpu1[k + 1]); };
      return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v;
    }
    return 0;
  }
  const tileOf = (x, y) => { const col = Math.floor((x - g.x0) / g.size), row = Math.floor((g.y1 - y) / g.size); return col < 0 || row < 0 || col >= g.cols || row >= g.rows ? -1 : row * g.cols + col; };
  function applyCam() {
    const gz = flat ? 0 : heightAt(cam.x, cam.y);
    pivotZ = Number.isFinite(gz) ? Math.max(-30, gz) : 0;
    const tgt = S(cam.x, cam.y, pivotZ);
    euler.set(-(Math.PI / 2 - cam.tilt * Math.PI / 180), -cam.bearing * Math.PI / 180, 0, 'YXZ');
    v3.set(0, 0, cam.dist).applyEuler(euler);
    camera.position.copy(tgt).add(v3);
    camera.rotation.copy(euler);
    camera.near = Math.max(0.5, Math.min(200, cam.dist * 0.01));
    camera.far = cam.dist * 8 + 80000;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld(true);
  }
  // keep the camera above the ground (30 m), tilting it up if need be; returns the camera state used
  function setCam(c) {
    cam = {...c};
    for (let k = 0; k < 24; k++) {
      applyCam();
      const wx = camera.position.x + ox, wy = -camera.position.z + oy, floor = (Math.max(0, heightAt(wx, wy)) + 30) * VEX;
      if (camera.position.y >= floor || cam.tilt <= 0) break;
      cam.tilt = Math.max(0, cam.tilt - 3);
    }
    request();
    return cam;
  }

  // ----------------------------------------------------------------------------------------------------- picking
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  function rayAt(px, py) { ndc.set(px / w * 2 - 1, -(py / h) * 2 + 1); ray.setFromCamera(ndc, camera); return ray.ray; }
  function pickPlane(px, py, z = pivotZ) {
    const r = rayAt(px, py), dy = r.direction.y;
    if (Math.abs(dy) < 1e-6) return null;
    const t = (z * VEX - r.origin.y) / dy;
    if (t <= 0) return null;
    const p = r.origin.clone().addScaledVector(r.direction, t);
    return {x: p.x + ox, y: -p.z + oy, z};
  }
  // the ground under a pixel: march along the ray until it is under the terrain, then halve the step
  function pickGround(px, py) {
    const r = rayAt(px, py), o = r.origin, d = r.direction;
    const below = t => { const x = o.x + d.x * t + ox, y = -(o.z + d.z * t) + oy, z = (o.y + d.y * t) / VEX; return z <= (flat ? 0 : heightAt(x, y) * zk()); };
    let t0 = 0, step = Math.max(4, cam.dist / 200), t = step, far = cam.dist * 12 + 20000;
    while (t < far && !below(t)) { t0 = t; t += step; step *= 1.04; }
    if (t >= far) return pickPlane(px, py, 0);
    for (let k = 0; k < 24; k++) { const m = (t0 + t) / 2; if (below(m)) t = m; else t0 = m; }
    const x = o.x + d.x * t + ox, y = -(o.z + d.z * t) + oy;
    return {x, y, z: flat ? 0 : heightAt(x, y)};
  }
  function project(x, y, z) {
    v3.set(x - ox, ((z ?? heightAt(x, y)) * zk() + 1.5) * VEX, -(y - oy)).project(camera);
    if (v3.z > 1 || v3.z < -1) return [NaN, NaN, false];
    return [(v3.x + 1) / 2 * w, (1 - v3.y) / 2 * h, Math.abs(v3.x) <= 1.2 && Math.abs(v3.y) <= 1.2];
  }

  // how much of the ground's real height is drawn (see MAP_ZK)
  function zk() { return flat ? 0.02 : look.style === 'map' && (level === 'all' || level === 'above' || level === 'street') ? MAP_ZK : 1; }
  function updateZk() { const k = zk(); if (groundU.flatK.value !== k) { groundU.flatK.value = k; detAt = null; } }

  // ------------------------------------------------------------------------------------------------ sky and light
  const SUN = new THREE.Vector3(-0.5, 0.62, 0.6).normalize();          // late afternoon, from the south-west
  groundU.sun.value.copy(SUN);
  const skyU = {zenith: {value: new THREE.Color()}, horizon: {value: new THREE.Color()}, glow: {value: new THREE.Color()}, sunDir: {value: SUN}};
  const sky = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 24), new THREE.ShaderMaterial({uniforms: skyU, side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false,
    vertexShader: `varying vec3 vDir; void main() { vDir = position; vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0); gl_Position = vec4(p.xy, p.w * 0.99999, p.w); }`,
    fragmentShader: `uniform vec3 zenith; uniform vec3 horizon; uniform vec3 glow; uniform vec3 sunDir; varying vec3 vDir;
      void main() {
        vec3 d = normalize(vDir);
        float h = d.y;
        vec3 col = mix(horizon, zenith, pow(clamp(h, 0.0, 1.0), 0.55));
        col = mix(col, horizon * 0.92, smoothstep(0.0, -0.25, h));
        float s = max(dot(d, normalize(sunDir)), 0.0);
        col += glow * (pow(s, 6.0) * 0.25 + pow(s, 64.0) * 0.5 + pow(s, 900.0) * 2.0);
        gl_FragColor = vec4(col, 1.0);
        #include <colorspace_fragment>
      }`}));
  sky.renderOrder = -20; sky.frustumCulled = false;
  scene.add(sky);
  const hemi = new THREE.HemisphereLight(0xffffff, 0x9a9585, 2.1), sunLight = new THREE.DirectionalLight(0xfff0dc, 1.7);
  sunLight.position.copy(SUN);
  scene.add(hemi, sunLight);

  // ------------------------------------------------------------------------------------------------------ water
  // the sea, lakes and canals in the Satellite look: coloured by the depth under them (our seabed heights), the sky in
  // it at a low angle, a glint of the sun on small waves
  const depthTex = (() => {
    const a = new Uint8Array(T.w * T.h);
    for (let i = 0; i < a.length; i++) { const v = T.v[i]; a[i] = !v ? 255 : (v & 0x8000) ? Math.min(255, Math.max(0, Math.round(-((v & 0x7fff) / 20 - 100) * 5))) : 0; }
    const t = new THREE.DataTexture(a, T.w, T.h, THREE.RedFormat, THREE.UnsignedByteType);
    t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true;
    return t;
  })();
  const waterU = {depthTex: {value: depthTex}, tbox: {value: new THREE.Vector4(T.x0, T.y0, T.step * (T.w - 1), T.step * (T.h - 1))}, origin: groundU.origin,
    shallow: {value: new THREE.Color()}, deep: {value: new THREE.Color()}, skyCol: {value: new THREE.Color()}, sunDir: {value: SUN}, sunCol: {value: new THREE.Color()},
    fogColor: groundU.fogColor, fogNear: groundU.fogNear, fogFar: groundU.fogFar, ghost: {value: 0}};
  const water = new THREE.Mesh(new THREE.PlaneGeometry(400000, 400000, 1, 1).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({uniforms: waterU,
    vertexShader: `varying vec3 vWp; varying float vDist;
      void main() { vec4 wp = modelMatrix * vec4(position, 1.0); vWp = wp.xyz; vec4 mv = viewMatrix * wp; vDist = -mv.z; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform sampler2D depthTex; uniform vec4 tbox; uniform vec2 origin; uniform vec3 shallow; uniform vec3 deep; uniform vec3 skyCol;
      uniform vec3 sunDir; uniform vec3 sunCol; uniform float ghost; varying vec3 vWp; varying float vDist;
      ${GLSL_FOG}
      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
      void main() {
        vec2 w = vec2(vWp.x + origin.x, -vWp.z + origin.y);
        vec2 uv = vec2((w.x - tbox.x) / tbox.z, (tbox.y - w.y) / tbox.w);
        float depth = (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) ? 51.0 : texture2D(depthTex, vec2(uv.x, uv.y)).r * 51.0;
        if (depth < 0.12) discard;                          // land on our heights: the ground there shows
        vec2 q = w * 0.045;
        float nx = noise(q) - noise(q + vec2(3.1, 0.0)) + 0.5 * (noise(q * 3.7) - noise(q * 3.7 + vec2(1.7, 0.0)));
        float nz = noise(q + vec2(0.0, 5.3)) - noise(q + vec2(0.0, 8.1)) + 0.5 * (noise(q * 3.7 + vec2(0.0, 2.9)) - noise(q * 3.7 + vec2(4.4, 2.9)));
        vec3 n = normalize(vec3(nx * 0.16, 1.0, nz * 0.16));
        vec3 v = normalize(cameraPosition - vWp);
        vec3 col = mix(shallow, deep, smoothstep(0.5, 28.0, depth));
        float fres = pow(1.0 - max(dot(n, v), 0.0), 4.0);
        col = mix(col, skyCol, clamp(fres * 0.65, 0.0, 0.65));
        float spec = pow(max(dot(reflect(-v, n), normalize(sunDir)), 0.0), 220.0);
        col += sunCol * spec * 1.6;
        col = mix(col, shallow * 1.25, (1.0 - smoothstep(0.0, 1.2, depth)) * 0.35);
        col = fogged(col, vDist);
        gl_FragColor = vec4(col, ghost > 0.0 ? ghost : 1.0);
        #include <colorspace_fragment>
      }`}));
  water.position.y = -0.4 * VEX;
  water.renderOrder = 0; water.frustumCulled = false; water.visible = false;
  scene.add(water);

  // ------------------------------------------------------------------------------- the game's models (map art)
  // Per 1024 m cell, the overview tile when it is in view and the closer one near the camera (the least used closer
  // ones given up); a cell with either shown hides our own terrain and boxes there, which stay as the fallback
  let art = null, artOn = false, gltf = null, gltfP = null, artFlight = 0, artNight = false;
  const artCells = new Map(), artMats = new Set(), artShown = new Set();
  const NEAR_CAP = small ? 8 : 20;
  const artCell = t => { let c = artCells.get(t); if (!c) artCells.set(t, c = {overview: {st: 0, obj: null}, near: {st: 0, obj: null, used: 0}}); return c; };
  async function artLoad(t, tier, tile) {
    const slot = artCell(t)[tier];
    slot.st = 1; artFlight++;
    try {
      if (!gltf) {
        gltfP ||= importAgain('three/addons/loaders/GLTFLoader.js').then(m => { const l = new m.GLTFLoader(); l.setCrossOrigin('anonymous'); return l; }, e => { gltfP = null; throw e; });
        gltf = await gltfP;
      }
      const r = await fetch(tile.file, {credentials: 'omit', mode: 'cors', cache: 'force-cache'});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const buf = await r.arrayBuffer();
      opts.checkGlb?.(buf);
      const g2 = await gltf.parseAsync(buf, new URL('.', tile.file).href);
      const o = g2.scene, drop = [];
      o.updateMatrixWorld(true);
      const dry = await dryMask();
      o.traverse(m => { if (m.isMesh) dropGround(m, dry); });
      o.position.set(-ox, 0, oy);
      o.scale.set(1, VEX, 1);
      o.traverse(m => {
        if (!m.isMesh) return;
        const old = m.material, name = old?.name || '';
        if (name === 'water') {
          m.geometry.computeBoundingBox();
          if (m.geometry.boundingBox.max.y < 3) { drop.push(m); return; }      // the sea: our own water is drawn there
        }
        // unlit: the models' pictures carry the game's own light (vertex colours where a building has no picture)
        const mat = new THREE.MeshBasicMaterial({map: old.map || null, vertexColors: !!m.geometry.attributes.color,
          color: old.map || m.geometry.attributes.color ? 0xffffff : name === 'untextured' ? 0xa7a196 : old.color,
          side: THREE.DoubleSide, alphaTest: old.alphaTest || 0, transparent: false, fog: true});
        mat.userData.day = mat.color.clone();
        old.dispose?.();
        m.material = mat; artMats.add(mat);
        m.renderOrder = 3;
      });
      for (const m of drop) { m.parent.remove(m); m.geometry.dispose(); m.material.dispose(); }
      o.visible = false;
      o.matrixAutoUpdate = false; o.updateMatrix(); o.updateMatrixWorld(true);
      if (disposed) { dropArt(o); return; }
      slot.obj = o; slot.st = 2; slot.used = performance.now();
      scene.add(o);
      ghostArt();
      redraw();
    } catch (e) {
      slot.st = 3; opts.log?.('map art ' + tile.key + ': ' + (e?.message || e));
      setTimeout(() => { if (slot.st === 3) { slot.st = 0; redraw(); } }, 20000);       // try again later (a dropped connection)
    }
    finally { artFlight--; if (!disposed) redraw(); }
  }
  // the models' own ground goes: a near-level triangle within GROUND_M of our terrain is ground (our picture is drawn
  // there); roofs, bridges and raised roads stay
  const GROUND_M = 6, LOW_M = 5, pa = new THREE.Vector3(), pb = new THREE.Vector3(), pc = new THREE.Vector3(), nrm = new THREE.Vector3();
  // where the game's models may stand: our land outline (gamemap.bin) and a corridor along every road (bridges), as an
  // 8 m raster made once; a model triangle over open water off the roads (a docked ship, a pier's end, a breakwater)
  // goes, so nothing hangs over the sea
  let dryP = null;
  function dryMask() {
    return dryP ||= (async () => {
      try {
        const game = P.game || (P.game = await opts.loadGameMap?.());
        if (!game) return null;
        const cell = 8, x0 = L.xMin, y1 = L.yMax, W = Math.ceil(lw / cell), H = Math.ceil(lh / cell);
        const c = document.createElement('canvas'); c.width = W; c.height = H;
        const ctx = c.getContext('2d', {willReadFrequently: true});
        ctx.setTransform(1 / cell, 0, 0, -1 / cell, -x0 / cell, y1 / cell);
        ctx.fillStyle = '#fff';
        for (const Lr of game.layers) if (Lr.kind === GM_KIND.land) for (const ch of Lr.chunks) {
          const p = new Path2D();
          for (const sh of ch.shapes) for (const r of sh) { p.moveTo(r[0], r[1]); for (let j = 2; j < r.length; j += 2) p.lineTo(r[j], r[j + 1]); p.closePath(); }
          ctx.fill(p, 'evenodd');
        }
        ctx.strokeStyle = '#fff'; ctx.lineWidth = 40; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
        for (const k of ['motorway', 'main', 'street', 'minor', 'rail']) for (const sq of P.roads[k] || []) {
          const p = new Path2D(), a = sq.pts;
          for (let j = 0; j < a.length; j += 2) { if (Number.isNaN(a[j])) { p.moveTo(a[j + 2], a[j + 3]); j += 2; } else p.lineTo(a[j], a[j + 1]); }
          ctx.stroke(p);
        }
        const d = ctx.getImageData(0, 0, W, H).data, m = new Uint8Array(W * H);
        for (let k = 0; k < W * H; k++) m[k] = d[4 * k] > 100 ? 1 : 0;
        return {m, W, H, x0, y1, cell};
      } catch (e) { opts.log?.('map: the land mask ' + (e?.message || e)); return null; }
    })();
  }
  const isDry = (D, x, y) => { const c = Math.floor((x - D.x0) / D.cell), r = Math.floor((D.y1 - y) / D.cell); return c >= 0 && r >= 0 && c < D.W && r < D.H && D.m[r * D.W + c] === 1; };
  function dropGround(m, dry) {
    const g2 = m.geometry, P2 = g2.getAttribute('position');
    if (!P2) return;
    const idx = g2.index ? g2.index.array : null, n = idx ? idx.length : P2.count, keep = [];
    const at = (k, v) => v.fromBufferAttribute(P2, idx ? idx[k] : k).applyMatrix4(m.matrixWorld);
    for (let k = 0; k + 2 < n; k += 3) {
      at(k, pa); at(k + 1, pb); at(k + 2, pc);
      nrm.subVectors(pb, pa).cross(pc.clone().sub(pa));
      const len = nrm.length() || 1, flatTri = Math.abs(nrm.y / len) > 0.92;
      const cx = (pa.x + pb.x + pc.x) / 3, cy = -(pa.z + pb.z + pc.z) / 3, ch = (pa.y + pb.y + pc.y) / 3, top = Math.max(pa.y, pb.y, pc.y);
      const gz = Math.max(0, heightAt(cx, cy));
      if (flatTri && ch < gz + GROUND_M || top < gz + LOW_M) continue;     // ground, banks, kerbs and low clutter
      if (dry && !isDry(dry, cx, cy)) continue;                              // over the water, off the roads
      keep.push(idx ? idx[k] : k, idx ? idx[k + 1] : k + 1, idx ? idx[k + 2] : k + 2);
    }
    if (keep.length === n) return;
    g2.setIndex(keep);
  }
  function dropArt(o) {
    o.traverse(m => { if (m.isMesh) { m.geometry.dispose(); m.material.map?.dispose(); artMats.delete(m.material); m.material.dispose(); } });
    o.parent?.remove(o);
  }
  function nearGc() {
    const list = [...artCells.entries()].filter(([, c]) => c.near.st === 2).sort((a, b) => a[1].near.used - b[1].near.used);
    for (let k = 0; k < list.length - NEAR_CAP; k++) { const [t, c] = list[k]; if (artShown.has(t) && c.near.obj?.visible) continue; dropArt(c.near.obj); c.near = {st: 0, obj: null, used: 0}; }
  }
  // which art each visible cell shows: called from chooseTiles with [t, distance] per visible cell
  function artChoose(visible) {
    artShown.clear();
    for (const c of artCells.values()) { if (c.overview.obj) c.overview.obj.visible = false; if (c.near.obj) c.near.obj.visible = false; }
    if (!artOn || cam.dist > 11000) return;           // far out, the picture on the terrain is the same view for less
    const nearD = 2000 * Math.min(1.6, Math.max(0.7, h / 900)), wants = [], now = performance.now();
    for (const [t, d] of visible) {
      const key = (t % g.cols) + '_' + ((t / g.cols) | 0), ov = art.overview.get(key), nr = art.near.get(key), c = artCell(t);
      if (ov && c.overview.st === 0 && d < 9000) wants.push([d, t, 'overview', ov]);
      if (nr && opts.nearArt === true && d < nearD && c.near.st === 0) wants.push([d * 0.5, t, 'near', nr]);
      let o = null;
      if (c.near.st === 2 && d < nearD * 1.25) { o = c.near.obj; c.near.used = now; }
      else if (c.overview.st === 2) o = c.overview.obj;
      if (o) { o.visible = true; artShown.add(t); }
    }
    wants.sort((a, b) => a[0] - b[0]);
    for (const [, t, tier, tile] of wants) { if (artFlight >= 6) break; artLoad(t, tier, tile); }
    nearGc();
  }
  function ghostArt() {
    const below = level === 'below', floor = typeof level === 'object';
    for (const m of artMats) {
      const want = below ? 0.2 : floor ? 0.45 : 1;
      if (m.opacity === want && m.transparent === want < 1) continue;
      m.opacity = want; m.transparent = want < 1; m.depthWrite = !below; m.needsUpdate = true;
    }
  }
  // the map art: its models (artChoose) and its picture, painted on our terrain: each tile, as it comes, drawn straight
  // onto the picture of the part round the camera and onto the whole map's (each with its own tile cache); the textures
  // go to the GPU at most every half second (the whole map's every 2.5 s) while tiles come
  let upTimer = 0, baseTimer = 0, baseAt = null, seaPx = null;
  // the open sea round the map takes the picture's own sea colour (a corner of the whole map's picture), so no edge shows
  function seaSample() { try { seaPx = baseC.getContext('2d').getImageData(4, 4, 1, 1).data; } catch { seaPx = null; } }
  function texSoon(base) {
    if (base) { if (!baseTimer) baseTimer = setTimeout(() => { baseTimer = 0; baseTex.needsUpdate = true; seaSample(); redraw(); }, 2500); return; }
    if (upTimer) return;
    upTimer = setTimeout(() => { upTimer = 0; detTex.needsUpdate = true; redraw(); }, 500);
  }
  function tileIn(t, canvas, at) {
    if (!at || t.z > at.z || look.style !== 'sat' || disposed || (t.st === 2 && !t.img?.width)) return;
    const sat = at.sat || P.sat, [dx, dy, px] = sat.place(t, at.x0, at.y1, at.mpp);
    if (dx > canvas.width || dy > canvas.height || dx + px < 0 || dy + px < 0) return;
    const ctx = canvas.getContext('2d');
    if (t.st === 3) { if (t.z === at.z) { ctx.fillStyle = sat.S.sea; ctx.fillRect(dx, dy, px, px); } }   // no tile: the open sea
    else if (t.z === at.z) ctx.drawImage(t.img, dx, dy, px, px);
    else {                                               // a coarser stand-in: under the sharper tiles already there
      ctx.drawImage(t.img, dx, dy, px, px);
      const f = 2 ** (at.z - t.z);
      for (let r = 0; r < f; r++) for (let c = 0; c < f; c++) {
        const k = sat.peek(at.z, t.x * f + c, t.y * f + r);
        if (!k) continue;
        const [ex, ey, ep] = sat.place(k, at.x0, at.y1, at.mpp);
        if (ex <= canvas.width && ey <= canvas.height && ex + ep >= 0 && ey + ep >= 0) ctx.drawImage(k.img, ex, ey, ep, ep);
      }
    }
    texSoon(canvas === baseC);
  }
  function setArt(a) {
    art = a; artOn = !!art && look.style === 'sat' && !look.night;
    if (art?.sat && !P.sat) {
      P.sat = createSat(art.sat, t => tileIn(t, detC, detAt && {...detAt, z: P.sat.z}), small ? 200 : 360);
      P.satBase = createSat(art.sat, t => tileIn(t, baseC, baseAt), small ? 120 : 420);
      if (look.style === 'sat') { painted = ''; paintBase(); }
    }
    request();
  }

  // ------------------------------------------------------------------------------------------------------ drawing
  const frustum = new THREE.Frustum(), pm = new THREE.Matrix4(), box3 = new THREE.Box3();
  let moving = false, slowFrames = 0, lastT = 0, restTimer = 0, stats = {calls: 0, tris: 0};
  function chooseTiles() {
    pm.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    frustum.setFromProjectionMatrix(pm);
    const k = h / (2 * Math.tan(FOV * Math.PI / 360));
    const pick = [[], [], []], visible = [];
    wanted.clear();
    const cx = camera.position.x + ox, cy = -camera.position.z + oy, cz = camera.position.y / VEX;
    for (let t = 0; t < nTiles; t++) {
      const col = t % g.cols, row = (t / g.cols) | 0, x0 = g.x0 + col * g.size, y1 = g.y1 - row * g.size, [lo, hi] = tileBox[t];
      box3.min.set(x0 - ox, (lo - SKIRT) * VEX, -(y1 - oy));
      box3.max.set(x0 + g.size - ox, Math.max(hi, lo + 1) * VEX + 400, -(y1 - g.size - oy));
      if (!frustum.intersectsBox(box3)) continue;
      const dx = Math.max(x0 - cx, 0, cx - x0 - g.size), dy = Math.max(y1 - g.size - cy, 0, cy - y1), dz = Math.max(0, cz - hi);
      const d = Math.max(1, Math.hypot(dx, dy, dz));
      visible.push([t, d]);
      let lod = 128 * k / d > TAU ? (32 * k / d > TAU && !flat || 32 * k / d > TAU * 1.6 ? 0 : 1) : 2;
      if (lod === 0) {
        wanted.add(t);
        if (!res.has(t)) lod = 1;
      }
      pick[lod].push([t, d]);
    }
    artChoose(visible);
    buildingsChoose(visible);
    if (artShown.size) {                       // under the game's models our ground is only the gap filler: coarse is enough
      for (const x of pick[0].filter(([t]) => artShown.has(t))) pick[1].push(x);
      pick[0] = pick[0].filter(([t]) => !artShown.has(t));
      for (const t of artShown) wanted.delete(t);
    }
    wantedNow = new Set(wanted);
    if (pick[0].length > terrain[0].cap) {
      pick[0].sort((a, b) => a[1] - b[1]);
      for (const x of pick[0].splice(terrain[0].cap)) pick[1].push(x);
    }
    const now = performance.now();
    pick.forEach((list, lod) => {
      const A = terrain[lod].attr.array;
      list.forEach(([t], i) => {
        A[4 * i] = t % g.cols; A[4 * i + 1] = (t / g.cols) | 0;
        A[4 * i + 2] = lod === 0 ? res.get(t).layer : t; A[4 * i + 3] = artShown.has(t) ? 1 : 0;
        if (lod === 0) res.get(t).used = now;
      });
      terrain[lod].attr.needsUpdate = true;
      terrain[lod].mesh.geometry.instanceCount = list.length;
    });
    loadSome();
  }
  function render() {
    frame = 0;
    if (disposed || !w || !h) return;
    const t0 = performance.now(), wasMoving = moving;
    moving = false;
    if (wasMoving && t0 - lastT < 60) { if (t0 - lastT > 26) slowFrames++; else slowFrames = Math.max(0, slowFrames - 1); }
    if (wasMoving) lastT = t0;
    if (slowFrames >= 3 && dpr > baseDpr * 0.6) { dpr = Math.max(baseDpr * 0.6, dpr - 0.15 * baseDpr); renderer.setPixelRatio(dpr); renderer.setSize(w, h, false); slowFrames = 0; }
    const bd = backdrop(plook());
    sky.position.copy(camera.position); sky.scale.setScalar(camera.far * 0.9);
    const day = !look.night;
    skyU.zenith.value.set(day ? (look.style === 'sat' ? '#4f86c6' : '#6fb0d8') : '#02050c');
    skyU.horizon.value.set(day ? (look.style === 'sat' ? '#cfe0ec' : '#cfe8ef') : '#0d1830');
    skyU.glow.value.set(day ? '#fff1d6' : '#2a3a5c');
    groundU.fogColor.value.set(day ? (look.style === 'sat' ? '#c9dbe8' : '#c4e2ea') : '#0b1528');
    groundU.waterCut.value = 0;                          // the water is in the picture; the shader water only under Below
    water.visible = level === 'below';
    sea.visible = true; farSea.visible = !(look.style === 'sat' && art?.sat);
    waterU.shallow.value.set(day ? '#3a9aa6' : '#0f2a38'); waterU.deep.value.set(day ? '#0c3d63' : '#040b16');
    waterU.skyCol.value.set(day ? '#bcd6ea' : '#0d1830'); waterU.sunCol.value.set(day ? '#fff3dd' : '#40506a');
    if (artNight !== look.night) { artNight = look.night; for (const m of artMats) m.color.copy(m.userData.day).multiplyScalar(look.night ? 0.3 : 1); }
    hemi.intensity = day ? 2.1 : 0.35; sunLight.intensity = day ? 0.95 : 0.15;   // soft: the models' pictures carry their own light
    groundU.fogNear.value = cam.dist * 2.6 + 4000; groundU.fogFar.value = groundU.fogNear.value + Math.max(30000, cam.dist * 5);
    scene.fog.color.copy(groundU.fogColor.value); scene.fog.near = groundU.fogNear.value; scene.fog.far = groundU.fogFar.value;
    if (look.style === 'sat' && !look.night && art?.sat) { if (seaPx) farMat.color.setRGB(seaPx[0] / 255, seaPx[1] / 255, seaPx[2] / 255, THREE.SRGBColorSpace); else farMat.color.set(art.sat.sea); }
    else farMat.color.set(bd.sea);
    chooseTiles();
    renderer.render(scene, camera);
    stats = {calls: renderer.info.render.calls, tris: renderer.info.render.triangles, art: artShown.size};
    listeners.frame?.();
    if (wasMoving) { clearTimeout(restTimer); restTimer = setTimeout(rest, 160); }
  }
  function rest() {
    if (disposed) return;
    slowFrames = 0;
    if (dpr !== baseDpr) { dpr = baseDpr; renderer.setPixelRatio(dpr); renderer.setSize(w, h, false); request(); }
    paintDetail(false);
    const near = level === 'below' && cam.dist < 2600 || typeof level === 'object' ? interiorList() : [];
    interiorsNear(near);
    listeners.rest?.();
    redraw();
  }
  function interiorList() {
    const out = [], I = B.m3.interiors, r = Math.max(400, cam.dist * 1.2);
    for (let k = 0; k < I.length && out.length < 400; k++) { const b = I[k], cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2; if (Math.abs(cx - cam.x) < r && Math.abs(cy - cam.y) < r) out.push(k); }
    if (typeof level === 'object' && !out.includes(level.inner)) out.push(level.inner);
    return out;
  }
  let active = true;
  // 1.60.0 (uilag-160): not drawn while the map is out of the page (another tab of the app is open; the app keeps the map
  // to put back): its satellite tiles still came in and each one drew the whole 3D view again, a few times a second, on
  // every other tab after Teleport had been opened once. Putting it back resizes it, which draws it again.
  const redraw = () => { if (!frame && !disposed && active && renderer.domElement.isConnected) frame = requestAnimationFrame(render); };
  const request = () => { moving = true; redraw(); };

  function resize() {
    const r = stage.getBoundingClientRect();
    w = Math.max(1, Math.round(r.width)); h = Math.max(1, Math.round(r.height));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    mU.viewport.value.set(w, h);
    applyCam();
    request();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(stage);
  renderer.domElement.addEventListener('webglcontextlost', e => { e.preventDefault(); if (!disposed) listeners.lost?.(); });

  // ------------------------------------------------------------------------------------------------------ settings
  function setLook(l) {
    look = {style: l.style === 'map' ? 'map' : 'sat', night: !!l.night};
    groundU.relief.value = look.style === 'sat' ? 0.4 : 0.12;
    groundU.ambient.value = look.night ? 0.62 : look.style === 'sat' ? 0.62 : 0.74;
    groundU.night.value = look.night ? 1 : 0;
    artOn = !!art && look.style === 'sat' && !look.night;
    updateZk();
    paintBase().catch(e => console.warn('Map: the ground picture', e));
    request();
  }
  function setFlat(f) {
    flat = !!f;
    updateZk();
    detAt = null;
    applyCam(); request();
    clearTimeout(restTimer); restTimer = setTimeout(rest, 450);
  }
  function setLevel(lv) {
    level = lv || 'all';
    const below = level === 'below';
    const ghost = below ? 0.22 : 0;
    for (const t of terrain) { t.mesh.material.transparent = below; t.mesh.material.depthWrite = !below; t.mesh.material.uniforms.ghost.value = ghost; t.mesh.material.needsUpdate = true; }
    groundU.seabed.value = below ? 1 : 0;
    updateZk();
    seaMat.transparent = below; seaMat.depthWrite = !below; seaMat.needsUpdate = true;
    if (below && !underRoads) buildUnderRoads();
    if (underRoads) underRoads.visible = below;
    waterU.ghost.value = below ? 0.35 : 0; water.material.transparent = below; water.material.depthWrite = !below; water.material.needsUpdate = true;
    ghostArt();
    const bg = below ? 0.18 : typeof level === 'object' ? 0.4 : 1;
    bU.alpha.value = bg; bMat.transparent = bg < 1; bMat.depthWrite = bg === 1; bMat.needsUpdate = true;
    if (typeof level === 'object') {
      const b = B.m3.interiors[level.inner], fz = b[4] + level.floor * (B.m3.floorM || 4);
      slab.visible = true;
      slab.scale.set(b[2] - b[0], 0.35 * VEX, b[3] - b[1]);
      slab.position.copy(S((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, fz));
      floorBox = b;
    } else { slab.visible = false; floorBox = null; }
    clearTimeout(restTimer); restTimer = setTimeout(rest, 60);
    request();
  }

  setLook({style: opts.look?.style || 'sat', night: !!opts.look?.night});
  resize();
  return {
    kind: '3d', canvas: renderer.domElement, VEX,
    setCam, get cam() { return cam; }, setLook, setFlat, setLevel, setPlaces, setArt,
    setActive(on2) { renderer.domElement.hidden = !on2; active = on2; if (on2) { resize(); request(); } },
    updatePlaces(size) { if (size) mU.size.value = size; if (mState) mState.needsUpdate = true; redraw(); },
    project, pickGround, pickPlane, heightAt: (x, y) => heightAt(x, y), cell: (x, y) => cellAt(B.ground, x, y),
    request, resize, stats: () => ({...stats, tiles0: res.size, dpr}),
    get mpp() { return cam.dist * 2 * Math.tan(FOV * Math.PI / 360) / h; },
    frame() { render(); return renderer.domElement; },
    dispose() {
      disposed = true;
      cancelAnimationFrame(frame); clearTimeout(restTimer); clearTimeout(upTimer); clearTimeout(baseTimer); ro.disconnect(); P.sat?.dispose(); P.satBase?.dispose();
      scene.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
      for (const t of lodTex) t.dispose();
      depthTex.dispose();
      baseTex.dispose(); detTex.dispose(); mU.atlas.value?.dispose();
      renderer.dispose(); renderer.forceContextLoss?.(); renderer.domElement.remove();
    },
  };
}
