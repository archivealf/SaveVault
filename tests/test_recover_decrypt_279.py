# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #279 (almarar10): a recovery imported into one save while another was being decrypted in the background left
that other save reading "Decrypting this save…" for good. job_recover switched the open session to the recovery copy;
the running decrypt's outcome was dropped for the old session, a queued one skipped, and request_decrypt took the save
as still under way. Also: a decrypted folder copied for the recovery while it was being written could be read later.

The real request_decrypt, _decrypt_worker, _decrypt_item, decrypt_now and job_recover run here, on synthetic data. Only
GarlicSaves' decrypt is faked (HalfThenWhole: it writes half a folder, waits, then the rest), and job_recover's checks of
the recovered file are stubbed as tests/test_recovery.py stubs them."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
from test_recovery import recovery_file  # noqa: E402
from test_retry_decrypt import CONSOLE, make_download_session, make_jsav, make_sfo  # noqa: E402

AUTO = 'sdimg_sce_sdmemory'
MANUAL = ['sdimg_SAVEDATASARC%04d' % i for i in range(6)]
FILES = MANUAL + [AUTO]
B, C, D, E = MANUAL[1], MANUAL[2], MANUAL[3], MANUAL[4]


class HalfThenWhole:
    """GarlicSaves' decrypt (W.decrypt) as an extract that takes a while: the save file and param.sfo first, then, once
    `hold` is set, chives.dat (a folder without it is no copy to encrypt from). fail: {name: exception} raised after the
    first half. half: set once a decrypt has written its first half."""

    def __init__(self):
        self.calls, self.fail, self.hold, self.half = [], {}, threading.Event(), threading.Event()
        self.hold.set()
        self.jsav = make_jsav()
        self.lock = threading.Lock()

    def __call__(self, img_path, out_dir, on_status=None, **_kw):
        p = Path(img_path)
        with self.lock:
            self.calls.append((p.name, str(p)))
        dest = Path(out_dir) / p.name
        (dest / 'sce_sys').mkdir(parents=True, exist_ok=True)
        (dest / 'sce_sys' / 'param.sfo').write_bytes(make_sfo('Mission ' + p.name[-4:]))
        (dest / app.inner_name(p.name)).write_bytes(self.jsav)
        self.half.set()
        self.hold.wait(10)
        if p.name in self.fail:
            raise self.fail.pop(p.name)
        (dest / 'chives.dat').write_bytes(b'C' * 64)
        return str(dest)

    def count(self, name):
        return sum(1 for n, _ in self.calls if n == name)


