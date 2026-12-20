# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.63.0: the Trunks tab's Add-commodity and Pick-any-item QUANTITY boxes lost the player's typed number on a redraw.
Each box was drawn with its default value hard-coded (99 for Add commodity, 1 for Put item) and had no change handler,
so any redraw of the tab (after an Add, a resize, a quantity change, switching vehicle, or an edit on another slot)
snapped every quantity box back to its default. This is the sibling of the Add-commodity / Pick-any-item DROPDOWN loss
fixed in 1.62.0 (GitHub #453, trunkpick-162/trunkitem-162): after that fix the dropdown kept the chosen commodity but
the quantity still reset, so a redraw between typing a quantity and pressing + Add would add the right item at the
wrong amount (99, or 1) without the player noticing. The fix remembers each slot's typed quantity in S.ga.trunkQty
(keyed kind:guid:slot) and draws it back, clamped to 1..qtyMax. No new user-facing strings (the boxes carry only their
existing aria-labels)."""
import shutil
import unittest
from pathlib import Path

import synth  # noqa: F401  (adds engine/ to sys.path)
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
APP = UI.read_text(encoding='utf-8')


class Wiring(unittest.TestCase):
    """The pieces that must stay wired together for the quantity to survive a redraw."""

    def test_state_has_a_place_for_the_quantity(self):
        self.assertIn('trunkAddc: {}, trunkItem: {}, trunkQty: {},', APP)

    def test_the_quantity_boxes_draw_the_remembered_number_and_are_change_tracked(self):
        # Add-commodity quantity: drawn from the stored value (default 99), tagged for the change handler
        self.assertIn('value="${esc(String(trunkQtyFor(`a:${sel.guid}:${i}`, 99)))}" data-ga-tr-aqty="${esc(sel.guid)}" data-slot="${i}"', APP)
        # Pick-any-item quantity: drawn from the stored value (default 1), tagged for the change handler
        self.assertIn('value="${esc(String(trunkQtyFor(`i:${sel.guid}:${i}`, 1)))}" data-ga-tr-iqty="${esc(sel.guid)}" data-slot="${i}"', APP)
        # the per-slot reader returns the stored value or the default
        self.assertIn('const trunkQtyFor = (key, def) => { const v = S.ga.trunkQty?.[key]; return v === undefined ? def : v; };', APP)

    def test_the_change_is_remembered_without_a_redraw(self):
        self.assertIn('if (d.gaTrAqty !== undefined || d.gaTrIqty !== undefined) {', APP)
        self.assertIn("(S.ga.trunkQty ||= {})[`${kind}:${guid}:${Number(d.slot)}`]", APP)
        # the change dispatcher reaches gaTrunkChange for the quantity boxes (kept ahead of gaTrItem/gaTrAddc so the
        # sibling tests' dispatcher substrings stay intact)
        self.assertIn('el.dataset.gaTrAqty !== undefined || el.dataset.gaTrIqty !== undefined', APP)
        self.assertIn('el.dataset.gaTrItem !== undefined || el.dataset.gaTrAddc !== undefined) gaTrunkChange(el)', APP)


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };

const S = {slot: 'f', ga: {trunkQty: {}}, garage: {f: {trunkCatalog: {qtyMax: 99}}}};
const slotOf = () => ({file: 'f'});

eval((line('    const trunkQtyFor =') + grab('gaTrunkChange')).replace(/const trunkQtyFor/, 'var trunkQtyFor'));

const out = {};
// nothing typed yet: the boxes read their defaults (99 for Add commodity, 1 for Put item)
out.freshAdd = trunkQtyFor('a:g1:0', 99);
out.freshItem = trunkQtyFor('i:g1:0', 1);
// the player types 50 into slot 0's Add-commodity quantity: remembered, normalised, no redraw
gaTrunkChange({dataset: {gaTrAqty: 'g1', slot: '0'}, value: '50'});
out.storedAdd = S.ga.trunkQty['a:g1:0'];
out.afterTypeAdd = trunkQtyFor('a:g1:0', 99);
// a different slot's Add-commodity box is unaffected
out.otherAdd = trunkQtyFor('a:g1:1', 99);
// the player types 7 into slot 2's Put-item quantity
gaTrunkChange({dataset: {gaTrIqty: 'g1', slot: '2'}, value: '7'});
out.storedItem = S.ga.trunkQty['i:g1:2'];
out.afterTypeItem = trunkQtyFor('i:g1:2', 1);
// clamping: over qtyMax -> qtyMax, below 1 -> 1, not a number -> the kind's default
gaTrunkChange({dataset: {gaTrAqty: 'g1', slot: '3'}, value: '9999'});
out.clampHigh = S.ga.trunkQty['a:g1:3'];
gaTrunkChange({dataset: {gaTrAqty: 'g1', slot: '4'}, value: '0'});
out.clampLow = S.ga.trunkQty['a:g1:4'];
gaTrunkChange({dataset: {gaTrIqty: 'g1', slot: '5'}, value: 'abc'});
out.clampBadItem = S.ga.trunkQty['i:g1:5'];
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

    def test_fresh_boxes_read_their_defaults(self):
        self.assertEqual(self.out['freshAdd'], 99)
        self.assertEqual(self.out['freshItem'], 1)

    def test_a_typed_add_quantity_is_remembered_for_that_slot(self):
        o = self.out
        self.assertEqual(o['storedAdd'], '50')
        self.assertEqual(o['afterTypeAdd'], '50')
        # another slot that was never touched still reads the default
        self.assertEqual(o['otherAdd'], 99)

    def test_a_typed_item_quantity_is_remembered_separately(self):
        self.assertEqual(self.out['storedItem'], '7')
        self.assertEqual(self.out['afterTypeItem'], '7')

    def test_the_quantity_is_clamped(self):
        o = self.out
        self.assertEqual(o['clampHigh'], '99')   # over qtyMax
        self.assertEqual(o['clampLow'], '1')     # below 1
        self.assertEqual(o['clampBadItem'], '1')  # not a number -> the item default


if __name__ == '__main__':
    unittest.main()
