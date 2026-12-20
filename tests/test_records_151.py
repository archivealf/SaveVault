"""1.51.0: the race and drone records a game-written save holds, and Apply again on saves an older version completed.

Races (f.e.l.i.x): a save whose races line 1.49.0 or 1.50.0 completed holds the eleven ContentIds known then. A
player's game-written save (saves/SARC0001, 23 races won, all 42 drone routes flown, 5 Dec 2026) gives fourteen more:
two Mud Club ones, the Animal Crackers pool's eight and the Gellhorn Raceway pool's four. Apply again is offered on such
a save and writes them.

Drones (hotcrispy, PS5): 1.49.0 and 1.50.0 wrote completionstate 1 and no records; the trophy came, but the Top Fun Drones
venue list kept every route as not done. In the game-written save every flown route holds completionstate 3, and the
droneracing pool holds finished and passed_bronze for each of 42 ContentIds. 'full' now writes both (not tested on a
PS5 yet), and Apply again brings a save an older version completed up to date."""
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
import test_activities2_race_records as R

FULL = {'lines': ['races'], 'level': 'full'}
DRONES = {'lines': ['drones'], 'level': 'full'}
GAME = '/home/helm/projects/gta-6-save/saves/SARC0001'
EOR = R.EOR


def older_full(b, line):
    """b as 1.50.0 left it after 'full' on line: the stats rows written (drone routes at completionstate 1), the records
    of the eleven race ContentIds known then, no drone records."""
    saved = (A.RACE_CONTENT, A.RACE_POOL, A.DRONE_DONE)
    A.RACE_CONTENT = ((A.VC_POOL_ID, 'streetracingvicecity', '', A.VC_CONTENT + A.VC_SEEN),
                      (A.OFFROAD_POOL_ID, 'offroadracing', '', A.MUD_CONTENT[:1]))
    A.RACE_POOL = {x[0]: x for x in A.RACE_CONTENT}
    A.DRONE_DONE = 1
    real_records = A.DRONE_RECORDS
    A.DRONE_RECORDS = (A.DRONE_POOL_ID, 'droneracing', '', ())
    try:
        return A.apply(b, {'lines': [line], 'level': 'full'})[0]
    finally:
        A.RACE_CONTENT, A.RACE_POOL, A.DRONE_DONE = saved
        A.DRONE_RECORDS = real_records


class Races(unittest.TestCase):
    def test_a_save_an_older_version_completed_is_offered_the_new_records(self):
        b = older_full(R.save(mud=[]), 'races')
        self.assertEqual(R.pool_pairs(b)['0xbaa70621'], [])
        found = reapply.check(b)
        self.assertIn('races', found)
        out, log = A.apply(b, found['races']['choice'])
        rec = next(x for x in log if x['what'] == 'race_records')
        self.assertEqual(rec['added'], {'offroadracing': 8, '0xbaa70621': 32})
        p = R.pool_pairs(out)
        self.assertEqual(p['0x9ec1083f'][-8:], R.won(A.MUD_CONTENT[1:]))
        self.assertEqual(p['0xbaa70621'], R.won(A.LC_CONTENT))
        self.assertEqual(synth.sections(out)[fl.STATS], synth.sections(b)[fl.STATS])     # the rows were there already
        self.assertNotIn('races', reapply.check(out))                                    # and then it is up to date

    def test_the_gellhorn_pool_is_written_once_the_game_has_made_it(self):
        b = R.save()
        states = json.loads(synth.sections(b)[A.POOLS])
        states[fl.CODE][fl.key(A.POOLS)]['$0x86ed7191'].append({'$key': '0xbfaffcf7', '$0x9147ec30': [{'$data': '0xdc98b349'}],
                                                                 R.PAIRS_KEY: []})
        secs = synth.sections(b)
        secs[A.POOLS] = json.dumps(states, separators=(',', ':')).encode()
        b = synth.container(list(secs.items()))
        out, log = A.apply(b, FULL)
        self.assertEqual(R.pool_pairs(out)['0xbfaffcf7'], R.won(A.GELLHORN_CONTENT))
        self.assertEqual(next(x for x in log if x['what'] == 'race_records')['skipped'], [])


