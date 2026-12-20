"""importfind-161 (Discord, 13 Dec: alienss0875, armandofiglioditroia "where I put this", nuttinginher "how do I add the
saves people send", 17pr0max): a save file someone posted (SARC0000, memory.dat) opens through Open a save on this
computer, at the foot of Connect and Download, and helpers had to say "under step 3". One line under the heading of
Connect (Find your PS5) and Download says "Got a save file someone sent you? Open it here." and opens that same fold
through the existing open-local-pick action; Find a feature finds Open a save someone sent you for import save,
someone's save, save file, SARC and load a save someone sent, in the page's language too. The views render under Node."""
import json
import re
import shutil
import unittest
from pathlib import Path

import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
LINE = 'Got a save file someone sent you? Open it here.'
ENTRY = 'Open a save someone sent you'
QUERIES = ['import save', "someone's save", 'someone’s save', 'save file', 'SARC', 'sarc0000', 'load a save someone sent',
           'where do i put a save', 'got a save']


def between(a, b, start=0):
    i = JS.index(a, start)
    return JS[i:JS.index(b, i + len(a))]


def got_save():
    m = re.search(r"  const gotSave = \(\) => .*?: '';\n", JS)
    assert m, 'gotSave not found'
    return m.group(0)


def find_keywords(title):
    m = re.search(r"\['" + re.escape(title) + r"', \[[^\]]*\], '([^']*)'", between('const FIND = [', '  // the problems players'))
    assert m, title
    return m.group(1)


def node(script, *args):
    return json.loads(nodescript.run(['node', '-e', script, *args], capture_output=True, text=True, check=True).stdout)


