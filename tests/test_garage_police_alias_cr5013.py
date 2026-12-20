"""Two Garage reports against 1.48.0 (engine/garage.py POLICE LOOK and HELD BACK; 1.49.0).

1. "Police '19 Buffalo" (Discord, mr.moony_): the page's police rows (1.48.0) add {"model", "spot", "record": "donor",
   "police": true}, which is exactly the add the owner's 1.45.0 PS5 test made (with "experimental": true then, which
   changes nothing written): applied to that test's own saves (research_scratch/ps5test-145/build, when on this machine)
   the engine writes the tested police Tempesta and '19 Buffalo byte for byte. Picked as the REPLACEMENT for a parked car,
   1.48.0 dropped the look: the page sent {"key", "model"} and the engine had no police on replace, so it wrote the
   plain '19 Buffalo (Neon Tide's shared community build, never tested on a PS5). A replacement takes "police" now and
   writes what the add writes, and takes the add's model_not_garageable check too.

2. The CR5013 (Discord, ongaudi): crashed the game when called. It is garage_unseen (only with Experimental), its record
   the SaveRift native build of its own model, and no save on the development machine holds one, so no fault in the
   data shows: it is held back (model_held_back), not offered even with experimental, and a car of it already in a
   save is flagged so the page can say to remove it."""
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
M32 = 0xffffffff
TEMPESTA, BUFFALO6, CRANE = 0x1044926f, 0x36f2d2cf, 0x5e2e6cb6
PS5TEST = '/home/helm/projects/gta-6-save/research_scratch/ps5test-145/build/'
HAVE_PS5TEST = all(os.path.exists(PS5TEST + 'step%d.jsav' % i) for i in (2, 3, 4))
# a game-written save (the owner's A6a, 'game only'): a whole-save apply needs the sections a synthetic save lacks
GAME = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A6a'
HAVE_GAME = os.path.exists(GAME)
FREE, PARKED, PARKED_SPOT = '72254fb4:0', '958e300a', '82398b06:0'      # in A6a: a free spot, its Chavos XS and its spot
# the police look goes under each model's NORMAL spec (POLICE LOOK)
POLICE_SPEC = {TEMPESTA: garage.J('tempesta_base_spec'), BUFFALO6: garage.J('buffalo6_base_spec')}


