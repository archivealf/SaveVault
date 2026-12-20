"""1.61.x (GitHub #414, imdontknow): three names from the game's text that players' saves hold but the research saves
didn't, so the generated engine/textlabels.py lacked them: Kyle, Kirk and RunThaGauntlet. They come in through the
generator's EXTRA list (dev_scratch/gen_textlabels.py), with their text from the game's text dump like every other
entry, and reach the Save data tab through hashnames."""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import hashnames  # noqa: E402
import textlabels  # noqa: E402

NEW = {0xf60638ec: 'Kyle', 0x47abddf2: 'Kirk', 0xe8f34cab: 'RunThaGauntlet'}
SRC = (ROOT / 'engine' / 'textlabels.py').read_text('utf-8')
LABELS = pathlib.Path('/home/helm/projects/gta-6-save/research_scratch/names/round2/items_keys/work/labels.json')
GEN = pathlib.Path('/home/helm/projects/gta-6-save/dev_scratch/gen_textlabels.py')


class TextLabels(unittest.TestCase):
    def test_the_three_names(self):
        for h, t in NEW.items():
            self.assertEqual(textlabels.TEXT.get(h), t, hex(h))
            self.assertNotIn(h, textlabels.SUFFIX_TEXT)
            self.assertIn('    0x%08x: %r,\n' % (h, t), SRC)      # the generator's own line format
            self.assertEqual(hashnames.lookup(h), {'kind': 'Game text', 'text': t})

    def test_file_stays_as_generated(self):
        keys = list(textlabels.TEXT)
        self.assertEqual(keys, sorted(keys))
        body = SRC.split('TEXT = {\n', 1)[1].split('}\n', 1)[0]
        for line in body.splitlines():
            self.assertRegex(line, r'^    0x[0-9a-f]{8}: .+,$')

    def test_credited(self):
        row = next(x for x in (ROOT / 'CREDITS.md').read_text('utf-8').splitlines() if x.startswith('| **[imdontknow]'))
        self.assertIn('(https://github.com/imdontknow)', row)
        self.assertIn('[#414](https://github.com/NotHGM/save-garage/pull/414)', row)

    @unittest.skipUnless(LABELS.exists(), 'the game text dump is not on this machine')
    def test_text_is_the_games_ui_text(self):
        labels = json.loads(LABELS.read_text('utf-8'))
        for h, t in NEW.items():
            self.assertIn(['ui', t], [[cat, text] for _, cat, text in labels.get('%08x' % h, [])], hex(h))

    @unittest.skipUnless(GEN.exists(), 'the generator is not on this machine')
    def test_generator_keeps_them(self):
        extra = GEN.read_text('utf-8').split('EXTRA = {', 1)[1].split('}', 1)[0]
        self.assertEqual({int(x, 16) for x in re.findall(r'0x([0-9a-f]{8}):', extra)}, set(NEW))


if __name__ == '__main__':
    unittest.main()
