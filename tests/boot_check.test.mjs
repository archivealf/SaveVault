// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// 1.57.0 (branch macblank-157): the 1.56.0 Mac app opened to an empty middle, no Connect step (Discord, 10 Dec 2026,
// 3 users). ui/app.js and ui/i18n.js each held a regular expression with lookbehind, which WebKit before 16.4 (macOS 11
// and 12 without the Safari updates) can't parse, so neither file ran. This checks:
// - ui/boot-check.js: its stand-ins for .at(), Object.hasOwn, AbortSignal.timeout and structuredClone on a browser
//   without them, and its watchdog's card (when, what it says, Open in browser only in the Mac app);
// - ui/i18n.js without lookbehind cuts texts into the same translation keys as before, on every English text the
//   translations hold plus random ones.
// Run with: node --test tests/boot_check.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const ui = join(here, '..', 'ui');
const BOOT = readFileSync(join(ui, 'boot-check.js'), 'utf8');
const I18N = readFileSync(join(ui, 'i18n.js'), 'utf8');
const MAC_UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) SaveGarage/1.56.0';
const CHROME_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36';
// the Windows app's WebView2 (desktop/windows WebHost.cs adds SaveGarage/<shell version>, 1.57.0)
const WIN_APP_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36 Edg/158.0.0.0 SaveGarage/0.1.0';

// ------------------------------------------------------------ a small stand-in for the page's DOM
class El {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.attrs = {}; this.className = ''; this.text = ''; this.parentNode = null; this.listeners = {}; }
  get firstElementChild() { return this.children.find(c => c.tagName) || null; }
  get nextElementSibling() { const s = this.parentNode.children; return s.slice(s.indexOf(this) + 1).find(c => c.tagName) || null; }
  set textContent(t) { this.children = []; this.text = String(t); }
  get textContent() { return this.text + this.children.map(c => c.textContent).join(''); }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  removeChild(c) { this.children.splice(this.children.indexOf(c), 1); c.parentNode = null; return c; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  all() { return this.children.flatMap(c => c.tagName ? [c, ...c.all()] : []); }
  querySelector(sel) { const k = /^\[([a-z-]+)\]$/.exec(sel)[1]; return this.all().find(e => e.hasAttribute(k)) || null; }
}
class Text { constructor(t) { this.data = t; } get textContent() { return this.data; } }

// a window with boot-check.js run in it; bare: without the newer features it stands in for; styles: whether the
// page's stylesheets applied (tokens.css and styles.css)
function page({ ua = CHROME_UA, bare = false, lookbehind = true, styles = true } = {}) {
  const body = new El('body');
  const sprite = body.appendChild(new El('svg'));
  sprite.className = 'sprite';
  const main = body.appendChild(new El('main'));
  main.appendChild(new El('noscript'));
  const html = new El('html');
  const winListeners = {};
  const document = {
    readyState: 'interactive', body, documentElement: html,
    getElementById: id => (id === 'main' ? main : null),
    querySelector: sel => (sel === 'svg.sprite' ? sprite : body.querySelector(sel)),
    createElement: t => new El(t),
    createTextNode: t => new Text(t),
    addEventListener() {},
  };
  const timers = [];
  const look = { styles };
  const getComputedStyle = e => ({
    position: e === sprite && look.styles ? 'absolute' : 'static',
    getPropertyValue: k => (e === html && k === '--sg-space-6' && look.styles ? ' 2rem' : ''),
  });
  const ctx = vm.createContext({
    document, getComputedStyle, navigator: { userAgent: ua }, location: { reload() { ctx.reloaded = true; } },
    setTimeout: (f, ms) => { timers.push([f, ms]); return timers.length; }, setInterval: () => 1, clearInterval() {},
    DOMException: class DOMException extends Error { constructor(m, n) { super(m); this.name = n; } },
  });
  ctx.window = ctx;
  ctx.addEventListener = (type, fn) => { (winListeners[type] ||= []).push(fn); };
  vm.runInContext(`AbortController = class { constructor() { const s = this.signal = {aborted: false, reason: undefined}; this.abort = r => { s.aborted = true; s.reason = r; }; } };
    AbortSignal = {};`, ctx);
  if (bare) vm.runInContext('delete Array.prototype.at; delete String.prototype.at; delete Object.hasOwn; delete globalThis.structuredClone;', ctx);
  else vm.runInContext('AbortSignal.timeout = () => "native"; structuredClone = () => "native";', ctx);
  if (!lookbehind) {                                // an old WebKit: new RegExp with lookbehind throws
    vm.runInContext(`{ const R = RegExp; RegExp = function (s, f) { if (/\\(\\?<[=!]/.test(s)) throw new SyntaxError('Invalid regular expression: invalid group specifier name'); return new R(s, f); }; }`, ctx);
  }
  vm.runInContext(BOOT, ctx, { filename: 'boot-check.js' });
  const self = vm.runInContext('window', ctx);       // the page's window as its scripts see it
  const fire = (props) => (winListeners.error || []).forEach(f => f({ target: self, ...props }));
  return { ctx, main, body, look, boot: ctx.SGBoot, timers, fire };
}

