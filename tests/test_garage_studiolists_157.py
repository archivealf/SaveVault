# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Car Editor Studio, second 1.57.0 port (STUDIO LISTS in ui/app.js): every option list per car, number-sorted, with
"not shown in 3D" labels and carbon names; fitment from other cars; handling in plain names; custom presets with share
codes of Save Garage's own (SGP1-); full carbon; back to factory. The code is by expcodes, from his fork
(github.com/expcodes/save-garage), ported with permission of the GPL-3.0 licence. The data is Save Garage's own:
ui/studio/studio-cars.json, built by tools/gen_studiocars.py from Save Garage's own game extraction.

Checked here:
- the data file loads and is well-formed (format, every car's lists, names, fitment links, handling);
- in Node.js, on the page's own code (with the rest of the page stubbed as tests/test_garage_carstudio_157.py does):
  the extra lists in their sections, shown only on a parked car and tried on on a car that is only tried on; the
  Mod shop's own options written and the rest of the car's list shown only; number sorting; "not shown in 3D"; carbon
  names; fitment; handling; presets saved, coded, read back and applied through geSelect; every way a code is refused;
  full carbon and back to factory through geSelect, as one Undo step each, and nothing written with Experimental off;
- the share code: SGP1 is refused by the vehicle (SGV1) and outfit readers as "not a code", the same readers 1.56.0
  shipped, and an SGV1 code is refused by the preset reader; the code's checksum is zlib's CRC-32;
- the credit and the new strings in all 14 languages, with no em dash."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import zlib
import base64
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))
import featurelib as fl  # noqa: E402
import outfitshare as osh  # noqa: E402
import vehicleshare as vs  # noqa: E402
import sharecode2 as sc2  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
DATA = ROOT / 'ui' / 'studio' / 'studio-cars.json'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
HEX8 = re.compile(r'[0-9a-f]{8}')

SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
globalThis.SGShareCode = require(require('node:path').join(require('node:path').dirname(process.argv[1]), 'sharecode2.js'));   // 1.57.0: the short codes, as the page loads them
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, ic = n => `<i data-ic="${n}"></i>`, nf = new Intl.NumberFormat('en'), riskTag = () => '<span class="risk"></span>';
const PM_BADGE = '';
// 1.57.0 (studiomerge): the Mod shop's parts the studio shows now (the page's own, stubbed here)
const ga3Problem = (w, f = '', act = '') => `<div class="ga3-problem"><p>${w}</p>${f ? `<p>How to fix it: ${f}</p>` : ''}${act}</div>`, sign = k => `<svg data-sign="${k}"></svg>`;
const geForceCtl = (file, c, live) => c.kind === 'car' ? `<section class="ge-force"><input type="checkbox" data-act="ge-force"${live ? '' : ' disabled'}></section>` : '';
const gpSirenOpts = () => '', m3dWhyNote = () => '', gaSirenCtl = () => '<div class="siren"></div>';
const GE_EXP = 'Writing mods and liveries into a save is experimental and not tested on a PS5 yet. Keep a backup of the save.';
const GE_WHEEL_TYPES = [['street', 'Street'], ['race', 'Race']];
const gePsSection = (s, c) => `<section class="ge-sec ge-ps"><h4>Parts from other cars</h4>${c.kind === 'car' ? '<button type="button" class="btn small" data-act="ge-ps-open">Show parts from other cars</button>' : ''}</section>`;
const gaPlatePic = p => p, GA_PLATE_WHY = {layout: 'Read only.'}, gaNoPlate = () => 'No plate.', GA_NO_PLATE_HELP = {}, gaNoPlateKind = () => '';
const document = {addEventListener() {}, body: {classList: {remove() {}, toggle() {}}}};
const $ = () => null;
const INPUTS = {name: '', code: ''};
const main = {querySelector: q => q === '[data-st-pre-name]' ? {value: INPUTS.name} : q === '[data-st-pre-in]' ? {value: INPUTS.code} : null};
const store = {};
const localStorage = {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); }};
const fetch = undefined;                         // the data is put in SD.d below
let EXP = false;
const selects = [];
const S = {slot: 'f', garage: {f: {}}, ga: {sub: 'merge', ge: {sel: 'v:00000001', want: false, look: {}, paint: {}, tint: {}, pm: {}}}};
const draft = {mods: {}, swaps: {}, mm: {}, add: {}};
const gaDraft = () => draft, slotOf = () => ({file: 'f'}), gaExpOn = () => EXP, gaTidy = () => {}, gaRender = () => {}, geRefresh = () => {};
const gaIndex = () => ({byId: new Map([['aabbccdd', {label: 'Banshee', class: 'Sports'}], ['11223344', {label: 'Elegy', class: 'Sports'}], ['55667788', {label: 'Comet', class: 'Sports'}]])});
// the Mod shop's slots of the two models (engine data): a bumper, a sizing list and three part finishes with carbon
const NAMES = {'000000a1': 'Twill Weave Gloss Carbon', '000000a2': 'Large Twill Weave Dry Carbon', '000000a3': 'Gloss Red', '000000b1': 'Forged Gloss Carbon',
  '000000b2': 'Gloss Blue', '000000c1': 'Plain Dry Carbon', '000000c2': 'Twill Weave Gloss Carbon', '000000s1': 'Sizing: 10', '000000s2': 'Sizing: 2', '000000s3': 'Sizing: 1'};
