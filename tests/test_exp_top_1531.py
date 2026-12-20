"""Every section's Experimental switch at the top of the section (1.53.1), as the Garage (1.51.0) and Guns (1.53.0) had it:
one bar (.ga-exp-top), lit while on. Wardrobe and gear's Experimental options moved there from the end of the section
("Space in this save and options"), Completion's "Include experiments" from its Experiments part; the ids, data-act and
the keys they are kept under in this browser stay as they were, the texts that pointed to the old places point to the
top, Find a feature reaches each switch, and every new text is in all 14 languages. Static checks; no browser."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW = ['Space in this save',
       'Take it off. Or, at your own risk, turn on Experimental options at the top of Wardrobe and gear and allow it there.',
       'Recording optional tasks is an experiment: turn on Experimental at the top of the Completion tab first.',
       'Clearing gang operations is an experiment: turn on Experimental at the top of the Completion tab first.',
       'Experiments are on, so this picks them too. Turn off Experimental at the top of this tab to pick only what is tested.',
       'Safe means tested on a PS5. Experiments stay off unless you turn on Experimental at the top of this tab.',
       'Clear gang operations already found, with Experimental on, can clear it instead: its watch is marked as picked up and the watches stay in the wardrobe.',
       'Adds the experiments to Complete everything and the checklist (Bret’s decks, book swaps, magazine styles, cocaine flamingos), and turns on the ones under Experiments further down. Not fully tested on a PS5 yet: keep a copy of your save.']
# texts the page shows that were translated before (the Wardrobe ones from before 1.53.0, when the switch was at the top)
KEPT = ['Turn on Experimental options at the top of Wardrobe and gear to use it.',
        'Experimental options at the top of Wardrobe and gear can allow it anyway, at your own risk.',
        'More options, untested on a PS5, show when you turn on Experimental options at the top of Wardrobe and gear.',
        'Experimental options', 'Experimental', 'Only with Experimental on', 'Turn on Experimental at the top of this tab.',
        'Go to the Experimental switch']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


class Wardrobe(unittest.TestCase):
    def test_the_switch_is_at_the_top(self):
        panel = between('  function panelWardrobe(s) {', '  // "Fix the inventory"')
        self.assertIn('return head + wdExpPanel() + `<h3 class="wd3-step-h wd3-what-h">What do you want to do?</h3>`', panel)
        self.assertEqual(panel.count('wdExpPanel()'), 1)
        foot = panel[panel.index('<section class="wd3-foot"'):]
        self.assertIn('id="wd-sum"', foot)                                   # the counters stay at the end
        self.assertIn('>Space in this save</h3>', foot)
        self.assertNotIn('Space in this save and options', JS)

    def test_one_bar_with_its_ids_and_key(self):
        bar = between('  function wdExpPanel() {', '  // ---- salon safety')
        for x in ('class="ga-exp-top wd-exp-top', "${on ? ' is-on' : ''}", 'class="toggle exp-switch"', 'data-wd-exp',
                  'aria-describedby="wd-exp-help"', 'id="wd-exp-help"', '<strong>Experimental options</strong>', 'class="wd-exp-list"'):
            self.assertIn(x, bar)
        self.assertIn("const WD_EXP = 'sg-wardrobe-experimental';", JS)
        self.assertIn("if (el.dataset.wdExp !== undefined) {", JS)
        self.assertIn('.wd-exp-top .wd-exp-list { flex: 1 1 100%; }', CSS)

    def test_texts_point_to_the_top(self):
        self.assertNotIn('end of Wardrobe and gear', JS)
        for t in KEPT[:3]:
            self.assertIn(t, JS)


class Completion(unittest.TestCase):
    def test_the_switch_is_at_the_top(self):
        panel = between('  function panelCompletion(s) {', '  // ---- cheats: GTA VI')
        self.assertLess(panel.index('</p></div>'), panel.index('${compExpBar(s.file)}'))     # right under the title
        self.assertLess(panel.index('${compExpBar(s.file)}'), panel.index('${compSummary(s)}'))
        bar = between('  function compExpBar(file) {', '  function cp3Exp(s) {')
        for x in ('class="ga-exp-top comp-exp-top', "${on ? ' is-on' : ''}", 'class="toggle exp-switch"', 'id="comp-exp"',
                  'data-act="pick-exp"', 'aria-describedby="comp-exp-help"', 'id="comp-exp-help"', '<strong>Experimental</strong>'):
            self.assertIn(x, bar)
        self.assertEqual(JS.count('role="switch" id="comp-exp" data-act="pick-exp"'), 1)   # one switch
        self.assertEqual(JS.count('data-act="pick-exp" '), 1)
        self.assertIn("const COMP_EXP_KEY = 'sg-completion-experimental';", JS)
        self.assertIn("if (a === 'comp-exp-goto') {", JS)

    def test_the_experiments_point_to_it(self):
        exp = between('  function cp3Exp(s) {', '  function panelCompletion(s) {')
        for key in ('compTasks', 'compGangs', 'compFixes', 'compWatches'):      # the folds' keep-keys
            self.assertIn(f"'{key}'", exp)
        self.assertIn("'Only with Experimental on'", exp)
        self.assertIn('${compExpBtn()}', exp)
        for old in ('“Include experiments”', 'Turn on Include experiments', 'with Include experiments on', 'Turn them off under Experiments',
                    'turn them on under Experiments', 'under Experiments on the Completion tab'):
            self.assertNotIn(old, JS)


class Find(unittest.TestCase):
    def test_find_reaches_each_switch(self):
        find = between('const FIND = [', '  // the problems players')
        for tab, title in (('wardrobe', 'Experimental options'), ('garage', 'Experimental'), ('ammo', 'Experimental'), ('completion', 'Experimental')):
            self.assertIn(f"{{tab: '{tab}', find: '{title}'}}", find, tab)


class Languages(unittest.TestCase):
    def test_every_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            self.assertIn(text, JS)
        for text in NEW + KEPT:
            self.assertNotIn('—', text)
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), f'{code}: {text[:50]}')
                self.assertNotIn('—', d[text])


if __name__ == '__main__':
    unittest.main()