// ------------------------------------------------------------ 1. the stand-ins
test('stand-ins are added where the browser has none', () => {
  const { ctx, timers } = page({ bare: true });
  const r = vm.runInContext(`({
    at: [[1, 2, 3].at(0), [1, 2, 3].at(-1), [1, 2, 3].at(3), [1, 2, 3].at(-4), [1, 2, 3].at('1'), [].at(0)],
    sat: ['abc'.at(-1), 'abc'.at(5)],
    own: [Object.hasOwn({a: 1}, 'a'), Object.hasOwn({a: 1}, 'toString'), Object.hasOwn(Object.create({b: 1}), 'b')],
    enumerable: Object.keys(Array.prototype).includes('at'),
  })`, ctx);
  assert.deepEqual(JSON.parse(JSON.stringify(r)), { at: [1, 3, null, null, 2, null], sat: ['c', null], own: [true, false, false], enumerable: false });
  const signal = vm.runInContext('AbortSignal.timeout(30000)', ctx);
  assert.equal(signal.aborted, false);
  const [fire, ms] = timers.at(-1);
  assert.equal(ms, 30000);
  fire();
  assert.equal(signal.aborted, true);
  assert.equal(signal.reason.name, 'TimeoutError');
});

test('structuredClone stand-in copies data deeply, loops included', () => {
  const { ctx } = page({ bare: true });
  const r = vm.runInContext(`(() => {
    const slots = [{slotIndex: 0, item: 'a', qty: 2, contents: [{item: 'b', qty: 1}]}];
    const c = structuredClone(slots);
    c[0].contents[0].qty = 9;
    const loop = {name: 'x'}; loop.self = loop;
    const l = structuredClone(loop);
    const m = structuredClone(new Map([['k', new Set([1, 2])]]));
    const d = structuredClone({when: new Date(5), bytes: new Uint8Array([1, 2])});
    let refused = false; try { structuredClone({f() {}}); } catch (e) { refused = e instanceof TypeError; }
    return {original: slots[0].contents[0].qty, copy: c[0].contents[0].qty, loop: l.self === l && l !== loop,
            map: m.get('k').has(2), date: d.when.getTime(), bytes: Array.from(d.bytes), refused};
  })()`, ctx);
  assert.deepEqual(JSON.parse(JSON.stringify(r)), { original: 1, copy: 9, loop: true, map: true, date: 5, bytes: [1, 2], refused: true });
});

test('a browser that has the features keeps its own', () => {
  const { ctx } = page();
  assert.equal(vm.runInContext('AbortSignal.timeout(1)', ctx), 'native');
  assert.equal(vm.runInContext('structuredClone(1)', ctx), 'native');
});

