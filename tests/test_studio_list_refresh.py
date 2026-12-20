"""Regression test for studio list during refresh using the actual Garage event handler."""
import pathlib
import shutil
import unittest

import nodescript


@unittest.skipUnless(shutil.which('node'), 'requires Node')
class GaragePage(unittest.TestCase):
    def test_studio_list_during_refresh(self):
        ui = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
        script = r"""
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync(process.argv[1], 'utf8');
const start = src.indexOf('  function geRefresh(');
const refresh = src.slice(start, src.indexOf('  function geClose(', start));
const ST = {}, GE = {}, S = {slot: 'f', ga: {sub: 'merge'}};
const slotOf = file => ({file}), mmEditor = () => '', gaPlan = () => ({});
const list = {scrollTop: 724, scrollLeft: 415};
const strip = {querySelector: () => list, isEqualNode: () => false};
let replaced = false, mounted = false;
const old = {contains: () => false, querySelector: () => strip, childNodes: [strip],
             replaceWith() { replaced = true; }};
const next = {};
const view = {firstChild: next, lastChild: next, querySelector: q => q.includes('strip') ? next : null};
const main = {querySelector: () => old};
const document = {createElement: () => ({firstElementChild: view})};
function morph(current, incoming) {
  assert.equal(current, strip);
  assert.equal(incoming, next);
  list.scrollTop = list.scrollLeft = 0;
}
function geMount() { mounted = true; }
eval(refresh + ';geRefresh();');
assert.equal(replaced, false, 'keep the live car strip through loading');
assert.deepEqual(list, {scrollTop: 724, scrollLeft: 415});
assert(mounted);
"""
        result = nodescript.run(['node', '-e', script, str(ui)], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
