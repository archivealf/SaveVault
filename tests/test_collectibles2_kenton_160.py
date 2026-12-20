"""1.60.0 collectibles2: Kenton's treasures wait for his missions (KENTON'S MISSIONS; Discord, .trepidation: marked found,
his mission got stuck) with an undo of a sweep of them, and the 12 books and comics the game writes as (1, 5) (BOOKS AND
COMICS; Discord, red.john666: 25 of 30).

Synthetic saves (the Kenton tests' tables), and copies in memory of saves on the development machine where they are
(skipped elsewhere): the owner's save swept by Save Garage, a player's save swept by another tool, the owner's
game-written hunt, and saves/SARC0001 (the hunt and both missions played). Nothing from a save is kept here."""
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import checklist
import collectibles2 as K
import featurelib as fl
import test_collectibles2_kenton as base

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOME = '/home/helm/projects/gta-6-save/'
SG_SWEPT = HOME + 'save-garage/data/consoles/C0151B94DE35/sessions/20261201-234123/dec/sdimg_SAVEDATASARC0006/SARC0006'
TOOL_SWEPT = HOME + 'research_scratch/discord_saves/outfit_issue/SARC0000'
OWN_HUNT = HOME + 'research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0007/SARC0007'
BOTH_PLAYED = HOME + 'saves/SARC0001'
RIVAL = dict((m, h) for m, h, _ in K.KENTON_MISSIONS)['rival']
EXP = {'categories': ['kenton'], 'experimental': ['kenton']}
BACK = {'categories': [], 'repair': ['kenton_back'], 'experimental': ['kentonback']}
SWEEP_T = 1796000000
SWEPT = {k: (SWEEP_T, K.RETURNED) for k in K.KENTON_TREASURES}               # Save Garage's sweep: one time, state 7
OCIO_PLAYED = dict(zip(K.DOUBLOONS_OCIO, [(1795600000, 5, 3, 0)] * 3))         # Island Dreams' three pickups
OCIO_SWEPT = {K.DOUBLOONS_OCIO[3]: (SWEEP_T, 5, 1, 0)}


def load(p):
    with open(p, 'rb') as f:
        return f.read()                         # a copy in memory: the file is never written


def cat(b, key):
    return next(c for c in K.read(b)['categories'] if c['key'] == key)


def entries(b, table, keys):
    tabs = K._tables(fl.Save(b).text(K.SEC))
    return [K._entry(tabs, table, tabs[table]['pos'][k][0]) for k in keys]


def kenton_pct(b):
    return synth.stats_of(b).value('totalprogressmade', checklist.BY_KEY['kenton']['qual'])


class Gate(unittest.TestCase):
    def test_mission_ids(self):
        self.assertEqual([(m, h) for m, h, _ in K.KENTON_MISSIONS],
                         [('rival', fl.joaat('csc_trh_rival')), ('plane', fl.joaat('csc_trh_plane'))])

    def test_held_until_both_missions(self):
        for recs, waiting in (((), ['rival', 'plane']), ((RIVAL,), ['plane']), (base.KENTON_DONE, [])):
            k = cat(base.save(records=recs), 'kenton')
            self.assertEqual(k['kentonGate']['waitingFor'], waiting, recs)
            self.assertEqual(k['blocked'], 'kenton_missions' if waiting else None)

    def test_records_unreadable_stay_held(self):
        k = cat(base.save(), 'kenton')                                   # no ScriptGameCompletion section
        self.assertEqual((k['kentonGate']['waitingFor'], k['blocked']), (['records'], 'kenton_missions'))

    def test_named_pick_is_refused_and_nothing_written(self):
        b = base.save(records=(RIVAL,))
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(b, EXP)
        self.assertEqual(str(e.exception), 'kenton_missions')

    def test_everything_leaves_it_out(self):
        b = base.save(records=())
        out, log = K.apply(b, {'categories': ['everything'], 'card_items': 'skip', 'watch_items': 'skip'})
        self.assertTrue(all(e == (0, 0) for e in entries(out, 'U', K.KENTON_TREASURES)))
        self.assertEqual(synth.stats_of(out).value(*K.KENTON_SETS), 0)
        held = next(x for x in log if x.get('what') == 'kenton_left_out')
        self.assertEqual((held['code'], held['waitingFor']), ('kenton_missions', ['rival', 'plane']))

    def test_offered_once_both_are_done(self):
        out, _ = K.apply(base.save(records=base.KENTON_DONE), EXP)
        self.assertTrue(all(e[1] == K.RETURNED for e in entries(out, 'U', K.KENTON_TREASURES)))
        self.assertEqual(kenton_pct(out), 100.0)


