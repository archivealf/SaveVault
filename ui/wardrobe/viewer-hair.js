// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's strand hair (lane A, private to viewer.js). The assets export hair, brows, lashes and beards as the
// game stores them: strands of points (glTF lines, each strand `points` long, segments k to k+1), the strand's colour in
// COLOR_0, and in the HD+ tier its width in COLOR_0's alpha (width = alpha x 2 mm, 04-hdplus-contract.md 2.6). The
// page's old viewer drew each segment as an opaque ribbon of one width with flat colour: wire, or spaghetti close up.
// Here each segment is a camera-facing ribbon (one instanced quad) shaded as a thin cylinder:
// - width from the file (HD+) or from the strand's length (web and hd tiers, which dropped it), narrowing only over
//   the last part of the strand (an even taper from the root drew a style a fifth thinner than the game's strands);
// - the web and hd tiers keep a quarter and 0.6 of the game's strands, so each strand there is drawn with one or two
//   child strands beside it (the same data, read again per instance: no extra memory), slightly shorter and shaded
//   apart, which fills the scalp the thinned files leave bare;
// - level of detail by strand count, not by dropping whole grooms (1.57 hair pass): the strands are stored in a random
//   order, so the first n of them are an even sample of the style; where a strand would be thinner than LOD.px pixels
//   (full body, across the room) only that share of the strands is drawn, each one as much wider, so the hair covers
//   as much of the picture as all its strands would and a ponytail keeps its volume; close up every strand is drawn at
//   its own width. Fewer triangles far away, full detail near;
// - what is left under a pixel is coverage: each strand keeps a pixel at random with the share it covers, a different
//   draw for every strand (and every still pass), so a hundred thin strands over a pixel fill it as real hair does.
//   The old cut used the same random number for every strand at a pixel (and alpha to coverage gives the same samples
//   to the same alpha), so a thick ponytail never got denser than one strand: nearly invisible at full body. Alpha to
//   coverage now only softens a ribbon's own edges and tip, on a smoothed view; Simple and the still cut it as well;
// - a Kajiya-Kay highlight from the strand's direction (a narrow white primary and a wider, warm secondary lobe in the
//   hair's colour), a softer root; the file's colour turned a little warmer at the same brightness (SG_WARM);
// - the scene's real lights (directional, point, spot) and an ambient term that follows the image-based light;
// - self-shadowing (1.57 studio pass): every point's depth under the groom's outer surface (the scalp hair's shell,
//   found once on load from all its strands in spherical bins around the head) darkens the strands inside the volume,
//   diffuse and highlight alike, and a back-lit transmission lobe lights the outer strands from a rim light behind;
// - the still picture (viewer-still.js) draws the strands with a different random cut of their coverage each pass
//   (stochastic transparency), so the average is each strand's true coverage, soft and unsorted.
// Everything that touches three.js gets it as an argument, so this file loads in Node with no DOM.
export const NAME = 'viewer-hair';
export const LANE = 'A';

