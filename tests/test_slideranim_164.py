# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Body sliders 3D preview, animated like the Wardrobe (slideranim-164):
- ui/body3d.js bodyPose maps the Body slider amounts to per-region world girths in the right direction and rough
  magnitude (weight/chest run both ways, muscle always adds, butt and hips sit on the pelvis and feed the thigh),
  stays uniform (x = y = z) and inside [BODY_MIN, BODY_MAX];
- ui/app.js wires the preview to the SAME animated model the Wardrobe shows: viewer3d.js onDemand + an onTick that runs
  ui/wardrobe/viewer-idle.js createIdle over the game's standing pose (viewer-stances.js, setStance), and lets the rig go
  on every dispose / reload / loss path. Best effort: a still posed body if the idle modules can't load.
No DOM, no WebGL: body3d.js is pure maths, imported in Node; the wiring is checked against the source."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
NODE = shutil.which('node')
APP = (UI / 'app.js').read_text('utf-8')
BODY3D = (UI / 'body3d.js').read_text('utf-8')
EM = '—'


def node(script):
    r = subprocess.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


# the parent of each region's bone, so a local scale chain reconstructs the region's own world girth (telescoping)
PARENT = {
    'SKEL_Pelvis': None, 'SKEL_Spine_Root': 'SKEL_Pelvis', 'SKEL_Spine1': 'SKEL_Spine_Root',
    'SKEL_Spine2': 'SKEL_Spine1', 'SKEL_Neck0': 'SKEL_Spine2', 'SKEL_L_Clavicle': 'SKEL_Spine2',
    'SKEL_L_UpperArm': 'SKEL_L_Clavicle', 'SKEL_L_Forearm': 'SKEL_L_UpperArm',
    'SKEL_L_Thigh': 'SKEL_Pelvis', 'SKEL_L_Calf': 'SKEL_L_Thigh'}
URL = json.dumps((UI / 'body3d.js').as_uri())


