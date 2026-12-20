"""1.51.0 small fixes from the Discord digest: the Hair category says a hairstyle added there only goes into the
inventory (pick it at a barber or salon to wear it; Lucia's story styles have their own picker), and the Edition cars
section says the game hands an edition car only to a copy with that edition (a Standard Edition save got the garage
and no car). Static checks on ui/app.js and the 14 translations."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
TEXTS = ['A hairstyle added here only goes into Jason’s inventory: he doesn’t wear it yet. Pick it at a barber in the game to wear it.',
         'A hairstyle added here only goes into Lucia’s inventory: she doesn’t wear it yet. Pick it at a salon in the game to wear it, or use Story hairstyles (Lucia) for a story style.',
         'The game hands an edition car only to a copy of GTA VI that has that edition. On another edition its garage can open with no car in it.']


class Notes(unittest.TestCase):
    def test_hair_note_in_the_hair_category_only(self):
        warn = JS[JS.index('function wdSalonWarn(cat, who)'):JS.index('// the character\'s hair picks other than')]
        self.assertIn("cat !== 'hair' ? ''", warn)
        for text in TEXTS[:2]:
            self.assertIn(text, warn)

    def test_edition_note(self):
        eds = JS[JS.index('function gaEditions(s, plan)'):]
        self.assertIn(TEXTS[2], eds[:eds.index('\n  }\n')])

    def test_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for text in TEXTS:
                self.assertTrue(d.get(text), (f.name, text))
                self.assertNotIn('—', d[text])


if __name__ == '__main__':
    unittest.main()
