"""qolfind-161 (Discord, 10 to 13 Dec: about 25 players asked where an outfit code, a car code or a hex hash goes, about 12
how to use a save someone sent them, 13 where the body sliders are). Find a feature recognises a pasted car code (SGV2-,
SGV1-), outfit code (SG2-L-, SG2-J-, SG1-) or 8 digit hex hash and offers the place it goes with the code carried into
that place's box, never applied; it has entries for a save someone sent, Import a shared car and Body sliders, whose
search words also match in the page's language; and the Open a save file card on Choose your console says it opens a
save someone sent, with the Xbox line. Static checks on ui/app.js and ui/i18n, and the search itself under Node."""
import json
import re
import shutil
import unittest
from pathlib import Path

import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NEW = ['Open a save someone sent you', 'Import this car code', 'Use this outfit code', 'Look up this item code',
       'Find this car by its model hash', 'Use this hash as the player model',
       'Opens Import a shared car with the code in the box. Nothing changes until you read it and add the car.',
       'Opens Import a shared outfit with the code in the box. Nothing changes until you read it and put the outfit in.',
       'Clothes, hair, guns and other characters’ pieces, in Add by item code.', 'Searches Add a car for this model.',
       'An NPC by its model hash, in Player model swap. Experimental.',
       'Paste a car code, an outfit code or an item hash to see where it goes.',
       'Got a save file someone sent you? Open it here.',
       'For an Xbox, choose Xbox above and use the Xbox page’s own Open a save from this computer.']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


def find_keywords(title):
    m = re.search(r"\['" + re.escape(title) + r"', \[[^\]]*\], '([^']*)'", between('const FIND = [', '  // the problems players'))
    assert m, title
    return m.group(1)


KW = [find_keywords(t) for t in ('Open a save someone sent you', 'Import a shared car', 'Body sliders')]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class FindUnderNode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = between('  const W_EDIT = ', '  let findDlg = null')
        script = """const DE = JSON.parse(process.argv[1]); let lang = 'en';
const T = s => lang === 'de' ? (DE[s] ?? s) : s;
const HELP = [['connect', 'Connecting and pairing', 'console', 0, [['not-listed', 'The PS5 doesn’t list Save Garage Pairing', '']]]];
""" + src + """
const kind = q => { const c = findCode(q); return c ? [c.kind, c.code] : null; };
const top = (q, n = 3) => findResults(q).slice(0, n).map(e => e.t);
const codes = ['SGV2-ABCDE-12345', ' sgv1-0f3k ', 'SG2-L-7Q2MZ-K', 'SG2-J-00000', 'SG1-L-ABC', 'SG1-J-x', '0x0DB60FAF', 'd0ca3df5',
  'SGV3-ABC', 'SGV2-', 'SG2-X-ABC', 'SG2-L-', 'SG3-L-ABC', 'SGP3-ABCDE', 'SGBODY1-0a0b0c0d', '0x123', '0x0DB60FAFF', 'zzzzzzzz',
  '0x0DB6 0FAF', '', '   ', 'money', 'add car', 'x'.repeat(30000), 'SGV2-' + 'A'.repeat(30000)];
const out = {kinds: codes.map(kind)};
const res = q => findResults(q).map(e => ({t: e.t, go: e.go, code: e.code || ''}));
out.car = res('SGV2-ABCDE-12345'); out.outfit = res('SG2-J-00000'); out.hash = res('0x0DB60FAF').slice(0, 4);
out.junk = res('SGV3-ABC').filter(e => e.code).length + res('0x123').filter(e => e.code).length;
for (const q of ['friend', 'modded', 'someone sent', 'another save', 'other person’s save', "someone else's save"]) out['s:' + q] = top(q);
for (const q of ['slider', 'body shape', 'muscles', 'thick', 'bigger', 'curvy']) out['b:' + q] = top(q);
for (const q of ['car code', 'sgv2', 'share car']) out['c:' + q] = top(q);
out.start = findResults('').map(e => e.t);
lang = 'de'; out.de = {body: top('schieberegler'), friend: top('freund'), car: top('fahrzeug einfügen', 5)};
console.log(JSON.stringify(out));"""
        de = json.dumps({k: LANGS['de'][k] for k in KW}, ensure_ascii=False)     # the search words' German only
        cls.out = json.loads(nodescript.run(['node', '-e', script, de], capture_output=True, text=True, check=True).stdout)

    def test_each_code_type_and_junk(self):
        k = self.out['kinds']
        self.assertEqual(k[0], ['car', 'SGV2-ABCDE-12345'])
        self.assertEqual(k[1], ['car', 'sgv1-0f3k'])                    # pasted with spaces, any case
        for i in (2, 3, 4, 5):
            self.assertEqual(k[i][0], 'outfit')
        self.assertEqual(k[6], ['hash', '0x0DB60FAF'])
        self.assertEqual(k[7], ['hash', '0xD0CA3DF5'])                  # without 0x, any case: written the one way
        self.assertEqual(k[14], ['body', 'SGBODY1-0a0b0c0d'])             # 1.62.0: a body code goes to Body sliders
        for i in [i for i in range(8, len(k)) if i != 14]:
            self.assertIsNone(k[i], i)                                  # junk, other codes, too long: no code result

    def test_car_code_points_to_import_with_the_code(self):
        car = self.out['car']
        self.assertEqual(len(car), 1)                                   # a share code is nothing else
        self.assertEqual(car[0]['t'], 'Import this car code')
        self.assertEqual(car[0]['go'], {'tab': 'garage', 'ga': 'share', 'find': 'Import a shared car', 'paste': {'vsh': 'SGV2-ABCDE-12345'}})

    def test_outfit_code_points_to_import_with_the_code(self):
        o = self.out['outfit']
        self.assertEqual(len(o), 1)
        self.assertEqual(o[0]['t'], 'Use this outfit code')
        self.assertEqual(o[0]['go'], {'tab': 'wardrobe', 'wd': 'editor', 'find': 'Import a shared outfit', 'paste': {'osh': 'SG2-J-00000'}})

    def test_hash_points_to_items_cars_and_npc_models(self):
        h = self.out['hash']
        self.assertEqual([e['t'] for e in h[:3]], ['Look up this item code', 'Find this car by its model hash', 'Use this hash as the player model'])
        self.assertEqual(h[0]['go']['paste'], {'ic': '0x0DB60FAF'})
        self.assertEqual(h[1]['go'], {'tab': 'garage', 'ga': 'add', 'paste': {'ga': '0x0DB60FAF'}})
        self.assertEqual(h[2]['go']['paste'], {'mc': '0x0DB60FAF'})
        self.assertEqual(self.out['junk'], 0)

    def test_someone_elses_save_words(self):
        for q in ('friend', 'modded', 'someone sent', 'another save', 'other person’s save', "someone else's save"):
            self.assertIn('Open a save someone sent you', self.out['s:' + q], q)

    def test_body_sliders_words(self):
        for q in ('slider', 'body shape', 'muscles', 'thick', 'bigger', 'curvy'):
            self.assertIn('Body sliders', self.out['b:' + q], q)

    def test_car_import_entry(self):
        for q in ('car code', 'sgv2', 'share car'):
            self.assertIn('Import a shared car', self.out['c:' + q], q)
        self.assertIn('Import a shared car', self.out['start'])
        self.assertIn('Import a shared outfit', self.out['start'])

    def test_search_words_in_the_page_language(self):
        self.assertIn('Body sliders', self.out['de']['body'])
        self.assertIn('Open a save someone sent you', self.out['de']['friend'])
        self.assertIn('Import a shared car', self.out['de']['car'])


