"""PLATE WORD: a plate_text part word in a record's tag-1 list overrides the tag-7 plate in the game, so every plate
Save Garage writes also takes those words out of that record (and leaves records whose plate it doesn't set alone)."""
import unittest
import zlib

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import garagelooks as gl
import garageplates as gpl
from test_garage_upgrades import _make_garage_save

TURBO = g.UPGRADES['turbo']
WORD = 0x8ef0e7d4                                       # "BN8  21X"
OTHER = 0x8cb3fb2d                                      # "ID9  16C"
PLAIN = (0x11111111, 0x22222222)


def record(s, key):
    recs = fl.payload(s.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    return next(r for r in recs if r[g.K_REC_ID] & g.M32 == int(key, 16))


def raw_of(b, key):
    return g._record_raw(record(fl.Save(b), key))


def vehicle(b, key):
    return next(c for c in g.read(b)['vehicles'] if c['key'] == key)


class PlateWords(unittest.TestCase):
    def test_the_word_list(self):
        self.assertEqual(gpl.PLATE_TEXT_SLOT, 0xa622a940)
        self.assertEqual(len(gpl.PLATE_TEXT_WORDS), 923)
        self.assertTrue({WORD, OTHER, 0x99bdf265} <= gpl.PLATE_TEXT_WORDS)
        self.assertTrue(all(type(w) is int and 0 < w < 1 << 32 for w in gpl.PLATE_TEXT_WORDS))

    def test_read_shows_the_plate_word(self):
        b = _make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'words': PLAIN + (WORD,)},
                               {'model': 'comet7', 'spot': 1, 'key': 0x1002, 'words': PLAIN},
                               {'model': 'tulip', 'spot': 2, 'key': 0x1003, 'words': (OTHER,), 'street': True}])
        out = g.read(b)
        self.assertIsNone(out['problem'])
        words = {c['key']: c['plateWord'] for c in out['vehicles']}
        self.assertEqual(words, {'00001001': '8ef0e7d4', '00001002': None, '00001003': '8cb3fb2d'})

    def test_in_place_edit_drops_the_word(self):
        b = _make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'plate': b'BN8  21X',
                                'words': (0x11111111, WORD, TURBO['word'], 0x22222222)},
                               {'model': 'comet7', 'spot': 1, 'key': 0x1002, 'plate': b'AR2  28X', 'words': PLAIN + (OTHER,)}])
        before = raw_of(b, '00001001')
        out, log = g.apply(b, {'plates': [{'key': '00001001', 'from': 'BN8  21X', 'to': 'GT3 RSS'}]})
        raw = raw_of(out, '00001001')                   # _record_raw checks the CRC-32 too
        self.assertIsNotNone(raw)
        self.assertEqual(g.record_words(raw), (0x11111111, TURBO['word'], 0x22222222))
        self.assertEqual(len(raw), len(before) - 4)
        self.assertEqual(g.record_plate(raw)[::2], ('garage', b'GT3  RSS'))
        self.assertEqual(int.from_bytes(raw[:4], 'little'), len(raw))
        rec = record(fl.Save(out), '00001001')
        self.assertEqual(rec[g.K_REC_CRC] & g.M32, zlib.crc32(raw) & g.M32)
        car = vehicle(out, '00001001')
        self.assertEqual((car['plate'], car['plateWord']), ('GT3  RSS', None))
        step = next(x for x in log if x['step'] == 'plate')
        self.assertEqual(step['plateWordDropped'], '8ef0e7d4')
        self.assertEqual(record(fl.Save(b), '00001002'), record(fl.Save(out), '00001002'))   # the other car untouched
        self.assertEqual(vehicle(out, '00001002')['plateWord'], '8cb3fb2d')

    def test_in_place_edit_without_a_word_changes_only_the_plate(self):
        b = _make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'plate': b'AR2  28X', 'words': PLAIN}])
        before = raw_of(b, '00001001')
        out, log = g.apply(b, {'plates': [{'key': '00001001', 'from': 'AR2  28X', 'to': 'GT3 RSS'}]})
        raw = raw_of(out, '00001001')
        off = g.record_plate(before)[1]
        self.assertEqual(raw, before[:off] + b'GT3  RSS' + before[off + 8:])
        self.assertIsNone(next(x for x in log if x['step'] == 'plate')['plateWordDropped'])

    def test_in_place_edit_with_a_word_and_an_upgrade(self):
        b = _make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'plate': b'BN8  21X', 'words': PLAIN + (WORD,)}])
        out, _ = g.apply(b, {'plates': [{'key': '00001001', 'from': 'BN8  21X', 'to': 'GT3 RSS'}],
                             'upgrades': [{'key': '00001001', 'add': ['turbo']}], 'experimental': True})
        raw = raw_of(out, '00001001')
        self.assertEqual(g.record_words(raw), PLAIN + (TURBO['word'],))
        self.assertEqual(g.record_plate(raw)[::2], ('garage', b'GT3  RSS'))

    def test_a_record_whose_plate_is_not_set_keeps_its_word(self):
        b = _make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'words': PLAIN + (WORD,)},
                               {'model': 'comet7', 'spot': 1, 'key': 0x1002, 'words': PLAIN + (OTHER,)}])
        out, _ = g.apply(b, {'plates': [{'key': '00001002', 'from': 'EN4  76T', 'to': 'GT3 RSS'}]})
        self.assertEqual(record(fl.Save(b), '00001001'), record(fl.Save(out), '00001001'))
        self.assertEqual(vehicle(out, '00001001')['plateWord'], '8ef0e7d4')
        # an upgrade alone does not touch the plate word either
        out, _ = g.apply(b, {'upgrades': [{'key': '00001001', 'add': ['turbo']}], 'experimental': True})
        self.assertIn(WORD, g.record_words(raw_of(out, '00001001')))

    def test_add_with_a_plate_drops_the_donor_word(self):
        mh = next(m for m, x in g.MODELS.items() if x['name'] == 'comet7')
        donor = g._donor(mh, False)
        self.assertIn(WORD, g._build_words(donor))                                  # the Comet S2 build carries the word
        sav = _make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])
        s = fl.Save(sav)
        v = g._view(s.text(g.SEC_INV))
        for plate, want_word in (('GT3 RSS', False), (None, True)):
            req = g._choice({'add': [dict({'model': fl.hexid(mh), 'record': 'donor'}, **({'plate': plate} if plate else {}))]})
            gives, adds = g._plan(req, v, g._context(s, v))
            _rows, records, _objects = g._build(v, g._context(s, v), gives, adds)
            self.assertEqual(len(records), 1)
            key, d, pb, _number = records[0]
            t = g._write_records(s.text(g.SEC_VEH), records)
            new = fl.payload(t, g.SEC_VEH)[g.K_RECORDS][-1]
            raw = g._record_raw(new)                                                # None unless the CRC-32 is right
            self.assertIsNotNone(raw)
            self.assertEqual(new[g.K_REC_ID] & g.M32, key)
            self.assertEqual(int.from_bytes(raw[:4], 'little'), len(raw))
            self.assertEqual(WORD in g.record_words(raw), want_word)
            self.assertEqual(g.record_plate(raw)[::2], ('garage', g.plate_bytes(plate) if plate else g.DONOR_BYTES))
            self.assertEqual(g.record_tlvs(raw) is not None, True)

    def test_add_donor_with_the_word_dropped_and_untouched_without_a_plate(self):
        d = g.gd.DONORS[0x440851d8]                      # the Comet S2 donor: 8ef0e7d4
        self.assertIn(WORD, g.record_words(bytes.fromhex(d['hex'])))
        raw, crc = g._record_raw_bytes(d, g.plate_bytes('GT3 RSS'))
        self.assertNotIn(WORD, g.record_words(raw))
        self.assertEqual(crc, zlib.crc32(raw) & g.M32)
        self.assertEqual(g.record_plate(raw)[::2], ('garage', b'GT3  RSS'))
        raw0, _ = g._record_raw_bytes(d)                 # no plate named: the template as before
        self.assertIn(WORD, g.record_words(raw0))
        self.assertEqual(g.record_plate(raw0)[::2], ('garage', g.DONOR_BYTES))
        keep = tuple(w for w in g.record_words(raw0) if w != WORD)
        self.assertEqual(g.record_words(raw), keep)

    def test_every_donor_and_stock_build_writes_without_a_word_when_a_plate_is_named(self):
        plate = g.plate_bytes('GT3 RSS')
        for source in list(g.gd.DONORS.values()) + list(g.gs.STOCK.values()):
            raw, crc = g._record_raw_bytes(g._tracker_free(source), plate, key=0x12345678)
            self.assertFalse(set(g.record_words(raw)) & gpl.PLATE_TEXT_WORDS)
            self.assertEqual(g.record_plate(raw)[::2], ('garage', plate))
            self.assertEqual(crc, zlib.crc32(raw) & g.M32)
            self.assertEqual(int.from_bytes(raw[:4], 'little'), len(raw))

    def test_standout_and_look_builds_read_their_words_and_drop_the_word(self):
        """A standout or configuration look keeps its parts as a tuple of ints (_build_words reads them as such)."""
        looks = sorted(gl.LOOKS.items())
        self.assertTrue(any(OTHER in r['parts'] for _, r in looks))                 # the '88 Comet widebody looks carry 8cb3fb2d
        for (mh, preset), recipe in looks:
            d = g._standout_build(mh, preset, recipe)
            self.assertEqual(g._build_words(d), list(recipe['parts']))
            raw, crc = g._record_raw_bytes(d, g.plate_bytes('GT3 RSS'), key=0x12345678)
            self.assertFalse(set(g.record_words(raw)) & gpl.PLATE_TEXT_WORDS)
            self.assertEqual(g.record_plate(raw)[::2], ('garage', b'GT3  RSS'))
            self.assertEqual(crc, zlib.crc32(raw) & g.M32)
            raw0, _ = g._record_raw_bytes(d, key=0x12345678)                          # no plate: the word stays
            self.assertEqual(bool(set(g.record_words(raw0)) & gpl.PLATE_TEXT_WORDS),
                             bool(set(recipe['parts']) & gpl.PLATE_TEXT_WORDS))


def mh_has_word(d):
    return bool(set(g.record_words(bytes.fromhex(d['hex']))) & gpl.PLATE_TEXT_WORDS)


if __name__ == '__main__':
    unittest.main()
