"""Trackers on cars in the Garage (engine/garage.py TRACKERS, REMOVE TRACKER, POLICE LOOK THE TRACKER; 1.50.0).

A car's tracker is a word in its record's parts (advanced_tracker bcd8a25f, integrated_tracker 3a402c7e) and, on some
cars, one row under it (vehiclemod_advanced_tracker 2650b00f / vehiclemod_integrated_tracker 24532939 at
slotid_vmod_<model>_base_tracker). Taking both out made a mod shop accept the car, tested on a PS5 by someasshole.
Up to 1.49.0 Save Garage wrote one on 33 models (12 donor records, 26 stock builds less the overlap: the V-STR, the
Toros and the rest), on the police '19 Buffalo (the patrol list's integrated word) and under the police Tempesta (the
game-made Tempesta's tracker row): mr.moony_'s Police '19 Buffalo "says it has a tracker" (Discord, 1.49.0), and a
V-STR "came with a tracker after being added". 1.50.0's first answer (a mod shop won't take police or emergency cars
at all) was a guess and is gone.

Checked here: the names; which builds carry a tracker, and that nothing Save Garage now writes does; record_drop_words;
that every add and replace writes what 1.49.0 wrote less exactly the tracker (1.49.0's output, through the
WRITE_TRACKERS switch, with "untrack" applied, is section for section the 1.50.0 add, on a game-written save and on the
1.45.0 PS5 test's own saves); the "untrack" edit on synthetic and real saves with its refusals and read-back; the police
look flag; and the page's notes, button and translations."""
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import unittest
import zlib
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_plates as tp
import test_garage_upgrades as tu
import copyedits
import featurelib as fl
import garage
import garagedata as gd
import garagepolice as gp
import garagepolicevariants as gpv
import garagestock as gs
import garagetracker as gt
import money
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
M32 = 0xffffffff
J = garage.J
TEMPESTA, BUFFALO6 = 0x1044926f, 0x36f2d2cf
ADV, INT = garage.ADVANCED_TRACKER, garage.INTEGRATED_TRACKER
ADV_ITEM, INT_ITEM = 0x2650b00f, 0x24532939
GAME = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A6a'     # game-written, end of story
FREE = '72254fb4:0'                                                              # a free spot in A6a
PARKED, PARKED_SPOT = '958e300a', '82398b06:0'                                   # A6a's parked Chavos XS and its spot
BACKUP = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
DIRTY_WORK = BACKUP + 'sdimg_SAVEDATASARC0003/SARC0003'                          # the last save before "¡Dale Mamba!"
# the game's own saves after the owner drove the 1.45.0 PS5 test's police cars (3 Dec 2026), and that test's build
REPLAYED = '/home/helm/projects/gta-6-save/research_scratch/player-model/saves-1737/dec/sdimg_SAVEDATASARC0001/SARC0001'
PS5TEST = '/home/helm/projects/gta-6-save/research_scratch/ps5test-145/build/'
# the owner's 1 Dec 2026 download: cars Save Garage added that the game then saved, with the game's tracker words
DELIVERED = ('/home/helm/projects/gta-6-save/save-garage/data/consoles/C0151B94DE35/sessions/20261201-234123/dec/'
             'sdimg_SAVEDATASARC0006/SARC0006')
HAVE = {p: os.path.exists(p) for p in (GAME, DIRTY_WORK, REPLAYED, DELIVERED)}
HAVE_PS5TEST = all(os.path.exists(PS5TEST + 'step%d.jsav' % i) for i in (2, 3, 4))


