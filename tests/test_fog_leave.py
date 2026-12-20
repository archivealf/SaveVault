"""fog: a reveal also marks every named region visited ('Region visited', as in every game-written save that reveals
the whole map), and {'leave': name} reveals all but one unvisited named region, so the game uncovers the last one
itself (Discord, .88888.: the plain reveal didn't bring The Goodtime State trophy). The region left keeps its fog: only
cells known not to be its own (fog.CLEAR, from the owner's game-written saves) are added (.88888.'s map, 1.49.0)."""
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import fog
import fogdata
import fogleave
import trophydata

NAMES = [n[len('region_'):] for n in fogdata.NAMED]


def save(entries, visited=('keylento', 'shoelesskeys'), rows=True):
    """A map list and, with rows, a 'Region visited' row per named region (true for those in visited)."""
    sec = [(fog.SEC, synth.code_section(fog.SEC, {fog.K_VERSION: fog.VERSION,
                                                  fog.K_LIST: [{fog.K_ID: i, fog.K_TYPE: t} for i, t in entries]}))]
    if rows:
        st = [('bool', fog.VISITED, 'region_' + n, fl.STORY, n in visited) for n in NAMES]
        st.append(('int32', 'numworkouts', 0, 'charjason', 7))            # a row nothing here touches
        sec.append((fl.STATS, synth.stats_section(st)))
    return synth.container(sec)


def start():
    """An early game: the two regions it starts in, on the map and visited, and a few cells."""
    return save([(fog.REGION_ID['keylento'], 2), (fogdata.CELLS[5], 1), (fog.REGION_ID['shoelesskeys'], 2),
                 (fog.REGION_ID['maroonkey'], 2)])


def visited(b):
    st = fl.Stats(synth.sections(b)[fl.STATS])
    return {n: st.value(fog.VISITED, fog.REGION_ID[n], fl.STORY) for n in NAMES}


def listed(b):
    return {i for i, _ in fog._regions(synth.sections(b)[fog.SEC])[1]}


class Read(unittest.TestCase):
    def test_named_regions(self):
        r = fog.read(start())
        self.assertEqual((r['visited'], r['visitedMissing']), (2, 50))
        self.assertEqual(len(r['namedRegions']), 52)
        by = {x['key']: x for x in r['namedRegions']}
        self.assertEqual(by['maroonkey'], {'key': 'maroonkey', 'name': 'Maroon Key', 'revealed': True, 'visited': False,
                                           'keptCovered': 836 - len(fog.CLEAR['maroonkey'] - {fogdata.CELLS[5]})})
        self.assertEqual(by['keylento']['visited'], True)
        # the fewest cells kept covered: the three islands the saves can't tell apart, then Saint Attaway (.88888.'s)
        self.assertEqual(by['saintattawayislands']['keptCovered'], by['zephyrislands']['keptCovered'])
        self.assertEqual(min(x['keptCovered'] for x in r['namedRegions']), by['saintattawayislands']['keptCovered'])
        self.assertEqual(r['leaveDefault'], 'saintattawayislands')
        self.assertEqual(set(fog.PLACE), set(NAMES))

    def test_default_when_maroon_key_is_visited(self):
        r = fog.read(save([], visited=('maroonkey',)))
        self.assertEqual(r['leaveDefault'], 'saintattawayislands')
        r = fog.read(save([], visited=('saintattawayislands', 'framptonislands', 'zephyrislands')))
        self.assertNotIn(r['leaveDefault'], fog.AVOID + ('saintattawayislands',))
        everything = fog.read(save([], visited=NAMES))
        self.assertIsNone(everything['leaveDefault'])
        self.assertEqual(everything['visitedMissing'], 0)

    def test_no_stats(self):
        r = fog.read(save([], rows=False))
        self.assertEqual((r['visited'], r['visitedMissing'], r['leaveDefault']), (None, 0, None))


class Reveal(unittest.TestCase):
    def test_known_marks_every_region_visited(self):
        b = start()
        out, log = fog.apply(b, 'known')
        self.assertEqual(len(listed(out)), 889)
        self.assertTrue(all(visited(out).values()))
        self.assertEqual(log, [{'what': 'world', 'label': 'Map regions revealed', 'from': 4, 'to': 889},
                               {'what': 'world', 'label': 'Map regions visited', 'from': 2, 'to': 52}])
        self.assertEqual(fl.Stats(synth.sections(out)[fl.STATS]).value('numworkouts', 0, 'charjason'), 7)
        self.assertEqual(fog.apply(out, 'known'), (out, []))

    def test_a_full_map_still_gets_its_flags(self):
        """A map revealed by an older version (or another editor): the list is whole, the flags are not."""
        b = save([(i, fog.KNOWN[i]) for i in fog.ORDER])
        self.assertEqual(fog.read(b)['missing'], 0)
        out, log = fog.apply(b, 'known')
        self.assertEqual(log, [{'what': 'world', 'label': 'Map regions visited', 'from': 2, 'to': 52}])
        self.assertEqual(synth.sections(out)[fog.SEC], synth.sections(b)[fog.SEC])

    def test_without_stats_the_map_alone(self):
        b = save([], rows=False)
        out, log = fog.apply(b, 'known')
        self.assertEqual(len(listed(out)), 889)
        self.assertEqual(len(log), 1)


