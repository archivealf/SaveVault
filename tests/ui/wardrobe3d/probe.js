// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's QA probe (lane I; ui/wardrobe/CONTRACT.md section 11). tests/ui/wardrobe3d/run.py adds this to
// every page as a Playwright init script (it runs before the page's own scripts, outside the page's CSP), so it
// measures any lane's code from the outside, through the browser's own APIs only:
// - CSP violations (securitypolicyviolation), page errors and unhandled rejections;
// - long main-thread tasks (PerformanceObserver 'longtask');
// - WebGL: every draw call per animation frame and per canvas (draw calls, triangles), when the first frame with a
//   body on it was drawn, and an estimate of the GPU memory the page holds (textures, buffers and renderbuffers
//   it uploaded, minus what it deleted, plus each canvas's drawing buffer);
// - when the editor's shell (.wdx-root [data-wdx-shell]) appeared.
// It changes nothing the page does. window.__wdxQA holds the numbers; run.py reads them with page.evaluate.
(() => {
  'use strict';
  if (window.__wdxQA) return;
  const now = () => performance.now();
  const Q = window.__wdxQA = {
    csp: [], errors: [], longtasks: [], frames: [], marks: {}, shellAt: null, canvases: [],
    gpu: {textures: 0, buffers: 0, renderbuffers: 0},
    mark(name) { Q.marks[name] = now(); return Q.marks[name]; },
  };
  const FRAME_KEEP = 4000;
  document.addEventListener('securitypolicyviolation', e => {
    Q.csp.push({directive: e.violatedDirective, blocked: String(e.blockedURI || ''), source: String(e.sourceFile || ''),
      line: e.lineNumber || 0, sample: String(e.sample || '').slice(0, 120)});
  });
  window.addEventListener('error', e => { Q.errors.push(String(e.message || e.error || 'error').slice(0, 300)); });
  window.addEventListener('unhandledrejection', e => {
    const r = e.reason;
    Q.errors.push(('unhandled rejection: ' + String((r && (r.stack || r.message)) || r)).slice(0, 300));
  });
  try {
    new PerformanceObserver(list => {
      for (const t of list.getEntries()) Q.longtasks.push({at: Math.round(t.startTime), ms: Math.round(t.duration)});
    }).observe({type: 'longtask', buffered: true});
  } catch { /* no longtask timing in this browser */ }

  // the shell's arrival (the first drawing of the editor)
  const seeShell = () => {
    if (Q.shellAt == null && document.querySelector('.wdx-root [data-wdx-shell]')) Q.shellAt = now();
    if (Q.shellAt != null && !document.querySelector('.wdx-root [data-wdx-shell]')) Q.shellAt = null;   // closed again
  };
  new MutationObserver(seeShell).observe(document, {childList: true, subtree: true});

  // ---- WebGL instrumentation
  const per = new WeakMap();          // canvas -> {draws, tris, total draws, firstDrawAt, firstBodyAt}
  const texBytes = new WeakMap(), bufBytes = new WeakMap(), rbBytes = new WeakMap();
  const bound = new WeakMap();        // gl -> {unit, tex: {unit: {target: tex}}, buf: {target: buf}, rb}
  const statOf = c => {
    let s = per.get(c);
    if (!s) { s = {draws: 0, tris: 0, total: 0, firstDrawAt: null, firstBodyAt: null}; per.set(c, s); Q.canvases.push(new WeakRef(c)); }
    return s;
  };
  const TRI = 4, STRIP = 5, FAN = 6;
  const tris = (mode, n) => (mode === TRI ? n / 3 : mode === STRIP || mode === FAN ? Math.max(0, n - 2) : 0);
  const stateOf = gl => {
    let b = bound.get(gl);
    if (!b) { b = {unit: 0, tex: {}, buf: {}, rb: null}; bound.set(gl, b); }
    return b;
  };
  const texelBytes = (gl, type, internal) => {
    if (type === gl.FLOAT || internal === 0x8814 /* RGBA32F */) return 16;
    if (type === gl.HALF_FLOAT || type === 0x8D61 || internal === 0x881A /* RGBA16F */) return 8;
    return 4;
  };
  const setTex = (gl, target, level, bytes) => {
    const b = stateOf(gl);
    const face = target >= 0x8515 && target <= 0x851A;          // cube map faces
    const tex = (b.tex[b.unit] || {})[face ? 0x8513 : target];
    if (!tex) return;
    let m = texBytes.get(tex);
    if (!m) { m = new Map(); texBytes.set(tex, m); }
    const k = target + ':' + level, was = m.get(k) || 0;
    m.set(k, bytes);
    Q.gpu.textures += bytes - was;
  };
  function wrapGL(proto) {
    if (!proto || proto.__wdxQA) return;
    proto.__wdxQA = true;
    const orig = {};
    for (const k of ['drawArrays', 'drawElements', 'drawArraysInstanced', 'drawElementsInstanced', 'drawRangeElements',
      'bindTexture', 'activeTexture', 'texImage2D', 'texStorage2D', 'compressedTexImage2D', 'texImage3D', 'texStorage3D',
      'generateMipmap', 'deleteTexture', 'bindBuffer', 'bufferData', 'deleteBuffer', 'bindRenderbuffer',
      'renderbufferStorage', 'renderbufferStorageMultisample', 'deleteRenderbuffer']) if (typeof proto[k] === 'function') orig[k] = proto[k];
    // a draw call: counted on its canvas (draw calls, and triangles times instances)
    const mk = (name, count, inst) => {
      if (!orig[name]) return;
      proto[name] = function (...args) {
        const s = statOf(this.canvas), rest = args.slice(1);
        s.draws++; s.total++; s.tris += tris(args[0], count(...rest)) * inst(...rest);
        return orig[name].apply(this, args);
      };
    };
    mk('drawArrays', (first, n) => n, () => 1);
    mk('drawElements', n => n, () => 1);
    mk('drawArraysInstanced', (first, n) => n, (first, n, k) => k || 1);
    mk('drawElementsInstanced', n => n, (n, t, o, k) => k || 1);
    mk('drawRangeElements', (s, e, n) => n, () => 1);
    if (orig.activeTexture) proto.activeTexture = function (u) { stateOf(this).unit = u; return orig.activeTexture.call(this, u); };
    if (orig.bindTexture) proto.bindTexture = function (t, tex) { const b = stateOf(this); (b.tex[b.unit] ||= {})[t] = tex; return orig.bindTexture.call(this, t, tex); };
    if (orig.texImage2D) proto.texImage2D = function (...a) {
      try {
        let w, h, type;
        if (a.length >= 8) { w = a[3]; h = a[4]; type = a[7]; } else { const src = a[5]; w = src?.naturalWidth || src?.videoWidth || src?.width || 0; h = src?.naturalHeight || src?.videoHeight || src?.height || 0; type = a[4]; }
        setTex(this, a[0], a[1], w * h * texelBytes(this, type, a[2]));
      } catch { /* measure only */ }
      return orig.texImage2D.apply(this, a);
    };
    if (orig.compressedTexImage2D) proto.compressedTexImage2D = function (...a) {
      try { setTex(this, a[0], a[1], a[6]?.byteLength || 0); } catch { /* measure only */ }
      return orig.compressedTexImage2D.apply(this, a);
    };
    if (orig.texStorage2D) proto.texStorage2D = function (t, levels, internal, w, h) {
      try { let n = 0, x = w, y = h; for (let i = 0; i < levels; i++) { n += x * y; x = Math.max(1, x >> 1); y = Math.max(1, y >> 1); } setTex(this, t, 'all', n * texelBytes(this, 0, internal)); } catch { /* measure only */ }
      return orig.texStorage2D.call(this, t, levels, internal, w, h);
    };
    if (orig.texImage3D) proto.texImage3D = function (...a) {
      try { if (a.length >= 9) setTex(this, a[0], a[1], a[3] * a[4] * a[5] * texelBytes(this, a[8], a[2])); } catch { /* measure only */ }
      return orig.texImage3D.apply(this, a);
    };
    if (orig.texStorage3D) proto.texStorage3D = function (t, levels, internal, w, h, d) {
      try { setTex(this, t, 'all', w * h * d * texelBytes(this, 0, internal) * (levels > 1 ? 4 / 3 : 1)); } catch { /* measure only */ }
      return orig.texStorage3D.call(this, t, levels, internal, w, h, d);
    };
    if (orig.generateMipmap) proto.generateMipmap = function (t) {
      try {
        const b = stateOf(this), tex = (b.tex[b.unit] || {})[t], m = tex && texBytes.get(tex);
        if (m && !m.has('mips')) { let base = 0; for (const [k, v] of m) if (k.endsWith(':0')) base += v; m.set('mips', base / 3); Q.gpu.textures += base / 3; }
      } catch { /* measure only */ }
      return orig.generateMipmap.call(this, t);
    };
    if (orig.deleteTexture) proto.deleteTexture = function (tex) {
      const m = tex && texBytes.get(tex);
      if (m) { for (const v of m.values()) Q.gpu.textures -= v; texBytes.delete(tex); }
      return orig.deleteTexture.call(this, tex);
    };
    if (orig.bindBuffer) proto.bindBuffer = function (t, buf) { stateOf(this).buf[t] = buf; return orig.bindBuffer.call(this, t, buf); };
    if (orig.bufferData) proto.bufferData = function (t, data, ...rest) {
      try {
        const buf = stateOf(this).buf[t];
        if (buf) { const n = typeof data === 'number' ? data : (data?.byteLength || 0); Q.gpu.buffers += n - (bufBytes.get(buf) || 0); bufBytes.set(buf, n); }
      } catch { /* measure only */ }
      return orig.bufferData.call(this, t, data, ...rest);
    };
    if (orig.deleteBuffer) proto.deleteBuffer = function (buf) {
      if (buf && bufBytes.has(buf)) { Q.gpu.buffers -= bufBytes.get(buf); bufBytes.delete(buf); }
      return orig.deleteBuffer.call(this, buf);
    };
    if (orig.bindRenderbuffer) proto.bindRenderbuffer = function (t, rb) { stateOf(this).rb = rb; return orig.bindRenderbuffer.call(this, t, rb); };
    const rbSet = (gl, n) => { const rb = stateOf(gl).rb; if (rb) { Q.gpu.renderbuffers += n - (rbBytes.get(rb) || 0); rbBytes.set(rb, n); } };
    if (orig.renderbufferStorage) proto.renderbufferStorage = function (t, f, w, h) { rbSet(this, w * h * 4); return orig.renderbufferStorage.call(this, t, f, w, h); };
    if (orig.renderbufferStorageMultisample) proto.renderbufferStorageMultisample = function (t, s, f, w, h) { rbSet(this, w * h * 4 * Math.max(1, s)); return orig.renderbufferStorageMultisample.call(this, t, s, f, w, h); };
    if (orig.deleteRenderbuffer) proto.deleteRenderbuffer = function (rb) {
      if (rb && rbBytes.has(rb)) { Q.gpu.renderbuffers -= rbBytes.get(rb); rbBytes.delete(rb); }
      return orig.deleteRenderbuffer.call(this, rb);
    };
  }
  wrapGL(window.WebGLRenderingContext && WebGLRenderingContext.prototype);
  wrapGL(window.WebGL2RenderingContext && WebGL2RenderingContext.prototype);

  // the canvases of the editor (inside .wdx-root), alive and in the page
  const wdxCanvases = () => Q.canvases.map(r => r.deref()).filter(c => c && c.isConnected && c.closest && c.closest('.wdx-root'));
  Q.editorCanvases = wdxCanvases;
  const BODY_TRIS = 5000;               // a frame with at least this many triangles has the character on it

  // the page's own animation-frame callbacks, timed: the script work of each frame (on a CPU renderer the drawing
  // itself happens in the GPU process, so this is the part a lane's code decides)
  let script = 0;
  const raf = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = function (cb) {
    return raf(t => { const a = now(); try { return cb(t); } finally { script += now() - a; } });
  };

  // one record per animation frame: the time, and what the editor's canvases drew in it
  let last = now();
  const tick = t => {
    let draws = 0, tr = 0;
    for (const c of wdxCanvases()) {
      const s = per.get(c);
      if (!s) continue;
      draws += s.draws; tr += s.tris;
      if (s.draws && s.firstDrawAt == null) s.firstDrawAt = t;
      if (s.tris >= BODY_TRIS && s.firstBodyAt == null) s.firstBodyAt = t;
      s.draws = 0; s.tris = 0;
    }
    for (const r of Q.canvases) { const c = r.deref(), s = c && per.get(c); if (s) { s.draws = 0; s.tris = 0; } }
    Q.frames.push({t: Math.round(t * 10) / 10, dt: Math.round((t - last) * 10) / 10, draws, tris: Math.round(tr),
      js: Math.round(script * 10) / 10});
    script = 0;
    if (Q.frames.length > FRAME_KEEP) Q.frames.splice(0, Q.frames.length - FRAME_KEEP);
    last = t;
    raf(tick);
  };
  raf(tick);

  // a snapshot for run.py
  Q.snapshot = () => {
    const cs = wdxCanvases().map(c => {
      const r = c.getBoundingClientRect(), s = per.get(c) || {};
      return {w: c.width, h: c.height, cssW: Math.round(r.width), cssH: Math.round(r.height),
        ratio: r.width ? Math.round((c.width / r.width) * 100) / 100 : 0, firstDrawAt: s.firstDrawAt, firstBodyAt: s.firstBodyAt,
        total: s.total || 0, drawBuffer: c.width * c.height * 4 * 3};
    });
    const mem = performance.memory || {};
    return {now: now(), shellAt: Q.shellAt, canvases: cs, gpu: {...Q.gpu,
      total: Q.gpu.textures + Q.gpu.buffers + Q.gpu.renderbuffers + cs.reduce((n, c) => n + c.drawBuffer, 0)},
      heap: mem.usedJSHeapSize || 0, dom: document.getElementsByTagName('*').length,
      wdxDom: document.querySelectorAll('.wdx-root *').length, csp: Q.csp.slice(), errors: Q.errors.slice(),
      longtasks: Q.longtasks.slice(), marks: {...Q.marks}};
  };
  // the frames since a time (performance.now())
  Q.framesSince = (t0, t1 = Infinity) => Q.frames.filter(f => f.t >= t0 && f.t <= t1);
  // the first frame since t0 with the character on it (ms after t0), or null
  Q.firstBody = t0 => { const f = Q.frames.find(x => x.t >= t0 && x.tris >= BODY_TRIS); return f ? Math.round(f.t - t0) : null; };
})();
