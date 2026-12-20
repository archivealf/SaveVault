// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's still picture (lane A, private to viewer.js): once the camera and the outfit have stopped, the view
// is drawn again a few dozen times and the results averaged, which turns the real-time frame into a much cleaner one:
// - every pass moves the camera by a fraction of a pixel (Halton jitter): smooth edges, as if drawn far larger;
// - every pass moves the key light a little around its direction: the shadows soften as a large studio lamp's do;
// - every pass draws the strand hair with a different random cut of its coverage (stochastic transparency), so thin
//   strands average to their true share of each pixel instead of a hard alpha test, with nothing to sort;
// - ambient occlusion: creases, collars, the places where one piece meets another and the feet on the floor darken,
//   from a depth picture of the scene drawn once (our own small shader, its noise averaged out by the passes).
// The average is kept in linear light and tone mapped as the view is (ACES or Neutral) only when it is shown. All on
// the main thread, one pass a frame, so nothing runs long; no workers, no Wasm (the page's CSP). While anything moves
// the view draws as before and this waits. three.js comes in as an argument, so this file loads in Node with no DOM.
export const NAME = 'viewer-still';
export const LANE = 'A';
// passes per still picture: High, Normal; software drivers (Simple) never start one unless asked
export const PASSES = Object.freeze({hd: 48, web: 20});
export const DELAY_MS = 220;               // the view must have been still this long
export const KEY_SPREAD = 0.11;            // the key light's jitter, a share of its distance (a softbox about 1.5 m wide)
export const AO = Object.freeze({radius: 0.055, strength: 0.9, maxPx: 48});

// the low-discrepancy sequence for the jitter (index from 1)
export function halton(i, b) {
  let f = 1, r = 0;
  for (let n = i; n > 0; n = Math.floor(n / b)) { f /= b; r += f * (n % b); }
  return r;
}

const VERT = 'varying vec2 vUv;\nvoid main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
// one pass into the running sum: its colour (premultiplied, linear) darkened by ambient occlusion from the depth picture
const ADD = `uniform sampler2D tColor;
uniform sampler2D tDepth;
uniform mat4 uProjInv;
uniform vec2 uRes;
uniform float uFocal, uRadius, uMaxPx, uSeed, uAO, uStrength;
varying vec2 vUv;
vec3 viewPos(vec2 uv) {
  float d = texture2D(tDepth, uv).x;
  vec4 c = uProjInv * vec4(uv * 2.0 - 1.0, d * 2.0 - 1.0, 1.0);
  return c.xyz / c.w;
}
float rnd(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233)) + uSeed) * 43758.5453); }
void main() {
  vec4 col = texture2D(tColor, vUv);
  float occ = 1.0;
  if (uAO > 0.5) {
    float d = texture2D(tDepth, vUv).x;
    if (d < 0.99999) {
      vec3 p = viewPos(vUv);
      vec3 n = normalize(cross(dFdx(p), dFdy(p)));
      float rpx = clamp(uRadius * uFocal / max(-p.z, 1e-3), 2.0, uMaxPx);
      float a0 = rnd(gl_FragCoord.xy) * 6.2831853, sum = 0.0;
      for (int i = 0; i < 12; i++) {
        float t = (float(i) + rnd(gl_FragCoord.yx + float(i))) / 12.0;
        float ang = a0 + float(i) * 2.3999632;
        vec2 suv = vUv + vec2(cos(ang), sin(ang)) * rpx * t / uRes;
        if (suv.x < 0.0 || suv.y < 0.0 || suv.x > 1.0 || suv.y > 1.0) continue;
        vec3 v = viewPos(suv) - p;
        float l = length(v);
        if (l < 1e-5) continue;
        sum += max(0.0, dot(v / l, n) - 0.15) * clamp(1.0 - l / (uRadius * 1.6), 0.0, 1.0);
      }
      occ = clamp(1.0 - uStrength * sum / 12.0, 0.0, 1.0);
    }
  }
  gl_FragColor = vec4(col.rgb * occ, col.a);
}`;
// the average as the view shows it: un-premultiplied, tone mapped (three.js's ACES fit or Khronos Neutral), sRGB, and
// premultiplied again for the page (the canvas is transparent over the backdrop)
const SHOW = `uniform sampler2D tAcc;
uniform float uExposure, uScale;
uniform int uMode;
varying vec2 vUv;
vec3 rrtOdt(vec3 v) { vec3 a = v * (v + 0.0245786) - 0.000090537; vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081; return a / b; }
vec3 aces(vec3 c) {
  const mat3 IN = mat3(vec3(0.59719, 0.07600, 0.02840), vec3(0.35458, 0.90834, 0.13383), vec3(0.04823, 0.01566, 0.83777));
  const mat3 OUT = mat3(vec3(1.60475, -0.10208, -0.00327), vec3(-0.53108, 1.10813, -0.07276), vec3(-0.07367, -0.00605, 1.07602));
  c *= uExposure / 0.6;
  return clamp(OUT * rrtOdt(IN * c), 0.0, 1.0);
}
vec3 neutral(vec3 c) {
  c *= uExposure;
  float x = min(c.r, min(c.g, c.b)), off = x < 0.08 ? x - 6.25 * x * x : 0.04;
  c -= off;
  float peak = max(c.r, max(c.g, c.b));
  if (peak < 0.76) return c;
  float d = 0.24, np = 1.0 - d * d / (peak + d - 0.76);
  c *= np / peak;
  return mix(c, vec3(np), 1.0 - 1.0 / (0.15 * (peak - np) + 1.0));
}
vec3 srgb(vec3 c) { return mix(pow(c, vec3(0.41666)) * 1.055 - 0.055, c * 12.92, vec3(lessThanEqual(c, vec3(0.0031308)))); }
void main() {
  vec4 a = texture2D(tAcc, vUv) * uScale;
  if (a.a <= 0.0005) { gl_FragColor = vec4(0.0); return; }
  vec3 c = max(a.rgb / a.a, 0.0);
  c = uMode == 1 ? aces(c) : uMode == 2 ? neutral(c) : clamp(c * uExposure, 0.0, 1.0);
  c = srgb(clamp(c, 0.0, 1.0));
  float al = min(a.a, 1.0);
  gl_FragColor = vec4(c * al, al);
}`;

