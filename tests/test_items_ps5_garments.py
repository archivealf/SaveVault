"""The 1,466 garments the game kept on a PS5 (itemcatalog's PS5-KEPT GARMENTS): in the catalogue as game-tagged wardrobe
garments with their joaat-verified internal names and no display text, picked up by Unlock all clothing
(items.clothing_ids), accepted by items.apply, and within the item budget (money.ITEM_MAX) for both characters at once.
On test_outfits' small synthetic save (nothing here comes from a real save); when the research notes are on this
machine, also checked against the kept and rejected lists themselves."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import os
import re
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import itemcatalog
import items
import money as M
import savedit
import test_outfits as T

J = M.joaat
NOTES = os.environ.get('LEONIDA_NOTES', '/home/helm/projects/gta-6-save/research_scratch/leonida/notes/').rstrip('/') + '/'
NAME = re.compile(r'garment_s01_([a-z]+)_(fr1|mr1)_\d{3}_\d{3}')
# a few the game dropped (notes/garments-rejected.json): never offered
REJECTED = ('eaba8bc0', '82677fe6', '010dc4ee')
# a few it kept, one a character and kind of garment
KEPT = {'lucia': ['008ef27d', '0099f1ef', '00aa9854'], 'jason': ['01b8f8cf', '020ebcbf', '02202800']}


def kept():
    """The PS5-kept garments as the catalogue has them: game-tagged clothing with a garment name and no game text, which
    the generated part of the catalogue never has together."""
    return [e for e in itemcatalog.ITEMS if e['k'] == 'clothing' and e['tg'] in (['game'], ['game', 'watch']) and 't' not in e
            and NAME.fullmatch(e.get('n', '')) and e['id'] in KEPT_IDS]                # 'watch': the luxury watches (1.50.0)


KEPT_IDS = set()
if os.path.exists(NOTES + 'garments-kept.json'):
    KEPT_IDS = {e['id'] for e in json.load(open(NOTES + 'garments-kept.json'))}


class Catalogue(unittest.TestCase):
    def test_entries(self):
        # 1.50.0: garments of the game's own outfits (tag gamedata, tools/gen_gamewardrobe.py), Jason's police cap,
        # uniform cap and duty shirt
        GAMEDATA = {w: sum(1 for e in itemcatalog.ITEMS if 'gamedata' in e['tg'] and items.WHO_CODE[w] in e['c']) for w in ('lucia', 'jason')}
        self.assertEqual(GAMEDATA, {'lucia': 0, 'jason': 4})                     # 4: Jason Blue Surgeon Gloves (1.51.0)
        self.assertIn('PS5-KEPT GARMENTS: 1,466', itemcatalog.__doc__)
        ids = [e['id'] for e in itemcatalog.ITEMS]
        self.assertEqual(len(ids), len(set(ids)))
        cl = [e['id'] for e in itemcatalog.ITEMS if e['k'] == 'clothing']
        self.assertEqual(cl, sorted(cl))                                             # the clothing block in id order
        for g in REJECTED:
            self.assertNotIn(int(g, 16), items.ITEMS)
        for who, g in [(w, g) for w, gs in KEPT.items() for g in gs]:
            e = items.ITEMS[int(g, 16)]
            self.assertEqual((e['k'], e['l'], e['c'], e['tg']), ('clothing', 4, items.WHO_CODE[who], ['game']))
            self.assertEqual('%08x' % J(e['n']), g)
            self.assertNotIn('t', e)                                                 # no display text shipped
        self.assertEqual((len(items.clothing_ids('lucia')), len(items.clothing_ids('jason'))), (1384 + 839, 1458 + 627 + GAMEDATA['jason']))   # 1458: the Senator mask (1.49.0)

    @unittest.skipUnless(KEPT_IDS, 'the research notes are not on this machine')
    def test_against_the_notes(self):
        ks = kept()
        self.assertEqual(len(ks), 1466)
        self.assertEqual((sum(e['c'] == 'L' for e in ks), sum(e['c'] == 'J' for e in ks)), (839, 627))
        for e in ks:
            self.assertEqual('%08x' % J(e['n']), e['id'])
            self.assertEqual(NAME.fullmatch(e['n']).group(2), 'fr1' if e['c'] == 'L' else 'mr1')   # female for Lucia only
            self.assertIn(NAME.fullmatch(e['n']).group(1), itemcatalog.TYPES)          # the page names it by its type
            self.assertEqual(e['l'], 4)
        rejected = {e['id'] for e in json.load(open(NOTES + 'garments-rejected.json'))}
        self.assertEqual(len(rejected), 934)
        self.assertFalse(rejected & {e['id'] for e in itemcatalog.ITEMS})
        lucia, jason = set(items.clothing_ids('lucia')), set(items.clothing_ids('jason'))
        self.assertTrue({e['id'] for e in ks if e['c'] == 'L'} <= lucia)
        self.assertTrue({e['id'] for e in ks if e['c'] == 'J'} <= jason)


class Apply(unittest.TestCase):
    def test_add_and_unlock(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        some = [{'owner': who, 'item': g} for who, gs in KEPT.items() for g in gs]
        out, log = savedit.apply(b, {'items': {'add': some}})
        have = {c['key']: set(c['have']) for c in items.read(out)['characters']}
        for who in ('lucia', 'jason'):
            self.assertTrue(set(KEPT[who]) <= have[who])
        self.assertEqual(T.code(lambda: items.apply(b, {'add': [{'owner': 'jason', 'item': KEPT['lucia'][0]}]})), 'not_offered')
        self.assertEqual(savedit.apply(out, {'items': {'add': some}}), (out, []))
        # Unlock all clothing for both: every catalogue garment, the PS5-kept ones included, within the budget
        out, log = savedit.apply(b, {'items': items.clothing_choice()})
        st = items.clothing_status(out)
        self.assertEqual((st['lucia']['missing'], st['jason']['missing']), (0, 0))
        r = {c['key']: c for c in items.read(out)['characters']}
        for who in ('lucia', 'jason'):
            self.assertLessEqual(r[who]['items'], M.ITEM_MAX)
            self.assertTrue(set(items.clothing_ids(who)) <= set(r[who]['have']))

    def test_budget_still_holds(self):
        """A character with no room left: adding a PS5-kept garment is refused with item_limit, nothing written."""
        b = T.save()
        saved = items.ITEM_MAX, items.ITEM_HEADROOM
        try:
            items.ITEM_MAX, items.ITEM_HEADROOM = T.chars(b)['lucia']['items'], 0
            self.assertEqual(T.code(lambda: items.apply(b, {'add': [{'owner': 'lucia', 'item': KEPT['lucia'][0]}]})), 'item_limit')
        finally:
            items.ITEM_MAX, items.ITEM_HEADROOM = saved


if __name__ == '__main__':
    unittest.main()
