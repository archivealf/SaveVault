"""Hairstyles and the last two character chains in the NPC clothes catalogue (1.65.0, hair165). A batch of locs,
twists, braids and cornrow styles worn by male characters, plus Kodak Black's chain (958612ae) and Raymond's chain
(a5431c7e), named so they read by name (not a bare hex) in the NPC clothes catalogue and the Outfit editor.

None of these hashes is in the 3D asset manifest (savegarage.dev/assets3d/manifest.json, checked by drawable_hash and
item_id), so none has a 3D model and none is claimed to render; they are display data only. The readable names live in
engine/garmentnames.py and are reached through garmentnames.label, the same lookup the UI uses. The hairstyles and
Raymond's chain are added to engine/npcclothes.json by the hand list in tools/gen_npcclothes.py (source hair165:<hash>,
slot hair / acc, model name null because they are not in npcpiecedata and have no model). Kodak's chain is already in
the catalogue from the Kodak character look (charlooksnpc:tal_kb); only its name is new. Nothing here reads or writes a
save, and no 3D or render-cache data is added."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import garmentnames as GN
import npcclothes as NC

BASE = '44e21c90'

# Every hairstyle hash this change adds to the catalogue, by category, with its readable name. The five "Full short
# twists" are five distinct kit hashes the game names no differently, so they share the one label on purpose.
HAIR = {
    'locs': {
        '2349f3ac': 'Big freeform locs',
        '8f9848fa': 'Medium hanging locs past the chin',
        '1359dc9b': 'Long locs tied back',
        'd4acf877': 'Short hanging locs',
        '5e5ba844': 'Locs ponytail faded sides',
        '0fdc1235': 'Shaved head with one locs ponytail',
    },
    'twists': {
        '46f9a75f': 'Full short twists',
        '4e975100': 'Full short twists',
        '0e24e4bf': 'Full short twists',
        '82d92be1': 'Full short twists',
        '540491da': 'Full short twists',
        '05e5ce95': 'Short twists shaved sides',
        '814e4530': 'Twists on top shaved sides',
        '52b350d7': 'Curly twists shaved sides',
    },
    'braids': {
        '5b420f3e': 'Long braids down the back',
        '12107937': 'Shoulder length braids',
        '72b5a434': 'Cornrows into hanging braids with a front strand',
        'ecdd83ec': 'Slicked braids neck length',
        'cf9daedc': 'Short box braids',
        '332bb5d4': 'Short box braids',
        '7348fd6e': 'Short box braids',
        '6d0cd71a': 'Cornrows straight back',
        '1bafc1ee': 'Cornrows to the neck',
        'ecdc7f12': 'Cornrows with a front strand faded back',
        'c968174a': 'Cornrows with a front strand faded back',
        '2bf43e3f': 'Cornrows faded back',
        '9890ac85': 'Braided top shaved sides',
    },
}
# The styles with no 3D model on the asset host (not in the manifest): named and listed, render not confirmed.
NO_3D = {
    'ee257325': 'Straight locs 2',
    'a258122c': 'Straight locs',
    'ba178a12': 'Twisted locs',
    '2e3c75eb': 'Twisted locs 3',
    '1081af08': 'Curly locs 2',
    '8dd3af92': 'Braided locs',
    '9d5af8a6': 'Box braids 2',
    '0c6e6288': 'Box braids 3',
    'c2ac4dc2': 'Straight cornrows',
}
CHAINS = {
    '958612ae': "Kodak Black's Chain",   # already in the catalogue from the Kodak look; name is new
    'a5431c7e': "Raymond's Chain",       # already named (1.64.0); catalogue entry is new
}

ALL_HAIR = {}
for _cat in HAIR.values():
    ALL_HAIR.update(_cat)
ALL_HAIR.update(NO_3D)                   # 36 hairstyle hashes, all added to the catalogue by this change


class Names(unittest.TestCase):
    def test_a_sample_per_category_resolves_to_its_name(self):
        """At least one style per category, and at least two of the no-3D ones, read with their readable name
        through the UI's name lookup, never a bare hex, with no em or en dash."""
        sample = {
            '2349f3ac': 'Big freeform locs',                 # locs
            '46f9a75f': 'Full short twists',                 # twists
            '5b420f3e': 'Long braids down the back',         # braids
            '6d0cd71a': 'Cornrows straight back',            # cornrows
            'ee257325': 'Straight locs 2',                   # no 3D (1)
            'c2ac4dc2': 'Straight cornrows',                 # no 3D (2)
        }
        for h, name in sample.items():
            with self.subTest(h):
                self.assertEqual(GN.label(h), name)
                self.assertNotRegex(GN.label(h), r'^(0x)?[0-9a-fA-F]{8}$')
                self.assertNotIn(chr(0x2014), name)
                self.assertNotIn(chr(0x2013), name)

    def test_both_chains_resolve_to_their_name(self):
        for h, name in CHAINS.items():
            with self.subTest(h):
                self.assertEqual(GN.label(h), name)
                self.assertNotIn(chr(0x2014), name)
                self.assertNotIn(chr(0x2013), name)

    def test_every_added_hash_has_a_name(self):
        """No bare hex: each of the 36 hairstyles and the two chains reads with a name."""
        for h in list(ALL_HAIR) + list(CHAINS):
            with self.subTest(h):
                lbl = GN.label(h)
                self.assertTrue(lbl, 'no name for %s' % h)
                self.assertNotRegex(lbl, r'^(0x)?[0-9a-fA-F]{8}$')


