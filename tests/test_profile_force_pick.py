# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The criminal profile card while 'Override the hold' waits (ui/app.js profileField).

The override alone ({profileForce: true}) writes two values: the level back to 0 and the score to Professional (+4) when
no profile is picked with it (engine/player.py). The card showed only the first: the level menu moved to Level 0, but the
Profile pick still said 'Keep it as it is' and the Custom score still showed the save's own score, unmarked, for an edit
that changes the score. Now the pick and the score show what the override writes, as the level menu already did.
The page's own functions run under Node on made-up reads; no save is used and nothing written to a save changes."""
import json
import pathlib
import shutil
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nodescript                                                                  # noqa: E402
import player                                                                      # noqa: E402
from test_criminal_profile import save_bytes, chars                                # noqa: E402

UI = ROOT / 'ui' / 'app.js'

NODE = r"""
const fs = require('node:fs');
const js = fs.readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); if (i < 0) throw new Error(a); return js.slice(i, js.indexOf(b, i)); };
const esc = x => String(x ?? ''), T = x => x;
const nf = new Intl.NumberFormat('en'), nf2 = new Intl.NumberFormat('en', {maximumFractionDigits: 2});
const riskTag = r => '', worldField = (name, risk, help, ctl) => ctl;
const worldCell = o => `<cell value="${o.value}" changed="${!!o.changed}">`;
const pp3Waiting = t => `<waiting>${t}</waiting>`, pp3Problem = () => '';
eval(take('  const PROFILE_PS5 =', '  function profileField(').replace(/^  const /gm, 'var '));
eval(take('  function profileField(', '  // picking a preset sets both'));
const P = JSON.parse(process.argv[2]);
const out = {};
for (const [name, key, dc] of JSON.parse(process.argv[3])) {
  const h = profileField(P, P.characters.find(c => c.key === key), dc);
  const picked = s => (h.split(`<select ${s}`)[1].split('</select>')[0].match(/<option value="([^"]*)" selected/) || [])[1];
  out[name] = {profile: picked('data-world-profile data-who'), level: picked('data-world-profile-level'),
    score: h.match(/<cell value="([^"]*)" changed="([^"]*)">/).slice(1), waiting: h.includes('<waiting>'),
    button: h.includes('data-what="profileForce"') && h.includes('>Override the hold</button>')};
}
console.log(JSON.stringify(out));
"""

CASES = [('asIs', 'lucia', {}),
         ('override', 'lucia', {'profileForce': True}),
         ('overrideJason', 'jason', {'profileForce': True}),
         ('overrideWithHardened', 'lucia', {'profileForce': True, 'profile': -25}),
         ('presetProfessional', 'lucia', {'profile': 4, 'profileLevel': 0})]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # both characters Irredeemable (level 3): Lucia at -100, Jason with +4 already written by an earlier score edit
        cls.read = player.read(save_bytes(lucia=-100.0, jason=4.0, lucia_level=3, jason_level=3))
        r = nodescript.run(['node', '-e', NODE, str(UI), json.dumps(cls.read), json.dumps(CASES)],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr[-3000:]
        cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_nothing_picked_shows_the_save(self):
        self.assertEqual(self.out['asIs'], {'profile': '', 'level': '3', 'score': ['-100', 'false'], 'waiting': False, 'button': True})

    def test_the_override_alone_shows_the_score_it_writes(self):
        # what the engine writes for the override alone: level 3 to 0 and score -100 to +4, read back as Professional
        b = save_bytes(lucia=-100.0, jason=4.0, lucia_level=3, jason_level=3)
        new, log = player.apply(b, {'lucia': {'profileForce': True}})
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log],
                         [('Criminal profile level (Lucia)', 3, 0), ('Criminal profile (Lucia)', -100.0, 4.0)])
        self.assertEqual(chars(new)['lucia']['profileTier'], 'professional')
        # the card says the same: Professional picked, Level 0, the score +4 and marked as changed
        self.assertEqual(self.out['override'], {'profile': 'professional', 'level': '0', 'score': ['4', 'true'], 'waiting': True, 'button': False})

    def test_the_override_on_a_score_already_at_professional(self):
        # Jason's score is +4 already: the override changes only the level, and the pick still reads Professional
        self.assertEqual(self.out['overrideJason'], {'profile': 'professional', 'level': '0', 'score': ['4', 'false'], 'waiting': True, 'button': False})

    def test_a_profile_picked_with_the_override_is_unchanged(self):
        self.assertEqual(self.out['overrideWithHardened'], {'profile': 'hardened', 'level': '0', 'score': ['-25', 'true'], 'waiting': True, 'button': False})
        self.assertEqual(self.out['presetProfessional'], {'profile': 'professional', 'level': '0', 'score': ['4', 'true'], 'waiting': False, 'button': True})


