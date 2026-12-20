"""1.53.0, GitHub #157: a story save the game hasn't saved anything in yet is an empty slot, not a damaged copy.

The Autosave's memory.dat is a fixed 2 MiB file that starts as zeros, and the game writes its save container (ASAV) from
byte 0 (40 decrypted Autosaves from three title IDs, and the test PS5's own of 6 Dec 2026: one ASAV, at 0 only, zeros
after it). A PS5 that holds only a new Autosave (an account that opened GTA VI but hasn't saved) gives a decrypted copy
whose memory.dat starts with zeros; GarlicSaves and Save Garage's backup service both hand it back as it is. Before
1.53.0 that was a damaged copy, asked for three times or from the backup, and the download ended with decrypt_bad_backup.
Now: no second decrypt, the slot is left out with why 'empty', the other saves load, and a download with nothing but
empty slots ends with story_slots_empty. A damaged copy (issue #11, the game's container back instead of its JSAV) is
still a damaged copy, and still doesn't stop the other saves. GarlicSaves and the backup are faked; nothing goes to the
network."""
import json
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import garlic
import localworker
import xboxsave
from test_retry_decrypt import CONSOLE, make_download_session, make_jsav, make_sfo
from test_damaged_copy_failover import FakeBackup, SERVICE

ROOT = Path(__file__).resolve().parents[1]
AUTO = 'sdimg_sce_sdmemory'
SARC0, SARC1 = 'sdimg_SAVEDATASARC0000', 'sdimg_SAVEDATASARC0001'
NEW_AUTOSAVE = bytes(xboxsave.PS5_AUTOSAVE_SIZE)            # memory.dat before the game's first Autosave
ISSUE_11 = b'ASAV' + bytes(4092)                            # a damaged copy: the game's container, not taken apart


def slayer(name, data):
    n = name.encode()
    return b'SLAYER1\0' + struct.pack('<II', 1, len(n)) + n + struct.pack('<Q', len(data)) + data


def copy_folder(top, name, save, chives=None):
    """A decrypted slot folder as a decrypt service gives it: the save file, sce_sys/param.sfo, chives.dat if given."""
    (top / 'sce_sys').mkdir(parents=True, exist_ok=True)
    (top / 'sce_sys' / 'param.sfo').write_bytes(make_sfo())
    (top / app.inner_name(name)).write_bytes(save)
    if chives is not None:
        (top / 'chives.dat').write_bytes(chives)
    return top


class WhatTheCopyIs(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)

    def folder(self, save, chives=None, name=AUTO):
        return copy_folder(self.root / name, name, save, chives)

    def test_a_new_autosave_is_empty_not_damaged(self):
        top = self.folder(NEW_AUTOSAVE)
        self.assertTrue(app.empty_copy(AUTO, top))
        self.assertIsNone(app.damaged(AUTO, top))

    def test_a_service_that_keeps_the_zeros_in_chives_dat_is_empty_too(self):
        top = self.folder(NEW_AUTOSAVE, slayer('memory.dat', NEW_AUTOSAVE))
        self.assertTrue(app.empty_copy(AUTO, top))
        self.assertIsNone(app.damaged(AUTO, top))

    def test_zeros_with_the_games_save_in_chives_dat_are_damaged(self):
        top = self.folder(NEW_AUTOSAVE, slayer('memory.dat', ISSUE_11))
        self.assertFalse(app.empty_copy(AUTO, top))
        self.assertEqual(app.damaged(AUTO, top), "its save file starts with b'\\x00\\x00\\x00\\x00', not JSAV")

    def test_issue_11s_copy_is_still_damaged(self):
        top = self.folder(ISSUE_11)
        self.assertFalse(app.empty_copy(AUTO, top))
        self.assertEqual(app.damaged(AUTO, top), "its save file starts with b'ASAV', not JSAV")

    def test_a_save_and_other_bytes_are_not_empty(self):
        self.assertFalse(app.empty_copy(AUTO, self.folder(make_jsav())))
        self.assertFalse(app.empty_copy(AUTO, self.folder(bytes(0x16f) + b'\1')))       # a byte in the header's room
        self.assertFalse(app.empty_copy(AUTO, self.folder(b'')))                        # nothing at all: not a slot's file
        self.assertTrue(app.empty_copy(AUTO, self.folder(bytes(0x170) + b'old bytes')))  # the header's room is what counts

    def test_without_param_sfo_it_is_damaged(self):
        top = self.folder(NEW_AUTOSAVE)
        (top / 'sce_sys' / 'param.sfo').unlink()
        self.assertFalse(app.empty_copy(AUTO, top))
        self.assertEqual(app.damaged(AUTO, top), 'no param.sfo in it')

    def test_a_manual_slot_works_the_same(self):
        top = self.folder(bytes(8192), name=SARC0)
        self.assertTrue(app.empty_copy(SARC0, top))
        self.assertIsNone(app.damaged(SARC0, top))

    def test_the_users_own_worker_leaves_a_new_autosave_as_it_is(self):
        # localworker._decode_dir only takes apart a file that starts with ASAV: the zeros stay, and no chives.dat
        top = self.folder(NEW_AUTOSAVE)
        localworker._decode_dir(str(top), keys=None)
        self.assertFalse((top / 'chives.dat').exists())
        self.assertTrue(app.empty_copy(AUTO, top))


