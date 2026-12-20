// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Leonida 3D map: the whole map, page and all (an ES module; the app's Teleport tab and savegarage.dev/map load this
// same folder unchanged). Everything it needs is in this folder and in the map data folder it is given.
//
// createMap3d(host, opts) -> Promise of a controller. opts:
//   dataBase  the map data folder ('map/'): leonida.json, world.bin.gz, map3d.json, places.json, places-vehicles.json,
//             gamemap.bin.gz, land.webp and (when opts.ground isn't given) ground.bin.gz
//   mode      'app' (Teleport here, Read found from my save, a click on the map places the teleport marker) or 'site'
//   art       the map art's base URL (the game's models and satellite picture), or a promise of it
//   tiles     the higher-detail tile set's base URL (ending in '/'), tried first; without it, or offline, the bundled
//             data does (data.js createTiles)
//   ground    the parsed ground grid (or a promise of it), when the host has it already
//   t         a translator t(english) -> text (default: the English as it is; the app's page translates what it shows)
//   credit    {panel, card}: HTML the host puts under the filters and on each place's card (the places' data credit)
//   on, onFilters(Set)  the categories shown at the start, and a call when they change (the host keeps them)
//   hash      true: read and write the view in the page address (#@x,y,dist,tilt,bearing&...)
//   linkBase  the address Copy link writes before the #... ('https://savegarage.dev/map')
//   onTeleport({x, y, z, level, id, title}) -> Promise of {ok, text}: Teleport here (app)
//   readFound() -> Promise of a Set of place ids the save has found (app)
//   onPick(x, y): a click on the map away from the places (app: the teleport marker); onSpot(id): a named spot's pin;
//   spots [{id, label, sub, x, y}]: named spots for the search (app)
//   storage   a prefix for this browser's saved settings ('sg-map3d')
// The controller: {el, mode, view(kind), zoom(f), centre(x, y, d), keepInView(x, y), where(), step(), setMarker(m),
//   setNow(p), setSpots(list), setFound(Set), found, select(id), resize(), redraw(), dispose(), project(x, y), places}
import {loadBase, loadGround, loadGameMap, loadMinimap, loadVehicles, createTiles, readArt, checkGlb, importAgain} from './data.js';
import {buildPlaces, placeText, floorLabel, INTERIOR_KIND, onLevel, counts, groupState, nextUnfound, exportFound, importFound,
  buildIndex, search, parseCoords, formatHash, parseHash, cluster, clampCam, flyAt, flyMs, ease, scaleBar, TILT, TIER,
  TELEPORT_LEVEL, LEVELS, FOUND_MODES} from './model.js';
import {iconSvg, atlas as makeAtlas} from './icons.js';

const HERE = new URL('.', import.meta.url).href;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const CLUSTER_DIST = 4500;                 // camera metres beyond which dense categories gather into counts
const DENSE = 120;                         // a category with this many places is dense
const CLUSTER_ALL = 9000;                  // further out than this, every category gathers
const CLUSTER_MIN = 80;                    // ... and nearer when more places than this are on the screen
const CLUSTER_NEAR = 700;                  // closer than this, every place is shown on its own
const LABEL_RANGE = {county: [4500, Infinity], town: [900, 32000], area: [500, 14000]};
const SIZES = {s: 24, m: 30, l: 38};
const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
const fmt = v => (Math.round(v * 10) / 10).toFixed(1).replace(/\.0$/, '');

// ---------------------------------------------------------------------------------------------------- small svgs
const SVG = {
  search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
  plus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  minus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/></svg>',
  home: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11l9-7 9 7M5 10v10h14V10"/></svg>',
  x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h9"/></svg>',
  link: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1"/></svg>',
  pin: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/></svg>',
  prev: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>',
  next: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>',
  menu: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>',
  layers: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/></svg>',
  help: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/></svg>',
  chev: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>',
  only: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/></svg>',
};

function ensureCss() {
  if (document.querySelector('link[data-lm3-css]')) return;
  const l = document.createElement('link');
  l.rel = 'stylesheet'; l.href = HERE + 'map3d.css'; l.dataset.lm3Css = '';
  document.head.append(l);
}

export function webglOK() {
  try { const c = document.createElement('canvas'); return !!c.getContext('webgl2'); } catch { return false; }
}