const SLOTS = {aabbccdd: [{slot: 'bumper_f', label: 'Front bumper', options: ['0000000a', '0000000b'], stock: ['0000000a'], nullable: false},
    {slot: 'wheel_rim_size', label: 'Wheel size', options: ['000000s1', '000000s2', '000000s3'], stock: [], nullable: true},
    {slot: 'respray_ext_bonnet', label: 'Hood finish', options: ['000000a1', '000000a2', '000000a3'], stock: ['000000a3'], nullable: false},
    {slot: 'respray_ext_mirrors', label: 'Mirror finish', options: ['000000b1', '000000b2'], stock: [], nullable: true},
    {slot: 'respray_ext_trim1', label: 'Trim finish', options: ['000000c1', '000000c2'], stock: [], nullable: true}],
  '11223344': [{slot: 'bumper_f', label: 'Front bumper', options: ['0000000b', '0000000e'], stock: ['0000000e'], nullable: true}]};
const car = {id: 'v:00000001', kind: 'car', model: 'aabbccdd', label: 'Banshee', where: 'Garage · Spot 1',
  v: {key: '00000001', modEdit: true, mods: {words: ['0000000A', '000000A3', '000000d2'], slots: {bumper_f: {part: '0000000a'}, respray_ext_bonnet: {part: '000000a3'}}}}};
const car2 = {id: 'v:00000002', kind: 'car', model: '11223344', label: 'Elegy', where: 'Garage · Spot 2', v: {key: '00000002', modEdit: true, mods: {slots: {bumper_f: {part: '0000000e'}}}}};
const geCars = () => { const out = [car, car2]; if (S.ga.ge.sel.startsWith('m:')) out.push({id: S.ga.ge.sel, kind: 'model', model: S.ga.ge.sel.slice(2), label: 'Try', where: 'Try it on'}); return out; };
const geCar = () => geCars().find(c => c.id === S.ga.ge.sel);
const geSlots = (file, model) => SLOTS[model] || [];
const gePicks = (file, c) => c.kind === 'model' ? S.ga.ge.look[c.id] || {} : draft.mods[c.v.key] || {};
const geSwaps = () => ({}), GE_PS = {names: {}};
const pmStore = (file, c, make) => { if (c.kind !== 'car') return {}; if (make) draft.mm[c.v.key] ||= {}; return draft.mm[c.v.key] || {}; };
const geName = (file, p) => NAMES[p] ?? null;
const geOptions = (file, sl) => sl.options.map((p, i) => ({p, i, name: NAMES[p] ?? null}));
const geSource = () => ({gv: null});
const GE = {viewer: null, key: '', busy: false, msg: '', err: false, solo: false};
const gaPicImg = () => '<img>', gaPickModel = m => m, m3dQualitySel = () => '<select></select>', m3dBackdropSel = () => '<select data-m3bd></select>';
const GE_TINTS = ['Stock'], GE_SLOT = {}, geSlotLabel = sl => sl.label || GE_SLOT[sl.slot] || `Slot ${sl.slot}`, gaPlateCtl = () => '', G3D_MOD_SYNC = null, geFinishUi = () => '';   // geFinishUi: 1.57.0 PAINT FINISH
const pmGarage = () => ({aabbccdd: {}, '11223344': {}, '55667788': {}});
const MM_CATS = [], PM_PRESETS = [], MM_CAT_OF = {}, pmPresetOn = () => false, MMT = {tab: 'quick'};
// 1.57.0 STUDIO PARITY: the Garage's Experimental switch (mmX) and its note; the list picks saved as words go to pmStore
const mmX = () => EXP, MM_X_OFF = 'Turn on Experimental at the top of the Garage tab to put these on.', pmGlPresets = () => [], mmGlPresets = () => [], pmPresetById = () => null;
const pmOwnWords = () => new Set(), mmSaved = () => [];
const mmKeep = () => {}, pmPreset = () => {};
const pmWrites = (f, c) => c.kind === 'car' && !!c.v?.modEdit;      // as the page's own
const pmDropEmpty = (f, c) => { if (c.kind === 'car' && draft.mm[c.v.key] && !Object.keys(draft.mm[c.v.key]).length) delete draft.mm[c.v.key]; };
const GE_GROUPS = [['wheels', 'Wheels', ['rims', 'wheel_rim_size']], ['front', 'Front and back', ['bumper_f']],
  ['finish', 'Part finishes', ['respray_ext_bonnet', 'respray_ext_mirrors', 'respray_ext_trim1']]];