class Catalog(unittest.TestCase):
    def test_hairstyles_present_as_hair_on_the_male_body(self):
        """Every hairstyle is one catalogue entry at base state, slot hair, body male, model name null (not in
        npcpiecedata, no 3D model), sourced from the hair165 hand list; one entry only (not duplicated by state)."""
        for h in ALL_HAIR:
            with self.subTest(h):
                e = NC.lookup(h, BASE)
                self.assertIsNotNone(e, 'missing %s' % h)
                self.assertEqual(e['hash'], h)
                self.assertEqual(e['state'], BASE)
                self.assertEqual(e['slot'], 'hair')
                self.assertEqual(e['body'], 'male')
                self.assertIsNone(e['name'])
                self.assertEqual(e['source'], 'hair165:%s' % h)
                self.assertEqual([x['state'] for x in NC.lookup(h)], [BASE])

    def test_hair_is_a_catalogue_slot(self):
        self.assertIn('hair', NC.SLOTS)
        self.assertEqual(len(NC.by_slot('hair')), len(ALL_HAIR))

    def test_raymond_chain_added_as_neck_jewellery(self):
        """Raymond's chain is a new catalogue entry, slot acc; its mo1 model fits neither player body, so the body is
        left unresolved ('both') and the model name is null (not in npcpiecedata)."""
        e = NC.lookup('a5431c7e', BASE)
        self.assertIsNotNone(e)
        self.assertEqual(e['slot'], 'acc')
        self.assertEqual(e['body'], 'both')
        self.assertIsNone(e['name'])
        self.assertEqual(e['source'], 'hair165:a5431c7e')

    def test_kodak_chain_already_in_catalogue_from_its_look(self):
        """Kodak's chain is not re-added by the hand list: it is already in the catalogue from the Kodak look, slot
        acc, body male, with its npcpiecedata model name."""
        e = NC.lookup('958612ae', BASE)
        self.assertIsNotNone(e)
        self.assertEqual(e['slot'], 'acc')
        self.assertEqual(e['body'], 'male')
        self.assertEqual(e['name'], 'necklacependant_mr1_069')
        self.assertEqual(e['source'], 'charlooksnpc:tal_kb')


if __name__ == '__main__':
    unittest.main()
