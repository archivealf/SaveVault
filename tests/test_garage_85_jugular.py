"""Two garage add paths that put cars in the game that it doesn't show right (engine/garage.py, 3 Dec 2026).

GitHub issue #85 (1.43.7): the GTA+ Elegy added to the GTA+ (Caledonia Boulevard / Crosstown) garage showed on the map
but the garage stayed empty and its spot taken. The game delivers that car itself (task 8c9379f4, ft_gta_plus_garage)
and its record names a GTA+ variant model, so the edition add of the Elegy is refused unless experimental: true
(edition_not_delivered). A car added that way comes out again by removing it by its spot, which frees the spot.

Discord "Jugular gifted" (nassct): a car added with no record (SaveKey 0) spawns on its brake discs with no wheels. The
Jugular and 13 more garage_seen models have no donor record or stock build, so they always took that path; it is now
refused unless experimental: true (no_parts_record), read() flags them noRecord, and fill_plan leaves them out.
1.54.0 (GAME VARIANTS): each of them has a build of the game's own configuration (garagevariants.GAME_STOCK), so with
experimental: true it goes in with that record; without it the add is experimental_only (untested on a PS5), and the
old no-record shape is still there with "record": "none" and experimental.

The module notes CARS WITHOUT A RECORD and GTA+ ELEGY hold the evidence; the last class re-checks the parts of it that
the owner's game-only saves give, where they are on this machine. Synthetic saves for the plan-level gates."""
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import test_garage_rebuild as tr
import copyedits
import featurelib as fl
import garage
import garagedata as gd
import money

M32 = 0xffffffff
JUGULAR = garage.J('jugular')                    # 0xf38c4245, garage_seen, no donor record and no stock build
ELEGY = garage.J('elegy')                        # the GTA+ Elegy as an edition car (and the base '90 Elegy)
GPLUS = 0xa5e222d4                               # the GTA+ garage ("Crosstown Garage", Caledonia Boulevard)
BALLER = 0x08852855                              # a garage_seen model with a stock build and a clean donor
# the garage_seen models no save and no stock build has a record for (14 on 3 Dec 2026; 13 since 1.51.0, whose
# garagestock has the Esskey's PS5-tested build: tools/gen_garagestock_ps5.py); since 1.54.0 each has a game data build
GAME_BUILD_SEEN = {'Asterope GZ', 'Street Blazer', 'FAN-E', "'85 Emperor", "'78 Journey", 'Jugular', 'Sojourn',
                  'Nimbe', 'Ragno', "'86 Rancher", "'70 Reclaimer", "'82 Ruiner", 'Transient'}
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
A0 = SAVES + 'A0'                                # owner's first save: no Elegy row at all, the GTA+ garage not owned
B7A = SAVES + 'B7a'                              # playthrough B: the Elegy waiting for delivery (SaveKey 0)
REAL = tr.REAL                                   # the owner's Autosave the other garage tests use
GAME_ONLY = ['A0', 'A1', 'A2', 'A3', 'A4', 'A5', 'A5as', 'A6a', 'A6as', 'A6b', 'A6c_as', 'B7a', 'B7as_a', 'B7as_b', 'B7b']


def plan(b, choice):
    """garage._plan on a save (no write): (gives, adds)."""
    s = fl.Save(b)
    v = garage._view(s.text(money.SEC_INV))
    return garage._plan(garage._choice(choice), v, garage._context(s, v))


def vehicles(b):
    return garage.read(b)['vehicles']


