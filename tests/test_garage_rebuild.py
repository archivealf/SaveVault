"""Garage vehicle spawn completeness, registration, wear rows and gating (engine/garage.py + engine/garagestock.py).

Part 1 (gate): a per-car add of a non-edition "garage_unseen" model -- aircraft, boats, trains, military, emergency,
industrial, off-road -- is refused with model_not_garageable unless the request carries experimental: true.
garage_seen models stay freely addable, edition cars keep their own path, and the curated SPECIAL_VEHICLES
(Rhino/Pumper/Stockade) stay exempt (their own opt-in section).

Part 2 (wear rows and stock records; since 1.44.2 written the game's way, RED TAG in garage.py's notes):
- Four-wheeled civilian road vehicles added to a garage receive the 5 base wear rows (bodywork, engine, interior,
  wheels, tires, eq=False); no added car gets a registration row any more (the game writes one only under the three
  edition cars, and its own registration of a car adds none), so a motorcycle or a bicycle gets no row at all.
- For record: 'auto', a garage_seen civilian model resolves to 'donor' whenever a verified stock build
  (garagestock.STOCK) or donor record (garagedata.DONORS) exists, writing a complete garage-form vehicle record
  (wheels, tyres, doors, bodywork) with VehicleBitSets 32 (PARKED_BITS, never the tag bit 0x10), a serial of its own
  (never the configuration hash) and a nonzero record number in bytes 24-25; the remaining models without a build
  (e.g. Jugular) fall back to 'none' (SaveKey 0, VehicleBitSets 0) with the wear rows -- written only with
  experimental: true (no_parts_record; see test_garage_85_jugular.py). Explicit 'donor' / 'none', edition cars, and
  SPECIAL_VEHICLES keep their paths.

Synthetic saves for the mechanics and refusals; the real decrypted save (when present) for the whole-save add/replace."""
import os
import pathlib
import struct
import sys
import unittest
import zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import featurelib as fl
import garage
import garagedata as gd
import garagestock as gs
import money

M32 = 0xffffffff
REAL = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_sce_sdmemory/memory.dat'

# Catalogue picks by tag; the hashes are fixed so each test's intent is explicit (verified against garagedata.MODELS).
GS_DONOR = 0x08852855      # Baller: garage_seen WITH both a native stock build and a clean donor
GS_NATIVE = 0xce0b9f22     # Landstalker XL: garage_seen with PS5-verified native stock build (trunk=None)
GS_SHARED = 0x36f2d2cf     # '19 Buffalo (buffalo6): garage_seen covered by Neon Tide shared stock build
GS_NODONOR = 0xf38c4245    # Jugular: garage_seen with NO stock build or donor; 1.54.0: the game's configuration (gamedata)
GS_MOTO = 0x00abb0c0       # Carbon RS: garage_seen motorcycle (registration only, no 4-wheel wear rows)
GS_BIKE = 0x43779c54       # BMX: garage_seen bicycle (VC_CYCLE: no registration or wear rows)
GU_SPECIAL = 0x2ea68690    # Rhino Tank: garage_unseen, a curated SPECIAL vehicle (the PS5-confirmed donor route)
GU_PLAIN = next((m[1] for m in gd.MODELS                       # a garage_unseen model that is neither SPECIAL nor has a build
                 if m[6] == 'garage_unseen' and m[1] not in garage.SPECIAL_VEHICLES
                 and m[1] not in gd.DONORS and m[1] not in gs.STOCK), None)


def records(b):
    recs = fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    return ['%08x' % (r[garage.K_REC_ID] & M32) for r in recs]


def sections(b):
    ents, secs, _, _, _ = money._load(b)
    return {e[0]: s for e, s in zip(ents, secs)}


