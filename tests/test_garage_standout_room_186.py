# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #186 (PMTEA42, 1.54.0, PS5): Edition & Special said "No free spot in a garage you own." and greyed out every
standout's Add while Add a car still worked.

A standout goes only in an indoor spot of a standard garage (garage.py STANDOUT VEHICLES, gaStandoutGarage), and Add a
car fills those spots first (garage.py's order, GA_PRIO). So after a few cars picked under Add a car the standard garages
had no free spot left for a standout, while Add a car still had room in a safehouse's or an edition garage. Reproduced
on a real save (two Add a car picks) on 1.53.1, 1.54.0 and 1.55.0 alike.

The page's own gaPlan, gaStandoutRoom, gaStandoutMakeRoom and gaStandouts are run here under Node on a garage laid out
as that save's: two standard garages with one free spot each, a safehouse with two free indoor spots and parking.
  * the standard spots held by this edit's own picks: the section says so and offers Move a picked car, which moves the
    car picked last to the first other free spot (the safehouse's), and a standout can then be added;
  * a standout pick, or a car of the save, is never moved; the standard garages full with other spots free: it says a
    standout can't go there; nothing free at all: the old words.
"""
import json
import re
import shutil
import subprocess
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
const esc = s => String(s), T = s => s, ic = () => '', riskTag = () => '', nf = {format: n => String(n)};
const gaPickList = () => '', gaStandoutCards = (s, p, q, can) => `<cards can="${can}">`, gaConfigLooks = () => '', gaGameStandouts = () => '';
const gaCalledStandouts = () => '', gaMissionLooks = () => '', gaPropText = p => p.id, gaMoveSim = () => ({final: []}), gaTidy = () => {};
let EXP = true, DRAFT;
const gaExpOn = () => EXP, gaDraft = () => DRAFT, gaVehicles = () => 10;
const PROPS = new Map([['72254fb4', {id: '72254fb4', kind: 'garage', owned: true}], ['bb1c2bf6', {id: 'bb1c2bf6', kind: 'garage', owned: true}],
  ['01c675fb', {id: '01c675fb', kind: 'safehouse', owned: true}], ['3a65e599', {id: '3a65e599', kind: 'edition', owned: true}]]);
const gaIndex = () => ({props: PROPS, standouts: new Map([['m:p', {model: 'm', preset: 'p'}]])});
const S = {garage: {}, ga: {}};
eval(line('  const GA_PRIO =') + line('  const gaCap =') + line('  const gaSpotOrder =') + line('  const gaStandoutGarage =')
  + line('  const gaKey =') + line('  const gaPut =') + take('  const ga3Problem =', '  const ga3ExpBtn') + line('  const ga3ExpBtn =')
  + grab('gaPlan') + grab('gaStandoutRoom') + grab('gaStandoutMakeRoom') + take('  const GA_SO_WHY =', '  function gaStandoutWhy(')
  + grab('gaStandoutWhy') + grab('gaPoliceStandoutNote') + grab('gaStandouts') + `
const spot = (id, garage, free) => { const [property, a, b] = id.split(':'); return {id, property, garage, ambient: a === 'ambient', index: Number(b ?? a), free}; };
// SARC0005's garages: two standard garage_02s with spot 0 free, the Billionaire penthouse (garage_03, two free, and its
// parking), an edition garage full
const SPOTS = (std0 = true) => [spot('72254fb4:0', 'garage_02', std0), spot('72254fb4:1', 'garage_02', false),
  spot('bb1c2bf6:0', 'garage_02', std0), spot('bb1c2bf6:1', 'garage_02', false), spot('3a65e599:0', 'garage_01', false),
  spot('01c675fb:0', 'garage_03', true), spot('01c675fb:1', 'garage_03', true), spot('01c675fb:2', 'garage_03', false),
  spot('01c675fb:ambient:0', 'garage_03', true), spot('01c675fb:ambient:1', 'garage_03', false), spot('01c675fb:ambient:2', 'garage_03', false)];
const draft = (...adds) => ({add: Object.fromEntries(adds.map(a => [gaKey(a), a])), give: {}, exp: true, seq: adds.length});
const s = {file: 'f'}, out = {};
const ROOM = 'data-act="ga-standout-room"', NONE = 'No free spot in a garage you own.', OTHER = 'not in a safehouse, an edition garage or parking';

// two cars picked under Add a car took both standard garages' free spots (gaAdd: the first free spot in garage.py's order)
S.garage.f = {spots: SPOTS(), maxVehicles: 40};
DRAFT = draft({model: 'aa', spot: '72254fb4:0', record: 'donor', uid: 1}, {model: 'bb', spot: 'bb1c2bf6:0', record: 'donor', uid: 2});
let plan = gaPlan('f');
out.before = gaStandouts(s, plan);
out.room = gaStandoutRoom('f', plan);
out.moved = gaStandoutMakeRoom('f');
out.keys = Object.keys(DRAFT.add).sort();
plan = gaPlan('f');
out.after = gaStandouts(s, plan);
out.freeStd = plan.garages.filter(gaStandoutGarage).flatMap(x => x.spots).filter(o => !o.car).map(o => o.id);

// Experimental off: parking is no spot for an ordinary pick, the safehouse's indoor spots are
EXP = false; S.garage.f = {spots: SPOTS().map(o => o.ambient || o.property !== '01c675fb' ? o : {...o, free: false}), maxVehicles: 40};
DRAFT = draft({model: 'aa', spot: '72254fb4:0', uid: 1}, {model: 'bb', spot: 'bb1c2bf6:0', uid: 2});
out.noExpRoom = gaStandoutRoom('f', gaPlan('f'));
EXP = true;

// standout picks hold the standard spots: never moved
S.garage.f = {spots: SPOTS(), maxVehicles: 40};
DRAFT = draft({model: 'm', standout: 'p', spot: '72254fb4:0', uid: 1}, {model: 'm', standout: 'p', spot: 'bb1c2bf6:0', uid: 2});
out.standoutHeld = [gaStandoutRoom('f', gaPlan('f')), gaStandouts(s, gaPlan('f'))];

// the save's own cars fill the standard garages, the safehouse has room: say why it can't take a standout
DRAFT = draft(); S.garage.f = {spots: SPOTS(false), maxVehicles: 40};
out.full = gaStandouts(s, gaPlan('f'));

// nothing free at all: the old words
S.garage.f = {spots: SPOTS(false).map(o => ({...o, free: false})), maxVehicles: 40};
out.none = gaStandouts(s, gaPlan('f'));

// a free standard spot: no note at all
S.garage.f = {spots: SPOTS(), maxVehicles: 40};
out.fine = gaStandouts(s, gaPlan('f'));
console.log(JSON.stringify({...out, ROOM, NONE, OTHER}));
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class StandoutRoom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_picks_in_the_standard_spots_can_move(self):
        o = self.out
        self.assertIn(o['ROOM'], o['before'])
        self.assertIn('taken by cars you picked in this edit', o['before'])
        self.assertNotIn(o['NONE'], o['before'])
        self.assertIn('can="false"', o['before'])                              # no spot yet: Add stays off
        self.assertEqual(o['room'], {'key': 's:bb1c2bf6:0', 'to': '01c675fb:0'})   # the car picked last, to the safehouse

    def test_moving_frees_a_standard_spot(self):
        o = self.out
        self.assertEqual(o['moved']['model'], 'bb')
        self.assertEqual(o['moved']['spot'], '01c675fb:0')
        self.assertEqual(o['keys'], ['s:01c675fb:0', 's:72254fb4:0'])
        self.assertEqual(o['freeStd'], ['bb1c2bf6:0'])
        self.assertNotIn('ga3-problem', o['after'])
        self.assertIn('<option value="bb1c2bf6:0" selected>', o['after'])
        self.assertIn('can="true"', o['after'])                               # a standout can be added now

    def test_never_parking_without_experimental(self):
        self.assertIsNone(self.out['noExpRoom'])

    def test_standout_picks_stay(self):
        room, html = self.out['standoutHeld']
        self.assertIsNone(room)
        self.assertNotIn(self.out['ROOM'], html)
        self.assertIn(self.out['OTHER'], html)

    def test_full_standard_garages_say_why(self):
        o = self.out
        self.assertIn(o['OTHER'], o['full'])
        self.assertNotIn(o['ROOM'], o['full'])
        self.assertIn(o['NONE'], o['none'])
        self.assertNotIn(o['OTHER'], o['none'])
        self.assertNotIn('ga3-problem', o['fine'])

    def test_the_button_is_handled(self):
        js = UI.read_text('utf-8')
        body = js[js.index("if (a === 'ga-standout-room')"):]
        body = body[:body.index("if (a === 'ga-standout-add')")]
        self.assertIn('gaStandoutMakeRoom(s.file)', body)
        self.assertIn('gaRender()', body)


class Words(unittest.TestCase):
    EN = ['The free spots in your standard garages are taken by cars you picked in this edit, and a standout goes only in a standard garage.',
          'Press Move a picked car: the car you picked last goes to another free spot, and its spot is free for a standout.',
          'Move a picked car',
          'No free spot in a standard garage you own. A standout goes only inside a standard garage, not in a safehouse, an edition garage or parking.',
          'Moved a picked car to another free spot. Its old spot is free for a standout now.']

    def test_thirteen_languages(self):
        app = UI.read_text('utf-8')
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for s in self.EN:
            self.assertIn(s, app)
            self.assertNotIn('—', s)
        for f in langs:
            d = json.loads(f.read_text('utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s], (f.name, s))
                self.assertEqual(re.findall(r'\{\d\}', s), re.findall(r'\{\d\}', d[s]))


if __name__ == '__main__':
    unittest.main()
