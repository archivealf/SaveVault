# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""NPC faces (1.61.0, npcfaces; a player on Discord: "is there not a way to preview NPC model faces before selecting?").
ui/npcfaces.js: the picture's path (thumbs/npc/<joaat of the model name>.webp on the assets origin, from
thumbs/manifest.json's "npc" list), the portrait button (lazy pictures, the name as alt text, "Face preview: <name>"),
the fallback (the row's own round initial, unchanged, when there is no list, no picture for the model, or the picture
failed), and the listeners (a failed picture gives way to the initial; tap and Escape). Then the places a look is picked:
NPC swap's cards and Character looks' rows (ui/app.js), and the new Wardrobe's Play as another character sheet
(ui/wardrobe/index.js), each with zero pictures (the default today) and with one. On test_charlooks_157's small synthetic
save (nothing here comes from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import money
import test_charlooks_157 as CL
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
NF = UI / 'npcfaces.js'
APP = (UI / 'app.js').read_text(encoding='utf-8')
INDEX = (UI / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
CSS = (UI / 'styles.css').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')
STRINGS = ('Face preview', 'Point at a face, tap it or move to it with Tab to see it bigger.', 'Preview')
BASE = 'https://assets.example/g/k1/'
NAMES = ('cs_mandy', 'cs_andrea', 'player_story000_00', 'a_f_y_beach_01', 'CS_Vicki')


def h(name):
    return '%08x' % money.joaat(name.lower())


def node(script, *args):
    proc = nodescript.run(['node', '-e', script, *map(str, args)], capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


MODULE_JS = r"""
const F = require(process.argv[1]), names = JSON.parse(process.argv[2]), base = process.argv[3], out = {};
out.joaat = names.map(n => F.joaat(n));
out.key = names.map(n => F.key(n)).concat([F.key('0x1A2B3C4D'), F.key('1a2b3c4d'), F.key(''), F.key(null), F.key('cs mandy"><b>'), F.key('x'.repeat(200))]);
const man = {format: 'save-garage-thumbs/1', items: {lucia: ['aaaaaaaa'], jason: [], npc: [F.key('cs_andrea'), '0xBBBBBBBB', 'nothex!', 12, null, 'abc']}};
out.faces = [...F.faces(man)];
out.top = [...F.faces({format: 'save-garage-thumbs/1', npc: [F.key('cs_mandy')]})];
out.own = [...F.faces({format: 'save-garage-npc-thumbs/1', size: 256, items: [F.key('cs_vicki'), 'zz']})];
out.none = [F.faces(null).size, F.faces({}).size, F.faces({format: 'save-garage-thumbs/1', items: {lucia: ['aaaaaaaa']}}).size,
            F.faces({format: 'other/1', items: {npc: [F.key('cs_andrea')]}}).size, F.faces({format: 'save-garage-thumbs/1', items: {npc: 'cs_andrea'}}).size];
const set = F.faces(man);
out.url = F.url('cs_andrea', set, base);
out.urlHash = F.url('0xbbbbbbbb', set, base);
out.urlMissing = [F.url('cs_mandy', set, base), F.url('cs_andrea', set, ''), F.url('cs_andrea', null, base), F.url('', set, base), F.url('cs_andrea', set, 'not a url')];
const fb = '<span class="pa-av" data-pa-av="andrea" aria-hidden="true">A</span>';
out.noPic = F.html({name: 'Andrea', url: '', fallback: fb});
out.noPicDefault = F.html({name: 'Andrea'});
out.pic = F.html({name: 'Andrea', url: out.url, fallback: fb, label: 'Gesichtsvorschau'});
out.picEsc = F.html({name: 'Dre\'Quan <b>', url: out.url + '?a="x"', fallback: fb});
// the listeners, on a small stand-in document: a picture in, a picture that failed, a tap, Escape
const H = {}, attrs = {'aria-expanded': 'false'};
const btn = {getAttribute: k => attrs[k] ?? null, setAttribute: (k, v) => { attrs[k] = String(v); }, removeAttribute: k => { delete attrs[k]; },
  hasAttribute: k => k in attrs, matches: s => s === '[data-npcf]' || (s === ':hover' && false), contains: () => false, parentElement: null};
const fbEl = {id: 'initial'};
btn.firstElementChild = fbEl;
btn.replaceWith = x => { out.replaced = x.id; };
btn.closest = s => (s === '[data-npcf]' ? btn : null);
const doc = {addEventListener: (k, f) => { (H[k] ||= []).push(f); }, querySelectorAll: () => [btn], querySelector: () => btn, activeElement: null};
out.installed = [F.install(doc), F.install(doc)];
const cls = new Set(), img = {src: out.url, classList: {add: c => cls.add(c)}, matches: s => s === '.npcf-img' || s === 'img[data-npcf-img]', closest: () => btn};
H.load[0]({target: img});
out.isIn = cls.has('is-in');
H.click[0]({target: {closest: () => btn}});
out.afterTap = attrs['aria-expanded'];
H.click[0]({target: {closest: () => btn}});
out.afterTap2 = attrs['aria-expanded'];
H.click[0]({target: {closest: () => btn}});
let prevented = false;
H.keydown[0]({key: 'Escape', preventDefault: () => { prevented = true; }});
out.esc = [prevented, attrs['aria-expanded'], 'data-npcf-hide' in attrs];
H.focusout[0]({target: btn});
out.afterBlur = [attrs['aria-expanded'], 'data-npcf-hide' in attrs];
H.error[0]({target: img});
out.failed = F.failed.has(out.url);
out.urlAfterFail = F.url('cs_andrea', set, base);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Module(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = node(MODULE_JS, NF, json.dumps(NAMES), BASE)

    def test_hash_is_the_games(self):
        """The key is the joaat of the model name, lowercase, as the engine computes it; a hash given as one is kept."""
        self.assertEqual(self.r['joaat'], [h(n) for n in NAMES])
        self.assertEqual(self.r['key'][:len(NAMES)], [h(n) for n in NAMES])
        self.assertEqual(self.r['key'][len(NAMES):], ['1a2b3c4d', '1a2b3c4d', '', '', '', ''])

    def test_manifest_list(self):
        """thumbs/manifest.json's "npc" (under items, or at the top): 8-hex-digit hashes only; anything else is empty."""
        self.assertEqual(self.r['faces'], [h('cs_andrea'), 'bbbbbbbb'])
        self.assertEqual(self.r['top'], [h('cs_mandy')])
        self.assertEqual(self.r['own'], [h('cs_vicki')])           # thumbs/npc/manifest.json, render.mjs --npc
        self.assertEqual(self.r['none'], [0, 0, 0, 0, 0])

    def test_path(self):
        self.assertEqual(self.r['url'], f'{BASE}thumbs/npc/{h("cs_andrea")}.webp')
        self.assertEqual(self.r['urlHash'], f'{BASE}thumbs/npc/bbbbbbbb.webp')
        self.assertEqual(self.r['urlMissing'], ['', '', '', '', ''])

    def test_fallback_is_the_initial_unchanged(self):
        fb = '<span class="pa-av" data-pa-av="andrea" aria-hidden="true">A</span>'
        self.assertEqual(self.r['noPic'], fb)
        self.assertNotIn('<img', self.r['noPic'] + self.r['noPicDefault'])
        self.assertIn('class="npcf-ini" aria-hidden="true">A<', self.r['noPicDefault'])

    def test_button_lazy_alt(self):
        p = self.r['pic']
        self.assertTrue(p.startswith('<button type="button" class="npcf" data-npcf aria-expanded="false" aria-label="Gesichtsvorschau: Andrea" data-no-i18n>'), p)
        self.assertIn('<span class="pa-av" data-pa-av="andrea" aria-hidden="true">A</span>', p)    # the initial underneath
        imgs = re.findall(r'<img [^>]*>', p)
        self.assertEqual(len(imgs), 2)
        for i in imgs:
            self.assertIn('loading="lazy"', i)
            self.assertIn('decoding="async"', i)
            self.assertIn(f'src="{self.r["url"]}"', i)
            self.assertIn('data-npcf-img', i)
            self.assertNotRegex(i, r'\bon[a-z]+=')                 # no inline handlers: the CSP allows none
        self.assertIn('alt="Andrea"', imgs[0])
        self.assertIn('class="npcf-img"', imgs[0])
        self.assertIn('alt=""', imgs[1])                           # the bigger one: the button already says the name
        self.assertIn('<span class="npcf-big" aria-hidden="true">', p)
        self.assertIn('<span class="npcf-big-n">Andrea</span>', p)

    def test_escaped(self):
        p = self.r['picEsc']
        self.assertIn('alt="Dre&#39;Quan &lt;b&gt;"', p)
        self.assertIn('aria-label="Face preview: Dre&#39;Quan &lt;b&gt;"', p)
        self.assertIn('?a=&quot;x&quot;', p)
        self.assertNotIn('<b>', p)

    def test_listeners(self):
        r = self.r
        self.assertEqual(r['installed'], [True, False])            # once per document
        self.assertTrue(r['isIn'])
        self.assertEqual((r['afterTap'], r['afterTap2']), ('true', 'false'))
        self.assertEqual(r['esc'], [True, 'false', True])          # Escape hides it (and stops there)
        self.assertEqual(r['afterBlur'], ['false', False])
        self.assertEqual(r['replaced'], 'initial')                 # a failed picture: the initial in its place
        self.assertTrue(r['failed'])
        self.assertEqual(r['urlAfterFail'], '')                    # and not asked for again


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const F = require(process.argv[3]), base = process.argv[4];
const src = js.slice(js.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), js.indexOf('  // ---- salon safety'));
const calls = [];
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true}, slot: 'f', tab: 'npcswap', models3d: null}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`,
  wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`, ERR: {}, D: {}, draftOf: f => ctx.D,
  mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f', applied: null}), toast: () => {},
  wdRender() {}, renderPending() {}, renderCounts() {}, renderMain() { calls.push('renderMain'); }, $: () => null, $$: () => [], CSS: {escape: s => s},
  localStorage: {getItem: () => null, setItem() {}}, loading: t => `<loading ${t}>`,
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), findGo: () => {},
  api: async u => { calls.push('api:' + u); return {assets: {base}}; },
  m3dFetchJson: async u => { calls.push('fetch:' + u); return ctx.thumbs; }, setTimeout: () => {},
  document: {addEventListener() {}, activeElement: null, body: {}}, main: {querySelector: () => null}, mmJoaat: t => t,
  SGNpcFaces: F, URL, JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\nthis.page = {panelNpcSwap, wdCharLooksStage, npcfUrl, NPCF};', ctx);