def _add_rows(base, model_hex, record=None, experimental=False, plate=None):
    """Plan + build + write one add into base's inventory and Vehicles section by the low-level path (so no
    vehicles-compendium section is needed), then re-parse.
    Returns (resolved record mode, new save bytes, number of vehicle records built, new vehicle view row, child rows)."""
    s = fl.Save(base)
    t = s.text(money.SEC_INV)
    v = garage._view(t)
    ctx = garage._context(s, v)
    before = {r['guid'] for r in v['vehicles']}
    add = {'model': model_hex}
    if record:
        add['record'] = record
    if plate:
        add['plate'] = plate
    choice = {'add': [add]}
    if experimental:
        choice['experimental'] = True
    req = garage._choice(choice)
    gives, adds = garage._plan(req, v, ctx)
    rows, recs, objects = garage._build(v, ctx, gives, adds)
    t2, *_ = garage._write_inventory(t, v, rows)
    s.set_text(money.SEC_INV, t2)
    if recs:
        vt = s.text(garage.SEC_VEH)
        old_recs = fl.payload(vt, garage.SEC_VEH)[garage.K_RECORDS]
        footer = garage._record_footer(old_recs)
        s.set_text(garage.SEC_VEH, garage._write_records(vt, recs, footer=footer))
    out = s.build()
    v2 = garage._view(fl.Save(out).text(money.SEC_INV))
    nv = next(r for r in v2['vehicles'] if r['guid'] not in before)
    kids = [r for r in v2['rows'] if r['parent_guid'] == nv['guid']]
    return adds[0]['mode'], out, len(recs), nv, kids


class RecordMode(unittest.TestCase):
    """_record_mode: 'auto' chooses stock/donor records when available, and explicit records are untouched."""
    def mode(self, mh, rec='auto', ed=False):
        return garage._record_mode({'model': mh, 'edition': ed, 'record': rec, 'spot': None, 'plate': None})

    def test_garage_seen_auto_uses_stock_or_donor_when_available(self):
        self.assertEqual(self.mode(GS_DONOR), 'donor')
        self.assertEqual(self.mode(GS_NATIVE), 'donor')
        self.assertEqual(self.mode(GS_SHARED), 'donor')
        self.assertEqual(self.mode(GS_NODONOR), 'donor')           # GAME VARIANTS: its game data build (1.54.0)
        for m in gd.MODELS:
            if m[6] == 'garage_seen':
                want = 'donor' if garage._donor(m[1], False) is not None else 'none'
                self.assertEqual(self.mode(m[1]), want, '%08x' % m[1])

    def test_garage_unseen_edition_and_special_auto(self):
        self.assertEqual(self.mode(GU_SPECIAL), 'donor')          # Rhino keeps its garagedata donor route
        self.assertIs(garage._donor(GU_SPECIAL, False), gd.DONORS[GU_SPECIAL])
        for m in gd.MODELS:
            if m[6] == 'garage_unseen':
                d = garage._donor(m[1], False)
                want = 'donor' if d is not None and (d.get('source') == 'native' or not d['upgrades']) else 'none'
                self.assertEqual(self.mode(m[1]), want, '%08x' % m[1])
        for name in gd.EDITION_CARS:                              # edition cars: delivered by the game, so none
            self.assertEqual(self.mode(garage.J(name), 'auto', True), 'none')

    def test_explicit_record_is_honoured_both_ways(self):
        self.assertEqual(self.mode(GS_DONOR, 'donor'), 'donor')
        self.assertEqual(self.mode(GS_DONOR, 'none'), 'none')
        self.assertEqual(self.mode(GS_NATIVE, 'none'), 'none')
        self.assertEqual(self.mode(GU_SPECIAL, 'donor'), 'donor')
        self.assertEqual(self.mode(GS_NODONOR, 'donor'), 'donor')  # its game data build (1.54.0)
        self.assertEqual(self.mode(GS_NODONOR, 'none'), 'none')


