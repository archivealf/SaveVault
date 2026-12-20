# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch diskfull2-157; fishman3757, Discord, Save Garage 1.56.0 on Windows, PS5): Send back stopped at
"preparing" with "tool_failed ... dt_metadata.py ... write_json_replace ... OSError: [Errno 28] No space left on device".
The PC's drive was full. The disk_full card (diskfull-157) only caught OSErrors raised in the engine itself; a PS5 tool
(its own process, or a thread in process-free mode) ends with its error as text.

Now app.tool_os_fail reads a tool's output: a full drive ([Errno 28], ENOSPC, EDQUOT, Windows' [WinError 112] and
[WinError 39], their messages) is disk_full with the free space, a write refused on a file in the data folder is
data_folder_denied, and anything else stays tool_failed. run_tool and the download worker's error go through it, and
Send back refuses a nearly full drive (need_room) before it encrypts or writes anything, so the page never gets as far as
asking for the PS5's save to be deleted. None of this needs a PS5 or GarlicSaves."""
import errno
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app

MB = 1024 * 1024

# fishman3757's report, as dt_metadata printed it
REPORT = '''Traceback (most recent call last):
  File "C:\\Users\\x\\AppData\\Local\\Programs\\Save Garage\\vendor\\poc\\dt_metadata.py", line 301, in main
    write_json_replace(args.manifest_output, manifest)
  File "C:\\Users\\x\\AppData\\Local\\Programs\\Save Garage\\vendor\\poc\\dt_metadata.py", line 100, in write_json_replace
    temporary.write_text(json.dumps(document, indent=2) + "\\n")
OSError: [Errno 28] No space left on device
'''

FULL_FORMS = (
    REPORT,
    "OSError(28, 'No space left on device')",
    'sqlite3.OperationalError: database or disk is full',
    'ENOSPC',
    'OSError: [Errno %d] Disk quota exceeded' % errno.EDQUOT,
    'EDQUOT while writing generated-metadata.db',
    'Disk quota exceeded',
    "OSError: [WinError 112] There is not enough space on the disk: 'C:\\\\SaveGarage\\\\x'",
    "OSError: [WinError 39] The disk is full",
    'there is not enough space on the disk',
)


def failing(text, code=1):
    """subprocess.run as a tool that ended with code and text on its stderr."""
    return patch.object(app.subprocess, 'run', return_value=subprocess.CompletedProcess([], code, '', text))


def run_job(fn, kind='upload'):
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


class ToolOutput(Data):
    def test_every_full_drive_form_is_disk_full(self):
        for text in FULL_FORMS:
            with failing(text), patch.object(app, 'disk_free', return_value=5 * MB):
                with self.assertRaises(app.Fail, msg=text) as got:
                    app.run_tool(['poc.dt_metadata', '--output', 'x'])
            self.assertEqual(got.exception.code, 'disk_full', text)
            self.assertEqual(got.exception.info, {'free': 5 * MB, 'need': app.DISK_MIN_FREE}, text)

    def test_the_report_says_what_failed_and_what_is_free(self):
        with failing(REPORT), patch.object(app, 'disk_free', return_value=42 * MB):
            with self.assertRaises(app.Fail) as got:
                app.run_tool(['poc.dt_metadata'])
        self.assertIn('[Errno 28] No space left on device', got.exception.detail)
        self.assertIn('42 MB', got.exception.detail)

    def test_a_refused_write_in_the_data_folder_is_data_folder_denied(self):
        inside = str(self.data / 'consoles' / 'C0151B94DE35' / 'sessions' / 'a' / 'upload' / 'generated-metadata.db')
        for text in ("PermissionError: [Errno 13] Permission denied: %r" % inside,
                     "PermissionError: [Errno 1] Operation not permitted: %r -> %r" % (inside + '.tmp', inside),
                     "PermissionError: [Errno 13] Permission denied: 'consoles/C0151B94DE35/sessions/a/upload/x.json'",
                     "PermissionError: [WinError 5] Access is denied: 'consoles\\\\C0151B94DE35\\\\x.json'"):
            with failing(text):
                with self.assertRaises(app.Fail, msg=text) as got:
                    app.run_tool(['poc.dt_metadata'])
            self.assertEqual(got.exception.code, 'data_folder_denied', text)
            self.assertNotIn('free', got.exception.info)

    def test_other_failures_stay_tool_failed(self):
        for text in ("PermissionError: [Errno 13] Permission denied: '/etc/shadow'",
                     'PermissionError: [Errno 13] Permission denied',          # a port, no file: the page's own card
                     'ValueError: bad manifest', ''):
            with failing(text):
                with self.assertRaises(app.Fail, msg=text) as got:
                    app.run_tool(['poc.dt_metadata'])
            self.assertEqual(got.exception.code, 'tool_failed', text)
        self.assertIsNone(app.tool_os_fail(None))

    def test_a_tool_that_succeeds_is_never_read(self):
        with patch.object(app.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, 'No space left on device', '')):
            self.assertEqual(app.run_tool(['poc.dt_metadata']), 'No space left on device')

    @unittest.skipUnless(os.path.exists('/dev/full'), 'needs /dev/full')
    def test_a_real_tool_process_on_a_full_drive(self):
        code = "open('/dev/full', 'w').write('x' * 65536)"
        with patch.object(app, 'py_cmd', return_value=[sys.executable, '-c', code]):
            with self.assertRaises(app.Fail) as got:
                app.run_tool(['poc.dt_metadata'])
        self.assertEqual(got.exception.code, 'disk_full')

    @unittest.skipIf(os.name == 'nt' or (hasattr(os, 'geteuid') and os.geteuid() == 0), 'needs a folder this user cannot write')
    def test_a_real_tool_process_refused_in_the_data_folder(self):
        locked = self.data / 'locked'
        locked.mkdir()
        locked.chmod(stat.S_IRUSR | stat.S_IXUSR)
        try:
            code = "open('locked/generated-metadata.db', 'w')"          # a relative name: the tool runs in the data folder
            with patch.object(app, 'py_cmd', return_value=[sys.executable, '-c', code]):
                with self.assertRaises(app.Fail) as got:
                    app.run_tool(['poc.dt_metadata'])
        finally:
            locked.chmod(stat.S_IRWXU)
        self.assertEqual(got.exception.code, 'data_folder_denied')

    def test_the_job_ends_with_the_disk_full_card(self):
        with failing(REPORT), patch.object(app, 'disk_free', return_value=3 * MB):
            job = run_job(lambda: app.run_tool(['poc.dt_metadata']))
        self.assertEqual((job['error']['code'], job['error']['free']), ('disk_full', 3 * MB))