class RecoveryDuringDecrypt(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.fake = HalfThenWhole()
        state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                 'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
        ctx = [patch.object(app, 'DATA', self.root), patch.dict(app.STATE, state),
               patch.dict(app.JOB, {'status': 'idle', 'log': [], 'crypto': {}}),
               patch.object(app.G, 'reachable', return_value=True), patch.object(app.G, 'key', 'k' * 32),
               patch.object(app.G, 'decrypt', side_effect=self.fake), patch.object(app, 'W', app.G),
               patch.dict(app.DECRYPTS, {'moved': {}})]
        for c in ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(ctx)])
        self.addCleanup(lambda: app.decrypts_idle(10))
        self.addCleanup(self.fake.hold.set)
        sess = make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                                     accounts=[(44, '22222222', 'Player', 'PPSA01547', FILES)], chosen_entry=44)
        app.job_retry_decrypt()                 # the Autosave now, the newest manual save in the background
        self.assertTrue(app.decrypts_idle(10))
        self.sess = sess
        self.done = [n for n in FILES if not app.any_slot(n).get('decrypt')]
        self.assertEqual(sorted(self.done), sorted([AUTO, MANUAL[-1]]))
        self.fake.calls.clear()

    def state(self, name):
        s = app.any_slot(name)
        return None if s is None else s.get('decrypt')

    def wait_for(self, check, timeout=10):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with app.LOCK:
                if check():
                    return True
            time.sleep(0.02)
        self.fail('timed out')

    def recover(self, during=None):
        """job_recover of a file into the Autosave (decrypted), as tests/test_recovery.py runs it. during: called after
        the download's dec/ is copied, before the switch. The recovery copy."""
        real_read, real_copy = app.read_slot, app.copy_whole_dec
        auto = dict(app.slot_by_file(AUTO))

        def copy(src, dst):
            real_copy(src, dst)
            if during:
                during(dst)
        with patch.object(app, 'validate_recovery'), patch.object(app, 'backup_ready', return_value=True), \
                patch.object(app, 'prepare_encrypt'), patch.object(app, 'stage'), \
                patch.object(app, 'copy_whole_dec', side_effect=copy), \
                patch.object(app, 'read_slot', side_effect=lambda n, t: dict(auto, dir=str(t)) if n == AUTO else real_read(n, t)):
            app.job_recover(AUTO, app.STATE['selectionId'], recovery_file())
        final = Path(app.STATE['session'])
        self.assertEqual(final.parent.name, 'recoveries')
        return final

    def assert_decrypted_in(self, name, final):
        s = app.slot_by_file(name)
        self.assertIsNotNone(s, name)
        self.assertEqual(Path(s['dir']), final / 'dec' / name)
        self.assertIsNone(app.damaged(name, Path(s['dir'])))
        self.assertTrue((Path(s['dir']) / 'chives.dat').is_file())      # the whole folder, not half of it

    def test_a_save_being_decrypted_ends_decrypted_in_the_recovery_copy(self):
        # scenario 1: B running as the recovery is made; a failed save and the decrypted ones stay as they were
        self.fake.fail[E] = garlic.Unavailable(503)
        app.request_decrypt(E)
        self.assertTrue(app.decrypts_idle(10))
        self.assertEqual(self.state(E), 'failed')
        self.fake.hold.clear()
        self.fake.half.clear()
        app.request_decrypt(B)
        self.fake.half.wait(5)
        self.assertEqual(self.state(B), 'running')
        final = self.recover()
        self.assertFalse((final / 'dec' / B).exists())     # half written in the download: not in the copy
        self.assertEqual(self.state(B), 'running')          # its decrypt goes on, for the copy
        self.assertTrue(app.request_decrypt(B))
        self.assertEqual(self.fake.count(B), 1)             # not a second GarlicSaves job for it
        self.fake.hold.set()
        self.assertTrue(app.decrypts_idle(10))
        self.assert_decrypted_in(B, final)
        self.assertEqual(self.fake.count(B), 1)             # the copy it got, taken over at no cost
        for n in self.done:
            if n != AUTO:
                self.assert_decrypted_in(n, final)
        self.assertEqual((self.state(E), app.any_slot(E)['decryptError']['code']), ('failed', 'garlic_unavailable'))
        self.assertEqual(self.state(C), 'waiting')

    def test_a_queued_save_ends_decrypted_in_the_recovery_copy(self):
        # both workers busy (C, D), B waits in the queue as the recovery is made
        self.fake.hold.clear()
        for n in (C, D, B):
            app.request_decrypt(n)
        self.wait_for(lambda: self.state(C) == self.state(D) == 'running')
        self.assertEqual(self.state(B), 'queued')
        final = self.recover()
        self.assertEqual(self.state(B), 'queued')
        self.assertTrue(app.request_decrypt(B))
        self.fake.hold.set()
        self.assertTrue(app.decrypts_idle(10))
        for n in (B, C, D):
            with self.subTest(n):
                self.assert_decrypted_in(n, final)
                self.assertEqual(self.fake.count(n), 1)
        self.assertIn(str(final), dict(self.fake.calls)[B])     # B decrypted from the copy's image

    def test_a_save_opened_while_the_recovery_runs(self):
        # scenario 2: nothing decrypting as it starts; B opened while the download is copied, and decrypted (finished
        # before the switch) into the download: the copy gets its whole folder
        def opened(dst):
            self.fake.hold.clear()
            self.fake.half.clear()
            app.request_decrypt(B)
            self.fake.half.wait(5)
            self.fake.hold.set()
            self.wait_for(lambda: not self.state(B))
        final = self.recover(during=opened)
        self.assert_decrypted_in(B, final)
        self.assertEqual(self.fake.count(B), 1)

    def test_a_save_opened_during_a_recovery_job_waits_for_it(self):
        # through start_job, a decrypt asked for while the recovery job runs starts after it, from the copy
        with app.LOCK:
            app.JOB.update(kind='recover', status='running')

        def opened(dst):
            app.request_decrypt(B)
            time.sleep(0.3)
            self.assertEqual(self.state(B), 'queued')       # held until the job ends
            self.assertEqual(self.fake.count(B), 0)
        final = self.recover(during=opened)
        with app.LOCK:
            app.JOB.update(status='done')
        self.assertTrue(app.decrypts_idle(10))
        self.assert_decrypted_in(B, final)
        self.assertIn(str(final), dict(self.fake.calls)[B])
        self.assertFalse((self.sess / 'dec' / B).exists())

    def test_a_save_stuck_decrypting_with_nothing_at_work_is_asked_for_again(self):
        # what 1.56.0 left: running, with no worker and nothing queued
        with app.LOCK:
            app.any_slot(B).update(decrypt='running', decryptRun='gone', decryptSince=time.monotonic())
            self.assertTrue(app.decrypt_stale(app.any_slot(B)))
        self.assertTrue(app.request_decrypt(B))
        self.assertTrue(app.decrypts_idle(10))
        self.assertIsNotNone(app.slot_by_file(B))
        with app.LOCK:                          # and without being asked: the page's next poll queues it again
            app.any_slot(C).update(decrypt='queued', decryptRun='gone')
        st = app.public_state()
        self.assertIn(next(s for s in st['slots'] if s['file'] == C)['decrypt'], ('queued', 'running'))
        self.assertTrue(app.decrypts_idle(10))
        self.assertIsNotNone(app.slot_by_file(C))

    def test_try_again_for_a_save_with_no_progress_for_long(self):
        self.fake.hold.clear()
        app.request_decrypt(B)
        self.wait_for(lambda: self.state(B) == 'running')
        w = next(s for s in app.public_state()['slots'] if s['file'] == B)
        self.assertNotIn('decryptStale', w)
        self.assertNotIn('decryptRun', w)
        with patch.object(app, 'DECRYPT_STALE', 0):
            time.sleep(0.01)
            w = next(s for s in app.public_state()['slots'] if s['file'] == B)
            self.assertTrue(w['decryptStale'])
            self.assertTrue(app.request_decrypt(B))          # opened again: the one at work goes on
            time.sleep(0.2)
            self.assertEqual(self.fake.count(B), 1)
            self.assertTrue(app.request_decrypt(B, retry=True))      # Try again: a new one beside it
            self.wait_for(lambda: self.fake.count(B) == 2)
        self.fake.hold.set()
        self.assertTrue(app.decrypts_idle(10))
        self.assertIsNotNone(app.slot_by_file(B))
        self.assertEqual(sum(1 for s in app.STATE['slots'] if s['file'] == B), 1)


