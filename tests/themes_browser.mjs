// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The colour themes (ui/themes.css and the Colour theme group of the Display dialog, ui/appearance.js) in a real browser
// (headless Chromium, Playwright), for tests/test_themes.py, which starts Save Garage's own server for the page and a
// plain one for the synthetic fixture (tests/fixtures/themes_fixture.html), runs this, and checks what it prints: one
// JSON object of measurements.
//   node tests/themes_browser.mjs <app url> <fixture url> [<folder for screenshots>]
// It only measures; the pass and fail limits are in the Python test. The Edit step is drawn from SYNTHETIC answers to
// the page's own API (STATE below, the same made-up values tests/appearance_browser.mjs uses: no save, no account, no
// ID). The contrast and layout measurements are tests/appearance_browser.mjs's own, so both files judge pages alike.
import { createRequire } from 'node:module';
import { join } from 'node:path';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const [APP, FIXTURE, SHOTS] = process.argv.slice(2);
const PALETTES = ['original', 'midnight', 'ocean', 'sunset', 'lavender', 'midnight-tropical', 'custom'];
const TKEY = 'save-garage-theme', SKEY = 'save-garage-text-size', CVKEY = 'save-garage-colour-vision', LKEY = 'save-garage-language';
const PKEY = 'save-garage-palette', CKEY = 'save-garage-custom-colours';
const out = {};

// SYNTHETIC: a made-up session with two made-up saves, so the Edit step draws. Not a save; nothing here is real.
const STATE = {
  console: {host: '192.0.2.10', name: 'PS5', hostId: '000000000000', firmware: '14230000', sameSubnet: true},
  paired: true, pairingStatus: 'paired', rememberPairing: true, network: {ok: true, proxy: false}, reuseSummary: null,
  hasSession: true, titleCopy: {title: 'PPSA00000', region: 'europe', several: false}, readyToUpload: false,
  selectionId: 'synthetic0000000000000000', draftSession: 'synthetic0000000000000001',
  snapshot: {date: '20261201-120000', sent: false, older: false}, backupReady: true,
  slots: [
    {file: 'sdimg_SAVEDATASARC0001', subtitle: 'Synthetic mission', size: 1300000, sizeLimit: null, savedAt: '2026-12-01T12:00:00Z',
      modified: false, editedAt: null, recovered: false, changes: [], applied: null,
      items: [{inv: 0, idx: 1, kind: 'bank', value: 85000, max: 500000, maxStacks: 9000000, spendable: 85000, stuck: 0, boxMax: 500000, stacks: 0,
        stackCap: 100, foreignBoxes: 0, extraLimit: 0, tier: 'gold', extraRows: 0}],
      ammo: [{inv: 0, idx: 3, type: 'rifle', label: 'Assault rifle ammo', value: 120, full: 300, max: 300}]},
    {file: 'sdimg_sce_sdmemory', subtitle: 'Synthetic autosave', size: 1200000, sizeLimit: 2080000, savedAt: '2026-11-30T09:00:00Z',
      modified: false, editedAt: null, recovered: false, changes: [], applied: null, items: [], ammo: []}],
  job: null, skipped: [], users: [{id: '00000000', name: 'Player'}], fileCount: 4, version: '0.0.0', canQuit: false, update: null,
  garlic: {signedIn: true, username: 'player', stored: true, devKey: false, refused: false, priority: false, accountCheck: null, inUse: false, here: true,
    signin: {status: 'idle', code: null, link: null, expiresIn: null, waitLeft: null, retryIn: null, error: null, http: null, detail: null}},
  garlicHealth: null, backupService: {available: false, on: true}, ownPs5: null, pool: {available: false, keys: false, crypt: false},
  queueWait: {on: true, minutes: 30, default: 30}, saveLine: {on: false, available: false, forced: false, needsQueueWait: false},
};

