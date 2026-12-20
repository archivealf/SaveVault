"""Removing and replacing a parked car in the Garage (engine/garage.py). Removing a car is the exact inverse of adding
one: only that car's own rows go (its vehicle row and the parts under it) and its vehicle record, nothing else; the
Items array and ParentGuids are re-numbered, a freed ParentGuids entry dropped, every kept value left as the game
wrote it. Replacing one takes it out and adds a chosen model in the freed spot (the add path). Synthetic saves for the
mechanics and refusals; the real decrypted saves (when present) for a whole-save check of remove, replace and the
add-then-remove round trip."""
import json
import os
import pathlib
import sys
import unittest
import zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_plates as gp
import test_garage_upgrades as tu
import featurelib as fl
import garage
import money

M32 = 0xffffffff
H = {m['name']: mh for mh, m in garage.MODELS.items()}
REAL = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_sce_sdmemory/memory.dat'


def keys(b):
    v = garage._view(fl.Save(b).text(money.SEC_INV))
    return sorted('%08x' % (r['cols'][garage.V_KEY] & M32) for r in v['vehicles'])


def records(b):
    recs = fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    return sorted('%08x' % (r[garage.K_REC_ID] & M32) for r in recs)


def sections(b):
    ents, secs, _, _, _ = money._load(b)
    return {e[0]: s for e, s in zip(ents, secs)}


TRUNK = (garage.J('slotid_trunk'), garage.J('vehicle_trunk_storage_2'))


class RemoveMechanics(unittest.TestCase):
    def three(self):
        return tu._make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'kids': [TRUNK]},
            {'model': 'tulip', 'spot': 1, 'key': 0x1002, 'kids': [TRUNK]},
            {'model': 'comet7', 'spot': 2, 'key': 0x1003}])

    def test_remove_frees_the_spot_and_drops_exactly_that_car(self):
        b = self.three()
        before = garage.read(b)
        out, log = garage.apply(b, {'remove': ['00001002']})
        self.assertEqual([x['step'] for x in log], ['remove'])
        self.assertEqual(keys(out), ['00001001', '00001003'])        # only the tulip is gone
        self.assertEqual(records(out), ['00001001', '00001003'])     # and only its record
        after = garage.read(out)
        self.assertEqual(len(after['vehicles']), len(before['vehicles']) - 1)
        self.assertEqual(after['freeSpots'], before['freeSpots'] + 1)  # the spot it stood in is free
        garage._view(fl.Save(out).text(money.SEC_INV))               # the result still parses and passes every rule

    def test_everything_else_is_byte_stable(self):
        b = self.three()
        a, c = sections(b), sections(garage.apply(b, {'remove': ['00001002']})[0])
        changed = {h for h in a if a[h] != c.get(h)}
        self.assertEqual(changed, {money.SEC_INV, garage.SEC_VEH})   # only the inventory and the vehicle records
        self.assertEqual(a[money.SEC_STAT], c[money.SEC_STAT])       # stats (ownednow, propertiesowned) untouched

    def test_remove_takes_the_whole_subtree(self):
        # the tulip carries a trunk child; removing it drops the vehicle row and the child, nothing of the others
        b = self.three()
        v0 = garage._view(fl.Save(b).text(money.SEC_INV))
        tulip = next(r for r in v0['vehicles'] if (r['cols'][garage.V_KEY] & M32) == 0x1002)
        sub = {r['guid'] for r in garage._subtree(v0, tulip['guid'])}
        self.assertEqual(len(sub), 2)                                # the vehicle and its trunk
        out, _ = garage.apply(b, {'remove': ['00001002']})
        v1 = garage._view(fl.Save(out).text(money.SEC_INV))
        self.assertFalse(sub & {r['guid'] for r in v1['rows']})      # none of the subtree's guids remain
        # the chavos (also has a trunk) is wholly intact
        chavos = next(r for r in v1['vehicles'] if (r['cols'][garage.V_KEY] & M32) == 0x1001)
        self.assertEqual(sum(1 for r in v1['rows'] if r['parent_guid'] == chavos['guid']), 1)

    def test_idempotent(self):
        b = self.three()
        # a key no car has: a clean no-op
        self.assertEqual(garage.apply(b, {'remove': ['0000dead']}), (b, []))
        out, _ = garage.apply(b, {'remove': ['00001002']})
        again, log = garage.apply(out, {'remove': ['00001002']})     # removing it a second time changes nothing
        self.assertEqual(again, out)
        self.assertEqual(log, [])

    def test_remove_by_spot_id_for_a_car_with_no_record(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0}])   # SaveKey 0: no record
        sid = garage.read(b)['vehicles'][0]['spotId']
        self.assertIn(':', sid)
        out, log = garage.apply(b, {'remove': [sid]})
        self.assertEqual(keys(out), [])
        self.assertEqual(records(out), [])
        self.assertEqual([x['step'] for x in log], ['remove'])
        garage._view(fl.Save(out).text(money.SEC_INV))

    def test_removing_a_middle_car_renumbers_parents_and_items(self):
        b = self.three()
        out, _ = garage.apply(b, {'remove': ['00001001']})           # the first car, in the middle of ParentGuids
        v = garage._view(fl.Save(out).text(money.SEC_INV))           # passes: Items multiset and parent indices consistent
        self.assertEqual(keys(out), ['00001002', '00001003'])
        # the kept cars still point at their own garage rows
        for r in v['vehicles']:
            self.assertIsNotNone(v['by_guid'].get(r['parent_guid']))


