# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Teleport map, owner round 4 (1.57.0): a calm map at first, counts that split up as the camera comes down, labels that
step off the markers, smooth coastlines in the Map look, footprints that are real buildings on land, nothing of the
game's models over the water, and the map's own bar shown as soon as the tab opens."""
import json
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
M3 = ROOT / 'ui' / 'map3d'
SRC = {f.name: f.read_text('utf-8') for f in M3.glob('*.js')}
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')


def node(js):
    r = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Shapes(unittest.TestCase):
    """paint.js smoothRing and model.js cluster under Node."""
    @classmethod
    def setUpClass(cls):
        paint = (M3 / 'paint.js').as_uri()
        model = (M3 / 'model.js').as_uri()
        js = """
globalThis.Path2D = class {};
const {smoothRing} = await import(%s);
const m = await import(%s);
const out = {};
// a staircase of 8 m steps (the shapes were traced on 8 m cells): smoothed, it has no right-angle corner left
const st = [];
for (let k = 0; k < 10; k++) st.push(k * 8, k * 8, k * 8 + 8, k * 8);
st.push(80, -40, 0, -40);
const r = smoothRing(new Float32Array(st));
let worst = 180;
const n = r.length / 2;
for (let i = 0; i < n; i++) {
  const a = (i + n - 1) %% n, c = (i + 1) %% n;
  const ux = r[2 * a] - r[2 * i], uy = r[2 * a + 1] - r[2 * i + 1], vx = r[2 * c] - r[2 * i], vy = r[2 * c + 1] - r[2 * i + 1];
  const ang = Math.acos((ux * vx + uy * vy) / (Math.hypot(ux, uy) * Math.hypot(vx, vy) || 1)) * 180 / Math.PI;
  worst = Math.min(worst, ang);
}
out.n = n; out.worst = worst;
// two groups either side of a cell edge are one count; far apart they stay two
out.split = m.cluster([{sx: 62, sy: 10, g: 1}, {sx: 63, sy: 12, g: 2}, {sx: 66, sy: 11, g: 3}, {sx: 67, sy: 9, g: 4}], 64).map(c => c.n);
out.apart = m.cluster([{sx: 10, sy: 10, g: 1}, {sx: 300, sy: 300, g: 2}], 64).map(c => c.n);
console.log(JSON.stringify(out));
""" % (json.dumps(paint), json.dumps(model))
        cls.R = node(js)

    def test_smooth_coast(self):
        self.assertGreater(self.R['n'], 20)
        self.assertGreater(self.R['worst'], 120)          # the 90 degree steps are rounded off

    def test_clusters_join_across_cells(self):
        self.assertEqual(self.R['split'], [4])
        self.assertEqual(sorted(self.R['apart']), [1, 1])


class Behaviour(unittest.TestCase):
    def test_calm_default(self):
        js = SRC['map3d.js']
        start = between(js, '  // shown at first:', 'let found = ')
        self.assertIn("store.get('on2', null)) || [])", start)        # no category at first
        self.assertIn("store.get('extras2', ['_now'])", start)        # only where the save loads in
        self.assertIn("'save-garage-map-places-157'", APP)

    def test_clusters_by_screen_density(self):
        js = SRC['map3d.js']
        rc = between(js, '  function recluster() {', '  function zoomTo(')
        self.assertIn('cam.dist > CLUSTER_NEAR', rc)
        self.assertIn('busy > CLUSTER_MIN', rc)

    def test_labels_avoid_markers(self):
        js = SRC['map3d.js']
        self.assertIn('const CANDS = [[0, 0], [0, -1], [0, 1], [1, 0], [-1, 0]];', js)
        self.assertIn('dimUnder.has(g)', js)
        self.assertIn("onFrame(true)", between(js, '  function onRest() {', '  }'))

    def test_models_off_the_water(self):
        sc = SRC['scene.js']
        self.assertIn('function dryMask()', sc)
        self.assertIn("if (dry && !isDry(dry, cx, cy)) continue;", sc)

    def test_map_look_buildings_and_flat_ground(self):
        sc = SRC['scene.js']
        self.assertIn('function buildingsFor(key)', sc)
        self.assertIn('const MAP_ZK = 0.25;', sc)
        self.assertIn('Math.max(0, heightAt(cx, cy)) * MAP_ZK', sc)   # the buildings stand on the same calm ground

    def test_satellite_stand_ins(self):
        p = SRC['paint.js']
        self.assertIn('want(za, c >> (z - za), r >> (z - za), 0)', p)  # a coarse level of the same picture, never our relief
        self.assertNotIn("drawImage(L.img", between(SRC['flat.js'], 'if (sat) {', 'else if (key)'))

    def test_toolbar_shown_while_loading(self):
        i = APP.index('  async function tpMount() {')
        ends = [j for j in (APP.find('\n  async function ', i + 10), APP.find('\n  function ', i + 10)) if j > 0]
        mount = APP[i:min(ends)]                                     # tpMount up to the next top-level function
        self.assertIn("S.tpMap = {mode: 'loading', el:", mount)
        self.assertIn('tpReveal(h)', mount)
        self.assertIn("ground: S.tpDataP.then(", mount)              # the map doesn't wait for the ground grid first


if __name__ == '__main__':
    unittest.main()
