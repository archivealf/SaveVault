# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (pendslot-157; pow4764 on Discord, PS5, most likely 1.56.0): "after downloading a fresh save, they picked Manual
save 4, but Save edits and the send both stayed on the Autosave. Discard only cleared the first dialog, and edits made
again still attached to the Autosave."

What a download with an Autosave and manual saves does, page and engine together (1.56.0 and main alike): the save picked
is the one Save edits saves (state.slots, /api/patch's slot). What made it look otherwise:
  * the bar of the save picked said the last Save edits job's outcome whatever save that job was for: Manual save 4's
    bar, with its edits not saved yet, said the Autosave's "Edits saved and ready to send";
  * Discard dropped the unsaved edits only. Edits saved to the Autosave before stayed, and went back with the send: the
    Edit step offered no way to undo them, the Send back step only Undo all edits (the manual save's edits too);
  * Discard left an offer of edits kept from before for that same save ("You have N unsaved changes", Keep them), and
    Keep them opened the save those edits were for without saying so: the next edits went to the Autosave;
  * the bar's question was kept across a new download (by file name, the same in the next download).
Now: state.job.slotFiles names a Save edits job's saves and the bar says a job for those only; the bar says "Saves to:"
the save; Discard drops the kept offer and asks whether to undo the edits saved earlier; the bar and the Send back step
undo one save's saved edits (/api/restore with its slot); the Send back step names the saves sent with edits; Keep them
says which save is open; a new download starts with no question. Synthetic saves only."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app                                                                          # noqa: E402
import nodescript                                                                   # noqa: E402
from test_platforms import money_jsav                                               # noqa: E402
from test_retry_decrypt import CONSOLE, make_download_session, request, write_decrypted_slot   # noqa: E402

AUTO, M4, M1 = 'sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0003', 'sdimg_SAVEDATASARC0000'
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
TITLES = {AUTO: '(Autosave) Mission A', M4: 'Mission Four', M1: 'Mission One'}


def download(data, name='20261210-120000'):
    """A download: the Autosave decrypted, Manual save 1 and Manual save 4 waiting to be decrypted (1.56.0)."""
    sess = make_download_session(data, name, [(44, '22222222', 'Pow', 'PPSA01547', [AUTO, M4, M1])], chosen_entry=44)
    for n, cash in ((AUTO, 500), (M4, 444), (M1, 111)):
        write_decrypted_slot(sess / 'dec' / n, n, money_jsav(cash=cash), subtitle=TITLES[n])
    slots = [app.read_slot(AUTO, sess / 'dec' / AUTO), app.waiting_slot(M1), app.waiting_slot(M4)]
    return sess, sorted(slots, key=lambda s: s['file'])


def cash_edit(slot, value):
    item = next(i for i in slot['items'] if i['kind'] == 'cash')
    return {'money': [{'inv': item['inv'], 'idx': item['idx'], 'kind': 'cash', 'value': item['value'], 'newValue': value}]}


class Engine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'SaveGarage'
        self.sess, slots = download(self.data)
        for n in (M4, M1):                                       # decrypted: opened on the page
            slots = [app.read_slot(n, self.sess / 'dec' / n) if s['file'] == n else s for s in slots]
        self.ps = [patch.object(app, 'DATA', self.data), patch.object(app, 'make_room'), patch.object(app, 'normalize_allocation'),
                   patch.object(app, 'need_room'), patch.object(app, 'stage'), patch.object(app, 'backup_ready', return_value=True),
                   patch.object(app, 'run_tool'), patch.object(app.G, 'key', 'k', create=True),
                   patch.dict(app.JOB, {'status': 'idle'}),
                   patch.dict(app.STATE, {'console': CONSOLE, 'paired': True, 'session': str(self.sess), 'slots': slots, 'skipped': [],
                                          'user': {'id': '22222222', 'name': 'Pow'}, 'entryId': 44, 'title': 'PPSA01547',
                                          'selectionId': 'sel1', 'readyToUpload': False, 'localEdit': False, 'platform': None,
                                          'xboxCloudSession': None})]
        for p in self.ps:
            p.start()

    def tearDown(self):
        for p in reversed(self.ps):
            p.stop()
        self.tmp.cleanup()

    def save(self, name, value):
        app.job_patch(name, app.patch_edits(cash_edit(app.slot_by_file(name), value)))

    def marked(self):
        return sorted(s['file'] for s in app.pending_encrypts(self.sess))

    def test_the_save_picked_is_the_one_saved_and_sent(self):
        self.save(M4, 7777)
        self.assertEqual(self.marked(), [M4])
        self.assertEqual([s['file'] for s in app.STATE['slots'] if s['modified']], [M4])
        self.assertFalse((self.sess / 'mod' / Path(app.slot_by_file(AUTO)['dir']).name).exists())

    def test_one_saves_saved_edits_undone_leave_the_others(self):
        self.save(AUTO, 9999)                                     # the Autosave, open first, saved by mistake
        self.save(M4, 7777)
        self.assertEqual(self.marked(), sorted([AUTO, M4]))
        app.job_restore(AUTO)                                     # Undo these edits (the bar) or Undo this save's edits (Send back)
        self.assertEqual(self.marked(), [M4])
        self.assertEqual([s['file'] for s in app.STATE['slots'] if s['modified']], [M4])
        for suffix in (*app.SAVED_EDITS, app.SAVED_EDIT_DATE, app.ENCRYPT_PENDING):
            self.assertFalse((self.sess / 'mod' / (AUTO + suffix)).exists(), suffix)
        self.assertTrue((self.sess / 'mod' / (M4 + app.ENCRYPT_PENDING)).is_file())

    def test_a_new_download_carries_no_earlier_marks(self):
        self.save(AUTO, 9999)
        sess2, slots2 = download(self.data, '20261210-130000')
        app.STATE.update(session=str(sess2), slots=slots2, selectionId='sel2')
        self.assertEqual(app.pending_encrypts(sess2), [])
        self.assertFalse(any(s['modified'] for s in app.STATE['slots']))

    def test_a_save_job_names_its_saves(self):
        """state.job.slotFiles: the saves a Save edits job (or one save's undo) is for, from the start; None otherwise."""
        go = threading.Event()
        with patch.object(app, 'job_patch', side_effect=lambda *a: go.wait(5)), \
                patch.object(app, 'job_patch_many', side_effect=lambda *a: go.wait(5)), \
                patch.object(app, 'job_restore', side_effect=lambda *a: go.wait(5)), \
                patch.object(app, 'job_pair', side_effect=lambda *a: go.wait(5)):
            for path, body, want in (('/api/patch', {'slot': M4, 'selectionId': 'sel1', **cash_edit(app.slot_by_file(M4), 1)}, [M4]),
                                     ('/api/patch-many', {'items': [{'slot': M4}, {'slot': AUTO}], 'selectionId': 'sel1'}, [M4, AUTO]),
                                     ('/api/restore', {'slot': AUTO, 'selectionId': 'sel1'}, [AUTO]),
                                     ('/api/restore', {'selectionId': 'sel1'}, None),
                                     ('/api/pair', {}, None)):
                go.clear()
                status, out = request('POST', path, body)
                self.assertEqual(status, 200, (path, out))
                self.assertEqual(app.public_state()['job']['slotFiles'], want, path)
                go.set()
                for _ in range(100):
                    if app.JOB['status'] != 'running':
                        break
                    time.sleep(0.02)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageHelpers(unittest.TestCase):
    def test_job_for_and_kept_toast(self):
        start = JS.index('  const saveToLine = s =>')
        src = JS[start:JS.index('\n', JS.index('  const jobFor = ', start))]
        script = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(process.argv[1], 'utf8');
const ctx = {S: {state: {localEdit: false}}, xboxUI: () => false, slotTag: () => '', esc: String, missionName: () => '',
  isAuto: s => s.file === 'sdimg_sce_sdmemory'};
vm.runInNewContext(src + ';Object.assign(globalThis, {jobFor, backOn, canUndoSaved})', ctx);
const auto = {file: 'sdimg_sce_sdmemory'}, m4 = {file: 'sdimg_SAVEDATASARC0003', inner: 'SARC0003'};
assert.equal(ctx.jobFor({kind: 'patch', slotFiles: ['sdimg_sce_sdmemory']}, m4), false);   // the Autosave's job: not in Manual save 4's bar
assert.equal(ctx.jobFor({kind: 'patch', slotFiles: ['sdimg_sce_sdmemory']}, auto), true);
assert.equal(ctx.jobFor({kind: 'patch', slotFiles: ['sdimg_SAVEDATASARC0003', 'sdimg_sce_sdmemory']}, m4), true);
assert.equal(ctx.jobFor({kind: 'patch'}, m4), true);                    // an engine before 1.57.0: as before
assert.equal(ctx.backOn(auto), 'Your changes are back on the Autosave, which is open now.');
assert.equal(ctx.backOn(m4), 'Your changes are back on Manual save 4, which is open now.');
assert.equal(ctx.canUndoSaved({...m4, modified: true}), true);
assert.equal(ctx.canUndoSaved(m4), false);
ctx.S.state.localEdit = true;
assert.equal(ctx.canUndoSaved({...m4, modified: true}), false);         // a file opened on its own: nothing to put back
"""
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
            f.write(src)
        try:
            r = nodescript.run(['node', '-e', script, f.name], capture_output=True, text=True, timeout=60)
        finally:
            os.unlink(f.name)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_strings_are_translated(self):
        keys = ['Saves to:', 'Undo them', 'Undo these edits', 'Undo this save’s edits', 'Sent back with your edits:',
                'The edits saved to this save are sent back with it. Undo them? Its original goes back, and it is sent unchanged.',
                'Your changes are back on the Autosave, which is open now.', 'Your changes are back on Manual save {0}, which is open now.',
                'Your changes are back on that save, which is open now.']
        langs = sorted(p.stem for p in (ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertGreaterEqual(len(langs), 12)
        for code in langs:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn('—', d[k], (code, k))
                self.assertEqual('{0}' in k, '{0}' in d[k], (code, k))
        for k in keys:
            self.assertNotIn('—', k)


def _playwright():
    try:
        import playwright.sync_api                                     # noqa: F401
        return pathlib.Path('/usr/bin/chromium').is_file()
    except ImportError:
        return False


@unittest.skipUnless(_playwright(), 'playwright and chromium are not installed')
class Page(unittest.TestCase):
    """The reported flow in a browser (headless Chromium) on the real engine's server and page."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'SaveGarage'
        self.sess, slots = download(self.data)
        self.patched = []
        sess = self.sess

        def decrypt_later(name, prefetch=False, retry=False):    # the save opened is decrypted a moment later
            with app.LOCK:
                for s in app.STATE['slots']:
                    if s['file'] == name and s.get('decrypt'):
                        s['decrypt'] = 'queued'

            def done():
                time.sleep(0.4)
                with app.LOCK:
                    root = Path(app.STATE['session'])
                    got = app.read_slot(name, root / 'dec' / name)
                    app.STATE['slots'] = [got if s['file'] == name else s for s in app.STATE['slots']]
            threading.Thread(target=done, daemon=True).start()

        def job_patch(slot_file, edits):
            self.patched.append(slot_file)
            return real_patch(slot_file, edits)
        real_patch = app.job_patch
        self.ps = [patch.object(app, 'DATA', self.data), patch.object(app, 'job_patch', job_patch),
                   patch.object(app, 'request_decrypt', decrypt_later), patch.object(app, 'job_send_prep', lambda target=None: app.stage('send_ready')),
                   patch.object(app, 'garlic_state', return_value={'signedIn': True, 'username': 'x', 'stored': True, 'devKey': False,
                                                                   'refused': None, 'signin': {'status': 'done'}}),
                   patch.object(app, 'make_room'), patch.object(app, 'normalize_allocation'), patch.object(app, 'need_room'),
                   patch.object(app, 'backup_ready', return_value=True), patch.object(app, 'run_tool'),
                   patch.object(app.G, 'key', 'k', create=True), patch.dict(app.JOB, {'status': 'idle'}),
                   patch.dict(app.STATE, {'console': CONSOLE, 'paired': True, 'session': str(sess), 'slots': slots, 'skipped': [],
                                          'user': {'id': '22222222', 'name': 'Pow'}, 'users': [], 'entryId': 44, 'title': 'PPSA01547',
                                          'selectionId': 'sel1', 'readyToUpload': False, 'localEdit': False, 'fileCount': 3,
                                          'platform': None, 'xboxCloudSession': None})]
        for p in self.ps:
            p.start()
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close()
        for p in reversed(self.ps):
            p.stop()
        self.tmp.cleanup()

    def marked(self):
        return sorted(s['file'] for s in app.pending_encrypts(Path(app.STATE['session'])))

    def test_manual_save_4_is_saved_and_sent(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
            try:
                self.flow(b.new_page(viewport={'width': 1300, 'height': 1000}))
            finally:
                b.close()

    def flow(self, pg):
        dialogs = []
        pg.on('dialog', lambda d: (dialogs.append(d.message), d.accept()))
        bar = lambda: pg.evaluate("() => document.querySelector('#pending').hidden ? '' : document.querySelector('#pending').innerText.replace(/\\s+/g, ' ')")

        def cash(v):
            pg.wait_for_selector('input[data-edit="money"]')
            inp = pg.locator('input[data-edit="money"]').nth(1)
            inp.fill(str(v)); inp.dispatch_event('input'); inp.dispatch_event('change')
            pg.wait_for_timeout(300)

        def pick(f):
            if pg.locator('details.change-save').count() and not pg.locator('details.change-save[open]').count():
                pg.click('details.change-save summary')
            pg.click('button.save[data-file="%s"]' % f)
            pg.wait_for_function('f => !document.querySelector(".dec-panel") && document.querySelector(`button.save[data-file="${f}"]`)?.getAttribute("aria-pressed") === "true"', arg=f, timeout=15000)
            pg.wait_for_timeout(300)

        def saved(n):
            pg.click('#pending [data-act="save"]')
            for _ in range(150):
                if len(self.patched) >= n and app.JOB['status'] != 'running':
                    break
                time.sleep(0.05)
            pg.wait_for_timeout(1500)                      # the next poll

        pg.goto('http://127.0.0.1:%d/' % self.srv.server_address[1])
        pg.wait_for_selector('button.save', timeout=30000)
        self.assertEqual(pg.get_attribute('button.save[aria-pressed="true"]', 'data-file'), AUTO)   # the Autosave opens first
        pg.click('text=Money')
        # the Autosave edited, saved by mistake, edited again and discarded
        cash(9999)
        self.assertIn('Saves to: Autosave', bar())
        saved(1)
        self.assertEqual(self.patched, [AUTO])
        cash(8888)
        pg.click('#pending [data-act="discard"]')
        pg.wait_for_timeout(300)
        self.assertIn('The edits saved to this save are sent back with it. Undo them?', bar())   # Discard asks about the saved ones
        pg.click('#pending [data-act="sv3-ask-no"]')                                                # kept, for now
        # Manual save 4 picked, edited: its bar names it, and not the Autosave's job
        pick(M4)
        cash(7777)
        self.assertIn('Saves to: Manual save 4', bar())
        self.assertNotIn('Edits saved and ready to send', bar())
        saved(2)
        self.assertEqual(self.patched, [AUTO, M4])
        self.assertEqual(self.marked(), sorted([AUTO, M4]))
        # Send back: both named by slot; the Autosave's edits undone there, Manual save 4's stay
        pg.click('#pending [data-act="go"][data-view="send"]')
        pg.wait_for_selector('.send-slots')
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.send-slots [data-act=undo-save]')].map(b => b.dataset.file)"), [AUTO, M4])
        pg.wait_for_selector('.send-slots [data-act="undo-save"][data-file="%s"]:not([disabled])' % AUTO, timeout=15000)
        pg.click('.send-slots [data-act="undo-save"][data-file="%s"]' % AUTO)
        for _ in range(100):
            if self.marked() == [M4] and app.JOB['status'] != 'running':
                break
            time.sleep(0.05)
        self.assertEqual(self.marked(), [M4])
        self.assertTrue(dialogs and dialogs[-1].startswith('The edits saved to this save are sent back with it.'), dialogs)
        pg.wait_for_function("() => [...document.querySelectorAll('.send-slots [data-act=undo-save]')].map(b => b.dataset.file).join() === %s" % json.dumps(M4), timeout=15000)
        self.assertEqual([s['file'] for s in app.STATE['slots'] if s['modified']], [M4])
        # back on the Edit step: Manual save 4's saved edits can be undone from its bar too, and the question isn't
        # carried into a new download (the same slots' files)
        pg.click('[data-act="go"][data-view="edit"]') if pg.locator('[data-act="go"][data-view="edit"]').count() else pg.goto(pg.url)
        pg.wait_for_selector('#pending [data-act="undo-saved"]', timeout=15000)
        pg.click('#pending [data-act="undo-saved"]')
        self.assertIn('Undo them?', bar())
        sess2, slots2 = download(self.data, '20261210-130000')
        with app.LOCK:
            app.STATE.update(session=str(sess2), slots=slots2, selectionId='sel2', readyToUpload=False)
        pg.wait_for_timeout(2500)
        self.assertNotIn('Undo them?', bar())
        self.assertEqual(pg.get_attribute('button.save[aria-pressed="true"]', 'data-file'), AUTO)
        self.assertEqual(app.pending_encrypts(sess2), [])


if __name__ == '__main__':
    unittest.main()
