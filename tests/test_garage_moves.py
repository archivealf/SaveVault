# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Moving and swapping parked cars between the spots of their own garage (garage.py MOVING CARS: _plan_moves /
_write_moves; pull request #171 by huoadf). A move names the car (record id or row GUID) and the spot it goes to; a car
standing there takes the moved car's old spot. Only the vehicle row's SlotIds and ParkingSpots change; experimental
only. A move to another garage is refused (other_garage): on a PS5 a car swapped from Persistence Road Garage into
Atlantic Court Garage wasn't there, although the writer puts it there in the game's own shape (CrossGarageWriter)."""
import copy
import os
import unittest

import synth
import featurelib as fl
import garage as g
import money
from test_garage_upgrades import _make_garage_save, PREFIX
from test_vehicles_all_discovered import veh_save

M32 = 0xffffffff
EXP = {'experimental': True}
SARC5 = ('/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
         'sdimg_SAVEDATASARC0005/SARC0005')
# a third-party save with the reported garages: a Caracara 4x4 in Mitchel Auto Center, a Windsor Drop in Atlantic Court
# Garage, a Thrax in Persistence Road Garage, and a '19 Buffalo and a Dubsta in the two spots of garage 72254fb4
VICOS = '/home/helm/projects/gta-6-save/saves/test vicos/sdimg_SAVEDATASARC0000/SARC0000'


def sections(b):
    s = fl.Save(b)
    return {e[0]: d for e, d in zip(s.ents, s.secs)}


def _with_parts(b):
    """The synthetic save with every section a whole save has for the garage (the compendium and stats too)."""
    gs, comp = fl.Save(b), fl.Save(veh_save())
    return synth.container([(h, gs.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] + [(e[0], d) for e, d in zip(comp.ents, comp.secs)])


def _patch_inv(b, fn):
    """The save with Lucia's parsed inventory changed by fn(inv), the rest as it was."""
    s = fl.Save(b)
    p = copy.deepcopy(fl.payload(s.text(g.SEC_INV), g.SEC_INV))
    fn(p[g.K_INVS][0])
    s.set_text(g.SEC_INV, synth.code_section(g.SEC_INV, p))
    return s.build()


def _add_wardrobe_row(inv):
    """A main-list container under the root and one wardrobe (list 4) row under it: a parent index after the garages',
    so a garage left empty shifts it."""
    main, ward = inv[money.K_MAIN], inv[money.K_SUBLISTS[2]]
    n = len(main[g.G]['$data'])
    cont, row = PREFIX | 900, PREFIX | 901
    for key, val in ((g.G, cont), (g.P, 0), (g.I, g.J('wardrobe_storage_test')), (g.S, g.J('slotid_storage')), (g.Q, 1)):
        main[key]['$data'].append(val)
    main[g.F].append(False)
    inv[money.K_PARENTS]['$data'].append(cont)
    pi = len(inv[money.K_PARENTS]['$data']) - 1
    for key, val in ((g.G, row), (g.P, pi), (g.I, g.J('outfit_test')), (g.S, g.J('slotid_outfit_test')), (g.Q, 1)):
        ward[key]['$data'].append(val)
    ward[g.F].append(False)
    inv[money.K_ITEMS]['$data'] += [(n << 4) | 1, (len(ward[g.G]['$data']) - 1) << 4 | 4]


def _set_bits(key, bits):
    def fn(inv):
        veh = inv[g.K_VEH]
        i = [x & M32 for x in veh[g.V_KEY]['$data']].index(key)
        veh[g.V_BITS]['$data'][i] = bits
    return fn


def car(info, key):
    return next(v for v in info['vehicles'] if v['key'] == key)


def changed_cols(b0, b1):
    """{record id: {column: (old, new)}} of every vehicle row whose columns differ, and the set of changed sections."""
    a, b = sections(b0), sections(b1)
    v0, v1 = g._view(a[money.SEC_INV]), g._view(b[money.SEC_INV])
    out = {}
    for r0, r1 in zip(v0['vehicles'], v1['vehicles']):
        d = {k: (r0['cols'][k], r1['cols'][k]) for k in r0['cols'] if r0['cols'][k] != r1['cols'][k]}
        if d:
            out['%08x' % (r0['cols'][g.V_KEY] & M32)] = d
    return out, {h for h in a if a[h] != b.get(h)}


