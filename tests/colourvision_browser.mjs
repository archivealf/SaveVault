// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The colour-vision sets in a real browser (headless Chromium, Playwright), for tests/test_colourvision.py, which
// starts Save Garage's own server for the page and a plain one for the synthetic fixture
// (tests/fixtures/colourvision_fixture.html), runs this, and checks what it prints: one JSON object of measurements.
//   node tests/colourvision_browser.mjs <app url> <fixture url> [<folder for screenshots>]
// It only measures; the pass and fail limits are in the Python test.
import { createRequire } from 'node:module';
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const [APP, FIXTURE, SHOTS] = process.argv.slice(2);
const SETS = ['default', 'protanopia', 'deuteranopia', 'tritanopia', 'high-contrast'];
const KEY = 'save-garage-colour-vision';
const out = {};

// Machado, Oliveira and Fernandes (2009) at full severity, as SVG colour matrices: the browser applies them in linear
// RGB (color-interpolation-filters' default), as the model asks. Test-only: the product never filters the page.
const MACHADO = {
  protanopia: '0.152286 1.052583 -0.204868 0 0  0.114503 0.786281 0.099216 0 0  -0.003882 -0.048116 1.051998 0 0  0 0 0 1 0',
  deuteranopia: '0.367322 0.860646 -0.227968 0 0  0.280085 0.672501 0.047413 0 0  -0.011820 0.042940 0.968881 0 0  0 0 0 1 0',
  tritanopia: '1.255528 -0.076749 -0.178779 0 0  -0.078411 0.930809 0.147602 0 0  0.004733 0.691367 0.303900 0 0  0 0 0 1 0',
};

const browser = await chromium.launch(process.env.SG_CHROMIUM ? { executablePath: process.env.SG_CHROMIUM } : {});
const errors = [];
const watch = pg => {
  pg.on('pageerror', e => errors.push('pageerror: ' + e.message));
  // the app's own calls to the internet fail in a sandbox and in CI; only problems of this page's own code count
  pg.on('console', m => { if (m.type() === 'error' && !/Failed to load resource|ERR_|net::/.test(m.text())) errors.push('console: ' + m.text()); });
};
async function newPage(opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce', ...opts });
  const pg = await ctx.newPage();
  watch(pg);
  return { ctx, pg };
}
// the colour of the middle pixel of each element (by selector), from a real screenshot
async function pixels(pg, selectors) {
  const buf = await pg.screenshot();
  const boxes = [];
  for (const s of selectors) {
    const b = await pg.locator(s).first().boundingBox();
    boxes.push(b ? [Math.round(b.x + b.width / 2), Math.round(b.y + b.height / 2)] : null);
  }
  const scratch = await browser.newPage();
  const got = await scratch.evaluate(async ([b64, boxes]) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const x = c.getContext('2d');
    x.drawImage(img, 0, 0);
    return boxes.map(p => p ? Array.from(x.getImageData(p[0], p[1], 1, 1).data.slice(0, 3)) : null);
  }, [buf.toString('base64'), boxes]);
  await scratch.close();
  return Object.fromEntries(selectors.map((s, i) => [s, got[i]]));
}
const shot = async (pg, name, opts = {}) => { if (SHOTS) await pg.screenshot({ path: join(SHOTS, name + '.png'), ...opts }); };

