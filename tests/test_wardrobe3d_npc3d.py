# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.61.0 (wdx3d-161): the NPC a character is dressed as, in 3D, and printed garments in the new Wardrobe.

NPC models: with an NPC look picked or in the save (host.npcLook, NPC swap's Character looks), the stage drew the
player's own body and head: the assets had no models of the game's other people, and the viewer never asked for one.
The assets now have each look's own body, head and hair (<assets>/npc/index.json, format save-garage-npc3d/1, made by
the web3d export's npc161 step as the characters' bases are made), and ui/wardrobe/viewer-npc.js reads it: the
viewer draws that look's base and hair in place of the player's, leaves out the outfit's own body skin pieces where
the look's whole body skin stands for them, and draws the player again when the own look is picked back. GET
/api/models3d names the index (assets.npc), as it names the wardrobe manifests.

Prints: garments exported with their item's prints (logos, writing, graphics) carry no HD+ file (their hd file is the
printed one). data.js took a split's HD+ file whenever the page's manifest had none, so at Highest the old unprinted
HD+ file stood in; the page's answer now wins, null included."""
import json
import os
import re
import shutil
import sys
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
NODE = shutil.which('node')
EM = '—'
ASSETS = Path(os.environ.get('SG_ASSETS3D') or '/home/helm/srv/assets3d')
sys.path.insert(0, str(ROOT / 'engine'))


def node(script):
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


def url(name):
    return json.dumps((WD / name).as_uri())


INDEX = {
    'format': 'save-garage-npc3d/1',
    'looks': {
        'lucia': {
            'mandy': {'model': 'cs_mandy', 'kind': 'cast',
                      'base': {'file': 'npc/lucia/mandy.n1.glb', 'bytes': 700000, 'triangles': 38000,
                               'mesh_layers': {'cabdb7bff241a3ec': 'c31870ed', '78189d0486205147': 'b4d9d470', 'bad': 'zz'},
                               'hd': {'file': 'npc/hd/lucia/mandy.n1.glb', 'bytes': 1800000}},
                      'hair': {'file': 'npc/lucia/mandy_hair.glb', 'bytes': 900000}, 'skin': ['upper', 'lower', 'tail']},
            'ped_0036febb': {'base': {'file': 'npc/lucia/ped_0036febb.n1.glb', 'bytes': 1}, 'skin': []},
            'escape': {'base': {'file': 'npc/../manifest.json', 'bytes': 1}},
            'other': {'base': {'file': 'characters/lucia/base.glb', 'bytes': 1}},
            'Bad Id': {'base': {'file': 'npc/lucia/x.glb', 'bytes': 1}},
        },
        'jason': {'cal': {'base': {'file': 'npc/jason/cal.n1.glb', 'bytes': 2}}},
        'nobody': {'x': {'base': {'file': 'npc/x.glb'}}},
    },
}


