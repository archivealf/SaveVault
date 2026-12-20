# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (skeletonpelican, Discord thread 1580407615278686438, 1.56.0, PS5): "the edit for garage didnt match this save
(garage.py line 3640)", save_bad_request on every save of an edit with a '92 Patriot added on police spec. With
Experimental on the page offered Call it with ScooterBrothers on a police spec pick and called military vehicles by
default (gaTidy), police spec
picks too (the APC; the Patriot, a Special vehicle, kept its Call it with ScooterBrothers box), so the edit carried
"policeSpec" with "slotModel", which garage.py refuses; the kept draft kept failing.

  * garage.py refuses police spec with an edition car, a standout, a call or "record": "none" as police_spec_conflict,
    its detail naming the model, the clash and the car (no longer a bare bad_request);
  * the page never builds that add: no call box and no default call on a police spec pick (gaCallOk, gaCallWanted), a
    pick that clashes loses Police spec with a note (gaPspecClean, in gaTidy, gaMerge and draftFix for a kept draft),
    gaEdit never sends the two together, and a refused save's card names the car and the clash (gaPspecWhy)."""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import featurelib as fl
import garage as g
import savedit
from money import joaat as J
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
PATRIOT, BANSHEE, BISON = J('patriot3'), 0xc1e908d2, J('bison1800')
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']


def base_save():
    garage = fl.Save(_make_garage_save([]))
    comp = fl.Save(veh_save())
    return synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(e[0], d) for e, d in zip(comp.ents, comp.secs)])


class ThePatriot(unittest.TestCase):
    def test_only_one_patriot_and_it_has_both_ways(self):
        # the '92 Patriot (patriot3) is the only Patriot in the catalogue: it has a police spec and is callable
        pats = [mh for mh, m in g.MODELS.items() if 'patriot' in ('%s %s' % (m.get('name'), m.get('label'))).lower()]
        self.assertEqual(pats, [PATRIOT])
        self.assertEqual(g.MODELS[PATRIOT]['label'], "'92 Patriot")
        self.assertIn(PATRIOT, g.POLICE_SPEC)
        self.assertIn(PATRIOT, g.CALLABLE)
        self.assertNotIn(PATRIOT, g.POLICE_SPEC_PS5)
        # every model that is both: the page's no-call note is about these
        self.assertEqual({g.MODELS[m]['name'] for m in g.CALLABLE & set(g.POLICE_SPEC)}, {'patriot3', 'rhino', 'apc'})


class TheEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_save()
        cls.spot = next(o['id'] for o in g.read(cls.base)['spots'] if o['free'] and not o['experimental'])

    def add(self, **a):
        return {'experimental': True, 'add': [dict({'spot': self.spot}, **a)]}

    def refused(self, edit):
        with self.assertRaises(fl.FeatureError) as cm:
            g.apply(self.base, edit)
        return str(cm.exception), getattr(cm.exception, 'detail', None)

    def test_the_reported_add_is_named(self):
        code, detail = self.refused(self.add(model=fl.hexid(PATRIOT), policeSpec=True, slotModel=fl.hexid(BANSHEE)))
        self.assertEqual(code, 'police_spec_conflict')
        self.assertEqual(detail, "d80f4a44 call: '92 Patriot: police spec can't go with a ScooterBrothers call")

    def test_each_clash(self):
        self.assertEqual(self.refused(self.add(model=fl.hexid(BISON), policeSpec=True, record='none')),
                         ('police_spec_conflict', "%s norecord: Bison 1800: police spec can't go with no car record" % fl.hexid(BISON)))
        self.assertEqual(self.refused(self.add(model=fl.hexid(BISON), policeSpec=True, standout='12345678')),
                         ('police_spec_conflict', "%s standout: Bison 1800: police spec can't go with a standout" % fl.hexid(BISON)))
        self.assertEqual(set(g.PSPEC_CLASH), {'edition', 'standout', 'call', 'norecord'})
        src = (ROOT / 'engine' / 'garage.py').read_text('utf-8')
        self.assertIn("clash = 'edition' if edition else 'standout' if 'standout' in a else 'call'", src)

    def test_either_alone_goes_in(self):
        out, log = g.apply(self.base, self.add(model=fl.hexid(PATRIOT), policeSpec=True))
        self.assertIn("'92 Patriot (police spec)", [x for x in log if x.get('step') == 'vehicle'][0]['label'])
        out, log = g.apply(self.base, self.add(model=fl.hexid(PATRIOT), slotModel=fl.hexid(BANSHEE)))
        self.assertIn('called with ScooterBrothers as Banshee', [x for x in log if x.get('step') == 'vehicle'][0]['label'])

    def test_the_save_path_keeps_the_code_and_detail(self):
        # savedit names only a bare bad_request; this one reaches the page as save_police_spec_conflict with its detail
        with self.assertRaises(fl.FeatureError) as cm:
            savedit.apply(self.base, {'garage': self.add(model=fl.hexid(PATRIOT), policeSpec=True, slotModel=fl.hexid(BANSHEE))})
        self.assertEqual(str(cm.exception), 'police_spec_conflict')
        self.assertTrue(cm.exception.detail.startswith('d80f4a44 call: '))
        self.assertIsNone(getattr(cm.exception, 'part', None))