def girths(regions):
    """world girth of each mapped region for a slider set, via bodyPose (Node), plus the raw bones and the bounds"""
    return node('''
const M = await import(%s);
const pose = M.bodyPose(%s).bones;
const world = name => { let w = 1; for (let b = name; b; b = %s[b]) { const s = pose[b]; if (s) w *= s.s[0]; } return w; };
const names = Object.keys(%s);
const uniform = Object.values(pose).every(s => s.s[0] === s.s[1] && s.s[1] === s.s[2]);
const world_all = {}; for (const n of names) world_all[n] = world(n);
console.log(JSON.stringify({bones: Object.keys(pose), world: world_all, uniform, min: M.BODY_MIN, max: M.BODY_MAX}));
''' % (URL, json.dumps(regions), json.dumps(PARENT), json.dumps(PARENT)))


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Mapping(unittest.TestCase):
    def test_untouched_is_rest(self):
        out = girths({})
        self.assertEqual(out['bones'], [], 'no slider touched: no bone moves (rest pose)')

    def test_weight_runs_both_ways(self):
        up = girths({'Weight: belly': 1.0})
        self.assertGreater(up['world']['SKEL_Spine_Root'], 1.1, 'a full belly bulges the lower trunk')
        down = girths({'Weight: belly': -1.0})
        self.assertLess(down['world']['SKEL_Spine_Root'], 0.9, 'a slim belly pulls it in')

    def test_chest_volume_is_the_main_chest_axis(self):
        vol = girths({'Chest: volume': 1.0})['world']['SKEL_Spine2']
        wt = girths({'Weight: chest': 1.0})['world']['SKEL_Spine2']
        self.assertGreater(vol, 1.1, 'chest volume grows the upper chest')
        self.assertGreater(vol, wt, 'chest volume is the dominant chest slider')
        self.assertLess(girths({'Chest: volume': -1.0})['world']['SKEL_Spine2'], 0.9, 'and shrinks it the other way')

    def test_muscle_only_adds(self):
        for s in ('Muscle: chest', 'Muscle: thigh', 'Muscle: shoulder', 'Muscle: belly'):
            out = girths({s: 1.0})
            for name, w in out['world'].items():
                self.assertGreaterEqual(w, 1.0 - 1e-9, '%s never shrinks a region (%s)' % (s, name))
            self.assertTrue(out['bones'], '%s moves something' % s)

    def test_butt_and_hip_sit_on_the_pelvis(self):
        for s in ('Butt: shape', 'Weight: butt', 'Muscle: butt', 'Weight: hip', 'Muscle: hip'):
            self.assertGreater(girths({s: 1.0})['world']['SKEL_Pelvis'], 1.0, '%s fills the pelvis' % s)

    def test_butt_feeds_the_thigh(self):
        out = girths({'Butt: shape': 1.0})
        self.assertGreater(out['world']['SKEL_L_Thigh'], 1.0, 'the seat and the thigh top grow together')

    def test_limbs_move_with_their_sliders(self):
        self.assertGreater(girths({'Muscle: thigh': 1.0})['world']['SKEL_L_Thigh'], 1.0)
        self.assertLess(girths({'Weight: calf': -1.0})['world']['SKEL_L_Calf'], 1.0)
        self.assertGreater(girths({'Weight: upper arm': 1.0})['world']['SKEL_L_UpperArm'], 1.0)
        self.assertGreater(girths({'Weight: neck': 1.0})['world']['SKEL_Neck0'], 1.0)

    def test_uniform_and_bounded(self):
        big = {'Weight: belly': 1.0, 'Weight: chest': 1.0, 'Chest: volume': 1.0, 'Muscle: thigh': 1.0,
               'Muscle: shoulder': 1.0, 'Weight: hip': 1.0, 'Butt: shape': 1.0, 'Weight: upper arm': 1.0,
               'Muscle: calf': 1.0, 'Weight: neck': 1.0}
        out = girths(big)
        self.assertTrue(out['uniform'], 'every bone is scaled the same on x, y and z (no shear)')
        for name, w in out['world'].items():
            self.assertGreaterEqual(w, out['min'] - 1e-6, '%s stays above BODY_MIN' % name)
            self.assertLessEqual(w, out['max'] + 1e-6, '%s stays below BODY_MAX' % name)


class Wiring(unittest.TestCase):
    def block(self):
        a, b = APP.index('let B3_IDLE = null'), APP.index('const B3D_KEYS')
        return APP[a:b]

    def test_preview_uses_the_shared_viewer_on_demand(self):
        self.assertIn('onDemand: true, onTick: b3dTick', APP, 'the preview drives viewer3d like the Wardrobe does')

    def test_it_runs_the_wardrobes_own_idle_and_stances(self):
        self.assertIn("import('./wardrobe/viewer-idle.js'", APP, 'the SAME idle module the Wardrobe uses')
        self.assertIn("import('./wardrobe/viewer-stances.js'", APP, 'and the same standing poses')
        self.assertIn('I.createIdle(B3_THREE)', self.block(), 'the idle rig is createIdle, not a reimplementation')
        self.assertIn('setStance(B3_ST?.[who]?.idle', self.block(), 'the body stands in the game idle pose')

    def test_it_lets_the_rig_go_everywhere_the_viewer_goes(self):
        self.assertGreaterEqual(APP.count('b3dIdleStop()'), 3, 'every dispose / reload / loss path drops the rig')

    def test_best_effort_fallback(self):
        self.assertIn('.catch(() => { B3_IDLE = null; return false; })', self.block(),
                      'if the idle modules cannot load the preview still shows the still posed body')

    def test_no_em_dash_in_changed_source(self):
        self.assertNotIn(EM, BODY3D, 'no em dash in body3d.js')
        self.assertNotIn(EM, self.block(), 'no em dash in the preview idle block')


if __name__ == '__main__':
    unittest.main()
