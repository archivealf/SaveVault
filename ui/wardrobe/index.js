// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe (preview), put together (lane H; ui/wardrobe/CONTRACT.md). ui/app.js imports this file only while
// "Try the new Wardrobe (preview)" is on, and calls mount(root, host) with an element it keeps across the page's
// drawings and the host bridge (app.js nw3Host: the engine, the save's outfit draft, the 3D assets, the page's words).
// This file draws the shell (its regions), makes the shared context, imports the other modules with the page's version
// in their address, creates them in a fixed order and mounts each into its region. The modules never import each
// other: each gets the others through ctx (CONTRACT.md, "Context").
//
// The shell itself (1.62.0, wardroberedo: calmer, the character first): the bar (Lucia or Jason, Play as another
// character, Undo and Redo, and one More menu with 3D quality, Quick mode, the keyboard shortcuts and the classic
// editor), the stage, one side panel with two tabs (Browse and Looks), and under them one dock: the Wearing strip with
// the footer's status, Share and Write to save (the one primary action) at its end. Under 1024 px the side panel is a
// drawer over the stage; on a phone the stage is on top with Looks, Browse or Wearing in a bottom sheet (peek, half,
// full) and a tab bar. Arabic mirrors by itself (logical CSS only); the 3D picture never does.
export const CONTRACT_VERSION = 1;
export const PREFIX = 'wdx-';
// in creation order: what a module's create(ctx) may use is created before it
export const MODULES = Object.freeze(['bus', 'store', 'data', 'viewer', 'lighting', 'builder', 'browse', 'looks', 'share']);
// the shell's regions and the module(s) mounted into each, in this order (lane H draws 'bar', 'footer' and 'live'). The
// stage is shared: the viewer's canvas first, then lighting's controls and backdrop (CONTRACT.md 8). The overlay is
// shared too, but only the Share sheet is mounted there; lighting opens its Photo panel in it on demand.
export const REGIONS = Object.freeze({bar: 'index', looks: 'looks', stage: Object.freeze(['viewer', 'lighting']), browse: 'browse', wearing: 'builder', footer: 'index', overlay: 'share', live: 'index'});
// the performance budgets (01-ux-spec.md 3.7); lane I measures against these
export const BUDGETS = Object.freeze({
  frameMs: {desktop: 16.7, phone: 33},          // while interacting; nothing is drawn while idle
  drawCalls: 150,                               // a full outfit, web tier
  triangles: {web: 300000, hd: 1500000},
  gpuBytes: {simple: 192 << 20, web: 384 << 20, hd: 1200 << 20},
  pixelRatio: {simple: 1, web: 1.5, hd: 2},     // caps: min(devicePixelRatio, cap)
  photoMax: 4096,                               // the longest side of a photo
  longTaskMs: 50,                               // no main-thread task longer during a try-on
  firstFrameMs: {warm: 1000, cold: 2500},       // first lit frame after opening
  tryOnMs: {warm: 150, cold: 600},              // one piece on the model
  previewDelayMs: 350,                          // hover before a preview (1.60.0: was 120; passing over tiles no longer swaps pieces)
  hdParallel: 2,                                // HD fetches at a time
  domTiles: 60,                                 // Browse tiles in the DOM at once
  manifestGzipBytes: 400 * 1024,                // the per-character wardrobe manifest, over the wire
});
// the layouts by the window's width (CSS px): the widest one whose limit the width is under, else 'desktop'
export const LAYOUTS = Object.freeze([['phone', 700], ['tablet', 1024], ['compact', 1280]]);
// the phone's bottom sheet heights, smallest first
export const SHEETS = Object.freeze(['peek', 'half', 'full']);
// the keyboard shortcuts the editor answers (the help sheet lists them): [keys, English description, where]
export const SHORTCUTS = Object.freeze([
  ['Ctrl+Z', 'Undo', ''], ['Ctrl+Shift+Z, Ctrl+Y', 'Redo', ''], ['/', 'Search the clothes', ''],
  ['?', 'Show the keyboard shortcuts', ''], ['Esc', 'Close a panel, a drawer or Photo mode', ''],
  ['F6, Shift+F6', 'Go to the next or previous area', ''], ['←  →  ↑  ↓', 'Move inside a group of buttons', ''],
  ['←  →', 'Turn the character', 'stage'], ['+  -', 'Zoom in or out', 'stage'], ['1-7', 'Camera presets', 'stage'], ['R', 'Reset the camera', 'stage'],
  ['←  →  ↑  ↓', 'Move between tiles', 'browse'], ['Enter', 'Put it on', 'browse'], ['Space', 'Preview it on the model', 'browse'], ['F', 'Add to or remove from favourites', 'browse'],
  ['[  ]', 'Change its colour', 'browse'], ['Delete', 'Take the piece off', 'wearing']]);
// the editor's main areas, in the order of the page (the skip links at the top of the editor, F6): [area, English name]
export const AREAS = Object.freeze([['looks', 'Looks'], ['stage', '3D view'], ['browse', 'Browse'], ['wearing', 'Wearing']]);
// the 3D quality choices: [value, English label]; 'hdp' is High with the HD+ tier (04-hdplus-contract.md), offered only
// when the assets have it (host.models3d().manifest.hdplus)
export const QUALITY_CHOICES = Object.freeze([['simple', 'Simple'], ['web', 'Normal'], ['hd', 'High'], ['hdp', 'Highest (HD+)']]);
const STATUS_ORDER = ['refused', 'experimental', 'added', 'safe', 'unknown'];
const STATUS_TEXT = {safe: '{0} safe', added: '{0} will be added', experimental: '{0} experimental', refused: '{0} refused', unknown: '{0} not checked yet'};
const STATUS_ICON = {safe: 'check', added: 'plus', experimental: 'flask', refused: 'lock', unknown: 'help'};

let current = null;                             // the mounted editor: {root, ctx, mods, abort, offs, ui}

// the version the page was loaded at (app.js imports this file with ?v=...), passed on to every module and stylesheet
const query = () => { try { return new URL(import.meta.url).search; } catch { return ''; } };
const icon = (id, flip = false) => `<svg class="icon${flip ? ' wdx-flip' : ''}" aria-hidden="true"><use href="#i-${id}"/></svg>`;
const WHO_NAME = {lucia: 'Lucia', jason: 'Jason'};

// which layout a width gets (LAYOUTS)
export function layoutFor(width) {
  for (const [name, under] of LAYOUTS) if (width < under) return name;
  return 'desktop';
}

// the footer's words for a check: {pieces: n, counts: {status: n}} -> [[status, n]] in the order people need them
export function statusCounts(outfit, check) {
  const counts = {};
  const ids = (outfit?.pieces || []).map(p => p.id);
  for (const id of ids) { const s = check?.pieces?.[id] || 'unknown'; counts[s] = (counts[s] || 0) + 1; }
  return STATUS_ORDER.filter(s => counts[s]).map(s => [s, counts[s]]);
}

// 1.64.0 (xboxwarn): the Xbox game drops a whole outfit on load when it holds an experimental / non-wardrobe piece
// (the pieces statusCounts takes as 'experimental': a try-on piece made for someone else, or one allowed through an
// experimental switch), while a PS5 keeps the same pieces (GitHub #500, #492, #498, #491; reported many times, each
// time read as a Save Garage bug). It isn't: the pieces are written right, the Xbox build rejects them when it loads.
// So this is advisory only, never a block, and the write is unchanged. Shown in the Write sheet only when the save is
// for an Xbox (host.platform() === 'xbox': opened as an Xbox save, or the Xbox cloud console chosen) AND the outfit has
// such a piece, so a plain wardrobe outfit, and every PS5 save, never see it. `counts`: statusCounts as an object.
export const XBOX_DROP_WARN = 'On Xbox, the game may drop this outfit when it loads, because it has a piece that is not a normal wardrobe item. The same outfit keeps these pieces on PS5. If the outfit does not show in the game, that is the Xbox game and not your save.';
export function xboxDropWarning(platform, counts) {
  if (platform !== 'xbox' || !(counts && counts.experimental)) return '';
  return `<p class="wdx-warn" role="note">${icon('sign-caution')}<span>${XBOX_DROP_WARN}</span></p>`;
}

