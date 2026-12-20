"""1.60.1 (GitHub #374, macOS 10.12, 1.60.0): signing in always ended with signin_not_saved. save_config refused to
overwrite a config.json that wasn't valid JSON while start-up ignored it, so once the file was damaged the sign-in could
never be kept. Such a file is now set aside as config.json.broken-<time> (the newest 3 kept) and a new one written from
the settings Save Garage still has; a write that fails says why (config_write_cause) in Show details and on the card,
never with a path. Works in a temporary data folder; nothing goes to the network."""
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app            # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
GOT = {'worker_key': 'k' * 40, 'installation_id': 'inst-374', 'username': 'macuser', 'priority': None}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='sg_signinsave_'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.data = self.tmp / 'SaveGarage'
        self.data.mkdir()
        self.cfg = self.data / 'config.json'
        for p in (patch.object(app, 'DATA', self.data), patch.dict(app.CFG, clear=True), patch.dict(app.SIGNIN),
                  patch.dict(app.ACCOUNT), patch.dict(app.ACCOUNT_INFO), patch.dict(app.CONFIG_NOTE),
                  patch.dict(app.JOB, log=[]), patch.object(app.G, 'set_signin'), patch.object(app, 'account_check'),
                  patch('sys.stderr')):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.unlock)

    def unlock(self):
        for p in (self.data, *self.data.glob('*')):
            try:
                os.chmod(str(p), 0o700)
            except OSError:
                pass

    def sign_in(self):
        with patch.object(app.G, 'sign_in', return_value=dict(GOT)):
            app.SIGNIN.update(run=11, status='starting')
            app.signin_run(11, threading.Event())
        return app.garlic_state()

    def broken(self):
        return sorted(p.name for p in self.data.glob('config.json.broken-*'))


class SetAside(Base):
    def test_bad_config_is_set_aside_and_the_sign_in_kept(self):
        self.cfg.write_text('Python[123:456] +[NSApplication load]: closed output\n{"autoUpdate": false', 'utf-8')
        app.CFG.update(autoUpdate=False, serverUrl='https://example.invalid')   # what start-up read before it broke
        st = self.sign_in()
        self.assertEqual(st['signin']['status'], 'done')
        kept = json.loads(self.cfg.read_text('utf-8'))
        self.assertEqual(kept[app.SIGNED_IN]['workerKey'], 'k' * 40)
        self.assertIs(kept['autoUpdate'], False)                    # the settings Save Garage still had
        self.assertEqual(kept['serverUrl'], 'https://example.invalid')
        names = self.broken()
        self.assertEqual(len(names), 1)
        self.assertRegex(names[0], r'^config\.json\.broken-\d{8}-\d{6}$')
        self.assertIn('closed output', (self.data / names[0]).read_text('utf-8'))   # kept as it was, for a report
        note = st['configNote']
        self.assertIn('unreadable (not valid JSON)', note)
        self.assertIn(names[0], note)
        self.assertNotIn(str(self.tmp), note)
        self.assertTrue(any(names[0] in e['m'] for e in app.JOB['log']))

    def test_not_an_object_is_set_aside_too(self):
        self.cfg.write_text('[1, 2]', 'utf-8')
        app.save_config(autoUpdate=True)
        self.assertEqual(json.loads(self.cfg.read_text('utf-8')), {'autoUpdate': True})
        self.assertEqual(len(self.broken()), 1)
        self.assertIn('not a JSON object', app.CONFIG_NOTE['line'])

    def test_bytes_that_arent_text(self):
        self.cfg.write_bytes(b'\xff\xfe\x00garbage')
        app.save_config(remove=('skipVersion',))           # a removal alone still replaces the broken file
        self.assertEqual(json.loads(self.cfg.read_text('utf-8')), {})
        self.assertEqual(len(self.broken()), 1)

    def test_at_most_three_broken_copies(self):
        for i in range(5):
            self.cfg.write_text('not json %d' % i, 'utf-8')
            app.save_config(n=i)
        names = self.broken()
        self.assertEqual(len(names), app.CONFIG_BROKEN_KEEP)
        self.assertEqual(sorted((self.data / n).read_text('utf-8') for n in names), ['not json 2', 'not json 3', 'not json 4'])
        self.assertEqual(json.loads(self.cfg.read_text('utf-8'))['n'], 4)

    def test_a_good_file_is_left_alone(self):
        self.cfg.write_text('{"autoUpdate": true}', 'utf-8')
        app.save_config(skipVersion='9.9.9')
        self.assertEqual(json.loads(self.cfg.read_text('utf-8')), {'autoUpdate': True, 'skipVersion': '9.9.9'})
        self.assertEqual(self.broken(), [])
        self.assertIsNone(app.CONFIG_NOTE['line'])