// widths in metres where the file gives none (web, hd): lashes, brows, beards fixed; scalp hair from its segment length
export const WIDTHS = Object.freeze({lashes: 0.00022, brows: 0.00034, beard: 0.00045, min: 0.0003, max: {web: 0.0013, hd: 0.0009}});
// level of detail: strands are kept down to the share that makes each about px pixels wide (never fewer than min of
// them) and widened to match; for any strand object of at least `strands` strands but lashes (a pair of brows has a
// few hundred and is drawn whole; Jason's buzz cut ships as 'brows' with 123,000)
export const LOD = Object.freeze({px: 0.75, min: 0.05, strands: 2000});
// the most strand segments one hair file draws while the view moves (all its objects together; children counted):
// past it the level of detail thins and widens a style further, near or far. The still picture is never capped
export const LIVE_SEGS = Object.freeze({desktop: 220000, phone: 90000});
let liveOverride = 0;                    // setLiveSegs: tests and QA only (0: the budgets above)
export const liveSegs = phone => liveOverride || (phone ? LIVE_SEGS.phone : LIVE_SEGS.desktop);
export function setLiveSegs(n) { liveOverride = Math.max(0, n | 0); }
export function lodShare(pxWide, {px = LOD.px, min = LOD.min} = {}) {
  if (!(pxWide > 0)) return 1;
  return Math.max(min, Math.min(1, pxWide / px));
}
// the share of the game's strands each tier keeps (03-hd-assets.md 1.3), and the strands drawn for each kept one
export const DENSITY = Object.freeze({web: 0.25, hd: 0.6, hdp: 1});
export const clonesFor = tier => (tier === 'web' ? 3 : tier === 'hd' ? 2 : 1);
// the most triangles one hair file may draw, all its strand objects together (two per ribbon): fewer children where a
// style would pass it, so the body, the hair and an outfit stay inside the frame's triangle budget (index.BUDGETS: 300k
// web, 1.5M HD); phones get less. A strand itself is always drawn (children only are dropped).
export const HAIR_TRIS = Object.freeze({web: 180000, hd: 700000, hdp: Infinity, phone: 120000});
export function clonesWithin(tier, segs, {phone = false} = {}) {
  const most = clonesFor(tier), cap = phone ? Math.min(HAIR_TRIS.phone, HAIR_TRIS[tier] ?? HAIR_TRIS.web) : HAIR_TRIS[tier] ?? HAIR_TRIS.web;
  if (!(segs > 0) || !Number.isFinite(cap)) return most;
  return Math.max(1, Math.min(most, Math.floor(cap / (segs * 2))));
}
const SLOT = /^(hair|brows|lashes|beard)/i;
export const slotOf = o => String(o?.userData?.slot || (SLOT.exec(o?.name || '') || [])[1] || 'hair').toLowerCase();

// strand layout of a line list: every vertex's place along its strand, 0 at the root and 1 at the tip. Segments are
// index pairs (a, b); a strand goes on while a segment starts where the last one ended. Answers {t, strands, segments}
export function strandParams(index, count) {
  const t = new Float32Array(count), segs = index.length >> 1;
  let strands = 0, s0 = 0;
  const close = (from, to) => {          // segments [from, to) are one strand
    const n = to - from;
    if (n <= 0) return;
    strands++;
    for (let k = 0; k < n; k++) { t[index[(from + k) * 2]] = k / n; t[index[(from + k) * 2 + 1]] = (k + 1) / n; }
  };
  for (let s = 1; s <= segs; s++) {
    if (s === segs || index[s * 2] !== index[s * 2 - 1]) { close(s0, s); s0 = s; }
  }
  return {t, strands, segments: segs};
}

