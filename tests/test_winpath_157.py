# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch winpath-157; wilmer789., Discord thread 1580578595372277791, the Windows app in Portuguese, version
unknown): decrypting ended with "Error code: internal" and FileNotFoundError(2, 'O sistema não pode encontrar o caminho
especificado'), Windows' "The system cannot find the path specified" (ERROR_PATH_NOT_FOUND, 3, errno 2 in Python), and
the support bot took it for the GarlicSaves outage.

Windows says that for a folder that isn't there and for a path past MAX_PATH (260 with the closing NUL) when long paths
aren't on. These tests:
  * measure the paths Save Garage builds: the slot cache's are 220 characters into the data folder, past the limit in
    C:\\Users\\<name>\\AppData\\Local\\SaveGarage for any name of five characters or more; the re-signed cache's over 330;
  * run the slot cache and a decrypt's extraction on a file system that refuses, as Windows does, any path past the
    limit that isn't in the extended form (MaxPath below), before (refused) and after (works) winpath.long_path;
  * check curl gets its files by name from their folder on Windows (no folder name Windows' curl can't take), that the
    folder curl writes its answer in is made first, and that curl's local file errors (exit 23, 26) are LocalFileError,
    never "can't reach GarlicSaves" and never retried;
  * check the job and a background decrypt end with data_path_missing (the folder, scrubbed, and the path's length), not
    internal and never a GarlicSaves code, and that the page's card and its strings are there in all 14 languages.
Windows itself is mocked: what needs a real Windows PC is listed in dev_scratch/HANDOFF_LOG.md."""
import builtins
import errno
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app
import garlic
import relayworker
import saveline
import slotreuse
import winpath

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
WIN_DATA = 'C:\\Users\\wilmer789\\AppData\\Local\\SaveGarage'      # %LOCALAPPDATA%\SaveGarage for a 9-letter name
HEX = 'e2caeb142e831e5b36d69468efc22e56f145122bcbf005e7c07e418300ad3ae0'
SLOT = 'sdimg_SAVEDATASARC0008'
NOT_FOUND = 'The system cannot find the path specified'


def win_not_found(name=None, winerror=3):
    """FileNotFoundError as Python raises it on Windows for ERROR_PATH_NOT_FOUND: errno 2, winerror 3."""
    e = FileNotFoundError(errno.ENOENT, 'O sistema não pode encontrar o caminho especificado', name)
    e.winerror = winerror
    return e


class MaxPath:
    """A file system that acts as Windows does without long paths: any path longer than `limit` is refused with
    FileNotFoundError(2, NOT_FOUND), unless it is in the extended form, which here is a path that starts with '//' (a
    path Linux opens as it would with one '/'). winpath is set up to give that form (fake_extended). Paths given relative
    to a dir_fd are short, as Windows' own are, and pass."""
    FUNCS = ('stat', 'lstat', 'mkdir', 'scandir', 'listdir', 'rename', 'replace', 'unlink', 'remove', 'rmdir', 'open', 'chmod',
             'utime')

    def __init__(self, limit):
        self.limit, self.refused, self.patches = limit, [], []

    def check(self, p):
        if isinstance(p, int) or p is None:
            return
        s = os.fsdecode(os.fspath(p))
        if len(s) > self.limit and not s.startswith('//'):
            self.refused.append(s)
            raise FileNotFoundError(errno.ENOENT, NOT_FOUND, s)

    def wrap(self, fn, two=False):
        def call(*a, **kw):
            if 'dir_fd' not in kw or kw['dir_fd'] is None:
                if a:
                    self.check(a[0])
                if two and len(a) > 1:
                    self.check(a[1])
            return fn(*a, **kw)
        return call

    def __enter__(self):
        for name in self.FUNCS:
            self.patches.append(patch.object(os, name, self.wrap(getattr(os, name), two=name in ('rename', 'replace'))))
        opener = self.wrap(io.open)
        self.patches += [patch.object(builtins, 'open', opener), patch.object(io, 'open', opener)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()


def fake_extended(s):
    """winpath.extended on this file system (MaxPath): '//' and the absolute path."""
    return s if s.startswith('//') else '/' + os.path.abspath(s)


def windows_like(on=True):
    """winpath as on Windows (with the extended form MaxPath takes), or as on Windows before 1.57.0 (on=False: no
    extended form at all)."""
    return [patch.object(winpath, 'WINDOWS', on), patch.object(winpath, 'extended', fake_extended)]


def slot_folder(root):
    """A decrypted save's folder as GarlicSaves gives it."""
    root.mkdir(parents=True)
    (root / 'chives.dat').write_bytes(b'chives' * 50)
    (root / 'chives.json').write_text('{}', 'utf-8')
    (root / 'SARC0008').write_bytes(os.urandom(4096))
    (root / 'sce_sys').mkdir()
    for n in ('param.sfo', 'icon0.png', 'keystone'):
        (root / 'sce_sys' / n).write_bytes(os.urandom(64))
    return root


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / 'SaveGarage'
        self.data.mkdir()
        # this folder plays C:\Users\wilmer789\AppData\Local\SaveGarage: the same number of characters past it
        self.limit = (winpath.MAX_PATH - 1) - len(WIN_DATA) + len(str(self.data))

    def tearDown(self):
        self.tmp.cleanup()

    def start(self, patches):
        for p in patches:
            p.start()
            self.addCleanup(p.stop)


class Helper(unittest.TestCase):
    def test_extended_form_of_drive_unc_and_relative_parts(self):
        self.assertEqual(winpath.extended('C:\\Users\\wilmer\\AppData\\Local\\SaveGarage'),
                         '\\\\?\\C:\\Users\\wilmer\\AppData\\Local\\SaveGarage')
        self.assertEqual(winpath.extended('C:/Users/x/../y/./z'), '\\\\?\\C:\\Users\\y\\z')
        self.assertEqual(winpath.extended('\\\\nas\\share\\SaveGarage'), '\\\\?\\UNC\\nas\\share\\SaveGarage')
        for done in ('\\\\?\\C:\\a', '\\\\?\\UNC\\nas\\s\\a', '\\\\.\\pipe\\x'):
            self.assertEqual(winpath.extended(done), done)

    def test_strip_gives_the_usual_form_back(self):
        for usual in ('C:\\Users\\wilmer\\a', '\\\\nas\\share\\a'):
            self.assertEqual(winpath.strip(winpath.extended(usual)), usual)
        self.assertEqual(winpath.strip(Path('/tmp/x')), '/tmp/x')

    def test_long_path_changes_nothing_off_windows(self):
        with patch.object(winpath, 'WINDOWS', False):
            p = Path('/tmp/a')
            self.assertIs(winpath.long_path(p), p)
            self.assertEqual(winpath.long_path('/tmp/a'), '/tmp/a')
        with patch.object(winpath, 'WINDOWS', True):
            self.assertIsNone(winpath.long_path(None))
            self.assertEqual(winpath.long_path(''), '')
            self.assertTrue(str(winpath.long_path(Path('/tmp/a'))).startswith(winpath.PREFIX))
            self.assertIsInstance(winpath.long_path(Path('/tmp/a')), Path)

    def test_usual_form_only_when_it_fits(self):
        short = '\\\\?\\C:\\' + 'a' * 100
        self.assertEqual(winpath.usual(short), 'C:\\' + 'a' * 100)
        far = '\\\\?\\C:\\' + 'a' * 300
        self.assertEqual(winpath.usual(far), far)


class Layout(unittest.TestCase):
    """The longest paths Save Garage builds in the data folder, on a usual Windows install."""

    def test_the_slot_cache_is_past_max_path_for_a_nine_letter_user_name(self):
        console = Path('/D') / 'consoles' / 'C0151B94DE35'
        with patch.object(winpath, 'WINDOWS', False):
            cache = slotreuse.scope(console, '1447854d', 'PPSA01547', SLOT)
        deepest = cache / HEX / 'dec' / 'sce_sys' / 'param.sfo'
        rel = str(deepest)[len('/D/'):]
        self.assertEqual(len(rel), 220)
        self.assertGreater(len(WIN_DATA) + 1 + len(rel), winpath.MAX_PATH - 1)     # 265: Windows refuses it
        # past the limit for any user name of 5 characters or more (C:\Users\<name>\AppData\Local\SaveGarage\ is 35 + name)
        self.assertEqual(min(n for n in range(1, 30) if 35 + n + len(rel) > winpath.MAX_PATH - 1), 5)

    def test_the_resigned_cache_is_far_past_it(self):
        console = Path('/D') / 'consoles' / 'C0151B94DE35'
        k = slotreuse.account_key
        with patch.object(winpath, 'WINDOWS', False):
            cache = slotreuse.cache_scope(console, 'resigned-cache', k('1447854d'), 'PPSA01547', k('2a2b2c2d'), k('0' * 16))
        rel = str(cache / HEX / SLOT)[len('/D/'):]
        self.assertGreater(len(WIN_DATA) + 1 + len(rel), 330)

    def test_the_caches_come_in_the_extended_form_on_windows(self):
        with patch.object(winpath, 'WINDOWS', True):
            cache = slotreuse.scope(Path('/D/consoles/C0151B94DE35'), '1447854d', 'PPSA01547', SLOT)
        self.assertTrue(str(cache).startswith(winpath.PREFIX), cache)

    def test_a_download_session_stays_well_under_the_limit(self):
        sess = 'consoles\\C0151B94DE35\\sessions\\20261202-142816'
        deepest = max((sess + '\\lib\\Saves\\1447854d\\PPSA01547\\sdimg_SAVEDATASettingsProfileSettings',
                       sess + '\\dec\\.sg-backup-0123456789ab-1\\.%s.backup-%s.d\\%s\\sce_sys\\param.sfo' % (SLOT, '0' * 32, SLOT)),
                      key=len)
        self.assertLess(len(WIN_DATA) + 1 + len(deepest), winpath.LONG_AT)


class SlotCache(Tmp):
    """remember_pair and cached_dec on a file system that refuses long paths as Windows does."""

    def pair(self):
        console = self.data / 'consoles' / 'C0151B94DE35'
        sess = console / 'sessions' / '20261202-142816'
        image = sess / 'lib' / SLOT
        image.parent.mkdir(parents=True)
        image.write_bytes(os.urandom(8192))
        dec = slot_folder(sess / 'dec' / SLOT)
        cache = slotreuse.scope(console, '1447854d', 'PPSA01547', SLOT)
        return cache, image, dec, sess

    def test_before_long_path_the_cache_is_refused_past_max_path(self):
        self.start(windows_like(False))
        cache, image, dec, sess = self.pair()
        with MaxPath(self.limit) as fs:
            try:
                slotreuse.remember_pair(cache, image, dec, 'a' * 16)
                hit = slotreuse.cached_dec(cache, image, sess / 'again' / SLOT)
            except FileNotFoundError as e:
                self.assertEqual(e.strerror, NOT_FOUND)
                hit = False
        self.assertFalse(hit)                   # never a cache hit: one more GarlicSaves job every time
        self.assertTrue(fs.refused)
        self.assertGreater(max(len(s) for s in fs.refused) - len(str(self.data)) + len(WIN_DATA), winpath.MAX_PATH - 1)

    def test_with_long_path_the_cache_works_past_max_path(self):
        self.start(windows_like(True))
        cache, image, dec, sess = self.pair()
        self.assertTrue(str(cache).startswith('//'))
        with MaxPath(self.limit) as fs:
            slotreuse.remember_pair(cache, image, dec, 'a' * 16)
            again = sess / 'again' / SLOT
            self.assertTrue(slotreuse.cached_dec(cache, image, again))
            self.assertEqual(slotreuse.tree_hash(again), slotreuse.tree_hash(dec))
            self.assertTrue(slotreuse.cached_image(cache, dec, 'a' * 16))
            slotreuse.prune_cache(cache.parent.parent.parent)
        self.assertEqual(fs.refused, [])


def result_zip(top=SLOT):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(top + '/chives.dat', b'c' * 64)
        z.writestr(top + '/SARC0008', b's' * 64)
        z.writestr(top + '/sce_sys/param.sfo', b'p' * 64)
    return buf.getvalue()


class FakeCurl:
    """subprocess.run for garlic's curl command lines: -F files=@<file> is read and -o <file> written as curl would,
    relative to cwd; a file it can't read is exit 26, a file it can't write exit 23. names: the file arguments it got."""

    def __init__(self, body=b'{"job_id": "j1"}'):
        self.body, self.calls, self.names, self.cwds = body, 0, [], []

    def __call__(self, cmd, input=None, capture_output=True, timeout=None, env=None, creationflags=0, cwd=None):
        self.calls += 1
        self.cwds.append(cwd)
        res = type('R', (), {})()
        res.stdout, res.stderr, res.returncode = b'', b'', 0      # as subprocess.run: stdout always there
        where = lambda n: os.path.join(cwd, n) if cwd and not os.path.isabs(n) else n
        for i, a in enumerate(cmd):
            if a == '-F' and cmd[i + 1].startswith('files=@'):
                name = cmd[i + 1][len('files=@'):].split(';')[0]
                self.names.append(name)
                if not os.path.isfile(where(name)):
                    res.returncode, res.stderr = 26, b'curl: (26) Failed to open/read local data from file/application'
                    return res
            if a == '-o':
                self.names.append(cmd[i + 1])
                try:
                    with open(where(cmd[i + 1]), 'wb') as f:
                        f.write(result_zip())
                except OSError:
                    res.returncode, res.stderr = 23, b'curl: (23) Failure writing output to destination'
                    return res
                res.stdout = b'HTTP/1.1 200 OK\r\nContent-Type: application/zip\r\n\r\n'     # -D -, no -w (GitHub #309)
                return res
        res.stdout = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n' + self.body
        return res


class Curl(Tmp):
    def setUp(self):
        super().setUp()
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.g.DOWN_WAITS = (0, 0, 0)
        self.curl = FakeCurl()
        self.start([patch.object(garlic.subprocess, 'run', self.curl)])

    def test_the_folder_curl_writes_the_answer_in_is_made_first(self):
        out = self.root / 'not' / 'made' / 'yet' / 'image.zip'
        self.g._result('j1', str(out))
        self.assertTrue(zipfile.is_zipfile(out))

    def test_on_windows_curl_gets_the_file_by_name_from_its_folder(self):
        folder = self.root / 'Usuário Ñandú 名前' / 'sessions'
        folder.mkdir(parents=True)
        image = folder / SLOT
        image.write_bytes(b'x' * 64)
        with patch.object(garlic, 'CURL_RELATIVE', True):
            self.assertEqual(self.g._submit({'operation': 'decrypt'}, str(image), SLOT), 'j1')
            self.g._result('j1', str(folder / (SLOT + '.zip')))
        self.assertEqual(self.curl.names, [SLOT, SLOT + '.zip'])
        self.assertTrue(all(n.isascii() for n in self.curl.names))
        self.assertEqual(self.curl.cwds, [str(folder), str(folder)])
        self.assertTrue(zipfile.is_zipfile(folder / (SLOT + '.zip')))

    def test_elsewhere_curl_gets_the_whole_path_as_before(self):
        image = self.root / SLOT
        image.write_bytes(b'x' * 64)
        with patch.object(garlic, 'CURL_RELATIVE', False):
            self.g._submit({'operation': 'decrypt'}, str(image), SLOT)
        self.assertEqual(self.curl.names, [image.as_posix()])
        self.assertEqual(self.curl.cwds, [None])

    def test_a_file_name_curl_could_misread_keeps_the_whole_path(self):
        with patch.object(garlic, 'CURL_RELATIVE', True):
            for odd in ('a;b', 'a,b', 'nãme', 'a b'):
                self.assertEqual(garlic.curl_file(os.path.join(str(self.root), odd)), (os.path.join(str(self.root), odd), None))
            self.assertEqual(garlic.curl_file(str(self.root / SLOT)), (SLOT, str(self.root)))
            self.assertEqual(garlic.curl_file(str(self.root / 'lib' / SLOT), str(self.root / 'dec')),
                             (os.path.join('..', 'lib', SLOT), str(self.root / 'dec')))
            self.assertEqual(garlic.curl_file(str(self.root / 'nãme' / SLOT), str(self.root / 'dec'))[1], None)

    def test_a_save_curl_cant_read_is_a_local_file_error_sent_once(self):
        missing = self.root / 'gone' / SLOT
        with self.assertRaises(garlic.LocalFileError) as c:
            self.g._submit({'operation': 'decrypt'}, str(missing), SLOT)
        self.assertEqual(self.curl.calls, 1)    # never tried again: it would only fail again
        e = c.exception
        self.assertEqual((e.exit, e.errno, e.filename, e.writing), (26, errno.ENOENT, str(missing), False))
        self.assertNotIsInstance(e, garlic.GarlicError)
        self.assertNotIsInstance(e, garlic.NetworkError)
        self.assertEqual(saveline.outcome_of(e), 'failed')      # the Save Garage line never hears GarlicSaves is down

    def test_an_answer_curl_cant_write_is_a_local_file_error(self):
        blocker = self.root / 'file'
        blocker.write_bytes(b'')
        with patch.object(os, 'makedirs'):      # a folder that can't be made (here: under a file)
            with self.assertRaises(garlic.LocalFileError) as c:
                self.g._result('j1', str(blocker / 'x' / 'image.zip'))
        self.assertEqual((c.exception.exit, c.exception.writing), (23, True))
        self.assertEqual(self.curl.calls, 1)

    def test_the_backup_service_says_the_same(self):
        w = relayworker.RelayCrypto.__new__(relayworker.RelayCrypto)
        w.curl, w.url, w.version, w.TIMEOUT, w.CONNECT_TIMEOUT = 'curl', 'https://relay.invalid/crypt', '1.57.0', 5, 5
        w.signer = type('S', (), {'sign': lambda self, m: 'sig', 'headers': lambda self: {}})()
        got = {}

        def run(cmd, stdin, timeout, stop=None, cwd=None):
            got.update(cmd=cmd, cwd=cwd)
            return b'', b'curl: (26) read error', 26
        missing = self.root / 'gone' / SLOT
        with patch.object(relayworker, 'run_stoppable', run), patch.object(garlic, 'CURL_RELATIVE', True):
            with self.assertRaises(garlic.LocalFileError) as c:
                w._post('decrypt', str(missing), 'application/octet-stream', SLOT, '', 'a' * 64,
                        str(self.root / 'gone' / ('.%s.backup-x.zip' % SLOT)))
        self.assertEqual(c.exception.filename, str(missing))
        self.assertIn('@' + SLOT, got['cmd'])
        self.assertEqual(got['cwd'], str(self.root / 'gone'))
        # the save in another folder than the result (lib/ and dec/ of a download): its path from curl's folder
        image = self.root / 'Usuário' / 'lib' / SLOT
        result = self.root / 'Usuário' / 'dec' / ('.%s.backup-x.zip' % SLOT)
        with patch.object(relayworker, 'run_stoppable', run), patch.object(garlic, 'CURL_RELATIVE', True):
            with self.assertRaises(garlic.LocalFileError):
                w._post('decrypt', str(image), 'application/octet-stream', SLOT, '', 'a' * 64, str(result))
        self.assertIn('@' + os.path.join('..', 'lib', SLOT), got['cmd'])
        self.assertIn(result.name, got['cmd'])
        self.assertTrue(all(a.isascii() for a in got['cmd']))
        self.assertEqual(got['cwd'], str(result.parent))


class Extract(Tmp):
    """Garlic.decrypt into a data folder deep enough that the decrypted files are past MAX_PATH."""

    def setUp(self):
        super().setUp()
        # the download's folder, 178 characters into a C:\Users\wilmer789 data folder: the folder fits, its files don't
        self.out = self.data / ('d' * 82) / ('e' * 82) / 'sessions' / 'dec'
        self.image = self.data / 'lib' / SLOT
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b'x' * 64)

    def decrypt(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g._job = lambda *a, **k: 'j1'

        def result(job_id, path, stop=None):    # curl writes the zip (by name, from its folder: short enough)
            with open(path, 'wb') as f:
                f.write(result_zip())
        g._result = result
        return g.decrypt(str(self.image), str(self.out)), self.out

    def test_before_long_path_the_extraction_is_refused(self):
        self.start(windows_like(False))
        with MaxPath(self.limit):
            with self.assertRaises(FileNotFoundError) as c:
                self.decrypt()
        self.assertEqual(c.exception.strerror, NOT_FOUND)

    def test_with_long_path_it_is_extracted_and_the_usual_path_comes_back(self):
        self.start(windows_like(True))
        with MaxPath(self.limit) as fs:
            top, out = self.decrypt()
        self.assertEqual(fs.refused, [])
        self.assertEqual(top, os.path.join(str(out), SLOT))     # the usual form: the callers compare it with theirs
        self.assertTrue((Path('/' + str(out)) / SLOT / 'sce_sys' / 'param.sfo').is_file())


class Mapping(Tmp):
    def setUp(self):
        super().setUp()
        self.start([patch.object(app, 'DATA', self.data), patch.dict(app.JOB), patch.object(app, 'kill_proc'),
                    patch.object(app, 'HOME', str(self.root))])
        app.JOB.update(status='idle')
        self.dec = self.data / 'consoles' / 'C0151B94DE35' / 'sessions' / '20261202-142816' / 'dec'

    def run_job(self, fn, kind='download'):
        app.start_job(kind, fn)
        deadline = time.time() + 10
        while app.JOB['status'] == 'running' and time.time() < deadline:
            time.sleep(0.01)
        return app.JOB

    def test_path_not_found_in_the_data_folder_is_data_path_missing(self):
        f = app.path_fail(win_not_found(str(self.dec / (SLOT + '.zip'))))
        self.assertEqual(f.code, 'data_path_missing')
        self.assertEqual(f.info['folder'], '<data>/consoles/<console>/sessions/20261202-142816/dec')
        self.assertFalse(f.info['long'])
        self.assertNotIn(str(self.root), f.detail)

    def test_a_path_too_long_for_windows_says_so(self):
        name = str(self.dec / ('x' * 200) / 'sce_sys' / 'param.sfo')
        with patch.object(winpath, 'WINDOWS', True):
            f = app.path_fail(win_not_found(name))
        self.assertTrue(f.info['long'])
        self.assertEqual(f.info['length'], len(name))
        for e in (win_not_found(None, winerror=206), OSError(errno.ENAMETOOLONG, 'File name too long', str(self.dec / 'x'))):
            self.assertTrue(app.path_fail(e).info['long'], repr(e))

    def test_windows_path_not_found_with_no_file_named(self):
        f = app.path_fail(win_not_found(None))
        self.assertEqual(f.code, 'data_path_missing')
        self.assertIsNone(f.info['length'])
        self.assertIsNone(app.path_fail(FileNotFoundError(errno.ENOENT, 'No such file or directory')))

    def test_an_extended_form_name_counts_as_the_data_folder(self):
        with patch.object(winpath, 'PREFIX', '//?'), patch.object(winpath, 'UNC_PREFIX', '//?UNC/'):
            e = win_not_found('//?' + str(self.dec / 'x.zip'))
            self.assertEqual(app.path_fail(e).code, 'data_path_missing')

    def test_outside_the_data_and_temp_folders_it_stays_internal(self):
        self.assertIsNone(app.path_fail(FileNotFoundError(errno.ENOENT, 'No such file or directory', '/usr/lib/nothing')))
        tmp = os.path.join(tempfile.gettempdir(), 'sg-x', 'y')
        self.assertEqual(app.path_fail(FileNotFoundError(errno.ENOENT, 'No such file or directory', tmp)).code, 'data_path_missing')

    def test_a_download_ends_with_data_path_missing_not_internal(self):
        def fail():
            raise win_not_found(str(self.dec / (SLOT + '.zip')))
        job = self.run_job(fail)
        err = job['error']
        self.assertEqual(err['code'], 'data_path_missing')
        self.assertEqual(err['folder'], '<data>/consoles/<console>/sessions/20261202-142816/dec')
        self.assertIs(err['long'], False)
        self.assertFalse(err['code'].startswith('garlic'))
        self.assertNotIn(str(self.root), json.dumps(err))

    def test_a_raised_during_one_is_found_too(self):
        def fail():
            try:
                raise win_not_found(str(self.dec / 'x'))
            except OSError as e:
                raise RuntimeError('while extracting') from e
        self.assertEqual(self.run_job(fail)['error']['code'], 'data_path_missing')

    def test_other_jobs_keep_internal_except_for_curls_own(self):
        def plain():
            raise FileNotFoundError(errno.ENOENT, 'No such file or directory', str(self.dec / 'x'))
        self.assertEqual(self.run_job(plain, 'patch')['error']['code'], 'internal')

        def curl():
            raise garlic.LocalFileError(26, str(self.dec / 'mod' / 'x.zip'))
        with patch.object(app, 'disk_free', return_value=10 ** 12):
            self.assertEqual(self.run_job(curl, 'patch')['error']['code'], 'data_path_missing')

    def test_curl_that_couldnt_write_on_a_full_drive_is_disk_full(self):
        with patch.object(app, 'disk_free', return_value=5 * 1024 * 1024):
            f = app.path_fail(garlic.LocalFileError(23, str(self.dec / 'x.zip')))
        self.assertEqual(f.code, 'disk_full')

    def test_a_background_decrypt_says_the_same(self):
        out = app.decrypt_error(win_not_found(str(self.dec / (SLOT + '.zip'))))
        self.assertEqual(out['code'], 'data_path_missing')
        self.assertEqual(out['folder'], '<data>/consoles/<console>/sessions/20261202-142816/dec')
        self.assertEqual(app.decrypt_error(garlic.NetworkError('network: x'))['code'], 'garlic_unreachable')

    def test_a_clock_refusal_never_takes_its_place(self):
        self.assertIn('data_path_missing', app.CLOCK_KEEPS)


class Page(unittest.TestCase):
    TEXTS = ['Save Garage couldn’t find a folder it was using on this computer. Something moved or deleted it while Save Garage was working, or its path is too long for Windows. GarlicSaves and your PS5 are fine.',
             'A folder Save Garage uses wasn’t there',
             'Don’t move, rename or delete files in Save Garage’s data folder while it is working.',
             'If an antivirus or a cleanup tool removed files from it, allow Save Garage there.',
             'Add Save Garage’s data folder as an exception in that program.',
             'The path of a file Save Garage was using is too long for Windows. Windows stops at {0} characters unless long paths are turned on.',
             'Choose a shorter data folder.',
             'Set the SAVEGARAGE_DATA environment variable to a short folder, such as C:\\SaveGarage, then start Save Garage again.',
             'Or turn on long paths in Windows.',
             'Set LongPathsEnabled to {0} in the registry, under HKEY_LOCAL_MACHINE\\SYSTEM\\CurrentControlSet\\Control\\FileSystem, then restart the computer.',
             'The folder that wasn’t there:',
             'Length of that path: {0} characters']

    def test_the_card_is_there_and_never_blames_garlicsaves(self):
        self.assertIn("data_path_missing: 'Save Garage couldn’t find a folder", JS)
        self.assertIn("data_path_missing: {title: 'A folder Save Garage uses wasn’t there'", JS)
        self.assertIn("const DATA_CODES = ['disk_full', 'data_folder_denied', 'data_path_missing'];", JS)
        card = JS[JS.index("data_path_missing: {title"):JS.index("open_folder_failed: {tone")]
        self.assertNotRegex(card, r'(?i)down|outage|unreachable')
        self.assertIn('GarlicSaves and your PS5 are fine.', JS)

    def test_every_text_in_all_12_languages(self):
        self.assertEqual(len(LANGS), 15)
        js = JS.replace('\\\\', '\\')
        for t in self.TEXTS:
            self.assertIn(re.split(r' \{0\}| to \{0\}', t)[0], js)
        for code, d in LANGS.items():
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotEqual(d[t], t, (code, t))
                self.assertNotIn('—', d[t], (code, t))
                self.assertEqual('{0}' in t, '{0}' in d[t], (code, t))
                self.assertEqual('SAVEGARAGE_DATA' in t, 'SAVEGARAGE_DATA' in d[t], (code, t))


if __name__ == '__main__':
    unittest.main()
