"""The races and drones lines at 'full' (1.49.0; tested on a PS5 on 4 Dec 2026, both trophies came): the game's own
per-race records and per-route rows.

Races: 'full' wins every known ContentId of the race pools (THE GAME'S RACE RECORDS in activities2.py): the ten Hit 'n'
Run VC ones and the one Mud Club one, each with finished, first, second and third, appended at the end of its pool's
list; a pool the game hasn't created is skipped; nothing else in ContentPools moves; written twice, nothing changes;
checked after writing. Drones: every route completionstate 1 with an attempt, every venue found, the counters raised to
the recount (a counter an earlier 'counter' pick filled is not added to). Synthetic saves; the 100% save (VIC) and the
owner's End of the Road when they are on this computer."""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import activities2 as A
import challenges
import featurelib as fl
import reapply
import savedit

ST = 'story000'
PAIRS_KEY, INTS_KEY = '$0xee18971a', '$0x0924889d'
FULL = {'lines': ['races'], 'level': 'full', 'unverified_ok': True}
DRONES = {'lines': ['drones'], 'level': 'full', 'unverified_ok': True}
MUD = 2039622518256011525
FOREIGN = (1234567890123456789, A.FIRST)
RANGE_POOL = {'$key': '0x04568609', '$0x9147ec30': [], PAIRS_KEY: [{'$0x7ba4461c': 17755525892020059654,
                                                                     '$0x98bab591': {'$data': '0x8e75a817'}}]}
UI = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
P = '/home/helm/projects/gta-6-save/research_scratch/'
VIC = P + 'megasave/vic100/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/memory.dat'
EOR = P + 'timestamps/data/20261130-125040/dec/sdimg_sce_sdmemory/memory.dat'


def stats(counter=0, drones=0, route=None):
    """Race and drone rows, nothing won or flown; route: (venue, route, besttime, attempts) flown for real, as VIC's."""
    rows = [('u32', b, r, ST, 0) for r in A.RACES for b in ('raceswon', 'racesplayed')]
    for g, _, _, _ in A.RACE_GROUPS:
        rows += [('u32', b, g, ST, 0) for b in ('uniqueraceswon', 'uniqueracesplayed', 'raceswon', 'racesplayed',
                                                'racescompleted', 'firstplacereached')]
    rows += [('u32', 'uniqueraceswon', 0, ST, counter), ('int32', 'droneracesroutescompleted', 0, ST, drones),
             ('u8', 'droneracesfound', 0, ST, 0), ('float', 'totalprogressmade', 0, ST, 0.0),
             ('float', 'totalprogressmade', 'uniqueraceswon', ST, fl.pct32(counter, 30)),
             ('float', 'totalprogressmade', 'droneracesroutescompleted', ST, fl.pct32(drones, 42))]
    for v in A.DRONE_VENUES:
        mine = route and route[0] == v
        rows += [('bool', 'found', 0, v, bool(mine)), ('u8', 'routescompleted', 0, v, 1 if mine else 0),
                 ('int64', 'besttime', 0, v, route[2] if mine else 0)]
        for r in A.DRONE_ROUTES:
            flown = mine and route[1] == r
            rows += [('u8', 'completionstate', r, v, 1 if flown else 0), ('int64', 'besttime', r, v, route[2] if flown else 0),
                     ('u32', 'attempts', r, v, route[3] if flown else 0)]
    return synth.stats_section(rows)


def pools(vc=(), mud=None, foreign=True):
    """ContentPools: hamletracing (empty), a shooting range, Animal Crackers (empty), the VC pool with the pairs vc, the Mud Club pool with the
    pairs mud (None: the game hasn't created it), the drone pool (empty)."""
    def pool(key, pairs):
        return {'$key': key, '$0x9147ec30': [{'$data': '0x03c08e80'}],
                PAIRS_KEY: [{'$0x7ba4461c': c, '$0x98bab591': {'$data': '0x%08x' % u}} for c, u in pairs]}
    states = [{'$key': '0x1db1d389', '$0x9147ec30': [], PAIRS_KEY: []}, RANGE_POOL,
              {'$key': '0xbaa70621', '$0x9147ec30': [], PAIRS_KEY: []},             # Animal Crackers, empty as in most saves
              pool('0x84f50707', list(vc) + ([FOREIGN] if foreign else []))]
    if mud is not None:
        states.append(pool('0x9ec1083f', mud))
    states.append({'$key': '0x49400941', '$0x9147ec30': [], PAIRS_KEY: []})
    return synth.code_section(A.POOLS, {'$0x86ed7191': states})


