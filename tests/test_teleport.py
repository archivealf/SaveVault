"""teleport.py: where the player loads in. Both copies of the position (PlayerPed and ScriptInitialSpawn) are set to
one spot, each number replaced in place as '%.6f'; a save already there is left alone; a zeroed PlayerPed and a
character that isn't LastPlayerCharacter are refused. A marker on the map takes its height from the ground grid
(ui/map/ground.bin.gz, 8 m): the walkable surface at street level + 1.5 m, or the lowest or the highest when asked for;
water and places with no walkable surface are refused. A custom position is checked against the same grid and lifted
1.5 m."""
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import money
import savedit
import teleport
import teleportdata
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

LUCIA, JASON = fl.joaat('player_lucia'), fl.joaat('player_jason')


def signed(h):
    return h - (1 << 32) if h >= 1 << 31 else h


def make(pos=(-3170.608154, -6655.684082, 3.280289), last=(-3170.608154, -6655.684082, 3.280289), model=LUCIA,
         last_char=None):
    """A save with PlayerPed and ScriptInitialSpawn written the way the game writes them (compact, '%.6f')."""
    p = '{"$x":%.6f,"$y":%.6f,"$z":%.6f}'
    ped = ('{"$0x7a47cb05":{"$0xe528fe31":{"$0x4e97df33":%d,"$0x0c928991":%s,"$0x2b1468f0":true,"$0x0834e1d0":155.306183,'
           '"$0x4802abf7":100.000000,"$0x1ab99a0d":772601983,"$0x1b02caf4":[]}}}' % (model, p % pos)).encode()
    spawn = ('{"$0x24d043f2":{"$0xec2a7ce9":{"$0x45a134ec":{"$0xdee94c27":{"$0x2118c848":%s,"$0x72f469e2":%d,'
             '"$0xf9c3b122":0,"$0x353ff1e9":0,"$0xebc4f380":0.000000,"$0x98775f68":1568021826,"$0x6bc7b5af":false,'
             '"$0x5e5ae6ce":1795510198},"$0x9e1e8a1b":[{"$0x5f0b1a1e":0,"$0x0d9b8d5c":0}]}}}}'
             % (p % last, signed(model if last_char is None else last_char))).encode()
    other = synth.code_section(0x765fb4e3, {'$0xc8893d05': 9})
    persist = synth.code_section(0x5399d3f4, {})           # world.apply looks for it, as every save has it
    return synth.container([(0x765fb4e3, other), (0x5399d3f4, persist), (teleport.PED, ped), (teleport.SPAWN, spawn)])


def positions(b):
    ents, secs, _, _, _ = money._load(b)
    ped = json.loads(secs[money._sec(ents, teleport.PED)])['$0x7a47cb05']['$0xe528fe31']['$0x0c928991']
    sp = json.loads(secs[money._sec(ents, teleport.SPAWN)])['$0x24d043f2']['$0xec2a7ce9']['$0x45a134ec']['$0xdee94c27']['$0x2118c848']
    return tuple((d['$x'], d['$y'], d['$z']) for d in (ped, sp))


class Read(unittest.TestCase):
    def test_reads_both_copies_and_the_character(self):
        r = teleport.read(make(last=(-3171.0, -6656.0, 3.3)))
        self.assertIsNone(r['problem'])
        self.assertEqual(r['character'], 'lucia')
        self.assertEqual(r['position'], {'x': -3171.0, 'y': -6656.0, 'z': 3.3})       # where the spawn script puts the player
        self.assertAlmostEqual(r['apart'], math.dist((-3170.608154, -6655.684082, 3.280289), (-3171.0, -6656.0, 3.3)), 2)
        self.assertEqual(r['area'], 'Leonida Keys')
        self.assertEqual(len(r['spots']), len(teleportdata.SPOTS))
        self.assertIn('distance', r['nearest'])
        self.assertEqual(r['risk'], 'experimental')

    def test_jason(self):
        self.assertEqual(teleport.read(make(model=JASON))['character'], 'jason')

    def test_zeroed_ped_is_refused(self):
        b = make(pos=(0, 0, 0), model=0)
        self.assertEqual(teleport.read(b)['problem'], 'teleport_no_player')
        with self.assertRaises(fl.FeatureError) as e:
            teleport.apply(b, {'spot': teleportdata.SPOTS[0][0]})
        self.assertEqual(str(e.exception), 'teleport_no_player')

    def test_other_character_is_refused(self):
        b = make(model=LUCIA, last_char=JASON)
        self.assertEqual(teleport.read(b)['problem'], 'teleport_character')
        with self.assertRaises(fl.FeatureError) as e:
            teleport.apply(b, {'spot': teleportdata.SPOTS[0][0]})
        self.assertEqual(str(e.exception), 'teleport_character')
        self.assertEqual(teleport.read(make(model=12345))['problem'], 'teleport_character')


