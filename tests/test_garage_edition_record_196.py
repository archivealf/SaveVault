"""GitHub #196 (1.55.0, Windows, an Xbox save): an edition's car added from Add a car (the Ultimate Edition's '72 Deviant,
'70 Riata, '67 Transgressor, the Vintage Vice City '55 Stanier) was refused with "This needs Experimental turned on"
while Experimental was on.

The page's gaAutoRecord took the catalogue row's edition (the paid content it comes with, 'Ultimate Edition') for an
edition car's own add and picked the car "Without a car record" ("record": "none"), though garage.py's auto gives it its
record. garage.py takes a car without a record only with "experimental": true (no_parts_record), and gaNeedsExp, which
alone sets the edit's experimental flag, looked only at the model (noRecord), not at the record the pick was sent with,
so the edit went without the flag whatever the switch said. The refusal then said no save had a record for the car.
Platform plays no part: an Xbox save's garage is the same JSAV (xboxsave.py changes only the container).

Now: the page sends the record its model has (gaAutoRecord mirrors garage._record_mode for every catalogue row), a pick
sent "Without a car record" carries experimental (gaNeedsExp), Without is offered only with Experimental on, a draft kept
from 1.55.0 gets its record back in gaTidy, and garage.py refuses a car that has a record and is asked for without one
as no_record_asked, which says that.

The reporter then said (8 Dec, with a screenshot of that no_parts_record card) that it happens with the add-ons they
don't own: the Ultimate Edition and the Vintage Vice City Pack. Save Garage sees the save, never the account, and added
an add-on's car to any save. Now (garage.py EDITION ADD-ON CARS) an add-on's car goes into a save that shows no sign of
that add-on (none of its edition cars, not its garage) only with Experimental on, as edition_not_owned, whose text says
the add-on isn't in the save and that adding it anyway is untested; read() marks those rows editionMissing, and the page
lists them only with Experimental on, says so on the card and the pick, and sends the flag. The page logic runs here
under Node."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import featurelib as fl
import garage
import money
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')
# the edition's cars the catalogue lists (garagedata MODELS tag 'edition'); the Kit Car has no record anywhere
EDITION_ROWS = {'deviant': 'Ultimate Edition', 'riataclassic': 'Ultimate Edition', 'transgressor': 'Ultimate Edition',
                'stanier55': 'Vintage Vice City Pack'}
KITCAR = garage.J('wymankitcar')
A0 = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A0'      # the owner's first game-only save
ED_MISSING = ('This car comes with an add-on that this save shows no sign of: none of its edition cars and not its garage. '
              'Save Garage can’t see what your account owns, so either the add-on isn’t on this account or the game hasn’t '
              'given it out in this save yet. Save Garage adds the car anyway only with Experimental on. That isn’t tested: '
              'the game may not show a car from an add-on the account doesn’t have.')
NO_RECORD_ASKED = ('That car was set to go in without a car record, which Save Garage writes only with Experimental on. '
                   'It has a car record: set its Record to With a car record under Add a car, then save again.')


def save():
    return tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])     # two spots free


def hexm(name):
    return '%08x' % garage.J(name)


def plan(b, choice):
    """garage._plan on a save (no write): (gives, adds)."""
    s = fl.Save(b)
    v = garage._view(s.text(money.SEC_INV))
    return garage._plan(garage._choice(choice), v, garage._context(s, v))


class Engine(unittest.TestCase):
    """The record, on a save that has the add-on (the synthetic save has no edition rows: _has_edition stands in)."""
    def setUp(self):
        self.b = save()
        p = mock.patch.object(garage, '_has_edition', return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_the_cars_have_a_record_and_go_in_with_it_without_experimental(self):
        for name, ed in EDITION_ROWS.items():
            mh = garage.J(name)
            self.assertEqual((garage.MODELS[mh]['tag'], garage.MODELS[mh]['edition']), ('edition', ed), name)
            self.assertEqual(garage._record_mode({'model': mh, 'edition': False, 'record': 'auto'}), 'donor', name)
            for rec in ('auto', 'donor'):
                _gives, adds = plan(self.b, {'add': [{'model': hexm(name), 'record': rec}]})
                self.assertEqual(adds[0]['mode'], 'donor', name)

    def test_asked_without_its_record_says_so(self):
        # what 1.55.0's page sent: no_parts_record ("no save has a record") was wrong for these cars
        for name in EDITION_ROWS:
            with self.assertRaises(fl.FeatureError) as e:
                plan(self.b, {'add': [{'model': hexm(name), 'record': 'none'}]})
            self.assertEqual(str(e.exception), 'no_record_asked', name)
            _gives, adds = plan(self.b, {'add': [{'model': hexm(name), 'record': 'none'}], 'experimental': True})
            self.assertEqual(adds[0]['mode'], 'none', name)                 # as asked, with it

    def test_a_car_with_no_record_is_still_no_parts_record(self):
        self.assertIsNone(garage._donor(KITCAR, False))
        with self.assertRaises(fl.FeatureError) as e:
            plan(self.b, {'add': [{'model': '%08x' % KITCAR}]})
        self.assertEqual(str(e.exception), 'no_parts_record')

    @unittest.skipUnless(os.path.isfile(A0), 'the owner’s first save is not on this computer')
    def test_the_whole_edit_on_a_game_written_save(self):
        mock.patch.stopall()                            # A0 has the Ultimate Edition's Dominator Buggy: the real check
        # the save #196 was reproduced on (Experimental on, the '72 Deviant from Add a car, Save): 1.55.0's edit, refused,
        # and the page's edit now, written with the car's record
        b = open(A0, 'rb').read()
        spot = next(s['id'] for s in garage.read(b)['spots'] if s['free'] and not s['experimental'])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'add': [{'model': hexm('deviant'), 'spot': spot, 'record': 'none'}]})
        self.assertEqual(str(e.exception), 'no_record_asked')
        out, _ = garage.apply(b, {'add': [{'model': hexm('deviant'), 'spot': spot, 'record': 'donor'}]})
        new = [v for v in garage.read(out)['vehicles'] if v['model'] == hexm('deviant')]
        self.assertEqual(len(new), 1)
        self.assertTrue(new[0]['record'] and new[0]['key'])


class AddOnNotInTheSave(unittest.TestCase):
    """edition_not_owned: an add-on's car into a save with none of that add-on's edition cars and not its garage."""
    def setUp(self):
        self.b = save()

    def test_refused_without_experimental_added_with_it(self):
        for name, ed in EDITION_ROWS.items():
            with self.assertRaises(fl.FeatureError) as e:
                plan(self.b, {'add': [{'model': hexm(name)}]})
            self.assertEqual((str(e.exception), e.exception.detail), ('edition_not_owned', ed), name)
            _gives, adds = plan(self.b, {'add': [{'model': hexm(name)}], 'experimental': True})
            self.assertEqual(adds[0]['mode'], 'donor', name)                # with its record

    def test_read_marks_the_rows(self):
        cat = {c['model']: c for c in garage.read(self.b)['catalogue']}
        self.assertEqual({n for n in EDITION_ROWS if cat[hexm(n)]['editionMissing']}, set(EDITION_ROWS))
        self.assertTrue(cat['%08x' % KITCAR]['editionMissing'])
        self.assertFalse(any(c['editionMissing'] for c in cat.values() if c['tag'] != 'edition'))

    @unittest.skipUnless(os.path.isfile(A0), 'the owner’s first save is not on this computer')
    def test_a_save_with_the_add_on(self):
        # A0: the Ultimate Edition's Dominator Buggy and the Vintage Vice City Pack's garage are in it
        b = open(A0, 'rb').read()
        cat = {c['model']: c for c in garage.read(b)['catalogue']}
        self.assertFalse(any(cat[hexm(n)]['editionMissing'] for n in EDITION_ROWS))

    def test_copies_keep_the_opt_in(self):
        import copyedits
        self.assertTrue(copyedits._garage_exp_add(garage, {'model': hexm('deviant')}))
        self.assertFalse(copyedits._garage_exp_add(garage, {'model': hexm('stanier55'), 'edition': True}))


PAGE = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
// each piece of app.js as the page has it; its top-level consts as vars, so this script sees what eval declares
const take = (a, b) => { const i = js.indexOf(a); assert.ok(i >= 0, a); return js.slice(i, js.indexOf(b, i)).replace(/^  const /gm, '  var '); };
const {cat, want, eds} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const out = {};
eval(take('  const gaBare =', '  // the catalogue\'s classes') + take('  const gaPickExp =', '  // a model\'s picture'));
// every catalogue row: the record the page sends is the one garage.py's auto resolves
out.mismatch = cat.filter(m => gaAutoRecord(m) !== want[m.model]).map(m => m.model + ':' + gaAutoRecord(m) + '/' + want[m.model]);
out.editions = Object.fromEntries(eds.map(id => [id, gaAutoRecord(cat.find(m => m.model === id))]));

// gaNeedsExp: a pick sent without a record carries experimental, the switch or not
const S = {garage: {}, ga: {exp: false}, drafts: {}};
var draftOf = file => S.drafts[file] || (S.drafts[file] = {});
const byId = new Map(cat.map(m => [m.model, m]));
var gaIndex = () => ({byId, props: new Map(), standouts: new Map(), police: []});
var gaVariant = () => null, GA_EXP = new Set();     // gaSirenOk comes with gaDraft's piece
eval(take('  const gaDraft =', '  // a plate as read()') + take('  function gaNeedsExp(', '  const gaCap ='));
const id = eds[0];
S.garage.f = {catalogue: cat, vehicles: [], spots: [{id: '00000040:1'}], editionCars: []};
const g = gaDraft('f');
g.add[id] = {model: id, spot: '00000040:1', record: 'donor', uid: 1};
// the synthetic save has no edition rows: read() marks the add-on's cars editionMissing, which needs experimental
out.missing = [byId.get(id).editionMissing, gaNeedsExp('f')];
byId.get(id).editionMissing = false;              // a save that has the add-on
out.needDonor = gaNeedsExp('f');
g.add[id].record = 'none';
out.needNone = gaNeedsExp('f');
out.sentNone = gaEdit(g).add[0].record;

// gaTidy: a 1.55.0 draft's pick of an edition's car "Without a car record" gets its record back, a chosen one stays
var gaPlan = () => ({bad: []}), gaCarAt = () => ({}), gaLooseCar = () => ({}), gaSlotDefault = () => null, wdKey = () => '';
eval(take('  function gaTidy(file)', '  const gaTagChip') + take('  function gaLooseId(v)', '  // the Dominator Buggy'));
gaTidy('f');
out.tidied = [g.add[id].record, g.exp];
g.add[id].record = 'none'; g.add[id].recordChosen = true;
gaTidy('f');
out.chosen = [g.add[id].record, g.exp];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')
        r = garage.read(save())
        cat = r['catalogue']
        want = {c['model']: garage._record_mode({'model': int(c['model'], 16), 'edition': False, 'record': 'auto'})
                for c in cat}
        eds = [hexm(n) for n in EDITION_ROWS]
        p = nodescript.run(['node', '-e', PAGE, str(UI)], input=json.dumps({'cat': cat, 'want': want, 'eds': eds}),
                           capture_output=True, text=True, timeout=120)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.out = json.loads(p.stdout)

    def test_an_add_on_not_in_the_save_needs_experimental(self):
        self.assertEqual(self.out['missing'], [True, True])
        js = self.js
        self.assertEqual(js.count("(expOn || (m.tag !== 'garage_unseen' && !gaBare(m) && !m.editionMissing))"), 2)   # listed with it on
        self.assertIn("const GA_ED_MISSING_NOTE = '%s';" % ED_MISSING, js)
        self.assertIn('save_edition_not_owned: GA_ED_MISSING_NOTE,', js)
        exp_fam = next(l for l in js.splitlines() if l.lstrip().startswith('[/^save_(experimental_only|'))
        self.assertIn('|edition_not_owned|', exp_fam)
        self.assertIn("(m?.editionMissing && !a.edition) || gaPickExp(X, a)) delete g.add[k];", js)   # gaExpOff drops it

    def test_the_page_sends_the_record_garage_py_gives(self):
        self.assertEqual(self.out['mismatch'], [])
        self.assertEqual(set(self.out['editions'].values()), {'donor'}, self.out['editions'])

    def test_a_pick_sent_without_a_record_carries_experimental(self):
        self.assertFalse(self.out['needDonor'])
        self.assertTrue(self.out['needNone'])
        self.assertEqual(self.out['sentNone'], 'none')

    def test_a_kept_draft_gets_its_record_back_unless_chosen(self):
        self.assertEqual(self.out['tidied'], ['donor', False])
        self.assertEqual(self.out['chosen'], ['none', True])

    def test_without_is_offered_with_experimental_on(self):
        body = self.js[self.js.index('  function gaRecordSelect('):]
        body = body[:body.index('\n  }\n')]
        self.assertIn("gaExpOn(file) ? '' : 'disabled'", body)
        self.assertIn('a.recordChosen = true', self.js)

    def test_the_refusal_says_what_is_wrong(self):
        self.assertIn("save_no_record_asked: '%s'" % NO_RECORD_ASKED, self.js)
        fam = next(l for l in self.js.splitlines() if 'This garage change can’t be made' in l or '|no_donor|' in l)
        self.assertIn('|no_record_asked|', fam)
        exp_fam = next(l for l in self.js.splitlines() if l.lstrip().startswith('[/^save_(experimental_only|'))
        self.assertNotIn('no_record_asked', exp_fam)

    def test_thirteen_languages(self):
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for k in (NO_RECORD_ASKED, ED_MISSING, 'Add-on not seen in this save'):
                self.assertIn(k, d, lang)
                self.assertNotIn('—', d[k], lang)


if __name__ == '__main__':
    unittest.main()
