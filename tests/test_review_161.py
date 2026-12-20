"""Fixes from the 1.61.0 review.
- privports.give_back (oldmacports-161, #374): a hard link in the data folder to a file of root's elsewhere is that
  file, so a run with sudo must not give it to the user; Save Garage's own hard links (all names inside) still go back.
- Character looks and NPC swap (npcapply-161): the steps after a swap say Continue for the Autosave, an Xbox's
  Autosave (SARC0015 in its container) too, as the slot label does (isAuto).
Temporary folders only; os.chown is a stand-in."""
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(Path(__file__).resolve().parent)]
import privports as P                     # noqa: E402
import nodescript                         # noqa: E402

APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')


class HardLinks(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='sg_review161_'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.data = self.tmp / 'SaveGarage'
        (self.data / 'lib').mkdir(parents=True)
        outside = self.tmp / 'etc'
        outside.mkdir()
        (outside / 'sudoers').write_text('root ALL=(ALL) ALL\n')
        try:
            os.link(str(outside / 'sudoers'), str(self.data / 'planted'))
            (self.data / 'lib' / 'payload').write_text('x')
            os.link(str(self.data / 'lib' / 'payload'), str(self.data / 'staged'))
        except OSError as e:
            self.skipTest('no hard links here: %s' % e)
        (self.data / 'config.json').write_text('{}')
        real = os.lstat

        def lstat(p):                       # everything reads as root's
            fields = list(real(p))
            fields[stat.ST_UID] = 0
            return os.stat_result(fields)
        p = patch.object(P.os, 'lstat', lstat)
        p.start()
        self.addCleanup(p.stop)
        self.calls = []

    def chown(self, path, uid, gid, follow_symlinks=True):
        self.calls.append(os.path.relpath(path, str(self.data)))

    def test_a_link_to_a_file_outside_stays_roots(self):
        P.give_back(self.data, owner=(501, 20), chown=self.chown)
        self.assertNotIn('planted', self.calls)
        for name in ('config.json', 'lib/payload', 'staged', '.', 'lib'):    # its own links, both names inside: given back
            self.assertIn(name, self.calls)

    def test_named_path_too(self):
        P.give_back(self.data, paths=[self.data / 'planted', self.data / 'config.json'], recurse=False,
                    owner=(501, 20), chown=self.chown)
        self.assertEqual(self.calls, ['config.json'])


class AutosaveSteps(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_xbox_autosave_is_the_autosave(self):
        lines = [l for l in APP.splitlines() if l.lstrip().startswith(('const isAuto = ', 'const clAuto = '))]
        self.assertEqual(len(lines), 2)
        js = '\n'.join(lines) + r"""
process.stdout.write(JSON.stringify([clAuto({file: 'sdimg_sce_sdmemory'}), clAuto({file: 'x', xboxContainer: true, inner: 'SARC0015'}),
  clAuto({file: 'sdimg_SAVEDATASARC0001'}), clAuto({file: 'x', xboxContainer: true, inner: 'SARC0003'}), clAuto(null)]));
"""
        proc = nodescript.run(['node', '-e', js], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, '[true,true,false,false,false]')


if __name__ == '__main__':
    unittest.main()
