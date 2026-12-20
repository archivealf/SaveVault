"""Character chains (1.64.0, chains-164). Discord #general (thread 1577318283181301924, gotdoored harvested the hashes,
itsmimibb and others wanting "the Roxy / Bae-Luxe chain"; the owner's wishlist "big chains / Kodak chain"). Five named
character chains other characters wear, each a necklace made for a player body, are offered as try-on neck jewellery
(tryonpieces.py CHARACTER CHAINS), worn in an outfit through the Outfit editor's "Allow pieces the game hasn't given"
(allowUnwritten), exactly like the riviere necklaces of 1.57.0. Kodak's chain (958612ae) is already wearable as a piece
of the Kodak character look (test_kodakchain_160); Raymond's chain (a5431c7e) is the mo1 ambient body, not a player
body, so it is named only (garmentnames) and stays NPC-only. Not tested on a PS5. Synthetic save (test_outfits') and the
owner's game-written saves/SARC0000 when it is on this machine (read only)."""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import gamewardrobeitems as GW
import garmentdrops
import garmentfamilies as F
import garmentnames as GN
import garments
import equip
import items
import money as M
import outfitdata as D
import outfiteditor as X
import player as PL
import savedit
import tryonpieces as P
import test_outfits as T

BASE = '44e21c90'
EMPTY = '563e915a'                                   # an outfit slot empty in test_outfits' fixture (and in SARC0000)
OTHER = {'jason': 'lucia', 'lucia': 'jason'}
SARC = '/home/helm/projects/gta-6-save/saves/SARC0000'   # the owner's clean game-written save (read only)
SLOT = {'lucia': '563e915a', 'jason': '6d89bedc'}        # a slot empty for that character in SARC0000

# id -> (who, model, drawable, name); the five requested chains made for a player body
CHAINS = {
    'a1f5ca2e': ('lucia', 'necklacefestoon_fr1_000', 'cs_roxy_necklacefestoon_fr1_000_large_ws04_full', "Roxy's Chain (Silver)"),
    '10591fb9': ('lucia', 'necklacependant_fr1_000', 'cs_roxy_necklacependant_fr1_000_large_ws04_full', "Roxy's Chain (Gold)"),
    'd59862c3': ('lucia', 'necklacependant_fr1_000', 'cs_nastydimez_baelux_necklacependant_fr1_000_regular_ws02_full', 'Bae-Luxe Chain'),
    'feaf853e': ('lucia', 'necklacependant_fr1_068', 'necklacependant_fr1_068_large_ws01_full', "Sexyy Red's Chain"),
    '9f6df893': ('jason', 'necklacechain_mr1_002', 'necklacechain_mr1_002_large_ws04_full', "Boobie Ike's Chain"),
}
KODAK, RAYMOND = '958612ae', 'a5431c7e'


