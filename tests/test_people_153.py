"""1.53.0 (rd3-people): Lucia and Jason (World), Stats, All stats, Save data and the At a glance cards, calmer. Two
columns (a switch on a phone), a plain line per field with the rest under Show details, the range a field takes, problems
said beside what they are about (marked for the shared problem card), Advanced said once on the expert sections, searches,
and every new text in all 14 languages. Static checks on ui/app.js, ui/styles.css and ui/i18n; no browser."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
MARK = '1.53.0 (rd3-people)'

NEW = ['Their skills, body, armour and criminal profile, how close they are, and the world: the time of day and the map.',
       'Health and armour', 'Time of day and the map', 'Edits waiting', 'Lucia or Jason', 'Weight level',
       'Use a whole number from {0} to {1}.', 'Use a number from {0} to {1}.', 'Type a number from {0} to {1}.',
       'How close Jason and Lucia are. A higher score is closer.', 'How close Jason and Lucia are.', 'A higher score is closer.',
       'How the game rates your crimes, from Professional (best) to Irredeemable (worst).',
       'This save holds a weight past the {0} levels the game writes.',
       'Raising a trophy counter can make the game award its trophy the next time the counter goes up.',
       'Trophy sites such as PSNProfiles may flag that. If that matters to you, leave these counters as they are.',
       'No stat changes between your saves, so none is shown.', 'Show every stat', 'Search sections by name or number',
       'Confirmed working on a PS5: it stays unlocked until the game re-locks it (replaying the final mission locks it back in).',
       'Now {0} to {1}. Each is raised to the value you pick and never lowered.']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


class PeopleSections(unittest.TestCase):
    def test_lucia_and_jason_side_by_side(self):
        world = between('  function panelWorld(s) {', '  // ---- shared by the people')
        self.assertIn('<h2>Lucia and Jason</h2>', world)
        chars = between('  function characterGroups(s) {', '  // strength, cardio and focus')
        self.assertIn('class="pp3-switch" role="group"', chars)
        self.assertIn('data-act="pp3-who"', chars)
        self.assertIn('class="pp3-duo"', chars)
        group = between('  function characterGroup(P, c, dc, L, dl, G, dg) {', '  function relationshipGroup(P, d) {')
        self.assertIn('id="who-${c.key}"', group)                       # the glance card's Edit scrolls here
        self.assertIn('data-what="everything"', group)
        self.assertIn("if (a === 'pp3-who') {", JS)
        self.assertRegex(CSS, r'@media \(max-width: 59\.99rem\) \{\s*\.pp3-duo\[data-show="lucia"\]')

    def test_every_world_action_and_id_is_kept(self):
        for what in ('health', 'armour', 'fog', 'fogLeave', 'levels', 'levelsFix', 'weight', 'capacities', 'everything', 'meter',
                     'skills', 'vest', 'wearVest', 'removeVest', 'profileForce', 'relationshipForce'):
            self.assertIn(f'data-what="{what}"', JS, what)
        for el in ('id="w-hour"', 'id="w-min"', 'id="w-hp"', 'id="w-fog-leave"', '<select data-world-profile', 'data-act="lvl-step"'):
            self.assertIn(el, JS, el)

    def test_one_line_then_show_details(self):
        field = between('  const worldField = ', '  // a number cell of the World tab')
        self.assertIn('pp3-line', field)
        self.assertIn('pp3More(', field)
        self.assertIn("worldField('Criminal profile', P.risk?.profile?.[c.key] || 'experimental', help,", JS)

    def test_problems_beside_the_thing_with_a_hook_for_the_shared_card(self):
        self.assertIn('TODO(pb-)', JS)
        self.assertIn('data-pb-hook', JS)
        weight = between('  function weightField(L, key, dl) {', '  // the length of the four bars')
        # 1.53.0 body fix (body-153): weight is 1 to 4 again and a stuck body gets Repair body after an edit
        self.assertIn('data-what="weight"', weight)
        self.assertIn('function bodyField(L, key, dl)', JS)
        stats = between('  function panelStats(s, d) {', '  // Max all: every stat below')
        self.assertIn("pp3Problem('Raising a trophy counter", stats)
        self.assertIn('pp3Check(el)', JS)                                # a number a field won't take: why, under it
        self.assertNotIn('toast(`This value can be', JS)                 # Save data said it in a toast, away from the field

    def test_advanced_sections(self):
        for fn, nxt in (('  function panelStats(s, d) {', '  // Max all:'), ('  function panelAll(s) {', '  function allRows(s) {'),
                        ('  function panelData(s) {', '  async function sdOpen(')):
            self.assertIn('pp3Adv(', between(fn, nxt), fn)
        self.assertIn('<div id="allrows">', JS)
        for a in ('data-find="q"', 'data-find="varies"', 'data-find="named"', 'data-find="game"', 'data-act="more"', 'data-act="sd-open"',
                  'data-act="sd-home"', 'data-act="sd-more"', 'data-act="stats-max"', 'data-pp3-q', 'data-act="pp3-varies-off"'):
            self.assertIn(a, JS, a)

    def test_find_a_feature_follows(self):
        find = between('const FIND = [', '  // the problems players')
        self.assertIn("{tab: 'world', find: 'Reveal the map'}", find)    # the Map heading became "Time of day and the map"
        self.assertIn("{tab: 'world', find: 'Health and armour'}", find)
        self.assertIn("{tab: 'stats', find: 'Trophy counters'}", find)

    def test_new_css_is_one_marked_block_of_pp3_classes(self):
        self.assertEqual(CSS.count(MARK), 1)
        head, block = CSS.split(MARK, 1)
        block = block.split('/* ==== 1.53.0 redesign: Wardrobe and gear', 1)[0]     # the other rd3 blocks follow it after the merge (rd3-all)
        block = block.split('/* ================================================================', 1)[0]   # up to the next marked block (sv3-)
        block = block.split('/* ==== gg3:', 1)[0]                   # the garment families' own block (1.53.0) follows it
        block = block.split('/* ==== mp3:', 1)[0]           # the Teleport places' block comes after it (test_map_153.py)
        block = re.split(r'/\* ==== (?:bd3|wd3|gg3)\b', block)[0]      # other 1.53.0 blocks marked after this one
        known = set(re.findall(r'\.([a-zA-Z][\w-]*)', head)) | {'lvl'}   # .cell.lvl: the level cells' own class (app.js)
        for cls in set(re.findall(r'\.([a-zA-Z][\w-]*)', re.sub(r'/\*.*?\*/', '', block, flags=re.S))):
            self.assertTrue(cls.startswith('pp3') or cls in known, cls)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            self.assertIn(text.split('{')[0][:20], JS + ' '.join(LANGS['de']), text)
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), f'{code}: {text}')
                self.assertNotIn('—', d[text])
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])), f'{code}: {text}')

    def test_no_em_dash_in_the_new_texts(self):
        for fn, nxt in (('  function panelWorld(s) {', '  // the map\'s fog of war'), ('  function characterGroups(s) {', '  function onProfilePick(el) {'),
                        ('  function panelStats(s, d) {', '  // ---- all stats browser'), ('  function panelAll(s) {', '  const fmtRaw'),
                        ('  function panelData(s) {', '  async function sdOpen(')):
            self.assertNotIn('—', between(fn, nxt), fn)


if __name__ == '__main__':
    unittest.main()
