# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage, WHEEL/PART EDIT KEEPS BULLETPROOF (Discord, red.john666): a player saw a car's bulletproofing drop from
five parts to three (the run-flat tyre armour layer lost) after changing the WHEEL kit, and reapplying Make
Bulletproof in Save Garage restored all five. The drop is GAME-SIDE: when the wheels change in game the game drops the
run-flat tyre armour (both tyre grade words, the "tyres" layer, five parts to three), and reapplying the protection in
Save Garage writes the tyre armour words back.

Save Garage's own part/wheel write does NOT drop a protection word: an armour word (glass b8f23806, tyres 814a5969 and
701436fd, body f9951ee2 and 06f8b9a9) is never an option of any mod slot (nor in gmods.LOOSE_SLOT), so _car_mods never
attributes one to a slot and a wheel/part edit (_mod_changes, _swap_changes) only ever swaps the edited slot's own word,
leaving the record's protection words exactly as they were. These tests pin that: a wheel edit (rims, wheel size, a
whole wheel kit at once), a rim removed, a rim added from stock, and a Merge Cars part swap all keep every protection
word the car had, and a fully protected car stays a recognised five-part stack."""
import unittest

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import garagemods as gmods
from test_garage_trunks_add_157 import base_save

GLASS = 0xb8f23806
TYRES, OLD_TYRES = 0x814a5969, 0x701436fd
BODY, OLD_BODY = 0xf9951ee2, 0x06f8b9a9
FULL = (GLASS, TYRES, OLD_TYRES, BODY, OLD_BODY)        # all five armour words = a recognised stack (5 parts)
OTHER = (0x11111111, 0x22222222)                        # ordinary words the edit must also leave alone

# Models with an editable rims slot that can also carry protection (same set the protection tests use).
MODELS = ('furia', 'thrax', 'patriot3', 'landstalker2')


def words_of(data, key=0x1001):
    """The record's word list, with its CRC checked (a corrupt write would fail here)."""
    import zlib
    recs = fl.payload(fl.Save(data).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    rec, = [r for r in recs if r[g.K_REC_ID] & g.M32 == key]
    raw = g._record_raw(rec)
    assert zlib.crc32(raw) == rec[g.K_REC_CRC] & g.M32
    return list(g.record_words(raw))


def armour(words):
    return sorted(w for w in words if w in g.PROTECTION_WORDS)


class WheelEditKeepsProtection(unittest.TestCase):
    def _car(self, model, extra_words):
        return base_save([dict(model=model, key=0x1001, spot=0, words=OTHER + FULL + extra_words, signed_crc=True)])

    def _edit(self, src, set_):
        req = {'mods': [{'key': fl.hexid(0x1001), 'set': set_}], 'experimental': True}
        return g.apply(src, req)

    def test_full_protection_survives_every_wheel_edit(self):
        for model in MODELS:
            mh = g.J(model)
            slots = gmods.slots(mh)
            rims = slots['rims']['options']
            sizes = slots['wheel_rim_size']['options']
            calip = slots['respray_wheel_brake_caliper']['options']
            cases = {
                'change rims': ((rims[0],), {'rims': fl.hexid(rims[5])}),
                'add rims from stock': ((), {'rims': fl.hexid(rims[5])}),
                'change wheel size': ((sizes[0],), {'wheel_rim_size': fl.hexid(sizes[3])}),
                'whole wheel kit at once': ((rims[0], sizes[0]), {
                    'rims': fl.hexid(rims[9]), 'wheel_rim_size': fl.hexid(sizes[4]),
                    'respray_wheel_brake_caliper': fl.hexid(calip[2])}),
            }
            if slots['rims']['nullable']:                  # some models cannot run without rims (mod_no_stock)
                cases['remove rims'] = ((rims[0],), {'rims': None})
            for name, (extra, set_) in cases.items():
                with self.subTest(model=model, case=name):
                    src = self._car(model, extra)
                    before = words_of(src)
                    self.assertEqual(armour(before), armour(FULL))     # all five present to begin with
                    view, = g.read(src)['vehicles']
                    self.assertEqual(view['protection'], ['glass', 'tyres', 'body'])
                    self.assertTrue(view['protectionStacked'])

                    out, log = self._edit(src, set_)
                    after = words_of(out)
                    # Save Garage dropped no armour word: the wheel edit kept the full stack.
                    self.assertEqual(armour(after), armour(FULL))
                    self.assertFalse(set(armour(before)) - set(armour(after)))
                    view2, = g.read(out)['vehicles']
                    self.assertEqual(view2['protection'], ['glass', 'tyres', 'body'])
                    self.assertTrue(view2['protectionStacked'])
                    # The edit did change something that was not protection (a real wheel write, not a no-op).
                    self.assertTrue(log)
                    self.assertNotEqual(before, after)
                    # Nothing outside the armour words and the edited wheel words moved around.
                    self.assertEqual([w for w in before if w not in g.PROTECTION_WORDS and w in OTHER],
                                     list(OTHER))
                    self.assertEqual([w for w in after if w in OTHER], list(OTHER))

    def test_partial_protection_tyres_only_survives_wheel_edit(self):
        # The reported loss was the tyres layer (both tyre grades). A car that has only that layer keeps it too.
        mh = g.J('furia')
        rims = gmods.slots(mh)['rims']['options']
        src = base_save([dict(model='furia', key=0x1001, spot=0,
                              words=OTHER + (TYRES, OLD_TYRES) + (rims[0],), signed_crc=True)])
        view, = g.read(src)['vehicles']
        self.assertEqual(view['protection'], ['tyres'])
        out, log = self._edit(src, {'rims': fl.hexid(rims[5])})
        self.assertTrue(log)
        after = words_of(out)
        self.assertEqual(armour(after), sorted((TYRES, OLD_TYRES)))
        view2, = g.read(out)['vehicles']
        self.assertEqual(view2['protection'], ['tyres'])

    def test_merge_cars_part_swap_keeps_protection(self):
        # The "parts from other cars" write (Merge Cars) is the other part-word path; it must not drop armour either.
        mh = g.J('furia')
        rims = gmods.slots(mh)['rims']['options']
        src = base_save([dict(model='furia', key=0x1001, spot=0,
                              words=OTHER + FULL + (rims[0],), signed_crc=True)])
        before = words_of(src)
        self.assertEqual(armour(before), armour(FULL))
        # Swap the fitted rim out for a different rim via the part-swap path (put one, drop the old).
        req = {'mmSwaps': [{'key': fl.hexid(0x1001), 'put': [fl.hexid(rims[7])], 'drop': [fl.hexid(rims[0])]}],
               'experimental': True}
        out, log = g.apply(src, req)
        self.assertTrue(log)
        after = words_of(out)
        self.assertEqual(armour(after), armour(FULL))
        view2, = g.read(out)['vehicles']
        self.assertEqual(view2['protection'], ['glass', 'tyres', 'body'])
        self.assertTrue(view2['protectionStacked'])


if __name__ == '__main__':
    unittest.main()