def words_of(d):
    """The part words of a garagestock entry or a garagedata donor record."""
    if d.get('kind') == 'stock':
        b = bytes.fromhex(d['parts_hex'])
        return struct.unpack('<%dI' % (len(b) // 4), b)
    return garage.record_words(bytes.fromhex(d['hex']))


def same_save(a, b):
    """The same sections, entries and bytes; a file that shrank keeps its old length with zeros at the end."""
    sa, sb = fl.Save(a), fl.Save(b)
    short, long_ = sorted((a, b), key=len)
    return sa.ents == sb.ents and sa.secs == sb.secs and long_[:len(short)] == short and not long_[len(short):].strip(b'\0')


def cars(b):
    return garage.read(b)['vehicles']


def changed_sections(a, b):
    sa, sb = fl.Save(a), fl.Save(b)
    ta, tb = {e[0]: t for e, t in zip(sa.ents, sa.secs)}, {e[0]: t for e, t in zip(sb.ents, sb.secs)}
    return {k for k in set(ta) | set(tb) if ta.get(k) != tb.get(k)}


def new_row(before, after):
    v0, v1 = (garage._view(fl.Save(x).text(money.SEC_INV)) for x in (before, after))
    old = {r['guid'] for r in v0['vehicles']}
    (r,) = [r for r in v1['vehicles'] if r['guid'] not in old]
    return r, sorted((k['item'], k['slot'], k['eq']) for k in v1['kids'].get(r['guid'], []))


def tracker_slot(name):
    return J('slotid_vmod_%s_base_tracker' % name)


class Names(unittest.TestCase):
    def test_the_hashes_are_the_names(self):
        self.assertEqual((J('advanced_tracker'), J('integrated_tracker')), (ADV, INT))
        self.assertEqual((J('vehiclemod_advanced_tracker'), J('vehiclemod_integrated_tracker')), (ADV_ITEM, INT_ITEM))
        self.assertEqual(garage.TRACKER_WORDS, {ADV: 'advanced', INT: 'integrated'})
        self.assertEqual(garage.TRACKER_ITEMS, {ADV_ITEM: 'advanced', INT_ITEM: 'integrated'})
        self.assertEqual(tracker_slot('tempesta'), 0x94e5b446)
        self.assertEqual(garage.OMITTED_PARTS, {0x41c9fac3, ADV, INT})
        self.assertFalse(garage.WRITE_TRACKERS)


class WhatCarriedATracker(unittest.TestCase):
    """The census behind the fix: the builds 1.49.0 wrote with a tracker, and none now."""
    def test_donors(self):
        hit = {d: [garage.TRACKER_WORDS[w] for w in words_of(e) if w in garage.TRACKER_WORDS] for d, e in gd.DONORS.items()}
        name = {m['hash']: m['name'] for m in garage.MODELS.values()}
        got = {name[d]: k for d, k in hit.items() if k}
        self.assertEqual(len(gd.DONORS), 56)
        self.assertEqual(got, {**{n: ['advanced'] for n in ('tempesta', 'mambagt', 'vitello', 'infernus2', 'toros', 'banshee',
                                                            'zorrusso', 'paragon')},
                               **{n: ['integrated'] for n in ('baller2', 'contender', 'bison3800', 'lowline')}})
        for d, e in gd.DONORS.items():
            free = garage._tracker_free(e)
            raw = bytes.fromhex(free['hex'])
            self.assertEqual(zlib.crc32(raw) & M32, free['crc'])
            self.assertEqual((len(raw), len(garage.record_words(raw))), (free['bytes'], free['words']))
            self.assertFalse(set(garage.record_words(raw)) & set(garage.TRACKER_WORDS))
            self.assertEqual(list(garage.record_words(raw)), [w for w in words_of(e) if w not in garage.TRACKER_WORDS])
            self.assertIs(free is e, not hit[d])                     # a build without one is the entry itself
            self.assertIs(garage._tracker_free(e), free)             # kept per entry

    def test_stock_builds(self):
        got = sorted(garage.MODELS[mh]['name'] for mh, e in gs.STOCK.items() if set(words_of(e)) & set(garage.TRACKER_WORDS))
        self.assertEqual(len(got), 26)
        self.assertIn('vstr', got)
        self.assertFalse(any(ADV in words_of(e) for e in gs.STOCK.values()))   # the generator always took that one out
        for e in gs.STOCK.values():
            free = garage._tracker_free(e)
            raw, crc = garage._stock_record_raw(free)
            self.assertEqual((len(raw), len(garage.record_words(raw))), (free['bytes'], free['words']))
            self.assertEqual(list(garage.record_words(raw)), [w for w in words_of(e) if w not in garage.TRACKER_WORDS])

    def test_no_build_offered_carries_one(self):
        with mock.patch.object(garage, 'WRITE_TRACKERS', True):
            before = sorted(garage.MODELS[mh]['name'] for mh in garage.MODELS
                            if garage._donor(mh, False) and set(words_of(garage._donor(mh, False))) & set(garage.TRACKER_WORDS))
        self.assertEqual(len(before), 33)
        for n in ('vstr', 'toros', 'paragon', 'infernus2', 'hermes', 'cavalcade3'):
            self.assertIn(n, before)
        for mh in garage.MODELS:
            for ed in (False, True) if mh in garage.EDITIONS else (False,):
                d = garage._donor(mh, ed)
                if d is not None:
                    self.assertFalse(set(words_of(d)) & set(garage.TRACKER_WORDS), garage.MODELS[mh]['name'])
                    raw, _crc = garage._record_raw_bytes(d, key=0x12345678)
                    self.assertFalse(set(garage.record_words(raw)) & set(garage.TRACKER_WORDS))

    def test_police(self):
        self.assertIn(INT, gp.police_parts(BUFFALO6))
        self.assertIn(ADV, gp.police_parts(TEMPESTA))
        self.assertIn((ADV_ITEM, tracker_slot('tempesta'), False), gp.mod_rows(TEMPESTA))
        for mh in (TEMPESTA, BUFFALO6):
            words = words_of(garage._police_build(mh))
            self.assertEqual(list(words), [p for p in gp.police_parts(mh) if p not in garage.OMITTED_PARTS])
            self.assertFalse(set(words) & set(garage.TRACKER_WORDS))
            self.assertFalse(any(i in garage.TRACKER_ITEMS for i, _s, _e in garage._written_child_rows(mh, True)))
        self.assertEqual(len(garage._written_child_rows(TEMPESTA, True)), len(gp.mod_rows(TEMPESTA)) - 1)
        with mock.patch.object(garage, 'WRITE_TRACKERS', True):     # what 1.49.0 wrote: the integrated word kept
            self.assertIn(INT, words_of(garage._police_build(BUFFALO6)))
            self.assertNotIn(ADV, words_of(garage._police_build(TEMPESTA)))

    def test_a_tracker_word_is_never_written(self):
        bad = dict(garage._tracker_free(gs.STOCK[J('vstr')]))
        bad['parts_hex'] += struct.pack('<I', INT).hex()
        bad['words'] += 1
        bad['bytes'] += 4
        with self.assertRaises(fl.FeatureError) as e:
            garage._record_raw_bytes(bad)
        self.assertEqual(str(e.exception), 'verify_failed')
        with self.assertRaises(fl.FeatureError):
            garage._record_raw_bytes(gd.DONORS[J('toros')])           # a donor as it is in garagedata


class DropWords(unittest.TestCase):
    def test_garage_and_street_forms(self):
        for street in (False, True):
            raw = tp.record(street=street, words=(0x11111111, ADV, 0x22222222, INT))
            out, crc = garage.record_drop_words(raw, garage.TRACKER_WORDS)
            self.assertEqual(crc, zlib.crc32(out) & M32)
            self.assertEqual(garage.record_words(out), (0x11111111, 0x22222222))
            self.assertEqual(out, tp.record(street=street, words=(0x11111111, 0x22222222)))
            self.assertEqual(garage.record_plate(out)[::2], garage.record_plate(raw)[::2])
            back, _ = garage.record_add_words(out, (ADV, INT)) if not street else (None, None)
            if back is not None:                                      # the inverse of record_add_words (at the end)
                self.assertEqual(garage.record_words(back), (0x11111111, 0x22222222, ADV, INT))

    def test_nothing_to_drop_and_bad_layout(self):
        raw = tp.record()
        self.assertEqual(garage.record_drop_words(raw, garage.TRACKER_WORDS), (raw, zlib.crc32(raw) & M32))
        with self.assertRaises(fl.FeatureError):
            garage.record_drop_words(raw[:-1], garage.TRACKER_WORDS)


@unittest.skipUnless(HAVE[GAME], 'the game-written save A6a is not on this machine')
class AddsAreThe149CarLessItsTracker(unittest.TestCase):
    """Every add and replace writes what 1.49.0 wrote less exactly the tracker: 1.49.0's output with "untrack" applied
    is, section for section, what 1.50.0 writes (the file keeps the longer one's length, zeros at the end)."""
    def setUp(self):
        self.base = open(GAME, 'rb').read()

    def check(self, choice):
        new, log = garage.apply(self.base, choice)
        with mock.patch.object(garage, 'WRITE_TRACKERS', True):
            old, _ = garage.apply(self.base, choice)
        keys = [v['key'] for v in cars(old) if v['trackerKind']]
        self.assertEqual(len(keys), 1, choice)
        fixed, ulog = garage.apply(old, {'untrack': keys})
        self.assertTrue(same_save(fixed, new), choice)
        self.assertEqual([x['step'] for x in ulog], ['untrack'])
        self.assertFalse(any(v['trackerKind'] for v in cars(new)))
        return new, log

    def test_every_model_that_had_one(self):
        with mock.patch.object(garage, 'WRITE_TRACKERS', True):
            models = [mh for mh in garage.MODELS if garage._donor(mh, False) and
                      set(words_of(garage._donor(mh, False))) & set(garage.TRACKER_WORDS)]
        self.assertEqual(len(models), 33)
        for mh in models:
            self.check({'add': [{'model': '%08x' % mh, 'spot': FREE, 'record': 'donor'}], 'experimental': True})

    def test_police_looks_and_replacements(self):
        for mh in (TEMPESTA, BUFFALO6):
            new, log = self.check({'add': [{'model': '%08x' % mh, 'spot': FREE, 'record': 'donor', 'police': True}]})
            self.assertTrue([v for v in cars(new) if v['policeLook']])
            self.check({'replace': [{'key': PARKED, 'model': '%08x' % mh, 'police': True}]})
        self.check({'replace': [{'key': PARKED, 'model': '%08x' % J('vstr')}]})

    def test_a_car_without_one_is_written_as_before(self):
        for n in ('italirsx', 'dubsta', 'vigero3'):
            choice = {'add': [{'model': '%08x' % J(n), 'spot': FREE, 'record': 'donor'}]}
            new, _ = garage.apply(self.base, choice)
            with mock.patch.object(garage, 'WRITE_TRACKERS', True):
                self.assertEqual(garage.apply(self.base, choice)[0], new, n)


@unittest.skipUnless(HAVE_PS5TEST, "the owner's 1.45.0 PS5 test build isn't on this machine")
class ThePS5TestedPoliceCars(unittest.TestCase):
    def test_new_add_is_the_tested_save_with_the_tracker_taken_out(self):
        s2, s3, s4 = (open(PS5TEST + 'step%d.jsav' % i, 'rb').read() for i in (2, 3, 4))
        for base, tested, mh, spot, kind in ((s2, s3, TEMPESTA, '01c675fb:0', 'advanced'), (s3, s4, BUFFALO6, '01c675fb:1', 'integrated')):
            add = {'add': [{'model': '%08x' % mh, 'spot': spot, 'record': 'donor', 'police': True}]}
            # POLICE TRUNKS (1.59.1): the tested police '19 Buffalo had no trunk row; with the model's trunk left out the
            # add is still the tested car less its tracker, and the real add is that car plus exactly the trunk row
            with mock.patch.dict(garage.MODELS[mh], {'trunk': None if mh == BUFFALO6 else garage.MODELS[mh]['trunk']}):
                new, _ = garage.apply(base, add)
            hit = [v for v in cars(tested) if v['model'] == '%08x' % mh and v['trackerKind']]
            self.assertEqual([(v['trackerKind'], v['trackerEdit']) for v in hit], [(kind, True)])
            fixed, log = garage.apply(tested, {'untrack': [hit[0]['key']]})
            self.assertTrue(same_save(fixed, new), '%08x' % mh)
            now, _ = garage.apply(base, add)
            (_r0, k0), (_r1, k1) = new_row(base, new), new_row(base, now)
            extra = [(garage.TRUNK_ITEM[4], garage.S_TRUNK, False)] if mh == BUFFALO6 else []
            self.assertEqual(k1, sorted(k0 + extra), '%08x' % mh)
            self.assertEqual(changed_sections(new, now), {money.SEC_INV} if extra else set(), '%08x' % mh)
            self.assertEqual((log[0]['words'], log[0]['rows']), (0, 1) if mh == TEMPESTA else (1, 0))


class Untrack(unittest.TestCase):
    """The edit on synthetic saves: exactly the word and the row, refusals, no-op on re-apply."""
    def setUp(self):
        self.b = tu._make_garage_save([
            {'model': 'tempesta', 'spot': 0, 'key': 0x1001, 'words': (0x11111111, ADV, 0x22222222),
             'kids': [(J('slotid_trunk'), J('vehicle_trunk_storage_2')), (tracker_slot('tempesta'), ADV_ITEM)]},
            {'model': 'vstr', 'spot': 1, 'key': 0x1002, 'street': True, 'words': (0x33333333, INT)},
            {'model': 'toros', 'spot': 2, 'key': 0x1003, 'kids': [(tracker_slot('toros'), ADV_ITEM)]},
        ])

    def test_read(self):
        got = {v['key']: (v['trackerKind'], v['trackerEdit'], v['trackerWhy']) for v in cars(self.b)}
        self.assertEqual(got, {'00001001': ('advanced', True, None), '00001002': ('integrated', True, None),
                               '00001003': ('advanced', True, None)})

    def test_takes_out_exactly_the_word_and_the_row(self):
        out, log = garage.apply(self.b, {'untrack': ['00001001', '00001002', '00001003']})
        self.assertEqual([(x['key'], x['from'], x['words'], x['rows']) for x in log],
                         [('00001001', 'advanced tracker', 1, 1), ('00001002', 'integrated tracker', 1, 0),
                          ('00001003', 'advanced tracker', 0, 1)])
        self.assertFalse(any(v['trackerKind'] for v in cars(out)))
        s0, s1 = fl.Save(self.b), fl.Save(out)
        v0, v1 = (garage._view(s.text(money.SEC_INV)) for s in (s0, s1))
        gone = {r['guid'] for r in v0['rows'] if r['item'] == ADV_ITEM}
        self.assertEqual(len(gone), 2)
        self.assertEqual([(r['guid'], r['item'], r['slot'], r['parent_guid']) for r in v0['rows'] if r['guid'] not in gone],
                         [(r['guid'], r['item'], r['slot'], r['parent_guid']) for r in v1['rows']])
        self.assertEqual([{k: x for k, x in r['cols'].items() if k != garage.P} for r in v0['vehicles']],
                         [{k: x for k, x in r['cols'].items() if k != garage.P} for r in v1['vehicles']])
        r0, r1 = (fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS] for s in (s0, s1))
        raws = [bytes(r[garage.K_REC_BYTES]['$data']) for r in r1]
        self.assertEqual(raws[0], tp.record(words=(0x11111111, 0x22222222), spec='tempesta'))
        self.assertEqual(raws[1], tp.record(street=True, words=(0x33333333,), spec='vstr'))
        self.assertEqual(r1[2], r0[2])                                # a row only: the record as it was
        self.assertTrue(all(zlib.crc32(x) & M32 == r[garage.K_REC_CRC] & M32 for x, r in zip(raws, r1)))
        self.assertEqual(changed_sections(self.b, out), {money.SEC_INV, garage.SEC_VEH})
        self.assertEqual(garage.apply(out, {'untrack': ['00001001', '00001002', '00001003']}), (out, []))   # no-op

    def test_one_car_leaves_the_others_alone(self):
        out, log = garage.apply(self.b, {'untrack': [0x1002]})
        got = {v['key']: v['trackerKind'] for v in cars(out)}
        self.assertEqual(got, {'00001001': 'advanced', '00001002': None, '00001003': 'advanced'})
        self.assertEqual(changed_sections(self.b, out), {garage.SEC_VEH})   # a word only: the inventory as it was

    def test_with_a_plate_and_upgrades_in_the_same_edit(self):
        out, log = garage.apply(self.b, {'untrack': ['00001001'], 'plates': [{'key': '00001001', 'from': 'EN4  76T', 'to': 'ABC DEF'}],
                                         'upgrades': [{'key': '00001001', 'add': ['turbo']}]})
        self.assertEqual([x['step'] for x in log], ['untrack', 'plate', 'upgrade'])
        car = next(v for v in cars(out) if v['key'] == '00001001')
        self.assertEqual((car['trackerKind'], car['plate'], car['upgrades']['installed']), (None, 'ABC  DEF', ['turbo']))

    def test_refusals(self):
        for choice, code in (({'untrack': ['0000beef']}, 'stale_item'), ({'untrack': 'all'}, 'bad_request'),
                             ({'untrack': [True]}, 'bad_request'), ({'untrack': [0]}, 'bad_request'),
                             ({'untrack': 5}, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)
        # a tracker row at another slot, or two rows: not the game's shape, left alone (layout -> read_only)
        for kids in ([(J('slotid_trunk'), ADV_ITEM)], [(tracker_slot('toros'), ADV_ITEM), (tracker_slot('toros'), INT_ITEM)]):
            b = tu._make_garage_save([{'model': 'toros', 'spot': 0, 'key': 0x1001, 'kids': kids}])
            self.assertEqual([(v['trackerEdit'], v['trackerWhy']) for v in cars(b)], [(False, 'layout')])
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(b, {'untrack': ['00001001']})
            self.assertEqual(str(e.exception), 'read_only')
        # a record two rows name
        b = tu._make_garage_save([{'model': 'toros', 'spot': 0, 'key': 0x1001, 'words': (ADV,)},
                                  {'model': 'toros', 'spot': 1, 'key': 0x1001, 'words': (ADV,)}])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'untrack': ['00001001']})
        self.assertEqual(str(e.exception), 'record_shared')

    def test_a_car_without_one_is_skipped(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])
        self.assertEqual(garage.apply(b, {'untrack': ['00001001']}), (b, []))
        self.assertEqual([(v['trackerKind'], v['trackerEdit'], v['trackerWhy']) for v in cars(b)], [(None, False, None)])

    def test_not_copied_to_another_save(self):
        skipped = []
        self.assertEqual(copyedits._garage(self.b, {'untrack': ['00001001']}, skipped), {})


