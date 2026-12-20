"""1.51.0: Officer XXX is consistent everywhere. 1.48.0 took Lucia's out (outfits.RETIRED) and kept Jason's: the bundled
outfits, the retired list and docs/API.md say the same (Discord asked why it is gone for Lucia)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import outfitdata as D
import outfits as O


class OfficerXXX(unittest.TestCase):
    def test_jason_keeps_it_lucia_does_not(self):
        officer = [o for o in D.OUTFITS if o.get('name') == 'Officer XXX']
        self.assertEqual([(o['id'], o['who']) for o in officer], [('j-9c0b9d3b', 'jason')])
        self.assertEqual(O.RETIRED, {'l-ca6379ea': ('lucia', 'Officer XXX')})
        self.assertNotIn('l-ca6379ea', O.BY_ID)

    def test_docs_say_the_same(self):
        api = (ROOT / 'docs' / 'API.md').read_text('utf-8')
        i = api.index('Lucia: Dirt Bike, Lingerie')
        lucia = api[i:api.index('The names', i)]
        self.assertNotIn('Waitress, Colossus, Officer XXX', lucia)
        self.assertIn('taken out in 1.48.0', lucia)
        self.assertIn("Jason's Officer XXX stays", lucia)


if __name__ == '__main__':
    unittest.main()
