"""Three wardrobe asks from Discord (1.57.0, branch wardrobeasks-157):
  * Add by item code (engine/itemcode.py, GET /api/item-code, Tools & hair): a code is looked up everywhere Save Garage
    knows items and added the way Save Garage already adds that kind of item; unknown and invalid codes are refused.
  * The Mascot costume for Lucia (tryonpieces.py NO MASCOT COSTUME FOR LUCIA): the game has none, and the page says so.
  * Other characters' long straight hair for Lucia (storyhair.NPC_STYLES, the Barber's "Other characters" styles).
Synthetic saves, and the owner's game-written saves where they are on this machine (read only); the game-file checks
run where the game files are."""
import json
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import barberdata as BD
import featurelib as fl
import guns
import itemcode as C
import items
import money
import moddedlooks
import outfitdata
import player as P
import savedit
import storyhair as SH
import tryonpieces as TP
import test_outfits as T
from test_costume_pieces import edit, refusal

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
GAME = '/home/helm/sandbox/gamefiles/work/'
LATE = '/home/helm/projects/gta-6-save/saves/SARC0009'      # game-written: Lucia with barber hair (test_barber.py)
LUCIA_GAME = '008ef27d'                                       # a garment of Lucia's seen in a game-written save
NPC_HAIR = 'd0ca3df5'                                         # Camila Fuentes' very long straight hair
SUIT = '6df7e091'                                             # the Mascot outfit's animal suit (Jason's)


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


