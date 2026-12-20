# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.63.0: the Trunks tab's "Pick any item" dropdown (shown on an empty slot) lost the player's pick in the same way the
Add-commodity dropdown did (GitHub #453, fixed in trunkpick-162). Each empty slot's item dropdown was drawn from one
shared option list with no selection kept, so any redraw of the tab (after a quick preset, a size change, switching
vehicle, or an edit on another slot) snapped every item dropdown back to its first option (the first Weapon). A player
who had picked an item, then triggered a redraw, would "Put item" that first Weapon without noticing. The fix remembers
each empty slot's pick in S.ga.trunkItem (keyed guid:slot) and marks it selected when the tab is drawn again, exactly as
trunkAddc does for commodities. No new user-facing strings (the dropdown labels are the existing item names)."""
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
        self.assertIn('trunkAddc: {}, trunkItem: {},', APP)

    def test_the_dropdown_is_drawn_per_slot_and_change_tracked(self):
        # built per slot (not from the shared itemOpts) so a stored pick can be marked selected
        self.assertIn('${itemOptsFor(`${sel.guid}:${i}`)}', APP)
        self.assertIn('data-ga-tr-item="${esc(sel.guid)}" data-slot="${i}"', APP)
        # the per-slot builder marks the remembered id selected
        self.assertIn("const want = S.ga.trunkItem?.[key] || '';", APP)
        self.assertIn("${x.id === want ? ' selected' : ''}", APP)

    def test_the_availability_guard_still_works(self):
        # itemOpts (the truthiness guard that decides whether to draw the row) is kept, now via itemOptsFor('')
        self.assertIn("const itemOpts = itemOptsFor('');", APP)

    def test_the_change_is_remembered_without_a_redraw(self):
        self.assertIn('if (d.gaTrItem !== undefined) {', APP)
        self.assertIn('(S.ga.trunkItem ||= {})[`${d.gaTrItem}:${Number(d.slot)}`] = el.value;', APP)
        # the change dispatcher reaches gaTrunkChange for the dropdown
        self.assertIn('el.dataset.gaTrItem !== undefined || el.dataset.gaTrAddc !== undefined) gaTrunkChange(el)', APP)


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };

const esc = s => String(s), nf = {format: n => String(n)};
const itemGroups = ['Weapons', 'Consumables', 'Stash Bags', 'Commodities'];
const cat = {items: [
  {id: 'aaaa0001', label: 'Pistol', group: 'Weapons'},
  {id: 'bbbb0002', label: 'Health', group: 'Consumables'},
  {id: 'cccc0003', label: 'Cocaine bag', group: 'Commodities'},
]};
const S = {slot: 'f', ga: {trunkItem: {}}, garage: {f: {}}};
const slotOf = () => ({file: 'f'});

eval((line('    const itemOptsFor =') + grab('gaTrunkChange')).replace(/const itemOptsFor/, 'var itemOptsFor'));

const out = {};
// a fresh draw with no pick yet: nothing is marked selected (the browser shows the first option, as before)
out.fresh = itemOptsFor('g1:0');
// the player picks the Commodities item in slot 0; the change is remembered and does NOT trigger a redraw
gaTrunkChange({dataset: {gaTrItem: 'g1', slot: '0'}, value: 'cccc0003'});
out.stored = S.ga.trunkItem['g1:0'];
// the tab is drawn again (e.g. after a quick preset on another slot): slot 0 keeps its pick, a different slot stays fresh
out.afterPick = itemOptsFor('g1:0');
out.otherSlot = itemOptsFor('g1:1');
// a later pick of the Weapon overwrites it
gaTrunkChange({dataset: {gaTrItem: 'g1', slot: '0'}, value: 'aaaa0001'});
out.afterSwap = itemOptsFor('g1:0');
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
        self.assertEqual(self.out['stored'], 'cccc0003')

    def test_a_redraw_keeps_the_pick_only_for_that_slot(self):
        o = self.out
        self.assertIn('<option value="cccc0003" selected>Cocaine bag', o['afterPick'])
        # the first option (the first Weapon) is no longer the selected one
        self.assertNotIn('<option value="aaaa0001" selected>', o['afterPick'])
        # another slot that was never touched is unaffected
        self.assertNotIn(' selected', o['otherSlot'])

    def test_a_new_pick_replaces_the_old_one(self):
        o = self.out
        self.assertIn('<option value="aaaa0001" selected>Pistol', o['afterSwap'])
        self.assertNotIn('<option value="cccc0003" selected>', o['afterSwap'])


if __name__ == '__main__':
    unittest.main()
