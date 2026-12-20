"""The independent VC pick completes known best finishes and only the nine VC races.
The races line at 'counter' leaves the VC records alone; at 'full' (1.49.0) it writes them too (test_activities2_race_records).
"""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import activities2 as A
import challenges
import featurelib as fl
import money
import savedit

ST = 'story000'
CODES = (A.FINISHED, A.FIRST, A.SECOND, A.THIRD)
ALL_PAIRS = {(c, u) for c in A.VC_CONTENT + A.VC_SEEN for u in CODES}
SEEN = (566092368577751366, 5011198388505251623, 6317117338289436623)     # the VC pool's ContentIds in all three playthroughs
FOREIGN_PAIR = (1234567890123456789, A.FIRST)
FOREIGN_INT = (0x11223344, 7)
VC_ONLY = {'lines': ['vc'], 'level': 'full', 'unverified_ok': True}
PAIRS_KEY, INTS_KEY = '$0xee18971a', '$0x0924889d'


def stats(won, overrides):
    n = 1 if won else 0
    rows = [('u32', b, r, ST, n) for r in A.RACES for b in ('raceswon', 'racesplayed')]
    for g, _, size, _ in A.RACE_GROUPS:
        k = size if won else 0
        rows += [('u32', b, g, ST, k) for b in ('uniqueraceswon', 'uniqueracesplayed', 'raceswon', 'racesplayed',
                                                'racescompleted', 'firstplacereached')]
    rows += [('u32', 'uniqueraceswon', 0, ST, len(A.RACES) * n), ('float', 'totalprogressmade', 'uniqueraceswon', ST, 100.0 * n),
             ('float', 'totalprogressmade', 0, ST, 1.0 * n)]
    for key, _, (base, qual, owner), percent, _, _ in A.LINES:
        if key != 'races':
            rows.extend([('u32', base, qual, owner, 0), ('float', 'totalprogressmade', percent, ST, 0)])
    rows.append(('u32', A.B_DECKS, A.BRET, ST, 0))          # Bret's per-contact row (the line's counter is the Total)
    rows.extend(('bool', 'started', 0, game, False) for game, _ in A.ARCADE)
    return synth.stats_section((kind, b, q, o, overrides.get((b, q), v)) for kind, b, q, o, v in rows)


def pool(pairs, array=True):
    """ContentPools with an empty pool and the VC pool holding the (ContentId, unlock) pairs."""
    vc = {'$key': '0x84f50707', '$0x9147ec30': [{'$data': '0x03c08e80'}]}
    if array:
        vc[PAIRS_KEY] = [{'$0x7ba4461c': c, '$0x98bab591': {'$data': '0x%08x' % u}} for c, u in pairs]
    return synth.code_section(A.POOLS, {'$0x86ed7191': [{'$key': '0x1db1d389', '$0x9147ec30': [], PAIRS_KEY: []}, vc]})


def persistent(ints, array=True):
    rows = [{'$0x6098a50e': {'$data': '0x%08x' % k}, '$0xf4e53011': v} for k, v in ints]
    return json.dumps({'$0x24d043f2': {'$0xc5c89169': {'$0x45a134ec': {INTS_KEY: rows} if array else {}}}}, separators=(',', ':')).encode()


def save(won=False, pairs=(), ints=(), pools=None, scripts=None, leave_out=(), overrides=None):
    secs = [(fl.STATS, stats(won, overrides or {})), (challenges.SEC, synth.empty_challenges()), (A.POOLS, pools or pool(pairs)),
            (A.SCRIPT_PERSISTENT, scripts or persistent(ints))]
    return synth.container([x for x in secs if x[0] not in leave_out])


def records(b):
    secs = synth.sections(b)
    states = json.loads(secs[A.POOLS])[fl.CODE][fl.key(A.POOLS)]['$0x86ed7191']
    pairs = [(x['$0x7ba4461c'], int(x['$0x98bab591']['$data'], 16)) for x in states[1][PAIRS_KEY]]
    rows = json.loads(secs[A.SCRIPT_PERSISTENT])['$0x24d043f2']['$0xc5c89169']['$0x45a134ec'][INTS_KEY]
    return pairs, [(int(r['$0x6098a50e']['$data'], 16), r['$0xf4e53011']) for r in rows]


