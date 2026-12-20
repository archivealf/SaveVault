# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Merge Cars' Workbench, 1.57.0: Stickers, stacked liveries, aircraft and boat liveries, "every car" and the Glitch lab
(wheel and window glitches, glitch roulette). From expcodes' fork (github.com/expcodes/save-garage, my-mods
branch, 1.56.0 updates 1 to 3), ported with credit; every list is built from Save Garage's own 3D data and the save's
catalogue. Checked in Node.js on the page's own code with the rest of the page stubbed:

- EXPERIMENTAL: with the Garage's switch off nothing goes on (a glitch preset, a sticker, stacking, every car, the
  roulette), and the page says how to unlock it; with it on each entry is marked x; taking off always works;
- the aircraft and boat liveries come from the data's classes and livery slots (a car's own class never);
- stickers skip trailers and train cars and the livery slot; "every car" reaches only the cars read() lets the page
  write (modEdit and a record id), never another, and puts at most MM_CAP words in one entry;
- taking things off every car drops the words saved earlier, but never a word of the car's own model;
- the roulette gives each writable car a different test; the wheel glitches are offered only where the data has their
  words;
- the static wiring: the Workbench tabs, every new pm-* action has a branch, the credit, the 14 languages."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']

SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); if (i < 0 || j < 0) throw new Error('no ' + a); return js.slice(i, j); };
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, ic = n => `<i data-ic="${n}"></i>`, nf = new Intl.NumberFormat('en'), riskTag = () => '<span class="risk"></span>';
const PM_BADGE = '';
const document = {addEventListener() {}};
let EXP = false, confirms = 0;
const confirm = () => { confirms++; return true; };
const gaExpSaved = () => EXP;
const GE = {msg: ''};
const MMT = {y: {}};
const S = {ga: {ge: {pm: {}}}, garage: {f: {catalogue: true, vehicles: [
  {key: '00000001', model: 'c1e908d2', modEdit: true, label: 'Banshee', mods: {words: ['0000aaaa', 'decal001', 'own00001']}},
  {key: '00000002', model: 'c1e908d2', modEdit: true, label: 'Comet', mods: {words: []}},
  {key: '00000003', model: 'c1e908d2', modEdit: false, label: 'Not parked', mods: {words: []}},
  {model: 'c1e908d2', modEdit: true, label: 'No record'}]}}};
const CLASSES = {c1e908d2: {class: 'Sports', label: 'Banshee'}, '97e55d11': {class: 'Aircraft', label: 'Mammatus'}, c2974024: {class: 'Watercraft', label: 'Seashark'},
  ea794ba2: {class: 'Trailers', label: 'Livestock trailer'}, '35ed670b': {class: 'Trucks', label: 'Mule'}, '7074f39d': {class: 'Industrial', label: 'Bulldozer'}};
const gaIndex = () => ({byId: new Map(Object.entries(CLASSES))});
const MAN = {
  c1e908d2: {name: 'Banshee', slotNames: {l0: 'livery'}, mods: {own00001: {slot: 'l0'}}, decals: {}},
  '97e55d11': {name: 'Mammatus', slotNames: {l1: 'livery', r1: 'rims'}, mods: {b856fb34: {slot: 'l1'}, '5efc84a9': {slot: 'l1'}, rimm0001: {slot: 'r1'}}, decals: {}},
  c2974024: {name: 'Seashark', slotNames: {l2: 'livery'}, mods: {b57503d2: {slot: 'l2'}}, decals: {}},
  ea794ba2: {name: 'Livestock trailer', slotNames: {x: 'decal_x'}, mods: {}, decals: {'70c21975': {slot: 'x'}, decal001: {slot: 'x'}}},
  '35ed670b': {name: 'Mule', slotNames: {y: 'decal_y', w: 'windows', t: 'tyres'}, mods: {'2c16065c': {slot: 'y'}, win00001: {slot: 'w'}, tyre0001: {slot: 't'}}, decals: {'2c16065c': {slot: 'y'}, mulest01: {slot: 'y'}, mulest02: {slot: 'y'}}},
  '7074f39d': {name: 'Bulldozer', slotNames: {r: 'rims'}, mods: {b28fba01: {slot: 'r'}}, decals: {}}};
