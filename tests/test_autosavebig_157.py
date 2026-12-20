# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (autosavebig-157; rkebk23 on Discord, Windows 1.56.0, PS5): save_autosave_too_big "2382144 bytes, at most
2080000 (save 2 of 2: sdimg_sce_sdmemory)". The log said "The Autosave would get too big, so its edits were not saved;
the other saves go on", then the job went to ready_to_upload and ended FAIL: Save edits to all saves had saved the manual
save, and still read as a failure with no way on in its card.

1.56.0 and main before this branch did the same (job_patch_many raised the Autosave's refusal after the others were
saved). Now:
  * with another save saved, the job ends done (ready to send), the Autosave in state.job.skipped with its size and
    limit, the saves saved in state.job.saved; nothing is written for the Autosave, and it is sent as it was;
  * the job's log (Show details) says which saves were saved, which wasn't and why;
  * the bar's card: "Saved, except the Autosave", Send without the Autosave (the default), Undo some Autosave edits, and
    the tip to edit a manual save instead;
  * the Autosave alone: still an error, its card with the size and the same ways out (error.size, error.limit).
Synthetic saves only."""
import json
import os
import pathlib
import shutil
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
import savedit                                                                      # noqa: E402

AUTO, MANUAL = 'sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0003'
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LOG = [{'what': 'items', 'label': 'Items added'}]
REPORTED = 2382144                                   # the size in rkebk23's report


def run_job(fn, slots=None):
    app.start_job('patch', fn, slots=slots)
    deadline = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < deadline:
        time.sleep(0.01)
    return json.loads(json.dumps(app.JOB))


class Engine(unittest.TestCase):
    """The report's job: the manual save first, the Autosave second, the Autosave's edits too big."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sess = sess = Path(self.tmp.name) / 'sess'
        self.slots = []
        for name in (AUTO, MANUAL):
            inner = app.inner_name(name)
            folder = sess / 'dec' / name
            folder.mkdir(parents=True)
            (folder / inner).write_bytes(b'JSAV')
            self.slots.append({'file': name, 'inner': inner, 'dir': str(folder), 'modified': False, 'changes': [], 'applied': None})

        def apply(data, edits):                      # the Autosave's edits make it the reported size, the manual save's fit
            return (b'J' * REPORTED if edits.get('big') else b'J' * 1000), LOG
        self.ps = [patch.dict(app.STATE, {'session': str(sess), 'slots': self.slots, 'localEdit': False, 'readyToUpload': False}),
                   patch.dict(app.JOB), patch.object(app, 'kill_proc'), patch.object(app, 'need_room'),
                   patch.object(app.savedit, 'apply', side_effect=apply), patch.object(app, 'encrypt_and_import')]
        for p in self.ps:
            p.start()

    def tearDown(self):
        for p in reversed(self.ps):
            p.stop()
        self.tmp.cleanup()

    def modified(self):
        return {s['file']: s['modified'] for s in self.slots}

    def test_the_manual_save_is_saved_and_the_job_ends_done(self):
        job = run_job(lambda: app.job_patch_many([(MANUAL, {'items': {}}), (AUTO, {'items': {}, 'big': True})]), [MANUAL, AUTO])
        self.assertEqual((job['status'], job['error'], job['stage']), ('done', None, 'ready_to_upload'))
        self.assertEqual(job['saved'], [MANUAL])
        sk, = job['skipped']
        self.assertEqual((sk['file'], sk['code'], sk['size'], sk['limit']), (AUTO, 'save_autosave_too_big', REPORTED, savedit.AUTOSAVE_MAX))
        self.assertEqual(sk['detail'], '%d bytes, at most %d (save 2 of 2: %s)' % (REPORTED, savedit.AUTOSAVE_MAX, AUTO))
        self.assertEqual(self.modified(), {AUTO: False, MANUAL: True})
        self.assertTrue(app.STATE['readyToUpload'])
        # nothing written for the Autosave: no edited folder, no edits kept, nothing waiting to be encrypted or sent
        self.assertEqual(sorted(s['file'] for s in app.pending_encrypts(self.sess)), [MANUAL])
        self.assertFalse((self.sess / 'mod' / AUTO).exists())
        for suffix in (*app.SAVED_EDITS, app.ENCRYPT_PENDING):
            self.assertFalse((self.sess / 'mod' / (AUTO + suffix)).exists(), suffix)
        # Show details: which saves were saved, which wasn't and why
        lines = [x['m'] for x in job['log']]
        self.assertIn('Saved: %s' % MANUAL, lines)
        self.assertTrue(any(m.startswith('Not saved: %s, save_autosave_too_big (%d bytes, at most %d' % (AUTO, REPORTED, savedit.AUTOSAVE_MAX))
                            and 'sent without them' in m for m in lines), lines)
        self.assertFalse(any(m.startswith('FAIL') for m in lines), lines)

    def test_either_order(self):
        job = run_job(lambda: app.job_patch_many([(AUTO, {'items': {}, 'big': True}), (MANUAL, {'items': {}})]))
        self.assertEqual((job['status'], [x['file'] for x in job['skipped']], job['saved']), ('done', [AUTO], [MANUAL]))
        self.assertEqual(self.modified(), {AUTO: False, MANUAL: True})

    def test_the_next_job_starts_without_it(self):
        run_job(lambda: app.job_patch_many([(MANUAL, {'items': {}}), (AUTO, {'items': {}, 'big': True})]))
        job = run_job(lambda: app.job_patch(MANUAL, {'items': {}}))
        self.assertEqual((job['status'], job['skipped'], job['saved']), ('done', None, None))

    def test_a_fitting_autosave_is_saved_as_before(self):
        job = run_job(lambda: app.job_patch_many([(MANUAL, {'items': {}}), (AUTO, {'items': {}})]))
        self.assertEqual((job['status'], job['skipped']), ('done', None))
        self.assertEqual(self.modified(), {AUTO: True, MANUAL: True})

    def test_the_autosave_alone_is_still_an_error_with_its_size(self):
        for fn in (lambda: app.job_patch(AUTO, {'items': {}, 'big': True}),
                   lambda: app.job_patch_many([(AUTO, {'items': {}, 'big': True})])):
            job = run_job(fn)
            self.assertEqual((job['status'], job['error']['code'], job['error']['slot']), ('error', 'save_autosave_too_big', AUTO))
            self.assertEqual((job['error']['size'], job['error']['limit']), (REPORTED, savedit.AUTOSAVE_MAX))
            self.assertEqual(self.modified(), {AUTO: False, MANUAL: False})

    def test_nothing_else_saved_is_still_an_error(self):
        """The manual save's edits change nothing: nothing was saved, so the Autosave's refusal is the job's end."""
        def apply(data, edits):
            if edits.get('big'):
                return b'J' * REPORTED, LOG
            return data, []
        with patch.object(app.savedit, 'apply', side_effect=apply):
            job = run_job(lambda: app.job_patch_many([(MANUAL, {'items': {}}), (AUTO, {'items': {}, 'big': True})]))
        self.assertEqual((job['status'], job['error']['code'], job['skipped']), ('error', 'save_autosave_too_big', None))
        self.assertEqual(job['slotCount'], 2)

    def test_another_refusal_still_stops_the_job(self):
        def apply(data, edits):
            if edits.get('big'):
                return b'J' * REPORTED, LOG
            raise app.money.SaveError('bad_value')
        with patch.object(app.savedit, 'apply', side_effect=apply):
            job = run_job(lambda: app.job_patch_many([(AUTO, {'items': {}, 'big': True}), (MANUAL, {'items': {}})]))
        self.assertEqual((job['status'], job['error']['code']), ('error', 'save_bad_value'))
        self.assertEqual(self.modified(), {AUTO: False, MANUAL: False})