// ------------------------------------------------------------ 2. the watchdog
test('app.js never started: the card after the short grace, with the parse error as the reason', () => {
  const { boot, main, fire } = page({ ua: MAC_UA });
  fire({ message: 'SyntaxError: Invalid regular expression: invalid group specifier name', filename: 'http://127.0.0.1:5000/app.js?v=1.56.0', lineno: 1699 });
  assert.equal(boot.check(boot.readyAt + 1000), '', 'not before the grace');
  assert.equal(boot.check(boot.readyAt + 1600), 'not_started');
  const card = main.querySelector('[data-boot-card]');
  assert.ok(card);
  const text = card.textContent;
  assert.match(text, /Save Garage’s page didn’t start/);
  assert.match(text, /SyntaxError: Invalid regular expression: invalid group specifier name \(app\.js, line 1699\)/);
  assert.match(text, /Open in Browser \(Shift-Command-O\)/);
  const open = card.all().find(e => e.tagName === 'A' && !e.href.startsWith('https:'));
  assert.equal(open.href, 'sg-app://browser', 'the Mac app opens the page in the default browser, signed in');
  assert.equal(open.textContent, 'Open in browser');
  const reload = card.all().find(e => e.tagName === 'BUTTON');
  assert.equal(reload.textContent, 'Reload');
  assert.ok(card.all().find(e => e.tagName === 'CODE').hasAttribute('data-no-i18n'), 'the error stays as the browser wrote it');
  assert.equal(card.getAttribute('role'), 'alert');
});

test('a script that did not load is a reason too; a picture that did not is not', () => {
  const { boot, main, fire, ctx } = page();
  fire({ target: { tagName: 'IMG', src: 'x.webp' } });
  assert.equal(boot.errors.length, 0);
  fire({ target: { tagName: 'SCRIPT', src: 'http://127.0.0.1:5000/app.js?v=1.56.0' } });
  assert.equal(boot.check(boot.readyAt + 2000), 'not_started');
  const card = main.querySelector('[data-boot-card]');
  assert.match(card.textContent, /a file did not load \(app\.js\)/);
  assert.equal(card.all().filter(e => e.tagName === 'A' && e.href === 'sg-app://browser').length, 0, 'no Open in browser outside the Mac app');
  assert.match(card.textContent, /another browser, such as Chrome, Firefox or Edge/);
  card.all().find(e => e.tagName === 'BUTTON').listeners.click[0]();
  assert.equal(ctx.reloaded, true);
});

test('the Windows app: Open in browser too, and the hint names its icon by the clock (winstart-157)', () => {
  const { boot, main } = page({ ua: WIN_APP_UA });
  boot.start();
  boot.problem(new Error('late'));
  assert.equal(boot.check(boot.readyAt + 5000), 'error');
  const card = main.querySelector('[data-boot-card]');
  const open = card.all().find(e => e.tagName === 'A' && !e.href.startsWith('https:'));
  assert.ok(open, 'Open in browser in the Windows app');
  assert.equal(open.href, 'sg-app://browser', 'the link the Windows app catches (WebHost.BrowserAsked)');
  assert.equal(open.className, 'btn primary');
  assert.equal(card.all().find(e => e.tagName === 'BUTTON').className, 'btn', 'Reload is the second choice there');
  assert.match(card.textContent, /right-click the Save Garage icon by the clock and choose Open in your browser/);
  assert.doesNotMatch(card.textContent, /Shift-Command-O|older than Save Garage needs/, 'no Mac words, no old-browser words');
  // Edge or Chrome on Windows without the app's marker: no link (nothing there would catch it)
  const plain = page();
  plain.boot.start();
  plain.boot.problem(new Error('late'));
  plain.boot.check(plain.boot.readyAt + 5000);
  assert.equal(plain.main.querySelector('[data-boot-card]').all().filter(e => e.tagName === 'A' && e.href === 'sg-app://browser').length, 0);
});

test('app.js started but stopped with an error: the card after a few seconds', () => {
  const { boot, fire } = page();
  boot.start();
  assert.equal(boot.check(boot.readyAt + 3000), '');
  boot.problem(Object.assign(new Error("undefined is not an object (evaluating 'GA3_LEAD[sub]')"), { name: 'TypeError' }));
  assert.equal(boot.check(boot.readyAt + 4000), '');
  assert.equal(boot.check(boot.readyAt + 5000), 'error');
  assert.match(boot.card('error').textContent, /TypeError: undefined is not an object .* \(app\.js\)/);
  fire({ message: 'ignored', filename: 'x.js', lineno: 1 });
});

