# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The owner's rule for 1.59.0 (11 Dec 2026): "just straight up remove all mention of mymods text". Builds on
test_nomymods_158 for what came after it (the high-quality studio, its Workshop look, NPC swap):
- no "My Mods" in any page file, in its code or its comments (the comments say "expcodes' fork"), in the engine, the
  tools, the README, docs/ or CREDITS.md; the names left are identifiers no one reads (the /api/mymods/* routes, the
  ui/mm-studio-mymods.css file, the 'mymods' value of the studio look kept in the browser, the fork's my-mods branch);
- no translation carries it, in English or in a translated or transliterated form, and all 14 files have the same keys;
- the Credits view's entry still names expcodes and links his fork, and CREDITS.md and the ported files' headers keep
  his credit and the GPL-3.0."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
FORK = 'github.com/expcodes/save-garage'
CREDIT = "['save-garage (fork)', 'https://github.com/expcodes/save-garage', 'expcodes',"
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
# the name as text: "My Mods", "My-Mods" (1.57.0's German), "MY MODS"; not the mymods identifiers or the my-mods branch
NAME = re.compile(r'(?i:\bmy mods\b)|My-Mods')
NAME_I18N = re.compile(r'(?i)my[ -]?mods|meine mods|mis mods|mes mods|miei mod|mijn mods|moje mody|meus mods|'
                       r'modlar[ıi]m|мои моды|我的模组|我的模組|我的mod|マイ.?モッズ|마이 ?모드|내 모드|مودات[يى]')


def files():
    ui = ROOT / 'ui'
    yield from sorted(ui.glob('*.js'))
    yield from sorted(ui.glob('*.css'))
    yield from sorted(ui.glob('*.html'))
    for d in ('wardrobe', 'studio'):
        yield from sorted(p for p in (ui / d).rglob('*') if p.suffix in ('.js', '.json', '.css', '.html'))
    yield from sorted((ROOT / 'engine').glob('*.py'))
    yield from sorted((ROOT / 'tools').glob('*.py'))
    yield from sorted((ROOT / 'docs').rglob('*.md'))
    for f in ('README.md', 'CREDITS.md', 'NOTICE'):
        if (ROOT / f).exists():
            yield ROOT / f


class NoMyModsName(unittest.TestCase):
    def test_no_name_in_any_file(self):
        """Page code and comments, engine, tools, README, docs and CREDITS.md: not one "My Mods"."""
        seen = 0
        for p in files():
            seen += 1
            for n, line in enumerate(p.read_text('utf-8').split('\n'), 1):
                self.assertNotRegex(line, NAME, '%s:%d' % (p.relative_to(ROOT), n))
        self.assertGreater(seen, 20)

    def test_translations(self):
        keys = {}
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text('utf-8'))
            keys[code] = set(d)
            for k, v in d.items():
                self.assertNotRegex(k, NAME_I18N, code)
                self.assertNotRegex(v, NAME_I18N, (code, k[:60]))
            # 1.59.0's two: the Merge Cars lead and its step, which had "My Mods:" and no translation
            for k in ('Merge Cars: put parts from any GTA VI vehicle on your car, in 3D.', 'Pick parts in the Workbench'):
                self.assertIn(k, d, code)
                self.assertNotEqual(d[k], k, code)
        for code in LANGS:
            extra = keys[code] - keys['de'] if code == 'zh-CN' else keys[code] ^ keys['de']
            self.assertLessEqual(len(extra), 3 if code == 'zh-CN' else 0, code)   # zh-CN's own Windows network keys

    def test_visible_labels(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("const ST_LOOKS = [['sg', 'Save Garage'], ['mymods', 'Workshop']];", app)   # the value stays, the name is Workshop
        self.assertIn('label: `Car Editor Studio: ${v ? name(v.model) : k}`', app)
        self.assertIn('<span>(Character glitches)</span>', app)
        self.assertIn("merge: ['Merge Cars: put parts from any GTA VI vehicle on your car, in 3D.',", app)
        self.assertNotIn('pm-badge', app[app.index('  const MC_BADGE'):app.index('\n', app.index('  const MC_BADGE'))])

    def test_identifiers_kept(self):
        """Saved settings, routes and file names are not renamed: they would break saved looks and the demo."""
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("'/api/mymods/hq'", app)
        self.assertIn('/api/mymods/char', app)
        self.assertIn('<link rel="stylesheet" href="mm-studio-mymods.css" disabled>', (ROOT / 'ui' / 'index.html').read_text('utf-8'))
        self.assertTrue((ROOT / 'ui' / 'mm-studio-mymods.css').exists())

    def test_credit_kept(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        made = app[app.index('  const MADE = ['):app.index('  const PEOPLE = [')]
        self.assertEqual(made.count(CREDIT), 1)
        credits = (ROOT / 'CREDITS.md').read_text('utf-8')
        self.assertIn("**[save-garage (expcodes' fork)](https://github.com/expcodes/save-garage)**", credits)
        self.assertIn('[expcodes](https://github.com/expcodes)', credits)
        for f in ('engine/mmchar.py', 'ui/mm-studio.css', 'ui/mm-studio-mymods.css', 'tools/gen_studiohandling.py'):
            head = (ROOT / f).read_text('utf-8')[:800]
            self.assertIn('expcodes', head, f)
            self.assertIn('GPL-3.0', head, f)
            self.assertIn(FORK, head, f)


if __name__ == '__main__':
    unittest.main()