const A = ctx.page, out = {}, s = {file: 'f', applied: null};
(async () => {
  // no pictures anywhere (today): the list's manifest has no "npc"
  ctx.thumbs = {format: 'save-garage-thumbs/1', items: {lucia: [], jason: []}};
  out.zero = A.panelNpcSwap(s);
  await new Promise(r => setImmediate(r));
  out.zeroAfter = A.panelNpcSwap(s);
  out.zeroCl = A.wdCharLooksStage(s, 'lucia');
  out.zeroCalls = calls.splice(0);
  // the faces read alone (NPC swap, no 3D models' list): Andrea has one
  A.NPCF.set = null;
  ctx.thumbs = {format: 'save-garage-thumbs/1', items: {lucia: [], jason: [], npc: [F.key('cs_andrea')]}};
  A.panelNpcSwap(s);
  await new Promise(r => setImmediate(r));
  out.oneCalls = calls.splice(0);
  out.one = A.panelNpcSwap(s);
  out.oneCl = A.wdCharLooksStage(s, 'lucia');
  // with the 3D models' list (m3dManifest's npcFaces): its own set and base win
  ctx.S.models3d = {assets: {base: base + 'm/'}, manifest: {npcFaces: new Set([F.key('cs_mandy')])}};
  out.m3d = [A.npcfUrl('cs_mandy'), A.npcfUrl('cs_andrea')];
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


def cards(html):
    return {m[0]: m[1] for m in re.findall(r'<li class="ns-card [^"]*" data-nsid="([^"]+)">([\s\S]*?)</li>', html)}


def rows(html):
    return {m[0]: m[1] for m in re.findall(r'<li class="of-srow cl-row[^"]*" data-clid="([^"]+)">([\s\S]*?)</li>\s*(?=<li|</ul>)', html)}


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(L.read(CL.save()), fh)
            cls.r = node(PAGE_JS, UI / 'app.js', f, NF, BASE)

    def test_zero_pictures_is_the_default(self):
        """No "npc" list: every card and row keeps its round initial, no picture, no button, no note; and the faces'
        list is asked once (the models' address, then thumbs/manifest.json), not again."""
        for h_ in (self.r['zero'], self.r['zeroAfter'], self.r['zeroCl']):
            self.assertNotIn('data-npcf', h_)
            self.assertNotIn('npcf-img', h_)
            self.assertNotIn('thumbs/npc', h_)
            self.assertNotIn('npcf-note', h_)
        c = cards(self.r['zeroAfter'])
        self.assertIn('<span class="pa-av" data-pa-av="andrea" aria-hidden="true">A</span>', c['andrea'])
        self.assertIn('<span class="pa-av" data-pa-av="andrea" aria-hidden="true">A</span>', rows(self.r['zeroCl'])['andrea'])
        self.assertEqual(self.r['zeroCalls'], ['api:/api/models3d', f'fetch:{BASE}thumbs/manifest.json', f'fetch:{BASE}thumbs/npc/manifest.json'])

    def test_one_picture(self):
        url = f'{BASE}thumbs/npc/{h("cs_andrea")}.webp'
        self.assertEqual(self.r['oneCalls'], ['api:/api/models3d', f'fetch:{BASE}thumbs/manifest.json', 'renderMain'])
        for html, pick in ((self.r['one'], cards), (self.r['oneCl'], rows)):
            got = pick(html)
            a = got['andrea']
            self.assertIn('aria-label="Face preview: Andrea"', a)
            self.assertRegex(a, r'<img class="npcf-img" src="%s" alt="Andrea" [^>]*loading="lazy"' % re.escape(url))
            self.assertIn('data-pa-av="andrea"', a)                    # the initial stays underneath
            self.assertNotIn('data-npcf', got['mandy'])                # no picture for Mandy: her initial alone
            self.assertIn('<span class="pa-av" data-pa-av="mandy" aria-hidden="true">M</span>', got['mandy'])
            self.assertIn('<p class="note npcf-note"><b>Preview</b> <span>Point at a face, tap it or move to it with Tab to see it bigger.</span></p>', html)

    def test_models_list_wins(self):
        self.assertEqual(self.r['m3d'], [f'{BASE}m/thumbs/npc/{h("cs_mandy")}.webp', ''])


SHEET_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8'), F = require(process.argv[2]), url = process.argv[3];
const src = js.slice(js.indexOf('const CHAR_NOW = '), js.indexOf('let charsTimer'));
const dlg = {innerHTML: '', contains: () => false, querySelector: () => null};
const presets = [{id: 'andrea', name: 'Andrea', model: 'cs_andrea', pieces: 9, face: ''}, {id: 'mandy', name: 'Mandy', model: 'cs_mandy', pieces: 30, confirmed: true, tested: true, face: ''}];
const R = {experimental: true, who: {lucia: {now: 'own', presets}, jason: {now: 'own', presets: []}}};
const ctx = {current: {ui: {}}, WHO_NAME: {lucia: 'Lucia', jason: 'Jason'}, icon: n => `<i:${n}>`, q: (c, sel) => (sel === '[data-wdx-chars-dlg]' ? dlg : null),
  String, Number, Object, Array, JSON, Set, Map};
vm.runInNewContext(src + '\nthis.drawChars = drawChars;', ctx);
const host = {charLooks: () => R, file: () => 'f', demo: false};
const c = {root: {}, host, esc: v => String(v ?? '').replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch])), t: s => s, store: {get: () => ({who: 'lucia'})}};
const out = {};
ctx.drawChars(c); out.noModule = dlg.innerHTML;                 // the page without ui/npcfaces.js
ctx.SGNpcFaces = F;
ctx.drawChars(c); out.zero = dlg.innerHTML;                     // no picture for anyone
presets[0].face = url;
ctx.drawChars(c); out.one = dlg.innerHTML;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class WardrobeSheet(unittest.TestCase):
    URL = f'{BASE}thumbs/npc/{h("cs_andrea")}.webp'

    @classmethod
    def setUpClass(cls):
        cls.r = node(SHEET_JS, UI / 'wardrobe' / 'index.js', NF, cls.URL)

    def test_initials_without_pictures(self):
        for k in ('noModule', 'zero'):
            h_ = self.r[k]
            self.assertEqual(len(re.findall(r'<span class="wdx-ch-av" aria-hidden="true" data-no-i18n>[AM]</span>', h_)), 2, k)
            self.assertNotIn('data-npcf', h_)
            self.assertNotIn('<img class="npcf-img"', h_)
            self.assertNotIn('wdx-ch-peek', h_)

    def test_face_on_the_card(self):
        h_ = self.r['one']
        self.assertIn('aria-label="Face preview: Andrea"', h_)
        self.assertRegex(h_, r'<img class="npcf-img" src="%s" alt="Andrea" [^>]*loading="lazy"' % re.escape(self.URL))
        self.assertIn('<span class="wdx-ch-av" aria-hidden="true" data-no-i18n>M</span>', h_)   # Mandy: no picture
        self.assertEqual(h_.count('data-npcf '), 1)
        self.assertIn('<p class="wdx-fine wdx-ch-peek"><b>Preview</b>', h_)