NODE_LEVEL = r"""
const fs = require('node:fs');
const js = fs.readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); if (i < 0) throw new Error(a); return js.slice(i, js.indexOf(b, i)); };
const P = JSON.parse(process.argv[2]);
const S = {slot: 0, world: {f: {player: P}}, mainKey: ''}, D = {world: {}};
const slotOf = () => ({file: 'f'}), draftOf = () => D, $ = () => null;
const renderMain = () => {}, renderPending = () => {}, renderCounts = () => {};
eval(take('  function onProfileLevel(', '  function onWorld('));
const out = {};
for (const [name, who, draft, value] of JSON.parse(process.argv[3])) {
  D.world = {[who]: draft};
  onProfileLevel({dataset: {who}, value: String(value)});
  out[name] = D.world[who] || {};
}
// the Changes list's rows for the two characters (renderPending), on the same reads
const rows = eval('(w, who, P) => [' + take("      ...['lucia', 'jason'].flatMap(k => {", '      ...Object.entries(w.levels').trimEnd().replace(/,$/, '') + '].filter(Boolean)');
const who = k => P.characters.find(x => x.key === k);
out.rows = rows({lucia: {profileForce: true}, jason: {profileForce: true}}, who, P).map(r => [r.label, r.value, r.newValue]);
console.log(JSON.stringify(out));
"""

LEVEL_CASES = [('ownLevel', 'lucia', {'profileForce': True}, 3),
               ('ownLevelKeepsTheScore', 'lucia', {'profileForce': True, 'profile': -25}, 3),
               ('otherLevel', 'lucia', {'profileForce': True}, 2),
               ('overrideLevel', 'lucia', {'profileForce': True}, 0),
               ('notANumber', 'lucia', {'profileForce': True}, 'x')]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class LevelMenuAndChanges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = player.read(save_bytes(lucia=-100.0, jason=4.0, lucia_level=3, jason_level=3))
        r = nodescript.run(['node', '-e', NODE_LEVEL, str(UI), json.dumps(cls.read), json.dumps(LEVEL_CASES)],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr[-3000:]
        cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_the_saves_own_level_takes_the_override_off(self):
        # 'they clear each other': Level 3 picked on a save at level 3 leaves nothing to write, where the override stayed on
        self.assertEqual(self.out['ownLevel'], {})
        self.assertEqual(self.out['ownLevelKeepsTheScore'], {'profile': -25})

    def test_another_level_replaces_the_override_as_before(self):
        self.assertEqual(self.out['otherLevel'], {'profileLevel': 2})
        self.assertEqual(self.out['overrideLevel'], {'profileLevel': 0})
        self.assertEqual(self.out['notANumber'], {'profileForce': True})

    def test_the_changes_list_matches_what_the_engine_logs(self):
        # Lucia: level and score. Jason's score is +4 already, so only his level is written and listed (no '4 to 4' row)
        b = save_bytes(lucia=-100.0, jason=4.0, lucia_level=3, jason_level=3)
        log = player.apply(b, {'lucia': {'profileForce': True}, 'jason': {'profileForce': True}})[1]
        self.assertEqual([[x['label'], x['from'], x['to']] for x in log], self.out['rows'])
        self.assertEqual(self.out['rows'], [['Criminal profile level (Lucia)', 3, 0], ['Criminal profile (Lucia)', -100, 4],
                                            ['Criminal profile level (Jason)', 3, 0]])


if __name__ == '__main__':
    unittest.main()
