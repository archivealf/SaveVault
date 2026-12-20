"""now()'s shared-head disambiguation reads a PARTIAL save correctly (nowshare-160).

charlooks.now() decides which look a save's records hold. When two looks share a head kit it must pick the one the
records best account for. The old tiebreak scored each candidate by the FRACTION of its own kit set the save holds,
which is biased toward the look with the SMALLER set: redneck17b (model 0x5d4c75e3a4f64366) and Yacht Crew Mid (F)
(s_f_x_aa_yachtcrewmid_00) share head 85b3e49b and eyes 9aafe86d; redneck's non-own set is large, Yacht's is small, so
a save that holds only PART of redneck (notably the exact face+hair set an earlier version wrote for this look before
it became a full look, git 5a894a8c) made Yacht's fraction win and now() mis-read a redneck save as Yacht.

The fix prefers the candidate with the greater ABSOLUTE overlap (how many of the save's kits that look accounts for),
keeping the fraction as a secondary tiebreak. This test pins: the earlier-version face+hair-only redneck set resolves
to redneck17b; the full redneck resolves to redneck17b; a genuine full Yacht save still resolves to Yacht (the overlap
is asymmetric, so a real Yacht save is never misread as redneck); and the Niko-over-Kodak shared-head case still
resolves to Niko Bellic (hitman), unchanged. now() is exercised directly on hand-built look records."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C

LUCIA = 'lucia'
JASON = 'jason'
# The exact face+hair set an earlier version wrote for redneck17b, before it became a full look (git 5a894a8c): a
# 'people' look of six face kits and three hair kits, no complexion and no body. A save written then holds only this.
REDNECK_FACE_HAIR = ['9aafe86d', '9a20772d', 'adb206b7', '85b3e49b', 'da4d2c04', 'ed030e9a',
                     'd0ca3df5', '2610cc2d', 'b729b424']
HEAD = '85b3e49b'       # redneck17b's head, also Yacht Crew Mid (F)'s
EYES = '9aafe86d'       # redneck17b's eyes, also Yacht Crew Mid (F)'s


def recs(kits):
    """A single look record holding these kits (now() only reads the kits, not the slot or span)."""
    return [(0x3db5f65a, (0, 0), [(k, L.BASE) for k in kits])]


def look_kits(who, pid):
    p = L.PRESETS[(who, pid)]
    return [k for g in L.GROUPS for k, _ in p[g]]


class SharedHead(unittest.TestCase):
    def test_redneck_and_yacht_share_head_and_eyes(self):
        yacht = look_kits(LUCIA, 's_f_x_aa_yachtcrewmid_00')
        redneck = look_kits(LUCIA, 'redneck17b')
        for k in (HEAD, EYES):
            self.assertIn(k, yacht)
            self.assertIn(k, redneck)

    def test_earlier_version_face_hair_partial_reads_as_redneck(self):
        """The bug: this set makes Yacht's fraction win under the old tiebreak. It must read as redneck17b."""
        self.assertEqual(L.now(LUCIA, recs(REDNECK_FACE_HAIR)), 'redneck17b')

    def test_full_redneck_reads_as_redneck(self):
        self.assertEqual(L.now(LUCIA, recs(look_kits(LUCIA, 'redneck17b'))), 'redneck17b')

    def test_genuine_full_yacht_reads_as_yacht(self):
        """The overlap is asymmetric: a real Yacht save holds none of redneck's distinguishing kits, so it is never
        misread as redneck."""
        self.assertEqual(L.now(LUCIA, recs(look_kits(LUCIA, 's_f_x_aa_yachtcrewmid_00'))),
                         's_f_x_aa_yachtcrewmid_00')

    def test_niko_over_kodak_still_reads_as_niko(self):
        """The console-tuned case now() was built for must not regress: a save written as the 1.59.1 Niko holds
        Niko's whole kit set (charlooks.LEGACY) over Kodak's shared head, and none of Kodak's own body or skin."""
        niko = sorted(L.LEGACY[(JASON, 'hitman')])
        self.assertEqual(L.now(JASON, recs(niko)), 'hitman')

    def test_bella_and_tourist_shared_head_and_eyes_resolve_each_way(self):
        """FINDING 2 (nowshare-160): bella_npc15 shares head 0729c39e AND eyes 3cd8ba84 with Tourist Vacation
        Shopping (F) (ped_faca9bc2). Each full look still resolves to itself; only a degenerate record of the two
        shared kits alone is ambiguous (it falls to the fraction tiebreak), and bella never writes such a record."""
        self.assertEqual(L.now(LUCIA, recs(look_kits(LUCIA, 'bella_npc15'))), 'bella_npc15')
        self.assertEqual(L.now(LUCIA, recs(look_kits(LUCIA, 'ped_faca9bc2'))), 'ped_faca9bc2')
        shared = ({k for g in L.GROUPS for k, _ in L.PRESETS[(LUCIA, 'bella_npc15')][g] if k not in C.OWN[LUCIA]}
                  & {k for g in L.GROUPS for k, _ in L.PRESETS[(LUCIA, 'ped_faca9bc2')][g] if k not in C.OWN[LUCIA]})
        self.assertEqual(shared, {'0729c39e', '3cd8ba84'})


if __name__ == '__main__':
    unittest.main()
