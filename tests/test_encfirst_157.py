# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch encfirst-157): the save is ready to send before the Send back step says to delete the PS5 save.

10 Dec 2026, about ten PS5 players on 1.56.0 deleted the GTA VI save on their PS5 at the Send back step, then the
send-back failed at its first stage, the encrypt, because GarlicSaves and the backup were busy or down
(garlic_unavailable, HTTP 503, stage encrypting). The encrypt needs nothing from the PS5 (the edited folder on this
computer, the account from the download, GarlicSaves or its backup), so the step now runs a 'send-prep' job first
(POST /api/send-prep): the saves edited since they were last encrypted are encrypted and imported, and for another
account its copy is signed. The page shows the delete step only once state.sendPrep says nothing is left; a prep that
failed says not to delete yet, with Try again. The send-back then encrypts nothing.

GarlicSaves is faked (a W whose encrypt writes an image, or answers HTTP 503); the page's prep logic runs in node with the
rest of the page stubbed. Nothing goes to the network or a PS5."""
import json
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
import nodescript  # noqa: E402
from test_retry_decrypt import CONSOLE, request  # noqa: E402

UI = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
OWNER = {'id': '22222222', 'name': 'P'}
OTHER = {'id': '33333333', 'name': 'Q'}
TITLE = 'PPSA01547'
FILES = ['sdimg_SAVEDATASARC0001', 'sdimg_SAVEDATASARC0002']


class FakeW:
    """GarlicSaves' encrypt: an image made from the zip it gets, or HTTP 503 for the files named in busy."""

    def __init__(self, busy=()):
        self.busy, self.calls = set(busy), []

    def encrypt(self, z, account, out, on_status=None, **_kw):
        name = Path(out).name
        self.calls.append(name)
        if name in self.busy:
            raise garlic.Unavailable(503)
        Path(out).write_bytes(b'IMG' + Path(z).read_bytes()[-64:])
        return out


def run_job(kind, fn):
    app.start_job(kind, fn)
    end = time.time() + 20
    while app.JOB['status'] == 'running' and time.time() < end:
        time.sleep(0.01)
    return app.JOB


