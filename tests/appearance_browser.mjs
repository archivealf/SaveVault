// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Display settings (theme and text size) in a real browser (headless Chromium, Playwright), for
// tests/test_appearance.py, which starts Save Garage's own server for the page and a plain one for the synthetic fixture
// (tests/fixtures/appearance_fixture.html), runs this, and checks what it prints: one JSON object of measurements.
//   node tests/appearance_browser.mjs <app url> <fixture url> [<folder for screenshots>]
// It only measures; the pass and fail limits are in the Python test. The Edit step is drawn from SYNTHETIC answers to
// the page's own API (STATE below: made-up values in the shape docs/API.md gives, no save, no account, no ID), so the
// editor's screens can be checked without a save.
import { createRequire } from 'node:module';
import { join } from 'node:path';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const [APP, FIXTURE, SHOTS] = process.argv.slice(2);
const THEMES = ['dark', 'light', 'system'];
const SIZES = ['100', '125', '150', '175', '200'];
const TKEY = 'save-garage-theme', SKEY = 'save-garage-text-size', CVKEY = 'save-garage-colour-vision', LKEY = 'save-garage-language';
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
async function newPage({ theme, size, cv, lang, width = 1280, height = 900, scheme = 'dark', synthetic = false, raw = null } = {}) {
  const ctx = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce', colorScheme: scheme });
  await ctx.addInitScript(([k, v]) => { for (let i = 0; i < k.length; i++) if (v[i] != null) localStorage.setItem(k[i], v[i]); },
    [[TKEY, SKEY, CVKEY, LKEY], raw || [theme, size, cv, lang]]);
  if (synthetic) await ctx.route('**/api/state', r => r.fulfill({ json: STATE }));
  const pg = await ctx.newPage();
  watch(pg);
  return { ctx, pg };
}
const settle = pg => pg.waitForTimeout(400);
async function open(pg, url = APP) { await pg.goto(url); await pg.waitForSelector('#ap-pill'); await pg.waitForTimeout(1500); }
const shot = async (pg, name, opts = {}) => { if (SHOTS) await pg.screenshot({ path: join(SHOTS, name + '.png'), ...opts }); };
const htmlState = pg => pg.evaluate(([T, S]) => ({ theme: document.documentElement.getAttribute('data-theme'), size: document.documentElement.getAttribute('data-text-size'),
  storedTheme: localStorage.getItem(T), storedSize: localStorage.getItem(S),
  scheme: document.querySelector('meta[name="color-scheme"]').content, themeColor: document.querySelector('meta[name="theme-color"]').content,
  bg: getComputedStyle(document.documentElement).backgroundColor, rootPx: parseFloat(getComputedStyle(document.documentElement).fontSize) }), [TKEY, SKEY]);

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

// ------------------------------------------------------------------ 1. a new browser profile: nothing changes
{
  const { ctx, pg } = await newPage();
  await open(pg);
  out.fresh = { ...(await htmlState(pg)), pillName: (await pg.textContent('#ap-pill')).trim(),
    api: await pg.evaluate(() => window.SGAppearance && { themes: window.SGAppearance.THEMES, sizes: window.SGAppearance.SIZES }) };
  // what it starts as when the system asks for light: still Dark, until System is chosen
  await ctx.close();
  const l = await newPage({ scheme: 'light' });
  await open(l.pg);
  out.freshOnLightSystem = await htmlState(l.pg);
  await l.ctx.close();
}

// ------------------------------------------------------------------ 2. Default draws the same pixels without the two files
async function pixelsSame(synthetic, width) {
  const grab = async block => {
    const { ctx, pg } = await newPage({ synthetic, width });
    if (block) await ctx.route('**/appearance.*', r => r.fulfill({ status: 200, contentType: r.request().url().includes('.css') ? 'text/css' : 'text/javascript', body: '' }));
    await open(pg);
    // the top bar's photos cross-fade on a timer: compare what is under it
    const top = await pg.evaluate(() => Math.ceil(document.getElementById('mast').getBoundingClientRect().bottom));
    const buf = await pg.screenshot({ clip: { x: 0, y: top, width, height: 900 - top } });
    await ctx.close();
    return buf.toString('base64');
  };
  return (await grab(false)) === (await grab(true));
}
out.defaultIdentical = { start: await pixelsSame(false, 1280), edit: await pixelsSame(true, 1280), editPhone: await pixelsSame(true, 390) };

