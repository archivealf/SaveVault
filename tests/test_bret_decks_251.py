"""Bret's target decks (GitHub issue #251, reporter-confirmed on a PS5): the game's progress menu reads the unqualified
Total counter <a49f352b> (no qualifier, story000), not Bret's per-contact row <a49f352b>.cs_bret_vogel. 1.56.0 raised
the Total only where it equalled the per-contact row, so a save at 4/15 read 15/15 in Save Garage and stayed 4/15 in
the game. The write now raises both to 15, never lowering either; the readout (activities2 and the checklist) counts
the Total; Apply again (reapply.py) offers the line on a save the old write left with the percent at 100 and the Total
below 15.
"""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import activities2 as A
import challenges
import checklist
import featurelib as fl
import reapply
import savedit

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')
BOTH = '{0} of {1} in the progress menu, {2} of {3} on Bret’s contact page.'
ST = 'story000'
TP = 'totalprogressmade'
PICK = {'lines': ['bret'], 'level': {'bret': 'counter'}, 'unverified_ok': True}     # the page's pick (actPick)


def save(total, contact, pct=None, sold=0):
    """A save with every activity line at 0, Bret's Total and per-contact counters and the line's percent (by default
    the one the game keeps for the Total)."""
    rows = []
    for key, _, (base, qual, owner), percent, _, _ in A.LINES:
        if key != 'bret':
            rows += [('u32', base, qual, owner, 0), ('float', TP, percent, ST, 0.0)]
    rows += [('u32', A.B_DECKS, 0, ST, total), ('u32', A.B_DECKS, A.BRET, ST, contact),
             ('float', TP, A.B_DECKS, ST, fl.pct32(total, 15) if pct is None else pct),
             ('u32', 'uniquehuntinganimalssold', 0, ST, 0), ('u32', 'huntinganimalssold', A.BRET, ST, sold),
             ('float', TP, 0, ST, 0.0)]
    return synth.container([(fl.STATS, synth.stats_section(rows)), (challenges.SEC, synth.empty_challenges())])


def counters(b):
    st = synth.stats_of(b)
    return st.value(A.B_DECKS), st.value(A.B_DECKS, A.BRET), st.value(TP, A.B_DECKS)


def bret(b):
    return next(x for x in A.read(b)['lines'] if x['key'] == 'bret')


def checklist_bret(b):
    return next(x for x in checklist.read(b, items=False)['lines'] if x['key'] == 'bret')


# what Save Garage 1.56.0 left in the reporter's save: the contact page and the percent at 15/15, the Total at 5 (4 when
# it was written, one more deck turned in in the game since)
OLD_WRITE = dict(total=5, contact=15, pct=100.0)


class Read(unittest.TestCase):
    def test_the_total_is_what_the_line_reads(self):
        x = bret(save(**OLD_WRITE))
        self.assertEqual((x['counter'], x['shown'], x['done'], x['of']), (5, 5, 5, 15))   # 5/15, as the game shows
        self.assertEqual((x['contact'], x['storyWide']), (15, 5))
        self.assertFalse(x['consistent'])
        self.assertFalse(x['percentConsistent'])                       # the percent says 15/15, the Total 5/15

    def test_checklist_reads_the_total(self):
        ln = checklist_bret(save(**OLD_WRITE))
        self.assertEqual((ln['value'], ln['shown'], ln['of']), (5, 5, 15))
        self.assertEqual(ln['counterRow'], 'a49f352b.-/story000')
        self.assertFalse(ln['counterMatchesPercent'])
        self.assertEqual(checklist.BY_KEY['bret']['counter'], (0xa49f352b, 0, ST))

    def test_game_written_counters_agree(self):
        x = bret(save(4, 4))
        self.assertEqual((x['counter'], x['contact']), (4, 4))
        self.assertTrue(x['consistent'])
        self.assertTrue(x['percentConsistent'])

    def test_items_check_counts_the_total(self):
        b = save(**OLD_WRITE, sold=15)                                 # 5 decks need 15 animals sold to Bret
        ck = checklist.read(b)
        ln = next(x for x in ck['lines'] if x['key'] == 'bret')
        self.assertTrue(ln['itemsAgree'])
        self.assertEqual(ln['itemsDetail'], {'decks': 5, 'contactPage': 15, 'animalsSoldToBret': 15})