class Moves(unittest.TestCase):
    """A 2-spot garage (spots 0 and 1) and a 1-spot garage (spot 2 of the helper)."""
    def setUp(self):
        self.base = _with_parts(_make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x1001},
            {'model': 'comet7', 'spot': 2, 'key': 0x1003}]))
        self.full = _with_parts(_make_garage_save([         # both spots of the 2-spot garage taken
            {'model': 'chavosxs', 'spot': 0, 'key': 0x1001},
            {'model': 'tulip', 'spot': 1, 'key': 0x1002},
            {'model': 'comet7', 'spot': 2, 'key': 0x1003}]))
        self.info = g.read(self.base)
        self.a, self.c = car(self.info, '00001001'), car(self.info, '00001003')
        self.g2, self.g1 = self.a['property'], self.c['property']

    def refused(self, choice, code, base=None):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.base if base is None else base, choice)
        self.assertEqual(str(e.exception), code)

    def test_read_offers_cars_of_garages_with_another_spot(self):
        self.assertEqual((self.a['moveEdit'], self.a['moveWhy']), (True, None))
        self.assertEqual((self.c['moveEdit'], self.c['moveWhy']), (False, 'one_spot'))   # nowhere to go in its garage

    def test_move_into_a_free_spot_of_its_garage(self):
        out, log = g.apply(self.base, dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':1'}]))
        self.assertEqual([(x['step'], x['from'], x['to'], x['experimental'], x['tested']) for x in log],
                         [('move', self.g2 + ':0', self.g2 + ':1', True, False)])
        moved = car(g.read(out), '00001001')
        self.assertEqual((moved['spotId'], moved['property'], moved['guid'], moved['plate']),
                         (self.g2 + ':1', self.g2, self.a['guid'], self.a['plate']))
        cols, secs = changed_cols(self.base, out)
        self.assertEqual(secs, {money.SEC_INV})                 # nothing else in the save changes
        self.assertEqual(set(cols), {'00001001'})
        self.assertEqual(set(cols['00001001']), {g.S, g.V_PARK})   # same garage: same Parent and Properties

    def test_swap_with_the_car_in_that_spot(self):
        out, log = g.apply(self.full, dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':1'}]))
        self.assertEqual(len(log), 2)
        info = g.read(out)
        self.assertEqual((car(info, '00001001')['spotId'], car(info, '00001002')['spotId']), (self.g2 + ':1', self.g2 + ':0'))
        cols, secs = changed_cols(self.full, out)
        self.assertEqual(secs, {money.SEC_INV})
        self.assertEqual({k: set(d) for k, d in cols.items()}, {'00001001': {g.S, g.V_PARK}, '00001002': {g.S, g.V_PARK}})

    def test_same_moves_again_change_nothing(self):
        for base, moves in ((self.full, [{'key': '00001001', 'to': self.g2 + ':1'}]),          # a swap
                            (self.base, [{'key': '00001001', 'to': self.g2 + ':1'}]),          # a move
                            (self.full, [{'key': '00001001', 'to': self.g2 + ':1'},            # a swap and back
                                         {'key': '00001002', 'to': self.g2 + ':1'}])):
            out, _ = g.apply(base, dict(EXP, moves=moves))
            self.assertEqual(g.apply(out, dict(EXP, moves=moves)), (out, []))
        self.assertEqual(g.apply(self.base, dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':0'}])), (self.base, []))

    def test_by_guid(self):
        out, _ = g.apply(self.base, dict(EXP, moves=[{'key': 'guid:' + self.a['guid'], 'to': self.g2 + ':1'}]))
        self.assertEqual(car(g.read(out), '00001001')['spotId'], self.g2 + ':1')

    def test_another_garage_is_refused(self):
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g1 + ':0'}]), 'other_garage')          # a swap
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g1 + ':0'}]), 'other_garage', self.full)
        self.refused(dict(EXP, moves=[{'key': '00001003', 'to': self.g2 + ':1'}]), 'read_only')             # one_spot
        out, _ = g.apply(self.base, dict(EXP, remove=['00001003']))                                         # an empty spot
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g1 + ':0'}]), 'other_garage', out)

    def test_after_remove_into_the_freed_spot(self):
        out, log = g.apply(self.full, dict(EXP, remove=['00001002'], moves=[{'key': '00001001', 'to': self.g2 + ':1'}]))
        self.assertEqual([x['step'] for x in log], ['remove', 'move'])
        self.assertEqual(car(g.read(out), '00001001')['spotId'], self.g2 + ':1')

    def test_a_spot_another_change_fills_is_refused(self):
        self.refused(dict(EXP, replace=[{'key': '00001002', 'model': 'c1e908d2'}], moves=[{'key': '00001001', 'to': self.g2 + ':1'}]),
                     'spot_taken', self.full)
        self.refused(dict(EXP, add=[{'model': 'c1e908d2', 'spot': self.g2 + ':1'}], moves=[{'key': '00001001', 'to': self.g2 + ':1'}]), 'spot_taken')

    def test_remove_then_move_the_same_car_skips_the_move(self):
        # the move's car is the one this same edit takes out: the move is skipped (not stale_item), the remove applies
        out, log = g.apply(self.base, dict(EXP, remove=['00001001'], moves=[{'key': '00001001', 'to': self.g2 + ':1'}]))
        keys = {v['key'] for v in g.read(out)['vehicles']}
        self.assertNotIn('00001001', keys)                   # the car is gone
        self.assertIn('00001003', keys)                      # the untouched car stays
        self.assertEqual([x['step'] for x in log if x['step'] == 'remove'], ['remove'])
        skipped = [x for x in log if x.get('skipped') == 'removed']
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]['step'], 'move')

    def test_refusals(self):
        to = self.g2 + ':1'
        refused = self.refused
        refused({'moves': [{'key': '00001001', 'to': to}]}, 'experimental_only')
        refused(dict(EXP, moves=[{'key': '0000beef', 'to': to}]), 'stale_item')
        refused(dict(EXP, moves=[{'from': self.g2 + ':0', 'to': to}]), 'bad_request')
        refused(dict(EXP, moves=[{'key': '00001001', 'to': to}, {'key': '1001', 'to': to}]), 'bad_request')
        refused(dict(EXP, moves=[{'key': '00001001', 'to': 'bad'}]), 'bad_spot')
        refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g2}]), 'bad_spot')             # no spot number
        refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':2'}]), 'bad_spot')      # a garage_02 has 2
        refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':ambient:0'}]), 'bad_spot')
        impound = next(fl.hexid(p) for p, x in g.PROPERTIES.items() if x['kind'] == 'impound')
        refused(dict(EXP, moves=[{'key': '00001001', 'to': impound + ':0'}]), 'bad_spot')
        other = next(p['id'] for p in self.info['properties'] if p['kind'] == 'garage' and not p['owned'])
        refused(dict(EXP, moves=[{'key': '00001001', 'to': other + ':0'}]), 'not_owned')

    def test_a_car_out_of_its_garage_stays(self):
        base = _patch_inv(self.full, _set_bits(0x1002, 0x420))
        self.assertEqual(car(g.read(base), '00001002')['moveWhy'], 'car_out')
        self.refused(dict(EXP, moves=[{'key': '00001002', 'to': self.g2 + ':0'}]), 'read_only', base)
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':1'}]), 'spot_taken', base)   # nor swapped away


