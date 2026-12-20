"""When each save was written (savedAt, engine/savetimes.py): read from the save's param.sfo (PARAMS at 0x68), else from
the PS5's GFP5 header of the file in the download's manifest.json, else None. A missing, short, zero or odd value is
unknown, never an error. Everything here is made up: no real save, header or console data."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import savetimes
import slotreuse
from test_platforms import money_jsav
from test_recovery import CONSOLE, OWNER, SLOT, TITLE, make_session

T1 = 1795452601                     # 2026-11-23T16:50:01Z
T2 = 1795788154                     # 2026-11-27T14:02:34Z
ISO1, ISO2 = '2026-11-23T16:50:01Z', '2026-11-27T14:02:34Z'


def params(t=None):
    """A PARAMS value: 1024 bytes with the save time t at 0x68 (none when t is None)."""
    b = bytearray(1024)
    if t is not None:
        struct.pack_into('<Q', b, 0x68, t)
    return bytes(b)


def sfo_bytes(fields):
    """A param.sfo as app.sfo_fields reads it: {key: text (0x204) or bytes (0x004)}."""
    keys, data, index = b'', b'', []
    for k, v in fields.items():
        raw = v.encode() + b'\0' if isinstance(v, str) else bytes(v)
        index.append((len(keys), 0x204 if isinstance(v, str) else 0x004, len(raw), len(raw), len(data)))
        keys += k.encode() + b'\0'
        data += raw
    keys += b'\0' * (-len(keys) % 4)
    kt = 20 + 16 * len(index)
    head = struct.pack('<4sIIII', b'\0PSF', 0x101, kt, kt + len(keys), len(index))
    return head + b''.join(struct.pack('<HHIII', *e) for e in index) + keys + data


def header(t=None, magic=0x35504647, size=1304):
    """A GFP5 transfer header (hex, as manifest.json keeps it) with the file's modification time t at 0xD0."""
    h = bytearray(size)
    struct.pack_into('<I', h, 0, magic)
    if t is not None:
        struct.pack_into('<Q', h, 0xD0, t)
        struct.pack_into('<Q', h, 0xC0, t + 999)       # atime and ctime: a restore moves them, never read
        struct.pack_into('<Q', h, 0xE0, t + 999)
    return h.hex()


def write_manifest(path, entry, files):
    """A manifest.json as the download writes it: {entry: {'files': [{'file', 'header', ...}], 'final_header'}}."""
    rows = [{'path': '/user/home/%s/savedata_prospero/%s/%s' % (OWNER, TITLE, f), 'file': f, 'size': 1, 'sha256': '0' * 64,
             'header': h} for f, h in files.items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'entry_id': entry, 'files': rows, str(entry): {'files': rows, 'final_header': '00'}}), 'utf-8')


def slot_folder(top, inner='SARC0001', fields=None, jsav=None):
    """A decrypted slot folder: the save and its sce_sys/param.sfo (none when fields is None)."""
    top.mkdir(parents=True, exist_ok=True)
    (top / inner).write_bytes(jsav or money_jsav())
    (top / 'chives.dat').write_bytes(b'the game container')
    if fields is not None:
        (top / 'sce_sys').mkdir(exist_ok=True)
        (top / 'sce_sys' / 'param.sfo').write_bytes(sfo_bytes(fields))
    return top