const browser = await chromium.launch(process.env.SG_CHROMIUM ? { executablePath: process.env.SG_CHROMIUM } : {});
const errors = [];
const watch = pg => {
  pg.on('pageerror', e => errors.push('pageerror: ' + e.message));
  // the app's own calls to the internet fail in a sandbox and in CI; only problems of this page's own code count
  pg.on('console', m => { if (m.type() === 'error' && !/Failed to load resource|ERR_|net::/.test(m.text())) errors.push('console: ' + m.text()); });
};
// a new browser profile with these choices kept, and optionally the synthetic Edit step
async function newPage({ theme, size, cv, lang, palette, custom, width = 1280, height = 900, synthetic = false, raw = null } = {}) {
  const ctx = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce', colorScheme: 'dark' });
  await ctx.addInitScript(([k, v]) => { for (let i = 0; i < k.length; i++) if (v[i] != null) localStorage.setItem(k[i], v[i]); },
    [[TKEY, SKEY, CVKEY, LKEY, PKEY, CKEY], raw || [theme, size, cv, lang, palette, custom]]);
  if (synthetic) await ctx.route('**/api/state', r => r.fulfill({ json: STATE }));
  const pg = await ctx.newPage();
  watch(pg);
  return { ctx, pg };
}
const settle = pg => pg.waitForTimeout(400);
async function open(pg, url = APP) { await pg.goto(url); await pg.waitForSelector('#ap-pill'); await pg.waitForTimeout(1500); }
const shot = async (pg, name, opts = {}) => { if (SHOTS) await pg.screenshot({ path: join(SHOTS, name + '.png'), ...opts }); };
const state = pg => pg.evaluate(([P, C]) => {
  const r = document.documentElement, cs = getComputedStyle(r);
  return { palette: r.getAttribute('data-palette'), theme: r.getAttribute('data-theme'), stored: localStorage.getItem(P), custom: localStorage.getItem(C),
    themeColor: document.querySelector('meta[name="theme-color"]').content, bg: cs.backgroundColor,
    customVars: [...r.style].filter(k => k.startsWith('--sg-custom-')).length };
}, [PKEY, CKEY]);
const tokens = (pg, names) => pg.evaluate(n => { const cs = getComputedStyle(document.documentElement); return n.map(k => cs.getPropertyValue(k).trim()); }, names);

