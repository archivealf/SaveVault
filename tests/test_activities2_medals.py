"""activities2: the medal scale is 0 none, 1 passed, 2 bronze, 3 silver, 4 gold (a genuinely completed save holds all 42
shooting-range courses at 4 with 42 bronze, silver and gold and 126 medals in all). Courses an older version left at 3
read as silver and are raised to gold without being counted twice."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import activities2 as A
import challenges
import featurelib as fl

ST = 'story000'
RACE_COUNTER = ('numgoldmedals', 'racechallenges', ST)


def save(course_medal, counters, race_medal=0, race_counter=0):
    rows = []
    for venue, rng, tier in A._courses():
        rows += [('u8', 'highestmedal', tier, rng, course_medal), ('bool', 'unlocked', tier, rng, course_medal > 0),
                 ('int32', 'timescompleted', tier, rng, 1 if course_medal else 0), ('int32', 'bestscore', tier, rng, 0)]
    rows += [('int32', k[0], k[1], k[2], v) for k, v in counters.items()]
    owners = sorted({rng for _, rng, _ in A._courses()}) + [v for v, _ in A.VENUES]
    for o in owners:
        rows += [('bool', 'unlocked', 0, o, False), ('int32', 'challengesunlocked', 0, o, 0),
                 ('int32', 'uniquechallengescompleted', 0, o, 0)]
    rows += [('int32', 'shootingrangecoursesunlocked', 0, v, 0) for v, _ in A.VENUES]
    rows += [('int32', b, 0, ST, 0) for b in ('shootingrangelocationsunlocked', 'shootingrangecoursesunlocked',
                                             'shootingrangechallengesunlocked')]
    rows += [('u8', 'highestmedal', c, ST, race_medal) for c, _ in A.RACE_CHALLENGES]
    rows += [('int32',) + RACE_COUNTER + (race_counter,)]
    gold = counters[('shootingrangegoldmedals', 0, ST)]
    rows += [('float', 'totalprogressmade', 'shootingrangegoldmedals', ST, fl.pct32(gold, 42)),
             ('float', 'totalprogressmade', 'racechallenges', ST, fl.pct32(race_counter, 10)),
             ('float', 'totalprogressmade', 0, ST, 0.0)]
    return synth.container([(fl.STATS, synth.stats_section(rows)), (challenges.SEC, synth.empty_challenges())])


ALL_GOLD = A._medal_counts({(rng, tier): 4 for _, rng, tier in A._courses()})
NONE = {k: 0 for k in ALL_GOLD}
FULL = {'lines': ['shootingranges', 'racechallenges'], 'level': 'full', 'unverified_ok': True}


def line(b, key):
    return next(x for x in A.read(b)['lines'] if x['key'] == key)


class MedalScale(unittest.TestCase):
    def test_scale(self):
        self.assertEqual((A.BRONZE, A.SILVER, A.GOLD), (2, 3, 4))
        self.assertEqual(A.MEDALS, ('none', 'passed', 'bronze', 'silver', 'gold'))
        self.assertEqual([A._medals_won(m) for m in range(5)], [0, 0, 1, 2, 3])

    def test_recount_of_a_completed_save(self):
        # the genuinely completed save: 42 each, 126 in all, Griffin 54 = 18 x 3, Rodgers 72 = 24 x 3
        for base in ('shootingrangebronzemedals', 'shootingrangesilvermedals', 'shootingrangegoldmedals'):
            self.assertEqual(ALL_GOLD[(base, 0, ST)], 42)
        self.assertEqual(ALL_GOLD[(A.TOTAL_MEDALS, 0, ST)], 126)
        self.assertEqual(ALL_GOLD[(A.TOTAL_MEDALS, 0, 'griffin')], 54)
        self.assertEqual(ALL_GOLD[(A.TOTAL_MEDALS, 0, 'rodgers')], 72)
        silver = A._medal_counts({(rng, tier): 3 for _, rng, tier in A._courses()})
        self.assertEqual((silver[('shootingrangegoldmedals', 0, ST)], silver[(A.TOTAL_MEDALS, 0, ST)]), (0, 84))

    def test_completed_save_reads_gold(self):
        b = save(4, ALL_GOLD)
        sr = line(b, 'shootingranges')
        self.assertEqual((sr['done'], sr['consistent'], sr['medals'], sr['belowGold']), (42, True, {'gold': 42}, 0))
        self.assertEqual(sr['confidence'], 'verified')
        self.assertEqual(line(b, 'racechallenges')['confidence'], 'inferred')


class OldWriterUpgrade(unittest.TestCase):
    """1.36 wrote highestmedal 3 and counted it gold: 42 'gold' courses, 13 'gold' race challenges."""

    def setUp(self):
        self.old = save(3, ALL_GOLD, race_medal=3, race_counter=13)

    def test_reads_silver(self):
        sr, rc = line(self.old, 'shootingranges'), line(self.old, 'racechallenges')
        self.assertEqual((sr['done'], sr['medals'], sr['consistent'], sr['belowGold']), (0, {'silver': 42}, False, 42))
        self.assertEqual((rc['done'], rc['medals'], rc['consistent'], rc['counter']), (0, {'silver': 13}, False, 13))

    def test_upgrade_counts_once(self):
        out, log = A.apply(self.old, FULL)
        st = synth.stats_of(out)
        self.assertEqual({st.value('highestmedal', t, r) for _, r, t in A._courses()}, {4})
        self.assertEqual({st.value('highestmedal', c) for c, _ in A.RACE_CHALLENGES}, {4})
        for k, v in ALL_GOLD.items():
            self.assertEqual(st.value(*k), v, k)                      # 42 gold, 126 in all: not 84 and 168
        self.assertEqual(st.value(*RACE_COUNTER), 13)                 # not 26
        self.assertTrue(line(out, 'shootingranges')['consistent'] and line(out, 'racechallenges')['consistent'])
        again, more = A.apply(out, FULL)
        self.assertEqual((again, more), (out, []))

    def test_upgrade_equals_fresh_edit(self):
        """Upgrading what 1.36 wrote gives the same rows as completing an untouched save."""
        fresh = synth.stats_of(A.apply(save(0, NONE), FULL)[0])
        up = synth.stats_of(A.apply(self.old, FULL)[0])
        for k in list(ALL_GOLD) + [RACE_COUNTER] + [('highestmedal', t, r) for _, r, t in A._courses()]:
            self.assertEqual(up.value(*k), fresh.value(*k), k)


class FreshFullEdit(unittest.TestCase):
    def test_full_writes_gold_and_only_values_move(self):
        b = save(0, NONE)
        out, log = A.apply(b, FULL)
        st = synth.stats_of(out)
        self.assertEqual(st.value('shootingrangegoldmedals'), 42)
        self.assertEqual(st.value(A.TOTAL_MEDALS), 126)
        self.assertEqual(st.value('challengesunlocked', 0, 'rodgers'), 24)
        self.assertEqual(st.value('shootingrangechallengesunlocked'), 42)
        self.assertEqual(st.value('totalprogressmade', 'shootingrangegoldmedals'), 100.0)
        # in place: the other section is byte for byte the same and the stats text only moved values
        s0, s1 = synth.sections(b), synth.sections(out)
        self.assertEqual(s0[challenges.SEC], s1[challenges.SEC])
        self.assertEqual(synth.stats_skeleton(s0[fl.STATS]), synth.stats_skeleton(s1[fl.STATS]))

    def test_counter_level_only_moves_the_counter(self):
        out, _ = A.apply(save(0, NONE), {'lines': ['shootingranges'], 'level': 'counter'})
        st = synth.stats_of(out)
        self.assertEqual(st.value('shootingrangegoldmedals'), 42)
        self.assertEqual({st.value('highestmedal', t, r) for _, r, t in A._courses()}, {0})


class CourseSubset(unittest.TestCase):
    """GitHub issue #37: 'courses' writes only those courses; every other course keeps its values byte for byte, and the
    medal and unlock counters are recounted from all 42, never lowered."""
    PER_COURSE = ('highestmedal', 'unlocked', 'timescompleted', 'bestscore')

    def course_rows(self, st, cid):
        rng, tier = cid.split('/')
        return [st.value(base, tier, rng) for base in self.PER_COURSE]

    def test_one_course(self):
        b = save(0, NONE)
        cid = 'rodgersalienrange/master'
        out, log = A.apply(b, {'lines': ['shootingranges'], 'level': 'full', 'courses': [cid]})
        st0, st = synth.stats_of(b), synth.stats_of(out)
        self.assertEqual(self.course_rows(st, cid), [4, True, 1, 0])
        for other in sorted(A.COURSE_IDS - {cid}):
            self.assertEqual(self.course_rows(st, other), self.course_rows(st0, other), other)
        rec = A._medal_counts({(r, t): (4 if A.course_id(r, t) == cid else 0) for _, r, t in A._courses()})
        for k, v in rec.items():
            self.assertEqual(st.value(*k), v, k)                     # 1 gold, 3 medals in all, on that range, tier and venue
        self.assertEqual(st.value('shootingrangegoldmedals'), 1)
        self.assertAlmostEqual(st.value('totalprogressmade', 'shootingrangegoldmedals'), fl.pct32(1, 42), places=5)
        self.assertEqual((st.value('challengesunlocked', 0, 'rodgersalienrange'), st.value('uniquechallengescompleted', 0, 'rodgersalienrange')), (1, 1))
        self.assertEqual((st.value('challengesunlocked', 0, 'rodgers'), st.value('challengesunlocked', 0, 'griffin')), (1, 0))
        self.assertEqual((st.value('unlocked', 0, 'rodgersalienrange'), st.value('unlocked', 0, 'rodgers'), st.value('unlocked', 0, 'griffin')), (True, True, False))
        self.assertEqual((st.value('shootingrangecoursesunlocked', 0, 'rodgers'), st.value('shootingrangecoursesunlocked'),
                          st.value('shootingrangelocationsunlocked'), st.value('shootingrangechallengesunlocked')), (1, 1, 1, 1))
        self.assertEqual([x['line'] for x in log if x.get('what') == 'line'], ['shootingranges'])
        again, more = A.apply(out, {'lines': ['shootingranges'], 'level': 'full', 'courses': [cid]})
        self.assertEqual((again, more), (out, []))

    def test_41_then_the_last(self):
        """41 of 42, then the last one: the same file as all 42 at once."""
        b = save(0, NONE)
        last = 'griffinvillarange/master'
        part, _ = A.apply(b, {'lines': ['shootingranges'], 'level': 'full', 'courses': sorted(A.COURSE_IDS - {last})})
        st = synth.stats_of(part)
        self.assertEqual((st.value('shootingrangegoldmedals'), st.value('highestmedal', 'master', 'griffinvillarange')), (41, 0))
        self.assertEqual(line(part, 'shootingranges')['consistent'], True)
        done, _ = A.apply(part, {'lines': ['shootingranges'], 'level': 'full', 'courses': [last]})
        whole, _ = A.apply(b, {'lines': ['shootingranges'], 'level': 'full'})
        self.assertEqual(synth.stats_of(done).groups, synth.stats_of(whole).groups)

    def test_counters_never_lowered(self):
        """A save whose counters are above the recount (a counter-only edit) keeps them."""
        b, _ = A.apply(save(0, NONE), {'lines': ['shootingranges'], 'level': 'counter'})
        out, _ = A.apply(b, {'lines': ['shootingranges'], 'level': 'full', 'courses': ['griffinhookrange/beginner']})
        self.assertEqual(synth.stats_of(out).value('shootingrangegoldmedals'), 42)

    def test_refused(self):
        b = save(0, NONE)
        for bad in ({'lines': ['shootingranges'], 'level': 'full', 'courses': ['griffinhookrange/master']},   # no such course
                    {'lines': ['shootingranges'], 'level': 'full', 'courses': 'griffinhookrange/beginner'},
                    {'lines': ['shootingranges'], 'level': 'counter', 'courses': ['griffinhookrange/beginner']},
                    {'lines': ['pool'], 'level': 'full', 'unverified_ok': True, 'courses': ['griffinhookrange/beginner']}):
            with self.assertRaises(fl.FeatureError):
                A.apply(b, bad)
        self.assertEqual(A.apply(b, {'lines': ['shootingranges'], 'level': 'full', 'courses': []}), (b, []))

    def test_read_names_the_courses(self):
        sr = line(save(0, NONE), 'shootingranges')
        self.assertEqual({x['id'] for x in sr['items']}, A.COURSE_IDS)
        self.assertTrue(all(x['rangeLabel'] for x in sr['items']))


if __name__ == '__main__':
    unittest.main()
