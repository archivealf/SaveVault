"""The encrypt worker's CoW rebuild (JobFailed 'Cannot finalize the populated CoW image'): GarlicTransfer's local worker
(poc/local_worker/src/ps5/pfs_rebuild.c, chives_ppr_create and chives_ppr_convert_cow) rebuilds an image whose system
region (fs_ext) isn't zero only for a geometry it accepts. encsave.check_cow refuses the rest before anything is sent
(enc_cow_layout); the 1.50.0 allocation repair keeps the geometry the worker uses; the worker's own failure is named
(enc_cow_failed) and tried once on the fallback. Synthetic geometries, offline: no GarlicSaves, no relay, no PS5."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import time
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import encsave as E
import garlic
import localworker
import relayworker
import test_cloud_alloc
from test_cloud_alloc import BLOCK, ExportApi, GeometryBackend, counts_sfo, folder, layout, pfs_image, snapshot
from test_platforms import money_jsav

COW_TEXT = 'Cannot finalize the populated CoW image'


def worker_accepts(geo):
    """chives_ppr_create's and chives_ppr_convert_cow's checks of the expected geometry, as pfs_rebuild.c writes them
    (with chives_geometry_valid's version and size): the model cow_problem is held to."""
    if not geo['fsExt']:
        return True
    if geo['version'] != 2 or geo['blockSize'] != 65536 or geo['blocks'] > 0xFFFFFFFF or geo['fsExt'] >= geo['blocks']:
        return False
    data = (geo['blocks'] - geo['fsExt']) & 0xFFFFFFFF
    return data >= 2 and geo['backups'] == 1 and geo['bytes'] == geo['blocks'] * geo['blockSize']


def geo(**kw):
    out = {'source': 'chives.json', 'version': 2, 'blockSize': BLOCK, 'blocks': 128, 'fsExt': 64, 'backups': 1}
    out.update(kw)
    out.setdefault('bytes', out['blocks'] * out['blockSize'] if isinstance(out['blocks'], int) else None)
    return out


class Preconditions(unittest.TestCase):
    def test_the_game_written_geometries_pass(self):
        for blocks, system in ((128, 64), (320, 160), (96, 48)):          # manual, Autosave, Player / settings
            self.assertIsNone(E.cow_problem(geo(blocks=blocks, fsExt=system)))

    def test_each_precondition(self):
        cases = {'version': (geo(version=1), 'PFS version 1'),
                 'block size': (geo(blockSize=0x8000, bytes=128 * BLOCK), 'blocks of 32768'),
                 '32-bit count': (geo(blocks=0x100000000, fsExt=64), 'block count'),
                 'system region all': (geo(blocks=64, fsExt=64), 'system region 64 of 64'),
                 'system region more': (geo(blocks=64, fsExt=96), 'system region 96 of 64'),
                 'one data block': (geo(blocks=65, fsExt=64), '1 data blocks'),
                 'no backup header': (geo(backups=0), 'backup_header_count 0'),
                 'two backup headers': (geo(backups=2), 'backup_header_count 2'),
                 'size': (geo(bytes=129 * BLOCK), 'bytes for 128 blocks')}
        for why, (g, text) in cases.items():
            with self.subTest(why):
                problem = E.cow_problem(g)
                self.assertIsNotNone(problem)
                self.assertIn(text, problem)
                self.assertFalse(worker_accepts(g))

    def test_what_the_worker_accepts(self):
        for g in (geo(blocks=66, fsExt=64),                               # 2 data blocks, the least it takes
                  geo(blocks=150, fsExt=64),                              # 86 data blocks: filled at 80, grown to 150
                  geo(blocks=160, fsExt=64),                              # someasshole's image (96 + 64)
                  geo(blocks=163, fsExt=64),                              # pull request #87's size
                  geo(fsExt=0, backups=0, version=1)):                    # no system region: not a CoW rebuild
            with self.subTest(g=g):
                self.assertIsNone(E.cow_problem(g))
                self.assertTrue(worker_accepts(g))
        self.assertIsNone(E.cow_problem(None))


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def edit_pfs(self, top, **pfs):
        lay = json.loads((top / 'chives.json').read_text())
        for k, v in pfs.items():
            if v is None:
                lay['pfs'].pop(k)
            else:
                lay['pfs'][k] = v
        (top / 'chives.json').write_text(json.dumps(lay, indent=2))

    def test_chives_json_is_what_the_worker_uses(self):
        top = folder(self.root, 64, 64, 128)
        g = E.cow_geometry(str(top))
        self.assertEqual((g['source'], g['blocks'], g['fsExt'], g['backups'], g['bytes']),
                         ('chives.json', 128, 64, 1, 128 * BLOCK))
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(1, 64))  # param.sfo isn't read with a chives.json
        self.assertIsNone(E.cow_problem(E.cow_geometry(str(top))))

    def test_without_chives_json_param_sfo_is(self):
        top = folder(self.root, 64, 64, 128)
        (top / 'chives.json').unlink()
        g = E.cow_geometry(str(top))
        self.assertEqual((g['source'], g['blocks'], g['fsExt'], g['backups']), ('param.sfo', 128, 64, 1))
        self.assertIsNone(E.cow_problem(g))
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(1, 64))
        self.assertIn('param.sfo: 1 data blocks', E.cow_problem(E.cow_geometry(str(top))))
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(64, 0))
        self.assertIsNone(E.cow_problem(E.cow_geometry(str(top))))       # no system region: a plain image

    def test_a_missing_backup_count_is_zero_to_the_worker(self):
        top = folder(self.root, 64, 64, 128)
        self.edit_pfs(top, backup_header_count=None)
        self.assertIn('backup_header_count 0', E.cow_problem(E.cow_geometry(str(top))))

    def test_no_pfs_is_not_checked(self):
        top = folder(self.root, 64, 64, 128)
        (top / 'chives.json').write_text(json.dumps({'encrypted_name': top.name, 'original_image_size_bytes': 128 * BLOCK}))
        self.assertIsNone(E.cow_geometry(str(top)))
        E.check_cow(str(top))

    def test_refused_before_sending_with_nothing_changed(self):
        for why, pfs in (('backup headers', dict(backup_header_count=2)),
                         ('one data block', dict(block_count=65)),
                         ('version', dict(version=3))):
            with self.subTest(why):
                top = folder(self.root / why, 64, 64, 128)
                self.edit_pfs(top, **pfs)
                lay = json.loads((top / 'chives.json').read_text())
                lay['original_image_size_bytes'] = lay['pfs']['block_count'] * BLOCK
                (top / 'chives.json').write_text(json.dumps(lay, indent=2))
                before = snapshot(top)
                with self.assertRaises(E.EncSaveError) as c:
                    E.normalize_allocation(str(top))
                self.assertEqual(c.exception.code, 'enc_cow_layout')
                self.assertEqual(snapshot(top), before)

    def test_the_150_repair_keeps_the_workers_geometry(self):
        """1.50.0's CE-100028-1 repair (32 + 64 declared, 160 blocks) changes SAVEDATA_BLOCKS only: the geometry the
        worker rebuilds with (chives.json's pfs) is the same before and after, and one it accepts."""
        top = folder(self.root, 32, 64, 160)
        before = E.cow_geometry(str(top))
        r = E.normalize_allocation(str(top))
        self.assertEqual((r['status'], r['newSavedata']), ('repaired', 96))
        after = E.cow_geometry(str(top))
        self.assertEqual(after, before)
        self.assertEqual((after['blocks'] - after['fsExt'], after['fsExt']), (96, 64))
        self.assertTrue(worker_accepts(after))
        (top / 'chives.json').unlink()                                  # and from param.sfo alone: 96 + 64 = 160
        g = E.cow_geometry(str(top))
        self.assertEqual((g['blocks'], g['fsExt']), (160, 64))
        self.assertIsNone(E.cow_problem(g))

    def test_the_repair_only_when_the_worker_can_rebuild_it(self):
        top = folder(self.root, 32, 64, 160)
        self.edit_pfs(top, backup_header_count=2)
        r = E.check_allocation(str(top))
        self.assertEqual(r['status'], 'mismatch')
        self.assertIn('not repaired', r['why'])
        before = snapshot(top)
        with self.assertRaises(E.EncSaveError) as c:
            E.normalize_allocation(str(top))
        self.assertEqual(c.exception.code, 'enc_cow_layout')
        self.assertEqual(snapshot(top), before)


