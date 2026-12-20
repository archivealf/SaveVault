import email.message
import io
import json
import os
import sqlite3
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # test_jsav_padding.py, when run on its own
import app

CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}
OWNER, TITLE, SLOT = '1447854c', 'PPSA01547', 'sdimg_SAVEDATASARC0001'


def make_session(sess, image=bytes(64)):
    """The files restore_session and job_recover read from a download: its transfer data, one story save in the library,
    its decrypted folder and its original."""
    saves = sess / 'lib' / 'Saves' / OWNER / TITLE
    saves.mkdir(parents=True)
    (saves / SLOT).write_bytes(image)
    (sess / 'lib' / 'Transfer-Metadata').mkdir()
    db = sqlite3.connect(str(sess / 'lib' / 'Transfer-Metadata' / 'metadata.db'))
    db.execute('CREATE TABLE dir_entry_info_tbl (id INTEGER, path TEXT)')
    db.execute('CREATE TABLE user_info_tbl (user_id INTEGER, user_name TEXT, login_id TEXT, online_id TEXT)')
    db.execute('INSERT INTO dir_entry_info_tbl VALUES (111, ?)', ('/user/home/%s/savedata_prospero/%s/' % (OWNER, TITLE),))
    db.execute('INSERT INTO user_info_tbl VALUES (?, ?, ?, ?)', (int(OWNER, 16), 'Player', '', ''))
    db.commit()
    db.close()
    (sess / 'dec' / SLOT).mkdir(parents=True)
    (sess / 'dec' / SLOT / 'SARC0001').write_bytes(b'JSAV')
    (sess / 'orig').mkdir()
    (sess / 'orig' / SLOT).write_bytes(image)


def recovery_file(sections=(b'{}',), ids=None, after=b''):
    """A decrypted save's layout: the JSAV index, the sections (JSON texts; hashes 1, 2, ... unless given), the tail,
    then after."""
    ids = ids or range(1, len(sections) + 1)
    at, index = 16 + 20 * len(sections), b''
    for key, text in zip(ids, sections):
        index += struct.pack('<IIIII', key, 0, 0, at, len(text))
        at += len(text)
    return struct.pack('<4sIII', b'JSAV', 3, len(sections), 0) + index + b''.join(sections) + b']\r\n}' + after


def make_copy(session, name, created=None, mtime=None):
    """A recovery copy of session (a download), made at created (Unix time; None: a copy without the time)."""
    copy = session / 'recoveries' / name
    make_session(copy)
    (copy / 'before-recovery').mkdir()
    (copy / 'before-recovery' / SLOT).write_bytes(b'old')
    source = {'from': 'f' * 24, 'slot': SLOT}
    if created is not None:
        source['created'] = created
    (copy / 'recovery-source.json').write_text(json.dumps(source))
    if mtime is not None:
        os.utime(copy, (mtime, mtime))
    return copy


def stamp(seconds_ago):
    return time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() - seconds_ago))


def can_symlink():
    """Whether this system lets the tests make a symbolic link (Windows only with Developer Mode or as an administrator)."""
    if os.name != 'nt':
        return True
    with tempfile.TemporaryDirectory() as d:
        try:
            os.symlink(d, os.path.join(d, 'link'), target_is_directory=True)
            return True
        except OSError:
            return False


