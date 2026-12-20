"""xbox_save_file_missing, 1.56.0 (iDrankiz, issue #220, Windows, an Xbox cloud save).

Open editor read each listed save's editable file straight off disk:

    raw = safe_file(self.batch, save['dataPath']).read_bytes()

When that file was gone (removed by the player, antivirus, or a cleanup tool between the download and opening the
editor) the read threw an unhandled FileNotFoundError, which the job turned into a generic failure: the clicked Edit
step appeared to do nothing, with no said reason. open_editor now catches the missing file and fails with a handled
xbox_save_file_missing, naming which save of the download it was, writing nothing anywhere, in all 14 languages."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import app                                                # noqa: E402
import xboxsave as X                                      # noqa: E402
from xbox_cloud import errors                             # noqa: E402
from xbox_cloud.common import ToolError                   # noqa: E402
from xbox_cloud.controller import Controller              # noqa: E402
from test_xboxsave import KEYS, template                  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EN = ('One of this download’s save files is missing from your computer, so that save couldn’t be opened. Nothing was '
      'sent, and no save was changed. Download your Xbox saves again, then try again. If it keeps happening, check '
      'whether your antivirus is removing files from the download.')


def tree(folder):
    """Every file under folder and its SHA-256: what a step wrote, if anything."""
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(folder).rglob('*')) if p.is_file()}


class TheMissingSaveFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_state, self.old_job, self.old_previous = copy.deepcopy(app.STATE), copy.deepcopy(app.JOB), dict(app.LOCAL_PREVIOUS)
        self.patches = [patch.object(app, 'DATA', self.data), patch.object(app, 'xbox_keys', lambda: KEYS)]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None)
        app.JOB.update(status='idle')
        app.LOCAL_PREVIOUS.clear()
        self.c = Controller(app)
        self.c.storage = TX.MemoryStorage()

    def tearDown(self):
        self.c.close()
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        app.LOCAL_PREVIOUS.clear(); app.LOCAL_PREVIOUS.update(self.old_previous)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_open_editor_fails_handled_naming_the_save_and_writes_nothing(self):
        self.c.download()
        self.assertTrue(self.c.saves)
        gone = self.c.saves[0]
        path = self.c.batch / gone['dataPath']
        self.assertTrue(path.is_file())
        path.unlink()                                       # the editable save file removed from disk after download
        before, cloud = tree(self.c.batch), copy.deepcopy(self.c.storage.objects)
        with self.assertRaises(ToolError) as e:
            self.c.open_editor()
        exc = e.exception
        # a handled CodedError (not a raw FileNotFoundError) that classify maps to the page's own code and detail
        self.assertIsInstance(exc, errors.CodedError)
        self.assertEqual(errors.classify(exc), (exc.code, exc.detail))
        self.assertEqual(exc.code, 'xbox_save_file_missing')
        self.assertTrue(exc.detail.startswith(gone['slot'] + ' ('), exc.detail)
        self.assertIn(gone['dataPath'], exc.detail)
        # nothing written: the download as it was left after the deletion, the cloud, and no editor session opened
        self.assertEqual(tree(self.c.batch), before)
        self.assertEqual(self.c.storage.objects, cloud)
        self.assertFalse(app.STATE.get('xboxCloudSession'))
        self.assertFalse(app.STATE.get('localEdit'))
        self.assertFalse(app.STATE.get('slots'))
        self.assertIsNone(self.c.editor)

    def test_a_missing_save_is_not_a_raw_oserror(self):
        self.c.download()
        for s in self.c.saves:
            (self.c.batch / s['dataPath']).unlink()
        with self.assertRaises(errors.CodedError) as e:
            self.c.open_editor()
        self.assertNotIsInstance(e.exception, OSError)
        self.assertEqual(e.exception.code, 'xbox_save_file_missing')


class RealStorage(TX.MemoryStorage):
    """Containers shaped like a real Xbox GTA VI cloud account rather than the synthetic default: the container
    fileName is the bare slot (SARC0001...), the displayName is empty or absent (so create() names the editable folder
    after the fileName, exactly the reporter's 0001-SARC0001), and each container carries a non-story atom besides its
    Save Game Data / Save Game Header pair."""
    DISPLAY = {'SARC0001': '', 'SARC0002': None, 'SARC0005': 'Manual save: Los Santos'}

    def __init__(self):
        super().__init__()
        self.objects, self.entries, self.versions, self.writes = {}, {}, {}, []
        # distinct game-write times so the page's newest-first sort actually reorders (0001 oldest, 0005 newest)
        for slot, pct, when in [('SARC0001', 4.0, 1795000000), ('SARC0002', 61.5, 1795050000), ('SARC0005', 100.0, 1795098284)]:
            raw = X.encode(TX.story_jsav(), template(X.XBOX, slot=slot, index=int(slot[4:]), percent=pct, when=when), KEYS)
            self.add(slot, {X.BLOB_DATA: raw, X.BLOB_HEADER: X.save_game_header(raw), 'Thumbnail': bytes(16)})

    def list_containers(self):
        return ([{'fileName': n, 'displayName': self.DISPLAY.get(n), 'etag': str(self.versions[n])}
                 for n in self.entries], [])


class ADownloadedBatchOpensEverySave(unittest.TestCase):
    """The regression the coordinator asked about: dataPath must point at the file create() actually wrote, for every
    listed save, so Open editor opens the whole download and not just the first (or none)."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_state, self.old_job, self.old_previous = copy.deepcopy(app.STATE), copy.deepcopy(app.JOB), dict(app.LOCAL_PREVIOUS)
        self.patches = [patch.object(app, 'DATA', self.data), patch.object(app, 'xbox_keys', lambda: KEYS)]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None)
        app.JOB.update(status='idle')
        app.LOCAL_PREVIOUS.clear()
        self.c = Controller(app)
        self.c.storage = RealStorage()

    def tearDown(self):
        self.c.close()
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        app.LOCAL_PREVIOUS.clear(); app.LOCAL_PREVIOUS.update(self.old_previous)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_every_listed_save_has_its_editable_file_written_and_opens(self):
        self.c.download()
        self.assertEqual({s['slot'] for s in self.c.saves}, {'SARC0001', 'SARC0002', 'SARC0005'})
        # the name written by create() is the name open_editor reads: every dataPath is an existing editable file,
        # under editable/, byte for byte the container's Save Game Data as downloaded
        for save in self.c.saves:
            p = self.c.batch / save['dataPath']
            self.assertTrue(save['dataPath'].startswith('editable/'), save['dataPath'])
            self.assertTrue(p.is_file(), 'missing editable file for %s: %s' % (save['slot'], save['dataPath']))
            self.assertEqual(p.read_bytes(), (self.c.batch / save['original']).read_bytes(), save['slot'])
        # an empty / absent displayName names the folder after the fileName, exactly the reporter's 0001-SARC0001
        self.assertTrue(any(s['dataPath'].split('/')[1].endswith('-SARC0001') and
                            s['dataPath'].split('/')[1][:4].isdigit() for s in self.c.saves))
        # and Open editor opens the whole download, one slot each, no crash
        self.c.open_editor()
        self.assertEqual(app.STATE['fileCount'], 3)
        self.assertEqual({s['xboxContainer'] for s in app.STATE['slots']}, {'SARC0001', 'SARC0002', 'SARC0005'})
        self.assertEqual(app.STATE['xboxCloudSession'], self.c.batch.name)

    def test_the_display_sort_does_not_desync_dataPath(self):
        # 1.56.0 shows newest first in the page snapshot; that sort must not touch self.saves / dataPath
        self.c.download()
        order = [s['container'] for s in self.c.saves]
        shown = [s['container'] for s in self.c.public()['saves']]
        self.assertNotEqual(order, shown)                  # the snapshot is re-ordered (newest first)
        self.assertEqual(shown, ['SARC0005', 'SARC0002', 'SARC0001'])     # newest game-write time first
        self.assertEqual([s['container'] for s in self.c.saves], order)   # but self.saves is not
        self.c.open_editor()                               # still opens every save after the snapshot was built
        self.assertEqual(app.STATE['fileCount'], 3)


class TheMessage(unittest.TestCase):
    def test_the_page_carries_the_english_string(self):
        js = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
        self.assertIn('xbox_save_file_missing:', js)
        self.assertIn(EN, js)
        self.assertNotIn('—', EN)

    def test_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for p in files:
            d = json.loads(p.read_text('utf-8'))
            with self.subTest(lang=p.stem):
                self.assertTrue(d.get(EN), p.stem)
                self.assertNotIn('—', d[EN])


if __name__ == '__main__':
    unittest.main()
