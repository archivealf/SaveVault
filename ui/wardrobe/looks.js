// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's Looks rail (lane F; ui/wardrobe/CONTRACT.md, "looks.js"): the game's story looks, the save's outfit
// slots, My looks (this browser's library, with our own style tags), Favourites, Recent (the last 30 tried), Randomise
// with pinned pieces kept and constraints, and Compare (two looks side by side or under a wipe, plus a text diff).
// Wearing a look emits look:wear (the builder loads it as one undo step). It reads data.storyLooks() and
// data.saveOutfits(); while those answer nothing (lane C's stubs), it reads the same engine data itself through host.api
// (FALLBACKS below), so the rail is real from day one. Pictures of looks are made with viewer.renderTo(): My looks when
// saved, any look right after it is worn, and a section's looks on "Make pictures". Nothing here writes to the save.
// No DOM, window or storage is touched at import time (Node imports this file).
export const NAME = 'looks';
export const LANE = 'F';
// our own style tags for My looks (CONTRACT.md, clean room): [key, English label]
export const STYLE_TAGS = Object.freeze([['everyday', 'Everyday'], ['street', 'Street'], ['smart', 'Smart'], ['night', 'Night out'],
  ['beach', 'Beach'], ['sport', 'Sport'], ['work', 'Work'], ['heist', 'Heist'], ['biker', 'Biker'], ['retro', 'Retro'],
  ['dark', 'Dark'], ['bright', 'Bright'], ['story', 'Story']]);
// the rail's sections: [key, English label]
export const SOURCES = Object.freeze([['story', 'Story looks'], ['save', 'In this save'], ['mine', 'My looks'], ['favs', 'Favourites'], ['recent', 'Recent']]);
// lane F's own: each section's icon, its title in the icons rail (looks.css, under 120 px)
const SOURCE_ICONS = Object.freeze({story: 'flag', save: 'save', mine: 'hanger', favs: 'heart', recent: 'time'});
export const RECENT_MAX = 30;
export const FAVS_MAX = 500;                       // favourite pieces kept in this browser (ui/favpieces.js MAX)
export const KEYS = Object.freeze({looks: 'sg-wdx-looks', favs: 'sg-wdx-favs', recent: 'sg-wdx-recent'});   // localStorage
// lane F's own (not in the contract's block, read by nobody else)
export const LOOKS_MAX = 200;                       // My looks kept in this browser
export const THUMB = Object.freeze({w: 120, h: 160});   // a look's picture (3:4), rendered at twice this
export const PAGE = 40;                             // looks drawn at once in a section ("Show more" adds as many)
export const PICTURES_AT_ONCE = 12;                 // "Make pictures" dresses and renders at most this many in one go
// what Randomise rolls, one piece each at most: [key (a data.CATEGORIES key), English label]
export const ROLL = Object.freeze([['tops', 'Top'], ['bottoms', 'Bottoms'], ['full', 'One-piece'], ['shoes', 'Shoes'], ['hats', 'Hat or mask'],
  ['glasses', 'Glasses'], ['jewellery', 'Jewellery'], ['hair', 'Hair']]);
// the 3D slot words (Item.part, the export's) of each roll group, for items the catalogue doesn't place
const PART_GROUP = Object.freeze({top: 'tops', outer: 'tops', bottom: 'bottoms', full: 'full', feet: 'shoes', hat: 'hats', mask: 'hats',
  neck: 'jewellery', watch: 'jewellery', bracelet: 'jewellery', hair: 'hair'});
// in a roll of everything, the chance an accessory group gets a piece (the clothes always do; the rest come off)
const ODDS = Object.freeze({hats: 0.35, glasses: 0.3, jewellery: 0.45});
const NEUTRAL = ['black', 'white', 'grey'];         // colour families that go with any (sameColour's second choice)
const ONE_PIECE = 0.15;                             // how often a full roll picks a one-piece instead of top and bottoms
const HEX8 = /^[0-9a-f]{8}$/;
const WHO = ['lucia', 'jason'];
const TAG_KEYS = new Set(STYLE_TAGS.map(t => t[0]));
const SOURCE_KEYS = new Set([...SOURCES.map(s => s[0]), 'shared']);
const ROLL_KEYS = ROLL.map(r => r[0]);
const SAFE_URL = /^(data:image\/(png|webp|jpeg);base64,[a-z0-9+/=]+$|blob:|https:\/\/|\/(?!\/))/i;

const clone = x => (x == null ? x : JSON.parse(JSON.stringify(x)));
const piece = (id, state = null) => ({id, state: HEX8.test(state || '') ? state : null, hidden: false, pinned: false});

// an Outfit from anything shaped like one (kits [[id, state]] or [{id, state}], or pieces), each garment once
export function toOutfit(x, who) {
  const seen = new Set(), pieces = [];
  const src = Array.isArray(x?.pieces) ? x.pieces : Array.isArray(x?.kits) ? x.kits : Array.isArray(x?.garments) ? x.garments : [];
  for (const k of src) {
    const id = String(Array.isArray(k) ? k[0] : k?.id || '').toLowerCase(), st = String(Array.isArray(k) ? k[1] || '' : k?.state || '').toLowerCase();
    if (!HEX8.test(id) || seen.has(id)) continue;
    seen.add(id);
    pieces.push({...piece(id, st), pinned: !!k?.pinned, hidden: false});
  }
  const hex = v => (HEX8.test(String(v || '').toLowerCase()) ? String(v).toLowerCase() : null);
  const flag = Number.isInteger(x?.flag) && x.flag >= 0 && x.flag <= 999 ? x.flag : 0;
  return {who: WHO.includes(who) ? who : 'lucia', slot: hex(x?.slot), label: hex(x?.label), flag, allowUnwritten: !!x?.allowUnwritten, pieces};
}

// a Look (CONTRACT.md "Data shapes") from what a source gave, or null when it has no garments
export function toLook(x, source, who) {
  if (!x || typeof x !== 'object') return null;
  const outfit = toOutfit(x.outfit || x, who);
  if (!outfit.pieces.length) return null;
  const bytes = Number(x.hd?.bytes ?? x.hd?.size);
  const url = typeof x.thumb?.url === 'string' && SAFE_URL.test(x.thumb.url) ? x.thumb.url : null;
  return {id: String(x.id || '').slice(0, 80) || `${source}:${outfit.pieces.map(p => p.id).join('').slice(0, 40)}`, who: outfit.who,
    source: SOURCE_KEYS.has(x.source) ? x.source : source, name: String(x.name ?? '').slice(0, 80), game: !!x.game,
    tags: (Array.isArray(x.tags) ? x.tags : []).filter(t => TAG_KEYS.has(t)), outfit,
    hd: Number.isFinite(bytes) && bytes > 0 ? {bytes} : null, thumb: url ? {url} : null,
    // a story look's game outfit id (the key of the 3D manifest's whole looks, for viewer.showLook), else null
    gameOutfit: HEX8.test(String(x.gameOutfit || '').toLowerCase()) ? String(x.gameOutfit).toLowerCase() : null,
    ...(Number.isFinite(x.at) ? {at: x.at} : {})};
}

// the roll group of an Item: its category when it's one Randomise rolls, else its 3D slot word's
export function groupOf(it) {
  if (!it) return null;
  if (ROLL_KEYS.includes(it.cat)) return it.cat;
  if (it.m3d?.hair) return 'hair';
  return PART_GROUP[it.part] || null;
}

// the tier a piece is rolled from: 0 the character's own wardrobe, 1 a story piece, 2 others' (Experimental only)
const tierOf = it => (it.fits === 'kit' || it.fits === 'npc' ? 2 : it.fits === 'story' ? 1 : 0);

// FALLBACKS: the engine's data for the rail while data.storyLooks() and data.saveOutfits() answer nothing (lane C's
// stubs). The same endpoints lane C reads (CONTRACT.md, "Engine endpoints"); once data.js answers, these never run.
async function fallbackStory(host, who, signal) {
  if (typeof host.api !== 'function') return [];
  const file = host.file?.() || '', out = [];
  const looks3d = host.models3d?.()?.manifest?.looks?.[who] || {};
  const hd = o => { const s = looks3d[o.gameOutfit]?.src?.hd; return s?.size ? {bytes: s.size} : null; };
  let rows = null;
  if (file) {   // with a save: its outfits listing (/api/items 'outfits'), the story ones and the bundled ones
    try { rows = (await host.api('/api/items?file=' + encodeURIComponent(file)))?.outfits?.characters?.find(c => c.key === who)?.outfits || null; } catch { rows = null; }
  }
  if (signal?.aborted) return [];
  if (!rows) {  // without one: the bundled outfits of the clothing catalogue
    try { rows = ((await host.api('/api/garments'))?.outfits || []).filter(o => o.who === who); } catch { rows = []; }
  }
  for (const o of rows) {
    const l = toLook({id: 'story:' + o.id, name: o.title || o.name || '', game: !!(o.title || o.name), tags: ['story'], garments: o.garments, kits: o.kits,
      label: o.label, flag: o.flag, hd: hd(o), gameOutfit: o.gameOutfit}, 'story', who);
    if (l) out.push(l);
  }
  return out;
}
async function fallbackSave(host, who) {
  if (typeof host.outfitEditor !== 'function') return [];
  let d = null;
  try { d = await host.outfitEditor(); } catch { d = null; }
  const c = d?.characters?.find(x => x.key === who);
  if (!c) return [];
  const out = [], now = c.current && toLook({id: `save:${who}:now`, name: 'Wearing now', kits: c.current.kits, slot: c.current.slot}, 'save', who);
  if (now) out.push(now);
  (c.slots || []).forEach((s, i) => {
    if (s.empty || s.unknown) return;
    const l = toLook({id: `save:${who}:${s.slot}`, name: s.labelName || `Outfit slot ${i + 1}`, game: !!s.labelName, kits: s.kits, slot: s.slot,
      label: s.label, flag: s.flag}, 'save', who);
    if (l) out.push(l);
  });
  return out;
}

