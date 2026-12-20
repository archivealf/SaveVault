// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's Browse panel (lane D; ui/wardrobe/CONTRACT.md, "browse.js"): search (ui/garmentsearch.js, in the
// page's language and English), category chips with counts, facets, a virtualised grid or dense list (fewer than 60
// tiles in the DOM), one tile per model with its colours as swatches, tile states, roving keyboard focus, and hover or
// long-press previews. It reads data.query() and data.item(), keeps its choices in the store's 'browse' slice, and tells
// the bus item:try, item:preview, item:preview-end and item:fav. It never changes the outfit itself.
//
// How it draws: one query per change of the browse choices (data.query with no limit answers every id, which is cheap),
// then only the rows in view (plus one above and below) are in the DOM, as absolutely placed rows inside a spacer as
// tall as the whole list. Scrolling swaps rows in and out on the next frame; a change of state (worn, favourite, check)
// redraws the rows in view only. The grid is an ARIA grid (rows, cells) with one tab stop: the focused tile.
//
// While data.query does not filter yet (lane C's stub answers every id with no counts), localQuery() below does the
// same work over data.item(), so the panel behaves the same against the stub and the real catalogue.
//
// Whole looks (1.57.0; Discord: a search for "costume party" found only that costume's boots and gloves, so a new player
// took the costume for broken): a search that names one of the game's whole looks (looks.list('story'): story looks and
// the game's ready-made outfits, such as Costume Party) shows it above the pieces, with whose it is and "Wear this look"
// (looks.wear, one undo step through the builder; the other character's is put on that character). Found by name only
// (lookHits); the character's own looks first, the other character's added when they come (its catalogue is read once,
// the first time a search needs it).
//
// Favourites (1.58.0, Discord feature thread 1580873289234911302): the heart on a tile (or F, or a double tap) keeps
// that colour of the piece as a favourite of the character (looks.js stores it, ui/favpieces.js has the record). The
// Favourites chip beside Filters shows only them, in any category (one part of the body) or in Everything, the newest
// first, each in the colour it was favoured in; anywhere else a piece's tile shows its favourite colour unless another
// is worn or picked. The choice is the browse slice's `fav` (true or absent).
export const NAME = 'browse';
export const LANE = 'D';
// ms of hover before a preview starts. 1.60.0: 350 (was 120): a pointer passing over tiles on its way to another one
// no longer swaps pieces on the model ("it glitched when enabling and disabling pieces")
export const PREVIEW_DELAY = 350;
export const MAX_TILES = 60;                           // tile elements in the DOM at once
export const LONG_PRESS = 380;                         // ms a finger rests on a tile before it previews (a tap tries it on)
export const DOUBLE_TAP = 320;                         // ms between two taps that favourite a tile
export const SWATCHES = 5;                             // colour dots under a tile before "+n"

// the camera preset each category frames (the same as viewer.AUTO_FRAME; tests/test_wardrobe3d_browse.py keeps them equal)
export const CAMERA_FOR = Object.freeze({shoes: 'feet', hats: 'face', glasses: 'face', jewellery: 'upper', tops: 'upper', bottoms: 'full', full: 'full', hair: 'face'});
// category -> the page's sprite icon
const CAT_ICON = {all: 'grid', tops: 'shirt', bottoms: 'pants', full: 'hanger', shoes: 'shoe', hats: 'hat', glasses: 'glasses',
  jewellery: 'gem', under: 'tag', hair: 'scissors', other: 'bag'};
// colour families (data.FACETS 'colour'): [key, English label, the dot's paint]
export const FAMILIES = Object.freeze([['black', 'Black', '#16151c'], ['white', 'White', '#f4f2ee'], ['grey', 'Grey', '#8d8a96'],
  ['red', 'Red', '#d23a3a'], ['orange', 'Orange', '#ec8a2f'], ['yellow', 'Yellow', '#efd03c'], ['green', 'Green', '#3fa65b'],
  ['blue', 'Blue', '#3f74d8'], ['purple', 'Purple', '#8a55d0'], ['pink', 'Pink', '#ec7fb4'], ['brown', 'Brown', '#7a5236'],
  ['beige', 'Beige', '#d9c4a0'], ['metal', 'Metallic', 'linear-gradient(135deg, #f5f1e6, #a5a2a9 45%, #f0e4b8 55%, #8a8590)'],
  ['multi', 'Patterned', 'conic-gradient(#d23a3a, #efd03c, #3fa65b, #3f74d8, #8a55d0, #d23a3a)']]);
