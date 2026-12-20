# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The per-category Add all leaves the body armour vest slot out too (vestpolish-160; adversarial review of vestcolour-164).

The game keeps exactly one vest at slotid_wardrobe_armor_torso (WD_VEST_SLOT = '9fd13851'), so staging every vest colour
is pointless and used to force a bought colour back to black on load. Add everything and Unlock all clothing leave the
vest slot out through wdBulkOK. The Other clothing category's own Add all ran the shown=true branch of wdAddAll's add
helper, which filtered only any-gun camos, so it still staged every vest colour (a cosmetic gap, the save stayed right).

Checked here, by running the real wdAddAll from ui/app.js under Node with small stubs:
- the per-category Add all for Other stages the ordinary garment but not either vest colour;
- Add everything (cat 'all') still leaves the vest out, as before (wdBulkOK);
- a single hand-pick still stages a vest (wdSet, the single-box path, has no vest gate).

No save is read; the catalogue items are synthesised in the script."""
import json
import os
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')

VEST_SLOT = '9fd13851'
VEST_A = 'aa9decef'          # a Body Armor vest colour (WD_VEST_SLOT)
VEST_B = '6ef3077f'          # another vest colour at the same one slot
GARMENT = '11111111'         # an ordinary Other-clothing garment, a different slot


def _run_scenarios():
    """Run the real wdAddAll (per-category Other and global all) and a single wdSet under Node; return staged ids."""
    block = JS[JS.index("  const WD_VEST_SLOT = '9fd13851'"):JS.index('\n  // 1.58.0 (storyblock.py; Discord')]
    assert "e.s !== WD_VEST_SLOT) : wdBulkOK(e)" in block, 'the per-category branch filters the vest slot'
    script = r'''
      const CAT = [
        {id: %(garment)s, s: %(gslot)s, tg: ['game'], k: 'clothing', l: 4, cat: 'other'},
        {id: %(va)s, s: %(vslot)s, tg: ['game'], k: 'clothing', l: 4, cat: 'other'},
        {id: %(vb)s, s: %(vslot)s, tg: ['game'], k: 'clothing', l: 4, cat: 'other'},
      ];
      // stubs for what wdAddAll leans on, enough to watch which items it stages
      const S = {wd: {story: false, watch: false, hairMulti: true}};
      const WD_CATS = [['other', 'Other clothing', 1]];
      const WD_ADD_ALL_SKIP = new Set();
      let DRAFT = {items: {}};
      const draftOf = () => DRAFT;
      const wdKey = (w, id, g) => w + ':' + id + ':' + (g || '');
      const listFor = (c) => c === 'other' ? CAT.slice() : [];
      const wdFiltered = (f, w, c) => listFor(c);
      const wdOffered = (f, w, c) => listFor(c);
      const wdGuns = () => [];
      const sbPend = () => new Set();
      const sbLeftOut = () => '';
      const sbTrim = () => 0;
      const sbFrom = () => [];
      const sbShopToast = () => '';
      const toast = () => {};
      const nf = {format: (x) => '' + x};
      function wdSet(file, who, e, gun, on) {       // the single-box path (ui/app.js ~12628) has no vest gate
        const key = wdKey(who, e.id, gun);
        if (on) DRAFT.items[key] = {owner: who, item: e.id}; else delete DRAFT.items[key];
      }
      %(block)s
      const staged = () => Object.values(DRAFT.items).map(p => p.item).sort();
      const out = {};
      DRAFT = {items: {}};  wdAddAll('f', 'lucia', 'other');          out.perCategoryOther = staged();
      DRAFT = {items: {}};  wdAddAll('f', 'lucia', 'all');            out.globalAll = staged();
      DRAFT = {items: {}};  wdSet('f', 'lucia', CAT[1], '', true);    out.singlePickVest = staged();
      console.log(JSON.stringify(out));
    ''' % {'garment': json.dumps(GARMENT), 'va': json.dumps(VEST_A), 'vb': json.dumps(VEST_B),
           'vslot': json.dumps(VEST_SLOT), 'gslot': json.dumps('deadbeef'), 'block': block}
    res = nodescript.run(['node', '-e', script], capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr[-2000:])
    return json.loads(res.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PerCategoryAddAllLeavesTheVestOut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = _run_scenarios()

    def test_per_category_other_stages_the_garment_not_the_vest(self):
        self.assertEqual(self.out['perCategoryOther'], [GARMENT])     # the vest colours are left out
        self.assertNotIn(VEST_A, self.out['perCategoryOther'])
        self.assertNotIn(VEST_B, self.out['perCategoryOther'])

    def test_global_add_everything_still_leaves_the_vest_out(self):
        self.assertEqual(self.out['globalAll'], [GARMENT])           # unchanged: wdBulkOK already excludes the slot
        self.assertNotIn(VEST_A, self.out['globalAll'])

    def test_single_hand_pick_of_a_vest_still_works(self):
        self.assertEqual(self.out['singlePickVest'], [VEST_A])       # picking one vest by hand stages it


class Page(unittest.TestCase):
    def test_both_bulk_paths_share_the_vest_slot_exclusion(self):
        # the global buttons (wdBulkOK) and the per-category Add all (add's shown branch) both drop WD_VEST_SLOT
        self.assertIn("&& !(e.k === 'piercing' && e.l === 1) && e.s !== WD_VEST_SLOT;", JS)
        self.assertIn("if (shown ? (!e.tg.includes('anycamo') && e.s !== WD_VEST_SLOT) : wdBulkOK(e)) {", JS)


if __name__ == '__main__':
    unittest.main()
