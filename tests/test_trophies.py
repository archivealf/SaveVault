"""trophydata: the trophy list, and that every settable trophy maps only to edits Save Garage already has (a Completion
checklist line the UI can pick, the stunt edits, or the map reveal) - nothing invents a save write. Also checks the UI
and the data agree (the line keys the UI can pick, and the "can't set it here" reason kinds)."""
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))          # synth.py when run on its own

import unittest

import synth                                                              # noqa: E402  (sets up engine on sys.path)
import checklist                                                          # noqa: E402
import savedit                                                            # noqa: E402
import trophydata                                                         # noqa: E402
import featurelib as fl                                                   # noqa: E402

APP_JS = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text(encoding='utf-8')
ST = 'story000'


def _js_block(name):
    """The body of a `const <name> = { ... };` object in app.js."""
    m = re.search(r'const %s = \{' % re.escape(name), APP_JS)
    assert m, name
    i = m.end() - 1
    depth, j = 0, i
    while j < len(APP_JS):
        if APP_JS[j] == '{':
            depth += 1
        elif APP_JS[j] == '}':
            depth -= 1
            if depth == 0:
                break
        j += 1
    return APP_JS[i:j + 1]


# the line keys the UI's LINE_PICK can turn into a draft pick, and how (rob/coll/act/comp/feat/stunts)
LINE_PICK = dict(re.findall(r"(\w+):\s*\['(\w+)'", _js_block('LINE_PICK')))
# the reason kinds the UI has text for
UI_REASON_KEYS = set(re.findall(r"(\w+):\s*'", _js_block('TROPHY_REASON')))


def synth_save(counters=None, stunts=None):
    """A stats-only save with every checklist line's cached percentage and counter, plus the stunt totals; enough for
    checklist.read and savedit.stunts. counters: {line key: counter value}. stunts: unique stunt total."""
    counters = counters or {}
    rows = [('float', 'totalprogressmade', ln['qual'], ST, 0.0) for ln in checklist.LINES]
    rows.append(('float', 'totalprogressmade', 0, ST, 0.0))
    done = set()
    for ln in checklist.LINES:
        if ln['counter'] and ln['counter'] not in done:
            done.add(ln['counter'])
            b, q, o = ln['counter']
            rows.append(('int32', b, q, o, counters.get(ln['key'], 0)))
    if stunts is not None:
        rows.append(('int32', 'uniquestuntscompleted', 'totalstunts', ST, stunts))
        rows.append(('float', 'totalprogressmade', 'totalstunts', ST, 0.0))
    return synth.container([(fl.STATS, synth.stats_section(rows))])