class Undo(unittest.TestCase):
    def swept(self, records=(), **kw):
        return base.save(sets=6, kenton_pct=100.0, unique=SWEPT, infinite={**OCIO_PLAYED, **OCIO_SWEPT}, records=records, **kw)

    def test_read_offers_it_while_the_missions_wait(self):
        r = K.read(self.swept())['repairs']['kentonBack']
        self.assertEqual((r['treasures'], len(r['swept']), r['waitingFor']), (30, 31, ['rival', 'plane']))
        self.assertEqual(K.read(self.swept(records=base.KENTON_DONE))['repairs']['kentonBack']['swept'], [])

    def test_puts_back_the_sweep_and_the_counter(self):
        out, log = K.apply(self.swept(), BACK)
        self.assertTrue(all(e == (0, 0) for e in entries(out, 'U', K.KENTON_TREASURES)))
        self.assertEqual(entries(out, 'I', K.DOUBLOONS_OCIO), [(1795600000, 5, 3, 0)] * 3 + [(0, 0, 0, 0)])
        st = synth.stats_of(out)
        self.assertEqual((st.value(*K.KENTON_SETS), kenton_pct(out)), (0, 0.0))     # 9 doubloons, no treasure: no set
        x = next(x for x in log if x.get('what') == 'kenton_back')
        self.assertEqual((x['treasures'], x['ocioPickups'], x['counter'], x['experimental']), (30, 1, [6, 0], True))
        self.assertEqual(K.read(out)['repairs']['kentonBack']['swept'], [])
        again, _ = K.apply(out, BACK)
        self.assertEqual(entries(again, 'U', K.KENTON_TREASURES), entries(out, 'U', K.KENTON_TREASURES))

    def test_a_played_ocio_set_keeps_its_count(self):
        ocio = dict(zip(K.DOUBLOONS_OCIO, [(1795600000, 5, 3, 0)] * 3 + [(1795600100, 5, 1, 0)]))
        b = base.save(sets=1, kenton_pct=100.0, unique=SWEPT, infinite=ocio, records=())     # another tool's line at 100
        out, _ = K.apply(b, BACK)
        self.assertEqual(entries(out, 'I', K.DOUBLOONS_OCIO), list(ocio.values()))
        self.assertEqual((synth.stats_of(out).value(*K.KENTON_SETS), kenton_pct(out)), (1, fl.pct32(1, 5)))

    def test_other_tools_sweeps(self):
        burst = {k: (1795833765 + 4 * n, K.RETURNED) for n, k in enumerate(K.KENTON_TREASURES)}    # 30 in 2 minutes
        one = {k: (1, K.DONE) for k in K.KENTON_TREASURES}
        for unique in (burst, one):
            out, _ = K.apply(base.save(unique=unique, records=()), BACK)
            self.assertTrue(all(e == (0, 0) for e in entries(out, 'U', K.KENTON_TREASURES)))

    def test_treasures_brought_back_in_play_stay(self):
        dives = {k: (1795601973 + 431 * n, K.RETURNED) for n, k in enumerate(K.KENTON_TREASURES)}   # 30 over 3.6 hours
        b = base.save(sets=6, unique=dives, infinite=OCIO_PLAYED, records=())
        self.assertEqual(K.read(b)['repairs']['kentonBack']['swept'], [])
        out, log = K.apply(b, BACK)
        self.assertEqual(entries(out, 'U', K.KENTON_TREASURES), list(dives.values()))
        self.assertEqual(synth.stats_of(out).value(*K.KENTON_SETS), 6)

    def test_nothing_once_the_missions_are_done(self):
        b = self.swept(records=base.KENTON_DONE)
        out, log = K.apply(b, BACK)
        self.assertEqual(entries(out, 'U', K.KENTON_TREASURES), entries(b, 'U', K.KENTON_TREASURES))
        self.assertEqual((synth.stats_of(out).value(*K.KENTON_SETS), kenton_pct(out)), (6, 100.0))
        self.assertEqual(next(x for x in log if x.get('what') == 'kenton_back')['reset'], [])

    def test_needs_its_opt_in_and_not_with_the_pick(self):
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(self.swept(), {'categories': [], 'repair': ['kenton_back']})
        self.assertEqual(str(e.exception), 'unproven_format')
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(self.swept(), {'categories': ['kenton'], 'repair': ['kenton_back'], 'experimental': ['kenton', 'kentonback']})
        self.assertEqual(str(e.exception), 'bad_request')


