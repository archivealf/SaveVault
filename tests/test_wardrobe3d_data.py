# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's catalogue (lane C, ui/wardrobe/CONTRACT.md): tools/split_wardrobe_manifest.py makes a small
wardrobe manifest per character (format save-garage-wardrobe/1) from the assets' manifest.json, with the models'
colourways, colour families, facets, HD flags, thumbnail sprite sheets and the story looks; ui/wardrobe/data.js reads
it, else the full manifest the page read, and answers the contract's data API.

Checked here on a small manifest made of real catalogue garments (run in Node, no DOM):
- the tool and data.js share one subcategory table and one colour-family rule;
- the split: one model per garment family with its colours in the game's order, the try-on kit, hair, a stand-in alone,
  body parts left out, HD flags, a sprite cell per picture, the story looks with their whole HD look;
- data.js reads the split ('split'), else the page's manifest ('manifest', through host.loadModels3d when it isn't
  read yet), else nothing ('none'), and every garment's 3D files are the same either way (the page's reader, app.js
  m3dManifest, cut out of the page);
- query: one id per model (the colour that fits best), each picked colour with the colour facet, counts per facet
  with the other filters on, search with ui/garmentsearch.js, sorts, paging; categories, group, thumb, names in the
  page's language, the save's outfits and the Owned facet;
- GET /api/models3d names each character's wardrobe manifest under the assets address (a hint; none when 3D is off)."""
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
NODE = shutil.which('node')
DATA = (ROOT / 'ui' / 'wardrobe' / 'data.js').as_uri()
SEARCH = str(ROOT / 'ui' / 'garmentsearch.js')
APP = ROOT / 'ui' / 'app.js'

import split_wardrobe_manifest as SPLIT  # noqa: E402

try:
    from PIL import Image
except ImportError:                                    # pragma: no cover
    Image = None

# real catalogue garments: Lucia's Eris Basics Shorts in three colours (one model), an Adorn Tied Headscarf in two,
# a hair kit, her body (left out), a stand-in; Jason's bondage suit (a try-on kit)
SHORTS = ['64943848', '733d559a', '38f46105']
SCARF = ['5f5ca9d3', '3aea60f3']
HAIR, BODY, STANDIN, KIT = '090ccd62', '07d27af3', 'e11c031b', 'c98f25b5'


def garment(who, iid, file, slot, kind='clothing', rgb=(10, 10, 10), baked=True, **x):
    g = {'item_id': iid, 'character': who, 'drawable_guid': 'ab' * 8, 'drawable_hash': iid, 'kind': kind, 'slot': slot,
         'strand_hair': False, 'layer': '15793985', 'hides': [['b4d9d470', '00ff']], 'file': file, 'bytes': 1000,
         'hd': {'file': 'hd/' + file, 'bytes': 5000}, 'preset_rgb': list(rgb), 'colours_baked': baked, 'outfits': []}
    g.update(x)
    return g


