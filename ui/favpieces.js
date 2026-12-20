// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// Favourite pieces (1.58.0, Discord feature thread 1580873289234911302: "a Favourites tab for single clothing pieces"):
// one heart per garment, in the classic Outfit editor's picker (ui/app.js w3ePicker) and in the new Wardrobe (Browse,
// the Wearing strip and the Looks rail's Favourites, ui/wardrobe/). Both read and write the same record in this
// browser's localStorage, the one the new Wardrobe keeps its favourite looks in (looks.js KEYS.favs):
//   sg-wdx-favs = {v: 1, items: [{id, who, at}], looks: [Look]}
// v is the record's version (a record of another version reads as empty and is never overwritten by a partial one).
// An item is one garment id, which is one colour of a piece, so a favourite remembers the colour it was given in; who is
// the character it was favourited for (a piece both can wear is favoured per character), at when (ms), newest first.
// Nothing leaves the browser, so a favourites file (exportText / importText) carries them to another browser or PC:
//   {format: 'save-garage-favourites', v: 1, pieces: [{id, who, at}], looks: [Look without its picture]}
// An import is someone else's input: read strictly (size limit, 8-hex-digit ids, known characters, at most MAX each),
// added after what is here (nothing here is removed or changed).
// Runs in the page (window.SGFavPieces) and in Node (tests/test_favpieces_158.py). Storage comes in as an argument
// (localStorage in the page), so nothing is touched when the file loads.
(() => {
  const KEY = 'sg-wdx-favs', VERSION = 1, FORMAT = 'save-garage-favourites', MAX = 500, MAX_LOOKS = 200, MAX_FILE = 512 * 1024;
  const WHO = ['lucia', 'jason'], HEX8 = /^[0-9a-f]{8}$/;
  const isWho = w => WHO.includes(w);
  const lower = v => String(v ?? '').toLowerCase();

  // one stored item, cleaned (null when it isn't one)
  function item(x) {
    const id = lower(x?.id);
    if (!HEX8.test(id)) return null;
    const out = {id, who: isWho(x.who) ? x.who : null};
    if (Number.isFinite(x.at) && x.at > 0) out.at = Math.floor(x.at);
    return out;
  }
  // a favourite look from a file: only the fields a Look has, its pieces checked; its picture is never carried
  function look(x) {
    if (!x || typeof x !== 'object' || !isWho(x.who)) return null;
    const src = x.outfit && typeof x.outfit === 'object' ? x.outfit : {};
    const pieces = [], seen = new Set();
    for (const p of Array.isArray(src.pieces) ? src.pieces.slice(0, 60) : []) {
      const id = lower(p?.id), st = lower(p?.state);
      if (!HEX8.test(id) || seen.has(id)) continue;
      seen.add(id);
      pieces.push({id, state: HEX8.test(st) ? st : null, hidden: false, pinned: !!p.pinned});
    }
    const id = String(x.id ?? '').replace(/[\u0000-\u001f\u007f<>]/g, '').slice(0, 80);
    if (!id || !pieces.length) return null;
    const hex = v => (HEX8.test(lower(v)) ? lower(v) : null);
    const flag = Number.isInteger(src.flag) && src.flag >= 0 && src.flag <= 999 ? src.flag : 0;
    return {id, who: x.who, source: ['story', 'save', 'mine', 'shared'].includes(x.source) ? x.source : 'mine',
      name: String(x.name ?? '').replace(/[\u0000-\u001f\u007f]/g, '').slice(0, 80), game: !!x.game,
      tags: (Array.isArray(x.tags) ? x.tags : []).filter(t => typeof t === 'string' && /^[a-z]{1,12}$/.test(t)).slice(0, 13),
      outfit: {who: x.who, slot: hex(src.slot), label: hex(src.label), flag, allowUnwritten: !!src.allowUnwritten, pieces},
      gameOutfit: hex(x.gameOutfit), thumb: null, ...(Number.isFinite(x.at) && x.at > 0 ? {at: Math.floor(x.at)} : {})};
  }

  // the record as stored: {v, items, looks}; anything else in it is kept as it is
  function read(local) {
    let x = null;
    try { x = JSON.parse(local?.getItem(KEY) || 'null'); } catch { x = null; }
    if (!x || typeof x !== 'object' || x.v !== VERSION) return {v: VERSION, items: [], looks: []};
    return {...x, items: Array.isArray(x.items) ? x.items : [], looks: Array.isArray(x.looks) ? x.looks : []};
  }
  function write(local, rec) {
    try { local.setItem(KEY, JSON.stringify({...rec, v: VERSION})); return true; } catch { return false; }
  }
  const mine = (x, who) => !x.who || !who || x.who === who;
  // the character's favourite pieces, newest first: [{id, who, at}]
  function list(local, who) {
    const seen = new Set(), out = [];
    for (const raw of read(local).items) {
      const x = item(raw);
      if (!x || !mine(x, who) || seen.has(x.id)) continue;
      seen.add(x.id);
      out.push(x);
    }
    return out;
  }
  const has = (local, id, who) => list(local, who).some(x => x.id === lower(id));
  // id -> its place in the list (0 the newest), for sorting
  const order = (local, who) => new Map(list(local, who).map((x, i) => [x.id, i]));
  // favourite (on) or not; true when the browser kept it
  function set(local, id, who, on = true, now = Date.now()) {
    id = lower(id);
    if (!HEX8.test(id) || !local) return false;
    const rec = read(local);
    rec.items = rec.items.filter(x => !(lower(x?.id) === id && mine(x, who)));
    if (on) rec.items = [{id, who: isWho(who) ? who : null, at: now}, ...rec.items].slice(0, MAX);
    return write(local, rec);
  }
  // the other way round; the new state, or null when the browser couldn't keep it
  function toggle(local, id, who, now = Date.now()) {
    const on = !has(local, id, who);
    return set(local, id, who, on, now) ? on : null;
  }

  // ---- the favourites file
  function exportText(local, now = Date.now()) {
    const rec = read(local);
    const pieces = rec.items.map(item).filter(Boolean);
    const looks = rec.looks.map(look).filter(Boolean).map(l => { const {thumb, ...rest} = l; void thumb; return rest; });
    return JSON.stringify({format: FORMAT, v: VERSION, made: new Date(now).toISOString(), pieces, looks}, null, 1);
  }
  const fileName = (now = Date.now()) => `save-garage-favourites-${new Date(now).toISOString().slice(0, 10)}.json`;
  // the file's favourites ({pieces, looks}), or an Error whose .code says why not ('fav_size', 'fav_format', 'fav_empty')
  function parse(text) {
    const fail = code => { const e = new Error(code); e.code = code; return e; };
    const s = String(text ?? '').trim();
    if (!s) return fail('fav_empty');
    if (s.length > MAX_FILE) return fail('fav_size');
    let x;
    try { x = JSON.parse(s); } catch { return fail('fav_format'); }
    if (!x || typeof x !== 'object' || x.format !== FORMAT || x.v !== VERSION) return fail('fav_format');
    const pieces = (Array.isArray(x.pieces) ? x.pieces.slice(0, MAX) : []).map(item).filter(p => p && p.who);
    const looks = (Array.isArray(x.looks) ? x.looks.slice(0, MAX_LOOKS) : []).map(look).filter(Boolean);
    if (!pieces.length && !looks.length) return fail('fav_empty');
    return {pieces, looks};
  }
  // add a file's favourites to this browser's: {ok, pieces, looks} (how many were new), or {ok: false, code}
  function importText(local, text) {
    const got = parse(text);
    if (got instanceof Error) return {ok: false, code: got.code};
    const rec = read(local);
    const have = new Set(rec.items.map(item).filter(Boolean).map(x => `${x.who || ''}|${x.id}`));
    const isNew = p => !have.has(`${p.who}|${p.id}`) && !have.has(`|${p.id}`);
    const pieces = got.pieces.filter(p => isNew(p) && (have.add(`${p.who}|${p.id}`), true));
    const lookIds = new Set(rec.looks.map(l => l?.id));
    const looks = got.looks.filter(l => !lookIds.has(l.id) && (lookIds.add(l.id), true));
    if (!pieces.length && !looks.length) return {ok: true, pieces: 0, looks: 0};
    // after this browser's own, in the file's order (this browser's stay first and as they were)
    rec.items = [...rec.items, ...pieces].slice(0, MAX);
    rec.looks = [...rec.looks, ...looks].slice(0, MAX_LOOKS);
    return write(local, rec) ? {ok: true, pieces: pieces.length, looks: looks.length} : {ok: false, code: 'fav_room'};
  }

  const api = {KEY, VERSION, FORMAT, MAX, read, list, has, order, set, toggle, exportText, fileName, parse, importText};
  if (typeof window !== 'undefined') window.SGFavPieces = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
