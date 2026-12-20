// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's catalogue (lane C; ui/wardrobe/CONTRACT.md, "data.js"): every garment a character can try, grouped
// by model with its colours, with facets and counts, thumbnails, the game's story looks, and the save's own outfits.
// It reads the per-character wardrobe manifest of the Save Garage assets (<assets>/wardrobe/<who>.json, format
// save-garage-wardrobe/1, made by tools/split_wardrobe_manifest.py: about 220 KB over the wire instead of the full
// manifest's 3 MB), else the full manifest the page has read (host.models3d()), and the engine's data through host.api.
// Nothing here writes anything, and nothing here touches the DOM.
//
// Sources, in order: 'split' (the character's wardrobe manifest), 'manifest' (the page's full manifest, read through
// host.loadModels3d() when the split isn't there: an older assets host, a test copy), 'none' (no 3D assets at all).
// While the page also has the full manifest, a garment's 3D files are taken from it (the page's viewer reads the same
// ones), so a split made before a later export still draws what the page draws.
export const NAME = 'data';
export const LANE = 'C';
export const FORMAT = 'save-garage-wardrobe/1';

// the Browse categories (keys are stable: browse.js, looks.js and the store use them); labels are English, the page
// translates them
export const CATEGORIES = Object.freeze([
  ['tops', 'Tops'], ['bottoms', 'Bottoms'], ['full', 'Full outfits'], ['shoes', 'Shoes'], ['hats', 'Hats & masks'],
  ['glasses', 'Glasses'], ['jewellery', 'Jewellery'], ['under', 'Underwear & swim'], ['hair', 'Hair'], ['other', 'Other']]);
// the facets query() filters and counts by: [key, kind, values]
export const FACETS = Object.freeze([
  ['colour', 'many', ['black', 'white', 'grey', 'red', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink', 'brown', 'beige', 'metal', 'multi']],
  ['fits', 'many', ['own', 'kit', 'npc', 'story']],   // own wardrobe, try-on kit (experimental), worn only by others, story piece
  ['owned', 'bool', null],                            // in this save's wardrobe
  ['hd', 'bool', null],                               // has a high-detail model
  ['isNew', 'bool', null]]);                          // new in this version of the assets
export const SORTS = Object.freeze(['relevance', 'name', 'colour', 'recent']);
// the subcategories: [category, key, English label, garment type prefixes]. A garment's type (the game's model name,
// tshirtcrewneck, bootscombat...) belongs to the row with its longest matching prefix. The same table is SUBS in
// tools/split_wardrobe_manifest.py (tests/test_wardrobe3d_data.py checks they agree).
export const SUBS = Object.freeze([
  ['tops', 'tshirt', 'T-shirts', ['tshirt', 'basetops']], ['tops', 'tank', 'Tank tops', ['tanktop']],
  ['tops', 'shirt', 'Shirts', ['shirt']], ['tops', 'sweat', 'Sweatshirts', ['sweatshirt']], ['tops', 'hoodie', 'Hoodies', ['hoodie']],
  ['tops', 'jacket', 'Jackets', ['jacket', 'coat']], ['tops', 'gilet', 'Gilets', ['gilet']],
  ['tops', 'corset', 'Corsets & bustiers', ['bodice']], ['tops', 'armour', 'Armour', ['armor']],
  ['bottoms', 'trousers', 'Trousers', ['pants']], ['bottoms', 'shorts', 'Shorts', ['shorts']], ['bottoms', 'skirt', 'Skirts', ['skirt']],
  ['bottoms', 'leggings', 'Leggings', ['basebottoms']],
  ['full', 'dress', 'Dresses', ['dress', 'shirtdress']], ['full', 'jumpsuit', 'Jumpsuits & bodysuits', ['fullbody']],
  ['full', 'costume', 'Costumes', ['costume', 'sc']],
  ['shoes', 'shoes', 'Shoes', ['shoes']], ['shoes', 'boots', 'Boots', ['boots']], ['shoes', 'socks', 'Socks', ['socks']],
  ['hats', 'hat', 'Hats', ['hat']], ['hats', 'helmet', 'Helmets', ['helmet', 'camerahelmet']], ['hats', 'mask', 'Masks', ['masks']],
  ['hats', 'wrap', 'Balaclavas & bandanas', ['wrap', 'bandana']], ['hats', 'headphones', 'Headphones', ['headphones']],
  ['glasses', 'sunglasses', 'Sunglasses', ['shades']], ['glasses', 'specs', 'Glasses', ['specs']], ['glasses', 'goggles', 'Goggles', ['goggles']],
  ['jewellery', 'watch', 'Watches', ['watch']], ['jewellery', 'necklace', 'Necklaces', ['necklace']],
  ['jewellery', 'bracelet', 'Bracelets', ['bracelet', 'anklets']], ['jewellery', 'ring', 'Rings', ['rings']],
  ['jewellery', 'piercing', 'Piercings', ['piercing']],
  ['under', 'bra', 'Bras', ['bra', 'tapepasties']], ['under', 'undies', 'Underwear', ['undies', 'lingerie']], ['under', 'swim', 'Swimsuits', ['swimsuit']],
  ['hair', 'hair', 'Hairstyles', ['hair']], ['hair', 'beard', 'Beards', ['beard']], ['hair', 'brows', 'Brows', ['brows']],
  ['hair', 'lashes', 'Lashes', ['lashes']], ['hair', 'bodyhair', 'Body hair', ['chesthair', 'bodyhair']],
  ['other', 'gloves', 'Gloves', ['gloves']], ['other', 'belt', 'Belts', ['beltattachment']], ['other', 'bag', 'Bags', ['backpack']],
  ['other', 'neckwear', 'Ties & neckwear', ['neckwear']], ['other', 'nails', 'Nails', ['fingernails', 'toenails']],
  ['other', 'misc', 'Other', []]].map(r => Object.freeze(r)));

const HEX8 = /^[0-9a-f]{8}$/;
const FILE = /^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./-]{0,200}\.glb$/;          // app.js M3D_FILE
const WEBP = /^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./-]{0,200}\.webp$/;
const CAT_KEYS = CATEGORIES.map(c => c[0]);
const FAMILY_KEYS = FACETS[0][2];
const FIT_KEYS = FACETS[1][2];
const SUB_LABEL = new Map(SUBS.map(([c, k, l]) => [`${c}:${k}`, l]));
const SUB_ORDER = new Map(SUBS.map(([, k], i) => [k, i]));
// a 3D slot word to [category, subcategory] (the full manifest's garments, whose type may be unknown)
const PART = {top: ['tops', 'misc'], outer: ['tops', 'jacket'], bottom: ['bottoms', 'misc'], full: ['full', 'jumpsuit'],
  feet: ['shoes', 'shoes'], hat: ['hats', 'hat'], mask: ['hats', 'mask'], head: ['hats', 'misc'], neck: ['jewellery', 'necklace'],
  bracelet: ['jewellery', 'bracelet'], watch: ['jewellery', 'watch'], gloves: ['other', 'gloves'], hair: ['hair', 'hair'],
  beard: ['hair', 'beard'], brows: ['hair', 'brows'], lashes: ['hair', 'lashes'], 'body hair': ['hair', 'bodyhair']};
