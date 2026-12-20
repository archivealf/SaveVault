"""The image's allocation (engine/encsave.normalize_allocation, check_allocation_result; app.normalize_allocation): a PS5
save image is SAVEDATA_BLOCKS + SYSTEM_BLOCKS blocks of 64 KiB, the counts in its param.sfo. someasshole (TwistIt) found
rebuilt saves whose image was one SYSTEM_BLOCKS region bigger than declared, which wouldn't download back from PS Plus
cloud storage (CE-100028-1), and that setting SAVEDATA_BLOCKS to image - system fixed it. Offline: synthetic folders laid
out as GarlicSaves' decrypt gives them, no GarlicSaves, no PS5."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import struct
import unittest
import zipfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import encsave as E
from test_platforms import money_jsav
import localworker
from test_encrypted_saves import Api, Backend, ICON, KEYSTONE, ZERO, asav_of, image, sfo

BLOCK = 0x10000
ACCOUNT = bytes.fromhex('1122334455667788')


def counts_sfo(savedata, system, account=ACCOUNT):
    """param.sfo as GTA VI's, with the two block counts set."""
    raw = bytearray(sfo(account))
    for key, fmt, ln, at in E._sfo_entries(bytes(raw)):
        if key == 'SAVEDATA_BLOCKS':
            struct.pack_into('<Q', raw, at, savedata)
        elif key == 'SYSTEM_BLOCKS':
            struct.pack_into('<Q', raw, at, system)
    return bytes(raw)


def layout(blocks, system=None, savedata=None, mode=13, version=2, fs_ext=None, platform='PS5', sfo_copy=True):
    """chives.json as GarlicSaves' decrypt writes it (the newer form carries an "sfo" copy of the counts)."""
    out = {'schema_version': 1, 'platform': platform, 'title_id': 'PPSA01547', 'save_directory': 'SAVEDATASARC0003',
           'save_format': 'ppr', 'encrypted_name': 'sdimg_SAVEDATASARC0003', 'original_image_size_bytes': blocks * BLOCK,
           'pfs': {'version': version, 'block_size_bytes': BLOCK, 'block_count': blocks, 'mode_raw': mode,
                   'backup_header_count': 1, 'fs_ext': system if fs_ext is None else fs_ext}}
    if sfo_copy and savedata is not None:
        out['sfo'] = {'savedata_blocks': savedata, 'system_blocks': system}
    return out


def pfs_image(blocks):
    """An encrypted image as a PS5 holds it: the plain PFS header with its block count at 0x38."""
    b = bytearray(image(blocks * BLOCK))
    struct.pack_into('<IIQ', b, 0x20, BLOCK, 1, 1)
    struct.pack_into('<Q', b, 0x38, blocks)
    return bytes(b)


def folder(root, savedata, system, blocks, name='sdimg_SAVEDATASARC0003', **kw):
    top = pathlib.Path(root) / name
    (top / 'sce_sys').mkdir(parents=True)
    (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(savedata, system))
    (top / 'sce_sys' / 'keystone').write_bytes(KEYSTONE)
    (top / 'sce_sys' / 'icon0.png').write_bytes(ICON)
    (top / 'SARC0003').write_bytes(money_jsav())
    (top / 'chives.dat').write_bytes(localworker._slayer_wrap('SARC0003', asav_of(name, money_jsav())))
    (top / 'chives.json').write_text(json.dumps(layout(blocks, system, savedata, **kw), indent=2))
    return top


def snapshot(top):
    return {p.relative_to(top).as_posix(): p.read_bytes() for p in sorted(pathlib.Path(top).rglob('*')) if p.is_file()}


