# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Vehicle stats and condition (1.57.0; engine/vehstats.py, garage.py CONDITION, ui/app.js VEHICLE STATS).

What a save holds about a car is its parts, never a number: the engine stage, transmission level, turbo and boost are
part words in its record, which perf() reads; and only a record in the street form (a car out in the world) holds its
fuel, dirt and damage. Checked here:

- PERF: every word by the name the game gives it (garagemods NAMES), the cmn_statmod words by joaat, UPGRADES' three
  words the same; perf() of a record's words;
- condition() and restore() on a street-form record laid out as the game lays them out: the repaired form is the game's
  own (tag 2 the empty deformation list, the others an empty count), fuel and dirt kept on a repair, refuel 1.0, clean
  0.0, every other byte kept, the length word set again, nothing for the garage form, and restoring twice the same;
- read(): perf on every car with a record, condition and conditionEdit on a street-form car, 'parked' on a garage-form
  one, repairCost only when RepairCosts is a price;
- apply(): Experimental only, the request's shape, read_only on a parked car, stale_item, the record and its CRC written,
  RepairCosts set to 0 on a repair, the rest of the save as it was, and the same edit again changing nothing;
- the studio data's new handling fields (torque, drive, tractionLoss);
- the page (in Node.js, on the page's own code): the bars rank the car among the game's land vehicles, upgrades move
  speed and acceleration but never braking, the Mod shop's picks and the quick upgrades change the levels, the panel says
  it is an estimate and that traction isn't estimated, the condition controls are off without Experimental, the edit
  sends Experimental with a condition, and every new string is in all 14 languages without an em dash.
Synthetic saves only."""
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import unittest
import zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import garage
import garagemods as gm
import money
import test_garage_plates as gp
import test_garage_upgrades as tu
import vehstats as vs
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
DATA = ROOT / 'ui' / 'studio' / 'studio-cars.json'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
M32 = 0xffffffff
J = money.joaat


def street_record(words=(0x11111111,), plate=b'EN4  76T', fuel=0.5, dirt=0.3, damaged=True, spec='chavosxs', dirt_form=True):
    """A street-form record as the game writes one (tags 2 to 9, flags 0 1 1 1 0 0 0 0): tag 2 deformation points, tag 3
    a part knocked off, tag 4 a scratch, tag 5 the fuel then ownership words, tag 6 the dirt, tag 8 a part's health, tag 9
    a wheel; undamaged, the repaired form."""
    body = bytearray(42 + 4 * len(words))
    struct.pack_into('<IIII', body, 4, 0, 10, 1, J(spec + '_base_spec'))
    struct.pack_into('<I', body, 20, J(spec))
    struct.pack_into('<HHHH', body, 24, 0x1234, 1, 0, 4 * len(words) + 4)
    struct.pack_into('<H', body, 38, len(words))
    for i, w in enumerate(words):
        struct.pack_into('<I', body, 42 + 4 * i, w)
    if damaged:
        t2 = struct.pack('<II', 0x10, 2) + struct.pack('<6f', 1.0, -2.0, 0.5, 1.1, -2.1, 0.4)
        t3 = struct.pack('<II', 1, 0xe7a4b1f5)
        t4 = struct.pack('<I', 1) + bytes(range(20))
        t8 = struct.pack('<IIf', 1, 0x1324c9da, 31.5)
        t9 = struct.pack('<I', 1) + bytes(12)
    else:
        t2, t3, t4, t8, t9 = vs.REPAIRED[2], bytes(4), bytes(4), bytes(4), bytes(4)
    t5 = struct.pack('<fIII', fuel, 1, 0x64e12a3f, 1)
    t6 = struct.pack('<IIf', 0x001d1e1f, vs.DIRT_DEF, dirt) if dirt_form else struct.pack('<III', M32, 0, 7)
    for tag, flag, data in ((2, 0, t2), (3, 1, t3), (4, 1, t4), (5, 1, t5), (6, 0, t6), (7, 0, plate), (8, 0, t8), (9, 0, t9)):
        body += struct.pack('<III', tag, len(data), flag) + data
    body += struct.pack('<III', M32, 0x00a10000, 0)
    struct.pack_into('<I', body, 0, len(body))
    return bytes(body)


def save_with(recs, cars, repair=None):
    """tu._make_garage_save's garage with these records in its Vehicles section, and RepairCosts per car if given."""
    b = tu._make_garage_save(cars)
    s = fl.Save(b)
    s.set_text(garage.SEC_VEH, gp.section([(k, zlib.crc32(r) & M32, r) for k, r in recs]))
    if repair is not None:
        t = s.text(money.SEC_INV)
        old = b'"%s":{"$content":"int_array","$data":[%s]}' % (garage.V_REPAIR.encode(), b','.join(b'0' for _ in cars))
        assert t.count(old) == 1
        s.set_text(money.SEC_INV, t.replace(old, old.replace(b'[' + b','.join(b'0' for _ in cars) + b']',
                                                              b'[' + b','.join(b'%d' % x for x in repair) + b']')))
    return s.build()


class Perf(unittest.TestCase):
    def test_words_by_the_games_names(self):
        for w, n in gm.NAME.items():
            m = re.fullmatch(r'(?:Engine|Motor) Upgrade Stage (\d)', n)
            if m:
                self.assertEqual(vs.PERF.get(w), ('engine', int(m.group(1))), n)
            m = re.fullmatch(r'Transmission Upgrade Level (\d)', n)
            if m:
                self.assertEqual(vs.PERF.get(w), ('transmission', int(m.group(1))), n)
        for k in range(1, 5):
            self.assertEqual(vs.PERF[J('cmn_statmod_engine%d' % k)], ('engine', k))
        for k in range(1, 4):
            self.assertEqual(vs.PERF[J('cmn_statmod_transmission%d' % k)], ('transmission', k))
        self.assertEqual(vs.PERF[garage.UPGRADES['turbo']['word']], ('induction', 'turbo'))
        self.assertEqual(vs.PERF[garage.UPGRADES['transmission']['word']], ('transmission', 3))
        self.assertEqual(vs.PERF[garage.UPGRADES['nitrous']['word']], ('boost', 'nitrous'))
        self.assertEqual(vs.PERF[0x1b6f6504], ('boost', 'kers'))
        self.assertEqual(gm.NAME[0x1b6f6504], 'KERS Boost')
        # every engine stage the Mod shop offers is read, but the three words the game names nothing
        loose = set(gm.words(gm.LOOSE['engine']))
        self.assertEqual({w for w in loose if w not in vs.PERF}, {0x94e099b5, 0x1d0c2cd7, 0x6824b465})

    def test_perf_of_words(self):
        self.assertEqual(vs.perf(()), {'engine': 0, 'transmission': 0, 'induction': None, 'boost': None})
        self.assertEqual(vs.perf((0x11111111, 0x2d588206, 0x20d4dd0a, 0x03b0dbd7, 0x587b20f4)),
                         {'engine': 4, 'transmission': 3, 'induction': 'turbo', 'boost': 'nitrous'})
        self.assertEqual(vs.perf((0xb5a62d4f, 0x1b6f6504)), {'engine': 1, 'transmission': 0, 'induction': None, 'boost': 'kers'})
        pw = vs.perf_words()
        self.assertEqual(pw['2d588206'], ['engine', 4])
        self.assertTrue(all(re.fullmatch(r'[0-9a-f]{8}', k) for k in pw))


class Condition(unittest.TestCase):
    def tl(self, raw):
        t = garage.record_tlvs(raw)
        self.assertIsNotNone(t)
        return t

    def test_read(self):
        raw = street_record(fuel=0.25, dirt=0.4)
        self.assertEqual(vs.condition(raw, self.tl(raw)), {'fuel': 0.25, 'dirt': 0.4, 'damaged': True})
        ok = street_record(damaged=False, fuel=1.0, dirt=0.0)
        self.assertEqual(vs.condition(ok, self.tl(ok)), {'fuel': 1.0, 'dirt': 0.0, 'damaged': False})
        fresh = street_record(damaged=False, dirt_form=False)
        self.assertIsNone(vs.condition(fresh, self.tl(fresh))['dirt'])
        # the garage form holds none of it
        parked = gp.record()
        self.assertIsNone(vs.condition(parked, self.tl(parked)))
        self.assertIsNone(vs.restore(parked, self.tl(parked), True, True, True))

    def test_repair_is_the_games_repaired_form(self):
        raw = street_record(fuel=0.3, dirt=0.2)
        new = vs.restore(raw, self.tl(raw), repair=True)
        t = {tag: new[off:off + n] for tag, off, n, _f in self.tl(new)}
        self.assertEqual(t[2], struct.pack('<IIII', 0x10, 0, 0, 0))
        for tag in (3, 4, 8, 9):
            self.assertEqual(t[tag], bytes(4))
        self.assertEqual(vs.condition(new, self.tl(new)), {'fuel': 0.3, 'dirt': 0.2, 'damaged': False})
        self.assertEqual([f for _t, _o, _n, f in self.tl(new)], [0, 1, 1, 1, 0, 0, 0, 0])
        self.assertEqual(struct.unpack_from('<I', new, 0)[0], len(new))
        self.assertEqual(new[4:46], raw[4:46])                 # header and words (the length word is new)
        self.assertEqual(new[-12:], raw[-12:])                 # the end marker
        self.assertEqual(t[7], b'EN4  76T')
        self.assertEqual(vs.restore(new, self.tl(new), repair=True), new)

    def test_refuel_and_clean(self):
        raw = street_record(fuel=0.3, dirt=0.2)
        new = vs.restore(raw, self.tl(raw), refuel=True, clean=True)
        self.assertEqual(vs.condition(new, self.tl(new)), {'fuel': 1.0, 'dirt': 0.0, 'damaged': True})
        self.assertEqual(len(new), len(raw))
        diff = [i for i in range(len(raw)) if raw[i] != new[i]]
        t = {tag: off for tag, off, _n, _f in self.tl(raw)}
        self.assertEqual(diff, [i for i in range(len(raw)) if t[5] <= i < t[5] + 4 or t[6] + 8 <= i < t[6] + 12 if raw[i] != new[i]])
        self.assertEqual(new[t[5] + 4:t[5] + 16], raw[t[5] + 4:t[5] + 16])   # the ownership words after the fuel
        self.assertEqual(vs.restore(raw, self.tl(raw)), raw)                   # nothing asked, nothing changed
        fresh = street_record(damaged=False, dirt_form=False)
        self.assertEqual(vs.restore(fresh, self.tl(fresh), clean=True), fresh)   # no dirt form: left alone

    def test_repair_cost(self):
        self.assertEqual(vs.repair_cost(785), 785)
        for x in (0, -1, 289560590, None, True):
            self.assertIsNone(vs.repair_cost(x), x)


class GarageCondition(unittest.TestCase):
    def setUp(self):
        self.recs = [(0x3001, street_record(words=(0x11111111, 0x2d588206, 0x587b20f4), fuel=0.4, dirt=0.5)),
                     (0x3002, gp.record(words=(0x22222222, 0x20d4dd0a))),
                     (0x3003, street_record(damaged=False, fuel=1.0, dirt=0.0))]
        self.cars = [{'model': 'chavosxs', 'spot': 0, 'key': 0x3001}, {'model': 'tulip', 'spot': 1, 'key': 0x3002},
                     {'model': 'comet7', 'spot': 2, 'key': 0x3003}]
        self.b = save_with(self.recs, self.cars, repair=[785, 410, 289560590])

    def test_read(self):
        r = garage.read(self.b)
        self.assertEqual(r['condition'], {'experimental': True, 'tested': False})
        self.assertEqual(r['perfWords']['587b20f4'], ['boost', 'nitrous'])
        by = {v['key']: v for v in r['vehicles']}
        a, p, c = by['00003001'], by['00003002'], by['00003003']
        self.assertEqual(a['perf'], {'engine': 4, 'transmission': 0, 'induction': None, 'boost': 'nitrous'})
        self.assertEqual(a['condition'], {'fuel': 0.4, 'dirt': 0.5, 'damaged': True})
        self.assertEqual((a['conditionEdit'], a['conditionWhy'], a['repairCost']), (True, None, 785))
        self.assertEqual(p['perf']['transmission'], 3)
        self.assertEqual((p['condition'], p['conditionEdit'], p['conditionWhy'], p['repairCost']), (None, False, 'parked', 410))
        self.assertEqual((c['condition']['damaged'], c['conditionEdit'], c['repairCost']), (False, True, None))

    def test_apply(self):
        ch = {'experimental': True, 'condition': [{'key': '00003001', 'repair': True, 'refuel': True, 'clean': True}]}
        out, log = garage.apply(self.b, ch)
        self.assertEqual([x['step'] for x in log], ['condition'])
        self.assertEqual(log[0]['repairCost'], 785)
        self.assertTrue(log[0]['experimental'])
        r = garage.read(out)
        by = {v['key']: v for v in r['vehicles']}
        self.assertEqual(by['00003001']['condition'], {'fuel': 1.0, 'dirt': 0.0, 'damaged': False})
        self.assertIsNone(by['00003001']['repairCost'])
        self.assertEqual(by['00003002']['repairCost'], 410)
        # the record and its CRC; the other records as they were
        recs = fl.payload(fl.Save(out).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        raw = bytes(recs[0][garage.K_REC_BYTES]['$data'])
        self.assertEqual(recs[0][garage.K_REC_CRC] & M32, zlib.crc32(raw))
        self.assertEqual(raw, vs.restore(self.recs[0][1], garage.record_tlvs(self.recs[0][1]), True, True, True))
        for i in (1, 2):
            self.assertEqual(bytes(recs[i][garage.K_REC_BYTES]['$data']), self.recs[i][1])
        # the inventory: only that row's RepairCosts
        v0, v1 = garage._view(fl.Save(self.b).text(money.SEC_INV)), garage._view(fl.Save(out).text(money.SEC_INV))
        self.assertEqual(len(v0['rows']), len(v1['rows']))
        for a, b2 in zip(v0['rows'], v1['rows']):
            if a['list'] == 2 and a['cols'][garage.V_KEY] == 0x3001:
                self.assertEqual(b2['cols'], dict(a['cols'], **{garage.V_REPAIR: 0}))
            else:
                self.assertEqual({k: x for k, x in a.items() if k != 'pos'}, {k: x for k, x in b2.items() if k != 'pos'})
        # every other section as it was
        s0, s1 = fl.Save(self.b), fl.Save(out)
        for sec in (fl.STATS,):
            self.assertEqual(s0.text(sec), s1.text(sec))
        # the same again changes nothing
        again, log2 = garage.apply(out, ch)
        self.assertEqual((again, log2), (out, []))

    def test_refuel_only_keeps_the_cost_and_the_damage(self):
        out, _log = garage.apply(self.b, {'experimental': True, 'condition': [{'key': '00003001', 'refuel': True}]})
        a = {v['key']: v for v in garage.read(out)['vehicles']}['00003001']
        self.assertEqual(a['condition'], {'fuel': 1.0, 'dirt': 0.5, 'damaged': True})
        self.assertEqual(a['repairCost'], 785)

    def test_refusals(self):
        def code(ch):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, ch)
            return str(e.exception)
        self.assertEqual(code({'condition': [{'key': '00003001', 'repair': True}]}), 'experimental_only')
        self.assertEqual(code({'experimental': True, 'condition': [{'key': '00003002', 'repair': True}]}), 'read_only')
        self.assertEqual(code({'experimental': True, 'condition': [{'key': '0000beef', 'repair': True}]}), 'stale_item')
        for bad in ({'key': '00003001'}, {'key': '00003001', 'repair': 1}, {'key': '00003001', 'repair': True, 'paint': True},
                    {'repair': True}, {'key': 'xyz', 'repair': True}):
            self.assertEqual(code({'experimental': True, 'condition': [bad]}), 'bad_request', bad)
        self.assertEqual(code({'experimental': True, 'condition': {'key': '00003001'}}), 'bad_request')
        self.assertEqual(code({'experimental': True, 'condition': [{'key': '00003001', 'repair': True},
                                                                   {'key': '00003001', 'clean': True}]}), 'bad_request')

    def test_a_car_taken_out_in_the_same_edit_is_skipped(self):
        out, log = garage.apply(self.b, {'experimental': True, 'remove': ['00003001'],
                                         'condition': [{'key': '00003001', 'repair': True}]})
        self.assertIn({'skipped': 'removed', 'step': 'condition'}, [{k: x[k] for k in ('skipped', 'step')} for x in log if 'skipped' in x])
        self.assertNotIn('00003001', {v['key'] for v in garage.read(out)['vehicles']})


class StudioDataStats(unittest.TestCase):
    def test_new_handling_fields(self):
        d = json.loads(DATA.read_text('utf-8'))
        cars = d['cars']
        banshee = cars['%08x' % J('banshee')]['h']
        self.assertEqual((banshee['torque'], banshee['drive']), (484, 0))
        self.assertEqual(cars['%08x' % J('sultan')]['h']['drive'], 0.24)            # all four wheels
        self.assertEqual(cars['%08x' % J('chavosxs')]['h']['drive'], 1)              # front-wheel drive
        hs = [c['h'] for c in cars.values() if 'h' in c]
        self.assertGreater(sum(1 for h in hs if 'torque' in h), 250)
        self.assertTrue(all(0 <= h['drive'] <= 1 for h in hs if 'drive' in h))
        self.assertTrue(all(h['tractionLoss'] > 0 for h in hs if 'tractionLoss' in h))
        gen = (ROOT / 'tools' / 'gen_studiocars.py').read_text('utf-8')
        self.assertIn('81b322e1', gen)
        self.assertIn('fDriveBias', gen)


SCRIPT = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const js = fs.readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, nf = new Intl.NumberFormat('en'), riskTag = () => '<span class="risk"></span>', ic = n => `<i data-ic="${n}"></i>`;
const car = (torque, mass, drag, brake, extra) => ({h: {torque, mass, drag, brake, rpm: 6000, gears: 5, drive: 0, ...extra}});
const SD = {d: {cars: {a1: car(200, 1800, 5, 0.3), a2: car(300, 1600, 5, 0.4), a3: car(400, 1500, 5, 0.5), a4: car(500, 1400, 5, 0.6),
  a5: car(600, 1300, 5, 0.7, {drive: 0.3}), plane: car(1, 3000, 5, 0.1, {gears: 0}), fwd: car(250, 1200, 5, 0.35, {drive: 1}), none: {o: {}}}}};
const stData = () => SD.d, stCarData = m => SD.d.cars[m] || null;
const S = {garage: {f: {perfWords: {'2d588206': ['engine', 4], '1046941c': ['engine', 2], '20d4dd0a': ['transmission', 3],
  '03b0dbd7': ['induction', 'turbo'], '587b20f4': ['boost', 'nitrous'], '1b6f6504': ['boost', 'kers']}}}};
let EXP = false;
const draft = {mods: {}, upgrades: {}, condition: {}};
const gaDraft = () => draft, gaExpOn = () => EXP, gePicks = () => ({});
eval(take('  const VS_ADD =', "  // ---- EXPCODES' FORK: STUDIO LISTS").replace(/^  const /gm, '  var '));

// levels: the record's, the Mod shop's picks over them (a blower or Stock back to stock), the quick upgrades last
const base = {engine: 2, transmission: 0, induction: null, boost: 'nitrous'};
assert.deepEqual(vsLevels('f', base, {}), base);
assert.deepEqual(vsLevels('f', base, {engine: '2d588206', boost: null}), {engine: 4, transmission: 0, induction: null, boost: null});
assert.deepEqual(vsLevels('f', base, {engine: '', induction: 'deadbeef'}), {engine: 0, transmission: 0, induction: null, boost: 'nitrous'});
assert.deepEqual(vsLevels('f', null, {}, ['turbo', 'transmission', 'nitrous']), {engine: 0, transmission: 3, induction: 'turbo', boost: 'nitrous'});
assert.deepEqual(vsLevels('f', null, {engine: '20d4dd0a'}), {engine: 0, transmission: 0, induction: null, boost: null});   // a word of another slot

// the pool: land vehicles with an engine and driven wheels (no plane, no car without handling)
assert.equal(VS_POOL(SD.d.cars.plane.h), false);
assert.equal(vsBars('none', null), null);
const stock = vsBars('a3', null);
assert.deepEqual(stock.map(b => b.k), ['speed', 'accel', 'brake']);
assert.ok(stock.every(b => b.base === b.now && b.base > 2 && b.base < 100));
assert.ok(vsBars('a5', null).every(b => b.base === 100));
// upgrades move top speed and acceleration, never braking
const up = vsBars('a3', {engine: 4, transmission: 3, induction: 'turbo'});
assert.ok(up[0].now > up[0].base && up[1].now > up[1].base);
assert.equal(up[2].now, up[2].base);
assert.ok(vsBars('a3', {boost: 'nitrous'}).every(b => b.now === b.base));      // a boost is not on the bars
// the panel: an estimate, traction not estimated, the drive and what is fitted
let html = vsUi('a3', {engine: 4, induction: 'turbo', boost: 'kers'});
assert.ok(html.includes('Estimate') && html.includes(VS_NOTE) && html.includes(VS_TRACTION));
assert.ok(html.includes('Rear wheels') && html.includes('Engine stage 4') && html.includes('Turbo') && html.includes('KERS boost'));
assert.ok(html.includes('A boost is a short burst, not on the bars.'));
assert.ok(vsUi('fwd', null).includes('Front wheels') && vsUi('a5', null).includes('All four wheels'));
assert.ok(vsUi('a3', null).includes('No performance upgrades fitted.'));
assert.equal(vsUi('none', null), '');
// the Garage: a parked car's record, its Mod shop picks and quick upgrades
draft.mods.k1 = {engine: '2d588206'}; draft.upgrades.k1 = ['turbo'];
html = gaStatsCtl('f', {key: 'k1', model: 'a3', perf: {engine: 0, transmission: 0, induction: null, boost: null}});
assert.ok(html.startsWith('<div class="ga-mod-sec vs-card">') && html.includes('Engine stage 4') && html.includes('Turbo'));
assert.equal(gaStatsCtl('f', {key: 'k2', model: 'a3', perf: null}), '');

// condition: read only without Experimental, ticks with it, and a parked car says why there is nothing
const v = {key: 'k3', model: 'a3', condition: {fuel: 0.4, dirt: 0.5, damaged: true}, conditionEdit: true, repairCost: 785};
html = gaCondCtl('f', v);
assert.ok(html.includes('40%') && html.includes('50%') && html.includes('Damaged') && html.includes('$785'));
assert.equal((html.match(/disabled/g) || []).length, 3);
assert.ok(html.includes('Turn on Experimental to repair, refuel and clean this car.'));
EXP = true;
html = gaCondCtl('f', v);
assert.equal((html.match(/ disabled/g) || []).length, 0);
assert.ok(html.includes('data-ga-cond="k3" data-ga-cond-f="repair"'));
html = gaCondCtl('f', {...v, condition: {fuel: 1, dirt: 0, damaged: false}, repairCost: null});
assert.equal((html.match(/ disabled/g) || []).length, 3);                          // nothing to do on a clean, full, whole car
html = gaCondCtl('f', {key: 'k4', condition: null, conditionWhy: 'parked', repairCost: 410});
assert.ok(html.includes(GA_COND_WHY.parked) && html.includes('$410') && !html.includes('data-ga-cond'));
assert.equal(gaCondCtl('f', {key: 'k5', condition: null, conditionWhy: 'no_record'}), '');
assert.ok(gaCondOk({repair: true}) && !gaCondOk({repair: false}) && !gaCondOk(null));
console.log('ok');
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageBehaviour(unittest.TestCase):
    def test_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        self.assertIn('ok', r.stdout)


class PageWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')

    def test_wiring(self):
        app = self.app
        self.assertIn('...(condition.length ? {condition, experimental: true} : {})', app)
        self.assertIn("if (Object.keys(g.condition || {}).length) return true;", app)      # gaNeedsExp
        self.assertIn('g.condition ||= {}', app)
        self.assertIn('+ Object.keys(g?.condition || {}).length', app)                     # gaCount
        self.assertIn('(e.condition || []).map(c => [c.key, !!c.repair, !!c.refuel, !!c.clean]).sort()', app)   # gaSig
        self.assertIn('const statsHtml = gaStatsCtl(file, v);', app)
        self.assertIn('const condHtml = gaCondCtl(file, v);', app)
        self.assertIn("if (a === 'ga-lmore')", app)
        self.assertIn('${stStatsUi(s, car)}', app)
        self.assertIn("else if (SD.d && S.tab === 'garage') gaRender();", app)
        self.assertIn('el.dataset.gaCond !== undefined', app)
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        self.assertIn('.vs-bar b', css)

    def test_strings_in_every_language(self):
        app = self.app
        consts = dict(re.findall(r"const (VS_NOTE|VS_TRACTION) = '((?:[^'\\]|\\.)*)'", app))
        why = re.findall(r":\s*'((?:[^'\\]|\\.)*)'", re.search(r"const GA_COND_WHY = \{(.*?)\};", app, re.S).group(1))
        self.assertEqual(len(why), 4)
        new = ['Top speed', 'Acceleration', 'Braking', consts['VS_NOTE'], consts['VS_TRACTION'], 'Estimate', 'Drive',
               'Rear wheels', 'Front wheels', 'All four wheels', 'No performance upgrades fitted.',
               'A boost is a short burst, not on the bars.', 'Engine stage {0}', 'Transmission level {0}', 'Supercharger',
               'Nitrous boost', 'KERS boost', *why, 'Condition', 'Repair bill on this car:', 'Fuel', 'Damaged', 'No damage',
               'Repair bill', 'Repair', 'Refuel', 'Clean', 'Nothing to do', 'Will do', 'Do it', 'Repair, refuel and clean',
               'Repair, refuel and clean write the car’s record the way the game’s own repair does, the fuel full and the dirt '
               'off. Experimental, not tested on a PS5.',
               'Turn on Experimental to repair, refuel and clean this car. Not tested on a PS5.', 'Condition and performance',
               'Looking up this car’s handling…', 'As it is', 'Repaired', 'Fuel full']
        for s in new:
            self.assertIn(s.replace('{0}', '${'), app.replace('${L.engine}', '${').replace('${L.transmission}', '${')
                          if '{0}' in s else app)
            self.assertNotIn('—', s)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (lang, s[:40]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))
                self.assertEqual(re.findall(r'\{\d\}', d[s]), re.findall(r'\{\d\}', s), (lang, s[:40]))


if __name__ == '__main__':
    unittest.main()