// one view's still picture. three: the THREE namespace; renderer, scene, camera: the view's own
export function createStill(THREE, renderer, {passes = PASSES.hd, ao = true} = {}) {
  const half = THREE.HalfFloatType;
  const mk = o => new THREE.WebGLRenderTarget(1, 1, {depthBuffer: false, type: half, ...o});
  const rtScene = mk({depthBuffer: true}), rtAcc = mk({});
  const rtDepth = ao ? new THREE.WebGLRenderTarget(1, 1, {type: THREE.UnsignedByteType, depthBuffer: true, depthTexture: new THREE.DepthTexture(1, 1)}) : null;
  const depthMat = new THREE.MeshDepthMaterial();
  const quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), quadScene = new THREE.Scene();
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2));
  quad.frustumCulled = false;
  quadScene.add(quad);
  const add = new THREE.ShaderMaterial({vertexShader: VERT, fragmentShader: ADD, depthTest: false, depthWrite: false, transparent: true,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor,
    blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor,
    uniforms: {tColor: {value: null}, tDepth: {value: null}, uProjInv: {value: new THREE.Matrix4()}, uRes: {value: new THREE.Vector2()},
      uFocal: {value: 1}, uRadius: {value: AO.radius}, uMaxPx: {value: AO.maxPx}, uSeed: {value: 0}, uAO: {value: ao ? 1 : 0}, uStrength: {value: AO.strength}}});
  const show = new THREE.ShaderMaterial({vertexShader: VERT, fragmentShader: SHOW, depthTest: false, depthWrite: false, blending: THREE.NoBlending,
    toneMapped: false, uniforms: {tAcc: {value: null}, uExposure: {value: 1}, uMode: {value: 1}, uScale: {value: 1}}});
  const size = new THREE.Vector2();
  const st = {n: 0, max: passes, w: 0, h: 0, depthDone: false, hairs: [], disposed: false};
  const keep = () => ({t: renderer.getRenderTarget(), c: renderer.getClearColor(new THREE.Color()), a: renderer.getClearAlpha(), auto: renderer.autoClear});
  const put = s => { renderer.setRenderTarget(s.t); renderer.setClearColor(s.c, s.a); renderer.autoClear = s.auto; };
  function fit() {
    renderer.getDrawingBufferSize(size);
    const w = Math.max(1, size.x | 0), h = Math.max(1, size.y | 0);
    if (w === st.w && h === st.h) return;
    st.w = w; st.h = h;
    rtScene.setSize(w, h); rtAcc.setSize(w, h); rtDepth?.setSize(w, h);
  }
  // strand hair materials: their coverage cut per pass (sgStochastic, sgSeed), and hidden from the depth picture
  function hairsOf(scene) {
    const out = [];
    scene.traverseVisible(o => { if (o.isMesh && o.userData?.sgHair && o.material?.uniforms?.sgStochastic) out.push(o); });
    return out;
  }
  // a new still picture from now on (the camera or the scene changed)
  function reset() { st.n = 0; st.depthDone = false; }
  // one pass: answers {calls, triangles} of the scene's own drawing, or null when done (nothing drawn)
  function step(scene, camera, {key = null, exposure = 1, mode = 1} = {}) {
    if (st.disposed || st.n >= st.max) return null;
    fit();
    const s = keep(), i = st.n + 1, hairs = hairsOf(scene);
    let info = null;
    const kp = key ? key.position.clone() : null;
    try {
      // the depth picture, once per still picture (the jitter moves less than a pixel)
      if (rtDepth && !st.depthDone) {
        const vis = hairs.map(o => [o, o.visible]);
        for (const [o] of vis) o.visible = false;
        const bg = scene.background, ov = scene.overrideMaterial;
        scene.background = null; scene.overrideMaterial = depthMat;
        try {
          renderer.setRenderTarget(rtDepth); renderer.setClearColor(0x000000, 0); renderer.autoClear = true;
          renderer.render(scene, camera);
        } finally { scene.overrideMaterial = ov; scene.background = bg; for (const [o, v] of vis) o.visible = v; }
        st.depthDone = true;
      }
      if (st.n === 0) { renderer.setRenderTarget(rtAcc); renderer.setClearColor(0x000000, 0); renderer.clear(true, false, false); }
      const jx = halton(i, 2) - 0.5, jy = halton(i, 3) - 0.5;
      camera.setViewOffset(st.w, st.h, jx, jy, st.w, st.h);
      if (key) {
        const d = key.position.clone().sub(key.target.position), up = Math.abs(d.clone().normalize().y) > 0.95 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
        const u = new THREE.Vector3().crossVectors(d, up).normalize(), v = new THREE.Vector3().crossVectors(d, u).normalize();
        const r = Math.sqrt(halton(i, 5)) * d.length() * KEY_SPREAD, a = halton(i, 7) * Math.PI * 2;
        key.position.addScaledVector(u, Math.cos(a) * r).addScaledVector(v, Math.sin(a) * r);
        key.updateMatrixWorld();
      }
      for (const o of hairs) { o.material.uniforms.sgStochastic.value = 1; o.material.uniforms.sgSeed.value = i * 7.31; }
      renderer.setRenderTarget(rtScene); renderer.setClearColor(0x000000, 0); renderer.autoClear = true;
      renderer.render(scene, camera);
      const ri = renderer.info?.render;
      info = {calls: ri?.calls || 0, triangles: ri?.triangles || 0};
      camera.clearViewOffset();
      const U = add.uniforms;
      U.tColor.value = rtScene.texture; U.tDepth.value = rtDepth?.depthTexture || null; U.uAO.value = rtDepth ? 1 : 0;
      U.uProjInv.value.copy(camera.projectionMatrixInverse);
      U.uRes.value.set(st.w, st.h);
      U.uFocal.value = camera.projectionMatrix.elements[5] * 0.5 * st.h;
      U.uSeed.value = i * 1.618;
      quad.material = add;
      renderer.setRenderTarget(rtAcc); renderer.autoClear = false;
      renderer.render(quadScene, quadCam);
      st.n = i;
      // shown: the average so far
      show.uniforms.tAcc.value = rtAcc.texture; show.uniforms.uScale.value = 1 / st.n;
      show.uniforms.uExposure.value = exposure; show.uniforms.uMode.value = mode;
      quad.material = show;
      renderer.setRenderTarget(null); renderer.autoClear = true;
      renderer.render(quadScene, quadCam);
    } finally {
      camera.clearViewOffset();
      if (kp) { key.position.copy(kp); key.updateMatrixWorld(); }
      for (const o of hairs) o.material.uniforms.sgStochastic.value = 0;
      put(s);
    }
    return info;
  }
  function dispose() {
    st.disposed = true;
    rtDepth?.depthTexture?.dispose();
    for (const x of [rtScene, rtAcc, rtDepth, add, show, depthMat, quad.geometry]) x?.dispose();
  }
  return {reset, step, dispose, get done() { return st.n >= st.max; }, get count() { return st.n; }, set max(v) { st.max = Math.max(1, v | 0); }, get max() { return st.max; }};
}
// the tone mapping as the shader numbers it: 1 ACES, 2 Neutral, 0 none (linear)
export function toneMode(THREE, renderer) {
  const tm = renderer?.toneMapping;
  return tm === THREE.NeutralToneMapping ? 2 : tm === THREE.NoToneMapping || tm === THREE.LinearToneMapping ? 0 : 1;
}
