# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (vitherenegade, Discord, 9 Dec 2026, 1.56.0 on PS5 14.40): Lucia's piercings were back after "Fix Lucia's look
after a story hairstyle" and "Remove Lucia's hair, make-up and tattoos" both. The face piercings the shop sells are
main-list rows (an older Add everything put all 28 of Lucia's in) with a kit in her looks; the look fix takes the kits out
and leaves the rows, and Remove left every piercing row (engine/lookrepair.py SHOP PIERCINGS). Now:

- Remove takes the catalogue's main-list piercing rows out, each with its kits in every record of the character
  (lookrepair.take_out): her looks, a saved outfit and the outfit she has on; garments, the story outfits' earrings
  and the game's own (wardrobe-list) piercings stay, and the inventory is the one from before the rows were added;
- where a record holding one isn't written the game's way, the piercings stay, rows and kits, and the rest goes;
- take_out alone: only those kits, never a story earring, never Jason's records, nothing to do leaves the bytes;
- the page: Add everything leaves the main-list piercings out, the notes and labels are in all 14 languages.
On test_outfits' small synthetic save; nothing here comes from a real save."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import items
import lookrepair as L
import money as M
import player as P
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
BASE, HEAD = 0x44e21c90, 0x9b098d4e
STYLE, COLOUR = 0xae3555cf, 0x42a9a6b5                  # a barber style and colour of hers
LOOK, LOOK2 = 0x3db5f65a, 0x2750d0b2                    # her base look and another look with her hair
OUTFIT, WORN = 0x9dc7a0b3, 0x9d26590d                   # a saved-outfit slot, the game slot she has on
TOP = 0x239be3cc                                        # a garment
EAR = 0x4f4a1246                                        # Large Hoop Earrings: a story earring, a wardrobe-list piercing
FACE = sorted(h for h, e in items.ITEMS.items() if e['k'] == 'piercing' and e['l'] == 1 and 'L' in e['c'])
F1, F2, F3 = FACE[:3]                                    # three of the shop's face piercings (main list)
HAIR = [(HEAD, BASE), (STYLE, BASE), (COLOUR, BASE)]


def kits(b, who, slot):
    doc = json.loads(fl.Save(b).text(P.LOOKS))
    e = next(x for x in doc[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    r = next(r for r in e[P.K_SAVED] if int(r['$key'], 16) == slot)
    return [(int(k[P.K_KIT]['$data'], 16), int(k[P.K_KIT_STATE]['$data'], 16)) for k in r[P.K_KITS]]


def her_save(rows=(F1, F2, F3)):
    """(the save with her face piercing rows and kits, the same save before the rows were added). F1 in both looks and
    the outfit she has on, F2 in her base look and a saved outfit (with a story earring), F3 owned only, as Add
    everything leaves one. Jason wears F1 too, in a record of his."""
    app = T.appearance(lucia={LOOK: (HAIR + [(F1, BASE), (F2, BASE)], 0, 0), LOOK2: (HAIR + [(F1, BASE)], 0, 0),
                              OUTFIT: ([(TOP, BASE), (F2, BASE), (EAR, BASE)], T.OUTFIT, 0),
                              WORN: ([(TOP, BASE), (F1, BASE)], 0, 0)},
                       jason={LOOK: ([(F1, BASE), (TOP, BASE)], 0, 0)})
    b0 = T.save(lucia_owned=T.OWN, app=app)
    b = savedit.apply(b0, {'items': {'add': [{'owner': 'lucia', 'item': '%08x' % h} for h in rows]}})[0]
    return b, b0


class RemoveTakesThemOut(unittest.TestCase):
    def test_status_counts_the_rows(self):
        b, b0 = her_save()
        st = items.removable_status(b)['lucia']
        self.assertEqual((st['count'], st['byKind']), (3, {'piercing': 3}))
        self.assertEqual(set(st['items']), {'%08x' % h for h in (F1, F2, F3)})
        self.assertEqual(items.removable_status(b0)['lucia']['count'], 0)        # nothing to remove before the rows

    def test_rows_and_kits_go_together(self):
        b, b0 = her_save()
        out, log = savedit.apply(b, {'removeItems': items.remove_choice(b, 'lucia')})
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(b0)[M.SEC_INV])   # the rows: as before the add
        self.assertEqual(kits(out, 'lucia', LOOK), HAIR)
        self.assertEqual(kits(out, 'lucia', LOOK2), HAIR)
        self.assertEqual(kits(out, 'lucia', OUTFIT), [(TOP, BASE), (EAR, BASE)])   # the garment and the story earring stay
        self.assertEqual(kits(out, 'lucia', WORN), [(TOP, BASE)])
        self.assertEqual(kits(out, 'jason', LOOK), kits(b, 'jason', LOOK))         # Jason: as he was
        self.assertEqual(items.removable_status(out)['lucia']['count'], 0)
        self.assertEqual(L.read(out)['lucia'], [])                                 # nothing left for the look fix
        rm = next(x for x in log if x.get('removed'))
        self.assertEqual(rm['removed'], {'piercing': 3})
        pl = next(x for x in log if x.get('step') == 'piercings')
        self.assertEqual((pl['label'], pl['from'], pl['kits'], pl['records'], pl['experimental']),
                         ('Piercings taken off (Lucia)', 5, sorted('%08x' % h for h in (F1, F2)),
                          sorted('%08x' % r for r in (LOOK, LOOK2, OUTFIT, WORN)), True))
        s0, s1 = fl.Save(b), fl.Save(out)
        for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
            if i not in (s0.index(M.SEC_INV), s0.index(P.LOOKS)):
                self.assertEqual(x, y)
        again, log2 = savedit.apply(out, {'removeItems': items.remove_choice(out, 'lucia')})
        self.assertEqual((again, [x for x in log2 if x.get('what') == 'items']), (out, []))

    def test_with_the_look_fix_in_the_same_edit(self):
        b, b0 = her_save()
        out, _ = savedit.apply(b, {'removeItems': items.remove_choice(b, 'lucia'), 'storyHair': {'lucia': {'repair': True}}})
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(b0)[M.SEC_INV])
        self.assertEqual(kits(out, 'lucia', LOOK), HAIR)
        self.assertEqual(L.read(out)['lucia'], [])

    def test_the_look_fix_alone_leaves_the_rows(self):
        # what vitherenegade had after the fix: the kits gone from her looks and outfits, the three rows still there
        b, _ = her_save()
        out, _ = L.apply(b)
        self.assertEqual(kits(out, 'lucia', LOOK), HAIR)
        self.assertEqual(items.removable_status(out)['lucia']['byKind'], {'piercing': 3})

    def test_a_record_not_written_the_games_way_keeps_them(self):
        b, _ = her_save()
        nails = next(e['id'] for e in items.itemcatalog.ITEMS if e['k'] == 'nail_polish' and 'L' in e['c'])
        b = savedit.apply(b, {'items': {'add': [{'owner': 'lucia', 'item': nails}]}})[0]
        s = fl.Save(b)
        t = s.text(P.LOOKS)
        kit = b'{"$0x65121749":{"$data":"0x%08x"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}' % F1
        i = t.index(kit, t.index(b'"0x%08x"' % LOOK2, t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])))
        s.set_text(P.LOOKS, t[:i] + b'{"$0x3eaddcd7":{"$data":"0x44e21c90"},"$0x65121749":{"$data":"0x%08x"}}' % F1 + t[i + len(kit):])
        odd = s.build()
        out, log = savedit.apply(odd, {'removeItems': items.remove_choice(odd, 'lucia')})
        st = items.removable_status(out)['lucia']
        self.assertEqual(st['byKind'], {'piercing': 3})                            # the piercings: rows kept
        self.assertEqual(fl.Save(out).text(P.LOOKS), fl.Save(odd).text(P.LOOKS))   # and every kit
        left = next(x for x in log if x.get('step') == 'piercings')
        self.assertEqual((left['label'], left['reason'], left['detail']), ('Piercings left as they are (Lucia)', 'look_layout', '%08x' % LOOK2))
        self.assertEqual(next(x for x in log if x.get('removed'))['removed'], {'nail_polish': 1})   # the rest still goes

    def test_wardrobe_list_piercings_are_never_taken(self):
        b0 = T.save(lucia_owned=T.OWN + ['%08x' % EAR], app=T.appearance(lucia={WORN: ([(TOP, BASE), (EAR, BASE)], 0, 0)}))
        self.assertEqual(items.removable_status(b0)['lucia']['count'], 0)
        out, _ = items.remove(b0, {'remove': [{'owner': 'lucia', 'item': '%08x' % EAR}]})   # asked for: no main-list row
        self.assertEqual(out, b0)


