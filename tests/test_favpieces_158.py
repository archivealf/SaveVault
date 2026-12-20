# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Favourite pieces (1.58.0, branch favpieces-158; Discord feature thread 1580873289234911302: "a Favourites tab, the
ability to favourite single clothing pieces"). A heart on each garment, in the classic Outfit editor's picker (ui/app.js
w3ePicker) and in the new Wardrobe (Browse's tiles, the Wearing strip's chips and selected piece, the Looks rail's
Favourites), all keeping the same record in this browser (localStorage sg-wdx-favs, v 1: ui/favpieces.js and looks.js),
per character and in the colour it was given in. A Favourites chip shows only them, in a category or in Everything,
the newest first, each tile in its favourite colour. Back up or move favourites: a file or text (exportText,
importText), read strictly and added to what is there.

Run in Node: the record (round trip, per character, newest first, the cap, a full browser, another version), the file
(export, import, merge, refusals), the new Wardrobe's modules wired as the shell wires them (bus, store, builder, looks;
browse.localQuery over the real catalogue fixture), the classic picker's own code with stand-ins, and the words in all
14 languages."""
import json
import re
import shutil
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
WD = UI / 'wardrobe'
FP = UI / 'favpieces.js'
APP = (UI / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
EM = '—'

# the new words (dev_scratch/i18n/delta_158_favpieces.py) and the ones reused
WORDS = ('No favourites here yet. Press the heart on a piece to keep it here.', 'Show only your favourites',
         'Back up or move favourites', 'Favourites stay in this browser. Keep a copy, or move them to another computer or browser.',
         'Download favourites', 'Copy favourites', 'Open a favourites file', 'Paste favourites here', 'Import favourites',
         'Favourites file saved to your downloads.', 'Favourites copied. Paste them into Save Garage on another computer or browser.',
         'Couldn’t copy the favourites. Use Download favourites instead.', 'Imported 1 favourite.', 'Imported {0} favourites.',
         'Nothing new to import: you have these favourites already.', 'That isn’t a Save Garage favourites file.',
         'This browser has no room left for more favourites.')
REUSED = ('Favourites', 'Favourite', 'Add to favourites', 'Remove from favourites', 'Show everything', 'Added to favourites.',
          'Removed from favourites.')


def run(cmd, module=False):
    r = nodescript.run([NODE, *(['--input-type=module'] if module else []), '-e', *cmd], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


STORAGE = r'''
const F = require(process.argv[1]);
const store = (full = false) => { const m = new Map(); return {m, getItem: k => (m.has(k) ? m.get(k) : null),
  setItem: (k, v) => { if (full) throw new Error('QuotaExceededError'); m.set(k, String(v)); }}; };
const hex = n => n.toString(16).padStart(8, '0');
const ids = (L, w) => F.list(L, w).map(x => x.id);
const out = {};
const L = store();
out.empty = ids(L, 'lucia');
F.set(L, 'AAAAAAAA', 'lucia', true, 1000);
F.set(L, 'bbbbbbbb', 'lucia', true, 2000);
F.set(L, 'cccccccc', 'jason', true, 3000);
out.lucia = ids(L, 'lucia'); out.jason = ids(L, 'jason');
out.has = [F.has(L, 'aaaaaaaa', 'lucia'), F.has(L, 'AAAAAAAA', 'lucia'), F.has(L, 'aaaaaaaa', 'jason')];
out.toggle = [F.toggle(L, 'aaaaaaaa', 'lucia', 4000), ids(L, 'lucia'), F.toggle(L, 'aaaaaaaa', 'lucia', 5000), ids(L, 'lucia')];
out.bad = [F.set(L, 'xyz', 'lucia'), F.set(L, '0000000g', 'lucia'), F.set(null, 'aaaaaaaa', 'lucia')];
out.raw = JSON.parse(L.m.get(F.KEY));
F.set(L, 'dddddddd', 'lucia'); F.set(L, 'dddddddd', 'jason'); F.set(L, 'dddddddd', 'jason', false);
out.perChar = [F.has(L, 'dddddddd', 'lucia'), F.has(L, 'dddddddd', 'jason')];
out.order = [...F.order(L, 'lucia').entries()];
// the cap: the oldest go
const C = store();
for (let i = 1; i <= F.MAX + 20; i++) F.set(C, hex(i), 'lucia', true, i);
out.cap = [F.list(C, 'lucia').length, F.list(C, 'lucia')[0].id, F.has(C, hex(1), 'lucia')];
// another version is read as nothing (and a record's looks are kept by a heart)
const V = store(); V.setItem(F.KEY, JSON.stringify({v: 2, items: [{id: 'aaaaaaaa', who: 'lucia'}]}));
out.v2 = ids(V, 'lucia');
const K = store(); K.setItem(F.KEY, JSON.stringify({v: 1, items: [], looks: [{id: 'mine:1', who: 'lucia', outfit: {pieces: [{id: 'eeeeeeee'}]}}], extra: 7}));
F.set(K, 'aaaaaaaa', 'lucia');
const kr = JSON.parse(K.m.get(F.KEY));
out.kept = [kr.looks.length, kr.extra, kr.items.length];
// a full browser: nothing kept, and toggle says so
const X = store(true);
out.full = [F.set(X, 'aaaaaaaa', 'lucia'), F.toggle(X, 'aaaaaaaa', 'lucia')];
// the file: pieces and favourite looks (no picture), read back into another browser
const E = store();
E.setItem(F.KEY, JSON.stringify({v: 1, items: [{id: 'aaaaaaaa', who: 'lucia', at: 9}, {id: 'bbbbbbbb', who: 'jason', at: 8}, {id: 'nothex!!', who: 'lucia'}],
  looks: [{id: 'story:x', who: 'lucia', source: 'story', name: 'Beach <b>', game: true, tags: ['beach', 'NOT A TAG'], thumb: {url: 'data:image/png;base64,AAAA'},
    outfit: {who: 'lucia', slot: '11111111', pieces: [{id: 'AAAAAAAA', state: '44e21c90'}, {id: 'aaaaaaaa'}, {id: 'bad'}]}}]}));
const text = F.exportText(E, 0);
out.file = JSON.parse(text);
out.fileName = F.fileName(0);
const N = store();
F.set(N, 'ffffffff', 'lucia', true, 1);
out.imp = F.importText(N, text);
out.after = [ids(N, 'lucia'), ids(N, 'jason'), JSON.parse(N.m.get(F.KEY)).looks.map(l => [l.id, l.thumb, l.outfit.pieces.length])];
out.again = F.importText(N, text);
out.refused = ['', '  ', 'not json', JSON.stringify({format: 'save-garage-outfits', v: 1}), JSON.stringify({format: F.FORMAT, v: 2, pieces: [{id: 'aaaaaaaa', who: 'lucia'}]}),
  JSON.stringify({format: F.FORMAT, v: 1, pieces: [{id: 'zz', who: 'lucia'}, {id: 'aaaaaaaa', who: 'trevor'}, {id: 'aaaaaaaa'}], looks: [{id: 'x', who: 'lucia', outfit: {pieces: []}}]}),
  JSON.stringify({format: F.FORMAT, v: 1, pieces: [{id: 'aaaaaaaa', who: 'lucia', pad: 'x'.repeat(600000)}]})].map(t => F.importText(N, t).code);
out.fullImp = F.importText(store(true), text);
console.log(JSON.stringify(out));
'''


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Record(unittest.TestCase):
    """ui/favpieces.js: the record both editors keep, and the favourites file."""

    @classmethod
    def setUpClass(cls):
        cls.o = run([STORAGE, str(FP)])

    def test_round_trip_per_character_newest_first(self):
        o = self.o
        self.assertEqual(o['empty'], [])
        self.assertEqual(o['lucia'], ['bbbbbbbb', 'aaaaaaaa'], 'newest first, ids in lower case')
        self.assertEqual(o['jason'], ['cccccccc'])
        self.assertEqual(o['has'], [True, True, False])
        self.assertEqual(o['perChar'], [True, False], 'a piece both can wear is favoured per character')
        self.assertEqual(o['raw']['v'], 1)
        self.assertEqual(o['raw']['items'][0]['who'], 'lucia')
        self.assertIsInstance(o['raw']['items'][0]['at'], int)

    def test_toggle(self):
        off, after_off, on, after_on = self.o['toggle']
        self.assertIs(off, False)
        self.assertNotIn('aaaaaaaa', after_off)
        self.assertIs(on, True)
        self.assertEqual(after_on[0], 'aaaaaaaa', 'favoured again: the newest')
        self.assertEqual(self.o['bad'], [False, False, False])

    def test_limits(self):
        o = self.o
        self.assertEqual(o['cap'], [500, '00000208', False], 'at most 500: the oldest go')
        self.assertEqual(o['v2'], [], 'another version of the record reads as nothing')
        self.assertEqual(o['kept'], [1, 7, 1], 'a heart keeps the favourite looks and anything else in the record')
        self.assertEqual(o['full'], [False, None], 'a full browser keeps nothing and says so')

    def test_file_round_trip(self):
        o = self.o
        f = o['file']
        self.assertEqual((f['format'], f['v']), ('save-garage-favourites', 1))
        self.assertEqual([(p['id'], p['who']) for p in f['pieces']], [('aaaaaaaa', 'lucia'), ('bbbbbbbb', 'jason')], 'only real ids')
        lk = f['looks'][0]
        self.assertNotIn('thumb', lk, 'a picture never goes in the file')
        self.assertEqual(lk['tags'], ['beach'])
        self.assertEqual([p['id'] for p in lk['outfit']['pieces']], ['aaaaaaaa'], 'each piece once, real ids only')
        self.assertEqual(o['fileName'], 'save-garage-favourites-1970-01-01.json')
        self.assertEqual(o['imp'], {'ok': True, 'pieces': 2, 'looks': 1})
        lucia, jason, looks = o['after']
        self.assertEqual(lucia, ['ffffffff', 'aaaaaaaa'], "this browser's own stay first")
        self.assertEqual(jason, ['bbbbbbbb'])
        self.assertEqual(looks, [['story:x', None, 1]])
        self.assertEqual(o['again'], {'ok': True, 'pieces': 0, 'looks': 0}, 'nothing twice')

    def test_file_refusals(self):
        self.assertEqual(self.o['refused'], ['fav_empty', 'fav_empty', 'fav_format', 'fav_format', 'fav_format', 'fav_empty', 'fav_size'])
        self.assertEqual(self.o['fullImp'], {'ok': False, 'code': 'fav_room'})


WARDROBE = r'''
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const [W, TESTS, FPF, FIX, GS] = process.argv.slice(1);
const require = createRequire(FPF);
globalThis.SGSearch = require(GS);
const FP = require(FPF);
const [Bus, St, Bu, Br, Lk, Fx] = await Promise.all(['bus.js', 'store.js', 'builder.js', 'browse.js', 'looks.js'].map(f => import(W + f)).concat(import(TESTS + 'wardrobe3d_browse_fixture.mjs')));
const doc = JSON.parse(readFileSync(FIX, 'utf8'));
const items = Fx.fromFixture(doc);
const data = Fx.createData(items, {localQuery: Br.localQuery, search: () => globalThis.SGSearch, subs: doc.subs});
await data.load('lucia'); await data.load('jason');
const mem = new Map(), local = {getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v))};
const bus = Bus.create(), store = St.create({bus, session: null, initial: {who: 'lucia', file: ''}});
const host = {file: () => '', experimental: () => false, who: () => store.get().who, T: s => s, outfitEditor: async () => null, models3d: () => null, api: async () => ({})};
const ctx = {bus, store, data, host, local, esc: s => String(s), css() {}, t: s => s};
ctx.builder = Bu.create(ctx); ctx.looks = Lk.create(ctx);
// the Wearing strip in a stand-in region: its HTML, and its click handler
let html = '', click = null;
const box = {set innerHTML(v) { html = v; }, get innerHTML() { return html; }, querySelector() { return null; }, contains() { return false; }, remove() {}};
const el = {insertAdjacentHTML() {}, querySelector: s => (s === '[data-wdx-wear]' ? box : null), addEventListener(n, f) { if (n === 'click') click = f; }, removeEventListener() {}, contains: () => true};
ctx.builder.mount(el); ctx.looks.mount(null);
const settle = async () => { for (let i = 0; i < 6; i++) await new Promise(r => setTimeout(r, 0)); };
const favEv = []; bus.on('item:fav', d => favEv.push(d));
const press = (b, id) => click({target: {closest: () => ({dataset: {wdxB: b, wdxId: id}, tagName: 'BUTTON', closest: () => null})}});
const out = {};
// a Lucia top with three colours or more, and a pair of shoes with two
const models = cat => { const m = new Map(); for (const it of items.lucia.values()) if (it.cat === cat && it.colours.length >= (cat === 'tops' ? 3 : 2) && !m.has(it.model)) m.set(it.model, it.colours); return [...m.values()]; };
const [top] = models('tops'), [shoes] = models('shoes');
out.top = top.slice(0, 3); out.shoe = shoes[1];
// Browse's heart (as browse.js emits it), then the Looks rail's API
bus.emit('item:fav', {id: top[1], on: true, who: 'lucia', from: 'browse'});
ctx.looks.favourite('item', shoes[1], true);
out.favs = ctx.looks.favourites('item', 'lucia');
out.shared = FP.list(local, 'lucia').map(x => x.id);                  // the classic editor reads the same record
out.jasonFavs = ctx.looks.favourites('item', 'jason');
// the Favourites list (browse.js query): only these, newest first, each tile in its favourite colour
const all = [...items.lucia.values()];
const fq = (p = {}, ids = ctx.looks.favourites('item', 'lucia')) => Br.localQuery(all, {who: 'lucia', cat: 'all', sub: 'all', q: '', facets: {}, sort: 'relevance', ...p},
  {search: globalThis.SGSearch, only: new Set(ids), rank: new Map(ids.map((id, i) => [id, i]))});
const everything = fq(), tops = fq({cat: 'tops'}), shoesOnly = fq({cat: 'shoes'}), none = fq({cat: 'hats'});
out.everything = [everything.ids, everything.total, everything.counts.cat];
out.tops = tops.ids; out.shoes = shoesOnly.ids; out.none = none.total;
out.plainFirst = Br.localQuery(all, {who: 'lucia', cat: 'tops', sub: 'all', q: '', facets: {}, sort: 'relevance'}).ids.includes(top[0]);
// two colours of one top favoured: one tile, the newest's colour
ctx.looks.favourite('item', top[2], true);
out.twoColours = fq({cat: 'tops'}).ids;
// the Wearing strip: since 1.60.0 (wdxnext) the heart is in the selected piece's details, not on the chip
bus.emit('item:try', {id: top[1], who: 'lucia'}); await settle();
store.set({selected: null}); await settle();
out.chipHeart = [html.includes(`data-wdx-piece="${top[1]}"`), /data-wdx-b="fav"[ >]/.test(html)];
store.set({selected: top[1]}); await settle();
out.detail = new RegExp(`data-wdx-b="fav-sel" data-wdx-id="${top[1]}" aria-pressed="true"`).test(html);
press('fav-sel', top[1]); await settle();
out.afterPress = [ctx.looks.isFavourite('item', top[1]), favEv.at(-1), new RegExp(`data-wdx-b="fav-sel" data-wdx-id="${top[1]}" aria-pressed="false"`).test(html)];
press('fav-sel', top[1]); await settle();
out.afterPress2 = [ctx.looks.isFavourite('item', top[1]), favEv.at(-1)?.on, new RegExp(`data-wdx-b="fav-sel" data-wdx-id="${top[1]}" aria-pressed="true"`).test(html)];
// Jason's favourites are his own
store.set({who: 'jason'});
out.jasonSees = ctx.looks.isFavourite('item', shoes[1]);
store.set({who: 'lucia'});
// the rail's import: added, and every heart told (item:fav with no id)
globalThis.SGFavPieces = FP;
const other = new Map(), oL = {getItem: k => other.get(k) ?? null, setItem: (k, v) => other.set(k, String(v))};
FP.set(oL, 'abcdef01', 'lucia', true, 1);
const n = favEv.length;
out.imp = ctx.looks.favImport(FP.exportText(oL));
out.impEv = favEv.slice(n);
out.afterImp = ctx.looks.favourites('item', 'lucia');
out.badImp = ctx.looks.favImport('{"format": "nope"}');
console.log(JSON.stringify(out));
'''


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Wardrobe(unittest.TestCase):
    """The new Wardrobe's modules wired as the shell wires them, on the real catalogue fixture."""

    @classmethod
    def setUpClass(cls):
        cls.o = run([WARDROBE, WD.as_uri() + '/', (ROOT / 'tests').as_uri() + '/', str(FP), str(ROOT / 'tests' / 'fixtures' / 'wardrobe3d_browse.json'), str(UI / 'garmentsearch.js')], module=True)

    def test_one_record_for_every_heart(self):
        o = self.o
        self.assertEqual(o['favs'], [o['shoe'], o['top'][1]], "Browse's heart and the rail's, newest first")
        self.assertEqual(o['shared'], o['favs'], "the classic Outfit editor reads the same favourites")
        self.assertEqual(o['jasonFavs'], [])
        self.assertFalse(o['jasonSees'])

    def test_favourites_list(self):
        o = self.o
        ids, total, cats = o['everything']
        self.assertEqual(ids, [o['shoe'], o['top'][1]], 'Everything: only the favourites, the newest first')
        self.assertEqual(total, 2)
        self.assertEqual({k: v for k, v in cats.items() if v}, {'tops': 1, 'shoes': 1}, 'the categories count favourites')
        self.assertEqual(o['tops'], [o['top'][1]], 'per category, in the colour it was favoured in (not the first colour)')
        self.assertEqual(o['shoes'], [o['shoe']])
        self.assertEqual(o['none'], 0)
        self.assertTrue(o['plainFirst'])
        self.assertEqual(o['twoColours'], [o['top'][2]], 'two colours of one piece: one tile, the newest favourite colour')

    def test_wearing_strip_hearts(self):
        o = self.o
        # 1.60.0 (wdxnext-160): the low Wearing strip has no buttons on its chips; the heart is in the selected piece's details
        drawn, heart = o['chipHeart']
        self.assertTrue(drawn, 'the piece is a chip in the Wearing strip')
        self.assertFalse(heart, 'no heart on a Wearing chip any more')
        self.assertTrue(o['detail'], "the heart in the selected piece's details, pressed")
        on, ev, off_drawn = o['afterPress']
        self.assertFalse(on)
        self.assertEqual((ev['on'], ev['who'], ev['from']), (False, 'lucia', 'builder'))
        self.assertTrue(off_drawn, 'the details draw it again, not pressed')
        on2, ev_on2, on_drawn = o['afterPress2']
        self.assertTrue(on2, 'pressed again: a favourite again')
        self.assertTrue(ev_on2)
        self.assertTrue(on_drawn, 'and drawn pressed')

    def test_rail_import(self):
        o = self.o
        self.assertEqual(o['imp'], {'ok': True, 'pieces': 1, 'looks': 0})
        self.assertEqual([(e['id'], e['from']) for e in o['impEv']], [('', 'looks')], 'Browse and the strip hear it')
        self.assertIn('abcdef01', o['afterImp'])
        self.assertEqual(o['badImp'], {'ok': False, 'code': 'fav_format'})