class Download(Data):
    def test_the_download_workers_full_drive_is_disk_full(self):
        console = self.data / 'consoles' / 'C0151B94DE35'
        err = "OSError: [Errno 28] No space left on device: %r" % str(console / 'x')
        with patch.dict(app.STATE, {'console': {'hostId': 'C0151B94DE35', 'host': '192.0.2.1', 'firmware': '1'}, 'paired': True}), \
                patch.object(app, 'backend_reachable', return_value=True), patch.object(app, 'console_dir', return_value=console), \
                patch.object(app, 'disk_free', return_value=app.DISK_MIN_FREE), patch.object(app, 'relay'), \
                patch.object(app, 'line_reserve'), patch.object(app, 'prefix_path', return_value=self.data / 'p'), \
                patch.object(app, 'download_try', return_value={'err': err, 'stage': 'downloading', 'files': 1, 'entries': []}) as tried:
            with self.assertRaises(app.Fail) as got:
                app.job_download()
        self.assertEqual(got.exception.code, 'disk_full')
        self.assertEqual(tried.call_count, 1)                   # no second try onto the same full drive


class SendBack(Data):
    def test_send_back_is_refused_on_a_nearly_full_drive_before_anything(self):
        sess = self.data / 'consoles' / 'C0151B94DE35' / 'sessions' / 'a'
        sess.mkdir(parents=True)
        stages = []
        with patch.dict(app.STATE, {'console': {'hostId': 'C0151B94DE35'}, 'session': str(sess)}), \
                patch.object(app, 'key_service_state', return_value={'ready': True, 'why': None, 'seconds': None}), \
                patch.object(app, 'disk_free', return_value=app.EDIT_MIN_FREE - 1), \
                patch.object(app, 'stage', side_effect=lambda s, **kw: stages.append(s)), \
                patch.object(app, 'pending_encrypts') as todo, patch.object(app, 'encrypt_pending') as enc, \
                patch.object(app, 'run_tool') as tool, patch.object(app, 'spawn') as spawn:
            with self.assertRaises(app.Fail) as got:
                app.job_upload()
        self.assertEqual(got.exception.code, 'disk_full')
        self.assertEqual(got.exception.info, {'free': app.EDIT_MIN_FREE - 1, 'need': app.EDIT_MIN_FREE})
        self.assertIn('not enough room for sending the saves back', got.exception.detail)
        self.assertEqual(stages, [])                            # never "preparing", never waiting for the PS5
        for m in (todo, enc, tool, spawn):
            m.assert_not_called()

    def test_send_back_goes_ahead_with_room_or_when_free_space_cant_be_read(self):
        for free in (app.EDIT_MIN_FREE, None):
            with patch.object(app, 'disk_free', return_value=free):
                app.need_room('sending the saves back', app.EDIT_MIN_FREE)


if __name__ == '__main__':
    unittest.main()
