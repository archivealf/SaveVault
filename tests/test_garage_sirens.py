"""The roof light bar of police cars and the character a car is registered to (engine/garage.py LIGHTS AND SIREN and
OWNERS, pull request #132 by NexusRisen, both experimental), and the page's controls for them."""
import pathlib
import struct
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401
import test_garage_upgrades as tu
import copyedits
import featurelib as fl
import garage
import garagepolice as gp
import money

ROOT = pathlib.Path(__file__).resolve().parent.parent
J = money.joaat
BAR_01 = 0x5d95d924
BAR_02 = 0xb7ec0dd7
BAR_03 = 0xe858eeb0
POLICE_WORDS = (0x11111111, BAR_02, 0x22222222) + gp.POLICE_MARKERS


class SirenCatalog(unittest.TestCase):
    def test_roof_bars_are_the_games_and_no_tracker(self):
        self.assertEqual(len(gp.ROOF_BARS), 5)
        import garagepolicevariants as gpv
        used = {n for v in gpv.VARIANTS for n in v['roof_bar']}
        for h, name in gp.ROOF_BARS:
            self.assertEqual(h, J(name), name)
            self.assertIn(name, used)                       # every bar is one a game configuration uses
            self.assertNotIn(h, garage.TRACKER_WORDS)
            self.assertNotIn(h, garage.TRACKER_ITEMS)
            self.assertNotIn(h, gp.POLICE_MARKERS)


class SirenEdits(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': POLICE_WORDS},
            {'model': 'chavosxs', 'spot': 1, 'key': 0x1002, 'words': (0x33333333, 0x44444444)},
            {'model': 'buffalo6', 'spot': 2, 'key': 0x1003, 'words': (0x55555555, 0x66666666)},
        ])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_read_offers_police_cars_only(self):
        r = garage.read(self.b)
        self.assertEqual([o['name'] for o in r['sirens']['options']], [n for _h, n in gp.ROOF_BARS])
        self.assertTrue(r['sirens']['experimental'])
        pol = self.car(self.b, '00001001')
        self.assertTrue(pol['sirenEdit'])
        self.assertEqual(pol['siren'], {'bar': '%08x' % BAR_02, 'barName': 'cmn_siren_roofbar1_02', 'livery': None,
                                        'lights': None, 'sound': '%08x' % gp.POLICE_MARKERS[1]})
        for key in ('00001002', '00001003'):                # a civilian model, and a police model's civilian build
            c = self.car(self.b, key)
            self.assertFalse(c['sirenEdit'])
            self.assertEqual(c['sirenWhy'], 'not_police')
            self.assertIsNone(c['siren'])

    def test_swap_remove_and_idempotent(self):
        out1, log1 = garage.apply(self.b, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]})
        self.assertEqual([x['step'] for x in log1], ['sirens'])
        self.assertTrue(log1[0]['experimental'])
        words = garage.record_words(garage._record_raw(fl.payload(fl.Save(out1).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS][0]))
        self.assertEqual(tuple(words), (0x11111111, BAR_01, 0x22222222) + gp.POLICE_MARKERS)   # in the old bar's place
        self.assertEqual(garage.apply(out1, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}), (out1, []))
        out2, _ = garage.apply(out1, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': None}]})
        c2 = self.car(out2, '00001001')
        self.assertIsNone(c2['siren']['bar'])
        self.assertTrue(c2['sirenEdit'])                    # still a patrol car's record (its markers)
        out3, _ = garage.apply(out2, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_03}]})
        self.assertEqual(self.car(out3, '00001001')['siren']['bar'], '%08x' % BAR_03)
        self.assertIsNone(self.car(out3, '00001001')['trackerKind'])

    def test_refusals(self):
        for choice, code in (
            ({'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}, 'experimental_only'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': '12345678'}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001'}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': None, 'markers': False}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '0000beef', 'bar': None}]}, 'stale_item'),
            ({'experimental': True, 'sirens': [{'key': '00001002', 'bar': '%08x' % BAR_01}]}, 'read_only'),
            ({'experimental': True, 'sirens': [{'key': '00001003', 'bar': '%08x' % BAR_01}]}, 'read_only'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': None}, {'key': '00001001', 'bar': None}]}, 'bad_request'),
        ):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)
        self.assertEqual(copyedits.count({'garage': {'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}}), 1)

    def test_on_an_added_police_car(self):
        base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])
        s = fl.Save(base)
        v = garage._view(s.text(money.SEC_INV))
        ctx = garage._context(s, v)
        req = garage._choice({'add': [{'model': '%08x' % J('buffalo6'), 'police': True, 'siren': {'bar': '%08x' % BAR_01}}],
                              'experimental': True})
        gives, adds = garage._plan(req, v, ctx)
        _rows, recs, _objects = garage._build(v, ctx, gives, adds)
        (key, d, _plate, _number), = recs
        raw, _crc = garage._record_raw_bytes(d, key=key)
        words = garage.record_words(raw)
        self.assertIn(BAR_01, words)
        self.assertNotIn(BAR_02, words)
        self.assertFalse(set(words) & set(garage.TRACKER_WORDS))
        for add, exp, code in (({'model': '%08x' % J('buffalo6'), 'police': True, 'siren': {'bar': None}}, False, 'experimental_only'),
                               ({'model': '%08x' % J('chavosxs'), 'siren': {'bar': None}}, True, 'bad_request'),
                               ({'model': '%08x' % J('lowline'), 'police': True, 'parts': ['11111111']}, True, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                garage._choice({'add': [add], 'experimental': exp})
            self.assertEqual(str(e.exception), code, add)


class Owners(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([{'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': POLICE_WORDS}])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_in_place_and_idempotent(self):
        c = self.car(self.b, '00001001')
        self.assertIsNone(c['owner'])
        self.assertTrue(c['ownerEdit'])
        out1, log1 = garage.apply(self.b, {'experimental': True, 'owners': [{'key': '00001001', 'owner': 'jason'}]})
        self.assertEqual(self.car(out1, '00001001')['owner'], 'jason')
        self.assertEqual(log1[0]['step'], 'owner')
        self.assertEqual(garage.apply(out1, {'experimental': True, 'owners': [{'key': '00001001', 'owner': 'jason'}]}), (out1, []))
        out2, _ = garage.apply(out1, {'experimental': True, 'owners': [{'key': '00001001', 'owner': 'lucia'}]})
        self.assertEqual(self.car(out2, '00001001')['owner'], 'lucia')
        out3, _ = garage.apply(out2, {'experimental': True, 'owners': [{'key': '00001001', 'owner': None}]})
        self.assertIsNone(self.car(out3, '00001001')['owner'])
        self.assertEqual(fl.Save(out3).text(money.SEC_INV), fl.Save(self.b).text(money.SEC_INV))   # as it was
        self.assertEqual(copyedits.count({'garage': {'owners': [{'key': '00001001', 'owner': 'jason'}]}}), 1)

    def test_refusals(self):
        for choice, code in (({'owners': [{'key': '00001001', 'owner': 'jason'}]}, 'experimental_only'),
                             ({'experimental': True, 'owners': [{'key': '00001001', 'owner': 'franklin'}]}, 'bad_request'),
                             ({'experimental': True, 'owners': [{'key': '00001001', 'owner': 'jason', 'x': 1}]}, 'bad_request'),
                             ({'experimental': True, 'owners': [{'key': '0000beef', 'owner': 'jason'}]}, 'stale_item'),
                             ({'add': [{'model': '%08x' % J('chavosxs'), 'owner': 'lucia'}]}, 'experimental_only')):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)

    def test_never_over_a_value_the_game_doesnt_write(self):
        s = fl.Save(self.b)
        t = s.text(money.SEC_INV)
        v = garage._view(t)
        r = v['vehicles'][0]
        k = b'"%s":' % garage.K_VEH.encode()
        vs = t.index(k, money._main(t, 0)) + len(k)
        cols = {kk: a for kk, a, _z in fl.members(t, vs)}
        t = fl.typed_set(t, cols[garage.V_OWNER], r['pos'], b'0', b'-1')
        s.set_text(money.SEC_INV, t)
        b = s.build()
        self.assertFalse(self.car(b, '00001001')['ownerEdit'])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'experimental': True, 'owners': [{'key': '00001001', 'owner': 'jason'}]})
        self.assertEqual(str(e.exception), 'read_only')

    def test_on_an_add(self):
        s = fl.Save(self.b)
        v = garage._view(s.text(money.SEC_INV))
        ctx = garage._context(s, v)
        for owner, want in (('lucia', garage.OWNER_LUCIA), (None, 0)):
            add = dict({'model': '%08x' % J('chavosxs')}, **({'owner': owner} if owner else {}))
            req = garage._choice({'add': [add], 'experimental': True})
            gives, adds = garage._plan(req, v, ctx)
            rows, _recs, _objects = garage._build(v, ctx, gives, adds)
            (row,) = [r for r in rows if r['list'] == 2]
            self.assertEqual(row[garage.V_OWNER] & garage.M32, want)
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'add': [{'model': '%08x' % J('chavosxs'), 'edition': True, 'owner': 'jason'}], 'experimental': True})
        self.assertEqual(str(e.exception), 'bad_request')


