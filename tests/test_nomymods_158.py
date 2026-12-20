"""The owner's rule (11 Dec 2026): no "My Mods" name and no link to expcodes' fork in the product. The features ported
from his fork carry neutral names (Car Editor Studio, Merge Cars, Character glitches, Player model swap); the in-app
Credits view's Built on list is the one place that names the fork and links to it. Code comments, the GPL headers of
the ported files, CREDITS.md and NOTICE keep their attribution (legal notices, not product text)."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
FORK = 'github.com/expcodes/save-garage'
CREDIT = "['save-garage (fork)', 'https://github.com/expcodes/save-garage', 'expcodes',"


def code_part(line):
    """A JS line without its // comment (a URL's :// is not one)."""
    m = re.search(r'(^|\s)//', line)
    return line[:m.start()] if m else line


class NoMyMods(unittest.TestCase):
    def test_page_code(self):
        for name in ('app.js', 'viewer3d.js', 'garage3d.js'):
            for n, line in enumerate((ROOT / 'ui' / name).read_text('utf-8').split('\n'), 1):
                code = code_part(line)
                self.assertNotRegex(code, r'(?i)my mods', '%s:%d' % (name, n))
                if CREDIT not in code:
                    self.assertNotIn('expcodes', code, '%s:%d' % (name, n))

    def test_credits_entry_is_the_one_place(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        made = app[app.index('  const MADE = ['):app.index('  const PEOPLE = [')]
        self.assertEqual(made.count(CREDIT), 1)
        self.assertEqual(sum(FORK in code_part(x) for x in app.split('\n')), 1)

    def test_translations(self):
        for p in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            for k, v in json.loads(p.read_text('utf-8')).items():
                for s in (k, v):
                    self.assertNotIn('My Mods', s, p.name)
                    self.assertNotIn('expcodes', s, p.name)

    def test_engine_labels(self):
        src = (ROOT / 'engine' / 'mmchar.py').read_text('utf-8')
        self.assertIn("'label': 'Character glitch (%s)' % P.NAME[who],", src)
        self.assertIn("'label': 'Player model swap',", src)

    def test_readme(self):
        readme = (ROOT / 'README.md').read_text('utf-8')
        self.assertNotIn('My Mods', readme)
        self.assertNotIn(FORK, readme)

    def test_legal_notices_kept(self):
        self.assertIn(FORK, (ROOT / 'CREDITS.md').read_text('utf-8'))
        for f in ('engine/mmchar.py', 'ui/mm-studio.css'):
            head = (ROOT / f).read_text('utf-8')[:600]
            self.assertIn('expcodes', head, f)
            self.assertIn('GPL-3.0', head, f)


if __name__ == '__main__':
    unittest.main()
