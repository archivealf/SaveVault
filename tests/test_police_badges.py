"""1.51.0: the Jason police badges and duty belt asked for on Discord. The hashes given (ca4d6caf, fdc89d8e, 6b884fd5,
4f4f8767) are model names, not item ids; the belt's model is the item 03b49e0f, which Save Garage already has (named,
PS5-tested, in Jason's bundled Police outfit). The badges have no item id (docs/outfit-notes.md). The game-file part
runs only where the owner's copy of the game data is."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import featurelib as fl
import garmentnames
import garments
import outfitdata

DERIVED = Path('/home/helm/sandbox/gamefiles/derived')
BADGES = {'ca4d6caf': 'badgehighwaypatrolsheriff_mr1_000_shirt_ws00_full',
          'fdc89d8e': 'badgepoliceofficer_mr1_003_shirt_ws00_full',
          '6b884fd5': 'badgepoliceofficer_mr1_001_shirt_ws02_full'}
BELT_MODEL = ('4f4f8767', 'beltattachmentpolice_mr1_000_regular_ws00_full')
BELT = '03b49e0f'


class PoliceBadges(unittest.TestCase):
    def test_the_hashes_are_model_names(self):
        for h, name in list(BADGES.items()) + [BELT_MODEL]:
            self.assertEqual('%08x' % fl.joaat(name), h)
        self.assertEqual('%08x' % fl.joaat('garment_beltattachmentpolice_mr1_000_002_001'), BELT)

    def test_the_belt_is_already_jasons(self):
        self.assertEqual(garmentnames.LABELS[BELT][0], 'Police duty belt')
        self.assertEqual(garments.EVIDENCE[BELT]['grade'], 'ps5')
        police = [o for o in outfitdata.OUTFITS if o['id'] == 'j-fd375f91']
        self.assertEqual(len(police), 1)
        self.assertEqual(police[0]['who'], 'jason')
        self.assertIn(BELT, [k for k, _ in police[0]['kits']])

    def test_no_model_hash_is_offered_as_an_item(self):
        for h in list(BADGES) + [BELT_MODEL[0]]:
            self.assertNotIn(h, garmentnames.LABELS)

    @unittest.skipUnless((DERIVED / 'clothing_story_outfit_parts.tsv').is_file(), 'game data not on this machine')
    def test_game_data(self):
        parts = [l.split('\t') for l in (DERIVED / 'clothing_story_outfit_parts.tsv').read_text('utf-8').splitlines()[1:]]
        belt = [p for p in parts if p[3] == BELT_MODEL[1]]
        self.assertEqual({(p[0], p[4]) for p in belt}, {('Jason', BELT)})
        self.assertFalse([p for p in parts if p[3].startswith('badge')])     # no story outfit wears a badge
        ids = set((DERIVED / 'shop_swatch_item_ids.txt').read_text('ascii').split()) | {p[4] for p in parts}
        models = ['badgepoliceofficer_mr1_%03d' % n for n in (1, 2, 3)] + ['badgehighwaypatrolsheriff_mr1_%03d' % n for n in (0, 1)] \
            + ['badgepolicegeneric_mr1_%03d' % n for n in (0, 2, 3, 4, 5)]
        for m in models:
            for a in range(16):
                self.assertNotIn('%08x' % fl.joaat('garment_s01_%s_%03d' % (m, a)), ids)
                for b in range(16):
                    self.assertNotIn('%08x' % fl.joaat('garment_%s_%03d_%03d' % (m, a, b)), ids)


if __name__ == '__main__':
    unittest.main()