PICKER = r'''
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const cut = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); if (i < 0 || j < 0) throw new Error('not found: ' + a); return js.slice(i, j); };
const src = cut('  const favLocal = () =>', "  document.addEventListener('scroll'") + cut('  function w3ePicker(', '  // the whole editor\n');
const mem = new Map(), localStorage = {getItem: k => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v))};
const FP = require(process.argv[2]);
const mk = (id, model, name, top, sub) => ({id, model, name, en: name, tag: '', rgb: '#808080', top, sub, type: ''});
const LUCIA = [mk('a0000001', 'fT1', 'Tee', 'tops', 'tshirts'), mk('a0000002', 'fT1', 'Tee', 'tops', 'tshirts'), mk('a0000003', 'fT1', 'Tee', 'tops', 'tshirts'),
  mk('b0000001', 'fS1', 'Boots', 'shoes', 'boots'), mk('b0000002', 'fS1', 'Boots', 'shoes', 'boots'), mk('c0000001', 'mJ', 'Jeans', 'bottoms', 'jeans')];
const W3E = {cat: 'all', sub: 'all', q: '', limit: 36, sheet: false, adv: false, open: new Set(), order: null, top: null, typed: false, layer: null, code: '', fav: false, favBk: false, favText: ''};
const ctx = {
  window: {SGFavPieces: FP, SGSearch: null}, localStorage, W3E, S: {models3d: {manifest: {web3d: true}}, wd: {who: 'lucia'}}, GNL: {lang: 'en'},
  WDX: null, OE: {hist: {}}, w3eItems: who => (who === 'lucia' ? LUCIA : []), w3dWritable: () => true, w3eIn: (x, k) => x.top === k,
  w3eHay: x => [x.name], W3E_SUB_NAME: {tshirts: 'T-Shirts', boots: 'Boots', jeans: 'Jeans'}, w3eStatus: () => ({k: 'ok'}),
  gg3Of: () => null, gg3Name: (f, n) => n, gg3ColourLabel: id => 'Colour ' + id.slice(-1), w3eTag: () => '', gg3Rgb: () => '#808080', gg3Words: () => [],
  w3eThumb: () => '', w3ePic: () => '<img>', w3eKindName: () => 'Kind', tryOnOf: () => null, tryOnLine: () => '', w3eChip: () => '',
  W3E_TOP: [['tops', 'Tops', 'shirt'], ['bottoms', 'Bottoms', 'pants'], ['shoes', 'Shoes', 'shoe']], w3eTopName: k => k,
  whoName: w => w, FUR_RE: /fur/, NO_LUCIA_MASCOT: '', w3eLayerOn: () => false, wlHtml: () => '', slotOf: () => ({file: 'f'}),
  T: s => s, nf: new Intl.NumberFormat('en-US'), ic: n => `<i:${n}>`, esc: v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`),
  JSON, Object, Array, Number, String, Math, Set, Map, Promise, console, Intl,
};
vm.runInNewContext(src + '\nthis.api_ = {w3ePicker};', ctx);
const P = (kits = [], ro = false) => ctx.api_.w3ePicker('lucia', {}, kits, ro, false, ro ? 'current' : 'slot1');
const sum = h => ({tiles: [...h.matchAll(/data-key="([^"]+)"/g)].map(m => m[1]), hearts: [...h.matchAll(/data-act="w3e-fav" data-id="(\w+)" aria-pressed="(\w+)"/g)].map(m => [m[1], m[2] === 'true']),
  chip: (/data-act="w3e-favs" data-k="(\w+)" aria-pressed="(\w+)"[^>]*>.*?<span class="w3e-n" data-no-i18n>(\d+)</.exec(h) || []).slice(1), backup: h.includes('data-act="w3e-fav-import"'),
  empty: h.includes('No favourites here yet.'), disabledHeart: /data-act="w3e-fav"[^>]*disabled/.test(h)});
const out = {};
out.plain = sum(P());
FP.set(localStorage, 'a0000002', 'lucia', true, 1); FP.set(localStorage, 'b0000002', 'lucia', true, 2);
out.hearted = sum(P());
out.readOnly = sum(P([], true));
out.worn = sum(P([['a0000003', null]]));
W3E.fav = true;
out.fav = sum(P());
W3E.cat = 'tops'; out.favTops = sum(P());
W3E.cat = 'bottoms'; out.favBottoms = sum(P());
W3E.cat = 'all'; FP.set(localStorage, 'c0000001', 'jason', true, 3); out.notJason = sum(P());
console.log(JSON.stringify(out));
'''


