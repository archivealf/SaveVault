# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.56.0: Save Garage asks GarlicSaves for less.

  * Decrypt on demand. A download decrypted every story save, one GarlicSaves job each: 16 jobs and 140 MiB uploaded for
    a full set (15 manual saves and the Autosave). Now it decrypts the save the page opens first and, in the background,
    the one the player is likely to open next: 2 jobs, 28 MiB; a re-download of the same saves none. Every other save is
    listed (its slot and the PS5's time), shows "Decrypting this save…" once opened, and is decrypted then.
  * Encrypt once, at the send-back. Each Save edits encrypted the save there and then; now the send-back encrypts each
    save edited since it was last encrypted, once.
  * GarlicSaves' rate limit, the backup-first span and the key relay's pause are kept in the data folder across a
    restart, cut to their own longest span so a wrong clock can't lock Save Garage out.
  * With a fallback for the transfer keys, one ppr_derive job at GarlicSaves per derivation: the fallback is the hedge.
    Requests GarlicSaves doesn't answer at all are still sent again (PR #173: after 5 s, SILENT 2, at most 4 requests
    without a fallback).

GarlicSaves is faked throughout (tests/test_retry_decrypt.py's download sessions, tests/test_garlic_load.py's
FakeGarlicSaves in curl's place); nothing goes to the network."""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
from test_garlic_load import SCALE, FakeGarlicSaves, after  # noqa: E402
from test_retry_decrypt import CONSOLE, make_download_session, make_jsav, request, write_decrypted_slot  # noqa: E402

AUTO = 'sdimg_sce_sdmemory'
MANUAL = ['sdimg_SAVEDATASARC%04d' % i for i in range(15)]
FULL = MANUAL + [AUTO]
MIB = 1024 * 1024
SIZE = {n: (20 if n == AUTO else 8) * MIB for n in FULL}     # what each image weighs on a PS5


class FakeDecrypt:
    """GarlicSaves' decrypt (W.decrypt): a decrypted folder for each image, with chives.dat so the slot cache keeps it.
    calls: the images asked for, in order. fail: {name: exception to raise}. hold: an Event a decrypt waits for."""

    def __init__(self, fail=None, hold=None):
        self.calls, self.fail, self.hold = [], dict(fail or {}), hold
        self.jsav = make_jsav()
        self.lock = threading.Lock()
        self.active = self.most = 0

    def __call__(self, img_path, out_dir, on_status=None, **_kw):
        p = Path(img_path)
        with self.lock:
            self.calls.append(p.name)
            self.active += 1
            self.most = max(self.most, self.active)
        try:
            if self.hold is not None:
                self.hold.wait(5)
            if p.name in self.fail:
                raise self.fail.pop(p.name)
            dest = Path(out_dir) / p.name
            write_decrypted_slot(dest, p.name, self.jsav, 'Mission ' + p.name[-4:])
            (dest / 'chives.dat').write_bytes(b'C' * 64)
            return str(dest)
        finally:
            with self.lock:
                self.active -= 1


def header(t):
    """A GFP5 header (hex, as manifest.json keeps it) with the file's time t."""
    import struct
    h = bytearray(app.savetimes.HEADER_SIZE)
    struct.pack_into('<I', h, 0, app.savetimes.HEADER_MAGIC)
    struct.pack_into('<Q', h, app.savetimes.HEADER_MTIME, t)
    return bytes(h).hex()


class OnDemand(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.fake = FakeDecrypt()
        self.state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                      'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
        self.ctx = [patch.object(app, 'DATA', self.root), patch.dict(app.STATE, self.state),
                    patch.dict(app.JOB, {'status': 'idle', 'log': [], 'crypto': {}}),
                    patch.object(app.G, 'reachable', return_value=True), patch.object(app.G, 'key', 'k' * 32),
                    patch.object(app.G, 'decrypt', side_effect=self.fake), patch.object(app, 'W', app.G)]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])
        self.addCleanup(lambda: app.decrypts_idle(10))

    def download(self, files=FULL, times=None, ago=0):
        """A finished transfer of files, then what a download does next (job_retry_decrypt's way in, no PS5)."""
        name = time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() - ago))
        sess = make_download_session(self.root, name, accounts=[(44, '22222222', 'Player', 'PPSA01547', files)],
                                     chosen_entry=44)
        if times:
            meta = sess / 'lib' / 'Transfer-Metadata' / '44'
            meta.mkdir(parents=True, exist_ok=True)
            (meta / 'manifest.json').write_text(json.dumps({'44': {'files': [
                {'file': f, 'header': header(times[f])} for f in files if f in times]}}), 'utf-8')
        app.job_retry_decrypt()
        return sess

    def slots(self):
        return {s['file']: s for s in app.STATE['slots']}

    def test_a_full_download_costs_two_decrypt_jobs_not_sixteen(self):
        self.download()
        self.assertEqual(self.fake.calls[0], AUTO)                  # the save the page opens first, in the download job
        self.assertTrue(app.decrypts_idle(10))
        self.assertEqual(self.fake.calls, [AUTO, 'sdimg_SAVEDATASARC0014'])     # and the likely next, in the background
        self.assertEqual(len(self.fake.calls), 2)                   # before 1.56.0: 16, one per story save
        self.assertEqual(sum(SIZE[n] for n in self.fake.calls) // MIB, 28)       # before: 140 MiB uploaded
        slots = self.slots()
        self.assertEqual(sorted(slots), sorted(FULL))               # every save is listed
        waiting = [n for n, s in slots.items() if s.get('decrypt')]
        self.assertEqual(len(waiting), 14)
        self.assertTrue(all(slots[n]['decrypt'] == 'waiting' for n in waiting))
        self.assertEqual(app.STATE['skipped'], [])

    def test_a_download_of_saves_seen_before_costs_none(self):
        self.download(ago=60)
        app.decrypts_idle(10)
        self.fake.calls.clear()
        self.download()                                             # the same images again: the slot cache has them
        app.decrypts_idle(10)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(sum(1 for s in app.STATE['slots'] if not s.get('decrypt')), 2)

    def test_the_likely_next_save_is_the_newest(self):
        base = 1795000000
        times = {n: base + i for i, n in enumerate(FULL)}
        times['sdimg_SAVEDATASARC0003'] = base + 10000              # the newest manual save
        times[AUTO] = base + 20000
        self.download(times=times)
        app.decrypts_idle(10)
        self.assertEqual(self.fake.calls, [AUTO, 'sdimg_SAVEDATASARC0003'])
        s = self.slots()['sdimg_SAVEDATASARC0007']
        self.assertEqual(s['savedAt'], app.savetimes.iso(times['sdimg_SAVEDATASARC0007']))   # from the PS5's header

    def test_a_waiting_save_is_listed_by_its_slot_and_time_only(self):
        self.download()
        app.decrypts_idle(10)
        st = app.public_state()
        w = next(s for s in st['slots'] if s['file'] == 'sdimg_SAVEDATASARC0000')
        self.assertEqual((w['decrypt'], w['subtitle'], w['items'], w['draftKey'], w['inner']),
                         ('waiting', '', [], None, 'SARC0000'))
        self.assertNotIn('dir', w)
        self.assertIsNone(app.slot_by_file('sdimg_SAVEDATASARC0000'))       # nothing reads or edits it yet
        self.assertIsNotNone(app.any_slot('sdimg_SAVEDATASARC0000'))
        self.assertNotIn('sdimg_SAVEDATASARC0000', app.draft_keys())
        code, ans = request('GET', '/api/world?file=sdimg_SAVEDATASARC0000')
        self.assertEqual((code, ans['error']), (404, 'no_slot'))        # as for a save that isn't there

    def test_opening_a_save_decrypts_it(self):
        self.download()
        app.decrypts_idle(10)
        name = 'sdimg_SAVEDATASARC0005'
        hold = self.fake.hold = threading.Event()
        code, st = request('POST', '/api/decrypt-slot', {'file': name, 'selectionId': app.STATE['selectionId']})
        self.assertEqual(code, 200)
        self.assertIn(next(s for s in st['slots'] if s['file'] == name)['decrypt'], ('queued', 'running'))
        self.assertTrue(app.request_decrypt(name))                  # asked again meanwhile: still the one job
        hold.set()
        self.assertTrue(app.decrypts_idle(10))
        s = app.slot_by_file(name)
        self.assertIsNotNone(s)
        self.assertNotIn('decrypt', s)
        self.assertEqual(s['subtitle'], 'Mission 0005')
        self.assertTrue(s['draftBase'])     # #517: the internal slot carries the content key; public_state scopes it to draftKey
        self.assertEqual(self.fake.calls.count(name), 1)
        self.assertFalse(app.request_decrypt(name))                 # decrypted: nothing to do

    def test_a_save_that_cant_be_read_moves_to_skipped(self):
        self.download()
        app.decrypts_idle(10)
        name = 'sdimg_SAVEDATASARC0002'
        self.fake.fail[name] = garlic.JobFailed('No saves could be decrypted')
        app.request_decrypt(name)
        app.decrypts_idle(10)
        self.assertIsNone(app.any_slot(name))
        self.assertEqual([(s['file'], s['why']) for s in app.STATE['skipped']], [(name, 'decrypt')])

    def test_a_garlicsaves_problem_leaves_it_to_ask_again(self):
        self.download()
        app.decrypts_idle(10)
        name = 'sdimg_SAVEDATASARC0004'
        self.fake.fail[name] = garlic.Unavailable(503)
        app.request_decrypt(name)
        app.decrypts_idle(10)
        s = app.any_slot(name)
        self.assertEqual((s['decrypt'], s['decryptError']['code']), ('failed', 'garlic_unavailable'))
        self.assertTrue(app.request_decrypt(name))                  # Try again
        app.decrypts_idle(10)
        self.assertIsNotNone(app.slot_by_file(name))

    def test_a_rate_limit_says_when_it_ends(self):
        self.download()
        app.decrypts_idle(10)
        name = 'sdimg_SAVEDATASARC0004'
        self.fake.fail[name] = garlic.RateLimited(429, 600)
        with patch.object(app.G, 'limited_until', time.monotonic() + 600):
            app.request_decrypt(name)
            app.decrypts_idle(10)
        e = app.any_slot(name)['decryptError']
        self.assertEqual(e['code'], 'garlic_rate_limited')
        self.assertAlmostEqual(e['until'], time.time() + 600, delta=5)

    def test_at_most_two_at_a_time_and_an_opened_one_goes_first(self):
        self.download()
        app.decrypts_idle(10)
        hold = self.fake.hold = threading.Event()
        names = ['sdimg_SAVEDATASARC%04d' % i for i in (0, 1, 2, 4)]
        for n in names[:3]:
            app.request_decrypt(n, prefetch=True)
        app.request_decrypt(names[3])                               # opened: before the queued prefetch
        time.sleep(0.2)
        hold.set()
        app.decrypts_idle(10)
        self.assertEqual(self.fake.most, app.DECRYPT_AT_ONCE)
        order = self.fake.calls[-4:]
        self.assertEqual(sorted(order[:2]), names[:2])              # those two were running already
        self.assertEqual(order[2], names[3])

    def test_a_decrypt_for_a_download_no_longer_open_changes_nothing(self):
        self.download()
        app.decrypts_idle(10)
        hold = self.fake.hold = threading.Event()
        app.request_decrypt('sdimg_SAVEDATASARC0006')
        time.sleep(0.1)
        before = [dict(s) for s in app.STATE['slots']]
        with app.LOCK:
            app.STATE['session'] = '/somewhere/else'
        hold.set()
        app.decrypts_idle(10)
        self.assertEqual(next(s for s in app.STATE['slots'] if s['file'] == 'sdimg_SAVEDATASARC0006')['decrypt'], 'running')
        self.assertEqual(len(app.STATE['slots']), len(before))

    def test_the_request_is_checked(self):
        self.download()
        app.decrypts_idle(10)
        self.assertEqual(request('POST', '/api/decrypt-slot', {'file': 'sdimg_SAVEDATASARC0001', 'selectionId': 'x' * 24}),
                         (409, {'error': 'selection_changed', 'detail': ''}))
        self.assertEqual(request('POST', '/api/decrypt-slot', {'file': 'sdimg_SAVEDATA_nope', 'selectionId': app.STATE['selectionId']})[1]['error'],
                         'bad_slot')
        self.assertIn('/api/decrypt-slot', app.NEEDS_SIGNIN)
        with patch.object(app.G, 'key', None):
            self.assertEqual(request('POST', '/api/decrypt-slot', {'file': 'sdimg_SAVEDATASARC0001'})[1]['error'], 'not_signed_in')

    def test_after_a_restart_the_waiting_saves_are_listed_again(self):
        sess = self.download()
        app.decrypts_idle(10)
        ready = sorted(s['file'] for s in app.STATE['slots'] if not s.get('decrypt'))
        with app.LOCK:
            app.STATE.update(session=None, slots=[], skipped=[])
        self.assertTrue(app.restore_session())
        slots = self.slots()
        self.assertEqual(sorted(slots), sorted(FULL))
        self.assertEqual(sorted(n for n, s in slots.items() if not s.get('decrypt')), ready)
        self.assertEqual(app.STATE['session'], str(sess))
        self.assertEqual(self.fake.calls, [AUTO, 'sdimg_SAVEDATASARC0014'])     # a restore decrypts nothing

    def test_the_open_download_is_not_offered_for_decryption_its_saves_go_on_demand(self):
        with patch.object(app, 'job_retry_decrypt'):
            sess = make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                                         accounts=[(44, '22222222', 'Player', 'PPSA01547', FULL)], chosen_entry=44)
        self.assertEqual(app._pending_decrypt()['slotImgs'][0].name in FULL, True)     # nothing decrypted: offered
        write_decrypted_slot(sess / 'dec' / AUTO, AUTO, make_jsav())
        with app.LOCK:                                              # it is the open session: its other saves decrypt on demand
            app.STATE['session'] = str(sess)
        self.assertIsNone(app._pending_decrypt())

    def test_a_partly_decrypted_download_stays_offered_until_every_save_is_done(self):
        # GitHub #213: GarlicSaves stopped part way, so only some of the download's saves decrypted. The download must
        # not count as done once a few decrypted: the Decrypt action is offered until every expected story save has a
        # decrypted copy, so the still-encrypted ones can be finished (and the encrypted originals are never dropped).
        with patch.object(app, 'job_retry_decrypt'):
            sess = make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                                         accounts=[(44, '22222222', 'Player', 'PPSA01547', FULL)], chosen_entry=44)
        self.assertEqual(app.pending_decrypt_public()['decryptedCount'], 0)            # nothing decrypted yet: offered
        write_decrypted_slot(sess / 'dec' / AUTO, AUTO, make_jsav())                   # 1 of 16: still partial
        write_decrypted_slot(sess / 'dec' / 'sdimg_SAVEDATASARC0014', 'sdimg_SAVEDATASARC0014', make_jsav())   # 2 of 16
        pending = app.pending_decrypt_public()
        self.assertIsNotNone(pending)                                                  # still offered, not "already decrypted"
        self.assertEqual((pending['slotCount'], pending['decryptedCount']), (len(FULL), 2))
        for n in FULL:                                                                 # finish the rest: every save decrypted
            write_decrypted_slot(sess / 'dec' / n, n, make_jsav())
        self.assertIsNone(app._pending_decrypt())                                      # only now is there nothing to decrypt
        for n in FULL:                                                                 # the encrypted originals are still on disk
            self.assertTrue((sess / 'lib' / 'Saves' / '22222222' / 'PPSA01547' / n).is_file())

    def test_retrying_a_partly_decrypted_download_lists_every_save_and_decrypts_the_rest(self):
        # The end to end #213 path: a download decrypts the save the page opens and the likely next, leaving the rest
        # still encrypted. After a restart the download is still offered (not "already decrypted"), and the Decrypt
        # action (retry) lists all 16 saves again and takes on the still-encrypted ones without touching the originals.
        sess = self.download()
        app.decrypts_idle(10)
        allow = {s['file'] for s in app.STATE['slots'] if not s.get('decrypt')}
        self.assertTrue(0 < len(allow) < len(FULL))                                    # a genuine partial decrypt
        encrypted = sorted(f.name for f in (sess / 'lib' / 'Saves' / '22222222' / 'PPSA01547').glob('sdimg_*')
                           if app.SLOT_RE.fullmatch(f.name) and f.name not in allow)
        with app.LOCK:                                                                 # a restart: the live session is gone
            app.STATE.update(session=None, slots=[], skipped=[])
        pending = app.pending_decrypt_public()                                         # the Download page offers it again
        self.assertIsNotNone(pending)
        self.assertEqual((pending['slotCount'], pending['decryptedCount']), (len(FULL), len(allow)))
        app.job_retry_decrypt()                                                        # the Decrypt action, no PS5
        app.decrypts_idle(10)
        self.assertEqual(sorted(self.slots()), sorted(FULL))                           # every save is listed again
        self.assertEqual(app.STATE['session'], str(sess))
        for n in encrypted:                                                            # the still-encrypted originals untouched
            self.assertTrue((sess / 'lib' / 'Saves' / '22222222' / 'PPSA01547' / n).is_file())

    def test_the_cloud_and_wardrobe_checks_use_the_decrypted_saves(self):
        self.download()
        app.decrypts_idle(10)
        with patch('cloudcheck.check', return_value={'slots': [], 'totalBytes': 0, 'fullSetBytes': 0}) as check:
            rep = app.cloud_check()
        self.assertEqual(sorted(x[0] for x in check.call_args[0][0]), sorted([AUTO, 'sdimg_SAVEDATASARC0014']))
        self.assertEqual(rep['waiting'], 14)