@unittest.skipUnless(HAVE[DELIVERED], "the owner's 1 Dec 2026 download isn't on this machine")
class OnCarsTheGameSaved(unittest.TestCase):
    """Cars Save Garage added that the game then delivered and saved, with the game's tracker words: parked ones are
    offered, the ones in a safehouse's parking only with experimental (1.56.0: trackerWhy 'parking', up to 1.55.0
    'not_parked')."""
    def test_every_parked_one(self):
        b = open(DELIVERED, 'rb').read()
        hit = [v for v in cars(b) if v['trackerKind']]
        ok = [v['key'] for v in hit if v['trackerEdit']]
        self.assertTrue(ok and len(ok) < len(hit))
        self.assertEqual({v['trackerWhy'] for v in hit if not v['trackerEdit']}, {'parking'})
        self.assertTrue(all(v['trackerExp'] for v in hit if not v['trackerEdit']))
        out, log = garage.apply(b, {'untrack': ok})
        self.assertEqual(len(log), len(ok))
        self.assertEqual(sorted(v['key'] for v in cars(out) if v['trackerKind']), sorted(v['key'] for v in hit if not v['trackerEdit']))
        self.assertEqual(changed_sections(b, out), {garage.SEC_VEH})
        self.assertEqual(garage.apply(out, {'untrack': ok}), (out, []))
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'untrack': [next(v['key'] for v in hit if not v['trackerEdit'])]})
        self.assertEqual(str(e.exception), 'experimental_only')      # 1.56.0: a safehouse's parking, with experimental


