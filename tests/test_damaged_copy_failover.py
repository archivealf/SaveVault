"""1.52.0: a damaged decrypted copy from GarlicSaves (its save file not starting with JSAV, GitHub issue #11) goes to
Save Garage's backup service at once, through garlic.FailoverGarlic's check, instead of only asking GarlicSaves again.
The backup's good copy is used and the job says the backup helped; with the backup off the old three decrypts stay; when
the backup's copy is damaged too the download ends with decrypt_bad_backup. The re-sign check's decrypt does the same.
GarlicSaves and the backup are faked; nothing goes to the network."""
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import garlic
from test_retry_decrypt import CONSOLE, make_download_session, make_jsav, make_sfo, write_decrypted_slot

AUTO = 'sdimg_sce_sdmemory'
DAMAGED = b'ASAV' + bytes(4092)          # issue #11: the game's container back instead of its JSAV (1.53.0: zeros are an empty slot)
SERVICE = "Save Garage's backup service"


def write_copy(dest, name, good, account_hex='0102030405060708'):
    write_decrypted_slot(dest, name, make_jsav() if good else DAMAGED)
    (dest / 'sce_sys' / 'param.sfo').write_bytes(make_sfo(account_hex=account_hex))
    return str(dest)


class FakeGarlic(garlic.Garlic):
    """GarlicSaves: every decrypt sends back a good or a damaged copy, as told."""

    def __init__(self, good=False, account_hex='0102030405060708'):
        super().__init__('https://garlic.invalid', 'k' * 32, '')
        self.good, self.account_hex, self.calls = good, account_hex, []
        self.stop = threading.Event()

    def decrypt(self, image, out_dir, on_status=None, **kw):
        name = Path(image).name
        self.calls.append(('decrypt', name))
        return write_copy(Path(out_dir) / name, name, self.good, self.account_hex)

    def resign(self, image, account, out_path, on_status=None, **kw):
        self.calls.append(('resign', Path(image).name))
        Path(out_path).write_bytes(Path(image).read_bytes())
        return out_path


class FakeBackup:
    SERVICE = SERVICE

    def __init__(self, good=True, account_hex='0102030405060708'):
        self.good, self.account_hex, self.calls = good, account_hex, []

    def status(self):
        return 'busy'                           # no hedges: the backup only steps in after GarlicSaves' result

    def decrypt(self, image, out_dir, on_status=None, **kw):
        name = Path(image).name
        self.calls.append(('decrypt', name))
        return write_copy(Path(out_dir) / name, name, self.good, self.account_hex)


