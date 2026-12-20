"""Items players asked for in 1.56.0 (items-156) that come as display data or notes, not as new rows: Vicki's dancer
boots for Lucia and Billy's white racing boots for Jason as try-on pieces (tryonpieces.py BOOTS PLAYERS ASKED FOR, GitHub
#184), readable names for the night vision goggles and the Headliners "SECURITY" T-shirt (garments.EVIDENCE), the
tattoo count warning (tattoos.py HOW MANY AT ONCE) and the Outfit editor's armour tip (outfits.py ARMOUR TIP).
Gil's Kalinga .50 (#194) has its own file, test_gil_kalinga_194.py. Synthetic saves, and the owner's saves where they
are on this machine (read only)."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import gamewardrobeitems as GW
import garmentdrops
import garmentfamilies as F
import garmentnames as GN
import garmentnames_i18n as GI
import garments
import itemcode
import items
import npcgarments
import outfiteditor as X
import outfits as O
import player as P
import savedit
import tattoos
import test_outfits as T
import tryonpieces
from test_costume_pieces import EMPTY, edit

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
BOOTS = {'b9871841': ('lucia', 'bootscombat_fr1_003'), 'fb74931b': ('lucia', 'bootscombat_fr1_002'),
         '87eaf5ef': ('jason', 'bootsmotorcross_mr1_000')}
# 1.57.0: Vicki's boots left Lucia barefoot on an Xbox (GitHub #263), so they are no longer offered; still read and named
VICKI = ('b9871841', 'fb74931b')
OFFERED = {h: v for h, v in BOOTS.items() if h not in VICKI}
NVG = {'94cb20e2': 'jason', 'a6e45ac6': 'lucia'}
TEE = {'0ba2a683': 'lucia', '37291f24': 'jason'}
MANY = '/home/helm/projects/gta-6-save/saves/SARC0000 (2)'          # Lucia 17 tattoos worn (test_tattoos.py)


class Boots(unittest.TestCase):
    def test_try_on_pieces_for_their_body(self):
        for h, (who, model) in BOOTS.items():
            with self.subTest(h):
                p = tryonpieces.BY_ID[h]
                self.assertEqual((p['who'], p['model'], p['cat'], p['state']), (who, model, 'shoes', tryonpieces.BASE))
                if h in OFFERED:
                    self.assertEqual(items.TRY_ON[h]['who'], who)
                    self.assertIn('may not stay on', garments.info(h)['note'])
                self.assertNotIn(int(h, 16), items.ITEMS)                       # never a wardrobe item
                self.assertNotIn(h, GW.GAME_ITEMS)                               # not in the game's item database
                self.assertNotIn(int(h, 16), garmentdrops.DROPPED)
                self.assertEqual(GN.label(h), p['name'])

    def test_vickis_boots_are_the_screenshots(self):
        look = next(x for x in npcgarments.SWAPPED_LOOKS if x[0] == "Vicki's beach look")
        self.assertIn('b9871841', [x[0] for x in look[2]])                    # her fishnet look, with the fishnets
        for h in ('b9871841', 'fb74931b'):
            self.assertIn('vicki', tryonpieces.BY_ID[h]['words'])
            self.assertIn('Vicki', tryonpieces.BY_ID[h]['worn'])
            self.assertIn('_sh_', tryonpieces.BY_ID[h]['drawable'])            # the high-heeled shoes' word

    def test_billys_boots_join_jasons_motocross_boots(self):
        f = F.family('87eaf5ef')
        self.assertEqual(f['key'], 'J:bootsmotorcross_mr1_000:669806ce')
        self.assertEqual(f['items'][:3], ['f4a482a5', '52473de9', '870b4320'])  # the catalogue's colours stay first
        self.assertIn('87eaf5ef', f['items'])
        self.assertEqual(F.family('f4a482a5')['key'], f['key'])
        self.assertIn('billy', tryonpieces.BY_ID['87eaf5ef']['words'])

    def test_vickis_boots_not_offered_to_lucia(self):
        """GitHub #263 (larcoix, Xbox): both pairs left Lucia barefoot, worn directly and from the car trunk. Not in the
        picker any more, but a save holding them still reads them with their names, families and a note."""
        self.assertEqual(tryonpieces.NOT_SHOWN, {'jason': [], 'lucia': sorted(VICKI)})
        for h in VICKI:
            with self.subTest(h):
                p = tryonpieces.BY_ID[h]
                self.assertFalse(p['offered'])
                self.assertNotIn(h, items.TRY_ON)                                # the picker's list
                self.assertNotIn(h, tryonpieces.try_on())
                self.assertNotIn(h, items.catalog()['tryOn'])
                self.assertNotIn(h, items.ONLY_IN)                               # not offered through Saved outfits either
                self.assertEqual(GN.label(h), p['name'])                         # still read and named
                self.assertEqual(F.family(h)['model'], p['model'])
                note = garments.info(h)['note']
                self.assertIn('barefoot', note)
                self.assertIn('#263', note)
                self.assertIn('her own shoes', note)
                self.assertNotIn('—', note)
                r = itemcode.lookup(h)
                self.assertEqual((r['known'], r['route'], r['why'], r['who']), (True, 'none', 'not_offered', ['lucia']))
                self.assertEqual(r['name'], p['name'])
        self.assertIn('87eaf5ef', items.TRY_ON)                                  # Billy's boots for Jason stay

    def test_a_save_holding_them_still_reads_and_gets_the_note(self):
        b = T.save()
        kits = [[h, tryonpieces.BASE] for h in VICKI]
        out, _ = savedit.apply(b, edit('lucia', kits, True))                    # as an older version wrote them
        r = X.read(out)
        self.assertEqual(r['notShown'], tryonpieces.NOT_SHOWN)
        c = next(c for c in r['characters'] if c['key'] == 'lucia')
        slot = next(s for s in c['slots'] if s['slot'] == EMPTY)
        self.assertEqual(sorted(k['id'] for k in slot['kits']), sorted(VICKI))
        self.assertEqual(X.check_pieces(out, edit('lucia', kits, None)['outfitEditor'])['lucia'][EMPTY],
                         {h: [] for h in VICKI})                                 # held in the save: not refused
        self.assertIn('NOT_SHOWN_NOTE', APP)
        self.assertIn('oeHasNotShown(s.file, who, kits)', APP)
        msg = APP.split("const NOT_SHOWN_NOTE = '", 1)[1].split("';", 1)[0]
        self.assertIn('barefoot', msg)
        self.assertNotIn('—', msg)
        for code, d in LANGS.items():
            with self.subTest(code):
                self.assertTrue(d.get(msg))
                self.assertNotIn('—', d[msg])

    def test_written_only_with_the_outfits_allow_and_on_its_character(self):
        b = T.save()
        for h, (who, _) in OFFERED.items():
            other = 'jason' if who == 'lucia' else 'lucia'
            kits = [[h, tryonpieces.BASE]]
            with self.subTest(h):
                pieces = lambda w, allow: X.check_pieces(b, edit(w, kits, allow)['outfitEditor'])[w][EMPTY][h]  # noqa: E731
                self.assertEqual(pieces(who, None), ['unverified_garment'])
                self.assertEqual(pieces(who, True), ['unwritten_garment'])
                self.assertEqual(pieces(other, True), ['not_compatible'])
                out, log = savedit.apply(b, edit(who, kits, True))
                c = next(c for c in X.read(out)['characters'] if c['key'] == who)
                self.assertEqual([k['id'] for k in next(s for s in c['slots'] if s['slot'] == EMPTY)['kits']], [h])
                self.assertFalse([x for x in log if x.get('what') == 'items'])


class Names(unittest.TestCase):
    def test_night_vision_goggles(self):
        for h, who in NVG.items():
            with self.subTest(h):
                self.assertEqual(GN.LABELS[h], ['Bird in the Hand night vision goggles (costume)', None, None, None, 'tested'])
                self.assertEqual(garments.EVIDENCE[h]['label'], GN.LABELS[h][0])
                self.assertEqual(F.family(h)['model'], 'gogglestactical_%s_001' % ('mr1' if who == 'jason' else 'fr1'))
                self.assertIn('Bird in the Hand', items.ONLY_IN[h]['in'])        # comes with that outfit

    def test_headliners_t_shirt(self):
        for h, who in TEE.items():
            with self.subTest(h):
                self.assertEqual(GN.LABELS[h], ['Headliners security T-shirt (black)', None, None, None, 'tested'])
                self.assertEqual(garments.EVIDENCE[h]['label'], GN.LABELS[h][0])
                self.assertEqual(items.ONLY_IN[h]['in'], ['Headliners'])
                self.assertIn('isn’t checked here', garments.EVIDENCE[h]['note'])

    def test_names_in_every_language(self):
        self.assertEqual(len(GI.DESC), 15)
        for code, d in GI.DESC.items():
            for t in ('Bird in the Hand night vision goggles (costume)', 'Headliners security T-shirt (black)'):
                with self.subTest(code=code, t=t):
                    self.assertTrue(d.get(t))
                    self.assertNotIn('—', d[t])


class Tattoos(unittest.TestCase):
    def test_limits_sent_to_the_page(self):
        self.assertEqual((tattoos.SEEN_MOST, tattoos.KITS_MOST), (17, X.MAX_KITS))
        self.assertIn('seenMost', APP)
        self.assertIn('ttAfter(s.file, who)', APP)

    @unittest.skipUnless(os.path.isfile(MANY), "the owner's saves")
    def test_read_gives_the_base_looks_kits(self):
        r = tattoos.read(open(MANY, 'rb').read())
        self.assertEqual((r['seenMost'], r['kitsMost']), (17, 60))
        for who in ('lucia', 'jason'):
            c = r['characters'][who]
            worn = sum(1 for h in c['have'].values() if h['worn'])
            self.assertGreaterEqual(c['lookKits'], worn)
            self.assertLessEqual(worn, tattoos.SEEN_MOST)
            self.assertLessEqual(c['lookKits'], tattoos.KITS_MOST)


class Armour(unittest.TestCase):
    def test_which_pieces(self):
        for h in ('0ee1c578', '5599fb5b', '24fa27f3', '8c81e84d', '1b3f8f56'):  # sheriff/SWAT, Lucia's police vest, motocross
            self.assertTrue(O.armour_piece(h), h)
        for h in ('%08x' % v for v in P.VEST.values()):                         # the vest the shop sells
            self.assertFalse(O.armour_piece(h), h)
        for h in ('94cb20e2', '0ba2a683', '6fa0a94b'):
            self.assertFalse(O.armour_piece(h), h)
        self.assertEqual(O.armour_ids(), sorted(set(O.armour_ids())))
        self.assertIn('0ee1c578', O.armour_ids())

    def test_the_editor_sends_them_and_the_page_says_so(self):
        self.assertEqual(X.read(T.save())['armourPieces'], O.armour_ids())
        self.assertIn("D_.armourPieces", APP)
        self.assertIn('const ARMOUR_TIP = ', APP)


class Text(unittest.TestCase):
    def test_new_text_in_every_language(self):
        texts = ['story weapon',
                 'Gil’s Kalinga .50 is the pistol from the safe-cracking training in Chapter {0}: the story gives it to Lucia and '
                 'Jason. Add it only if you finished that training and didn’t get it.',
                 'This outfit has armour, such as the sheriff or SWAT armour. Body armour bought in the game takes its place: a '
                 'player found the sheriff armour gone after buying armour, and some saved outfits lost too. Keep a copy of your '
                 'save before you buy armour.'] + [
                 'With the changes picked here, %s wears {0} tattoos. No save the game wrote has more than {1} on one character, '
                 'or more than {2} parts in a look, and a player who put every tattoo on at once saw none of them show. Add a few '
                 'at a time and check them in the game.' % w for w in ('Jason', 'Lucia')]
        for t in texts:
            self.assertNotIn('—', t)
            self.assertIn(t.split('{')[0], APP)                                  # the page's text, up to its first number
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            for t in texts:
                with self.subTest(lang=lang, text=t[:30]):
                    self.assertTrue(d.get(t), 'missing')
                    self.assertNotIn('—', d[t])


if __name__ == '__main__':
    unittest.main()
