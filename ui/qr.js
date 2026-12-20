// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// QR codes for addresses meant for another device (GitHub #608): the GarlicSaves sign-in link and, when the editor
// listens on the network, its own address. Written for Save Garage, no library and no network: the code is drawn from
// the text the page already has, as inline SVG (no change to the page's Content-Security-Policy).
//
// What it makes (ISO/IEC 18004): byte mode (UTF-8), error correction level M (about 15% of the code can be damaged or
// covered), versions 1 to 10 (up to 213 bytes; longer text gets no code), the mask with the lowest penalty.
// Loaded before app.js; attaches window.SGQR = {matrix(text), svg(text, label)}.
(() => {
  // per version 1..10, level M: [EC codewords per block, [blocks, data codewords]...]
  const BLOCKS = [null,
    [10, [1, 16]], [16, [1, 28]], [26, [1, 44]], [18, [2, 32]], [24, [2, 43]],
    [16, [4, 27]], [18, [4, 31]], [22, [2, 38], [2, 39]], [22, [3, 36], [2, 37]], [26, [4, 43], [1, 44]]];
  const ALIGN = [null, [], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
  const LEVEL_M = 0;                                       // format bits for M

  // GF(256) with the QR polynomial x^8 + x^4 + x^3 + x^2 + 1
  const EXP = new Array(512), LOG = new Array(256);
  for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 256) x ^= 0x11d; }
  for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
  const mul = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

  function rsGenerator(n) {
    let g = [1];
    for (let i = 0; i < n; i++) {
      const next = new Array(g.length + 1).fill(0);
      g.forEach((c, j) => { next[j] ^= c; next[j + 1] ^= mul(c, EXP[i]); });
      g = next;
    }
    return g;
  }
  function rsRemainder(data, n) {
    const g = rsGenerator(n), r = data.concat(new Array(n).fill(0));
    for (let i = 0; i < data.length; i++) {
      const c = r[i];
      if (c) for (let j = 0; j < g.length; j++) r[i + j] ^= mul(g[j], c);
    }
    return r.slice(data.length);
  }

  const capacity = v => BLOCKS[v].slice(1).reduce((n, [b, d]) => n + b * d, 0);
  const size = v => 17 + 4 * v;

  // the data codewords: mode, length, bytes, terminator, padding
  function codewords(bytes, v) {
    const bits = [], put = (val, n) => { for (let i = n - 1; i >= 0; i--) bits.push((val >>> i) & 1); };
    put(4, 4);
    put(bytes.length, v < 10 ? 8 : 16);
    bytes.forEach(b => put(b, 8));
    const cap = capacity(v) * 8;
    put(0, Math.min(4, cap - bits.length));
    while (bits.length % 8) bits.push(0);
    const out = [];
    for (let i = 0; i < bits.length; i += 8) out.push(bits.slice(i, i + 8).reduce((a, b) => (a << 1) | b, 0));
    for (let pad = 0xec; out.length < capacity(v); pad ^= 0xec ^ 0x11) out.push(pad);
    return out;
  }

  // the data and error-correction blocks, interleaved
  function finalCodewords(data, v) {
    const [ec, ...groups] = BLOCKS[v], blocks = [];
    let at = 0;
    for (const [count, n] of groups) for (let i = 0; i < count; i++) { blocks.push(data.slice(at, at + n)); at += n; }
    const ecs = blocks.map(b => rsRemainder(b, ec)), out = [];
    const longest = Math.max(...blocks.map(b => b.length));
    for (let i = 0; i < longest; i++) blocks.forEach(b => { if (i < b.length) out.push(b[i]); });
    for (let i = 0; i < ec; i++) ecs.forEach(e => out.push(e[i]));
    return out;
  }

  // BCH codes for the format (15 bits) and version (18 bits) information
  function bch(value, poly, shift) {
    let r = value << shift;
    const top = 31 - Math.clz32(poly);
    while (31 - Math.clz32(r) >= top) r ^= poly << (31 - Math.clz32(r) - top);
    return (value << shift) | r;
  }

  const MASKS = [(r, c) => (r + c) % 2 === 0, r => r % 2 === 0, (r, c) => c % 3 === 0, (r, c) => (r + c) % 3 === 0,
    (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0, (r, c) => (r * c) % 2 + (r * c) % 3 === 0,
    (r, c) => ((r * c) % 2 + (r * c) % 3) % 2 === 0, (r, c) => ((r + c) % 2 + (r * c) % 3) % 2 === 0];

  function base(v) {
    const n = size(v), m = Array.from({length: n}, () => new Array(n).fill(null));
    const set = (r, c, on) => { if (r >= 0 && r < n && c >= 0 && c < n) m[r][c] = on; };
    for (const [r0, c0] of [[0, 0], [0, n - 7], [n - 7, 0]]) {          // finders, with their white separators
      for (let r = -1; r <= 7; r++) for (let c = -1; c <= 7; c++) {
        const ring = Math.max(Math.abs(r - 3), Math.abs(c - 3));
        set(r0 + r, c0 + c, ring !== 2 && ring !== 4);
      }
    }
    for (let i = 8; i < n - 8; i++) { m[6][i] = i % 2 === 0; m[i][6] = i % 2 === 0; }   // timing
    const at = ALIGN[v], last = at.length - 1;
    at.forEach((r, i) => at.forEach((c, j) => {
      if ((i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0)) return;   // not over a finder
      for (let dr = -2; dr <= 2; dr++) for (let dc = -2; dc <= 2; dc++) m[r + dr][c + dc] = Math.max(Math.abs(dr), Math.abs(dc)) !== 1;
    }));
    m[n - 8][8] = true;                                                  // the dark module
    for (let i = 0; i < 9; i++) { if (m[8][i] === null) m[8][i] = false; if (m[i][8] === null) m[i][8] = false; }   // format, reserved
    for (let i = 0; i < 8; i++) { m[8][n - 1 - i] = false; if (m[n - 1 - i][8] === null) m[n - 1 - i][8] = false; }
    if (v >= 7) {
      const bits = bch(v, 0x1f25, 12);
      for (let i = 0; i < 18; i++) {
        const on = ((bits >>> i) & 1) === 1, a = Math.floor(i / 3), b = n - 11 + (i % 3);
        m[a][b] = on; m[b][a] = on;
      }
    }
    return m;
  }

  function placeData(m, bytes) {
    const n = m.length, free = m.map(row => row.map(x => x === null));
    let bit = 0;
    const total = bytes.length * 8;
    for (let right = n - 1, up = true; right > 0; right -= 2, up = !up) {
      if (right === 6) right = 5;                                        // the vertical timing column
      for (let k = 0; k < n; k++) {
        const r = up ? n - 1 - k : k;
        for (const c of [right, right - 1]) {
          if (!free[r][c]) continue;
          m[r][c] = bit < total ? ((bytes[bit >>> 3] >>> (7 - (bit & 7))) & 1) === 1 : false;
          bit++;
        }
      }
    }
    return free;
  }

  function withMask(m, free, k) {
    const n = m.length, out = m.map(row => row.slice()), fn = MASKS[k];
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (free[r][c] && fn(r, c)) out[r][c] = !out[r][c];
    const bits = bch((LEVEL_M << 3) | k, 0x537, 10) ^ 0x5412;
    for (let i = 0; i < 15; i++) {
      const on = ((bits >>> i) & 1) === 1;
      // around the top-left finder: down column 8 (skipping the timing row), then left along row 8 (skipping its column)
      if (i < 6) out[i][8] = on; else if (i === 6) out[7][8] = on; else if (i === 7) out[8][8] = on;
      else if (i === 8) out[8][7] = on; else out[8][14 - i] = on;
      // next to the other two
      if (i < 8) out[8][n - 1 - i] = on; else out[n - 15 + i][8] = on;
    }
    return out;
  }

  function penalty(m) {
    const n = m.length;
    let p = 0, dark = 0;
    const line = get => {
      let run = 1;
      for (let i = 1; i <= n; i++) {
        if (i < n && get(i) === get(i - 1)) run++;
        else { if (run >= 5) p += run - 2; run = 1; }
      }
      for (let i = 0; i + 10 < n; i++) {                                 // finder-like 1011101 with 4 light on a side
        const s = Array.from({length: 11}, (_, j) => (get(i + j) ? 1 : 0)).join('');
        if (s === '10111010000' || s === '00001011101') p += 40;
      }
    };
    for (let r = 0; r < n; r++) line(c => m[r][c]);
    for (let c = 0; c < n; c++) line(r => m[r][c]);
    for (let r = 0; r < n - 1; r++) for (let c = 0; c < n - 1; c++) {
      const x = m[r][c];
      if (x === m[r][c + 1] && x === m[r + 1][c] && x === m[r + 1][c + 1]) p += 3;
    }
    m.forEach(row => row.forEach(x => { if (x) dark++; }));
    p += Math.floor(Math.abs(dark * 20 - n * n * 10) / (n * n)) * 10;
    return p;
  }

  // the QR code of text as rows of booleans (true: dark), or null when it is too long for version 10; mask (0 to 7,
  // for tests) picks the mask instead of the lowest penalty
  function matrix(text, mask) {
    const bytes = Array.from(new TextEncoder().encode(String(text)));
    let v = 1;
    while (v <= 10 && bytes.length + (v < 10 ? 2 : 3) > capacity(v)) v++;
    if (v > 10) return null;
    const m = base(v), free = placeData(m, finalCodewords(codewords(bytes, v), v));
    let best = null, bestP = Infinity;
    if (mask >= 0 && mask < 8) return withMask(m, free, mask);
    for (let k = 0; k < 8; k++) {
      const t = withMask(m, free, k), q = penalty(t);
      if (q < bestP) { best = t; bestP = q; }
    }
    return best;
  }

  // an inline SVG of it, with the four-module quiet zone around it; label: the image's accessible name
  function svg(text, label) {
    const m = matrix(text);
    if (!m) return '';
    const n = m.length + 8, esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
    let d = '';
    m.forEach((row, r) => row.forEach((on, c) => { if (on) d += `M${c + 4} ${r + 4}h1v1h-1z`; }));
    return `<svg class="qr" viewBox="0 0 ${n} ${n}" role="img" aria-label="${esc(label || 'QR code')}" shape-rendering="crispEdges"><rect width="${n}" height="${n}" fill="#fff"/><path d="${d}" fill="#000"/></svg>`;
  }

  const api = {matrix, svg};
  if (typeof window !== 'undefined') window.SGQR = api;
  if (typeof module !== 'undefined') module.exports = api;
})();