class NoRecordGate(unittest.TestCase):
    """no_parts_record: a non-edition car that would go in without a record needs experimental: true."""
    def setUp(self):
        self.b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])   # two spots free

    def test_jugular_has_only_a_game_data_build(self):
        self.assertEqual(garage.MODELS[JUGULAR]['tag'], 'garage_seen')
        self.assertNotIn(JUGULAR, gd.DONORS)
        self.assertEqual(garage._donor(JUGULAR, False)['source'], 'gamedata')
        self.assertEqual(garage._record_mode({'model': JUGULAR, 'edition': False, 'record': 'auto'}), 'donor')

    def test_jugular_refused_without_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            plan(self.b, {'add': [{'model': '%08x' % JUGULAR}]})
        self.assertEqual(str(e.exception), 'experimental_only')

    def test_explicit_none_refused_without_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            plan(self.b, {'add': [{'model': '%08x' % BALLER, 'record': 'none'}]})
        self.assertEqual(str(e.exception), 'no_record_asked')        # the Baller has a record (GitHub #196)

    def test_jugular_with_experimental_is_the_old_no_record_shape(self):
        mode, _out, nrec, nv, _kids = tr._add_rows(self.b, '%08x' % JUGULAR, record='none', experimental=True)
        self.assertEqual((mode, nrec), ('none', 0))
        self.assertEqual(nv['cols'][garage.V_KEY] & M32, 0)
        self.assertEqual(nv['cols'][garage.V_BITS], 0)

    def test_jugular_with_experimental_gets_the_game_data_record(self):
        mode, _out, nrec, nv, _kids = tr._add_rows(self.b, '%08x' % JUGULAR, experimental=True)
        self.assertEqual((mode, nrec), ('donor', 1))
        self.assertNotEqual(nv['cols'][garage.V_KEY] & M32, 0)
        self.assertEqual(nv['cols'][garage.V_BITS], garage.PARKED_BITS)

    def test_a_model_with_a_record_needs_no_flag(self):
        _gives, adds = plan(self.b, {'add': [{'model': '%08x' % BALLER}]})
        self.assertEqual(adds[0]['mode'], 'donor')

    def test_fill_plan_leaves_no_record_models_out_unless_unseen(self):
        default = {int(a['model'], 16) for a in garage.fill_plan(self.b, models=['%08x' % JUGULAR, '%08x' % BALLER])['add']}
        self.assertEqual(default, {BALLER})
        wide = garage.fill_plan(self.b, models=['%08x' % JUGULAR], unseen=True)
        self.assertEqual([int(a['model'], 16) for a in wide['add']], [JUGULAR])

    def test_read_flags_exactly_the_models_without_a_record(self):
        cat = {int(c['model'], 16): c for c in garage.read(self.b)['catalogue']}
        flagged = {garage.MODELS[mh]['label'] for mh, c in cat.items() if c['noRecord'] and c['tag'] == 'garage_seen'}
        self.assertEqual(flagged, set())
        built = {garage.MODELS[mh]['label'] for mh, c in cat.items() if c['gameBuild'] and c['tag'] == 'garage_seen'}
        self.assertEqual(built, GAME_BUILD_SEEN)
        self.assertFalse(cat[JUGULAR]['noRecord'])
        self.assertEqual(cat[JUGULAR]['donor']['source'], 'gamedata')
        self.assertFalse(cat[BALLER]['noRecord'])
        for mh, c in cat.items():                     # noRecord is exactly what record 'auto' resolves to
            self.assertEqual(c['noRecord'], garage._record_mode({'model': mh, 'edition': False, 'record': 'auto'}) == 'none')


