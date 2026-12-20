"""Vehicle share codes and vehicle files (engine/vehicleshare.py, docs/vehicle-share.md; EXPERIMENTAL): the code's
round trip, every way a code or a file is refused, the checksum catching a typo anywhere, the frozen tables, the
shortening against every build Save Garage has, and a shared car going from one synthetic save into another (a free
spot, a replaced car, the same save) and reading back exactly, with nothing else changed. Synthetic saves only
(test_garage_upgrades' fixture): nothing from a real save."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import base64
import copy
import json
import random
import re
import struct
import unittest
import zlib

import synth
import featurelib as fl
import garage as g
import garagelooks as gl
import garagemods as gm
import money
import savedit
import standoutdata as sd
import vehiclenames as vn
import vehicleshare as vs
import vehicleshare_data as vd
import sharecode2 as sc2
import test_garage_upgrades as tu
import test_garage_remove as tr
from test_vehicles_all_discovered import veh_save

ROOT = pathlib.Path(__file__).resolve().parents[1]
M32 = 0xffffffff
H = {m['name']: mh for mh, m in g.MODELS.items()}
KEY = 0x1001
TRUNK = (g.J('slotid_trunk'), g.J('vehicle_trunk_storage_4'))
TURBO = g.UPGRADES['turbo']
TURBO_ROW = (g.J('slotid_vmod_chavosxs_base_induction'), TURBO['item'])
WEAR = (g.J('slotid_vmod_chavosxs_base_wear_engine'), 0xf976a238)
PAINT = (g.J('slotid_vmod_chavosxs_base_respray_ext_roof'), 0x5eed5eed)       # an item no table has: written raw
ODD = (0x0badc0de, 0x1badf00d)                                                # a slot no suffix makes: written raw
TRACKER_ROW = (g.J('slotid_vmod_chavosxs_base_tracker'), 0x24532939)
DREAM, CAR = 0x18da80ad, 0xf476ce8c                                           # VEH_LAST_NAME_19 "Dream", _6 "Car"
PLATE_WORD = 0x8ef0e7d4                                                       # a plate_text word ("BN8  21X")
DONOR = vs.bases(H['chavosxs'])[0][2]
# the frozen tables' CRC-32s, pinned here too: a changed table would read old codes wrongly
WORDS_CRC, ITEMS_CRC = 0x781d0181, 0xe3e01cdf


def err(fn, *a, **k):
    try:
        fn(*a, **k)
    except fl.FeatureError as e:
        return str(e)
    return None


def car_save(words=None, plate=b'GT3  RSS', name=(DREAM, CAR), preset=0x25fd8a86, extra=(), tracker=True, cargo=True,
             second='comet7', paint_qty=1):
    """A garage with a modded Chavos XS at spot 0 (key 1001: a name, a preset, mod rows, a tracker row, a trunk with a
    bag in it), a Comet S2 at spot 1 (key 1002) and spot 2 free."""
    kids = [TRUNK, TURBO_ROW, WEAR, PAINT, ODD] + ([TRACKER_ROW] if tracker else []) + list(extra)
    ws = tuple(DONOR[:60]) + (TURBO['word'], 0x13572468, 0x2468ace0) + tuple(DONOR[70:120]) if words is None else words
    cars = [{'model': 'chavosxs', 'spot': 0, 'key': KEY, 'plate': plate, 'words': ws, 'kids': kids}]
    if second:
        cars.append({'model': second, 'spot': 1, 'key': 0x1002})
    b = tu._make_garage_save(cars)
    s = fl.Save(b)
    p = fl.payload(s.text(g.SEC_INV), g.SEC_INV)
    inv = p[g.K_INVS][0]
    main, veh = inv[money.K_MAIN], inv[g.K_VEH]
    veh[g.V_B3]['$data'][0], veh[g.V_A5]['$data'][0] = g._s32(name[0]), g._s32(name[1])
    veh[g.V_PRESET]['$data'][0] = g._s32(preset)
    sl = main[g.S]['$data']
    pw = sl.index(WEAR[0])
    main[g.F][pw] = True                                       # an equipped row
    main[g.Q]['$data'][sl.index(PAINT[0])] = paint_qty         # 3: a quantity other than 1 (the code carries it; an import refuses it)
    if cargo:                                                  # a bag in the trunk: cargo, not shared
        parents = inv[money.K_PARENTS]['$data']
        tg = main[g.G]['$data'][sl.index(TRUNK[0])]
        main[g.G]['$data'].append(tu.PREFIX | 900)
        main[g.P]['$data'].append(len(parents))
        parents.append(tg)
        main[g.I]['$data'].append(0x970d49ae)
        main[g.S]['$data'].append(0x334bdc73)
        main[g.Q]['$data'].append(1)
        main[g.F].append(False)
        inv[money.K_ITEMS]['$data'].append(((len(main[g.G]['$data']) - 1) << 4) | 1)
    s.set_text(g.SEC_INV, synth.code_section(g.SEC_INV, p))
    return with_compendium(s.build())


def with_compendium(b):
    """The save with the vehicle compendium and its stats (test_vehicles_all_discovered), as the add path needs them."""
    s, c = fl.Save(b), fl.Save(veh_save())
    return synth.container([(h, s.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(e[0], data) for e, data in zip(c.ents, c.secs)])


def a_car(**k):
    c = {'model': '%08x' % H['chavosxs'], 'preset': '25fd8a86', 'name': ['18da80ad', 'f476ce8c'], 'plate': 'GT3  RSS',
         'words': ['%08x' % w for w in DONOR[:50]] + ['13572468'],
         'rows': [['%08x' % TRUNK[1], '%08x' % TRUNK[0], False, 1], ['5eed5eed', '%08x' % PAINT[0], True, 7],
                  ['1badf00d', '0badc0de', False, 1]]}
    c.update(k)
    return c


def rebody(code, fn):
    """The code with its bytes (less the CRC) changed by fn and a CRC that adds up again."""
    data = code.split('-', 1)[1]
    raw = base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))[:-4]
    body = fn(raw)
    crc = zlib.crc32(b'SGV1' + body) & M32
    return 'SGV1-' + base64.urlsafe_b64encode(body + struct.pack('>I', crc)).decode().rstrip('=')


def v2_code(fields):
    """An SGV2 code from raw bit fields [(value, nbits)] with the right checksum."""
    w = vs.sc2.Writer()
    for x, n in fields:
        w.put(x, n)
    return 'SGV2-' + vs.sc2.to_base62('SGV2', *w.bits())


def bits_code(fields):
    """A code from raw bit fields [(value, nbits)] with the right CRC (to reach the content checks)."""
    w = vs._Writer()
    for x, n in fields:
        w.put(x, n)
    body = w.data()
    return 'SGV1-' + base64.urlsafe_b64encode(body + struct.pack('>I', zlib.crc32(b'SGV1' + body) & M32)).decode().rstrip('=')


class Tables(unittest.TestCase):
    def test_frozen_tables(self):
        def crc(vals):
            return zlib.crc32(b''.join(struct.pack('<I', v) for v in vals)) & M32
        self.assertEqual((crc(vd.WORDS), crc(vd.ITEMS)), (vd.WORDS_CRC, vd.ITEMS_CRC))
        self.assertEqual((vd.WORDS_CRC, vd.ITEMS_CRC), (WORDS_CRC, ITEMS_CRC))
        self.assertEqual(len(set(vd.WORDS)), len(vd.WORDS))
        self.assertEqual(len(set(vd.ITEMS)), len(vd.ITEMS))
        self.assertEqual(vd.SUFFIXES[:3], ('aerial_mounts', 'aerials', 'body_kit'))
        self.assertEqual(len(vd.SUFFIXES), 72)
        for w in list(g.TRACKER_WORDS) + [vs.MARKER]:
            self.assertNotIn(w, vs.WORD_INDEX)
        for it in g.TRACKER_ITEMS:
            self.assertNotIn(it, vs.ITEM_INDEX)

    def test_names(self):
        self.assertEqual(len(vn.NAMES), 119)
        self.assertEqual(sum(1 for x in vn.NAMES if x[0].startswith('VEH_NAME_')), 56)
        for label, h, en in vn.NAMES:
            self.assertEqual(g.J(label.lower()) & M32, h, label)
            self.assertTrue(en and not vs.CTRL.search(en))
        self.assertEqual(vn.text(285345881, 1729014), 'Dragway Turbo')       # as the owner's save shows them
        self.assertEqual(vn.text(416972973, -193540468), 'Dream Car')
        self.assertIsNone(vn.text(0, 0))
        self.assertEqual(vn.text(0, CAR), 'Car')
        self.assertIsNone(vn.word(12345))


class Code(unittest.TestCase):
    def test_round_trip(self):
        for car in (a_car(), a_car(preset='00000000', name=['00000000', '00000000']), a_car(plate='BOB  RU\x00'),
                    a_car(plate='BOB  RU '), a_car(plate=' SX 661 ', name=['00000000', 'f476ce8c']),
                    a_car(rows=[]), a_car(words=['deadbeef']), a_car(rows=[['00000001', '00000002', True, 65535]])):
            code = vs.encode(car)
            self.assertRegex(code, r'^SGV2-[0-9A-Za-z]+$')                       # 1.57.0: letters and digits only
            self.assertEqual(vs.decode(code), vs.check_car(car))
            self.assertEqual(vs.decode(vs.encode(car, use_base=False)), vs.check_car(car))
            self.assertEqual(vs.decode('  `' + code[:20] + '\n' + code[20:] + '`  '), vs.check_car(car))
            old = vs.encode_v1(car)                                                 # the SGV1 code still reads
            self.assertRegex(old, r'^SGV1-[A-Za-z0-9_-]+$')
            self.assertEqual(vs.decode(old), vs.check_car(car))
            self.assertEqual(vs.decode(vs.encode_v1(car, use_base=False)), vs.check_car(car))
            self.assertLessEqual(len(code), len(old) + 2)

    def test_example_in_the_docs(self):
        doc = (ROOT / 'docs' / 'vehicle-share.md').read_text('utf-8')
        code = next(line.strip() for line in doc.splitlines() if re.fullmatch(r'SGV1-[A-Za-z0-9_-]+', line.strip()))
        car = vs.decode(code)
        self.assertEqual(car['model'], '%08x' % H['chavosxs'])
        self.assertEqual(vs.encode_v1(car), code)
        self.assertIn(json.dumps(car['plate']), doc)
        new = next(line.strip() for line in doc.splitlines() if re.fullmatch(r'SGV2-[0-9A-Za-z]+', line.strip()))
        self.assertEqual(vs.decode(new), car)                                       # the same car, as SGV2
        self.assertEqual(vs.encode(car), new)

    def test_parse_errors(self):
        good, old = vs.encode(a_car()), vs.encode_v1(a_car())
        cases = {
            'share_empty': ['', '   ', '``', None],
            'share_too_long': ['SGV1-' + 'A' * 9000, 'x' * 40000],
            'share_not_code': ['hello', 'SGV-AAAA', 'SG1-AAAA', 'https://example.com/SGV1-x'],
            'share_outfit_code': ['SG1-L-y-YvfAAAAUTiHJACXWG6WwDrKGmPAKUKekY', 'sg1-j-AAAA'],
            'share_version': ['SGV3-' + good[5:], 'SGV0-AAAA'],
            'share_checksum': [good[:-1], good + 'A', good[:10] + '!' + good[11:], 'SGV1-A', 'SGV1-AAAAA',
                               good[:-4] + ('AAAA' if good[-4:] != 'AAAA' else 'BBBB'), 'SGV2-', 'SGV2-A', 'SGV2-0' + good[5:],
                               good[:12] + '_' + good[13:], good[:12] + '-' + good[13:], 'SGV2-' + 'Z' * 6,
                               good.replace('SGV2-', 'SGV1-'), old[:-1], old + 'A', old.replace('SGV1-', 'SGV2-')],
        }
        for code, texts in cases.items():
            for t in texts:
                self.assertEqual(err(vs.decode, t), code, repr(t)[:60])
        # a last character whose unused bits differ: the same bytes, written another way
        data = old[5:]
        if len(data) % 4:
            last = vs.B64.pattern and 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
            i = last.index(data[-1])
            other = last[i ^ 1]
            self.assertEqual(err(vs.decode, 'SGV1-' + data[:-1] + other), 'share_checksum')

    def test_bad_content_behind_a_good_checksum(self):
        good = vs.encode_v1(a_car())                                     # SGV1 codes as 1.56.0 wrote them
        mh = H['chavosxs']
        self.assertEqual(err(vs.decode, rebody(good, lambda b: b[:-3])), 'share_bad_code')            # bytes missing
        self.assertEqual(err(vs.decode, rebody(good, lambda b: b + b'\x00\x00')), 'share_bad_code')  # left over
        self.assertEqual(err(vs.decode, rebody(good, lambda b: b[:-1] + bytes([b[-1] | 1]) if b[-1] & 1 == 0 else b)),
                         'share_bad_code')                                                          # padding not 0
        self.assertEqual(err(vs.decode, bits_code([])), 'share_checksum')                 # nothing but a CRC
        self.assertEqual(err(vs.decode, bits_code([(0, 8)])), 'share_bad_code')
        head = [(mh, 32), (0, 1), (0, 1)]
        one_word = [(0, 2), (1, 1), (0b111, 3), (0x12345678, 32), (1, 1)]                     # 1 raw word, 0 rows
        self.assertIsNotNone(vs.decode(bits_code(head + [(0, 2)] + one_word)))
        self.assertEqual(err(vs.decode, bits_code(head + [(3, 2)] + one_word)), 'share_bad_code')       # plate kind 3
        self.assertEqual(err(vs.decode, bits_code([(mh, 32), (0, 1), (1, 1), (120, 7), (1, 7), (0, 2)] + one_word)),
                         'share_bad_code')                                                              # name 120
        self.assertEqual(err(vs.decode, bits_code([(mh, 32), (0, 1), (1, 1), (0, 7), (0, 7), (0, 2)] + one_word)),
                         'share_bad_code')                                                              # a name of no word
        two_same = [(0, 2), (0b010, 3), (0b111, 3), (0x12345678, 32), (0b111, 3), (0x12345678, 32), (1, 1)]
        self.assertEqual(err(vs.decode, bits_code(head + [(0, 2)] + two_same)), 'share_bad_code')     # a word twice
        zero = [(0, 2), (1, 1), (0b111, 3), (0, 32), (1, 1)]
        self.assertEqual(err(vs.decode, bits_code(head + [(0, 2)] + zero)), 'share_bad_code')         # a 0 word
        past = [(0, 2), (1, 1), (0b110, 3), (0x7fff, 15), (1, 1)]
        self.assertEqual(err(vs.decode, bits_code(head + [(0, 2)] + past)), 'share_bad_code')         # past the table
        garage_slot = [(0, 2), (1, 1), (0b111, 3), (0x12345678, 32), (0b010, 3), (1, 1), (0x1234, 32), (0b111, 3),
                       (g.S_GARAGE, 32), (0, 1), (0, 1)]
        self.assertEqual(err(vs.decode, bits_code(head + [(0, 2)] + garage_slot)), 'share_bad_code')   # a garage slot
        self.assertEqual(err(vs.decode, bits_code([(0x01020304, 32), (0, 1), (0, 1), (0, 2)] + one_word)),
                         'share_unknown_model')
        # words written against a build this Save Garage has differently
        with_base = [(mh, 32), (0, 1), (0, 1), (0, 2), (2, 2), (vs._fingerprint(DONOR) ^ 1, 16), (0, 1), (len(DONOR), 8)]
        self.assertEqual(err(vs.decode, bits_code(with_base)), 'share_base_changed')
        missing = [(mh, 32), (0, 1), (0, 1), (0, 2), (1, 2), (0, 16), (1, 1), (1, 1), (1, 1), (1, 1)]
        self.assertEqual(err(vs.decode, bits_code(missing)), 'share_base_changed')                    # no stock build

    def test_sgv2_bad_content_behind_a_good_checksum(self):
        mh = H['chavosxs']
        t = 1
        model = (sc2.index('models', t)[mh], sc2.ref_width('models', t))
        one_word = [(0, 2), (1, 1), (0b111, 3), (0x12345678, 32), (1, 1)]          # 1 raw word, 0 rows
        head = [(1, 1), model, (0, 1), (0, 1), (0, 2)]
        self.assertIsNotNone(vs.decode(v2_code(head + one_word)))
        n_models = sc2.D.VERSIONS[0]['models']
        cases = {
            'bits left over': head + one_word + [(0, 1)],
            'short': head + one_word[:-1],
            'plate kind 3': [(1, 1), model, (0, 1), (0, 1), (3, 2)] + one_word,
            'name 120': [(1, 1), model, (0, 1), (1, 1), (120, 7), (1, 7), (0, 2)] + one_word,
            'a name of no word': [(1, 1), model, (0, 1), (1, 1), (0, 7), (0, 7), (0, 2)] + one_word,
            'a model index past the table': [(1, 1), (n_models + 1, sc2.ref_width('models', t)), (0, 1), (0, 1), (0, 2)] + one_word,
            'a word twice': head + [(0, 2), (0b010, 3), (0b111, 3), (0x12345678, 32), (0b111, 3), (0x12345678, 32), (1, 1)],
            'a 0 word': head + [(0, 2), (1, 1), (0b111, 3), (0, 32), (1, 1)],
            'a garage slot': head + [(0, 2), (1, 1), (0b111, 3), (0x12345678, 32), (0b010, 3), (0b111, 3), (g.S_GARAGE, 32),
                                     (vs._v2(t)[2][vd.ITEMS[0]], len(vs._v2(t)[3]).bit_length()), (0, 1), (0, 1)],
            'an item index past the table': head + [(0, 2), (1, 1), (0b111, 3), (0x12345678, 32), (0b010, 3), (0b10, 2),
                                                    (len(vs._v2(t)[3]) + 1, len(vs._v2(t)[3]).bit_length()), (0, 1), (0, 1)],
        }
        for what, fields in cases.items():
            with self.subTest(what):
                self.assertEqual(err(vs.decode, v2_code(fields)), 'share_bad_code')
        self.assertEqual(err(vs.decode, v2_code([(1, 1), (n_models, sc2.ref_width('models', t)), (0x01020304, 32), (0, 1), (0, 1), (0, 2)] + one_word)),
                         'share_unknown_model')
        with_base = [(1, 1), model, (0, 1), (0, 1), (0, 2), (2, 2), (vs._fingerprint(DONOR) ^ 1, 16), (0, 1), (len(DONOR), 8)]
        self.assertEqual(err(vs.decode, v2_code(with_base)), 'share_base_changed')
        w = sc2.Writer()
        w.gamma(sc2.SETS)                                                            # a table set newer than this one's
        self.assertEqual(err(vs.decode, v2_code([(w.v, w.n), model, (0, 1), (0, 1), (0, 2)] + one_word)), 'share_version')

    def test_a_row_item_is_named_by_the_cars_own_word(self):
        # a mod-shop row whose item is the item of the car's word for that slot: 1 bit (garagemods.ITEM, ROWITEMS)
        T = vs._v2(1)
        m = g.MODELS[H['chavosxs']]
        w, (it, sfx) = next((w, x[0]) for w, x in T[5].items() if w in DONOR and x)
        slot = '%08x' % (g.J('slotid_vmod_%s_base_%s' % (m['name'], sfx)) & M32)
        car = a_car(words=['%08x' % x for x in DONOR], rows=[['%08x' % it, slot, False, 1]])
        plain = a_car(words=['%08x' % x for x in DONOR], rows=[])
        self.assertEqual(vs.decode(vs.encode(car)), vs.check_car(car))
        bits = lambda c: sc2.from_base62('SGV2', vs.encode(c)[5:])[1]
        self.assertLessEqual(bits(car) - bits(plain), 1 + 1 + len(T[4]).bit_length() + 2 + 2)   # slot, item, flags

    def test_sgv2_typo_anywhere_is_caught(self):
        abc = sc2.BASE62
        rnd = random.Random(7)
        for car in (a_car(), a_car(words=['%08x' % w for w in DONOR])):
            code = vs.encode(car)
            for i in range(len(code)):
                for c in rnd.sample(abc, 3) if i >= 5 else ['X', '3']:
                    if c == code[i]:
                        continue
                    t = code[:i] + c + code[i + 1:]
                    self.assertIn(err(vs.decode, t), ('share_checksum', 'share_not_code', 'share_version', 'share_outfit_code'), (i, c))
            for i in range(5, len(code) - 1):                                       # two characters swapped
                if code[i] != code[i + 1]:
                    self.assertEqual(err(vs.decode, code[:i] + code[i + 1] + code[i] + code[i + 2:]), 'share_checksum')

    def test_a_typo_anywhere_is_caught(self):
        abc = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
        rnd = random.Random(7)
        for car in (a_car(), a_car(words=['%08x' % w for w in DONOR])):
            code = vs.encode_v1(car)
            for i in range(len(code)):
                for c in rnd.sample(abc, 3) if i >= 5 else ['X', '2']:
                    if c == code[i]:
                        continue
                    t = code[:i] + c + code[i + 1:]
                    self.assertIn(err(vs.decode, t), ('share_checksum', 'share_not_code', 'share_version', 'share_outfit_code'),
                                  (i, c))
            # two characters swapped
            for i in range(5, len(code) - 1):
                if code[i] != code[i + 1]:
                    self.assertEqual(err(vs.decode, code[:i] + code[i + 1] + code[i] + code[i + 2:]), 'share_checksum')

    def test_shortening_round_trips_every_build(self):
        rnd = random.Random(1)
        seen = 0
        for mh in sorted({m for m in g.MODELS}):
            for kind, key, base in vs.bases(mh):
                words = list(base)
                variants = [words]
                if len(words) > 8:                                   # a few parts changed, as a player's car would be
                    w2 = list(words)
                    del w2[3:5]
                    w2[len(w2) // 2:len(w2) // 2] = [0x0f0f0f0f, vd.WORDS[5] if vd.WORDS[5] not in w2 else 0x0e0e0e0e]
                    rnd.shuffle(w2[-6:])
                    variants.append([x for i, x in enumerate(w2) if x not in w2[:i]])
                for ws in variants:
                    car = a_car(model='%08x' % mh, words=['%08x' % w for w in ws], rows=[])
                    code = vs.encode(car)
                    self.assertEqual(vs.decode(code)['words'], car['words'], (hex(mh), kind, key))
                    self.assertLessEqual(len(code), len(vs.encode(car, use_base=False)))
                seen += 1
        self.assertGreater(seen, 300)
        # a car that is a build exactly is a short code
        so = next(iter(sd.RECIPES.items()))
        exact = vs.encode(a_car(model='%08x' % so[0][0], words=['%08x' % w for w in so[1]['parts']], rows=[]))
        self.assertLess(len(exact), 50)
        self.assertEqual(vs._code_base(exact), 'build')

    def test_every_look_and_recipe_reads_back(self):
        for (mh, key), r in list(sd.RECIPES.items()) + list(gl.LOOKS.items()):
            rows = [['%08x' % it, '%08x' % sl, eq, 1] for it, sl, eq in r['children']]
            car = a_car(model='%08x' % mh, preset='%08x' % r['saved_preset'], words=['%08x' % w for w in r['parts']],
                        rows=rows)
            self.assertEqual(vs.decode(vs.encode(car)), vs.check_car(car))


class File(unittest.TestCase):
    def test_round_trip(self):
        cars = [dict(a_car(), label="Chavos XS", note='my daily'), a_car(plate='BOB  RU ')]
        text = vs.build_file(cars)
        back = vs.parse_file(text)
        self.assertEqual(back[0]['label'], 'Chavos XS')
        self.assertEqual([{k: c[k] for k in vs.CAR_KEYS} for c in back], [vs.check_car(c) for c in [a_car(), a_car(plate='BOB  RU ')]])
        self.assertEqual(vs.parse_file(text.encode('utf-8')), back)
        self.assertEqual(vs.read({'file': text}), back)
        self.assertEqual(vs.read({'code': vs.encode(a_car())}), [vs.check_car(a_car())])

    def test_refused(self):
        ok = json.loads(vs.build_file([a_car()]))

        def f(fn):
            o = copy.deepcopy(ok)
            fn(o)
            return json.dumps(o)

        cases = [
            ('share_bad_file', 'not json'), ('share_bad_file', '[]'), ('share_bad_file', 'NaN'),
            ('share_bad_file', f(lambda o: o.update(format='save-garage-outfits'))),
            ('share_version', f(lambda o: o.update(version=2))),
            ('share_bad_file', f(lambda o: o.update(extra=1))),
            ('share_bad_file', f(lambda o: o.update(vehicles=[]))),
            ('share_bad_file', f(lambda o: o['vehicles'][0].update(evil=1))),
            ('share_bad_file', f(lambda o: o['vehicles'][0].update(label='<script>'))),
            ('share_bad_file', f(lambda o: o['vehicles'][0].update(note='x' * 101))),
            ('share_bad_file', f(lambda o: o['vehicles'][0].update(model='0x123456'))),
            ('share_bad_file', f(lambda o: o['vehicles'][0].update(plate='ab  cdef'))),
            ('share_bad_file', f(lambda o: o['vehicles'][0].update(name=['deadbeef', '00000000']))),
            ('share_bad_file', f(lambda o: o['vehicles'][0]['words'].append(o['vehicles'][0]['words'][0]))),
            ('share_bad_file', f(lambda o: o['vehicles'][0]['rows'].append(['00000001', '%08x' % g.SPOT[0], False, 1]))),
            ('share_bad_file', f(lambda o: o['vehicles'][0]['rows'].append(['00000001', o['vehicles'][0]['rows'][0][1], False, 1]))),
            ('share_bad_file', f(lambda o: o['vehicles'][0]['rows'][0].__setitem__(3, 0))),
            ('share_bad_file', f(lambda o: o['vehicles'][0]['rows'][0].__setitem__(2, 1))),
            ('share_bad_file', f(lambda o: o['vehicles'][0].update(words=['%08x' % i for i in range(1, 1100)]))),
            ('share_bad_file', b'\xff\xfe'),
            ('share_too_big', f(lambda o: o.update(vehicles=o['vehicles'] * 41))),
            ('share_too_big', 'x' * (vs.MAX_FILE + 1)),
        ]
        for code, text in cases:
            self.assertEqual(err(vs.parse_file, text), code, str(text)[:80])
        self.assertEqual(err(vs.read, {}), 'share_empty')


class ExportImport(unittest.TestCase):
    def setUp(self):
        self.b = car_save()

    def car_of(self, b, key, **k):
        return vs.export(b, key, parking=True, **k)

    def test_export_drops_tracker_cargo_and_keeps_the_rest(self):
        x = vs.export(car_save(paint_qty=3), '00001001')
        car = x['car']
        self.assertEqual(car['name'], ['18da80ad', 'f476ce8c'])
        self.assertEqual(x['appName'], 'Dream Car')
        self.assertEqual(car['preset'], '25fd8a86')
        self.assertEqual(car['plate'], 'GT3  RSS')
        self.assertEqual(x['dropped'], {'trackerWords': 0, 'marker': 0, 'plateWords': 0, 'trackerRows': 1, 'cargoRows': 1,
                                        'spec': 0})
        self.assertEqual([r[1] for r in car['rows']], ['%08x' % s for s, _ in (TRUNK, TURBO_ROW, WEAR, PAINT, ODD)])
        self.assertEqual(car['rows'][2][2:], [True, 1])
        self.assertEqual(car['rows'][3][2:], [False, 3])
        self.assertEqual(vs.decode(x['code']), car)
        self.assertLess(x['length'], x['plainLength'])
        self.assertLessEqual(x['length'], x['tablesLength'])

    def test_plate_words(self):
        ws = tuple(DONOR[:40]) + (PLATE_WORD, g.ADVANCED_TRACKER, vs.MARKER)
        held = vs.export(car_save(words=ws), '00001001')                    # a plate of its own: the word goes
        self.assertNotIn('%08x' % PLATE_WORD, held['car']['words'])
        self.assertEqual(held['dropped']['plateWords'], 1)
        self.assertEqual(held['dropped']['trackerWords'], 1)
        self.assertEqual(held['dropped']['marker'], 1)
        ph = vs.export(car_save(words=ws, plate=b'BOB  RU\x00'), '00001001')   # no plate of its own: the word is the plate
        self.assertIn('%08x' % PLATE_WORD, ph['car']['words'])
        self.assertEqual(ph['car']['plate'], 'BOB  RU\x00')
        self.assertIsNone(ph['plate'])
        # imported as it is, the word stays; imported with a plate written, it goes
        out, _ = g.apply(self.b, {'shared': [{'code': ph['code'], 'spot': self.free_spot(self.b)}], 'experimental': True})
        self.assertIn('%08x' % PLATE_WORD, self.car_of(out, self.new_key(out))['car']['words'])
        out, log = g.apply(self.b, {'shared': [{'code': ph['code'], 'spot': self.free_spot(self.b), 'plate': 'ABC 123'}],
                                    'experimental': True})
        back = self.car_of(out, self.new_key(out))
        self.assertNotIn('%08x' % PLATE_WORD, back['car']['words'])
        self.assertEqual(back['plate'], 'ABC  123')

    def free_spot(self, b):
        return next(s['id'] for s in g.read(b)['spots'] if s['free'])

    def new_key(self, out, old=None):
        before = {c['key'] for c in g.read(old or self.b)['vehicles']}
        return next(c['key'] for c in g.read(out)['vehicles'] if c['key'] not in before)

    def check_only_the_car_changed(self, before, out, key, replaced=None):
        v0, v1 = g._view(fl.Save(before).text(g.SEC_INV)), g._view(fl.Save(out).text(g.SEC_INV))

        def rows(v):
            return {r['guid']: (r['list'], r['parent_guid'], r['item'], r['slot'], r.get('qty'), r.get('eq'),
                                {k: x for k, x in r.get('cols', {}).items() if k != g.P}) for r in v['by_guid'].values()}
        gone = set()
        if replaced:
            r0 = next(r for r in v0['vehicles'] if r['cols'][g.V_KEY] & M32 == int(replaced, 16))
            gone = {r['guid'] for r in g._subtree(v0, r0['guid'])}
        r1 = next(r for r in v1['vehicles'] if r['cols'][g.V_KEY] & M32 == int(key, 16))
        new = {r['guid'] for r in g._subtree(v1, r1['guid'])}
        a, b = rows(v0), rows(v1)
        self.assertEqual({k: x for k, x in a.items() if k not in gone}, {k: x for k, x in b.items() if k not in new})

        def recs(x):
            s = fl.Save(x)
            return {r[g.K_REC_ID] & M32: r for r in fl.payload(s.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]}
        ra, rb = recs(before), recs(out)
        self.assertEqual({k: x for k, x in ra.items() if k != (int(replaced, 16) if replaced else None)},
                         {k: x for k, x in rb.items() if k != int(key, 16)})
        s0, s1 = fl.Save(before), fl.Save(out)
        changed = {e[0] & M32 for e, x, y in zip(s0.ents, s0.secs, s1.secs) if x != y}
        import vehicles_compendium as vc                    # as an add: the model owned and listed in the compendium
        self.assertLessEqual(changed, {g.SEC_INV, g.SEC_VEH, fl.STATS, vc.SEC})

    def test_into_a_free_spot_of_another_save(self):
        x = vs.export(self.b, '00001001')
        other = car_save(second='tulip', tracker=False, cargo=False, name=(0, 0), preset=0, plate=b'AAA  111')
        # the other save has the same car at spot 0: take it out first, so its spot is free too
        other, _ = g.apply(other, {'remove': ['00001001']})
        spot = self.free_spot(other)
        out, log = savedit.apply(other, {'garage': {'shared': [{'code': x['code'], 'spot': spot}], 'experimental': True}})
        step = next(e for e in log if e.get('step') == 'shared')
        self.assertTrue(step['experimental'])
        self.assertTrue(step['tested'])
        self.assertEqual(step['appName'], 'Dream Car')
        self.assertEqual(step['plate'], 'GT3  RSS')
        back = self.car_of(out, step['key'])
        self.assertEqual(back['car'], x['car'])
        self.check_only_the_car_changed(other, out, step['key'])
        r = next(c for c in g.read(out)['vehicles'] if c['key'] == step['key'])
        self.assertEqual((r['appName'], r['plate'], r['spotId']), ('Dream Car', 'GT3  RSS', spot))
        self.assertEqual(r['nameWords'], ['18da80ad', 'f476ce8c'])
        # no identity of the sender: fresh GUIDs, serial and key
        v = g._view(fl.Save(out).text(g.SEC_INV))
        row = next(rr for rr in v['vehicles'] if rr['cols'][g.V_KEY] & M32 == int(step['key'], 16))
        self.assertEqual(row['cols'][g.V_BITS], g.PARKED_BITS)
        self.assertEqual(row['cols'][g.V_OWNER], 0)
        self.assertNotEqual(step['key'], '00001001')
        # applying the same edit again with the spot it took changes nothing
        again, _ = g.apply(out, {'shared': [{'code': x['code'], 'spot': spot}], 'experimental': True})
        self.assertEqual(again, out)

    def test_replacing_a_car_of_another_model(self):
        x = vs.export(self.b, '00001001')
        out, log = g.apply(self.b, {'shared': [{'code': x['code'], 'replace': '00001002'}], 'experimental': True})
        steps = [e['step'] for e in log if e.get('what') == 'garage']
        self.assertEqual(steps[:2], ['remove', 'shared'])
        key = next(e for e in log if e.get('step') == 'shared')['key']
        self.assertEqual(self.car_of(out, key)['car'], x['car'])
        self.check_only_the_car_changed(self.b, out, key, replaced='00001002')
        moved = next(c for c in g.read(out)['vehicles'] if c['key'] == key)
        old = next(c for c in g.read(self.b)['vehicles'] if c['key'] == '00001002')
        self.assertEqual(moved['spotId'], old['spotId'])

    def test_into_the_same_save_and_over_itself(self):
        x = vs.export(self.b, '00001001')
        out, _ = g.apply(self.b, {'shared': [{'code': x['code']}], 'experimental': True})     # the first free spot
        key = self.new_key(out)
        self.assertEqual(self.car_of(out, key)['car'], x['car'])
        self.check_only_the_car_changed(self.b, out, key)
        out2, _ = g.apply(self.b, {'shared': [{'car': x['car'], 'replace': '00001001'}], 'experimental': True})
        key2 = self.new_key(out2)
        self.assertEqual(self.car_of(out2, key2)['car'], x['car'])
        self.check_only_the_car_changed(self.b, out2, key2, replaced='00001001')

    def test_name_and_plate_before_import(self):
        x = vs.export(self.b, '00001001')
        out, log = g.apply(self.b, {'shared': [{'code': x['code'], 'plate': 'SG 007', 'name': ['11020859', '00000000']}],
                                    'experimental': True})
        back = self.car_of(out, self.new_key(out))
        self.assertEqual(back['plate'], 'SG   007')
        self.assertEqual(back['appName'], 'Dragway')
        self.assertEqual(back['car']['words'], x['car']['words'])
        self.assertEqual(err(g.apply, self.b, {'shared': [{'code': x['code'], 'plate': 'TOO LONGX'}], 'experimental': True}),
                         'plate_too_long')
        self.assertEqual(err(g.apply, self.b, {'shared': [{'code': x['code'], 'name': ['12345678', '00000000']}],
                                               'experimental': True}), 'share_bad_code')

    def test_the_file_goes_in_the_same_way(self):
        x = vs.export(self.b, '00001001')
        cars = vs.parse_file(vs.build_file([dict(x['car'], label='Chavos XS')]))
        car = {k: cars[0][k] for k in vs.CAR_KEYS}
        out, _ = g.apply(self.b, {'shared': [{'car': car}], 'experimental': True})
        self.assertEqual(self.car_of(out, self.new_key(out))['car'], x['car'])

    def test_import_refusals(self):
        x = vs.export(self.b, '00001001')
        code = x['code']

        def go(entry, exp=True, b=None):
            return err(g.apply, b or self.b, {'shared': [entry], 'experimental': exp})

        self.assertEqual(go({'code': code}, exp=False), 'experimental_only')
        self.assertEqual(go({'code': code, 'spot': '%s:0' % g.read(self.b)['vehicles'][0]['spotId'].split(':')[0]}), 'spot_taken')
        self.assertEqual(go({'code': code, 'replace': '0000abcd'}), None)              # no such car: a clean no-op
        self.assertEqual(go({'code': code, 'spot': 'zz'}), 'bad_spot')
        self.assertEqual(go({'code': code, 'car': x['car']}), 'bad_request')
        self.assertEqual(go({'code': code, 'spot': self.free_spot(self.b), 'replace': '00001002'}), 'bad_request')
        self.assertEqual(go({'code': 'SG1-L-y-YvfAAAAUTiHJACXWG6WwDrKGmPAKUKekY'}), 'share_outfit_code')
        full, _ = g.apply(self.b, {'shared': [{'code': code}], 'experimental': True})
        self.assertEqual(go({'code': code}, b=full), 'no_free_spot')

        def car(**k):
            return {'car': dict(x['car'], **k)}
        self.assertEqual(go(car(model='01020304')), 'share_unknown_model')
        self.assertEqual(go(car(model='%08x' % g.J('crane'))), 'model_held_back')
        self.assertEqual(go(car(model='%08x' % H['dominatorbuggy'])), 'share_edition_car')
        self.assertEqual(go(car(model='%08x' % H['deviant'], rows=[])), 'share_edition_missing')
        self.assertEqual(go(car(words=x['car']['words'] + ['%08x' % g.INTEGRATED_TRACKER])), 'share_tracker')
        self.assertEqual(go(car(words=x['car']['words'] + ['%08x' % vs.MARKER])), 'share_tracker')
        self.assertEqual(go(car(rows=x['car']['rows'] + [['24532939', '00000077', False, 1]])), 'share_tracker')
        self.assertEqual(go(car(rows=x['car']['rows'] + [['00000077', '%08x' % TRACKER_ROW[0], False, 1]])), 'share_tracker')
        # another model's body part is no refusal since truckcode-160 (vehicleshare PARTS FROM OTHER CARS IN A CODE:
        # kept in a slot this model has, left out otherwise; tests/test_truckcode_160.py); another model's row still is
        foreign = self.foreign_body_part(H['chavosxs'])
        self.assertEqual(go(car(words=x['car']['words'] + ['%08x' % foreign])), None)
        other_slot = '%08x' % (g.J('slotid_vmod_comet7_base_bumper_f') & M32)
        self.assertEqual(go(car(rows=x['car']['rows'] + [['00000077', other_slot, False, 1]])), 'share_wrong_part')
        # ROWS UNDER A CAR: a row that is no car's (a gun or garment, another vehicle, a count other than 1, a trunk or
        # registration row that isn't one) is refused, whatever the code says
        import itemcatalog as ic
        gun = next(i['id'] for i in ic.ITEMS if i['k'] == 'weapon')
        garment = next(i for i in ic.ITEMS if i['k'] == 'clothing')
        rows = x['car']['rows']
        for bad in ([gun, '0badc0d1', False, 1], ['%08x' % g.MODELS[H['comet7']]['item'], '0badc0d1', False, 1],
                    ['0badf00e', garment['s'], False, 1], ['0badf00e', '0badc0d1', False, 2],
                    [garment['id'], '0badc0d1', False, 1], ['0badf00e', '%08x' % g.S_REGISTRATION, True, 1],
                    ['%08x' % g.REGISTRATION_ITEM, '%08x' % g.S_REGISTRATION, False, 1],
                    ['%08x' % g.REGISTRATION_ITEM, '0badc0d1', True, 1]):
            self.assertEqual(go(car(rows=rows + [bad])), 'share_foreign_row', bad)
        trunk = next(i for i, r in enumerate(rows) if r[1] == '%08x' % g.S_TRUNK)
        for bad in (['0badf00e', '%08x' % g.S_TRUNK, False, 1], [rows[trunk][0], '%08x' % g.S_TRUNK, True, 1]):
            self.assertEqual(go(car(rows=rows[:trunk] + [bad] + rows[trunk + 1:])), 'share_foreign_row', bad)
        self.assertEqual(go(car(rows=rows + [[rows[trunk][0], '0badc0d1', False, 1]])), 'share_foreign_row')
        self.assertEqual(go({'code': vs.export(car_save(paint_qty=3), '00001001')['code']}), 'share_foreign_row')
        # the registration row the game writes under the edition cars, and a trunk of size 10 (a game-written Toros)
        ok = rows[:trunk] + [['%08x' % (g.J('vehicle_trunk_storage_10') & M32), '%08x' % g.S_TRUNK, False, 1]] + \
            rows[trunk + 1:] + [['%08x' % g.REGISTRATION_ITEM, '%08x' % g.S_REGISTRATION, True, 1]]
        self.assertIsNone(vs.catalogue_check(vs.check_car(dict(x['car'], rows=ok)))['variant'])
        # a shared rim or tow hitch of another model is no sign of a wrong code (the owner's cars carry them)
        rim = next(w for mh, sl in gm.MODS.items() if mh != H['chavosxs'] and 'rims' in sl for w in gm.words(sl['rims'][0])
                   if w not in vs._own_words(H['chavosxs']))
        self.assertIsNone(vs.catalogue_check(vs.check_car(dict(x['car'], words=x['car']['words'] + ['%08x' % rim])))['variant'])

    def foreign_body_part(self, mh):
        own = vs._own_words(mh)
        for other, slots in gm.MODS.items():
            if other != mh and 'bumper_f' in slots:
                for w in gm.words(slots['bumper_f'][0]):
                    if w not in own:
                        return w
        self.fail('no foreign part')

    def elegy_save(self, model='elegy', serial=None, rec_model=None):
        """A garage with one car at spot 0 (key 1001; a '90 Elegy unless model says otherwise), spots 1 and 2 free.
        serial / rec_model: the row's serial and the record's model, as the GTA+ Elegy has them (EDITION COPIES)."""
        mh = H[model]
        b = tu._make_garage_save([{'model': model, 'spot': 0, 'key': KEY, 'plate': b'ELE  090',
                                   'words': tuple(vs.bases(mh)[0][2][:40]) if vs.bases(mh) else (0x11111111,),
                                   'kids': [(g.J('slotid_trunk'), g.J('vehicle_trunk_storage_%d' % g.game_trunk(mh)))]}])
        s = fl.Save(b)
        if serial is not None:
            p = fl.payload(s.text(g.SEC_INV), g.SEC_INV)
            p[g.K_INVS][0][g.K_VEH][g.V_SERIAL]['$data'][0] = g._s32(serial)
            s.set_text(g.SEC_INV, synth.code_section(g.SEC_INV, p))
        if rec_model is not None:
            p = fl.payload(s.text(g.SEC_VEH), g.SEC_VEH)
            rec = p[g.K_RECORDS][0]
            raw = bytearray(rec[g.K_REC_BYTES]['$data'])
            struct.pack_into('<I', raw, 20, rec_model)
            rec[g.K_REC_BYTES]['$data'], rec[g.K_REC_CRC] = list(raw), zlib.crc32(bytes(raw)) & M32
            s.set_text(g.SEC_VEH, synth.code_section(g.SEC_VEH, p))
        return with_compendium(s.build())

    def test_a_normal_elegy_shares_and_imports(self):
        # GitHub #425: the GTA+ Elegy and Yago's '90 Elegy share the model J('elegy'); only the GTA+ copy is refused
        e = g.EDITIONS[H['elegy']]
        b = self.elegy_save()
        r = next(c for c in g.read(b)['vehicles'] if c['key'] == '00001001')
        self.assertIsNone(r['shareWhy'])
        self.assertTrue(r['shareable'])
        x = vs.export(b, '00001001')
        self.assertEqual(x['car']['model'], '%08x' % H['elegy'])
        self.assertEqual(vs.catalogue_check(vs.check_car(x['car']))['model'], '%08x' % H['elegy'])
        self.assertIsNone(vs.preview(self.b, x['car'])['refused'])
        out, log = g.apply(self.b, {'shared': [{'code': x['code']}], 'experimental': True})
        step = next(s for s in log if s.get('step') == 'shared')
        self.assertEqual(self.car_of(out, step['key'])['car'], x['car'])
        # the GTA+ Elegy itself: its record's variant model, its serial, or both; and a code holding its kit
        for k in ({'rec_model': 0x88093e1b}, {'serial': e['serial']}, {'rec_model': 0x88093e1b, 'serial': e['serial']}):
            gta = self.elegy_save(**k)
            self.assertEqual(next(c for c in g.read(gta)['vehicles'] if c['key'] == '00001001')['shareWhy'],
                             'share_edition_car', k)
            self.assertEqual(err(vs.export, gta, '00001001'), 'share_edition_car', k)
        kit = dict(x['car'], rows=x['car']['rows'] + [['%08x' % e['kit'], '%08x' % e['kit_slot'], True, 1]])
        self.assertEqual(err(g.apply, self.b, {'shared': [{'car': kit}], 'experimental': True}), 'share_edition_car')
        # the other edition cars are refused by model, as before (their records name their own catalogue model)
        for name in ('dominatorbuggy', 'stanier55'):
            ed = self.elegy_save(name)
            self.assertEqual(next(c for c in g.read(ed)['vehicles'] if c['key'] == '00001001')['shareWhy'],
                             'share_edition_car', name)
            self.assertEqual(err(vs.export, ed, '00001001'), 'share_edition_car', name)
            self.assertEqual(err(g.apply, self.b, {'shared': [{'car': dict(x['car'], model='%08x' % H[name], rows=[])}],
                                                   'experimental': True}), 'share_edition_car', name)

    def test_edition_model_into_a_save_with_the_edition(self):
        x = vs.export(self.b, '00001001')
        car = dict(x['car'], model='%08x' % H['deviant'], rows=[])
        with_ed, _ = g.apply(self.b, {'add': [{'model': '%08x' % H['dominatorbuggy'], 'edition': True}]})
        out, log = g.apply(with_ed, {'shared': [{'car': car}], 'experimental': True})
        self.assertTrue(any(e.get('step') == 'shared' for e in log))
        p = vs.preview(self.b, car)
        self.assertEqual(p['refused'], 'share_edition_missing')

    def test_export_refusals(self):
        self.assertEqual(err(vs.export, self.b, '0000abcd'), 'stale_item')
        self.assertEqual(err(vs.export, self.b, 'zz'), 'bad_request')
        phone = tr._make_phone_save([{'model': 'comet7', 'storage': 'pool', 'key': 0x2001, 'serial': 0x7001}])
        self.assertEqual(err(vs.export, phone, '00002001'), 'share_not_parked')
        tracked = tr._make_phone_save([], tracked_serials=(0x5000,))
        self.assertEqual(err(vs.export, tracked, '00001001'), 'vehicle_active')
        s = fl.Save(self.b)
        s.set_text(g.SEC_VEH, synth.code_section(g.SEC_VEH, {g.K_RECORDS: [
            r for r in fl.payload(s.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS] if r[g.K_REC_ID] != KEY]}))
        self.assertEqual(err(vs.export, s.build(), '00001001'), 'share_no_record')
        r = {c['key']: c for c in g.read(self.b)['vehicles']}
        self.assertTrue(r['00001001']['shareable'])
        self.assertIsNone(r['00001001']['shareWhy'])

    def test_preview(self):
        x = vs.export(self.b, '00001001')
        p = vs.preview(self.b, x['car'])
        self.assertIsNone(p['refused'])
        self.assertEqual(p['summary']['appName'], 'Dream Car')
        self.assertEqual(p['summary']['plate'], 'GT3  RSS')
        self.assertIn('Turbo', p['summary']['upgrades'])
        self.assertEqual(p['summary']['trunk'], 4)
        self.assertEqual(p['check']['label'], g.model_label(H['chavosxs']))
        t = vs.preview(self.b, x['car'], {'spot': self.free_spot(self.b)})
        self.assertTrue(any(e.get('step') == 'shared' for e in t['trial']['log']))
        t = vs.preview(self.b, x['car'], {'spot': g.read(self.b)['vehicles'][0]['spotId']})
        self.assertEqual(t['trial']['refused'], 'spot_taken')


class Api(unittest.TestCase):
    """POST /api/garage/share and /api/garage/import (engine/app.py), through the app's handler without a server."""
    def setUp(self):
        import tempfile
        import app
        import test_api_guards as ag
        self.app, self.request = app, ag.request
        self.tmp = tempfile.TemporaryDirectory()
        (pathlib.Path(self.tmp.name) / 'SARC0001').write_bytes(car_save())
        self.slot = {'file': ag.SLOT, 'inner': 'SARC0001', 'dir': self.tmp.name, 'modified': False}
        self.state = {'console': ag.CONSOLE, 'session': self.tmp.name, 'slots': [self.slot], 'localEdit': False}
        app.CACHE.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, path, body):
        from unittest.mock import patch
        with patch.dict(self.app.STATE, self.state):
            return self.request('POST', path, dict(body, file=self.slot['file']))

    def test_share_then_import(self):
        status, out = self.post('/api/garage/share', {'key': '00001001'})
        self.assertEqual(status, 200)
        car = out['cars'][0]
        self.assertTrue(car['code'].startswith('SGV2-'))
        self.assertEqual(car['appName'], 'Dream Car')
        self.assertEqual(vs.parse_file(out['file'])[0]['label'], car['label'])
        self.assertTrue(out['experimental'])
        status, imp = self.post('/api/garage/import', {'code': car['code']})
        self.assertEqual(status, 200)
        p = imp['cars'][0]
        self.assertIsNone(p['refused'])
        self.assertEqual(p['car'], car['car'])
        self.assertEqual(p['code'], car['code'])
        spot = next(s['id'] for s in g.read(car_save())['spots'] if s['free'])
        status, imp = self.post('/api/garage/import', {'car': car['car'], 'target': {'spot': spot}, 'plate': 'NEW 123'})
        log = imp['cars'][0]['trial']['log']
        self.assertEqual(next(e for e in log if e.get('step') == 'shared')['plate'], 'NEW  123')
        status, imp = self.post('/api/garage/import', {'text': out['file']})
        self.assertEqual(len(imp['cars']), 1)

    def test_refusals(self):
        self.assertEqual(self.post('/api/garage/share', {'key': '0000dead'})[1]['refused'], 'stale_item')
        self.assertEqual(self.post('/api/garage/share', {'keys': []})[1]['refused'], 'bad_request')
        self.assertEqual(self.post('/api/garage/import', {'code': 'SGV1-AAAA'})[1]['refused'], 'share_checksum')
        self.assertEqual(self.post('/api/garage/import', {})[1]['refused'], 'share_empty')
        from unittest.mock import patch
        with patch.dict(self.app.STATE, self.state):
            self.assertEqual(self.request('POST', '/api/garage/import', {'code': 'x', 'file': 'nope'})[1]['error'], 'bad_slot')

    def test_every_share_code_has_words_on_the_page(self):
        src = (ROOT / 'engine' / 'vehicleshare.py').read_text('utf-8')
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        codes = set(re.findall(r"_err\('([a-z_]+)'", src))
        self.assertIn('share_wrong_part', codes)
        self.assertIn('share_foreign_row', codes)
        for c in codes:
            self.assertIn('save_%s:' % c, js, c)


if __name__ == '__main__':
    unittest.main()