def manifest():
    G = []
    for i, h in enumerate(SHORTS):                     # one shared model, tinted per colour
        G.append(garment('lucia', h, 'wardrobe/lucia/m/shorts.glb', 'bottom', rgb=(20 + i * 80, 30, 40), baked=False, origin='garm', drawable_hash='5a0e75a0'))
    for h in SCARF:
        G.append(garment('lucia', h, f'wardrobe/lucia/m/scarf_{h}.glb', 'hat', origin='gaps154'))
    G.append(garment('lucia', HAIR, 'wardrobe/lucia/hair/090ccd62_x.glb', 'hair', kind='hair', strand_hair=True, bytes=300))
    G.append(garment('lucia', HAIR, 'wardrobe/lucia/hair/090ccd62_y.glb', 'hair', kind='hair', strand_hair=True, bytes=900))
    G.append(garment('lucia', BODY, 'characters/lucia/body.glb', 'body lower', kind='body'))
    G.append(garment('lucia', STANDIN, 'wardrobe/lucia/m/standin.glb', 'bottom', stand_in=True, origin='tryon157'))
    G.append(garment('jason', KIT, 'wardrobe/jason/m/suit.glb', 'full', origin='tryon157', try_on=True))
    by = {}
    for i, g in enumerate(G):
        by.setdefault(f"{g['character']}:{g['item_id']}", []).append(i)
    base = {'file': 'characters/lucia/base.glb', 'bytes': 600000, 'mesh_layers': {'5e93d79dd2eb4a62': 'b4d9d470'}, 'body_shape': '63c708e9'}
    return {'format': 'save-garage-web3d/1', 'generated': '2026-12-10T00:00:00Z', 'garments': G, 'garments_by_item': by,
            'characters': {'lucia': {'model': 'player_story000_00', 'base': base, 'hair': {'file': 'characters/lucia/base_hair.glb', 'bytes': 1}},
                           'jason': {'model': 'player_story001_00', 'base': {**base, 'file': 'characters/jason/base.glb'}}},
            'looks': {'lucia': [{'index': 0, 'outfit_id': '2320ea24', 'items': SHORTS[:1], 'hd': {'file': 'hd/looks/lucia/0.glb', 'bytes': 99,
                                 'hair': {'file': 'hd/looks/lucia/0_hair.glb', 'bytes': 9}}},
                                {'index': 1, 'outfit_id': 'abcdef12', 'items': [SHORTS[1], BODY, HAIR], 'hd': {'file': 'hd/looks/lucia/1.glb', 'bytes': 77}}],
                      'jason': []},
            'vehicles': {'0badcafe': {'file': 'garage/car.glb', 'bytes': 1}},
            'backdrops': {'wardrobe': {'file': 'backdrops/wardrobe.glb', 'bytes': 5}}}


def node(script, timeout=120):
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class Shared(unittest.TestCase):
    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_one_table_and_one_colour_rule(self):
        cols = ['#000000', '#ffffff', '#808080', '#c01010', '#ff8000', '#e8d020', '#208030', '#2040c0', '#7030a0', '#f0a0c0',
                '#6b4226', '#d8c8a8', '#b0b0b0', '#1b1b1b', '#53563c', '#7e9497', '#ff00ff', '#00ffff', '#402010', '#f5f5dc']
        out = node('const D = await import(%s); console.log(JSON.stringify({subs: D.SUBS, fam: %s.map(D.rgbFamily), sub: %s.map(t => D.subOf(t))}));'
                   % (json.dumps(DATA), json.dumps(cols), json.dumps(['tshirtcrewneck', 'shirtdress', 'shirtcasual', 'bootscombat', 'hatfedora', 'nothing'])))
        self.assertEqual(out['subs'], [[c, k, lab, list(p)] for c, k, lab, p in SPLIT.SUBS])
        self.assertEqual(out['fam'], [SPLIT.rgb_family(c) for c in cols])
        self.assertEqual(out['sub'], [list(SPLIT.sub_of(t)) if SPLIT.sub_of(t) else None for t in ['tshirtcrewneck', 'shirtdress', 'shirtcasual', 'bootscombat', 'hatfedora', 'nothing']])
        self.assertEqual(SPLIT.sub_of('shirtdress'), ('full', 'dress'))
        self.assertEqual(SPLIT.CATS, tuple(c for c, _ in (node('const D = await import(%s); console.log(JSON.stringify(D.CATEGORIES));' % json.dumps(DATA)))))

    def test_colour_families(self):
        self.assertEqual(SPLIT.families_of('Black & Aquamarine', 'black', '#1b1b1b', 'bottoms'), ('black', ['black', 'blue', 'multi']))
        self.assertEqual(SPLIT.families_of('Navy Paisley', 'navy', '#15253e', 'hats'), ('blue', ['blue', 'multi']))
        self.assertEqual(SPLIT.families_of('Gold', 'gold', '#c0a040', 'jewellery'), ('metal', ['metal']))
        self.assertEqual(SPLIT.families_of('Gold', 'gold', '#c0a040', 'tops'), ('yellow', ['yellow']))
        self.assertEqual(SPLIT.families_of(None, 'khaki', None, 'bottoms'), ('beige', ['beige']))
        self.assertEqual(SPLIT.families_of(None, None, '#2040c0', 'tops'), ('blue', ['blue']))
        self.assertEqual(SPLIT.families_of(None, None, None, 'tops'), (None, []))


