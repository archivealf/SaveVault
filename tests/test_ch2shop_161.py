"""Clothes shop steps Save Garage has no item list for (1.61.0; Discord, echtluca, 13 Dec 2026: stuck in Chapter 2 at
29.7% at "buy Lucia a top and a pair of pants at a clothing store" after unlocking all clothes;
engine/storyblock.py SHOP STEPS).

- storyblock.read() says which of SHOP_STEPS (Afternoon Delight, Chapter 2; Watch It, Chapter 4) the save hasn't
  finished, from its completion records, and nothing when they can't be read.
- The wardrobe's bulk clothing buttons warn before (sbShopNote in sbNote) and after (sbShopToast) a bulk add while such a
  mission is left, and the Stuck story missions card names them; the new words are in all 14 languages.
The save test reads a copy (in memory) of a save on the development machine and is skipped where it isn't."""
import json
import os
import pathlib
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)

import gamelabels  # noqa: E402
import storyblock as SB  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
AD, WI = 0xf7fabd00, 0xd39f75a7
SARC2 = '/home/helm/projects/gta-6-save/saves/SARC0002'     # Chapter 3: past Afternoon Delight, Watch It still to come
NEW = ('Not finished yet in this save, with a step that has you buy clothes at a shop:',
       'With every garment already owned there may be nothing left to buy at that step, and the mission can’t go on. Save Garage doesn’t know yet which clothes those shops sell, so the bulk buttons can’t leave them out. Until those missions are done, add only the clothes you want.',
       'Already stuck there? Remove owned clothing takes added clothes out again, so the shop has something to sell. Then play the mission again from its start.',
       'There may be nothing left to buy there now.',
       'If a mission gets stuck at that step, Remove owned clothing takes added clothes out again.')


def _fn(name):
    body = APP[APP.index(name):]
    return body[:body.index('\n  }\n')]


class Engine(unittest.TestCase):
    def test_shop_steps_are_the_games_missions(self):
        by = {m['id']: m for m in SB.SHOP_STEPS}
        self.assertEqual(set(by), {'afternoondelight', 'watchit'})
        self.assertEqual(by['afternoondelight']['done'], (AD,))
        self.assertEqual(by['afternoondelight']['chapter'], 2)
        self.assertEqual(by['watchit']['done'], (WI,))
        for m in SB.SHOP_STEPS:
            self.assertEqual(gamelabels.OWNER_LABELS.get(m['done'][0]), m['title'])
            self.assertNotIn(m['id'], SB.BY_ID)          # no items: nothing is left out or taken out for them

    def test_progress_unknown_says_nothing(self):
        with mock.patch.object(SB, '_done', return_value=None):
            self.assertEqual(SB.read(b'')['shopSteps'], [])

    def test_not_done_until_its_record(self):
        hold = {w: (set(), set(), {}) for w in SB.CHARACTERS}
        with mock.patch.object(SB, '_holdings', return_value=hold), mock.patch.object(SB, '_marked', return_value={}):
            with mock.patch.object(SB, '_done', return_value=set()):
                r = SB.read(b'')
            self.assertEqual([(m['id'], m['done']) for m in r['shopSteps']], [('afternoondelight', False), ('watchit', False)])
            self.assertEqual(r['shopSteps'][0], {'id': 'afternoondelight', 'title': 'Afternoon Delight', 'chapter': 2, 'done': False})
            with mock.patch.object(SB, '_done', return_value={AD}):
                r = SB.read(b'')
            self.assertEqual([(m['id'], m['done']) for m in r['shopSteps']], [('afternoondelight', True), ('watchit', False)])
            with mock.patch.object(SB, '_done', return_value={AD, WI}):
                self.assertTrue(all(m['done'] for m in SB.read(b'')['shopSteps']))

    def test_nothing_else_in_read_changes(self):
        hold = {w: (set(), set(), {}) for w in SB.CHARACTERS}
        with mock.patch.object(SB, '_holdings', return_value=hold), mock.patch.object(SB, '_marked', return_value={}), \
                mock.patch.object(SB, '_done', return_value=set()):
            r = SB.read(b'')
        self.assertEqual(len(r['missions']), len(SB.MISSIONS))
        self.assertEqual(r['pending'], {w: sorted({'%08x' % h for m in SB.MISSIONS for h in SB.ITEMS[m['id']][w]})
                                        for w in SB.CHARACTERS})

    @unittest.skipUnless(os.path.exists(SARC2), 'development save not here')
    def test_a_chapter_3_save(self):
        with open(SARC2, 'rb') as f:
            r = SB.read(f.read())
        self.assertTrue(r['known'])
        self.assertEqual({m['id']: m['done'] for m in r['shopSteps']}, {'afternoondelight': True, 'watchit': False})


class Page(unittest.TestCase):
    def test_warned_before_a_bulk_add(self):
        note = _fn('function sbNote(')
        self.assertEqual(note.count('sbShopNote(file, true)'), 2)     # also when no mission with items is left
        shop = _fn('function sbShopNote(')
        self.assertIn('const left = sbShops(file);', shop)
        self.assertIn('data-act="sb-rmclothes"', shop)
        for k in (NEW[0], NEW[1], NEW[2]):
            self.assertIn(k, shop)
        # only from the save's progress: nothing when it can't be read, nothing for a mission done
        self.assertIn("const sbShops = file => (sbOf(file)?.known ? sbOf(file).shopSteps || [] : []).filter(m => !m.done);", APP)

    def test_told_after_a_bulk_clothing_add(self):
        toast = _fn('function sbShopToast(')
        self.assertIn(NEW[0], toast)
        self.assertIn(NEW[3], toast)
        self.assertIn(NEW[4], toast)
        clothing = _fn('function wdAddClothing(')
        self.assertIn("added ? sbShopToast(file) : ''", clothing)
        add_all = APP[APP.index('function wdAddAll('):APP.index('function sbTrim(')]
        self.assertIn("clothes ? sbShopToast(file) : ''", add_all)
        self.assertIn('WD_CATS.find(c => c[0] === e.cat)?.[2]', add_all)

    def test_stuck_card_names_them(self):
        note = APP[APP.index('const sbNotListed = '):]
        note = note[:note.index('</div></div>`;')]
        self.assertIn('sbShops(file)', note)
        self.assertIn(NEW[0], note)
        self.assertIn('${sbNotListed(s.file)}', _fn('function storyBlockFix('))

    def test_strings_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in NEW:
                with self.subTest(lang=code, k=k[:40]):
                    v = d.get(k)
                    self.assertTrue(v and v.strip() and v != k)
                    self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', v))
                    self.assertNotIn('—', v)
                    self.assertNotIn('–', v)

    def test_no_em_dash(self):
        for k in NEW:
            self.assertNotIn('—', k)
        self.assertNotIn('—', (ROOT / 'engine' / 'storyblock.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
