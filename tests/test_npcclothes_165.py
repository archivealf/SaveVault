"""NPC clothes wardrobe catalog (1.65.0, npcclothes): the de-duplicated garment hashes worn by the game's other
people, mined offline from charlooksworn (confirmed), charlooksdata presets and charlooksnpc (generated). This
checks engine/npcclothes.json loads, that every entry is well-formed (8-hex hash and state, a known body and slot,
a source, a resolved-or-null name), that no (hash, state) repeats, that the counts are self-consistent and sane,
that the accessor in engine/npcclothes.py lists and looks up, and that Vicki's worn pieces (her cropped tank top,
her jean shorts at state 3b8f741e, her flip-flops, her beauty nails and her nose piercing at 9dbbfb97) are present
and classified by the npcpiecedata slot. Display data only: nothing here reads or writes a save."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import re
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import npcclothes as NC
import npcpiecedata as PD

HEX8 = re.compile(r'^[0-9a-f]{8}$')
BASE = '44e21c90'
BODIES = {'female', 'male', 'both'}
SLOTS = set(NC.SLOTS)


class TestNpcClothesCatalog(unittest.TestCase):

    def test_loads_and_nonempty(self):
        self.assertTrue(NC.ENTRIES, 'catalog did not load any entries')
        self.assertEqual(NC.count(), len(NC.ENTRIES))
        self.assertEqual(NC.count(), len(NC.all_entries()))
        self.assertTrue(NC.version(), 'catalog has no version string')
        # a catalog of thousands of NPC garments, not a stub
        self.assertGreater(NC.count(), 1000)

    def test_entries_well_formed(self):
        for e in NC.ENTRIES:
            self.assertEqual(set(e.keys()), {'hash', 'state', 'slot', 'body', 'name', 'source'}, e)
            self.assertRegex(e['hash'], HEX8)
            self.assertRegex(e['state'], HEX8)
            self.assertIn(e['body'], BODIES, e)
            self.assertIn(e['slot'], SLOTS, e)
            self.assertTrue(isinstance(e['source'], str) and e['source'], e)
            self.assertTrue(e['name'] is None or isinstance(e['name'], str), e)
            # name resolves exactly when the slot resolved (both come from npcpiecedata)
            if e['slot'] == 'unknown':
                self.assertIsNone(e['name'], e)

    def test_no_duplicate_hash_state(self):
        seen = set()
        for e in NC.ENTRIES:
            key = (e['hash'], e['state'])
            self.assertNotIn(key, seen, 'duplicate %s' % (key,))
            seen.add(key)

    def test_counts_self_consistent(self):
        c = NC.counts()
        self.assertEqual(c['total'], NC.count())
        self.assertEqual(sum(c['by_body'].values()), c['total'])
        self.assertEqual(sum(c['by_slot'].values()), c['total'])
        self.assertTrue(set(c['by_slot']).issubset(SLOTS))
        self.assertTrue(set(c['by_body']).issubset(BODIES))
        # both genders are represented
        self.assertGreater(c['by_body']['female'], 0)
        self.assertGreater(c['by_body']['male'], 0)

    def test_accessors(self):
        self.assertTrue(NC.by_body('female'))
        self.assertTrue(NC.by_body('male'))
        self.assertTrue(NC.by_slot('tops'))
        self.assertTrue(NC.by_slot('bottoms'))
        for e in NC.by_body('female'):
            self.assertEqual(e['body'], 'female')
        for e in NC.by_slot('feet'):
            self.assertEqual(e['slot'], 'feet')
        # lookup: list for a hash, one entry for a (hash, state), None for a miss
        tops = NC.lookup('0505c0fb')
        self.assertTrue(tops and all(x['hash'] == '0505c0fb' for x in tops))
        one = NC.lookup('0505c0fb', BASE)
        self.assertIsNotNone(one)
        self.assertEqual((one['hash'], one['state']), ('0505c0fb', BASE))
        self.assertIsNone(NC.lookup('0505c0fb', 'deadbeef'))
        self.assertEqual(NC.lookup('ffffffff'), [])
        self.assertIn(BASE, NC.states_of('0505c0fb'))

    def _entry(self, h, state):
        e = NC.lookup(h, state)
        self.assertIsNotNone(e, 'missing %s @ %s' % (h, state))
        return e

    def test_vicki_pieces_present_and_classified(self):
        # Vicki's four confirmed worn clothes (charlooksworn), all at base state.
        top = self._entry('0505c0fb', BASE)
        nails = self._entry('614a8cef', BASE)
        feet = self._entry('2bef8f94', BASE)
        shorts_worn = self._entry('c679fde8', BASE)
        # The TOP is the cropped tank top, not the nails; the nails are an accessory.
        self.assertEqual(top['slot'], 'tops')
        self.assertEqual(top['name'], 'tanktopcropped_fr1_004')
        self.assertEqual(nails['slot'], 'acc')
        self.assertNotEqual(nails['slot'], 'tops')
        self.assertEqual(feet['slot'], 'feet')
        self.assertEqual(shorts_worn['slot'], 'bottoms')
        for e in (top, nails, feet, shorts_worn):
            self.assertEqual(e['body'], 'female')
        # Her jean shorts from the preset outfit, worn at StateName 3b8f741e (not base).
        shorts = self._entry('25a82663', '3b8f741e')
        self.assertEqual(shorts['slot'], 'bottoms')
        self.assertEqual(shorts['name'], 'shortsjeans_fr1_011')
        self.assertEqual(shorts['body'], 'female')
        # Her nose/face piercing, worn at StateName 9dbbfb97.
        pierce = self._entry('222a479c', '9dbbfb97')
        self.assertEqual(pierce['slot'], 'acc')

    def test_slot_and_name_agree_with_npcpiecedata(self):
        # The catalog's slot and name are exactly npcpiecedata's group and model (no invention), except the
        # hand-added hair165 rows (the male hairstyles and Raymond's chain), which are not in npcpiecedata by design:
        # their slot is hair/acc and their model name is always null (no 3D model, nothing invented).
        checked = 0
        for e in NC.ENTRIES:
            p = PD.PIECES.get(e['hash'])
            if p is None:
                if e['source'].startswith('hair165:'):
                    self.assertIn(e['slot'], ('hair', 'acc'), e)
                    self.assertIsNone(e['name'], e)
                else:
                    self.assertEqual(e['slot'], 'unknown')
                    self.assertIsNone(e['name'])
                continue
            model, group = p[0], p[1]
            self.assertEqual(e['slot'], group if group in SLOTS else 'other')
            self.assertEqual(e['name'], model or None)
            checked += 1
        self.assertGreater(checked, 1000)


if __name__ == '__main__':
    unittest.main()
