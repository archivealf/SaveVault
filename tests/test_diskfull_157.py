# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch diskfull-157; jriftq, Discord, Save Garage 1.56.0 on Windows): opening the editor ended with
"Problem: internal  Error code: internal  OSError(28, 'No space left on device')  Traceback ... app.py, line 1033, in
run". The drive was full, and the page said "Something went wrong".

Now an OSError a job, a background decrypt or a request ends with goes through app.os_fail: a full drive (ENOSPC, or
Windows' ERROR_DISK_FULL 112 / ERROR_HANDLE_DISK_FULL 39) is disk_full, with the bytes free on the data folder's drive;
a write in the data folder refused (EACCES, EPERM: an antivirus, Controlled Folder Access) is data_folder_denied. A
download, or saving edits, is refused at once (need_room) when the drive is nearly full, and the download's backup
(orig/), the edited save's folder (mod/<save>) and the files they hold are made whole or not at all, so a failed write
never leaves half a save that could be taken for a good one. The page's cards show the data folder and the free space,
with Open the folder, in all 14 languages. None of this needs a PS5 or GarlicSaves."""
import errno
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
from test_recovery import make_session, post, SLOT

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
ENGINE = (ROOT / 'engine' / 'app.py').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
MB = 1024 * 1024


def enospc(name=None):
    return OSError(errno.ENOSPC, 'No space left on device', name)


def win_error(winerror, name=None):
    """An OSError as Windows gives it for a Win32 error: errno EINVAL here, so only winerror says what it is."""
    e = OSError(errno.EINVAL, 'There is not enough space on the disk', name)
    e.winerror = winerror
    return e


def run_job(fn, kind='download'):
    """Start a job that runs fn and wait for it to end: app.JOB as it ended."""
    app.start_job(kind, fn)
    deadline = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < deadline:
        time.sleep(0.01)
    return app.JOB


class Data(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'SaveGarage'
        self.data.mkdir()
        self.patches = [patch.object(app, 'DATA', self.data), patch.dict(app.JOB), patch.object(app, 'kill_proc')]
        for p in self.patches:
            p.start()
        app.JOB.update(status='idle')

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()


class Mapping(Data):
    def test_enospc_and_the_windows_disk_full_codes_are_disk_full(self):
        for e in (enospc(), enospc(str(self.data / 'x')), win_error(112), win_error(39), OSError(errno.EDQUOT, 'Disk quota exceeded')):
            self.assertEqual(app.os_error_kind(e), 'disk_full', repr(e))
            f = app.os_fail(e)
            self.assertEqual(f.code, 'disk_full')
            self.assertIsInstance(f.info['free'], int)
            self.assertEqual(f.info['need'], app.DISK_MIN_FREE)

    def test_an_error_raised_from_a_full_drive_is_disk_full(self):
        try:
            try:
                raise enospc()
            except OSError as inner:
                raise RuntimeError('could not keep the copy') from inner
        except RuntimeError as outer:
            self.assertEqual(app.os_error_kind(outer), 'disk_full')

    def test_a_refused_write_in_the_data_folder_is_data_folder_denied(self):
        for err in (errno.EACCES, errno.EPERM):
            e = PermissionError(err, 'Permission denied', str(self.data / 'consoles' / 'x' / 'orig'))
            self.assertEqual(app.os_error_kind(e), 'data_folder_denied')
            self.assertEqual(app.os_fail(e).code, 'data_folder_denied')
        moved = PermissionError(errno.EACCES, 'Access is denied', '/elsewhere/a', None, str(self.data / 'b'))
        self.assertEqual(app.os_error_kind(moved), 'data_folder_denied')        # os.replace into the data folder

    def test_other_refusals_stay_as_they_were(self):
        # a port on Linux (no file: the page's own permission card), a file outside the data folder, a missing file
        for e in (PermissionError(errno.EACCES, 'Permission denied'), PermissionError(errno.EACCES, 'Permission denied', '/usr/bin/x'),
                  FileNotFoundError(errno.ENOENT, 'No such file', str(self.data / 'x')), ValueError('x')):
            self.assertIsNone(app.os_error_kind(e), repr(e))
            self.assertIsNone(app.os_fail(e))

    def test_free_space_is_read_on_the_nearest_folder_and_none_when_it_cant_be(self):
        self.assertEqual(app.disk_free(self.data / 'not' / 'made' / 'yet'), shutil.disk_usage(str(self.data)).free)
        with patch.object(app.shutil, 'disk_usage', side_effect=OSError('no')):
            self.assertIsNone(app.disk_free())
            self.assertIsNone(app.os_fail(enospc()).info['free'])


class JobsSayIt(Data):
    def test_a_job_that_fills_the_drive_ends_with_disk_full_not_internal(self):
        def fn():
            raise enospc(str(self.data / 'consoles' / 'C0151B94DE35' / 'sessions' / 'x'))
        with patch.object(app, 'disk_free', return_value=42 * MB):
            job = run_job(fn)
        self.assertEqual((job['status'], job['error']['code']), ('error', 'disk_full'))
        self.assertEqual((job['error']['free'], job['error']['need']), (42 * MB, app.DISK_MIN_FREE))
        self.assertIn('42 MB', job['error']['detail'])
        self.assertNotIn(str(self.data), job['error']['detail'])                 # scrubbed, as every detail is
        self.assertIn('<data>', job['error']['detail'])

    def test_windows_disk_full_in_a_job(self):
        job = run_job(lambda: (_ for _ in ()).throw(win_error(112)))
        self.assertEqual(job['error']['code'], 'disk_full')

    def test_a_refused_write_in_a_job_is_data_folder_denied(self):
        name = str(self.data / 'consoles' / 'x' / 'orig' / SLOT)
        job = run_job(lambda: (_ for _ in ()).throw(PermissionError(errno.EACCES, 'Permission denied', name)))
        self.assertEqual(job['error']['code'], 'data_folder_denied')
        self.assertNotIn('free', job['error'])
        self.assertNotIn(str(self.data), job['error']['detail'])

    def test_a_clock_refusal_never_hides_a_full_drive(self):
        with patch.object(app.garlic, 'clock_refused_since', return_value='HTTP 401 at 12:00'):
            job = run_job(lambda: (_ for _ in ()).throw(enospc()))
        self.assertEqual(job['error']['code'], 'disk_full')

    def test_a_background_decrypt_says_it_too(self):
        out = app.decrypt_error(enospc())
        self.assertEqual(out['code'], 'disk_full')
        self.assertIn('free', out)
        self.assertEqual(app.decrypt_error(ValueError('x'))['code'], 'internal')

    def test_a_request_says_it_too(self):
        with patch.dict(app.STATE, {'console': None, 'session': None, 'localEdit': False}), \
                patch.object(app, 'kept_folder', side_effect=enospc(str(self.data / 'x'))), \
                patch.object(app, 'disk_free', return_value=7 * MB):
            status, answer = post('/api/local-open-folder', {})
        self.assertEqual((status, answer['error'], answer['free']), (409, 'disk_full', 7 * MB))
        self.assertNotIn(str(self.data), answer['detail'])
        with patch.dict(app.STATE, {'console': None, 'session': None, 'localEdit': False}), \
                patch.object(app, 'kept_folder', side_effect=PermissionError(errno.EPERM, 'denied', str(self.data / 'x'))):
            status, answer = post('/api/local-open-folder', {})
        self.assertEqual((status, answer['error']), (409, 'data_folder_denied'))


class RefusedEarly(Data):
    def test_a_download_is_refused_before_anything_is_written(self):
        console = self.data / 'consoles' / 'C0151B94DE35'
        with patch.dict(app.STATE, {'console': {'hostId': 'C0151B94DE35', 'host': '192.0.2.1', 'firmware': '1'}, 'paired': True}), \
                patch.object(app, 'backend_reachable', return_value=True), patch.object(app, 'console_dir', return_value=console), \
                patch.object(app, 'disk_free', return_value=120 * MB), patch.object(app, 'relay') as relay:
            with self.assertRaises(app.Fail) as got:
                app.job_download()
        self.assertEqual((got.exception.code, got.exception.info['free']), ('disk_full', 120 * MB))
        self.assertIn('not enough room for a download', got.exception.detail)
        self.assertFalse((console / 'sessions').exists())
        relay.assert_not_called()

    def test_a_download_goes_ahead_with_room_or_when_free_space_cant_be_read(self):
        for free in (app.DISK_MIN_FREE, None):
            with patch.object(app, 'disk_free', return_value=free):
                app.need_room('a download')

    def test_saving_edits_is_refused_on_a_nearly_full_drive(self):
        slot = {'file': SLOT, 'dir': str(self.data / 'dec' / SLOT), 'inner': 'SARC0001'}
        with patch.dict(app.STATE, {'session': str(self.data), 'localEdit': False}), patch.object(app, 'slot_by_file', return_value=slot), \
                patch.object(app, 'disk_free', return_value=app.EDIT_MIN_FREE - 1), patch.object(app.savedit, 'apply') as apply:
            with self.assertRaises(app.Fail) as got:
                app.patch_prepare(SLOT, {})
        self.assertEqual(got.exception.code, 'disk_full')
        self.assertEqual(got.exception.info['need'], app.EDIT_MIN_FREE)
        apply.assert_not_called()

    def test_the_job_says_disk_full_with_what_is_free(self):
        with patch.object(app, 'disk_free', return_value=3 * MB):
            job = run_job(lambda: app.need_room('a download'))
        self.assertEqual((job['error']['code'], job['error']['free']), ('disk_full', 3 * MB))


class NeverHalfWritten(Data):
    def half_then_full(self, src, dst, *a, **kw):
        """shutil.copyfile on a drive that fills up half way: half the file, then ENOSPC."""
        data = Path(src).read_bytes()
        Path(dst).write_bytes(data[:len(data) // 2])
        raise enospc(str(dst))

    def test_a_download_backup_is_whole_or_not_there(self):
        sess = self.data / 'consoles' / 'C0151B94DE35' / 'sessions' / '20261209-120000'
        lib = sess / 'lib'
        lib.mkdir(parents=True)
        imgs = []
        for n in ('sdimg_SAVEDATASARC0001', 'sce_bu_x.bin'):
            (lib / n).write_bytes(os.urandom(4096))
            imgs.append(lib / n)
        with patch.object(app.shutil, 'copyfile', self.half_then_full):
            with self.assertRaises(OSError):
                app.keep_originals(sess, imgs)
        self.assertEqual(sorted(p.name for p in sess.iterdir()), ['lib'])         # no orig/, no orig.part
        self.assertFalse(app.kept_download(sess))                                  # so never listed as a backup
        self.assertNotIn('C0151B94DE35/20261209-120000', app.offline_backups())
        app.keep_originals(sess, imgs)                                             # with room it is made whole
        self.assertEqual(sorted(p.name for p in (sess / 'orig').iterdir()), ['hashes.json', 'sce_bu_x.bin', 'sdimg_SAVEDATASARC0001', 'sizes.json'])
        self.assertEqual((sess / 'orig' / 'sdimg_SAVEDATASARC0001').read_bytes(), imgs[0].read_bytes())
        self.assertFalse((sess / 'orig.part').exists())

    def test_a_retried_decrypt_fills_the_backup_whole_or_not_at_all(self):
        sess = self.data / 'sess'
        make_session(sess, image=os.urandom(4096))
        (sess / 'orig' / SLOT).unlink()
        src = next((sess / 'lib' / 'Saves').rglob(SLOT))
        with patch.object(app.shutil, 'copyfile', self.half_then_full):
            with self.assertRaises(OSError):
                app.copy_whole(src, sess / 'orig' / SLOT)
        self.assertEqual(list((sess / 'orig').iterdir()), [])
        app.copy_whole(src, sess / 'orig' / SLOT)
        self.assertEqual((sess / 'orig' / SLOT).read_bytes(), src.read_bytes())
        self.assertIn('copy_whole(f, dst)', ENGINE)
        self.assertIn("write_whole(orig / 'hashes.json'", ENGINE)

    def test_write_whole_keeps_the_earlier_file(self):
        path = self.data / 'chives.dat'
        path.write_bytes(b'GOOD' * 100)

        class Full:
            def __init__(self, name, mode):
                self.f = open(name, mode)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.f.close()

            def write(self, data):
                self.f.write(data[:3])
                raise enospc(str(path))
        with patch.object(app, 'open', Full, create=True):
            with self.assertRaises(OSError):
                app.write_whole(path, b'NEW' * 100)
        self.assertEqual(path.read_bytes(), b'GOOD' * 100)
        self.assertEqual([p.name for p in self.data.iterdir()], ['chives.dat'])
        with patch.object(app.os, 'replace', side_effect=enospc(str(path))):
            with self.assertRaises(OSError):
                app.write_whole(path, b'NEW')
        self.assertEqual([p.name for p in self.data.iterdir()], ['chives.dat'])
        app.write_whole(path, b'NEW')
        self.assertEqual(path.read_bytes(), b'NEW')

    def test_an_edited_save_that_fails_half_way_leaves_the_earlier_edits(self):
        sess = self.data / 'sess'
        dec = sess / 'dec' / SLOT
        dec.mkdir(parents=True)
        (dec / 'SARC0001').write_bytes(b'ORIGINAL')
        mod = sess / 'mod' / SLOT
        mod.mkdir(parents=True)
        (mod / 'SARC0001').write_bytes(b'EARLIER EDITS')
        slot = {'file': SLOT, 'dir': str(dec), 'inner': 'SARC0001'}
        with patch.dict(app.STATE, {'session': str(sess), 'localEdit': False}), patch.object(app, 'slot_by_file', return_value=slot), \
                patch.object(app.savedit, 'apply', return_value=(b'NEW EDITS', [{'label': 'x'}])), \
                patch.object(app, 'date_edited', side_effect=enospc(str(mod / 'chives.dat'))):
            job = run_job(lambda: app.patch_prepare(SLOT, {}), kind='patch')
        self.assertEqual(job['error']['code'], 'disk_full')
        self.assertEqual((mod / 'SARC0001').read_bytes(), b'EARLIER EDITS')
        self.assertEqual(sorted(p.name for p in (sess / 'mod').iterdir()), [SLOT])     # no .part left over
        with patch.dict(app.STATE, {'session': str(sess), 'localEdit': False}), patch.object(app, 'slot_by_file', return_value=slot), \
                patch.object(app.savedit, 'apply', return_value=(b'NEW EDITS', [{'label': 'x'}])), \
                patch.object(app, 'prepare_encrypt'), patch.object(app, 'summarize', side_effect=lambda p: p):
            ready = app.patch_prepare(SLOT, {})
            self.assertEqual((ready['mod'] / 'SARC0001').read_bytes(), b'EARLIER EDITS')    # until patch_finish (#276)
            app.patch_finish(ready)
        self.assertEqual((ready['mod'] / 'SARC0001').read_bytes(), b'NEW EDITS')
        self.assertEqual(sorted(p.name for p in (sess / 'mod').iterdir()),
                         [SLOT, SLOT + '.changes.json', SLOT + '.edits.json', SLOT + app.ENCRYPT_PENDING])

    def test_a_folder_swap_cut_short_gets_its_earlier_folder_back(self):
        src, dest = self.data / 'src', self.data / 'mod' / SLOT
        src.mkdir()
        (src / 'a').write_bytes(b'new')
        old = dest.with_name('.%s.old' % dest.name)
        old.mkdir(parents=True)
        (old / 'a').write_bytes(b'earlier')                  # a power cut between the two renames
        with patch.object(app.shutil, 'copytree', side_effect=enospc()):
            with self.assertRaises(OSError):
                app.stage_folder(src, dest)
        self.assertEqual((dest / 'a').read_bytes(), b'earlier')
        self.assertFalse(old.exists())
        app.stage_folder(src, dest)
        app.swap_in(dest, {}, dest.with_name(SLOT + app.ENCRYPT_PENDING))
        self.assertEqual((dest / 'a').read_bytes(), b'new')
        self.assertEqual(sorted(p.name for p in dest.parent.iterdir()), [SLOT, SLOT + app.ENCRYPT_PENDING])



class TheFolder(Data):
    def test_open_the_folder_opens_the_data_folder(self):
        seen = []
        with patch.dict(app.STATE, {'console': None, 'session': None, 'localEdit': False}), \
                patch.object(app, 'open_folder', lambda p: seen.append(Path(p))):
            status, answer = post('/api/local-open-folder', {'id': 'data'})
        self.assertEqual((status, seen, answer['path']), (200, [self.data], str(self.data)))

    def test_the_state_names_the_data_folder_to_this_computer_only(self):
        try:
            for here, want in ((True, str(self.data)), (False, None)):
                app.REQUEST.loopback = here
                with patch.object(app, 'backup_ready', return_value=False):
                    self.assertEqual(app.public_state()['dataFolder'], want)
        finally:
            app.REQUEST.loopback = False


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def cards(self, body):
        from test_problem_cards import node
        return node(body)

    def test_the_cards(self):
        out = self.cards(r"""pbDataFolder = 'C:\\Users\\p\\AppData\\Local\\SaveGarage';
          const full = problemOf({code: 'disk_full', detail: 'OSError(28)', free: 157286400}, {kind: 'download'});
          const big = problemOf({code: 'disk_full', free: 2.5 * 1073741824});
          const denied = problemOf({code: 'data_folder_denied', detail: "PermissionError(13, 'Permission denied')"}, {kind: 'download'});
          const card = problemCard({code: 'disk_full', free: 157286400});
          pbDataFolder = null;
          const away = problemOf({code: 'disk_full', free: 157286400});
          const awayCard = problemCard({code: 'disk_full'});
          console.log(JSON.stringify({full, big, denied, card, away, awayCard}));""")
        full, denied = out['full'], out['denied']
        self.assertEqual(full['title'], 'Your computer’s drive is full')
        self.assertTrue(full['why'].startswith('Your computer’s drive is full, so Save Garage couldn’t save its working files.'))
        self.assertIn('a few hundred MB', full['why'])
        self.assertEqual(full['fix'], {'act': 'open-folder', 'label': 'Open the folder', 'data': {'id': 'data'}, 'here': True})
        self.assertEqual((full['folder'], full['free']), ('C:\\Users\\p\\AppData\\Local\\SaveGarage', '150 MB'))
        self.assertEqual(out['big']['free'], '2.5 GB')
        self.assertEqual(denied['key'], 'data_folder_denied')          # not the Linux port card a PermissionError otherwise is
        self.assertIn('Controlled Folder Access', ' '.join(map(str, denied['steps'])))
        self.assertIsNone(denied['free'])
        card = out['card']
        self.assertIn('data-act="open-folder" data-id="data"', card)
        self.assertIn('<code dir="ltr" data-no-i18n>C:\\Users\\p\\AppData\\Local\\SaveGarage</code>', card)
        self.assertIn('Free space on that drive: 150 MB', card)
        # from another device the engine sends no folder: no path, and no button that can't open anything there
        self.assertIsNone(out['away']['fix'])
        self.assertIsNone(out['away']['folder'])
        self.assertNotIn('open-folder', out['awayCard'])
        self.assertNotIn('data folder:', out['awayCard'])
        for p in (full, denied):
            for t in [p['title'], p['why']] + [x for s in p['steps'] for x in (s if isinstance(s, list) else [s])]:
                self.assertNotIn('—', t)

    def test_the_page_keeps_the_folder_and_the_free_bytes(self):
        self.assertIn('pbDataFolder = st.dataFolder || null;', JS)
        self.assertIn('if (data && Number.isFinite(data.free)) e.free = data.free;', JS)


class Translations(unittest.TestCase):
    TEXTS = ['Your computer’s drive is full, so Save Garage couldn’t save its working files. Free up some space on the drive that holds Save Garage’s data folder (it needs at least a few hundred MB for a download and its backup), then try again.',
             'This computer didn’t let Save Garage write in its data folder. An antivirus, or Windows’ Controlled Folder Access, usually blocks it. Allow Save Garage there, then try again.',
             'Your computer’s drive is full', 'Free up space on the drive that holds Save Garage’s data folder.',
             'Empty the Recycle Bin or Trash, and delete or move big files you don’t need, such as old videos or downloads.',
             'Leave at least a few hundred MB free.', 'Save Garage couldn’t write in its data folder',
             'Allow Save Garage in your antivirus, or add its data folder as an exception.', 'If Controlled Folder Access is on, allow Save Garage there.',
             'Windows Security, then Virus & threat protection, then Manage ransomware protection, then Allow an app through Controlled folder access.',
             'Close any program or folder window that has Save Garage’s files open.', 'Save Garage’s data folder:',
             'Free space on that drive: {0} MB', 'Free space on that drive: {0} GB']

    def test_every_text_in_all_12_languages(self):
        self.assertEqual(len(LANGS), 15)
        for t in self.TEXTS:
            self.assertIn(t.split(' {0}')[0], JS)             # each is the page's own text
        for code, d in LANGS.items():
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotEqual(d[t], t, (code, t))
                self.assertNotIn('—', d[t], (code, t))
                self.assertEqual('{0}' in t, '{0}' in d[t], (code, t))


if __name__ == '__main__':
    unittest.main()
