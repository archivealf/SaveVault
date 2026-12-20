"""garagelimit-157 (a Discord report: "standouts can't be picked with 2 free spots"): Add greyed out by a limit says why.

At the phone's 40 vehicles (garage.py MAX_VEHICLES, vehicle_limit: every vehicle row of the save counts, impounded,
stored, parked outside in a property's parking and undelivered edition cars too), Garage > Edition & Special > Standout
vehicles greyed out every Add with no note, while the HUD showed garage spots free. The section now shows the limit
card (gaBlockNote 'limit') with the counts and the Your garages button, and the card says how many of the vehicles take
no garage spot (gaOffSpot), which is why spots show free. At 39 the cards' Add is on and there is no card. The edition
cars' card has its own id, so the sub tab never has two elements with one id.

Missing ammo (Guns and ammo) greyed out Add with no reason once a character had no free inventory slot; it shows the
same no-room card Consumables shows.

The page's real gaPlan, gaStandouts, gaAddBlock, gaOffSpot, gaBlockNote and missingAmmoSection run here under Node.
"""
import json
import re
import shutil
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'

NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };
const esc = s => String(s), T = s => s, ic = () => '', riskTag = () => '', sign = () => '', nf = {format: n => String(n)};
const gaPickList = () => '', gaStandoutCards = (s, p, q, can) => `<cards can="${can}">`, gaConfigLooks = () => '', gaGameStandouts = () => '';
const gaCalledStandouts = () => '', gaMissionLooks = () => '', gaPropText = p => p.id, gaMoveSim = () => ({final: []}), gaTidy = () => {};
let DRAFT, VEH = 40;
const gaExpOn = () => true, gaDraft = () => DRAFT, gaVehicles = () => VEH, gaTarget = () => null;
const PROPS = new Map([['72254fb4', {id: '72254fb4', kind: 'garage', owned: true}], ['01c675fb', {id: '01c675fb', kind: 'safehouse', owned: true}]]);
const gaIndex = () => ({props: PROPS, standouts: new Map([['m:p', {model: 'm', preset: 'p'}]])});
const S = {garage: {}, ga: {}};
eval(line('  const GA_PRIO =') + line('  const gaCap =') + line('  const gaSpotOrder =') + line('  const gaStandoutGarage =')
  + line('  const gaKey =') + line('  const gaPut =') + take('  const ga3Problem =', '  const ga3ExpBtn') + line('  const ga3ExpBtn =')
  + grab('gaPlan') + grab('gaStandoutRoom') + grab('gaStandoutMakeRoom') + take('  const GA_SO_WHY =', '  function gaStandoutWhy(')
  + grab('gaStandoutWhy') + grab('gaPoliceStandoutNote') + grab('gaStandouts') + line('  const gaSpotFor =') + grab('gaAddBlock') + grab('gaOffSpot') + grab('gaBlockNote') + line('  function gaLooseId(') + `
const spot = (id, garage, free) => { const [property, a, b] = id.split(':'); return {id, property, garage, ambient: a === 'ambient', index: Number(b ?? a), free}; };
// a standard garage with two free spots (the report's "2 free spots"), a safehouse full, its parking holding cars
const SPOTS = [spot('72254fb4:0', 'garage_02', true), spot('72254fb4:1', 'garage_02', true),
  spot('01c675fb:0', 'garage_03', false), spot('01c675fb:ambient:0', 'garage_03', false), spot('01c675fb:ambient:1', 'garage_03', false)];
// the save's vehicles: one in the safehouse, two in its parking, one in storage (no spot)
const VEHICLES = [{model: 'a', spotId: '01c675fb:0', key: 1}, {model: 'b', spotId: '01c675fb:ambient:0', key: 2},
  {model: 'c', spotId: '01c675fb:ambient:1', key: 3}, {model: 'd', spotId: null, guid: '00ff'}];
const draft = (remove = {}) => ({add: {}, remove, give: {}, exp: true, seq: 0});
const s = {file: 'f'}, out = {};
S.garage.f = {spots: SPOTS, maxVehicles: 40, vehicles: VEHICLES};

DRAFT = draft(); VEH = 40;
let plan = gaPlan('f');
out.at40 = gaStandouts(s, plan);
out.off40 = gaOffSpot('f', plan);
out.block40 = gaAddBlock('f', plan);
VEH = 39;
out.at39 = gaStandouts(s, gaPlan('f'));
out.block39 = gaAddBlock('f', gaPlan('f'));
// a car in the parking marked for removal no longer counts as off-spot (and the count drops below 40 with it)
DRAFT = draft({'01c675fb:ambient:0': true}); VEH = 40;
out.offRemoved = gaOffSpot('f', gaPlan('f'));
// one off-spot car: the singular words
S.garage.f = {spots: SPOTS, maxVehicles: 40, vehicles: [VEHICLES[0], VEHICLES[3]]};
DRAFT = draft();
out.one = gaBlockNote('f', gaPlan('f'), 'limit', false, 'x-note');
// every car in a garage spot: no off-spot sentence
S.garage.f = {spots: SPOTS, maxVehicles: 40, vehicles: [VEHICLES[0]]};
out.none = gaBlockNote('f', gaPlan('f'), 'limit');
console.log(JSON.stringify(out));
`);
"""

AMMO = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const esc = s => String(s), T = s => s, sign = () => '', nf = {format: n => String(n)};
const ITEM_SEEN = 5492, ITEM_HEADROOM = 300, ERR = {};
const person = (k, n) => n, consCount = c => Object.values(c || {}).reduce((n, v) => n + (Array.isArray(v) ? v.length : 0), 0);
let PICKS = {};
const draftOf = () => ({missingAmmo: PICKS}), consRows = () => 0;
const missingAmmoRows = (file, who) => (PICKS[who] || []).length;
eval(grab('mg3Problem') + grab('missingAmmoSection'));
const d = free => ({missingAmmo: {characters: [{key: 'lucia', name: 'Lucia', itemsFree: free,
  missing: [{id: 'a1', label: 'Pistol Ammo', full: 250}, {id: 'a2', label: 'SMG Ammo', full: 600}]}]}});
const out = {};
out.full = missingAmmoSection({file: 'f'}, d(0));
out.room = missingAmmoSection({file: 'f'}, d(5));
PICKS = {lucia: ['a1']};
out.usedUp = missingAmmoSection({file: 'f'}, d(1));      // the one free slot taken by a pick: the other Add is off
PICKS = {lucia: ['a1', 'a2']};
out.allPicked = missingAmmoSection({file: 'f'}, d(2));   // nothing left to add: no card
console.log(JSON.stringify(out));
"""