// ------------------------------------------------------------------ 3. a chosen theme and size are there before the first frame
{
  const { ctx, pg } = await newPage({ theme: 'light', size: '150' });
  // what <html> carries at the moment <body> is parsed: the page can't have been drawn before that
  await ctx.addInitScript(() => {
    new MutationObserver((list, obs) => {
      if (!document.body) return;
      window.__atBody = { theme: document.documentElement.getAttribute('data-theme'), size: document.documentElement.getAttribute('data-text-size'),
        bg: getComputedStyle(document.documentElement).backgroundColor };
      obs.disconnect();
    }).observe(document, { childList: true, subtree: true });
  });
  await open(pg);
  out.noFlash = await pg.evaluate(() => window.__atBody);
  await ctx.close();
}

// ------------------------------------------------------------------ 4. keyboard and screen readers
{
  const { ctx, pg } = await newPage();
  await open(pg);
  const kb = {};
  for (let i = 0; i < 60 && !(await pg.evaluate(() => document.activeElement && document.activeElement.id === 'ap-pill')); i++) await pg.keyboard.press('Tab');
  kb.reachedPill = await pg.evaluate(() => document.activeElement.id === 'ap-pill');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('#ap-dialog[open]');
  kb.open = await pg.evaluate(() => {
    const d = document.getElementById('ap-dialog'), a = document.activeElement;
    return { modal: d.matches(':modal'), title: document.getElementById(d.getAttribute('aria-labelledby'))?.textContent,
      describedby: !!document.getElementById(d.getAttribute('aria-describedby')), focus: a.name + ':' + a.value,
      legends: [...d.querySelectorAll('fieldset > legend')].map(l => l.textContent),
      themes: [...d.querySelectorAll('input[name="ap-theme"]')].map(r => ({ value: r.value, label: r.labels[0]?.querySelector('.cv-opt-name')?.textContent,
        desc: !!document.getElementById(r.getAttribute('aria-describedby'))?.textContent })),
      sizes: [...d.querySelectorAll('input[name="ap-size"]')].map(r => ({ value: r.value, label: r.labels[0]?.textContent.trim() })),
      status: d.querySelector('[role="status"]')?.getAttribute('aria-live') };
  });
  await pg.keyboard.press('ArrowDown');                          // Dark -> Light, applied and kept at once
  kb.afterArrow = await htmlState(pg);
  await pg.waitForTimeout(100);
  kb.announced = await pg.evaluate(() => document.getElementById('ap-status').textContent);
  const where = () => pg.evaluate(() => { const a = document.activeElement; return a.type === 'radio' ? a.name + ':' + a.value : a.id; });
  const order = [];
  for (let i = 0; i < 5; i++) { await pg.keyboard.press('Tab'); order.push(await where()); }
  kb.tabOrder = order;
  await pg.keyboard.press('Shift+Tab'); kb.shiftTab = await where();
  await pg.keyboard.press('Shift+Tab'); kb.shiftTab2 = await where();
  // the size group: arrows choose
  await pg.focus('#ap-size-100');
  await pg.keyboard.press('ArrowRight'); await pg.keyboard.press('ArrowRight');
  kb.afterSizeArrows = await htmlState(pg);
  await pg.waitForTimeout(100);
  kb.sizeAnnounced = await pg.evaluate(() => document.getElementById('ap-status').textContent);
  await pg.keyboard.press('Escape');
  await pg.waitForTimeout(150);
  kb.afterEscape = await pg.evaluate(() => ({ open: !!document.getElementById('ap-dialog'), focus: document.activeElement.id }));
  await pg.keyboard.press('Space');
  await pg.waitForSelector('#ap-dialog[open]');
  await pg.focus('#ap-reset');
  await pg.keyboard.press('Enter');
  kb.afterReset = { ...(await htmlState(pg)), checked: await pg.evaluate(() => [document.querySelector('input[name="ap-theme"]:checked')?.value, document.querySelector('input[name="ap-size"]:checked')?.value]) };
  await pg.waitForTimeout(100);
  kb.resetAnnounced = await pg.evaluate(() => document.getElementById('ap-status').textContent);
  await pg.keyboard.press('Escape');
  out.keyboard = kb;
  await ctx.close();
}