def persistent(ints=()):
    rows = [{'$0x6098a50e': {'$data': '0x%08x' % k}, '$0xf4e53011': v} for k, v in ints]
    return json.dumps({'$0x24d043f2': {'$0xc5c89169': {'$0x45a134ec': {INTS_KEY: rows}}}}, separators=(',', ':')).encode()


def save(counter=0, drones=0, route=None, vc=(), mud=(), leave_out=()):
    secs = [(fl.STATS, stats(counter, drones, route)), (challenges.SEC, synth.empty_challenges()),
            (A.POOLS, pools(vc, mud)), (A.SCRIPT_PERSISTENT, persistent())]
    return synth.container([x for x in secs if x[0] not in leave_out])


def pool_pairs(b):
    """{pool key: [(ContentId, unlock)]} in file order."""
    states = json.loads(synth.sections(b)[A.POOLS])[fl.CODE][fl.key(A.POOLS)]['$0x86ed7191']
    return {x['$key']: [(p['$0x7ba4461c'], int(p['$0x98bab591']['$data'], 16)) for p in x[PAIRS_KEY]] for x in states}


def won(contents):
    return [(c, u) for c in contents for u in A.PLACES]


class RaceRecords(unittest.TestCase):
    def test_full_wins_every_known_content_at_the_end_of_its_pool(self):
        have = [(A.VC_SEEN[0], A.FINISHED), (A.VC_SEEN[0], A.THIRD)]
        out, log = A.apply(save(vc=have, mud=[(MUD, A.FINISHED)]), FULL)
        p = pool_pairs(out)
        vc = A.RACE_POOL[A.VC_POOL_ID][3]
        self.assertEqual(p['0x84f50707'][:3], have + [FOREIGN])                 # what the game wrote stays first
        self.assertEqual(p['0x84f50707'][3:], [x for x in won(vc) if x not in have])
        self.assertEqual(p['0x9ec1083f'], [(MUD, A.FINISHED)] + [(MUD, u) for u in A.PLACES if u != A.FINISHED] + won(A.MUD_CONTENT[1:]))
        self.assertEqual(p['0xbaa70621'], won(A.LC_CONTENT))
        rec = next(x for x in log if x['what'] == 'race_records')
        self.assertEqual(rec['added'], {'streetracingvicecity': 4 * len(vc) - 2, 'offroadracing': 3 + 8, '0xbaa70621': 32})
        # the Gellhorn Raceway pool comes with its first race: this save hasn't got it
        self.assertEqual((rec['skipped'], rec['ints'], rec['confidence']), (['0xbfaffcf7'], len(A.VC_BEST), 'tested'))

    def test_other_pools_and_sections_are_left_as_they_were(self):
        b = save()
        out, _ = A.apply(b, FULL)
        before, after = pool_pairs(b), pool_pairs(out)
        for key in ('0x1db1d389', '0x04568609', '0x49400941'):
            self.assertEqual(before[key], after[key])
        old, new = (json.loads(synth.sections(x)[A.POOLS])[fl.CODE][fl.key(A.POOLS)]['$0x86ed7191'] for x in (b, out))
        self.assertEqual([x['$0x9147ec30'] for x in old], [x['$0x9147ec30'] for x in new])   # the pools' own unlocks
        self.assertEqual(synth.sections(b)[challenges.SEC], synth.sections(out)[challenges.SEC])

    def test_written_twice_changes_nothing(self):
        out, _ = A.apply(save(), FULL)
        self.assertEqual(A.apply(out, FULL), (out, []))

    def test_records_alone_still_written(self):
        """Every race already won in the stats (an older 'full'), records missing: the file changes, the stats don't."""
        once, _ = A.apply(save(leave_out=(A.POOLS,)), FULL)
        secs = synth.sections(once)
        b = synth.container([(fl.STATS, secs[fl.STATS]), (challenges.SEC, secs[challenges.SEC]),
                             (A.POOLS, pools()), (A.SCRIPT_PERSISTENT, secs[A.SCRIPT_PERSISTENT])])
        out, log = A.apply(b, FULL)
        self.assertEqual([x['what'] for x in log], ['race_records'])
        self.assertEqual(synth.sections(out)[fl.STATS], secs[fl.STATS])
        self.assertEqual(set(pool_pairs(out)['0x84f50707']), set(won(A.RACE_POOL[A.VC_POOL_ID][3])) | {FOREIGN})

    def test_a_pool_the_game_hasnt_created_is_skipped(self):
        out, log = A.apply(save(mud=None), FULL)
        self.assertNotIn('0x9ec1083f', pool_pairs(out))
        self.assertEqual(next(x for x in log if x['what'] == 'race_records')['skipped'], ['offroadracing', '0xbfaffcf7'])
        self.assertEqual(synth.stats_of(out).value('uniqueraceswon'), len(A.RACES))

    def test_without_contentpools_the_stats_are_still_written(self):
        out, log = A.apply(save(leave_out=(A.POOLS, A.SCRIPT_PERSISTENT)), FULL)
        self.assertNotIn('race_records', [x['what'] for x in log])
        self.assertEqual(synth.stats_of(out).value('uniqueraceswon'), len(A.RACES))

    def test_without_the_ints_list_the_pairs_are_still_written(self):
        out, log = A.apply(save(leave_out=(A.SCRIPT_PERSISTENT,)), FULL)
        rec = next(x for x in log if x['what'] == 'race_records')
        self.assertEqual((rec['ints'], rec['added']['offroadracing']), (0, 12))

    def test_counter_leaves_the_records_alone(self):
        b = save()
        out, _ = A.apply(b, dict(FULL, level='counter'))
        self.assertEqual(pool_pairs(out), pool_pairs(b))

    def test_full_no_longer_needs_the_opt_in(self):
        """PS5-tested (4 Dec 2026): 'full' on races and drones goes through without unverified_ok, as on a verified line."""
        self.assertEqual(A.apply(save(), dict(FULL, unverified_ok=False))[0], A.apply(save(), FULL)[0])
        self.assertEqual(A.apply(save(), dict(DRONES, unverified_ok=False))[0], A.apply(save(), DRONES)[0])

    def test_a_write_that_doesnt_read_back_is_refused(self):
        with mock.patch.object(A, '_expect_pools', lambda t, added: {'not': 'it'}):
            with self.assertRaisesRegex(fl.FeatureError, 'verify_failed'):
                A.apply(save(), FULL)

    def test_counter_first_then_full_counts_the_races_once(self):
        """Apply again on a line an earlier 'counter' pick filled: the counter goes to the won rows, not 30 + 41."""
        b, _ = A.apply(save(), dict(FULL, level='counter'))
        self.assertEqual(synth.stats_of(b).value('uniqueraceswon'), 30)
        st = synth.stats_of(A.apply(b, FULL)[0])
        self.assertEqual(st.value('uniqueraceswon'), len(A.RACES))
        self.assertEqual(st.value('totalprogressmade', 'uniqueraceswon'), 100.0)

    def test_read_reports_each_pool(self):
        line = next(x for x in A.read(save(mud=None))['lines'] if x['key'] == 'races')
        self.assertEqual(line['confidence'], 'tested')
        self.assertEqual([(r['pool'], r['present'], r['known'], r['won']) for r in line['records']],
                         [('streetracingvicecity', True, 10, 0), ('offroadracing', False, 3, 0), ('0xbaa70621', True, 8, 0),
                          ('0xbfaffcf7', False, 4, 0)])
        line = next(x for x in A.read(A.apply(save(), FULL)[0])['lines'] if x['key'] == 'races')
        self.assertEqual([r['won'] for r in line['records']], [10, 3, 8, 0])


