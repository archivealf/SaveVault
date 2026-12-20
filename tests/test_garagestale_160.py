# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage stale_item bug (1.60.0): one staged payload that BOTH removes/replaces a car AND carries an in-place
experimental edit (specs/mods/sirens/untrack/owners/moves/plates/upgrades/untag/renumber) keyed on that SAME car.

Before the fix the removes ran first, the later in-place edit could not find the car's record id, and it raised
stale_item through savedit.apply -> patch_prepare as save_stale_item, FAILING THE WHOLE SAVE. The edit on a car this
same payload takes out is now dropped (with a log line), the trunk/condition idiom, so the rest of the save still
applies. A genuinely absent key that NO remove in this payload accounts for still raises stale_item (a real stale
draft). Synthetic saves only."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import money
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save

M32 = 0xffffffff


def _base(cars):
    """A save with a garage holding cars, plus the vehicle catalogue (donors) replace needs."""
    garage = fl.Save(_make_garage_save(cars))
    comp = fl.Save(veh_save())
    return synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(e[0], d) for e, d in zip(comp.ents, comp.secs)])


def _keys(b):
    v = g._view(fl.Save(b).text(money.SEC_INV))
    return {r['cols'][g.V_KEY] & M32 for r in v['vehicles'] if r['cols'][g.V_KEY] & M32}


def _donor_model(r):
    return next(c['model'] for c in r['catalogue'] if not c['owned'] and c['donor'] and c['tag'] == 'garage_seen')


class RemoveThenEditSameCar(unittest.TestCase):
    """A payload that removes car A and also carries an upgrade on A: A goes, the upgrade is skipped (not stale_item),
    and a valid upgrade on a different, still-present car B still applies."""

    def setUp(self):
        self.b = _make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x2001, 'plate': b'EN4  76T'},
            {'model': 'tulip', 'spot': 1, 'key': 0x2002, 'plate': b'AR2  28X'},
            {'model': 'comet7', 'spot': 2, 'key': 0x2003, 'plate': b'LU9  99X'},
        ])

    def test_remove_and_upgrade_same_car_succeeds_edit_skipped(self):
        out, log = g.apply(self.b, {
            'experimental': True,
            'remove': ['00002001'],
            'upgrades': [{'key': '00002001', 'add': ['nitrous']},
                         {'key': '00002002', 'add': ['nitrous']}]})
        # car A gone, cars B and C still there
        self.assertEqual(_keys(out), {0x2002, 0x2003})
        # the whole save applied: B's upgrade landed
        by_key = {v['key']: v for v in g.read(out)['vehicles']}
        self.assertEqual(by_key['00002002']['upgrades']['installed'], ['nitrous'])
        # a remove step and a skipped-removed upgrade step, no applied upgrade on the removed car
        skipped = [e for e in log if e.get('skipped') == 'removed']
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]['step'], 'upgrade')
        self.assertEqual(skipped[0]['key'], '00002001')
        self.assertIn('also removes', skipped[0]['label'])
        self.assertEqual(sum(1 for e in log if e['step'] == 'upgrade' and not e.get('skipped')), 1)

    def test_remove_and_edit_on_a_different_present_car_is_unaffected(self):
        # remove A, upgrade only B: no skip line, B upgraded, A gone
        out, log = g.apply(self.b, {
            'experimental': True,
            'remove': ['00002001'],
            'upgrades': [{'key': '00002002', 'add': ['nitrous']}]})
        self.assertEqual(_keys(out), {0x2002, 0x2003})
        self.assertEqual([e for e in log if e.get('skipped') == 'removed'], [])
        by_key = {v['key']: v for v in g.read(out)['vehicles']}
        self.assertEqual(by_key['00002002']['upgrades']['installed'], ['nitrous'])

    def test_absent_key_with_no_matching_remove_still_raises_stale_item(self):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.b, {'experimental': True, 'remove': ['00002001'],
                             'upgrades': [{'key': '00009999', 'add': ['nitrous']}]})
        self.assertEqual(str(e.exception), 'stale_item')

    def test_absent_key_no_remove_at_all_still_raises_stale_item(self):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.b, {'experimental': True, 'upgrades': [{'key': '00009999', 'add': ['nitrous']}]})
        self.assertEqual(str(e.exception), 'stale_item')

    def test_plate_edit_on_removed_car_skipped_but_other_car_plate_applies(self):
        out, log = g.apply(self.b, {
            'experimental': True,
            'remove': ['00002001'],
            'plates': [{'key': '00002001', 'from': 'EN4  76T', 'to': 'AAA  111'},
                       {'key': '00002002', 'from': 'AR2  28X', 'to': 'BBB  222'}]})
        self.assertEqual(_keys(out), {0x2002, 0x2003})
        by_key = {v['key']: v for v in g.read(out)['vehicles']}
        self.assertEqual(by_key['00002002']['plate'], 'BBB  222')
        skipped = [e for e in log if e.get('skipped') == 'removed']
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]['step'], 'plate')