def looks(b, who):
    d = json.loads(fl.Save(b).text(P.LOOKS))
    e = next(x for x in d[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    return {int(r['$key'], 16): [int(k[P.K_KIT]['$data'], 16) for k in r.get(P.K_KITS, [])] for r in e[P.K_SAVED]}


class Codes(unittest.TestCase):
    """What a code is: hashes with or without 0x, internal names and model names; invalid and unknown ones."""

    def test_a_hash_in_any_case_with_or_without_0x(self):
        for c in (LUCIA_GAME, '0x' + LUCIA_GAME, '0X' + LUCIA_GAME.upper(), '  %s ' % LUCIA_GAME.upper()):
            with self.subTest(c):
                r = C.lookup(c)
                self.assertEqual((r['hash'], r['via'], r['known']), (LUCIA_GAME, 'hash', True))
        r = C.lookup(LUCIA_GAME)
        self.assertEqual((r['route'], r['who'], r['seen'], r['proven']), ('wardrobe', ['lucia'], 'game', True))
        self.assertTrue(r['name'] and r['slot'] and r['slotName'].startswith('slotid_'))

    def test_only_seen_in_edited_saves_is_not_proven(self):
        r = C.lookup('0x0DB60FAF')                                    # the page's example: a Pajama T-Shirt of Lucia's
        self.assertEqual((r['route'], r['seen'], r['proven']), ('wardrobe', 'edited', False))

    def test_internal_and_model_names(self):
        r = C.lookup('garment_costumeanimal_mr1_004_003_006')            # joaat of the name: the Mascot's suit
        self.assertEqual((r['hash'], r['via'], r['internal']), (SUIT, 'name', 'garment_costumeanimal_mr1_004_003_006'))
        self.assertEqual(C.lookup('GARMENT_COSTUMEANIMAL_MR1_004_003_006')['hash'], SUIT)
        self.assertEqual(C.parse('garment_s01_brasports_fr1_006_007'), (int(LUCIA_GAME, 16), 'garment_s01_brasports_fr1_006_007'))
        r = C.lookup('hairlob_fr1_040_straight_l09')                     # a model name: other characters' hair
        self.assertEqual((r['hash'], r['via'], r['route']), (NPC_HAIR, 'model', 'barber'))
        r = C.lookup('costumeanimal_mr1_004')                            # a model with several pieces: the rest in others
        self.assertEqual(r['via'], 'model')
        self.assertIn(SUIT, {r['hash']} | {o['hash'] for o in r['others']})

    def test_invalid_codes_are_refused(self):
        for c in ('', '   ', 'xyz!', '0x123', '123456789', '0x12345G78', 'g', '9abc_def', 'name with spaces', None, 12345678):
            with self.subTest(c=c):
                self.assertEqual(code(lambda: C.lookup(c)), 'bad_code')

    def test_unknown_codes_are_refused_plainly(self):
        for c in ('12345678', '0xFFFFFFFE', 'garment_nothing_like_this_at_all'):
            with self.subTest(c):
                r = C.lookup(c)
                self.assertEqual((r['known'], r['route'], r['why'], r['proven']), (False, 'none', 'unknown', False))

    def test_known_to_the_game_but_not_offered(self):
        import gamewardrobeitems as GW
        h = next(x for x in GW.NOT_OFFERED if not C._barber(int(x, 16)) and int(x, 16) not in items.ITEMS)
        r = C.lookup(h)
        self.assertEqual((r['known'], r['route'], r['why'], r['seen']), (True, 'none', 'not_offered', 'itemdb'))
        self.assertEqual(r['reason'], GW.NOT_OFFERED[h][3])
        r = C.lookup('82d4c393')                                         # a game hair kit no barber sells
        self.assertEqual((r['route'], r['why']), ('none', 'hair_not_offered'))

    def test_npc_only_codes(self):
        r = C.lookup('c98f25b5')                                         # the Costume Bondage suit: other characters' only
        self.assertEqual((r['route'], r['who'], r['seen'], r['proven']), ('outfit', ['jason'], 'never', False))
        r = C.lookup('bbf65c54')                                         # Lucia's werewolf mask: a mask, the trunk tip
        self.assertEqual((r['route'], r['who'], r['trunk']), ('outfit', ['lucia'], True))
        r = C.lookup(NPC_HAIR)                                           # other characters' hair: the Barber
        self.assertEqual((r['route'], r['source'], r['barberKind'], r['who'], r['seen'], r['proven']),
                         ('barber', 'npc', 'style', ['lucia'], 'npc', False))
        self.assertEqual(r['worn'], ['Camila Fuentes', 'Gator Trainer'])
        r = C.lookup(SUIT)                                               # in the game's own Mascot outfit only
        self.assertEqual((r['route'], r['proven'], r['seen']), ('saved_outfit', True, 'outfit'))
        self.assertEqual([o['name'] for o in r['outfits']], ['Mascot'])

    def test_every_route_is_one_the_page_knows(self):
        for h in ('c98f25b5', SUIT, NPC_HAIR, LUCIA_GAME, '01b42dd9', '82d4c393', '12345678', 'e5b081a3'):
            with self.subTest(h):
                r = C.lookup(h)
                self.assertIn(r['route'], C.ROUTES)
                self.assertIn(f"r.route === '{r['route']}'", APP + "r.route === 'none'")
        self.assertEqual(C.lookup('01b42dd9')['route'], 'weapons')
        self.assertEqual((C.lookup('e5b081a3')['route'], C.lookup('e5b081a3')['source']), ('barber', 'barber'))


class AddByCode(unittest.TestCase):
    """The way each route adds the code is the existing one, with its own checks."""

    def test_wardrobe_route_is_the_items_add(self):
        b = T.save()
        r = C.lookup(LUCIA_GAME)
        out, log = savedit.apply(b, {'items': {'add': [{'owner': 'lucia', 'item': r['hash']}]}})
        have = {c['key']: set(c['have']) for c in items.read(out)['characters']}
        self.assertIn(LUCIA_GAME, have['lucia'])
        self.assertNotIn(LUCIA_GAME, have['jason'])
        self.assertEqual(code(lambda: items.apply(b, {'add': [{'owner': 'jason', 'item': r['hash']}]})), 'not_offered')

    def test_outfit_route_needs_the_outfits_allow(self):
        b = T.save()
        h = 'c98f25b5'
        self.assertEqual(C.lookup(h)['route'], 'outfit')
        self.assertEqual(refusal(lambda: savedit.apply(b, edit('jason', [[h, '44e21c90']])))[0], 'unverified_garment')
        out, _ = savedit.apply(b, edit('jason', [[h, '44e21c90']], True))
        self.assertNotEqual(out, b)
        self.assertEqual(refusal(lambda: savedit.apply(b, edit('lucia', [[h, '44e21c90']], True))), ('not_compatible', h))

    def test_barber_route_takes_the_code(self):
        self.assertEqual(B._norm({'lucia': {'style': '0x' + NPC_HAIR.upper()}})[0][2]['source'], 'npc')
        self.assertEqual(code(lambda: B._norm({'jason': {'style': NPC_HAIR}})), 'not_offered')

    @unittest.skipUnless(os.path.exists(LATE), 'the game-written saves are not on this machine')
    def test_npc_hair_written_as_a_story_style(self):
        with open(LATE, 'rb') as f:
            b = f.read()
        out, log = B.apply(b, {'lucia': {'style': NPC_HAIR}})
        self.assertEqual((log[0]['source'], log[0]['row']), ('npc', False))
        # 1.59.2 (hairfix): hair the barber doesn't sell takes Lucia's one hairstyle row out, as the game does; nothing
        # else in the inventory changes
        before, after = B.style_row(fl.Save(b).text(money.SEC_INV), 'lucia'), B.style_row(fl.Save(out).text(money.SEC_INV), 'lucia')
        if before[0] is not None:
            self.assertEqual(after, (None, 'none'))
        else:
            self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV))
        hair = [kits for kits in looks(out, 'lucia').values() if any(SH.is_style(k) for k in kits)]
        self.assertTrue(hair and all(int(NPC_HAIR, 16) in kits for kits in hair))
        self.assertEqual(looks(out, 'jason'), looks(b, 'jason'))
        rd = {c['key']: c for c in B.read(out)['characters']}
        self.assertEqual(rd['lucia']['current']['style']['id'], NPC_HAIR)                # read back as her hair
        self.assertEqual(B.apply(out, {'lucia': {'style': NPC_HAIR}}), (out, []))       # the same edit again: nothing

    def test_the_page(self):
        self.assertIn("api('/api/item-code?code='", APP)
        self.assertIn("if path == '/api/item-code':", (ROOT / 'engine' / 'app.py').read_text('utf-8'))
        self.assertIn('${icMain(s, who)}', APP)                                          # first in Tools & hair
        self.assertGreaterEqual(APP.count('data-act="ic-open"'), 2)                       # linked from Clothing and the Barber
        self.assertIn("['Add by item code', [W_EDIT, W_WD, 'Tools & hair']", APP)          # the page's search
        self.assertIn("['item-code', 'How do I add an item by its code?'", APP)            # Help
        self.assertIn('/api/item-code', (ROOT / 'docs' / 'API.md').read_text('utf-8'))