// ------------------------------------------------------------------ 1. the real page, a new browser profile
{
  const { ctx, pg } = await newPage();
  await pg.goto(APP);
  await pg.waitForSelector('#cv-pill');
  out.fresh = await pg.evaluate(KEY => ({
    attr: document.documentElement.getAttribute('data-cv'),
    stored: localStorage.getItem(KEY),
    ok: getComputedStyle(document.documentElement).getPropertyValue('--sg-ok').trim(),
    pillName: document.getElementById('cv-pill').textContent.trim(),
    pillHaspopup: document.getElementById('cv-pill').getAttribute('aria-haspopup'),
    rootFilter: getComputedStyle(document.documentElement).filter,
    bodyFilter: getComputedStyle(document.body).filter,
    api: typeof window.SGColourVision === 'object' && window.SGColourVision.SETS,
  }), KEY);
  await shot(pg, 'app-default');

  // ---------------------------------------------------------------- 2. keyboard only
  const kb = {};
  for (let i = 0; i < 60 && !(await pg.evaluate(() => document.activeElement && document.activeElement.id === 'cv-pill')); i++) await pg.keyboard.press('Tab');
  kb.reachedPill = await pg.evaluate(() => document.activeElement.id === 'cv-pill');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('#cv-dialog[open]');
  kb.open = await pg.evaluate(() => {
    const d = document.getElementById('cv-dialog'), a = document.activeElement;
    const radios = [...d.querySelectorAll('input[name="cv-set"]')];
    return {
      modal: d.matches(':modal'),
      labelledby: d.getAttribute('aria-labelledby'), title: document.getElementById(d.getAttribute('aria-labelledby'))?.textContent,
      describedby: !!document.getElementById(d.getAttribute('aria-describedby')),
      focus: a.name === 'cv-set' ? a.value : a.id,
      legend: d.querySelector('fieldset > legend')?.textContent,
      radios: radios.map(r => ({ value: r.value, label: r.labels[0]?.querySelector('.cv-opt-name')?.textContent, desc: !!document.getElementById(r.getAttribute('aria-describedby'))?.textContent })),
      status: d.querySelector('[role="status"]')?.getAttribute('aria-live'),
    };
  });
  await shot(pg, 'app-dialog-default');
  await pg.keyboard.press('ArrowDown');                     // Default -> Protanopia, applied at once
  kb.afterArrow = await pg.evaluate(KEY => [document.documentElement.getAttribute('data-cv'), localStorage.getItem(KEY)], KEY);
  await pg.waitForTimeout(100);
  kb.announced = await pg.evaluate(() => document.getElementById('cv-status').textContent);
  await shot(pg, 'app-dialog-protanopia');
  const order = [];
  for (let i = 0; i < 4; i++) {                             // Tab goes round the dialog: the checked radio, Reset, Close
    await pg.keyboard.press('Tab');
    order.push(await pg.evaluate(() => { const a = document.activeElement; return a.name === 'cv-set' ? 'radio:' + a.value : a.id; }));
  }
  kb.tabOrder = order;
  await pg.keyboard.press('Shift+Tab');
  kb.shiftTab = await pg.evaluate(() => document.activeElement.id);
  await pg.keyboard.press('Escape');
  await pg.waitForTimeout(100);
  kb.afterEscape = await pg.evaluate(() => ({ open: !!document.getElementById('cv-dialog'), focus: document.activeElement.id }));
  await pg.keyboard.press('Space');                         // open again with Space, Reset with the keyboard
  await pg.waitForSelector('#cv-dialog[open]');
  await pg.focus('#cv-reset');
  await pg.keyboard.press('Enter');
  kb.afterReset = await pg.evaluate(KEY => ({ attr: document.documentElement.getAttribute('data-cv'), stored: localStorage.getItem(KEY),
    checked: document.querySelector('input[name="cv-set"]:checked')?.value }), KEY);
  await pg.keyboard.press('Escape');
  out.keyboard = kb;

  // ---------------------------------------------------------------- 3. every set from the dialog, and persistence
  const sets = {};
  for (const s of SETS) {
    await pg.click('#cv-pill');
    await pg.waitForSelector('#cv-dialog[open]');
    await pg.click(`label[for="cv-opt-${s}"]`);
    await pg.click('#cv-close');
    sets[s] = await pg.evaluate(KEY => {
      const cs = getComputedStyle(document.documentElement);
      return { attr: document.documentElement.getAttribute('data-cv'), stored: localStorage.getItem(KEY),
        ok: cs.getPropertyValue('--sg-ok').trim(), wait: cs.getPropertyValue('--sg-wait').trim(), bad: cs.getPropertyValue('--sg-bad').trim(),
        pillSet: document.getElementById('cv-pill').getAttribute('data-cv-set') };
    }, KEY);
    await pg.reload();                                       // kept across a restart: there before the page is drawn
    await pg.waitForSelector('#cv-pill');
    sets[s].afterReload = await pg.evaluate(() => document.documentElement.getAttribute('data-cv'));
    await shot(pg, 'app-' + s);
  }
  out.sets = sets;
  // a new tab of the same browser
  const pg2 = await ctx.newPage();
  await pg2.goto(APP);
  out.newTab = await pg2.evaluate(() => document.documentElement.getAttribute('data-cv'));
  // a change in one tab reaches the other
  await pg2.evaluate(() => window.SGColourVision.choose('tritanopia'));
  await pg.waitForTimeout(200);
  out.otherTab = await pg.evaluate(() => document.documentElement.getAttribute('data-cv'));
  await pg2.close();

  // ---------------------------------------------------------------- 4. switching many times
  const order2 = [];
  let seed = 7;
  for (let i = 0; i < 200; i++) { seed = (seed * 1103515245 + 12345) % 2147483648; order2.push(SETS[seed % SETS.length]); }
  out.switching = await pg.evaluate(order => {
    const times = [];
    for (const s of order) {
      const t = performance.now();
      window.SGColourVision.choose(s);
      void document.body.offsetHeight;                     // the style and layout the switch causes
      getComputedStyle(document.querySelector('.dot') || document.body).backgroundColor;
      times.push(performance.now() - t);
    }
    times.sort((a, b) => a - b);
    return { last: document.documentElement.getAttribute('data-cv'), want: order[order.length - 1],
      median: times[times.length >> 1], p95: times[Math.floor(times.length * .95)], max: times[times.length - 1],
      attrs: document.documentElement.getAttributeNames().filter(a => a === 'data-cv').length };
  }, order2);
  // open and close the dialog many times: never two, and nothing left behind
  // (no pause between them: a click right after Escape, before the dialog's close event, still opens it)
  const opened = [];
  for (let i = 0; i < 15; i++) {
    await pg.click('#cv-pill');
    opened.push(await pg.evaluate(() => document.querySelectorAll('dialog.cv-dlg[open]').length));
    await pg.keyboard.press('ArrowDown'); await pg.keyboard.press('Escape');
  }
  await pg.waitForTimeout(100);
  out.dialogs = { opened, left: await pg.evaluate(() => document.querySelectorAll('#cv-dialog, dialog.cv-dlg').length) };
  await ctx.close();
}

