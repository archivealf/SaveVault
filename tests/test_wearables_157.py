"""1.57.0 wearables (dev_scratch/findings/wearables.md): more to wear in the Outfit editor and the Wardrobe.

  #1  The shop's Body Armor in its other colours and the motocross chest guards, offered in the Wardrobe one at a time at
      the vest's own wardrobe row (itemcatalog, tools/gen_itemdbwardrobe.py ARMOUR), never given by an outfit
      (items.OWNER_ONLY, outfits.owned_only: the luciaheist rule stands), and the World tab's vest reads a vest of any of
      its colours (player.VESTS).
  #2  Two game looks the story-outfit rules left out (tools/gen_gamewardrobe.py): Jason's American football look 229
      (leg armour counts as the lower-body piece) and Lucia's look 141 (a necklace no other look has keeps a near-duplicate).
  #4-#8  Other characters' hats, neckwear, novelty glasses, Crowex watches and riviere necklaces to try on
      (tryonpieces.py TRY-ON KITS), written as the masks of 1.55.0 are, with their own car trunk tip, and a Neckwear
      subcategory in the picker.
  #9  The item-database items with no English name: none has one in the game's text; what they are.
Synthetic saves only (test_outfits, test_vest_state)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import featurelib as fl
import gamewardrobeitems as GW
import garmentdrops
import garmentfamilies as F
import garmentnames as GN
import garments
import itemcatalog
import itemnames
import items
import money as M
import outfitdata as D
import outfiteditor as X
import outfits as O
import player as PL
import savedit
import tattoodata
import test_outfits as T
import test_vest_state as V
import tryonpieces as P

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'tools'))
import gen_gamewardrobe as G  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
BASE = '44e21c90'
EMPTY = '563e915a'                                                # an outfit slot, empty in test_outfits' fixture
OTHER = {'jason': 'lucia', 'lucia': 'jason'}
BODY = {'jason': 'mr1', 'lucia': 'fr1'}
CAT = {e['id']: e for e in itemcatalog.ITEMS}

# #1: the Body Armor colours (_001 Black, _002 Earthy Green, _003 Brown, _004 Brown Camo) and the chest guards
ARMOUR = {'lucia': {'aa9decef': 'Body Armor (Black)', '4f08b5c2': 'Body Armor (Brown)', '5c535057': 'Body Armor (Brown Camo)',
                    '6ef3077f': 'Motocross Chest Guard (Black, Red & Yellow)'},
          'jason': {'63eebfa8': 'Body Armor (Black)', 'e11d3a03': 'Body Armor (Earthy Green)', 'cf6b169f': 'Body Armor (Brown)',
                    '3cb0712c': 'Body Armor (Brown Camo)', 'c07229a3': 'Motocross Chest Guard (Black & Lime Green)'}}
BROWN = {'lucia': 0x4f08b5c2, 'jason': 0xcf6b169f}

# #4-#8: the try-on kits, by kind
KITS = [p for p in P.PIECES if p['trunk'] and p['sub'] not in ('masks', 'bags') and p['id'] not in P.CHAIN_IDS]
# the 1.64.0 character chains (P.CHAIN_IDS) are also trunk neck pieces; they are pinned in test_chains_164, not here
KIND = {'hats': r'^hat(cowboy|fedora)_', 'neckwear': r'^neckwear[a-z]+_', 'glasses': r'^shadesnovelty_', 'wrist': r'^watchcrowex_',
        'neck': r'^necklaceriviere_'}


def edit(who, kits, allow=None):
    target = {'kits': kits, 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {who: {'slots': {EMPTY: target}}}


def wardrobe(b, who):
    """[(item, slot)] of a character's wardrobe list (ints)."""
    t = fl.Save(b).text(M.SEC_INV)
    inv = json.loads(t)[fl.CODE][fl.key(M.SEC_INV)][PL.K_INVENTORIES][items.NTH[who]][PL.K_WARDROBE]
    its, slots = (M._data(inv.get(k)) for k in (M.K_ITEM, M.K_SLOT))
    return [(x & fl.M32, s & fl.M32) for x, s in zip(its, slots)]