PAGE = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); assert.ok(i >= 0, a); const j = js.indexOf(b, i); assert.ok(j > i, b); return js.slice(i, j).replace(/^  const /gm, '  var '); };
const {cat, detail} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const P = 'd80f4a44', B = 'c1e908d2', BISON = '17b17bf8', APC = cat.find(m => m.name === 'apc').model, SPOT = '00000040:1';
const out = {};
const S = {garage: {}, ga: {exp: true}, drafts: {}};
var draftOf = file => S.drafts[file] || (S.drafts[file] = {});
const byId = new Map(cat.map(m => [m.model, m]));
var gaIndex = () => ({byId, props: new Map(), standouts: new Map(), police: [], models: cat});
var gaVariant = () => null, GA_EXP = new Set();
var gaParsePlate = () => ({error: true}), gaPlateText = () => '', geModsOk = () => null, gaTrunkOut = x => x, gaCondOk = () => false;
eval(take('  const gaBare =', '  // the catalogue\'s classes') + take('  const gaPickExp =', '  // a model\'s picture'));
eval(take('  const gaDraft =', '  // a plate as read()') + take('  function gaNeedsExp(', '  const gaCap ='));
eval(take('  const gaCallOk =', '  const gaSlotDefault =') + take('  const gaCallWanted =', '  const GA_CALL_OFF'));
var gaPlan = () => ({bad: []}), gaCarAt = () => ({}), gaLooseCar = () => ({}), gaSlotDefault = () => B, gaSlotFor = () => B, gaExpSaved = () => true, wdKey = () => '';
eval(take('  function gaTidy(file)', '  const gaTagChip') + take('  function gaLooseId(v)', '  // the Dominator Buggy'));
var PB_WAIT_TRY = ['Wait a few minutes.', 'Try again.'];   // the shared steps the problem cards in this slice use (1.59.0)
eval(take('  const GA_PSPEC_CLASH_WHY =', '  function problemOf('));
var norm = () => '', draftList = () => ({}), editCount = () => 0;
eval(take('  const DRAFT_PARTS', '  const draftsFix'));

// what garage.py refuses: police spec with an edition car, a standout, a call, no record
const engineOk = a => !a.policeSpec || !(a.edition || a.standout || a.slotModel || a.record === 'none');
out.with = ['edition', 'standout', 'call', 'norecord', ''].map(w => gaPspecWith(
  {policeSpec: true, edition: w === 'edition', standout: w === 'standout' ? 'aaaaaaaa' : undefined, slotModel: w === 'call' ? B : undefined, record: w === 'norecord' ? 'none' : 'donor'}));