class Leave(unittest.TestCase):
    def test_leave_a_covered_region(self):
        b = start()
        before = listed(b)
        out, log = fog.apply(b, {'leave': 'hamlet'})
        ids = listed(out)
        self.assertNotIn(fog.REGION_ID['hamlet'], ids)
        self.assertTrue(set(fog.NAMED_IDS) - {fog.REGION_ID['hamlet']} <= ids)
        # its fog stays: of the cells, only those known not to be Hamlet's are added, every other one stays covered
        self.assertEqual(ids & set(fogdata.CELLS), (before & set(fogdata.CELLS)) | fog.CLEAR['hamlet'])
        self.assertLess(len(ids), 889)
        v = visited(out)
        self.assertFalse(v['hamlet'])
        self.assertTrue(all(x for n, x in v.items() if n != 'hamlet'))
        self.assertEqual(log[-1], {'what': 'world', 'label': 'Map regions visited', 'from': 2, 'to': 51})
        r = fog.read(out)
        self.assertEqual((r['missing'], r['visitedMissing'], r['leaveDefault']), (889 - len(ids), 1, 'hamlet'))
        kept = next(x['keptCovered'] for x in fog.read(b)['namedRegions'] if x['key'] == 'hamlet')
        self.assertEqual(r['missing'], 1 + kept)
        self.assertEqual(fog.apply(out, {'leave': 'hamlet'}), (out, []))   # idempotent
        full, _ = fog.apply(out, 'known')                                # and the whole reveal still finishes it
        self.assertEqual((len(listed(full)), all(visited(full).values())), (889, True))

    def test_a_region_already_on_the_map_is_refused(self):
        """Its fog can't be put back (entries are never removed, and no cell is tied to a region): on a PS5 leaving one
        left the whole map explored, so it is refused and nothing is written."""
        b = start()
        with self.assertRaises(fl.FeatureError) as e:
            fog.apply(b, {'leave': 'maroonkey'})                         # on the map, not visited
        self.assertEqual(str(e.exception), 'fog_leave_revealed')

    def test_a_map_with_every_named_region_has_none_to_leave(self):
        """The test save of 4 Dec 2026: every named region on the map, some not visited."""
        b = save([(i, fog.KNOWN[i]) for i in fog.ORDER if fog.KNOWN[i] == fog.NAMED])
        r = fog.read(b)
        self.assertIsNone(r['leaveDefault'])
        self.assertTrue(all(x['revealed'] for x in r['namedRegions']))
        self.assertEqual(r['visitedMissing'], 50)
        for n in ('abismokey', 'hamlet'):
            with self.assertRaises(fl.FeatureError) as e:
                fog.apply(b, {'leave': n})
            self.assertEqual(str(e.exception), 'fog_leave_revealed')
        out, _ = fog.apply(b, 'known')                                   # the whole reveal still works
        self.assertTrue(all(visited(out).values()))

    def test_refusals(self):
        b = start()
        for bad in ({'leave': 'keylento'},):                            # visited already
            with self.assertRaises(fl.FeatureError) as e:
                fog.apply(b, bad)
            self.assertEqual(str(e.exception), 'fog_leave_visited')
        with self.assertRaises(fl.FeatureError) as e:
            fog.apply(save([], rows=False), {'leave': 'hamlet'})          # no row to keep false
        self.assertEqual(str(e.exception), 'fog_leave_visited')
        for bad in ({'leave': 'nowhere'}, {'leave': 'hamlet', 'x': 1}, 'all', None, {'leave': ['hamlet']}):
            with self.assertRaises(fl.FeatureError) as e:
                fog.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request')