class CrossGarageWriter(unittest.TestCase):
    """The refusal isn't the writer's fault: _write_moves puts a car into another garage in the game's own shape (its
    Parent that garage's garage_0N, SlotIds = ParkingSpots = the spot, Properties the property), keeps ParentGuids and
    every list's parent indices right, and the result reads back. Kept for when a garage's limits are known."""
    def setUp(self):
        self.base = _with_parts(_make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x1001},
            {'model': 'comet7', 'spot': 2, 'key': 0x1003}]))

    def write(self, b, moves):
        """b with [(record id, (property, ambient, spot))] written by _write_moves directly, past _plan_moves."""
        s = fl.Save(b)
        t = s.text(g.SEC_INV)
        v = g._view(t)
        mg = {(x['pid'], x['ambient']) for x in g._garages(v)}
        gars = {(x['pid'], x['ambient']): x for x in g._garages(v)}
        plan = []
        for key, to in moves:
            r = next(r for r in v['vehicles'] if r['cols'][g.V_KEY] & M32 == key)
            plan.append((r, g._locate_vehicle(v, r, mg)[1], to, gars[to[:2]]))
        t, _v2 = g._write_moves(t, v, plan)
        s.set_text(g.SEC_INV, t)
        return s.build()

    def test_swap_across_garages_round_trip(self):
        info = g.read(self.base)
        a, c = car(info, '00001001'), car(info, '00001003')
        pa, pc = int(a['property'], 16), int(c['property'], 16)
        out = self.write(self.base, [(0x1001, (pc, False, 0)), (0x1003, (pa, False, 0))])
        info2 = g.read(out)
        self.assertEqual((car(info2, '00001001')['spotId'], car(info2, '00001003')['spotId']),
                         (c['spotId'], a['spotId']))
        v0, v1 = (g._view(fl.Save(x).text(g.SEC_INV)) for x in (self.base, out))
        r0 = {r['cols'][g.V_KEY] & M32: r for r in v0['vehicles']}
        r1 = {r['cols'][g.V_KEY] & M32: r for r in v1['vehicles']}
        shape = lambda r: (r['parent_guid'], r['slot'], r['cols'][g.V_PARK], r['cols'][g.V_PROP])
        self.assertEqual((shape(r1[0x1001]), shape(r1[0x1003])), (shape(r0[0x1003]), shape(r0[0x1001])))
        cols, secs = changed_cols(self.base, out)
        self.assertEqual(secs, {money.SEC_INV})
        self.assertEqual({k: set(d) for k, d in cols.items()}, {'00001001': {g.P, g.V_PROP}, '00001003': {g.P, g.V_PROP}})

    def test_a_garage_left_empty_leaves_parent_guids_and_every_list_is_renumbered(self):
        base = _patch_inv(self.base, _add_wardrobe_row)
        v0 = g._view(fl.Save(base).text(g.SEC_INV))
        c = next(r for r in v0['vehicles'] if r['cols'][g.V_KEY] == 0x1003)
        gar1, pa = c['parent_guid'], int(car(g.read(base), '00001001')['property'], 16)
        ward0 = [r for r in v0['rows'] if r['list'] == 4]
        out = self.write(base, [(0x1003, (pa, False, 1))])
        v1 = g._view(fl.Save(out).text(g.SEC_INV))
        self.assertNotIn(gar1, v1['parents'])
        ward1 = [r for r in v1['rows'] if r['list'] == 4]
        self.assertEqual([r['parent_guid'] for r in ward1], [r['parent_guid'] for r in ward0])
        self.assertEqual(ward1[0]['parent'], ward0[0]['parent'] - 1)
        # and back: the garage gets its first car again, appended to ParentGuids as an add does
        pc = int(car(g.read(base), '00001003')['property'], 16)
        back = self.write(out, [(0x1003, (pc, False, 0))])
        v2 = g._view(fl.Save(back).text(g.SEC_INV))
        self.assertEqual(v2['parents'][-1], gar1)
        self.assertEqual(car(g.read(back), '00001003')['spotId'], car(g.read(base), '00001003')['spotId'])


