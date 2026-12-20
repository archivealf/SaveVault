// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's lighting, backdrops and Photo mode (lane B; ui/wardrobe/CONTRACT.md, "lighting.js").
//
// Lighting: our own named moods (RIGS below), each a set of real three.js lights (a key that casts the floor shadow,
// fill, rim, kickers, sometimes a sky and ground bounce), plus the image-based light's strength, the exposure and a
// backdrop tint. Up to MAX_LIGHTS extra lights of the player's own (colour, strength, angle around the character,
// height), with quick "rim" and "fill" ones. Nothing is a colour wash over the picture: Monochrome is the one grade,
// a grey filter on the canvas, and the photo does the same in its own pass.
//
// The viewer gets a stage object (viewer.setStage): stage.apply({THREE, scene, camera, renderer}) adds our light rig to
// the scene and takes over the scene's onBeforeRender, which keeps the mood's settings (exposure, image light, the
// viewer's own studio lights off, the backdrop) in force on every frame, whoever drew last; stage.dispose() puts the
// scene back as it was.
//
// Backdrops: Plain and Gradient are drawn by CSS behind the transparent canvas (sharp at any size, free to draw) and
// painted again under the photo; Walk-in wardrobe is the viewer's own game room (ui/viewer3d.js backdrops, our
// export); Transparent shows a checkerboard and gives the photo an alpha channel.
//
// Photo mode (ui/wardrobe/photo.js, loaded the first time it is needed): a panel in the overlay region, a framing
// guide over the stage (aspect presets, rule-of-thirds grid), and a supersampled PNG rendered off-screen in tiles with
// jittered accumulation, soft shadows and ambient occlusion. Those extra passes only run for a photo, on the main
// thread in small slices (no workers, no Wasm: the page's CSP).
export const NAME = 'lighting';
export const LANE = 'B';
// [key, English label]: the names are ours (CONTRACT.md, clean room), the default first
export const MOODS = Object.freeze([['neutral', 'Neutral'], ['daylight', 'Daylight'], ['sunset', 'Sunset'], ['neon', 'Neon night'],
  ['spotlight', 'Spotlight'], ['mono', 'Monochrome'], ['overcast', 'Overcast'], ['pastel', 'Pastel morning'], ['storm', 'Storm light'],
  ['poolside', 'Poolside']]);
export const BACKDROPS = Object.freeze([['plain', 'Plain'], ['gradient', 'Gradient'], ['room', 'Walk-in wardrobe'], ['transparent', 'Transparent']]);
export const MAX_LIGHTS = 3;
// photo aspect presets: [key, width, height, English name]
export const ASPECTS = Object.freeze([['1:1', 1, 1, 'Square'], ['4:5', 4, 5, 'Portrait'], ['9:16', 9, 16, 'Story'], ['16:9', 16, 9, 'Wide']]);
export const PHOTO_MAX = 4096;                          // the longest side of a photo, in pixels
// the photo sizes offered (the longest side) and their English names
export const PHOTO_SIZES = Object.freeze([[1080, 'Small'], [2048, 'Large'], [4096, 'Huge']]);
export const DEFAULTS = Object.freeze({mood: 'neutral', backdrop: 'gradient', colour: '#1b222b', lights: []});