class RecoveryTests(unittest.TestCase):
    def test_offline_picker_lists_complete_sessions_and_supported_slot_names(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)):
            sessions = app.DATA / 'consoles/0123456789AB/sessions'
            session = sessions / '20261125-175836'
            (sessions / '20261126-120000/dec').mkdir(parents=True)
            (session / 'orig').mkdir(parents=True)
            for name in ('SARC0004', 'SARC12345', 'memory.dat'):
                dirname = 'sdimg_sce_sdmemory' if name == 'memory.dat' else 'sdimg_SAVEDATA' + name
                slot = session / 'dec' / dirname
                slot.mkdir(parents=True)
                (slot / name).touch()
            self.assertEqual(app.offline_backups(), {'0123456789AB/20261125-175836': session})
            self.assertEqual(app.backup_slots(session), {'SARC0004': '', 'memory.dat': ''})

    def test_offline_endpoints_remain_private_with_lan_enabled(self):
        from types import SimpleNamespace
        import ipaddress
        request = SimpleNamespace(client_address=('192.0.2.2', 9999), headers={'Host': 'localhost'})
        with patch.object(app, 'ALLOW_NETS', [ipaddress.ip_network('0.0.0.0/0')]):
            for path in ('/api/local-file', '/api/local-open?name=SARC0004', '/api/open-history',
                         '/api/offline-backups', '/api/open-backup-slot', '/api/recover-slot'):
                request.path = path
                self.assertFalse(app.H._local_only(request))
            request.path = '/api/state'
            self.assertTrue(app.H._local_only(request))
            request.path = '/api/offline-backups'
            request.client_address = ('127.0.0.1', 9999)
            self.assertTrue(app.H._local_only(request))

    def test_recovery_keeps_the_source_download_date(self):
        original = Path('sessions/20261125-175836')
        recovery = original / 'recoveries/1234'
        self.assertEqual(app.source_snapshot(original), original)
        self.assertEqual(app.source_snapshot(recovery), original)

    def test_reject_truncation_bad_sections_and_version(self):
        ids = (app.money.SEC_INV, app.money.SEC_STAT, app.money.SEC_LEDGER)
        offset = 16 + 20 * len(ids)
        header = struct.pack('<4sIII', b'JSAV', 3, 3, 0)
        index = b''.join(struct.pack('<IIIII', key, 0, 0, offset + 2*i, 2) for i, key in enumerate(ids))
        good = header + index + b'{}{}{}' + b']\r\n}'
        duplicate = bytearray(good)
        struct.pack_into('<I', duplicate, 36, ids[0])
        overlap = bytearray(good)
        struct.pack_into('<I', overlap, 48, offset)
        with patch.object(app.money, 'scan'):
            app.validate_recovery(good, good)
            app.validate_recovery(good + bytes(5137), good)     # zero bytes only, as many as the GarlicSaves website pads
            for bad in (good[:-1], good[:20], good + b'junk', good + bytes(5137) + b'\x01', good + bytes(18) + b'junk', good.replace(b'{}', b'!!'), duplicate, overlap,
                        good[:4] + b'XXXX' + good[8:]):
                with self.subTest(length=len(bad)), self.assertRaises(app.Fail) as failure:
                    app.validate_recovery(bytes(bad), good)
                self.assertEqual(failure.exception.code, 'invalid_recovery_file')

    def test_legacy_edited_backup_and_manifest_sidecar(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Path(folder)
            live = session / 'lib/Saves/user/title'
            orig = session / 'orig'
            meta = session / 'lib/Transfer-Metadata'
            for path in (live, orig, meta):
                path.mkdir(parents=True)
            slot, side = 'sdimg_SAVEDATASARC0000', 'sce_bu_info.bin'
            (orig / slot).write_bytes(b'old')
            (live / slot).write_bytes(b'new')
            (live / side).write_bytes(b'side')
            files = [{'file': p.name, 'size': p.stat().st_size, 'sha256': app.backup_digest(p)}
                     for p in live.iterdir()]
            (meta / 'manifest.json').write_text(json.dumps({'4': {'files': files}}))
            def ready(**opts):
                return app.backup_ready(session, 'user', 'title', 4, **opts)
            self.assertTrue(ready())
            self.assertEqual((orig / side).read_bytes(), b'side')
            hashes = orig / 'hashes.json'
            hashes.write_text(json.dumps({slot: app.backup_digest(orig / slot)}))
            self.assertTrue(ready())
            (live / slot).write_bytes(b'bad')
            self.assertFalse(ready())
            self.assertTrue(ready(originals_only=True))
            (orig / slot).write_bytes(b'bad')
            self.assertFalse(ready(originals_only=True))

    def test_recovery_picker_only_accepts_indexed_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / '20261125-175836'
            copy = original / 'recoveries' / ('a' * 24)
            (copy / 'before-recovery').mkdir(parents=True)
            (copy / 'lib').mkdir()
            history = {original.name: original}
            self.assertEqual(app.resolve_recovery(app.recovery_key(copy), history), copy)
            self.assertIsNone(app.resolve_recovery(original.name + '/../../other', history))
            self.assertIsNone(app.resolve_recovery(original.name + '/' + 'b' * 24, history))

    def test_preflight_checks_hidden_files_and_original_sizes(self):
        with tempfile.TemporaryDirectory() as folder:
            sess = Path(folder)
            live = sess / 'lib/Saves/user/title'
            meta = sess / 'lib/Transfer-Metadata'
            orig = sess / 'orig'
            for path in (live, meta, orig):
                path.mkdir(parents=True)
            names = ('sdimg_SAVEDATASARC0000', 'sdimg_SAVEDATAPlayer')
            for name in names:
                (live / name).write_bytes(b'abc')
                (orig / name).write_bytes(b'abc')
            records = [{'file': name, 'size': 3, 'sha256': app.backup_digest(live / name)} for name in names]
            (meta / 'manifest.json').write_text(json.dumps({'4': {'files': records}}))
            def ready():
                return app.backup_ready(sess, 'user', 'title', 4)
            self.assertTrue(ready())
            (orig / names[1]).write_bytes(b'x')
            self.assertFalse(ready())
            (orig / 'sizes.json').write_text(json.dumps({names[0]: 3, names[1]: 1}))
            self.assertFalse(ready())
            (orig / 'hashes.json').write_text(json.dumps({name: app.backup_digest(orig / name) for name in names}))
            self.assertTrue(ready())
            with patch.object(app, 'poll_digest', return_value=records[0]['sha256']):
                (live / names[1]).write_bytes(b'bad')
                self.assertFalse(ready())
            self.assertFalse(ready())
            (live / names[1]).unlink()
            self.assertFalse(ready())

    def test_a_local_file_has_no_reused_download_and_closing_it_brings_it_back(self):
        # pull request #33's note ("used an earlier download again") belongs to the download, not to a file opened offline
        summary = {'localGroup': True, 'sourceDate': '20261128-120000', 'decrypted': 0, 'total': 2}
        slot = {'file': 'sdimg_SAVEDATASARC0001', 'inner': 'SARC0001'}
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'reuseSummary': summary, 'localEdit': False, 'selectionId': 'a'}), \
                patch.dict(app.JOB, {'status': 'idle'}), patch.object(app, 'validate_recovery'), \
                patch.object(app, 'read_slot', return_value=slot):
            app.open_decrypted('SARC0001', b'JSAV')
            self.assertTrue(app.STATE['localEdit'])
            self.assertIsNone(app.STATE['reuseSummary'])
            app.close_decrypted(app.STATE['selectionId'])
            self.assertEqual(app.STATE['reuseSummary'], summary)


