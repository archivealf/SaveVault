# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage, WHEEL EDIT KEEPS BULLETPROOF (Discord, red.john666; todo_164): a car bulletproofed in Save Garage loses its
run-flat tyre armour layer when its WHEEL kit is changed in game (the game drops it; test_wheelproof_160 pins that Save
Garage's own wheel/part write never drops a protection word). The quality-of-life fix is read-only detection plus a
message: a car that kept its bulletproof glass and body armour but has no run-flat tyre armour (the signature of an
in-game wheel change) is flagged protectionTyresDropped, and Make Bulletproof fits the full set back.

These tests pin the detection flag (both the three-part and the five-part-stack signatures), that it is off for a full
set, a glass-only or body-only car, and a weak-body car, and that Make Bulletproof restores the tyre layer and round
trips. They do NOT change what a wheel/part edit writes - that stays correct (see test_wheelproof_160)."""
import unittest
import zlib

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
from test_garage_trunks_add_157 import base_save

GLASS = 0xb8f23806
TYRES, OLD_TYRES = 0x814a5969, 0x701436fd
BODY, OLD_BODY = 0xf9951ee2, 0x06f8b9a9
WEAK_BODY = 0xcdfb47ab                                   # body _01: bullets go through (protectionWeak)
OTHER = (0x11111111, 0x22222222)


def car(*parts, **kw):
    return base_save([dict(model='furia', key=0x1001, spot=0, words=OTHER + parts, signed_crc=True, **kw)])


def view(data):
    v, = g.read(data)['vehicles']
    return v


def words_of(data, key=0x1001):
    recs = fl.payload(fl.Save(data).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    rec, = [r for r in recs if r[g.K_REC_ID] & g.M32 == key]
    raw = g._record_raw(rec)
    assert zlib.crc32(raw) == rec[g.K_REC_CRC] & g.M32
    return list(g.record_words(raw))


def make_bulletproof(data, on=True, key='00001001'):
    return g.apply(data, dict(experimental=True, bulletproof=[dict(key=key, on=on)]))


class TyresDroppedDetection(unittest.TestCase):
    def test_flag_on_for_the_wheel_change_signature(self):
        # Three-part bulletproof minus the tyres layer (glass + body, the game dropped the run-flat tyres).
        v = view(car(GLASS, BODY))
        self.assertEqual(v['protection'], ['glass', 'body'])
        self.assertTrue(v['protectionEdit'])
        self.assertTrue(v['protectionTyresDropped'])
        self.assertFalse(v['protectionStacked'])
        self.assertFalse(v['protectionWeak'])

    def test_flag_on_for_the_stacked_signature(self):
        # A five-part stack minus the tyres layer keeps both body grades; still the dropped-tyres signature.
        v = view(car(GLASS, BODY, OLD_BODY))
        self.assertEqual(v['protection'], ['glass', 'body'])
        self.assertTrue(v['protectionTyresDropped'])

    def test_flag_off_for_a_full_set(self):
        for parts in ((GLASS, TYRES, BODY), (GLASS, TYRES, OLD_TYRES, BODY, OLD_BODY)):
            with self.subTest(parts=parts):
                v = view(car(*parts))
                self.assertIn('tyres', v['protection'])
                self.assertFalse(v['protectionTyresDropped'])

    def test_flag_off_without_both_other_layers(self):
        # Needs glass AND body present; glass-only or body-only is not the wheel-change signature.
        self.assertFalse(view(car(GLASS)).get('protectionTyresDropped'))
        self.assertFalse(view(car(BODY)).get('protectionTyresDropped'))
        self.assertFalse(view(car()).get('protectionTyresDropped'))

    def test_flag_off_for_a_weak_body(self):
        v = view(car(GLASS, WEAK_BODY))
        self.assertTrue(v['protectionWeak'])
        self.assertEqual(v['protection'], ['glass'])       # a weak body grade does not count as body
        self.assertFalse(v['protectionTyresDropped'])


class MakeBulletproofRestoresTyres(unittest.TestCase):
    def test_restores_only_the_missing_tyre_layer_and_round_trips(self):
        src = car(GLASS, BODY)
        self.assertTrue(view(src)['protectionTyresDropped'])

        out, log = make_bulletproof(src, True)
        self.assertTrue(log)                               # it actually wrote the tyre layer back
        after = words_of(out)
        self.assertEqual(after, list(OTHER) + [GLASS, BODY, TYRES])
        got = view(out)
        self.assertEqual(got['protection'], ['glass', 'tyres', 'body'])
        self.assertFalse(got['protectionTyresDropped'])    # the note is gone once the set is whole

        # Re-applying is a no-op: the full set is already there (reapply stays safe, as the player found).
        self.assertEqual(make_bulletproof(out, True), (out, []))

    def test_stacked_signature_restores_the_tyres_grade(self):
        src = car(GLASS, BODY, OLD_BODY)
        out, log = make_bulletproof(src, True)
        self.assertTrue(log)
        self.assertIn('tyres', view(out)['protection'])
        self.assertFalse(view(out)['protectionTyresDropped'])


if __name__ == '__main__':
    unittest.main()
