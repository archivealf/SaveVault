// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// The 3D quality (1.54.0, issue #172): one remembered setting for every 3D view (the Mod shop, the Police section,
// View in 3D, the Wardrobe's 3D), kept in this browser's localStorage.
//   simple  Simple: the light files, no game room behind the model, smaller pictures, no smoothing (the phone profile)
//   web     Normal: the light files, the game room behind the model
//   hd      High: the high-detail files (the whole car in full detail, every picture full size)
// A player on the 1.53.1 Windows app opened the Mod shop: on a desktop it loaded High by itself, with no way to pick
// another quality while it loaded, and the high-detail car and the room took the page's memory, so the web view's page
// ended and the app reloaded it. So:
//  - High is never picked for anyone: it loads only when the player picks it (and then on the Load button).
//  - Without a pick: Simple on a phone or small screen, with Data Saver or a slow connection, or on a device that says
//    it has 4 GB of memory or less (navigator.deviceMemory); Normal otherwise.
//  - A Normal or High view marks localStorage while it loads (begin()), and clears the mark once it has drawn. A mark
//    still there when the page starts again (recover()) means the page ended during a load: Simple from then on, and a
//    note says why. The same when a view's WebGL context is lost (lost()): out of graphics memory.
// The page (app.js) reads it as window.SGQuality3D; the tests read it with require().
(() => {
  const KEY = 'sg-3d-quality';          // the player's pick: simple, web or hd
  const WHY = 'sg-3d-quality-why';      // why Simple was set for the player: crash or lost (the note shows until a pick)
  const LOADING = 'sg-3d-loading';      // {q, kind, at} while a Normal or High view loads
  const LEVELS = ['simple', 'web', 'hd'];
  const get = (store, k) => { try { return store ? store.getItem(k) : null; } catch { return null; } };
  const put = (store, k, v) => { try { if (store) store.setItem(k, v); } catch { /* storage off or full: this page only */ } };
  const drop = (store, k) => { try { if (store) store.removeItem(k); } catch { /* storage off */ } };
  const envOf = env => env || (typeof globalThis !== 'undefined' ? globalThis : {});
  const storeOf = env => { try { return envOf(env).localStorage || null; } catch { return null; } };

  // a device that should start on Simple: a phone or small screen, Data Saver or a slow connection, or 4 GB of memory
  // or less (Chromium and the Windows app's WebView2 say it; Firefox and Safari don't, so for them only the rest counts)
  function lowEnd(env) {
    const e = envOf(env), n = e.navigator || {}, c = n.connection;
    const mem = Number(n.deviceMemory);
    if (Number.isFinite(mem) && mem > 0 && mem <= 4) return true;
    if (c && (c.saveData || /(?:^|-)(?:2g|3g)$/.test(String(c.effectiveType || '')))) return true;
    try { return typeof e.matchMedia === 'function' && e.matchMedia('(max-width: 720px), (pointer: coarse)').matches; } catch { return false; }
  }
  // a graphics driver that draws in software (no GPU, or Windows' basic display driver): Simple suits it
  const softwareGpu = name => /swiftshader|llvmpipe|softpipe|software|basic render|microsoft basic/i.test(String(name || ''));

  // the player's own pick, or null
  function picked(store = storeOf()) { const p = get(store, KEY); return LEVELS.includes(p) ? p : null; }
  // the quality to use now: the pick, else Simple or Normal by the device. Never High unless picked.
  function current({store = storeOf(), env} = {}) { return picked(store) || (lowEnd(env) ? 'simple' : 'web'); }
  // the files to load for a quality: the high-detail tier on High only
  const tier = q => (q === 'hd' ? 'hd' : 'web');
  // a pick from the 3D quality menu (remembered; the note about an automatic switch goes)
  function choose(q, store = storeOf()) {
    if (!LEVELS.includes(q)) return current({store});
    put(store, KEY, q); drop(store, WHY);
    return q;
  }
  // why Simple was set by Save Garage ('crash' or 'lost'), for the note under the views; null when the player picked
  function why(store = storeOf()) { const w = get(store, WHY); return w === 'crash' || w === 'lost' ? w : null; }

  // a Normal or High view starts loading: the mark goes into localStorage (synchronously, before the heavy work starts),
  // and the returned done() takes it away once the view has drawn, failed or was closed. Several at once share it.
  let active = 0;
  function begin(q, kind = '', store = storeOf()) {
    if (q === 'simple') return () => {};
    active++;
    put(store, LOADING, JSON.stringify({q, kind: String(kind).slice(0, 20), at: Date.now()}));
    let over = false;
    return () => {
      if (over) return;
      over = true;
      active = Math.max(0, active - 1);
      if (!active) drop(store, LOADING);
    };
  }
  // at the page's start: a mark left over means the page ended while a 3D view loaded (the web view's page ran out of
  // memory, or it stopped answering and was reloaded). Simple from now on. Answers {q, kind, at} of that load, or null.
  function recover(store = storeOf()) {
    const raw = get(store, LOADING);
    if (raw == null) return null;
    drop(store, LOADING);
    let r = null;
    try { r = JSON.parse(raw); } catch { r = null; }
    if (!r || typeof r !== 'object') r = {};
    put(store, KEY, 'simple'); put(store, WHY, 'crash');
    return {q: LEVELS.includes(r.q) ? r.q : null, kind: typeof r.kind === 'string' ? r.kind : '', at: Number(r.at) || 0};
  }
  // a view's WebGL context was lost (the graphics memory ran out): Simple from now on. False when it was Simple already
  // (there is nothing lighter to switch to).
  function lost(q, store = storeOf()) {
    if (q === 'simple') return false;
    put(store, KEY, 'simple'); put(store, WHY, 'lost');
    return true;
  }
  const api = {KEY, WHY, LOADING, LEVELS, lowEnd, softwareGpu, picked, current, tier, choose, why, begin, recover, lost,
    _reset: () => { active = 0; }};
  if (typeof window !== 'undefined') window.SGQuality3D = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