class Values(unittest.TestCase):
    def test_a_plausible_time_reads_as_iso_in_utc(self):
        self.assertEqual(savetimes.iso(T2), ISO2)
        self.assertEqual(savetimes.iso(1577836800), '2020-01-01T00:00:00Z')

    def test_an_odd_value_is_unknown(self):
        for t in (None, 0, -1, 1577836799, 4102444800, 2 ** 64 - 1, float(T2), str(T2), True):
            with self.subTest(t=t):
                self.assertIsNone(savetimes.iso(t))

    def test_params(self):
        self.assertEqual(savetimes.from_params(params(T1)), ISO1)
        self.assertEqual(savetimes.from_params(bytearray(params(T1))), ISO1)
        self.assertEqual(savetimes.from_params(params(T1)[:0x70]), ISO1)            # just long enough
        for bad in (None, b'', params(T1)[:0x6f], params(), params(0), params(2 ** 63), 'PARAMS', 1795452601):
            with self.subTest(bad=bad if not isinstance(bad, bytes) else len(bad)):
                self.assertIsNone(savetimes.from_params(bad))
        # garbage over the time's upper half is no 2020-2099 time
        b = bytearray(params(T1))
        b[0x6c:0x70] = b'\xff\xff\xff\xff'
        self.assertIsNone(savetimes.from_params(bytes(b)))

    def test_header(self):
        self.assertEqual(savetimes.from_header(header(T2)), ISO2)
        self.assertEqual(savetimes.from_header(header(T2).upper()), ISO2)
        for bad in (None, '', 'not hex', header(T2)[:-2], header(T2) + '00', header(T2, magic=0x35504646), header(),
                    header(0), 12345, b'GFP5'):
            with self.subTest(bad=bad if not isinstance(bad, str) else bad[:12]):
                self.assertIsNone(savetimes.from_header(bad))

    def test_checked_takes_only_what_iso_writes(self):
        self.assertEqual(savetimes.checked(ISO2), ISO2)
        for bad in (None, '', 'yesterday', '2026-11-27 14:02:34', '2026-11-27T14:02:34', '2026-11-27T14:02:34.5Z',
                    '2026-11-27T14:02:34+00:00', '2026-02-30T00:00:00Z', '2026-11-27T24:00:00Z', '2019-12-31T23:59:59Z',
                    '2100-01-01T00:00:00Z', ' ' + ISO2, ISO2 + '\n', T2, ['2026']):
            with self.subTest(bad=bad):
                self.assertIsNone(savetimes.checked(bad))