// 1. the reported pick: the police spec card's '92 Patriot, Experimental on. gaTidy no longer calls it
S.garage.f = {catalogue: cat, vehicles: [], spots: [{id: SPOT}], editionCars: []};
let g = gaDraft('f');
g.add['s:' + SPOT] = {model: P, spot: SPOT, record: 'donor', policeSpec: true, uid: 1};
g.exp = true;
gaTidy('f');
out.tidyKeeps = [g.add['s:' + SPOT].policeSpec, g.add['s:' + SPOT].slotModel ?? null, g.add['s:' + SPOT].pspecFixed ?? null];
out.callBox = [gaCallOk(true, g.add['s:' + SPOT], byId.get(P), null), gaCallWanted(gaIndex(), g.add['s:' + SPOT]),
  gaCallOk(true, {model: P}, byId.get(P), null), gaCallWanted(gaIndex(), {model: P})];
out.sentAlone = gaEdit(g).add[0];
out.apcWanted = [gaCallWanted(gaIndex(), {model: APC, policeSpec: true}), gaCallWanted(gaIndex(), {model: APC})];

// 2. a 1.56.0 pick that has both (the stale draft): gaTidy takes Police spec off with a note; gaEdit sends one of them
g.add['s:' + SPOT].slotModel = B;
const raw = gaEdit(JSON.parse(JSON.stringify(g))).add[0];       // gaEdit alone, before any tidy (a garage not opened yet)
out.rawOk = engineOk(raw);
out.rawSent = [!!raw.policeSpec, raw.slotModel ?? null, raw.record];
gaTidy('f');
const a = g.add['s:' + SPOT];
out.tidied = [!!a.policeSpec, a.slotModel, a.pspecFixed, !!GA_PSPEC_FIXED[a.pspecFixed]];
out.afterTidy = engineOk(gaEdit(g).add[0]);

// 3. a kept draft offered back (Keep them): draftFix cleans it before it is used, garage loaded or not
const kept = {garage: {add: {x: {model: P, spot: SPOT, record: 'donor', policeSpec: true, slotModel: B, uid: 4}}, exp: true}};
const fixed = draftFix(kept);
out.draftFix = [!!fixed.garage.add.x.policeSpec, fixed.garage.add.x.pspecFixed];

// 4. a share or copy (gaMerge): each clash comes in fixed; a police spec Patriot isn't taken for a plain one already picked
S.drafts = {};
const d = draftOf('f');
gaMerge(d, {experimental: true, add: [
  {model: P, spot: SPOT, record: 'donor', policeSpec: true, slotModel: B},
  {model: BISON, spot: '00000041:1', record: 'none', policeSpec: true}]});
out.merged = Object.values(d.garage.add).map(x => [x.model, !!x.policeSpec, x.slotModel ?? null, x.record, x.pspecFixed ?? null]);
out.mergedOk = gaEdit(d.garage).add.every(engineOk);
S.drafts = {};
const d2 = draftOf('f');
gaMerge(d2, {add: [{model: P}]});
gaMerge(d2, {experimental: true, add: [{model: P, policeSpec: true}]});
out.lookKey = Object.values(d2.garage.add).map(x => !!x.policeSpec).sort();

// 5. every combination of the clashing fields: what gaEdit sends, garage.py takes
let bad = 0;
for (const ed of [false, true]) for (const so of [null, 'aaaaaaaa']) for (const sm of [null, B]) for (const rec of ['donor', 'none']) {
  const gg = {add: {k: {model: P, record: rec, policeSpec: true, uid: 9, ...(ed ? {edition: true} : {spot: SPOT}), ...(so ? {standout: so} : {}), ...(sm ? {slotModel: sm} : {})}}, seq: 9};
  if (!gaEdit(gg).add.every(engineOk)) bad++;
  gaPspecClean(gg);
  if (gaPspecWith(gg.add.k) || !gaEdit(gg).add.every(engineOk)) bad++;
}
out.bad = bad;

