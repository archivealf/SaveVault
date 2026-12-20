"""1.52.0 (Discord, aliamin2006, Save Garage 1.50.0, PS5): the Completion tab's WAiNK pick marked all 146 keys of the
scan family found on a save where Wyman's Classic Car Collection waited on the '70 Riata's parts; the wrecks went and
the chain never moved again, so the family was held back (collectibles2 THE SCAN FAMILY AND THE MISSIONS).
1.56.0 (GitHub #240, Paoaoaoaoao): the gate is split per category (collectibles2 GATE_NEEDS). Wyman's Classic Car
Collection is Ultimate Edition content, and the 15 shells it watches are pinned to the unnamed keys, never the 146
family, so requiring the five cars for WAiNK and underwater blocked every Standard Edition save forever. The 146
family (scantargets: underwater + WAiNK) now waits for the story alone; the unnamed keys ('unidentified') keep both
the story and the five Wyman cars."""
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import checklist
import collectibles2 as K
import featurelib as fl
import test_collectibles2_kenton as base

EXP = {'experimental': ['scantargets']}
ALL5 = {k: (1795833664, K.DONE) for k in K.WYMAN.values()}
TRANSGRESSOR_ONLY = {K.WYMAN['transgressor']: (1795833664, K.DONE)}     # the report: first car paid and collected


def entries(b, keys):
    tabs = K._tables(fl.Save(b).text(K.SEC))
    return [K._entry(tabs, 'U', tabs['U']['pos'][k][0]) for k in keys]


def pct(b, line):
    return synth.stats_of(b).value('totalprogressmade', checklist.BY_KEY[line]['qual'])


def cat(b, key):
    return next(c for c in K.read(b)['categories'] if c['key'] == key)


class Gate(unittest.TestCase):
    def test_standard_save_is_not_blocked_from_the_family_240(self):
        # GitHub #240: Wyman's cars are Ultimate Edition only, so a Standard Edition save (no Wyman car can ever be
        # collected) must not be held out of WAiNK and underwater once the story is complete.
        for src in (base.save(story_pct=100.0),                         # no Wyman entries at all
                    base.save(unique=TRANSGRESSOR_ONLY, story_pct=100.0)):  # the chain only part-way
            g = cat(src, 'scantargets')
            self.assertEqual((g['blocked'], g['scanGate']['waitingFor']), (None, []), g['scanGate'])
            self.assertTrue(g['scanGate']['open'])
            for name in ('waink', 'underwater', 'scantargets'):
                out, _ = K.apply(src, {'categories': [name], 'experimental': [name]})
                self.assertTrue(all(e[1] == K.DONE for e in entries(out, K.SCAN146)), name)
                self.assertEqual(entries(out, K.WYMAN.values()),        # the five cars are left exactly as they were
                                 entries(src, K.WYMAN.values()), name)
            # the unnamed keys still wait for the Wyman cars (the shells live among them)
            self.assertEqual(cat(src, 'unidentified')['scanGate']['waitingFor'], ['wyman'])
            with self.assertRaises(fl.FeatureError) as e:
                K.apply(src, {'categories': ['playlists'], 'experimental': ['playlists']})
            self.assertEqual(str(e.exception), 'mission_scans')

    def test_story_not_complete_is_refused(self):
        src = base.save(unique=ALL5, story_pct=72.0)
        with self.assertRaises(fl.FeatureError):
            K.apply(src, {'categories': ['waink'], **EXP})
        self.assertEqual(cat(src, 'scantargets')['scanGate']['waitingFor'], ['story'])

    def test_the_family_waits_for_the_story_alone(self):
        self.assertEqual(cat(base.save(), 'scantargets')['scanGate']['waitingFor'], ['story'])
        self.assertEqual(cat(base.save(), 'unidentified')['scanGate']['waitingFor'], ['story', 'wyman'])

    def test_every_line_of_the_family_says_why(self):
        src = base.save()                                               # story 0%: the family waits for the story
        for key in ('scantargets', 'waink', 'underwater'):
            self.assertEqual(cat(src, key)['blocked'], 'mission_scans', key)

    def test_everything_sweeps_the_family_once_the_story_is_done(self):
        src = base.save(unique=TRANSGRESSOR_ONLY, story_pct=100.0)
        out, log = K.apply(src, {'categories': ['everything'], 'card_items': 'skip', 'watch_items': 'skip'})
        self.assertTrue(all(e[1] == K.DONE for e in entries(out, K.SCAN146)))   # the 146 family is written now
        self.assertEqual((pct(out, 'waink'), pct(out, 'underwater')), (100.0, 100.0))
        self.assertFalse([x for x in log if x.get('what') == 'scantargets_left_out'])
        # the unnamed keys are still left out (they wait for the Wyman cars)
        self.assertEqual([x for x in log if x.get('what') == 'unidentified_left_out'],
                         [{'what': 'unidentified_left_out', 'code': 'mission_scans', 'waitingFor': ['wyman']}])
        self.assertEqual(entries(out, K.WYMAN.values()), [TRANSGRESSOR_ONLY.get(k, (0, 0)) for k in K.WYMAN.values()])

    def test_open_once_the_story_is_done(self):
        src = base.save(unique=ALL5, story_pct=100.0)
        self.assertIsNone(cat(src, 'scantargets')['blocked'])
        self.assertTrue(cat(src, 'scantargets')['scanGate']['open'])
        out, _ = K.apply(src, {'categories': ['waink'], **EXP})
        self.assertTrue(all(e[1] == K.DONE for e in entries(out, K.SCAN146)))
        self.assertEqual(entries(out, K.WYMAN.values()), list(ALL5.values()))

    def test_a_returned_state_counts_as_collected(self):
        src = base.save(unique={k: (1795336115, K.RETURNED) for k in K.WYMAN.values()}, story_pct=100.0)
        self.assertTrue(cat(src, 'scantargets')['scanGate']['open'])

    def test_wyman_keys(self):
        self.assertEqual({c: fl.hexid(k) for c, k in K.WYMAN.items()},
                         {'kitcar': '5e4079bb', 'mamba': 'cc5a1921', 'riata': 'd2ab4b7d', 'transgressor': '252dbd4a',
                          'deviant': '64cc6f26'})
        self.assertFalse(set(K.WYMAN.values()) & set(K.SCAN146))


