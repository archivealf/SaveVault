# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #343 (Ki4o112, 1.59.0, Windows, PS5): with Experimental on, Add a car put two cars (Tsunami Zorrusso, Vitello)
in "Property 5c9c70e7 · Parking", the outside parking of a story safehouse, and ScooterBrothers said they couldn't be
delivered. Every garage spot was full, so the page's first free spot was a parking spot, and nothing said so.

Since 1.60.0:
  * Add never picks an outside parking spot by itself (gaSpotFor, gaPlan's "First free spot"): with only parking free
    and Experimental on, Add says so (gaAddBlock 'parkpick') and the player can still pick a parking spot by hand (Add a
    car here, a pick's Spot list, the Police & emergency Garage list);
  * wherever a car goes to an outside parking spot, a warning says ScooterBrothers can't deliver from there, naming the
    place: its name where Save Garage knows one, else "a story safehouse" where garagedata.py says it is one (5c9c70e7
    has no known name), else Garage or Property and its id;
  * the review line says "outside parking".
The page's real gaPlan, gaSpotFor, gaTarget, gaAddBlock, gaBlockNote, gpResolveSpot, gaAdd, gaSpotSelect and the
warning run here under Node, on a save whose garage is full with a safehouse's parking free."""
import json
import pathlib
import re
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import garage
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
KEYS = ['This car goes to the outside parking of {0}.',
        'This car goes to the outside parking of a story safehouse (property {0}).',
        'ScooterBrothers can’t deliver cars from there, and they may not show up.',
        'Free a spot inside a garage (or use Replace) to keep it callable.',
        'The only free spots left are outside parking.',
        'Save Garage doesn’t put a car there by itself.',
        'Free a spot inside a garage, or give a garage under Garages and properties. To put a car in the parking anyway, '
        'pick its spot with Add a car here under Your garages.']

NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };
const esc = s => String(s), T = s => s, ic = () => '<svg/>', nf = {format: n => String(n)};
const gaMoveSim = () => ({ok: [], final: new Map()}), gaTidy = () => {}, gaAutoRecord = () => 'donor';
const gaOwnerOk = x => (x === 'jason' || x === 'lucia' ? x : ''), gaVariant = () => null;
let EXP = true;
const gaExpOn = () => EXP, gaVehicles = () => 10;
const PROPS = new Map([['72254fb4', {id: '72254fb4', kind: 'garage', label: 'Garage 72254fb4', owned: true}],
  ['5c9c70e7', {id: '5c9c70e7', kind: 'safehouse', label: 'Property 5c9c70e7', owned: true}]]);
const gaIndex = () => ({props: PROPS, byId: new Map([['m1', {model: 'm1'}]]), standouts: new Map()});
const S = {garage: {}, ga: {sub: 'add', target: null, pol: {garage: '', spot: ''}}};
let DRAFT;
const gaDraft = () => DRAFT;
const spot = (id, garage, free) => { const [property, a, b] = id.split(':'); return {id, property, garage, ambient: a === 'ambient', index: Number(b ?? a), free}; };
eval(line('  const GA_PRIO =') + line('  const gaCap =') + line('  const gaSpotOrder =') + line('  const gaStandoutGarage =')
  + line('  const gaKey =') + line('  const gaPut =') + grab('gaPropName') + line('  const gaPropText =')
  + take('  const gaParkPlace =', '  // the Experimental switch stays')
  + grab('gaPlan') + line('  const gaSpotFor =') + grab('gaTarget') + grab('gaAddBlock') + grab('gaOffSpot') + grab('gaBlockNote')
  + grab('gpResolveSpot') + grab('gaAdd') + grab('gaSpotSelect') + line('  function gaLooseId(') + `
const fresh = () => ({add: {}, remove: {}, give: {}, replace: {}, shared: {}, exp: true, seq: 0});
const out = {};
// the report's save: the garage full, the safehouse's spot full, its outside parking free
S.garage.f = {maxVehicles: 40, vehicles: [{model: 'a', spotId: '72254fb4:0', key: 1, where: 'garage'}, {model: 'b', spotId: '72254fb4:1', key: 2, where: 'garage'},
  {model: 'c', spotId: '5c9c70e7:0', key: 3, where: 'garage'}],
  spots: [spot('72254fb4:0', 'garage_02', false), spot('72254fb4:1', 'garage_02', false), spot('5c9c70e7:0', 'garage_03', false),
    spot('5c9c70e7:ambient:0', 'garage_03', true), spot('5c9c70e7:ambient:1', 'garage_03', true)]};
DRAFT = fresh();
let plan = gaPlan('f');
out.spotFor = gaSpotFor('f', plan)?.id || null;
out.block = gaAddBlock('f', plan);
out.note = gaBlockNote('f', plan);
out.added = gaAdd('f', 'm1');
out.keysAfterRefused = Object.keys(DRAFT.add);
// a pick on "First free spot" (no spot named) is never put in the parking
gaPut(DRAFT, {model: 'm1', record: 'donor'});
plan = gaPlan('f');
out.autoBad = plan.bad.length;
out.autoInParking = [...plan.spots.values()].some(o => o.garage.ambient && o.car);
DRAFT = fresh();
// Experimental off: the parking is closed, as before
EXP = false; out.blockOff = gaAddBlock('f', gaPlan('f')); EXP = true;
// picked by hand: Add a car here on a parking spot
S.ga.target = {file: 'f', spot: '5c9c70e7:ambient:1'};
plan = gaPlan('f');
out.targetBlock = gaAddBlock('f', plan);
out.targetAdded = gaAdd('f', 'm1');
out.pickSpots = Object.values(DRAFT.add).map(a => a.spot);
out.targetAfter = S.ga.target;
const [pk, pa] = Object.entries(DRAFT.add)[0];
out.selFull = [...gaSpotSelect('f', gaPlan('f'), pk, pa).matchAll(/<option value="([^"]*)"/g)].map(m => m[1]);
// the Police & emergency Garage list on the parking: a pick there too
DRAFT = fresh();
plan = gaPlan('f');
const parkKey = plan.garages.find(x => x.ambient).key;
out.polNone = gaAddBlock('f', plan, true);
S.ga.pol = {garage: parkKey, spot: ''};
out.polPicked = gaAddBlock('f', plan, true);
out.polSpot = gpResolveSpot('f', plan)?.id || null;
S.ga.pol = {garage: '', spot: ''};
// a garage spot free again: the first free spot is in the garage, and a pick in the parking can go back to it
S.garage.f.vehicles = S.garage.f.vehicles.slice(1);
S.garage.f.spots[0] = spot('72254fb4:0', 'garage_02', true);
DRAFT = fresh();
gaPut(DRAFT, {model: 'm1', record: 'donor', spot: '5c9c70e7:ambient:0'});
plan = gaPlan('f');
out.spotForFree = gaSpotFor('f', plan)?.id || null;
out.blockFree = gaAddBlock('f', plan);
const [fk, fa] = Object.entries(DRAFT.add)[0];
out.selFree = [...gaSpotSelect('f', plan, fk, fa).matchAll(/<option value="([^"]*)"/g)].map(m => m[1]);
// the warning, by place
out.warnSafehouse = gaParkWarn(PROPS.get('5c9c70e7'));
out.warnNamed = gaParkWarn({id: '85e736e9', kind: 'safehouse', label: "Jason's safehouse"}, false);
out.warnGarage = gaParkWarn({id: '4b6dc92f', kind: 'garage', label: 'Garage 4b6dc92f'});
console.log(JSON.stringify(out));
`);
"""


def body(js, name):
    i = js.index('  function %s(' % name)
    return js[i:js.index('\n  }\n', i)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_add_never_picks_the_parking_by_itself(self):
        o = self.out
        self.assertIsNone(o['spotFor'])
        self.assertEqual(o['block'], 'parkpick')
        self.assertFalse(o['added'])
        self.assertEqual(o['keysAfterRefused'], [])
        self.assertEqual(o['autoBad'], 1)                  # a pick on "First free spot" has nowhere to go
        self.assertFalse(o['autoInParking'])
        self.assertEqual(o['blockOff'], 'parking')         # Experimental off: as before

    def test_the_block_note_says_why_and_how(self):
        n = self.out['note']
        self.assertIn('The only free spots left are outside parking.', n)
        self.assertIn('ScooterBrothers can’t deliver cars from there, and they may not show up.', n)
        self.assertIn('Save Garage doesn’t put a car there by itself.', n)
        self.assertIn(KEYS[6], n)
        self.assertIn('data-sub="mine"', n)

    def test_the_player_can_still_pick_a_parking_spot(self):
        o = self.out
        self.assertIsNone(o['targetBlock'])
        self.assertTrue(o['targetAdded'])
        self.assertEqual(o['pickSpots'], ['5c9c70e7:ambient:1'])
        self.assertIsNone(o['targetAfter'])                # the car after it goes to the first free spot again
        # no "First free spot" for it while no garage spot is free: it would have nowhere to go and be dropped
        self.assertNotIn('', o['selFull'])
        self.assertIn('5c9c70e7:ambient:1', o['selFull'])
        self.assertIn('5c9c70e7:ambient:0', o['selFull'])

    def test_the_police_garage_list_is_a_pick(self):
        o = self.out
        self.assertEqual(o['polNone'], 'parkpick')
        self.assertIsNone(o['polPicked'])
        self.assertEqual(o['polSpot'], '5c9c70e7:ambient:0')

    def test_a_free_garage_spot_comes_first(self):
        o = self.out
        self.assertEqual(o['spotForFree'], '72254fb4:0')
        self.assertIsNone(o['blockFree'])
        self.assertEqual(o['selFree'][0], '')              # "First free spot" back for the pick in the parking

    def test_the_warning_names_the_place(self):
        o = self.out
        w = o['warnSafehouse']
        self.assertIn('ga-park-warn', w)
        self.assertIn('is-warn', w)
        self.assertIn('This car goes to the outside parking of a story safehouse (property 5c9c70e7).', w)
        self.assertIn('ScooterBrothers can’t deliver cars from there, and they may not show up.', w)
        self.assertIn('Free a spot inside a garage (or use Replace) to keep it callable.', w)
        self.assertIn("This car goes to the outside parking of Jason's safehouse.", o['warnNamed'])
        self.assertIn('ga-park-note', o['warnNamed'])
        self.assertIn('This car goes to the outside parking of Garage 4b6dc92f.', o['warnGarage'])
        for k in ('warnSafehouse', 'warnNamed', 'warnGarage'):
            self.assertNotIn('—', o[k])


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    def test_next_car_goes_to_carries_the_warning(self):
        b = body(self.js, 'gaAddCar')
        i = b.index('id="ga-target"')
        self.assertIn('${to.garage.ambient ? gaParkWarn(to.garage.prop) : \'\'}', b[i:])

    def test_a_pick_in_the_parking_carries_it(self):
        self.assertIn("/:ambient:/.test(a.spot || '') ? gaParkWarn(", body(self.js, 'gaPickList'))
        self.assertIn('selG?.ambient ? gaParkWarn(selG.prop)', body(self.js, 'gpTargetBar'))

    def test_police_sections_use_their_garage_list(self):
        self.assertIn('gaAddBlock(s.file, plan, true)', body(self.js, 'gaPolice'))
        self.assertEqual(body(self.js, 'gpAddAll').count(', true)'), 2)

    def test_the_review_says_outside_parking(self):
        b = body(self.js, 'gaReview')
        self.assertEqual(b.count("', outside parking'"), 2)
        self.assertNotIn("', parking'", b)


class Data(unittest.TestCase):
    def test_5c9c70e7_is_a_story_safehouse_without_a_name(self):
        p = garage.PROPERTIES[0x5c9c70e7]
        self.assertEqual(p['kind'], 'safehouse')
        self.assertEqual(garage.property_label(0x5c9c70e7), 'Property 5c9c70e7')

    def test_fourteen_languages(self):
        for lang in LANGS:
            d = json.loads((I18N / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for k in KEYS:
                with self.subTest(lang=lang, key=k[:40]):
                    self.assertIn(k, d)
                    self.assertTrue(d[k])
                    self.assertNotIn('—', d[k])
                    self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', d[k]))
                    if 'ScooterBrothers' in k:
                        self.assertIn('ScooterBrothers', d[k])


if __name__ == '__main__':
    unittest.main()