const joaat = t => { let h = 0; for (const ch of String(t).toLowerCase()) { h = (h + ch.charCodeAt(0)) >>> 0; h = (h + (h << 10)) >>> 0; h = (h ^ (h >>> 6)) >>> 0; }
  h = (h + (h << 3)) >>> 0; h = (h ^ (h >>> 11)) >>> 0; h = (h + (h << 15)) >>> 0; return h.toString(16).padStart(8, '0'); };
// geSelect, the Mod shop's own, as it writes (parked cars with Experimental on; a car tried on keeps it for the view)
const geSelect = el => {
  const c = geCar(), slot = el.dataset.geSlot, part = el.value || null;
  selects.push([c.id, slot, el.value]);
  if (c.kind === 'model') { const set = {...(S.ga.ge.look[c.id] || {})}; if (part == null) delete set[slot]; else set[slot] = part; S.ga.ge.look[c.id] = set; return; }
  if (!EXP) return;
  const rec = c.v.mods?.slots?.[slot]?.part ?? null, set = {...(draft.mods[c.v.key] || {})};
  if (part === rec) delete set[slot]; else set[slot] = part;
  if (Object.keys(set).length) draft.mods[c.v.key] = set; else delete draft.mods[c.v.key];
};
eval(take("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO", '  function geEditor(s, plan) {') + `
  const s = {file: 'f'}, X = gaIndex();
  SD.state = 'ok';
  SD.d = {format: 'save-garage-studio-cars/1', slots: {}, names: {'0000000d': 'Gloss Carbon Door', '000000d2': 'Large Forged Dry Carbon', '0000000f': 'Stripe 2', '00000010': 'Stripe 10', '00000011': 'Stripe 1'},
    fit: {'0000000b': ['11223344', 'aabbccdd'], '0000000d': ['55667788', 'aabbccdd'], '000000d2': ['55667788', 'aabbccdd']},
    cars: {aabbccdd: {o: {bumper_f: ['0000000a', '0000000b', '0000000c'], doors: ['0000000d', '000000d2'], c0ffee00: ['0000000f', '00000010', '00000011']}, n: ['0000000c', '0000000f', '00000010', '00000011'],
      h: {mass: 1430, steer: 42.1, gears: 6, rpm: 7300, brake: 0.46, electric: false}},
      '11223344': {o: {bumper_f: ['0000000b', '0000000e']}, n: [], h: {mass: 2000, steer: 40}}, '55667788': {o: {doors: ['0000000d', '000000d2']}, n3d: true}}};
  assert.ok(stDataOk(SD.d)); assert.ok(!stDataOk({format: 'other', cars: {}, names: {}, fit: {}, slots: {}}));
  // carbon names and number sorting
  assert.equal(stCarbonName('Large Twill Weave Dry Carbon'), 'Carbon 2 Matte');
  assert.equal(stCarbonName('Forged Gloss Carbon'), 'Forged Carbon 1 Gloss');
  assert.equal(stCarbonName('Large Gloss Carbon'), 'Carbon 3 Gloss');
  assert.equal(stCarbonName('Gloss Red'), 'Gloss Red');
  assert.deepEqual(stNumSort(['000000s1', '000000s2', '000000s3'], p => NAMES[p]), ['000000s3', '000000s2', '000000s1']);
  assert.deepEqual(stNumSort(['x', 'y'], p => p), ['x', 'y']);                       // named parts stay as they are
  stAct({dataset: {act: 'st-enter'}});
  // EVERY OPTION LIST: the doors list (no Mod shop slot) in Body, shown only, its options named by the data
  ST.cat = 'body';
  let h = stEditor(s, {});
  assert.match(h, /data-act="st-open" data-slot="doors"/);
  assert.match(h, /<span class="st-row-t">Doors<\\/span><span class="st-row-tags">Experimental<\\/span>/);       // 1.57.0: saved as words, experimental
  assert.match(h, /Forged Carbon 2 Matte/);                     // the record's word of the list, by its carbon name
  ST.cat = 'more'; h = stEditor(s, {});
  assert.match(h, /<span class="st-row-t">Unnamed list c0ffee00<\\/span><span class="st-row-tags">Experimental · Not shown in 3D<\\/span>/);
  // a parked car: the extra list is saved as words (1.57.0), so with Experimental off it is disabled and says how to
  // unlock it; its options carry the fitment mark
  stAct({dataset: {act: 'st-open', slot: 'doors'}, querySelector: () => null});
  h = stEditor(s, {});
  assert.match(h, /data-act="st-chpick" data-slot="doors" data-p="0000000d" disabled/);
  assert.match(h, /A pick is saved as the car’s part words/);
  assert.match(h, /Turn on Experimental at the top of the Garage tab/);
  stAct({dataset: {act: 'st-chpick', slot: 'doors', p: '0000000d'}, querySelector: () => null});
  assert.deepEqual(draft.mm, {});                                // nothing with Experimental off
  EXP = true;
  stAct({dataset: {act: 'st-chpick', slot: 'doors', p: '0000000d'}, querySelector: () => ({textContent: 'Gloss Carbon Door'})});
  assert.deepEqual(draft.mm['00000001']['ch:doors'], {clean: true, x: true, from: '', ch: 'doors', put: ['0000000d'], drop: ['000000d2']});
  h = stEditor(s, {}); assert.match(h, /data-act="st-chpick" data-slot="doors" data-p="0000000d" >/);
  stAct({dataset: {act: 'st-undo'}});
  assert.deepEqual(draft.mm, {});
  EXP = false;
  assert.match(h, /title="Also on: Comet"/);
  // the sizing list (Mod shop slot) is number-sorted
  ST.slot = 'wheel_rim_size'; h = stEditor(s, {});
  assert.ok(h.indexOf('Sizing: 1<') < h.indexOf('Sizing: 2<') && h.indexOf('Sizing: 2<') < h.indexOf('Sizing: 10<'));
  // the bumper: the Mod shop's two options live with Experimental on, the data's third shown only, not shown in 3D
  EXP = true;
  ST.slot = 'bumper_f'; h = stEditor(s, {});
  assert.match(h, /data-slot="bumper_f" data-p="0000000b" >/);
  assert.match(h, /More options of this car/);
  // the data's third option is saved as words (1.57.0, Experimental, which is on here)
  assert.match(h, /data-act="st-chpick" data-slot="bumper_f" data-p="0000000c" >\\s*<span class="st-opt-t"><span class="st-opt-n" data-no-i18n>Option 3<\\/span><span class="st-opt-sub">No 3D preview for this one<\\/span><\\/span>/);   // 1.57.1: the note under the name
  assert.match(h, /data-p="0000000b" >[\\s\\S]*?Also on: Elegy/);
  // the unnamed list, number-sorted by the data's names
  ST.slot = 'c0ffee00'; h = stEditor(s, {});
  assert.ok(h.indexOf('Stripe 1<') < h.indexOf('Stripe 2<') && h.indexOf('Stripe 2<') < h.indexOf('Stripe 10<'));
  // a car tried on: the extra list is live and a pick is kept for the 3D view (geSelect), never written
  S.ga.ge.sel = 'm:aabbccdd'; ST.slot = 'doors'; h = stEditor(s, {});
  assert.match(h, /data-slot="doors" data-p="0000000d" >/);
  stAct({dataset: {act: 'st-pick', slot: 'doors', p: '0000000d'}, querySelector: () => ({textContent: 'Gloss Carbon Door'})});
  assert.deepEqual(S.ga.ge.look['m:aabbccdd'], {doors: '0000000d'});
  assert.equal(ST.toast.text, 'Doors: Gloss Carbon Door');
  assert.deepEqual(draft.mods, {});
  S.ga.ge.sel = 'v:00000001'; ST.slot = '';
  // HANDLING in the Car section; the cars sharing parts lead the Merge list (1.57.0: expcodes' flow)
  ST.cat = 'car'; h = stEditor(s, {});
  assert.match(h, /Handling/); assert.match(h, /Weight[\\s\\S]*?1,430 kg/); assert.match(h, /Steering angle[\\s\\S]*?42.1°/); assert.match(h, /Forward gears/);
  assert.deepEqual(stFitCars('aabbccdd'), [['55667788', 2], ['11223344', 1]]);
  ST.cat = 'merge'; h = stEditor(s, {});
  assert.match(h, /data-act="st-mg-from" data-m="55667788"[\\s\\S]*?2 shared parts/);
  ST.cat = 'car';
  assert.equal(stHandUi({model: '55667788'}), '');
  assert.equal(stHandRank('mass', 1430), 0); assert.equal(stHandRank('mass', 2000), 100);
  // BACK TO FACTORY: nothing to do yet; then a bumper and a finish picked, and back, as one Undo step
  assert.equal(stFreshN(s, car), 0);
  stAct({dataset: {act: 'st-pick', slot: 'bumper_f', p: '0000000b'}, querySelector: () => ({textContent: 'b'})});
  stAct({dataset: {act: 'st-pick', slot: 'respray_ext_mirrors', p: '000000b1'}, querySelector: () => ({textContent: 'c'})});
  assert.deepEqual(draft.mods['00000001'], {bumper_f: '0000000b', respray_ext_mirrors: '000000b1'});
  h = stEditor(s, {}); assert.match(h, /data-act="st-fresh"/); assert.doesNotMatch(h, /data-act="st-fresh" disabled/);
  assert.deepEqual(stFreshPlan(s, car), [['bumper_f', '0000000a'], ['respray_ext_mirrors', '']]);
  const n0 = ST.hist.length;
  stAct({dataset: {act: 'st-fresh'}});
  assert.equal(draft.mods['00000001'], undefined);
  assert.equal(ST.hist.length, n0 + 1); assert.equal(ST.toast.text, 'Back to factory');
  stAct({dataset: {act: 'st-undo'}});
  assert.deepEqual(draft.mods['00000001'], {bumper_f: '0000000b', respray_ext_mirrors: '000000b1'});
  // FULL CARBON: three finishes, each to its nearest carbon; Back to saved puts the save's own back
  ST.cat = 'paint'; h = stEditor(s, {});
  assert.match(h, /Full carbon/); assert.match(h, /data-act="st-carbon" data-v="Twill Weave Gloss Carbon"\\s+data-no-i18n>Carbon 1 Gloss</);
  stAct({dataset: {act: 'st-carbon', v: 'Twill Weave Gloss Carbon'}});
  assert.deepEqual(draft.mods['00000001'], {bumper_f: '0000000b', respray_ext_bonnet: '000000a1', respray_ext_mirrors: '000000b1', respray_ext_trim1: '000000c2'});
  assert.equal(ST.toast.text, 'Full carbon: Carbon 1 Gloss');
  h = stEditor(s, {}); assert.match(h, /st-chip is-on" data-act="st-carbon" data-v="Twill Weave Gloss Carbon"/);
  stAct({dataset: {act: 'st-carbon', v: ''}});
  assert.deepEqual(draft.mods['00000001'], {bumper_f: '0000000b'});
  // PRESETS: save this car (its parts that aren't factory), as a code, read back, applied to the other car
  stAct({dataset: {act: 'st-pick', slot: 'respray_ext_mirrors', p: '000000b2'}, querySelector: () => ({textContent: 'c'})});
  ST.cat = 'presets'; h = stEditor(s, {});
  assert.match(h, /My presets/); assert.match(h, /data-act="st-pre-save" >[\\s\\S]*?\\(2\\)/);
  INPUTS.name = 'Street look';
  stAct({dataset: {act: 'st-pre-save'}});
  const saved = stPreAll();
  assert.equal(saved.length, 1); assert.equal(saved[0].name, 'Street look');
  assert.deepEqual(saved[0].items, [[joaat('bumper_f'), '0000000b'], [joaat('respray_ext_mirrors'), '000000b2']]);
  stAct({dataset: {act: 'st-pre-code', id: saved[0].id}});
  const code = ST.preCode.code;
  assert.match(code, /^SGP3-[0-9A-HJKMNP-TV-Z]{1,5}(-[0-9A-HJKMNP-TV-Z]{1,5})*$/);   // 1.57.0: SGP3
  const back = stPreRead(' ' + code.slice(0, 20) + '\\n' + code.slice(20) + ' ');
  // as SGP2: each word is in one list of the Banshee, so it goes in alone and its list is found from it on apply
  assert.equal(back.p.name, 'Street look'); assert.equal(back.p.model, 'aabbccdd'); assert.deepEqual(back.p.items, [['', '0000000b'], ['', '000000b2']]);
  // without the car's lists every part keeps its list (the code is then longer)
  const pinned = stPreRead(stPreCode(saved[0], null));
  assert.deepEqual(pinned.p.items, saved[0].items);
  assert.ok(code.length < stPreCode(saved[0], null).length);
  // a word in two lists of the car keeps its list; a list set to stock is its joaat
  const two = stPreCode({name: 'x', model: 'aabbccdd', items: [[joaat('bumper_f'), ''], [joaat('respray_ext_mirrors'), '000000b1']]},
    [{options: ['000000b1']}, {options: ['000000b1', '0000000a']}]);
  assert.deepEqual(stPreRead(two).p.items, [[joaat('respray_ext_mirrors'), '000000b1'], [joaat('bumper_f'), '']]);
  // an SGP1 code (1.57.0 before this) and an SGP2 code (before sharecode2-157) still import as they were
  const sgp2 = (() => { const keep = globalThis.SGShareCode; globalThis.SGShareCode = null; try { return stPreCode(saved[0], SLOTS.aabbccdd); } finally { globalThis.SGShareCode = keep; } })();
  assert.match(sgp2, /^SGP2-[A-Za-z0-9_-]+$/);
  assert.deepEqual(stPreRead(sgp2).p.items, back.p.items); assert.equal(stPreRead(sgp2).p.name, 'Street look');
  // (these test words are in no table, so here SGP3 is no shorter; tests/test_sharecode2.py measures real presets)
  const b1 = [1, 3, 120, 121, 122, 0xaa, 0xbb, 0xcc, 0xdd, 1, ...[0, 0, 0, 1], ...[0, 0, 0, 0x0b]];
  const sgp1 = 'SGP1-' + stB64(Uint8Array.from([...b1, ...stU32(stCrc(Uint8Array.from([...'SGP1'].map(c => c.charCodeAt(0)).concat(b1))))]));
  assert.deepEqual(stPreRead(sgp1).p.items, [['00000001', '0000000b']]); assert.equal(stPreRead(sgp1).p.name, 'xyz');
  // every way a code is refused, nothing added
  const vehicle = 'SGV1-' + stB64(Uint8Array.from([1, 2, 3, 4, 5, 6, 7, 8, 9]));
  assert.deepEqual(stPreRead(vehicle), {err: 'vehicle'});
  assert.deepEqual(stPreRead('SG1-L-AAAAAAAAAAAA'), {err: 'outfit'});
  assert.deepEqual(stPreRead('SGT3.AAAAAAAAAAAAAAAAAAAA'), {err: 'hq'});         // presetcode-160: the high-quality studio's code, said so
  assert.deepEqual(stPreRead('SGP4-' + code.slice(5)), {err: 'version'});
  assert.deepEqual(stPreRead(code.toLowerCase()).p.items, back.p.items);                // any case, dashes or not
  assert.deepEqual(stPreRead(code.slice(0, 5) + code.slice(5).replace(/-/g, '')).p.items, back.p.items);
  assert.deepEqual(stPreRead('SGP3-' + code.slice(5).replace(/-/g, '').slice(0, -1)), {err: 'bad'});
  assert.deepEqual(stPreRead('SGP1-' + code.slice(5)), {err: 'bad'});
  assert.deepEqual(stPreRead(''), {err: 'empty'});
  const flip = code.slice(0, 12) + (code[12] === 'A' ? 'B' : 'A') + code.slice(13);
  assert.deepEqual(stPreRead(flip), {err: 'bad'});
  assert.deepEqual(stPreRead(code.slice(0, -3)), {err: 'bad'});
  INPUTS.code = vehicle; stAct({dataset: {act: 'st-pre-import'}});
  assert.equal(ST.preErr, 'vehicle'); assert.equal(stPreAll().length, 1);
  h = stEditor(s, {}); assert.match(h, /role="alert">That is a vehicle code. Preset codes start with SGP./);
  INPUTS.code = code; stAct({dataset: {act: 'st-pre-import'}});
  assert.equal(ST.preErr, ''); assert.equal(stPreAll().length, 2); assert.equal(stPreAll()[0].shared, true);
  // applied to the Elegy: its bumper list has the part, it has no mirror finish (left out); one Undo step
  S.ga.ge.sel = 'v:00000002';
  const n1 = ST.hist.length;
  stAct({dataset: {act: 'st-pre-apply', id: stPreAll()[0].id}});
  assert.deepEqual(draft.mods['00000002'], {bumper_f: '0000000b'});
  assert.equal(ST.hist.length, n1 + 1); assert.match(ST.toast.text, /left out: 1/);
  // Experimental off: nothing is written and the buttons are off
  EXP = false;
  stAct({dataset: {act: 'st-undo'}});
  assert.equal(draft.mods['00000002'], undefined);
  const n2 = ST.hist.length;
  stAct({dataset: {act: 'st-pre-apply', id: stPreAll()[0].id}});
  assert.equal(draft.mods['00000002'], undefined); assert.equal(ST.hist.length, n2);
  h = stEditor(s, {}); assert.match(h, /data-act="st-pre-apply" data-id="[^"]+" disabled/);
  S.ga.ge.sel = 'v:00000001'; ST.cat = 'car'; h = stEditor(s, {});
  assert.match(h, /data-act="st-fresh" disabled/);
  stAct({dataset: {act: 'st-pre-del', id: stPreAll()[0].id}}); assert.equal(stPreAll().length, 1);
  console.log(JSON.stringify({code, model: 'aabbccdd', items: saved[0].items}));
`);
"""


class StudioData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATA.read_text('utf-8'))

    def test_shape(self):
        d = self.d
        self.assertEqual(d['format'], 'save-garage-studio-cars/1')
        self.assertIn("Save Garage's own game extraction", d['about'])
        self.assertEqual(set(d), {'format', 'about', 'stats', 'slots', 'cars', 'names', 'fit'})
        self.assertGreater(len(d['cars']), 300)
        for mh, c in d['cars'].items():
            self.assertRegex(mh, HEX8)
            self.assertLessEqual(set(c), {'o', 'n', 'n3d', 'h'})
            self.assertTrue(c['o'], mh)
            words = set()
            for slot, ws in c['o'].items():
                self.assertRegex(slot, r'^[a-z0-9_]{1,40}$')
                self.assertEqual(ws, sorted(set(ws)), (mh, slot))
                for w in ws:
                    self.assertRegex(w, HEX8)
                words |= set(ws)
            self.assertLessEqual(set(c.get('n', [])), words, mh)
            self.assertFalse('n' in c and 'n3d' in c, mh)
            for k, v in (c.get('h') or {}).items():
                self.assertIn(k, {'mass', 'drag', 'steer', 'brake', 'handbrake', 'brakeFront', 'gripFront', 'gears', 'electric', 'tank', 'rpm',
                                  'peakRpm', 'dmgCollision', 'dmgDeform', 'dmgEngine', 'dmgWeapon',
                                  'torque', 'drive', 'tractionLoss'})        # 1.57.0: the estimated stat bars' (VEHICLE STATS)
                self.assertIsInstance(v, bool if k == 'electric' else (int, float))
        for w, name in d['names'].items():
            self.assertRegex(w, HEX8)
            self.assertTrue(name.strip())
        for w, ms in d['fit'].items():
            self.assertRegex(w, HEX8)
            self.assertGreaterEqual(len(ms), 2)
            for m in ms:
                self.assertIn(w, {x for ws in d['cars'][m]['o'].values() for x in ws})
        for h, name in d['slots'].items():
            self.assertRegex(h, HEX8)
        st = d['stats']
        self.assertEqual(st['cars'], len(d['cars']))
        self.assertEqual(st['fitWords'], len(d['fit']))
        self.assertGreater(st['handling'], 250)
        self.assertGreater(st['labelled'], 5000)

    def test_handling_is_plausible(self):
        # every value in range, and the Carbon RS motorbike as the game's handling data has it
        hs = [c['h'] for c in self.d['cars'].values() if 'h' in c]
        self.assertTrue(all(0 < h.get('mass', 1) < 1000000 for h in hs))     # trains and planes are heavy
        self.assertTrue(all(0 <= h.get('steer', 0) <= 90 for h in hs))
        self.assertEqual(self.d['cars']['00abb0c0']['h']['mass'], 265)
        self.assertEqual(self.d['cars']['00abb0c0']['h']['steer'], 40.1)

    def test_known_slot_names_hash(self):
        import money
        for h, name in self.d['slots'].items():
            if name != h:
                self.assertEqual('%08x' % money.joaat(name), h, name)

    def test_generator_documents_its_inputs(self):
        gen = (ROOT / 'tools' / 'gen_studiocars.py').read_text('utf-8')
        for word in ('vehicles.json', 'manifest.json', 'catalog_sp.json', 'american_final.rpf', '1c35b000', "Save Garage's own"):
            self.assertIn(word, gen)
        self.assertNotIn('mm-hq', gen)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class StudioListsBehaviour(unittest.TestCase):
    def test_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        type(self).code = out['code']
        # the SGP3 code's layout and checksum, read here with the engine's sharecode2 (docs: ui/sharecode2.js)
        v, n = sc2.from_crockford('SGP3', out['code'].split('-', 1)[1])
        rd = sc2.Reader(v, n)
        t = sc2.get_set(rd)
        self.assertEqual('%08x' % sc2.get_ref(rd, 'models', t), out['model'])
        self.assertEqual(rd.get(1), 0)                                       # the name in 6 bits a character
        name = ''.join(' abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-'[rd.get(6)] for _ in range(rd.gamma()))
        self.assertEqual(name, 'Street look')
        # the words alone (each a place in the parts table, or written whole), then no pairs and no stock lists
        k = len(out['items'])
        self.assertEqual(rd.gamma(), k)
        self.assertEqual(['%08x' % sc2.get_ref(rd, 'parts', t) for _ in range(k)], [w for _, w in out['items']])
        self.assertEqual((rd.gamma(), rd.gamma()), (0, 0))
        sc2.end(rd)

    def test_old_readers_refuse_the_preset_code(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        code = json.loads(r.stdout.strip().splitlines()[-1])['code']
        for decode in (vs.decode, osh.decode):
            with self.assertRaises(fl.FeatureError) as cm:
                decode(code)
            self.assertEqual(str(cm.exception), 'share_not_code')
            with self.assertRaises(fl.FeatureError) as cm:
                decode(code.lower())
            self.assertEqual(str(cm.exception), 'share_not_code')


class OldVersionsReject(unittest.TestCase):
    def test_156_readers_are_these(self):
        """The vehicle and outfit code readers 1.56.0 shipped refuse an SGP code as "not a code" (an error, no change to
        the save). Checked against the v1.56.0 tag where the git history is at hand. 1.57.0's outfit reader still has
        1.56.0's SG1 reader unchanged (outfitshare._decode, behind the SG2 one); its vehicle reader reads SGV2 first
        (sharecode2-157), and every SGP code is "not a code" to both (test_old_readers_refuse_the_preset_code)."""
        if not shutil.which('git') or not (ROOT / '.git').exists():
            self.skipTest('no git history here')
        for path, fn in (('engine/vehicleshare.py', 'decode'), ('engine/outfitshare.py', '_decode')):
            r = subprocess.run(['git', 'show', 'v1.56.0:' + path], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
            if r.returncode:
                self.skipTest('no v1.56.0 tag here')
            old = r.stdout
            new = (ROOT / path).read_text('utf-8')
            body = lambda t: t[t.index('def %s(' % fn):t.index('\ndef ', t.index('def %s(' % fn) + 1)]
            if fn == '_decode':
                self.assertEqual(body(old), body(new), path)
            # the prefix test those readers start with: an SGP code matches neither
            for pat in re.findall(r"re\.fullmatch\(r'([^']+)'", body(old)):
                for code in ('SGP1-AAAAAAAAAAAAAAAAAAAA', 'SGP2-AAAAAAAAAAAAAAAAAAAA', 'SGP3-0AB12-CDE34-FGH56'):
                    self.assertIsNone(re.fullmatch(pat, code), pat)


class StudioListsWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')
        cls.block = cls.app[cls.app.index("  // ---- EXPCODES' FORK: STUDIO LISTS"):cls.app.index('  // a snapshot of what the studio can change')]
        i = cls.app.index('  function stAct(b) {')
        cls.act = cls.app[i:cls.app.index('\n  }\n', i)]

    def test_writes_only_through_the_mod_shop(self):
        # 1.57.0 (STUDIO PARITY, deliberately changed): besides the Mod shop's own edit (geSelect), the studio now saves a
        # list's pick as words ('ch:<slot>') and merges other cars' parts, both through Merge Cars' store (pmStore,
        # written as mmSwaps); a list pick and a fitment merge carry x (EXPERIMENTAL). Nothing else is written.
        self.assertNotIn('api(', self.block)
        self.assertNotIn('g.mm', self.block.replace('gaDraft(file).mm?.', ''))
        par = self.block[self.block.index("  // ---- EXPCODES' FORK 1.57.0, STUDIO PARITY"):self.block.index('  // BACK TO FACTORY')]
        self.assertIn("store[k] = {clean: true, x: true, from: '', ch: sl.slot", par)
        self.assertIn('if (fit) { e.x = true; e.fit = slot; }', par)
        # stChPut, stFitClash, stMgPick; 1.57.0 garagefeel: stHmvPick (handling from other cars) and a ready-made
        # preset's finish in place of the car's own (stPreApply), both x (tests/test_garage_handling_157.py)
        self.assertEqual(len(re.findall(r'pmStore\(s\.file, car, true\)', self.block)), 5)
        self.assertIn("nodraw: true, mg: true, x: true, hand: k}", self.block)
        self.assertIn("put: [part], drop: own.filter(x => x !== part), nodraw: true, mg: true, x: true}", self.block)
        self.assertEqual(len(re.findall(r'geSelect\(\{dataset: \{geSlot: ', self.block)), 3)   # back to factory, full carbon, a preset
        self.assertNotIn('g.mods', self.act[self.act.index("'st-fresh'"):self.act.index("'st-undo'")])
        self.assertIn("fetch('studio/studio-cars.json')", self.block)
        self.assertNotIn('mm-hq', self.block)
        self.assertNotIn("'SGT", self.block)

    def test_credit(self):
        credits = (ROOT / 'CREDITS.md').read_text('utf-8')
        self.assertIn('custom presets', credits)
        self.assertIn('ui/studio/studio-cars.json', credits)
        self.assertIn('expcodes', self.block.split('\n')[0] + self.block.split('\n')[1])
        css = (ROOT / 'ui' / 'mm-studio.css').read_text('utf-8')
        self.assertIn('second 1.57.0 port', css.split('*/')[0])

    def test_strings_in_all_thirteen_languages(self):
        consts = re.findall(r"const (?:ST_EXTRA_NOTE|ST_EXTRA_TRY|ST_HAND_NOTE|ST_FIT_NOTE|ST_PRE_NOTE) = '((?:[^'\\]|\\.)*)'", self.block)
        self.assertEqual(len(consts), 5)
        err = dict(re.findall(r"(\w+): '((?:[^'\\]|\\.)*)'", self.block[self.block.index('const ST_PRE_ERR'):self.block.index('// a code ->')]))
        hand = re.findall(r"\['\w+', '([^']+)', '[^']*', \d\]", self.block[self.block.index('const ST_HAND = '):self.block.index('const ST_HAND_NOTE')])
        names = re.findall(r"\w+: '([^']+)'", self.block[self.block.index('const ST_SLOT_NAMES'):self.block.index('const ST_EXTRA_GROUP')])
        calls = re.findall(r"T\('((?:[^'\\]|\\.)*)'\)", self.block + self.act)
        new = set(consts) | set(err.values()) | set(hand) | set(names) | set(calls) | {
            'Nothing changed: this car’s lists don’t have the preset’s parts, or they are on already.', 'Nothing changed on this car.',
            'Shown only', 'Not shown in 3D', 'More options of this car', 'Back to factory', 'Also on',
            'The 3D view can’t draw this list, so a pick doesn’t change the car on screen.',
            'Every part back to the car’s factory one, on this car only, through the Mod shop. Written when you save edits.'}
        self.assertGreater(len(new), 150)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertNotIn('—', s)
                self.assertTrue(d.get(s), (lang, s[:50]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))


if __name__ == '__main__':
    unittest.main()