class Counts(unittest.TestCase):
    def test_read_and_set(self):
        raw = counts_sfo(64, 64)
        self.assertEqual(E.sfo_blocks(raw), (64, 64))
        new = E.with_savedata_blocks(raw, 128)
        self.assertEqual(E.sfo_blocks(new), (128, 64))
        self.assertEqual(sum(a != b for a, b in zip(raw, new)), 1)          # 64 -> 128 is one byte of the eight
        self.assertEqual(len(new), len(raw))
        self.assertEqual(E.account_of(new), ACCOUNT.hex())

    def test_malformed_tables(self):
        with self.assertRaises(E.EncSaveError) as c:
            E.sfo_blocks(b'\0PSF' + bytes(4))
        self.assertEqual(c.exception.code, 'enc_bad_sfo')
        with self.assertRaises(E.EncSaveError):
            E.sfo_blocks(b'NOPE' + bytes(60))
        raw = bytearray(counts_sfo(64, 64))
        for key, fmt, ln, at in E._sfo_entries(bytes(raw)):
            if key == 'SYSTEM_BLOCKS':                                     # a count that isn't 8 raw bytes
                struct.pack_into('<H', raw, 20 + 16 * [k for k, *_ in E._sfo_entries(bytes(raw))].index(key) + 2, 0x204)
        self.assertIsNone(E.sfo_blocks(bytes(raw)))


