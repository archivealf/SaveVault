"""1.56.0: Open download directory reliably opens an existing folder (or says clearly why it can't), and an Xbox
download lists its latest saves. Never contacts Xbox or uses player data."""
import copy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vendor'))
import app
import xboxsave as X
from xbox_cloud import controller as C
from xbox_cloud.controller import Controller
from test_xbox_cloud import MemoryStorage, story_jsav
from test_xboxsave import KEYS, template


class OpenFolderAndListing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_state, self.old_job = copy.deepcopy(app.STATE), copy.deepcopy(app.JOB)
        self.patches = [patch.object(app, 'DATA', self.data), patch.object(app, 'xbox_keys', lambda: KEYS)]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None)
        app.JOB.update(status='idle')
        app.JOB['log'] = []
        self.c = Controller(app)
        self.c.storage = MemoryStorage()
        self.opened = []

    def tearDown(self):
        self.c.close()
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def opener(self):
        return patch.object(C, 'open_in_file_manager', lambda p: self.opened.append(Path(p)))

    # Open download directory -------------------------------------------------

    def test_opens_the_download_folder(self):
        self.c.download()
        with self.opener():
            out = self.c.open_folder('download')
        self.assertEqual(out, {'opened': True, 'path': str(self.c.batch)})
        self.assertEqual(self.opened, [self.c.batch])

    def test_opens_the_backup_folder(self):
        self.c.download()
        self.c.exported = self.c.batch.parent / 'an-export'
        self.c.exported.mkdir()
        with self.opener():
            out = self.c.open_folder('backup')
        self.assertEqual(out['path'], str(self.c.exported))
        self.assertEqual(self.opened, [self.c.exported])

    def test_missing_folder_opens_nearest_parent_and_does_not_fail(self):
        self.c.download()
        gone = self.c.batch
        import shutil
        shutil.rmtree(gone)
        with self.opener():
            out = self.c.open_folder('download')
        # it still opened something that exists (the downloads root), rather than doing nothing
        self.assertTrue(self.opened and self.opened[0].is_dir())
        self.assertEqual(self.opened[0], gone.parent)
        self.assertEqual(out['path'], str(gone.parent))

    def test_missing_downloads_root_is_recreated(self):
        self.c.download()
        import shutil
        shutil.rmtree(self.c.root / 'downloads')
        with self.opener():
            self.c.open_folder('download')
        self.assertTrue((self.c.root / 'downloads').is_dir())
        self.assertTrue(self.opened[0].is_dir())

    def test_no_download_surfaces_a_clear_error(self):
        self.assertIsNone(self.c.batch)
        with self.opener():
            with self.assertRaises(app.Fail) as e:
                self.c.open_folder('download')
        self.assertEqual(e.exception.code, 'xbox_no_download')
        self.assertEqual(self.opened, [])

    def test_opener_failure_is_surfaced_not_silent(self):
        self.c.download()
        def boom(path):
            raise OSError('no file manager')
        with patch.object(C, 'open_in_file_manager', boom):
            with self.assertRaises(app.Fail) as e:
                self.c.open_folder('download')
        self.assertEqual(e.exception.code, 'xbox_open_folder_failed')
        self.assertIn('no file manager', str(e.exception.detail))

    def test_dispatch_folder_returns_the_opened_path(self):
        self.c.download()
        fake_os = SimpleNamespace(name='nt', startfile=lambda p: self.opened.append(Path(p)))
        with patch.object(C, 'os', fake_os):
            out = self.c.dispatch('folder', {'which': 'download'})
        self.assertEqual(out, {'opened': True, 'path': str(self.c.batch)})
        self.assertEqual(self.opened, [self.c.batch])

    # Latest saves are listed -------------------------------------------------

    def test_lists_all_story_saves_newest_first(self):
        # a third save, written in the game later than the two the storage starts with
        raw = X.encode(story_jsav(), template(X.XBOX, slot='SARC0007', percent=12.5, when=1800000000), KEYS)
        self.c.storage.add('SARC0007,savedGame',
                           {X.BLOB_DATA: raw, X.BLOB_HEADER: X.save_game_header(raw), 'unknown': b'x'})
        self.c.download()
        saves = self.c.public()['saves']
        self.assertEqual({s['slot'] for s in saves}, {'SARC0003', 'SARC0015', 'SARC0007'})
        times = [s['savedAt'] for s in saves]
        self.assertEqual(times, sorted(times, reverse=True))        # the latest save is first
        self.assertEqual(saves[0]['slot'], 'SARC0007')

    def test_story_save_with_a_wrong_header_is_left_out_but_logged(self):
        raw = X.encode(story_jsav(), template(X.XBOX, slot='SARC0009', percent=5.0), KEYS)
        bad_header = bytearray(X.save_game_header(raw)); bad_header[-1] ^= 0xFF
        self.c.storage.add('SARC0009,savedGame',
                           {X.BLOB_DATA: raw, X.BLOB_HEADER: bytes(bad_header), 'unknown': b'x'})
        app.JOB['log'] = []
        self.c.download()
        slots = {s['slot'] for s in self.c.public()['saves']}
        self.assertNotIn('SARC0009', slots)                         # the tampered one is not listed
        self.assertEqual(slots, {'SARC0003', 'SARC0015'})           # the good ones still are
        logged = ' '.join(e['m'] for e in app.JOB['log'])
        self.assertIn('SARC0009', logged)                           # and the log says which save and why
        self.assertIn('Save Game Header', logged)


if __name__ == '__main__':
    unittest.main()