class RoundTrip(unittest.TestCase):
    """At the inventory-text level (no stats/compendium): adding rows then removing that car returns the exact bytes."""
    def _add_then_remove(self, cars, model):
        b = tu._make_garage_save(cars)
        s = fl.Save(b)
        t = s.text(money.SEC_INV)
        v = garage._view(t)
        ctx = garage._context(s, v)
        before = {r['guid'] for r in v['vehicles']}
        req = garage._choice({'add': [{'model': '%08x' % H[model]}]})
        gives, adds = garage._plan(req, v, ctx)
        rows, recs, objects = garage._build(v, ctx, gives, adds)
        t2, *_ = garage._write_inventory(t, v, rows)
        v2 = garage._view(t2)
        added = next(r for r in v2['vehicles'] if r['guid'] not in before)
        lay = garage._remove_layout(v2, garage._subtree(v2, added['guid']))
        t3 = garage._remove_inventory(t2, v2, lay)
        return t, t3

    def test_add_then_remove_restores_the_inventory_bytes(self):
        for cars in ([{'model': 'chavosxs', 'spot': 0, 'key': 0x2001}],
                     [{'model': 'chavosxs', 'spot': 0, 'key': 0x2001, 'kids': [TRUNK]},
                      {'model': 'comet7', 'spot': 2, 'key': 0x2003}]):
            t, t3 = self._add_then_remove(cars, 'tulip')
            self.assertEqual(t3, t)