# ---------------------------------------------------------------- #2 story looks
class StoryLooks(unittest.TestCase):
    def test_the_football_look_and_the_jewellery_look(self):
        foot = O.BY_ID['j-look-938433be']
        self.assertEqual((foot['gameOutfit'], foot['look'], foot['who'], foot['story']), ('938433be', 229, 'jason', True))
        self.assertEqual(foot['kits'], [['58efc386', BASE], ['b94f5998', '1e2f0834'], ['721fedca', BASE], ['942d1041', BASE],
                                        ['994934ad', BASE]])
        self.assertEqual(foot['descIds'], ['721fedca', '942d1041'])                       # the T-shirt and the leg armour
        self.assertEqual(foot['title'], 'Story look 78: Sports T-shirt, American football leg armour')
        self.assertIn('Includes mission armour', foot['notes'])
        lucia = O.BY_ID['l-look-07641f89']
        self.assertEqual((lucia['gameOutfit'], lucia['look'], lucia['mission'], lucia['title']),
                         ('07641f89', 141, 'The Missing Link', 'The Missing Link 02'))
        gs = [g for g, _ in lucia['kits']]
        for g in ('b1466056', '72f8d078', '1b87bd57'):                                    # Evelyn's riviere, bracelet, ring
            self.assertIn(g, gs)
        self.assertEqual(O.BY_ID['l-look-3574349e']['title'], 'The Missing Link 01')    # the look it was a near-duplicate of
        # nothing in either is a piece only an owner can wear, and neither is a duplicate of another outfit
        self.assertNotIn(foot['id'], O.OWNED_ONLY)
        self.assertNotIn(lucia['id'], O.OWNED_ONLY)
        kits = {(o['who'], frozenset(map(tuple, o['kits']))) for o in D.OUTFITS if o['id'] not in (foot['id'], lucia['id'])}
        self.assertNotIn(('jason', frozenset(map(tuple, foot['kits']))), kits)
        self.assertNotIn(('lucia', frozenset(map(tuple, lucia['kits']))), kits)

    def test_the_editor_takes_them_whole(self):
        b = T.save()
        for oid in ('j-look-938433be', 'l-look-07641f89'):
            o = O.BY_ID[oid]
            with self.subTest(oid):
                got = X.check_pieces(b, edit(o['who'], o['kits']))[o['who']][EMPTY]
                self.assertEqual({g: v for g, v in got.items() if v}, {})

    def look(self, oid, parts):
        return {'id': oid, 'parts': [{'item': g, 'slot': sl, 'drawable': 'garment_s01_%s_mr1_000_001' % t} for g, sl, t in parts]}

    def rows(self, who, looks, kinds):
        var = {lk['id']: {'id': lk['id'], 'items': [{'item': p['item'], 'state': BASE} for p in lk['parts']]} for lk in looks}
        d = {'var': var, 'look': looks, 'kind': {g: ('clothing', sl) for g, sl in kinds.items()}}
        empty = {'var': {}, 'look': [], 'kind': {}}
        data = {'lucia': d if who == 'lucia' else empty, 'jason': d if who == 'jason' else empty}
        return G.story_rows(data, [], {}, {}, set())

    def test_leg_armour_is_a_lower_body_piece(self):
        kinds = {'0000b001': 'top', '0000b002': 'armorlegfootball', '0000b003': 'feet', '0000b004': 'top'}
        looks = [self.look('20000001', [('0000b001', 'top', 'tshirtsports'), ('0000b002', 'armorlegfootball', 'armorlegfootball'),
                                        ('0000b003', 'feet', 'shoessports')]),
                 self.look('20000002', [('0000b004', 'top', 'tanktopcasual')])]                      # still a partial
        rows, left = self.rows('jason', looks, kinds)
        self.assertEqual([r['gameOutfit'] for r in rows], ['20000001'])
        self.assertEqual(left['jason']['not a whole outfit'], 1)
        self.assertEqual(rows[0]['descIds'], ['0000b001', '0000b002'])
        self.assertEqual(rows[0]['descWords'][1], 'American football leg armour')

    def test_a_necklace_of_its_own_keeps_a_near_duplicate(self):
        kinds = {'0000c001': 'top', '0000c002': 'bottom', '0000c003': 'neck', '0000c004': 'bracelet', '0000c005': 'neck'}
        base = [('0000c001', 'top', 'tshirtcrewneck'), ('0000c002', 'bottom', 'pantsjeans')]
        looks = [self.look('30000001', base),
                 self.look('30000002', base + [('0000c003', 'neck', 'necklaceriviere')]),       # its own necklace: kept
                 self.look('30000003', base + [('0000c004', 'bracelet', 'braceletchain')]),     # a bracelet more: dropped
                 self.look('30000004', base + [('0000c003', 'neck', 'necklaceriviere'), ('0000c005', 'top', 'x')])]
        kinds['0000c005'] = 'outer'
        rows, left = self.rows('lucia', looks[:3], kinds)
        self.assertEqual([r['gameOutfit'] for r in rows], ['30000001', '30000002'])
        self.assertEqual(left['lucia']['a near-duplicate'], 1)
        # a necklace two looks share is no longer one of its own: the second of those is a near-duplicate as before
        looks2 = [looks[0], looks[1], self.look('30000005', base + [('0000c003', 'neck', 'necklaceriviere'),
                                                                     ('0000c004', 'bracelet', 'braceletchain')])]
        rows, _ = self.rows('lucia', looks2, kinds)
        self.assertEqual([r['gameOutfit'] for r in rows], ['30000001'])


