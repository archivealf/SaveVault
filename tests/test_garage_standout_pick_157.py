# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Discord (ohb2503, 1.56.0, #general and the forum post "Changing garage in standout vehicles"): in Garage > Edition &
Special > Standout vehicles, choosing a garage other than the first one "bounces back", so a standout can't be put in
another garage.

Not reproduced on 1.56.0 or 1.57.0: run in Chromium on the owner's SARC0005 (two standard garages with a free spot) and
on the same save with three more standard garages given, every garage in the Garage list above the cards and every spot
in a picked standout's Spot list stayed chosen (with the mouse's change and with the arrow keys), before and after Save
edits, and the edited save had the standout in the spot chosen. These tests keep it so:

  * the page (the real gaPlan, gaTidy, onGarage, gaSpotSelect and gaStandouts under Node, on a save with two standard
    garages, a safehouse and an edition garage): the Garage list keeps a garage other than the first, with that
    garage's free spot under Spot; a picked standout moved to the other garage's spot stays a pick there (one pick, its
    Spot list showing the new spot, the old spot free again), and the edit sent to garage.py names the new spot; its
    Spot list offers only indoor spots of standard garages;
  * the engine: a standout added into either standard garage's spot of a synthetic save is written into that spot.
"""
import json
import shutil
import unittest
from pathlib import Path

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
import test_garage_standout as ts

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'

NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };
const esc = s => String(s), T = s => s, ic = () => '', riskTag = () => '', nf = {format: n => String(n)};
const gaStandoutCards = (s, p, q, can) => `<cards can="${can}">`, gaConfigLooks = () => '', gaGameStandouts = () => '';
const gaCalledStandouts = () => '', gaMissionLooks = () => '', gaPropText = p => p.id;
const gaMoveSim = () => ({ok: [], final: new Map()}), gaPspecClean = () => {}, gaNeedsExp = () => true;
const gaSirenOk = () => null, gaOwnerOk = x => (x === 'jason' || x === 'lucia' ? x : ''), gaPspecSends = () => false, gaTrunkOut = t => t, gaCondOk = () => false;
let RENDERS = 0;
const gaRender = () => { RENDERS++; };
const gaExpOn = () => true, gaVehicles = () => 10;
const PROPS = new Map([['72254fb4', {id: '72254fb4', kind: 'garage', owned: true}], ['bb1c2bf6', {id: 'bb1c2bf6', kind: 'garage', owned: true}],
  ['01c675fb', {id: '01c675fb', kind: 'safehouse', owned: true}], ['3a65e599', {id: '3a65e599', kind: 'edition', owned: true}]]);
const SO = {model: 'd3be5f0c', preset: '9cf77514', name: 'Standout'};
const gaIndex = () => ({props: PROPS, byId: new Map(), standouts: new Map([[SO.model + ':' + SO.preset, SO]])});
const gaStandout = (X, a) => a.standout && X.standouts.get(a.model + ':' + a.standout);
const S = {garage: {}, ga: {}, slot: 'f'};
let DRAFT;
const gaDraft = () => DRAFT, slotOf = () => ({file: 'f'});
const spot = (id, garage, free) => { const [property, a, b] = id.split(':'); return {id, property, garage, ambient: a === 'ambient', index: Number(b ?? a), free}; };
// two standard garages with two free spots each, a safehouse with a free spot and parking, an edition garage
S.garage.f = {maxVehicles: 40, vehicles: [], spots: [spot('72254fb4:0', 'garage_02', true), spot('72254fb4:1', 'garage_02', true),
  spot('bb1c2bf6:0', 'garage_02', true), spot('bb1c2bf6:1', 'garage_02', true), spot('01c675fb:0', 'garage_03', true),
  spot('01c675fb:ambient:0', 'garage_03', true), spot('3a65e599:0', 'garage_01', true)]};
eval(line('  const GA_PRIO =') + line('  const gaCap =') + line('  const gaSpotOrder =') + line('  const gaStandoutGarage =')
  + line('  const gaKey =') + line('  const gaPut =') + line('  const gaCount =') + take('  const ga3Problem =', '  const ga3ExpBtn') + line('  const ga3ExpBtn =')
  + grab('gaPlan') + grab('gaTidy') + grab('gaStandoutRoom') + grab('gaStandoutMakeRoom') + take('  const GA_SO_WHY =', '  function gaStandoutWhy(')
  + grab('gaStandoutWhy') + grab('gaPoliceStandoutNote') + grab('gaStandouts') + grab('gaSpotSelect') + grab('onGarage') + grab('gaEdit') + `
const gaUpCount = () => 0, gaPickList = () => '';
const fresh = () => ({add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, untag: {}, untrack: {}, trunks: {}, mods: {}, modsForce: {},
  swaps: {}, mm: {}, finish: {}, sirens: {}, owners: {}, shared: {}, moves: [], specs: {}, condition: {}, exp: true, seq: 0});
const out = {};
const s = {file: 'f'};
const cut = (html, id) => { const i = html.indexOf('<select id="' + id + '"'); return i < 0 ? '' : html.slice(i, html.indexOf('</select>', i)); };
const sel = html => cut(html, 'ga-standout-garage'), sel2 = html => cut(html, 'ga-standout-spot');

// the Garage list above the cards: the second garage picked, as the change listener stores it, stays picked
DRAFT = fresh();
out.first = sel(gaStandouts(s, gaPlan('f')));
S.ga.standoutGarage = 'bb1c2bf6'; S.ga.standoutSpot = '';
let html = gaStandouts(s, gaPlan('f'));
out.picked = sel(html); out.pickedSpot = sel2(html);
S.ga.standoutSpot = 'bb1c2bf6:1';
out.pickedSpot2 = sel2(gaStandouts(s, gaPlan('f')));
out.listener = src.includes("if (el.id === 'ga-standout-garage') { S.ga.standoutGarage = el.value; S.ga.standoutSpot = ''; gaRender(); return; }");

// a standout picked into the first garage, then moved to the second garage with its Spot list (onGarage, data-ga-spot)
DRAFT = fresh(); S.ga.standoutGarage = ''; S.ga.standoutSpot = '';
gaPut(DRAFT, {model: SO.model, standout: SO.preset, spot: '72254fb4:0', record: 'donor'});
out.opts = [...gaSpotSelect('f', gaPlan('f'), 's:72254fb4:0', DRAFT.add['s:72254fb4:0']).matchAll(/<option value="([^"]*)"/g)].map(m => m[1]);
RENDERS = 0;
onGarage({dataset: {gaSpot: 's:72254fb4:0'}, value: 'bb1c2bf6:1'});
out.keys = Object.keys(DRAFT.add);
out.renders = RENDERS;
const plan = gaPlan('f');
out.bad = plan.bad;
out.at = plan.spots.get('bb1c2bf6:1').car?.key || null;
out.oldFree = !plan.spots.get('72254fb4:0').car;
const moved = DRAFT.add['s:bb1c2bf6:1'];
out.select = moved ? gaSpotSelect('f', plan, 's:bb1c2bf6:1', moved) : '';
out.edit = gaEdit(DRAFT).add;
// and back to the first garage's other spot
if (moved) onGarage({dataset: {gaSpot: 's:bb1c2bf6:1'}, value: '72254fb4:1'});
out.keys2 = Object.keys(DRAFT.add);
console.log(JSON.stringify(out));
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class StandoutGaragePick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_the_garage_list_keeps_another_garage(self):
        o = self.out
        self.assertIn('<option value="72254fb4" selected>', o['first'])
        self.assertIn('<option value="bb1c2bf6" selected>', o['picked'])
        self.assertNotIn('<option value="72254fb4" selected>', o['picked'])
        self.assertIn('<option value="bb1c2bf6:0" selected>', o['pickedSpot'])        # that garage's first free spot
        self.assertIn('<option value="bb1c2bf6:1" selected>', o['pickedSpot2'])
        self.assertTrue(o['listener'])                     # the change is stored before the page is drawn again

    def test_only_standard_garages_are_offered(self):
        self.assertEqual(self.out['opts'], ['72254fb4:0', '72254fb4:1', 'bb1c2bf6:0', 'bb1c2bf6:1'])

    def test_a_picked_standout_moves_to_another_garage(self):
        o = self.out
        self.assertEqual(o['keys'], ['s:bb1c2bf6:1'])
        self.assertEqual(o['renders'], 1)
        self.assertEqual(o['bad'], [])
        self.assertEqual(o['at'], 's:bb1c2bf6:1')
        self.assertTrue(o['oldFree'])
        self.assertIn('<option value="bb1c2bf6:1" selected>', o['select'])
        self.assertEqual(o['edit'], [{'model': 'd3be5f0c', 'spot': 'bb1c2bf6:1', 'record': 'donor', 'standout': '9cf77514'}])
        self.assertEqual(o['keys2'], ['s:72254fb4:1'])


class EngineWritesTheSpotChosen(unittest.TestCase):
    """garage.py puts a standout in the spot the edit names, in either standard garage."""

    def test_each_standard_garage(self):
        t = ts.Standout('test_captures')
        t.setUp()
        G = g.read(t.base)
        props = {p['id']: p for p in G['properties']}
        spots = [o['id'] for o in G['spots'] if o['free'] and not o['ambient'] and props[o['property']]['kind'] == 'garage']
        self.assertGreaterEqual(len({o.split(':')[0] for o in spots}), 2)
        for spot in spots:
            with self.subTest(spot=spot):
                pick = dict(t.pick(*ts.GOLD), spot=spot, record='donor')
                out, _ = g.apply(t.base, {'experimental': True, 'add': [pick]})
                cars = [v for v in g.read(out)['vehicles'] if v.get('spotId') == spot]
                self.assertEqual([v['model'] for v in cars], [fl.hexid(ts.GOLD[0])])


if __name__ == '__main__':
    unittest.main()