class EditionGate(unittest.TestCase):
    """edition_not_delivered: the GTA+ Elegy needs experimental: true; the other two edition cars are unchanged."""
    def setUp(self):
        self.b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])

    def test_elegy_refused_both_ways_without_experimental(self):
        for rec in ('none', 'donor', 'auto'):
            with self.assertRaises(fl.FeatureError) as e:
                plan(self.b, {'add': [{'model': '%08x' % ELEGY, 'edition': True, 'record': rec}]})
            self.assertEqual(str(e.exception), 'edition_not_delivered', rec)

    def test_elegy_with_experimental_plans_spot_0_of_the_gtaplus_garage(self):
        gives, adds = plan(self.b, {'add': [{'model': '%08x' % ELEGY, 'edition': True, 'record': 'donor'}], 'experimental': True})
        self.assertEqual(adds[0]['kind'], 'edition')
        self.assertIn(GPLUS, gives)                  # delivered with its garage, as before

    def test_copy_keeps_experimental_edition_opt_in(self):
        elegy = {'model': '%08x' % ELEGY, 'edition': True, 'record': 'donor'}
        baller = {'model': '%08x' % BALLER}
        copied = copyedits._garage(self.b, {'add': [elegy, baller], 'experimental': True}, [])
        self.assertTrue(copied.get('experimental'))
        self.assertEqual(len(plan(self.b, copied)[1]), 2)

    def test_copy_does_not_enable_experiments_for_ordinary_adds(self):
        baller = {'model': '%08x' % BALLER}
        copied = copyedits._garage(self.b, {'add': [baller], 'experimental': True}, [])
        self.assertNotIn('experimental', copied)
        self.assertEqual(len(plan(self.b, copied)[1]), 1)

    def test_copy_does_not_grant_experimental_edition_opt_in(self):
        elegy = {'model': '%08x' % ELEGY, 'edition': True}
        copied = copyedits._garage(self.b, {'add': [elegy]}, [])
        self.assertNotIn('experimental', copied)

    def test_copy_keeps_experimental_for_scooterbrothers_and_armed_even_when_owned(self):
        buzzard, banshee = garage.J('buzzard'), garage.J('banshee')
        dst = tu._make_garage_save([{'model': 'buzzard', 'spot': 0, 'key': 0x1001}])
        call = {'model': '%08x' % buzzard, 'slotModel': '%08x' % banshee, 'armed': True, 'spot': '00000040:0'}
        copied = copyedits._garage(dst, {'add': [call], 'experimental': True}, [])
        self.assertTrue(copied.get('experimental'))
        self.assertEqual(len(copied.get('add') or []), 1)
        self.assertEqual(copied['add'][0]['slotModel'], '%08x' % banshee)
        self.assertTrue(copied['add'][0]['armed'])
        self.assertEqual(len(plan(dst, copied)[1]), 1)

    def test_copy_keeps_experimental_for_record_none_and_unseen_native_models(self):
        baller_none = {'model': '%08x' % BALLER, 'record': 'none'}
        copied_none = copyedits._garage(self.b, {'add': [baller_none], 'experimental': True}, [])
        self.assertTrue(copied_none.get('experimental'))
        self.assertEqual(len(plan(self.b, copied_none)[1]), 1)

        ambulance = {'model': '%08x' % garage.J('ambulance')}
        copied_unseen = copyedits._garage(self.b, {'add': [ambulance], 'experimental': True}, [])
        self.assertTrue(copied_unseen.get('experimental'))
        self.assertEqual(len(plan(self.b, copied_unseen)[1]), 1)

    def test_other_edition_cars_are_not_gated(self):
        for name in gd.EDITION_CARS:
            if garage.J(name) == ELEGY:
                continue
            _gives, adds = plan(self.b, {'add': [{'model': '%08x' % garage.J(name), 'edition': True}]})
            self.assertEqual(adds[0]['kind'], 'edition', name)

    def test_base_elegy_is_an_ordinary_car(self):
        # the base '90 Elegy (not the edition car) is a normal garage_seen add with its own record
        _gives, adds = plan(self.b, {'add': [{'model': '%08x' % ELEGY}]})
        self.assertEqual((adds[0]['kind'], adds[0]['mode']), ('garage', 'donor'))

    def test_read_marks_the_elegy_experimental(self):
        eds = {int(e['model'], 16): e for e in garage.read(self.b)['editionCars']}
        self.assertEqual({mh for mh, e in eds.items() if e['experimental']}, {ELEGY})


