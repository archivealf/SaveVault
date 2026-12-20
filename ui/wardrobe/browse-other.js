// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// NPC clothes (1.65.0, npcclothesui; renamed from "Other Clothing Items" in 1.66.0 npcclothesname): a view inside Browse (lane D's private file, mounted and shown by
// browse.js) that lists EVERY garment in the 3D export's manifest, not just the per-character wardrobe split: the
// pieces other characters wear are here too. The catalogue is the page's own parsed manifest
// (host.models3d().manifest.items[who], built from the export's garments_by_item), so nothing new is fetched and the
// same 3D the wardrobe draws is reused: hovering or picking a tile previews that garment on the model through the
// shared viewer (item:preview), and a tile whose manifest file is missing shows a clean placeholder instead of a
// broken view. A friendly filter per manifest slot, a Lucia / Jason / Both character filter and the text search
// (ui/garmentsearch.js) narrow 6000+ pieces, drawn through a windowed grid so the list stays smooth.
//
// Trying one on, or pasting any item code with "Add any item", reuses the builder's item:try flow: it writes through
// the Outfit editor's existing allowUnwritten override (outfiteditor.py), as an 'unwritten_garment', honouring the
// engine's own gates (bad_state, not_compatible, not_shown on Xbox, hides_outfit). It works for a hash the catalogue
// does not even hold: the preview is then a placeholder, but the apply still goes through the same gated path. This
// file never writes to a save itself.
export const NAME = 'browse-other';
export const LANE = 'D';
// a manifest slot -> the friendly filter it falls under. Anything not named (head, lashes, eyes, teeth, brows, the
// body and body-hair slots, and any new slot) falls under 'other', so the mapping covers every slot value.
const SLOT_OF = Object.freeze({top: 'tops', bottom: 'bottoms', feet: 'shoes', outer: 'outerwear', hat: 'hats',
  full: 'full', neck: 'neck', gloves: 'gloves', mask: 'masks', watch: 'watches', bracelet: 'bracelets',
  accessory: 'accessories', hair: 'hair', beard: 'beards'});
export function filterOf(slot) { return SLOT_OF[String(slot || '')] || 'other'; }
// forcelocalscope-166: a garment that carries its own body skin or dresses the whole ped. These are a body/skin
// piece (the manifest's kind==='body', so item.body), body hair, legs-that-are-skin, or a "Full outfits" one-piece
// (slot 'full'). Forcing one resets the character's own face and torso (a full-ped garment overrides the rendered
// ped, and a body-skin drawable mismatches the custom body), so it stays behind the outfit's Experimental "allow
// pieces the game hasn't given" switch instead of forcing by default like ordinary clothing. Classified from the 3D
// manifest item (its body/kind flag and raw slot word, 'body upper'/'body_lower'/'body_hair' in any delimiter form).
export function skinOrFull(item) {
  if (!item) return false;
  const slot = String(item.slot || '');
  return item.body === true || slot === 'full' || /^body/i.test(slot);
}
// the filter chips, in order: [key, English label, sprite icon]
export const SLOT_FILTERS = Object.freeze([
  ['all', 'All', 'grid'], ['tops', 'Tops', 'shirt'], ['bottoms', 'Bottoms', 'pants'], ['shoes', 'Shoes', 'shoe'],
  ['outerwear', 'Outerwear', 'hanger'], ['hats', 'Hats', 'hat'], ['full', 'Full outfits', 'hanger'],
  ['neck', 'Neck', 'tag'], ['gloves', 'Gloves', 'tag'], ['masks', 'Masks', 'tag'], ['watches', 'Watches', 'gem'],
  ['bracelets', 'Bracelets', 'gem'], ['accessories', 'Accessories', 'gem'], ['hair', 'Hair', 'scissors'],
  ['beards', 'Beards', 'scissors'], ['other', 'Other', 'bag']]);
const CHARS = Object.freeze([['lucia', 'Lucia'], ['jason', 'Jason'], ['both', 'Both characters']]);
export const LIMIT_MSG = Object.freeze({
  bad_state: 'The game has no wearable state for this on your character.',
  not_compatible: 'Made for another character. A PS5 may drop it from a saved outfit.',
  not_shown: 'Your Xbox save never shows this one.',
  hides_outfit: 'This one can’t be written to your save.',
  garment_dropped: 'This one can’t be written to your save.',
  unverified_garment: 'Turn on Experimental options to write this one.',
  unowned_garment: 'Turn on Experimental options to write this one.',
  unwritten_garment: 'Turn on Experimental options to write this one.'});