class SpecialCars(unittest.TestCase):
    def setUp(self):
        self.base = _with_parts(_make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}]))
        self.info = g.read(self.base)
        self.g2 = car(self.info, '00001001')['property']
        self.g1 = next(s['property'] for s in self.info['spots'] if s['property'] != self.g2)

    def test_an_aircraft_in_a_road_cars_slot_stays(self):
        out, _ = g.apply(self.base, dict(EXP, add=[{'model': 'b39b0ae6', 'slotModel': 'c1e908d2', 'spot': self.g2 + ':1'}]))
        lazer = next(v for v in g.read(out)['vehicles'] if v['slotModel'])
        self.assertEqual((lazer['moveEdit'], lazer['moveWhy']), (False, 'called_car'))
        for moves, code in (([{'key': lazer['key'], 'to': self.g2 + ':0'}], 'read_only'),
                            ([{'key': '00001001', 'to': self.g2 + ':1'}], 'spot_taken')):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(out, dict(EXP, moves=moves))
            self.assertEqual(str(e.exception), code)

    def test_an_edition_cars_spot_is_refused_and_the_edition_car_stays(self):
        out, _ = g.apply(self.base, dict(EXP, add=[{'model': '2bd3b846', 'edition': True, 'record': 'donor'}]))
        info = g.read(out)
        ed = next(v for v in info['vehicles'] if v['where'] == 'exclusive')
        self.assertEqual((ed['moveEdit'], ed['moveWhy']), (False, 'not_parked'))
        for moves, code in (([{'key': '00001001', 'to': ed['spotId']}], 'other_garage'),
                            ([{'key': ed['key'], 'to': self.g2 + ':1'}], 'read_only')):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(out, dict(EXP, moves=moves))
            self.assertEqual(str(e.exception), code)


