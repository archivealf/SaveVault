# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""piercings-160 (vitherenegade, Discord thread 1581357668646256793, about 1.59.x on a PS5): "full face piercings during
NPC swaps as well as a ponytail given to the character", and the same "during hairstyle changes to Lucia in Save
Garage". 1.59.2's hair fix (test_hairfix_160) takes her one barber hairstyle row out beside hair the barber doesn't
sell; three paths still left the shape (engine/barber.py SEVERAL HAIRSTYLE ROWS, items.py ONE HAIR ROW, charlooks.py
THE BARBER'S HAIRSTYLE ROW):
* several rows (an older Add everything, or a second row the Hair category added) were left beside the look's hair;
* the Wardrobe's Hair category (and Add by item code) put a second hairstyle row in, or one beside a story style;
* "Put back" put the kept row back beside hair the barber doesn't sell when the kept copy already held that shape.
And the page says how many of the shop's face piercings she owns past what a player buys (the piercings that come on
with a hair change, lookrepair.py SHOP PIERCINGS)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import re
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import barber as BB
import charlooks as L
import featurelib as fl
import guns
import items
import money
import savedit
import storyhair as SH

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
SAVES = pathlib.Path('/home/helm/projects/gta-6-save/saves')
SEVERAL = SAVES / 'SARC0000 (2)'          # an edited save: six hairstyle rows and five hair colour rows for Lucia
EARLY = SAVES / 'SARC0005'                # game-written: one row, a6beb8f3, and her looks wear it
PS5_ZIP = SAVES / 'Grand_Theft_Auto_VI_PPSA01547_dec_MANDY.zip'
SIX = ['9ab945d0', '41dd638c', 'ae3555cf', 'bd0ee48c', 'deea2f5c', 'e5b081a3']
BARBER_STYLE = '090ccd62'                 # a catalogue hairstyle of Lucia's ("Sleek Braided Cornrows")


def rows(b, who='lucia'):
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    st = BB._state(invs, who)
    return {k: ['%08x' % r['item'] for r in BB._rows(st, sl)] for k, sl in BB.SLOT.items()}


def look(b, who='lucia', **c):
    return L.apply(b, {'experimental': True, who: c})


def others_same(a, z, *keep):
    s0, s1 = fl.Save(a), fl.Save(z)
    idx = {s0.index(k) for k in keep}
    return len(s0.secs) == len(s1.secs) and all(x == y for i, (x, y) in enumerate(zip(s0.secs, s1.secs)) if i not in idx)


@unittest.skipUnless(SEVERAL.exists(), 'the saves are not on this machine')
class SeveralRows(unittest.TestCase):
    def setUp(self):
        self.b = SEVERAL.read_bytes()
        self.assertEqual(rows(self.b)['style'], SIX)

    def test_a_look_with_hair_takes_them_all_out(self):
        before = rows(self.b)
        for pid in ('vicki', 'mandy', 'andy'):
            out, log = look(self.b, preset=pid)
            self.assertEqual(rows(out), {**before, 'style': []}, pid)          # the colour rows stay
            self.assertEqual(log[0]['styleRow'], 'out')
            self.assertEqual(log[0]['styleItems'], SIX)
            self.assertIn('6 barber hairstyle rows came out of her inventory', log[0]['note'])
            self.assertEqual(look(out, preset=pid), (out, []), pid)             # the same edit again changes nothing
            self.assertTrue(others_same(self.b, out, L.LOOKS, money.SEC_INV))

    def test_without_hair_they_stay(self):
        out, log = look(self.b, preset='mandy', parts=['face', 'body'])
        self.assertEqual(rows(out), rows(self.b))
        self.assertNotIn('styleRow', log[0])

    def test_story_hairstyles_and_the_barber(self):
        for f in (SH.apply, BB.apply):
            out, log = f(self.b, {'lucia': {'style': 'a187dec1'}})
            self.assertEqual(rows(out)['style'], [], f.__module__)
            entry = next(x for x in log if x.get('styleRow'))
            self.assertEqual((entry['styleRow'], entry['styleItems']), ('out', SIX))
            self.assertEqual(f(out, {'lucia': {'style': 'a187dec1'}}), (out, []), f.__module__)

    def test_a_row_naming_the_kept_style_stays(self):
        t = fl.Save(self.b).text(money.SEC_INV)
        t2, kept, why = BB.cut_style(t, 'lucia', {'bd0ee48c'})
        self.assertEqual(kept['items'], [x for x in SIX if x != 'bd0ee48c'])
        self.assertEqual(BB.style_row(t2, 'lucia')[0]['item'], 'bd0ee48c')
        self.assertEqual(BB.cut_style(t2, 'lucia', {'bd0ee48c'}), (t2, None, 'same'))

    def test_put_back_leaves_them_out(self):
        own = L.read(self.b)['characters']['lucia']['own']
        self.assertNotIn('barber', own)                                         # several rows: no copy to put back
        out, _ = look(self.b, preset='vicki')
        back, log = look(out, restore=own)
        self.assertEqual(fl.Save(back).text(L.LOOKS), fl.Save(self.b).text(L.LOOKS))
        self.assertEqual(rows(back)['style'], [])

    def test_a_barber_style_is_still_refused(self):
        with self.assertRaises(fl.FeatureError) as e:
            BB.apply(self.b, {'lucia': {'style': BARBER_STYLE}})
        self.assertEqual(str(e.exception), 'several_rows')