// ------------------------------------------------------------------ 5. kept values that aren't a set
{
  const cases = ['purple', '', 'High-Contrast', 'DEFAULT', '{"set":"protanopia"}', 'protanopia ', 'x'.repeat(5000), 'null', 'undefined'];
  out.invalid = [];
  for (const v of cases) {
    const { ctx, pg } = await newPage();
    await pg.addInitScript(([KEY, v]) => { if (!sessionStorage.getItem('seeded')) { localStorage.setItem(KEY, v); sessionStorage.setItem('seeded', '1'); } }, [KEY, v]);
    await pg.goto(APP);
    await pg.waitForSelector('#cv-pill');
    out.invalid.push(await pg.evaluate(([KEY, v]) => ({ value: v.slice(0, 40), attr: document.documentElement.getAttribute('data-cv'), stored: localStorage.getItem(KEY) }), [KEY, v]));
    await ctx.close();
  }
  // a browser that keeps nothing (storage throws): the page works, the choice lasts for this page
  const { ctx, pg } = await newPage();
  await pg.addInitScript(() => {
    const no = () => { throw new DOMException('denied', 'SecurityError'); };
    Object.defineProperty(window, 'localStorage', { get: no, configurable: true });
  });
  await pg.goto(APP);
  await pg.waitForSelector('#cv-pill');
  out.noStorage = await pg.evaluate(() => { const r = window.SGColourVision.choose('deuteranopia'); return { set: r.set, attr: document.documentElement.getAttribute('data-cv') }; });
  await ctx.close();
}

