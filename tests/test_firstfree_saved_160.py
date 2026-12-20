# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""review-160: garagebugs-160 x trunkmark-160. Since garagebugs-160 a First free spot pick goes to garage.py with the
spot the page shows it in and "spotAuto": true (gaEdit, from gaTidy's a.at), so the save's applied edit (s.applied)
names that spot. The draft is seeded again from s.applied with no spot (gaMerge) and only gets a.at once the Garage tab
has loaded. Two comparisons still read the applied spot as the pick's own:
  * gaSig (the save bar's dirty check, and whether a kept draft holds anything unsaved): a reopened save with such an
    add read as having unsaved edits on every tab until the Garage tab was opened;
  * gaTrunkSaved (trunkmark-160): a trunk saved on such a car being added stayed "Unsaved edit" for ever.
A spotAuto add is now compared without its spot; a car with a spot of its own is compared with it, as before."""
import json
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class FirstFreeSpotSaved(unittest.TestCase):
    def run_js(self, stubs, start, end, body):
        script = """
          %s
          %s
          const out = (() => { %s })();
          console.log(JSON.stringify(out));""" % (stubs, JS[JS.index(start):JS.index(end)], body)
        res = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr[-2000:])
        return json.loads(res.stdout)

    def test_the_dirty_check_reads_a_saved_first_free_spot_add_as_saved(self):
        got = self.run_js("const gaParsePlate = t => ({l: t, r: ''}), gaPlateText = (l, r) => l + r;",
                          '  const gaPlateNorm = t =>', '  // the save\'s data, indexed once', """
          const applied = {add: [{model: '3e3d1f59', spot: 'aa:2', spotAuto: true, record: 'donor'}]};
          const seeded = {add: [{model: '3e3d1f59', record: 'donor'}]};                    // gaMerge, before the Garage tab
          const tidied = {add: [{model: '3e3d1f59', spot: 'aa:2', spotAuto: true, record: 'donor'}]};   // gaEdit after gaTidy
          const own = {add: [{model: '3e3d1f59', spot: 'aa:2', record: 'donor'}]};          // a spot picked for it
          const other = {add: [{model: '3e3d1f59', spot: 'aa:3', record: 'donor'}]};
          return [gaSig(seeded) === gaSig(applied), gaSig(tidied) === gaSig(applied), gaSig(own) === gaSig(applied),
                  gaSig(own) === gaSig(other)];""")
        self.assertEqual(got, [True, True, False, False])

    def test_a_saved_trunk_on_a_first_free_spot_car_is_not_unsaved(self):
        got = self.run_js("""
          const S = {state: {slots: []}, garage: {}};
          const DR = {};
          const gaDraft = f => (DR[f] ||= {trunks: {}, add: {}});
          const slotOf = f => S.state.slots.find(s => s.file === f);
          const gaIndex = G => ({byId: new Map((G.catalogue || []).map(m => [m.model, m]))});
          const gaTrunkNew = f => Object.values(gaDraft(f).add).map(a => ({guid: 'new' + a.uid, pick: a, model: a.model, trunk: {size: 0, slots: []}}));""",
                          '  const gaTrunkOut = t => (', '  // a staged trunk with an item other than a stash bag', """
          S.garage.f = {vehicles: [], catalogue: [{model: '3e3d1f59', trunkGame: 2}]};
          const d = gaDraft('f');
          d.add.x = {uid: 1, model: '3e3d1f59', at: 'aa:2', trunkEdit: {size: 10, slots: []}};   // First free spot
          d.add.y = {uid: 2, model: '3e3d1f59', spot: 'aa:5', trunkEdit: {size: 6, slots: []}};  // a spot of its own
          // Save edits: what gaEdit sent
          S.state.slots = [{file: 'f', applied: {garage: {add: [
            {model: '3e3d1f59', spot: 'aa:5', trunkEdit: {size: 6, slots: []}},
            {model: '3e3d1f59', spot: 'aa:2', spotAuto: true, trunkEdit: {size: 10, slots: []}}]}}}];
          const [auto, own] = gaTrunkNew('f');
          const before = [gaTrunkState('f', auto).dirty, gaTrunkState('f', own).dirty];
          d.add.x.trunkEdit.size = 4;                                                       // changed after saving
          // the spot of its own isn't matched by the First free spot one's applied entry
          S.state.slots[0].applied.garage.add = [{model: '3e3d1f59', spot: 'aa:5', spotAuto: true, trunkEdit: {size: 6, slots: []}}];
          return [before, gaTrunkState('f', auto).dirty, gaTrunkState('f', own).dirty];""")
        self.assertEqual(got, [[False, False], True, True])


if __name__ == '__main__':
    unittest.main()