// 6. a refused save's card: the car and the clash in words, from garage.py's own detail
out.why = gaPspecWhy(detail + ' (save 1 of 1: SAVEGAME0002)');
out.whyNone = gaPspecWhy('something else');
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text('utf-8')
        base = base_save()
        cat = g.read(base)['catalogue']
        spot = next(o['id'] for o in g.read(base)['spots'] if o['free'] and not o['experimental'])
        try:
            g.apply(base, {'experimental': True, 'add': [{'model': fl.hexid(PATRIOT), 'spot': spot, 'policeSpec': True,
                                                          'slotModel': fl.hexid(BANSHEE)}]})
        except fl.FeatureError as e:
            detail = e.detail
        p = nodescript.run(['node', '-e', PAGE, str(UI)], input=json.dumps({'cat': cat, 'detail': detail}),
                           capture_output=True, text=True, timeout=120)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.out = json.loads(p.stdout)

    def test_what_police_spec_clashes_with(self):
        self.assertEqual(self.out['with'], ['edition', 'standout', 'call', 'norecord', ''])

    def test_a_police_spec_pick_is_not_called(self):
        self.assertEqual(self.out['tidyKeeps'], [True, None, None])
        # the plain Patriot keeps its call box; it is a Special vehicle, so it isn't called by default (the APC is)
        self.assertEqual(self.out['callBox'], [False, False, True, False])
        self.assertEqual(self.out['apcWanted'], [False, True])
        self.assertTrue(self.out['sentAlone']['policeSpec'])
        self.assertNotIn('slotModel', self.out['sentAlone'])

    def test_a_stale_pick_is_cleaned_with_a_note(self):
        self.assertTrue(self.out['rawOk'])
        self.assertEqual(self.out['rawSent'], [False, 'c1e908d2', 'donor'])
        self.assertEqual(self.out['tidied'], [False, 'c1e908d2', 'call', True])
        self.assertTrue(self.out['afterTidy'])
        self.assertEqual(self.out['draftFix'], [False, 'call'])

    def test_copies_and_shares(self):
        self.assertEqual(self.out['merged'], [['d80f4a44', False, 'c1e908d2', 'donor', 'call'],
                                              ['17b17bf8', True, None, 'donor', None]])
        self.assertTrue(self.out['mergedOk'])
        self.assertEqual(self.out['lookKey'], [False, True])

    def test_never_sent_together(self):
        self.assertEqual(self.out['bad'], 0)

    def test_the_card_names_the_car(self):
        self.assertEqual(self.out['why'], "'92 Patriot: It is on Police spec and also called with ScooterBrothers, and those two can’t go together.")
        self.assertEqual(self.out['whyNone'], '')

    def test_wiring(self):
        js = self.js
        for s in ("if (raw === 'save_police_spec_conflict') p.why = gaPspecWhy(e.detail) || p.why;",
                  "save_police_spec_conflict: {tone: 'warn', title: 'A car to add can’t have Police spec with that choice'",
                  "${a.policeSpec && m?.callable ? `<p class=\"note warn ga-pspec-nocall\">${esc(GA_PSPEC_NO_CALL)}</p>",
                  "${GA_PSPEC_FIXED[a.pspecFixed] ? `<p class=\"note warn ga-pspec-fixed\">",
                  "if (out.garage?.add && typeof out.garage.add === 'object') gaPspecClean(out.garage);",
                  "if (a) { if (el.checked && gaExpOn(s.file) && slot && !a.policeSpec) { a.slotModel = slot;",
                  "    gaPspecClean(g);                                    // police spec with what it can't go with"):
            self.assertIn(s, js)


def new_strings(js):
    """The page's English strings this change adds."""
    def block(name):
        a = js.index('  const %s = {' % name)
        return re.findall(r"'([^']+)'", js[a:js.index('};', a)])
    one = lambda name: re.search(r"  const %s = '([^']+)';" % name, js).group(1)
    err = re.search(r"    save_police_spec_conflict: '([^']+)'", js).group(1)
    return block('GA_PSPEC_FIXED') + block('GA_PSPEC_CLASH_WHY') + [one('GA_PSPEC_NO_CALL'), err,
        'A car to add can’t have Police spec with that choice',
        'Open the Garage. Save Garage takes Police spec off that car by itself and says so under it.',
        'Your changes are back. Police spec was taken off a car to add that it can’t go with: see the note under that car in the Garage.']


class Translations(unittest.TestCase):
    def test_every_language(self):
        js = UI.read_text('utf-8')
        new = new_strings(js)
        self.assertEqual(len(new), 13)
        for s in new:
            self.assertIn(s, js)
            self.assertNotIn('—', s)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (lang, s[:50]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))


if __name__ == '__main__':
    unittest.main()
