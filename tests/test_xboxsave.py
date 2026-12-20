"""Xbox-format saves (engine/xboxsave.py, EXPERIMENTAL, not tested on an Xbox yet).

Every save here is made up and every key value is made up: the values that decrypt the game's saves are never part of
Save Garage. RealSaves runs the same checks on real decrypted PS5 saves and the real values when both are given:

  SAVEGARAGE_XBOX_KEYS=<the key file>  SAVEGARAGE_XBOX_TESTDATA=<a folder of decrypted slot folders>  [SAVEGARAGE_XBOX_LIMIT=n]
"""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import hashlib
import json
import os
import random
import struct
import unittest

import synth
import money
import savedit
import xboxsave as X

# Made-up key values: any values work for the format, and these are not the game's.
KEYS = X.Keys(bytes(range(32)), bytes(range(0x40, 0x50)), tuple(0x01010101 * i for i in range(1, 9)),
              tuple(0x10203040 + i for i in range(8)))
OTHER_STATES = KEYS._replace(inner=tuple(w ^ 1 for w in KEYS.inner))   # another trailer key
OTHER_AES = KEYS._replace(key=bytes(range(1, 33)))                     # another cipher key, same trailer key
CODE, SCRIPT = '$0x7a47cb05', '$0x24d043f2'


def section(wrapper, h, payload):
    return json.dumps({wrapper: {'$0x%08x' % h: payload}}, separators=(',', ':')).encode()


def jsav_like(code, script):
    """A JSAV laid out as the game writes it: the index, 8 zero bytes, {"CodeSaveBlocks":[ the code sections ],
    "ScriptSaveBlocks":[ the script sections ]} with CRLF between them, zero padding to 16. code, script: [(hash, text)]."""
    secs = list(code) + list(script)
    out = bytearray(b'JSAV' + struct.pack('<III', 3, len(code), len(script)) + bytes(20 * len(secs)) + bytes(8))
    out += b'{"CodeSaveBlocks":[\r\n'
    ents = []
    for i, (h, text) in enumerate(secs):
        if i:
            out += b'],\r\n"ScriptSaveBlocks":[\r\n' if i == len(code) else b',\r\n'
        ents.append((h, 1, 0, len(out), len(text)))
        out += text
    out += b']\r\n}'
    out += bytes(-len(out) % 16)
    for i, e in enumerate(ents):
        struct.pack_into('<5I', out, 16 + 20 * i, *e)
    return bytes(out)


def sample_jsav(extra=0):
    """A small story save: the game version, a stats section and some filler the LZ4 block can pack."""
    stats = synth.stats_section([('int32', 'studied', 'animals', 'story000', 12),
                                 ('float', 'totalprogressmade', 0, 'story000', 32.67),
                                 ('int32', 'studied', 'weapons', 'story000', 3)])
    filler = {'$0x%08x' % (0x1000 + i): {'$data': [i, i * 7, 'x' * (i % 13)], 'flag': i % 2 == 0} for i in range(60 + extra)}
    return jsav_like([(0x029bbf82, section(CODE, 0x029bbf82, {'$data': 'build 1.0.2'})),
                      (money.SEC_STAT, stats),
                      (0x3000010d, section(CODE, 0x3000010d, filler))],
                     [(0x1ed95b5e, section(SCRIPT, 0x1ed95b5e, {'$0xfc48fc80': True, 'n': list(range(40))}))])


def template(version=X.PS5, slot='SARC0003', title='(Test) Slam Dunk', index=3, autosave=False, when=1795098284,
             list_param=0x001ca430, percent=32.67, kind=1, mode=3, flags=0x180):
    """A story save's 0x170-byte ASAV header, laid out as the game writes it, with a valid checksum."""
    h = bytearray(X.HDR)
    h[:4] = b'ASAV'
    struct.pack_into('<7I', h, 4, version, kind, mode, flags, X.HDR, 0, 0)
    struct.pack_into('<Q', h, 0x20, when)
    t = title.encode('utf-16-le')
    h[0x28:0x28 + len(t)] = t
    s = slot.encode()
    h[0x128:0x128 + len(s)] = s
    struct.pack_into('<II', h, 0x150, 0x10000 if autosave else 0, list_param)
    struct.pack_into('<f', h, 0x158, percent)
    struct.pack_into('<I', h, 0x15C, index)
    struct.pack_into('<I', h, 0x160, X.header_checksum(h))
    return bytes(h)


