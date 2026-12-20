"""The shooting ranges line at 'full' (1.51.0, from pull request #128 by NexusRisen, tested on a PS5 by him): besides
gold in the stats, each course's own medals in ContentPools, as the game-written 100% saves hold them (SHOOTING RANGE
RECORDS in activities2.py).

finished, passed_bronze, passed_silver and passed_gold of each known course appended at the end of its pool's list;
the dnf and failed pairs the game keeps stay; a pool the game hasn't made is skipped, never created; a course-by-course
pick writes the stats only; written twice, nothing changes; 'Apply again' offers it on a save whose line already reads
done. Synthetic saves; copies of the game-written saves when they are on this computer."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import activities2 as A
import featurelib as fl
import reapply
from test_activities2_medals import ALL_GOLD, NONE, save as medal_save

PAIRS_KEY = '$0xee18971a'
DNF = 0xd56f86b2
P1, P2, P3 = sorted(A.RANGE_CONTENT)[:3]
WHOLE = {'lines': ['shootingranges'], 'level': 'full'}
VIC = '/home/helm/projects/gta-6-save/saves/test vicos/sdimg_SAVEDATASARC0000/SARC0000'
S45 = '/home/helm/projects/gta-6-save/saves/SARC0005'          # a player's 45% save: six range pools, three partly filled


def pools_section(p1_pairs, with_p2=True):
    """ContentPools: the first range pool with p1_pairs, the second empty (or not made yet), a race pool."""
    states = [{'$key': '0x%08x' % P1, '$0x9147ec30': [],
               PAIRS_KEY: [{'$0x7ba4461c': c, '$0x98bab591': {'$data': '0x%08x' % u}} for c, u in p1_pairs]}]
    if with_p2:
        states.append({'$key': '0x%08x' % P2, '$0x9147ec30': [], PAIRS_KEY: []})
    states.append({'$key': '0x84f50707', '$0x9147ec30': [], PAIRS_KEY: []})
    return synth.code_section(A.POOLS, {'$0x86ed7191': sorted(states, key=lambda x: int(x['$key'], 16))})


def save(p1_pairs=(), with_p2=True, counters=NONE, medal=0):
    b = medal_save(medal, counters)
    secs = list(synth.sections(b).items())
    return synth.container(secs + [(A.POOLS, pools_section(p1_pairs, with_p2))])


def pairs(b, pool):
    doc = json.loads(fl.Save(b).text(A.POOLS))
    st = next(x for x in doc[fl.CODE][fl.key(A.POOLS)]['$0x86ed7191'] if int(x['$key'], 16) == pool)
    return [(x['$0x7ba4461c'], int(x['$0x98bab591']['$data'], 16)) for x in st[PAIRS_KEY]]


class Constants(unittest.TestCase):
    def test_the_42(self):
        ids = [c for cs in A.RANGE_CONTENT.values() for c in cs]
        self.assertEqual((len(A.RANGE_CONTENT), len(ids), len(set(ids))), (12, 42, 42))
        self.assertEqual(sorted(len(c) for c in A.RANGE_CONTENT.values()), [3] * 6 + [4] * 6)
        self.assertEqual(A.RANGE_PLACES, (fl.joaat('finished'), fl.joaat('passed_bronze'), fl.joaat('passed_silver'),
                                          fl.joaat('passed_gold')))
        for p in A.RANGE_CONTENT:
            self.assertEqual(A._places(p), A.RANGE_PLACES)


class Records(unittest.TestCase):
    def test_whole_line_writes_the_medals(self):
        c0 = A.RANGE_CONTENT[P1][0]
        b = save(p1_pairs=[(c0, A.FINISHED), (c0, DNF), (c0, A.PASSED_BRONZE)], with_p2=True)
        out, log = A.apply(b, WHOLE)
        rec = next(x for x in log if x['what'] == 'race_records')
        self.assertEqual(rec['ranges'], 'tested by NexusRisen')
        got = pairs(out, P1)
        self.assertEqual(got[:3], [(c0, A.FINISHED), (c0, DNF), (c0, A.PASSED_BRONZE)])   # kept, in place, dnf too
        want = [(c, u) for c in A.RANGE_CONTENT[P1] for u in A.RANGE_PLACES if (c, u) not in got[:3]]
        self.assertEqual(got[3:], want)                                                   # appended in order
        self.assertEqual(pairs(out, P2), [(c, u) for c in A.RANGE_CONTENT[P2] for u in A.RANGE_PLACES])
        self.assertEqual(pairs(out, 0x84f50707), [])                                      # a race pool: untouched
        self.assertIn('0x%08x' % P3, rec['skipped'])                                      # not made: skipped
        self.assertEqual(A.apply(out, WHOLE), (out, []))                                  # written twice: nothing
        line = next(x for x in A.read(out)['lines'] if x['key'] == 'shootingranges')
        self.assertEqual(sum(x['won'] for x in line['records']), len(A.RANGE_CONTENT[P1]) + len(A.RANGE_CONTENT[P2]))

    def test_a_pool_is_never_made(self):
        out, log = A.apply(save(with_p2=False), WHOLE)
        doc = json.loads(fl.Save(out).text(A.POOLS))
        keys = [int(x['$key'], 16) for x in doc[fl.CODE][fl.key(A.POOLS)]['$0x86ed7191']]
        self.assertEqual(keys, sorted([P1, 0x84f50707]))

    def test_course_pick_writes_stats_only(self):
        b = save()
        one = sorted(A.COURSE_IDS)[:2]
        out, log = A.apply(b, dict(WHOLE, courses=one))
        self.assertEqual(fl.Save(out).text(A.POOLS), fl.Save(b).text(A.POOLS))
        self.assertFalse([x for x in log if x['what'] == 'race_records'])
        out, log = A.apply(b, dict(WHOLE, courses=sorted(A.COURSE_IDS)))      # every course named: the whole line
        self.assertTrue([x for x in log if x['what'] == 'race_records'])

    def test_apply_again_offers_it(self):
        # the line already done by an older version (gold in the stats, no records): Apply again writes them
        b = save(counters=ALL_GOLD, medal=4)
        pick = reapply.activity_choice(next(x for x in A.read(b)['lines'] if x['key'] == 'shootingranges'))
        self.assertGreater(reapply._changes(b, 'activities2', pick), 0)
        out, log = A.apply(b, pick)
        self.assertTrue([x for x in log if x['what'] == 'race_records'])
        self.assertEqual(reapply._changes(out, 'activities2', pick), 0)       # offered no more once written


@unittest.skipUnless(os.path.exists(VIC) and os.path.exists(S45), 'the game-written saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_100_percent_save_already_holds_them(self):
        b = pathlib.Path(VIC).read_bytes()
        line = next(x for x in A.read(b)['lines'] if x['key'] == 'shootingranges')
        self.assertEqual(sum(x['won'] for x in line['records']), 42)
        out, _ = A.apply(b, WHOLE)
        self.assertEqual(fl.Save(out).text(A.POOLS), fl.Save(b).text(A.POOLS))

    def test_45_percent_save(self):
        b = pathlib.Path(S45).read_bytes()
        out, log = A.apply(b, WHOLE)
        rec = next(x for x in log if x['what'] == 'race_records')
        self.assertEqual(len(rec['skipped']), 6)
        line = next(x for x in A.read(out)['lines'] if x['key'] == 'shootingranges')
        self.assertEqual(sum(x['won'] for x in line['records']), 24)
        before = {p: pairs(b, p) for p in A.RANGE_CONTENT if p in A._pool_states(fl.Save(b).text(A.POOLS))}
        for p, old in before.items():
            self.assertEqual(pairs(out, p)[:len(old)], old)                 # nothing the game wrote moves or goes
        self.assertEqual(A.apply(out, WHOLE), (out, []))


if __name__ == '__main__':
    unittest.main()