def run_job(fn):
    app.start_job('patch', fn)
    end = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < end:
        time.sleep(0.01)
    return app.JOB


class Named(unittest.TestCase):
    def test_the_workers_message_gets_its_code(self):
        for error in (garlic.JobFailed(COW_TEXT),
                      localworker.LocalJobFailed('local worker: ' + COW_TEXT)):
            with self.subTest(type(error).__name__), patch.dict(app.JOB), patch.object(app, 'kill_proc'):
                job = run_job(lambda: (_ for _ in ()).throw(error))
                self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_cow_failed'))
                self.assertIn(COW_TEXT, job['error']['detail'])

    def test_any_other_job_failure_stays_internal(self):
        for error in (garlic.JobFailed('Failed to create PFS image'),
                      relayworker.BackupJobFailed('backup service: the job failed (HTTP 422)')):
            with self.subTest(str(error)), patch.dict(app.JOB), patch.object(app, 'kill_proc'):
                job = run_job(lambda: (_ for _ in ()).throw(error))
                self.assertEqual((job['status'], job['error']['code']), ('error', 'internal'))
                self.assertTrue(job['log'][-1]['m'].startswith('Traceback'))

    def test_every_language_has_the_messages(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        texts = []
        for code in ('enc_cow_layout', 'enc_cow_size', 'enc_cow_failed'):
            at = js.index('    %s: \'' % code) + len('    %s: \'' % code)
            texts.append(js[at:js.index("',\n", at)])
        card = js[js.index('    enc_cow_size: {'):]
        card = card[:card.index(']},') + 1]
        texts += [t for t in re.findall(r"'([^']+)'", card) if t not in ('title', 'why', 'steps')]
        self.assertEqual(len(texts), 7, texts)                          # the card: its title, why and two steps
        for text in texts:
            self.assertNotIn('—', text)
        for path in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(path.read_text('utf-8'))
            for text in texts:
                self.assertIn(text, d, path.name)
                self.assertNotIn('—', d[text], path.name)


class Stub:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def encrypt(self, *a, **k):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, BaseException):
            raise out
        return out


