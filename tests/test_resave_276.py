# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0, issue #276 (almarar10): "Failed re-save can leave an incomplete save marked for encryption".

Until 1.57.0 a second Save edits swapped its new folder into mod/<save> first and ran the checks the encrypt needs
(prepare_encrypt) after it, so a check that failed (enc_bad_layout) or a full drive while chives.dat was rewritten left
the new folder in place, still marked .encrypt-pending, with the first edit's .edits.json, .changes.json and
.edited-at.txt beside it: a send-back sent the failed edit while the page listed the first one's changes. Re-pack for PS
Plus cloud (job_repack) did the same, the files beside the folder were written in place, and a swap cut between its two
renames was only put right by the next Save edits.

Now everything that can fail runs on a copy made beside the folder (stage_folder), and the folder, what the edits were
and the mark go in together by renames only, the mark last (swap_in). A failure leaves the earlier state as it was; a
power cut is settled as Save Garage starts (settle_all_swaps), whole one way or the other. Never a mix."""
import errno
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
from test_recovery import SLOT


def enospc(name=None):
    return OSError(errno.ENOSPC, 'No space left on device', name)


class PowerCut(BaseException):
    """The process ending where it is raised: nothing after it runs, not even the undo."""


def snapshot(mod):
    """Everything in mod/, {relative path: bytes, or 'dir'}."""
    if not mod.exists():
        return {}
    return {str(p.relative_to(mod)): ('dir' if p.is_dir() else p.read_bytes()) for p in sorted(mod.rglob('*'))}


class Session(unittest.TestCase):
    """A download whose save SLOT has one edit saved (FIRST), with GarlicSaves and the page left out."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'SaveGarage'
        self.sess = self.data / 'consoles' / 'aabbccddeeff' / 'sessions' / '20261210-120000'
        self.mod = self.sess / 'mod'
        dec = self.sess / 'dec' / SLOT
        dec.mkdir(parents=True)
        (dec / 'SARC0001').write_bytes(b'ORIGINAL')
        (dec / 'chives.dat').write_bytes(b'CHIVES')
        self.slot = {'file': SLOT, 'dir': str(dec), 'inner': 'SARC0001'}
        self.state = {'session': str(self.sess), 'localEdit': False, 'selectionId': 'sel', 'readyToUpload': False}
        self.patches = [patch.object(app, 'DATA', self.data), patch.dict(app.STATE, self.state),
                        patch.object(app, 'slot_by_file', return_value=self.slot), patch.object(app, 'need_room'),
                        patch.object(app, 'stage'), patch.object(app, 'summarize', side_effect=lambda p: p),
                        patch.object(app, 'normalize_allocation')]
        for p in self.patches:
            p.start()
        self.save(b'FIRST')
        self.first = snapshot(self.mod)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def save(self, data):
        with patch.object(app.savedit, 'apply', return_value=(data, [{'label': data.decode()}])):
            app.patch_finish(app.patch_prepare(SLOT, {'n': data.decode()}))

    def run_with(self, fn, at, error, undo=True):
        """fn() with Path.rename failing at its call number at (from 0) with error; undo False: nothing runs after it (a
        power cut), not even swap_in's undo. True when fn went through."""
        real, calls = Path.rename, []

        def rename(path, target):
            calls.append(path)
            if len(calls) == at + 1:
                raise error
            return real(path, target)
        with patch.object(Path, 'rename', rename), \
                patch.object(app, 'undo_swap', side_effect=error if not undo else app.undo_swap):
            try:
                fn()
            except BaseException as e:      # noqa: B036 - the PowerCut too
                if e is not error:
                    raise
                return False
        return True

    def full_at(self, *names):
        """app.write_whole that fails as on a full drive for a file whose name ends with one of names."""
        real = app.write_whole

        def write(path, data, **kw):
            if Path(path).name.endswith(names):
                raise enospc(str(path))
            return real(path, data, **kw)
        return patch.object(app, 'write_whole', side_effect=write)

    def roomy(self):
        """make_room finds the save needs more room: chives.dat is rewritten (on the staged copy)."""
        return patch.object(app.encsave, 'roomy_chives', return_value=(b'ROOMY', 1, 2))