class Headers(unittest.TestCase):
    def test_the_entry_manifest_first_then_the_library_one(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Path(folder)
            meta = lib / 'Transfer-Metadata'
            write_manifest(meta / 'manifest.json', 111, {SLOT: header(T1), 'sdimg_sce_sdmemory': header(T2)})
            self.assertEqual(savetimes.header_times(lib, 111), {SLOT: ISO1, 'sdimg_sce_sdmemory': ISO2})
            write_manifest(meta / '111' / 'manifest.json', 111, {SLOT: header(T2)})
            self.assertEqual(savetimes.header_times(lib, '111'), {SLOT: ISO2})
            # an entry manifest that can't be read: the library's
            (meta / '111' / 'manifest.json').write_text('{"111": ', 'utf-8')
            self.assertEqual(savetimes.header_times(lib, 111)[SLOT], ISO1)

    def test_nothing_readable_gives_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Path(folder)
            self.assertEqual(savetimes.header_times(lib, 111), {})                  # no manifest at all
            meta = lib / 'Transfer-Metadata'
            meta.mkdir()
            for text in ('', 'null', '[]', '{"111": {"files": 5}}', '{"111": {"files": [7, "x", {"header": "00"}]}}',
                         '{"222": {"files": []}}'):
                with self.subTest(text=text):
                    (meta / 'manifest.json').write_text(text, 'utf-8')
                    self.assertEqual(savetimes.header_times(lib, 111), {})
            write_manifest(meta / 'manifest.json', 111, {SLOT: 'zz'})
            self.assertEqual(savetimes.header_times(lib, 111), {SLOT: None})        # an odd header: unknown
            for entry in ('../111', '', None, '1.0', '١١١'):
                with self.subTest(entry=entry):
                    self.assertEqual(savetimes.header_times(lib, entry), {})

    def test_fill_keeps_what_param_sfo_gave(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Path(folder)
            write_manifest(lib / 'Transfer-Metadata' / '111' / 'manifest.json', 111,
                           {SLOT: header(T2), 'sdimg_sce_sdmemory': header(T2), 'sdimg_SAVEDATASARC0002': header(0)})
            slots = [{'file': SLOT, 'savedAt': ISO1}, {'file': 'sdimg_sce_sdmemory', 'savedAt': None},
                     {'file': 'sdimg_SAVEDATASARC0002', 'savedAt': None}, {'file': 'sdimg_SAVEDATASARC0003'}]
            savetimes.fill_from_headers(slots, lib, 111)
            self.assertEqual([s['savedAt'] for s in slots], [ISO1, ISO2, None, None])


class Slots(unittest.TestCase):
    def test_read_slot_takes_the_time_from_param_sfo(self):
        with tempfile.TemporaryDirectory() as folder:
            cases = [({'SUBTITLE': 'Slam Dunk', 'PARAMS': params(T1)}, ISO1), ({'SUBTITLE': 'Slam Dunk'}, None),
                     ({'SUBTITLE': 'Slam Dunk', 'PARAMS': params(0)}, None), ({'PARAMS': params(4102444800)}, None),
                     ({'PARAMS': params(T1)[:16]}, None)]
            for i, (fields, want) in enumerate(cases):
                with self.subTest(fields=sorted(fields)):
                    top = slot_folder(Path(folder) / str(i) / SLOT, fields=fields)
                    self.assertEqual(app.read_slot(SLOT, top)['savedAt'], want)
            alone = slot_folder(Path(folder) / 'alone' / SLOT)                    # a file on its own has no param.sfo
            self.assertIsNone(app.read_slot(SLOT, alone, standalone=True)['savedAt'])

    def test_a_skipped_slot_keeps_its_time_when_param_sfo_can_be_read(self):
        with tempfile.TemporaryDirectory() as folder:
            sess = Path(folder)
            slot_folder(sess / 'dec' / SLOT, fields={'SUBTITLE': 'Dirty Work', 'PARAMS': params(T1)})
            self.assertEqual(app.skipped_slot(sess, SLOT, 'damaged'),
                             {'file': SLOT, 'subtitle': 'Dirty Work', 'why': 'damaged', 'savedAt': ISO1})
            self.assertEqual(app.skipped_slot(sess, 'sdimg_SAVEDATASARC0009', 'damaged'),
                             {'file': 'sdimg_SAVEDATASARC0009', 'subtitle': '', 'why': 'damaged', 'savedAt': None})
            (sess / 'dec' / SLOT / 'sce_sys' / 'param.sfo').write_bytes(b'\0PSF broken')
            self.assertIsNone(app.skipped_slot(sess, SLOT, 'damaged')['savedAt'])

    def test_a_slot_reused_from_the_cache_keeps_its_time(self):
        # job_download takes a slot decrypted before from the cache (slotreuse): its param.sfo comes with it
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            image = root / 'image'
            image.write_bytes(b'the encrypted image')
            first = slot_folder(root / 'first' / SLOT, fields={'SUBTITLE': 'Buck Me', 'PARAMS': params(T2)})
            slotreuse.remember_pair(root / 'cache', image, first, 'a' * 16)
            again = root / 'again' / SLOT
            self.assertTrue(slotreuse.cached_dec(root / 'cache', image, again))
            self.assertEqual(app.read_slot(SLOT, again)['savedAt'], ISO2)

    def restored(self, fields, files, entry_file=True):
        """The slots restore_session gives for a download whose save has param.sfo fields and whose manifest has the
        headers files ({file: header hex})."""
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), patch.dict(app.JOB):
            name = '20261127-131822'
            sess = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / name
            make_session(sess)
            slot_folder(sess / 'dec' / SLOT, fields=fields)
            write_manifest(sess / 'lib' / 'Transfer-Metadata' / '111' / 'manifest.json', 111, files)
            if entry_file:
                (sess / 'download-entry.txt').write_text('111', 'utf-8')
            self.assertTrue(app.restore_session(name))
            return [dict(s) for s in app.STATE['slots']]

    def test_restore_takes_param_sfo_then_the_header(self):
        self.assertEqual(self.restored({'SUBTITLE': 'Slam Dunk', 'PARAMS': params(T1)}, {SLOT: header(T2)})[0]['savedAt'], ISO1)
        self.assertEqual(self.restored({'SUBTITLE': 'Slam Dunk'}, {SLOT: header(T2)})[0]['savedAt'], ISO2)
        self.assertEqual(self.restored({'SUBTITLE': 'Slam Dunk', 'PARAMS': params(0)}, {SLOT: header(T2)}, False)[0]['savedAt'], ISO2)
        self.assertIsNone(self.restored({'SUBTITLE': 'Slam Dunk'}, {SLOT: header()})[0]['savedAt'])
        self.assertIsNone(self.restored({'SUBTITLE': 'Slam Dunk'}, {})[0]['savedAt'])

    def test_a_manifest_that_cant_be_read_never_stops_the_restore(self):
        with patch.object(app.savetimes, 'header_times', side_effect=RuntimeError('boom')), patch.object(app, 'log') as log:
            slots = self.restored({'SUBTITLE': 'Slam Dunk'}, {SLOT: header(T2)})
        self.assertIsNone(slots[0].get('savedAt'))
        self.assertTrue(any('Could not read when the saves were written' in str(c) for c in log.call_args_list))


class OnThisComputer(unittest.TestCase):
    """Saves on this computer: a download's saves (/api/offline-backups?backup=), a save of one opened on its own, and
    the list of saves edited that way."""

    def backup(self, folder, entry=True):
        session = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / '20261130-125040'
        slot_folder(session / 'dec' / 'sdimg_SAVEDATASARC0005', 'SARC0005', {'SUBTITLE': 'The End of the Road', 'PARAMS': params(T1)})
        slot_folder(session / 'dec' / 'sdimg_sce_sdmemory', 'memory.dat', {'SUBTITLE': '(Autosave) The End of the Road'})
        slot_folder(session / 'dec' / 'sdimg_SAVEDATASARC0006', 'SARC0006', {'SUBTITLE': 'The End of the Road', 'PARAMS': params(1)})
        (session / 'orig').mkdir()
        write_manifest(session / 'lib' / 'Transfer-Metadata' / '118' / 'manifest.json', 118,
                       {'sdimg_sce_sdmemory': header(T2), 'sdimg_SAVEDATASARC0005': header(T2)})
        if entry:
            (session / 'download-entry.txt').write_text('118\n', 'utf-8')
        return session

    def test_a_downloads_saves_with_their_times(self):
        with tempfile.TemporaryDirectory() as folder:
            session = self.backup(folder)
            self.assertEqual(app.backup_saves(session), {
                'SARC0005': {'title': 'The End of the Road', 'savedAt': ISO1},          # param.sfo, not the header
                'SARC0006': {'title': 'The End of the Road', 'savedAt': None},          # an odd time and no header
                'memory.dat': {'title': '(Autosave) The End of the Road', 'savedAt': ISO2}})   # the header
            self.assertEqual(app.backup_slots(session), {'SARC0005': 'The End of the Road', 'SARC0006': 'The End of the Road',
                                                         'memory.dat': '(Autosave) The End of the Road'})

    def test_a_download_from_before_1_37_has_param_sfo_times_only(self):
        with tempfile.TemporaryDirectory() as folder:
            saves = app.backup_saves(self.backup(folder, entry=False))
            self.assertEqual({k: v['savedAt'] for k, v in saves.items()}, {'SARC0005': ISO1, 'SARC0006': None, 'memory.dat': None})

    def test_opened_on_its_own_it_keeps_its_time_and_the_library_lists_it(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.JOB, {'status': 'idle'}), patch.dict(app.LOCAL_PREVIOUS, {}, clear=True), \
                patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None, 'selectionId': 'x' * 24}):
            app.open_decrypted('SARC0005', money_jsav(), 'The End of the Road', saved_at=ISO1)
            self.assertEqual(app.STATE['slots'][0]['savedAt'], ISO1)
            dest = Path(app.STATE['session'])
            self.assertEqual((dest / app.SAVED_AT).read_text('ascii'), ISO1)
            (dest / 'edited').mkdir()
            (dest / 'edited' / 'SARC0005').write_bytes(money_jsav())
            self.assertEqual([f['savedAt'] for f in app.local_edit_files()], [ISO1])
            for bad in ('', 'soon', '2026-02-30T00:00:00Z', '\xff'):
                with self.subTest(bad=bad):
                    (dest / app.SAVED_AT).write_text(bad, 'utf-8')
                    self.assertEqual([f['savedAt'] for f in app.local_edit_files()], [None])
            (dest / app.SAVED_AT).unlink()
            self.assertEqual([f['savedAt'] for f in app.local_edit_files()], [None])
            app.close_decrypted(app.STATE['selectionId'])
            # a file from disk has no time, and an odd one given is dropped
            for given in (None, 'tomorrow'):
                with self.subTest(given=given):
                    app.open_decrypted('SARC0005', money_jsav(), saved_at=given)
                    self.assertIsNone(app.STATE['slots'][0]['savedAt'])
                    self.assertFalse((Path(app.STATE['session']) / app.SAVED_AT).exists())
                    app.close_decrypted(app.STATE['selectionId'])


if __name__ == '__main__':
    unittest.main()
