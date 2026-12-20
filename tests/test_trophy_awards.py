"""Profile awards (challenges.apply_awards, the Trophies tab's "set all awards"), the Personal Best level trophy, and
the stats Max all that the Stats tab drives through the ordinary stats edit.

The synthetic saves follow the layout of the 100% reference saves: 54 award records, each {$type, parameter, id, done},
a done one holding the empty parameter and an undone one the empty parameter or a stat condition. The optional checks at
the end run on real decrypted saves when SAVEGARAGE_REF_100 (a 100% save) and SAVEGARAGE_REAL_SAVE (a normal one) point
at them; nothing from a real save is kept in the repo."""
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth                                                              # noqa: E402  (sets up engine on sys.path)
import challenges                                                         # noqa: E402
import savedit                                                            # noqa: E402
import trophydata                                                         # noqa: E402
import featurelib as fl                                                   # noqa: E402

SEC = challenges.SEC
EMPTY = {'$type': '0x209f39e2'}
COND = {'$type': 3423802967, '$0x7f35e4f5': 1,
        '$0x371c022c': {'$0xf489d8ba': {'$data': '0x25e86353'}, '$0xf50c1b43': {'$data': '0x00000000'},
                        '$0x24d122e8': {'$data': '0x00000000'}}}
# The compound ("all of these stats") progress condition a real played save carries on its one multi-stat award: an
# $0xa0f018c6 list of single sub-conditions. Completing it means the empty parameter, just like the single condition.
MULTI = {'$type': 4011723164, '$0xa0f018c6': [
    {'$type': 1108273321, '$0x7f35e4f5': True,
     '$0x371c022c': {'$0xf489d8ba': {'$data': '0x5d5f4749'}, '$0xf50c1b43': {'$data': '0x00000000'},
                     '$0x24d122e8': {'$data': '0x00000000'}}},
    {'$type': 1108273321, '$0x7f35e4f5': True,
     '$0x371c022c': {'$0xf489d8ba': {'$data': '0x88e9723e'}, '$0xf50c1b43': {'$data': '0x00000000'},
                     '$0x24d122e8': {'$data': '0x00000000'}}}]}


def _rec(i, done, param):
    return {'$type': 1423554252, fl.key('pSaveParam'): param, fl.key('challengeId'): {'$data': '0x%08x' % (0x1000 + i)},
            fl.key('isComplete'): done}


def awards_save(done=2, n=54, cond_at=(53,), multi_at=(), extra_stats=()):
    """A save with the challenges section (54 awards, the first `done` complete) and a stats section. An incomplete
    award carries a single stat condition if its index is in cond_at, the compound condition if it is in multi_at."""
    def _param(i):
        if i < done:
            return EMPTY
        if i in multi_at:
            return MULTI
        return COND if i in cond_at else EMPTY
    recs = [_rec(i, i < done, _param(i)) for i in range(n)]
    other = [_rec(500 + i, False, EMPTY) for i in range(3)]
    sets = [{fl.key('challengeSetId'): {'$data': '0x%08x' % challenges.AWARD_SET}, fl.key('savedChallenges'): recs},
            {fl.key('challengeSetId'): {'$data': '0x%08x' % challenges.CHEAT_SET}, fl.key('savedChallenges'): other}]
    chal = synth.code_section(SEC, {fl.key('savedChallengeSets'): sets})
    rows = [('int32', 'numworkoutscompleted', 0, o, 0) for o in (0, 1, 2)] + list(extra_stats)
    return synth.container([(fl.STATS, synth.stats_section(rows)), (SEC, chal)])