class Drones(unittest.TestCase):
    def test_full_writes_state_3_and_every_routes_record(self):
        out, log = A.apply(R.save(), DRONES)
        st = synth.stats_of(out)
        self.assertEqual({st.value('completionstate', r, v) for v in A.DRONE_VENUES for r in A.DRONE_ROUTES}, {3})
        self.assertEqual(R.pool_pairs(out)['0x49400941'], [(c, u) for c in A.DRONE_CONTENT for u in A.DRONE_PLACES])
        rec = next(x for x in log if x['what'] == 'race_records')
        self.assertEqual((rec['added'], rec['drones']), ({'droneracing': 84}, 'tested by sauronshotdogs'))
        line = next(x for x in A.read(out)['lines'] if x['key'] == 'drones')
        self.assertEqual([(r['pool'], r['present'], r['known'], r['won']) for r in line['records']], [('droneracing', True, 42, 42)])
        self.assertEqual(A.apply(out, DRONES), (out, []))

    def test_a_save_an_older_version_completed_is_offered_apply_again(self):
        b = older_full(R.save(), 'drones')
        st = synth.stats_of(b)
        self.assertEqual({st.value('completionstate', r, v) for v in A.DRONE_VENUES for r in A.DRONE_ROUTES}, {1})
        self.assertEqual(R.pool_pairs(b)['0x49400941'], [])
        found = reapply.check(b)
        self.assertIn('drones', found)
        out, log = A.apply(b, found['drones']['choice'])
        st = synth.stats_of(out)
        self.assertEqual({st.value('completionstate', r, v) for v in A.DRONE_VENUES for r in A.DRONE_ROUTES}, {3})
        self.assertEqual(len(R.pool_pairs(out)['0x49400941']), 84)
        self.assertEqual((st.value('droneracesroutescompleted'), st.value('routescompleted', 0, 'watsonbay')), (42, 3))
        self.assertNotIn('drones', reapply.check(out))

    def test_races_alone_leave_the_drone_pool(self):
        out, _ = A.apply(R.save(), FULL)
        self.assertEqual(R.pool_pairs(out)['0x49400941'], [])


@unittest.skipUnless(os.path.isfile(GAME), 'the game-written save is not on this computer')
class GameWritten(unittest.TestCase):
    def test_the_known_ids_are_the_games(self):
        """Every ContentId Save Garage writes is in the game-written save, in the pool it writes it to, done as written."""
        p = R.pool_pairs(open(GAME, 'rb').read())
        for pool, _, _, contents in A.RACE_CONTENT + (A.DRONE_RECORDS,):
            held = {c for c, _ in p['0x%08x' % pool]}
            self.assertTrue(set(contents) <= held, hex(pool))
        drone = set(p['0x49400941'])
        self.assertEqual(drone, {(c, u) for c in A.DRONE_CONTENT for u in A.DRONE_PLACES})
        st = synth.stats_of(open(GAME, 'rb').read())
        self.assertEqual({st.value('completionstate', r, v) for v in A.DRONE_VENUES for r in A.DRONE_ROUTES}, {A.DRONE_DONE})

    def test_full_on_drones_changes_no_route_there(self):
        b = open(GAME, 'rb').read()
        out, log = A.apply(b, DRONES)
        self.assertEqual(R.pool_pairs(out)['0x49400941'], R.pool_pairs(b)['0x49400941'])
        self.assertNotIn('race_records', [x['what'] for x in log])


@unittest.skipUnless(os.path.isfile(EOR), 'the owner\'s End of the Road save is not on this computer')
class EndOfTheRoad(unittest.TestCase):
    def test_drones_done_by_1_49_are_offered_again(self):
        b = open(EOR, 'rb').read()
        found = reapply.check(b)
        self.assertIn('drones', found)
        out, _ = A.apply(b, found['drones']['choice'])
        self.assertEqual(len(R.pool_pairs(out)['0x49400941']), 84)
        self.assertNotIn('drones', reapply.check(out))


if __name__ == '__main__':
    unittest.main()