// One mood: lights [{c: colour, i: intensity, az: degrees around the character (0 = the camera's side, 90 = to its
// right as seen from the camera), el: degrees above the floor, spot?: {angle, penumbra}}] (the first is the key and
// casts the shadow), hemi: [sky, ground, intensity] or null, env: the image-based light, exposure, ground: the floor
// shadow's darkness, tint: the backdrop colour it suggests, mono: grey picture, studio: the viewer's studio environment
// (Viewer.studioEnv) instead of its room's, tone: 'neutral' for Neutral tone mapping (else the view's ACES).
export const RIGS = Object.freeze({
  // the studio (1.57 studio pass): a large key (a touch warm) at the front left, a soft fill at the right, a cool and a warm rim
  // behind, a little top light; the viewer's studio environment (the same lamps as reflections) and Neutral tone mapping
  // (1.58: white balanced on the front and exposed so a front-lit fabric shows its own colour: a light gray T-shirt of
  // swatch 186 reads about 186 on the chest, not 229 and orange as with exposure 1.6 under a warm key; research/wardrobeprints-158)
  neutral: {lights: [{c: '#fff8f2', i: 2.7, az: -42, el: 28}, {c: '#e6edff', i: 0.8, az: 55, el: 8}, {c: '#b8d2ff', i: 1.6, az: -135, el: 18},
    {c: '#ffcfb3', i: 1.25, az: 138, el: 16}, {c: '#ffffff', i: 0.4, az: 0, el: 78}],
    hemi: null, env: 0.9, exposure: 1, ground: 0.42, tint: '#1b222b', studio: true, tone: 'neutral'},
  daylight: {lights: [{c: '#fff6e6', i: 3, az: 25, el: 62}, {c: '#cfe2ff', i: 0.5, az: -90, el: 20}, {c: '#ffffff', i: 1, az: 180, el: 30}],
    hemi: ['#bcd9ff', '#c9b48f', 0.6], env: 0.9, exposure: 1, ground: 0.38, tint: '#8fb8d8'},
  sunset: {lights: [{c: '#ff9a4d', i: 3, az: 70, el: 12}, {c: '#6a6cff', i: 0.45, az: -70, el: 20}, {c: '#ff5f7a', i: 2.2, az: -150, el: 15}],
    hemi: ['#ff9e6b', '#3b1840', 0.25], env: 0.4, exposure: 1.05, ground: 0.4, tint: '#4a2038'},
  neon: {lights: [{c: '#ff3fb4', i: 2.4, az: 70, el: 15}, {c: '#22d3ee', i: 2, az: -75, el: 10}, {c: '#8b5cf6', i: 2.4, az: 180, el: 30}],
    hemi: null, env: 0.15, exposure: 1, ground: 0.45, tint: '#120a2a'},
  spotlight: {lights: [{c: '#fff2dc', i: 5, az: 10, el: 72, spot: {angle: 0.42, penumbra: 0.55}}, {c: '#ffffff', i: 0.08, az: -60, el: 10},
    {c: '#ffffff', i: 0.9, az: -170, el: 25}], hemi: null, env: 0.08, exposure: 1.1, ground: 0.55, tint: '#0a0a0c'},
  mono: {lights: [{c: '#ffffff', i: 2.6, az: 45, el: 35}, {c: '#ffffff', i: 0.35, az: -70, el: 15}, {c: '#ffffff', i: 2, az: -150, el: 30}],
    hemi: null, env: 0.5, exposure: 1.05, ground: 0.4, tint: '#1c1c1c', mono: true},
  overcast: {lights: [{c: '#e8eef5', i: 1, az: 20, el: 70}, {c: '#dfe6ee', i: 0.6, az: -60, el: 20}, {c: '#ffffff', i: 0.4, az: 180, el: 30}],
    hemi: ['#dfe7f0', '#8a8f86', 1.2], env: 1.2, exposure: 1, ground: 0.22, tint: '#7d8791'},
  pastel: {lights: [{c: '#ffd9c7', i: 2.2, az: 40, el: 25}, {c: '#b9f0ec', i: 0.9, az: -70, el: 15}, {c: '#ffc2e0', i: 1.6, az: -150, el: 25}],
    hemi: ['#ffe4f0', '#a8e6df', 0.5], env: 0.8, exposure: 1, ground: 0.28, tint: '#e9b7c9'},
  storm: {lights: [{c: '#b8c8e0', i: 1.4, az: -30, el: 40}, {c: '#4a5a7a', i: 0.4, az: 70, el: 10}, {c: '#e0f0ff', i: 3.2, az: 170, el: 40}],
    hemi: ['#56667e', '#1d232b', 0.4], env: 0.35, exposure: 0.95, ground: 0.45, tint: '#1f2833'},
  poolside: {lights: [{c: '#fff1d6', i: 2.6, az: 45, el: 50}, {c: '#5ee0ff', i: 1.2, az: -20, el: -35}, {c: '#ffd27a', i: 1.2, az: -160, el: 20}],
    hemi: ['#bfefff', '#1fa6c0', 0.35], env: 0.6, exposure: 1, ground: 0.3, tint: '#0f3d4c'},
});
// quick extra lights (the Lights panel's "Add rim light" and "Add fill light")
export const LIGHT_PRESETS = Object.freeze({
  rim: Object.freeze({colour: '#d6e4ff', intensity: 5, angle: 160, height: 0.4}),
  fill: Object.freeze({colour: '#ffe9d6', intensity: 2, angle: -55, height: 0.1}),
  light: Object.freeze({colour: '#ffffff', intensity: 3, angle: 45, height: 0.3}),
});
const SHADOW = {hd: 2048, web: 1024, simple: 512};
const HEX = /^#[0-9a-f]{6}$/i;

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const num = (x, d) => (Number.isFinite(Number(x)) && x !== null && x !== '' ? Number(x) : d);
export const isMood = k => MOODS.some(([m]) => m === k);
export const isBackdrop = k => BACKDROPS.some(([b]) => b === k);
// a light as the contract shapes it, every field in range
export function cleanLight(l = {}, base = LIGHT_PRESETS.light) {
  const colour = HEX.test(l.colour || '') ? l.colour.toLowerCase() : base.colour;
  let angle = num(l.angle, base.angle) % 360;
  if (angle > 180) angle -= 360; else if (angle < -180) angle += 360;
  return {colour, intensity: clamp(num(l.intensity, base.intensity), 0, 10), angle, height: clamp(num(l.height, base.height), -1, 1)};
}
// the lighting slice of the store with every field valid (a restored or hand-made one may not be)
export function cleanState(s = {}) {
  return {mood: isMood(s.mood) ? s.mood : DEFAULTS.mood, backdrop: isBackdrop(s.backdrop) ? s.backdrop : DEFAULTS.backdrop,
    colour: HEX.test(s.colour || '') ? s.colour.toLowerCase() : DEFAULTS.colour,
    lights: (Array.isArray(s.lights) ? s.lights : []).slice(0, MAX_LIGHTS).map(l => cleanLight(l))};
}
// a direction from the character: az degrees around it (0 the camera's side), el degrees up. Answers a unit [x, y, z]
export function direction(az, el) {
  const a = az * Math.PI / 180, e = el * Math.PI / 180;
  return [Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e)];
}
// an extra light in the rig's terms: intensity 0-10 is 0-5 in three.js units, height -1..1 is -70..70 degrees
export const rigLight = l => { const c = cleanLight(l); return {c: c.colour, i: c.intensity * 0.5, az: c.angle, el: c.height * 70}; };
// '#rrggbb' helpers
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const hex = a => '#' + a.map(v => clamp(Math.round(v), 0, 255).toString(16).padStart(2, '0')).join('');
export const mix = (a, b, t) => { const x = rgb(a), y = rgb(b); return hex(x.map((v, i) => v + (y[i] - v) * t)); };
export const grey = h => { const [r, g, b] = rgb(h), l = 0.2126 * r + 0.7152 * g + 0.0722 * b; return hex([l, l, l]); };
// what is drawn behind the character: {kind: 'solid'|'radial'|'checker'|'room', colour, inner?, outer?}
export function backdropPaint(state = {}) {
  const s = cleanState(state), mono = !!RIGS[s.mood].mono, c = mono ? grey(s.colour) : s.colour;
  if (s.backdrop === 'transparent') return {kind: 'checker', colour: c};
  if (s.backdrop === 'room') return {kind: 'room', colour: '#0c0806'};
  if (s.backdrop === 'gradient') return {kind: 'radial', colour: c, inner: mix(c, '#ffffff', 0.2), outer: mix(c, '#000000', 0.62)};
  return {kind: 'solid', colour: c};
}
// the same as a CSS background for the element behind the canvas
export function cssBackground(p) {
  if (p.kind === 'radial') return `radial-gradient(ellipse 75% 80% at 50% 40%, ${p.inner} 0%, ${p.colour} 45%, ${p.outer} 100%)`;
  if (p.kind === 'checker') return 'repeating-conic-gradient(#3b3a4a 0 25%, #282736 0 50%) 0 0 / 20px 20px';
  return p.colour;
}
// the stage object's apply() takes the contract's {THREE, scene, camera, renderer}, or the older positional form
export function stageArgs(a, b, c, d) {
  if (a && a.scene) return a;
  if (a && a.Scene) return {THREE: a, scene: b, renderer: c, camera: d};
  return {scene: a, renderer: b, camera: c};
}
const query = () => { try { return new URL(import.meta.url).search; } catch { return ''; } };