// ------------------------------------------------------------------ 6. the system asks for more contrast
{
  const { ctx, pg } = await newPage({ contrast: 'more' });
  await pg.goto(APP);
  await pg.waitForSelector('#cv-pill');
  out.system = { none: await pg.evaluate(() => document.documentElement.getAttribute('data-cv')) };
  await pg.click('#cv-pill');
  out.system.note = await pg.evaluate(() => !document.getElementById('cv-system').hidden);
  await shot(pg, 'app-system-contrast');
  await pg.click('label[for="cv-opt-default"]');
  out.system.chosenDefault = await pg.evaluate(() => [document.documentElement.getAttribute('data-cv'), !document.getElementById('cv-system').hidden]);
  await pg.click('#cv-reset');
  out.system.afterReset = await pg.evaluate(() => document.documentElement.getAttribute('data-cv'));
  await ctx.close();
}

// ------------------------------------------------------------------ 7. widths: a phone, a tablet, a desktop
{
  out.layout = {};
  for (const [w, h] of [[320, 640], [360, 740], [390, 844], [768, 1024], [1280, 800], [1920, 1080]]) {
    const { ctx, pg } = await newPage({ viewport: { width: w, height: h } });
    await pg.goto(APP);
    await pg.waitForSelector('#cv-pill');
    const mast = await pg.evaluate(() => {
      const g = s => document.querySelector(s).getBoundingClientRect();
      const C = g('#cv-pill');
      const hit = ['.brand img', '#help-pill', '#support-pill', '#find-pill', '.lang'].filter(s => { const r = g(s); return r.width && !(r.right <= C.left || C.right <= r.left || r.bottom <= C.top || C.bottom <= r.top); });
      return { visible: C.width > 0 && C.height > 0, inView: C.left >= 0 && C.right <= innerWidth, overlaps: hit, size: [Math.round(C.width), Math.round(C.height)] };
    });
    await pg.click('#cv-pill');
    await pg.waitForSelector('#cv-dialog[open]');
    const dlg = await pg.evaluate(() => {
      const d = document.getElementById('cv-dialog'), r = d.getBoundingClientRect();
      const close = document.getElementById('cv-close'); close.scrollIntoView({ block: 'nearest' });
      const c = close.getBoundingClientRect();
      return { fits: r.left >= 0 && r.right <= innerWidth + .5 && r.top >= 0 && r.bottom <= innerHeight + .5,
        noSideScroll: d.scrollWidth <= d.clientWidth + 1, closeReachable: c.bottom <= innerHeight + .5 && c.top >= 0,
        pageSideScroll: document.documentElement.scrollWidth > innerWidth + 1 };
    });
    await shot(pg, `app-dialog-${w}`);
    out.layout[w] = { mast, dlg };
    await ctx.close();
  }
}