@unittest.skipUnless(os.path.exists(SARC5), 'the decrypted test save is not on this machine')
class RealSave(unittest.TestCase):
    """SARC0005: three standard garages, a safehouse, three edition garages, edition cars holding spots (the '90 Elegy
    in the safehouse's spot 3), an impounded car and two cars in storage."""
    def setUp(self):
        self.b = open(SARC5, 'rb').read()

    def test_move_changes_only_the_inventory(self):
        for moves in ([{'key': 'a4cfd1e1', 'to': '72254fb4:0'}],          # the '72 Tulip to the empty spot 1
                      [{'key': '6d5e8964', 'to': 'bb1c2bf6:0'}]):         # the '80 Impaler to the empty spot 1
            out, log = g.apply(self.b, dict(EXP, moves=moves))
            cols, secs = changed_cols(self.b, out)
            self.assertEqual(secs, {money.SEC_INV})
            self.assertEqual({k: set(d) for k, d in cols.items()}, {moves[0]['key']: {g.S, g.V_PARK}})
            self.assertEqual(car(g.read(out), moves[0]['key'])['spotId'], moves[0]['to'])
            self.assertEqual(g.apply(out, dict(EXP, moves=moves)), (out, []))

    def test_spots_and_cars_that_cant_move(self):
        self.assertEqual(car(g.read(self.b), '958e300a')['moveWhy'], 'one_spot')
        for moves, code in (([{'key': 'a4cfd1e1', 'to': '01c675fb:2'}], 'other_garage'),     # the Elegy's, elsewhere
                            ([{'key': 'a4cfd1e1', 'to': 'bb1c2bf6:0'}], 'other_garage'),
                            ([{'key': 'a4cfd1e1', 'to': '01c675fb:ambient:0'}], 'bad_spot'),
                            ([{'key': '958e300a', 'to': '72254fb4:0'}], 'read_only'),         # a one-spot garage
                            ([{'key': 'f01edcde', 'to': '72254fb4:0'}], 'read_only'),         # impounded
                            ([{'key': '190407df', 'to': '72254fb4:0'}], 'read_only'),         # in storage
                            ([{'key': 'ef9a0620', 'to': '72254fb4:0'}], 'read_only')):        # an edition car
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.b, dict(EXP, moves=moves))
            self.assertEqual(str(e.exception), code, moves)


