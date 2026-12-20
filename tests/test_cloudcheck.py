"""Check my saves for cloud problems (engine/cloudcheck.py, app.cloud_check, app.job_repack; 1.51.0, hotcrispy's
CE-100028-1 on 1.50.0 after send-backs with versions before 1.49.0): what an older send-back left in the saves of a
download (an unpacked save, the room it left, an image its param.sfo doesn't declare, an image bigger than the game's),
and the one action that re-packs only the flagged saves through the send-back's own steps. Synthetic folders laid out as
GarlicSaves' decrypt gives them; no GarlicSaves, no PS5."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import shutil
import struct
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import cloudcheck as C
import encsave as E
import localworker
import xboxsave as X
from test_cloud_alloc import BLOCK, folder, pfs_image
from test_platforms import money_jsav
from test_encrypted_saves import asav_of

MANUAL = 'sdimg_SAVEDATASARC0003'
AUTO = 'sdimg_sce_sdmemory'


def unpacked(asav):
    """The container as a pre-1.49.0 send-back left it: the save stored uncompressed (stored length = decoded length)."""
    out = bytearray(asav)
    decoded = struct.unpack_from('<I', out, X.OFF_DECODED)[0]
    struct.pack_into('<I', out, X.OFF_CLEAR, decoded)
    return bytes(out)


def slot(root, name=MANUAL, savedata=64, system=64, blocks=128, image_blocks=None, shape='packed'):
    """A decrypted slot folder (dec/<name>) and its downloaded image (orig/<name>). shape: 'packed' as the game writes
    it, 'unpacked' (stored uncompressed), 'room' (packed, in a file far bigger than it needs)."""
    root = pathlib.Path(root)
    top = folder(root / 'dec', savedata, system, blocks, name=name)
    inner = E.inner_name(name)
    if inner != 'SARC0003':
        (top / 'SARC0003').rename(top / inner)
    asav = asav_of(name, money_jsav())
    if shape == 'unpacked':
        asav = unpacked(asav)
    elif shape == 'room':
        asav = asav + bytes(3 * len(asav) + 2 * E.SLOT_SLACK)
    (top / 'chives.dat').write_bytes(localworker._slayer_wrap(inner, asav))
    (root / 'orig').mkdir(exist_ok=True)
    (root / 'orig' / name).write_bytes(pfs_image(image_blocks or blocks))
    return top


def codes(row):
    return [p['code'] for p in row['problems']]


class Slot(unittest.TestCase):
    def test_a_save_as_the_game_writes_it_has_nothing(self):
        with TemporaryDirectory() as d:
            top = slot(d)
            r = C.check_slot(MANUAL, str(top), str(pathlib.Path(d, 'orig', MANUAL)))
            self.assertEqual(codes(r), [])
            self.assertFalse(r['flagged'] or r['fixable'])
            self.assertTrue(r['container']['packed'])
            self.assertEqual((r['imageBytes'], r['normalBytes'], r['declaredBytes']), (128 * BLOCK,) * 3)

    def test_an_unpacked_save_is_flagged_and_fixable(self):
        with TemporaryDirectory() as d:
            r = C.check_slot(MANUAL, str(slot(d, shape='unpacked')))
            self.assertEqual(codes(r), ['unpacked'])
            self.assertTrue(r['flagged'] and r['fixable'])
            self.assertFalse(r['container']['packed'])

    def test_room_an_older_send_back_left(self):
        with TemporaryDirectory() as d:
            r = C.check_slot(MANUAL, str(slot(d, shape='room')))
            self.assertEqual(codes(r), ['room'])
            self.assertTrue(r['fixable'])
            self.assertGreater(r['container']['file'], C.ROOM_FACTOR * r['container']['want'])

    def test_room_is_what_roomy_chives_would_give(self):
        # the estimate from the container's own end is what encsave.slot_for gives the save packed, within its slack
        with TemporaryDirectory() as d:
            top = slot(d)
            c = C._container(str(top), 'SARC0003')
            want = E.slot_for(money_jsav())
            self.assertLess(abs(c['want'] - want), E.SLOT_SLACK)

    def test_the_known_allocation_pattern_is_fixable(self):
        # someasshole's: one SYSTEM_BLOCKS region more than declared (32 + 64 for 160 blocks), which 1.50.0 repairs
        with TemporaryDirectory() as d:
            r = C.check_slot(MANUAL, str(slot(d, savedata=32, system=64, blocks=160)), str(pathlib.Path(d, 'orig', MANUAL)))
            self.assertEqual(codes(r), ['allocation_repair', 'oversized'])
            self.assertTrue(r['fixable'])
            self.assertEqual(r['allocation'], 'repair')

    def test_another_mismatch_is_flagged_but_not_fixable(self):
        with TemporaryDirectory() as d:
            r = C.check_slot(MANUAL, str(slot(d, savedata=64, system=64, blocks=163)), str(pathlib.Path(d, 'orig', MANUAL)))
            self.assertEqual(codes(r), ['allocation_mismatch', 'oversized'])
            self.assertTrue(r['flagged'])
            self.assertFalse(r['fixable'])

    def test_a_data_region_the_worker_cannot_finish_is_not_a_cloud_fix(self):
        # 1.57.0: 99 + 64 in 163 blocks is made 160 at the next encrypt so the worker can finish it (encsave
        # 'align'); that is no allocation problem for the cloud, and a re-pack isn't offered for it
        with TemporaryDirectory() as d:
            r = C.check_slot(MANUAL, str(slot(d, savedata=99, system=64, blocks=163)), str(pathlib.Path(d, 'orig', MANUAL)))
            self.assertEqual((r['allocation'], codes(r), r['fixable']), ('align', ['oversized'], False))

    def test_a_bigger_image_declared_as_such_is_only_oversized(self):
        with TemporaryDirectory() as d:
            r = C.check_slot(MANUAL, str(slot(d, savedata=96, system=64, blocks=160)), str(pathlib.Path(d, 'orig', MANUAL)))
            self.assertEqual(codes(r), ['oversized'])
            self.assertFalse(r['fixable'])

    def test_repacked_image_still_reports_its_oversized_transfer_copy(self):
        with TemporaryDirectory() as d:
            top = slot(d, savedata=96, system=64, blocks=160)
            report = C.check([(MANUAL, str(top), True)], None, str(pathlib.Path(d, 'orig')))
            row = report['slots'][0]
            self.assertTrue(row['repacked'])
            self.assertEqual(codes(row), ['oversized'])
            self.assertFalse(row['fixable'])

    def test_a_repacked_image_of_the_games_size_is_done(self):
        with TemporaryDirectory() as d:
            top = slot(d)
            for lib in (str(pathlib.Path(d, 'orig')), None, str(pathlib.Path(d, 'nowhere'))):
                row = C.check([(MANUAL, str(top), True)], None, lib)['slots'][0]
                self.assertEqual((row['repacked'], codes(row), row['flagged'], row['fixable']), (True, [], False, False))

    def test_the_autosave(self):
        with TemporaryDirectory() as d:
            r = C.check_slot(AUTO, str(slot(d, AUTO, 160, 160, 320)), str(pathlib.Path(d, 'orig', AUTO)))
            self.assertEqual((codes(r), r['kind'], r['normalBytes']), ([], 'autosave', 20 * 1024 * 1024))
            self.assertIsNone(r['container']['want'])                     # its 2 MiB file is fixed
        with TemporaryDirectory() as d:
            r = C.check_slot(AUTO, str(slot(d, AUTO, 160, 160, 320, shape='unpacked')))
            self.assertEqual(codes(r), ['unpacked'])

    def test_nothing_is_changed(self):
        with TemporaryDirectory() as d:
            top = slot(d, savedata=32, system=64, blocks=160, shape='unpacked')
            before = {p: p.read_bytes() for p in pathlib.Path(d).rglob('*') if p.is_file()}
            C.check_slot(MANUAL, str(top), str(pathlib.Path(d, 'orig', MANUAL)))
            self.assertEqual(before, {p: p.read_bytes() for p in pathlib.Path(d).rglob('*') if p.is_file()})

    def test_a_folder_without_a_container_or_geometry(self):
        with TemporaryDirectory() as d:
            top = slot(d)
            (top / 'chives.dat').write_bytes(b'not a wrapper')
            (top / 'chives.json').write_text('{}')
            r = C.check_slot(MANUAL, str(top))
            self.assertIsNone(r['container'])
            self.assertEqual((codes(r), r['allocation']), ([], 'unchecked'))


class Download(unittest.TestCase):
    def test_every_slot_with_totals(self):
        with TemporaryDirectory() as d:
            a = slot(d, 'sdimg_SAVEDATASARC0001')
            b = slot(d, 'sdimg_SAVEDATASARC0002', shape='unpacked')
            c = slot(d, 'sdimg_SAVEDATASARC0004', savedata=64, system=64, blocks=163)
            lib = pathlib.Path(d, 'lib')
            lib.mkdir()
            for n in ('sdimg_SAVEDATASARC0001', 'sdimg_SAVEDATASARC0002'):
                shutil.copy(pathlib.Path(d, 'orig', n), lib / n)
            rep = C.check([('sdimg_SAVEDATASARC0001', str(a), False), ('sdimg_SAVEDATASARC0002', str(b), False),
                           ('sdimg_SAVEDATASARC0004', str(c), False), ('sdimg_SAVEDATASARC0005', str(a), True)],
                          str(pathlib.Path(d, 'orig')), str(lib))
            self.assertEqual((rep['flagged'], rep['fixable']), (2, 1))
            self.assertEqual(rep['totalBytes'], 2 * 128 * BLOCK)
            self.assertEqual(rep['fullSetBytes'], (20 + 15 * 8) * 1024 * 1024)
            rows = {r['file']: r for r in C.public(rep)['slots']}
            self.assertTrue(rows['sdimg_SAVEDATASARC0005']['repacked'])     # already through 1.49.0 and 1.50.0
            self.assertEqual(rows['sdimg_SAVEDATASARC0004']['unfixable'], ['allocation_mismatch', 'oversized'])
            self.assertEqual(rows['sdimg_SAVEDATASARC0002']['problems'], ['unpacked'])
            self.assertNotIn('account', json.dumps(C.public(rep)).lower())


class Repack(unittest.TestCase):
    """app.cloud_check and app.job_repack on a download: only the flagged, fixable saves go through the send-back's own
    encrypt (encrypt_and_import), with the save file unchanged; the others stay as downloaded."""

    def run_app(self, d, fn):
        d = pathlib.Path(d)
        sess = d / 'sess'
        tops = {}
        for name, kw in (('sdimg_SAVEDATASARC0001', {}), ('sdimg_SAVEDATASARC0002', {'shape': 'unpacked'}),
                         ('sdimg_SAVEDATASARC0004', {'blocks': 163}), ('sdimg_SAVEDATASARC0006', {'savedata': 32, 'system': 64, 'blocks': 160})):
            tops[name] = slot(sess, name, **kw)
        slots = [{'file': n, 'inner': E.inner_name(n), 'dir': str(t), 'account': '00', 'modified': False, 'changes': [],
                  'applied': None} for n, t in tops.items()]
        calls = []

        def enc(mod, sl):                       # 1.56.0: the folder made ready here, encrypted at the send-back
            calls.append((sl['file'], pathlib.Path(mod), (pathlib.Path(mod) / sl['inner']).read_bytes()))
        with patch.dict(app.STATE, {'session': str(sess), 'slots': slots, 'localEdit': False, 'selectionId': 'sel',
                                    'user': {'id': 'u1'}, 'title': 'PPSA01547', 'readyToUpload': False}), \
                patch.object(app, 'prepare_encrypt', enc), patch.object(app, 'encrypt_slot', side_effect=AssertionError('no encrypt here')), \
                patch.object(app, 'stage'), patch.object(app, 'log'):
            out = fn()
            state = {'ready': app.STATE['readyToUpload'], 'slots': [dict(s) for s in app.STATE['slots']]}
        return out, calls, state, sess

    def test_the_check(self):
        with TemporaryDirectory() as d:
            rep, calls, state, sess = self.run_app(d, app.cloud_check)
            rows = {r['file']: r for r in rep['slots']}
            self.assertEqual(rows['sdimg_SAVEDATASARC0002']['problems'], ['unpacked'])
            self.assertEqual(rows['sdimg_SAVEDATASARC0004']['unfixable'], ['allocation_mismatch', 'oversized'])
            self.assertTrue(rows['sdimg_SAVEDATASARC0006']['fixable'])
            self.assertFalse(rows['sdimg_SAVEDATASARC0001']['flagged'])
            self.assertEqual(calls, [])

    def test_only_the_fixable_saves_are_repacked(self):
        with TemporaryDirectory() as d:
            todo = ['sdimg_SAVEDATASARC0002', 'sdimg_SAVEDATASARC0006']
            _, calls, state, sess = self.run_app(d, lambda: app.job_repack(todo, 'sel'))
            self.assertEqual([c[0] for c in calls], todo)
            for name, mod, data in calls:
                # checked on the copy made beside its place, before it takes it (1.57.0, issue #276)
                self.assertEqual(mod, sess / 'mod' / ('.%s.part' % name))
                self.assertEqual(data, money_jsav())                      # the save file as it was downloaded
                self.assertEqual((sess / 'mod' / name / E.inner_name(name)).read_bytes(), money_jsav())
            self.assertTrue(state['ready'])
            by = {s['file']: s for s in state['slots']}
            self.assertTrue(by['sdimg_SAVEDATASARC0002']['modified'])
            self.assertEqual(by['sdimg_SAVEDATASARC0002']['changes'][0]['label'], app.REPACK_LABEL)
            self.assertFalse(by['sdimg_SAVEDATASARC0001']['modified'])
            self.assertEqual(app.saved_edits(sess, 'sdimg_SAVEDATASARC0006'),
                             ({}, [{'kind': 'stat', 'label': app.REPACK_LABEL, 'from': '', 'to': 'done'}]))
            self.assertEqual(sorted(p.name for p in (sess / 'mod').glob('*' + app.ENCRYPT_PENDING)),
                             [n + app.ENCRYPT_PENDING for n in todo])     # encrypted at the send-back

    def test_refusals(self):
        with TemporaryDirectory() as d:
            for n, (files, sel, code) in enumerate(((['sdimg_SAVEDATASARC0004'], 'sel', 'cloud_not_fixable'),       # can't be fixed
                                     (['sdimg_SAVEDATASARC0001'], 'sel', 'cloud_not_fixable'),       # nothing wrong
                                     (['sdimg_SAVEDATASARC0002', 'nope'], 'sel', 'cloud_not_fixable'),
                                     (['sdimg_SAVEDATASARC0002'], 'other', 'selection_changed'))):
                def go():
                    with self.assertRaises(app.Fail) as e:
                        app.job_repack(files, sel)
                    return e.exception.code
                got, calls, state, _ = self.run_app(pathlib.Path(d, str(n)), go)
                self.assertEqual(got, code)
                self.assertEqual(calls, [])
                self.assertFalse(state['ready'])

    def test_no_download(self):
        with patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False}):
            with self.assertRaises(app.Fail) as e:
                app.cloud_check()
        self.assertEqual(e.exception.code, 'no_slot')


class Page(unittest.TestCase):
    """The page's texts for the check: in every language, no em dash, and the routes it uses."""
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def test_texts_in_every_language(self):
        m = re.search(r"const CLOUD_PROBLEM = \{(.*?)\};", self.JS, re.S)
        problems = re.findall(r": '([^']+)'", m.group(1))
        self.assertEqual(len(problems), 6)
        # as ui/i18n.js keys them: a number (3, 1.49 of 1.49.0) becomes {n}
        keys = [re.sub(r'\b1\.(49|50)\.0', '{1}.0' if 'times' in t else '{0}.0', t).replace('about 3 times', 'about {0} times')
                for t in problems]
        keys += ['Check my saves for cloud problems', 'What a re-pack does', 'Checking your saves…', 'Check my saves again',
                 'Re-packing the save for PS Plus cloud', 'Re-packed for PS Plus cloud', 'Re-pack {0} save', 'Re-pack {0} saves',
                 'No cloud problems found in the save of this download.', 'No cloud problems found in the {0} saves of this download.',
                 'No plate saved', 'No plate yet', 'License plate', 'Customize']
        for k in keys:
            self.assertNotIn('—', k)
        for path in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(path.read_text('utf-8'))
            for k in keys:
                self.assertIn(k, d, '%s: %s' % (path.name, k[:60]))
                self.assertNotIn('—', d[k], path.name)
                self.assertEqual(sorted(re.findall(r'\{\d\}', k)), sorted(re.findall(r'\{\d\}', d[k])), path.name)

    def test_routes(self):
        self.assertIn("'/api/cloud-check'", self.JS)
        self.assertIn("act('/api/cloud-fix'", self.JS)
        self.assertIn('/api/cloud-fix', app.NEEDS_SIGNIN)
        self.assertIn('cloud_not_fixable', self.JS)


if __name__ == '__main__':
    unittest.main()
