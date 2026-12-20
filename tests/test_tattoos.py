"""Tattoos (engine/tattoos.py, 1.55.0): every tattoo the parlours sell, per character, written the way the game writes a
bought one. The choice and pool checks run everywhere; the writes run on players' game-written saves on the
development machine (skipped where they aren't):
  saves/SARC0000 (2)                Lucia 17 tattoos, Jason 16, game-written
  saves/SARC0005 (1)                Jason owns the Wreath (Colored) among 13, game-written
  saves/20261206-175125.zip slot 0  each character's only tattoo is "Significant Other"; Jason's was the last thing he
                                    got, so taking it out and putting it back must give the game's own bytes
  saves/SARC0000 (3)                28 tattoo rows and no kit (Save Garage's old "Add everything")
"""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest
import zipfile

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import items
import money
import tattoodata as TD
import tattoos as TT

SAVES = '/home/helm/projects/gta-6-save/saves/'
MANY = SAVES + 'SARC0000 (2)'          # Lucia 17, Jason 16 tattoos
OWNS = SAVES + 'SARC0005 (1)'          # Jason owns f2fb1fc8
ROWS_ONLY = SAVES + 'SARC0000 (3)'     # 28 rows, no kit
ZIP, ZIP_SLOT = SAVES + '20261206-175125.zip', '20261206-175125/dec/sdimg_SAVEDATASARC0000/SARC0000'
COLORED, SHADED, OUTLINE, LABEL = 'f2fb1fc8', '444bc268', '331e200d', '82b672d2'
SO_LUCIA, SO_JASON = '2d1479a3', '125e4a37'   # "Significant Other", one per character
VICE_WREATH = 'daf5130d'


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


