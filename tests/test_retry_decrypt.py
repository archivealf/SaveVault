"""Tests for retrying decryption of an already-downloaded save (GET /api/pending-decrypt and POST /api/retry-decrypt)."""
import contextlib
import email.message
import io
import json
import sqlite3
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
from test_platforms import money_jsav

CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}


def request(method, path, body=None):
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


def make_sfo(subtitle='Test Mission', account_hex='0102030405060708'):
    key = b'SUBTITLE\x00'
    val = subtitle.encode('utf-8') + b'\x00'
    kt_off = 20 + 16
    dt_off = kt_off + len(key)
    buf = bytearray(max(dt_off + len(val), 0x1c0))
    struct.pack_into('<4sIIII', buf, 0, b'\x00PSF', 0x101, kt_off, dt_off, 1)
    struct.pack_into('<HHIII', buf, 20, 0, 0x204, len(val), len(val), 0)
    buf[kt_off:kt_off + len(key)] = key
    buf[dt_off:dt_off + len(val)] = val
    buf[0x15c:0x164] = bytes.fromhex(account_hex)
    return bytes(buf)


def make_jsav():
    return money_jsav()


def write_decrypted_slot(dest, slot_name, jsav_bytes, subtitle='Test Mission'):
    (dest / 'sce_sys').mkdir(parents=True, exist_ok=True)
    (dest / 'sce_sys' / 'param.sfo').write_bytes(make_sfo(subtitle))
    (dest / app.inner_name(slot_name)).write_bytes(jsav_bytes)


def make_download_session(root, sess_name, accounts, chosen_entry=None, make_orig=True):
    """Create a synthetic downloaded session under root/consoles/<hostId>/sessions/<sess_name>.
    accounts: [(entry_id, owner_hex, user_name, title, [slot_files])]"""
    sess = root / 'consoles' / CONSOLE['hostId'] / 'sessions' / sess_name
    lib = sess / 'lib'
    meta_dir = lib / 'Transfer-Metadata'
    meta_dir.mkdir(parents=True)

    db = sqlite3.connect(str(meta_dir / 'metadata.db'))
    db.execute('CREATE TABLE dir_entry_info_tbl (id INTEGER, path TEXT)')
    db.execute('CREATE TABLE user_info_tbl (user_id INTEGER, user_name TEXT, login_id TEXT, online_id TEXT)')
    for entry_id, owner, uname, title, files in accounts:
        db.execute('INSERT INTO dir_entry_info_tbl VALUES (?, ?)',
                   (entry_id, '/user/home/%s/savedata_prospero/%s/' % (owner, title)))
        db.execute('INSERT INTO user_info_tbl VALUES (?, ?, ?, ?)', (int(owner, 16), uname, '', ''))
        save_dir = lib / 'Saves' / owner / title
        save_dir.mkdir(parents=True, exist_ok=True)
        for fn in files:
            (save_dir / fn).write_bytes(b'\x02' + fn.encode() + b'\x00' * 64)
    db.commit()
    db.close()

    if make_orig:
        orig = sess / 'orig'
        orig.mkdir()
        target = next((a for a in accounts if a[0] == chosen_entry), accounts[0])
        for fn in target[4]:
            (orig / fn).write_bytes((lib / 'Saves' / target[1] / target[3] / fn).read_bytes())
    if chosen_entry is not None:
        (sess / 'download-entry.txt').write_text(str(chosen_entry), 'utf-8')
    return sess