class SendTime(unittest.TestCase):
    """Encrypt once, at the send-back: what Save edits leaves, and what the send-back does with it."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.sess = Path(td.name) / 'sess'
        self.slot = {'file': 'sdimg_SAVEDATASARC0001', 'inner': 'SARC0001', 'dir': str(self.sess / 'dec' / 'sdimg_SAVEDATASARC0001'),
                     'modified': False, 'changes': [], 'applied': None, 'account': 'a' * 16}
        Path(self.slot['dir']).mkdir(parents=True)
        (Path(self.slot['dir']) / 'SARC0001').write_bytes(b'JSAV')
        self.ctx = [patch.dict(app.STATE, {'session': str(self.sess), 'slots': [self.slot], 'localEdit': False,
                                           'readyToUpload': False}),
                    patch.dict(app.JOB, {'status': 'running', 'log': [], 'crypto': {}}), patch.object(app, 'stage'),
                    patch.object(app.savedit, 'apply', return_value=(b'JSAV edited', [{'what': 'items', 'label': 'x'}]))]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])

    def test_save_edits_runs_the_checks_and_encrypts_nothing(self):
        checked = []
        with patch.object(app, 'prepare_encrypt', side_effect=lambda mod, s: checked.append(mod.name)), \
                patch.object(app, 'encrypt_slot', side_effect=AssertionError('no encrypt at Save edits')):
            for _ in range(3):
                app.job_patch(self.slot['file'], {'items': {}})
        # the local checks run each time, on the copy made beside the folder before it takes its place (1.57.0, #276)
        self.assertEqual(checked, ['.%s.part' % self.slot['file']] * 3)
        self.assertTrue(app.encrypt_pending_path(self.sess, self.slot['file']).is_file())
        self.assertTrue(self.slot['modified'] and app.STATE['readyToUpload'])
        self.assertIs(self.slot['cloudRisk'], False)

    def test_a_layout_the_encrypt_would_refuse_is_said_at_save_edits(self):
        with patch.object(app, 'normalize_allocation', side_effect=app.Fail('enc_bad_layout', 'x')):
            with self.assertRaises(app.Fail) as ctx:
                app.job_patch(self.slot['file'], {'items': {}})
        self.assertEqual(ctx.exception.code, 'enc_bad_layout')
        self.assertFalse(app.encrypt_pending_path(self.sess, self.slot['file']).is_file())

    def test_the_send_back_encrypts_first_and_once(self):
        with patch.object(app, 'prepare_encrypt'):
            app.job_patch(self.slot['file'], {'items': {}})
        app.stage.reset_mock()
        order = []
        user = {'id': '22222222', 'name': 'P'}
        with patch.dict(app.STATE, {'console': CONSOLE, 'user': user, 'title': 'PPSA01547', 'entryId': 44}), \
                patch.object(app, 'encrypt_slot', side_effect=lambda *a, **k: order.append('encrypt') or {'path': Path('x'), 'reused': True}), \
                patch.object(app, 'import_slot', side_effect=lambda *a: order.append('import')), \
                patch.object(app, 'backup_ready', side_effect=lambda *a, **k: order.append('originals' if k.get('originals_only') else 'backup') or bool(k.get('originals_only'))):
            with self.assertRaises(app.Fail) as ctx:                # stopped at the full check, after the encrypt
                app.job_upload()
        self.assertEqual(ctx.exception.code, 'incomplete_backup')
        self.assertEqual(order, ['originals', 'encrypt', 'import', 'backup'])
        self.assertFalse(app.encrypt_pending_path(self.sess, self.slot['file']).is_file())
        self.assertEqual(app.stage.call_args_list[0][0][0], 'encrypting')
        self.assertEqual(app.stage.call_args_list[0][1]['encrypts'], 1)

    def test_nothing_to_encrypt_starts_at_preparing(self):
        user = {'id': '22222222', 'name': 'P'}
        with patch.dict(app.STATE, {'console': CONSOLE, 'user': user, 'title': 'PPSA01547', 'entryId': 44}), \
                patch.object(app, 'encrypt_slot', side_effect=AssertionError('nothing to encrypt')), \
                patch.object(app, 'backup_ready', return_value=False):
            with self.assertRaises(app.Fail):
                app.job_upload()
        self.assertEqual(app.stage.call_args_list[0], (('preparing',), {'encrypts': 0}))

    def test_undo_forgets_the_mark(self):
        with patch.object(app, 'prepare_encrypt'):
            app.job_patch(self.slot['file'], {'items': {}})
        self.assertIn(app.ENCRYPT_PENDING, ''.join(p.name for p in (self.sess / 'mod').iterdir()))
        self.slot['modified'] = True
        with patch.dict(app.STATE, {'user': {'id': '22222222'}, 'title': 'PPSA01547', 'entryId': 44}), \
                patch.object(app, 'backup_ready', return_value=True), patch.object(app, 'run_tool'), \
                patch.object(app, 'transfer_files', return_value=[]):
            app.job_restore(self.slot['file'])
        self.assertFalse(app.encrypt_pending_path(self.sess, self.slot['file']).is_file())


class RestoredWithEditsToEncrypt(unittest.TestCase):
    def test_a_save_edited_before_a_restart_is_still_edited(self):
        from test_recovery import OWNER, TITLE, make_session
        from test_save_times import slot_folder
        name = 'sdimg_SAVEDATASARC0001'
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), patch.dict(app.JOB):
            stamp = time.strftime('%Y%m%d-%H%M%S')
            sess = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / stamp
            make_session(sess)
            slot_folder(sess / 'dec' / name, fields={'SUBTITLE': 'Dirty Work'})
            (sess / 'download-entry.txt').write_text('111', 'utf-8')
            (sess / 'mod').mkdir()
            (sess / 'mod' / (name + '.edits.json')).write_text(json.dumps({'items': {}}), 'utf-8')
            (sess / 'mod' / (name + '.changes.json')).write_text(json.dumps([{'kind': 'stat', 'label': 'x'}]), 'utf-8')
            app.mark_encrypt(sess, {'file': name})
            self.assertTrue(app.restore_session(stamp))
            s = app.slot_by_file(name)
            self.assertTrue(s['modified'])                          # the transfer still holds the original image
            self.assertIs(s['cloudRisk'], False)
            self.assertEqual(s['changes'], [{'kind': 'stat', 'label': 'x'}])
            self.assertTrue(app.STATE['readyToUpload'])


class Limits(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name) / 'garlic-limits.json'
        self.wall, self.mono = [1795000000.0], [500.0]

    def store(self):
        return garlic.LimitStore(self.path, wall=lambda: self.wall[0], mono=lambda: self.mono[0])

    def restart(self, seconds_later):
        """A new Save Garage: wall-clock time moves on, the monotonic clock starts somewhere else."""
        self.wall[0] += seconds_later
        self.mono[0] = 7.0

    def test_kept_across_a_restart(self):
        self.store().put('limited', self.mono[0] + 3600)
        self.restart(600)
        got = self.store().load()
        self.assertAlmostEqual(got['limited'] - self.mono[0], 3000, delta=0.2)
        if os.name != 'nt':                 # Windows has no POSIX file mode (GitHub #280)
            self.assertEqual(oct(self.path.stat().st_mode & 0o777), '0o600')
        self.assertEqual(set(json.loads(self.path.read_text())), {'limited'})   # times only

    def test_one_that_ended_is_gone(self):
        s = self.store()
        s.put('relayPause', self.mono[0] + 120)
        self.restart(121)
        self.assertEqual(self.store().load(), {})
        s.put('queueBusy', self.mono[0] - 1)                        # over: forgotten
        self.assertNotIn('queueBusy', json.loads(self.path.read_text()))

    def test_a_wrong_clock_cant_lock_it_out(self):
        self.store().put('limited', self.mono[0] + 3600)
        self.wall[0] -= 10 * 86400                                  # the clock was set back ten days
        self.mono[0] = 7.0
        got = self.store().load()
        self.assertLessEqual(got['limited'] - self.mono[0], garlic.LimitStore.MAX['limited'])
        self.path.write_text(json.dumps({'limited': 9e18, 'queueBusy': 'soon', 'relayPause': True, 'other': 5}))
        got = self.store().load()
        self.assertEqual(set(got), {'limited'})
        self.assertLessEqual(got['limited'] - self.mono[0], 3600)

    def test_a_file_that_cant_be_read_is_none(self):
        self.path.write_text('{nope')
        self.assertEqual(self.store().load(), {})
        self.path.write_text('[1, 2]')
        self.assertEqual(self.store().load(), {})

    def test_garlicsaves_after_a_restart_during_its_limit_gets_nothing(self):
        # 30 Nov (issue #49): a 429 with Retry-After 3600, then Save Garage restarted and asked again at once
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g.keep_limits(garlic.LimitStore(self.path))
        with self.assertRaises(garlic.RateLimited):
            g._refusal(429, {'retry-after': '3600'}, b'{}')
        g2 = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.assertFalse(g2.limited())
        g2.keep_limits(garlic.LimitStore(self.path))
        self.assertTrue(g2.limited())
        self.assertGreater(g2.limit_left(), 3500)
        fake = FakeGarlicSaves(after(0.0))
        g2._curl = fake
        with self.assertRaises(garlic.RateLimited):
            g2.derive('00' * 16, '11' * 16, timeout=1)
        self.assertEqual(fake.posts, 0)                             # nothing sent

    def test_backup_first_and_the_relay_pause_are_kept_too(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g.keep_limits(garlic.LimitStore(self.path))
        g.set_queue_busy(True, g.OUTAGE_BACKOFF)
        g2 = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g2.keep_limits(garlic.LimitStore(self.path))
        self.assertTrue(g2.queue_busy())
        g2.set_queue_busy(False)
        self.assertNotIn('queueBusy', json.loads(self.path.read_text()))
        lines = []
        with patch.object(garlic.Health, 'KEYS_SLOW', 0.0):
            r = garlic.OracleRelay(g, lines.append, wait=0.01)
            rec = garlic.Derivation()
            rec.sent(); rec.saw(0, 'queued'); rec.end(False)
            for _ in range(r.BUSY_IN_A_ROW):
                r._after(rec, False)
        self.assertTrue(r.paused())
        self.assertIn('relayPause', json.loads(self.path.read_text()))
        r2 = garlic.OracleRelay(g2, wait=30)
        self.assertGreater(r2.paused(), r.PAUSE - 5)

    def test_the_app_keeps_them_in_the_data_folder_from_its_start(self):
        with tempfile.TemporaryDirectory() as d, patch.object(app, 'DATA', Path(d)), \
                patch.object(app.G, 'limits', None), patch.object(app.G, 'limited_until', 0.0), \
                patch.object(app.G, 'queue_busy_until', 0.0), patch.dict(app.JOB, {'log': []}):
            garlic.LimitStore(Path(d) / app.LIMITS_FILE).put('limited', time.monotonic() + 900)
            got = app.keep_limits()
            self.assertEqual(set(got), {'limited'})
            self.assertTrue(app.G.limited())
            self.assertEqual(app.G.limits.path, Path(d) / app.LIMITS_FILE)
            self.assertIn('GarlicSaves rate limit', app.JOB['log'][-1]['m'])
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        main = src[src.index('def main():'):]
        self.assertLess(main.index('keep_limits()'), main.index('ThreadingHTTPServer('))


class OneJobPerDerivation(unittest.TestCase):
    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        scale = patch.multiple(garlic.Garlic, **SCALE)
        scale.start()
        self.addCleanup(scale.stop)

    def derive(self, *plans, hedges=None, timeout=1.5):
        fake = FakeGarlicSaves(*plans)
        self.g._curl = fake
        try:
            out = self.g.derive('00' * 16, '11' * 16, timeout=timeout, hedges=hedges)
        except garlic.GarlicError as e:
            out = e
        return out, fake

    def test_a_slow_worker_gets_no_second_job_when_a_fallback_is_the_hedge(self):
        out, fake = self.derive(lambda t: 'running', after(0.05), hedges=1)
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertEqual(fake.posts, 1)
        out, fake = self.derive(lambda t: 'running', after(0.05))   # without one: as before
        self.assertEqual(fake.posts, 2)

    def test_a_failed_job_gets_no_second_one_either(self):
        out, fake = self.derive(after(0.05, 'failed'), after(0.05), hedges=1)
        self.assertEqual(fake.posts, 1)

    def test_silent_requests_are_still_sent_again(self):
        # PR #173: a request with no answer after ANSWER (5 s) is sent again, SILENT (2) times at most
        out, fake = self.derive('hang', 'hang', after(0.05), hedges=1)
        self.assertIsInstance(out, bytes)
        self.assertEqual(fake.posts, 3)
        out, fake = self.derive(*['hang'] * 12, hedges=1)
        self.assertEqual(fake.posts, 1 + garlic.Garlic.SILENT)
        out, fake = self.derive(*['hang'] * 12)                      # without a fallback: at most 4, as before
        self.assertEqual(fake.posts, garlic.Garlic.SILENT + garlic.Garlic.HEDGES)
        self.assertEqual((garlic.Garlic.ANSWER, garlic.Garlic.SILENT, garlic.Garlic.HEDGES), (SCALE['ANSWER'], 2, 2))

    def test_pr173_numbers_unchanged(self):
        src = (ROOT / 'engine' / 'garlic.py').read_text('utf-8')
        self.assertIn('ANSWER, RESEND_AFTER, SILENT = 5, 0.5, 2', src)
        self.assertIn('HEDGES, HEDGE_AFTER, HEDGE_LAST, RETRY_AFTER = 2, 7, 20, 3', src)

    def test_the_relay_asks_one_job_when_its_fallback_races(self):
        class Fallback:
            SERVICE = 'the worker'
            calls = 0

            def derive(self, c, s, wanted=None):
                Fallback.calls += 1
                return b'L' * 40
        fake = FakeGarlicSaves(lambda t: 'running', lambda t: 'running')
        self.g._curl = fake
        with patch.multiple(garlic.OracleRelay, KEY_HEDGE_AFTER=0.3, TICK=0.01):
            r = garlic.OracleRelay(self.g, wait=30, local=Fallback())
            c = socket.create_connection(('127.0.0.1', r.port), timeout=5)
            c.sendall(b'\0' * 32)
            got = c.recv(40)
            c.close()
        self.assertEqual(got, b'L' * 40)
        time.sleep(0.4)
        self.assertEqual(fake.posts, 1)                             # before 1.56.0: a second job once the first ran 7 s
        self.assertEqual(Fallback.calls, 1)
        fake2 = FakeGarlicSaves(after(0.05))
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g._curl = fake2
        seen = {}
        real = g.derive
        with patch.object(g, 'derive', side_effect=lambda *a, **k: seen.update(k) or real(*a, **k)):
            r = garlic.OracleRelay(g, wait=30)                       # no fallback: GarlicSaves alone, HEDGES as before
            c = socket.create_connection(('127.0.0.1', r.port), timeout=5)
            c.sendall(b'\0' * 32)
            self.assertEqual(len(c.recv(40)), 40)
            c.close()
        self.assertNotIn('hedges', seen)


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    WORDS = ('Decrypting this save…', '{0} save isn’t decrypted yet, so it wasn’t checked.',
             '{0} saves aren’t decrypted yet, so they weren’t checked.', 'Open a save to decrypt it.')

    def test_the_page_says_a_save_is_being_decrypted_and_asks_for_it(self):
        self.assertIn("loading('Decrypting this save…')", self.JS)
        self.assertIn("api('/api/decrypt-slot', {file, selectionId: S.state.selectionId, retry})", self.JS)
        click = self.JS[self.JS.index("    if (a === 'slot') {"):]
        self.assertIn('decryptSlot(S.slot)', click[:click.index('\n')])
        after_edit = self.JS[self.JS.index('  async function afterEdit() {'):]
        self.assertIn('pendingDec(s)) return', after_edit[:300])       # nothing read before it is decrypted

    def test_a_save_decrypted_since_is_the_same_download(self):
        # its revision appears: drafts and the save open stay (the download's signature leaves revisions out)
        sig = self.JS[self.JS.index('  const slotsSig = '):]
        self.assertNotIn('revision', sig[:sig.index('\n')])
        self.assertIn('revsChanged(S.revs, revs)', self.JS)

    def test_send_back_steps(self):
        self.assertIn("upload: ['encrypting', 'preparing',", self.JS)
        self.assertIn("patch: ['patching', 'ready_to_upload']", self.JS)
        self.assertIn("['upload', 'send-prep'].includes(job.kind) && !job.encrypts", self.JS)   # 1.57.0: and the prep (encfirst-157)

    def test_new_words_in_every_language(self):
        for w, js in zip(self.WORDS, ('Decrypting this save…', '1 save isn’t decrypted yet, so it wasn’t checked.',
                                      '${nf.format(r.waiting)} saves aren’t decrypted yet, so they weren’t checked.',
                                      'Open a save to decrypt it.')):
            self.assertIn(js, self.JS)                              # the page's words (the numbers are {0} in the tables)
        for lang in ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr'):
            table = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text('utf-8'))
            for w in self.WORDS:
                self.assertIn(w, table, (lang, w))
                self.assertTrue(table[w].strip(), (lang, w))
                self.assertNotIn(chr(0x2014), table[w])
                self.assertEqual(re.findall(r'\{\d\}', w), re.findall(r'\{\d\}', table[w]), (lang, w))


class KeyService(unittest.TestCase):
    """8 Dec 2026, four players on 1.55.0: a send-back got no keys from a busy GarlicSaves ("no worker free after 30 s"),
    Save Garage then paused its key requests for 120 s, and the PS5 said "can't transfer data" or NW-102254-4, after they
    had deleted their PS5 save as the Send back step says. Now the step checks first, the send-back doesn't start while
    the keys can't come, and the pause is 30 s, one of the PS5's own tries."""

    def setUp(self):
        self.clock = [1000.0]
        self.health = garlic.Health(clock=lambda: self.clock[0])
        self.ctx = [patch.object(app, 'LOCAL_WORKER', None), patch.dict(app.RELAY, {'r': None}),
                    patch.object(app.G, 'health', self.health), patch.object(app.G, 'limited_until', 0.0)]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])

    def test_ready_when_nothing_is_known_against_it(self):
        self.assertEqual(app.key_service_state(), {'ready': True, 'why': None, 'seconds': None})

    def test_the_pause_with_the_time_left(self):
        class Relay:
            def paused(self):
                return 86.2
        with patch.dict(app.RELAY, {'r': Relay()}):
            self.assertEqual(app.key_service_state(), {'ready': False, 'why': 'paused', 'seconds': 87})

    def test_a_rate_limit(self):
        with patch.object(app.G, 'limited_until', time.monotonic() + 600):
            st = app.key_service_state()
        self.assertEqual((st['ready'], st['why']), (False, 'limited'))
        self.assertAlmostEqual(st['seconds'], 600, delta=2)

    def test_busy_on_the_last_key_request_for_a_few_minutes(self):
        self.health.keys(30.0, in_time=False)                       # "no worker free after 30 s"
        self.assertEqual(app.key_service_state()['why'], 'busy')
        self.clock[0] += app.KEY_BUSY_RECENT + 1
        self.assertTrue(app.key_service_state()['ready'])
        self.health.keys(30.0, in_time=False)
        self.health.keys(2.0, in_time=True)                         # keys in time since: ready
        self.assertTrue(app.key_service_state()['ready'])

    def test_ready_when_the_keys_can_come_from_elsewhere(self):
        self.health.keys(30.0, in_time=False)
        # 1.56.0 (poolclient): a key fallback (own worker, pool or maintainer relay) is now a KEY_CHAIN member, and
        # key_fallback_ready() says whether any member's gate is open; key_service_state reads it
        with patch.object(app, 'key_fallback_ready', return_value=True):
            self.assertTrue(app.key_service_state()['ready'])
        with patch.object(app, 'key_fallback_ready', return_value=False):
            self.assertFalse(app.key_service_state()['ready'])

    def test_the_check_asks_whether_garlicsaves_answers_only_when_nothing_else_says_no(self):
        with patch.object(app.G, 'reachable', return_value=False) as reach:
            self.assertEqual(app.key_service_check(), {'ready': False, 'why': 'unreachable', 'seconds': None})
            self.health.keys(30.0, in_time=False)
            self.assertEqual(app.key_service_check()['why'], 'busy')
        self.assertEqual(reach.call_count, 1)
        with patch.object(app.G, 'reachable', return_value=True):
            self.clock[0] += 1000
            code, ans = request('GET', '/api/key-check')
        self.assertEqual((code, ans), (200, {'ready': True, 'why': None, 'seconds': None}))

    def test_the_page_gets_it_with_the_state(self):
        self.health.keys(30.0, in_time=False)
        with patch.object(app, 'same_subnet', return_value=True):
            self.assertEqual(app.public_state()['keyService']['why'], 'busy')

    def test_no_send_back_starts_while_the_keys_cant_come(self):
        # with waiting in GarlicSaves' queue off; with it on, the send-back waits before its PS5 step instead (1.60.0,
        # key_gate_wait, tests/test_sendkeys_160.py)
        self.health.keys(30.0, in_time=False)
        with tempfile.TemporaryDirectory() as d, patch.dict(app.STATE, {'console': CONSOLE, 'session': d, 'slots': []}), \
                patch.object(app.G, 'queue_wait', 0), \
                patch.dict(app.JOB, {'log': []}), patch.object(app, 'stage') as stage, \
                patch.object(app, 'encrypt_pending', side_effect=AssertionError('nothing encrypted')), \
                patch.object(app, 'spawn', side_effect=AssertionError('nothing sent')):
            with self.assertRaises(app.Fail) as ctx:
                app.job_upload()
        self.assertEqual((ctx.exception.code, ctx.exception.detail), ('key_service_busy', 'busy'))
        stage.assert_not_called()

    def test_the_pause_is_one_ps5_try_and_pr173_stays(self):
        self.assertEqual((garlic.OracleRelay.BUSY_IN_A_ROW, garlic.OracleRelay.PAUSE), (2, 30))
        self.assertLessEqual(garlic.OracleRelay.PAUSE, app.KEY_WAIT)       # the PS5's next try is asked
        self.assertEqual(garlic.LimitStore.MAX['relayPause'], garlic.OracleRelay.PAUSE)
        self.assertEqual(garlic.Garlic.SILENT + garlic.Garlic.HEDGES, 4)


class KeyPage(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    WORDS = ('GarlicSaves is busy right now', 'Don’t delete your PS5 save yet. Try again in a few minutes.',
             'Don’t delete your PS5 save yet.', 'Try again in a few minutes.', 'Your edits are safe in Save Garage.',
             'Save Garage asks GarlicSaves again in {0} s.', 'Save Garage asks GarlicSaves again in {0} min {1} s.',
             'Checking GarlicSaves…', 'Wait a few minutes.',
             # 03-smart-line.md: the send-back not started, in the clearer words (busy, not down; nothing was sent)
             'GarlicSaves is too busy to give transfer keys right now, so Save Garage didn’t start the send-back and nothing was sent. Keep the save on your PS5 for now: your edits are safe in Save Garage.')

    def test_the_send_back_step_checks_before_it_says_to_delete(self):
        view = self.JS[self.JS.index('  function viewSend() {'):]
        view = view[:view.index('\n  }\n')]
        at_delete = view.index("'Delete the GTA VI save on the PS5.'")
        self.assertIn('keyBlock(st) || !S.keyCheck?.done', view[:at_delete])     # nothing about deleting until checked
        self.assertIn("api('/api/key-check')", self.JS)
        self.assertIn("data-act=\"upload\" ${sendReady(st) ? '' : 'disabled'}", view)   # Send stays off while the keys can't come
        self.assertIn("S.sendSafe && !running() && !keyBlock(st);", self.JS)   # (sendReady, 1.57.0: also the safety notice ticked)
        self.assertIn('keyBusyCard(keyBlock(st), true)', view)                # the pause during a send-back, with its time

    def test_words_in_every_language(self):
        for lang in ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr'):
            table = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text('utf-8'))
            for w in self.WORDS:
                self.assertIn(w, table, (lang, w))
                self.assertNotIn(chr(0x2014), table[w])
                self.assertEqual(sorted(re.findall(r'\{\d\}', w)), sorted(re.findall(r'\{\d\}', table[w])), (lang, w))
        for w in self.WORDS[:3] + self.WORDS[4:5] + self.WORDS[7:]:
            self.assertIn(w, self.JS)
        self.assertNotIn('backup', self.JS[self.JS.index('  function keyBusyCard('):self.JS.index('  function viewSend() {')])


if __name__ == '__main__':
    unittest.main()
