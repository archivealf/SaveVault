"""activities2 (pull request #97, Flailes): the 32 activity entries of the unlock lists. 'full' on video games, races,
race challenges or drones raises that line's entries to state | 2 (the game's unlocked / paid value), the extra
'unlocks' all 32; entries the story may set (unlock_flow_story000_*, two race series, two race challenges) are never
written; the inferred and invented extras of the PR are not offered."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import activities2 as act
import featurelib as fl
from test_variant_unlock_states import A, B, C, D, unlock_section, states

ST = 'story000'
FLOW = fl.joaat('unlock_flow_story000_streetart_1010')
STORY_RACE = fl.joaat('unlock_racing_ambrosia')
ARCADE = [fl.joaat('unlock_arcade_%s_unlocked' % g) for g in act.ARCADE_UNLOCKS]
ALL = [fl.h(n) for n, _ in act.UNLOCKS]


def save(pairs_a, pairs_b=()):
    rows = [('int32', 'totalprogressmade', 0, ST, 0)]
    b = synth.container([(fl.STATS, synth.stats_section(rows)), (A, unlock_section(A, 0, pairs_a)),
                         (B, unlock_section(B, 1, list(pairs_b))), (C, unlock_section(C, 2, [])),
                         (D, unlock_section(D, 3, []))])
    return fl.Save(b).build()          # the container's tail as Save.build writes it, which the edit's check compares


class ActivityUnlocks(unittest.TestCase):
    def test_names(self):
        self.assertEqual(len(act.UNLOCKS), 32)
        self.assertNotIn(STORY_RACE, ALL)
        self.assertNotIn(FLOW, ALL)

    def test_extra_unlocks_all_and_nothing_else(self):
        half = len(ALL) // 2
        b = save([(u, 0) for u in ALL[:half]] + [(FLOW, 0), (STORY_RACE, 0)], [(u, 0) for u in ALL[half:]])
        out, log = act.apply(b, {'lines': [], 'extras': ['unlocks']})
        st = states(out)
        self.assertEqual({st[u] for u in ALL}, {2})
        self.assertEqual((st[FLOW], st[STORY_RACE]), (0, 0))
        self.assertEqual([x['what'] for x in log], ['unlocks'])
        self.assertEqual(act.apply(out, {'lines': [], 'extras': ['unlocks']}), (out, []))
        self.assertEqual(act.read(out)['extras'][0]['done'], 32)

    def test_higher_bits_kept(self):
        out, _ = act.apply(save([(ARCADE[0], 1), (ARCADE[1], 2)]), {'lines': [], 'extras': ['unlocks']})
        self.assertEqual((states(out)[ARCADE[0]], states(out)[ARCADE[1]]), (3, 2))

    def test_unlisted_entry_is_left_out(self):
        out, log = act.apply(save([(ARCADE[0], 0)]), {'lines': [], 'extras': ['unlocks']})
        self.assertEqual(set(states(out)), {ARCADE[0]})                 # nothing added to the lists
        self.assertEqual(len(log[0]['unlisted']), 31)

    def test_left_out_extras_are_refused(self):
        for x in ('gamecompletion', 'pooltables', 'golfchallenges', 'eris', 'gamestats'):
            with self.assertRaises(fl.FeatureError) as e:
                act.apply(save([]), {'lines': [], 'extras': [x], 'unverified_ok': True})
            self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError):
            act.apply(save([]), {'lines': [], 'extras': 'unlocks'})


if __name__ == '__main__':
    unittest.main()