class Fallback(unittest.TestCase):
    def test_tried_once_on_the_fallback(self):
        primary, fallback = Stub(garlic.JobFailed(COW_TEXT)), Stub('out.img')
        heard = []
        W = garlic.FailoverGarlic(primary, fallback, notify=lambda op, phase, e: heard.append((op, phase)))
        self.assertEqual(W.encrypt('z', '0' * 16, 'out.img'), 'out.img')
        self.assertEqual((primary.calls, fallback.calls, W.failovers['encrypt']), (1, 1, 1))
        self.assertEqual(heard, [('encrypt', 'start'), ('encrypt', 'done')])

    def test_the_workers_error_stands_when_the_fallback_fails_too(self):
        first = garlic.JobFailed(COW_TEXT)
        W = garlic.FailoverGarlic(Stub(first), Stub(relayworker.BackupJobFailed('backup service: the job failed (x)')))
        with self.assertRaises(garlic.JobFailed) as c:
            W.encrypt('z', '0' * 16, 'out.img')
        self.assertIs(c.exception, first)

    def test_not_tried_when_not_allowed_or_another_failure(self):
        fallback = Stub('out.img')
        W = garlic.FailoverGarlic(Stub(garlic.JobFailed(COW_TEXT)), fallback, allowed=lambda: False)
        with self.assertRaises(garlic.JobFailed):
            W.encrypt('z', '0' * 16, 'out.img')
        W = garlic.FailoverGarlic(Stub(garlic.JobFailed('Failed to copy files into PFS')), fallback)
        with self.assertRaises(garlic.JobFailed):
            W.encrypt('z', '0' * 16, 'out.img')
        self.assertEqual(fallback.calls, 0)


