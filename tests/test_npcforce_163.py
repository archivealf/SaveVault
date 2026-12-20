# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Force NPC-only clothes onto a character (1.63.1, npcforce; the owner: "if people want to have npc clothes they can,
just have an experimental flag for it"). Wear it now gains a top-level 'force' flag (default off, experimental, may not
render). With force on, npcdress.plan() lets an 'npc_only' or 'not_compatible' piece through: it is written only as a
worn-record kit, never added to the wardrobe catalogue and never given a worn flag. With force off or absent the
behaviour is unchanged (still refused), and every other guard (bad_state, slot_clash, hides_outfit, ...) still fires
whether force is on or off.

The synthetic save of test_mandybatch_160 pins the flag; a game-written save (SARC0000) proves the round-trip when it
is on this machine (read only), skipped otherwise. NOT TESTED ON A PS5."""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on sys.path)
import charlooks as L
import equip
import featurelib as fl
import items
import money
import npcdress as N
import savedit
import test_mandybatch_160 as MB

MANDY = {'experimental': True, 'lucia': {'preset': 'mandy', 'parts': ['face', 'hair', 'body', 'outfit']}}
WHO = 'lucia'
STATE = '44e21c90'
SAVE = pathlib.Path('/home/helm/projects/gta-6-save/saves/SARC0000')


def worn(b, who=WHO):
    return L.worn_state(fl.Save(b).text(L.LOOKS), who)['kits'][1]


def find_npc_only(b, who=WHO):
    """A genuinely npc_only garment on save b (NPC look on): a clothing item catalogue-wearable by neither body and not
    already worn, that the engine refuses with 'npc_only' without force, and is clothes (not a look piece, so the
    round-trip keeps the look pieces unchanged)."""
    now = {k for k, _ in worn(b, who)}
    other = next(w for w in L.WHO if w != who)
    for h, e in items.ITEMS.items():
        if e.get('k') != 'clothing':
            continue
        k = '%08x' % h
        if k in now or L.slot_wearable(who, k) or L.slot_wearable(other, k) or not N.is_clothes(who, k):
            continue
        try:
            N.apply(b, {'experimental': True, who: {'kits': [[k, STATE]]}})
        except fl.FeatureError as ex:
            if str(ex) == 'npc_only':
                return k
    raise unittest.SkipTest('no genuinely npc_only garment found')


def find_npc_look_piece(b, who=WHO):
    """A genuinely npc_only piece that is a look piece (N.is_piece: an NPC's own drawn face/hair/body/overlay piece, the
    kind a full Roxy outfit holds), not clothes, catalogue-wearable by neither body and not already worn. It refuses
    with 'npc_only' without force; with force on it can't be written as a worn-record kit and is declined (#497)."""
    now = {k for k, _ in worn(b, who)}
    other = next(w for w in L.WHO if w != who)
    for (pw, _pid), p in L.PRESETS.items():
        if pw != who:
            continue
        for k, _s in (p.get('worn') or []) + (p.get('looked') or []):
            if k in now or not N.is_piece(who, k) or L.slot_wearable(who, k) or L.slot_wearable(other, k):
                continue
            try:
                N.apply(b, {'experimental': True, who: {'kits': [[k, STATE]]}})
            except fl.FeatureError as ex:
                if str(ex) == 'npc_only':
                    return k
    raise unittest.SkipTest('no genuinely npc_only look piece found')


