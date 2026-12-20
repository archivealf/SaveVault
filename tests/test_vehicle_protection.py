# Save Garage - GNU GPL v3 with the additional terms in NOTICE. See LICENSE.
"""Garage #370. Synthetic vehicle records and the inline Make Bulletproof control."""
import itertools
import pathlib
import shutil
import sys
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))

import nodescript
from test_garage_trunks_add_157 import base_save
import copyedits
import featurelib as fl
import garage as g

GLASS, TYRES, BODY = 0xb8f23806, 0x814a5969, 0xf9951ee2           # the grade written first in each group
OLD_TYRES, OLD_BODY = 0x701436fd, 0x06f8b9a9                       # the other grades (kept when the car has them)
LOW_BODY = (0xcdfb47ab, 0xdb37e224)                                # body _01, _02: _03 takes their place
OTHER = (0x11111111, 0xc34221e6, 0x859bdb84, 0x22222222)
FURIA = fl.hexid(g.J('furia'))


def car(*parts, **kw):
    return base_save([dict(model='furia', key=0x1001, spot=0, words=OTHER + parts, **kw)])


def change(data, on, key='00001001', **extra):
    return g.apply(data, dict(experimental=True, bulletproof=[dict(key=key, on=on)], **extra))


def record(data, key=0x1001):
    records = fl.payload(fl.Save(data).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    rec, = [r for r in records if r[g.K_REC_ID] & g.M32 == key]
    raw = g._record_raw(rec)
    assert zlib.crc32(raw) == rec[g.K_REC_CRC] & g.M32
    return raw


class Bulletproof(unittest.TestCase):
    def test_all_combinations_keep_existing_grades(self):
        for glass, tyres, body in itertools.product((None, GLASS), (None, TYRES, OLD_TYRES), (None, BODY, OLD_BODY)):
            with self.subTest(glass=glass, tyres=tyres, body=body):
                present = tuple(w for w in (glass, tyres, body) if w)
                # body counts only with _03: an _04 alone gets _03 next to it (BODY ARMOUR GRADES)
                missing = tuple(w for have, w in zip((glass, tyres, body == BODY), (GLASS, TYRES, BODY)) if not have)
                src = car(*present, signed_crc=True)
                before = record(src)
                view, = g.read(src)['vehicles']
                self.assertEqual(view['protection'], [k for k, w in zip(('glass', 'tyres', 'body'), (glass, tyres, body == BODY)) if w])
                self.assertEqual(view['protectionWeak'], body == OLD_BODY)
                self.assertTrue(view['protectionEdit'])
                after, log = change(src, True)
                raw = record(after)
                self.assertEqual(g.record_words(raw), OTHER + present + missing)
                self.assertEqual(bool(log), bool(missing))
                self.assertEqual(before[4:26], raw[4:26])
                self.assertEqual(before[42 + 4 * len(OTHER + present):], raw[42 + 4 * len(OTHER + present + missing):])
                self.assertEqual(fl.Save(src).text(g.SEC_INV), fl.Save(after).text(g.SEC_INV))
                self.assertEqual(change(after, True), (after, []))
                removed, _ = change(after, False)
                self.assertEqual(record(removed), record(car()))
                self.assertEqual(change(removed, False), (removed, []))

    def test_add_and_edit_are_equivalent(self):
        for model in ('furia', 'thrax', 'patriot3', 'landstalker2', 'azure'):
            with self.subTest(model=model):
                add = dict(model=fl.hexid(g.J(model)), spot='72254fb4:0', record='donor', plate='LAB 123')
                src = base_save()
                plain, _ = g.apply(src, dict(experimental=True, add=[add]))
                v, = g.read(plain)['vehicles']
                for on in (True, False):
                    edited, _ = change(plain, on, v['key'])
                    queued, _ = g.apply(src, dict(experimental=True, add=[dict(add, bulletproof=on)]))
                    self.assertEqual(fl.Save(queued).secs, fl.Save(edited).secs)
                    got, = g.read(queued)['vehicles']
                    self.assertEqual(got['protection'], ['glass', 'tyres', 'body'] if on else [])
                    self.assertEqual(got['plate'], v['plate'])
                self.assertEqual(g.apply(src, dict(experimental=True, add=[add]))[0], plain)

    def test_mixed_edit_and_copy(self):
        src = car(OLD_TYRES, street=True)
        add = dict(model=fl.hexid(g.J('thrax')), record='donor', spot='72254fb4:1', bulletproof=True)
        out, _ = change(src, True, add=[add], owners=[dict(key='00001001', owner='lucia')],
                        mmSwaps=[dict(key='00001001', put=['beef1234'])])
        self.assertEqual(g.record_words(record(out)), OTHER + (OLD_TYRES, 0xbeef1234, GLASS, BODY))
        cars = g.read(out)['vehicles']
        self.assertEqual(len(cars), 2)
        self.assertEqual(next(v['owner'] for v in cars if v['key'] == '00001001'), 'lucia')
        self.assertTrue(all(len(v['protection']) == 3 for v in cars))
        copied = copyedits._garage(base_save(), dict(add=[add], experimental=True,
                                                     bulletproof=[dict(key='00001001', on=True)]), [])
        self.assertNotIn('bulletproof', copied)
        self.assertTrue(copied['experimental'])
        self.assertTrue(copied['add'][0]['bulletproof'])
        self.assertEqual(len(g.read(g.apply(base_save(), copied)[0])['vehicles'][0]['protection']), 3)

    def test_stack_standard_and_tsunami_zorrusso(self):
        src = base_save()
        model = fl.hexid(g.J('zorrusso'))
        tsunami, = [s for s in g.read(src)['standouts'] if s['model'] == model and s['name'] == 'Tsunami Zorrusso']
        for extra, first in (({}, TYRES), (dict(standout=tsunami['preset']), TYRES)):   # the Tsunami's own run-flats
            with self.subTest(build=extra):
                add = dict(model=model, record='donor', spot='72254fb4:0', **extra)
                def build(mode):
                    return g.apply(src, dict(experimental=True, add=[dict(add, bulletproof=mode)]))[0]
                single, queued = build(True), build('stack')
                v, = g.read(single)['vehicles']
                key = int(v['key'], 16)
                self.assertFalse(v.get('protectionStacked'))
                stacked, log = change(single, 'stack', v['key'])
                self.assertEqual(fl.Save(queued).secs, fl.Save(stacked).secs)
                self.assertIn('5', log[-1]['to'])
                saved, = g.read(stacked)['vehicles']
                self.assertTrue(saved['protectionEdit'] and saved['protectionStacked'])
                self.assertEqual(saved['protection'], ['glass', 'tyres', 'body'])
                before, after = g.record_words(record(single, key)), g.record_words(record(stacked, key))
                self.assertIn(first, before)
                self.assertEqual(after[:len(before)], before)
                self.assertCountEqual([w for w in after if w in g.PROTECTION_WORDS],
                                      [GLASS, TYRES, OLD_TYRES, BODY, OLD_BODY])
                self.assertEqual(fl.Save(single).text(g.SEC_INV), fl.Save(stacked).text(g.SEC_INV))
                self.assertEqual(change(stacked, 'stack', v['key']), (stacked, []))
                for mode in (True, False):
                    reverted, _ = change(stacked, mode, v['key'])
                    self.assertEqual(record(reverted, key), record(build(mode), key))

    def test_stack_preserves_existing_grades_and_checks_input(self):
        for parts in ((), (GLASS,), (OLD_TYRES,), (GLASS, OLD_TYRES, OLD_BODY), (BODY, TYRES, GLASS)):
            with self.subTest(parts=parts):
                src = car(*parts, street=True)
                stacked, _ = change(src, 'stack')
                self.assertEqual(record(change(stacked, True)[0]), record(change(src, True)[0]))
                self.assertEqual(record(change(stacked, False)[0]), record(car(street=True)))
        with self.assertRaisesRegex(fl.FeatureError, 'experimental_only'):
            g.apply(car(), dict(bulletproof=[dict(key='00001001', on='stack')]))
        for mode in ('STACK', 'single', 1, ['stack'], None):
            with self.subTest(mode=mode), self.assertRaises(fl.FeatureError):
                change(car(), mode)
        for parts in ((GLASS, TYRES, OLD_TYRES, BODY, BODY), (GLASS, TYRES, OLD_TYRES, BODY, OLD_BODY, OLD_BODY)):
            self.assertFalse(g.read(car(*parts))['vehicles'][0]['protectionEdit'])
            with self.assertRaises(fl.FeatureError):
                change(car(*parts), 'stack')
        with self.assertRaises(fl.FeatureError):
            change(car(), 'stack', mmSwaps=[dict(key='00001001', put=['701436fd'])])
        add = dict(model=FURIA, spot='72254fb4:0', record='donor', bulletproof='stack')
        copied = copyedits._garage(base_save(), dict(experimental=True, add=[add]), [])
        self.assertEqual(copied['add'][0]['bulletproof'], 'stack')

    def test_refusals(self):
        src = car()
        entry = dict(key='00001001', on=True)
        for bad in ([entry, entry], [dict(entry, on=1)], [dict(entry, on='yes')], [dict(entry, key=0)],
                    [dict(entry, key='badbad00')], [dict(entry, put=['ffffffff'])], None, {}):
            with self.subTest(bad=bad), self.assertRaises(fl.FeatureError):
                g.apply(src, dict(experimental=True, bulletproof=bad))
        with self.assertRaisesRegex(fl.FeatureError, 'experimental_only'):
            g.apply(src, {'bulletproof': [entry]})
        for args in (dict(record='none', bulletproof=True), dict(bulletproof=1), dict(bulletproof={}),
                     dict(bulletproof=True, mmswap=dict(put=['06f8b9a9']))):
            with self.subTest(args=args), self.assertRaises(fl.FeatureError):
                g.apply(base_save(), dict(experimental=True, add=[dict(model=FURIA, **args)]))
        with self.assertRaisesRegex(fl.FeatureError, 'experimental_only'):
            g.apply(base_save(), dict(add=[dict(model=FURIA, bulletproof=True)]))
        for args in (dict(mmSwaps=[dict(key=entry['key'], drop=['701436fd'])]),
                     dict(mods=[dict(key=entry['key'], set={'bumper_f': 'b8f23806'}, force=True)])):
            with self.assertRaisesRegex(fl.FeatureError, 'mod_slot_locked'):
                change(src, True, **args)
        for parts in [(GLASS, GLASS), (TYRES, OLD_TYRES), (BODY, BODY), LOW_BODY, (LOW_BODY[0], LOW_BODY[0])]:
            dup = car(*parts)
            self.assertFalse(g.read(dup)['vehicles'][0]['protectionEdit'])
            with self.assertRaises(fl.FeatureError):
                change(dup, True)

    def catalogue_builds(self):
        for mh in g.MODELS:
            d = g._donor(mh, False)
            if d and mh not in g.HELD_BACK:
                yield mh, 'stock', d
        for (mh, preset), recipe in g.standout.offered():
            try:
                d = g._standout_build(mh, preset, recipe)
            except fl.FeatureError:  # read() omits unavailable builds
                continue
            yield mh, preset, d
        for mh in g.police_models():
            yield mh, 'police', g._police_build(mh)
        for key, variant in g.gpv.BY_KEY.items():
            mh = variant['model']
            yield mh, key, g._police_build(mh, key)
        for mh, edition in g.EDITIONS.items():
            if edition['donor']:
                yield mh, 'edition', edition['donor']

    def test_catalogue(self):
        groups = ((GLASS,), (TYRES, OLD_TYRES), (BODY, OLD_BODY))
        for mh, build, d in self.catalogue_builds():
            with self.subTest(model=fl.hexid(mh), build=build):
                original = g._record_raw_bytes(d, key=1234)
                before = g.record_words(original[0])
                self.assertEqual(g._build_protection(d).get('protection', []), g._protection(before))
                low = next((w for w in before if w in LOW_BODY), None)
                placed = tuple(BODY if w == low and BODY not in before else w for w in before if w != low or BODY not in before)
                extra = tuple(group[0] for group in groups[:2] if not set(group).intersection(before)) + \
                    (() if BODY in placed else (BODY,))
                bare = tuple(w for w in before if not any(w in group for group in groups))
                for on, expected in ((True, placed + extra), (False, bare)):
                    raw, crc = g._record_raw_bytes(dict(d, bulletproof=on), key=1234)
                    self.assertEqual(zlib.crc32(raw), crc & g.M32)
                    self.assertEqual(g.record_words(raw), expected)
                stacked, crc = g._record_raw_bytes(dict(d, bulletproof='stack'), key=1234)
                self.assertEqual(zlib.crc32(stacked), crc & g.M32)
                words = g.record_words(stacked)
                self.assertEqual(words[:len(placed)], placed)
                self.assertCountEqual([w for w in words if w in g.PROTECTION_WORDS],
                                      [GLASS, TYRES, OLD_TYRES, BODY, OLD_BODY])
                self.assertEqual(g._protection_words(words, True), list(placed + extra))
                self.assertEqual(g._protection_words(words, False, low), list(bare))
                self.assertEqual(g._record_raw_bytes(d, key=1234), original)


@unittest.skipUnless(shutil.which('node'), 'Node is needed for the Garage page')
class BulletproofPage(unittest.TestCase):
    def test_mixed_full_reset_and_restore(self):
        script = r"""
const assert = require('node:assert/strict'), js = require('fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b, js.indexOf(a)));
const v = {key: '00001001', guid: 'old', protectionEdit: true};
const S = {ga: {}, drafts: {}, garage: {f: {vehicles: [v]}}}, draftOf = f => S.drafts[f] ||= {};
const esc = String, T = String, ic = String, geModsOk = () => null, riskTag = () => '<span>Experimental, not tested on a PS5 yet</span>';
const gaIndex = () => ({byId: new Map([['3e3d1f59', {donor: {protection: ['tyres']}}]])});
let exp = true;
const gaExpOn = () => exp;
eval(take('  const gaDraft =', '  // a plate as read()') +
     take('  const GA_BP_WHAT =', '  function gaLooseMore') + `
const g = gaDraft('f'), draw = () => gaBulletproofCtl('f', v);
for (let mask = 0; mask < 8; mask++) {
  v.protection = ['glass', 'tyres', 'body'].filter((k, i) => mask & (1 << i));
  assert.equal((draw().match(/type="checkbox"/g) || []).length, 1);
  for (const label of ['Bulletproof windows', 'Run-flat tyres', 'Body armour']) assert.ok(draw().includes(label));
  assert.ok(draw().includes('Tested on an Xbox by players, not yet on a PS5.'));
  assert.ok(draw().includes('Experimental, not tested'));
  assert.equal(draw().includes(' checked'), mask === 7);
  assert.equal(draw().includes(' data-partial'), mask > 0 && mask < 7);
  for (const on of [true, false, 'stack']) {
    gaBulletproofPick('f', 'car-old', on);
    const edit = gaEdit(g);
    if (on === 'stack') {
      assert.ok(draw().includes('Stacked · 5/5'));
      assert.ok(draw().includes('Use one grade'));
      assert.ok(draw().includes('higher strength rating with all five parts than with one grade of each'));
      assert.equal((draw().match(/×2/g) || []).length, 2);
    }
    if (on !== 'stack' && mask === (on ? 7 : 0)) assert.equal(edit, null);
    else {
      assert.deepEqual(edit, {bulletproof: [{key: v.key, on}], experimental: true});
      const same = {}, other = {};
      gaMerge(same, edit, true);
      gaMerge(other, edit, false);
      assert.deepEqual(gaEdit(same.garage), edit);
      assert.equal(gaEdit(other.garage), null);
    }
    gaBulletproofPick('f', 'car-old', null);
    assert.equal(gaEdit(g), null);
  }
}
v.protectionStacked = true;
assert.ok(draw().includes('Stacked · 5/5'));
gaBulletproofPick('f', 'car-old', 'stack');
assert.equal(gaEdit(g), null);
gaBulletproofPick('f', 'car-old', true);
assert.equal(gaEdit(g).bulletproof[0].on, true);
assert.ok(draw().includes('Full · 3/3'));
gaBulletproofPick('f', 'car-old', false);
assert.equal(gaEdit(g).bulletproof[0].on, false);
gaBulletproofPick('f', 'car-old', null);
assert.equal(gaEdit(g), null);
v.protectionStacked = false;
const box = {};
gaBulletproofMount({querySelectorAll: () => [box]});
assert.equal(box.indeterminate, true);
v.protectionEdit = false;
assert.ok(draw().includes(' disabled'));
gaBulletproofPick('f', 'car-old', false);
assert.equal(gaEdit(g), null);
const a = gaPut(g, {model: '3e3d1f59', record: 'donor'});
assert.ok(gaBulletproofCtl('f', null, a).includes(' data-partial'));
for (const on of [true, false, 'stack']) {
  gaBulletproofPick('f', 'add-' + a.uid, on);
  const edit = gaEdit(g), d = {};
  assert.equal(edit.add[0].bulletproof, on);
  assert.equal(edit.experimental, true);
  gaMerge(d, edit, true);
  assert.deepEqual(gaEdit(d.garage), edit);
}
gaBulletproofPick('f', 'add-' + a.uid, null);
assert.ok(!('bulletproof' in gaEdit(g).add[0]));
a.record = 'none';
assert.ok(gaBulletproofCtl('f', null, a).includes(' disabled'));
assert.ok(!gaBulletproofCtl('f', null, a).includes('Stack both grades'));
assert.ok(!gaBulletproofCtl('f', null, a).includes('higher strength rating'));
exp = false;
assert.equal(draw(), '');
assert.equal(gaBulletproofCtl('f', null, a), '');
`);
"""
        result = nodescript.run(['node', '-e', script, str(ROOT / 'ui/app.js')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_studio_row_is_the_garage_pick(self):
        """The Car Editor Studio's Bulletproof row (after PR #395 by RH-J3) writes the Garage's own pick, with Undo."""
        script = r"""
const assert = require('node:assert/strict'), js = require('fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b, js.indexOf(a)));
const v = {key: '00001001', guid: 'old', protectionEdit: true, protection: ['tyres']};
const S = {ga: {}, drafts: {}, garage: {f: {vehicles: [v]}}}, draftOf = f => S.drafts[f] ||= {};
const esc = String, T = String, ic = String, geModsOk = () => null, riskTag = () => '', gaTidy = () => {};
const gaIndex = () => ({byId: new Map([['3e3d1f59', {donor: {protection: []}}]])});
let exp = true;
const gaExpOn = () => exp;
eval(take('  const gaDraft =', '  // a plate as read()') + take('  const GA_BP_WHAT =', '  function gaLooseMore') +
     take('  const stBpSnap =', '  const stSame =') + `
const s = {file: 'f'}, car = {kind: 'car', v}, g = gaDraft('f');
assert.match(stArmorUi(s, car), /data-act="st-armor" aria-pressed="false">/);
assert.ok(stArmorUi(s, car).includes('Tested on an Xbox by players, not yet on a PS5.'));
const before = stBpSnap(g);
assert.equal(stArmorPick(s, car), true);
assert.equal(g.bulletproof[v.key], true);
assert.match(stArmorUi(s, car), /is-changed[^>]*aria-pressed="true"/);
assert.deepEqual(gaEdit(g), {bulletproof: [{key: v.key, on: true}], experimental: true});
stBpRestore(g, before);                                   // Undo
assert.equal(gaEdit(g), null);
v.protection = ['glass', 'tyres', 'body'];               // fully protected: the row takes it all off
stArmorPick(s, car);
assert.equal(g.bulletproof[v.key], false);
stArmorPick(s, car);                                      // and back to what the save has
assert.equal(v.key in g.bulletproof, false);
const a = gaPut(g, {model: '3e3d1f59', record: 'donor'}), add = {kind: 'add', a};
stArmorPick(s, add);
assert.equal(gaEdit(g).add[0].bulletproof, true);
a.record = 'none';
assert.ok(stArmorUi(s, add).includes(' disabled'));
assert.equal(stArmorPick(s, add), false);
exp = false;
assert.ok(stArmorUi(s, car).includes('Turn on Experimental'));
assert.equal(stArmorPick(s, car), false);
assert.equal(stArmorUi(s, {kind: 'model'}), '');
`);
"""
        result = nodescript.run(['node', '-e', script, str(ROOT / 'ui/app.js')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_studio_wiring(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('${stHmvUi(s, car, X)}\n          ${stArmorUi(s, car)}', app)                  # the studio's Car tab
        self.assertIn("(k === 'car' ? stArmorUi(s, car) : '')", app)                              # and the high-quality one
        self.assertEqual(app.count("if (a === 'st-armor') {"), 2)                                 # each studio's own Undo
        self.assertIn("'ps', 'bp'].every", app)


class Parts(unittest.TestCase):
    """The words are the game's own part names (PR #395 by RH-J3, tests/test_bulletproof_160.py there)."""
    NAMES = {0xb8f23806: 'cmn_windows_statmod_bulletproof_01', 0x814a5969: 'cmn_tyre_armour_statmod_bulletproof_01',
             0x701436fd: 'cmn_tyre_armour_statmod_bulletproof_02', 0xf9951ee2: 'cmn_body_armour_statmod_bulletproof_03',
             0x06f8b9a9: 'cmn_body_armour_statmod_bulletproof_04'}

    def test_words_are_the_game_names(self):
        self.assertEqual(set(self.NAMES), set(g.PROTECTION_WORDS))
        for w, name in self.NAMES.items():
            self.assertEqual(g.J(name) & g.M32, w, name)
        self.assertEqual([grp[0] for grp in g.PROTECTION.values()], [GLASS, TYRES, BODY])


class Languages(unittest.TestCase):
    def test_every_language(self):
        """The control's words in all 14 languages (dev_scratch/i18n/delta_161_bulletproof.py)."""
        import json
        import re
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        consts = dict(re.findall(r"const (GA_BP_WHAT|GA_BP_TESTED|GA_BP_WEAK) = '([^']+)';", app))
        self.assertEqual(len(consts), 3)
        keys = [*consts.values(), 'Make Bulletproof', 'Bulletproof', 'Bulletproof windows', 'Run-flat tyres', 'Body armour',
                'Stack both grades', 'Use one grade', 'Will install', 'Will remove', 'Protection',
                'Players saw a higher strength rating with all five parts than with one grade of each.',
                'Turn on Experimental at the top of the Garage tab to make this car bulletproof.',
                'Both grades of tyres and armour can be stacked from this car in Your garages.']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in keys:
                with self.subTest(lang=f.stem, key=k[:30]):
                    self.assertTrue(d.get(k), k)
                    self.assertNotIn('\u2014', d[k])


if __name__ == '__main__':
    unittest.main()
