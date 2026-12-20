"""The Share & import tab's "Where it goes" (ui/app.js, run here under Node), and its strings in the thirteen languages.

On a PS5 (6 Dec 2026) no car added to a parking spot showed in the phone's vehicle app, while the two shared cars put
in garage spots did. So a shared car read from a code or file goes to the first free garage spot, in the order Add a
car fills garages; a parking spot is offered last and never picked by itself, and with every garage full nothing is
picked (the player picks a car to replace). Only garages the save owns are offered: the trial holds the car against
the save as it is, so a garage given in the same edit would be refused (not_owned). When the plan changes, a target no
longer on offer falls back to the default, and an empty one takes the default once a garage spot frees up."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')

NODE = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); const j = src.indexOf('\n  }\n', i); return src.slice(i, j + 4); };
const line = start => { const i = src.indexOf(start); return src.slice(i, src.indexOf('\n', i)); };
let G = {remove: {}, replace: {}, shared: {}};
const gaDraft = () => G, gaPropText = p => p, T = s => s, gaCarAt = (f, id) => ({label: 'car ' + id});
eval(line('  const vshAt = ') + line('  const vshParking = ') + grab('vshTargets') + grab('vshDefaultTarget') + grab('vshKeepTarget') + '; globalThis.vshParking = vshParking;');
// a plan as gaPlan builds it: garages in the order Add a car fills them, spots keyed by id
const garage = (prop, extra = {}) => ({prop, kind: 'garage', ambient: false, planned: false, ...extra});
function plan(garages, spots) { return {garages, spots: new Map(spots.map(o => [o.id, o]))}; }
const spot = (g, id, index, car = null) => ({id, index, garage: g, car});
const parked = (where = 'garage') => ({v: {where, plate: ''}});
const out = {};
const run = (name, p) => { const t = vshTargets('f', p); out[name] = {t, def: vshDefaultTarget(t)}; return t; };

// garages full, two parking spots free: nothing picked, parking offered apart
let A = garage('A'), AP = garage('A', {ambient: true}), B = garage('B');
run('full', plan([A, B, AP], [spot(A, 'a:0', 0, parked()), spot(AP, 'a:ambient:0', 0), spot(AP, 'a:ambient:1', 1), spot(B, 'b:0', 0, parked())]));
// one garage spot free: picked over the parking spots listed before it
run('free', plan([A, B, AP], [spot(AP, 'a:ambient:0', 0), spot(A, 'a:0', 0, parked()), spot(B, 'b:1', 1), spot(B, 'b:0', 0)]));
// the order Add a car fills garages in wins over the save's own order
let C = garage('C');
run('order', plan([C, A], [spot(A, 'a:0', 0), spot(C, 'c:0', 0)]));
// a garage given in this edit and an impound lot are never offered
let GV = garage('G', {planned: true}), IM = garage('I', {kind: 'impound'});
run('given', plan([GV, IM, A], [spot(GV, 'g:0', 0), spot(IM, 'i:0', 0), spot(A, 'a:0', 0, parked())]));
// a car in a garage sorts before one in a parking spot; one queued for removal, replacing or a shared pick isn't offered
G = {remove: {'a:1': {}}, replace: {}, shared: {x: {replace: 'a:2'}}};
run('cars', plan([A, AP], [spot(AP, 'a:ambient:0', 0, parked()), spot(A, 'a:0', 0, parked()), spot(A, 'a:1', 1, parked()), spot(A, 'a:2', 2, parked()),
  spot(A, 'a:3', 3, parked('storage'))]));
G = {remove: {}, replace: {}, shared: {}};
// as the plan changes
const t = vshTargets('f', plan([A, AP], [spot(A, 'a:0', 0), spot(AP, 'a:ambient:0', 0)]));
const full = vshTargets('f', plan([A, AP], [spot(A, 'a:0', 0, parked()), spot(AP, 'a:ambient:0', 0)]));
out.keep = {
  kept: vshKeepTarget('s:a:ambient:0', t, true),        // the player's parking spot stays
  gone: vshKeepTarget('s:a:0', full, true),             // a spot taken since: back to the default (none here)
  freed: vshKeepTarget('', t, false),                   // nothing picked, then a garage spot frees up: it is picked
  chosenEmpty: vshKeepTarget('', t, true),              // the player chose "Choose a spot": left empty
};
out.parking = [vshParking('s:a:ambient:0'), vshParking('s:a:0'), vshParking('r:a:ambient:1'), vshParking('')];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
class Target(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = json.loads(nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, check=True).stdout)

    def ids(self, name, part):
        return [o['id'] for o in self.out[name]['t'][part]]

    def test_garages_full_picks_nothing(self):
        self.assertEqual(self.out['full']['def'], '')
        self.assertEqual(self.ids('full', 'free'), [])
        self.assertEqual(self.ids('full', 'parking'), ['s:a:ambient:0', 's:a:ambient:1'])
        self.assertEqual(self.ids('full', 'cars'), ['r:a:0', 'r:b:0'])

    def test_a_free_garage_spot_is_picked_over_parking(self):
        self.assertEqual(self.out['free']['def'], 's:b:0')
        self.assertEqual(self.ids('free', 'free'), ['s:b:0', 's:b:1'])
        self.assertEqual(self.ids('free', 'parking'), ['s:a:ambient:0'])

    def test_in_the_order_add_a_car_fills_garages(self):
        self.assertEqual(self.out['order']['def'], 's:c:0')

    def test_only_garages_the_save_owns(self):
        t = self.out['given']['t']
        self.assertEqual((t['free'], t['parking']), ([], []))
        self.assertEqual(self.out['given']['def'], '')

    def test_cars_to_replace(self):
        self.assertEqual(self.ids('cars', 'cars'), ['r:a:0', 'r:a:ambient:0'])
        self.assertEqual([o['parking'] for o in self.out['cars']['t']['cars']], [False, True])

    def test_as_the_plan_changes(self):
        self.assertEqual(self.out['keep'], {'kept': 's:a:ambient:0', 'gone': '', 'freed': 's:a:0', 'chosenEmpty': ''})

    def test_parking_targets(self):
        self.assertEqual(self.out['parking'], [True, False, True, False])


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    def body(self, fn):
        b = self.js[self.js.index('  function %s(' % fn):]
        return b[:b.index('\n  }\n')]

    def test_a_car_read_takes_the_default(self):
        self.assertIn('VSH.target = vshDefaultTarget(t);', self.body('vshChoose'))
        self.assertIn('VSH.chosen = false', self.body('vshChoose'))

    def test_the_card_keeps_the_target_current(self):
        card = self.body('vshCard')
        self.assertIn('vshKeepTarget(VSH.target, t, VSH.chosen)', card)
        self.assertIn("vshParking(VSH.target)", card)
        self.assertIn('Parking spots (not in the phone app)', card)
        # parking last: free garage spots, then cars to replace, then parking
        self.assertLess(card.index("T('Free garage spots')"), card.index("T('Replace a car')"))
        self.assertLess(card.index("T('Replace a car')"), card.index("T('Parking spots (not in the phone app)')"))

    def test_the_engine_s_log_line_is_not_shown(self):
        # garage.py's log label is English: the page shows its own translated verdict instead
        self.assertNotIn('step.label', self.body('vshCard'))

    def test_not_owned_has_its_own_message(self):
        self.assertIn("not_owned: 'This save doesn’t own that garage yet.", self.js)


class Languages(unittest.TestCase):
    KEYS = ['Free garage spots', 'Replace a car', 'Parking spots (not in the phone app)', 'Parking',
            'Pick a free spot, or a car this one replaces.', 'No garage spot is free. Pick a car this one replaces.',
            'On a PS5, cars put in a parking spot never showed in the phone’s vehicle app, so you may not be able to call '
            'this one. A garage spot, or a car to replace, avoids that.',
            'This save doesn’t own that garage yet. Pick a spot in a garage it owns, or a car to replace.',
            'Experimental: two shared cars loaded on a PS5', 'Share & import', 'Import a shared car', 'Share your cars',
            'Nothing is saved yet: it joins your other changes, and Save writes it with them. Experimental: two shared '
            'cars have loaded on a PS5 so far. Back up your save first.',
            'None of these cars can be shared yet: only a car parked in a garage spot, with a parts record, can.',
            'Code copied ({0} characters). Paste it in a chat, or in Import a shared car.',
            'A shared car’s file is too big (more than {0} cars, or over {1} MB).']

    def test_thirteen_languages(self):
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for k in self.KEYS:
                self.assertIn(k, d, (lang, k))
                self.assertNotEqual(d[k], '', (lang, k))
                self.assertNotIn('—', d[k], (lang, k))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), (lang, k))

    def test_every_share_message_is_translated(self):
        # every text of the page's vshErr table (what the import and the trial refuse with) is in all twelve files
        js = UI.read_text(encoding='utf-8')
        block = js[js.index('  const vshErr = {'):]
        block = block[:block.index('};')]
        texts = [t.replace('\\u2019', '’') for t in re.findall(r":\s*'((?:[^'\\]|\\.)*)'", block)]
        self.assertGreater(len(texts), 30)
        def template(s):   # numbers become {n}, as the page's i18n.js does for a text it looks up
            n = iter(range(99))
            return re.sub(r'(?<![A-Za-z0-9.])\d+(?![A-Za-z0-9])', lambda m: '{%d}' % next(n), s)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for t in texts:
                self.assertTrue(t in d or template(t) in d, (lang, t))


class LeadSteps(unittest.TestCase):
    """GitHub #221: the Share & import tab would not open. panelGarage runs `const [leadT, leadSteps] = GA3_LEAD[sub]`
    for the chosen sub-tab, and GA3_LEAD had no 'share' key, so opening the tab destructured undefined and threw,
    taking the whole Garage render down. Every sub-tab panelGarage accepts must have a GA3_LEAD entry."""
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    def subs(self):
        # the whitelist panelGarage validates S.ga.sub against before rendering
        m = re.search(r'\.includes\(S\.ga\.sub\)', self.js)
        arr = self.js[self.js.rindex('[', 0, m.start()):m.start()]
        return re.findall(r"'([^']+)'", arr)

    def lead_keys(self):
        block = self.js[self.js.index('const GA3_LEAD = {'):]
        block = block[:block.index('\n  };')]
        return re.findall(r'^\s{4}([\w-]+):', block, re.M)

    def test_share_has_a_lead(self):
        self.assertIn('share', self.lead_keys())

    def test_every_sub_tab_has_a_lead(self):
        subs = self.subs()
        self.assertIn('share', subs)
        keys = set(self.lead_keys())
        for sub in subs:
            self.assertIn(sub, keys, sub)

    def test_share_lead_strings_are_translated(self):
        for s in ('Import a car someone shared, or share one of your own.',
                  'Paste a code or open a vehicle file', 'Pick where it goes'):
            for lang in LANGS:
                d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text(encoding='utf-8'))
                self.assertIn(s, d, (lang, s))
                self.assertTrue(d[s] and '—' not in d[s], (lang, s))


if __name__ == '__main__':
    unittest.main()
