# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.1 (Discord #support, flexstore., macOS): one save of seven crashed the game after a car edit, and every send-back
carried it back to the PS5. A manual save can now be taken out of a download's send-back (engine/removedsaves.py) and
put back. These tests cover the record (never the Autosave, never a name with a path in it, never the last story save),
the send library without the save (checked with the real vendor/poc/dt_metadata against its template catalogue), that
the download itself is never changed, the state the page gets, and that the send-back sends from the filtered copy.
Nothing goes to the network or a PS5."""
import hashlib
import json
import os
import sqlite3
import shutil
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import removedsaves as R  # noqa: E402
from poc import dt_metadata  # noqa: E402
from test_overwrite_upload import make_gfp5  # noqa: E402

# the template catalogue's account, title and entry (vendor/poc/templates/single-save.db)
OWNER, TITLE, ENTRY = '138c0dbf', 'PPSA01289', 137
S1, S2, S3 = 'sdimg_SAVEDATASARC0001', 'sdimg_SAVEDATASARC0002', 'sdimg_SAVEDATASARC0003'
AUTO, PLAYER = 'sdimg_sce_sdmemory', 'sdimg_SAVEDATAPlayer'
FILES = [PLAYER, S1, S2, S3, AUTO]


def make_lib(root):
    """A transfer library as a download leaves it: the entry's images under Saves/<user>/<title>/ and both manifests."""
    lib = Path(root) / 'lib'
    folder = lib / 'Saves' / OWNER / TITLE
    folder.mkdir(parents=True)
    meta = lib / 'Transfer-Metadata'
    (meta / str(ENTRY)).mkdir(parents=True)
    shutil.copyfile(ROOT / 'vendor' / 'poc' / 'templates' / 'single-save.db', meta / 'metadata.db')
    (meta / 'user-registry.json').write_text(json.dumps({OWNER: {'0x1': '00'}}), 'utf-8')
    items = []
    for i, name in enumerate(FILES):
        data = bytes([i + 1]) * (4096 * (i + 1))
        (folder / name).write_bytes(data)
        path = '/user/home/%s/savedata_prospero/%s/%s' % (OWNER, TITLE, name)
        items.append({'path': path, 'file': name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                      'header': make_gfp5(ENTRY, path, len(data), 1795000000)})
    entry = {'files': items, 'final_header': make_gfp5(ENTRY, '', 0, 0, final=True)}
    (meta / 'manifest.json').write_text(json.dumps({str(ENTRY): entry}), 'utf-8')
    (meta / str(ENTRY) / 'manifest.json').write_text(json.dumps({'entry_id': ENTRY, 'files': items, str(ENTRY): entry}),
                                                      'utf-8')
    return lib


def tree_digest(folder):
    """Every file under folder with its bytes' SHA-256: what a step must leave as it was."""
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(folder).rglob('*')) if p.is_file()}