class Refusals(unittest.TestCase):
    def test_a_shared_record_is_refused(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x5001},
                                  {'model': 'tulip', 'spot': 1, 'key': 0x5001}])   # two rows, one SaveKey
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'remove': ['00005001']})
        self.assertEqual(str(e.exception), 'record_shared')

    def test_a_part_outside_the_main_and_vehicle_lists_is_refused(self):
        # inject a weapon-list (list 3) row under the car: no game save has one, so remove refuses rather than touch it
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x6001, 'kids': [TRUNK]}])
        s = fl.Save(b)
        payload = fl.payload(s.text(money.SEC_INV), money.SEC_INV)
        inv0 = payload[garage.K_INVS][0]
        vg = inv0[garage.K_VEH][garage.G]['$data'][0]                 # the vehicle guid (already a parent: it has a trunk)
        pidx = inv0[money.K_PARENTS]['$data'].index(vg)
        L3 = inv0[money.K_SUBLISTS[1]]
        n3 = len(L3[garage.G]['$data'])
        L3[garage.G]['$data'].append((0x1122334400000000) | 0xBEEF)
        L3[garage.P]['$data'].append(pidx)
        L3[garage.I]['$data'].append(garage.J('weapon_pistol'))
        L3[garage.S]['$data'].append(garage.J('slotid_trunk'))
        L3[garage.Q]['$data'].append(1)
        L3[garage.F].append(False)
        inv0[money.K_ITEMS]['$data'].append((n3 << 4) | 3)
        s.set_text(money.SEC_INV, synth.code_section(money.SEC_INV, payload))
        bad = s.build()
        garage._view(fl.Save(bad).text(money.SEC_INV))               # the crafted save itself is well-formed
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(bad, {'remove': ['00006001']})
        self.assertEqual(str(e.exception), 'remove_unsupported')

    def test_a_damaged_inventory_is_refused(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x7001}])
        s = fl.Save(b)
        t = s.text(money.SEC_INV)
        mark = b'"%s":{"$content":"int_array","$data":[' % money.K_ITEMS.encode()
        s.set_text(money.SEC_INV, t.replace(mark, mark + b'9999999,', 1))   # a stray Items entry
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(s.build(), {'remove': ['00007001']})
        self.assertIn(str(e.exception), ('inventory_damaged', 'garage_layout'))

    def test_bad_requests(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x8001}])
        for bad in ({'remove': 'notalist'}, {'remove': [123.5]}, {'remove': ['zzzzzzzz']},
                    {'remove': ['abcd:9']}, {'remove': ['guid:0000000000000000']},
                    {'remove': ['guid:1234']}, {'remove': ['guid:zzzzzzzzzzzzzzzz']},
                    {'replace': [{'key': '00008001'}]},
                    {'replace': [{'model': '16186345'}]}, {'replace': 'x'}):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', repr(bad))
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'replace': [{'key': '00008001', 'model': 'ffffffff'}]})
        self.assertEqual(str(e.exception), 'unknown_model')

    def test_remove_and_replace_naming_the_same_car_is_refused(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x9001}])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'remove': ['00009001'], 'replace': [{'key': '00009001', 'model': '16186345'}]})
        self.assertEqual(str(e.exception), 'bad_request')
        # Also refused when remove names the car by guid and replace names it by SaveKey
        g = garage.read(b)['vehicles'][0]['guid']
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'remove': ['guid:' + g], 'replace': [{'key': '00009001', 'model': '16186345'}]})
        self.assertEqual(str(e.exception), 'bad_request')


