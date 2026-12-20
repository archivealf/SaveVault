"""Experimental vehicle upgrades in the Garage (engine/garage.py): tag-1 record word list helpers,
reading upgrade state on parked cars, adding turbo/transmission/nitrous (both inventory child rows and
record words), combining a plate edit and upgrades on the same car, refusals and idempotency.
Synthetic saves only."""
import pathlib
import struct
import sys
import unittest
import zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import test_garage_plates as gp
import copyedits
import featurelib as fl
import garage
import garagedata as gd
import money

M32 = 0xffffffff
PREFIX = 0x1122334400000000


def _col(content, vals):
    return {'$content': content, '$data': list(vals)}


def _make_garage_save(cars_spec):
    """Build a minimal synthetic JSAV save with one 3-spot garage holding cars_spec.

    Each entry in cars_spec is a dict:
      model: str (e.g. 'chavosxs')
      spot: int (0..2)
      key: int (SaveKey / record id)
      plate: bytes (8 bytes, default b'EN4  76T')
      street: bool (default False)
      words: tuple of u32 (default (0x11111111, 0x22222222))
      kids: list of (slot_hash, item_hash) direct children under the vehicle
      signed_crc: bool (write CRC as signed int32)
    """
    # Pick one 2-spot garage and one 1-spot garage from garagedata.PROPERTIES (3 spots total)
    prop2 = next(p for p in garage.PROPERTIES.values()
                 if p['kind'] == 'garage' and len(p['containers']) == 1 and p['containers'][0][3] == garage.J('garage_02'))
    prop1 = next(p for p in garage.PROPERTIES.values()
                 if p['kind'] == 'garage' and len(p['containers']) == 1 and p['containers'][0][3] == garage.J('garage_01'))

    main_rows = []
    veh_rows = []
    parents = []
    items = []

    def p_idx(pg):
        if pg not in parents:
            parents.append(pg)
        return parents.index(pg)

    def add_main(guid, pg, item, slot, qty=1, eq=False):
        idx = len(main_rows)
        main_rows.append((guid, p_idx(pg), item & M32, slot & M32, qty, eq))
        items.append((idx << 4) | 1)

    def add_veh(guid, pg, item, slot, park, serial, key, bits, pid):
        idx = len(veh_rows)
        veh_rows.append((guid, p_idx(pg), item & M32, slot & M32, 1, False,
                         0, garage._s32(park), garage._s32(serial), 0, 0, garage._s32(key),
                         bits, 0, garage._s32(pid), 0, 0, True, 0))
        items.append((idx << 4) | 2)

    g_root = PREFIX | 1
    g_prop_store = PREFIX | 2
    g_impound = PREFIX | 3
    g_excl = PREFIX | 4

    add_main(g_root, g_root, garage.J('character'), garage.J('slotid_root'))
    add_main(g_prop_store, g_root, garage.PROPERTY_STORAGE, garage.J('slotid_storage'))
    add_main(g_impound, g_root, garage.IMPOUND_STORAGE, garage.J('slotid_storage'))
    add_main(g_excl, g_root, garage.EXCLUSIVE, garage.J('slotid_storage'))

    def mount_prop(p, base):
        ci, cs, co, gi, go = p['containers'][0]
        gp_id, gc_id, gg_id = PREFIX | base, PREFIX | (base + co), PREFIX | (base + go)
        add_main(gp_id, g_prop_store, p['id'], garage.S_PROPERTY)
        add_main(gc_id, gp_id, ci, cs)
        add_main(gg_id, gc_id, gi, garage.S_GARAGE)
        return gg_id, p['id']

    g_gar2, pid2 = mount_prop(prop2, 10)
    g_gar1, pid1 = mount_prop(prop1, 20)
    spot_map = {0: (g_gar2, pid2, 0), 1: (g_gar2, pid2, 1), 2: (g_gar1, pid1, 0)}

    recs = []
    next_g = 100
    for i, c in enumerate(cars_spec):
        m = next(x for x in garage.MODELS.values() if x['name'] == c['model'])
        vg = PREFIX | next_g
        next_g += 1
        gar_guid, pid, k_spot = spot_map[c['spot']]
        spot_h = garage.SPOT[k_spot]
        key = c['key']
        add_veh(vg, gar_guid, m['item'], spot_h, spot_h, 0x5000 + i, key, garage.PARKED_BITS if key else 0, pid)
        for sl, it in c.get('kids', ()):
            kg = PREFIX | next_g
            next_g += 1
            add_main(kg, vg, it, sl, qty=1, eq=False)
        if key:
            raw = gp.record(plate=c.get('plate', b'EN4  76T'), street=c.get('street', False),
                            words=c.get('words', (0x11111111, 0x22222222)), spec=c['model'])
            crc = zlib.crc32(raw) & M32
            if c.get('signed_crc'):
                crc = garage._s32(crc)
            recs.append((key, crc, raw))

    main_obj = {
        garage.G: _col('int64_array', [r[0] for r in main_rows]),
        garage.P: _col('int_array', [r[1] for r in main_rows]),
        garage.I: _col('uint_array', [r[2] for r in main_rows]),
        garage.S: _col('uint_array', [r[3] for r in main_rows]),
        garage.Q: _col('int_array', [r[4] for r in main_rows]),
        garage.F: [r[5] for r in main_rows],
    }
    veh_types = ('int64_array', 'int_array', 'uint_array', 'uint_array', 'int_array', None,
                 'int_array', 'int_array', 'int_array', 'int_array', 'int_array', 'int_array',
                 'uint_array', 'int_array', 'int_array', 'int_array', 'int_array', None, 'int_array')
    veh_obj = {}
    for ci, col_key in enumerate(garage.VEH_COLUMNS):
        vals = [r[ci] for r in veh_rows]
        veh_obj[col_key] = vals if veh_types[ci] is None else _col(veh_types[ci], vals)

    empty_sub = {k: ([] if k == garage.F else _col('int_array', [])) for k in garage.MAIN_COLUMNS}
    inv0 = {
        garage.K_INV_ID: garage.LUCIA,
        money.K_MAIN: main_obj,
        garage.K_VEH: veh_obj,
        money.K_SUBLISTS[1]: dict(empty_sub),
        money.K_SUBLISTS[2]: dict(empty_sub),
        money.K_SUBLISTS[3]: dict(empty_sub),
        money.K_ITEMS: _col('int_array', items),
        money.K_PARENTS: _col('int64_array', parents),
    }
    sec_inv = synth.code_section(money.SEC_INV, {garage.K_INVS: [inv0]})
    sec_veh = gp.section(recs)
    sec_stats = synth.stats_section([('int32', 'propertiesowned', 0, fl.STORY, 1)])
    return synth.container([(money.SEC_INV, sec_inv), (garage.SEC_VEH, sec_veh), (fl.STATS, sec_stats)])