CARD = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(process.argv[1], 'utf8');
const AUTO = 'sdimg_sce_sdmemory', M4 = 'sdimg_SAVEDATASARC0003';
const slots = [{file: AUTO, inner: 'memory.dat'}, {file: M4, inner: 'SARC0003', modified: true}];
let dirty = [AUTO];
const ctx = {S: {state: {slots}}, AUTOSAVE: AUTO, tooBig: c => c === 'save_autosave_too_big' || c === 'autosave_too_big',
  nf: new Intl.NumberFormat('en-US'), esc: String, ic: n => `<i:${n}>`, xboxUI: () => false,
  slotOf: f => slots.find(x => x.file === f), dirtySlots: () => slots.filter(x => dirty.includes(x.file)),
  label: s => s.file === AUTO ? 'Autosave' : 'Manual save 4', pbCtx: (k, e) => ({kind: k}), oeErrHtml: () => '', oeFixButton: () => '',
  problemCard: (err, opts) => JSON.stringify({err, opts})};
vm.runInNewContext(src + ';Object.assign(globalThis, {patchError, autoSkipCard, autoBigText, autoSkipped})', ctx);
const job = {kind: 'patch', status: 'done', slotFiles: [M4, AUTO], saved: [M4],
  skipped: [{file: AUTO, code: 'save_autosave_too_big', detail: '2382144 bytes, at most 2080000 (save 2 of 2: sdimg_sce_sdmemory)', size: 2382144, limit: 2080000}],
  log: [{m: 'Saved: ' + M4}]};