def _make_phone_save(extra_cars, tracked_serials=(), high_bit_guid=False):
    """Build a synthetic JSAV save containing a parked garage car plus vehicles outside garages (phone pool,
    vehicle_storage_personal, etc.) and an optional ScriptVehicleTracking (0x39f9d084) section."""
    b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'kids': [TRUNK]}])
    s = fl.Save(b)
    inv_pl = fl.payload(s.text(money.SEC_INV), money.SEC_INV)
    inv0 = inv_pl[garage.K_INVS][0]
    main = inv0[money.K_MAIN]
    veh = inv0[garage.K_VEH]
    parents = inv0[money.K_PARENTS]['$data']
    items = inv0[money.K_ITEMS]['$data']
    recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]

    root_guid = main[garage.G]['$data'][0]
    prefix = (0x8122334400000000 if high_bit_guid else tu.PREFIX)

    def p_idx(pg):
        if pg not in parents:
            parents.append(pg)
        return parents.index(pg)

    def add_main(guid, pg, item, slot, qty=1, eq=False):
        idx = len(main[garage.G]['$data'])
        main[garage.G]['$data'].append(garage._s64(guid))
        main[garage.P]['$data'].append(p_idx(pg))
        main[garage.I]['$data'].append(item & M32)
        main[garage.S]['$data'].append(slot & M32)
        main[garage.Q]['$data'].append(qty)
        main[garage.F].append(eq)
        items.append((idx << 4) | 1)

    def add_veh(guid, pg, item, slot, serial, key, owner=0):
        idx = len(veh[garage.G]['$data'])
        vals = (garage._s64(guid), p_idx(pg), item & M32, slot & M32, 1, False,
                0, 0, garage._s32(serial), 0, 0, garage._s32(key),
                garage.PARKED_BITS if key else 0, garage._s32(owner), 0, 0, 0, True, 0)
        for col_key, val in zip(garage.VEH_COLUMNS, vals):
            col = veh[col_key]
            if isinstance(col, list):
                col.append(val)
            else:
                col['$data'].append(val)
        items.append((idx << 4) | 2)

    g_vstore = garage._s64(tu.PREFIX | 50)
    g_personal = garage._s64(tu.PREFIX | 51)
    g_pool = garage._s64(tu.PREFIX | 52)
    add_main(g_vstore, root_guid, garage.J('vehicle_storage'), garage.J('slotid_vehicle_storage'))
    add_main(g_personal, g_vstore, garage.VEHICLE_STORAGE_PERSONAL, garage.J('slotid_storage'))
    add_main(g_pool, g_vstore, garage.VEHICLE_STORAGE_POOL, garage.J('slotid_storage'))
    parent_by_kind = {'personal': g_personal, 'pool': g_pool}

    next_g = 200
    for i, c in enumerate(extra_cars):
        m = next(x for x in garage.MODELS.values() if x['name'] == c['model'])
        vg = garage._s64(prefix | next_g)
        next_g += 1
        key = c.get('key', 0)
        serial = c.get('serial', 0x7000 + i)
        add_veh(vg, parent_by_kind[c['storage']], m['item'], garage.J('slotid_vehicle_0'), serial, key, owner=c.get('owner', 0))
        for sl, it in c.get('kids', ()):
            kg = garage._s64(prefix | next_g)
            next_g += 1
            add_main(kg, vg, it, sl)
        if key and not c.get('missing_record'):
            rec_model = c.get('rec_model', c['model'])
            raw = gp.record(plate=c.get('plate', b'MOD  CAR'), street=c.get('street', False), spec=rec_model)
            crc = zlib.crc32(raw) & M32
            recs.append({garage.K_REC_ID: key, garage.K_REC_VER: 1, garage.K_REC_CRC: crc,
                         garage.K_REC_BYTES: {'$content': 'char_array', '$data': list(raw)}})

    sec_inv = synth.code_section(money.SEC_INV, inv_pl)
    sec_veh = synth.code_section(garage.SEC_VEH, {garage.K_RECORDS: recs})
    sec_stats = s.text(fl.STATS)
    secs = [(money.SEC_INV, sec_inv), (garage.SEC_VEH, sec_veh), (fl.STATS, sec_stats)]
    if tracked_serials:
        slist = list(tracked_serials)
        while len(slist) < 2:
            slist.append(0)
        track_body = {
            garage.SCRIPT: {
                fl.key(garage.SEC_TRACK): {
                    garage.K_TRACK_WRAP: {
                        '$0x0e889caa': [
                            {'$0x220584c0': {'$content': 'int_array'}, garage.K_TRACK_SERIAL: garage._s32(sv), '$0x19c179a3': 0x7001}
                            for sv in slist[:2]
                        ],
                        '$0x464def97': [{garage.K_TRACK_SERIAL: 0}],
                        garage.K_TRACK_WORLD: [
                            {'$0x0c928991': {'$x': 1.0, '$y': 2.0, '$z': 3.0}, garage.K_TRACK_SERIAL: garage._s32(sv)}
                            for sv in tracked_serials if sv
                        ],
                        '$0xdc7073fc': [{garage.K_TRACK_SERIAL: 0, '$0x285cceca': 0}],
                        '$0x7babc747': [
                            {garage.K_TRACK_SERIAL: garage._s32(slist[0]), '$0x24757f18': garage._s32(garage.OWNER_JASON)},
                            {garage.K_TRACK_SERIAL: garage._s32(slist[1]), '$0x24757f18': garage._s32(garage.OWNER_LUCIA)},
                        ],
                    }
                }
            }
        }
        secs.append((garage.SEC_TRACK, json.dumps(track_body, separators=(',', ':')).encode()))
    return synth.container(secs)


