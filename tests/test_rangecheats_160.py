# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, GitHub #366: the shooting ranges' gold wrote the medals and their counters but never the three range cheats
the game unlocks at 25 medals (Max Ammo at 25 bronze, Infinite Ammo at 25 silver, No Reload at 25 gold). Replaying a
course that already reads gold wins no new medal, so the game never checks them again and the player was stuck.

activities2.apply now unlocks each range cheat whose story000 counter reads 25 or more after any shootingranges write,
the way challenges.apply_cheats unlocks one (state |= 2, tracker completed), only ever unlocking (RANGE CHEATS in
activities2.py). A save that already reads 25 or more gets them from the same write, so reapply.py offers the line
again. Synthetic saves with the 62 cheat trackers and an unlock list; the game-written saves when on this computer."""
import json
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import activities2 as A
import challenges as C
import cheatdata
import featurelib as fl
import reapply
from test_activities2_medals import NONE, save as stats_save

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
ST = 'story000'
LINE = {'lines': ['shootingranges'], 'level': 'full'}
MAX_AMMO, INFINITE_AMMO, NO_RELOAD = 0x9dee5781, 0x3adb11e6, 0x813bb5b8
TRACKER = {MAX_AMMO: 0x69ea7515, INFINITE_AMMO: 0xab40ebc9, NO_RELOAD: 0x45114a22}
COUNTER = {MAX_AMMO: 'shootingrangebronzemedals', INFINITE_AMMO: 'shootingrangesilvermedals', NO_RELOAD: 'shootingrangegoldmedals'}
UNLOCK_SEC = 0x6df5d2cf
SARC0005 = '/home/helm/projects/gta-6-save/saves/SARC0005'          # game-written, the three trackers open (10, 4, 2)
VIC = '/home/helm/projects/gta-6-save/saves/test vicos/sdimg_SAVEDATASARC0000/SARC0000'   # game-written 100%: all gold


def _param(u, score):
    """A range tracker's open condition as the game writes it: a threshold on story000's medal counter, with its score."""
    return {'$type': 3423802967, fl.key('score'): score,
            fl.key('sourceId'): {fl.key('BaseId'): {'$data': '0x%08x' % fl.joaat(COUNTER[u])},
                                 fl.key('ItemId'): {'$data': '0x00000000'},
                                 fl.key('Scope'): {'$data': '0x%08x' % fl.joaat(ST)}}}


def cheat_save(course_medal, counters, unlocked=(), layout=True):
    """The medals save of test_activities2_medals with the 62 cheat trackers (the range ones open with the counters as
    their scores, unless unlocked) and one unlock list holding the 62 cheats and the story marker. unlocked: unlock ids
    already unlocked (state 2, tracker complete). layout False: no unlock list (apply_cheats refuses: cheats_layout)."""
    secs = synth.sections(stats_save(course_medal, counters))
    by_tracker = {c[2]: c[1] for c in cheatdata.CHEATS}
    recs = []
    for tr in sorted(C.CHEAT_IDS):
        u = by_tracker[tr]
        done = u in unlocked
        param = _param(u, counters[(COUNTER[u], 0, ST)]) if u in COUNTER and not done else json.loads(C.EMPTY_PARAM)
        recs.append({'$type': 1423554252, fl.key('pSaveParam'): param, fl.key('challengeId'): {'$data': '0x%08x' % tr},
                     fl.key('isComplete'): done})
    chal = synth.code_section(C.SEC, {fl.key('savedChallengeSets'): [
        {'$type': 2748525082, fl.key('challengeSetId'): {'$data': '0x%08x' % C.CHEAT_SET}, fl.key('savedChallenges'): recs}]})
    out = [(fl.STATS, secs[fl.STATS]), (C.SEC, chal)]
    if layout:
        ids = [c[1] for c in cheatdata.CHEATS] + [cheatdata.STORY_MARKER]
        states = [2 if u in unlocked else 0 for u in ids]
        out.append((UNLOCK_SEC, synth.code_section(UNLOCK_SEC, {
            C.K_UNLOCK_IDS: {'$content': 'int_array', '$data': ids},
            C.K_UNLOCK_STATES: {'$content': 'char_array', '$data': states}, '$0x56585b94': 0})))
    return synth.container(out)


def states(b):
    found, _ = C._unlock_lists(fl.Save(b))
    return {u: found[u][2] for u in found}


def unlocked(b):
    """The range cheats unlocked, by unlock id, with their trackers complete (as apply_cheats leaves them)."""
    recs, st = C._cheat_records(fl.Save(b).text(C.SEC)), states(b)
    out = set()
    for u in COUNTER:
        if st[u] & C.UNLOCKED:
            assert recs[TRACKER[u]]['done'], hex(u)
            out.add(u)
    return out


def counters_at(bronze, silver, gold):
    c = dict(NONE)
    for base, n in (('shootingrangebronzemedals', bronze), ('shootingrangesilvermedals', silver), ('shootingrangegoldmedals', gold)):
        c[(base, 0, ST)] = n
    return c


def gold_before_160(b):
    """b with gold on every course written the 1.59 way: the medals and counters, no range cheat."""
    keep = A._range_cheats
    A._range_cheats = lambda x: (x, [])
    try:
        return A.apply(b, LINE)[0]
    finally:
        A._range_cheats = keep


def course_ids(n):
    return [A.course_id(r, t) for _, r, t in A._courses()][:n]


class TheRecords(unittest.TestCase):
    """The three cheats' records come from cheatdata.py (EizoVoid's mapping) and the game's own unlock texts."""

    def test_unlock_ids_trackers_and_conditions(self):
        names = {MAX_AMMO: 'Max Ammo', INFINITE_AMMO: 'Infinite Ammo', NO_RELOAD: 'No Reload'}
        for u, name in names.items():
            row = C.BY_UNLOCK[u]
            self.assertEqual((row[0], row[2]), (name, TRACKER[u]))
        self.assertEqual({u: base for base, _, u in A.RANGE_CHEATS}, COUNTER)
        self.assertEqual(A.RANGE_CHEAT_AT, 25)
        for u, medal in ((MAX_AMMO, '25 bronze'), (INFINITE_AMMO, '25 silver'), (NO_RELOAD, '25 gold')):
            self.assertIn(medal, C.CHEAT_TEXT[TRACKER[u]][1])
            self.assertIn('shooting ranges', C.CHEAT_TEXT[TRACKER[u]][1])


