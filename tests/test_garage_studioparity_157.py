# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Car Editor Studio, 1.57.0 STUDIO PARITY with expcodes' fork (github.com/expcodes/save-garage, my-mods branch:
stMerge, stMgPick, stFitUi, stFitClash, stChPut), fitted to Save Garage's own data (ui/studio/studio-cars.json and the
3D assets manifest; nothing from the fork's separately downloaded car pack). Checked in Node.js on the page's own code,
with the stubs of tests/test_garage_studiolists_157.py:

- the Merge section in the rail: the cars sharing the most parts first (our fitment links), a donor's lists, its options;
- a merge of a part our 3D data has is the Workbench's own (same store key, pmWords); an option only the studio data
  lists is the same kind of entry, not drawn; picked again it comes off; one Undo step each;
- a fitment option of another car (tyre width, camber...) is EXPERIMENTAL: refused with the switch off, marked x with it
  on; a second one of the same kind takes the first one's place, and front/rear clash with both axles only;
- fitment from other cars (Wheels): each fitment list this car has none of opens the car with the most options of it;
- a list the Mod shop has no slot for, saved as words ('ch:<slot>', x), is drawn through geView and comes off with Back
  to factory;
- the Garage's Car Editor Studio tab opens the studio, and Done goes back to Your garages."""
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_garage_studiolists_157 as SL  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'

PREFIX = SL.SCRIPT[:SL.SCRIPT.index('eval(take("  // ---- EXPCODES\' FORK: CAR EDITOR STUDIO"')]
PREFIX = PREFIX.replace("const pmGarage = () => ({aabbccdd: {}, '11223344': {}, '55667788': {}});",
                        "const pmGarage = () => ({aabbccdd: {mods: {}, configs: {}}, '11223344': {mods: {'0000000e': {slot: 'f00dbeef'}}, configs: {0: {parts: ['0000000e']}}}, '55667788': {mods: {}}});")
PREFIX = PREFIX.replace("const geSource = () => ({gv: null});", "const geSource = c => (c.model === 'aabbccdd' ? {gv: {mods: {}, configs: {}}} : {gv: null});\nconst pmWords = (car, src, m) => ({put: [m.part], drop: ['0000000a']});")
assert 'pmWords' in PREFIX and "f00dbeef" in PREFIX