@unittest.skipUnless(NODE, 'Node.js is not installed')
class NpcModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = node('''const N = await import(%s);
const base = 'https://assets.test/a3d/';
const ix = N.readIndex(%s, base);
const player = {base: {web: {url: base + 'characters/lucia/base.n1.glb'}}, hair: {web: {url: 'h'}}, layers: {x: 'y'}, poses: {p: 'q'}, shape: '63c708e9'};
const C = N.charFor(player, ix.lucia.mandy);
console.log(JSON.stringify({ix, bad: [N.readIndex({format: 'other'}, base), N.readIndex(null, base), N.readIndex(%s, '')],
  ids: [N.lookId({id: 'mandy', name: 'Mandy'}), N.lookId({own: true}), N.lookId({mixed: true, label: 'x'}), N.lookId(null), N.lookId({id: '../x'})],
  C, none: N.charFor(player, null), plain: N.charFor(player, ix.lucia.ped_0036febb),
  under: [N.underSkin(C, {body: true, slot: 'body upper'}), N.underSkin(C, {body: true, slot: 'body lower'}), N.underSkin(C, {body: false, slot: 'top'}),
          N.underSkin(N.charFor(player, ix.lucia.ped_0036febb), {body: true, slot: 'body upper'}), N.underSkin(player, {body: true, slot: 'body upper'})],
  consts: [N.NAME, N.LANE, N.FORMAT, N.INDEX]}));''' % (url('viewer-npc.js'), json.dumps(INDEX), json.dumps(INDEX)))

    def test_index_read_and_checked(self):
        ix = self.r['ix']
        self.assertEqual(sorted(ix), ['jason', 'lucia'])
        self.assertEqual(sorted(ix['lucia']), ['mandy', 'ped_0036febb'])       # a path out of npc/ or a bad id is left out
        m = ix['lucia']['mandy']
        self.assertEqual(m['base']['web'], {'url': 'https://assets.test/a3d/npc/lucia/mandy.n1.glb', 'size': 700000, 'meshopt': True})
        self.assertEqual(m['base']['hd']['url'], 'https://assets.test/a3d/npc/hd/lucia/mandy.n1.glb')
        self.assertEqual(m['hair']['web']['url'], 'https://assets.test/a3d/npc/lucia/mandy_hair.glb')
        self.assertEqual(m['layers'], {'cabdb7bff241a3ec': 'c31870ed', '78189d0486205147': 'b4d9d470'})
        self.assertEqual(m['skin'], ['upper', 'lower'])
        self.assertIsNone(ix['lucia']['ped_0036febb']['hair'])
        self.assertIsNone(ix['lucia']['ped_0036febb']['base']['hd'])
        self.assertEqual(self.r['bad'], [None, None, None])

    def test_look_ids(self):
        self.assertEqual(self.r['ids'], ['mandy', '', '', '', ''])

    def test_character_entry_swaps_base_and_hair_only(self):
        C = self.r['C']
        self.assertEqual(C['base']['web']['url'], 'https://assets.test/a3d/npc/lucia/mandy.n1.glb')
        self.assertEqual(C['hair']['web']['url'], 'https://assets.test/a3d/npc/lucia/mandy_hair.glb')
        self.assertEqual((C['poses'], C['shape'], C['npc']), ({'p': 'q'}, '63c708e9', 'mandy'))   # the player's shapes stay
        self.assertEqual(C['layers'], {'cabdb7bff241a3ec': 'c31870ed', '78189d0486205147': 'b4d9d470'})
        self.assertIsNone(self.r['none'])
        self.assertIsNone(self.r['plain']['hair'])                    # no hair file: no default hair, never the player's

    def test_body_skin_pieces_left_out_only_under_a_whole_skin(self):
        self.assertEqual(self.r['under'], [True, True, False, False, False])

    def test_constants(self):
        self.assertEqual(self.r['consts'], ['viewer-npc', 'A', 'save-garage-npc3d/1', 'npc/index.json'])