class PoliceVariants(unittest.TestCase):
    """The police variants (garage.py POLICE VARIANTS, from police-150) follow the same rule: written without a tracker,
    and a parked one that has one (another editor's, or the game's own on first build) can have it taken out."""
    def test_their_builds_and_rows_carry_none(self):
        self.assertEqual(len(gpv.BY_PRESET), 3)
        self.assertEqual(set(gpv.TRACKER_ITEMS), set(garage.TRACKER_ITEMS))
        self.assertTrue(garage.OMITTED_PARTS <= garage.VARIANT_OMITTED)
        for pre, x in gpv.BY_KEY.items():
            for write in (False, True):                              # new in 1.50.0: never one, whatever the switch
                with mock.patch.object(garage, 'WRITE_TRACKERS', write):
                    words = words_of(garage._police_build(x['model'], pre))
                    rows = garage._written_child_rows(x['model'], True, pre)
                self.assertFalse(set(words) & set(garage.TRACKER_WORDS), x['label'])
                self.assertFalse(any(i in garage.TRACKER_ITEMS for i, _s, _e in rows), x['label'])

    @unittest.skipUnless(HAVE[GAME], 'the game-written save A6a is not on this machine')
    def test_added_then_given_a_tracker_then_untracked(self):
        base = open(GAME, 'rb').read()
        for pre, x in gpv.BY_KEY.items():
            out, _ = garage.apply(base, {'add': [{'model': '%08x' % x['model'], 'spot': FREE, 'record': 'donor', 'police': True,
                                                  'variant': '%08x' % pre}], 'experimental': True})
            (car,) = [v for v in cars(out) if v['spotId'] == FREE]
            self.assertEqual((car['policeVariant'], car['trackerKind']), ('%08x' % pre, None), x['label'])
            # the record as another editor (or the game on first build) would leave it: the integrated word appended
            s = fl.Save(out)
            recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
            idx = next(i for i, r in enumerate(recs) if '%08x' % (r[garage.K_REC_ID] & M32) == car['key'])
            vt, _ = garage._write_record_edits(s.text(garage.SEC_VEH), recs, [], [{'index': idx, 'words': [INT]}])
            s.set_text(garage.SEC_VEH, vt)
            tracked = s.build()
            (car2,) = [v for v in cars(tracked) if v['spotId'] == FREE]
            self.assertEqual((car2['policeVariant'], car2['trackerKind'], car2['trackerEdit']), ('%08x' % pre, 'integrated', True))
            fixed, log = garage.apply(tracked, {'untrack': [car['key']]})
            self.assertTrue(same_save(fixed, out), x['label'])
            self.assertEqual(log[0]['from'], 'integrated tracker')


