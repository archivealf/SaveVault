// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// Outfit share codes and outfit files (the Outfit editor's and Saved outfits' Share, 1.52.0): one outfit as a short
// code to paste in a chat (SG2-L-... for Lucia, SG2-J-... for Jason since 1.57.0: ui/sharecode2.js, about half as long
// as the SG1 codes, which still read), or one or more as a small .sgoutfit.json file.
// The same format as engine/outfitshare.py, whose docstring and docs/outfit-share.md describe it. SG1: base64url of a small
// binary (the name label, the flag, the StateNames once each, the garments with an index into them) and a CRC-32 over
// the version, the character and all of it, so a typo is caught. Codes and files are someone else's input: read
// strictly (size limits, only known fields, 8-hex-digit hashes, no zeros, each garment once, at most 60), and display
// names are plain text the page always escapes. Whether the game writes those garments, states and names for this
// character is the Outfit editor's check (engine/outfiteditor.py), which every imported outfit goes through.
// encode(who, kits, label, flag) -> an SG2 code (encodeSG1: the old SG1 code); decode(text) -> {character, label, flag,
// kits}, from an SG2 or SG1 code; buildFile([outfit]) -> text;
// parseFile(text) -> [outfit]. Errors throw an Error whose .code is one of outfitshare.py's (share_checksum, ...).
// Runs in the page (window.SGOutfitShare) and in Node (tests/test_outfit_share.py).
(() => {
  const VERSION = 1, VERSION2 = 2, PREFIX = 'SG1', FILE_FORMAT = 'save-garage-outfits', FILE_VERSION = 1, LEGACY = 'save-garage-outfit';
  const WHO = {L: 'lucia', J: 'jason'}, LETTER = {lucia: 'L', jason: 'J'};
  const MAX_KITS = 60, MAX_CODE = 1500, MAX_FILE = 256 * 1024, MAX_OUTFITS = 50, MAX_NAME = 100;
  const HEX8 = /^[0-9a-fA-F]{8}$/, CTRL = /[\u0000-\u001f\u007f<>]/, CTRL_ALL = new RegExp(CTRL.source, 'g');
  const OUTFIT_KEYS = new Set(['character', 'label', 'flag', 'kits', 'name', 'pieces']);
  const fail = (code, detail) => { const e = new Error(code); e.code = code; if (detail) e.detail = detail; return e; };
  const hex = v => (v >>> 0).toString(16).padStart(8, '0');

  let TABLE = null;
  function crc32(bytes) {
    if (!TABLE) {
      TABLE = new Uint32Array(256);
      for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; TABLE[n] = c >>> 0; }
    }
    let c = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) c = TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }
  const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
  function b64(bytes) {
    let s = '';
    for (let i = 0; i < bytes.length; i += 3) {
      const n = (bytes[i] << 16) | ((bytes[i + 1] ?? 0) << 8) | (bytes[i + 2] ?? 0), m = Math.min(3, bytes.length - i);
      s += B64[(n >> 18) & 63] + B64[(n >> 12) & 63] + (m > 1 ? B64[(n >> 6) & 63] : '') + (m > 2 ? B64[n & 63] : '');
    }
    return s;
  }
  function unb64(s) {
    if (!/^[A-Za-z0-9_-]*$/.test(s) || s.length % 4 === 1) return null;
    const out = [];
    for (let i = 0; i < s.length; i += 4) {
      const q = s.slice(i, i + 4), v = [...q].map(ch => B64.indexOf(ch));
      const n = (v[0] << 18) | (v[1] << 12) | ((v[2] ?? 0) << 6) | (v[3] ?? 0);
      out.push((n >> 16) & 255);
      if (q.length > 2) out.push((n >> 8) & 255);
      if (q.length > 3) out.push(n & 255);
    }
    const bytes = Uint8Array.from(out);
    return b64(bytes) === s ? bytes : null;            // only the one way of writing it (unused bits can't hide a typo)
  }
  const ascii = s => Uint8Array.from([...s].map(ch => ch.charCodeAt(0)));
  const num = v => typeof v === 'number' ? v >>> 0 : parseInt(v, 16) >>> 0;

  function checkOutfit(kits, label, flag, code) {
    if (!Number.isInteger(flag) || flag < 0 || flag > 999) throw fail(code, 'flag');
    if (kits.some(([g, s]) => !g || !s)) throw fail(code, 'zero hash');
    if (new Set(kits.map(k => k[0])).size !== kits.length) throw fail(code, 'a garment twice');
    if (kits.length && !label) throw fail(code, 'no name');
    if (!kits.length && flag) throw fail(code, 'flag without garments');
  }

  // the short codes (ui/sharecode2.js): the page's window.SGShareCode, or the file next to this one in Node
  const SC = () => (typeof window !== 'undefined' && window.SGShareCode) || (typeof require === 'function' ? require('./sharecode2.js') : null);
  // ---- the code
  function checked(who, kits, label, flag) {
    if (!LETTER[who]) throw fail('share_bad_code', 'character');
    const ks = (kits || []).map(([g, s]) => [num(g), num(s)]), lab = label ? num(label) : 0;
    if (ks.length > MAX_KITS) throw fail('share_bad_code', 'kits');
    checkOutfit(ks, lab, flag, 'share_bad_code');
    return {ks, lab};
  }
  // 1.57.0: the SG2 code
  function encode(who, kits, label, flag = 0) {
    const {ks, lab} = checked(who, kits, label, flag);
    return SC().outfitEncode(LETTER[who], ks, lab, flag);
  }
  // the old SG1 code (1.52.0 to 1.56.0)
  function encodeSG1(who, kits, label, flag = 0) {
    const {ks, lab} = checked(who, kits, label, flag);
    const states = [];
    for (const [, s] of ks) if (!states.includes(s)) states.push(s);
    const body = new Uint8Array(8 + 4 * states.length + 5 * ks.length), dv = new DataView(body.buffer);
    let at = 0;
    dv.setUint32(at, lab); dv.setUint16(at + 4, flag); dv.setUint8(at + 6, states.length); at += 7;
    for (const s of states) { dv.setUint32(at, s); at += 4; }
    dv.setUint8(at++, ks.length);
    for (const [g, s] of ks) { dv.setUint32(at, g); dv.setUint8(at + 4, states.indexOf(s)); at += 5; }
    const letter = LETTER[who], head = ascii(PREFIX + letter), all = new Uint8Array(head.length + body.length);
    all.set(head); all.set(body, head.length);
    const out = new Uint8Array(body.length + 4);
    out.set(body); new DataView(out.buffer).setUint32(body.length, crc32(all));
    return `${PREFIX}-${letter}-${b64(out)}`;
  }
  // a code pasted from a chat (engine/outfitshare.py candidates, 1.54.0): found in the text from SG<n>-<letter>- on (not
  // inside a link or a word), its characters and the spaces and line breaks inside it, up to anything else; words on the
  // next line are tried without and with each next piece, and the checksum tells which is the code
  const SPACE = '[ \\t\\r\\n\\f\\v\\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]';
  const INVISIBLE = /[­​-‍⁠﻿]/g, DASHES = /[‐-―−﹘﹣－]/g;
  const HEAD = new RegExp(`(^|[^A-Za-z0-9_/-])(SG${SPACE}*(\\d{1,3})${SPACE}*-${SPACE}*([A-Za-z])${SPACE}*-)`, 'i');
  const PIECE = new RegExp(`^${SPACE}*([A-Za-z0-9_-]+)`);
  function candidates(text) {
    if (typeof text !== 'string') throw fail('share_empty');
    if (text.length > MAX_CODE * 4) throw fail('share_too_long');
    const t = text.replace(INVISIBLE, '').replace(DASHES, '-'), m = HEAD.exec(t);
    if (!m) {
      const x = t.replace(new RegExp(`${SPACE}+`, 'g'), '').replace(/^[`'"<>*_|~]+|[`'"<>*_|~]+$/g, '');
      if (!x) throw fail('share_empty');
      if (x.length > MAX_CODE) throw fail('share_too_long');
      return [x];
    }
    const head = `SG${m[3]}-${m[4]}-`, pieces = [];
    let at = m.index + m[0].length, n = 0;
    for (;;) {
      const p = PIECE.exec(t.slice(at));
      if (!p) break;
      pieces.push(p[1]); at += p[0].length; n += p[1].length;
      if (n > MAX_CODE) break;
    }
    const out = [];
    for (let k = 1; k <= pieces.length; k++) {
      const c = head + pieces.slice(0, k).join('');
      for (const x of [c, c.replace(/_+$/, '')]) if (x.length <= MAX_CODE && !out.includes(x)) out.push(x);
    }
    if (!out.length) { if (pieces.length) throw fail('share_too_long'); out.push(head); }
    return out;
  }
  const clean = text => candidates(text)[0];
  function decode(text) {
    let err = null;
    for (const t of candidates(text)) {
      try { return decodeOne(t); } catch (e) { if (e.code !== 'share_checksum') throw e; err = e; }
    }
    throw err;
  }
  function decodeOne(t) {
    const m = /^SG(\d{1,3})-([A-Za-z])-(.*)$/i.exec(t);
    if (!m) throw fail('share_not_code');
    if (Number(m[1]) === VERSION2) {                   // SG2 (1.57.0)
      const letter = m[2].toUpperCase();
      if (!WHO[letter]) throw fail('share_bad_code', 'character');
      const o = SC().outfitDecode(letter, m[3]);
      checkOutfit(o.kits, o.label, o.flag, 'share_bad_code');
      return {character: WHO[letter], label: hex(o.label), flag: o.flag, kits: o.kits.map(([g, s]) => [hex(g), hex(s)])};
    }
    if (Number(m[1]) !== VERSION) throw fail('share_version', m[1]);
    const letter = m[2].toUpperCase();
    if (!WHO[letter]) throw fail('share_bad_code', 'character');
    const raw = unb64(m[3]);
    if (!raw || raw.length < 4) throw fail('share_checksum');
    const body = raw.subarray(0, raw.length - 4), head = ascii(PREFIX + letter), all = new Uint8Array(head.length + body.length);
    all.set(head); all.set(body, head.length);
    if (crc32(all) !== new DataView(raw.buffer, raw.byteOffset).getUint32(raw.length - 4)) throw fail('share_checksum');
    const dv = new DataView(body.buffer, body.byteOffset, body.length), kits = [];
    let label, flag;
    try {
      label = dv.getUint32(0); flag = dv.getUint16(4);
      const ns = dv.getUint8(6); let at = 7;
      if (ns > MAX_KITS) throw fail('share_bad_code', 'states');
      const states = [];
      for (let i = 0; i < ns; i++, at += 4) states.push(dv.getUint32(at));
      const nk = dv.getUint8(at++);
      if (nk > MAX_KITS) throw fail('share_bad_code', 'kits');
      for (let i = 0; i < nk; i++, at += 5) {
        const g = dv.getUint32(at), si = dv.getUint8(at + 4);
        if (si >= ns) throw fail('share_bad_code', 'state index');
        kits.push([g, states[si]]);
      }
      if (at !== body.length) throw fail('share_bad_code', 'trailing bytes');
    } catch (e) { throw e.code ? e : fail('share_bad_code', 'short'); }
    checkOutfit(kits, label, flag, 'share_bad_code');
    return {character: WHO[letter], label: hex(label), flag, kits: kits.map(([g, s]) => [hex(g), hex(s)])};
  }

  // ---- the file
  const hex8 = (v, what) => { if (typeof v !== 'string' || !HEX8.test(v)) throw fail('share_bad_file', what); return parseInt(v, 16) >>> 0; };
  const name = (v, what) => { if (v == null) return null; if (typeof v !== 'string' || [...v].length > MAX_NAME || CTRL.test(v)) throw fail('share_bad_file', what); return v; };
  const isObj = o => !!o && typeof o === 'object' && !Array.isArray(o);
  function outfit(o, i) {
    const where = `outfit ${i + 1}`;
    if (!isObj(o) || Object.keys(o).some(k => !OUTFIT_KEYS.has(k)) || !['character', 'label', 'kits'].every(k => k in o)) throw fail('share_bad_file', where + ': fields');
    if (typeof o.character !== 'string' || !LETTER[o.character] || !Object.hasOwn(LETTER, o.character)) throw fail('share_bad_file', where + ': character');
    const label = hex8(o.label, where + ': label'), flag = o.flag ?? 0;
    if (!Number.isInteger(flag) || flag < 0 || flag > 999) throw fail('share_bad_file', where + ': flag');
    if (!Array.isArray(o.kits) || o.kits.length > MAX_KITS) throw fail('share_bad_file', where + ': kits');
    const ks = o.kits.map(k => { if (!Array.isArray(k) || k.length !== 2) throw fail('share_bad_file', where + ': kits');
      return [hex8(k[0], where + ': garment'), hex8(k[1], where + ': state')]; });
    checkOutfit(ks, label, flag, 'share_bad_file');
    const x = {character: o.character, label: hex(label), flag, kits: ks.map(([g, s]) => [hex(g), hex(s)])};
    const n = name(o.name, where + ': name');
    if (n) x.name = n;
    if (o.pieces != null) {
      if (!isObj(o.pieces) || Object.keys(o.pieces).length > MAX_KITS) throw fail('share_bad_file', where + ': pieces');
      const have = new Set(ks.map(k => k[0])), ps = {};
      for (const [g, v] of Object.entries(o.pieces)) {
        if (!have.has(hex8(g, where + ': pieces'))) throw fail('share_bad_file', where + ': pieces');
        ps[g.toLowerCase()] = name(v, where + ': pieces');
      }
      x.pieces = ps;
    }
    return x;
  }
  function parseFile(text) {
    if (typeof text !== 'string') throw fail('share_bad_file');
    if (new TextEncoder().encode(text).length > MAX_FILE) throw fail('share_too_big');
    let obj;
    try { obj = JSON.parse(text.replace(/^﻿/, '')); } catch { throw fail('share_bad_file', 'not JSON'); }
    if (!isObj(obj)) throw fail('share_bad_file');
    if (obj.format === LEGACY) {                       // the Outfit editor's earlier export (1.51.0): one outfit
      const extra = Object.keys(obj).some(k => !['format', 'version', 'character', 'slot', 'label', 'labelName', 'flag', 'kits'].includes(k));
      if (obj.version !== 1 || extra) throw fail(obj.version !== 1 ? 'share_version' : 'share_bad_file', 'export');
      const o = {};
      for (const k of ['character', 'label', 'flag', 'kits']) if (k in obj) o[k] = obj[k];
      if (typeof obj.labelName === 'string') o.name = obj.labelName;
      return [outfit(o, 0)];
    }
    if (obj.format !== FILE_FORMAT) throw fail('share_bad_file', 'format');
    if (obj.version !== FILE_VERSION) throw fail('share_version', String(obj.version));
    if (Object.keys(obj).some(k => !['format', 'version', 'outfits'].includes(k))) throw fail('share_bad_file', 'fields');
    if (!Array.isArray(obj.outfits) || !obj.outfits.length) throw fail('share_bad_file', 'outfits');
    if (obj.outfits.length > MAX_OUTFITS) throw fail('share_too_big');
    return obj.outfits.map(outfit);
  }
  function buildFile(outfits) {
    const out = outfits.map(o => {
      const x = {character: o.character, label: o.label, flag: o.flag || 0, kits: o.kits.map(k => [k[0], k[1]])};
      if (o.name) x.name = String(o.name).replace(CTRL_ALL, ' ').slice(0, MAX_NAME);
      if (o.pieces && Object.keys(o.pieces).length) x.pieces = Object.fromEntries(Object.entries(o.pieces).filter(([, v]) => v).map(([g, v]) => [g, String(v).replace(CTRL_ALL, ' ').slice(0, MAX_NAME)]));
      return x;
    });
    const text = JSON.stringify({format: FILE_FORMAT, version: FILE_VERSION, outfits: out}, null, 2);
    parseFile(text);                                   // never a file this wouldn't read back
    return text;
  }
  // a file name from an outfit's name: letters, digits and dashes only
  const fileName = base => `${String(base || 'outfit').normalize('NFKD').replace(/[^\w-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'outfit'}.sgoutfit.json`;
  // an imported outfit made to fit the slot it goes into (engine/outfitshare.py fit, 1.54.0): the flag stays when it is 0
  // or the slot's own, else 0; the name stays when this save lists it for the character, else the game's "Outfit"
  const GENERIC = 'cbe62f7c';
  function fit(o, labels, slotFlag = 0) {
    const x = {...o}, notes = [];
    if (x.kits?.length && x.flag && x.flag !== slotFlag) { notes.push({what: 'flag', from: x.flag, to: 0}); x.flag = 0; }
    const known = new Set([...(labels || []).map(h => String(h).toLowerCase()), GENERIC]);
    if (x.kits?.length && x.label && !known.has(x.label.toLowerCase())) { notes.push({what: 'label', from: x.label, to: GENERIC}); x.label = GENERIC; }
    return [x, notes];
  }
  // a link to a look (the new Wardrobe's Share, ui/wardrobe/share.js): the code rides in the address's #fragment after
  // LINK_PREFIX, so the look travels inside the link and never reaches a server. fromLink(text) -> the code part of a
  // link, a fragment or a pasted text holding one (null when there is none); toLink(base, code) -> the address without
  // its own fragment, then the code's. decode() reads the code part as it reads any pasted code.
  const LINK_PREFIX = '#wdx=';
  function fromLink(text) {
    if (typeof text !== 'string' || text.length > MAX_CODE * 4) return null;
    const i = text.indexOf(LINK_PREFIX);
    if (i < 0) return null;
    let c = text.slice(i + LINK_PREFIX.length).split(/[\s&#?]/)[0];
    try { c = decodeURIComponent(c); } catch { return null; }
    return c && c.length <= MAX_CODE ? c : null;
  }
  const toLink = (base, code) => String(base || '').replace(/#.*$/s, '') + LINK_PREFIX + code;
  const api = {encode, encodeSG1, decode, clean, candidates, fit, parseFile, buildFile, fileName, crc32, fromLink, toLink, LINK_PREFIX, MAX_KITS, MAX_CODE, MAX_FILE, MAX_OUTFITS, FILE_EXT: '.sgoutfit.json'};
  if (typeof window !== 'undefined') window.SGOutfitShare = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