class LuciaMascot(unittest.TestCase):
    """The game has no Lucia version of the Mascot costume: said, and the closest named."""

    def test_every_mascot_piece_is_jasons(self):
        self.assertTrue(set(TP.MASCOT_OUTFIT_KITS) <= TP.MASCOT_IDS)
        mascot = next(o for o in outfitdata.OUTFITS if o['id'] == 'j-9dc7a0b3')
        self.assertEqual((mascot['who'], mascot['name']), ('jason', 'Mascot'))
        self.assertEqual({g for g, _ in mascot['kits']}, set(TP.MASCOT_OUTFIT_KITS))
        for h in TP.MASCOT_IDS:
            with self.subTest(h):
                r = C.lookup(h)
                self.assertEqual(r['who'], ['jason'])
                self.assertTrue(r['noLucia'])
        for p in TP.PIECES:                                             # no try-on piece of hers is a mascot one
            if p['who'] == 'lucia':
                self.assertNotIn('mascot', p['words'], p['id'])
                self.assertNotIn(p['model'].replace('_fr1_', '_mr1_'), TP.MASCOT_MODELS, p['id'])

    def test_refused_on_lucia(self):
        """Jason's suit stays off Lucia even with the outfit's allowUnwritten (outfiteditor _body, 1.57.0), and is still
        written for Jason with it."""
        b = T.save()
        self.assertIsNone(refusal(lambda: savedit.apply(b, edit('jason', [[SUIT, '44e21c90']], True))))
        for allow in (None, False, True):
            with self.subTest(allow=allow):
                self.assertEqual(refusal(lambda: savedit.apply(b, edit('lucia', [[SUIT, '44e21c90']], allow))), ('not_compatible', SUIT))

    def test_the_closest_is_hers(self):
        onesie = items.ITEMS[int(TP.LUCIA_CLOSEST['onesie'], 16)]
        self.assertEqual((onesie['c'], onesie['k']), ('L', 'clothing'))
        self.assertEqual(C.lookup(TP.LUCIA_CLOSEST['onesie'])['who'], ['lucia'])
        for h in TP.LUCIA_CLOSEST['masks']:
            self.assertEqual(TP.BY_ID[h]['who'], 'lucia')
        ids = {lk['id']: lk for lk in moddedlooks.COSTUME_LOOKS}
        for k in TP.LUCIA_CLOSEST['looks']:
            self.assertEqual(ids[k]['who'], 'lucia')
            self.assertIn(TP.LUCIA_CLOSEST['onesie'], [g for g, _ in ids[k]['kits']])
        self.assertIn('Bunny onesie', TP.NO_LUCIA_MASCOT)
        self.assertIn('Party animal', TP.NO_LUCIA_MASCOT)

    def test_said_where_people_look(self):
        m = re.search(r"const NO_LUCIA_MASCOT = '([^']*(?:’[^']*)*)';", APP)
        self.assertTrue(m)
        self.assertEqual(m.group(1), TP.NO_LUCIA_MASCOT)
        self.assertIn('FUR_RE.test(W3E.q)', APP)                        # the Outfit editor's search
        self.assertIn('icFur(who, W.q)', APP)                           # Clothing & style's search
        self.assertIn("c.key === 'lucia' ? `<p class=\"note\">${esc(NO_LUCIA_MASCOT)}</p>`", APP)   # Costume looks
        self.assertIn("who === 'lucia' && r.noLucia", APP)              # Add by item code

    @unittest.skipUnless(os.path.exists(GAME + 'index/packs.json'), 'the game files are not on this machine')
    def test_the_game_files_have_no_lucia_model(self):
        txt = open(GAME + 'index/packs.json', encoding='utf-8').read()
        for m in TP.MASCOT_MODELS:
            with self.subTest(m):
                self.assertIn(m, txt)                                   # Jason's is there
                self.assertNotIn(m.replace('_mr1_', '_fr1_'), txt)      # Lucia's isn't
        self.assertEqual(sorted(set(re.findall(r'costumeanimal_fr1_\d{3}', txt))), ['costumeanimal_fr1_000'])