class Base(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.on = True
        self.job = {'status': 'running', 'log': [], 'backup': [], 'crypto': {}}

    def router(self, g, b, priority=None):
        return garlic.FailoverGarlic(g, b, allowed=lambda: self.on, notify=app.crypto_failover, priority=priority)

    def text(self):
        return '\n'.join(l['m'] if isinstance(l, dict) else str(l) for l in self.job['log'])


class DownloadDecrypt(Base):
    def download(self, g, b, priority=None):
        make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                              accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', [AUTO])], chosen_entry=44)
        state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                 'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
        with patch.object(app, 'DATA', self.root), patch.dict(app.STATE, state), patch.dict(app.JOB, self.job, clear=True), \
                patch.object(app.G, 'reachable', return_value=True), \
                patch.object(app, 'W', self.router(g, b, priority)), patch.object(app, 'BACKUP', b):
            try:
                app.job_retry_decrypt()
                app.decrypts_idle(10)
            finally:
                self.job = dict(app.JOB)
            return list(app.STATE['slots']), list(app.STATE['skipped'])

    def test_a_damaged_copy_goes_to_the_backup_and_its_good_copy_is_used(self):
        g, b = FakeGarlic(good=False), FakeBackup(good=True)
        slots, skipped = self.download(g, b)
        self.assertEqual([s['file'] for s in slots], [AUTO])
        self.assertEqual(skipped, [])
        self.assertEqual(g.calls, [('decrypt', AUTO)])                      # not asked again: the backup at once
        self.assertEqual(b.calls, [('decrypt', AUTO)])
        self.assertEqual(self.job['backup'], ['decrypt'])                   # the page says the backup helped
        self.assertIn("GarlicSaves sent back a damaged copy (its save file starts with b'ASAV', not JSAV), so Save "
                      "Garage's backup service is decrypting it", self.text())
        dec = Path(slots[0]['dir'])
        self.assertEqual((dec / 'memory.dat').read_bytes()[:4], b'JSAV')
        self.assertEqual(sorted(p.name for p in dec.parent.iterdir()), [AUTO])     # no try's folder left behind

    def test_a_priority_account_still_uses_the_backup_for_a_damaged_copy(self):
        # priobackup-162: a Priority account keeps to GarlicSaves while GarlicSaves is only busy/slow, but a damaged
        # result is not a busy case, so the backup (another console) still gets the damaged copy, as for a free account.
        g, b = FakeGarlic(good=False), FakeBackup(good=True)
        slots, skipped = self.download(g, b, priority=lambda: True)
        self.assertEqual([s['file'] for s in slots], [AUTO])
        self.assertEqual(g.calls, [('decrypt', AUTO)])                      # GarlicSaves not asked again
        self.assertEqual(b.calls, [('decrypt', AUTO)])                      # the backup cleared the damaged copy
        self.assertEqual(self.job['backup'], ['decrypt'])

    def test_backup_off_keeps_the_three_garlicsaves_decrypts_and_decrypt_bad(self):
        self.on = False
        g, b = FakeGarlic(good=False), FakeBackup(good=True)
        with self.assertRaises(app.Fail) as ctx:
            self.download(g, b)
        self.assertEqual(ctx.exception.code, 'decrypt_bad')
        self.assertEqual(g.calls, [('decrypt', AUTO)] * app.DECRYPT_TRIES)
        self.assertEqual(b.calls, [])
        self.assertEqual(self.job['backup'], [])
        self.assertIn('; asking again', self.text())

    def test_without_a_backup_nothing_changes(self):
        g = FakeGarlic(good=False)
        make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                              accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', [AUTO])], chosen_entry=44)
        state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                 'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
        with patch.object(app, 'DATA', self.root), patch.dict(app.STATE, state), patch.dict(app.JOB, self.job, clear=True), \
                patch.object(app.G, 'reachable', return_value=True), patch.object(app, 'W', g), \
                patch.object(app, 'BACKUP', None):
            with self.assertRaises(app.Fail) as ctx:
                app.job_retry_decrypt()
        self.assertEqual(ctx.exception.code, 'decrypt_bad')
        self.assertEqual(len(g.calls), app.DECRYPT_TRIES)

    def test_the_backups_copy_damaged_too_is_decrypt_bad_backup_without_asking_again(self):
        g, b = FakeGarlic(good=False), FakeBackup(good=False)
        with self.assertRaises(app.Fail) as ctx:
            self.download(g, b)
        self.assertEqual(ctx.exception.code, 'decrypt_bad_backup')
        self.assertEqual(g.calls, [('decrypt', AUTO)])
        self.assertEqual(b.calls, [('decrypt', AUTO)])
        self.assertEqual(self.job['backup'], [])
        self.assertIn("Save Garage's backup service sent back a damaged copy too", self.text())
        self.assertIn("GarlicSaves and Save Garage's backup service both sent back a damaged copy", self.text())

    def test_a_backup_that_fails_leaves_garlicsaves_asked_again(self):
        g = FakeGarlic(good=False)

        class Down(FakeBackup):
            def decrypt(self, image, out_dir, on_status=None, **kw):
                self.calls.append(('decrypt', Path(image).name))
                g.good = True                   # GarlicSaves' next copy is fine
                raise garlic.Unavailable(503)
        b = Down()
        slots, _ = self.download(g, b)
        self.assertEqual([s['file'] for s in slots], [AUTO])
        self.assertEqual(len(g.calls), 2)
        self.assertEqual(len(b.calls), 1)
        self.assertEqual(self.job['backup'], [])

    def test_a_good_garlicsaves_copy_never_asks_the_backup(self):
        g, b = FakeGarlic(good=True), FakeBackup(good=True)
        slots, _ = self.download(g, b)
        self.assertEqual(len(slots), 1)
        self.assertEqual(b.calls, [])


class EncryptedSaveOpen(Base):
    """job_enc_open's decrypt (load_slot with backend W): the same check, and enc_decrypt_bad_backup."""

    def load(self, g, b):
        image = self.root / AUTO
        image.write_bytes(b'\x02' * 64)
        with patch.dict(app.JOB, self.job, clear=True), patch.object(app, 'W', self.router(g, b)), \
                patch.object(app, 'BACKUP', b):
            try:
                return app.load_slot(self.root / 'work', AUTO, image, app.W)
            finally:
                self.job = dict(app.JOB)

    def test_the_backup_gives_the_readable_copy(self):
        g, b = FakeGarlic(good=False), FakeBackup(good=True)
        slot = self.load(g, b)
        self.assertEqual(Path(slot['dir']).name, AUTO)
        self.assertEqual((len(g.calls), len(b.calls)), (1, 1))
        self.assertEqual(self.job['backup'], ['decrypt'])

    def test_both_damaged_is_marked_for_enc_decrypt_bad_backup(self):
        with self.assertRaises(app.Unreadable) as ctx:
            self.load(FakeGarlic(good=False), FakeBackup(good=False))
        self.assertEqual((ctx.exception.why, ctx.exception.backup), ('damaged', True))

    def test_backup_off_is_unchanged(self):
        self.on = False
        g, b = FakeGarlic(good=False), FakeBackup(good=True)
        with self.assertRaises(app.Unreadable) as ctx:
            self.load(g, b)
        self.assertEqual((ctx.exception.why, ctx.exception.backup), ('damaged', False))
        self.assertEqual((len(g.calls), len(b.calls)), (app.DECRYPT_TRIES, 0))


class ResignCheck(Base):
    """copy_to_user's check of one re-signed file: its decrypt goes to the backup when GarlicSaves' copy is damaged."""
    ACCOUNT = '1122334455667708'

    def copy(self, g, b):
        sess = make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                                     accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', [AUTO])], chosen_entry=44)
        lib = sess / 'lib'
        meta = lib / 'Transfer-Metadata'
        db = sqlite3.connect(str(meta / 'metadata.db'))
        db.execute('ALTER TABLE user_info_tbl ADD COLUMN account_id INTEGER')
        db.execute('INSERT INTO user_info_tbl VALUES (?, ?, ?, ?, ?)',
                   (0x33333333, 'PlayerTwo', '', '', int.from_bytes(bytes.fromhex(self.ACCOUNT)[::-1], 'big')))
        db.commit()
        db.close()
        (meta / 'manifest.json').write_text(json.dumps({'44': {'files': [{'file': AUTO}]}}), 'utf-8')
        with patch.object(app, 'DATA', self.root), patch.dict(app.JOB, self.job, clear=True), \
                patch.dict(app.STATE, {'console': CONSOLE, 'user': {'id': '22222222'}, 'title': 'PPSA01547'}), \
                patch.object(app, 'W', self.router(g, b)), patch.object(app, 'BACKUP', b), \
                patch.object(app, 'resign_allocation_check'), \
                patch.object(app, 'register_copy', return_value=45):
            try:
                return app.copy_to_user(sess, lib, 44, '33333333')
            finally:
                self.job = dict(app.JOB)

    def test_a_damaged_check_copy_goes_to_the_backup(self):
        g, b = FakeGarlic(good=False, account_hex=self.ACCOUNT), FakeBackup(good=True, account_hex=self.ACCOUNT)
        new_id, user = self.copy(g, b)
        self.assertEqual((new_id, user['id']), (45, '33333333'))
        self.assertEqual(g.calls, [('resign', AUTO), ('decrypt', AUTO)])
        self.assertEqual(b.calls, [('decrypt', AUTO)])
        self.assertEqual(self.job['backup'], ['decrypt'])

    def test_both_damaged_is_resign_failed(self):
        g, b = FakeGarlic(good=False, account_hex=self.ACCOUNT), FakeBackup(good=False, account_hex=self.ACCOUNT)
        with self.assertRaises(app.Fail) as ctx:
            self.copy(g, b)
        self.assertEqual(ctx.exception.code, 'resign_failed')

    def test_backup_off_a_damaged_check_copy_is_resign_failed(self):
        self.on = False
        g, b = FakeGarlic(good=False, account_hex=self.ACCOUNT), FakeBackup(good=True, account_hex=self.ACCOUNT)
        with self.assertRaises(app.Fail) as ctx:
            self.copy(g, b)
        self.assertEqual(ctx.exception.code, 'resign_failed')
        self.assertEqual(b.calls, [])


class RaceRefusedResult(unittest.TestCase):
    """garlic.FailoverGarlic: a refused GarlicSaves result is a ResultRefused (notify's reason); when the backup then
    fails for its own reason, the check's error on GarlicSaves' result is what's raised, not the backup's."""

    def test_the_checks_error_wins_over_the_backups_own_failure(self):
        g = FakeGarlic(good=False)
        heard = []

        class Down(FakeBackup):
            def decrypt(self, *a, **k):
                raise garlic.Unavailable(503)
        f = garlic.FailoverGarlic(g, Down(), notify=lambda *n: heard.append(n))

        def check(path):
            raise ValueError('damaged')
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                f.decrypt(str(Path(td) / AUTO), td, check=check)
        self.assertEqual(heard[0][:2], ('decrypt', 'start'))
        self.assertIsInstance(heard[0][2], garlic.ResultRefused)
        self.assertEqual(heard[0][2].service, 'garlic')


if __name__ == '__main__':
    unittest.main()