test('started, no error, nothing shown: a "taking longer" card after 20 s, replaced when an error comes', () => {
  const { boot, main } = page();
  boot.start();
  assert.equal(boot.check(boot.readyAt + 19000), '');
  assert.equal(boot.check(boot.readyAt + 20000), 'slow');
  assert.match(main.querySelector('[data-boot-card]').textContent, /taking longer than usual/);
  boot.problem(new Error('late'));
  assert.equal(boot.check(boot.readyAt + 21000), 'error');
  assert.equal(main.all().filter(e => e.hasAttribute('data-boot-card')).length, 1, 'one card at a time');
});

test('no card once app.js has drawn the page', () => {
  const { boot, main } = page();
  boot.start();
  main.appendChild(new El('section'));
  assert.equal(boot.check(boot.readyAt + 60000), '');
  assert.equal(main.querySelector('[data-boot-card]'), null);
  const { boot: b2, main: m2 } = page();             // even with errors (a 3D view's, later)
  b2.problem(new Error('x'));
  m2.appendChild(new El('div'));
  assert.equal(b2.check(b2.readyAt + 60000), '');
});

test('an old WebKit is named, with what to do', () => {
  const mac = page({ ua: MAC_UA, lookbehind: false });
  assert.equal(mac.boot.oldWebKit(), true);
  assert.match(mac.boot.card('not_started').textContent, /This Mac’s web engine \(Safari\) is older than Save Garage needs\. Install the macOS and Safari updates in Software Update\./);
  const other = page({ lookbehind: false });
  assert.match(other.boot.card('not_started').textContent, /This browser is older than Save Garage needs/);
  assert.equal(page().boot.oldWebKit(), false);
  assert.doesNotMatch(page().boot.card('not_started').textContent, /older than Save Garage needs/);
});