def new_car(before, after):
    """The one vehicle row an edit added (or put in a freed spot), its child rows and its record's bytes."""
    v0, v1 = (garage._view(fl.Save(b).text(money.SEC_INV)) for b in (before, after))
    old = {(r['guid'], r['item']) for r in v0['vehicles']}
    rows = [r for r in v1['vehicles'] if (r['guid'], r['item']) not in old]
    assert len(rows) == 1, rows
    r = rows[0]
    recs = fl.payload(fl.Save(after).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    raw = next(garage._record_raw(x) for x in recs if x[garage.K_REC_ID] & M32 == r['cols'][garage.V_KEY] & M32)
    kids = sorted((k['item'], k['slot'], k['eq']) for k in v1['kids'].get(r['guid'], []))
    return r, kids, raw


class PoliceRowIsTheTestedAdd(unittest.TestCase):
    """What the "Police Tempesta" and "Police '19 Buffalo" rows send is what the PS5 test wrote."""
    def setUp(self):
        if not HAVE_GAME:
            self.skipTest('the game-written save A6a is not on this machine')
        self.base = open(GAME, 'rb').read()
        self.spot = FREE

    def test_the_row_writes_what_the_experimental_add_wrote(self):
        for mh in (TEMPESTA, BUFFALO6):
            row = {'add': [{'model': '%08x' % mh, 'spot': self.spot, 'record': 'donor', 'police': True}]}
            old = {'add': [{'model': '%08x' % mh, 'spot': self.spot, 'police': True}], 'experimental': True}
            a, la = garage.apply(self.base, row)
            b, lb = garage.apply(self.base, old)
            self.assertEqual(a, b, '%08x' % mh)
            r, kids, raw = new_car(self.base, a)
            self.assertEqual(r['item'], garage.MODELS[mh]['item'])
            self.assertEqual(r['cols'][garage.V_BITS], garage.PARKED_BITS)
            self.assertEqual(garage._record_model(raw), mh)
            build = garage._police_build(mh)
            self.assertEqual(build['spec'], POLICE_SPEC[mh])
            self.assertEqual(len(raw), build['bytes'])
            self.assertIn(bytes.fromhex(build['parts_hex']), raw)          # the patrol car's parts, as built
            self.assertEqual(len(kids), len(garage._written_child_rows(mh, True)))
            self.assertTrue(all(e.get('police') for e in la if e.get('step') == 'vehicle'))

    @unittest.skipUnless(HAVE_PS5TEST, "the owner's 1.45.0 PS5 test build isn't on this machine")
    def test_the_row_rebuilds_the_ps5_tested_saves_byte_for_byte(self):
        # with the trackers written (WRITE_TRACKERS, what 1.45.0 to 1.49.0 wrote) the row rebuilds the tested saves byte
        # for byte; since 1.50.0 it writes that tested car less exactly its tracker (TRACKERS; test_garage_trackers.py
        # checks it is the tested save with "untrack" applied). Since 1.59.1 a police look has its model's trunk row
        # (POLICE TRUNKS), which the tested '19 Buffalo had not: with that size left out it is the tested save
        s2, s3, s4 = (open(PS5TEST + 'step%d.jsav' % i, 'rb').read() for i in (2, 3, 4))
        with mock.patch.object(garage, 'WRITE_TRACKERS', True), mock.patch.dict(garage.MODELS[BUFFALO6], {'trunk': None}):
            for base, want, mh, spot in ((s2, s3, TEMPESTA, '01c675fb:0'), (s3, s4, BUFFALO6, '01c675fb:1')):
                out, _ = garage.apply(base, {'add': [{'model': '%08x' % mh, 'spot': spot, 'record': 'donor', 'police': True}]})
                self.assertEqual(out, want, '%08x' % mh)


class PoliceReplacement(unittest.TestCase):
    """A police row picked as the replacement for a parked car keeps the look (1.48.0 wrote the plain car)."""
    def setUp(self):
        if not HAVE_GAME:
            self.skipTest('the game-written save A6a is not on this machine')
        self.base = open(GAME, 'rb').read()
        self.spot = PARKED_SPOT

    def test_replace_writes_what_remove_then_add_writes(self):
        for mh in (TEMPESTA, BUFFALO6):
            rep, log = garage.apply(self.base, {'replace': [{'key': PARKED, 'model': '%08x' % mh, 'police': True}]})
            gone, _ = garage.apply(self.base, {'remove': [PARKED]})
            add, _ = garage.apply(gone, {'add': [{'model': '%08x' % mh, 'spot': self.spot, 'record': 'donor', 'police': True}]})
            self.assertEqual(rep, add, '%08x' % mh)
            self.assertTrue(any(e.get('step') == 'vehicle' and e.get('police') for e in log))
            _, _, raw = new_car(self.base, rep)
            self.assertIn(bytes.fromhex(garage._police_build(mh)['parts_hex']), raw)

    def test_a_plain_replacement_stays_plain(self):
        rep, log = garage.apply(self.base, {'replace': [{'key': PARKED, 'model': '%08x' % BUFFALO6}]})
        _, _, raw = new_car(self.base, rep)
        self.assertNotIn(bytes.fromhex(garage._police_build(BUFFALO6)['parts_hex']), raw)
        self.assertFalse(any(e.get('police') for e in log if e.get('step') == 'vehicle'))

    def test_refusals(self):
        for x, code in (({'model': '%08x' % garage.J('chavosxs'), 'police': True}, 'no_police_build'),
                        ({'model': '%08x' % BUFFALO6, 'police': True, 'record': 'none'}, 'bad_request'),
                        ({'model': '%08x' % BUFFALO6, 'police': 1}, 'bad_request'),
                        # a replacement takes the add's check: an ungaragerable model only with experimental
                        ({'model': '%08x' % garage.J('bulldozer')}, 'model_not_garageable')):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.base, {'replace': [dict(x, key=PARKED)]})
            self.assertEqual(str(e.exception), code, x)
        out, _ = garage.apply(self.base, {'replace': [{'key': PARKED, 'model': '%08x' % garage.J('bulldozer')}],
                                          'experimental': True})
        self.assertNotEqual(out, self.base)