class Awards(unittest.TestCase):
    def test_read(self):
        r = challenges.read_awards(awards_save(done=5))
        self.assertEqual((r['done'], r['of'], r['problem']), (5, 54, None))
        self.assertEqual(len(r['awards']), 54)

    def test_read_refuses_other_layouts(self):
        self.assertIsNotNone(challenges.read_awards(awards_save(n=53))['problem'])
        self.assertIsNone(challenges.read_awards(awards_save(n=53))['done'])

    def test_apply_all(self):
        b = awards_save(done=2)
        out, log = challenges.apply_awards(b, {'awards': 'all'})
        self.assertEqual(len(log), 52)
        r = challenges.read_awards(out)
        self.assertEqual((r['done'], r['problem']), (54, None))
        t = fl.Save(out).text(SEC)
        for rec in challenges._records(t):
            if rec['set'] == challenges.AWARD_SET:
                self.assertEqual(t[rec['param'][0]:rec['param'][1]], challenges.EMPTY_PARAM)

    def test_only_awards_change(self):
        b = awards_save(done=2)
        out, _ = challenges.apply_awards(b, {'awards': 'all'})
        a, o = synth.sections(b), synth.sections(out)
        self.assertEqual(a[fl.STATS], o[fl.STATS])                        # no stat counts the awards
        was, now = json.loads(a[SEC]), json.loads(o[SEC])
        sets_was = was[fl.CODE][fl.key(SEC)][fl.key('savedChallengeSets')]
        sets_now = now[fl.CODE][fl.key(SEC)][fl.key('savedChallengeSets')]
        self.assertEqual(sets_was[1], sets_now[1])                        # the cheat trackers stay as they were
        self.assertEqual([r[fl.key('challengeId')] for r in sets_was[0][fl.key('savedChallenges')]],
                         [r[fl.key('challengeId')] for r in sets_now[0][fl.key('savedChallenges')]])

    def test_idempotent(self):
        out, _ = challenges.apply_awards(awards_save(), {'awards': 'all'})
        again, log = challenges.apply_awards(out, {'awards': 'all'})
        self.assertEqual((again, log), (out, []))

    def test_chosen_ids_only(self):
        b = awards_save(done=0)
        out, log = challenges.apply_awards(b, {'awards': ['0x00001005', '00001006']})
        self.assertEqual(len(log), 2)
        self.assertEqual(challenges.read_awards(out)['done'], 2)

    def test_condition_record_is_completed_with_the_empty_parameter(self):
        out, _ = challenges.apply_awards(awards_save(done=0, cond_at=(10,)), {'awards': ['0000100a']})
        t = fl.Save(out).text(SEC)
        rec = next(r for r in challenges._records(t) if r['id'] == 0x1000 + 10)
        self.assertTrue(rec['done'])
        self.assertEqual(t[rec['param'][0]:rec['param'][1]], challenges.EMPTY_PARAM)

    def test_real_played_save_layout_with_the_compound_condition(self):
        # A real played save (SARC0006): part of the set complete, the rest incomplete with two single stat conditions
        # and one compound ("all of these stats") condition. The old code refused the whole set on the compound shape.
        b = awards_save(done=23, cond_at=(46, 53), multi_at=(30,))
        r = challenges.read_awards(b)
        self.assertEqual((r['done'], r['of'], r['problem']), (23, 54, None))       # recognized, not layout_changed
        out, log = challenges.apply_awards(b, {'awards': 'all'})
        self.assertEqual(len(log), 54 - 23)
        self.assertEqual(challenges.read_awards(out)['done'], 54)
        t = fl.Save(out).text(SEC)
        for rec in challenges._records(t):                                         # every award ends done + empty
            if rec['set'] == challenges.AWARD_SET:
                self.assertTrue(rec['done'])
                self.assertEqual(t[rec['param'][0]:rec['param'][1]], challenges.EMPTY_PARAM)
        self.assertEqual(challenges.apply_awards(out, {'awards': 'all'})[0], out)  # idempotent, byte-identical

    def test_compound_condition_record_is_completed_with_the_empty_parameter(self):
        out, _ = challenges.apply_awards(awards_save(done=0, cond_at=(), multi_at=(10,)), {'awards': ['0000100a']})
        t = fl.Save(out).text(SEC)
        rec = next(r for r in challenges._records(t) if r['id'] == 0x1000 + 10)
        self.assertTrue(rec['done'])
        self.assertEqual(t[rec['param'][0]:rec['param'][1]], challenges.EMPTY_PARAM)

    def test_completed_award_with_a_leftover_condition_is_refused(self):
        # A complete award always holds the empty parameter; a done record carrying a condition is a real surprise.
        recs = [_rec(i, True, COND if i == 0 else EMPTY) for i in range(54)]
        sets = [{fl.key('challengeSetId'): {'$data': '0x%08x' % challenges.AWARD_SET}, fl.key('savedChallenges'): recs}]
        b = synth.container([(SEC, synth.code_section(SEC, {fl.key('savedChallengeSets'): sets}))])
        with self.assertRaises(fl.FeatureError) as cm:
            challenges.apply_awards(b, {'awards': 'all'})
        self.assertEqual(str(cm.exception), 'layout_changed')

    def test_refusals(self):
        b = awards_save()
        for bad in (None, {}, {'awards': 3}, {'awards': ['zz']}, {'awards': 'all', 'x': 1}, 'all'):
            with self.assertRaises(fl.FeatureError):
                challenges.apply_awards(b, bad)
        with self.assertRaises(fl.FeatureError):
            challenges.apply_awards(b, {'awards': ['0x0000ffff']})                  # not an award
        with self.assertRaises(fl.FeatureError):
            challenges.apply_awards(b, {'awards': ['0x000001f4']})                  # a cheat tracker, not an award
        with self.assertRaises(fl.FeatureError):
            challenges.apply_awards(awards_save(n=53), {'awards': 'all'})           # layout changed: nothing written

    def test_unknown_parameter_shape_is_left_alone(self):
        weird = {'$type': 7, 'x': 1}
        recs = [_rec(i, False, weird if i == 3 else EMPTY) for i in range(54)]
        sets = [{fl.key('challengeSetId'): {'$data': '0x%08x' % challenges.AWARD_SET}, fl.key('savedChallenges'): recs}]
        b = synth.container([(SEC, synth.code_section(SEC, {fl.key('savedChallengeSets'): sets}))])
        with self.assertRaises(fl.FeatureError) as cm:
            challenges.apply_awards(b, {'awards': 'all'})
        self.assertEqual(str(cm.exception), 'award_condition')     # a clear, specific error, not a blanket layout_changed
        self.assertEqual(challenges.read_awards(b)['problem'], 'award_condition')

    def test_through_savedit_apply(self):
        self.assertIn('awards', savedit.COMPLETION_KEYS)
        self.assertNotIn('awards', savedit.COMPLETION_PARTS)                       # no 100% line: no overall recompute
        out, log = savedit.apply(awards_save(), {'completion': {'awards': {'awards': 'all'}}})
        self.assertEqual(challenges.read_awards(out)['done'], 54)
        self.assertEqual(sum(1 for x in log if x.get('step') == 'award'), 52)
        self.assertEqual(savedit.apply(out, {'completion': {'awards': {'awards': 'all'}}})[0], out)


