// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// Colour vision: a set of interface colours for protanopia, deuteranopia or tritanopia, or high contrast, chosen from
// the Colours button in the top bar (ui/colour-vision.css holds the sets). The choice goes on <html> as data-cv and is
// kept in this browser's localStorage, as the language is (save-garage-colour-vision). With no choice kept, a system
// that asks for more contrast (prefers-contrast: more) gets High contrast, and Default otherwise; choosing Default
// keeps Default whatever the system asks. Reset to default forgets the choice. Only Save Garage's own colours change:
// game colours (paint, liveries, clothing and hair swatches, the 3D models, the map art) are drawn from the game's own
// values, which no set touches.
// This file runs in <head>, before the page is drawn, so a chosen set shows from the first frame. Like the other
// scripts the page loads at start it uses no lookbehind and no class static blocks (tests/test_boot_check_157.py).
(function () {
  var KEY = 'save-garage-colour-vision';
  var SETS = ['default', 'protanopia', 'deuteranopia', 'tritanopia', 'high-contrast'];
  var NAMES = {
    'default': 'Default',
    'protanopia': 'Protanopia',
    'deuteranopia': 'Deuteranopia',
    'tritanopia': 'Tritanopia',
    'high-contrast': 'High contrast'
  };
  var DESCS = {
    'default': 'The standard Save Garage colours.',
    'protanopia': 'For red-blind or red-weak vision: blue, yellow and bright orange, with shapes.',
    'deuteranopia': 'For green-blind or green-weak vision: light blue, pale yellow and dark orange, with shapes.',
    'tritanopia': 'For blue-blind or blue-weak vision: cyan, light yellow and rose red, with shapes.',
    'high-contrast': 'Darker backgrounds, lighter text, stronger outlines and a yellow focus ring, with shapes.'
  };
  var root = document.documentElement;
  var memory = null;          // the choice when this browser keeps nothing (private windows, storage turned off)
  var storageOk = true;
  var contrastQuery = null;
  try { contrastQuery = window.matchMedia ? window.matchMedia('(prefers-contrast: more)') : null; } catch (e) { contrastQuery = null; }

  var valid = function (v) { return typeof v === 'string' && SETS.indexOf(v) >= 0; };
  // the kept choice, or null for none. Anything else found under the key (an old or damaged value) is removed, so it
  // can't come back on the next start.
  function kept() {
    if (!storageOk) return memory;
    var v;
    try { v = window.localStorage.getItem(KEY); } catch (e) { storageOk = false; return memory; }
    if (v == null) return null;
    if (valid(v)) return v;
    try { window.localStorage.removeItem(KEY); } catch (e) { /* storage refused: the value is ignored all the same */ }
    return null;
  }
  function keep(v) {
    memory = v;
    if (!storageOk) return;
    try {
      if (v == null) window.localStorage.removeItem(KEY); else window.localStorage.setItem(KEY, v);
    } catch (e) { storageOk = false; }
  }
  var systemWantsContrast = function () { return !!(contrastQuery && contrastQuery.matches); };
  // the set in use and why: 'chosen' (kept), 'system' (High contrast from the system) or 'default'
  function current() {
    var v = kept();
    if (v) return {set: v, source: 'chosen'};
    if (systemWantsContrast()) return {set: 'high-contrast', source: 'system'};
    return {set: 'default', source: 'default'};
  }
  function apply() {
    var c = current();
    if (c.set === 'default') root.removeAttribute('data-cv'); else root.setAttribute('data-cv', c.set);
    var pill = document.getElementById('cv-pill');
    if (pill) pill.setAttribute('data-cv-set', c.set);
    sync();
    return c;
  }
  function choose(v) {
    if (!valid(v)) return current();
    keep(v);
    return apply();
  }
  function reset() {
    keep(null);
    return apply();
  }

  apply();                    // now, before the page is drawn
  if (contrastQuery) {        // the system's setting changes while the page is open
    var onSystem = function () { if (!kept()) apply(); };
    if (contrastQuery.addEventListener) contrastQuery.addEventListener('change', onSystem);
    else if (contrastQuery.addListener) contrastQuery.addListener(onSystem);
  }
  // another tab of Save Garage changed it
  window.addEventListener('storage', function (e) { if (e.key === KEY || e.key === null) apply(); });

  // ------------------------------------------------------------ the Colours dialog
  var dlg = null, from = null;
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function option(v, on) {
    var id = 'cv-opt-' + v;
    return '<label class="cv-opt" for="' + id + '">' +
      '<input class="sg-radio" type="radio" name="cv-set" id="' + id + '" value="' + v + '"' + (on ? ' checked' : '') +
      ' aria-describedby="' + id + '-desc">' +
      '<span class="cv-opt-name">' + esc(NAMES[v]) + '</span>' +
      '<span class="cv-swatch" data-set="' + v + '" aria-hidden="true"><i class="ok"></i><i class="wait"></i><i class="bad"></i></span>' +
      '<span class="cv-opt-desc" id="' + id + '-desc">' + esc(DESCS[v]) + '</span>' +
      '</label>';
  }
  function body() {
    var c = current();
    return '<div class="dialog-box">' +
      '<h2 id="cv-title" tabindex="-1">Colours</h2>' +
      '<p class="cv-lead" id="cv-lead">Choose the colours that work best for your eyes. This changes only Save Garage’s own screens: game colours such as paint, liveries and clothing always look as they do in the game. Your choice is kept on this computer.</p>' +
      '<fieldset class="cv-opts"><legend>Colour vision</legend>' +
      SETS.map(function (v) { return option(v, v === c.set); }).join('') +
      '</fieldset>' +
      '<p class="cv-system" id="cv-system"' + (c.source === 'system' ? '' : ' hidden') + '>Your system asks for more contrast, so High contrast is on. Choose another set to change it.</p>' +
      '<p class="cv-note">Status lights also show a tick, a diamond or a cross in every set except Default, so they don’t rely on colour alone.</p>' +
      '<p class="vh" id="cv-status" role="status" aria-live="polite"></p>' +
      '<div class="dialog-actions">' +
      '<button class="btn" type="button" id="cv-reset">Reset to default</button>' +
      '<button class="btn" type="button" id="cv-close">Close</button>' +
      '</div></div>';
  }
  // the dialog's controls agree with the set in use (it can change from another tab or the system)
  function sync() {
    if (!dlg) return;
    var c = current();
    var radios = dlg.querySelectorAll('input[name="cv-set"]');
    for (var i = 0; i < radios.length; i++) radios[i].checked = radios[i].value === c.set;
    var sys = dlg.querySelector('#cv-system');
    if (sys) sys.hidden = c.source !== 'system';
  }
  function say(text) {
    var st = dlg && dlg.querySelector('#cv-status');
    if (!st) return;
    st.textContent = '';                    // a new text each time, so the same set said twice is still read out
    setTimeout(function () { st.textContent = text; }, 30);
  }
  function stops() {
    var out = [];
    var on = dlg.querySelector('input[name="cv-set"]:checked') || dlg.querySelector('input[name="cv-set"]');
    if (on) out.push(on);
    var btns = dlg.querySelectorAll('button:not(:disabled)');
    for (var i = 0; i < btns.length; i++) out.push(btns[i]);
    return out;
  }
  function close() { if (dlg) dlg.close(); }
  // the dialog's end: gone from the page, and the keyboard back where it was. Once only: the close event comes a moment
  // after Escape, and a click on Colours in that moment finishes it here first.
  function finish(d) {
    if (d !== dlg) return;
    var back = from;
    from = null; dlg = null;
    d.remove();
    if (back && back.isConnected) back.focus({preventScroll: true});
  }
  function open(opener) {
    if (dlg && dlg.open) return;
    if (dlg) finish(dlg);
    from = opener || (document.activeElement !== document.body ? document.activeElement : null);
    var d = dlg = document.createElement('dialog');
    d.className = 'dialog cv-dlg';
    d.id = 'cv-dialog';
    d.setAttribute('aria-labelledby', 'cv-title');
    d.setAttribute('aria-describedby', 'cv-lead');
    d.innerHTML = body();
    d.addEventListener('change', function (e) {
      var t = e.target;
      if (t && t.name === 'cv-set' && t.checked) say(NAMES[choose(t.value).set]);
    });
    d.addEventListener('click', function (e) {
      if (e.target === d) { close(); return; }                    // the backdrop
      var b = e.target.closest ? e.target.closest('button') : null;
      if (!b) return;
      if (b.id === 'cv-close') close();
      else if (b.id === 'cv-reset') say(NAMES[reset().set]);
    });
    d.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { e.stopPropagation(); return; }   // closes this dialog only, not a view behind it
      if (e.key !== 'Tab') return;                                // Tab and Shift+Tab go round the dialog, never out of it
      var s = stops();
      if (!s.length) return;
      var i = s.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); s[s.length - 1].focus(); }
      else if (!e.shiftKey && i === s.length - 1) { e.preventDefault(); s[0].focus(); }
    });
    d.addEventListener('close', function () { finish(d); });
    document.body.appendChild(d);
    if (d.showModal) d.showModal(); else d.setAttribute('open', '');
    var first = d.querySelector('input[name="cv-set"]:checked');
    if (first) first.focus();
  }

  // The road signs in the icon sprite are drawn with fixed fills, and a <use> copy of a symbol can't be reached from a
  // stylesheet: point each sign's fill at its token instead, through the element's style (allowed by the page's
  // Content-Security-Policy, which refuses style attributes written in the HTML). Each token's Default value is the
  // colour the sprite draws, so Default looks exactly as before.
  var SIGNS = [['i-sign-tested', 'rect', '--sg-sign-green'], ['i-sign-caution', 'rect', '--sg-sign-yellow'], ['i-sign-danger', 'path', '--sg-sign-red']];
  function signs() {
    for (var i = 0; i < SIGNS.length; i++) {
      var sym = document.getElementById(SIGNS[i][0]);
      var shape = sym && sym.querySelector(SIGNS[i][1]);
      if (shape && shape.style) shape.style.setProperty('fill', 'var(' + SIGNS[i][2] + ', ' + shape.getAttribute('fill') + ')');
    }
  }

  function start() {
    signs();
    var pill = document.getElementById('cv-pill');
    if (pill) {
      pill.setAttribute('data-cv-set', current().set);
      pill.addEventListener('click', function () { open(pill); });
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();

  // for the tests and for other scripts: the sets, the one in use, and choosing one
  window.SGColourVision = {
    KEY: KEY,
    SETS: SETS.slice(),
    current: current,
    choose: choose,
    reset: reset,
    open: open,
    close: close
  };
})();