class Normalize(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def test_as_declared_is_left_alone(self):
        for s, y, n in ((64, 64, 128), (160, 160, 320), (48, 48, 96)):     # manual, Autosave, Player: game-written
            top = folder(self.root / str(n), s, y, n)
            before = snapshot(top)
            r = E.normalize_allocation(str(top))
            self.assertEqual((r['status'], r['newSavedata'], r['imageBytes']), ('ok', s, n * BLOCK))
            self.assertEqual(snapshot(top), before)

    def test_the_known_repair(self):
        top = folder(self.root, 32, 64, 160)                               # someasshole's case: 32 + 64 declared, 160
        before = snapshot(top)
        r = E.normalize_allocation(str(top))
        self.assertEqual((r['status'], r['savedata'], r['system'], r['newSavedata']), ('repaired', 32, 64, 96))
        after = snapshot(top)
        self.assertEqual(E.sfo_blocks(after['sce_sys/param.sfo']), (96, 64))
        self.assertEqual(after['sce_sys/param.sfo'], E.with_savedata_blocks(before['sce_sys/param.sfo'], 96))
        self.assertEqual(E.account_of(after['sce_sys/param.sfo']), ACCOUNT.hex())
        self.assertEqual(json.loads(after['chives.json'])['sfo'], {'savedata_blocks': 96, 'system_blocks': 64})
        changed = {k for k in before if before[k] != after[k]}
        self.assertEqual(changed, {'sce_sys/param.sfo', 'chives.json'})   # the save, keystone, icon, template kept
        geo = json.loads(after['chives.json'])
        geo.pop('sfo')
        old = json.loads(before['chives.json'])
        old.pop('sfo')
        self.assertEqual(geo, old)                                          # the geometry itself is never changed
        self.assertEqual(E.normalize_allocation(str(top))['status'], 'ok')  # idempotent
        self.assertEqual(snapshot(top), after)

    def test_the_repair_on_our_counts(self):
        top = folder(self.root, 64, 64, 192, sfo_copy=False)               # an older decrypt: no "sfo" copy
        r = E.normalize_allocation(str(top))
        self.assertEqual((r['status'], r['newSavedata']), ('repaired', 128))
        self.assertEqual(E.sfo_blocks((top / 'sce_sys' / 'param.sfo').read_bytes()), (128, 64))
        self.assertNotIn('sfo', json.loads((top / 'chives.json').read_text()))

    def test_anything_else_is_left_as_it_is(self):
        # 'other size': 176 blocks, a whole data region (163, ~10.2 MiB as in pull request #87, has one of 99, which the
        # encrypt worker can't finish: refused, test_cow_geometry.DataRegion)
        cases = {'other size': dict(savedata=64, system=64, blocks=176),
                 'smaller': dict(savedata=64, system=64, blocks=96),
                 'mode': dict(savedata=32, system=64, blocks=160, mode=12),
                 'system region': dict(savedata=32, system=64, blocks=160, fs_ext=32)}
        for why, kw in cases.items():
            with self.subTest(why):
                top = folder(self.root / why, **kw)
                before = snapshot(top)
                r = E.normalize_allocation(str(top))                        # never guessed at, never refused
                self.assertEqual((r['status'], r['newSavedata']), ('mismatch', kw['savedata']))
                self.assertIn('%d blocks' % kw['blocks'], r['why'])
                self.assertEqual(snapshot(top), before)
                self.assertIn('not a known pattern', E.allocation_line('x', r))
        top = folder(self.root / 'version', 32, 64, 160, version=1)       # a PFS version the encrypt worker refuses:
        before = snapshot(top)                                             # never sent, never changed (test_cow_geometry)
        with self.assertRaises(E.EncSaveError) as c:
            E.normalize_allocation(str(top))
        self.assertEqual(c.exception.code, 'enc_cow_layout')
        self.assertEqual(E.check_allocation(str(top))['status'], 'mismatch')
        self.assertEqual(snapshot(top), before)
        top = folder(self.root / 'copy', 64, 64, 128)                      # chives.json's copy of the counts disagrees
        geo = json.loads((top / 'chives.json').read_text())
        geo['sfo']['savedata_blocks'] = 32
        (top / 'chives.json').write_text(json.dumps(geo))
        self.assertEqual(E.check_allocation(str(top))['status'], 'mismatch')

    def test_a_layout_that_contradicts_itself_is_refused(self):
        top = folder(self.root, 64, 64, 128)
        geo = layout(128, 64, 64)                                           # a size that isn't its block count
        geo['original_image_size_bytes'] += BLOCK
        (top / 'chives.json').write_text(json.dumps(geo))
        with self.assertRaises(E.EncSaveError) as c:
            E.normalize_allocation(str(top))
        self.assertEqual(c.exception.code, 'enc_bad_layout')
        geo = layout(128, 64, 64)
        geo['pfs']['block_size_bytes'] = 0x8000
        geo['original_image_size_bytes'] = 128 * 0x8000
        (top / 'chives.json').write_text(json.dumps(geo))
        with self.assertRaises(E.EncSaveError):
            E.check_allocation(str(top))

    def test_unknown_geometry_is_unchecked(self):
        top = folder(self.root, 64, 64, 128)
        before = snapshot(top)
        for doc in ({'original_image_size_bytes': 8388608}, layout(192, 64, 64, platform='PS4'), {}):
            (top / 'chives.json').write_text(json.dumps(doc))
            self.assertEqual(E.normalize_allocation(str(top))['status'], 'unchecked')
        (top / 'chives.json').write_bytes(before['chives.json'])
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(0, 64))     # zeroed counts: never invented
        self.assertEqual(E.normalize_allocation(str(top))['status'], 'unchecked')
        (top / 'sce_sys' / 'param.sfo').unlink()
        self.assertEqual(E.check_allocation(str(top))['status'], 'unchecked')

    def test_atomic_failure(self):
        top = folder(self.root, 32, 64, 160)
        before = snapshot(top)
        real = E._replace
        calls = []

        def flaky(path, data):
            calls.append(path)
            if path.endswith('chives.json') and len(calls) == 2:
                raise OSError('disk full')
            return real(path, data)
        with patch.object(E, '_replace', flaky), self.assertRaises(OSError):
            E.normalize_allocation(str(top))
        self.assertEqual(snapshot(top), before)                             # param.sfo put back: both or neither

    def test_the_log_line_names_no_account(self):
        top = folder(self.root, 32, 64, 160)
        line = E.allocation_line('sdimg_SAVEDATASARC0003', E.normalize_allocation(str(top)))
        self.assertIn('160 blocks, param.sfo 32 savedata + 64 system; SAVEDATA_BLOCKS 32 -> 96', line)
        self.assertNotIn(ACCOUNT.hex(), line.lower())


class Result(unittest.TestCase):
    def test_the_image_back(self):
        with TemporaryDirectory() as d:
            top = folder(d, 32, 64, 160)
            r = E.normalize_allocation(str(top))
            out = pathlib.Path(d, 'out')
            out.write_bytes(pfs_image(160))
            self.assertIsNone(E.check_allocation_result(str(out), r))
            for bad in (224, 96):                                           # one more system region, or the old count
                out.write_bytes(pfs_image(bad))
                self.assertEqual(E.check_allocation_result(str(out), r),   # a warning, not a refusal
                                 'the encrypted image is %d blocks, its param.sfo declares 96 + 64 = 160' % bad)
            b = bytearray(pfs_image(160))
            struct.pack_into('<Q', b, 0x38, 224)                           # the right size, another count inside
            out.write_bytes(bytes(b))
            with self.assertRaises(E.EncSaveError) as c:
                E.check_allocation_result(str(out), r)
            self.assertEqual(c.exception.code, 'enc_bad_result')
            out.write_bytes(b'not an image' + bytes(BLOCK))
            with self.assertRaises(E.EncSaveError):
                E.check_allocation_result(str(out), r)
            out.write_bytes(image(3 * BLOCK))
            self.assertIsNone(E.check_allocation_result(str(out), {'status': 'unchecked'}))   # nothing to check against


