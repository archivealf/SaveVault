"""Basketball hoops, Apply again (engine/hoops.py, 1.49.0; hotcrispy): a save whose hoops an older version scored got
the map and the county counts on Apply again, but the basketball page still read 8 shots, 8 jump shots and a streak of 6
for 100 hoops, and its Eris challenge unticked. The hoops edit now raises Shots and Jump shots to the hoops scored where
they are lower (a scored hoop is a made basket: in every game-written save Shots = Jump shots + Layups >= hoops scored),
gives a streak of 1 where it is 0, and with all 100 hoops ticks challengescompleted.basketball (experimental). Layups
and a higher shot count or streak are the player's and stay. Apply again picks it up, and a second run changes
nothing."""
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import hoops
import reapply
import savedit

REAL = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005'
PICK = {'hoops': 'all', 'scored': True, 'county_counters': 'update'}       # the page's pick (reapply.PICKS)
OLD = dict(PICK, shots='skip', eris=False)                                  # what 1.48.0 wrote for it


class FakeStats:
    def __init__(self, **v):
        self.v = {hoops.SHOTS: v.get('shots', 0), hoops.JUMP_SHOTS: v.get('jump', 0), hoops.LAYUPS: v.get('layups', 0),
                  hoops.STREAK: v.get('streak', 0), hoops.ERIS: v.get('eris', False)}

    def value(self, base, q=0, owner=None, default=None):
        return self.v.get((base, q), default)


def plan(n, **v):
    return {k: new for k, new, _, _ in hoops._scoring_plan(FakeStats(**v), n, 'floor', True)}


class Plan(unittest.TestCase):
    def test_hotcrispys_page(self):
        self.assertEqual(plan(100, shots=8, jump=8, layups=0, streak=6),
                         {hoops.SHOTS: 100, hoops.JUMP_SHOTS: 100, hoops.ERIS: True})

    def test_layups_count_towards_the_shots(self):
        self.assertEqual(plan(100, shots=30, jump=10, layups=20, streak=4), {hoops.SHOTS: 100, hoops.JUMP_SHOTS: 80, hoops.ERIS: True})

    def test_the_players_own_figures_stay(self):
        self.assertEqual(plan(100, shots=360, jump=240, layups=120, streak=25, eris=True), {})

    def test_eris_only_with_every_hoop(self):
        self.assertEqual(plan(90, shots=0, jump=0), {hoops.SHOTS: 90, hoops.JUMP_SHOTS: 90, hoops.STREAK: 1})

    def test_switches(self):
        self.assertEqual(hoops._scoring_plan(FakeStats(), 100, 'skip', False), [])
        self.assertEqual(plan(0), {})
        with self.assertRaises(fl.FeatureError):
            hoops.apply(b'', {'shots': 'max'})


def bball(b):
    st = fl.Stats(fl.Save(b).text(fl.STATS))
    return tuple(st.value(*k) for k in (hoops.SHOTS, hoops.JUMP_SHOTS, hoops.LAYUPS, hoops.STREAK, hoops.ERIS))


@unittest.skipUnless(os.path.isfile(REAL), "the owner's decrypted save is not on this computer")
class ApplyAgain(unittest.TestCase):
    def test_an_older_versions_hoops_get_the_page_stats(self):
        b = open(REAL, 'rb').read()
        self.assertEqual(bball(b), (3, 3, 0, 3, False))                   # the game's: 1 hoop, 3 jump shots, streak 3
        old = savedit.apply(b, {'completion': {'hoops': OLD}})[0]
        self.assertEqual(bball(old), (3, 3, 0, 3, False))
        found = reapply.check(old)
        self.assertEqual(found['hoops']['choice'], PICK)
        once = savedit.apply(old, {'completion': {'hoops': found['hoops']['choice']}})[0]
        self.assertEqual(bball(once), (100, 100, 0, 3, True))
        self.assertNotIn('hoops', reapply.check(once))
        self.assertEqual(savedit.apply(once, {'completion': {'hoops': PICK}})[0], once)

    def test_the_eris_entry_is_no_longer_experimental(self):
        """Tested on a PS5 on 4 Dec 2026 (the Eris challenge ticked): no entry is flagged experimental any more."""
        b = open(REAL, 'rb').read()
        out, log = hoops.apply(b, PICK)
        self.assertEqual([x for x in log if x.get('what') == 'hoops_experimental' or x.get('experimental')], [])
        self.assertIs(bball(out)[4], True)

    def test_skip_keeps_the_old_behaviour(self):
        b = open(REAL, 'rb').read()
        out, _ = hoops.apply(b, OLD)
        self.assertEqual(bball(out), bball(b))


if __name__ == '__main__':
    unittest.main()