class Clear(unittest.TestCase):
    def test_the_snapshots(self):
        """13 game-written lists, each a set of known regions; a region every list holds has no cell known clear of it
        (nothing is added when it is left), one no list holds would get every cell held anywhere."""
        self.assertEqual(len(fogleave.SNAPSHOTS), 13)
        held = set()
        for _, nb, cb in fogleave.SNAPSHOTS:
            self.assertLess(int(nb, 16), 1 << len(fogdata.NAMED))
            self.assertLess(int(cb, 16), 1 << len(fogdata.CELLS))
            held |= {c for k, c in enumerate(fogdata.CELLS) if int(cb, 16) >> k & 1}
        self.assertEqual(set(fog.CLEAR), set(fog.REGION_ID))
        for n in ('keylento', 'shoelesskeys', 'maroonkey', 'grassrivers'):    # in every list
            self.assertEqual(fog.CLEAR[n], frozenset(), n)
        for n in ('saintattawayislands', 'framptonislands', 'zephyrislands'):  # in none of them
            self.assertEqual(fog.CLEAR[n], frozenset(held), n)
        self.assertTrue(all(c <= set(fogdata.CELLS) for c in fog.CLEAR.values()))


# ---------------------------------------------------------------- real saves (copies in memory; skipped when absent)
R = '/home/helm/projects/gta-6-save/research_scratch/'
REAL = {'A0': R + 'features/saves/A0', 'A4': R + 'features/saves/A4', 'A6b': R + 'features/saves/A6b',
        'B7b': R + 'features/saves/B7b', 'PS5_145': R + 'ps5test-145/dec/mem/sdimg_sce_sdmemory/memory.dat'}


class RealSaves(unittest.TestCase):
    def check_leave(self, b, name):
        s = fl.Save(b)
        _, have = fog._regions(s.text(fog.SEC))
        ids = {i for i, _ in have}
        out, _ = fog.apply(b, {'leave': name})
        so = fl.Save(out)
        _, after = fog._regions(so.text(fog.SEC))
        self.assertEqual(after[:len(have)], have)                        # every old entry as it was, in place
        new = {i for i, _ in after} - ids
        own = set(fogdata.CELLS) - fog.CLEAR[name]                       # the cells that may be its own
        self.assertFalse(new & own, name)                                # none of them added: its fog as it was
        self.assertNotIn(fog.REGION_ID[name], new)
        self.assertTrue(set(fog.NAMED_IDS) - {fog.REGION_ID[name]} <= {i for i, _ in after})   # every other region
        _, vis = fog._visited(so)
        self.assertEqual({n for n, v in vis.items() if not v}, {name})
        return new

    def test_leave_every_open_region(self):
        seen = 0
        for label, p in REAL.items():
            if not os.path.exists(p):
                continue
            seen += 1
            with open(p, 'rb') as f:
                b = f.read()
            r = fog.read(b)
            open_ = [x['key'] for x in r['namedRegions'] if x['visited'] is False and not x['revealed']]
            self.assertTrue(open_, label)
            for n in open_:
                new = self.check_leave(b, n)
                kept = next(x['keptCovered'] for x in r['namedRegions'] if x['key'] == n)
                self.assertEqual(len([i for i in new if fog.KNOWN[i] == fog.CELL]) + kept, r['missing'] - len(
                    [x for x in r['namedRegions'] if not x['revealed']]), (label, n))
        if not seen:
            self.skipTest('no research save on this machine')

    @unittest.skipUnless(os.path.exists(REAL['A6b']), 'the A6b save is not on this machine')
    def test_saint_attaway_on_a_late_save(self):
        """.88888.'s case: a late save with the three islands still covered; leaving Saint Attaway Islands keeps the
        fog on the islands (the saves can't tell their cells apart) and uncovers the rest of the map."""
        with open(REAL['A6b'], 'rb') as f:
            b = f.read()
        r = fog.read(b)
        self.assertEqual(r['leaveDefault'], 'saintattawayislands')
        out, log = fog.apply(b, {'leave': 'saintattawayislands'})
        r2 = fog.read(out)
        self.assertEqual(r2['missing'], 1 + next(x['keptCovered'] for x in r['namedRegions']
                                                 if x['key'] == 'saintattawayislands'))
        self.assertEqual(fog.apply(out, {'leave': 'saintattawayislands'}), (out, []))
        full, _ = fog.apply(out, 'known')
        self.assertEqual((fog.read(full)['missing'], fog.read(full)['visitedMissing']), (0, 0))


class Trophy(unittest.TestCase):
    def test_done_needs_the_flags_too(self):
        def state(b):
            return next(r for r in trophydata.read(b)['trophies'] if r['id'] == 'the_goodtime_state')['state']
        whole_list = save([(i, fog.KNOWN[i]) for i in fog.ORDER])
        self.assertEqual(state(whole_list), 'partial')
        self.assertEqual(state(fog.apply(whole_list, 'known')[0]), 'done')


if __name__ == '__main__':
    unittest.main()