export async function createMap3d(host, opts = {}) {
  ensureCss();
  const app = opts.mode === 'app';
  const tr = opts.t || (s => s);
  const t = (s, ...a) => a.length ? tr(s).replace(/\{(\d+)\}/g, (_, i) => a[+i] ?? '') : tr(s);
  const nf = new Intl.NumberFormat(undefined);
  const KEY = (opts.storage || 'sg-map3d') + '/';
  const store = {
    get(k, d) { try { const v = localStorage.getItem(KEY + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem(KEY + k, JSON.stringify(v)); } catch { /* this page only */ } },
  };

  // ---------------------------------------------------------------------------------------------------- the shell
  const el = document.createElement('div');
  el.className = 'lm3';
  el.innerHTML = shellHTML();
  host.append(el);
  const $ = s => el.querySelector(s), $$ = s => [...el.querySelectorAll(s)];
  const stage = $('.lm3-stage'), tags = $('.lm3-tags'), marks = $('.lm3-marks'), live = $('.lm3-live');
  const say = text => { live.textContent = ''; requestAnimationFrame(() => { live.textContent = text; }); };
  $('.lm3-wait').hidden = false;

  function shellHTML() {
    const seg = (name, items, label) => `<div class="lm3-seg" role="group" aria-label="${esc(label)}">${items.map(([v, l]) => `<button type="button" data-${name}="${v}" aria-pressed="false">${esc(l)}</button>`).join('')}</div>`;
    return `
    <div class="lm3-top">
      ${seg('look', [['sat', t('Satellite')], ['map', t('Map')], ['night', t('Night')]], t('Map style'))}
      ${seg('dim', [['2d', '2D'], ['3d', '3D']], t('2D or 3D'))}
      <span class="lm3-grow"></span>
      <button type="button" class="lm3-icon" data-act="help" aria-label="${esc(t('How to use the map'))}" aria-expanded="false">${SVG.help}</button>
    </div>
    <div class="lm3-body">
      <div class="lm3-search" role="search">
        <span class="lm3-sicon">${SVG.search}</span>
        <input type="search" class="lm3-q" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="lm3-results" autocomplete="off" spellcheck="false"
          placeholder="${esc(t('Search places, categories or x y'))}" aria-label="${esc(t('Search the map'))}">
        <button type="button" class="lm3-icon lm3-menu" data-act="sheet" aria-label="${esc(t('Filters'))}">${SVG.layers}</button>
        <div class="lm3-results" id="lm3-results" role="listbox" hidden></div>
        <p class="lm3-vh lm3-scount" aria-live="polite"></p>
      </div>
      <aside class="lm3-panel" aria-label="${esc(t('Filters'))}" data-stop="peek">
        <button type="button" class="lm3-handle" data-act="sheet" aria-label="${esc(t('Show more or less of the list'))}"><span></span></button>
        <div class="lm3-pbody">
          <div class="lm3-prow lm3-phead">
            <span class="lm3-plabel">${esc(t('Show on the map'))}</span>
            <span class="lm3-shown" aria-live="polite"></span>
          </div>
          <div class="lm3-prow lm3-allrow">
            <button type="button" class="lm3-btn" data-act="all-on">${esc(t('Show all'))}</button>
            <button type="button" class="lm3-btn" data-act="all-off">${esc(t('Hide all'))}</button>
          </div>
          <div class="lm3-tree" role="tree" aria-label="${esc(t('Categories'))}"></div>
          <div class="lm3-prow lm3-foundrow">
            <span class="lm3-plabel">${esc(t('Places you found'))}</span>
            ${seg('found', FOUND_MODES.map(m => [m, {show: t('Show'), fade: t('Fade'), hide: t('Hide')}[m]]), t('Places you found'))}
          </div>
          <div class="lm3-pfoot">
            ${app ? `<button type="button" class="lm3-btn lm3-primary" data-act="read-found">${esc(t('Read found from my save'))}</button>` : ''}
            <div class="lm3-prow lm3-small">
              <button type="button" class="lm3-link" data-act="export">${esc(t('Save my progress to a file'))}</button>
              <label class="lm3-link lm3-file">${esc(t('Load progress from a file'))}<input type="file" accept="application/json,.json" data-act="import"></label>
              <button type="button" class="lm3-link" data-act="reset">${esc(t('Clear found'))}</button>
            </div>
            <p class="lm3-pnote" aria-live="polite"></p>
            <div class="lm3-credit"></div>
          </div>
        </div>
      </aside>
      <div class="lm3-stage" tabindex="0" role="application" aria-roledescription="${esc(t('map'))}" aria-label="${esc(t('Map of Leonida'))}" aria-describedby="lm3-keys">
        <div class="lm3-tags" aria-hidden="true" data-no-i18n></div>
        <div class="lm3-marks" aria-hidden="true"></div>
        <div class="lm3-wait" hidden><span class="lm3-spin"></span><span>${esc(t('Loading the map…'))}</span></div>
        <div class="lm3-status" aria-hidden="true"><span class="lm3-xy" data-no-i18n></span><span class="lm3-lvl"></span><span class="lm3-scale"><i></i><b data-no-i18n></b></span></div>
        <div class="lm3-picker" hidden role="listbox" aria-label="${esc(t('Places here'))}"></div>
        <p class="lm3-vh" id="lm3-keys">${esc(t('Drag to move the map. Right-drag or Ctrl-drag to turn and tilt it. Wheel or pinch to zoom. Keys: arrows move, plus and minus zoom, Q and E turn, R and F tilt, N faces north, T changes the tilt, H shows all of Leonida, 1 to 4 pick a level, slash searches.'))}</p>
      </div>
      <div class="lm3-rail" role="toolbar" aria-label="${esc(t('Map controls'))}" aria-orientation="vertical">
        <button type="button" class="lm3-compass" data-act="north" aria-label="${esc(t('Face north and look straight down'))}" title="${esc(t('Face north and look straight down'))} (N)">
          <svg viewBox="0 0 40 40" aria-hidden="true"><g class="lm3-needle"><path d="M20 5l5 15h-10z" class="n"/><path d="M20 35l-5-15h10z" class="s"/></g><text x="20" y="13.5">N</text></svg></button>
        ${seg('dim2', [['2d', '2D'], ['3d', '3D']], t('2D or 3D'))}
        <div class="lm3-tilts" role="group" aria-label="${esc(t('Tilt'))}"><span class="lm3-rcap" aria-hidden="true">${esc(t('Tilt'))}</span>
          <button type="button" data-tilt="top" title="${esc(t('Straight down'))} (T)">${esc(t('Top'))}</button>
          <button type="button" data-tilt="map" title="${esc(t('Tilted'))} (T)">45°</button>
          <button type="button" data-tilt="low" title="${esc(t('Low'))} (T)">70°</button>
        </div>
        <div class="lm3-levels" role="group" aria-label="${esc(t('Level'))}"><span class="lm3-rcap" aria-hidden="true">${esc(t('Level'))}</span>
          ${LEVELS.map((l, i) => `<button type="button" data-level="${l}" aria-pressed="${l === 'all'}" title="${esc(levelName(l))} (${i + 1})">${esc(levelName(l))}</button>`).join('')}
          <button type="button" class="lm3-floorbtn" data-act="floors" aria-expanded="false" hidden>${esc(t('Floors'))}</button>
          <div class="lm3-floors" role="group" hidden></div>
        </div>
        <div class="lm3-zoom">
          <button type="button" data-act="zin" aria-label="${esc(t('Zoom in'))}" title="${esc(t('Zoom in'))} (+)">${SVG.plus}</button>
          <button type="button" data-act="zout" aria-label="${esc(t('Zoom out'))}" title="${esc(t('Zoom out'))} (-)">${SVG.minus}</button>
        </div>
        <button type="button" class="lm3-home" data-act="home" aria-label="${esc(t('All of Leonida'))}" title="${esc(t('All of Leonida'))} (H)">${SVG.home}</button>
      </div>
      <section class="lm3-card" hidden aria-live="polite"></section>
      <div class="lm3-help" hidden role="dialog" aria-label="${esc(t('How to use the map'))}"></div>
    </div>
    <p class="lm3-vh lm3-live" role="status" aria-live="polite"></p>`;
  }
  function levelName(l) { return {all: t('All'), above: t('Above'), street: t('Street'), below: t('Below')}[l] || l; }

  // ------------------------------------------------------------------------------------------------------ the data
  let B, PL, A, index, engine, states, scene3 = null, flat2 = null, art = null;
  // the 3D code (and three.js) on its way while the data comes, rather than after it
  if (store.get('view', {}).is3d !== false && webglOK()) importAgain('./scene.js').catch(() => {});
  try {
    B = await loadBase(opts.dataBase || 'map/', {ground: opts.ground});
  } catch (e) {
    $('.lm3-wait').innerHTML = `<span>${esc(t('The map couldn’t be loaded.'))}</span>`;
    throw e;
  }
  const META_CATS = B.places.cats;
  const allCats = META_CATS.map(c => c.id);
  // shown at first: only where the save loads in (and the marker), a calm map; every category and the named spots are
  // a click away in the list (the settings' keys changed in 1.57.0, so an older busier choice doesn't come back)
  let on = new Set((opts.on ? [...opts.on] : store.get('on2', null)) || []);
  for (const id of store.get('extras2', ['_now'])) on.add(id);
  let found = new Set(store.get('found', []));
  let foundMode = FOUND_MODES.includes(store.get('foundMode', 'show')) ? store.get('foundMode', 'show') : 'show';
  const saved = store.get('view', {});
  let look = {style: saved.style === 'map' ? 'map' : 'sat', night: saved.style === 'map' && !!saved.night};
  let is3d = saved.is3d !== false;
  let level = 'all', sel = null, point = null, sizeKey = SIZES[saved.size] ? saved.size : 'm', names = saved.names !== false;
  let pin = null, nowP = null, spots = [], clusters = [], flash = null, floorsNear = null;
  const box = [B.grid.x0 - 2000, B.grid.y1 - B.grid.rows * B.grid.size - 2000, B.grid.x0 + B.grid.cols * B.grid.size + 2000, B.grid.y1 + 2000];
  const home = () => ({x: B.grid.x0 + B.grid.cols * B.grid.size / 2 + 400, y: B.grid.y1 - B.grid.rows * B.grid.size / 2 - 300, dist: 21000, tilt: is3d ? 38 : 0, bearing: 0});
  let cam = saved.cam && Number.isFinite(saved.cam.x) ? {...saved.cam} : home();
  if (!is3d) { cam.tilt = 0; cam.bearing = 0; }

  function rebuildPlaces() {
    const selId = sel !== null ? PL?.ids[sel] : null;
    PL = buildPlaces(B.places, B.vehicles, B.m3);
    A = makeAtlas(PL.cats);
    index = buildIndex(PL, B.meta, (spots || []).map(s => ({kind: 'spot', key: 's:' + s.id, label: s.label, sub: s.sub, x: s.x, y: s.y, id: s.id})));
    states = new Float32Array(4 * PL.n);
    for (const e of [scene3, flat2]) e?.setPlaces(PL, A, states);
    sel = selId !== null && PL.byId.has(selId) ? PL.byId.get(selId) : null;
  }
  rebuildPlaces();
  if (opts.credit?.panel) $('.lm3-credit').innerHTML = opts.credit.panel;

  // ------------------------------------------------------------------------------------------------- the renderer
  // opts.art: the map art's address, or a promise of it (the host may still be asking where its assets are)
  const artP = Promise.resolve(opts.art).then(u => u ? readArt(u, B.grid, m => console.info(m)) : null).catch(e => { console.warn('Map: the map art', e); return null; });
  const tiles = createTiles(B, {remote: opts.tiles || null, ground: true, loadGround: () => loadGround(B), log: m => console.info(m)});
  states = new Float32Array(4 * PL.n);
  // two renderers over one camera, one set of places and one look: the 3D scene (scene.js, where WebGL works) and the
  // 2D map (flat.js); only the one in use draws
  const common = {onFrame, onRest, onLost, tiles, nearArt: opts.nearArt, loadGameMap: () => loadGameMap(B), loadMinimap: () => loadMinimap(B), size: () => SIZES[sizeKey], checkGlb, log: m => console.info(m)};
  const gl = webglOK();
  async function get3d() {
    if (scene3 || !gl) return scene3;
    try {
      const m = await importAgain('./scene.js');
      scene3 = await m.createScene(stage, B, {...common, look});
      scene3.setPlaces(PL, A, states); scene3.setArt(art); scene3.setLevel(level);
    } catch (e) { console.warn('Map: 3D is unavailable, showing the 2D map', e); scene3 = null; }
    return scene3;
  }
  async function get2d() {
    if (!flat2) {
      const f = await importAgain('./flat.js');
      flat2 = f.createFlat(stage, B, common);
      flat2.setPlaces(PL, A, states); flat2.setLook(look); flat2.setArt(art); flat2.setLevel(level);
    }
    return flat2;
  }
  function use(e) {
    for (const x of [scene3, flat2]) if (x && x !== e) x.setActive(false);
    engine = e;
    e.setActive(true);
  }
  if (is3d && gl) await get3d();
  if (!scene3) is3d = false;
  use(is3d ? scene3 : await get2d());
  el.classList.toggle('is-flat-only', !gl);
  if (!gl) for (const b of $$('[data-dim="3d"], [data-dim2="3d"]')) b.title = t('This browser can’t show 3D maps, so only the 2D map is offered.');
  $('.lm3-wait').hidden = true;
  artP.then(a => { art = a; for (const e of [scene3, flat2]) e?.setArt(a); el.classList.toggle('has-art', !!a); applyCam({...cam}); });
  async function onLost() {
    say(t('3D stopped working in this browser, so the 2D map is shown.'));
    scene3?.dispose(); scene3 = null;
    el.classList.add('is-flat-only');
    is3d = false;
    use(await get2d());
    applyCam(cam); updateStates(); syncUI();
  }

  // ------------------------------------------------------------------------------------------------- the place labels
  const rank = {town: 0, county: 1, area: 2};
  let labelBoxes = [];
  const labels = [...(B.meta.places || [])].sort((a, b) => (rank[a.kind] ?? 3) - (rank[b.kind] ?? 3)).map(a => {
    const s = document.createElement('span');
    s.className = 'lm3-place k-' + a.kind;
    s.textContent = a.name;
    s.hidden = true;
    tags.append(s);
    return {el: s, a, w: 0, h: 0, on: false};
  });
  // where each label goes: on its place, or just above, below, right or left of it, whichever covers the fewest
  // markers (a count bubble counts for four), chosen when the camera rests (so labels don't jump while it moves); the
  // markers a label still covers are drawn faint under it (dimUnder)
  const CANDS = [[0, 0], [0, -1], [0, 1], [1, 0], [-1, 0]];
  let dimUnder = new Set();
  function candBox(L, x, y, k) {
    const [cx, cy] = CANDS[k], ox = cx * (L.w / 2 + 14), oy = cy * (L.h + 10);
    return [x + ox - L.w / 2 - 4, y + oy - L.h / 2 - 3, x + ox + L.w / 2 + 4, y + oy + L.h / 2 + 3, ox, oy];
  }
  function markPoints() {                              // the markers on screen now: [sx, sy, weight, place or -1]
    const pts = [];
    if (!PL || !states) return pts;
    for (let g = 0; g < PL.n; g++) {
      if (states[4 * g] <= 0 || hidden[g]) continue;
      const [sx, sy, vis] = engine.project(PL.x[g], PL.y[g], PL.z[g]);
      if (vis) pts.push([sx, sy - 12, 1, g]);          // a pin's head sits above its point
    }
    clusters.forEach(c => { const [sx, sy, vis] = engine.project(c.x, c.y, c.z); if (vis) pts.push([sx, sy, 4, -1]); });
    if (on.has('_spots')) spots.forEach((sp, i) => { const [sx, sy, vis] = engine.project(sp.x, sp.y, sp.z); if (vis) pts.push([sx, sy, 1, -2 - i]); });
    if (pin) { const [sx, sy, vis] = engine.project(pin.x, pin.y, pin.z); if (vis) pts.push([sx, sy - 18, 6, -1]); }
    if (nowP && on.has('_now')) { const [sx, sy, vis] = engine.project(nowP.x, nowP.y, nowP.z); if (vis) pts.push([sx, sy, 4, -1]); }
    return pts;
  }
  function layoutLabels(w, h, choose) {
    const taken = [], pts = choose ? markPoints() : null, under = new Set();
    const sr = $('.lm3-status').getBoundingClientRect(), st = stage.getBoundingClientRect();   // never under the scale box
    if (sr.width) taken.push([sr.left - st.left - 4, sr.top - st.top - 4, sr.right - st.left + 4, sr.bottom - st.top + 4]);
    labelBoxes = taken;
    for (const L of labels) {
      const [lo, hi] = LABEL_RANGE[L.a.kind] || [0, Infinity];
      let on2 = names && cam.dist >= lo && cam.dist <= hi, x = 0, y = 0, vis = false;
      if (on2) { [x, y, vis] = engine.project(L.a.x, L.a.y, engine.heightAt(L.a.x, L.a.y) + 30); on2 = vis; }
      if (on2) {
        if (!L.w) { L.el.hidden = false; L.w = L.el.offsetWidth; L.h = L.el.offsetHeight; L.on = true; }
        const free = b => b[0] >= 0 && b[2] <= w && b[1] >= 0 && b[3] <= h && !taken.some(t2 => b[0] < t2[2] && b[2] > t2[0] && b[1] < t2[3] && b[3] > t2[1]);
        if (choose) {
          let best = -1, bestScore = Infinity;
          for (let k = 0; k < CANDS.length; k++) {
            const b = candBox(L, x, y, k);
            if (!free(b)) continue;
            let sc = k ? 0.5 : 0;                        // on the place itself unless that covers something
            for (const p of pts) if (p[0] > b[0] - 6 && p[0] < b[2] + 6 && p[1] > b[1] - 6 && p[1] < b[3] + 6) sc += p[2];
            if (sc < bestScore - 0.01) { bestScore = sc; best = k; }
          }
          L.cand = best < 0 ? 0 : best;
        }
        const bx = candBox(L, x, y, L.cand || 0);
        on2 = free(bx);
        if (on2) {
          taken.push(bx);
          L.el.style.transform = `translate(${(x + bx[4]).toFixed(1)}px, ${(y + bx[5]).toFixed(1)}px) translate(-50%, -50%)`;
          if (choose) for (const p of pts) if (p[3] !== -1 && p[0] > bx[0] - 4 && p[0] < bx[2] + 4 && p[1] > bx[1] - 4 && p[1] < bx[3] + 4) under.add(p[3]);
        }
      }
      if (on2 !== L.on) { L.el.hidden = !on2; L.on = on2; }
    }
    if (choose) spotEls.forEach((e, i) => e.classList.toggle('is-under', under.has(-2 - i)));
    if (choose && (under.size !== dimUnder.size || [...under].some(g => !dimUnder.has(g)))) { dimUnder = under; updateStates(); }
  }

  // -------------------------------------------------------------------------------- the marks over the map (DOM)
  const mk = cls => { const d = document.createElement('span'); d.className = cls; d.hidden = true; marks.append(d); return d; };
  const pinEl = mk('lm3-tpin'), nowEl = mk('lm3-tnow'), pointEl = mk('lm3-point');
  let spotEls = [], clusterEls = [];
  function placeMark(e, x, y, z) {
    const [sx, sy, vis] = engine.project(x, y, z);
    e.hidden = !vis;
    if (vis) e.style.transform = `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px)`;
  }
  function onFrame(choose) {
    const r = stage.getBoundingClientRect();
    layoutLabels(r.width, r.height, choose === true);
    pinEl.hidden = !pin; if (pin) { placeMark(pinEl, pin.x, pin.y, pin.z); pinEl.classList.toggle('is-bad', !!pin.bad); }
    nowEl.hidden = !nowP || !on.has('_now'); if (!nowEl.hidden) placeMark(nowEl, nowP.x, nowP.y, nowP.z);
    pointEl.hidden = !point; if (point) placeMark(pointEl, point.x, point.y, point.z);
    const spotsOn = on.has('_spots');
    spotEls.forEach((e, i) => { if (spotsOn) placeMark(e, spots[i].x, spots[i].y, spots[i].z); else e.hidden = true; });
    clusterEls.forEach((e, i) => {                     // a count never sits on a place name
      const c = clusters[i];
      if (!c) return;
      placeMark(e, c.x, c.y, c.z);
      if (e.hidden) return;
      const [sx, sy] = engine.project(c.x, c.y, c.z);
      if (labelBoxes.some(b => sx + 16 > b[0] && sx - 16 < b[2] && sy + 16 > b[1] && sy - 16 < b[3])) e.hidden = true;
    });
    compass();
    scaleLine();
  }
  function onRest() {
    recluster();
    onFrame(true);
    floorsCheck();
    writeHash();
    store.set('view', {cam, style: look.style, night: look.night, is3d, size: sizeKey, names});
  }

  // -------------------------------------------------------------------------------------- what each place looks like
  // states (4 per place): scale (0 hidden), alpha, badge (0 none, 1 found, 2 up, 3 down), selected
  const dense = new Set(META_CATS.filter(c => c.n >= DENSE || c.group === 'spawns').map(c => c.id));
  let hidden = new Uint8Array(PL.n);                    // gathered into a cluster
  function updateStates() {
    if (hidden.length !== PL.n) hidden = new Uint8Array(PL.n);
    const far = cam.dist > 12000 ? 0.62 : cam.dist > 5000 ? 0.72 : cam.dist > 1800 ? 0.84 : 1;
    const relTier = g => {                              // the place's tier against the active level, for its chevron
      if (typeof level === 'object') return PL.inner[g] === level.inner ? (PL.floor[g] > level.floor ? 2 : 3) : PL.tier[g] === TIER.above ? 2 : 3;
      const order = {above: 2, street: 1, below: 0}, mine = PL.tier[g] === TIER.above ? 2 : PL.tier[g] === TIER.below ? 0 : 1;
      return mine > order[level] ? 2 : 3;
    };
    for (let g = 0; g < PL.n; g++) {
      const c = PL.cats[PL.cat[g]], isOn = on.has(c.id), f = found.has(PL.ids[g]), s = 4 * g;
      let scale = 0, alpha = 1, badge = 0;
      if (isOn && !(f && foundMode === 'hide') && !hidden[g]) {
        const lv = onLevel(PL, g, level);
        scale = (lv ? 1 : 0.7) * far; alpha = lv ? 1 : 0.35;
        if (f && foundMode === 'fade') alpha *= 0.4;
        if (dimUnder.has(g)) { alpha *= 0.3; scale *= 0.8; }
        badge = f ? 1 : lv ? 0 : relTier(g);
        if (flash === c.id) scale *= 1.3;
      }
      if (g === sel) { scale = Math.max(scale, 1); alpha = 1; }
      states[s] = scale; states[s + 1] = alpha; states[s + 2] = badge; states[s + 3] = g === sel ? 1 : 0;
    }
    engine.updatePlaces(SIZES[sizeKey]);
    if (engine !== scene3) scene3?.updatePlaces(SIZES[sizeKey]);
  }
  // many places on the screen: a count per screen cell instead of hundreds of icons. Far out every category gathers;
  // nearer, the dense ones always and the rest when the screen holds more than CLUSTER_MIN; close in (CLUSTER_NEAR)
  // nothing does. The cell is smaller nearer in, so the counts split up as the camera comes down.
  function recluster() {
    const was = hidden.some(v => v);
    hidden.fill(0);
    for (const e of clusterEls) e.remove();
    clusterEls = []; clusters = [];
    if (cam.dist > CLUSTER_NEAR) {
      const pts = [];
      let busy = 0;
      for (let g = 0; g < PL.n; g++) if (on.has(PL.cats[PL.cat[g]].id) && engine.project(PL.x[g], PL.y[g], PL.z[g])[2]) busy++;
      const every = cam.dist >= CLUSTER_ALL || busy > CLUSTER_MIN;
      for (let g = 0; g < PL.n; g++) {
        const c = PL.cats[PL.cat[g]];
        if ((!dense.has(c.id) && !every) || !on.has(c.id) || g === sel || (foundMode === 'hide' && found.has(PL.ids[g]))) continue;
        const [sx, sy, vis] = engine.project(PL.x[g], PL.y[g], PL.z[g]);
        if (vis) pts.push({sx, sy, g});
      }
      const cellPx = cam.dist > CLUSTER_DIST ? 84 : 64;
      for (const c of pts.length < CLUSTER_MIN / 2 ? [] : cluster(pts, cellPx)) {
        if (c.n < 4) continue;
        for (const g of c.members) hidden[g] = 1;
        let x = 0, y = 0, z = 0;
        for (const g of c.members) { x += PL.x[g]; y += PL.y[g]; z += PL.z[g]; }
        const k = {x: x / c.n, y: y / c.n, z: z / c.n, n: c.n, members: c.members};
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'lm3-cluster' + (c.n >= 200 ? ' k-huge' : c.n >= 40 ? ' k-big' : ''); b.tabIndex = -1;
        b.textContent = c.n > 999 ? Math.round(c.n / 100) / 10 + 'k' : String(c.n);
        b.setAttribute('aria-label', t('{0} places here. Zoom in to see them.', c.n));
        b.addEventListener('click', e => { e.stopPropagation(); zoomTo(k.members); });
        marks.append(b);
        clusterEls.push(b); clusters.push(k);
      }
    }
    if (was || clusters.length) updateStates();
    onFrame();
  }
  function zoomTo(members) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const g of members) { x0 = Math.min(x0, PL.x[g]); x1 = Math.max(x1, PL.x[g]); y0 = Math.min(y0, PL.y[g]); y1 = Math.max(y1, PL.y[g]); }
    const span = Math.max(x1 - x0, y1 - y0, 400) * 1.3;
    fly({x: (x0 + x1) / 2, y: (y0 + y1) / 2, dist: Math.min(CLUSTER_DIST * 0.9, span * 1.6)});
  }

  // ------------------------------------------------------------------------------------------------------ the camera
  let anim = 0, rest2d = 0;
  // the closest the camera may come: where the map art's picture is still sharp (2D: about 0.8 m a screen pixel) and,
  // in 3D, where the game's low-detail models still look right
  function minDist() {
    if (look.style !== 'sat' || !art) return 0;
    if (!is3d || engine.kind === '2d') return art.sat ? 0.8 * stage.clientHeight / (2 * Math.tan(20 * Math.PI / 180)) : 0;
    return 1600;
  }
  function applyCam(c) {
    if (!is3d || engine.kind === '2d') { c.tilt = 0; c.bearing = 0; }
    c.dist = Math.max(c.dist, minDist());
    if (is3d && look.style === 'sat' && art) c.tilt = Math.min(c.tilt, 58);
    cam = engine.setCam(clampCam(c, box, c.tilt > TILT.max && c.dist < 2500));
    if (engine.kind === '2d') { clearTimeout(rest2d); rest2d = setTimeout(onRest, 160); }   // the 2D map has no rest call of its own
  }
  function fly(to, ms) {
    cancelAnimationFrame(anim);
    const a = {...cam}, b = clampCam({...a, ...to}, box, (to.tilt ?? a.tilt) > TILT.max);
    if (!is3d || engine.kind === '2d') { b.tilt = 0; b.bearing = 0; }
    if (reduceMotion()) { applyCam(b); return; }
    const t0 = performance.now(), dur = ms ?? flyMs(a, b);
    const step = () => {
      const e = Math.min(1, (performance.now() - t0) / dur);
      applyCam(flyAt(a, b, ease(e)));
      if (e < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  }
  const stop = () => cancelAnimationFrame(anim);
  function compass() {
    const n = $('.lm3-needle'), c = $('.lm3-compass');
    n.style.transform = `rotate(${-cam.bearing}deg)`;
    c.style.transform = `scaleY(${Math.cos(cam.tilt * Math.PI / 180) * 0.4 + 0.6})`;
    c.classList.toggle('is-turned', cam.bearing > 0.5 && cam.bearing < 359.5 || cam.tilt > 0.5);
    for (const b of $$('[data-tilt]')) { const v = TILT[b.dataset.tilt]; b.setAttribute('aria-pressed', String(Math.abs(cam.tilt - v) < 3)); }
  }
  function scaleLine() {
    const s = scaleBar(engine.mpp * (is3d ? 1 / Math.max(0.35, Math.cos(cam.tilt * Math.PI / 180)) ** 0 : 1));
    $('.lm3-scale i').style.width = s.px.toFixed(0) + 'px';
    $('.lm3-scale b').textContent = s.label;
  }

  // ------------------------------------------------------------------------------------------------- pointer input
  const ptrs = new Map();
  let drag = null, downAt = null, moved = false, lastTap = 0;
  const local = e => { const r = stage.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  stage.addEventListener('contextmenu', e => e.preventDefault());
  stage.addEventListener('pointerdown', e => {
    if (e.target.closest('.lm3-cluster, .lm3-picker, .lm3-tspot')) return;
    stop();
    stage.setPointerCapture?.(e.pointerId);
    const [px, py] = local(e);
    ptrs.set(e.pointerId, {x: px, y: py});
    moved = false;
    downAt = {px, py, t: performance.now(), button: e.button, type: e.pointerType};
    if (ptrs.size === 1) {
      const rot = e.button === 2 || e.ctrlKey || e.metaKey, tilt = e.shiftKey;
      drag = rot || tilt ? {mode: rot ? 'rotate' : 'tilt', px, py, cam: {...cam}} : {mode: 'pan', grab: engine.pickGround(px, py) || engine.pickPlane(px, py), cam: {...cam}};
    } else if (ptrs.size === 2) {
      const [a, b] = [...ptrs.values()];
      drag = {mode: 'touch', a: {...a}, b: {...b}, cam: {...cam}, mid: engine.pickPlane((a.x + b.x) / 2, (a.y + b.y) / 2) };
    }
  });
  stage.addEventListener('pointermove', e => {
    const [px, py] = local(e);
    if (!ptrs.has(e.pointerId)) { hover(px, py); return; }
    ptrs.set(e.pointerId, {x: px, y: py});
    if (downAt && Math.hypot(px - downAt.px, py - downAt.py) > 5) moved = true;
    if (!drag || !moved) return;
    if (drag.mode === 'pan' && drag.grab) {
      const p = engine.pickPlane(px, py, drag.grab.z);
      if (p) applyCam({...cam, x: cam.x + drag.grab.x - p.x, y: cam.y + drag.grab.y - p.y});
    } else if (drag.mode === 'rotate' || drag.mode === 'tilt') {
      if (!is3d) return;
      const dx = px - drag.px, dy = py - drag.py;
      applyCam({...cam, bearing: drag.mode === 'rotate' ? drag.cam.bearing - dx * 0.3 : cam.bearing, tilt: drag.cam.tilt + dy * 0.25});
    } else if (drag.mode === 'touch' && ptrs.size === 2) {
      const [a, b] = [...ptrs.values()];
      const d0 = Math.hypot(drag.b.x - drag.a.x, drag.b.y - drag.a.y), d1 = Math.hypot(b.x - a.x, b.y - a.y);
      const ang0 = Math.atan2(drag.b.y - drag.a.y, drag.b.x - drag.a.x), ang1 = Math.atan2(b.y - a.y, b.x - a.x);
      const dyA = a.y - drag.a.y, dyB = b.y - drag.b.y;
      const c = {...drag.cam};
      const sameWay = Math.sign(dyA) === Math.sign(dyB) && Math.abs(dyA) > 8 && Math.abs(dyB) > 8 && Math.abs(d1 - d0) < 30;
      if (sameWay && is3d) c.tilt = drag.cam.tilt - (dyA + dyB) / 2 * 0.3;
      else {
        c.dist = drag.cam.dist * d0 / Math.max(1, d1);
        if (is3d) c.bearing = drag.cam.bearing - (ang1 - ang0) * 180 / Math.PI;
        applyCam(c);
        const mid = engine.pickPlane((a.x + b.x) / 2, (a.y + b.y) / 2, drag.mid?.z ?? 0);
        if (mid && drag.mid) { c.x = cam.x + drag.mid.x - mid.x; c.y = cam.y + drag.mid.y - mid.y; }
      }
      applyCam(c);
    }
  });
  const up = e => {
    if (!ptrs.has(e.pointerId)) return;
    ptrs.delete(e.pointerId);
    if (e.type === 'pointerup' && downAt && !moved && !ptrs.size && performance.now() - downAt.t < 700 && (downAt.type !== 'mouse' || downAt.button === 0)) {
      const [px, py] = local(e), now = performance.now();
      if (now - lastTap < 320 && downAt.type !== 'mouse') zoomAt(2, px, py); else tap(px, py, downAt.type);
      lastTap = now;
    }
    if (ptrs.size === 1) { const [p] = [...ptrs.values()]; drag = {mode: 'pan', grab: engine.pickPlane(p.x, p.y), cam: {...cam}}; }
    else if (!ptrs.size) { drag = null; downAt = null; }
  };
  stage.addEventListener('pointerup', up);
  stage.addEventListener('pointercancel', up);
  stage.addEventListener('dblclick', e => { const [px, py] = local(e); zoomAt(e.shiftKey ? 0.5 : 2, px, py); });
  stage.addEventListener('wheel', e => {
    e.preventDefault();
    stop();
    const [px, py] = local(e);
    zoomAt(Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.0016)), px, py);
  }, {passive: false});
  function zoomAt(f, px, py) {
    const p0 = px === undefined ? null : engine.pickGround(px, py);
    const c = {...cam, dist: cam.dist / f};
    applyCam(c);
    if (p0) {
      const p1 = engine.pickPlane(px, py, p0.z);
      if (p1) applyCam({...cam, x: cam.x + p0.x - p1.x, y: cam.y + p0.y - p1.y});
    }
  }

  // the places within reach of a pixel, nearest first
  function near(px, py, r) {
    const out = [];
    for (let g = 0; g < PL.n; g++) {
      if (states[4 * g] <= 0) continue;
      const [sx, sy, vis] = engine.project(PL.x[g], PL.y[g], PL.z[g]);
      if (!vis) continue;
      const size = SIZES[sizeKey] * states[4 * g];
      const d = Math.hypot(sx - px, sy - size * 0.55 - py);   // the badge sits above the place
      if (d < r + size * 0.3) out.push([d, g]);
    }
    return out.sort((a, b) => a[0] - b[0]);
  }
  function tap(px, py, type) {
    $('.lm3-picker').hidden = true;
    const hits = near(px, py, type === 'mouse' ? 10 : 18);
    if (hits.length > 1 && hits[1][0] - hits[0][0] < 6) return picker(hits.slice(0, 8).map(h => h[1]), px, py);
    if (hits.length) return choose(hits[0][1], {fly: false});
    const p = engine.pickGround(px, py);
    if (!p) return;
    if (app && opts.onPick) { closeCard(); opts.onPick(p.x, p.y); return; }
    showPoint(p);
  }
  // several places under one tap: a small list to pick from
  function picker(list, px, py) {
    const pk = $('.lm3-picker');
    pk.innerHTML = list.map(g => { const x = placeText(PL, g); return `<button type="button" role="option" data-g="${g}">${iconSvg(x.cat, 18)}<span data-no-i18n>${esc(x.title)}</span></button>`; }).join('');
    pk.hidden = false;
    const r = stage.getBoundingClientRect();
    pk.style.left = Math.min(px + 8, r.width - 240) + 'px'; pk.style.top = Math.min(py + 8, r.height - 40 * list.length - 16) + 'px';
    pk.querySelector('button')?.focus();
  }
  let hoverRaf = 0;
  function hover(px, py) {
    if (hoverRaf) return;
    hoverRaf = requestAnimationFrame(() => {
      hoverRaf = 0;
      const p = engine.pickGround(px, py);
      if (!p) { $('.lm3-xy').textContent = ''; $('.lm3-lvl').textContent = ''; return; }
      const z = p.z;
      $('.lm3-xy').textContent = `x ${Math.round(p.x)}  y ${Math.round(p.y)}  z ${fmt(z)}`;
      const c = engine.cell?.(p.x, p.y);
      $('.lm3-lvl').textContent = !c ? '' : c.water ? t('Water') : c.none ? '' : c.high !== null && c.low !== null ? t('Street, with levels above and below') : c.high !== null ? t('Street, with a level above') : c.low !== null ? t('Street, with a level below') : t('Street');
      const h = near(px, py, 8);
      stage.classList.toggle('is-over', h.length > 0);
      stage.title = h.length ? placeText(PL, h[0][1]).title : '';
    });
  }

  // ------------------------------------------------------------------------------------------------------- the keys
  el.addEventListener('keydown', e => {
    const inField = e.target.matches('input, textarea, select');
    if (e.key === 'Escape') {
      if (!$('.lm3-help').hidden) { toggleHelp(false); e.preventDefault(); return; }
      if (!$('.lm3-picker').hidden) { $('.lm3-picker').hidden = true; stage.focus(); e.preventDefault(); return; }
      if (!$('.lm3-results').hidden) { closeResults(); e.preventDefault(); return; }
      if (sel !== null || point) { closeCard(); stage.focus(); e.preventDefault(); return; }
      if ($('.lm3-panel').dataset.stop !== 'peek' && narrow()) { sheet('peek'); e.preventDefault(); }
      return;
    }
    if (inField || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.target.closest('.lm3-card, .lm3-panel, .lm3-results') && !['/', '[', ']'].includes(e.key)) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key, far = e.shiftKey ? 4 : 1, stepM = cam.dist * 0.12 * far;
    const b = cam.bearing * Math.PI / 180, move = (fx, fy) => { stop(); applyCam({...cam, x: cam.x + (fx * Math.cos(b) + fy * Math.sin(b)) * stepM, y: cam.y + (-fx * Math.sin(b) + fy * Math.cos(b)) * stepM}); };
    const act = {
      ArrowLeft: () => move(-1, 0), a: () => move(-1, 0), ArrowRight: () => move(1, 0), d: () => move(1, 0),
      ArrowUp: () => move(0, 1), w: () => move(0, 1), ArrowDown: () => move(0, -1), s: () => move(0, -1),
      '+': () => zoomAt(1.5), '=': () => zoomAt(1.5), '-': () => zoomAt(1 / 1.5), _: () => zoomAt(1 / 1.5),
      q: () => is3d && applyCam({...cam, bearing: cam.bearing - 15}), e: () => is3d && applyCam({...cam, bearing: cam.bearing + 15}),
      r: () => is3d && applyCam({...cam, tilt: cam.tilt + 7}), f: () => (sel !== null ? toggleFound(sel) : is3d && applyCam({...cam, tilt: cam.tilt - 7})),
      n: () => fly({bearing: 0, tilt: 0}), t: () => cycleTilt(), h: () => fly(home()),
      1: () => setLevel('all'), 2: () => setLevel('above'), 3: () => setLevel('street'), 4: () => setLevel('below'),
      '/': () => { $('.lm3-q').focus(); }, ']': () => stepUnfound(1), '[': () => stepUnfound(-1),
      Enter: () => { if (app && opts.onPick && e.target === stage) opts.onPick(cam.x, cam.y); },
    }[k];
    if (act) { e.preventDefault(); act(); }
  });
  function cycleTilt() {
    if (!is3d) { setDim(true); return; }
    const order = ['top', 'map', 'low'], cur = order.findIndex(k => Math.abs(cam.tilt - TILT[k]) < 3);
    fly({tilt: TILT[order[(cur + 1) % 3]]}, 400);
  }

  // -------------------------------------------------------------------------------------------------------- levels
  function setLevel(lv, quiet) {
    level = lv;
    for (const e of [scene3, flat2]) e?.setLevel(lv);
    updateStates();
    syncUI();
    if (!quiet) say(typeof lv === 'object' ? floorText(lv.inner, lv.floor) : t('Level: {0}', levelName(lv)));
    writeHash();
  }
  function floorText(i, f) {
    const b = PL.interiors[i];
    if (!b) return '';
    const L = floorLabel(b, f);
    return (L.n === null ? t(L.key) : t(L.key, L.n)) + ', ' + t('{0} of {1}', f + 1, b[6]);
  }
  // the floor picker: shown when an interior with floors fills a good part of the screen
  function floorsCheck() {
    let best = null;
    if (is3d && cam.dist < 1800) {
      const r = stage.getBoundingClientRect(), minPx = 0.15 * Math.min(r.width, r.height), I = PL.interiors;
      for (let i = 0; i < I.length; i++) {
        const b = I[i];
        if (b[6] < (B.m3.floorsMin || 2)) continue;
        const cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2;
        if (Math.abs(cx - cam.x) > 900 || Math.abs(cy - cam.y) > 900) continue;
        const size = Math.max(b[2] - b[0], b[3] - b[1]) / engine.mpp;
        if (size < minPx) continue;
        const d = Math.hypot(cx - cam.x, cy - cam.y);
        if (!best || d < best.d) best = {i, d};
      }
    }
    if (typeof level === 'object') best = {i: level.inner};
    const fb = $('.lm3-floorbtn'), fl = $('.lm3-floors');
    floorsNear = best ? best.i : null;
    fb.hidden = floorsNear === null;
    if (floorsNear === null) { fl.hidden = true; fb.setAttribute('aria-expanded', 'false'); return; }
    const b = PL.interiors[floorsNear], items = [];
    for (let f = b[6] - 1; f >= 0; f--) {
      const L = floorLabel(b, f), label = L.n === null ? t(L.key) : t(L.key, L.n);
      items.push(`<button type="button" data-floor="${f}" aria-pressed="${typeof level === 'object' && level.inner === floorsNear && level.floor === f}">${esc(label)}</button>`);
    }
    fl.innerHTML = `<p class="lm3-ftitle"><span>${esc(t(INTERIOR_KIND[b[8]] || 'Interior'))}</span></p>` + items.join('');
  }

  // ------------------------------------------------------------------------------------------------- filters (tree)
  // the host's own marks are categories too (app: the named spots, and where the save loads in now), so every mark
  // on the map is in the list and obeys Show all and Hide all; only the teleport marker itself always shows
  const EXTRA = {spots: '_spots', now: '_now'};
  function extraCats() {
    const out = [];
    if (spots.length) out.push({id: EXTRA.spots, name: t('Named spots'), n: spots.length, color: '#f6c945', icon: 'pin', own: true});
    if (nowP) out.push({id: EXTRA.now, name: t('Where the save loads in now'), n: 1, color: '#10c8b8', icon: 'pin', own: true});
    return out;
  }
  const metaCat = id => META_CATS.find(c => c.id === id) || extraCats().find(c => c.id === id);
  function allGroups() {
    const ex = extraCats();
    return ex.length ? [...B.places.groups, {id: '_tp', name: 'Teleport', cats: ex.map(c => c.id)}] : B.places.groups;
  }
  function tree() {
    const C = counts(PL, found);
    const open = store.get('open', {});
    $('.lm3-tree').innerHTML = allGroups().map(gr => {
      const st = groupState(gr, on), gc = C.group.get(gr.id) || {n: 0, found: 0};
      const n = gr.cats.reduce((a, id) => a + (metaCat(id)?.n || 0), 0);
      const rows = gr.cats.map(id => {
        const c = metaCat(id);
        if (!c) return '';
        const k = C.byId.get(id), fd = k?.found || 0;
        return `<div class="lm3-cat" role="treeitem" aria-selected="false" data-cat="${esc(id)}">
          <label><input type="checkbox" data-cat-on="${esc(id)}" ${on.has(id) ? 'checked' : ''}>${iconSvg(c, 20)}<span class="lm3-cname"${c.own ? '' : ' data-no-i18n'}>${esc(c.name)}</span></label>
          <span class="lm3-count" data-no-i18n>${fd ? `${nf.format(fd)}/${nf.format(c.n)}` : nf.format(c.n)}</span>
          <button type="button" class="lm3-only" data-only="${esc(id)}" aria-label="${esc(t('Only {0}', c.name))}" title="${esc(t('Only this'))}">${SVG.only}</button></div>`;
      }).join('');
      return `<div class="lm3-group${open[gr.id] ? ' is-open' : ''}" role="treeitem" aria-expanded="${!!open[gr.id]}" data-group="${esc(gr.id)}">
        <div class="lm3-ghead"><input type="checkbox" data-group-on="${esc(gr.id)}" aria-label="${esc(t('Show {0}', t(gr.name)))}" ${st === 'on' ? 'checked' : ''}>
          <button type="button" class="lm3-gname" data-act="group" aria-expanded="${!!open[gr.id]}">${SVG.chev}<span>${esc(t(gr.name))}</span></button>
          <span class="lm3-count" data-no-i18n>${gc.found ? `${nf.format(gc.found)}/${nf.format(n)}` : nf.format(n)}</span></div>
        <div class="lm3-cats" role="group">${rows}</div></div>`;
    }).join('');
    for (const gr of allGroups()) { const i = el.querySelector(`[data-group-on="${CSS.escape(gr.id)}"]`); if (i) i.indeterminate = groupState(gr, on) === 'mixed'; }
    const shown = [...on].reduce((a, id) => a + (metaCat(id)?.n || 0), 0);
    $('.lm3-shown').textContent = t('{0} shown', nf.format(shown));
  }
  async function setOn(next, why) {
    on = new Set(next);
    store.set('on2', [...on]);
    opts.onFilters?.(new Set([...on].filter(id => !id.startsWith('_'))));
    store.set('extras2', Object.values(EXTRA).filter(id => on.has(id)));
    if ([...on].some(id => id.startsWith('v-')) && !B.vehicles) {
      say(t('Loading the vehicle spawns…'));
      try { await loadVehicles(B); rebuildPlaces(); } catch (e) { console.warn('Map: vehicle spawns', e); }
    }
    tree();                                            // the boxes and the count first, whatever happens next
    try { recluster(); updateStates(); } catch (e) { console.error('Map: drawing the places', e); }
    writeHash();
    if (why) say(why);
  }

  // ---------------------------------------------------------------------------------------------- found tracking
  function saveFound() { store.set('found', [...found]); }
  function toggleFound(g) {
    const id = PL.ids[g];
    if (found.has(id)) found.delete(id); else found.add(id);
    saveFound(); updateStates(); tree();
    if (sel === g) card();
    say(found.has(id) ? t('Marked as found.') : t('Marked as not found.'));
  }
  function stepUnfound(dir) {
    if (sel === null) return;
    const g = nextUnfound(PL, sel, dir, found);
    if (g === null) { say(t('All of this category are found.')); return; }
    choose(g, {fly: true});
  }

  // ------------------------------------------------------------------------------------------------------ the card
  function placeName(x, y) {
    let town = null, county = null;
    for (const p of B.meta.places || []) {
      const r = Math.sqrt((p.km2 || 1) / Math.PI) * 1000, d = Math.hypot(p.x - x, p.y - y) / r;
      if (p.kind === 'county') { if (!county || d < county.d) county = {p, d}; }
      else if (d < 1.4 && (!town || d < town.d)) town = {p, d};
    }
    return [town?.p.name, county?.p.name].filter(Boolean).join(', ');
  }
  function levelBadge(g) {
    if (PL.lv[g] === 3 && PL.inner[g] >= 0) return `<span class="lm3-badge k-floor">${esc(floorText(PL.inner[g], PL.floor[g]))}</span>`;
    const tier = ['street', 'above', 'below'][PL.tier[g]];
    return `<span class="lm3-badge k-${tier}">${esc(levelName(tier))}</span>`;
  }
  function choose(g, o = {}) {
    sel = g; point = null;
    $('.lm3-picker').hidden = true;
    const c = PL.cats[PL.cat[g]];
    if (!on.has(c.id)) { on.add(c.id); store.set('on2', [...on]); opts.onFilters?.(new Set(on)); tree(); }
    if (!onLevel(PL, g, level) && o.switchLevel !== false) {
      const lv = PL.lv[g] === 3 && PL.inner[g] >= 0 && typeof level === 'object' ? {inner: PL.inner[g], floor: PL.floor[g]} : ['street', 'above', 'below'][PL.tier[g]];
      setLevel(lv, true);
    }
    hidden[g] = 0;
    updateStates();
    if (o.fly) fly({x: PL.x[g], y: PL.y[g], dist: Math.min(cam.dist, 900)});
    card();
    say(placeText(PL, g).title + ', ' + c.name);
    writeHash();
  }
  function closeCard() {
    sel = null; point = null;
    const cd = $('.lm3-card');
    cd.hidden = true; cd.innerHTML = '';
    el.classList.remove('has-card');
    updateStates(); writeHash(); onFrame();
  }
  function card() {
    const cd = $('.lm3-card');
    if (sel === null) return;
    const g = sel, x = placeText(PL, g), c = x.cat, gr = B.places.groups.find(q => q.cats.includes(c.id));
    const C = counts(PL, found).cat[c.k], left = c.n - C.found, isF = found.has(PL.ids[g]);
    const inner = PL.inner[g] >= 0 ? PL.interiors[PL.inner[g]] : null;
    const tier = PL.tier[g], lvSel = TELEPORT_LEVEL[tier];
    cd.innerHTML = `
      <div class="lm3-chead">${iconSvg(c, 30)}<div class="lm3-ctitle"><h3 data-no-i18n>${esc(x.title)}</h3>
        <p class="lm3-cpath"><span>${esc(gr ? t(gr.name) : '')}</span> <span aria-hidden="true">›</span> <span data-no-i18n>${esc(c.name)}</span></p></div>
        <button type="button" class="lm3-icon" data-act="close" aria-label="${esc(t('Close'))}">${SVG.x}</button></div>
      <p class="lm3-cline">${levelBadge(g)} <span data-no-i18n>${esc(placeName(PL.x[g], PL.y[g]))}</span></p>
      ${x.sub ? `<p class="lm3-csub" data-no-i18n>${esc(x.sub)}</p>` : ''}
      ${x.note ? `<p class="lm3-cnote" data-no-i18n>${esc(x.note)}</p>` : ''}
      ${x.code ? `<p class="lm3-cnote"><span>${esc(t('Door code:'))}</span> <strong data-no-i18n>${esc(x.code)}</strong></p>` : ''}
      ${inner ? `<p class="lm3-cnote"><span>${esc(t(INTERIOR_KIND[inner[8]] || 'Interior'))}</span>${inner[6] >= 2 ? ` <button type="button" class="lm3-link" data-act="show-floor">${esc(t('Show this floor'))}</button>` : ''}</p>` : ''}
      <p class="lm3-xyz"><span data-no-i18n>x ${fmt(PL.x[g])}  y ${fmt(PL.y[g])}  z ${fmt(PL.z[g])}</span>
        <button type="button" class="lm3-icon" data-act="copy-xyz" aria-label="${esc(t('Copy the coordinates'))}" title="${esc(t('Copy the coordinates'))}">${SVG.copy}</button></p>
      ${app && opts.onTeleport ? `<div class="lm3-tp"><button type="button" class="lm3-btn lm3-primary" data-act="teleport">${SVG.pin}<span>${esc(t('Teleport here'))}</span></button>
        <label class="lm3-tplv"><span class="lm3-vh">${esc(t('Which floor'))}</span><select data-tp-level>${[['street', t('Street level')], ['lowest', t('Lowest level')], ['upper', t('Upper floor or roof')]].map(([v, l]) => `<option value="${v}" ${v === lvSel ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></label></div>
        <p class="lm3-tpmsg" aria-live="polite"></p>` : ''}
      <div class="lm3-cacts">
        <label class="lm3-found"><input type="checkbox" data-act="found" ${isF ? 'checked' : ''}><span>${esc(t('Found'))}</span></label>
        <button type="button" class="lm3-btn" data-act="copy-link">${SVG.link}<span>${esc(t('Copy link'))}</span></button>
      </div>
      <div class="lm3-cnav">
        <button type="button" class="lm3-btn" data-act="prev" title="[">${SVG.prev}<span>${esc(t('Previous unfound'))}</span></button>
        <button type="button" class="lm3-btn" data-act="next" title="]"><span>${esc(t('Next unfound'))}</span>${SVG.next}</button>
      </div>
      <p class="lm3-cprog">${esc(t('{0} of {1} found, {2} left in this category.', nf.format(C.found), nf.format(c.n), nf.format(left)))}</p>
      ${opts.credit?.card ? `<div class="lm3-credit">${opts.credit.card}</div>` : ''}`;
    cd.hidden = false;
    el.classList.add('has-card');
    if (narrow()) sheet('peek');
  }
  function showPoint(p) {
    sel = null; point = p;
    const cd = $('.lm3-card'), c = engine.cell?.(p.x, p.y);
    cd.innerHTML = `<div class="lm3-chead"><span class="lm3-pdot"></span><div class="lm3-ctitle"><h3>${esc(t('A point on the map'))}</h3>
        <p class="lm3-cpath" data-no-i18n>${esc(placeName(p.x, p.y))}</p></div>
        <button type="button" class="lm3-icon" data-act="close" aria-label="${esc(t('Close'))}">${SVG.x}</button></div>
      ${c && !c.none ? `<p class="lm3-cline"><span class="lm3-badge k-${c.water ? 'below' : 'street'}">${esc(c.water ? t('Water') : t('Street'))}</span>${c.high !== null ? ` <span class="lm3-badge k-above">${esc(t('A level above'))}</span>` : ''}${c.low !== null ? ` <span class="lm3-badge k-below">${esc(t('A level below'))}</span>` : ''}</p>` : ''}
      <p class="lm3-xyz"><span data-no-i18n>x ${fmt(p.x)}  y ${fmt(p.y)}  z ${fmt(p.z)}</span>
        <button type="button" class="lm3-icon" data-act="copy-xyz" aria-label="${esc(t('Copy the coordinates'))}">${SVG.copy}</button></p>
      <div class="lm3-cacts"><button type="button" class="lm3-btn" data-act="copy-link">${SVG.link}<span>${esc(t('Copy link'))}</span></button></div>`;
    cd.hidden = false;
    el.classList.add('has-card');
    updateStates(); onFrame();
  }
  async function copy(text, done) {
    try { await navigator.clipboard.writeText(text); say(done); }
    catch { window.prompt(t('Copy this:'), text); }
  }
  const linkNow = () => (opts.linkBase || 'https://savegarage.dev/map') + hashNow();
  function hashNow() {
    return formatHash({x: cam.x, y: cam.y, dist: cam.dist, tilt: cam.tilt, bearing: cam.bearing, level, place: sel !== null ? PL.ids[sel] : null,
      cats: null, style: look.style, night: look.night, flat: !is3d});
  }
  let hashTimer = 0;
  function writeHash() {
    if (!opts.hash) return;
    clearTimeout(hashTimer);
    hashTimer = setTimeout(() => { try { history.replaceState(history.state, '', hashNow()); } catch { /* sandboxed */ } }, 300);
  }
  function applyLink(v) {
    if (!v) return false;
    if (v.style !== look.style || v.night !== look.night) setLook({style: v.style === 'map' ? 'map' : 'sat', night: v.style === 'map' && v.night});
    if (v.flat === is3d) setDim(!v.flat, true);
    if (v.cats) setOn(v.cats);
    const c = {...cam, x: v.x, y: v.y};
    if (v.dist) c.dist = v.dist;
    if (v.tilt !== null) c.tilt = v.tilt;
    if (v.bearing !== null) c.bearing = v.bearing;
    applyCam(c);
    setLevel(v.level || 'all', true);
    if (v.place && PL.byId.has(v.place)) choose(PL.byId.get(v.place), {fly: false, switchLevel: false});
    return true;
  }

  // ------------------------------------------------------------------------------------------------------- search
  let results = [], active = -1;
  function runSearch() {
    const q = $('.lm3-q').value;
    if (parseHash(q)) { results = [{kind: 'link', key: 'link', v: parseHash(q)}]; }
    else {
      const r = search(index, q);
      results = [];
      for (const gr of r.groups) for (const it of gr.items) results.push({...it, group: gr.kind, more: gr.more, last: it === gr.items[gr.items.length - 1]});
    }
    active = results.length ? 0 : -1;
    drawResults(q);
  }
  const GROUP_NAME = {coords: 'Go to', place: 'Places', cat: 'Categories', marker: 'Markers', spot: 'Named spots', interior: 'Interiors', link: 'Link'};
  function drawResults(q) {
    const box2 = $('.lm3-results'), input = $('.lm3-q');
    if (!q.trim()) { closeResults(); return; }
    let html = '', grp = '';
    results.forEach((r, i) => {
      if (r.group !== grp) { grp = r.group; html += `<p class="lm3-rgroup" role="presentation">${esc(t(GROUP_NAME[grp] || ''))}</p>`; }
      let icon = '', label = '', sub = '', badge = '';
      if (r.kind === 'coords') { icon = `<span class="lm3-ricon">${SVG.pin}</span>`; label = `<span data-no-i18n>x ${fmt(r.x)}, y ${fmt(r.y)}${r.z !== null ? ', z ' + fmt(r.z) : ''}</span>`; }
      else if (r.kind === 'link') { icon = `<span class="lm3-ricon">${SVG.link}</span>`; label = esc(t('Open this map link')); }
      else if (r.kind === 'place') { icon = `<span class="lm3-ricon">${SVG.pin}</span>`; label = `<span data-no-i18n>${esc(r.label)}</span>`; sub = esc(t({county: 'County', town: 'Town', area: 'Area'}[r.sub] || 'Area')); }
      else if (r.kind === 'cat') { const c = PL.cats.find(x => x.id === r.cat) || META_CATS.find(x => x.id === r.cat); icon = c ? iconSvg(c, 20) : ''; label = `<span data-no-i18n>${esc(r.label)}</span>`; sub = esc(t('{0} places, show only these', nf.format(r.n || c?.n || 0))); }
      else if (r.kind === 'marker') { const x = placeText(PL, r.g); icon = iconSvg(x.cat, 20); label = `<span data-no-i18n>${esc(r.label)}</span>`; sub = `<span data-no-i18n>${esc(x.cat.name)}, ${esc(placeName(PL.x[r.g], PL.y[r.g]))}</span>`; badge = levelBadge(r.g); }
      else if (r.kind === 'interior') { icon = `<span class="lm3-ricon">${SVG.layers}</span>`; label = `<span>${esc(t(INTERIOR_KIND[r.ikind] || 'Interior'))}</span>`; sub = `<span data-no-i18n>${esc(r.place)}</span>`; const b = PL.interiors[r.i]; if (b?.[6] >= 2) badge = `<span class="lm3-badge k-floor">${esc(t('{0} floors', b[6]))}</span>`; }
      else if (r.kind === 'spot') { icon = `<span class="lm3-ricon">${SVG.pin}</span>`; label = `<span data-no-i18n>${esc(r.label)}</span>`; sub = `<span data-no-i18n>${esc(r.sub || '')}</span>`; }
      html += `<button type="button" role="option" id="lm3-r${i}" class="lm3-result" data-r="${i}" aria-selected="${i === active}">${icon}<span class="lm3-rtext"><span class="lm3-rlabel">${label}</span>${sub ? `<small>${sub}</small>` : ''}</span>${badge}</button>`;
      if (r.last && r.more) html += `<p class="lm3-rmore">${esc(t('{0} more: type a little more of the name.', r.more))}</p>`;
    });
    if (!results.length) html = `<p class="lm3-rnone">${esc(t('Nothing matches.'))}</p>`;
    box2.innerHTML = html;
    box2.hidden = false;
    el.classList.add('is-searching');
    input.setAttribute('aria-expanded', 'true');
    input.setAttribute('aria-activedescendant', active >= 0 ? 'lm3-r' + active : '');
    $('.lm3-scount').textContent = results.length ? t('{0} results', results.length) : t('Nothing matches.');
  }
  function closeResults() {
    $('.lm3-results').hidden = true;
    el.classList.remove('is-searching');
    $('.lm3-q').setAttribute('aria-expanded', 'false');
  }
  function pickResult(i) {
    const r = results[i];
    if (!r) return;
    closeResults();
    if (r.kind === 'link') { applyLink(r.v); return; }
    if (r.kind === 'coords') {
      const z = r.z ?? engine.heightAt(r.x, r.y);
      fly({x: r.x, y: r.y, dist: Math.min(cam.dist, 1200)});
      if (app && opts.onPick) opts.onPick(r.x, r.y); else showPoint({x: r.x, y: r.y, z});
      return;
    }
    if (r.kind === 'place') { fly({x: r.x, y: r.y, dist: {county: 14000, town: 5000}[r.sub] || 2500}); say(r.label); return; }
    if (r.kind === 'cat') {
      setOn([r.cat], t('Showing only {0}.', r.label));
      const c = PL.cats.find(x => x.id === r.cat);
      if (c) zoomTo(Array.from({length: c.n}, (_, k) => c.first + k));
      return;
    }
    if (r.kind === 'marker') { choose(r.g, {fly: true}); return; }
    if (r.kind === 'interior') {
      const b = PL.interiors[r.i];
      fly({x: r.x, y: r.y, dist: Math.max(300, Math.max(b[2] - b[0], b[3] - b[1]) * 4), tilt: is3d ? 55 : 0});
      if (b[6] >= 2) setLevel({inner: r.i, floor: b[7]});
      return;
    }
    if (r.kind === 'spot') { fly({x: r.x, y: r.y, dist: Math.min(cam.dist, 1500)}); opts.onSpot?.(r.id); }
  }
  const q = $('.lm3-q');
  q.addEventListener('input', runSearch);
  q.addEventListener('focus', () => { if (q.value.trim()) runSearch(); });
  q.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!results.length) return;
      active = (active + (e.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length;
      for (const b of $$('.lm3-result')) b.setAttribute('aria-selected', String(+b.dataset.r === active));
      q.setAttribute('aria-activedescendant', 'lm3-r' + active);
      el.querySelector('#lm3-r' + active)?.scrollIntoView({block: 'nearest'});
    } else if (e.key === 'Enter') { e.preventDefault(); if (active >= 0) pickResult(active); }
  });

  // --------------------------------------------------------------------------------------------------- the clicks
  el.addEventListener('click', async e => {
    const b = e.target.closest('button, [data-act]');
    if (!b || !el.contains(b)) return;
    const a = b.dataset.act;
    if (b.dataset.look) { setLook(b.dataset.look === 'sat' ? {style: 'sat', night: false} : {style: 'map', night: b.dataset.look === 'night'}); return; }
    if (b.dataset.dim || b.dataset.dim2) { setDim((b.dataset.dim || b.dataset.dim2) === '3d'); return; }
    if (b.dataset.found !== undefined && b.closest('.lm3-seg')) { foundMode = b.dataset.found; store.set('foundMode', foundMode); recluster(); updateStates(); syncUI(); return; }
    if (b.dataset.tilt) { if (!is3d) setDim(true); fly({tilt: TILT[b.dataset.tilt]}, 400); return; }
    if (b.dataset.level) { setLevel(b.dataset.level); return; }
    if (b.dataset.floor !== undefined && floorsNear !== null) { setLevel({inner: floorsNear, floor: +b.dataset.floor}); floorsCheck(); return; }
    if (b.dataset.only) { setOn([b.dataset.only], t('Showing only {0}.', META_CATS.find(c => c.id === b.dataset.only)?.name || '')); return; }
    if (b.dataset.r !== undefined) { pickResult(+b.dataset.r); return; }
    if (b.dataset.g !== undefined) { choose(+b.dataset.g, {fly: false}); return; }
    if (a === 'help') { toggleHelp(); return; }
    if (a === 'north') { fly({bearing: 0, tilt: 0}, 500); return; }
    if (a === 'zin' || a === 'zout') { stop(); zoomAt(a === 'zin' ? 1.6 : 1 / 1.6); return; }
    if (a === 'home') { fly(home()); return; }
    if (a === 'floors') { const fl = $('.lm3-floors'); fl.hidden = !fl.hidden; b.setAttribute('aria-expanded', String(!fl.hidden)); return; }
    if (a === 'all-on') { setOn([...allCats.filter(id => !id.startsWith('v-')), ...Object.values(EXTRA)], t('Showing every category.')); return; }
    if (a === 'all-off') { setOn([], t('Every category hidden.')); return; }
    if (a === 'group') {
      const gid = b.closest('[data-group]').dataset.group, open = store.get('open', {});
      open[gid] = !open[gid]; store.set('open', open); tree();
      el.querySelector(`[data-group="${CSS.escape(gid)}"] .lm3-gname`)?.focus();
      return;
    }
    if (a === 'sheet') { sheet({peek: 'half', half: 'full', full: 'peek'}[$('.lm3-panel').dataset.stop] || 'half'); return; }
    if (a === 'close') { closeCard(); stage.focus(); return; }
    if (a === 'copy-xyz') { const p = sel !== null ? {x: PL.x[sel], y: PL.y[sel], z: PL.z[sel]} : point; if (p) copy(`${fmt(p.x)}, ${fmt(p.y)}, ${fmt(p.z)}`, t('Coordinates copied.')); return; }
    if (a === 'copy-link') { copy(linkNow(), t('Link copied.')); return; }
    if (a === 'prev' || a === 'next') { stepUnfound(a === 'next' ? 1 : -1); return; }
    if (a === 'show-floor' && sel !== null) { setLevel({inner: PL.inner[sel], floor: PL.floor[sel]}); fly({x: PL.x[sel], y: PL.y[sel], dist: Math.min(cam.dist, 450), tilt: is3d ? 55 : 0}); return; }
    if (a === 'teleport' && sel !== null) {
      const g = sel, lvl = $('[data-tp-level]')?.value || TELEPORT_LEVEL[PL.tier[g]], msg = $('.lm3-tpmsg');
      b.disabled = true;
      try {
        const r = await opts.onTeleport({x: PL.x[g], y: PL.y[g], z: PL.z[g], level: lvl, id: PL.ids[g], title: placeText(PL, g).title});
        if (msg && sel === g) { msg.textContent = r?.text || ''; msg.classList.toggle('is-bad', r && !r.ok); }
      } finally { b.disabled = false; }
      return;
    }
    if (a === 'read-found' && opts.readFound) {
      const note = $('.lm3-pnote');
      b.disabled = true; note.textContent = t('Reading your save…');
      try {
        const ids = await opts.readFound(B.places);
        let k = 0;
        for (const id of ids || []) if (!found.has(id)) { found.add(id); k++; }
        saveFound(); updateStates(); tree(); if (sel !== null) card();
        note.textContent = ids?.size ? t('{0} places ticked from your save ({1} new). Only hoops, gold doubloons and the bridge and knife flight stunts can be read so far.', ids.size, k)
          : t('Your save has none of the places this can read yet (hoops, gold doubloons and the bridge and knife flight stunts).');
      } catch (err) { note.textContent = t('Your save couldn’t be read.'); console.warn(err); } finally { b.disabled = false; }
      return;
    }
    if (a === 'export') {
      const blob = new Blob([exportFound(found)], {type: 'application/json'}), u = URL.createObjectURL(blob), l = document.createElement('a');
      l.href = u; l.download = 'leonida-map-progress.json'; document.body.append(l); l.click(); l.remove();
      setTimeout(() => URL.revokeObjectURL(u), 2000);
      return;
    }
    if (a === 'reset') {
      if (!found.size || !window.confirm(t('Clear all {0} places marked as found?', found.size))) return;
      found = new Set(); saveFound(); updateStates(); tree(); if (sel !== null) card();
      return;
    }
  });
  el.addEventListener('change', async e => {
    const i = e.target;
    if (i.dataset.catOn) { const n = new Set(on); if (i.checked) n.add(i.dataset.catOn); else n.delete(i.dataset.catOn); setOn(n); return; }
    if (i.dataset.groupOn) {
      const gr = allGroups().find(x => x.id === i.dataset.groupOn), n = new Set(on);
      for (const id of gr.cats) if (i.checked) n.add(id); else n.delete(id);
      setOn(n); return;
    }
    if (i.dataset.act === 'found' && sel !== null) { toggleFound(sel); return; }
    if (i.dataset.act === 'import' && i.files?.[0]) {
      const s = importFound(await i.files[0].text(), PL), note = $('.lm3-pnote');
      i.value = '';
      if (!s) { note.textContent = t('That file isn’t map progress from Save Garage.'); return; }
      for (const id of s) found.add(id);
      saveFound(); updateStates(); tree();
      note.textContent = t('{0} found places loaded.', s.size);
    }
  });
  // hovering a category flashes its places
  let flashTimer = 0;
  el.addEventListener('pointerover', e => {
    const row = e.target.closest?.('.lm3-cat');
    if (!row || row.dataset.cat === flash || e.pointerType !== 'mouse') return;
    flash = row.dataset.cat; updateStates();
    clearTimeout(flashTimer); flashTimer = setTimeout(() => { flash = null; updateStates(); }, 900);
  });

  // ---------------------------------------------------------------------------------------------- layout and UI
  const narrow = () => el.getBoundingClientRect().width < 640;
  function sheet(stop) {
    const p = $('.lm3-panel');
    p.dataset.stop = stop;
    el.dataset.sheet = stop;
  }
  // the sheet's handle can be dragged between its three stops
  {
    const handle = $('.lm3-handle');
    let y0 = null, s0 = null;
    handle.addEventListener('pointerdown', e => { y0 = e.clientY; s0 = $('.lm3-panel').dataset.stop; handle.setPointerCapture?.(e.pointerId); });
    handle.addEventListener('pointerup', e => {
      if (y0 === null) return;
      const dy = e.clientY - y0, order = ['peek', 'half', 'full'], i = order.indexOf(s0);
      if (Math.abs(dy) > 30) { e.preventDefault(); sheet(order[Math.max(0, Math.min(2, i + (dy < 0 ? 1 : -1)))]); handle.dataset.dragged = '1'; setTimeout(() => { delete handle.dataset.dragged; }, 50); }
      y0 = null;
    });
    handle.addEventListener('click', e => { if (handle.dataset.dragged) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
  }
  function setLook(l) {
    look = l;
    for (const e of [scene3, flat2]) e?.setLook(look);
    applyCam({...cam});
    syncUI(); onRest();
  }
  // 2D and 3D: the 3D camera eases to straight down, north up, before the 2D map takes over; the 3D one starts from
  // there and tilts
  let dimBusy = false;
  async function setDim(three, quiet) {
    if (dimBusy || three === is3d) { syncUI(); return; }
    if (three && !gl) { say(t('This browser can’t show 3D maps, so only the 2D map is offered.')); return; }
    dimBusy = true;
    try {
      if (three) {
        const s3 = await get3d();
        if (!s3) { say(t('This browser can’t show 3D maps, so only the 2D map is offered.')); return; }
        is3d = true;
        use(s3);
        applyCam({...cam, tilt: 0, bearing: 0});
        fly({tilt: cam.tilt < 5 ? TILT.map : cam.tilt}, quiet ? 0 : 450);
      } else {
        if (!quiet && !reduceMotion() && engine === scene3) { fly({tilt: 0, bearing: 0}, 380); await new Promise(r => setTimeout(r, 400)); }
        is3d = false;
        use(await get2d());
        applyCam({...cam, tilt: 0, bearing: 0});
      }
      updateStates(); onFrame();
    } finally { dimBusy = false; syncUI(); onRest(); }
  }
  function syncUI() {
    const lk = look.style === 'sat' ? 'sat' : look.night ? 'night' : 'map';
    for (const b of $$('[data-look]')) b.setAttribute('aria-pressed', String(b.dataset.look === lk));
    for (const b of $$('[data-dim], [data-dim2]')) b.setAttribute('aria-pressed', String((b.dataset.dim || b.dataset.dim2) === (is3d ? '3d' : '2d')));
    for (const b of $$('.lm3-seg [data-found]')) b.setAttribute('aria-pressed', String(b.dataset.found === foundMode));
    for (const b of $$('[data-level]')) b.setAttribute('aria-pressed', String(b.dataset.level === level));
    el.classList.toggle('is-2d', !is3d);
    el.classList.toggle('is-night', look.night);
    el.classList.toggle('is-map', look.style === 'map' && !look.night);
    el.classList.toggle('is-sat', look.style === 'sat');
    el.classList.toggle('is-below', level === 'below');
    el.classList.toggle('is-floor', typeof level === 'object');
  }
  function toggleHelp(force) {
    const hp = $('.lm3-help'), open = force ?? hp.hidden;
    hp.hidden = !open;
    $('[data-act="help"]').setAttribute('aria-expanded', String(open));
    if (!open) return;
    const row = (k, v) => `<tr><th scope="row">${esc(k)}</th><td>${esc(v)}</td></tr>`;
    hp.innerHTML = `<div class="lm3-hhead"><h3>${esc(t('How to use the map'))}</h3><button type="button" class="lm3-icon" data-act="help" aria-label="${esc(t('Close'))}">${SVG.x}</button></div>
      <table><tbody>
        ${row(t('Move'), t('Drag, or the arrow keys'))}
        ${row(t('Zoom'), t('Wheel, pinch, double-click, or plus and minus'))}
        ${row(t('Turn and tilt'), t('Right-drag or Ctrl-drag, two fingers, or Q, E, R and F'))}
        ${row(t('Face north'), t('The compass, or N'))}
        ${row(t('Tilt presets'), t('Top, 45° and 70°, or T'))}
        ${row(t('Levels'), t('All, Above, Street and Below, or 1 to 4. Places on other levels are dimmed; pick one to go to its level.'))}
        ${row(t('Search'), t('Slash, then a name, a category or x y'))}
        ${row(t('Found'), t('F on a picked place, and [ or ] for the previous or next one not found yet'))}
      </tbody></table>
      <div class="lm3-prow"><span class="lm3-plabel">${esc(t('Place size'))}</span>${['s', 'm', 'l'].map(k => `<button type="button" class="lm3-chip" data-size="${k}" aria-pressed="${k === sizeKey}">${esc({s: t('Small'), m: t('Medium'), l: t('Large')}[k])}</button>`).join('')}</div>
      <label class="lm3-prow"><input type="checkbox" data-names ${names ? 'checked' : ''}> <span>${esc(t('Place names'))}</span></label>
      ${app ? `<p class="lm3-pnote">${esc(t('Click the map where you want to be to place the Teleport marker, or pick a place and use Teleport here. With the keyboard, move the map and press Enter to place it at the middle.'))}</p>` : ''}`;
  }
  el.addEventListener('click', e => {
    const s = e.target.closest('[data-size]');
    if (s) { sizeKey = s.dataset.size; updateStates(); toggleHelp(true); onRest(); }
  });
  el.addEventListener('change', e => { if (e.target.dataset.names !== undefined) { names = e.target.checked; onFrame(); engine.request(); onRest(); } });

  // ---------------------------------------------------------------------------------------------------- start
  tree(); syncUI();
  sheet('peek');
  const fromHash = opts.hash ? parseHash(location.hash) : null;
  if (!applyLink(fromHash)) applyCam(cam);
  updateStates();
  if (opts.spots) setSpots(opts.spots);
  setTimeout(onRest, 50);

  function setSpots(list) {
    spots = (list || []).map(s => ({...s, z: s.z ?? 0}));
    for (const e of spotEls) e.remove();
    spotEls = spots.map(s => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'lm3-tspot' + (s.kind === 'save' ? ' k-save' : ''); b.tabIndex = -1; b.hidden = true;
      b.setAttribute('aria-label', s.label || '');
      b.addEventListener('click', e => { e.stopPropagation(); opts.onSpot?.(s.id); });
      marks.append(b);
      return b;
    });
    index = buildIndex(PL, B.meta, spots.map(s => ({kind: 'spot', key: 's:' + s.id, label: s.label || s.id, sub: s.sub, x: s.x, y: s.y, id: s.id})));
    tree(); onFrame();
  }
  const ctl = {
    el, get mode() { return is3d ? '3d' : '2d'; }, surface: stage, get places() { return B.places; },
    setMarker(m) { pin = m ? {...m, z: m.z ?? engine.heightAt(m.x, m.y)} : null; onFrame(); },
    setNow(p) { const had = !!nowP; nowP = p ? {...p, z: (p.z ?? 1) - 1.5} : null; if (had !== !!nowP) tree(); onFrame(); },
    setSpots,
    setFound(set) { found = new Set(set); saveFound(); updateStates(); tree(); },
    get found() { return new Set(found); },
    select(id) { if (PL.byId.has(id)) choose(PL.byId.get(id), {fly: true}); },
    view(kind) {
      if (kind === 'now' && nowP) fly({x: nowP.x, y: nowP.y, dist: 1400});
      else if (kind === 'top') fly({tilt: 0, bearing: 0});
      else fly(home());
    },
    zoom(f) { zoomAt(f); },
    centre(x, y, d) { fly({x, y, dist: d ? Math.min(cam.dist, d) : cam.dist}); },
    keepInView(x, y) { const [sx, sy] = engine.project(x, y); const r = stage.getBoundingClientRect(); if (!(sx > r.width * 0.1 && sx < r.width * 0.9 && sy > r.height * 0.1 && sy < r.height * 0.9)) ctl.centre(x, y); },
    where() { return {x: cam.x, y: cam.y, span: cam.dist * 2 * Math.tan(20 * Math.PI / 180)}; },
    step() { return Math.max(4, Math.round(cam.dist / 60)); },
    project(x, y) { return engine.project(x, y); },
    redraw() { engine.request(); },
    resize() { engine.resize(); },
    stats() { return engine.stats(); },
    get engine() { return engine; },
    dispose() { cancelAnimationFrame(anim); clearTimeout(hashTimer); scene3?.dispose(); flat2?.dispose(); el.remove(); },
    // for tests and screenshots: the camera as it is, and set straight away (no flight)
    get cam() { return {...cam}; },
    jump(c) { applyCam({...cam, ...c}); onRest(); },
  };
  Object.defineProperty(el, 'lm3', {value: ctl});
  return ctl;
}