const out = [];
for (const s of slots) {
  const card = JSON.parse(ctx.autoSkipCard(job, s));
  assert.equal(card.opts.title, 'Saved, except the Autosave');
  assert.equal(card.err.tone, 'warn');                       // a warning, not a failure
  assert.equal(card.opts.whyHtml, '<span>Your edits to the Autosave weren’t saved: they would make it too big for the PS5 (2,382,144 of at most 2,080,000 bytes). Your other saves are saved and ready to send.</span>');
  assert.deepEqual(card.opts.steps, ['Make a manual save in the game and edit that instead: manual saves have more room.']);
  const fix = card.opts.fixHtml;
  assert.ok(fix.indexOf('class="btn small primary" data-act="go" data-view="send">') >= 0, fix);   // the default
  assert.ok(fix.indexOf('Send without the Autosave') < fix.indexOf('Undo some Autosave edits'), fix);
  assert.ok(fix.includes('data-act="auto-undo-some"'), fix);
  assert.match(card.err.raw, /^Saved: Manual save 4 \(sdimg_SAVEDATASARC0003\)\nNot saved: Autosave \(sdimg_sce_sdmemory\), save_autosave_too_big: 2382144 bytes, at most 2080000 \(save 2 of 2: sdimg_sce_sdmemory\)\. Its edits stay unsaved in Save Garage; it is sent back without them\.\n/);
  out.push(card.opts.title);
}
dirty = [];                                                  // the Autosave's edits dropped or discarded: the card goes
assert.equal(ctx.autoSkipCard(job, slots[1]), '');
dirty = [AUTO];
assert.equal(ctx.autoSkipCard({...job, skipped: null}, slots[1]), '');
assert.equal(ctx.autoSkipCard({...job, skipped: [{...job.skipped[0], size: undefined}]}, slots[1]).includes('too big for the PS5. Your other saves'), true);
// the Autosave alone: still an error, with its size, Undo some Autosave edits and the tip
const err = JSON.parse(ctx.patchError({code: 'save_autosave_too_big', slot: AUTO, size: 2382144, limit: 2080000, detail: '...'}, slots[0], false));
assert.equal(err.opts.title, 'The Autosave would get too big');
assert.equal(err.opts.whyHtml, '<span>Your edits to the Autosave weren’t saved: they would make it too big for the PS5 (2,382,144 of at most 2,080,000 bytes).</span>');
assert.ok(err.opts.fixHtml.includes('class="btn small primary" data-act="auto-undo-some"'), err.opts.fixHtml);
assert.deepEqual(err.opts.steps, ['Make a manual save in the game and edit that instead: manual saves have more room.', 'Or pick fewer items or cars.']);
// a manual save open, the Autosave's refusal from a job that saved nothing else: the card it had
const many = JSON.parse(ctx.patchError({code: 'save_autosave_too_big', slot: AUTO}, slots[1], true));
assert.equal(many.opts.title, 'The Autosave would get too big');
assert.ok(many.opts.whyHtml.includes('Your edits fit this manual save'));
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    def test_the_card(self):
        src = JS[JS.index('  function patchError('):JS.index('  // Save edits refused before any job ran')]
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
            f.write(src)
        try:
            r = nodescript.run(['node', '-e', CARD, f.name], capture_output=True, text=True, timeout=60)
        finally:
            os.unlink(f.name)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), ['Saved, except the Autosave'] * 2)

    def test_wired_into_the_bar(self):
        bar = JS[JS.index('  function renderPendingBar() {'):JS.index('  // the bar leaves when everything')]
        self.assertIn("job.status === 'done' ? autoSkipCard(job, s) : ''", bar)
        self.assertIn(": skip ? `<div class=\"job-line pb-line sv3-msg\"", bar)
        self.assertIn("(job.status === 'error' && tooBig(job.error?.code) || skip) ? (s.file === AUTOSAVE ? autosaveNote(s.file) : '')", bar)
        self.assertIn("if (a === 'auto-undo-some') {", JS)
        self.assertIn("if (!autoSkipped(job)) passed('Edits saved', 'Ready to send back to your PS5');", JS)

    def test_translated(self):
        keys = ['Saved, except the Autosave', 'Send without the Autosave', 'Undo some Autosave edits',
                'Make a manual save in the game and edit that instead: manual saves have more room.',
                'Your edits to the Autosave weren’t saved: they would make it too big for the PS5 ({0} of at most {1} bytes). Your other saves are saved and ready to send.',
                'Your edits to the Autosave weren’t saved: they would make it too big for the PS5 ({0} of at most {1} bytes).',
                'Your edits to the Autosave weren’t saved: they would make it too big for the PS5. Your other saves are saved and ready to send.',
                'Your edits to the Autosave weren’t saved: they would make it too big for the PS5.',
                'Your other saves are saved and ready to send.']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        self.assertIn('tr', [f.stem for f in files])
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('—', d[k] + k, (f.stem, k))
                for ph in ('{0}', '{1}'):
                    self.assertEqual(ph in k, ph in d[k], (f.stem, k))