// ------------------------------------------------------------ the stylesheets didn't load (blackpage-157)
// 1.59.4, Windows app and browser (Discord, 12 Dec 2026): a black window with only "Skip to content" at the top. The page
// was served but its stylesheets and app.js weren't: the card was there, unstyled, below the header's two empty
// 1600x900 pictures, so nobody saw it.
const STEP_TEXTS = [
  'Close Save Garage completely and start it again.',
  'If it keeps happening, download the latest installer or zip and install it over this copy. Your saves and settings stay.',
  'Check that your antivirus didn’t quarantine or block files in the Save Garage folder. If it did, restore them or allow Save Garage, then install it again.',
];
test('stylesheets that did not load: a card over the whole window, styled inline, naming every file', () => {
  const { boot, main, body, fire, ctx } = page({ ua: WIN_APP_UA, styles: false });
  fire({ target: { tagName: 'LINK', rel: 'preload', href: 'http://127.0.0.1:5000/fonts/onest-text.woff2' } });
  assert.equal(boot.errors.length, 0, 'a font preload is not the page');
  for (const f of ['tokens.css', 'styles.css']) fire({ target: { tagName: 'LINK', rel: 'stylesheet', href: `http://127.0.0.1:5000/${f}?v=1.59.4` } });
  fire({ target: { tagName: 'SCRIPT', src: 'http://127.0.0.1:5000/app.js?v=1.59.4' } });
  assert.equal(boot.stylesOk(), false);
  assert.equal(boot.check(boot.readyAt + 1000), '', 'not before the grace');
  assert.equal(boot.check(boot.readyAt + 1600), 'no_styles');
  assert.equal(main.querySelector('[data-boot-card]'), null, 'not in the middle of the page, where it was pushed out of sight');
  const card = body.querySelector('[data-boot-card]');
  assert.equal(card.parentNode, body);
  assert.equal(card.getAttribute('data-boot-card'), 'no_styles');
  assert.equal(card.getAttribute('role'), 'alert');
  const style = card.getAttribute('style');
  assert.match(style, /position:fixed/);
  assert.match(style, /top:0;right:0;bottom:0;left:0/);
  assert.match(style, /background:#100f27/);
  assert.match(style, /font:16px/);
  for (const e of card.all()) {                       // every part styled inline (nothing from the missing styles.css)
    if (['H2', 'P', 'CODE', 'BUTTON', 'OL', 'LI'].includes(e.tagName)) assert.ok(e.getAttribute('style'), e.tagName);
  }
  const text = card.textContent;
  assert.match(text, /Save Garage’s page didn’t load completely/);
  assert.match(text, /a file did not load \(tokens\.css, styles\.css, app\.js\)/);
  for (const t of STEP_TEXTS) assert.ok(text.includes(t), t);
  const links = card.all().filter(e => e.tagName === 'A' && e.href.startsWith('https:'));
  assert.deepEqual(links.map(a => a.href), ['https://savegarage.dev', 'https://github.com/NotHGM/save-garage/releases']);
  for (const a of links) { assert.equal(a.target, '_blank'); assert.ok(a.hasAttribute('data-no-i18n')); assert.ok(a.getAttribute('style')); }
  assert.ok(card.all().find(e => e.tagName === 'A' && e.href === 'sg-app://browser'), 'Open in browser in the Windows app');
  const buttons = card.all().filter(e => e.tagName === 'BUTTON');
  assert.deepEqual(buttons.map(b => b.textContent), ['Reload', 'Hide this message']);
  buttons[0].listeners.click[0]();
  assert.equal(ctx.reloaded, true);
  assert.equal(boot.check(boot.readyAt + 5000), 'no_styles');
  assert.equal(body.all().filter(e => e.hasAttribute('data-boot-card')).length, 1, 'one card at a time');
  buttons[1].listeners.click[0]();                     // Hide this message: the page as it is
  assert.equal(body.querySelector('[data-boot-card]'), null);
  boot.shown = '';
  boot.check(boot.readyAt + 9000);
  assert.equal(body.querySelector('[data-boot-card]'), null, 'and it stays hidden');
});
test('stylesheets that failed before boot-check.js ran are found by their links (no sheet, or an empty one)', () => {
  const { boot, body, ctx } = page({ styles: false });
  const rules = n => ({ cssRules: { length: n } });
  const links = [
    { href: 'http://127.0.0.1:5000/tokens.css?v=1.59.4', sheet: null },             // Safari, Firefox
    { href: 'http://127.0.0.1:5000/styles.css?v=1.59.4', sheet: rules(0) },         // Chromium's empty sheet for a 404
    { href: 'http://127.0.0.1:5000/colour-vision.css?v=1.59.4', sheet: rules(76) },
    { href: 'http://127.0.0.1:5000/mm-studio-mymods.css?v=1.59.4', sheet: null, disabled: true },   // off on purpose
  ];
  ctx.document.querySelectorAll = sel => (sel === 'link[rel~="stylesheet"]' ? links : []);
  assert.equal(boot.check(boot.readyAt + 1600), 'no_styles');
  assert.match(body.querySelector('[data-boot-card]').textContent, /a file did not load \(tokens\.css, styles\.css\)/);
});
test('stylesheets missing: the card even when app.js drew the page (it can\'t be read), with no file named', () => {
  const { boot, main, body } = page({ styles: false });
  boot.start();
  main.appendChild(new El('section'));
  assert.equal(boot.check(boot.readyAt + 1600), 'no_styles');
  const text = body.querySelector('[data-boot-card]').textContent;
  assert.match(text, /Reason: styles\.css did not apply/);
  assert.match(text, /another browser, such as Chrome, Firefox or Edge/);
});
test('stylesheets fine: no cover, and the card in the middle carries the steps too', () => {
  const { boot, main, body, fire } = page();
  assert.equal(boot.stylesOk(), true);
  fire({ target: { tagName: 'SCRIPT', src: 'http://127.0.0.1:5000/app.js?v=1.59.4' } });
  assert.equal(boot.check(boot.readyAt + 1600), 'not_started');
  const card = main.querySelector('[data-boot-card]');
  assert.equal(card.parentNode, main);
  assert.equal(card.className, 'panel boot-card');
  assert.equal(card.getAttribute('style'), null, 'styles.css styles it');
  for (const t of STEP_TEXTS) assert.ok(card.textContent.includes(t), t);
  assert.equal(body.all().filter(e => e.hasAttribute('data-boot-card')).length, 1);
  // a page that drew itself with its stylesheets: nothing
  const ok = page();
  ok.boot.start();
  ok.main.appendChild(new El('section'));
  assert.equal(ok.boot.check(ok.boot.readyAt + 60000), '');
  // the "taking longer" card has no steps: it may still start
  const slow = page();
  slow.boot.start();
  assert.equal(slow.boot.check(slow.boot.readyAt + 20000), 'slow');
  assert.ok(!slow.main.querySelector('[data-boot-card]').textContent.includes(STEP_TEXTS[0]));
});

// ------------------------------------------------------------ 3. i18n.js without lookbehind
function loadI18n() {
  const ctx = vm.createContext({
    document: { readyState: 'loading', addEventListener() {}, documentElement: {}, getElementById: () => null },
    MutationObserver: class { observe() {} takeRecords() {} }, NodeFilter: {}, localStorage: { getItem: () => null },
  });
  ctx.window = ctx;
  vm.runInContext(I18N, ctx, { filename: 'i18n.js' });
  return ctx.SGI18N;
}
// the 1.56.0 code, with lookbehind (Node has it), to compare with
const OLD_NUM = /(?<![A-Za-z0-9.])[-+]?\$?\d(?:[\d,]*\d)?(?:\.\d+)?%?(?![A-Za-z0-9])/g;
const OLD_SPLIT = /(?<=[.!?…:])\s+(?=[A-Z0-9"“'‘$(¡¿])/;
const norm = s => String(s).replace(/\s+/g, ' ').trim();
function oldRenumber(t) { let k = 0; const map = {}; return t.replace(/\{(\d+)\}/g, (_, d) => `{${map[d] ??= k++}}`); }
function oldTemplateOf(s) {
  let k = 0;
  const t = norm(s).split(/(\{\d+\})/).map(p => /^\{\d+\}$/.test(p) ? '\u0000' : p.replace(OLD_NUM, '\u0000')).join('');
  return t.replace(/\u0000/g, () => `{${k++}}`);
}
function oldUnits(s) {
  const t = norm(s);
  if (!/[A-Za-z]{2}/.test(t)) return [];
  const parts = t.split(OLD_SPLIT).filter(p => /[A-Za-z]{2}/.test(p));
  const out = new Set([oldRenumber(oldTemplateOf(t))]);
  if (parts.length > 1) for (const p of parts) out.add(oldRenumber(oldTemplateOf(p)));
  return [...out];
}

test('i18n.js has no lookbehind and cuts texts exactly as before', () => {
  assert.doesNotMatch(I18N, /\(\?<[=!]/);
  const I = loadI18n();
  const corpus = Object.keys(JSON.parse(readFileSync(join(ui, 'i18n', 'de.json'), 'utf8')));
  assert.ok(corpus.length > 1000);
  // random texts made of the characters that matter: digits, signs, dots, sentence ends, spaces, capitals, quotes
  const parts = ['PS5', 'Lucia', ' ', '  ', '.', '. ', '! ', '? ', '… ', ': ', '-', '+', '$', '%', ',', '1', '23', '4.5', '1,000', 'a', 'Z', 'x2', '"', '“', '(', '¡', '¿', 'v1.56.0', '{0}', '{1}', 'é', '5%', '-3', '\t', '\n'];
  let seed = 7;
  const rnd = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n; };
  for (let i = 0; i < 20000; i++) {
    let s = '';
    for (let j = rnd(14); j >= 0; j--) s += parts[rnd(parts.length)];
    corpus.push(s);
  }
  let checked = 0;
  for (const s of corpus) {
    assert.equal(I.templateOf(s), oldTemplateOf(s), JSON.stringify(s));
    assert.deepEqual([...I.units(s)], oldUnits(s), JSON.stringify(s));
    checked++;
  }
  assert.ok(checked > 20000);
});

test('i18n.js still translates sentence by sentence and by template', async () => {
  const I = loadI18n();
  assert.equal(I.templateOf('Lucia has $1,250 and 3 cars in the PS5 save v1.56.0'), 'Lucia has {0} and {1} cars in the PS5 save v1.56.0');
  assert.deepEqual([...I.units('Saved. Next: Send back. 3 cars left.')], ['Saved. Next: Send back. {0} cars left.', 'Saved.', 'Next:', 'Send back.', '{0} cars left.']);
});
