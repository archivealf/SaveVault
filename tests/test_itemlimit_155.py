"""The item budget after heraizen's report (Discord, 7 Dec 2026): a fresh PS5 save nobody had edited held 5,492 Items
entries for Lucia, and 1.55.0 refused every edit that touched her inventory as item_limit (5,492 + 0 > 5,328), a bank
amount or a consumable's quantity too. Now (money.item_cap): a save is never refused for the items it has already; an
edit may go money.ITEM_HEADROOM (300) past money.ITEM_MAX (5,492, the most the game itself has written, so the most
known to load on a PS5), with a log line marking it experimental past that, and a save already past that keeps what it
has without growing further (no ratchet from one edit to the next);
beyond it the refusal says who has how many, what the edit adds and the most Save Garage writes, and the page says how
to make room. On small synthetic saves (nothing here comes from a real save), Lucia's inventory filled to 5,492 with
pocket rows (items.add_pocket_rows, the way a picked-up card is written)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import re
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import consumables as C
import featurelib as fl
import guns
import items
import money as M
import savedit
import test_consumables as TC
import test_outfits as T
import test_stash_bank_ammo as TB

ROOT = pathlib.Path(__file__).resolve().parents[1]
GARMENT = '008ef27d'                     # a PS5-kept catalogue garment of Lucia's (test_items_ps5_garments.KEPT)
HERAIZEN = 5492


def filled(n=HERAIZEN):
    """test_outfits' small save with Lucia's inventory filled to n Items entries by pocket rows."""
    b = T.save()
    have = T.chars(b)['lucia']['items']
    b, added = items.add_pocket_rows(b, 'lucia', [0x10000000 + i for i in range(n - have)])
    assert added == n - have and T.chars(b)['lucia']['items'] == n
    return b


class Rule(unittest.TestCase):
    def test_constants(self):
        self.assertEqual((M.ITEM_SEEN, M.ITEM_MAX, M.ITEM_HEADROOM), (5492, 5492, 300))
        for mod in (items, guns, C):
            self.assertEqual((mod.ITEM_MAX, mod.ITEM_HEADROOM), (5492, 300), mod.__name__)

    def test_cap(self):
        self.assertEqual(M.item_cap(10), 5792)                   # under ITEM_MAX: 300 past it
        self.assertEqual(M.item_cap(5492), 5792)
        self.assertEqual(M.item_cap(5600), 5792)                 # the game's own 5,600: 192 more
        self.assertEqual(M.item_cap(6000), 6000)                 # past the cap already: keeps it, adds nothing
        self.assertTrue(M.item_over(6000, 1))
        self.assertFalse(M.item_over(6000, 0))                   # adding nothing is never refused
        self.assertFalse(M.item_over(6000, 0, 100, 0))
        self.assertFalse(M.item_over(5492, 300))
        self.assertTrue(M.item_over(5492, 301))
        self.assertEqual(M.item_detail('lucia', 5492, 400), 'lucia: 5492 in use, 400 to add, at most 5792')


class Heraizen(unittest.TestCase):
    """A save at 5,492 for Lucia, as the game wrote heraizen's."""

    @classmethod
    def setUpClass(cls):
        cls.b = filled()

    def test_read(self):
        r = {c['key']: c for c in items.read(self.b)['characters']}
        self.assertEqual((r['lucia']['items'], r['lucia']['problem']), (HERAIZEN, None))
        g = {c['key']: c for c in guns.read(self.b)['characters']}
        self.assertEqual(g['lucia']['itemsFree'], 300)           # 1.55.0: 0, so no gun could be picked
        self.assertEqual(items.catalog()['itemMax'], 5492)

    def test_small_edit_accepted(self):
        self.assertGreater(HERAIZEN + 1, 5328)                   # what 1.55.0 refused
        out, log = savedit.apply(self.b, {'items': {'add': [{'owner': 'lucia', 'item': GARMENT}]}})
        self.assertEqual(T.chars(out)['lucia']['items'], HERAIZEN + 1)
        self.assertIn(GARMENT, {c['key']: c for c in items.read(out)['characters']}['lucia']['have'])
        note = [x for x in log if x.get('step') == 'item_headroom']
        self.assertEqual(len(note), 1)                           # past the most known to load: said, experimental
        self.assertEqual((note[0]['character'], note[0]['from'], note[0]['to'], note[0]['experimental']), ('lucia', HERAIZEN, HERAIZEN + 1, True))
        self.assertEqual(note[0]['label'], 'Inventory slots (Lucia), past the 5,492 a PS5 save is known to have loaded (experimental)')

    def test_up_to_the_headroom(self):
        out, n = items.add_pocket_rows(self.b, 'lucia', [0x20000000 + i for i in range(300)])
        self.assertEqual((n, T.chars(out)['lucia']['items']), (300, 5792))

    def test_refusal_says_who_has_how_many(self):
        with self.assertRaises(fl.FeatureError) as e:
            items.add_pocket_rows(self.b, 'lucia', [0x20000000 + i for i in range(301)])
        self.assertEqual(str(e.exception), 'item_limit')
        self.assertEqual(e.exception.detail, 'lucia: 5492 in use, 301 to add, at most 5792')
        out, _ = items.add_pocket_rows(self.b, 'lucia', [0x20000000 + i for i in range(300)])
        with self.assertRaises(fl.FeatureError) as e:            # through a save edit too, at the cap: nothing written
            savedit.apply(out, {'items': {'add': [{'owner': 'lucia', 'item': GARMENT}]}})
        self.assertEqual((str(e.exception), e.exception.detail), ('item_limit', 'lucia: 5792 in use, 1 to add, at most 5792'))

    def test_jason_untouched_no_note(self):
        out, log = savedit.apply(self.b, {'items': {'add': [{'owner': 'jason', 'item': '01b8f8cf'}]}})   # a PS5-kept garment of Jason's
        self.assertFalse([x for x in log if x.get('step') == 'item_headroom'])     # Jason is far under 5,492


