# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.62.0 (Discord, biggestcomet41, thread 1581460278581796996, a 100% Ultimate Edition save): Save Garage listed an
"Ocean Beach garage" with two spots that the game doesn't show (Ocean Beach's garages are Thompson Court, Shore Court
and Atlantic Court), cars added there never appeared, the real Thompson Court showed only as "Garage 72254fb4", and a
vehicle parked as a ScooterBrothers call said its record "doesn't look the way Save Garage expects" when its parts
couldn't be changed (garage.py NOT_IN_GAME and the vehicles' callOnly; ui/app.js).

  * 72254fb4 (property_ocean_beach_garage_int_lok_4, the story's garage_02) is named Thompson Court Garage;
  * 1d285cdb (property_ocean_beach_garage) reads inGame false, its spots notInGame, is given only with experimental
    (experimental_only), and a car without a spot of its own never goes there (nor one the page placed, spotAuto);
    a save that has it keeps it, and it can still be taken back out (Remove a garage);
  * a ScooterBrothers call reads callOnly, and the page says why its parts can't be changed, and asks before a call
    is taken off a vehicle the game only keeps as a call.
Synthetic saves for the mechanics; the owner's edited save SARC0009 (given 1d285cdb by Save Garage), when present."""
import json
import os
import shutil
import unittest
from pathlib import Path

import synth
import featurelib as fl
import garage as g
import money
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
OCEAN, THOMPSON, SHORE, ATLANTIC = 0x1d285cdb, 0x72254fb4, 0x82398b06, 0x25797657
LAZER, BANSHEE = 0xb39b0ae6, 0xc1e908d2
EDITED = '/home/helm/projects/gta-6-save/saves/SARC0009'     # a played save Save Garage gave 1d285cdb (and three more)


def base_save():
    """Two garages the game shows (72254fb4 with 2 spots, a 1-spot one) and the compendium a car add needs."""
    garage = fl.Save(_make_garage_save([]))
    comp = fl.Save(veh_save())
    return synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(e[0], d) for e, d in zip(comp.ents, comp.secs)])


def road_cars(n):
    """n road cars the garage adds with a record of their own (an add without a spot of a model the save has already
    is a no-op, so each car is another model)."""
    out = [mh for mh, m in g.MODELS.items() if m['tag'] == 'garage_seen' and m['class'] not in ('Bikes',)
           and mh not in g.HELD_BACK and mh not in g.EDITIONS and mh != BANSHEE and g._donor(mh, False) is not None]
    return out[:n]


def refused(test, code, choice, b):
    with test.assertRaises(fl.FeatureError) as e:
        g.apply(b, choice)
    test.assertEqual(str(e.exception), code)


def parked_in(b):
    """[property id] of every car parked in a garage spot."""
    return [v['property'] for v in g.read(b)['vehicles'] if v['where'] == 'garage']


class Names(unittest.TestCase):
    def test_ocean_beach_ids_by_their_names(self):
        self.assertEqual(g.J('property_ocean_beach_garage'), OCEAN)
        self.assertEqual(g.J('property_ocean_beach_garage_int_lok_4'), THOMPSON)
        self.assertEqual(g.J('property_ocean_beach_garage_sb_05'), SHORE)
        self.assertEqual(g.J('property_oceanbeach_garage_sb_03'), ATLANTIC)

    def test_labels(self):
        self.assertEqual(g.property_label(THOMPSON), 'Thompson Court Garage')
        self.assertEqual(g.property_label(SHORE), 'Shore Court Garage')
        self.assertEqual(g.property_label(ATLANTIC), 'Atlantic Court Garage')
        self.assertEqual(g.NOT_IN_GAME, frozenset({OCEAN}))
        # Thompson Court is the story's 2-spot garage, as the game gives it after Company Cars
        p = g.PROPERTIES[THOMPSON]
        self.assertTrue(p['storyGiven'])
        self.assertEqual([g.GARAGES[c[3]] for c in p['containers']], [2])


