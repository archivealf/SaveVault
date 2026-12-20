"""Saves from other platforms (engine/platforms.py, EXPERIMENTAL: not tested on Xbox, VIctory or Whiplash yet).

Every save and every key value here is made up (the values that decrypt the game's saves are never part of Save Garage).
RealPlatforms runs the round trips on real decrypted PS5 saves, converted to each platform's form, and on third-party
saves, when given the key file and one or more folders of decrypted slot folders (separated by the path separator):

  SAVEGARAGE_XBOX_KEYS=<the key file>  SAVEGARAGE_PLATFORM_TESTDATA=<folder>[:<folder>...]  [SAVEGARAGE_PLATFORM_LIMIT=n]
"""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py and test_xboxsave.py, when run on its own

import io
import json
import os
import struct
import unittest
import zipfile
import zlib
from collections import OrderedDict

import synth  # noqa: F401  (puts engine/ on the path)
import money
import savedit
import xboxsave as X
import platforms as P
from test_xboxsave import KEYS, OTHER_STATES, jsav_like, sample_jsav, section, template, CODE, SCRIPT


def money_jsav(cash=500, bank=15000):
    """A story save with an inventory (one bank box holding bank, cash), stats and a ledger, laid out as the game
    writes it: enough for money.scan, read_slot and the local-file checks."""
    K = money
    rows = [(100, 0, K.joaat('sp_player'), K.joaat('slotid_none'), 1), (101, 0, K.joaat('bank_checking'), K.joaat('slotid_banks'), 1),
            (102, 1, K.CHECKING_BOXES[0][0], K.BOX_SLOT, 1), (200, 2, K.MONEY_CAT, K.CHECKING_BOXES[0][1], bank),
            (201, 0, K.MONEY_CAT, K.CASH_SLOT, cash)]

    def col(kind, vals):
        return {'$content': kind, '$data': vals}
    inv = {'$0x6e2ab3b8': -1073741822,
           K.K_MAIN: {K.K_GUID: col('int64_array', [r[0] for r in rows]), K.K_PARENT: col('int_array', [r[1] for r in rows]),
                      K.K_ITEM: col('int_array', [r[2] for r in rows]), K.K_SLOT: col('int_array', [r[3] for r in rows]),
                      K.K_QTY: col('int64_array', [r[4] for r in rows]), K.K_FLAG: [False] * len(rows)},
           K.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), K.K_PARENTS: col('int64_array', [100, 101, 102])}
    n = 3300
    base, owner, vals = [0] * n, [0] * n, [0] * n
    base[10], owner[10], vals[10] = K.STAT_CHECKING, 1, bank
    st = {'$0x92f37a48': col('int_array', base), '$0x4d20ff5b': col('int_array', [0] * n),
          '$0x46be9d78': col('int_array', owner), '$0x450ce2f0': col('int64_array', vals)}
    filler = {'$0x%08x' % (0x2000 + i): {'$data': [i, i * 3, 'y' * (i % 11)]} for i in range(80)}
    return jsav_like([(K.SEC_INV, section(CODE, K.SEC_INV, {'$0x789bdd41': [inv]})),
                      (K.SEC_STAT, section(CODE, K.SEC_STAT, {'$0x97232209': st})),
                      (0x3000010d, section(CODE, 0x3000010d, filler))],
                     [(K.SEC_LEDGER, section(SCRIPT, K.SEC_LEDGER, {'$0x45a134ec': {}}))])


def xbox_of(jsav, slot='SARC0003', title='(Test) Slam Dunk', **kw):
    index = int(slot[4:])
    return X.encode(jsav, template(version=X.XBOX, slot=slot, title=title, index=index, autosave=slot == 'SARC0015', **kw), KEYS)


def profile_entries(slots, player=True, settings=True, storage=True, version=3):
    """A VIctory title folder's saves/ and storage/: {path: bytes} with folders."""
    out = OrderedDict()
    for slot, asav in slots.items():
        for k, v in P.slot_files(asav).items():
            out[P.SAVES + P.container_folder(slot) + '/v%d/' % version + k] = v
    if player:
        out[P.SAVES + P.container_folder('Player') + '/v41/0'] = b'the player profile'
        out[P.SAVES + P.container_folder('Player') + '/v41/manifest'] = P.manifest('Player', 'Player', ['Save Game Data'])
    if settings:
        out[P.SAVES + P.container_folder(P.SETTINGS) + '/v2/0'] = b'the player settings'
        out[P.SAVES + P.container_folder(P.SETTINGS) + '/v2/manifest'] = P.manifest(P.SETTINGS, P.SETTINGS, ['Save Game Data'])
    if storage:
        out['storage/titledata/cache.bin'] = b'persistent local storage'
    return out