class RoofBars(unittest.TestCase):
    """garagepolice's note: each patrol list has one roof light bar part, a different one."""
    def test_each_list_has_its_own(self):
        bar1, bar2 = J('cmn_siren_roofbar1_01'), J('cmn_siren_roofbar1_02')
        self.assertEqual((bar1, bar2), (0x5d95d924, 0xb7ec0dd7))
        self.assertIn(bar1, gp.police_parts(TEMPESTA))
        self.assertNotIn(bar2, gp.police_parts(TEMPESTA))
        self.assertIn(bar2, gp.police_parts(BUFFALO6))
        self.assertNotIn(bar1, gp.police_parts(BUFFALO6))


class PoliceLookFlag(unittest.TestCase):
    """read() marks a car whose record is a police look, and no other."""
    def test_synthetic(self):
        words = tuple(gp.police_parts(BUFFALO6))
        b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': words},                        # the police look
            {'model': 'buffalo6', 'spot': 1, 'key': 0x1002},                                        # a plain one
            {'model': 'chavosxs', 'spot': 2, 'key': 0x1003, 'words': (0x11111111,) + gp.POLICE_MARKERS},   # not a police model
        ])
        flags = {v['key']: v['policeLook'] for v in cars(b)}
        self.assertEqual(sorted(flags.values()), [False, False, True])
        self.assertEqual({v['key']: v['trackerKind'] for v in cars(b)}['00001001'], 'integrated')   # 1.49.0's, as written
        one = tuple(w for w in words if w != gp.POLICE_MARKERS[0])                                  # a marker short
        b = tu._make_garage_save([{'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': one}])
        self.assertFalse(cars(b)[0]['policeLook'])

    @unittest.skipUnless(HAVE[GAME], 'the game-written save A6a is not on this machine')
    def test_added_cars(self):
        base = open(GAME, 'rb').read()
        self.assertFalse(any(v['policeLook'] for v in cars(base)))
        for mh in (TEMPESTA, BUFFALO6):
            out, _ = garage.apply(base, {'add': [{'model': '%08x' % mh, 'spot': FREE, 'record': 'donor', 'police': True}]})
            hit = [v for v in cars(out) if v['policeLook']]
            self.assertEqual([(v['model'], v['spotId'], v['trackerKind']) for v in hit], [('%08x' % mh, FREE, None)])

    @unittest.skipUnless(HAVE[REPLAYED], "the game's saves after the PS5 test aren't on this machine")
    def test_the_game_kept_the_look_and_the_tracker_when_it_saved_the_cars(self):
        # the game re-saved the tested police cars (1.45.0, trackers written) in the street form after they were
        # driven: the same parts, the '19 Buffalo's integrated tracker and the Tempesta's tracker row among them
        b = open(REPLAYED, 'rb').read()
        s = fl.Save(b)
        recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        by_id = {r[garage.K_REC_ID] & M32: garage._record_raw(r) for r in recs}
        v = garage._view(s.text(money.SEC_INV))
        seen = set()
        old_omitted = {0x41c9fac3, ADV}
        for r in v['vehicles']:
            raw = by_id.get(r['cols'][garage.V_KEY] & M32)
            mh = garage._record_model(raw)
            if mh not in (TEMPESTA, BUFFALO6):
                continue
            seen.add(mh)
            self.assertEqual(r['cols'][garage.V_BITS], garage.PARKED_BITS)
            self.assertEqual([t[0] for t in garage.record_tlvs(raw)], [2, 3, 4, 5, 6, 7, 8, 9])
            self.assertEqual(list(garage.record_words(raw)), [p for p in gp.police_parts(mh) if p not in old_omitted])
        self.assertEqual(seen, {TEMPESTA, BUFFALO6})
        got = sorted((v['label'], v['trackerKind'], v['trackerEdit']) for v in cars(b) if v['policeLook'])
        self.assertEqual([x[:2] for x in got], [("'19 Buffalo", 'integrated'), ('Tempesta', 'advanced')])
        self.assertEqual(gt.read(b)['state'], 'done')             # the test save had "¡Dale Mamba!" done


