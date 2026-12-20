"""levels: Jason's strength stops at 3 (level 4 on the page). A 4 written into the save was reported stuck in the game
(Discord, Jonaaa20), and no game-written save shows the rest of what the game keeps with it. repair() takes a save
already holding it back to the consistent level 3 state, and changes nothing the second time."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import featurelib as fl
import levels as L


def save(jason=(0, 0, 0), lucia=(0, 0, 0), downs=2):
    """jason / lucia: (physique strength level, stats currentlevel, progress). The other fields as a game record has
    them, so a test sees that they stay."""
    recs = {}
    for who, (lvl, _, prog) in (('lucia', lucia), ('jason', jason)):
        recs[L.RECORD[who]] = {'$0xcd1245e5': 120274932, L.PROGRESS: prog, '$0x1f03ac22': 0, '$0xd8540c1f': -22.0,
                               L.LEVEL['muscle']: lvl, L.POINTS['muscle']: 0, '$0x9e5680ec': 0,
                               L.LEVEL['cardio']: 1, L.POINTS['cardio']: 38, '$0x62d12a89': 2,
                               L.LEVEL['focus']: 2, L.POINTS['focus']: 8, '$0x119dc4e7': 1568049065}
    phys = json.dumps({'$0x24d043f2': {fl.key(L.SEC): {'$0x45a134ec': recs}}}, separators=(',', ':')).encode()
    rows = []
    for who, (_, stat, _) in (('lucia', lucia), ('jason', jason)):
        o = L.OWNER[who]
        for a, v in (('muscle', stat), ('cardio', 1), ('focus', 2)):
            rows += [('int32', 'currentlevel', a, o, v), ('int32', 'numlevelups', a, o, v if a != 'muscle' else 0),
                     ('int32', 'numleveldowns', a, o, downs if a == 'muscle' else 0)]
    return synth.container([(L.SEC, phys), (fl.STATS, synth.stats_section(rows))])


def strength(b, who='jason'):
    x = next(c for c in L.read(b)['characters'] if c['key'] == who)['levels']['muscle']
    return x['value'], x['stat'], x['progress']


class JasonCap(unittest.TestCase):
    def test_tops(self):
        r = L.read(save())
        by = {c['key']: c['levels'] for c in r['characters']}
        self.assertEqual((by['lucia']['muscle']['max'], by['jason']['muscle']['max']), (4, 3))
        self.assertEqual(by['jason']['cardio']['max'], 3)
        self.assertEqual(r['max'], L.LEVEL_MAX)                   # the game's own tops stay as they are
        self.assertIsNone(r['repair'])

    def test_jason_4_is_refused_lucia_4_is_not(self):
        b = save()
        with self.assertRaises(fl.FeatureError) as e:
            L.apply(b, {'jason': {'muscle': 4}})
        self.assertEqual(str(e.exception), 'out_of_range')
        out, _ = L.apply(b, {'lucia': {'muscle': 4}, 'jason': {'muscle': 3}})
        self.assertEqual(strength(out, 'lucia'), (4, 4, 16))       # as the story writes Lucia's 4
        self.assertEqual(strength(out, 'jason'), (3, 3, 12))


class Repair(unittest.TestCase):
    def check_repaired(self, b):
        self.assertEqual(L.read(b)['repair'], {'jason': {'muscle': 3}})
        jm = next(c for c in L.read(b)['characters'] if c['key'] == 'jason')['levels']['muscle']
        self.assertTrue(jm['stuck'])
        out, log = L.repair(b)
        self.assertEqual(strength(out), (3, 3, 12))
        self.assertEqual(log, [{'what': 'world', 'label': 'Strength level (Jason)', 'from': strength(b)[0] + 1,
                                'to': 4}])
        r = L.read(out)
        self.assertIsNone(r['repair'])
        self.assertFalse(any(x['stuck'] for c in r['characters'] for x in c['levels'].values()))
        self.assertEqual(L.repair(out), (out, []))                 # idempotent
        return out

    def test_save_garage_strength_4(self):
        """What 1.37 to 1.48 wrote for Jason's level 5: 4 in both copies, progress 16."""
        b = save(jason=(4, 4, 16))
        out = self.check_repaired(b)
        # only the strength level and progress move in the record; the counters and every other field stay
        before = json.loads(synth.sections(b)[L.SEC])['$0x24d043f2'][fl.key(L.SEC)]['$0x45a134ec']
        after = json.loads(synth.sections(out)[L.SEC])['$0x24d043f2'][fl.key(L.SEC)]['$0x45a134ec']
        self.assertEqual(after[L.RECORD['lucia']], before[L.RECORD['lucia']])
        changed = {k for k in before[L.RECORD['jason']] if before[L.RECORD['jason']][k] != after[L.RECORD['jason']][k]}
        self.assertEqual(changed, {L.LEVEL['muscle'], L.PROGRESS})
        st0, st1 = fl.Stats(synth.sections(b)[fl.STATS]), fl.Stats(synth.sections(out)[fl.STATS])
        for base in ('numlevelups', 'numleveldowns'):
            self.assertEqual(st1.value(base, 'muscle', 'charjason'), st0.value(base, 'muscle', 'charjason'))

    def test_other_editors_strength_4(self):
        """The mega save and a Discord save: 4 with progress 12."""
        self.check_repaired(save(jason=(4, 4, 12)))

    def test_one_copy_stuck(self):
        """The level copy already 3 but the stats copy, or the progress, still past it."""
        self.check_repaired(save(jason=(3, 4, 12)))
        self.check_repaired(save(jason=(3, 3, 16)))

    def test_nothing_to_repair(self):
        for b in (save(), save(jason=(3, 3, 12), lucia=(4, 4, 16)), save(jason=(1, 3, 4))):
            self.assertEqual(L.repair(b), (b, []))

if __name__ == '__main__':
    unittest.main()
