# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage fixes of 1.56.0 (branch garage-156), from player reports.

GitHub #196 follow-ups: a car registered with Registered to kept its tracker (registering and Remove tracker are
separate edits), and "Remove tracker isn't available on any car that comes with a tracker" on a finished save. Every
rule that keeps "untrack" from a car now has its own line on the card (impound, not_parked, parking, no_record,
shared, layout), a car in a safehouse's parking has its tracker taken out with Experimental (it was not_parked, the
"park it in one of your garages" line, though it stood at a safehouse), Registered to offers Also remove its tracker,
and the Tracker removal switch, on and greyed out on a finished save, says it doesn't take trackers out of cars, next
to a Remove every tracker button.

ScooterBrothers (Discord): a plane, helicopter or the APC picked with Experimental went in under its own item unless
"Call it with ScooterBrothers" was ticked, and garage.py's own note says those never list in the app ("I keep adding
them and they don't show up", "where can I tick call it with scooter bros"). The call is now on by default for them,
the road car offered is one the save doesn't own, and the page says where to look in the app and to call from open
ground. The Rhino Tank's record is the game's configuration 0 less the marker, word for word the PS5-delivered one
(issue #45), so there is no data change for its crash, only the Special vehicles' call line.

xjessi's police Tempesta "not added after saving": an add with no spot (or a garage without a spot number) was the
"owned already" no-op whenever the save held a Tempesta, plain or police, matched by the item alone, so a police look
went nowhere without a word. The same car now is the same model with the same look."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import copyedits
import featurelib as fl
import garage
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEMPESTA = '1044926f'
# the owner's 1 Dec 2026 download: cars Save Garage added that the game then saved, four of them in a safehouse's
# parking with the game's tracker words
DELIVERED = ('/home/helm/projects/gta-6-save/save-garage/data/consoles/C0151B94DE35/sessions/20261201-234123/dec/'
             'sdimg_SAVEDATASARC0006/SARC0006')
IMPOUNDED = '/home/helm/projects/gta-6-save/saves/SARC0001'      # an impounded Dubsta with the integrated tracker
PLAIN_TEMPESTA = '/home/helm/projects/gta-6-save/saves/SARC0000'  # a plain Tempesta parked in a one-spot garage
HAVE = {p: os.path.exists(p) for p in (DELIVERED, IMPOUNDED, PLAIN_TEMPESTA)}


def cars(b):
    return garage.read(b)['vehicles']


def err(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


@unittest.skipUnless(HAVE[DELIVERED], "the owner's 1 Dec 2026 download isn't on this machine")
class TrackerInTheParking(unittest.TestCase):
    def setUp(self):
        self.b = open(DELIVERED, 'rb').read()
        self.park = [v for v in cars(self.b) if v['trackerWhy'] == 'parking']

    def test_read(self):
        self.assertEqual(len(self.park), 4)
        for v in self.park:
            self.assertTrue(v['trackerExp'] and not v['trackerEdit'] and v['spotId'] and ':ambient:' in v['spotId'], v)
        self.assertFalse(any(v['trackerExp'] for v in cars(self.b) if v['trackerWhy'] != 'parking'))

    def test_only_with_experimental(self):
        keys = [v['key'] for v in self.park]
        self.assertEqual(err(lambda: garage.apply(self.b, {'untrack': keys[:1]})), 'experimental_only')
        out, log = garage.apply(self.b, {'untrack': keys, 'experimental': True})
        self.assertEqual(len(log), 4)
        after = {v['key']: v for v in cars(out)}
        self.assertTrue(all(after[k]['trackerKind'] is None for k in keys))
        before = {v['key']: v for v in cars(self.b)}
        for k, v in before.items():                    # every other car keeps its tracker, and every car its spot
            if k not in keys:
                self.assertEqual(after[k]['trackerKind'], v['trackerKind'])
            self.assertEqual(after[k]['spotId'], v['spotId'])
        self.assertEqual(garage.apply(out, {'untrack': keys, 'experimental': True}), (out, []))


@unittest.skipUnless(HAVE[IMPOUNDED], "the impounded Dubsta's save isn't on this machine")
class TrackerInTheImpound(unittest.TestCase):
    def test_impound(self):
        b = open(IMPOUNDED, 'rb').read()
        v = next(v for v in cars(b) if v['where'] == 'impound' and v['trackerKind'])
        self.assertEqual((v['trackerWhy'], v['trackerEdit'], v['trackerExp']), ('impound', False, False))
        self.assertEqual(err(lambda: garage.apply(b, {'untrack': [v['key']], 'experimental': True})), 'read_only')


@unittest.skipUnless(HAVE[PLAIN_TEMPESTA], "the save with a plain Tempesta isn't on this machine")
class PoliceTempestaBesideThePlainOne(unittest.TestCase):
    def setUp(self):
        self.b = open(PLAIN_TEMPESTA, 'rb').read()
        self.plain = [v for v in cars(self.b) if v['model'] == TEMPESTA]

    def test_police_look_goes_in(self):
        self.assertEqual([v['policeLook'] for v in self.plain], [False])
        req = {'add': [{'model': TEMPESTA, 'record': 'donor', 'police': True}]}
        out, log = garage.apply(self.b, req)
        self.assertEqual(len(log), 1)
        got = sorted(v['policeLook'] for v in cars(out) if v['model'] == TEMPESTA)
        self.assertEqual(got, [False, True])
        self.assertEqual(garage.apply(out, req)[1], [])                 # the same add again changes nothing

    def test_plain_add_still_owned_already(self):
        self.assertEqual(garage.apply(self.b, {'add': [{'model': TEMPESTA, 'record': 'donor'}]}), (self.b, []))

    def test_police_look_into_the_plain_ones_spot_is_refused(self):
        spot = self.plain[0]['spotId']
        for s in (spot, spot.split(':')[0]):           # the spot, and its one-spot garage
            self.assertEqual(err(lambda: garage.apply(self.b, {'add': [{'model': TEMPESTA, 'record': 'donor', 'police': True, 'spot': s}]})),
                             'spot_taken', s)

    def test_copied_to_another_save(self):
        skipped = []
        got = copyedits._garage(self.b, {'add': [{'model': TEMPESTA, 'police': True, 'record': 'donor', 'spot': 'x'}]}, skipped)
        self.assertEqual(got.get('add'), [{'model': TEMPESTA, 'police': True, 'record': 'donor'}])
        self.assertEqual(copyedits._garage(self.b, {'add': [{'model': TEMPESTA, 'record': 'donor'}]}, []), {})


UI_SCRIPT = r'''
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return js.slice(i, j); };
const esc = x => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = x => x, ic = () => '', riskTag = () => '', ga3Problem = (a, b) => a + ' ' + b, nf = new Intl.NumberFormat('en-US');
let exp = false;
const drafts = {f: {untrack: {}, add: {}}};
const gaDraft = f => drafts[f];
const gaExpOn = () => exp;
const S = {garage: {}, drafts, state: null, ga: {}};
const xboxUI = () => false, otherPlatform = () => false;
eval(take('  const GA_TRACKER_STATE = ', '  // the note on a police car picked to add') + take('  function ga3TrackerFix', '  // Parked-car customization summary strip')
  + take('  // GitHub #196 (1.56.0): a car registered here', '  function gaCustomizePanel') + take('  const gaCallOk', '  // the cars picked to add') + `
  const car = (key, why, extra = {}) => ({key, trackerKind: 'advanced', trackerEdit: why === null, trackerWhy: why, trackerExp: why === 'parking', ...extra});
  // one line per rule, and how to fix each
  const lines = {impound: 'This car is in an impound lot', not_parked: 'parked in one of your garages', no_record: 'no parts record of its own',
    shared: 'shares its parts record', layout: 'isn’t laid out the way it expects', parking: 'only with Experimental on'};
  for (const [why, bit] of Object.entries(lines)) {
    const n = gaTrackerNote('f', car('k1', why));
    assert.ok(n.includes(bit) && n.includes('advanced tracker') && n.includes(' warn'), why + n);
    assert.ok(!n.includes('—'));
  }
  assert.ok(ga3TrackerFix('f', car('k1', 'impound')).includes('Get the car back from the impound lot'));
  assert.ok(ga3TrackerFix('f', car('k1', 'parking')).includes('Turn on Experimental at the top of this tab'));
  assert.ok(ga3TrackerFix('f', car('k1', 'not_parked')).includes('Park the car in one of your garages'));
  assert.ok(ga3TrackerFix('f', car('k1', 'shared')).includes('add it again under Add a car'));
  assert.ok(ga3TrackerFix('f', car('k1', null)).includes('Select Change this car, then Remove tracker.'));
  // a car in a safehouse's parking with Experimental on: offered, and said untested there
  assert.equal(gaTrackerCan('f', car('k1', 'parking')), false);
  exp = true;
  assert.equal(gaTrackerCan('f', car('k1', 'parking')), true);
  assert.ok(gaTrackerNote('f', car('k1', 'parking')).includes(GA_TRACKER_PARKING));
  assert.ok(ga3TrackerFix('f', car('k1', 'parking')).includes('Select Change this car, then Remove tracker.'));
  assert.equal(gaTrackerCan('f', car('k1', 'impound')), false);
  // Registered to: the switch where Remove tracker is offered, the reason where it isn't, nothing without a tracker
  let o = gaOwnerTracker('f', car('k2', null), 'ga-own-k2');
  assert.ok(o.includes('data-ga-untrack-box="k2"') && o.includes('Also remove its tracker') && o.includes('doesn’t take its tracker out') && !o.includes('checked'));
  drafts.f.untrack.k2 = true;
  assert.ok(gaOwnerTracker('f', car('k2', null), 'ga-own-k2').includes(' checked'));
  o = gaOwnerTracker('f', car('k3', 'shared'), 'ga-own-k3');
  assert.ok(!o.includes('data-ga-untrack-box') && o.includes('shares its parts record'));
  assert.equal(gaOwnerTracker('f', {key: 'k4', trackerKind: null}), '');
  // Tracker removal: on a finished save it says the switch doesn't take trackers out, and offers every car at once
  S.garage.f = {tracker: {state: 'done'}, vehicles: [car('k2', null), car('k5', null), car('k6', 'impound'), {key: 'k7', trackerKind: null}]};
  delete drafts.f.untrack.k2;
  let t = gaTracker({file: 'f'});
  assert.ok(t.includes(GA_TRACKER_UNLOCK_ONLY) && t.includes('data-act="ga-untrack-all"') && t.includes('>2</span>') && t.includes(GA_TRACKER_SOME), t);
  assert.ok(!t.includes('data-act="ga-untrack-none"'));
  drafts.f.untrack = {k2: true, k5: true};
  t = gaTracker({file: 'f'});
  assert.ok(!t.includes('data-act="ga-untrack-all"') && t.includes('data-act="ga-untrack-none"'));
  S.garage.f.tracker = {state: 'available'};
  assert.ok(!gaTracker({file: 'f'}).includes(GA_TRACKER_UNLOCK_ONLY));
  S.garage.f.tracker = null;                       // no unlock state read: the cars' part alone
  assert.ok(gaTracker({file: 'f'}).includes('<h3>Trackers</h3>'));
  S.garage.f.vehicles = [];
  assert.equal(gaTracker({file: 'f'}), '');
  // ScooterBrothers: a call left off says why, a road car's name taken says so, a Special vehicle says nothing
  const models = [{model: 'c1e908d2', label: 'Banshee', slotCar: true, owned: true}, {model: 'aaaaaaaa', label: 'Neon', slotCar: true},
    {model: 'b39b0ae6', label: 'P-996 LAZER', callable: true}, {model: '2ea68690', label: 'Rhino Tank', callable: true, special: true}];
  const X = {models, byId: new Map(models.map(m => [m.model, m])), standouts: new Map()};
  globalThis.gaIndex = () => X;
  S.garage.f = {slotDefault: 'c1e908d2'};
  drafts.f.add = {};
  const lazer = {uid: 1, model: 'b39b0ae6'}, rhino = {uid: 2, model: '2ea68690'};
  assert.ok(gaCallWarn('f', X, lazer).includes(GA_CALL_OFF));
  assert.equal(gaCallWarn('f', X, rhino), '');
  assert.equal(gaSlotFor('f', lazer), 'aaaaaaaa');                  // the Banshee is owned: the next road car
  lazer.slotModel = 'c1e908d2';
  assert.ok(gaCallWarn('f', X, lazer).includes(GA_CALL_DUP));
  lazer.slotModel = 'aaaaaaaa';
  drafts.f.add = {a: lazer};
  assert.equal(gaCallWarn('f', X, lazer), '');
  const other = {uid: 3, model: 'b39b0ae6', slotModel: 'aaaaaaaa'};
  drafts.f.add.b = other;
  assert.ok(gaCallWarn('f', X, other).includes(GA_CALL_DUP));        // two calls under one name
  assert.ok(GA_CALL_NOTE.includes('look for the road car’s name (for example Banshee)') && GA_CALL_NOTE.includes('wide open area'));
  assert.equal(gaCallWanted(X, {model: 'b39b0ae6', police: true}), false);
  assert.equal(gaCallWanted(X, {model: 'b39b0ae6'}), true);
`);
'''


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class ThePage(unittest.TestCase):
    def test_ui(self):
        r = nodescript.run(['node', '-e', UI_SCRIPT, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_wiring(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in ("if (a === 'ga-untrack-all' || a === 'ga-untrack-none')", '} else if (d.gaUntrackBox !== undefined) {',
                  "const trackBtn = gaTrackerCan(file, v)", "${gaOwnerTracker(file, v, sid)}</div>`",
                  "if (Object.keys(g.untrack || {}).some(k => (G.vehicles || []).find(v => v.key === k)?.trackerExp)) return true;",
                  "if (S.ga.exp ?? gaExpSaved()) for (const a of Object.values(g.add)) if (!a.slotModel && !a.noCall && gaCallWanted(X, a))",
                  "delete a.slotModel; a.noCall = true;", "${call ? gaCallWarn(s.file, X, a) : ''}",
                  '<p class="note ga-special-call">${esc(T(GA_SPECIAL_CALL))}</p>',
                  "const lookKey = a => "):
            self.assertIn(s, app)


# the page's new English strings (dev_scratch/i18n/delta_156_garage.py writes their 13 translations)
EN = [
    'This car is in an impound lot, and Save Garage takes a tracker out only of a car parked in one of your garages.',
    'This car is in a safehouse’s parking. Save Garage takes its tracker out there only with Experimental on.',
    'This car is in a safehouse’s parking.',
    'Save Garage takes its tracker out there only with Experimental on.',
    'Save Garage can’t take this tracker out: the car has no parts record of its own.',
    'Save Garage can’t take this tracker out: the car shares its parts record with another vehicle.',
    'This car is in a safehouse’s parking. Experimental: taking a tracker out there isn’t tested on a PS5 yet.',
    'Experimental: taking a tracker out there isn’t tested on a PS5 yet.',
    'Turn on Experimental at the top of this tab, then select Change this car and Remove tracker.',
    'Get the car back from the impound lot in the game, park it in one of your garages, save, then open that save here again.',
    'Registering a car doesn’t take its tracker out.',
    'Turn this on to take it out in the same save, as Remove tracker does.',
    'Also remove its tracker',
    'This switch only unlocks tracker removal in the story. It doesn’t take trackers out of cars: for that, use Remove every tracker below, or Remove tracker on one car.',
    'Remove every tracker takes the tracker out of each car here that Save Garage can, when you save. Tested on a PS5 on cars in a garage, not yet on aircraft, military vehicles or cars in a safehouse’s parking.',
    'Some trackers can’t be taken out here. Each of those cars says why on its card.',
    'Remove every tracker',
    'Keep the trackers',
    'Trackers',
    'Without Call it with ScooterBrothers, a plane, helicopter or military vehicle parked in a garage doesn’t show in ScooterBrothers, and it can clip and explode inside the garage.',
    'You already have this road car, or another vehicle is called as it, so ScooterBrothers may show two cars with this name. Pick a road car you don’t own.',
    'Call these from a wide open area, such as a field or an empty car park, away from traffic: they are very large. If the game crashes when one is delivered, remove it under Your garages and tell us your console and where you called it.',
    'In ScooterBrothers, look for the road car’s name (for example Banshee), not the aircraft’s. Call it outside in a wide open area, away from buildings. Don’t open the garage door where it’s parked: it can explode.',
]


class Translations(unittest.TestCase):
    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        self.assertTrue(EN)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in EN:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                self.assertEqual(re.findall(r'\{\d\}', s), re.findall(r'\{\d\}', d[s]), (f.name, s))

    def test_in_the_page(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in EN:
            self.assertNotIn('—', s)
            # whole strings, or (for the two-sentence ones the note joins) each sentence
            self.assertTrue(s in app or all(p in app for p in re.split(r'(?<=\.) ', s)), s)


if __name__ == '__main__':
    unittest.main()
