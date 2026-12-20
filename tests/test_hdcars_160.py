# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""HD models in the Car Editor Studio (1.60.0, hdcars-160): Save Garage's own high-detail car files from savegarage.dev
assets3d, the body included (the manifest's new vehicles[h].hdcar), so an edited car stays in high detail.

garage3d.js reads hdcar (and drops a malformed one), assemble() on the hd tier draws the HD body with the nodes hidden by
bone (hdHidden), the web tier and cars without hdcar are as before, and the released 1.59.5 reader ignores the key. In
app.js the studio's HD models switch picks the files (on by default on a desktop, off on a phone, a slow connection,
after a crash or with Simple picked), a car whose HD files fail gets the normal model, and Import 3D models still wins."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
G3D = (ROOT / 'ui' / 'garage3d.js').read_text('utf-8')

BODY_WEB = [{'file': 'garage/f55d2f7a/body.glb', 'bytes': 1000}]
SAMPLE = {
    'format': 'save-garage-web3d/1',
    'mod_slots': {'e7a4b1f5': 'bumper_f'},
    'vehicles': {
        'f55d2f7a': {
            'display_name': "'80 Impaler", 'body': BODY_WEB,
            'pieces': {'aaaa0001': {'file': 'garage/f55d2f7a/aaaa0001.glb', 'bytes': 10, 'role': 'part', 'part': '11111111',
                                    'hd': {'file': 'hd/garage/f55d2f7a/p_aaaa0001.glb', 'bytes': 40}},
                       'aaaa0002': {'file': 'garage/f55d2f7a/aaaa0002.glb', 'bytes': 10, 'role': 'part', 'part': '22222222'}},
            'mods': {'11111111': {'slot': 'e7a4b1f5', 'pieces': ['aaaa0001'], 'hides': []},
                     '22222222': {'slot': 'e7a4b1f5', 'pieces': ['aaaa0002'], 'hides': ['body/geom12_a']}},
            'configurations': {
                '0': {'colour_rgb': '#5b5a5c', 'pieces': ['aaaa0001'], 'parts': ['11111111'], 'slots': {'e7a4b1f5': '11111111'},
                      'hd': {'file': 'hd/garage/f55d2f7a/0.glb', 'bytes': 4000}},
                '1': {'colour_rgb': '#5b5a5c', 'pieces': [], 'parts': [], 'body_hidden': ['body/geom13_b']},
                '2': {'colour_rgb': '#5b5a5c', 'pieces': [], 'parts': ['11111111'], 'implied': ['22222222']}},
            'hdcar': {'format': 1, 'body': [{'file': 'hd/garage/f55d2f7a/body.glb', 'bytes': 3474740, 'triangles': 174039}],
                      'joints': ['0000000a', '0000000b', '0000000c'],
                      'geoms': {'body/geom12_a': [0], 'body/geom13_b': [2]},
                      'nodes': {'body/geom00_x~1': [0], 'body/geom00_x~2': [0, 1], 'body/geom01_y~1': [1], 'body/geom02_z~1': [2]},
                      'hides': {'22222222': [0, 1]}}},
        '36f2d2cf': {'display_name': "'19 Buffalo", 'body': [{'file': 'garage/36f2d2cf/body.glb', 'bytes': 1000}], 'pieces': {}, 'mods': {},
                     'configurations': {'0': {'colour_rgb': '#5b5a5c', 'pieces': []}}},
    },
}
BAD = [
    {'format': 2, 'body': [{'file': 'hd/garage/x/body.glb', 'bytes': 1}], 'joints': [], 'nodes': {}},
    {'format': 1, 'body': [{'file': '../escape.glb', 'bytes': 1}], 'joints': []},
    {'format': 1, 'body': [{'file': 'https://evil.example/body.glb', 'bytes': 1}], 'joints': []},
    {'format': 1, 'body': [{'file': 'hd/garage/x/body.glb', 'bytes': 1}], 'joints': ['nothex']},
    {'format': 1, 'body': [], 'joints': []},
    'nope',
]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class GarageReadsHdCar(unittest.TestCase):
    def node(self, body, src=None, manifest=None):
        mod = (src or ROOT / 'ui' / 'garage3d.js').as_uri()
        script = "const G = await import(%s);\nconst M = %s;\nconst base = 'https://a.example/w/';\n%s" % (
            json.dumps(mod), json.dumps(manifest or SAMPLE), body)
        r = nodescript.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_reads_hdcar(self):
        out = self.node("const v = G.readGarage(M, base); console.log(JSON.stringify([v.f55d2f7a.hdcar, 'hdcar' in v['36f2d2cf'], G.hasHdBody(v.f55d2f7a), G.hasHdBody(v['36f2d2cf'])]));")
        hc, buffalo_has, imp, buf = out
        self.assertEqual(hc['body'], [{'url': 'https://a.example/w/hd/garage/f55d2f7a/body.glb', 'size': 3474740, 'meshopt': True}])
        self.assertEqual(hc['nodes']['body/geom00_x~2'], ['0000000a', '0000000b'])
        self.assertEqual(hc['geoms'], {'body/geom12_a': ['0000000a'], 'body/geom13_b': ['0000000c']})
        self.assertEqual(hc['hides'], {'22222222': ['0000000a', '0000000b']})
        self.assertEqual((buffalo_has, imp, buf), (False, True, False))

    def test_malformed_hdcar_dropped(self):
        for bad in BAD:
            m = json.loads(json.dumps(SAMPLE))
            m['vehicles']['f55d2f7a']['hdcar'] = bad
            out = self.node("const v = G.readGarage(M, base); console.log(JSON.stringify(['hdcar' in v.f55d2f7a, !!v.f55d2f7a.tiers.web]));", manifest=m)
            self.assertEqual(out, [False, True], bad)

    def test_bad_indexes_and_keys_left_out(self):
        m = json.loads(json.dumps(SAMPLE))
        h = m['vehicles']['f55d2f7a']['hdcar']
        h['nodes'] = {'ok~1': [0, 9, -1, 'x', 1.5], 'none~1': [7], 'x' * 200: [0]}
        h['hides'] = {'NOTHEX': [0], '33333333': [2]}
        out = self.node("const v = G.readGarage(M, base); console.log(JSON.stringify(v.f55d2f7a.hdcar));", manifest=m)
        self.assertEqual(out['nodes'], {'ok~1': ['0000000a']})
        self.assertEqual(out['hides'], {'33333333': ['0000000c']})

    def test_hd_tier_edited_car_draws_the_hd_body(self):
        """a bumper swapped (a change): the HD body, the HD node of the bones the new bumper hides hidden, HD piece where
        there is one; the web body's node names are not passed on"""
        out = self.node("const v = G.readGarage(M, base).f55d2f7a; const a = G.assemble(v, '0', 'hd', {mods: {e7a4b1f5: '22222222'}});"
                        " console.log(JSON.stringify(a));")
        self.assertTrue(out['changed'])
        self.assertTrue(out['hdBody'])
        self.assertEqual(out['files'][0], {'src': {'url': 'https://a.example/w/hd/garage/f55d2f7a/body.glb', 'size': 3474740, 'meshopt': True}, 'siren': False, 'role': 'body'})
        self.assertEqual([f['src']['url'].rsplit('/', 1)[1] for f in out['files'][1:]], ['aaaa0002.glb'])
        # 22222222 hides bones a and b: the nodes of a, of a+b and of b go; the node of c stays
        self.assertEqual(sorted(out['hidden']), ['body/geom00_x~1', 'body/geom00_x~2', 'body/geom01_y~1'])

    def test_hd_tier_config_hidden_by_bone(self):
        out = self.node("const v = G.readGarage(M, base).f55d2f7a; const a = G.assemble(v, '1', 'hd'); console.log(JSON.stringify([a.hidden, a.hdBody, a.files[0].src.url]));")
        self.assertEqual(out, [['body/geom02_z~1'], True, 'https://a.example/w/hd/garage/f55d2f7a/body.glb'])

    def test_implied_parts_hide_nothing_unless_picked(self):
        """a part the configuration's part groups imply isn't in SixNG's export, so it hides no bone (checked against
        SixNG on the '80 Impaler: 165,015 triangles both ways); picked by the player, it does"""
        out = self.node("const v = G.readGarage(M, base).f55d2f7a;"
                        " const a = G.assemble(v, '2', 'hd', {mods: {e7a4b1f5: '11111111'}}), b = G.assemble(v, '2', 'hd', {mods: {e7a4b1f5: '22222222'}}), c = G.assemble(v, '2', 'hd', {clear: ['e7a4b1f5']});"
                        " console.log(JSON.stringify([a.hidden, b.hidden.sort(), c.hidden, c.hdBody]));")
        self.assertEqual(out[0], [])
        self.assertEqual(out[1], ['body/geom00_x~1', 'body/geom00_x~2', 'body/geom01_y~1'])
        self.assertEqual(out[2:], [[], True])

    def test_hd_tier_stock_car_keeps_the_whole_car_file(self):
        out = self.node("const v = G.readGarage(M, base).f55d2f7a; const a = G.assemble(v, '0', 'hd'); console.log(JSON.stringify([a.files.map(f => f.src.url), a.hidden, a.hdBody]));")
        self.assertEqual(out, [['https://a.example/w/hd/garage/f55d2f7a/0.glb'], [], False])

    def test_web_tier_unchanged(self):
        out = self.node("const v = G.readGarage(M, base).f55d2f7a; const w = {...v}; delete w.hdcar;"
                        " const a = G.assemble(v, '0', 'web', {mods: {e7a4b1f5: '22222222'}}), b = G.assemble(w, '0', 'web', {mods: {e7a4b1f5: '22222222'}});"
                        " console.log(JSON.stringify([a, b]));")
        self.assertEqual(out[0], out[1])
        self.assertEqual(out[0]['hidden'], ['body/geom12_a'])
        self.assertEqual(out[0]['files'][0]['src']['url'], 'https://a.example/w/garage/f55d2f7a/body.glb')

    def test_hd_tier_without_hdcar_as_before(self):
        """a car the HD export hasn't reached yet: the web body and its own hidden names, as 1.59 drew it on High"""
        out = self.node("const v = G.readGarage(M, base).f55d2f7a; delete v.hdcar; const a = G.assemble(v, '0', 'hd', {mods: {e7a4b1f5: '22222222'}});"
                        " console.log(JSON.stringify([a.files[0].src.url, a.hidden, a.hdBody]));")
        self.assertEqual(out, ['https://a.example/w/garage/f55d2f7a/body.glb', ['body/geom12_a'], False])

    def test_hdhidden_rules(self):
        out = self.node("const hc = G.readGarage(M, base).f55d2f7a.hdcar;"
                        " console.log(JSON.stringify([G.hdHidden(hc, [], []), G.hdHidden(hc, [], ['body/geom12_a']), G.hdHidden(null, ['22222222'], []),"
                        " G.hdHidden(hc, ['99999999'], ['body/nope'])]));")
        self.assertEqual(out, [[], ['body/geom00_x~1'], [], []])

    def test_released_reader_ignores_hdcar(self):
        """1.59.5's garage3d.js (git tag v1.59.5) assembles the same car with and without hdcar, on both tiers"""
        r = subprocess.run(['git', 'show', 'v1.59.5:ui/garage3d.js'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        if r.returncode != 0:
            self.skipTest('no v1.59.5 tag in this checkout')
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / 'garage3d_v1595.mjs'
            old.write_text(r.stdout, encoding='utf-8')
            out = self.node("const M2 = JSON.parse(JSON.stringify(M)); delete M2.vehicles.f55d2f7a.hdcar;"
                            " const run = m => { const v = G.readGarage(m, base).f55d2f7a; return ['web', 'hd'].map(t => G.assemble(v, '0', t, {mods: {e7a4b1f5: '22222222'}})); };"
                            " console.log(JSON.stringify([run(M), run(M2)]));", src=old)
        self.assertEqual(out[0], out[1])


class StudioHdModels(unittest.TestCase):
    def test_switch_and_its_default(self):
        self.assertIn("const ST_HD_KEY = 'sg.studio.hd';", APP)
        fn = APP[APP.index('function stHdOn()'):APP.index('function stHdSet(')]
        self.assertIn("if (v === '1' || v === '0') return v === '1';", fn)            # the player's own pick wins
        self.assertIn("if (Q3.picked() === 'hd') return true;", fn)                    # High picked: HD files
        self.assertIn("return !Q3.lowEnd() && !Q3.why() && Q3.current() !== 'simple';", fn)   # desktop on; phone, slow, crash, Simple off
        self.assertIn('data-st-hd', APP)
        self.assertIn("if (!e.target.matches?.('[data-st-hd]')) return;", APP)

    def test_studio_tier_and_key(self):
        self.assertIn("tier = (stOn ? stHdOn() : q === 'hd') && !GE.hdMiss.has(car.model) ? 'hd' : 'web';", APP)
        self.assertRegex(APP, r"\|\$\{q\}\|\$\{tier\}`;")
        self.assertIn('geLoad(car, src, view, key, q, foreign, tier);', APP)
        self.assertNotIn("geAsm(src, view, foreign, q === 'hd' ? 'hd' : 'web')", APP)

    def test_import_3d_models_still_wins(self):
        mount = APP[APP.index('  async function geMount() {'):APP.index('  async function geLoad(')]
        self.assertLess(mount.index('const hq = mmHqSpec(s.file, car);'), mount.index('stHdOn()'))
        self.assertIn('geLoad(car, {hq}, null, k0, q0); return; }', mount)   # an imported car returns before the HD tier
        self.assertIn("data-act=\"st-hq-open\"", APP)                          # Import 3D models button kept

    def test_falls_back_to_the_normal_model(self):
        load = APP[APP.index('  async function geLoad('):APP.index('  const geDrop = ')]
        self.assertIn("if (tier === 'hd' && src.gv && !src.hq && e?.code !== 'webgl' && e?.code !== 'module' && e?.code !== 'lost') { GE.hdMiss.add(car.model); GE.key = ''; GE.fail = ''; GE.msg = ''; }", load)
        self.assertIn("'studio-hd'", load)

    def test_crash_and_memory_turn_it_off(self):
        self.assertIn("if (Q3?.recover()?.kind === 'studio-hd') localStorage.setItem('sg.studio.hd', '0');", APP)
        lost = APP[APP.index('  function geLost(q) {'):]
        self.assertIn("if (GE.tier === 'hd' && main.querySelector('.st')) stHdSet(false);", lost[:400])

    def test_no_bundled_models_or_new_origin(self):
        """the HD files come from the assets address the page already reads (same CSP), nothing is bundled"""
        self.assertFalse(list((ROOT / 'ui').glob('**/hd/garage/*/body.glb')))
        self.assertNotRegex(G3D, r"https?://(?!a\.example)[a-z]")
        self.assertIn("if (!url.startsWith(base)) return null;", G3D)


class Texts(unittest.TestCase):
    NEW = ['HD models', 'Save Garage HD model', 'Save Garage model, HD parts',
           'This car’s HD files couldn’t be loaded, so it shows the normal model.']

    def test_new_texts_in_every_language(self):
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertGreaterEqual(len(langs), 14)
        for f in langs:
            d = json.loads(f.read_text('utf-8'))
            flat = d.get('strings', d) if isinstance(d, dict) else {}
            for k in self.NEW:
                self.assertIn(k, flat, f'{f.name}: {k}')
                self.assertTrue(str(flat[k]).strip(), f'{f.name}: {k}')

    def test_no_em_dash(self):
        added = [l for l in subprocess.run(['git', 'diff', 'main', '--', 'ui/app.js', 'ui/garage3d.js'], cwd=ROOT, capture_output=True,
                                            text=True, encoding='utf-8').stdout.splitlines() if l.startswith('+')]
        self.assertFalse([l for l in added if chr(0x2014) in l])


if __name__ == '__main__':
    unittest.main()