class Records(unittest.TestCase):
    def test_empty_save_gets_every_pair_and_int(self):
        out, log = A.apply(save(pairs=[FOREIGN_PAIR], ints=[FOREIGN_INT]), VC_ONLY)
        pairs, ints = records(out)
        self.assertEqual(len(pairs), len(set(pairs)))
        self.assertEqual(set(pairs), ALL_PAIRS | {FOREIGN_PAIR})
        self.assertEqual(dict(ints), {FOREIGN_INT[0]: FOREIGN_INT[1], **{k: A.FIRST for k in A.VC_BEST}})
        self.assertIn('race_records', [x['what'] for x in log])

    def test_partial_save_only_gets_what_is_missing(self):
        have = [(A.VC_CONTENT[0], u) for u in CODES] + [(A.VC_CONTENT[1], A.FINISHED), (A.VC_CONTENT[1], A.THIRD)]
        k_third, k_second, k_first = A.VC_BEST[:3]
        ints = [(k_third, A.THIRD - 2 ** 32), (k_second, A.SECOND), (k_first, A.FIRST)]
        out, _ = A.apply(save(pairs=have, ints=ints), VC_ONLY)
        pairs, now = records(out)
        self.assertEqual(pairs[:len(have)], have)                          # what was there stays where it was
        self.assertEqual(set(pairs), ALL_PAIRS)
        self.assertEqual(len(pairs), len(ALL_PAIRS))
        self.assertEqual(now[:3], [(k, A.FIRST) for k in (k_third, k_second, k_first)])
        self.assertEqual({k for k, _ in now}, set(A.VC_BEST))

    def test_complete_save_is_left_as_it_is(self):
        b = save(won=True, pairs=sorted(ALL_PAIRS), ints=[(k, A.FIRST) for k in A.VC_BEST])
        self.assertEqual(A.apply(b, VC_ONLY), (b, []))

    def test_second_run_changes_nothing(self):
        out, _ = A.apply(save(), VC_ONLY)
        self.assertEqual(A.apply(out, VC_ONLY), (out, []))

    def test_only_records_missing_still_writes(self):
        """Stats already complete, records not: the file must still change."""
        out, log = A.apply(save(won=True), VC_ONLY)
        self.assertNotEqual(out, save(won=True))
        self.assertEqual([x['what'] for x in log], ['race_records'])

    def test_only_the_two_sections_change(self):
        b = save(won=True, ints=[FOREIGN_INT])
        before, after = synth.sections(b), synth.sections(A.apply(b, VC_ONLY)[0])
        self.assertEqual(before[fl.STATS], after[fl.STATS])
        self.assertNotEqual(before[A.POOLS], after[A.POOLS])
        self.assertNotEqual(before[A.SCRIPT_PERSISTENT], after[A.SCRIPT_PERSISTENT])

    def test_unknown_int_value_is_kept(self):
        out, _ = A.apply(save(ints=[(A.VC_BEST[0], 42)]), VC_ONLY)
        self.assertEqual(dict(records(out)[1])[A.VC_BEST[0]], 42)

    def test_races_counter_leaves_the_records_alone_and_full_writes_them(self):
        b = save()
        for level, story, won in (('counter', 30, 0), ('full', len(A.RACES), 1)):
            with self.subTest(level=level):
                out, _ = A.apply(b, {'lines': ['races'], 'level': level, 'unverified_ok': True})
                if level == 'counter':
                    self.assertEqual(records(out), records(b))
                else:
                    self.assertEqual(set(records(out)[0]), ALL_PAIRS)
                    self.assertEqual({k for k, v in records(out)[1] if v == A.FIRST}, set(A.VC_BEST))
                st = synth.stats_of(out)
                self.assertEqual(st.value('uniqueraceswon'), story)
                self.assertTrue(all(st.value('raceswon', race) == won for race in A.RACES))

    def test_complete_all_leaves_the_records_alone(self):
        b = save()
        out, _ = A.apply(b, {'lines': 'all', 'level': 'counter', 'unverified_ok': True})
        self.assertEqual(records(out), records(b))
        self.assertEqual(synth.stats_of(out).value('uniqueraceswon'), 30)

    def test_vc_requires_full_and_explicit_consent(self):
        b = save()
        with self.assertRaisesRegex(fl.FeatureError, 'unverified'):
            A.apply(b, {'lines': ['vc']})
        with self.assertRaisesRegex(fl.FeatureError, 'bad_request'):
            A.apply(b, dict(VC_ONLY, level='counter'))

    def test_the_pools_older_content_is_won_too_and_kept_where_it_was(self):
        out, _ = A.apply(save(), VC_ONLY)
        self.assertEqual({p for p in records(out)[0] if p[0] in SEEN}, {(c, u) for c in SEEN for u in CODES})
        kept = [(c, u) for c in SEEN for u in (A.FIRST, A.THIRD)]
        pairs, _ = records(A.apply(save(pairs=kept), VC_ONLY)[0])
        self.assertEqual(pairs[:len(kept)], kept)                          # a save that has them keeps them as they are
        self.assertEqual([p for p in pairs if p[0] in SEEN][len(kept):],
                         [(c, u) for c in SEEN for u in CODES if (c, u) not in kept])

    def test_repeated_key_is_raised_everywhere_and_not_added_again(self):
        key = A.VC_BEST[0]
        out, _ = A.apply(save(ints=[(key, A.THIRD - 2 ** 32), FOREIGN_INT, (key, A.SECOND)]), VC_ONLY)
        ints = records(out)[1]
        self.assertEqual([v for k, v in ints if k == key], [A.FIRST, A.FIRST])
        self.assertEqual(ints[1], FOREIGN_INT)


