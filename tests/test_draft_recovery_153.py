"""Exercise how the browser picks a recovered draft when it has two copies."""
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
const source = js.slice(js.indexOf('  function dkState(st)'), js.indexOf('  function dkOffer('));
const key = 'fixture';
async function recover(server, browser) {
  let offer;
  const done = new Promise(resolve => {
    const context = {
      S: {state: {slots: [{draftKey: key}]}},
      DK: {busy: false, asked: {}},
      api: async () => ({drafts: server ? {[key]: server} : {}}),
      dkLocal: () => browser ? {[key]: browser} : {},
      dkOffer: (_key, rec) => { offer = rec; },
      renderKeep() {}, safely() {},
      dkSchedule() { if (!context.DK.busy) resolve(); }
    };
    vm.runInNewContext(source + '\n' + 'dkState({slots: [{draftKey: "fixture"}]});', context);
  });
  await done;
  return offer;
}
(async () => {
  const older = {key, at: 100, draft: {cash: 100}};
  const newer = {key, at: 101, draft: {cash: 200}};
  assert.equal(await recover(older, newer), newer);
  assert.equal(await recover(newer, older), newer);
  assert.equal(await recover(older, {...newer, at: older.at}), older);
  assert.equal(await recover(older, {...newer, key: 'other'}), older);
  assert.equal(await recover(null, newer), newer);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class DraftRecovery(unittest.TestCase):
    def test_prefers_the_newest_copy_for_the_same_save(self):
        proc = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