class Trophies(unittest.TestCase):
    def test_personal_best_comes_from_the_gym(self):
        """levels.py stops Jason's strength at 3 (a written 4 gets stuck in the game), so the trophy can't be set from the
        save: Lucia's top can, Jason's last level comes from the gym."""
        t = next(x for x in trophydata.TROPHIES if x.id == 'personal_best')
        self.assertIsNone(t.back)
        self.assertEqual(t.reason, 'gym')
        self.assertIsNone(trophydata.plan_for(t))
        import levels
        self.assertEqual(levels.LEVEL_MAX['muscle'], 4)
        self.assertEqual((levels.CHAR_MAX['lucia']['muscle'], levels.CHAR_MAX['jason']['muscle']), (4, 3))

    def test_every_plan_has_the_same_keys_and_one_lever(self):
        for t in trophydata.TROPHIES:
            p = trophydata.plan_for(t)
            if not p:
                continue
            self.assertEqual(set(p), {'lines', 'stunts', 'fog', 'levels'}, t.id)
            self.assertEqual(bool(p['lines']) + bool(p['stunts']) + bool(p['fog']) + bool(p['levels']), 1, t.id)

    def test_read_reports_awards_and_untested_levels(self):
        out = trophydata.read(awards_save(done=7))
        self.assertEqual(out['awards']['done'], 7)
        by = {r['id']: r for r in out['trophies']}
        self.assertFalse(by['personal_best']['tested'])
        self.assertFalse(by['personal_best']['settable'])
        self.assertEqual(by['personal_best']['reason'], 'gym')
        self.assertTrue(by['cunning_stunts']['tested'])
        self.assertEqual(out['summary']['settable'], 12)


