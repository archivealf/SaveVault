"""Mark every vehicle discovered (engine/vehicles_compendium.py) as the 'all cars discovered' reference saves hold them:
the extra pages (Emergency, Military, Trucks, Industrial, Off-Road), the held-back models, the flag, the caps that stop a
page counter at the reference save's value; and garage.fill_plan. Synthetic saves only."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import compendium as CP
import featurelib as fl
import garage
import garagedata as gd
import vehicles_compendium as V
import test_garage_upgrades as gu

ST = 'story000'


def veh_save(base=0, pages=None, counters=None):
    def arr(v):
        return {'$content': 'int_array', '$data': list(v)} if v else {'$content': 'int_array'}
    lists = [{CP.K_TYPE: t, CP.K_NAMES: arr(()), CP.K_FLAGS: arr(())} for t in range(7)]
    rows = [('int32', 'studied', 'animals', ST, 0), ('int32', 'studied', CP.C_ANIMALS2, ST, 0),
            ('int32', 'studied', 'weapons', ST, 0), ('int32', 'studied', CP.C_STANDARD, ST, 0),
            ('int32', 'studied', 'vehicles', ST, base), ('int32', 'studied', CP.C_BASE, ST, base),
            ('float', 'totalprogressmade', 'animalsdiscovered', ST, 0.0),
            ('float', 'totalprogressmade', 'vehiclesdiscovered', ST, fl.pct32(base, 200)),
            ('float', 'totalprogressmade', 'weaponsdiscovered', ST, 0.0), ('float', 'totalprogressmade', 0, ST, 0.0)]
    pages = pages or {}
    rows += [('int32', 'studied', q, ST, pages.get(q, 0)) for q in (V.CAPS if counters is None else counters)]
    return synth.container([(CP.SEC, synth.code_section(CP.SEC, {CP.K_LIST: lists})),
                            (fl.STATS, synth.stats_section(rows)), (0x3000010d, synth.empty_challenges())])


def listed(b):
    return dict(CP._lists(fl.Save(b).text(CP.SEC))[CP.T_VEHICLES])


def counter(b, q):
    return synth.stats_of(b).value('studied', q)


class Data(unittest.TestCase):
    def test_extra_models_are_catalogue_models_on_one_page(self):
        names = {m[0] for m in gd.MODELS}
        pages = [m for _, _, ms in V.PAGES for m in ms]
        for cat, q, cap, ms in V.EXTRA_PAGES:
            self.assertLessEqual(cap, len(ms))
            for m in ms:
                self.assertIn(m, names)
                self.assertNotIn(m, pages)                       # not already on a base page
        self.assertEqual(len(V.EXTRA_MODELS), len(set(V.EXTRA_MODELS)))
        self.assertEqual(len(V.EXTRA_MODELS), 40)

    def test_caps_are_the_reference_counters(self):
        self.assertEqual(sum(V.CAPS.values()), 228 + 7 + 8 + 11 + 6 + 7)
        self.assertEqual(set(V.CAPS), {q for _, q, _ in V.PAGES} | {q for _, q, _, _ in V.EXTRA_PAGES})


class AllDiscovered(unittest.TestCase):
    def test_all_reaches_the_reference_counters(self):
        out, log = V.apply(veh_save(), {'count': 'all'})
        got = listed(out)
        for m in V.ORDER:
            self.assertEqual(got[V.key_of(m)], 1)                # the default flag
        self.assertEqual(len(got), len(V.ORDER) + 1)             # and the Police Lowline's key
        self.assertIn(0x7fc98542, got)
        for m in V.HELD_ORDER:
            self.assertNotIn(V.key_of(m), got)
        total = sum(counter(out, q) for q in V.CAPS)
        self.assertEqual(counter(out, V.C_BASE), total)
        self.assertEqual(counter(out, 'vehicles'), total)
        self.assertEqual(synth.stats_of(out).value('totalprogressmade', 'vehiclesdiscovered'), 100.0)
        self.assertEqual(V.apply(out, {'count': 'all'})[0], out)  # nothing left: the same bytes
        self.assertTrue(any(x.get('what') == 'compendium_vehicles' for x in log))

    def test_held_models_and_flag_3_match_the_reference_totals(self):
        out, _ = V.apply(veh_save(), {'count': 'all', 'held': True, 'flag': 3})
        got = listed(out)
        self.assertEqual(set(got.values()), {3})
        for m in V.HELD_ORDER:
            self.assertIn(V.key_of(m), got)
        for q, cap in V.CAPS.items():
            self.assertEqual(counter(out, q), cap)               # every page exactly at the reference value
        self.assertEqual(counter(out, V.C_BASE), sum(V.CAPS.values()))

    def test_a_counter_is_never_raised_past_its_cap(self):
        q = 0xacc5c529                                            # Off-Road: 8 models, the reference reads 7
        out, _ = V.apply(veh_save(pages={q: 6}), {'count': 'all'})
        self.assertEqual(counter(out, q), 7)
        offroad = dict((e[0], e[3]) for e in V.EXTRA_PAGES)['Off-Road Vehicles']
        self.assertEqual(sum(1 for m in offroad if V.key_of(m) in listed(out)), 8)   # all 8 are listed

    def test_min_is_unchanged_and_stays_on_the_base_pages(self):
        out, _ = V.apply(veh_save(base=163), {'count': 'min'})
        self.assertEqual(counter(out, V.C_BASE), 200)
        self.assertFalse({V.key_of(m) for m in V.EXTRA_MODELS} & set(listed(out)))

    def test_model_filter_and_refusals(self):
        out, _ = V.apply(veh_save(), {'count': 'all', 'models': ['rhino', 'benson']})
        self.assertEqual(set(listed(out)), {V.key_of('rhino'), V.key_of('benson')})
        self.assertEqual(counter(out, 0x0085e736), 1)
        self.assertEqual(counter(out, 0xadeae663), 1)
        for bad in ({'flag': 2}, {'flag': True}, {'held': 1}, {'models': ['deviant']}, {'models': ['nosuchcar']}):
            with self.assertRaises(fl.FeatureError):
                V.apply(veh_save(), dict(bad, count='all'))
        V.apply(veh_save(), {'count': 'all', 'models': ['deviant'], 'held': True})

    def test_a_missing_page_counter_is_refused(self):
        base_only = [q for _, q, _ in V.PAGES]
        with self.assertRaises(fl.FeatureError):
            V.apply(veh_save(counters=base_only), {'count': 'all'})

    def test_read_reports_the_extra_pages_and_all(self):
        r = V.read(veh_save())
        self.assertEqual([p['category'] for p in r['extraPages']], [e[0] for e in V.EXTRA_PAGES])
        self.assertEqual(r['all']['adds'], len(V.ORDER) + 1)
        self.assertEqual(len(r['all']['held']), len(V.HELD_ORDER))
        self.assertEqual(r['all']['uncountedPages']['Transport Vehicles'], list(V.UNCOUNTED_PAGES['Transport Vehicles']))
        done = V.read(V.apply(veh_save(), {'count': 'all'})[0])
        self.assertEqual(done['all']['adds'], 0)


class FillPlan(unittest.TestCase):
    def test_plan_lists_unowned_models_within_the_free_spots(self):
        b = gu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 11}])
        plan = garage.fill_plan(b)
        r = garage.read(b)
        self.assertEqual(len(plan['add']), min(r['freeSpots'], garage.MAX_VEHICLES - len(r['vehicles'])))
        mods = [int(a['model'], 16) for a in plan['add']]
        self.assertEqual(len(mods), len(set(mods)))
        self.assertNotIn(garage.J('chavosxs'), mods)
        for mh in mods:
            self.assertEqual(garage.MODELS[mh]['tag'], 'garage_seen')
            self.assertNotIn(mh, garage.SPECIAL_VEHICLES)
        rec = [mh in gd.DONORS for mh in mods]
        self.assertEqual(rec, sorted(rec, reverse=True))          # donor models first
        self.assertGreater(plan['left'], 0)
        self.assertEqual(len(garage._choice({'add': plan['add']})['add']), len(plan['add']))   # apply() takes it as it is

    def test_unseen_models_only_when_asked_and_a_filter(self):
        b = gu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 11}])
        self.assertGreater(garage.fill_plan(b, unseen=True)['left'], garage.fill_plan(b)['left'])
        one = garage.fill_plan(b, models=['0x%08x' % garage.J('baller2')])
        self.assertEqual([a['model'] for a in one['add']], [fl.hexid(garage.J('baller2'))])


if __name__ == '__main__':
    unittest.main()