class Prep(unittest.TestCase):
    """A download with edited saves waiting to be encrypted (as Save edits leaves them), and the send-prep job."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.data = Path(td.name) / 'data'
        self.sess = self.data / 'consoles' / CONSOLE['hostId'] / 'sessions' / '20261210-100000'
        self.slots = []
        for i, name in enumerate(FILES):
            inner = 'SARC%04d' % (i + 1)
            dec = self.sess / 'dec' / name
            dec.mkdir(parents=True)
            mod = self.sess / 'mod' / name
            mod.mkdir(parents=True)
            for folder in (dec, mod):
                (folder / inner).write_bytes(b'JSAV edited %d' % i)
                (folder / 'chives.dat').write_bytes(b'chives')
            self.slots.append({'file': name, 'inner': inner, 'dir': str(dec), 'modified': True, 'changes': [],
                               'applied': {}, 'account': 'a' * 16, 'editedAt': None, 'items': []})
        self.imports, self.w = [], FakeW()

        def tool(args, timeout=120):
            if args[:2] == ['poc.dt_local_saves', 'import']:
                self.imports.append((args[4], Path(args[5])))
                return ''
            if args[0] == 'poc.dt_metadata':
                raise app.Fail('tool_failed', 'stopped here by the test')
            raise AssertionError(args)
        self.ctx = [patch.object(app, 'DATA', self.data),
                    patch.dict(app.STATE, {'session': str(self.sess), 'slots': self.slots, 'localEdit': False,
                                           'readyToUpload': True, 'console': CONSOLE, 'user': dict(OWNER),
                                           'users': [dict(OWNER), dict(OTHER)], 'title': TITLE, 'entryId': 44}),
                    patch.dict(app.JOB, {'status': 'idle', 'log': [], 'crypto': {}}),
                    patch.object(app, 'W', self.w), patch.object(app, 'run_tool', side_effect=tool),
                    patch.object(app, 'make_room'), patch.object(app, 'normalize_allocation', return_value=None),
                    patch.object(app, 'allocation_warning', return_value=None), patch.object(app, 'image_size_note'),
                    patch.object(app, 'backup_ready', return_value=True), patch.object(app, 'need_room'),
                    patch.object(app, 'kill_proc'), patch.object(app, 'line_turn_end'),
                    patch.object(app, 'key_service_state', return_value={'ready': True, 'why': None, 'seconds': None}),
                    patch.object(app, 'spawn', side_effect=AssertionError('nothing goes to the PS5 here'))]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])

    def mark(self, *names):
        for s in self.slots:
            if s['file'] in names:
                app.mark_encrypt(self.sess, s)

    def pending(self):
        return app.send_prep_state()['pending']

    # GarlicSaves busy at the encrypt: the job ends with its code, the save is still waiting, so no delete step
    def test_garlicsaves_busy_at_the_encrypt_leaves_the_save_waiting(self):
        self.mark(FILES[0])
        self.w.busy.add(FILES[0])
        job = run_job('send-prep', app.job_send_prep)
        self.assertEqual((job['status'], job['error']['code'], job['stage']), ('error', 'garlic_unavailable', 'encrypting'))
        self.assertTrue(app.encrypt_pending_path(self.sess, FILES[0]).is_file())
        self.assertEqual(self.pending(), 1)                     # the page keeps the delete step hidden (prepState)
        self.assertEqual(self.imports, [])                       # nothing went into the transfer library

    def test_a_batch_is_ready_only_when_every_save_is(self):
        self.mark(*FILES)
        self.w.busy.add(FILES[1])
        job = run_job('send-prep', app.job_send_prep)
        self.assertEqual(job['error']['code'], 'garlic_unavailable')
        self.assertEqual(self.pending(), 1)                      # the first is ready, the second still waits
        self.w.busy.clear()
        job = run_job('send-prep', app.job_send_prep)            # Try again, once GarlicSaves is back
        self.assertEqual((job['status'], job['stage']), ('done', 'send_ready'))
        self.assertEqual(self.pending(), 0)
        self.assertEqual(sorted(self.w.calls), sorted(FILES + [FILES[1]]))   # the first one wasn't encrypted again

    # the prep encrypts and imports; the send-back after it encrypts nothing
    def test_the_send_back_reuses_what_the_prep_made(self):
        self.mark(FILES[0])
        job = run_job('send-prep', app.job_send_prep)
        self.assertEqual((job['status'], job['stage'], job.get('encrypts')), ('done', 'send_ready', 1))
        self.assertEqual(self.w.calls, [FILES[0]])
        self.assertEqual([f for f, _ in self.imports], [FILES[0]])
        self.assertEqual(self.pending(), 0)
        with patch.object(app, 'stage', wraps=app.stage) as stage:
            with self.assertRaises(app.Fail) as ctx:             # stopped by the test at the transfer data, after the encrypt step
                app.job_upload()
        self.assertEqual(ctx.exception.detail, 'stopped here by the test')
        self.assertEqual(self.w.calls, [FILES[0]])               # no second encrypt
        self.assertEqual(stage.call_args_list[0], (('preparing',), {'encrypts': 0}))
        self.assertNotIn('encrypting', [c[0][0] for c in stage.call_args_list])

    def test_the_cached_image_is_used_again_and_a_changed_folder_is_encrypted_again(self):
        self.mark(FILES[0])
        run_job('send-prep', app.job_send_prep)
        first = self.imports[-1][1]
        self.mark(FILES[0])                                      # saved again with the same edits: the cached image
        job = run_job('send-prep', app.job_send_prep)
        self.assertEqual(job['status'], 'done')
        self.assertEqual(self.w.calls, [FILES[0]])
        self.assertEqual(self.imports[-1][1].read_bytes(), first.read_bytes())
        (self.sess / 'mod' / FILES[0] / 'SARC0001').write_bytes(b'JSAV edited again')   # new edits: stale
        self.mark(FILES[0])
        self.assertEqual(self.pending(), 1)
        job = run_job('send-prep', app.job_send_prep)
        self.assertEqual(job['status'], 'done')
        self.assertEqual(self.w.calls, [FILES[0], FILES[0]])
        self.assertEqual(self.pending(), 0)

    def test_nothing_to_encrypt_is_ready_at_once(self):
        job = run_job('send-prep', app.job_send_prep)
        self.assertEqual((job['status'], job['stage'], job.get('encrypts')), ('done', 'send_ready', 0))
        self.assertEqual(self.w.calls, [])

    # another account on this PS5: its copy is signed in the prep, before the delete step
    def test_the_copy_for_another_account_is_made_in_the_prep(self):
        with patch.object(app, 'copy_to_user', return_value=(45, dict(OTHER))) as copy:
            job = run_job('send-prep', lambda: app.job_send_prep(OTHER['id']))
        self.assertEqual(job['status'], 'done')
        copy.assert_called_once_with(self.sess, self.sess / 'lib', 44, OTHER['id'])
        with patch.object(app, 'copy_to_user', side_effect=garlic.Unavailable(503)):
            job = run_job('send-prep', lambda: app.job_send_prep(OTHER['id']))
        self.assertEqual(job['error']['code'], 'garlic_unavailable')
        with patch.object(app, 'copy_to_user', side_effect=AssertionError('own account: no copy')):
            self.assertEqual(run_job('send-prep', lambda: app.job_send_prep(OWNER['id']))['status'], 'done')

    def test_a_copy_is_ready_only_for_the_library_as_it_is_now(self):
        meta = self.sess / 'lib' / 'Transfer-Metadata'
        meta.mkdir(parents=True)
        rows = [{'file': f, 'sha256': c * 64} for f, c in zip(FILES, 'ab')]
        (meta / 'manifest.json').write_text(json.dumps({'44': {'files': rows}, '45': {'files': rows}}))
        work = self.sess / 'copies' / OTHER['id']
        work.mkdir(parents=True)
        (work / 'copy.json').write_text(json.dumps({'source': ['a' * 64, 'b' * 64], 'account': 'c' * 16, 'entry': 45}))
        with patch.object(app, 'sfo_account_of', return_value='c' * 16):
            self.assertEqual(app.send_prep_state(), {'pending': 0, 'copies': [OTHER['id']]})
            rows[0]['sha256'] = 'd' * 64                         # the library changed since (Undo, a new import)
            (meta / 'manifest.json').write_text(json.dumps({'44': {'files': rows}, '45': {'files': rows}}))
            self.assertEqual(app.send_prep_state()['copies'], [])
        with patch.object(app, 'sfo_account_of', side_effect=app.Fail('resign_failed')):
            self.assertFalse(app.copy_ready(self.sess, OTHER['id']))

    def test_the_page_gets_it_with_the_state(self):
        self.mark(FILES[0])
        with patch.object(app, 'same_subnet', return_value=True):
            self.assertEqual(app.public_state()['sendPrep'], {'pending': 1, 'copies': []})
        with patch.dict(app.STATE, {'localEdit': True}):
            self.assertIsNone(app.send_prep_state())


class Api(unittest.TestCase):
    def setUp(self):
        self.ctx = [patch.dict(app.STATE, {'session': '/nowhere', 'localEdit': False, 'readyToUpload': True,
                                           'user': dict(OWNER), 'users': [dict(OWNER), dict(OTHER)], 'console': CONSOLE}),
                    patch.object(app, 'OWN', None), patch.object(app.G, 'key', 'k' * 32)]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])

    def test_send_prep_starts_its_job(self):
        with patch.object(app, 'start_job', return_value=7) as start:
            self.assertEqual(request('POST', '/api/send-prep', {}), (200, {'job': 7}))
            self.assertEqual(start.call_args[0][0], 'send-prep')
            self.assertEqual(request('POST', '/api/send-prep', {'to': OTHER['id']})[0], 200)

    def test_send_prep_is_checked_as_the_send_back_is(self):
        with patch.object(app, 'start_job', side_effect=AssertionError('not started')):
            self.assertEqual(request('POST', '/api/send-prep', {'to': 'nobody'})[1]['error'], 'bad_request')
            with patch.dict(app.STATE, {'readyToUpload': False}):
                self.assertEqual(request('POST', '/api/send-prep', {})[1]['error'], 'nothing_to_upload')
            with patch.object(app.G, 'key', None), patch.object(app, 'own_alone', return_value=False):
                self.assertEqual(request('POST', '/api/send-prep', {})[1]['error'], 'not_signed_in')
        self.assertIn('/api/send-prep', app.NEEDS_SIGNIN)


def prep_block():
    start = UI.index('  // ---- the save ready before the delete step (1.57.0, encfirst-157).')
    return UI[start:UI.index('  // ---- the transfer keys before a send-back (1.56.0).', start)]


class Page(unittest.TestCase):
    WORDS = ('Your save is ready to send', 'Save Garage packed it on this computer before you change anything on your PS5.',
             'Getting your save ready to send',
             'Save Garage packs your edited save first, before you change anything on your PS5. Keep the save on your PS5 for now.',
             'Don’t delete the save on your PS5 yet.',
             'GarlicSaves (and the backup) couldn’t prepare your save right now; nothing is lost. Try again later.',
             'Save Garage couldn’t get your save ready to send; nothing is lost. The card below says why.',
             'First, Save Garage gets your save ready to send.',
             'Keep the save on your PS5 for now. The step to delete it comes once your save is ready.', 'Get it ready')

    def view_send(self):
        start = UI.index('  function viewSend() {')
        return UI[start:UI.index('\n  }\n', start)]

    def test_the_notice_the_delete_step_and_send_wait_for_the_save_to_be_ready(self):
        view = self.view_send()
        prep, notice, delete = view.index('prepCard(st, job, target)'), view.index('sendSafeNotice()'), view.index("'Delete the GTA VI save on the PS5.'")
        self.assertLess(prep, notice)
        self.assertLess(notice, delete)
        self.assertIn("!prepReady(st) ? '' : sendSafeNotice()", view)
        self.assertIn("!prepReady(st) || !S.sendSafe) ? '' : `<div class=\"st3-steps\">", view)
        self.assertIn('const sendReady = st => (S.deleted || S.overwrite) && prepReady(st) && S.sendSafe', UI)
        # 1.60.0 (sendkeys-160): after a failed send, a keys card the engine waits out (keyGateable) doesn't stop Send again
        self.assertIn("if ((keyBlock(S.state) && !again) || !prepReady(S.state)) { S.mainKey = ''; renderMain(); return; }", UI)
        self.assertIn("if (view === 'send' && prepAuto(st, job)) sendPrep();", UI)
        self.assertIn("'send-prep': 'send'}[job.kind]", UI)                     # a running prep shows on Send back
        self.assertIn("'send-prep': ['encrypting', 'preparing', 'send_ready']", UI)
        self.assertIn("['pair', 'download', 'retry-decrypt', 'upload', 'send-prep'].includes(a) && mustSignIn(S.state)", UI)

    def test_words_in_every_language(self):
        for w in self.WORDS:
            self.assertIn(w, UI)
            self.assertNotIn(chr(0x2014), w)
        for lang in LANGS:
            table = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text('utf-8'))
            for w in self.WORDS:
                self.assertTrue(table.get(w, '').strip(), (lang, w))
                self.assertNotIn(chr(0x2014), table[w], (lang, w))
                self.assertEqual(re.findall(r'\{\d\}', w), re.findall(r'\{\d\}', table[w]), (lang, w))

    def test_no_paid_priority_in_the_words(self):
        self.assertNotRegex(prep_block().lower(), r'priority|paid|premium')

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_prep_in_node(self):
        send_ready = re.search(r'  const sendReady = st => .*\n', UI).group(0)
        script = r'''
const S = {deleted: true, sendSafe: true}; const acts = []; let busy = false, signedOut = false;
const running = () => busy; const sendTarget = st => st.to || null; const sentBack = () => false;
const mustSignIn = () => signedOut; const act = (p, b) => acts.push([p, b]);
const jobBox = k => `<div data-job="${k}"></div>`; const ic = () => ''; const keyBlock = () => null;
''' + prep_block() + send_ready + r'''
const out = {};
const st = (prep, job, extra) => ({selectionId: 's1', readyToUpload: true, backupReady: true, sendPrep: prep, job: job || {status: 'idle'},
  slots: [{file: 'a', editedAt: '2026-12-10T10:00:00Z'}], ...(extra || {})});
// the step opens with an edit waiting: the prep starts by itself, once
let s = st({pending: 1, copies: []});
out.needed = prepState(s, s.job, null); out.autoFirst = prepAuto(s, s.job);
S.state = s; sendPrep(); out.acts = acts.slice(); out.autoAgain = prepAuto(s, s.job);
out.sendWhileNeeded = sendReady(s);
// it runs
s = st(null, {kind: 'send-prep', status: 'running'});
out.running = prepState(s, s.job, null); out.runningCard = prepCard(s, s.job, null);
// GarlicSaves busy: the save still waits, the card says don't delete, Try again; no Send
s = st({pending: 1, copies: []}, {kind: 'send-prep', status: 'error', error: {code: 'garlic_unavailable'}});
out.failed = prepState(s, s.job, null); out.failedCard = prepCard(s, s.job, null); out.sendWhileFailed = sendReady(s);
out.autoAfterFail = prepAuto(s, s.job);
s = st({pending: 1, copies: []}, {kind: 'send-prep', status: 'error', error: {code: 'incomplete_backup'}});
out.otherCard = prepCard(s, s.job, null);
s = st({pending: 1, copies: []}, {kind: 'send-prep', status: 'error', error: {code: 'cancelled'}});
out.cancelled = prepState(s, s.job, null); out.autoAfterCancel = prepAuto(s, s.job);
// new edits since: a new prep, by itself
s = st({pending: 1, copies: []}, {kind: 'send-prep', status: 'error', error: {code: 'garlic_unavailable'}}, {slots: [{file: 'a', editedAt: '2026-12-10T11:00:00Z'}]});
out.afterNewEdits = prepState(s, s.job, null); out.autoAfterNewEdits = prepAuto(s, s.job);
// ready: the card says so and Send can go once the rest is done
s = st({pending: 0, copies: []}, {kind: 'send-prep', status: 'done'});
out.ready = prepState(s, s.job, null); out.readyCard = prepCard(s, s.job, null); out.sendWhenReady = sendReady(s);
// another account: ready only once its copy is
const q = {id: '33333333'};
s = st({pending: 0, copies: []}, null, {to: q});
out.copyNeeded = prepState(s, s.job, q);
s = st({pending: 0, copies: ['33333333']}, null, {to: q});
out.copyReady = prepState(s, s.job, q);
// not signed in: not started by itself (Get it ready signs in first)
signedOut = true; S.prepSig = undefined; s = st({pending: 1, copies: []});
out.autoSignedOut = prepAuto(s, s.job); out.neededCard = prepCard(s, s.job, null);
out.service = ['garlic_unavailable', 'garlic_unreachable', 'garlic_rate_limited', 'backup_clock', 'garlic_queue_cap', 'enc_cow_failed', 'incomplete_backup', 'disk_full']
  .map(c => PREP_SERVICE.test(c));
console.log(JSON.stringify(out));
'''
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertEqual((o['needed'], o['autoFirst'], o['autoAgain'], o['sendWhileNeeded']), ('needed', True, False, False))
        self.assertEqual(o['acts'], [['/api/send-prep', {}]])
        self.assertEqual(o['running'], 'running')
        self.assertIn('Getting your save ready to send', o['runningCard'])
        self.assertIn('data-job="send-prep"', o['runningCard'])
        self.assertIn('data-act="cancel"', o['runningCard'])
        self.assertEqual((o['cancelled'], o['autoAfterCancel']), ('needed', False))   # Get it ready, not started again by itself
        self.assertEqual((o['failed'], o['sendWhileFailed'], o['autoAfterFail']), ('failed', False, False))
        for w in ('Don’t delete the save on your PS5 yet.', 'GarlicSaves (and the backup) couldn’t prepare your save right now; nothing is lost. Try again later.',
                  'data-act="send-prep"', 'Try again', 'role="alert"'):
            self.assertIn(w, o['failedCard'])
        self.assertNotIn('Delete the GTA VI save', o['failedCard'])
        self.assertIn('Save Garage couldn’t get your save ready to send; nothing is lost.', o['otherCard'])
        self.assertNotIn('GarlicSaves', o['otherCard'])
        self.assertEqual((o['afterNewEdits'], o['autoAfterNewEdits']), ('needed', True))
        self.assertEqual((o['ready'], o['sendWhenReady']), ('ready', True))
        self.assertIn('Your save is ready to send', o['readyCard'])
        self.assertEqual((o['copyNeeded'], o['copyReady']), ('needed', 'ready'))
        self.assertFalse(o['autoSignedOut'])
        self.assertIn('Get it ready', o['neededCard'])
        self.assertEqual(o['service'], [True, True, True, True, True, True, False, False])


if __name__ == '__main__':
    unittest.main()
