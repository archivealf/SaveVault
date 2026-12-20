"""savedit.stunt_edits (pull requests #98 and #101, Flailes): the 130th stunt jump 0x60b335d5 is listed, a whole stunt
kind marked done also sets each county's counter on Progress > Stunts to its total, the 'challenges' and 'basePar'
options write completionstate 3 and their counters as the game does, and no best-run value is ever made up."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import completiondata as cd
import featurelib as fl
import savedit

ST = 'story000'
COUNTIES = ('vicedale', 'mariana', 'leonard', 'lummox', 'kelly')
BEST_RUN = ('farthestdist', 'fastestspeed', 'maxairtime', 'mostheightgained', 'activity_distance_in')


def stats(jumps_done=0):
    """A stats section with every stunt's rows (the first jumps_done jumps done) and the stunt counters at 0."""
    rows = []
    for i, h in enumerate(cd.STUNT_JUMPS + cd.BASE_JUMPS + cd.BRIDGES_AND_KNIFE_FLIGHTS):
        done = i < jumps_done
        rows += [('bool', 'found', h, ST, done), ('int32', 'completionstate', h, ST, 1 if done else 0),
                 ('int32', 'numtimescompleted', h, ST, 1 if done else 0)]
        rows += [('float', f, h, ST, 0.0) for f in BEST_RUN]
        if h in cd.BASE_JUMPS:
            rows.append(('bool', 'partimecompleted', h, ST, False))
    for q in ('stuntjumps', 'basejumps', 'underthebridge', 'knifeflights', 'totalstunts'):
        rows += [('int32', 'uniquestuntscompleted', q, ST, 0), ('int32', 'numfound', q, ST, 0),
                 ('int32', 'stuntscompleted', q, ST, 0)]
    rows += [('int32', 'stuntjumpchallengescompleted', 'stuntjumps', ST, 0),
             ('int32', 'partimescompleted', 'basejumps', ST, 0), ('float', 'totalprogressmade', 'totalstunts', ST, 0.0)]
    for c in COUNTIES:
        rows += [('int32', 'uniquestuntscompleted', 'stuntjump%scountylocations' % c, ST, 0),
                 ('int32', 'stuntjumpchallengescompleted', 'stuntjump%scountylocations' % c, ST, 0),
                 ('int32', 'uniquestuntscompleted', 'underthebridge%scountylocations' % c, ST, 0)]
    return synth.stats_section(rows).decode()


def after(edits):
    """{(base, qualifier): new value} of a list of stunt edits, by name."""
    groups, tables = savedit.stat_rows(EMPTY)
    return {(tables['base'][e['base']], tables['qual'][e['qual']]): e['newValue'] for e in edits}


EMPTY = stats()


class StuntCounties(unittest.TestCase):
    def test_130_jumps(self):
        self.assertEqual(len(cd.STUNT_JUMPS), 130)
        self.assertEqual(len(set(cd.STUNT_JUMPS)), 130)
        self.assertIn(0x60b335d5, cd.STUNT_JUMPS)
        self.assertEqual(list(cd.STUNT_JUMPS), sorted(cd.STUNT_JUMPS))
        self.assertFalse(set(cd.STUNT_JUMPS) & (set(cd.BASE_JUMPS) | set(cd.BRIDGES_AND_KNIFE_FLIGHTS)))

    def test_counties_when_all_done(self):
        v = after(savedit.stunt_edits(EMPTY, ['jumps', 'bridges']))
        jumps = {c: v[(fl.h('uniquestuntscompleted'), fl.h('stuntjump%scountylocations' % c))] for c in COUNTIES}
        bridges = {c: v[(fl.h('uniquestuntscompleted'), fl.h('underthebridge%scountylocations' % c))] for c in COUNTIES}
        self.assertEqual(jumps, dict(zip(COUNTIES, (55, 17, 13, 16, 29))))
        self.assertEqual(bridges, dict(zip(COUNTIES, (67, 35, 32, 17, 51))))
        self.assertEqual(v[(fl.h('uniquestuntscompleted'), fl.h('stuntjumps'))], 130)
        # no challenge rows and no state 3 without the option
        self.assertFalse(any(k[0] == fl.h('stuntjumpchallengescompleted') for k in v))
        self.assertFalse(any(k[0] == fl.h('completionstate') and x != 1 for k, x in v.items()))

    def test_no_best_run_is_written(self):
        v = after(savedit.stunt_edits(EMPTY, ['jumps', 'base', 'bridges'], {'challenges': True, 'basePar': True}))
        self.assertFalse(any(k[0] in {fl.h(f) for f in BEST_RUN} for k in v))

    def test_challenges_and_par(self):
        v = after(savedit.stunt_edits(EMPTY, ['jumps', 'base'], {'challenges': True, 'basePar': True}))
        states = {k[1]: x for k, x in v.items() if k[0] == fl.h('completionstate')}
        self.assertEqual(set(states.values()), {3})
        self.assertEqual(len(states), 130 + 25)
        self.assertEqual(v[(fl.h('stuntjumpchallengescompleted'), fl.h('stuntjumps'))], 130)
        self.assertEqual({c: v[(fl.h('stuntjumpchallengescompleted'), fl.h('stuntjump%scountylocations' % c))]
                          for c in COUNTIES}, dict(zip(COUNTIES, (55, 17, 13, 16, 29))))
        self.assertEqual(v[(fl.h('partimescompleted'), fl.h('basejumps'))], 25)

    def test_already_complete_gives_nothing_more(self):
        first = savedit.stunt_edits(EMPTY, ['jumps'])
        txt, _ = savedit._apply_stats(EMPTY.encode(), first)
        self.assertEqual(savedit.stunt_edits(txt.decode(), ['jumps']), [])

    def test_bad_options(self):
        for o in ({'derivedValues': True}, {'challenge': True}, {'challenges': 1}, ['challenges']):
            with self.assertRaises(savedit.SaveError):
                savedit.stunt_edits(EMPTY, ['jumps'], o)

    def test_done_extra(self):
        g = {x['id']: x for x in savedit.stunts(EMPTY)['groups']}
        self.assertEqual((g['jumps']['count'], g['jumps']['doneExtra']), (130, 0))


if __name__ == '__main__':
    unittest.main()