@unittest.skipUnless(NODE, 'Node.js is not installed')
class ClassicPicker(unittest.TestCase):
    """The classic Outfit editor's picker (ui/app.js w3ePicker, the page's own code) with stand-ins for the rest."""

    @classmethod
    def setUpClass(cls):
        cls.o = run([PICKER, str(UI / 'app.js'), str(FP)])

    def test_hearts_on_tiles(self):
        o = self.o
        self.assertEqual(o['plain']['hearts'], [['b0000001', False], ['c0000001', False], ['a0000001', False]])
        self.assertEqual(o['plain']['chip'], ['on', 'false', '0'])
        self.assertEqual(dict(map(tuple, o['hearted']['hearts'])), {'b0000002': True, 'c0000001': False, 'a0000002': True},
                         'a tile shows its favourite colour, heart pressed')
        self.assertEqual(o['hearted']['chip'], ['on', 'false', '2'])
        self.assertEqual(len(o['readOnly']['hearts']), 3, 'What she has on: hearts too (they change nothing in the save)')
        self.assertFalse(o['readOnly']['disabledHeart'])
        self.assertIn(['a0000003', False], o['worn']['hearts'], 'a worn colour still shows first')

    def test_favourites_chip(self):
        o = self.o
        self.assertEqual(o['fav']['tiles'], ['fS1', 'fT1'], 'only the favourites, the newest first')
        self.assertEqual(o['fav']['chip'], ['off', 'true', '2'])
        self.assertTrue(o['fav']['backup'], 'Back up or move favourites under the list')
        self.assertFalse(o['plain']['backup'])
        self.assertEqual(o['favTops']['tiles'], ['fT1'], 'per category')
        self.assertEqual(o['favTops']['hearts'], [['a0000002', True]], 'in its favourite colour')
        self.assertEqual(o['favBottoms']['tiles'], [])
        self.assertTrue(o['favBottoms']['empty'])
        self.assertEqual(o['notJason']['tiles'], ['fS1', 'fT1'], "Jason's favourites aren't Lucia's")


