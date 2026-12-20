"""1.51.0: Raise to gold on the race challenges also raises the medal the map reads (activities2.RACE_MEDAL_INT; Discord:
the Gellhorn Raceway trial read gold in Stats and silver on the map; GitHub #117). The game keeps it in
ScriptContentPersistent 0924889d, one below stats highestmedal; only an int the game made is raised, never added."""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import activities2 as A
import featurelib as fl

SAVES = Path('/home/helm/projects/gta-6-save/saves')
PICK = {'lines': ['racechallenges'], 'level': 'full', 'unverified_ok': True}


def persistent(pairs):
    rows = ','.join('{"$0x6098a50e":{"$data":"0x%08x"},"$0xf4e53011":%d}' % kv for kv in pairs)
    return ('{"$0x24d043f2":{"$0xc5c89169":{"$0x45a134ec":{"$0x0924889d":[%s]}}}}' % rows).encode()


def ints(b):
    t = fl.Save(b).text(A.SCRIPT_PERSISTENT)
    return {int(k, 16): int(v) for k, v in re.findall(rb'"0x([0-9a-f]{8})"\},"\$0xf4e53011":(-?\d+)', t)}


class MedalInts(unittest.TestCase):
    def test_raises_only_known_ints_below_gold(self):
        gell, f1 = A.RACE_MEDAL_INT['gellhornracewaydragstrip'], A.RACE_MEDAL_INT['gellhornracewayambienttimetrial']
        t = persistent([(0x88bf5d7b, 11196), (gell, 2), (f1, 3), (0x12345678, 1), (0xd50b94ee, 858941160)])
        new, n = A._medal_ints(t)
        self.assertEqual(n, 1)
        doc = json.loads(new)['$0x24d043f2']['$0xc5c89169']['$0x45a134ec']['$0x0924889d']
        self.assertEqual([r['$0xf4e53011'] for r in doc], [11196, 3, 3, 1, 858941160])    # the best time and others kept
        self.assertEqual(A._medal_ints(new), (new, 0))                                    # idempotent
        self.assertEqual(A._medal_ints(persistent([]))[1], 0)                             # nothing added

    def test_every_challenge_key_is_a_race_challenge(self):
        names = {c for c, _ in A.RACE_CHALLENGES}
        self.assertLessEqual(set(A.RACE_MEDAL_INT), names)
        self.assertEqual(len(set(A.RACE_MEDAL_INT.values())), len(A.RACE_MEDAL_INT))

    @unittest.skipUnless((SAVES / 'SARC0001').is_file() and (SAVES / 'SARC0000 (2)').is_file(), 'game-written saves not here')
    def test_game_written_saves(self):
        # the game's own: every known int is highestmedal - 1 (six golds at 3, f1ce4060 silver at 2; Gellhorn silver at 2)
        for name in ('SARC0001', 'SARC0000 (2)'):
            b = (SAVES / name).read_bytes()
            st, have = fl.Stats(fl.Save(b).text(fl.STATS)), ints(b)
            for c, k in A.RACE_MEDAL_INT.items():
                if k in have:
                    self.assertEqual(have[k], st.value('highestmedal', c) - 1, (name, c))
            out, log = A.apply(b, PICK)
            after = ints(out)
            for c, k in A.RACE_MEDAL_INT.items():
                if k in have:
                    self.assertEqual(after[k], A.MEDAL_INT_GOLD)
            self.assertEqual(set(after) - set(have), set())                                # no int added
            self.assertTrue(any(x.get('what') == 'race_medals' for x in log))
            self.assertEqual(A.apply(out, PICK), (out, []))                                # Apply again: nothing left


if __name__ == '__main__':
    unittest.main()