class WithoutTheRecords(unittest.TestCase):
    NO_VC_POOL = synth.code_section(A.POOLS, {'$0x86ed7191': [{'$key': '0x1db1d389', '$0x9147ec30': [], PAIRS_KEY: []}]})
    CASES = {'no VC pool': dict(pools=NO_VC_POOL),
             'no ContentPools': dict(leave_out=(A.POOLS,)),
             'no ScriptContentPersistent': dict(leave_out=(A.SCRIPT_PERSISTENT,)),
             'no pairs array': dict(pools=pool((), array=False)),
             'no ints array': dict(scripts=persistent((), array=False)),
             'invalid unlock': dict(pools=pool([FOREIGN_PAIR]).replace(b'"$data":"0x6d65fff1"', b'"$other":0'))}

    def test_unsupported_saves_cannot_pick_vc(self):
        for name, case in self.CASES.items():
            with self.subTest(name):
                b = save(**case)
                self.assertFalse(A.read(b)['vc']['available'])
                with self.assertRaisesRegex(money.SaveError, 'layout_changed'):
                    A.apply(b, VC_ONLY)
                out, _ = A.apply(b, {'lines': ['races'], 'level': 'counter'})
                self.assertEqual(synth.stats_of(out).value('uniqueraceswon'), 30)


class Reading(unittest.TestCase):
    def test_vc_stays_available_after_race_completion(self):
        b = save(won=True)
        a = A.read(b)
        races = next(l for l in a['lines'] if l['key'] == 'races')
        self.assertTrue(races['done_line'])
        self.assertNotIn('races', a['possible'])
        self.assertEqual(a['vc'], {'label': "Hit 'n' Run VC", 'reward': 'Front & Rear Underglow', 'counter': 9, 'of': 9,
                                   'available': True, 'done_line': False})
        self.assertTrue(A.read(A.apply(b, VC_ONLY)[0])['vc']['done_line'])


class Stats(unittest.TestCase):
    def test_vc_updates_only_its_races_and_contribution_to_the_checklist(self):
        b = save()
        out, _ = savedit.apply(b, {'completion': {'activities2': VC_ONLY}})
        st = synth.stats_of(out)
        for r in A.RACES:
            self.assertEqual(st.value('raceswon', r), int(r in A.VC_RACES))
            self.assertEqual(st.value('racesplayed', r), int(r in A.VC_RACES))
        for g, _, _, _ in A.RACE_GROUPS:
            for base in ('uniqueraceswon', 'uniqueracesplayed', 'raceswon', 'racesplayed', 'racescompleted',
                         'firstplacereached'):
                self.assertEqual(st.value(base, g), 9 if g == 'vcgroup' else 0)
        self.assertEqual(st.value('uniqueraceswon'), 9)
        self.assertAlmostEqual(st.value('totalprogressmade', 'uniqueraceswon'), fl.pct32(9, 30), places=6)
        self.assertEqual(synth.sections(b)[challenges.SEC], synth.sections(out)[challenges.SEC])

    def test_partial_vc_race_counters_follow_the_ps5_experiment(self):
        overrides = {('uniqueraceswon', 0): 30, ('uniqueraceswon', 'vcgroup'): 2,
                     ('uniqueracesplayed', 'vcgroup'): 4, ('raceswon', 'vcgroup'): 2,
                     ('racesplayed', 'vcgroup'): 5, ('racescompleted', 'vcgroup'): 5,
                     ('firstplacereached', 'vcgroup'): 2}
        for race in (0xba1e9b50, 0xc85c8052):
            overrides[('raceswon', race)] = 1
            overrides[('racesplayed', race)] = 1
        st = synth.stats_of(A.apply(save(overrides=overrides), VC_ONLY)[0])
        self.assertEqual(st.value('uniqueraceswon'), 37)
        for base, expected in (('uniqueraceswon', 9), ('uniqueracesplayed', 9), ('raceswon', 9), ('racesplayed', 12),
                               ('racescompleted', 12), ('firstplacereached', 9)):
            self.assertEqual(st.value(base, 'vcgroup'), expected)

    def test_picking_both_options_does_not_add_nine_to_the_checklist_target(self):
        picks = dict(VC_ONLY, lines=['races', 'vc'], level={'races': 'counter', 'vc': 'full'})
        out, _ = A.apply(save(), picks)
        self.assertEqual(synth.stats_of(out).value('uniqueraceswon'), 30)
        self.assertEqual(set(records(out)[0]), ALL_PAIRS)


if __name__ == '__main__':
    unittest.main()
