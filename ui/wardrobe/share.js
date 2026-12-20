// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's Share sheet (lane G; ui/wardrobe/CONTRACT.md, "share.js"): the look being built as an SG2 code and
// a .sgoutfit.json file (window.SGOutfitShare, ui/outfitshare.js, the same format as the engine's outfitshare.py), a
// link that opens the look in the web demo (the code in the address's #fragment, so nothing goes to a server), a share
// card PNG (the 3D picture through lighting.capture or viewer.renderTo, with the list of pieces), copy buttons, and
// Import: a code, file or link read back and checked before anything is worn.
//
// An import is someone else's input. It is read strictly by SGOutfitShare, then by the engine when there is one (POST
// /api/outfit-editor/import, whose answer counts), and its pieces are checked: with an engine by the Outfit editor's
// own check (POST /api/outfit-editor/check, nothing written) in the slot the look would go into, in the demo against
// the catalogue (ctx.data). A code for the other character is refused with a clear reason and a switch button; pieces
// made for the other body or unknown to Save Garage are left out and listed with the reason. The rest is worn only on
// "Wear this look", as one undo step (builder.apply load), and goes into the save only through Write to save.
// Nothing here runs at import time, so Node can import the file (tests/test_wardrobe3d_share.py).
export const NAME = 'share';
export const LANE = 'G';
export const LINK_PREFIX = '#wdx=';                  // the deep link's fragment: #wdx=<SG2 code> (SG1 before 1.57.0)
export const DEMO_URL = 'https://savegarage.dev/demo/';   // where a link opens when it's made outside the demo
export const GENERIC = 'cbe62f7c';                   // the game's "Outfit" (outfiteditor.GENERIC): a look with no name
export const BASE_STATE = '44e21c90';                // equip.BASE: the usual way of wearing, for a piece with none picked
export const CARD = Object.freeze({w: 1600, h: 1000, shotW: 800, shotH: 1000});
// why a piece of an import was left out: made for the other character, or unknown to Save Garage
export const SKIP = Object.freeze(['other', 'unknown']);

const HEX8 = /^[0-9a-f]{8}$/;
const OTHER = {lucia: 'jason', jason: 'lucia'};
const WHO_NAME = {lucia: 'Lucia', jason: 'Jason'};

// every English text this module shows (the page translates them; tests check all 12 languages)
const W = {
  title: 'Share this look', share: 'Share', import: 'Import', close: 'Close', importH: 'Import a shared outfit',
  empty: 'Put something on first. There’s nothing to share yet.',
  pieces: '{0} pieces', piece1: '1 piece',
  making: 'Making the picture…', again: 'Make the picture again',
  cardAlt: 'Share card: a picture of this look with the list of its pieces.',
  dlPic: 'Download picture', copyPic: 'Copy picture', sendPic: 'Share…',
  picCopied: 'Picture copied.', picFail: 'Couldn’t copy the picture. Use Download picture instead.',
  noCard: 'The picture couldn’t be made here. The code, link and file still work.',
  codeH: 'Outfit code', codeNote: 'Short enough for a chat. Anyone with Save Garage can import it.', copyCode: 'Copy code',
  codeCopied: 'Code copied. Paste it in a chat.',
  linkH: 'Link to the web demo',
  linkNote: 'Opens this look in the Save Garage demo, in any browser. The look is inside the link, so nothing is uploaded.',
  copyLink: 'Copy link', linkCopied: 'Link copied. Anyone who opens it sees this look in the demo.',
  fileH: 'Outfit file', fileNote: 'A small .sgoutfit.json file to keep, or to open with Import in Save Garage.', dlFile: 'Download file',
  copyFail: 'Couldn’t copy. Select the text and copy it yourself.',
  inLabel: 'Paste an outfit code or a link', read: 'Read the code', openFile: 'Open outfit file', reading: 'Reading…',
  drop: 'Or drop an outfit file here.',
  has: 'This outfit has {0} pieces.', has1: 'This outfit has 1 piece.',
  left: '{0} pieces were left out:', left1: '1 piece was left out:',
  whyUnknown: 'Save Garage doesn’t know this piece.', whyLucia: 'It’s made for Lucia.', whyJason: 'It’s made for Jason.',
  noModel: 'No 3D model',
  unchecked: 'The catalogue hasn’t loaded yet, so these pieces weren’t checked. The check before writing still runs.',
  wear: 'Wear this look', wearNote: 'It takes the place of the look you’re building. Undo brings that back.',
  worn: 'Put on the shared look. Undo brings back what you had.',
  noneLucia: 'None of these pieces can go on Lucia, so there’s nothing to put on.',
  noneJason: 'None of these pieces can go on Jason, so there’s nothing to put on.',
  toJason: 'This outfit is Jason’s, so it can’t go on Lucia: their clothes don’t fit each other. Switch to Jason to import it.',
  toLucia: 'This outfit is Lucia’s, so it can’t go on Jason: their clothes don’t fit each other. Switch to Lucia to import it.',
  btnJason: 'Switch to Jason', btnLucia: 'Switch to Lucia',
  linkBad: 'The look in this link couldn’t be read.', details: 'Details',
  lookLucia: 'Lucia’s look', lookJason: 'Jason’s look', more: '{0} more', noPic: 'No 3D picture',
  lucia: 'Lucia', jason: 'Jason', fileTooBig: 'That file is too big for an outfit file (more than 50 outfits, or over 256 KB).',
  failed: 'Couldn’t read that outfit.',
};
// the reading errors, in the Outfit editor's words (app.js oshErr)
const ERR = {
  share_empty: 'Paste a code first, or open an outfit file.',
  share_too_long: 'That is too long to be an outfit code. Outfit codes are under 1,500 characters.',
  share_not_code: 'That isn’t an outfit code. Outfit codes start with SG2-L- or SG1-L- (Lucia), SG2-J- or SG1-J- (Jason).',
  share_version: 'This code or file was made by a newer version of Save Garage. Update Save Garage, then try again.',
  share_checksum: 'This code doesn’t add up: a character is wrong or missing. Copy the whole code again and paste it, or if you typed it, check each character.',
  share_bad_code: 'This code adds up, but what is in it isn’t a valid outfit, so it wasn’t read.',
  share_bad_file: 'That file isn’t a valid Save Garage outfit file, so it wasn’t read.',
  share_too_big: W.fileTooBig,
};
export const WORDS = Object.freeze([...new Set([...Object.values(W), ...Object.values(ERR)])]);

