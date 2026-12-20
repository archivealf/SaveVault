# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #186 again (PMTEA42, 1.55.0, PS5): Edition & Special still said "No free spot in a standard garage you own"
while Your garages showed Port Gellhorn Station Garage "1 of 1 free" and the Billionaire penthouse "3 of 6 free".

The reporter's screenshots (8 Dec 2026, nothing picked): the eleven standard garages Full, Crosstown Garage Full, the
one free indoor spot in Port Gellhorn Station Garage, the Vintage Vice City Pack's edition garage (garagedata 6b73f22b,
where the game delivers the '55 Stanier), and the penthouse's free spots in its parking. So the refusal was right (a
standout goes only in an indoor spot of a standard garage), but nothing on the page said that Port Gellhorn Station
Garage is an edition garage, and the note named no garage. The same layout is in the owner's 24 Nov 2026 backup
(SARC0000: 6b73f22b free, no standard garage spot).

  * the page (gaStandouts under Node, on the reporter's layout): the note names each garage with room and why a standout
    can't go there; the Garage list says no standard garage has a free spot; a standard garage with room: no note;
  * the engine: a standout's bad_spot names the garage and the reason as its detail (an edition garage, parking, a
    garage given in the same edit), on a synthetic save and on the backup.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import test_garage_standout as ts
import test_garage_tracker as tt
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
const gaCalledStandouts = () => '', gaMissionLooks = () => '', gaMoveSim = () => ({final: []}), gaTidy = () => {};
const gaExpOn = () => true, gaVehicles = () => 21;
let DRAFT = {add: {}, give: {}, exp: true, seq: 0};
const gaDraft = () => DRAFT;
const STD = {'d11302f8': '7th Ave Garage', '846ae545': 'Persistence Road Garage', '3ce76600': 'Mitchel Auto Center', '72254fb4': '',
  '4035403b': 'Vela Rota Drive Garage', '4b6dc92f': '', '7223969a': 'Wyatt Motors', '1d2920c4': 'Bonita Court Garage',
  '25797657': 'Atlantic Court Garage', 'ba1ca319': '', 'bb1c2bf6': 'Stockyard garage'};
const PROPS = new Map([...Object.entries(STD).map(([id, label]) => [id, {id, kind: 'garage', label: label || `Garage ${id}`, owned: true}]),
  ['01c675fb', {id: '01c675fb', kind: 'safehouse', label: 'Billionaire penthouse', owned: true}],
  ['6b73f22b', {id: '6b73f22b', kind: 'edition', label: 'Port Gellhorn Station Garage', owned: true}],
  ['a5e222d4', {id: 'a5e222d4', kind: 'edition', label: 'Crosstown Garage (GTA+: "Caledonia Boulevard Garage")', owned: true}],
  ['1d285cdb', {id: '1d285cdb', kind: 'garage', label: 'Ocean Beach garage', owned: false, garages: [{garage: 'garage_01', ambient: false}]}]]);
