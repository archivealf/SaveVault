"""The gang hideout watch repair (engine/hideoutwatches.py, issue #116, experimental). On copies (read only) of the
reporter's save and of SARC0002, skipped when they are not on this computer; nothing from a save is kept here.

The signature: a hideout watch slot not taken while the character already owns that watch (a bulk add). The repair takes
those watch garments out of the wardrobe and nothing else: the gang operation (stats, Enterprises, the map), every other
section and every other inventory row stay byte for byte, a second run changes nothing, and the watches the save shows
as legitimately obtained (looted hideouts, the Halifax mission, known collectibles) are kept."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)

import featurelib as fl  # noqa: E402
import gangs  # noqa: E402
import guns  # noqa: E402
import hideoutwatches as HW  # noqa: E402
import items  # noqa: E402
import money  # noqa: E402
import savedit  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
ISSUE = '/home/helm/sandbox/issue116/save/SARC0001'
SARC2 = '/home/helm/projects/gta-6-save/saves/SARC0002'
# game-written saves with every hideout watch they hold taken: never offered
CLEAN = ['/home/helm/projects/gta-6-save/research_scratch/newsaves/extracted/PPSA29660_Decrypted/sdimg_SAVEDATASARC0000/SARC0000',
         '/home/helm/projects/gta-6-save/research_scratch/timestamps/data/20261130-125040/dec/sdimg_sce_sdmemory/memory.dat',
         '/home/helm/projects/gta-6-save/saves/SARC0001']


def _load(p):
    with open(p, 'rb') as f:
        return f.read()                          # a copy in memory: the file is never written


def _watch_names(b):
    owned, _ = HW._owned(b)
    return {w: sorted(items.ITEMS[h]['n'] for h in hs) for w, hs in owned.items()}


def _rows(b):
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    return {w: [(r['item'], r['list'], r['slot']) for r in guns._view(invs[n], w)['rows']] for w, _, n in items.CHARACTERS}


def _no_clear(r):
    """gangs.read() without what 'Clear gang operations already found' offers."""
    r = dict(r, clearFound=None)
    r['locations'] = [{k: v for k, v in x.items() if k not in ('canClear', 'clearWhy', 'watch116', 'watch116Basis')} for x in r['locations']]
    return r

@unittest.skipUnless(os.path.exists(ISSUE) and os.path.exists(SARC2), 'the issue #116 saves are not on this computer')
class Repair(unittest.TestCase):
    def test_the_reporters_save_offers_its_three_hideouts(self):
        r = HW.read(_load(ISSUE))
        self.assertTrue(r['offered'])
        loc = {x['label']: x for x in r['locations']}
        self.assertEqual(set(loc), {'Watson Bay Safehouse', 'Casa Guardia', 'Saber Shipping Facility'})
        self.assertEqual([(g['who'], g['name']) for g in loc['Casa Guardia']['garments']],
                         [('lucia', 'garment_s01_watchcrowex_fr1_000_001')])
        self.assertEqual([(g['who'], g['name']) for g in loc['Saber Shipping Facility']['garments']],
                         [('jason', 'garment_s01_watchblancgiroux_mr1_000_003')])
        w = loc['Watson Bay Safehouse']                       # its garment isn't known: every bulk-added Blanc & Giroux
        self.assertEqual((w['basis'], w['item'], len(w['garments'])), ('bulk', 'Blanc & Giroux Watch', 10))
        self.assertTrue(all('blancgiroux' in g['name'] for g in w['garments']))
        kept = {(k['who'], k['name']) for k in r['keep']}
        for k in (('jason', 'garment_s01_watchcrowex_mr1_002_001'),          # Halifax
                  ('jason', 'garment_s01_watchcrowex_mr1_002_002'),          # Kingpin Bowling, taken
                  ('lucia', 'garment_s01_watchcrowex_fr1_002_001'),          # Palmer Fishing Warehouse, taken
                  ('lucia', 'garment_s01_watchcrowex_fr1_002_003'),          # Leonida Carrier Warehouse, taken
                  ('lucia', 'garment_s01_watchblancgiroux_fr1_000_001')):    # collectible blancgiroux005
            self.assertIn(k, kept)
        for x in r['locations']:
            self.assertFalse({(g['who'], g['name']) for g in x['garments']} & kept)

    def test_sarc0002_offers_the_known_three_and_not_the_novak(self):
        loc = {x['label']: x for x in HW.read(_load(SARC2))['locations']}
        self.assertEqual((loc['Kamar Devon Community Center']['canRepair'], loc['Kamar Devon Community Center']['why']),
                         (False, 'no_garment'))
        self.assertEqual({k: [g['name'][17:] for g in v['garments']] for k, v in loc.items() if v['canRepair']},
                         {'Casa Guardia': ['crowex_fr1_000_001'], 'Saber Shipping Facility': ['blancgiroux_mr1_000_003'],
                          'Leonida Carrier Warehouse': ['crowex_fr1_002_003']})

    def test_only_the_watch_rows_go(self):
        for p in (ISSUE, SARC2):
            with self.subTest(p=p):
                b = _load(p)
                r = HW.read(b)
                out, log = HW.apply(b, {'locations': 'all'})
                gone = {(g['who'], g['name']) for x in r['locations'] if x['basis'] == 'known' for g in x['garments']}
                self.assertEqual({(x['character'], n) for x in log for n in x['items']}, gone)
                before, after = _watch_names(b), _watch_names(out)
                for w in before:
                    self.assertEqual(sorted(set(before[w]) - set(after[w])), sorted(n for v, n in gone if v == w))
                    self.assertFalse(set(after[w]) - set(before[w]))
                s1, s2 = fl.Save(b), fl.Save(out)
                self.assertEqual([e[0] for e, x, y in zip(s1.ents, s1.secs, s2.secs) if x != y], [money.SEC_INV])
                # the gang operations are as they were; only the experimental clear's issue #116 offer (gangs.py THE SAFE
                # SUBSET) follows the watch, which is no longer owned
                self.assertEqual(_no_clear(gangs.read(b)), _no_clear(gangs.read(out)))
                r1, r2 = _rows(b), _rows(out)
                for w in r1:
                    left = list(r1[w])
                    for name in (n for v, n in gone if v == w):
                        left = [x for x in left if x[0] != fl.joaat(name)]
                    self.assertEqual(left, r2[w])                       # every other row, in order
                left = [x['label'] for x in HW.read(out)['locations'] if x['canRepair']]
                self.assertEqual(left, ['Watson Bay Safehouse'] if p == ISSUE else [])   # 'all' never takes the unmapped one
                self.assertEqual(HW.apply(out, {'locations': 'all'})[1], [])    # a second run changes nothing

    def test_an_unmapped_hideout_removes_only_the_watches_ticked(self):
        b = _load(ISSUE)
        w = next(x for x in HW.read(b)['locations'] if x['label'] == 'Watson Bay Safehouse')
        self.assertEqual(HW.apply(b, {'locations': [w['owner']]})[1], [])          # listing it alone removes nothing
        two = [w['garments'][0]['id'], w['garments'][1]['id']]          # two of Lucia's
        out, log = HW.apply(b, {'watches': {w['owner']: two}})
        self.assertEqual(sorted(n for x in log for n in x['items']), sorted([w['garments'][0]['name'], w['garments'][1]['name']]))
        self.assertEqual(HW.apply(out, {'watches': {w['owner']: two}})[1], [])     # again: nothing
        w2 = next(x for x in HW.read(out)['locations'] if x['label'] == 'Watson Bay Safehouse')
        self.assertEqual(len(w2['garments']), len(w['garments']) - 2)
        for bad in ({w['owner']: ['7df8abe8']}, {w['owner']: ['zz']}, {'compoundguardiabrothersstagingpoint': ['7df8abe8']}):
            with self.subTest(bad=bad), self.assertRaises(fl.FeatureError):
                HW.apply(b, {'watches': bad})                                 # a Crowex, junk, a mapped hideout

    def test_one_hideout_only(self):
        b = _load(ISSUE)
        out, log = HW.apply(b, {'locations': ['compoundguardiabrothersstagingpoint']})
        self.assertEqual([(x['character'], x['items']) for x in log], [('lucia', ['garment_s01_watchcrowex_fr1_000_001'])])
        loc = {x['label']: x['canRepair'] for x in HW.read(out)['locations']}
        self.assertEqual(loc, {'Watson Bay Safehouse': True, 'Casa Guardia': False, 'Saber Shipping Facility': True})

    def test_through_savedit_as_a_completion_key(self):
        b = _load(SARC2)
        out, log = savedit.apply(b, {'completion': {'hideoutWatches': {'locations': 'all'}}})
        self.assertEqual(sum(x['to'] for x in log if x['label'].startswith('Hideout watches removed')), 3)
        self.assertIn('hideoutWatches', savedit.COMPLETION_KEYS)
        self.assertNotIn('hideoutWatches', savedit.COMPLETION_PARTS)

    def test_bad_requests(self):
        b = _load(SARC2)
        for c in (None, {'locations': 'some'}, {'locations': [1]}, {'other': 1}, {'locations': ['nowhere']}):
            with self.subTest(c=c), self.assertRaises(fl.FeatureError):
                HW.apply(b, c)
        self.assertEqual(HW.apply(b, {'locations': ['compoundpttyabandonedcommunitycenter']})[1], [])   # Novak: nothing


@unittest.skipUnless(all(os.path.exists(p) for p in CLEAN), 'the game-written saves are not on this computer')
class NotOffered(unittest.TestCase):
    def test_game_written_saves_are_left_alone(self):
        for p in CLEAN:
            with self.subTest(p=p):
                r = HW.read(_load(p))
                self.assertFalse(r['offered'])
                self.assertEqual(HW.apply(_load(p), {'locations': 'all'})[1], [])


class Page(unittest.TestCase):
    def test_the_section_is_on_the_completion_tab_and_translated(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('${hideoutWatches(s)}', js)
        self.assertIn("data-act=\"hw-pick\"", js)
        en = ['Gang hideout watches', 'Remove the watch', 'Removes the watch this hideout gives.',
              'Which watch this hideout gives isn’t known yet.', 'These {0} {1} watches came from a bulk add and one of them is probably it.',
              'Tick the ones to remove; none is removed unless you tick it.',
              'Experimental: not tested on a PS5.', 'A luxury watch to remove is being worn.']
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s], (f.name, s))

    def test_labels_for_every_watch_in_the_game_text(self):
        for h in (0x415c4713, 0xee789964, 0xcf04c5b9):
            self.assertEqual(gangs.ITEM_LABELS[h], 'Blanc & Giroux Watch')
        self.assertEqual(HW.BRANDS[gangs.ITEM_LABELS[0xf68c21a0]], 'crowex')


if __name__ == '__main__':
    unittest.main()
