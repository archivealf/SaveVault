# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Experimental-off hints (1.64.0, exphint; Discord reports): several controls in the editors render disabled while the
master "Experimental options" switch is off, and some did so silently, so players thought the feature was broken. Two
were reported: the body sliders ("didn't appear in What's being Sent and did nothing") and the "Try NPC-only clothes"
tick ("grey even when ... I can't check it"). Most experimental-gated sections already carry a clear note (the body
sliders section, NPC swap, Character looks, Barber, Nails, Character glitches, Custom hash, the Outfit editor's
Experimental options, and the new Wardrobe's character picker all show WD_EXP_GO or an equivalent when the switch is
off). The gap was the NPC-only-clothes "Wear it now" block, in both the classic Outfit editor (ndCard) and the new
Wardrobe (npcWear): the "Wear it now with this look" button is disabled while Experimental options are off, next to the
"Try NPC-only clothes" tick, with no explanation.

The fix reuses the existing, already-translated WD_EXP_GO line ("Turn on Experimental options at the top of Wardrobe
and gear to use it.") rather than adding a new string, so the wording stays consistent and the i18n parity is unchanged.
This test pins the hint, that it is gated on the Experimental switch being off, and that it leaves the "Pick or make an
outfit first" prompt (shown when the switch is on but no outfit is chosen) in place. No gating logic changes."""
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')

HINT = 'Turn on Experimental options at the top of Wardrobe and gear to use it.'
PROMPT = 'Pick or make an outfit first, then wear it now.'


def between(text, a, b):
    i = text.index(a)
    return text[i:text.index(b, i)]


class ReusesTheSharedLine(unittest.TestCase):
    def test_wd_exp_go_is_the_shared_hint(self):
        """The hint is the one reusable WD_EXP_GO snippet, so the wording stays consistent across every control."""
        self.assertIn("const WD_EXP_GO = '%s';" % HINT, APP)


class ClassicOutfitEditorCard(unittest.TestCase):
    """ndCard: the "Try NPC-only clothes" tick and the "Wear it now with this look" button."""

    def setUp(self):
        self.card = between(APP, '  function ndCard(s, who, sel) {', '  function onNpcDress(a, b) {')

    def test_wear_now_is_gated_on_the_experimental_switch(self):
        self.assertIn("${kits.length && wdExp() ? '' : 'disabled aria-describedby=\"nd-wear-why\"'}", self.card)

    def test_hint_shows_when_experimental_is_off(self):
        """When wdExp() is off the reason span renders WD_EXP_GO, and it is the described-by target of the disabled button."""
        self.assertIn('${!wdExp() ?', self.card)
        self.assertIn('id="nd-wear-why">${esc(WD_EXP_GO)}', self.card)

    def test_the_outfit_prompt_is_left_alone(self):
        """The existing "Pick or make an outfit first" prompt (shown with the switch on but no outfit) stays."""
        self.assertIn(PROMPT, self.card)

    def test_the_tick_itself_is_not_newly_disabled(self):
        """No gating change: the tick keeps its own markup, the hint is purely explanatory."""
        self.assertIn('data-act="nd-force"', self.card)


class NewWardrobeWearNow(unittest.TestCase):
    """npcWear in the new Wardrobe: the same "Wear it now with this look" button, disabled while Experimental is off."""

    def setUp(self):
        self.block = between(INDEX, 'function npcWear(ctx, who, o, d) {', 'function wearNow(ctx, on) {')

    def test_button_is_gated_on_experimental(self):
        self.assertIn("data-wdx-wear-now${exp && !blocked ? '' : ' disabled'}", self.block)

    def test_hint_shows_when_experimental_is_off(self):
        self.assertIn("${exp ? '' : '<p class=\"wdx-fine\">%s</p>'}" % HINT, self.block)


class I18nParity(unittest.TestCase):
    """The reused line is already a translation key: it must still be present in all 15 languages."""

    def test_hint_present_in_every_language(self):
        import json
        for code in LANGS:
            data = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            self.assertIn(HINT, data, '%s is missing the experimental-off hint' % code)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class RenderedContrast(unittest.TestCase):
    """A rendered card: with Experimental on and no outfit chosen the prompt shows and the hint does not, proving the
    hint is gated on the switch being off (its disabled-because-experimental-off path is pinned statically above)."""

    @classmethod
    def setUpClass(cls):
        import test_npcdress_160 as ND
        if not getattr(ND.PageRun, 'o', None):
            ND.PageRun.setUpClass()
        cls.o = ND.PageRun.o

    def test_switch_on_shows_prompt_not_hint(self):
        current = self.o['cardCurrent']
        self.assertIn(PROMPT, current)
        self.assertNotIn(HINT, current)


if __name__ == '__main__':
    unittest.main()