class HalfExtracted(unittest.TestCase):
    def test_a_folder_being_written_is_damaged_and_left_out_of_a_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            dec = Path(folder) / 'dec'
            for n in (B, C):
                (dec / n / 'sce_sys').mkdir(parents=True)
                (dec / n / 'sce_sys' / 'param.sfo').write_bytes(make_sfo())
                (dec / n / app.inner_name(n)).write_bytes(make_jsav())
            self.assertIsNone(app.damaged(B, dec / B))
            app.extract_marker(dec / C).touch()             # C: being written
            self.assertTrue(app.damaged(C, dec / C))
            self.assertIsNone(app.copy_problem(C, dec / C))     # what the decrypt's own check sees
            (dec / 'tmpab12').mkdir()                       # slotreuse.cached_dec staging a copy
            (dec / '.take-x').mkdir()
            out = Path(folder) / 'copy'
            app.copy_whole_dec(dec, out)
            self.assertEqual(sorted(p.name for p in out.iterdir()), [B])

    def test_a_decrypt_cut_short_mid_extract_is_decrypted_again(self):
        fake = HalfThenWhole()
        fake.fail[B] = garlic.Unavailable(503)
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.object(app.G, 'decrypt', side_effect=fake), patch.object(app, 'W', app.G), \
                patch.object(app.G, 'reachable', return_value=True), patch.object(app.G, 'key', 'k' * 32), \
                patch.dict(app.JOB, {'status': 'idle', 'log': [], 'crypto': {}}):
            sess = Path(folder) / 'sess'
            image = sess / 'lib' / B
            image.parent.mkdir(parents=True)
            image.write_bytes(b'\x02' * 64)
            cache = Path(folder) / 'cache'
            with self.assertRaises(garlic.Unavailable):
                app.decrypt_now(sess, image, cache, progress=False)
            top = sess / 'dec' / B
            self.assertTrue((top / app.inner_name(B)).is_file())        # half there, JSAV and all
            self.assertTrue(app.damaged(B, top))
            self.assertIsNone(app.reuse_slot(sess, image, cache))      # not read: decrypted again
            slot = app.decrypt_now(sess, image, cache, progress=False)
            self.assertEqual(Path(slot['dir']), top)
            self.assertFalse(app.extracting(top))
            self.assertIsNone(app.damaged(B, top))
            self.assertTrue((top / 'chives.dat').is_file())


if __name__ == '__main__':
    unittest.main()
