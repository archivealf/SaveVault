# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, GARAGEREFUSE (engine/garage.py; Discord, bester017, 1.59.5, Windows): "Error code: save_bad_request Part:
garage (garage.py line 3910) garage: refused", after giving every car a 10-slot trunk and police lights and siren to
an Infernus.

A trunk edit sends the whole trunk, the page copying the bags the save holds into it (gaTrunkEnsure), and _trunk_spec
refused a bag row over 99 (TRUNK_QTY_MAX) or with an item 0 (v1.59.5 line 3910), so one bag of the save with more than
99 of something failed the whole edit, every other car and section with it. Checked here:
- the request parses such a count (only a number that isn't a whole number is a bad_request, named);
- a count the car's trunk already holds is written back as it is (the 10-slot resize goes ahead);
- one the trunk doesn't hold leaves that car's trunk as it is, with a log line naming the car and the row, and every
  other edit (the other cars' trunks, the Infernus' lights and siren) is written;
- app.summarize keeps that line's fields for the Save edits card, which says so (trunkSkipNote), and the Trunks tab
  says a bag over 99 is kept as the save has it;
- the new texts in all 14 languages."""
import copy
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: E402,F401  (puts engine/ on the path)
import featurelib as fl  # noqa: E402
import garage as g  # noqa: E402
import garagepolice as gp  # noqa: E402
import garagepolicekit as gpk  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
import savedit  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
BAGS_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0005'     # game-written, stash bags in 15 trunks
INFERNUS_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0000'  # game-written, a parked '96 Infernus
INFERNUS = 0xac33179c
WEED, BAG = 'befb879f', '8c703474'
KEYS = ('Trunk left as it is, the rest of the edit was saved:',
        'A trunk slot or bag takes 1 to {0} of an item. Set the number again on the Trunks tab, then save.',
        'The save has {0} here. Saving keeps it as it is; a number you set here goes from 1 to {1}.')


def page_trunks(b, size=10):
    """The "trunks" the page sends after a size pick on every car: each car's slots as the save holds them
    (gaTrunkEnsure, gaTrunkOut: qty || 1)."""
    out = []
    for v in g.read(b)['vehicles']:
        if not v.get('guid'):
            continue
        out.append({'guid': v['guid'], 'size': size, 'slots': [
            {'slotIndex': sl['slotIndex'], 'item': sl['item'], 'qty': sl['qty'] or 1,
             'contents': [{'item': c['item'], 'qty': c['qty'] or 1} for c in sl['contents']]}
            for sl in v['trunk']['slots']]})
    return out


def trunk_of(b, guid):
    v = next(x for x in g.read(b)['vehicles'] if x['guid'] == guid)
    return v['trunk']['size'], [(sl['slotIndex'], sl['item'], sl['qty'], [(c['item'], c['qty']) for c in sl['contents']])
                                for sl in v['trunk']['slots']]


def first_bag(trunks):
    """(trunk edit, its first bag row) of the first car with loot in a bag."""
    tr = next(t for t in trunks if any(sl['contents'] for sl in t['slots']))
    return tr, next(sl for sl in tr['slots'] if sl['contents'])['contents'][0]


class TheRequest(unittest.TestCase):
    def parse(self, qty, where='contents'):
        sl = {'slotIndex': 0, 'item': BAG, 'qty': 1, 'contents': [{'item': WEED, 'qty': 1}]}
        if where == 'contents':
            sl['contents'][0]['qty'] = qty
        else:
            sl['qty'] = qty
        return g._choice({'trunks': [{'guid': '0000000000001234', 'size': 10, 'slots': [sl]}]})

    def test_a_count_over_99_or_under_1_parses(self):
        for where in ('contents', 'slot'):
            for qty in (100, 150, 5000, 0, -1):
                with self.subTest(where=where, qty=qty):
                    req = self.parse(qty, where)
                    sl = req['trunks'][0]['slots'][0]
                    row = sl['contents'][0] if where == 'contents' else sl
                    self.assertEqual(row['qty'], qty)
                    self.assertTrue(g._trunk_odd(row))
        self.assertFalse(g._trunk_odd({'item': 1, 'qty': 99}))
        self.assertTrue(g._trunk_odd({'item': 0, 'qty': 1}))

    def test_only_a_number_that_isnt_whole_is_bad_and_named(self):
        for qty in ('99', 1.5, True, None, 2 ** 31, -2 ** 31 - 1):
            with self.subTest(qty=qty):
                with self.assertRaises(fl.FeatureError) as ctx:
                    self.parse(qty)
                self.assertEqual(str(ctx.exception), 'bad_request')
                self.assertIn('bag quantity: not a whole number', ctx.exception.detail)


class ApplyHelpers(unittest.TestCase):
    def test_trunk_over_counts_the_rows_the_trunk_holds(self):
        v = {'kids': {20: [{'guid': 30, 'item': int(BAG, 16), 'qty': 1}],
                      30: [{'guid': 40, 'item': int(WEED, 16), 'qty': 150}]}}
        tr = {'guid': 20}
        held = [{'slotIndex': 0, 'item': int(BAG, 16), 'qty': 1, 'contents': [{'item': int(WEED, 16), 'qty': 150}]}]
        self.assertEqual(g._trunk_over(v, tr, held), [])
        twice = held + [{'slotIndex': 1, 'item': int(BAG, 16), 'qty': 1, 'contents': [{'item': int(WEED, 16), 'qty': 150}]}]
        self.assertEqual(g._trunk_over(v, tr, twice), [{'item': int(WEED, 16), 'qty': 150, 'bag': int(BAG, 16)}])
        other = [{'slotIndex': 0, 'item': int(BAG, 16), 'qty': 1, 'contents': [{'item': int(WEED, 16), 'qty': 151}]}]
        self.assertEqual(len(g._trunk_over(v, tr, other)), 1)
        self.assertEqual(len(g._trunk_over(v, None, held)), 1)            # a car with no trunk yet holds nothing
        self.assertEqual(g._trunk_over(v, None, [{'slotIndex': 0, 'item': int(BAG, 16), 'qty': 1,
                                                  'contents': [{'item': int(WEED, 16), 'qty': 99}]}]), [])


@unittest.skipUnless(os.path.isfile(BAGS_SAVE), 'the game-written save with stash bags')
class OnTheBagsSave(unittest.TestCase):
    """SARC0005: 15 cars, a stash bag in each trunk."""

    @classmethod
    def setUpClass(cls):
        cls.b = pathlib.Path(BAGS_SAVE).read_bytes()

    def test_the_report_no_longer_fails_the_save(self):
        trunks = page_trunks(self.b)
        tr, row = first_bag(trunks)
        before = trunk_of(self.b, tr['guid'])
        row['qty'] = 150                                     # a bag over 99 the save doesn't hold
        out, log = savedit.apply(self.b, {'garage': {'trunks': trunks, 'experimental': True}})
        self.assertEqual(trunk_of(out, tr['guid']), before)  # that car's trunk as it was
        left = [x for x in log if x.get('skipped') == 'qty_over']
        self.assertEqual(len(left), 1)
        self.assertEqual(left[0]['guid'], tr['guid'])
        self.assertEqual(left[0]['qtyMax'], 99)
        self.assertEqual([(o['item'], o['qty']) for o in left[0]['over']], [(row['item'], 150)])
        self.assertTrue(left[0]['label'].startswith('Trunk left as it is: %s (' % left[0]['vehicle']))
        for t in trunks:                                     # every other car's trunk is the 10-slot one
            if t['guid'] != tr['guid']:
                self.assertEqual(trunk_of(out, t['guid'])[0], 10, t['guid'])

    def test_with_1595s_check_it_was_the_reported_refusal(self):
        trunks = page_trunks(self.b)
        _, row = first_bag(trunks)
        row['qty'] = 150
        old = g._trunk_spec

        def strict(x):                                       # v1.59.5's rule: 1 to 99, or bad_request
            size, slots = old(x)
            if any(g._trunk_odd(r) for sl in slots or () for r in [sl] + sl['contents']):
                raise fl.FeatureError('bad_request')
            return size, slots
        with mock.patch.object(g, '_trunk_spec', strict):
            with self.assertRaises(savedit.SaveError) as ctx:
                savedit.apply(self.b, {'garage': {'trunks': trunks, 'experimental': True}})
        self.assertEqual(str(ctx.exception), 'bad_request')
        self.assertEqual(ctx.exception.part, 'garage')

    def test_a_count_the_save_holds_is_kept_through_a_resize(self):
        trunks = page_trunks(self.b, size=None)
        tr, row = first_bag(trunks)
        tr.pop('size')
        row['qty'] = 150
        with mock.patch.object(g, 'TRUNK_QTY_MAX', 999):    # a save whose bag holds 150 (another tool, or the game)
            held, _ = g.apply(self.b, {'trunks': [tr], 'experimental': True})
        self.assertIn(150, [q for _, _, _, cs in trunk_of(held, tr['guid'])[1] for _, q in cs])
        trunks = page_trunks(held)                           # the page copies it: every car to 10 slots
        out, log = savedit.apply(held, {'garage': {'trunks': trunks, 'experimental': True}})
        self.assertFalse([x for x in log if x.get('skipped')])
        size, slots = trunk_of(out, tr['guid'])
        self.assertEqual(size, 10)
        self.assertEqual(slots, trunk_of(held, tr['guid'])[1])
        again, log2 = g.apply(out, {'trunks': page_trunks(out), 'experimental': True})   # once more: a no-op
        self.assertEqual(trunk_of(again, tr['guid']), (size, slots))
        self.assertFalse([x for x in log2 if x.get('skipped')])


@unittest.skipUnless(os.path.isfile(INFERNUS_SAVE), 'the game-written save with an Infernus')
class OnTheInfernusSave(unittest.TestCase):
    """SARC0000: a parked '96 Infernus. Its lights and siren come from other cars' parts (mmSwaps, the Merge Cars
    workbench): a parked Infernus isn't a police car, so the Lights and siren control (sirens) isn't offered on it."""

    @classmethod
    def setUpClass(cls):
        cls.b = pathlib.Path(INFERNUS_SAVE).read_bytes()
        cls.inf = next(v for v in g.read(cls.b)['vehicles'] if v['model'] == fl.hexid(INFERNUS))

    def test_the_infernus_is_offered_no_sirens_section(self):
        self.assertFalse(self.inf['sirenEdit'])
        self.assertEqual(self.inf['sirenWhy'], 'not_police')
        with self.assertRaises(fl.FeatureError) as ctx:
            g.apply(self.b, {'sirens': [{'key': self.inf['key'], 'bar': fl.hexid(next(iter(gp.ROOF_BAR_BY_HASH)))}],
                             'experimental': True})
        self.assertEqual(str(ctx.exception), 'read_only')

    def test_lights_and_siren_and_every_trunk_with_one_bad_bag(self):
        bar, sound = next(iter(gp.ROOF_BAR_BY_HASH)), next(iter(gpk.SIREN_SOUNDS))
        trunks = page_trunks(self.b)
        bad = next(t for t in trunks if t['guid'] != self.inf['guid'])
        bad['slots'] = [{'slotIndex': 0, 'item': BAG, 'qty': 1, 'contents': [{'item': WEED, 'qty': 500}]}]
        edit = {'garage': {'trunks': trunks, 'experimental': True,
                           'mmSwaps': [{'key': self.inf['key'], 'put': [fl.hexid(bar), fl.hexid(sound)]}]}}
        out, log = savedit.apply(self.b, copy.deepcopy(edit))
        self.assertEqual([x['guid'] for x in log if x.get('skipped') == 'qty_over'], [bad['guid']])
        self.assertEqual(trunk_of(out, bad['guid']), trunk_of(self.b, bad['guid']))
        self.assertEqual(trunk_of(out, self.inf['guid'])[0], 10)
        parts, = [x for x in log if x.get('step') == 'mods' and x.get('key') == self.inf['key']]
        self.assertIn("Parts from other cars (experimental): '96 Infernus", parts['label'])
        inf = next(v for v in g.read(out)['vehicles'] if v['guid'] == self.inf['guid'])
        self.assertNotEqual(inf['mods'], self.inf['mods'])   # the Infernus' record has the parts


class TheSaveEditsCard(unittest.TestCase):
    def test_summarize_keeps_the_fields(self):
        import app
        log = [{'what': 'garage', 'step': 'trunk', 'guid': '00000000000000aa', 'skipped': 'qty_over', 'vehicle': 'Thrax',
                'qtyMax': 99, 'over': [{'item': WEED, 'qty': 150, 'bag': BAG, 'name': 'Weed'}],
                'label': 'Trunk left as it is: Thrax (Weed x150; a trunk slot or bag takes 1 to 99)'},
               {'what': 'garage', 'step': 'trunk', 'guid': '00000000000000bb', 'label': 'Trunk resized (10-slot): Kamacho'}]
        out = app.summarize(log)
        self.assertEqual(out[0]['skipped'], 'qty_over')
        self.assertEqual((out[0]['vehicle'], out[0]['qtyMax'], out[0]['over'][0]['qty']), ('Thrax', 99, 150))
        self.assertNotIn('skipped', out[1])

    def test_clskipnote_shows_it(self):
        self.assertIn("+ gunFullNote(changes) + trunkSkipNote(changes);", JS)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_note(self):
        start = JS.index('  function trunkSkipNote(changes) {')
        end = JS.index('\n  }\n', start) + 4
        changes = [{'kind': 'stat', 'label': 'x', 'step': 'trunk', 'skipped': 'qty_over', 'vehicle': 'Thrax', 'qtyMax': 99,
                    'over': [{'item': WEED, 'qty': 150, 'bag': BAG, 'name': 'Weed'}]},
                   {'kind': 'stat', 'label': 'Trunk resized (10-slot): Kamacho'}]
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump(changes, f)
        try:
            script = """const C = require(%s);
              const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'), T = s => s, sign = k => '<svg/>';
              const nf = new Intl.NumberFormat('en');
              %s
              console.log(JSON.stringify([trunkSkipNote(C), trunkSkipNote([C[1]])]));""" % (json.dumps(f.name), JS[start:end])
            out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            html, none = json.loads(out.stdout)
        finally:
            os.unlink(f.name)
        self.assertEqual(none, '')
        self.assertIn('callout warn trunk-skip', html)
        self.assertIn(KEYS[0], html)
        self.assertIn('Thrax (Weed ×150)', html)
        self.assertIn('takes 1 to 99 of an item', html)
        self.assertIn('data-no-i18n', html)

    def test_the_trunks_tab_says_a_bag_over_99_is_kept(self):
        body = JS[JS.index('  function gaTrunks(s) {'):JS.index('  function gaTrunkAct(b) {')]
        self.assertIn("(c.qty || 0) > qtyMax ? `<span class=\"gtr-comm-sub gtr-over\">", body)
        self.assertIn(KEYS[2], body)
        # every number the page writes into a trunk stays 1 to 99 (the engine's rule for rows the save doesn't hold)
        act = JS[JS.index('  function gaTrunkAct(b) {'):JS.index('  function panelGarage(s) {')]
        self.assertEqual(act.count('Math.max(1, Math.min(qtyMax'), 9)

    def test_every_new_text_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for p in files:
            d = json.loads(p.read_text('utf-8'))
            for k in KEYS:
                self.assertIn(k, d, (p.stem, k[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), (p.stem, k[:40]))
                self.assertNotIn(chr(0x2014), d[k])
                self.assertNotEqual(d[k], k, (p.stem, k[:40]))


if __name__ == '__main__':
    unittest.main()
