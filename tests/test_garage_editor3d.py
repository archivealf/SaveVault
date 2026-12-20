# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The 3D garage editor (1.51.0): garage3d.js puts the player's mods and liveries on a car of the Save Garage 3D assets
(one part per slot: the configuration's part in that slot goes, the new part's pieces, hidden nodes and decals come),
matches a parked car's record to the closest game configuration, and the page sends the mods the engine takes
(garage.py MODS). Also the showroom fixes in viewer3d.js the owner's review of the Police '19 Buffalo asked for."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
H = '36f2d2cf'
SAMPLE = {
    'format': 'save-garage-web3d/1',
    'mod_slots': {'e7a4b1f5': 'bumper_f', '805d8f10': 'livery', '8cb81681': 'spoiler'},
    'vehicles': {H: {
        'display_name': "'19 Buffalo", 'make': 'Bravado',
        'body': [{'file': 'garage/%s/body.glb' % H, 'bytes': 1000}],
        'pieces': {'p_bf0': {'file': 'garage/%s/p_bf0.glb' % H, 'bytes': 10, 'role': 'part', 'part': 'aaaa0000'},
                   'p_bf1': {'file': 'garage/%s/p_bf1.glb' % H, 'bytes': 20, 'role': 'part', 'part': 'aaaa0001',
                             'hd': {'file': 'hd/garage/%s/p_bf1.glb' % H, 'bytes': 200}},
                   'p_bar': {'file': 'garage/%s/p_bar.glb' % H, 'bytes': 30, 'role': 'switch', 'part': 'cccc0000'},
                   'w@lf_lr': {'file': 'garage/%s/w@lf_lr.glb' % H, 'bytes': 40, 'role': 'wheel'}},
        'mods': {'aaaa0000': {'slot': 'e7a4b1f5', 'pieces': ['p_bf0'], 'hides': []},
                 'aaaa0001': {'slot': 'e7a4b1f5', 'pieces': ['p_bf1'], 'hides': ['body/geom7']},
                 'aaaa0002': {'slot': 'e7a4b1f5', 'pieces': [], 'hides': []},
                 'bbbb0000': {'slot': '805d8f10', 'pieces': [], 'hides': []},
                 'bbbb0001': {'slot': '805d8f10', 'pieces': [], 'hides': []}},
        'decals': {'bbbb0001': {'file': 'garage/%s/decal_bbbb0001.glb' % H, 'bytes': 50, 'hd': {'file': 'hd/garage/%s/decal_bbbb0001.glb' % H, 'bytes': 500}},
                   'dddd0000': {'file': 'garage/%s/decal_dddd0000.glb' % H, 'bytes': 60, 'slot': '805d8f10'},
                   'evil': {'file': 'x.glb'}},
        'palettes': [['#5b5a5c']],
        'configurations': {
            '0': {'colour_rgb': '#5b5a5c', 'paint_linear': [0.3569, 0.3529, 0.3608], 'parts': ['aaaa0000', 'bbbb0000', '11111111', '22222222'],
                  'pieces': ['p_bf0', 'w@lf_lr'], 'body_hidden': [], 'emergency': False, 'exact': True,
                  'hd': {'file': 'hd/garage/%s/0.glb' % H, 'bytes': 3000}},
            '3': {'colour_rgb': '#5b5a5c', 'parts': ['aaaa0000', 'bbbb0001', 'cccc0000', '11111111', '33333333'],
                  'pieces': ['p_bf0', 'p_bar', 'w@lf_lr'], 'body_hidden': [], 'emergency': True, 'exact': True},
            # a police configuration whose livery comes through its part groups (the Police Tempesta's configuration 3)
            '5': {'colour_rgb': '#5b5a5c', 'parts': ['aaaa0000', '11111111', '44444444'], 'implied': ['dddd0000'],
                  'pieces': ['p_bf0', 'w@lf_lr'], 'body_hidden': [], 'emergency': True, 'exact': True,
                  'hd': {'file': 'hd/garage/%s/5.glb' % H, 'bytes': 3000}}}}}}


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Assemble(unittest.TestCase):
    def node(self, body):
        src = (ROOT / 'ui' / 'garage3d.js').as_uri()
        script = "const G = await import(%s);\nconst M = %s;\nconst base = 'https://a.example/w/';\nconst V = G.readGarage(M, base)['%s'];\n" \
                 "const urls = a => a.files.map(f => [f.src.url.replace(base, ''), f.role]);\n%s" % (json.dumps(src), json.dumps(SAMPLE), H, body)
        r = nodescript.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_stock_slots_and_paint(self):
        out = self.node("console.log(JSON.stringify({slots: V.configs['0'].slots, s3: V.configs['3'].slots, paint: V.configs['0'].paint, decals: Object.keys(V.decals), names: V.slotNames}));")
        self.assertEqual(out['slots'], {'e7a4b1f5': 'aaaa0000', '805d8f10': 'bbbb0000'})
        self.assertEqual(out['s3'], {'e7a4b1f5': 'aaaa0000', '805d8f10': 'bbbb0001'})
        self.assertEqual(out['paint'], '#a1a0a2')                 # linear grey as sRGB: the silver GTA VI Explorer shows
        self.assertEqual(out['decals'], ['bbbb0001', 'dddd0000'])  # a file outside the assets is dropped
        self.assertEqual(out['names']['e7a4b1f5'], 'bumper_f')

    def test_a_mod_replaces_its_slot(self):
        out = self.node("""const a = G.assemble(V, 0, 'web', {mods: {e7a4b1f5: 'aaaa0001'}});
console.log(JSON.stringify({f: urls(a), hidden: a.hidden, changed: a.changed, stock: urls(G.assemble(V, 0, 'web')),
  wrong: urls(G.assemble(V, 0, 'web', {mods: {'805d8f10': 'aaaa0001'}})), none: G.assemble(V, 0, 'web', {mods: {e7a4b1f5: 'aaaa0002'}}).missing}));""")
        self.assertEqual(out['f'], [['garage/%s/body.glb' % H, 'body'], ['garage/%s/w@lf_lr.glb' % H, 'wheel'], ['garage/%s/p_bf1.glb' % H, 'part']])
        self.assertEqual(out['hidden'], ['body/geom7'])
        self.assertTrue(out['changed'])
        self.assertEqual(out['stock'][1:], [['garage/%s/p_bf0.glb' % H, 'part'], ['garage/%s/w@lf_lr.glb' % H, 'wheel']])
        self.assertEqual(out['wrong'], out['stock'])               # a part of another slot changes nothing
        self.assertEqual(out['none'], ['aaaa0002'])                # picked, but no 3D model: said, not drawn

    def test_livery_decals(self):
        out = self.node("""console.log(JSON.stringify({police: urls(G.assemble(V, 3, 'web')), on0: urls(G.assemble(V, 0, 'web', {mods: {'805d8f10': 'bbbb0001'}})),
  off3: urls(G.assemble(V, 3, 'web', {mods: {'805d8f10': 'bbbb0000'}})), hd: urls(G.assemble(V, 3, 'hd'))}));""")
        self.assertIn(['garage/%s/decal_bbbb0001.glb' % H, 'decal'], out['police'])
        self.assertIn(['garage/%s/decal_bbbb0001.glb' % H, 'decal'], out['on0'])
        self.assertFalse(any(r == 'decal' for _, r in out['off3']))
        self.assertIn(['hd/garage/%s/decal_bbbb0001.glb' % H, 'decal'], out['hd'])

    def test_implied_livery(self):
        # a livery that is only stickers is a part of its slot; a configuration's implied parts are fitted with its own
        out = self.node("""const a = G.assemble(V, 5, 'web'), b = G.assemble(V, 5, 'web', {mods: {'805d8f10': 'bbbb0001'}});
console.log(JSON.stringify({slot: V.mods.dddd0000?.slot, s5: V.configs['5'].slots, a: urls(a), b: urls(b), changed: a.changed,
  hd: urls(G.assemble(V, 5, 'hd')), opts: G.slotOptions(V, '805d8f10', 5), on0: urls(G.assemble(V, 0, 'web', {mods: {'805d8f10': 'dddd0000'}}))}));""")
        self.assertEqual(out['slot'], '805d8f10')
        self.assertEqual(out['s5'], {'e7a4b1f5': 'aaaa0000', '805d8f10': 'dddd0000'})
        self.assertIn(['garage/%s/decal_dddd0000.glb' % H, 'decal'], out['a'])
        self.assertFalse(out['changed'])
        self.assertNotIn(['garage/%s/decal_dddd0000.glb' % H, 'decal'], out['b'])   # another livery replaces it
        self.assertIn(['garage/%s/decal_bbbb0001.glb' % H, 'decal'], out['b'])
        self.assertEqual(out['hd'][0], ['hd/garage/%s/5.glb' % H, 'body'])
        self.assertEqual(out['opts'][0], 'dddd0000')
        self.assertIn(['garage/%s/decal_dddd0000.glb' % H, 'decal'], out['on0'])

    def test_high_detail(self):
        out = self.node("""console.log(JSON.stringify({whole: urls(G.assemble(V, 0, 'hd')), modded: urls(G.assemble(V, 0, 'hd', {mods: {e7a4b1f5: 'aaaa0001'}}))}));""")
        # the configuration's whole high-detail file while nothing changes; pieces (high detail where made) once a mod is on
        self.assertEqual(out['whole'], [['hd/garage/%s/0.glb' % H, 'body']])
        self.assertIn(['hd/garage/%s/p_bf1.glb' % H, 'part'], out['modded'])
        self.assertIn(['garage/%s/body.glb' % H, 'body'], out['modded'])

    def test_record_to_configuration(self):
        out = self.node("""console.log(JSON.stringify({c: G.closestConfig(V, ['aaaa0001', 'bbbb0001', 'cccc0000', '11111111', '33333333', '3a402c7e']),
  c0: G.closestConfig(V, ['aaaa0000', 'bbbb0000', '11111111', '22222222']), mods: G.modsFromWords(V, 3, ['aaaa0001', 'bbbb0001', 'cccc0000']),
  opts: G.slotOptions(V, 'e7a4b1f5', 3), has: [G.hasModel(V, 'aaaa0001'), G.hasModel(V, 'bbbb0001'), G.hasModel(V, 'aaaa0002')]}));""")
        self.assertEqual(out['c'], '3')
        self.assertEqual(out['c0'], '0')
        self.assertEqual(out['mods'], {'e7a4b1f5': 'aaaa0001'})
        self.assertEqual(out['opts'], ['aaaa0000', 'aaaa0001', 'aaaa0002'])
        self.assertEqual(out['has'], [True, True, False])


