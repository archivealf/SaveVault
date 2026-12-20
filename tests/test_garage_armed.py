# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Armed builds of called vehicles (garage.py ARMED BUILDS; engine/garagearmed.py from tools/gen_garagearmed.py;
1.54.0, EXPERIMENTAL, NOT TESTED ON A PS5).

The game keeps the Buzzard's gun and rocket pods as parts (buzzard_weap_lf1/rf1/lf2/rf2 in slot 9a9019bc), and the
build a call wrote for it (its configuration 1) has none of them; the P-996 LAZER has no weapon part at all. Checked
here: the generated table (its builds against the game's data when the development machine has it, the shape of
every build otherwise); an add with "armed": true on a call (its record, log, read-back, the same add again) and its
refusals; "untrack" on the armed Buzzard, which takes the military tracker out and keeps the weapon mounts; the
catalogue's 'armed'; the Garage page's Armed option on a call (ui/app.js: the box, its notes, the draft, the edit and the
card's flag) and its text in every language."""
import json
import os
from pathlib import Path
import struct
import shutil
import subprocess
import sys
import unittest

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import garagearmed as garm
import money
from test_garage_aircraft_call import Synthetic, _record_model_of
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
VEHICLES = '/home/helm/sandbox/gamefiles/out/vehicles/vehicles/vehicles.json'
LAZER, BANSHEE, BUZZARD = 0xb39b0ae6, 0xc1e908d2, 0x2f03547b
PODS = (0xd0675fd2, 0xde2dfb5f, 0x0f8dde1e, 0xf988b214, 0xebcb1699)       # the Buzzard's 9a9019bc weapon-mount parts
MILITARY_TRACKER, MARKER = 0x6cfddd3e, 0x41c9fac3


def words(d):
    b = bytes.fromhex(d['parts_hex'])
    return struct.unpack('<%dI' % (len(b) // 4), b)


def record_of(out, key):
    recs = fl.payload(fl.Save(out).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    hit, = [r for r in recs if r[g.K_REC_ID] & g.M32 == int(key, 16)]
    return g._record_raw(hit)


class Table(unittest.TestCase):
    def test_builds(self):
        self.assertNotIn(LAZER, garm.ARMED)                 # no weapon part in any LAZER configuration
        self.assertEqual(garm.ARMED[BUZZARD]['configNumber'], 8)
        self.assertEqual(set(garm.ARMED), {g.J(n) for n in ('buzzard', 'valkyrie', 'seasparrow', 'apc', 'patriot3')})
        for mh, d in garm.ARMED.items():
            w = words(d)
            self.assertIn(mh, g.CALLABLE)
            self.assertEqual((d['kind'], d['model'], d['spec'], d['preset'], d['source'], d['words'], d['bytes']),
                             ('stock', mh, g.J(g.MODELS[mh]['name'] + '_base_spec'), 0, 'gamedata-armed', len(w),
                              42 + 4 * len(w) + 12 + g.PLATE_LEN + 12))
            self.assertFalse(set(w) & g.OMITTED_PARTS)      # no marker, no advanced or integrated tracker
            self.assertTrue(d['weapons'] and set(d['weapons']) <= set(w))
            self.assertEqual(len(set(w)), len(w))
            own = set(words(g._donor(mh, False))) if g._donor(mh, False)['kind'] == 'stock' else \
                set(g.record_words(bytes.fromhex(g._donor(mh, False)['hex'])))
            self.assertFalse(set(d['weapons']) <= own)      # more weapon mounts than the build a plain call writes
            raw, _ = g._stock_record_raw(d, key=0x12345678)
            self.assertEqual((g._record_model(raw), tuple(g.record_words(raw))), (mh, w))
        buz = words(garm.ARMED[BUZZARD])
        self.assertIn(0xd0675fd2, buz)                      # both pod pairs, the stub wings and the ammo box
        self.assertIn(MILITARY_TRACKER, buz)                # every armed Buzzard configuration lists it; untrack takes it
        self.assertFalse(set(PODS) & set(words(g._donor(BUZZARD, False))))   # the plain call's build has no pod

    @unittest.skipUnless(os.path.exists(VEHICLES), 'the game\'s vehicle data is only on the development machine')
    def test_generator_up_to_date(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_garagearmed.py'), VEHICLES, '--check'],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Armed(Synthetic):
    model = BUZZARD

    def test_armed_add(self):
        out, log = g.apply(self.base, self.call(armed=True))
        line, = [x for x in log if x.get('step') == 'vehicle']
        self.assertIn('called with ScooterBrothers as Banshee, armed', line['label'])
        self.assertTrue(line['armed'] and line['experimental'])
        self.assertEqual(line['donor']['source'], 'gamedata-armed')
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertEqual((car['slotModel'], car['trackerKind']), ('Banshee', 'military'))
        raw = record_of(out, car['key'])
        self.assertEqual(tuple(g.record_words(raw)), words(garm.ARMED[BUZZARD]))
        v = g._view(fl.Save(out).text(money.SEC_INV))
        row, = [r for r in v['vehicles'] if r['cols'][g.V_KEY] & g.M32 == int(car['key'], 16)]
        self.assertEqual(row['item'], g.MODELS[BANSHEE]['item'])
        self.assertEqual(_record_model_of(out, row), BUZZARD)
        self.assertEqual(g.apply(out, self.call(armed=True)), (out, []))      # the same add again changes nothing
        # a plain call of the Buzzard still writes its old build (configuration 1, no pods)
        plain, _ = g.apply(self.base, self.call())
        pcar, = [c for c in g.read(plain)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertFalse(set(PODS) & set(g.record_words(record_of(plain, pcar['key']))))

    def test_untrack_keeps_the_weapons(self):
        out, _ = g.apply(self.base, self.call(armed=True))
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertTrue(car['trackerEdit'])
        out2, log = g.apply(out, {'experimental': True, 'untrack': [car['key']]})
        self.assertEqual([x['step'] for x in log], ['untrack'])
        after = tuple(g.record_words(record_of(out2, car['key'])))
        self.assertEqual(after, tuple(w for w in words(garm.ARMED[BUZZARD]) if w != MILITARY_TRACKER))
        self.assertTrue(set(garm.ARMED[BUZZARD]['weapons']) <= set(after))
        car2, = [c for c in g.read(out2)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertIsNone(car2['trackerKind'])

    def test_armed_refusals(self):
        def refused(choice, code):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.base, choice)
            self.assertEqual(str(e.exception), code)
        refused(self.call(armed=True, model=fl.hexid(LAZER)), 'no_armed_build')
        refused(self.call(armed='yes'), 'bad_request')
        refused({'experimental': True, 'add': [{'model': fl.hexid(BUZZARD), 'spot': self.spot, 'armed': True}]}, 'bad_request')
        refused(self.call({'experimental': False}, armed=True), 'model_not_garageable')

    def test_catalogue_armed(self):
        cat = {c['model']: c for c in g.read(self.base)['catalogue']}
        self.assertEqual(cat[fl.hexid(BUZZARD)]['armed'],
                         {'config': 8, 'weapons': [fl.hexid(w) for w in garm.ARMED[BUZZARD]['weapons']]})
        self.assertIsNone(cat[fl.hexid(LAZER)]['armed'])
        self.assertIsNone(cat[fl.hexid(BANSHEE)]['armed'])


UI_SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return js.slice(i, j); };
const S = {drafts: {}, garage: {}};
const draftOf = file => (S.drafts[file] ||= {});
const esc = x => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = x => x;
const xboxUI = () => false, otherPlatform = p => !!p && p !== 'ps5';   // a PS5 save (the call notes, GA_CALL_PS5_ONLY)
const models = [{model: 'c1e908d2', label: 'Banshee', slotCar: true},
                {model: '2f03547b', label: 'Buzzard Attack Chopper', callable: true, armed: {config: 8, weapons: ['d0675fd2']}},
                {model: 'b39b0ae6', label: 'P-996 LAZER', callable: true, armed: null}];
const gaIndex = () => ({models, byId: new Map(models.map(m => [m.model, m]))});
const geModsOk = x => x && Object.keys(x).length ? x : null, gaSirenOk = () => null, gaParsePlate = () => ({error: true}), gaPlateText = x => x;
eval(take('  const gaDraft =', '  // a plate as read()') + take('  const gaPlateNorm', "  // the save's data, indexed once")
     + take('  const gaCallOk', '  // the cars picked to add') + `
  const X = gaIndex();
  // the draft keeps it: an edit with armed comes back with armed, and the edit sends it
  const edit = {experimental: true, add: [{model: '2f03547b', spot: '00000040:0', record: 'donor', slotModel: 'c1e908d2', armed: true}]};
  const d = {};
  gaMerge(d, edit, true);
  const g = d.garage, a = Object.values(g.add)[0];
  assert.equal(a.armed, true);
  assert.deepEqual(gaEdit(g), edit);
  assert.equal(gaCount(g), 1);                                   // one car to add, armed or not
  assert.notEqual(gaSig(gaEdit(g)), gaSig({...edit, add: [{...edit.add[0], armed: undefined}]}));
  // without the call (or without experimental) there is no armed
  const d2 = {};
  gaMerge(d2, {add: edit.add});
  assert.equal(gaEdit(d2.garage).add[0].armed, undefined);
  assert.equal(gaEdit({add: {k: {...a, slotModel: undefined}}}).add[0].armed, undefined);
  // the engine takes no mods with armed: the edit leaves them out
  assert.equal(gaEdit({add: {k: {...a, mods: {aaaaaaaa: 'bbbbbbbb'}}}}).add[0].mods, undefined);
  assert.deepEqual(gaEdit({add: {k: {...a, armed: undefined, mods: {aaaaaaaa: 'bbbbbbbb'}}}}).add[0].mods, {aaaaaaaa: 'bbbbbbbb'});
  // the box: only on a call of a model with an armed build (the Buzzard, not the LAZER)
  const buz = {uid: 7, model: '2f03547b'};
  assert.ok(!gaCallSelect(X, 's:x', buz).includes('data-ga-armed'));             // not called yet
  const on = gaCallSelect(X, 's:x', {...buz, slotModel: 'c1e908d2'});
  assert.ok(on.includes('data-ga-armed="s:x"') && on.includes('Armed (experimental)') && !on.includes('ga-armed-note-7" checked'));
  assert.ok(gaCallSelect(X, 's:x', {...buz, slotModel: 'c1e908d2', armed: true}).includes('id="ga-armed-7" data-ga-armed="s:x" aria-describedby="ga-armed-note-7" checked'));
  const lazer = {uid: 8, model: 'b39b0ae6', slotModel: 'c1e908d2'};
  assert.ok(!gaCallSelect(X, 's:y', lazer).includes('data-ga-armed'));
  assert.ok(gaArmedOk(X, {...buz, slotModel: 'c1e908d2'}) && !gaArmedOk(X, buz) && !gaArmedOk(X, lazer));
  // the notes: the armed note (experimental, not tested on a PS5) on the Buzzard, the weapon wheel on every call
  const nb = gaCallNotes(X, {...buz, slotModel: 'c1e908d2'}), nl = gaCallNotes(X, lazer);
  assert.ok(nb.includes('id="ga-armed-note-7"') && nb.includes(esc(GA_ARMED_NOTE)) && nb.includes(esc(GA_WHEEL_NOTE)));
  assert.ok(!nl.includes(esc(GA_ARMED_NOTE)) && nl.includes(esc(GA_WHEEL_NOTE)) && nl.includes(esc(GA_CALL_NOTE)));
  assert.ok(/Not tested on a PS5 yet/.test(GA_ARMED_NOTE) && /hold the weapon wheel button/.test(GA_WHEEL_NOTE));
  // the card of a call to add says what it comes under, and that it comes armed
  const card = gaPickCallFlags(X, {...buz, slotModel: 'c1e908d2', armed: true});
  assert.ok(card.includes('>Called as Banshee<') && card.includes('>Will be armed<'));
  assert.ok(!gaPickCallFlags(X, {...buz, slotModel: 'c1e908d2'}).includes('Will be armed'));
  assert.equal(gaPickCallFlags(X, buz), '');
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    EN = ['Armed (experimental)', 'Will be armed',
          'Armed: the game’s version with its weapons fitted (gun and rocket pods on the Buzzard). On an Xbox a player '
          'confirmed the Armed Valkyrie and Armed Buzzard fired their weapons, picked on the weapon wheel, but only '
          'briefly while on the ground. Not tested on a PS5 yet.',
          'Vehicle weapons are picked on the weapon wheel: hold the weapon wheel button while in the vehicle.']

    def test_armed_option(self):
        r = nodescript.run(['node', '-e', UI_SCRIPT, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_change_review_and_tidy(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("d.gaArmed !== undefined", app)                 # the box's change handler
        self.assertIn("el.dataset.gaArmed !== undefined", app)       # routed to onGarage
        self.assertIn("${a.armed ? ', armed' : ''} (experimental)", app)   # the review line
        self.assertIn("if (a.armed && (!byId.get(a.model)?.armed || a.standout)) delete a.armed;", app)   # 1.55.0: never a standout
        self.assertIn("delete a.slotModel; delete a.armed;", app)      # Experimental off

    def test_text_translated(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in self.EN:
            self.assertIn(s, app)
            self.assertNotIn('—', s)
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])


del Synthetic       # its own tests run in test_garage_aircraft_call


if __name__ == '__main__':
    unittest.main()