@unittest.skipUnless(HAVE[GAME], 'the game-written save A6a is not on this machine')
class PoliceLookIsThePlainCarButTheParts(unittest.TestCase):
    """A police '19 Buffalo writes what the plain car writes but for the record's parts."""
    def test_same_row_rows_and_sections_as_the_plain_car(self):
        base = open(GAME, 'rb').read()
        pol, _ = garage.apply(base, {'add': [{'model': '%08x' % BUFFALO6, 'spot': FREE, 'record': 'donor', 'police': True}]})
        plain, _ = garage.apply(base, {'add': [{'model': '%08x' % BUFFALO6, 'spot': FREE, 'record': 'donor'}]})
        (rp, kp), (rn, kn) = new_row(base, pol), new_row(base, plain)
        drop = (garage.G, garage.V_SERIAL, garage.V_KEY)
        self.assertEqual({k: x for k, x in rp['cols'].items() if k not in drop},
                         {k: x for k, x in rn['cols'].items() if k not in drop})
        # 1.59.1 (POLICE TRUNKS): the police look has the plain car's rows, its model's trunk among them
        self.assertEqual(kp, kn)
        self.assertIn((garage.TRUNK_ITEM[4], garage.S_TRUNK, False), kp)
        self.assertEqual(changed_sections(base, pol), changed_sections(base, plain))
        self.assertNotIn(garage.SEC_TRACK, changed_sections(base, pol))
        self.assertFalse({gt.SEC_UNLOCK, gt.SEC_AO, gt.SEC_SCP} & changed_sections(base, pol))