class CowBackend(GeometryBackend):
    """GeometryBackend whose decrypt can write a pfs the worker refuses, and whose encrypt can fail as the worker does."""

    def __init__(self, *a, pfs=None, fail=False):
        super().__init__(*a)
        self.pfs, self.fail = pfs or {}, fail

    def decrypt(self, image_path, out_dir, on_status=None):
        top = pathlib.Path(super().decrypt(image_path, out_dir, on_status))
        lay = json.loads((top / 'chives.json').read_text())
        lay['pfs'].update(self.pfs)
        (top / 'chives.json').write_text(json.dumps(lay))
        return str(top)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None):
        if self.fail:
            raise garlic.JobFailed(COW_TEXT)
        return super().encrypt(workspace_zip, account_id_hex, out_path, on_status)


class Export(unittest.TestCase):
    """/api/local-enc/export: a folder the worker would refuse is never sent; the worker's failure is named."""
    NAME, setUp, call, wait, opened, export = ExportApi.NAME, ExportApi.setUp, ExportApi.call, ExportApi.wait, \
        ExportApi.opened, ExportApi.export

    def use(self, **kw):
        from test_cloud_alloc import pfs_image
        self.backend = CowBackend(money_jsav(), 64, 64, 128, **kw)
        return pfs_image(128)

    def test_refused_before_sending(self):
        job = self.opened(data=self.use(pfs={'backup_header_count': 2}))
        self.assertEqual(job['status'], 'done', job.get('error'))
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_cow_layout'))
        self.assertIn('backup_header_count 2', job['error']['detail'])
        self.assertEqual(self.backend.encrypts, [])

    def test_the_workers_failure_is_named(self):
        self.opened(data=self.use(fail=True))
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_cow_failed'))
        code, out = self.call('GET', '/api/local-enc/download?selectionId=' + app.STATE['selectionId'])
        self.assertEqual((code, out['error']), (409, 'enc_no_export'))


