# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Tests for the experimental replace-without-deleting send-back preparation and diagnostics."""
import json
import shutil
import sqlite3
import struct
import sys
import tempfile
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'vendor'))

import app as sg_app
import savetimes
from poc import dt_metadata


def make_gfp5(entry_id, path, size, mtime, atime=0, ctime=0, final=False):
    h = bytearray(1304)
    struct.pack_into('<I', h, 0, 0x35504647)
    struct.pack_into('<I', h, 4, entry_id)
    if final:
        h[274] = 1
        return h.hex()
    struct.pack_into('<Q', h, 0x20, size)
    struct.pack_into('<Q', h, 0xC0, atime)
    struct.pack_into('<Q', h, 0xD0, mtime)
    struct.pack_into('<Q', h, 0xE0, ctime)
    struct.pack_into('<Q', h, 0xF0, size)
    struct.pack_into('<H', h, 0x110, 0x8180)
    enc = path.encode()
    h[276:276 + len(enc)] = enc
    return h.hex()


class OverwriteUploadTests(unittest.TestCase):
    def test_stamps_current_time_clears_autosync_flushes_wal_and_survives_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            meta_db = tmp_path / 'generated-metadata.db'
            shutil.copyfile(ROOT / 'vendor' / 'poc' / 'templates' / 'single-save.db', meta_db)

            old_ts = 1778473214
            now_ts = 1796100000
            entry_id = 137
            save_path = '/user/home/138c0dbf/savedata_prospero/PPSA01289/sdimg_sce_sdmemory'
            payload = tmp_path / 'sdimg_sce_sdmemory'
            payload.write_bytes(b'A' * 4096)

            with closing(sqlite3.connect(meta_db)) as db:
                db.execute('PRAGMA journal_mode = WAL')
                orig_dev = db.execute('SELECT device_id FROM device_info_tbl').fetchone()[0]
                db.execute(
                    'UPDATE users_savedata_tbl SET already_exists = 1, upload_setting = 1, last_modified_time = ?',
                    (old_ts,),
                )
                db.execute('UPDATE user_info_tbl SET savedata_auto_upload = 1, savedata_auto_sync = 1')
                db.commit()

            manifest_path = tmp_path / 'generated-upload-manifest.json'
            manifest_doc = {
                str(entry_id): {
                    'files': [
                        {
                            'path': save_path,
                            'file': 'sdimg_sce_sdmemory',
                            'size': 4096,
                            'sha256': '',
                            'header': make_gfp5(entry_id, save_path, 4096, old_ts, atime=old_ts, ctime=0),
                        }
                    ],
                    'final_header': make_gfp5(entry_id, '', 0, 0, final=True),
                }
            }
            manifest_path.write_text(json.dumps(manifest_doc, indent=2) + '\n', encoding='utf-8')

            got_old, got_new, updated = sg_app.prepare_overwrite_upload(meta_db, manifest_path, now=now_ts)

            self.assertEqual(got_old, old_ts)
            self.assertEqual(got_new, now_ts)       # strictly newer than old_ts, never jumped into the future
            self.assertEqual(updated, 1)

            # Verify raw bytes copied alone (as dt_source.py sends them) contain every updated column
            raw_copy = tmp_path / 'raw-wire.db'
            raw_copy.write_bytes(meta_db.read_bytes())
            with closing(sqlite3.connect(raw_copy)) as db:
                jmode = db.execute('PRAGMA journal_mode').fetchone()[0]
                new_dev = db.execute('SELECT device_id FROM device_info_tbl').fetchone()[0]
                already, upload_setting, lmt = db.execute(
                    'SELECT already_exists, upload_setting, last_modified_time FROM users_savedata_tbl'
                ).fetchone()
                auto_up, auto_sync = db.execute(
                    'SELECT savedata_auto_upload, savedata_auto_sync FROM user_info_tbl'
                ).fetchone()
            self.assertEqual(jmode.lower(), 'delete')
            self.assertNotEqual(new_dev, orig_dev)
            self.assertEqual(len(new_dev), 32)
            self.assertEqual((already, upload_setting, lmt), (0, 0, got_new))
            self.assertEqual((auto_up, auto_sync), (0, 0))

            after_doc = json.loads(manifest_path.read_text('utf-8'))
            item = after_doc[str(entry_id)]['files'][0]
            hdr = bytes.fromhex(item['header'])
            self.assertEqual(struct.unpack_from('<Q', hdr, savetimes.HEADER_MTIME)[0], got_new)
            self.assertEqual(struct.unpack_from('<Q', hdr, 0xC0)[0], got_new)   # valid atime bumped
            self.assertEqual(struct.unpack_from('<Q', hdr, 0xE0)[0], 0)         # zero ctime left alone
            self.assertEqual(struct.unpack_from('<Q', hdr, 0x20)[0], 4096)
            self.assertEqual(struct.unpack_from('<Q', hdr, 0xF0)[0], 4096)
            self.assertEqual(after_doc[str(entry_id)]['final_header'], manifest_doc[str(entry_id)]['final_header'])

            # Simulate what dt_source.py does right before streaming: validate_payload + sync_upload_metadata
            dt_metadata.validate_payload(payload, entry_id, item)
            dt_metadata.sync_upload_metadata(meta_db, entry_id, after_doc)

            hdr_after_sync = bytes.fromhex(item['header'])
            self.assertEqual(struct.unpack_from('<Q', hdr_after_sync, savetimes.HEADER_MTIME)[0], got_new)
            with closing(sqlite3.connect(meta_db)) as db:
                lmt_after_sync = db.execute('SELECT last_modified_time FROM users_savedata_tbl').fetchone()[0]
            self.assertEqual(lmt_after_sync, got_new)

    def test_steps_only_one_second_when_console_clock_is_ahead_of_pc(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            meta_db = tmp_path / 'generated-metadata.db'
            shutil.copyfile(ROOT / 'vendor' / 'poc' / 'templates' / 'single-save.db', meta_db)

            future_console_ts = 1800000000
            pc_now = 1796100000
            with closing(sqlite3.connect(meta_db)) as db:
                db.execute('UPDATE users_savedata_tbl SET last_modified_time = ?', (future_console_ts,))
                db.commit()

            manifest_path = tmp_path / 'generated-upload-manifest.json'
            manifest_path.write_text('{}\n', encoding='utf-8')

            got_old, got_new, updated = sg_app.prepare_overwrite_upload(meta_db, manifest_path, now=pc_now)
            self.assertEqual(got_old, future_console_ts)
            self.assertEqual(got_new, future_console_ts + 1)
            self.assertEqual(updated, 0)

    def test_b2_request_type_parser(self):
        self.assertEqual(sg_app.b2_request_type('[data] body (8 bytes): 0100000001000000'), 1)
        self.assertEqual(sg_app.b2_request_type('[data] body (8 bytes): 0200000089000000'), 2)
        self.assertEqual(sg_app.b2_request_type('[data] body (8 bytes): 0300000089000000'), 3)
        self.assertIsNone(sg_app.b2_request_type('[data] cmd=0xb2 sub=1 version=0x130 body=8'))
        self.assertIsNone(sg_app.b2_request_type('[data] body (2 bytes): 0100'))

    def _run_overwrite_job(self, lines, expect_done=False):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            meta_db = upload / 'generated-metadata.db'
            shutil.copyfile(ROOT / 'vendor' / 'poc' / 'templates' / 'single-save.db', meta_db)
            save_path = '/user/home/138c0dbf/savedata_prospero/PPSA01289/sdimg_sce_sdmemory'
            manifest_doc = {
                '137': {
                    'files': [{
                        'path': save_path,
                        'file': 'sdimg_sce_sdmemory',
                        'size': 8,
                        'header': make_gfp5(137, save_path, 8, 1778473214),
                    }],
                    'final_header': make_gfp5(137, '', 0, 0, final=True),
                }
            }
            (upload / 'generated-upload-manifest.json').write_text(json.dumps(manifest_doc), encoding='utf-8')
            state = {
                'session': directory,
                'console': {'hostId': 'id', 'host': '192.0.2.2', 'firmware': '14230000'},
                'title': 'PPSA01289',
                'slots': [],
                'user': {'name': 'example', 'id': '138c0dbf'},
                'entryId': 137,
            }
            stack.enter_context(patch.dict(sg_app.STATE, state))
            stack.enter_context(patch.dict(sg_app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'remember_recovery'):
                stack.enter_context(patch.object(sg_app, name))
            stack.enter_context(patch.object(sg_app, 'source_snapshot', return_value=Path(directory)))
            stack.enter_context(patch.object(sg_app, 'console_dir', return_value=Path(directory)))
            stack.enter_context(patch.object(sg_app.time, 'sleep'))
            logs = []
            stack.enter_context(patch.object(sg_app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(sg_app, 'spawn', return_value=SimpleNamespace(stdout=lines)))
            stages = stack.enter_context(patch.object(sg_app, 'stage', wraps=sg_app.stage))
            if expect_done:
                sg_app.job_upload(overwrite=True)
            else:
                with self.assertRaises(sg_app.Fail):
                    sg_app.job_upload(overwrite=True)
            return stages.call_args_list, logs

    def test_job_upload_overwrite_rejected_after_catalogue(self):
        stages, logs = self._run_overwrite_job([
            "[tcp] connection from ('192.0.2.2', 50000)\n",
            "[data] connection from ('192.0.2.2', 50001)\n",
            "[data] cmd=0xb2 sub=1 version=0x130 body=8\n",
            "[data] body (8 bytes): 0100000001000000\n",
            "[cmd] response complete cmd=0x94\n",
        ])
        self.assertEqual(stages[-1].kwargs.get('hint'), 'upload_overwrite_rejected')
        self.assertTrue(any('downloaded the transfer catalogue' in m for m in logs))
        self.assertTrue(any('stopped without requesting save files' in m for m in logs))

    def test_job_upload_overwrite_rejected_after_stat_headers(self):
        save_path = '/user/home/138c0dbf/savedata_prospero/PPSA01289/sdimg_sce_sdmemory'
        stages, logs = self._run_overwrite_job([
            "[tcp] connection from ('192.0.2.2', 50000)\n",
            "[data] connection from ('192.0.2.2', 50001)\n",
            "[data] cmd=0xb2 sub=1 version=0x130 body=8\n",
            "[data] body (8 bytes): 0100000001000000\n",
            "[data] cmd=0xb2 sub=2 version=0x130 body=8\n",
            "[data] body (8 bytes): 0300000089000000\n",
            f"[data] GFP5 id=137 type=3 path={save_path} size=8\n",
            "[cmd] response complete cmd=0x94\n",
        ])
        self.assertFalse(any(c.args == ('transferring',) for c in stages))
        self.assertEqual(stages[-1].kwargs.get('hint'), 'upload_overwrite_rejected')
        self.assertTrue(any('read the catalogue and save headers' in m for m in logs))

    def test_job_upload_overwrite_accepts_and_completes(self):
        save_path = '/user/home/138c0dbf/savedata_prospero/PPSA01289/sdimg_sce_sdmemory'
        stages, logs = self._run_overwrite_job([
            "[tcp] connection from ('192.0.2.2', 50000)\n",
            "[data] connection from ('192.0.2.2', 50001)\n",
            "[data] cmd=0xb2 sub=1 version=0x130 body=8\n",
            "[data] body (8 bytes): 0100000001000000\n",
            "[data] cmd=0xb2 sub=2 version=0x130 body=8\n",
            "[data] body (8 bytes): 0200000089000000\n",
            f"[data] GFP5 id=137 type=2 path={save_path} size=8\n",
            f"[data] GFP5 file complete id=137 bytes=8 path={save_path}\n",
            "[cmd] response complete cmd=0xb3\n",
            "[cmd] response complete cmd=0x94\n",
        ], expect_done=True)
        self.assertEqual(stages[-1].args, ('uploaded',))
        self.assertTrue(any('accepted the catalogue and started transferring save files' in m for m in logs))


if __name__ == '__main__':
    unittest.main()