class RecordWords(unittest.TestCase):
    def test_append_words_updates_lengths_plate_offset_and_crc(self):
        raw = gp.record(plate=b'EN4  76T', words=(0x11111111, 0x22222222), spec='chavosxs')
        self.assertEqual(garage.record_words(raw), (0x11111111, 0x22222222))
        add = [garage.UPGRADES['turbo']['word'], garage.UPGRADES['nitrous']['word']]
        new_raw, crc = garage.record_add_words(raw, add)
        self.assertEqual(len(new_raw), len(raw) + 8)
        self.assertEqual(struct.unpack_from('<I', new_raw, 0)[0], len(new_raw))
        self.assertEqual(struct.unpack_from('<IIII', new_raw, 26), (1, 4 * 4 + 4, 0, 4))
        self.assertEqual(garage.record_words(new_raw), (0x11111111, 0x22222222, add[0], add[1]))
        self.assertEqual(garage.record_plate(new_raw), ('garage', 62 + 8, b'EN4  76T'))
        self.assertEqual(crc, zlib.crc32(new_raw) & M32)
        # Adding the same words again is a no-op
        same, same_crc = garage.record_add_words(new_raw, add)
        self.assertEqual(same, new_raw)
        self.assertEqual(same_crc, crc)

    def test_bad_tlv1_is_rejected(self):
        raw = bytearray(gp.record())
        struct.pack_into('<I', raw, 26, 2)  # wrong tag for word stream
        self.assertIsNone(garage.record_words(bytes(raw)))
        with self.assertRaises(fl.FeatureError) as e:
            garage.record_add_words(bytes(raw), [0x587b20f4])
        self.assertEqual(str(e.exception), 'verify_failed')

    def test_donors_match_known_upgrade_words(self):
        donors = list(gd.DONORS.values()) + [e['donor'] for e in gd.EDITION_CARS.values() if e['donor']]
        for d in donors:
            raw = bytes.fromhex(d['hex'])
            words = garage.record_words(raw)
            self.assertIsNotNone(words)
            self.assertEqual(len(words), d['words'])
            wset = set(words)
            if 'nitrous' in d['upgrades']:
                self.assertIn(garage.UPGRADES['nitrous']['word'], wset)
            if '03b0dbd7' in d['upgrades']:
                self.assertIn(garage.UPGRADES['turbo']['word'], wset)
            if '20d4dd0a' in d['upgrades']:
                self.assertIn(garage.UPGRADES['transmission']['word'], wset)