LIMIT_HEAD = 'The phone lists at most 40 vehicles, and this save has 40 with your picks.'
NEW_KEYS = ['{0} of them takes no garage spot: it is in parking outside, impounded or in storage.',
            '{0} of them take no garage spot: they are in parking outside, impounded or in storage.',
            'This character has no free inventory slots left, so ammo types they don’t carry can’t be added.',
            'Undo another pick here or under Consumables.']


def run(script):
    r = nodescript.run(['node', '-e', script, str(UI)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Standouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(NODE)

    def test_at_40_the_section_says_why(self):
        html = self.out['at40']
        self.assertEqual(self.out['block40'], 'limit')
        self.assertIn('id="so-limit-note"', html)
        self.assertIn(LIMIT_HEAD, html)
        self.assertIn('even with spots free', html)
        self.assertIn('3 of them take no garage spot: they are in parking outside, impounded or in storage.', html)
        self.assertIn('Remove a car under Your garages to add another.', html)
        self.assertIn('data-act="ga-sub" data-sub="mine"', html)                 # the way to where a car is removed
        self.assertIn('can="false"', html)
        # the note comes before the cards it explains
        self.assertLess(html.index('so-limit-note'), html.index('<cards'))

    def test_at_39_add_is_on_and_no_note(self):
        html = self.out['at39']
        self.assertIsNone(self.out['block39'])
        self.assertIn('can="true"', html)
        self.assertNotIn('so-limit-note', html)
        self.assertNotIn('lists at most', html)

    def test_off_spot_count(self):
        self.assertEqual(self.out['off40'], 3)                                   # two in parking, one in storage
        self.assertEqual(self.out['offRemoved'], 2)
        self.assertIn('1 of them takes no garage spot: it is in parking outside, impounded or in storage.', self.out['one'])
        self.assertIn('id="x-note"', self.out['one'])
        self.assertNotIn('no garage spot', self.out['none'])
        self.assertIn('id="ga-block-limit"', self.out['none'])                    # the default id, as before


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class MissingAmmo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(AMMO)

    def test_full_inventory_says_why(self):
        for k in ('full', 'usedUp'):
            html = self.out[k]
            self.assertIn('data-problem="mammo-room"', html, k)
            self.assertIn(NEW_KEYS[2], html, k)
            self.assertIn(NEW_KEYS[3], html, k)
            self.assertIn('disabled', html[html.index('data-act="mammo-add"') - 200:], k)

    def test_room_left_no_card(self):
        self.assertNotIn('mammo-room', self.out['room'])
        self.assertNotIn('mammo-room', self.out['allPicked'])


class Page(unittest.TestCase):
    def test_edition_cars_card_has_its_own_id(self):
        js = UI.read_text('utf-8')
        body = js[js.index('  function gaEditions(s, plan) {'):]
        body = body[:body.index('\n  }\n')]
        self.assertIn("gaBlockNote(s.file, plan, 'limit', false, 'ed-limit-note')", body)

    def test_languages(self):
        app = UI.read_text('utf-8')
        for k in NEW_KEYS[2:]:
            self.assertIn(k, app)
        self.assertIn('of them takes no garage spot: it is in parking outside, impounded or in storage.', app)
        self.assertIn('of them take no garage spot: they are in parking outside, impounded or in storage.', app)
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertGreaterEqual(len(langs), 12)                                  # 13 once Turkish (tr) is in
        for f in langs:
            d = json.loads(f.read_text('utf-8'))
            for k in NEW_KEYS:
                self.assertTrue(d.get(k), (f.name, k))
                self.assertNotIn('—', d[k], (f.name, k))
                self.assertEqual(re.findall(r'\{\d\}', k), re.findall(r'\{\d\}', d[k]), (f.name, k))


if __name__ == '__main__':
    unittest.main()