class NpcHair(unittest.TestCase):
    """Other characters' long straight hair for Lucia, in the Barber."""

    def test_in_the_barber_for_lucia_only(self):
        npc = [x for x in B.OFFER['lucia']['style'] if x['source'] == 'npc']
        self.assertEqual([x['id'] for x in npc], [i for i, _, _, _ in SH.NPC_STYLES])
        for x in npc:
            with self.subTest(x['id']):
                self.assertEqual((x['row'], x['tested'], x['wears']), (False, False, x['id']))
                self.assertTrue(x['worn'])
                self.assertTrue(re.fullmatch(r'(?:cs_[a-z]+_)?hair[a-z]+_fr1_\d{3}_straight_l0[89]_non_s[mlrbf]_[a-z]', x['drawable']))
                self.assertTrue(SH.is_style(int(x['id'], 16)))
                self.assertEqual(SH.name(int(x['id'], 16)), x['name'])
                self.assertNotIn(x['id'], BD.ALL_STYLES)                 # no barber sells it
                self.assertNotIn(x['id'], {i for i, _, _, _ in SH.STYLES})   # nor is it one of her story styles
                self.assertNotIn(int(x['id'], 16), items.ITEMS)
        self.assertFalse([x for x in B.OFFER['jason']['style'] if x['source'] == 'npc'])
        ids = [x['id'] for x in B.OFFER['lucia']['style']]
        self.assertEqual(len(ids), len(set(ids)))

    @unittest.skipUnless(os.path.exists(GAME + 'npc152'), 'the game files are not on this machine')
    def test_each_is_the_hair_its_wearers_have(self):
        worn = {}
        for d in (GAME + 'npc152', GAME + 'npc2'):
            for name in os.listdir(d):
                p = os.path.join(d, name, 'parts.json')
                if not os.path.exists(p):
                    continue
                j = json.load(open(p, encoding='utf-8'))
                for part in j['parts']:
                    if part['kind'] == 'hair' and part['slot'] == 'hair':
                        for v in part['variants']:
                            worn.setdefault(v['item'], set()).add((j.get('fit'), part['drawable']))
        for i, _, model, _ in SH.NPC_STYLES:
            with self.subTest(i):
                self.assertEqual(worn[i], {('fr1', model + '_full')})

    def test_names_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        keys = [n for _, n, _, _ in SH.NPC_STYLES] + ['Other characters', 'Add by item code', TP.NO_LUCIA_MASCOT,
                                                      'Save Garage doesn’t know this code', 'How do I add an item by its code?']
        for k in keys:
            self.assertNotIn('—', k)
            for lang, d in LANGS.items():
                with self.subTest(lang=lang, key=k[:24]):
                    self.assertTrue(d.get(k))
                    self.assertNotIn('—', d[k])


class Words(unittest.TestCase):
    def test_new_page_text_in_every_language(self):
        """Every sentence the new parts show (IC_SEEN and the plain strings next to them) is in all 14 languages."""
        block = APP[APP.index('// ---- Add by item code'):APP.index('// ---- Equip item by hash')]
        found = {x for x in re.findall(r"'([A-Z(][^'`$]*?[.:?)A-Za-z])'", block) if ' ' in x}
        tpl = lambda s: re.sub(r'(?<![A-Za-z0-9.])\d+(?![A-Za-z0-9])', '{0}', s)
        self.assertGreater(len(found), 25)
        for s in sorted(found):
            for lang, d in LANGS.items():
                with self.subTest(lang=lang, key=s[:30]):
                    self.assertTrue(d.get(s) or d.get(tpl(s)), s)


if __name__ == '__main__':
    unittest.main()