function shellHtml(who) {
  // 1.61.0 (wdxui): each button carries the character's portrait in its tube ring (the page's own avatar art)
  const b = w => `<button type="button" class="wdx-who-b" data-wdx-who="${w}" aria-pressed="${who === w}"><span class="wdx-tube" aria-hidden="true"><img src="art/${w}-avatar-256.webp" alt="" width="34" height="34" decoding="async"></span><span data-no-i18n>${WHO_NAME[w]}</span></button>`;
  const panel = (name, label, iconId) => `<section class="wdx-panel wdx-p-${name}" id="wdx-p-${name}" data-wdx-panel-of="${name}" aria-labelledby="wdx-h-${name}">
      <h3 class="wdx-ph" id="wdx-h-${name}">${icon(iconId)}<span>${label}</span></h3>
      <div class="wdx-${name}" data-wdx-region="${name}"></div></section>`;
  // 1.62.0 (wardroberedo): Browse and Looks share one side panel, one tab each (the phone keeps its tab bar and sheet)
  const tab = (name, label, iconId) => `<button type="button" class="wdx-side-t" role="tab" id="wdx-t-${name}" data-wdx-side-tab="${name}" aria-controls="wdx-p-${name}" aria-selected="${name === 'browse'}">${icon(iconId)}<span>${label}</span></button>`;
  const exp = `<span class="wdx-exp-tag">${icon('flask')}<span>Experimental</span></span>`;
  return `<div class="wdx-shell" data-wdx-shell data-wdx-quick="false" data-wdx-layout="desktop" data-wdx-who-now="${who}" data-wdx-sheet="half" data-wdx-panel="browse" data-wdx-rail="open" data-wdx-drawer="false" data-wdx-full="false" data-wdx-photo="false">
    <nav class="wdx-skip" aria-label="Skip to">${AREAS.map(([k, label]) => `<button type="button" class="wdx-skip-b" data-wdx-skip="${k}">${label}</button>`).join('')}</nav>
    <header class="wdx-bar" data-wdx-region="bar">
      <button type="button" class="wdx-sb wdx-back" data-wdx-full-off aria-label="Back to the page">${icon('chevron-right')}</button>
      <div class="wdx-who" role="group" aria-label="Lucia or Jason">${b('lucia')}${b('jason')}</div>
      <button type="button" class="wdx-chars-b" data-wdx-chars aria-haspopup="dialog">${icon('user')}<span class="wdx-chars-bt">Play as another character</span>${exp}</button>
      <span class="wdx-npc-tag" data-wdx-npc-tag hidden>${icon('user')}<span data-wdx-npc-tag-t></span></span>
      <div class="wdx-bar-end">
        <button type="button" class="wdx-quick-on" data-wdx-quick aria-pressed="false" title="No 3D view: faster, like the classic editor">${icon('gauge')}<span>Quick mode</span></button>
        <div class="wdx-hist">
          <button type="button" class="wdx-sb" data-wdx-undo aria-label="Undo" aria-keyshortcuts="Control+Z" disabled>${icon('undo', true)}</button>
          <button type="button" class="wdx-sb" data-wdx-redo aria-label="Redo" aria-keyshortcuts="Control+Shift+Z Control+Y" disabled>${icon('redo', true)}</button>
        </div>
        <button type="button" class="wdx-sb wdx-drawer-b" data-wdx-drawer-toggle aria-expanded="false" aria-controls="wdx-side" aria-label="Browse">${icon('search')}</button>
        <button type="button" class="wdx-sb wdx-full-b" data-wdx-full-on aria-label="Open the editor full screen">${icon('zoom')}</button>
        <div class="wdx-more">
          <button type="button" class="wdx-sb wdx-more-b" data-wdx-more aria-expanded="false" aria-controls="wdx-more-p" aria-label="More" title="More">${icon('dots')}</button>
          <div class="wdx-more-p" id="wdx-more-p" data-wdx-more-p role="group" aria-label="More" hidden>
            <button type="button" class="wdx-mi wdx-mi-chars" data-wdx-chars aria-haspopup="dialog">${icon('user')}<span>Play as another character</span>${exp}</button>
            <label class="wdx-mi wdx-q">${icon('sparkles')}<span>3D quality</span><select data-wdx-quality aria-label="3D quality"></select></label>
            <button type="button" class="wdx-mi wdx-quick-b" data-wdx-quick aria-pressed="false">${icon('gauge')}<span class="wdx-mi-t"><span>Quick mode</span><span class="wdx-mi-d">No 3D view: faster, like the classic editor</span></span><span class="wdx-mi-sw" aria-hidden="true"></span></button>
            <button type="button" class="wdx-mi wdx-keys-b" data-wdx-keys aria-keyshortcuts="Shift+?">${icon('keyboard')}<span>Keyboard shortcuts</span></button>
            <button type="button" class="wdx-mi wdx-classic-b" data-wdx-classic>${icon('list')}<span>Back to the classic editor</span></button>
          </div>
        </div>
      </div>
    </header>
    <section class="wdx-stage" data-wdx-region="stage" aria-label="3D view"></section>
    <div class="wdx-split" data-wdx-split role="separator" tabindex="0" aria-orientation="vertical" aria-controls="wdx-side" aria-label="Resize Browse" aria-valuemin="0" aria-valuemax="100" aria-valuenow="50"><span aria-hidden="true"></span></div>
    <button type="button" class="wdx-grip" data-wdx-grip aria-label="Resize the panel" aria-expanded="true"><span aria-hidden="true"></span></button>
    <div class="wdx-side" id="wdx-side" data-wdx-side>
      <div class="wdx-side-tabs" role="tablist" aria-label="Wardrobe panels" data-wdx-rove="side">${tab('browse', 'Browse', 'grid')}${tab('looks', 'Looks', 'sparkles')}</div>
      ${panel('browse', 'Browse', 'grid')}
      ${panel('looks', 'Looks', 'sparkles')}
    </div>
    <section class="wdx-wearbox" id="wdx-p-wearing" data-wdx-panel-of="wearing" aria-label="Wearing"><div class="wdx-wearing" data-wdx-region="wearing"></div></section>
    <footer class="wdx-foot" data-wdx-region="footer">
      <div class="wdx-sum" data-wdx-sum aria-live="off"><p class="wdx-status" data-wdx-status>Try things on. Nothing changes in your save until you write it.</p><ul class="wdx-counts" data-wdx-counts></ul></div>
      <p class="wdx-load" data-wdx-load hidden><span class="wdx-load-t" data-wdx-load-t></span><span class="wdx-load-bar" aria-hidden="true"><span data-wdx-load-fill></span></span></p>
      <p class="wdx-fnote" data-wdx-fnote hidden></p>
      <div class="wdx-acts">
        <button type="button" class="btn quiet" data-wdx-share>${icon('share')}<span>Share</span></button>
        <button type="button" class="btn primary" data-wdx-write aria-haspopup="dialog">${icon('save')}<span data-wdx-write-t>Write to save</span></button>
      </div>
      <nav class="wdx-tabs" aria-label="Wardrobe panels">
        <button type="button" class="wdx-tab" data-wdx-tab="looks" aria-pressed="false">${icon('sparkles')}<span>Looks</span></button>
        <button type="button" class="wdx-tab" data-wdx-tab="browse" aria-pressed="true">${icon('grid')}<span>Browse</span></button>
        <button type="button" class="wdx-tab" data-wdx-tab="wearing" aria-pressed="false">${icon('hanger')}<span>Wearing</span><span class="wdx-tab-n" data-wdx-tab-n data-no-i18n aria-hidden="true"></span></button>
        <button type="button" class="wdx-tab" data-wdx-share>${icon('share')}<span>Share</span></button>
        <button type="button" class="wdx-tab wdx-tab-write" data-wdx-write aria-haspopup="dialog">${icon('save')}<span>Write</span></button>
      </nav>
      <div class="wdx-snack" data-wdx-snack role="status" hidden></div>
      <dialog class="wdx-dlg" data-wdx-write-dlg aria-labelledby="wdx-write-h"></dialog>
      <dialog class="wdx-dlg wdx-keys" data-wdx-keys-dlg aria-labelledby="wdx-keys-h"></dialog>
      <dialog class="wdx-dlg wdx-chars-dlg" data-wdx-chars-dlg aria-labelledby="wdx-chars-h"></dialog>
    </footer>
    <div class="wdx-overlay" data-wdx-region="overlay"></div>
    <p class="wdx-live vh" data-wdx-region="live" role="status" aria-live="polite" aria-atomic="true"></p>
  </div>`;
}