class Apply(unittest.TestCase):
    def test_spot_sets_both_copies_in_place(self):
        b = make()
        spot = teleportdata.SPOTS[3]
        out, log = teleport.apply(b, {'spot': spot[0]})
        want = (spot[5], spot[6], spot[7])
        self.assertEqual(positions(out), (want, want))
        self.assertEqual(log[0]['label'], 'Load-in position')
        # only the six numbers changed: put the old ones back and the sections are as they were
        ents, secs, _, _, _ = money._load(b)
        ents2, secs2, _, _, _ = money._load(out)
        for h in (teleport.PED, teleport.SPAWN):
            old, new = secs[money._sec(ents, h)], secs2[money._sec(ents2, h)]
            for tok in (b'%.6f' % v for v in want):
                self.assertIn(tok, new)
            self.assertEqual(old.replace(b'-3170.608154', b'X').replace(b'-6655.684082', b'Y').replace(b'3.280289', b'Z'),
                             new.replace(b'%.6f' % want[0], b'X', 1).replace(b'%.6f' % want[1], b'Y', 1).replace(b'%.6f' % want[2], b'Z', 1))
        self.assertEqual(secs[0], secs2[0])

    def test_second_run_changes_nothing(self):
        out, _ = teleport.apply(make(), {'spot': teleportdata.SPOTS[0][0]})
        again, log = teleport.apply(out, {'spot': teleportdata.SPOTS[0][0]})
        self.assertIs(again, out)
        self.assertEqual(log, [])

    def test_only_one_copy_there_is_still_written(self):
        s = teleportdata.SPOTS[0]
        b = make(pos=(s[5], s[6], s[7]))                # the ped is there, the spawn position isn't
        out, log = teleport.apply(b, {'spot': s[0]})
        self.assertEqual(len(log), 1)
        self.assertEqual(positions(out)[1], (s[5], s[6], s[7]))

    def test_custom_is_lifted_one_metre(self):
        out, log = teleport.apply(make(), {'custom': {'x': -1000, 'y': 250.5, 'z': 4.25}})
        self.assertEqual(positions(out), ((-1000.0, 250.5, 5.75),) * 2)
        self.assertIn('Custom position', log[0]['to'])

    def test_custom_limits(self):
        b, B = make(), teleport.bounds()
        self.assertEqual(B, {'x': (-9840.0, 2576.0), 'y': (-8184.0, 9712.0), 'z': (-100.0, 1000.0)})
        for bad in ({'x': B['x'][0] - 0.5, 'y': 0, 'z': 1}, {'x': B['x'][1] + 0.1, 'y': 0, 'z': 1}, {'x': -1000, 'y': B['y'][0] - 1, 'z': 1},
                    {'x': -1000, 'y': B['y'][1] + 0.5, 'z': 1}, {'x': -1000, 'y': 0, 'z': -101}, {'x': -1000, 'y': 0, 'z': 1001}):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, {'custom': bad})
            self.assertEqual(str(e.exception), 'out_of_range', bad)

    def test_custom_needs_walkable_ground_and_a_height_above_it(self):
        b = make()
        x, y = Grid.find(lambda s, d, u: s == teleport.WATER and u == 0)
        with self.assertRaises(fl.FeatureError) as e:
            teleport.apply(b, {'custom': {'x': x, 'y': y, 'z': 5}})
        self.assertEqual(str(e.exception), 'teleport_water')
        floor = teleport.ground(-1000.0, 250.5, 'lowest')['surface']
        with self.assertRaises(fl.FeatureError) as e:                    # more than 3 m under the lowest walkable surface
            teleport.apply(b, {'custom': {'x': -1000.0, 'y': 250.5, 'z': floor - teleport.BELOW_M - 0.1}})
        self.assertEqual(str(e.exception), 'teleport_below_ground')
        out, _ = teleport.apply(b, {'custom': {'x': -1000.0, 'y': 250.5, 'z': floor - teleport.BELOW_M}})   # the limit itself
        self.assertAlmostEqual(positions(out)[0][2], floor - teleport.BELOW_M + teleport.LIFT, 5)

    def test_bad_requests(self):
        b = make()
        for bad in (None, 'spot', {}, {'spot': 'nowhere'}, {'spot': 3}, {'spot': teleportdata.SPOTS[0][0], 'custom': {}},
                    {'custom': {'x': 1, 'y': 2}}, {'custom': {'x': 1, 'y': 2, 'z': '3'}}, {'custom': {'x': True, 'y': 2, 'z': 3}},
                    {'custom': {'x': float('nan'), 'y': 2, 'z': 3}}, {'custom': {'x': 1, 'y': 2, 'z': 3, 'h': 0}},
                    {'marker': None}, {'marker': {'x': 1}}, {'marker': {'x': 1, 'y': 2, 'z': 3}}, {'marker': {'x': '1', 'y': 2}},
                    {'marker': {'x': -1000, 'y': 0, 'level': 1}}, {'pin': {'x': -1000, 'y': 0}}):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)

    @unittest.skipUnless(savedit.TELEPORT, 'Teleport is off (savedit.TELEPORT)')
    def test_through_savedit_world(self):
        spot = teleportdata.SPOTS[-1]
        out, log = savedit.apply(make(), {'world': {'teleport': {'spot': spot[0]}}})
        self.assertEqual(positions(out)[0], (spot[5], spot[6], spot[7]))
        self.assertTrue(any(x['label'] == 'Load-in position' for x in log))
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(make(pos=(0, 0, 0), model=0), {'world': {'teleport': {'spot': spot[0]}}})
        self.assertEqual(str(e.exception), 'teleport_no_player')