export function create(ctx = {}) {
  const store = ctx.store, bus = ctx.bus;
  const emit = (n, d) => { try { bus?.emit(n, d); } catch { /* a listener's bug is not ours */ } };
  const pref = (k, d) => { try { return ctx.prefs?.get(k, d) ?? d; } catch { return d; } };
  const setPref = (k, v) => { try { ctx.prefs?.set(k, v); } catch { /* storage off */ } };
  let mine = cleanState(store?.get?.().lighting || pref('lighting', DEFAULTS));
  const cur = () => (store?.get ? cleanState(store.get().lighting || mine) : mine);
  // Photo mode's choices (store ext B, remembered in prefs)
  const P = Object.assign(store?.ext ? store.ext('B') : {}, {aspect: '4:5', long: 2048, grid: true, hq: true, transparent: false}, pref('photo', {}));
  let el = null, ui = null, bd = null, frame = null, panel = null, rig = null, photoMod = null, photoOpen = false, busy = false;
  let ro = null, roomWatch = 0, lastUrl = '', lastBlob = null, disposed = false;
  const offs = [], override = {noRoom: false};

  // a text with its numbers in, then in the page's language (the page's words are keyed with {0} for the numbers, so the
  // numbers go in first): for <option> text, which the page does not translate as it appears
  const words = (s, ...a) => {
    const f = String(s).replace(/\{(\d+)\}/g, (m, i) => (a[i] ?? m));
    try { return (typeof ctx.host?.T === 'function' && ctx.host.T(f)) || f; } catch { return f; }
  };
  const three = () => { try { return ctx.viewer?.three?.() || null; } catch { return null; } };
  const viewerObj = () => rig?.viewer || three()?.viewer || null;
  // the viewer draws on demand: ask it to (light:change is the contract's way; the Viewer's render() when we hold it)
  const redraw = () => { try { viewerObj()?.render?.(); } catch { /* lost context */ } };

  function put(patch) {
    mine = cleanState({...cur(), ...patch});
    store?.set?.({lighting: mine});
    setPref('lighting', mine);
    sync();
    emit('light:change', {mood: mine.mood, backdrop: mine.backdrop});
  }

  // ---- the rig: our lights in the viewer's scene
  function attach(o) {
    if (disposed || !o?.scene) return;
    const THREE = o.THREE || three()?.THREE || rig?.THREE;
    if (!THREE) return;
    if (rig && rig.scene === o.scene) { Object.assign(rig, {renderer: o.renderer || rig.renderer, camera: o.camera || rig.camera}); build(); return; }
    detach();
    const scene = o.scene, renderer = o.renderer || null, v = o.viewer || three()?.viewer || null;
    rig = {THREE, scene, renderer, camera: o.camera || null, viewer: v, group: new THREE.Group(), lights: [], key: null, hemi: null, dirty: true,
      prev: {before: Object.prototype.hasOwnProperty.call(scene, 'onBeforeRender') ? scene.onBeforeRender : null,
        exposure: renderer?.toneMappingExposure, env: scene.environmentIntensity, ground: v?.ground?.material?.opacity,
        envMap: scene.environment, tone: renderer?.toneMapping,
        filter: renderer?.domElement?.style?.filter || ''}};
    rig.group.name = 'wdx-lighting';
    scene.add(rig.group);
    const before = rig.prev.before;
    scene.onBeforeRender = function (r, s, cam, rt) {
      enforce(r);
      if (before) try { before.call(this, r, s, cam, rt); } catch { /* theirs */ }
    };
    build();
  }
  function detach() {
    if (!rig) return;
    const {scene, renderer, prev} = rig, v = rig.viewer;
    clearLights();
    scene.remove(rig.group);
    if (prev.before) scene.onBeforeRender = prev.before; else delete scene.onBeforeRender;
    if (renderer) { if (prev.exposure !== undefined) renderer.toneMappingExposure = prev.exposure; if (renderer.domElement?.style) renderer.domElement.style.filter = prev.filter; }
    if (prev.env !== undefined) scene.environmentIntensity = prev.env;
    if (prev.envMap !== undefined) scene.environment = prev.envMap;
    if (renderer && prev.tone !== undefined) renderer.toneMapping = prev.tone;
    if (v?.lights) v.lights.visible = true;
    if (v?.ground?.material && prev.ground !== undefined) v.ground.material.opacity = prev.ground;
    if (v?.bd?.root) v.bd.root.visible = !!v.bd.on;
    rig = null;
  }
  function clearLights() {
    for (const l of [...rig.lights, rig.hemi].filter(Boolean)) {
      rig.group.remove(l);
      if (l.target) rig.group.remove(l.target);
      l.shadow?.map?.dispose?.();
      l.dispose?.();
    }
    rig.lights = []; rig.hemi = null; rig.key = null;
  }
  function build() {
    if (!rig) return;
    const {THREE, group} = rig, s = cur(), R = RIGS[s.mood];
    clearLights();
    const shadows = !!rig.renderer?.shadowMap?.enabled, q = rig.viewer?.quality, sm = (photoOpen ? 2 : 1) * (SHADOW[q] || 1024);
    [...R.lights, ...s.lights.map(rigLight)].forEach((d, n) => {
      const L = d.spot ? new THREE.SpotLight(d.c, d.i, 0, d.spot.angle, d.spot.penumbra, 0) : new THREE.DirectionalLight(d.c, d.i);
      L.name = n === 0 ? 'wdx-key' : n < R.lights.length ? 'wdx-mood' : 'wdx-extra';
      L.userData.wdx = {dir: direction(d.az, d.el), spot: !!d.spot};
      if (n === 0 && shadows) {
        const max = rig.renderer?.capabilities?.maxTextureSize || 4096;
        L.castShadow = true;
        L.shadow.mapSize.set(Math.min(sm, max), Math.min(sm, max));
        L.shadow.bias = -0.0004; L.shadow.normalBias = 0.02; L.shadow.radius = photoOpen ? 6 : 4;
      }
      group.add(L, L.target);
      rig.lights.push(L);
    });
    rig.key = rig.lights[0] || null;
    if (R.hemi) { rig.hemi = new THREE.HemisphereLight(R.hemi[0], R.hemi[1], R.hemi[2]); rig.hemi.name = 'wdx-bounce'; group.add(rig.hemi); }
    rig.dirty = true;
  }
  // the character's box: the viewer's body when it has one, else what is in the scene apart from the room and us
  function subjectBox() {
    const {THREE, scene} = rig, v = rig.viewer, box = new THREE.Box3(), one = new THREE.Box3();
    const from = v?.base?.root || v?.root || scene, skip = new Set([rig.group, v?.bd?.root, v?.ground].filter(Boolean));
    from.traverseVisible?.(o => {
      for (let p = o; p; p = p.parent) if (skip.has(p)) return;
      if ((o.isMesh || o.isLine || o.isPoints) && o.geometry) { one.makeEmpty(); one.expandByObject(o, false); box.union(one); }
    });
    if (box.isEmpty()) box.setFromCenterAndSize(new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.6, 1.8, 0.4));
    return box;
  }
  // put every light around the character and fit the key's shadow to it
  function fit() {
    const {THREE} = rig, box = subjectBox(), c = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3());
    const ext = Math.max(size.x, size.y, size.z, 0.2) * 0.75;
    for (const L of rig.lights) {
      const [x, y, z] = L.userData.wdx.dir;
      L.position.set(c.x + x * ext * 4, c.y + y * ext * 4, c.z + z * ext * 4);
      L.target.position.copy(c);
      if (L.castShadow && !L.userData.wdx.spot) {
        const sc = L.shadow.camera;
        sc.left = sc.bottom = -ext; sc.right = sc.top = ext; sc.near = ext * 0.5; sc.far = ext * 8;
        sc.updateProjectionMatrix();
      } else if (L.castShadow) { L.shadow.camera.near = ext * 0.5; L.shadow.camera.far = ext * 8; L.shadow.camera.updateProjectionMatrix(); }
      L.updateMatrixWorld(); L.target.updateMatrixWorld();
    }
    rig.fitAt = {c: c.toArray(), ext};
  }
  const roomOn = v => !!(v?.bd?.on && v.bd.root);
  // run before every frame the scene draws (ours and the viewer's): the mood stays in force
  function enforce(renderer) {
    if (!rig) return;
    const s = cur(), R = RIGS[s.mood], v = rig.viewer, scene = rig.scene;
    if (rig.dirty) { rig.dirty = false; try { fit(); } catch { /* an odd scene: lights keep their places */ } }
    if (v?.lights && v.lights !== rig.group) v.lights.visible = false;
    const room = s.backdrop === 'room' && !override.noRoom && roomOn(v);
    scene.environmentIntensity = R.env * (room ? 0.75 : 1);
    const env = R.studio && !room && typeof v?.studioEnv === 'function' ? v.studioEnv() : rig.prev.envMap;
    if (env !== undefined && scene.environment !== env) scene.environment = env;
    if (renderer) {
      renderer.toneMappingExposure = R.exposure;
      const tm = R.tone === 'neutral' && rig.THREE.NeutralToneMapping !== undefined ? rig.THREE.NeutralToneMapping : rig.prev.tone;
      if (tm !== undefined && renderer.toneMapping !== tm) renderer.toneMapping = tm;
    }
    if (v?.ground?.material) v.ground.material.opacity = R.ground;
    if (room) v.bd.root.visible = true;
    else { scene.background = null; if (v?.bd?.root) v.bd.root.visible = false; }
  }

  // ---- the stage object handed to the viewer (CONTRACT.md: applied whenever the scene is built)
  const stage = {
    apply(a, b, c, d) { attach(stageArgs(a, b, c, d)); sync(); },
    dispose() { detach(); },
    // for photo.js: the key light (soft shadows) and the room switch while a sample draws
    get key() { return rig?.key || null; },
    override,
  };

  // ---- what is drawn: the rig, the element behind the canvas, the controls
  function sync() {
    const s = cur(), R = RIGS[s.mood];
    if (rig) {
      // a new mood, a light more or less, or Photo mode's sharper shadow: build again; a slider moved: change in place
      const want = `${s.mood}|${s.lights.length}|${photoOpen}`;
      if (rig.built !== want) { rig.built = want; build(); }
      else {
        const extra = rig.lights.slice(R.lights.length);
        s.lights.map(rigLight).forEach((d, i) => {
          const L = extra[i];
          if (!L) return;
          L.color.set(d.c); L.intensity = d.i; L.userData.wdx.dir = direction(d.az, d.el);
        });
        rig.dirty = true;
      }
      if (rig.renderer?.domElement?.style) rig.renderer.domElement.style.filter = R.mono ? 'grayscale(1) contrast(1.08)' : rig.prev.filter;
      if (s.backdrop === 'room') wantRoom();
    }
    if (bd) {
      const p = backdropPaint(s);
      bd.style.background = cssBackground(p);
      bd.dataset.wdxLtKind = p.kind;
    }
    syncUi();
    redraw();
  }
  // the walk-in wardrobe: the viewer's game room (ui/viewer3d.js), shown and remembered as the player's choice
  function roomState() {
    const v = viewerObj();
    if (!v?.bd) return 'none';
    if (v.quality === 'simple') return 'simple';
    if (!v.bd.kind) return 'none';
    if (v.bd.state === 'failed') return 'failed';
    return roomOn(v) ? 'on' : v.bd.state === 'loading' || v.bd.state === 'idle' ? 'loading' : 'ready';
  }
  function wantRoom() {
    const v = viewerObj();
    if (!v?.setSimple || !v.bd?.kind || v.quality === 'simple') { note(); return; }
    if (!roomOn(v)) { try { v.setSimple(false, true); } catch { /* the viewer said no */ } }
    clearTimeout(roomWatch);
    let n = 0;
    const tick = () => { if (disposed) return; note(); redraw(); const st = roomState(); if (st === 'loading' && n++ < 60) roomWatch = setTimeout(tick, 500); };
    tick();
  }
  // a short line under the controls: the room loading or not available
  function note() {
    const p = ui?.querySelector('[data-wdx-lt-note]');
    if (!p) return;
    const st = cur().backdrop === 'room' ? roomState() : '';
    const text = st === 'loading' ? 'Loading the walk-in wardrobe…' : st === 'failed' ? 'The walk-in wardrobe couldn’t load. The plain backdrop is shown instead.'
      : st === 'simple' ? 'The walk-in wardrobe needs Normal or High 3D quality.' : st === 'none' ? 'The walk-in wardrobe isn’t available here yet.' : '';
    p.textContent = text;
    p.hidden = !text;
  }
  // the controls (1.62.0, wardroberedo): two quiet buttons at the stage's top inline-start corner. Lighting opens one
  // panel under it with three tabs (the moods, the backdrops and their colour, the extra lights); Photo mode opens the
  // Photo panel. The mood's colours show on the Lighting button
  const icon = n => `<svg class="icon" aria-hidden="true"><use href="#i-${n}"/></svg>`;
  // a mood's little preview: its key and rim colours over its backdrop tint
  const moodDot = k => { const R = RIGS[k], a = R.lights[0].c, b = R.lights[2]?.c || a; return `background: radial-gradient(circle at 30% 28%, ${a} 0 22%, transparent 62%), radial-gradient(circle at 78% 72%, ${b} 0 16%, transparent 58%), ${R.mono ? grey(R.tint) : R.tint}`; };
  const bdDot = (k, s) => cssBackground(backdropPaint({...s, backdrop: k})).replace(/ 0 0 \/ 20px 20px$/, ' 0 0 / 10px 10px');
  const PANELS = {mood: 'Lighting mood', backdrop: 'Backdrop', lights: 'Extra lights'};
  function barHtml() {
    return `<div class="wdx-lt-bar" role="toolbar" aria-label="Lighting and backdrop" data-wdx-rove="light">
      <button type="button" class="wdx-lt-btn wdx-lt-main" data-wdx-lt-main aria-expanded="false" aria-controls="wdx-lt-pop"><span class="wdx-lt-dot" data-wdx-lt-dot aria-hidden="true" style="${moodDot(cur().mood)}"></span><span class="wdx-lt-t">Lighting</span></button>
      <button type="button" class="wdx-lt-btn" data-wdx-lt-photo aria-pressed="false">${icon('focus')}<span class="wdx-lt-t">Photo mode</span></button>
    </div>
    <div class="wdx-lt-pop" id="wdx-lt-pop" data-wdx-lt-pop role="group" hidden></div>
    <p class="wdx-lt-note" data-wdx-lt-note role="status" hidden></p>`;
  }
  function moodHtml() {
    const s = cur();
    return `<div class="wdx-lt-pop-head"><span class="wdx-lt-muted">Real lights around the character.</span></div>
      <div class="wdx-lt-chips">${MOODS.map(([k, label]) => `<button type="button" class="wdx-lt-chip" data-wdx-lt-mood="${k}" aria-pressed="${k === s.mood}">`
        + `<span class="wdx-lt-dot" aria-hidden="true" style="${moodDot(k)}"></span><span>${label}</span></button>`).join('')}</div>`;
  }
  function backdropHtml() {
    const s = cur(), st = roomState(), roomOff = st === 'none' || st === 'simple';
    return `<div class="wdx-lt-chips">${BACKDROPS.map(([k, label]) => `<button type="button" class="wdx-lt-chip" data-wdx-lt-bd="${k}" aria-pressed="${k === s.backdrop}"${k === 'room' && roomOff ? ' disabled' : ''}>`
        + `<span class="wdx-lt-dot wdx-lt-dot-sq${k === 'room' ? ' wdx-lt-dot-room' : ''}" aria-hidden="true"${k === 'room' ? '' : ` style="background: ${bdDot(k, s)}"`}></span><span>${label}</span></button>`).join('')}</div>
      ${s.backdrop === 'plain' || s.backdrop === 'gradient' ? `<label class="wdx-lt-row"><span>Colour</span><input type="color" data-wdx-lt-colour value="${s.colour}"></label>` : ''}
      ${roomOff ? `<p class="wdx-lt-muted">${st === 'simple' ? 'The walk-in wardrobe needs Normal or High 3D quality.' : 'The walk-in wardrobe isn’t available here yet.'}</p>` : ''}`;
  }
  function lightsHtml() {
    const s = cur(), full = s.lights.length >= MAX_LIGHTS;
    const rows = s.lights.map((l, i) => `<fieldset class="wdx-lt-light" data-wdx-lt-i="${i}">
      <legend>Light ${i + 1}</legend>
      <label class="wdx-lt-row"><span>Colour</span><input type="color" data-wdx-lt-k="colour" value="${l.colour}"></label>
      <label class="wdx-lt-row"><span>Strength</span><input type="range" min="0" max="10" step="0.1" data-wdx-lt-k="intensity" value="${l.intensity}"></label>
      <label class="wdx-lt-row"><span>Angle</span><input type="range" min="-180" max="180" step="1" data-wdx-lt-k="angle" value="${l.angle}"></label>
      <label class="wdx-lt-row"><span>Height</span><input type="range" min="-1" max="1" step="0.05" data-wdx-lt-k="height" value="${l.height}"></label>
      <button type="button" class="btn small quiet" data-wdx-lt-remove="${i}">${icon('trash')}<span>Remove light ${i + 1}</span></button>
    </fieldset>`).join('');
    return `<div class="wdx-lt-pop-head"><span class="wdx-lt-muted">Up to ${MAX_LIGHTS}, on top of the mood.</span></div>
      ${rows || '<p class="wdx-lt-muted">No extra lights yet. A rim light draws the outline, a fill light softens the shadows.</p>'}
      <div class="wdx-lt-adds">
        <button type="button" class="btn small" data-wdx-lt-add="rim"${full ? ' disabled' : ''}>${icon('plus')}<span>Add rim light</span></button>
        <button type="button" class="btn small" data-wdx-lt-add="fill"${full ? ' disabled' : ''}>${icon('plus')}<span>Add fill light</span></button>
      </div>`;
  }
  // the panel's tabs, then the open tab's controls
  const tabsHtml = kind => `<div class="wdx-lt-tabs" role="tablist" aria-label="Lighting" data-wdx-rove="lt-tabs">${Object.entries(PANELS).map(([k, label]) =>
    `<button type="button" class="wdx-lt-tab" role="tab" id="wdx-lt-tab-${k}" data-wdx-lt-open="${k}" aria-selected="${k === kind}" aria-controls="wdx-lt-panel">${label}</button>`).join('')}</div>`;
  const popHtml = kind => `${tabsHtml(kind)}<div class="wdx-lt-panel" id="wdx-lt-panel" role="tabpanel" aria-labelledby="wdx-lt-tab-${kind}">${kind === 'mood' ? moodHtml() : kind === 'backdrop' ? backdropHtml() : lightsHtml()}</div>`;
  let open = '', last = 'mood';                           // the panel showing: '', 'mood', 'backdrop' or 'lights'
  function showPop(kind, focus = true) {
    const pop = ui?.querySelector('[data-wdx-lt-pop]');
    if (!pop) return;
    open = PANELS[kind] ? kind : '';
    if (open) last = open;
    ui.querySelector('[data-wdx-lt-main]')?.setAttribute('aria-expanded', String(!!open));
    pop.hidden = !open;
    if (!open) { pop.innerHTML = ''; return; }
    pop.setAttribute('aria-label', PANELS[open]);
    pop.innerHTML = popHtml(open);
    if (focus === 'tab') pop.querySelector(`[data-wdx-lt-open="${open}"]`)?.focus();
    else if (focus) (pop.querySelector('.wdx-lt-panel [aria-pressed="true"]') || pop.querySelector('.wdx-lt-panel input, .wdx-lt-panel button:not([disabled])'))?.focus();
  }
  // redraw the open panel, unless a slider or colour in it is being moved (it would lose the pointer)
  function refreshPop() {
    const pop = ui?.querySelector('[data-wdx-lt-pop]');
    if (!pop || !open) return;
    const a = typeof document !== 'undefined' ? document.activeElement : null;
    if (a && pop.contains(a) && a.matches('input')) return;
    const key = a && pop.contains(a) ? [...a.attributes].filter(x => x.name.startsWith('data-wdx-lt-')).map(x => `[${x.name}="${x.value}"]`).join('') : '';
    pop.innerHTML = popHtml(open);
    if (key) pop.querySelector(key)?.focus();
  }
  function syncUi() {
    if (!ui) return;
    const dot = ui.querySelector('[data-wdx-lt-dot]');
    if (dot) dot.setAttribute('style', moodDot(cur().mood));
    ui.querySelector('[data-wdx-lt-photo]')?.setAttribute('aria-pressed', String(photoOpen));
    refreshPop();
    note();
  }
  function onInput(e) {
    const t = e.target;
    if (t.matches?.('[data-wdx-lt-k]')) {
      const i = Number(t.closest('[data-wdx-lt-i]')?.dataset.wdxLtI), k = t.dataset.wdxLtK;
      updateLight(i, {[k]: k === 'colour' ? t.value : Number(t.value)});
    } else if (t.matches?.('[data-wdx-lt-colour]')) backdrop(cur().backdrop, {colour: t.value});
  }
  function onClick(e) {
    const t = e.target.closest?.('button');
    if (!t || !ui?.contains(t)) return;
    if ('wdxLtMain' in t.dataset) showPop(open ? '' : last);
    else if (t.dataset.wdxLtOpen) showPop(t.dataset.wdxLtOpen, 'tab');
    else if (t.matches('[data-wdx-lt-photo]')) { showPop(''); if (photoOpen) closePhoto(); else openPhoto(); }
    else if (t.dataset.wdxLtMood) { apply(t.dataset.wdxLtMood); emit('announce', {text: MOODS.find(m => m[0] === t.dataset.wdxLtMood)?.[1] || ''}); }
    else if (t.dataset.wdxLtBd) { backdrop(t.dataset.wdxLtBd); refreshPop(); }
    else if (t.dataset.wdxLtAdd) {
      const i = addLight({...LIGHT_PRESETS[t.dataset.wdxLtAdd]});
      refreshPop();
      ui.querySelector(`[data-wdx-lt-i="${i}"] input`)?.focus();
    } else if (t.dataset.wdxLtRemove !== undefined) {
      removeLight(Number(t.dataset.wdxLtRemove));
      refreshPop();
      ui.querySelector('[data-wdx-lt-pop] input, [data-wdx-lt-pop] button:not([disabled])')?.focus();
    }
  }
  function onKey(e) {
    if (e.key === 'Escape' && open) {
      const b = ui.querySelector('[data-wdx-lt-main]');
      showPop('');
      b?.focus();
      e.stopPropagation();
      return;
    }
  }
  // a click elsewhere closes the open panel
  function onDocDown(e) { if (open && ui && !ui.contains(e.target)) showPop('', false); }
  // ---- the module's API
  // its controls into the stage region (beside the viewer's canvas, never over it), the stage object to the viewer
  function mount(region) {
    if (disposed || el || !region || typeof document === 'undefined') { if (!el) handStage(); return; }
    el = region;
    ctx.css?.('lighting.css');
    bd = document.createElement('div');
    bd.className = 'wdx-lt-bd';
    bd.setAttribute('aria-hidden', 'true');
    el.prepend(bd);                                       // behind the viewer's canvas (painted first)
    ui = document.createElement('div');
    ui.className = 'wdx-lt';
    ui.innerHTML = barHtml();
    el.append(ui);
    ui.addEventListener('input', onInput);
    ui.addEventListener('click', onClick);
    ui.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onDocDown, true);
    handStage();
    sync();
  }
  function handStage() {
    try { ctx.viewer?.setStage?.(stage); } catch (e) { emit('error', {module: NAME, code: 'stage', detail: String(e?.message || e)}); }
    const t = three();
    if (t?.scene) attach(t);
  }
  function apply(mood) { if (isMood(mood)) put({mood, colour: RIGS[mood].tint}); }
  // kind: a BACKDROPS key; colour: '#rrggbb' for plain and gradient
  function backdrop(kind, {colour} = {}) {
    if (!isBackdrop(kind)) return;
    put({backdrop: kind, ...(HEX.test(colour || '') ? {colour} : {})});
    if (kind === 'room') wantRoom();
  }
  // a light: {colour: '#rrggbb', intensity: 0-10, angle: degrees around the character, height: -1..1}; answers its index or -1
  function addLight(l = {}) {
    const ls = cur().lights;
    if (ls.length >= MAX_LIGHTS) return -1;
    put({lights: [...ls, cleanLight(l)]});
    return ls.length;
  }
  function updateLight(i, patch = {}) {
    const ls = [...cur().lights];
    if (!ls[i]) return false;
    ls[i] = cleanLight({...ls[i], ...patch}, ls[i]);
    put({lights: ls});
    return true;
  }
  function removeLight(i) { const ls = cur().lights; if (!ls[i]) return false; put({lights: ls.filter((_, k) => k !== i)}); return true; }

  // ---- Photo mode
  async function loadPhoto() { return (photoMod ||= await import(`./photo.js${query()}`)); }
  async function openPhoto() {
    if (photoOpen || disposed) return;
    photoOpen = true;
    if (store?.get) store.set({ui: {...store.get().ui, photo: true}});
    emit('photo:open', {});
    sync();                                              // sharper shadows while Photo mode is open
    let M = null;
    try { M = await loadPhoto(); } catch (e) { emit('error', {module: NAME, code: 'photo', detail: String(e?.message || e)}); }
    if (!photoOpen || disposed || !M || typeof document === 'undefined') return;
    const overlay = ctx.region?.('overlay');
    if (overlay) {
      panel = document.createElement('div');
      panel.className = 'wdx-lt-photo';
      panel.setAttribute('role', 'dialog');
      panel.setAttribute('aria-labelledby', 'wdx-lt-photo-h');
      panel.innerHTML = M.panelHtml(P, {ASPECTS, PHOTO_SIZES, transparent: cur().backdrop === 'transparent', T: words});
      overlay.append(panel);
      panel.addEventListener('click', onPanelClick);
      panel.addEventListener('change', onPanelChange);
      panel.addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); closePhoto(); } });
      if (lastUrl) showLast(lastUrl);
      (panel.querySelector('input[name="wdx-lt-aspect"]:checked') || panel.querySelector('[data-wdx-lt-shoot]'))?.focus();
    }
    if (el) {
      frame = document.createElement('div');
      frame.className = 'wdx-lt-frame';
      frame.setAttribute('aria-hidden', 'true');
      frame.innerHTML = '<div class="wdx-lt-frame-box"><i class="wdx-lt-c wdx-lt-c1"></i><i class="wdx-lt-c wdx-lt-c2"></i><i class="wdx-lt-c wdx-lt-c3"></i><i class="wdx-lt-c wdx-lt-c4"></i></div>';
      el.insertBefore(frame, ui);
      if (typeof ResizeObserver === 'function') { ro = new ResizeObserver(placeFrame); ro.observe(el); }
      placeFrame();
    }
    emit('announce', {text: 'Photo mode is on.'});
  }
  function closePhoto() {
    if (!photoOpen) return;
    photoOpen = false;
    ro?.disconnect(); ro = null;
    frame?.remove(); frame = null;
    panel?.remove(); panel = null;
    if (store?.get) store.set({ui: {...store.get().ui, photo: false}});
    emit('photo:close', {});
    sync();
    ui?.querySelector('[data-wdx-lt-photo]')?.focus();
    emit('announce', {text: 'Photo mode is off.'});
  }
  // the framing guide over the canvas: the photo's shape, centred, with thirds and corner marks
  function placeFrame() {
    if (!frame || !el || !photoMod) return;
    const a = ASPECTS.find(x => x[0] === P.aspect) || ASPECTS[1], canvas = three()?.renderer?.domElement;
    const er = el.getBoundingClientRect(), cr = canvas?.isConnected ? canvas.getBoundingClientRect() : er;
    const r = photoMod.frameRect(cr.width, cr.height, a[1] / a[2]);
    const box = frame.firstElementChild, ox = cr.left - er.left, oy = cr.top - er.top;
    Object.assign(box.style, {insetInlineStart: `${ox + r.x}px`, insetBlockStart: `${oy + r.y}px`, inlineSize: `${r.w}px`, blockSize: `${r.h}px`});
    frame.dataset.wdxLtGrid = P.grid ? 'on' : 'off';
  }
  function savePhotoPrefs() { setPref('photo', {aspect: P.aspect, long: P.long, grid: P.grid, hq: P.hq, transparent: P.transparent}); }
  function onPanelChange(e) {
    const t = e.target;
    if (t.name === 'wdx-lt-aspect') { P.aspect = t.value; placeFrame(); }
    else if (t.matches('[data-wdx-lt-size]')) P.long = Number(t.value) || 2048;
    else if (t.matches('[data-wdx-lt-grid]')) { P.grid = t.checked; placeFrame(); }
    else if (t.matches('[data-wdx-lt-hq]')) P.hq = t.checked;
    else if (t.matches('[data-wdx-lt-alpha]')) P.transparent = t.checked;
    savePhotoPrefs();
  }
  function status(text) { const s = panel?.querySelector('[data-wdx-lt-status]'); if (s) s.textContent = text; }
  function showLast(url) {
    const f = panel?.querySelector('[data-wdx-lt-last]');
    if (!f) return;
    f.hidden = false;
    f.querySelector('img').src = url;
  }
  async function onPanelClick(e) {
    const t = e.target.closest?.('button');
    if (!t) return;
    if (t.matches('[data-wdx-lt-close]')) { closePhoto(); return; }
    if (t.matches('[data-wdx-lt-save]')) { if (lastUrl) download(lastUrl); return; }
    if (t.matches('[data-wdx-lt-copy]')) { copyLast(); return; }
    if (!t.matches('[data-wdx-lt-shoot]') || busy) return;
    busy = true;
    t.disabled = true;
    panel.setAttribute('aria-busy', 'true');
    status('Taking your photo…');
    let blob = null;
    try {
      blob = await capture({aspect: P.aspect, long: P.long, transparent: P.transparent || cur().backdrop === 'transparent', hq: P.hq,
        onProgress: (n, of) => status(`Rendering, ${Math.round(n / of * 100)}% done.`)});
    } catch (err) { emit('error', {module: NAME, code: 'capture', detail: String(err?.message || err)}); }
    busy = false;
    if (panel) { t.disabled = false; panel.removeAttribute('aria-busy'); }
    if (!blob) { status('The photo couldn’t be made. Try a smaller size or turn Extra quality off.'); return; }
    if (lastUrl) URL.revokeObjectURL(lastUrl);
    lastUrl = URL.createObjectURL(blob);
    lastBlob = blob;
    download(lastUrl);
    showLast(lastUrl);
    const dim = photoMod.photoSize(ASPECTS.find(x => x[0] === P.aspect) || ASPECTS[1], P.long);
    status(`Photo saved, ${dim.w} x ${dim.h} pixels.`);
    emit('announce', {text: 'Photo saved.'});
  }
  function download(url) {
    const a = document.createElement('a');
    const who = store?.get?.().who || ctx.host?.who?.() || 'lucia';
    a.href = url; a.download = photoMod.fileName(who, P.aspect, new Date());
    document.body.append(a); a.click(); a.remove();
  }
  async function copyLast() {
    try {
      if (!lastBlob || typeof ClipboardItem !== 'function') throw new Error('no clipboard');
      await navigator.clipboard.write([new ClipboardItem({'image/png': lastBlob})]);
      status('Photo copied.');
    } catch { status('Your browser didn’t allow copying the picture. Use Save again instead.'); }
  }
  // a photo: {aspect, long, transparent, hq} -> Promise<Blob | null>. Off-screen: the view on screen never changes size
  // (1.62.0) the character holds the still pose while the photo is drawn: the viewer's idle animation waits (holdPose)
  async function capture(opts = {}) {
    try { ctx.viewer?.holdPose?.(true); } catch { /* an older viewer */ }
    try { return await captureNow(opts); } finally { try { ctx.viewer?.holdPose?.(false); } catch { /* gone */ } }
  }
  async function captureNow({aspect = P.aspect, long = P.long, transparent = false, hq = P.hq, onProgress} = {}) {
    const a = ASPECTS.find(x => x[0] === aspect) || ASPECTS[1];
    const t = three();
    if (t?.scene && t.renderer && t.camera) {
      if (!rig || rig.scene !== t.scene) attach(t);
      try {
        const M = await loadPhoto(), s = cur(), dim = M.photoSize(a, long);
        const max = Math.min(PHOTO_MAX, t.renderer.capabilities?.maxTextureSize || PHOTO_MAX);
        const k = Math.min(1, max / Math.max(dim.w, dim.h));
        const blob = await M.shoot({THREE: t.THREE || rig?.THREE, scene: t.scene, camera: t.camera, renderer: t.renderer},
          {w: Math.round(dim.w * k), h: Math.round(dim.h * k), ratio: a[1] / a[2], transparent: !!transparent || s.backdrop === 'transparent', hq: !!hq,
            paint: backdropPaint(s), mono: !!RIGS[s.mood].mono, key: rig?.key, override, onProgress, signal: ctx.signal});
        if (blob || ctx.signal?.aborted) return blob;
      } catch (e) { emit('error', {module: NAME, code: 'capture', detail: String(e?.message || e)}); }
    }
    if (ctx.viewer?.renderTo) {
      const dim = {w: 0, h: 0}, L = clamp(Math.round(long) || 2048, 16, PHOTO_MAX);
      [dim.w, dim.h] = a[1] >= a[2] ? [L, Math.round(L * a[2] / a[1])] : [Math.round(L * a[1] / a[2]), L];
      try { return await ctx.viewer.renderTo(dim.w, dim.h, {transparent: !!transparent, scale: 2}); } catch { return null; }
    }
    return null;
  }
  function dispose() {
    if (disposed) return;
    closePhoto();
    disposed = true;
    clearTimeout(roomWatch);
    offs.splice(0).forEach(f => { try { f(); } catch { /* gone */ } });
    detach();
    try { ctx.viewer?.setStage?.(null); } catch { /* the viewer is gone */ }
    if (typeof document !== 'undefined') document.removeEventListener('pointerdown', onDocDown, true);
    if (ui) { ui.removeEventListener('input', onInput); ui.removeEventListener('click', onClick); ui.removeEventListener('keydown', onKey); }
    ui?.remove(); bd?.remove(); ui = bd = el = null;
    if (lastUrl) { try { URL.revokeObjectURL(lastUrl); } catch { /* no URL */ } lastUrl = ''; }
  }

  // the viewer's scene came (or changed) or its pieces moved: fit the lights again. The shell mounts this module into
  // the stage (index.js REGIONS); a host that doesn't (a test, an older shell) still gets the controls when the viewer
  // is ready. mount() runs once either way.
  if (bus?.on) {
    offs.push(bus.on('viewer:ready', () => {
      if (!el && ctx.region) mount(ctx.region('stage'));
      const t = three();
      if (t?.scene && (!rig || rig.scene !== t.scene)) attach(t);
      if (rig) rig.dirty = true;
      sync();
    }));
    for (const n of ['viewer:progress', 'outfit:change', 'char:change']) offs.push(bus.on(n, () => { if (rig) { rig.dirty = true; redraw(); } }));
    offs.push(bus.on('quality:change', () => { if (rig) { rig.built = ''; sync(); } }));   // the shadow's size follows quality
    offs.push(bus.on('host:update', () => syncUi()));
  }
  return {mount, apply, backdrop, addLight, updateLight, removeLight, openPhoto, closePhoto, capture, dispose, stage, state: cur};
}
