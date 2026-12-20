# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #201 (hj-0909): adding the Charred Toros. The game's Charred Toros is the nameless San4San campaign preset
toros_cmp_san4san_drug_house_preset1 (0x842a9a8f); its gold body and scorched rear are a mission-only modkit the game
does not put on a car you own, and the base paint (0xff012433) is not a colour Save Garage writes. So the add can only
give the model's plain Toros. This test pins what the add DOES write (the game's real Charred Toros configuration: its
model, base spec, item, V_PRESET and part list, not a default black Toros), and that the card carries the note that
explains the game controls the look and points to the Lustrous Toros (the game's gold Toros, 0x5016bd80)."""

import struct
import unittest

import synth
import featurelib as fl
import garage as g
import standout
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save


TOROS = 0xba5334ac
CHARRED = 0x842a9a8f               # toros_cmp_san4san_drug_house_preset1 (Save Garage's "Charred Toros")
LUSTROUS = 0x5016bd80              # toros_unique_leaflinks_golden_preset1 (the game's named gold Toros)
TOROS_ITEM = 0x383e3797
TOROS_SPEC = 0x1acae664            # joaat("toros_base_spec")


class CharredToros(unittest.TestCase):
    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        compendium = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
        self.garage = g.read(self.base)
        self.spot = next(o['id'] for o in self.garage['spots'] if o['free'] and not o['experimental'])

    def test_charred_toros_writes_the_games_real_configuration(self):
        recipe = standout.RECIPES[(TOROS, CHARRED)]
        self.assertEqual(recipe['item'], TOROS_ITEM)
        self.assertEqual(recipe['spec'], TOROS_SPEC)
        self.assertEqual(recipe['saved_preset'], CHARRED)
        self.assertTrue(recipe['parts'])

        pick = {'model': fl.hexid(TOROS), 'standout': fl.hexid(CHARRED), 'spot': self.spot}
        out, log = g.apply(self.base, {'experimental': True, 'add': [pick]})
        save = fl.Save(out)
        car, = g._view(save.text(g.SEC_INV))['vehicles']
        # the row names the Toros's own item and carries the Charred Toros preset in V_PRESET (not 0, not a stray value)
        self.assertEqual(car['item'], TOROS_ITEM)
        self.assertEqual(car['cols'][g.V_PRESET] & g.M32, CHARRED)
        self.assertEqual(car['cols'][g.V_BITS], g.PARKED_BITS)
        # the record is the game's real Charred Toros configuration: its base spec, model and the recipe's parts in order
        record, = fl.payload(save.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
        self.assertEqual(record[g.K_REC_ID], car['cols'][g.V_KEY] & g.M32)
        raw = g._record_raw(record)
        self.assertEqual(struct.unpack_from('<II', raw, 16), (TOROS_SPEC, TOROS))
        self.assertEqual(g.record_words(raw), recipe['parts'])
        self.assertTrue(next(e for e in log if e.get('step') == 'vehicle')['experimental'])
        # idempotent
        self.assertEqual(g.apply(out, {'experimental': True, 'add': [pick]}), (out, []))

    def test_card_carries_the_note_and_the_gold_toros_is_offered(self):
        charred = next(r for r in self.garage['standouts']
                       if r['model'] == fl.hexid(TOROS) and r['preset'] == fl.hexid(CHARRED))
        # a plain standout (not a look/game/called/mission) so the UI renders its note on the card
        self.assertFalse(charred['look'] or charred['game'] or charred['called'] or charred['mission'])
        self.assertIsNotNone(charred['note'])
        self.assertIn('Lustrous Toros', charred['note'])
        self.assertNotIn('—', charred['note'])
        self.assertEqual(charred['note'], standout.note(TOROS, CHARRED))
        # the game's gold Toros is a real, separate entry the note points to
        gold = next((r for r in self.garage['standouts']
                     if r['model'] == fl.hexid(TOROS) and r['preset'] == fl.hexid(LUSTROUS)), None)
        self.assertIsNotNone(gold)
        self.assertEqual(gold['name'], 'Lustrous Toros')


if __name__ == '__main__':
    unittest.main()
