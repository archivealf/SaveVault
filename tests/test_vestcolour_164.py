# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Body armour vest colour kept through a bulk add (vestcolour-164; lilchungus999 on Discord). The game keeps exactly
one vest at slotid_wardrobe_armor_torso and treats its colour as permanent (engine/player.py, issue #95). Unlock all
clothing and Add everything used to write the other vest colours as extra rows at that one slot (their catalogue items
carry the 'itemdb' tag, which the UI bulk buttons did not leave out), so the game collapsed the slot to the black vest
on the next load and a bought green vest reverted to black. items.wear now leaves a vest out (ONE VEST ROW, 'vest_slot')
when the character already has one at the wardrobe armour slot, so the colour the save has is kept.

Real decrypted saves (skipped when they are not on this computer; nothing from a save is kept in the repository). The
green-vest case is synthesised from a black-vest save by a same-length swap of the garment id in the Inventory text, so
it needs no extra save on disk."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import guns
import itemcatalog
import items
import money as M
import savedit

ROOT = '/home/helm/projects/gta-6-save/'
SAVE = ROOT + 'research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000'
HAVE = os.path.isfile(SAVE)

BLACK = 'aa9decef'          # Lucia's black Body Armor vest (garment_s01_armortorsomilitary_fr1_000_001)
GREEN = '6ef3077f'          # Lucia's Earthy Green one (..._000_002)
WORN_SLOT = items.VEST_WORN_SLOT       # slotid_wardrobe_armor_torso: the one vest row the game keeps

ROOT_I18N = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'i18n'


def _load():
    with open(SAVE, 'rb') as f:
        return f.read()


def _wardrobe_vest_rows(b, who='lucia'):
    """The character's vest rows at the wardrobe armour slot, as (item hex, worn) pairs."""
    _, invs = guns._inventories(savedit.section(b, M.SEC_INV))
    nth = items.NTH[who]
    _, _, rows = items._vest_plan(invs[nth], who)
    return [('%08x' % r['item'], r['equipped']) for r in rows if r['slot'] == WORN_SLOT]


def _lucia_vest_items():
    return [e['id'] for e in itemcatalog.ITEMS if e['l'] == 4 and 'L' in e['c'] and e.get('s') == '%08x' % WORN_SLOT]


@unittest.skipUnless(HAVE, 'decrypted SARC0000 not on this computer')
class VestColourKept(unittest.TestCase):
    def test_vest_items_are_owner_only_at_the_one_slot(self):
        vs = _lucia_vest_items()
        self.assertIn(BLACK, vs)
        self.assertIn(GREEN, vs)
        for v in vs:
            self.assertIn(int(v, 16), items.OWNER_ONLY)        # the add treats them as ONE VEST ROW items

    def test_add_everything_keeps_a_black_vest(self):
        b = _load()
        before = _wardrobe_vest_rows(b)
        self.assertEqual(len(before), 1)                       # the game keeps exactly one vest row at that slot
        self.assertEqual(before[0], (BLACK, True))             # worn black vest
        choice = {'add': [{'owner': 'lucia', 'item': i} for i in _lucia_vest_items()]}
        _, res = items.classify(b, choice)
        self.assertEqual(sum(1 for r in res if r == 'has'), 1)         # the one it already has
        self.assertEqual(sum(1 for r in res if r == 'vest_slot'), len(res) - 1)   # the other colours left out
        self.assertFalse(any(r == 'add' for r in res))
        b2, log = items.apply(b, choice)
        self.assertEqual(_wardrobe_vest_rows(b2), before)       # no second vest row, colour unchanged
        self.assertTrue(savedit.section(b2, M.SEC_INV))         # round-trips

    def test_add_everything_does_not_force_a_green_vest_back_to_black(self):
        b = _load()
        green = b.replace(str(int(BLACK, 16)).encode(), str(int(GREEN, 16)).encode())   # a bought green vest (same-length id swap)
        self.assertEqual(_wardrobe_vest_rows(green), [(GREEN, True)])
        choice = {'add': [{'owner': 'lucia', 'item': i} for i in _lucia_vest_items()]}   # the add that includes black
        b2, log = items.apply(green, choice)
        self.assertEqual(_wardrobe_vest_rows(b2), [(GREEN, True)])   # still green, not reverted to black
        self.assertFalse(any(r == BLACK for r, _ in _wardrobe_vest_rows(b2)))

    def test_apply_logs_the_left_out_vest_and_it_is_translated(self):
        b = _load()
        choice = {'add': [{'owner': 'lucia', 'item': i} for i in _lucia_vest_items()]}
        b2, log = items.apply(b, choice)
        entries = [c for c in log if c.get('step') == 'vest_slot']
        self.assertTrue(entries, 'a vest_slot left-out entry is logged')
        self.assertEqual(entries[0]['character'], 'lucia')
        key = items.VEST_LEFT['lucia'] % '{0}'          # the engine %s label as its i18n key
        self.assertIn('{0}', key)
        for p in sorted(ROOT_I18N.glob('*.json')):
            d = json.loads(p.read_text('utf-8'))
            self.assertIn(key, d, '%s lacks the body-armour-left-out string' % p.stem)


if __name__ == '__main__':
    unittest.main()
