# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage and Car Editor Studio bugs a careful player reported (Discord, _sandyyshores_, thread 1581272957617963079,
1.59.5), each pinned here:

  1. while swapping a car (Choosing a replacement for), the search box, the In-the-game-only box and a class pick drew
     the model list with every Add button greyed out on full garages: they all draw it with gaListCan now;
  2. "First free spot can make the save fail": garage.py placed a car without a spot before the spot a replacement
     frees (replacements are added to the list after the page's adds), so the replacement found its own spot taken and
     the whole save was refused (spot_taken). garage.py now holds every spot an add names before placing the others, the
     page sends the spot it shows for a First free spot pick (spotAuto), and garage.py takes another free spot when that
     one can't be had;
  3. a pick whose spot can't be had any more moves to the first free spot (designed): it now says so on the pick, and
     its Spot list always shows the spot the pick holds (never First free spot while it holds one);
  4. with full garages the Police & emergency and Special vehicles Add buttons stayed greyed out while swapping;
  5. the Car Editor Studio said "Turn on Experimental" for cars it can't change at all, with Experimental on;
  6. the Studio's edits on a car being added, and a paint finish, didn't count as changes or show in Review;
  7. Remove a garage's and Also remove its tracker's boxes never reached the draft; a property ticked under Available
     or Owned stays in that list while ticking; the Experimental switch says On or Off; the page wheel goes past the
     3D views and the Merge Cars workbench; a swapped-in car says when it can be upgraded.
"""
import json
import shutil
import unittest
from pathlib import Path

import synth  # noqa: F401  (adds engine/ to sys.path)
import copyedits
import featurelib as fl
import garage as g
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
APP = UI.read_text(encoding='utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text(encoding='utf-8')


def _base(cars):
    """A synthetic save with a garage_02 (72254fb4, spots 0 and 1) and a garage_01 (3ce76600), holding cars."""
    garage = fl.Save(_make_garage_save(cars))
    comp = fl.Save(veh_save())
    return synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(e[0], d) for e, d in zip(comp.ents, comp.secs)])


def _models(r, n):
    return [c['model'] for c in r['catalogue'] if not c['owned'] and c['donor'] and c['tag'] == 'garage_seen'][:n]


def _at(out):
    return {v['spotId']: v['model'] for v in g.read(out)['vehicles']}


class FirstFreeSpotNeverTakesANamedSpot(unittest.TestCase):
    """garage.py's first free spot is 72254fb4:1 (a garage_02 from spot 1). The car there is replaced, and a car is added
    without a spot in the same edit: before 1.60.0 the add took the freed spot and the replacement was refused."""

    def setUp(self):
        self.b = _base([{'model': 'chavosxs', 'spot': 1, 'key': 0x9001}])
        self.r = g.read(self.b)
        self.m1, self.m2 = _models(self.r, 2)

    def test_a_replacement_keeps_its_freed_spot(self):
        out, _ = g.apply(self.b, {'add': [{'model': self.m1, 'record': 'donor'}],
                                  'replace': [{'key': '00009001', 'model': self.m2}]})
        at = _at(out)
        self.assertEqual(at['72254fb4:1'], self.m2)                    # the replacement in the car's own spot
        self.assertEqual(at['72254fb4:0'], self.m1)                    # the add in the next free one

    def test_a_shared_spot_or_a_later_named_spot_is_held_too(self):
        # an add without a spot listed before one naming the first free spot: the named one keeps it
        out, _ = g.apply(self.b, {'add': [{'model': self.m1, 'record': 'donor'},
                                          {'model': self.m2, 'record': 'donor', 'spot': '72254fb4:0'}]})
        at = _at(out)
        self.assertEqual(at['72254fb4:0'], self.m2)
        self.assertEqual(at['3ce76600:0'], self.m1)


class SpotAuto(unittest.TestCase):
    """"spotAuto": the page's First free spot. It goes to the spot named while it is free, else to another free garage
    spot; the save is refused only when no spot is left."""

    def setUp(self):
        self.b = _base([{'model': 'chavosxs', 'spot': 1, 'key': 0x9001}])
        self.m1, self.m2, self.m3 = _models(g.read(self.b), 3)

    def test_the_spot_shown_is_the_spot_written(self):
        out, _ = g.apply(self.b, {'add': [{'model': self.m1, 'record': 'donor', 'spot': '3ce76600:0', 'spotAuto': True}]})
        self.assertEqual(_at(out)['3ce76600:0'], self.m1)             # not 72254fb4:0, the engine's own first free spot

    def test_a_taken_spot_falls_back_instead_of_refusing(self):
        out, _ = g.apply(self.b, {'add': [{'model': self.m1, 'record': 'donor', 'spot': '72254fb4:1', 'spotAuto': True}]})
        at = _at(out)
        self.assertEqual(at['72254fb4:1'], g.read(self.b)['vehicles'][0]['model'])   # the car there stays
        self.assertEqual(at['72254fb4:0'], self.m1)
        # without spotAuto the same edit is still refused: a spot the player picked is never moved
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.b, {'add': [{'model': self.m1, 'record': 'donor', 'spot': '72254fb4:1'}]})
        self.assertEqual(str(e.exception), 'spot_taken')

    def test_a_spot_another_add_names_falls_back(self):
        out, _ = g.apply(self.b, {'add': [{'model': self.m1, 'record': 'donor', 'spot': '72254fb4:0', 'spotAuto': True},
                                          {'model': self.m2, 'record': 'donor', 'spot': '72254fb4:0'}]})
        at = _at(out)
        self.assertEqual(at['72254fb4:0'], self.m2)
        self.assertEqual(at['3ce76600:0'], self.m1)

    def test_no_spot_left_is_still_refused(self):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.b, {'add': [{'model': m, 'record': 'donor', 'spot': '72254fb4:0', 'spotAuto': True}
                                     for m in (self.m1, self.m2, self.m3)]})
        self.assertEqual(str(e.exception), 'no_free_spot')

    def test_applying_again_changes_nothing(self):
        edit = {'add': [{'model': self.m1, 'record': 'donor', 'spot': '3ce76600:0', 'spotAuto': True}]}
        out, _ = g.apply(self.b, edit)
        self.assertEqual(g.apply(out, edit), (out, []))

    def test_bad_requests(self):
        for a in ({'model': self.m1, 'spotAuto': True},                                     # no spot to name
                  {'model': self.m1, 'spot': '3ce76600:0', 'spotAuto': 1}):
            with self.subTest(a=a), self.assertRaises(fl.FeatureError) as e:
                g.apply(self.b, {'add': [a]})
            self.assertEqual(str(e.exception), 'bad_request')

    def test_copy_edits_leaves_the_spot_to_the_other_save(self):
        self.assertIn("a = {k: v for k, v in a.items() if k not in ('spot', 'spotAuto')}", (ROOT / 'engine' / 'copyedits.py').read_text(encoding='utf-8'))
        skipped = []
        out = copyedits._garage(self.b, {'add': [{'model': self.m1, 'record': 'donor', 'spot': '3ce76600:0', 'spotAuto': True}]}, skipped)
        self.assertTrue(out['add'])
        self.assertFalse({'spot', 'spotAuto'} & set(out['add'][0]))


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };
const esc = s => String(s), T = s => s, ic = n => `<i ${n}>`, riskTag = () => '', nf = {format: n => String(n)};
const gaPropText = p => p.id, gaMoveSim = () => ({ok: [], final: new Map()}), gaPspecClean = () => {}, gaNeedsExp = () => false;
const gaSirenOk = () => null, gaOwnerOk = () => '', gaPspecSends = () => false, gaTrunkOut = t => t, gaCondOk = () => false;
const gaExpOn = () => EXP, gaUpCount = () => 0, mmFlatAdd = () => null, gaAddMods = a => a.mods;
let EXP = false;
const PROPS = new Map([['72254fb4', {id: '72254fb4', kind: 'garage', owned: true}], ['3ce76600', {id: '3ce76600', kind: 'garage', owned: true}]]);
const MODELS = new Map([['aaaaaaaa', {model: 'aaaaaaaa', label: 'Rhino Tank'}], ['bbbbbbbb', {model: 'bbbbbbbb', label: 'Banshee'}]]);
const gaIndex = () => ({props: PROPS, byId: MODELS, standouts: new Map()});
const gaStandout = () => null;
const S = {garage: {}, ga: {}, slot: 'f'};
let DRAFT;
const gaDraft = () => DRAFT, slotOf = () => ({file: 'f'});
const spot = (id, garage, free) => { const [property, a, b] = id.split(':'); return {id, property, garage, ambient: a === 'ambient', index: Number(b ?? a), free}; };
const SPOTS = [spot('72254fb4:0', 'garage_02', true), spot('72254fb4:1', 'garage_02', true), spot('3ce76600:0', 'garage_01', true)];
S.garage.f = {maxVehicles: 40, vehicles: [], spots: SPOTS};
eval((line('  const GA_PRIO =') + line('  const gaCap =') + line('  const gaSpotOrder =') + line('  const gaStandoutGarage =')
  + line('  const gaKey =') + line('  const gaPut =') + line('  const gaCount =') + line('  const gaCanAdd =') + line('  const gaRepMode =') + line('  const gaListCan =')
  + line('  const GA_MOVED_NOTE =') + grab('gaPlan') + grab('gaTidy') + grab('gaSpotSelect') + grab('gaEdit')).replace(/^  const /gm, '  var '));   // var: seen after the eval
const gaAddBlock = (file, plan) => plan.firstFree(false) ? null : 'nospot';
const fresh = () => ({add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, untag: {}, untrack: {}, trunks: {}, mods: {}, modsForce: {},
  swaps: {}, mm: {}, finish: {}, sirens: {}, owners: {}, shared: {}, moves: [], specs: {}, condition: {}, exp: false, seq: 0});
const out = {};

// 1 and 4: full garages, then swapping: Add on
DRAFT = fresh();
S.garage.f.vehicles = SPOTS.map((o, i) => ({key: 'k' + i, model: 'bbbbbbbb', spotId: o.id, where: 'garage'}));
out.fullCan = gaListCan('f', gaPlan('f'));
S.ga.replaceFor = {file: 'f', spot: '72254fb4:0', ident: 'k0'};
out.swapCan = gaListCan('f', gaPlan('f'));
S.ga.replaceFor = {file: 'g', spot: '72254fb4:0'};
out.otherFile = gaListCan('f', gaPlan('f'));
S.ga.replaceFor = null;

// 2: a First free spot pick names the spot the page shows it in
S.garage.f.vehicles = [{key: 'k1', model: 'bbbbbbbb', spotId: '72254fb4:1', where: 'garage'}];
DRAFT = fresh();
gaPut(DRAFT, {model: 'aaaaaaaa', record: 'donor'});                 // First free spot: no spot of its own
gaTidy('f');
const auto = Object.values(DRAFT.add)[0];
out.at = auto.at;
out.autoOpts = gaSpotSelect('f', gaPlan('f'), Object.keys(DRAFT.add)[0], auto);
out.edit = gaEdit(DRAFT).add;

// 3: a pick whose spot is taken by a car the game parked there moves, and says so; its list shows where it is
DRAFT = fresh();
gaPut(DRAFT, {model: 'aaaaaaaa', record: 'donor', spot: '3ce76600:0'});
gaTidy('f');
out.keysBefore = Object.keys(DRAFT.add);
S.garage.f.vehicles.push({key: 'k2', model: 'bbbbbbbb', spotId: '3ce76600:0', where: 'garage'});
gaTidy('f');
out.keysAfter = Object.keys(DRAFT.add);
const moved = Object.values(DRAFT.add)[0];
out.moved = !!moved.moved;
out.movedSel = gaSpotSelect('f', gaPlan('f'), Object.keys(DRAFT.add)[0], moved);
// a pick whose spot the plan doesn't place it in (drawn before gaTidy) still shows its own spot, never First free spot
out.strayed = gaSpotSelect('f', gaPlan('f'), 's:3ce76600:0', {uid: 9, model: 'aaaaaaaa', spot: '3ce76600:0'});

// 6: the Studio's edits on a car being added, and a paint finish, count
DRAFT = fresh();
gaPut(DRAFT, {model: 'aaaaaaaa', record: 'donor', spot: '72254fb4:0'});
out.count0 = gaCount(DRAFT);
Object.values(DRAFT.add)[0].mods = {spoiler: '12345678'};
out.count1 = gaCount(DRAFT);
DRAFT.finish.k1 = 'deadbeef';
out.count2 = gaCount(DRAFT);
console.log(JSON.stringify(out));
"""

STUDIO = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
eval(take('  const ST_NO_WRITE =', '  // the plate: the Garage').replace(/^  const /gm, '  var '));
const out = {};
const parked = {kind: 'car', v: {modEdit: false, modWhy: 'not_parked'}}, ok = {kind: 'car', v: {modEdit: true}};
out.notParkedOn = stNoWrite(parked, stCanWrite(parked), true);
out.notParkedOff = stNoWrite(parked, stCanWrite(parked), false);
out.okOff = stNoWrite(ok, stCanWrite(ok), false);
out.okOn = stNoWrite(ok, stCanWrite(ok), true);
for (const [k, a] of Object.entries({edition: {edition: true, record: 'donor'}, standout: {standout: 'x', record: 'donor'}, bare: {record: 'none'}})) {
  const car = {kind: 'add', a};
  out[k] = stNoWrite(car, stCanWrite(car), true);
}
out.model = stNoWrite({kind: 'model'}, false, false);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)
        r = nodescript.run(['node', '-e', STUDIO, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.st = json.loads(r.stdout)

    # 1 and 4
    def test_swapping_keeps_add_on_with_full_garages(self):
        self.assertFalse(self.out['fullCan'])
        self.assertTrue(self.out['swapCan'])
        self.assertFalse(self.out['otherFile'])                        # a swap on another save frees nothing here

    def test_every_model_list_drawing_uses_the_swap_aware_check(self):
        self.assertNotIn('gaModelList(s, plan, gaCanAdd(', APP)          # the search, the class pick, the In-the-game box
        self.assertNotIn('gaModelList(s, gaPlan(s.file), gaCanAdd(', APP)
        self.assertEqual(APP.count('gaModelList(s, plan, gaListCan(s.file, plan))'), 3)
        self.assertIn('gaModelList(s, gaPlan(s.file), gaListCan(s.file, gaPlan(s.file)))', APP)
        self.assertIn("const why = gaAddBlock(s.file, plan, true), can = gaRepMode(s.file) || !why;", APP)   # police cards
        self.assertIn("const why = gaAddBlock(s.file, plan), can = gaRepMode(s.file) || !why;", APP)          # special vehicles

    # 2
    def test_first_free_spot_sends_the_spot_shown(self):
        o = self.out
        self.assertEqual(o['at'], '72254fb4:0')                         # 72254fb4:1 holds a car
        self.assertEqual(o['edit'], [{'model': 'aaaaaaaa', 'spot': '72254fb4:0', 'spotAuto': True, 'record': 'donor'}])
        self.assertIn('<option value="" selected>First free spot (72254fb4 · Spot 1)</option>', o['autoOpts'])

    # 3
    def test_a_pick_that_loses_its_spot_says_so(self):
        o = self.out
        self.assertEqual(o['keysBefore'], ['s:3ce76600:0'])
        self.assertEqual(o['keysAfter'], ['s:72254fb4:0'])
        self.assertTrue(o['moved'])
        self.assertIn('<option value="72254fb4:0" selected>', o['movedSel'])
        self.assertIn('${a.moved ? `<p class="note warn ga-moved-note"', APP)
        self.assertIn('delete a.moved;                                // the player picked its spot again', APP)

    def test_the_spot_list_never_hides_the_spot_a_pick_holds(self):
        sel = self.out['strayed']
        self.assertIn('<option value="3ce76600:0" selected>', sel)
        self.assertNotIn('<option value="" selected>', sel)

    # 5
    def test_the_studio_gives_the_right_reason(self):
        st = self.st
        self.assertEqual(st['notParkedOn'], 'This car isn’t parked in a garage spot, so its mods can’t be changed here.')
        self.assertEqual(st['notParkedOff'], st['notParkedOn'])        # turning Experimental on wouldn't help
        self.assertEqual(st['okOff'], 'Turn on Experimental at the top of the Garage tab to change this car’s parts.')
        self.assertEqual(st['okOn'], '')
        self.assertIn('edition car', st['edition'])
        self.assertIn('Standout Vehicle', st['standout'])
        self.assertIn('without a record', st['bare'])
        self.assertEqual(st['model'], '')
        for s in (st['notParkedOn'], st['edition'], st['standout'], st['bare']):
            self.assertNotIn('Turn on Experimental', s)
        self.assertNotIn('Turn on Experimental, or pick a car parked in a garage.', APP)
        self.assertIn("car: `${car.kind !== 'model' && !expOn && canWrite ? `<div class=\"st-exp\">", APP)

    # 6
    def test_studio_edits_on_an_added_car_and_a_finish_count(self):
        o = self.out
        self.assertEqual((o['count0'], o['count1'], o['count2']), (1, 2, 3))
        self.assertIn("label: `Car Editor Studio: ${gaStandout(X, a)?.name || name(a.model)} (being added)`", APP)

    # 7
    def test_remove_a_garage_and_tracker_boxes_reach_the_draft(self):
        self.assertIn('|| el.dataset.gaUnown !== undefined || el.dataset.gaUntrackBox !== undefined) onGarage(el);', APP)

    def test_ticked_properties_stay_put(self):
        self.assertIn("S.ga.propStay?.has(p.id)", APP)
        self.assertIn("S.ga.propFilter = b.dataset.filter || 'all'; S.ga.propStay = new Set();", APP)
        self.assertIn('    gaRender(el);\n  }', APP)
        self.assertIn('anchor?.isConnected && main.contains(anchor) ? anchor : null', APP)

    def test_the_experimental_switch_says_on_or_off(self):
        self.assertIn("""<span class="exp-state${expOn ? ' is-on' : ''}" aria-hidden="true">${expOn ? ic('check') : ''}${esc(T(expOn ? 'On' : 'Off'))}</span>""", APP)
        self.assertIn('.exp-state.is-on {', CSS)

    def test_the_wheel_scrolls_the_page(self):
        self.assertIn("e.target.closest?.('.opv-3d-view, [data-gp3d-host], [data-ge3d-host], [data-gn3d-host], [data-w3d-host], .m3d-canvas')", APP)
        self.assertIn("if (v.closest('.st-stage, .st-rz-host')) return;", APP)
        self.assertIn('.mm-pane { flex: 1 1 auto; min-height: 14rem; overflow: auto; overscroll-behavior: auto;', CSS)

    def test_a_swapped_in_car_says_when_it_can_be_upgraded(self):
        self.assertIn('<p class="note ga-repl-later">${esc(T(GA_REPL_LATER))}</p>', APP)

    def test_new_text_in_every_language(self):
        keys = [k for k in (
            'The spot you picked for this car isn’t free any more: another car or change now takes it. So it moved to the first free spot, shown above. Pick another spot if you want.',
            'Turn on Experimental at the top of the Garage tab to change this car’s parts.',
            'An edition car comes as the game delivers it, so its parts can’t be changed here.',
            'A Standout Vehicle comes with its own parts, so they can’t be changed here.',
            'The new car can be upgraded, and changed in the Car Editor Studio, once it is in your save. Save edits first: Save Garage writes those changes into the car’s record, which the new car only gets when it is saved.',
            'On', 'Off')]
        for k in keys:
            self.assertIn(k, APP)
            self.assertNotIn('—', k)
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in keys:
                with self.subTest(lang=f.stem, key=k[:30]):
                    self.assertTrue(d.get(k), k)
                    self.assertTrue(k in ('On', 'Off') or d[k] != k)   # translated, not copied


if __name__ == '__main__':
    unittest.main()