@unittest.skipUnless(EARLY.exists() and PS5_ZIP.exists(), 'the saves are not on this machine')
class PutBack(unittest.TestCase):
    def test_a_row_naming_her_own_hair_comes_back_byte_for_byte(self):
        b = EARLY.read_bytes()
        own = L.read(b)['characters']['lucia']['own']
        self.assertEqual(own['barber']['item'], 'a6beb8f3')
        self.assertTrue(L.wears_row('lucia', {int(k, 16): [tuple(x) for x in v] for k, v in own['records'].items()},
                                    'a6beb8f3'))
        out, _ = look(b, preset='vicki')
        self.assertEqual(rows(out)['style'], [])
        back, log = look(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(log[0]['styleRow'], 'back')

    def test_not_beside_a_story_style(self):
        with zipfile.ZipFile(PS5_ZIP) as z:
            b = z.read('sdimg_SAVEDATASARC0002/SARC0002')                       # Chapter 2 waves beside row 1b4dbfc8
        own = L.read(b)['characters']['lucia']['own']
        recs = {int(k, 16): [tuple(x) for x in v] for k, v in own['records'].items()}
        self.assertFalse(L.wears_row('lucia', recs, '1b4dbfc8'))
        out, _ = look(b, preset='andy')
        back, log = look(out, restore=own)
        self.assertEqual(fl.Save(back).text(L.LOOKS), fl.Save(b).text(L.LOOKS))
        self.assertEqual(rows(back), {**rows(b), 'style': []})
        self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('left', '1b4dbfc8'))
        self.assertIn('was left out', log[0]['note'])
        self.assertEqual(look(back, restore=own), (back, []))
        self.assertTrue(others_same(b, back, L.LOOKS, money.SEC_INV))

    def test_no_styles_in_the_copy_puts_it_back(self):
        self.assertTrue(L.wears_row('lucia', {0x3db5f65a: [('11111111', '44e21c90')]}, '1b4dbfc8'))


