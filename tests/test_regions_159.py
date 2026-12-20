"""GTA VI from two PlayStation Store regions on one PS5 (GitHub issue #159): each region's copy has its own title ID, so
an account can have two GTA VI save folders. The download asks for the account and the copy, downloads only that
folder, and the edit and the send-back stay with it. All catalogues here are synthetic."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app
import gtatitles

CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}
LUCIA, JASON = '1447854c', '1447854d'
EU, OTHER, NAMED = 'PPSA01547', 'PPSA38500', 'PPSA99001'     # PPSA99001: a made-up ID the catalogue names GTA VI
T_EU, T_OTHER = 1795539950, 1796000000                          # 2026-11-24T17:05:50Z, 2026-11-30T00:53:20Z


def catalogue(path, saves, apps=(), playgo=(), saved=(), full=True):
    """A transfer catalogue: saves [(entry, owner, title)], installed apps [(title, name)], playgo content IDs,
    users_savedata_tbl rows [(owner, title, unix time)]. full=False: only the two tables older test catalogues have."""
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.execute('CREATE TABLE dir_entry_info_tbl (id INTEGER, path TEXT' + (', content_id TEXT' if full else '') + ')')
    db.execute('CREATE TABLE user_info_tbl (user_id INTEGER, user_name TEXT, login_id TEXT, online_id TEXT)')
    if full:
        db.execute('CREATE TABLE app_info_tbl (title_id TEXT, title_name TEXT)')
        db.execute('CREATE TABLE users_savedata_tbl (user_id INTEGER, title_id TEXT, path_to_title_id TEXT, last_modified_time INTEGER)')
    cols = '(id, path, content_id)' if full else '(id, path)'
    marks = '(?, ?, ?)' if full else '(?, ?)'
    for entry, owner, title in saves:
        db.execute('INSERT INTO dir_entry_info_tbl %s VALUES %s' % (cols, marks),
                   (entry, '/user/home/%s/savedata_prospero/%s/' % (owner, title)) + (('',) if full else ()))
    for n, cid in enumerate(playgo, 500):
        db.execute('INSERT INTO dir_entry_info_tbl VALUES (?, ?, ?)', (n, '/user/playgo/app/%s/00/' % cid, ''))
    for title, name in apps:
        db.execute('INSERT INTO app_info_tbl VALUES (?, ?)', (title, name))
    for owner, title, when in saved:
        db.execute('INSERT INTO users_savedata_tbl VALUES (?, ?, ?, ?)', (int(owner, 16), title, title, when))
    for owner, name in ((LUCIA, 'Lucia'), (JASON, 'Jason')):
        db.execute('INSERT INTO user_info_tbl VALUES (?, ?, ?, ?)', (int(owner, 16), name, '', ''))
    db.commit()
    db.close()
    return path


TWO_REGIONS = dict(saves=[(111, LUCIA, EU), (112, LUCIA, OTHER), (119, JASON, EU)],
                   apps=[(EU, 'Grand Theft Auto VI'), (OTHER, 'Grand Theft Auto VI'), ('PPSA01721', 'Grand Theft Auto V')],
                   playgo=['EP1004-PPSA01547_00-GRANDTHEFTAUTO00', 'EP1004-PPSA01721_00-GTAONLINEDIGITAL'],
                   saved=[(LUCIA, EU, T_EU), (LUCIA, OTHER, T_OTHER), (JASON, EU, T_EU)])


def read(meta):
    return gtatitles.read_file(meta)


class Catalogue(unittest.TestCase):
    def test_the_title_ids_regions_and_save_times_come_from_the_catalogue(self):
        with tempfile.TemporaryDirectory() as folder:
            info = read(catalogue(Path(folder) / 'metadata.db', **TWO_REGIONS))
        self.assertEqual(info['titles'][:3], list(gtatitles.KNOWN))
        self.assertNotIn('PPSA01721', info['titles'])                   # GTA V is not GTA VI
        self.assertEqual(info['content'][EU], 'EP1004-PPSA01547_00-GRANDTHEFTAUTO00')
        self.assertEqual(gtatitles.region_of(info['content'][EU]), 'europe')
        self.assertIsNone(gtatitles.region_of(info['content'].get(OTHER)))   # never guessed: shown by its ID
        self.assertEqual(info['saved'][(LUCIA, OTHER)], T_OTHER)

    def test_another_title_the_ps5_names_gta_vi_is_found_with_its_own_region(self):
        with tempfile.TemporaryDirectory() as folder:
            info = read(catalogue(Path(folder) / 'metadata.db', saves=[(120, JASON, NAMED)],
                                  apps=[(NAMED, 'Grand Theft Auto VI™')], playgo=['UP1004-%s_00-GRANDTHEFTAUTO00' % NAMED]))
        self.assertIn(NAMED, info['titles'])
        self.assertEqual(gtatitles.region_of(info['content'][NAMED]), 'americas')

    def test_a_copy_that_isnt_installed_falls_back_to_the_content_ids_seen_on_a_ps5(self):
        with tempfile.TemporaryDirectory() as folder:
            info = read(catalogue(Path(folder) / 'metadata.db', saves=[(111, LUCIA, EU), (112, LUCIA, OTHER)]))
        self.assertEqual(gtatitles.region_of(info['content'][EU]), 'europe')
        self.assertNotIn(OTHER, info['content'])

    def test_an_older_catalogue_without_those_tables_gives_the_known_titles(self):
        with tempfile.TemporaryDirectory() as folder:
            info = read(catalogue(Path(folder) / 'metadata.db', saves=[(111, LUCIA, EU)], full=False))
            missing = read(Path(folder) / 'none.db')
        self.assertEqual((info['titles'], info['saved']), (list(gtatitles.KNOWN), {}))
        self.assertEqual(missing['titles'], list(gtatitles.KNOWN))

    def test_names(self):
        for name in ('Grand Theft Auto VI', 'Grand Theft Auto VI™', 'GRAND THEFT AUTO VI', 'Grand Theft Auto VI: Edition'):
            self.assertTrue(gtatitles.is_gta_name(name), name)
        for name in ('Grand Theft Auto V', 'Grand Theft Auto VII', 'Grand Theft Auto: Vice City', None, ''):
            self.assertFalse(gtatitles.is_gta_name(name), name)
        self.assertEqual([gtatitles.region_of(c) for c in ('UP1004-PPSA01547_00-GRANDTHEFTAUTO00', 'JP0001-PPSA01547_00-GRANDTHEFTAUTO00',
                                                          'IP9100-PPSA01325_00-PREINMASTER00000', 'not a content id', None)],
                         ['americas', 'japan', None, None, None])


FAKE_BACKEND = textwrap.dedent('''
    """A stand-in for poc.dt_backend: lists the catalogue's saves, then takes the worker's requests."""
    import json, sqlite3, sys
    from pathlib import Path
    emit = None

    def download(options, reuse_save=None):
        lib = Path(options['output'])
        db = sqlite3.connect(str(lib / 'Transfer-Metadata' / 'metadata.db'))
        rows = db.execute('SELECT id, path FROM dir_entry_info_tbl WHERE path LIKE "/user/home/%" ORDER BY id').fetchall()
        users = [{'id': '%08x' % u, 'name': n} for u, n in db.execute('SELECT user_id, user_name FROM user_info_tbl')]
        db.close()
        entries = [{'id': i, 'title': p.strip('/').split('/')[-1], 'kind': 'save', 'owner': p.split('/')[3], 'size': 1,
                    'downloaded': False} for i, p in rows]
        emit('entries', entries=entries, users=users)
        for line in sys.stdin:
            request = json.loads(line)
            if request.get('action') == 'finish':
                emit('done', message='finished')
                return
            (lib / 'requested.json').write_text(json.dumps(request['entryIds']))
''')


class Worker(unittest.TestCase):
    """engine/workers/dl_worker.py with a stand-in transfer backend: what it asks and which entries it downloads."""

    def run_worker(self, meta_kwargs, reply=None, **options):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake = root / 'fake' / 'poc'
            fake.mkdir(parents=True)
            # the stand-in backend first; the rest of the poc package (dt_layout) is the real one
            (fake / '__init__.py').write_text('__path__.append(%r)\n' % str(ROOT / 'vendor' / 'poc'))
            (fake / 'dt_backend.py').write_text(FAKE_BACKEND)
            lib = root / 'lib'
            catalogue(lib / 'Transfer-Metadata' / 'metadata.db', **meta_kwargs)
            opts = dict({'output': str(lib), 'titles': list(app.GTA_TITLES)}, **options)
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(root / 'fake'), str(ROOT / 'engine'), str(ROOT / 'vendor')]))
            p = subprocess.run([sys.executable, str(ROOT / 'engine' / 'workers' / 'dl_worker.py'), json.dumps(opts)],
                               input=(json.dumps(reply) + '\n') if reply is not None else '', capture_output=True, text=True,
                               env=env, cwd=folder, timeout=60)
            events = [json.loads(l) for l in p.stdout.splitlines() if l.startswith('{')]
            requested = json.loads((lib / 'requested.json').read_text()) if (lib / 'requested.json').is_file() else None
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return events, requested

    def test_each_account_and_copy_is_a_choice_and_only_the_chosen_one_is_downloaded(self):
        events, requested = self.run_worker(TWO_REGIONS, {'owner': LUCIA, 'title': OTHER})
        asked = next(e for e in events if e['type'] == 'accounts')['accounts']
        self.assertEqual([(a['id'], a['name'], a['title'], a['region']) for a in asked],
                         [(LUCIA, 'Lucia', EU, 'europe'), (LUCIA, 'Lucia', OTHER, None), (JASON, 'Jason', EU, 'europe')])
        self.assertEqual(asked[1]['savedAt'], '2026-11-30T00:53:20Z')
        self.assertEqual(requested, [112])                  # Lucia's other copy only, not her first entry (111)
        self.assertIn({'type': 'owner', 'owner': LUCIA, 'title': OTHER}, events)

    def test_an_account_with_two_copies_needs_the_copy(self):
        events, requested = self.run_worker(TWO_REGIONS, {'owner': LUCIA})
        self.assertIsNone(requested)
        self.assertIn({'type': 'nosave'}, events)
        events, requested = self.run_worker(TWO_REGIONS, {'owner': JASON})   # one copy: the account is enough
        self.assertEqual(requested, [119])

    def test_one_account_with_two_copies_is_asked_too(self):
        one = dict(TWO_REGIONS, saves=[(111, LUCIA, EU), (112, LUCIA, OTHER)])
        events, requested = self.run_worker(one, {'owner': LUCIA, 'title': EU})
        self.assertEqual([a['title'] for a in next(e for e in events if e['type'] == 'accounts')['accounts']], [EU, OTHER])
        self.assertEqual(requested, [111])

    def test_a_single_save_folder_is_downloaded_without_a_question(self):
        events, requested = self.run_worker(dict(TWO_REGIONS, saves=[(112, LUCIA, OTHER)]))
        self.assertFalse([e for e in events if e['type'] == 'accounts'])
        self.assertEqual(requested, [112])

    def test_a_title_the_ps5_names_gta_vi_is_offered_by_its_id(self):
        meta = dict(saves=[(111, LUCIA, EU), (120, LUCIA, NAMED)], apps=[(NAMED, 'Grand Theft Auto VI')])
        events, requested = self.run_worker(meta, {'owner': LUCIA, 'title': NAMED})
        asked = next(e for e in events if e['type'] == 'accounts')['accounts']
        self.assertEqual([(a['title'], a['region']) for a in asked], [(EU, 'europe'), (NAMED, None)])
        self.assertEqual(requested, [120])

    def test_the_requested_owner_and_title_skip_the_question(self):
        events, requested = self.run_worker(TWO_REGIONS, owner=LUCIA, title=OTHER)
        self.assertFalse([e for e in events if e['type'] == 'accounts'])
        self.assertEqual(requested, [112])


ACCOUNTS = [{'id': LUCIA, 'name': 'Lucia', 'title': EU}, {'id': LUCIA, 'name': 'Lucia', 'title': OTHER},
            {'id': JASON, 'name': 'Jason', 'title': EU}]


class Choice(unittest.TestCase):
    def choose(self, owner, title=None):
        with patch.dict(app.JOB, {'status': 'running', 'stage': 'choose_account', 'accounts': ACCOUNTS}), \
                patch.dict(app.CHOICE, {'owner': None, 'title': None, 'event': app.threading.Event()}):
            app.choose_account(owner, title)
            return app.CHOICE['owner'], app.CHOICE['title']

    def test_the_account_and_copy_picked_are_passed_on(self):
        self.assertEqual(self.choose(LUCIA, OTHER), (LUCIA, OTHER))
        self.assertEqual(self.choose(JASON), (JASON, EU))        # one copy: the account alone is enough

    def test_an_ambiguous_or_unknown_choice_is_refused(self):
        for owner, title in ((LUCIA, None), (LUCIA, 'PPSA00001'), ('deadbeef', EU), (JASON, OTHER), (LUCIA, 5)):
            with self.assertRaises(app.Fail) as failure:
                self.choose(owner, title)
            self.assertEqual(failure.exception.code, 'bad_request')

    def test_the_downloaded_entry_is_the_chosen_account_and_copy(self):
        entries = [{'id': 111, 'owner': LUCIA, 'title': EU}, {'id': 112, 'owner': LUCIA, 'title': OTHER},
                   {'id': 119, 'owner': JASON, 'title': EU}]
        self.assertEqual(app.chosen_entry(entries, LUCIA.upper(), OTHER)['id'], 112)
        self.assertEqual(app.chosen_entry(entries, JASON, None)['id'], 119)
        self.assertEqual(app.chosen_entry(entries[:1], None, None)['id'], 111)
        for owner, title in ((LUCIA, None), (None, None)):
            with self.assertRaises(app.Fail):
                app.chosen_entry(entries, owner, title)

    def test_the_download_keeps_the_chosen_copy(self):
        """job_download: Lucia's second copy is the session's entry and title (download-entry.txt), which the edit and
        the send-back (job_upload sends STATE['entryId']) use."""
        entries = [{'id': 111, 'owner': LUCIA, 'title': EU}, {'id': 112, 'owner': LUCIA, 'title': OTHER},
                   {'id': 119, 'owner': JASON, 'title': EU}]

        def tried(opts):
            lib = Path(opts['output'])
            catalogue(lib / 'Transfer-Metadata' / 'metadata.db', **TWO_REGIONS)
            (lib / 'Saves' / LUCIA / OTHER).mkdir(parents=True)
            (lib / 'Saves' / LUCIA / OTHER / 'sdimg_SAVEDATASARC0001').write_bytes(b'image')
            return {'entries': entries, 'users': [{'id': LUCIA, 'name': 'Lucia'}], 'nosave': False, 'err': None, 'files': 1,
                    'chosen': LUCIA, 'chosenTitle': OTHER, 'stage': 'downloading'}
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'paired': True}), patch.dict(app.JOB), \
                patch.object(app.G, 'reachable', return_value=True), patch.object(app, 'relay'), \
                patch.object(app, 'download_try', side_effect=tried), patch.object(app.slotreuse, 'remember_download'), \
                patch.object(app, '_decrypt_download') as decrypt:
            app.job_download()
            sess, lib, entry, owner, uname, title, imgs = decrypt.call_args[0]
            self.assertEqual((entry, owner, uname, title), (112, LUCIA, 'Lucia', OTHER))
            self.assertEqual((sess / 'download-entry.txt').read_text(), '112')
            self.assertEqual([f.name for f in imgs], ['sdimg_SAVEDATASARC0001'])
            self.assertEqual(app.title_copy(lib, title), {'title': OTHER, 'region': None, 'several': True})
            self.assertEqual(app.title_copy(lib, EU), {'title': EU, 'region': 'europe', 'several': True})


class Restore(unittest.TestCase):
    """A download restored after a restart is the account and copy it was made for."""

    def restore(self, entry_file):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), patch.dict(app.JOB), \
                patch.object(app, 'damaged', return_value=None), patch.object(app, 'empty_copy', return_value=False), \
                patch.object(app, 'read_slot', side_effect=lambda name, top: {'file': name}), patch.object(app, 'log'):
            name = '20261206-120000'
            sess = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / name
            catalogue(sess / 'lib' / 'Transfer-Metadata' / 'metadata.db', **TWO_REGIONS)
            for title in (EU, OTHER):
                (sess / 'lib' / 'Saves' / LUCIA / title).mkdir(parents=True)
                (sess / 'lib' / 'Saves' / LUCIA / title / 'sdimg_SAVEDATASARC0001').write_bytes(title.encode())
            (sess / 'dec' / 'sdimg_SAVEDATASARC0001').mkdir(parents=True)
            (sess / 'orig').mkdir()
            (sess / 'orig' / 'sdimg_SAVEDATASARC0001').write_bytes(OTHER.encode())
            if entry_file:
                (sess / 'download-entry.txt').write_text(entry_file, 'utf-8')
            done = app.restore_session(name)
            return done, {k: app.STATE.get(k) for k in ('entryId', 'title', 'titleCopy')}, app._session_download_entry(sess)

    def test_the_entry_the_download_was_made_for(self):
        done, state, pending = self.restore('112')
        self.assertTrue(done)
        self.assertEqual(state, {'entryId': 112, 'title': OTHER, 'titleCopy': {'title': OTHER, 'region': None, 'several': True}})
        self.assertEqual(pending[:3], (112, LUCIA, OTHER))

    def test_two_copies_without_the_chosen_entry_are_never_guessed(self):
        done, state, pending = self.restore(None)
        self.assertFalse(done)
        self.assertIsNone(pending)


if __name__ == '__main__':
    unittest.main()