def _playwright():
    try:
        import playwright.sync_api                                     # noqa: F401
        return pathlib.Path('/usr/bin/chromium').is_file()
    except ImportError:
        return False


@unittest.skipUnless(_playwright(), 'playwright and chromium are not installed')
class Page(unittest.TestCase):
    """The reported flow in a browser (headless Chromium) on the real engine's server and page: the Autosave and Manual
    save 4 edited, Save edits to all saves, the Autosave too big (its limit lowered for the test)."""
    def setUp(self):
        from test_pendslot_157 import download, CONSOLE
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'SaveGarage'
        sess, slots = download(self.data)
        slots = [app.read_slot(MANUAL, sess / 'dec' / MANUAL) if s['file'] == MANUAL else s for s in slots]
        self.sess = sess
        self.ps = [patch.object(app, 'DATA', self.data), patch.object(app.savedit, 'AUTOSAVE_MAX', 100),
                   patch.object(app, 'job_send_prep', lambda target=None: app.stage('send_ready')),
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

    def test_saved_except_the_autosave(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
            try:
                self.flow(b.new_page(viewport={'width': 1300, 'height': 1000}))
            finally:
                b.close()

    def flow(self, pg):
        pg.on('dialog', lambda d: d.accept())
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

        def wait_job():
            for _ in range(200):
                if app.JOB['status'] not in ('running', 'idle'):
                    break
                time.sleep(0.05)
            pg.wait_for_timeout(1500)                      # the next poll

        pg.goto('http://127.0.0.1:%d/' % self.srv.server_address[1])
        pg.wait_for_selector('button.save', timeout=30000)
        pg.click('text=Money')
        cash(9999)                                         # the Autosave
        # the Autosave alone: an error, with its size and Undo some Autosave edits
        pg.click('#pending [data-act="save"]')
        wait_job()
        self.assertEqual((app.JOB['status'], app.JOB['error']['code']), ('error', 'save_autosave_too_big'))
        self.assertIn('Your edits to the Autosave weren’t saved: they would make it too big for the PS5 (', bar())
        self.assertIn('of at most 100 bytes)', bar())
        self.assertTrue(pg.locator('#pending [data-act="auto-undo-some"]').count())
        # Manual save 4 edited too, then Save edits to all saves
        pick(MANUAL)
        cash(7777)
        pg.click('#pending [data-act="save-all"]')
        wait_job()
        self.assertEqual(app.JOB['status'], 'done')
        self.assertEqual([x['file'] for x in app.JOB['skipped']], [AUTO])
        self.assertEqual([s['file'] for s in app.STATE['slots'] if s['modified']], [MANUAL])
        self.assertEqual(sorted(s['file'] for s in app.pending_encrypts(self.sess)), [MANUAL])
        text = bar()
        self.assertIn('Saved, except the Autosave', text)
        self.assertIn('Your other saves are saved and ready to send.', text)
        self.assertIn('Make a manual save in the game and edit that instead: manual saves have more room.', text)
        self.assertNotIn('Problem:', pg.inner_html('#pending'))
        pg.click('#pending .pb-details summary')
        details = pg.inner_text('#pending .pb-details pre')
        self.assertIn('Saved: Manual save 4 (%s)' % MANUAL, details)
        self.assertIn('Not saved: Autosave (%s), save_autosave_too_big' % AUTO, details)
        # Undo some Autosave edits: the Autosave open, its list of changes shown, its edits still there
        pg.click('#pending [data-act="auto-undo-some"]')
        pg.wait_for_function('a => document.querySelector(`button.save[data-file="${a}"]`)?.getAttribute("aria-pressed") === "true"', arg=AUTO, timeout=15000)
        self.assertTrue(pg.locator('#pending ul.review').count())
        self.assertIn('Saved, except the Autosave', bar())
        # Send without the Autosave: Send back, Manual save 4 the only save sent with edits
        pg.click('#pending [data-act="go"][data-view="send"]:has-text("Send without the Autosave")')
        pg.wait_for_selector('.send-slots')
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.send-slots [data-act=undo-save]')].map(b => b.dataset.file)"), [MANUAL])


if __name__ == '__main__':
    unittest.main()