class FindStatic(unittest.TestCase):
    def test_entries_and_targets(self):
        find = between('const FIND = [', '  // the problems players')
        self.assertIn("['Open a save someone sent you', ['Download'], ", find)
        self.assertIn("{view: 'download', open: 'localPick', find: 'Open a save on this computer'}],", find)
        self.assertIn("{tab: 'garage', ga: 'share', find: 'Import a shared car'}]", find)
        self.assertIn("['Body sliders', [W_EDIT], ", find)                     # 1.62.0: a section of its own
        for w in ('friend', 'modded', 'someone', 'sent', 'another', 'persons', 'elses'):
            self.assertIn(w, KW[0].split())
        for w in ('slider', 'shape', 'muscles', 'thick', 'bigger', 'curvy'):
            self.assertIn(w, KW[2].split())

    def test_paste_only_fills_the_box(self):
        go = between('  function findGo(go) {', '  // the heading, fold or label')
        self.assertIn('if (go.paste) findPaste(go.paste, slotOf(S.slot).file);', go)
        paste = between('  function findPaste(p, file) {', '\n  }\n')
        for part in ('VSH.text = p.vsh', 'OSH.text = p.osh', 'code: p.ic', 'q: p.ga', 'MC.typed = p.mc'):
            self.assertIn(part, paste)
        for act in ('vshRead', 'oshRead', 'icLook', 'draftOf', 'api('):    # nothing is read, looked up or staged
            self.assertNotIn(act, paste)
        self.assertIn('value="${esc(MC.typed)}"', JS)
        # Open a save on this computer: on Connect before a PS5 is paired
        self.assertIn("if (go.view === 'download' && go.open === 'localPick' && !available('download', st)) go = {...go, view: 'connect'};", go)

    def test_choose_your_console_card(self):
        card = re.search(r"const pcLocalChoice = \(\) => (.*?)` : '';", JS, re.S).group(1)
        self.assertIn('<span class="sgpm-sub">Got a save file someone sent you? Open it here.</span>', card)
        self.assertIn('For an Xbox, choose Xbox above and use the Xbox page’s own Open a save from this computer.', card)
        self.assertIn('Find a feature', JS)
        self.assertIn('<span>Paste a car code, an outfit code or an item hash to see where it goes.</span>', JS)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW + KW:
            self.assertNotIn('—', text)
            self.assertIn(text, JS)
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), f'{code}: {text[:40]}')
                self.assertNotEqual(d[text], text, f'{code}: {text[:40]}')
                self.assertNotIn('—', d[text])
                self.assertNotIn('–', d[text])


if __name__ == '__main__':
    unittest.main()