class Engine(unittest.TestCase):
    def setUp(self):
        self.base = base_save()

    def test_read_marks_it(self):
        r = g.read(self.base)
        props = {p['id']: p for p in r['properties']}
        self.assertFalse(props['1d285cdb']['inGame'])
        self.assertTrue(props['1d285cdb']['experimental'])
        self.assertTrue(all(p['inGame'] for k, p in props.items() if k != '1d285cdb'))
        self.assertTrue(props['72254fb4']['owned'])
        self.assertEqual(props['72254fb4']['label'], 'Thompson Court Garage')
        self.assertFalse(props['72254fb4']['experimental'])

    def test_given_only_with_experimental(self):
        refused(self, 'experimental_only', {'properties': {'give': ['1d285cdb'], 'ledger': False}}, self.base)
        out, _ = g.apply(self.base, {'experimental': True, 'properties': {'give': ['1d285cdb'], 'giveStory': ['1d285cdb'], 'ledger': False}})
        r = g.read(out)
        self.assertTrue(next(p for p in r['properties'] if p['id'] == '1d285cdb')['owned'])
        ocean = [s for s in r['spots'] if s['property'] == '1d285cdb']
        self.assertEqual(len(ocean), 2)
        self.assertTrue(all(s['notInGame'] and s['experimental'] and s['free'] for s in ocean))
        self.assertFalse(any(s['notInGame'] for s in r['spots'] if s['property'] != '1d285cdb'))
        self.assertEqual(r['freeSpots'], g.read(self.base)['freeSpots'])          # its spots aren't counted as free
        # a garage the game shows is still given without experimental
        g.apply(self.base, {'properties': {'give': ['846ae545'], 'ledger': False}})

    def test_no_car_goes_there_by_itself(self):
        out, _ = g.apply(self.base, {'experimental': True, 'properties': {'give': ['1d285cdb'], 'giveStory': ['1d285cdb'], 'ledger': False}})
        free = g.read(out)['freeSpots']
        self.assertGreater(free, 0)
        models = road_cars(free + 1)
        b = out
        for mh in models[:free]:
            b, _ = g.apply(b, {'experimental': True, 'add': [{'model': fl.hexid(mh), 'record': 'donor'}]})
        self.assertNotIn('1d285cdb', parked_in(b))
        self.assertEqual(len(parked_in(b)), free)
        # every spot the game shows is taken: the next car is refused, never put in the Ocean Beach garage
        add = {'model': fl.hexid(models[free]), 'record': 'donor'}
        refused(self, 'no_free_spot', {'experimental': True, 'add': [dict(add)]}, b)
        refused(self, 'no_free_spot', {'add': [dict(add)]}, b)

    def test_spot_auto_there_goes_elsewhere(self):
        out, _ = g.apply(self.base, {'experimental': True, 'properties': {'give': ['1d285cdb'], 'giveStory': ['1d285cdb'], 'ledger': False}})
        b, _ = g.apply(out, {'experimental': True, 'add': [{'model': fl.hexid(BANSHEE), 'record': 'donor',
                                                             'spot': '1d285cdb:0', 'spotAuto': True}]})
        where = parked_in(b)
        self.assertEqual(len(where), 1)
        self.assertNotEqual(where[0], '1d285cdb')

    def test_named_spot_still_taken_and_removable(self):
        # a player who names its spot gets the car there (the page warns first); the garage can then be emptied and
        # taken back out with Remove a garage
        out, _ = g.apply(self.base, {'experimental': True, 'properties': {'give': ['1d285cdb'], 'giveStory': ['1d285cdb'], 'ledger': False}})
        b, _ = g.apply(out, {'experimental': True, 'add': [{'model': fl.hexid(BANSHEE), 'record': 'donor', 'spot': '1d285cdb:0'}]})
        self.assertEqual(parked_in(b), ['1d285cdb'])
        p = next(x for x in g.read(b)['properties'] if x['id'] == '1d285cdb')
        self.assertEqual(p['removal']['why'], 'garage_has_cars')
        removal = next(x for x in g.read(out)['properties'] if x['id'] == '1d285cdb')['removal']
        self.assertTrue(removal['removable'], removal)
        back, _ = g.apply(out, {'experimental': True, 'properties': {'remove': ['1d285cdb'], 'ledger': False}})
        self.assertFalse(next(x for x in g.read(back)['properties'] if x['id'] == '1d285cdb')['owned'])

    def test_call_only(self):
        spot = next(o['id'] for o in g.read(self.base)['spots'] if o['free'] and not o['experimental'])
        b, _ = g.apply(self.base, {'experimental': True, 'add': [{'model': fl.hexid(LAZER), 'slotModel': fl.hexid(BANSHEE), 'spot': spot}]})
        other = road_cars(1)[0]
        b, _ = g.apply(b, {'experimental': True, 'add': [{'model': fl.hexid(other), 'record': 'donor'}]})
        cars = {v['model']: v for v in g.read(b)['vehicles']}
        called, plain = cars[fl.hexid(LAZER)], cars[fl.hexid(other)]
        self.assertEqual((called['callOnly'], called['slotModel'], called['modEdit'], called['modWhy']), (True, 'Banshee', False, 'layout'))
        self.assertFalse(plain['callOnly'])


