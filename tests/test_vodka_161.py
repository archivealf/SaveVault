"""vodka-161 (1.61.0, the owner; players on Discord asking for modded saves on "vodka/pc"): VODKA runs the Xbox Series
build on a PC and keeps the game's saves as plain files in VIctory's XGameSave layout (docs/API.md, "VODKA saves").
engine/vodka.py finds the folder, lists and reads the saves without changing anything, and writes a save back the way
VODKA commits one: a new version beside the old one, after a copy of the old one goes into Save Garage's data folder.

Every VODKA folder here is synthetic, built from the format (made-up key values, made-up saves): no game data."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # test_xboxsave.py, test_platforms.py, test_platforms_api.py

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import time
import unittest
from html.parser import HTMLParser
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import money
import platforms as P
import vodka as V
import xboxsave as X
from test_xboxsave import KEYS, template
from test_platforms import money_jsav
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
import test_platforms_api as PA
from test_platforms_api import chives

USER = '0009000000000001'
SCID = '00000000-0000-0000-0000-00007952987a'


def commit(cdir, number, name, display, blobs):
    """A version folder exactly as VODKA's xgamesave commit() leaves it: blob i as file "i", then "blobs" (u32 count),
    then "manifest"."""
    v = cdir / ('v%d' % number)
    v.mkdir(parents=True)
    for i, (_, data) in enumerate(blobs):
        (v / str(i)).write_bytes(data)
    (v / 'blobs').write_bytes(struct.pack('<I', len(blobs)))
    (v / 'manifest').write_bytes(P.manifest(name, display, [n for n, _ in blobs]))
    return v


def story_blobs(asav):
    return [(X.BLOB_DATA, asav), (X.BLOB_HEADER, X.save_game_header(asav))]


def make_vodka(data, slots, version=3, provider=(USER, SCID)):
    """<data>/7952987A/saves/<user>/<config>/..., with the slots given, the Player and settings containers, and storage."""
    prov = data / '7952987A' / 'saves' / provider[0] / provider[1]
    prov.mkdir(parents=True)
    for slot, asav in slots.items():
        commit(prov / P.container_folder(slot), version, slot, slot, story_blobs(asav))
    commit(prov / P.container_folder('Player'), 2, 'Player', 'Player', [('Player', b'player blob')])
    commit(prov / P.container_folder('SettingsProfileSettings'), 1, 'SettingsProfileSettings', '', [('Settings', b'settings')])
    (data / '7952987A' / 'storage').mkdir()
    (data / '7952987A' / 'storage' / 'kept.bin').write_bytes(b'storage')
    return prov


def snapshot(root):
    out = {}
    for dirpath, dirs, files in os.walk(root):
        for d in dirs:
            out[os.path.relpath(os.path.join(dirpath, d), root) + '/'] = None
        for f in files:
            p = os.path.join(dirpath, f)
            out[os.path.relpath(p, root)] = pathlib.Path(p).read_bytes()
    return out


def xbox_save(slot='SARC0003', cash=500, title='(Test) Slam Dunk', when=1795098284):
    idx = int(slot[4:])
    return X.encode(money_jsav(cash=cash), template(version=X.XBOX, slot=slot, index=idx, autosave=slot == 'SARC0015',
                                                    title=title, when=when), KEYS)


class Detect(unittest.TestCase):
    def test_windows_places_in_vodkas_own_order(self):
        with TemporaryDirectory() as t:
            appdata, local = pathlib.Path(t, 'Roaming'), pathlib.Path(t, 'Local')
            (appdata / 'app.skuza.vodka').mkdir(parents=True)
            game = pathlib.Path(t, 'Games', 'GTA VI')
            cfg = {'paths': {'gameDir': str(game), 'dataDir': str(pathlib.Path(t, 'D', 'vodka-data'))}, 'language': 'en'}
            (appdata / 'app.skuza.vodka' / 'launcher-config.json').write_bytes(b'\xef\xbb\xbf' + json.dumps(cfg).encode())
            env = {'APPDATA': str(appdata), 'LOCALAPPDATA': str(local), 'LARP_DATA_DIR': str(pathlib.Path(t, 'env'))}
            got = V.candidates(env, 'windows')
            self.assertEqual(got, [(str(pathlib.Path(t, 'env')), 'env'),
                                   (str(pathlib.Path(t, 'D', 'vodka-data')), 'launcher'),
                                   (str(game / 'data'), 'launcher'),
                                   (str(appdata / 'app.skuza.vodka' / 'data'), 'launcher'),
                                   (str(local / 'larp' / 'data'), 'runtime')])
            # no launcher config, no LARP_DATA_DIR: the launcher's default, then vodka.exe's own
            self.assertEqual(V.candidates({'APPDATA': str(pathlib.Path(t, 'x')), 'LOCALAPPDATA': str(local)}, 'windows'),
                             [(str(pathlib.Path(t, 'x', 'app.skuza.vodka', 'data')), 'launcher'),
                              (str(local / 'larp' / 'data'), 'runtime')])

    def test_linux_places_from_the_wrapper(self):
        self.assertEqual(V.candidates({'HOME': '/home/p'}, 'linux'), [('/home/p/.local/share/vodka/data', 'linux')])
        self.assertEqual(V.candidates({'HOME': '/home/p', 'XDG_DATA_HOME': '/xdg', 'LARP_LINUX_DATA': '/games/saves',
                                       'LARP_DATA_DIR': 'Z:\\not\\linux'}, 'linux'),
                         [('/games/saves', 'env'), ('/xdg/vodka/data', 'linux'), ('/home/p/.local/share/vodka/data', 'linux')])
        self.assertEqual(V.candidates({'HOME': '/home/p'}, 'other'), [])

    def test_a_broken_launcher_config_is_left_out(self):
        with TemporaryDirectory() as t:
            d = pathlib.Path(t, 'app.skuza.vodka')
            d.mkdir()
            (d / 'launcher-config.json').write_text('{not json', 'utf-8')
            self.assertEqual(V.candidates({'APPDATA': t}, 'windows'), [(str(d / 'data'), 'launcher')])

    def test_the_folder_chosen_at_any_level(self):
        with TemporaryDirectory() as t:
            data = pathlib.Path(t, 'vodka', 'data')
            prov = make_vodka(data, {'SARC0003': xbox_save()})
            for chosen in (data, data.parent, data / '7952987A', data / '7952987A' / 'saves', prov.parent, prov,
                           prov / P.container_folder('SARC0003')):
                self.assertEqual(V.data_root(chosen), data, chosen)

    def test_a_folder_that_isnt_vodkas_is_refused(self):
        with TemporaryDirectory() as t:
            t = pathlib.Path(t)
            (t / 'docs').mkdir()
            (t / 'only' / '7952987A').mkdir(parents=True)            # a title folder with no saves
            (t / 'file' / '7952987A').mkdir(parents=True)
            (t / 'file' / '7952987A' / 'saves').write_bytes(b'x')    # saves is a file
            for chosen in (t / 'docs', t / 'only', t / 'file', t / 'missing', 'relative/path'):
                self.assertIsNone(V.data_root(chosen), chosen)


class ReadOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = pathlib.Path(self.tmp.name, 'data')
        self.a3, self.a15 = xbox_save(), xbox_save('SARC0015', cash=9, title='(Autosave) Gear Up')
        self.prov = make_vodka(self.data, {'SARC0003': self.a3, 'SARC0015': self.a15})

    def test_lists_story_saves_and_changes_nothing(self):
        c = self.prov / P.container_folder('SARC0003')
        commit(c, 1, 'SARC0003', 'SARC0003', story_blobs(xbox_save(title='(Test) Other config')))      # an older version VODKA hasn't pruned
        (c / 'v4').mkdir()
        (c / 'v4' / 'manifest').write_bytes(b'torn')                              # a torn newer one: the v3 stays
        (c / 'v5.new').mkdir()                                                    # a staged write left by a crash
        before = snapshot(self.data)
        got = V.list_saves(self.data)
        self.assertEqual(snapshot(self.data), before)
        self.assertEqual([(s['slot'], s['version'], s['title'], s['supported']) for s in got['saves']],
                         [('SARC0003', 3, '(Test) Slam Dunk', True), ('SARC0015', 3, '(Autosave) Gear Up', True)])
        self.assertEqual(got['saves'][0]['provider'], USER + '/' + SCID)
        self.assertEqual(got['other'], 2)                                         # Player and the settings
        asav, h, v = V.read_slot(self.data, USER + '/' + SCID, 'SARC0003')
        self.assertEqual((asav, h.slot, v['number'], v['highest']), (self.a3, 'SARC0003', 3, 4))

    def test_a_version_without_the_count_file_still_reads(self):
        c = self.prov / P.container_folder('SARC0003')
        (c / 'v3' / 'blobs').unlink()                                             # older VODKA builds wrote none
        self.assertEqual(V.read_slot(self.data, USER + '/' + SCID, 'SARC0003')[0], self.a3)
        (c / 'v3' / 'blobs').write_bytes(struct.pack('<I', 3))                    # a count that disagrees: torn
        self.assertEqual(V.list_saves(self.data)['damaged'], ['SARC0003'])
        with self.assertRaises(V.VodkaError) as e:
            V.read_slot(self.data, USER + '/' + SCID, 'SARC0003')
        self.assertEqual(e.exception.code, 'vodka_damaged')

    def test_another_containers_manifest_in_a_folder_is_not_read(self):
        c = self.prov / P.container_folder('SARC0003')
        (c / 'v3' / 'manifest').write_bytes(P.manifest('SARC0004', 'SARC0004', [X.BLOB_DATA, X.BLOB_HEADER]))
        (c / 'v3' / 'blobs').unlink()
        self.assertIsNone(V.complete(c / 'v3', c.name))

    def test_any_config_folder_name(self):
        data = pathlib.Path(self.tmp.name, 'other')
        make_vodka(data, {'SARC0001': xbox_save('SARC0001')}, provider=(USER, 'default'))
        self.assertEqual([(s['slot'], s['provider']) for s in V.list_saves(data)['saves']], [('SARC0001', USER + '/default')])
        self.assertEqual(V.default_provider(data, 'SARC0007'), USER + '/default')

    def test_legacy_layout_is_listed_not_read(self):
        legacy = self.prov / 'SARC0007'
        legacy.mkdir()
        (legacy / 'Save%20Game%20Data').write_bytes(xbox_save('SARC0007'))
        self.assertEqual(V.list_saves(self.data)['legacy'], ['SARC0007'])

    def test_running_on_linux_from_proc(self):
        with TemporaryDirectory() as proc:
            for pid, cmd in (('1', b'/sbin/init\0'), ('20', b'Z:\\games\\vodka\\vodka.exe\0--console\0series-s\0'),
                             ('self', b'x\0')):
                os.mkdir(os.path.join(proc, pid))
                pathlib.Path(proc, pid, 'cmdline').write_bytes(cmd)
            self.assertTrue(V.running('linux', proc))
            pathlib.Path(proc, '20', 'cmdline').write_bytes(b'/usr/bin/vodka-launcher.exe\0')
            self.assertFalse(V.running('linux', proc))
            self.assertIsNone(V.running('linux', os.path.join(proc, 'missing')))

    def test_running_on_windows_from_tasklist(self):
        out = b'"System Idle Process","0","Services","0","8 K"\r\n"vodka.exe","4242","Console","1","9,000,000 K"\r\n'
        with patch.object(V.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, out, b'')) as run:
            self.assertTrue(V.running('windows'))
        self.assertEqual(run.call_args[0][0][0], 'tasklist')
        with patch.object(V.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, b'"VODKA-LAUNCHER.EXE","1"\r\n', b'')):
            self.assertFalse(V.running('windows'))
        with patch.object(V.subprocess, 'run', side_effect=OSError('no tasklist')):
            self.assertIsNone(V.running('windows'))


class Write(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = pathlib.Path(self.tmp.name, 'data')
        self.backups = pathlib.Path(self.tmp.name, 'sg', 'vodka', 'backups')
        self.a3 = xbox_save()
        self.prov = make_vodka(self.data, {'SARC0003': self.a3, 'SARC0015': xbox_save('SARC0015', 9, '(Autosave) Gear Up')})
        self.rel = USER + '/' + SCID

    def edited(self, cash=123456):
        return X.encode(money_jsav(cash=cash), self.a3, KEYS)

    def test_round_trip_changes_only_the_edited_save(self):
        c = self.prov / P.container_folder('SARC0003')
        # the slot also keeps a blob of its own, which goes into the new version as it is
        (c / 'v3' / '2').write_bytes(b'extra blob')
        (c / 'v3' / 'blobs').write_bytes(struct.pack('<I', 3))
        (c / 'v3' / 'manifest').write_bytes(P.manifest('SARC0003', 'Shown name', [X.BLOB_DATA, X.BLOB_HEADER, 'Thumb']))
        (c / 'v4.new').mkdir()                                                    # a crash's leftover: not touched
        before = snapshot(self.data)
        new = self.edited()
        out = V.write_slot(self.data, self.rel, 'SARC0003', new, self.backups, is_running=False)
        after = snapshot(self.data)
        # nothing of the player's changed or went: everything there before is there, byte for byte
        self.assertEqual({k: after.get(k, 'gone') for k in before}, before)
        added = {k: v for k, v in after.items() if k not in before}
        n = out['version']
        self.assertEqual((out['previous'], n), (3, 5))                           # past v4.new: never on a name in use
        base = '7952987A/saves/%s/%s/' % (USER, SCID) + c.name + '/v%d' % n
        self.assertEqual(added, {base + '/': None, base + '/0': new, base + '/1': X.save_game_header(new),
                                 base + '/2': b'extra blob', base + '/blobs': struct.pack('<I', 3),
                                 base + '/manifest': (c / 'v3' / 'manifest').read_bytes()})
        # the new manifest is the old one byte for byte: name, display name, blob names and order
        self.assertEqual(V.read_slot(self.data, self.rel, 'SARC0003')[0], new)
        self.assertEqual(X.decode(new, KEYS)[0], money_jsav(cash=123456))
        # the copy in Save Garage's data folder is the version replaced, whole
        b = pathlib.Path(out['backup'])
        self.assertEqual(snapshot(b / c.name / 'v3'), snapshot(c / 'v3'))
        self.assertEqual(json.loads((b / 'info.json').read_text())['version'], 3)
        self.assertEqual(sorted(p.name for p in c.iterdir()), ['v3', 'v4.new', 'v5'])

    def test_vodka_running_refuses_and_changes_nothing(self):
        before = snapshot(self.data)
        with self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=True)
        self.assertEqual(e.exception.code, 'vodka_running')
        self.assertEqual(snapshot(self.data), before)
        self.assertFalse(self.backups.exists())

    def test_a_new_slot_is_v1_with_both_blobs(self):
        new = X.encode(money_jsav(cash=5), template(version=X.XBOX, slot='SARC0006', index=6), KEYS)
        out = V.write_slot(self.data, self.rel, 'SARC0006', new, self.backups, is_running=False)
        c = self.prov / P.container_folder('SARC0006')
        self.assertEqual((out['version'], out['new'], out['backup']), (1, True, None))
        self.assertEqual(sorted(os.listdir(c / 'v1')), ['0', '1', 'blobs', 'manifest'])
        self.assertEqual(P.parse_manifest((c / 'v1' / 'manifest').read_bytes()), ['SARC0006', 'SARC0006', X.BLOB_DATA, X.BLOB_HEADER])
        self.assertEqual(V.read_slot(self.data, self.rel, 'SARC0006')[0], new)

    def test_a_slot_folder_with_only_a_staged_first_write(self):
        c = self.prov / P.container_folder('SARC0006')
        (c / 'v1.new').mkdir(parents=True)                                        # VODKA crashed before its first rename
        new = X.encode(money_jsav(cash=5), template(version=X.XBOX, slot='SARC0006', index=6), KEYS)
        out = V.write_slot(self.data, self.rel, 'SARC0006', new, self.backups, is_running=False)
        self.assertEqual((out['version'], out['new']), (2, True))
        self.assertEqual(sorted(os.listdir(c)), ['v1.new', 'v2'])

    def test_a_failed_first_write_leaves_no_slot_folder(self):
        new = X.encode(money_jsav(cash=5), template(version=X.XBOX, slot='SARC0006', index=6), KEYS)
        before = snapshot(self.data)
        with patch.object(V, '_write_flushed', side_effect=OSError(28, 'No space left on device')), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0006', new, self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_disk_full')                    # 1.62.0: said as what it is (vodkawrite-162)
        self.assertEqual(snapshot(self.data), before)

    def test_wrong_slot_damaged_and_legacy_are_refused(self):
        with self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0004', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'platform_slot_mismatch')
        c = self.prov / P.container_folder('SARC0003')
        (c / 'v3' / 'manifest').unlink()
        with self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_damaged')
        (self.prov / 'SARC0008').mkdir()
        legacy = X.encode(money_jsav(), template(version=X.XBOX, slot='SARC0008', index=8), KEYS)
        with self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0008', legacy, self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_legacy')
        with self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, 'nobody/else', 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_no_save')

    def test_a_ps5_container_is_never_written(self):
        ps5 = X.encode(money_jsav(), template(), KEYS)
        with self.assertRaises(X.XboxSaveError):
            V.write_slot(self.data, self.rel, 'SARC0003', ps5, self.backups, is_running=False)

    def test_a_failed_write_leaves_only_vodkas_files(self):
        before = snapshot(self.data)
        real = V._write_flushed
        calls = []

        def fail(path, data):
            calls.append(path)
            if len(calls) == 3:
                raise OSError(28, 'No space left on device')
            return real(path, data)
        with patch.object(V, '_write_flushed', fail), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_disk_full')
        self.assertEqual(snapshot(self.data), before)


    # review161c: a write must refuse when Save Garage can't tell whether VODKA runs (the check failed), not go ahead
    def test_unknown_running_state_refuses_and_changes_nothing(self):
        before = snapshot(self.data)
        with patch.object(V, 'running', return_value=None), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups)
        self.assertEqual(e.exception.code, 'vodka_running')
        self.assertEqual(snapshot(self.data), before)
        self.assertFalse(self.backups.exists())

    def test_a_check_that_sees_no_process_at_all_is_not_an_answer(self):
        with patch.object(V.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, b'', b'')):
            self.assertIsNone(V.running('windows'))
        with TemporaryDirectory() as proc:
            self.assertIsNone(V.running('linux', proc))                            # no /proc entries: nothing was seen

    # review161c: a version that doesn't read back as written must not stay the newest one VODKA loads
    def test_a_write_that_does_not_read_back_is_taken_out_again(self):
        before = snapshot(self.data)
        real = V.read_slot
        with patch.object(V, 'read_slot', lambda *a: (b'not the save',) + real(*a)[1:]), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'xbox_verify_failed')
        after = snapshot(self.data)
        self.assertEqual(after, before)
        new = X.encode(money_jsav(cash=5), template(version=X.XBOX, slot='SARC0006', index=6), KEYS)
        with patch.object(V, 'read_slot', side_effect=V.VodkaError('platform_bad_manifest', 'x')), self.assertRaises(V.VodkaError):
            V.write_slot(self.data, self.rel, 'SARC0006', new, self.backups, is_running=False)
        self.assertEqual(snapshot(self.data), before)                              # no slot folder left either


class VodkaApi(unittest.TestCase):
    """The /api/vodka/ endpoints on a real server, with a synthetic VODKA folder found where VODKA keeps it. The server,
    the made-up keys and the edit come from test_platforms_api's helpers (its tests aren't run again here)."""
    setUpClass = PA.PlatformApi.__dict__['setUpClass']
    with_keys, call, inspect, open, export, save_edit = (PA.PlatformApi.__dict__[k] for k in
                                                          ('with_keys', 'call', 'inspect', 'open', 'export', 'save_edit'))

    def setUp(self):
        PA.PlatformApi.setUp(self)
        self.vdata = pathlib.Path(self.tmp.name, 'vodka-home', 'data')
        self.a3 = xbox_save()
        self.prov = make_vodka(self.vdata, {'SARC0003': self.a3})
        for p in (patch.object(V, 'candidates', return_value=[(str(self.vdata), 'launcher')]),
                  patch.object(V, 'running', return_value=False),
                  patch.object(V, 'system_name', return_value='windows')):
            p.start()
            self.addCleanup(p.stop)

    def vopen(self, slot='SARC0003'):
        code, st = self.call('POST', '/api/vodka/open', {'root': str(self.vdata), 'provider': USER + '/' + SCID, 'slot': slot})
        self.assertEqual(code, 200, st)
        return st

    def test_status_lists_the_saves(self):
        code, s = self.call('GET', '/api/vodka/status')
        self.assertEqual(code, 200, s)
        self.assertEqual((s['supported'], s['experimental'], s['tested'], s['running'], s['keys']), (True, True, False, False, False))
        self.assertEqual([(f['path'], f['how'], [x['slot'] for x in f['saves']]) for f in s['folders']],
                         [(str(self.vdata), 'launcher', ['SARC0003'])])

    def test_open_needs_the_key_file(self):
        code, r = self.call('POST', '/api/vodka/open', {'root': str(self.vdata), 'provider': USER + '/' + SCID, 'slot': 'SARC0003'})
        self.assertEqual((code, r['error']), (409, 'xbox_keys_missing'))

    def test_open_edit_write_back(self):
        self.with_keys()
        st = self.vopen()
        self.assertEqual((st['platform']['source'], st['platform']['slot'], st['platform']['vodka']['version']), ('vodka', 'SARC0003', 3))
        edited = self.save_edit(st, 4242)
        before = snapshot(self.vdata)
        code, out = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata)})
        self.assertEqual(code, 200, out)
        self.assertEqual((out['slot'], out['version'], out['previous'], out['dated'], out['source']), ('SARC0003', 4, 3, True, 'vodka'))
        after = snapshot(self.vdata)
        self.assertEqual({k: after.get(k) for k in before}, before)              # VODKA's files as they were
        asav = V.read_slot(self.vdata, USER + '/' + SCID, 'SARC0003')[0]
        jsav, h = X.decode(asav, KEYS)
        self.assertEqual(jsav, edited)
        self.assertGreater(h.time, X.parse_header(self.a3).time)                 # dated now: the newest save
        self.assertEqual(asav[X.OFF_TITLE:X.OFF_SLOT], self.a3[X.OFF_TITLE:X.OFF_SLOT])
        self.assertTrue(pathlib.Path(out['backup']).is_relative_to(pathlib.Path(self.tmp.name) / 'vodka' / 'backups'))

    def test_unchanged_save_goes_back_byte_for_byte(self):
        self.with_keys()
        st = self.vopen()
        code, out = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata)})
        self.assertEqual(code, 200, out)
        self.assertEqual((out['unchanged'], out['dated']), (True, False))
        self.assertEqual(V.read_slot(self.vdata, USER + '/' + SCID, 'SARC0003')[0], self.a3)

    def test_a_vodka_save_goes_to_xbox_and_ps5(self):
        self.with_keys()
        st = self.vopen()
        self.save_edit(st, 777)
        out, data = self.export(st, target='xbox')
        self.assertEqual((out['source'], out['target']), ('vodka', 'xbox'))
        out, data = self.export(st, target='ps5-container')
        self.assertEqual(X.parse_header(data).version, X.PS5)
        self.assertEqual(X.decode(data, KEYS)[0], money_jsav(cash=777))

    def test_a_ps5_save_goes_into_vodka(self):
        self.with_keys()
        ps5 = X.encode(money_jsav(cash=31337), template(slot='SARC0005', index=5), KEYS)
        info, st = self.open('SARC0005.dat', chives(ps5, b'SARC0005'))
        code, out = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata), 'slot': 'SARC0009'})
        self.assertEqual(code, 200, out)
        self.assertEqual((out['slot'], out['version'], out['new']), ('SARC0009', 1, True))
        asav = V.read_slot(self.vdata, USER + '/' + SCID, 'SARC0009')[0]
        h = X.parse_header(asav)
        self.assertEqual((h.version, h.slot, X.decode(asav, KEYS)[0]), (X.XBOX, 'SARC0009', money_jsav(cash=31337)))

    def test_running_refuses(self):
        self.with_keys()
        st = self.vopen()
        with patch.object(V, 'running', return_value=True):
            code, r = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata)})
        self.assertEqual((code, r['error']), (409, 'vodka_running'))
        self.assertEqual(V.read_slot(self.vdata, USER + '/' + SCID, 'SARC0003')[0], self.a3)

    def test_only_vodka_folders_are_written(self):
        self.with_keys()
        st = self.vopen()
        other = pathlib.Path(self.tmp.name, 'elsewhere')
        make_vodka(other, {'SARC0003': self.a3})
        code, r = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(other)})
        self.assertEqual((code, r['error']), (409, 'vodka_no_folder'))           # never a folder the page made up
        code, r = self.call('POST', '/api/vodka/folder', {'path': str(pathlib.Path(self.tmp.name))})
        self.assertEqual((code, r['error']), (409, 'vodka_not_a_folder'))
        code, s = self.call('POST', '/api/vodka/folder', {'path': str(other / '7952987A')})
        self.assertEqual(code, 200, s)
        self.assertEqual((s['chosen'], s['folders'][0]['how']), (str(other), 'chosen'))
        code, out = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(other)})
        self.assertEqual(code, 200, out)
        code, s = self.call('POST', '/api/vodka/folder', {'forget': True})
        self.assertEqual((code, s['chosen']), (200, None))


    # review161c: a save opened from one of VODKA's config folders goes back into that folder, not into the first folder
    # that has the same slot
    def test_write_back_goes_to_the_config_it_came_from(self):
        self.with_keys()
        other = self.prov.parent / 'zz-config'                                    # a second config folder, after SCID
        commit(other / P.container_folder('SARC0003'), 3, 'SARC0003', 'SARC0003', story_blobs(xbox_save(title='(Test) Other config')))
        code, st = self.call('POST', '/api/vodka/open', {'root': str(self.vdata), 'provider': USER + '/zz-config', 'slot': 'SARC0003'})
        self.assertEqual(code, 200, st)
        self.save_edit(st, 4242)
        code, out = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata)})
        self.assertEqual(code, 200, out)
        self.assertEqual((out['provider'], out['version']), (USER + '/zz-config', 4))
        self.assertEqual(V.read_slot(self.vdata, USER + '/' + SCID, 'SARC0003')[0], self.a3)   # the other config as it was
        self.assertEqual(sorted(os.listdir(other / P.container_folder('SARC0003'))), ['v3', 'v4'])


# ---------------------------------------------------------------- the page
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}


def between(a, b, start=0):
    i = JS.index(a, start)
    return JS[i:JS.index(b, i + len(a))]


def node(script, *args):
    return json.loads(nodescript.run(['node', '-e', script, *args], capture_output=True, text=True, check=True).stdout)


class Texts(HTMLParser):
    """The text nodes i18n.js translates: those outside data-no-i18n (and script, style, input)."""
    VOID = {'input', 'br', 'img', 'hr', 'meta', 'link'}

    def __init__(self):
        super().__init__()
        self.stack, self.out = [], []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        self.stack.append(any(k == 'data-no-i18n' for k, _ in attrs) or tag in ('script', 'style', 'textarea', 'select', 'option'))

    def handle_endtag(self, tag):
        if tag not in self.VOID and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        t = re.sub(r'\s+', ' ', data).strip()
        if t and not any(self.stack) and re.search(r'[A-Za-z]{2}', t):
            self.out.append(t)


def texts(html):
    p = Texts()
    p.feed(html)
    return p.out


ERR_CODES = ('vodka_not_a_folder', 'vodka_no_folder', 'vodka_running', 'vodka_no_saves_yet', 'vodka_damaged', 'vodka_legacy',
             'vodka_no_save', 'vodka_backup_failed')
RISK = 'Experimental, not tested with VODKA by players yet'


class Page(unittest.TestCase):
    def test_connect_offers_vodka_beside_the_consoles(self):
        local = re.search(r"const pcLocalChoice = \(\) => (.*?)` : '';", JS, re.S).group(1)
        self.assertIn('${localFold()}${vodkaChoice()}</div>', local)            # Choose your console, Windows
        ps = between('  function viewPSConnect() {', '\n  }\n')
        self.assertIn('${localFold()}${vodkaConnect()}</div>', ps)                # Find your PS5, Windows and Linux
        self.assertIn("const vodkaHere = () => onThisComputer() && vodka?.supported === true;", JS)
        self.assertIn("if (a === 'vodka-pick') { findGo({open: 'vodka'}); return; }", JS)

    def test_vodka_is_a_destination_for_a_file_and_a_download(self):
        self.assertIn("${['ps5', ...XBOX_FORMAT, ...vodkaDests()].map(d => destPick('local',", JS)
        self.assertIn("${[...XBOX_FORMAT, ...vodkaDests()].map(d => destPick('download',", JS)
        self.assertIn("if (dest === 'vodka') return vodkaOut(where, {P, slot, slotPick, unsaved, keys, off, busy, err});", JS)
        self.assertIn("vodka: 'VODKA'};", JS)
        self.assertIn("await api('/api/vodka/write', body)", JS)
        self.assertIn("await api('/api/vodka/open', {root: b.dataset.root, provider: b.dataset.provider, slot: b.dataset.slot})", JS)

    def test_find_a_feature(self):
        find = between('const FIND = [', '  // the problems players')
        m = re.search(r"\['VODKA on this PC', \['Connect'\], '([^']*)', \{view: 'connect', open: 'vodka', find: 'VODKA on this PC'\}\]", find)
        self.assertTrue(m)
        for w in ('vodka', 'pc port', 'larp', 'pc save'):
            self.assertIn(w, m.group(1))
        for code, d in LANGS.items():
            self.assertTrue(d.get(m.group(1)) and 'vodka' in d[m.group(1)], code)

    def test_error_texts_in_every_language(self):
        for code in ERR_CODES:
            m = re.search(r"\n    %s: '([^']*)'," % code, JS)
            self.assertTrue(m, code)
            self.assertNotIn('—', m.group(1))
            for lang, d in LANGS.items():
                self.assertTrue(d.get(m.group(1)) and d[m.group(1)] != m.group(1), (lang, code))
                self.assertEqual('VODKA' in d[m.group(1)], 'VODKA' in m.group(1), (lang, code))
        self.assertIn('    vodka_too_big: PLAT_BIG,', JS)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_panels_render_and_every_text_is_translated(self):
        block = between('  let vodka = null, vodkaAsked = false', '  // 1.61.x (importfind-161')
        script = r"""let here = true, keys = true, busy = false;
