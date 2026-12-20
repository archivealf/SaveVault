"""The game's police liveries (by department), light pattern sets and siren sound part of a police car (engine/garage.py
LIGHTS AND SIREN, 1.54.0, experimental; data in engine/garagepolicekit.py from tools/gen_policekit.py)."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401
import test_garage_upgrades as tu
import featurelib as fl
import garage
import garagemods as gmods
import garagepolice as gp
import garagepolicekit as gpk
import garagepolicevariants as gpv
import money

ROOT = pathlib.Path(__file__).resolve().parent.parent
J = money.joaat
BUFFALO6 = J('buffalo6')
VBPD, LHP, VCPD = 0x05945925, 0x99b774ca, 0x888559ca      # '19 Buffalo liveries: Vice Beach, Highway Patrol, Vice City
LIGHTS_VB, LIGHTS_LHP = 0x5603ac09, 0x870403ea             # light sets: red and blue (Vice Beach ...), blue (Highway Patrol)
SOUND = 0xe98f6ca0
POLICE_WORDS = (0x11111111, 0xb7ec0dd7, VBPD, 0x22222222, LIGHTS_VB) + gp.POLICE_MARKERS
# a real save holding Save Garage's PS5-tested police Tempesta and '19 Buffalo (the 1.45.0 test build); not in the repo
REAL = pathlib.Path('/home/helm/projects/gta-6-save/research_scratch/ps5test-145/build/SARC0000')


def words_of(b, idx=0):
    return garage.record_words(garage._record_raw(fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS][idx]))


class Data(unittest.TestCase):
    def test_kit_tables(self):
        depts = set(gpk.DEPARTMENTS)
        self.assertEqual(gpk.DEPARTMENTS['lhp'], 'Leonida Highway Patrol')
        self.assertIn(gp.POLICE_MARKERS[1], gpk.SIREN_SOUNDS)      # the "police marker" e98f6ca0 is the siren sound part
        bad = set(garage.TRACKER_WORDS) | set(garage.TRACKER_ITEMS)
        for mh, k in gpk.MODELS.items():
            self.assertIn(mh, gp.POLICE_MODEL_HASHES | {J('ambulance')})
            for w in k['sound']:
                self.assertIn(w, gpk.SIREN_SOUNDS)
            for w, ds in k['liveries']:
                self.assertTrue(set(ds) <= depts, (hex(mh), ds))
                self.assertNotIn(w, bad)
            for w, col, n, ds in k['lights']:
                self.assertIn(col, ('red_blue', 'blue', 'amber'))
                self.assertGreater(n, 0)
                self.assertTrue(set(ds) <= depts)
                self.assertNotIn(w, bad)
        # the department liveries are the mod editor's livery options of the model too (one word in the livery slot)
        for mh, k in gpk.MODELS.items():
            e = (gmods.MODS.get(mh) or {}).get('livery')
            for w, ds in k['liveries']:
                if ds:
                    self.assertIn(w, set(gmods.words(e[0])), (hex(mh), hex(w)))
        b6 = gpk.MODELS[BUFFALO6]
        self.assertEqual(dict(b6['liveries'])[LHP], ('lhp',))
        self.assertEqual([x[1] for x in b6['lights'] if x[0] == LIGHTS_LHP], ['blue'])
        self.assertEqual(b6['sound'], (SOUND,))

    def test_saved_looks_read_as_the_game_names_them(self):
        looks = {x['id']: x for x in garage.police_looks()}
        self.assertEqual(looks['%08x' % BUFFALO6]['kit'], {'livery': '%08x' % VBPD, 'lights': '%08x' % LIGHTS_VB, 'sound': '%08x' % SOUND})
        slick = next(v for v in gpv.VARIANTS if v['model_name'] == 'tempesta' and v['config'] == 22)
        self.assertIsNone(looks['%08x' % slick['key']]['kit']['sound'])        # the Tempesta slicktop lists no siren sound


class Edits(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': POLICE_WORDS},
            {'model': 'buffalo6', 'spot': 1, 'key': 0x1002, 'words': (0x33333333, LIGHTS_VB, VBPD)},
        ])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_read(self):
        r = garage.read(self.b)
        kit = r['sirens']['kits']['%08x' % BUFFALO6]
        self.assertIn({'hash': '%08x' % LHP, 'departments': ['lhp']}, kit['liveries'])
        self.assertEqual(r['sirens']['departments']['vbpd'], 'Vice Beach Police')
        c = self.car(self.b, '00001001')
        self.assertEqual((c['siren']['livery'], c['siren']['lights'], c['siren']['sound']), ('%08x' % VBPD, '%08x' % LIGHTS_VB, '%08x' % SOUND))
        c2 = self.car(self.b, '00001002')                   # no markers and no bar, but the department's livery and lights
        self.assertTrue(c2['sirenEdit'])
        self.assertIsNone(c2['siren']['sound'])

    def test_livery_lights_in_place_and_idempotent(self):
        want = {'key': '00001001', 'livery': '%08x' % LHP, 'lights': '%08x' % LIGHTS_LHP}
        out, log = garage.apply(self.b, {'experimental': True, 'sirens': [want]})
        self.assertEqual(tuple(words_of(out)), (0x11111111, 0xb7ec0dd7, LHP, 0x22222222, LIGHTS_LHP) + gp.POLICE_MARKERS)
        self.assertIn('Leonida Highway Patrol', log[0]['label'])
        self.assertTrue(log[0]['experimental'])
        self.assertEqual(words_of(out, 1), words_of(self.b, 1))          # the other car as it was
        self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(self.b).text(money.SEC_INV))
        self.assertEqual(garage.apply(out, {'experimental': True, 'sirens': [want]}), (out, []))
        c = self.car(out, '00001001')
        self.assertEqual((c['siren']['livery'], c['siren']['lights']), ('%08x' % LHP, '%08x' % LIGHTS_LHP))
        self.assertIsNone(c['trackerKind'])

    def test_siren_sound_part(self):
        out, log = garage.apply(self.b, {'experimental': True, 'sirens': [{'key': '00001002', 'sound': True}]})
        self.assertEqual(tuple(words_of(out, 1)), (0x33333333, LIGHTS_VB, VBPD, SOUND))
        self.assertIn('siren sound part', log[0]['label'])
        self.assertEqual(garage.apply(out, {'experimental': True, 'sirens': [{'key': '00001002', 'sound': True}]}), (out, []))
        self.assertEqual(garage.apply(self.b, {'experimental': True, 'sirens': [{'key': '00001001', 'sound': True}]}), (self.b, []))

    def test_refusals(self):
        other = next(w for w, _ in gpk.MODELS[J('stanierg2')]['liveries'] if w not in dict(gpk.MODELS[BUFFALO6]['liveries']))
        for choice, code in (
            ({'sirens': [{'key': '00001001', 'livery': '%08x' % LHP}]}, 'experimental_only'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'livery': '12345678'}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'lights': '%08x' % VBPD}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'sound': False}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'paint': '%08x' % LHP}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'livery': '%08x' % other}]}, 'police_kit_none'),
        ):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)

    def test_on_an_added_police_car(self):
        base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])
        s = fl.Save(base)
        v = garage._view(s.text(money.SEC_INV))
        ctx = garage._context(s, v)
        req = garage._choice({'add': [{'model': '%08x' % BUFFALO6, 'police': True,
                                       'siren': {'livery': '%08x' % LHP, 'lights': '%08x' % LIGHTS_LHP}}], 'experimental': True})
        gives, adds = garage._plan(req, v, ctx)
        _rows, recs, _objects = garage._build(v, ctx, gives, adds)
        (key, d, _plate, _number), = recs
        words = garage.record_words(garage._record_raw_bytes(d, key=key)[0])
        look = gp.police_parts(BUFFALO6)
        self.assertEqual(len(words), len(look) - 1)              # the look less its tracker word, nothing more
        self.assertEqual(words.index(LHP), [w for w in look if w != 0x3a402c7e].index(VBPD))   # in the old livery's place
        self.assertIn(LIGHTS_LHP, words)
        self.assertNotIn(VBPD, words)
        self.assertNotIn(LIGHTS_VB, words)


@unittest.skipUnless(REAL.exists(), 'the 1.45.0 PS5 test save is on the development machine only')
class RealSave(unittest.TestCase):
    def test_round_trip(self):
        b = REAL.read_bytes()
        r = garage.read(b)
        car = next(v for v in r['vehicles'] if v.get('sirenEdit') and v['model'] == '%08x' % BUFFALO6)
        self.assertEqual(car['siren']['livery'], '%08x' % VBPD)
        out, log = garage.apply(b, {'experimental': True, 'sirens': [{'key': car['key'], 'livery': '%08x' % LHP,
                                                                       'lights': '%08x' % LIGHTS_LHP}]})
        self.assertEqual(len(log), 1)
        c2 = next(v for v in garage.read(out)['vehicles'] if v['key'] == car['key'])
        self.assertEqual((c2['siren']['livery'], c2['siren']['lights']), ('%08x' % LHP, '%08x' % LIGHTS_LHP))
        recs1 = fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        recs2 = fl.payload(fl.Save(out).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        changed = [i for i, (x, y) in enumerate(zip(recs1, recs2)) if x != y]
        self.assertEqual(len(changed), 1)
        w1, w2 = (garage.record_words(garage._record_raw(rr[changed[0]])) for rr in (recs1, recs2))
        self.assertEqual(len(w1), len(w2))
        self.assertEqual(sorted(set(w1) - set(w2)), sorted([VBPD, LIGHTS_VB]))
        self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV))


class ThePage(unittest.TestCase):
    def test_controls(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ('data-ga-siren-bar', 'Lights and siren ${riskTag', "'Blue only'", 'Siren sound part', 'gaSirenKit(',
                  'd.gaSirenLivery', 'd.geSirenLights', 'police_kit_none'):
            self.assertIn(s, app)


if __name__ == '__main__':
    unittest.main()