export const HEX8 = /^[0-9a-f]{8}$/;
const TILE_MIN = 108, TILE_GAP = 8, ROW_TEXT = 46, BUFFER = 2;     // grid metrics (a tile is square plus its text)
const escHtml = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const icon = (name, cls = '') => `<svg class="icon${cls ? ' ' + cls : ''}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

// pure: build the catalogue for one character from a parsed manifest (host.models3d().manifest). Every garment the
// manifest holds for that character, body and face pieces included, each with its raw slot and whether a 3D file is
// there. Exported for the tests (they mock a tiny manifest).
// names is the optional shipped names index (npcNames(), item_id hex -> {name, cat}); when a garment carries no
// friendly g.n, its real item name is taken from there, and the hash still shows as the small secondary line. Without
// an index (as the tests call it) the name falls back to the hash, exactly as before.
export function catalogFrom(manifest, who, names) {
  const items = manifest && manifest.items && manifest.items[who] ? manifest.items[who] : {};
  const idx = names && typeof names === 'object' ? names : null;
  const out = [];
  for (const id of Object.keys(items)) {
    if (!HEX8.test(id)) continue;
    const g = items[id] || {};
    const gn = typeof g.n === 'string' && g.n ? g.n : '';
    const nm = idx && idx[id] && typeof idx[id].name === 'string' && idx[id].name ? idx[id].name : '';
    out.push({id, who, slot: String(g.slot || ''), filter: filterOf(g.slot), body: g.body === true,
      name: gn || nm || id, hasModel: !!(g.src && g.src.web)});
  }
  out.sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : a.id < b.id ? -1 : 1));
  return out;
}

// npcclothesnames-166: the shipped names index (ui/wardrobe/npc-names.json, item_id hex -> {name, cat}), so a tile
// shows a real item name instead of its 8-hex hash. Lazy-loaded once the first time an NPC-clothes view opens, parsed
// once and cached at module scope (both mounts, the new Wardrobe panel and the classic Outfit editor, share it) for
// O(1) lookup by id. Fetched relative to this module (the bundled offline asset the app and the demo both serve from
// ui/), never from the network. A failure just leaves the hashes showing.
let NAMES = null, namesPending = null;
export function npcNames() { return NAMES; }
export function loadNames() {
  if (NAMES) return Promise.resolve(NAMES);
  if (namesPending) return namesPending;
  if (typeof fetch === 'undefined' || typeof import.meta === 'undefined') { NAMES = {}; return Promise.resolve(NAMES); }
  let url;
  try { const base = new URL(import.meta.url); url = new URL('./npc-names.json' + base.search, base).href; }
  catch { NAMES = {}; return Promise.resolve(NAMES); }
  namesPending = fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'force-cache'})
    .then(r => (r && r.ok ? r.json() : {}))
    .then(j => { NAMES = j && typeof j === 'object' ? j : {}; namesPending = null; return NAMES; })
    .catch(() => { NAMES = {}; namesPending = null; return NAMES; });
  return namesPending;
}

export function create(ctx = {}) {
  const bus = ctx.bus, host = ctx.host || {};
  const esc = typeof ctx.esc === 'function' ? ctx.esc : escHtml;
  const tr = (s, ...a) => (typeof ctx.t === 'function' ? ctx.t(s, ...a) : String(s).replace(/\{(\d+)\}/g, (m, i) => a[i] ?? m));
  const emit = (n, d) => { try { return bus?.emit(n, d); } catch { return 0; } };
  const search = () => (typeof window !== 'undefined' ? window.SGSearch : globalThis.SGSearch) || null;
  let el = null, box = null, scroller = null, spaceEl = null, offs = [], active = false;
  let cat = {lucia: null, jason: null}, filter = 'all', charFilter = null, q = '', list = [], lay = null, raf = 0, previewId = null;
  let addHash = '';

  const curWho = () => (typeof host.who === 'function' ? host.who() : 'lucia');
  function manifest() { try { return typeof host.models3d === 'function' ? (host.models3d() || {}).manifest || null : null; } catch { return null; } }
  function catalogue(who) {
    if (cat[who]) return cat[who];
    const m = manifest();
    cat[who] = m ? catalogFrom(m, who, NAMES) : [];
    return cat[who];
  }
  function drawable(id, who) {
    try { const m = manifest(); if (m && m.items && m.items[who] && m.items[who][id] && m.items[who][id].src && m.items[who][id].src.web) return true; } catch { /* none */ }
    try { if (ctx.data && ctx.data.item && ctx.data.item(id, who)) return true; } catch { /* none */ }
    return false;
  }
  function thumb(id, who) { try { return (ctx.data && ctx.data.thumb && ctx.data.thumb(id, who)) || null; } catch { return null; } }

  // the pieces on view now: the character filter, the slot filter and the search, over the full catalogue
  function recompute() {
    const want = charFilter || curWho();
    let src = want === 'both' ? [...catalogue('lucia'), ...catalogue('jason')] : catalogue(want).slice();
    if (filter !== 'all') src = src.filter(e => e.filter === filter);
    const S = search(), compiled = q && S ? S.compile(q, {partial: true}) : null;
    if (compiled) {
      const label = f => (SLOT_FILTERS.find(([k]) => k === f) || [])[1] || '';
      src = src.filter(e => compiled.test([e.name, e.id, label(e.filter), tr(label(e.filter))]));
    }
    list = src;
  }
  function counts() {
    const want = charFilter || curWho();
    const src = want === 'both' ? [...catalogue('lucia'), ...catalogue('jason')] : catalogue(want);
    const by = {all: src.length};
    for (const e of src) by[e.filter] = (by[e.filter] || 0) + 1;
    return by;
  }

  // ---- the windowed grid: only the rows in view are in the DOM, so thousands of tiles stay smooth ----
  function metrics() {
    const w = (scroller && scroller.clientWidth) || 320;
    const cols = Math.max(2, Math.floor((w + TILE_GAP) / (TILE_MIN + TILE_GAP)));
    const tileW = Math.floor((w - (cols - 1) * TILE_GAP) / cols);
    const rowH = tileW + ROW_TEXT + TILE_GAP;
    const rows = Math.ceil(list.length / cols);
    return {cols, tileW, rowH, rows, height: rows * rowH};
  }
  function tileHtml(e) {
    const th = e.hasModel ? thumb(e.id, e.who) : null;
    const pic = th && th.url ? `<span class="wdx-oc-pic"><img src="${esc(th.url)}" alt="" loading="lazy" decoding="async" draggable="false" width="256" height="256"></span>`
      : th && th.sheet ? `<span class="wdx-oc-pic"><span class="wdx-oc-cell" style="background-image: url(&quot;${esc(th.sheet)}&quot;)"></span></span>`
        : `<span class="wdx-oc-pic wdx-is-ph">${icon(e.hasModel ? 'cube' : 'eyeoff', 'wdx-oc-ic')}</span>`;
    const no3d = e.hasModel ? '' : `<span class="wdx-oc-pill">${icon('eyeoff')}<span>No 3D</span></span>`;
    return `<button type="button" class="wdx-oc-tile${previewId === e.id ? ' wdx-is-preview' : ''}" role="gridcell" data-wdx-oc-try data-wdx-id="${esc(e.id)}" data-wdx-who="${esc(e.who)}" title="${esc(tr('Try on'))}: ${esc(e.name)}" data-no-i18n>
      ${pic}
      <span class="wdx-oc-txt"><span class="wdx-oc-name" data-no-i18n>${esc(e.name)}</span><span class="wdx-oc-hash" data-no-i18n>${esc(e.id)}</span></span>
      <span class="wdx-oc-marks">${no3d}<span class="wdx-oc-limit" data-wdx-oc-limit hidden></span></span>
    </button>`;
  }
  function paint() {
    if (!spaceEl || typeof document === 'undefined') return;
    lay = metrics();
    spaceEl.style.blockSize = lay.height + 'px';
    const top = scroller.scrollTop, h = scroller.clientHeight || 600;
    const first = Math.max(0, Math.floor(top / lay.rowH) - BUFFER);
    const last = Math.min(lay.rows - 1, Math.ceil((top + h) / lay.rowH) + BUFFER);
    let html = '';
    for (let r = first; r <= last; r++) {
      html += `<div class="wdx-oc-row" role="row" style="transform: translateY(${r * lay.rowH}px); block-size: ${lay.rowH - TILE_GAP}px; --wdx-oc-cols: ${lay.cols};">`;
      for (let c = 0; c < lay.cols; c++) { const i = r * lay.cols + c; if (i < list.length) html += tileHtml(list[i]); }
      html += '</div>';
    }
    spaceEl.innerHTML = html;
    markWorn();
  }
  function schedule() { if (raf || typeof requestAnimationFrame === 'undefined') return; raf = requestAnimationFrame(() => { raf = 0; paint(); }); }
  function draw() {
    if (!box) return;
    drawFilters();
    recompute();
    const empty = box.querySelector('[data-wdx-oc-empty]'), loading = box.querySelector('[data-wdx-oc-loading]');
    const ready = !!manifest();
    if (loading) loading.hidden = ready;
    if (empty) empty.hidden = !(ready && !list.length);
    paint();
  }
  function drawFilters() {
    const by = counts(), fbar = box.querySelector('[data-wdx-oc-filters]');
    if (fbar) fbar.innerHTML = SLOT_FILTERS.filter(([k]) => k === 'all' || by[k]).map(([k, label, ic]) =>
      `<button type="button" class="wdx-oc-chip${filter === k ? ' wdx-is-on' : ''}" data-wdx-oc-filter="${k}" aria-pressed="${filter === k}">${icon(ic)}<span>${esc(tr(label))}</span><span class="wdx-oc-n" data-no-i18n>${by[k] || 0}</span></button>`).join('');
    const cbar = box.querySelector('[data-wdx-oc-chars]'), want = charFilter || curWho();
    if (cbar) for (const b of cbar.querySelectorAll('[data-wdx-oc-char]')) {
      const on = b.dataset.wdxOcChar === want; b.setAttribute('aria-pressed', String(on)); b.classList.toggle('wdx-is-on', on);
    }
  }

  // reflect the builder's outcome for pieces on view: a refused or experimental tried-on piece shows its honest line
  function markWorn() {
    if (!box || !ctx.builder || typeof ctx.builder.status !== 'function') return;
    const codes = {};
    try { for (const w of ['lucia', 'jason']) for (const b of (ctx.builder.blockers ? ctx.builder.blockers(w) : []) || []) for (const id of (b.ids || [])) codes[id] = b.code; } catch { /* none */ }
    for (const t of box.querySelectorAll('[data-wdx-oc-try]')) {
      const id = t.dataset.wdxId, w = t.dataset.wdxWho, limit = t.querySelector('[data-wdx-oc-limit]');
      let st = 'unknown';
      try { st = ctx.builder.status(id, w) || 'unknown'; } catch { st = 'unknown'; }
      const code = codes[id], msg = code && LIMIT_MSG[code] ? tr(LIMIT_MSG[code]) : (st === 'refused' ? tr('This one can’t be written to your save.') : '');
      if (limit) { if (msg) { limit.textContent = msg; limit.hidden = false; limit.dataset.wdxState = st; } else { limit.textContent = ''; limit.hidden = true; } }
    }
  }

  async function ensureWho(w) {
    if (w === 'both' || w === curWho()) return;
    if (typeof ctx.setWho === 'function') { try { await ctx.setWho(w); } catch { /* stays */ } }
  }
  // whether a garment carries its own body skin or dresses the whole ped (skinOrFull), from the live manifest item
  function skinFull(id, who) { try { const m = manifest(); return skinOrFull(m && m.items && m.items[who] ? m.items[who][id] : null); } catch { return false; } }
  async function tryOn(id, who) {
    if (!HEX8.test(id || '')) return;
    if (who && who !== 'both') await ensureWho(who);
    const w = who && who !== 'both' ? who : curWho();
    // forceunlock-165: every tile here is an arbitrary garment, other characters' pieces included, so forcing a piece
    // the game hasn't given no longer needs the Experimental switch. force:true tells the builder to write it as an
    // 'unwritten_garment' by default; the engine's own gates (bad_state, not_compatible, not_shown on Xbox,
    // hides_outfit, garment_dropped) still refuse an impossible write, and the red warning carries the risk.
    // forcelocalscope-166: skin tells the builder (and the classic editor's oeAddHash, which re-checks) that this is a
    // body/skin or full-outfit piece, which keeps needing the outfit's Experimental switch (it would reset the face/body).
    emit('item:try', {id, who: w, force: true, skin: skinFull(id, w)});
    setTimeout(markWorn, 0);
  }
  function previewOn(id, who) {
    if (!HEX8.test(id || '') || (who && who !== 'both' && who !== curWho())) return;    // the viewer shows one character
    previewId = id;
    emit('item:preview', {id, who: curWho()});
  }
  function previewOff(id) { if (previewId) { emit('item:preview-end', {id: id || previewId}); previewId = null; } }

  // ---- "Add any item": any HEX8, previewed if the manifest has it, applied through the same gated path ----
  function setAdd(v) {
    addHash = String(v || '').trim().toLowerCase().replace(/^0x/, '');
    const ok = HEX8.test(addHash), info = box.querySelector('[data-wdx-oc-addinfo]'), btn = box.querySelector('[data-wdx-oc-addtry]');
    const has = ok && drawable(addHash, curWho());
    if (btn) btn.disabled = !ok;
    if (info) {
      info.hidden = !ok;
      if (ok) info.innerHTML = `<span class="wdx-oc-pic ${has ? '' : 'wdx-is-ph'}">${has ? '' : icon('eyeoff', 'wdx-oc-ic')}</span><span class="wdx-oc-addtxt"><span data-no-i18n>${esc(addHash)}</span><span class="wdx-oc-sub">${esc(has ? tr('Previewed on the model.') : tr('No 3D model'))}</span></span>`;
    }
    if (ok && has) previewOn(addHash, curWho()); else previewOff();
  }

  function onClick(e) {
    const f = e.target.closest && e.target.closest('[data-wdx-oc-filter]');
    if (f) { filter = f.dataset.wdxOcFilter; if (scroller) scroller.scrollTop = 0; draw(); return; }
    const c = e.target.closest && e.target.closest('[data-wdx-oc-char]');
    if (c) { charFilter = c.dataset.wdxOcChar; const w = charFilter; if (w !== 'both') ensureWho(w).then(() => { cat = {lucia: null, jason: null}; if (scroller) scroller.scrollTop = 0; draw(); }); else { if (scroller) scroller.scrollTop = 0; draw(); } return; }
    if (e.target.closest && e.target.closest('[data-wdx-oc-qclear]')) { q = ''; const i = box.querySelector('[data-wdx-oc-q]'); if (i) i.value = ''; box.querySelector('[data-wdx-oc-qx]').hidden = true; draw(); return; }
    if (e.target.closest && e.target.closest('[data-wdx-oc-addtry]')) { if (HEX8.test(addHash)) tryOn(addHash, curWho()); return; }
    const t = e.target.closest && e.target.closest('[data-wdx-oc-try]');
    if (t) { tryOn(t.dataset.wdxId, t.dataset.wdxWho); }
  }
  function onInput(e) {
    if (e.target.matches && e.target.matches('[data-wdx-oc-q]')) { q = e.target.value || ''; box.querySelector('[data-wdx-oc-qx]').hidden = !q; draw(); return; }
    if (e.target.matches && e.target.matches('[data-wdx-oc-add]')) { setAdd(e.target.value); }
  }
  function onOver(e) { const t = e.target.closest && e.target.closest('[data-wdx-oc-try]'); if (t) previewOn(t.dataset.wdxId, t.dataset.wdxWho); }
  function onOut(e) { const t = e.target.closest && e.target.closest('[data-wdx-oc-try]'); if (t && previewId === t.dataset.wdxId) previewOff(t.dataset.wdxId); }

  function mount(hostEl) {
    el = hostEl;
    if (!el || typeof document === 'undefined') return;
    if (ctx.css) ctx.css('browse-other.css');
    el.insertAdjacentHTML('beforeend', `<div class="wdx-oc" data-wdx-oc-root hidden>
      <p class="wdx-oc-intro">Every clothing item in the game, other characters’ pieces included. Try one on, or paste any item code below. Some have no 3D model yet. You can force a piece the game did not give you, so please read the warning below.</p>
      <p class="wdx-oc-intro wdx-oc-hint">These are NPC-only and other non-shop garments, so a piece can be experimental and may not show in the game yet. A forced NPC piece only applies when you turn on Try NPC-only clothes in Wear it now.</p>
      <div class="wdx-oc-chars" role="group" aria-label="Character">${CHARS.map(([k, l]) => `<button type="button" class="wdx-oc-charb" data-wdx-oc-char="${k}" aria-pressed="false">${esc(l)}</button>`).join('')}</div>
      <div class="wdx-oc-search">${icon('search', 'wdx-oc-sicon')}
        <input type="search" class="wdx-oc-q" data-wdx-oc-q placeholder="Search every piece" aria-label="Search every piece" autocomplete="off" spellcheck="false" enterkeyhint="search">
        <button type="button" class="wdx-oc-qx" data-wdx-oc-qx aria-label="Clear the search" hidden>${icon('x')}</button>
      </div>
      <div class="wdx-oc-filters" data-wdx-oc-filters role="group" aria-label="Category"></div>
      <div class="wdx-oc-scroll" data-wdx-oc-scroll tabindex="0">
        <div class="wdx-oc-space" data-wdx-oc-space role="grid" aria-label="NPC clothes"></div>
        <p class="wdx-oc-empty" data-wdx-oc-empty hidden>Nothing matches. Try fewer words, another category or fewer filters.</p>
        <p class="wdx-oc-loading" data-wdx-oc-loading>Loading the wardrobe…</p>
      </div>
      <div class="wdx-oc-add">
        <div class="wdx-oc-force-warn" role="alert"><strong class="wdx-oc-force-head">Warning: forcing a piece the game did not give you</strong><span class="wdx-oc-force-body">This can make the outfit not show in the game, load a default look or a wrong skin, not carry to a console, or in rare cases stop a save loading. It is best effort from community data, it changes the bytes in your save, and it is not tested on a console. Keep a backup first.</span></div>
        <label class="wdx-oc-addlabel" for="wdx-oc-add">Add any item</label>
        <div class="wdx-oc-addrow">
          <input type="text" id="wdx-oc-add" class="wdx-oc-addinput" data-wdx-oc-add placeholder="Type or paste an item code (8 hex)" aria-label="Add any item" autocomplete="off" spellcheck="false" maxlength="10">
          <button type="button" class="btn small primary wdx-oc-addb" data-wdx-oc-addtry disabled>Try on</button>
        </div>
        <div class="wdx-oc-addinfo" data-wdx-oc-addinfo hidden></div>
      </div>
    </div>`);
    box = el.querySelector('[data-wdx-oc-root]');
    scroller = box.querySelector('[data-wdx-oc-scroll]');
    spaceEl = box.querySelector('[data-wdx-oc-space]');
    const sig = ctx.signal ? {signal: ctx.signal} : {};
    const on = (t, n, f, o) => { t.addEventListener(n, f, {...sig, ...(o || {})}); offs.push(() => t.removeEventListener(n, f, o)); };
    on(box, 'click', onClick);
    on(box, 'input', onInput);
    on(scroller, 'scroll', schedule, {passive: true});
    on(spaceEl, 'pointerover', onOver);
    on(spaceEl, 'pointerout', onOut);
    if (typeof ResizeObserver !== 'undefined') { const ro = new ResizeObserver(() => schedule()); ro.observe(scroller); offs.push(() => ro.disconnect()); }
    if (bus) {
      offs.push(bus.on('char:change', () => { if (!charFilter || charFilter !== 'both') { previewOff(); q = ''; const i = box && box.querySelector('[data-wdx-oc-q]'); if (i) i.value = ''; } if (active) draw(); }));
      offs.push(bus.on('host:update', () => { cat = {lucia: null, jason: null}; if (active) draw(); }));
      offs.push(bus.on('check:result', () => { if (active) markWorn(); }));
      offs.push(bus.on('outfit:change', () => { if (active) markWorn(); }));
    }
  }
  async function activate() {
    active = true;
    if (box) box.hidden = false;
    charFilter = charFilter || curWho();
    if (!manifest() && typeof host.loadModels3d === 'function') { try { host.loadModels3d(); } catch { /* the page says why */ } }
    // real item names: load the shipped index once, then rebuild the catalogue and redraw so hashes turn into names
    if (!NAMES) { try { loadNames().then(() => { cat = {lucia: null, jason: null}; if (active) draw(); }).catch(() => {}); } catch { /* hashes then */ } }
    try { if (ctx.data && ctx.data.load && !(ctx.data.ready && ctx.data.ready(curWho()))) await ctx.data.load(curWho()); } catch { /* icons then */ }
    draw();
  }
  function deactivate() { active = false; previewOff(); if (box) box.hidden = true; }
  function focusSearch() { try { box && box.querySelector('[data-wdx-oc-q]') && box.querySelector('[data-wdx-oc-q]').focus(); } catch { /* gone */ } }
  function refresh() { if (active) draw(); }
  function dispose() {
    if (raf && typeof cancelAnimationFrame !== 'undefined') cancelAnimationFrame(raf);
    raf = 0;
    for (const f of offs.splice(0)) { try { f(); } catch { /* gone */ } }
    if (box && box.remove) box.remove();
    el = box = scroller = spaceEl = null;
    active = false;
  }
  return {NAME, mount, activate, deactivate, refresh, focusSearch, dispose};
}