const onThisComputer = () => here, ic = n => '', esc = s => String(s ?? ''), T = s => s, running = () => busy;
const keysReady = () => keys, keysBody = () => '', swap = () => {}, platRedraw = () => {}, renderMain = () => {}, $$ = () => [];
const riskTag = r => r === 'vodka' ? '<span class="risk caution">""" + RISK + r"""</span>' : '';
const slotText = s => s === 'SARC0015' ? 'Autosave' : 'Save ' + Number(s.slice(4));
const missionName = s => String(s.subtitle).replace(/^\(Autosave\)\s*/, '');
const problemCard = c => `<div class="pb-card">${c}</div>`, platErr = c => c;
const S = {keep: {}, state: {platform: null}}, api = () => new Promise(() => {});
""" + block + r"""
const out = {};
vodka = null; out.unknown = [vodkaChoice(), vodkaConnect(), vodkaFold()];
const sv = (slot, title) => ({slot, title, provider: '0009000000000001/x', supported: true});
vodka = {supported: true, system: 'windows', running: false, chosen: null, keys: true,
         folders: [{path: 'C:\\Users\\p\\AppData\\Roaming\\app.skuza.vodka\\data', how: 'launcher', legacy: ['SARC0002'],
                    saves: [sv('SARC0003', '(Test) Slam Dunk'), sv('SARC0015', '(Autosave) Gear Up')]}, {path: 'D:\\v\\data', how: 'chosen', saves: [], legacy: []}]};