// the shader. View space throughout; iA/iB a segment's ends, cA/cB their colours, iW (widthA, widthB, tA, tB)
const VERT = /* glsl */`
attribute vec3 iA; attribute vec3 iB; attribute vec3 cA; attribute vec3 cB; attribute vec4 iW; attribute float iR; attribute vec2 iO;
uniform vec2 sgRes; uniform float sgMinPx; uniform float sgWidth; uniform float sgTaper; uniform float sgHasOcc; uniform float sgLodWidth;
varying vec3 vCol; varying float vT; varying float vCov; varying vec3 vTan; varying vec3 vPos; varying float vSide; varying float vOcc; varying float vId;
void main() {
  float k = float(gl_InstanceID % SG_CLONES);                 // 0: the strand itself, 1 and 2: its children
  float sideOf = k < 0.5 ? 0.0 : (k < 1.5 ? 1.0 : -1.0);
  vec4 a = modelViewMatrix * vec4(iA, 1.0), b = modelViewMatrix * vec4(iB, 1.0);
  float s = position.x;
  vec3 p = mix(a.xyz, b.xyz, s);
  vec3 T = b.xyz - a.xyz;
  T = length(T) > 1e-9 ? normalize(T) : vec3(0.0, 1.0, 0.0);
  vec3 V = normalize(-p);
  vec3 side = cross(T, V);
  side = length(side) > 1e-6 ? normalize(side) : vec3(1.0, 0.0, 0.0);
  float t = mix(iW.z, iW.w, s);
  // the strand's own width (the game's), narrowing over its last part only; times the level of detail's widening
  float w = mix(iW.x, iW.y, s) * sgWidth * sgLodWidth * mix(1.0, sgTaper, smoothstep(0.55, 1.0, t));
  float px = w * projectionMatrix[1][1] * 0.5 * sgRes.y / max(1e-4, -p.z);
  float cov = clamp(px / sgMinPx, 0.0, 1.0);
  float wDraw = px < sgMinPx ? w * sgMinPx / max(px, 1e-6) : w;
  // children start close to their strand and spread towards the tip, each strand by its own amount (iR: 0..1)
  float r = fract(iR * (1.0 + k * 7.31));
  float spread = max(wDraw * 1.2, w * 1.6) * (0.8 + 1.6 * r) * mix(0.35, 1.3, t);
  p += side * (position.y * 0.5 * wDraw + sideOf * spread) + V * (sideOf * (r - 0.5) * w * 3.0);
  vCol = mix(cA, cB, s) * (1.0 + sideOf * (0.06 + 0.1 * r));
  vT = t + k * (0.05 + 0.12 * r);                              // children end a little sooner (the tip fade)
  vCov = cov; vTan = T; vPos = p; vSide = position.y;
  vId = fract(iR * 0.7548777 + k * 0.5698403);
  vOcc = sgHasOcc > 0.5 ? mix(iO.x, iO.y, s) * (1.0 - abs(sideOf) * 0.12) : 1.0;
  gl_Position = projectionMatrix * vec4(p, 1.0);
}`;
const FRAG = /* glsl */`
#include <common>
#include <lights_pars_begin>
uniform vec3 sgAmbient; uniform vec3 sgRim; uniform float sgFade; uniform float sgFadeSide; uniform float sgSpec;
uniform float sgStochastic; uniform float sgSeed;
varying vec3 vCol; varying float vT; varying float vCov; varying vec3 vTan; varying vec3 vPos; varying float vSide; varying float vOcc; varying float vId;
float sgHash(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
// a random number per pixel, per strand and per pass (pcg3d): strands over the same pixel draw independently
float sgRand(vec2 p, float id, float seed) {
  uvec3 v = uvec3(uvec2(max(p, vec2(0.0))), uint(id * 16777215.0) ^ (uint(seed * 977.0) * 2654435761u));
  v = v * 1664525u + 1013904223u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  v ^= v >> 16u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  return float(v.x & 16777215u) / 16777216.0;
}
vec3 sgStrand(vec3 T, vec3 N, vec3 V, vec3 L, vec3 col, float ao, float occ) {
  float tl = dot(T, L);
  float diff = mix(0.3, 1.0, sqrt(max(0.0, 1.0 - tl * tl))) * clamp(dot(N, L) * 0.6 + 0.4, 0.0, 1.0) * RECIPROCAL_PI * 0.55;
  vec3 H = normalize(L + V);
  vec3 T1 = normalize(T - N * 0.08), T2 = normalize(T + N * 0.12);
  float h1 = dot(T1, H), h2 = dot(T2, H);
  float s1 = pow(sqrt(max(0.0, 1.0 - h1 * h1)), 90.0), s2 = pow(sqrt(max(0.0, 1.0 - h2 * h2)), 22.0);
  float lit = smoothstep(-0.1, 0.35, dot(N, L)) * smoothstep(-0.2, 0.3, dot(N, V));
  // light through the outer strands from behind (a rim light): forward scattering, coloured by the hair; dark hair
  // swallows most of it (blond hair glows, brown hair barely)
  float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
  float tt = pow(max(0.0, dot(-V, L)), 6.0) * smoothstep(0.35, 0.9, occ) * 0.9 * clamp(luma * 4.0, 0.12, 1.0);
  float shade = ao * occ;
  // the highlights: a narrow white one off the surface and a wider, warmer one in the hair's own colour (light that went
  // through the strand and came back), which is what makes dark hair read brown rather than grey
  return col * diff * shade + (vec3(0.022) * s1 + col * vec3(0.5, 0.4, 0.3) * s2) * sgSpec * lit * shade * occ + col * tt * ao;
}
void main() {
  float h = sgHash(gl_FragCoord.xy);
  if (sgFadeSide < 0.5 ? h >= sgFade : h < sgFade) discard;
  vec3 V = normalize(-vPos), T = normalize(vTan);
  vec3 side = cross(T, V);
  side = length(side) > 1e-6 ? normalize(side) : vec3(1.0, 0.0, 0.0);
  vec3 Vp = V - T * dot(T, V);
  Vp = length(Vp) > 1e-6 ? normalize(Vp) : V;
  float x = clamp(vSide, -1.0, 1.0);
  vec3 N = normalize(side * x + Vp * sqrt(max(0.0, 1.0 - x * x)));
  float ao = mix(0.5, 1.0, smoothstep(0.0, 0.4, vT));
  float occ = vOcc;
  // the file's colour turned a little warmer at the same brightness: the exported strand colours are a greyish olive
  // (the game tints them again in its own hair shader); hair pigment absorbs blue and green most, so brown reads brown
  vec3 warm = vCol * SG_WARM;
  vec3 col = warm * (dot(vCol, vec3(0.2126, 0.7152, 0.0722)) / max(1e-5, dot(warm, vec3(0.2126, 0.7152, 0.0722))));
  vec3 outC = (sgAmbient + ambientLightColor) * col * ao * mix(0.35, 1.0, occ);
  IncidentLight L;
  #if NUM_DIR_LIGHTS > 0
  DirectionalLight dl;
  #pragma unroll_loop_start
  for (int i = 0; i < NUM_DIR_LIGHTS; i++) {
    dl = directionalLights[i];
    getDirectionalLightInfo(dl, L);
    outC += L.color * sgStrand(T, N, V, L.direction, col, ao, occ);
  }
  #pragma unroll_loop_end
  #endif
  #if NUM_POINT_LIGHTS > 0
  PointLight pl;
  #pragma unroll_loop_start
  for (int i = 0; i < NUM_POINT_LIGHTS; i++) {
    pl = pointLights[i];
    getPointLightInfo(pl, vPos, L);
    outC += L.color * sgStrand(T, N, V, L.direction, col, ao, occ);
  }
  #pragma unroll_loop_end
  #endif
  #if NUM_SPOT_LIGHTS > 0
  SpotLight sl;
  #pragma unroll_loop_start
  for (int i = 0; i < NUM_SPOT_LIGHTS; i++) {
    sl = spotLights[i];
    getSpotLightInfo(sl, vPos, L);
    outC += L.color * sgStrand(T, N, V, L.direction, col, ao, occ);
  }
  #pragma unroll_loop_end
  #endif
  outC += sgRim * pow(1.0 - abs(dot(N, V)), 2.0);
  if (vT > 1.0) discard;
  // soft: the ribbon's rounded edge and the tip's fade; vCov: the share of the pixel a thinner strand covers
  float soft = (1.0 - smoothstep(0.72, 1.0, abs(x))) * (1.0 - 0.75 * smoothstep(0.7, 1.0, vT));
  float u = sgRand(gl_FragCoord.xy, vId, sgStochastic > 0.5 ? sgSeed + 1.0 : 0.0);
  float alpha = 1.0;
  #ifdef SG_HASHED
  if (vCov * soft < u) discard;
  #else
  if (sgStochastic > 0.5) { if (vCov * soft < u) discard; }
  else { if (vCov < u) discard; alpha = soft; }
  #endif
  gl_FragColor = vec4(outC, alpha);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

// shared uniforms of every hair material in one view (the view keeps them current: size, ambient)
export function sharedUniforms(THREE) {
  return {sgRes: {value: new THREE.Vector2(800, 600)}, sgAmbient: {value: new THREE.Color(0.16, 0.16, 0.17)}, sgMinPx: {value: 1}};
}

// the material: msaa: the view (or picture) is drawn smoothed, so coverage goes through alpha to coverage; otherwise a
// hashed alpha test. The colour of each covered sample replaces what was there; alpha is blended so hair over the body
// stays opaque and hair over an empty background keeps soft edges in a transparent picture
export function hairMaterial(THREE, shared, {msaa = true, width = 1, taper = 0.35, spec = 1, clones = 1} = {}) {
  const U = THREE.UniformsUtils.merge([THREE.UniformsLib.lights, {
    sgWidth: {value: width}, sgTaper: {value: taper}, sgSpec: {value: spec}, sgRim: {value: new THREE.Color(0, 0, 0)},
    sgFade: {value: 1}, sgFadeSide: {value: 0}, sgStochastic: {value: 0}, sgSeed: {value: 0}, sgHasOcc: {value: 0}, sgLodWidth: {value: 1}}]);
  Object.assign(U, shared);
  const m = new THREE.ShaderMaterial({uniforms: U, vertexShader: VERT, fragmentShader: FRAG, lights: true, side: THREE.DoubleSide,
    transparent: false, depthWrite: true, alphaToCoverage: !!msaa, defines: {SG_CLONES: Math.max(1, clones | 0), SG_WARM: 'vec3(1.0, 0.84, 0.7)', ...(msaa ? {} : {SG_HASHED: 1})}});
  m.blending = THREE.CustomBlending;
  m.blendSrc = THREE.OneFactor; m.blendDst = THREE.ZeroFactor;
  m.blendSrcAlpha = THREE.OneFactor; m.blendDstAlpha = THREE.OneMinusSrcAlphaFactor;
  m.name = 'sg_hair';
  m.userData.sgHair = true;
  return m;
}

// a line object's strands as one instanced ribbon mesh (async: long hair is built in slices, yieldFn between them).
// tier: 'web' | 'hd' | 'hdp' (the default widths); answers the mesh, or null for an empty line
// fileSegs: the segments of the whole file (buildAll), so the budget is the file's, not one strand object's
export async function buildHair(THREE, o, {shared, msaa = true, tier = 'web', phone = false, fileSegs = 0, occ = null, yieldFn = async () => {}, chunk = 40000} = {}) {
  const g = o.geometry, pos = g?.getAttribute('position'), col = g?.getAttribute('color');
  if (!pos || pos.count < 2) return null;
  let idx = g.index ? g.index.array : null;
  if (!idx) {                                   // a line strip: segments i, i+1 (a plain line list: pairs as stored)
    const n = pos.count;
    idx = new Uint32Array(o.isLineSegments ? n - (n % 2) : Math.max(0, (n - 1) * 2));
    if (o.isLineSegments) for (let i = 0; i < idx.length; i++) idx[i] = i;
    else for (let i = 0; i + 1 < n; i++) { idx[i * 2] = i; idx[i * 2 + 1] = i + 1; }
  }
  const segs = idx.length >> 1;
  if (!segs) return null;
  const {t} = strandParams(idx, pos.count);
  const slot = slotOf(o), U = o.userData || {};
  const fileWidth = Number(U.width_in_colour_alpha_max_m) > 0 && col && col.itemSize === 4 ? Number(U.width_in_colour_alpha_max_m) : 0;
  // the strand width where the file has none: lashes, brows and beards fixed; scalp hair a share of the mean segment
  let fixed = 0;
  if (!fileWidth) {
    if (slot === 'lashes') fixed = WIDTHS.lashes;
    else if (slot === 'brows') fixed = WIDTHS.brows;
    else if (slot === 'beard') fixed = WIDTHS.beard;
    else {
      let len = 0;
      const n = Math.min(segs, 4000), step = Math.max(1, Math.floor(segs / n));
      let k = 0;
      for (let s = 0; s < segs; s += step, k++) { const a = idx[s * 2], b = idx[s * 2 + 1]; len += Math.hypot(pos.getX(b) - pos.getX(a), pos.getY(b) - pos.getY(a), pos.getZ(b) - pos.getZ(a)); }
      fixed = Math.max(WIDTHS.min, Math.min(WIDTHS.max[tier === 'web' ? 'web' : 'hd'], (len / Math.max(1, k)) * 0.14));
    }
  }
  const P = new Float32Array(segs * 6), C = new Uint16Array(segs * 6), W = new Float32Array(segs * 4), R = new Float32Array(segs);
  const O = occ ? new Uint8Array(segs * 2) : null;
  // the strands in a random (but fixed) order, so any first n of them are an even sample of the style (the level of
  // detail draws a prefix); cum[n]: the segments of the first n strands
  const starts = [];
  for (let s = 0; s < segs; s++) if (s === 0 || idx[s * 2] !== idx[s * 2 - 1]) starts.push(s);
  const ns = starts.length, order = new Uint32Array(ns);
  for (let i = 0; i < ns; i++) order[i] = i;
  let seed = (ns * 2654435761) >>> 0 || 1;
  for (let i = ns - 1; i > 0; i--) { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; const j = seed % (i + 1); const x = order[i]; order[i] = order[j]; order[j] = x; }
  const from = new Uint32Array(segs), cum = new Uint32Array(ns + 1);
  for (let i = 0, q = 0; i < ns; i++) {
    const k = order[i], a = starts[k], b = k + 1 < ns ? starts[k + 1] : segs;
    for (let s = a; s < b; s++) from[q++] = s;
    cum[i + 1] = q;
  }
  let strandR = 0.5, wSum = 0;
  const c16 = v => Math.max(0, Math.min(65535, Math.round(v * 65535)));
  for (let s0 = 0; s0 < segs; s0 += chunk) {
    const s1 = Math.min(segs, s0 + chunk);
    for (let q = s0; q < s1; q++) {
      const s = from[q], a = idx[s * 2], b = idx[s * 2 + 1], p = q * 6, w = q * 4;
      P[p] = pos.getX(a); P[p + 1] = pos.getY(a); P[p + 2] = pos.getZ(a);
      P[p + 3] = pos.getX(b); P[p + 4] = pos.getY(b); P[p + 5] = pos.getZ(b);
      if (col) {
        C[p] = c16(col.getX(a)); C[p + 1] = c16(col.getY(a)); C[p + 2] = c16(col.getZ(a));
        C[p + 3] = c16(col.getX(b)); C[p + 4] = c16(col.getY(b)); C[p + 5] = c16(col.getZ(b));
      } else { C.fill(c16(0.03), p, p + 3); C.fill(c16(0.02), p + 3, p + 6); }
      W[w] = fileWidth ? Math.max(0.00005, col.getW(a) * fileWidth) : fixed;
      W[w + 1] = fileWidth ? Math.max(0.00005, col.getW(b) * fileWidth) : fixed;
      W[w + 2] = t[a]; W[w + 3] = t[b];
      wSum += W[w] + W[w + 1];
      if (O) { O[q * 2] = occ[a]; O[q * 2 + 1] = occ[b]; }
      if (s === 0 || idx[s * 2] !== idx[s * 2 - 1]) strandR = ((Math.imul(s + 1, 2654435761) >>> 0) % 10007) / 10007;   // a new strand
      R[q] = strandR;
    }
    if (s1 < segs) await yieldFn();
  }
  const geo = new THREE.InstancedBufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute([0, -1, 0, 1, -1, 0, 1, 1, 0, 0, 1, 0], 3));
  geo.setIndex([0, 1, 2, 0, 2, 3]);
  // every attribute moves on once per strand-and-children (meshPerAttribute), so the children read the same segment
  const K = slot === 'hair' || slot === 'beard' ? clonesWithin(tier, Math.max(segs, fileSegs || 0), {phone}) : 1;
  const ib = new THREE.InstancedInterleavedBuffer(P, 6, K), cb = new THREE.InstancedInterleavedBuffer(C, 6, K);
  geo.setAttribute('iA', new THREE.InterleavedBufferAttribute(ib, 3, 0));
  geo.setAttribute('iB', new THREE.InterleavedBufferAttribute(ib, 3, 3));
  geo.setAttribute('cA', new THREE.InterleavedBufferAttribute(cb, 3, 0, true));
  geo.setAttribute('cB', new THREE.InterleavedBufferAttribute(cb, 3, 3, true));
  geo.setAttribute('iW', new THREE.InstancedBufferAttribute(W, 4, false, K));
  geo.setAttribute('iR', new THREE.InstancedBufferAttribute(R, 1, false, K));
  if (O) geo.setAttribute('iO', new THREE.InstancedBufferAttribute(O, 2, true, K));
  geo.instanceCount = segs * K;
  if (!g.boundingSphere) g.computeBoundingSphere();
  geo.boundingSphere = g.boundingSphere.clone();
  geo.boundingSphere.radius += 0.01;
  geo.userData.sgHairSegments = segs;
  // the level of detail (hairLod): strands, segments per prefix, the mean width, children per strand, whether it is
  // thinned at all, and the share it may draw while the view moves (LIVE_SEGS over the whole file's segments)
  const on = slot !== 'lashes' && ns >= LOD.strands, all = Math.max(segs, fileSegs || 0) * K;
  geo.userData.sgLod = {strands: ns, cum, w: wSum / Math.max(1, segs * 2), K, on, cap: on ? Math.min(1, liveSegs(phone) / all) : 1};
  const mesh = new THREE.Mesh(geo, hairMaterial(THREE, shared, {msaa, clones: K}));
  mesh.material.uniforms.sgHasOcc.value = O ? 1 : 0;
  mesh.name = o.name;
  mesh.position.copy(o.position); mesh.quaternion.copy(o.quaternion); mesh.scale.copy(o.scale);
  mesh.castShadow = false; mesh.receiveShadow = false;
  mesh.userData = {...U, sgHair: slot, sgSegments: segs};
  // a click on hair is tested against the strands' own lines (kept with the ribbons, never drawn)
  geo.userData.sgLine = g;
  mesh.raycast = hairRaycast(THREE);
  mesh.onBeforeRender = hairLod(THREE);
  return mesh;
}

// a ribbon mesh's level of detail, just before it is drawn (on every copy, as the pointer test): how wide its strands
// would be on screen at the hair's distance, the share of them drawn (lodShare) and how much wider each is drawn, so
// the hair covers the same share of the picture at any distance. Answers the share (for tests)
export function hairLod(THREE) {
  const c = new THREE.Vector3();
  return function (renderer, scene, camera, geometry, material) {
    const L = geometry?.userData?.sgLod, U = material?.uniforms;
    if (!L || !U?.sgLodWidth || !camera?.projectionMatrix) return 1;
    let share = 1;
    if (L.on && geometry.boundingSphere) {
      c.copy(geometry.boundingSphere.center).applyMatrix4(this.matrixWorld).applyMatrix4(camera.matrixWorldInverse);
      const e = camera.projectionMatrix.elements, ry = U.sgRes?.value?.y || 600;
      // perspective: pixels per metre at that depth; orthographic: the same everywhere
      const ppm = camera.isOrthographicCamera ? e[5] * 0.5 * ry : e[5] * 0.5 * ry / Math.max(0.05, -c.z);
      share = lodShare(L.w * (U.sgWidth?.value ?? 1) * ppm);
    }
    // while the view moves, a big style draws at most its share of LIVE_SEGS; the still picture draws it all
    if (!(U.sgStochastic?.value > 0.5)) share = Math.min(share, L.cap ?? 1);
    const n = Math.max(1, Math.min(L.strands, Math.round(share * L.strands)));
    geometry.instanceCount = L.cum[n] * L.K;
    U.sgLodWidth.value = L.strands / n;
    return n / L.strands;
  };
}

// a ribbon mesh's pointer test (on every copy of it: a copy doesn't keep an own raycast): its lines, 4 mm wide
const proxies = new WeakMap();
export function hairRaycast(THREE) {
  return function (ray, hits) {
    const g = this.geometry?.userData?.sgLine;
    if (!g) return;
    let proxy = proxies.get(g);
    if (!proxy) { proxy = new THREE.LineSegments(g); proxies.set(g, proxy); }
    proxy.matrixWorld.copy(this.matrixWorld);
    const keep = ray.params.Line;
    ray.params.Line = {...(keep || {}), threshold: 0.004};
    const before = hits.length;
    try { proxy.raycast(ray, hits); } finally { ray.params.Line = keep; }
    for (let i = before; i < hits.length; i++) hits[i].object = this;
  };
}

// every strand line under root replaced by its ribbon mesh (slices between strands); answers the segments drawn
export async function buildAll(THREE, root, opts = {}) {
  const lines = [];
  root.traverse(o => { if (o.isLineSegments || o.isLine) lines.push(o); });
  let segs = 0;
  const fileSegs = countSegments(root);
  const occ = await shellOcclusion(THREE, lines.filter(o => slotOf(o) === 'hair'), opts.yieldFn);
  for (const o of lines) {
    const m = await buildHair(THREE, o, {...opts, fileSegs, occ: occ.get(o) || null});
    if (opts.yieldFn) await opts.yieldFn();
    if (!o.parent) continue;
    if (m) { o.parent.add(m); segs += m.userData.sgSegments; }
    o.parent.remove(o);
    o.material?.dispose?.();
  }
  return segs;
}

// how deep each strand point sits under the groom's outer surface: the points of all the scalp strands in spherical
// bins around their centre (BINS), each bin's outer radius (the shell, smoothed over its neighbours), then per point
// 255 at the shell falling to about a fifth OCC_DEPTH metres inside. Answers Map(line object -> Uint8Array per vertex)
export const OCC_BINS = Object.freeze([24, 48]);
export const OCC_DEPTH = 0.014;
export async function shellOcclusion(THREE, lines, yieldFn = async () => {}) {
  const out = new Map();
  if (!lines.length) return out;
  const box = new THREE.Box3(), v = new THREE.Vector3();
  const pts = lines.map(o => { o.updateMatrix(); return {o, pos: o.geometry?.getAttribute('position'), m: o.matrix}; }).filter(x => x.pos && x.pos.count);
  for (const {pos, m} of pts) for (let i = 0; i < pos.count; i += 7) box.expandByPoint(v.fromBufferAttribute(pos, i).applyMatrix4(m));
  if (box.isEmpty()) return out;
  const c = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3());
  c.y -= size.y * 0.12;                          // nearer the skull's centre than the hair's (long hair hangs down)
  const [NT, NP] = OCC_BINS, rmax = new Float32Array(NT * NP);
  const bin = p => {
    const x = p.x - c.x, y = p.y - c.y, z = p.z - c.z, r = Math.hypot(x, y, z) || 1e-6;
    const th = Math.min(NT - 1, Math.floor(Math.acos(Math.max(-1, Math.min(1, y / r))) / Math.PI * NT));
    const ph = Math.min(NP - 1, Math.floor((Math.atan2(z, x) / (Math.PI * 2) + 0.5) * NP));
    return [th * NP + ph, r];
  };
  for (const {pos, m} of pts) {
    for (let i = 0; i < pos.count; i++) { const [k, r] = bin(v.fromBufferAttribute(pos, i).applyMatrix4(m)); if (r > rmax[k]) rmax[k] = r; }
    await yieldFn();
  }
  // the shell smoothed: each bin the mean of the filled bins around it (stray strands don't make a shell of their own)
  const shell = new Float32Array(NT * NP);
  for (let t = 0; t < NT; t++) for (let p = 0; p < NP; p++) {
    let sum = 0, n = 0;
    for (let dt = -1; dt <= 1; dt++) for (let dp = -1; dp <= 1; dp++) {
      const tt = t + dt;
      if (tt < 0 || tt >= NT) continue;
      const r = rmax[tt * NP + ((p + dp + NP) % NP)];
      if (r > 0) { sum += r; n++; }
    }
    shell[t * NP + p] = n ? Math.max(rmax[t * NP + p], sum / n) : 0;
  }
  for (const {o, pos, m} of pts) {
    const a = new Uint8Array(pos.count);
    for (let i = 0; i < pos.count; i++) {
      const [k, r] = bin(v.fromBufferAttribute(pos, i).applyMatrix4(m));
      const d = Math.max(0, shell[k] - r);
      a[i] = Math.round(255 * (0.18 + 0.82 * Math.exp(-d / OCC_DEPTH)));
    }
    out.set(o, a);
    await yieldFn();
  }
  return out;
}

// how many segments a hair file holds, before building it (the HD+ guard: past HAIR_MAX_SEGMENTS the web hair stays)
export function countSegments(root) {
  let n = 0;
  root?.traverse(o => {
    if (!(o.isLineSegments || o.isLine)) return;
    const g = o.geometry, c = g?.index ? g.index.count : g?.getAttribute('position')?.count || 0;
    n += o.isLineSegments ? c >> 1 : Math.max(0, c - 1);
  });
  return n;
}
