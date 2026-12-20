// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Teleport map's places (an ES module, loaded by app.js with the map): GTAVIMap's data (map data: GTAVIMap by
// jeanropke, https://jeanropke.github.io/GTAVIMap/) in Save Garage's own format, ui/map/places.json and
// places-vehicles.json (tools/gen_places.py), drawn on a canvas of their own over any of the map's views.
//
// createPlaces(ctl, opts) puts the canvas in the map (ctl.surface) and returns
//   {setData(D, V), setOn(Set of category ids), setDone(Map category id -> Set of place indexes), setSelected({c, i} | null),
//    draw(), tap(px, py, pointerType): {c, i} | null, dispose()}
// It draws through ctl.project(x, y) (screen pixels in the map, NaN when behind the camera), after each of the map's
// own drawings (the map's opts.onFrame calls draw()). Far out the places are small dots; nearer, a round icon each
// in its category's colour. A place the save has done is drawn faint with a tick.
// glyphSvg(cat, size) is the same icon as an <svg>, for the layer list and the place card.

export const GLYPHS = {
  bird: 'M2 10c3.5-3.5 7-3 10 2.5 3-5.5 6.5-6 10-2.5 M12 12.5v6 M9.5 20.5h5',
  coin: 'M20 12a8 8 0 1 1-16 0a8 8 0 1 1 16 0z M12 7v10 M15 9.5c-.5-1-1.5-1.5-3-1.5-1.7 0-3 .8-3 2s1.3 1.6 3 2 3 .8 3 2-1.3 2-3 2c-1.5 0-2.5-.5-3-1.5',
  meteor: 'M14 15a5 5 0 1 1-10 0a5 5 0 1 1 10 0z M13 11l7-7 M10 8l5-5 M16 14l5-5',
  watch: 'M17 12a5 5 0 1 1-10 0a5 5 0 1 1 10 0z M9 7.5l1-4.5h4l1 4.5 M9 16.5l1 4.5h4l1-4.5 M12 10v2l1 1',
  book: 'M4 5c0-1 1-2 2-2h14v16H6c-1 0-2 1-2 2z M4 19c0-1 1-2 2-2h14',
  paint: 'M18 3l3 3-9 9-3-3z M9 12c-3 0-5 2-5 5 0 2-1 3-2 4 4 0 8-1 8-5',
  box: 'M3 7l9-4 9 4v10l-9 4-9-4z M3 7l9 4 9-4 M12 11v10',
  wave: 'M2 9c2-2 4-2 6 0s4 2 6 0 4-2 6 0 M2 15c2-2 4-2 6 0s4 2 6 0 4-2 6 0',
  chest: 'M3 10c0-4 4-6 9-6s9 2 9 6v9H3z M3 10h18 M11 10v3h2v-3',
  music: 'M9 18V5l11-2v13 M9 18a3 3 0 1 1-6 0a3 3 0 1 1 6 0z M20 16a3 3 0 1 1-6 0a3 3 0 1 1 6 0z',
  lotus: 'M12 20c-5 0-9-3-9-7 3 0 6 2 9 7 3-5 6-7 9-7 0 4-4 7-9 7z M12 20c-3-4-3-9 0-14 3 5 3 10 0 14z',
  wrench: 'M15 4a5 5 0 0 0-4.5 7L3 18.5 5.5 21l7.5-7.5A5 5 0 0 0 20 9l-3 3-3-1-1-3z',
  card: 'M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M12 8l2.5 4-2.5 4-2.5-4z',
  ramp: 'M3 19h18V9z M5 8c3-3 7-4 11-3',
  parachute: 'M3 11a9 9 0 0 1 18 0z M3 11l9 9 9-9 M12 11v9',
  bridge: 'M2 8h20 M4 8v12 M20 8v12 M4 18c3-6 13-6 16 0',
  plane: 'M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z',
  camera: 'M3 8h4l2-3h6l2 3h4v12H3z M16 13a4 4 0 1 1-8 0a4 4 0 1 1 8 0z',
  ball: 'M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0z M3 12h18 M12 3v18 M5.6 5.6c3 3 3 9.8 0 12.8 M18.4 5.6c-3 3-3 9.8 0 12.8',
  cue: 'M12 16a4 4 0 1 1-8 0a4 4 0 1 1 8 0z M11 13l9-9',
  flag: 'M5 21V4 M5 4h12l-2 4 2 4H5',
  gamepad: 'M6 8h12a4 4 0 0 1 4 4v1a4 4 0 0 1-7 2.5H9A4 4 0 0 1 2 13v-1a4 4 0 0 1 4-4z M7 11v3 M5.5 12.5h3 M16 12h.01 M18 14h.01',
  fish: 'M5 12c3-4 6-6 9-6 4 0 6 3 7 6-1 3-3 6-7 6-3 0-6-2-9-6z M5 12L2 8 M5 12l-3 4 M16 11h.01',
  target: 'M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0z M17 12a5 5 0 1 1-10 0a5 5 0 1 1 10 0z M12 12h.01',
  dumbbell: 'M6 7v10 M18 7v10 M3 10v4 M21 10v4 M6 12h12',
  drone: 'M9 9h6v6H9z M9 9L6 6 M15 9l3-3 M9 15l-3 3 M15 15l3 3 M3 6h6 M15 6h6 M3 18h6 M15 18h6',
  skull: 'M12 3a8 8 0 0 0-8 8c0 3 2 5 3 6v3h10v-3c1-1 3-3 3-6a8 8 0 0 0-8-8z M9 11h.01 M15 11h.01 M10 20v-2 M14 20v-2',
  flask: 'M9 3h6 M10 3v6L4 19a1 1 0 0 0 1 2h14a1 1 0 0 0 1-2l-6-10V3 M7 15h10',
  tree: 'M12 21v-5 M12 3l6 8h-3l4 5H5l4-5H6z',
  phone: 'M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M11 18h2',
  safe: 'M4 4h16v16H4z M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0z M6 20v1 M18 20v1',
  key: 'M12 15a4 4 0 1 1-8 0a4 4 0 1 1 8 0z M11 12l9-9 M17 6l3 3 M15 8l2 2',
  bank: 'M3 9l9-6 9 6z M5 9v9 M10 9v9 M14 9v9 M19 9v9 M3 21h18',
  cash: 'M2 7h20v10H2z M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0z M6 12h.01 M18 12h.01',
  gem: 'M6 3h12l4 6-10 12L2 9z M2 9h20 M10 3L8 9l4 12 4-12-2-6',
  cart: 'M3 4h2l3 11h11l2-8H6 M9 20h.01 M18 20h.01',
  bottle: 'M10 2h4 M10 2v5c-2 1-3 3-3 5v9h10v-9c0-2-1-4-3-5V2 M7 14h10',
  food: 'M4 11a8 6 0 0 1 16 0z M3 14h18 M4 17h16v1a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3z',
  cup: 'M5 8h12v6a5 5 0 0 1-5 5h-2a5 5 0 0 1-5-5z M17 10h2a2 2 0 0 1 0 4h-2 M8 3v2 M12 3v2',
  scissors: 'M9 6a3 3 0 1 1-6 0a3 3 0 1 1 6 0z M9 18a3 3 0 1 1-6 0a3 3 0 1 1 6 0z M8.5 8L20 18 M8.5 16L20 6',
  pen: 'M17 3l4 4L8 20H4v-4z M14 6l4 4',
  shirt: 'M8 3L3 6l2 5 3-1v11h8V10l3 1 2-5-5-3c0 2-2 3-4 3S8 5 8 3z',
  bolt: 'M13 2L4 14h7l-1 8 9-12h-7z',
  fuel: 'M4 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16 M3 21h12 M4 10h10 M14 8l4 3v7a2 2 0 0 0 4 0V9l-3-3',
  spray: 'M9 9h6v12H9z M10 9V6h4v3 M17 4h.01 M20 3h.01 M20 7h.01 M17 7h.01',
  garage: 'M3 21V9l9-6 9 6v12 M7 21v-8h10v8 M7 16h10',
  train: 'M6 3h12a2 2 0 0 1 2 2v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V5a2 2 0 0 1 2-2z M4 11h16 M8 15h.01 M16 15h.01 M8 18l-2 3 M16 18l2 3',
  boat: 'M3 15h18l-3 5H6z M6 15V9h12v6 M12 9V4',
  bus: 'M5 3h14a1 1 0 0 1 1 1v13H4V4a1 1 0 0 1 1-1z M4 10h16 M7 17v3 M17 17v3 M7 14h.01 M17 14h.01',
  car: 'M5 17H3v-5l2-5h14l2 5v5h-2 M3 12h18 M9 17a2 2 0 1 1-4 0a2 2 0 1 1 4 0z M19 17a2 2 0 1 1-4 0a2 2 0 1 1 4 0z M9 17h6',
  alert: 'M12 3l10 18H2z M12 10v4 M12 17h.01',
  eye: 'M2 12c3-5 6-7 10-7s7 2 10 7c-3 5-6 7-10 7s-7-2-10-7z M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0z',
  heli: 'M3 5h18 M12 5v4 M5 13a5 4 0 0 1 10 0v2H5z M15 13h6 M21 11v4 M7 19h8 M9 15v4 M13 15v4',
  bike: 'M9.5 16a3.5 3.5 0 1 1-7 0a3.5 3.5 0 1 1 7 0z M21.5 16a3.5 3.5 0 1 1-7 0a3.5 3.5 0 1 1 7 0z M6 16l4-7h5l3 7 M10 9l2 7 M14 6h2',
  truck: 'M2 6h12v10H2z M14 9h4l4 4v3h-8 M8 18a2 2 0 1 1-4 0a2 2 0 1 1 4 0z M19 18a2 2 0 1 1-4 0a2 2 0 1 1 4 0z',
  shield: 'M12 3l8 3v6c0 5-3 8-8 10-5-2-8-5-8-10V6z',
  pin: 'M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11z M14 10a2 2 0 1 1-4 0a2 2 0 1 1 4 0z',
};