def detail(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return getattr(e, 'detail', None)


def tattoo_rows(b, who='jason'):
    """[(item, qty, flag)] of the character's main-list tattoo rows, in list order."""
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    L = invs[guns.NTH[who]][guns.LISTS[0]]
    col = lambda k: items._column(L[k])
    return [(i & fl.M32, q, f) for i, s, q, f in zip(col(money.K_ITEM), col(money.K_SLOT), col(money.K_QTY), col(money.K_FLAG))
            if s & fl.M32 == TT.SLOT]


def look_kits(b, who='jason'):
    pl = fl.payload(fl.Save(b).text(TT.LOOKS), TT.LOOKS)
    kh = lambda x: int(x['$data'] if isinstance(x, dict) else x, 16)
    e = next(x for x in pl[TT.K_OUTFITS] if kh(x['$key']) == TT.P.OUTFIT_KEY[who])
    return {kh(r['$key']): [(kh(k[TT.K_KIT]), kh(k[TT.K_STATE])) for k in r[TT.K_KITS]] for r in e[TT.K_SAVED]}


def sections_except(b0, b1, edited):
    s0, s1 = fl.Save(b0), fl.Save(b1)
    return [('%08x' % (e[0] & fl.M32)) for e, a, z in zip(s0.ents, s0.secs, s1.secs) if e[0] & fl.M32 not in edited and a != z]


class Data(unittest.TestCase):
    def test_pools_are_the_parlours_and_never_shared(self):
        by = {w: [i for i, t in TD.TATTOOS.items() if t[0] == w] for w in TT.WHO}
        self.assertEqual((len(by['lucia']), len(by['jason'])), (380, 392))
        self.assertFalse(set(by['lucia']) & set(by['jason']))
        self.assertEqual(len(TT.OFFER), 772)
        self.assertEqual(TD.UNNAMED, {'lucia': 42, 'jason': 43})

    def test_names_and_styles(self):
        o = TT.OFFER
        self.assertEqual([TT.label(o[int(x, 16)]) for x in (COLORED, SHADED, OUTLINE)],
                         ['Wreath (Colored)', 'Wreath (Shaded)', 'Wreath (Outline)'])
        self.assertEqual((o[int(SO_LUCIA, 16)]['who'], o[int(SO_JASON, 16)]['who']), ('lucia', 'jason'))
        self.assertEqual(o[int(SO_LUCIA, 16)]['name'], 'Significant Other')
        self.assertEqual(o[int(VICE_WREATH, 16)]['name'], 'Vice Wreath')   # another design, still sold
        self.assertTrue(all(x['style'] in (None,) + TD.STYLES for x in o.values()))

    def test_the_wreath_is_jasons_and_retired(self):
        for h in (COLORED, SHADED, OUTLINE):
            x = TT.OFFER[int(h, 16)]
            self.assertEqual(x['who'], 'jason')
            self.assertTrue(x['retired'])
            self.assertFalse(x['shelf'])

    def test_seen_is_a_subset_and_marks_the_game_way(self):
        self.assertEqual(len(TT.SEEN), 100)
        self.assertTrue(TT.SEEN <= set(TT.OFFER))
        self.assertEqual({o['way'] for o in TT.OFFER.values() if o['seen']}, {'game'})
        self.assertEqual({o['way'] for o in TT.OFFER.values() if not o['seen']}, {'experimental'})
        self.assertEqual(TT.OFFER[int(COLORED, 16)]['way'], 'game')
        self.assertEqual(TT.OFFER[int(SHADED, 16)]['way'], 'experimental')

    def test_the_catalogue_tattoos_are_in_the_pools(self):
        # the 35 tattoos the item catalogue offered (as a row only) are all in one of the pools
        cat = {h for h, e in items.ITEMS.items() if e['k'] == 'tattoo'}
        self.assertEqual(len(cat), 35)
        self.assertTrue(cat <= set(TT.OFFER))


class Choice(unittest.TestCase):
    def test_each_character_gets_their_own_pool(self):
        self.assertEqual(TT._choice({'add': [{'owner': 'jason', 'item': COLORED}, {'owner': 'lucia', 'item': SO_LUCIA}]}),
                         ([('jason', 0xf2fb1fc8), ('lucia', 0x2d1479a3)], []))
        self.assertEqual(TT._choice({'remove': [{'owner': 'jason', 'item': SO_JASON}]}), ([], [('jason', 0x125e4a37)]))

    def test_another_characters_tattoo_is_refused_plainly(self):
        f = lambda: TT._choice({'add': [{'owner': 'lucia', 'item': SO_JASON}]})
        self.assertEqual(code(f), 'not_offered')
        self.assertEqual(detail(f), "Significant Other is one of Jason's tattoos: Lucia's tattoo parlours don't sell it, so it isn't added")
        f = lambda: TT._choice({'add': [{'owner': 'lucia', 'item': COLORED}]})
        self.assertIn("Wreath (Colored) is one of Jason's tattoos", detail(f))
        # taking one off isn't limited to the character's own pool (tatfix-155: an old "Add everything" gave Jason
        # Lucia's tattoos); _remove only takes out a tattoo the character has (tests/test_tatfix_155.py)
        self.assertEqual(TT._choice({'remove': [{'owner': 'jason', 'item': SO_LUCIA}]}), ([], [('jason', 0x2d1479a3)]))
        f = lambda: TT._choice({'remove': [{'owner': 'jason', 'item': LABEL}]})
        self.assertEqual(code(f), 'not_offered')

    def test_not_a_tattoo(self):
        self.assertEqual(code(lambda: TT._choice({'add': [{'owner': 'jason', 'item': '12345678'}]})), 'not_offered')
        self.assertEqual(code(lambda: TT._choice({'add': [{'owner': 'jason', 'item': LABEL}]})), 'not_offered')
        self.assertIn('text label of the Wreath', detail(lambda: TT._choice({'add': [{'owner': 'jason', 'item': LABEL}]})))
        self.assertNotIn(0x82b672d2, TT.OFFER)

    def test_bad_requests(self):
        for c in ([], {'add': {}}, {'wear': []}, {'add': [{'owner': 'jason'}]}, {'add': [{'owner': 'nobody', 'item': COLORED}]},
                  {'add': [{'owner': 'jason', 'item': 'zz'}]}, {'add': [{'owner': 'jason', 'item': COLORED, 'x': 1}]},
                  {'add': [{'owner': 'jason', 'item': COLORED}], 'remove': [{'owner': 'jason', 'item': COLORED}]}):
            self.assertEqual(code(lambda: TT._choice(c)), 'bad_request', c)

    def test_the_page_body_reaches_savedit(self):
        import app
        body = {'tattoos': {'add': [{'owner': 'lucia', 'item': SO_LUCIA}], 'remove': [{'owner': 'jason', 'item': COLORED}]}}
        self.assertEqual(app.patch_edits(body)['tattoos'], body['tattoos'])
        with self.assertRaises(ValueError):
            app.patch_edits({'tattoos': ['bad']})

    def test_once_each(self):
        e = {'owner': 'jason', 'item': COLORED}
        self.assertEqual(TT._choice({'add': [e, e]}), ([('jason', 0xf2fb1fc8)], []))


@unittest.skipUnless(all(os.path.exists(p) for p in (MANY, OWNS, ROWS_ONLY, ZIP)), "the players' saves aren't on this machine")
class GameSaves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.many = open(MANY, 'rb').read()
        cls.owns = open(OWNS, 'rb').read()
        cls.rows_only = open(ROWS_ONLY, 'rb').read()
        cls.z0 = zipfile.ZipFile(ZIP).read(ZIP_SLOT)

    def test_read_matches_the_game_written_saves(self):
        r = TT.read(self.owns)
        self.assertIsNone(r['problem'])
        j = r['characters']['jason']
        self.assertIsNone(j['problem'])
        self.assertEqual(j['have'][COLORED], {'owned': True, 'worn': True, 'flag': False})
        self.assertNotIn(SHADED, j['have'])
        self.assertEqual(len(j['have']), 13)
        self.assertEqual(sum(1 for v in j['have'].values() if v['flag']), 1)
        r = TT.read(self.many)
        for who, n in (('lucia', 17), ('jason', 16)):
            c = r['characters'][who]
            self.assertEqual((len(c['have']), c['other']), (n, []))
            self.assertTrue(all(v['owned'] and v['worn'] for v in c['have'].values()))
            self.assertEqual(c['looks'], ['13cbed55', '2750d0b2', '3db5f65a'])

    def test_read_shows_rows_without_kits(self):
        c = TT.read(self.rows_only)['characters']['jason']
        self.assertEqual(len(c['have']) + len(c['other']), 28)
        self.assertTrue(all(v['owned'] and not v['worn'] for v in c['have'].values()))

    def test_round_trip_with_read_back(self):
        """Two tattoos per character added, read back, every byte outside the two sections the same, then taken off
        again: the sections are the game's again."""
        b = self.many
        lucia_new = ['00694392', SO_LUCIA]                  # Goldfish & Koi, Significant Other
        jason_new = [COLORED, SO_JASON]
        before = {w: tattoo_rows(b, w) for w in TT.WHO}
        choice = {'add': [{'owner': 'lucia', 'item': x} for x in lucia_new] + [{'owner': 'jason', 'item': x} for x in jason_new]}
        out, log = TT.apply(b, choice)
        self.assertEqual([x['item'] for x in log], lucia_new + jason_new)
        self.assertEqual(sections_except(b, out, {money.SEC_INV, TT.LOOKS}), [])
        r = TT.read(out)
        for who, new in (('lucia', lucia_new), ('jason', jason_new)):
            c = r['characters'][who]
            for x in new:
                self.assertEqual(c['have'][x], {'owned': True, 'worn': True, 'flag': x == new[-1]})
            rows = tattoo_rows(out, who)
            self.assertEqual(len(rows), len(before[who]) + 2)
            # the rows go right after the character's other tattoos (the wardrobe's last main-list children here)
            self.assertEqual([i for i, _, _ in rows], [i for i, _, _ in before[who]] + [int(x, 16) for x in new])
            self.assertEqual([f for _, _, f in rows], [False] * (len(rows) - 1) + [True])   # the flag moved to the last
            self.assertEqual({q for _, q, _ in rows}, {1})
            kits = look_kits(out, who)
            for rec in TT.LOOK_RECORDS:
                self.assertEqual(kits[rec][-2:], [(int(x, 16), TT.BASE) for x in new])   # at the end, in order
            self.assertFalse(any(k == int(new[0], 16) for k, _ in kits.get(0xa714bf1a, [])))
        self.assertEqual(TT.apply(out, choice), (out, []))     # again: nothing to do
        back, log2 = TT.apply(out, {'remove': choice['add']})
        self.assertEqual(len(log2), 4)
        self.assertEqual(sections_except(b, back, set()), [])  # the game's sections again, byte for byte

    def test_the_game_own_way_byte_for_byte(self):
        """Jason's "Significant Other" was the last thing he got in this save: taken out of the inventory and the
        looks it follows, then added back, the save is the game's own, byte for byte, but for the row's GUID (which the
        console draws from its own counter; Save Garage takes the next free one in the console's pattern). The look
        765d2dbe, where the story put it with a few garments, isn't touched by an add, so it stays in the "before"."""
        b = self.z0
        h = int(SO_JASON, 16)
        before, _ = TT._remove(b, [('jason', h)], only=TT.FOLLOW_RECORDS)
        self.assertEqual(tattoo_rows(before), [])
        after, log = TT.apply(before, {'add': [{'owner': 'jason', 'item': SO_JASON}]})
        self.assertEqual(log[0]['way'], 'game')
        _, i0 = guns._inventories(fl.Save(b).text(money.SEC_INV))
        _, i1 = guns._inventories(fl.Save(after).text(money.SEC_INV))
        g0 = items._column(i0[guns.NTH['jason']][guns.LISTS[0]][money.K_GUID])
        g1 = items._column(i1[guns.NTH['jason']][guns.LISTS[0]][money.K_GUID])
        diff = [i for i, (x, y) in enumerate(zip(g0, g1)) if x != y]
        self.assertEqual((len(g0), len(g1), diff), (len(g0), len(g0), [8]))
        s = fl.Save(after)
        s.set_text(money.SEC_INV, s.text(money.SEC_INV).replace(b'%d' % g1[8], b'%d' % g0[8]))
        self.assertEqual(s.build(), b)

    def test_rows_without_kits_get_their_kits(self):
        b = self.rows_only
        c = TT.read(b)['characters']['jason']
        pick = sorted(c['have'])[:2]
        out, log = TT.apply(b, {'add': [{'owner': 'jason', 'item': x} for x in pick]})
        self.assertEqual([x['row'] for x in log], [False, False])
        self.assertEqual(tattoo_rows(out), tattoo_rows(b))              # no row added, no flag moved
        c2 = TT.read(out)['characters']['jason']
        self.assertTrue(all(c2['have'][x]['worn'] for x in pick))

    def test_taking_off_moves_the_flag_back(self):
        b = self.many
        rows = tattoo_rows(b, 'lucia')
        last = '%08x' % rows[-1][0]
        out, log = TT.apply(b, {'remove': [{'owner': 'lucia', 'item': last}]})
        self.assertEqual(log[0]['way'], 'experimental')
        after = tattoo_rows(out, 'lucia')
        self.assertEqual([i for i, _, _ in after], [i for i, _, _ in rows[:-1]])
        self.assertEqual([f for _, _, f in after], [False] * (len(after) - 1) + [True])
        for rec, kits in look_kits(out, 'lucia').items():
            self.assertNotIn(rows[-1][0], [k for k, _ in kits])
        self.assertEqual(tattoo_rows(out, 'jason'), tattoo_rows(b, 'jason'))
        self.assertEqual(TT.apply(out, {'remove': [{'owner': 'lucia', 'item': last}]}), (out, []))

    def test_taking_all_off(self):
        """Every one of Jason's 16 tattoos, their kits side by side in each look: none left, Lucia's untouched."""
        b = self.many
        ids = sorted(TT.read(b)['characters']['jason']['have'])
        out, log = TT.apply(b, {'remove': [{'owner': 'jason', 'item': i} for i in ids]})
        self.assertEqual(len(log), 16)
        self.assertEqual(tattoo_rows(out), [])
        self.assertEqual(TT.read(out)['characters']['jason']['have'], {})
        for rec, kits in look_kits(out).items():
            self.assertFalse({k for k, _ in kits} & {int(i, 16) for i in ids}, rec)
        self.assertEqual(tattoo_rows(out, 'lucia'), tattoo_rows(b, 'lucia'))
        self.assertEqual(look_kits(out, 'lucia'), look_kits(b, 'lucia'))

    def test_a_retired_one_owned_already_is_skipped(self):
        self.assertEqual(TT.apply(self.owns, {'add': [{'owner': 'jason', 'item': COLORED}]}), (self.owns, []))

    def test_savedit_takes_it(self):
        import savedit
        out, log = savedit.apply(self.many, {'tattoos': {'add': [{'owner': 'jason', 'item': SHADED}],
                                                         'remove': [{'owner': 'lucia', 'item': '%08x' % tattoo_rows(self.many, 'lucia')[0][0]}]}})
        steps = [x for x in log if x.get('step') == 'tattoos']
        self.assertEqual(len(steps), 2)
        r = TT.read(out)
        self.assertTrue(r['characters']['jason']['have'][SHADED]['worn'])
        self.assertEqual(len(r['characters']['lucia']['have']), 16)

    def test_every_game_save_reads(self):
        """Every game-written save in saves/ reads without a problem for a character with tattoos (or none)."""
        for name in ('SARC0000', 'SARC0009', 'SARC0005 (1)', 'SARC0000 (2)'):
            p = SAVES + name
            if not os.path.exists(p):
                continue
            r = TT.read(open(p, 'rb').read())
            self.assertIsNone(r['problem'], name)
            for who, c in r['characters'].items():
                if c['problem'] == 'tattoo_layout' and 'inventory' in (c['detail'] or ''):
                    continue                       # SARC0005 (1): Lucia's inventory is damaged in that save
                self.assertIsNone(c['problem'], (name, who, c['detail']))
                self.assertIn('3db5f65a', c['looks'])


if __name__ == '__main__':
    unittest.main()
