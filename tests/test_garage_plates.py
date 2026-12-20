"""Plates in the Garage (engine/garage.py; built on NexusRisen's pull request #38 and HelloMoon-1's pull request #41):
the record layout every game-written record has, the plate TLV and its two forms, the placeholder the game writes when
it holds no plate, the plates a player may write and how they are laid out (two halves of up to 3 either side of the
state emblem, a short half padded at its end, as the game writes its plates), the refusals, Save Garage's own plate
SAV  GAR on a donor record and another plate instead, and the in-place change of a record's plate and CRC-32.
Synthetic records only: the real saves are checked by the dev test."""
import json
import pathlib
import struct
import sys
import zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import garage
import garagedata as gd
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

M32 = 0xffffffff


def record(plate=b'EN4  76T', street=False, words=(0x11111111, 0x22222222), end=0x00a10000, spec='chavosxs'):
    """A vehicle record in the game's layout: header, the parts words, the plate TLV alone (the garage form) or tags 2-9
    (the street form, tags 3, 4 and 5 flagged as the game writes them), and the end marker."""
    body = bytearray(42 + 4 * len(words))
    struct.pack_into('<IIII', body, 4, 0, 10, 1, garage.J(spec + '_base_spec'))
    struct.pack_into('<I', body, 20, garage.J(spec))
    struct.pack_into('<HHHH', body, 24, 0x1234, 1, 0, 4 * len(words) + 4)
    struct.pack_into('<H', body, 38, len(words))
    for i, w in enumerate(words):
        struct.pack_into('<I', body, 42 + 4 * i, w)
    tags = [(7, plate)] if not street else [(t, plate if t == 7 else bytes(4 * t)) for t in range(2, 10)]
    for t, data in tags:
        body += struct.pack('<III', t, len(data), int(t in (3, 4, 5))) + data
    body += struct.pack('<III', M32, end, 0)
    struct.pack_into('<I', body, 0, len(body))
    return bytes(body)


def section(recs):
    """A Vehicles section (7e56d644) holding these records, compact as the game writes it."""
    rows = [{garage.K_REC_ID: rid, garage.K_REC_VER: 1, garage.K_REC_CRC: crc, garage.K_REC_BYTES: {'$content': 'char_array', '$data': list(raw)}}
            for rid, crc, raw in recs]
    return synth.code_section(garage.SEC_VEH, {garage.K_RECORDS: rows})


class Layout(unittest.TestCase):
    def test_garage_and_street_forms(self):
        raw = record()
        self.assertEqual(garage.record_tlvs(raw), [(7, 42 + 8 + 12, 8, 0)])
        self.assertEqual(garage.record_plate(raw), ('garage', 62, b'EN4  76T'))
        form, off, p = garage.record_plate(record(street=True))
        self.assertEqual((form, p), ('street', b'EN4  76T'))

    def test_other_layouts_are_not_read(self):
        raw = record()
        self.assertIsNone(garage.record_tlvs(raw[:4] + struct.pack('<I', 1) + raw[8:]))      # 0, 10, 1 after the length
        self.assertIsNone(garage.record_tlvs(struct.pack('<I', len(raw) + 4) + raw[4:] + bytes(4)))   # bytes after the end
        self.assertIsNone(garage.record_tlvs(raw[:-12]))                                       # no end marker
        self.assertIsNone(garage.record_tlvs(raw[:-4] + struct.pack('<I', 1)))                 # the end marker's last word 1
        bad = bytearray(raw)
        struct.pack_into('<I', bad, 50, 12)                                                    # tag 12
        self.assertIsNone(garage.record_tlvs(bytes(bad)))
        bad = bytearray(raw)
        struct.pack_into('<I', bad, 54, 900)                                                   # a TLV past the end
        self.assertIsNone(garage.record_tlvs(bytes(bad)))
        two = record(plate=b'EN4  76T' * 2)                                                    # a 16-byte plate TLV
        self.assertIsNone(garage.record_plate(two))


