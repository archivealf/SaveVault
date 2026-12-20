"""Unlocking every garment and every outfit for Lucia and Jason (items.clothing_ids / clothing_choice / clothing_status with
outfits.py's 'all'), on test_outfits' small synthetic save (nothing here comes from a real save): a garment is owned exactly
when the character has a wardrobe-list row for it, one edit gives both characters every catalogue garment, the outfits'
garments come with them, the same edit again changes nothing, and a character whose inventory can't be read is refused."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import itemcatalog
import items
import outfitdata as D
import outfits as O
import savedit
import test_outfits as T


class Data(unittest.TestCase):
    def test_ids(self):
        for who, code in (('lucia', 'L'), ('jason', 'J')):
            ids = items.clothing_ids(who)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(len(ids) > 1300)
            for i in ids:
                e = items.ITEMS[int(i, 16)]
                self.assertEqual(e['l'], 4)                                            # the wardrobe list only
                self.assertIn(code, e['c'])                                            # never the other sex's garment
                self.assertIn(e['k'], ('clothing', 'piercing'))
            self.assertEqual(len(ids), sum(1 for e in itemcatalog.ITEMS if e['l'] == 4 and code in e['c']
                                           and 'itemdb' not in e['tg']))          # 1.52.0: untested rows, one at a time

    def test_outfit_garments_are_covered(self):
        # every catalogue garment an outfit holds is among the garments one unlock gives (1.53.0: not the story outfits',
        # the game's own looks, which hold items the item database alone has: Saved outfits adds those with the outfit)
        for who in ('lucia', 'jason'):
            ids = set(items.clothing_ids(who))
            for o in D.OUTFITS:
                if o['who'] == who and not o.get('story'):
                    for g, _ in o['kits']:
                        if O._catalog(g, who):
                            self.assertIn(g, ids if items.ITEMS[int(g, 16)]['l'] == 4 else ids | {g})

    def test_choice(self):
        both = items.clothing_choice()['add']
        self.assertEqual(len(both), len(items.clothing_ids('lucia')) + len(items.clothing_ids('jason')))
        self.assertEqual({a['owner'] for a in both}, {'lucia', 'jason'})
        self.assertEqual({a['owner'] for a in items.clothing_choice('jason')['add']}, {'jason'})


class Unlock(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def test_status_before_after(self):
        st = items.clothing_status(self.b)
        self.assertEqual((st['lucia']['owned'], st['jason']['owned']), (2, 0))
        self.assertEqual(st['lucia']['missing'], st['lucia']['total'] - 2)
        out, log = savedit.apply(self.b, {'items': items.clothing_choice()})
        st = items.clothing_status(out)
        for who in ('lucia', 'jason'):
            self.assertEqual(st[who]['missing'], 0)
            self.assertEqual(st[who]['owned'], st[who]['total'])
        self.assertEqual({x['character'] for x in log if x['what'] == 'items'}, {'lucia', 'jason'})
        again, log2 = savedit.apply(out, {'items': items.clothing_choice()})
        self.assertEqual(again, out)                                                   # nothing is added twice
        self.assertEqual(log2, [])

    def test_one_character(self):
        out, _ = savedit.apply(self.b, {'items': items.clothing_choice('jason')})
        st = items.clothing_status(out)
        self.assertEqual(st['jason']['missing'], 0)
        self.assertEqual(st['lucia']['owned'], 2)                                      # Lucia untouched

    def test_clothing_and_outfits_together(self):
        out, log = savedit.apply(self.b, {'items': items.clothing_choice(), 'outfits': {'lucia': 'all', 'jason': 'all'}})
        c = T.chars(out)
        self.assertEqual((c['lucia']['free'], c['jason']['free']), (0, 0))              # all 11 outfit slots a character
        for who in ('lucia', 'jason'):
            for o in c[who]['outfits']:
                if o.get('story'):                          # the story outfits (1.53.0): 'all' leaves them out
                    continue
                for g in o['garments']:
                    if g['catalog']:
                        self.assertTrue(g['owned'])                                     # every garment an outfit can own is owned
        self.assertEqual(items.clothing_status(out)['lucia']['missing'], 0)
        again, log2 = savedit.apply(out, {'items': items.clothing_choice(), 'outfits': {'lucia': 'all', 'jason': 'all'}})
        self.assertEqual(again, out)
        self.assertEqual(log2, [])
        # the section reads back as the old one plus the rows: still parses, container rebuilt
        self.assertTrue(fl.Save(out).text(O.SEC))

    def test_refused_inventory(self):
        bad = T.save(lucia_owned=T.OWN)
        s = fl.Save(bad)
        s.set_text(items.SEC, s.text(items.SEC).replace(b'"$0xd3f59a5e"', b'"$0xd3f59a5f"', 1))
        broken = s.build()
        self.assertEqual({w: v.get('problem') for w, v in items.clothing_status(broken).items()},
                         {'lucia': 'items_layout', 'jason': 'items_layout'})


if __name__ == '__main__':
    unittest.main()