class ThePage(unittest.TestCase):
    def test_editor_and_request(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        # 1.57.0 (studiomerge): the Mod shop is the Car Editor Studio: one tab, and the Mod shop's way in opens the studio
        self.assertIn("['merge', 'Car Editor Studio', 'wrench'", app)
        self.assertNotIn("['studio', 'Mod shop', 'wrench'", app)
        self.assertIn("if (S.ga.sub === 'studio') { if (!ST.on) stOpen('mine'); else S.ga.sub = 'merge'; }", app)
        self.assertIn("if (main.querySelector('[data-ge3d-host]')) geMount(); else if (GE.viewer || S.ga.ge.want) geClose();", app)
        # the request garage.py MODS takes: parked cars by record id, an add's own mods, Experimental with them;
        # a parked car's mods carry the force flag (MODS FORCE) when the user turned it on for that car
        self.assertIn('({key, set: {...set}, ...(g.modsForce?.[key] ? {force: true} : {})})', app)
        self.assertIn("{mods: {...a.mods}}", app)
        self.assertIn("if (Object.keys(g.mods || {}).length || Object.keys(g.swaps || {}).length || Object.keys(g.mm || {}).length || Object.values(g.add).some(a => a.mods && Object.keys(a.mods).length)) return true;", app)
        self.assertIn('not tested on a PS5', app)
        # its buttons (Load, turn, zoom, paint) are handled before the ga- actions, which would swallow nothing of theirs
        # but must not be the only place they are looked for
        self.assertLess(app.index("if (a.startsWith('ge-')) { geAct(b); return; }"), app.index("    if (a.startsWith('ga-')) {                  // Garage"))

    def test_joaat_matches_the_engine(self):
        import sys
        sys.path.insert(0, str(ROOT / 'engine'))
        import money
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        fn = re.search(r'const joaat = (t => \{.*?\});', app, re.S).group(1)
        if not shutil.which('node'):
            self.skipTest('Node.js is not installed')
        names = ['bumper_f', 'livery', 'roof_attachments', 'spoiler']
        r = nodescript.run(['node', '-e', 'const j = %s; console.log(JSON.stringify(%s.map(j)))' % (fn, json.dumps(names))], capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(r.stdout), ['%08x' % money.joaat(n) for n in names])


class TheShowroom(unittest.TestCase):
    def test_owner_review_fixes(self):
        js = (ROOT / 'ui' / 'viewer3d.js').read_text('utf-8')
        self.assertIn('c.side = cut ? THREE.DoubleSide : THREE.FrontSide;', js)     # the inner shells no longer show
        self.assertIn('function rgbOnly(geo)', js)                                     # COLOR_0's alpha mask is dropped
        self.assertIn('clearcoat: 1, clearcoatRoughness: 0.03', js)
        self.assertIn('THREE.ACESFilmicToneMapping', js)
        self.assertIn('RoomEnvironment', js)
        self.assertIn("role === 'decal'", js)
        self.assertIn('getMaxAnisotropy', js)
        self.assertNotIn('—', js)


if __name__ == '__main__':
    unittest.main()