class FakeGarlic(garlic.Garlic):
    """GarlicSaves: each slot comes back as given in copies ({image name: save file bytes}), else as a good save."""

    def __init__(self, copies):
        super().__init__('https://garlic.invalid', 'k' * 32, '')
        self.copies, self.calls = copies, []

    def decrypt(self, image, out_dir, on_status=None, **kw):
        name = Path(image).name
        self.calls.append(name)
        return str(copy_folder(Path(out_dir) / name, name, self.copies.get(name, make_jsav())))


class Backup(FakeBackup):
    """Save Garage's backup service: copies as FakeGarlic."""

    def __init__(self, copies):
        super().__init__()
        self.copies = copies

    def decrypt(self, image, out_dir, on_status=None, **kw):
        name = Path(image).name
        self.calls.append(('decrypt', name))
        return str(copy_folder(Path(out_dir) / name, name, self.copies.get(name, make_jsav())))


class Download(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.job = {'status': 'running', 'log': [], 'backup': [], 'crypto': {}}
        self.open = []

    def text(self):
        return '\n'.join(l['m'] if isinstance(l, dict) else str(l) for l in self.job['log'])

    def download(self, files, g, b, again=False):
        """job_retry_decrypt of a download of files, decrypted by GarlicSaves g with Save Garage's backup b."""
        if not again:
            make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                                  accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', files)], chosen_entry=44)
        state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                 'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
        w = garlic.FailoverGarlic(g, b, allowed=lambda: True, notify=app.crypto_failover)
        with patch.object(app, 'DATA', self.root), patch.dict(app.STATE, state), \
                patch.dict(app.JOB, self.job, clear=True), patch.object(app.G, 'reachable', return_value=True), \
                patch.object(app, 'W', w), patch.object(app, 'BACKUP', b):
            try:
                app.job_retry_decrypt()
                for name in self.open:                  # 1.56.0: saves not decrypted yet, opened on the page
                    app.request_decrypt(name)
                app.decrypts_idle(10)                   # and the one decrypted in the background after a download
            finally:
                self.job = dict(app.JOB)
            return [s['file'] for s in app.STATE['slots']], [(s['file'], s['why']) for s in app.STATE['skipped']]

    def test_157_only_a_new_autosave_is_story_slots_empty_after_one_decrypt(self):
        # GitHub #157: "1 story save", both services sent back memory.dat starting with zeros
        g, b = FakeGarlic({AUTO: NEW_AUTOSAVE}), Backup({AUTO: NEW_AUTOSAVE})
        with self.assertRaises(app.Fail) as ctx:
            self.download([AUTO], g, b)
        self.assertEqual((ctx.exception.code, ctx.exception.detail), ('story_slots_empty', AUTO))
        self.assertEqual(g.calls, [AUTO])                       # not asked for again
        self.assertEqual(b.calls, [])                           # and the backup never asked
        self.assertNotIn('damaged copy', self.text())
        self.assertIn("decrypt %s: the slot is empty, the game hasn't saved anything in it" % AUTO, self.text())
        self.assertIn("%s: left out, the game hasn't saved anything in it yet" % AUTO, self.text())

    def test_an_empty_autosave_leaves_the_manual_saves_to_edit(self):
        g, b = FakeGarlic({AUTO: NEW_AUTOSAVE}), Backup({})
        slots, skipped = self.download([AUTO, SARC0, SARC1], g, b)
        self.assertEqual(slots, [SARC0, SARC1])
        self.assertEqual(skipped, [(AUTO, 'empty')])
        self.assertEqual(sorted(g.calls), sorted([AUTO, SARC0, SARC1]))
        self.assertEqual(b.calls, [])

    def test_a_damaged_save_leaves_the_others_to_edit(self):
        g, b = FakeGarlic({SARC0: ISSUE_11}), Backup({SARC0: ISSUE_11})
        self.open = [SARC0]                     # decrypted on demand (1.56.0): when it is opened, it moves to skipped
        slots, skipped = self.download([AUTO, SARC0, SARC1], g, b)
        self.assertEqual(sorted(slots), sorted([AUTO, SARC1]))
        self.assertEqual(skipped, [(SARC0, 'damaged')])
        self.assertEqual(b.calls, [('decrypt', SARC0)])
        self.assertIn('GarlicSaves and %s both sent back a damaged copy' % SERVICE, self.text())

    def test_damaged_and_empty_with_nothing_readable_is_still_decrypt_bad_backup(self):
        g, b = FakeGarlic({AUTO: NEW_AUTOSAVE, SARC0: ISSUE_11}), Backup({SARC0: ISSUE_11})
        with self.assertRaises(app.Fail) as ctx:
            self.download([AUTO, SARC0], g, b)
        self.assertEqual(ctx.exception.code, 'decrypt_bad_backup')      # asking again later can still help that one

    def test_an_empty_slot_decrypted_before_is_not_decrypted_again(self):
        g, b = FakeGarlic({AUTO: NEW_AUTOSAVE, SARC0: ISSUE_11}), Backup({SARC0: ISSUE_11})
        with self.assertRaises(app.Fail):
            self.download([AUTO, SARC0], g, b)
        self.assertEqual(sorted(g.calls), sorted([AUTO, SARC0]))
        g.calls, g.copies, b.calls = [], {AUTO: NEW_AUTOSAVE}, []          # the damaged one comes back fine now
        slots, skipped = self.download([AUTO, SARC0], g, b, again=True)
        self.assertEqual(slots, [SARC0])
        self.assertEqual(skipped, [(AUTO, 'empty')])
        self.assertEqual(g.calls, [SARC0])                                   # the empty Autosave isn't asked for again
        with patch.object(app, 'DATA', self.root), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}):
            self.assertIsNone(app._pending_decrypt())                        # nothing left to offer a retry for