class Force(unittest.TestCase):
    def setUp(self):
        b, self.own = MB.synthetic()
        self.b = b
        self.a, _ = savedit.apply(b, {'charLooks': MANDY})
        self.piece = find_npc_only(self.a)
        self.look_piece = find_npc_look_piece(self.a)

    def code(self, b, edit):
        with self.assertRaises(fl.FeatureError) as e:
            N.apply(b, edit)
        return str(e.exception)

    def test_force_lets_an_npc_only_piece_through(self):
        out, log = N.apply(self.a, {'experimental': True, 'force': True, WHO: {'kits': [[self.piece, STATE]]}})
        kits = worn(out)
        self.assertIn(self.piece, {k for k, _ in kits})             # it lands in the worn kits
        self.assertEqual(log[-1]['step'], 'wear')
        # written only as a worn record: no catalogue add, no worn flag (the inventory section is untouched)
        self.assertEqual(fl.Save(self.a).text(money.SEC_INV), fl.Save(out).text(money.SEC_INV))
        # the look's face, hair and body pieces stay exactly as they were
        self.assertEqual(N.pieces(WHO, worn(self.a)), N.pieces(WHO, kits))
        # the save still parses and the same force edit again changes nothing
        json.loads(fl.Save(out).text(L.LOOKS))
        self.assertEqual(N.apply(out, {'experimental': True, 'force': True, WHO: {'kits': [[self.piece, STATE]]}}), (out, []))

    def test_without_force_still_refuses_npc_only(self):
        self.assertEqual(self.code(self.a, {'experimental': True, WHO: {'kits': [[self.piece, STATE]]}}), 'npc_only')
        # force: false is the same as absent
        self.assertEqual(self.code(self.a, {'experimental': True, 'force': False, WHO: {'kits': [[self.piece, STATE]]}}), 'npc_only')

    def test_other_guards_still_fire_with_force_on(self):
        # a bad StateName is refused even with force on
        self.assertEqual(self.code(self.a, {'experimental': True, 'force': True, WHO: {'kits': [[self.piece, '12345678']]}}), 'bad_state')
        # a piece that hides the outfit is refused even with force on
        hides = '%08x' % next(iter(equip.HIDES[WHO]))
        self.assertEqual(self.code(self.a, {'experimental': True, 'force': True, WHO: {'kits': [[hides, STATE]]}}), 'hides_outfit')

    def test_force_must_be_a_bool(self):
        self.assertEqual(self.code(self.a, {'experimental': True, 'force': 'yes', WHO: {'kits': [[self.own[1], STATE]]}}), 'bad_request')
        self.assertEqual(self.code(self.a, {'experimental': True, 'force': 1, WHO: {'kits': [[self.own[1], STATE]]}}), 'bad_request')

    # 1.64.0 (forceverify #497, then forcewear #500): a forced piece that is a look piece used to be written and fail
    # the read-back (1.63.1), then be raised as a blocking npc_look_piece at save. A look-piece-only forced outfit now
    # declines gracefully: the save goes through byte-unchanged and the log surfaces the declined piece, no save error.
    def test_force_look_piece_is_declined_not_a_save_error(self):
        out, log = N.apply(self.a, {'experimental': True, 'force': True, WHO: {'kits': [[self.look_piece, STATE]]}})
        self.assertEqual(out, self.a)                               # nothing written: the save is byte-unchanged
        dec = next(e for e in log if e.get('feature') == 'npcdress' and e['step'] == 'declined')
        self.assertIn(self.look_piece, dec['declined'])             # the log says which piece was left off
        self.assertEqual(N.pieces(WHO, worn(self.a)), N.pieces(WHO, worn(out)))   # the look's own pieces are untouched

    def test_force_look_piece_without_force_still_npc_only(self):
        self.assertEqual(self.code(self.a, {'experimental': True, WHO: {'kits': [[self.look_piece, STATE]]}}), 'npc_only')
        self.assertEqual(self.code(self.a, {'experimental': True, 'force': False, WHO: {'kits': [[self.look_piece, STATE]]}}), 'npc_only')

    def test_force_mixed_applies_clothes_declines_look_piece(self):
        # an outfit with a wearable npc_only piece and a non-round-tripping look piece: the clothes go on, the look
        # piece is declined, and the look's own face/hair/body pieces stay exactly as they were
        out, log = N.apply(self.a, {'experimental': True, 'force': True, WHO: {'kits': [[self.piece, STATE], [self.look_piece, STATE]]}})
        kits = worn(out)
        worn_now = {k for k, _ in kits}
        self.assertIn(self.piece, worn_now)                         # the clothes piece went on
        self.assertNotIn(self.look_piece, worn_now)                 # the look piece was left off
        wear = next(e for e in log if e.get('feature') == 'npcdress' and e['step'] == 'wear')
        self.assertIn(self.look_piece, wear['declined'])            # the log says which piece was declined
        self.assertEqual(N.pieces(WHO, worn(self.a)), N.pieces(WHO, kits))   # look pieces untouched
        json.loads(fl.Save(out).text(L.LOOKS))                      # the save parses
        # the inventory is untouched (forced pieces are worn-record only)
        self.assertEqual(fl.Save(self.a).text(money.SEC_INV), fl.Save(out).text(money.SEC_INV))
        # the same edit again is a byte no-op (the clothes are already on); the look piece is still surfaced as declined
        out2, log2 = N.apply(out, {'experimental': True, 'force': True, WHO: {'kits': [[self.piece, STATE], [self.look_piece, STATE]]}})
        self.assertEqual(out2, out)                                 # byte-identical: nothing newly written
        self.assertFalse([e for e in log2 if e.get('feature') == 'npcdress' and e.get('step') == 'wear'])
        self.assertIn(self.look_piece, next(e for e in log2 if e.get('step') == 'declined')['declined'])


@unittest.skipUnless(SAVE.exists(), 'the game-written save is not on this machine')
class RealRoundTrip(unittest.TestCase):
    def test_force_round_trips_on_a_real_save(self):
        b = SAVE.read_bytes()
        a, _ = savedit.apply(b, {'charLooks': MANDY})
        self.assertTrue(N.look_now(fl.Save(a).text(L.LOOKS), WHO))
        piece = find_npc_only(a)
        self.assertEqual(str(self._raises(a, {'experimental': True, WHO: {'kits': [[piece, STATE]]}})), 'npc_only')
        out, _ = N.apply(a, {'experimental': True, 'force': True, WHO: {'kits': [[piece, STATE]]}})
        reload = fl.Save(out)
        t = reload.text(L.LOOKS)
        json.loads(t)                                               # the rebuilt save parses
        self.assertIn(piece, {k for k, _ in worn(out)})            # the forced piece is in the worn record
        self.assertTrue(N.look_now(t, WHO))                        # the NPC look is still on
        self.assertEqual(N.pieces(WHO, worn(a)), N.pieces(WHO, worn(out)))

    def _raises(self, b, edit):
        with self.assertRaises(fl.FeatureError) as e:
            N.apply(b, edit)
        return e.exception


if __name__ == '__main__':
    unittest.main()