// ------------------------------------------------------------------ in-page checks
// every visible text and the colour drawn behind it (the commonest pixel in its box that isn't the text's own colour);
// a box with no colour on 30% of it or more is over a picture or a gradient, and is counted apart as not measurable
async function contrast(pg, scope) {
  const boxes = await pg.evaluate(scope => {
    const out = [];
    const root = scope ? document.querySelector(scope) : document.body;
    const opac = el => { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) o *= +getComputedStyle(e).opacity; return o; };
    for (const el of root.querySelectorAll('*')) {
      if (el.closest('svg, script, style, .sprite, [aria-hidden="true"], .vh, option, canvas, :disabled')) continue;
      const own = [...el.childNodes].filter(n => n.nodeType === 3 && /[\p{L}\p{N}]/u.test(n.data));
      if (!own.length) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility !== 'visible') continue;
      const r = document.createRange(); r.selectNodeContents(own[0]);
      const b = r.getBoundingClientRect();
      if (b.width < 2 || b.height < 2 || b.right < 0 || b.bottom < 0 || b.left > innerWidth || b.top > innerHeight) continue;
      const o = opac(el);
      if (o < .05) continue;
      // visually hidden (a 1px clipped label, as on the icon-only pills), or scrolled out of a box that clips it
      let hidden = cs.clipPath !== 'none' || (cs.clip && cs.clip !== 'auto');
      for (let a = el; !hidden && a && a !== document.documentElement; a = a.parentElement) {
        const acs = getComputedStyle(a);
        if (acs.overflowX === 'visible' && acs.overflowY === 'visible') continue;
        const ar = a.getBoundingClientRect();
        if (b.left < ar.left - 1 || b.right > ar.right + 1 || b.top < ar.top - 1 || b.bottom > ar.bottom + 1) { hidden = true; break; }
      }
      if (hidden) continue;
      out.push({ text: own[0].data.trim().slice(0, 40), cls: String(el.className).slice(0, 40), color: cs.color.match(/[\d.]+/g).map(Number), o,
        size: parseFloat(cs.fontSize), weight: +cs.fontWeight || 400, x: b.x, y: b.y, w: b.width, h: b.height });
    }
    return out;
  }, scope);
  const buf = await pg.screenshot();
  const scratch = await browser.newPage();
  const res = await scratch.evaluate(async ([b64, boxes]) => {
    const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(img, 0, 0);
    const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    const lum = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
    return boxes.map(b => {
      const x0 = Math.max(0, Math.floor(b.x)), y0 = Math.max(0, Math.floor(b.y));
      const w = Math.min(c.width - x0, Math.ceil(b.w)), h = Math.min(c.height - y0, Math.ceil(b.h));
      if (w <= 0 || h <= 0) return null;
      const d = x.getImageData(x0, y0, w, h).data, count = new Map();
      let best = null, n = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (Math.abs(d[i] - b.color[0]) + Math.abs(d[i + 1] - b.color[1]) + Math.abs(d[i + 2] - b.color[2]) < 40) continue;
        const k = (d[i] >> 2) << 16 | (d[i + 1] >> 2) << 8 | (d[i + 2] >> 2), m = (count.get(k) || 0) + 1;
        count.set(k, m);
        if (m > n) { n = m; best = [d[i], d[i + 1], d[i + 2]]; }
      }
      if (!best) return null;
      const a = (b.color.length > 3 ? b.color[3] : 1) * b.o;
      const fg = [0, 1, 2].map(i => b.color[i] * a + best[i] * (1 - a));
      const L1 = lum(fg), L2 = lum(best);
      const large = b.size >= 24 || (b.size >= 18.66 && b.weight >= 700);
      return { text: b.text, cls: b.cls, ratio: +((Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05)).toFixed(2), need: large ? 3 : 4.5,
        share: +(n / (w * h)).toFixed(2), bg: best };
    }).filter(Boolean);
  }, [buf.toString('base64'), boxes]);
  await scratch.close();
  const measured = res.filter(r => r.share >= .3);
  return { texts: res.length, measured: measured.length, onArt: res.length - measured.length,
    min: measured.length ? Math.min(...measured.map(r => r.ratio)) : null,
    fails: measured.filter(r => r.ratio < r.need).map(r => `${r.ratio}<${r.need} "${r.text}" .${r.cls} on rgb(${r.bg})`) };
}
// sideways scrolling, text cut off by its own box, and controls on top of each other
async function layout(pg, scope) {
  return pg.evaluate(scope => {
    const root = scope ? document.querySelector(scope) : document.body;
    const vis = el => { const r = el.getBoundingClientRect(); return getComputedStyle(el).visibility === 'visible' && r.width > 0 && r.height > 0; };
    const clipped = [];
    for (const el of root.querySelectorAll('*')) {
      if (el.closest('svg, .sprite, .vh, canvas, select, [aria-hidden="true"], .mast-pill-label')) continue;   // names kept for screen readers only
      if (![...el.childNodes].some(n => n.nodeType === 3 && /\S/.test(n.data)) || !vis(el)) continue;
      const cs = getComputedStyle(el);
      if (!(/hidden|clip/.test(cs.overflowX) || /hidden|clip/.test(cs.overflowY))) continue;
      if (el.matches('.is-clamped')) continue;                     // shortened on purpose, with a button that shows the rest
      if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 2) clipped.push(el.className + ': ' + el.textContent.trim().slice(0, 30));
    }
    // words cut off by an ancestor that hides what goes past it (not one that scrolls: what is there can be scrolled to)
    const cut = [];
    for (const el of root.querySelectorAll('*')) {
      if (el.closest('svg, .sprite, .vh, canvas, select, [aria-hidden="true"], .mast-pill-label, .is-clamped, .mast-art')) continue;
      if (![...el.childNodes].some(n => n.nodeType === 3 && /\S/.test(n.data)) || !vis(el)) continue;
      const r = el.getBoundingClientRect();
      for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
        const acs = getComputedStyle(a);
        if (/auto|scroll/.test(acs.overflowX + acs.overflowY)) break;
        if (!/hidden|clip/.test(acs.overflowX)) continue;
        const ar = a.getBoundingClientRect();
        if (r.right > ar.right + 2 || r.left < ar.left - 2) { cut.push(String(el.className).slice(0, 30) + ': ' + el.textContent.trim().slice(0, 30)); }
        break;
      }
    }
    const ctl = [...root.querySelectorAll('button, a[href], input:not([type="radio"]):not([type="checkbox"]), select, label.cv-opt, label.ap-size')]
      .filter(el => vis(el) && !el.closest('[aria-hidden="true"], .vh, details:not([open]) > :not(summary)'));
    const rs = ctl.map(el => el.getBoundingClientRect()), overlaps = [];
    const name = el => el.id || el.textContent.trim().replace(/\s+/g, ' ').slice(0, 24);
    for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) {
      if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i])) continue;
      const a = rs[i], b = rs[j];
      if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2) overlaps.push(name(ctl[i]) + ' / ' + name(ctl[j]));
    }
    const de = document.documentElement;
    return { sideScroll: de.scrollWidth > de.clientWidth + 1, clipped: clipped.concat(cut), overlaps };
  }, scope);
}
async function check(pg, scope) { return { ...(await layout(pg, scope)), contrast: await contrast(pg, scope) }; }
async function openDisplay(pg) { await pg.click('#ap-pill'); await pg.waitForSelector('#ap-dialog[open]'); await settle(pg); }
async function closeDisplay(pg) { await pg.keyboard.press('Escape'); await pg.waitForTimeout(200); }