const HAIR_PARTS = new Set(['hair', 'beard', 'brows', 'lashes', 'body hair']);
const TYPE = /(?:garment|groom)_(?:s\d\d_)?([a-z]+)_/;
const BASE_STATE = '44e21c90';                                                // the game's "base" wear state

// [category, subcategory] of a garment type (longest prefix), or null
export function subOf(type) {
  let best = null;
  for (const [c, k, , ps] of SUBS) for (const p of ps) if (type.startsWith(p) && (!best || p.length > best[0])) best = [p.length, c, k];
  return best ? [best[1], best[2]] : null;
}
// the colour family nearest a '#rrggbb' colour (tools/split_wardrobe_manifest.py rgb_family, for the full manifest)
export function rgbFamily(rgb) {
  if (typeof rgb !== 'string' || !/^#[0-9a-fA-F]{6}$/.test(rgb)) return null;
  const [r, g, b] = [1, 3, 5].map(i => parseInt(rgb.slice(i, i + 2), 16) / 255);
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), light = (mx + mn) / 2, chroma = mx - mn;
  if (chroma < 0.08 || (chroma < 0.14 && (light < 0.2 || light > 0.85))) return light < 0.16 ? 'black' : light > 0.85 ? 'white' : 'grey';
  let hue = mx === r ? (((g - b) / chroma) % 6 + 6) % 6 : mx === g ? (b - r) / chroma + 2 : (r - g) / chroma + 4;
  hue *= 60;
  if (light < 0.08) return 'black';
  if (hue >= 15 && hue < 50 && (light < 0.45 || chroma < 0.35)) return light > 0.55 ? 'beige' : 'brown';
  if (hue < 12 || hue >= 340) return light > 0.7 ? 'pink' : 'red';
  if (hue < 40) return 'orange';
  if (hue < 68) return 'yellow';
  if (hue < 165) return 'green';
  if (hue < 255) return 'blue';
  if (hue < 295) return 'purple';
  return 'pink';
}
const hueOf = rgb => {
  if (typeof rgb !== 'string' || rgb.length !== 7) return 999;
  const [r, g, b] = [1, 3, 5].map(i => parseInt(rgb.slice(i, i + 2), 16));
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), c = mx - mn;
  if (!c) return 400 + mx / 255;
  const h = mx === r ? (((g - b) / c) % 6 + 6) % 6 : mx === g ? (b - r) / c + 2 : (r - g) / c + 4;
  return h * 60 + (mx + mn) / 510;
};
const rgbHex = t => (typeof t === 'string' && /^#[0-9a-fA-F]{6}$/.test(t)) ? t.toLowerCase()
  : Array.isArray(t) && t.length === 3 && t.every(n => Number.isInteger(n) && n >= 0 && n < 256) ? '#' + t.map(n => n.toString(16).padStart(2, '0')).join('') : null;
const rgbCss = t => (Array.isArray(t) ? rgbHex(t) : typeof t === 'string' ? rgbHex(t) : null);

export function create(ctx = {}) {
  const host = ctx.host || {};
  const bus = () => ctx.bus;
  const err = (code, detail) => { try { bus()?.emit('error', {module: 'data', code, detail: String(detail ?? '')}); } catch { /* no bus */ } };
  // per character: {source, base, items: Map(id -> raw), order: [ids], models: [[key, ids]], sheets, looks, hides,
  // built: Map(id -> Item), prep: Map(id -> search text)}; loading: the promise of a load in flight
  const L = {lucia: null, jason: null}, loading = {lucia: null, jason: null};
  const owned = {lucia: null, jason: null}, states = {lucia: null, jason: null};
  const local = {lang: 'en', names: null, pending: null};                  // garment names in the page's language
  let alive = true, ownedFile = null;

  const lang = () => { try { return String(host.lang?.() || 'en'); } catch { return 'en'; } };
  const tr = s => { try { return s && typeof host.T === 'function' ? String(host.T(s)) : s; } catch { return s; } };
  const m3d = () => { try { return host.models3d?.() || null; } catch { return null; } };
  // a file of the assets as the page's Src ({url, size, meshopt}), only inside the assets address (as app.js src())
  function srcOf(base, f, size, re = FILE) {
    if (typeof f !== 'string' || !re.test(f)) return null;
    try {
      const url = new URL(f, base).href, n = Number(size);
      return url.startsWith(base) ? {url, size: Number.isFinite(n) && n > 0 ? n : 0, meshopt: true} : null;
    } catch { return null; }
  }

  // ---- where the assets are: the page's 3D state, else GET /api/models3d, else the page's own /assets3d/ (the web
  // demo with no engine, as app.js m3dLoad does)
  async function assets() {
    const m = m3d();
    if (m?.assets?.base) return {base: m.assets.base, hint: m.assets.wardrobe || null, sameSite: !!m.sameSite};
    try {
      const r = await host.api?.('/api/models3d');
      if (r?.assets?.base) return {base: r.assets.base, hint: r.assets.wardrobe || null, sameSite: false};
      if (r?.assets && !r.assets.base) return null;                         // 3D turned off in config.json
    } catch { /* no engine behind the page */ }
    try { return globalThis.location ? {base: new URL('/assets3d/', globalThis.location.href).href, hint: null, sameSite: true} : null; } catch { return null; }
  }
  // one JSON file of the assets (no cookies, no referrer, checked with the host each time: the host keeps .json files
  // a year, so a newer split is only seen by asking), with a stall limit
  async function getJson(url, ms = 30000) {
    const ac = new AbortController(), stop = () => ac.abort();
    ctx.signal?.addEventListener?.('abort', stop, {once: true});
    const t = setTimeout(stop, ms);
    try {
      const r = await globalThis.fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', mode: 'cors', cache: 'no-cache', signal: ac.signal});
      if (!r.ok) throw Object.assign(new Error(`HTTP ${r.status}`), {status: r.status});
      return await r.json();
    } finally { clearTimeout(t); ctx.signal?.removeEventListener?.('abort', stop); }
  }

  // ---- the split (save-garage-wardrobe/1)
  function fromSplit(who, doc, base) {
    const items = new Map(), models = [];
    for (const [key, ids] of Array.isArray(doc.models) ? doc.models : []) {
      if (typeof key !== 'string' || !Array.isArray(ids)) continue;
      models.push([key.slice(0, 120), ids.filter(h => HEX8.test(h))]);
    }
    for (const [id, x] of Object.entries(doc.items || {})) {
      if (!HEX8.test(id) || !x || typeof x !== 'object' || !models[x.m]) continue;
      const cat = CAT_KEYS.includes(x.c) ? x.c : 'other';
      items.set(id, {id, n: typeof x.n === 'string' ? x.n : null, c: cat, s: typeof x.s === 'string' ? x.s : 'misc',
        sl: typeof x.sl === 'string' && HEX8.test(x.sl) ? x.sl : null, p: typeof x.p === 'string' ? x.p.slice(0, 40) : '', m: x.m,
        cn: typeof x.cn === 'string' ? x.cn : '', rgb: rgbHex(x.rgb), f: FAMILY_KEYS.includes(x.f) ? x.f : null,
        fs: Array.isArray(x.fs) ? x.fs.filter(f => FAMILY_KEYS.includes(f)) : (FAMILY_KEYS.includes(x.f) ? [x.f] : []),
        fit: FIT_KEYS.includes(x.fit) ? x.fit : 'npc', w: x.w, h: x.h, hp: x.hp, tint: rgbHex(x.tint), ly: typeof x.ly === 'string' && HEX8.test(x.ly) ? x.ly : '',
        hi: Number.isInteger(x.hi) ? x.hi : null, hair: x.hair === 1, sim: x.sim === 1, r: Number(x.r) || 0, isNew: x.new === 1,
        t: x.t, k: typeof x.k === 'string' ? x.k : '', lb: typeof x.lb === 'string' ? x.lb : ''});
    }
    for (const mo of models) mo[1] = mo[1].filter(h => items.has(h));
    const sheets = (Array.isArray(doc.sheets) ? doc.sheets : []).map(s => {
      const f = srcOf(base, s?.file, 0, WEBP);
      return f && Number.isInteger(s.cell) && s.cell > 0 ? {url: f.url, w: s.w, h: s.h, cell: s.cell} : null;
    });
    return {source: 'split', base, items, models, sheets, hides: Array.isArray(doc.hides) ? doc.hides : [],
      looks: Array.isArray(doc.looks) ? doc.looks : [], character: doc.character || null, generated: doc.generated || '',
      thumbs: null, hairThumbs: null};
  }

  // ---- the page's full manifest (app.js m3dManifest's parsed object: items[who][id] = {src, slot, layer, hides, rgb,
  // tint, hair, drawable, tag, similar, n})
  function fromManifest(who, man, base) {
    const items = new Map(), groups = new Map();
    for (const [id, g] of Object.entries(man?.items?.[who] || {})) {
      if (!HEX8.test(id) || !g?.src?.web || g.body) continue;
      const part = String(g.slot || ''), t = (TYPE.exec(g.n || '') || [])[1] || '';
      const cs = HAIR_PARTS.has(part) ? PART[part] : (t && subOf(t)) || PART[part] || ['other', 'misc'];
      const rgb = rgbCss(g.rgb), f = rgbFamily(rgb);
      const key = `${who[0].toUpperCase()}:d:${g.similar ? id : g.drawable || id}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(id);
      items.set(id, {id, n: null, c: cs[0], s: cs[1], sl: null, p: part, m: -1, cn: g.tag || '', rgb, f, fs: f ? [f] : [],
        fit: 'own', src: g.src, tint: rgbCss(g.tint), ly: g.layer || '', hides: g.hides || [], hair: !!g.hair, sim: !!g.similar,
        r: 0, isNew: false, t: null, k: t, lb: ''});
    }
    const models = [...groups].sort((a, b) => CAT_KEYS.indexOf(items.get(a[1][0]).c) - CAT_KEYS.indexOf(items.get(b[1][0]).c) || (a[0] < b[0] ? -1 : 1));
    models.forEach(([, ids], i) => { for (const h of ids) items.get(h).m = i; });
    return {source: 'manifest', base, items, models, sheets: [], hides: [], looks: null, character: null, generated: '',
      thumbs: man?.thumbs?.[who] || null, hairThumbs: man?.hairThumbs?.[who] || null};
  }

  // ---- loading
  async function loadOne(who, force) {
    const a = await assets();
    let C = null;
    if (a) {
      const path = typeof a.hint?.[who] === 'string' ? a.hint[who] : `wardrobe/${who}.json`;
      const f = srcOf(a.base, path, 0, /^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./-]{0,200}\.json$/);
      if (f) {
        try {
          const doc = await getJson(f.url);
          if (doc?.format === FORMAT && doc.who === who && doc.items && Array.isArray(doc.models)) C = fromSplit(who, doc, a.base);
          else err('split', 'not a wardrobe manifest');
        } catch (e) { if (e?.status !== 404) err('split', e?.message || e); }
      }
    }
    if (!alive) return null;
    // the page's full manifest: its 3D files win (the page's viewer reads the same ones), and the split is the fallback
    let m = m3d();
    if (!C && !m?.manifest && typeof host.loadModels3d === 'function' && !m?.failed) {
      try { await host.loadModels3d(); } catch (e) { err('manifest', e?.message || e); }
      m = m3d();
    }
    const man = m?.manifest || null, base = m?.assets?.base || a?.base || '';
    if (!C && man) C = fromManifest(who, man, base);
    else if (C && man?.items?.[who]) C.page = man.items[who];
    if (C && man) { C.thumbs = man.thumbs?.[who] || null; C.hairThumbs = man.hairThumbs?.[who] || null; }
    if (!C) C = {source: 'none', base: '', items: new Map(), models: [], sheets: [], hides: [], looks: null, thumbs: null, hairThumbs: null};
    C.built = new Map();
    C.prep = new Map();
    return C;
  }
  // read a character's catalogue (again with force); answers {who, count, source}
  async function load(who, {force = false} = {}) {
    if (!(who in L)) throw new TypeError('who must be lucia or jason');
    if (L[who] && !force) return {who, count: L[who].items.size, source: L[who].source};
    if (!loading[who] || force) {
      loading[who] = (async () => {
        let C;
        try { C = await loadOne(who, force); } catch (e) { err('load', e?.message || e); C = null; }
        if (!alive) return null;
        L[who] = C || {source: 'none', base: '', items: new Map(), models: [], sheets: [], hides: [], looks: null, built: new Map(), prep: new Map()};
        // what this save owns (the Owned facet) and the wear states the game writes, when a save is open
        // and the garment names in the page's language, so search finds them in it as in English
        await Promise.race([Promise.all([readSave(), names([], who)]), new Promise(r => setTimeout(r, 4000))]);
        return L[who];
      })().finally(() => { loading[who] = null; });
    }
    const C = await loading[who];
    return {who, count: C?.items.size || 0, source: C?.source || 'none'};
  }
  const ready = who => !!L[who];

  // the open save's outfit editor data (host.outfitEditor: GET /api/outfit-editor?file=, kept by the page)
  async function readSave(force = false) {
    let file = '';
    try { file = host.file?.() || ''; } catch { /* no save */ }
    if (!file) { owned.lucia = owned.jason = states.lucia = states.jason = null; ownedFile = file; return null; }
    if (ownedFile === file && !force && owned.lucia) return null;
    try {
      const d = await host.outfitEditor?.(force);
      for (const c of Array.isArray(d?.characters) ? d.characters : []) {
        if (!(c?.key in owned)) continue;
        owned[c.key] = new Set((Array.isArray(c.owned) ? c.owned : []).filter(h => HEX8.test(h)));
        const st = {};
        for (const [h, v] of Object.entries(c.shown || {})) if (HEX8.test(h) && Array.isArray(v)) st[h] = v.filter(x => HEX8.test(x));
        states[c.key] = st;
      }
      ownedFile = file;
      return d || null;
    } catch (e) { err('save', e?.message || e); return null; }
  }

  // ---- items
  function m3dOf(C, x) {
    // the page's own reading of the full manifest first (the files its viewer loads), else the split's
    const pg = C.page?.[x.id];
    // (1.61.0) the page's HD+ answer wins when it has one, null included: a printed garment has no HD+ file (its hd
    // file is the printed one), so an older split's HD+ file without the prints never stands in for it
    if (pg?.src?.web) return {web: pg.src.web, hd: pg.src.hd || null, hdp: 'hdp' in pg.src ? pg.src.hdp || null : hdpOf(C, x), tint: pg.tint ? rgbCss(pg.tint) : null, layer: pg.layer || '', hides: pg.hides || [], hair: !!pg.hair};
    if (x.src) return {web: x.src.web, hd: x.src.hd || null, hdp: x.src.hdp || null, tint: x.tint, layer: x.ly, hides: x.hides, hair: x.hair};
    const w = Array.isArray(x.w) ? srcOf(C.base, x.w[0], x.w[1]) : null;
    if (!w) return null;
    const h = Array.isArray(x.h) ? srcOf(C.base, x.h[0], x.h[1]) : Number.isFinite(x.h) ? srcOf(C.base, 'hd/' + x.w[0], x.h) : null;
    const hides = (Array.isArray(C.hides[x.hi]) ? C.hides[x.hi] : []).filter(v => Array.isArray(v) && HEX8.test(v[0]) && /^[0-9a-f]{1,64}$/.test(v[1])).slice(0, 64).map(v => [v[0], v[1]]);
    return {web: w, hd: h, hdp: hdpOf(C, x), tint: x.tint, layer: x.ly, hides, hair: x.hair};
  }
  const hdpOf = (C, x) => (Array.isArray(x.hp) ? srcOf(C.base, x.hp[0], x.hp[1]) : null);
  function thumbOf(C, who, x) {
    if (Array.isArray(x.t)) {
      const s = C.sheets[x.t[0]];
      if (s) return {sheet: s.url, x: x.t[1], y: x.t[2], w: s.cell, h: s.cell, sw: s.w, sh: s.h};
    }
    const hair = x.c === 'hair';
    const listed = x.t === 1 || (hair ? C.hairThumbs : C.thumbs)?.has?.(x.id);
    if (!listed || !C.base) return null;
    const f = srcOf(C.base, `thumbs/${hair ? 'hair/' : ''}${who}/${x.id}.webp`, 0, WEBP);
    return f ? {url: f.url} : null;
  }
  function build(who, id) {
    const C = L[who], x = C?.items.get(id);
    if (!x) return null;
    let it = C.built.get(id);
    if (it) { it.owned = owned[who] ? owned[who].has(id) : null; it.states = states[who]?.[id] || []; return it; }
    const mo = C.models[x.m] || [id, [id]];
    it = {id, who, name: x.n, cat: x.c, sub: x.s, slot: x.sl, part: x.p, model: mo[0], colours: mo[1].slice(),
      colour: {name: x.cn || '', rgb: x.rgb, family: x.f}, fits: x.fit, owned: owned[who] ? owned[who].has(id) : null,
      states: states[who]?.[id] || [], m3d: m3dOf(C, x), thumb: thumbOf(C, who, x), isNew: x.isNew,
      families: x.fs.slice(), label: x.lb || '', similar: x.sim};
    C.built.set(id, it);
    return it;
  }
  const item = (id, who = 'lucia') => (HEX8.test(id) ? build(who, id) : null);
  // the same model in other colours: {model, ids}
  function group(id, who = 'lucia') {
    const C = L[who], x = C?.items.get(id);
    if (!x) return null;
    const mo = C.models[x.m];
    return mo ? {model: mo[0], ids: mo[1].slice()} : {model: id, ids: [id]};
  }
  const thumb = (id, who = 'lucia') => { const C = L[who], x = C?.items.get(id); return x ? thumbOf(C, who, x) : null; };

  // ---- search and query
  const S = () => globalThis.SGSearch || null;
  function hay(C, x) {
    let h = C.prep.get(x.id);
    if (h) return h;
    // its names, colour, words, category, subcategory and colour families, in English and in the page's language
    const cat = CATEGORIES.find(c => c[0] === x.c)?.[1], sub = SUB_LABEL.get(`${x.c}:${x.s}`);
    const fams = x.fs.map(f => f[0].toUpperCase() + f.slice(1));
    const words = [local.names?.[x.id], x.n, x.cn, x.lb, x.k, sub, cat, ...x.fs, x.id];
    if (lang() !== 'en') for (const w of [cat, sub, ...fams]) { const t = tr(w); if (t && t !== w) words.push(t); }
    const s = S();
    h = s ? s.prep(words) : words.filter(Boolean).join(' ').toLowerCase();
    C.prep.set(x.id, h);
    return h;
  }
  function scorer(q) {
    const text = String(q || '').trim();
    if (!text) return null;
    const s = S();
    if (s) { const c = s.compile(text, {partial: true}); return h => c.test(h); }
    const ws = text.toLowerCase().split(/\s+/).filter(Boolean);
    return h => (ws.every(w => h.includes(w)) ? 1000 + ws.length : 0);
  }
  const asSet = (v, keys) => {
    if (v == null || v === '' || v === 'all') return null;
    const s = new Set((Array.isArray(v) ? v : v instanceof Set ? [...v] : [v]).filter(k => keys.includes(k)));
    return s.size ? s : null;
  };
  const asBool = v => (v === true || v === 'true' || v === 1 ? true : v === false || v === 'false' || v === 0 ? false : null);
  const BIT = {cat: 1, sub: 2, colour: 4, fits: 8, owned: 16, hd: 32, isNew: 64, q: 128};
  // {who, cat, sub, q, facets, sort, offset, limit} -> {ids, total, counts: {cat: {key: n}, sub: {key: n}, <facet>: {value: n}}}
  // One id per model (its colour that best fits the filters and the search) unless facets.colour picks colours, when
  // each colour of a model in them is its own result. Counts are models, each facet counted with the other filters on.
  function query({who = 'lucia', cat = 'all', sub = '', q = '', facets = {}, sort = 'relevance', offset = 0, limit = Infinity} = {}) {
    const C = L[who];
    const counts = {cat: {}, sub: {}, colour: {}, fits: {}, owned: {}, hd: {}, isNew: {}};
    if (!C) return {ids: [], total: 0, counts};
    const fc = asSet(facets?.colour, FAMILY_KEYS), ff = asSet(facets?.fits, FIT_KEYS);
    const fo = asBool(facets?.owned), fh = asBool(facets?.hd), fn = asBool(facets?.isNew);
    const ct = CAT_KEYS.includes(cat) ? cat : null, sb = ct && sub && sub !== 'all' ? String(sub) : '';   // 'all': every subcategory
    const test = scorer(q), own = owned[who];
    const rows = [];
    for (const x of C.items.values()) {
      const score = test ? test(hay(C, x)) : 1;
      let fail = score ? 0 : BIT.q;
      if (fail) continue;                                                 // the search narrows every count
      const hd = !!(x.h || x.hp || x.src?.hd || x.src?.hdp || C.page?.[x.id]?.src?.hd), have = own ? own.has(x.id) : null;
      if (ct && x.c !== ct) fail |= BIT.cat;
      if (sb && x.s !== sb) fail |= BIT.sub;
      if (fc && !x.fs.some(f => fc.has(f))) fail |= BIT.colour;
      if (ff && !ff.has(x.fit)) fail |= BIT.fits;
      if (fo !== null && have !== fo) fail |= BIT.owned;
      if (fh !== null && hd !== fh) fail |= BIT.hd;
      if (fn !== null && x.isNew !== fn) fail |= BIT.isNew;
      rows.push({x, score, fail, hd, have});
    }
    // counts: distinct models per value, every filter on except the facet's own (and a subcategory's category)
    const tally = (name, keyOf, mask) => {
      const seen = {};
      for (const r of rows) {
        if (r.fail & ~mask) continue;
        for (const k of keyOf(r)) (seen[k] ||= new Set()).add(r.x.m);
      }
      for (const [k, s] of Object.entries(seen)) counts[name][k] = s.size;
    };
    tally('cat', r => [r.x.c], BIT.cat | BIT.sub);
    tally('sub', r => (ct && r.x.c === ct ? [r.x.s] : []), BIT.sub);
    tally('colour', r => r.x.fs, BIT.colour);
    tally('fits', r => [r.x.fit], BIT.fits);
    tally('owned', r => (r.have === null ? [] : [String(r.have)]), BIT.owned);
    tally('hd', r => [String(r.hd)], BIT.hd);
    tally('isNew', r => [String(r.x.isNew)], BIT.isNew);
    // results: one per model (the best scoring colour, else the first in the game's order), or each picked colour
    let out = rows.filter(r => !r.fail);
    if (!fc) {
      const best = new Map();
      for (const r of out) {
        const b = best.get(r.x.m);
        if (!b || r.score > b.score || (r.score === b.score && colourAt(C, r.x) < colourAt(C, b.x))) best.set(r.x.m, r);
      }
      out = [...best.values()];
    }
    sortRows(C, out, sort, !!test);
    const o = Math.max(0, Number(offset) || 0), n = Number.isFinite(limit) ? Math.max(0, limit) : Infinity;
    return {ids: out.slice(o, o + n).map(r => r.x.id), total: out.length, counts};
  }
  const colourAt = (C, x) => { const ids = C.models[x.m]?.[1] || []; const i = ids.indexOf(x.id); return i < 0 ? 1e6 : i; };
  function sortRows(C, rows, sort, searched) {
    const order = (a, b) => a.x.m - b.x.m || colourAt(C, a.x) - colourAt(C, b.x);
    const nm = x => (local.names?.[x.id] || x.n || '');
    let coll;
    try { coll = new Intl.Collator(lang(), {sensitivity: 'base', numeric: true}); } catch { coll = new Intl.Collator('en'); }
    const by = {
      relevance: searched ? (a, b) => b.score - a.score || order(a, b) : order,
      name: (a, b) => (!nm(a.x)) - (!nm(b.x)) || coll.compare(nm(a.x), nm(b.x)) || order(a, b),
      colour: (a, b) => (FAMILY_KEYS.indexOf(a.x.f) + 1 || 99) - (FAMILY_KEYS.indexOf(b.x.f) + 1 || 99) || hueOf(a.x.rgb) - hueOf(b.x.rgb) || order(a, b),
      recent: (a, b) => b.x.r - a.x.r || order(a, b)};
    rows.sort(by[sort] || by.relevance);
  }

  // [{id, label, count, subs: [{id, label, count}]}] for a character (counts are models)
  function categories(who = 'lucia') {
    const C = L[who], n = {}, s = {};
    for (const [, ids] of C?.models || []) {
      const x = C.items.get(ids[0]);
      if (!x) continue;
      n[x.c] = (n[x.c] || 0) + 1;
      ((s[x.c] ||= {})[x.s] = (s[x.c][x.s] || 0) + 1);
    }
    return CATEGORIES.map(([id, label]) => ({id, label, count: n[id] || 0,
      subs: Object.entries(s[id] || {}).sort((a, b) => (SUB_ORDER.get(a[0]) ?? 99) - (SUB_ORDER.get(b[0]) ?? 99))
        .map(([k, c]) => ({id: k, label: SUB_LABEL.get(`${id}:${k}`) || 'Other', count: c}))}));
  }

  // ---- looks
  const piece = (id, state) => ({id, state: HEX8.test(state || '') ? state : null, hidden: false, pinned: false});
  const outfitOf = (who, kits, {slot = null, label = null, flag = 0} = {}) => ({who, slot: HEX8.test(slot || '') ? slot : null,
    label: HEX8.test(label || '') ? label : null, flag: Number.isInteger(flag) && flag >= 0 && flag <= 999 ? flag : 0, allowUnwritten: false,
    pieces: [...new Map((Array.isArray(kits) ? kits : []).filter(k => Array.isArray(k) && HEX8.test(k[0])).map(k => [k[0], piece(k[0], k[1])])).values()]});
  // the game's story looks for a character: [Look]
  async function storyLooks(who = 'lucia') {
    if (!(who in L)) return [];
    if (!L[who]) await load(who);
    const C = L[who];
    if (!C) return [];
    if (C.looks) {
      return C.looks.filter(l => l && typeof l.id === 'string').map(l => {
        const h = Array.isArray(l.hd) ? srcOf(C.base, l.hd[0], l.hd[1]) : null, hair = Array.isArray(l.hd) ? srcOf(C.base, l.hd[2], l.hd[3]) : null;
        return {id: `story:${l.id}`, who, source: 'story', name: String(l.name || ''), game: true, tags: ['story'],
          outfit: outfitOf(who, l.kits, {label: l.label, flag: l.flag}), hd: h ? {bytes: h.size, url: h.url, hair} : null, thumb: null,
          group: String(l.group || ''), chapter: l.chapter ?? null, gameOutfit: HEX8.test(l.outfit || '') ? l.outfit : null, bundled: l.bundled === 1};
      });
    }
    // no split: the game's bundled outfits (/api/garments) and the manifest's whole looks the page read
    const out = [];
    try {
      const g = await host.api?.('/api/garments');
      for (const o of Array.isArray(g?.outfits) ? g.outfits : []) if (o?.who === who) out.push({id: `story:${o.id}`, who, source: 'story', name: String(o.name || ''), game: true,
        tags: ['story'], outfit: outfitOf(who, o.kits), hd: null, thumb: null, group: '', chapter: null, gameOutfit: null, bundled: true});
    } catch (e) { err('looks', e?.message || e); }
    for (const [go, l] of Object.entries(m3d()?.manifest?.looks?.[who] || {})) {
      if (!HEX8.test(go)) continue;
      const h = l?.src?.hd || l?.src?.web;
      out.push({id: `story:look-${go}`, who, source: 'story', name: '', game: true, tags: ['story'], outfit: outfitOf(who, []),
        hd: h ? {bytes: h.size, url: h.url, hair: l.hair?.hd || null} : null, thumb: null, group: '', chapter: null, gameOutfit: go, bundled: false});
    }
    return out;
  }
  // the save's outfit slots for a character and what is worn now: [Look], [] without a save
  async function saveOutfits(who = 'lucia') {
    if (!(who in L)) return [];
    let d = null;
    try { if (host.file?.()) d = await host.outfitEditor?.(); } catch (e) { err('save', e?.message || e); }
    const c = (Array.isArray(d?.characters) ? d.characters : []).find(x => x?.key === who);
    if (!c || c.problem) return [];
    const out = [];
    const kitsOf = list => (Array.isArray(list) ? list : []).map(k => [k?.id ?? k?.[0], k?.state ?? k?.[1]]);
    // 1.60.0 (npcdress): an NPC look's face, hair and skin in the outfit worn (/api/outfit-editor's lookPieces) aren't
    // clothes: Wearing now leaves them out, and Wear it now keeps them in the save
    const look = new Set(Array.isArray(c.current?.lookPieces) ? c.current.lookPieces : []);
    if (c.current) out.push({id: 'save:current', who, source: 'save', name: 'Wearing now', game: false, tags: [],
      outfit: outfitOf(who, kitsOf(c.current.kits).filter(k => !look.has(k[0])), {slot: c.current.slot}), hd: null, thumb: null, current: true});
    (Array.isArray(c.slots) ? c.slots : []).forEach((s, i) => {
      if (!s || !HEX8.test(s.slot || '')) return;
      // the game's own name for the slot, unless it is the generic "Outfit" (then its number, as the Outfit editor says)
      const own = s.labelName && String(s.labelName).trim().toLowerCase() !== 'outfit' ? String(s.labelName) : '';
      out.push({id: `save:${s.slot}`, who, source: 'save', name: own || `Outfit ${i + 1}`, game: !!own,
        tags: [], outfit: outfitOf(who, kitsOf(s.kits), {slot: s.slot, label: s.label, flag: s.flag}), hd: null, thumb: null, empty: !!s.empty});
    });
    return out;
  }
  // garment names in the page's language: {id: name} for the given ids (GET /api/garment-names through host), English
  // where the language has none
  async function names(ids, who = 'lucia') {
    const want = (Array.isArray(ids) ? ids : [ids]).filter(h => HEX8.test(h));
    const l = lang();
    if (l !== local.lang || !local.names) {
      local.lang = l;
      local.names = null;
      if (l !== 'en') {
        local.pending ||= (async () => {
          try { const r = await host.api?.('/api/garment-names?lang=' + encodeURIComponent(l)); return r?.names && typeof r.names === 'object' ? r.names : {}; }
          catch (e) { err('names', e?.message || e); return {}; }
        })();
        const got = await local.pending;
        local.pending = null;
        if (local.lang === l) local.names = got;
      } else local.names = {};
      for (const w of Object.keys(L)) L[w]?.prep.clear();                   // the search reads the new names
    }
    const out = {};
    for (const h of want) {
      const n = local.names?.[h] || L[who]?.items.get(h)?.n || null;
      if (n) out[h] = n;
    }
    return out;
  }

  // the page drew again: another save (the Owned facet) or language (names)
  const offs = [];
  try {
    if (ctx.bus?.on) offs.push(ctx.bus.on('host:update', () => {
      let f = '';
      try { f = host.file?.() || ''; } catch { /* no save */ }
      if (f !== ownedFile) { for (const w of Object.keys(L)) L[w]?.built.clear(); readSave(true); }
      if (lang() !== local.lang) { local.names = null; for (const w of Object.keys(L)) L[w]?.prep.clear(); names([]); }
    }));
  } catch { /* no bus */ }

  function dispose() {
    alive = false;
    for (const f of offs.splice(0)) { try { f(); } catch { /* gone */ } }
    for (const w of Object.keys(L)) { L[w] = null; owned[w] = null; states[w] = null; }
    local.names = null;
  }
  return {load, ready, query, item, group, categories, thumb, storyLooks, saveOutfits, names, dispose,
    // beyond the contract (lane C): where a character's catalogue came from, for the footer and the tests
    info: who => (L[who] ? {source: L[who].source, generated: L[who].generated || '', count: L[who].items.size, models: L[who].models.length} : null)};
}