@unittest.skipUnless(EARLY.exists(), 'the saves are not on this machine')
class OneHairRow(unittest.TestCase):
    def add(self, b, item, who='lucia'):
        return savedit.apply(b, {'items': {'add': [{'owner': who, 'item': item}]}})

    def test_not_beside_the_one_she_has(self):
        b = EARLY.read_bytes()
        out, log = self.add(b, BARBER_STYLE)
        self.assertEqual(rows(out), rows(b))
        left = next(x for x in log if x.get('step') == 'barber_slot')
        self.assertEqual((left['character'], left['items'], left['leftOut']), ('lucia', [BARBER_STYLE], 1))
        self.assertEqual(left['label'], 'Hair left out (Lucia), pick it in the Barber, which puts it on her looks too: '
                         + items._item_name(int(BARBER_STYLE, 16)))

    def test_not_beside_a_story_style(self):
        b, _ = SH.apply(EARLY.read_bytes(), {'lucia': {'style': 'a187dec1'}})
        self.assertEqual(rows(b)['style'], [])
        out, log = self.add(b, BARBER_STYLE)
        self.assertEqual(rows(out)['style'], [])
        self.assertTrue(any(x.get('step') == 'barber_slot' for x in log))

    def test_a_hair_colour_beside_hers(self):
        b = EARLY.read_bytes()
        colour = next('%08x' % h for h, e in items.ITEMS.items() if e['k'] == 'hair' and e['s'] in (0xc428c925, 'c428c925')
                      and items.WHO_CODE['lucia'] in e['c'] and '%08x' % h not in rows(b)['colour'])
        out, log = self.add(b, colour)
        self.assertEqual(rows(out)['colour'], rows(b)['colour'])

    def test_the_style_her_looks_wear_goes_in_where_no_row_is(self):
        b0 = EARLY.read_bytes()
        b, _ = BB.apply(b0, {'lucia': {'style': BARBER_STYLE}})              # the barber: row and looks
        self.assertEqual(rows(b)['style'], [BARBER_STYLE])
        t = fl.Save(b).text(money.SEC_INV)
        t2, kept, _ = BB.cut_style(t, 'lucia')
        s = fl.Save(b)
        s.set_text(money.SEC_INV, t2)
        b2 = s.build()                                                         # her looks wear it, no row
        out, log = self.add(b2, BARBER_STYLE)
        self.assertEqual(rows(out)['style'], [BARBER_STYLE])

    def test_items_apply_alone_as_before(self):
        """Only the Wardrobe's adds (worn_guard) follow the rule; other callers of items.apply are as they were."""
        b = EARLY.read_bytes()
        out, _ = items.apply(b, {'add': [{'owner': 'lucia', 'item': BARBER_STYLE}]})
        self.assertEqual(rows(out)['style'], rows(b)['style'] + [BARBER_STYLE])


@unittest.skipUnless(PS5_ZIP.exists() and EARLY.exists(), 'the saves are not on this machine')
class PiercingRows(unittest.TestCase):
    def test_counted(self):
        with zipfile.ZipFile(PS5_ZIP) as z:
            b = z.read('sdimg_SAVEDATASARC0002/SARC0002')                       # all 28 (an older Add everything)
        self.assertEqual(L.read(b)['characters']['lucia']['piercingRows'], 28)
        self.assertEqual(next(c for c in BB.read(b)['characters'] if c['key'] == 'lucia')['piercingRows'], 28)
        self.assertNotIn('piercingRows', L.read(EARLY.read_bytes())['characters']['lucia'])
        self.assertEqual(L.PIERCINGS_MAX, 5)


CL_PIERCE = ('Lucia owns ${n} face piercings from the shop, more than a player buys: an older Add everything put them '
             'in. Players saw them all come on her face after a hair change. Take them out first with “Remove Lucia’s '
             'hair, make-up and tattoos” under Tools & hair.')
WD_HAIR_ROW = ('A hairstyle or hair colour isn’t added when {w} already has one, nor a hairstyle while {p} wears hair '
               'the barber doesn’t sell: the save is left as it is for those. Use the Barber, which puts it on {q} '
               'looks too.')


class Page(unittest.TestCase):
    def test_the_notes(self):
        self.assertIn('const CL_PIERCE = n => `%s`;' % CL_PIERCE, APP)
        self.assertIn('const CL_PIERCE_MAX = 5;', APP)
        self.assertIn("+ clPierceHtml(c) : '';", APP)                      # under the parts while Hair is ticked
        self.assertIn("const pierce = who === 'lucia' ? clPierceHtml(c) : '';", APP)   # and on the Barber
        self.assertIn('clPartsHtml(who, list, pick, on, c)', APP)
        self.assertIn('clPartsHtml(who, list, pick, on || !!pick, c)', APP)
        for w, p, q in (('Lucia', 'she', 'her'), ('Jason', 'he', 'his')):
            self.assertIn(WD_HAIR_ROW.format(w=w, p=p, q=q), APP)

    def test_translated(self):
        split = re.compile(r'(?<=[.!?…:])\s+(?=[A-Z0-9"“\'‘$(¡¿])')
        texts = [CL_PIERCE.replace('${n}', '{0}')] + [WD_HAIR_ROW.format(w=w, p=p, q=q) for w, p, q in
                                                     (('Lucia', 'she', 'her'), ('Jason', 'he', 'his'))]
        texts += [x.replace('%s', '{0}') for x in items.HAIR_LEFT.values()]
        keys = [k for t in texts for k in split.split(t)]
        import json
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (lang, k))
                self.assertNotIn('\u2014', d[k], (lang, k))
        for t in texts:
            self.assertNotIn('\u2014', t)


if __name__ == '__main__':
    unittest.main()
