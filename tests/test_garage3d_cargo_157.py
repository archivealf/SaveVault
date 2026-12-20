# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The 3D assets' cargo section (1.57.0): garage3d.js readCargo reads the truck-bed cargo props (their files, names,
groups and sizes) and drops anything malformed; the 1.56.0 reader (readGarage) is unaffected by the new section."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = {
    'format': 'save-garage-web3d/1',
    'mod_slots': {'e7a4b1f5': 'bumper_f'},
    'vehicles': {'36f2d2cf': {'display_name': "'19 Buffalo", 'body': [{'file': 'garage/36f2d2cf/body.glb', 'bytes': 1000}],
                              'pieces': {}, 'mods': {}, 'configurations': {'0': {'colour_rgb': '#5b5a5c', 'pieces': []}}}},
    'cargo': {'props': {
        '1a2b3c4d': {'name': 'prop_am_cooler_01a', 'title': 'Cooler 01a', 'group': 'cooler', 'file': 'garage/cargo/1a2b3c4d.glb', 'bytes': 1234,
                     'triangles': 300, 'size': [0.5, 0.4, 0.3], 'hd': {'file': 'hd/garage/cargo/p_1a2b3c4d.glb', 'bytes': 5678, 'triangles': 300}},
        '0badf00d': {'name': 'prop_am_box_01a', 'file': 'garage/cargo/0badf00d.glb', 'bytes': 10, 'size': [1, 'x', 2], 'group': 'Bad<Group>'},
        'nothex': {'name': 'prop_x', 'file': 'garage/cargo/x.glb'},
        'deadbeef': {'name': 'prop_y', 'file': '../escape.glb'},
        'cafef00d': {'name': 'BAD NAME!', 'file': 'https://evil.example/x.glb'},
        'feedface': {'name': 'prop_z', 'title': 'Z' * 200, 'file': 'garage/cargo/feedface.glb', 'size': [1, 2, 300]}}},
}


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Cargo(unittest.TestCase):
    def node(self, body, src=None):
        mod = (src or ROOT / 'ui' / 'garage3d.js').as_uri()
        script = "const G = await import(%s);\nconst M = %s;\nconst base = 'https://a.example/w/';\n%s" % (json.dumps(mod), json.dumps(SAMPLE), body)
        r = nodescript.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_reads_props(self):
        out = self.node("console.log(JSON.stringify(G.readCargo(M, base)));")
        self.assertEqual(sorted(out), ['0badf00d', '1a2b3c4d', 'feedface'])
        c = out['1a2b3c4d']
        self.assertEqual((c['name'], c['title'], c['group'], c['size']), ('prop_am_cooler_01a', 'Cooler 01a', 'cooler', [0.5, 0.4, 0.3]))
        self.assertEqual(c['src'], {'url': 'https://a.example/w/garage/cargo/1a2b3c4d.glb', 'size': 1234, 'meshopt': True})
        self.assertEqual(c['hd']['url'], 'https://a.example/w/hd/garage/cargo/p_1a2b3c4d.glb')
        bad = out['0badf00d']
        self.assertEqual((bad['size'], bad['group'], bad['title'], bad['hd']), (None, '', 'prop_am_box_01a', None))
        self.assertEqual(len(out['feedface']['title']), 80)
        self.assertIsNone(out['feedface']['size'])

    def test_no_section_or_not_a_manifest(self):
        out = self.node("console.log(JSON.stringify([G.readCargo({format: 'save-garage-web3d/1'}, base), G.readCargo({cargo: M.cargo}, base),"
                        " G.readCargo({format: 'save-garage-web3d/1', cargo: {props: [1, 2]}}, base), G.readCargo(null, base)]));")
        self.assertEqual(out, [{}, {}, {}, {}])

    def test_cars_unchanged_by_the_section(self):
        out = self.node("const a = G.readGarage(M, base), b = G.readGarage({...M, cargo: undefined}, base); console.log(JSON.stringify([a, b]));")
        self.assertEqual(out[0], out[1])
        self.assertEqual(list(out[0]), ['36f2d2cf'])

    def test_released_reader_ignores_the_section(self):
        """the 1.56.0 garage3d.js (git tag v1.56.0) reads the manifest with the cargo section the same as without it"""
        r = subprocess.run(['git', 'show', 'v1.56.0:ui/garage3d.js'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        if r.returncode != 0: self.skipTest('no v1.56.0 tag in this checkout')
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / 'garage3d_v156.mjs'
            old.write_text(r.stdout)
            out = self.node("const a = G.readGarage(M, base), b = G.readGarage({...M, cargo: undefined}, base); console.log(JSON.stringify([a, b, typeof G.readCargo]));",
                            src=old)
        self.assertEqual(out[0], out[1])
        self.assertEqual(out[2], 'undefined')


class AppReadsCargo(unittest.TestCase):
    def test_manifest_loader_keeps_the_props(self):
        src = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('out.cargo = (await g3dModule()).readCargo?.(j, base) || {};', src)


if __name__ == '__main__':
    unittest.main()
