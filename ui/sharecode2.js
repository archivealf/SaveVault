// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// The short share codes of 1.57.0 in the page (window.SGShareCode; engine/sharecode2.py is the same in the engine, and
// its docstring, docs/outfit-share.md and docs/vehicle-share.md describe the format): the outfit codes SG2-L-/SG2-J-
// (ui/outfitshare.js writes and reads them) and the Studio preset codes SGP3- (ui/app.js stPreCode, stPreRead). A
// garment, StateName, outfit name, model, Mod shop list or part is its place in a table of Save Garage's own data
// (ui/sharecode2-data.js, append-only; a value no table has goes in whole), the fields are bits, and the text is
// Crockford's base32 in groups of 5 (0-9 and A-Z without I, L, O, U; read in any case, I and L as 1, O as 0), after a
// 24-bit checksum (CRC-32 of the head's letters, the bits and their number). The old codes (SG1, SGP1, SGP2) still read
// as before in outfitshare.js and app.js. Runs in the page and in Node (the tests).
// outfitEncode(letter, kits, label, flag) -> 'SG2-L-...'; outfitDecode(letter, data) -> {label, flag, kits} (ints);
// presetEncode(p, slots) -> 'SGP3-...'; presetDecode(data) -> {name, model, items}. Errors throw an Error whose .code
// is share_checksum, share_version or share_bad_code.
(() => {
  const DATA = () => (typeof window !== 'undefined' && window.SGShareData) || (typeof require === 'function' ? require('./sharecode2-data.js') : null);
  const CHECK_BITS = 24, GROUP = 5, CROCK = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
  const CROCK_IN = {};
  [...CROCK].forEach((c, i) => { CROCK_IN[c] = i; CROCK_IN[c.toLowerCase()] = i; });
  Object.assign(CROCK_IN, {O: 0, o: 0, I: 1, i: 1, L: 1, l: 1});
  const fail = (code, detail) => { const e = new Error(code); e.code = code; if (detail) e.detail = detail; return e; };
  const hex = v => (v >>> 0).toString(16).padStart(8, '0');

  // ---- tables: table(name, set) -> [u32]; the set's length of each table is DATA().versions[set - 1][name]
  const cache = {}, idx = {};
  function full(name) {
    if (!cache[name]) {
      const s = DATA()?.[name];
      if (typeof s !== 'string') throw fail('share_bad_code', 'no tables');
      const out = new Array(s.length / 8);
      for (let i = 0; i < out.length; i++) out[i] = parseInt(s.slice(8 * i, 8 * i + 8), 16) >>> 0;
      cache[name] = out;
    }
    return cache[name];
  }
  const sets = () => DATA()?.versions?.length || 0;
  const len = (name, t) => DATA().versions[t - 1][name];
  const width = (name, t) => { const n = len(name, t); return n ? n.toString(2).length : 0; };
  function index(name, t) {
    const k = name + ':' + t;
    if (!idx[k]) { const m = new Map(), f = full(name), n = len(name, t); for (let i = 0; i < n; i++) m.set(f[i], i); idx[k] = m; }
    return idx[k];
  }

  // ---- bits (an array of 0 and 1: the codes are short)
  class W {
    constructor() { this.b = []; }
    put(x, k) { for (let i = k - 1; i >= 0; i--) this.b.push(Math.floor(x / 2 ** i) % 2); }
    gamma(n) { const x = n + 1, L = x.toString(2).length; this.put(0, L - 1); this.put(x, L); }
    ref(name, t, v) { const i = index(name, t).get(v >>> 0), k = width(name, t); if (i === undefined) { this.put(len(name, t), k); this.put(v >>> 0, 32); } else this.put(i, k); }
  }
  class R {
    constructor(b) { this.b = b; this.at = 0; }
    get(k) { if (this.at + k > this.b.length) throw new Error('bits missing'); let x = 0; for (let i = 0; i < k; i++) x = x * 2 + this.b[this.at++]; return x; }
    gamma() { let z = 0; while (this.get(1) === 0) if (++z > 24) throw new Error('number too large'); return (2 ** z + this.get(z)) - 1; }
    ref(name, t) { const n = len(name, t), i = this.get(width(name, t)); if (i === n) return this.get(32); if (i > n) throw new Error(name + ' index'); return full(name)[i]; }
    set() { const t = this.gamma() + 1; if (t > sets()) throw fail('share_version', 'table set ' + t); return t; }
    end() { const rest = this.b.length - this.at; if (rest >= 5 || this.get(rest) !== 0) throw new Error('bits left over'); }
  }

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
  // the checksum: CRC-32 of the head's letters, the bits packed into bytes (zero-padded) and their number (u16)
  function check(head, bits) {
    const out = [...head].map(c => c.charCodeAt(0));
    for (let i = 0; i < bits.length; i += 8) { let x = 0; for (let j = 0; j < 8; j++) x = x * 2 + (bits[i + j] || 0); out.push(x); }
    out.push((bits.length >> 8) & 255, bits.length & 255);
    return crc32(Uint8Array.from(out)) & 0xffffff;
  }
  function toText(head, bits) {
    const b = [...bits];
    while ((CHECK_BITS + b.length) % 5) b.push(0);
    const w = new W(); w.put(check(head, b), CHECK_BITS);
    const all = w.b.concat(b);
    let s = '';
    for (let i = 0; i < all.length; i += 5) s += CROCK[all[i] * 16 + all[i + 1] * 8 + all[i + 2] * 4 + all[i + 3] * 2 + all[i + 4]];
    return s.match(new RegExp(`.{1,${GROUP}}`, 'g')).join('-');
  }
  function fromText(head, data) {
    const s = String(data).replace(/-/g, '');
    if (!s || [...s].some(c => !(c in CROCK_IN)) || 5 * s.length <= CHECK_BITS) throw fail('share_checksum');
    const all = [];
    for (const c of s) { const v = CROCK_IN[c]; for (let i = 4; i >= 0; i--) all.push((v >> i) & 1); }
    const r = new R(all), crc = r.get(CHECK_BITS), bits = all.slice(CHECK_BITS);
    if (check(head, bits) !== crc) throw fail('share_checksum');
    return bits;
  }
  // the set that gives the shortest code (ties: the oldest)
  function best(fn) {
    let out = null;
    for (let t = 1; t <= sets(); t++) { const b = fn(t); if (!out || b.length < out.length) out = b; }
    return out;
  }
  const bad = e => (e.code ? e : fail('share_bad_code', e.message));

  // ---- the outfit code: SG2-<L|J>-<data> (engine/sharecode2.py THE OUTFIT CODE)
  function outfitBits(t, kits, label, flag) {
    const w = new W(), states = [];
    w.gamma(t - 1); w.put(label ? 1 : 0, 1); w.put(flag ? 1 : 0, 1);
    if (label) w.ref('labels', t, label);
    if (flag) w.put(flag, 10);
    for (const [, s] of kits) if (!states.includes(s)) states.push(s);
    w.gamma(states.length);
    for (const s of states) w.ref('states', t, s);
    w.put(kits.length, 6);
    const sw = states.length > 1 ? (states.length - 1).toString(2).length : 0;
    for (const [g, s] of kits) { w.ref('garments', t, g); w.put(states.indexOf(s), sw); }
    return w.b;
  }
  // kits [[garment, state]] as ints, label and flag ints, checked by the caller (outfitshare.js encode)
  const outfitEncode = (letter, kits, label, flag) => `SG2-${letter}-${toText('SG2' + letter, best(t => outfitBits(t, kits, label, flag)))}`;
  function outfitDecode(letter, data) {
    const bits = fromText('SG2' + letter, data), r = new R(bits);
    try {
      const t = r.set(), hasLabel = r.get(1), hasFlag = r.get(1);
      const label = hasLabel ? r.ref('labels', t) : 0, flag = hasFlag ? r.get(10) : 0, ns = r.gamma();
      if (ns > 60) throw new Error('states');
      const states = [];
      for (let i = 0; i < ns; i++) states.push(r.ref('states', t));
      const nk = r.get(6);
      if (nk > 60) throw new Error('kits');
      const sw = ns > 1 ? (ns - 1).toString(2).length : 0, kits = [];
      for (let i = 0; i < nk; i++) { const g = r.ref('garments', t), si = r.get(sw); if (si >= ns) throw new Error('state index'); kits.push([g, states[si]]); }
      if ((hasLabel && !label) || (hasFlag && !flag)) throw new Error('empty field');
      if (outfitBits(t, kits, label, flag).join('') !== bits.slice(0, r.at).join('')) throw new Error('not the way it is written');
      r.end();
      return {label, flag, kits};
    } catch (e) { throw bad(e); }
  }

  // ---- the Studio preset code: SGP3-<data>
  //   gamma(set - 1), ref MODELS the model, the name: 0 and gamma(length) and 6 bits a character of NAME64, or 1 and
  //   gamma(bytes) and its UTF-8 bytes; then gamma(n) and n parts alone (ref PARTS: the list is found from the word on
  //   apply), gamma(n) and n [ref PSLOTS the list, ref PARTS the part], gamma(n) and n lists set to stock (ref PSLOTS)
  const NAME64 = ' abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-';
  const num = h => parseInt(h, 16) >>> 0;
  // p {name, model, items: [[list joaat hex or '', word hex or '']]}; slots: the model's Mod shop lists, where known (a
  // word in one of them only goes in alone, as SGP2)
  function presetEncode(p, slots = null) {
    let name = [...String(p.name || '')].slice(0, 40).join('');
    while (new TextEncoder().encode(name).length > 120) name = [...name].slice(0, -1).join('');
    const inLists = new Map();
    for (const sl of slots || []) for (const o of sl.options || []) inLists.set(o, (inLists.get(o) || 0) + 1);
    const alone = [], pairs = [], stock = [];
    for (const [h, w] of p.items) {
      if (!w) stock.push(h);
      else if (!h || inLists.get(w) === 1) alone.push(w);
      else pairs.push([h, w]);
    }
    const utf = [...new TextEncoder().encode(name)];
    const bits = best(t => {
      const w = new W();
      w.gamma(t - 1); w.ref('models', t, num(p.model));
      if ([...name].every(c => NAME64.includes(c))) { w.put(0, 1); w.gamma(name.length); for (const c of name) w.put(NAME64.indexOf(c), 6); }
      else { w.put(1, 1); w.gamma(utf.length); for (const b of utf) w.put(b, 8); }
      w.gamma(alone.length); for (const x of alone) w.ref('parts', t, num(x));
      w.gamma(pairs.length); for (const [h, x] of pairs) { w.ref('pslots', t, num(h)); w.ref('parts', t, num(x)); }
      w.gamma(stock.length); for (const h of stock) w.ref('pslots', t, num(h));
      return w.b;
    });
    return `SGP3-${toText('SGP3', bits)}`;
  }
  // -> {name, model, items} (items as SGP2's: alone ['', word], pairs [list, word], stock [list, ''])
  function presetDecode(data) {
    const r = new R(fromText('SGP3', data));
    try {
      const t = r.set(), model = hex(r.ref('models', t));
      let name;
      if (r.get(1) === 0) { const n = r.gamma(); if (n > 40) throw new Error('name'); name = ''; for (let i = 0; i < n; i++) { const c = r.get(6); name += NAME64[c]; } }
      else {
        const n = r.gamma(); if (n > 120) throw new Error('name');
        const b = []; for (let i = 0; i < n; i++) b.push(r.get(8));
        name = new TextDecoder('utf-8', {fatal: true}).decode(Uint8Array.from(b));
        if ([...name].every(c => NAME64.includes(c))) throw new Error('not the way it is written');
      }
      const items = [];
      for (let n = r.gamma(); n > 0; n--) { if (items.length >= 255) throw new Error('items'); items.push(['', hex(r.ref('parts', t))]); }
      for (let n = r.gamma(); n > 0; n--) { if (items.length >= 255) throw new Error('items'); const h = hex(r.ref('pslots', t)); items.push([h, hex(r.ref('parts', t))]); }
      for (let n = r.gamma(); n > 0; n--) { if (items.length >= 255) throw new Error('items'); items.push([hex(r.ref('pslots', t)), '']); }
      r.end();
      return {name, model, items};
    } catch (e) { throw bad(e); }
  }

  const api = {outfitEncode, outfitDecode, presetEncode, presetDecode, crc32, toText, fromText, CROCK, GROUP, CHECK_BITS};
  if (typeof window !== 'undefined') window.SGShareCode = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