@unittest.skipUnless(os.path.exists(EDITED), 'the edited corpus save is not on this machine')
class EditedSave(unittest.TestCase):
    def test_it_reads_as_not_in_game_and_can_go(self):
        with open(EDITED, 'rb') as fh:
            b = fh.read()
        r = g.read(b)
        props = {p['id']: p for p in r['properties']}
        ocean = props['1d285cdb']
        self.assertTrue(ocean['owned'])
        self.assertFalse(ocean['inGame'])
        self.assertEqual(ocean['removal']['origin'], 'given')
        self.assertTrue(props['72254fb4']['owned'])
        self.assertEqual(props['72254fb4']['label'], 'Thompson Court Garage')
        self.assertTrue(all(s['notInGame'] for s in r['spots'] if s['property'] == '1d285cdb'))
        self.assertTrue(any(s['property'] == '1d285cdb' for s in r['spots']))
        out, _ = g.apply(b, {'experimental': True, 'properties': {'remove': ['1d285cdb']}})
        self.assertFalse(next(p for p in g.read(out)['properties'] if p['id'] == '1d285cdb')['owned'])
        g._view(fl.Save(out).text(money.SEC_INV))


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };
const esc = s => String(s), T = s => s, ic = n => `<i ${n}>`, riskTag = () => '', nf = {format: n => String(n)};
const gaPropText = p => p.id, gaMoveSim = () => ({ok: [], final: new Map()}), gaPspecClean = () => {}, gaNeedsExp = () => false;
const gaSirenOk = () => null, gaOwnerOk = () => '', gaPspecSends = () => false, gaTrunkOut = t => t, gaCondOk = () => false;
const gaExpOn = () => true, gaUpCount = () => 0, mmFlatAdd = () => null, gaAddMods = a => a.mods, PM_BADGE = '';
const PROPS = new Map([['1d285cdb', {id: '1d285cdb', kind: 'garage', owned: true, inGame: false}],
  ['72254fb4', {id: '72254fb4', kind: 'garage', owned: true, inGame: true}]]);
const MODELS = new Map([['aaaaaaaa', {model: 'aaaaaaaa', label: 'Emerus'}]]);
const gaIndex = () => ({props: PROPS, byId: MODELS, standouts: new Map()});
const gaStandout = () => null;
const S = {garage: {}, ga: {}, slot: 'f'};
let DRAFT;
const gaDraft = () => DRAFT, slotOf = () => ({file: 'f'});
const spot = (id, garage, free) => { const [property, b] = id.split(':'); return {id, property, garage, ambient: false, index: Number(b), free}; };
// the Ocean Beach garage comes first in the save's order, as it can (a give lands after the story's garages, but a
// GUID order can put it anywhere): a car without a spot still goes to Thompson Court
const SPOTS = [spot('1d285cdb:0', 'garage_02', true), spot('1d285cdb:1', 'garage_02', true), spot('72254fb4:0', 'garage_02', true), spot('72254fb4:1', 'garage_02', true)];
S.garage.f = {maxVehicles: 40, vehicles: [], spots: SPOTS};
eval((line('  const GA_EXP =') + line('  const GA_PRIO =') + line('  const gaCap =') + line('  const gaSpotOrder =') + line('  const gaStandoutGarage =')
  + line('  const gaKey =') + line('  const gaPut =') + line('  const gaCount =') + line('  const gaCanAdd =') + line('  const gaRepMode =') + line('  const gaListCan =')
  + line('  const GA_MOVED_NOTE =') + grab('gaPlan') + grab('gaTidy')).replace(/^  const /gm, '  var '));