// ------------------------------------------------------------------ 1. a new browser profile: Original, nothing set
{
  const { ctx, pg } = await newPage();
  await open(pg);
  const s = await state(pg);
  out.fresh = { palette: s.palette, stored: s.stored, themeColor: s.themeColor, customVars: s.customVars,
    api: await pg.evaluate(() => window.SGAppearance && window.SGAppearance.PALETTES) };
  await ctx.close();
}

// ------------------------------------------------------------------ 2. Original draws the same pixels without ui/themes.css
async function pixelsSame(width) {
  const grab = async block => {
    const { ctx, pg } = await newPage({ width, synthetic: true });
    if (block) await ctx.route('**/themes.css', r => r.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await open(pg);
    const top = await pg.evaluate(() => Math.ceil(document.getElementById('mast').getBoundingClientRect().bottom));   // the top bar's photos cross-fade
    const buf = await pg.screenshot({ clip: { x: 0, y: top, width, height: 900 - top } });
    await ctx.close();
    return buf.toString('base64');
  };
  return (await grab(false)) === (await grab(true));
}
out.defaultIdentical = { start: await pixelsSame(1280), phone: await pixelsSame(390) };

// ------------------------------------------------------------------ 3. a chosen palette is there before the first frame
{
  const { ctx, pg } = await newPage({ palette: 'ocean' });
  await ctx.addInitScript(() => {
    new MutationObserver((list, obs) => {
      if (!document.body) return;
      window.__atBody = { palette: document.documentElement.getAttribute('data-palette'), bg: getComputedStyle(document.documentElement).backgroundColor };
      obs.disconnect();
    }).observe(document, { childList: true, subtree: true });
  });
  await open(pg);
  out.noFlash = await pg.evaluate(() => window.__atBody);
  await ctx.close();
}

// ------------------------------------------------------------------ 4. each palette: the Edit step and the dialog
out.palettes = {};
for (const palette of PALETTES) {
  const { ctx, pg } = await newPage({ palette: palette === 'original' ? null : palette, synthetic: true });
  await open(pg);
  const s = await state(pg);
  const p = { palette: s.palette, themeColor: s.themeColor,
    tokens: await tokens(pg, ['--sg-bg', '--sg-surface-1', '--sg-text-accent', '--sg-vice-magenta', '--sg-text-on-accent']),
    pattern: await pg.evaluate(() => getComputedStyle(document.documentElement).backgroundImage !== 'none'),
    page: await check(pg) };
  await shot(pg, `theme-${palette}-edit`, { fullPage: true });
  await openDisplay(pg);
  await pg.locator('#ap-palette-' + palette).scrollIntoViewIfNeeded();
  p.dialog = await check(pg, '#ap-dialog');
  p.dialogFits = await pg.evaluate(() => { const r = document.querySelector('#ap-dialog').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1; });
  await shot(pg, `theme-${palette}-dialog`);
  out.palettes[palette] = p;
  await ctx.close();
}

// ------------------------------------------------------------------ 5. the synthetic fixture: words on every surface, with the colour-vision sets
out.fixture = {};
out.fixtureGame = {};
const GAME = ['#game [data-game="#b01e2e"]', '#game [data-game="#1e7a3c"]', '#game [data-game="#f2c200"]', '#game [data-game="#f4f4f4"]',
  '#game [data-game="#101010"]', '#game-img', '#game-canvas'];
for (const palette of PALETTES) for (const cv of [null, 'protanopia', 'deuteranopia', 'tritanopia', 'high-contrast']) {
  const { ctx, pg } = await newPage({ palette: palette === 'original' ? null : palette, cv });
  await pg.goto(FIXTURE); await pg.waitForTimeout(300);
  const c = await contrast(pg);
  out.fixture[`${palette}/${cv || 'none'}`] = { texts: c.measured, fails: c.fails };
  if (!cv) {
    await shot(pg, `fixture-${palette}`);
    const buf = await pg.screenshot();
    const boxes = [];
    for (const s of GAME) { const b = await pg.locator(s).boundingBox(); boxes.push([Math.round(b.x + b.width / 2), Math.round(b.y + b.height / 2)]); }
    const scratch = await browser.newPage();
    const px = await scratch.evaluate(async ([b64, boxes]) => {
      const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
      const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
      const x = c.getContext('2d'); x.drawImage(img, 0, 0);
      return boxes.map(p => Array.from(x.getImageData(p[0], p[1], 1, 1).data.slice(0, 3)));
    }, [buf.toString('base64'), boxes]);
    await scratch.close();
    out.fixtureGame[palette] = { px: Object.fromEntries(GAME.map((s, i) => [s, px[i]])),
      filters: await pg.evaluate(() => [getComputedStyle(document.documentElement).filter, getComputedStyle(document.body).filter,
        ...[...document.querySelectorAll('#game > *')].map(e => getComputedStyle(e).filter)]) };
  }
  await ctx.close();
}

// ------------------------------------------------------------------ 6. kept across restarts; values that aren't a choice
{
  const { ctx, pg } = await newPage();
  await open(pg);
  out.persist = {};
  for (const palette of PALETTES) {
    await openDisplay(pg);
    await pg.click(`label[for="ap-palette-${palette}"]`);
    await closeDisplay(pg);
    await pg.reload(); await pg.waitForSelector('#ap-pill');
    const s = await state(pg);
    out.persist[palette] = { palette: s.palette, stored: s.stored };
  }
  await ctx.close();
  out.invalid = [];
  for (const raw of ['', 'Ocean', 'OCEAN', ' ocean', 'ocean ', 'none', 'null', '{"palette":"ocean"}', '<script>', 'midnight_tropical', 'custom\u0000']) {
    const { ctx, pg } = await newPage({ palette: raw });
    await open(pg);
    const s = await state(pg);
    out.invalid.push({ raw, palette: s.palette, stored: s.stored });
    await ctx.close();
  }
}

// ------------------------------------------------------------------ 7. Light, High contrast and a colour-vision set
{
  let { ctx, pg } = await newPage({ theme: 'light', palette: 'ocean' });
  await open(pg);
  await openDisplay(pg);
  let s = await state(pg);
  out.light = { theme: s.theme, palette: s.palette, bg: s.bg, themeColor: s.themeColor,
    note: await pg.evaluate(() => { const n = document.getElementById('ap-palette-note'); return n.hidden ? null : n.textContent; }) };
  await shot(pg, 'theme-ocean-on-light-dialog');
  await ctx.close();
  ({ ctx, pg } = await newPage({ cv: 'high-contrast', palette: 'ocean' }));
  await open(pg);
  await openDisplay(pg);
  s = await state(pg);
  out.highContrast = { bg: s.bg, focus: (await tokens(pg, ['--sg-focus']))[0],
    note: await pg.evaluate(() => { const n = document.getElementById('ap-palette-note'); return n.hidden ? null : n.textContent; }) };
  await ctx.close();
  ({ ctx, pg } = await newPage({ cv: 'protanopia', palette: 'ocean', synthetic: true }));
  await open(pg);
  s = await state(pg);
  const [focus, signGreen] = await tokens(pg, ['--sg-focus', '--sg-sign-green']);
  out.protanopia = { bg: s.bg, focus, signGreen };
  await shot(pg, 'theme-ocean-protanopia-edit');
  await ctx.close();
}

// ------------------------------------------------------------------ 8. Custom: the colours follow the pickers, live, and are kept
{
  const { ctx, pg } = await newPage({ synthetic: true });
  await open(pg);
  await openDisplay(pg);
  await pg.click('label[for="ap-palette-custom"]');
  const c = { shown: await pg.evaluate(() => !document.getElementById('ap-custom').hidden) };
  await pg.fill('#ap-custom-bg', '#123456');
  await pg.fill('#ap-custom-accent', '#33cc99');
  await pg.waitForTimeout(100);
  c.live = { bg: (await state(pg)).bg, accent: (await tokens(pg, ['--sg-vice-magenta']))[0] };
  c.stored = (await state(pg)).custom;
  c.preview = await pg.evaluate(() => getComputedStyle(document.querySelector('[data-palette-preview="custom"]')).getPropertyValue('--sg-night-900').trim());
  await closeDisplay(pg);
  await pg.reload(); await pg.waitForSelector('#ap-pill'); await pg.waitForTimeout(800);
  await openDisplay(pg);
  c.afterReload = { bg: (await state(pg)).bg, field: await pg.inputValue('#ap-custom-bg') };
  await pg.fill('#ap-custom-surface', '#ffffff');
  await pg.waitForTimeout(100);
  c.adjustedNote = await pg.evaluate(() => { const n = document.getElementById('ap-palette-note'); return n.hidden ? null : n.textContent; });
  await pg.locator('#ap-custom').scrollIntoViewIfNeeded();
  c.check = await check(pg, '#ap-dialog');
  await shot(pg, 'theme-custom-dialog');
  await closeDisplay(pg);
  await shot(pg, 'theme-custom-edit', { fullPage: true });
  out.custom = c;
  await ctx.close();
}

// ------------------------------------------------------------------ 9. keyboard and screen readers
{
  const { ctx, pg } = await newPage();
  await open(pg);
  await openDisplay(pg);
  const k = await pg.evaluate(() => {
    const f = document.querySelector('.ap-palettes');
    return { group: f.querySelector('legend').textContent,
      options: [...f.querySelectorAll('input[name="ap-palette"]')].map(r => ({ value: r.value,
        desc: !!document.getElementById(r.getAttribute('aria-describedby'))?.textContent })) };
  });
  await pg.focus('#ap-palette-original');
  await pg.keyboard.press('ArrowDown');
  k.afterArrow = (await state(pg)).palette;
  await pg.waitForTimeout(100);
  k.announced = await pg.evaluate(() => document.getElementById('ap-status').textContent);
  const where = () => pg.evaluate(() => { const a = document.activeElement; return a.type === 'radio' ? a.name + ':' + a.value : a.id; });
  await pg.click('label[for="ap-palette-custom"]');
  await pg.focus('#ap-palette-custom');
  k.customTabs = [await where()];
  for (let i = 0; i < 4; i++) { await pg.keyboard.press('Tab'); k.customTabs.push(await where()); }
  k.fieldNames = await pg.evaluate(() => [...document.querySelectorAll('input[name="ap-custom"]')].map(i => i.labels[0].textContent.trim()));
  await pg.focus('#ap-reset');
  await pg.keyboard.press('Enter');
  const s = await state(pg);
  k.afterReset = { palette: s.palette, stored: s.stored, custom: s.custom,
    checked: await pg.evaluate(() => document.querySelector('input[name="ap-palette"]:checked')?.value),
    customHidden: await pg.evaluate(() => document.getElementById('ap-custom').hidden) };
  out.keyboard = k;
  await ctx.close();
}

// ------------------------------------------------------------------ 10. another tab of the same profile follows
{
  const { ctx, pg } = await newPage();
  await open(pg);
  const other = await ctx.newPage(); watch(other);
  await open(other);
  await pg.evaluate(() => window.SGAppearance.choosePalette('lavender'));
  await other.waitForTimeout(300);
  const s = await state(other);
  out.otherTab = { palette: s.palette, bg: s.bg };
  await ctx.close();
}

// ------------------------------------------------------------------ 11. every language the page offers, at 200%, Custom open
{
  const { ctx, pg } = await newPage();
  await open(pg);
  const langs = await pg.evaluate(() => window.SGI18N.LANGS.map(l => l[0]));
  await ctx.close();
  out.languages = {};
  for (const lang of langs) for (const width of [390, 1280]) {
    const { ctx, pg } = await newPage({ size: '200', lang, width, palette: 'custom', custom: '{"bg":"#ffffff","surface":"#ffffff","accent":"#000000"}', synthetic: true });
    await open(pg);
    await pg.waitForFunction(l => document.documentElement.lang === l, lang);
    await openDisplay(pg);
    await pg.waitForTimeout(300);
    await pg.locator('#ap-custom').scrollIntoViewIfNeeded();
    const l = await pg.evaluate(() => {
      const d = document.getElementById('ap-dialog');
      const left = window.SGI18N.untranslated().filter(t => { const w = document.createTreeWalker(d, NodeFilter.SHOW_TEXT); for (let n = w.nextNode(); n; n = w.nextNode()) if (n.data.replace(/\s+/g, ' ').trim() === t) return true; return false; });
      return { legend: d.querySelector('.ap-palettes > legend').textContent, untranslated: left };
    });
    out.languages[`${lang}/${width}`] = { ...l, ...(await check(pg, '#ap-dialog')) };
    if (SHOTS && (lang === 'ar' || lang === 'ja' || lang === 'de')) await shot(pg, `theme-dialog-${lang}-200-${width}`);
    await ctx.close();
  }
}

// ------------------------------------------------------------------ 12. switching back and forth
{
  const { ctx, pg } = await newPage({ synthetic: true });
  await open(pg);
  out.switching = await pg.evaluate(P => {
    const times = [];
    for (let i = 0; i < 70; i++) {
      const t0 = performance.now();
      if (i % 7 === 6) window.SGAppearance.chooseCustom({ accent: i % 2 ? '#33cc99' : '#ff8800' }); else window.SGAppearance.choosePalette(P[i % 7]);
      void document.body.offsetHeight;
      times.push(performance.now() - t0);
    }
    times.sort((a, b) => a - b);
    return { p95: times[Math.floor(times.length * .95)] };
  }, PALETTES);
  await ctx.close();
}

out.errors = errors;
await browser.close();
process.stdout.write(JSON.stringify(out));
