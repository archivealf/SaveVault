"""1.53.0 (rd3): the inside of Money, Guns and ammo, and Consumables. Each opens with one line and one big action, the
money limits are said in plain words, every balance, ammo type and consumable is a card of one size with what the save
holds now, a problem sits next to its thing with what is wrong and how to fix it (a TODO hook for the shared pb- problem
card), and every new text is in all 14 languages. Static checks on ui/app.js, ui/styles.css and ui/i18n; no browser."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW = ['Change how much money is in your bank and the other places money is kept.', 'In the save now:',
       'Safe maximum: {0}. Shops can spend all of it.', 'Changed. Press Save edits to keep it.', 'Need more than {0}?',
       'Why money might not show in the game', 'What is wrong:', 'How to fix it:', 'Fixed when you save:',
       'Fill all ammo', '{0} ammo types aren’t full.', 'Pistols and revolvers', 'Add guns', 'How adding guns works',
       'Guns that can’t be added yet', 'Fill all consumables', 'How filling consumables works', '{0} items can be filled.']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


class InsideTheSections(unittest.TestCase):
    def test_money_keeps_every_control(self):
        money = between('  function panelMoney(s) {', '  // ticking the bank')
        for hook in ('data-stacks=', 'data-act="fill"', 'data-act="unstick"', 'data-act="unstack"', 'data-act="repair"',
                     'data-act="repair-undo"', 'data-act="mg3-add"', 'exp-switch', "kind: 'money'", 'bankFace('):
            self.assertIn(hook, money, hook)
        for name in ('Bank account', 'Family Savings', 'Bed stash', 'BuckMe pending'):   # Find a feature lands on these
            self.assertIn(f"'{name}'", money)
        self.assertIn('Why money might not show in the game', money)

    def test_problems_say_what_and_how_and_wait_for_the_shared_card(self):
        self.assertIn('function mg3Problem(', JS)
        self.assertGreaterEqual(JS.count('TODO(pb-)'), 5)
        for key in ('money-stuck', 'money-over', 'money-limit', 'guns-left', 'guns-parts', 'guns-standout-gun', 'cons-room'):
            self.assertIn(f"mg3Problem('{key}'", JS, key)

    def test_one_big_action_each(self):
        self.assertIn('data-act="mg3-ammo-all"', JS)
        self.assertIn("a === 'fillall' || a === 'mg3-ammo-all'", JS)
        self.assertIn('data-act="cons-all" ${left ? \'\' : \'disabled\'}>${ic(\'health\')}<span>Fill all consumables', JS)
        self.assertIn('data-act="fillall" data-scope="ammo-${inv}"', JS)            # each character's Refill all stays

    def test_guns_grouped_by_type(self):
        guns = between('  function gunsSection(s, d) {', '  // ---- standout weapons')
        self.assertGreaterEqual(guns.count('mg3Grouped('), 3)
        self.assertIn("['Add guns', [W_EDIT, 'Guns and ammo']", JS)

    def test_css_in_one_block(self):
        i = CSS.index('1.53.0 rd3: the inside of Money')
        self.assertNotIn('.mg3-', CSS[:i])
        self.assertIn('.mg3-card:has(.cell.changed) .mg3-wait { display: flex; }', CSS)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), f'{code}: {text}')
                self.assertNotIn('—', d[text])
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])), f'{code}: {text}')


if __name__ == '__main__':
    unittest.main()
