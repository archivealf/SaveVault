# Save Garage - GNU GPL v3 with the additional terms in NOTICE. See LICENSE.
"""BODY ARMOUR GRADES (garage.py; RH-J3 on PR #395, 13 Dec, Xbox Series X). Body armour _01 and _02 let bullets
through (an untouched Windsor Drop's factory _01), and so did _04 alone; _03 stopped them. Make Bulletproof puts _03
in place of _01 or _02, adds _03 next to an _04, and Turn off puts the model's factory grade back."""
import pathlib
import shutil
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))

import nodescript
from test_garage_trunks_add_157 import base_save
from test_vehicle_protection import record, change, OTHER, GLASS, TYRES, BODY
import featurelib as fl
import garage as g

LOW01, LOW02, HIGH04 = 0xcdfb47ab, 0xdb37e224, 0x06f8b9a9


def car(model, *parts):
    return base_save([dict(model=model, key=0x1001, spot=0, words=OTHER + parts)])


class BodyGrades(unittest.TestCase):
    def test_grade_names(self):
        self.assertEqual(g.J('cmn_body_armour_statmod_bulletproof_01') & g.M32, LOW01)
        self.assertEqual(g.J('cmn_body_armour_statmod_bulletproof_02') & g.M32, LOW02)
        self.assertEqual(g.BODY_LOW, (LOW01, LOW02))
        self.assertEqual(g._factory_body(g.J('windsor2')), LOW01)      # the Windsor Drop's factory body armour
        self.assertIsNone(g._factory_body(g.J('furia')))

    def test_factory_01_gets_03_in_its_place_and_off_restores_it(self):
        src = car('windsor2', GLASS, LOW01, TYRES)                    # an untouched Windsor Drop: glass, _01, tyres
        v, = g.read(src)['vehicles']
        self.assertEqual(v['protection'], ['glass', 'tyres'])         # _01 is not bulletproof
        self.assertTrue(v['protectionWeak'] and v['protectionEdit'])
        on, log = change(src, True)
        self.assertEqual(g.record_words(record(on)), OTHER + (GLASS, BODY, TYRES))   # _03 where _01 stood, no _01
        self.assertTrue(log)
        got, = g.read(on)['vehicles']
        self.assertEqual(got['protection'], ['glass', 'tyres', 'body'])
        self.assertFalse(got['protectionWeak'])
        self.assertEqual(change(on, True), (on, []))
        off, _ = change(on, False)
        self.assertEqual(g.record_words(record(off)), OTHER + (LOW01,))  # the factory _01 back, glass and tyres out
        self.assertEqual(record(change(src, False)[0]), record(off))
        stacked, _ = change(src, 'stack')
        words = g.record_words(record(stacked))
        self.assertNotIn(LOW01, words)
        self.assertEqual(words[:len(OTHER) + 3], OTHER + (GLASS, BODY, TYRES))
        self.assertEqual(record(change(stacked, True)[0]), record(on))
        self.assertEqual(g.record_words(record(change(stacked, False)[0])), OTHER + (LOW01,))

    def test_02_and_01_next_to_03(self):
        on, _ = change(car('furia', LOW02, GLASS), True)
        self.assertEqual(g.record_words(record(on)), OTHER + (BODY, GLASS, TYRES))
        # a car 1.61.0 gave _03 next to its _01: on drops the _01, off keeps the car's own _01
        both = car('windsor2', GLASS, LOW01, TYRES, BODY)
        self.assertEqual(g.read(both)['vehicles'][0]['protection'], ['glass', 'tyres', 'body'])
        self.assertEqual(g.record_words(record(change(both, True)[0])), OTHER + (GLASS, TYRES, BODY))
        self.assertEqual(g.record_words(record(change(both, False)[0])), OTHER + (LOW01,))

    def test_04_alone_is_not_bulletproof(self):
        src = car('furia', GLASS, TYRES, HIGH04)
        v, = g.read(src)['vehicles']
        self.assertEqual(v['protection'], ['glass', 'tyres'])
        self.assertTrue(v['protectionWeak'] and v['protectionEdit'])
        self.assertFalse(v['protectionStacked'])
        on, _ = change(src, True)
        self.assertEqual(g.record_words(record(on)), OTHER + (GLASS, TYRES, HIGH04, BODY))   # _03 added next to _04
        got, = g.read(on)['vehicles']
        self.assertEqual(got['protection'], ['glass', 'tyres', 'body'])
        self.assertTrue(got['protectionEdit'] and not got['protectionWeak'])
        self.assertEqual(change(on, True), (on, []))
        self.assertEqual(record(change(on, False)[0]), record(car('furia')))

    def test_add_of_a_factory_01_build(self):
        add = dict(model=fl.hexid(g.J('windsor2')), spot='72254fb4:0', record='donor', plate='LAB 123')
        plain, _ = g.apply(base_save(), dict(experimental=True, add=[add]))
        v, = g.read(plain)['vehicles']
        self.assertTrue(v['protectionWeak'])
        queued, _ = g.apply(base_save(), dict(experimental=True, add=[dict(add, bulletproof=True)]))
        got, = g.read(queued)['vehicles']
        self.assertEqual(got['protection'], ['glass', 'tyres', 'body'])
        key = int(got['key'], 16)
        before, after = g.record_words(record(plain, key)), g.record_words(record(queued, key))
        self.assertEqual(after, tuple(BODY if w == LOW01 else w for w in before))
        off, _ = change(queued, False, got['key'])
        self.assertEqual(g.record_words(record(off, key)), tuple(w for w in before if w not in g.PROTECTION_WORDS))

    def test_refusals(self):
        for parts in ((LOW01, LOW02), (LOW01, LOW01)):
            src = car('furia', *parts)
            self.assertFalse(g.read(src)['vehicles'][0]['protectionEdit'])
            with self.assertRaises(fl.FeatureError):
                change(src, True)
        with self.assertRaisesRegex(fl.FeatureError, 'mod_slot_locked'):
            change(car('windsor2', LOW01), True, mmSwaps=[dict(key='00001001', drop=['cdfb47ab'])])


@unittest.skipUnless(shutil.which('node'), 'Node is needed for the Garage page')
class WeakNote(unittest.TestCase):
    def test_note(self):
        script = r"""
const assert = require('node:assert/strict'), js = require('fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b, js.indexOf(a)));
const v = {key: '00001001', guid: 'old', protectionEdit: true, protection: ['glass', 'tyres'], protectionWeak: true};
const S = {ga: {}, drafts: {}, garage: {f: {vehicles: [v]}}}, draftOf = f => S.drafts[f] ||= {};
const esc = String, T = String, ic = String, geModsOk = () => null, riskTag = () => '', gaTidy = () => {};
const gaIndex = () => ({byId: new Map()}), gaExpOn = () => true;
eval(take('  const gaDraft =', '  // a plate as read()') + take('  const GA_BP_WHAT =', '  function gaLooseMore') +
     take('  const stBpSnap =', '  const stSame =') + `
const note = 'In players’ tests, bullets went through the body armour grade this car has.';
assert.ok(gaBulletproofCtl('f', v).includes(note));
assert.ok(gaBulletproofCtl('f', v).includes(' data-partial'));
assert.ok(stArmorUi({file: 'f'}, {kind: 'car', v}).includes(note));
v.protectionWeak = false;
assert.ok(!gaBulletproofCtl('f', v).includes(note));
assert.ok(!stArmorUi({file: 'f'}, {kind: 'car', v}).includes(note));
`);
"""
        result = nodescript.run(['node', '-e', script, str(ROOT / 'ui/app.js')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
