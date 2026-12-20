# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.62.0 (sliders-162; the idea is Vix (The Chud)'s): players kept asking where the body sliders are (Discord helpers:
"On the sliders", "Scroll down", "Under the NPC tab", "turn off 3d preview and scroll down"). They sat in NPC swap under
the whole list of characters and in Barber & salon's Character looks. Now:
- Body sliders is an Edit section of its own: a round tab in the section bar next to Wardrobe and gear and NPC swap,
  and a task card on the Edit home, rendered under Node here;
- the section opens on Paste a body code, then the sliders, already open (no "Show the sliders", no 3D preview, no
  list of characters before them), with the card's Experimental tag, "Tested on PS5" badge and notes as before;
- the old places (Character looks, NPC swap) keep a short "Body sliders" link to it;
- Find a feature reaches it for the words players use (body, sliders, body code, SGBODY, muscle, weight, butt,
  chest...), in every language, and a pasted SGBODY1 code opens it with the code in the box, never used by itself;
- Vix (The Chud) is credited in CREDITS.md and the in-app Credits, with no link;
- every new string is in all 14 languages, without dashes."""
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import nodescript  # noqa: E402
import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_charlooks_157 as CL

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CREDITS = (ROOT / 'CREDITS.md').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

KW = 'body sliders slider shape muscles muscle thick bigger curvy fat thin weight booty butt chest breasts hips thigh height size body code sgbody'
KW_CODE = 'body code sgbody sgbody1 paste share import copy friend sliders'
NEW = ['Weight, muscle, chest, butt and hips for Lucia and Jason, and body codes to share.',
       'The body sliders and body codes have their own section now.',
       'Paste a body code',
       'A body code starts with SGBODY1. It sets the sliders to the code’s amounts, for Lucia or Jason. Nothing changes in your save until you save your edits.',
       'Change Lucia’s or Jason’s body with the game’s own controls: weight and muscle for each part of the body, chest, butt and hips. Nothing changes in your save until you save your edits.',
       'Experimental options are on: you can use the sliders and body codes.',
       'Turn on Experimental options to use the sliders and body codes. The same switch is at the top of Wardrobe and gear.',
       KW, KW_CODE, 'Use this body code',
       'Opens Body sliders with the code in the box. Nothing changes until you use it and save your edits.',
       'the idea of making the Body sliders easy to find: their own section in Edit, with Paste a body code at the top.']
WORDS = ['body', 'sliders', 'slider', 'body code', 'sgbody', 'SGBODY', 'muscle', 'weight', 'butt', 'chest', 'booty', 'thick', 'hips']


def between(a, b):
    i = APP.index(a)
    return APP[i:APP.index(b, i)]


# the section bar and the Edit home, rendered with their own code
NAV_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const cut = (a, b) => { const i = js.indexOf(a); return js.slice(i, js.indexOf(b, i)); };
const src = cut('  const SECTIONS = [', '  // weapon and vehicle pictures') + cut('  function taskHub(s) {', '  // reading part of the save') + cut('  function renderStudioNav(view) {', '  function renderMain() {');
const nav = {dataset:{},firstElementChild:true}, context = {dataset:{}};
const ctx = {S: {slot: 'f', state: {}}, $: q => q === '#studio-modules' ? nav : context, xboxUI: () => false, stepsOf: () => [], esc: v => String(v ?? ''), ic: n => `<i:${n}>`, slotOf: () => ({file: 'f'}), slotTag: () => '', pendingDec: () => false,
  label: () => '', missionName: () => 'Mission', noteTag: () => '', saved: () => '', overallOf: () => null, supportNudge: () => '',
  paCard: () => '<pa-card>', nf: {format: String}, nf2: {format: String}, T: s => s, JSON, Object, Array, String};
vm.runInNewContext(src + '\nthis.api = {renderStudioNav, taskHub};', ctx);
ctx.S.tab = 'body'; ctx.api.renderStudioNav('edit'); const body = nav.innerHTML;
ctx.S.tab = 'money'; ctx.api.renderStudioNav('edit');
console.log(JSON.stringify({nav: body, navOther: nav.innerHTML, hub: ctx.api.taskHub({file: 'f', items: []})}));
"""