class RecoveryWindowTests(unittest.TestCase):
    """After a restart the recovery in use comes back as a download does: within RESTORE_HOURS (6) of when it was made,
    not once it was sent back, and not from a download used again (pull request #33). One the player picks opens
    whatever its age."""
    HOUR = 3600

    def restored(self, download_age, made, picked=False, sent=False):
        """What restore_session picks up: 'recovery', 'download' or None."""
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), patch.dict(app.JOB), \
                patch.object(app, 'damaged', return_value=None), \
                patch.object(app, 'read_slot', side_effect=lambda name, top: {'file': name, 'inner': 'SARC0001', 'dir': str(top)}):
            console = Path(folder) / 'consoles' / CONSOLE['hostId']
            session = console / 'sessions' / stamp(download_age)
            make_session(session)
            copy = make_copy(session, 'a' * 24, made)
            (console / 'active-recovery.txt').write_text(app.recovery_key(copy))
            if sent:
                (session / 'uploaded').touch()
            app.restore_session(app.recovery_key(copy) if picked else None)
            return {str(copy): 'recovery', str(session): 'download'}.get(app.STATE['session'])

    def test_a_recovery_comes_back_within_six_hours_of_when_it_was_made(self):
        self.assertEqual(self.restored(3 * self.HOUR, time.time() - self.HOUR), 'recovery')
        # made from an older download (opened from the list of earlier downloads): the window starts at the recovery
        self.assertEqual(self.restored(30 * self.HOUR, time.time() - self.HOUR), 'recovery')

    def test_an_old_recovery_does_not_come_back(self):
        self.assertIsNone(self.restored(30 * self.HOUR, time.time() - 7 * self.HOUR))
        # nor one made later than now (a clock that went back); the latest download decides instead
        self.assertEqual(self.restored(self.HOUR, time.time() + self.HOUR), 'download')
        self.assertEqual(self.restored(self.HOUR, time.time() - 7 * self.HOUR), 'download')

    def test_a_recovery_sent_back_does_not_come_back(self):
        self.assertIsNone(self.restored(self.HOUR, time.time() - 60, sent=True))

    def test_a_recovery_the_player_picks_opens_whatever_its_age(self):
        self.assertEqual(self.restored(30 * self.HOUR, time.time() - 29 * self.HOUR, picked=True), 'recovery')

    def test_the_last_console_never_reopens_a_download_sent_back_or_too_old(self):
        # /api/console/last (Send to PS5, pull request #87) picks up a download only as the restore after a restart
        # does: one sent back since, or older than RESTORE_HOURS, stays closed until the player opens it from the list
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': None, 'session': None, 'slots': [], 'localEdit': False}), patch.dict(app.JOB), \
                patch.object(app, 'damaged', return_value=None), patch.object(app, 'refresh_paired'), \
                patch.object(app, 'probe_host', return_value=dict(CONSOLE)), patch.object(app, 'sweep_recoveries'), \
                patch.object(app, 'read_slot', side_effect=lambda name, top: {'file': name, 'inner': 'SARC0001', 'dir': str(top)}):
            console = Path(folder) / 'consoles' / CONSOLE['hostId']
            make_session(console / 'sessions' / stamp(48 * self.HOUR))
            sent = console / 'sessions' / stamp(self.HOUR)
            make_session(sent)
            (sent / 'uploaded').touch()
            (Path(folder) / 'last_console.json').write_text(json.dumps({'host': CONSOLE['host']}), 'utf-8')
            status, body = post('/api/console/last', {})
            self.assertEqual((status, body['found']), (200, True))
            self.assertIsNone(app.STATE['session'])
            (sent / 'uploaded').unlink()                # a fresh download that wasn't sent back opens by itself
            status, body = post('/api/console/last', {})
            self.assertEqual(app.STATE['session'], str(sent))

    def test_the_recovered_copy_date_and_the_order_come_from_when_each_was_made(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Path(folder) / stamp(60)
            make_session(session)
            now = time.time()
            # the folders' times run the other way round: sending a recovery back changes its folder
            a = make_copy(session, 'a' * 24, now - 100, mtime=now - 3000)
            b = make_copy(session, 'b' * 24, now - 200, mtime=now - 2000)
            c = make_copy(session, 'c' * 24, None, mtime=now - 1000)      # no time kept: its folder's
            self.assertEqual(app.recovery_made(a), now - 100)
            self.assertAlmostEqual(app.recovery_made(c), now - 1000, delta=1)
            self.assertEqual(app.recovery_copies(session), [a, b, c])

    def test_a_recovery_keeps_when_it_was_made_and_the_three_latest(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), patch.dict(app.JOB), \
                patch.dict(app.STATE):
            session = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / stamp(60)
            make_session(session)
            now = time.time()
            old = [make_copy(session, c * 24, now - age, mtime=now - 9000 + age) for c, age in (('a', 100), ('b', 200), ('c', 300))]
            slot = {'file': SLOT, 'inner': 'SARC0001', 'dir': str(session / 'dec' / SLOT), 'modified': False}
            app.STATE.update(console=CONSOLE, session=str(session), selectionId='s' * 24, user={'id': OWNER, 'name': 'Player'},
                             title=TITLE, entryId=111, slots=[slot], localEdit=False)
            (session.parent / '.recovery-cutoff' / 'session').mkdir(parents=True)     # left by a recovery cut short

            def packaged(dest, recovered, folder):          # stands in for GarlicSaves' encrypt and the import
                image = dest / 'lib' / 'Saves' / OWNER / TITLE / SLOT
                image.write_bytes(b'recovered')
                return image
            with patch.object(app, 'validate_recovery'), patch.object(app, 'backup_ready', return_value=True), \
                    patch.object(app, 'read_slot', side_effect=lambda name, top: dict(slot, dir=str(top))), \
                    patch.object(app, 'encrypt_and_import', side_effect=packaged), patch.object(app, 'stage'), \
                    patch.object(app, 'log'):
                t0 = time.time()
                app.job_recover(SLOT, 's' * 24, recovery_file())
            new = Path(app.STATE['session'])
            made = json.loads((new / 'recovery-source.json').read_text())['created']
            self.assertTrue(t0 - 1 <= made <= time.time())
            # the oldest by when it was made goes, though its folder changed last
            self.assertEqual(app.recovery_copies(session), [new, old[0], old[1]])
            self.assertFalse(old[2].exists())
            self.assertEqual([p.name for p in session.parent.iterdir()], [session.name])      # no working copy is left

    def test_what_a_recovery_cut_short_left_goes(self):
        with tempfile.TemporaryDirectory() as folder:
            sessions, name = Path(folder), stamp(60)
            make_session(sessions / name)
            left = sessions / '.recovery-k2j3h4' / 'session' / 'lib'
            left.mkdir(parents=True)
            (left / SLOT).write_bytes(bytes(64))
            (sessions / '.recovery-note').write_text('a file, not a working copy')
            app.sweep_recoveries(sessions)
            self.assertEqual(sorted(p.name for p in sessions.iterdir()), ['.recovery-note', name])
            app.sweep_recoveries(sessions / 'none')         # a console without downloads yet


class RecoveredFileTests(unittest.TestCase):
    """What job_recover puts into a download's save: the file with the zero bytes the game writes after the JSON
    (money.jsav_padding, pull request #42) in place of its own, and the Autosave's limit counts them."""

    IDS = (app.money.SEC_INV, app.money.SEC_STAT, app.money.SEC_LEDGER)

    def recover(self, data, slot_file=SLOT, inner='SARC0001'):
        """job_recover of data into a download's save, with the real file checks: what went into the save, or the
        Fail."""
        written, image = [], bytes(max(4096, len(data)))           # the save's image, which the file must fit
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), patch.dict(app.JOB), \
                patch.dict(app.STATE):
            session = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / stamp(60)
            make_session(session, image=image)
            (session / 'orig' / slot_file).write_bytes(image)
            (session / 'dec' / slot_file).mkdir(parents=True, exist_ok=True)
            # the save's own file, as the game wrote it: another save than the one recovered
            (session / 'dec' / slot_file / inner).write_bytes(recovery_file((b'{}', b'{}', b'{}'), self.IDS, bytes(10)))
            slot = {'file': slot_file, 'inner': inner, 'dir': str(session / 'dec' / slot_file), 'modified': False}
            app.STATE.update(console=CONSOLE, session=str(session), selectionId='s' * 24, title=TITLE, entryId=111,
                             user={'id': OWNER, 'name': 'Player'}, slots=[slot], localEdit=False)

            def packaged(mod, recovered):           # 1.56.0: the save's folder, to be encrypted at the send-back
                written.append((mod / inner).read_bytes())
            with patch.object(app.money, 'scan'), patch.object(app, 'backup_ready', return_value=True), \
                    patch.object(app, 'read_slot', side_effect=lambda name, top: dict(slot, dir=str(top))), \
                    patch.object(app, 'prepare_encrypt', side_effect=packaged), patch.object(app, 'stage'), \
                    patch.object(app, 'log'):
                try:
                    app.job_recover(slot_file, 's' * 24, data)
                except app.Fail as failure:
                    return failure
        return written[0]

    def test_a_recovered_file_goes_in_with_the_game_padding(self):
        # the JSON ends on a 16-byte boundary, one byte before one, two before; no zero byte after it (as a file saved
        # on this computer had when its JSON ended on a boundary), one, or the game's own; validate_recovery takes each
        for spaces, zeros in ((10, 16), (9, 17), (8, 2)):
            data = recovery_file((b'{}', b'{}', b'{' + b' ' * spaces + b'}'), self.IDS)
            with self.subTest(spaces=spaces):
                self.assertEqual(self.recover(data), data + bytes(zeros))
                self.assertEqual(self.recover(data + bytes(zeros)), data + bytes(zeros))
                self.assertEqual(self.recover(data + bytes(1)), data + bytes(zeros))

    def test_a_shorter_save_of_a_download_goes_into_another_save(self):
        # A PS5 download's save edited to be shorter keeps its old length (money._rebuild's minimum), so 18 zero bytes
        # followed its JSON here, and exported as ps5-file it was refused by recover-slot (invalid_recovery_file).
        from test_jsav_padding import money_save
        b = money_save(0)
        b += app.money.jsav_padding(len(b))                                # as the game wrote it: 16 zero bytes
        cash = next(i for i in app.money.scan(b)['items'] if i['kind'] == 'cash')
        edit = {'money': [{'inv': cash['inv'], 'idx': cash['idx'], 'kind': 'cash', 'value': cash['value'],
                           'newValue': cash['value'] // 100}]}             # two digits fewer
        name = 'sdimg_SAVEDATASARC0003'
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.JOB, {'status': 'idle'}), patch.dict(app.STATE), \
                patch.object(app, 'encrypt_and_import'), patch.object(app, 'stage'), patch.object(app, 'log'):
            session = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / stamp(60)
            (session / 'dec' / name).mkdir(parents=True)
            (session / 'dec' / name / 'SARC0003').write_bytes(b)
            slot = {'file': name, 'inner': 'SARC0003', 'dir': str(session / 'dec' / name), 'modified': False}
            app.STATE.update(session=str(session), slots=[slot], localEdit=False)
            app.job_patch(name, edit)                                       # the download's save, edited
            edited = (session / 'mod' / name / 'SARC0003').read_bytes()
            out = app.platform_export({'target': 'ps5-file', 'file': name})
            data = (Path(folder) / 'platform' / 'exports' / out['id'] / 'file').read_bytes()
        end = len(edited.rstrip(b'\0'))
        self.assertEqual((len(edited), len(edited) - end), (len(b), 18))
        self.assertEqual((out['name'], data), ('SARC0003', edited[:end] + app.money.jsav_padding(end)))
        self.assertEqual(self.recover(data), data)                          # taken, and the save gets it as exported

    def test_the_autosave_limit_counts_the_padding(self):
        data = recovery_file((b'{}', b'{}', b'{' + b' ' * 10 + b'}'), self.IDS)          # 96 bytes, then 16 zero bytes
        with patch.object(app.savedit, 'AUTOSAVE_MAX', len(data) + 15):
            failure = self.recover(data, app.savedit.AUTOSAVE_FILE, 'memory.dat')
        self.assertIsInstance(failure, app.Fail)
        self.assertEqual((failure.code, failure.detail), ('save_autosave_too_big', '112 bytes, at most 111'))
        with patch.object(app.savedit, 'AUTOSAVE_MAX', len(data) + 16):
            self.assertEqual(self.recover(data, app.savedit.AUTOSAVE_FILE, 'memory.dat'), data + bytes(16))

    def test_a_larger_encrypted_image_from_garlicsaves_is_accepted(self):
        # GarlicSaves can pack an 8 MiB manual save into a ~10.2 MiB PFS image (still well within MAX_RECOVERY); one
        # past the bigger of the downloaded image and MAX_RECOVERY is refused, at the send-back since 1.56.0.
        data = recovery_file((b'{}', b'{}', b'{ }'), self.IDS)          # not the save's own file: it goes in
        orig_image = bytes(8192)
        larger_out = bytes(16384)
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), patch.dict(app.JOB), \
                patch.dict(app.STATE):
            session = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / stamp(60)
            make_session(session, image=orig_image)
            (session / 'orig' / SLOT).write_bytes(orig_image)
            (session / 'dec' / SLOT).mkdir(parents=True, exist_ok=True)
            (session / 'dec' / SLOT / 'SARC0001').write_bytes(recovery_file((b'{}', b'{}', b'{}'), self.IDS, bytes(10)))
            slot = {'file': SLOT, 'inner': 'SARC0001', 'dir': str(session / 'dec' / SLOT), 'modified': False}
            app.STATE.update(console=CONSOLE, session=str(session), selectionId='s' * 24, title=TITLE, entryId=111,
                             user={'id': OWNER, 'name': 'Player'}, slots=[slot], localEdit=False)

            with patch.object(app.money, 'scan'), patch.object(app, 'backup_ready', return_value=True), \
                    patch.object(app, 'read_slot', side_effect=lambda name, top: dict(slot, dir=str(top))), \
                    patch.object(app, 'prepare_encrypt'), patch.object(app, 'stage'), patch.object(app, 'log'), \
                    patch.object(app, 'MAX_RECOVERY', 20000):
                app.job_recover(SLOT, 's' * 24, data)
                self.assertTrue(app.STATE['readyToUpload'])
                # 1.56.0: encrypted at the send-back, where the recovered save's image keeps its sanity limit
                final = Path(app.STATE['session'])
                self.assertTrue(app.encrypt_pending_path(final, SLOT).is_file())
                out, imported = Path(folder) / 'image', []
                for size, ok in ((len(larger_out), True), (20001, False)):     # 20001: past max(8192, MAX_RECOVERY)
                    out.write_bytes(bytes(size))
                    app.mark_encrypt(final, {'file': SLOT})
                    with patch.object(app, 'encrypt_slot', return_value={'path': out, 'reused': True}), \
                            patch.object(app, 'import_slot', side_effect=lambda s, sl, enc: imported.append(sl['file'])):
                        if ok:
                            self.assertEqual(app.encrypt_pending(final), 1)
                        else:
                            with self.assertRaises(app.Fail) as ctx:
                                app.encrypt_pending(final)
                            self.assertEqual(ctx.exception.code, 'recovery_import_failed')
                self.assertEqual(imported, [SLOT])


class DownloadTests(unittest.TestCase):
    def test_a_download_that_saved_no_files_ends_as_download_failed(self):
        # the PS5 listed the save but sent none of its files: no save folder at all, which transfer_files can't list
        entry = {'owner': OWNER, 'title': TITLE, 'id': 111}
        tried = {'entries': [entry], 'users': [], 'nosave': False, 'err': None, 'files': 0, 'chosen': None, 'stage': 'downloading'}
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'paired': True}), patch.dict(app.JOB), \
                patch.object(app.G, 'reachable', return_value=True), patch.object(app, 'relay'), \
                patch.object(app, 'download_try', return_value=tried):
            with self.assertRaises(app.Fail) as failure:
                app.job_download()
        self.assertEqual((failure.exception.code, failure.exception.detail), ('download_failed', 'no files'))