class RetryDecryptTest(unittest.TestCase):
    def test_public_state_never_scans_pending_decrypt(self):
        with patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.object(app, '_pending_decrypt', side_effect=AssertionError('must not run in public_state')), \
                patch.object(app, 'same_subnet', return_value=True):
            st = app.public_state(polling=True)
        self.assertNotIn('pendingDecrypt', st)

    def test_uses_downloaded_account_not_first_gta_entry(self):
        jsav = make_jsav()
        now_name = time.strftime('%Y%m%d-%H%M%S')
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sess = make_download_session(
                root, now_name,
                accounts=[
                    (10, '11111111', 'FirstUser', 'PPSA01547', ['sdimg_SAVEDATASARC0001']),
                    (44, '22222222', 'SecondUser', 'PPSA01547', ['sdimg_SAVEDATASARC0002', 'sdimg_sce_sdmemory']),
                ],
                chosen_entry=44,
            )
            # Newer aborted transfer with no orig/ must be skipped without hiding the completed download
            aborted = root / 'consoles' / CONSOLE['hostId'] / 'sessions' / time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() + 1))
            (aborted / 'lib').mkdir(parents=True)

            decrypted_paths = []
            def fake_decrypt(img_path, out_dir, on_status=None, **_kw):   # the failover passes stop/on_progress when a relay token is present
                p = Path(img_path)
                decrypted_paths.append(p)
                dest = Path(out_dir) / p.name
                write_decrypted_slot(dest, p.name, jsav)
                return str(dest)

            state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                     'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
            with patch.object(app, 'DATA', root), patch.dict(app.STATE, state), \
                    patch.object(app.G, 'reachable', return_value=True), \
                    patch.object(app.G, 'decrypt', side_effect=fake_decrypt):
                code, ans = request('GET', '/api/pending-decrypt')
                self.assertEqual(code, 200)
                self.assertEqual(ans['pending'], {
                    'date': now_name, 'user': 'SecondUser', 'slotCount': 2, 'decryptedCount': 0,
                })

                app.job_retry_decrypt()
                app.decrypts_idle(10)           # 1.56.0: the save the page opens now, the next likely one in the background
                self.assertEqual(app.STATE['session'], str(sess))
                self.assertEqual(app.STATE['entryId'], 44)
                self.assertEqual(app.STATE['user'], {'id': '22222222', 'name': 'SecondUser'})
                self.assertEqual([s['file'] for s in app.STATE['slots']], ['sdimg_SAVEDATASARC0002', 'sdimg_sce_sdmemory'])
                self.assertEqual([p.name for p in decrypted_paths], ['sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0002'])
                self.assertTrue(all('22222222' in str(p) for p in decrypted_paths))

                # Once loaded/decrypted, pending-decrypt clears
                code2, ans2 = request('GET', '/api/pending-decrypt')
                self.assertEqual((code2, ans2), (200, {'pending': None}))

    def test_ambiguous_multi_account_without_marker_is_ignored(self):
        now_name = time.strftime('%Y%m%d-%H%M%S')
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_download_session(
                root, now_name,
                accounts=[
                    (10, '11111111', 'FirstUser', 'PPSA01547', ['sdimg_SAVEDATASARC0001']),
                    (44, '22222222', 'SecondUser', 'PPSA01547', ['sdimg_SAVEDATASARC0002']),
                ],
                chosen_entry=None,
            )
            state = {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}
            with patch.object(app, 'DATA', root), patch.dict(app.STATE, state):
                self.assertEqual(request('GET', '/api/pending-decrypt'), (200, {'pending': None}))

    def test_reuses_already_decrypted_slot(self):
        jsav = make_jsav()
        now_name = time.strftime('%Y%m%d-%H%M%S')
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sess = make_download_session(
                root, now_name,
                accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', ['sdimg_SAVEDATASARC0001', 'sdimg_SAVEDATASARC0002'])],
                chosen_entry=44,
            )
            # First slot already decrypted before failure on second slot
            write_decrypted_slot(sess / 'dec' / 'sdimg_SAVEDATASARC0001', 'sdimg_SAVEDATASARC0001', jsav, 'Slot 1')

            called = []
            def fake_decrypt(img_path, out_dir, on_status=None, **_kw):   # the failover passes stop/on_progress when a relay token is present
                p = Path(img_path)
                called.append(p.name)
                dest = Path(out_dir) / p.name
                write_decrypted_slot(dest, p.name, jsav, 'Slot 2')
                return str(dest)

            state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                     'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
            with patch.object(app, 'DATA', root), patch.dict(app.STATE, state), \
                    patch.object(app.G, 'reachable', return_value=True), \
                    patch.object(app.G, 'decrypt', side_effect=fake_decrypt), patch.object(app, 'W', app.G):
                # GitHub #213: a download that is not open and only partly decrypted (one of its two saves) is still
                # offered, so the Decrypt action can finish the save that is still encrypted
                self.assertEqual(request('GET', '/api/pending-decrypt'),
                                 (200, {'pending': {'date': now_name, 'user': 'PlayerOne', 'slotCount': 2, 'decryptedCount': 1}}))
                p = app._session_download_entry(sess)
                imgs = app.transfer_files(sess / 'lib' / 'Saves' / '22222222' / 'PPSA01547')
                with patch.object(app, 'request_decrypt') as later:
                    app._decrypt_download(sess, sess / 'lib', p[0], p[1], p[3], p[2], imgs)
                self.assertEqual(called, [])                        # the decrypted save is used, nothing is asked for
                later.assert_called_once_with('sdimg_SAVEDATASARC0002', prefetch=True)   # the page's first save, next
                slots = {s['file']: s for s in app.STATE['slots']}
                self.assertEqual(slots['sdimg_SAVEDATASARC0001']['subtitle'], 'Slot 1')
                app.request_decrypt('sdimg_SAVEDATASARC0002', prefetch=True)
                app.decrypts_idle(10)
                self.assertEqual(called, ['sdimg_SAVEDATASARC0002'])     # in the background
                self.assertEqual([s.get('decrypt') for s in app.STATE['slots']], [None, None])

    def test_api_guards_and_empty_error(self):
        self.assertIn('/api/retry-decrypt', app.NEEDS_SIGNIN)
        with patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.object(app.G, 'key', None), patch.object(app, 'own_alone', lambda: False), patch.object(app, 'start_job') as start:
            self.assertEqual(request('POST', '/api/retry-decrypt'), (409, {'error': 'not_signed_in', 'detail': ''}))
        start.assert_not_called()

        with patch.dict(app.STATE, {'console': None, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.object(app.G, 'key', 'k' * 32), patch.object(app, 'start_job') as start:
            self.assertEqual(request('POST', '/api/retry-decrypt'), (409, {'error': 'no_console', 'detail': ''}))
        start.assert_not_called()

        with patch.dict(app.STATE, {'console': CONSOLE, 'session': '/x', 'selectionId': 'a' * 24, 'slots': [], 'localEdit': True}), \
                patch.object(app.G, 'key', 'k' * 32), patch.object(app, 'start_job') as start:
            self.assertEqual(request('POST', '/api/retry-decrypt'), (409, {'error': 'selection_changed', 'detail': ''}))
        start.assert_not_called()

        with patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.object(app.G, 'key', 'k' * 32), patch.object(app, 'start_job', return_value=9) as start:
            self.assertEqual(request('POST', '/api/retry-decrypt'), (200, {'job': 9}))
        start.assert_called_once()

        with patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.object(app, 'DATA', root := Path(tempfile.mkdtemp())):
            try:
                old_name = time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() - 60))
                new_name = time.strftime('%Y%m%d-%H%M%S')
                make_download_session(root, old_name, [(44, '22222222', 'Player', 'PPSA01547', ['sdimg_SAVEDATASARC0001'])], chosen_entry=44)
                newer = make_download_session(root, new_name, [(44, '22222222', 'Player', 'PPSA01547', ['sdimg_SAVEDATASARC0001'])], chosen_entry=44)
                (newer / 'uploaded').write_text('1', 'utf-8')
                self.assertEqual(request('GET', '/api/pending-decrypt'), (200, {'pending': None}))
            finally:
                import shutil
                shutil.rmtree(root, ignore_errors=True)

        with tempfile.TemporaryDirectory() as td:
            with patch.object(app, 'DATA', Path(td)), \
                    patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}), \
                    patch.object(app.G, 'reachable', return_value=True):
                with self.assertRaises(app.Fail) as ctx:
                    app.job_retry_decrypt()
                self.assertEqual(ctx.exception.code, 'no_pending_download')



