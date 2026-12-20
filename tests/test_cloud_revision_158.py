"""The edited save's revision (engine/encsave.revision_of, fresh_revision, refresh_revision; app.fresh_revision; research
dev_scratch/research/cloudsize-158, GitHub #218 and #319). A game write gives a PS5 save a new SAVEDATA_REVISION (a
version-1 UUID: the commit time, a random clock sequence, the console's ID as node), PARAMS 0x68 the time and PARAMS 0x4C
one more; a send-back kept the old ones with other contents. With SAVEGARAGE_FRESH_REVISION=1 (Experimental) the edited
save gets what a game write gives it; off, nothing changes. Offline: synthetic folders, a made-up console node."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import os
import struct
import unittest
import uuid
import zipfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import encsave as E
from test_platforms import money_jsav
from test_cloud_alloc import ACCOUNT, counts_sfo, folder, snapshot

NODE = 0x0A0B0C0D0E0F                         # a made-up console ID, never a real one
SAVED = 1795520832                            # PARAMS' time of the original save
EDITED = 1796000000


def entries(sfo):
    return {k: (at, ln) for k, fmt, ln, at in E._sfo_entries(sfo)}


def game_sfo(mtime=SAVED, commits=3, lag=2737181, seq=0x210E):
    """param.sfo as the PS5 leaves it after a game write: the counts 64 + 64, a revision 0.27 s after PARAMS' time."""
    raw = bytearray(counts_sfo(64, 64))
    at = entries(bytes(raw))
    stamp = mtime * 10000000 + lag + E.UUID_EPOCH
    rev = uuid.UUID(fields=(stamp & 0xFFFFFFFF, (stamp >> 32) & 0xFFFF, ((stamp >> 48) & 0x0FFF) | 0x1000,
                            0x80 | (seq >> 8), seq & 0xFF, NODE))
    raw[at['SAVEDATA_REVISION'][0]:at['SAVEDATA_REVISION'][0] + 16] = rev.bytes_le
    p = at['PARAMS'][0]
    struct.pack_into('<I', raw, p, 0x01000000)
    struct.pack_into('<I', raw, p + 4, 0x1447854C)                       # the local user, kept as it is
    struct.pack_into('<Q', raw, p + E.PARAMS_MTIME, mtime)
    struct.pack_into('<I', raw, p + E.PARAMS_COMMITS, commits)
    return bytes(raw)


def changed(a, b):
    return [i for i in range(len(a)) if a[i] != b[i]]


class Revision(unittest.TestCase):
    def test_reads_a_game_write(self):
        r = E.revision_of(game_sfo())
        self.assertEqual((r['mtime'], r['commits']), (SAVED, 3))
        self.assertAlmostEqual(r['time'], SAVED + 0.2737181, places=5)

    def test_not_a_ps5_revision_is_unread(self):
        self.assertIsNone(E.revision_of(counts_sfo(64, 64)))                # zeros, as a tool makes it
        far = bytearray(game_sfo())
        struct.pack_into('<Q', far, entries(bytes(far))['PARAMS'][0] + E.PARAMS_MTIME, SAVED - 3600)
        self.assertIsNone(E.revision_of(bytes(far)))                       # the two times don't belong together
        self.assertEqual(E.fresh_revision(counts_sfo(64, 64), EDITED), (counts_sfo(64, 64), None))

    def test_fresh_is_what_a_game_write_gives(self):
        old = game_sfo()
        new, info = E.fresh_revision(old, EDITED, rand=lambda n: b'\x34\x12')
        at = entries(old)
        rev, par = at['SAVEDATA_REVISION'][0], at['PARAMS'][0]
        allowed = set(range(rev, rev + 16)) | set(range(par + E.PARAMS_MTIME, par + E.PARAMS_MTIME + 8)) | \
            set(range(par + E.PARAMS_COMMITS, par + E.PARAMS_COMMITS + 4))
        self.assertTrue(set(changed(old, new)) <= allowed)
        self.assertEqual(len(new), len(old))
        u = uuid.UUID(bytes_le=new[rev:rev + 16])
        self.assertEqual((u.version, u.variant, u.node, u.clock_seq), (1, uuid.RFC_4122, NODE, 0x1234))
        self.assertEqual(u.time, EDITED * 10000000 + E.REVISION_LAG + E.UUID_EPOCH)
        self.assertEqual((info['new']['mtime'], info['new']['commits']), (EDITED, 4))
        self.assertEqual(info['old'], E.revision_of(old))
        self.assertEqual(E.revision_of(new), info['new'])
        # every other field the game wrote is the original's: counts, account, user, title, subtitle
        self.assertEqual(E.sfo_blocks(new), (64, 64))
        self.assertEqual(E.account_of(new), ACCOUNT.hex())
        self.assertEqual(new[par:par + E.PARAMS_COMMITS], old[par:par + E.PARAMS_COMMITS])
        self.assertEqual(new[par + 0x70:par + 1024], old[par + 0x70:par + 1024])

    def test_always_newer_than_the_save(self):
        new, info = E.fresh_revision(game_sfo(), SAVED - 50)               # a computer clock behind the console's
        self.assertEqual(info['new']['mtime'], SAVED + 1)
        self.assertGreater(info['new']['time'], info['old']['time'])

    def test_two_edits_two_revisions(self):
        a, _ = E.fresh_revision(game_sfo(), EDITED)
        b, _ = E.fresh_revision(game_sfo(), EDITED + 1)
        self.assertNotEqual(E.revision_of(a)['revision'], E.revision_of(b)['revision'])