class Files(unittest.TestCase):
    def test_page_loads_it_before_app(self):
        html = (UI / 'index.html').read_text('utf-8')
        self.assertIn('<script defer src="favpieces.js"></script>', html)
        self.assertLess(html.index('src="favpieces.js"'), html.index('src="app.js"'))

    def test_one_key_and_shape(self):
        src = FP.read_text('utf-8')
        looks = (WD / 'looks.js').read_text('utf-8')
        self.assertIn("KEY = 'sg-wdx-favs'", src)
        self.assertIn("favs: 'sg-wdx-favs'", looks)
        self.assertIn("{id, who: w, at: Date.now()}", looks)

    def test_accessible_controls(self):
        browse = (WD / 'browse.js').read_text('utf-8')
        builder = (WD / 'builder.js').read_text('utf-8')
        self.assertRegex(browse, r'<button type="button" class="wdx-br-chip wdx-br-favb" data-wdx-favonly aria-pressed="false"')
        self.assertIn("fv.setAttribute('aria-pressed', String(!!b.fav))", browse)
        self.assertRegex(builder, r'data-wdx-b="fav" data-wdx-id="\$\{id\}" aria-pressed="\$\{on\}"')
        self.assertRegex(APP, r'<button type="button" class="w3e-fav[^"]*" data-act="w3e-fav" data-id="\$\{x\.id\}" aria-pressed="\$\{fon\}" aria-label=')

    def test_no_em_dash(self):
        for f in (FP, WD / 'browse.js', WD / 'builder.js', WD / 'looks.js', WD / 'browse.css', WD / 'builder.css', WD / 'looks.css'):
            self.assertNotIn(EM, f.read_text('utf-8'), f.name)

    def test_words_in_every_language(self):
        srcs = APP + (WD / 'browse.js').read_text('utf-8') + (WD / 'looks.js').read_text('utf-8') + (WD / 'builder.js').read_text('utf-8')
        self.assertEqual(len(LANGS), 15)
        for w in WORDS + REUSED:
            self.assertIn(w, srcs, w)
            for code, d in LANGS.items():
                with self.subTest(code=code, w=w[:30]):
                    self.assertTrue(d.get(w), 'missing')
                    self.assertNotIn(EM, d[w])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', w)), sorted(re.findall(r'\{\d+\}', d[w])))
        keys = {c: set(d) for c, d in LANGS.items()}
        for w in WORDS:
            self.assertEqual({c for c in keys if w in keys[c]}, set(LANGS), w)


if __name__ == '__main__':
    unittest.main()