class PhoneAndStorageRemoval(unittest.TestCase):
    def test_read_reports_storage_guid_tracked_and_display_plate(self):
        b = _make_phone_save([
            {'model': 'tulip', 'storage': 'pool', 'key': 0x2001, 'serial': 0x990001, 'plate': b'MOD  001', 'kids': [TRUNK]},
            {'model': 'comet7', 'storage': 'pool', 'key': 0, 'serial': 0x990002, 'kids': [TRUNK]},
            {'model': 'ganado', 'storage': 'personal', 'key': 0x2003, 'serial': 0x990003, 'plate': b'J26 4B7 ', 'street': True},
        ], tracked_serials=(0x990003,))
        r = garage.read(b)
        by_model = {v['model']: v for v in r['vehicles']}
        pool_rec = by_model['%08x' % H['tulip']]
        pool_norec = by_model['%08x' % H['comet7']]
        personal = by_model['%08x' % H['ganado']]
        parked = by_model['%08x' % H['chavosxs']]

        self.assertEqual((pool_rec['where'], pool_rec['storage'], pool_rec['spotId']), ('storage', 'pool', None))
        self.assertEqual(pool_rec['plate'], 'MOD  001')
        self.assertFalse(pool_rec['plateEdit'])
        self.assertEqual(pool_rec['plateWhy'], 'not_parked')
        self.assertFalse(pool_rec['tracked'])
        self.assertEqual(len(pool_rec['guid']), 16)

        self.assertEqual((pool_norec['where'], pool_norec['storage'], pool_norec['record'], pool_norec['key']),
                         ('storage', 'pool', False, None))
        self.assertEqual(len(pool_norec['guid']), 16)

        self.assertEqual((personal['where'], personal['storage'], personal['tracked']), ('storage', 'personal', True))
        self.assertEqual(personal['plate'], 'J26 4B7')
        self.assertFalse(personal['plateEdit'])
        self.assertFalse(parked['tracked'])
        self.assertIsNone(parked['storage'])

        # Display-only plate on non-parked phone cars must remain strictly read-only
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'plates': [{'key': pool_rec['key'], 'from': 'MOD  001', 'to': 'ABC 123'}]})
        self.assertEqual(str(e.exception), 'read_only')

    def test_remove_phone_pool_car_with_record_by_guid(self):
        b = _make_phone_save([
            {'model': 'tulip', 'storage': 'pool', 'key': 0x2001, 'kids': [TRUNK]},
            {'model': 'ganado', 'storage': 'personal', 'key': 0x2003, 'serial': 0x990003},
        ], tracked_serials=(0x990003,))
        target = next(v for v in garage.read(b)['vehicles'] if v['storage'] == 'pool')
        out, log = garage.apply(b, {'remove': ['guid:' + target['guid']]})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['step'], 'remove')
        self.assertEqual(log[0]['from'], 'storage')
        self.assertEqual(log[0]['guid'], target['guid'])
        self.assertIn('phone list', log[0]['label'])
        self.assertEqual(keys(out), ['00001001', '00002003'])
        self.assertEqual(records(out), ['00001001', '00002003'])
        # Only inventory and vehicle records changed; stats and tracking untouched
        a, c = sections(b), sections(out)
        self.assertEqual({h for h in a if a[h] != c.get(h)}, {money.SEC_INV, garage.SEC_VEH})
        garage._view(fl.Save(out).text(money.SEC_INV))
        # Idempotent
        self.assertEqual(garage.apply(out, {'remove': ['guid:' + target['guid']]}), (out, []))

    def test_remove_record_free_phone_car_and_empty_pool_parent_compaction(self):
        b = _make_phone_save([
            {'model': 'comet7', 'storage': 'pool', 'key': 0, 'kids': [TRUNK]},
        ])
        target = next(v for v in garage.read(b)['vehicles'] if v['where'] == 'storage')
        self.assertIsNone(target['key'])
        self.assertIsNone(target['spotId'])
        out, log = garage.apply(b, {'remove': ['guid:' + target['guid']]})
        self.assertEqual([x['step'] for x in log], ['remove'])
        self.assertFalse(log[0]['record'])
        self.assertEqual(keys(out), ['00001001'])
        # No record existed, so Vehicles section stays byte-identical
        a, c = sections(b), sections(out)
        self.assertEqual({h for h in a if a[h] != c.get(h)}, {money.SEC_INV})
        v = garage._view(fl.Save(out).text(money.SEC_INV))
        # Empty pool container stays in main list, dropped cleanly from ParentGuids
        pool_row = next(r for r in v['rows'] if r['list'] == 1 and r['item'] == garage.VEHICLE_STORAGE_POOL)
        self.assertNotIn(pool_row['guid'], v['parents'])

    def test_remove_dangling_savekey_phone_car(self):
        b = _make_phone_save([
            {'model': 'tulip', 'storage': 'pool', 'key': 0xdeadbeef, 'missing_record': True, 'kids': [TRUNK]},
        ])
        target = next(v for v in garage.read(b)['vehicles'] if v['where'] == 'storage')
        out, log = garage.apply(b, {'remove': ['guid:' + target['guid']]})
        self.assertEqual([x['step'] for x in log], ['remove'])
        self.assertFalse(log[0]['record'])
        self.assertEqual(keys(out), ['00001001'])
        self.assertEqual(sections(b)[garage.SEC_VEH], sections(out)[garage.SEC_VEH])
        garage._view(fl.Save(out).text(money.SEC_INV))

    def test_remove_high_bit_signed_guid_phone_car(self):
        b = _make_phone_save([
            {'model': 'tulip', 'storage': 'pool', 'key': 0, 'kids': [TRUNK]},
        ], high_bit_guid=True)
        target = next(v for v in garage.read(b)['vehicles'] if v['where'] == 'storage')
        self.assertTrue(target['guid'].startswith('81223344'))
        out, log = garage.apply(b, {'remove': ['guid:' + target['guid']]})
        self.assertEqual(len(log), 1)
        self.assertEqual(keys(out), ['00001001'])
        garage._view(fl.Save(out).text(money.SEC_INV))

    def test_replace_phone_car_by_guid_is_refused(self):
        b = _make_phone_save([
            {'model': 'tulip', 'storage': 'pool', 'key': 0x2001},
        ])
        target = next(v for v in garage.read(b)['vehicles'] if v['where'] == 'storage')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'replace': [{'key': 'guid:' + target['guid'], 'model': '%08x' % H['comet7']}]})
        self.assertEqual(str(e.exception), 'bad_spot')

    def test_shared_record_on_phone_car_still_refused(self):
        b = _make_phone_save([
            {'model': 'tulip', 'storage': 'pool', 'key': 0x1001, 'missing_record': True},   # shares key with parked chavosxs
        ])
        target = next(v for v in garage.read(b)['vehicles'] if v['where'] == 'storage')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'remove': ['guid:' + target['guid']]})
        self.assertEqual(str(e.exception), 'record_shared')

    def test_modded_swapped_model_and_owner_detected_and_tracking_cleaned(self):
        b = _make_phone_save([
            {'model': 'tulip', 'rec_model': 'volatus', 'storage': 'personal', 'key': 0x2010, 'serial': 0x0db71d5f,
             'owner': garage.OWNER_JASON, 'kids': [TRUNK]},
            {'model': 'ganado', 'storage': 'personal', 'key': 0x2011, 'serial': 0xa61d6df1,
             'owner': garage.OWNER_LUCIA, 'kids': [TRUNK]},
        ], tracked_serials=(0x0db71d5f, 0xa61d6df1))
        r = garage.read(b)
        vol = next(v for v in r['vehicles'] if v['key'] == '00002010')
        gan = next(v for v in r['vehicles'] if v['key'] == '00002011')

        # Modded swapped vehicle surfaces the real record model (Volatus) + modded flag + Jason owner
        self.assertEqual(vol['model'], '%08x' % H['volatus'])
        self.assertEqual(vol['label'], 'Volatus')
        self.assertTrue(vol['modded'])
        self.assertEqual(vol['slotModel'], "'72 Tulip")
        self.assertEqual(vol['owner'], 'jason')
        self.assertTrue(vol['tracked'])

        self.assertFalse(gan['modded'])
        self.assertIsNone(gan['slotModel'])
        self.assertEqual(gan['owner'], 'lucia')
        self.assertTrue(gan['tracked'])

        # Removing Jason's tracked Volatus logs real model name and cleans ScriptVehicleTracking
        out, log = garage.apply(b, {'remove': ['guid:' + vol['guid']]})
        self.assertEqual(len(log), 1)
        self.assertIn('Volatus', log[0]['label'])
        self.assertEqual(keys(out), ['00001001', '00002011'])
        self.assertEqual(records(out), ['00001001', '00002011'])
        tr = json.loads(fl.Save(out).text(garage.SEC_TRACK))[garage.SCRIPT][fl.key(garage.SEC_TRACK)][garage.K_TRACK_WRAP]
        # As the game empties them: the personal-vehicle list loses the entry (it never holds a 0 serial), the
        # last-driven list keeps one entry per character and names no car with -1, Lucia's entries stay
        self.assertEqual([x[garage.K_TRACK_SERIAL] & M32 for x in tr['$0x0e889caa']], [0xa61d6df1])
        self.assertEqual([x[garage.K_TRACK_SERIAL] for x in tr['$0x7babc747']], [-1, garage._s32(0xa61d6df1)])
        self.assertEqual([x['$0x24757f18'] & M32 for x in tr['$0x7babc747']], [garage.OWNER_JASON, garage.OWNER_LUCIA])
        # World-position array drops the removed entry and keeps Lucia's
        self.assertEqual([x[garage.K_TRACK_SERIAL] & M32 for x in tr[garage.K_TRACK_WORLD]], [0xa61d6df1])
        # Re-read confirms Lucia's car stays tracked and valid
        r2 = garage.read(out)
        gan2 = next(v for v in r2['vehicles'] if v['key'] == '00002011')
        self.assertTrue(gan2['tracked'])
        garage._view(fl.Save(out).text(money.SEC_INV))
        # Removing it again changes nothing
        self.assertEqual(garage.apply(out, {'remove': ['guid:' + vol['guid']]}), (out, []))

    def test_only_personal_vehicle_is_refused(self):
        # the game never leaves the personal-vehicle list empty: switch cars in the game first
        b = _make_phone_save([
            {'model': 'ganado', 'storage': 'personal', 'key': 0x2011, 'serial': 0xa61d6df1, 'kids': [TRUNK]},
        ], tracked_serials=(0xa61d6df1,))
        b = _retrack(b, personal=[0xa61d6df1])
        gan = next(v for v in garage.read(b)['vehicles'] if v['key'] == '00002011')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'remove': ['guid:' + gan['guid']]})
        self.assertEqual(str(e.exception), 'vehicle_active')

    def test_one_entry_lists_become_the_games_empty_entry(self):
        # the impound list's only entry and dc7073fc become all zero, as the game writes them when they name no car
        b = _make_phone_save([
            {'model': 'tulip', 'storage': 'personal', 'key': 0x2010, 'serial': 0x0db71d5f, 'kids': [TRUNK]},
            {'model': 'ganado', 'storage': 'personal', 'key': 0x2011, 'serial': 0xa61d6df1, 'kids': [TRUNK]},
        ], tracked_serials=(0x0db71d5f, 0xa61d6df1))
        b = _retrack(b, impound=0x0db71d5f, one=0x0db71d5f)
        tul = next(v for v in garage.read(b)['vehicles'] if v['key'] == '00002010')
        out, log = garage.apply(b, {'remove': ['guid:' + tul['guid']]})
        tr = json.loads(fl.Save(out).text(garage.SEC_TRACK))[garage.SCRIPT][fl.key(garage.SEC_TRACK)][garage.K_TRACK_WRAP]
        self.assertEqual(tr['$0x464def97'], [{'$0x044dcf59': 0, '$0x8d510c64': 0, '$0xe84872f9': False,
                                              '$0xfb5833a9': {'$data': '0x0000000000000000'}, garage.K_TRACK_SERIAL: 0,
                                              '$0xfd11e25e': 0}])
        self.assertEqual(tr['$0xdc7073fc'], [{'$0x285cceca': 0, garage.K_TRACK_SERIAL: 0}])
        self.assertEqual(garage.apply(out, {'remove': ['guid:' + tul['guid']]}), (out, []))