class CR5013HeldBack(unittest.TestCase):
    def setUp(self):
        self.base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])

    def test_what_the_data_says(self):
        m = garage.MODELS[CRANE]
        self.assertEqual((m['name'], m['label'], m['class'], m['tag']), ('crane', 'CR5013', 'Industrial', 'garage_unseen'))
        d = garage._donor(CRANE, False)
        self.assertEqual((d['source'], d['spec'] & M32, d['words']), ('native', garage.J('crane_base_spec'), 55))
        self.assertEqual(garage._vehicle_child_rows(CRANE), [])
        self.assertNotIn(CRANE, garage.SPECIAL_VEHICLES)

    def test_refused_even_with_experimental(self):
        for exp in (False, True):
            for choice in ({'add': [{'model': '5e2e6cb6'}]}, {'add': [{'model': '5e2e6cb6', 'record': 'donor'}]},
                           {'replace': [{'key': PARKED, 'model': '5e2e6cb6'}]}):
                with self.assertRaises(fl.FeatureError) as e:
                    garage.apply(self.base, dict(choice, experimental=exp))
                self.assertEqual(str(e.exception), 'model_held_back')

    def test_not_offered(self):
        r = garage.read(self.base)
        self.assertNotIn('5e2e6cb6', {c['model'] for c in r['catalogue']})
        self.assertNotIn({'model': '5e2e6cb6'}, garage.fill_plan(self.base, unseen=True)['add'])
        self.assertIn('%08x' % garage.J('bulldozer'), {c['model'] for c in r['catalogue']})   # still there with Experimental

    @unittest.skipUnless(HAVE_GAME, 'the game-written save A6a is not on this machine')
    def test_a_car_already_added_is_flagged_and_removable(self):
        held = dict(garage.HELD_BACK)
        garage.HELD_BACK.clear()                    # as 1.48.0 added it
        try:
            b, _ = garage.apply(open(GAME, 'rb').read(), {'add': [{'model': '5e2e6cb6', 'spot': FREE}], 'experimental': True})
        finally:
            garage.HELD_BACK.update(held)
        cars = garage.read(b)['vehicles']
        crane = next(v for v in cars if v['model'] == '5e2e6cb6')
        self.assertEqual(crane['heldBack'], garage.HELD_BACK[CRANE])
        self.assertTrue(all(v['heldBack'] is None for v in cars if v is not crane))
        out, _ = garage.apply(b, {'remove': [crane['spotId']]})
        self.assertNotIn('5e2e6cb6', {v['model'] for v in garage.read(out)['vehicles']})


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageSendsTheLook(unittest.TestCase):
    """The page: a police row picked as a replacement sends "police": true; Add sends it as before."""
    def test_replace_pick_and_edit(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        cut = lambda head: app[app.index(head):app.index('\n  }\n', app.index(head)) + 4]
        script = r"""
const S = {ga: {replaceFor: {file: 'F', spot: 'p:0', ident: '00001001'}}, garage: {F: {}}};
const m = {model: '36f2d2cf', label: "'19 Buffalo", policeLook: true}, plain = {model: '16186345', label: 'Chavos XS'};
const g = {add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, untag: {}};
const gaIndex = () => ({byId: new Map([[m.model, m], [plain.model, plain]])}), gaDraft = () => g, gaTidy = () => {}, gaCount = () => 1;
""" + cut('  function gaReplacePick(') + cut('  function gaEdit(') + r"""
const out = {};
gaReplacePick('F', '36f2d2cf', true); out.police = gaEdit(g).replace; out.label = g.replace['p:0'].label;
S.ga.replaceFor = {file: 'F', spot: 'p:0', ident: '00001001'};
gaReplacePick('F', '36f2d2cf'); out.plain = gaEdit(g).replace;
S.ga.replaceFor = {file: 'F', spot: 'p:0', ident: '00001001'};
gaReplacePick('F', '16186345', true); out.noLook = gaEdit(g).replace;
console.log(JSON.stringify(out));
"""
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {
            'police': [{'key': '00001001', 'model': '36f2d2cf', 'police': True}], 'label': "Police '19 Buffalo",
            'plain': [{'key': '00001001', 'model': '36f2d2cf'}], 'noLook': [{'key': '00001001', 'model': '16186345'}]})
        # the Add button's handler passes the row's police flag both ways (and, since 1.50.0, its police variant; since
        # 1.60.0 the police spec card's flag too, test_policeswap_160)
        self.assertIn("gaReplacePick(s.file, b.dataset.id, b.dataset.police === '1', b.dataset.variant || '', b.dataset.pspec === '1')", app)
        # (1.54.0: and the police spec card's flag, garage.py POLICE SPEC)
        self.assertIn("gaAdd(s.file, b.dataset.id, b.dataset.police === '1', b.dataset.variant || '', b.dataset.pspec === '1')", app)


if __name__ == '__main__':
    unittest.main()
