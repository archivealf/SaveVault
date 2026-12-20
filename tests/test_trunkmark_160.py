# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, TRUNKMARK (Discord, drakovich_, 1.59.5, PS5 manual save). After raising trunk sizes in the Trunks tab:
1. the car kept its "Unsaved edit" marker after every Save edits: a draft keeps every edit, saved or not, and the tab
   called any staged trunk unsaved. Now it is unsaved only while it differs from the edit the save was saved with
   (s.applied), and a saved one says "Saved edit" (gaTrunkSaved, gaTrunkState's dirty and staged);
2. 10-slot trunks written on a Carbon RS, an SFB 1000 and a Brigade held nothing in the game: the game gives those
   models no trunk (garage.py TRUNKLESS MODELS). game_trunk says which, read() gives it ('trunkGame'), _apply_trunks adds
   no trunk row there without experimental (a log line the Save edits card shows, the rest written), and the Trunks
   tab says so and offers the sizes only with Experimental on;
3. "'90 Elegy 2-slot (1 items) to 10-slot (0 items)": a bigger trunk keeps every bag, in the engine and in the page's
   size step (gaTrunkResize); the bag at the Elegy's second slot (where the game puts it in the saves here) included.
And the new texts in all 14 languages."""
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
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
import savedit  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
BAGS_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0005'     # game-written: stash bags in trunks, a Zombie Bobber
BAG, LOOT = '970d49ae', 'befb879f'
KEYS = ('Saved edit',
        'The game gives this model no trunk: its files have none for it, as for bikes, boats and aircraft. A trunk written here holds nothing in the game.',
        'Turn on Experimental to write one anyway.',
        'No trunk added, the game gives these models none:')


def mh_of(name):
    return next(mh for mh, m in g.MODELS.items() if m['name'] == name)


def page_trunk(v, size):
    """A "trunks" entry as the page sends it after a size pick (gaTrunkEnsure, gaTrunkResize, gaTrunkOut)."""
    return {'guid': v['guid'], 'size': size, 'slots': [
        {'slotIndex': sl['slotIndex'], 'item': sl['item'], 'qty': sl['qty'] or 1,
         'contents': [{'item': c['item'], 'qty': c['qty'] or 1} for c in sl['contents']]}
        for sl in v['trunk']['slots'] if sl['slotIndex'] < size]}


def car(b, guid):
    return next(x for x in g.read(b)['vehicles'] if x['guid'] == guid)


def slots_of(v):
    return [(sl['slotIndex'], sl['item'], sl['qty'], [(c['item'], c['qty']) for c in sl['contents']]) for sl in v['trunk']['slots']]


class GameTrunk(unittest.TestCase):
    def test_the_reported_models_get_none(self):
        for name in ('carbonrs', 'sfb1000', 'brigade', 'sanchez'):
            self.assertEqual(g.game_trunk(mh_of(name)), 0, name)

    def test_cars_keep_their_own_size(self):
        for name, size in (('caracara4x4', 6), ('elegy', 2), ('thrax', 2), ('stanier55', 2), ('burrito', 10)):
            self.assertEqual(g.game_trunk(mh_of(name)), size, name)

    def test_the_four_the_item_database_sizes_outside_the_car_classes(self):
        for name, size in g.GAME_TRUNK_OTHER.items():
            self.assertEqual(g.game_trunk(mh_of(name)), size, name)
            self.assertFalse(g.MODELS[mh_of(name)]['trunk'], name)   # never written on an add (untested classes)

    def test_a_model_it_doesnt_know(self):
        self.assertIsNone(g.game_trunk(0x12345678))

    def test_every_car_class_model_has_one(self):
        for mh, m in g.MODELS.items():
            if m['class'] in g.WEAR_CLASSES:
                self.assertGreater(g.game_trunk(mh), 0, m['name'])


@unittest.skipUnless(os.path.isfile(BAGS_SAVE), 'the game-written save with stash bags in its trunks')
class OnAGameWrittenSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = pathlib.Path(BAGS_SAVE).read_bytes()
        cls.r = g.read(cls.b)
        cls.cars = [v for v in cls.r['vehicles'] if v.get('guid')]
        cls.bike = next(v for v in cls.cars if v['trunkGame'] == 0 and not v['trunk']['size'])
        cls.cheetah = next(v for v in cls.cars if v['label'] == "'95 Cheetah")

    def test_read_gives_the_games_trunk(self):
        self.assertEqual(self.cheetah['trunkGame'], 2)
        self.assertEqual(g.MODELS[int(self.bike['model'], 16)]['class'], 'Bikes')
        cat = {c['name']: c for c in self.r['catalogue']}
        self.assertEqual((cat['carbonrs']['trunkGame'], cat['brigade']['trunkGame'], cat['thrax']['trunkGame']), (0, 0, 2))

    def test_every_car_to_10_slots_as_the_report(self):
        out, log = savedit.apply(self.b, {'garage': {'trunks': [page_trunk(v, 10) for v in self.cars]}})
        skipped = [x for x in log if x.get('skipped') == 'no_trunk']
        self.assertEqual([x['guid'] for x in skipped], [self.bike['guid']])
        self.assertEqual(skipped[0]['vehicle'], self.bike['label'])
        self.assertTrue(skipped[0]['label'].startswith('Trunk not added: '))
        self.assertEqual(car(out, self.bike['guid'])['trunk']['size'], 0)          # the bike: no trunk row
        for v in self.cars:                                                        # every other car: 10, its bags kept
            if v['guid'] != self.bike['guid']:
                after = car(out, v['guid'])
                self.assertEqual(after['trunk']['size'], 10, v['label'])
                self.assertEqual(slots_of(after), slots_of(v), v['label'])

    def test_with_experimental_it_is_written(self):
        out, log = g.apply(self.b, {'trunks': [page_trunk(self.bike, 10)], 'experimental': True})
        self.assertFalse([x for x in log if x.get('skipped')])
        self.assertEqual(car(out, self.bike['guid'])['trunk']['size'], 10)
        # a trunk row the car has already (an earlier version, another tool) can still be changed or taken out
        out2, log2 = g.apply(out, {'trunks': [{'guid': self.bike['guid'], 'size': 4, 'slots': []}]})
        self.assertFalse([x for x in log2 if x.get('skipped')])
        self.assertEqual(car(out2, self.bike['guid'])['trunk']['size'], 4)
        out3, _ = g.apply(out, {'trunks': [{'guid': self.bike['guid'], 'size': 0, 'slots': []}]})
        self.assertEqual(car(out3, self.bike['guid'])['trunk']['size'], 0)

    def test_a_bag_in_the_second_slot_stays_through_2_to_10(self):
        # the Elegys of the saves here hold their one bag in the second slot of two; the same on the Cheetah
        one = {'guid': self.cheetah['guid'], 'size': 2,
               'slots': [{'slotIndex': 1, 'item': BAG, 'qty': 1, 'contents': [{'item': LOOT, 'qty': 7}]}]}
        held, _ = g.apply(self.b, {'trunks': [one]})
        before = car(held, self.cheetah['guid'])
        self.assertEqual(slots_of(before), [(1, BAG, 1, [(LOOT, 7)])])
        out, log = g.apply(held, {'trunks': [page_trunk(before, 10)]})
        after = car(out, self.cheetah['guid'])
        self.assertEqual(after['trunk']['size'], 10)
        self.assertEqual(slots_of(after), slots_of(before))
        self.assertIn('Trunk contents updated (1 items): %s' % self.cheetah['label'], [x['label'] for x in log])


class TheSaveEditsCard(unittest.TestCase):
    def test_summarize_keeps_the_fields(self):
        import app
        out = app.summarize([{'what': 'garage', 'step': 'trunk', 'guid': '00000000000000aa', 'skipped': 'no_trunk',
                              'vehicle': 'SFB 1000', 'label': 'Trunk not added: SFB 1000 (the game gives this model no trunk)'}])
        self.assertEqual((out[0]['step'], out[0]['skipped'], out[0]['vehicle']), ('trunk', 'no_trunk', 'SFB 1000'))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_note_names_the_cars(self):
        start = JS.index('  function trunkSkipNote(changes) {')
        end = JS.index('\n  }\n', start) + 4
        changes = [{'kind': 'stat', 'label': 'x', 'step': 'trunk', 'skipped': 'no_trunk', 'vehicle': 'Carbon RS'},
                   {'kind': 'stat', 'label': 'y', 'step': 'trunk', 'skipped': 'no_trunk', 'vehicle': 'Brigade'},
                   {'kind': 'stat', 'label': 'Trunk resized (10-slot): Kamacho'}]
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump(changes, f)
        try:
            script = """const C = require(%s);
              const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'), T = s => s, sign = k => '<svg/>';
              const nf = new Intl.NumberFormat('en');
              %s
              console.log(JSON.stringify([trunkSkipNote(C), trunkSkipNote([C[2]])]));""" % (json.dumps(f.name), JS[start:end])
            out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            html, none = json.loads(out.stdout)
        finally:
            os.unlink(f.name)
        self.assertEqual(none, '')
        self.assertIn(KEYS[3], html)
        self.assertIn('Carbon RS, Brigade', html)
        self.assertNotIn('Trunk left as it is', html)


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
          const gaTrunkNew = f => Object.values(gaDraft(f).add).map(a => ({guid: 'new' + a.uid, pick: a, model: a.model, trunk: {size: 0, slots: []}}));
          %s
          const out = (() => { %s })();
          console.log(JSON.stringify(out));""" % (JS[start:end], body)
        res = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr[-2000:])
        return json.loads(res.stdout)

    def test_a_bigger_trunk_keeps_every_bag(self):
        got = self.run_js("""
          const elegy = {guid: 'aa', trunk: {size: 2, slots: [{slotIndex: 1, item: '970d49ae', qty: 1, contents: [{item: 'befb879f', qty: 3}]}]}};
          S.garage.f = {vehicles: [elegy]};
          const tr = gaTrunkResize(gaTrunkEnsure('f', elegy), 10);
          const four = gaTrunkResize({size: 10, slots: [{slotIndex: 1}, {slotIndex: 5}]}, 4);
          const none = gaTrunkResize({size: 2, slots: [{slotIndex: 1}]}, 0);
          return [tr.size, tr.slots.length, tr.slots[0].slotIndex, gaTrunkState('f', elegy).slots.length,
                  four.slots.map(x => x.slotIndex), none.slots.length];""")
        self.assertEqual(got, [10, 1, 1, 1, [1], 0])

    def test_saved_is_not_unsaved(self):
        got = self.run_js("""
          const v = {guid: 'aa', trunk: {size: 2, slots: []}};
          S.garage.f = {vehicles: [v]};
          S.state.slots = [{file: 'f', applied: null}];
          gaTrunkResize(gaTrunkEnsure('f', v), 10);
          const before = gaTrunkState('f', v);
          // Save edits: the save's applied edit is the request the page sent (gaEdit: guid and gaTrunkOut)
          S.state.slots[0].applied = {garage: {trunks: [{guid: 'aa', ...gaTrunkOut(gaDraft('f').trunks.aa)}]}};
          const after = gaTrunkState('f', v);
          gaTrunkResize(gaTrunkEnsure('f', v), 6);
          const changed = gaTrunkState('f', v);
          const plain = gaTrunkState('f', {guid: 'bb', trunk: {size: 4, slots: []}});
          return [[before.dirty, before.staged], [after.dirty, after.staged], [changed.dirty, changed.staged], [plain.dirty, plain.staged]];""")
        self.assertEqual(got, [[True, True], [False, True], [True, True], [False, False]])

    def test_a_car_being_added(self):
        got = self.run_js("""
          S.garage.f = {vehicles: [], catalogue: [{model: '0881c14e', trunkGame: 0}, {model: '3e3d1f59', trunkGame: 2}]};
          const d = gaDraft('f');
          d.add.x = {uid: 1, model: '3e3d1f59', spot: 'p:1', trunkEdit: {size: 10, slots: []}};
          d.add.y = {uid: 2, model: '0881c14e', spot: 'p:2', trunkEdit: {size: 10, slots: []}};
          S.state.slots = [{file: 'f', applied: {garage: {add: [{model: '3e3d1f59', spot: 'p:1', trunkEdit: {size: 10, slots: []}}]}}}];
          const [thrax, bike] = gaTrunkNew('f');
          return [gaTrunkState('f', thrax).dirty, gaTrunkState('f', bike).dirty, gaTrunkNone('f', thrax), gaTrunkNone('f', bike),
                  gaTrunkNoneStaged('f').map(x => x.v.guid)];""")
        self.assertEqual(got, [False, True, False, True, ['new2']])

    def test_trunkless_cars(self):
        got = self.run_js("""
          const bike = {guid: 'b1', trunkGame: 0, trunk: {size: 0, slots: []}};
          const old = {guid: 'b2', trunkGame: 0, trunk: {size: 10, slots: []}};       // a trunk row it has already
          const unknown = {guid: 'c1', trunkGame: null, trunk: {size: 0, slots: []}};
          S.garage.f = {vehicles: [bike, old, unknown]};
          for (const v of [bike, old, unknown]) gaTrunkResize(gaTrunkEnsure('f', v), 10);
          const staged = gaTrunkNoneStaged('f');
          staged.forEach(x => x.drop());
          return [gaTrunkNone('f', bike), gaTrunkNone('f', old), gaTrunkNone('f', unknown), staged.map(x => x.v.guid),
                  Object.keys(gaDraft('f').trunks).sort()];""")
        self.assertEqual(got, [True, False, False, ['b1'], ['b2', 'c1']])

    def test_the_tab_uses_them(self):
        body = JS[JS.index('  function gaTrunks(s) {'):JS.index('  function gaTrunkRender() {')]
        self.assertIn("${st.dirty ? `<span class=\"gtr-pill is-edited\">Unsaved edit</span>` : st.staged ? ", body)
        self.assertIn("T('Saved edit')", body)
        self.assertIn('const none = gaTrunkNone(s.file, sel), noneSizes = none && !gaExpSaved();', body)
        self.assertIn('[...(noneSizes ? [] : cat.sizes || [0, 2, 4, 6, 10]), ...sizes16]', body)   # trunk16: 16 after
        self.assertIn('${st.staged ? `<button type="button" class="btn small quiet" data-act="ga-tr-reset"', body)
        act = JS[JS.index('  function gaTrunkAct(b) {'):JS.index('  function panelGarage(s) {')]
        self.assertEqual(act.count('gaTrunkResize(gaTrunkEnsure(s.file, v), '), 2)
        tidy = JS[JS.index('  function gaTidy(file) {'):JS.index('  // MOVING CARS (garage.py; pull request #171')]
        self.assertIn('if ((Object.keys(g.trunks || {}).length || Object.values(g.add || {}).some(a => a?.trunkEdit)) && !gaExpSaved()) for (const x of gaTrunkNoneStaged(file)) x.drop();', tidy)
        self.assertIn('if ((Object.keys(g.trunks || {}).length || Object.values(g.add || {}).some(a => a?.trunkEdit)) && gaTrunkNoneStaged(file).length) return true;', JS)

    def test_every_new_text_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for p in files:
            d = json.loads(p.read_text('utf-8'))
            for k in KEYS:
                self.assertTrue(d.get(k), (p.name, k))
                self.assertNotEqual(d[k], k, (p.name, k))
                self.assertNotIn('—', d[k])
        for k in KEYS:
            self.assertNotIn('—', k)
            self.assertIn(k, JS)


if __name__ == '__main__':
    unittest.main()