class Drones(unittest.TestCase):
    def test_every_route_flown_every_venue_found(self):
        out, log = A.apply(save(), DRONES)
        st = synth.stats_of(out)
        for v in A.DRONE_VENUES:
            self.assertIs(st.value('found', 0, v), True)
            self.assertEqual(st.value('routescompleted', 0, v), 3)
            for r in A.DRONE_ROUTES:
                self.assertEqual((st.value('completionstate', r, v), st.value('attempts', r, v), st.value('besttime', r, v)),
                                 (3, 1, 0))
        self.assertEqual((st.value('droneracesroutescompleted'), st.value('droneracesfound')), (42, 14))
        self.assertEqual(next(x for x in log if x.get('line') == 'drones')['confidence'], 'tested')
        self.assertEqual(A.apply(out, DRONES), (out, []))

    def test_a_route_flown_for_real_keeps_its_time_and_attempts(self):
        out, _ = A.apply(save(route=('watsonbay', 'routea', 106934, 4)), DRONES)
        st = synth.stats_of(out)
        self.assertEqual((st.value('besttime', 'routea', 'watsonbay'), st.value('attempts', 'routea', 'watsonbay'),
                          st.value('besttime', 0, 'watsonbay'), st.value('routescompleted', 0, 'watsonbay')), (106934, 4, 106934, 3))

    def test_counter_first_then_full_counts_the_routes_once(self):
        b, _ = A.apply(save(), dict(DRONES, level='counter'))
        self.assertEqual(synth.stats_of(b).value('droneracesroutescompleted'), 42)
        out, log = A.apply(b, DRONES)
        self.assertEqual(synth.stats_of(out).value('droneracesroutescompleted'), 42)
        self.assertEqual(next(x for x in log if x.get('line') == 'drones')['added'], 42)