class TheLineInTheSteps(unittest.TestCase):
    def test_the_line_opens_the_existing_picker(self):
        g = got_save()
        self.assertIn('onThisComputer() && !returnFile ?', g)       # where the picker is (not the website, not mid-send)
        self.assertIn('data-act="open-local-pick"', g)               # the same action as Open a save on this computer
        self.assertIn(LINE, g)
        self.assertNotIn('data-local-open', g)                       # no import of its own: the picker does it
        self.assertIn("if (a === 'open-local-pick') { findGo({open: 'localPick'}); return; }", JS)
        self.assertIn('<details class="other-save" data-keep="localPick"', JS)

    def test_under_the_heading_of_connect_and_download(self):
        ps = between('  function viewPSConnect() {', '\n  }\n')
        head = ps[:ps.index('</section>') + 10]
        self.assertIn('<h1>Find your PS5</h1>', head)
        self.assertIn('${gotSave()}</section>', head)
        self.assertIn('${localFold()}', ps)                          # the fold it opens is on the step
        dl = between('  function viewDownload() {', '\n  }\n')
        head = dl[:dl.index('</section>') + 10]
        self.assertIn('<h1>Download your save</h1>', head)
        self.assertIn("${stepGuide('download')}${gotSave()}</section>", head)
        self.assertIn('${localFold()}', dl)
        self.assertEqual(JS.count('${gotSave()}'), 2)

    def test_the_hit_areas_stay_apart(self):
        self.assertIn('.st3-head > .st3-guide + .st3-got { margin-top: var(--sg-space-3); }', CSS)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_steps_render_it(self):
        src = (got_save() + between('  const localFold = () =>', '\n  // an edited file waiting')
               + between('  function viewPSConnect() {', '\n  }\n') + '\n  }\n'
               + between('  function viewDownload() {', '\n  }\n') + '\n  }\n')
        script = """let here = true, returnFile = null;
const onThisComputer = () => here, ic = n => `<i data-ic="${n}"></i>`, esc = s => String(s), none = () => '';
const stepChip = none, xboxWinNote = none, returnNote = none, savesSafe = none, st3Ready = none, st3Time = none, empty = none,
  jobBox = none, fw = none, riskTag = none, stepGuide = none, signinFirst = none, keptCard = none, anySaveCard = none, st3Trap = none, advanced = none,
  helpLink = none, st3Menu = none, vodkaConnect = none, openLocal = () => '<section class="local-picker"></section>', running = () => false;
const CAPS = [], NOTHING_ON_PS5 = [], JOB_TIME = {};
const S = {consoles: null, searching: false, keep: {}, state: {job: {}}};
""" + src + """
const at = (html, s) => html.indexOf(s);
const out = {};
for (const [name, view] of [['connect', viewPSConnect], ['download', viewDownload]]) {
  here = true; returnFile = null;
  const h = view();
  out[name] = {line: at(h, 'Got a save file someone sent you? Open it here.'), act: at(h, 'data-act="open-local-pick">' + ic('folder', 1) + 'Got a save'),
               headEnd: at(h, '</section>'), fold: at(h, 'data-keep="localPick"')};
  here = false; out[name].web = at(view(), 'Got a save file');
  here = true; returnFile = {name: 'SARC0000'}; out[name].sending = at(view(), 'Got a save file');
}
console.log(JSON.stringify(out));"""
        out = node(script)
        for name in ('connect', 'download'):
            o = out[name]
            self.assertGreater(o['line'], 0, name)
            self.assertGreater(o['act'], 0, name)                    # the line is the open-local-pick button
            self.assertLess(o['line'], o['headEnd'], name)           # at the top, under the heading
            self.assertGreater(o['fold'], o['headEnd'], name)        # the fold it opens, further down the same step
            self.assertEqual(o['web'], -1, name)                     # not where there is no picker
            self.assertEqual(o['sending'], -1, name)                 # not while an edited file waits to be sent

    def test_every_language_has_the_line(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            self.assertTrue(d.get(LINE) and d[LINE] != LINE, code)


class FindAFeature(unittest.TestCase):
    def test_the_entry_and_its_words(self):
        find = between('const FIND = [', '  // the problems players')
        self.assertIn("['%s', ['Download'], " % ENTRY, find)
        kw = find_keywords(ENTRY).split()
        for w in ('import', 'someones', 'file', 'sarc', 'load', 'got', 'put', 'where'):
            self.assertIn(w, kw)
        # the entry opens the same fold, on Connect before a PS5 is paired
        self.assertIn("{view: 'download', open: 'localPick', find: 'Open a save on this computer'}],\n", find[find.index(ENTRY):])

    def test_the_words_are_translated_everywhere(self):
        kw = find_keywords(ENTRY)
        for code, d in LANGS.items():
            self.assertIn(kw, d, code)
            self.assertTrue(d[kw] and d[kw] != kw, code)
            self.assertIn('sarc', d[kw], code)
            self.assertNotIn('—', d[kw])
            old = 'friend friends modded mod someone sent another save other persons save someone elses discord website shared downloaded'
            self.assertNotIn(old, d, code)                           # re-keyed, not left behind

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_search_finds_it(self):
        src = between('  const W_EDIT = ', '  let findDlg = null')
        de = json.dumps({find_keywords(ENTRY): LANGS['de'][find_keywords(ENTRY)], ENTRY: LANGS['de'][ENTRY]}, ensure_ascii=False)
        script = """const DE = JSON.parse(process.argv[1]); let lang = 'en';
const T = s => lang === 'de' ? (DE[s] ?? s) : s;
const HELP = [['connect', 'Connecting and pairing', 'console', 0, [['not-listed', 'x', '']]]];
""" + src + """
const top = q => findResults(q).slice(0, 3).map(e => e.t);
const out = {};
for (const q of JSON.parse(process.argv[2])) out[q] = top(q);
lang = 'de'; for (const q of ['importieren', 'spielstanddatei', 'laden']) out['de:' + q] = top(q);
console.log(JSON.stringify(out));"""
        out = node(script, de, json.dumps(QUERIES))
        for q in QUERIES:
            self.assertIn(ENTRY, out[q], q)
        for q in ('importieren', 'spielstanddatei', 'laden'):
            self.assertIn(ENTRY, out['de:' + q], q)


if __name__ == '__main__':
    unittest.main()