@unittest.skipIf(os.name == 'nt' or (hasattr(os, 'geteuid') and os.geteuid() == 0), 'needs POSIX permissions, not root')
class WriteFails(Base):
    def assertCause(self, st, cause, *words):
        s = st['signin']
        self.assertEqual((s['status'], s['error'], s['cause']), ('error', 'not_saved', cause))
        for w in words:
            self.assertIn(w, s['detail'])
        self.assertIn('the Save Garage data folder', s['detail'])
        self.assertNotIn(str(self.tmp), s['detail'])
        self.assertNotIn(os.path.expanduser('~'), s['detail'])
        self.assertTrue(any(s['detail'] in e['m'] for e in app.JOB['log']))

    def test_read_only_folder(self):
        self.cfg.write_text('{}', 'utf-8')
        os.chmod(str(self.cfg), 0o400)
        os.chmod(str(self.data), 0o500)
        self.assertCause(self.sign_in(), 'folder_not_writable', 'EACCES', 'isn\'t writable')
        self.assertEqual(json.loads(self.cfg.read_text('utf-8')), {})

    def test_unreadable_file(self):
        self.cfg.write_text('{"autoUpdate": false}', 'utf-8')
        os.chmod(str(self.cfg), 0)
        self.assertCause(self.sign_in(), 'file_not_writable', 'EACCES', 'config.json')
        self.assertEqual(self.broken(), [])                # an unreadable file is the player's, never moved

    def test_owned_by_another_user(self):
        os.chmod(str(self.data), 0o500)
        with patch.object(app.os, 'getuid', return_value=os.getuid() + 1):
            self.assertCause(self.sign_in(), 'not_owner', 'EACCES', 'belongs to another user', 'sudo')

    def test_read_only_drive_and_full_drive(self):
        for no, cause in ((errno.EROFS, 'read_only'), (errno.ENOSPC, 'disk_full')):
            err = OSError(no, os.strerror(no), str(self.cfg))
            with patch.object(app, 'write_private', side_effect=err):
                self.assertCause(self.sign_in(), cause, errno.errorcode[no])

    def test_path_not_found(self):               # the data folder is gone, or Save Garage runs from inside a zip
        for no in (errno.ENOENT, errno.ENOTDIR):
            err = OSError(no, os.strerror(no), str(self.cfg))
            with patch.object(app, 'write_private', side_effect=err):
                self.assertCause(self.sign_in(), 'path_not_found', errno.errorcode[no], 'could not be found')


CHILD = r"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
os.environ['SAVEGARAGE_DATA'] = sys.argv[2]
import app
real, seen = os.open, []
def spy(p, *a, **k):
    fd = real(p, *a, **k)
    if str(p).endswith('.tmp'):
        seen.append(fd)
    return fd
out = open(sys.argv[3], 'w')
for fd in (0, 1, 2):
    os.close(fd)
os.open = spy
try:
    app.write_private(Path(sys.argv[2]) / 'config.json', '{"ok": true}')
    try:
        os.write(1, b'console text after the write')
    except OSError:
        pass
finally:
    os.open = real
out.write(json.dumps(seen))
out.close()
os._exit(0)
"""


@unittest.skipIf(os.name == 'nt', 'POSIX descriptors')
class ClosedStdio(unittest.TestCase):
    """The regression's way in: Save Garage running with stdin, stdout and stderr closed (macOS 10.12 after the Terminal
    went, before macstdio-160) opened config.json's temporary file as descriptor 0, 1 or 2."""
    def test_write_private_never_gets_a_std_descriptor(self):
        tmp = Path(tempfile.mkdtemp(prefix='sg_stdio_'))
        self.addCleanup(shutil.rmtree, str(tmp), True)
        data, res = tmp / 'data', tmp / 'seen.json'
        data.mkdir()
        r = subprocess.run([sys.executable, '-c', CHILD, str(ROOT / 'engine'), str(data), str(res)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        seen = json.loads(res.read_text('utf-8'))
        self.assertEqual(len(seen), 1)
        self.assertGreater(seen[0], 2)
        self.assertEqual(json.loads((data / 'config.json').read_text('utf-8')), {'ok': True})


class Page(unittest.TestCase):
    def block(self):
        i, j = JS.index('const NOT_SAVED_WHY = {'), JS.index('function notSavedSteps(cause)')
        return JS[i:j]

    def test_card_follows_the_cause(self):
        self.assertIn("s.error === 'not_saved' ? notSavedSteps(s.cause)", JS)
        self.assertIn("NOT_SAVED_WHY[s.cause]", JS)
        for cause in ('disk_full', 'read_only', 'path_not_found', 'not_owner', 'folder_not_writable', 'file_not_writable', 'denied'):
            self.assertRegex(self.block(), r'\b%s: ' % cause)
        self.assertIn('Get Info', self.block())
        self.assertIn('g.configNote', JS)

    def test_no_command_and_no_dash(self):
        for s in re.findall(r"'([^']{12,})'", self.block()):
            self.assertNotRegex(s, r'\bchmod\b|\bchown\b|sudo (?!or )[a-z]|Terminal', s)
            self.assertNotIn('—', s)

    def test_every_language(self):
        strings = [s for s in re.findall(r"'([^']{12,})'", self.block())]
        self.assertGreaterEqual(len(strings), 16)
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for s in strings:
                self.assertIn(s, d, (code, s[:50]))
                self.assertNotIn('—', d[s], code)


if __name__ == '__main__':
    unittest.main()