class Books(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(len(set(K.MAGAZINE_BOOKS)), 12)
        self.assertEqual(len(K.MAGAZINE_UNNAMED), 13)
        self.assertFalse(set(K.MAGAZINE_BOOKS) & set(K._unnamed_unique(K._tables(fl.Save(base.save()).text(K.SEC)))))

    def test_read_says_what_cant_be_marked(self):
        m = cat(base.save(), 'magazines')
        self.assertEqual((m['entries'], m['identified'], m['gameTotal'], m['needed'], m['notIdentified']), (24, 31, 34, 30, 3))

    def test_written_in_the_magazine_shape(self):
        out, log = K.apply(base.save(), {'categories': ['magazines']})
        self.assertEqual(set(entries(out, 'U', K.MAGAZINE_BOOKS)), {(1, K.DONE)})
        self.assertEqual(next(x for x in log if x.get('what') == 'magazines')['marked'], 24)
        st = synth.stats_of(out)
        self.assertAlmostEqual(st.value('totalprogressmade', 'booksandmagazines'), fl.pct32(24, 30), places=4)
        out2, _ = K.apply(base.save(), {'categories': ['magazines', 'bookswaps'], 'experimental': ['bookswaps']})
        self.assertEqual(synth.stats_of(out2).value('totalprogressmade', 'booksandmagazines'), 100.0)


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_held_line_and_undo_are_drawn(self):
        self.assertIn("if (code === 'kenton_missions') return kentonProblem(file);", self.JS)
        self.assertIn('save_kenton_missions:', self.JS)
        self.assertIn('data-value="kenton_back"', self.JS)
        self.assertIn("repair.includes('kenton_back') ? ['kentonback'] : []", self.JS)
        self.assertIn("'magstylesback', 'kentonback'].includes(x)", self.JS)
        self.assertIn('${l.grade === \'partial\' ? `<small>${esc(linePartial(s.file, l.key))}</small>` : \'\'}', self.JS)

    def test_strings_in_every_language(self):
        import json
        keys = ('Undo a sweep of Kenton’s treasures', 'Put the treasures back',
                '{0} of the game’s {1} aren’t identified yet (books or comics), so they can’t be marked here. The line still '
                'reaches {2} with the book swaps under Experimental, or with ones you found in the game.')
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in keys:
                self.assertIn(k, d, f.name)
                self.assertNotRegex(d[k], '[–—]')
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), f.name)


@unittest.skipUnless(all(os.path.exists(p) for p in (SG_SWEPT, TOOL_SWEPT, OWN_HUNT, BOTH_PLAYED)), 'saves of the development machine')
class RealSaves(unittest.TestCase):
    def test_swept_saves_are_held_and_put_back(self):
        for p, counter in ((SG_SWEPT, [6, 0]), (TOOL_SWEPT, [0, 0])):
            b = load(p)
            self.assertEqual(cat(b, 'kenton')['blocked'], 'kenton_missions')
            out, log = K.apply(b, BACK)
            x = next(x for x in log if x.get('what') == 'kenton_back')
            self.assertEqual((x['treasures'], x['counter']), (30, counter), p)
            self.assertTrue(all(e == (0, 0) for e in entries(out, 'U', K.KENTON_TREASURES)))
            self.assertEqual(kenton_pct(out), 0.0)

    def test_the_hunt_in_play_is_never_swept(self):
        for p in (OWN_HUNT, BOTH_PLAYED):
            tabs = K._tables(fl.Save(load(p)).text(K.SEC))
            self.assertEqual(K._kenton_swept(tabs, K._stamps(tabs)), [], p)
        self.assertEqual(cat(load(OWN_HUNT), 'kenton')['kentonGate']['waitingFor'], ['plane'])
        self.assertIsNone(cat(load(BOTH_PLAYED), 'kenton')['blocked'])

    def test_books_follow_the_line(self):
        m = cat(load(BOTH_PLAYED), 'magazines')                      # 11 magazines, 3 book swaps and 12 books or comics
        self.assertEqual((m['found'], m['line']['value']), (23, 26))


if __name__ == '__main__':
    unittest.main()