// what a pasted text is: a file's JSON, a link (or a fragment) with a code, or a code
export function textKind(text) {
  const t = String(text ?? '').replace(/^﻿/, '').trim();
  if (t.startsWith('{')) return 'file';
  return t.includes(LINK_PREFIX) ? 'link' : 'code';
}

export function create(ctx = {}) {
  const host = ctx.host || {};
  const bus = ctx.bus || null;
  // a text in the page's language, its numbers put in first (the page's translations match a text with its numbers)
  const t = (s, ...a) => { const f = String(s).replace(/\{(\d+)\}/g, (m, i) => (a[i] ?? m)); return typeof ctx.t === 'function' ? ctx.t(f) : f; };
  const esc = typeof ctx.esc === 'function' ? ctx.esc : s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const SH = () => (typeof window !== 'undefined' ? window.SGOutfitShare : globalThis.SGOutfitShare) || null;
  const who_ = w => (w === 'lucia' || w === 'jason' ? w : ctx.store?.get().who || 'lucia');
  const draft = w => ctx.store?.outfit(who_(w)) || null;
  const engine = () => !!(typeof host.api === 'function' && !host.demo && host.file?.());
  const offs = [];
  let el = null, dlg = null, tab = 'share', opener = null, oe = null, live = '';
  // the sheet's state: the card picture (a blob and its URL), the import's text and result
  const S = {blob: null, url: '', making: 0, stale: true, cardFailed: false, text: '', raw: '', res: null, busy: false, timer: 0};

  // ---------------------------------------------------------------- the look as a code, a file, a link
  // the save's Outfit editor data (states the game writes for a piece, the save's outfit names), when there is a save
  const oeChar = w => oe?.characters?.find(c => c.key === w) || null;
  async function loadOe(force = false) {
    if (!engine() || typeof host.outfitEditor !== 'function') return null;
    try { oe = (await host.outfitEditor(force)) || null; } catch { oe = null; }
    return oe;
  }
  // [[garment, state]] for the look: the builder's target first (it knows the states the game writes), then the
  // piece's own state, the save's states for it, and the usual way of wearing
  function kits(w) {
    const o = draft(w);
    if (!o?.pieces?.length) return [];
    let tk = [];
    try { tk = ctx.builder?.target?.(o.who)?.kits || []; } catch { tk = []; }
    const fromT = new Map(tk.filter(k => Array.isArray(k) && HEX8.test(k[1] || '')).map(k => [k[0], k[1]]));
    const c = oeChar(o.who);
    return o.pieces.filter(p => HEX8.test(p.id || '')).map(p => {
      const st = [p.state, fromT.get(p.id), c?.modelStates?.[p.id], c?.guessStates?.[p.id]].find(s => HEX8.test(s || ''));
      return [p.id, st || BASE_STATE];
    });
  }
  const label = o => (HEX8.test(o?.label || '') && o.label !== '00000000' ? o.label : GENERIC);
  // the look as an SG2 code ('' when it can't be one: nothing worn, or no SGOutfitShare)
  function code(w) {
    const o = draft(w), X = SH(), ks = kits(w);
    if (!X || !o || !ks.length) return '';
    try { return X.encode(o.who, ks.slice(0, X.MAX_KITS), label(o), o.flag || 0); } catch { return ''; }
  }
  // a piece's name for the file and the card: the page's names (data), else the id
  const nameOf = (id, w) => { try { return ctx.data?.item?.(id, w)?.name || ''; } catch { return ''; } };
  const names = {lucia: new Map(), jason: new Map()};        // data.names answers, kept for the file and the card
  async function loadNames(w, ids) {
    const want = ids.filter(id => !names[w].has(id) && !nameOf(id, w));
    if (!want.length || typeof ctx.data?.names !== 'function') return;
    try { const r = await ctx.data.names(want, w); for (const [id, n] of Object.entries(r || {})) if (n) names[w].set(id, String(n)); } catch { /* the ids stand in */ }
  }
  const pieceName = (id, w) => nameOf(id, w) || names[w]?.get(id) || '';
  const lookName = w => t(w === 'jason' ? W.lookJason : W.lookLucia);
  // the look as .sgoutfit.json text ('' when it can't be one)
  function file(w) {
    const o = draft(w), X = SH(), ks = kits(w);
    if (!X || !o || !ks.length) return '';
    const pieces = Object.fromEntries(ks.map(([id]) => [id, pieceName(id, o.who)]).filter(([, n]) => n));
    try { return X.buildFile([{character: o.who, label: label(o), flag: o.flag || 0, kits: ks.slice(0, X.MAX_KITS), name: lookName(o.who), pieces}]); } catch { return ''; }
  }
  // the web demo link's fragment for the look ('' when it can't be one)
  function link(w) { const c = code(w); return c ? LINK_PREFIX + c : ''; }
  // the whole address: this page's own when it is the demo, else the public demo's
  function url(w) {
    const f = link(w);
    if (!f) return '';
    const base = host.demo && typeof location !== 'undefined' ? location.origin + location.pathname : DEMO_URL;
    return base + f;
  }

  // ---------------------------------------------------------------- reading a code, file or link back
  const piece = (id, state) => ({id, state: HEX8.test(state || '') ? state : null, hidden: false, pinned: false});
  // the catalogue's say on a piece: true (this character's), 'other' (only the other one's), false (neither), null
  // (no catalogue to ask)
  function catalogued(w) {
    const D = ctx.data;
    if (!D?.item || !D.ready?.(w)) return false;
    try { return (D.query?.({who: w, offset: 0, limit: 0})?.total || 0) > 0; } catch { return false; }
  }
  function inCatalogue(id, w) {
    const D = ctx.data;
    if (!catalogued(w)) return null;
    if (D.item(id, w)) return true;
    return catalogued(OTHER[w]) && D.item(id, OTHER[w]) ? 'other' : false;
  }
  // a location hash (or a whole address) -> {outfit, skipped, code} | null when it isn't one of ours or can't be read.
  // Synchronous: the pieces are checked against the catalogue when it is loaded (importText checks with the engine).
  function readLink(hash) {
    const X = SH(), c = X?.fromLink ? X.fromLink(String(hash ?? '')) : null;
    if (!c) return null;
    let o;
    try { o = X.decode(c); } catch { return null; }
    const skipped = [], pieces = [];
    for (const [id, st] of o.kits) {
      const k = inCatalogue(id, o.character);
      if (k === 'other') skipped.push({id, why: 'other'});
      else if (k === false) skipped.push({id, why: 'unknown'});
      else pieces.push(piece(id, st));
    }
    return {outfit: {who: o.character, slot: null, label: o.label, flag: o.flag || 0, allowUnwritten: false, pieces}, skipped, code: c};
  }
  // the slot an import is checked in: the look's own, else the first listed slot this save may write into
  function checkSlot(c, w) {
    const own = draft(w)?.slot;
    if (own) return own;
    const ok = (c?.slots || []).filter(sl => sl.listed !== false && !sl.unknown && sl.slot !== c.current?.slot);
    return (ok.find(sl => sl.empty) || ok[0])?.slot || null;
  }
  // the engine's per-piece codes for the outfit in that slot (nothing written), or null without an engine or a slot
  async function engineCodes(o, w) {
    let c = oeChar(w);
    if (!c) { await loadOe(); c = oeChar(w); }
    const slot = checkSlot(c, w);
    if (!c || !slot) return null;
    const dr = (() => { try { return host.editorDraft?.(w) || {}; } catch { return {}; } })();
    const target = {kits: o.kits.map(k => [k[0], k[1]]), label: o.label, flag: o.flag || 0};
    const edit = {[w]: {slots: {[slot]: target}, ...(dr.acknowledgeUnverified ? {acknowledgeUnverified: true} : {}), ...(dr.allowUntested ? {allowUntested: true} : {})}};
    try {
      const r = await host.api('/api/outfit-editor/check', {file: host.file(), edit});
      return r?.pieces?.[w]?.[slot] || null;
    } catch { return null; }
  }
  // pasted text (a code, a file's text or a link) -> Promise<{outfit, skipped: [{id, why}], ...} | {error: code, ...}>.
  // Never rejects. Besides the contract's fields: name (the sharer's, display only), names ({id: name} from the file),
  // source ('code', 'file', 'link'), checked ('engine', 'catalogue', 'none'), noModel ([id] without a 3D model), notes
  // (the name and flag fitted to this save, SGOutfitShare.fit).
  async function importText(text, {who} = {}) {
    const X = SH(), w = who_(who);
    if (!X) return {error: 'share_unavailable'};
    const kind = textKind(text), raw = String(text ?? '');
    const body = kind === 'link' ? (X.fromLink?.(raw) || raw) : raw;
    let list;
    try { list = kind === 'file' ? X.parseFile(body) : [X.decode(body)]; }
    catch (e) { return {error: e?.code || 'share_bad_file', detail: e?.detail || '', source: kind}; }
    if (engine()) {                                      // the engine reads it again, and its answer counts
      let r;
      try { r = await host.api('/api/outfit-editor/import', kind === 'file' ? {file: body} : {code: body}); } catch (e) { r = {refused: e?.code || 'request_failed'}; }
      if (r?.refused) return {error: r.refused, detail: r.detail || '', source: kind};
      if (Array.isArray(r?.outfits) && r.outfits.length) list = r.outfits;
    }
    const o0 = list.find(o => o.character === w);
    if (!o0) return {error: 'share_other_character', character: list[0]?.character || OTHER[w], who: w, source: kind};
    let o = o0, notes = [];
    if (engine()) {
      await loadOe();
      const c = oeChar(w), slot = checkSlot(c, w);
      if (c && X.fit) [o, notes] = X.fit(o0, (c.labels || []).map(l => l.hash), c.slots?.find(s => s.slot === slot)?.flag || 0);
    }
    try { if (ctx.data?.load && !ctx.data.ready?.(w)) await ctx.data.load(w); } catch { /* checked without it */ }
    // with an engine its check decides (only a piece made for the other body is left out: the rest gets its status and
    // its fixes in the Wearing strip); without one the catalogue does
    const codes = engine() ? await engineCodes(o, w) : null;
    if (!codes && o.kits.some(([id]) => inCatalogue(id, w) === false) && ctx.data?.load && !ctx.data.ready?.(OTHER[w])) {
      try { await ctx.data.load(OTHER[w]); } catch { /* unknown, then */ }
    }
    const checked = codes ? 'engine' : catalogued(w) ? 'catalogue' : 'none';
    const skipped = [], pieces = [], noModel = [];
    for (const [id, st] of o.kits) {
      const k = inCatalogue(id, w);
      if (codes ? (codes[id] || []).includes('not_compatible') : k === 'other') { skipped.push({id, why: 'other'}); continue; }
      if (!codes && k === false) { skipped.push({id, why: 'unknown'}); continue; }
      if (k === false || k === 'other') noModel.push(id);          // kept by the engine, but the 3D catalogue hasn't got it
      pieces.push(piece(id, st));
    }
    const base = draft(w);
    const names0 = o.pieces && typeof o.pieces === 'object' ? {...o.pieces} : {};
    if (!pieces.length) return {error: 'share_nothing_fits', who: w, skipped, names: names0, source: kind};
    const outfit = {who: w, slot: base?.slot || null, label: o.label, flag: o.flag || 0, allowUnwritten: false, pieces};
    return {outfit, skipped, name: o.name || '', names: names0, source: kind, checked, noModel, notes};
  }
  // the imported look on the character: one undo step, said in a toast with Undo
  function wearImport(res, {quiet = false} = {}) {
    if (!res?.outfit) return false;
    const ok = ctx.builder?.apply?.({type: 'load', who: res.outfit.who, outfit: res.outfit}) || false;
    if (ok && !quiet) bus?.emit('toast', {text: W.worn, kind: 'ok', undo: true});
    if (ok) bus?.emit('announce', {text: W.worn});
    return ok;
  }

  // ---------------------------------------------------------------- the share card
  // the 3D picture: Photo mode's capture (lighting, lane B), else the viewer's own off-screen render (lane A), framed
  // full length and put back as it was
  async function shot() {
    const cam = ctx.store?.get().camera?.preset;
    let moved = false;
    try {
      if (cam && cam !== 'full' && ctx.viewer?.camera) { await ctx.viewer.camera('full', {instant: true}); moved = true; }
      let b = null;
      try { b = await ctx.lighting?.capture?.({aspect: '4:5', long: CARD.shotH, transparent: false}); } catch { b = null; }
      if (!b) { try { b = await ctx.viewer?.renderTo?.(CARD.shotW, CARD.shotH, {transparent: false, scale: 1}); } catch { b = null; } }
      return b || null;
    } finally {
      if (moved) { try { await ctx.viewer.camera(cam, {instant: true}); } catch { /* the user moves it */ } }
    }
  }
  const catLabels = w => { try { return new Map((ctx.data?.categories?.(w) || []).map(c => [c.id, c.label])); } catch { return new Map(); } };
  // a text cut to a width, with an ellipsis
  function fit(g, s, max) {
    if (g.measureText(s).width <= max) return s;
    let lo = 0, hi = s.length;
    while (lo < hi) { const m = (lo + hi + 1) >> 1; if (g.measureText(s.slice(0, m) + '…').width <= max) lo = m; else hi = m - 1; }
    return s.slice(0, lo).trimEnd() + '…';
  }
  // the card: Promise<Blob | null> (a PNG, CARD.w x CARD.h: the picture on one side, the pieces and the code on the other)
  async function card(w) {
    if (typeof document === 'undefined') return null;
    const o = draft(w);
    if (!o?.pieces?.length) return null;
    const who = o.who, ids = o.pieces.map(p => p.id);
    const [img] = await Promise.all([shot().then(b => (b ? toImage(b) : null)).catch(() => null), loadNames(who, ids)]);
    const cv = document.createElement('canvas');
    cv.width = CARD.w; cv.height = CARD.h;
    const g = cv.getContext('2d');
    if (!g) return null;
    const rtl = document.documentElement.dir === 'rtl';
    const css = getComputedStyle(document.documentElement);
    const fText = css.getPropertyValue('--sg-font-text').trim() || 'system-ui, sans-serif';
    const fDisp = css.getPropertyValue('--sg-font-display').trim() || fText;
    const fMono = css.getPropertyValue('--sg-font-mono').trim() || 'monospace';
    try { await document.fonts?.ready; } catch { /* system fonts */ }
    const accent = who === 'jason' ? '#46ded6' : '#c797fd';        // tokens.css --sg-tube-jason / --sg-tube-lucia
    // the night background (tokens.css night palette), the same in the day theme: a card is a picture
    const bg = g.createLinearGradient(0, 0, CARD.w, CARD.h);
    bg.addColorStop(0, '#1a1734'); bg.addColorStop(1, '#09081b');
    g.fillStyle = bg; g.fillRect(0, 0, CARD.w, CARD.h);
    // the picture: one half, never mirrored; on the inline-start side
    const px = rtl ? CARD.w - CARD.shotW : 0;
    if (img) {
      const s = Math.max(CARD.shotW / img.width, CARD.shotH / img.height), dw = img.width * s, dh = img.height * s;
      g.save(); g.beginPath(); g.rect(px, 0, CARD.shotW, CARD.shotH); g.clip();
      g.drawImage(img, px + (CARD.shotW - dw) / 2, (CARD.shotH - dh) / 2, dw, dh);
      g.restore();
      img.close?.();
    } else {
      const ph = g.createRadialGradient(px + CARD.shotW / 2, CARD.shotH * .38, 40, px + CARD.shotW / 2, CARD.shotH * .45, CARD.shotW * .8);
      ph.addColorStop(0, '#302b50'); ph.addColorStop(1, '#100f27');
      g.fillStyle = ph; g.fillRect(px, 0, CARD.shotW, CARD.shotH);
      g.fillStyle = accent; g.globalAlpha = .9; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.font = `800 260px ${fDisp}`; g.fillText(WHO_NAME[who][0], px + CARD.shotW / 2, CARD.shotH * .44);
      g.globalAlpha = 1; g.fillStyle = '#b9b3d6'; g.font = `500 30px ${fText}`;
      g.fillText(t(W.noPic), px + CARD.shotW / 2, CARD.shotH * .66);
    }
    // the sunset rule between the two halves
    const rule = g.createLinearGradient(0, 0, 0, CARD.h);
    rule.addColorStop(0, '#fa2889'); rule.addColorStop(.52, '#ff6f61'); rule.addColorStop(1, '#ff943c');
    g.fillStyle = rule; g.fillRect(rtl ? CARD.w - CARD.shotW - 6 : CARD.shotW, 0, 6, CARD.h);
    // the text half
    const pad = 64, x0 = rtl ? pad : CARD.shotW + pad, x1 = rtl ? CARD.w - CARD.shotW - pad : CARD.w - pad, tw = x1 - x0;
    const tx = rtl ? x1 : x0;
    g.direction = rtl ? 'rtl' : 'ltr'; g.textAlign = 'start'; g.textBaseline = 'alphabetic';
    g.fillStyle = accent; g.font = `700 26px ${fText}`;
    g.fillText(t(W[who]).toLocaleUpperCase(), tx, 104);
    g.fillStyle = '#f6f3ff'; g.font = `800 60px ${fDisp}`;
    g.fillText(fit(g, lookName(who), tw), tx, 172);
    g.fillStyle = '#b9b3d6'; g.font = `500 26px ${fText}`;
    g.fillText(ids.length === 1 ? t(W.piece1) : t(W.pieces, ids.length), tx, 214);
    // the pieces: name and kind, in fewer lines when there are many
    const cats = catLabels(who), many = ids.length > 7, rowH = many ? 46 : 70, top = 268, bottom = 790;
    const rows = Math.floor((bottom - top) / rowH), show = ids.length > rows ? rows - 1 : ids.length;
    g.strokeStyle = 'rgba(255,255,255,.08)'; g.lineWidth = 2;
    for (let i = 0; i < show; i++) {
      const id = ids[i], y = top + i * rowH, it = (() => { try { return ctx.data?.item?.(id, who); } catch { return null; } })();
      const nm = pieceName(id, who) || `0x${id.toUpperCase()}`, kind = it?.cat ? t(cats.get(it.cat) || '') : '';
      g.fillStyle = accent; g.beginPath(); g.arc(rtl ? x1 - 6 : x0 + 6, y + (many ? 18 : 22), 5, 0, Math.PI * 2); g.fill();
      const nx = rtl ? x1 - 26 : x0 + 26;
      g.fillStyle = '#f6f3ff'; g.font = `600 ${many ? 26 : 30}px ${fText}`;
      g.fillText(fit(g, nm, tw - 26), nx, y + (many ? 28 : 32));
      if (kind && !many) { g.fillStyle = '#8e88b0'; g.font = `500 20px ${fText}`; g.fillText(fit(g, kind, tw - 26), nx, y + 57); }
      if (i < show - 1) { g.beginPath(); g.moveTo(x0, y + rowH - (many ? 6 : 1)); g.lineTo(x1, y + rowH - (many ? 6 : 1)); g.stroke(); }
    }
    if (show < ids.length) {
      g.fillStyle = '#b9b3d6'; g.font = `600 26px ${fText}`;
      g.fillText(t(W.more, ids.length - show), rtl ? x1 - 26 : x0 + 26, top + show * rowH + 28);
    }
    // the code, when it fits in three lines, so it can be typed from the picture
    const c = code(who);
    g.font = `500 20px ${fMono}`;
    const per = Math.max(1, Math.floor(tw / g.measureText('M').width)), lines = [];
    for (let i = 0; i < c.length; i += per) lines.push(c.slice(i, i + per));
    if (c && lines.length <= 3) {
      g.fillStyle = '#8e88b0'; g.font = `700 18px ${fText}`; g.fillText(t(W.codeH).toLocaleUpperCase(), tx, 838 - (lines.length - 1) * 26);
      g.fillStyle = '#d9d4f2'; g.font = `500 20px ${fMono}`; g.direction = 'ltr'; g.textAlign = rtl ? 'right' : 'left';
      lines.forEach((ln, i) => g.fillText(ln, tx, 868 - (lines.length - 1) * 26 + i * 26));
      g.direction = rtl ? 'rtl' : 'ltr'; g.textAlign = 'start';
    }
    // the maker's line
    g.fillStyle = '#f6f3ff'; g.font = `800 28px ${fDisp}`; g.fillText('Save Garage', tx, 944);
    g.fillStyle = '#8e88b0'; g.font = `500 20px ${fText}`; g.textAlign = 'end'; g.fillText('savegarage.dev', rtl ? x0 : x1, 944);
    return new Promise(res => { try { cv.toBlob(b => res(b || null), 'image/png'); } catch { res(null); } });
  }
  async function toImage(blob) {
    if (typeof createImageBitmap === 'function') { try { return await createImageBitmap(blob); } catch { /* an <img> then */ } }
    const u = URL.createObjectURL(blob);
    try {
      const im = new Image();
      im.decoding = 'async'; im.src = u;
      await im.decode();
      return im;
    } finally { setTimeout(() => URL.revokeObjectURL(u), 0); }
  }

  // ---------------------------------------------------------------- the sheet (a dialog in the overlay region)
  const ic = n => `<svg class="icon" aria-hidden="true"><use href="#i-${n}"/></svg>`;
  const whoNow = () => who_();
  function shareHtml() {
    const w = whoNow(), c = code(w);
    if (!c) return `<div class="wdx-share-empty"><p>${esc(W.empty)}</p>
      <button type="button" class="btn small" data-wdx-share-tab="import">${ic('upload')}<span>${esc(W.importH)}</span></button></div>`;
    const n = draft(w).pieces.length, canSend = typeof navigator !== 'undefined' && typeof navigator.canShare === 'function';
    const pic = S.url ? `<img class="wdx-share-img" src="${esc(S.url)}" alt="${esc(W.cardAlt)}" width="${CARD.w}" height="${CARD.h}">`
      : `<div class="wdx-share-img wdx-share-wait" role="status">${S.cardFailed ? esc(W.noCard) : `${ic('spinner')}<span>${esc(W.making)}</span>`}</div>`;
    return `<div class="wdx-share-grid">
      <figure class="wdx-share-card">${pic}
        <figcaption class="wdx-share-row">
          <button type="button" class="btn small primary" data-wdx-share-act="dl-pic" ${S.blob ? '' : 'disabled'}>${ic('download')}<span>${esc(W.dlPic)}</span></button>
          <button type="button" class="btn small quiet" data-wdx-share-act="copy-pic" ${S.blob ? '' : 'disabled'}>${ic('image')}<span>${esc(W.copyPic)}</span></button>
          ${canSend ? `<button type="button" class="btn small quiet" data-wdx-share-act="send-pic" ${S.blob ? '' : 'disabled'}>${ic('send')}<span>${esc(W.sendPic)}</span></button>` : ''}
          <button type="button" class="btn small quiet" data-wdx-share-act="remake" ${S.making ? 'disabled' : ''}>${ic('refresh')}<span>${esc(W.again)}</span></button>
        </figcaption>
      </figure>
      <div class="wdx-share-ways">
        <p class="wdx-share-count">${esc(n === 1 ? W.piece1 : t(W.pieces, n))}</p>
        <section class="wdx-share-way" aria-labelledby="wdx-share-code-h">
          <h3 id="wdx-share-code-h">${esc(W.codeH)}</h3>
          <p class="wdx-share-note">${esc(W.codeNote)}</p>
          <div class="wdx-share-field"><textarea class="wdx-share-val" rows="3" readonly data-wdx-share-sel aria-labelledby="wdx-share-code-h" spellcheck="false" data-no-i18n>${esc(c)}</textarea>
            <button type="button" class="btn small" data-wdx-share-act="copy-code">${ic('copy')}<span>${esc(W.copyCode)}</span></button></div>
        </section>
        <section class="wdx-share-way" aria-labelledby="wdx-share-link-h">
          <h3 id="wdx-share-link-h">${esc(W.linkH)}</h3>
          <p class="wdx-share-note">${esc(W.linkNote)}</p>
          <div class="wdx-share-field"><input class="wdx-share-val" type="text" readonly data-wdx-share-sel aria-labelledby="wdx-share-link-h" value="${esc(url(w))}" dir="ltr" data-no-i18n>
            <button type="button" class="btn small" data-wdx-share-act="copy-link">${ic('copy')}<span>${esc(W.copyLink)}</span></button></div>
        </section>
        <section class="wdx-share-way" aria-labelledby="wdx-share-file-h">
          <h3 id="wdx-share-file-h">${esc(W.fileH)}</h3>
          <p class="wdx-share-note">${esc(W.fileNote)}</p>
          <div class="wdx-share-row"><button type="button" class="btn small" data-wdx-share-act="dl-file">${ic('download')}<span>${esc(W.dlFile)}</span></button></div>
        </section>
      </div>
    </div>`;
  }
  const errText = code => ERR[code] || W.failed;
  function resultHtml() {
    const r = S.res, w = whoNow();
    if (S.busy) return `<p class="wdx-share-note" role="status">${ic('spinner')} <span>${esc(W.reading)}</span></p>`;
    if (!r) return '';
    const nm = (id, ww) => pieceName(id, ww) || r.names?.[id] || '';
    const row = (id, extra, ww = w) => { const n = nm(id, ww);
      return `<li class="wdx-share-pc"><span class="wdx-share-pn" data-no-i18n>${esc(n || `0x${id.toUpperCase()}`)}</span>${n ? ` <span class="wdx-share-id" data-no-i18n>0x${esc(id.toUpperCase())}</span>` : ''}${extra}</li>`; };
    const why = s => esc(s.why === 'other' ? (w === 'lucia' ? W.whyJason : W.whyLucia) : W.whyUnknown);
    const left = r.skipped?.length ? `<div class="wdx-share-warn"><p>${esc(r.skipped.length === 1 ? W.left1 : t(W.left, r.skipped.length))}</p>
        <ul class="wdx-share-list">${r.skipped.map(s => row(s.id, ` <span class="wdx-share-why">${why(s)}</span>`)).join('')}</ul></div>` : '';
    if (r.error === 'share_other_character') {
      const to = r.character === 'jason' ? 'jason' : 'lucia';
      return `<div class="wdx-share-bad" role="alert" tabindex="-1" data-wdx-share-msg><p>${esc(to === 'jason' ? W.toJason : W.toLucia)}</p>
        <button type="button" class="btn small" data-wdx-share-act="switch" data-wdx-share-who="${to}">${esc(to === 'jason' ? W.btnJason : W.btnLucia)}</button></div>`;
    }
    if (r.error === 'share_nothing_fits') return `<div class="wdx-share-bad" role="alert" tabindex="-1" data-wdx-share-msg><p>${esc(w === 'jason' ? W.noneJason : W.noneLucia)}</p></div>${left}`;
    if (r.error) {
      return `<div class="wdx-share-bad" role="alert" tabindex="-1" data-wdx-share-msg>${r.source === 'link' ? `<p>${esc(W.linkBad)}</p>` : ''}<p>${esc(errText(r.error))}</p>
        ${r.detail || !ERR[r.error] ? `<details><summary>${esc(W.details)}</summary><p data-no-i18n>${esc(`${r.error} ${r.detail || ''}`.trim())}</p></details>` : ''}</div>`;
    }
    const ps = r.outfit.pieces, no3d = new Set(r.noModel || []);
    return `<div class="wdx-share-ok" tabindex="-1" data-wdx-share-msg>
      ${r.name ? `<p class="wdx-share-name" data-no-i18n>${esc(r.name)}</p>` : ''}
      <p>${esc(ps.length === 1 ? W.has1 : t(W.has, ps.length))}</p>
      <ul class="wdx-share-list">${ps.map(p => row(p.id, no3d.has(p.id) ? ` <span class="wdx-share-tag">${esc(W.noModel)}</span>` : '')).join('')}</ul>
      ${left}
      ${r.checked === 'none' ? `<p class="wdx-share-note">${esc(W.unchecked)}</p>` : ''}
      <div class="wdx-share-row"><button type="button" class="btn small primary" data-wdx-share-act="wear">${ic('hanger')}<span>${esc(W.wear)}</span></button></div>
      <p class="wdx-share-note">${esc(W.wearNote)}</p></div>`;
  }
  function importHtml() {
    return `<div class="wdx-share-import" data-wdx-share-drop>
      <label class="wdx-share-lab" for="wdx-share-in">${esc(W.inLabel)}</label>
      <textarea id="wdx-share-in" class="wdx-share-in" rows="3" placeholder="SG2-L-…" spellcheck="false" autocomplete="off" autocapitalize="off" data-wdx-share-in data-no-i18n>${esc(S.text)}</textarea>
      <div class="wdx-share-row">
        <button type="button" class="btn small primary" data-wdx-share-act="read" ${S.busy ? 'disabled' : ''}>${ic('search')}<span>${esc(W.read)}</span></button>
        <label class="btn small quiet wdx-share-filebtn">${ic('upload')}<span>${esc(W.openFile)}</span><input type="file" accept=".json,application/json" class="vh" data-wdx-share-file></label>
      </div>
      <p class="wdx-share-note">${esc(W.drop)}</p>
      <div class="wdx-share-res" data-wdx-share-res aria-live="polite">${resultHtml()}</div>
    </div>`;
  }
  function sheetHtml() {
    const tb = (k, label) => `<button type="button" class="wdx-share-tab" role="tab" id="wdx-share-tab-${k}" aria-controls="wdx-share-pane" aria-selected="${tab === k}" tabindex="${tab === k ? 0 : -1}" data-wdx-share-tab="${k}">${esc(label)}</button>`;
    const w = whoNow();
    return `<div class="wdx-share-box">
      <header class="wdx-share-head">
        <h2 id="wdx-share-h">${esc(W.title)} <span class="wdx-share-who wdx-share-who-${w}">${esc(W[w])}</span></h2>
        <button type="button" class="btn small quiet wdx-share-x" data-wdx-share-act="close" aria-label="${esc(W.close)}">${ic('x')}</button>
      </header>
      <div class="wdx-share-tabs" role="tablist" aria-label="${esc(W.title)}">${tb('share', W.share)}${tb('import', W.import)}</div>
      <div class="wdx-share-pane" id="wdx-share-pane" role="tabpanel" aria-labelledby="wdx-share-tab-${tab}">${tab === 'share' ? shareHtml() : importHtml()}</div>
      <p class="wdx-share-live vh" role="status" aria-live="polite" data-wdx-share-live>${esc(live)}</p>
    </div>`;
  }
  function draw({focus} = {}) {
    if (!dlg) return;
    const keep = dlg.querySelector('[data-wdx-share-in]');
    if (keep) S.text = keep.value;
    const at = typeof document !== 'undefined' ? document.activeElement : null;
    const key = at && dlg.contains(at) ? (at.dataset.wdxShareAct || at.dataset.wdxShareTab || (at.matches('[data-wdx-share-in]') ? 'in' : '')) : '';
    dlg.innerHTML = sheetHtml();
    const back = focus || key;
    const el2 = back === 'in' ? dlg.querySelector('[data-wdx-share-in]') : back === 'msg' ? dlg.querySelector('[data-wdx-share-msg]')
      : back ? dlg.querySelector(`[data-wdx-share-act="${back}"], [data-wdx-share-tab="${back}"]`) : null;
    el2?.focus({preventScroll: true});
  }
  function say(text) { live = text; const p = dlg?.querySelector('[data-wdx-share-live]'); if (p) p.textContent = text; }
  // a fresh picture for the card (one at a time; the newest wins)
  async function remake() {
    const run = ++S.making;
    S.stale = false; S.cardFailed = false;
    if (S.url) { URL.revokeObjectURL(S.url); S.url = ''; }
    S.blob = null;
    draw();
    let b = null;
    try { b = await card(); } catch (e) { b = null; bus?.emit('error', {module: NAME, code: 'card', detail: String(e?.message || e)}); }
    if (run !== S.making) return;
    S.making = 0; S.blob = b; S.cardFailed = !b;
    if (b) S.url = URL.createObjectURL(b);
    if (dlg?.open && tab === 'share') draw();
  }
  function open({tab: to} = {}) {
    if (typeof document === 'undefined' || !el) { bus?.emit('share:open', {}); return; }
    if (to === 'share' || to === 'import') tab = to;
    if (!dlg) {
      ctx.css?.('share.css');
      dlg = document.createElement('dialog');
      dlg.className = 'wdx-share';
      dlg.setAttribute('aria-labelledby', 'wdx-share-h');
      el.append(dlg);
      wire(dlg);
    }
    if (dlg.open) { draw(); return; }
    opener = document.activeElement;
    live = '';
    draw();
    try { dlg.showModal(); } catch { dlg.setAttribute('open', ''); }
    dlg.querySelector(tab === 'import' ? '[data-wdx-share-in]' : '[data-wdx-share-tab="share"]')?.focus({preventScroll: true});
    if (tab === 'share' && code() && (S.stale || !S.blob)) remake();
    if (engine() && !oe) loadOe().then(() => { if (dlg?.open && tab === 'share') draw(); });
    bus?.emit('share:open', {});
  }
  function close() {
    if (!dlg?.open) return;
    try { dlg.close(); } catch { dlg.removeAttribute('open'); }
  }
  function afterClose() {
    S.making = 0;
    if (opener && typeof opener.focus === 'function' && opener.isConnected) opener.focus({preventScroll: true});
    opener = null;
  }
  // copying: the clipboard, else a selected text box inside the sheet (the modal sheet makes the rest of the page inert)
  async function copyText(text) {
    try { if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(text); return true; } } catch { /* the old way */ }
    const ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.className = 'vh';
    (dlg || document.body).append(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch { ok = false; }
    ta.remove();
    return ok;
  }
  function save(blob, name) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name; a.className = 'vh';
    (dlg || document.body).append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  const base = () => `${WHO_NAME[whoNow()]}-look`;
  async function act(name, btn) {
    const w = whoNow();
    if (name === 'close') { close(); return; }
    if (name === 'copy-code' || name === 'copy-link') {
      const ok = await copyText(name === 'copy-code' ? code(w) : url(w));
      say(ok ? (name === 'copy-code' ? W.codeCopied : W.linkCopied) : W.copyFail);
      if (ok) flash(btn);
      if (!ok) dlg?.querySelector(name === 'copy-code' ? 'textarea[data-wdx-share-sel]' : 'input[data-wdx-share-sel]')?.select();
      return;
    }
    if (name === 'dl-file') { const f = file(w); if (f) save(new Blob([f], {type: 'application/json'}), SH().fileName(base())); return; }
    if (name === 'dl-pic' && S.blob) { save(S.blob, `${base()}.png`); return; }
    if (name === 'copy-pic' && S.blob) {
      let ok = false;
      try { if (typeof ClipboardItem === 'function' && navigator.clipboard?.write) { await navigator.clipboard.write([new ClipboardItem({'image/png': S.blob})]); ok = true; } } catch { ok = false; }
      say(ok ? W.picCopied : W.picFail);
      if (ok) flash(btn);
      return;
    }
    if (name === 'send-pic' && S.blob) {
      const f = new File([S.blob], `${base()}.png`, {type: 'image/png'});
      const data = {files: [f], title: t(lookName(w)), text: url(w)};
      try { if (navigator.canShare?.(data)) await navigator.share(data); else await navigator.share({title: data.title, url: url(w)}); } catch { /* cancelled */ }
      return;
    }
    if (name === 'remake') { remake(); return; }
    if (name === 'read') { const ta = dlg.querySelector('[data-wdx-share-in]'); runImport(ta?.value || ''); return; }
    if (name === 'wear') { if (wearImport(S.res)) { S.res = null; S.text = S.raw = ''; close(); } return; }
    if (name === 'switch') { const to = btn?.dataset.wdxShareWho; if (to) switchTo(to).then(() => runImport(S.raw, {fromFile: S.raw !== S.text})); }
  }
  // a copy button says it worked for a moment (the live line says it to screen readers)
  function flash(btn) {
    if (!btn) return;
    btn.classList.add('wdx-share-done');
    setTimeout(() => btn.classList.remove('wdx-share-done'), 1600);
  }
  async function runImport(text, {fromFile = false} = {}) {
    if (!fromFile) S.text = text;
    S.raw = text; S.busy = true; S.res = null;
    draw();
    const r = await importText(text);
    S.busy = false; S.res = r;
    if (dlg?.open) { tab = 'import'; draw({focus: 'msg'}); }
    return r;
  }
  async function readFile(f) {
    const X = SH();
    if (!f) return;
    if (X && f.size > X.MAX_FILE) { S.res = {error: 'share_too_big', source: 'file'}; draw({focus: 'msg'}); return; }
    let text = '';
    try { text = await f.text(); } catch { S.res = {error: 'share_bad_file', source: 'file'}; draw({focus: 'msg'}); return; }
    await runImport(text, {fromFile: true});
  }
  // the character switch is the shell's (lane H): its own Lucia/Jason button, then its char:change
  function switchTo(to) {
    if (whoNow() === to) return Promise.resolve(true);
    const b = ctx.root?.querySelector?.(`[data-wdx-who="${to}"]`);
    if (!b) return Promise.resolve(false);
    return new Promise(res => {
      let done = false;
      const off = bus?.once ? bus.once('char:change', () => { if (!done) { done = true; res(true); } }) : null;
      b.click();
      setTimeout(() => { if (!done) { done = true; off?.(); res(whoNow() === to); } }, 1500);
    });
  }
  function wire(d) {
    d.addEventListener('click', e => {
      if (e.target === d) { close(); return; }               // the backdrop
      const tb = e.target.closest('[data-wdx-share-tab]');
      if (tb) { tab = tb.dataset.wdxShareTab; draw({focus: tab}); if (tab === 'share' && code() && (S.stale || !S.blob) && !S.making) remake(); return; }
      const b = e.target.closest('[data-wdx-share-act]');
      if (b && !b.disabled) act(b.dataset.wdxShareAct, b);
    });
    d.addEventListener('keydown', e => {
      const tb = e.target.closest?.('[data-wdx-share-tab]');
      if (tb && (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'Home' || e.key === 'End')) {
        e.preventDefault();
        tab = tab === 'share' ? 'import' : 'share';
        if (e.key === 'Home') tab = 'share';
        if (e.key === 'End') tab = 'import';
        draw({focus: tab});
        if (tab === 'share' && code() && (S.stale || !S.blob) && !S.making) remake();
        return;
      }
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && e.target.matches?.('[data-wdx-share-in]')) { e.preventDefault(); runImport(e.target.value); }
    });
    d.addEventListener('focusin', e => { if (e.target.matches?.('[data-wdx-share-sel]')) e.target.select(); });
    d.addEventListener('change', e => { if (e.target.matches?.('[data-wdx-share-file]')) { readFile(e.target.files?.[0]); e.target.value = ''; } });
    d.addEventListener('dragover', e => { if (e.target.closest?.('[data-wdx-share-drop]')) { e.preventDefault(); } });
    d.addEventListener('drop', e => { if (e.target.closest?.('[data-wdx-share-drop]')) { e.preventDefault(); readFile(e.dataTransfer?.files?.[0]); } });
    d.addEventListener('close', afterClose);
  }

  // ---------------------------------------------------------------- a link opened: the look in the address
  // The page was opened with #wdx=<code> (the demo, or a link pasted into the address bar): the look is read and worn
  // as one undo step, and the fragment is taken off the address, so a reload keeps the edits made after it. A code for
  // the other character switches to them first. A code that can't be read opens Import with the reason.
  let linkRun = null;
  async function fromAddress() {
    if (typeof location === 'undefined' || !String(location.hash).startsWith(LINK_PREFIX)) return;
    const h = location.hash;
    try { history.replaceState(history.state, '', location.pathname + location.search); } catch { /* the hash stays */ }
    const X = SH();
    let to = null;
    try { to = X.decode(X.fromLink(h) || '').character; } catch { to = null; }
    if (to && to !== whoNow()) { await ready(); await switchTo(to); }
    const r = await importText(h);
    if (r.error) { S.text = h; S.res = r; open({tab: 'import'}); draw({focus: 'msg'}); return; }
    await ready();
    wearImport(r);
  }
  // the shell has finished opening (the viewer said it is ready, or a moment passed)
  function ready() {
    return new Promise(res => {
      let off = null;
      const t0 = setTimeout(() => { off?.(); res(); }, 1200);
      off = bus?.once ? bus.once('viewer:ready', () => { clearTimeout(t0); res(); }) : null;
    });
  }

  // ---------------------------------------------------------------- lifecycle
  function mount(region) {
    el = region || null;
    if (engine()) loadOe();                                   // the states the game writes, for code() and file()
    if (bus) {
      offs.push(bus.on('share:open', () => { if (!dlg?.open) open(); }));
      offs.push(bus.on('outfit:change', d => {
        if (d?.who && d.who !== whoNow()) return;
        S.stale = true;
        if (!dlg?.open || tab !== 'share') return;
        clearTimeout(S.timer);
        draw();
        S.timer = setTimeout(() => { if (dlg?.open && tab === 'share' && code()) remake(); }, 500);
      }));
      offs.push(bus.on('char:change', () => { S.stale = true; if (dlg?.open) { draw(); if (tab === 'share' && code()) remake(); } }));
      offs.push(bus.on('host:update', () => { if (engine()) loadOe().then(() => { if (dlg?.open) draw(); }); else oe = null; }));
    }
    if (typeof window !== 'undefined' && typeof location !== 'undefined') {     // a page (not Node, not a stand-in DOM)
      const onHash = () => { if (!ctx.signal?.aborted && String(location.hash).startsWith(LINK_PREFIX)) linkRun = fromAddress(); };
      window.addEventListener('hashchange', onHash, ctx.signal ? {signal: ctx.signal} : undefined);
      if (!ctx.signal) offs.push(() => window.removeEventListener('hashchange', onHash));
      setTimeout(onHash, 0);                                   // after the shell has wired its own buttons
    }
  }
  function dispose() {
    for (const f of offs.splice(0)) { try { f(); } catch { /* gone */ } }
    clearTimeout(S.timer);
    S.making = 0;
    try { if (dlg?.open) dlg.close(); } catch { /* gone */ }
    dlg?.remove?.(); dlg = null; el = null;
    if (S.url) { try { URL.revokeObjectURL(S.url); } catch { /* gone */ } }
    S.url = ''; S.blob = null; S.res = null;
    void linkRun;
  }
  return {open, close, code, file, link, readLink, importText, card, dispose, mount, url, wear: wearImport};
}
