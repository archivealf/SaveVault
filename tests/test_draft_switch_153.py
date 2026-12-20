"""A draft lookup can finish after the player switches to another download."""
from pathlib import Path
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

UI = Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
SCRIPT = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const source = js.slice(js.indexOf('  function dkState(st)'), js.indexOf('  function dkDrop('));
const first = {draftKey: 'earlier', file: 'manual'}, second = {draftKey: 'current', file: 'manual'};
const S = {state: {slots: [first]}}, dropped = [], offered = [];
const DK = {busy: false, asked: {}, sent: {}, offers: {}};
let reply;
async function lookup(switchSaves) {
  S.state = {slots: [first]};
  await new Promise(resolve => {
    const context = {
      S, DK,
      api: () => new Promise(ok => { reply = ok; }),
      dkLocal: () => ({earlier: {key: 'earlier', draft: {}}}),
      draftFix: draft => draft, dkDrop: key => dropped.push(key),
      draftList: d => d, norm: JSON.stringify, editCount: () => 1,
      renderKeep() {}, safely() {},
      dkSchedule() { if (!context.DK.busy) { offered.push(...Object.keys(context.DK.offers)); resolve(); } }
    };
    vm.runInNewContext(source + '\n' + 'dkState(S.state);', context);
    if (switchSaves) S.state = {slots: [second]};
    reply({drafts: {}});
  });
}
(async () => {
  S.drafts = {};
  await lookup(true);
  assert.deepEqual(dropped, []);
  assert.deepEqual(offered, []);
  assert.equal('earlier' in DK.asked, false);
  await lookup(false);
  assert.deepEqual(offered, ['earlier']);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class DraftSwitch(unittest.TestCase):
    def test_late_lookup_keeps_the_previous_saves_draft(self):
        proc = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