const fresh = () => ({add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, untag: {}, untrack: {}, trunks: {}, mods: {}, modsForce: {},
  swaps: {}, mm: {}, finish: {}, sirens: {}, owners: {}, shared: {}, moves: [], specs: {}, condition: {}, exp: false, seq: 0});
const out = {};
DRAFT = fresh();
gaPut(DRAFT, {model: 'aaaaaaaa', record: 'donor'});
gaTidy('f');
out.at = Object.values(DRAFT.add)[0].at;
out.free = gaPlan('f').free;
// Thompson Court full: no spot for a car without one, though the Ocean Beach garage has two free
S.garage.f.vehicles = [{key: 'k1', model: 'aaaaaaaa', spotId: '72254fb4:0', where: 'garage'}, {key: 'k2', model: 'aaaaaaaa', spotId: '72254fb4:1', where: 'garage'}];
DRAFT = fresh();
out.fullFirst = gaPlan('f').firstFree(false);

// the Studio and the Mod shop: a ScooterBrothers call says so, any other layout keeps its words
eval(take('  const ST_NO_WRITE =', '  // the plate: the Garage').replace(/^  const /gm, '  var '));
out.called = stWhy({kind: 'car', v: {modEdit: false, modWhy: 'layout', callOnly: true}}, false);
out.layout = stWhy({kind: 'car', v: {modEdit: false, modWhy: 'layout'}}, false);

// the note under a call left off, and the question before taking a call off
eval(take('  const gaCallOk', '  // the cars picked to add').replace(/^  const /gm, '  var '));
const X = {models: [...MODELS.values(), {model: 'b39b0ae6', label: 'P-996 LAZER', callable: true}], standouts: new Map()};
X.byId = new Map(X.models.map(m => [m.model, m]));
out.callOff = gaCallWarn('f', X, {uid: 1, model: 'b39b0ae6'});
out.ask = GA_CALL_OFF_ASK;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_first_free_spot_skips_it(self):
        self.assertEqual(self.out['at'], '72254fb4:1')          # garage_02 fills from spot 2, as the game parks
        self.assertEqual(self.out['free'], 1)                   # Thompson Court's other spot; the Ocean Beach garage's aren't counted
        self.assertIsNone(self.out['fullFirst'])

    def test_called_vehicle_says_why(self):
        why, fix = self.out['called']
        self.assertIn('parked as a ScooterBrothers call', why)
        self.assertIn('players report the game then removes it when the save loads', why)
        self.assertIn('won’t be written', fix)
        self.assertIn('doesn’t look the way Save Garage expects', self.out['layout'][0])

    def test_call_off_warns_and_asks(self):
        self.assertIn('Players report the game removes such a vehicle when the save loads', self.out['callOff'])
        self.assertIn('Untick Call it with ScooterBrothers anyway?', self.out['ask'])

    def test_wiring(self):
        src = UI.read_text(encoding='utf-8')
        self.assertIn("!confirm(T(GA_CALL_OFF_ASK))) { el.checked = true; return; }", src)
        self.assertIn('GA_NOT_IN_GAME_TAG', src)
        self.assertIn('ga3Problem(esc(T(GA_NOT_IN_GAME)), esc(T(GA_NOT_IN_GAME_FIX))', src)


if __name__ == '__main__':
    unittest.main()