class Switch(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.top = folder(self.root, 64, 64, 128)
        (self.top / 'sce_sys' / 'param.sfo').write_bytes(game_sfo())

    def test_off_by_default(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(E.FRESH_REVISION_ENV, None)
            before = snapshot(self.top)
            self.assertIsNone(E.refresh_revision(str(self.top), EDITED))
            self.assertIsNone(app.fresh_revision(self.top, 'sdimg_SAVEDATASARC0003', EDITED))
            self.assertEqual(snapshot(self.top), before)

    def test_on_changes_param_sfo_only(self):
        before = snapshot(self.top)
        lines = []
        with patch.dict(os.environ, {E.FRESH_REVISION_ENV: '1'}), patch.object(app, 'log', lines.append):
            info = app.fresh_revision(self.top, 'sdimg_SAVEDATASARC0003', EDITED)
        after = snapshot(self.top)
        self.assertEqual({k for k in before if before[k] != after[k]}, {'sce_sys/param.sfo'})
        old, new = before['sce_sys/param.sfo'], after['sce_sys/param.sfo']
        self.assertLessEqual(len(changed(old, new)), 16 + 8 + 4)
        self.assertEqual(E.revision_of(new), info['new'])
        self.assertEqual(uuid.UUID(bytes_le=bytes.fromhex(info['new']['revision'])).node, NODE)
        self.assertEqual((info['new']['mtime'], info['new']['commits']), (EDITED, 4))
        self.assertEqual(len(lines), 1)
        self.assertIn('commit 3 -> 4', lines[0])
        self.assertNotIn('%012x' % NODE, lines[0].lower())                 # never the console's ID
        self.assertNotIn(chr(0x2014), lines[0])

    def test_on_leaves_a_tool_made_sfo(self):
        (self.top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(64, 64))
        before = snapshot(self.top)
        lines = []
        with patch.dict(os.environ, {E.FRESH_REVISION_ENV: '1'}), patch.object(app, 'log', lines.append):
            self.assertIsNone(app.fresh_revision(self.top, 'sdimg_SAVEDATASARC0003', EDITED))
        self.assertEqual(snapshot(self.top), before)
        self.assertIn('kept as it was', lines[0])

    def test_export_workspace(self):
        src = self.top
        before = snapshot(src)
        for on in (False, True):
            env = {E.FRESH_REVISION_ENV: '1' if on else '0'}
            with patch.dict(os.environ, env):
                z, made = E.build_workspace(str(src), 'sdimg_SAVEDATASARC0003', money_jsav(cash=5), ACCOUNT.hex(),
                                            str(self.root / ('w%d' % on)), now=EDITED)
            with zipfile.ZipFile(z) as zf:
                sent = zf.read('sdimg_SAVEDATASARC0003/sce_sys/param.sfo')
            self.assertEqual(snapshot(src), before)                         # the source kept for Undo is never changed
            if not on:
                self.assertNotIn('revision', made)
                self.assertEqual(sent, before['sce_sys/param.sfo'])
            else:
                self.assertEqual(made['revision']['new']['mtime'], made['time'])
                self.assertEqual(E.sfo_blocks(sent), E.sfo_blocks(before['sce_sys/param.sfo']))
                self.assertEqual(E.account_of(sent), ACCOUNT.hex())
                self.assertLessEqual(len(changed(sent, before["sce_sys/param.sfo"])), 16 + 8 + 4)


if __name__ == '__main__':
    unittest.main()