class NothingAddedNeverRefused(unittest.TestCase):
    """A save already past the budget (modules' ITEM_MAX lowered under it, no headroom): an edit that adds no Items
    entry goes through. 1.55.0 refused these as soon as the count was over ITEM_MAX."""

    def test_bank_amount(self):
        b = TB.money_save(tier=2, bank_money={0: [5000]})
        n = len(M._inventory(synth.sections(b)[M.SEC_INV], 0)['item'])
        saved = M.ITEM_MAX, M.ITEM_HEADROOM
        try:
            M.ITEM_MAX, M.ITEM_HEADROOM = n - 1, 0
            out, _ = M.patch(b, [{'inv': 0, 'idx': TB.by_kind(b, 'bank')[0]['idx'], 'value': 5000, 'newValue': 4000}])
            self.assertEqual(TB.by_kind(out, 'bank')[0]['value'], 4000)
        finally:
            M.ITEM_MAX, M.ITEM_HEADROOM = saved

    def test_consumable_raised(self):
        b = TC.save({TC.ZOMBIX: 2}, {})
        saved = C.ITEM_MAX, C.ITEM_HEADROOM
        try:
            C.ITEM_MAX, C.ITEM_HEADROOM = C.read(b)['characters'][0]['items'] - 1, 0
            self.assertEqual(C.apply(b, {'lucia': [fl.hexid(TC.ZOMBIX)]})[1][0]['to'], 5)
            with self.assertRaises(fl.FeatureError) as e:                     # a new row is still refused
                C.apply(b, {'lucia': [fl.hexid(TC.ADRENALINE)]})
            self.assertEqual(str(e.exception), 'item_limit')
            self.assertRegex(e.exception.detail, r'^lucia: \d+ in use, 1 to add, at most \d+$')
        finally:
            C.ITEM_MAX, C.ITEM_HEADROOM = saved


class Page(unittest.TestCase):
    """The page's words for it: who has how many, the most, and how to make room; in 14 languages."""

    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_constants_and_source(self):
        self.assertIn('const ITEM_SEEN = 5492, ITEM_HEADROOM = 300;', self.js)
        self.assertIn('Discord, heraizen, 7 Dec 2026', self.js)
        self.assertNotIn('5328', self.js)

    def test_refusal_text(self):
        self.assertIn('To make room, remove owned clothing she doesn’t use (Wardrobe and gear, Tools & hair), take items out from under her guns (Weapon parts, What this gun has in this save), or pick fewer items.', self.js)
        self.assertIn("fix: {go: {tab: 'wardrobe', wd: 'tools'}, label: 'Open Tools & hair'}", self.js)
        # the page reads the engine's detail with this pattern (itemLimitDetail)
        pat = re.search(r"const itemLimitDetail = d => \{ const m = /(.+?)/\.exec", self.js).group(1).replace('\\\\', '\\')
        m = re.search(pat, M.item_detail('lucia', 5492, 400))
        self.assertEqual(m.groups(), ('lucia', '5492', '400', '5792'))

    def test_problem_card(self):
        """The save job's refusal as the page shows it (problemOf, run under Node by test_problem_cards)."""
        import shutil
        if not shutil.which('node'):
            self.skipTest('node not installed')
        import test_problem_cards as PC
        out = PC.node("const p = problemOf({code: 'save_item_limit', detail: %s}); "
                      "console.log(JSON.stringify({why: p.why, title: p.title, fix: p.fix, steps: p.steps}));"
                      % json.dumps(M.item_detail('lucia', 5492, 400)))
        self.assertEqual(out['why'], 'Lucia has 5,492 items. This edit adds 400, and Save Garage writes at most 5,792 for her. '
                                     'To make room, remove owned clothing she doesn’t use (Wardrobe and gear, Tools & hair), take items out from under her guns (Weapon parts, What this gun has in this save), or pick fewer items.')
        self.assertEqual((out['title'], out['fix']['go']), ('This is past Save Garage’s safe item limit', {'tab': 'wardrobe', 'wd': 'tools'}))

    def test_translated(self):
        langs = ['de', 'nl', 'fr', 'es', 'pt-BR', 'it', 'pl', 'ru', 'ar', 'ja', 'ko', 'zh-CN', 'zh-TW', 'tr']
        keys = ['Lucia has {0} items.', 'Jason has {0} items.',
                'This edit adds {0}, and Save Garage writes at most {1} for her.',
                'These picks add {0}, and Save Garage writes at most {1} for her.',
                'To make room, remove owned clothing she doesn’t use (Wardrobe and gear, Tools & hair), take items out from under her guns (Weapon parts, What this gun has in this save), or pick fewer items.',
                'To make room, remove owned clothing he doesn’t use (Wardrobe and gear, Tools & hair), take items out from under his guns (Weapon parts, What this gun has in this save), or pick fewer items.',
                'This is past Save Garage’s safe item limit', 'Open Tools & hair',
                'Inventory slots (Lucia), past the {0} a PS5 save is known to have loaded (experimental)']
        for code in langs:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn('—', d[k])


if __name__ == '__main__':
    unittest.main()
