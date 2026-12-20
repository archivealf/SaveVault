"""Starting From Zero's garments are not Bird in the Hand's (engine/storyblock.py, THE SET GIVEN BEFORE, 1.61.0;
GitHub #381: the Stuck story missions card flagged a game-written Autosave before Bird in the Hand).

The 24 'ch5start' garments (tools/gen_storyitems.py) are given at the end of Starting From Zero, before Bird in the Hand.
Up to 1.60 they counted as Bird in the Hand's own items, so a save the game wrote between the two missions was listed as
stuck, and the fix took out clothes the game had given and set their unlock states to 0. Now the card and the fix look
at Bird in the Hand's own 5 garments only; the 24 stay out of the bulk adds until Bird in the Hand is done, as before.

No game-written save between Starting From Zero (34a82283) and Bird in the Hand (5f04e6e1) is on the development machine,
so the save tests build that shape from the owner's game-written A4 (both still to come): the 24 garments added and
marked given (state 15, as the game writes them), and Starting From Zero's record put in (mocked). The other build is
A5 (both done), with Bird in the Hand's own 5 taken out and its record taken out (mocked). Both are skipped where the
saves aren't. Nothing from a save is kept here."""
import importlib.util
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)

import featurelib as fl  # noqa: E402
import guns  # noqa: E402
import itemcatalog  # noqa: E402
import items  # noqa: E402
import money  # noqa: E402
import storyblock as SB  # noqa: E402
import weaponunlocks as WU  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gen_storyitems', ROOT / 'tools' / 'gen_storyitems.py')
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

FEAT = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
A4, A5 = FEAT + 'A4', FEAT + 'A5'            # game-written: before Starting From Zero and Bird in the Hand; after both
SFZ, BIRD = 0x34a82283, 0x5f04e6e1           # bil_confr, coa_helis (dev_scratch/research/mission-control/02-gamefiles.md)


def _set(group):
    return {w: {int(h, 16) for h in G.STORY[group][w].split()} for w in SB.CHARACTERS}


OWN, BEFORE = _set('bird'), _set('ch5start')


def _load(p):
    with open(p, 'rb') as f:
        return f.read()                      # a copy in memory: the file is never written


def _have(b):
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    return {w: items._State(invs[items.NTH[w]], w).have for w in SB.CHARACTERS}


def _states(b, sets):
    found, _ = WU._lists(fl.Save(b))
    return {h: found[h][2] for w in SB.CHARACTERS for h in sets[w] if h in found}


def _give(b, sets):
    """The garments of sets added and marked given (state 15), as the game hands them out."""
    out, _ = items.apply(b, {'add': [{'owner': w, 'item': '%08x' % h} for w in SB.CHARACTERS for h in sorted(sets[w])]})
    out, _ = WU.apply(out)
    return out


def _bird(b):
    return next(m for m in SB.read(b)['missions'] if m['id'] == 'bird')


class Data(unittest.TestCase):
    def test_the_fix_looks_at_bird_in_the_hands_own_5_only(self):
        self.assertEqual({w: set(v) for w, v in SB.FIX['bird'].items()}, OWN)
        self.assertEqual({w: len(v) for w, v in OWN.items()}, {'lucia': 3, 'jason': 2})
        self.assertFalse(any(OWN[w] & BEFORE[w] for w in SB.CHARACTERS))

    def test_the_bulk_adds_still_leave_out_starting_from_zeros_set(self):
        self.assertEqual({w: len(v) for w, v in BEFORE.items()}, {'lucia': 13, 'jason': 11})
        for w in SB.CHARACTERS:
            self.assertEqual(set(SB.ITEMS['bird'][w]), OWN[w] | BEFORE[w])
        tagged = {int(e['id'], 16) for e in itemcatalog.ITEMS if 'story' in e['tg']}
        self.assertTrue(all(BEFORE[w] <= tagged for w in SB.CHARACTERS))

    def test_only_bird_in_the_hand_has_a_set_given_before(self):
        self.assertEqual([m['id'] for m in SB.MISSIONS if m.get('before')], ['bird'])
        for m in SB.MISSIONS:
            if m['id'] != 'bird':
                self.assertEqual(SB.FIX[m['id']], SB.ITEMS[m['id']], m['id'])

    def test_a_pending_bird_in_the_hand_still_pends_all_29(self):
        with mock.patch.object(SB, '_done', return_value=set()), \
                mock.patch.object(SB, '_holdings', lambda bb: {w: (set(), set(), {}) for w in SB.CHARACTERS}), \
                mock.patch.object(SB, '_marked', lambda *a: {}):
            r = SB.read(b'')
        bird = next(m for m in r['missions'] if m['id'] == 'bird')
        for w in SB.CHARACTERS:
            self.assertTrue(OWN[w] | BEFORE[w] <= {int(h, 16) for h in r['pending'][w]})
            self.assertEqual({int(h, 16) for h in bird['items'][w]}, OWN[w] | BEFORE[w])   # the toast names Bird in the Hand