class KeptRetryDecryptTest(unittest.TestCase):
    """retrydec-161 (GitHub #411): Retry decrypting from Open a save on this computer, for a download listed there as
    not decrypted yet, with no PS5 chosen: the Download step's retry (job_retry_decrypt), run on that download where it
    is kept, without opening it."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.date = time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() - 3 * 86400))   # past RESTORE_HOURS too
        self.sess = make_download_session(
            self.root, self.date,
            accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', ['sdimg_SAVEDATASARC0002', 'sdimg_sce_sdmemory'])],
            chosen_entry=44)
        self.key = CONSOLE['hostId'] + '/' + self.date
        self.asked = []
        jsav = make_jsav()

        def fake_decrypt(img_path, out_dir, on_status=None, **_kw):
            p = Path(img_path)
            self.asked.append(p.name)
            dest = Path(out_dir) / p.name
            write_decrypted_slot(dest, p.name, jsav, 'Mission ' + p.name[-4:])
            return str(dest)
        self.fake_decrypt = fake_decrypt
        self.state = {'console': None, 'paired': False, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                      'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}

    def env(self):
        stack = contextlib.ExitStack()
        stack.enter_context(patch.object(app, 'DATA', self.root))
        stack.enter_context(patch.dict(app.STATE, self.state))
        stack.enter_context(patch.object(app.G, 'reachable', return_value=True))
        stack.enter_context(patch.object(app.G, 'decrypt', side_effect=self.fake_decrypt))
        stack.enter_context(patch.object(app, 'W', app.G))
        return stack

    def test_listed_as_not_decrypted_then_decrypted_without_a_ps5(self):
        with self.env():
            listing = request('GET', '/api/offline-backups')[1]
            self.assertIn(self.key, listing['notDecrypted'])
            code, saves = request('GET', '/api/offline-backups?backup=' + self.key)
            self.assertEqual(code, 200)
            self.assertEqual(saves['slots'], {})
            self.assertEqual(sorted(saves['waiting']), ['SARC0002', 'memory.dat'])

            app.job_retry_decrypt(self.key)
            self.assertEqual(self.asked, ['sdimg_sce_sdmemory'])     # the save the page opens first, as on Download
            self.assertEqual(app.JOB['stage'], 'decrypted')
            self.assertIsNone(app.STATE['session'])                  # not opened: no PS5 is chosen
            self.assertIsNone(app.STATE['console'])
            self.assertTrue((self.sess / 'dec' / 'sdimg_sce_sdmemory' / 'memory.dat').is_file())
            self.assertTrue((self.sess / 'orig' / 'hashes.json').is_file())

            self.assertNotIn(self.key, request('GET', '/api/offline-backups')[1]['notDecrypted'])
            saves = request('GET', '/api/offline-backups?backup=' + self.key)[1]
            self.assertEqual(list(saves['slots']), ['memory.dat'])
            self.assertEqual(list(saves['waiting']), ['SARC0002'])

            app.job_retry_decrypt(self.key, 'SARC0002')            # one of the others, chosen in the list
            self.assertEqual(self.asked, ['sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0002'])
            saves = request('GET', '/api/offline-backups?backup=' + self.key)[1]
            self.assertEqual(sorted(saves['slots']), ['SARC0002', 'memory.dat'])
            self.assertEqual(saves['waiting'], {})

            with self.assertRaises(app.Fail) as ctx:                 # nothing left to decrypt
                app.job_retry_decrypt(self.key)
            self.assertEqual(ctx.exception.code, 'no_pending_download')
            self.assertEqual(len(self.asked), 2)

    def test_a_save_that_cant_be_decrypted_fails_the_job(self):
        def refused(img_path, out_dir, on_status=None, **_kw):
            raise app.garlic.JobFailed('worker error')
        with self.env(), patch.object(app.G, 'decrypt', side_effect=refused):
            with self.assertRaises(app.Fail) as ctx:
                app.job_retry_decrypt(self.key, 'SARC0002')
            self.assertEqual(ctx.exception.code, 'decrypt_failed')
            self.assertIn(self.key, request('GET', '/api/offline-backups')[1]['notDecrypted'])

    def test_api_starts_a_redecrypt_job_with_no_ps5_chosen(self):
        with self.env(), patch.object(app.G, 'key', 'k' * 32), patch.object(app, 'start_job', return_value=7) as start:
            self.assertEqual(request('POST', '/api/retry-decrypt', {'backup': self.key}), (200, {'job': 7}))
            self.assertEqual(start.call_args.args[0], 'redecrypt')
            self.assertEqual(start.call_args.kwargs['target'], {'backup': self.key, 'save': None})
            self.assertEqual(request('POST', '/api/retry-decrypt', {'backup': self.key, 'name': 'SARC0002'}), (200, {'job': 7}))
            self.assertEqual(start.call_args.kwargs['target'], {'backup': self.key, 'save': 'SARC0002'})
            self.assertEqual(start.call_count, 2)

    def test_api_refusals(self):
        with self.env(), patch.object(app, 'start_job') as start:
            with patch.object(app.G, 'key', None), patch.object(app, 'own_alone', lambda: False):
                self.assertEqual(request('POST', '/api/retry-decrypt', {'backup': self.key}), (409, {'error': 'not_signed_in', 'detail': ''}))
            with patch.object(app.G, 'key', 'k' * 32):
                for body in ({'backup': CONSOLE['hostId'] + '/20200101-000000'}, {'backup': '../' + self.date},
                             {'backup': self.key + '/' + 'a' * 24}, {'backup': 5}, {'backup': self.key, 'name': 'SARC0009'},
                             {'backup': self.key, 'name': '../memory.dat'}):
                    self.assertEqual(request('POST', '/api/retry-decrypt', body), (409, {'error': 'bad_slot', 'detail': ''}), body)
                self.assertEqual(request('POST', '/api/retry-decrypt'), (409, {'error': 'no_console', 'detail': ''}))
                write_decrypted_slot(self.sess / 'dec' / 'sdimg_sce_sdmemory', 'sdimg_sce_sdmemory', make_jsav())
                self.assertEqual(request('POST', '/api/retry-decrypt', {'backup': self.key, 'name': 'memory.dat'}),
                                 (409, {'error': 'no_pending_download', 'detail': ''}))
        start.assert_not_called()

    def test_the_download_open_now_is_refused(self):
        self.state.update(console=CONSOLE, session=str(self.sess))
        with self.env(), patch.object(app.G, 'key', 'k' * 32), patch.object(app, 'start_job') as start:
            self.assertEqual(request('POST', '/api/retry-decrypt', {'backup': self.key}), (409, {'error': 'bad_slot', 'detail': ''}))
        start.assert_not_called()

    def test_download_step_retry_unchanged(self):
        """The Download step's own retry still opens the download for the PS5 chosen."""
        self.state.update(console=CONSOLE, paired=True)
        recent = time.strftime('%Y%m%d-%H%M%S')
        sess = make_download_session(self.root, recent,
                                     accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', ['sdimg_sce_sdmemory'])], chosen_entry=44)
        with self.env(), patch.object(app, 'request_decrypt'):
            app.job_retry_decrypt()
            self.assertEqual(app.STATE['session'], str(sess))
            self.assertEqual(app.JOB['stage'], 'ready')


ROOT = Path(__file__).resolve().parents[1]
UI = (ROOT / 'ui' / 'app.js').read_text('utf-8')


def ui_block(start, end):
    i = UI.index(start)
    return UI[i:UI.index(end, i)]


class KeptRetryDecryptPageTest(unittest.TestCase):
    """retrydec-161: the page's side. Open a save on this computer offers the Download step's Retry decrypting for a
    download not decrypted yet, and shows its job (redecrypt) under that download, with the same waits and cards."""
    NEW = ('This download isn’t decrypted yet. Its original save is safe in its folder on this computer. Retry decrypting it here, without your PS5.',
           'These saves aren’t decrypted yet. Choose one to decrypt it here, without your PS5.',
           'Your save is decrypted', 'Choose it in the list to edit it.', 'Retry decrypting')
    LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')

    def test_the_note_offers_retry_decrypting(self):
        h = ui_block('  function backupSaves(box, id) {', '  function retryBackup(b) {')
        self.assertIn('data-act="retry-decrypt" data-id="${esc(id)}" ${off}>${ic(\'refresh\')}Retry decrypting</button>', h)
        self.assertIn(self.NEW[0], h)
        self.assertNotIn('find the PS5 it came from on the Connect step', UI)
        self.assertIn('data-job="redecrypt" data-job-for="${esc(id)}"', h)
        # the saves still waiting, each its own Retry decrypting of that save
        self.assertIn('data-act="retry-decrypt" data-id="${esc(id)}" data-name="${esc(name)}"', h)
        self.assertIn('<span class="dl-tag raw">Not decrypted yet</span>', h)

    def test_the_click_starts_the_download_steps_retry_for_that_download(self):
        self.assertIn("if (a === 'retry-decrypt') { if (b.dataset.id || b.closest('[data-job-for]')) retryBackup(b); else act('/api/retry-decrypt'); return; }", UI)
        h = ui_block('  function retryBackup(b) {', '  // once a download is decrypted there')
        self.assertIn("api('/api/retry-decrypt', {backup: id, ...(name ? {name} : {})})", h)
        self.assertIn('job.target?.backup === forBox ? job.target.save', h)      # Try again asks for the same save
        # the sign-in comes first, as for the Download step's retry, and the button is off while a task runs
        self.assertIn("if (['pair', 'download', 'retry-decrypt', 'upload', 'send-prep'].includes(a) && mustSignIn(S.state))", UI)
        self.assertIn("for (const btn of $$('[data-act=\"retry-decrypt\"]')) btn.disabled = running();", UI)

    def test_its_job_shows_under_that_download_with_the_same_cards(self):
        self.assertIn("redecrypt: ['decrypting', 'decrypted']", UI)
        self.assertIn("decrypted: 'Your save is decrypted'", UI)
        self.assertIn("redecrypt: ['retry-decrypt', 'Try again']", UI)
        self.assertIn("const ok = job.kind === 'download' || job.kind === 'redecrypt'", UI)
        job = ui_block('  function renderJob() {', '  // The Save Garage line')
        self.assertIn("const forOther = box.dataset.jobFor != null && job.target?.backup !== box.dataset.jobFor;", job)
        for card in ('${queueBox(job)}', '${cryptoLines(job)}', '${backupNote(job)}', '${lineBox(job)}'):
            self.assertIn(card, job)
        # it never sends the player to the Download step, which needs a PS5
        self.assertIn("if (job.status === 'running' && job.kind !== 'redecrypt') return {pair: 'pair'", UI)
        done = ui_block('  function jobDone(job) {', '  // an upload that sits at')
        self.assertIn("passed('Save decrypted', 'Choose it in the list to edit it.');", done)
        self.assertIn('backupsAgain(job.target?.backup);', done)
        recent = ui_block('  async function showRecent(box) {', '  function recentList(')
        self.assertIn("job?.kind === 'redecrypt' && ['running', 'error'].includes(job.status) ? job.target?.backup : null", recent)

    def test_translations(self):
        for code in self.LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text('utf-8'))
            for k in self.NEW:
                with self.subTest(code=code, key=k):
                    self.assertTrue(d.get(k), (code, k))
                    self.assertNotIn('—', d[k])
            for k in ('Not decrypted yet', 'Save decrypted', 'Try again', 'Usually a few minutes. Keep this page open.'):
                self.assertTrue(d.get(k), (code, k))
        for k in self.NEW:
            self.assertNotIn('—', k)


if __name__ == '__main__':
    unittest.main()