// ------------------------------------------------------------------ 5. kept across restarts, other tabs, Reset
{
  const { ctx, pg } = await newPage();
  await open(pg);
  const p = {};
  for (const t of THEMES) for (const s of SIZES) {
    await openDisplay(pg);
    await pg.click(`label[for="ap-theme-${t}"]`); await pg.click(`label[for="ap-size-${s}"]`);
    await closeDisplay(pg);
    await pg.reload(); await pg.waitForSelector('#ap-pill');
    const st = await htmlState(pg);
    p[t + '/' + s] = { theme: st.theme, size: st.size, storedTheme: st.storedTheme, storedSize: st.storedSize, rootPx: st.rootPx, scheme: st.scheme };
  }
  out.persist = p;
  // a second tab of the same profile follows a change made in the first, without a reload
  const other = await ctx.newPage(); watch(other);
  await open(other);
  await pg.evaluate(() => { window.SGAppearance.chooseTheme('light'); window.SGAppearance.chooseSize('175'); });
  await other.waitForTimeout(300);
  out.otherTab = await htmlState(other);
  await pg.evaluate(() => window.SGAppearance.reset());
  await other.waitForTimeout(300);
  out.otherTabAfterReset = await htmlState(other);
  await ctx.close();
}

// ------------------------------------------------------------------ 6. values that aren't a choice, and no storage at all
{
  const bad = ['', 'LIGHT', 'Light', ' light', 'light ', 'night', 'null', 'undefined', '{"theme":"light"}', '1', 'dark\u0000', '<script>'];
  const badSizes = ['', '0', '50', '99', '101', '125%', '1.25', '300', '-200', 'NaN', 'large', '200 '];
  out.invalid = [];
  for (let i = 0; i < bad.length; i++) {
    const { ctx, pg } = await newPage({ raw: [bad[i], badSizes[i], null, null] });
    await open(pg);
    out.invalid.push({ theme: bad[i], size: badSizes[i], ...(await htmlState(pg)) });
    await ctx.close();
  }
  // a browser that refuses localStorage: the choice still applies for this page
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  await ctx.addInitScript(() => {
    const refuse = () => { throw new DOMException('denied', 'SecurityError'); };
    Object.defineProperty(window, 'localStorage', { get() { return { getItem: refuse, setItem: refuse, removeItem: refuse }; } });
  });
  const pg = await ctx.newPage(); watch(pg);
  await open(pg);
  out.noStorage = await pg.evaluate(() => { const c = window.SGAppearance.chooseTheme('light'); window.SGAppearance.chooseSize('200');
    return { shown: c.shown, theme: document.documentElement.getAttribute('data-theme'), size: document.documentElement.getAttribute('data-text-size') }; });
  await ctx.close();
}

// ------------------------------------------------------------------ 7. System: follows the system, also while open
{
  const { ctx, pg } = await newPage({ theme: 'system', scheme: 'light' });
  await open(pg);
  const s = { start: (await htmlState(pg)).theme };
  await openDisplay(pg);
  s.noteLight = await pg.evaluate(() => { const n = document.getElementById('ap-system'); return n.hidden ? null : n.textContent; });
  await pg.emulateMedia({ colorScheme: 'dark' }); await settle(pg);
  s.toDark = await htmlState(pg);
  s.noteDark = await pg.evaluate(() => document.getElementById('ap-system').textContent);
  await pg.emulateMedia({ colorScheme: 'light' }); await settle(pg);
  s.backToLight = (await htmlState(pg)).theme;
  // a theme chosen by name doesn't follow the system
  await pg.click('label[for="ap-theme-dark"]'); await settle(pg);
  s.chosenDark = (await htmlState(pg)).theme;
  s.noteHidden = await pg.evaluate(() => document.getElementById('ap-system').hidden);
  await pg.emulateMedia({ colorScheme: 'dark' }); await pg.click('label[for="ap-theme-light"]'); await settle(pg);
  s.chosenLightOnDarkSystem = (await htmlState(pg)).theme;
  await closeDisplay(pg);
  out.system = s;
  await ctx.close();
}