class Resave(Session):
    def second(self):
        """What a second Save edits that goes through leaves in mod/, worked out in a copy of the session."""
        keep = self.sess.with_name('keep')
        shutil.copytree(self.sess, keep)
        was = dict(self.slot)
        self.save(b'SECOND')
        done = snapshot(self.mod)
        shutil.rmtree(self.sess)
        keep.rename(self.sess)
        self.slot.clear()
        self.slot.update(was)
        return done

    def assert_first(self):
        self.assertEqual(snapshot(self.mod), self.first)
        self.assertEqual((self.mod / SLOT / 'SARC0001').read_bytes(), b'FIRST')
        self.assertEqual(app.saved_edits(self.sess, SLOT), ({'n': 'FIRST'}, [{'label': 'FIRST'}]))
        self.assertTrue(app.encrypt_pending_path(self.sess, SLOT).is_file())
        self.assertEqual(self.slot['applied'], {'n': 'FIRST'})        # the page lists what will be sent
        self.assertEqual(self.slot['changes'], [{'label': 'FIRST'}])

    def test_the_first_save_is_whole(self):
        self.assertEqual(sorted(self.first), [SLOT, SLOT + '.changes.json', SLOT + '.edits.json', SLOT + '.encrypt-pending',
                                              SLOT + '/SARC0001', SLOT + '/chives.dat'])

    def test_a_check_that_fails_leaves_the_first_edit(self):
        with patch.object(app, 'prepare_encrypt', side_effect=app.Fail('enc_bad_layout')):
            with self.assertRaises(app.Fail) as e:
                self.save(b'SECOND')
        self.assertEqual(e.exception.code, 'enc_bad_layout')
        self.assert_first()

    def test_a_full_drive_rewriting_chives_leaves_the_first_edit(self):
        with self.roomy(), self.full_at('chives.dat'), self.assertRaises(OSError) as e:
            self.save(b'SECOND')
        self.assertEqual(app.os_fail(e.exception).code, 'disk_full')
        self.assert_first()

    def test_a_full_drive_writing_what_the_edits_were_leaves_the_first_edit(self):
        for name in ('.edits.json.part', '.changes.json.part', '.encrypt-pending.part', '.swap.json'):
            with self.subTest(name), self.full_at(name), self.assertRaises(OSError):
                self.save(b'SECOND')
            self.assert_first()

    def test_a_rename_that_fails_part_way_is_undone(self):
        new, n = self.second(), 0
        while not self.run_with(lambda: self.save(b'SECOND'), n, enospc()):
            with self.subTest(fails_at=n):
                self.assert_first()
            n += 1
        self.assertGreater(n, 4)                     # the mark set aside, the folder and two files set aside and put in
        self.assertEqual(snapshot(self.mod), new)

    def test_a_power_cut_between_the_renames_is_finished_at_startup(self):
        new, n = self.second(), 0
        while not self.run_with(lambda: self.save(b'SECOND'), n, PowerCut(), undo=False):
            with self.subTest(cut_at=n):
                self.assertIn('.%s.swap.json' % SLOT, [p.name for p in self.mod.iterdir()])
                self.assertEqual(self.slot['applied'], {'n': 'FIRST'})    # the page isn't told before it is all in
                with patch.object(app, 'log') as log:
                    app.settle_all_swaps()
                self.assertEqual(snapshot(self.mod), new)  # the new parts were whole: the swap is finished
                self.assertIn('finished saving the edits of ' + SLOT, log.call_args[0][0])
            shutil.rmtree(self.mod)                  # back to the first edit for the next cut
            self.save(b'FIRST')
            self.assertEqual(snapshot(self.mod), self.first)
            n += 1
        self.assertGreater(n, 4)
        self.assertEqual(snapshot(self.mod), new)

    def test_a_power_cut_before_the_plan_is_written_keeps_the_first_edit(self):
        with self.full_at('.swap.json'), patch.object(app, '_remove'), self.assertRaises(OSError):
            self.save(b'SECOND')                     # _remove left out: what was staged stays, as after a cut
        self.assertIn('.%s.part' % SLOT, [p.name for p in self.mod.iterdir()])
        app.settle_all_swaps()
        self.assert_first()

    def test_an_older_swap_cut_between_its_renames_gets_its_folder_back_at_startup(self):
        # what replace_folder (1.57.0 before issue #276) left: the earlier folder set aside, the new one not in yet
        (self.mod / SLOT).rename(self.mod / ('.%s.old' % SLOT))
        shutil.copytree(self.sess / 'dec' / SLOT, self.mod / ('.%s.part' % SLOT))
        with patch.object(app, 'log') as log:
            app.settle_all_swaps()
        self.assert_first()
        self.assertIn('put back %s as it was before' % SLOT, log.call_args[0][0])

    def test_startup_settles_before_the_page_opens(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        main = src[src.index('def main():'):src.index("if __name__ == '__main__':")]
        self.assertLess(main.index('settle_all_swaps()'), main.index('ThreadingHTTPServer('))

    def test_a_good_second_save_replaces_everything_and_leaves_nothing_beside_it(self):
        self.save(b'SECOND')
        self.assertEqual((self.mod / SLOT / 'SARC0001').read_bytes(), b'SECOND')
        self.assertEqual(app.saved_edits(self.sess, SLOT), ({'n': 'SECOND'}, [{'label': 'SECOND'}]))
        self.assertEqual(self.slot['applied'], {'n': 'SECOND'})
        self.assertEqual(sorted(p.name for p in self.mod.iterdir()),
                         [SLOT, SLOT + '.changes.json', SLOT + '.edits.json', SLOT + '.encrypt-pending'])

    def test_an_edit_that_cant_be_dated_drops_the_earlier_date(self):
        (self.mod / (SLOT + '.edited-at.txt')).write_text('2026-12-10T12:00:00Z', 'ascii')
        self.save(b'SECOND')
        self.assertFalse((self.mod / (SLOT + '.edited-at.txt')).exists())

    def test_a_dated_edit_keeps_its_date(self):
        with patch.object(app, 'date_edited', return_value=1797000000):
            self.save(b'SECOND')
        self.assertEqual(app.saved_edit_date(self.sess, SLOT), self.slot['editedAt'])
        self.assertTrue(self.slot['editedAt'])


class Repack(Session):
    """job_repack: the same order, for a save with no edits yet."""
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.mod)
        self.slot.update(modified=False, applied=None, changes=None)
        fixable = {'slots': [{'file': SLOT, 'fixable': True, 'problems': ['room'], 'repacked': False, 'flagged': True}]}
        self.cloud = patch.object(app, 'cloud_check', return_value=fixable)
        self.cloud.start()

    def tearDown(self):
        self.cloud.stop()
        super().tearDown()

    def repack(self):
        app.job_repack([SLOT], 'sel')

    def assert_untouched(self):
        self.assertEqual(snapshot(self.mod), {})
        self.assertFalse(self.slot['modified'])
        self.assertIsNone(self.slot['changes'])

    def assert_repacked(self):
        self.assertEqual(app.saved_edits(self.sess, SLOT),
                         ({}, [{'kind': 'stat', 'label': app.REPACK_LABEL, 'from': '', 'to': 'done'}]))
        self.assertEqual((self.mod / SLOT / 'SARC0001').read_bytes(), b'ORIGINAL')
        self.assertEqual(sorted(p.name for p in self.mod.iterdir()),
                         [SLOT, SLOT + '.changes.json', SLOT + '.edits.json', SLOT + '.encrypt-pending'])

    def test_a_check_that_fails_leaves_nothing(self):
        with patch.object(app, 'prepare_encrypt', side_effect=app.Fail('enc_bad_layout')), self.assertRaises(app.Fail):
            self.repack()
        self.assert_untouched()

    def test_a_full_drive_rewriting_chives_leaves_nothing(self):
        with self.roomy(), self.full_at('chives.dat'), self.assertRaises(OSError):
            self.repack()
        self.assert_untouched()

    def test_a_full_drive_writing_what_it_changed_leaves_nothing(self):
        with self.full_at('.changes.json.part'), self.assertRaises(OSError):
            self.repack()
        self.assert_untouched()

    def test_a_rename_that_fails_is_undone(self):
        for n in range(4):
            with self.subTest(fails_at=n):
                self.assertFalse(self.run_with(self.repack, n, enospc()))
                self.assert_untouched()

    def test_a_power_cut_between_the_renames_is_finished_at_startup(self):
        self.assertFalse(self.run_with(self.repack, 1, PowerCut(), undo=False))
        self.assertFalse(self.slot['modified'])
        app.settle_all_swaps()
        self.assert_repacked()

    def test_a_repack_that_goes_through_is_whole(self):
        self.repack()
        self.assert_repacked()
        self.assertTrue(self.slot['modified'])
        self.assertEqual(self.slot['changes'][0]['label'], app.REPACK_LABEL)


if __name__ == '__main__':
    unittest.main()