class StatsMax(unittest.TestCase):
    """Max all stats raises featured stats through the ordinary stats edit; mirrors the Stats tab's boostPlan."""

    @staticmethod
    def plan(b):
        sec = savedit.section(b, fl.STATS)
        out = []
        for f in savedit.featured(sec):
            if f['category'] == 'progress' or f['max'] is None:
                continue
            for e in f['entries']:
                if e['type'] == 'bool' or (e['owner'] == 0 and any(x['owner'] != 0 for x in f['entries'])) or e['value'] >= f['max']:
                    continue
                out.append({'group': e['group'], 'row': e['row'], 'base': e['base'], 'qual': e['qual'], 'owner': e['owner'],
                            'value': e['value'], 'newValue': f['max'], 'label': f['label']})
        return out

    def test_raises_to_the_limit_and_keeps_totals_in_step(self):
        b = awards_save()
        sec = savedit.section(b, fl.STATS)
        before = {f['id']: f for f in savedit.featured(sec)}
        self.assertIn('workouts', before)
        ch = self.plan(b)
        self.assertEqual({c['label'] for c in ch}, {'Workouts completed'})
        self.assertEqual(sorted(c['owner'] for c in ch), [1, 2])                  # the total follows by itself
        out, log = savedit.apply(b, {'stats': ch})
        after = {f['id']: f for f in savedit.featured(savedit.section(out, fl.STATS))}['workouts']
        vals = {e['owner']: e['value'] for e in after['entries']}
        self.assertEqual(vals, {0: 2 * after['max'], 1: after['max'], 2: after['max']})
        self.assertFalse(self.plan(out))                                          # nothing left to raise
        self.assertEqual(savedit.apply(out, {'stats': []})[0], out)

    def test_never_lowers(self):
        b = synth.container([(fl.STATS, synth.stats_section(
            [('int32', 'numworkoutscompleted', 0, 0, 3000000), ('int32', 'numworkoutscompleted', 0, 1, 1000000),
             ('int32', 'numworkoutscompleted', 0, 2, 2000000)]))])
        self.assertEqual(self.plan(b), [])

    def test_limits_fit_their_type(self):
        for spec in savedit.FEATURED:
            cap, _ = savedit.SPEC_MAX.get(spec.id, (savedit.DEFAULT_MAX.get(spec.unit), ''))
            if cap is None:
                continue
            for t in ('int32', 'u32', 'int64', 'int16', 'u8', 'float'):
                lo, hi = savedit.TYPE_RANGE[t]
                if t in ('int16', 'u8'):
                    continue                       # only counters under 127 / 32767 use these, checked on real saves
                self.assertLessEqual(cap, hi, (spec.id, t))


REF = os.environ.get('SAVEGARAGE_REF_100')
REAL = os.environ.get('SAVEGARAGE_REAL_SAVE')


@unittest.skipUnless(REF and os.path.isfile(REF) and REAL and os.path.isfile(REAL), 'set SAVEGARAGE_REF_100 and SAVEGARAGE_REAL_SAVE')
class RealSaves(unittest.TestCase):
    def test_reference_has_every_award_and_a_normal_save_can_be_brought_to_it(self):
        ref, norm = open(REF, 'rb').read(), open(REAL, 'rb').read()
        self.assertEqual(challenges.read_awards(ref)['done'], 54)
        self.assertEqual(challenges.read_awards(ref)['awards'] and [a['id'] for a in challenges.read_awards(ref)['awards']],
                         [a['id'] for a in challenges.read_awards(norm)['awards']])      # the same 54 ids in the same order
        out, _ = challenges.apply_awards(norm, {'awards': 'all'})
        self.assertEqual(challenges.read_awards(out)['done'], 54)
        self.assertEqual(challenges.apply_awards(out, {'awards': 'all'})[0], out)
        a, o = synth.sections(norm), synth.sections(out)
        self.assertEqual([k for k in a if a[k] != o[k]], [SEC])                    # only the challenges section changed

    def test_max_all_stats_on_a_real_save(self):
        norm = open(REAL, 'rb').read()
        ch = StatsMax.plan(norm)
        self.assertTrue(ch)
        out, _ = savedit.apply(norm, {'stats': ch})
        self.assertFalse(StatsMax.plan(out))
        def negatives(x):           # a few int32 rows hold hashes and read negative in a game-written save; none may be added
            groups, _ = savedit.stat_rows(savedit.section(x, fl.STATS))
            return sum(1 for G in groups.values() for v in G['value'] if G['type'] != 'bool' and v < 0)
        self.assertEqual(negatives(out), negatives(norm))
        self.assertEqual(len(savedit.stats_table(savedit.section(out, fl.STATS))['groups']), len(savedit.stats_table(savedit.section(norm, fl.STATS))['groups']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