const INK = '#0e0d22';
export function glyphSvg(cat, size = 20) {
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  return `<svg class="mp3-ico" viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="11.5" fill="${esc(cat.color)}"/>`
    + `<path d="${GLYPHS[cat.icon] || GLYPHS.pin}" transform="translate(5.6 5.6) scale(.533)" fill="none" stroke="${INK}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}

export function createPlaces(ctl, opts = {}) {
  const canvas = document.createElement('canvas');
  canvas.className = 'mp3-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  ctl.surface.append(canvas);
  const g = canvas.getContext('2d');
  let D = null, V = null, on = new Set(), done = new Map(), selected = null, drawn = [], dpr = 1, w = 0, h = 0;
  const sprites = new Map();
  function sprite(cat, size) {
    const key = cat.id + ':' + size + ':' + dpr;
    if (sprites.has(key)) return sprites.get(key);
    const n = Math.round(size * dpr), c = document.createElement('canvas'), x = c.getContext('2d'), r = n / 2;
    c.width = c.height = n;
    x.beginPath(); x.arc(r, r, r - dpr, 0, 2 * Math.PI);
    x.fillStyle = cat.color; x.fill();
    x.lineWidth = 1.5 * dpr; x.strokeStyle = INK; x.stroke();
    const s = n * 0.56 / 24;
    x.setTransform(s, 0, 0, s, r - 12 * s, r - 12 * s);
    x.lineWidth = 2.4; x.lineCap = 'round'; x.lineJoin = 'round'; x.strokeStyle = INK;
    x.stroke(new Path2D(GLYPHS[cat.icon] || GLYPHS.pin));
    sprites.set(key, c);
    return c;
  }
  const cats = () => (D ? D.cats : []);
  const ptsOf = cat => (cat.group === 'spawns' ? V?.pts[cat.id] : D?.pts[cat.id]);
  function size() {
    const r = ctl.surface.getBoundingClientRect(), d = Math.min(window.devicePixelRatio || 1, 2);
    if (Math.round(r.width) !== w || Math.round(r.height) !== h || d !== dpr) {
      w = Math.round(r.width); h = Math.round(r.height);
      if (d !== dpr) { dpr = d; sprites.clear(); }
      canvas.width = Math.max(1, Math.round(w * dpr)); canvas.height = Math.max(1, Math.round(h * dpr));
    }
  }
  function tick(x, y, r) {                               // a small green tick on a place the save has done
    g.beginPath(); g.arc(x, y, r, 0, 2 * Math.PI); g.fillStyle = '#2fbf7a'; g.fill();
    g.lineWidth = 1.2 * dpr; g.strokeStyle = INK; g.stroke();
    g.beginPath(); g.moveTo(x - r * 0.45, y); g.lineTo(x - r * 0.1, y + r * 0.4); g.lineTo(x + r * 0.5, y - r * 0.35);
    g.lineWidth = 1.6 * dpr; g.strokeStyle = INK; g.stroke();
  }
  function draw() {
    size();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, canvas.width, canvas.height);
    drawn = [];
    if (!D || !on.size || !w || !h || !ctl.project) return;
    const k = (ctl.where?.().span || 20000) / h;      // metres a pixel, roughly (the 3D views tilt)
    const mode = k > 9 ? 'dot' : k > 3.2 ? 'mid' : 'big', half = mode === 'big' ? 12 : 9, pad = 16;
    for (const cat of cats()) {
      if (!on.has(cat.id)) continue;
      const P = ptsOf(cat);
      if (!P) continue;
      const img = mode === 'dot' ? null : sprite(cat, half * 2), dn = done.get(cat.id);
      for (let i = 0, n = P.id.length; i < n; i++) {
        const [sx, sy] = ctl.project(P.p[3 * i], P.p[3 * i + 1]);
        if (!(sx > -pad && sy > -pad && sx < w + pad && sy < h + pad)) continue;
        const isDone = !!dn?.has(i);
        g.globalAlpha = isDone ? 0.45 : 1;
        if (mode === 'dot') {
          g.beginPath(); g.arc(sx * dpr, sy * dpr, 3.4 * dpr, 0, 2 * Math.PI);
          g.fillStyle = cat.color; g.fill(); g.lineWidth = dpr; g.strokeStyle = INK; g.stroke();
        } else {
          g.drawImage(img, Math.round((sx - half) * dpr), Math.round((sy - half) * dpr));
          if (isDone) { g.globalAlpha = 1; tick((sx + half * 0.7) * dpr, (sy + half * 0.7) * dpr, 5 * dpr); }
        }
        drawn.push(sx, sy, cat.id, i);
      }
    }
    g.globalAlpha = 1;
    if (selected && on.has(selected.c)) {
      const cat = cats().find(c => c.id === selected.c), P = cat && ptsOf(cat);
      if (P) {
        const [sx, sy] = ctl.project(P.p[3 * selected.i], P.p[3 * selected.i + 1]);
        if (Number.isFinite(sx)) {
          g.beginPath(); g.arc(sx * dpr, sy * dpr, 17 * dpr, 0, 2 * Math.PI);
          g.lineWidth = 3 * dpr; g.strokeStyle = '#ffffff'; g.stroke();
          g.lineWidth = 1.5 * dpr; g.strokeStyle = '#ff2e88'; g.stroke();
        }
      }
    }
  }
  // the nearest place drawn within reach of a click or tap, the last drawn first (it is on top)
  function tap(px, py, pointerType) {
    const r = pointerType === 'mouse' ? 14 : 22;
    let best = null, bd = r * r;
    for (let j = drawn.length - 4; j >= 0; j -= 4) {
      const dx = drawn[j] - px, dy = drawn[j + 1] - py, d = dx * dx + dy * dy;
      if (d < bd) { bd = d; best = {c: drawn[j + 2], i: drawn[j + 3]}; }
    }
    if (best) opts.onPick?.(best.c, best.i);
    return best;
  }
  const again = () => ctl.redraw ? ctl.redraw() : draw();
  return {
    setData(d, v) { D = d; V = v || V; again(); },
    setOn(set) { on = new Set(set); again(); },
    setDone(map) { done = map || new Map(); again(); },
    setSelected(s) { selected = s; again(); },
    draw, tap,
    dispose() { canvas.remove(); sprites.clear(); },
  };
}