class TrophyData(unittest.TestCase):
    def test_count_and_grades(self):
        ts = trophydata.TROPHIES
        self.assertEqual(len(ts), 55)
        grades = {}
        for t in ts:
            grades[t.grade] = grades.get(t.grade, 0) + 1
        self.assertEqual(grades, {'platinum': 1, 'gold': 2, 'silver': 6, 'bronze': 46})

    def test_ids_unique(self):
        ids = [t.id for t in trophydata.TROPHIES]
        self.assertEqual(len(ids), len(set(ids)))

    def test_settable_split(self):
        settable = [t for t in trophydata.TROPHIES if t.back]
        notset = [t for t in trophydata.TROPHIES if not t.back]
        self.assertEqual(len(settable), 12)
        self.assertEqual(len(notset), 43)

    def test_every_settable_uses_an_existing_primitive(self):
        """A settable trophy maps only to: a checklist line the module layer can complete AND the UI can pick, the
        stunt edits, or the map reveal. Nothing else - so nothing invents a new save write."""
        for t in trophydata.TROPHIES:
            if not t.back:
                continue
            kind = t.back[0]
            self.assertIn(kind, ('line', 'stunts', 'fog', 'levels'), t.id)
            if kind == 'line':
                key = t.back[1]
                # a real checklist line, completable by a feature module (grade a/done/partial with a module)
                self.assertIn(key, checklist.BY_KEY, t.id)
                ln = checklist.BY_KEY[key]
                self.assertIn(ln['grade'], ('a', 'done', 'partial'), (t.id, key, ln['grade']))
                self.assertTrue(ln['module'], (t.id, key))
                # and the UI can turn it into a draft pick (setLine handles rob/coll/act/comp/feat)
                self.assertIn(key, LINE_PICK, (t.id, key))
                self.assertIn(LINE_PICK[key], ('rob', 'coll', 'act', 'comp', 'feat'), (t.id, key, LINE_PICK[key]))
            elif kind == 'stunts':
                self.assertTrue(savedit.STUNT_GROUPS)                  # the stunt edits exist
            elif kind == 'fog':
                __import__('fog')                                     # the map-reveal module exists
            elif kind == 'levels':
                self.assertIn(t.back[1], __import__('levels').LEVEL_MAX)   # a level the World tab can set
                self.assertLessEqual(t.back[2], __import__('levels').LEVEL_MAX[t.back[1]])

    def test_plan_vocabulary(self):
        """plan_for speaks only lines / stunts / fog / levels, and a settable trophy has exactly one lever."""
        for t in trophydata.TROPHIES:
            plan = trophydata.plan_for(t)
            if not t.back:
                self.assertIsNone(plan, t.id)
                continue
            self.assertEqual(set(plan), {'lines', 'stunts', 'fog', 'levels'}, t.id)
            levers = (1 if plan['lines'] else 0) + (1 if plan['stunts'] else 0) + (1 if plan['fog'] else 0) + (1 if plan['levels'] else 0)
            self.assertEqual(levers, 1, (t.id, plan))
            if plan['lines']:
                self.assertEqual(len(plan['lines']), 1, t.id)          # each settable trophy backs one line

    def test_reasons_are_known_kinds(self):
        for t in trophydata.TROPHIES:
            if t.back:
                self.assertIsNone(t.reason, t.id)
            else:
                self.assertIn(t.reason, trophydata.REASONS, t.id)

    def test_ui_reason_text_matches_reason_kinds(self):
        """The UI has a reason text for exactly the kinds trophydata uses (no missing or stray text)."""
        self.assertEqual(set(trophydata.REASONS), UI_REASON_KEYS)

    def test_no_write_helpers(self):
        """The module only reads and describes; it never applies a save edit of its own."""
        for name in ('apply', 'patch', 'write', 'build', 'edit', 'set'):
            self.assertFalse(hasattr(trophydata, name), name)

    def test_read_shape_on_synth(self):
        out = trophydata.read(synth_save())
        self.assertEqual(out['summary']['total'], 55)
        self.assertEqual(out['summary']['settable'], 12)
        self.assertEqual(out['summary']['byGrade'], {'platinum': 1, 'gold': 2, 'silver': 6, 'bronze': 46})
        self.assertEqual(len(out['trophies']), 55)
        for r in out['trophies']:
            self.assertIn('name', r)
            self.assertIn('req', r)
            self.assertEqual(r['settable'], r['plan'] is not None)
            if r['settable']:
                self.assertIn(r['state'], ('done', 'partial', 'none', 'unknown'), r['id'])

    def test_line_state_tracks_the_counter(self):
        """A line-backed trophy reads 'none' at zero and 'done' once its counter passes the trophy's threshold."""
        base = {r['id']: r for r in trophydata.read(synth_save())['trophies']}
        self.assertEqual(base['one_last_thing']['state'], 'none')      # 50 challenges, counter 0
        hi = {r['id']: r for r in trophydata.read(synth_save(counters={'challenges': 99, 'vaults': 8}))['trophies']}
        self.assertEqual(hi['one_last_thing']['state'], 'done')
        self.assertEqual(hi['maximum_withdrawal']['state'], 'done')    # 5 vaults, counter 8

    def test_card_sets_are_not_offered(self):
        """GitHub #121 (PS5): every card marked found, and Don't Touch My Deck stayed at 0 of 3; the game counts sets
        completed from the card items, which the cards edit can't give. So the trophy is not settable."""
        out = {r['id']: r for r in trophydata.read(synth_save())['trophies']}
        self.assertFalse(out['dont_touch_my_deck']['settable'])
        self.assertIsNone(out['dont_touch_my_deck']['plan'])
        self.assertEqual(out['dont_touch_my_deck']['reason'], 'cards')
        self.assertFalse(any(t.back and t.back[0] == 'line' and t.back[1] == 'cardsets' for t in trophydata.TROPHIES))

    def test_not_settable_have_no_live_state_write(self):
        """Story / one-off trophies carry a reason and no plan, so the UI can't offer a set button for them."""
        out = {r['id']: r for r in trophydata.read(synth_save())['trophies']}
        self.assertIsNone(out['paradise_lost']['plan'])
        self.assertEqual(out['paradise_lost']['reason'], 'story')
        self.assertIsNone(out['vice_got_a_price']['plan'])
        self.assertEqual(out['vice_got_a_price']['reason'], 'platinum')


# An optional check against a real decrypted save, when SAVEGARAGE_REAL_SAVE points at one (kept out of the repo).
REAL = os.environ.get('SAVEGARAGE_REAL_SAVE')


@unittest.skipUnless(REAL and os.path.isfile(REAL), 'set SAVEGARAGE_REAL_SAVE to a decrypted save to run this')
class TrophyDataRealSave(unittest.TestCase):
    def test_read_a_real_save(self):
        out = trophydata.read(open(REAL, 'rb').read())
        self.assertEqual(out['summary']['total'], 55)
        self.assertEqual(out['summary']['settable'], 12)
        # the stunt and map trophies read a real value on a real save (not 'unknown')
        by = {r['id']: r for r in out['trophies']}
        self.assertIn(by['cunning_stunts']['state'], ('none', 'partial', 'done'))
        self.assertIn(by['the_goodtime_state']['state'], ('none', 'partial', 'done'))
        self.assertIsNotNone(by['the_goodtime_state']['detail'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
