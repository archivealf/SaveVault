"""Regression test for copy during click using the actual Garage event handler."""
import pathlib
import shutil
import unittest

import nodescript


@unittest.skipUnless(shutil.which('node'), 'requires Node')
class GaragePage(unittest.TestCase):
    def test_copy_during_click(self):
        ui = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
        script = r"""
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync(process.argv[1], 'utf8');
const start = src.indexOf('  const vshName = ');
const clip = src.slice(start, src.indexOf('  function vshDownload(', start));
const handler = src.slice(src.indexOf('  async function onVsh('), src.indexOf('  async function onVshChange('));
const S = {slot: 'f', garage: {f: {}}}, VSH = {file: 'f'};
const slotOf = file => ({file}), gaIndex = () => ({}), gaDraft = () => ({}), gaCount = () => 0;
const nf = new Intl.NumberFormat('en'), T = s => s, toast = () => {}, vshSays = String;
const button = {dataset: {key: '00001001'}, closest: () => null};
const pending = [], writes = [], copied = [];
const api = () => new Promise(resolve => pending.push(resolve));
const clipboard = {
  async write([item]) {
    writes.push('write');
    copied.push(await (await item['text/plain']).text());
  },
  async writeText(text) { writes.push('writeText'); copied.push(text); }
};
const copy = new Function('navigator', 'ClipboardItem', clip + handler + ';return onVsh;')(
  {clipboard}, class { constructor(data) { Object.assign(this, data); } });
(async () => {
  const first = copy('vsh-copy', button);
  assert.deepEqual(writes, ['write'], 'start before the request returns');
  const second = copy('vsh-copy', button);
  pending[1]({cars: [{code: 'SGV2-second'}]});
  await second;
  pending[0]({cars: [{code: 'SGV2-first'}]});
  await first;
  const refused = copy('vsh-copy', button);
  pending[2]({refused: 'stale_item'});
  await refused;
  assert.deepEqual(copied, ['SGV2-second']);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
        result = nodescript.run(['node', '-e', script, str(ui)], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
