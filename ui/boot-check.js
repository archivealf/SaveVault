// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The page's start check, loaded before every other script (index.html). Two parts:
// 1. Stand-ins for the few newer browser features the page's scripts use that Safari, and the macOS app's window
//    (WebKit), lack before 15.4 and 16 (macOS 11 and 12 without the Safari updates): Array and String .at(),
//    Object.hasOwn, AbortSignal.timeout and structuredClone. Each is added only where the browser has none.
// 2. A watchdog for the middle of the page. When app.js doesn't start (a script the browser can't read, a file that
//    didn't load) or the page stays empty, it shows a card with the reason, Open in browser (the Mac and Windows
//    apps) and Reload, instead of an empty window (1.56.0 Mac app, Discord, 10 Dec 2026: the middle was empty, no
//    Connect step).
// 3. When the page's stylesheets (tokens.css, styles.css) didn't load, the card would be unstyled and pushed far down
//    by the header's pictures, so the window looks black with only "Skip to content" at the top (1.59.4 Windows app
//    and browser, Discord, 12 Dec 2026). Then the card covers the whole window and carries its own inline styles (the
//    page's policy allows style attributes), names the files that didn't load and says how to fix it: start again,
//    install the latest release over this copy, check the antivirus.
// Written in old JavaScript (var, function, no arrows or ?.) on purpose: it has to run where the others can't.
(function () {
  'use strict';
  var W = window;

  // ------------------------------------------------------------ 1. stand-ins
  function define(obj, name, fn) {
    if (obj && typeof obj[name] !== 'function') {
      try { Object.defineProperty(obj, name, {value: fn, writable: true, configurable: true, enumerable: false}); } catch (e) { /* a frozen object */ }
    }
  }
  function at(i) {
    var n = this.length >>> 0, k = Math.trunc ? Math.trunc(Number(i) || 0) : (Number(i) || 0);
    if (k < 0) k += n;
    return k < 0 || k >= n ? undefined : this[k];
  }
  define(Array.prototype, 'at', at);
  define(String.prototype, 'at', function (i) { return at.call(String(this), i); });
  define(Object, 'hasOwn', function (o, k) { return Object.prototype.hasOwnProperty.call(Object(o), k); });
  if (typeof W.AbortController === 'function' && W.AbortSignal) {
    define(W.AbortSignal, 'timeout', function (ms) {
      var c = new W.AbortController();
      setTimeout(function () {
        var why;
        try { why = new DOMException('The operation timed out.', 'TimeoutError'); } catch (e) { why = undefined; }
        c.abort(why);
      }, ms);
      return c.signal;
    });
  }
  // structuredClone for what the page clones: plain objects and arrays of data (a car's trunk), plus Date, Map, Set,
  // typed arrays and loops back to an object already copied
  function clone(v, seen) {
    if (v === null || typeof v !== 'object') {
      if (typeof v === 'function' || typeof v === 'symbol') throw new TypeError('could not be cloned');
      return v;
    }
    if (seen.has(v)) return seen.get(v);
    var out, keys, i;
    if (v instanceof Date) out = new Date(v.getTime());
    else if (v instanceof RegExp) out = new RegExp(v.source, v.flags);
    else if (ArrayBuffer.isView(v)) out = new v.constructor(v);
    else if (v instanceof ArrayBuffer) out = v.slice(0);
    if (out) { seen.set(v, out); return out; }
    if (v instanceof Map) {
      out = new Map(); seen.set(v, out);
      v.forEach(function (val, key) { out.set(clone(key, seen), clone(val, seen)); });
      return out;
    }
    if (v instanceof Set) {
      out = new Set(); seen.set(v, out);
      v.forEach(function (val) { out.add(clone(val, seen)); });
      return out;
    }
    out = Array.isArray(v) ? new Array(v.length) : {};
    seen.set(v, out);
    keys = Object.keys(v);
    for (i = 0; i < keys.length; i++) out[keys[i]] = clone(v[keys[i]], seen);
    return out;
  }
  if (typeof W.structuredClone !== 'function') W.structuredClone = function (v) { return clone(v, new Map()); };

  // ------------------------------------------------------------ 2. the watchdog
  var START_GRACE = 1500, ERROR_WAIT = 5000, SLOW_WAIT = 20000;     // ms after the page's scripts have run
  var boot = W.SGBoot = {started: false, errors: [], shown: '', readyAt: 0, check: check, card: card, oldWebKit: oldWebKit,
    stylesOk: stylesOk};
  boot.start = function () { boot.started = true; };                // the first thing app.js does
  // app.js: a drawing of the page that failed (its poll catches these, so they never reach the error event)
  boot.problem = function (err, where) { note(err && err.message ? err.name + ': ' + err.message : String(err), where || 'app.js', 0); };

  var LOAD_FAIL = 'a file did not load';
  function note(message, file, line) {
    if (boot.errors.length >= 16) return;
    boot.errors.push({message: String(message || 'unknown error').slice(0, 300), file: String(file || ''), line: line || 0});
  }
  W.addEventListener('error', function (e) {
    var t = e.target;
    if (t && t !== W && t.tagName === 'SCRIPT') { note(LOAD_FAIL, t.src || '', 0); return; }   // a <script> that failed to load
    if (t && t !== W && t.tagName === 'LINK' && /\bstylesheet\b/i.test(t.rel || '')) { note(LOAD_FAIL, t.href || '', 0); return; }   // a stylesheet
    if (t && t !== W) return;                                          // a picture or a font: not the page's start
    note(e.message || (e.error && e.error.message), e.filename, e.lineno);
  }, true);

  // whether this Safari / WebKit is one the page's scripts were too new for (no lookbehind: before 16.4)
  function oldWebKit() {
    try { new RegExp('(?<=a)b'); return false; } catch (e) { return true; }
  }
  // the macOS app's window: WKWebView with "SaveGarage/<version>" in its user agent; its sg-app://browser link opens
  // the page in the default browser, signed in (desktop/macos WebWindow.swift, AppDelegate.webWindowAction)
  function inMacApp() {
    var ua = W.navigator && W.navigator.userAgent || '';
    return /\bSaveGarage\//.test(ua) && /Macintosh/.test(ua) && !/Chrome|Edg\//.test(ua);
  }
  // the Windows app's window: WebView2 with "SaveGarage/<version>" at the end of its user agent (from 1.57.0); it
  // catches the same sg-app://browser link and opens the page in the default browser, signed in (desktop/windows
  // WebHost.cs, BrowserAsked)
  function inWinApp() {
    var ua = W.navigator && W.navigator.userAgent || '';
    return /\bSaveGarage\//.test(ua) && /Windows/.test(ua);
  }
  function mainEl() { return document.getElementById('main'); }
  // whether app.js has put something in the middle of the page (anything but <noscript> and this card)
  function hasContent(m) {
    for (var el = m && m.firstElementChild; el; el = el.nextElementSibling) {
      if (el.tagName !== 'NOSCRIPT' && !el.hasAttribute('data-boot-card')) return true;
    }
    return false;
  }
  function fileName(f) {
    var s = String(f || '').split('?')[0].split('#')[0];
    return s.slice(s.lastIndexOf('/') + 1);
  }
  // the reason shown: an error from app.js first, else the first one
  function reason() {
    var pick = null, i;
    for (i = 0; i < boot.errors.length; i++) if (fileName(boot.errors[i].file) === 'app.js') { pick = boot.errors[i]; break; }
    pick = pick || boot.errors[0];
    if (!pick) return '';
    if (pick.message === LOAD_FAIL) {               // every file that didn't load, not only the first
      var names = [];
      for (i = 0; i < boot.errors.length; i++) {
        var n = fileName(boot.errors[i].file);
        if (boot.errors[i].message === LOAD_FAIL && n && names.indexOf(n) < 0) names.push(n);
      }
      if (names.length) return LOAD_FAIL + ' (' + names.join(', ') + ')';
    }
    var where = fileName(pick.file);
    return pick.message + (where ? ' (' + where + (pick.line ? ', line ' + pick.line : '') + ')' : '');
  }

  // the stylesheets in <head> that didn't load: they come before this file, which the browser runs only once they
  // have loaded or failed, so their error events have passed. A link whose stylesheet failed has no .sheet (Safari,
  // Firefox) or an empty one (Chromium: a 404 or a file it refused); every one of the page's own has rules.
  var sheetsSeen = false;
  function emptySheet(sheet) {
    if (!sheet) return true;
    try { return !sheet.cssRules || sheet.cssRules.length === 0; } catch (e) { return false; }   // another origin's: unknown
  }
  function noteSheets() {
    if (sheetsSeen || !document.querySelectorAll) return;
    sheetsSeen = true;
    try {
      var links = document.querySelectorAll('link[rel~="stylesheet"]'), i;
      for (i = 0; i < links.length; i++) {
        if (!links[i].disabled && emptySheet(links[i].sheet)) note(LOAD_FAIL, links[i].href || '', 0);
      }
    } catch (e) { /* nothing to add */ }
  }
  // whether the page's own stylesheets apply: styles.css hides the icon sprite (.sprite) and tokens.css sets the
  // design's sizes on <html>. Without a browser to ask (no getComputedStyle), yes.
  function stylesOk() {
    try {
      if (typeof W.getComputedStyle !== 'function') return true;
      var sprite = document.querySelector && document.querySelector('svg.sprite');
      if (sprite && W.getComputedStyle(sprite).position !== 'absolute') return false;
      var root = document.documentElement;
      if (root && !String(W.getComputedStyle(root).getPropertyValue('--sg-space-6') || '').replace(/\s/g, '')) return false;
    } catch (e) { /* a browser that can't tell: leave the page as it is */ }
    return true;
  }
  // where to get the latest release (the steps in the card)
  var SITE = {href: 'https://savegarage.dev', text: 'savegarage.dev'};
  var RELEASES = {href: 'https://github.com/NotHGM/save-garage/releases', text: 'github.com/NotHGM/save-garage/releases'};
  // inline styles for the card when the stylesheets didn't load (the page's policy allows style attributes)
  var BARE = {
    cover: 'position:fixed;top:0;right:0;bottom:0;left:0;z-index:2147483647;overflow:auto;margin:0;padding:24px 16px;' +
      'box-sizing:border-box;background:#100f27;color:#f8f0e8;font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",Arial,sans-serif;text-align:start',
    box: 'max-width:44rem;margin:0 auto;padding:20px 24px;border:1px solid rgba(243,65,60,.55);border-radius:14px;background:#1b1940',
    h2: 'margin:0 0 8px;font-size:1.5rem;line-height:1.25;font-weight:700;color:#ffffff',
    p: 'margin:10px 0 0;color:#e4dcef',
    code: 'font-family:ui-monospace,Consolas,"Cascadia Mono",Menlo,monospace;font-size:.9rem;color:#ff9b8f;overflow-wrap:anywhere',
    a: 'color:#ffb8d4;text-decoration:underline',
    btn: 'display:inline-block;margin:0;padding:8px 18px;border-radius:999px;border:1px solid #8d86b5;background:#2a2758;' +
      'color:#ffffff;font:inherit;font-weight:600;text-decoration:none;cursor:pointer',
    primary: 'display:inline-block;margin:0;padding:8px 18px;border-radius:999px;border:1px solid transparent;' +
      'background:linear-gradient(90deg,#fa2889,#ff8a3d);color:#1a0a14;font:inherit;font-weight:700;text-decoration:none;cursor:pointer',
    row: 'display:flex;flex-wrap:wrap;gap:10px;margin-top:16px',
    link: 'margin:12px 0 0;padding:0;border:0;background:none;color:#cfc6e6;font:inherit;font-size:.9rem;text-decoration:underline;cursor:pointer'
  };
  // the steps' own layout, whether or not the stylesheets loaded (styles.css resets lists)
  var STEPS = {ol: 'margin:8px 0 0;padding-inline-start:1.4em;list-style:decimal', li: 'margin:6px 0 0', links: 'display:block;margin:4px 0 0;overflow-wrap:anywhere'};
  function look(e, css) { if (css) e.setAttribute('style', css); return e; }
  function link(to, css) {
    var a = el('a', '', to.text);
    a.href = to.href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.setAttribute('data-no-i18n', '');
    return look(a, css);
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  // kind: 'not_started' (app.js never ran), 'error' (it stopped with an error), 'slow' (nothing shown yet, no error),
  // 'no_styles' (the stylesheets didn't load: the card covers the window, styled inline)
  function card(kind) {
    var bare = kind === 'no_styles', m = bare ? document.body : mainEl();
    if (!m) return null;
    var old = document.querySelector ? document.querySelector('[data-boot-card]') : m.querySelector('[data-boot-card]');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var S = bare ? BARE : {};
    var mac = inMacApp(), win = !mac && inWinApp(), why = reason(), c = el('section', bare ? '' : 'panel boot-card');
    c.setAttribute('data-boot-card', kind);
    c.setAttribute('role', 'alert');
    var box = c;
    if (bare) {                                     // the whole window, so nothing of the unstyled page shows around it
      look(c, S.cover);
      c.setAttribute('aria-labelledby', 'boot-card-title');
      box = look(el('div'), S.box);
      c.appendChild(box);
    }
    var h = look(el('h2', '', kind === 'slow' ? 'Save Garage is taking longer than usual to start'
      : bare ? 'Save Garage’s page didn’t load completely' : 'Save Garage’s page didn’t start'), S.h2);
    if (bare) h.id = 'boot-card-title';
    box.appendChild(h);
    box.appendChild(look(el('p', '', kind === 'slow'
      ? 'The page is open, but the editor hasn’t shown anything yet. Nothing on your PS5 or in your saves was changed.'
      : bare
        ? 'Some of the page’s files didn’t load, so it can’t be shown. Nothing on your PS5 or in your saves was changed.'
        : 'The window opened, but the editor stopped before it could show anything. Nothing on your PS5 or in your saves was changed.'), S.p));
    if (oldWebKit()) {
      box.appendChild(look(el('p', '', mac
        ? 'This Mac’s web engine (Safari) is older than Save Garage needs. Install the macOS and Safari updates in Software Update. Until then, make Chrome or Firefox your default browser and use Open in browser.'
        : 'This browser is older than Save Garage needs. Update it, or open Save Garage in Chrome, Firefox or Edge.'), S.p));
    }
    if (why || bare) {
      var p = look(el('p', 'boot-why'), S.p);
      p.appendChild(el('span', '', 'Reason:'));
      p.appendChild(document.createTextNode(' '));
      var code = look(el('code', '', why || 'styles.css did not apply'), S.code);
      code.setAttribute('data-no-i18n', '');
      p.appendChild(code);
      box.appendChild(p);
    }
    if (kind !== 'slow') {                          // what to do about it, in order
      box.appendChild(look(el('p', 'boot-steps-title', 'To fix it:'), S.p));
      var ol = look(el('ol', 'boot-steps'), STEPS.ol);
      ol.appendChild(look(el('li', '', 'Close Save Garage completely and start it again.'), STEPS.li));
      var get = look(el('li', '', ''), STEPS.li);
      get.appendChild(el('span', '', 'If it keeps happening, download the latest installer or zip and install it over this copy. Your saves and settings stay.'));
      var where = look(el('span', ''), STEPS.links);
      where.appendChild(link(SITE, S.a));
      where.appendChild(document.createTextNode(' · '));
      where.appendChild(link(RELEASES, S.a));
      get.appendChild(where);
      ol.appendChild(get);
      ol.appendChild(look(el('li', '', 'Check that your antivirus didn’t quarantine or block files in the Save Garage folder. If it did, restore them or allow Save Garage, then install it again.'), STEPS.li));
      box.appendChild(ol);
    }
    var row = look(el('div', 'boot-actions'), S.row);
    if (mac || win) {
      var open = look(el('a', 'btn primary', 'Open in browser'), S.primary);
      open.href = 'sg-app://browser';
      row.appendChild(open);
    }
    var again = look(el('button', mac || win ? 'btn' : 'btn primary', 'Reload'), mac || win ? S.btn : S.primary);
    again.type = 'button';
    again.addEventListener('click', function () { W.location.reload(); });
    row.appendChild(again);
    box.appendChild(row);
    box.appendChild(look(el('p', 'boot-hint', mac
      ? 'You can also choose View, then Open in Browser (Shift-Command-O). Keep this window open while you use it.'
      : win
        ? 'You can also right-click the Save Garage icon by the clock and choose Open in your browser. Keep this window open while you use it.'
        : 'If it stays like this, open Save Garage in another browser, such as Chrome, Firefox or Edge.'), S.p));
    if (bare) {                                     // in case the check is wrong: the page as it is, underneath
      var hide = look(el('button', '', 'Hide this message'), S.link);
      hide.type = 'button';
      hide.addEventListener('click', function () { boot.hidden = true; if (c.parentNode) c.parentNode.removeChild(c); });
      box.appendChild(hide);
    }
    m.appendChild(c);
    boot.shown = kind;
    return c;
  }

  // what the card should say now, or '' for no card; ms: time since the page's scripts ran
  function verdict(ms) {
    if (!stylesOk()) {                              // even when app.js drew the page: it can't be read
      if (ms < START_GRACE) return '';
      noteSheets();
      return 'no_styles';
    }
    if (hasContent(mainEl())) return '';
    if (!boot.started) return ms >= START_GRACE ? 'not_started' : '';
    if (boot.errors.length) return ms >= ERROR_WAIT ? 'error' : '';
    return ms >= SLOW_WAIT ? 'slow' : '';
  }
  var timer = 0;
  function check(now) {
    var ms = (now === undefined ? Date.now() : now) - boot.readyAt;
    if (stylesOk() && hasContent(mainEl())) {     // app.js has drawn the page (which also replaces a card): done
      if (timer) { clearInterval(timer); timer = 0; }
      return '';
    }
    var kind = verdict(ms);
    if (kind && kind !== boot.shown && !boot.hidden) card(kind);   // a later, better reason (an error after "slow") replaces the card
    if ((kind === 'not_started' || kind === 'no_styles') && timer) { clearInterval(timer); timer = 0; }   // nothing more to watch
    return kind;
  }
  boot.verdict = verdict;
  function ready() {
    boot.readyAt = Date.now();                     // deferred scripts (app.js among them) have run by now
    timer = setInterval(check, 500);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready); else ready();
})();