class Export(unittest.TestCase):
    """The encrypted-save export (build_workspace): the copy is repaired, the source kept for Undo is not."""

    def test_workspace_repaired_source_kept(self):
        with TemporaryDirectory() as d:
            src = folder(pathlib.Path(d) / 'source', 32, 64, 160)
            before = snapshot(src)
            z, made = E.build_workspace(str(src), 'sdimg_SAVEDATASARC0003', money_jsav(cash=5), ACCOUNT.hex(),
                                        str(pathlib.Path(d) / 'work'))
            self.assertEqual(snapshot(src), before)
            self.assertEqual(made['allocation']['status'], 'repaired')
            with zipfile.ZipFile(z) as zf:
                sent = zf.read('sdimg_SAVEDATASARC0003/sce_sys/param.sfo')
                self.assertEqual(zf.read('sdimg_SAVEDATASARC0003/SARC0003'), money_jsav(cash=5))
            self.assertEqual(E.sfo_blocks(sent), (96, 64))
            self.assertEqual(sent, E.with_savedata_blocks(before['sce_sys/param.sfo'], 96))
            # signed for another account as well: both changes, nothing else
            z, made = E.build_workspace(str(src), 'sdimg_SAVEDATASARC0003', money_jsav(), ZERO, str(pathlib.Path(d) / 'w2'))
            with zipfile.ZipFile(z) as zf:
                sent = zf.read('sdimg_SAVEDATASARC0003/sce_sys/param.sfo')
            self.assertEqual((E.sfo_blocks(sent), E.account_of(sent)), ((96, 64), ZERO))


class GeometryBackend(Backend):
    """Backend whose decrypt writes chives.json's geometry and param.sfo's counts, and whose encrypt gives back an image
    of `out_blocks` blocks."""

    def __init__(self, jsav, savedata, system, out_blocks):
        super().__init__(jsav, account=ACCOUNT)
        self.counts, self.out_blocks = (savedata, system), out_blocks

    def decrypt(self, image_path, out_dir, on_status=None):
        top = pathlib.Path(super().decrypt(image_path, out_dir, on_status))
        blocks = os.path.getsize(image_path) // BLOCK
        (top / 'chives.json').write_text(json.dumps(layout(blocks, self.counts[1], self.counts[0])))
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(*self.counts))
        return str(top)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None):
        super().encrypt(workspace_zip, account_id_hex, out_path, on_status)
        pathlib.Path(out_path).write_bytes(pfs_image(self.out_blocks))
        return out_path


