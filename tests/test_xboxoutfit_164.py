# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.64.0 (xboxwarn-164): the new Wardrobe's Write sheet warns, only on the Xbox path, that the Xbox game may drop an
outfit that holds an experimental / non-wardrobe piece when it loads, while a PS5 keeps the same pieces (GitHub #500,
#492, #498, #491; reported repeatedly as a Save Garage bug, though the pieces are written correctly and it is the Xbox
build that rejects them on load). The warning is advisory: it never blocks the write and never changes what is written.

It is gated on host.platform() === 'xbox' (the save was opened as an Xbox save, state.platform.source, or the Xbox cloud
console was chosen on Windows) AND the outfit holding an 'experimental' piece. So a plain wardrobe outfit, and every PS5
save, never see it. index.js's xboxDropWarning is imported in Node and run across that matrix; the Write sheet's wiring,
the app.js host method, and the string's 15 languages are checked from the source."""
import json
import re
import shutil
import unittest
from pathlib import Path

import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
INDEX = (WD / 'index.js').read_text('utf-8')
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
EM = '—'
WARN = ('On Xbox, the game may drop this outfit when it loads, because it has a piece that is not a normal wardrobe item. '
        'The same outfit keeps these pieces on PS5. If the outfit does not show in the game, that is the Xbox game and not your save.')


@unittest.skipUnless(NODE, 'Node.js is not installed')
class TheGate(unittest.TestCase):
    """index.js xboxDropWarning: shows only for Xbox AND an experimental piece; never for a plain outfit or a PS5 save."""
    @classmethod
    def setUpClass(cls):
        script = '''
const I = await import(%s);
const w = (p, c) => I.xboxDropWarning(p, c);
console.log(JSON.stringify({
  text: I.XBOX_DROP_WARN,
  xbox_exp: w('xbox', {experimental: 2, safe: 1}),
  xbox_plain: w('xbox', {safe: 4}),
  xbox_none: w('xbox', {}),
  xbox_refused_only: w('xbox', {refused: 1, safe: 2}),
  ps5_exp: w('ps5', {experimental: 1}),
  playstation_exp: w('playstation', {experimental: 1}),
  empty_platform_exp: w('', {experimental: 1}),
}));''' % json.dumps((WD / 'index.js').as_uri())
        r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_the_string_is_the_warning(self):
        self.assertEqual(self.out['text'], WARN)

    def test_shows_on_xbox_with_an_experimental_piece(self):
        html = self.out['xbox_exp']
        self.assertIn(WARN, html)
        self.assertIn('wdx-warn', html)        # shown as a warning, like the other Write sheet warnings
        self.assertNotIn('data-wdx-write-go', html)  # it is a note, it does not block the write button

    def test_hidden_for_a_plain_wardrobe_outfit_on_xbox(self):
        self.assertEqual(self.out['xbox_plain'], '')
        self.assertEqual(self.out['xbox_none'], '')
        self.assertEqual(self.out['xbox_refused_only'], '')   # refused is not an experimental/non-wardrobe piece

    def test_hidden_on_ps5_even_with_an_experimental_piece(self):
        self.assertEqual(self.out['ps5_exp'], '')
        self.assertEqual(self.out['playstation_exp'], '')
        self.assertEqual(self.out['empty_platform_exp'], '')


class WriteSheetWiring(unittest.TestCase):
    """The Write sheet calls the gate with the host's platform and the outfit's status counts, next to the existing
    experimental note, and the write button's enablement is untouched (advisory only)."""
    def test_the_write_sheet_calls_the_gate(self):
        self.assertIn('${xboxDropWarning(host.platform?.(), counts)}', INDEX)
        self.assertIn('export function xboxDropWarning(platform, counts)', INDEX)
        self.assertIn("if (platform !== 'xbox' || !(counts && counts.experimental)) return '';", INDEX)
        # the write button's gate is still slots + no refused pieces, not the Xbox warning
        self.assertIn('const ok = slots.length && !counts.refused;', INDEX)

    def test_the_host_knows_the_platform(self):
        """app.js nw3Host exposes platform(), 'xbox' from either the Xbox cloud choice or an opened Xbox save."""
        self.assertRegex(APP, r"platform:\s*\(\)\s*=>")
        self.assertIn("window.SGPlatformChoice?.getPlatform?.() === 'xbox'", APP)
        self.assertIn("S.state?.platform?.source", APP)


class EveryLanguage(unittest.TestCase):
    """The warning is translated into all 15 languages, with no em dash and the same (zero) placeholders."""
    def test_fifteen_languages(self):
        self.assertEqual(len(LANGS), 15)
        self.assertNotIn(EM, WARN)
        for code, d in LANGS.items():
            with self.subTest(code=code):
                self.assertTrue(d.get(WARN), 'missing translation')
                self.assertNotIn(EM, d[WARN])
                self.assertEqual(sorted(re.findall(r'\{\d+\}', WARN)), sorted(re.findall(r'\{\d+\}', d[WARN])))

    def test_warning_mentions_both_consoles(self):
        for code, d in LANGS.items():
            with self.subTest(code=code):
                self.assertIn('Xbox', d[WARN])
                self.assertIn('PS5', d[WARN])


if __name__ == '__main__':
    unittest.main()