function makeCtx(root, host, v, signal) {
  const T = typeof host.T === 'function' ? host.T : s => s;
  const ctx = {
    version: CONTRACT_VERSION, root, host, signal,
    // a text in the page's language, for text that isn't in the page (a canvas, a file name, a confirm); {0}, {1} filled
    // (numbers go in first, so the page finds the text as it finds any text with numbers; other values after)
    t(s, ...args) {
      const fill = x => String(x).replace(/\{(\d+)\}/g, (m, i) => (args[i] ?? m));
      return args.every(a => typeof a === 'number' || /^\d+$/.test(String(a))) ? String(T(fill(s))) : fill(T(s));
    },
    esc: typeof host.esc === 'function' ? host.esc : s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`),
    // a stylesheet of ui/wardrobe/ (by file name), added once
    css(name) {
      if (!/^[a-z0-9-]+\.css$/.test(name) || typeof document === 'undefined') return;
      const href = new URL(name, import.meta.url).pathname + v;
      if (!document.querySelector(`link[data-wdx-css="${name}"]`)) document.head.insertAdjacentHTML('beforeend', `<link rel="stylesheet" href="${href}" data-wdx-css="${name}">`);
    },
    region: name => root.querySelector(`[data-wdx-region="${name}"]`),
    // the live region (screen readers): English in, the page's language out; the same words twice are read twice
    announce(text) {
      const el = ctx.region('live');
      if (!el) return;
      const s = text ? ctx.t(String(text)) : '';
      el.textContent = '';
      if (s) setTimeout(() => { if (!signal.aborted) el.textContent = s; }, 60);
    },
    // the shell's layout now: 'desktop' | 'compact' | 'tablet' | 'phone' (LAYOUTS); layout:change says when it changes
    layout: () => root.querySelector('[data-wdx-shell]')?.dataset.wdxLayout || 'desktop',
    // dress the other character (as the bar's Lucia and Jason buttons do): char:change, the catalogue, the 3D view
    setWho: who => setWho(ctx, who),
    prefs: {
      get(k, d = null) { try { const p = JSON.parse(localStorage.getItem('sg-wdx-prefs') || '{}'); return k in p ? p[k] : d; } catch { return d; } },
      set(k, val) { try { const p = JSON.parse(localStorage.getItem('sg-wdx-prefs') || '{}'); p[k] = val; localStorage.setItem('sg-wdx-prefs', JSON.stringify(p)); } catch { /* storage off */ } },
    },
  };
  return ctx;
}

// ---- the shell's own parts, all reading the ctx of the mounted editor
const shell = ctx => ctx.root.querySelector('[data-wdx-shell]');
const q = (ctx, sel) => ctx.root.querySelector(sel);
const qa = (ctx, sel) => [...ctx.root.querySelectorAll(sel)];

// ---- moving around with the keyboard (1.60.0): one Tab stop per group of buttons, skip links and F6 between areas
// A group is any element with data-wdx-rove (a module marks its own: the camera presets, the categories, a list of
// looks). Its buttons keep one of them in the Tab order: the one last focused, else the pressed or current one, else the
// first; the arrows (left and right mirrored right to left), Home and End move between them. A module's own keys come
// first (a handler that calls preventDefault keeps the key). The Wearing strip and Browse's tiles do this themselves.
const ROVE_ITEM = 'button:not([disabled])';
// a button's key in its group (kept across drawings): its data-* attributes and its list row's, else its words
const roveKey = b => [...b.attributes, ...(b.closest('li')?.attributes || [])].filter(a => a.name.startsWith('data-')).map(a => `${a.name}=${a.value}`).join('&') || (b.textContent || '').trim();
function roveItems(g) {
  return [...g.querySelectorAll(ROVE_ITEM)].filter(b => b.closest('[data-wdx-rove]') === g && !b.closest('form, [hidden]') && b.getClientRects().length);
}
function roveFix(me, g) {
  const items = roveItems(g);
  if (!items.length) return;
  const kept = me.rove.get(g.dataset.wdxRove);
  const on = items.find(b => kept && roveKey(b) === kept) || items.find(b => b.matches('[aria-pressed="true"], [aria-current]:not([aria-current="false"]), [aria-selected="true"], .wdx-is-on')) || items[0];
  for (const b of g.querySelectorAll(ROVE_ITEM)) if (b.closest('[data-wdx-rove]') === g && !b.closest('form')) b.tabIndex = b === on ? 0 : -1;
}
function roveAll(me) {
  me.roveT = 0;
  for (const g of me.root.querySelectorAll('[data-wdx-rove]')) roveFix(me, g);
}
function roveSoon(me) {
  if (me.roveT || typeof requestAnimationFrame !== 'function') return;
  me.roveT = requestAnimationFrame(() => { if (current === me) roveAll(me); });
}
function roveKeys(me, e) {
  const b = e.target.closest?.(ROVE_ITEM), g = b?.closest('[data-wdx-rove]');
  if (!g || !me.root.contains(g) || e.ctrlKey || e.metaKey || e.altKey) return false;
  const items = roveItems(g), i = items.indexOf(b);
  if (i < 0) return false;
  const rtl = getComputedStyle(g).direction === 'rtl';
  const step = {ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1, ArrowDown: 1, ArrowUp: -1}[e.key];
  const to = e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1 : step ? (i + step + items.length) % items.length : -1;
  if (to < 0) return false;
  e.preventDefault();
  me.rove.set(g.dataset.wdxRove, roveKey(items[to]));
  for (const x of items) x.tabIndex = x === items[to] ? 0 : -1;
  items[to].focus();
  return true;
}
// the first place to land in an area: Browse's search, the Wearing strip's chip, the 3D view itself, Looks' first button
function areaTarget(ctx, area) {
  const tabbable = el => el && [...el.querySelectorAll('button, input, select, [tabindex]')].find(x => x.tabIndex >= 0 && !x.disabled && !x.closest('[hidden], [inert]') && x.getClientRects().length);
  if (area === 'stage') return q(ctx, '[data-wdx-canvas]') || tabbable(ctx.region('stage'));
  if (area === 'browse') return q(ctx, '[data-wdx-q]') || tabbable(ctx.region('browse'));
  if (area === 'wearing') return q(ctx, '[data-wdx-region="wearing"] [data-wdx-b="select"][tabindex="0"]') || tabbable(ctx.region('wearing'));
  return tabbable(q(ctx, '[data-wdx-panel-of="looks"]'));
}
// go to an area: open what holds it first (the tablet's drawer, the phone's sheet), then focus its first place
function goArea(ctx, area) {
  const me = current, sh = shell(ctx);
  if (!me || !sh) return;
  const L = sh.dataset.wdxLayout;
  if (area === 'stage' && sh.dataset.wdxQuick === 'true') return;            // no 3D view in Quick mode
  if (ctx.store.get().ui.photo && area !== 'stage') ctx.lighting.closePhoto?.();
  if ((area === 'browse' || area === 'looks') && L === 'tablet' && !me.ui.drawer) { me.ui.drawer = true; applyUi(ctx); }
  if (L === 'phone' && area !== 'stage') { me.ui.full = true; openPanel(ctx, area); applyUi(ctx); }
  else if (area === 'browse' || area === 'looks') openPanel(ctx, area);       // the side panel's tab
  const go = () => { const t = areaTarget(ctx, area); if (t) { t.focus({preventScroll: true}); t.scrollIntoView?.({block: 'nearest'}); } };
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(go); else go();
}
// the area the focus is in (null in the bar or the footer), for F6
function areaOf(ctx, el) {
  if (!el?.closest) return null;
  if (el.closest('[data-wdx-panel-of="looks"]')) return 'looks';
  if (el.closest('[data-wdx-region="stage"]')) return 'stage';
  if (el.closest('[data-wdx-panel-of="browse"]')) return 'browse';
  if (el.closest('[data-wdx-panel-of="wearing"]')) return 'wearing';
  return null;
}

// Quick mode (1.60.0): the editor without its 3D view (the viewer pauses: no model, no loads), Browse in the stage's
// place; kept per browser in ctx.prefs 'quick'. "Basic is one click away", as the classic editor is
function setQuick(ctx, on, say = true) {
  const sh = shell(ctx);
  if (!sh) return;
  on = !!on;
  ctx.prefs.set('quick', on);
  sh.dataset.wdxQuick = String(on);
  for (const b of qa(ctx, 'button[data-wdx-quick]')) b.setAttribute('aria-pressed', String(on));
  if (on && ctx.store?.get().ui.photo) ctx.lighting?.closePhoto?.();
  applyUi(ctx);
  try { ctx.viewer?.pause?.(on); } catch (e) { ctx.bus?.emit('error', {module: 'index', code: 'quick', detail: String(e?.message || e)}); }
  if (say) ctx.announce(on ? 'Quick mode on: the 3D view is off.' : 'Quick mode off: the 3D view is back.');
}

function syncBar(ctx) {
  const {store} = ctx, who = store.get().who, sh = shell(ctx);
  if (!sh) return;
  sh.dataset.wdxWhoNow = who;
  for (const b of qa(ctx, '[data-wdx-who]')) b.setAttribute('aria-pressed', String(b.dataset.wdxWho === who));
  const u = q(ctx, '[data-wdx-undo]'), r = q(ctx, '[data-wdx-redo]'), h = store.history(who);
  if (u) { u.disabled = !store.canUndo(who); u.title = u.disabled ? ctx.t('Undo') : `${ctx.t('Undo')}: ${ctx.t(h.undo[h.undo.length - 1] || '')}`; }
  if (r) { r.disabled = !store.canRedo(who); r.title = r.disabled ? ctx.t('Redo') : `${ctx.t('Redo')}: ${ctx.t(h.redo[h.redo.length - 1] || '')}`; }
}

// the 3D quality picker (its options are in the page's language: a select's text isn't translated by the page)
function drawQuality(ctx) {
  const sel = q(ctx, '[data-wdx-quality]');
  if (!sel) return;
  sel.setAttribute('aria-label', ctx.t('3D quality'));         // the page's translator leaves a <select> alone
  const hasHdp = !!ctx.host.models3d?.()?.manifest?.hdplus;
  const now = ctx.store.get().quality === 'hd' && hasHdp && ctx.prefs.get('hdplus', false) ? 'hdp' : ctx.store.get().quality;
  sel.innerHTML = QUALITY_CHOICES.filter(([k]) => k !== 'hdp' || hasHdp)
    .map(([k, label]) => `<option value="${k}"${k === now ? ' selected' : ''}>${ctx.esc(ctx.t(label))}</option>`).join('');
}

function setQuality(ctx, choice) {
  const hdplus = choice === 'hdp', quality = hdplus ? 'hd' : choice;
  if (!['simple', 'web', 'hd'].includes(quality)) return;
  ctx.prefs.set('hdplus', hdplus);
  ctx.store.set({quality});
  ctx.bus.emit('quality:change', {quality, hdplus});
  try { ctx.host.setQuality?.(quality); } catch (e) { ctx.bus.emit('error', {module: 'index', code: 'quality', detail: String(e?.message || e)}); }
}

// the footer: what is on, the check's words per status, and whether Write to save can go
function drawFooter(ctx) {
  const me = current;
  if (!me || !ctx.store) return;
  const st = ctx.store.get(), o = ctx.store.outfit(st.who), n = o.pieces.length;
  const status = q(ctx, '[data-wdx-status]'), list = q(ctx, '[data-wdx-counts]'), sum = q(ctx, '[data-wdx-sum]');
  if (sum) sum.dataset.wdxEmpty = String(!n);
  const check = me.ui.check[st.who];
  const tabN = q(ctx, '[data-wdx-tab-n]');
  if (tabN) tabN.textContent = n ? String(n) : '';
  if (status) status.textContent = !n ? (me.ui.touched ? 'Nothing on yet. Pick clothes in Browse, or start from a look.' : 'Try things on. Nothing changes in your save until you write it.')
    : n === 1 ? '1 piece on.' : `${n} pieces on.`;
  if (list) {
    list.innerHTML = n && check ? statusCounts(o, check).map(([s, k]) => `<li class="wdx-st wdx-st-${s}">${icon(STATUS_ICON[s])}<span>${STATUS_TEXT[s].replace('{0}', k)}</span></li>`).join('') : '';
  }
  const demo = !!ctx.host.demo, file = ctx.host.file?.() || '';
  for (const b of qa(ctx, '[data-wdx-write]')) {
    b.classList.toggle('wdx-is-demo', demo);
    if (!b.classList.contains('wdx-tab')) b.classList.toggle('primary', !demo && !!file && n > 0);
    b.setAttribute('aria-disabled', String(!demo && (!file || !n)));
  }
  const t = q(ctx, '[data-wdx-write-t]');
  if (t) t.textContent = demo ? 'Write to a save (in the app)' : 'Write to save';
}

function drawLoad(ctx, p) {
  const el = q(ctx, '[data-wdx-load]');
  if (!el) return;
  const hd = p?.hd || {done: 0, total: 0}, loaded = Number(p?.loaded) || 0, total = Number(p?.total) || 0;
  let text = '', frac = 1;
  if (total && loaded < total) { text = `Loading ${loaded} of ${total}`; frac = loaded / total; }
  else if (hd.total && hd.done < hd.total) { text = `HD ${hd.done} of ${hd.total}`; frac = hd.done / hd.total; }
  el.hidden = !text;
  q(ctx, '[data-wdx-load-t]').textContent = text;
  q(ctx, '[data-wdx-load-fill]').style.inlineSize = `${Math.round(frac * 100)}%`;
}

// a quiet line in the footer for a while (a module had a problem, the 3D view was lost)
function note(ctx, text, ms = 8000) {
  const el = q(ctx, '[data-wdx-fnote]');
  if (!el) return;
  el.textContent = text;
  el.hidden = false;
  clearTimeout(note.t);
  note.t = setTimeout(() => { el.hidden = true; }, ms);
}

// a toast with Undo (what came off, a look loaded): the shell's own, since the page's toast can't call the builder
function snack(ctx, text, kind) {
  const el = q(ctx, '[data-wdx-snack]');
  if (!el) return;
  el.className = `wdx-snack wdx-snack-${kind || 'info'}`;
  el.innerHTML = `<span>${ctx.esc(text)}</span><button type="button" class="btn small quiet" data-wdx-snack-undo>${icon('undo')}<span>Undo</span></button>
    <button type="button" class="wdx-sb wdx-snack-x" data-wdx-snack-close aria-label="Close">${icon('x')}</button>`;
  el.hidden = false;
  clearTimeout(snack.t);
  snack.t = setTimeout(() => { el.hidden = true; }, 6500);
}

// ---- the layout: which one, and the state of the rail, the drawer, the sheet and full screen
function applyUi(ctx) {
  const sh = shell(ctx), me = current;
  if (!sh || !me) return;
  const ui = ctx.store.get().ui, L = sh.dataset.wdxLayout;
  // 1.62.0 (wardroberedo): no Looks rail beside the stage any more: Looks is the side panel's second tab, drawn whole
  const rail = L === 'phone' ? 'closed' : 'open';
  sh.dataset.wdxRail = rail;
  sh.dataset.wdxSheet = SHEETS.includes(ui.sheet) ? ui.sheet : 'half';
  // the phone's sheet holds Looks, Browse or the Wearing list (elsewhere Wearing is the strip under the stage)
  sh.dataset.wdxPanel = ui.panel === 'looks' || ui.panel === 'wearing' ? ui.panel : 'browse';
  sh.dataset.wdxPhoto = String(!!ui.photo);
  sh.dataset.wdxCompare = ui.compare || '';
  sh.dataset.wdxDrawer = String(L === 'tablet' && me.ui.drawer);
  sh.dataset.wdxFull = String(L === 'phone' && me.ui.full);
  const stage = ctx.region('stage');
  if (stage) stage.setAttribute('aria-busy', String((ui.busy || 0) > 0));
  // the side panel's tabs: Browse unless Looks is picked (the phone's Wearing panel is the strip elsewhere)
  const side = sh.dataset.wdxPanel === 'looks' ? 'looks' : 'browse';
  for (const b of qa(ctx, '[data-wdx-side-tab]')) b.setAttribute('aria-selected', String(b.dataset.wdxSideTab === side));
  const db = q(ctx, '[data-wdx-drawer-toggle]');
  if (db) db.setAttribute('aria-expanded', sh.dataset.wdxDrawer);
  for (const b of qa(ctx, '[data-wdx-tab]')) b.setAttribute('aria-pressed', String(b.dataset.wdxTab === sh.dataset.wdxPanel));
  const grip = q(ctx, '[data-wdx-grip]');
  if (grip) grip.setAttribute('aria-expanded', String(sh.dataset.wdxSheet !== 'peek'));
  if (ui.rail !== rail) ctx.store.set({ui: {...ui, rail}});            // the Looks module draws itself as the rail is
  // a panel out of sight is out of the tab order too (the phone's other panel, a closed drawer)
  const quick = sh.dataset.wdxQuick === 'true', shut = L === 'tablet' && !me.ui.drawer && !quick;
  const hide = L === 'phone' ? {looks: sh.dataset.wdxPanel !== 'looks', browse: sh.dataset.wdxPanel !== 'browse', wearing: me.ui.full && sh.dataset.wdxPanel !== 'wearing'}
    : {looks: side !== 'looks' || shut, browse: side !== 'browse' || shut, wearing: false};
  for (const [k, off] of Object.entries(hide)) { const p = q(ctx, `[data-wdx-panel-of="${k}"]`); if (p) p.inert = off || !!ui.photo; }
}

function setLayout(ctx, width) {
  const sh = shell(ctx);
  if (!sh) return;
  const L = layoutFor(width);
  if (sh.dataset.wdxLayout === L) return;
  sh.dataset.wdxLayout = L;
  if (L !== 'tablet' && current) current.ui.drawer = false;
  if (!ctx.store) return;
  applyUi(ctx);
  ctx.bus.emit('layout:change', {layout: L});
}

function setUi(ctx, patch) { ctx.store.set({ui: {...ctx.store.get().ui, ...patch}}); }

function setSheet(ctx, sheet, say = true) {
  if (!SHEETS.includes(sheet)) return;
  setUi(ctx, {sheet});
  if (say) ctx.announce({peek: 'Panel lowered.', half: 'Panel at half height.', full: 'Panel raised to full height.'}[sheet]);
}

function openPanel(ctx, panel) {
  const ui = ctx.store.get().ui;
  setUi(ctx, {panel, sheet: ui.sheet === 'peek' ? 'half' : ui.sheet});
}

// ---- the bar's More menu (1.62.0, wardroberedo): 3D quality, Quick mode, the keyboard shortcuts, the classic editor (and
// Play as another character where the bar has no room for it). A plain disclosure: Esc or a press elsewhere closes it
function setMore(ctx, open, focusBack = false) {
  const b = q(ctx, '[data-wdx-more]'), p = q(ctx, '[data-wdx-more-p]');
  if (!b || !p) return;
  p.hidden = !open;
  b.setAttribute('aria-expanded', String(!!open));
  if (open) [...p.querySelectorAll('button, select')].find(x => !x.disabled && x.getClientRects?.().length)?.focus();
  else if (focusBack) b.focus();
}

// ---- the write sheet: what changes, which outfit slot, the check's words, then the Outfit editor's path (builder.stage)
function namesOf(ctx, ids, who) {
  return ids.map(id => ({id, name: ctx.data?.item?.(id, who)?.name || ''}));   // '': no name yet (1.60.0: no raw codes)
}

async function openWrite(ctx) {
  const me = current, dlg = q(ctx, '[data-wdx-write-dlg]');
  if (!me || !dlg) return;
  const {host, store} = ctx, who = store.get().who, o = store.outfit(who), E = ctx.esc;
  const close = `<button type="button" class="btn" data-wdx-dlg-close>Close</button>`;
  const shellOf = (title, body, acts) => `<div class="wdx-dlg-box"><h2 id="wdx-write-h" tabindex="-1">${title}</h2>${body}<div class="wdx-dlg-acts">${acts}</div></div>`;
  if (host.demo) {
    dlg.innerHTML = shellOf('Writing needs the Save Garage app', `<p>The demo can’t change a save. Everything else works here: dress Lucia and Jason, share the look as a code and take photos.</p>`,
      `<a class="btn primary" href="/download">${icon('download')}<span>Download Save Garage</span></a><button type="button" class="btn" data-wdx-dlg-close>Keep exploring</button>`);
  } else if (!host.file?.()) {
    dlg.innerHTML = shellOf('Open a save first', '<p>Pick one of your saves, then come back here to put this outfit into one of its outfit slots.</p>', close);
  } else if (!o.pieces.length) {
    dlg.innerHTML = shellOf('Nothing to write yet', '<p>Put something on first. Pick clothes in Browse, or start from a look.</p>', close);
  } else {
    dlg.innerHTML = shellOf('Write this outfit to your save', '<p class="wdx-dlg-wait" role="status">Reading the outfit slots…</p>', close);
    show(dlg);
    try { await host.outfitEditor?.(); } catch { /* the slots list says so */ }
    if (!dlg.open || current !== me) return;
    const slots = (host.outfitSlots?.(who) || []).filter(s => s.listed !== false);
    const d = ctx.builder.diff(who), check = me.ui.check[who], counts = Object.fromEntries(statusCounts(o, check));
    const row = (label, ids, cls) => ids.length ? `<div class="wdx-wdiff ${cls}"><h3>${label}</h3><ul>${namesOf(ctx, ids, who).map(x => (x.name ? `<li data-no-i18n>${E(x.name)}</li>` : '<li>Piece (no name yet)</li>')).join('')}</ul></div>` : '';
    const pick = o.slot && slots.some(s => s.slot === o.slot) ? o.slot : (slots.find(s => s.free) || slots[0] || {}).slot || '';
    const opt = s => `<option value="${E(s.slot)}"${s.slot === pick ? ' selected' : ''}>${E(ctx.t('Outfit {0}', s.number))}${s.name ? E(` · ${s.name}`) : ''}${s.empty ? E(` · ${ctx.t('Empty')}`) : ''}</option>`;
    const body = `${row('Comes on', d.added, 'wdx-wdiff-on')}${row('Comes off', d.removed, 'wdx-wdiff-off')}${row('Worn differently', d.changed.map(c => c.id), 'wdx-wdiff-changed')}
      ${!d.added.length && !d.removed.length && !d.changed.length ? '<p>This is the outfit as it is in your save.</p>' : ''}
      <ul class="wdx-counts">${statusCounts(o, check).map(([s, k]) => `<li class="wdx-st wdx-st-${s}">${icon(STATUS_ICON[s])}<span>${STATUS_TEXT[s].replace('{0}', k)}</span></li>`).join('')}</ul>
      ${slots.length ? `<label class="wdx-field"><span>Outfit slot</span><select data-wdx-slot>${slots.map(opt).join('')}</select></label><p class="wdx-fine" data-wdx-slot-note></p>`
        : '<p class="wdx-warn">This save has no outfit slot the editor can write to.</p>'}
      ${counts.refused ? refusedHtml(ctx, who, o) : ''}
      ${counts.experimental ? `<p class="wdx-fine">${icon('flask')}<span>Experimental pieces are in this outfit. The game may not show them.</span></p>` : ''}
      ${xboxDropWarning(host.platform?.(), counts)}
      <p class="wdx-fine">This puts the outfit in your edits, as the Outfit editor does. Nothing is written until you press Save edits to this save.</p>
      ${npcWear(ctx, who, o, d)}`;
    const ok = slots.length && !counts.refused;
    dlg.innerHTML = shellOf('Write this outfit to your save', body,
      `<button type="button" class="btn" data-wdx-dlg-close>Cancel</button><button type="button" class="btn primary" data-wdx-write-go ${ok ? '' : 'disabled'}>${icon('save')}<span>Add to my edits</span></button>`);
    const sel = dlg.querySelector('[data-wdx-slot]'), noteEl = dlg.querySelector('[data-wdx-slot-note]');
    const say = () => {
      const s = slots.find(x => x.slot === sel?.value);
      if (!noteEl) return;
      noteEl.textContent = !s ? '' : s.staged ? 'Saved outfits is changing this slot. Pick another one, or undo it there first.' : s.free ? 'This slot is free.' : 'This replaces the outfit in this slot.';
      const go = dlg.querySelector('[data-wdx-write-go]');
      if (go) go.disabled = !ok || !s || !!s.staged;
    };
    sel?.addEventListener('change', say);
    say();
    dlg.querySelector('h2')?.focus();
    return;
  }
  show(dlg);
  dlg.querySelector('h2')?.focus();
}

// 1.60.0 (npcdress): Wear it now, for a character with an NPC look on (host.wearNow): the outfit's clothes go into the
// outfit the character has on, with the look's face, hair and body kept there (engine npcdress.py)
function npcWear(ctx, who, o, d) {
  const x = npcLook(ctx, who);
  if (!x || x.own) return '';
  let staged = null;
  try { staged = ctx.host.wornNow?.(who) || null; } catch { staged = null; }
  // a piece refused for an outfit slot can still be worn now when the outfit worn holds it already (the look's own
  // clothes, only NPCs wear them: GitHub #312); one put on here that is refused stops it (the engine refuses it too)
  const added = new Set(d?.added || []), exp = !!charsInfo(ctx)?.experimental;
  const blocked = (o?.pieces || []).some(p => added.has(p.id) && ctx.builder.status?.(p.id, who) === 'refused');
  return `<div class="wdx-npc-wear"><p class="wdx-npc-t">${icon('user')}<span>${ctx.esc(x.label)}</span></p><p class="wdx-fine">${ctx.esc(NPC_WEAR)}</p>
    ${staged ? `<p class="wdx-fine" role="status">${icon('check')}<span>${ctx.esc(ctx.t('Worn now when you save: {0} pieces, with the NPC look kept.', staged.length))}</span></p>
      <button type="button" class="btn quiet" data-wdx-wear-undo>Don’t wear it now</button>`
      : `<button type="button" class="btn" data-wdx-wear-now${exp && !blocked ? '' : ' disabled'}>${icon('hanger')}<span>Wear it now with this look</span></button>${exp ? '' : '<p class="wdx-fine">Turn on Experimental options at the top of Wardrobe and gear to use it.</p>'}`}</div>`;
}
function wearNow(ctx, on) {
  const who = ctx.store.get().who, dlg = q(ctx, '[data-wdx-write-dlg]');
  const kits = on ? (ctx.builder.target(who)?.kits || []) : null;
  let ok = false;
  try { ok = !!ctx.host.wearNow?.(who, kits); } catch { ok = false; }
  const text = !ok ? 'Wear it now needs an NPC look and Experimental options on.' : on ? 'These clothes go on over the NPC look when you save.' : 'It won’t be worn now. The outfit stays in your edits.';
  ctx.announce(text);
  ctx.host.toast?.(ctx.t(text), ok ? 'ok' : 'error');
  if (ok) dlg?.close?.();
}

// 1.60.0 (outfitsize-160; Discord 1581313397792833556, frogy0211: Cyborg mask and Necktie, model 2 refused with Lucia,
// the switch they needed out of sight): the pieces that stop the write, by name, and for the ones the outfit's own
// "Allow pieces the game hasn't given" lets through, the button that turns it on here (builder.blockers)
const ALLOW_NEED = {lucia: 'These pieces need “Allow pieces the game hasn’t given Lucia (this outfit only)”:',
  jason: 'These pieces need “Allow pieces the game hasn’t given Jason (this outfit only)”:'};
function pieceNames(ctx, ids, who) {
  return namesOf(ctx, ids, who).map(x => (x.name ? `<span class="wdx-tag" data-no-i18n>${ctx.esc(x.name)}</span>` : '<span class="wdx-tag">Piece (no name yet)</span>')).join(' ');
}
function refusedHtml(ctx, who, o) {
  let bl = [];
  try { bl = ctx.builder.blockers?.(who) || []; } catch { bl = []; }
  const allow = bl.filter(b => b.need === 'allow').flatMap(b => b.ids), rest = bl.filter(b => b.need !== 'allow');
  if (!allow.length || o.allowUnwritten) return `<p class="wdx-warn" role="alert">${icon('lock')}<span>Some pieces can’t be written. Take off the ones marked refused first.</span></p>`;
  return `<div class="wdx-warn" role="alert"><p>${icon('lock')}<span>${ALLOW_NEED[who] || ALLOW_NEED.lucia}</span> ${pieceNames(ctx, allow, who)}</p>
    <p class="wdx-fine">Allowed pieces are experimental: the game may hide the outfit or drop the piece. Or take them off.</p>
    ${rest.length ? '<p class="wdx-fine">Other pieces can’t be written either. Problems and options, under the pieces you wear, says why.</p>' : ''}
    <button type="button" class="btn small" data-wdx-write-allow>${icon('check-circle')}<span>Allow them for this outfit</span></button></div>`;
}
async function writeAllow(ctx) {
  const who = ctx.store.get().who, dlg = q(ctx, '[data-wdx-write-dlg]');
  const slot = dlg?.querySelector('[data-wdx-slot]')?.value || '';
  if (slot && ctx.store.outfit(who).slot !== slot) ctx.builder.apply({type: 'slot', slot, who});
  ctx.builder.apply({type: 'allow', on: true, who});
  try { await ctx.builder.check(who); } catch { /* the dialog says what the last check said */ }
  ctx.announce('Allowed for this outfit. Pieces the game hasn’t given can now be saved in it (experimental).');
  if (dlg?.open) openWrite(ctx);
}

// a write refused (builder.stage's {code, names, need}): what stops it, the pieces by name, and what to do
function writeWhy(ctx, who, r) {
  const names = (r.names || []).join(', '), n = names ? [names] : [];
  const W = WHO_NAME[who] || 'Lucia';
  const say = (withNames, without) => (n.length ? ctx.t(withNames, ...n) : ctx.t(without));
  if (r.need === 'allow') return say(W === 'Jason' ? 'These pieces need “Allow pieces the game hasn’t given Jason (this outfit only)”: {0}. Turn it on under Problems and options, or take them off, then add the outfit again.'
    : 'These pieces need “Allow pieces the game hasn’t given Lucia (this outfit only)”: {0}. Turn it on under Problems and options, or take them off, then add the outfit again.',
  W === 'Jason' ? 'Some pieces need “Allow pieces the game hasn’t given Jason (this outfit only)”. Turn it on under Problems and options, or take them off, then add the outfit again.'
    : 'Some pieces need “Allow pieces the game hasn’t given Lucia (this outfit only)”. Turn it on under Problems and options, or take them off, then add the outfit again.');
  if (r.need === 'untested') return say('These pieces need “Allow pieces with an untested way of wearing”: {0}. Turn it on under Problems and options, or take them off.',
    'Some pieces need “Allow pieces with an untested way of wearing”. Turn it on under Problems and options, or take them off.');
  if (r.code === 'unknown_label') return ctx.t('The outfit’s name isn’t one the game uses here. Pick another name, or turn on “Also save untested ways of wearing a piece and untested names” under Problems and options.');
  if (r.need === 'ack') return say('These pieces are worn in a way the game hasn’t used for them: {0}. Wear them the usual way, or turn on “Also save untested ways of wearing a piece and untested names” under Problems and options.',
    'A piece is worn in a way the game hasn’t used for it. Wear it the usual way, or turn on “Also save untested ways of wearing a piece and untested names” under Problems and options.');
  const fixed = {no_engine: 'Writing needs the Save Garage app.', no_slot: 'Pick an outfit slot first.', timeout: 'The outfit didn’t reach your edits. Try again.',
    empty_outfit: 'Put something on first. Pick clothes in Browse, or start from a look.', slot_worn: 'That outfit slot holds the outfit being worn now. Pick another slot.',
    too_many_kits: 'That’s too many pieces for one outfit.', options_not_staged: 'Your experimental options didn’t reach your edits. Reload the page and try again.'}[r.code];
  if (fixed) return ctx.t(fixed);
  if (r.code === 'slot_clash') return say('These pieces sit at the same place on the body, which hides the outfit in the game: {0}. Keep one of them.',
    'Two pieces sit at the same place on the body, which hides the outfit in the game. Keep one of them.');
  return say('These pieces can’t be saved in an outfit: {0}. Take them off. Problems and options, under the pieces you wear, says why.',
    'The outfit couldn’t go into your edits. Problems and options, under the pieces you wear, says why.');
}

function show(dlg) {
  if (dlg.open) return;
  try { dlg.showModal(); } catch { dlg.setAttribute('open', ''); }
}

async function writeGo(ctx) {
  const me = current, dlg = q(ctx, '[data-wdx-write-dlg]'), who = ctx.store.get().who;
  const slot = dlg?.querySelector('[data-wdx-slot]')?.value || '';
  if (!me || !slot) return;
  const go = dlg.querySelector('[data-wdx-write-go]');
  if (go) { go.disabled = true; go.setAttribute('aria-busy', 'true'); }
  if (ctx.store.outfit(who).slot !== slot) ctx.builder.apply({type: 'slot', slot, who});
  const number = (ctx.host.outfitSlots?.(who) || []).find(s => s.slot === slot)?.number || '';
  const done = new Promise(res => {
    const off = ctx.bus.on('write:done', d => { if (!d || d.who === who) { off(); clearTimeout(t); res(d || {ok: false, code: 'unknown'}); } });
    const t = setTimeout(() => { off(); res({ok: false, code: 'timeout'}); }, 15000);
  });
  ctx.bus.emit('write:request', {who});
  const r = await done;
  if (current !== me) return;
  dlg.close?.();
  if (r.ok && me.ui.full && shell(ctx)?.dataset.wdxLayout === 'phone') { me.ui.full = false; applyUi(ctx); }   // the page's Save edits bar shows again
  if (r.ok) {
    const text = ctx.t('It’s in outfit {0} now. Press Save edits to this save to write it.', number);
    ctx.announce(text);
    ctx.host.toast?.(text, 'ok');
  } else {
    const why = writeWhy(ctx, who, r);
    ctx.announce(why);
    ctx.host.toast?.(why, 'error');
  }
}

function openKeys(ctx) {
  const dlg = q(ctx, '[data-wdx-keys-dlg]');
  if (!dlg) return;
  const group = (where, title) => `<h3>${title}</h3><dl class="wdx-keys-l">${SHORTCUTS.filter(s => s[2] === where)
    .map(([k, what]) => `<div><dt>${k.split(', ').map(x => `<kbd data-no-i18n>${ctx.esc(x)}</kbd>`).join(' ')}</dt><dd>${what}</dd></div>`).join('')}</dl>`;
  dlg.innerHTML = `<div class="wdx-dlg-box"><h2 id="wdx-keys-h" tabindex="-1">Keyboard shortcuts</h2>
    ${group('', 'Anywhere in the editor')}${group('stage', 'On the 3D view')}${group('browse', 'In Browse')}
    <div class="wdx-dlg-acts"><button type="button" class="btn" data-wdx-dlg-close>Close</button></div></div>`;
  show(dlg);
  dlg.querySelector('h2')?.focus();
}

// ---- Play as another character (1.57.0, wardrobeux; CONTRACT.md 3: host.charLooks, useCharLook, goTo). Who is dressed
// (Lucia or Jason), and the Character looks the save offers each of them (Vicki, Mandy and the others, engine
// charlooks.py), staged through Character looks' own handler in the page, with its Experimental gate and its warning.
// Which parts change, putting the own look back and the player model swap stay on their pages (goTo).
const CHAR_NOW = {lucia: {own: 'Lucia’s look now: her own.', mixed: 'Lucia’s look now: a mix of looks.'},
  jason: {own: 'Jason’s look now: his own.', mixed: 'Jason’s look now: a mix of looks.'}};
const CHAR_TIPS = ['Load the save as Jason, then switch to Lucia.', 'If the look doesn’t show, load the save a second time.',
  'Another save slot may keep the look until you load that slot again.'];
function charsInfo(ctx) { try { return ctx.host.charLooks?.() || null; } catch { return null; } }
// the Looks card's name tags: the characters on offer, the dressed character's first (game names, never translated)
function charsCard(ctx) {
  const el = q(ctx, '[data-wdx-chars-names]');
  if (!el) { drawNpc(ctx); return; }                // (1.62.0: no card any more; the picker is in the Characters sheet)
  const R = charsInfo(ctx), who = ctx.store?.get().who === 'jason' ? 'jason' : 'lucia', other = who === 'jason' ? 'lucia' : 'jason';
  const names = R ? [...(R.who?.[who]?.presets || []), ...(R.who?.[other]?.presets || [])].map(p => String(p.name || '').trim()).filter((x, i, a) => x && a.indexOf(x) === i) : [];
  const text = names.length ? names.slice(0, 3).join(' · ') + (names.length > 3 ? ` +${names.length - 3}` : '') : '';
  if (el.textContent !== text) el.textContent = text;
  el.hidden = !text;
  drawNpc(ctx);
}
// 1.60.0 (npcdress; the owner: dress the NPC swap models in the Wardrobe too): which model the character is dressed as
// ("Dressing Lucia as Mandy", in the bar and at the top of Looks), the model picker (the character's own look and NPC
// swap's looks: host.pickModel, Character looks' own actions, as NPC swap stages them) and the notes. The 3D view keeps
// the player's own model: the 3D assets have no models of the game's other people. Wear it now is in the Write sheet.
const NPC_GROUPS = [['confirmed', 'Confirmed by working saves'], ['story', 'Story characters'], ['people', 'Other people']];
const NPC_NOTE = 'The clothes here are the ones the character can buy in the game. Pieces only NPCs wear can’t go into a saved outfit: the game leaves that outfit empty. To wear the NPC’s own clothes, tick the look’s clothes option in NPC swap.';
const NPC_WEAR = 'A saved outfit can’t hold the NPC’s face, so wearing it at a wardrobe in the game may bring the own face back. Wear it now puts the clothes into the outfit the character has on, and keeps the NPC’s face, hair and body there.';
const NPC_3D = 'The 3D view keeps the player’s own model: there are no 3D models of the game’s other people yet.';
function npcLook(ctx, who) { try { return ctx.host.npcLook?.(who) || null; } catch { return null; } }
function drawNpc(ctx) {
  const el = q(ctx, '[data-wdx-npc]'), tag = q(ctx, '[data-wdx-npc-tag]');
  if (!el) return;
  const who = ctx.store?.get().who === 'jason' ? 'jason' : 'lucia', L = charsInfo(ctx)?.who?.[who], x = npcLook(ctx, who);
  const npc = !!x && !x.own, label = npc ? x.label : `Dressing ${WHO_NAME[who]}`, E = ctx.esc;
  if (tag) {
    tag.hidden = !npc;
    const t = tag.querySelector('[data-wdx-npc-tag-t]');
    if (t && t.textContent !== label) t.textContent = label;
  }
  if (!L || !Array.isArray(L.presets)) { el.hidden = true; el.textContent = ''; delete el.dataset.wdxNpcKey; return; }
  const exp = !!charsInfo(ctx)?.experimental, sel = npc && x.id ? x.id : '', g = p => p.confirmed ? 'confirmed' : p.kind === 'people' ? 'people' : 'story';
  // (1.61.0, wdx3d: lane A's hook) the "keeps the player's own model" note only while the stage doesn't draw the NPC's own
  const m3 = !!sel && (() => { try { return ctx.viewer?.stats?.()?.model === sel; } catch { return false; } })();
  const key = JSON.stringify([who, label, sel, exp, !!x?.staged, L.presets.length, m3]);
  el.hidden = false;
  if (el.dataset.wdxNpcKey === key) return;                  // the same: no redraw (keeps the picker's focus)
  el.dataset.wdxNpcKey = key;
  const own = ctx.t(who === 'jason' ? 'Jason (his own look)' : 'Lucia (her own look)');
  const opts = NPC_GROUPS.map(([k, l]) => { const list = L.presets.filter(p => g(p) === k);
    return list.length ? `<optgroup label="${E(ctx.t(l))}">${list.map(p => `<option value="${E(p.id)}"${p.id === sel ? ' selected' : ''}>${E(p.name)}</option>`).join('')}</optgroup>` : ''; }).join('');
  el.innerHTML = `<p class="wdx-npc-t">${icon('user')}<span>${E(label)}</span></p>
    <span class="wdx-exp-tag">${icon('flask')}<span>Experimental, not tested on a PS5 yet</span></span>
    <label class="wdx-field wdx-npc-pick"><span>Model to dress</span><select data-wdx-model aria-describedby="wdx-npc-note"${exp ? '' : ' disabled'}><option value=""${sel ? '' : ' selected'}>${E(own)}</option>${opts}</select></label>
    ${exp ? '' : '<p class="wdx-fine">Turn on Experimental options to pick a model.</p>'}
    ${npc && x.staged ? '<p class="wdx-fine">Not in the save yet: it goes in when you press Save edits.</p>' : ''}
    <details class="wdx-npc-more"><summary>About dressing a model</summary>
      ${npc && !m3 ? `<p class="wdx-fine">${E(NPC_3D)}</p>` : ''}
      <p class="wdx-fine" id="wdx-npc-note">${E(NPC_NOTE)}</p></details>`;
}
function drawChars(ctx) {
  const me = current, dlg = q(ctx, '[data-wdx-chars-dlg]');
  if (!me || !dlg) return;
  const {host} = ctx, E = ctx.esc, now = ctx.store.get().who, R = charsInfo(ctx), exp = !!R?.experimental;
  const face = w => `<img src="art/${w}-avatar-256.webp" alt="" width="56" height="56" decoding="async">`;
  const whoTile = w => `<li><button type="button" class="wdx-ch-who wdx-is-${w}" data-wdx-chars-who="${w}" aria-pressed="${now === w}">${face(w)}<span class="wdx-ch-txt"><span class="wdx-ch-name" data-no-i18n>${WHO_NAME[w]}</span><span class="wdx-ch-sub">${now === w ? 'Dressing now' : w === 'jason' ? 'Dress Jason' : 'Dress Lucia'}</span></span>${now === w ? icon('check') : ''}</button></li>`;
  const mono = name => `<span class="wdx-ch-av" aria-hidden="true" data-no-i18n>${E(String(name || '?').trim().charAt(0).toUpperCase())}</span>`;
  // 1.61.0 (npcfaces): the look's face picture (the host's 'face', ui/npcfaces.js), bigger on hover, focus or tap;
  // none (no picture for it, or no list): the initial, as before
  const NF = globalThis.SGNpcFaces, npcFace = p => (NF && p.face ? NF.html({name: p.name, url: p.face, fallback: mono(p.name), label: ctx.t('Face preview')}) : mono(p.name));
  const section = w => {
    const c = R?.who?.[w];
    if (!c) return '';
    const h = `<h3 id="wdx-ch-h-${w}">${w === 'jason' ? 'Looks for Jason' : 'Looks for Lucia'}</h3>`;
    if (c.problem) return `<section class="wdx-ch-sec" aria-labelledby="wdx-ch-h-${w}">${h}<p class="wdx-fine">${w === 'jason' ? 'Jason’s look can’t be changed in this save' : 'Lucia’s look can’t be changed in this save'}</p></section>`;
    const nowLine = c.now === 'preset' && c.nowName ? `<p class="wdx-ch-now"><span>Look now:</span> <b data-no-i18n>${E(c.nowName)}</b></p>`
      : CHAR_NOW[w][c.now] ? `<p class="wdx-ch-now">${CHAR_NOW[w][c.now]}</p>` : '';
    const tile = (p, i) => {
      const picked = c.picked?.preset === p.id, id = `wdx-ch-${w}-${i}`;
      // 1.59.0 (npcswap): a look players reported working (the host's 'players') says so in place of "Not tested yet"
      // 1.60.0 (nikolook): the host's 'playersLabel' when the report names its own ("Confirmed on PS5 (community)")
      const gen = p.tested === true ? '' : p.players ? `<span class="wdx-ch-ok">${icon('check')}<span>${E(p.playersLabel || 'Confirmed by players')}</span></span>`
        : `<span class="wdx-ch-sub wdx-ch-gen">${icon('sign-caution')}<span>Not tested yet</span></span>`;
      const people = (p.kind === 'people' || p.faceOnly ? `<span class="wdx-ch-sub">${w === 'jason' ? 'Face and hair only: Jason’s own body stays.' : 'Face and hair only: Lucia’s own body stays.'}</span>` : '')
        // 1.60.0 (npcskin): the host's 'skinUnsure' (charlooks.skin_unsure); Keep the own skin is in NPC swap
        + (p.skinUnsure ? '<span class="wdx-ch-sub wdx-ch-skin">Skin may not match this character in game (not confirmed on a PS5).</span>' : '')
        // 1.61.0 (bones): the host's 'note', how the look's tattoos come with it (charlooks.LOOK_NOTES)
        + (p.note ? `<span class="wdx-ch-sub wdx-ch-note">${E(p.note)}</span>` : '');
      return `<li class="wdx-ch-card${picked ? ' wdx-is-on' : ''}">${npcFace(p)}<span class="wdx-ch-txt"><span class="wdx-ch-name" id="${id}" data-no-i18n>${E(p.name)}</span><span class="wdx-ch-sub">${Number(p.pieces) | 0} look pieces from the game’s data</span>${p.confirmed ? `<span class="wdx-ch-ok">${icon('check')}<span>Matches a save confirmed working on PS5 and Xbox.</span></span>` : ''}${people}${gen}</span>
        ${picked ? `<span class="wdx-ch-state">${icon('check')}<span>Picked</span></span><button type="button" class="btn small quiet" data-wdx-chars-unpick="${w}" aria-describedby="${id}">Remove pick</button>`
          : `<button type="button" class="btn small" data-wdx-chars-use="${w}" data-wdx-chars-id="${E(p.id)}" aria-describedby="${id}"${exp ? '' : ' disabled'}>Use this look</button>`}</li>`;
    };
    // a look confirmed by working saves (Mandy, Vicki): what players do to see it in the game
    const tips = c.presets?.some(p => p.confirmed) ? `<ul class="wdx-ch-tips">${CHAR_TIPS.map(x => `<li>${x}</li>`).join('')}</ul>` : '';
    // 1.58.0 (npcall): hundreds of looks, in the host's order (confirmed, story characters, other people, A to Z),
    // narrowed by the sheet's search and shown a page at a time; a picked look always shows
    const all = c.presets || [], found = charsFind(all, me.ui.charsQ), lim = me.ui.charsMore?.[w] || CHARS_PAGE;
    let page = found.slice(0, lim);
    const pk = c.picked?.preset && found.find(p => p.id === c.picked.preset);
    if (pk && !page.includes(pk)) page = [pk, ...page];
    let grp = '';
    const rows = page.map((p, i) => {
      const g = p.confirmed ? 'confirmed' : p.kind === 'people' ? 'people' : 'story';
      const sep = !String(me.ui.charsQ || '').trim() && all.length > CHARS_PAGE && g !== grp
        ? `<li class="wdx-ch-gh" role="presentation"><h4>${g === 'confirmed' ? 'Confirmed by working saves' : g === 'people' ? 'Other people' : 'Story characters'}</h4></li>` : '';
      grp = g;
      return sep + tile(p, all.indexOf(p));
    }).join('');
    const more = found.length > page.length ? `<button type="button" class="btn small quiet wdx-ch-next" data-wdx-chars-more="${w}">Show more (${found.length - page.length} left)</button>` : '';
    // a note over a list with any face picture: how to see one bigger (npcfaces)
    const peek = NF && page.some(p => p.face) ? `<p class="wdx-fine wdx-ch-peek"><b>Preview</b> <span>${FACE_NOTE}</span></p>` : '';
    const list = !all.length ? '<p class="wdx-fine">No character looks for this body yet.</p>'
      : page.length ? `${peek}<ul class="wdx-ch-grid">${rows}</ul>${more}` : '<p class="wdx-fine">No character matches that search.</p>';
    return `<section class="wdx-ch-sec" aria-labelledby="wdx-ch-h-${w}">${h}${nowLine}${list}${tips}</section>`;
  };
  const warn = `<div class="wdx-ch-warn" role="note">${icon('sign-caution')}<p><strong>Experimental, not tested on a PS5.</strong> <span>The game may not show the new look, or may show it broken (no face, or the wrong skin). Keep a backup of your save.</span></p></div>`;
  const off = exp ? '' : `<div class="wdx-ch-off"><p>Turn on Experimental options at the top of Wardrobe and gear to use it.</p><button type="button" class="btn small" data-wdx-chars-go="experimental">${icon('flask')}<span>Experimental options</span></button></div>`;
  const more = `<div class="wdx-ch-more"><p class="wdx-fine">${icon('cube')}<span>The 3D view shows the character’s own look. A character look shows in the game once you save your edits and load the save.</span></p>
      <p class="wdx-fine">${icon('user')}<span>Which parts change, putting the own look back and the player model swap are in NPC swap, with every look swap.</span></p>
      <div class="wdx-ch-links"><button type="button" class="btn small quiet" data-wdx-chars-go="charlooks">${icon('user')}<span>Open NPC swap</span></button><button type="button" class="btn small quiet" data-wdx-chars-go="modelswap">${icon('wrench')}<span>Player model swap</span></button></div></div>`;
  const order = now === 'jason' ? ['jason', 'lucia'] : ['lucia', 'jason'];
  const many = order.reduce((n, w) => n + (R?.who?.[w]?.presets?.length || 0), 0) > CHARS_PAGE;
  const search = many ? `<div class="wdx-ch-find"><label class="vh" for="wdx-ch-q">Search characters</label><input type="search" id="wdx-ch-q" data-wdx-chars-q value="${E(me.ui.charsQ || '')}" placeholder="Search characters, like “Nicole” or “police”" autocomplete="off" spellcheck="false"></div>` : '';
  const body = host.demo ? '<p>Character looks need the Save Garage app.</p>' : !host.file?.() ? '<p class="wdx-ch-now">Open a save first</p>'
    : !R ? '<p>Character looks can’t read this save.</p>' : warn + off + search + order.map(section).join('') + more;
  // what had focus is found again after the redraw (a pick redraws the page, and this sheet with it)
  const a = typeof document !== 'undefined' ? document.activeElement : null;
  const was = me.ui.charsFocus || (a && dlg.contains(a) ? (a.getAttribute('aria-describedby') || (a.dataset.wdxCharsWho ? `who:${a.dataset.wdxCharsWho}` : a.dataset.wdxCharsGo ? `go:${a.dataset.wdxCharsGo}` : '')) : '');
  dlg.innerHTML = `<div class="wdx-dlg-box"><div class="wdx-ch-top"><h2 id="wdx-chars-h" tabindex="-1">Play as another character</h2><span class="wdx-exp-tag">${icon('flask')}<span>Experimental</span></span>
      <button type="button" class="wdx-sb wdx-ch-x" data-wdx-dlg-close aria-label="Close">${icon('x')}</button></div>
    <p>You play as Lucia and Jason. A character look puts another character’s face, hair and body on one of them, from the game’s own data, and you can put their own look back later.</p>
    <section class="wdx-ch-sec" aria-labelledby="wdx-ch-h-who"><h3 id="wdx-ch-h-who">Who you dress</h3><ul class="wdx-ch-whos">${whoTile('lucia')}${whoTile('jason')}</ul></section>
    <div class="wdx-npc" data-wdx-npc hidden></div>
    ${body}
    <div class="wdx-dlg-acts"><button type="button" class="btn" data-wdx-dlg-close>Close</button></div></div>`;
  charsCard(ctx);
  if (!was) return;
  if (was === 'q' || was.startsWith('more:')) {       // the search keeps its caret; Show more keeps focus in its section
    const el = was === 'q' ? dlg.querySelector('[data-wdx-chars-q]') : dlg.querySelector(`[data-wdx-chars-more="${was.slice(5)}"]`) || dlg.querySelector('h2');
    el?.focus();
    if (was === 'q' && el) { const n = el.value.length; try { el.setSelectionRange(n, n); } catch { /* search inputs */ } }
    return;
  }
  const back = was.startsWith('who:') ? dlg.querySelector(`[data-wdx-chars-who="${was.slice(4)}"]`) : was.startsWith('go:') ? dlg.querySelector(`[data-wdx-chars-go="${was.slice(3)}"]`)
    : was === 'wdx-npc-note' ? dlg.querySelector('[data-wdx-model]')
    : /^wdx-ch-(lucia|jason)-\d+$/.test(was) ? dlg.querySelector(`[aria-describedby="${was}"]`) : null;
  (back && !back.disabled ? back : dlg.querySelector('h2'))?.focus();
}
const FACE_NOTE = 'Point at a face, tap it or move to it with Tab to see it bigger.';   // 1.61.0 (npcfaces), as NPC swap's
// the sheet's search (1.58.0, npcall): every word in the name (accents ignored), or in the model name, or (1.61.0) in
// the host's 'aka' (Freddie Gibbs)
const CHARS_PAGE = 24;
const fold = v => String(v || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
function charsFind(list, q) {
  const words = fold(q).split(/\s+/).filter(Boolean);
  return words.length ? list.filter(p => words.every(x => fold(`${p.name} ${p.aka || ''} ${p.model || ''}`).includes(x))) : list;
}
let charsTimer = 0;
function charsSearch(ctx, el) {
  clearTimeout(charsTimer);
  charsTimer = setTimeout(() => {
    if (!current) return;
    current.ui.charsQ = el.value;
    current.ui.charsMore = {};
    current.ui.charsFocus = 'q';
    drawChars(ctx);
    current.ui.charsFocus = '';
  }, 200);
}
function charsMore(ctx, w) {
  if (!current || !['lucia', 'jason'].includes(w)) return;
  current.ui.charsMore = {...current.ui.charsMore, [w]: (current.ui.charsMore?.[w] || CHARS_PAGE) + CHARS_PAGE};
  current.ui.charsFocus = `more:${w}`;
  drawChars(ctx);
  current.ui.charsFocus = '';
}
function openChars(ctx) {
  const dlg = q(ctx, '[data-wdx-chars-dlg]');
  if (!dlg) return;
  drawChars(ctx);
  show(dlg);
  dlg.querySelector('h2')?.focus();
}
function useChar(ctx, who, id, el) {
  if (current) current.ui.charsFocus = el?.getAttribute?.('aria-describedby') || '';
  let ok = false;
  try { ok = !!ctx.host.useCharLook?.(who, id || null); } catch (e) { ctx.bus.emit('error', {module: 'index', code: 'charlooks', detail: String(e?.message || e)}); }
  if (ok && id) ctx.announce('Look picked. It is written when you save.');
  const dlg = q(ctx, '[data-wdx-chars-dlg]');
  if (dlg?.open) drawChars(ctx);          // focus back on the same character's button (Remove pick, or Use this look)
  if (current) current.ui.charsFocus = '';
}

// ---- the splitter between the stage and Browse (1.57.0, wardrobeux): drag it, or arrows on it, to give Browse more or
// less room; kept in ctx.prefs 'browseW' (px), never narrower than 300 px nor squeezing the stage under 360 px
const SPLIT = {min: 300, stage: 360, step: 24};
function splitBounds(ctx) {
  const sh = shell(ctx), w = sh?.getBoundingClientRect?.().width;
  if (!Number.isFinite(w) || w <= 0) return null;
  return {min: SPLIT.min, max: Math.max(SPLIT.min, Math.round(w - SPLIT.stage - 12))};
}
function setSplit(ctx, px, save = false) {
  const sh = shell(ctx), el = q(ctx, '[data-wdx-split]'), b = splitBounds(ctx);
  if (!sh || !el || !b || !Number.isFinite(px)) return;
  const v = Math.round(Math.min(b.max, Math.max(b.min, px)));
  sh.style.setProperty('--wdx-browse-w', `${v}px`);
  el.setAttribute('aria-valuenow', String(Math.round(((v - b.min) / Math.max(1, b.max - b.min)) * 100)));
  if (save) ctx.prefs.set('browseW', v);
}
function splitHandlers(ctx, el) {
  let start = null;
  const sh = shell(ctx), rtl = () => typeof getComputedStyle === 'function' && getComputedStyle(sh).direction === 'rtl';
  const width = () => q(ctx, '.wdx-side')?.getBoundingClientRect?.().width || 400;
  const down = e => { if (e.button > 0) return; start = {x: e.clientX, w: width()}; el.setPointerCapture?.(e.pointerId); sh.dataset.wdxSplitting = 'true'; e.preventDefault(); };
  const move = e => { if (!start) return; const dx = e.clientX - start.x; setSplit(ctx, start.w + (rtl() ? dx : -dx)); };
  const up = () => { if (!start) return; start = null; delete sh.dataset.wdxSplitting; setSplit(ctx, width(), true); };
  const key = e => {
    const b = splitBounds(ctx);
    if (!b) return;
    const grow = rtl() ? 'ArrowRight' : 'ArrowLeft', shrink = rtl() ? 'ArrowLeft' : 'ArrowRight';
    const w = width(), to = e.key === grow ? w + SPLIT.step : e.key === shrink ? w - SPLIT.step : e.key === 'Home' ? b.min : e.key === 'End' ? b.max : null;
    if (to == null) return;
    e.preventDefault();
    setSplit(ctx, to, true);
  };
  const reset = () => { sh.style.removeProperty('--wdx-browse-w'); ctx.prefs.set('browseW', null); el.setAttribute('aria-valuenow', '50'); };
  const on = [['pointerdown', down], ['pointermove', move], ['pointerup', up], ['pointercancel', up], ['keydown', key], ['dblclick', reset]];
  for (const [n, f] of on) el.addEventListener(n, f);
  return () => { for (const [n, f] of on) el.removeEventListener(n, f); };
}

async function setWho(ctx, who) {
  if (!['lucia', 'jason'].includes(who)) return;
  const changed = ctx.store.get().who !== who;
  ctx.store.set({who, selected: null, hover: null});
  ctx.bus.emit('char:change', {who});
  if (changed) ctx.announce(who === 'jason' ? 'Dressing Jason.' : 'Dressing Lucia.');
  syncBar(ctx);
  drawFooter(ctx);
  charsCard(ctx);
  try { await ctx.data.load(who); await ctx.viewer.setCharacter(who); await ctx.viewer.dress(ctx.store.outfit(who).pieces); } catch (e) { ctx.bus.emit('error', {module: 'index', code: 'load', detail: String(e?.message || e)}); }
  ctx.browse.refresh();
}

// 1.60.0 (editpremade): the page's Change it in the Outfit editor on a saved outfit (a ready-made one such as SWAT too)
// while the preview is on: host.takeEdit() hands that outfit over once ({who, slot, label, flag, allowUnwritten, kits}),
// and it becomes the character's draft in that same outfit slot (one undo step), so Write to save puts the changes
// back where the outfit is. Its costume pieces stay allowed there (engine outfiteditor.py KEPT PIECES).
async function openEdit(ctx) {
  let e = null;
  try { e = ctx.host.takeEdit?.() || null; } catch { e = null; }
  if (!e || !['lucia', 'jason'].includes(e.who) || !/^[0-9a-f]{8}$/.test(e.slot || '') || !Array.isArray(e.kits) || !e.kits.length) return false;
  if (ctx.store.get().who !== e.who) await setWho(ctx, e.who);
  return !!ctx.builder?.apply?.({type: 'load', who: e.who, outfit: {slot: e.slot, label: e.label, flag: e.flag, allowUnwritten: !!e.allowUnwritten,
    pieces: e.kits.map(k => ({id: k[0], state: k[1]}))}});
}

// the sheet's grip on a phone: drag it up or down (it follows the finger, then settles on the nearest height), or press
// it (and arrow keys on it) to step through the heights
function gripHandlers(ctx, grip) {
  let start = null;
  const sheet = () => q(ctx, `[data-wdx-panel-of="${shell(ctx).dataset.wdxPanel}"]`);
  const down = e => {
    if (shell(ctx)?.dataset.wdxLayout !== 'phone' || e.button > 0) return;
    const el = sheet();
    start = {y: e.clientY, h: el?.getBoundingClientRect().height || 0, moved: false};
    grip.setPointerCapture?.(e.pointerId);
  };
  const move = e => {
    if (!start) return;
    const dy = e.clientY - start.y;
    if (Math.abs(dy) > 6) start.moved = true;
    if (start.moved) shell(ctx).style.setProperty('--wdx-sheet-drag', `${Math.max(64, start.h - dy)}px`);
  };
  const up = e => {
    if (!start) return;
    const s = start; start = null;
    shell(ctx).style.removeProperty('--wdx-sheet-drag');
    if (!s.moved) return;
    e.preventDefault();
    grip.dataset.wdxDragged = '1';
    const h = s.h - (e.clientY - s.y), vh = window.innerHeight || 844;
    setSheet(ctx, h < vh * 0.24 ? 'peek' : h < vh * 0.5 ? 'half' : 'full');
  };
  grip.addEventListener('pointerdown', down);
  grip.addEventListener('pointermove', move);
  grip.addEventListener('pointerup', up);
  grip.addEventListener('pointercancel', up);
  return () => { grip.removeEventListener('pointerdown', down); grip.removeEventListener('pointermove', move); grip.removeEventListener('pointerup', up); grip.removeEventListener('pointercancel', up); };
}

// root: the element the page keeps for the editor; host: the page's bridge (CONTRACT.md, "Host bridge"). Answers the
// handle {ctx, update(), unmount()}.
export async function mount(root, host = {}) {
  if (current) unmount();
  const abort = new AbortController(), v = query();
  const who0 = typeof host.who === 'function' ? host.who() : 'lucia';
  root.classList.add('wdx');
  root.innerHTML = shellHtml(who0);
  const ctx = makeCtx(root, host, v, abort.signal);
  const me = current = {root, ctx, mods: {}, abort, offs: [], rove: new Map(), roveT: 0, ui: {drawer: false, full: ctx.prefs.get('full', true) !== false, check: {}, touched: false}};
  ctx.css('shell.css');
  const sh = shell(ctx);
  if (sh && typeof window !== 'undefined') sh.dataset.wdxLayout = layoutFor(window.innerWidth || 1280);
  const loaded = await Promise.all(MODULES.map(n => import(`./${n}.js${v}`)));
  if (current !== me) return {ctx, update() {}, unmount() {}};          // unmounted while loading
  // every module's exports (constants such as viewer.AUTO_FRAME, data.CATEGORIES, builder.STATUS), read-only
  ctx.exports = Object.freeze(Object.fromEntries(MODULES.map((n, i) => [n, loaded[i]])));
  MODULES.forEach((n, i) => {
    const m = loaded[i];
    if (n === 'store') ctx.store = m.create({bus: ctx.bus, initial: {who: who0, file: host.file?.() || '', quality: host.quality?.() || 'web'}});
    else ctx[n] = m.create(ctx);
    me.mods[n] = ctx[n];
  });
  ctx.store.restore();
  // a phone opens on Browse at half height; a desktop with the rail as the person left it
  applyUi(ctx);
  for (const [region, mods] of Object.entries(REGIONS)) {
    for (const mod of [mods].flat()) {
      if (mod === 'index') continue;
      try { ctx[mod].mount?.(ctx.region(region)); } catch (e) { ctx.bus.emit('error', {module: mod, code: 'mount', detail: String(e?.message || e)}); }
    }
  }
  drawQuality(ctx);
  const B = ctx.bus;
  me.offs.push(
    B.on('outfit:change', d => { me.ui.touched = true; syncBar(ctx); drawFooter(ctx); if (d?.who && d.who === ctx.store.get().who) { /* the builder announces what changed */ } }),
    B.on('check:result', d => { if (d?.who) { me.ui.check[d.who] = d; drawFooter(ctx); } }),
    B.on('store:change', d => { if (d?.keys?.includes('ui')) applyUi(ctx); if (d?.keys?.includes('quality')) drawQuality(ctx); }),
    B.on('announce', d => ctx.announce(d?.text)),
    B.on('toast', d => { if (!d?.text) return; if (d.undo) snack(ctx, ctx.t(d.text), d.kind); else host.toast?.(ctx.t(d.text), d.kind || 'info'); }),
    B.on('viewer:progress', d => drawLoad(ctx, d)),
    B.on('viewer:lost', () => { const t = 'The 3D view stopped and switched to Simple quality.'; note(ctx, t); ctx.announce(t); }),
    B.on('photo:open', () => setUi(ctx, {photo: true})),
    B.on('photo:close', () => setUi(ctx, {photo: false})),
    B.on('error', d => {
      try { console.warn('New Wardrobe:', d?.module || '?', d?.code || '', d?.detail || ''); } catch { /* no console */ }
      if (d?.code !== 'load' || d?.module !== 'index') note(ctx, 'Part of the editor had a problem. The rest still works.');
    }),
  );
  const onClick = e => {
    const t = e.target;
    const w = t.closest?.('[data-wdx-who]');
    if (w) { setWho(ctx, w.dataset.wdxWho); return; }
    const sk = t.closest?.('[data-wdx-skip]');
    if (sk) { goArea(ctx, sk.dataset.wdxSkip); return; }
    if (t.closest?.('[data-wdx-more]')) { setMore(ctx, q(ctx, '[data-wdx-more-p]')?.hidden); return; }
    // an item of the More menu does its thing and closes the menu (the quality picker keeps it open: change, below)
    if (t.closest?.('.wdx-mi')?.tagName === 'BUTTON') setMore(ctx, false);
    const st = t.closest?.('[data-wdx-side-tab]');
    if (st) { openPanel(ctx, st.dataset.wdxSideTab); return; }
    if (t.closest?.('button[data-wdx-quick]')) { setQuick(ctx, sh.dataset.wdxQuick !== 'true'); return; }   // (the shell carries data-wdx-quick too)
    if (t.closest?.('[data-wdx-classic]')) { host.close?.(); return; }
    if (t.closest?.('[data-wdx-undo]')) { ctx.builder.undo(); return; }
    if (t.closest?.('[data-wdx-redo]')) { ctx.builder.redo(); return; }
    if (t.closest?.('[data-wdx-snack-undo]')) { ctx.builder.undo(); q(ctx, '[data-wdx-snack]').hidden = true; return; }
    if (t.closest?.('[data-wdx-snack-close]')) { q(ctx, '[data-wdx-snack]').hidden = true; return; }
    if (t.closest?.('[data-wdx-share]')) { B.emit('share:open', {}); return; }          // the Share module opens its sheet
    if (t.closest?.('[data-wdx-write]')) { openWrite(ctx); return; }
    if (t.closest?.('[data-wdx-write-go]')) { writeGo(ctx); return; }
    if (t.closest?.('[data-wdx-write-allow]')) { writeAllow(ctx); return; }
    if (t.closest?.('[data-wdx-wear-now]')) { wearNow(ctx, true); return; }       // 1.60.0 (npcdress)
    if (t.closest?.('[data-wdx-wear-undo]')) { wearNow(ctx, false); return; }
    if (t.closest?.('[data-wdx-dlg-close]')) { t.closest('dialog')?.close(); return; }
    if (t.closest?.('[data-wdx-keys]')) { openKeys(ctx); return; }
    if (t.closest?.('[data-wdx-chars]')) { openChars(ctx); return; }
    const cw = t.closest?.('[data-wdx-chars-who]');
    if (cw) { const w = cw.dataset.wdxCharsWho; q(ctx, '[data-wdx-chars-dlg]')?.close(); setWho(ctx, w); return; }
    const cu = t.closest?.('[data-wdx-chars-use]');
    if (cu) { useChar(ctx, cu.dataset.wdxCharsUse, cu.dataset.wdxCharsId, cu); return; }
    const cx = t.closest?.('[data-wdx-chars-unpick]');
    if (cx) { useChar(ctx, cx.dataset.wdxCharsUnpick, null, cx); return; }
    const cm = t.closest?.('[data-wdx-chars-more]');
    if (cm) { charsMore(ctx, cm.dataset.wdxCharsMore); return; }
    const cg = t.closest?.('[data-wdx-chars-go]');
    if (cg) { q(ctx, '[data-wdx-chars-dlg]')?.close(); ctx.host.goTo?.(cg.dataset.wdxCharsGo, ctx.store.get().who); return; }
    if (t.closest?.('[data-wdx-drawer-toggle]')) { me.ui.drawer = !me.ui.drawer; applyUi(ctx); if (me.ui.drawer) ctx.browse.focusSearch?.(); return; }
    if (t.closest?.('[data-wdx-full-on]')) { me.ui.full = true; ctx.prefs.set('full', true); applyUi(ctx); q(ctx, '[data-wdx-full-off]')?.focus(); return; }
    if (t.closest?.('[data-wdx-full-off]')) { me.ui.full = false; ctx.prefs.set('full', false); applyUi(ctx); q(ctx, '[data-wdx-full-on]')?.focus(); return; }
    const tab = t.closest?.('[data-wdx-tab]');
    if (tab) {                                                   // a phone's Looks or Browse: the sheet, full screen
      if (sh.dataset.wdxLayout === 'phone' && !me.ui.full) { me.ui.full = true; ctx.prefs.set('full', true); }
      openPanel(ctx, tab.dataset.wdxTab); applyUi(ctx); return;
    }
    const grip = t.closest?.('[data-wdx-grip]');
    if (grip) {
      if (grip.dataset.wdxDragged) { delete grip.dataset.wdxDragged; return; }
      const s = ctx.store.get().ui.sheet;
      setSheet(ctx, s === 'peek' ? 'half' : s === 'half' ? 'full' : 'peek');
    }
  };
  const onChange = e => {
    if (e.target.matches?.('[data-wdx-quality]')) setQuality(ctx, e.target.value);
    if (e.target.matches?.('[data-wdx-model]')) ctx.host.pickModel?.(ctx.store.get().who, e.target.value || null);   // 1.60.0 (npcdress)
  };
  // the editor's keys (CONTRACT.md "index.js"; SHORTCUTS): never while typing, never over a module's own handling
  const onKey = e => {
    const t = e.target, typing = t.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"])');
    if (e.key === 'F6' && !e.ctrlKey && !e.metaKey && !e.altKey && !t.closest?.('dialog')) {   // the next or previous area
      const list = AREAS.map(a => a[0]).filter(a => a !== 'stage' || sh.dataset.wdxQuick !== 'true'), at = list.indexOf(areaOf(ctx, t));   // goArea opens a phone's sheet or the drawer
      const to = at < 0 ? (e.shiftKey ? list.length - 1 : 0) : (at + (e.shiftKey ? list.length - 1 : 1)) % list.length;
      e.preventDefault();
      goArea(ctx, list[to]);
      return;
    }
    if (!e.defaultPrevented && !typing && roveKeys(me, e)) return;
    if (t.closest?.('[data-wdx-grip]') && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      e.preventDefault();
      const i = SHEETS.indexOf(ctx.store.get().ui.sheet) + (e.key === 'ArrowUp' ? 1 : -1);
      setSheet(ctx, SHEETS[Math.max(0, Math.min(SHEETS.length - 1, i))]);
      return;
    }
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !typing) {
      const k = e.key.toLowerCase();
      if (k === 'z' && !e.shiftKey) { e.preventDefault(); ctx.builder.undo(); }
      else if ((k === 'z' && e.shiftKey) || k === 'y') { e.preventDefault(); ctx.builder.redo(); }
      return;
    }
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Escape') {
      if (t.closest?.('dialog')) return;                                  // the dialog closes itself
      if (!q(ctx, '[data-wdx-more-p]')?.hidden) { e.preventDefault(); setMore(ctx, false, true); return; }
      const ui = ctx.store.get().ui;
      if (ui.photo) { e.preventDefault(); ctx.lighting.closePhoto(); }
      else if (me.ui.drawer) { e.preventDefault(); me.ui.drawer = false; applyUi(ctx); q(ctx, '[data-wdx-drawer-toggle]')?.focus(); }
      else if (sh.dataset.wdxLayout === 'phone' && ui.sheet === 'full') { e.preventDefault(); setSheet(ctx, 'half'); }
      return;
    }
    if (typing) return;
    if (e.key === '/') {
      e.preventDefault();
      if (sh.dataset.wdxLayout === 'tablet' && !me.ui.drawer) { me.ui.drawer = true; applyUi(ctx); }
      if (sh.dataset.wdxLayout === 'phone') openPanel(ctx, 'browse');
      ctx.browse.focusSearch();
    } else if (e.key === '?') { e.preventDefault(); openKeys(ctx); }
  };
  const onInput = e => { if (e.target.matches?.('[data-wdx-chars-q]')) charsSearch(ctx, e.target); };   // the sheet's search (1.58.0)
  const onDown = e => { const p = q(ctx, '[data-wdx-more-p]'); if (p && !p.hidden && !e.target.closest?.('.wdx-more')) setMore(ctx, false); };
  if (typeof document !== 'undefined') { document.addEventListener('pointerdown', onDown, true); me.offs.push(() => document.removeEventListener('pointerdown', onDown, true)); }
  root.addEventListener('click', onClick);
  root.addEventListener('change', onChange);
  root.addEventListener('keydown', onKey);
  root.addEventListener('input', onInput);
  me.offs.push(() => root.removeEventListener('click', onClick), () => root.removeEventListener('change', onChange), () => root.removeEventListener('keydown', onKey),
    () => root.removeEventListener('input', onInput));
  const grip = q(ctx, '[data-wdx-grip]');
  if (grip) me.offs.push(gripHandlers(ctx, grip));
  const split = q(ctx, '[data-wdx-split]');
  if (split) me.offs.push(splitHandlers(ctx, split));
  const keptW = Number(ctx.prefs.get('browseW', null));
  if (keptW > 0) setSplit(ctx, keptW);
  // the groups of buttons keep one Tab stop as the modules draw them again (roving tabindex, above)
  if (typeof MutationObserver === 'function') {
    const mo = new MutationObserver(() => roveSoon(me));
    mo.observe(root, {childList: true, subtree: true});
    const onFocusIn = e => {
      const g = e.target.closest?.('[data-wdx-rove]');
      if (g && e.target.matches?.(ROVE_ITEM)) { me.rove.set(g.dataset.wdxRove, roveKey(e.target)); roveFix(me, g); }
      const st = e.target.closest?.('[data-wdx-side-tab]');
      if (st && st.getAttribute('aria-selected') !== 'true') openPanel(ctx, st.dataset.wdxSideTab);
    };
    root.addEventListener('focusin', onFocusIn);
    me.offs.push(() => mo.disconnect(), () => root.removeEventListener('focusin', onFocusIn), () => { if (me.roveT) cancelAnimationFrame(me.roveT); });
    roveAll(me);
  }
  // the footer's height for the Wearing strip, which sticks just above it (shell.css --wdx-foot-h)
  const foot = q(ctx, '.wdx-foot');
  if (foot && sh && typeof ResizeObserver === 'function') {
    const ro = new ResizeObserver(() => sh.style.setProperty('--wdx-foot-h', `${Math.ceil(foot.getBoundingClientRect().height)}px`));
    ro.observe(foot);
    me.offs.push(() => ro.disconnect());
  }
  if (typeof window !== 'undefined') {
    const onResize = () => { setLayout(ctx, window.innerWidth); const w = Number(ctx.prefs.get('browseW', null)); if (w > 0) setSplit(ctx, w); };
    window.addEventListener('resize', onResize, {signal: abort.signal});
  }
  if (ctx.prefs.get('quick', false) === true) setQuick(ctx, true, false);   // Quick mode as this browser left it: no 3D load at all
  await setWho(ctx, ctx.store.get().who || who0);
  syncBar(ctx);
  drawFooter(ctx);
  debugHook(ctx, me);
  await openEdit(ctx);
  return {ctx, update, unmount};
}

// the QA hook (CONTRACT.md, index.js): read-only numbers for tests/ui/wardrobe3d (whose probe sets window.__wdxQA before
// the page loads) or anyone who sets localStorage 'sg-wdx-debug' to '1'; never there otherwise, gone at unmount
export const DEBUG_KEY = 'sg-wdx-debug';
function debugHook(ctx, me) {
  if (typeof window === 'undefined') return;
  let on = !!window.__wdxQA;
  try { on ||= localStorage.getItem(DEBUG_KEY) === '1'; } catch { /* storage off */ }
  if (!on) return;
  const safe = f => { try { return f(); } catch { return null; } };
  window.__wdxDebug = Object.freeze({
    contract: CONTRACT_VERSION,
    stats: () => safe(() => ctx.viewer?.stats?.() || null),
    layout: () => ctx.layout(),
    who: () => ctx.store.get().who,
    worn: () => safe(() => ctx.store.outfit().pieces.map(p => p.id)) || [],
    status: () => safe(() => ({...(me.ui.check[ctx.store.get().who]?.pieces || {})})) || {},
  });
  me.offs.push(() => { if (window.__wdxDebug?.contract === CONTRACT_VERSION) delete window.__wdxDebug; });
}

// the page drew again (another save, the language, the 3D list arrived): the modules hear host:update
export function update() {
  if (!current?.ctx.bus) return;
  const {ctx} = current, file = ctx.host.file?.() || '';
  if (file !== ctx.store.get().file) { ctx.store.set({file}); ctx.store.reset(); ctx.store.restore(); current.ui.check = {}; }
  const q3 = ctx.host.quality?.();
  if (q3 && q3 !== ctx.store.get().quality) ctx.store.set({quality: q3});
  drawQuality(ctx);
  drawFooter(ctx);
  charsCard(ctx);
  // a redraw of the page moves the editor's root (app.js nw3Mount): a dialog that was open is shown as a modal again
  for (const d of ctx.root.querySelectorAll('dialog[open]')) {
    try { if (typeof d.matches === 'function' && !d.matches(':modal')) { d.close(); d.showModal(); } } catch { /* an old browser: left as it is */ }
  }
  const cd = q(ctx, '[data-wdx-chars-dlg]');
  if (cd?.open) drawChars(ctx);
  ctx.bus.emit('host:update', {});
  openEdit(ctx).catch(() => {});
}

export function unmount() {
  const me = current;
  if (!me) return;
  current = null;
  me.abort.abort();
  clearTimeout(note.t); clearTimeout(snack.t);
  for (const d of me.root.querySelectorAll('dialog[open]')) { try { d.close(); } catch { /* gone */ } }
  for (const f of me.offs.splice(0)) { try { f(); } catch { /* gone already */ } }
  for (const n of [...MODULES].reverse()) { try { me.mods[n]?.dispose?.(); } catch (e) { try { console.error(`Wardrobe: ${n} did not close`, e); } catch { /* no console */ } } }
  me.root.innerHTML = '';
  me.root.classList.remove('wdx');
}