class Data(unittest.TestCase):
    def test_spots(self):
        ids = [s[0] for s in teleportdata.SPOTS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreater(sum(1 for s in teleportdata.SPOTS if s[4] == 'save'), 20)
        self.assertGreater(sum(1 for s in teleportdata.SPOTS if s[4] == 'ground'), 60)
        names = set()
        for sid, area, what, n, kind, x, y, z in teleportdata.SPOTS:
            self.assertIn(kind, ('save', 'ground'))
            self.assertEqual(area, teleportdata.area_of(x, y))
            B = teleport.bounds()
            self.assertTrue(B['x'][0] < x < B['x'][1] and B['y'][0] < y < B['y'][1] and 0 < z < 200, sid)
            if kind == 'ground':
                self.assertTrue(what and 1.5 <= z <= 31, sid)
            label = (area, teleport.label((sid, area, what, n, kind)))
            self.assertNotIn(label, names)                # every name in an area is different
            names.add(label)

    def test_labels(self):
        self.assertEqual(teleport.label(('a', 'Vice City', 'Hidden Charges', 0, 'save')), 'Save spot: Hidden Charges')
        self.assertEqual(teleport.label(('a', 'Vice City', '', 2, 'save')), 'Save spot 2')
        self.assertEqual(teleport.label(('a', 'Vice City', 'Bank', 3, 'ground')), 'Bank 3')

    def test_world_key(self):
        import app
        self.assertEqual('teleport' in app.WORLD_KEYS, savedit.TELEPORT)


class Grid(unittest.TestCase):
    """The ground grid (ui/map/ground.bin.gz, tools/gen_teleportmap.py) and ground() on it."""
    @staticmethod
    def find(test, step=1):
        """The middle of the first cell whose (street, down, up) codes pass test."""
        g = teleport.grid()
        for i in range(0, g['w'] * g['h'], step):
            if test(g['street'][i], g['down'][i], g['up'][i]):
                r, c = divmod(i, g['w'])
                return g['x_min'] + (c + 0.5) * g['cell'], g['y_max'] - (r + 0.5) * g['cell']
        raise AssertionError('no such cell')

    @staticmethod
    def codes(x, y):
        g = teleport.grid()
        i = int((g['y_max'] - y) // g['cell']) * g['w'] + int((x - g['x_min']) // g['cell'])
        return g['street'][i], g['down'][i], g['up'][i]

    def test_the_grid(self):
        g = teleport.grid()
        self.assertEqual((g['cell'], g['w'], g['h'], g['x_min'], g['y_max']), (8, 1552, 2237, -9840, 9712))
        self.assertEqual(len(g['street']), g['w'] * g['h'])
        land = sum(1 for v in g['street'] if v > teleport.WATER)
        self.assertGreater(land, 1000000)                 # about 78 square km of walkable ground ...
        self.assertGreater(sum(1 for v in g['street'] if v == teleport.WATER), 2000000)   # ... and more sea
        self.assertTrue(all(d == 0 for s, d in zip(g['street'], g['down']) if s <= teleport.WATER))
        self.assertLess(teleport.GRID_FILE.stat().st_size, 2000000)

    def test_street_level_plus_the_lift(self):
        x, y = self.find(lambda s, d, u: s > 1 and d == 0 and 100 <= u < teleport.ROAD_BIT)   # a roof 10 m up or more, no road
        s, d, u = self.codes(x, y)
        r = teleport.ground(x, y)
        street, high = round((s - 4000) / 10, 1), round((s + u - 4000) / 10, 1)
        self.assertEqual((r['x'], r['y'], r['level'], r['street'], r['low'], r['high'], r['surface'], r['z'], r['same']),
                         (x, y, 'street', street, None, high, street, round(street + 1.5, 2), False))
        self.assertIn(r['confidence'], ('ground', 'shore'))
        u2 = teleport.ground(x, y, 'upper')
        self.assertEqual((u2['surface'], u2['z'], u2['confidence'], u2['same']), (high, round(high + 1.5, 2), 'upper', False))
        lo = teleport.ground(x, y, 'lowest')               # nothing under street level: street level, said in 'same'
        self.assertEqual((lo['surface'], lo['same'], lo['confidence'] in ('ground', 'shore')), (street, True, True))
        self.assertEqual(teleport.LIFT, 1.5)

    def test_road_decks(self):
        """The owner's PS5 test (5 Dec 2026): the marker at x -1048, y -552 with Upper floor or roof loaded Jason under
        the bridge. That cell's upper surface is an elevated highway at 29.4 m over a car park at 1.7 m: 'deck'."""
        u = teleport.ground(-1048.0, -552.0, 'upper')
        self.assertEqual((u['surface'], u['z'], u['confidence'], u['deck'], u['street']), (29.4, 30.9, 'deck', True, 1.7))
        st = teleport.ground(-1048.0, -552.0)
        self.assertEqual((st['confidence'], st['deck'], st['z']), ('ground', True, 3.2))
        street = teleport.ground(-1107.0, 223.0)                # the street marker that loaded where asked
        self.assertEqual((street['confidence'], street['z']), ('ground', 3.3))
        out, log = teleport.apply(make(), {'marker': {'x': -1048.0, 'y': -552.0, 'level': 'upper'}})
        self.assertIn('road deck', log[0]['to'])
        g = teleport.grid()
        flagged = sum(1 for v in g['up'] if v & teleport.ROAD_BIT)
        self.assertTrue(40000 < flagged < 100000, flagged)
        self.assertFalse(any(v & teleport.ROAD_BIT for v, s in zip(g['up'][:300000], g['street'][:300000]) if v == teleport.ROAD_BIT))

    def test_a_lower_level_under_the_street(self):
        """A cell whose lowest surface is well under the ground around it (a canal path, an underpass): street level by
        default, the lowest only when asked for."""
        x, y = self.find(lambda s, d, u: s > 1 and d >= 30)
        s, d, u = self.codes(x, y)
        r, lo = teleport.ground(x, y), teleport.ground(x, y, 'lowest')
        self.assertEqual(r['surface'], round((s - 4000) / 10, 1))
        self.assertEqual((lo['surface'], lo['confidence'], lo['same']), (round((s - d - 4000) / 10, 1), 'lower', False))
        self.assertLess(lo['z'], r['z'] - 2.9)

    def test_water_and_piers(self):
        x, y = self.find(lambda s, d, u: s == teleport.WATER and u == 0)
        for level in teleport.LEVELS:
            with self.assertRaises(fl.FeatureError) as e:
                teleport.ground(x, y, level)
            self.assertEqual(str(e.exception), 'teleport_water')
        x, y = self.find(lambda s, d, u: s == teleport.WATER and u > 1)       # a pier, a deck or a bridge over water
        for level in ('street', 'lowest'):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.ground(x, y, level)
            self.assertEqual(str(e.exception), 'teleport_water')
        u = teleport.ground(x, y, 'upper')
        self.assertEqual((u['confidence'], u['street'], u['low']), ('upper', None, None))
        self.assertGreater(u['surface'], 1.5)

    def test_shore(self):
        """Walkable ground at most 1 m up within 16 m of a water cell is 'shore' (maybe the beach, maybe shallow water)."""
        g = teleport.grid()
        seen = {}
        for i in range(0, g['w'] * g['h'], 23):
            if 2 <= g['street'][i] <= 4010:
                r, c = divmod(i, g['w'])
                k = teleport.ground(g['x_min'] + (c + 0.5) * 8, g['y_max'] - (r + 0.5) * 8)['confidence']
                seen[k] = seen.get(k, 0) + 1
                self.assertEqual(k, 'shore' if teleport._near_water(g, c, r) else 'ground')
        self.assertGreater(seen.get('shore', 0), 1000)

    def test_refusals(self):
        x, y = self.find(lambda s, d, u: s == 0)
        with self.assertRaises(fl.FeatureError) as e:
            teleport.ground(x, y)
        self.assertEqual(str(e.exception), 'teleport_no_ground')
        B = teleport.bounds()
        for x, y, code in ((B['x'][0] - 0.1, 0.0, 'out_of_range'), (B['x'][1], 0.0, 'out_of_range'), (-1000.0, B['y'][0], 'out_of_range'),
                           (-1000.0, B['y'][1] + 0.1, 'out_of_range'), (float('nan'), 0.0, 'bad_request'), (True, 0.0, 'bad_request'),
                           ('1', 0.0, 'bad_request'), (float('inf'), 0.0, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.ground(x, y)
            self.assertEqual(str(e.exception), code, (x, y))
        for level in (True, 'roof', None):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.ground(-1000.0, 0.0, level)
            self.assertEqual(str(e.exception), 'bad_request')

    def test_real_places(self):
        """Against where the game itself loaded players in: 19 of 26 within 1 m, none more than 1.5 m above (a short
        drop), and only the upper floors under; the PS5-tested spot is water."""
        import statistics
        saves, water = [], []
        for sid, area, what, n, kind, x, y, z in teleportdata.SPOTS:
            try:
                g = teleport.ground(x, y)
            except fl.FeatureError as e:
                water.append((sid, str(e)))
                continue
            if kind == 'save':
                saves.append(z - g['z'])
        self.assertEqual(len(saves), 26)
        self.assertGreaterEqual(sum(abs(e) <= 1 for e in saves), 19)
        self.assertTrue(all(e > -1.5 for e in saves))
        self.assertLessEqual(sum(e > 0.1 for e in saves), 6)               # under the saved z: upper floors only
        self.assertTrue(-0.6 < statistics.median(saves) < 0)
        self.assertIn(('s-6237_5785', 'teleport_water'), water)     # "Save spot: Slam Dunk", which the owner's PS5 test asked for
        self.assertEqual(teleport.ground(-1000.0, 250.5)['confidence'], 'ground')     # Vice City

    def test_marker_writes_both_copies(self):
        r = teleport.ground(-1000.0, 250.5)
        out, log = teleport.apply(make(), {'marker': {'x': -1000.0, 'y': 250.5}})
        want = (-1000.0, 250.5, r['z'])
        self.assertEqual(positions(out), (want, want))
        self.assertIn('Map marker at street level', log[0]['to'])
        again, log2 = teleport.apply(out, {'marker': {'x': -1000.0, 'y': 250.5, 'level': 'street'}})   # a second run finds it there
        self.assertIs(again, out)
        self.assertEqual(log2, [])
        up, log3 = teleport.apply(make(), {'marker': {'x': -1000.0, 'y': 250.5, 'level': 'upper'}})
        self.assertEqual(positions(up)[0], (-1000.0, 250.5, r['high'] + teleport.LIFT))
        self.assertIn(teleport.MARKER_LABEL[teleport.ground(-1000.0, 250.5, 'upper')['confidence']], log3[0]['to'])

    def test_marker_refusals_write_nothing(self):
        b = make()
        wx, wy = self.find(lambda s, d, u: s == teleport.WATER and u == 0)
        for m, code in (({'x': wx, 'y': wy}, 'teleport_water'), ({'x': 3000.0, 'y': 0.0}, 'out_of_range'),
                        ({'x': 1.0}, 'bad_request'), ({'x': 1.0, 'y': 2.0, 'z': 3.0}, 'bad_request'), (None, 'bad_request'),
                        ({'x': -1000.0, 'y': 250.5, 'level': 'roof'}, 'bad_request'), ({'x': -1000.0, 'y': 250.5, 'upper': True}, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, {'marker': m})
            self.assertEqual(str(e.exception), code, m)
        with self.assertRaises(fl.FeatureError) as e:                                # no player: refused before writing
            teleport.apply(make(pos=(0, 0, 0), model=0), {'marker': {'x': -1000.0, 'y': 250.5}})
        self.assertEqual(str(e.exception), 'teleport_no_player')

    def test_marker_through_savedit(self):
        out, log = savedit.apply(make(), {'world': {'teleport': {'marker': {'x': -1000.0, 'y': 250.5}}}})
        self.assertEqual(positions(out)[1], (-1000.0, 250.5, teleport.ground(-1000.0, 250.5)['z']))
        self.assertTrue(any(x['label'] == 'Load-in position' for x in log))
        wx, wy = self.find(lambda s, d, u: s == teleport.WATER and u == 0)
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(make(), {'world': {'teleport': {'marker': {'x': wx, 'y': wy}}}})
        self.assertEqual(str(e.exception), 'teleport_water')

    def test_read(self):
        r = teleport.read(make())
        self.assertEqual(r['bounds'], teleport.bounds())
        self.assertEqual((r['lift'], r['belowM'], r['shoreZ'], r['cell']), (1.5, teleport.BELOW_M, teleport.SHORE_Z, 8))


class PageAgrees(unittest.TestCase):
    """The page works out a marker's height with ui/teleport-map.js groundAt(); it must give what ground() writes."""
    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_same_heights_as_the_engine(self):
        import random
        rnd = random.Random(150)
        B = teleport.bounds()
        pts = [(round(rnd.uniform(*B['x']), 1), round(rnd.uniform(*B['y']), 1), rnd.choice(teleport.LEVELS)) for _ in range(4000)]
        pts += [(s[5], s[6], 'street') for s in teleportdata.SPOTS] + [(B['x'][0] - 1, 0, 'street'), (-1000.0, 250.5, 'upper'),
                                                                     (-1048.0, -552.0, 'upper'), (-1048.0, -552.0, 'street')]
        pts += [(x + 0.1, y, lv) for x, y in (Grid.find(lambda s, d, u: s > 1 and d >= 30), Grid.find(lambda s, d, u: s == 1 and u > 1))
                for lv in teleport.LEVELS]
        root = pathlib.Path(__file__).resolve().parent.parent
        js = """
const fs = require('fs'), zlib = require('zlib');
(async () => {
  const m = await import(%s);
  const raw = zlib.gunzipSync(fs.readFileSync(%s));
  const G = m.parseGround(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length));
  const pts = JSON.parse(fs.readFileSync(0, 'utf8'));
  console.log(JSON.stringify(pts.map(([x, y, lv]) => { const r = m.groundAt(G, x, y, lv); return r.problem ? r.problem : [r.z, r.confidence, r.same, r.street, r.low, r.high, r.deck]; })));
})();""" % (json.dumps((root / 'ui' / 'teleport-map.js').as_uri()), json.dumps(str(root / 'ui' / 'map' / 'ground.bin.gz')))
        res = nodescript.run(['node', '-e', js], input=json.dumps(pts), capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr[-2000:])
        got = json.loads(res.stdout)
        for (x, y, lv), j in zip(pts, got):
            try:
                r = teleport.ground(float(x), float(y), lv)
                want = [r['z'], r['confidence'], r['same'], r['street'], r['low'], r['high'], r['deck']]
            except fl.FeatureError as e:
                want = str(e)
            self.assertEqual(j, want, (x, y, lv))


class MapFiles(unittest.TestCase):
    """ui/map/: small, made by tools/gen_teleportmap.py, nothing else in the folder."""
    def test_sizes_and_names(self):
        d = pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'map'
        files = sorted(f.name for f in d.iterdir())
        # 1.53.0: the places from GTAVIMap (tools/gen_places.py, test_map_153.py) sit beside the map's own files
        # 1.57.0: map3d.json, the 3D map's levels and interiors (tools/gen_map3d.py, test_map3d_157.py), and
        # minimap.bin.gz, the game's own pause-map shapes the Map and Night looks draw (tools/gen_minimap.py,
        # test_map5_157.py; about 1.9 MB, so the folder's budget grew from 5 to 6.5 MB)
        self.assertEqual(files, ['gamemap.bin.gz', 'ground.bin.gz', 'land.webp', 'leonida.json', 'map3d.json', 'minimap.bin.gz', 'places-vehicles.json', 'places.json', 'world.bin.gz'])
        self.assertLess(sum((d / f).stat().st_size for f in files), 6.5 * 1024 * 1024)
        meta = json.loads((d / 'leonida.json').read_text('utf-8'))
        for f, n in meta['files'].items():
            self.assertEqual((d / f).stat().st_size, n, f)
        self.assertEqual([a['name'] for a in meta['areas']], list(teleportdata.AREA_ORDER))
        self.assertEqual((meta['ground']['xMin'], meta['ground']['yMax']), (teleport.grid()['x_min'], teleport.grid()['y_max']))
        # 1.51.0: the map's picture covers the ground grid; the game's place names, with the five counties
        L, g = meta['land'], meta['ground']
        self.assertTrue(L['xMin'] <= g['xMin'] and L['xMax'] >= g['xMax'] and L['yMin'] <= g['yMin'] and L['yMax'] >= g['yMax'])
        kinds = {}
        for p in meta['places']:
            kinds.setdefault(p['kind'], []).append(p['name'])
            self.assertTrue(g['xMin'] <= p['x'] <= g['xMax'] and g['yMin'] <= p['y'] <= g['yMax'], p)
        self.assertEqual(sorted(kinds['county']), ['Kelly County', 'Leonard County', 'Lummox County', 'Mariana County', 'Vice-Dale County'])
        self.assertIn('Vice City', kinds['town'])
        self.assertEqual([r['kind'] for r in meta['roads']], [0, 1, 2, 3, 4, 5])

    def test_world_parses(self):
        """world.bin.gz (version 2) as the page reads it: every part used up, the buildings on the picture's grid."""
        import gzip, struct
        d = pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'map'
        b = gzip.decompress((d / 'world.bin.gz').read_bytes())
        meta = json.loads((d / 'leonida.json').read_text('utf-8'))
        self.assertEqual(b[:4], b'SGWD')
        self.assertEqual(struct.unpack_from('<H', b, 4)[0], 2)
        tw, th = struct.unpack_from('<HH', b, 6)
        o = 6 + 16 + 2 * tw * th

        def lines(o, dims):
            n = struct.unpack_from('<I', b, o + 8)[0]
            counts = struct.unpack_from('<%dH' % n, b, o + 12)
            return o + 12 + 2 * n + sum(counts) * 2 * dims
        o = lines(o, 2)
        layers = b[o]; o += 1
        self.assertEqual(layers, len(meta['roads']))
        for k in range(layers):
            o = lines(o + 1, 3)
        o = lines(o, 2)
        x_min, y_max, n = struct.unpack_from('<iiI', b, o)
        self.assertEqual((x_min, y_max, n), (meta['land']['xMin'], meta['land']['yMax'], meta['land']['buildings']))
        self.assertEqual(len(b), o + 12 + n * (2 + 2 + 1 + 1 + 1 + 2))

    def test_gamemap_parses(self):
        """gamemap.bin.gz (version 1, the Game map views) as teleport-gamemap.js reads it: the water bands, the land and its
        cover, then the building blocks at each height, every byte used, the shapes on the picture's grid."""
        import gzip, struct
        d = pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'map'
        b = gzip.decompress((d / 'gamemap.bin.gz').read_bytes())
        meta = json.loads((d / 'leonida.json').read_text('utf-8'))
        self.assertEqual(b[:4], b'SGGM')
        ver, x_min, y_max, cm, nl = struct.unpack_from('<HiiHB', b, 4)
        self.assertEqual((ver, x_min, y_max, cm), (1, meta['land']['xMin'], meta['land']['yMax'], meta['gamemap']['chunk']))
        o, kinds, L = 17, [], meta['land']
        for k in range(nl):
            kind, nch = struct.unpack_from('<BI', b, o); o += 5
            kinds.append(kind)
            pts = 0
            for _ in range(nch):
                cr, cc, ns = struct.unpack_from('<HHI', b, o); o += 8
                per = struct.unpack_from('<%dH' % ns, b, o); o += 2 * ns
                counts = struct.unpack_from('<%dH' % sum(per), b, o); o += 2 * sum(per)
                self.assertTrue(all(n >= 3 for n in counts))
                n = sum(counts)
                xy = struct.unpack_from('<%dh' % (2 * n), b, o); o += 4 * n
                x, y = x_min + cc * cm + sum(xy[0::2]), y_max - cr * cm + sum(xy[1::2])
                self.assertTrue(L['xMin'] - 300 <= x <= L['xMax'] + 300 and L['yMin'] - 300 <= y <= L['yMax'] + 300)
                pts += n
            self.assertEqual(pts, meta['gamemap']['layers'][k]['points'])
        self.assertEqual(o, len(b))
        self.assertEqual(kinds, [1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 20, 21, 22, 23, 24, 25])
        # the lowest building layer has plenty of blocks (1.57.0: real building footprints from the game's map geometry,
        # fewer but larger and cleaner than the old height-map guess, so this is lower than before)
        self.assertGreater(meta['gamemap']['layers'][kinds.index(20)]['shapes'], 3000)

    def test_three_js_vendored(self):
        v = pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'vendor' / 'three'
        for f in ('build/three.module.min.js', 'examples/jsm/controls/OrbitControls.js', 'examples/jsm/loaders/GLTFLoader.js',
                  'examples/jsm/utils/BufferGeometryUtils.js', 'LICENSE'):
            self.assertTrue((v / f).is_file(), f)
        self.assertIn('const t="170"', (v / 'build' / 'three.module.min.js').read_text('utf-8')[:400])
        self.assertIn('MIT License', (v / 'LICENSE').read_text('utf-8'))


class Page(unittest.TestCase):
    """The page's Content-Security-Policy (models3d.page_csp): scripts from this computer only, the import map by its
    hash, no inline code; the import map names the vendored three.js both 3D features use."""
    def test_csp(self):
        import models3d                                   # the page's one policy, shared with View in 3D
        root = pathlib.Path(__file__).resolve().parent.parent
        html = (root / 'ui' / 'index.html').read_bytes()
        csp = models3d.page_csp(html, {})
        maps = re.findall(rb'<script type="importmap">(.*?)</script>', html, re.S)
        self.assertEqual(len(maps), 1)
        import base64, hashlib
        self.assertIn("'sha256-%s'" % base64.b64encode(hashlib.sha256(maps[0]).digest()).decode(), csp)
        for part in ("default-src 'self'", "connect-src 'self'", "object-src 'none'", "frame-ancestors 'none'", "base-uri 'none'"):
            self.assertIn(part, csp)
        script_src = next(p for p in csp.split(';') if p.strip().startswith('script-src'))
        self.assertNotIn('unsafe-inline', script_src)
        self.assertNotIn('unsafe-eval', script_src)
        # no address but the Save Garage 3D assets' (savegarage.dev by default) and discord.com (the invite check), connections only
        self.assertNotIn('http', csp.replace('connect-src \'self\' blob: https://discord.com https://savegarage.dev;', '').replace('img-src \'self\' data: blob: https://savegarage.dev;', ''))
        # no other inline script, and no inline event handlers in the page or the code that writes it
        self.assertEqual(len(re.findall(rb'<script(?![^>]*\bsrc=)', html)), 1)
        for f in ('index.html', 'app.js', 'teleport-map.js', 'teleport-gamemap.js') + tuple('map3d/' + p.name for p in (root / 'ui' / 'map3d').glob('*.js')):
            self.assertIsNone(re.search(r'<[^>]+\son[a-z]+="', (root / 'ui' / f).read_text('utf-8')), f)
            if f.startswith('map3d/'):                    # the site's style-src has no 'unsafe-inline': styles only through CSSOM
                self.assertNotIn(' style="', (root / 'ui' / f).read_text('utf-8'), f)


class Tab(unittest.TestCase):
    """1.50.0 turns Teleport on, in its own tab with the 3D map; the World tab no longer draws it."""
    def test_on_and_in_its_own_tab(self):
        self.assertTrue(savedit.TELEPORT)
        js = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("['teleport', 'Teleport', 'pin']", js)
        self.assertIn('function panelTeleport(s)', js)
        self.assertNotIn('teleportGroup', js)
        self.assertIn("import('./teleport-map.js')", js)          # the ground grid and groundAt, as before
        # 1.57.0: the map is the Leonida 3D map (ui/map3d/, test_map3d_157.py); its own Satellite, Map and Night looks
        # and its 2D and 3D replace the four views of 1.51.0 to 1.56.0 (and their 'save-garage-teleport-view' choice)
        self.assertIn("import('./map3d/map3d.js')", js)
        self.assertIn("mode: 'app'", js)
        self.assertNotIn("'save-garage-teleport-view'", js)
        tm = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'teleport-map.js').read_text(encoding='utf-8')
        self.assertIn("import('./teleport-gamemap.js')", tm)

if __name__ == '__main__':
    unittest.main()
