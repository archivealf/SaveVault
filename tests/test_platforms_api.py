"""The /api/platform/ endpoints (saves from Xbox, VIctory and Whiplash, EXPERIMENTAL): a real server on this computer, a
data folder of its own and made-up key values (the game's are never part of Save Garage). A save goes in as a player
has it, opens in the editor as a local file, is edited, and comes out for each platform."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, test_xboxsave.py and test_platforms.py

import hashlib
import http.client
import io
import json
import struct
import threading
import time
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import quote

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import money
import xboxsave as X
import platforms as P
from test_xboxsave import KEYS, template
from test_platforms import money_jsav, profile_entries, zip_of, entries_of


def chives(asav, name=b'SARC0003'):
    return b'SLAYER1\0' + struct.pack('<II', 1, len(name)) + name + struct.pack('<Q', len(asav)) + asav


class PlatformApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jsav = money_jsav()
        cls.ps5 = X.encode(cls.jsav, template(), KEYS)
        cls.xbox = X.convert(cls.ps5, KEYS, X.XBOX)
        cls.auto = X.encode(money_jsav(cash=7, bank=1), template(version=X.XBOX, slot='SARC0015', index=15, autosave=True,
                                                                   title='(Autosave) Gear Up'), KEYS)
        cls.entries = profile_entries({'SARC0003': cls.xbox, 'SARC0015': cls.auto})

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (patch.object(app, 'DATA', pathlib.Path(self.tmp.name)),
                  patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None, 'console': None,
                                         'selectionId': 'x' * 24}),
                  patch.dict(app.JOB, {'status': 'idle'}),
                  patch.dict(app.LOCAL_PREVIOUS, {}, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def with_keys(self):
        p = patch.object(app, 'xbox_keys', return_value=KEYS)
        p.start()
        self.addCleanup(p.stop)

    def call(self, method, path, body=None, ctype=None):
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=120)
        headers = {}
        if body is not None:
            if not isinstance(body, bytes):
                body, ctype = json.dumps(body).encode(), 'application/json'
            headers['Content-Type'] = ctype or 'application/octet-stream'
        c.request(method, path, body=body, headers=headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        self.last_headers = dict(r.getheaders())
        if r.getheader('Content-Type', '').startswith('application/json'):
            return r.status, json.loads(data)
        return r.status, data

    def inspect(self, name, data):
        code, info = self.call('POST', '/api/platform/inspect?name=' + quote(name), data)
        self.assertEqual(code, 200, info)
        return info

    def open(self, name, data, save=0):
        info = self.inspect(name, data)
        code, st = self.call('POST', '/api/platform/open', {'id': info['id'], 'save': save})
        self.assertEqual(code, 200, st)
        return info, st

    def export(self, st, **body):
        code, out = self.call('POST', '/api/platform/export', dict(body, selectionId=st['selectionId']))
        if code != 200:
            return code, out
        code2, data = self.call('GET', '/api/platform/download?id=' + out['id'])
        self.assertEqual(code2, 200)
        self.assertIn(out['name'].replace(' ', '_') if False else 'attachment', self.last_headers.get('Content-Disposition', ''))
        return out, data

    def save_edit(self, st, cash):
        it = next(i for i in money.scan(self.jsav)['items'] if i['kind'] == 'cash')
        code, r = self.call('POST', '/api/patch', {'slot': st['slots'][0]['file'], 'selectionId': st['selectionId'],
                                                   'money': [{'inv': it['inv'], 'idx': it['idx'], 'kind': 'cash', 'value': it['value'],
                                                              'newValue': cash}]})
        self.assertEqual(code, 200, r)
        for _ in range(200):
            if app.JOB['status'] != 'running':
                break
            time.sleep(0.05)
        self.assertEqual((app.JOB['status'], app.JOB['stage']), ('done', 'local_saved'), app.JOB.get('error'))
        code, edited = self.call('GET', '/api/local-file?selectionId=' + st['selectionId'])
        self.assertEqual(code, 200)
        return edited

    def test_status(self):
        code, s = self.call('GET', '/api/platform/status')
        self.assertEqual(code, 200)
        self.assertEqual((s['experimental'], s['tested'], s['keys'], s['maxUpload']), (True, False, False, P.MAX_UPLOAD))
        self.assertEqual(s['platforms'], ['ps5', 'xbox', 'victory', 'whiplash'])

    def test_inspect_needs_no_key_and_names_the_platform(self):
        for name, data, platform in (('export.zip', zip_of(self.entries), 'victory'), ('backup.zip', zip_of(self.entries, '7952987A/'), 'whiplash'),
                                     ('0', self.xbox, 'victory'), ('Save Game Data', self.xbox, 'xbox'), ('SARC0003', self.ps5, 'ps5'),
                                     ('memory.dat', self.jsav, 'ps5')):
            with self.subTest(name=name):
                info = self.inspect(name, data)
                self.assertEqual((info['platform'], info['supported']), (platform, True))
                self.assertRegex(info['id'], '^[0-9a-f]{24}$')
        code, e = self.call('POST', '/api/platform/inspect?name=x', b'', 'application/octet-stream')
        self.assertEqual((code, e['error']), (409, 'xbox_bad_upload'))
        code, e = self.call('POST', '/api/platform/inspect?name=x', {'not': 'raw'})
        self.assertEqual((code, e['error']), (409, 'xbox_bad_upload'))

    def test_an_encrypted_save_needs_the_key_file(self):
        info = self.inspect('export.zip', zip_of(self.entries))
        code, e = self.call('POST', '/api/platform/open', {'id': info['id'], 'save': 0})
        self.assertEqual((code, e['error']), (409, 'xbox_keys_missing'))
        self.assertFalse(app.STATE.get('localEdit'))
        # a decrypted PS5 save needs none
        info, st = self.open('SARC0003', self.jsav)
        self.assertTrue(st['localEdit'])
        self.assertEqual(st['platform']['source'], 'ps5')
        code, e = self.call('POST', '/api/platform/export', {'selectionId': st['selectionId'], 'target': 'victory', 'base': 'none', 'mode': 'alone'})
        self.assertEqual((code, e['error']), (409, 'xbox_keys_missing'))

    def test_a_victory_profile_edited_and_imported_back(self):
        self.with_keys()
        info, st = self.open('my export.zip', zip_of(self.entries))
        self.assertEqual([s['slot'] for s in info['saves']], ['SARC0003', 'SARC0015'])
        p = st['platform']
        self.assertEqual((p['source'], p['kind'], p['slot'], p['name'], p['title'], p['container']),
                         ('victory', 'profile', 'SARC0003', 'SARC0003', '(Test) Slam Dunk', True))
        self.assertEqual([s['slot'] for s in p['base']['saves']], ['SARC0003', 'SARC0015'])
        self.assertTrue(p['experimental'])
        self.assertNotIn('jsavSha256', p)
        self.assertEqual(st['slots'][0]['subtitle'], '(Test) Slam Dunk')
        # unchanged, it goes back 1 to 1: the game's own container
        out, data = self.export(st, target='victory')
        self.assertEqual((out['mode'], out['summary']['how'], out['summary']['unchanged']), ('profile', 'replaced', True))
        got = entries_of(data)
        base = P.SAVES + P.container_folder('SARC0003') + '/v3/'
        self.assertEqual(got[base + '0'], self.xbox)
        # edited: the editor's save, the rest of the profile kept, settings and storage left to VIctory
        self.assertFalse(out['summary']['dated'])
        self.assertEqual(out['summary']['time'], X.parse_header(self.xbox).time)
        edited = self.save_edit(st, 4321)
        before = int(time.time())
        out, data = self.export(st, target='victory')
        got = entries_of(data)
        self.assertFalse(out['summary']['unchanged'])
        self.assertEqual(X.decode(got[base + '0'], KEYS)[0], edited)
        # 1.52.0: dated now, so the game lists it as the newest save; the README says how to check the import ran
        h = X.parse_header(got[base + '0'])
        self.assertTrue(out['summary']['dated'])
        self.assertGreaterEqual(h.time, before)
        self.assertGreater(h.time, X.parse_header(self.xbox).time)
        self.assertEqual(X.read_save_game_header(got[base + '1'])['time'], h.time)
        readme = got[P.README].decode('utf-8')
        self.assertIn('backup before import', readme)
        self.assertIn('Load Game and load this save (SARC0003, "(Test) Slam Dunk")', readme)
        self.assertNotIn('\u2014', readme)
        auto = P.SAVES + P.container_folder('SARC0015') + '/v3/0'
        self.assertEqual(got[auto], self.auto)
        self.assertIn(P.SAVES + P.container_folder('Player') + '/v41/0', got)
        self.assertFalse(any(k.startswith('storage/') or P.SETTINGS in k for k in got))
        self.assertIn(P.README, got)
        self.assertEqual((out['experimental'], out['tested']), (True, False))
        self.assertTrue(out['name'].endswith('for VIctory.zip'))
        # this save alone, its slot folder, Whiplash's backup and Xbox's blobs
        out, data = self.export(st, target='victory', mode='alone')
        self.assertEqual(sorted(k for k in entries_of(data) if k != P.README), sorted(base.replace('/v3/', '/v1/') + k for k in ('0', '1', 'manifest')))
        out, data = self.export(st, target='victory', mode='folder')
        self.assertEqual(out['summary']['version'], 4)
        out, data = self.export(st, target='whiplash')
        self.assertTrue(out['summary']['whole'])
        self.assertTrue(all(k.startswith('7952987A/') or k == P.README for k in entries_of(data)))
        self.assertIn('7952987A/storage/titledata/cache.bin', entries_of(data))
        out, data = self.export(st, target='xbox')
        self.assertEqual(X.decode(entries_of(data)['SARC0003/Save Game Data'], KEYS)[0], edited)
        out, data = self.export(st, target='ps5-file')
        self.assertEqual((out['name'], data), ('SARC0003', edited))
        # into another slot of the profile
        out, data = self.export(st, target='victory', slot='SARC0006')
        got = entries_of(data)
        self.assertEqual(out['summary']['how'], 'added')
        new = P.SAVES + P.container_folder('SARC0006') + '/v1/0'
        self.assertEqual((X.parse_header(got[new]).slot, X.decode(got[new], KEYS)[0]), ('SARC0006', edited))
        self.assertEqual(X.decode(got[base + '0'], KEYS)[0], self.jsav)      # the profile's own SARC0003 as it was

    def test_a_whiplash_backup_comes_back_as_a_backup(self):
        self.with_keys()
        backup = zip_of(self.entries, '7952987A/', [('7952987A/crashes.log', b'private')])
        info, st = self.open('whiplash backup.zip', backup, save=1)
        self.assertEqual((st['platform']['source'], st['platform']['slot'], st['slots'][0]['inner']), ('whiplash', 'SARC0015', 'memory.dat'))
        out, data = self.export(st, target='whiplash')
        got = entries_of(data)
        self.assertEqual(out['mode'], 'backup')
        self.assertNotIn('7952987A/crashes.log', got)
        for k, v in self.entries.items():
            self.assertEqual(got['7952987A/' + k], v, k)           # unchanged: every entry as it was, the slot 1 to 1 too

    def test_a_single_slot_without_a_profile(self):
        self.with_keys()
        info, st = self.open('0', self.xbox)
        self.assertIsNone(st['platform']['base'])
        code, e = self.call('POST', '/api/platform/export', {'selectionId': st['selectionId'], 'target': 'victory'})
        self.assertEqual((code, e['error']), (409, 'platform_need_profile'))     # VIctory's import replaces every save
        out, data = self.export(st, target='victory', mode='alone')
        self.assertEqual(out['summary']['withProfile'], False)
        out, data = self.export(st, target='whiplash')
        self.assertEqual((out['mode'], out['summary']['version']), ('folder', P.MERGE_VERSION))
        # a profile zip given at export time is the base
        prof = self.inspect('export.zip', zip_of(self.entries))
        out, data = self.export(st, target='victory', base=prof['id'])
        self.assertEqual(out['summary']['others'], ['SARC0015'])
        notprof = self.inspect('0', self.xbox)
        code, e = self.call('POST', '/api/platform/export', {'selectionId': st['selectionId'], 'target': 'victory', 'base': notprof['id']})
        self.assertEqual((code, e['error']), (409, 'platform_not_a_profile'))

    def test_a_ps5_save_goes_to_each_platform(self):
        self.with_keys()
        info, st = self.open('SARC0003', self.ps5)                 # Garlic Save Manager's decrypted file: the container
        out, data = self.export(st, target='xbox')
        self.assertEqual(entries_of(data)['SARC0003/Save Game Data'], self.xbox)   # 1 to 1
        # a decrypted save without its container: a header made for it
        app.close_decrypted(st['selectionId'])
        info, st = self.open('SARC0003', self.jsav)
        out, data = self.export(st, target='victory', mode='alone')
        h = X.parse_header(entries_of(data)[P.SAVES + P.container_folder('SARC0003') + '/v1/0'])
        self.assertEqual((out['summary']['header'], h.slot, h.list_param), ('made', 'SARC0003', 0))
        # ... or the destination's own save in that slot, given with the profile
        prof = self.inspect('export.zip', zip_of(self.entries))
        out, data = self.export(st, target='victory', base=prof['id'])
        h = X.parse_header(entries_of(data)[P.SAVES + P.container_folder('SARC0003') + '/v3/0'])
        self.assertEqual((out['summary']['header'], h.title), ('template', '(Test) Slam Dunk'))

    def test_the_file_a_jailbroken_ps5_keeps(self):
        # ps5-container: the container inside the PS5's save image, for Garlic Manager, where the game doesn't load a JSAV
        self.with_keys()
        info, st = self.open('Save Game Data', self.auto)
        before = int(time.time())
        out, data = self.export(st, target='ps5-container')
        h, was = X.parse_header(data), X.parse_header(self.auto)
        self.assertEqual((out['name'], out['mode'], out['summary']['unchanged']), ('memory.dat', 'container', True))
        self.assertEqual((len(data), h.version, h.slot, h.title, h.autosave), (X.PS5_AUTOSAVE_SIZE, X.PS5, 'SARC0015', was.title, was.autosave))
        self.assertGreaterEqual(h.time, before)
        self.assertGreater(h.time, was.time)
        self.assertEqual(X.decode(data, KEYS)[0], X.decode(self.auto, KEYS)[0])
        self.assertEqual(data[X.HDR:h.end - X.TAG], self.auto[X.HDR:was.end - X.TAG])      # the game's own encrypted bytes
        self.assertEqual(data[h.end:], bytes(len(data) - h.end))
        # into a manual slot: named and numbered for it, and ending where the container does
        out, data = self.export(st, target='ps5-container', slot='SARC0002')
        h = X.parse_header(data)
        self.assertEqual((out['name'], h.slot, h.index, h.autosave, len(data)), ('SARC0002', 'SARC0002', 2, 0, h.end))
        self.assertEqual(X.decode(data, KEYS)[0], X.decode(self.auto, KEYS)[0])
        # an Autosave that would not fit is refused, as for every other way to a PS5
        with patch.object(app.savedit, 'AUTOSAVE_MAX', 10):
            code, e = self.export(st, target='ps5-container')
        self.assertEqual((code, e['error']), (409, 'save_autosave_too_big'))
        app.close_decrypted(st['selectionId'])
        # an edited manual save: the edit is in it
        info, st = self.open('Save Game Data', self.xbox)
        edited = self.save_edit(st, 4321)
        out, data = self.export(st, target='ps5-container')
        h = X.parse_header(data)
        self.assertEqual((out['name'], out['summary']['unchanged'], h.version, len(data)), ('SARC0003', False, X.PS5, h.end))
        self.assertEqual(X.decode(data, KEYS)[0], edited)

    def test_a_ps5_container_needs_the_key_file(self):
        info, st = self.open('SARC0003', self.jsav)
        code, e = self.export(st, target='ps5-container')
        self.assertEqual((code, e['error']), (409, 'xbox_keys_missing'))

    def test_a_save_of_the_ps5_download(self):
        self.with_keys()
        sess = pathlib.Path(self.tmp.name) / 'sess'
        d = sess / 'dec' / 'sdimg_SAVEDATASARC0003'
        d.mkdir(parents=True)
        (d / 'SARC0003').write_bytes(self.jsav)
        (d / 'chives.dat').write_bytes(chives(self.ps5))
        slot = app.read_slot('sdimg_SAVEDATASARC0003', d, standalone=True)
        app.STATE.update(session=str(sess), slots=[slot], localEdit=False)
        code, out = self.call('POST', '/api/platform/export', {'file': slot['file'], 'target': 'victory', 'mode': 'alone'})
        self.assertEqual(code, 200, out)
        code, data = self.call('GET', '/api/platform/download?id=' + out['id'])
        self.assertEqual(entries_of(data)[P.SAVES + P.container_folder('SARC0003') + '/v1/0'], self.xbox)   # the game's own bytes
        self.assertTrue(out['summary']['unchanged'])
        # once edited and saved for the PS5, the edited one goes
        mod = sess / 'mod' / 'sdimg_SAVEDATASARC0003'
        mod.mkdir(parents=True)
        edited = money_jsav(cash=99)
        (mod / 'SARC0003').write_bytes(edited)
        slot['modified'] = True
        code, out = self.call('POST', '/api/platform/export', {'file': slot['file'], 'target': 'xbox'})
        code, data = self.call('GET', '/api/platform/download?id=' + out['id'])
        self.assertEqual(X.decode(entries_of(data)['SARC0003/Save Game Data'], KEYS)[0], edited)
        code, e = self.call('POST', '/api/platform/export', {'file': 'nope', 'target': 'xbox'})
        self.assertEqual((code, e['error']), (409, 'no_slot'))

    def test_the_player_says_where_a_save_is_from(self):
        self.with_keys()
        # a title-folder backup reads as Whiplash's, but it may be VIctory's data folder: the player says so
        info = self.inspect('7952987A.zip', zip_of(self.entries, '7952987A/'))
        self.assertEqual((info['platform'], sorted(info['platforms'])), ('whiplash', ['pcport', 'victory', 'whiplash', 'xbox']))
        code, st = self.call('POST', '/api/platform/open', {'id': info['id'], 'save': 0, 'platform': 'victory'})
        self.assertEqual(code, 200, st)
        self.assertEqual((st['platform']['source'], st['platform']['kind']), ('victory', 'backup'))
        app.close_decrypted(st['selectionId'])
        # only a platform the upload could be from: a PS5 file stays a PS5 file
        info = self.inspect('SARC0003', self.jsav)
        code, e = self.call('POST', '/api/platform/open', {'id': info['id'], 'save': 0, 'platform': 'xbox'})
        self.assertEqual((code, e['error']), (409, 'bad_request'))
        self.assertFalse(app.STATE.get('localEdit'))

    def test_saves_edited_here_open_again_with_their_platform(self):
        self.with_keys()
        info, st = self.open('export.zip', zip_of(self.entries))
        edited = self.save_edit(st, 777)
        app.close_decrypted(st['selectionId'])
        code, lib = self.call('GET', '/api/local-library')
        entry = lib['files'][0]
        self.assertEqual(entry['platform'], 'victory')          # the page shows where it came from
        code, st2 = self.call('POST', '/api/local-reopen', {'id': entry['id']})
        self.assertEqual(code, 200, st2)
        self.assertEqual((st2['platform']['source'], st2['platform']['slot']), ('victory', 'SARC0003'))
        out, data = self.export(st2, target='victory')
        got = entries_of(data)
        # the reopened save is the edited one, so it is packed anew: never the container's 1-to-1 copy
        self.assertFalse(out['summary']['unchanged'])
        self.assertEqual(X.decode(got[P.SAVES + P.container_folder('SARC0003') + '/v3/0'], KEYS)[0], edited)
        self.assertEqual(st2['slots'][0]['subtitle'], '(Test) Slam Dunk')

    def test_what_it_refuses(self):
        self.with_keys()
        info, st = self.open('export.zip', zip_of(self.entries))
        for body, code_ in (({'target': 'gamecube'}, 'bad_request'), ({'target': 'victory', 'mode': 'whole'}, 'bad_request'),
                            ({'target': 'victory', 'slot': 'Player'}, 'platform_bad_slot'),
                            ({'target': 'victory', 'base': 'f' * 24}, 'platform_no_upload')):
            with self.subTest(body=body):
                code, e = self.call('POST', '/api/platform/export', dict(body, selectionId=st['selectionId']))
                self.assertEqual((code, e['error']), (409, code_))
        code, e = self.call('POST', '/api/platform/export', {'target': 'xbox', 'selectionId': 'y' * 24})
        self.assertEqual((code, e['error']), (409, 'selection_changed'))
        code, e = self.call('GET', '/api/platform/download?id=' + 'a' * 24)
        self.assertEqual((code, e['error']), (409, 'platform_no_export'))
        code, e = self.call('POST', '/api/platform/open', {'id': 'nope', 'save': 0})
        self.assertEqual((code, e['error']), (409, 'busy'))                   # a file is open already
        app.close_decrypted(st['selectionId'])
        code, e = self.call('POST', '/api/platform/open', {'id': 'nope', 'save': 0})
        self.assertEqual((code, e['error']), (409, 'platform_no_upload'))
        bad = self.inspect('x.zip', zip_of(self.entries, extra=[('saves/../x', b'')]))
        self.assertEqual((bad['supported'], bad['why']), (False, 'platform_bad_zip'))
        code, e = self.call('POST', '/api/platform/open', {'id': bad['id'], 'save': 0})
        self.assertEqual((code, e['error']), (409, 'platform_no_such_save'))

    def test_a_pc_port_save_opens_edits_and_writes_back(self):
        # a VIctory-layout PC-port save is the game's 7952987A title folder, plain on disk, zipped here for upload
        self.with_keys()
        backup = zip_of(self.entries, '7952987A/', [('7952987A/crashes.log', b'private')])
        info = self.inspect('7952987A.zip', backup)
        self.assertEqual(info['kind'], 'backup')
        self.assertIn('pcport', info['platforms'])                 # offered as a neutral source for the Xbox build
        code, st = self.call('POST', '/api/platform/open', {'id': info['id'], 'save': 0, 'platform': 'pcport'})
        self.assertEqual(code, 200, st)
        self.assertEqual((st['platform']['source'], st['platform']['kind'], st['platform']['slot']), ('pcport', 'backup', 'SARC0003'))
        # unchanged, it goes back 1 to 1 in the same layout, every other entry kept
        out, data = self.export(st, target='pcport')
        self.assertEqual((out['mode'], out['summary']['whole'], out['summary']['unchanged']), ('backup', True, True))
        got = entries_of(data)
        base = '7952987A/' + P.SAVES + P.container_folder('SARC0003') + '/v3/'
        self.assertNotIn('7952987A/crashes.log', got)              # what isn't part of a save stays out
        self.assertTrue(all(k.startswith('7952987A/') or k == P.README for k in got))
        self.assertEqual(got[base + '0'], self.xbox)
        for k, v in self.entries.items():
            self.assertEqual(got['7952987A/' + k], v, k)           # saves, profile, storage and settings all kept
        self.assertNotIn('—', got[P.README].decode('utf-8'))  # no em dashes in user-facing text
        # edited: the editor's save in that slot, dated now so the game lists it as newest, the rest byte for byte
        edited = self.save_edit(st, 4321)
        out, data = self.export(st, target='pcport')
        got = entries_of(data)
        self.assertFalse(out['summary']['unchanged'])
        self.assertTrue(out['summary']['dated'])
        self.assertEqual(X.decode(got[base + '0'], KEYS)[0], edited)
        self.assertEqual(got[base + '1'], X.save_game_header(got[base + '0']))
        self.assertEqual(got['7952987A/' + P.SAVES + P.container_folder('SARC0015') + '/v3/0'], self.auto)
        self.assertTrue(out['name'].endswith('PC port.zip'))
        self.assertEqual((out['experimental'], out['tested']), (True, False))
        # written back, it opens again as a PC-port save and gives the edited save
        again = self.inspect('7952987A.zip', data)
        self.assertIn('pcport', again['platforms'])
        self.assertEqual(P.extract('7952987A.zip', data, 0, KEYS)['jsav'], edited)

    def test_a_pc_port_slot_folder_without_a_backup(self):
        # the save container within the folder, on its own: no backup, so one slot's folder goes back
        self.with_keys()
        info, st = self.open('0', self.xbox)
        self.assertIn('pcport', st['platform']['platforms'])
        out, data = self.export(st, target='pcport')
        self.assertEqual((out['mode'], out['summary']['version']), ('folder', P.MERGE_VERSION))
        got = entries_of(data)
        self.assertEqual(sorted(k for k in got if k != P.README),
                         sorted('7952987A/' + P.SAVES + P.container_folder('SARC0003') + '/v%d/' % P.MERGE_VERSION + k
                                for k in ('0', '1', 'manifest')))
        self.assertNotIn('—', got[P.README].decode('utf-8'))

    def test_a_wrong_folder_is_refused_and_an_ordinary_xbox_save_still_opens(self):
        self.with_keys()
        # a wrong or empty folder: nothing of GTA VI's 7952987A in it
        empty = zip_of({}, extra=[('7952987A/crashes.log', b'x'), ('7952987A/readme.txt', b'y')])
        bad = self.inspect('7952987A.zip', empty)
        self.assertEqual((bad['supported'], bad['why']), (False, 'platform_no_saves'))
        code, e = self.call('POST', '/api/platform/open', {'id': bad['id'], 'save': 0, 'platform': 'pcport'})
        self.assertEqual((code, e['error']), (409, 'platform_no_such_save'))
        self.assertFalse(app.STATE.get('localEdit'))
        # an ordinary Xbox save still opens as an Xbox save and goes back unchanged, byte for byte
        info, st = self.open('Save Game Data', self.xbox)
        self.assertEqual((st['platform']['source'], st['platform']['kind']), ('xbox', 'asav'))
        out, data = self.export(st, target='xbox')
        self.assertEqual(entries_of(data)['SARC0003/Save Game Data'], self.xbox)

    def test_other_computers_are_refused_even_when_allowed(self):
        h = app.H.__new__(app.H)
        h.client_address = ('192.168.1.20', 5555)
        h.path = '/api/platform/status'
        sent = []
        h._send = lambda code, obj=None, **kw: sent.append((code, obj))
        h._xbox('GET', app.urlsplit(h.path))
        self.assertEqual(sent, [(403, {'error': 'forbidden'})])


if __name__ == '__main__':
    unittest.main()