class ReplaceThenEditSameCar(unittest.TestCase):
    """A payload that replaces car A's model and also carries an in-place edit on A: the old record id is gone after the
    swap, so the edit is skipped, and the replacement and a valid edit on a different car still apply."""

    def setUp(self):
        self.b = _base([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x3001, 'plate': b'EN4  76T'},
            {'model': 'tulip', 'spot': 1, 'key': 0x3002, 'plate': b'AR2  28X'},
        ])
        self.m2 = _donor_model(g.read(self.b))

    def test_replace_and_upgrade_same_car_succeeds_edit_skipped(self):
        out, log = g.apply(self.b, {
            'experimental': True,
            'replace': [{'key': '00003001', 'model': self.m2, 'record': 'donor'}],
            'upgrades': [{'key': '00003001', 'add': ['nitrous']},
                         {'key': '00003002', 'add': ['nitrous']}]})
        # old key 3001 is gone (a fresh record id took its spot); 3002 kept and upgraded
        self.assertNotIn(0x3001, _keys(out))
        by_key = {v['key']: v for v in g.read(out)['vehicles']}
        self.assertEqual(by_key['00003002']['upgrades']['installed'], ['nitrous'])
        skipped = [e for e in log if e.get('skipped') == 'removed']
        self.assertEqual(len(skipped), 1)
        self.assertEqual((skipped[0]['step'], skipped[0]['key']), ('upgrade', '00003001'))


class DropHelperCoversEveryEditGroup(unittest.TestCase):
    """_drop_edits_for_removed filters each in-place edit group by record id (e['key'] groups, bare-key lists) or by
    row GUID (owners/moves 'guid' entries), leaving the rest untouched and logging one skip line each."""

    def _req(self):
        return {
            'specs': [{'key': 0x2001, 'police': True}, {'key': 0x2002, 'police': True}],
            'mods': [{'key': 0x2001, 'set': []}, {'key': 0x2003, 'set': []}],
            'mmSwaps': [{'key': 0x2001}],
            'bulletproof': [{'key': 0x2001, 'bulletproof': True}],
            'finishes': [{'key': 0x2001, 'finish': 0x1}],
            'sirens': [{'key': 0x2001, 'spec': {}}],
            'plates': [{'key': 0x2001}, {'key': 0x2002}],
            'upgrades': [{'key': 0x2001, 'add': ['nitrous']}],
            'untrack': [0x2001, 0x2002],
            'untag': [0x2001, 0x2004],
            'renumber': [0x2001, 0x2004],
            'owners': [{'kind': 'key', 'val': 0x2001, 'owner': 0},
                       {'kind': 'guid', 'val': 0xABC, 'owner': 0},
                       {'kind': 'key', 'val': 0x2002, 'owner': 0}],
            'moves': [{'kind': 'guid', 'val': 0xABC, 'to': None},
                      {'kind': 'key', 'val': 0x2002, 'to': None}],
        }

    def test_filters_removed_keys_and_guids_and_logs(self):
        req, log = self._req(), []
        g._drop_edits_for_removed(req, log, {0x2001}, {0xABC})
        self.assertEqual([e['key'] for e in req['specs']], [0x2002])
        self.assertEqual([e['key'] for e in req['mods']], [0x2003])
        self.assertEqual(req['mmSwaps'], [])
        self.assertEqual(req['bulletproof'], [])
        self.assertEqual(req['finishes'], [])
        self.assertEqual(req['sirens'], [])
        self.assertEqual([e['key'] for e in req['plates']], [0x2002])
        self.assertEqual(req['upgrades'], [])
        self.assertEqual(req['untrack'], [0x2002])
        self.assertEqual(req['untag'], [0x2004])
        self.assertEqual(req['renumber'], [0x2004])
        self.assertEqual([e['val'] for e in req['owners']], [0x2002])
        self.assertEqual([e['val'] for e in req['moves']], [0x2002])
        # one skip line per dropped entry (owners dropped two: key 2001 and guid ABC)
        self.assertEqual(len(log), 14)
        self.assertTrue(all(e['skipped'] == 'removed' and 'also removes' in e['label'] for e in log))

    def test_all_keyword_lists_are_left_alone(self):
        req = {'untag': 'all', 'renumber': 'all'}
        log = []
        g._drop_edits_for_removed(req, log, {0x2001}, set())
        self.assertEqual(req, {'untag': 'all', 'renumber': 'all'})
        self.assertEqual(log, [])

    def test_nothing_removed_changes_nothing(self):
        req = self._req()
        before = {k: list(v) if isinstance(v, list) else v for k, v in req.items()}
        log = []
        g._drop_edits_for_removed(req, log, set(), set())
        self.assertEqual(req, before)
        self.assertEqual(log, [])


if __name__ == '__main__':
    unittest.main()
