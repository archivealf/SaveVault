"""GitHub #479: the Xbox "Save timestamped backup" directory picker is shown owned and top-most so it comes to the
front instead of opening hidden behind the Save Garage window, where (worse under Run as administrator) it was never
seen and sat until the old 300 s timeout, so the backup failed with a raw TimeoutExpired. A dialog that cannot be
shown now fails fast with a clear message instead of a long hang. Synthetic only; no folder dialog is ever opened."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                                   # noqa: E402  (puts engine/ on the path)
import app                                                     # noqa: E402
from xbox_cloud import controller                              # noqa: E402
from xbox_cloud.common import ToolError                        # noqa: E402

PS = 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'


class BackupDialog(TX.CloudRoundTrips):
    def setUp(self):
        super().setUp()
        self.c.download()

    def picker(self, **result):
        """Patch the picker's subprocess.run to answer with result (or a side_effect), and the PowerShell path."""
        run = patch.object(controller.subprocess, 'run',
                           side_effect=result.pop('side_effect')) if 'side_effect' in result \
            else patch.object(controller.subprocess, 'run', return_value=SimpleNamespace(**result))
        return run, patch('xbox_cloud.native_bridge.powershell', return_value=PS)

    def test_dialog_is_owned_top_most_and_not_the_old_hidden_300s_one(self):
        run, ps = self.picker(returncode=0, stdout=str(self.data / 'dest'))
        with run as r, ps:
            self.c.choose_backup()
        script = r.call_args[0][0][4]                           # powershell -NoProfile -STA -Command <script>
        self.assertIn('TopMost', script)                       # an owner window brings the dialog to the front
        self.assertIn('ShowDialog($owner)', script)            # the FolderBrowserDialog is parented to that owner
        self.assertEqual(r.call_args.kwargs['timeout'], controller.BACKUP_DIALOG_SECONDS)
        self.assertNotEqual(r.call_args.kwargs['timeout'], 300)

    def test_chosen_directory_is_copied_into_a_timestamp_folder(self):
        run, ps = self.picker(returncode=0, stdout=str(self.data / 'dest'))
        with run, ps:
            self.c.choose_backup()
        self.assertIsNotNone(self.c.exported)
        self.assertEqual(self.c.exported.parent, self.data / 'dest')
        self.assertTrue((self.c.exported / 'backup.json').exists())
        self.assertEqual(app.JOB.get('stage'), 'xbox_backup_saved')

    def test_cancel_leaves_nothing_exported(self):
        run, ps = self.picker(returncode=0, stdout='')
        with run, ps:
            self.c.choose_backup()
        self.assertIsNone(self.c.exported)
        self.assertEqual(app.JOB.get('stage'), 'xbox_backup_cancelled')

    def test_a_dialog_that_cannot_be_shown_fails_fast_not_a_five_minute_hang(self):
        run, ps = self.picker(side_effect=subprocess.TimeoutExpired(cmd=[PS], timeout=controller.BACKUP_DIALOG_SECONDS))
        with run, ps:
            with self.assertRaisesRegex(ToolError, 'xbox_folder_failed'):
                self.c.choose_backup()
        self.assertIsNone(self.c.exported)

    def test_powershell_failure_is_a_clear_error(self):
        run, ps = self.picker(returncode=1, stdout='')
        with run, ps:
            with self.assertRaisesRegex(ToolError, 'xbox_folder_failed'):
                self.c.choose_backup()
        self.assertIsNone(self.c.exported)


if __name__ == '__main__':
    unittest.main()