S.keep.vodka = true;
out.choice = vodkaChoice(); out.connect = vodkaConnect();
keys = false; vodka.running = true; vodka.chosen = 'D:\\v\\data'; vodkaErr = 'vodka_running'; out.body = vodkaBody(); keys = true;
vodka.folders = []; vodka.running = false; vodkaErr = null; out.none = vodkaBody(); out.outNone = vodkaOut('local', {P: {}, slot: 'SARC0003'});
vodka.folders = [{path: 'C:\\d', saves: [sv('SARC0003', 't')], legacy: []}];
const o = {P: {result: null}, slot: 'SARC0003', slotPick: '<label>Save slot</label>', unsaved: '', keys: '', off: '', busy: false, err: ''};
out.outHas = vodkaOut('local', o);
out.outNew = vodkaOut('download', Object.assign({}, o, {slot: 'SARC0009'}));
vodka.running = true; out.outRun = vodkaOut('local', o); vodka.running = false;
o.P.result = {target: 'vodka', slot: 'SARC0003', version: 4, backup: 'C:\\SaveGarage\\vodka\\backups\\x'};
out.outDone = vodkaOut('local', o);
here = false; out.web = [vodkaChoice(), vodkaConnect(), vodkaFold(), vodkaDests().length];
here = true; vodka = {supported: false, folders: []}; out.mac = [vodkaChoice(), vodkaConnect(), vodkaDests().length];
console.log(JSON.stringify(out));"""
        out = node(script)
        self.assertEqual(out['unknown'], ['', '', ''])                          # nothing until the status says so
        self.assertIn('data-act="vodka-pick"', out['choice'])
        self.assertIn('VODKA on this PC', out['choice'])
        self.assertIn(RISK, out['choice'])
        self.assertIn('data-keep="vodka" open', out['choice'])
        for row in ('data-slot="SARC0003"', 'data-slot="SARC0015"'):
            self.assertIn(row, out['choice'])
        self.assertIn('data-root="C:\\Users\\p\\AppData\\Roaming\\app.skuza.vodka\\data"', out['choice'])
        self.assertIn('data-act="vodka-pick"', out['connect'])
        self.assertIn('VODKA is running.', out['body'])
        self.assertIn('Opening a VODKA save needs the key file', out['body'])
        self.assertRegex(out['body'], r'data-act="vodka-open"[^>]*disabled')    # no key file: Open waits
        self.assertIn('<div class="pb-card">vodka_running</div>', out['body'])
        self.assertIn('data-act="vodka-forget"', out['body'])
        self.assertIn('data-form="vodka-folder"', out['none'])
        self.assertIn('data-keep="vodkaFolder" open', out['none'])               # nothing found: the folder chooser is open
        self.assertIn('placeholder="%APPDATA%', out['none'])
        self.assertIn('choose VODKA’s save folder', out['outNone'])
        self.assertIn('This replaces the save in that slot.', out['outHas'])
        self.assertIn('That slot is empty in VODKA', out['outNew'])
        self.assertRegex(out['outHas'], r'data-act="vodka-write" data-where="local"\s*>')
        self.assertRegex(out['outRun'], r'data-act="vodka-write" data-where="local" disabled')
        self.assertIn('The save is in VODKA’s saves.', out['outDone'])
        self.assertEqual(out['web'], ['', '', '', 0])                             # the website: none of it
        self.assertEqual(out['mac'], ['', '', 0])                                 # where VODKA doesn't run
        seen = set()
        for k in ('choice', 'body', 'none', 'outNone', 'outHas', 'outNew', 'outRun', 'outDone'):
            for t in texts(out[k]):
                if t.startswith(('Save ', 'Autosave')) and len(t) < 12 or t.startswith('vodka_'):
                    continue                                                      # slot names (elsewhere), the stub's code
                seen.add(t)
        self.assertGreater(len(seen), 30)
        for t in sorted(seen):
            self.assertNotIn('—', t)
            for lang, d in LANGS.items():
                self.assertTrue(d.get(t) and (d[t] != t or t == 'VODKA'), (lang, t))


if __name__ == '__main__':
    unittest.main()
