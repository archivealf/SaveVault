# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (studiomerge): the Mod shop merged into the Car Editor Studio (from expcodes' fork), the Garage's one car
editor. Every Mod shop feature is reached in the studio and goes through the Mod shop's own code, so it writes the
same draft edits as before (and so the same save writes: garage.py takes the same request). Checked here, in Node.js
on the page's own code (stEditor and stAct with the real geAct and geSelect, the rest of the page stubbed):

- a slot pick in the studio is geSelect's edit, identical to the Mod shop's list (Experimental only);
- Force any part: the switch is in the studio's Car section, writes g.modsForce as the Mod shop did, lists Factory on a
  slot that can't be empty, and is one studio Undo step;
- Parts from other cars (1.55.0): the section is under Merge; Fit writes g.swaps as before, one Undo step;
  Undo changes to this car takes them off as the Mod shop's did;
- the wheel type filter of a rim list (the Mod shop's E.wt through geSelect 'wt'), a locked slot read-only, the
  plate (gaPlateCtl and its Reset), paint and window tint, the turntable and light bar, the game configuration
  look, the lights and siren of a police car being added, Show details, the Experimental switch when it is off;
- the way in: the Mod shop's tab is gone, its search entry and a car's button open the studio, Done goes back;
- the studio's look is Save Garage's (its tokens, no colours of its own) and the new strings are in all 14 languages."""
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
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return js.slice(i, j); };
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, ic = n => `<i data-ic="${n}"></i>`, nf = new Intl.NumberFormat('en'), riskTag = () => '<span class="risk"></span>';
const PM_BADGE = '';
const document = {addEventListener() {}, body: {classList: {remove() {}, toggle() {}}}};
const $ = () => null, CSS = {escape: x => x}, motionOK = () => false, gpAuto = () => false, geMount = () => {};
const main = {querySelector: () => null};
let EXP = true;
const S = {slot: 'f', garage: {f: {mods: {newNote: ''}}}, ga: {sub: 'mine', ge: {sel: 'v:00000001', want: false, look: {}, paint: {}, tint: {}, pm: {}, cfg: {}}}};
const draft = {mods: {}, swaps: {}, mm: {}, add: {}, plates: {}, modsForce: {}, condition: {}};
const gaDraft = () => draft, slotOf = () => ({file: 'f'}), gaExpOn = () => EXP, gaTidy = () => {};
let renders = 0;
const gaRender = () => { renders++; }, geRefresh = () => { renders++; };
const gaIndex = () => ({byId: new Map([['aabbccdd', {label: 'Banshee', class: 'Sports'}]])});
const SLOTS = [{slot: 'bumper_f', label: 'Front bumper', options: ['0000000a', '0000000b'], stock: ['0000000a'], nullable: true},
  {slot: 'rims', label: 'Rims', options: ['000000r1', '000000r2', '000000r3'], stock: [], nullable: true},
  {slot: 'spoiler', label: 'Spoiler', options: ['000000s1', '000000s2'], stock: ['000000s1'], nullable: false},
  {slot: 'grille', label: 'Grille', options: ['000000g1', '000000g2'], stock: [], nullable: true},
  {slot: 'livery', label: 'Livery', options: ['0000000d'], stock: [], nullable: true}];
const TYPES = {'000000r1': 'street', '000000r2': 'race', '000000r3': 'race'};
const car = {id: 'v:00000001', kind: 'car', model: 'aabbccdd', label: 'Banshee', where: 'Garage · Spot 1',
  v: {key: '00000001', modEdit: true, plateEdit: true, plate: 'ABC123', record: true, trunk: {size: 4},
    mods: {slots: {bumper_f: {part: '0000000a'}, spoiler: {part: '000000s1'}, grille: {part: '000000g1', locked: true}}}}};
const add = {id: 'a:k1', kind: 'add', key: 'k1', model: 'aabbccdd', label: 'Police Banshee', where: 'Will be added', a: {model: 'aabbccdd', record: 'donor', police: true}};
draft.add.k1 = add.a;
const geCars = () => [car, add];
const geCar = () => geCars().find(c => c.id === S.ga.ge.sel);
const geSlots = () => SLOTS;
const gePicks = (f, c) => c.kind === 'add' ? c.a.mods || {} : c.kind === 'model' ? S.ga.ge.look[c.id] || {} : draft.mods[c.v.key] || {};
const geSwapWrites = (f, c) => c.kind === 'car' && !!c.v.modEdit && EXP;
const geSwaps = (f, c) => geSwapWrites(f, c) ? draft.swaps[c.v.key] || {} : (S.ga.ge.psLook ||= {})[c.id] || {};
const pmStore = () => ({});
const GE_PS = {names: {}};
const geOptions = (file, sl) => sl.options.map((p, i) => ({p, i, name: 'Part ' + p.slice(-2), type: TYPES[p] || ''}));
const geSource = () => ({gv: {configs: {0: {}, 1: {emergency: true}}}, cfg: '0'});
const GE = {viewer: {spin: false, hasSirens: true, sirens: {on: false}, setSpin(v) { this.spin = v; }, setSirens(v) { this.sirens.on = v; }, setWindowTint(t) { this.tint = t; }, setPaint(p) { this.paint = p; }},
  key: 'v:00000001|x', busy: false, msg: '', err: false, solo: false};
const gaPicImg = () => '<img>', gaPickModel = m => m, m3dQualitySel = () => '<select data-m3q></select>', m3dBackdropSel = () => '<select data-m3bd></select>';
const GE_TINTS = ['Stock', 'Light smoke'];
const geSlotLabel = sl => sl.label, GE_SLOT = {}, geName = () => null;
const joaat = t => t;
const gaPlateCtl = (file, v, sid) => `<input data-ga-plate="${v.key}" aria-describedby="${sid}-n">`;
const G3D_MOD_SYNC = {swatches: () => ['#ff0000', '#00ff00'], hasModel: () => true};
const pmGarage = () => ({aabbccdd: {name: 'Banshee'}});
const MM_CATS = [], PM_PRESETS = [], MM_CAT_OF = {}, pmPresetOn = () => false, MMT = {tab: 'quick'};
const mmGlPresets = () => [], pmGlPresets = () => [], pmPresetById = () => null, mmX = () => EXP, MM_X_OFF = 'Turn on Experimental.', mmSaved = () => [], pmOwnWords = () => new Set();
const mmKeep = () => {}, pmDropEmpty = () => {}, pmWrites = (f, c) => c.kind === 'car' && !!c.v.modEdit, pmPreset = () => {}, pmList = () => [];
const GE_GROUPS = [['wheels', 'Wheels', ['rims']], ['front', 'Front and back', ['bumper_f', 'spoiler', 'grille']]];
const GE_WHEEL_TYPES = [['street', 'Street'], ['race', 'Race']];
const ga3Problem = (w, f = '') => `<div class="ga3-problem"><p>${w}</p>${f ? `<p>How to fix it: ${f}</p>` : ''}</div>`, sign = k => `<svg data-sign="${k}"></svg>`;
const gpSirenOpts = (vw, pre) => vw?.hasSirens ? `<select data-${pre}-sel="pattern"></select>` : '', m3dWhyNote = () => '';
const gaSirenCtl = (file, v, key, a) => `<select data-ge-siren-bar data-key="${key}"></select>`;
const GE_EXP = 'Writing mods and liveries into a save is experimental and not tested on a PS5 yet. Keep a backup of the save.';
const gaPlatePic = p => p, GA_PLATE_WHY = {layout: 'Read only.'}, gaNoPlate = () => 'No plate.', GA_NO_PLATE_HELP = {}, gaNoPlateKind = () => '';
const geDonorOf = () => '';
const geFinishUi = (file, c, st) => c.kind === 'car' ? `<h4 class="st-gh">Paint finish</h4><button type="button" class="st-chip" data-act="ge-finish" data-item="0000f001">Flip</button>` : '';
// the Mod shop's own sections: Force any part and Parts from other cars, as the page has them
eval(take('  function geForceCtl(file, car, live) {', "  // EXPCODES' FORK: Merge Cars, the Garage tab beside"));
const gePsSection = (s, c) => `<section class="ge-sec ge-ps"><button type="button" class="btn small" data-act="ge-ps-open">Show parts from other cars</button></section>`;
eval(take("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO", '  function geEditor(s, plan) {') + take('  function geAct(b) {', '  function geKey(e) {') + `
  const s = {file: 'f'};
  // the way in: a car's Car Editor Studio button (the Mod shop's of before) opens the studio on that car, from Your garages
  geAct({dataset: {act: 'ge-open', car: 'v:00000001'}});
  assert.equal(ST.on, true); assert.equal(ST.from, 'mine'); assert.equal(S.ga.sub, 'merge'); assert.equal(S.ga.ge.sel, 'v:00000001');
  // CAR: Force any part, the 3D view's look, condition, trunk, the backup notes; no Experimental problem while it is on
  ST.cat = 'car'; let h = stEditor(s, {});
  assert.match(h, /data-act="ge-force"/); assert.doesNotMatch(h, /data-act="ge-force"[^>]*disabled/);
  assert.match(h, /data-ge-sel="cfg"/); assert.match(h, /Police or emergency/);
  assert.match(h, /data-ge-sel="pattern"/);
  assert.match(h, /data-act="st-exit" data-to="trunks"/);
  assert.ok(h.includes(GE_EXP));
  assert.doesNotMatch(h, /data-ga-exp/);
  // the cams: turntable and light bar, as the Mod shop's
  assert.match(h, /data-act="ge-spin"/); assert.match(h, /data-act="ge-lights"/);
  geAct({dataset: {act: 'ge-spin'}}); assert.equal(GE.viewer.spin, true);
  geAct({dataset: {act: 'ge-lights'}}); assert.equal(GE.viewer.sirens.on, true);

  // A SLOT PICK: the studio's pick is the Mod shop list's own edit (geSelect), the same draft
  stAct({dataset: {act: 'st-pick', slot: 'bumper_f', p: '0000000b'}, querySelector: () => ({textContent: 'Part 0b'})});
  const viaStudio = JSON.stringify(draft.mods);
  delete draft.mods['00000001'];
  geSelect({dataset: {geSlot: 'bumper_f'}, value: '0000000b'});      // the Mod shop's <select data-ge-slot>
  assert.equal(JSON.stringify(draft.mods), viaStudio);
  assert.deepEqual(draft.mods, {'00000001': {bumper_f: '0000000b'}});
  assert.equal(ST.hist.length, 1);

  // FORCE: the switch writes g.modsForce as before; with it on, a slot that can't be empty lists Factory; one Undo step
  ST.slot = 'spoiler'; h = stEditor(s, {});
  assert.doesNotMatch(h, /data-act="st-pick" data-slot="spoiler" data-p=""/);
  geAct({dataset: {act: 'ge-force'}, checked: true});
  assert.deepEqual(draft.modsForce, {'00000001': true});
  assert.equal(ST.hist.length, 2);
  h = stEditor(s, {});
  assert.match(h, /data-act="st-pick" data-slot="spoiler" data-p="" >/);
  stAct({dataset: {act: 'st-undo'}});
  assert.deepEqual(draft.modsForce, {});
  stAct({dataset: {act: 'st-redo'}});
  assert.deepEqual(draft.modsForce, {'00000001': true});
  geAct({dataset: {act: 'ge-force'}, checked: false});
  assert.deepEqual(draft.modsForce, {});

  // A LOCKED SLOT stays read-only, as in the Mod shop
  ST.slot = 'grille'; h = stEditor(s, {});
  assert.match(h, /data-act="st-pick" data-slot="grille" data-p="000000g2" disabled/);

  // THE WHEEL TYPE FILTER: the Mod shop's menu (geSelect 'wt', E.wt) on a rim list
  ST.slot = 'rims'; h = stEditor(s, {});
  assert.match(h, /data-ge-sel="wt" data-ge-wt-slot="rims"/);
  assert.match(h, /data-p="000000r1"/); assert.match(h, /data-p="000000r2"/);
  geSelect({dataset: {geSel: 'wt', geWtSlot: 'rims'}, value: 'race'});
  assert.equal(S.ga.ge.wt['v:00000001:rims'], 'race');
  h = stEditor(s, {});
  assert.doesNotMatch(h, /data-p="000000r1"/); assert.match(h, /data-p="000000r2"/);
  ST.slot = '';

  // PARTS FROM OTHER CARS: the section under Merge; Fit writes g.swaps as the Mod shop's did, one Undo step
  ST.cat = 'merge'; h = stEditor(s, {});
  assert.match(h, /data-act="ge-ps-open"/);
  const n0 = ST.hist.length;
  geAct({dataset: {act: 'ge-ps-fit', slot: 'spoiler', part: '0000eeee', from: '11223344'}});
  assert.deepEqual(draft.swaps, {'00000001': {spoiler: {part: '0000eeee', from: '11223344'}}});
  assert.equal(ST.hist.length, n0 + 1);
  geAct({dataset: {act: 'ge-ps-fit', slot: 'nope!', part: 'x'}});           // refused: no change, no Undo step
  assert.equal(ST.hist.length, n0 + 1);
  stAct({dataset: {act: 'st-undo'}});
  assert.deepEqual(draft.swaps, {});
  stAct({dataset: {act: 'st-redo'}});
  assert.deepEqual(draft.swaps, {'00000001': {spoiler: {part: '0000eeee', from: '11223344'}}});
  // Undo changes to this car: the car's picks and its parts from other cars, as the Mod shop's button did; undoable
  geAct({dataset: {act: 'ge-reset'}});
  assert.equal(draft.mods['00000001'], undefined); assert.equal(draft.swaps['00000001'], undefined);
  stAct({dataset: {act: 'st-undo'}});
  assert.deepEqual(draft.mods['00000001'], {bumper_f: '0000000b'}); assert.ok(draft.swaps['00000001']);

  // PLATE: the Garage's own plate editor and its Reset (the same edit as Customize under Your garages)
  ST.cat = 'plate'; h = stEditor(s, {});
  assert.match(h, /data-ga-plate="00000001" aria-describedby="st-car-n"/); assert.match(h, /id="st-car-n"/);
  assert.match(h, /data-act="ga-plate-reset" data-key="00000001" hidden/);
  draft.plates['00000001'] = {to: 'XYZ'}; h = stEditor(s, {});
  assert.match(h, /data-act="ga-plate-reset" data-key="00000001">/);
  // PAINT and WINDOW TINT, shown only, as before
  ST.cat = 'paint'; h = stEditor(s, {}); assert.match(h, /data-act="ge-paint" data-rgb="#ff0000"/);
  geAct({dataset: {act: 'ge-paint', rgb: '#00ff00'}}); assert.equal(S.ga.ge.paint['v:00000001'], '#00ff00'); assert.equal(GE.viewer.paint, '#00ff00');
  ST.cat = 'lights'; h = stEditor(s, {}); assert.match(h, /data-act="ge-tint" data-tint="1"/);
  geAct({dataset: {act: 'ge-tint', tint: '1'}}); assert.equal(S.ga.ge.tint['v:00000001'], 1);
  // PAINT FINISH (holopaint, 1.57.0): in the studio's Paint section, its one place
  ST.cat = 'paint'; h = stEditor(s, {}); assert.match(h, /data-act="ge-finish" data-item="0000f001"/);
  // MORE: Show details, with the picks
  ST.cat = 'more'; h = stEditor(s, {}); assert.match(h, /Show details/); assert.match(h, /bumper_f: 0000000a -&gt; 0000000b/);
  // LIVERY: under Paint, as one of the slots
  ST.cat = 'paint'; h = stEditor(s, {}); assert.match(h, /data-act="st-open" data-slot="livery"/);

  // A POLICE CAR BEING ADDED: its lights and siren under Lights, as the Mod shop had them
  stAct({dataset: {act: 'st-car', car: 'a:k1'}});
  ST.cat = 'lights'; h = stEditor(s, {}); assert.match(h, /data-ge-siren-bar data-key="k1"/);

  // EXPERIMENTAL OFF: the studio says so, with the Garage tab's own switch (same state), and the own parts are read-only
  EXP = false; stAct({dataset: {act: 'st-car', car: 'v:00000001'}});
  ST.cat = 'car'; h = stEditor(s, {});
  assert.match(h, /<input type="checkbox" role="switch" data-ga-exp>/);
  assert.match(h, /data-act="ge-force"[^>]*disabled/);
  ST.slot = 'bumper_f'; h = stEditor(s, {}); assert.match(h, /data-p="0000000b" disabled/); ST.slot = '';

  // the way out: Done goes back to Your garages; to the car's trunk, the Trunks tab
  stAct({dataset: {act: 'st-exit'}}); assert.equal(ST.on, false); assert.equal(S.ga.sub, 'mine');
  geAct({dataset: {act: 'ge-open', car: 'v:00000001'}}); stAct({dataset: {act: 'st-exit', to: 'trunks'}}); assert.equal(S.ga.sub, 'trunks');
  console.log('ok');
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class StudioMergeBehaviour(unittest.TestCase):
    def test_every_mod_shop_action_in_the_studio(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn('ok', r.stdout)

    def test_syntax(self):
        r = subprocess.run(['node', '--check', str(UI)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(r.returncode, 0, r.stderr)


class StudioMergeWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')

    def _fn_body(self, name):
        i = self.app.index('function %s(' % name)
        return self.app[i:self.app.index('\n  function ', i + 1)]

    def test_one_editor(self):
        tabs = self._fn_body('gaSubTabs')
        self.assertNotIn("'Mod shop'", tabs)
        self.assertIn("['merge', 'Car Editor Studio', 'wrench'", tabs)
        self.assertNotIn("sub === 'studio' ? geEditor", self.app)
        garage = self._fn_body('panelGarage')
        self.assertIn("if (S.ga.sub === 'studio') { if (!ST.on) stOpen('mine'); else S.ga.sub = 'merge'; }", garage)
        # Find a feature: the Mod shop's words find the studio
        self.assertRegex(self.app, r"\['Car Editor Studio', \[W_EDIT, W_GA\], 'mod shop [^']*', \{tab: 'garage', ga: 'studio'\}\]")
        # the Mod shop's page is gone; geEditor is the studio's way in and its empty state
        ed = self._fn_body('geEditor')
        self.assertIn('if (ST.on) return stEditor(s, plan);', ed)
        self.assertNotIn('data-ge-slot', ed)
        self.assertNotIn('gePsSection', ed)

    def test_same_write_paths(self):
        studio = self.app[self.app.index("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO"):self.app.index('  function geEditor(s, plan) {')]
        # the Mod shop's own controls, by the code they always used
        for needle in ('geForceCtl(s.file, car, canWrite && expOn)', 'gePsSection(s, car, geSlots(s.file, car.model))',
                       "gaPlateCtl(s.file, pv, 'st-car')", 'data-act="ga-plate-reset"', 'gaSirenCtl(s.file, null, car.key, car.a)',
                       'data-ge-sel="wt" data-ge-wt-slot=', 'data-ge-sel="cfg"', "gpSirenOpts(vw, 'ge', GE.busy)",
                       'data-act="ge-spin"', 'data-act="ge-lights"', 'data-act="ge-tint"', 'data-act="ge-paint"', 'data-act="ge-reset"',
                       "geSelect({dataset: {geSlot: b.dataset.slot}, value: b.dataset.p || ''})", 'data-ga-exp', 'gaCondCtl(s.file, car.v)',
                       'geFinishUi(s.file, car, true)'):
            self.assertIn(needle, studio, needle)
        self.assertFalse('api(' in studio.replace("api(`/api/garage/", ''), 'the studio makes no request of its own')
        # the draft keys the request is built from are the same (garage.py takes mods, swaps, mmSwaps, force as before)
        self.assertIn('({key, set: {...set}, ...(g.modsForce?.[key] ? {force: true} : {})})', self.app)
        # Undo covers the Mod shop's Force and parts from other cars
        self.assertIn("['ge-force', 'ge-ps-fit', 'ge-ps-off', 'ge-ps-stock'].includes(a)", self._fn_body('geAct'))
        self.assertIn("force: JSON.stringify(g.modsForce || {})", self._fn_body('stSnap'))
        # the studio draws the Mod shop's parts from other cars in 3D too
        # (1.60.0: at the tier the studio's HD models switch picks, test_hdcars_160)
        self.assertIn("pmAsm(slotOf(S.slot)?.file, car, src, tier, view, ST.on ? foreign : null)", self.app)

    def test_every_rendered_action_is_handled(self):
        handled = set(re.findall(r"'(st-[a-z0-9-]+)'", self._fn_body('stAct'))) | set(re.findall(r"'(ge-[a-z0-9-]+)'", self._fn_body('geAct')))
        rendered = set(re.findall(r'data-act="((?:st|ge)-[a-z0-9-]+)"', self.app))
        self.assertEqual(sorted(rendered - handled), [])

    def test_theme_is_save_garages(self):
        css = (ROOT / 'ui' / 'mm-studio.css').read_text('utf-8')
        head, body = css.split('*/')[0], css[css.index('body.st-open'):]
        self.assertIn('expcodes', head)
        # no colour of its own: Save Garage's tokens (the night surfaces, the sunset, the focus ring, its fonts and radii)
        self.assertEqual(set(re.findall(r'#[0-9a-fA-F]{3,8}\b', body)), {'#e9e7f5'})   # only the 3D view buttons' text, as the app's own
        for tok in ('var(--sg-bg)', 'var(--sg-surface-1)', 'var(--sg-sunset)', 'var(--sg-focus)', 'var(--sg-font-display)',
                    'var(--sg-radius-lg)', 'var(--sg-text-projected)', 'var(--sg-text-accent)'):
            self.assertIn(tok, body, tok)
        self.assertNotIn('--st-acc', body)
        self.assertNotIn('border-radius: 0; }', body)
        # a phone layout: the parts under the 3D view
        self.assertIn('@media (max-width: 700px)', body)

    def test_strings_in_all_thirteen_languages(self):
        consts = dict(re.findall(r"const (ST_EXP_FIX|ST_LEAD) = '((?:[^'\\]|\\.)*)'", self.app))
        new = [consts['ST_EXP_FIX'], consts['ST_LEAD'], 'Opens the Trunks tab',
               'Put parts from any GTA VI vehicle on your car and see it in 3D first. The car’s own parts, its plate and Force are in the Car Editor Studio.',
               'Select Change this car to change a parked car’s plate or add Turbo, Transmission and Nitrous, tested on a PS5. A plate takes up to 3 letters or numbers on each side of the state emblem. New body parts and liveries are in the Car Editor Studio.',
               'Confirmed on a PS5. Engine stages, other transmission levels, KERS and visual parts are in the Car Editor Studio: experimental, not tested on a PS5.',
               'Turbo, transmission and nitrous can be added to parked cars under Your garages, tested on a PS5. In the Car Editor Studio, parked cars and cars you add here can also take engine stages, transmission levels and boost: experimental, not tested on a PS5.']
        for s in new:
            self.assertIn(s, self.app)
            self.assertNotIn('—', s)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (lang, s[:40]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))
                self.assertIn('Car Editor Studio', d[s]) if 'Car Editor Studio' in s else None

    def test_credit_kept(self):
        self.assertIn("['save-garage (fork)', 'https://github.com/expcodes/save-garage', 'expcodes',", self.app)   # 11 Dec: the in-app Credits entry is the one place
        self.assertIn('expcodes', (ROOT / 'CREDITS.md').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