@unittest.skipUnless(os.path.exists(A0) and os.path.exists(B7A), "the owner's game-only saves are not on this machine")
class Issue85OnGameSaves(unittest.TestCase):
    """Issue #85 on the owner's game-written saves: refusal, the experimental add, and the way out (remove by spot)."""
    def setUp(self):
        self.a0 = open(A0, 'rb').read()

    def test_refused_without_experimental_nothing_written(self):
        for rec in ('none', 'donor'):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.a0, {'add': [{'model': '%08x' % ELEGY, 'edition': True, 'record': rec}]})
            self.assertEqual(str(e.exception), 'edition_not_delivered')

    def test_experimental_add_takes_the_spot_and_remove_by_spot_frees_it(self):
        out, _ = garage.apply(self.a0, {'add': [{'model': '%08x' % ELEGY, 'edition': True, 'record': 'donor'}],
                                        'experimental': True})
        r = garage.read(out)
        spot = '%08x:0' % GPLUS
        car = [v for v in r['vehicles'] if v['where'] == 'exclusive' and v['model'] == '%08x' % ELEGY]
        self.assertEqual(len(car), 1)
        self.assertEqual(car[0]['spotId'], spot)     # the map blip's spot, and the spot that reads taken (issue #85)
        self.assertFalse(next(x for x in r['spots'] if x['id'] == spot)['free'])
        back, log = garage.apply(out, {'remove': [spot]})
        self.assertEqual([x['step'] for x in log], ['remove'])
        r2 = garage.read(back)
        self.assertTrue(next(x for x in r2['spots'] if x['id'] == spot)['free'])
        self.assertFalse([v for v in r2['vehicles'] if v['where'] == 'exclusive' and v['model'] == '%08x' % ELEGY])

    def test_a_save_that_has_the_elegy_is_a_no_op_without_the_flag(self):
        b7 = open(B7A, 'rb').read()
        out, _ = garage.apply(b7, {'add': [{'model': '%08x' % ELEGY, 'edition': True}]})
        self.assertEqual(out, b7)


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class JugularOnRealSave(unittest.TestCase):
    def setUp(self):
        self.b = open(REAL, 'rb').read()

    def test_refused_then_added_with_experimental_then_a_no_op_again(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'add': [{'model': '%08x' % JUGULAR}]})
        self.assertEqual(str(e.exception), 'experimental_only')
        out, _ = garage.apply(self.b, {'add': [{'model': '%08x' % JUGULAR}], 'experimental': True})
        new = [v for v in vehicles(out) if v['model'] == '%08x' % JUGULAR]
        self.assertEqual(len(new), 1)
        self.assertTrue(new[0]['record'])                       # the game's configuration 0 (GAME VARIANTS)
        again, _ = garage.apply(out, {'add': [{'model': '%08x' % JUGULAR}]})   # owned already: no flag needed to change nothing
        self.assertEqual(again, out)

    def test_replace_with_a_jugular_is_refused_without_experimental(self):
        target = next(v for v in vehicles(self.b) if v['where'] == 'garage' and v['key'])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'replace': [{'key': target['key'], 'model': '%08x' % JUGULAR}]})
        self.assertEqual(str(e.exception), 'experimental_only')


@unittest.skipUnless(all(os.path.exists(SAVES + n) for n in GAME_ONLY), "the owner's game-only saves are not on this machine")
class GameWrittenEvidence(unittest.TestCase):
    """What the module notes claim from the owner's 15 game-only saves (no editor ever touched them)."""
    @classmethod
    def setUpClass(cls):
        cls.views = {}
        for n in GAME_ONLY:
            s = fl.Save(open(SAVES + n, 'rb').read())
            cls.views[n] = (s, garage._view(s.text(money.SEC_INV)))

    def test_every_non_edition_car_has_a_record_and_no_registration_row(self):
        for n, (_s, v) in self.views.items():
            for r in v['vehicles']:
                reg = any(k['slot'] == garage.S_REGISTRATION for k in v['kids'].get(r['guid'], []))
                if v['by_guid'].get(r['parent_guid']) is v['exclusive']:
                    self.assertTrue(reg, n)                                  # edition cars: registration, always
                else:
                    self.assertNotEqual(r['cols'][garage.V_KEY] & M32, 0, n)  # every other car: a record
                    self.assertFalse(reg, n)                                 # ... and never a registration row

    def test_the_elegy_waits_without_its_garage_or_is_delivered_with_it_and_its_task(self):
        slot = garage.EDITIONS[ELEGY]['slot']
        for n, (s, v) in self.views.items():
            el = [r for r in v['vehicles'] if r['slot'] == slot and v['by_guid'].get(r['parent_guid']) is v['exclusive']]
            if not el:
                continue
            c = el[0]['cols']
            task = any(b'0x8c9379f4' in t for t in s.secs)
            if c[garage.V_KEY]:
                self.assertIn(GPLUS, v['owned'], n)
                self.assertTrue(task, n)                                     # delivered: the delivery task is done
                self.assertNotEqual(c[garage.V_PROP] & M32, GPLUS, n)        # and never seen parked in the GTA+ garage
            else:
                self.assertNotIn(GPLUS, v['owned'], n)                       # waiting: the garage not owned yet
                self.assertFalse(task, n)
                self.assertEqual((c[garage.V_PROP] & M32, c[garage.V_PARK] & M32), (GPLUS, garage.SPOT[0]), n)

    def test_the_elegy_record_names_a_model_outside_the_catalogue(self):
        self.assertNotIn(garage.EDITIONS[ELEGY]['donor']['model'], garage.MODELS)
        for mh, e in garage.EDITIONS.items():
            if mh != ELEGY:
                self.assertEqual(e['donor']['model'], mh)


if __name__ == '__main__':
    unittest.main()