class Plates(unittest.TestCase):
    def test_text_of_the_bytes(self):
        self.assertEqual(garage.plate_text(b'EN4  76T'), 'EN4  76T')
        self.assertEqual(garage.plate_text(b'J26 4B7 '), 'J26 4B7')
        self.assertEqual(garage.plate_text(b'VBFIGHTR'), 'VBFIGHTR')
        self.assertEqual(garage.plate_text(b'AB   CDE'), 'AB   CDE')
        self.assertEqual(garage.plate_text(b'ABC  DE '), 'ABC  DE')
        for b8 in (b'BOB  RU\0', b'BOB  RU ', b'\0' * 8, b'ab   cd ', b'A-B     ', b'       \0'):
            self.assertIsNone(garage.plate_text(b8), b8)
        self.assertEqual(garage.plate_text(b'        '), '        ')          # 1.61.0 BLANK PLATE: 8 spaces, as they are

    def test_the_game_layout(self):
        # 3, the two positions under the state emblem, 3: the game's registrations and vanity plates as they are
        for t in ('EN4  76T', 'AR2  28X', 'ZR0  FKS', 'MTW  VC8', 'TH3  0VH', 'M0V  E1T', 'N9C  T4M'):
            self.assertEqual(garage.plate_bytes(t), t.encode())
            self.assertEqual(garage.plate_text(garage.plate_bytes(t)), t)
        self.assertEqual((garage.PLATE_LEN, garage.PLATE_HALF, garage.PLATE_GAP), (8, 3, 2))
        self.assertEqual(garage.plate_layout('EN4', '76T'), b'EN4  76T')

    def test_the_halves_a_player_writes(self):
        # the halves with spaces between them, the plate as read() shows it, or up to 6 without a space: a spaceless
        # plate fills the RIGHT half first, so its last up-to-3 characters go right of the emblem (the left may be short)
        for t, halves, b8 in (('NZT EST', ('NZT', 'EST'), b'NZT  EST'), ('NZT  EST', ('NZT', 'EST'), b'NZT  EST'),
                              ('NZT     EST', ('NZT', 'EST'), b'NZT  EST'), ('NZTEST', ('NZT', 'EST'), b'NZT  EST'),
                              ('HGM TST', ('HGM', 'TST'), b'HGM  TST'), ('J26 4B7', ('J26', '4B7'), b'J26  4B7'),
                              ('ABC123', ('ABC', '123'), b'ABC  123'), ('ABCDE', ('AB', 'CDE'), b'AB   CDE'),
                              ('HGM67', ('HG', 'M67'), b'HG   M67')):
            self.assertEqual(garage.plate_halves(t), halves, t)
            self.assertEqual(garage.plate_bytes(t), b8, t)
            self.assertNotEqual(garage.plate_bytes(t)[7], 0x20, t)      # position 8 filled, so GTA VI keeps the plate

    def test_a_short_half_is_the_left_one_and_the_right_stays_full(self):
        # a player's short half is the LEFT one (it starts at position 1, padded to the emblem); the RIGHT half is always
        # a full 3, so position 8 is never blank and GTA VI keeps the plate (a spaceless plate fills the right half first)
        for t, b8 in (('AB CDE', b'AB   CDE'), ('A CDE', b'A    CDE'), ('A BCD', b'A    BCD'), ('ABCD', b'A    BCD'),
                      ('ABCDE', b'AB   CDE'), ('AB   CDE', b'AB   CDE'), ('HGM TST', b'HGM  TST')):
            self.assertEqual(garage.plate_bytes(t), b8, t)
            got = garage.plate_bytes(t)
            self.assertEqual(got[3:5], b'  ', t)                               # the emblem's two positions stay blank
            self.assertNotEqual(got[:1], b' ', t)                              # the first position is never blank
            self.assertNotEqual(got[7], 0x20, t)                               # position 8 is filled, so the game keeps it
            self.assertEqual(garage.plate_bytes(garage.plate_text(got)), got, t)   # read back and written again: the same
        self.assertEqual(garage.plate_layout('RU', ''), b'RU      ')
        self.assertEqual(garage.plate_layout('BOB', 'RU'), b'BOB   RU')        # a short right half ends at position 8

    def test_a_short_right_half_ends_at_the_last_position(self):
        # #161: a right half of 1 or 2 is right-aligned, so position 8 is filled and the game keeps the plate, as the
        # game's own 1010 Cheetah plate "10    10" (word ab5d5d22) and a Vitello's "2F    2F" on a PS5 Pro (6 Dec 2026)
        for t, b8 in (('2F 2F', b'2F    2F'), ('2F    2F', b'2F    2F'), ('10 10', b'10    10'), ('ABC DE', b'ABC   DE'),
                      ('AB CD', b'AB    CD'), ('A B', b'A      B'), ('HGM 67', b'HGM   67'), ('LUC 1', b'LUC    1'),
                      ('0 0', b'0      0'), ('ABC   DE', b'ABC   DE')):
            got = garage.plate_bytes(t)
            self.assertEqual(got, b8, t)
            self.assertEqual(got[3:5], b'  ', t)
            self.assertNotEqual(got[7], 0x20, t)
            self.assertEqual(garage.plate_bytes(garage.plate_text(got)), got, t)
        self.assertEqual(garage.plate_halves('2F 2F'), ('2F', '2F'))

    def test_a_block_across_the_emblem(self):
        # #161: 7 or 8 characters without a space are one block ending at position 8, the emblem over positions 4 and 5
        # (a Comet S2 written PARTYGRL showed all 8 letters on a PS5 Pro, 6 Dec 2026; the game writes 47936504, GTCH0PP4)
        for t, halves, b8 in (('PARTYGRL', ('PAR', 'TYGRL'), b'PARTYGRL'), ('VBFIGHTR', ('VBF', 'IGHTR'), b'VBFIGHTR'),
                              ('47936504', ('479', '36504'), b'47936504'), ('PARTYGR', ('PAR', 'TYGR'), b' PARTYGR'),
                              (' PARTYGR', ('PAR', 'TYGR'), b' PARTYGR'), ('ABCDEFG', ('ABC', 'DEFG'), b' ABCDEFG')):
            self.assertEqual(garage.plate_halves(t), halves, t)
            self.assertEqual(garage.plate_bytes(t), b8, t)
            self.assertEqual(garage.plate_bytes(garage.plate_text(b8)), b8, t)     # read() shows it, written again: same
        self.assertEqual(garage.plate_layout('PA', 'RTYGR'), b' PARTYGR')        # the page's halves of a block of 7

    def test_refusals(self):
        cases = {'plate_characters': ('nzt est', 'Nzt', 'NZT-EST', 'A.B', 'ÄB', 'Ａ1', 'AB\tCD', 'AB\nCD', 'AB_CD', 'AB/CD'),
                 'plate_too_long': ('LUCIA 1', 'ABCD EF', 'AB CDEF', 'A BCDE', 'PARTYGRLS', 'ABCDEFGHI', 'PAR TYGRL',
                                    'PARTY GRL'),
                 # nothing left of the emblem (3 or fewer without a space), and the placeholder's own halves in any layout
                 'bad_plate': ('ABC', 'AB', 'A', 'BOB RU', 'BOB  RU', 'BOB   RU', ' BOB  RU',
                               '', ' AB', 'AB ', ' AB CD', 'AB CD ', 'A B C', ' PARTYGRL', 'AB CD EF G',
                               7, None, b'AB', ['AB', 'CD'], {'left': 'AB'}),
                 # 1.61.0 EXACT POSITIONS: 8 characters whose 8th is blank (the game shows the registered plate)
                 'plate_ends_blank': ('PARTYGR ', 'AB CD   ', '  AB CD ', 'BBYZAP  '),
                 # 1.61.0 BLANK PLATE: only spaces, without the edit's experimental
                 'experimental_only': (' ', '  ', ' ' * 8)}
        for code, texts in cases.items():
            for t in texts:
                with self.assertRaises(fl.FeatureError, msg=repr(t)) as e:
                    garage.plate_bytes(t)
                self.assertEqual(str(e.exception), code, repr(t))

    def test_only_the_game_characters(self):
        self.assertEqual(garage.PLATE_CHARS, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')
        for c in garage.PLATE_CHARS:                                            # every game character is accepted in a plate
            self.assertEqual(garage.plate_bytes('A ' + c * 3), b'A    ' + (c * 3).encode())
        for c in map(chr, range(0x20, 0x7f)):
            if c not in garage.PLATE_CHARS and c != ' ':
                with self.assertRaises(fl.FeatureError) as e:
                    garage.plate_bytes('A' + c)
                self.assertEqual(str(e.exception), 'plate_characters', c)

    def test_the_default_plate(self):
        # Save Garage's own: 3 + 3 in the game's layout, letters only (so never one of the game's registrations, which
        # are letter, letter, digit, digit, digit, letter), and not the donors' old SGARAGE
        self.assertEqual(garage.DONOR_PLATE, 'SAV  GAR')
        self.assertEqual(garage.DONOR_BYTES, b'SAV  GAR')
        self.assertEqual(garage.plate_bytes(garage.DONOR_PLATE), garage.DONOR_BYTES)
        self.assertEqual(garage.plate_text(garage.DONOR_BYTES), garage.DONOR_PLATE)
        self.assertTrue(garage.DONOR_BYTES[:3].isalpha() and garage.DONOR_BYTES[5:].isalpha() and garage.DONOR_BYTES[3:5] == b'  ')

    def test_every_donor_takes_a_plate(self):
        donors = list(gd.DONORS.values()) + [e['donor'] for e in gd.EDITION_CARS.values() if e['donor']]
        self.assertEqual(len(donors), 59)
        for d in donors:
            tpl = bytes.fromhex(d['hex'])
            form, off, p = garage.record_plate(tpl)
            self.assertEqual((form, p), ('garage', b'SGARAGE '))                 # the template's plate is never written
            raw0, crc0 = garage._donor_raw(d)
            self.assertEqual(raw0, tpl[:off] + b'SAV  GAR' + tpl[off + 8:])
            self.assertEqual(crc0, zlib.crc32(raw0))
            self.assertEqual(garage.record_plate(raw0), ('garage', off, b'SAV  GAR'))
            raw, crc = garage._donor_raw(d, garage.plate_bytes('LUC 123'))
            self.assertEqual(raw, tpl[:off] + b'LUC  123' + tpl[off + 8:])
            self.assertEqual(crc, zlib.crc32(raw))
            for bad in (b'SHORT', b'TOO LONG!', 'LUC  1  '):
                with self.assertRaises(fl.FeatureError) as e:
                    garage._donor_raw(d, bad)
                self.assertEqual(str(e.exception), 'verify_failed')


class InPlace(unittest.TestCase):
    def test_only_the_plate_and_the_crc_change(self):
        a, c = record(), record(plate=b'N9C  T4M', words=(5, 6, 7))
        signed = next(r for r in (record(plate=b'TH3  0VH', end=e) for e in range(64)) if zlib.crc32(r) & 0x80000000)   # written signed: negative
        recs = [(0x958e300a, zlib.crc32(a), a), (0x11111111, zlib.crc32(c), c), (0x22222222, garage._s32(zlib.crc32(signed)), signed)]
        t = section(recs)
        old = fl.payload(t, garage.SEC_VEH)[garage.K_RECORDS]
        plan = [{'index': 0, 'offset': 62, 'old': b'EN4  76T', 'new': garage.plate_bytes('LUC IA1')},
                {'index': 2, 'offset': 62, 'old': b'TH3  0VH', 'new': garage.plate_bytes('VVC 155')}]
        t2 = garage._write_plates(t, old, plan)
        new = fl.payload(t2, garage.SEC_VEH)[garage.K_RECORDS]
        self.assertEqual(new[1], old[1])
        for p, (rid, crc, raw) in zip(plan, (recs[0], recs[2])):
            r = new[p['index']]
            b = bytes(r[garage.K_REC_BYTES]['$data'])
            self.assertEqual(b, raw[:62] + p['new'] + raw[70:])
            self.assertEqual(r[garage.K_REC_CRC] & M32, zlib.crc32(b))
            self.assertEqual(r[garage.K_REC_ID], rid)
        self.assertGreaterEqual(new[0][garage.K_REC_CRC], 0)               # unsigned, as the game writes it
        self.assertLess(old[2][garage.K_REC_CRC], 0)                        # a CRC a save writes signed stays signed
        self.assertEqual(new[2][garage.K_REC_CRC], garage._s32(zlib.crc32(bytes(new[2][garage.K_REC_BYTES]['$data']))))
        rest = lambda x: x.replace(b' ', b'')
        self.assertEqual(len(rest(t2)) - len(rest(t)), len(str(new[0][garage.K_REC_CRC])) - len(str(old[0][garage.K_REC_CRC]))
                         + len(str(new[2][garage.K_REC_CRC])) - len(str(old[2][garage.K_REC_CRC]))
                         + sum(len(str(x)) for x in b'LUC  IA1VVC  155') - sum(len(str(x)) for x in b'EN4  76TTH3  0VH'))
        json.loads(t2)

    def test_a_changed_record_is_refused(self):
        a = record()
        t = section([(1, zlib.crc32(a), a)])
        old = fl.payload(t, garage.SEC_VEH)[garage.K_RECORDS]
        with self.assertRaises(fl.FeatureError) as e:
            garage._write_plates(t, old, [{'index': 0, 'offset': 62, 'old': b'XXXXXXXX', 'new': b'LUC  IA1'}])
        self.assertEqual(str(e.exception), 'verify_failed')


class AddedCarPlate(unittest.TestCase):
    """A car the Garage adds carries its plate in the donor record it writes (the one place a plate lives). The game
    re-rolls that plate on the first phone summon (see the module notes), so this only checks the bytes the save holds."""
    def base(self):
        return section([(0x958e300a, zlib.crc32(record()), record())])     # a Vehicles section with one record

    def test_a_named_plate_goes_into_the_added_car_record(self):
        d = gd.DONORS[0x2ea68690]                                           # the Rhino donor
        key = 0x1a2b3c4d
        t = garage._write_records(self.base(), [(key, d, garage.plate_bytes('HGM TST'))])
        recs = fl.payload(t, garage.SEC_VEH)[garage.K_RECORDS]
        self.assertEqual(len(recs), 2)                                      # the base record plus the added one
        r = recs[1]
        raw = bytes(r[garage.K_REC_BYTES]['$data'])
        form, off, pb = garage.record_plate(raw)
        self.assertEqual(r[garage.K_REC_ID] & M32, key)
        self.assertEqual((form, pb), ('garage', b'HGM  TST'))              # the game's 3 + 2 + 3 layout
        self.assertEqual(garage.plate_text(pb), 'HGM  TST')
        self.assertEqual(r[garage.K_REC_CRC] & M32, zlib.crc32(raw))
        json.loads(t)

    def test_an_added_car_without_a_plate_gets_save_garages_own(self):
        d = gd.DONORS[0x2ea68690]
        t = garage._write_records(self.base(), [(0x44445555, d, None)])
        raw = bytes(fl.payload(t, garage.SEC_VEH)[garage.K_RECORDS][1][garage.K_REC_BYTES]['$data'])
        self.assertEqual(garage.record_plate(raw)[::2], ('garage', garage.DONOR_BYTES))
        self.assertEqual(garage.plate_text(garage.DONOR_BYTES), garage.DONOR_PLATE)

    def test_a_bad_plate_for_an_added_car_is_refused(self):
        d = gd.DONORS[0x2ea68690]
        with self.assertRaises(fl.FeatureError) as e:
            garage._write_records(self.base(), [(0x66667777, d, b'TOO LONG!')])
        self.assertEqual(str(e.exception), 'verify_failed')


class SpecialVehicles(unittest.TestCase):
    """The Experimental special-vehicle set: a curated, opt-in list, each with a donor record so it can be delivered the
    way the Rhino Tank was (issue #45)."""
    def test_the_list_builds_and_every_entry_has_a_record_source(self):
        self.assertTrue(garage.SPECIAL_VEHICLES)
        self.assertEqual(len(set(garage.SPECIAL_VEHICLES)), len(garage.SPECIAL_VEHICLES))    # no duplicates
        for mh in garage.SPECIAL_VEHICLES:
            self.assertIn(mh, garage.MODELS, '%08x' % mh)                   # a known, addable model
            self.assertTrue(garage.MODELS[mh]['item'], '%08x' % mh)         # has its own spec-item id
            self.assertEqual(garage.MODELS[mh]['tag'], 'garage_unseen', '%08x' % mh)
            d = garage._donor(mh, False)                                    # a curated donor record or a native stock build
            self.assertIsNotNone(d, '%08x' % mh)
            raw, crc = garage._record_raw_bytes(d)                          # writes a valid garage-form record
            self.assertEqual(garage.record_plate(raw)[::2], ('garage', garage.DONOR_BYTES))
            self.assertEqual(crc, zlib.crc32(raw))
            self.assertEqual(garage._record_mode({'model': mh, 'edition': False, 'record': 'donor'}), 'donor')

    def test_ps5_tested_specials_are_a_subset(self):
        # Rhino Tank, Brigade, '20 Marshall and '92 Patriot are PS5-confirmed (they list in ScooterBrothers and are callable).
        self.assertEqual(set(garage.SPECIAL_PS5_TESTED), {0x2ea68690, 0x5a9ec131, 0x49863e9c, 0xd80f4a44})
        self.assertTrue(set(garage.SPECIAL_PS5_TESTED) <= set(garage.SPECIAL_VEHICLES))

    def test_patriot_is_a_special_vehicle_with_a_native_stock_build(self):
        # the '92 Patriot (patriot3): a PS5 Pro delivered it from a donor record, called with the phone's vehicle app
        mh = 0xd80f4a44
        self.assertEqual(garage.MODELS[mh]['name'], 'patriot3')
        self.assertIn(mh, garage.SPECIAL_VEHICLES)
        self.assertIn(mh, garage.SPECIAL_PS5_TESTED)
        d = garage._donor(mh, False)
        self.assertEqual((d['kind'], d['source']), ('stock', 'native'))
        raw, _ = garage._record_raw_bytes(d, garage.plate_bytes('PAT IOT'))
        self.assertEqual(garage.record_plate(raw)[::2], ('garage', b'PAT  IOT'))

    def test_ridgway_is_a_special_vehicle_built_from_the_game_configuration(self):
        # the Hauners Ridgway (ridgway, Military): no save or garagestock build holds one, so its record is the game's
        # own configuration 0 (GAME_STOCK, source 'gamedata'). It is curated into SPECIAL_VEHICLES and so, unlike an
        # ordinary game-config build, is offered as owned rather than experimental-only; no PS5 has shown it yet.
        mh = 0x45990315
        self.assertEqual((garage.MODELS[mh]['name'], garage.MODELS[mh]['class']), ('ridgway', 'Military'))
        self.assertEqual(garage.MODELS[mh]['item'], 0xefd24926)
        self.assertIn(mh, garage.SPECIAL_VEHICLES)
        self.assertNotIn(mh, garage.SPECIAL_PS5_TESTED)
        self.assertIn(mh, garage.CALLABLE)                 # Military: callable from ScooterBrothers
        d = garage._donor(mh, False)
        self.assertEqual((d['kind'], d['source'], d['spec']), ('stock', 'gamedata', 0xe1e5b6cf))
        self.assertFalse(garage._gamebuild_gated(mh, d))   # curated special: not held behind experimental
        self.assertEqual(garage._record_mode({'model': mh, 'edition': False, 'record': 'auto'}), 'donor')
        raw, crc = garage._record_raw_bytes(d, garage.plate_bytes('HAU NER'))
        self.assertEqual(garage.record_plate(raw)[::2], ('garage', b'HAU  NER'))
        self.assertEqual(crc, zlib.crc32(raw))

    def test_ridgway_adds_owned_registered_and_plated_without_experimental(self):
        # added to a free spot without "experimental": true, it parks as a registered, plate-bearing garage car that
        # round-trips through read() - owned, a record of its own, no tracker and no red tag
        from test_garage_upgrades import _make_garage_save
        from test_garage_rebuild import _add_rows
        mh = 0x45990315
        b = _make_garage_save([])
        mode, out, n_recs, nv, _ = _add_rows(b, '45990315', experimental=False, plate='HAU NER')
        self.assertEqual((mode, n_recs), ('donor', 1))
        self.assertEqual(nv['cols'][garage.V_BITS], garage.PARKED_BITS)
        self.assertFalse(nv['cols'][garage.V_BITS] & garage.TAG_BIT)
        r = garage.read(out)
        cars = [v for v in r['vehicles'] if v['model'] == '45990315']
        self.assertEqual(len(cars), 1)
        c = cars[0]
        self.assertEqual((c['where'], c['record'], c['plate']), ('garage', True, 'HAU  NER'))
        self.assertFalse(c['tracked'] or c['tagged'])
        self.assertTrue(c['ownerEdit'])
        cat = next(x for x in r['catalogue'] if x['model'] == '45990315')
        self.assertTrue(cat['owned'] and cat['special'] and cat['callable'])
        self.assertIn({'model': '45990315', 'tested': False}, r['special'])
    def test_pulsebike_is_a_drivable_special_bike_added_like_any_car(self):
        # the Pulsebike (Papa Audacity's rocket bike from "The Unknown Stuntman"): a Bikes-class special with its own
        # native garagestock build, so it adds with a record and takes a plate, no experimental needed. Not PS5-tested,
        # and flagged crash-prone so its card carries the keep-a-backup warning.
        mh = 0x0535315e
        m = garage.MODELS[mh]
        self.assertEqual((m['name'], m['class']), ('pulsebike', 'Bikes'))
        self.assertIn(mh, garage.SPECIAL_VEHICLES)
        self.assertNotIn(mh, garage.SPECIAL_PS5_TESTED)        # no console has shown it yet
        self.assertIn(mh, garage.CRASH_WARN_MODELS)            # keep-a-backup warning rides this
        d = garage._donor(mh, False)
        self.assertEqual((d['kind'], d['source']), ('stock', 'native'))
        # its record carries a plate laid out the usual way (two halves either side of the state emblem)
        raw, _ = garage._record_raw_bytes(d, garage.plate_bytes('ROCKET'))
        self.assertEqual(garage.record_plate(raw)[::2], ('garage', b'ROC  KET'))

    def test_pulsebike_adds_and_round_trips_without_experimental(self):
        from test_garage_upgrades import _make_garage_save
        from test_garage_rebuild import _add_rows
        b = _make_garage_save([])                              # all spots free
        mode, out, n_recs, nv, _ = _add_rows(b, '0535315e', experimental=False, plate='ROCKET')
        self.assertEqual((mode, n_recs), ('donor', 1))         # built with its native stock record
        parked = [v for v in garage.read(out)['vehicles'] if v['model'] == '0535315e']
        self.assertEqual(len(parked), 1)
        pb = parked[0]
        # parked in a garage, registered, no tracker, no red tag, owner editable, plate as written
        self.assertEqual((pb['where'], pb['record'], pb['tracked'], pb['tagged'], pb['ownerEdit'], pb['plate']),
                         ('garage', True, False, False, True, 'ROC  KET'))


class EveryCar(unittest.TestCase):
    """1.51.0 (NeoK182: "most of my cars didn't even show a plate ... the couple that did show plates I couldn't edit.
    Clicking customize didn't bring it up"): every car shows the plate its record holds and what kind it is, and a
    parked car with the game's placeholder (BOB  RU) or a street-form record can be given a plate too, marked as not
    tested on a PS5, written the same way: the 8 bytes and the CRC-32."""

    def save(self):
        from test_garage_upgrades import _make_garage_save
        return _make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x5001, 'plate': b'BOB  RU\0'},
            {'model': 'tulip', 'spot': 1, 'key': 0x5002, 'plate': b'BN8  21X', 'street': True},
            {'model': 'comet7', 'spot': 2, 'key': 0x5003, 'plate': b'AR2  28X'},
        ])

    def test_read(self):
        cars = {v['key']: v for v in garage.read(self.save())['vehicles']}
        self.assertEqual([(cars[k]['plate'], cars[k]['plateState'], cars[k]['plateEdit'], cars[k]['plateTested'], cars[k]['plateWhy'])
                          for k in ('00005001', '00005002', '00005003')],
                         [(None, 'placeholder', True, False, 'no_plate'), ('BN8  21X', 'set', True, False, 'street_record'),
                          ('AR2  28X', 'set', True, True, None)])

    def test_a_placeholder_car_takes_a_plate(self):
        b = self.save()
        out, log = garage.apply(b, {'plates': [{'key': '00005001', 'from': '', 'to': 'AB CDE'}]})
        cars = {v['key']: v for v in garage.read(out)['vehicles']}
        self.assertEqual((cars['00005001']['plate'], cars['00005001']['plateState'], cars['00005001']['plateTested']),
                         ('AB   CDE', 'set', True))
        self.assertEqual([e['step'] for e in log], ['plate'])
        # applying again changes nothing; a stale "from" is refused
        self.assertEqual(garage.apply(out, {'plates': [{'key': '00005001', 'from': '', 'to': 'AB CDE'}]})[0], out)
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'plates': [{'key': '00005001', 'from': 'XYZ  123', 'to': 'AB CDE'}]})
        self.assertEqual(str(e.exception), 'stale_item')

    def test_a_street_record_takes_a_plate_in_place(self):
        b = self.save()
        out, _ = garage.apply(b, {'plates': [{'key': '00005002', 'from': 'BN8  21X', 'to': 'SG1 TST'}]})
        cars = {v['key']: v for v in garage.read(out)['vehicles']}
        self.assertEqual((cars['00005002']['plate'], cars['00005002']['plateWhy']), ('SG1  TST', 'street_record'))
        s0, s1 = fl.Save(b), fl.Save(out)
        r0 = fl.payload(s0.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        r1 = fl.payload(s1.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        for a, c in zip(r0, r1):
            raw0, raw1 = bytes(a[garage.K_REC_BYTES]['$data']), bytes(c[garage.K_REC_BYTES]['$data'])
            if a[garage.K_REC_ID] & M32 != 0x5002:
                self.assertEqual(a, c)
                continue
            p0, p1 = garage.record_plate(raw0), garage.record_plate(raw1)
            self.assertEqual((p1[0], p1[1], p1[2]), ('street', p0[1], b'SG1  TST'))
            self.assertEqual(raw1[:p0[1]] + raw1[p0[1] + 8:], raw0[:p0[1]] + raw0[p0[1] + 8:])   # only the plate's 8 bytes
            self.assertEqual(c[garage.K_REC_CRC] & M32, zlib.crc32(raw1) & M32)

    def test_plate_text_and_state(self):
        self.assertEqual(garage.plate_text(b'ABC  DE\0'), 'ABC  DE')         # a NUL pad, as the placeholder has
        self.assertIsNone(garage.plate_text(b'A\0C  DEF'))                   # a NUL inside is no plate
        self.assertEqual([garage.plate_state(x) for x in (b'BOB  RU\0', b'BOB  RU ', b'EN4  76T', b'ab   cd ', None)],
                         ['placeholder', 'placeholder', 'set', None, None])

    def test_the_page(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("v.record && v.where === 'garage'", js)                # Customize opens for every parked car with a record
        self.assertIn("from: v.plate || ''", js)                             # the placeholder's "from" is ''
        self.assertNotIn('Nitrous — confirmed', js)



class PageBoxes(unittest.TestCase):
    """The page's plate boxes (ui/app.js gaParsePlate, gaLay, gaHalves, run under Node) lay out and refuse a plate as
    garage.plate_bytes does (#161: a short right half ends at position 8; 7 or 8 in one block across the emblem, typed as
    the left box and up to 5 in the right one)."""
    NODE = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const i = src.indexOf('  const GA_HALF = 3'), j = src.indexOf('  // the plate as the game lays it out');
eval(src.slice(i, j).replace(/^  const /gm, 'var ').replace(/^  function (\w+)/gm, 'var $1 = function'));
const [texts, boxes, shown] = JSON.parse(process.argv[2]);
const lay = h => h.error ? 'ERR:' + h.error : h.p8 ?? gaLay(h.l, h.r);
console.log(JSON.stringify({texts: texts.map(t => lay(gaParsePlate(t))), boxes: boxes.map(([l, r]) => lay({l, r, error: gaPlateProblem(l, r)})),
  shown: shown.map(p => gaHalves(p))}));
"""
    TEXTS = ('2F 2F', '2F    2F', 'PARTYGRL', 'PARTYGR', ' PARTYGR', 'NZTEST', 'NZT EST', 'ABC DE', 'AB CD', 'A B', 'ABCD',
             'ABCDE', 'HGM67', 'EN4  76T', 'ABC', 'AB', 'BOB RU', 'BOB   RU', 'PARTYGRLX', 'PAR TYGRL', ' AB', '  PARTYG',
             'AB CDEF', 'ABCD EF', 'PARTY GRL', 'A-B', '')
    BOXES = (('PAR', 'TYGRL'), ('PAR', 'TYGR'), ('PA', 'RTYGR'), ('P', 'ARTYG'), ('AB', 'CD'), ('ABC', 'D'), ('', 'ABC'),
             ('BOB', 'RU'), ('ABCD', 'E'), ('AB', 'CDEFGH'))

    def test_the_boxes_write_what_the_engine_writes(self):
        import shutil
        import subprocess
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        ui = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
        shown = ('2F    2F', 'PARTYGRL', ' PARTYGR', 'AB   CDE', 'EN4  76T', 'ABC  DE', 'J26 4B7', 'RHINO 01')
        out = json.loads(nodescript.run(['node', '-e', self.NODE, str(ui), json.dumps([self.TEXTS, self.BOXES, shown])],
                                        capture_output=True, text=True, check=True).stdout)

        def engine(t):
            try:
                return garage.plate_bytes(t, True).decode()
            except fl.FeatureError as e:
                return 'ERR:' + str(e)
        self.assertEqual(out['texts'], [engine(t) for t in self.TEXTS])
        # what the boxes hold, sent as the text the page sends (gaPlateText): the engine writes the same 8 positions
        want = [engine(garage.plate_layout(l, r).decode().rstrip(' ')) if 0 < len(l) <= 3 and len(r) <= 5 and
                (len(r) <= 3 or len(l + r) >= 7) else 'ERR:plate_too_long' if l else 'ERR:bad_plate' for l, r in self.BOXES]
        self.assertEqual(out['boxes'], want)
        self.assertEqual(out['shown'], [{'l': '2F', 'r': '2F'}, {'l': 'PAR', 'r': 'TYGRL'}, {'l': 'PAR', 'r': 'TYGR'},
                                        {'l': 'AB', 'r': 'CDE'}, {'l': 'EN4', 'r': '76T'}, None, None, None])


if __name__ == '__main__':
    unittest.main()