class Wiring(unittest.TestCase):
    def test_viewer_draws_the_npc_model(self):
        js = (WD / 'viewer.js').read_text('utf-8')
        self.assertIn("import(`./viewer-npc.js${v}`)", js)
        self.assertIn('M.N.charFor(C, n) || C', js)                    # the NPC's base and hair, else the player's
        self.assertIn('!underSkin(id)', js)                            # the outfit's body skin under the NPC's own
        self.assertIn('npcNow(who) !== npcWant', js)                   # another model picked: drawn again
        self.assertIn('npcNow(w) === npcWant', js)                     # the same character twice: nothing reloaded
        self.assertIn("model: C?.npc || ''", js)
        # the index is read from the assets address the page uses (the engine's hint, else npc/index.json)
        self.assertRegex(js, r"fetch\(new URL\(path, b\)\.href, \{credentials: 'omit'")

    def test_private_file_rules(self):
        src = (WD / 'viewer-npc.js').read_text('utf-8')
        self.assertTrue(src.startswith('// Save Garage - Copyright (C) 2026 NotHGM'))
        self.assertNotRegex(src, r'(?m)^\s*import\s')
        self.assertNotRegex(src, r'\bnew\s+(Shared)?Worker\b|serviceWorker|WebAssembly|\beval\s*\(|new\s+Function\b|document\.|window\.')
        self.assertNotIn(EM, src)
        for f in WD.glob('*.js'):
            if f.name not in ('viewer.js', 'viewer-npc.js'):
                self.assertNotIn('viewer-npc.js', f.read_text('utf-8'), f.name)

    def test_shell_note_follows_the_stage(self):
        js = (WD / 'index.js').read_text('utf-8')
        self.assertIn("ctx.viewer?.stats?.()?.model === sel", js)
        self.assertIn('npc && !m3 ?', js)

    def test_engine_names_the_index(self):
        import models3d as M
        self.assertEqual(M.index({})['assets']['npc'], 'npc/index.json')
        self.assertNotIn('npc', M.index({'models3d': {'assetsBase': ''}})['assets'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class PrintedHdPlus(unittest.TestCase):
    def test_page_answer_wins_for_hdplus(self):
        r = node('''const D = await import(%s);
const base = 'https://assets.test/a3d/';
const split = {format: 'save-garage-wardrobe/1', who: 'jason', generated: 'x', models: [['J:d:1', ['37b17a36', 'aaaaaaaa']]],
  items: {'37b17a36': {n: 'Tee', c: 'tops', s: 'tees', p: 'top', m: 0, w: ['wardrobe/jason/m/x.n1.glb', 10], h: 50, hp: ['hdp/wardrobe/jason/x.glb', 60]},
          'aaaaaaaa': {n: 'Tee 2', c: 'tops', s: 'tees', p: 'top', m: 0, w: ['wardrobe/jason/m/x.n1.glb', 10], h: 50, hp: ['hdp/wardrobe/jason/x.glb', 60]}}};
const src = f => ({url: base + f, size: 1, meshopt: true});
const page = {assets: {base}, manifest: {items: {jason: {
  '37b17a36': {src: {web: src('prints/jason/37b17a36.n1.glb'), hd: src('prints/hd/jason/37b17a36.n1.glb'), hdp: null}, slot: 'top', tint: null},
  'aaaaaaaa': {src: {web: src('wardrobe/jason/m/x.n1.glb'), hd: src('hd/wardrobe/jason/m/x.n1.glb')}, slot: 'top', tint: null}}}}};
globalThis.fetch = async u => ({ok: true, status: 200, json: async () => split});
const host = {models3d: () => page, api: async () => { throw new Error('no engine'); }, file: () => '', lang: () => 'en'};
const d = D.create({host, bus: {emit() {}}, signal: new AbortController().signal, t: s => s});
await d.load('jason');
console.log(JSON.stringify([d.item('37b17a36', 'jason').m3d, d.item('aaaaaaaa', 'jason').m3d]));''' % url('data.js'))
        printed, plain = r
        self.assertEqual(printed['web']['url'], 'https://assets.test/a3d/prints/jason/37b17a36.n1.glb')
        self.assertEqual(printed['hd']['url'], 'https://assets.test/a3d/prints/hd/jason/37b17a36.n1.glb')
        self.assertIsNone(printed['hdp'])                              # never the split's unprinted HD+ file
        self.assertEqual(plain['hdp']['url'], 'https://assets.test/a3d/hdp/wardrobe/jason/x.glb')   # a page without the tier: the split's


class FacePortraits(unittest.TestCase):
    """tools/thumbs3d/render.mjs --npc: one face per NPC model at thumbs/npc/<model hash>.webp (8 lower-case hex digits),
    listed under "npc" in thumbs/manifest.json (NPC swap's and Character looks' lists show them)"""

    def test_renderer_mode(self):
        mjs = (ROOT / 'tools' / 'thumbs3d' / 'render.mjs').read_text('utf-8')
        html = (ROOT / 'tools' / 'thumbs3d' / 'render.html').read_text('utf-8')
        self.assertIn("rest.includes('--npc')", mjs)
        self.assertIn("join(W3, 'npc', 'index.json')", mjs)
        self.assertIn("/^[0-9a-f]{8}$/.test(e.hash || '')", mjs)
        self.assertIn("save-garage-npc-thumbs/1", mjs)
        self.assertIn('window.npcThumb', html)
        self.assertIn("bones.get('SKEL_Head')", html)

    @unittest.skipUnless((ASSETS / 'thumbs' / 'manifest.json').is_file(), 'no local copy of the assets')
    def test_published_faces(self):
        m = json.loads((ASSETS / 'thumbs' / 'manifest.json').read_text('utf-8'))
        if 'npc' not in m:
            self.skipTest('no faces published yet')
        self.assertEqual(m['npc'], sorted(set(m['npc'])))
        for h in m['npc']:
            self.assertRegex(h, r'^[0-9a-f]{8}$')
            self.assertTrue((ASSETS / 'thumbs' / 'npc' / f'{h}.webp').is_file(), h)
        self.assertEqual(sorted(m['items']), ['jason', 'lucia'])      # the garments' lists as they were


@unittest.skipUnless((ASSETS / 'npc' / 'index.json').is_file(), 'no local copy of the NPC models')
class PublishedModels(unittest.TestCase):
    """the published index (a local copy of the assets): every file there, a glTF the page shows, sizes as listed"""

    def test_index_files(self):
        import models3d as M
        doc = json.loads((ASSETS / 'npc' / 'index.json').read_text('utf-8'))
        self.assertEqual(doc['format'], 'save-garage-npc3d/1')
        n = 0
        for who in ('lucia', 'jason'):
            for lid, e in doc['looks'][who].items():
                self.assertRegex(lid, r'^[a-z0-9_]{1,64}$')
                files = [e['base']] + ([e['base']['hd']] if e['base'].get('hd') else []) + ([e['hair']] if e.get('hair') else [])
                for f in files:
                    p = ASSETS / f['file']
                    self.assertTrue(p.is_file(), f['file'])
                    self.assertEqual(p.stat().st_size, f['bytes'], f['file'])
                    if n % 97 == 0:                                   # a sample through the page's own check
                        M.check_glb(p.read_bytes(), meshopt=True)
                    n += 1
                self.assertTrue(set(e.get('skin', [])) <= {'upper', 'lower'})
        self.assertGreater(n, 0)


if __name__ == '__main__':
    unittest.main()