class DataRegion(unittest.TestCase):
    """1.57.0 (enc_cow_failed, __chanhyun's "sending save back", lepix66 and others): a data region (block_count - fs_ext)
    that isn't a whole number of 16 blocks passes the worker's checks, is filled at the 16 below and fails at the last
    step on every console. Every one reported: 162, 163 and 173 blocks of 98, 99 and 109 + 64, as declared. On a
    geometry Save Garage knows it is made the image the worker fills (160 blocks, 96 + 64); any other is refused as the
    edits are saved, before the Send back step says to delete the PS5 save."""
    REPORTED = ((98, 162), (99, 163), (109, 173))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def test_which_regions_the_worker_cannot_finish(self):
        for blocks, system in ((128, 64), (320, 160), (96, 48), (160, 64), (66, 64), (79, 64)):
            with self.subTest(blocks=blocks):                           # whole, or under 16 (filled as it is)
                self.assertIsNone(E.cow_unaligned(geo(blocks=blocks, fsExt=system)))
        self.assertIsNone(E.cow_unaligned(geo(fsExt=0, backups=0)))       # no system region: not a CoW rebuild
        self.assertIsNone(E.cow_unaligned(None))
        for (data, blocks), fills in zip(self.REPORTED + ((86, 150),), (96, 96, 96, 80)):
            with self.subTest(blocks=blocks):
                g = geo(blocks=blocks, fsExt=64)
                self.assertIsNone(E.cow_problem(g))                     # the worker takes it ...
                self.assertTrue(worker_accepts(g))
                why = E.cow_unaligned(g)                                # ... and fails at its last step
                self.assertIn('%d data blocks (%d - 64), not a whole number of 16: the worker fills %d' % (data, blocks, fills),
                              why)

    def test_the_reported_images_are_made_the_image_the_worker_fills(self):
        for savedata, blocks in self.REPORTED:
            with self.subTest(blocks=blocks):
                top = folder(self.root / str(blocks), savedata, 64, blocks)
                before = snapshot(top)
                r = E.check_allocation(str(top))
                self.assertEqual((r['status'], r['newSavedata'], r['newImageBlocks']), ('align', 96, 160))
                self.assertEqual(snapshot(top), before)                 # the check alone changes nothing
                r = E.normalize_allocation(str(top))
                self.assertEqual((r['status'], r['savedata'], r['imageBlocks'], r['newSavedata'], r['newImageBlocks']),
                                 ('repaired', savedata, blocks, 96, 160))
                after = snapshot(top)
                self.assertEqual({k for k in before if before[k] != after[k]}, {'sce_sys/param.sfo', 'chives.json'})
                self.assertEqual(after['sce_sys/param.sfo'], E.with_savedata_blocks(before['sce_sys/param.sfo'], 96))
                self.assertEqual(E.account_of(after['sce_sys/param.sfo']), E.account_of(before['sce_sys/param.sfo']))
                lay, old = json.loads(after['chives.json']), json.loads(before['chives.json'])
                self.assertEqual((lay['pfs']['block_count'], lay['original_image_size_bytes'], lay['sfo']),
                                 (160, 160 * BLOCK, {'savedata_blocks': 96, 'system_blocks': 64}))
                for k in ('pfs', 'original_image_size_bytes', 'sfo'):
                    lay.pop(k), old.pop(k)
                self.assertEqual(lay, old)                              # nothing else in chives.json
                g = E.cow_geometry(str(top))
                self.assertEqual((g['blocks'], g['fsExt'], g['bytes']), (160, 64, 160 * BLOCK))
                self.assertTrue(worker_accepts(g))
                self.assertIsNone(E.cow_problem(g))
                self.assertIsNone(E.cow_unaligned(g))
                self.assertIn('%d blocks, param.sfo %d savedata + 64 system; SAVEDATA_BLOCKS %d -> 96, image %d -> 160 '
                              'blocks' % (blocks, savedata, savedata, blocks),
                              E.allocation_line('sdimg_SAVEDATASARC0003', r))
                self.assertEqual(E.normalize_allocation(str(top))['status'], 'ok')    # idempotent
                self.assertEqual(snapshot(top), after)

    def test_the_150_repair_and_the_region_together(self):
        top = folder(self.root, 35, 64, 163)                            # 35 + 2 x 64: the 1.50.0 repair gives 99
        r = E.check_allocation(str(top))
        self.assertEqual((r['status'], r['newSavedata'], r['newImageBlocks']), ('repair', 96, 160))
        r = E.normalize_allocation(str(top))
        self.assertEqual((r['status'], r['newSavedata'], r['newImageBlocks']), ('repaired', 96, 160))
        self.assertEqual(E.sfo_blocks((top / 'sce_sys' / 'param.sfo').read_bytes()), (96, 64))
        self.assertEqual(E.check_allocation(str(top))['status'], 'ok')

    def test_any_other_is_refused_with_nothing_changed(self):
        cases = {'another PFS mode': (folder(self.root / 'mode', 99, 64, 163, mode=12), 'ok'),
                 'not as declared': (folder(self.root / 'mismatch', 64, 64, 163), 'mismatch'),
                 'the sfo copy disagrees': (folder(self.root / 'copy', 99, 64, 163), 'mismatch')}
        lay = json.loads((cases['the sfo copy disagrees'][0] / 'chives.json').read_text())
        lay['sfo']['savedata_blocks'] = 98
        (cases['the sfo copy disagrees'][0] / 'chives.json').write_text(json.dumps(lay, indent=2))
        for why, (top, status) in cases.items():
            with self.subTest(why):
                self.assertEqual(E.check_allocation(str(top))['status'], status)
                before = snapshot(top)
                with self.assertRaises(E.EncSaveError) as c:
                    E.normalize_allocation(str(top))
                self.assertEqual(c.exception.code, 'enc_cow_size')
                self.assertIn('99 data blocks (163 - 64)', c.exception.detail)
                self.assertEqual(snapshot(top), before)

    def test_all_or_nothing(self):
        top = folder(self.root, 99, 64, 163)
        before = snapshot(top)
        real, calls = E._replace, []

        def flaky(path, data):
            calls.append(path)
            if path.endswith('chives.json') and len(calls) == 2:
                raise OSError('disk full')
            return real(path, data)
        with patch.object(E, '_replace', flaky), self.assertRaises(OSError):
            E.normalize_allocation(str(top))
        self.assertEqual(snapshot(top), before)

    def test_checked_as_the_edits_are_saved(self):
        """prepare_encrypt runs at Save edits (and a re-pack or recovery), before the Send back step and its delete
        step: the known geometry is made right there, any other refused there."""
        slot = {'file': 'sdimg_SAVEDATASARC0003', 'inner': 'SARC0003'}
        good = folder(self.root / 'good', 99, 64, 163)
        bad = folder(self.root / 'bad', 99, 64, 163, mode=12)
        counts = ('sce_sys/param.sfo', 'chives.json')                   # make_room gives chives.dat its room first
        before = {k: v for k, v in snapshot(bad).items() if k in counts}
        with patch.object(app, 'log') as log:
            app.prepare_encrypt(good, slot)
            with self.assertRaises(app.Fail) as c:
                app.prepare_encrypt(bad, slot)
        self.assertEqual(E.cow_geometry(str(good))['blocks'], 160)
        self.assertEqual(c.exception.code, 'enc_cow_size')
        self.assertEqual({k: v for k, v in snapshot(bad).items() if k in counts}, before)
        lines = [a[0][0] for a in log.call_args_list]
        self.assertTrue(any('image 163 -> 160 blocks' in l for l in lines), lines)
        self.assertTrue(any('refused' in l and '99 data blocks' in l for l in lines), lines)

    def test_a_send_back(self):
        with TemporaryDirectory() as d:
            sent, err, tool, lines, slot = test_cloud_alloc.SendBack.run_send(None, pathlib.Path(d), 99, 64, 163, 160, keep=True)
        self.assertIsNone(err)
        self.assertTrue(tool.called)
        self.assertFalse(slot['cloudRisk'])                             # the image back declares its own size
        lay = json.loads(sent['sdimg_SAVEDATASARC0003/chives.json'])
        self.assertEqual((lay['pfs']['block_count'], lay['original_image_size_bytes']), (160, 160 * BLOCK))
        self.assertEqual(E.sfo_blocks(sent['sdimg_SAVEDATASARC0003/sce_sys/param.sfo']), (96, 64))