class ExportApi(unittest.TestCase):
    """/api/local-enc/: the export repairs the copy, refuses what it can't explain and what comes back the wrong size.
    The server and helpers are test_encrypted_saves.Api's (its tests are not run again here)."""
    NAME, setUp, call, wait, opened, export = Api.NAME, Api.setUp, Api.call, Api.wait, Api.opened, Api.export

    def use(self, savedata, system, blocks, out_blocks=None):
        self.backend = GeometryBackend(money_jsav(), savedata, system, blocks if out_blocks is None else out_blocks)
        return pfs_image(blocks)

    def test_repaired_on_export(self):
        job = self.opened(data=self.use(32, 64, 160))
        self.assertEqual(job['status'], 'done', job.get('error'))
        self.assertTrue(any('SAVEDATA_BLOCKS goes to 96' in l['m'] for l in job['log']), job['log'])
        code, job = self.export()
        self.assertEqual((code, job['status']), (200, 'done'), job.get('error'))
        sent = self.backend.encrypts[-1]['files'][self.NAME + '/sce_sys/param.sfo']
        self.assertEqual(E.sfo_blocks(sent), (96, 64))
        self.assertTrue(any('SAVEDATA_BLOCKS 32 -> 96' in l['m'] for l in job['log']), job['log'])

    def test_unexplained_size_exported_with_a_warning(self):
        # 176 blocks: a data region of 112, a whole number of 16 (one of 99, as 163 blocks gives, is enc_cow_size:
        # test_cow_geometry.DataRegion)
        job = self.opened(data=self.use(64, 64, 176))
        self.assertEqual(job['status'], 'done', job.get('error'))
        self.assertTrue(any('not a known pattern' in l['m'] for l in job['log']), job['log'])
        code, job = self.export()
        self.assertEqual((code, job['status']), (200, 'done'), job.get('error'))
        sent = self.backend.encrypts[-1]['files'][self.NAME + '/sce_sys/param.sfo']
        self.assertEqual(E.sfo_blocks(sent), (64, 64))                     # never guessed at
        self.assertTrue(app.STATE['encrypted']['export']['cloudRisk'])
        self.assertTrue(any('176 blocks' in l['m'] and 'CE-100028-1' in l['m'] for l in job['log']), job['log'])

    def test_as_declared_no_warning(self):
        self.opened(data=self.use(64, 64, 128))
        _, job = self.export()
        self.assertEqual(job['status'], 'done', job.get('error'))
        self.assertFalse(app.STATE['encrypted']['export']['cloudRisk'])

    def test_a_bigger_image_back_is_refused(self):
        self.opened(data=self.use(64, 64, 128))
        self.backend.out_blocks = 192
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_size_changed'))


class SendBack(unittest.TestCase):
    """The Data Transfer send-back (app.encrypt_and_import): the PS5 gets our encrypted image byte for byte, so the copy
    is repaired before the encrypt and the image refused when it isn't the size declared."""

    def run_send(self, root, savedata, system, blocks, out_blocks, cached=None, keep=False):
        mod = folder(root / 'mod', savedata, system, blocks)
        (root / 'orig').mkdir(exist_ok=True)
        (root / 'orig' / 'sdimg_SAVEDATASARC0003').write_bytes(pfs_image(blocks))
        sent = {}

        def encrypt(z, account, out, on_status=None):
            with zipfile.ZipFile(z) as zf:
                sent.update({i.filename: zf.read(i) for i in zf.infolist()})
            pathlib.Path(out).write_bytes(pfs_image(out_blocks) if out_blocks else image(128 * BLOCK))
            return out
        slot = {'file': 'sdimg_SAVEDATASARC0003', 'inner': 'SARC0003', 'account': ACCOUNT.hex()}
        with patch.dict(app.STATE, {'user': {'id': '1447854d'}, 'title': 'PPSA01547', 'entryId': 118,
                                    'console': {'hostId': 'TEST'}}), \
                patch.object(app, 'DATA', root / 'data'), patch.object(app, 'W') as w, \
                patch.object(app.slotreuse, 'cached_image', lambda *a: cached), patch.object(app.slotreuse, 'remember_pair'), \
                patch.object(app, 'run_tool') as tool, patch.object(app, 'stage'), patch.object(app, 'log') as log:
            w.encrypt.side_effect = encrypt
            try:
                app.encrypt_and_import(root, slot, mod)
                err = None
            except app.Fail as e:
                err = e
        lines = [c[0][0] for c in log.call_args_list]
        return (sent, err, tool, lines, slot) if keep else (sent, err, tool, lines)

    def test_repaired_and_checked(self):
        with TemporaryDirectory() as d:
            sent, err, tool, lines, slot = self.run_send(pathlib.Path(d), 32, 64, 160, 160, keep=True)
            self.assertIsNone(err)
            self.assertFalse(slot['cloudRisk'])
            self.assertEqual(E.sfo_blocks(sent['sdimg_SAVEDATASARC0003/sce_sys/param.sfo']), (96, 64))
            self.assertTrue(tool.called)
            self.assertTrue(any('SAVEDATA_BLOCKS 32 -> 96' in l for l in lines), lines)

    def test_a_bigger_image_is_sent_with_a_warning(self):
        with TemporaryDirectory() as d:
            sent, err, tool, lines, slot = self.run_send(pathlib.Path(d), 64, 64, 128, 163, keep=True)
            self.assertIsNone(err)
            self.assertTrue(tool.called)                                   # sent as before
            self.assertTrue(slot['cloudRisk'])
            self.assertTrue(any('163 blocks' in l and '64 + 64 = 128' in l for l in lines), lines)
            self.assertFalse(any(ACCOUNT.hex() in l.lower() for l in lines))

    def test_unexplained_source_is_sent_as_it_is(self):
        with TemporaryDirectory() as d:
            sent, err, tool, lines, slot = self.run_send(pathlib.Path(d), 64, 64, 176, 176, keep=True)
            self.assertIsNone(err)
            self.assertEqual(E.sfo_blocks(sent['sdimg_SAVEDATASARC0003/sce_sys/param.sfo']), (64, 64))
            self.assertTrue(slot['cloudRisk'] and tool.called)

    def test_a_broken_image_is_not_imported(self):
        with TemporaryDirectory() as d:
            sent, err, tool, lines = self.run_send(pathlib.Path(d), 64, 64, 128, None)
            self.assertEqual(err.code, 'enc_bad_result')
            tool.assert_not_called()                                       # nothing goes into the transfer library

    def test_cloud_risk_after_a_restart(self):
        with TemporaryDirectory() as d:
            mod = folder(pathlib.Path(d) / 'mod', 64, 64, 128)
            img = pathlib.Path(d, 'img')
            img.write_bytes(pfs_image(128))
            self.assertFalse(app.cloud_risk(img, mod))
            img.write_bytes(pfs_image(163))
            self.assertTrue(app.cloud_risk(img, mod))
            self.assertFalse(app.cloud_risk(img, pathlib.Path(d, 'nothing')))  # can't be told

    def test_a_cached_image_of_the_wrong_size_is_made_again(self):
        with TemporaryDirectory() as d:
            root = pathlib.Path(d)
            stale = root / 'stale'
            stale.write_bytes(pfs_image(163))
            sent, err, tool, lines = self.run_send(root, 64, 64, 128, 128, cached=stale)
            self.assertIsNone(err)
            self.assertIn('sdimg_SAVEDATASARC0003/sce_sys/param.sfo', sent)  # encrypted afresh
            self.assertTrue(any('encrypting it again' in l for l in lines), lines)