// ------------------------------------------------------------------ 8. every theme with every size, on a phone and a desktop
out.matrix = {};
for (const theme of THEMES) for (const size of SIZES) for (const width of [390, 1280]) {
  const { ctx, pg } = await newPage({ theme, size, width, scheme: 'light', synthetic: true });
  await open(pg);
  const st = await htmlState(pg);
  const m = { rootPx: st.rootPx, shown: st.theme || 'dark',
    body: await pg.evaluate(() => parseFloat(getComputedStyle(document.querySelector('.title-card p, main p') || document.body).fontSize)),
    button: await pg.evaluate(() => { const b = [...document.querySelectorAll('main .btn:not(.small)')].find(b => b.getBoundingClientRect().height > 0); return b ? b.getBoundingClientRect().height : null; }),
    edit: await check(pg) };
  if (SHOTS && (size === '100' || size === '200') && theme !== 'system') await shot(pg, `edit-${theme}-${size}-${width}`, { fullPage: true });
  await openDisplay(pg);
  m.dialog = await check(pg, '#ap-dialog');
  m.dialog.fits = await pg.evaluate(() => { const r = document.querySelector('#ap-dialog').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1; });
  m.dialog.scrolls = await pg.evaluate(() => { const d = document.querySelector('#ap-dialog'); return d.scrollHeight <= d.clientHeight + 1 || getComputedStyle(d).overflowY !== 'visible'; });
  m.dialog.closeReachable = await pg.evaluate(() => { const b = document.getElementById('ap-close'); b.scrollIntoView({ block: 'nearest' }); const r = b.getBoundingClientRect(); return r.bottom <= innerHeight + 1 && r.top >= 0; });
  if (SHOTS && size === '200' && theme !== 'system') await shot(pg, `dialog-${theme}-${size}-${width}`);
  await closeDisplay(pg);
  await pg.click('#help-pill'); await pg.waitForTimeout(700);
  m.help = await check(pg);
  out.matrix[`${theme}/${size}/${width}`] = m;
  await ctx.close();
}

// ------------------------------------------------------------------ 9. every language the page offers, right to left included
{
  const { ctx, pg } = await newPage();
  await open(pg);
  const langs = await pg.evaluate(() => window.SGI18N.LANGS.map(l => l[0]));
  await ctx.close();
  out.languages = {};
  for (const lang of langs) for (const width of [390, 1280]) {
    const { ctx, pg } = await newPage({ theme: 'light', size: '200', lang, width, synthetic: true });
    await open(pg);
    await pg.waitForFunction(l => document.documentElement.lang === l, lang);
    await openDisplay(pg);
    await pg.waitForTimeout(300);
    const l = await pg.evaluate(() => {
      const d = document.getElementById('ap-dialog');
      const left = window.SGI18N.untranslated().filter(t => { const w = document.createTreeWalker(d, NodeFilter.SHOW_TEXT); for (let n = w.nextNode(); n; n = w.nextNode()) if (n.data.replace(/\s+/g, ' ').trim() === t) return true; return false; });
      const radio = d.querySelector('#ap-theme-dark').getBoundingClientRect(), label = d.querySelector('label[for="ap-theme-dark"] .cv-opt-name').getBoundingClientRect();
      return { dir: document.documentElement.dir, title: d.querySelector('#ap-title').textContent, untranslated: left,
        radioAtStart: document.documentElement.dir === 'rtl' ? radio.left > label.left : radio.left < label.left };
    });
    out.languages[`${lang}/${width}`] = { ...l, ...(await check(pg, '#ap-dialog')) };
    if (SHOTS && (lang === 'ar' || lang === 'zh-TW' || lang === 'de')) await shot(pg, `dialog-${lang}-light-200-${width}`);
    await ctx.close();
  }
}