# ---------------------------------------------------------------- #1 body armour
class Armour(unittest.TestCase):
    def test_offered_at_the_vests_own_row(self):
        for who, names in ARMOUR.items():
            for h, name in names.items():
                with self.subTest(h):
                    e = CAT[h]
                    self.assertEqual((e['k'], e['l'], e['c'], e['s'], e['cat'], e['tg']),
                                     ('clothing', 4, items.WHO_CODE[who], '%08x' % PL.VEST_SLOT, 'other', ['itemdb']))
                    self.assertNotIn(h, GW.NOT_OFFERED)
                    self.assertIn(int(h, 16), items.VEST_GARMENTS)              # Remove body armour takes them out too
                    self.assertEqual(GN.parts(h)[0], name)
                    self.assertEqual(F.family(h)['who'], who)
        # Lucia's Earthy Green hid a saved outfit on a PS5; Jason's second set has no locker slots: not offered
        self.assertEqual(GW.NOT_OFFERED['39fc8baa'][3], 'a PS5 showed it hiding a saved outfit (equip.HIDES)')
        for h in ('2a434c52', 'a51741f8', '92501c6a', '03fc7fc1'):
            self.assertNotIn(h, CAT)
            self.assertIn('several slots', GW.NOT_OFFERED[h][3])

    def test_never_in_the_bulk_adds(self):
        for who in ('lucia', 'jason'):
            ids = set(items.clothing_ids(who, story=True, watches=True))
            for h in ARMOUR[who]:
                self.assertNotIn(int(h, 16), ids)

    def test_an_outfit_never_gives_one(self):
        # the luciaheist rule stands: still pieces only an owner wears, the same outfits leave them out
        for who, names in ARMOUR.items():
            for h in names:
                self.assertTrue(O.owned_only(h, who), h)
                self.assertIsNone(O._catalog(h, who), h)
        self.assertEqual(O.OWNED_ONLY['l-e251a9c6-ps5'], ('aa9decef',))
        self.assertEqual(O.OWNED_ONLY['j-look-05993367'], ('3cb0712c',))
        # the Outfit editor: not owned, it is refused (or written with the allow, nothing added); owned, it is fine
        b = T.save()
        kits = [['4f08b5c2', BASE]]
        got = lambda bb, allow: X.check_pieces(bb, edit('lucia', kits, allow))['lucia'][EMPTY]['4f08b5c2']  # noqa: E731
        self.assertEqual(got(b, None), ['unowned_garment'])
        self.assertEqual(got(b, True), ['unwritten_garment'])
        out, log = savedit.apply(b, {'outfitEditor': edit('lucia', kits, True)})
        self.assertFalse([x for x in log if x.get('what') == 'items'])
        self.assertNotIn(0x4f08b5c2, [g for g, _ in wardrobe(out, 'lucia')])
        self.assertEqual(got(T.save(lucia_owned=['4f08b5c2']), None), [])
        # the other character's vest is refused as ever
        self.assertEqual(X.check_pieces(b, edit('jason', kits, True))['jason'][EMPTY]['4f08b5c2'], ['not_compatible'])

    def test_the_wardrobe_adds_one_at_the_vests_row(self):
        b = T.save()
        out, log = items.apply(b, {'add': [{'owner': 'lucia', 'item': '4f08b5c2'}, {'owner': 'jason', 'item': 'c07229a3'}]})
        self.assertIn((0x4f08b5c2, PL.VEST_SLOT), wardrobe(out, 'lucia'))
        self.assertIn((0xc07229a3, PL.VEST_SLOT), wardrobe(out, 'jason'))
        self.assertEqual(items.apply(out, {'add': [{'owner': 'lucia', 'item': '4f08b5c2'}]})[0], out)   # owned: nothing to do


