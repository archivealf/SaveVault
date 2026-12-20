"""1.53.0 redesign of the Completion and Trophies tabs (rd3-completion): one figure and one main action, the checklist as
five category cards, the experiments in one marked part, every refusal saying what is wrong and how to fix it (ready
for the shared problem card), and every new text in all 14 languages. Static checks on ui/app.js, ui/styles.css and
ui/i18n; no browser."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW = ['Complete everything safe', 'Complete everything, experiments included', 'Story and side tasks', 'Robberies and fencing',
       'Experiments', 'More you can do', 'What’s wrong:', 'How to fix it:', 'Why it can’t be set here:', 'How to get it:',
       'Complete {0} lines', 'See each line ({0})', 'Search these lines', 'Left to do', 'Showing {0} of {1} lines.',
       'Lines picked: {0}.', 'Trophies marked: {0}.', 'More about trophies and risk', 'Set all {0} awards',
       'Some of these scans are the wrecks Wyman’s Classic Car Collection waits for, and the save doesn’t say which ones. Marking them all now can leave that mission stuck.',
       'Collect all five of Wyman’s cars in the game ({0} of {1} so far), then download the save again.',
       'Pick it up in the game. If the game won’t count it because you already own that watch, Lucia and Jason both need to own every watch of its brand the game hands out (Wardrobe and gear). Then this can clear it.',
       'There is no fix from the save yet. A later version of Save Garage may add one.',
       'Find them in the game: they count there as usual.']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


class Completion(unittest.TestCase):
    def test_main_action_and_cards(self):
        panel = between('  function panelCompletion(s) {', '  // ---- cheats: GTA VI')
        for part in ('${compSummary(s)}', '${checklistSections(s)}', '${cp3Exp(s)}', 'missedEvents(s)', 'cheatParts(s)', 'stuntGroups(s)', 'compParts(s)', 'leftToPlay(s)'):
            self.assertIn(part, panel)
        for key in ('compMissed', 'compCheats', 'compMore', 'compLeft'):     # the keep-keys the folds always had
            self.assertIn(f"'{key}'", panel)
        exp = between('  function cp3Exp(s) {', '  function panelCompletion(s) {')
        for key in ('compTasks', 'compGangs', 'compFixes', 'compWatches'):
            self.assertIn(f"'{key}'", exp)
        self.assertIn('${expMark()}', exp)                                    # the one Experimental mark
        # 1.53.1: the one switch is the Experimental bar at the top of the tab (compExpBar), as in the Garage and Guns
        self.assertNotIn('data-act="pick-exp"', exp)
        self.assertIn('data-act="pick-exp"', between('  function compExpBar(file) {', '  function cp3Exp(s) {'))
        self.assertLess(panel.index('${compExpBar(s.file)}'), panel.index('${compSummary(s)}'))
        summary = between('  function compSummary(s) {', '  function heldProblem(')
        self.assertIn('data-act="pick-all"', summary)
        self.assertIn('data-act="pick-none"', summary)
        # every checklist key the page picks lies in one category card
        cats = set(re.findall(r"'([a-z0-9_]+)'", between('const CP3_CATS = [', 'const CP3_SEC')))
        for key in re.findall(r"^\s+([a-z0-9_]+): \[", between('const LINE_PICK = {', '  // why the other lines'), re.M):
            self.assertIn(key, cats, key)
        for act in ('cp3-cat', 'cp3-filter'):
            self.assertIn(f"a === '{act}'", JS)
        self.assertIn("el.hasAttribute('data-cp3-q')", JS)

    def test_refusals_say_what_and_how(self):
        self.assertIn('TODO(pb-)', JS)                                       # the hook for the shared problem card
        self.assertIn('data-problem', between('const cp3Problem = ', 'const CP3_EARLY'))
        for fn, end in (('function heldProblem(', 'function lineRow('), ('function gangHeld(', 'function gangClear('),
                        ('function hideoutWatches(', 'function gangHeld('), ('function missedEvents(', 'const SF_HELP')):
            self.assertIn('cp3Problem(', between(fn, end), fn)
        self.assertEqual(set(re.findall(r"^\s+([a-z]+):", between('const TROPHY_FIX = {', '};'), re.M)),   # how to get each kind
                         set(re.findall(r"'([a-z]+)'", between('const TROPHY_REASON_ORDER = [', '];'))))
        # the hashes only under Show details
        self.assertIn('<details class="cp3-details"><summary>Show details</summary><p class="help">${esc(ME_NAME[ev.key])}', JS)
        self.assertIn('<details class="cp3-details"><summary>Show details</summary><p class="note">${esc(SF_WHAT[f.key])}', JS)

    def test_trophies(self):
        panel = between('  function panelTrophies(s) {', '  // ---- after the edit view renders')
        for part in ('data-act="trophy-set-all"', 'data-act="awards-add"', 'data-act="awards-undo"', '<h2 id="cp3-tr-aw">Profile awards</h2>', '${expMark()}',
                     'Trophy sites can flag save edits', 'data-keep="trNot"'):
            self.assertIn(part, panel)

    def test_css_block_last(self):
        start = CSS.index('/* ==== 1.53.0 redesign: Completion and Trophies (rd3-completion, prefix cp3-)')
        block = CSS[start:CSS.index('/* ==== end of the Completion and Trophies redesign (cp3-) ==== */')]
        # the other rd3 blocks follow it once the sections are merged (rd3-all); it stays one marked block
        self.assertEqual(CSS.count('/* ==== end of the Completion and Trophies redesign (cp3-) ==== */'), 1)
        for sel in re.findall(r'(?m)^\s*([.#][\w-]+)', block):
            if sel.startswith('.'):
                self.assertTrue(sel.startswith(('.cp3-', '.comp-summary', '.btn', '.more-opts')), sel)
        self.assertNotIn('.cp3-', CSS[:start])

    def test_translated(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for t in NEW:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('—', d[t], (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', t)), sorted(re.findall(r'\{\d+\}', d[t])), (code, t))


if __name__ == '__main__':
    unittest.main()
