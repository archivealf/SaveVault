# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (Discord, _sandyyshores_, thread 1581272957617963079, 1.59.5, PS5): adding police looks from Garage > Add a
car > Police & emergency works and they park in game, but swapping a parked car (Your garages > Change this car >
Replace > Police & emergency) left every police spec card's Add greyed out: garage.py's replace took no "policeSpec",
so the page kept those cards off during a swap (garagebugs-160 turned the other police cards on).

  * garage.py's replace takes "policeSpec" with the add's checks (no_police_spec, police_spec_conflict for no record or
    a standout, experimental_only for a model no PS5 has shown it on) and hands it to the add path, which writes the
    record on <model>_police_spec as for any add: a replace is byte for byte the remove and then the add;
  * the page's police spec cards are on while swapping, gaReplacePick keeps the police spec, gaTidy keeps it and names
    it, gaEdit sends it with its record, and garage.py takes what the page sends.
Synthetic saves only."""
import json
import shutil
import unittest
from pathlib import Path

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
from money import joaat as J
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
APP = UI.read_text(encoding='utf-8')
BISON, PATRIOT, COMET = J('bison1800'), J('patriot3'), J('comet7')
SPOT = '72254fb4:0'                     # where the Comet S2 (00001001) is parked


def _base():
    gar = fl.Save(_make_garage_save([{'model': 'comet7', 'spot': 0, 'key': 0x1001},
                                     {'model': 'tulip', 'spot': 1, 'key': 0x1002}]))
    comp = fl.Save(veh_save())
    return synth.container([(h, gar.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(e[0], d) for e, d in zip(comp.ents, comp.secs) if e[0] not in (g.SEC_INV, g.SEC_VEH)])


def _rep(model, exp=False, **x):
    return dict({'replace': [dict({'key': '00001001', 'model': fl.hexid(model)}, **x)]}, **({'experimental': True} if exp else {}))


class TheEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = _base()
        cls.r = g.read(cls.b)

    def refused(self, choice):
        with self.assertRaises(fl.FeatureError) as cm:
            g.apply(self.b, choice)
        return str(cm.exception), getattr(cm.exception, 'detail', None)

    def test_a_police_spec_takes_the_freed_spot(self):
        out, log = g.apply(self.b, _rep(BISON, policeSpec=True, record='donor'))   # the Bison 1800 is PS5-tested
        r2 = g.read(out)
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']))            # one out, one in
        self.assertNotIn('00001001', [v['key'] for v in r2['vehicles']])
        new = next(v for v in r2['vehicles'] if v['spotId'] == SPOT)
        self.assertEqual(new['model'], fl.hexid(BISON))
        self.assertTrue(new['policeSpec'])                                         # its record names bison1800_police_spec
        self.assertTrue(new['record'])
        steps = [x for x in log if x.get('step') in ('remove', 'vehicle')]
        self.assertEqual([x['step'] for x in steps], ['remove', 'vehicle'])
        self.assertIn('Bison 1800 (police spec)', steps[1]['label'])
        self.assertTrue(steps[1]['policeSpec'])
        self.assertFalse(steps[1]['experimental'])
        self.assertEqual(g.apply(out, _rep(BISON, policeSpec=True, record='donor')), (out, []))   # nothing left to replace

    def test_it_is_the_remove_and_then_the_add_byte_for_byte(self):
        # the record writing is the add path's (PS5-tested for police looks and the Bison 1800's police spec): the same
        # bytes as taking the car out and adding the police spec into that spot in a second edit
        for model, exp in ((BISON, False), (PATRIOT, True)):
            with self.subTest(model=fl.hexid(model)):
                rep, _ = g.apply(self.b, _rep(model, exp, policeSpec=True, record='donor'))
                rm, _ = g.apply(self.b, {'remove': ['00001001']})
                add, _ = g.apply(rm, dict({'add': [{'model': fl.hexid(model), 'spot': SPOT, 'policeSpec': True, 'record': 'donor'}]},
                                          **({'experimental': True} if exp else {})))
                self.assertEqual(rep, add)

    def test_auto_record_is_the_donor(self):
        a, _ = g.apply(self.b, _rep(BISON, policeSpec=True))
        b, _ = g.apply(self.b, _rep(BISON, policeSpec=True, record='donor'))
        self.assertEqual(a, b)

    def test_the_add_checks_hold(self):
        self.assertEqual(self.refused(_rep(PATRIOT, policeSpec=True))[0], 'experimental_only')   # not PS5-tested
        self.assertEqual(self.refused(_rep(COMET, True, policeSpec=True))[0], 'no_police_spec')
        self.assertEqual(self.refused(_rep(BISON, True, policeSpec=True, record='none')),
                         ('police_spec_conflict', "%s norecord: Bison 1800: police spec can't go with no car record" % fl.hexid(BISON)))
        self.assertEqual(self.refused(_rep(BISON, True, policeSpec='yes'))[0], 'bad_request')
        code, detail = self.refused(_rep(0x1044926f, True, policeSpec=True, standout='6a3806d9'))
        self.assertEqual(code, 'police_spec_conflict')
        self.assertIn("police spec can't go with a standout", detail)
        out, _ = g.apply(self.b, _rep(BISON, policeSpec=False))                 # false is the plain car, as before
        self.assertFalse(next(v for v in g.read(out)['vehicles'] if v['spotId'] == SPOT)['policeSpec'])


NODE = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); assert.ok(i >= 0, a); const j = js.indexOf(b, i); assert.ok(j > i, b); return js.slice(i, j).replace(/^  const /gm, '  var '); };
const {cat, vehicles, spots, bison, patriot} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const out = {};
const S = {garage: {}, ga: {exp: false, replaceFor: null}, drafts: {}};
var draftOf = file => S.drafts[file] || (S.drafts[file] = {});
const byId = new Map(cat.map(m => [m.model, m]));
var gaIndex = () => ({byId, props: new Map(), standouts: new Map(), police: [], models: cat});
var gaVariant = () => null, GA_EXP = new Set();
var gaParsePlate = () => ({error: true}), gaPlateText = () => '', geModsOk = () => null, gaTrunkOut = x => x, gaCondOk = () => false;
eval(take('  const gaBare =', '  // the catalogue\'s classes') + take('  const gaPickExp =', '  // a model\'s picture'));
eval(take('  const gaDraft =', '  // a plate as read()') + take('  function gaNeedsExp(', '  const gaCap ='));
eval(take('  const gaCallOk =', '  const gaSlotDefault =') + take('  const gaCallWanted =', '  const GA_CALL_OFF'));
var gaPlan = () => ({bad: []}), gaLooseCar = () => ({}), gaSlotDefault = () => null, gaSlotFor = () => null, gaExpSaved = () => false, wdKey = () => '';
eval(take('  function gaTidy(file)', '  const gaTagChip') + take('  function gaLooseId(v)', '  // the Dominator Buggy'));
eval(take('  function gaReplacePick(', '  // a game configuration look or Standout'));
S.garage.f = {catalogue: cat, vehicles, spots, editionCars: []};

const swap = (model, pspec) => {
  S.drafts = {};
  S.ga.replaceFor = {file: 'f', spot: '72254fb4:0', ident: '00001001', label: 'Comet S2'};
  out.picked = gaReplacePick('f', model, false, '', pspec);
  out.cleared = S.ga.replaceFor === null;
  gaTidy('f');
  const g = gaDraft('f');
  return {rep: g.replace['72254fb4:0'], edit: gaEdit(g), exp: gaNeedsExp('f')};
};
let r = swap(bison, true);
out.bison = {label: r.rep.label, pspec: r.rep.policeSpec, replace: r.edit.replace, exp: r.exp, add: r.edit.add || []};
r = swap(patriot, true);
out.patriot = {label: r.rep.label, replace: r.edit.replace, exp: r.exp};
r = swap(bison, false);
out.plain = {label: r.rep.label, pspec: r.rep.policeSpec ?? null, replace: r.edit.replace};
// a kept draft whose model lost its police spec keeps the plain car, never a policeSpec garage.py refuses
S.drafts = {};
gaDraft('f').replace['72254fb4:0'] = {spot: '72254fb4:0', ident: '00001001', model: cat.find(m => !m.policeSpec).model, policeSpec: true};
gaTidy('f');
out.stale = gaEdit(gaDraft('f')).replace;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = _base()
        r = g.read(cls.b)
        data = {'cat': r['catalogue'], 'vehicles': r['vehicles'], 'spots': r['spots'],
                'bison': fl.hexid(BISON), 'patriot': fl.hexid(PATRIOT)}
        p = nodescript.run(['node', '-e', NODE, str(UI)], input=json.dumps(data), capture_output=True, text=True, timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.out = json.loads(p.stdout)

    def test_the_police_spec_card_is_on_while_swapping(self):
        i = APP.index('  function gpCard(')
        card = APP[i:APP.index('\n  }\n', i)]
        self.assertIn('data-pspec="1" ${can && !held && row ? \'\' : \'disabled\'}', card)
        self.assertNotIn('repMode', card)
        self.assertIn("gaReplacePick(s.file, b.dataset.id, b.dataset.police === '1', b.dataset.variant || '', b.dataset.pspec === '1');", APP)

    def test_the_swap_keeps_the_police_spec(self):
        o = self.out
        self.assertTrue(o['picked'])
        self.assertTrue(o['cleared'])
        self.assertEqual(o['bison']['label'], 'Bison 1800 (police spec)')
        self.assertTrue(o['bison']['pspec'])
        self.assertEqual(o['bison']['replace'], [{'key': '00001001', 'model': fl.hexid(BISON), 'policeSpec': True, 'record': 'donor'}])
        self.assertFalse(o['bison']['exp'])                     # PS5-tested: no Experimental needed
        self.assertEqual(o['bison']['add'], [])
        self.assertTrue(o['patriot']['exp'])                    # not tested on a PS5 yet: only with Experimental
        self.assertEqual(o['plain']['label'], 'Bison 1800')
        self.assertIsNone(o['plain']['pspec'])
        self.assertEqual(o['plain']['replace'], [{'key': '00001001', 'model': fl.hexid(BISON)}])
        self.assertEqual(len(o['stale']), 1)
        self.assertNotIn('policeSpec', o['stale'][0])

    def test_garage_py_takes_what_the_page_sends(self):
        out, _ = g.apply(self.b, {'replace': self.out['bison']['replace']})
        new = next(v for v in g.read(out)['vehicles'] if v['spotId'] == SPOT)
        self.assertEqual((new['model'], new['policeSpec']), (fl.hexid(BISON), True))
        out, _ = g.apply(self.b, {'replace': self.out['patriot']['replace'], 'experimental': True})
        self.assertTrue(next(v for v in g.read(out)['vehicles'] if v['spotId'] == SPOT)['policeSpec'])

    def test_review_and_the_swapped_car_say_police_spec(self):
        self.assertIn("r.police ? ' (police look)' : r.policeSpec ? ' (police spec)' : ''", APP)
        self.assertIn("(rep?.policeSpec ? `<p class=\"note ga-car-meta ga-pspec-note\">${esc(GA_PSPEC_NOTE)}</p>` : '')", APP)
        self.assertIn("r.standout || '', !!r.policeSpec]).sort()", APP)       # a changed swap is a changed edit (gaSig)


if __name__ == '__main__':
    unittest.main()
