# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's Browse panel (lane D, ui/wardrobe/browse.js, CONTRACT.md "browse.js"), in Node with no DOM:
the query over the catalogue (one tile per model, the colour facet per colour, facet counts with every other filter,
search through ui/garmentsearch.js in English and the page's language, sorts), the virtual layout (never more than
MAX_TILES tiles in the DOM at any size or scroll), the tile marks (worn, status, Experimental, no 3D, owned, new,
favourite), auto-framing (the viewer's AUTO_FRAME, back to where the camera was), the events it may emit, and its words
in all 14 languages. The fixture is every garment Lucia and Jason can browse from the live assets manifest and the
engine's catalogue (tests/fixtures/wardrobe3d_browse.json, tests/wardrobe3d_browse_fixture.mjs)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
SRC = (WD / 'browse.js').read_text('utf-8')
CSS = (WD / 'browse.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')

# every English text browse.js puts in the page (the page translates them as they appear)
WORDS = ['Everything', 'All', 'Colour', 'Where it comes from', 'Show only', 'Clear filters', 'Done', 'Filters',
         'Search every piece', 'Search the wardrobe', 'Clear the search', 'Categories', 'Kinds', 'Sort', 'Show as', 'Grid', 'List',
         'Pieces', 'Nothing matches. Try fewer words, another category or fewer filters.', 'Show everything',
         'Hover or hold a piece to preview it. A click, a tap or Enter puts it on or takes it off, F keeps it as a favourite, [ and ] change its colour.',
         'Loading the wardrobe…', '{0} piece', '{0} pieces', 'Colours', 'Favourite', 'Added to favourites.', 'Removed from favourites.',
         'Turn on Experimental options in the Wardrobe to try these on.',
         'Black', 'White', 'Grey', 'Red', 'Orange', 'Yellow', 'Green', 'Blue', 'Purple', 'Pink', 'Brown', 'Beige', 'Metallic', 'Patterned',
         'Wardrobe', 'Try-on kits', 'Worn by others', 'Story pieces', 'In this save', 'High detail', 'New',
         'Best match', 'Name', 'Newest', 'Wearing', 'Will be added', 'Experimental', 'Can’t be written', 'No 3D model', 'No 3D']


def node(body):
    pre = '''
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const require = createRequire(%s);
globalThis.SGSearch = require(%s);
const B = await import(%s);
const V = await import(%s);
const F = await import(%s);
const doc = JSON.parse(readFileSync(%s, 'utf8'));
''' % tuple(json.dumps(x) for x in (str(ROOT / 'tests') + '/', str(ROOT / 'ui' / 'garmentsearch.js'), (WD / 'browse.js').as_uri(),
                                    (WD / 'viewer.js').as_uri(), (ROOT / 'tests' / 'wardrobe3d_browse_fixture.mjs').as_uri(),
                                    str(ROOT / 'tests' / 'fixtures' / 'wardrobe3d_browse.json')))
    r = nodescript.run([NODE, '--input-type=module', '-e', pre + body], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class Files(unittest.TestCase):
    def test_words_in_every_language(self):
        for w in WORDS:
            if not w.startswith('{0}'):
                self.assertIn(w, SRC, f'browse.js no longer says {w!r}: drop it from WORDS')
            for code, d in LANGS.items():
                with self.subTest(code=code, w=w):
                    self.assertIn(w, d)
                    self.assertNotIn('—', d[w])
                    self.assertEqual('{0}' in w, '{0}' in d[w])

    def test_css_rules(self):
        self.assertNotIn('—', CSS)
        self.assertNotIn('—', SRC)
        body = re.sub(r'/\*.*?\*/', '', CSS, flags=re.S)
        # logical properties only (Arabic mirrors by itself); 'left'/'right' only inside gradient directions
        self.assertNotRegex(body, r'(?<![-\w])(margin|padding|border)-(left|right)\b')
        self.assertNotRegex(body, r'(?<![-\w])(left|right)\s*:')
        self.assertNotRegex(body, r'text-align:\s*(left|right)')
        for sel in re.findall(r'(?m)^([^@{}\s/][^{}]*)\{', body):
            for part in sel.split(','):
                part = part.strip()
                if not part or part.startswith(('from', 'to', '0%', '60%')):
                    continue
                self.assertRegex(part, r'^(\[dir="rtl"\] )?\.wdx\b', part)
        for cls in re.findall(r'\.(wdx-[a-z0-9-]+)', body):
            self.assertTrue(cls.startswith('wdx-'), cls)

    def test_no_data_act_and_no_page_handlers(self):
        self.assertNotIn('data-act', SRC)
        for attr in re.findall(r'\b(data-[a-z-]+)=', SRC):
            self.assertTrue(attr.startswith('data-wdx-') or attr == 'data-no-i18n', attr)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Query(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = node('''
const items = F.fromFixture(doc);
const data = F.createData(items, {localQuery: B.localQuery, search: () => globalThis.SGSearch, subs: doc.subs, families: B.FAMILIES,
  T: s => ({'Shoes': 'Schuhe', 'Black': 'Schwarz'}[s] || s)});
await data.load('lucia'); await data.load('jason');
const q = p => data.query({who: 'lucia', cat: 'all', sub: 'all', q: '', facets: {}, sort: 'relevance', offset: 0, limit: Infinity, ...p});
const all = q({}), lucia = [...items.lucia.values()], models = new Set(lucia.map(i => i.model));
const sumCat = Object.values(all.counts.cat).reduce((a, b) => a + b, 0);
const shoes = q({cat: 'shoes'});
const black = q({facets: {colour: ['black']}});
const blackShoes = q({cat: 'shoes', facets: {colour: ['black']}});
const kits = q({facets: {fits: ['kit']}}), noKits = q({facets: {fits: ['own', 'npc', 'story']}});
const hd = q({facets: {hd: true}}), owned = q({facets: {owned: true}}), fresh = q({facets: {isNew: true}});
const sneakers = q({q: 'sneakers'}), schuhe = q({q: 'schuhe'}), schwarz = q({q: 'schwarz', cat: 'shoes'}), typo = q({q: 'snaekers'});
const byName = q({sort: 'name'}).ids.slice(0, 40).map(id => items.lucia.get(id).name);
const recent = q({sort: 'recent'}).ids.slice(0, 5).map(id => items.lucia.get(id).isNew);
const page = q({offset: 10, limit: 5});
const t0 = performance.now(); for (let i = 0; i < 5; i++) q({q: 'black jacket', facets: {hd: true}}); const ms = (performance.now() - t0) / 5;
const big = F.fromFixture(doc, {multiply: 2});
const all2 = B.localQuery([...big.lucia.values(), ...big.jason.values()], {cat: 'all', sub: 'all', q: '', facets: {}}, {search: globalThis.SGSearch});
const tileIs = id => items.lucia.get(id);
console.log(JSON.stringify({
  total: all.total, models: models.size, sumCat, ids: all.ids.length, unique: new Set(all.ids.map(id => tileIs(id).model)).size,
  shoes: [shoes.total, all.counts.cat.shoes, shoes.ids.every(id => tileIs(id).cat === 'shoes')],
  subSum: Object.values(shoes.counts.sub).reduce((a, b) => a + b, 0),
  black: [black.total, black.ids.every(id => tileIs(id).colour.family === 'black'), all.counts.colour.black, new Set(black.ids).size],
  blackShoes: [blackShoes.total, shoes.counts.colour.black, black.counts.cat.shoes],
  kits: [kits.total, all.counts.fits.kit, kits.ids.every(id => tileIs(id).fits === 'kit'), noKits.total + kits.total === all.total],
  hd: [hd.total, all.counts.hd.true, hd.ids.every(id => tileIs(id).m3d?.hd)],
  owned: [owned.total, all.counts.owned.true], isNew: [fresh.total, all.counts.isNew.true],
  sneakers: [sneakers.total, sneakers.ids.slice(0, 5).map(id => tileIs(id).name)], schuhe: [schuhe.total, shoes.total], schwarz: schwarz.total, typo: typo.total,
  byName, recent, page: [page.ids.length, page.total, page.ids[0] === all.ids[10]], ms, bigTotal: all2.total,
  bigVariants: big.lucia.size + big.jason.size}));''')

    def test_one_tile_per_model(self):
        o = self.out
        self.assertEqual(o['total'], o['models'])
        self.assertEqual(o['ids'], o['total'])
        self.assertEqual(o['unique'], o['total'])
        self.assertEqual(o['sumCat'], o['total'], 'the category counts add up to Everything')
        self.assertGreater(o['total'], 600)

    def test_category_and_kinds(self):
        total, count, only = self.out['shoes']
        self.assertEqual(total, count)
        self.assertTrue(only)
        self.assertEqual(self.out['subSum'], total)

    def test_colour_facet_is_per_colour(self):
        total, only, count, unique = self.out['black']
        self.assertTrue(only)
        self.assertEqual(total, count, 'the colour count says how many tiles picking it shows')
        self.assertEqual(unique, total)
        bs, shoes_black, black_shoes = self.out['blackShoes']
        self.assertEqual(bs, shoes_black)
        self.assertEqual(bs, black_shoes, 'each facet counts with every other filter applied')

    def test_fits_and_flags(self):
        o = self.out
        self.assertEqual(o['kits'][0], o['kits'][1])
        self.assertTrue(o['kits'][2])
        self.assertTrue(o['kits'][3])
        self.assertGreater(o['kits'][0], 0)
        self.assertEqual(o['hd'][0], o['hd'][1])
        self.assertTrue(o['hd'][2])
        self.assertEqual(o['owned'][0], o['owned'][1])
        self.assertEqual(o['isNew'][0], o['isNew'][1])
        self.assertGreater(o['isNew'][0], 0, 'the new pieces of this asset version are marked')

    def test_search(self):
        o = self.out
        self.assertGreater(o['sneakers'][0], 5)
        self.assertTrue(all('sneaker' in n.lower() or 'shoe' in n.lower() or n for n in o['sneakers'][1]))
        self.assertEqual(o['schuhe'][0], o['schuhe'][1], 'the category in the page language finds its pieces')
        self.assertGreater(o['schwarz'], 0, 'a colour family in the page language')
        self.assertGreater(o['typo'], 0, 'a small typo still matches')

    def test_sorts_and_pages(self):
        o = self.out
        self.assertEqual(o['byName'], sorted(o['byName']))
        self.assertTrue(all(o['recent']), 'Newest puts the new pieces first')
        self.assertEqual(o['page'], [5, o['total'], True])
        self.assertLess(o['ms'], 400, 'a search with a facet over a character stays quick')
        self.assertGreater(o['bigVariants'], 6000)
        self.assertGreater(o['bigTotal'], 2500)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Layout(unittest.TestCase):
    def test_never_more_than_max_tiles(self):
        out = node('''
const bad = [], seen = new Set();
for (const view of ['grid', 'list']) for (const width of [160, 300, 326, 360, 414, 480, 900, 1600, 3000]) for (const height of [100, 380, 630, 1200, 2400, 4000])
  for (const scrollTop of [0, 50, 999, 25000]) {
    const L = B.layout({width, height, scrollTop, count: 6632, view});
    const tiles = (L.last - L.first + 1) * L.cols;
    seen.add(L.cols);
    if (tiles > B.MAX_TILES) bad.push({view, width, height, scrollTop, tiles});
    const firstTop = L.first * L.rowH, lastBottom = (L.last + 1) * L.rowH;
    if (height < 1000 && (firstTop > scrollTop || lastBottom < Math.min(scrollTop + height, L.height))) bad.push({gap: true, view, width, height, scrollTop});
  }
const phone = B.layout({width: 326, height: 400, count: 829}), desk = B.layout({width: 414, height: 520, count: 829});
const empty = B.layout({count: 0});
console.log(JSON.stringify({bad, phone: phone.cols, desk: desk.cols, list: B.layout({view: 'list', count: 5}).cols, empty: [empty.first, empty.last, empty.height],
  consts: [B.PREVIEW_DELAY, B.MAX_TILES, B.NAME, B.LANE], frame: [B.CAMERA_FOR, V.AUTO_FRAME]}));''')
        self.assertEqual(out['bad'], [])
        self.assertEqual(out['phone'], 3, 'three columns on a phone')
        self.assertEqual(out['desk'], 3)
        self.assertEqual(out['list'], 1)
        self.assertEqual(out['empty'], [0, -1, 0])
        self.assertEqual(out['consts'], [350, 60, 'browse', 'D'])   # 1.60.0: a pointer passing over tiles no longer previews them
        self.assertEqual(out['frame'][0], out['frame'][1], 'auto-framing uses the viewer’s presets')


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Instance(unittest.TestCase):
    def test_marks(self):
        out = node('''
const it = {id: '0000000a', fits: 'kit', m3d: null, owned: true, isNew: true};
const k = (x, o) => B.marks(x, o).map(m => m.key);
console.log(JSON.stringify({
  all: k(it, {worn: true, status: 'refused', fav: true}),
  plain: k({fits: 'own', m3d: {}}, {}),
  added: k({fits: 'own', m3d: {}}, {worn: true, status: 'added'}),
  exp: k({fits: 'own', m3d: {}}, {worn: true, status: 'experimental'}),
  notWorn: k({fits: 'own', m3d: {}}, {worn: false, status: 'refused'}),
  words: B.marks(it, {worn: true, status: 'refused', fav: true}).map(m => m.words)}));''')
        self.assertEqual(out['all'], ['worn', 'refused', 'experimental', 'no3d', 'owned', 'new', 'fav'])
        self.assertEqual(out['plain'], [])
        self.assertEqual(out['added'], ['worn', 'added'])
        self.assertEqual(out['exp'], ['worn', 'experimental'])
        self.assertEqual(out['notWorn'], [], 'a status is shown only on what is worn')
        self.assertEqual(out['words'][0], 'Wearing')

    def test_no_dom_and_camera(self):
        """create() and every method run in Node with no DOM; setCategory keeps the choice in the store and eases the
        camera to the category's preset, then back to where it was; reveal() widens the choices to find a piece"""
        out = node('''
const Bus = await import(%s), Store = await import(%s);
const bus = Bus.create(), store = Store.create({bus, session: null, initial: {who: 'lucia'}});
const items = F.fromFixture(doc);
const data = F.createData(items, {localQuery: B.localQuery, search: () => globalThis.SGSearch, subs: doc.subs});
await data.load('lucia');
const cams = [], events = [];
const viewer = {camera(p) { cams.push(p); store.set({camera: {...store.get().camera, preset: p}}); bus.emit('camera:change', {preset: p}); }};
bus.on('*', (n, d) => events.push(n));
const ctx = {bus, store, data, viewer, host: {}, t: s => s, esc: s => s, css() {}, region() { return null; }, prefs: {get: (k, d) => d, set() {}}};
const br = B.create(ctx);
br.mount(null);
br.setCategory('shoes');
const a = store.get().browse.cat;
br.setCategory('hats');
br.setCategory('all');
const back = store.get().camera.preset;
store.set({camera: {...store.get().camera, auto: false}});
br.setCategory('shoes');
const shoe = [...items.lucia.values()].find(i => i.cat === 'shoes');
br.setCategory('tops');
br.reveal(shoe.id);
const after = store.get().browse.cat;
br.refresh(); br.focusSearch(); br.dispose();
console.log(JSON.stringify({a, cams, back, after, events: [...new Set(events)]}));''' % tuple(json.dumps((WD / f).as_uri()) for f in ('bus.js', 'store.js')))
        self.assertEqual(out['a'], 'shoes')
        self.assertEqual(out['cams'], ['feet', 'face', 'three-quarter'])
        self.assertEqual(out['back'], 'three-quarter', 'leaving a framed category goes back to the camera before it')
        self.assertEqual(out['after'], 'shoes', 'reveal widens the choices to the piece’s category')
        allowed = {'store:change', 'camera:change', 'item:try', 'item:preview', 'item:preview-end', 'item:fav', 'announce', 'error'}
        self.assertTrue(set(out['events']) <= allowed, out['events'])

    def test_emits_only_contract_events(self):
        emitted = set(re.findall(r"emit\('([a-z:-]+)'", SRC))
        self.assertEqual(emitted, {'item:try', 'item:preview', 'item:preview-end', 'item:fav', 'announce', 'error'})
        self.assertIn("emit('item:try', {id, who: who()})", SRC)
        self.assertIn("emit('item:preview', {id, who: who()})", SRC)
        self.assertIn("emit('item:preview-end', {id})", SRC)
        self.assertIn("emit('item:fav', {id, on, who: who(), from: NAME})", SRC)


if __name__ == '__main__':
    unittest.main()