@unittest.skipUnless(NODE and Image, 'Node.js or Pillow is missing')
class SplitAndData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='wdx-c-'))
        cls.assets = cls.tmp / 'assets'
        (cls.assets / 'thumbs').mkdir(parents=True)
        M = manifest()
        (cls.assets / 'manifest.json').write_text(json.dumps(M))
        # pictures: every garment but the scarf's second colour; the hair kit's on its head
        for who, h in [('lucia', x) for x in SHORTS + SCARF[:1] + [STANDIN]] + [('jason', KIT)]:
            p = cls.assets / 'thumbs' / who / f'{h}.webp'
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.new('RGBA', (256, 256), (200, 10, 10, 255)).save(p, 'WEBP')
        p = cls.assets / 'thumbs' / 'hair' / 'lucia' / f'{HAIR}.webp'
        p.parent.mkdir(parents=True)
        Image.new('RGBA', (256, 256), (0, 0, 200, 255)).save(p, 'WEBP')
        (cls.assets / 'thumbs' / 'manifest.json').write_text(json.dumps({'format': 'save-garage-thumbs/1', 'size': 256,
                                                                         'items': {'lucia': SHORTS + SCARF[:1] + [STANDIN], 'jason': [KIT]}}))
        (cls.assets / 'thumbs' / 'hair' / 'manifest.json').write_text(json.dumps({'format': 'save-garage-hair-thumbs/1', 'size': 256, 'items': {'lucia': [HAIR]}}))
        r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'split_wardrobe_manifest.py'), str(cls.assets / 'manifest.json'),
                            str(cls.assets), '--thumbs', str(cls.assets / 'thumbs'), '--stamp', '2026-12-10T01:02:03Z'],
                           capture_output=True, text=True, timeout=600)
        if r.returncode:
            raise AssertionError(r.stderr[-3000:])
        cls.summary = json.loads(r.stdout)
        cls.docs = {w: json.loads((cls.assets / 'wardrobe' / f'{w}.json').read_text()) for w in ('lucia', 'jason')}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_split_file(self):
        L, J = self.docs['lucia'], self.docs['jason']
        self.assertEqual((L['format'], L['who'], L['generated'], L['source']['manifest']), (SPLIT.FORMAT, 'lucia', '2026-12-10T01:02:03Z', '2026-12-10T00:00:00Z'))
        self.assertEqual(set(L['items']), set(SHORTS + SCARF + [HAIR, STANDIN]), 'the body is no garment')
        self.assertEqual(set(J['items']), {KIT})
        groups = {k: ids for k, ids in L['models']}
        shorts = next(ids for ids in groups.values() if SHORTS[0] in ids)
        self.assertEqual(shorts, SHORTS, 'one model, its colours in the game order')
        self.assertIn([STANDIN], groups.values(), 'a stand-in is its own model')
        it = L['items'][SHORTS[0]]
        self.assertEqual((it['n'], it['c'], it['s'], it['p'], it['fit'], it['f']), ('Eris Basics Shorts', 'bottoms', 'leggings', 'bottom', 'own', 'black'))
        self.assertEqual(it['fs'], ['black', 'blue', 'multi'])
        self.assertEqual(it['w'], ['wardrobe/lucia/m/shorts.glb', 1000])
        self.assertEqual(it['h'], 5000, 'the hd file is hd/ + the web one, so only its size')
        self.assertEqual(it['tint'], '#141e28')
        self.assertEqual(L['hides'][it['hi']], [['b4d9d470', '00ff']])
        self.assertEqual(L['items'][HAIR]['w'], ['wardrobe/lucia/hair/090ccd62_y.glb', 900], 'the biggest of a hair kit, as the page')
        self.assertEqual((L['items'][HAIR]['c'], L['items'][HAIR]['hair']), ('hair', 1))
        self.assertEqual((L['items'][STANDIN]['sim'], L['items'][STANDIN]['new'], L['items'][STANDIN]['r']), (1, 1, 157))
        self.assertNotIn('new', it)
        k = J['items'][KIT]
        self.assertEqual((k['fit'], k['c'], k['new']), ('kit', 'full', 1))
        self.assertIn('bondage', k['k'])
        # pictures: a sprite cell each, models' first colours first; the scarf's second colour has none
        self.assertTrue(all(isinstance(L['items'][h].get('t'), list) for h in SHORTS + [SCARF[0], HAIR, STANDIN]))
        self.assertNotIn('t', L['items'][SCARF[1]])
        for s in L['sheets']:
            self.assertRegex(s['file'], r'^thumbs/sheets/lucia/[a-z]+-\d\d\.[0-9a-f]{12}\.webp$')
            with Image.open(self.assets / s['file']) as im:
                self.assertEqual(im.size, (s['w'], s['h']))
        sheet = L['sheets'][L['items'][HAIR]['t'][0]]
        self.assertIn('/hair-', sheet['file'])
        with Image.open(self.assets / sheet['file']) as im:
            x, y = L['items'][HAIR]['t'][1:]
            self.assertEqual(im.convert('RGBA').getpixel((x + 80, y + 80))[:3][2] > 150, True, "the hairstyle's own picture")
        self.assertEqual(L['cats'][CATS_INDEX['bottoms']], ['bottoms', 2])
        self.assertEqual(self.summary['sizes']['lucia']['gzip'] < 400 * 1024, True)
        # the story looks: the game's named look with its whole HD look, and the export's unnamed one without body or hair
        looks = {x['id']: x for x in L['looks']}
        named = next(x for x in L['looks'] if x['outfit'] == '2320ea24')
        self.assertEqual(named['name'], 'Prologue 01')
        self.assertEqual(named['hd'], ['hd/looks/lucia/0.glb', 99, 'hd/looks/lucia/0_hair.glb', 9])
        self.assertEqual(looks['look-abcdef12']['kits'], [[SHORTS[1], '44e21c90']])
        self.assertEqual(L['character']['base']['file'], 'characters/lucia/base.glb')
        self.assertNotIn('vehicles', L)

    def run_data(self, body, split=True, manifest_loaded=False, extra=''):
        """data.js in Node: fetch reads the temporary assets folder (404 for the split when split is False); host.models3d
        is the page's state, its manifest read with the page's own reader (app.js m3dManifest)."""
        app = APP.read_text('utf-8')
        start = app.index('  async function m3dManifest(base) {')
        fn = app[start:app.index('\n  }\n', start) + 4]
        consts = '\n'.join(next(l for l in app.splitlines() if l.startswith(f'  const {n} = ')).strip() for n in ('M3D_FILE', 'M3D_HEX'))
        return node('''
import {readFileSync, existsSync} from 'node:fs';
import {createRequire} from 'node:module';
globalThis.SGSearch = createRequire(import.meta.url)(%(search)s);
const ROOT = %(root)s, BASE = 'https://assets.test/a3d/', SPLIT = %(split)s;
const fetched = [];
globalThis.fetch = async (url, o) => {
  fetched.push([url.replace(BASE, ''), o?.cache, o?.credentials]);
  const p = ROOT + '/' + url.replace(BASE, '');
  if (!url.startsWith(BASE) || !existsSync(p) || (!SPLIT && p.includes('/wardrobe/'))) return {ok: false, status: 404};
  return {ok: true, status: 200, json: async () => JSON.parse(readFileSync(p, 'utf8'))};
};
const m3dErr = (kind, x) => Object.assign(new Error(kind), {kind, ...x});
const m3dFetchJson = async url => { const r = await fetch(url); if (!r.ok) throw m3dErr('http'); return r.json(); };
const g3dModule = async () => ({readGarage: () => ({}), readCargo: () => ({})}), gn3Module = g3dModule, gaCarpics = () => null;
let G3D_MOD_SYNC = null, GN3_SYNC = null;
%(consts)s
const m3dManifest = (() => { %(fn)s; return m3dManifest; })();
const page = {assets: {base: BASE}, manifest: %(loaded)s ? await m3dManifest(BASE) : null};
let loads = 0;
const mem = {lang: 'en'}, apiCalls = [];
const outfitEditor = {characters: [{key: 'lucia', owned: [%(own)s], shown: {%(own)s: ['9ed83011']},
  current: {slot: '9d26590d', kits: [{id: %(own)s, state: '44e21c90'}]},
  slots: [{slot: '563e915a', label: '00000000', labelName: null, flag: 0, kits: [], empty: true},
          {slot: '6d89bedc', label: '97628e9f', labelName: 'Coming Home', flag: 3, kits: [{id: %(own)s, state: '9ed83011'}]}]}]};
const host = {
  models3d: () => page, file: () => 'SAVE1', lang: () => mem.lang, demo: false, T: s => (mem.lang === 'de' ? ({Bottoms: 'Hosen und Röcke', Leggings: 'Leggings', Black: 'Schwarz'}[s] || s) : s),
  loadModels3d: async () => { loads++; page.manifest = await m3dManifest(BASE); },
  outfitEditor: async () => outfitEditor,
  api: async p => { apiCalls.push(p); if (p.startsWith('/api/garment-names')) return {lang: 'de', names: {%(shorts0)s: 'Eris Basics Kurzhose'}}; throw new Error('no'); }};
const D = await import(%(data)s);
const errors = [];
const data = D.create({host, bus: {on: () => () => {}, emit: (n, d) => errors.push([n, d.code])}});
const out = {};
%(body)s
out.fetched = fetched; out.loads = loads; out.errors = errors; out.apiCalls = apiCalls;
console.log(JSON.stringify(out));''' % {'search': json.dumps(SEARCH), 'root': json.dumps(str(self.assets)), 'split': 'true' if split else 'false',
                                       'consts': consts, 'fn': fn, 'loaded': 'true' if manifest_loaded else 'false', 'data': json.dumps(DATA),
                                       'own': json.dumps(SHORTS[1]), 'shorts0': json.dumps(SHORTS[0]), 'body': body + extra})

    def test_reads_the_split(self):
        out = self.run_data('''
out.load = await data.load('lucia'); out.ready = data.ready('lucia');
out.all = data.query({who: 'lucia'});
out.bottoms = data.query({who: 'lucia', cat: 'bottoms'});
out.bottomsAll = data.query({who: 'lucia', cat: 'bottoms', sub: 'all'}).ids;
out.leggings = data.query({who: 'lucia', cat: 'bottoms', sub: 'leggings'}).ids;
out.blue = data.query({who: 'lucia', facets: {colour: ['blue']}});
out.multi = data.query({who: 'lucia', cat: 'bottoms', facets: {colour: 'multi'}});
out.owned = data.query({who: 'lucia', facets: {owned: true}});
out.isNew = data.query({who: 'lucia', facets: {isNew: true}});
out.kit = data.query({who: 'lucia', facets: {fits: ['kit']}});
out.search = data.query({who: 'lucia', q: 'eris shorts'});
out.searchColour = data.query({who: 'lucia', q: 'fuchsia shorts'});
out.page = data.query({who: 'lucia', offset: 1, limit: 2});
out.byName = data.query({who: 'lucia', sort: 'name'}).ids;
out.recent = data.query({who: 'lucia', sort: 'recent'}).ids;
out.item = data.item(%(s0)s, 'lucia'); out.other = data.item(%(s1)s, 'lucia');
out.hair = data.item(%(hair)s, 'lucia'); out.none = data.item('ffffffff', 'lucia');
out.group = data.group(%(s2)s, 'lucia');
out.thumb = data.thumb(%(s0)s, 'lucia'); out.noThumb = data.thumb(%(sc1)s, 'lucia');
out.cats = data.categories('lucia');
out.story = await data.storyLooks('lucia');
out.save = await data.saveOutfits('lucia');
out.info = data.info('lucia');
mem.lang = 'de'; out.names = await data.names([%(s0)s, %(s1)s, 'nothex'], 'lucia');
out.searchDe = data.query({who: 'lucia', q: 'kurzhose'}).ids;
out.jason = await data.load('jason'); out.kitJ = data.query({who: 'jason', facets: {fits: ['kit']}}).ids;
''' % {'s0': json.dumps(SHORTS[0]), 's1': json.dumps(SHORTS[1]), 's2': json.dumps(SHORTS[2]), 'hair': json.dumps(HAIR), 'sc1': json.dumps(SCARF[1])})
        self.assertEqual(out['load'], {'who': 'lucia', 'count': 7, 'source': 'split'})
        self.assertTrue(out['ready'])
        self.assertEqual(out['loads'], 0, 'the split alone: the full manifest is not loaded for it')
        self.assertEqual(out['fetched'][0], ['wardrobe/lucia.json', 'no-cache', 'omit'])
        self.assertEqual(out['all']['total'], 4, 'one tile per model: shorts, scarf, hair, stand-in')
        self.assertEqual(out['all']['counts']['cat'], {'bottoms': 2, 'hats': 1, 'hair': 1})
        self.assertEqual(out['bottoms']['ids'], [SHORTS[0], STANDIN])
        self.assertEqual(out['bottoms']['counts']['sub'], {'leggings': 1, 'misc': 1})
        self.assertEqual(out['bottomsAll'], out['bottoms']['ids'], "sub 'all' is every subcategory")
        self.assertEqual(out['leggings'], [SHORTS[0]])
        self.assertEqual(out['bottoms']['counts']['cat']['hats'], 1, 'the category count ignores the category picked')
        self.assertIn(SHORTS[2], out['blue']['ids'], 'a picked colour lists each matching colourway')
        self.assertEqual(out['multi']['ids'], SHORTS, 'every colourway in the picked family')
        self.assertEqual(out['owned']['ids'], [SHORTS[1]], "the save's own colour stands for the model")
        self.assertEqual(out['owned']['counts']['owned'], {'true': 1, 'false': 4})
        self.assertEqual(out['isNew']['ids'], [STANDIN])
        self.assertEqual(out['kit']['total'], 0)
        self.assertEqual(out['search']['ids'], [SHORTS[0]])
        self.assertEqual(out['searchColour']['ids'], [SHORTS[1]], "the colour searched for stands for the model")
        self.assertEqual((out['page']['total'], len(out['page']['ids'])), (4, 2))
        self.assertEqual(out['page']['ids'], out['all']['ids'][1:3])
        self.assertEqual(set(out['byName']), set(out['all']['ids']))
        self.assertEqual(out['recent'][0], STANDIN)
        it = out['item']
        self.assertEqual({k: it[k] for k in ('id', 'who', 'name', 'cat', 'sub', 'part', 'fits', 'isNew')},
                         {'id': SHORTS[0], 'who': 'lucia', 'name': 'Eris Basics Shorts', 'cat': 'bottoms', 'sub': 'leggings', 'part': 'bottom', 'fits': 'own', 'isNew': False})
        self.assertEqual(it['colours'], SHORTS)
        self.assertEqual(it['colour'], {'name': 'Black & Aquamarine', 'rgb': '#1b1b1b', 'family': 'black'})
        self.assertEqual(it['m3d']['web'], {'url': 'https://assets.test/a3d/wardrobe/lucia/m/shorts.glb', 'size': 1000, 'meshopt': True})
        self.assertEqual(it['m3d']['hd'], {'url': 'https://assets.test/a3d/hd/wardrobe/lucia/m/shorts.glb', 'size': 5000, 'meshopt': True})
        self.assertEqual((it['m3d']['tint'], it['m3d']['layer'], it['m3d']['hides'], it['m3d']['hair']), ('#141e28', '15793985', [['b4d9d470', '00ff']], False))
        self.assertEqual((it['owned'], out['other']['owned'], out['other']['states']), (False, True, ['9ed83011']))
        self.assertEqual(it['slot'], '7b3af719')
        self.assertTrue(out['hair']['m3d']['hair'])
        self.assertIsNone(out['none'])
        self.assertEqual(out['group']['ids'], SHORTS)
        t = out['thumb']
        self.assertRegex(t['sheet'], r'^https://assets\.test/a3d/thumbs/sheets/lucia/bottoms-00\.[0-9a-f]{12}\.webp$')
        self.assertEqual((t['x'], t['y'], t['w'], t['h'], t['sw'], t['sh']), (0, 0, 160, 160, 640, 160), 'four pictures in a row')
        self.assertIsNone(out['noThumb'])
        cats = {c['id']: c for c in out['cats']}
        self.assertEqual([c['id'] for c in out['cats']], list(SPLIT.CATS))
        self.assertEqual(cats['bottoms']['count'], 2)
        self.assertEqual(cats['bottoms']['subs'], [{'id': 'leggings', 'label': 'Leggings', 'count': 1}, {'id': 'misc', 'label': 'Other', 'count': 1}])
        st = next(x for x in out['story'] if x['gameOutfit'] == '2320ea24')
        self.assertEqual((st['source'], st['name'], st['game'], st['hd']['bytes']), ('story', 'Prologue 01', True, 99))
        self.assertEqual(st['outfit']['pieces'][0], {'id': 'eaba8bc0', 'state': '9ed83011', 'hidden': False, 'pinned': False})
        self.assertEqual(st['outfit']['label'], '62131f35')
        save = out['save']
        self.assertEqual([x['id'] for x in save], ['save:current', 'save:563e915a', 'save:6d89bedc'])
        self.assertEqual((save[0]['name'], save[1]['name'], save[2]['name'], save[2]['game']), ('Wearing now', 'Outfit 1', 'Coming Home', True))
        self.assertEqual(save[2]['outfit'], {'who': 'lucia', 'slot': '6d89bedc', 'label': '97628e9f', 'flag': 3, 'allowUnwritten': False,
                                             'pieces': [{'id': SHORTS[1], 'state': '9ed83011', 'hidden': False, 'pinned': False}]})
        self.assertEqual(out['info']['source'], 'split')
        self.assertEqual(out['names'], {SHORTS[0]: 'Eris Basics Kurzhose', SHORTS[1]: 'Eris Basics Shorts'})
        self.assertEqual(out['searchDe'], [SHORTS[0]], 'search reads the names in the page language')
        self.assertEqual(out['jason']['source'], 'split')
        self.assertEqual(out['kitJ'], [KIT])
        self.assertEqual(out['errors'], [])

    def test_search_in_the_page_language_from_the_start(self):
        """load() reads the garment names in the page's language, so a search in it works without names() first"""
        out = self.run_data("""
mem.lang = 'de';
await data.load('lucia');
out.de = data.query({who: 'lucia', q: 'kurzhose'}).ids;
out.en = data.query({who: 'lucia', q: 'eris shorts'}).ids;
out.cat = data.query({who: 'lucia', q: 'hosen'}).total;
out.fam = data.query({who: 'lucia', q: 'schwarz'}).ids.length;
""")
        self.assertEqual(out['de'], [SHORTS[0]])
        self.assertEqual(out['en'], [SHORTS[0]], 'English still finds it')
        self.assertIn('/api/garment-names?lang=de', out['apiCalls'])
        self.assertEqual(out['cat'], 2, 'the category in the page language finds its pieces')
        self.assertGreater(out['fam'], 0, 'a colour family in the page language')

    def test_same_3d_files_either_way(self):
        """the split's 3D files and the page's reading of the full manifest are the same for every garment; with both,
        the page's win"""
        body = '''
await data.load('lucia'); await data.load('jason');
out.src = data.info('lucia').source;
out.m3d = {};
for (const w of ['lucia', 'jason']) for (const id of data.query({who: w, facets: {colour: %s}}).ids.concat(data.query({who: w}).ids)) out.m3d[w + ':' + id] = data.item(id, w).m3d;
''' % json.dumps(SPLIT.FAMILIES)
        a = self.run_data(body)
        b = self.run_data(body, split=False)
        c = self.run_data(body, manifest_loaded=True)
        self.assertEqual((a['src'], b['src'], c['src']), ('split', 'manifest', 'split'))
        self.assertEqual(b['loads'], 1, 'no split: the page loads the full manifest once')
        self.assertGreaterEqual(len(a['m3d']), 6)
        strip = lambda m: {k: {kk: vv for kk, vv in v.items() if kk != 'hdp'} for k, v in m.items()}
        self.assertEqual(strip(a['m3d']), strip(c['m3d']))
        for k, v in strip(b['m3d']).items():
            self.assertEqual(v, strip(a['m3d'])[k], k)

    def test_fallback_and_none(self):
        out = self.run_data('''
out.load = await data.load('lucia');
out.all = data.query({who: 'lucia'});
out.item = data.item(%s, 'lucia');
out.thumb = data.thumb(%s, 'lucia');
out.hairThumb = data.thumb(%s, 'lucia');
out.story = (await data.storyLooks('lucia')).map(l => [l.gameOutfit, l.hd && l.hd.bytes]);
''' % (json.dumps(SHORTS[0]), json.dumps(SHORTS[0]), json.dumps(HAIR)), split=False)
        self.assertEqual(out['load']['source'], 'manifest')
        self.assertEqual(out['all']['total'], 5, 'shorts (one drawable), two scarves, hair, stand-in')
        self.assertEqual(out['item']['colours'], SHORTS)
        self.assertEqual((out['item']['cat'], out['item']['colour']['family']), ('bottoms', 'black'))
        self.assertEqual(out['thumb'], {'url': f'https://assets.test/a3d/thumbs/lucia/{SHORTS[0]}.webp'})
        self.assertEqual(out['hairThumb'], {'url': f'https://assets.test/a3d/thumbs/hair/lucia/{HAIR}.webp'})
        self.assertIn(['2320ea24', 99], out['story'])
        none = node('''
const D = await import(%s);
globalThis.fetch = async () => { throw new TypeError('offline'); };
const data = D.create({host: {models3d: () => ({failed: 'request_failed'}), api: async () => { throw new Error('no'); }}});
const l = await data.load('jason');
console.log(JSON.stringify({l, q: data.query({who: 'jason'}), c: data.categories('jason')[0], s: await data.saveOutfits('jason'),
  st: await data.storyLooks('jason'), bad: await data.load('nobody').catch(e => e.name)}));''' % json.dumps(DATA))
        self.assertEqual(none['l'], {'who': 'jason', 'count': 0, 'source': 'none'})
        self.assertEqual(none['q']['total'], 0)
        self.assertEqual(none['c'], {'id': 'tops', 'label': 'Tops', 'count': 0, 'subs': []})
        self.assertEqual((none['s'], none['st'], none['bad']), ([], [], 'TypeError'))


CATS_INDEX = {c: i for i, c in enumerate(SPLIT.CATS)}


class Engine(unittest.TestCase):
    def test_models3d_names_the_split(self):
        import models3d as M
        j = M.index({})
        self.assertEqual(j['assets']['wardrobe'], {'lucia': 'wardrobe/lucia.json', 'jason': 'wardrobe/jason.json'})
        self.assertNotIn('wardrobe', M.index({'models3d': {'assetsBase': ''}})['assets'])


class Rules(unittest.TestCase):
    def test_no_em_dash(self):
        em = chr(0x2014)
        for p in (ROOT / 'ui' / 'wardrobe' / 'data.js', ROOT / 'tools' / 'split_wardrobe_manifest.py', Path(__file__)):
            self.assertNotIn(em, p.read_text('utf-8'), p.name)


if __name__ == '__main__':
    unittest.main()