@unittest.skipUnless(HAVE[DIRTY_WORK], "the owner's 24 Nov 2026 backup is not on this machine")
class TrackerRemovalSwitchBeside(unittest.TestCase):
    """The save-wide tracker removal (1.48.0) is as it was, and doesn't touch an added car, before "¡Dale Mamba!"."""
    def setUp(self):
        self.base = open(DIRTY_WORK, 'rb').read()

    def test_the_switch_and_an_added_car(self):
        car, _ = garage.apply(self.base, {'add': [{'model': '%08x' % BUFFALO6, 'record': 'donor', 'police': True}]})
        r = garage.read(car)
        self.assertEqual(r['tracker']['state'], 'available')
        self.assertEqual(gt.read(car), gt.read(self.base))
        self.assertFalse(any(v['trackerKind'] for v in r['vehicles'] if v['policeLook']))
        both, log = garage.apply(self.base, {'add': [{'model': '%08x' % BUFFALO6, 'record': 'donor', 'police': True}],
                                             'tracker': True})
        then, _ = garage.apply(car, {'tracker': True})
        self.assertEqual(both, then)
        self.assertEqual(changed_sections(car, both), {gt.SEC_UNLOCK, gt.SEC_AO, gt.SEC_SCP})


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class ThePage(unittest.TestCase):
    def app(self):
        return (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_notes(self):
        app = self.app()
        head = '  const GA_TRACKER_KIND = '
        code = app[app.index(head):app.index('\n', app.index('  const gaAddNote = ')) + 1]
        script = r"""
const drafts = {f: {untrack: {'00001001': true}}};
const gaDraft = f => drafts[f];
""" + code + r"""
const out = {
  adv: gaTrackerNote('f', {key: '00001002', trackerKind: 'advanced', trackerEdit: true, trackerWhy: null}),
  std: gaTrackerNote('f', {key: '00001003', trackerKind: 'integrated', trackerEdit: true, trackerWhy: null}),
  staged: gaTrackerNote('f', {key: '00001001', trackerKind: 'advanced', trackerEdit: true, trackerWhy: null}),
  away: gaTrackerNote('f', {key: '00001004', trackerKind: 'advanced', trackerEdit: false, trackerWhy: 'not_parked'}),
  odd: gaTrackerNote('f', {key: '00001005', trackerKind: 'integrated', trackerEdit: false, trackerWhy: 'layout'}),
  none: gaTrackerNote('f', {key: '00001006', trackerKind: null}),
  add: gaAddNote(true), plain: gaAddNote(false)};
console.log(JSON.stringify(out));
"""
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertIn('advanced tracker', out['adv'])
        self.assertIn('standard tracker', out['std'])
        self.assertIn('The tracker comes out when you save.', out['staged'])
        for k in ('adv', 'std', 'staged', 'add'):   # what a PS5 showed (the owner's test, 5 Dec 2026), with someasshole's credit
            self.assertIn('Tested on a PS5: a mod shop took cars Save Garage added without a tracker, and cars it took the tracker out of (someasshole found what a tracker is).', out[k])
            self.assertNotIn('Not tested on our PS5 yet', out[k])
        self.assertIn('parked in one of your garages', out['away'])
        self.assertIn('can’t take this tracker out', out['odd'])
        self.assertIn('without a tracker', out['add'])
        self.assertEqual((out['none'], out['plain']), ('', ''))
        for k in out:
            self.assertNotIn('—', out[k])

    def test_wiring(self):
        app = self.app()
        for s in ("gaTrackerNote(s.file, c.v) : rep ? gaAddNote(rep.police) : c?.pick ? gaAddNote(c.pick.police)",
                  "gaAddNote(picks.some(([, a]) => a.police))", "data-act=\"ga-untrack\"", "if (a === 'ga-untrack')",
                  "...(untrack.length ? {untrack} : {})", "v.key === k && v.trackerEdit || v.key === k && v.trackerExp && gaExpSaved())) delete g.untrack[k]",
                  "'Remove tracker'", "'Keep the tracker'"):
            self.assertIn(s, app)
        # 1.50.0's first notes are gone, and the 1.49.0 switch is as it was
        for s in ('gaModNote', 'gaModKind', 'GA_MOD_POLICE', 'GA_MOD_EMERGENCY', 'even with tracker removal unlocked',
                  'emergency vehicle either', 'ga-tracker-on', 'gaPoliceTracker'):
            self.assertNotIn(s, app)
        self.assertIn('Lets a mod shop customise cars with an advanced tracker before Randy’s Mamba mission. Experimental: Randy may not offer that mission afterwards.', app)

    def test_every_language_has_the_sentences(self):
        app = self.app()
        en = ['Save Garage adds them without a tracker, so a mod shop should customise them.',
              'Tested on a PS5: a mod shop took cars Save Garage added without a tracker, and cars it took the tracker out of (someasshole found what a tracker is).',
              'This car has an advanced tracker, so a mod shop can refuse it.',
              'This car has a standard tracker, so a mod shop can refuse it.',
              'Save Garage adds it without a tracker, so a mod shop should customise it.',
              'Save Garage takes a tracker out only of a car parked in one of your garages.',
              'Save Garage can’t take this tracker out: the car’s record isn’t laid out the way it expects.',
              'The tracker comes out when you save.', 'Remove tracker', 'Keep the tracker',
              'Tested on a PS5: both cars arrive with the police look and can be fuelled.']
        gone = ['A player found on a PS5 that a mod shop won’t customise a police car, even with tracker removal unlocked.',
                'A mod shop took cars with the tracker taken out, tested on a PS5 by someasshole.', 'Not tested on our PS5 yet.',
                'A mod shop likely won’t customise an emergency vehicle either.',
                'Tracker removal will be unlocked too.', 'Unlock tracker removal for this save to fix that.']
        for s in en:
            self.assertIn(s, app)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s, (f.name, s))
                self.assertNotIn('—', d[s])
            self.assertIn('someasshole', d[en[1]], f.name)
            for s in gone:
                self.assertNotIn(s, d, f.name)


if __name__ == '__main__':
    unittest.main()
