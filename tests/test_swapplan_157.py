# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0, after issue #276: a swap cut at any step, or a plan a power cut left empty or unreadable, settles whole.

Two edges the #276 fix left: finish_swap removed its plan before it cleared what it had set aside, so a cut between the
two made startup put back a file the edit meant to drop (.edited-at.txt for an edit that couldn't be dated: the next edit
showed the first one's time); and the plan wasn't written to the disk (fsync), so a power cut could leave it empty, and
every later Save edits or Re-pack in that download failed on it (JSONDecodeError) until someone removed it by hand.

Now everything staged and the plan are fsynced before the first rename, the set-aside copies go before the plan, an undo
cut short is done to the end (.unswap.json), and a plan that can't be read is taken as none: the earlier save is put back,
or, if every rename was done, only the set-aside copies are cleared. Here the cut falls after every single file system
step of a second Save edits, of its undo, and with the plan emptied or garbled at each of them."""
import errno
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_resave_276 import PowerCut, Session, SLOT, enospc, snapshot, app

DATE = SLOT + '.edited-at.txt'
PLAN = '.%s.swap.json' % SLOT
OPS = ('rename', 'replace', 'unlink', 'rmdir')


class Steps:
    """Every rename, replace, unlink and rmdir (shutil.rmtree's too) counted from 0: the one at fail_at fails as on a full
    drive instead of running; after the one at cut_after nothing more runs (a power cut), not even an except's clean-up."""
    def __init__(self, fail_at=None, cut_after=None):
        self.fail_at, self.cut_after, self.n = fail_at, cut_after, 0
        self.patches = [patch.object(os, op, self.wrap(getattr(os, op))) for op in OPS]

    def wrap(self, real):
        def op(*a, **k):
            n = self.n
            self.n += 1
            if self.cut_after is not None and n > self.cut_after:
                raise PowerCut()                      # the process is gone: no clean-up runs either
            if n == self.fail_at:
                raise enospc(str(a[0]))
            out = real(*a, **k)
            if n == self.cut_after:
                raise PowerCut()
            return out
        return op

    def __enter__(self):
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()


class Cut(Session):
    """A second Save edits (SECOND, not dated: the first edit's .edited-at.txt is to go) cut short at each step."""
    def setUp(self):
        super().setUp()
        (self.mod / DATE).write_text('2026-12-10T12:00:00Z', 'ascii')
        self.first = snapshot(self.mod)
        self.keep = self.sess.with_name('keep')
        shutil.copytree(self.sess, self.keep)
        self.was = dict(self.slot)
        self.log = patch.object(app, 'log')
        self.log.start()
        self.new = self.attempt()
        self.assertNotIn(DATE, self.new)
        self.restore()

    def tearDown(self):
        self.log.stop()
        super().tearDown()

    def restore(self):
        shutil.rmtree(self.sess)
        shutil.copytree(self.keep, self.sess)
        self.slot.clear()
        self.slot.update(self.was)

    def attempt(self, **steps):
        """The second save with Steps(**steps), then startup (settle_all_swaps): what mod/ is left as. The save going
        through is fine too (the steps past its end)."""
        with Steps(**steps) as s:
            try:
                self.save(b'SECOND')
            except BaseException as e:      # noqa: B036 - the PowerCut too
                if not isinstance(e, (PowerCut, OSError)):
                    raise
        self.steps = s.n
        app.settle_all_swaps()
        return snapshot(self.mod)

    def assert_saves_after(self):
        """Nothing left beside the save, and the next Save edits goes through, undated."""
        self.assertEqual([p.name for p in self.mod.iterdir() if p.name.startswith('.')], [])
        self.save(b'THIRD')
        self.assertEqual((self.mod / SLOT / 'SARC0001').read_bytes(), b'THIRD')
        self.assertFalse((self.mod / DATE).exists())
        self.assertEqual(sorted(p.name for p in self.mod.iterdir()),
                         [SLOT, SLOT + '.changes.json', SLOT + '.edits.json', SLOT + '.encrypt-pending'])

    def each_step(self, test, start=0, **steps):
        """test(n, settled) for the cut after each step n (from start) of a second save, until one goes through uncut.
        Returns how many steps that save took."""
        n = start
        while True:
            got = self.attempt(cut_after=n, **steps)
            if n >= self.steps:                       # went through: no step n
                return n
            with self.subTest(cut_after=n, **steps):
                test(n, got)
                self.assert_saves_after()
            self.restore()
            n += 1

    def test_a_cut_after_any_step_leaves_one_save_or_the_other(self):
        seen = []

        def test(n, got):
            self.assertIn(got, (self.first, self.new))
            seen.append(got == self.new)
            if seen[-1]:
                self.assertNotIn(DATE, got)           # a dropped date is never put back
        self.assertGreater(self.each_step(test), 10)
        self.assertEqual(seen, sorted(seen))          # the first save up to the plan, the second from it on
        self.assertFalse(seen[0])
        self.assertTrue(seen[-1])

    def test_a_cut_while_clearing_after_the_plan_keeps_the_date_dropped(self):
        # the probe: the cut once the plan is gone and before the set-aside .edited-at.txt was removed
        real, cut = Path.unlink, []

        def unlink(path, *a, **k):
            real(path, *a, **k)
            if path.name == PLAN:
                cut.append(path)
                raise PowerCut()
        with patch.object(Path, 'unlink', unlink), self.assertRaises(PowerCut):
            self.save(b'SECOND')
        self.assertTrue(cut)
        app.settle_all_swaps()
        self.assertEqual(snapshot(self.mod), self.new)
        self.assert_saves_after()

    def test_an_undo_cut_short_is_done_to_the_end(self):
        tried = 0
        for fail in range(self.attempt_steps()):
            self.attempt(fail_at=fail)
            alone = snapshot(self.mod)                # the failure alone: undone, or all in already
            self.assertIn(alone, (self.first, self.new))
            self.restore()

            def test(n, got):
                self.assertEqual(got, alone)
            tried += self.each_step(test, start=fail + 1, fail_at=fail) > fail + 1     # cut after it, in the undo
            self.restore()
        self.assertGreater(tried, 5)

    def attempt_steps(self):
        self.attempt()
        n = self.steps
        self.restore()
        return n

    def test_a_plan_emptied_or_garbled_at_any_step_settles_and_saves_work(self):
        for bad in (b'', b'{"parts": ["S1"', b'\x00\x00\x00\x00', b'[]', b'{"parts": ["../x"], "put": [], "had": []}'):
            plan = self.mod / PLAN
            n = 0
            while True:
                with Steps(cut_after=n) as s:
                    try:
                        self.save(b'SECOND')
                    except PowerCut:
                        pass
                if n >= s.n:
                    break
                with self.subTest(bad=bad, cut_after=n):
                    had = plan.exists()
                    if had:
                        plan.write_bytes(bad)        # a power cut before the plan reached the disk
                    staged = [p.name for p in self.mod.iterdir() if p.name.endswith('.part')]
                    app.settle_all_swaps()
                    got = snapshot(self.mod)
                    self.assertIn(got, (self.first, self.new))
                    if had:
                        self.assertEqual(got == self.new, not staged)    # all in only when nothing waited
                    self.assert_saves_after()
                self.restore()
                n += 1


class BadPlan(Session):
    """A plan left empty or garbled beside a save that is whole (the first edit): Save edits must not fail on it."""
    def setUp(self):
        super().setUp()
        self.plan = self.mod / ('.%s.swap.json' % SLOT)

    def test_an_empty_or_garbled_plan_never_blocks_saving(self):
        for bad in (b'', b'{', b'\xff\xfe garbage', b'null', b'{"parts": [], "put": [], "had": []}',
                    b'{"parts": ["/etc"], "put": [], "had": []}'):
            with self.subTest(bad=bad):
                self.plan.write_bytes(bad)
                self.save(b'SECOND')
                self.assertEqual((self.mod / SLOT / 'SARC0001').read_bytes(), b'SECOND')
                self.assertFalse(self.plan.exists())
                self.save(b'FIRST')

    def test_startup_drops_an_unreadable_plan_and_keeps_the_save(self):
        self.plan.write_bytes(b'')
        with patch.object(app, 'log') as log:
            app.settle_all_swaps()
        self.assertEqual(snapshot(self.mod), self.first)
        self.assertIn('could not be read', ' '.join(c[0][0] for c in log.call_args_list))

    def test_an_unreadable_undo_plan_is_dropped_too(self):
        (self.mod / ('.%s.unswap.json' % SLOT)).write_bytes(b'')
        app.settle_all_swaps()
        self.assertEqual(snapshot(self.mod), self.first)
        self.save(b'SECOND')

    def test_repack_works_past_an_unreadable_plan(self):
        self.plan.write_bytes(b'')
        fixable = {'slots': [{'file': SLOT, 'fixable': True, 'problems': ['room'], 'repacked': False, 'flagged': True}]}
        with patch.object(app, 'cloud_check', return_value=fixable):
            app.job_repack([SLOT], 'sel')
        self.assertFalse(self.plan.exists())
        self.assertEqual(app.saved_edits(self.sess, SLOT)[1][0]['label'], app.REPACK_LABEL)


class Durable(Session):
    def test_the_plan_and_what_it_points_to_are_on_the_disk_before_the_renames(self):
        real, synced, order = app.write_whole, [], []

        def write(path, data, sync=False):
            if sync:
                synced.append(Path(path).name)
            return real(path, data, sync=sync)
        real_rename = Path.rename

        def rename(path, target):
            order.append(('rename', path.name))
            return real_rename(path, target)
        real_sync_tree = app.sync_tree

        def sync_tree(path):
            order.append(('tree', Path(path).name))
            return real_sync_tree(path)
        with patch.object(app, 'write_whole', side_effect=write), patch.object(Path, 'rename', rename), \
                patch.object(app, 'sync_tree', side_effect=sync_tree), patch.object(os, 'fsync', wraps=os.fsync) as fs:
            self.save(b'SECOND')
        self.assertEqual(synced, ['.%s%s.part' % (SLOT, e) for e in ('.edits.json', '.changes.json', '.encrypt-pending')]
                         + ['.%s.swap.json' % SLOT])
        self.assertEqual(order[0], ('tree', '.%s.part' % SLOT))
        self.assertGreater(fs.call_count, 4)

    def test_write_whole_with_sync_fsyncs_the_file_and_its_folder(self):
        path = self.sess / 'x.json'
        with patch.object(os, 'fsync', wraps=os.fsync) as fs, patch.object(app, 'sync_dir', wraps=app.sync_dir) as sd:
            app.write_whole(path, '{}', sync=True)
        self.assertEqual(path.read_text(), '{}')
        self.assertGreaterEqual(fs.call_count, 1)
        sd.assert_called_with(self.sess)
        with patch.object(os, 'fsync') as fs:
            app.write_whole(path, '[]')
        fs.assert_not_called()

    def test_a_set_aside_copy_that_cant_be_cleared_never_fails_a_save(self):
        (self.mod / DATE).write_text('2026-12-10T12:00:00Z', 'ascii')
        real = app._remove

        def remove(path):
            if path.name == '.%s.old' % DATE and path.exists():
                raise PermissionError(errno.EACCES, 'in use', str(path))
            return real(path)
        with patch.object(app, '_remove', side_effect=remove), patch.object(app, 'log'):
            self.save(b'SECOND')                      # went through; the plan stays for the next time
        self.assertTrue((self.mod / PLAN).exists())
        self.assertFalse((self.mod / DATE).exists())
        app.settle_all_swaps()                        # cleared now, the date not put back
        self.assertFalse((self.mod / PLAN).exists())
        self.assertFalse((self.mod / DATE).exists())
        self.save(b'THIRD')
        self.assertEqual((self.mod / SLOT / 'SARC0001').read_bytes(), b'THIRD')


if __name__ == '__main__':
    unittest.main()