class Static(unittest.TestCase):
    def test_loaded_before_the_page(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertLess(html.index('src="npcfaces.js"'), html.index('src="app.js"'))

    def test_host_gives_the_face(self):
        """The new Wardrobe's host (nw3CharLooks) hands each look its picture; the manifest reader keeps the list."""
        self.assertIn("face: npcfUrl(p.model)", APP)
        self.assertIn("out.npcFaces = globalThis.SGNpcFaces?.faces(tj) || new Set();", APP)
        self.assertIn('npcFace(p)', INDEX)

    def test_css(self):
        """44 px touch target, the bigger picture on hover (pointer devices), focus and tap, Escape's hide, motion."""
        self.assertIn('min-inline-size: 2.75rem; min-block-size: 2.75rem;', CSS)
        for s in ('.npcf:focus-visible .npcf-big, .npcf[aria-expanded="true"] .npcf-big { display: grid; }',
                  '@media (hover: hover) and (pointer: fine) { .npcf:hover .npcf-big { display: grid; } }',
                  '.npcf[data-npcf-hide] .npcf-big { display: none; }', '.npcf-img.is-in { opacity: 1; }',
                  '@media (prefers-reduced-motion: reduce) { .npcf-img { transition: none; } }'):
            self.assertIn(s, CSS)

    def test_no_eval_and_no_em_dash(self):
        js = NF.read_text(encoding='utf-8')
        for bad in ('eval(', 'new Function', 'innerHTML', 'onerror=', 'onload='):
            self.assertNotIn(bad, js)
        for text in (js, *STRINGS):
            self.assertNotIn(chr(0x2014), text)

    def test_words_in_every_language(self):
        for code in LANGS:
            d = json.loads((UI / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            for k in STRINGS:
                self.assertTrue(d.get(k, '').strip(), (code, k))
                self.assertNotIn(chr(0x2014), d[k], (code, k))
        self.assertEqual(len(list((UI / 'i18n').glob('*.json'))), len(LANGS))


if __name__ == '__main__':
    unittest.main()