const pmGarage = () => MAN;
const draft = {mm: {}};
const gaDraft = () => draft;
const pmWrites = (file, car) => car.kind === 'car' && !!car.v.modEdit;
const pmStore = (file, car, make) => { if (pmWrites(file, car)) { if (make) draft.mm[car.v.key] ||= {}; return draft.mm[car.v.key] || {}; } S.ga.ge.pm[car.id] ||= {}; return S.ga.ge.pm[car.id]; };
const pmDropEmpty = (file, car) => { if (car.kind === 'car' && draft.mm[car.v.key] && !Object.keys(draft.mm[car.v.key]).length) delete draft.mm[car.v.key]; };
const pmOwnWords = (file, model) => new Set(Object.keys(MAN[model]?.mods || {}));
const PM_NEVER = new Set(['499debec']);
let afters = 0;
const pmAfter = (s, car) => { afters++; pmDropEmpty(s.file, car); }, mmKeep = () => {}, gaTidy = () => {}, renderPending = () => {}, renderCounts = () => {}, geRefresh = () => {};
const geSource = () => ({gv: {mods: {}, configs: {}}});
const pmWords = (car, src, m) => ({put: [m.part], drop: []});
const gaArt = () => false, gaPicImg = () => '<img>';
eval(take("  // EXPCODES' FORK 1.57.0: the wheel and window glitch presets (PM_PRESETS above)", "  // EXPCODES' FORK: PRESET EDITOR") +
  take('  const PM_PRESETS = [', "  // EXPCODES' FORK: RANDOMIZE") +
  take("  // ---- EXPCODES' FORK 1.57.0: STICKERS, STACKED LIVERIES", "  // EXPCODES' FORK: what this car has from expcodes' fork") + `
  const s = {file: 'f'}, car = {kind: 'car', v: S.garage.f.vehicles[0], model: 'c1e908d2', id: 'v:00000001'};
  // the aircraft and boat liveries: from the data's classes and livery slots, aircraft first; never a road car's
  const gl = mmGlPresets();
  assert.deepEqual(gl.map(p => p.id), ['gl_5efc84a9', 'gl_b856fb34', 'gl_b57503d2']);
  assert.equal(gl[0].name, 'Mammatus livery 1'); assert.equal(gl[2].name, 'Seashark livery');
  assert.ok(gl.every(p => p.glitch && mmXPreset(p)));
  // EXPERIMENTAL OFF: nothing goes on, and the page says why
  pmPreset(s, car, 'invtyres'); assert.deepEqual(draft.mm, {}); assert.equal(GE.msg, MM_X_OFF);
  pmPreset(s, car, 'gl_b856fb34'); assert.deepEqual(draft.mm, {});
  mmEveryAll(s, 'liv', true); mmGxAct(s, true, 'big'); mmWheelEvery(s, 'invtyres', true);
  assert.deepEqual(draft.mm, {}); assert.equal(confirms, 0);
  let h = mmStickers(s, car, x => MAN[x]?.name || x);
  assert.match(h, /data-act="pm-stkall" disabled/); assert.match(h, /Turn on Experimental at the top of the Garage tab/);
  assert.match(mmLab(s, car), /data-act="pm-gx" data-on="1" data-round="big" disabled/);
  // EXPERIMENTAL ON
  EXP = true;
  pmPreset(s, car, 'invtyres');
  assert.deepEqual(draft.mm['00000001']['perf:invtyres'], {perf: true, from: 'ea794ba2', name: 'Invisible tyres', put: ['70c21975'], drop: [], rows: [], x: true});
  pmPreset(s, car, 'gl_b856fb34');
  assert.equal(draft.mm['00000001'].l1.part, 'b856fb34'); assert.ok(draft.mm['00000001'].l1.x);
  // taking off works with the switch off too
  EXP = false; pmPreset(s, car, 'invtyres'); pmPreset(s, car, 'gl_b856fb34'); assert.deepEqual(draft.mm, {}); EXP = true;
  // a wheel glitch whose word Save Garage's data lacks is not offered
  assert.ok(mmPresetOk(pmPresetById('invtyres'))); assert.ok(!mmPresetOk(pmPresetById('widetyres')));
  assert.doesNotMatch(mmWheelCard(s, car), /Wide balloon tyres/); assert.match(mmWheelCard(s, car), /Invisible tyres/);
  // STICKERS: trailers left out, the livery slot too; one goes on next to everything, marked x
  const stk = mmStkCars(); assert.deepEqual(stk.map(x => x.h), ['35ed670b']);
  assert.deepEqual(stk[0].ws, ['2c16065c', 'mulest01', 'mulest02']);
  mmStkPut(pmStore('f', car, true), '35ed670b', 'mulest01');
  assert.deepEqual(draft.mm['00000001']['stk:mulest01'], {x: true, from: '35ed670b', slot: 'y', part: 'mulest01', put: ['mulest01'], drop: []});
  // STACKING: next to each other, none taken out, not drawn (test)
  mmStackAct(s, car, 'air');
  const lst = Object.entries(draft.mm['00000001']).filter(([k]) => k.startsWith('lst:'));
  assert.equal(lst.length, 3); assert.ok(lst.every(([, m]) => m.test && m.x && !m.drop.length));
  mmStackAct(s, car, 'off'); assert.ok(!Object.keys(draft.mm['00000001']).some(k => k.startsWith('lst:')));
  // EVERY CAR: only the writable cars (a parked car with a record id); MM_CAP words at most
  MMT.stkCar = '35ed670b'; mmEveryAll(s, 'stk', true);
  assert.deepEqual(Object.keys(draft.mm).sort(), ['00000001', '00000002']);
  assert.deepEqual(draft.mm['00000002']['stk-all'].put, ['2c16065c', 'mulest01', 'mulest02']);
  assert.ok(draft.mm['00000002']['stk-all'].x && draft.mm['00000002']['stk-all'].test);
  // off every car: the sticker saved in the Banshee's record (decal001, the trailer's) is dropped; its own word stays
  mmEveryAll(s, 'stk', false);
  assert.deepEqual(draft.mm['00000001']['stk-off'].drop, ['decal001']);
  assert.ok(!draft.mm['00000001']['stk:mulest01'] && !draft.mm['00000002']);
  delete draft.mm['00000001'];
  // THE ROULETTE: a different test per writable car, from the data's classes
  mmGxAct(s, true, 'big');
  const g1 = draft.mm['00000001'].gx, g2 = draft.mm['00000002'].gx;
  assert.ok(g1 && g2 && g1.name !== g2.name && g1.x && g2.x && g1.test);
  assert.ok(g1.put.length <= MM_CAP);
  assert.deepEqual(mmGxRound('w').map(g => g.ws), [['win00001']]);
  assert.ok(mmGxRound('wh').some(g => g.h === '7074f39d'));
  mmGxAct(s, false); assert.ok(!draft.mm['00000002'] && !draft.mm['00000001']?.gx);
  // the per-car cap the engine keeps (SWAP_MAX)
  assert.equal(MM_CAP <= 250, true);
  console.log('ok');
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Behaviour(unittest.TestCase):
    def test_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn('ok', r.stdout)


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')

    def _fn_body(self, name):
        i = self.app.index('function %s(' % name)
        return self.app[i:self.app.index('\n  function ', i + 1)]

    def test_tabs_and_handlers(self):
        bar = self._fn_body('mmTabBar')
        self.assertIn("['stk', '🏷', 'Stickers', stks], ['lab', '⚡', 'Glitch lab', 0]", bar)
        mm = self._fn_body('mmEditor')                      # each tab has its pane
        self.assertIn("stk: () => pmPanel(s, car, src, 'stk')", mm)
        self.assertIn("lab: () => pmPanel(s, car, src, 'lab')", mm)
        handled = set(re.findall(r"'(pm-[a-z0-9-]+)'", self._fn_body('pmAct')))
        block = self.app[self.app.index("  // ---- EXPCODES' FORK 1.57.0: STICKERS, STACKED LIVERIES"):self.app.index("  // EXPCODES' FORK: what this car has from expcodes' fork")]
        rendered = set(re.findall(r'data-act="(pm-[a-z0-9-]+)"', block))
        self.assertTrue(rendered)
        self.assertEqual(sorted(rendered - handled), [])

    def test_no_pack_data(self):
        # the high-quality car files (ui/mm-hq) are imported on each PC (engine/mmhq.py), never in the repo or a package
        self.assertIn('/ui/mm-hq/', (ROOT / '.gitignore').read_text('utf-8'))
        self.assertIn('rm -rf "$1/ui/mm-hq"', (ROOT / 'scripts' / 'package_release.sh').read_text('utf-8'))
        self.assertNotIn('cloudhexer', self.app.lower())
        self.assertNotIn('MM_LIV_COL', self.app)          # the fork's colour list, measured from files we don't use

    def test_credit(self):
        credits = (ROOT / 'CREDITS.md').read_text('utf-8')
        self.assertIn('Glitch lab', credits)
        self.assertIn('STICKERS, STACKED LIVERIES, AIRCRAFT AND BOAT LIVERIES, EVERY CAR AND THE GLITCH LAB. From', self.app)

    def test_strings_in_all_thirteen_languages(self):
        block = self.app[self.app.index("  // ---- EXPCODES' FORK 1.57.0: STICKERS, STACKED LIVERIES"):self.app.index("  // EXPCODES' FORK: what this car has from expcodes' fork")]
        keys = set(re.findall(r"T\('((?:[^'\\]|\\.)*)'\)", block))
        keys |= set(re.findall(r"\['(?:big|w|wh|wh2|combo)', '((?:[^'\\]|\\.)*)'\]", block))
        keys |= set(re.findall(r"const (?:MM_X_OFF|MM_X_NOTE) = '((?:[^'\\]|\\.)*)'", block))
        keys |= {'Glitch lab', 'Stickers', 'Glitched tires', 'Wheel and window glitches', 'On this car: take it off', 'This car'}
        self.assertGreater(len(keys), 40)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            missing = [k for k in keys if k not in d]
            self.assertEqual(missing, [], lang)
            self.assertFalse(any('—' in d[k] for k in keys), lang)


if __name__ == '__main__':
    unittest.main()