@unittest.skipUnless(GU_PLAIN is not None, 'no non-special garage_unseen model without a build in the catalogue')
class Gate(unittest.TestCase):
    """Part 1: the per-car add refuses garage_unseen (non-special) without experimental; the others are untouched."""
    def save(self):
        return tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])   # spots 1 & 2 free

    def test_garage_unseen_refused_without_experimental(self):
        b = self.save()
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'add': [{'model': '%08x' % GU_PLAIN}]})
        self.assertEqual(str(e.exception), 'model_not_garageable')
        with self.assertRaises(fl.FeatureError) as e:             # the refusal lives in validation (_choice)
            garage._choice({'add': [{'model': '%08x' % GU_PLAIN}]})
        self.assertEqual(str(e.exception), 'model_not_garageable')

    def test_garage_unseen_allowed_with_experimental(self):
        req = garage._choice({'add': [{'model': '%08x' % GU_PLAIN}], 'experimental': True})
        self.assertEqual([a['model'] for a in req['add']], [GU_PLAIN])

    def test_garage_seen_is_freely_addable(self):
        req = garage._choice({'add': [{'model': '%08x' % GS_DONOR}]})          # no experimental needed
        self.assertEqual([a['model'] for a in req['add']], [GS_DONOR])

    def test_special_vehicles_are_exempt(self):
        req = garage._choice({'add': [{'model': '%08x' % GU_SPECIAL}]})        # Rhino: garage_unseen but curated -> no gate
        self.assertEqual([a['model'] for a in req['add']], [GU_SPECIAL])

    def test_edition_add_is_not_gated(self):
        name = next(iter(gd.EDITION_CARS))
        req = garage._choice({'add': [{'model': '%08x' % garage.J(name), 'edition': True}]})
        self.assertTrue(req['add'][0]['edition'])


class BuildShape(unittest.TestCase):
    """Part 2 at the inventory & record level: base wear rows, VehicleBitSets 32, own serials and numbered records."""
    def setUp(self):
        self.base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])

    def test_garage_seen_with_build_writes_record_wear_and_bits_32(self):
        configs = {d['config'] & M32 for d in gs.STOCK.values()}
        for mh in (GS_DONOR, GS_NATIVE, GS_SHARED):
            mode, out, nrec, nv, kids = _add_rows(self.base, '%08x' % mh)
            self.assertEqual(mode, 'donor', '%08x' % mh)
            self.assertEqual(nrec, 1, '%08x' % mh)
            key = nv['cols'][garage.V_KEY] & M32
            self.assertNotEqual(key, 0)
            self.assertEqual(nv['cols'][garage.V_BITS], garage.PARKED_BITS)
            self.assertFalse(nv['cols'][garage.V_BITS] & garage.TAG_BIT)
            stock = gs.STOCK[mh]
            self.assertNotIn(nv['cols'][garage.V_SERIAL] & M32, configs)       # no game row uses a configuration hash
            self.assertEqual(nv['cols'][garage.V_PRESET] & M32, stock['preset'])
            nums = garage._record_numbers(fl.Save(out))
            self.assertNotEqual(nums[key], 0)                                   # every game record has a number there
            # no registration row; the 5 base wear rows (eq=False)
            kid_map = {r['slot']: (r['item'], r['qty'], r['eq']) for r in kids}
            self.assertNotIn(garage.S_REGISTRATION, kid_map)
            mname = garage.MODELS[mh]['name']
            for kind, item in garage.WEAR_ROWS:
                slot = garage.J('slotid_vmod_%s_base_wear_%s' % (mname, kind))
                self.assertEqual(kid_map.get(slot), (item, 1, False))

    def test_garage_seen_without_build_and_explicit_none_get_wear_rows(self):
        # a car without a record is experimental-only since the Jugular report (no_parts_record, test_garage_85_jugular)
        for mh, rec in ((GS_NODONOR, 'none'), (GS_DONOR, 'none')):
            mode, _out, nrec, nv, kids = _add_rows(self.base, '%08x' % mh, record=rec, experimental=True)
            self.assertEqual(mode, 'none', '%08x' % mh)
            self.assertEqual(nrec, 0, '%08x' % mh)
            self.assertEqual(nv['cols'][garage.V_KEY] & M32, 0)
            self.assertEqual(nv['cols'][garage.V_BITS], 0)
            kid_map = {r['slot']: (r['item'], r['qty'], r['eq']) for r in kids}
            self.assertNotIn(garage.S_REGISTRATION, kid_map)
            mname = garage.MODELS[mh]['name']
            for kind, item in garage.WEAR_ROWS:
                slot = garage.J('slotid_vmod_%s_base_wear_%s' % (mname, kind))
                self.assertEqual(kid_map.get(slot), (item, 1, False))

    def test_motorcycle_and_bicycle_get_no_rows(self):
        mode, _out, nrec, nv, kids = _add_rows(self.base, '%08x' % GS_MOTO)
        self.assertEqual(mode, 'donor')
        self.assertEqual(nrec, 1)
        self.assertEqual(kids, [])                                              # no registration row (RED TAG)

        _mode2, _out2, _nrec2, _nv2, kids2 = _add_rows(self.base, '%08x' % GS_BIKE)
        self.assertEqual(kids2, [])

    def test_duplicate_model_add_gets_distinct_serial(self):
        _, out1, _, nv1, _ = _add_rows(self.base, '%08x' % GS_NATIVE)
        # Add a second Landstalker XL into spot 2 (specifying spot explicitly so _plan doesn't dedupe)
        s = fl.Save(out1)
        t = s.text(money.SEC_INV)
        v = garage._view(t)
        ctx = garage._context(s, v)
        free_spot = next(sp['id'] for sp in garage.read(out1)['spots'] if sp['free'])
        req = garage._choice({'add': [{'model': '%08x' % GS_NATIVE, 'spot': free_spot}]})
        gives, adds = garage._plan(req, v, ctx)
        rows, _recs, _objs = garage._build(v, ctx, gives, adds)
        nv2 = next(r for r in rows if r['list'] == 2)
        self.assertNotEqual(nv1['cols'][garage.V_SERIAL] & M32, gs.STOCK[GS_NATIVE]['config'])
        self.assertNotEqual(nv2[garage.V_SERIAL] & M32, gs.STOCK[GS_NATIVE]['config'])
        self.assertNotEqual(nv2[garage.V_SERIAL] & M32, nv1['cols'][garage.V_SERIAL] & M32)

    def test_stock_car_supports_plate_edit_upgrades_and_exact_remove_round_trip(self):
        mode, added_save, nrec, nv, _kids = _add_rows(self.base, '%08x' % GS_NATIVE)
        self.assertEqual((mode, nrec), ('donor', 1))
        new_key = '%08x' % (nv['cols'][garage.V_KEY] & M32)

        # read() sees the added stock car with a valid garage-form record, editable plate and editable upgrades
        r = garage.read(added_save)
        car = next(c for c in r['vehicles'] if c['key'] == new_key)
        self.assertTrue(car['record'])
        self.assertEqual(car['plate'], garage.DONOR_PLATE)
        self.assertTrue(car['plateEdit'])
        self.assertTrue(car['upgradeEdit'])
        self.assertIn('turbo', car['upgrades']['canAdd'])
        self.assertIn('transmission', car['upgrades']['canAdd'])

        # Plate edit + upgrades apply cleanly to the added stock car
        modded, _ = garage.apply(added_save, {
            'plates': [{'key': new_key, 'from': garage.DONOR_PLATE, 'to': 'VIC 001'}],
            'upgrades': [{'key': new_key, 'add': ['turbo', 'transmission']}],
        })
        car2 = next(c for c in garage.read(modded)['vehicles'] if c['key'] == new_key)
        self.assertEqual(car2['plate'], 'VIC  001')
        self.assertIn('turbo', car2['upgrades']['installed'])
        self.assertIn('transmission', car2['upgrades']['installed'])

        # Removing the added (and upgraded) car restores BOTH SEC_INV and SEC_VEH byte-for-byte
        removed, _ = garage.apply(modded, {'remove': [new_key]})
        a, c = sections(self.base), sections(removed)
        self.assertEqual(a[money.SEC_INV], c[money.SEC_INV])
        self.assertEqual(a[garage.SEC_VEH], c[garage.SEC_VEH])