// where a piece comes from (data.FACETS 'fits')
export const FITS = Object.freeze([['own', 'Wardrobe'], ['kit', 'Try-on kits'], ['npc', 'Worn by others'], ['story', 'Story pieces']]);
const FLAGS = [['owned', 'In this save'], ['hd', 'High detail'], ['isNew', 'New']];
export const SORT_LABELS = Object.freeze([['relevance', 'Best match'], ['name', 'Name'], ['colour', 'Colour'], ['recent', 'Newest']]);
// a worn piece's builder status -> [icon, words]; 'safe' and 'unknown' show nothing
const STATUS_MARK = {added: ['plus', 'Will be added'], experimental: ['sign-caution', 'Experimental'], refused: ['lock', 'Can’t be written']};
const HEX8 = /^[0-9a-f]{8}$/;
// tile width (3 columns on a phone); under it the name on up to two lines and the swatches (a 44 px colour button on touch)
const GRID = {min: 112, minNarrow: 92, gap: 12, text: 66, textTouch: 90};
const LIST = {row: 64, gap: 4};
const escHtml = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const icon = (name, cls = '') => `<svg class="icon${cls ? ' ' + cls : ''}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

// a colour's hue for sorting (greys after the colours, darkest first)
function hueOf(rgb) {
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(rgb || '');
  if (!m) return 999;
  const [r, g, b] = m.slice(1).map(h => parseInt(h, 16) / 255), mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
  if (d < 0.08) return 400 + (1 - mx) * 100;
  const h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
}

// The query over Items in memory, with the shape and meaning of data.query (CONTRACT.md): {who, cat, sub, q, facets,
// sort, offset, limit} -> {ids, total, counts: {cat, sub, colour, fits, owned, hd, isNew}}. One id per model (the first
// colour that passes the filters), or one per colour when facets.colour picks a colour. Counts count tiles, each facet
// with every other filter applied. opts: {search (window.SGSearch), texts(item) -> [texts searched], collator, only (a
// Set of the ids to keep: the Favourites chip; a model's tile is then its lowest-ranked kept colour), rank (a Map id ->
// order, lower first: the favourites' newest first, for 'relevance' without a search)}.
// Pure: Node runs it in the tests, and the fixture catalogue there uses it as a stand-in for lane C's data.
export function localQuery(items, p = {}, opts = {}) {
  const f = p.facets || {}, cat = p.cat || 'all', sub = p.sub || 'all', q = String(p.q || '').trim();
  const many = (k, v) => !Array.isArray(f[k]) || !f[k].length || f[k].includes(v);
  const has = (k, it) => (k === 'hd' ? !!it.m3d?.hd : k === 'owned' ? it.owned === true : !!it[k]);
  const flag = (k, it) => !f[k] || has(k, it);
  const famOn = Array.isArray(f.colour) && f.colour.length > 0;
  let score = null;
  if (q && opts.search?.compile) {
    const m = opts.search.compile(q, {partial: true});
    score = new Map();
    for (const it of items) {
      const hay = it._hay || (it._hay = opts.search.prep((opts.texts ? opts.texts(it) : [it.name, it.colour?.name]).filter(Boolean)));
      const s = m.words.length ? m.test(hay) : 1;
      if (s) score.set(it.id, s);
    }
  }
  const fam = it => it.colour?.family || null;
  // which filters an item fails, as bits, each filter checked once: a facet's count wants every other bit clear
  const Q = 1, CAT = 2, SUB = 4, COL = 8, FITS = 16, OWN = 32, HD = 64, NEW = 128, FAV = 256;
  const only = opts.only instanceof Set ? opts.only : null, rank = opts.rank instanceof Map ? opts.rank : null;
  const rk = it => (rank && rank.has(it.id) ? rank.get(it.id) : Infinity);
  const BIT = {colour: COL, fits: FITS, owned: OWN, hd: HD, isNew: NEW};
  const fails = it => (score && !score.has(it.id) ? Q : 0) | (cat !== 'all' && it.cat !== cat ? CAT : 0)
    | (sub !== 'all' && it.sub !== sub ? SUB : 0) | (many('colour', fam(it)) ? 0 : COL) | (many('fits', it.fits) ? 0 : FITS)
    | (flag('owned', it) ? 0 : OWN) | (flag('hd', it) ? 0 : HD) | (flag('isNew', it) ? 0 : NEW) | (only && !only.has(it.id) ? FAV : 0);
  const tileKey = it => (famOn ? it.id : (it.model || it.id));
  const counts = {cat: {}, sub: {}, colour: {}, fits: {}, owned: {}, hd: {}, isNew: {}};
  const seen = {cat: new Map(), sub: new Map(), colour: new Map(), fits: new Map(), owned: new Map(), hd: new Map(), isNew: new Map()};
  // one count per tile (per colour for the colour facet)
  const bump = (k, v, it) => {
    let s = seen[k].get(v);
    if (!s) seen[k].set(v, s = new Set());
    const key = k === 'colour' ? it.id : tileKey(it);
    if (s.has(key)) return;
    s.add(key);
    counts[k][v] = (counts[k][v] || 0) + 1;
  };
  const tiles = new Map();
  for (const it of items) {
    const m = fails(it);
    if (!(m & ~(CAT | SUB))) bump('cat', it.cat, it);
    if (!(m & ~SUB)) bump('sub', it.sub || '', it);
    if (!(m & ~COL) && fam(it)) bump('colour', fam(it), it);
    if (!(m & ~FITS)) bump('fits', it.fits, it);
    for (const k of ['owned', 'hd', 'isNew']) if (!(m & ~BIT[k]) && has(k, it)) bump(k, 'true', it);
    if (!m) {
      const k = tileKey(it), was = tiles.get(k);
      if (!was || (score && score.get(it.id) > score.get(was.id)) || (!score && rk(it) < rk(was))) tiles.set(k, it);
    }
  }
  let list = [...tiles.values()];
  const order = new Map(items.map((it, i) => [it.id, i]));
  const coll = opts.collator || {compare: (a, b) => (a < b ? -1 : a > b ? 1 : 0)};
  const byName = (a, b) => coll.compare(a.name || '', b.name || '') || order.get(a.id) - order.get(b.id);
  const sort = p.sort || 'relevance';
  if (sort === 'name') list.sort(byName);
  else if (sort === 'colour') list.sort((a, b) => hueOf(a.colour?.rgb) - hueOf(b.colour?.rgb) || byName(a, b));
  else if (sort === 'recent') list.sort((a, b) => (!!b.isNew - !!a.isNew) || order.get(a.id) - order.get(b.id));
  else if (score) list.sort((a, b) => score.get(b.id) - score.get(a.id) || rk(a) - rk(b) || order.get(a.id) - order.get(b.id));
  else if (rank) list.sort((a, b) => rk(a) - rk(b) || order.get(a.id) - order.get(b.id));
  const total = list.length, off = Math.max(0, p.offset | 0), lim = p.limit == null ? Infinity : p.limit;
  return {ids: list.slice(off, off + lim).map(it => it.id), total, counts};
}

// What fits in view: {cols, tileW, rowH, rows (total), first, last (rows to draw, inclusive), height}. Never more than
// MAX_TILES tiles: the overscan shrinks first, then the rows drawn.
export function layout({width = 360, height = 600, scrollTop = 0, count = 0, view = 'grid', text = GRID.text} = {}) {
  const w = Math.max(160, width);
  let cols = 1, tileW = w, rowH = LIST.row + LIST.gap;
  if (view !== 'list') {
    const min = w < 360 ? GRID.minNarrow : GRID.min;
    cols = Math.max(2, Math.floor((w + GRID.gap) / (min + GRID.gap)));
    // a very wide panel gets bigger tiles rather than more of them than MAX_TILES can fill the view with
    for (;;) {
      tileW = Math.floor((w - GRID.gap * (cols - 1)) / cols);
      rowH = tileW + text + GRID.gap;
      if (cols <= 2 || cols * (Math.ceil(Math.max(1, height) / rowH) + 1) <= MAX_TILES) break;
      cols--;
    }
  }
  const rows = Math.ceil(count / cols), maxRows = Math.max(1, Math.floor(MAX_TILES / cols));
  const inView = Math.ceil(Math.max(1, height) / rowH) + 1;
  let first = Math.max(0, Math.floor(scrollTop / rowH));
  let n = Math.min(maxRows, inView);
  const spare = maxRows - n;                         // overscan: one row above and below when they fit
  if (spare > 0 && first > 0) { first--; n++; }
  if (spare > 1) n++;
  const last = Math.max(-1, Math.min(rows - 1, first + n - 1));
  return {cols, tileW, rowH, rows, first: Math.min(first, Math.max(0, rows - 1)), last, height: rows * rowH};
}

// a tile's state marks: [{key, icon, words}] in reading order (worn first); words are English, the page translates them
export function marks(it, {worn = false, status = 'unknown', fav = false} = {}) {
  const out = [];
  if (worn) out.push({key: 'worn', icon: 'check', words: 'Wearing'});
  const st = worn ? STATUS_MARK[status] : null;
  if (st && status !== 'experimental') out.push({key: status, icon: st[0], words: st[1]});
  if (it?.fits === 'kit' || (worn && status === 'experimental')) out.push({key: 'experimental', icon: 'sign-caution', words: 'Experimental'});
  if (it && !it.m3d) out.push({key: 'no3d', icon: 'eyeoff', words: 'No 3D model'});
  if (it?.owned) out.push({key: 'owned', icon: 'hanger', words: 'In this save'});
  if (it?.isNew) out.push({key: 'new', icon: 'sparkles', words: 'New'});
  if (fav) out.push({key: 'fav', icon: 'heart', words: 'Favourite'});
  return out;
}

// The whole looks a search names, best first (the whole phrase in the name, then the character being dressed, then the
// score): looks [Look], q the search, opts {search (window.SGSearch), who, tr (the page's translation, for names that
// aren't the game's own text)}. A look without a name or pieces is never found; a query under 3 letters finds none.
// A story look without a mission is named after its pieces ("Story look 41: Sports bodysuit, Motocross Boots", the split
// manifest's titles): that is no name, so a search for "boots" doesn't list it. Pure: Node runs it in the tests
export const LOOKS_SHOWN = 3;
const DESCRIBED = /^(story look|chapter \d+ look) \d+:/i;
export function lookHits(looks, q, {search = null, who = 'lucia', tr = s => s} = {}) {
  const S = search, text = String(q || '').trim();
  if (!S?.compile || !text || S.fold(text).replace(/ /g, '').length < 3) return [];
  const m = S.compile(text);
  if (!m.words.length) return [];
  const phrase = ` ${m.words.join(' ')} `, out = [], seen = new Set();
  for (const l of Array.isArray(looks) ? looks : []) {
    if (!l || !l.name || DESCRIBED.test(l.name) || !l.outfit?.pieces?.length || seen.has(`${l.who}|${l.id}`)) continue;
    seen.add(`${l.who}|${l.id}`);
    const names = l.game ? [l.name] : [l.name, tr(l.name)];
    const sc = m.test(names);
    if (sc) out.push({l, sc, phrase: names.some(x => ` ${S.fold(x)} `.includes(phrase))});
  }
  out.sort((a, b) => b.phrase - a.phrase || (b.l.who === who) - (a.l.who === who) || b.sc - a.sc || String(a.l.name).localeCompare(String(b.l.name)));
  return out.map(x => x.l);
}

export function create(ctx = {}) {
  const bus = ctx.bus, store = ctx.store, host = ctx.host || {};
  const esc = typeof ctx.esc === 'function' ? ctx.esc : escHtml;
  const touch = () => typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches;
  const tr = (s, ...a) => (typeof ctx.t === 'function' ? ctx.t(s, ...a) : String(s).replace(/\{(\d+)\}/g, (m, i) => a[i] ?? m));
  const offs = [];
  let el = null, box = null, scroller = null, space = null, ro = null;
  let res = {ids: [], total: 0, counts: {}}, lay = null, base = null, local = null;
  let localB = {cat: 'all', sub: 'all', q: '', facets: {}, sort: 'relevance', view: 'grid'};
  const rows = new Map();                      // row index -> element
  const chosen = new Map();                    // model -> the colour id the tile shows (a swatch picked or hovered)
  const favs = new Map();                      // id -> on, until looks.isFavourite agrees
  let focusIdx = 0, previewId = null, hoverTimer = 0, press = null, lastTap = {id: '', t: 0}, raf = 0, qTimer = 0;
  let composing = false, filtersOpen = false, revealId = null, autoFrom = null, typed = false, framing = false, hoverId = null;
  let redrawing = false;
  let meta = null;                             // {who, cat: {id: label}, sub: {id: label}} from data.categories()
  // 1.65.0 (npcclothesui): the source toggle at the top of Browse. 'wardrobe' is this panel; 'other' hands the panel
  // over to NPC clothes (browse-other.js, this lane's private file): the full 3D manifest catalogue (every
  // garment, NPC-only pieces included), with the slot filters and the add-any-hash control.
  let srcMode = 'wardrobe', other = null, otherPending = null;

  const who = () => store?.get().who || host.who?.() || 'lucia';
  const B = () => ({...localB, ...(store?.get().browse || {})});
  const data = () => ctx.data;
  const item = id => { try { return data()?.item(id, who()) || null; } catch { return null; } };
  const experimental = () => { try { return !!host.experimental?.(); } catch { return false; } };
  const lang = () => { try { return host.lang?.() || 'en'; } catch { return 'en'; } };
  const search = () => (typeof window !== 'undefined' ? window.SGSearch : globalThis.SGSearch) || null;
  const tile = i => res.ids[i];
  const emit = (n, d) => bus?.emit(n, d);

  // ---- the query ---------------------------------------------------------------------------------------------------
  // the facets as data.query takes them; try-on kits only with the Wardrobe's Experimental options on
  function facets() {
    const f = {...(B().facets || {})};
    if (!experimental()) f.fits = (Array.isArray(f.fits) && f.fits.length ? f.fits : FITS.map(x => x[0])).filter(k => k !== 'kit');
    return f;
  }
  const capable = r => !!(r && r.counts && r.counts.cat && Object.keys(r.counts.cat).length);
  // the category and kind labels (English) of the character, from data.categories()
  function labels() {
    const w = who();
    if (meta?.who === w) return meta;
    meta = {who: w, cats: [], cat: {}, sub: {}};
    try { meta.cats = data()?.categories(w) || []; } catch { meta.cats = []; }
    for (const c of meta.cats) { meta.cat[c.id] = c.label; for (const s of c.subs || []) meta.sub[s.id] = s.label; }
    return meta;
  }
  // every Item of the character (the local query's input), read once per load
  function localItems(w) {
    if (local?.who === w) return local.items;
    let ids = [];
    try { ids = data()?.query({who: w, cat: 'all', sub: 'all', q: '', facets: {}, offset: 0, limit: Infinity})?.ids || []; } catch { ids = []; }
    local = {who: w, items: ids.map(id => data().item(id, w)).filter(Boolean)};
    return local.items;
  }
  // what a search looks in: the name, the colour, the category, kind and colour family (in English and the page's
  // language), the id
  const FAM = Object.fromEntries(FAMILIES.map(f => [f[0], f[1]]));
  function texts(it) {
    const L = labels(), c = L.cat[it.cat], s = L.sub[it.sub], f = FAM[it.colour?.family];
    return [it.name, it.colour?.name, c, c && tr(c), s, s && tr(s), f, f && tr(f), it.id];
  }
  function ask(params) {
    let r = null;
    try { r = data()?.query(params) || null; } catch (e) { emit('error', {module: 'browse', code: 'query', detail: String(e?.message || e)}); }
    if (capable(r)) return r;
    const items = localItems(params.who);
    warm(items);
    const coll = typeof Intl !== 'undefined' ? new Intl.Collator(lang(), {sensitivity: 'base', numeric: true}) : null;
    return localQuery(items, params, {search: search(), texts, collator: coll});
  }
  // the search's word index of each Item, built a slice at a time after a load, so the first letter typed is quick
  let warming = 0;
  function warm(items) {
    const S = search();
    if (!S?.prep || warming || typeof setTimeout === 'undefined') return;
    let i = 0;
    const step = () => {
      const end = Math.min(items.length, i + 200);
      for (; i < end; i++) { const it = items[i]; if (!it._hay) it._hay = S.prep(texts(it).filter(Boolean)); }
      warming = i < items.length && local?.items === items ? setTimeout(step, 0) : 0;
    };
    warming = setTimeout(step, 0);
  }
  function query() {
    const b = B(), w = who();
    if (data()?.ready && !data().ready(w)) { res = {ids: [], total: 0, counts: {}, loading: true}; return; }
    const bkey = `${w}|${facets().fits || ''}`;
    if (base?.key !== bkey) base = {key: bkey, ...ask({who: w, cat: 'all', sub: 'all', q: '', facets: {fits: facets().fits}, sort: 'relevance', offset: 0, limit: 0})};
    const params = {who: w, cat: b.cat, sub: b.sub, q: b.q, facets: facets(), sort: b.sort, offset: 0, limit: Infinity};
    if (b.fav) {
      // only the favourites: data.query knows nothing of them, so the same query runs here over the character's Items
      const ids = favIds(), coll = typeof Intl !== 'undefined' ? new Intl.Collator(lang(), {sensitivity: 'base', numeric: true}) : null;
      res = localQuery(localItems(w), params, {search: search(), texts, collator: coll, only: new Set(ids), rank: new Map(ids.map((id, i) => [id, i]))});
    } else res = ask(params);
    // a search just typed that finds nothing in the open category goes to Everything (as the Outfit editor's picker)
    if (typed && b.q && b.cat !== 'all' && !res.total && Object.values(res.counts?.cat || {}).some(n => n > 0)) {
      typed = false;
      setB({cat: 'all', sub: 'all'});
      return;
    }
    typed = false;
    if (focusIdx >= res.ids.length) focusIdx = Math.max(0, res.ids.length - 1);
  }

  // ---- state --------------------------------------------------------------------------------------------------------
  function setB(patch) {
    const next = {...B(), ...patch};
    if (store) store.set({browse: next});
    else { localB = next; apply(); }
  }
  // the browse choices changed (here or elsewhere): ask again and draw
  function apply() {
    query();
    drawHead();
    draw(true);
    findLooks();
  }

  // ---- whole looks a search names ----------------------------------------------------------------------------------
  const storyCache = {};                       // who -> Promise<[Look]>, until the page draws again (refresh)
  let lookKey = '', lookRun = 0, lookList = [];
  function storyOf(w) {
    return (storyCache[w] ||= Promise.resolve().then(() => ctx.looks?.list?.('story', w)).then(l => (Array.isArray(l) ? l : []), () => []));
  }
  async function findLooks(force = false) {
    const q = String(B().q || '').trim(), w = who(), other = w === 'jason' ? 'lucia' : 'jason';
    const key = `${w}|${q}`;
    if (key === lookKey && !force) return;
    lookKey = key;
    const run = ++lookRun;
    if (!q || typeof ctx.looks?.list !== 'function' || !search()) { lookList = []; drawLooks(); return; }
    const mine = await storyOf(w);
    if (run !== lookRun) return;
    lookList = lookHits(mine, q, {search: search(), who: w, tr});
    drawLooks();
    const theirs = await storyOf(other);
    if (run !== lookRun) return;
    lookList = lookHits([...mine, ...theirs], q, {search: search(), who: w, tr});
    drawLooks();
  }
  function lookPic(l) {
    if (l.thumb?.url && /^(blob:|data:image\/|https:\/\/|\/(?!\/))/i.test(l.thumb.url)) return `<span class="wdx-tile-pic"><img src="${esc(l.thumb.url)}" alt="" loading="lazy" decoding="async" draggable="false"></span>`;
    for (const p of l.outfit.pieces) {
      let it = null;
      try { it = data()?.item(p.id, l.who) || null; } catch { it = null; }
      if (it?.thumb || (it && data()?.thumb?.(p.id, l.who))) return picHtml(it, p.id, l.who);
    }
    return `<span class="wdx-tile-pic wdx-is-icon">${icon('hanger', 'wdx-tile-ic')}</span>`;
  }
  let lookDrawn = null;
  function drawLooks() {
    const sec = box?.querySelector('[data-wdx-br-looks]');
    if (!sec) return;
    const shown = lookList.slice(0, LOOKS_SHOWN), more = lookList.length - shown.length;
    const drawn = `${shown.map(l => `${l.who}|${l.id}|${l.thumb?.url || ''}`).join(',')}|${more}`;
    if (drawn === lookDrawn) return;                  // the same looks: a focused button stays (the page draws often)
    lookDrawn = drawn;
    sec.hidden = !shown.length;
    if (!shown.length) { sec.innerHTML = ''; return; }
    const n = l => l.outfit.pieces.length;
    sec.innerHTML = `<p class="wdx-br-looks-h" id="wdx-br-looks-h">${icon('hanger')}<span>Whole outfits</span></p>
      <ul class="wdx-br-looks-list" aria-labelledby="wdx-br-looks-h">${shown.map((l, i) => `<li><button type="button" class="wdx-br-look" data-wdx-br-look="${i}" title="Wear this look">
        ${lookPic(l)}<span class="wdx-br-look-txt"><span class="wdx-br-look-name"${l.game ? ' data-no-i18n' : ''}>${esc(l.name)}</span>
        <span class="wdx-br-look-meta"><span class="wdx-br-look-who wdx-is-${l.who}">${esc(l.who === 'jason' ? 'For Jason' : 'For Lucia')}</span><span>${esc(n(l) === 1 ? '1 piece' : `${n(l)} pieces`)}</span></span></span>
        <span class="wdx-br-look-go">${icon('hanger')}<span>Wear this look</span></span></button></li>`).join('')}</ul>
      ${more > 0 ? `<p class="wdx-br-looks-more">${esc(more === 1 ? '1 more whole outfit matches.' : `${more} more whole outfits match.`)}</p>` : ''}`;
  }
  // "Wear this look": the look's own character first (the other one's look dresses that character), then looks.wear
  async function wearLook(i) {
    const l = lookList[i];
    if (!l || typeof ctx.looks?.wear !== 'function') return;
    endPreview();
    if (l.who !== who() && typeof ctx.setWho === 'function') await ctx.setWho(l.who);
    ctx.looks.wear(l);
  }
  const worn = () => new Set((store?.outfit(who())?.pieces || []).map(p => p.id));
  function isFav(id) {
    if (favs.has(id)) {
      let agreed = null;
      try { agreed = ctx.looks?.isFavourite?.('item', id, who()); } catch { agreed = null; }
      if (agreed === favs.get(id)) favs.delete(id);
      else return favs.get(id);
    }
    const f = favRead();
    if (f.api) return f.set.has(id);
    try { return !!ctx.looks?.isFavourite?.('item', id, who()); } catch { return false; }
  }
  // the character's favourite pieces, newest first (garment ids: each the colour it was favoured in), read once per
  // change (favChanged forgets them), not once per tile
  let favMemo = null;
  function favRead() {
    const w = who();
    if (favMemo?.who === w) return favMemo;
    let ids = null;
    try { ids = ctx.looks?.favourites?.('item', w); } catch { ids = null; }
    ids = Array.isArray(ids) ? ids.filter(id => HEX8.test(id)) : [];
    return (favMemo = {who: w, ids, set: new Set(ids), api: typeof ctx.looks?.favourites === 'function'});
  }
  const favIds = () => favRead().ids;
  // a model's favourite colour, the newest (null when none is)
  function favColour(it) {
    const cs = new Set(it?.colours || []);
    return cs.size ? favIds().find(id => cs.has(id)) || null : null;
  }
  const status = id => { try { return ctx.builder?.status?.(id, who()) || 'unknown'; } catch { return 'unknown'; } };
  // the colour a tile shows: the one picked on it, else a worn one, else (1.58.0) the favourite one (in Favourites the
  // tile's own), else the query's
  function shown(id) {
    const it = item(id);
    if (!it) return id;
    const k = it.model || id, c = chosen.get(k);
    if (c && (it.colours || []).includes(c)) return c;
    const w = worn(), on = (it.colours || []).find(x => w.has(x));
    if (on) return on;
    if (B().fav) return id;
    return favColour(it) || id;
  }

  // ---- drawing ------------------------------------------------------------------------------------------------------
  const n = v => String(v | 0);
  function chip({attr, val, label, count, on, ic = '', dim = false, title = '', off = false}) {
    return `<button type="button" class="wdx-br-chip${on ? ' wdx-is-on' : ''}${dim ? ' wdx-is-dim' : ''}" ${attr}="${esc(val)}" aria-pressed="${on}"${off ? ' disabled' : ''}${title ? ` title="${esc(title)}"` : ''}>${ic}<span>${esc(label)}</span>${count == null ? '' : `<span class="wdx-br-n">${n(count)}</span>`}</button>`;
  }
  function catsHtml() {
    const b = B(), w = who();
    void w;
    const cats = labels().cats;
    const have = base?.counts?.cat || {}, now = res.counts?.cat || {};
    // Everything: the list's own count while it is open (a model in two categories is one piece), else the categories' sum
    const all = b.cat === 'all' && !res.loading ? res.total : Object.values(now).reduce((a, v) => a + v, 0);
    const list = cats.filter(c => (have[c.id] || 0) > 0 || b.cat === c.id);
    const out = [chip({attr: 'data-wdx-cat', val: 'all', label: 'Everything', count: all, on: b.cat === 'all', ic: icon(CAT_ICON.all)})];
    for (const c of list) out.push(chip({attr: 'data-wdx-cat', val: c.id, label: c.label, count: now[c.id] || 0, on: b.cat === c.id, ic: icon(CAT_ICON[c.id] || 'tag'), dim: !now[c.id]}));
    return out.join('');
  }
  function subsHtml() {
    const b = B();
    if (b.cat === 'all') return '';
    let subs = labels().cats.find(c => c.id === b.cat)?.subs || [];
    const now = res.counts?.sub || {};
    if (!subs.length) subs = Object.keys(now).map(id => ({id, label: id}));
    subs = subs.filter(s => (now[s.id] || 0) > 0 || s.id === b.sub);
    if (subs.length < 2 && b.sub === 'all') return '';
    const out = [chip({attr: 'data-wdx-sub', val: 'all', label: 'All', on: b.sub === 'all'})];
    for (const s of subs) out.push(chip({attr: 'data-wdx-sub', val: s.id, label: s.label, count: now[s.id] || 0, on: b.sub === s.id}));
    return out.join('');
  }
  function activeCount() {
    const f = B().facets || {};
    return (f.colour?.length || 0) + (f.fits?.length || 0) + ['owned', 'hd', 'isNew'].filter(k => f[k]).length;
  }
  function filtersHtml() {
    const f = B().facets || {}, c = res.counts || {}, exp = experimental();
    const fam = FAMILIES.map(([k, label, paint]) => {
      const on = !!f.colour?.includes(k), cnt = c.colour?.[k] || 0;
      return `<button type="button" class="wdx-br-fam${on ? ' wdx-is-on' : ''}${cnt ? '' : ' wdx-is-dim'}" data-wdx-fam="${k}" aria-pressed="${on}" title="${esc(label)}"><span class="wdx-br-dot" style="--wdx-paint: ${paint}"></span><span class="vh">${esc(label)}</span><span class="wdx-br-n">${n(cnt)}</span></button>`;
    }).join('');
    const fits = FITS.map(([k, label]) => {
      const off = k === 'kit' && !exp;
      return chip({attr: 'data-wdx-fits', val: k, label, count: c.fits?.[k] || 0, on: !off && !!f.fits?.includes(k), dim: off || !c.fits?.[k], off,
        ic: k === 'kit' ? icon('sign-caution') : '', title: off ? 'Turn on Experimental options in the Wardrobe to try these on.' : ''});
    }).join('');
    const flags = FLAGS.map(([k, label]) => chip({attr: 'data-wdx-flag', val: k, label, count: c[k]?.true || 0, on: !!f[k],
      ic: icon(k === 'owned' ? 'hanger' : k === 'hd' ? 'zoom' : 'sparkles'), dim: !c[k]?.true})).join('');
    return `<div class="wdx-br-fset" role="group" aria-label="Colour"><p class="wdx-br-legend">Colour</p><div class="wdx-br-fams">${fam}</div></div>
      <div class="wdx-br-fset" role="group" aria-label="Where it comes from"><p class="wdx-br-legend">Where it comes from</p><div class="wdx-br-wrap">${fits}</div></div>
      <div class="wdx-br-fset" role="group" aria-label="Show only"><p class="wdx-br-legend">Show only</p><div class="wdx-br-wrap">${flags}</div></div>
      <div class="wdx-br-fend"><button type="button" class="btn small quiet" data-wdx-clear${activeCount() ? '' : ' disabled'}>Clear filters</button><button type="button" class="btn small" data-wdx-fdone>Done</button></div>`;
  }
  function countText() {
    if (res.loading) return 'Loading the wardrobe…';
    return res.total === 1 ? '1 piece' : `${res.total} pieces`;
  }
  function drawHead() {
    if (!box) return;
    const b = B();
    const q = box.querySelector('[data-wdx-q]');
    if (q && document.activeElement !== q && q.value !== b.q) q.value = b.q || '';
    box.querySelector('[data-wdx-qclear]').hidden = !b.q;
    const catsEl = box.querySelector('[data-wdx-cats]');
    // a category or kind button that has focus keeps it through the redraw (the buttons are drawn again)
    const fc = typeof document !== 'undefined' ? document.activeElement?.closest?.('[data-wdx-cat], [data-wdx-sub]') : null;
    const keep = fc && box.contains(fc) ? (fc.dataset.wdxCat != null ? `[data-wdx-cat="${fc.dataset.wdxCat}"]` : `[data-wdx-sub="${fc.dataset.wdxSub}"]`) : '';
    // every category on view at once (they wrap; 1.57.0, wardrobeux: a row that scrolled sideways hid most of them)
    catsEl.innerHTML = catsHtml();
    const subs = box.querySelector('[data-wdx-subs]'), sh = subsHtml();
    subs.innerHTML = sh;
    subs.hidden = !sh;
    if (keep && /^\[data-wdx-(cat|sub)="[a-z0-9_-]+"\]$/i.test(keep)) (box.querySelector(keep) || box.querySelector(`[data-wdx-cat="${b.cat}"]`))?.focus({preventScroll: true});
    const k = activeCount(), fb = box.querySelector('[data-wdx-filters-b]');
    fb.setAttribute('aria-expanded', String(filtersOpen));
    fb.classList.toggle('wdx-is-active', k > 0);
    fb.querySelector('[data-wdx-fcount]').textContent = k ? n(k) : '';
    const fp = box.querySelector('[data-wdx-filters]');
    fp.hidden = !filtersOpen;
    if (filtersOpen) fp.innerHTML = filtersHtml();
    box.querySelector('[data-wdx-count]').textContent = countText();
    const fv = box.querySelector('[data-wdx-favonly]'), nf = favIds().length;
    fv.setAttribute('aria-pressed', String(!!b.fav));
    fv.classList.toggle('wdx-is-on', !!b.fav);
    fv.querySelector('[data-wdx-favn]').textContent = nf ? n(nf) : '';
    const sel = box.querySelector('[data-wdx-sort]');
    sel.setAttribute('aria-label', tr('Sort'));            // the page's translator leaves a <select> alone
    sel.innerHTML = SORT_LABELS.map(([v, l]) => `<option value="${v}"${b.sort === v ? ' selected' : ''}>${esc(tr(l))}</option>`).join('');
    for (const v of box.querySelectorAll('[data-wdx-view]')) v.setAttribute('aria-pressed', String(v.dataset.wdxView === (b.view || 'grid')));
    scroller.dataset.wdxLayout = b.view === 'list' ? 'list' : 'grid';
  }

  function picHtml(it, id, w, full = '') {
    let th = null;
    try { th = data()?.thumb(id, w) || null; } catch { th = null; }
    const tint = (it.colour?.rgb ? ` style="--wdx-tint: ${esc(it.colour.rgb)}"` : '') + (full ? ` title="${esc(full)}" data-no-i18n` : '');
    if (th?.url) return `<span class="wdx-tile-pic"${tint}><img src="${esc(th.url)}" alt="" loading="lazy" decoding="async" draggable="false" width="256" height="256"></span>`;
    if (th?.sheet) {
      const k = 100 / Math.max(1, th.w), sw = th.sw, sh = th.sh;
      const size = sw && sh ? `background-size: ${sw * k}% ${sh * (100 / Math.max(1, th.h))}%;` : '';
      const pos = sw && sh ? `background-position: ${sw > th.w ? (th.x / (sw - th.w)) * 100 : 0}% ${sh > th.h ? (th.y / (sh - th.h)) * 100 : 0}%;` : '';
      return `<span class="wdx-tile-pic"${tint}><span class="wdx-tile-cell" data-wdx-cell="${esc(JSON.stringify(th))}" style="background-image: url(&quot;${esc(th.sheet)}&quot;); ${size}${pos}"></span></span>`;
    }
    return `<span class="wdx-tile-pic wdx-is-icon"${tint}>${icon(CAT_ICON[it.cat] || 'hanger', 'wdx-tile-ic')}</span>`;
  }
  function swatchesHtml(it, cur, w) {
    const cs = it.colours || [];
    if (cs.length < 2) return '';
    const wn = worn();
    // a touch screen: the dots are one button (44 px high) that puts on the next colour, as ] does on a keyboard
    if (touch()) {
      const k = cs.indexOf(cur), nx = cs[(k + 1) % cs.length], nm = (item(nx) || it).colour?.name || '';
      return `<button type="button" class="wdx-sw wdx-sw-next" tabindex="-1" data-wdx-sw-next="${nx}" aria-label="${esc(tr('Next colour'))}${nm ? esc(`: ${nm}`) : ''}" data-no-i18n>${cs.slice(0, SWATCHES).map(c => {
        const rgb = (item(c) || it).colour?.rgb || '';
        return `<span class="wdx-sw-b${c === cur ? ' wdx-is-on' : ''}${wn.has(c) ? ' wdx-is-worn' : ''}" aria-hidden="true"${rgb ? ` style="--wdx-c: ${esc(rgb)}"` : ''}></span>`;
      }).join('')}${cs.length > SWATCHES ? `<span class="wdx-sw-more" aria-hidden="true">+${cs.length - SWATCHES}</span>` : ''}</button>`;
    }
    let list = cs.slice(0, SWATCHES);
    if (!list.includes(cur)) list = [...list.slice(0, SWATCHES - 1), cur];
    const more = cs.length - list.length;
    return `<div class="wdx-sw" role="group" aria-label="Colours">${list.map(c => {
      const x = item(c) || it, rgb = x.colour?.rgb || '', name = x.colour?.name || x.name || c;
      return `<button type="button" class="wdx-sw-b${c === cur ? ' wdx-is-on' : ''}${wn.has(c) ? ' wdx-is-worn' : ''}" tabindex="-1" data-wdx-sw="${c}" aria-pressed="${c === cur}" aria-label="${esc(name)}" title="${esc(name)}" data-no-i18n${rgb ? ` style="--wdx-c: ${esc(rgb)}"` : ''}></button>`;
    }).join('')}${more > 0 ? `<span class="wdx-sw-more" aria-hidden="true">+${more}</span>` : ''}</div>`;
    // (the "+n" is decoration: every colour is reachable with [ and ] on the tile)
  }
  function tileHtml(i, col) {
    const qid = tile(i), it = item(qid), w = who();
    if (!it) return `<div role="gridcell" class="wdx-tile wdx-is-gone" aria-colindex="${col + 1}"></div>`;
    const id = shown(qid), x = item(id) || it, wn = worn();
    const isWorn = (it.colours || [qid]).some(c => wn.has(c)) || wn.has(id);
    const fav = isFav(id), st = isWorn ? status([...(it.colours || [])].find(c => wn.has(c)) || id) : 'unknown';
    const ms = marks(x, {worn: isWorn, status: st, fav});
    const cname = x.colour?.name || '';
    const pills = ms.filter(m => ['experimental', 'no3d', 'new'].includes(m.key));
    const corner = ms.filter(m => ['worn', 'added', 'refused'].includes(m.key));
    const other = ms.filter(m => ['owned'].includes(m.key));
    const cls = ['wdx-tile', isWorn && 'wdx-is-worn', previewId && previewId === id && 'wdx-is-preview', it.fits === 'kit' && 'wdx-is-exp',
      !x.m3d && 'wdx-is-no3d', revealId && (it.colours || [qid]).includes(revealId) && 'wdx-is-found'].filter(Boolean).join(' ');
    const fsub = labels().sub[x.sub] || '';
    // the whole name on hover (a tile's line is cut short): the name and its colour, as the game writes them
    const full = [x.name || it.name || id, cname].filter(Boolean).join(', ');
    return `<div role="gridcell" class="${cls}" data-wdx-i="${i}" data-wdx-tile="${id}" aria-colindex="${col + 1}">
      <button type="button" class="wdx-tile-b" data-wdx-try tabindex="${i === focusIdx ? 0 : -1}">
        ${picHtml(x, id, w, full)}
        <span class="wdx-tile-txt"><span class="wdx-tile-name" data-no-i18n title="${esc(full)}">${esc(x.name || it.name || id)}</span>${cname ? `<span class="wdx-tile-col" data-no-i18n>${esc(cname)}</span>` : ''}${fsub ? `<span class="wdx-tile-sub">${esc(fsub)}</span>` : ''}</span>
        <span class="wdx-tile-corner">${corner.map(m => `<span class="wdx-mark wdx-mark-${m.key}">${icon(m.icon)}<span class="vh">${esc(m.words)}</span></span>`).join('')}</span>
        <span class="wdx-tile-pills">${pills.map(m => `<span class="wdx-pill wdx-pill-${m.key}">${icon(m.icon)}<span>${esc(m.words === 'No 3D model' ? 'No 3D' : m.words)}</span></span>`).join('')}${other.map(m => `<span class="wdx-mark wdx-mark-${m.key}" title="${esc(m.words)}">${icon(m.icon)}<span class="vh">${esc(m.words)}</span></span>`).join('')}</span>
        ${fav ? '<span class="vh">Favourite</span>' : ''}
      </button>
      <button type="button" class="wdx-tile-fav${fav ? ' wdx-is-on' : ''}" tabindex="-1" data-wdx-fav aria-pressed="${fav}" aria-label="Favourite">${icon('heart')}</button>
      ${swatchesHtml(it, id, w)}
    </div>`;
  }
  function rowEl(r) {
    const d = document.createElement('div');
    d.className = 'wdx-br-row';
    d.setAttribute('role', 'row');
    d.setAttribute('aria-rowindex', String(r + 1));
    d.style.transform = `translateY(${r * lay.rowH}px)`;
    d.style.blockSize = `${lay.rowH - (B().view === 'list' ? LIST.gap : GRID.gap)}px`;
    d.style.setProperty('--wdx-cols', String(lay.cols));
    let h = '';
    for (let c = 0; c < lay.cols; c++) { const i = r * lay.cols + c; if (i < res.ids.length) h += tileHtml(i, c); }
    d.innerHTML = h;
    return d;
  }
  // the scroller's inner size (its padding read once per resize: getComputedStyle on every frame would force a style pass)
  let pad = null;
  function measure() {
    if (pad == null && scroller) {
      const cs = getComputedStyle(scroller);
      pad = {i: (parseFloat(cs.paddingInlineStart) || 0) + (parseFloat(cs.paddingInlineEnd) || 0), rtl: cs.direction === 'rtl'};
    }
    return {width: (scroller?.clientWidth || 360) - (pad?.i || 0), height: scroller?.clientHeight || 600};
  }
  // draw the rows in view; all: redraw the rows already there too (a change of state, a new query)
  function draw(all = false) {
    if (!scroller) return;
    const m = measure(), b = B();
    const next = layout({width: m.width, height: m.height, scrollTop: scroller.scrollTop, count: res.ids.length, view: b.view, text: touch() ? GRID.textTouch : GRID.text});
    const reflow = !lay || next.cols !== lay.cols || next.rowH !== lay.rowH;
    lay = next;
    const hadFocus = scroller.contains(document.activeElement);
    const focusWasTile = hadFocus && document.activeElement?.matches?.('[data-wdx-try]');
    space.style.blockSize = `${lay.height}px`;
    space.setAttribute('aria-rowcount', String(lay.rows));
    space.setAttribute('aria-colcount', String(lay.cols));
    redrawing = true;
    if (all || reflow) { for (const e of rows.values()) e.remove(); rows.clear(); }
    for (const [r, e] of rows) if (r < lay.first || r > lay.last) { e.remove(); rows.delete(r); }
    // the roving tab stop stays on a drawn tile
    const fr = Math.floor(focusIdx / lay.cols);
    if (!focusWasTile && (fr < lay.first || fr > lay.last) && res.ids.length) focusIdx = Math.min(res.ids.length - 1, Math.max(0, (lay.first + (lay.first > 0 ? 1 : 0)) * lay.cols));
    const frag = document.createDocumentFragment();
    for (let r = lay.first; r <= lay.last; r++) if (!rows.has(r)) { const e = rowEl(r); rows.set(r, e); frag.appendChild(e); }
    space.appendChild(frag);
    for (const e of space.querySelectorAll('[data-wdx-try]')) {
      const i = +e.closest('[data-wdx-i]').dataset.wdxI;
      e.tabIndex = i === focusIdx ? 0 : -1;
    }
    const empty = box.querySelector('[data-wdx-empty]'), favEmpty = box.querySelector('[data-wdx-favempty]');
    const none = !res.ids.length && !res.loading, favNone = none && !!b.fav && !b.q && !activeCount();
    empty.hidden = !none || favNone;
    favEmpty.hidden = !favNone;
    box.querySelector('[data-wdx-loading]').hidden = !res.loading;
    redrawing = false;
    if (focusWasTile && (all || reflow)) focusTile(focusIdx, {scroll: false});
    sizeCells();
    prefetchSoon();
  }
  // sprite cells without the sheet's size: read it from the image once, then place the cell
  const sheets = new Map();
  function sizeCells() {
    for (const c of space.querySelectorAll('[data-wdx-cell]')) {
      let th;
      try { th = JSON.parse(c.dataset.wdxCell); } catch { continue; }
      if (th.sw && th.sh) continue;
      const done = s => {
        if (!c.isConnected || !s) return;
        const sx = s.w > th.w ? (th.x / (s.w - th.w)) * 100 : 0, sy = s.h > th.h ? (th.y / (s.h - th.h)) * 100 : 0;
        c.style.backgroundSize = `${(s.w / th.w) * 100}% ${(s.h / th.h) * 100}%`;
        c.style.backgroundPosition = `${sx}% ${sy}%`;
      };
      if (sheets.get(th.sheet)?.w) { done(sheets.get(th.sheet)); continue; }
      if (sheets.has(th.sheet)) { sheets.get(th.sheet).wait.push(done); continue; }
      const rec = {w: 0, h: 0, wait: [done]};
      sheets.set(th.sheet, rec);
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => { rec.w = img.naturalWidth; rec.h = img.naturalHeight; for (const f of rec.wait.splice(0)) f(rec); };
      img.src = th.sheet;
    }
  }
  const schedule = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; draw(false); }); };

  // ---- focus and reveal ---------------------------------------------------------------------------------------------
  function scrollToIndex(i, {center = false} = {}) {
    if (!lay || !scroller) return;
    const r = Math.floor(i / lay.cols), top = r * lay.rowH, h = scroller.clientHeight;
    if (center) scroller.scrollTop = Math.max(0, top - (h - lay.rowH) / 2);
    else if (top < scroller.scrollTop) scroller.scrollTop = top;
    else if (top + lay.rowH > scroller.scrollTop + h) scroller.scrollTop = top + lay.rowH - h;
  }
  function focusTile(i, {scroll = true} = {}) {
    if (!res.ids.length) return;
    focusIdx = Math.max(0, Math.min(res.ids.length - 1, i));
    if (scroll) scrollToIndex(focusIdx);
    draw(false);
    const e = space.querySelector(`[data-wdx-i="${focusIdx}"] [data-wdx-try]`);
    if (e) { for (const t of space.querySelectorAll('[data-wdx-try][tabindex="0"]')) t.tabIndex = -1; e.tabIndex = 0; e.focus({preventScroll: true}); }
  }
  // the index of an id's tile in the current results (its own id or any colour of its model)
  function indexOf(id) {
    let i = res.ids.indexOf(id);
    if (i >= 0) return i;
    const it = item(id);
    if (!it) return -1;
    const cs = new Set(it.colours || []);
    return res.ids.findIndex(x => cs.has(x) || item(x)?.model === it.model);
  }
  // scroll an item's tile into view (and focus it unless quiet); widens the choices when it is filtered out
  function reveal(id, {quiet = false} = {}) {
    if (!HEX8.test(id || '')) return;
    let i = indexOf(id);
    if (i < 0) {
      const it = item(id);
      if (!it) return;
      setB({cat: it.cat || 'all', sub: 'all', q: '', facets: {}});
      i = indexOf(id);
      if (i < 0) return;
    }
    const it = item(id);
    if (it?.model && (it.colours || []).includes(id)) chosen.set(it.model, id);
    revealId = id;
    scrollToIndex(i, {center: true});
    if (quiet) { focusIdx = i; draw(true); } else { draw(true); focusTile(i, {scroll: false}); }
    setTimeout(() => { if (revealId === id) { revealId = null; for (const t of space?.querySelectorAll('.wdx-is-found') || []) t.classList.remove('wdx-is-found'); } }, 1600);
  }

  // ---- actions ------------------------------------------------------------------------------------------------------
  // a tile wears its piece (what shares its slot comes off); 1.60.0: a tile already worn takes it off (one click either
  // way, item:try with off)
  function tryOn(id, {toggle = true} = {}) {
    if (!HEX8.test(id || '')) return;
    endPreview();
    if (toggle && worn().has(id)) emit('item:try', {id, who: who(), off: true});
    else emit('item:try', {id, who: who()});
  }
  // the marks of the tiles on screen again (worn, status, favourite) without making their pictures again, so a try-on
  // never makes the grid flash; a tile now showing another colour is drawn whole
  function drawMarks() {
    if (!space || !lay || typeof document === 'undefined') return;
    redrawing = true;
    const tmp = document.createElement('div');
    for (const old of [...space.querySelectorAll('[data-wdx-i]')]) {
      const i = +old.dataset.wdxI, col = +(old.getAttribute('aria-colindex') || 1) - 1;
      if (i >= res.ids.length) continue;
      tmp.innerHTML = tileHtml(i, col);
      const nu = tmp.firstElementChild;
      if (!nu) continue;
      if (nu.dataset.wdxTile !== old.dataset.wdxTile || !old.querySelector('.wdx-tile-pic')) {
        const had = old.contains(document.activeElement);
        old.replaceWith(nu);
        if (had) nu.querySelector('[data-wdx-try]')?.focus({preventScroll: true});
        continue;
      }
      old.className = nu.className;
      const ob = old.querySelector('[data-wdx-try]'), nb = nu.querySelector('[data-wdx-try]');
      for (const c of [...ob.children]) if (!c.classList.contains('wdx-tile-pic')) c.remove();
      for (const c of [...nb.children]) if (!c.classList.contains('wdx-tile-pic')) ob.appendChild(c);
      for (const c of [...old.children]) if (c !== ob) c.remove();
      for (const c of [...nu.children]) if (c !== nb) old.appendChild(c);
    }
    redrawing = false;
  }
  // the bytes of the pieces on screen fetched ahead (viewer.prefetch), a moment after the list settles
  let prefetchTimer = 0;
  function prefetchSoon() {
    clearTimeout(prefetchTimer);
    if (typeof ctx.viewer?.prefetch !== 'function') return;
    prefetchTimer = setTimeout(() => {
      const ids = [...(space?.querySelectorAll('[data-wdx-tile]') || [])].map(e => e.dataset.wdxTile).filter(id => !worn().has(id));
      try { ctx.viewer.prefetch(ids); } catch { /* a view without it */ }
    }, 700);
  }
  function startPreview(id) {
    if (!HEX8.test(id || '') || previewId === id) return;
    if (worn().has(id)) { if (previewId) endPreview(); return; }      // already on the model: nothing to preview
    if (previewId) emit('item:preview-end', {id: previewId});
    previewId = id;
    store?.set({hover: {id, who: who()}});
    emit('item:preview', {id, who: who()});
    for (const t of space?.querySelectorAll('.wdx-is-preview') || []) t.classList.remove('wdx-is-preview');
    space?.querySelector(`[data-wdx-tile="${id}"]`)?.classList.add('wdx-is-preview');
  }
  function endPreview() {
    clearTimeout(hoverTimer);
    hoverTimer = 0;
    hoverId = null;
    if (!previewId) return;
    const id = previewId;
    previewId = null;
    if (store?.get().hover) store.set({hover: null});
    emit('item:preview-end', {id});
    for (const t of space?.querySelectorAll('.wdx-is-preview') || []) t.classList.remove('wdx-is-preview');
  }
  function toggleFav(id) {
    if (!HEX8.test(id || '')) return;
    const on = !isFav(id);
    favs.set(id, on);
    favMemo = null;
    emit('item:fav', {id, on, who: who(), from: NAME});
    emit('announce', {text: on ? 'Added to favourites.' : 'Removed from favourites.'});
    favChanged();
  }
  // favourites changed (here, on the Wearing strip, the Looks rail, an import or another tab): in Favourites the list
  // again (a piece taken out goes, focus stays at its place), else the tiles' hearts and the chip's count
  function favChanged() {
    favMemo = null;
    if (!box) return;
    if (B().fav) { const had = scroller?.contains(document.activeElement) && document.activeElement?.matches?.('[data-wdx-try], [data-wdx-fav]'); query(); drawHead(); draw(true); if (had && res.ids.length) focusTile(Math.min(focusIdx, res.ids.length - 1), {scroll: false}); else if (had) box.querySelector('[data-wdx-favonly]')?.focus(); }
    else { drawHead(); draw(true); }
  }
  // [ and ] (or a swatch): the tile shows another of its colours (and the preview follows when one is on)
  function stepColour(i, d) {
    const qid = tile(i), it = item(qid);
    const cs = it?.colours || [];
    if (cs.length < 2) return;
    const cur = shown(qid), k = (cs.indexOf(cur) + d + cs.length) % cs.length;
    pickColour(it, cs[k]);
    if (previewId) startPreview(cs[k]);
    focusTile(i, {scroll: false});
  }
  function pickColour(it, id) {
    if (!it) return;
    chosen.set(it.model || it.id, id);
  }
  function setCategory(cat, sub = 'all') {
    const prev = B().cat;
    if (prev !== cat) { focusIdx = 0; if (scroller) scroller.scrollTop = 0; }
    setB({cat: cat || 'all', sub: sub || 'all'});
    if (prev !== cat) frame(cat);
  }
  // auto-framing: a category with a preset eases the camera there; leaving it goes back to where the camera was
  function frame(cat) {
    const st = store?.get();
    if (!ctx.viewer?.camera || (st && st.camera?.auto === false)) return;
    const to = CAMERA_FOR[cat];
    const cur = st?.camera?.preset || 'three-quarter';
    if (to) {
      if (autoFrom == null) autoFrom = cur;
      if (to !== cur) { framing = true; ctx.viewer.camera(to); framing = false; }
    } else if (autoFrom != null) {
      const back = autoFrom;
      autoFrom = null;
      framing = true; ctx.viewer.camera(back); framing = false;
    }
  }
  function closeFilters(focus = false) {
    if (!filtersOpen) return;
    filtersOpen = false;
    drawHead();
    if (focus) box?.querySelector('[data-wdx-filters-b]')?.focus();
  }
  function focusSearch() { box?.querySelector('[data-wdx-q]')?.focus(); }
  function refresh() {
    favMemo = null;
    local = null;
    meta = null;
    base = null;
    pad = null;
    for (const k of Object.keys(storyCache)) delete storyCache[k];
    lookKey = '';
    apply();
  }

  // ---- events -------------------------------------------------------------------------------------------------------
  const tileOf = e => e.target.closest?.('[data-wdx-i]');
  // 1.65.0 (npcclothesui): switch the panel between the wardrobe grid and NPC clothes. The Other view is this
  // lane's private file, imported once the first time it is asked for (dynamic import with the page version, as the
  // contract asks of a private file) and mounted into the panel's own host element.
  function setSource(mode) {
    mode = mode === 'other' ? 'other' : 'wardrobe';
    if (!box) { srcMode = mode; return; }
    srcMode = mode;
    const toOther = mode === 'other';
    for (const b of box.querySelectorAll('[data-wdx-src]')) {
      const on = b.dataset.wdxSrc === mode;
      b.setAttribute('aria-pressed', String(on));
      b.classList.toggle('wdx-is-on', on);
    }
    const wd = box.querySelector('[data-wdx-br-wd]'), ohost = box.querySelector('[data-wdx-br-other-host]');
    if (wd) { wd.hidden = toOther; wd.inert = toOther; }
    if (ohost) ohost.hidden = !toOther;
    if (toOther) {
      if (!other && !otherPending && ohost) {
        otherPending = import('./browse-other.js' + (typeof import.meta !== 'undefined' ? new URL(import.meta.url).search : ''))
          .then(m => { if (!el) return; other = m.create(ctx); other.mount(ohost); return other.activate(); })
          .catch(err => { try { bus?.emit('error', {module: NAME, code: 'other', detail: String(err?.message || err)}); } catch { /* quiet */ } });
      } else if (other) { other.activate(); }
    } else if (other) { other.deactivate(); }
  }

  function onClick(e) {
    const t = e.target;
    const src = t.closest('[data-wdx-src]');
    if (src) { setSource(src.dataset.wdxSrc); return; }
    const cat = t.closest('[data-wdx-cat]');
    if (cat) { setCategory(cat.dataset.wdxCat, 'all'); if (e.detail > 0) toPieces(); return; }
    const sub = t.closest('[data-wdx-sub]');
    if (sub) { focusIdx = 0; scroller.scrollTop = 0; setB({sub: sub.dataset.wdxSub}); return; }
    if (t.closest('[data-wdx-filters-b]')) { filtersOpen = !filtersOpen; drawHead(); return; }
    if (t.closest('[data-wdx-favonly]')) { focusIdx = 0; if (scroller) scroller.scrollTop = 0; setB({fav: !B().fav}); return; }
    if (t.closest('[data-wdx-favoff]')) { setB({fav: false}); box.querySelector('[data-wdx-favonly]')?.focus(); return; }
    if (t.closest('[data-wdx-fdone]')) { closeFilters(true); return; }
    const fam = t.closest('[data-wdx-fam]'), fits = t.closest('[data-wdx-fits]'), flag = t.closest('[data-wdx-flag]');
    if (fam || fits) {
      const key = fam ? 'colour' : 'fits', v = fam ? fam.dataset.wdxFam : fits.dataset.wdxFits, f = {...(B().facets || {})};
      const cur = new Set(f[key] || []);
      cur.has(v) ? cur.delete(v) : cur.add(v);
      if (cur.size) f[key] = [...cur]; else delete f[key];
      setB({facets: f});
      return;
    }
    if (flag) { const f = {...(B().facets || {})}, k = flag.dataset.wdxFlag; if (f[k]) delete f[k]; else f[k] = true; setB({facets: f}); return; }
    if (t.closest('[data-wdx-clear]')) { setB({facets: {}}); return; }
    if (t.closest('[data-wdx-qclear]')) { const q = box.querySelector('[data-wdx-q]'); q.value = ''; setB({q: ''}); q.focus(); return; }
    const v = t.closest('[data-wdx-view]');
    if (v) { const view = v.dataset.wdxView; ctx.prefs?.set('browseView', view); setB({view}); return; }
    if (t.closest('[data-wdx-reset]')) { box.querySelector('[data-wdx-q]').value = ''; setB({q: '', facets: {}, cat: 'all', sub: 'all', fav: false}); return; }
    const look = t.closest('[data-wdx-br-look]');
    if (look) { wearLook(+look.dataset.wdxBrLook); return; }
    const cell = tileOf(e);
    if (!cell) return;
    const i = +cell.dataset.wdxI, qid = tile(i), it = item(qid);
    if (press?.fired) { press = null; e.preventDefault(); return; }       // the end of a long-press, not a tap
    const sw = t.closest('[data-wdx-sw]'), nx = t.closest('[data-wdx-sw-next]');
    focusIdx = i;
    if (t.closest('[data-wdx-fav]')) { toggleFav(shown(qid)); return; }
    if (nx) { pickColour(it, nx.dataset.wdxSwNext); tryOn(nx.dataset.wdxSwNext, {toggle: false}); draw(true); return; }
    if (sw) { pickColour(it, sw.dataset.wdxSw); tryOn(sw.dataset.wdxSw, {toggle: false}); draw(true); return; }
    if (t.closest('[data-wdx-try]')) {
      const id = shown(qid);
      // a second tap on a touch screen within DOUBLE_TAP favourites instead of trying on again
      if (lastTap.touch && lastTap.id === id && Date.now() - lastTap.t < DOUBLE_TAP) { lastTap = {id: '', t: 0}; toggleFav(id); return; }
      lastTap = {id, t: Date.now(), touch: lastTap.pending === true};
      tryOn(id);
    }
  }
  function onOver(e) {
    if (e.pointerType && e.pointerType !== 'mouse') return;
    const cell = tileOf(e);
    if (!cell) return;
    const sw = e.target.closest('[data-wdx-sw]');
    const id = sw ? sw.dataset.wdxSw : cell.dataset.wdxTile;
    if (previewId === id || (hoverTimer && hoverId === id)) return;
    clearTimeout(hoverTimer);
    hoverTimer = 0;
    if (previewId) { startPreview(id); return; }                       // already previewing: follow the pointer at once
    hoverId = id;
    hoverTimer = setTimeout(() => { hoverTimer = 0; startPreview(id); }, PREVIEW_DELAY);
  }
  function onOut(e) {
    if (e.pointerType && e.pointerType !== 'mouse') return;
    const to = e.relatedTarget;
    if (to && space.contains(to) && to.closest?.('[data-wdx-i]')) return;   // moving to another tile: onOver handles it
    endPreview();
  }
  function onDown(e) {
    if (e.pointerType === 'mouse') return;
    const cell = tileOf(e);
    if (!cell) return;
    lastTap.pending = true;
    const sw = e.target.closest('[data-wdx-sw]');
    const id = sw ? sw.dataset.wdxSw : cell.dataset.wdxTile;
    press = {id, x: e.clientX, y: e.clientY, fired: false, timer: setTimeout(() => { if (press) { press.fired = true; startPreview(id); } }, LONG_PRESS)};
  }
  function onMove(e) {
    if (!press || e.pointerType === 'mouse') return;
    if (Math.abs(e.clientX - press.x) > 8 || Math.abs(e.clientY - press.y) > 8) { clearTimeout(press.timer); if (!press.fired) press = null; }
  }
  function onUp(e) {
    if (e.pointerType === 'mouse') return;
    if (!press) return;
    clearTimeout(press.timer);
    if (press.fired) { endPreview(); setTimeout(() => { press = null; }, 400); }   // the click that follows is swallowed
    else press = null;
  }
  function onKey(e) {
    const tb = e.target.closest?.('[data-wdx-try]');
    if (!tb || !lay) return;
    const i = +tb.closest('[data-wdx-i]').dataset.wdxI, cols = lay.cols, last = res.ids.length - 1;
    measure();
    const rtl = !!pad?.rtl;
    const k = e.key;
    let to = null;
    if (k === 'ArrowRight') to = i + (rtl ? -1 : 1);
    else if (k === 'ArrowLeft') to = i + (rtl ? 1 : -1);
    else if (k === 'ArrowDown') to = i + cols;
    else if (k === 'ArrowUp') to = i - cols;
    else if (k === 'Home') to = e.ctrlKey ? 0 : i - (i % cols);
    else if (k === 'End') to = e.ctrlKey ? last : Math.min(last, i - (i % cols) + cols - 1);
    else if (k === 'PageDown') to = i + cols * Math.max(1, Math.floor(scroller.clientHeight / lay.rowH));
    else if (k === 'PageUp') to = i - cols * Math.max(1, Math.floor(scroller.clientHeight / lay.rowH));
    if (to != null) {
      e.preventDefault();
      if (previewId) endPreview();
      focusTile(Math.max(0, Math.min(last, to)));
      return;
    }
    const id = shown(tile(i));
    if (k === 'Enter') { e.preventDefault(); tryOn(id); }
    else if ((k === 'Delete' || k === 'Backspace') && worn().has(id)) { e.preventDefault(); tryOn(id); }
    else if (k === ' ' || k === 'Spacebar') { e.preventDefault(); previewId === id ? endPreview() : startPreview(id); }
    else if ((k === 'f' || k === 'F') && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); toggleFav(id); focusTile(i, {scroll: false}); }
    else if (k === ']' || k === '[') { e.preventDefault(); stepColour(i, (k === ']') !== rtl ? 1 : -1); }
    else if (k === 'Escape' && previewId) { e.preventDefault(); endPreview(); }
  }
  function onFocusOut(e) {
    if (redrawing) return;
    if (previewId && !(e.relatedTarget && space.contains(e.relatedTarget)) && !press) endPreview();
  }
  function onInput(e) {
    if (!e.target.matches('[data-wdx-q]') || composing) return;
    clearTimeout(qTimer);
    const v = e.target.value;
    box.querySelector('[data-wdx-qclear]').hidden = !v;
    qTimer = setTimeout(() => { typed = true; focusIdx = 0; scroller.scrollTop = 0; setB({q: v}); }, 110);
  }
  function onSearchKey(e) {
    if (!e.target.matches('[data-wdx-q]')) return;
    if (e.key === 'ArrowDown' && res.ids.length) { e.preventDefault(); focusTile(0); }
    else if (e.key === 'Enter' && res.ids.length) { e.preventDefault(); clearTimeout(qTimer); setB({q: e.target.value}); focusTile(0); }
    else if (e.key === 'Escape' && e.target.value) { e.preventDefault(); e.target.value = ''; setB({q: ''}); }
  }
  function onChange(e) {
    if (e.target.matches('[data-wdx-sort]')) { focusIdx = 0; scroller.scrollTop = 0; setB({sort: e.target.value}); }
  }

  // narrow Browse (a phone, the tablet's drawer): a category tapped scrolls the categories away, so its kinds and pieces
  // fill the panel (browse.css: the panel's body scrolls there; beside the list on a wide panel nothing moves)
  function toPieces() {
    const body = box?.querySelector('.wdx-br-body'), main = box?.querySelector('.wdx-br-main');
    if (!body || !main || typeof getComputedStyle !== 'function' || getComputedStyle(body).overflowY !== 'auto') return;
    const top = body.scrollTop + main.getBoundingClientRect().top - body.getBoundingClientRect().top;
    body.scrollTo?.({top, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
  }

  // ---- mount --------------------------------------------------------------------------------------------------------
  function mount(region) {
    el = region;
    if (!el || typeof document === 'undefined') return;
    ctx.css?.('browse.css');
    const view = ctx.prefs?.get('browseView', null);
    if (view && (view === 'grid' || view === 'list') && view !== B().view) {
      if (store) store.set({browse: {...B(), view}}, {silent: true}); else localB.view = view;
    }
    // 1.57.0 (wardrobeux): the search on top; under it the categories, a list beside the pieces when Browse is wide
    // enough (browse.css, container wdx-br) and wrapping chips above them when it isn't; every category always on view
    el.insertAdjacentHTML('beforeend', `<div class="wdx-br" data-wdx-browse>
      <div class="wdx-br-src" role="group" aria-label="What to browse">
        <button type="button" class="wdx-br-srcb wdx-is-on" data-wdx-src="wardrobe" aria-pressed="true">${icon('hanger')}<span>Your wardrobe</span></button>
        <button type="button" class="wdx-br-srcb" data-wdx-src="other" aria-pressed="false">${icon('bag')}<span>NPC clothes</span></button>
      </div>
      <div class="wdx-br-wd" data-wdx-br-wd>
      <div class="wdx-br-search">${icon('search', 'wdx-br-sicon')}
        <input type="search" class="wdx-br-q" data-wdx-q placeholder="Search every piece" aria-label="Search the wardrobe" autocomplete="off" spellcheck="false" enterkeyhint="search">
        <button type="button" class="wdx-br-qx" data-wdx-qclear aria-label="Clear the search" hidden>${icon('x')}</button>
      </div>
      <div class="wdx-br-body">
      <div class="wdx-br-cats" data-wdx-cats role="group" aria-label="Categories" data-wdx-rove="br-cats"></div>
      <div class="wdx-br-main">
      <div class="wdx-br-head">
        <div class="wdx-br-subs" data-wdx-subs role="group" aria-label="Kinds" data-wdx-rove="br-subs" hidden></div>
        <div class="wdx-br-tools">
          <button type="button" class="wdx-br-chip wdx-br-fbtn" data-wdx-filters-b aria-expanded="false" aria-controls="wdx-br-filters">${icon('sliders')}<span>Filters</span><span class="wdx-br-n" data-wdx-fcount></span></button>
          <button type="button" class="wdx-br-chip wdx-br-favb" data-wdx-favonly aria-pressed="false" title="Show only your favourites">${icon('heart')}<span>Favourites</span><span class="wdx-br-n" data-wdx-favn></span></button>
          <p class="wdx-br-count" data-wdx-count aria-live="polite"></p>
          <label class="wdx-br-sort"><select data-wdx-sort aria-label="Sort"></select>${icon('chevron-down', 'wdx-br-caret')}</label>
          <div class="wdx-br-views" role="group" aria-label="Show as" data-wdx-rove="br-views">
            <button type="button" class="wdx-br-view" data-wdx-view="grid" aria-pressed="true" aria-label="Grid" title="Grid">${icon('grid')}</button>
            <button type="button" class="wdx-br-view" data-wdx-view="list" aria-pressed="false" aria-label="List" title="List">${icon('list')}</button>
          </div>
        </div>
        <div class="wdx-br-filters" id="wdx-br-filters" data-wdx-filters hidden></div>
      </div>
      <div class="wdx-br-looks" data-wdx-br-looks hidden></div>
      <div class="wdx-br-scroll" data-wdx-scroll tabindex="0">
        <div class="wdx-br-space" data-wdx-space role="grid" aria-label="Pieces" aria-rowcount="0" aria-colcount="1"></div>
        <div class="wdx-br-empty" data-wdx-empty hidden>${icon('search', 'wdx-br-eicon')}<p>Nothing matches. Try fewer words, another category or fewer filters.</p><button type="button" class="btn small" data-wdx-reset>Show everything</button></div>
        <div class="wdx-br-empty" data-wdx-favempty hidden>${icon('heart', 'wdx-br-eicon')}<p>No favourites here yet. Press the heart on a piece to keep it here.</p><button type="button" class="btn small" data-wdx-favoff>Show everything</button></div>
        <div class="wdx-br-loading" data-wdx-loading hidden aria-hidden="true">${'<span class="wdx-br-ghost"></span>'.repeat(12)}</div>
      </div>
      <p class="wdx-br-hint">Hover or hold a piece to preview it. A click, a tap or Enter puts it on or takes it off, F keeps it as a favourite, [ and ] change its colour.</p>
      </div></div>
      </div>
      <div class="wdx-br-other-host" data-wdx-br-other-host hidden></div>
    </div>`);
    box = el.querySelector('[data-wdx-browse]');
    scroller = box.querySelector('[data-wdx-scroll]');
    space = box.querySelector('[data-wdx-space]');
    const sig = ctx.signal ? {signal: ctx.signal} : {};
    const on = (t, n, f, o = {}) => { t.addEventListener(n, f, {...sig, ...o}); offs.push(() => t.removeEventListener(n, f, o)); };
    on(box, 'click', onClick);
    on(box, 'input', onInput);
    on(box, 'keydown', onSearchKey);
    on(box, 'change', onChange);
    on(box, 'compositionstart', () => { composing = true; });
    on(box, 'compositionend', e => { composing = false; onInput(e); });
    on(space, 'keydown', onKey);
    on(box, 'keydown', e => { if (e.key === 'Escape' && filtersOpen && e.target.closest?.('[data-wdx-filters], [data-wdx-filters-b]')) { e.preventDefault(); closeFilters(true); } });
    if (typeof document !== 'undefined') on(document, 'pointerdown', e => { if (filtersOpen && !e.target.closest?.('[data-wdx-filters], [data-wdx-filters-b]')) closeFilters(); });
    on(space, 'pointerover', onOver);
    on(space, 'pointerout', onOut);
    on(space, 'pointerdown', onDown);
    on(space, 'pointermove', onMove, {passive: true});
    on(space, 'pointerup', onUp);
    on(space, 'pointercancel', onUp);
    on(space, 'contextmenu', e => { if (press) e.preventDefault(); });   // a long-press previews, it doesn't open the menu
    on(space, 'focusout', onFocusOut);
    // the list itself takes focus (a keyboard can scroll it while it loads or is empty); arriving from outside, focus goes
    // on to the current tile, so a Tab lands where the arrows work
    on(scroller, 'focus', e => {
      if (e.target !== scroller || scroller.contains(e.relatedTarget)) return;
      space.querySelector('[data-wdx-try][tabindex="0"]')?.focus({preventScroll: true});
    });
    on(space, 'focusin', e => { const c = tileOf(e); if (c && e.target.matches('[data-wdx-try]')) focusIdx = +c.dataset.wdxI; });
    on(scroller, 'scroll', schedule, {passive: true});
    if (typeof ResizeObserver !== 'undefined') { ro = new ResizeObserver(() => { pad = null; schedule(); }); ro.observe(scroller); }
    if (typeof window !== 'undefined') on(window, 'storage', e => { if (e.key === 'sg-wdx-favs') favChanged(); });   // another tab's hearts
    if (store) {
      offs.push(store.subscribe((s, prev, keys) => {
        if (keys.includes('browse')) {
          const a = s.browse || {}, b = prev.browse || {};
          if (a.view !== b.view && !['cat', 'sub', 'q', 'sort', 'facets', 'fav'].some(k => a[k] !== b[k])) {
            drawHead();
            lay = null;
            draw(true);
            scrollToIndex(focusIdx, {center: true});
            draw(false);
            return;
          }
          apply();
          return;
        }
        if (keys.includes('outfits') || keys.includes('status')) drawMarks();
      }, ['browse', 'outfits', 'status']));
    }
    if (bus) {
      offs.push(bus.on('char:change', () => { favMemo = null; endPreview(); chosen.clear(); focusIdx = 0; if (scroller) scroller.scrollTop = 0; local = null; meta = null; base = null; }));
      offs.push(bus.on('host:update', () => refresh()));
      offs.push(bus.on('check:result', () => drawMarks()));
      // after looks.js has kept it (the handlers run in turn; this one may run first)
      offs.push(bus.on('item:fav', d => { if (d?.from !== NAME) Promise.resolve().then(favChanged); }));
      offs.push(bus.on('item:select', d => { if (d?.id) reveal(d.id, {quiet: true}); }));
      offs.push(bus.on('camera:change', d => { if (!framing && autoFrom != null && d?.preset) autoFrom = null; }));   // the person moved the camera: stay there
    }
    apply();
  }

  function dispose() {
    clearTimeout(prefetchTimer);
    endPreview();
    clearTimeout(qTimer);
    clearTimeout(warming);
    warming = 0;
    if (raf && typeof cancelAnimationFrame !== 'undefined') cancelAnimationFrame(raf);
    raf = 0;
    ro?.disconnect();
    ro = null;
    try { other?.dispose?.(); } catch { /* gone */ }
    other = otherPending = null;
    for (const f of offs.splice(0)) { try { f(); } catch { /* gone */ } }
    rows.clear();
    box?.remove?.();
    el = box = scroller = space = null;
  }
  return {mount, refresh, setCategory, focusSearch, reveal, dispose};
}