// ------------------------------------------------------------------ 8. the synthetic fixture: indicators, game colours, simulation
{
  const fx = {};
  // default appearance: the page with colour-vision.css and .js and the page without them draw the same pixels
  {
    const a = await newPage(), b = await newPage();
    await a.pg.goto(FIXTURE);
    await b.pg.route('**/colour-vision.*', r => r.fulfill({ status: 200, contentType: r.request().url().endsWith('.css') ? 'text/css' : 'text/javascript', body: '' }));
    await b.pg.goto(FIXTURE);
    await a.pg.waitForTimeout(300); await b.pg.waitForTimeout(300);
    const [sa, sb] = [await a.pg.screenshot({ fullPage: true }), await b.pg.screenshot({ fullPage: true })];
    fx.defaultIdentical = sa.equals(sb);
    fx.defaultBytes = [sa.length, sb.length];
    await a.ctx.close(); await b.ctx.close();
  }
  const { ctx, pg } = await newPage({ viewport: { width: 900, height: 900 } });
  await pg.goto(FIXTURE);
  const GAME = ['#game [data-game="#b01e2e"]', '#game [data-game="#1e7a3c"]', '#game [data-game="#f2c200"]', '#game-img', '#game-canvas'];
  const ROLES = ['ok', 'wait', 'bad', 'focus', 'bg', 'surface-3'].map(r => `.cvx-block[data-role="${r}"]`);
  const SIGNS = ['#sg-tested', '#sg-caution', '#sg-danger'];
  fx.sets = {};
  for (const s of SETS) {
    await pg.evaluate(s => window.SGColourVision.choose(s), s);
    await pg.waitForTimeout(80);
    const st = await pg.evaluate(() => {
      const m = el => { const cs = getComputedStyle(el); return cs.maskImage || cs.webkitMaskImage || 'none'; };
      const pseudo = (el, p) => { const cs = getComputedStyle(el, p); return cs.maskImage || cs.webkitMaskImage || 'none'; };
      const q = s => document.querySelector(s);
      return {
        dots: ['#p-ok .dot', '#p-wait .dot', '#p-bad .dot', '#p-none .dot'].map(s => m(q(s))),
        dotRadius: getComputedStyle(q('#p-ok .dot')).borderRadius,
        jobs: ['#job-run .stage', '#job-ok .stage', '#job-err .stage'].map(s => pseudo(q(s), '::before')),
        stages: ['#stages li.done', '#stages li[aria-current]', '#stages li:not(.done):not([aria-current])'].map(s => pseudo(q(s), '::before')),
        selectedOutline: getComputedStyle(q('#sel-on')).outlineStyle, unselectedOutline: getComputedStyle(q('#sel-off')).outlineStyle,
        dangerBorder: getComputedStyle(q('#co-danger')).borderTopStyle,
        pinCross: pseudo(q('.tpm-pin2.is-bad'), '::after'),
        charDot: [m(q('#char .dot')), getComputedStyle(q('#char .dot')).backgroundColor, getComputedStyle(q('#char .dot')).borderRadius],
        gameBg: [...document.querySelectorAll('#game .cvx-game')].map(b => getComputedStyle(b).backgroundColor),
        filters: [document.documentElement, document.body, q('#game'), q('#game-img'), q('#game-canvas')].map(e => getComputedStyle(e).filter),
      };
    });
    st.px = await pixels(pg, [...GAME, ...ROLES, ...SIGNS]);
    await shot(pg, 'fixture-' + s, { fullPage: true });
    // what a person with each deficiency would roughly see: the page through the Machado matrix (test only)
    st.sim = {};
    for (const [kind, matrix] of Object.entries(MACHADO)) {
      await pg.evaluate(([matrix]) => {
        const ns = 'http://www.w3.org/2000/svg';
        let svg = document.getElementById('cvx-sim');
        if (!svg) {
          svg = document.createElementNS(ns, 'svg'); svg.id = 'cvx-sim'; svg.setAttribute('width', '0'); svg.setAttribute('height', '0');
          svg.style.position = 'absolute';
          svg.innerHTML = '<filter id="cvx-sim-f" color-interpolation-filters="linearRGB"><feColorMatrix type="matrix" values=""/></filter>';
          document.body.appendChild(svg);
        }
        svg.querySelector('feColorMatrix').setAttribute('values', matrix);
        document.getElementById('tokens').style.filter = 'url(#cvx-sim-f)';
      }, [matrix]);
      await pg.waitForTimeout(50);
      st.sim[kind] = await pixels(pg, ROLES);
      if (kind === 'deuteranopia') await shot(pg, `fixture-${s}-sim-${kind}`, { clip: { x: 0, y: 0, width: 900, height: 520 } });
      await pg.evaluate(() => { document.getElementById('tokens').style.filter = ''; });
    }
    fx.sets[s] = st;
  }
  fx.errorsSoFar = errors.length;
  out.fixture = fx;
  await ctx.close();
}

// ------------------------------------------------------------------ 9. Windows contrast themes (forced colours)
{
  const { ctx, pg } = await newPage({ forcedColors: 'active' });
  await pg.goto(FIXTURE);
  out.forced = await pg.evaluate(() => {
    const m = el => { const cs = getComputedStyle(el); return cs.maskImage || cs.webkitMaskImage || 'none'; };
    return ['#p-ok .dot', '#p-wait .dot', '#p-bad .dot'].map(s => m(document.querySelector(s)));
  });
  await shot(pg, 'fixture-forced-colors', { fullPage: true });
  await ctx.close();
}

out.errors = errors;
await browser.close();
process.stdout.write(JSON.stringify(out));
if (SHOTS) writeFileSync(join(SHOTS, 'measurements.json'), JSON.stringify(out, null, 1));