class ThePage(unittest.TestCase):
    def test_controls_and_viewer(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        v3 = (ROOT / 'ui' / 'viewer3d.js').read_text(encoding='utf-8')
        for s in ('function gaSirenCtl(', 'function gaOwnerCtl(', 'function gpTargetBar(', 'data-ga-siren-bar',
                  'data-ga-owner=', 'data-ga-pick-owner=', 'data-gp-sel="target-garage"', 'data-gp-sel="target-owner"',
                  'data-act="ga-pol-add-config"', "gpSirenOpts(vw, 'gp', GP.busy)", "gpSirenOpts(vw, 'ge', GE.busy)",
                  "data-${pre}-sel=", 'Flashing lights: the light bar flashes while it is on.', 'lights: false, cfg: {}'):
            self.assertIn(s, app)
        # left out of 1.52.0: arbitrary configuration part lists, the police markers toggle, turning Experimental on
        # from a button, the fast strobe patterns
        for s in ('ge-inject-cfg', 'data-ga-siren-markers', 'data-act="ga-exp-on"', "parts: [...parts]", 'S.ga.exp = true'):
            self.assertNotIn(s, app)
        for s in ('setSirenPattern(', 'setSirenAudio('):
            self.assertIn(s, v3)
        for s in ("'strobe'", "'wigwag'"):
            self.assertNotIn(s, v3)
        self.assertNotIn('—', v3)


if __name__ == '__main__':
    unittest.main()
