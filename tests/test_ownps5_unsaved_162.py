"""ownps5-162 (GitHub #435, 1.61.0): on Sign in, Use my own jailbroken PS5, a choice changed after a Save (When to use
it, the address or a port) kept "Saved." on screen while Save Garage went on using the saved setting, so the form
showed "Use it first" while the status line said the PS5 steps in when GarlicSaves is busy. Now a field changed after
a Save takes "Saved." away and says it isn't saved yet, until Save; the status line stays the saved setting's; and the
note that without the key file the PS5 gives the transfer keys only sits right under When to use it."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
UNSAVED = 'Not saved yet. Save Garage keeps using the setting shown above until you press Save.'
SAVED = 'Saved. It is used from now on, no restart needed.'
KEYS_ONLY = 'This copy of Save Garage uses your PS5 for the transfer keys only'


def own_src():
    a = JS.index('  function ownDirty(st) {')
    return JS[a:JS.index('  function ownTestLines(r) {', a)]


def node(body):
    """Run body after the page's ownDirty / ownNote / ownEdited, with S and a one-element page; prints JSON."""
    script = ('const S = {}; const box = {innerHTML: "untouched", dataset: {}}; const $ = q => q === "[data-own-note]" ? box : null;\n'
              + own_src() + '\n' + body)
    out = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


SAVED_STATE = '{ownPs5: {on: true, host: "192.168.1.50", keyPort: 9022, jobPort: 9023, use: "busy", crypto: false}}'


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Unsaved(unittest.TestCase):
    def test_a_changed_choice_takes_saved_away_and_says_it_isnt_saved(self):
        r = node(f'''const st = {SAVED_STATE}; S.state = st;
            S.own = {{on: true, host: "192.168.1.50", keyPort: 9022, jobPort: 9023, use: "busy", saved: true, err: "x"}};
            const before = [ownDirty(st), ownNote(st)];
            S.own.use = "first"; ownEdited();
            console.log(JSON.stringify({{before, dirty: ownDirty(st), saved: S.own.saved, err: S.own.err, box: box.innerHTML}}));''')
        self.assertEqual(r['before'][0], False)
        self.assertIn(SAVED, r['before'][1])
        self.assertTrue(r['dirty'])
        self.assertFalse(r['saved'])
        self.assertIsNone(r['err'])
        self.assertIn(UNSAVED, r['box'])
        self.assertNotIn(SAVED, r['box'])

    def test_typed_ports_and_address_compare_as_the_saved_values(self):
        r = node(f'''const st = {SAVED_STATE};
            S.own = {{on: true, host: " 192.168.1.50 ", keyPort: "9022", jobPort: "9023", use: "busy"}};
            const same = ownDirty(st);
            S.own.jobPort = "9024"; const port = ownDirty(st);
            S.own.jobPort = "9023"; S.own.host = "192.168.1.51"; const host = ownDirty(st);
            console.log(JSON.stringify({{same, port, host}}));''')
        self.assertEqual(r, {'same': False, 'port': True, 'host': True})

    def test_put_back_as_saved_it_is_clean_again(self):
        r = node(f'''const st = {SAVED_STATE};
            S.own = {{on: true, host: "192.168.1.50", keyPort: 9022, jobPort: 9023, use: "first"}};
            const a = ownDirty(st); S.own.use = "busy"; ownEdited();
            console.log(JSON.stringify({{a, b: ownDirty(st), box: box.innerHTML}}));''')
        self.assertTrue(r['a'])
        self.assertFalse(r['b'])
        self.assertEqual(r['box'], '')

    def test_nothing_saved_yet_says_nothing(self):
        r = node('''const st = {ownPs5: {on: false, host: null, keyPort: 9022, jobPort: 9023, use: "first"}};
            S.own = {on: true, host: "192.168.1.50", keyPort: 9022, jobPort: 9023, use: "busy"};
            console.log(JSON.stringify([ownDirty(st), ownNote(st)]));''')
        self.assertEqual(r, [False, ''])

    def test_saved_again_shows_saved(self):
        r = node(f'''const st = {SAVED_STATE};
            S.own = {{on: true, host: "192.168.1.50", keyPort: 9022, jobPort: 9023, use: "busy", saved: true}};
            console.log(JSON.stringify(ownNote(st)));''')
        self.assertIn(SAVED, r)


class Page(unittest.TestCase):
    def panel(self):
        a = JS.index('  function ownPanel(st) {')
        return JS[a:JS.index('  const ownFold = ', a)]

    def test_every_field_of_the_form_marks_it_changed(self):
        self.assertIn("if (el.dataset?.own && S.own) { S.own[el.dataset.own] = el.value; ownEdited(); return; }", JS)
        self.assertIn("if (el.hasAttribute('data-own-use') && S.own) { S.own.use = el.value; ownEdited(); return; }", JS)

    def test_the_note_has_its_place_and_the_status_line_is_the_saved_setting(self):
        p = self.panel()
        self.assertIn('<div data-own-note>${ownNote(st)}</div>', p)
        self.assertNotIn("v.saved && o.on ? '<p class=\"own-saved\"", p)
        self.assertIn("${o.use === 'first' ? 'In use: Save Garage asks your PS5 first", p)   # o: state.ownPs5
        self.assertIn("api('/api/worker/settings', {on: true, ...form(), use: v.use === 'busy' ? 'busy' : 'first'})", JS)

    def test_the_keys_only_note_sits_under_when_to_use_it(self):
        p = self.panel()
        self.assertEqual(p.count(KEYS_ONLY), 1)
        self.assertIn("const keysOnly = o.on && !o.crypto ?", p)
        fs = p.index('</fieldset>')
        self.assertEqual(p.index('${keysOnly}', fs), p.index('</fieldset>\n        ${keysOnly}') + len('</fieldset>\n        '))

    def test_the_words_in_every_language(self):
        self.assertIn(UNSAVED, JS)
        self.assertNotIn(chr(0x2014), UNSAVED)
        for lang in LANGS:
            table = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text('utf-8'))
            self.assertTrue(table.get(UNSAVED, '').strip(), lang)
            self.assertNotIn(chr(0x2014), table[UNSAVED], lang)
            self.assertEqual(re.findall(r'\{\d\}', table[UNSAVED]), [], lang)

    def test_the_note_has_a_style(self):
        self.assertIn('.own-unsaved {', (ROOT / 'ui' / 'styles.css').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
