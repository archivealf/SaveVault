"""The experiments that reach the 100% checklist from the 100% reference saves: the bulk collectible sweep
(collectibles2 'everything' and its members), and the counter-only optional tasks and gang operations.

Synthetic saves only (tests/synth.py): the shapes are the ones two 100% reference saves show (every entry found, the
Kenton treasures at stateFlags 7, the four Ocio doubloon pickups at 3 + 3 + 3 + 1, the second listing of bb37d528 empty,
the two unnamed percentage rows both 100)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import app
import checklist
import collectibles2 as K
import featurelib as fl
import gangs
import savedit
import tasks
import test_collectibles2_kenton as base

ARGS = {'categories': ['everything'], 'card_items': 'skip', 'watch_items': 'skip'}
# the scan family is only swept once the story is complete and Wyman's five cars are collected (collectibles2 THE SCAN
# FAMILY AND THE MISSIONS): the shape of the 100% reference saves
WYMAN_DONE = {k: (1795833664, K.DONE) for k in K.WYMAN.values()}


def done_save(unique=None, **kw):
    # 1.60.0 (collectibles2 KENTON'S MISSIONS): Kenton's two missions played, as in the 100% reference saves
    return base.save(unique={**WYMAN_DONE, **(unique or {})}, story_pct=100.0, records=base.KENTON_DONE, **kw)


def entries(b, table, keys):
    tabs = K._tables(fl.Save(b).text(K.SEC))
    return [K._entry(tabs, table, tabs[table]['pos'][k][0]) for k in keys]


def pct(b, line):
    return synth.stats_of(b).value('totalprogressmade', checklist.BY_KEY[line]['qual'])


class Everything(unittest.TestCase):
    def setUp(self):
        self.src = done_save()
        self.out, self.log = K.apply(self.src, ARGS)

    def test_every_collectible_is_found(self):
        # 1.55.0: but the 8 hideout watches (their hideouts not looted here: HIDEOUT WATCHES) and Wyman's 15 shells
        held = len(K.HIDEOUT_WATCHES)
        for c in K.read(self.out)['categories']:
            if c['state'] != 'alias':
                self.assertEqual((c['found'], c['otherState']), (c['entries'] - (held if c['key'] == 'watches' else 0), 0), c['key'])
        tabs = K._tables(fl.Save(self.out).text(K.SEC))
        flags = [int(f) for f in tabs['U']['cols'][K.K_FLAGS][1]]
        self.assertEqual(sum(1 for f in flags if f == 0), len(K.HOOPS) + held + len(K.WYMAN_SHELLS_ALL))
        self.assertTrue(all(e == (0, 0) for e in entries(self.out, 'U', K.WYMAN_SHELLS_ALL)))

    def test_wyman_cars_and_hoops_are_left_alone(self):
        self.assertEqual(entries(self.out, 'U', K.WYMAN.values()), list(WYMAN_DONE.values()))   # never written
        self.assertTrue(all(e == (0, 0) for e in entries(self.out, 'U', K.HOOPS)))
        out, _ = K.apply(base.save(), ARGS)
        self.assertTrue(all(e == (0, 0) for e in entries(out, 'U', K.WYMAN.values())), 'Ultimate Edition content is never written')

    def test_kenton_shape_matches_the_reference_saves(self):
        for e in entries(self.out, 'U', K.KENTON_TREASURES):
            self.assertEqual(e[1], K.RETURNED)
        self.assertEqual([e[1:] for e in entries(self.out, 'I', K.DOUBLOONS_OCIO)], [(5, 3, 0), (5, 3, 0), (5, 3, 0), (5, 1, 0)])
        st = synth.stats_of(self.out)
        self.assertEqual(st.value(*K.KENTON_SETS), 6)
        self.assertEqual(pct(self.out, 'kenton'), 100.0)

    def test_second_listing_of_the_doubled_key_stays_empty(self):
        tabs = K._tables(fl.Save(self.out).text(K.SEC))
        first, second = tabs['I']['pos'][K.INF303[268]][:2]
        self.assertEqual(K._entry(tabs, 'I', first)[1], K.DONE)
        self.assertEqual(K._entry(tabs, 'I', second), (0, 0, 0, 0))

    def test_the_lines_without_a_counter_read_100(self):
        for line in ('waink', 'underwater', 'magazines', 'cardsets', 'kenton', 'flamingos_or_playlists_1',
                     'flamingos_or_playlists_2'):
            self.assertEqual(pct(self.out, line), 100.0, line)
        # DISCOVERED STYLES: 26 watches and 39 magazine styles, the hideout watches still to pick up in their hideouts
        self.assertAlmostEqual(pct(self.out, 'styles'), fl.pct32(26 + 39, 70), places=4)

    def test_styles_reach_100_once_the_hideouts_are_looted(self):
        import gangs
        rows = [('bool', gangs.B_SLOT_TAKEN, gangs.SLOTS[0], o, True) for o, _ in K.HIDEOUT_WATCHES]
        rows += [('int32', gangs.B_SLOT_ITEM, gangs.SLOTS[0], o, 0x6a3946ae) for o, _ in K.HIDEOUT_WATCHES]   # 'Crowex Watch'
        out, _ = K.apply(done_save(extra_rows=rows), ARGS)
        self.assertEqual(pct(out, 'styles'), 100.0)

    def test_second_run_changes_nothing(self):
        again, log = K.apply(self.out, ARGS)
        self.assertEqual((again, log), (self.out, []))

    def test_turned_in_column_is_never_written(self):
        before = K._tables(fl.Save(self.src).text(K.SEC))['I']['cols'][K.K_TURNED][1]
        after = K._tables(fl.Save(self.out).text(K.SEC))['I']['cols'][K.K_TURNED][1]
        self.assertEqual(before, after)

    def test_overall_follows(self):
        st = synth.stats_of(self.out)
        self.assertAlmostEqual(st.value(*checklist.OVERALL), checklist.overall(st), places=4)
        self.assertGreater(st.value(*checklist.OVERALL), 0)


class Members(unittest.TestCase):
    def test_experiments_need_the_opt_in(self):
        for c in ('scantargets', 'unidentified', 'kenton', 'extras', 'underwater', 'waink', 'playlists'):
            with self.assertRaises(fl.FeatureError, msg=c) as e:
                K.apply(base.save(), {'categories': [c]})
            self.assertEqual(str(e.exception), 'unproven_format')

    def test_scan_family_sets_both_lines(self):
        out, _ = K.apply(done_save(), {'categories': ['waink'], 'experimental': ['waink']})
        self.assertTrue(all(e == (base.SAVE_TIME, K.DONE) for e in entries(out, 'U', K.SCAN146)))
        self.assertEqual((pct(out, 'waink'), pct(out, 'underwater')), (100.0, 100.0))
        self.assertEqual(pct(out, 'kenton'), 0.0)

    def test_a_partial_family_leaves_the_lines(self):
        done = {k: (1795000000, K.DONE) for k in K.SCAN146[:10]}
        out, _ = K.apply(done_save(unique=done), {'categories': ['scantargets'], 'experimental': ['scantargets']})
        self.assertEqual(entries(out, 'U', K.SCAN146[:10])[0], (1795000000, K.DONE))        # a found entry keeps its time
        self.assertEqual(pct(out, 'waink'), 100.0)                                         # the rest were marked

    def test_flamingos_alone_wait_for_the_unnamed_keys(self):
        out, log = K.apply(base.save(), {'categories': ['flamingos'], 'experimental': ['flamingos']})
        self.assertEqual((pct(out, 'flamingos_or_playlists_1'), pct(out, 'flamingos_or_playlists_2')), (0.0, 0.0))
        self.assertTrue(any(x.get('what') == 'flamingo_percent_not_written' for x in log))

    def test_flamingoplaylists_alias_sets_both_unnamed_rows(self):
        out, log = K.apply(done_save(), {'categories': ['flamingoplaylists'], 'experimental': ['flamingoplaylists']})
        self.assertEqual((pct(out, 'flamingos_or_playlists_1'), pct(out, 'flamingos_or_playlists_2')), (100.0, 100.0))
        self.assertFalse(any(x.get('what') == 'flamingo_percent_not_written' for x in log))

    def test_kenton_keeps_a_returned_treasure_and_never_writes_money(self):
        have = {K.KENTON_TREASURES[0]: (1795601973, K.RETURNED)}
        out, log = K.apply(base.save(unique=have, records=base.KENTON_DONE), {'categories': ['kenton'], 'experimental': ['kenton']})
        self.assertEqual(entries(out, 'U', K.KENTON_TREASURES[:1]), [(1795601973, K.RETURNED)])
        self.assertEqual(next(x for x in log if x.get('what') == 'kenton')['marked'], 29 + 4)
        self.assertEqual(synth.stats_of(out).value('lifetimemoneyearned', 'soldkentontreasures'), 0)

    def test_odd_layout_is_refused(self):
        import money
        with self.assertRaises(money.SaveError):
            K.apply(b'not a save', ARGS)
        with self.assertRaises(Exception):                 # a save with no collectibles section: nothing is guessed
            K.apply(stats_save(), ARGS)


def stats_save(sidetasks=0, tasks_pct=0.0, cleared=0, gangs_pct=0.0, overall=0.0):
    rows = [('int32', 'sidetaskscompleted', 0, 'story000', sidetasks),
            ('int32', 'ganglocationscleared', 'allgangs', 'story000', cleared)]
    rows += [('float', 'totalprogressmade', ln['qual'], 'story000',
              tasks_pct if ln['key'] == 'optionaltasks' else gangs_pct if ln['key'] == 'gangs' else 0.0) for ln in checklist.LINES]
    rows += [('float', 'totalprogressmade', 0, 'story000', overall)]
    return synth.container([(fl.STATS, synth.stats_section(rows))])


class CounterOnly(unittest.TestCase):
    def test_tasks_need_the_flag(self):
        for choice in (None, {}, {'counter_only': 1}, {'counter_only': False}):
            with self.assertRaises(fl.FeatureError) as e:
                tasks.apply(stats_save(), choice)
            self.assertEqual(str(e.exception), 'counter_only_required')

    def test_gangs_need_the_flag(self):
        with self.assertRaises(fl.FeatureError) as e:
            gangs.apply(stats_save(), {})
        self.assertEqual(str(e.exception), 'counter_only_required')

    def test_tasks_reach_100(self):
        out, log = tasks.apply(stats_save(sidetasks=94, tasks_pct=93.06), {'counter_only': True})
        st = synth.stats_of(out)
        self.assertEqual(st.value(*tasks.COUNTER), tasks.THRESHOLD)
        self.assertEqual(st.value(*tasks.PCT), 100.0)
        self.assertEqual(st.value(*checklist.OVERALL), checklist.overall(st))
        self.assertTrue(any(x.get('what') == 'counter_only' for x in log))
        self.assertEqual(tasks.apply(out, {'counter_only': True}), (out, []))

    def test_tasks_never_lower_a_higher_counter(self):
        out, _ = tasks.apply(stats_save(sidetasks=205, tasks_pct=100.0), {'counter_only': True})
        self.assertEqual(synth.stats_of(out).value(*tasks.COUNTER), 205)

    def test_gangs_reach_100(self):
        out, log = gangs.apply(stats_save(cleared=4, gangs_pct=10.256411), {'counter_only': True})
        st = synth.stats_of(out)
        self.assertEqual(st.value('ganglocationscleared', 'allgangs'), 39)
        self.assertEqual(st.value('totalprogressmade', 'allgangs'), 100.0)
        self.assertEqual(gangs.apply(out, {'counter_only': True}), (out, []))

    def test_missing_rows_are_refused(self):
        b = synth.container([(fl.STATS, synth.stats_section([('float', 'totalprogressmade', 0, 'story000', 0.0)]))])
        for fn in (tasks.apply, gangs.apply):
            with self.assertRaises(fl.FeatureError):
                fn(b, {'counter_only': True})

    def test_savedit_wiring(self):
        out, log = savedit.apply(stats_save(sidetasks=10, cleared=2), {'completion': {'tasks': {'counter_only': True},
                                                                                       'gangs': {'counter_only': True}}})
        st = synth.stats_of(out)
        self.assertEqual((st.value(*tasks.COUNTER), st.value('ganglocationscleared', 'allgangs')), (102, 39))
        self.assertIn('tasks', savedit.COMPLETION_KEYS)
        self.assertIn('gangs', savedit.COMPLETION_PARTS)


class Summary(unittest.TestCase):
    def test_summary_reports_the_saved_overall_after_two_features(self):
        out, log = savedit.apply(stats_save(sidetasks=10, cleared=2), {'completion': {'tasks': {'counter_only': True},
                                                                                       'gangs': {'counter_only': True}}})
        label = '100% completion (overall figure)'
        writes = [x for x in log if x.get('label') == label]
        self.assertEqual(len(writes), 2)
        saved = synth.stats_of(out).value(*checklist.OVERALL)
        self.assertNotEqual(writes[0]['to'], saved)
        lines = [x for x in app.summarize(log) if x.get('label') == label]
        self.assertEqual(lines, [{'kind': 'stat', 'label': label, 'from': 0.0, 'to': saved}])

    def test_the_checklist_refresh_continues_the_same_summary_line(self):
        log = [{'what': 'completion', 'step': 'stat', 'label': '100% completion (overall figure)', 'from': 20, 'to': 30},
               {'what': 'completion', 'step': 'stat', 'label': '100% completion', 'from': 30, 'to': 35}]
        self.assertEqual(app.summarize(log), [{'kind': 'stat', 'label': log[0]['label'], 'from': 20, 'to': 35}])

    def test_distinct_stats_with_a_shared_label_still_count(self):
        log = [{'what': 'completion', 'step': 'stat', 'label': 'Progress', 'row': 1, 'from': 20, 'to': 30},
               {'what': 'completion', 'step': 'stat', 'label': 'Progress', 'row': 2, 'from': 30, 'to': 35}]
        self.assertEqual(app.summarize(log), [{'kind': 'stat', 'label': 'Progress', 'from': 20, 'to': 30, 'count': 2}])


if __name__ == '__main__':
    unittest.main()
