# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The standouts and looks added in 1.55.0 (garagevariants.py, tools/gen_garagevariants.py; EXPERIMENTAL, NOT TESTED ON
A PS5), each round-tripped with read-back on a synthetic garage save and on a real one:

  * the Tormentor, Chrome and Azalea Street Blazers, standouts of the Street Blazer (blazer4);
  * the 16 aircraft standouts, added only called with ScooterBrothers in a road car's slot (garage.py STANDOUT VEHICLES
    CALLED WITH SCOOTERBROTHERS): the call's row (the road car's ItemId, preset 0) over the recipe's record;
  * the game's mission versions as looks of their base model (the rally Sugoi, the '70 Reclaimer Tow, ...), never with
    the version's own model hash (the GTA+ Elegy's shape, GitHub #85).
"""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import unittest

import synth
import featurelib as fl
import garage as g
import garagevariants as gvar
import money
import standout
from money import joaat as J
from test_garage_upgrades import _make_garage_save
from test_garage_rebuild import REAL
from test_vehicles_all_discovered import veh_save
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
M32 = 0xffffffff
BLAZER = J('blazer4')
BLAZERS = {0x1c34e01f: 'Tormentor Street Blazer', 0x8bcd6c57: 'Chrome Street Blazer', 0xc7b68315: 'Azalea Street Blazer'}
SHAMAL, LOVE_FIST = J('shamal'), 0xfa2f8c2f
SEASPARROW, BOGSKIMMER = J('seasparrow'), 0x67ad1c63
MALLARD, BLACK_DRAGON = J('mallard'), 0xbce463cc
BANSHEE = 0xc1e908d2
SUGOI, RALLY = J('sugoi'), 0x5b653ef6
RECLAIMER, TOW = J('reclaimerclassic'), 0x6e7590fc
CALLED_NAMES = {'Love Fist Shamal', 'Cellerica Shamal', 'Lacewing Maverick', 'Black Dragon Maverick', 'Black Dragon Mallard',
                'Silver Bullet Mallard', "Kyle's Mallard", 'Blazing Mallard', 'Stolen Valor 300-H', 'Pussycat Mammatus',
                'Meteor Duster', 'Dragonfly Volatus', 'Atlantic Volatus', 'Booty Bang Nimbus', 'Bogskimmer Sea Sparrow',
                'Avalanche Supervolito'}
TRACKERS = set(g.TRACKER_WORDS) | set(g.CALLED_TRACKER_WORDS) | standout.TRACKER_PARTS | {0x41c9fac3}


def mission_key(base, variant, n):
    return J('%s_mission_%08x_config_%d' % (base, variant, n))


def record_of(b, key):
    recs = fl.payload(fl.Save(b).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    hit = [r for r in recs if r[g.K_REC_ID] & M32 == key]
    return g._record_raw(hit[0]) if len(hit) == 1 else None


class TheData(unittest.TestCase):
    def test_street_blazers(self):
        for preset, name in BLAZERS.items():
            r = gvar.STANDOUTS[BLAZER, preset]
            self.assertEqual((r['name'], r['spec'], r['item'], r['saved_preset']),
                             (name, J('blazer4_base_spec'), g.MODELS[BLAZER]['item'], preset))
            self.assertEqual(standout.kind(BLAZER, preset), 'game')
            self.assertFalse(standout.called(BLAZER, preset))
            g._standout_build(BLAZER, preset, r)
        self.assertEqual({gvar.CONFIG[BLAZER, p] for p in BLAZERS}, {21, 22, 23})
        self.assertFalse(any(mh == 0x01ae51fc for mh, _ in standout.ALL))        # the recipes' model, no vehicle data

    def test_called(self):
        self.assertEqual({r['name'] for r in gvar.CALLED.values()}, CALLED_NAMES)
        for (mh, preset), r in gvar.CALLED.items():
            self.assertIn(mh, g.CALLABLE)
            self.assertIn(mh, g.AIRCRAFT)
            self.assertEqual((r['spec'], r['item'], r['saved_preset']), (J(g.MODELS[mh]['name'] + '_base_spec'), g.MODELS[mh]['item'], 0))
            self.assertFalse(TRACKERS.intersection(r['parts']))
            self.assertEqual(r['children'], tuple(g._vehicle_child_rows(mh)))
            self.assertEqual(r['checksum'], standout.checksum(mh, preset, r))
            self.assertEqual(standout.kind(mh, preset), 'called')
            self.assertTrue(standout.called(mh, preset))
            self.assertIsNotNone(gvar.CONFIG[mh, preset])
            self.assertIn('ScooterBrothers', gvar.NOTE[mh, preset])
            self.assertEqual(g._standout_build(mh, preset, r)['preset'], 0)
        self.assertFalse(set(gvar.CALLED) & set(gvar.STANDOUTS))

    def test_mission(self):
        self.assertEqual(len(gvar.MISSION), 19)
        variants = {0x5b653ef6, 0x0d84c659, 0x85e85c24, 0x6e7590fc, 0x74b7bc25, 0xee6d0531, 0x88790415, 0x42bd8f69,
                    0xb0fa08f4, 0xdd9ae4f2}
        self.assertEqual(set(gvar.MODEL3D.values()), variants)
        for (mh, key), r in gvar.MISSION.items():
            m, v = g.MODELS[mh], gvar.MODEL3D[mh, key]
            self.assertNotIn(mh, variants)                                         # never the version's own model
            self.assertFalse((g.MODELS.get(v) or {}).get('name'))                 # no vehicle data of its own
            self.assertEqual(key, mission_key(m['name'], v, gvar.CONFIG[mh, key]))
            self.assertEqual((r['spec'], r['item'], r['saved_preset']), (J(m['name'] + '_base_spec'), m['item'], 0))
            self.assertFalse(TRACKERS.intersection(r['parts']))
            self.assertEqual(r['checksum'], standout.checksum(mh, key, r))
            self.assertEqual(standout.kind(mh, key), 'mission')
            self.assertEqual(standout.mission(mh, key), (v, gvar.DROPPED[mh, key]))
            self.assertNotIn(m['class'], ('Aircraft', 'Watercraft', 'Trains', 'Trailers', 'Unclassified', 'Industrial', 'Trucks'))
            g._standout_build(mh, key, r)
        self.assertNotIn(0x88093e1b, gvar.MODEL3D.values())                        # the GTA+ Elegy (#85)
        self.assertEqual(sum(1 for (mh, _) in gvar.MISSION if mh == SUGOI), 4)
        self.assertEqual(sum(1 for (mh, k) in gvar.MISSION if gvar.MODEL3D[mh, k] == TOW), 5)
        self.assertEqual(gvar.MISSION[SUGOI, mission_key('sugoi', RALLY, 0)]['name'], 'Sugoi rally (mission version, config 0)')
        self.assertEqual(gvar.MISSION[RECLAIMER, mission_key('reclaimerclassic', TOW, 0)]['name'], "'70 Reclaimer Tow (config 0)")
        self.assertIn('Speedy Boomazoom (mission version, config 0)', {r['name'] for r in gvar.MISSION.values()})
        self.assertEqual(len(standout.BY_PRESET), len(standout.ALL))
        self.assertEqual(len(standout.ALL), len(standout.RECIPES) + len(standout.CONFIG_LOOKS) + len(gvar.STANDOUTS)
                         + len(gvar.CALLED) + len(gvar.MISSION))

    def test_generator_is_in_step(self):
        # the development machine's copies (neither is in the repository)
        vj = Path('/home/helm/sandbox/gamefiles/out/vehicles/vehicles/vehicles.json')
        rj = Path('/home/helm/projects/gta-6-save/twistit-Handoff-main/gta-vi-standout-native-269-recipes-2026-11-24.json')
        if not (vj.exists() and rj.exists()):
            self.skipTest('the game data and the recipes are not on this machine')
        res = subprocess.run(['python3', '-I', str(ROOT / 'tools' / 'gen_garagevariants.py'), str(vj), str(rj), '--check'],
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class Mixin:
    def added(self, out, before):
        """(the read() car, its record bytes, its inventory row, its child rows); every other car as before."""
        r = g.read(out)
        new = [c for c in r['vehicles'] if c['guid'] not in before]
        self.assertEqual(len(new), 1)
        car = new[0]
        old = g.read(self.base)
        sig = lambda rr: sorted((v['key'], v['model'], v.get('spotId'), v['plate']) for v in rr['vehicles'] if v['guid'] in before)
        self.assertEqual(sig(r), sig(old))
        v = g._view(fl.Save(out).text(money.SEC_INV))
        row, = [x for x in v['vehicles'] if '%016x' % (x['guid'] & g.M64) == car['guid']]
        return car, record_of(out, int(car['key'], 16)), row, tuple((k['item'], k['slot'], k['eq']) for k in v['kids'].get(row['guid'], ()))

    def add(self, mh, key, **extra):
        choice = {'experimental': True, 'add': [dict({'model': fl.hexid(mh), 'standout': fl.hexid(key), 'spot': self.spot, 'record': 'donor'}, **extra)]}
        # without Experimental: experimental_only, or model_not_garageable for an aircraft (as for any call)
        with self.assertRaisesRegex(fl.FeatureError, '^(experimental_only|model_not_garageable)$'):
            g.apply(self.base, dict(choice, experimental=False))
        before = {c['guid'] for c in g.read(self.base)['vehicles']}
        out, log = g.apply(self.base, choice)
        car, raw, row, kids = self.added(out, before)
        rec = standout.recipe(mh, key)
        self.assertEqual(struct.unpack_from('<II', raw, 16), (rec['spec'], mh))
        self.assertEqual(g.record_words(raw), rec['parts'])
        self.assertFalse(TRACKERS.intersection(g.record_words(raw)))
        self.assertEqual(row['cols'][g.V_PRESET] & M32, rec['saved_preset'])
        self.assertEqual(row['cols'][g.V_BITS], g.PARKED_BITS)
        self.assertEqual(kids, tuple(c for c in rec['children'] if c[0] not in g.TRACKER_ITEMS))
        self.assertEqual(car['model'], fl.hexid(mh))
        self.assertIsNone(car['trackerKind'])
        line, = [e for e in log if e.get('step') == 'vehicle']
        self.assertTrue(line['experimental'])
        self.assertEqual(line['standout'], fl.hexid(key))
        self.assertIn(rec['name'], line['label'])
        self.assertEqual(g.apply(out, choice), (out, []))                          # the same again changes nothing
        return out, car, row, line

    def test_street_blazer(self):
        for preset in BLAZERS:
            out, car, row, line = self.add(BLAZER, preset)
            self.assertEqual(row['item'], g.MODELS[BLAZER]['item'])
            self.assertEqual(row['cols'][g.V_PRESET] & M32, preset)

    def test_called_standout(self):
        out, car, row, line = self.add(SHAMAL, LOVE_FIST, slotModel=fl.hexid(BANSHEE))
        self.assertEqual(row['item'], g.MODELS[BANSHEE]['item'])                   # the road car's ItemId, as any call
        self.assertEqual(row['cols'][g.V_PRESET] & M32, 0)
        self.assertEqual((car['modded'], car['slotModel'], car['label']), (True, 'Banshee', g.model_label(SHAMAL)))
        self.assertIn('Love Fist Shamal (called with ScooterBrothers as Banshee)', line['label'])
        self.assertEqual((line['slotModel'], line['armed']), (fl.hexid(BANSHEE), False))
        # another called standout into that spot is a different car
        with self.assertRaisesRegex(fl.FeatureError, '^spot_taken$'):
            g.apply(out, {'experimental': True, 'add': [{'model': fl.hexid(MALLARD), 'standout': fl.hexid(BLACK_DRAGON),
                                                         'spot': self.spot, 'record': 'donor', 'slotModel': fl.hexid(BANSHEE)}]})
        # untrack finds no tracker word to take out
        self.assertEqual(g.apply(out, {'untrack': [car['key']]}), (out, []))

    def test_called_refusals(self):
        def refused(code, **a):
            pick = dict({'model': fl.hexid(SHAMAL), 'standout': fl.hexid(LOVE_FIST), 'spot': self.spot, 'record': 'donor',
                         'slotModel': fl.hexid(BANSHEE)}, **a)
            pick = {k: v for k, v in pick.items() if v is not None}
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.base, {'experimental': True, 'add': [pick]})
            self.assertEqual(str(e.exception), code)
        refused('standout_call_only', slotModel=None)                              # an aircraft standout goes in only as a call
        refused('bad_slot_model', slotModel=fl.hexid(J('bati')))                   # a bike's slot
        refused('bad_slot_model', slotModel=fl.hexid(SHAMAL))                      # not a road car
        refused('bad_request', model=fl.hexid(SEASPARROW), standout=fl.hexid(BOGSKIMMER), armed=True)   # its own parts
        refused('bad_spot', spot=None)                                             # a standout: a spot named explicitly
        refused('unknown_standout', standout=fl.hexid(BLACK_DRAGON))               # a Mallard's preset on the Shamal
        refused('bad_slot_model', model=fl.hexid(BLAZER), standout=fl.hexid(0x1c34e01f))   # a garage standout isn't called
        refused('bad_slot_model', model=fl.hexid(SUGOI), standout=fl.hexid(mission_key('sugoi', RALLY, 0)))

    def test_mission_looks(self):
        for mh, key in ((SUGOI, mission_key('sugoi', RALLY, 0)), (RECLAIMER, mission_key('reclaimerclassic', TOW, 0))):
            out, car, row, line = self.add(mh, key)
            raw = record_of(out, int(car['key'], 16))
            self.assertEqual(struct.unpack_from('<I', raw, 20)[0], mh)             # the base model, not the version's
            self.assertNotIn(struct.unpack_from('<I', raw, 20)[0], gvar.MODEL3D.values())
            self.assertEqual((row['item'], row['cols'][g.V_PRESET] & M32), (g.MODELS[mh]['item'], 0))
            self.assertFalse(car['modded'])

    def test_read(self):
        rows = {(int(x['model'], 16), int(x['preset'], 16)): x for x in g.read(self.base)['standouts']}
        x = rows[SHAMAL, LOVE_FIST]
        self.assertEqual((x['called'], x['game'], x['look'], x['mission'], x['name']), (True, False, False, None, 'Love Fist Shamal'))
        x = rows[SUGOI, mission_key('sugoi', RALLY, 0)]
        self.assertEqual((x['called'], x['game'], x['look'], x['mission'], x['dropped'], x['config']),
                         (False, False, False, fl.hexid(RALLY), gvar.DROPPED[SUGOI, mission_key('sugoi', RALLY, 0)], 0))
        x = rows[BLAZER, 0x1c34e01f]
        self.assertEqual((x['called'], x['game'], x['mission']), (False, True, None))
        self.assertEqual(sum(1 for x in rows.values() if x['called']), 16)
        self.assertEqual(sum(1 for x in rows.values() if x['mission']), 19)


class Synthetic(Mixin, unittest.TestCase):
    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        comp = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(e[0], d) for e, d in zip(comp.ents, comp.secs)])
        self.spot = next(o['id'] for o in g.read(self.base)['spots'] if o['free'] and not o['experimental'])


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class RealSave(Mixin, unittest.TestCase):
    def setUp(self):
        self.base = open(REAL, 'rb').read()
        r = g.read(self.base)
        kinds = {p['id']: p['kind'] for p in r['properties']}
        self.spot = next(o['id'] for o in r['spots'] if o['free'] and not o['experimental'] and kinds[o['property']] == 'garage')

    test_read = None


UI_SCRIPT = r'''
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const S = {drafts: {}, garage: {}};
const draftOf = file => (S.drafts[file] ||= {});
const esc = x => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = x => x;
const xboxUI = () => false, otherPlatform = p => !!p && p !== 'ps5';   // a PS5 save (the call notes, GA_CALL_PS5_ONLY)
const models = [{model: 'c1e908d2', label: 'Banshee', slotCar: true}, {model: '66666666', label: 'Comet', slotCar: true},
                {model: 'b79c1bf5', label: 'Shamal', callable: true}];
const standouts = new Map([['b79c1bf5:fa2f8c2f', {model: 'b79c1bf5', preset: 'fa2f8c2f', name: 'Love Fist Shamal', called: true}]]);
const gaIndex = () => ({models, byId: new Map(models.map(m => [m.model, m])), standouts});
const geModsOk = () => null, gaSirenOk = () => null, gaParsePlate = () => ({error: true}), gaPlateText = x => x;
eval(take('  const gaDraft =', '  // a plate as read()') + take('  const gaCallOk', '  // the cars picked to add') + `
  // a called standout keeps its road car's slot through an edit and back
  const edit = {experimental: true, add: [{model: 'b79c1bf5', spot: '00000040:0', record: 'donor', standout: 'fa2f8c2f', slotModel: 'c1e908d2'}]};
  const d = {};
  gaMerge(d, edit, true);
  assert.deepEqual(gaEdit(d.garage), edit);
  const a = {uid: 1, model: 'b79c1bf5', standout: 'fa2f8c2f', slotModel: '66666666'};
  const html = gaCallSlotOnly(gaIndex(), 's:x', a);
  assert.ok(html.includes('<option value="66666666" selected>Comet</option>') && html.includes('data-ga-call-slot="s:x"'));
  assert.ok(!html.includes('data-ga-call="') && !html.includes('data-ga-armed'));
  assert.ok(!gaArmedOk({byId: new Map([['b79c1bf5', {armed: true}]])}, a));          // a standout is never armed
  assert.ok(gaStandoutNotes(gaIndex(), a).includes('Call it outside in a wide open area, away from buildings.'));   // 1.56.0 wording
`);
// the cards of the 1.55.0 lists: an aircraft standout with its call warning, a mission look with its parts left out and
// its 3D view on the mission version's own model, each under its own heading and out of the DKSus17 list
{
  const nf = new Intl.NumberFormat('en-US'), ic = () => '', riskTag = r => `<span class="risk">${r}</span>`, gaClass = c => c;
  const gaPic = () => '<span class="pic"></span>', geBtn = () => '', m3d = [];
  const gaM3d = (m, config) => { m3d.push([m.model, config]); return ''; };
  const mods = [{model: 'b79c1bf5', label: 'Shamal', class: 'Aircraft'}, {model: '3adb9758', label: 'Sugoi', class: 'Sedans'}];
  const so = new Map([['b79c1bf5:fa2f8c2f', {model: 'b79c1bf5', preset: 'fa2f8c2f', name: 'Love Fist Shamal', called: true, mission: null, dropped: 0, config: 0}],
                      ['3adb9758:11111111', {model: '3adb9758', preset: '11111111', name: 'Sugoi rally (mission version, config 0)', called: false, mission: '5b653ef6', dropped: 1, config: 0}],
                      ['3adb9758:22222222', {model: '3adb9758', preset: '22222222', name: 'Sugoi rally (mission version, config 2)', called: false, mission: '5b653ef6', dropped: 2, config: 2}]]);
  const gaIndex = () => ({models: mods, byId: new Map(mods.map(m => [m.model, m])), standouts: so});
  const gaDraft = () => ({add: {}});
  const GA_CALL_NOTE = 'Call it outside in an open area.';
  const gaCallPs5Only = cls => `<p class="${cls}">PS5 only</p>`;              // as on an Xbox save
  const S = {garage: {f: {}}};
  eval(take('  // Standout Vehicles (garage.py STANDOUT VEHICLES', '  function gaStandouts(s, plan) {') + `
    const s = {file: 'f'};
    assert.ok(gaStandoutCards(s, null, '', true).includes('No vehicles match'));      // neither is a DKSus17 standout
    const air = gaCalledStandouts(s, '', true), mis = gaMissionLooks(s, '', true);
    assert.ok(air.includes('id="ga-called-standouts"') && air.includes('Aircraft standouts') && air.includes('Love Fist Shamal'));
    assert.ok(air.includes('Not tested on a PS5') && air.includes('Called with ScooterBrothers') && air.includes('Call it outside in an open area.'));
    assert.ok(air.includes('<p class="ga-card-note">PS5 only</p>') && !mis.includes('PS5 only'));   // the PS5-only note on a called card
    assert.ok(!air.includes('Sugoi'));
    assert.ok(mis.includes('id="ga-mission-looks"') && mis.includes('Mission versions') && mis.includes('Not tested on a PS5'));
    assert.ok(mis.includes('One of its parts is left out') && mis.includes('2 of its parts are left out'));
    assert.deepEqual(m3d.filter(x => x[0] === '5b653ef6'), [['5b653ef6', 0], ['5b653ef6', 2]]);
    assert.ok(!m3d.some(x => x[0] === '3adb9758'));                                    // never the base with the version's number
    assert.ok(gaMissionLooks(s, 'shamal', true).includes('No vehicles match'));
  `);
}
'''


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def test_called_standout_controls(self):
        result = nodescript.run(['node', '-e', UI_SCRIPT, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True,
                                timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ui_text_translated(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        en = ['Called with ScooterBrothers', 'Mission version', 'Aircraft standouts', 'Mission versions',
              'Experimental, not tested on a PS5.',
              'It is called the same way as the P-{0} LAZER that was tested, with the standout’s own parts and without a tracker.',
              '{0} of its parts are left out: only the mission version’s own model has them.',
              'One of its parts is left out: only the mission version’s own model has it.',
              'The game’s standout planes and helicopters, such as the Love Fist Shamal and the Black Dragon Maverick (from research by someasshole).',
              'No garage holds an aircraft, so each one goes into the spot picked above under a road car’s name and you call it with ScooterBrothers, the same way as the P-{0} LAZER that was tested.',
              'Each comes with its own parts and without a tracker.',
              'Versions of cars the game builds for its missions, such as the rally Sugoi, two Bison 3800s and the ’{0} Reclaimer Tow.',
              'Each one is added as a look of its ordinary car, with the parts the game uses for it, without a tracker, into a free spot of a garage you already own.',
              'Parts that only the mission version’s own model has are left out, so some may look a little different.',
              'An aircraft standout can only be added called with ScooterBrothers, in a road car’s slot. Nothing was written.']
        for s in en:
            self.assertIn(s.split('{')[0], app)
            self.assertNotIn('—', s)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                self.assertEqual(sorted(re.findall(r'\{\d\}', s)), sorted(re.findall(r'\{\d\}', d[s])), (f.name, s))


if __name__ == '__main__':
    unittest.main()
