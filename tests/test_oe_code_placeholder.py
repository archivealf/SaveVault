"""The Outfit editor's "add by code" box shows a placeholder that is no real garment (Discord, vixkhh, 1.51.0: the box
showed 0x0DB60FAF, Lucia's Pajama T-Shirt, and a screenshot of the refused outfit read as if that piece had been added).
The page's own wardrobe-check banner (wardrobecheck.py) is wired to its endpoint and its Hide button."""
import pathlib
import re
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import gamenames
import itemcatalog

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


class Placeholder(unittest.TestCase):
    def test_no_real_code(self):
        # the Add any item input (forceunlock-165 / outfit-freedom) uses a plain-words placeholder, no sample code.
        # If any 0x sample code is ever shown in that placeholder, it must not be a real catalogue item.
        inp = re.search(r'<input[^>]*data-oe="hash"[^>]*>', JS)
        self.assertIsNotNone(inp)
        m = re.search(r'placeholder="0x([0-9A-Fa-f]{8})"', inp.group(0))
        if m:
            code = m.group(1).lower()
            self.assertNotIn(code, {e['id'] for e in itemcatalog.ITEMS})
            self.assertIsNone(gamenames.text(int(code, 16)))


class WardrobeCheckBanner(unittest.TestCase):
    def test_wired(self):
        self.assertIn("api('/api/wardrobe-check')", JS)
        self.assertIn("a === 'wdc-hide'", JS)
        self.assertIn('${WDC_HOST}', JS)

    def test_translated(self):
        strings = ['Your earlier clothing edit isn’t in these saves', 'Your earlier clothing edit is in another save',
                   'Edited:', 'in the download of', 'Has the clothes now:', 'Hide this',
                   'If you put the original back on purpose, you can ignore this.']
        for s in strings:
            self.assertIn(s, JS)
        for f in (ROOT / 'ui' / 'i18n').glob('*.json'):
            d = json.loads(f.read_text('utf-8'))
            for s in strings:
                self.assertTrue(d.get(s), (f.name, s))


if __name__ == '__main__':
    unittest.main()