// ------------------------------------------------------------------ 10. with the colour-vision sets
{
  out.colourVision = {};
  for (const cv of ['protanopia', 'deuteranopia', 'tritanopia', 'high-contrast']) for (const theme of ['dark', 'light']) {
    const { ctx, pg } = await newPage({ theme, cv, synthetic: true });
    await open(pg);
    const tok = await pg.evaluate(() => {
      const r = getComputedStyle(document.documentElement), m = getComputedStyle(document.getElementById('mast'));
      const g = (s, k) => s.getPropertyValue(k).trim();
      return { cv: document.documentElement.getAttribute('data-cv'), theme: document.documentElement.getAttribute('data-theme'),
        page: ['--sg-ok', '--sg-wait', '--sg-bad', '--sg-sign-green-text', '--sg-sign-yellow-text', '--sg-sign-red-text', '--sg-focus', '--sg-bg', '--sg-text-1'].map(k => g(r, k)),
        mast: ['--sg-ok', '--sg-wait', '--sg-bad', '--sg-text-1'].map(k => g(m, k)) };
    });
    out.colourVision[`${cv}/${theme}`] = { ...tok, edit: await check(pg) };
    if (SHOTS && theme === 'light') await shot(pg, `edit-light-${cv}`);
    await ctx.close();
  }
}

// ------------------------------------------------------------------ 11. game colours keep theirs (synthetic fixture)
{
  out.fixture = {};
  const want = ['#game [data-game="#b01e2e"]', '#game [data-game="#1e7a3c"]', '#game [data-game="#f2c200"]', '#game [data-game="#f4f4f4"]',
    '#game [data-game="#101010"]', '#game-img', '#game-canvas'];
  for (const [theme, size] of [['dark', '100'], ['light', '100'], ['light', '200'], ['dark', '200']]) {
    const { ctx, pg } = await newPage({ theme, size });
    await pg.goto(FIXTURE); await pg.waitForTimeout(300);
    const buf = await pg.screenshot();
    const boxes = [];
    for (const s of want) { const b = await pg.locator(s).boundingBox(); boxes.push([Math.round(b.x + b.width / 2), Math.round(b.y + b.height / 2)]); }
    const scratch = await browser.newPage();
    const px = await scratch.evaluate(async ([b64, boxes]) => {
      const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
      const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
      const x = c.getContext('2d'); x.drawImage(img, 0, 0);
      return boxes.map(p => Array.from(x.getImageData(p[0], p[1], 1, 1).data.slice(0, 3)));
    }, [buf.toString('base64'), boxes]);
    await scratch.close();
    out.fixture[`${theme}/${size}`] = { px: Object.fromEntries(want.map((s, i) => [s, px[i]])),
      filters: await pg.evaluate(() => [getComputedStyle(document.documentElement).filter, getComputedStyle(document.body).filter,
        ...[...document.querySelectorAll('#game > *')].map(e => getComputedStyle(e).filter)]),
      transform: await pg.evaluate(() => [getComputedStyle(document.documentElement).transform, getComputedStyle(document.body).transform, getComputedStyle(document.body).zoom]),
      inline: await pg.evaluate(() => [...document.querySelectorAll('#game button')].map(b => getComputedStyle(b).backgroundColor)) };
    await ctx.close();
  }
}

// ------------------------------------------------------------------ 12. switching back and forth
{
  const { ctx, pg } = await newPage({ synthetic: true });
  await open(pg);
  out.switching = await pg.evaluate(() => {
    const times = [];
    const T = ['light', 'dark', 'system'], S = ['125', '200', '100', '175', '150'];
    for (let i = 0; i < 60; i++) {
      const t0 = performance.now();
      window.SGAppearance.chooseTheme(T[i % 3]); window.SGAppearance.chooseSize(S[i % 5]);
      void document.body.offsetHeight;   // the style and layout it causes
      times.push(performance.now() - t0);
    }
    times.sort((a, b) => a - b);
    return { p95: times[Math.floor(times.length * .95)], last: window.SGAppearance.current() };
  });
  const opened = [];
  for (let i = 0; i < 12; i++) { await pg.click('#ap-pill'); opened.push(await pg.locator('#ap-dialog[open]').count()); await pg.keyboard.press('Escape'); }
  await pg.waitForFunction(() => !document.querySelector('#ap-dialog'), null, { timeout: 3000 }).catch(() => {});   // the close event ends it
  out.dialogs = { opened, left: await pg.locator('#ap-dialog').count() };
  await ctx.close();
}

out.errors = errors;
await browser.close();
process.stdout.write(JSON.stringify(out));
