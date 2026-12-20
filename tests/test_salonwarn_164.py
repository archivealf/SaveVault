# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Salon-break warning when hand-picking Hair, Makeup or Tattoos (1.64.0, salonwarn, GitHub #108, board gta-main-41).

"Add everything" already skips the Hair, Makeup and Tattoos categories (WD_ADD_ALL_SKIP), because adding more of those
than the character's current style breaks the in-game salon: hair, make-up and nail colours then show a tick at the
salon and mirror but none applies. Hand-picking an item from one of those category lists staged the same break with no
warning. This pins the hard confirm wdSalonConfirm adds in front of the first staged pick from a salon category, per
character per session: it fires once, proceeds when the player confirms, is suppressed for that category and character
afterwards, asks again after a decline, and never fires for a non-salon category. The add/stage mechanics and
WD_ADD_ALL_SKIP are untouched; onWardrobe only consults wdSalonConfirm and clears the box on a decline.

The behaviour test drives the real wdSalonConfirm from ui/app.js in Node (confirm and T mocked), not by importing it."""
import json
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')

KEYS = [
    'Adding more hair, make-up or tattoos than your current style can break the in-game salon, so hair, make-up and nail colours stop applying: they show a tick at the salon and mirror but none goes on.',
    'If that happens, use the Remove hair, make-up and tattoos button under Tools and hair, then buy them again in the game.',
    'To change your hair, the Story hairstyle picker writes the look safely. Go on?',
]


class Source(unittest.TestCase):
    """The salon set, the per-session guard and the onWardrobe hook, read straight from app.js."""

    def test_salon_set_is_hair_makeup_tattoos(self):
        self.assertIn("const WD_SALON = new Set(['hair', 'cosmetics', 'tattoos']);", APP)

    def test_guard_tracks_category_and_character(self):
        """One confirm per category and character per session: the key is who + '|' + cat in a session Set."""
        self.assertIn('const wdSalonSeen = new Set();', APP)
        self.assertIn("const key = who + '|' + cat;", APP)
        self.assertIn('if (wdSalonSeen.has(key)) return true;', APP)
        self.assertIn('wdSalonSeen.add(key);', APP)

    def test_guard_only_fires_for_salon_categories(self):
        self.assertIn('if (!WD_SALON.has(cat)) return true;', APP)

    def test_confirm_uses_the_shared_native_confirm_pattern(self):
        """The hard warning is confirm(msg.join(...)) over T() keys, the same pattern other hard confirms use."""
        self.assertIn("if (!confirm(msg.join('\\n\\n'))) return false;", APP)

    def test_onwardrobe_consults_the_guard_and_clears_the_box_on_decline(self):
        """The hook stages nothing and reverts the checkbox when the player declines; no change to wdSet or the counts."""
        self.assertIn('if (el.checked && WD_SALON.has(e.cat) && !wdSalonConfirm(e.cat, S.wd.who)) { el.checked = false; return; }', APP)

    def test_add_all_skip_is_untouched(self):
        """This change does not touch the bulk-add skip list."""
        self.assertIn("const WD_ADD_ALL_SKIP = new Set(['weapons', 'gear', 'hair', 'cosmetics', 'tattoos', 'npc']);", APP)


class I18n(unittest.TestCase):
    """Every new string is a key in all 15 languages, with no em or en dash."""

    def test_keys_present_in_every_language(self):
        for k in KEYS:
            self.assertNotIn('—', k)
            self.assertNotIn('–', k)
        for code in LANGS:
            data = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for k in KEYS:
                self.assertIn(k, data, '%s is missing %r' % (code, k[:40]))


NODE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const src = js.slice(js.indexOf("const WD_SALON = new Set"), js.indexOf('// 1.52.0, "Worn by other characters"'));
let confirmReturn = true;
const confirmCalls = [];
const ctx = { T: s => s, confirm: m => { confirmCalls.push(m); return confirmReturn; }, Set, JSON, Object, String, console };
vm.runInNewContext(src + '\nthis.exported = {wdSalonConfirm};', ctx);
const C = ctx.exported, out = {steps: []};
const step = (cat, who, ret) => {
  confirmReturn = ret;
  const before = confirmCalls.length;
  const result = C.wdSalonConfirm(cat, who);
  out.steps.push({cat, who, ret, result, asked: confirmCalls.length > before});
};
step('hair', 'lucia', true);        // 0 first hair/lucia pick: asks, confirmed, proceeds
step('hair', 'lucia', true);        // 1 same again: suppressed, no ask
step('cosmetics', 'lucia', true);   // 2 different category, same character: asks
step('hair', 'jason', true);        // 3 same category, different character: asks
step('tops', 'lucia', true);        // 4 not a salon category: never asks, proceeds
step('tattoos', 'lucia', false);    // 5 declined: asks, does not proceed, not remembered
step('tattoos', 'lucia', true);     // 6 after a decline: asks again, then proceeds
step('tattoos', 'lucia', true);     // 7 now suppressed
out.confirmCount = confirmCalls.length;
out.message = confirmCalls[0];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Behaviour(unittest.TestCase):
    """wdSalonConfirm driven in Node: once per category and character, proceeds on confirm, suppressed after."""

    @classmethod
    def setUpClass(cls):
        proc = nodescript.run(['node', '-e', NODE_JS, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=120)
        if proc.returncode:
            raise AssertionError(proc.stderr)
        cls.o = json.loads(proc.stdout)

    def step(self, i):
        return self.o['steps'][i]

    def test_first_salon_pick_asks_and_proceeds(self):
        s = self.step(0)
        self.assertTrue(s['asked'])
        self.assertTrue(s['result'])

    def test_same_category_and_character_is_suppressed(self):
        s = self.step(1)
        self.assertFalse(s['asked'])
        self.assertTrue(s['result'])

    def test_different_category_asks_again(self):
        s = self.step(2)
        self.assertTrue(s['asked'])
        self.assertTrue(s['result'])

    def test_different_character_asks_again(self):
        s = self.step(3)
        self.assertTrue(s['asked'])
        self.assertTrue(s['result'])

    def test_non_salon_category_never_asks(self):
        s = self.step(4)
        self.assertFalse(s['asked'])
        self.assertTrue(s['result'])

    def test_decline_does_not_proceed_and_is_not_remembered(self):
        declined = self.step(5)
        self.assertTrue(declined['asked'])
        self.assertFalse(declined['result'])
        again = self.step(6)
        self.assertTrue(again['asked'])      # asked once more because the decline was not recorded
        self.assertTrue(again['result'])
        self.assertFalse(self.step(7)['asked'])   # confirmed now, so suppressed

    def test_total_confirm_count(self):
        """Six steps are salon picks that could ask; five actually ask (0, 2, 3, 5, 6); the suppressed and non-salon do not."""
        self.assertEqual(self.o['confirmCount'], 5)

    def test_message_wording(self):
        m = self.o['message']
        self.assertIn('break the in-game salon', m)
        self.assertIn('Remove hair, make-up and tattoos button', m)
        self.assertIn('Story hairstyle picker writes the look safely', m)
        self.assertIn('\n\n', m)   # the shared multi-paragraph confirm layout


if __name__ == '__main__':
    unittest.main()