class Write(unittest.TestCase):
    def test_old_write_gets_the_total(self):
        out, log = A.apply(save(**OLD_WRITE), PICK)
        self.assertEqual(counters(out), (15, 15, 100.0))
        self.assertEqual([(x['line'], x['added'], x['counter']) for x in log if x['what'] == 'line'], [('bret', 10, 15)])
        x = bret(out)
        self.assertEqual((x['counter'], x['contact']), (15, 15))
        self.assertTrue(x['consistent'] and x['percentConsistent'])
        self.assertEqual(checklist_bret(out)['value'], 15)

    def test_both_at_four_get_fifteen(self):
        out, _ = A.apply(save(4, 4), PICK)
        self.assertEqual(counters(out), (15, 15, 100.0))

    def test_total_above_the_contact_row(self):
        """The reporter's save before 1.56.0 wrote it: the two rows differ, the Total is still raised."""
        out, _ = A.apply(save(4, 0), PICK)
        self.assertEqual(counters(out), (15, 15, 100.0))

    def test_never_lowered(self):
        out, _ = A.apply(save(17, 3), PICK)
        self.assertEqual(counters(out), (17, 15, 100.0))
        out, _ = A.apply(save(2, 20), PICK)
        self.assertEqual(counters(out), (15, 20, 100.0))

    def test_percent_follows_the_total(self):
        out, _ = A.apply(save(15, 0, pct=0.0), PICK)                   # the Total full, the percent not: only it moves
        self.assertEqual(counters(out), (15, 15, 100.0))

    def test_done_save_is_left_as_it_is(self):
        b = save(15, 15)
        self.assertEqual(A.apply(b, PICK), (b, []))

    def test_through_the_completion_tab(self):
        out = savedit.apply(save(**OLD_WRITE), {'completion': {'activities2': PICK}})[0]
        self.assertEqual(counters(out), (15, 15, 100.0))

    def test_still_needs_unverified_ok(self):
        with self.assertRaises(fl.FeatureError):
            A.apply(save(4, 4), dict(PICK, unverified_ok=False))


class ApplyAgain(unittest.TestCase):
    def test_old_write_is_offered_again(self):
        b = save(**OLD_WRITE)
        self.assertTrue(checklist_bret(b)['done'])                     # the percent reads done: the page showed Done
        found = reapply.check(b)
        self.assertEqual(found['bret']['part'], 'activities2')
        self.assertEqual(found['bret']['choice'], PICK)
        out = savedit.apply(b, {'completion': {'activities2': found['bret']['choice']}})[0]
        self.assertEqual(counters(out), (15, 15, 100.0))
        self.assertNotIn('bret', reapply.check(out))                   # and then it is up to date

    def test_game_completed_save_is_not_offered(self):
        self.assertNotIn('bret', reapply.check(save(15, 15)))

    def test_open_line_is_not_offered(self):
        self.assertNotIn('bret', reapply.check(save(4, 4)))           # not done: the page's own Complete picks it

    def test_choice_is_the_page_pick(self):
        self.assertEqual(reapply.choice('bret', [{'key': 'bret', 'confidence': 'counter_only'}]), ('activities2', PICK))


class Page(unittest.TestCase):
    def test_both_counters_shown_where_they_differ(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("l.key === 'bret' && l.contact != null && l.contact !== l.counter", js)
        self.assertIn('in the progress menu, ${nf.format(l.contact)} of ${nf.format(l.of)} on Bret’s contact page.', js)

    def test_translated_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for key in (BOTH, BOTH + ' Sets the count only: deck progress isn’t in the save.'):
                self.assertIn(key, d, code)
                self.assertNotIn('\u2014', d[key], code)
                self.assertEqual(sorted(d[key].count('{%d}' % i) for i in range(4)), [1, 1, 1, 1], code)


if __name__ == '__main__':
    unittest.main()