class StockCatalog(unittest.TestCase):
    """Every entry in garagestock.STOCK builds a valid, clean garage-form vehicle record."""
    def test_every_stock_entry_is_valid_and_clean(self):
        self.assertGreaterEqual(len(gs.STOCK), 200)
        for mh, entry in gs.STOCK.items():
            entry = garage._tracker_free(entry)                 # the build as Save Garage writes it (TRACKERS)
            self.assertIn(mh, garage.MODELS, '%08x' % mh)
            m = garage.MODELS[mh]
            self.assertTrue(m['name'], '%08x' % mh)
            self.assertEqual(entry['spec'], garage.J(m['name'] + '_base_spec'), m['name'])
            raw, crc = garage._stock_record_raw(entry, footer=0x12345678)
            self.assertEqual(len(raw), entry['bytes'], m['name'])
            self.assertEqual(crc, zlib.crc32(raw) & M32, m['name'])
            self.assertEqual(struct.unpack_from('<I', raw, len(raw) - 8)[0], 0x12345678, m['name'])
            words = garage.record_words(raw)
            self.assertEqual(len(words), entry['words'], m['name'])
            self.assertFalse(set(words) & garage.OMITTED_PARTS, m['name'])
            form, _off, plate = garage.record_plate(raw)
            self.assertEqual((form, plate), ('garage', garage.DONOR_BYTES), m['name'])
            # Custom plate + upgrade append work on stock records
            raw2, crc2 = garage._stock_record_raw(entry, plate=garage.plate_bytes('LUC 123'))
            self.assertEqual(garage.record_plate(raw2)[2], b'LUC  123')
            self.assertEqual(crc2, zlib.crc32(raw2) & M32)


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class RealSave(unittest.TestCase):
    """Whole-save add/replace on one of the owner's decrypted saves (every section present)."""
    def setUp(self):
        self.b = open(REAL, 'rb').read()
        self.r = garage.read(self.b)
        self.model = next(c['model'] for c in self.r['catalogue']
                          if not c['owned'] and c['tag'] == 'garage_seen' and c['donor'])
        self.gar = [v for v in self.r['vehicles'] if v['where'] == 'garage' and v['key']]

    def test_garage_seen_add_writes_complete_record_and_registration(self):
        out, _ = garage.apply(self.b, {'add': [{'model': self.model}]})
        self.assertEqual(len(records(out)), len(records(self.b)) + 1)
        new = [v for v in garage.read(out)['vehicles'] if v['model'] == self.model]
        self.assertEqual(len(new), 1)
        self.assertTrue(new[0]['record'] and new[0]['key'])

    def test_explicit_none_add_still_writes_no_record(self):
        # experimental-only since the Jugular report: refused without it, written as asked with it (a model that has a
        # record asked for without one is no_record_asked since 1.56.0, GitHub #196)
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'add': [{'model': self.model, 'record': 'none'}]})
        self.assertEqual(str(e.exception), 'no_record_asked')
        out, _ = garage.apply(self.b, {'add': [{'model': self.model, 'record': 'none'}], 'experimental': True})
        self.assertEqual(records(out), records(self.b))
        new = [v for v in garage.read(out)['vehicles'] if v['model'] == self.model]
        self.assertEqual(len(new), 1)
        self.assertFalse(new[0]['record'])
        self.assertIsNone(new[0]['key'])

    def test_replace_with_a_garage_seen_car_writes_complete_record(self):
        target = self.gar[0]
        out, _ = garage.apply(self.b, {'replace': [{'key': target['key'], 'model': self.model}]})
        r2 = garage.read(out)
        self.assertNotIn(target['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']))          # one out, one in
        new = [v for v in r2['vehicles'] if v['model'] == self.model and v['spotId'] == target['spotId']]
        self.assertTrue(new, 'the replacement stands in the freed spot')
        self.assertTrue(new[0]['record'] and new[0]['key'])
        self.assertNotIn(target['key'], records(out))
        self.assertEqual(len(records(out)), len(records(self.b)))               # one record out, one new stock record in

    @unittest.skipUnless(GU_PLAIN is not None, 'no suitable garage_unseen model')
    def test_garage_unseen_refused_then_allowed_with_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'add': [{'model': '%08x' % GU_PLAIN}]})
        self.assertEqual(str(e.exception), 'model_not_garageable')
        out, _ = garage.apply(self.b, {'add': [{'model': '%08x' % GU_PLAIN}], 'experimental': True})
        self.assertTrue([v for v in garage.read(out)['vehicles'] if v['model'] == '%08x' % GU_PLAIN])

    def test_special_add_keeps_its_donor_record(self):             # regression: the Rhino route is unchanged
        if '%08x' % GU_SPECIAL not in [c['model'] for c in self.r['catalogue'] if c['special']]:
            self.skipTest('the Rhino has no donor in this save')
        out, _ = garage.apply(self.b, {'add': [{'model': '%08x' % GU_SPECIAL}]})   # SPECIAL: exempt, auto -> donor
        self.assertEqual(len(records(out)), len(records(self.b)) + 1)
        new = [v for v in garage.read(out)['vehicles'] if v['model'] == '%08x' % GU_SPECIAL]
        self.assertTrue(new and new[0]['record'])


if __name__ == '__main__':
    unittest.main()
