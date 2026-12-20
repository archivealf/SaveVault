# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Force NPC clothing, fixed for 1.64.0 (forcewear, GitHub #500; HGM, tester dari.anis on Discord, PS5). Two fixes to
Wear it now's experimental 'force' path:

 1. NO HARD-FAIL AT SAVE. With force on, a requested outfit that is only look pieces (an NPC's own drawn face, hair or
    body, which can't be written as clothes) used to raise a blocking npc_look_piece error that failed the WHOLE Save
    edits ("an error pops up when I go to save"). It now declines those pieces gracefully: the save goes through for
    everything else, nothing is written for the look-only outfit, and the log surfaces the declined pieces.

 2. WEAR IT ON ('wear' top-level flag, experimental, opt-in, off by default). A garment is "equipped" in two marks
    (equip.py): its kit in the worn outfit and EquippedFlags true on its wardrobe row. force already writes the first
    for an NPC-only piece; 'wear' writes the second too, so the game loads it on - but ONLY when the character already
    owns a plain (non-vest) wardrobe row for the piece. A genuinely NPC-only piece has no wardrobe row for this body
    (GitHub #312); a row for it can't be verified offline and fabricating one risks a bad load, so the worn flag is left
    to the console (the log's 'wearBound') and the piece is still written into the worn record. A look piece is never
    given a worn flag. Whether the game then DRAWS an NPC-only piece on the player is a console render limit.

NOT TESTED ON A PS5."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on sys.path)
import charlooks as L
import equip
import featurelib as fl
import items
import money
import npcdress as N
import player as P
import savedit
import test_mandybatch_160 as MB
import test_npcforce_163 as NF

MANDY = NF.MANDY
WHO = NF.WHO
STATE = NF.STATE


def worn(b, who=WHO):
    return NF.worn(b, who)


def own_row(b, who, item, slot, flag=False):
    """Give `who` a plain owned wardrobe row for `item` (hex) at `slot` (int). A fixture helper only: it models a forced
    piece the character happens to own, so wear-on has a real row to complete the EquippedFlags mark on."""
    s = fl.Save(b)
    doc = json.loads(s.text(money.SEC_INV))
    for iv in doc[fl.CODE][fl.key(money.SEC_INV)][P.K_INVENTORIES]:
        iid = iv.get(P.K_INVENTORY_ID) if isinstance(iv, dict) else None
        if isinstance(iid, int) and iid & fl.M32 == P.INVENTORY_ID[who]:
            w = iv[P.K_WARDROBE]
            for key, val in ((money.K_ITEM, int(item, 16)), (money.K_SLOT, slot), (money.K_FLAG, bool(flag))):
                arr = w[key]['$data'] if isinstance(w[key], dict) and '$data' in w[key] else w[key]
                arr.append(val)
    s.set_text(money.SEC_INV, json.dumps(doc, separators=(',', ':')).encode())
    return s.build()


def find_not_compatible(b, who=WHO):
    """A catalogue clothing item the OTHER character can wear but this one cannot (the engine refuses it 'not_compatible'
    without force), at an ordinary (non-vest) slot, that is clothes and not a look piece and isn't already worn."""
    now = {k for k, _ in worn(b, who)}
    other = next(w for w in L.WHO if w != who)
    for h, e in items.ITEMS.items():
        if e.get('k') != 'clothing':
            continue
        k = '%08x' % h
        if k in now or L.slot_wearable(who, k) or not L.slot_wearable(other, k):
            continue
        if not N.is_clothes(who, k) or N.is_piece(who, k) or int(e['s'], 16) in items.VEST_SLOTS:
            continue
        return k, int(e['s'], 16)
    raise unittest.SkipTest('no not_compatible clothing item found')


class GracefulSave(unittest.TestCase):
    """Fix 1: a forced look-piece-only outfit no longer fails the whole save."""

    def setUp(self):
        self.b, _ = MB.synthetic()
        self.a, _ = savedit.apply(self.b, {'charLooks': MANDY})
        self.look_piece = NF.find_npc_look_piece(self.a)

    def test_look_piece_only_force_does_not_block_the_save(self):
        # the whole Save edits: the Mandy look AND a forced outfit that is only a look piece, in one go. It must not
        # raise (1.63.1 raised npc_look_piece here and failed the save); the look still applies, the piece is declined.
        out, log = savedit.apply(self.b, {'charLooks': MANDY,
                                          'npcDress': {'experimental': True, 'force': True, WHO: {'kits': [[self.look_piece, STATE]]}}})
        self.assertTrue(N.look_now(fl.Save(out).text(L.LOOKS), WHO))         # the NPC look went on: the save went through
        dec = next(e for e in log if e.get('feature') == 'npcdress' and e.get('step') == 'declined')
        self.assertIn(self.look_piece, dec['declined'])                     # the declined piece is surfaced, not raised
        json.loads(fl.Save(out).text(L.LOOKS))                              # the rebuilt save parses

    def test_look_piece_only_apply_is_byte_unchanged(self):
        out, log = N.apply(self.a, {'experimental': True, 'force': True, WHO: {'kits': [[self.look_piece, STATE]]}})
        self.assertEqual(out, self.a)                                       # nothing written
        self.assertIn(self.look_piece, next(e for e in log if e['step'] == 'declined')['declined'])


class WearOn(unittest.TestCase):
    """Fix 2: the 'wear' opt-in writes the EquippedFlags worn mark for a forced piece the character owns a row for, and
    reports a genuinely NPC-only (rowless) piece as console-bound rather than fabricating an unverifiable row."""

    def setUp(self):
        self.b, self.own = MB.synthetic()
        self.a, _ = savedit.apply(self.b, {'charLooks': MANDY})
        self.piece = NF.find_npc_only(self.a)
        self.look_piece = NF.find_npc_look_piece(self.a)

    def _rowflag(self, b, item):
        for ih, _sl, f in equip._wardrobes(fl.Save(b).text(money.SEC_INV))[WHO][1]:
            if ih == int(item, 16):
                return f
        return None

    def test_wear_writes_the_worn_flag_for_an_owned_forced_piece(self):
        # a forced piece the character owns a plain row for (unequipped): wear-on completes the second "equipped" mark.
        item, slot = find_not_compatible(self.a)
        a = own_row(self.a, WHO, item, slot, flag=False)
        self.assertFalse(self._rowflag(a, item))                            # it starts unequipped
        out, log = N.apply(a, {'experimental': True, 'force': True, 'wear': True, WHO: {'kits': [[item, STATE]]}})
        self.assertIn(item, {k for k, _ in worn(out)})                      # in the worn record (the first mark)
        self.assertTrue(self._rowflag(out, item))                           # EquippedFlags now true (the second mark)
        wear = next(e for e in log if e.get('feature') == 'npcdress' and e['step'] == 'wear')
        self.assertIn(item, wear['wearOn'])                                 # the log says it was marked to load on
        self.assertEqual(N.pieces(WHO, worn(a)), N.pieces(WHO, worn(out)))  # look pieces untouched
        json.loads(fl.Save(out).text(L.LOOKS))
        json.loads(fl.Save(out).text(money.SEC_INV))
        # re-apply is a byte no-op (both marks already set)
        self.assertEqual(N.apply(out, {'experimental': True, 'force': True, 'wear': True, WHO: {'kits': [[item, STATE]]}}), (out, []))

    def test_wear_without_it_leaves_the_owned_row_unequipped(self):
        # force alone (wear off) keeps the old behaviour: the piece goes in the worn record, the row stays unequipped
        item, slot = find_not_compatible(self.a)
        a = own_row(self.a, WHO, item, slot, flag=False)
        out, _ = N.apply(a, {'experimental': True, 'force': True, WHO: {'kits': [[item, STATE]]}})
        self.assertIn(item, {k for k, _ in worn(out)})
        self.assertFalse(self._rowflag(out, item))                          # no worn flag without wear

    def test_wear_on_a_rowless_npc_only_piece_is_console_bound(self):
        # a genuinely NPC-only piece the character does not own: wear-on does NOT fabricate a row; the worn flag is left
        # to the console, the inventory is untouched, and the piece is still written into the worn record.
        out, log = N.apply(self.a, {'experimental': True, 'force': True, 'wear': True, WHO: {'kits': [[self.piece, STATE]]}})
        self.assertIn(self.piece, {k for k, _ in worn(out)})                # still present in the worn record
        self.assertEqual(fl.Save(self.a).text(money.SEC_INV), fl.Save(out).text(money.SEC_INV))   # no fabricated row
        wear = next(e for e in log if e.get('feature') == 'npcdress' and e['step'] == 'wear')
        self.assertIn(self.piece, wear['wearBound'])                        # reported console-bound
        self.assertNotIn(self.piece, wear['wearOn'])
        self.assertEqual(N.apply(out, {'experimental': True, 'force': True, 'wear': True, WHO: {'kits': [[self.piece, STATE]]}}), (out, []))

    def test_wear_never_marks_a_look_piece(self):
        # a look piece is declined even with wear on (never given a worn flag), and the save is byte-unchanged
        out, log = N.apply(self.a, {'experimental': True, 'force': True, 'wear': True, WHO: {'kits': [[self.look_piece, STATE]]}})
        self.assertEqual(out, self.a)
        self.assertEqual(fl.Save(self.a).text(money.SEC_INV), fl.Save(out).text(money.SEC_INV))
        self.assertIn(self.look_piece, next(e for e in log if e['step'] == 'declined')['declined'])

    def test_wear_must_be_a_bool(self):
        with self.assertRaises(fl.FeatureError) as e:
            N.apply(self.a, {'experimental': True, 'force': True, 'wear': 'yes', WHO: {'kits': [[self.piece, STATE]]}})
        self.assertEqual(str(e.exception), 'bad_request')


if __name__ == '__main__':
    unittest.main()
