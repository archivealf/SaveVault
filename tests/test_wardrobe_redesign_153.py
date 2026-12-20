"""1.53.0 redesign of Wardrobe and gear (rd3-wardrobe): each part starts with one sentence and its main action, the five
parts are big tiles, the Outfit editor is four numbered steps with New / Taken off / Put back, a refusal says what is
wrong and how to fix it next to the thing (wd3Problem, the hook for the shared pb- problem card), Saved outfits shows
one list at a time and Find a feature opens the right one. This guards the wiring; the headless checks (screenshots,
tools/wardrobe_steady.py, accesslint) are in the release's scratch scripts."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text(encoding='utf-8')


def between(a, b):
    i = APP.index(a)
    return APP[i:APP.index(b, i)]


class WardrobeRedesign(unittest.TestCase):
    def test_every_part_starts_with_one_sentence(self):
        for fn, end in [('  function wdBulkBar(s, who) {', '  function wdClothingStage('),
                        ('  function wdWeaponsStage(s, gunsHere) {', '  const wdLegend = '),
                        ('  function wdToolsStage(s, who) {', '  function panelWardrobe(s) {')]:
            self.assertIn('wd3Intro(', between(fn, end), fn)
        self.assertIn('data-act="wd-clothing"', between('  function wdBulkBar(s, who) {', '  function wdClothingStage('))
        self.assertIn('<p class="wd3-lead">', between('  function oeMain(s, who) {', '  async function oeAddHash('))
        self.assertIn('<p class="wd3-lead">', between('  function ofMain(s, who) {', '  // ---- Story outfits (1.53.0'))

    def test_the_parts_keep_their_ids_and_actions(self):
        tabs = between('  function wdSubTabs(s, gunsHere, sub) {', '  // ---- 1.53.0 redesign of Wardrobe and gear')
        for x in ('role="tablist"', 'id="wd-tab-${id}"', 'data-act="wd-sub"', 'aria-controls="wd-stage"', 'class="ga-tabs wd-tabs wd3-tabs"'):
            self.assertIn(x, tabs)
        panel = between('  function panelWardrobe(s) {', '  // "Fix the inventory"')
        for x in ('id="wd-stage"', 'id="wd-sum"', 'wdExpPanel()', "sub === 'editor' ? '' : wd3Who(s, who)"):
            self.assertIn(x, panel)

    def test_the_editor_is_four_steps(self):
        for n in ('1', '2', '3', '4'):
            self.assertIn(f'<span class="wd3-num" aria-hidden="true">{n}</span>', APP)
        self.assertIn('isNew: edited && !origIds.has(id)', APP)
        self.assertIn('data-act="w3d-wear" data-id="${esc(id)}"', between('  function w3eWearing(', '  // the clothes picker'))   # Put back

    def test_refusals_say_what_and_how_next_to_the_thing(self):
        self.assertIn('TODO(rd3 merge: pb- problem card)', APP)
        self.assertIn('${bad(r) ? w3eProblem(r.st, who, r) : \'\'}', APP)
        self.assertIn('oeSaveProblem(block[0]', APP)
        prob = between('  function w3eProblem(st, who, r) {', '  // Choose who: two big cards')
        self.assertIn('data-act="oe-remove"', prob)
        self.assertIn("else if (a === 'w3e-adv-open') {", APP)

    def test_saved_outfits_one_list_at_a_time_and_find_opens_it(self):
        self.assertIn("if (a === 'wd-ofview') {", APP)
        self.assertIn('if (go.ofv) S.wd.ofView = go.ofv;', APP)
        find = between('const FIND = [', '  // the problems players')
        for v in ('story', 'ready', 'slots'):
            self.assertIn(f"ofv: '{v}'", find)

    def test_story_outfits_use_the_one_experimental_style(self):
        row = between('  function ofStoryRow(c, o, room, opts = {}) {', '  // the groups\' list')
        self.assertIn('expMark()', row)
        self.assertNotIn('of-tag-exp', row)

    def test_a_category_tile_never_grows(self):
        # the worn piece's picture takes the icon's height (1.8rem - 2 x .225rem = 1.35rem), so the list under the
        # categories doesn't move when something is put on (the wardrobe jump check)
        self.assertRegex(CSS, r'\.wd3-catpic \{[^}]*height: 1\.8rem;[^}]*margin-block: -\.225rem;')

    def test_css_in_one_block(self):
        start, end = CSS.index('/* ==== 1.53.0 redesign: Wardrobe and gear (rd3-wardrobe)'), CSS.index('/* ==== end of the 1.53.0 Wardrobe and gear redesign')
        self.assertNotIn('.wd3-', CSS[:start])
        for sel in re.findall(r'^\.([a-z0-9-]+)', CSS[start:end], re.M):
            self.assertTrue(sel.startswith('wd3-') or sel in ('ga-tabs', 'ga-tab', 'w3e', 'w3e-h', 'w3e-wear', 'w3e-save', 'w3e-save-txt', 'w3e-catb',
                                                              'of-head', 'of-list', 'of-card-media', 'of-card-acts', 'of-srow', 'of-slot'), sel)

    def test_new_texts_in_every_language(self):
        news = ['What is wrong:', 'How to fix it:', 'Pick who', 'Pick an outfit slot', 'Change the clothes', 'Put back', 'Taken off',
                'Compared with your save: {0} new, {1} taken off.', 'What do you want to do?', 'How it works', 'Which outfits']
        for f in (ROOT / 'ui' / 'i18n').glob('*.json'):
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in news:
                self.assertTrue(d.get(k), (f.name, k))
                self.assertNotIn('—', d[k], (f.name, k))


if __name__ == '__main__':
    unittest.main()