def edit(who, kits, allow=None, slot=EMPTY):
    target = {'kits': kits, 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {who: {'slots': {slot: target}}}


def clear(who, slot=EMPTY):
    return {who: {'slots': {slot: None}}}


def inv(b):
    """The inventories section as text (both characters), to prove a write never touches a wardrobe."""
    d = json.loads(fl.Save(b).text(M.SEC_INV))
    return json.dumps(d[fl.CODE][fl.key(M.SEC_INV)][PL.K_INVENTORIES])


def slots_of(b, who):
    c = next(c for c in X.read(b)['characters'] if c['key'] == who)
    return {s['slot']: [k['id'] for k in s['kits']] for s in c['slots']}


class Offered(unittest.TestCase):
    def test_the_five_chains(self):
        """Each requested chain is a try-on neck jewellery piece on its player body, with the exact model and drawable
        read from the character's own game ped data, and a clear player-facing name without an em or en dash."""
        self.assertEqual(P.CHAIN_IDS, frozenset(CHAINS))
        for h, (who, model, drawable, name) in CHAINS.items():
            with self.subTest(h):
                p = P.BY_ID[h]
                self.assertEqual((p['who'], p['model'], p['drawable'], p['name']), (who, model, drawable, name))
                self.assertEqual((p['cat'], p['sub'], p['state'], p['trunk'], p['src']), ('jewellery', 'neck', BASE, True, 'ped'))
                body = 'fr1' if who == 'lucia' else 'mr1'
                self.assertIn('_%s_' % body, drawable)
                for s in (name, p['what'], *p['words']):
                    self.assertNotIn(chr(0x2014), s)
                    self.assertNotIn(chr(0x2013), s)

    def test_named_and_in_the_picker(self):
        """Each resolves with its name, is in the Outfit editor's try-on picker, and carries the right note (from the
        character's ped data, may not stay on, the car trunk tip)."""
        for h, (who, _model, _drawable, name) in CHAINS.items():
            with self.subTest(h):
                self.assertEqual(GN.label(h), name)
                self.assertEqual(items.TRY_ON[h], {'who': who, 'cat': 'jewellery', 'words': P.BY_ID[h]['words'], 'sub': 'neck'})
                note = garments.info(h)['note']
                self.assertIn('ped data', note)
                self.assertIn('may not stay on', note)
                self.assertTrue(note.endswith(P.KIT_TIP), note)

    def test_not_a_catalogue_item_or_already_known(self):
        """A chain is no wardrobe/catalogue item, no game-database item, not dropped or hidden, in no game outfit, so
        the bulk adds never touch it; it is added only through the Outfit editor's allowUnwritten."""
        hides = {g for v in equip.HIDES.values() for g in v}
        outfit_ids = {g for o in D.OUTFITS for g, _ in o['kits']}
        for h in CHAINS:
            i = int(h, 16)
            with self.subTest(h):
                self.assertNotIn(i, items.ITEMS)
                self.assertNotIn(h, GW.GAME_ITEMS)
                self.assertNotIn(i, garmentdrops.DROPPED)
                self.assertFalse(h in hides or i in hides)
                self.assertNotIn(h, outfit_ids)

    def test_chain_families(self):
        """Roxy Gold and Bae-Luxe are the same base model (necklacependant_fr1_000), so they share one family as two
        named variants (like the riviere gold and silver); the other three are each their own family. No family holds
        two pieces with the same name."""
        keys = {h: F.family(h)['key'] for h in CHAINS}
        self.assertEqual(keys['10591fb9'], 'L:necklacependant_fr1_000')
        self.assertEqual(keys['d59862c3'], 'L:necklacependant_fr1_000')
        self.assertEqual(len(set(keys.values())), 4)
        fam = F.family('10591fb9')
        self.assertIn('10591fb9', fam['items'])
        self.assertIn('d59862c3', fam['items'])
        by = {}
        for p in P.PIECES:
            by.setdefault(p['fam'], []).append(p['name'])
        for k, names in by.items():
            self.assertEqual(len(names), len(set(names)), k)


class Raymond(unittest.TestCase):
    def test_named_only_npc_only(self):
        """Raymond's chain is named so a save that holds it reads with a name, but it is not offered to wear: its model
        is the mo1 ambient body, not a player body, so it is in no try-on picker and would be refused on both leads."""
        self.assertEqual(GN.label(RAYMOND), "Raymond's Chain")
        self.assertNotIn(RAYMOND, P.BY_ID)
        self.assertNotIn(RAYMOND, items.TRY_ON)
        b = T.save()
        for who in ('lucia', 'jason'):
            got = X.check_pieces(b, edit(who, [[RAYMOND, BASE]], True))[who][EMPTY].get(RAYMOND)
            self.assertNotEqual(got, [], (who, got))     # never writable: refused (not a known/compatible piece)

    def test_kodak_stays_a_look_piece(self):
        """Kodak's chain is not a try-on piece here: it is already wearable as a piece of the Kodak character look."""
        self.assertNotIn(KODAK, P.CHAIN_IDS)
        self.assertNotIn(KODAK, P.BY_ID)


class Write(unittest.TestCase):
    """The safe add/wear path on the synthetic fixture (always runs)."""

    def test_written_like_a_try_on_piece(self):
        b = T.save()
        for h, (who, _m, _d, _n) in CHAINS.items():
            kits = [[h, BASE]]
            with self.subTest(h):
                got = lambda w, allow: X.check_pieces(b, edit(w, kits, allow))[w][EMPTY][h]  # noqa: E731
                self.assertEqual(got(who, None), ['unverified_garment'])
                self.assertEqual(got(who, True), ['unwritten_garment'])
                self.assertEqual(got(OTHER[who], True), ['not_compatible'])

    def test_apply_reapply_and_remove(self):
        b = T.save()
        for h, (who, _m, _d, _n) in CHAINS.items():
            kits = [[h, BASE]]
            with self.subTest(h):
                out, log = savedit.apply(b, {'outfitEditor': edit(who, kits, True)})
                self.assertIn(h, slots_of(out, who)[EMPTY])
                self.assertFalse([x for x in log if x.get('what') == 'items'])     # nothing added to a wardrobe
                self.assertEqual(inv(out), inv(b))                                  # the inventory is untouched
                self.assertEqual(savedit.apply(out, {'outfitEditor': edit(who, kits, True)})[0], out)   # re-apply: byte no-op
                cleared, _ = savedit.apply(out, {'outfitEditor': clear(who)})
                self.assertNotIn(h, slots_of(cleared, who)[EMPTY])                  # removing takes it out
                self.assertEqual(inv(cleared), inv(b))

    def test_does_not_disturb_other_slots(self):
        b = T.save()
        before = slots_of(b, 'lucia')
        out, _ = savedit.apply(b, {'outfitEditor': edit('lucia', [['a1f5ca2e', BASE]], True)})
        after = slots_of(out, 'lucia')
        for s in before:
            if s != EMPTY:
                self.assertEqual(before[s], after[s], s)


@unittest.skipUnless(os.path.exists(SARC), 'the owner clean save SARC0000 is not on this machine')
class OnTheCleanSave(unittest.TestCase):
    """The hard safety gate on the owner's game-written saves/SARC0000 (read only)."""

    def setUp(self):
        with open(SARC, 'rb') as f:
            self.b = f.read()

    def test_apply_noop_remove_and_stability(self):
        b = self.b
        for h, (who, _m, _d, _n) in CHAINS.items():
            kits = [[h, BASE]]
            with self.subTest(h):
                self.assertEqual(X.check_pieces(b, edit(who, kits, True, SLOT[who]))[who][SLOT[who]][h], ['unwritten_garment'])
                self.assertEqual(X.check_pieces(b, edit(OTHER[who], kits, True, SLOT[OTHER[who]]))[OTHER[who]][SLOT[OTHER[who]]][h],
                                 ['not_compatible'])
                out, log = savedit.apply(b, {'outfitEditor': edit(who, kits, True, SLOT[who])})
                self.assertIn(h, slots_of(out, who)[SLOT[who]])
                self.assertFalse([x for x in log if x.get('what') == 'items'])
                self.assertEqual(inv(out), inv(b))                                  # inventory untouched
                # second apply is a byte no-op
                self.assertEqual(savedit.apply(out, {'outfitEditor': edit(who, kits, True, SLOT[who])})[0], out)
                # removing takes the chain out, leaves the inventory and every other outfit slot as they were
                cleared, _ = savedit.apply(out, {'outfitEditor': clear(who, SLOT[who])})
                self.assertNotIn(h, slots_of(cleared, who)[SLOT[who]])
                self.assertEqual(inv(cleared), inv(b))
                bslots = slots_of(b, who)
                cslots = slots_of(cleared, who)
                for s in bslots:
                    if s != SLOT[who]:
                        self.assertEqual(bslots[s], cslots[s], s)
                # add/remove is a bounded fixpoint: the save never grows past the first write
                cycle = lambda s: savedit.apply(savedit.apply(s, {'outfitEditor': edit(who, kits, True, SLOT[who])})[0],  # noqa: E731
                                                {'outfitEditor': clear(who, SLOT[who])})[0]
                s1 = cycle(b)
                self.assertEqual(cycle(s1), s1)


if __name__ == '__main__':
    unittest.main()