class GarageUpgrades(unittest.TestCase):
    def test_read_classifies_installed_blocked_placeholder_and_street(self):
        b = _make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'plate': b'BOB  RU ',
             'words': (0x11111111, garage.UPGRADES['nitrous']['word']),
             'kids': [(garage.J('slotid_vmod_chavosxs_base_boost'), garage.UPGRADES['nitrous']['item']),
                      (garage.J('slotid_vmod_chavosxs_base_induction'), 0xdeadbeef)]},
            {'model': 'tulip', 'spot': 1, 'key': 0x1002, 'plate': b'EN4  76T', 'street': True},
            {'model': 'comet7', 'spot': 2, 'key': 0x1003, 'plate': b'AR2  28X'},
        ])
        r = garage.read(b)
        self.assertEqual(r['upgrades']['supported'], ['turbo', 'transmission', 'nitrous'])
        self.assertTrue(r['upgrades']['experimental'])
        self.assertTrue(r['upgrades']['tested'])

        by_key = {v['key']: v for v in r['vehicles']}
        # Placeholder plate: since 1.51.0 its plate can be set too (not PS5-tested), and upgrades as before
        c0 = by_key['00001001']
        self.assertTrue(c0['plateEdit'])
        self.assertFalse(c0['plateTested'])
        self.assertEqual((c0['plateWhy'], c0['plateState'], c0['plate']), ('no_plate', 'placeholder', None))
        self.assertTrue(c0['upgradeEdit'])
        self.assertEqual(c0['upgrades'], {'installed': ['nitrous'], 'canAdd': ['transmission'], 'blocked': ['turbo']})

        # Street record blocks upgrades; its plate is shown and can be changed (1.51.0, not PS5-tested)
        c1 = by_key['00001002']
        self.assertEqual((c1['plate'], c1['plateEdit'], c1['plateTested']), ('EN4  76T', True, False))
        self.assertFalse(c1['upgradeEdit'])
        self.assertEqual(c1['upgradeWhy'], 'street_record')
        self.assertIsNone(c1['upgrades'])

        # Stock garage car can take all three
        c2 = by_key['00001003']
        self.assertTrue(c2['upgradeEdit'])
        self.assertEqual(c2['upgrades'], {'installed': [], 'canAdd': ['turbo', 'transmission', 'nitrous'], 'blocked': []})

    def test_apply_upgrades_and_plate_together_and_idempotent(self):
        b = _make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x2001, 'plate': b'EN4  76T', 'signed_crc': True},
            {'model': 'tulip', 'spot': 1, 'key': 0x2002, 'plate': b'AR2  28X'},
        ])
        choice = {
            'plates': [{'key': '00002001', 'from': 'EN4  76T', 'to': 'LUC IA1'}],
            'upgrades': [
                {'key': '00002001', 'add': ['turbo', 'transmission', 'nitrous']},
                {'key': '00002002', 'add': ['nitrous']},
            ],
        }
        out, log = garage.apply(b, choice)
        steps = [e['step'] for e in log]
        self.assertIn('plate', steps)
        self.assertEqual(steps.count('upgrade'), 2)

        r = garage.read(out)
        by_key = {v['key']: v for v in r['vehicles']}
        self.assertEqual(by_key['00002001']['plate'], 'LUC  IA1')
        self.assertEqual(by_key['00002001']['upgrades']['installed'], ['turbo', 'transmission', 'nitrous'])
        self.assertEqual(by_key['00002001']['upgrades']['canAdd'], [])
        self.assertEqual(by_key['00002002']['upgrades']['installed'], ['nitrous'])
        self.assertEqual(by_key['00002002']['upgrades']['canAdd'], ['turbo', 'transmission'])

        # Check inventory child rows and vehicle record words directly
        s = fl.Save(out)
        v = garage._view(s.text(money.SEC_INV))
        chavos = next(row for row in v['vehicles'] if (row['cols'][garage.V_KEY] & M32) == 0x2001)
        kids = {(row['slot'], row['item'], row['qty'], row['eq']) for row in v['rows'] if row['parent_guid'] == chavos['guid']}
        for uid in garage.UPGRADE_ORDER:
            u = garage.UPGRADES[uid]
            self.assertIn((garage.J(f'slotid_vmod_chavosxs_base_{u["slot"]}'), u['item'], 1, False), kids)

        # Signed CRC stayed signed
        recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        rec0 = next(x for x in recs if (x[garage.K_REC_ID] & M32) == 0x2001)
        raw0 = bytes(rec0[garage.K_REC_BYTES]['$data'])
        self.assertEqual(rec0[garage.K_REC_CRC] & M32, zlib.crc32(raw0) & M32)

        # Re-applying the same upgrades changes nothing
        out2, log2 = garage.apply(out, {'upgrades': choice['upgrades']})
        self.assertEqual(out2, out)
        self.assertEqual(log2, [])

    def test_refusals_and_copyedits(self):
        b = _make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x3001,
             'kids': [(garage.J('slotid_vmod_chavosxs_base_boost'), 0xdeadbeef)]},
            {'model': 'tulip', 'spot': 1, 'key': 0x3002, 'street': True},
        ])
        for bad_name in ('engine', 'brakes', 'suspension', 'armour', 'kers'):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(b, {'upgrades': [{'key': '00003001', 'add': [bad_name]}]})
            self.assertEqual(str(e.exception), 'not_supported_yet')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'add': [{'model': '16186345', 'upgrades': ['nitrous']}]})
        self.assertEqual(str(e.exception), 'not_supported_yet')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'upgrades': [{'key': '00003001', 'add': ['wings']}]})
        self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'upgrades': [{'key': '00003001', 'add': ['nitrous']}]})
        self.assertEqual(str(e.exception), 'slot_in_use')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'upgrades': [{'key': '00003002', 'add': ['nitrous']}]})
        self.assertEqual(str(e.exception), 'read_only')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'upgrades': [{'key': '00009999', 'add': ['nitrous']}]})
        self.assertEqual(str(e.exception), 'stale_item')

        # copyedits counts parked-car upgrades but doesn't copy them to another save (like plates)
        edits = {'garage': {'upgrades': [{'key': '00003001', 'add': ['turbo', 'transmission']}]}}
        self.assertEqual(copyedits.count(edits), 2)
        skipped = []
        self.assertEqual(copyedits._garage(b, edits['garage'], skipped), {})

    def test_installed_parts_and_upgrade_metadata(self):
        b = _make_garage_save([
            {'model': 'ganado', 'spot': 0, 'key': 0x4001, 'plate': b'EN4  76T',
             'words': (0x11111111, garage.UPGRADES['turbo']['word']),
             'kids': [
                 (garage.S_TRUNK, garage.TRUNK_ITEM[4]),
                 (garage.S_REGISTRATION, 0x11111111),
                 (garage.J('slotid_vmod_ganado_base_induction'), garage.UPGRADES['turbo']['item']),
                 (garage.J('slotid_vmod_ganado_base_exhaust'), 0x8b6e3a02),
                 (garage.J('slotid_vmod_ganado_base_spoiler'), 0xbc77d50a),
                 (garage.J('slotid_vmod_ganado_base_manufacturer_window_tints'), 0x12345678),
                 (garage.J('slotid_vmod_ganado_base_rims'), 0xd9c6cd24),
                 (0xdeadbeef, 0x22222222),  # unknown slot ignored
             ]},
            {'model': 'comet7', 'spot': 1, 'key': 0x4002, 'plate': b'AR2  28X'},
        ])
        r = garage.read(b)
        for item in r['upgrades']['items']:
            self.assertIn('category', item)
            self.assertTrue(item['detail'])
        by_key = {v['key']: v for v in r['vehicles']}
        # Excludes trunk, registration, unknown slots, and writable upgrade slots (induction/turbo)
        self.assertEqual(by_key['00004001']['installedParts'], ['Exhaust', 'Spoiler', 'Window tint', 'Rims'])
        self.assertEqual(by_key['00004002']['installedParts'], [])


if __name__ == '__main__':
    unittest.main()