@unittest.skipUnless(os.path.exists(A4), 'A4 is not on this computer')
class BetweenTheMissions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = _load(A4)
        cls.sfz = _give(cls.base, BEFORE)                                  # the end of Starting From Zero
        cls.early = _give(cls.sfz, OWN)                                    # and Bird in the Hand's own, too early

    def setUp(self):                                                       # Starting From Zero done, as in #381's Autosave
        self.real = SB._done
        p = mock.patch.object(SB, '_done', lambda bb: self.real(bb) | {SFZ})
        p.start()
        self.addCleanup(p.stop)

    def test_the_build_is_the_shape_the_game_writes(self):
        self.assertFalse(any(BEFORE[w] & _have(self.base)[w] for w in SB.CHARACTERS))
        have = _have(self.sfz)
        self.assertTrue(all(BEFORE[w] <= have[w] and not OWN[w] & have[w] for w in SB.CHARACTERS))
        self.assertEqual(set(_states(self.sfz, BEFORE).values()), {15})
        self.assertEqual(set(_states(self.sfz, OWN).values()), {0})
        self.assertIn(SFZ, SB._done(self.sfz))
        self.assertNotIn(BIRD, SB._done(self.sfz))

    def test_not_flagged(self):
        r = SB.read(self.sfz)
        bird = next(m for m in r['missions'] if m['id'] == 'bird')
        self.assertFalse(bird['done'])
        self.assertEqual(bird['owned'], {'lucia': [], 'jason': []})
        self.assertEqual(bird['marked'], {'lucia': [], 'jason': []})
        self.assertFalse(bird['canFix'])
        for w in SB.CHARACTERS:                                            # still left out of the bulk adds
            self.assertTrue(BEFORE[w] <= {int(h, 16) for h in r['pending'][w]})

    def test_the_fix_changes_nothing(self):
        self.assertEqual(SB.apply(self.sfz, {'missions': ['bird']}), (self.sfz, []))

    def test_early_bird_garments_are_flagged_and_only_they_are_fixed(self):
        bird = _bird(self.early)
        self.assertTrue(bird['canFix'])
        self.assertEqual({w: {int(o['id'], 16) for o in v} for w, v in bird['owned'].items()}, OWN)
        out, log = SB.apply(self.early, {'missions': ['bird']})
        self.assertEqual(sorted((x['character'], x['to'], bool(x.get('marked'))) for x in log),
                         [('jason', 2, False), ('jason', 2, True), ('lucia', 3, False), ('lucia', 3, True)])
        have = _have(out)
        self.assertTrue(all(not OWN[w] & have[w] and BEFORE[w] <= have[w] for w in SB.CHARACTERS))
        self.assertEqual(set(_states(out, OWN).values()), {0})
        self.assertEqual(set(_states(out, BEFORE).values()), {15})        # Starting From Zero's stay given
        self.assertFalse(_bird(out)['canFix'])
        self.assertEqual(SB.apply(out, {'missions': ['bird']}), (out, []))

    def test_bird_garments_marked_given_but_removed_are_still_offered(self):
        with mock.patch.object(WU, 'lower_garments', lambda bb, ids: (bb, {})):
            old, _ = SB.apply(self.early, {'missions': ['bird']})       # as 1.59's fix left it
        bird = _bird(old)
        self.assertEqual({w: len(v) for w, v in bird['marked'].items()}, {'lucia': 3, 'jason': 2})
        out, log = SB.apply(old, {'missions': ['bird']})
        self.assertEqual(sum(x['to'] for x in log if x.get('marked')), 5)
        self.assertEqual(set(_states(out, BEFORE).values()), {15})


@unittest.skipUnless(os.path.exists(A5), 'A5 is not on this computer')
class FromAfterBothMissions(unittest.TestCase):
    """A5 (both done) with Bird in the Hand's own 5 garments taken out and put back to 0, and its record taken out: what
    the game holds between the two missions, with Starting From Zero's 24 as the game itself wrote them."""

    def test_not_flagged_and_left_alone(self):
        b = _load(A5)
        real = SB._done
        self.assertTrue({SFZ, BIRD} <= real(b))
        s = fl.Save(b)
        t, _ = items.remove_garments(s.text(money.SEC_INV), {w: set(OWN[w]) for w in SB.CHARACTERS})
        s.set_text(money.SEC_INV, t)
        b, _ = WU.lower_garments(s.build(), {h for w in SB.CHARACTERS for h in OWN[w]})
        have = _have(b)
        self.assertTrue(all(BEFORE[w] <= have[w] and not OWN[w] & have[w] for w in SB.CHARACTERS))
        with mock.patch.object(SB, '_done', lambda bb: real(bb) - {BIRD}):
            bird = _bird(b)
            self.assertFalse(bird['done'])
            self.assertFalse(bird['canFix'])
            self.assertEqual(bird['owned'], {'lucia': [], 'jason': []})
            self.assertEqual(bird['marked'], {'lucia': [], 'jason': []})
            self.assertEqual(SB.apply(b, {'missions': ['bird']}), (b, []))


if __name__ == '__main__':
    unittest.main()