# Body sliders, Character looks and NPC swap, rendered with the harness of test_bodysliders_1591
PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), js.indexOf('  // ---- salon safety'));
const store = {}, calls = [];
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: false}, slot: 'f', tab: 'body'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`,
  wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`, ERR: {}, D: {}, draftOf: f => ctx.D,
  mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f', applied: null}), toast: m => { ctx.last = m; },
  wdRender() { calls.push('wdRender'); }, renderPending() {}, renderCounts() {}, $: q => null, $$: () => [], CSS: {escape: s => s},
  localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }}, loading: t => `<loading ${t}>`,
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), findGo: g => calls.push('findGo:' + JSON.stringify(g)),
  api: async u => { throw new Error('no request in this test'); }, setTimeout: f => calls.push('timer'),
  document: {addEventListener() {}, activeElement: null, body: {}}, main: {querySelector: () => null}, mmJoaat: t => t, navigator: {},
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\nthis.api = {panelBodySliders, panelNpcSwap, wdCharLooksStage, onNpcSwap, bsCount};', ctx);
const A = ctx.api, out = {}, s = {file: 'f', applied: null};
(async () => {
  out.off = A.panelBodySliders(s);
  ctx.S.wd.exp = true;
  out.on = A.panelBodySliders(s);
  ctx.S.wd.bsTyped = 'SGBODY1-0a0b0c0d';                  // a code carried in from Find a feature
  out.typed = A.panelBodySliders(s);
  ctx.S.wd.bsTyped = '';
  ctx.S.wd.who = 'jason';
  out.jason = A.panelBodySliders(s);
  ctx.S.wd.who = 'lucia';
  out.ns = A.panelNpcSwap(s);
  out.cl = A.wdCharLooksStage(s, 'lucia');
  const SL = R.sliders;
  ctx.D = {charLooks: {lucia: {shape: {[SL[0].id]: SL[0].opts[0][1], [SL[1].id]: SL[1].opts[0][1]}}, jason: {shape: {[SL[2].id]: SL[2].opts[0][1]}}}};
  out.count = A.bsCount(ctx.D);
  ctx.D = {};
  ctx.S.wd.who = 'lucia';
  await A.onNpcSwap('ns-body', {dataset: {who: 'jason'}});
  out.who = ctx.S.wd.who;
  out.calls = calls.filter(c => c.startsWith('findGo'));
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class TopLevel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proc = nodescript.run(['node', '-e', NAV_JS, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_a_tab_in_the_section_bar_next_to_npc_swap(self):
        nav = self.r['nav']
        tabs = re.findall(r'class="round sv-module" role="tab" id="tab-([a-z]+)"', nav)
        self.assertEqual(tabs[tabs.index('wardrobe'):tabs.index('wardrobe') + 3], ['wardrobe', 'npcswap', 'body'])
        self.assertRegex(nav, r'<button type="button" class="round sv-module" role="tab" id="tab-body" aria-selected="true" aria-controls="panel" tabindex="0" data-act="tab" data-tab="body">\s*<i:sliders><span class="lbl">Body sliders</span><span class="tag" data-count="body"></span>\s*</button>')
        self.assertIn('id="tab-body" aria-selected="false"', self.r['navOther'])          # from every other section too

    def test_a_task_card_on_the_edit_home(self):
        hub = self.r['hub']
        self.assertIn('data-act="tab" data-tab="body" id="task-body"', hub)
        card = hub[hub.index('id="task-body"'):]
        card = card[:card.index('</button>')]
        self.assertIn('Body sliders<span class="tag" data-count="body"></span>', card)
        self.assertIn('Weight, muscle, chest, butt and hips for Lucia and Jason, and body codes to share.', card)
        self.assertLess(hub.index('id="task-clothes"'), hub.index('id="task-body"'))   # next to Clothes and outfits

    def test_the_section_is_wired(self):
        self.assertIn("if (S.tab === 'body') return S.items[s.file]?.failed ? failed(S.items[s.file].failed) : S.items[s.file] ? panelBodySliders(s) : loading('Reading this save…');", APP)
        self.assertIn("if ((S.tab === 'npcswap' || S.tab === 'body') && !S.items[file]) {", APP)   # the looks and sliders read
        self.assertIn('n.body = bsCount(d);', APP)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Section(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = L.read(CL.save())
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(cls.read, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_paste_a_body_code_first_then_the_sliders_open(self):
        h = self.r['on']
        order = ['<h2>Body sliders</h2>', 'data-wd-exp', 'Who are you changing?', '>Paste a body code</label>',
                 'id="cl-sl-code-lucia"', 'data-act="cl-sl-paste"', 'class="cl-sliders"', 'type="range"']
        at = [h.index(x) for x in order]
        self.assertEqual(at, sorted(at), order)
        self.assertEqual(h.count('id="cl-sl-code-lucia"'), 1)                       # one box: the top one
        self.assertNotIn('Show the sliders', h)                                       # open, nothing to click first
        self.assertNotIn('ns-cards', h)                                               # no list of characters before them
        for x in ('preview', 'viewer', 'w3e', 'm3d', 'wdx'):                         # no 3D preview to turn off
            self.assertNotIn(x, h.lower(), x)
        self.assertEqual(h.count('data-cl-slider="'), len(self.read['sliders']))
        self.assertNotIn('disabled', h[h.index('id="cl-sl-code-lucia"'):h.index('data-act="cl-sl-copy"')])

    def test_labels_and_notes_as_before(self):
        h = self.r['on']
        self.assertIn('<span class="risk caution"><sign:caution>Experimental</span><tested:bodySliders></div>', h)
        self.assertIn('Tested on a PS5 by players: the body changed in the game with no problems. Not tested on an Xbox yet. Keep a backup of your save.', h)
        self.assertNotIn('<risk:', h)                                                 # no other tag than the card's
        self.assertNotIn('My Mods', h)
        self.assertNotIn('expcodes', h)

    def test_experimental_gate(self):
        h = self.r['off']
        self.assertIn('Turn on Experimental options to use the sliders and body codes.', h)
        for part in ('id="cl-sl-code-lucia"', 'data-act="cl-sl-paste"', 'type="range"'):
            tag = h[h.index(part):]
            self.assertIn('disabled', tag[:tag.index('>')], part)
        self.assertIn('Experimental options are on: you can use the sliders and body codes.', self.r['on'])

    def test_a_code_from_find_waits_in_the_box(self):
        self.assertIn('value="SGBODY1-0a0b0c0d"', self.r['typed'])
        self.assertIn('value=""', self.r['on'])

    def test_jason(self):
        h = self.r['jason']
        self.assertIn('id="cl-sl-code-jason"', h)
        self.assertIn('The game’s own body controls for Jason', h)

    def test_old_places_link_here(self):
        for k in ('ns', 'cl'):
            h = self.r[k]
            self.assertIn('class="callout info bs-link"', h, k)
            self.assertIn('data-act="ns-body" data-who="lucia"><i:sliders><span>Body sliders</span>', h, k)
            self.assertNotIn('data-cl-slider="', h, k)
        self.assertEqual(self.r['calls'], ['findGo:{"tab":"body"}'])                  # the link opens the section
        self.assertEqual(self.r['who'], 'jason')                                       # for that character
        self.assertEqual(self.r['count'], 3)                                           # the tab's count: sliders staged


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Find(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = between('  const W_EDIT = ', '  let findDlg = null')
        script = """const L = JSON.parse(process.argv[1]); let lang = 'en';
const T = s => lang === 'en' ? s : (L[lang][s] ?? s);
const HELP = [];
""" + src + """
const top = (q, n = 3) => findResults(q).slice(0, n).map(e => [e.t, e.go]);
const words = JSON.parse(process.argv[2]), out = {en: {}, langs: {}};
for (const w of words) out.en[w] = top(w);
out.code = findResults('  SGBODY1-0a0b0c0d.1a2b3c4d ').map(e => ({t: e.t, go: e.go, w: e.w}));
out.start = findResults('').map(e => e.t);
for (const l of Object.keys(L)) {
  lang = l;
  const kw = T(words.kw).split(/\\s+/).filter(Boolean);
  out.langs[l] = {title: top(T('Body sliders')), first: top(kw[0]), last: top(kw[kw.length - 2])};
}
console.log(JSON.stringify(out));"""
        langs = {c: {k: d[k] for k in (KW, KW_CODE, 'Body sliders', 'Paste a body code') if k in d} for c, d in LANGS.items()}
        words = WORDS[:]
        words_obj = json.dumps(words)
        script = script.replace("const words = JSON.parse(process.argv[2])", "const words = Object.assign(JSON.parse(process.argv[2]), {kw: %s})" % json.dumps(KW))
        proc = nodescript.run(['node', '-e', script, json.dumps(langs, ensure_ascii=False), words_obj], capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_players_words_go_straight_there(self):
        for w in WORDS:
            hits = self.r['en'][w]
            self.assertIn(['Body sliders', {'tab': 'body'}], hits, w)
        for w in ('body', 'sliders', 'body code', 'sgbody', 'muscle', 'chest', 'booty', 'thick'):
            self.assertEqual(self.r['en'][w][0][1].get('tab'), 'body', w)             # the first result (weight, butt, hips: in the first 3)

    def test_in_every_language(self):
        self.assertEqual(len(self.r['langs']), 15)
        for code, r in self.r['langs'].items():
            for k in ('title', 'first', 'last'):
                self.assertIn(['Body sliders', {'tab': 'body'}], r[k], (code, k))

    def test_a_pasted_body_code(self):
        c = self.r['code']
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]['t'], 'Use this body code')
        self.assertEqual(c[0]['go'], {'tab': 'body', 'find': 'Paste a body code', 'paste': {'body': 'SGBODY1-0a0b0c0d.1a2b3c4d'}})
        self.assertIn('Body sliders', self.r['start'])                                # among the first offers

    def test_paste_only_fills_the_box(self):
        paste = between('  function findPaste(p, file) {', '\n  }\n')
        self.assertIn('if (p.body) S.wd.bsTyped = p.body;', paste)
        self.assertIn("['Body sliders', [W_EDIT], '%s', {tab: 'body'}]," % KW, APP)
        self.assertIn("['Paste a body code', [W_EDIT, 'Body sliders'], '%s', {tab: 'body', find: 'Paste a body code'}]," % KW_CODE, APP)


class Credit(unittest.TestCase):
    def test_credits_md(self):
        row = next(x for x in CREDITS.splitlines() if 'Vix (The Chud)' in x)
        self.assertTrue(row.startswith('| **Vix (The Chud)** |'), row)
        self.assertIn('Body sliders easy to find', row)
        self.assertNotIn('](', row)                                                    # no link to a profile
        self.assertNotIn('http', row)
        self.assertNotIn('—', row)

    def test_in_app_credits(self):
        people = between('  const PEOPLE = [', '  const outLink')
        self.assertIn("['Vix (The Chud)', '', 'the idea of making the Body sliders easy to find: their own section in Edit, with Paste a body code at the top.']", people)
        self.assertNotIn('http', people[people.index('Vix (The Chud)'):])
        self.assertIn('<b data-no-i18n>${esc(name)}</b>', between('  function viewCredits() {', '\n  }\n'))


class Strings(unittest.TestCase):
    def test_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            self.assertIn(text, APP)
            self.assertNotIn('—', text)
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), (code, text[:40]))
                self.assertNotEqual(d[text], text, (code, text[:40]))
                self.assertNotIn('—', d[text], (code, text[:40]))
                self.assertNotIn('–', d[text], (code, text[:40]))
                self.assertEqual(text.count('{0}'), d[text].count('{0}'), (code, text[:40]))
                if 'SGBODY1' in text:
                    self.assertIn('SGBODY1', d[text], code)
        for code, d in LANGS.items():
            self.assertIn('sgbody', d[KW].split(), code)                              # the code's prefix in every language
            self.assertIn('Body sliders', d)

    def test_no_dashes_in_the_new_code(self):
        block = between('  // ---- Body sliders (1.62.0', '  // NPC swap\'s buttons')
        self.assertNotIn('—', block)
        self.assertNotIn('My Mods', block)


if __name__ == '__main__':
    unittest.main()
