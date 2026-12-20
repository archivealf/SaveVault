# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""#523 (StackTheFennec): the police-spec control in Customize.

A) The section heading named the Police look, but the control under it toggles the Police spec (g.specs / specEdit).
   The heading is "Police spec for this car" now, with the Police spec toggle and its risk tag unchanged.
B) The engine emits specWhy alongside specEdit: when the model has a police spec but this car's record can't take the
   switch (specEdit false), the control used to vanish with no reason. Now, when the model has a police spec
   (catalogue policeSpec), it says why: not_parked / no_record points to parking the car in a garage spot (an existing,
   already-translated line); layout / shared says the record isn't the shape the game writes. A model with no police
   spec (no_police_spec) still shows nothing."""
import json
import pathlib
import shutil
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW']

NEW_HEAD = 'Police spec for this car'
OLD_HEAD = 'Police look for this car'
NEW_LAYOUT = 'This car’s record isn’t laid out the way the game writes one, so it can’t be switched to the police spec here.'
REUSED = 'Park it in a garage spot in the game, save, then open the save here again.'
# C) a police look (or variant) can also be put on the model's police spec in the one add (garage.py takes police + policeSpec)
PICK_SPEC = 'Also on the police spec'


PAGE = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); assert.ok(i >= 0, 'start '+a); const j = js.indexOf(b, i); assert.ok(j > i, 'end '+b); return js.slice(i, j).replace(/^  const /gm, '  var '); };

const T = x => x, esc = x => String(x), riskTag = () => '<EXP>';
let HASSPEC = true, EXP = false;
var gaExpOn = () => EXP, gaDraft = () => ({specs: {}});
const S = {garage: {f: {}}};
var gaIndex = () => ({byId: new Map([['M', {model: 'M', policeSpec: HASSPEC}]])});

eval(take('  const GA_PSPEC_NOTE =', '  function gaOwnerCtl('));

const out = {};
// A: a switchable (parked) car shows the toggle under the Police spec heading
out.switch = gaSpecCtl('f', {key: 'k1', model: 'M', specEdit: true, policeSpec: false, specTested: true});
// B: model has a police spec but the record can't be switched
out.notParked = gaSpecCtl('f', {key: 'k2', model: 'M', specEdit: false, specWhy: 'not_parked'});
out.layout = gaSpecCtl('f', {key: 'k3', model: 'M', specEdit: false, specWhy: 'layout'});
// a model with no police spec stays silent, as before
HASSPEC = false;
out.noSpec = gaSpecCtl('f', {key: 'k4', model: 'M', specEdit: false, specWhy: 'no_police_spec'});
HASSPEC = true;
// no key, no control
out.noKey = gaSpecCtl('f', {model: 'M', specEdit: true});
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = nodescript.run(['node', '-e', PAGE, str(UI)], capture_output=True, text=True, timeout=120)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.out = json.loads(p.stdout)

    def test_a_the_heading_is_the_spec_not_the_look(self):
        # the switch control: heading names the Police spec, with the Police spec toggle still there
        self.assertIn(NEW_HEAD, self.out['switch'])
        self.assertNotIn(OLD_HEAD, self.out['switch'])
        self.assertNotIn('Police look', self.out['switch'])
        self.assertIn('data-ga-pspec="k1"', self.out['switch'])
        self.assertIn('> Police spec</label>', self.out['switch'])

    def test_b_a_reason_shows_when_the_spec_cannot_be_switched(self):
        # not parked in a garage spot: the existing, translated parking line, and no toggle
        self.assertIn(NEW_HEAD, self.out['notParked'])
        self.assertIn(REUSED, self.out['notParked'])
        self.assertNotIn('data-ga-pspec', self.out['notParked'])
        # an odd record layout: the layout line
        self.assertIn(NEW_LAYOUT, self.out['layout'])
        self.assertNotIn('data-ga-pspec', self.out['layout'])

    def test_b_no_police_spec_model_stays_silent(self):
        self.assertEqual(self.out['noSpec'], '')
        self.assertEqual(self.out['noKey'], '')


PICK_PAGE = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); assert.ok(i >= 0, 'start '+a); const j = js.indexOf(b, i); assert.ok(j > i, 'end '+b); return js.slice(i, j).replace(/^  const /gm, '  var '); };

const T = x => x, esc = x => String(x), riskTag = () => '<EXP>';
let EXP = false;
var gaExpOn = () => EXP;
eval(take('  function gaPickSpec(', '  // an aircraft called with ScooterBrothers'));

const look = {model: 'M', police: true, uid: 1};
const M = {model: 'M', policeSpec: true, policeSpecTested: false};
const out = {};
// a model whose spec a PS5 has shown: enabled, no experimental tag
out.tested = gaPickSpec('f', 'k', {model: 'M', police: true, uid: 2}, {model: 'M', policeSpec: true, policeSpecTested: true});
// untested model, Experimental off: the box is disabled and carries the experimental tag
out.heldOff = gaPickSpec('f', 'k', look, M);
// untested model, Experimental on: enabled, still tagged experimental
EXP = true; out.expOn = gaPickSpec('f', 'k', look, M); EXP = false;
// already on the spec: checked and never disabled (turning it back off needs no Experimental)
out.on = gaPickSpec('f', 'k', {model: 'M', police: true, policeSpec: true, uid: 3}, M);
// not a police look, or a model without a police spec: no control
out.plain = gaPickSpec('f', 'k', {model: 'M', uid: 4}, M);
out.noSpec = gaPickSpec('f', 'k', look, {model: 'M', policeSpec: false});
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
class ThePickSpecBox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = nodescript.run(['node', '-e', PICK_PAGE, str(UI)], capture_output=True, text=True, timeout=120)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.out = json.loads(p.stdout)

    def test_a_police_look_offers_the_spec_box(self):
        for key in ('tested', 'heldOff', 'expOn', 'on'):
            self.assertIn('data-ga-pick-pspec="k"', self.out[key], key)
            self.assertIn(PICK_SPEC, self.out[key], key)

    def test_experimental_gating(self):
        # PS5-tested spec: enabled, no experimental tag
        self.assertNotIn('disabled', self.out['tested'])
        self.assertNotIn('<EXP>', self.out['tested'])
        # untested spec with Experimental off: disabled and tagged
        self.assertIn('disabled', self.out['heldOff'])
        self.assertIn('<EXP>', self.out['heldOff'])
        # untested spec with Experimental on: enabled, still tagged
        self.assertNotIn('disabled', self.out['expOn'])
        self.assertIn('<EXP>', self.out['expOn'])

    def test_already_on_is_checked_and_not_held(self):
        self.assertIn('checked', self.out['on'])
        self.assertNotIn('disabled', self.out['on'])

    def test_no_box_without_a_police_look_or_a_spec(self):
        self.assertEqual(self.out['plain'], '')
        self.assertEqual(self.out['noSpec'], '')


class TheSource(unittest.TestCase):
    def test_the_old_heading_is_gone_and_the_new_one_is_wired(self):
        js = UI.read_text('utf-8')
        self.assertNotIn(OLD_HEAD, js)
        self.assertIn(NEW_HEAD, js)
        self.assertIn(NEW_LAYOUT, js)
        for s in (NEW_HEAD, NEW_LAYOUT, REUSED):
            self.assertNotIn('—', s)
            self.assertNotIn('–', s)

    def test_part_c_is_wired(self):
        js = UI.read_text('utf-8')
        # the pick list renders the box, and the change handler reads its data attribute
        self.assertIn('gaPickSpec(s.file, key, a, m)', js)
        self.assertIn('d.gaPickPspec !== undefined', js)
        # Experimental off keeps the look and drops the exp-only spec rather than the whole pick
        self.assertIn('a.police && a.policeSpec && m && !m.policeSpecTested) delete a.policeSpec', js)
        self.assertNotIn('—', PICK_SPEC)
        self.assertNotIn('–', PICK_SPEC)


class Translations(unittest.TestCase):
    def test_every_language_has_the_new_strings_and_not_the_old(self):
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            self.assertNotIn(OLD_HEAD, d, lang)
            for s in (NEW_HEAD, NEW_LAYOUT, PICK_SPEC):
                self.assertTrue(d.get(s), (lang, s[:40]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))


if __name__ == '__main__':
    unittest.main()
