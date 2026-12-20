// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's event bus (lane H; ui/wardrobe/CONTRACT.md, "Event bus"). One bus per mounted editor: modules talk
// through it and through the store, never by reaching into each other. A handler that throws is reported on the
// console and the other handlers still run, so one part's bug can't stop the rest. No DOM, so Node can import it.
export const NAME = 'bus';
export const LANE = 'H';

// every event name the modules may emit or listen to, with who emits it (the contract's table has the payloads)
export const EVENTS = Object.freeze({
  'store:change': 'store',        // {keys, state, prev}: any store.set or commit
  'host:update': 'index',         // {}: the page drew again (another save, language, the 3D list arrived)
  'char:change': 'index',         // {who}
  'layout:change': 'index',       // {layout}: 'desktop' | 'compact' | 'tablet' | 'phone' (index.LAYOUTS; also ctx.layout())
  'outfit:change': 'store',       // {who, outfit, label, canUndo, canRedo}: a history step, undo or redo
  'item:try': 'browse',           // {id, who}: wear it (builder applies it)
  'item:preview': 'browse',       // {id, who}: show it on the model without wearing it (viewer)
  'item:preview-end': 'browse',   // {id}
  'item:fav': 'browse',           // {id, on, who?, from?}: also the builder's and the Looks rail's hearts (1.58.0)
  'item:select': 'builder',       // {id | null}: a Wearing chip or the model was picked
  'viewer:pick': 'viewer',        // {id, slot}: a garment clicked on the model
  'viewer:ready': 'viewer',       // {who}: the base body is drawn
  'viewer:progress': 'viewer',    // {loaded, total, hd: {done, total}}
  'viewer:lost': 'viewer',        // {quality}: the WebGL context was lost (the page's sg-3d-lost recovery runs)
  'camera:change': 'viewer',      // {preset}
  'light:change': 'lighting',     // {mood, backdrop}
  'photo:open': 'lighting',       // {}
  'photo:close': 'lighting',      // {}
  'quality:change': 'index',      // {quality, hdplus}: hdplus true when High uses the HD+ tier (ctx.prefs 'hdplus')
  'look:wear': 'looks',           // {look, source}: load a whole look as a new draft (builder applies 'load')
  'check:result': 'builder',      // {who, pieces: {id: status}, blocking: [codes]}
  'write:request': 'index',       // {who}: Write to save pressed (builder stages it)
  'write:done': 'builder',        // {who, ok, code}
  'share:open': 'index',          // {}
  'toast': 'any',                 // {text, kind, undo}: a short message (text in English, translated by the page)
  'announce': 'any',              // {text}: read by screen readers (the live region)
  'error': 'any',                 // {module, code, detail}
});

export function create(ctx = {}) {
  const map = new Map();          // name -> Set of handlers ('*' gets every event)
  const report = ctx.onError || ((name, e) => { try { console.error(`Wardrobe bus: a handler of ${name} failed`, e); } catch { /* no console */ } });
  function on(name, fn) {
    if (typeof fn !== 'function') return () => {};
    if (!map.has(name)) map.set(name, new Set());
    map.get(name).add(fn);
    return () => off(name, fn);
  }
  function off(name, fn) {
    const s = map.get(name);
    if (s) { s.delete(fn); if (!s.size) map.delete(name); }
  }
  function once(name, fn) {
    const stop = on(name, d => { stop(); fn(d); });
    return stop;
  }
  function emit(name, detail = {}) {
    let n = 0;
    for (const key of [name, '*']) {
      for (const fn of [...(map.get(key) || [])]) {
        n++;
        try { key === '*' ? fn(name, detail) : fn(detail); } catch (e) { report(name, e); }
      }
    }
    return n;
  }
  function clear() { map.clear(); }
  return {on, off, once, emit, clear, dispose: clear};
}
