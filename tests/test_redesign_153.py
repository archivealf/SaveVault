"""1.53.0: a task-first Edit step. The Edit home lists tasks (and More tools) that together reach every section, a save
header names the save, a section has a sticky bar with every section as a chip, Find a feature lists every section,
sub-tab and Help answer, Fix a problem opens tools by the problem, experimental switches look one way, and every new
text is in all 14 languages. Static checks on ui/app.js, ui/index.html, ui/styles.css and ui/i18n; no browser."""
import json
from pathlib import Path
import re
import subprocess
import shutil
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
HTML = (ROOT / 'ui' / 'index.html').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW = ['What do you want to change?', 'More tools', 'At a glance', 'All tasks', 'Change save', 'Clothes and outfits',
       'Guns and ammo', 'Cars and garages', '100% and trophies', 'Lucia and Jason', 'Fix a problem', 'Find a feature',
       'Find a feature: money, underglow, VIctory, firewall…', 'Which save should I edit?', 'What does Experimental mean?',
       'What to do next', 'Start GTA VI on the PS5.', 'Pause menu, then Game, then Load Game.',
       'Check your changes before you play on.', 'Allow more than {0}', 'Save Garage Pairing isn’t in the list?',
       'A VIctory, Xbox or Whiplash save, a decrypted file, or an earlier download.',
       'A player’s pairing worked after that.', 'My edits don’t show in the game', 'Nothing found.', '{0} results']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


def ids(block):
    return re.findall(r"\['([a-z]+)', '", block)


class TaskFirstEdit(unittest.TestCase):
    def test_every_section_is_one_click_from_the_home(self):
        sections = set(ids(between('const SECTIONS = [', '  // 1.53.0: the Edit step opens')))
        tasks = re.findall(r"\['[a-z]+', '[^']+', '[^']+', '[a-z-]+', '([a-z]+)'", between('const TASKS = [', 'const MORE_TOOLS'))
        more = set(re.findall(r"'([a-z]+)'", between('const MORE_TOOLS = [', '];')))
        # 1.59.0 (npcswap): NPC swap's task card is the hub's Play as card (paCard), drawn above the task grid
        cards = set(re.findall(r'data-act="tab" data-tab="([a-z]+)"', between('  function paCard(s) {', '\n  }\n')))
        self.assertIn('${paCard(s)}', between('  function taskHub(s) {', '\n  }\n'))
        self.assertEqual(sections - {'overview'}, set(tasks) | more | cards)
        self.assertIn('fix', sections)

    def test_save_header_and_section_bar(self):
        view = between('  function viewEdit() {', '  function taskHub(s) {')
        self.assertIn('save-head', view)
        self.assertIn('This is the Autosave.', view)
        self.assertIn('data-keep="changeSave"', view)
        nav = between('  function sectionNav(sel) {', '  // reading part of the save')
        rail = between('  function renderStudioNav(view) {', '  function renderMain() {')
        self.assertIn('role="tablist"', rail)
        self.assertIn('id="tab-${id}"', rail)
        self.assertIn('aria-controls="panel"', rail)
        self.assertIn('id="studio-modules"', HTML)
        self.assertIn('data-tab="overview">${ic(\'chevron-right\')}All tasks', nav)
        self.assertIn('<h1 class="en-t"', nav)
        self.assertRegex(CSS, r'\.edit-nav \{\s*position: sticky;')

    def test_find_a_feature_reaches_everything(self):
        self.assertIn('id="find-pill"', HTML)
        self.assertIn('data-act="find-open"', HTML)
        find = between('const FIND = [', '  // the problems players')
        for sec in ids(between('const SECTIONS = [', '  // 1.53.0: the Edit step opens')):
            if sec != 'overview':
                self.assertIn(f"tab: '{sec}'", find, sec)
        for sub in ('clothing', 'weapons', 'outfits', 'editor', 'tools'):
            self.assertIn(f"wd: '{sub}'", find)
        for sub in ('mine', 'studio', 'add', 'police', 'special', 'props'):
            self.assertIn(f"ga: '{sub}'", find)
        self.assertIn("open: 'localPick'", find)          # VIctory, Xbox and Whiplash saves (1.53.0: players couldn't find it)
        index = between('  function findIndex() {', '  const FIND_START')
        self.assertIn('of HELP', index)                    # every Help answer
        self.assertIn('of FIXES', index)

    def test_open_a_save_is_a_button_on_connect_and_download(self):
        self.assertIn('${localButton()}', between('function viewDownload()', 'function overallOf(s)'))
        self.assertIn('${localButton()}', between('function viewPSConnect()', 'const CAPS = ['))

    def test_experimental_switches_look_one_way(self):
        self.assertGreaterEqual(JS.count('exp-switch'), 7)
        self.assertNotIn('(experimental)</label>', JS)
        self.assertIn('.exp-switch input:checked + .track', CSS)

    def test_what_to_do_next(self):
        guide = between('function loadGuide(st)', '  // turning IPv6 on')
        self.assertIn('What to do next', guide)
        self.assertIn('<ol class="how next">', guide)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            self.assertNotIn('—', text)
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), f'{code}: {text}')
                self.assertNotIn('—', d[text])
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])), f'{code}: {text}')

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_find_results_under_node(self):
        # the search itself: a player's word finds the place (relationship, underglow, VIctory, firewall)
        src = between('  const W_EDIT = ', '  let findDlg = null')
        script = "const T = s => s; const HELP = [['connect', 'Connecting and pairing', 'console', 0, [['not-listed', 'The PS5 doesn’t list Save Garage Pairing', '']]]];\n" + src + """
const top = q => findResults(q).slice(0, 3).map(e => e.t);
console.log(JSON.stringify({rel: top('relationship'), glow: top('underglow'), vic: top('victory'), fw: top('firewall'), none: findResults('zzqx').length, start: findResults('').length}));"""
        out = json.loads(nodescript.run(['node', '-e', script], capture_output=True, text=True, check=True).stdout)
        self.assertIn('Relationship', out['rel'])
        self.assertIn('Car Editor Studio', out['glow'])   # 1.57.0: the Mod shop is the Car Editor Studio
        self.assertIn('Open a save on this computer', out['vic'])
        self.assertIn('Allow Save Garage through Windows Firewall', out['fw'])
        self.assertEqual(out['none'], 0)
        self.assertGreaterEqual(out['start'], 6)


if __name__ == '__main__':
    unittest.main()