def _retrack(b, personal=None, impound=None, one=None):
    """The save b with its ScriptVehicleTracking lists set as a test needs them: the personal-vehicle serials, one
    impound entry and the dc7073fc entry naming a serial, in the shapes the game writes."""
    s = fl.Save(b)
    doc = json.loads(s.text(garage.SEC_TRACK))
    w = doc[garage.SCRIPT][fl.key(garage.SEC_TRACK)][garage.K_TRACK_WRAP]
    if personal is not None:
        w['$0x0e889caa'] = [dict(w['$0x0e889caa'][0], **{garage.K_TRACK_SERIAL: garage._s32(x)}) for x in personal]
    if impound is not None:
        w['$0x464def97'] = [{'$0x044dcf59': 5, '$0x8d510c64': 7, '$0xe84872f9': True, '$0xfb5833a9': {'$data': '0x00000000deadbeef'},
                             garage.K_TRACK_SERIAL: garage._s32(impound), '$0xfd11e25e': 1}]
    if one is not None:
        w['$0xdc7073fc'] = [{'$0x285cceca': 3, garage.K_TRACK_SERIAL: garage._s32(one)}]
    return synth.container([(e[0], json.dumps(doc, separators=(',', ':')).encode() if e[0] == garage.SEC_TRACK else t)
                            for e, t in zip(s.ents, s.secs)])


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class RealSave(unittest.TestCase):
    """A whole-save check on one of the owner's decrypted saves (every section present), as the dev test does."""
    def setUp(self):
        self.b = open(REAL, 'rb').read()
        self.r = garage.read(self.b)
        self.gar = [v for v in self.r['vehicles'] if v['where'] == 'garage' and v['key']]
        self.model = next(c['model'] for c in self.r['catalogue']
                          if not c['owned'] and c['donor'] and not c['donor']['upgrades'] and c['tag'] == 'garage_seen')

    def test_remove_changes_only_the_inventory_and_records(self):
        target = self.gar[0]
        out, log = garage.apply(self.b, {'remove': [target['key']]})
        a, c = sections(self.b), sections(out)
        self.assertEqual({h for h in a if a[h] != c.get(h)}, {money.SEC_INV, garage.SEC_VEH})
        r2 = garage.read(out)
        self.assertNotIn(target['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']) - 1)
        for other in self.gar[1:]:                                   # every other garage car and its record intact
            self.assertIn(other['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual([x['key'] for x in log if x['step'] == 'remove'], [target['key']])
        garage._view(fl.Save(out).text(money.SEC_INV))
        self.assertEqual(garage.apply(out, {'remove': [target['key']]}), (out, []))   # idempotent

    def test_add_then_remove_restores_the_inventory_and_records(self):
        # self.model is garage_seen, so auto now writes no record (the game rebuilds the car); ask for the donor record
        # explicitly so this still exercises the record round trip -- add writes the record, remove takes it back out
        addout, _ = garage.apply(self.b, {'add': [{'model': self.model, 'record': 'donor'}]})
        added = [v['key'] for v in garage.read(addout)['vehicles'] if v['key'] not in [x['key'] for x in self.r['vehicles']]]
        self.assertEqual(len(added), 1)
        rmout, _ = garage.apply(addout, {'remove': [added[0]]})
        a, c = sections(self.b), sections(rmout)
        self.assertEqual(a[money.SEC_INV], c[money.SEC_INV])         # the inventory returns to the exact bytes
        self.assertEqual(a[garage.SEC_VEH], c[garage.SEC_VEH])       # and so do the records

    def test_replace_puts_the_model_in_the_freed_spot(self):
        target = self.gar[0]
        out, log = garage.apply(self.b, {'replace': [{'key': target['key'], 'model': self.model}]})
        r2 = garage.read(out)
        self.assertNotIn(target['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']))   # one out, one in
        new = [v for v in r2['vehicles'] if v['model'] == self.model and v['spotId'] == target['spotId']]
        self.assertTrue(new, 'the replacement should stand in the freed spot')
        self.assertEqual([x.get('step') for x in log if x.get('step') in ('remove', 'vehicle')], ['remove', 'vehicle'])
        garage._view(fl.Save(out).text(money.SEC_INV))


if __name__ == '__main__':
    unittest.main()