def rechecksum(b):
    b = bytearray(b)
    struct.pack_into('<I', b, 0x160, X.header_checksum(b))
    return bytes(b)


def reseal(b, ct, keys=KEYS, **fields):
    """b's header with fields changed (offset: u32 value), ciphertext ct, a fresh checksum and trailer."""
    head = bytearray(b[:X.HDR])
    for off, v in fields.get('u32', {}).items():
        struct.pack_into('<I', head, off, v)
    return X._seal(head, ct, keys)


class Primitives(unittest.TestCase):
    def test_joaat_signed_is_the_name_hash_on_ascii(self):
        for name in ('currency_cash', 'bank_checking', 'slotid_currency_cash_20000'):
            self.assertEqual(X.joaat_signed(name.encode(), 0), money.joaat(name))

    def test_joaat_signed_counts_high_bytes_as_negative(self):
        def ref(data, seed, chars='b'):                          # 'b': signed chars, as the game reads them
            x = seed
            for v in struct.unpack('%d%s' % (len(data), chars), data):
                x = (x + v) % 2 ** 32
                x = (x + x * 1024) % 2 ** 32
                x ^= x >> 6
            x = (x + x * 8) % 2 ** 32
            x ^= x >> 11
            return (x + x * 32768) % 2 ** 32
        rnd = random.Random(7)
        for n in (1, 2, 5, 64, 368):
            data = bytes(rnd.randrange(256) for _ in range(n))
            self.assertEqual(X.joaat_signed(data, X.SEED), ref(data, X.SEED))
        self.assertNotEqual(X.joaat_signed(b'\xff', 0), ref(b'\xff', 0, 'B'))   # unsigned chars would differ

    def test_sha256_resumes_where_one_block_left_it(self):
        iv = (0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19)
        rnd = random.Random(3)
        for n in (0, 1, 55, 56, 63, 64, 65, 119, 120, 1000, 4097):
            first, rest = bytes(rnd.randrange(256) for _ in range(64)), bytes(rnd.randrange(256) for _ in range(n))
            self.assertEqual(X.sha256_resume(X._sha256_blocks(iv, first), rest), hashlib.sha256(first + rest).digest())

    def test_lz4_round_trips(self):
        rnd = random.Random(5)
        cases = [b'', b'a', b'abcdefghijkl', b'x' * 100000, bytes(range(256)) * 300, sample_jsav(),
                 bytes(rnd.randrange(256) for _ in range(5000)), b'{"$0x1":1,"$0x2":2}' * 999]
        for src in cases:
            block = X.lz4_compress(src)
            self.assertEqual(X.lz4_decompress(block), src)
            self.assertTrue(block.endswith(src[-5:]))              # the last 5 bytes stay literals, as the format wants
        self.assertLess(len(X.lz4_compress(sample_jsav())), len(sample_jsav()) // 2)

    def test_lz4_refuses_damaged_blocks(self):
        good = X.lz4_compress(b'hello hello hello hello hello world')
        for bad in (b'\x0f\x01\x00',                     # a match before any output
                    b'\x10a\x05\x00',                    # offset past the output
                    b'\x10a\x00\x00',                    # offset 0
                    b'\x50ab',                           # literals past the end
                    good[:-3], b'\xf0', b'\x1fa\x01\x00'):
            with self.assertRaises(X.XboxSaveError) as e:
                X.lz4_decompress(bad)
            self.assertEqual(e.exception.code, 'xbox_bad_lz4')
        with self.assertRaises(X.XboxSaveError):
            X.lz4_decompress(X.lz4_compress(b'z' * 10000), limit=9999)

    def test_pkcs7(self):
        for n in range(0, 40):
            data = bytes(range(n))
            padded = X.pkcs7_pad(data)
            self.assertEqual(len(padded) % 16, 0)
            self.assertEqual(X.pkcs7_unpad(padded), data)
        self.assertIsNone(X.pkcs7_unpad(b'\x00' * 16))
        self.assertIsNone(X.pkcs7_unpad(b'\x02' * 15 + b'\x03'))


class Container(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jsav = sample_jsav()
        cls.ps5 = X.encode(cls.jsav, template(), KEYS)
        cls.xbox = X.convert(cls.ps5, KEYS, X.XBOX)

    def test_a_container_gives_its_jsav_back_with_the_header_kept(self):
        jsav, h = X.decode(self.ps5, KEYS)
        self.assertEqual(jsav, self.jsav)
        self.assertEqual((h.version, h.kind, h.mode, h.flags, h.slot, h.title, h.index, h.time, h.list_param),
                         (1, 1, 3, 0x180, 'SARC0003', '(Test) Slam Dunk', 3, 1795098284, 0x001ca430))
        self.assertAlmostEqual(h.percent, 32.67, places=4)
        self.assertEqual((h.clear, h.decoded, h.end), (X.HDR + len(X.lz4_compress(self.jsav)), X.HDR + len(self.jsav),
                                                       len(self.ps5)))

    def test_ps5_to_xbox_changes_the_version_checksum_and_trailer_only(self):
        a, b = self.ps5, self.xbox
        self.assertEqual(len(a), len(b))
        changed = {i for i in range(len(a)) if a[i] != b[i]}
        allowed = set(range(4, 8)) | set(range(0x160, 0x164)) | set(range(len(a) - X.TAG, len(a)))
        self.assertTrue(changed <= allowed and changed & set(range(4, 8)), sorted(changed - allowed)[:5])
        self.assertEqual(X.parse_header(b).version, X.XBOX)
        self.assertTrue(X.parse_header(b).checksum_ok)
        self.assertEqual(X.decode(b, KEYS)[0], self.jsav)

    def test_ps5_to_xbox_and_back_is_byte_identical(self):
        self.assertEqual(X.convert(self.xbox, KEYS, X.PS5), self.ps5)
        self.assertEqual(X.convert(self.ps5, KEYS, X.PS5), self.ps5)        # to the same platform: unchanged

    def test_jsav_to_xbox_and_back(self):
        fresh = X.encode(self.jsav, self.xbox, KEYS)
        self.assertEqual(X.parse_header(fresh).version, X.XBOX)
        self.assertEqual(X.decode(fresh, KEYS)[0], self.jsav)
        self.assertEqual(fresh, self.xbox)          # same JSAV and header: the same bytes, the packing is deterministic

    def test_the_ps5_autosave_file_is_2_mib(self):
        auto = X.encode(self.jsav, template(slot='SARC0015', index=15, autosave=True, title='(Autosave) Test'), KEYS)
        old = bytes(range(256)) * (X.PS5_AUTOSAVE_SIZE // 256)
        f = X.to_ps5_autosave_file(auto, old)
        self.assertEqual(len(f), X.PS5_AUTOSAVE_SIZE)
        self.assertEqual(f[len(auto):], old[len(auto):])            # what the game left past the end stays
        self.assertEqual(X.decode(f, KEYS)[0], self.jsav)
        xb = X.convert(f, KEYS, X.XBOX)
        self.assertEqual(len(xb), len(auto))                        # an Xbox blob ends with the container
        self.assertEqual(X.convert(xb, KEYS, X.PS5), auto)
        self.assertEqual(X.describe(X.parse_header(xb))['name'], 'memory.dat')
        self.assertEqual(len(X.to_ps5_autosave_file(auto)), X.PS5_AUTOSAVE_SIZE)
        with self.assertRaises(X.XboxSaveError):
            X.to_ps5_autosave_file(bytes(X.PS5_AUTOSAVE_SIZE + 1))

    def test_detect(self):
        d = X.detect(self.xbox)
        self.assertEqual((d['format'], d['platform'], d['slot'], d['name'], d['supported'], d['checksumOk']),
                         ('asav', 'xbox', 'SARC0003', 'SARC0003', True, True))
        self.assertEqual(d['listParam'], X.ps5_menu_fields(X.parse_header(self.xbox))['SAVEDATA_LIST_PARAM'].hex())
        self.assertEqual(d['listParam'], '30a41c00')                     # the bytes of 0x001ca430, as the file stores them
        self.assertEqual(X.detect(self.ps5)['platform'], 'ps5')
        wrapped = b'SLAYER1\0' + struct.pack('<II', 1, 8) + b'SARC0003' + struct.pack('<Q', len(self.ps5)) + self.ps5
        self.assertEqual(X.unwrap_slayer(wrapped), self.ps5)
        self.assertEqual((X.detect(wrapped)['format'], X.detect(wrapped)['platform']), ('slayer', 'ps5'))
        self.assertEqual(X.detect(self.jsav)['format'], 'jsav')
        self.assertEqual(X.detect(X.save_game_header(self.xbox))['format'], 'save-game-header')
        rnd = random.Random(11)
        for junk in (b'', b'ASAV', b'ASAV' + bytes(400), b'SLAYER1\0junk', bytes(rnd.randrange(256) for _ in range(999))):
            self.assertIn(X.detect(junk)['format'], ('unknown', 'slayer'))
            self.assertFalse(X.detect(junk)['supported'])
        player = rechecksum(template(slot='Player', kind=3, mode=1, flags=0))
        self.assertEqual((X.detect(player)['supported'], X.detect(player)['why']), (False, 'xbox_not_story'))

    def assertCode(self, code, fn, *args, **kw):
        with self.assertRaises(X.XboxSaveError) as e:
            fn(*args, **kw)
        self.assertEqual(e.exception.code, code, str(e.exception))

    def test_refuses_what_it_does_not_know_with_a_clear_code(self):
        x, ct = self.xbox, self.xbox[X.HDR:-X.TAG]
        self.assertCode('xbox_keys_missing', X.decode, x, None)
        self.assertCode('xbox_bad_tag', X.decode, x, OTHER_STATES)
        self.assertCode('xbox_bad_padding', X.decode, x, OTHER_AES)
        flipped = bytearray(x)
        flipped[X.HDR + 5] ^= 1
        self.assertCode('xbox_bad_tag', X.decode, bytes(flipped), KEYS)
        renamed = bytearray(x)
        renamed[0x28] ^= 1                                                    # the title, checksum left as it was
        self.assertCode('xbox_bad_checksum', X.decode, bytes(renamed), KEYS)
        self.assertCode('xbox_unknown_version', X.decode, reseal(x, ct, u32={4: 3}), KEYS)
        self.assertCode('xbox_unknown_flags', X.decode, reseal(x, ct, u32={0x10: 0x100}), KEYS)
        self.assertCode('xbox_not_story', X.decode, reseal(x, ct, u32={8: 3}), KEYS)
        self.assertCode('xbox_truncated', X.decode, x[:-1], KEYS)
        self.assertCode('xbox_not_a_save', X.decode, b'JSAV' + x[4:], KEYS)
        self.assertCode('xbox_size_mismatch', X.decode, reseal(x, ct, u32={0x1C: X.parse_header(x).decoded + 1}), KEYS)
        self.assertCode('xbox_size_mismatch', X.decode, reseal(x, ct, u32={0x18: X.parse_header(x).clear - 1}), KEYS)
        garbage = X.ctr_crypt(KEYS, X.pkcs7_pad(b'\x10a\x05\x00' + bytes(40)))
        self.assertCode('xbox_bad_lz4', X.decode, reseal(x, garbage, u32={0x18: X.HDR + 44}), KEYS)
        self.assertCode('xbox_bad_padding', X.decode, reseal(x, X.ctr_crypt(KEYS, bytes(64)), u32={0x18: X.HDR + 48}), KEYS)
        not_jsav = X.lz4_compress(b'NOPE' + bytes(60))
        self.assertCode('xbox_not_jsav', X.decode, reseal(x, X.ctr_crypt(KEYS, X.pkcs7_pad(not_jsav)),
                                                          u32={0x18: X.HDR + len(not_jsav), 0x1C: X.HDR + 64}), KEYS)
        self.assertCode('xbox_not_jsav', X.encode, b'NOPE' + bytes(60), x, KEYS)
        broken = bytearray(self.jsav)
        broken[16] ^= 1                                                       # the first index entry's hash
        self.assertCode('xbox_bad_jsav', X.encode, bytes(broken), x, KEYS)
        self.assertCode('xbox_unknown_version', X.convert, x, KEYS, 3)
        self.assertCode('xbox_container_mismatch', X.convert, x, KEYS, X.PS5, expect=sample_jsav(extra=1))
        self.assertCode('xbox_bad_header', X.save_game_header, self.ps5)    # Save Game Header blobs are Xbox only


class SaveGameHeader(unittest.TestCase):
    def test_made_from_the_data_blob(self):
        xb = X.convert(X.encode(sample_jsav(), template(), KEYS), KEYS, X.XBOX)
        blob = X.save_game_header(xb)
        h = X.parse_header(xb)
        got = X.read_save_game_header(blob)
        self.assertEqual(len(blob), 296)
        self.assertEqual((got['version'], got['dataSize'], got['dataHash'], got['time'], got['listParam'], got['clear'],
                          got['decoded'], got['title'], got['chainOk']),
                         (6, len(xb), X.joaat_signed(xb, 0), h.time, h.list_param, h.clear, h.decoded, h.title, True))
        self.assertTrue(X.check_save_game_header(blob, xb))
        other = X.encode(sample_jsav(extra=5), xb, KEYS)
        self.assertFalse(X.check_save_game_header(blob, other))
        tampered = bytearray(blob)
        tampered[0x30] ^= 1                                                    # a title character
        self.assertFalse(X.read_save_game_header(bytes(tampered))['chainOk'])
        with self.assertRaises(X.XboxSaveError):
            X.read_save_game_header(blob[:-1])


def tool_text(k):
    """Key values written the way the published key file writes them (here with made-up values)."""
    return ('HDR_SIZE = 0x170\nSAVE_KEY = bytes.fromhex("%s")\nINITIAL_COUNTER = bytes.fromhex("%s")\n'
            'INNER_STATE = (\n    %s,\n)\nOUTER_STATE = (%s)\n') % (
        k.key.hex(), k.counter.hex(), ', '.join('0x%08X' % w for w in k.inner), ', '.join('0x%08x' % w for w in k.outer))


class KeyFile(unittest.TestCase):
    def text(self, k):
        return tool_text(k)

    def test_reads_the_four_values_as_text(self):
        self.assertEqual(X.parse_keys(self.text(KEYS), verify=False), KEYS)
        self.assertEqual(X.parse_keys(self.text(KEYS).encode(), verify=False), KEYS)
        self.assertEqual(X.parse_keys(X.keys_json(KEYS), verify=False), KEYS)

    def test_only_the_games_values_pass(self):
        with self.assertRaises(X.XboxSaveError) as e:
            X.parse_keys(self.text(KEYS))
        self.assertEqual(e.exception.code, 'xbox_keys_unknown')
        self.assertNotEqual(X.keys_fingerprint(KEYS), X.KEYS_FINGERPRINT)
        self.assertEqual(len(X.KEYS_FINGERPRINT), 64)

    def test_anything_else_is_refused(self):
        for bad in ('', 'print(1)', 'SAVE_KEY = bytes.fromhex("00")', '{"key": "00"}', self.text(KEYS)[:-30],
                    b'x' * (X.MAX_KEY_FILE + 1)):
            with self.assertRaises(X.XboxSaveError) as e:
                X.parse_keys(bad, verify=False)
            self.assertEqual(e.exception.code, 'xbox_keys_unknown')


class EditsOnAnXboxSave(unittest.TestCase):
    def test_savedit_edits_a_decoded_xbox_save_as_it_edits_the_ps5_one(self):
        ps5_jsav = sample_jsav()
        xbox = X.convert(X.encode(ps5_jsav, template(), KEYS), KEYS, X.XBOX)
        jsav, h = X.decode(xbox, KEYS)
        groups, _ = savedit.stat_rows(savedit.section(jsav, money.SEC_STAT))
        g = '$0x085ee24c'
        G = groups[g]
        edit = {'stats': [{'group': g, 'row': 0, 'base': G['base'][0], 'qual': G['qual'][0], 'owner': G['owner'][0],
                           'value': G['value'][0], 'newValue': 240}]}
        on_xbox, log_x = savedit.apply(jsav, edit)
        on_ps5, log_p = savedit.apply(ps5_jsav, edit)
        self.assertEqual(on_xbox, on_ps5)
        self.assertEqual(log_x, log_p)
        self.assertEqual(synth.stats_of(on_xbox).value('studied', 'animals'), 240)
        back = X.encode(on_xbox, xbox, KEYS)                  # the edited save, as an Xbox save again
        bh = X.parse_header(back)
        self.assertEqual(X.decode(back, KEYS)[0], on_xbox)
        self.assertEqual((bh.version, bh.slot, bh.title, bh.time, bh.list_param, bh.index),
                         (X.XBOX, h.slot, h.title, h.time, h.list_param, h.index))
        self.assertTrue(X.read_save_game_header(X.save_game_header(back))['chainOk'])
        self.assertEqual(X.decode(X.convert(back, KEYS, X.PS5), KEYS)[0], on_ps5)   # and to the PS5 the same


def _real():
    keys, root = os.environ.get('SAVEGARAGE_XBOX_KEYS'), os.environ.get('SAVEGARAGE_XBOX_TESTDATA')
    return (keys, root) if keys and root and os.path.isfile(keys) and os.path.isdir(root) else None


@unittest.skipUnless(_real(), 'real saves: set SAVEGARAGE_XBOX_KEYS and SAVEGARAGE_XBOX_TESTDATA')
class RealSaves(unittest.TestCase):
    """The game's own containers (in GarlicSaves' chives.dat) against the JSAV GarlicSaves decrypted next to them."""

    @classmethod
    def setUpClass(cls):
        keyfile, root = _real()
        cls.keys = X.parse_keys(open(keyfile, 'rb').read())
        cls.slots = []
        for d, dirs, files in sorted(os.walk(root)):
            dirs.sort()
            base = os.path.basename(d)
            inner = 'memory.dat' if base == 'sdimg_sce_sdmemory' else base.replace('sdimg_SAVEDATA', '')
            if base.startswith('sdimg_') and 'chives.dat' in files and inner in files:
                cls.slots.append((d, inner))
        cls.slots = cls.slots[:int(os.environ.get('SAVEGARAGE_XBOX_LIMIT') or 3)]

    def load(self, d, inner):
        with open(os.path.join(d, 'chives.dat'), 'rb') as f:
            ps5 = X.unwrap_slayer(f.read())
        with open(os.path.join(d, inner), 'rb') as f:
            return ps5, f.read()

    def test_round_trips(self):
        self.assertTrue(self.slots)
        for d, inner in self.slots:
            with self.subTest(slot=d[-50:]):
                ps5, jsav = self.load(d, inner)
                got, h = X.decode(ps5, self.keys)
                self.assertEqual(got, jsav)                                   # the codec reads what the game wrote
                xbox = X.convert(ps5, self.keys, X.XBOX, expect=jsav)
                self.assertEqual(X.convert(xbox, self.keys, X.PS5), ps5[:h.end])
                fresh = X.encode(jsav, xbox, self.keys)
                self.assertEqual(X.decode(fresh, self.keys)[0], jsav)
                self.assertTrue(X.check_save_game_header(X.save_game_header(fresh), fresh))

    def test_edits_on_a_real_save(self):
        d, inner = self.slots[0]
        ps5, jsav = self.load(d, inner)
        xbox = X.convert(ps5, self.keys, X.XBOX)
        decoded, _ = X.decode(xbox, self.keys)
        it = next(i for i in money.scan(decoded)['items'] if i['value'] > 0)
        edit = {'money': [{'inv': it['inv'], 'idx': it['idx'], 'kind': it['kind'], 'value': it['value'],
                           'newValue': it['value'] - 1}]}
        on_xbox, _ = savedit.apply(decoded, edit)
        self.assertEqual(on_xbox, savedit.apply(jsav, edit)[0])
        back = X.encode(on_xbox, xbox, self.keys)
        self.assertEqual(X.decode(back, self.keys)[0], on_xbox)


if __name__ == '__main__':
    unittest.main()