class Unlock(unittest.TestCase):
    def test_gold_on_every_course_unlocks_all_three(self):
        b = cheat_save(0, NONE)
        before = states(b)
        out, log = A.apply(b, LINE)
        self.assertEqual(unlocked(out), set(COUNTER))
        after = states(out)
        for u, s in after.items():                          # only the three change, 0 -> 2; the story marker as it was
            self.assertEqual(s, before[u] | C.UNLOCKED if u in COUNTER else before[u], hex(u))
        cheats = [x for x in log if x.get('what') == 'cheat']
        self.assertEqual(sorted(x['cheat'] for x in cheats), ['Infinite Ammo', 'Max Ammo', 'No Reload'])
        for x in cheats:
            self.assertEqual((x['source'], x['confidence'], x['at']), ('shootingranges', 'experimental', 25))
            self.assertEqual(x['label'], 'Cheat unlocked: ' + x['cheat'])
        self.assertEqual({x['cheat']: x['medal'] for x in cheats}, {'Max Ammo': 'bronze', 'Infinite Ammo': 'silver', 'No Reload': 'gold'})
        # the other 59 cheats and their trackers as they were
        r0, r1 = C._cheat_records(fl.Save(b).text(C.SEC)), C._cheat_records(fl.Save(out).text(C.SEC))
        self.assertEqual({i for i in r1 if r1[i]['done']} - {i for i in r0 if r0[i]['done']}, set(TRACKER.values()))

    def test_written_twice_nothing_changes(self):
        out, _ = A.apply(cheat_save(0, NONE), LINE)
        self.assertEqual(A.apply(out, LINE), (out, []))

    def test_only_the_counters_at_25(self):
        b = cheat_save(0, NONE)
        out, _ = A.apply(b, dict(LINE, medals={c: 'bronze' for c in course_ids(25)}, experimental=True))
        st = synth.stats_of(out)
        self.assertEqual([st.value(COUNTER[u], 0, ST) for u in (MAX_AMMO, INFINITE_AMMO, NO_RELOAD)], [25, 0, 0])
        self.assertEqual(unlocked(out), {MAX_AMMO})
        out, _ = A.apply(b, dict(LINE, medals={c: 'silver' for c in course_ids(24)}, experimental=True))
        self.assertEqual(unlocked(out), set())             # 24 is not 25
        out, _ = A.apply(b, dict(LINE, medals={c: 'gold' for c in course_ids(25)}))
        self.assertEqual(unlocked(out), set(COUNTER))      # gold counts as silver and bronze too
        out, _ = A.apply(b, dict(LINE, courses=course_ids(30)))
        self.assertEqual(unlocked(out), set(COUNTER))

    def test_a_save_with_the_medals_but_not_the_cheats(self):
        """The #366 save: every course gold and the counters at 42 (Save Garage's gold before 1.60.0), the cheats
        locked. Complete on the line, or Apply again, unlocks them; nothing else changes."""
        b = gold_before_160(cheat_save(0, NONE))
        self.assertEqual(synth.stats_of(b).value('shootingrangegoldmedals', 0, ST), 42)
        self.assertEqual(unlocked(b), set())
        line = next(x for x in A.read(b)['lines'] if x['key'] == 'shootingranges')
        self.assertTrue(all(x['due'] for x in line['cheats']['items']))
        out, log = A.apply(b, LINE)
        self.assertEqual(unlocked(out), set(COUNTER))
        self.assertEqual([x['what'] for x in log], ['cheat'] * 3)
        self.assertEqual(fl.Save(out).text(fl.STATS), fl.Save(b).text(fl.STATS))
        # reapply.py offers the line again (Apply again on the page), and no longer once it is applied
        part, pick = reapply.choice('shootingranges', A.read(b)['lines'])
        self.assertEqual((part, pick['level']), ('activities2', {'shootingranges': 'full'}))
        self.assertEqual(reapply._changes(b, part, pick), 3)
        self.assertEqual(reapply._changes(out, part, pick), 0)
        after = next(x for x in A.read(out)['lines'] if x['key'] == 'shootingranges')['cheats']['items']
        self.assertEqual([(x['unlocked'], x['due']) for x in after], [(True, False)] * 3)

    def test_already_unlocked_is_left_alone(self):
        b = cheat_save(0, NONE, unlocked=set(COUNTER))
        out, log = A.apply(b, LINE)
        self.assertFalse([x for x in log if x.get('what') in ('cheat', 'range_cheats')])
        self.assertEqual(states(out), states(b))
        self.assertEqual(out, gold_before_160(b))

    def test_never_locked(self):
        b, _ = A.apply(cheat_save(0, NONE), LINE)
        out, log = A.apply(b, dict(LINE, medals={c: 'none' for c in course_ids(42)}, experimental=True))
        st = synth.stats_of(out)
        self.assertEqual([st.value(COUNTER[u], 0, ST) for u in COUNTER], [0, 0, 0])
        self.assertEqual(unlocked(out), set(COUNTER))
        self.assertFalse([x for x in log if x.get('what') == 'cheat'])

    def test_counter_level_unlocks_no_reload(self):
        out, _ = A.apply(cheat_save(0, NONE), {'lines': ['shootingranges'], 'level': 'counter'})
        self.assertEqual(unlocked(out), {NO_RELOAD})

    def test_other_lines_leave_the_cheats(self):
        b = gold_before_160(cheat_save(0, NONE))
        out, _ = A.apply(b, {'lines': ['racechallenges'], 'level': 'counter'})
        self.assertNotEqual(out, b)
        self.assertEqual(unlocked(out), set())

    def test_no_cheat_set_writes_the_line_alone(self):
        b = stats_save(0, NONE)                             # an empty challenges section
        out, log = A.apply(b, LINE)
        self.assertEqual(synth.stats_of(out).value('shootingrangegoldmedals', 0, ST), 42)
        self.assertFalse([x for x in log if x.get('what') in ('cheat', 'range_cheats')])
        line = next(x for x in A.read(out)['lines'] if x['key'] == 'shootingranges')
        self.assertIsNone(line['cheats']['problem'])

    def test_an_unknown_cheat_layout_is_skipped(self):
        b = cheat_save(0, NONE, layout=False)
        out, log = A.apply(b, LINE)
        self.assertEqual(synth.stats_of(out).value('shootingrangegoldmedals', 0, ST), 42)   # the line's write stands
        skip = [x for x in log if x.get('what') == 'range_cheats']
        self.assertEqual(len(skip), 1)
        self.assertEqual((skip[0]['skipped'], skip[0]['cheats']), ('cheats_layout', ['Max Ammo', 'Infinite Ammo', 'No Reload']))
        self.assertEqual(next(x for x in A.read(out)['lines'] if x['key'] == 'shootingranges')['cheats']['problem'], 'cheats_layout')

    def test_the_story_marker_is_not_touched(self):
        out, _ = A.apply(cheat_save(0, NONE), LINE)
        self.assertEqual(states(out)[cheatdata.STORY_MARKER], 0)