def zip_of(entries, prefix='', extra=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in entries.items():
            z.writestr(prefix + k, v)
        for k, v in extra:
            z.writestr(k, v)
    return buf.getvalue()


def raw_zip(name, data=b'bad', unicode_name=None, matching_crc=True):
    """Set the name after ZipInfo's constructor so the fixture keeps the original characters."""
    buf = io.BytesIO()
    info = zipfile.ZipInfo('placeholder')
    info.filename = name
    if unicode_name is not None:
        crc = zlib.crc32(name.encode('utf-8'))
        field = struct.pack('<BL', 1, crc if matching_crc else crc ^ 1) + unicode_name.encode('utf-8')
        info.extra = struct.pack('<HH', 0x7075, len(field)) + field
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(info, data)
    return buf.getvalue()


def entries_of(zbytes):
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    return {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}


class Layout(unittest.TestCase):
    def test_container_folders_are_the_names_fnv1a_64(self):
        self.assertEqual(P.container_folder('SARC0015'), 'SARC0015~f3ad35e1a05a7da0')
        self.assertEqual(P.container_folder('Player'), 'Player~333dc56ddffd8ea0')        # as VIctory's save_share tests have it
        self.assertEqual(P.file_name('a b/c.d'), 'a%20b%2Fc%2Ed')

    def test_manifest_round_trips(self):
        m = P.manifest('SARC0001', 'SARC0001', [X.BLOB_DATA, X.BLOB_HEADER])
        self.assertEqual(P.parse_manifest(m), ['SARC0001', 'SARC0001', X.BLOB_DATA, X.BLOB_HEADER])
        self.assertEqual(m[:4], struct.pack('<I', 8))
        for bad in (b'', b'\x08\0\0\0SARC', m[:-1], struct.pack('<I', 1 << 20) + b'x'):
            self.assertIsNone(P.parse_manifest(bad))

    def test_slot_files_and_their_checks(self):
        jsav = sample_jsav()
        asav = xbox_of(jsav, 'SARC0001')
        files = P.slot_files(asav)
        self.assertEqual(files['1'], X.save_game_header(asav))
        self.assertEqual(P.read_version(files, P.container_folder('SARC0001'))[0], asav)
        with self.assertRaises(X.XboxSaveError) as e:
            P.read_version(dict(files, **{'1': b'\0' * X.SGH_SIZE}))
        self.assertEqual(e.exception.code, 'platform_header_mismatch')
        with self.assertRaises(X.XboxSaveError) as e:
            P.read_version(files, P.container_folder('SARC0002'))
        self.assertEqual(e.exception.code, 'platform_slot_mismatch')
        with self.assertRaises(X.XboxSaveError) as e:
            P.slot_files(X.encode(jsav, template(), KEYS))                    # a PS5 container has no slot folder
        self.assertEqual(e.exception.code, 'platform_not_xbox')
        # blobs as the manifest names them, in any order
        swapped = {'0': files['1'], '1': files['0'], 'manifest': P.manifest('SARC0001', 'SARC0001', [X.BLOB_HEADER, X.BLOB_DATA])}
        self.assertEqual(P.read_version(swapped)[0], asav)


class Zips(unittest.TestCase):
    def setUp(self):
        self.jsav = money_jsav()
        self.asav = xbox_of(self.jsav, 'SARC0003')
        self.entries = profile_entries({'SARC0003': self.asav, 'SARC0015': xbox_of(sample_jsav(), 'SARC0015', '(Autosave) Gear Up')})

    def test_every_way_a_profile_zip_comes_reads_the_same(self):
        ways = {'export': zip_of(self.entries),
                'title folder': zip_of(self.entries, '7952987A/', [('7952987A/crashes.log', b'private'), ('7952987A/temp/x.dmp', b'dump')]),
                'data folder': zip_of(self.entries, 'state/7952987A/'),
                'capital letters': zip_of(OrderedDict((k.replace('saves/', 'Saves/', 1), v) for k, v in self.entries.items())),
                'inside saves': zip_of(OrderedDict((k[len('saves/'):], v) for k, v in self.entries.items() if k.startswith('saves/'))),
                'inside the title': zip_of(OrderedDict((k[len(P.SAVES):], v) for k, v in self.entries.items() if k.startswith(P.SAVES)))}
        for way, zb in ways.items():
            with self.subTest(way=way):
                z, members = P.zip_members(zb)
                profile = P.read_profile(z, members)
                slots = {s['slot']: s for s in P.profile_saves(profile)}
                self.assertEqual(slots['SARC0003']['asav'], self.asav)
                self.assertEqual(slots['SARC0003']['version'], 3)
                self.assertEqual(sorted(slots), ['SARC0003', 'SARC0015'])
        backup = P.read_profile(*P.zip_members(ways['title folder']))
        self.assertEqual((backup['wrapper'], backup['skipped']), ('7952987A/', 2))

    def test_what_a_zip_may_not_hold(self):
        good = dict(self.entries)
        for name in ('saves/../escape', 'storage/CON', 'saves/a:b', 'saves/trailing.', '/abs/path'):
            with self.subTest(name=name):
                self.assert_bad_zip(zip_of(good, extra=[(name, b'bad')]))
        for name in ('saves\\..\\escape', 'saves/a\0.txt', 'saves\\CON'):
            with self.subTest(name=name):
                zb = raw_zip(name)
                self.assertEqual(zipfile.ZipFile(io.BytesIO(zb)).infolist()[0].orig_filename, name)   # the fixture kept it
                self.assert_bad_zip(zb)
        # 1.57.0: a backslash is a folder separator (a zip made on Windows), so the name is checked part by part
        z, members = P.zip_members(raw_zip('saves\\x\\y'))
        self.assertEqual(members[0][0], ['saves', 'x', 'y'])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('saves/a', b'1')
            z.writestr('SAVES/A', b'2')                                       # the same name in another case
        with self.assertRaises(X.XboxSaveError):
            P.zip_members(buf.getvalue())
        with self.assertRaises(X.XboxSaveError):
            P.zip_members(zip_of({'saves/f': b'file', 'saves/f/child': b'x'}))  # a file where a folder is
        with self.assertRaises(X.XboxSaveError):
            P.read_profile(*P.zip_members(zip_of(self.entries, extra=[('other/saves/x/y', b'')])))   # saves in two places
        with self.assertRaises(X.XboxSaveError) as e:
            P.read_profile(*P.zip_members(zip_of({'readme.txt': b'hi'})))
        self.assertEqual(e.exception.code, 'platform_no_saves')
        # 1.57.1: the start of a zip with no end is a download that didn't finish (test_filecard_157)
        self.assertEqual(P.inspect('x.zip', b'PK\x03\x04 not really')['why'], 'file_partial')
        self.assertEqual(P.inspect('x.zip', b'PK\x03\x04 not really PK\x05\x06')['why'], 'platform_bad_zip')

    def test_a_damaged_zip_is_a_bad_zip_not_an_internal_error(self):
        # a member whose packed bytes are damaged: zipfile lets zlib.error through, which is none of its own errors
        good = zip_of(self.entries)
        first = zipfile.ZipFile(io.BytesIO(good)).infolist()[0]
        self.assertEqual(first.compress_type, zipfile.ZIP_DEFLATED)
        at = first.header_offset + 30 + len(first.filename.encode('utf-8'))
        packed = good[:at] + b'\x07' + good[at + 1:]                     # a deflate block of a type there isn't
        with self.assertRaises(zlib.error):
            zipfile.ZipFile(io.BytesIO(packed)).read(first.filename)    # the fixture is damaged the way it says
        with self.assertRaises(X.XboxSaveError) as e:
            P.read_profile(*P.zip_members(packed))
        self.assertEqual(e.exception.code, 'platform_bad_zip')
        info = P.inspect('export.zip', packed)                           # never raises for a file it doesn't know
        self.assertEqual((info['supported'], info['why']), (False, 'platform_bad_zip'))
        # the list of files asks for a zip version there isn't: zipfile's NotImplementedError when the zip is opened
        at = good.index(b'PK\x01\x02') + 6
        listed = good[:at] + struct.pack('<H', 148) + good[at + 2:]
        with self.assertRaises(NotImplementedError):
            zipfile.ZipFile(io.BytesIO(listed))
        self.assert_bad_zip(listed)
        self.assertEqual(P.inspect('export.zip', listed)['why'], 'platform_bad_zip')

    def assert_bad_zip(self, data):
        with self.assertRaises(X.XboxSaveError) as e:
            P.zip_members(data)
        self.assertEqual(e.exception.code, 'platform_bad_zip')

    def test_a_second_name_in_the_zip_does_not_get_past_the_checks(self):
        for unicode_name in ('saves/folder\\marker.txt', 'saves/a\0.txt'):
            with self.subTest(unicode_name=unicode_name):
                self.assert_bad_zip(raw_zip('saves/legacy.txt', unicode_name=unicode_name))
        self.assert_bad_zip(raw_zip('saves/caf\u00e9.txt', unicode_name='saves/a\0.txt'))

    def test_names_that_are_fine_still_open(self):
        for name, unicode_name in (('saves/folder/marker.txt', None),                     # slashes, no extra field
                                   ('saves/legacy.txt', 'saves/caf\u00e9.txt'),           # a conforming Unicode name
                                   ('saves/plain.txt', 'saves/plain.txt'),
                                   ('saves/caf\u00e9.txt', None)):
            with self.subTest(name=name, unicode_name=unicode_name):
                z, members = P.zip_members(raw_zip(name, b'ok', unicode_name))
                self.assertEqual(len(members), 1)
                self.assertEqual(z.read(members[0][1]), b'ok')
                self.assertEqual(members[0][0][0], 'saves')

    def test_a_unicode_path_with_a_different_crc_is_ignored(self):
        data = raw_zip('saves/marker.txt', b'ok', 'saves/folder\\marker.txt', matching_crc=False)
        z, members = P.zip_members(data)
        self.assertEqual(members[0][0], ['saves', 'marker.txt'])
        self.assertEqual(z.read(members[0][1]), b'ok')

    def test_a_damaged_slot_is_named_and_the_rest_still_open(self):
        e = dict(self.entries)
        e[P.SAVES + P.container_folder('SARC0003') + '/v3/1'] = b'\0' * X.SGH_SIZE
        info = P.inspect('export.zip', zip_of(e))
        by = {s['slot']: s for s in info['saves']}
        self.assertEqual((by['SARC0003']['supported'], by['SARC0003']['why']), (False, 'platform_header_mismatch'))
        self.assertTrue(by['SARC0015']['supported'])
        self.assertTrue(info['supported'])


class Inspect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jsav = money_jsav()
        cls.ps5 = X.encode(cls.jsav, template(), KEYS)
        cls.xbox = X.convert(cls.ps5, KEYS, X.XBOX)

    def test_single_files(self):
        cases = [('SARC0003', self.jsav, 'jsav', 'ps5'), ('memory.dat', self.jsav, 'jsav', 'ps5'),
                 ('SARC0003', self.ps5, 'asav', 'ps5'), ('chives.dat', b'SLAYER1\0' + struct.pack('<II', 1, 8) + b'SARC0003' +
                                                        struct.pack('<Q', len(self.ps5)) + self.ps5, 'slayer', 'ps5'),
                 ('Save Game Data', self.xbox, 'asav', 'xbox'), ('0', self.xbox, 'asav', 'victory'),
                 ('C:/Games/Whiplash/state/0', self.xbox, 'asav', 'whiplash'), ('anything', self.xbox, 'asav', 'xbox')]
        for name, data, kind, platform in cases:
            with self.subTest(name=name, kind=kind):
                info = P.inspect(name, data)
                self.assertEqual((info['kind'], info['platform'], info['supported']), (kind, platform, True))
                self.assertTrue(info['experimental'])
                self.assertFalse(info['tested'])
        self.assertEqual(P.inspect('memory.dat', self.jsav)['saves'][0]['slot'], 'SARC0015')
        self.assertEqual(P.inspect('extracted.jsav', self.jsav)['why'], 'platform_jsav_name')
        self.assertEqual(P.inspect('SARC0007.bin', self.jsav)['saves'][0]['name'], 'SARC0007')
        self.assertEqual(P.inspect('x', X.save_game_header(self.xbox))['why'], 'xbox_header_blob_only')
        self.assertEqual(P.inspect('x', b'{"CodeSaveBlocks":[]}')['why'], 'platform_json_only')
        self.assertEqual(P.inspect('x', bytes(range(256)))['why'], 'xbox_not_a_save')
        self.assertEqual(P.inspect('x', b'hello')['why'], 'file_web_page')      # 1.57.1: text, not a save (test_filecard_157)
        self.assertEqual(P.inspect('x', b'')['why'], 'file_empty')

    def test_zips_of_each_platform(self):
        asav3 = X.convert(self.ps5, KEYS, X.XBOX)
        entries = profile_entries({'SARC0003': asav3})
        xbox_zip, _ = P.xbox_zip(asav3, 'SARC0003', self.jsav, KEYS)
        ps5 = OrderedDict([('PPSA38500/sdimg_SAVEDATASARC0003/SARC0003', self.ps5),
                           ('PPSA38500/sdimg_SAVEDATASARC0003/sce_sys/param.sfo', b'not an sfo'),
                           ('PPSA38500/sdimg_sce_bu_x/sdimg_SAVEDATASARC0003/SARC0003', self.ps5)])
        sg = OrderedDict([('dec/sdimg_SAVEDATASARC0003/SARC0003', self.jsav),
                          ('dec/sdimg_SAVEDATASARC0003/chives.dat', b'SLAYER1\0' + struct.pack('<II', 1, 8) + b'SARC0003' +
                           struct.pack('<Q', len(self.ps5)) + self.ps5)])
        cases = [('export.zip', zip_of(entries), 'profile', 'victory'),
                 ('backup.zip', zip_of(entries, '7952987A/'), 'backup', 'whiplash'),
                 ('victory backup.zip', zip_of(entries, '7952987A/'), 'backup', 'victory'),
                 ('Whiplash saves.zip', zip_of(entries), 'profile', 'whiplash'),
                 ('SARC0003-xbox.zip', xbox_zip, 'xbox-zip', 'xbox'),
                 ('PPSA38500_saves_dec.zip', zip_of(ps5), 'ps5-zip', 'ps5'),
                 ('my saves.zip', zip_of(sg), 'ps5-zip', 'ps5'),
                 ('loose.zip', zip_of({'some/folder/0': asav3}), 'files', 'xbox')]
        for name, data, kind, platform in cases:
            with self.subTest(name=name):
                info = P.inspect(name, data)
                self.assertEqual((info['kind'], info['platform'], info['supported']), (kind, platform, True), info)
                self.assertEqual([s['slot'] for s in info['saves']], ['SARC0003'])
        info = P.inspect('export.zip', zip_of(entries))
        self.assertEqual(info['profile'], {'player': True, 'settings': True, 'storage': True, 'containers': 3, 'wrapper': '', 'skipped': 0})
        self.assertEqual(info['saves'][0]['title'], '(Test) Slam Dunk')

    def test_extract_gives_the_jsav_and_its_container(self):
        asav3 = X.convert(self.ps5, KEYS, X.XBOX)
        entries = profile_entries({'SARC0003': asav3})
        for name, data in (('0', asav3), ('SARC0003', self.ps5), ('export.zip', zip_of(entries)),
                           ('backup.zip', zip_of(entries, '7952987A/')), ('SARC0003', self.jsav)):
            with self.subTest(name=name):
                got = P.extract(name, data, 0, KEYS)
                self.assertEqual(got['jsav'], self.jsav)
                self.assertEqual((got['name'], got['slot']), ('SARC0003', 'SARC0003'))
                if data is not self.jsav:
                    self.assertEqual(X.decode(got['container'], KEYS)[0], self.jsav)
                    self.assertEqual(got['title'], '(Test) Slam Dunk')
                self.assertEqual(got['profile'] is not None, name.endswith('.zip'))
        with self.assertRaises(X.XboxSaveError) as e:
            P.extract('0', asav3, 0, None)
        self.assertEqual(e.exception.code, 'xbox_keys_missing')
        with self.assertRaises(X.XboxSaveError) as e:
            P.extract('0', asav3, 0, OTHER_STATES)
        self.assertEqual(e.exception.code, 'xbox_bad_tag')
        with self.assertRaises(X.XboxSaveError):
            P.extract('0', asav3, 5, KEYS)


def wgs_entries(slots, base='wgs/0009000000000001_000000000000000000000000007952987A/'):
    """A Windows Gaming Services folder as Xbox cloud save downloaders write wgs/ (containers.index version 14, one
    container.1 per container listing its blobs, each blob a file named by its GUID), for {slot: asav}."""
    import uuid as U

    def s16(t):
        e = t.encode('utf-16-le')
        return struct.pack('<I', len(e) // 2) + e
    out, rows = OrderedDict(), []
    for slot, asav in slots.items():
        cg = U.uuid5(U.NAMESPACE_URL, 'container:' + slot)
        blobs = [(X.BLOB_DATA, asav), (X.BLOB_HEADER, X.save_game_header(asav))]
        c = struct.pack('<II', 4, len(blobs))
        for name, data in blobs:
            g = U.uuid5(U.NAMESPACE_URL, slot + name)
            c += name.encode('utf-16-le').ljust(128, b'\0') + g.bytes_le + g.bytes_le
            out[base + cg.hex.upper() + '/' + g.hex.upper()] = data
        out[base + cg.hex.upper() + '/container.1'] = c
        rows.append(s16(slot + ',savedgame') + s16(slot) + s16('"0x8D"') + struct.pack('<BI', 1, 1) + cg.bytes_le +
                    struct.pack('<QQQ', 133000000000000000, 0, len(asav)))
    head = struct.pack('<II', 14, len(rows)) + s16('') + s16('RockstarGamesInc.28872443D20A7_k2ss7vbb13xte!Game') + \
        struct.pack('<QI', 133000000000000000, 3) + s16('5f0e6b3c-0000-0000-0000-000000000000') + struct.pack('<Q', 1 << 30)
    out[base + 'containers.index'] = head + b''.join(rows)
    return out


class XboxDownloads(unittest.TestCase):
    """What a player has after downloading their own Xbox cloud save with a read-only downloader: its reconstructed/
    folder (SARCnnnn/Save Game Data and Save Game Header), its wgs/ folder, or the whole export with both."""

    @classmethod
    def setUpClass(cls):
        cls.jsav, cls.auto_jsav = money_jsav(), money_jsav(cash=3, bank=2)
        cls.manual = xbox_of(cls.jsav, 'SARC0003')
        cls.auto = xbox_of(cls.auto_jsav, 'SARC0015', '(Autosave) Gear Up')
        title = 'Grand Theft Auto VI__2035456122/'
        cls.reconstructed = OrderedDict()
        for slot, asav in (('SARC0003', cls.manual), ('SARC0015', cls.auto)):
            cls.reconstructed[title + 'reconstructed/%s/%s' % (slot, X.BLOB_DATA)] = asav
            cls.reconstructed[title + 'reconstructed/%s/%s' % (slot, X.BLOB_HEADER)] = X.save_game_header(asav)
        cls.wgs = wgs_entries({'SARC0003': cls.manual, 'SARC0015': cls.auto}, title + 'wgs/0009000000000001_000000000000000000000000007952987A/')
        cls.raw = OrderedDict([(title + 'raw_atoms/%08X-0000-0000-0000-000000000000.bin' % i, a) for i, a in enumerate((cls.manual, cls.auto))])

    def check(self, info):
        self.assertEqual((info['kind'], info['platform'], info['supported']), ('xbox-zip', 'xbox', True))
        by = {s['slot']: s for s in info['saves']}
        self.assertEqual(sorted(by), ['SARC0003', 'SARC0015'])
        self.assertEqual((by['SARC0015']['name'], by['SARC0015']['autosave'], by['SARC0003']['name']), ('memory.dat', True, 'SARC0003'))
        return by

    def test_each_layout_and_the_whole_export(self):
        for name, entries in (('reconstructed.zip', self.reconstructed), ('wgs.zip', self.wgs),
                              ('export.zip', OrderedDict(list(self.reconstructed.items()) + list(self.wgs.items()) + list(self.raw.items())))):
            with self.subTest(name=name):
                data = zip_of(entries)
                by = self.check(P.inspect(name, data))
                got = P.extract(name, data, by['SARC0015']['id'], KEYS)
                self.assertEqual((got['name'], got['jsav']), ('memory.dat', self.auto_jsav))
                self.assertEqual(P.extract(name, data, by['SARC0003']['id'], KEYS)['jsav'], self.jsav)

    def test_the_wgs_files_are_read_by_their_index(self):
        index = next(k for k in self.wgs if k.endswith('containers.index'))
        rows = P.parse_wgs_index(self.wgs[index])
        self.assertEqual([r[0] for r in rows], ['SARC0003,savedgame', 'SARC0015,savedgame'])
        folder = index.rsplit('/', 1)[0] + '/' + rows[0][2] + '/container.1'
        self.assertEqual([b[0] for b in P.parse_wgs_container(self.wgs[folder])], [X.BLOB_DATA, X.BLOB_HEADER])
        # a damaged index is passed over, not trusted: the saves are still found by what they hold
        broken = OrderedDict(self.wgs)
        broken[index] = broken[index][:40]
        info = P.inspect('wgs.zip', zip_of(broken))
        self.assertEqual((info['kind'], sorted(s['slot'] for s in info['saves'])), ('files', ['SARC0003', 'SARC0015']))
        for bad in (b'', b'\x0e\0\0\0\xff\xff\xff\xff'):
            with self.assertRaises((ValueError, struct.error, IndexError)):
                P.parse_wgs_index(bad)


class Writing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jsav = money_jsav()
        cls.ps5 = X.encode(cls.jsav, template(), KEYS)
        cls.xbox = X.convert(cls.ps5, KEYS, X.XBOX)
        cls.edited, _ = savedit.apply(cls.jsav, {'money': [cls.cash_edit(cls.jsav, 12345)]})

    @staticmethod
    def cash_edit(jsav, to):
        it = next(i for i in money.scan(jsav)['items'] if i['kind'] == 'cash')
        return {'inv': it['inv'], 'idx': it['idx'], 'kind': it['kind'], 'value': it['value'], 'newValue': to}

    def test_retarget_and_made_headers(self):
        h = X.parse_header(P.retarget(self.xbox, 'SARC0015'))
        self.assertEqual((h.slot, h.index, h.autosave, h.title, h.checksum_ok), ('SARC0015', 15, 0x10000, '(Test) Slam Dunk', True))
        h = X.parse_header(P.retarget(self.xbox, 'SARC0011'))
        self.assertEqual((h.slot, h.index, h.autosave), ('SARC0011', 11, 0))
        h = X.parse_header(P.make_header('SARC0004', 'A title', when=1795000000, percent=12.5))
        self.assertEqual((h.version, h.kind, h.mode, h.flags, h.slot, h.index, h.title, h.time, h.percent, h.list_param, h.checksum_ok),
                         (2, 1, 3, 0x180, 'SARC0004', 4, 'A title', 1795000000, 12.5, 0, True))
        with self.assertRaises(X.XboxSaveError):
            P.retarget(self.xbox, 'Player')

    def test_make_asav_keeps_the_games_bytes_when_nothing_changed(self):
        out = P.make_asav(self.jsav, KEYS, 'SARC0003', container=self.ps5, original=self.jsav)
        h = X.parse_header(out)
        self.assertEqual(h.version, 2)
        self.assertEqual(out[X.HDR:h.end - X.TAG], self.ps5[X.HDR:X.parse_header(self.ps5).end - X.TAG])   # the same ciphertext
        self.assertEqual(out, self.xbox)
        self.assertEqual(P.make_asav(self.jsav, KEYS, 'SARC0003', container=self.xbox, original=self.jsav), self.xbox)
        # edited: packed anew under the same header; to another slot: moved there
        e = P.make_asav(self.edited, KEYS, 'SARC0003', container=self.ps5, original=self.jsav)
        self.assertEqual(X.decode(e, KEYS)[0], self.edited)
        self.assertEqual(X.parse_header(e).title, '(Test) Slam Dunk')
        m = P.make_asav(self.jsav, KEYS, 'SARC0009', container=self.ps5, original=self.jsav)
        self.assertEqual((X.parse_header(m).slot, X.decode(m, KEYS)[0]), ('SARC0009', self.jsav))
        t = P.make_asav(self.jsav, KEYS, 'SARC0002', template=self.xbox)
        self.assertEqual((X.parse_header(t).slot, X.parse_header(t).title), ('SARC0002', '(Test) Slam Dunk'))
        n = P.make_asav(self.jsav, KEYS, 'SARC0002', title='From a file', percent=40.0)
        self.assertEqual((X.parse_header(n).title, round(X.parse_header(n).percent, 2)), ('From a file', 40.0))
        self.assertEqual(X.parse_header(P.make_asav(self.jsav, KEYS, 'SARC0003', X.PS5, container=self.xbox, original=self.jsav)).version, 1)

    def test_an_edited_save_is_dated_now(self):
        # 1.52.0 (presidentsdaughter): an edited save for VIctory kept the time of the save it came from, so it looked
        # older than any save the game wrote after it. newest() dates it now; only the time, the header checksum and the
        # trailer change, the encrypted save stays as it is
        e = P.make_asav(self.edited, KEYS, 'SARC0015', container=self.xbox, original=self.jsav)
        h0 = X.parse_header(e)
        out = P.newest(e, self.edited, KEYS, now=h0.time + 5000)
        h = X.parse_header(out)
        self.assertEqual((h.time, h.slot, h.title, h.autosave, h.list_param, h.percent, h.end, h.checksum_ok),
                         (h0.time + 5000, h0.slot, h0.title, h0.autosave, h0.list_param, h0.percent, h0.end, True))
        self.assertEqual(out[X.HDR:h.end - X.TAG], e[X.HDR:h0.end - X.TAG])
        self.assertEqual([i for i in range(X.HDR) if out[i] != e[i]],
                         [i for i in range(X.HDR) if X.OFF_TIME <= i < X.OFF_TIME + 8 or X.OFF_CHECKSUM <= i < X.OFF_CHECKSUM + 4
                          if out[i] != e[i]])
        self.assertEqual(X.decode(out, KEYS)[0], self.edited)
        self.assertEqual(X.read_save_game_header(P.slot_files(out)['1'])['time'], h0.time + 5000)
        self.assertEqual(X.parse_header(P.newest(e, self.edited, KEYS, now=1)).time, h0.time + 1)   # never older than it was
        with self.assertRaises(P.PlatformError):
            P.newest(self.ps5, self.jsav, KEYS)                                                         # a PS5 container
        with self.assertRaises(P.PlatformError):
            P.newest(e, self.jsav, KEYS)                                                                # not the save it holds

    def test_victory_import_keeps_the_profile_and_changes_one_slot(self):
        other = xbox_of(sample_jsav(), 'SARC0015', '(Autosave) Gear Up')
        entries = profile_entries({'SARC0003': self.xbox, 'SARC0015': other})
        z, members = P.zip_members(zip_of(entries))
        profile = P.read_profile(z, members)
        asav = P.make_asav(self.edited, KEYS, 'SARC0003', container=self.xbox, original=self.jsav)
        out, summary = P.victory_import(asav, 'SARC0003', self.edited, KEYS, profile, readme='how to')
        got = entries_of(out)
        self.assertEqual((summary['how'], summary['version'], summary['others'], summary['player']), ('replaced', 3, ['SARC0015'], True))
        base = P.SAVES + P.container_folder('SARC0003') + '/v3/'
        self.assertEqual(X.decode(got[base + '0'], KEYS)[0], self.edited)
        self.assertEqual(got[base + '1'], X.save_game_header(got[base + '0']))
        for k, v in entries.items():
            if k.startswith('storage/') or P.SETTINGS in k:
                self.assertNotIn(k, got)                       # VIctory keeps the player's own storage and settings
            elif not k.startswith(base):
                self.assertEqual(got[k], v, k)                 # every other save and the profile, unchanged
        self.assertEqual(got[P.README], b'how to')
        # as VIctory's import reads it: saves/ at the top
        self.assertTrue(all(n.startswith('saves/') or n == P.README for n in got))
        # a slot the profile hasn't got goes in as a new container
        out2, s2 = P.victory_import(P.make_asav(self.jsav, KEYS, 'SARC0007', container=self.xbox, original=self.jsav),
                                    'SARC0007', self.jsav, KEYS, profile)
        self.assertEqual((s2['how'], s2['version']), ('added', 1))
        self.assertIn(P.SAVES + P.container_folder('SARC0007') + '/v1/manifest', entries_of(out2))
        # without a profile: this save alone
        alone, s3 = P.victory_import(asav, 'SARC0003', self.edited, KEYS)
        self.assertEqual(sorted(k for k in entries_of(alone)), sorted(P.SAVES + P.container_folder('SARC0003') + '/v1/' + k
                                                                       for k in ('0', '1', 'manifest')))
        self.assertFalse(s3['withProfile'])

    def test_whiplash_backup_and_slot_folders(self):
        entries = profile_entries({'SARC0003': self.xbox})
        zb = zip_of(entries, '7952987A/', [('7952987A/crashes.log', b'private')])
        profile = P.read_profile(*P.zip_members(zb))
        asav = P.make_asav(self.edited, KEYS, 'SARC0003', container=self.xbox, original=self.jsav)
        out, summary = P.whiplash_backup(asav, 'SARC0003', self.edited, KEYS, profile)
        got = entries_of(out)
        self.assertTrue(summary['whole'])
        self.assertTrue(all(n.startswith('7952987A/') for n in got))
        self.assertNotIn('7952987A/crashes.log', got)          # what isn't part of a save stays out
        for k, v in entries.items():
            if not k.startswith(P.SAVES + P.container_folder('SARC0003') + '/'):
                self.assertEqual(got['7952987A/' + k], v, k)   # storage and the settings stay in a backup
        self.assertEqual(X.decode(got['7952987A/' + P.SAVES + P.container_folder('SARC0003') + '/v3/0'], KEYS)[0], self.edited)
        # an export zip as the base: put under 7952987A/
        flat = P.read_profile(*P.zip_members(zip_of(entries)))
        self.assertTrue(all(n.startswith('7952987A/') for n in entries_of(P.whiplash_backup(asav, 'SARC0003', self.edited, KEYS, flat)[0])))
        # the slot's folder alone: one version above the player's, or a high one when that isn't known
        folder, s = P.slot_folder_zip(asav, 'SARC0003', self.edited, KEYS, profile)
        self.assertEqual(s['version'], 4)
        self.assertEqual(sorted(entries_of(folder)), sorted('7952987A/' + P.SAVES + P.container_folder('SARC0003') + '/v4/' + k
                                                             for k in ('0', '1', 'manifest')))
        self.assertEqual(P.slot_folder_zip(asav, 'SARC0003', self.edited, KEYS)[1]['version'], P.MERGE_VERSION)

    def test_xbox_blobs(self):
        out, _ = P.xbox_zip(self.xbox, 'SARC0003', self.jsav, KEYS, readme='note')
        got = entries_of(out)
        self.assertEqual(got['SARC0003/Save Game Data'], self.xbox)
        self.assertEqual(got['SARC0003/Save Game Header'], X.save_game_header(self.xbox))
        with self.assertRaises(X.XboxSaveError):
            P.xbox_zip(self.xbox, 'SARC0003', self.edited, KEYS)   # it checks the save it was asked for

    def test_written_zips_open_again(self):
        entries = profile_entries({'SARC0003': self.xbox})
        profile = P.read_profile(*P.zip_members(zip_of(entries)))
        asav = P.make_asav(self.edited, KEYS, 'SARC0003', container=self.xbox, original=self.jsav)
        for name, out in (('import.zip', P.victory_import(asav, 'SARC0003', self.edited, KEYS, profile)[0]),
                          ('backup.zip', P.whiplash_backup(asav, 'SARC0003', self.edited, KEYS, profile)[0]),
                          ('folder.zip', P.slot_folder_zip(asav, 'SARC0003', self.edited, KEYS)[0]),
                          ('x.zip', P.xbox_zip(asav, 'SARC0003', self.edited, KEYS)[0])):
            with self.subTest(name=name):
                info = P.inspect(name, out)
                self.assertTrue(info['supported'])
                self.assertEqual(P.extract(name, out, 0, KEYS)['jsav'], self.edited)


def _real():
    keys, roots = os.environ.get('SAVEGARAGE_XBOX_KEYS'), os.environ.get('SAVEGARAGE_PLATFORM_TESTDATA')
    if not keys or not roots or not os.path.isfile(keys):
        return None
    roots = [r for r in roots.split(os.pathsep) if os.path.isdir(r)]
    return (keys, roots) if roots else None


@unittest.skipUnless(_real(), 'real saves: set SAVEGARAGE_XBOX_KEYS and SAVEGARAGE_PLATFORM_TESTDATA')
class RealPlatforms(unittest.TestCase):
    """Real decrypted PS5 saves (GarlicSaves' folders: the JSAV and chives.dat), converted to each platform's form, opened
    again, edited and written back. Each folder of SAVEGARAGE_PLATFORM_TESTDATA gives its first slots (the limit)."""

    @classmethod
    def setUpClass(cls):
        keyfile, roots = _real()
        with open(keyfile, 'rb') as f:
            cls.keys = X.parse_keys(f.read())
        limit = int(os.environ.get('SAVEGARAGE_PLATFORM_LIMIT') or 2)
        cls.slots = []
        for root in roots:
            found = []
            for d, dirs, files in sorted(os.walk(root)):
                dirs.sort()
                base = os.path.basename(d)
                inner = 'memory.dat' if base == 'sdimg_sce_sdmemory' else base.replace('sdimg_SAVEDATA', '')
                if base.startswith('sdimg_') and inner in files and (inner == 'memory.dat' or P.STORY_RE.fullmatch(inner)):
                    found.append((d, inner))
            cls.slots += found[:limit]

    def load(self, d, inner):
        with open(os.path.join(d, inner), 'rb') as f:
            jsav = f.read()
        container = None
        if os.path.isfile(os.path.join(d, 'chives.dat')):
            with open(os.path.join(d, 'chives.dat'), 'rb') as f:
                container = X.unwrap_slayer(f.read())
        return jsav, container

    def edit(self, jsav):
        it = next((i for i in money.scan(jsav)['items'] if i['kind'] == 'bank'), None) or money.scan(jsav)['items'][0]
        to = max(0, it['value'] - 1)
        return savedit.apply(jsav, {'money': [{'inv': it['inv'], 'idx': it['idx'], 'kind': it['kind'], 'value': it['value'],
                                               'newValue': to}]})[0]

    def test_each_platform_round_trip(self):
        self.assertTrue(self.slots)
        for d, inner in self.slots:
            jsav, container = self.load(d, inner)
            slot = X.AUTOSAVE_SLOT if inner == 'memory.dat' else inner
            with self.subTest(slot=d[-60:]):
                # PS5 -> Xbox format: 1 to 1 from the game's container when there is one, else under a made header
                xbox = P.make_asav(jsav, self.keys, slot, container=container, original=jsav if container else None, title='Test')
                self.assertEqual(X.decode(xbox, self.keys)[0], jsav)
                if container:
                    ch = X.parse_header(container)
                    self.assertEqual(xbox[X.HDR:X.parse_header(xbox).end - X.TAG], container[X.HDR:ch.end - X.TAG])
                profile = P.read_profile(*P.zip_members(zip_of(profile_entries({slot: xbox}))))
                outs = {'victory': P.victory_import(xbox, slot, jsav, self.keys, profile)[0],
                        'whiplash': P.whiplash_backup(xbox, slot, jsav, self.keys, profile)[0],
                        'folder': P.slot_folder_zip(xbox, slot, jsav, self.keys)[0],
                        'xbox': P.xbox_zip(xbox, slot, jsav, self.keys)[0]}
                edited = self.edit(jsav)
                for kind, out in outs.items():
                    got = P.extract(kind + '.zip', out, 0, self.keys)          # open it as a player would
                    self.assertEqual(got['jsav'], jsav, kind)
                    self.assertEqual(got['name'], inner, kind)
                    again = P.make_asav(edited, self.keys, slot, container=got['container'], original=got['jsav'])
                    self.assertEqual(X.decode(again, self.keys)[0], edited, kind)
                    back = P.make_asav(edited, self.keys, slot, X.PS5, container=got['container'])   # and to a PS5 container
                    self.assertEqual((X.parse_header(back).version, X.decode(back, self.keys)[0]), (1, edited))
                # the edit itself, the same on the decoded save as on GarlicSaves' PS5 file
                self.assertEqual(self.edit(P.extract('0', xbox, 0, self.keys)['jsav']), edited)


class ProfilePaths(unittest.TestCase):
    def test_collisions_after_resolving_the_profile_root_are_rejected(self):
        full = P.SAVES + 'marker.txt'
        for suffix in ('marker.txt', 'Marker.txt', 'marker.txt/', 'Marker.txt/child'):
            short = P.SCID + '/' + suffix
            for first, second in ((full, short), (short, full)):
                with self.subTest(first=first, second=second):
                    z, members = P.zip_members(zip_of({}, extra=[(first, b''), (second, b'')]))
                    with self.assertRaises(X.XboxSaveError) as e:
                        P.read_profile(z, members)
                    self.assertEqual(e.exception.code, 'platform_bad_zip')

    def test_full_and_abbreviated_paths_can_share_a_folder(self):
        folder = P.SAVES + 'markers/'
        data = zip_of({folder: b'', P.SCID + '/markers/first.txt': b'first', folder + 'second.txt': b'second'})
        profile = P.read_profile(*P.zip_members(data))
        self.assertEqual(list(profile['entries'].items()),
                         [(folder, b''), (folder + 'first.txt', b'first'), (folder + 'second.txt', b'second')])


if __name__ == '__main__':
    unittest.main()
