# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0: each shooting-range course's medal, one by one (Discord FR 1581187025015414844, johnnycagejc3: "set the
shooting range gold medal progress to a specific number, or tick individual shooting range courses"), and the range
reward the editor's gold doesn't bring (thread 1581154859669786636, xorj2: the Hillinger M306 TMR).

activities2.apply's choice['medals'] {course: 'none' | 'bronze' | 'silver' | 'gold'} (COURSE MEDALS in activities2.py):
gold is the line's tested write; bronze, silver, none and a lowered medal need 'experimental'. The medal counters are
recounted from every course: raised and never lowered by gold, lowered by what a lowered medal takes away, never below
the recount. The course records in ContentPools only when every course reads gold after the pick. The TMR's award
(7ca7119e) is not written: the game gives it at a range challenge's end once every course is gold (GitHub #378,
rangerewards.py THE HILLINGER M306 TMR). Synthetic saves; the game-written 100% save when it is on this computer."""
import json
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import activities2 as A
import featurelib as fl
import rangerewards as RR
from test_activities2_medals import ALL_GOLD, NONE, save
from test_activities2_range_records import P1, pairs, save as pools_save

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
ST = 'story000'
LINE = {'lines': ['shootingranges'], 'level': 'full'}
# not a course of the first three ranges: their owners are 0, 1 and 2 in the synthetic stats, which savedit keeps
# as a game-wide total and its two characters (a real save's story000, Lucia and Jason)
VILLA = 'griffinvillarange/advanced'
ALIEN = 'rodgersalienrange/master'
GOLD_ROW = ('shootingrangegoldmedals', 0, ST)
VIC = '/home/helm/projects/gta-6-save/research_scratch/megasave/vic100/dec/sdimg_SAVEDATASARC0000/sdimg_SAVEDATASARC0000/SARC0000'


def pick(medals, experimental=True, **kw):
    return dict(LINE, medals=medals, **({'experimental': True} if experimental else {}), **kw)


def stats(b):
    return fl.Stats(fl.Save(b).text(fl.STATS))


def medal(b, cid):
    rng, tier = cid.split('/')
    return stats(b).value('highestmedal', tier, rng)


def recount(b):
    st = stats(b)
    return A._medal_counts({(r, t): st.value('highestmedal', t, r) or 0 for _, r, t in A._courses()})


class Pick(unittest.TestCase):
    def test_bronze_and_silver(self):
        b = save(0, NONE)
        out, log = A.apply(b, pick({VILLA: 'bronze', ALIEN: 'silver'}))
        self.assertEqual((medal(out, VILLA), medal(out, ALIEN)), (A.BRONZE, A.SILVER))
        st = stats(out)
        for cid in (VILLA, ALIEN):                   # a medal is won by completing the course
            rng, tier = cid.split('/')
            self.assertEqual((st.value('unlocked', tier, rng), st.value('timescompleted', tier, rng)), (True, 1))
        rec = recount(out)
        for k, v in rec.items():
            self.assertEqual(st.value(*k), v, k)
        self.assertEqual((st.value(*GOLD_ROW), st.value('shootingrangebronzemedals'), st.value('shootingrangetotalmedals')), (0, 2, 3))
        line = next(x for x in log if x.get('line') == 'shootingranges')
        self.assertEqual(line['confidence'], 'experimental')
        self.assertEqual(line['medals'], {VILLA: ['none', 'bronze'], ALIEN: ['none', 'silver']})
        # the courses not picked keep their values
        self.assertEqual({medal(out, A.course_id(r, t)) for _, r, t in A._courses()} - {A.BRONZE, A.SILVER}, {0})

    def test_gold_only_needs_no_experiment_and_is_the_tested_write(self):
        b = save(0, NONE)
        out, log = A.apply(b, pick({VILLA: 'gold'}, experimental=False))
        self.assertEqual(medal(out, VILLA), A.GOLD)
        self.assertEqual(stats(out).value(*GOLD_ROW), 1)
        self.assertEqual(next(x for x in log if x.get('line') == 'shootingranges')['confidence'], 'verified')
        # the same as the 'courses' pick of that course
        self.assertEqual(out, A.apply(b, dict(LINE, courses=[VILLA]))[0])

    def test_anything_but_gold_is_experimental(self):
        b = save(4, ALL_GOLD)
        for v in ('none', 'bronze', 'silver'):
            with self.assertRaises(fl.FeatureError) as e:
                A.apply(b, pick({VILLA: v}, experimental=False))
            self.assertEqual(str(e.exception), 'range_medals_experimental')
        with self.assertRaises(fl.FeatureError):
            A.apply(b, pick({VILLA: 'silver'}, experimental=False, unverified_ok=True))    # not the same switch

    def test_lowering_a_gold_course(self):
        b = save(4, ALL_GOLD)
        out, log = A.apply(b, pick({VILLA: 'silver'}))
        st = stats(out)
        self.assertEqual(medal(out, VILLA), A.SILVER)
        # a game-written save holds the recount, so it ends on the recount: 41 gold, 42 silver, 125 medals
        for k, v in recount(out).items():
            self.assertEqual(st.value(*k), v, k)
        self.assertEqual((st.value(*GOLD_ROW), st.value('shootingrangesilvermedals'), st.value('shootingrangetotalmedals')), (41, 42, 125))
        self.assertAlmostEqual(st.value('totalprogressmade', 'shootingrangegoldmedals'), fl.pct32(41, 42), places=4)
        line = next(x for x in log if x.get('line') == 'shootingranges')
        self.assertEqual((line['added'], line['counter'], line['medals']), (-1, 41, {VILLA: ['gold', 'silver']}))
        self.assertEqual(next(x for x in A.read(out)['lines'] if x['key'] == 'shootingranges')['done'], 41)

    def test_lowering_keeps_the_unlocks(self):
        b, _ = A.apply(save(0, NONE), LINE)                # every course gold, every unlock counter full
        out, _ = A.apply(b, pick({VILLA: 'none', ALIEN: 'bronze'}))
        before, after = stats(b), stats(out)
        for base, owner in (('shootingrangecoursesunlocked', ST), ('shootingrangechallengesunlocked', ST),
                            ('uniquechallengescompleted', 'griffin'), ('challengesunlocked', 'griffinvillarange')):
            self.assertEqual(after.value(base, 0, owner), before.value(base, 0, owner), (base, owner))
        self.assertEqual((after.value('unlocked', 'advanced', 'griffinvillarange'), after.value('timescompleted', 'advanced', 'griffinvillarange')), (True, 1))

    def test_none_is_passed_on_a_completed_course(self):
        b = save(4, ALL_GOLD)
        out, _ = A.apply(b, pick({VILLA: 'none'}))
        self.assertEqual(medal(out, VILLA), A.PASSED)           # completed once, no medal: the game's 1
        st = stats(out)
        self.assertEqual((st.value(*GOLD_ROW), st.value('shootingrangebronzemedals'), st.value('shootingrangetotalmedals')), (41, 41, 123))
        # a course never completed stays at 0, and nothing changes
        b0 = save(0, NONE)
        self.assertEqual(A.apply(b0, pick({VILLA: 'none'})), (b0, []))

    def test_an_older_surplus_is_kept(self):
        """1.36 wrote 3 and counted it gold: 42 'gold' over 42 silver rows. Lowering one to bronze takes one silver off
        and leaves the 42 gold the counter held (its recount went 0 -> 0)."""
        b = save(3, ALL_GOLD)
        out, _ = A.apply(b, pick({VILLA: 'bronze'}))
        st = stats(out)
        self.assertEqual((st.value(*GOLD_ROW), st.value('shootingrangesilvermedals'), st.value('shootingrangebronzemedals')), (42, 41, 42))
        self.assertEqual(st.value('shootingrangetotalmedals'), 126 - 1)

    def test_written_twice_nothing_changes(self):
        b = save(0, NONE)
        out, _ = A.apply(b, pick({VILLA: 'silver', ALIEN: 'gold'}))
        self.assertEqual(A.apply(out, pick({VILLA: 'silver', ALIEN: 'gold'})), (out, []))
        low, _ = A.apply(save(4, ALL_GOLD), pick({VILLA: 'bronze'}))
        self.assertEqual(A.apply(low, pick({VILLA: 'bronze'})), (low, []))

    def test_refused(self):
        b = save(0, NONE)
        for bad in (pick({}), pick({'griffinhookrange/master': 'gold'}), pick({VILLA: 'platinum'}), pick({VILLA: 4}),
                    pick([VILLA]), pick({VILLA: 'gold'}, courses=[VILLA]),
                    {'lines': ['pool'], 'level': 'full', 'medals': {VILLA: 'gold'}},
                    {'lines': ['shootingranges'], 'level': 'counter', 'medals': {VILLA: 'gold'}}):
            with self.assertRaises(fl.FeatureError, msg=bad) as e:
                A.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)


class Records(unittest.TestCase):
    """The courses' own medals in ContentPools go with gold on every course; a medal pick that leaves one below gold, or
    lowers one, writes the stats only and keeps the pairs the game wrote."""

    def test_gold_on_every_course_writes_them(self):
        b = pools_save()
        out, log = A.apply(b, pick({A.course_id(r, t): 'gold' for _, r, t in A._courses()}, experimental=False))
        self.assertEqual(out, A.apply(b, LINE)[0])
        self.assertTrue(pairs(out, P1))

    def test_a_partial_or_lowering_pick_leaves_them(self):
        b = pools_save()
        out, _ = A.apply(b, pick({VILLA: 'silver'}))
        self.assertEqual(fl.Save(out).text(A.POOLS), fl.Save(b).text(A.POOLS))
        gold, _ = A.apply(b, LINE)
        low, _ = A.apply(gold, pick({VILLA: 'bronze'}))
        self.assertEqual(fl.Save(low).text(A.POOLS), fl.Save(gold).text(A.POOLS))


class TheTMR(unittest.TestCase):
    """xorj2's TMR: its award is in the catalogue, and the game gives it itself when a range challenge ends once every
    course is gold (GitHub #378, howard929), so it is never written."""

    def test_not_written(self):
        self.assertNotIn(0x7ca7119e, RR.AWARDS)
        self.assertNotIn('0x7ca7119e', (ROOT / 'engine' / 'activities2.py').read_text('utf-8'))
        self.assertIn('THE HILLINGER M306 TMR', RR.__doc__)
        self.assertIn('Settled on an Xbox (GitHub #378, howard929', RR.__doc__)
        self.assertIn('COURSE MEDALS', A.__doc__)

    def test_all_gold_gives_no_tmr(self):
        b = save(0, NONE)
        out, log = A.apply(b, LINE)
        self.assertNotIn(b'7ca7119e', json.dumps(log).encode())


@unittest.skipUnless(os.path.isfile(VIC), "the development machine's saves are not here")
class RealSave(unittest.TestCase):
    def test_lowering_one_course_of_the_100_save(self):
        with open(VIC, 'rb') as f:
            b = f.read()
        out, _ = A.apply(b, pick({ALIEN: 'silver'}))
        st = stats(out)
        self.assertEqual((medal(out, ALIEN), st.value(*GOLD_ROW)), (A.SILVER, 41))
        for k, v in recount(out).items():                 # the game's counters were the recount: they stay it
            self.assertEqual(st.value(*k), v, k)
        self.assertEqual(fl.Save(out).text(A.POOLS), fl.Save(b).text(A.POOLS))
        self.assertEqual(RR.read(out)['gold'], 41)


class Page(unittest.TestCase):
    EN = ['1 course will change.', '{0} courses will change.',
          'Pick each course’s medal. A medal gets the course its unlock and one completion; the courses you leave keep what you played, and the medal counters are counted again from every course.',
          'Bronze, silver, None and a lower medal than a course has are experimental.',
          'A lower medal lowers the medal counters too, but the map can still show the medal the game recorded.',
          'Turn on Experimental at the top of this tab to pick them.',
          'Once every course is gold, start a challenge at each range in the game and quit it or fail it. Don’t finish it: a finished run below gold sets the medal back down. Each range’s rewards, the Hillinger M306 TMR among them, unlock after that, one range at a time.',
          'Pick the whole shooting ranges line, not single courses: until every course reads gold, single courses change only the medals the progress menu reads, not the map’s.',
          'After this edit: {0} of {1}.', 'Courses at gold', 'Set', 'Set all to gold',
          'Bronze, silver, None and a lower shooting-range medal are experimental: turn on Experimental at the top of the Completion tab first.']

    def test_the_controls(self):
        start = JS.index('  function rangeCourses(s, l) {')
        fn = JS[start:JS.index('\n  }\n', start)]
        self.assertIn('data-sr-medal=', fn)
        self.assertIn("SR_PICK = ['none', 'bronze', 'silver', 'gold']", JS)
        self.assertIn('data-act="sr-count"', fn)
        self.assertIn('data-act="sr-all"', fn)
        self.assertIn("riskTag('experimental')", fn)           # Experimental, not tested on a PS5 yet
        self.assertIn('Courses with gold: ${gold} of ${total}.', fn)
        self.assertIn('After this edit: ${after} of ${total}.', fn)
        self.assertIn('Once every course is gold, start a challenge at each range in the game and quit it or fail it. Don’t finish it: a finished run below gold sets the medal back down. Each range’s rewards, the Hillinger M306 TMR among them, unlock after that, one range at a time.', fn)
        self.assertIn('Pick the whole shooting ranges line, not single courses: until every course reads gold, single courses change only the medals the progress menu reads, not the map’s.', fn)
        self.assertNotIn('the last course in game', JS)    # GitHub #378: a challenge end gives it, not the last win
        # not gold, and not the medal a course has: only with Experimental on
        self.assertIn("k !== now && k !== 'gold' && !exp ? 'disabled' : ''", fn)
        self.assertIn("{medals: t, experimental: true}", JS)
        self.assertIn('save_range_medals_experimental:', JS)
        self.assertNotIn('data-sr="', JS)                        # the ticks are gone

    def test_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for k in self.EN:
                self.assertTrue(d.get(k), (f.name, k[:40]))
                self.assertNotIn('—', d[k], (f.name, k[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), (f.name, k[:40]))
        self.assertEqual(len(list((ROOT / 'ui' / 'i18n').glob('*.json'))), 15)

    def test_strings_on_the_page(self):
        for k in self.EN[2:8] + self.EN[9:]:
            self.assertIn(k, JS, k[:40])
        self.assertNotIn('—', '\n'.join(self.EN))


if __name__ == '__main__':
    unittest.main()
