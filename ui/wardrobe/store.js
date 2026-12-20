// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's shared state (lane E; ui/wardrobe/CONTRACT.md, "Store"). One store per mounted editor. The state is
// replaced, never changed in place: read it with get(), change it with set() (no history) or commit() (one undo step for
// a character's outfit). Each character has its own outfit draft and its own undo and redo. The drafts and their history
// are kept for the browser session (sessionStorage, one key per save), so a reload keeps the work. No DOM, so Node can
// import it; storage is optional.
export const NAME = 'store';
export const LANE = 'E';
export const WHO = Object.freeze(['lucia', 'jason']);
export const QUALITIES = Object.freeze(['simple', 'web', 'hd']);           // ui/quality3d.js: Simple, Normal, High
export const CAMERAS = Object.freeze(['full', 'upper', 'face', 'hands', 'feet', 'back', 'three-quarter']);
export const HISTORY_MAX = 100;                                            // undo steps kept per character
export const DRAFT_KEY = 'sg-wdx-draft:';                                  // + the save's file ('demo' without one)

// an outfit being built: the pieces worn (each garment once), and what the save needs to write it into an outfit slot.
// allowUnwritten is the outfit's own experimental switch (the engine's per-slot 'allowUnwritten'); allowUntested and
// acknowledgeUnverified are the character's (the engine's per-character options), kept here because each character has
// one draft, so turning one on or off is an undo step like any other change.
export function emptyOutfit(who) {
  return {who, slot: null, label: null, flag: 0, allowUnwritten: false, allowUntested: false, acknowledgeUnverified: false, pieces: []};
}
// a piece: {id: 8 hex garment, state: 8 hex StateName or null (the builder picks the game's), hidden, pinned}
export const piece = (id, state = null) => ({id, state, hidden: false, pinned: false});

export function initialState({who = 'lucia', file = '', quality = 'web'} = {}) {
  return {
    v: 1,
    who: WHO.includes(who) ? who : 'lucia',
    file: String(file || ''),
    outfits: {lucia: emptyOutfit('lucia'), jason: emptyOutfit('jason')},
    saved: {lucia: null, jason: null},          // the save's own outfit (an Outfit) to compare with, null until read
    selected: null,                             // a worn garment id, or null
    hover: null,                                // {id, who} while a tile is previewed on the model, else null
    camera: {preset: 'three-quarter', auto: true, turntable: false},
    lighting: {mood: 'neutral', backdrop: 'gradient', colour: '#1b222b', lights: []},
    quality: QUALITIES.includes(quality) ? quality : 'web',
    ui: {rail: 'open', sheet: 'half', panel: 'browse', photo: false, compare: null, busy: 0},
    browse: {cat: 'all', sub: 'all', q: '', facets: {}, sort: 'relevance', view: 'grid'},
    status: {lucia: {}, jason: {}},             // garment id -> a builder STATUS word
    check: null,                                // the engine's last check for this draft ({problems, pieces, refused})
    ext: {},                                    // lane-private slices: ext[lane letter], never read by other lanes
  };
}

const clone = x => (x == null ? x : JSON.parse(JSON.stringify(x)));

