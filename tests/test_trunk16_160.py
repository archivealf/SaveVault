# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, TRUNK16 (garage.py; GitHub #382 by LeeXDA21, the size pull request #227 had). A 16-slot trunk
(vehicle_trunk_storage_16) behind the Experimental switch: LeeXDA21 wrote one on a Pegassi Piccia Furia (2 slots from
the game) and on a retail PS5 the game showed Storage (16/16), all 16 bags stayed through a new manual save and a
reload, and all 16 sold; only 10 loose bags stay on the ground at once, which the Trunks tab says. Without experimental
the engine leaves such a car's trunk as it is with a log line ('trunk16'), the Save edits card names the car, and the
page offers 16 only with Experimental on (or on a car whose trunk is 16 slots already). And the new texts in 14
languages."""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: E402,F401  (puts engine/ on the path)
import featurelib as fl  # noqa: E402
import garage as g  # noqa: E402
import money  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
from test_garage_trunks_add_157 import base_save  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
J = money.joaat
BAG, BILLS = '0f8b3aa4', 'faef2a6a'
BAGS_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0005'     # game-written: stash bags in trunks, a Zombie Bobber
NOTE = 'Experimental, tested on a PS5 by a player: up to 16 bags; only 10 loose bags stay on the ground at once.'
KEYS = {'Experimental, tested on a PS5 by a player: up to {0} bags; only {1} loose bags stay on the ground at once.': NOTE,
        'Pick {0}, {1}, {2}, {3} or {4} slots above to add a trunk to this vehicle.':
            'Pick 2, 4, 6, 10 or 16 slots above to add a trunk to this vehicle.',
        'Trunk left as it is, a {0}-slot trunk needs Experimental:': 'Trunk left as it is, a 16-slot trunk needs Experimental:'}


def bags(n, start=0):
    return [{'slotIndex': i, 'item': BAG, 'qty': 1, 'contents': [{'item': BILLS, 'qty': 99}]} for i in range(start, start + n)]


def only(b):
    v, = g.read(b)['vehicles']
    return v


def trunk_row(b, guid):
    v = g._view(fl.Save(b).text(money.SEC_INV))
    car = next(r for r in v['vehicles'] if '%016x' % (r['guid'] & g.M64) == guid)
    return next(k for k in v['kids'][car['guid']] if k['slot'] == g.S_TRUNK)


class TheSize(unittest.TestCase):
    def test_tables(self):
        self.assertEqual(g.TRUNK_SIZES[16], J('vehicle_trunk_storage_16'))
        self.assertEqual(g.TRUNK_SIZE_BY_ITEM[J('vehicle_trunk_storage_16')], 16)
        self.assertNotIn(16, g.TRUNK_ITEM)                       # never an add's own trunk: no game-made car has 16
        self.assertEqual(len(g.TRUNK_SLOTS), 16)
        self.assertEqual(g.TRUNK_SLOTS[15], J('slotid_trunk_slot_15'))
        self.assertEqual(g.TRUNK_CATALOG['sizes'], [0, 2, 4, 6, 10])
        self.assertEqual(g.TRUNK_CATALOG['sizesExp'], [16])

    def test_the_request(self):
        self.assertEqual(g._trunk_spec({'size': 16, 'slots': bags(1, 15)})[0], 16)
        for bad in ({'size': 12}, {'size': 8}, {'size': 32}, {'slots': bags(1, 16)}, {'size': 10, 'slots': bags(1, 10)}):
            with self.assertRaises(fl.FeatureError) as ctx:
                g._trunk_spec(bad)
            self.assertEqual(ctx.exception.args[0], 'bad_request', bad)
        # parses without experimental: _apply_trunks keeps the rule, so the rest of an edit is written
        g._choice({'trunks': [{'guid': '00000000000000aa', 'size': 16, 'slots': bags(16)}]})


class Writing(unittest.TestCase):
    def setUp(self):
        # a Chavos XS with the game's trunk row of its model (4 slots, empty)
        self.base = base_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'kids': [(g.S_TRUNK, g.TRUNK_ITEM[4])]}])
        self.car = only(self.base)
        self.assertEqual(self.car['trunk']['size'], 4)

    def edit(self, **x):
        return dict({'guid': self.car['guid'], 'size': 16, 'slots': bags(16)}, **x)

    def test_with_experimental_16_bags(self):
        out, log = g.apply(self.base, {'trunks': [self.edit()], 'experimental': True})
        self.assertFalse([x for x in log if x.get('skipped')])
        car = only(out)
        self.assertEqual(car['trunk']['size'], 16)
        self.assertEqual([sl['slotIndex'] for sl in car['trunk']['slots']], list(range(16)))
        self.assertTrue(all(sl['item'] == BAG and [(c['item'], c['qty']) for c in sl['contents']] == [(BILLS, 99)]
                            for sl in car['trunk']['slots']))
        tr = trunk_row(out, self.car['guid'])                     # the trunk row of every size: eq False, quantity 1
        self.assertEqual((tr['item'] & g.M32, tr['qty'], bool(tr['eq'])), (J('vehicle_trunk_storage_16'), 1, False))
        self.assertIn('Trunk resized (16-slot): %s' % self.car['label'], [x['label'] for x in log])

    def test_without_experimental_left_as_it_is(self):
        before = self.car['trunk']
        for edit in (self.edit(), self.edit(slots=[]), {'guid': self.car['guid'], 'slots': bags(1, 12)}):
            out, log = g.apply(self.base, {'trunks': [edit]})
            skipped, = [x for x in log if x.get('skipped')]
            self.assertEqual((skipped['skipped'], skipped['vehicle']), ('trunk16', self.car['label']))
            self.assertTrue(skipped['label'].startswith('Trunk left as it is: '))
            self.assertEqual(only(out)['trunk'], before, edit)
        # 10 slots, bags in the first ten: as before
        out, log = g.apply(self.base, {'trunks': [self.edit(size=10, slots=bags(10))]})
        self.assertFalse([x for x in log if x.get('skipped')])
        self.assertEqual((only(out)['trunk']['size'], len(only(out)['trunk']['slots'])), (10, 10))

    def test_a_16_slot_trunk_is_then_edited_as_any_other(self):
        out, _ = g.apply(self.base, {'trunks': [self.edit()], 'experimental': True})
        out2, log = g.apply(out, {'trunks': [self.edit(slots=bags(3, 13))]})
        self.assertFalse([x for x in log if x.get('skipped')])
        self.assertEqual([sl['slotIndex'] for sl in only(out2)['trunk']['slots']], [13, 14, 15])
        out3, log = g.apply(out, {'trunks': [self.edit(size=6, slots=bags(6))]})
        self.assertFalse([x for x in log if x.get('skipped')])
        self.assertEqual((only(out3)['trunk']['size'], len(only(out3)['trunk']['slots'])), (6, 6))

    def test_the_trunkless_rule_comes_first(self):
        base = base_save([{'model': 'sanchez', 'spot': 0, 'key': 0x1002}])
        bike = only(base)
        self.assertEqual(bike['trunkGame'], 0)
        out, log = g.apply(base, {'trunks': [{'guid': bike['guid'], 'size': 16, 'slots': []}]})
        self.assertEqual([x['skipped'] for x in log if x.get('skipped')], ['no_trunk'])
        out, log = g.apply(base, {'trunks': [{'guid': bike['guid'], 'size': 16, 'slots': []}], 'experimental': True})
        self.assertEqual(only(out)['trunk']['size'], 16)

    def test_a_car_added_in_the_same_edit(self):
        furia = fl.hexid(J('furia'))
        out, log = g.apply(self.base, {'add': [{'model': furia, 'trunkEdit': {'size': 16, 'slots': bags(16)}}], 'experimental': True})
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == furia]
        self.assertEqual((car['trunk']['size'], len(car['trunk']['slots'])), (16, 16))
        out, log = g.apply(self.base, {'add': [{'model': furia, 'trunkEdit': {'size': 16, 'slots': bags(16)}}]})
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == furia]
        self.assertEqual((car['trunk']['size'], car['trunk']['slots']), (2, []))    # the Furia's own 2, the add written
        self.assertEqual([x['skipped'] for x in log if x.get('skipped')], ['trunk16'])


@unittest.skipUnless(os.path.isfile(BAGS_SAVE), 'the game-written save with stash bags in its trunks')
class OnAGameWrittenSave(unittest.TestCase):
    def test_a_cheetah_to_16_and_back(self):
        b = pathlib.Path(BAGS_SAVE).read_bytes()
        cheetah = next(v for v in g.read(b)['vehicles'] if v['label'] == "'95 Cheetah")
        out, log = g.apply(b, {'trunks': [{'guid': cheetah['guid'], 'size': 16, 'slots': bags(16)}], 'experimental': True})
        after = next(v for v in g.read(out)['vehicles'] if v['guid'] == cheetah['guid'])
        self.assertEqual((after['trunk']['size'], len(after['trunk']['slots'])), (16, 16))
        others = lambda x: [(v['guid'], v['trunk']) for v in g.read(x)['vehicles'] if v['guid'] != cheetah['guid']]
        self.assertEqual(others(out), others(b))


class TheSaveEditsCard(unittest.TestCase):
    def test_summarize_keeps_the_fields(self):
        import app
        out = app.summarize([{'what': 'garage', 'step': 'trunk', 'guid': '00000000000000aa', 'skipped': 'trunk16',
                              'vehicle': 'Furia', 'size': 16, 'label': 'Trunk left as it is: Furia (a 16-slot trunk is experimental)'}])
        self.assertEqual((out[0]['step'], out[0]['skipped'], out[0]['vehicle']), ('trunk', 'trunk16', 'Furia'))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_note_names_the_cars(self):
        start = JS.index('  function trunkSkipNote(changes) {')
        end = JS.index('\n  }\n', start) + 4
        changes = [{'kind': 'stat', 'label': 'x', 'step': 'trunk', 'skipped': 'trunk16', 'vehicle': 'Furia'},
                   {'kind': 'stat', 'label': 'y', 'step': 'trunk', 'skipped': 'trunk16', 'vehicle': 'Thrax'}]
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump(changes, f)
        try:
            script = """const C = require(%s);
              const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'), T = s => s, sign = k => '<svg/>';
              const nf = new Intl.NumberFormat('en');
              %s
              console.log(JSON.stringify(trunkSkipNote(C)));""" % (json.dumps(f.name), JS[start:end])
            out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            html = json.loads(out.stdout)
        finally:
            os.unlink(f.name)
        self.assertIn(KEYS['Trunk left as it is, a {0}-slot trunk needs Experimental:'], html)
        self.assertIn('Furia, Thrax', html)
        self.assertNotIn('No trunk added', html)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class TheTrunksTab(unittest.TestCase):
    """gaTrunkOut to gaTrunkResize from ui/app.js, run in Node with the page's state stubbed."""

    def run_js(self, body):
        start = JS.index('  const gaTrunkOut = t => (')
        end = JS.index('  // a staged trunk with an item other than a stash bag')
        script = """
          const S = {state: {slots: []}, garage: {}};
          const DR = {};
          const gaDraft = f => (DR[f] ||= {trunks: {}, add: {}});
          const slotOf = f => S.state.slots.find(s => s.file === f);
          const gaIndex = G => ({byId: new Map((G.catalogue || []).map(m => [m.model, m]))});
          const gaTrunkNew = f => Object.values(gaDraft(f).add).map(a => ({guid: 'new' + a.uid, pick: a, model: a.model, trunk: {size: 2, slots: []}}));
          %s
          const out = (() => { %s })();
          console.log(JSON.stringify(out));""" % (JS[start:end], body)
        res = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr[-2000:])
        return json.loads(res.stdout)

    def test_which_staged_trunks_need_experimental(self):
        got = self.run_js("""
          const furia = {guid: 'a1', trunk: {size: 2, slots: [{slotIndex: 1, item: '0f8b3aa4', qty: 1, contents: []}]}};
          const big = {guid: 'a2', trunk: {size: 16, slots: []}};          // 16 slots already (written with Experimental)
          const none = {guid: 'a3', trunk: {size: 0, slots: []}};
          const van = {guid: 'a4', trunk: {size: 10, slots: []}};
          const plain = {guid: 'a5', trunk: {size: 4, slots: []}};
          S.garage.f = {vehicles: [furia, big, none, van, plain], trunkCatalog: {sizesExp: [16]}};
          const d = gaDraft('f');
          gaTrunkResize(gaTrunkEnsure('f', furia), 16);
          gaTrunkEnsure('f', furia).slots.push({slotIndex: 14, item: '0f8b3aa4', qty: 1, contents: []});
          gaTrunkResize(gaTrunkEnsure('f', big), 16);
          gaTrunkResize(gaTrunkEnsure('f', none), 16);
          gaTrunkEnsure('f', van).slots.push({slotIndex: 12, item: '0f8b3aa4', qty: 1, contents: []});
          gaTrunkResize(gaTrunkEnsure('f', plain), 10);
          d.add.x = {uid: 1, model: '3e3d1f59', spot: 'p:1', trunkEdit: {size: 16, slots: []}};
          const need = gaTrunk16Staged('f');
          const ids = need.map(x => x.v.guid);
          need.forEach(x => x.back());
          return [ids, d.trunks.a1.size, d.trunks.a1.slots.map(x => x.slotIndex), 'a3' in d.trunks, d.trunks.a4.size,
                  d.trunks.a4.slots.length, d.add.x.trunkEdit.size, gaTrunk16Staged('f').length, d.trunks.a2.size];""")
        self.assertEqual(got, [['a1', 'a3', 'a4', 'new1'], 2, [1], False, 10, 0, 2, 0, 16])

    def test_the_tab_uses_them(self):
        body = JS[JS.index('  function gaTrunks(s) {'):JS.index('  function gaTrunkRender() {')]
        self.assertIn("const sizes16 = noneSizes ? [] : (cat.sizesExp || [16]).filter(n => gaExpSaved() || (sel.trunk?.size || 0) === n);", body)
        self.assertIn('[...(noneSizes ? [] : cat.sizes || [0, 2, 4, 6, 10]), ...sizes16]', body)
        self.assertIn("riskTag('experimental')} <span>${esc(T('%s'))}" % NOTE, body)
        self.assertIn('${note16}', body)
        self.assertIn(KEYS['Pick {0}, {1}, {2}, {3} or {4} slots above to add a trunk to this vehicle.'], body)
        tidy = JS[JS.index('  function gaTidy(file) {'):JS.index('  // MOVING CARS (garage.py; pull request #171')]
        self.assertIn('&& !gaExpSaved()) for (const x of gaTrunk16Staged(file)) x.back();', tidy)
        self.assertIn('&& gaTrunk16Staged(file).length) return true;', JS)

    def test_every_new_text_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for p in files:
            d = json.loads(p.read_text('utf-8'))
            for k in KEYS:
                self.assertTrue(d.get(k), (p.name, k))
                self.assertNotEqual(d[k], k, (p.name, k))
                self.assertNotIn('—', d[k])
        for k, en in KEYS.items():
            self.assertNotIn('—', en)
            self.assertIn(en, JS)


if __name__ == '__main__':
    unittest.main()
