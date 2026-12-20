# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch savesafety-157): the two save-safety problems behind the lost-save reports of the GarlicSaves outage.

1. Downloads looked gone after a restart or a new pairing. They never were: every download is kept under
   DATA/consoles/<hostId>/sessions/<date> (the PS5's own host ID, the same on every pairing and restart), its original
   in orig/ as soon as the PS5 sent it. But both lists asked for a decrypted copy (dec/) as well, so a download
   GarlicSaves couldn't decrypt was listed nowhere; the list with a PS5 chosen read that PS5's folder only; and nothing
   said where the folder was. Now every download with its original is listed, from every console folder, before a PS5
   is chosen too, with the PS5 it came from, and POST /api/local-open-folder opens its folder.
2. Players deleted their PS5 save before the send-back finished. The Send back step now shows a notice first (a tick
   the first time) that the original and a backup stay on this computer and that the save is deleted only at the step,
   right before sending, once the backup is checked; a failed send-back says the save is safe, with Open the folder and
   Send it again.

The engine tests build download folders as job_download leaves them; the page tests read ui/app.js and the 12
translation files. None needs a PS5 or GarlicSaves."""
import email.message
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
from test_recovery import make_session, post, OWNER, TITLE, SLOT

UI = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['de', 'nl', 'fr', 'es', 'pt-BR', 'it', 'pl', 'ru', 'ar', 'ja', 'ko', 'zh-CN', 'zh-TW', 'tr']

PS5_A = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'Living room PS5', 'firmware': '14230000'}
PS5_B = {'hostId': '0A1B2C3D4E5F', 'host': '192.0.2.11', 'name': 'Bedroom PS5', 'firmware': '14230000'}


def get(path):
    """A GET to the app's handler, without a server, from this computer: (status, answer)."""
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = 'GET %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(body)


def undecrypted(sess):
    """A download as an outage leaves it: transferred whole, its original copied, no decrypted save (no dec/)."""
    make_session(sess)
    for p in sorted((sess / 'dec').rglob('*'), reverse=True):
        p.rmdir() if p.is_dir() else p.unlink()
    (sess / 'dec').rmdir()
    return sess


class Data(unittest.TestCase):
    """A data folder with downloads from two PS5s: A's decrypted one, A's undecrypted one (the outage), B's undecrypted
    one, and an attempt that never finished (no orig/), which is no download."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.patches = [patch.object(app, 'DATA', self.data),
                        patch.dict(app.STATE, {'console': None, 'paired': False, 'session': None, 'slots': [], 'localEdit': False}),
                        patch.dict(app.JOB, {'status': 'idle', 'id': 1})]
        for p in self.patches:
            p.start()
        self.a = self.data / 'consoles' / PS5_A['hostId'] / 'sessions'
        self.b = self.data / 'consoles' / PS5_B['hostId'] / 'sessions'
        self.a_ok = self.a / '20261201-100000'
        make_session(self.a_ok)
        self.a_raw = undecrypted(self.a / '20261208-210000')
        self.b_raw = undecrypted(self.b / '20261207-090000')
        (self.a / '20261208-220000' / 'lib').mkdir(parents=True)          # cut short before the PS5 sent the save
        for c in (PS5_A, PS5_B):
            app.remember_console(c)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()


class EveryDownloadListed(Data):
    def test_offline_list_reads_every_console_folder_and_keeps_undecrypted_downloads(self):
        self.assertEqual(app.offline_backups(), {
            PS5_A['hostId'] + '/20261201-100000': self.a_ok,
            PS5_A['hostId'] + '/20261208-210000': self.a_raw,
            PS5_B['hostId'] + '/20261207-090000': self.b_raw})

    def test_listing_before_pairing_names_each_console(self):
        # after a restart nothing is chosen or paired: every download is listed all the same, newest first
        status, body = get('/api/offline-backups')
        self.assertEqual(status, 200)
        self.assertEqual(body['backups'], [PS5_A['hostId'] + '/20261208-210000', PS5_B['hostId'] + '/20261207-090000',
                                           PS5_A['hostId'] + '/20261201-100000'])
        self.assertEqual(set(body['notDecrypted']), {PS5_A['hostId'] + '/20261208-210000', PS5_B['hostId'] + '/20261207-090000'})
        self.assertEqual(body['consoles'], {PS5_A['hostId']: PS5_A['name'], PS5_B['hostId']: PS5_B['name']})
        self.assertEqual(body['folder'], str(self.data / 'consoles'))
        status, body = get('/api/local-history')            # the page may ask this one too: it lists them as well
        self.assertEqual((status, body['sessions']), (200, []))
        self.assertEqual(len(body['elsewhere']), 3)

    def test_listing_with_a_ps5_chosen_adds_the_other_consoles(self):
        app.STATE['console'] = dict(PS5_A)
        status, body = get('/api/local-history')
        self.assertEqual(status, 200)
        self.assertEqual(body['sessions'], ['20261208-210000', '20261201-100000'])     # its own, the undecrypted one too
        self.assertEqual(body['notDecrypted'], ['20261208-210000'])
        self.assertEqual(body['elsewhere'], [PS5_B['hostId'] + '/20261207-090000'])
        self.assertEqual(body['elsewhereNotDecrypted'], body['elsewhere'])
        self.assertEqual(body['console'], PS5_A['hostId'])
        self.assertEqual(body['consoles'][PS5_B['hostId']], PS5_B['name'])

    def test_the_state_says_how_many_and_where_to_this_computer_only(self):
        app.REQUEST.loopback = True
        try:
            with patch.object(app, 'backup_ready', return_value=False):
                s = app.public_state()
            self.assertEqual((s['savesHere'], s['savesFolder']), (3, str(self.data / 'consoles')))
            app.REQUEST.loopback = False
            with patch.object(app, 'backup_ready', return_value=False):
                s = app.public_state()
            self.assertEqual((s['savesHere'], s['savesFolder']), (None, None))
        finally:
            app.REQUEST.loopback = False

    def test_an_undecrypted_download_of_the_chosen_ps5_opens_to_decrypt_on_demand(self):
        app.STATE['console'] = dict(PS5_A)
        with patch.object(app, 'backup_ready', return_value=True):
            status, body = post('/api/open-history', {'session': '20261208-210000'})
        self.assertEqual(status, 200)
        self.assertEqual(app.STATE['session'], str(self.a_raw))
        self.assertEqual([(s['file'], s['decrypt']) for s in app.STATE['slots']], [(SLOT, 'waiting')])

    def test_nothing_is_moved_or_removed_by_listing(self):
        before = sorted(str(p.relative_to(self.data)) for p in self.data.rglob('*'))
        get('/api/offline-backups')
        app.STATE['console'] = dict(PS5_A)
        get('/api/local-history')
        after = sorted(str(p.relative_to(self.data)) for p in self.data.rglob('*'))
        self.assertEqual(before, after)

    def test_console_names_survive_a_new_pairing_and_never_touch_the_downloads(self):
        renamed = dict(PS5_A, name='PS5 Pro')
        app.remember_console(renamed)
        self.assertEqual(app.console_names()[PS5_A['hostId']], 'PS5 Pro')
        self.assertTrue((self.a_ok / 'orig' / SLOT).is_file())


class OpenTheFolder(Data):
    def opened(self, body):
        seen = []
        with patch.object(app, 'open_folder', lambda p: seen.append(Path(p))):
            status, answer = post('/api/local-open-folder', body)
        return status, answer, seen

    def test_opens_where_every_download_is(self):
        status, answer, seen = self.opened({})
        self.assertEqual((status, seen), (200, [self.data / 'consoles']))
        self.assertEqual(answer, {'opened': True, 'path': str(self.data / 'consoles')})

    def test_opens_another_consoles_download_before_and_after_a_ps5_is_chosen(self):
        key = PS5_B['hostId'] + '/20261207-090000'
        self.assertEqual(self.opened({'id': key})[2], [self.b_raw])
        app.STATE['console'] = dict(PS5_A)
        self.assertEqual(self.opened({'id': key})[2], [self.b_raw])
        self.assertEqual(self.opened({'id': '20261208-210000'})[2], [self.a_raw])

    def test_opens_the_download_open_now(self):
        app.STATE.update(console=dict(PS5_A), session=str(self.a_ok))
        self.assertEqual(self.opened({'id': 'open'})[2], [self.a_ok])

    def test_refuses_anything_the_lists_dont_offer(self):
        for bad in ('../..', '20261208-220000', PS5_A['hostId'] + '/20261208-220000', 'C:\\Windows', 5):
            status, answer, seen = self.opened({'id': bad})
            self.assertEqual((status, answer['error'], seen), (409, 'bad_slot', []), bad)
        self.assertEqual(self.opened({'id': 'open'})[1]['error'], 'no_session')

    def test_a_folder_that_wont_open_names_its_path(self):
        with patch.object(app.subprocess, 'run', side_effect=OSError('no opener')), \
                patch.object(app.os, 'startfile', side_effect=OSError('no opener'), create=True):
            status, answer = post('/api/local-open-folder', {})
        self.assertEqual((status, answer['error'], answer['detail']), (409, 'open_folder_failed', str(self.data / 'consoles')))

    def test_only_this_computer(self):
        from types import SimpleNamespace
        import ipaddress
        request = SimpleNamespace(client_address=('192.0.2.2', 9999), headers={'Host': 'localhost'}, path='/api/local-open-folder')
        with patch.object(app, 'ALLOW_NETS', [ipaddress.ip_network('0.0.0.0/0')]):
            self.assertFalse(app.H._local_only(request))


class NoTempOnlyOriginals(unittest.TestCase):
    """A download made with Remember pairing off, whose decrypt fails (GarlicSaves down): the pairing goes to the temp
    folder, but the download and its original go to the data folder, stay listed, and survive the temp folder's removal
    at exit."""
    def test_original_is_kept_in_the_data_folder(self):
        entry = {'owner': OWNER, 'title': TITLE, 'id': 111}

        def fake_download(opts):
            lib = Path(opts['output'])
            saves = lib / 'Saves' / OWNER / TITLE
            saves.mkdir(parents=True)
            (saves / SLOT).write_bytes(b'\x01' * 64)
            return {'entries': [entry], 'users': [{'id': OWNER, 'name': 'Player'}], 'nosave': False, 'err': None,
                    'files': 1, 'chosen': OWNER, 'stage': 'downloading'}

        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.CFG, {'rememberPairing': False}), patch.dict(app.PAIRING_TMP, {'dir': None}), \
                patch.dict(app.STATE, {'console': dict(PS5_A), 'paired': True, 'localEdit': False}), patch.dict(app.JOB), \
                patch.object(app.G, 'reachable', return_value=True), patch.object(app, 'relay'), \
                patch.object(app, 'download_try', side_effect=fake_download), \
                patch.object(app.slotreuse, 'remember_download'), \
                patch.object(app, '_decrypt_download', side_effect=app.Fail('garlic_unavailable')):
            with self.assertRaises(app.Fail):
                app.job_download()
            temp = app.PAIRING_TMP['dir']
            self.assertIsNotNone(temp)                       # the pairing was session-only
            sessions = list((Path(folder) / 'consoles' / PS5_A['hostId'] / 'sessions').iterdir())
            self.assertEqual(len(sessions), 1)
            sess = sessions[0]
            self.assertEqual((sess / 'orig' / SLOT).read_bytes(), b'\x01' * 64)
            self.assertTrue((sess / 'orig' / 'hashes.json').is_file())
            self.assertFalse(any(p.is_file() and p.name.startswith('sdimg_') for p in temp.rglob('*')))
            app.cleanup_session_pairings()                   # Save Garage closes: the temp folder goes
            self.assertFalse(temp.exists())
            self.assertTrue((sess / 'orig' / SLOT).is_file())
            app.STATE['console'] = None                      # started again, no PS5 chosen yet
            self.assertEqual(list(app.offline_backups().values()), [sess])

    def test_console_folder_is_the_ps5s_own_id_whatever_the_pairing(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': dict(PS5_A)}):
            for remember in (True, False):
                with patch.dict(app.CFG, {'rememberPairing': remember}):
                    self.assertEqual(app.console_dir(), Path(folder) / 'consoles' / PS5_A['hostId'])


class SendBackNotice(unittest.TestCase):
    NOTICE = ['Don’t delete the save on your PS5 until the step below.',
              'Your original save and a backup stay on this computer. The PS5 only takes your edited save once its old one is gone, so you delete it right before you send, not earlier. If sending fails, your save is still here and you can send it again.',
              'I understand. I delete the save on my PS5 only at the step below, right before I send.',
              'Don’t delete the save on your PS5.',
              'Save Garage writes your edited save over it. Your original and a backup stay on this computer.',
              'I understand. My original and a backup stay on this computer.']
    AFTER_FAIL = ['Your save is safe on this computer.',
                  'The send-back didn’t finish, but nothing is lost: your original save, its backup and your edits are still on this computer. If you already deleted the save on your PS5, send it again and the PS5 gets your edited save.',
                  'Send it again', 'Open the folder']
    OTHER = ['Do it now, right before you send. Your backup is checked and kept on this computer.',
             'Your edits are ready. The PS5 only takes a save once its old one is gone, so you delete it right before you send, in the steps below.',
             'Tick “I understand” in the box above first.', 'Leave the GTA VI save on the PS5.',
             'The folder didn’t open', 'Save Garage couldn’t open a window for it on this computer. Your saves are still there.',
             'Open Show details and copy the folder’s path.', 'Paste it into your file manager’s address bar.',
             'Not decrypted yet', 'The folder is open in a new window.',
             'This download isn’t decrypted yet. Its original save is safe in its folder on this computer. Retry decrypting it here, without your PS5.',   # retrydec-161
             'Every download is kept in this folder, from every PS5, also after a restart:',
             'Your downloads are safe on this computer.',
             'Save Garage keeps every download, from every PS5, even after a restart. You don’t need to find your PS5 to open one.',
             'Show my downloads', 'Where are my downloads and backups on this computer?',
             'Save Garage keeps every download on this computer: the original saves from your PS5, the backup it checks before a send-back, and your edits. They stay there after a restart, from every PS5 and every pairing, and only go when you delete them yourself.',
             'Open a save on this computer lists them all, even before you find your PS5. A send-back that fails leaves them there too, so you can send again.']

    def view_send(self):
        start = UI.index('  function viewSend() {')
        return UI[start:UI.index('\n  }\n', start)]

    def test_notice_comes_before_the_delete_step_and_only_after_the_backup_is_checked(self):
        view = self.view_send()
        notice, delete = view.index('sendSafeNotice()'), view.index("'Delete the GTA VI save on the PS5.'")
        self.assertLess(notice, delete)
        self.assertIn("st.backupReady !== true || !prepReady(st) ? '' : sendSafeNotice()", view)   # 1.57.0: and the save ready (encfirst-157)
        # the delete step is drawn only once the notice is ticked and the backup is checked
        self.assertIn("st.backupReady !== true || !prepReady(st) || !S.sendSafe) ? '' : `<div class=\"st3-steps\">", view)
        self.assertIn("data-act=\"upload\" ${sendReady(st) ? '' : 'disabled'}", view)
        self.assertIn('const sendReady = st => (S.deleted || S.overwrite) && prepReady(st) && S.sendSafe && !running() && !keyBlock(st);', UI)

    def test_notice_is_a_required_tick_the_first_time(self):
        self.assertIn("const SEND_SAFE_KEY = 'save-garage-send-safe';", UI)
        self.assertIn("sendSafe: (() => { try { return localStorage.getItem(SEND_SAFE_KEY) === '1'; } catch { return false; } })(),", UI)
        self.assertIn('data-act="send-safe"', UI)
        self.assertIn("if (a === 'send-safe') { S.sendSafe = b.checked; try { localStorage.setItem(SEND_SAFE_KEY, b.checked ? '1' : '0'); }", UI)
        for text in self.NOTICE:
            self.assertIn(text, UI)

    def test_the_step_no_longer_says_to_delete_first(self):
        self.assertNotIn('so you delete that first', UI)

    def test_failed_send_back_offers_the_folder_and_a_retry(self):
        start = UI.index('  const sendFailedSafe = ')
        card = UI[start:UI.index("` : '';", start)]
        self.assertIn("job?.kind === 'upload' && job.status === 'error'", card)
        self.assertIn("job.error?.code !== 'incomplete_backup'", card)       # never "safe" when the backup failed its check
        self.assertIn('data-act="upload"', card)
        self.assertIn('Send it again', card)
        self.assertIn("folderButton('open')", card)
        self.assertIn("html = (kinds.includes('upload') ? sendFailedSafe(st, job) : '')", UI)
        self.assertIn('data-act="open-folder"', UI)
        self.assertIn("if (a === 'open-folder') { openFolder(b); return; }", UI)
        self.assertIn("api('/api/local-open-folder'", UI)

    def test_every_download_card_has_its_folder_and_its_ps5(self):
        self.assertIn('data-act="open-folder" data-id="${esc(id)}"', UI)
        self.assertIn('ps5Tag(id)', UI)
        self.assertIn("if (st.console && !offlineId(id)) {", UI)            # another PS5's download opens as files

    def test_new_strings_in_all_thirteen_languages_without_em_dash(self):
        self.assertEqual(len(sorted(I18N.glob('*.json'))), 15)
        for code in LANGS:
            d = json.loads((I18N / (code + '.json')).read_text(encoding='utf-8'))
            for text in self.NOTICE + self.AFTER_FAIL + self.OTHER:
                self.assertIn(text, d, (code, text[:40]))
                self.assertTrue(d[text].strip(), (code, text[:40]))
                self.assertNotIn('—', d[text], (code, text[:40]))
                self.assertNotIn('—', text)
        for text in self.NOTICE + self.AFTER_FAIL + self.OTHER:
            self.assertIn(text, UI, text[:40])

    def test_tick_hint_quotes_the_translated_tick(self):
        # "Tick “I understand” ..." names the tick by its first words, in every language
        for code in LANGS:
            d = json.loads((I18N / (code + '.json')).read_text(encoding='utf-8'))
            first = re.split(r'[.。]', d['I understand. My original and a backup stay on this computer.'])[0]
            self.assertIn(first, d['Tick “I understand” in the box above first.'], code)


if __name__ == '__main__':
    unittest.main()