class VestColours(unittest.TestCase):
    """The World tab's vest (player.py) on test_vest_state's synthetic save, with the vest in another colour."""

    def test_the_colours(self):
        for who, body in BODY.items():
            self.assertEqual(PL.VESTS[who], {fl.joaat('garment_s01_armortorsomilitary_%s_000_%03d' % (body, n)) for n in (1, 2, 3, 4)})
            self.assertIn(PL.VEST[who], PL.VESTS[who])
        self.assertIn(0x39fc8baa, PL.VESTS['lucia'])            # a vest she bought in Earthy Green is hers, though not offered

    def test_a_brown_vest_reads_and_takes_its_armour(self):
        rows = {w: [(BROWN[w], PL.VEST_SLOT, False)] for w in BODY}
        b = V.save(V.character('lucia'), V.character('jason'), rows['lucia'], rows['jason'])
        self.assertEqual({k: (v['state'], v['owned']) for k, v in V.states(b).items()},
                         {'lucia': ('can_add', True), 'jason': ('can_add', True)})
        out, log = PL.apply(b, {'lucia': {'vest': True}})
        self.assertEqual(log, [{'what': 'world', 'label': 'Vest (Lucia)', 'from': 0.0, 'to': 150.0}])
        self.assertEqual(V.states(out)['lucia']['state'], 'stored')

    def test_wearing_it_writes_that_colour(self):
        b = V.save(V.character('lucia'), V.character('jason'), [(BROWN['lucia'], PL.VEST_SLOT, False)], [V.vest_row('jason')])
        out, _ = PL.apply(b, {'lucia': {'wearVest': True}})
        self.assertEqual(V.states(out)['lucia']['state'], 'worn')
        looks = synth.sections(out)[PL.LOOKS]
        self.assertIn(b'"$0x65121749":{"$data":"0x4f08b5c2"},"$0x3eaddcd7":{"$data":"0x44e21c90"}', looks)
        self.assertNotIn(b'0x%08x' % PL.VEST['lucia'], looks)
        self.assertEqual(PL._vest_kit('lucia'), PL._vest_kit('lucia', PL.VEST['lucia']))   # the Black one by default
        # a worn Brown vest (both marks) reads as worn
        w = V.save(V.character('lucia', outfit=[BROWN['lucia']], **V.WORN), V.character('jason'),
                   [(BROWN['lucia'], PL.VEST_SLOT, True)], [V.vest_row('jason')])
        self.assertEqual(V.states(w)['lucia']['state'], 'worn')