SCRIPT = PREFIX + r"""
eval(take("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO", '  function geEditor(s, plan) {') + take('  function geView(file, car, slots) {', '  function geSource(car) {') + `
  const s = {file: 'f'}, X = gaIndex();
  SD.state = 'ok';
  SD.d = {format: 'save-garage-studio-cars/1', slots: {}, names: {'0000000e': 'Elegy bumper', '000000w1': 'Tyre width +0.1', '000000w2': 'Tyre width +0.2', '000000w3': 'Front tyre width +0.1'},
    fit: {'0000000b': ['11223344', 'aabbccdd']},
    cars: {aabbccdd: {o: {bumper_f: ['0000000a', '0000000b'], doors: ['0000000d', '000000d2']}, n: []},
      '11223344': {o: {bumper_f: ['0000000b', '0000000e'], wheel_width: ['000000w1', '000000w2'], wheel_width_front: ['000000w3']}, n: []},
      '55667788': {o: {wheel_width: ['000000w1']}, n3d: true}}};
  stAct({dataset: {act: 'st-enter'}});
  // the rail has Merge; the donors, the car sharing a part first
  ST.cat = 'merge'; let h = stEditor(s, {});
  assert.match(h, /data-act="st-cat" data-cat="merge"/);
  assert.ok(h.indexOf('data-m="11223344"') < h.indexOf('data-m="55667788"'));
  assert.match(h, /data-act="st-mg-from" data-m="11223344"[\\s\\S]*?1 shared parts/);
  stAct({dataset: {act: 'st-mg-from', m: '11223344'}});
  h = stEditor(s, {});
  assert.match(h, /data-act="st-mg-cat" data-slot="bumper_f"/); assert.match(h, /data-slot="wheel_width"><span class="st-row-n"><span class="st-row-t">Wheel width<\\/span><span class="st-row-tags">Experimental/);
  // a part our 3D data has: the Workbench's merge (its slot's key, pmWords), drawn; again: off; each one Undo step
  stAct({dataset: {act: 'st-mg-cat', slot: 'bumper_f'}});
  h = stEditor(s, {}); assert.match(h, /data-act="st-mg-pick" data-m="11223344" data-slot="bumper_f" data-w="0000000e"><span class="st-opt-n" data-no-i18n>Elegy bumper<\\/span><span class="st-tag">Its factory part/);
  const n0 = ST.hist.length;
  stAct({dataset: {act: 'st-mg-pick', m: '11223344', slot: 'bumper_f', w: '0000000e'}, classList: {contains: () => false}, querySelector: () => ({textContent: 'Elegy bumper'})});
  assert.deepEqual(draft.mm['00000001'].f00dbeef, {from: '11223344', slot: 'f00dbeef', part: '0000000e', put: ['0000000e'], drop: ['0000000a'], mg: true});
  assert.equal(ST.hist.length, n0 + 1); assert.equal(ST.toast.text, 'Merged: Elegy bumper');
  stAct({dataset: {act: 'st-mg-pick', m: '11223344', slot: 'bumper_f', w: '0000000e'}, classList: {contains: () => true}, querySelector: () => null});
  assert.deepEqual(draft.mm, {});
  // a fitment option of another car: refused with Experimental off; with it on marked x, not drawn
  EXP = false;
  stAct({dataset: {act: 'st-mg-pick', m: '11223344', slot: 'wheel_width', w: '000000w1'}, classList: {contains: () => false}, querySelector: () => null});
  assert.deepEqual(draft.mm, {});
  ST.mgCat = 'wheel_width'; h = stEditor(s, {}); assert.match(h, /data-w="000000w1" disabled/); assert.match(h, /Turn on Experimental at the top/);
  EXP = true;
  stAct({dataset: {act: 'st-mg-pick', m: '11223344', slot: 'wheel_width', w: '000000w1'}, classList: {contains: () => false}, querySelector: () => null});
  assert.deepEqual(draft.mm['00000001']['mg:wheel_width'], {from: '11223344', slot: 'wheel_width', part: '000000w1', put: ['000000w1'], drop: [], nodraw: true, mg: true, x: true, fit: 'wheel_width'});
  // the same kind again takes its place; front clashes with both axles
  stAct({dataset: {act: 'st-mg-pick', m: '11223344', slot: 'wheel_width_front', w: '000000w3'}, classList: {contains: () => false}, querySelector: () => null});
  assert.deepEqual(Object.keys(draft.mm['00000001']), ['mg:wheel_width_front']);
  ST.mgFrom = ''; assert.match(stMerge(s, car, X), /On this car from other cars[\\s\\S]*?Front tyre width \\+0.1[\\s\\S]*?Experimental/);
  stAct({dataset: {act: 'st-undo'}}); stAct({dataset: {act: 'st-undo'}});
  assert.deepEqual(draft.mm, {});
  // FITMENT FROM OTHER CARS in Wheels: each list the car lacks, from the car with the most options of it
  ST.cat = 'wheels'; ST.mgFrom = ''; ST.mgCat = ''; h = stEditor(s, {});
  assert.match(h, /Fitment from other cars/);
  assert.match(h, /data-act="st-fit" data-m="11223344" data-slot="wheel_width">/);
  assert.match(h, /data-act="st-fit" data-m="11223344" data-slot="wheel_width_front">/);
  assert.doesNotMatch(h, /data-slot="wheel_camber"/);
  stAct({dataset: {act: 'st-fit', m: '11223344', slot: 'wheel_width'}});
  assert.equal(ST.cat, 'merge'); assert.equal(ST.mgFrom, '11223344'); assert.equal(ST.mgCat, 'wheel_width');
  // a list without a Mod shop slot saved as words: drawn through geView, off with Back to factory
  stAct({dataset: {act: 'st-chpick', slot: 'doors', p: '0000000d'}, querySelector: () => null});
  assert.equal(draft.mm['00000001']['ch:doors'].x, true);
  assert.equal(geView('f', car, [])[joaat('doors')], '0000000d');
  assert.equal(stFreshN(s, car), 1);
  stAct({dataset: {act: 'st-fresh'}});
  assert.deepEqual(draft.mm, {});
  console.log('ok');
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Behaviour(unittest.TestCase):
    def test_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:] + r.stdout[-2000:])
        self.assertIn('ok', r.stdout)


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')

    def test_tab_opens_the_studio_and_done_goes_home(self):
        # 1.57.0 (studiomerge): the one car editor's tab (the Mod shop's way in too) opens the studio; Done goes back to
        # the tab it was opened from (Your garages from the tab bar)
        self.assertIn("['merge', 'Car Editor Studio', 'wrench'", self.app)
        self.assertIn("if ((sub === 'merge' || sub === 'studio') && !ST.on) { stOpen(S.ga.sub); gaRender(); return; }", self.app)
        self.assertIn("if (!ST.on) ST.from = ST_BACK.includes(sub) ? sub : 'mine';", self.app)
        self.assertIn("['plate', 'Plate', 'tag'], ['trunk', 'Trunk', 'trunk'], ['merge', 'Merge', 'plus'], ['more', 'More', 'sliders']]", self.app)   # 1.57.1: Trunk

    def test_not_drawn_merges_stay_out_of_the_3d_assembly(self):
        self.assertIn('!m.hidden && !m.gone && !m.nodraw', self.app)

    def test_credit(self):
        self.assertIn("1.57.0, STUDIO PARITY (expcodes' fork", self.app)
        self.assertIn('merge in 3D', (ROOT / 'CREDITS.md').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