@unittest.skipUnless(os.path.exists(SARC0005) and os.path.exists(VIC), 'the game-written saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_the_trackers_watch_the_medal_counters(self):
        b = pathlib.Path(SARC0005).read_bytes()
        s = fl.Save(b)
        t, st = s.text(C.SEC), fl.Stats(s.text(fl.STATS))
        recs = C._cheat_records(t)
        for u, tr in TRACKER.items():
            r = recs[tr]
            self.assertFalse(r['done'])
            (_, _, key), = C._scores(t, *r['param'])
            self.assertEqual(key, (fl.joaat(COUNTER[u]), 0, fl.joaat(ST)))
            self.assertIn(b'"%s":%d' % (fl.key('score').encode(), st.value(COUNTER[u], 0, ST)), t[r['param'][0]:r['param'][1]])

    def test_the_100_save_has_them_and_is_left_alone(self):
        b = pathlib.Path(VIC).read_bytes()
        self.assertEqual(unlocked(b), set(COUNTER))
        out, log = A.apply(b, LINE)
        self.assertFalse([x for x in log if x.get('what') in ('cheat', 'range_cheats')])
        self.assertEqual(states(out), states(b))

    def test_gold_unlocks_them_in_a_game_written_save(self):
        b = pathlib.Path(SARC0005).read_bytes()
        self.assertEqual(unlocked(b), set())
        others = {u: s for u, s in states(b).items() if u not in COUNTER}
        out, log = A.apply(b, LINE)
        self.assertEqual(unlocked(out), set(COUNTER))
        self.assertEqual({u: s for u, s in states(out).items() if u not in COUNTER}, others)
        self.assertEqual(A.apply(out, LINE), (out, []))
        c = C.read_cheats(out)
        self.assertEqual({x['name'] for x in c['cheats'] if x['unlocked'] and x['trackerDone']} >= {'Max Ammo', 'Infinite Ammo', 'No Reload'}, True)

    def test_an_earlier_gold_is_offered_again(self):
        """Gold written the 1.59 way (no cheats), then Apply again: the cheats come."""
        b = pathlib.Path(SARC0005).read_bytes()
        keep = A._range_cheats
        A._range_cheats = lambda x: (x, [])
        try:
            old, _ = A.apply(b, LINE)
        finally:
            A._range_cheats = keep
        self.assertEqual(unlocked(old), set())
        again = reapply.check(old)
        self.assertIn('shootingranges', again)
        out, _ = A.apply(old, again['shootingranges']['choice'])
        self.assertEqual(unlocked(out), set(COUNTER))
        self.assertNotIn('shootingranges', reapply.check(out))


class Page(unittest.TestCase):
    EN = ['The range cheats come with the medals: Max Ammo at 25 bronze, Infinite Ammo at 25 silver and No Reload at 25 gold medals, unlocked the way the game unlocks them.',
          '{0} of {1} range cheats unlocked in this save.',
          'This save’s medals have earned more of them: Complete or Apply again unlocks them.',
          'Range cheats not unlocked: the save’s cheat list isn’t in the layout Save Garage knows']

    def test_on_the_ranges_control(self):
        self.assertIn("const RC_WITH = '%s';" % self.EN[0], JS)
        start = JS.index('  function rcNote(l) {')
        fn = JS[start:JS.index('\n  }\n', start)]
        self.assertIn("riskTag('experimental')", fn)             # Experimental, not tested on a PS5 yet
        self.assertIn('range cheats unlocked in this save.', fn)
        self.assertIn(self.EN[2], fn)
        self.assertIn("${l.key === 'shootingranges' ? rcNote(l) : ''}", JS)                # on the shooting ranges line
        start = JS.index('  function rangeCourses(s, l) {')
        self.assertIn('${esc(RC_WITH)}', JS[start:JS.index('\n  }\n', start)])     # and on the course picker
        self.assertIn(self.EN[3], (ROOT / 'engine' / 'activities2.py').read_text('utf-8'))

    def test_translated(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in self.EN:
                self.assertTrue(d.get(k), (f.name, k[:40]))
                self.assertNotIn('—', d[k], (f.name, k[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), (f.name, k[:40]))
                for name in ('Max Ammo', 'Infinite Ammo', 'No Reload'):
                    self.assertEqual(name in k, name in d[k], (f.name, name))


if __name__ == '__main__':
    unittest.main()