# ---------------------------------------------------------------- #4-#8 try-on kits
class Kits(unittest.TestCase):
    def test_what_is_offered(self):
        n = {k: sum(1 for p in KITS if p['sub'] == k) for k in KIND}
        self.assertEqual(n, {'hats': 66, 'neckwear': 56, 'glasses': 2, 'wrist': 10, 'neck': 6})
        self.assertEqual(len(KITS), 140)
        self.assertEqual(sum(1 for p in KITS if p['who'] == 'jason'), 99)
        self.assertEqual(sum(1 for p in KITS if p['who'] == 'lucia'), 41)
        cat = {'hats': 'hats', 'neckwear': 'jewellery', 'glasses': 'glasses', 'wrist': 'jewellery', 'neck': 'jewellery'}
        for p in KITS:
            with self.subTest(p['id']):
                self.assertRegex(p['model'], KIND[p['sub']])
                self.assertEqual((p['cat'], p['state'], p['trunk'], p['dropped']), (cat[p['sub']], P.BASE, True, False))
                self.assertIn('_%s_' % BODY[p['who']], p['drawable'])
                self.assertTrue(p['drawable'].startswith(p['model'] + '_'))
                self.assertEqual(items.TRY_ON[p['id']], {'who': p['who'], 'cat': p['cat'], 'words': p['words'], 'sub': p['sub']})
                for s in (p['name'], p['what'], *p['words']):
                    self.assertNotIn('—', s)
                if p['rgb']:
                    self.assertRegex(p['rgb'], r'^#[0-9a-f]{6}$')
                if p['colour']:
                    self.assertIn(p['colour'], p['words'])
                    self.assertTrue(p['name'].endswith('(%s)' % p['colour']))
        self.assertEqual(len({p['id'] for p in P.PIECES}), len(P.PIECES))

    def test_none_is_a_piece_already_known_or_refused(self):
        hides = {g for v in equip.HIDES.values() for g in v}
        for p in KITS:
            i = int(p['id'], 16)
            with self.subTest(p['id']):
                self.assertNotIn(i, items.ITEMS)
                self.assertNotIn(p['id'], GW.GAME_ITEMS)
                self.assertNotIn(i, garmentdrops.DROPPED)
                self.assertNotIn(i, hides)
                self.assertFalse(any(p['id'] in [g for g, _ in o['kits']] for o in D.OUTFITS))
                if p['internal']:
                    self.assertEqual('%08x' % fl.joaat(p['internal']), p['id'])
        # who wears them in the game
        for h, who in (('9beac4b8', 'César'), ('f3b59f05', 'Gustavo'), ('42d4e165', 'Andrés'), ('2b5a97ef', 'Kai'),
                       ('7b7d4867', 'Halifax'), ('d01abe99', 'Chester'), ('06e4c1af', 'Camila Fuentes')):
            self.assertIn(who, P.BY_ID[h]['worn'], h)

    def test_families_names_notes(self):
        joins = {'7ff1ac47': 'J:hatfedora_mr1_001:e9bb5adc', '563a513e': 'J:hatfedora_mr1_005:d2201048',
                 '097046ae': 'L:hatcowboy_fr1_001:578fb69f', '2b5a97ef': 'J:shadesnovelty_mr1_000:e34621d5',
                 '43b72daa': 'J:watchcrowex_mr1_000:8cd6cbf7', '210dae17': 'L:watchcrowex_fr1_001:7085935d',
                 '9f8431c8': 'L:neckweartie_fr1_002'}
        for h, key in joins.items():
            f = F.family(h)
            self.assertEqual(f['key'], key, h)
            self.assertGreater(len(f['items']), 1, h)                     # with the shop's or the story look's own colours
        self.assertIn('ebdc77de', F.family('9f8431c8')['items'])           # Lucia's story tie
        self.assertEqual(P.BY_ID['563a513e']['name'], "Andres' Hat (black)")
        by = {}
        for p in P.PIECES:
            by.setdefault(p['fam'], []).append(p['name'])
        for k, names in by.items():
            self.assertEqual(len(names), len(set(names)), k)
        for p in KITS:
            with self.subTest(p['id']):
                self.assertEqual(GN.label(p['id']), p['name'])
                note = garments.info(p['id'])['note']
                self.assertTrue(note.endswith(P.KIT_TIP), note)
                self.assertNotIn(P.MASK_TIP, note)
                self.assertIn('may not stay on', note)

    def test_the_trunk_tip_not_the_mask_tip(self):
        trunk, masks = set(O.trunk_ids()), set(O.mask_ids())
        for p in KITS:
            with self.subTest(p['id']):
                self.assertTrue(O.trunk_piece(p['id']))
                self.assertFalse(O.mask_piece(p['id']))
                self.assertIn(p['id'], trunk)
                self.assertNotIn(p['id'], masks)
        for p in P.PIECES:                                                 # the masks keep theirs
            if p['sub'] == 'masks' and p['trunk']:
                self.assertTrue(O.mask_piece(p['id']), p['id'])

    def test_written_like_any_try_on_piece(self):
        b = T.save()
        for p in KITS:
            kits = [[p['id'], BASE]]
            with self.subTest(p['id']):
                got = lambda who, allow: X.check_pieces(b, edit(who, kits, allow))[who][EMPTY][p['id']]  # noqa: E731
                self.assertEqual(got(p['who'], None), ['unverified_garment'])
                self.assertEqual(got(p['who'], True), ['unwritten_garment'])
                self.assertEqual(got(OTHER[p['who']], True), ['not_compatible'])
        # a whole look: a fedora, a tie and a Crowex watch for Jason; a hat, a neck bow and a riviere for Lucia
        for who, ids in (('jason', ['f5f047de', 'f3b59f05', '43b72daa']), ('lucia', ['3f98deed', '16c3f623', '16c4e52f'])):
            kits = [[h, BASE] for h in ids]
            out, log = savedit.apply(b, {'outfitEditor': edit(who, kits, True)})
            c = next(c for c in X.read(out)['characters'] if c['key'] == who)
            self.assertEqual([k['id'] for k in next(s for s in c['slots'] if s['slot'] == EMPTY)['kits']], ids)
            self.assertFalse([x for x in log if x.get('what') == 'items'])           # nothing added to a wardrobe
            self.assertEqual(O.trunk_pieces(kits), ids)


