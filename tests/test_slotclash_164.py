# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Relax the Outfit editor's slot_clash refusal behind an experimental opt-in, 1.64.0 (slotclash-164; Discord
fad3dtob1ack and others). Two garments at one wardrobe slot (fishnets under a thong, a second layer of socks, two
T-shirts) are normally refused 'slot_clash', one knocking the other off. The top-level 'allowSlotClash' flag, off by
default and set by the UI only with the master Experimental switch on, lets them share the slot instead.

This pins the behaviour:
  * Default / flag absent / flag off: still refused 'slot_clash', byte for byte (no regression).
  * Experimental + allowSlotClash on a clashing pair that otherwise verifies: both pieces are written at the shared
    wardrobe slot, through the SAME verify / round-trip guards, and the same edit again changes nothing.
  * The flag must be a bool.
  * Only the slot_clash refusal is downgraded. Every OTHER guard still fires with the flag on: a HARD refusal in the
    same slot (hides_outfit, not_compatible, bad_state, unverified_garment), slot_worn, and the apply verify / round-trip
    (a relaxed write that cannot re-parse to the plan is still refused, never written garbage).

KNOWN CONSOLE HAZARD, NOT TESTED ON A PS5: a PS5 hid the WHOLE outfit that had two pieces at one wardrobe slot
(engine/moddedlooks.py IDEAS NOT USED). That is why this is experimental-only, warned (keep a backup), and never the
default."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest
from unittest import mock

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import featurelib as fl
import outfiteditor as X
import savedit
import test_outfits as T
import test_outfit_editor as OE

TEES_J = OE.TEES_J                                                # two of Jason's T-shirts: one wardrobe slot (025dd593)
EMPTY_J = OE.EMPTY_J
BASE = OE.BASE
GLOVES_J = OE.GLOVES_J                                            # hides a whole outfit (equip.HIDES): a HARD refusal
SPARE = OE.SPARE


def code(fn):
    try:
        fn()
    except savedit.SaveError as e:                               # FeatureError is one
        return str(e)
    return None


def clashing_tees():
    """The two T-shirts in the states a PS5 showed them (PS5_SEEN), so each piece verifies on its own: the only thing
    wrong with the pair is the shared wardrobe slot (slot_clash)."""
    return [['%08x' % g, '%08x' % st] for g, st in sorted(X.PS5_SEEN['jason']) if '%08x' % g in TEES_J]


class SlotClashRelax(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def edit(self, kits, slot=EMPTY_J, who='jason', clash=None, label='cbe62f7c'):
        e = {who: {'slots': {'%08x' % slot: {'kits': kits, 'label': label}}}}
        if clash is not None:
            e['allowSlotClash'] = clash
        return e

    def test_default_still_refuses(self):
        tees = clashing_tees()
        self.assertEqual(len(tees), 2)
        self.assertEqual(code(lambda: X.apply(self.b, self.edit(tees))), 'slot_clash')                 # flag absent
        self.assertEqual(code(lambda: X.apply(self.b, self.edit(tees, clash=False))), 'slot_clash')    # flag off

    def test_default_refusal_writes_nothing(self):
        base = X.read(self.b)
        self.assertEqual(code(lambda: X.apply(self.b, self.edit(clashing_tees()))), 'slot_clash')
        self.assertEqual(X.read(self.b), base)

    def test_experimental_flag_writes_both_and_round_trips(self):
        tees = clashing_tees()
        e = self.edit(tees, clash=True)
        # the clash is gone from check (no raise); the pieces themselves were already verified (PS5_SEEN), so no probs
        self.assertEqual(X.check(self.b, e), {'jason': {'%08x' % EMPTY_J: []}})
        out, log = X.apply(self.b, e)
        self.assertEqual([[k['id'], k['state']] for k in OE.slot_of(out, 'jason', EMPTY_J)['kits']], tees)
        # both pieces really share one wardrobe slot: this is the slot_clash condition, now written
        ev = X._Evidence(fl.Save(out).text(X.SEC), fl.Save(out).text(X.money.SEC_INV), 'jason')
        self.assertTrue(X.slot_clash([(int(g, 16), equip._kit_slot(int(g, 16), ev.rowmap)) for g, _ in tees]))
        self.assertEqual(X.apply(out, e), (out, []))                                                   # re-apply: no-op

    def test_flag_must_be_a_bool(self):
        for bad in ('yes', 1, 0, 'true'):
            with self.subTest(bad=bad):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit(clashing_tees(), clash=bad))), 'bad_request')

    def test_through_the_save_pipeline(self):
        out, _ = savedit.apply(self.b, {'outfitEditor': self.edit(clashing_tees(), clash=True)})
        self.assertEqual([k['id'] for k in OE.slot_of(out, 'jason', EMPTY_J)['kits']], [g for g, _ in clashing_tees()])
        self.assertEqual(code(lambda: savedit.apply(self.b, {'outfitEditor': self.edit(clashing_tees())})), 'slot_clash')

    def test_hard_refusal_in_the_same_slot_still_fires(self):
        # a hides_outfit piece added to the clashing pair: even with the slot-clash relaxed, the HARD refusal wins
        kits = clashing_tees() + [['%08x' % GLOVES_J, '44e21c90']]
        self.assertEqual(code(lambda: X.apply(self.b, self.edit(kits, clash=True))), 'hides_outfit')

    def test_other_guards_still_fire_with_the_flag_on(self):
        lucia_top = next(e['id'] for e in X.items.ITEMS.values() if e['l'] == 4 and e['c'] == 'L')
        cases = {
            'not_compatible': clashing_tees() + [[lucia_top, '44e21c90']],
            'unverified_garment': clashing_tees() + [['0badf00d', '44e21c90']],
            'bad_state': clashing_tees() + [['5de8bb60', '12345678']],
        }
        for want, kits in cases.items():
            with self.subTest(want):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit(kits, clash=True))), want)

    def test_verify_round_trip_still_guards_a_relaxed_write(self):
        # if a relaxed write cannot re-parse to the plan, apply must still refuse (verify_failed), never write garbage.
        tees = clashing_tees()
        e = self.edit(tees, clash=True)
        orig = X.O._verify

        def boom(t, t2, writes):
            orig(t, t2, writes)
            raise fl.FeatureError('verify_failed')
        with mock.patch.object(X.O, '_verify', boom):
            self.assertEqual(code(lambda: X.apply(self.b, e)), 'verify_failed')
        self.assertEqual(X.apply(self.b, e)[0] is not self.b, True)   # unpatched, the same edit does write


if __name__ == '__main__':
    unittest.main()