class Record(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.sess = self.root / 'sessions' / '20261213-100000'
        self.sess.mkdir(parents=True)
        self.story = [S1, S2, S3, AUTO]

    def code(self, fn, *a):
        with self.assertRaises(R.Refused) as cm:
            fn(*a)
        return cm.exception.code

    def test_remove_then_put_back(self):
        rec = R.remove(self.sess, S2, self.story, {'inner': 'SARC0002', 'title': 'Burning Bridges', 'savedAt': '2026-12-12'})
        self.assertEqual(rec['file'], S2)
        self.assertEqual(R.names(self.sess), {S2})
        kept = json.loads((self.sess / 'removed' / (S2 + '.json')).read_text('utf-8'))
        self.assertEqual((kept['title'], kept['inner']), ('Burning Bridges', 'SARC0002'))
        R.put_back(self.sess, S2)
        self.assertEqual(R.names(self.sess), set())
        self.assertFalse((self.sess / 'removed').exists())
        self.assertEqual(self.code(R.put_back, self.sess, S2), 'bad_slot')     # not removed (any more)

    def test_the_autosave_is_never_removed(self):
        self.assertEqual(self.code(R.remove, self.sess, AUTO, self.story), 'remove_autosave')
        self.assertFalse((self.sess / 'removed').exists())

    def test_profile_settings_and_paths_are_refused(self):
        for bad in (PLAYER, 'sdimg_SAVEDATASettingsProfileSettings', 'SARC0001', '../' + S1, S1 + '/../../x',
                    '..', '.', '', S1 + '.json', 'sdimg_SAVEDATASARC1', 'sdimg_SAVEDATASARC00011', '/etc/passwd',
                    'sdimg_SAVEDATASARC0001\\..\\x', None, 3, ['x']):
            self.assertEqual(self.code(R.remove, self.sess, bad, self.story + [bad] if isinstance(bad, str) else self.story),
                             'bad_slot', bad)
            self.assertEqual(self.code(R.put_back, self.sess, bad), 'bad_slot', bad)
        self.assertEqual([p.name for p in self.root.rglob('*') if p.is_file()], [])

    def test_only_a_save_of_the_download(self):
        self.assertEqual(self.code(R.remove, self.sess, 'sdimg_SAVEDATASARC0009', self.story), 'bad_slot')

    def test_never_the_last_story_save(self):
        R.remove(self.sess, S1, [S1, S2])
        self.assertEqual(self.code(R.remove, self.sess, S2, [S1, S2]), 'remove_last_save')
        self.assertEqual(R.names(self.sess), {S1})

    def test_a_link_in_place_of_the_folder_is_refused(self):
        outside = self.root / 'outside'
        outside.mkdir()
        os.symlink(outside, self.sess / 'removed')
        self.assertEqual(self.code(R.remove, self.sess, S2, self.story), 'removed_folder')
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(R.names(self.sess), set())

    def test_only_records_of_manual_saves_count(self):
        folder = self.sess / 'removed'
        folder.mkdir()
        for junk in ('evil.json', AUTO + '.json', PLAYER + '.json', 'notes.txt'):
            (folder / junk).write_text('{}', 'utf-8')
        (folder / (S3 + '.json')).write_text('not json', 'utf-8')      # unreadable: the save still stays out
        self.assertEqual(R.names(self.sess), {S3})


class SendLibrary(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.lib = make_lib(self.root)
        self.before = tree_digest(self.lib)

    def test_nothing_removed_sends_the_library_itself(self):
        self.assertEqual(R.send_library(self.lib, ENTRY, set(), self.root / 'send'), (self.lib, []))
        self.assertEqual(R.send_library(self.lib, ENTRY, {'sdimg_SAVEDATASARC0009'}, self.root / 'send'), (self.lib, []))
        self.assertFalse((self.root / 'send').exists())

    def test_the_send_set_leaves_the_save_out(self):
        dest, left = R.send_library(self.lib, ENTRY, {S2}, self.root / 'send')
        self.assertEqual((dest, left), (self.root / 'send', [S2]))
        self.assertEqual(tree_digest(self.lib), self.before)        # the download's library is only read
        sent = [it['file'] for it in json.loads((dest / 'Transfer-Metadata' / 'manifest.json').read_text())[str(ENTRY)]['files']]
        self.assertEqual(sent, [PLAYER, S1, S3, AUTO])
        self.assertFalse((dest / 'Saves' / OWNER / TITLE / S2).exists())
        # the real transfer code takes it: the entry validates, and the upload catalogue and manifest list the others only
        actual, entry = dt_metadata.load_manifest(dest, ENTRY)
        self.assertEqual([it['file'] for it in entry['files']], [PLAYER, S1, S3, AUTO])
        out = self.root / 'up' / 'generated-metadata.db'
        dt_metadata.create_filtered_metadata(out, self.lib / 'Transfer-Metadata' / 'metadata.db', OWNER, 'p', [ENTRY],
                                             dest, manifest_output=self.root / 'up' / 'm.json')
        up = json.loads((self.root / 'up' / 'm.json').read_text())
        self.assertEqual([it['file'] for e in up.values() for it in e['files']], [PLAYER, S1, S3, AUTO])
        total = sum((self.lib / 'Saves' / OWNER / TITLE / f).stat().st_size for f in (PLAYER, S1, S3, AUTO))
        with closing(sqlite3.connect(out)) as db:
            self.assertEqual(db.execute('SELECT size FROM users_savedata_tbl').fetchone()[0], total)
            self.assertEqual(db.execute('SELECT actual_size FROM dir_entry_info_tbl').fetchone()[0], total)
        self.assertEqual(tree_digest(self.lib), self.before)

    def test_made_fresh_each_time(self):
        R.send_library(self.lib, ENTRY, {S2}, self.root / 'send')
        dest, _ = R.send_library(self.lib, ENTRY, {S3}, self.root / 'send')
        self.assertTrue((dest / 'Saves' / OWNER / TITLE / S2).is_file())
        self.assertFalse((dest / 'Saves' / OWNER / TITLE / S3).exists())

    def test_never_without_a_story_save(self):
        with self.assertRaises(R.Refused) as cm:
            R.send_library(self.lib, ENTRY, {S1, S2, S3, AUTO}, self.root / 'send')
        self.assertEqual(cm.exception.code, 'remove_last_save')


class InTheApp(unittest.TestCase):
    """remove_save, put_back_save, the state, a download opened again, Undo all edits and the send-back."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.sess = Path(td.name) / 'sessions' / '20261213-100000'
        self.sess.mkdir(parents=True)
        self.lib = make_lib(self.sess)
        (self.sess / 'orig').mkdir()
        for f in FILES:                         # the original copies, as the download kept them
            shutil.copyfile(self.lib / 'Saves' / OWNER / TITLE / f, self.sess / 'orig' / f)
        self.slots = [{'file': f, 'inner': app.inner_name(f), 'subtitle': 'Mission %s' % f[-1], 'dir': str(self.sess / 'dec' / f),
                       'modified': False, 'changes': [], 'applied': None, 'items': [], 'savedAt': None}
                      for f in (S1, S2, AUTO)]
        self.skipped = [{'file': S3, 'subtitle': 'Broken', 'why': 'damaged', 'savedAt': None}]
        self.ctx = [patch.dict(app.STATE, {'session': str(self.sess), 'slots': self.slots, 'skipped': self.skipped,
                                           'localEdit': False, 'readyToUpload': False, 'user': {'id': OWNER, 'name': 'p'},
                                           'title': TITLE, 'entryId': ENTRY, 'selectionId': 'sel', 'removedSaves': [],
                                           'console': None, 'users': []}),
                    patch.dict(app.JOB, {'status': 'idle', 'log': [], 'crypto': {}})]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])

    def fail(self, fn, *a):
        with self.assertRaises(app.Fail) as cm:
            fn(*a)
        return cm.exception.code

    def test_remove_and_put_back(self):
        before = tree_digest(self.sess)
        app.remove_save(S2, 'sel')
        self.assertEqual([s['file'] for s in app.STATE['slots']], [S1, AUTO])
        self.assertTrue(app.STATE['readyToUpload'])
        self.assertIsNone(app.slot_by_file(S2))                     # nothing edits it while it is out
        pub = app.removed_public(app.STATE['removedSaves'])
        self.assertEqual(pub[0]['file'], S2)
        self.assertEqual(pub[0]['subtitle'], 'Mission 2')
        self.assertFalse(pub[0]['skipped'])
        self.assertNotIn('dir', json.dumps(pub))
        app.remove_save(S3, 'sel')                                  # a save that couldn't be read can be taken out too
        self.assertEqual(app.STATE['skipped'], [])
        self.assertEqual(R.names(self.sess), {S2, S3})
        app.put_back_save(S2, 'sel')
        app.put_back_save(S3, 'sel')
        self.assertEqual([s['file'] for s in app.STATE['slots']], [S1, S2, AUTO])
        self.assertEqual([s['file'] for s in app.STATE['skipped']], [S3])
        self.assertEqual(app.STATE['removedSaves'], [])
        self.assertEqual(tree_digest(self.sess), before)            # orig/, dec/, lib/: nothing of the download changed

    def test_refusals(self):
        self.assertEqual(self.fail(app.remove_save, AUTO, 'sel'), 'remove_autosave')
        self.assertEqual(self.fail(app.remove_save, '../' + S1, 'sel'), 'bad_slot')
        self.assertEqual(self.fail(app.remove_save, PLAYER, 'sel'), 'bad_slot')
        self.assertEqual(self.fail(app.remove_save, S1, 'old'), 'selection_changed')
        self.assertEqual(self.fail(app.put_back_save, S1, 'sel'), 'bad_slot')
        app.JOB['status'] = 'running'
        self.assertEqual(self.fail(app.remove_save, S1, 'sel'), 'busy')
        app.JOB['status'] = 'idle'
        app.STATE['localEdit'] = True
        self.assertEqual(self.fail(app.remove_save, S1, 'sel'), 'no_session')
        app.STATE['localEdit'] = False
        app.STATE['slots'] = [s for s in self.slots if s['file'] in (S1, AUTO)]
        app.STATE['skipped'] = []
        app.remove_save(S1, 'sel')                                  # the Autosave is left: fine
        app.STATE['slots'] = []
        app.STATE['skipped'] = [dict(self.skipped[0])]
        app.STATE['removedSaves'] = []
        self.assertEqual(self.fail(app.remove_save, S3, 'sel'), 'remove_last_save')

    def test_a_download_opened_again_keeps_it_out(self):
        R.remove(self.sess, S2, [S1, S2, AUTO])
        slots, skipped, removed = app.split_removed(self.sess, list(self.slots), list(self.skipped))
        self.assertEqual([s['file'] for s in slots], [S1, AUTO])
        self.assertEqual([s['file'] for s in skipped], [S3])
        self.assertEqual([r['file'] for r in removed], [S2])

    def test_undo_all_edits_forgets_the_edits_of_a_save_taken_out(self):
        self.slots[1]['modified'] = True
        mark = app.encrypt_pending_path(self.sess, S2)
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text('1')
        app.remove_save(S2, 'sel')
        calls = []
        with patch.object(app, 'backup_ready', return_value=True), \
                patch.object(app, 'run_tool', side_effect=lambda args, timeout=120: calls.append(args) or ''):
            app.job_restore(None)
        self.assertFalse(mark.exists())
        self.assertFalse(app.STATE['removedSaves'][0]['slot']['modified'])
        self.assertIn(S2, [a[4] for a in calls if a[:2] == ['poc.dt_local_saves', 'import']])

    def test_the_send_back_sends_without_it(self):
        app.remove_save(S2, 'sel')
        seen = {}

        def tool(args, timeout=120):
            if args[0] == 'poc.dt_metadata':
                seen['assets'] = Path(args[args.index('--assets') + 1])
                seen['source'] = Path(args[args.index('--source') + 1])
                raise app.Fail('tool_failed', 'stopped here by the test')
            raise AssertionError(args)
        with patch.object(app, 'run_tool', side_effect=tool), patch.object(app, 'need_room'), \
                patch.object(app, 'encrypt_for_send', return_value=0), patch.object(app, 'mark_send_ready'), \
                patch.object(app, 'key_service_state', return_value={'ready': True, 'why': None, 'seconds': None}):
            with self.assertRaises(app.Fail):
                app.job_upload()
        self.assertEqual(seen['assets'], self.sess / 'upload' / 'send-lib')
        self.assertEqual(seen['source'], self.lib / 'Transfer-Metadata' / 'metadata.db')
        sent = json.loads((seen['assets'] / 'Transfer-Metadata' / 'manifest.json').read_text())[str(ENTRY)]['files']
        self.assertNotIn(S2, [it['file'] for it in sent])
        app.put_back_save(S2, 'sel')
        with patch.object(app, 'run_tool', side_effect=tool), patch.object(app, 'need_room'), \
                patch.object(app, 'encrypt_for_send', return_value=0), patch.object(app, 'mark_send_ready'), \
                patch.object(app, 'key_service_state', return_value={'ready': True, 'why': None, 'seconds': None}):
            with self.assertRaises(app.Fail):
                app.job_upload()
        self.assertEqual(seen['assets'], self.lib)                  # put back: the whole download again


if __name__ == '__main__':
    unittest.main()