class TakeOut(unittest.TestCase):
    def test_only_those_kits(self):
        b, _ = her_save()
        out, gone = L.take_out(b, 'lucia', {F2, EAR})            # a story earring is never taken out
        self.assertEqual(sorted(gone), sorted([(LOOK, F2), (OUTFIT, F2)]))
        self.assertEqual(kits(out, 'lucia', OUTFIT), [(TOP, BASE), (EAR, BASE)])
        self.assertEqual(kits(out, 'lucia', LOOK), HAIR + [(F1, BASE)])
        self.assertEqual(kits(out, 'jason', LOOK), kits(b, 'jason', LOOK))
        self.assertEqual(L.take_out(out, 'lucia', {F2}), (out, []))
        self.assertEqual(L.take_out(b, 'lucia', {F3}), (b, []))   # owned, worn nowhere
        self.assertEqual(L.take_out(b, 'lucia', set()), (b, []))


class Page(unittest.TestCase):
    def test_add_everything_leaves_them_out(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        bulk = js.split('const wdBulkOK = ', 1)[1].split(';', 1)[0]
        self.assertIn("!(e.k === 'piercing' && e.l === 1)", bulk)
        self.assertIn("['piercing', 'piercings']", js)                            # the Remove note's count

    def test_strings_in_every_language(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        keys = ['It leaves out the piercings the shop sells too: add the ones you want one at a time.',
                'Piercings now come out too, each together with the part of every look and outfit that wears it, so none '
                'stays on once its row is gone. Buy the ones you want again in the game.',
                'She also has piercings in her inventory, which an older “Add everything” may have put there, and this fix '
                'leaves them there. If piercings keep coming back after it, use “Remove Lucia’s hair, make-up and tattoos” '
                'under Tools & hair: it takes them out together with the part of her looks and outfits that wears them.']
        for k in keys:
            self.assertIn(k, js)
        engine = (ROOT / 'engine' / 'items.py').read_text('utf-8')
        labels = ['Piercings taken off (%s)', 'Piercings left as they are (%s)']
        for k in labels:
            self.assertIn("'%s' %% NAME[who]" % k, engine)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for k in keys + [x % w for x in labels for w in ('Lucia', 'Jason')]:
                self.assertTrue(d.get(k), (lang, k[:50]))
                self.assertNotIn('—', d[k])


if __name__ == '__main__':
    unittest.main()