class UnnamedKeys(unittest.TestCase):
    """1.53.0: the reporter's stuck save shows the sweep also marked 100 of the 112 unnamed keys, where the Transgressor
    shells are (WYMAN_SHELLS); they have the same gate."""
    def test_named_picks_are_refused(self):
        src = base.save(unique=TRANSGRESSOR_ONLY, story_pct=64.35)
        for name in ('unidentified', 'playlists', 'flamingoplaylists'):
            with self.assertRaises(fl.FeatureError, msg=name) as e:
                K.apply(src, {'categories': [name], 'experimental': [name]})
            self.assertEqual(str(e.exception), 'mission_scans')
        for key in ('unidentified', 'playlists'):
            self.assertEqual(cat(src, key)['blocked'], 'mission_scans', key)

    def test_flamingos_alone_are_still_offered(self):
        src = base.save(unique=TRANSGRESSOR_ONLY, story_pct=64.35)
        out, _ = K.apply(src, {'categories': ['flamingos'], 'experimental': ['flamingos']})
        self.assertTrue(all(e[1] == K.DONE for e in entries(out, K.FLAMINGOS.values())))
        self.assertIsNone(cat(src, 'flamingos').get('blocked'))

    def test_everything_leaves_the_unnamed_keys_out(self):
        src = base.save(unique=TRANSGRESSOR_ONLY, story_pct=64.35)
        tabs = K._tables(fl.Save(src).text(K.SEC))
        unnamed = K._unnamed_unique(tabs)
        out, log = K.apply(src, {'categories': ['everything'], 'card_items': 'skip', 'watch_items': 'skip'})
        self.assertTrue(all(e == (0, 0) for e in entries(out, unnamed)))
        self.assertEqual({x['what'] for x in log if x.get('code') == 'mission_scans'},
                         {'scantargets_left_out', 'unidentified_left_out'})
        self.assertEqual((pct(out, 'flamingos_or_playlists_1'), pct(out, 'flamingos_or_playlists_2')), (0.0, 0.0))

    def test_open_once_the_chain_and_the_story_are_done(self):
        out, _ = K.apply(base.save(unique=ALL5, story_pct=100.0), {'categories': ['playlists'], 'experimental': ['playlists']})
        tabs = K._tables(fl.Save(out).text(K.SEC))
        self.assertTrue(all(e[1] == K.DONE for e in entries(out, K._unnamed_unique(tabs))))

    def test_transgressor_shells_are_read_and_never_unidentified(self):
        # 1.55.0: the 15 shell keys are pinned from the game files (WYMAN'S SHELLS): named, so never in 'unidentified'
        shells = K.WYMAN_SHELLS['transgressor']
        known = K._known_sets()[0]
        self.assertTrue(set(K.WYMAN_SHELLS_ALL) <= known)
        found = {k: (1796000000 + n, K.DONE) for n, k in enumerate(shells)}
        src = base.save(unique={**TRANSGRESSOR_ONLY, **found}, story_pct=64.35)
        self.assertEqual(cat(src, 'unidentified')['wymanShells'], {'transgressor': 3, 'mamba': 0})
        self.assertEqual(K.read(src)['other']['wymanShells']['found'], 3)


R = '/home/helm/projects/gta-6-save/'
OWNER_100 = R + 'research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005'
VIC = R + 'research_scratch/megasave/vic100/dec/sdimg_SAVEDATASARC0000/sdimg_SAVEDATASARC0000/SARC0000'


@unittest.skipUnless(os.path.exists(OWNER_100) and os.path.exists(VIC), 'reference saves not on this machine')
class RealSaves(unittest.TestCase):
    def test_a_played_100_percent_save_opens_the_family_240(self):
        # story complete, no Wyman car recorded (Standard-Edition-like): the 146 family opens, the unnamed keys wait
        b = open(OWNER_100, 'rb').read()
        self.assertEqual(cat(b, 'scantargets')['scanGate']['waitingFor'], [])
        self.assertTrue(cat(b, 'scantargets')['scanGate']['open'])
        self.assertEqual(cat(b, 'unidentified')['scanGate']['waitingFor'], ['wyman'])

    def test_the_bulk_marked_reference_save_is_open(self):
        b = open(VIC, 'rb').read()
        self.assertTrue(cat(b, 'scantargets')['scanGate']['open'])
        self.assertTrue(cat(b, 'unidentified')['scanGate']['open'])     # all five cars collected in this save


if __name__ == '__main__':
    unittest.main()