def post(path, body=None):
    """POST to the app's request handler, without a server, from this computer: (HTTP status, answer)."""
    data = json.dumps(body or {}).encode()
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'POST', 'HTTP/1.1'
    h.requestline = 'POST %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'], h.headers['Content-Type'], h.headers['Content-Length'] = 'localhost', 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    h.do_POST()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class StaleSelectionTests(unittest.TestCase):
    """A page whose view of what is open is out of date (another tab, a restart) gets selection_changed, and one that asks
    for a save that isn't there bad_slot, each with its own message, instead of no_session ("No save downloaded yet")."""
    OPEN = {'console': CONSOLE, 'session': '/nowhere', 'selectionId': 'a' * 24, 'slots': [], 'localEdit': False}

    def test_a_save_from_a_page_that_is_out_of_date(self):
        with patch.dict(app.STATE, self.OPEN):
            self.assertEqual(post('/api/patch', {'slot': SLOT, 'selectionId': 'b' * 24}), (409, {'error': 'selection_changed', 'detail': ''}))
            self.assertEqual(post('/api/local-close', {'selectionId': 'a' * 24})[1]['error'], 'selection_changed')
            app.STATE.update(localEdit=True)
            self.assertEqual(post('/api/restore', {'selectionId': 'b' * 24})[1]['error'], 'selection_changed')
            self.assertEqual(post('/api/upload', {})[1]['error'], 'selection_changed')

    def test_the_footer_still_checks_for_updates_while_a_file_is_open_on_its_own(self):
        with patch.dict(app.STATE, self.OPEN, localEdit=True), patch.object(app.UPDATER, 'check_now') as check:
            status, answer = post('/api/update/check')
        self.assertEqual(status, 200)
        self.assertIn('status', answer)
        check.assert_called_once()

    def test_a_save_that_is_not_there_any_more(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), patch.dict(app.STATE, self.OPEN):
            self.assertEqual(post('/api/open-backup-slot', {'backup': CONSOLE['hostId'] + '/' + stamp(60), 'name': 'SARC0001'})[1]['error'], 'bad_slot')
            self.assertEqual(post('/api/local-reopen', {'id': 'c' * 24})[1]['error'], 'bad_slot')
            self.assertEqual(post('/api/open-history', {'session': '../../etc'})[1]['error'], 'bad_slot')

    def test_last_console_reconnect(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': None, 'session': None, 'slots': [], 'localEdit': False}):
            # No last_console.json yet -> clean {found: False}
            self.assertEqual(post('/api/console/last', {}), (200, {'found': False}))
            # Saved host reachable -> connects and returns public_state
            (Path(folder) / 'last_console.json').write_text(json.dumps({'host': CONSOLE['host']}), 'utf-8')
            with patch.object(app, 'probe_host', return_value=dict(CONSOLE)), \
                    patch.object(app, 'refresh_paired'), patch.object(app, 'restore_session', return_value=False) as restore, \
                    patch.object(app, 'sweep_recoveries'):
                status, body = post('/api/console/last', {})
            self.assertEqual(status, 200)
            self.assertTrue(body['found'])
            self.assertEqual(body['state']['console']['host'], CONSOLE['host'])
            restore.assert_called_once_with()           # the automatic restore, with its restorable() window
            # a PS5 that doesn't answer: nothing selected
            app.STATE['console'] = None
            with patch.object(app, 'probe_host', return_value=None):
                self.assertEqual(post('/api/console/last', {}), (200, {'found': False}))
            self.assertIsNone(app.STATE['console'])
            # /api/open-history takes a download or recovery id only
            app.STATE['console'] = dict(CONSOLE)
            self.assertEqual(post('/api/open-history', {'latest': True})[1]['error'], 'bad_slot')
            # Refused while localEdit is active
            app.STATE['localEdit'] = True
            self.assertEqual(post('/api/console/last', {})[1]['error'], 'selection_changed')


class LocalDeleteTests(unittest.TestCase):
    """Deleting saved local edits, recovered copies, earlier downloads, and the latest download via POST /api/local-delete."""

    def test_delete_saved_edit_recovered_copy_earlier_and_latest_download(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.dict(app.JOB, {'status': 'idle', 'id': 1}):
            console = Path(folder) / 'consoles' / CONSOLE['hostId']
            earlier = console / 'sessions' / stamp(7200)
            latest = console / 'sessions' / stamp(120)
            make_session(earlier)
            make_session(latest)
            rec1 = make_copy(latest, 'a' * 24, time.time() - 60)
            rec2 = make_copy(latest, 'b' * 24, time.time() - 30)
            (console / 'active-recovery.txt').write_text(app.recovery_key(rec2))

            # Saved local edit
            edit_dir = Path(folder) / 'decrypted-edits' / ('c' * 24)
            (edit_dir / 'edited').mkdir(parents=True)
            (edit_dir / 'edited' / 'SARC0001').write_bytes(b'JSAV')

            # 1. Delete saved local edit
            status, body = post('/api/local-delete', {'kind': 'edited', 'id': 'c' * 24})
            self.assertEqual(status, 200)
            self.assertTrue(body['ok'])
            self.assertFalse(edit_dir.exists())
            self.assertEqual(app.local_edit_files(), [])

            # 2. Delete active recovered copy (connected format) -> clears open session & active-recovery.txt, keeps parent
            app.STATE['session'] = str(rec2)
            status, body = post('/api/local-delete', {'kind': 'recovery', 'id': app.recovery_key(rec2)})
            self.assertEqual(status, 200)
            self.assertFalse(rec2.exists())
            self.assertTrue(rec1.exists())
            self.assertTrue(latest.exists())
            self.assertFalse((console / 'active-recovery.txt').exists())
            self.assertIsNone(app.STATE['session'])
            self.assertFalse(body['state']['hasSession'])

            # 3. Delete earlier download (connected format) -> latest stays intact
            status, body = post('/api/local-delete', {'kind': 'download', 'id': earlier.name})
            self.assertEqual(status, 200)
            self.assertFalse(earlier.exists())
            self.assertTrue(latest.exists())

            # 4. Delete latest download while a recovery inside it is open -> removes whole download & clears session
            app.STATE['session'] = str(rec1)
            (console / 'active-recovery.txt').write_text(app.recovery_key(rec1))
            status, body = post('/api/local-delete', {'kind': 'download', 'id': latest.name})
            self.assertEqual(status, 200)
            self.assertFalse(latest.exists())
            self.assertFalse((console / 'active-recovery.txt').exists())
            self.assertIsNone(app.STATE['session'])
            self.assertFalse(body['state']['hasSession'])
            self.assertEqual(app.snapshot_history(), {})

    def test_delete_offline_downloads_and_recoveries_and_reopen_via_upload(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': None, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.dict(app.JOB, {'status': 'idle', 'id': 1}):
            console = Path(folder) / 'consoles' / CONSOLE['hostId']
            snap = console / 'sessions' / stamp(120)
            make_session(snap)
            rec = make_copy(snap, 'd' * 24, time.time() - 30)
            off_dl = CONSOLE['hostId'] + '/' + snap.name
            off_rec = off_dl + '/' + rec.name
            self.assertEqual(app._resolve_offline_session(off_rec), rec)

            # Delete recovered copy offline (no console connected)
            status, _ = post('/api/local-delete', {'kind': 'recovery', 'id': off_rec})
            self.assertEqual(status, 200)
            self.assertFalse(rec.exists())
            self.assertTrue(snap.exists())

            # Delete latest download offline -> no downloads remain, but opening a new local save works cleanly
            status, _ = post('/api/local-delete', {'kind': 'download', 'id': off_dl})
            self.assertEqual(status, 200)
            self.assertFalse(snap.exists())
            self.assertEqual(app.offline_backups(), {})
            with patch.object(app, 'validate_recovery'), \
                    patch.object(app, 'read_slot', return_value={'file': SLOT, 'inner': 'SARC0001'}):
                app.open_decrypted('SARC0001', b'JSAV')
            self.assertTrue(app.STATE['localEdit'])

    def test_delete_refusals_and_loopback_guard(self):
        from types import SimpleNamespace
        import ipaddress
        request = SimpleNamespace(client_address=('192.0.2.2', 9999), headers={'Host': 'localhost'}, path='/api/local-delete')
        with patch.object(app, 'ALLOW_NETS', [ipaddress.ip_network('0.0.0.0/0')]):
            self.assertFalse(app.H._local_only(request))

        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'slots': [], 'localEdit': False}), \
                patch.dict(app.JOB, {'status': 'idle', 'id': 1}):
            for kind, bad_id in (('unknown', 'a' * 24), ('edited', '../escape'), ('edited', 'e' * 24),
                                 ('download', '../../etc'), ('download', '20261130-120000'),
                                 ('recovery', '20261130-120000/../../x')):
                status, body = post('/api/local-delete', {'kind': kind, 'id': bad_id})
                self.assertEqual(status, 409, (kind, bad_id, body))
                self.assertEqual(body['error'], 'bad_slot')

            # Refused when a link on the way leads out of the data folder (a sessions folder or a console's folder
            # linked elsewhere): what it points to stays
            # (Windows makes a link only with Developer Mode or as an administrator, WinError 1314: then this part
            # can't run, GitHub #280)
            if can_symlink():
                with tempfile.TemporaryDirectory() as outside:
                    elsewhere = Path(outside) / 'sessions'
                    make_session(elsewhere / stamp(120))
                    console = Path(folder) / 'consoles' / CONSOLE['hostId']
                    console.mkdir(parents=True, exist_ok=True)
                    (console / 'sessions').symlink_to(elsewhere, target_is_directory=True)
                    for kind, item in (('download', stamp(120)), ('download', CONSOLE['hostId'] + '/' + stamp(120))):
                        app.STATE['console'] = CONSOLE if '/' not in item else None
                        status, body = post('/api/local-delete', {'kind': kind, 'id': item})
                        self.assertEqual((status, body['error']), (409, 'bad_slot'), item)
                        self.assertTrue((elsewhere / stamp(120)).is_dir())
                    (console / 'sessions').unlink()
                    linked = Path(folder) / 'consoles' / 'aabbccddeeff'
                    linked.symlink_to(Path(outside), target_is_directory=True)
                    status, body = post('/api/local-delete', {'kind': 'download', 'id': 'aabbccddeeff/' + stamp(120)})
                    self.assertEqual((status, body['error']), (409, 'bad_slot'))
                    self.assertTrue((elsewhere / stamp(120)).is_dir())
                    linked.unlink()
                    app.STATE['console'] = CONSOLE

            # Refused while a job is running
            app.JOB['status'] = 'running'
            status, body = post('/api/local-delete', {'kind': 'edited', 'id': 'a' * 24})
            self.assertEqual(status, 409)
            self.assertEqual(body['error'], 'busy')
