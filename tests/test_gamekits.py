"""The Hillinger M306 TMR (engine/gamekits.py, 1.51.0, NeoK182 couldn't find it): the gun shop's own default kit and its
10 parts from the game's item database, offered with the experimental guns under the game's name, written like any
other gun. The item database check runs only where the owner's decoded copy is."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import gamekits
import guns
import gunvariants
import money

J = lambda x: (money.joaat(x) if isinstance(x, str) else x) & 0xffffffff
TMR = 'weaponspec_tacrifle_marksman_adv'
CATALOG = '/home/helm/sandbox/gamefiles/work/itemdb/catalog_sp.json'


class Recipe(unittest.TestCase):
    def test_the_names_are_the_hashes(self):
        self.assertEqual(J(TMR), 0xcf339c0d)
        for name, h in gamekits.HASHES.items():
            self.assertEqual(J(name), h, name)
        kit, slot, parts = gamekits.RECIPES[TMR]
        self.assertEqual(J(slot), gunvariants.KIT_SLOT[0xcf339c0d])      # the kit slot every TMR kit sits in
        self.assertEqual(len(parts), 10)
        self.assertEqual(len({J(s) for _, s in parts}), 10)              # one part per slot

    def test_it_replaces_the_reward_finish(self):
        self.assertEqual(guns.ALL_RECIPES[TMR], gamekits.RECIPES[TMR])
        self.assertNotIn(J(guns.ALL_RECIPES[TMR][0]), gunvariants.VARIANTS[0xcf339c0d][1])   # not the Black Eagle finish
        for who in ('lucia', 'jason'):
            self.assertIn(TMR, guns.EXPERIMENTAL[who])
            self.assertNotIn(TMR, guns.OFFERED[who])
        self.assertEqual(guns.rows_of(TMR), 12)

    def test_the_games_name(self):
        label, kind = guns._label(TMR)
        self.assertEqual(label, 'Hillinger M306 TMR')
        self.assertTrue(kind.startswith('Marksman'))

    @unittest.skipUnless(os.path.isfile(CATALOG), 'the owner\'s decoded item database')
    def test_against_the_item_database(self):
        with open(CATALOG, encoding='utf-8') as f:
            j = json.load(f)
        table = {}
        for e in j['5b78db8f']:
            for k in e['063fa3f2'].get('c53812ff', []):
                table[k['e9806307'] & 0xffffffff] = (k['ac2f285c'] & 0xffffffff,
                                                     [(m['e9806307'] & 0xffffffff, m['ac2f285c'] & 0xffffffff) for m in k['c53812ff']])
        kit, slot, parts = gamekits.RECIPES[TMR]
        self.assertEqual(table[J(kit)], (J(slot), [(J(a), J(b)) for a, b in parts]))


class Added(unittest.TestCase):
    def test_written_like_any_gun(self):
        import test_guns_variants as T
        b = T.make_save(comp_weapons=T.all_weapons())
        out, log = guns.apply(b, {'experimental': {'lucia': ['cf339c0d']}})
        entry = next(x for x in log if x.get('what') == 'guns')
        self.assertEqual((entry['names'], entry['rows']), (['Hillinger M306 TMR'], 12))
        c = next(x for x in guns.read(out)['characters'] if x.get('key', x.get('id')) == 'lucia' or x.get('name') == 'Lucia')
        self.assertIn('cf339c0d', [g['id'] for g in c['experimentalOwned']])


if __name__ == '__main__':
    unittest.main()