class DataRegionExport(unittest.TestCase):
    """The encrypted-file export of such an image: the copy sent is made 160 blocks, and the image back is checked
    against that, not the 163 it came as."""
    NAME, setUp, call, wait, opened, export = ExportApi.NAME, ExportApi.setUp, ExportApi.call, ExportApi.wait, \
        ExportApi.opened, ExportApi.export

    def test_made_and_checked_at_its_new_size(self):
        self.backend = GeometryBackend(money_jsav(), 99, 64, 160)
        job = self.opened(data=pfs_image(163))
        self.assertEqual(job['status'], 'done', job.get('error'))
        self.assertTrue(any('image 163 -> 160 blocks' in l['m'] for l in job['log']), job['log'])
        code, job = self.export()
        self.assertEqual((code, job['status']), (200, 'done'), job.get('error'))
        files = self.backend.encrypts[-1]['files']
        self.assertEqual(json.loads(files[self.NAME + '/chives.json'])['pfs']['block_count'], 160)
        self.assertEqual(E.sfo_blocks(files[self.NAME + '/sce_sys/param.sfo']), (96, 64))
        self.assertEqual(app.STATE['encrypted']['export']['size'], 160 * BLOCK)
        self.assertFalse(app.STATE['encrypted']['export']['cloudRisk'])

    def test_the_old_size_back_is_refused(self):
        self.backend = GeometryBackend(money_jsav(), 99, 64, 163)
        self.opened(data=pfs_image(163))
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_size_changed'))


if __name__ == '__main__':
    unittest.main()
