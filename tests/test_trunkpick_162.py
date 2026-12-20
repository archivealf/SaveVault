# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.63.0, GitHub #453 (maddoxluebker78): the Trunks tab's Add-commodity dropdown lost the player's pick. Each slot's
dropdown was drawn from one shared option list with no selection kept, so any redraw of the tab (after an Add, a
resize, or a quantity change) snapped every Add-commodity dropdown back to the first option (Marked Bills T5). A player
who had picked Cocaine, then triggered a redraw, would add Marked Bills T5 without noticing ("trunk reverting coke to
Marked Bills T5"). The fix remembers each slot's pick in S.ga.trunkAddc (keyed guid:slot) and marks it selected when the
tab is drawn again. No new user-facing strings (the dropdown labels are the existing commodity names)."""
import shutil
import unittest
from pathlib import Path

import synth  # noqa: F401  (adds engine/ to sys.path)
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
APP = UI.read_text(encoding='utf-8')


class Wiring(unittest.TestCase):
    """The pieces that must stay wired together for the pick to survive a redraw."""

    def test_state_has_a_place_for_the_pick(self):
        self.assertIn('open: {}, trunkAddc: {},', APP)

    def test_the_dropdown_is_drawn_per_slot_and_change_tracked(self):
        # built per slot (not from the shared commOpts) so a stored pick can be marked selected
        self.assertIn('${commOptsFor(`${sel.guid}:${i}`)}', APP)
        self.assertIn('data-ga-tr-addc="${esc(sel.guid)}" data-slot="${i}"', APP)
        # the per-slot builder marks the remembered id selected
        self.assertIn("const want = S.ga.trunkAddc?.[key] || '';", APP)
        self.assertIn("${c.id === want ? ' selected' : ''}", APP)

    def test_the_change_is_remembered_without_a_redraw(self):
        self.assertIn('if (d.gaTrAddc !== undefined) {', APP)
        self.assertIn('(S.ga.trunkAddc ||= {})[`${d.gaTrAddc}:${Number(d.slot)}`] = el.value;', APP)
        # the change dispatcher reaches gaTrunkChange for the dropdown
        self.assertIn('el.dataset.gaTrAddc !== undefined) gaTrunkChange(el)', APP)


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };

const esc = s => String(s), nf = {format: n => String(n)};
const cat = {commodities: [
  {id: 'faef2a6a', label: 'Marked Bills T5', unitValue: 1600},
  {id: 'c0c01234', label: 'Cocaine', unitValue: 900},
  {id: 'wee0d000', label: 'Weed', unitValue: 400},
]};
const S = {slot: 'f', ga: {trunkAddc: {}}, garage: {f: {}}};
const slotOf = () => ({file: 'f'});

eval((line('    const commOptsFor =') + grab('gaTrunkChange')).replace(/const commOptsFor/, 'var commOptsFor'));

const out = {};
// a fresh draw with no pick yet: nothing is marked selected (the browser shows the first option, as before)
out.fresh = commOptsFor('g1:0');
// the player picks Cocaine in slot 0; the change is remembered and does NOT trigger a redraw
gaTrunkChange({dataset: {gaTrAddc: 'g1', slot: '0'}, value: 'c0c01234'});
out.stored = S.ga.trunkAddc['g1:0'];
// the tab is drawn again (e.g. after adding to another slot): slot 0 keeps Cocaine, a different slot stays fresh
out.afterCocaine = commOptsFor('g1:0');
out.otherSlot = commOptsFor('g1:1');
// a later pick of Weed overwrites it
gaTrunkChange({dataset: {gaTrAddc: 'g1', slot: '0'}, value: 'wee0d000'});
out.afterWeed = commOptsFor('g1:0');
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_a_fresh_dropdown_marks_nothing_selected(self):
        self.assertNotIn(' selected', self.out['fresh'])

    def test_the_pick_is_remembered(self):
        self.assertEqual(self.out['stored'], 'c0c01234')

    def test_a_redraw_keeps_the_pick_only_for_that_slot(self):
        o = self.out
        self.assertIn('<option value="c0c01234" selected>Cocaine', o['afterCocaine'])
        # the first option (Marked Bills T5) is no longer the selected one
        self.assertNotIn('<option value="faef2a6a" selected>', o['afterCocaine'])
        # another slot that was never touched is unaffected
        self.assertNotIn(' selected', o['otherSlot'])

    def test_a_new_pick_replaces_the_old_one(self):
        o = self.out
        self.assertIn('<option value="wee0d000" selected>Weed', o['afterWeed'])
        self.assertNotIn('<option value="c0c01234" selected>', o['afterWeed'])


if __name__ == '__main__':
    unittest.main()