class Page(unittest.TestCase):
    def test_the_neckwear_subcategory(self):
        acc = re.search(r"acc: \[(.*?)\]\],\n", APP, re.S).group(1)
        self.assertIn("['neckwear', 'Neckwear', /neckwear|necktie|bowtie|cravat|stethoscope/]", acc)
        self.assertLess(acc.index("'neckwear'"), acc.index("['neck',"))           # a necktie is no necklace
        self.assertIn("['neck', 'neckwear', 'ears', 'wrist'].includes(sub) ? 'jewellery'", APP)
        self.assertIn("if (t) return {top: t.cat || 'full', sub: t.sub || 'more'", APP)   # a kit's own category and sub

    def test_the_kit_tip(self):
        self.assertIn("const KIT_TIP = '%s';" % P.KIT_TIP, APP)
        self.assertNotIn('—', P.KIT_TIP)
        self.assertIn("return !!t?.sub && !['masks', 'bags'].includes(t.sub) && tr.has(id);", APP)
        self.assertIn('const kitHit = !maskHit && oeKitTrunk(s.file, kits);', APP)

    def test_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            with self.subTest(lang):
                for k in ('Neckwear', P.KIT_TIP):
                    self.assertTrue(d.get(k), k)
                    self.assertNotIn('—', d[k])
                    self.assertNotEqual(d[k], k)


# ---------------------------------------------------------------- #9 no English name
class Unnamed(unittest.TestCase):
    def test_what_the_unnamed_items_are(self):
        # none of the 135 has a name in the game's text (every English table was searched, 9 Dec 2026): 82 are parlour
        # tattoos the Tattoos tab already offers, 13 are the game's own saved-outfit records, 2 phone items, the rest
        # cosmetics with no character
        nn = {h: v for h, v in GW.NOT_OFFERED.items() if v[3] == "no name in the game's text"}
        self.assertEqual(len(nn), 135)
        self.assertEqual(sum(1 for h in nn if h in tattoodata.TATTOOS), 82)
        records = {h for h, v in nn.items() if v[1] == 'garment' and itemnames.ITEM_LABELS.get(int(h, 16))}
        self.assertEqual(len(records), 13)
        for h in records:
            self.assertRegex(itemnames.ITEM_LABELS[int(h, 16)], r'^(Saved Outfit \d+|Nightwear|Underwear|Swimwear)$')
        for h in nn:
            self.assertNotIn(h, CAT)


if __name__ == '__main__':
    unittest.main()