class RestoredAfterARestart(unittest.TestCase):
    def test_an_empty_slot_is_listed_as_empty(self):
        from test_recovery import OWNER, TITLE, make_session
        from test_save_times import slot_folder
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), patch.dict(app.JOB):
            name = time.strftime('%Y%m%d-%H%M%S')
            sess = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / name
            make_session(sess)
            slot_folder(sess / 'dec' / 'sdimg_SAVEDATASARC0001', fields={'SUBTITLE': 'Dirty Work'})
            (sess / 'lib' / 'Saves' / OWNER / TITLE / AUTO).write_bytes(bytes(64))
            copy_folder(sess / 'dec' / AUTO, AUTO, NEW_AUTOSAVE)
            (sess / 'download-entry.txt').write_text('111', 'utf-8')
            self.assertTrue(app.restore_session(name))
            self.assertEqual([s['file'] for s in app.STATE['slots']], ['sdimg_SAVEDATASARC0001'])
            self.assertEqual([(s['file'], s['why']) for s in app.STATE['skipped']], [(AUTO, 'empty')])


class EncryptedSaveOpen(unittest.TestCase):
    def test_an_empty_save_file_is_enc_save_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / AUTO
            image.write_bytes(b'\x02' * 64)
            g = FakeGarlic({AUTO: NEW_AUTOSAVE})
            with patch.object(app, 'enc_root', return_value=Path(folder) / 'enc'), patch.dict(app.JOB, {'log': []}), \
                    patch.object(app, 'stage'):
                with self.assertRaises(app.Fail) as ctx:
                    app.job_enc_open(image, AUTO, {}, g)
            self.assertEqual(ctx.exception.code, 'enc_save_empty')
            self.assertEqual(g.calls, [AUTO])


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

    def texts(self):
        err = self.JS[self.JS.index('  const ERR = {'):]
        notes = self.JS[self.JS.index('  const SKIP_NOTE = {'):self.JS.index('  const ERR = {')]
        out = []
        for code in ('story_slots_empty', 'enc_save_empty', 'decrypt_bad_backup'):
            at = err.index('\n    %s: \'' % code) + len('\n    %s: \'' % code)
            out.append(err[at:err.index("',\n", at)])
        for why in ('damaged', 'empty'):
            at = notes.index('\n    %s: \'' % why) + len('\n    %s: \'' % why)
            out.append(notes[at:notes.index("'", at)])
        return out

    def test_the_codes_have_text_help_and_the_notes_are_used(self):
        texts = self.texts()
        self.assertIn('make a manual save, close the game fully, then download again', texts[0])
        self.assertIn('make a manual save, close the game fully, then download again', texts[2])
        self.assertIn("story_slots_empty: ['download', 'empty']", self.JS)
        self.assertIn("['empty', 'A save is empty',", self.JS)
        self.assertIn('SKIP_NOTE[x.why]', self.JS)
        for t in texts:
            self.assertNotIn('—', t)

    def test_translated_in_all_14(self):
        self.assertEqual(len(self.LANGS), 15)
        for code, d in self.LANGS.items():
            for t in self.texts() + ['A save is empty']:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('—', d[t])


if __name__ == '__main__':
    unittest.main()