@unittest.skipUnless(os.path.exists(VICOS), 'the third-party test save is not on this machine')
class ReportedSwap(unittest.TestCase):
    """The PS5 report on pull request #171: a Caracara 4x4 swapped into Atlantic Court Garage wasn't there in the game.
    The same cars and garages on a save that has them: the swap across garages is refused, a swap within a garage
    is written, and the writer's cross-garage result has the game's shape (CrossGarageWriter)."""
    CARACARA, WINDSOR, THRAX, BUFFALO, DUBSTA = '3a0a95e3', 'b428d6de', '68a6655d', 'f28ce70d', 'b4c428b7'

    def setUp(self):
        self.b = open(VICOS, 'rb').read()

    def test_the_swap_across_garages_is_refused(self):
        info = g.read(self.b)
        for k in (self.CARACARA, self.WINDSOR, self.THRAX):     # each alone in a one-spot garage
            self.assertEqual((car(info, k)['moveEdit'], car(info, k)['moveWhy']), (False, 'one_spot'))
        for key, to in ((self.CARACARA, '25797657:0'), (self.THRAX, '25797657:0'), (self.BUFFALO, '25797657:0'),
                        (self.BUFFALO, '846ae545:0')):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.b, dict(EXP, moves=[{'key': key, 'to': to}]))
            self.assertIn(str(e.exception), ('read_only', 'other_garage'))

    def test_swap_within_a_garage_round_trip(self):
        out, log = g.apply(self.b, dict(EXP, moves=[{'key': self.BUFFALO, 'to': '72254fb4:1'}]))
        self.assertEqual(len(log), 2)
        info = g.read(out)
        self.assertEqual((car(info, self.BUFFALO)['spotId'], car(info, self.DUBSTA)['spotId']), ('72254fb4:1', '72254fb4:0'))
        cols, secs = changed_cols(self.b, out)
        self.assertEqual(secs, {money.SEC_INV})
        self.assertEqual({k: set(d) for k, d in cols.items()}, {self.BUFFALO: {g.S, g.V_PARK}, self.DUBSTA: {g.S, g.V_PARK}})
        self.assertEqual(g.apply(out, dict(EXP, moves=[{'key': self.BUFFALO, 'to': '72254fb4:1'}])), (out, []))
        back, _ = g.apply(out, dict(EXP, moves=[{'key': self.BUFFALO, 'to': '72254fb4:0'}]))
        self.assertEqual(back, self.b)                          # and back: the same bytes as before

    def test_the_writer_puts_the_caracara_where_the_game_parks_a_car(self):
        s = fl.Save(self.b)
        t = s.text(g.SEC_INV)
        v = g._view(t)
        mg = {(x['pid'], x['ambient']) for x in g._garages(v)}
        gars = {(x['pid'], x['ambient']): x for x in g._garages(v)}
        rows = {'%08x' % (r['cols'][g.V_KEY] & M32): r for r in v['vehicles']}
        cc, wd = rows[self.CARACARA], rows[self.WINDSOR]
        sc, sw = g._locate_vehicle(v, cc, mg)[1], g._locate_vehicle(v, wd, mg)[1]
        t2, v2 = g._write_moves(t, v, [(cc, sc, sw, gars[sw[:2]]), (wd, sw, sc, gars[sc[:2]])])
        s.set_text(g.SEC_INV, t2)
        out = s.build()
        info = g.read(out)
        self.assertEqual((car(info, self.CARACARA)['spotId'], car(info, self.WINDSOR)['spotId']), ('25797657:0', '3ce76600:0'))
        r2 = {'%08x' % (r['cols'][g.V_KEY] & M32): r for r in v2['vehicles']}
        shape = lambda r: (r['parent'], r['parent_guid'], r['slot'], r['cols'][g.V_PARK], r['cols'][g.V_PROP])
        self.assertEqual(shape(r2[self.CARACARA]), shape(wd))   # exactly the row the Windsor Drop had there
        self.assertEqual(shape(r2[self.WINDSOR]), shape(cc))
        cols, secs = changed_cols(self.b, out)
        self.assertEqual(secs, {money.SEC_INV})
        self.assertEqual({k: set(d) for k, d in cols.items()}, {self.CARACARA: {g.P, g.V_PROP}, self.WINDSOR: {g.P, g.V_PROP}})


if __name__ == '__main__':
    unittest.main()
