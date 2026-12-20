# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Vietnamese catalog coverage and the language picker, reload and startup fallback paths."""
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on sys.path)
import pagecheck

UI = Path(__file__).resolve().parents[1] / 'ui'


class Vietnamese(unittest.TestCase):
    def test_catalog_covers_the_shared_english_keys_and_placeholders(self):
        source = json.loads((UI / 'i18n' / 'de.json').read_text('utf-8'))
        translated = json.loads((UI / 'i18n' / 'vi.json').read_text('utf-8'))
        self.assertEqual(translated.keys(), source.keys())
        placeholders = re.compile(r'\{\d+\}')
        for key, value in translated.items():
            self.assertTrue(value.strip(), key)
            self.assertEqual(Counter(placeholders.findall(value)), Counter(placeholders.findall(key)), key)

    def test_startup_fallback_uses_vietnamese_for_vi_vn(self):
        page = pagecheck.page(['app.js (missing)'], 'vi-VN,vi;q=0.9,en;q=0.8', UI)
        self.assertIn('<html lang="vi" dir="ltr">', page)
        self.assertIn('Trang Save Garage chưa tải xong', page)
        self.assertIn('app.js (missing)', page)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to test the language picker')
    def test_picker_translates_persists_and_switches_back(self):
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('i18n.js', 'utf8');
const storage = new Map();
const requests = [];

function load() {
  const picker = {value: 'en', addEventListener(type, handler) { this[type] = handler; }};
  const label = {nodeType: 3, data: 'Find a feature'};
  const document = {
    documentElement: {},
    body: {nodeType: 1, hasAttribute: () => false},
    getElementById: () => picker,
    createTreeWalker: () => {
      const nodes = [label];
      return {nextNode: () => nodes.shift()};
    },
  };
  const window = {};
  vm.runInNewContext(source, {
    document, window,
    NodeFilter: {SHOW_ELEMENT: 1, SHOW_TEXT: 4},
    MutationObserver: class { observe() {} takeRecords() {} },
    localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)},
    fetch: async path => {
      requests.push(path);
      return {json: async () => JSON.parse(fs.readFileSync(path, 'utf8'))};
    },
  });
  return {document, label, picker, i18n: window.SGI18N};
}

(async () => {
  const first = load();
  assert.match(first.picker.innerHTML, /<option value="vi" lang="vi">Tiếng Việt<\/option>/);
  first.picker.value = 'vi';
  await first.picker.change();
  assert.equal(first.document.documentElement.lang, 'vi');
  assert.equal(first.document.documentElement.dir, 'ltr');
  assert.equal(first.label.data, 'Tìm tính năng');
  assert.equal(first.i18n.tr('Manual save 7'), 'Bản lưu thủ công 7');
  assert.equal(storage.get('save-garage-language'), 'vi');

  const reloaded = load();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(reloaded.picker.value, 'vi');
  assert.equal(reloaded.label.data, 'Tìm tính năng');
  assert.deepEqual(requests, ['i18n/vi.json', 'i18n/vi.json']);
  reloaded.picker.value = 'en';
  await reloaded.picker.change();
  assert.equal(reloaded.label.data, 'Find a feature');
  assert.equal(storage.get('save-garage-language'), 'en');
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(['node', '-e', script], cwd=UI, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