class Resign(unittest.TestCase):
    """A re-sign keeps each image's own param.sfo: the one copy decrypted to check the account is checked too, and a
    mismatch there is only logged."""

    def check(self, savedata, system, blocks, probe_blocks, chives=None):
        with TemporaryDirectory() as d:
            top = folder(d, savedata, system, blocks)
            if chives is not None:
                (top / 'chives.json').write_text(json.dumps(chives))
            probe = pathlib.Path(d, 'sdimg_SAVEDATASARC0003.img')
            probe.write_bytes(pfs_image(probe_blocks))
            with patch.object(app, 'log') as log:
                try:
                    app.resign_allocation_check(top, probe)
                    err = None
                except app.Fail as e:
                    err = e.code
            return err, ' '.join(c[0][0] for c in log.call_args_list)

    def test_probe(self):
        self.assertEqual(self.check(64, 64, 128, 128)[0], None)
        for case in ((32, 64, 160, 160), (64, 64, 163, 163), (64, 64, 128, 163)):
            err, said = self.check(*case)
            self.assertIsNone(err)                                         # logged, not refused
            self.assertIn('CE-100028-1', said)
        bad = layout(128, 64, 64)
        bad['original_image_size_bytes'] = 1
        self.assertEqual(self.check(64, 64, 128, 128, chives=bad)[0], 'enc_bad_layout')
        with TemporaryDirectory() as d:                                       # no geometry: unchecked, not refused
            top = pathlib.Path(d)
            (top / 'sce_sys').mkdir()
            (top / 'sce_sys' / 'param.sfo').write_bytes(sfo())
            probe = top / 'img'
            probe.write_bytes(image())
            with patch.object(app, 'log'):
                app.resign_allocation_check(top, probe)


if __name__ == '__main__':
    unittest.main()
