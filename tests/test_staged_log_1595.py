# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #358: one user's update.log showed every version from 1.31.2 to 1.59.4 staged and none installed, with no
line saying why. The start-up update step (engine/bootstrap.py) now writes one line whenever it leaves a staged update
where it is: the staged version, this copy's version and the reason (updater.staged_check)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import bootstrap
import updater


def write_staged(upd, version, flavour='windows', runtime='rt1', files=True, **build_extra):
    d = Path(upd) / 'staged'
    d.mkdir(parents=True, exist_ok=True)
    build = dict({'flavour': flavour, 'version': version, 'runtime': runtime, 'files': ['engine'],
                  'top': ['Start Save Garage.bat']}, **build_extra)
    (d / 'staged.json').write_text(json.dumps({
        'version': version, 'flavour': flavour, 'asset': 'x.zip', 'sha256': '0' * 64, 'build': build,
        'files': {'SaveGarage/app/engine/app.py': 'a' * 64} if files else {}, 'staged': int(time.time()), 'attempts': 0,
    }), encoding='utf-8')


def make_layout(td, version, mode='install', why=None):
    inst = Path(td) / 'SaveGarage'
    app = inst / 'app'
    (app / 'engine').mkdir(parents=True, exist_ok=True)
    (app / 'engine' / 'app.py').write_text("VERSION = '%s'\n" % version, encoding='utf-8')
    build = {'flavour': 'windows', 'version': version, 'runtime': 'rt1', 'files': ['engine'], 'top': ['Start Save Garage.bat']}
    # desktop=False: the data folder is <root>/data, inside the temporary folder
    return updater.Layout(app, mode=mode, why=why, flavour='windows', install=inst, build=build, desktop=False)


class StagedCheck(unittest.TestCase):
    def test_reasons(self):
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(td, '1.59.4')
            upd = Path(td) / 'update'
            self.assertEqual(updater.staged_check(upd, layout), (None, None))          # nothing staged
            cases = [
                (dict(version='1.59.5'), None),
                (dict(version='1.59.4'), 'it is not newer than this copy'),
                (dict(version='1.31.2'), 'it is not newer than this copy'),
                (dict(version='1.59.5', flavour='macos'), 'it is the macos build and this copy is windows'),
                (dict(version='1.59.5', runtime='rt2'), 'it needs another Python runtime'),
                (dict(version='1.59.5', files=False), 'its list of files is missing'),
            ]
            for kw, want in cases:
                write_staged(upd, **kw)
                st, why = updater.staged_check(upd, layout)
                self.assertEqual(st['version'], kw['version'])
                if want is None:
                    self.assertIsNone(why, kw)
                    self.assertIsNotNone(updater.staged_info(upd, layout))
                else:
                    self.assertTrue(why and why.startswith(want), (kw, why))
                    self.assertIsNone(updater.staged_info(upd, layout))

    def test_desktop_app_too_old(self):
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(td, '1.59.4')
            (layout.install / 'Save Garage.exe').write_bytes(b'MZ')                    # the desktop app's folder
            upd = Path(td) / 'update'
            write_staged(upd, '1.59.5', shellMin='0.3.0')
            with mock.patch.dict(os.environ, {'SAVEGARAGE_SHELL': 'windows/0.2.0'}):
                st, why = updater.staged_check(upd, layout)
            self.assertEqual(why, 'it needs desktop app 0.3.0 or later and this one is 0.2.0')


class StartUpLog(unittest.TestCase):
    def run_step(self, layout, strict_layout=None):
        """bootstrap.run on layout's folder; strict_layout: what the strict detect() finds (default layout)."""
        def detect(root, version, desktop, strict=True, **kw):
            return (strict_layout or layout) if strict else layout
        with mock.patch.object(updater, 'detect', side_effect=detect), \
                mock.patch.object(updater, 'hold_run_lock'), \
                mock.patch.dict(os.environ, {'SAVEGARAGE_DESKTOP': ''}):
            bootstrap.run(layout.root)

    def log_text(self, layout):
        p = layout.data / 'update' / 'update.log'
        return p.read_text('utf-8') if p.is_file() else ''

    def test_a_staged_update_that_is_not_newer_is_logged_with_both_versions(self):
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(td, '1.59.4')
            write_staged(layout.data / 'update', '1.59.4')
            self.run_step(layout)
            self.assertIn('staged 1.59.4 not installed over 1.59.4: it is not newer than this copy', self.log_text(layout))
            self.assertEqual(updater.app_version(layout.root), '1.59.4')            # nothing was changed

    def test_build_json_and_the_app_disagree(self):
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(td, '1.59.4')
            layout.build['version'] = '1.31.2'                     # build.json left behind at an old version
            strict = updater.Layout(layout.root, mode='notify', why='unknown', desktop=False)
            write_staged(layout.data / 'update', '1.59.5')
            self.run_step(layout, strict_layout=strict)
            self.assertIn('staged 1.59.5 not installed over 1.59.4: build.json says 1.31.2 but the app is 1.59.4',
                          self.log_text(layout))

    def test_a_copy_that_cannot_install_says_why(self):
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(td, '1.59.4', mode='notify', why='read_only')
            write_staged(layout.data / 'update', '1.59.5')
            self.run_step(layout)
            self.assertIn("staged 1.59.5 not installed over 1.59.4: this copy can't install updates (read_only)",
                          self.log_text(layout))

    def test_nothing_staged_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(td, '1.59.4')
            self.run_step(layout)
            self.assertNotIn('not installed', self.log_text(layout))

    def test_a_source_checkout_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(td, '1.59.4', mode='notify', why='checkout')
            write_staged(layout.data / 'update', '1.59.5')
            self.run_step(layout)
            self.assertEqual(self.log_text(layout), '')


if __name__ == '__main__':
    unittest.main()
