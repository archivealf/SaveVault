# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.51.0, a player on 1.50.0: "why it say this, I'm legit not editing my autosave". The save bar showed
save_autosave_too_big under "The End of the Road", the mission title of both the Autosave and a manual save, so nothing
said which save was open, and a patch job's error stayed in the bar when another save was picked.

Only the Autosave has the size limit (savedit.AUTOSAVE_MAX); a manual save with the same edit is saved. Now:
  * the refusal names its save (the job's error.slot), and "Save edits to all saves" saves the other saves when the
    Autosave's part doesn't fit, then ends with the Autosave's refusal (slotCount kept, so the page says it was the copy);
  * the save bar, the save picker and Copy to other saves show which slot each save is: an Autosave badge, or
    "Manual save N";
  * with a manual save open, the error says this save's edits fit and the Autosave's don't, and offers to save the
    others without the Autosave or to leave the Autosave out; with the Autosave open, it offers to copy the edits to a
    manual save."""
import json
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import savedit  # noqa: E402

AUTO, MANUAL = 'sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0003'
BACKUP = Path('/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original')
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LOG = [{'what': 'items', 'label': 'Items added'}]


def run_job(fn):
    app.start_job('patch', fn)
    deadline = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < deadline:
        time.sleep(0.01)
    return app.JOB


class Engine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        sess = Path(self.tmp.name) / 'sess'
        self.slots = []
        for name in (AUTO, MANUAL):
            inner = app.inner_name(name)
            folder = sess / 'dec' / name
            folder.mkdir(parents=True)
            (folder / inner).write_bytes(b'JSAV')
            self.slots.append({'file': name, 'inner': inner, 'dir': str(folder), 'modified': False, 'changes': [], 'applied': None})
        self.state = {'session': str(sess), 'slots': self.slots, 'localEdit': False, 'readyToUpload': False}
        self.big = b'J' * (savedit.AUTOSAVE_MAX + 1)

    def tearDown(self):
        self.tmp.cleanup()

    def patched(self):
        return [patch.dict(app.STATE, self.state), patch.dict(app.JOB), patch.object(app, 'kill_proc'),
                patch.object(app.savedit, 'apply', return_value=(self.big, LOG)), patch.object(app, 'encrypt_and_import')]

    def run_with(self, fn):
        ctx = self.patched()
        for c in ctx:
            c.__enter__()
        try:
            job = run_job(fn)
            return dict(job), {s['file']: s['modified'] for s in self.slots}
        finally:
            for c in reversed(ctx):
                c.__exit__(None, None, None)

    def test_a_manual_save_has_no_limit(self):
        job, modified = self.run_with(lambda: app.job_patch(MANUAL, {'items': {}}))
        self.assertEqual(job['status'], 'done')
        self.assertTrue(modified[MANUAL])

    def test_the_autosave_refusal_names_the_autosave(self):
        job, modified = self.run_with(lambda: app.job_patch(AUTO, {'items': {}}))
        self.assertEqual((job['error']['code'], job['error']['slot']), ('save_autosave_too_big', AUTO))
        self.assertFalse(modified[AUTO])

    def test_all_saves_saves_the_manual_save_and_names_the_autosave(self):
        # the Autosave first, as the page lists it: the manual save after it is still saved. 1.57.0 (autosavebig-157):
        # the job ends done, the Autosave named in job.skipped (test_autosavebig_157 has the rest)
        job, modified = self.run_with(lambda: app.job_patch_many([(AUTO, {'items': {}}), (MANUAL, {'items': {}})]))
        self.assertEqual((job['status'], job['error'], job['stage']), ('done', None, 'ready_to_upload'))
        self.assertEqual([(x['file'], x['code']) for x in job['skipped']], [(AUTO, 'save_autosave_too_big')])
        self.assertIn('(save 1 of 2: %s)' % AUTO, job['skipped'][0]['detail'])
        self.assertEqual(modified, {AUTO: False, MANUAL: True})

    def test_the_autosave_alone_in_all_saves_still_fails(self):
        job, modified = self.run_with(lambda: app.job_patch_many([(AUTO, {'items': {}})]))
        self.assertEqual((job['status'], job['error']['code'], job['error']['slot']), ('error', 'save_autosave_too_big', AUTO))
        self.assertEqual(modified, {AUTO: False, MANUAL: False})

    def test_another_refusal_still_stops_the_job(self):
        def apply(data, edits):
            raise app.money.SaveError('bad_value')
        ctx = self.patched()
        ctx[3] = patch.object(app.savedit, 'apply', side_effect=apply)
        for c in ctx:
            c.__enter__()
        try:
            job = run_job(lambda: app.job_patch_many([(AUTO, {}), (MANUAL, {})]))
            self.assertEqual((job['error']['code'], job['error']['slot']), ('save_bad_value', AUTO))
            self.assertFalse(self.slots[1]['modified'])
        finally:
            for c in reversed(ctx):
                c.__exit__(None, None, None)


@unittest.skipUnless((BACKUP / AUTO / 'memory.dat').is_file(), 'the owner\'s 24 Nov 2026 backup is not on this machine')
class RealSaves(unittest.TestCase):
    """The report on real saves: a large Wardrobe add (every garment and appearance item for both) fits the manual save
    Dirty Work and is too big for the Autosave, "(Autosave) The End of the Road"."""
    def test_the_limit_is_the_autosaves_only(self):
        import items
        import itemcatalog
        choice = items.clothing_choice(None)
        choice['add'] += [{'owner': w, 'item': e['id']} for w, _, _ in items.CHARACTERS for e in itemcatalog.ITEMS
                          if items.WHO_CODE[w] in e['c'] and e['l'] != 4 and not e.get('g')]
        with tempfile.TemporaryDirectory() as folder:
            sess = Path(folder)
            slots = []
            for name in (AUTO, MANUAL):
                import shutil
                shutil.copytree(BACKUP / name, sess / 'dec' / name)
                slots.append(app.read_slot(name, sess / 'dec' / name))
            self.assertEqual([s['sizeLimit'] for s in slots], [savedit.AUTOSAVE_MAX, None])
            with patch.dict(app.STATE, {'session': str(sess), 'slots': slots, 'localEdit': False}), patch.dict(app.JOB), \
                    patch.object(app, 'encrypt_and_import'), patch.object(app, 'stage'):
                app.job_patch_many([(AUTO, {'items': choice}), (MANUAL, {'items': choice})])   # done: the Autosave skipped (1.57.0)
                self.assertEqual([(x['file'], x['code']) for x in app.JOB['skipped']], [(AUTO, 'save_autosave_too_big')])
                self.assertGreater(app.JOB['skipped'][0]['size'], savedit.AUTOSAVE_MAX)
                self.assertEqual([s['modified'] for s in slots], [False, True])
                slots[1]['modified'] = False
                app.job_patch(MANUAL, {'items': choice})            # Save edits to this save, on the manual save alone
                self.assertTrue(slots[1]['modified'])


class Page(unittest.TestCase):
    def node(self, expr):
        import subprocess
        start = JS.index('  // which slot a save is, numbered')
        code = JS[start:JS.index('\n', JS.index('const slotTag = s =>', start))] + '\nconsole.log(JSON.stringify(' + expr + '));'
        out = nodescript.run(['node', '-e', code], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_slot_labels(self):
        self.assertEqual(self.node("[label({file: 'sdimg_sce_sdmemory'}), label({file: 'sdimg_SAVEDATASARC0003', inner: 'SARC0003'}),"
                                   " label({file: 'sdimg_SAVEDATASARC0000'}), label({file: 'x', inner: 'SARC0015', xboxContainer: true}),"
                                   " label({file: 'x', inner: 'SARC0002', xboxContainer: true}), label({file: 'odd'})]"),
                         ['Autosave', 'Manual save 4', 'Manual save 1', 'Autosave', 'Manual save 3', 'Manual save'])
        self.assertIn('slot-tag is-auto', self.node("slotTag({file: 'sdimg_sce_sdmemory'})"))

    def test_badges_in_the_bar_the_picker_and_the_copy_panel(self):
        bar = JS[JS.index('  function renderPending() {'):JS.index('  // the bar leaves when everything')]
        self.assertEqual(bar.count('${slotLine(s)}<small>'), 4)
        # 1.57.0 (pendslot-157): unsaved edits of a download's save say the save they go to, badge and all
        self.assertEqual(bar.count('${st.localEdit ? slotLine(s) : saveToLine(s)}<small>'), 1)
        self.assertNotIn('<small><span data-no-i18n>${esc(missionName(s))}', bar)
        view = JS[JS.index('  function viewEdit() {'):JS.index('reused">')]
        self.assertIn('<span class="k">${pickTag(x)}${slotIdTag(x)}</span>', view)      # 1.60.0: with its file id (SARC0003); 1.61.0 pickTag
        panel = JS[JS.index('function copyPanel(st, s)'):JS.index('// the copied edits join')]
        self.assertIn('${slotTag(x)}', panel)
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        self.assertIn('.slot-tag.is-auto {', css)
        self.assertIn('.pending .slot-line {', css)

    def test_the_error_names_its_save(self):
        fn = JS[JS.index('  function patchError('):JS.index('  function renderPending() {')]
        self.assertIn("(err.slot || AUTOSAVE) === AUTOSAVE && s.file !== AUTOSAVE", fn)
        self.assertIn('Your edits fit this manual save, but the copy to the Autosave doesn’t fit.', fn)
        self.assertIn('data-act="save-all-but-auto"', fn)
        self.assertIn('data-act="drop-auto"', fn)
        self.assertIn("patchError(job.error, s, job.slotCount > 1", JS)
        self.assertIn("save_autosave_too_big: 'The Autosave (memory.dat) would get too big", JS)
        self.assertIn("a === 'save-all-but-auto'", JS)
        self.assertIn("if (a === 'drop-auto')", JS)
        # with the Autosave open, its note offers the copy to a manual save; with a manual save open it doesn't show
        self.assertIn("(job.status === 'error' && tooBig(job.error?.code) || skip) ? (s.file === AUTOSAVE ? autosaveNote(s.file) : '')", JS)

    def test_translated_without_em_dashes(self):
        texts = ['The Autosave (memory.dat) would get too big to send back: at most {0} bytes fit. Make these edits on a manual save instead, or add fewer items.',
                 'Your edits fit this manual save, but the copy to the Autosave doesn’t fit. The Autosave (memory.dat) can hold at most {0} bytes.',
                 'This is about the Autosave (memory.dat), not this manual save: the Autosave’s edits would make it too big to send back. Your edits fit this manual save.',
                 'Save edits to all saves but the Autosave', 'Leave the Autosave out', 'Autosave', 'Manual save {0}']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for t in texts:
                self.assertTrue(d.get(t), (f.name, t))
                self.assertNotIn('—', d[t] + t, (f.name, t))
                self.assertEqual(re.findall(r'\{\d\}', t), re.findall(r'\{\d\}', d[t]), (f.name, t))


if __name__ == '__main__':
    unittest.main()