class Page(unittest.TestCase):
    def test_the_page_writes_races_and_drones_full(self):
        self.assertEqual({k for k, *_, c in A.LINES if c == 'tested'}, {'races', 'drones'})
        self.assertEqual({k for k, *_, c in A.LINES if c == 'experimental'}, set())
        js = UI.read_text(encoding='utf-8')
        self.assertIn("l.confidence === 'tested' || l.confidence === 'experimental' || canRaise(l) || again?.[k]?.choice?.level?.[k] === 'full' ? 'full' : 'counter'", js)   # 1.52.0: Apply again's level kept
        self.assertIn("!['verified', 'tested'].includes(", js)          # no unverified_ok for a tested line
        for line in ({'key': 'races', 'confidence': 'tested'}, {'key': 'drones', 'confidence': 'tested'}):
            part, pick = reapply.choice(line['key'], [line])
            self.assertEqual(pick, {'lines': [line['key']], 'level': {line['key']: 'full'}, 'unverified_ok': False})

    def test_through_savedit(self):
        out, _ = savedit.apply(save(), {'completion': {'activities2': {'lines': ['races', 'drones'], 'level': 'full',
                                                                        'unverified_ok': True}}})
        self.assertEqual(synth.stats_of(out).value('droneracesroutescompleted'), 42)
        self.assertEqual(len(pool_pairs(out)['0x84f50707']), 4 * 10 + 1)


@unittest.skipUnless(os.path.isfile(VIC) and os.path.isfile(EOR), 'the reference saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_vic(self):
        b = open(VIC, 'rb').read()
        out, log = A.apply(b, {'lines': ['races', 'drones'], 'level': 'full', 'unverified_ok': True})
        before, after = pool_pairs(b), pool_pairs(out)
        mine = ('0x84f50707', '0x9ec1083f', '0xbaa70621', '0x49400941')
        self.assertEqual({k: v for k, v in before.items() if k not in mine},
                         {k: v for k, v in after.items() if k not in mine})  # the ranges' 42
        self.assertEqual(after['0x84f50707'][:len(before['0x84f50707'])], before['0x84f50707'])
        self.assertEqual(len(after['0x84f50707']), 40)            # the two won ContentIds held all four already
        st = synth.stats_of(out)
        self.assertEqual((st.value('besttime', 'routea', 'watsonbay'), st.value('attempts', 'routea', 'watsonbay')), (106934, 4))
        self.assertEqual(A.apply(out, {'lines': ['races', 'drones'], 'level': 'full', 'unverified_ok': True}), (out, []))

    def test_end_of_the_road_is_offered_the_records_again(self):
        b = open(EOR, 'rb').read()                     # every race and route written by an earlier 'full', no records
        found = reapply.check(b)
        self.assertIn('races', found)
        out, log = A.apply(b, found['races']['choice'])
        self.assertEqual([x['what'] for x in log], ['race_records', 'unlocks'])   # and the race series' menu entries
        self.assertEqual(synth.sections(out)[fl.STATS], synth.sections(b)[fl.STATS])
        self.assertTrue(A.read(out)['vc']['done_line'])


if __name__ == '__main__':
    unittest.main()
