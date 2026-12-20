// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's Photo mode, the heavy half (lane B; a private file of lighting.js, ui/wardrobe/CONTRACT.md): the
// Photo panel's markup, the framing guide's maths and the off-screen photo itself.
//
// A photo is drawn with the viewer's own renderer, scene and camera (viewer.three()), never by resizing the view on
// screen. The picture is cut into tiles (a 4096 px photo would not fit a phone's graphics memory in one piece), and
// every tile is drawn several times with the camera moved by a fraction of a pixel each time (Halton jitter) and the
// results averaged: smooth edges, the same as rendering far larger. With "Extra quality" each pass also moves the key
// light a little around its direction, so the shadows soften the way a real lamp's do, and darkens creases and contact
// points from the depth buffer (screen-space ambient occlusion, our own small shader, its noise averaged out by the
// passes). The averaged picture is tone mapped as the view is (ACES or Neutral), made grey for Monochrome, put on the
// backdrop (painted as the CSS behind the view paints it) and saved as PNG, with an alpha channel when transparent.
//
// All of it runs on the main thread, one pass at a time with a yield between them, so no task runs long and nothing
// needs a worker or Wasm (the page's CSP). Small enough in Node to import with no DOM (the tests do).
export const FRAME_MARGIN = 0.92;          // the guide takes this much of the view's shorter fit
export const TILE = 1024;                  // a tile's side in rendered pixels
export const SS_PIXELS = 8.4e6;            // render at twice the size (then halve) while the doubled picture stays under this
export const PASSES = {hq: 24, normal: 8};

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
// the largest rectangle of this shape (width / height) that fits W x H with the margin, centred
export function frameRect(W, H, ratio, margin = FRAME_MARGIN) {
  const mw = Math.max(1, W * margin), mh = Math.max(1, H * margin), r = ratio > 0 ? ratio : 1;
  let w = mw, h = w / r;
  if (h > mh) { h = mh; w = h * r; }
  return {x: (W - w) / 2, y: (H - h) / 2, w, h};
}
// a photo's pixel size from an ASPECTS entry ([key, a, b]) and its longest side
export function photoSize(a, long) {
  const L = clamp(Math.round(Number(long)) || 2048, 16, 4096);
  return a[1] >= a[2] ? {w: L, h: Math.max(1, Math.round(L * a[2] / a[1]))} : {w: Math.max(1, Math.round(L * a[1] / a[2])), h: L};
}
// the low-discrepancy sequence for the sub-pixel jitter (index from 1)
export function halton(i, b) {
  let f = 1, r = 0;
  for (let n = i; n > 0; n = Math.floor(n / b)) { f /= b; r += f * (n % b); }
  return r;
}
// the tiles of a w x h picture, row by row from the top: [{x, y, w, h}]
export function tiles(w, h, size = TILE) {
  const out = [];
  for (let y = 0; y < h; y += size) for (let x = 0; x < w; x += size) out.push({x, y, w: Math.min(size, w - x), h: Math.min(size, h - y)});
  return out;
}
// save-garage-lucia-4x5-20261210-184500.png
export function fileName(who, aspect, d = new Date()) {
  const p = n => String(n).padStart(2, '0'), w = /^[a-z]+$/.test(who || '') ? who : 'outfit';
  const stamp = `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
  return `save-garage-${w}-${String(aspect || '').replace(/[^0-9]+/g, 'x') || 'photo'}-${stamp}.png`;
}
// the backdrop under the photo, as the CSS behind the view draws it (lighting.js backdropPaint, cssBackground)
export function paintBackdrop(g, w, h, paint) {
  if (!paint || paint.kind === 'checker') return;
  if (paint.kind !== 'radial') { g.fillStyle = paint.colour; g.fillRect(0, 0, w, h); return; }
  // CSS: radial-gradient(ellipse 75% 80% at 50% 40%, inner 0%, colour 45%, outer 100%)
  const rx = w * 0.75, ry = h * 0.8;
  g.save();
  g.fillStyle = paint.outer; g.fillRect(0, 0, w, h);
  g.translate(w * 0.5, h * 0.4); g.scale(1, ry / rx);
  const grad = g.createRadialGradient(0, 0, 0, 0, 0, rx);
  grad.addColorStop(0, paint.inner); grad.addColorStop(0.45, paint.colour); grad.addColorStop(1, paint.outer);
  g.fillStyle = grad;
  g.fillRect(-w, -h * rx / ry, w * 2, h * 2 * rx / ry);
  g.restore();
}

// the Photo panel (lighting.js puts it in the overlay region and handles its events)
// T: the page's words for the size menu (an <option>'s text is not translated by the page as it appears)
export function panelHtml(P, {ASPECTS, PHOTO_SIZES, transparent = false, T = null}) {
  const tr = typeof T === 'function' ? T : (s, ...a) => s.replace(/\{(\d+)\}/g, (m, i) => (a[i] ?? m));
  const icon = n => `<svg class="icon" aria-hidden="true"><use href="#i-${n}"/></svg>`;
  const aspects = ASPECTS.map(([k, a, b, name]) => `<label class="wdx-lt-aspect"><input type="radio" name="wdx-lt-aspect" value="${k}"${k === P.aspect ? ' checked' : ''}>`
    + `<span class="wdx-lt-shape" style="aspect-ratio: ${a} / ${b}" aria-hidden="true"></span><span class="wdx-lt-aspect-t">${name}</span><span class="wdx-lt-ratio" data-no-i18n>${k}</span></label>`).join('');
  const sizes = PHOTO_SIZES.map(([n, name]) => `<option value="${n}"${n === Number(P.long) ? ' selected' : ''}>${tr(`${name}, {0} px`, n)}</option>`).join('');
  const check = (attr, on, text) => `<label class="wdx-lt-check"><input type="checkbox" ${attr}${on ? ' checked' : ''}><span>${text}</span></label>`;
  return `<div class="wdx-lt-ph-head"><h2 class="wdx-lt-ph-title" id="wdx-lt-photo-h">${icon('image')}<span>Photo</span></h2>
      <button type="button" class="wdx-lt-x" data-wdx-lt-close aria-label="Close Photo mode" title="Close Photo mode">${icon('x')}</button></div>
    <fieldset class="wdx-lt-aspects"><legend>Shape</legend>${aspects}</fieldset>
    <label class="wdx-lt-row"><span>Size</span><select class="wdx-lt-select" data-wdx-lt-size>${sizes}</select></label>
    <div class="wdx-lt-checks">${check('data-wdx-lt-grid', P.grid, 'Framing grid')}
    ${check('data-wdx-lt-alpha', P.transparent || transparent, 'Transparent background')}
    ${check('data-wdx-lt-hq', P.hq, 'Extra quality')}</div>
    <p class="wdx-lt-muted wdx-lt-hq-note">Extra quality adds soft shadows, shading in the creases and smoother edges. It takes a few seconds longer.</p>
    <button type="button" class="btn primary wdx-lt-shoot" data-wdx-lt-shoot>${icon('download')}<span>Take photo</span></button>
    <p class="wdx-lt-status" data-wdx-lt-status role="status" aria-live="polite"></p>
    <figure class="wdx-lt-last" data-wdx-lt-last hidden><img alt="Your last photo" decoding="async">
      <figcaption><button type="button" class="btn small" data-wdx-lt-save>${icon('download')}<span>Save again</span></button>
      <button type="button" class="btn small quiet" data-wdx-lt-copy>${icon('copy')}<span>Copy</span></button></figcaption></figure>`;
}

// ---- the off-screen photo
const VERT = 'varying vec2 vUv;\nvoid main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
// one pass into the running average: the pass's colour (premultiplied, linear), darkened by ambient occlusion, weighted
const COMP = `uniform sampler2D tColor;
uniform sampler2D tDepth;
uniform mat4 uProjInv;
uniform vec2 uRes;
uniform float uFocal, uRadius, uMaxPx, uSeed, uWeight, uAO, uStrength;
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
        float t = (float(i) + 0.5) / 12.0;
        float ang = a0 + float(i) * 2.3999632;
        vec2 suv = vUv + vec2(cos(ang), sin(ang)) * rpx * t / uRes;
        if (suv.x < 0.0 || suv.y < 0.0 || suv.x > 1.0 || suv.y > 1.0) continue;
        vec3 v = viewPos(suv) - p;
        float l = length(v);
        if (l < 1e-5) continue;
        sum += max(0.0, dot(v / l, n) - 0.12) * clamp(1.0 - l / (uRadius * 1.5), 0.0, 1.0);
      }
      occ = clamp(1.0 - uStrength * sum / 12.0, 0.0, 1.0);
    }
  }
  gl_FragColor = vec4(col.rgb * occ, col.a) * uWeight;
}`;
// the average, as the screen shows it: un-premultiplied, tone mapped (three.js's ACES fit or Khronos Neutral), sRGB,
// grey for Monochrome; straight alpha for the PNG
const FINAL = `uniform sampler2D tAcc;
uniform float uExposure, uMono;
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
  vec4 a = texture2D(tAcc, vUv);
  if (a.a <= 0.0005) { gl_FragColor = vec4(0.0); return; }
  vec3 c = max(a.rgb / a.a, 0.0);
  c = uMode == 1 ? aces(c) : uMode == 2 ? neutral(c) : clamp(c * uExposure, 0.0, 1.0);
  c = srgb(clamp(c, 0.0, 1.0));
  if (uMono > 0.5) { float l = dot(c, vec3(0.2126, 0.7152, 0.0722)); c = vec3(clamp((l - 0.5) * 1.08 + 0.5, 0.0, 1.0)); }
  gl_FragColor = vec4(c, min(a.a, 1.0));
}`;
const tick = () => new Promise(r => setTimeout(r, 0));

// three: {THREE, scene, camera, renderer}. o: {w, h, ratio, transparent, hq, paint, mono, key, override, onProgress, signal}.
// Answers a PNG Blob, or null (no WebGL, a lost context, cancelled)
export async function shoot({THREE, scene, camera, renderer} = {}, o = {}) {
  if (!THREE || !scene || !camera || !renderer || typeof document === 'undefined') return null;
  const gl = renderer.getContext();
  if (gl?.isContextLost?.()) return null;
  const {w, h, transparent = false, hq = false, paint = null, mono = false, key = null, override = {}, onProgress, signal} = o;
  const maxTex = renderer.capabilities?.maxTextureSize || 4096;
  const ss = w * h * 4 <= SS_PIXELS && Math.max(w, h) * 2 <= maxTex ? 2 : 1, rw = w * ss, rh = h * ss;
  const passes = hq ? PASSES.hq : PASSES.normal, ao = hq;
  const maxPx = 40 * ss, pad = ao ? maxPx + 2 : 0;
  // the view's frame, and the camera frozen as it is now (the player may turn the view while the photo renders)
  const size = renderer.getSize(new THREE.Vector2()), FW = Math.max(1, size.x), FH = Math.max(1, size.y);
  const fr = frameRect(FW, FH, o.ratio || w / h), k = rw / fr.w;
  const cam = camera.clone();
  cam.aspect = FW / FH;
  const half = renderer.extensions?.has?.('EXT_color_buffer_float') ? THREE.HalfFloatType : THREE.UnsignedByteType;
  const mk = (opts) => new THREE.WebGLRenderTarget(1, 1, {depthBuffer: false, ...opts});
  const rtScene = mk({type: half, depthBuffer: true, depthTexture: ao ? new THREE.DepthTexture(1, 1) : null});
  const rtAcc = mk({type: half}), rtOut = mk({type: THREE.UnsignedByteType});
  const quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), quadScene = new THREE.Scene();
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2));
  quad.frustumCulled = false;
  quadScene.add(quad);
  const comp = new THREE.ShaderMaterial({vertexShader: VERT, fragmentShader: COMP, depthTest: false, depthWrite: false, transparent: true,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor,
    blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor,
    uniforms: {tColor: {value: null}, tDepth: {value: null}, uProjInv: {value: new THREE.Matrix4()}, uRes: {value: new THREE.Vector2()},
      uFocal: {value: 1}, uRadius: {value: 0.06}, uMaxPx: {value: maxPx}, uSeed: {value: 0}, uWeight: {value: 1 / passes}, uAO: {value: ao ? 1 : 0},
      uStrength: {value: 1.15}}});
  const tm = renderer.toneMapping, mode = tm === THREE.NeutralToneMapping ? 2 : tm === THREE.NoToneMapping || tm === THREE.LinearToneMapping ? 0 : 1;
  const fin = new THREE.ShaderMaterial({vertexShader: VERT, fragmentShader: FINAL, depthTest: false, depthWrite: false, blending: THREE.NoBlending,
    uniforms: {tAcc: {value: null}, uExposure: {value: renderer.toneMappingExposure ?? 1}, uMono: {value: mono ? 1 : 0}, uMode: {value: mode}}});
  // soft shadows: the key light moves around its direction a little each pass
  const keyHome = key ? {p: key.position.clone(), size: key.shadow?.mapSize?.clone(), radius: key.shadow?.radius} : null;
  let axes = null;
  if (key && hq) {
    const d = key.position.clone().sub(key.target.position), up = Math.abs(d.clone().normalize().y) > 0.95 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
    const u = new THREE.Vector3().crossVectors(d, up).normalize(), v = new THREE.Vector3().crossVectors(d, u).normalize();
    axes = {u, v, spread: d.length() * 0.035};
    if (key.castShadow && key.shadow) {
      const s = Math.min(4096, maxTex);
      key.shadow.mapSize.set(s, s);
      key.shadow.map?.dispose(); key.shadow.map = null;
    }
  }
  const big = document.createElement('canvas');
  big.width = rw; big.height = rh;
  const bg = big.getContext('2d');
  const list = tiles(rw, rh), total = list.length * passes;
  let done = 0, ok = true;
  // the renderer as the viewer left it, put back after every pass (the view on screen draws between passes)
  const keep = () => ({t: renderer.getRenderTarget(), c: renderer.getClearColor(new THREE.Color()), a: renderer.getClearAlpha(), auto: renderer.autoClear});
  const put = s => { renderer.setRenderTarget(s.t); renderer.setClearColor(s.c, s.a); renderer.autoClear = s.auto; };
  try {
    for (const t of list) {
      const tw = t.w + pad * 2, th = t.h + pad * 2;
      rtScene.setSize(tw, th); rtAcc.setSize(tw, th); rtOut.setSize(tw, th);
      let s = keep();
      renderer.setRenderTarget(rtAcc); renderer.setClearColor(0x000000, 0); renderer.clear(true, false, false);
      put(s);
      for (let i = 0; i < passes; i++) {
        if (signal?.aborted || gl?.isContextLost?.()) { ok = false; break; }
        const jx = halton(i + 1, 2) - 0.5, jy = halton(i + 1, 3) - 0.5;
        cam.setViewOffset(FW * k, FH * k, fr.x * k + t.x - pad + jx, fr.y * k + t.y - pad + jy, tw, th);
        cam.updateProjectionMatrix();
        if (axes) {
          const r = Math.sqrt(halton(i + 1, 5)) * axes.spread, a = halton(i + 1, 7) * Math.PI * 2;
          key.position.copy(keyHome.p).addScaledVector(axes.u, Math.cos(a) * r).addScaledVector(axes.v, Math.sin(a) * r);
          key.updateMatrixWorld();
        }
        s = keep();
        try {
          override.noRoom = !!transparent;
          renderer.setRenderTarget(rtScene); renderer.setClearColor(0x000000, 0); renderer.autoClear = true;
          renderer.render(scene, cam);
          override.noRoom = false;
          const U = comp.uniforms;
          U.tColor.value = rtScene.texture; U.tDepth.value = rtScene.depthTexture;
          U.uProjInv.value.copy(cam.projectionMatrixInverse);
          U.uRes.value.set(tw, th);
          U.uFocal.value = cam.projectionMatrix.elements[5] * 0.5 * th;
          U.uSeed.value = i * 1.618;
          quad.material = comp;
          renderer.setRenderTarget(rtAcc); renderer.autoClear = false;
          renderer.render(quadScene, quadCam);
        } finally {
          override.noRoom = false;
          if (axes) { key.position.copy(keyHome.p); key.updateMatrixWorld(); }
          put(s);
        }
        onProgress?.(++done, total);
        await tick();
      }
      if (!ok) break;
      s = keep();
      const buf = new Uint8Array(t.w * t.h * 4);
      try {
        fin.uniforms.tAcc.value = rtAcc.texture;
        quad.material = fin;
        renderer.setRenderTarget(rtOut); renderer.autoClear = true;
        renderer.render(quadScene, quadCam);
        renderer.readRenderTargetPixels(rtOut, pad, pad, t.w, t.h, buf);
      } finally { put(s); }
      // the GPU's rows run bottom up
      const img = bg.createImageData(t.w, t.h), row = t.w * 4;
      for (let y = 0; y < t.h; y++) img.data.set(buf.subarray((t.h - 1 - y) * row, (t.h - y) * row), y * row);
      bg.putImageData(img, t.x, t.y);
      await tick();
    }
  } finally {
    override.noRoom = false;
    if (keyHome) {
      key.position.copy(keyHome.p); key.updateMatrixWorld();
      if (axes && keyHome.size && key.shadow) { key.shadow.mapSize.copy(keyHome.size); key.shadow.map?.dispose(); key.shadow.map = null; }
    }
    rtScene.depthTexture?.dispose();
    for (const x of [rtScene, rtAcc, rtOut, comp, fin, quad.geometry]) x.dispose();
  }
  if (!ok) return null;
  const out = document.createElement('canvas');
  out.width = w; out.height = h;
  const g = out.getContext('2d');
  if (!transparent && paint) paintBackdrop(g, w, h, paint.kind === 'room' ? {kind: 'solid', colour: paint.colour} : paint);
  g.imageSmoothingEnabled = true;
  g.imageSmoothingQuality = 'high';
  g.drawImage(big, 0, 0, w, h);
  big.width = big.height = 0;
  return new Promise(r => out.toBlob(b => r(b || null), 'image/png'));
}