const gaIndex = () => ({props: PROPS, standouts: new Map([['m:p', {model: 'm', preset: 'p'}]])});
const S = {garage: {}, ga: {}};
eval(line('  const GA_PRIO =') + line('  const gaCap =') + line('  const gaSpotOrder =') + line('  const gaStandoutGarage =')
  + take('  const ga3Problem =', '  const ga3ExpBtn') + line('  const ga3ExpBtn =') + grab('gaPropName') + line('  const gaPropText =')
  + grab('gaPlan') + grab('gaStandoutRoom') + take('  const GA_SO_WHY =', '  function gaStandoutWhy(') + grab('gaStandoutWhy') + grab('gaPoliceStandoutNote') + grab('gaStandouts') + `
const spot = (id, garage, free) => { const [property, a, b] = id.split(':'); return {id, property, garage, ambient: a === 'ambient', index: Number(b ?? a), free}; };
// the reporter's garages (8 Dec 2026): every standard garage full, Crosstown full, Port Gellhorn Station Garage's one
// spot free, the penthouse's indoor garage full and three of its parking spots free
const SPOTS = (std = false) => [...Object.keys(STD).map(id => spot(id + ':0', 'garage_01', std && id === '4035403b')),
  spot('a5e222d4:0', 'garage_01', false), spot('6b73f22b:0', 'garage_01', true),
  ...[0, 1, 2].map(k => spot('01c675fb:' + k, 'garage_03', false)), ...[0, 1, 2].map(k => spot('01c675fb:ambient:' + k, 'garage_03', true))];
const s = {file: 'f'}, out = {};
S.garage.f = {spots: SPOTS(), maxVehicles: 40};
let plan = gaPlan('f');
out.reporter = gaStandouts(s, plan);
out.free = plan.free;
// a garage given in this edit, with Port Gellhorn's spot taken: it is named as given in this edit
S.garage.f = {spots: SPOTS().map(o => o.id === '6b73f22b:0' ? {...o, free: false} : o), maxVehicles: 40};
DRAFT = {add: {}, give: {'1d285cdb': true}, exp: true, seq: 0};
out.given = gaStandouts(s, gaPlan('f'));
DRAFT = {add: {}, give: {}, exp: true, seq: 0};
// a standard garage with room (Vela Rota Drive Garage): no note, and the list offers it
S.garage.f = {spots: SPOTS(true), maxVehicles: 40};
out.fine = gaStandouts(s, gaPlan('f'));
console.log(JSON.stringify(out));
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_reporter_layout_names_each_garage_and_why(self):
        html = self.out['reporter']
        self.assertEqual(self.out['free'], 1)                       # "Free spots 1, 17 of 18 used", as the screenshot
        self.assertIn('No free spot in a standard garage you own.', html)
        self.assertIn('<li>Port Gellhorn Station Garage has a free spot, but it’s an edition garage.</li>', html)
        self.assertIn('<li>Billionaire penthouse has 3 free spots, but they’re in the parking outside, not inside the garage.</li>', html)
        self.assertNotIn('Crosstown', html)                         # full: not named
        self.assertNotIn('Vela Rota', html)
        self.assertIn('No standard garage with a free spot', html)
        self.assertIn('can="false"', html)

    def test_garage_given_in_this_edit(self):
        html = self.out['given']
        self.assertIn('<li>Ocean Beach garage has a free spot, but it’s given in this edit, and a standout goes only in a garage the save already owns.</li>', html)
        self.assertNotIn('Port Gellhorn', html)

    def test_standard_garage_with_room_has_no_note(self):
        html = self.out['fine']
        self.assertNotIn('ga3-problem', html)
        self.assertIn('<option value="4035403b" selected>Vela Rota Drive Garage</option>', html)
        self.assertIn('can="true"', html)

    def test_your_garages_cards_say_the_kind(self):
        js = UI.read_text('utf-8')
        body = js[js.index('  function gaGarages('):]
        body = body[:body.index('\n  }\n')]
        self.assertIn('GA_KIND[grp.head.kind]', body)
        self.assertIn('sub + kind', body)


class Engine(unittest.TestCase):
    setUp = ts.Standout.setUp
    pick = ts.Standout.pick

    def refusal(self, save, choice):
        with self.assertRaisesRegex(fl.FeatureError, '^bad_spot$') as cm:
            g.apply(save, choice)
        return getattr(cm.exception, 'detail', '')

    def test_edition_garage_named(self):
        opts = {'experimental': True}
        owned, _ = g.apply(self.base, dict(opts, properties={'give': ['6b73f22b']}))
        self.assertEqual(self.refusal(owned, dict(opts, add=[dict(self.pick(*ts.GOLD), spot='6b73f22b:0')])),
                         "Port Gellhorn Station Garage can't take a standout: it's an edition garage. "
                         'A standout goes only in an indoor spot of a standard garage you own.')

    def test_given_in_the_same_edit_named(self):
        ordinary = next(p for p in self.garage['properties'] if p['kind'] == 'garage' and not p['owned'] and p['label'] == 'Ocean Beach garage')
        detail = self.refusal(self.base, {'experimental': True, 'properties': {'give': [ordinary['id']], 'giveStory': [ordinary['id']]},
                                          'add': [dict(self.pick(*ts.GOLD), spot=ordinary['id'] + ':0')]})
        self.assertTrue(detail.startswith("Ocean Beach garage can't take a standout: it's given in this edit"), detail)

    def test_parking_named(self):
        detail = self.refusal(self.base, {'experimental': True, 'add': [dict(self.pick(*ts.GOLD), spot='82398b06:ambient:0')]})
        self.assertTrue(detail.startswith("Shore Court Garage can't take a standout: it's a spot in the parking outside"), detail)

    @unittest.skipUnless(tt.HAVE_BACKUP, 'the owner\'s 24 Nov 2026 backup is not on this machine')
    def test_backup_with_the_reporters_layout(self):
        save = tt.backup(0)
        r = g.read(save)
        kinds = {p['id']: p['kind'] for p in r['properties']}
        free = [o['id'] for o in r['spots'] if o['free'] and not o['ambient']]
        self.assertEqual(free, ['6b73f22b:0'])                      # no standard garage spot: only the edition garage's
        self.assertEqual(kinds['6b73f22b'], 'edition')
        detail = self.refusal(save, {'experimental': True, 'add': [dict(self.pick(*ts.GOLD), spot='6b73f22b:0')]})
        self.assertTrue(detail.startswith("Port Gellhorn Station Garage can't take a standout: it's an edition garage."), detail)


if __name__ == '__main__':
    unittest.main()