export function create(ctx = {}) {
  const bus = ctx.bus || null;
  const storage = ctx.session === undefined ? (typeof sessionStorage !== 'undefined' ? sessionStorage : null) : ctx.session;
  let state = initialState(ctx.initial || {});
  const hist = {lucia: {undo: [], redo: []}, jason: {undo: [], redo: []}};
  const subs = new Set();

  const who_ = w => (WHO.includes(w) ? w : state.who);
  function notify(keys, prev) {
    for (const fn of [...subs]) {
      if (fn.keys && !keys.some(k => fn.keys.includes(k))) continue;
      try { fn(state, prev, keys); } catch (e) { try { console.error('Wardrobe store: a subscriber failed', e); } catch { /* no console */ } }
    }
    bus?.emit('store:change', {keys, state, prev});
  }
  function get() { return state; }
  // patch: top-level keys to replace (a slice is replaced whole: set({camera: {...get().camera, preset: 'face'}}))
  function set(patch, {silent = false} = {}) {
    if (!patch || typeof patch !== 'object') return state;
    const keys = Object.keys(patch).filter(k => k !== 'outfits' && state[k] !== patch[k]);   // outfits only through commit
    if (!keys.length) return state;
    const prev = state;
    state = {...state, ...Object.fromEntries(keys.map(k => [k, patch[k]]))};
    if (!silent) notify(keys, prev);
    return state;
  }
  // fn(state, prev, keys); keys: only when one of these top-level keys changed. Answers the unsubscribe.
  function subscribe(fn, keys = null) {
    if (typeof fn !== 'function') return () => {};
    const f = (...a) => fn(...a);
    f.keys = keys;
    subs.add(f);
    return () => subs.delete(f);
  }
  function outfit(who) { return state.outfits[who_(who)]; }
  function changed(who, label) {
    const h = hist[who];
    bus?.emit('outfit:change', {who, outfit: state.outfits[who], label, canUndo: h.undo.length > 0, canRedo: h.redo.length > 0});
    persist();
  }
  function put(who, next) {
    const prev = state;
    state = {...state, outfits: {...state.outfits, [who]: next}};
    notify(['outfits'], prev);
  }
  // one undo step: the character's outfit becomes next (label: what the step did, in English, for the history list)
  function commit(next, {label = '', who} = {}) {
    const w = who_(who ?? next?.who);
    if (!next || typeof next !== 'object' || !Array.isArray(next.pieces)) throw new TypeError('commit needs an Outfit');
    const cur = state.outfits[w];
    if (JSON.stringify(cur) === JSON.stringify(next)) return false;
    const h = hist[w];
    h.undo.push({outfit: clone(cur), label});
    if (h.undo.length > HISTORY_MAX) h.undo.shift();
    h.redo.length = 0;
    put(w, {...clone(next), who: w});
    changed(w, label);
    return true;
  }
  function step(who, from, to) {
    const w = who_(who), h = hist[w];
    if (!h[from].length) return false;
    const x = h[from].pop();
    h[to].push({outfit: clone(state.outfits[w]), label: x.label});
    put(w, x.outfit);
    changed(w, x.label);
    return true;
  }
  const undo = who => step(who, 'undo', 'redo');
  const redo = who => step(who, 'redo', 'undo');
  const canUndo = who => hist[who_(who)].undo.length > 0;
  const canRedo = who => hist[who_(who)].redo.length > 0;
  const history = who => { const h = hist[who_(who)]; return {undo: h.undo.map(x => x.label), redo: h.redo.map(x => x.label)}; };
  // the starting draft of a character who has none yet (what the save shows them wearing): no undo step, and only while
  // the draft is empty and has no history, so it never replaces work. Answers whether it was used.
  function seed(who, next) {
    const w = who_(who ?? next?.who);
    if (!next || !Array.isArray(next.pieces) || state.outfits[w].pieces.length || hist[w].undo.length || hist[w].redo.length) return false;
    put(w, {...emptyOutfit(w), ...clone(next), who: w});
    changed(w, '');
    return true;
  }
  // start over for a character (another save, say): an empty draft and no history
  function reset(who) {
    for (const w of who ? [who_(who)] : WHO) { hist[w] = {undo: [], redo: []}; put(w, emptyOutfit(w)); changed(w, ''); }
  }
  const key = () => DRAFT_KEY + (state.file || 'demo');
  function persist() {
    if (!storage) return false;
    try { storage.setItem(key(), JSON.stringify({v: 1, outfits: state.outfits, hist})); return true; } catch { return false; }
  }
  // the session's draft of this save, when there is one (answers whether one was read)
  function restore() {
    if (!storage) return false;
    let x = null;
    try { x = JSON.parse(storage.getItem(key()) || 'null'); } catch { x = null; }
    if (!x || x.v !== 1 || typeof x.outfits !== 'object') return false;
    const prev = state, outfits = {...state.outfits};
    for (const w of WHO) {
      const o = x.outfits[w];
      if (o && Array.isArray(o.pieces)) outfits[w] = {...emptyOutfit(w), ...o, who: w};
      const h = x.hist?.[w];
      if (h && Array.isArray(h.undo) && Array.isArray(h.redo)) hist[w] = {undo: h.undo.slice(-HISTORY_MAX), redo: h.redo.slice(-HISTORY_MAX)};
    }
    state = {...state, outfits};
    notify(['outfits'], prev);
    return true;
  }
  // a lane's own slice (created on first use); a plain object the lane may change in place
  function ext(lane) { return (state.ext[lane] ||= {}); }
  function dispose() { subs.clear(); }
  return {get, set, subscribe, outfit, commit, seed, undo, redo, canUndo, canRedo, history, reset, persist, restore, ext, dispose};
}
