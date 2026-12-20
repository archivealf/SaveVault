"""Four smaller fixes from the 100% save: the compendium's second animal counter stops at the tabs' 232, the vehicle
page sum is not an invariant, a gang operation cleared everywhere may have no successful hit, and Tyrone buys
jewelry."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import compendium as CP
import featurelib as fl
import fencing
import gangs
import vehicles_compendium as V

ST = 'story000'


def compendium_save(animals=(), studied=0, studied2=0, extra_rows=()):
    def arr(v):
        return {'$content': 'int_array', '$data': list(v)} if v else {'$content': 'int_array'}
    lists = [{CP.K_TYPE: t, CP.K_NAMES: arr(animals if t == CP.T_ANIMALS else ()),
              CP.K_FLAGS: arr([1] * len(animals) if t == CP.T_ANIMALS else ())} for t in range(7)]
    rows = [('int32', 'studied', 'animals', ST, studied), ('int32', 'studied', CP.C_ANIMALS2, ST, studied2),
            ('int32', 'studied', 'weapons', ST, 0), ('int32', 'studied', CP.C_STANDARD, ST, 0),
            ('int32', 'studied', 'vehicles', ST, 0), ('int32', 'studied', CP.C_BASE, ST, 0),
            ('float', 'totalprogressmade', 'animalsdiscovered', ST, fl.pct32(studied, 100)),
            ('float', 'totalprogressmade', 'vehiclesdiscovered', ST, 0.0),
            ('float', 'totalprogressmade', 'weaponsdiscovered', ST, 0.0), ('float', 'totalprogressmade', 0, ST, 0.0)]
    rows += [('int32', 'studied', q, ST, 0) for _, q, _ in V.PAGES] + list(extra_rows)
    return synth.container([(CP.SEC, synth.code_section(CP.SEC, {CP.K_LIST: lists})),
                            (fl.STATS, synth.stats_section(rows)), (0x3000010d, synth.empty_challenges())])


class CompendiumAnimals(unittest.TestCase):
    def test_second_counter_stops_at_the_tabs(self):
        cand = [c['hash'] for c in CP.CANDIDATES[CP.T_ANIMALS]]
        b = compendium_save(animals=cand[:230], studied=240, studied2=230)
        out, _ = CP.apply(b, {'groups': ['animals']})
        st = synth.stats_of(out)
        self.assertEqual(st.value('studied', 'animals'), 240 + len(cand) - 230)     # every added animal counts here
        self.assertEqual(st.value('studied', CP.C_ANIMALS2), CP.ANIMAL_TABS)         # 232, not 245
        self.assertEqual(CP.ANIMAL_TABS, 61 + 35 + 18 + 34 + 6 + 60 + 18)

    def test_counters_are_bounded_by_the_list(self):
        cand = [c['hash'] for c in CP.CANDIDATES[CP.T_ANIMALS]]
        ok = CP.read(compendium_save(animals=cand[:10], studied=10, studied2=10))['counters']['animals']
        self.assertEqual((ok['listedCounting'], ok['listed'], ok['consistent']), (10, 10, True))
        bad = CP.read(compendium_save(animals=cand[:10], studied=100, studied2=100))['counters']['animals']
        self.assertIs(bad['consistent'], False)                                     # 100 counted for 10 listed


class VehiclePageSum(unittest.TestCase):
    def test_no_alarm_when_the_pages_add_up_to_more(self):
        b = compendium_save(extra_rows=[('int32', 'studied', 0x0c2adc23, ST, 2)])   # 2 in the owner's newest save
        r = V.read(b)
        self.assertNotIn('pageSumConsistent', r)
        self.assertEqual((r['pageSum']['excess'], r['pagesConsistent']), (2, True))


class GangHit(unittest.TestCase):
    def test_cleared_everywhere_without_a_hit_is_in_step(self):
        cleared = {'hit': True, 'cleared': True}
        self.assertTrue(gangs.hit_in_step(cleared, 0, True))           # VIC's PTT Abandoned Community Center
        self.assertTrue(gangs.hit_in_step(cleared, 1, True))
        self.assertFalse(gangs.hit_in_step({'hit': True, 'cleared': False}, 0, False))
        self.assertFalse(gangs.hit_in_step({'hit': False, 'cleared': True}, 1, True))
        self.assertFalse(gangs.hit_in_step(cleared, 0, False))         # the stats don't say cleared


class FencingBuyers(unittest.TestCase):
    def test_tyrone_buys_jewelry(self):
        self.assertIn('tyrone', fencing.BUYERS['jewelry'])
        self.assertEqual(fencing.BUYERS['jewelry'][0], 'yasmani')     # still the default on a save with no sales


if __name__ == '__main__':
    unittest.main()