// a small person outline for a look without a picture (our own drawing)
const SILHOUETTE = '<svg class="wdx-lk-sil" viewBox="0 0 30 40" aria-hidden="true"><circle cx="15" cy="7" r="4.5"/><path d="M8 14.5c0-1.7 1.3-3 3-3h8c1.7 0 3 1.3 3 3V26h-2.5v11.5h-3.6V27h-1.8v10.5H10.5V26H8z"/></svg>';
const ICON = n => `<svg class="icon" aria-hidden="true"><use href="#i-${n}"/></svg>`;

export function create(ctx = {}) {
  const host = ctx.host || {}, bus = ctx.bus || null, store = ctx.store || null;
  const esc = typeof ctx.esc === 'function' ? ctx.esc : s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  // a text in the page's language with its numbers filled in first: the page translates "Look 3" by its key "Look {0}",
  // never the bare key
  const fill = (s, a) => String(s).replace(/\{(\d+)\}/g, (m, i) => (a[i] ?? m));
  const t = (s, ...a) => (typeof ctx.t === 'function' ? ctx.t(fill(s, a)) : fill(s, a));
  // localStorage (ctx.local in tests); read when needed, never at import
  const local = () => (ctx.local !== undefined ? ctx.local : (typeof localStorage !== 'undefined' ? localStorage : null));
  const offs = [];
  let el = null, body = null;
  const cache = {story: {}, save: {}};                  // who -> Promise<[Look]>
  const thumbs = new Map();                             // look id -> data URL (story and save looks, this session)
  // hdLook: the story look shown whole in high detail on the stage (viewer.showLook), until anything is put on
  const view = {open: null, q: '', shown: PAGE, tag: '', panel: null, removed: null, rename: null, more: null, busy: '', cmp: null, hdLook: null, backup: false};
  let pool = null;                                      // Randomise's pieces by group: {who, n, groups: {key: [Item]}}
  let queue = Promise.resolve();                        // viewer work (dress, render, restore) one job at a time
  let alive = true;

  const who = () => store?.get().who || host.who?.() || 'lucia';
  const emit = (n, d) => bus?.emit(n, d);
  const toast = (text, kind = 'info') => emit('toast', {text, kind});

  // ---- storage
  function read(key, fallback) {
    try { const x = JSON.parse(local()?.getItem(key) || 'null'); return x && x.v === 1 ? x : fallback; } catch { return fallback; }
  }
  function write(key, x) {
    try { local()?.setItem(key, JSON.stringify({...x, v: 1})); return true; } catch { return false; }
  }
  const mine = () => (read(KEYS.looks, {looks: []}).looks || []).map(l => toLook(l, 'mine', l?.who)).filter(Boolean);
  // My looks, kept; when the browser is out of room the oldest pictures go first, then it gives up (false)
  function keepMine(list) {
    let looks = list.slice(0, LOOKS_MAX);
    if (write(KEYS.looks, {looks})) return true;
    const order = looks.map((l, i) => [l.at || 0, i]).filter(([, i]) => looks[i].thumb).sort((a, b) => a[0] - b[0]);
    for (const [, i] of order) {
      looks = looks.map((l, j) => (j === i ? {...l, thumb: null} : l));
      if (write(KEYS.looks, {looks})) return true;
    }
    toast('This browser has no room left for more looks.', 'error');
    return false;
  }
  const favsOf = () => { const f = read(KEYS.favs, {items: [], looks: []}); return {items: Array.isArray(f.items) ? f.items : [], looks: Array.isArray(f.looks) ? f.looks : []}; };
  const recentOf = () => { const r = read(KEYS.recent, {items: [], looks: []}); return {items: Array.isArray(r.items) ? r.items : [], looks: Array.isArray(r.looks) ? r.looks : []}; };

  // ---- the lists
  async function list(source, w = who()) {
    if (!WHO.includes(w)) return [];
    if (source === 'story' || source === 'save') {
      cache[source][w] ||= (async () => {
        let got = [];
        try { got = await (source === 'story' ? ctx.data?.storyLooks?.(w) : ctx.data?.saveOutfits?.(w)) || []; } catch (e) { emit('error', {module: NAME, code: source, detail: String(e?.message || e)}); }
        let out = got.map(l => toLook(l, source, w)).filter(Boolean);
        if (!out.length) out = source === 'story' ? await fallbackStory(host, w, ctx.signal) : await fallbackSave(host, w);
        return out.map(l => (thumbs.has(l.id) && !l.thumb ? {...l, thumb: {url: thumbs.get(l.id)}} : l));
      })();
      const out = await cache[source][w];
      return out.map(l => (!l.thumb && thumbs.has(l.id) ? {...l, thumb: {url: thumbs.get(l.id)}} : l));
    }
    if (source === 'mine') return mine().filter(l => l.who === w);
    if (source === 'favs') return favsOf().looks.map(l => toLook(l, l?.source || 'mine', l?.who)).filter(l => l && l.who === w).map(withThumb);
    if (source === 'recent') return recentOf().looks.map(l => toLook(l, l?.source || 'mine', l?.who)).filter(l => l && l.who === w).map(withThumb);
    return [];
  }
  const withThumb = l => (!l.thumb && thumbs.has(l.id) ? {...l, thumb: {url: thumbs.get(l.id)}} : l);
  // a Look by id among what this rail knows (for wear(id), Compare, favourites)
  async function find(id, w = who()) {
    for (const s of ['mine', 'save', 'story', 'favs', 'recent']) {
      const l = (await list(s, w)).find(x => x.id === id);
      if (l) return l;
    }
    return null;
  }

  // ---- wearing
  function wear(look) {
    if (typeof look === 'string') { find(look).then(l => { if (l) wear(l); }); return; }
    const l = toLook(look, look?.source || 'mine', look?.who || who());
    if (!l) return;
    emit('look:wear', {look: l, source: l.source});
    remember('look', l);
    if (!l.thumb && !thumbs.has(l.id)) afterDress(l);
  }

  // ---- My looks
  function saveLook(name, {tags = [], outfit = null} = {}) {
    const w = outfit?.who || who(), o = toOutfit(outfit || store?.outfit(w) || {}, w);
    if (!o.pieces.length) return '';
    const all = mine();
    if (all.length >= LOOKS_MAX) { toast(`You have ${LOOKS_MAX} looks saved. Remove one to save another.`, 'error'); return ''; }
    const id = 'mine:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    const clean = String(name || '').replace(/\s+/g, ' ').trim().slice(0, 60) || t('Look {0}', all.filter(l => l.who === w).length + 1);
    const look = {id, who: w, source: 'mine', name: clean, game: false, tags: [...new Set(tags)].filter(x => TAG_KEYS.has(x)), outfit: o, hd: null, thumb: null, at: Date.now()};
    if (!keepMine([look, ...all])) return '';
    // the picture: what the stage shows now, when it is this outfit
    if (!outfit || sameAsDraft(o, w)) {
      snap(null).then(url => {
        if (url) { const now = mine(); const i = now.findIndex(x => x.id === id); if (i >= 0) { now[i] = {...now[i], thumb: {url}}; keepMine(now); draw(); } }
      });
    }
    draw();
    return id;
  }
  function renameLook(id, name) {
    const clean = String(name || '').replace(/\s+/g, ' ').trim().slice(0, 60), all = mine(), i = all.findIndex(l => l.id === id);
    if (i < 0 || !clean) return false;
    all[i] = {...all[i], name: clean};
    const ok = keepMine(all);
    syncFav(all[i]);
    draw();
    return ok;
  }
  function removeLook(id) {
    const all = mine(), i = all.findIndex(l => l.id === id);
    if (i < 0) return false;
    view.removed = {look: all[i], at: i};
    all.splice(i, 1);
    const ok = keepMine(all);
    draw();
    return ok;
  }
  function restoreRemoved() {
    const r = view.removed;
    if (!r) return false;
    const all = mine();
    all.splice(Math.min(r.at, all.length), 0, r.look);
    view.removed = null;
    keepMine(all);
    draw();
    return true;
  }
  function duplicateLook(id) {
    const all = mine(), l = all.find(x => x.id === id);
    if (!l) return '';
    return saveLook(`${l.name} (${t('copy')})`, {tags: l.tags, outfit: l.outfit});
  }
  // move one of My looks by delta places among the character's looks (drag or Alt+arrows)
  function moveLook(id, delta) {
    const all = mine(), i = all.findIndex(l => l.id === id);
    if (i < 0) return false;
    const same = all.map((l, j) => [l, j]).filter(([l]) => l.who === all[i].who).map(([, j]) => j);
    const at = same.indexOf(i), to = same[Math.max(0, Math.min(same.length - 1, at + delta))];
    if (to === undefined || to === i) return false;
    const [x] = all.splice(i, 1);
    all.splice(to, 0, x);
    keepMine(all);
    draw();
    return true;
  }
  // a favourite look keeps a copy of the look: keep it in step with a rename
  function syncFav(l) {
    const f = favsOf(), i = f.looks.findIndex(x => x.id === l.id);
    if (i >= 0) { f.looks[i] = {...l, thumb: null}; write(KEYS.favs, f); }
  }

  // ---- favourites and recents
  // a piece is favoured per character, in the colour it was given in (its id is that colour's): {id, who, at}, newest
  // first, the same record the classic Outfit editor's hearts read and write (ui/favpieces.js, 1.58.0)
  function favourite(kind, id, on = true, w = who()) {
    const f = favsOf();
    if (kind === 'item') {
      if (!HEX8.test(id || '')) return false;
      f.items = f.items.filter(x => !(x?.id === id && (!x.who || x.who === w)));
      if (on) f.items = [{id, who: w, at: Date.now()}, ...f.items].slice(0, FAVS_MAX);
    } else if (kind === 'look') {
      const lk = typeof id === 'object' ? toLook(id, id.source || 'mine', id.who) : null, key = lk ? lk.id : String(id || '');
      if (!key) return false;
      f.looks = f.looks.filter(x => x.id !== key);
      if (on) {
        if (!lk) { find(key).then(l => { if (l) favourite('look', l, true); }); return true; }
        f.looks.unshift({...lk, thumb: lk.source === 'mine' ? null : lk.thumb});
      }
    } else return false;
    const ok = write(KEYS.favs, f);
    draw();
    return ok;
  }
  function isFavourite(kind, id, w = who()) {
    const f = favsOf();
    return kind === 'item' ? f.items.some(x => x?.id === id && (!x.who || x.who === w)) : kind === 'look' ? f.looks.some(x => x.id === id) : false;
  }
  // the character's favourite pieces (garment ids, each the colour it was favoured in), newest first; kind 'look': the
  // favourite looks' ids
  function favourites(kind = 'item', w = who()) {
    const f = favsOf();
    if (kind === 'look') return f.looks.filter(l => l?.who === w).map(l => l.id);
    const seen = new Set();
    return f.items.filter(x => HEX8.test(x?.id || '') && (!x.who || x.who === w) && !seen.has(x.id) && seen.add(x.id)).map(x => x.id);
  }
  // a heart pressed here (the rail's pieces) or favourites imported: Browse and the Wearing strip hear it on the bus
  const told = (id, on) => emit('item:fav', {id, on, from: NAME});
  function remember(kind, x) {
    const r = recentOf();
    if (kind === 'item') { r.items = [{id: x, who: who()}, ...r.items.filter(y => y.id !== x)].slice(0, RECENT_MAX); }
    else { r.looks = [{...x, thumb: null}, ...r.looks.filter(y => y.id !== x.id)].slice(0, RECENT_MAX); }
    write(KEYS.recent, r);
    if (view.open === 'recent') draw();
  }
  // the garments tried last for the character, newest first
  const recent = (w = who()) => recentOf().items.filter(x => !x.who || x.who === w).map(x => x.id).filter(id => HEX8.test(id)).slice(0, RECENT_MAX);

  // ---- Randomise
  function pieces(w) {
    const d = ctx.data;
    if (!d?.query || !d?.item) return null;
    const q = d.query({who: w, limit: Infinity}) || {ids: [], total: 0};
    if (pool && pool.who === w && pool.n === q.total) return pool.groups;
    const groups = Object.fromEntries(ROLL_KEYS.map(k => [k, []]));
    for (const id of q.ids || []) { const it = d.item(id, w), g = groupOf(it); if (g) groups[g].push(it); }
    pool = {who: w, n: q.total, groups};
    return groups;
  }
  // slots: roll keys or 3D slot words (CONTRACT.md 'part words'); the rest stay as they are
  const rollKeys = slots => [...new Set(slots.map(s => (ROLL_KEYS.includes(s) ? s : PART_GROUP[s])).filter(Boolean))];
  // a random outfit as one undo step (through the builder): what is pinned and what isn't rolled stays on
  function randomise(opts = {}) {
    const w = WHO.includes(opts.who) ? opts.who : who(), rnd = typeof opts.random === 'function' ? opts.random : Math.random;
    const groups = pieces(w), o = store?.outfit(w);
    if (!groups || !o) return false;
    const item = id => ctx.data.item(id, w);
    const exp = !!host.experimental?.() && opts.experimental !== false && (opts.experimental === true || !!prefRoll().experimental);
    const owned = !!opts.owned, keepHair = opts.keepHair !== false;
    const all = !Array.isArray(opts.slots);
    let roll = new Set(all ? ROLL_KEYS.filter(k => !prefRoll().locked.includes(k)) : rollKeys(opts.slots));
    if (keepHair && (all || !opts.slots.includes('hair'))) roll.delete('hair');
    const gOf = p => groupOf(item(p.id));
    const pinned = o.pieces.filter(p => p.pinned);
    for (const p of pinned) { const g = gOf(p); roll.delete(g); if (g === 'full') { roll.delete('tops'); roll.delete('bottoms'); } if (g === 'tops' || g === 'bottoms') roll.delete('full'); }
    // a one-piece and separates never together: a full roll picks one of the two; a worn one-piece comes off with a
    // rolled top or bottoms (and both are rolled then)
    if (roll.has('full') && (roll.has('tops') || roll.has('bottoms'))) {
      if (roll.has('tops') && roll.has('bottoms') && rnd() < ONE_PIECE && groups.full.length) { roll.delete('tops'); roll.delete('bottoms'); } else roll.delete('full');
    }
    const keptFull = o.pieces.find(p => !roll.has(gOf(p)) && gOf(p) === 'full');
    if (keptFull && !keptFull.pinned && (roll.has('tops') || roll.has('bottoms'))) { roll.add('tops'); roll.add('bottoms'); }
    if (roll.has('full')) { for (const g of ['tops', 'bottoms']) if (!pinned.some(p => gOf(p) === g)) roll.add(g + ':off'); }
    if (!roll.size) { toast('Every part is locked or pinned, so there is nothing to roll.'); return false; }
    const off = g => roll.has(g) || roll.has(g + ':off') || (g === 'full' && keptFull && !keptFull.pinned && roll.has('tops'));
    const kept = o.pieces.filter(p => p.pinned || !off(gOf(p)));
    const taken = new Set(kept.map(p => item(p.id)?.slot).filter(Boolean));
    // the candidates of a group: the character's own first, then story pieces, then (Experimental) others'; with a 3D
    // model when any has one; in the colour family when asked
    // never a piece the save would refuse (the builder's estimate: a way of wearing nobody has tested, a piece the game
    // never gave this character); experimental ones only when asked, else when nothing calmer is left
    const st = id => { try { return ctx.builder?.status?.(id, w) || 'unknown'; } catch { return 'unknown'; } };
    const choose = (g, family) => {
      let c = groups[g].filter(it => (!owned || it.owned === true) && (exp || tierOf(it) < 2) && !(it.slot && taken.has(it.slot)) && st(it.id) !== 'refused');
      // pieces the save is known to take first (safe, or added to the wardrobe), then the rest
      const sure = c.filter(it => ['safe', 'added'].includes(st(it.id)));
      if (sure.length) c = sure;
      else if (!exp) { const calm = c.filter(it => st(it.id) !== 'experimental'); if (calm.length) c = calm; }
      for (const tier of [0, 1, 2]) { const x = c.filter(it => tierOf(it) === tier); if (x.length) { c = x; break; } }
      const with3d = c.filter(it => it.m3d);
      if (with3d.length) c = with3d;
      if (family && g !== 'hair') {
        const same = c.filter(it => it.colour?.family === family), calm = c.filter(it => NEUTRAL.includes(it.colour?.family));
        c = same.length ? same : calm.length ? calm : c;
      }
      return c.length ? c[Math.floor(rnd() * c.length)] : null;
    };
    let family = null;
    if (opts.sameColour) {
      const lead = ['tops', 'full', 'bottoms', 'shoes'].find(g => roll.has(g) && groups[g].length);
      family = lead ? choose(lead, null)?.colour?.family || null : null;
    }
    const picked = [];
    for (const g of ROLL_KEYS) {
      if (!roll.has(g)) continue;
      if (all && ODDS[g] !== undefined && rnd() >= ODDS[g]) continue;    // this time without one
      const it = choose(g, family);
      if (!it) continue;
      picked.push(piece(it.id));
      if (it.slot) taken.add(it.slot);
    }
    if (!picked.length && kept.length === o.pieces.length) { toast('Nothing fits these choices. Try fewer limits.'); return false; }
    const next = {...clone(o), who: w, pieces: [...kept, ...picked]};
    const ok = ctx.builder?.apply ? ctx.builder.apply({type: 'load', who: w, outfit: next}) : !!store?.commit(next, {who: w, label: 'Randomised'});
    if (ok) emit('announce', {text: picked.length === 1 ? 'Randomised: 1 piece changed.' : `Randomised: ${picked.length} pieces changed.`});
    return !!ok;
  }
  // Randomise's choices, kept in the page's preferences
  const ROLL_DEFAULT = {locked: [], sameColour: false, owned: false, experimental: false, keepHair: true};
  const prefRoll = () => { const p = ctx.prefs?.get('looks.roll', null); return p && typeof p === 'object' ? {...ROLL_DEFAULT, ...p, locked: Array.isArray(p.locked) ? p.locked : []} : {...ROLL_DEFAULT}; };
  const setRoll = patch => ctx.prefs?.set('looks.roll', {...prefRoll(), ...patch});

  // ---- pictures (viewer.renderTo)
  const sameAsDraft = (o, w) => { const d = store?.outfit(w); return !!d && d.pieces.map(p => p.id).sort().join() === o.pieces.map(p => p.id).sort().join(); };
  // a PNG blob -> a small WebP (else PNG) data URL, cover-fitted
  async function shrink(blob) {
    if (!blob || typeof createImageBitmap !== 'function' || typeof document === 'undefined') return null;
    try {
      const bmp = await createImageBitmap(blob), c = document.createElement('canvas');
      c.width = THUMB.w; c.height = THUMB.h;
      const g = c.getContext('2d'), s = Math.max(THUMB.w / bmp.width, THUMB.h / bmp.height);
      g.drawImage(bmp, (THUMB.w - bmp.width * s) / 2, (THUMB.h - bmp.height * s) / 2, bmp.width * s, bmp.height * s);
      bmp.close?.();
      const url = c.toDataURL('image/webp', 0.82);
      return url.startsWith('data:image/webp') ? url : c.toDataURL('image/png');
    } catch { return null; }
  }
  // viewer work, one job at a time (a job that fails gives null)
  const job = fn => (queue = queue.then(() => (alive ? fn() : null)).catch(() => null));
  // the stage as a picture; with pieces: dressed in them first (the caller puts the draft back)
  async function render(pcs, w = THUMB.w * 2, h = THUMB.h * 2) {
    const v = ctx.viewer;
    if (!v?.renderTo) return null;
    if (pcs) await v.dress(pcs);
    return v.renderTo(w, h, {transparent: true, scale: 1});
  }
  const snap = pcs => job(async () => shrink(await render(pcs)));
  const putBack = () => ctx.viewer?.dress?.(store?.outfit(who()).pieces || []);
  // after a look is worn: its picture once the stage has drawn it (viewer:progress reaching its total), if the draft is
  // still that look
  function afterDress(l) {
    if (!bus) return;
    let stop = null, timer = null;
    const done = () => { stop?.(); clearTimeout(timer); };
    stop = bus.on('viewer:progress', d => {
      if (!(d && d.loaded >= d.total)) return;
      done();
      if (!sameAsDraft(l.outfit, l.who)) return;
      snap(null).then(url => { if (url) { thumbs.set(l.id, url); draw(); } });
    });
    timer = setTimeout(done, 8000);
    offs.push(done);
  }
  // "Make pictures": the section's shown looks without one, dressed and rendered in turn, then the draft back on
  async function makePictures(looks) {
    const todo = looks.filter(l => !l.thumb && !thumbs.has(l.id)).slice(0, PICTURES_AT_ONCE);
    if (!todo.length || view.busy) return 0;
    let n = 0;
    view.busy = 'pictures';
    draw();
    for (const l of todo) {
      if (!alive || view.busy !== 'pictures') break;
      setStatus(`Making pictures: ${n + 1} of ${todo.length}`);
      const url = await job(async () => shrink(await render(l.outfit.pieces)));
      if (url) { thumbs.set(l.id, url); n++; }
      else if (n === 0) break;                          // no picture at all: the 3D view isn't there
    }
    await job(async () => putBack());
    view.busy = '';
    setStatus(n ? (n === 1 ? 'Made 1 picture.' : `Made ${n} pictures.`) : 'Pictures need the 3D view, which isn’t ready yet.');
    draw();
    return n;
  }

  // ---- Compare
  // two outfits' difference: from a to b
  function diffOf(a, b) {
    const was = new Map((a?.pieces || []).map(p => [p.id, p])), is = new Map((b?.pieces || []).map(p => [p.id, p]));
    return {added: [...is.keys()].filter(id => !was.has(id)), removed: [...was.keys()].filter(id => !is.has(id)),
      changed: [...is.values()].filter(p => was.has(p.id) && (was.get(p.id).state || null) !== (p.state || null)).map(p => ({id: p.id, from: was.get(p.id).state, to: p.state}))};
  }
  // compare(mode): open Compare ('split' side by side, 'wipe' one over the other) or close it (null); the store's
  // ui.compare says which while it is open
  function compare(mode, {a = null, b = null} = {}) {
    const m = mode === 'split' || mode === 'wipe' ? mode : null;
    if (store) store.set({ui: {...store.get().ui, compare: m}});
    if (!m) { closeCompare(); return; }
    openCompare(m, a, b);
  }

  // ---- drawing (mount)
  const name = id => {
    const it = ctx.data?.item?.(id, who());
    return it?.name || names.get(id) || '';
  };
  const names = new Map();
  let namesAsked = false;
  // garment names for the rows that show them: data.names(), else the catalogue's readable names (once)
  // (the rail and Compare are drawn again when names arrived)
  const asked = new Set();
  async function needNames(ids) {
    const miss = ids.filter(id => !name(id) && !asked.has(id));
    if (!miss.length) return;
    miss.forEach(id => asked.add(id));
    const before = names.size;
    try { Object.entries(await ctx.data?.names?.(miss, who()) || {}).forEach(([k, v]) => v && names.set(k, String(v))); } catch { /* no names */ }
    if (!namesAsked && miss.some(id => !name(id)) && typeof host.api === 'function') {
      namesAsked = true;
      try { for (const g of (await host.api('/api/garments'))?.garments || []) if (g.readable && !names.has(g.id)) names.set(g.id, g.readable); } catch { /* no names */ }
    }
    if (names.size !== before && alive) { draw(); drawCompare(); }
  }
  // a piece nobody has named yet says so in the page's language (1.60.0: no raw codes; it sits in data-no-i18n)
  const pieceName = id => { const n = name(id); return esc(n || t('Piece (no name yet)')); };
  const countText = n => (n === 1 ? '1 piece' : `${n} pieces`);
  const mb = b => `${(b / 1048576).toFixed(1)} MB`;

  function picHtml(l) {
    const url = l.thumb?.url || thumbs.get(l.id);
    return `<span class="wdx-lk-pic">${url && SAFE_URL.test(url) ? `<img src="${esc(url)}" alt="" decoding="async" loading="lazy">` : SILHOUETTE}</span>`;
  }
  function cardHtml(l, sec) {
    const fav = isFavourite('look', l.id), isMine = l.source === 'mine' && sec === 'mine';
    // game text and the player's own names are never translated; ours ("Wearing now", "Outfit slot 3") are
    const nm = !l.name ? '<span>Untitled look</span>' : l.game || l.source === 'mine' ? `<span data-no-i18n>${esc(l.name)}</span>` : `<span>${esc(l.name)}</span>`;
    const tags = l.tags.filter(k => k !== 'story').map(k => `<span class="wdx-lk-tag">${esc(STYLE_TAGS.find(x => x[0] === k)[1])}</span>`).join('');
    const editing = view.rename === l.id;
    return `<li class="wdx-lk-card" data-wdx-lk-id="${esc(l.id)}"${isMine ? ' draggable="true"' : ''}>
      ${editing ? `<form class="wdx-lk-rename" data-wdx-lk-rename="${esc(l.id)}">${picHtml(l)}<label class="wdx-lk-field"><span class="vh">New name</span><input type="text" maxlength="60" value="${esc(l.name)}" data-wdx-lk-newname data-no-i18n></label>
        <span class="wdx-lk-row"><button type="submit" class="btn small primary">Rename</button><button type="button" class="btn small quiet" data-wdx-lk-act="rename-cancel">Cancel</button></span></form>`
    : `<button type="button" class="wdx-lk-wear" data-wdx-lk-act="wear" title="Wear this look">${picHtml(l)}<span class="wdx-lk-txt"><span class="wdx-lk-name">${nm}</span>
        <span class="wdx-lk-meta"><span>${countText(l.outfit.pieces.length)}</span>${l.hd ? `<span>HD ${mb(l.hd.bytes)}</span>` : ''}</span>${tags ? `<span class="wdx-lk-tags">${tags}</span>` : ''}</span></button>
      <span class="wdx-lk-tools">
        <button type="button" class="wdx-lk-tool" data-wdx-lk-act="fav" aria-pressed="${fav}" title="${fav ? 'Remove from favourites' : 'Add to favourites'}">${ICON('heart')}<span class="vh">Favourite</span></button>
        <button type="button" class="wdx-lk-tool" data-wdx-lk-act="compare" title="Compare with what you’re wearing">${ICON('pair')}<span class="vh">Compare</span></button>
        ${canHd(l, sec) ? `<button type="button" class="wdx-lk-tool" data-wdx-lk-act="hd" aria-pressed="${view.hdLook === l.id}" title="${view.hdLook === l.id ? 'Back to your outfit' : 'Show the whole look in high detail'}">${ICON('cube')}<span class="vh">${view.hdLook === l.id ? 'Back to your outfit' : 'Show the whole look in high detail'}</span></button>` : ''}
        ${isMine ? `<button type="button" class="wdx-lk-tool" data-wdx-lk-act="more-tools" aria-expanded="${view.more === l.id}" title="More actions">${ICON('sliders')}<span class="vh">More actions</span></button>` : ''}
      </span>
      ${isMine && view.more === l.id ? `<span class="wdx-lk-row wdx-lk-moretools">
        <button type="button" class="btn small quiet" data-wdx-lk-act="rename">${ICON('tag')}<span>Rename</span></button>
        <button type="button" class="btn small quiet" data-wdx-lk-act="dup">${ICON('copy')}<span>Duplicate</span></button>
        <button type="button" class="btn small quiet" data-wdx-lk-act="delete">${ICON('trash')}<span>Delete</span></button></span>` : ''}`}
    </li>`;
  }
  // a story look the stage can show whole, from the game's own model of it (HD, its size on the card)
  const canHd = (l, sec) => sec === 'story' && !!l.hd && !!l.gameOutfit && typeof ctx.viewer?.showLook === 'function';
  async function showHd(l) {
    if (!l) return;
    if (view.hdLook === l.id) { view.hdLook = null; await ctx.viewer.showLook(null); setStatus(''); draw(); return; }
    setStatus('Loading the whole look in high detail…');
    const ok = await ctx.viewer.showLook(l, {hd: true}).catch(() => false);
    view.hdLook = ok ? l.id : null;
    setStatus(ok ? 'Showing the whole story look. Put anything on to go back to your outfit.' : 'This look has no high detail model.');
    if (ok) emit('announce', {text: 'Showing the whole story look.'});
    draw();
  }
  function itemHtml(id) {
    const fav = isFavourite('item', id), th = ctx.data?.thumb?.(id, who());
    const pic = th?.url && SAFE_URL.test(th.url) ? `<img src="${esc(th.url)}" alt="" decoding="async" loading="lazy">`
      : th?.sheet && SAFE_URL.test(th.sheet) && th.sw > 0 && th.sh > 0 && th.w > 0 && th.h > 0
        ? `<span class="wdx-lk-sprite" style="background-image:url('${esc(th.sheet)}');background-size:${(th.sw / th.w) * 100}% ${(th.sh / th.h) * 100}%;background-position:${th.sw > th.w ? (th.x / (th.sw - th.w)) * 100 : 0}% ${th.sh > th.h ? (th.y / (th.sh - th.h)) * 100 : 0}%"></span>`
        : ICON('hanger');
    return `<li class="wdx-lk-item" data-wdx-lk-item="${esc(id)}"><button type="button" class="wdx-lk-try" data-wdx-lk-act="try" title="Put it on"><span class="wdx-lk-ipic">${pic}</span><span class="wdx-lk-iname" data-no-i18n dir="auto">${pieceName(id)}</span></button>
      <button type="button" class="wdx-lk-tool" data-wdx-lk-act="ifav" aria-pressed="${fav}" title="${fav ? 'Remove from favourites' : 'Add to favourites'}">${ICON('heart')}<span class="vh">Favourite</span></button></li>`;
  }
  const empty = {story: 'No story looks for this character yet.', save: 'Open a save to see its outfits here.', mine: 'Nothing saved yet. Dress up, then press Save this look.',
    favs: 'Press the heart on a look or a piece to keep it here.', recent: 'Looks and pieces you try show up here.'};

  // ---- the favourites file (ui/favpieces.js): favourites stay in this browser, so they are carried as a file or text
  const FP = () => globalThis.SGFavPieces || null;
  function backupHtml() {
    if (!FP()) return '';
    return `<details class="wdx-lk-backup" ${view.backup ? 'open' : ''}><summary data-wdx-lk-act="backup">${ICON('download')}<span>Back up or move favourites</span></summary>
      <p class="wdx-lk-note">Favourites stay in this browser. Keep a copy, or move them to another computer or browser.</p>
      <span class="wdx-lk-row"><button type="button" class="btn small quiet" data-wdx-lk-act="fav-file">${ICON('download')}<span>Download favourites</span></button>
        <button type="button" class="btn small quiet" data-wdx-lk-act="fav-copy">${ICON('copy')}<span>Copy favourites</span></button>
        <label class="btn small quiet">${ICON('upload')}<span>Open a favourites file</span><input type="file" accept=".json,application/json" class="vh" data-wdx-lk-favfile></label></span>
      <label class="wdx-lk-field"><span>Paste favourites here</span><textarea rows="2" spellcheck="false" data-wdx-lk-favtext data-no-i18n></textarea></label>
      <span class="wdx-lk-row"><button type="button" class="btn small" data-wdx-lk-act="fav-import">${ICON('upload')}<span>Import favourites</span></button></span>
    </details>`;
  }
  function favFile() {
    const F = FP();
    if (!F || typeof document === 'undefined') return;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([F.exportText(local())], {type: 'application/json'}));
    a.download = F.fileName(); a.className = 'vh';
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    toast('Favourites file saved to your downloads.', 'ok');
  }
  function favCopy() {
    const F = FP();
    if (!F) return;
    const text = F.exportText(local());
    const fail = () => toast('Couldn’t copy the favourites. Use Download favourites instead.', 'error');
    const done = () => toast('Favourites copied. Paste them into Save Garage on another computer or browser.', 'ok');
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) navigator.clipboard.writeText(text).then(done, fail); else fail();
  }
  // add a file's or a pasted text's favourites to this browser's (the result, for the tests)
  function favImport(text) {
    const F = FP();
    if (!F) return null;
    const r = F.importText(local(), text);
    if (!r.ok) toast(r.code === 'fav_room' ? 'This browser has no room left for more favourites.' : 'That isn’t a Save Garage favourites file.', 'error');
    else if (!r.pieces && !r.looks) toast('Nothing new to import: you have these favourites already.');
    else {
      const n = r.pieces + r.looks;
      toast(n === 1 ? 'Imported 1 favourite.' : `Imported ${n} favourites.`, 'ok');
      const box = body?.querySelector('[data-wdx-lk-favtext]');
      if (box) box.value = '';
      told('', true);
    }
    draw();
    return r;
  }

  async function sectionHtml(sec) {
    const w = who();
    let looks = await list(sec, w);
    const total = looks.length;
    let top = '';
    if (sec === 'story' || sec === 'mine') {
      top += `<label class="wdx-lk-field wdx-lk-find"><span class="vh">Find a look</span><input type="search" placeholder="Find a look" value="${esc(view.q)}" data-wdx-lk-q></label>`;
      const q = view.q.trim().toLowerCase();
      if (q) looks = looks.filter(l => l.name.toLowerCase().includes(q) || t(l.name).toLowerCase().includes(q));
    }
    if (sec === 'mine' && total) {
      const used = STYLE_TAGS.filter(([k]) => looks.some(l => l.tags.includes(k)));
      if (used.length) top += `<div class="wdx-lk-chips" role="group" aria-label="Style tags">${used.map(([k, lb]) => `<button type="button" class="wdx-lk-chip" data-wdx-lk-tag="${k}" aria-pressed="${view.tag === k}">${esc(lb)}</button>`).join('')}</div>`;
      if (view.tag) looks = looks.filter(l => l.tags.includes(view.tag));
    }
    if (sec === 'mine' && view.removed) top += `<p class="wdx-lk-undo" role="status"><span>Look deleted.</span> <button type="button" class="btn small quiet" data-wdx-lk-act="undo-delete">Undo</button></p>`;
    if ((sec === 'story' || sec === 'save') && looks.length && ctx.viewer?.renderTo) {
      const need = looks.slice(0, view.shown).some(l => !l.thumb && !thumbs.has(l.id));
      if (need || view.busy === 'pictures') top += `<button type="button" class="btn small quiet wdx-lk-pics" data-wdx-lk-act="${view.busy === 'pictures' ? 'stop-pictures' : 'pictures'}">${ICON('image')}<span>${view.busy === 'pictures' ? 'Stop making pictures' : 'Make pictures'}</span></button>`;
    }
    let items = '';
    if (sec === 'favs' || sec === 'recent') {
      const ids = (sec === 'favs' ? favourites('item', w) : recent(w)).slice(0, sec === 'favs' ? FAVS_MAX : RECENT_MAX);
      if (ids.length) {
        needNames(ids);
        items = `<h4 class="wdx-lk-sub">${sec === 'favs' ? 'Pieces' : 'Pieces you tried'}</h4><ul class="wdx-lk-items" data-wdx-rove="lk-items-${sec}">${ids.map(itemHtml).join('')}</ul>`;
      }
      if (looks.length) top += `<h4 class="wdx-lk-sub">${sec === 'favs' ? 'Looks' : 'Looks you wore'}</h4>`;
    }

    const shown = looks.slice(0, view.shown);
    const listHtml = shown.length ? `<ul class="wdx-lk-cards" data-wdx-lk-list="${sec}" data-wdx-rove="lk-${sec}">${shown.map(l => cardHtml(l, sec)).join('')}</ul>` : '';
    const more = looks.length > shown.length ? `<button type="button" class="btn small quiet wdx-lk-more" data-wdx-lk-act="more">Show more (${looks.length - shown.length} left)</button>` : '';
    const none = !shown.length && !items ? `<p class="wdx-lk-empty">${view.q && total ? 'No look matches that.' : esc(empty[sec])}</p>` : '';
    return {html: top + listHtml + more + items + none + (sec === 'favs' ? backupHtml() : ''), count: total + (sec === 'favs' ? favourites('item', w).length : 0)};
  }

  function actionsHtml() {
    const draftEmpty = !(store?.outfit(who()).pieces.length);
    return `<div class="wdx-lk-acts" role="toolbar" aria-label="Looks" data-wdx-rove="lk-acts">
      <button type="button" class="btn small" data-wdx-lk-act="save-open" aria-expanded="${view.panel === 'save'}" ${draftEmpty ? 'disabled title="Put something on first."' : ''}>${ICON('plus')}<span>Save this look</span></button>
      <span class="wdx-lk-split">
        <button type="button" class="btn small" data-wdx-lk-act="roll">${ICON('sparkles')}<span>Randomise</span></button><button type="button" class="btn small wdx-lk-caret" data-wdx-lk-act="roll-open" aria-expanded="${view.panel === 'roll'}" aria-controls="wdx-lk-panel" title="Randomise options">${ICON('chevron-down')}<span class="vh">Randomise options</span></button>
      </span>
      <button type="button" class="btn small" data-wdx-lk-act="compare-save">${ICON('pair')}<span>Compare</span></button>
    </div>`;
  }
  function panelHtml() {
    if (view.panel === 'save') {
      return `<form class="wdx-lk-panel" id="wdx-lk-panel" data-wdx-lk-form>
        <label class="wdx-lk-field"><span>Name</span><input type="text" maxlength="60" required data-wdx-lk-name data-no-i18n value="${esc(t('Look {0}', mine().filter(l => l.who === who()).length + 1))}"></label>
        <fieldset class="wdx-lk-set"><legend>Style tags</legend><div class="wdx-lk-chips">${STYLE_TAGS.map(([k, lb]) => `<label class="wdx-lk-chip"><input type="checkbox" value="${k}" data-wdx-lk-newtag><span>${esc(lb)}</span></label>`).join('')}</div></fieldset>
        <span class="wdx-lk-row"><button type="submit" class="btn small primary">Save look</button><button type="button" class="btn small quiet" data-wdx-lk-act="panel-close">Cancel</button></span>
      </form>`;
    }
    if (view.panel === 'roll') {
      const p = prefRoll(), exp = !!host.experimental?.();
      return `<div class="wdx-lk-panel" id="wdx-lk-panel" role="group" aria-label="Randomise options">
        <fieldset class="wdx-lk-set"><legend>Roll these</legend><div class="wdx-lk-chips">${ROLL.map(([k, lb]) => `<label class="wdx-lk-chip"><input type="checkbox" data-wdx-lk-roll="${k}" ${p.locked.includes(k) || (k === 'hair' && p.keepHair) ? '' : 'checked'}><span>${esc(lb)}</span></label>`).join('')}</div>
          <p class="wdx-lk-note">Pinned pieces always stay on.</p></fieldset>
        <label class="wdx-lk-check"><input type="checkbox" data-wdx-lk-opt="sameColour" ${p.sameColour ? 'checked' : ''}><span>Same colour family</span></label>
        <label class="wdx-lk-check"><input type="checkbox" data-wdx-lk-opt="owned" ${p.owned ? 'checked' : ''}><span>Only pieces this save owns</span></label>
        <label class="wdx-lk-check"><input type="checkbox" data-wdx-lk-opt="experimental" ${p.experimental && exp ? 'checked' : ''} ${exp ? '' : 'disabled'}><span>Include experimental pieces</span></label>
        ${exp ? '' : '<p class="wdx-lk-note">Turn on Experimental options in the Wardrobe to include pieces from other characters.</p>'}
        <span class="wdx-lk-row"><button type="button" class="btn small primary" data-wdx-lk-act="roll">${ICON('sparkles')}<span>Randomise</span></button></span>
      </div>`;
    }
    return '';
  }

  let drawing = 0;
  // the rail again (the open section's list is read fresh); focus stays where it was
  async function draw() {
    if (!body || !alive) return;
    const n = ++drawing, act = typeof document !== 'undefined' ? document.activeElement : null;
    const keep = act && body.contains(act) ? focusKey(act) : null;
    const counts = {};
    const sec = view.open;
    let inner = '';
    if (sec) { const s = await sectionHtml(sec); inner = s.html; counts[sec] = s.count; }
    if (n !== drawing || !body) return;
    body.innerHTML = `${actionsHtml()}${panelHtml()}<p class="wdx-lk-status" role="status" data-wdx-lk-status>${esc(view.status || '')}</p>
      ${SOURCES.map(([k, lb]) => `<section class="wdx-lk-sec" data-wdx-lk-sec="${k}">
        <h3 class="wdx-lk-h"><button type="button" class="wdx-lk-head" data-wdx-lk-act="open" aria-expanded="${sec === k}" aria-controls="wdx-lk-${k}">${ICON(sec === k ? 'chevron-down' : 'chevron-right')}<span class="wdx-lk-si">${ICON(SOURCE_ICONS[k] || 'list')}</span><span>${esc(lb)}</span>${counts[k] ? `<span class="wdx-lk-count">${counts[k]}</span>` : ''}</button></h3>
        <div class="wdx-lk-list" id="wdx-lk-${k}" ${sec === k ? '' : 'hidden'}>${sec === k ? inner : ''}</div>
      </section>`).join('')}`;
    if (keep) { const x = body.querySelector(keep); if (x) { x.focus({preventScroll: true}); if (x.matches('input[type="search"], input[type="text"]')) { const v = x.value.length; try { x.setSelectionRange(v, v); } catch { /* not a text box */ } } } }
  }
  function focusKey(x) {
    const id = x.closest('[data-wdx-lk-id]')?.dataset.wdxLkId, item = x.closest('[data-wdx-lk-item]')?.dataset.wdxLkItem;
    const sel = ['data-wdx-lk-act', 'data-wdx-lk-q', 'data-wdx-lk-tag', 'data-wdx-lk-opt', 'data-wdx-lk-roll', 'data-wdx-lk-name', 'data-wdx-lk-newname']
      .map(a => (x.hasAttribute(a) ? `[${a}${x.getAttribute(a) ? `="${CSS.escape(x.getAttribute(a))}"` : ''}]` : '')).find(Boolean);
    if (!sel) return null;
    const sec = x.closest('[data-wdx-lk-sec]')?.dataset.wdxLkSec;
    return `${sec ? `[data-wdx-lk-sec="${sec}"] ` : ''}${id ? `[data-wdx-lk-id="${CSS.escape(id)}"] ` : ''}${item ? `[data-wdx-lk-item="${CSS.escape(item)}"] ` : ''}${sel}`;
  }
  function setStatus(text) {
    view.status = text || '';
    const s = body?.querySelector('[data-wdx-lk-status]');
    if (s) s.textContent = view.status;
  }

  async function lookOf(node) {
    const id = node.closest('[data-wdx-lk-id]')?.dataset.wdxLkId;
    if (!id) return null;
    const src = node.closest('[data-wdx-lk-sec]')?.dataset.wdxLkSec || 'mine';
    return (await list(src)).find(l => l.id === id) || find(id);
  }
  async function onClick(e) {
    const b = e.target.closest?.('[data-wdx-lk-act], [data-wdx-lk-tag]');
    if (!b || !body?.contains(b) || b.disabled) return;
    if (b.dataset.wdxLkTag !== undefined) { view.tag = view.tag === b.dataset.wdxLkTag ? '' : b.dataset.wdxLkTag; draw(); return; }
    const a = b.dataset.wdxLkAct;
    if (a === 'backup') { view.backup = !b.closest('details')?.open; return; }
    if (a === 'open') {
      const k = b.closest('[data-wdx-lk-sec]').dataset.wdxLkSec;
      view.open = view.open === k ? null : k; view.q = ''; view.tag = ''; view.shown = PAGE; view.rename = null;
      ctx.prefs?.set('looks.open', view.open || '');
      draw();
    } else if (a === 'wear') wear(await lookOf(b));
    else if (a === 'fav') { const l = await lookOf(b); if (l) favourite('look', l, !isFavourite('look', l.id)); }
    else if (a === 'compare') { const l = await lookOf(b); if (l) compare(prefCmp(), {a: l}); }
    else if (a === 'hd') showHd(await lookOf(b));
    else if (a === 'more-tools') { const id = b.closest('[data-wdx-lk-id]').dataset.wdxLkId; view.more = view.more === id ? null : id; draw(); }
    else if (a === 'rename') { view.more = null; view.rename = b.closest('[data-wdx-lk-id]').dataset.wdxLkId; await draw(); body.querySelector('[data-wdx-lk-newname]')?.select(); }
    else if (a === 'rename-cancel') { view.rename = null; draw(); }
    else if (a === 'dup') duplicateLook(b.closest('[data-wdx-lk-id]').dataset.wdxLkId);
    else if (a === 'delete') removeLook(b.closest('[data-wdx-lk-id]').dataset.wdxLkId);
    else if (a === 'undo-delete') restoreRemoved();
    else if (a === 'more') { view.shown += PAGE; draw(); }
    else if (a === 'pictures') makePictures((await list(view.open)).slice(0, view.shown));
    else if (a === 'stop-pictures') view.busy = 'stopping';
    else if (a === 'try') { const id = b.closest('[data-wdx-lk-item]').dataset.wdxLkItem; emit('item:try', {id, who: who()}); }
    else if (a === 'ifav') { const id = b.closest('[data-wdx-lk-item]').dataset.wdxLkItem, on = !isFavourite('item', id); favourite('item', id, on); told(id, on); emit('announce', {text: on ? 'Added to favourites.' : 'Removed from favourites.'}); }
    else if (a === 'fav-file') favFile();
    else if (a === 'fav-copy') favCopy();
    else if (a === 'fav-import') favImport(body.querySelector('[data-wdx-lk-favtext]')?.value || '');
    else if (a === 'save-open' || a === 'roll-open') { const p = a === 'save-open' ? 'save' : 'roll'; view.panel = view.panel === p ? null : p; await draw(); body.querySelector(p === 'save' ? '[data-wdx-lk-name]' : '[data-wdx-lk-roll]')?.focus(); }
    else if (a === 'panel-close') { view.panel = null; draw(); }
    else if (a === 'roll') { const p = prefRoll(); randomise({sameColour: p.sameColour, owned: p.owned, experimental: p.experimental, keepHair: p.keepHair}); }
    else if (a === 'compare-save') compare(prefCmp());
  }
  function onChange(e) {
    const x = e.target;
    if (x.dataset?.wdxLkRoll) {
      const k = x.dataset.wdxLkRoll, p = prefRoll();
      if (k === 'hair') setRoll({keepHair: !x.checked, locked: p.locked.filter(y => y !== 'hair')});
      else setRoll({locked: x.checked ? p.locked.filter(y => y !== k) : [...new Set([...p.locked, k])]});
    } else if (x.dataset?.wdxLkOpt) setRoll({[x.dataset.wdxLkOpt]: x.checked});
    else if (x.dataset?.wdxLkFavfile !== undefined && x.files?.[0]) {
      const f = x.files[0];
      x.value = '';
      if (f.size > 512 * 1024) { toast('That isn’t a Save Garage favourites file.', 'error'); return; }
      f.text().then(favImport, () => toast('That isn’t a Save Garage favourites file.', 'error'));
    }
  }
  let typing = null;
  function onInput(e) {
    if (e.target.dataset?.wdxLkQ === undefined) return;
    view.q = e.target.value; view.shown = PAGE;
    clearTimeout(typing);
    typing = setTimeout(draw, 150);
  }
  function onSubmit(e) {
    const f = e.target;
    if (f.dataset?.wdxLkForm !== undefined) {
      e.preventDefault();
      const nm = f.querySelector('[data-wdx-lk-name]')?.value || '', tags = [...f.querySelectorAll('[data-wdx-lk-newtag]:checked')].map(x => x.value);
      const id = saveLook(nm, {tags});
      if (id) { view.panel = null; view.open = 'mine'; ctx.prefs?.set('looks.open', 'mine'); emit('announce', {text: 'Saved to My looks.'}); draw(); }
    } else if (f.dataset?.wdxLkRename) {
      e.preventDefault();
      const id = f.dataset.wdxLkRename;
      view.rename = null;
      if (!renameLook(id, f.querySelector('[data-wdx-lk-newname]')?.value)) draw();
    }
  }
  // Alt+Up/Down moves one of My looks; Escape closes a panel
  function onKey(e) {
    if (e.key === 'Escape' && view.panel) { view.panel = null; draw(); return; }
    if (!e.altKey || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    const card = e.target.closest?.('[data-wdx-lk-sec="mine"] [data-wdx-lk-id]');
    if (!card) return;
    e.preventDefault();
    moveLook(card.dataset.wdxLkId, e.key === 'ArrowUp' ? -1 : 1);
  }
  let dragging = null;
  function onDrag(e) {
    const card = e.target.closest?.('[data-wdx-lk-sec="mine"] [data-wdx-lk-id]');
    if (e.type === 'dragstart' && card) { dragging = card.dataset.wdxLkId; e.dataTransfer?.setData('text/plain', ''); card.classList.add('wdx-lk-dragging'); }
    else if (e.type === 'dragover' && card && dragging) e.preventDefault();
    else if (e.type === 'drop' && card && dragging) {
      e.preventDefault();
      const all = mine().filter(l => l.who === who()).map(l => l.id), from = all.indexOf(dragging), to = all.indexOf(card.dataset.wdxLkId);
      if (from >= 0 && to >= 0) moveLook(dragging, to - from);
      dragging = null;
    } else if (e.type === 'dragend') { dragging = null; body?.querySelector('.wdx-lk-dragging')?.classList.remove('wdx-lk-dragging'); }
  }

  // ---- the Compare dialog (a modal <dialog> inside this region: the browser draws it above the page)
  const prefCmp = () => (ctx.prefs?.get('looks.compare', 'split') === 'wipe' ? 'wipe' : 'split');
  let dlg = null, cmpRun = 0;
  async function choices() {
    const w = who(), out = [{key: 'draft', label: t('What you’re wearing here'), outfit: store?.outfit(w)}];
    const saved = store?.get().saved?.[w];
    if (saved?.pieces?.length) out.push({key: 'saved', label: t('The save’s outfit'), outfit: saved});
    for (const s of ['save', 'mine', 'favs']) {
      for (const l of await list(s, w)) if (!out.some(x => x.key === l.id)) out.push({key: l.id, label: l.game || s === 'mine' || s === 'favs' ? l.name || t('Untitled look') : t(l.name), outfit: l.outfit, look: l});
    }
    return out;
  }
  async function openCompare(mode, a, b) {
    if (!el || typeof document === 'undefined') return;
    const opts = await choices();
    if (a && !opts.some(x => x.key === a.id)) opts.push({key: a.id, label: a.game ? a.name : t(a.name || 'Untitled look'), outfit: a.outfit, look: a});
    const first = a ? a.id : (opts.find(x => x.key === 'saved') || opts.find(x => x.key === `save:${who()}:now`) || opts[1] || opts[0]).key;
    view.cmp = {mode, a: first, b: b ? b.id : 'draft', opts};
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.className = 'wdx-cmp';
      dlg.setAttribute('aria-labelledby', 'wdx-cmp-title');
      el.append(dlg);
      dlg.addEventListener('close', () => { if (store?.get().ui.compare) store.set({ui: {...store.get().ui, compare: null}}); view.cmp = null; });
      dlg.addEventListener('click', onCmpClick);
      dlg.addEventListener('change', onCmpChange);
      dlg.addEventListener('input', onCmpInput);
    }
    drawCompare();
    if (!dlg.open) { try { dlg.showModal(); } catch { dlg.setAttribute('open', ''); } }
    shoot();
  }
  function closeCompare() {
    cmpRun++;
    if (dlg?.open) dlg.close();
  }
  const optHtml = (sel) => view.cmp.opts.map(o => `<option value="${esc(o.key)}" ${o.key === sel ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
  function diffHtml() {
    const c = view.cmp, A = c.opts.find(o => o.key === c.a), B = c.opts.find(o => o.key === c.b);
    if (!A || !B) return '';
    const d = diffOf(A.outfit, B.outfit), ids = [...d.added, ...d.removed, ...d.changed.map(x => x.id)];
    needNames(ids);
    const row = (h, list) => (list.length ? `<div class="wdx-cmp-d"><h4>${h}</h4><ul>${list.map(id => `<li data-no-i18n dir="auto">${pieceName(id)}</li>`).join('')}</ul></div>` : '');
    if (!ids.length) return '<p class="wdx-cmp-same">The two looks have the same pieces.</p>';
    return `<p class="vh">From the first look to the second:</p>${row('Put on', d.added)}${row('Taken off', d.removed)}${row('Worn another way', d.changed.map(x => x.id))}`;
  }
  function drawCompare() {
    const c = view.cmp;
    if (!dlg || !c) return;
    const pics = c.pics || {};
    const pic = k => (pics[k] ? `<img src="${esc(pics[k])}" alt="">` : `<span class="wdx-cmp-ph">${SILHOUETTE}</span>`);
    dlg.innerHTML = `<div class="wdx-cmp-in">
      <header class="wdx-cmp-top"><h2 id="wdx-cmp-title">Compare looks</h2>
        <div class="wdx-cmp-modes" role="group" aria-label="How to compare">
          <button type="button" class="wdx-lk-chip" data-wdx-cmp-mode="split" aria-pressed="${c.mode === 'split'}">Side by side</button>
          <button type="button" class="wdx-lk-chip" data-wdx-cmp-mode="wipe" aria-pressed="${c.mode === 'wipe'}">Wipe</button>
        </div>
        <button type="button" class="btn small quiet" data-wdx-cmp-close>${ICON('x')}<span>Close</span></button></header>
      <div class="wdx-cmp-pick">
        <label class="wdx-lk-field"><span>First look</span><select data-wdx-cmp-pick="a" data-no-i18n>${optHtml(c.a)}</select></label>
        <label class="wdx-lk-field"><span>Second look</span><select data-wdx-cmp-pick="b" data-no-i18n>${optHtml(c.b)}</select></label>
      </div>
      ${c.mode === 'wipe'
    ? `<div class="wdx-cmp-wipe" dir="ltr" style="--wdx-wipe:${c.wipe ?? 50}%"><div class="wdx-cmp-pic">${pic('a')}</div><div class="wdx-cmp-pic wdx-cmp-over">${pic('b')}</div></div>
        <label class="wdx-cmp-slider" dir="ltr"><span class="vh">Wipe position</span><input type="range" min="0" max="100" value="${c.wipe ?? 50}" data-wdx-cmp-wipe></label>`
    : `<div class="wdx-cmp-split"><figure><div class="wdx-cmp-pic">${pic('a')}</div><figcaption>First look</figcaption></figure><figure><div class="wdx-cmp-pic">${pic('b')}</div><figcaption>Second look</figcaption></figure></div>`}
      <p class="wdx-cmp-msg" role="status">${esc(c.msg || '')}</p>
      <div class="wdx-cmp-diff">${diffHtml()}</div>
      <div class="wdx-lk-row wdx-cmp-foot"><button type="button" class="btn small" data-wdx-cmp-wear="a">Wear the first look</button><button type="button" class="btn small" data-wdx-cmp-wear="b">Wear the second look</button></div>
    </div>`;
  }
  // both pictures: each look dressed and rendered in turn, then the draft back on the stage
  async function shoot() {
    const c = view.cmp, run = ++cmpRun;
    if (!c) return;
    const A = c.opts.find(o => o.key === c.a), B = c.opts.find(o => o.key === c.b);
    if (!ctx.viewer?.renderTo || !A || !B) return;
    c.msg = t('Making the pictures…'); drawCompare();
    const out = {};
    for (const [k, o] of [['a', A], ['b', B]]) {
      const blob = await job(() => render(o.outfit?.pieces || [], 480, 640));
      if (run !== cmpRun) return;
      out[k] = blob && typeof URL !== 'undefined' ? URL.createObjectURL(blob) : null;
    }
    await job(async () => putBack());
    if (run !== cmpRun || view.cmp !== c) { Object.values(out).forEach(u => u && URL.revokeObjectURL(u)); return; }
    Object.values(c.pics || {}).forEach(u => u && URL.revokeObjectURL(u));
    c.pics = out;
    c.msg = out.a && out.b ? '' : t('The 3D view isn’t ready, so only the list of differences is shown.');
    drawCompare();
  }
  function onCmpClick(e) {
    const c = view.cmp;
    if (!c) return;
    if (e.target === dlg) { compare(null); return; }        // the backdrop
    const m = e.target.closest('[data-wdx-cmp-mode]'), w = e.target.closest('[data-wdx-cmp-wear]');
    if (e.target.closest('[data-wdx-cmp-close]')) compare(null);
    else if (m) { c.mode = m.dataset.wdxCmpMode; ctx.prefs?.set('looks.compare', c.mode); store?.set({ui: {...store.get().ui, compare: c.mode}}); drawCompare(); dlg.querySelector(`[data-wdx-cmp-mode="${c.mode}"]`)?.focus(); }
    else if (w) {
      const o = c.opts.find(x => x.key === c[w.dataset.wdxCmpWear]);
      if (o && o.key !== 'draft') { compare(null); if (o.look) wear(o.look); else emit('look:wear', {look: toLook({id: o.key, name: o.label, outfit: o.outfit}, 'save', who()), source: 'save'}); }
      else compare(null);
    }
  }
  function onCmpChange(e) {
    const p = e.target.dataset?.wdxCmpPick;
    if (!p || !view.cmp) return;
    view.cmp[p] = e.target.value;
    drawCompare();
    dlg.querySelector(`[data-wdx-cmp-pick="${p}"]`)?.focus();
    shoot();
  }
  function onCmpInput(e) {
    if (e.target.dataset?.wdxCmpWipe === undefined || !view.cmp) return;
    view.cmp.wipe = +e.target.value;
    dlg.querySelector('.wdx-cmp-wipe')?.style.setProperty('--wdx-wipe', `${view.cmp.wipe}%`);
  }

  // the rail into its region (the shell's 'looks' element); the bus is heard from here on even without a region, so
  // favourites and recents still work
  let listening = false;
  function mount(region) {
    if (bus && !listening) {
      listening = true;
      offs.push(bus.on('char:change', () => { view.q = ''; view.tag = ''; view.shown = PAGE; view.rename = null; view.hdLook = null; pool = null; closeCompare(); draw(); }));
      offs.push(bus.on('host:update', () => { const f = host.file?.() || ''; if (f !== lastFile) { lastFile = f; cache.save = {}; cache.story = {}; thumbs.clear(); } pool = null; draw(); }));
      offs.push(bus.on('item:fav', d => { if (d?.id && d.from !== NAME) favourite('item', d.id, d.on !== false, WHO.includes(d.who) ? d.who : who()); }));
      offs.push(bus.on('item:try', d => { if (d?.id) remember('item', d.id); }));
      offs.push(bus.on('outfit:change', () => {
        const b = body?.querySelector('[data-wdx-lk-act="save-open"]'), none = !(store?.outfit(who()).pieces.length);
        // the viewer's next dress() ends a whole story look
        if (view.hdLook) { view.hdLook = null; view.status = ''; draw(); } else if (b && b.disabled !== none) draw();
      }));
    }
    el = region;
    if (!el) return;
    ctx.css?.('looks.css');
    el.insertAdjacentHTML('beforeend', '<div class="wdx-looks-body" data-wdx-looks></div>');
    body = el.querySelector('[data-wdx-looks]');
    const saved = ctx.prefs?.get('looks.open', null);
    view.open = saved === '' ? null : SOURCES.some(s => s[0] === saved) ? saved : (host.file?.() ? 'save' : 'story');
    const opt = {signal: ctx.signal};
    body.addEventListener('click', onClick, opt);
    body.addEventListener('change', onChange, opt);
    body.addEventListener('input', onInput, opt);
    body.addEventListener('submit', onSubmit, opt);
    body.addEventListener('keydown', onKey, opt);
    for (const n of ['dragstart', 'dragover', 'drop', 'dragend']) body.addEventListener(n, onDrag, opt);
    if (typeof window !== 'undefined') window.addEventListener('storage', e => { if (Object.values(KEYS).includes(e.key)) draw(); }, opt);
    draw();
  }
  let lastFile = host.file?.() || '';
  function dispose() {
    alive = false;
    cmpRun++;
    for (const f of offs.splice(0)) { try { f(); } catch { /* gone */ } }
    clearTimeout(typing);
    if (dlg) { Object.values(view.cmp?.pics || {}).forEach(u => u && URL.revokeObjectURL(u)); if (dlg.open) dlg.close?.(); dlg.remove?.(); dlg = null; }
    body?.remove?.();
    body = null; el = null;
    thumbs.clear();
  }
  return {mount, list, wear, saveLook, renameLook, removeLook, favourite, isFavourite, favourites, recent, randomise, compare, dispose,
    // lane F's own (tests and the rail): not in the contract's block
    duplicateLook, moveLook, restoreRemoved, diffOf, makePictures, favImport};
}
