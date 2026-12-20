"""1.57.0 (branch mascotdraw-157), GitHub #299 (ultrasliver259-ux): the car's 3D view drew each turntable frame twice
(the controls' 'change' listener, then the frame loop). ui/viewer3d.js runs here in Node with three.js stubbed and a
frame queue for requestAnimationFrame, counting the renderer's draws in each frame: one while it turns or the light bars
flash, none when idle, on a hidden page or with reduced motion; the on-demand view (the new Wardrobe's) draws once a
frame too and asks for no frame after its last."""
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

UI = pathlib.Path(__file__).resolve().parents[1] / 'ui'
NODE = shutil.which('node')


THREE_STUB = r"""
export const any = () => { const f = function () {}; return new Proxy(f, {
  get(t, k) { if (k === Symbol.toPrimitive) return () => 1; if (k === 'then') return undefined; if (k === Symbol.iterator) return function* () {};
    if (!(k in t)) t[k] = any(); return t[k]; },
  apply() { return any(); }, construct() { return any(); }, set(t, k, v) { t[k] = v; return true; } }); };
export const renderers = [];
export class WebGLRenderer {
  constructor(o) { this.opts = o; this.renders = 0; this.capabilities = {getMaxAnisotropy: () => 16}; this.shadowMap = {};
    this.domElement = new EventTarget(); this.domElement.setAttribute = () => {}; this.domElement.remove = () => {}; renderers.push(this); }
  getContext() { return {RENDERER: 7937, getExtension: () => null, getParameter: () => 'ANGLE (Test GPU)'}; }
  setPixelRatio(r) { this.pr = r; } setSize() {} render() { this.renders++; } dispose() { this.disposed = true; }
  forceContextLoss() {}
}
"""
# OrbitControls as three.js's: update() moves the camera when it turns on its own and says so with a 'change' event
CONTROLS = r"""
export class OrbitControls extends EventTarget {
  constructor() { super(); this.autoRotate = false; this.target = any(); }
  update() { if (!this.autoRotate) return false; this.dispatchEvent(new Event('change')); return true; }
  dispose() {}
}
"""
NAMES = ('ACESFilmicToneMapping Bone Box3 BufferAttribute CanvasTexture CircleGeometry Color DirectionalLight DoubleSide FrontSide '
         'Group LinearSRGBColorSpace LoadingManager MathUtils Mesh MeshBasicMaterial MeshPhysicalMaterial MeshStandardMaterial '
         'PCFSoftShadowMap PerspectiveCamera PlaneGeometry PMREMGenerator PointLight PropertyBinding Quaternion Scene '
         'ShadowMaterial Skeleton Spherical SRGBColorSpace TextureLoader Vector3').split()
ADDONS = 'GLTFLoader RoomEnvironment LineSegments2 LineSegmentsGeometry LineMaterial MeshoptDecoder'.split()

FRAMES_TEST = r"""
globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};
globalThis.window = globalThis; globalThis.devicePixelRatio = 1;
let reduced = false;
globalThis.matchMedia = q => ({matches: /reduced-motion/.test(q) && reduced});
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
// a frame queue: frame() runs what was asked for before it, as a browser runs one animation frame
let queue = new Map(), nextId = 1;
globalThis.requestAnimationFrame = f => { const id = nextId++; queue.set(id, f); return id; };
globalThis.cancelAnimationFrame = id => { queue.delete(id); };
const el = () => ({style: {}, classList: {toggle() {}, add() {}}, setAttribute() {}, append() {}, addEventListener() {}, remove() {},
  getContext: () => ({drawImage() {}, createRadialGradient: () => ({addColorStop() {}}), createLinearGradient: () => ({addColorStop() {}}), fillRect() {}})});
const listeners = {};
globalThis.document = {createElement: el, createElementNS: el, addEventListener(t, f) { listeners[t] = f; }, removeEventListener() {}, visibilityState: 'visible'};
globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
globalThis.fetch = () => Promise.reject(new TypeError('offline'));
const T = await import('./three.mjs');
const V = await import('./viewer3d.mjs');
V.setBackdrops?.(() => ({}));
const host = () => { const h = new EventTarget(); h.clientWidth = 800; h.clientHeight = 600; h.append = () => {}; return h; };
const r = () => T.renderers[T.renderers.length - 1];
let t = 0;
// the draws of each of n frames, the frame callbacks run in each, and how many are still asked for after them
const frames = (rd, n) => {
  const out = [], calls = [];
  for (let i = 0; i < n; i++) {
    const now = queue; queue = new Map(); t += 16.7;
    const before = rd.renders;
    for (const f of now.values()) f(t);
    out.push(rd.renders - before); calls.push(now.size);
  }
  return {draws: out, calls, pending: queue.size};
};
// a few frames, to let what a new view or a change asked for run out (a loop that keeps going just runs them)
const settle = () => { for (let i = 0; i < 4 && queue.size; i++) { const now = queue; queue = new Map(); t += 16.7; for (const f of now.values()) f(t); } };
const out = {};
// the car's showroom: the turntable on (no reduced motion)
let s = new V.Showroom(host(), {quality: 'web'}); const rs = r();
settle(); s.tick();
out.turntable = frames(rs, 5);
// the light bars flashing on a car standing still
s.setSpin(false); settle();
s.sirens.on = true; s.sirens.pattern = 'patrol'; s.tick();
out.sirens = frames(rs, 4);
// both
s.setSpin(true);
out.both = frames(rs, 4);
// idle: nothing moves, nothing drawn on any frame (render on demand)
s.sirens.on = false; s.setSpin(false); settle();
out.idle = frames(rs, 4);
// a hidden page: the loop stops
s.setSpin(true); settle();
document.visibilityState = 'hidden'; listeners.visibilitychange?.();
out.hidden = frames(rs, 4);
document.visibilityState = 'visible'; listeners.visibilitychange?.();
out.visibleAgain = frames(rs, 3);
s.setSpin(false); settle();
// reduced motion: no turntable by default, the light bars steady, no loop
reduced = true;
const s2 = new V.Showroom(host(), {quality: 'web'}); const rs2 = r(); settle();
s2.sirens.on = true; s2.tick();
out.reduced = {spin: s2.spin, ...frames(rs2, 4)};
reduced = false;
// the plain viewer's turntable (View in 3D of one piece)
const v = new V.Viewer(host(), {quality: 'web'}); const rv = r(); settle();
v.setSpin(true);
out.viewerSpin = frames(rv, 4);
v.setSpin(false); settle();
// the new Wardrobe's view: on demand, a turntable moved in onTick through the controls (their 'change' renders too)
let turns = 0;
const w = new V.Viewer(host(), {quality: 'web', onDemand: true, onTick: () => { if (turns <= 0) return false;
  turns--; w.controls.autoRotate = true; w.controls.update(); w.controls.autoRotate = false; return turns > 0; }});
const rw = r(); settle();
turns = 3; w.render();
out.onDemand = frames(rw, 5);
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(NODE, 'Node.js is not installed')
class OneDrawAFrame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = (UI / 'viewer3d.js').read_text('utf-8')
        src = src.replace("from 'three';", "from './three.mjs';")
        src = re.sub(r"from 'three/addons/[^']+'", "from './addons.mjs'", src)
        src = src.replace("from './vendor/meshoptimizer/meshopt_decoder_reference.js'", "from './addons.mjs'")
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / 'viewer3d.mjs').write_text(src, 'utf-8')
            (p / 'three.mjs').write_text(THREE_STUB + ''.join(f'export const {n} = any();\n' for n in NAMES), 'utf-8')
            (p / 'addons.mjs').write_text(THREE_STUB.split('export const renderers')[0] + CONTROLS
                                          + ''.join(f'export const {n} = any();\n' for n in ADDONS), 'utf-8')
            (p / 'test.mjs').write_text(FRAMES_TEST, 'utf-8')
            r = subprocess.run([NODE, str(p / 'test.mjs')], capture_output=True, text=True, timeout=60, cwd=d)
            if r.returncode:
                raise AssertionError(r.stderr or r.stdout)
            cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_the_turntable_draws_once_a_frame(self):
        self.assertEqual(self.out['turntable']['draws'], [1] * 5)       # was 2: the 'change' listener and the loop
        self.assertEqual(self.out['turntable']['pending'], 1)           # and keeps turning

    def test_light_bars_alone_and_with_the_turntable(self):
        self.assertEqual(self.out['sirens']['draws'], [1] * 4)          # no camera move: the loop draws
        self.assertEqual(self.out['both']['draws'], [1] * 4)

    def test_idle_hidden_and_reduced_motion_draw_nothing(self):
        self.assertEqual(self.out['idle'], {'draws': [0] * 4, 'calls': [0] * 4, 'pending': 0})
        self.assertEqual(self.out['hidden'], {'draws': [0] * 4, 'calls': [0] * 4, 'pending': 0})
        self.assertEqual(self.out['visibleAgain']['draws'], [1] * 3)    # back on view: one a frame again
        self.assertEqual(self.out['reduced'], {'spin': False, 'draws': [0] * 4, 'calls': [0] * 4, 'pending': 0})

    def test_the_plain_viewers_turntable(self):
        self.assertEqual(self.out['viewerSpin']['draws'], [1] * 4)

    def test_on_demand_view_draws_once_and_then_stops(self):
        # three frames of turning, one draw each; then no frame asked for (none spent drawing nothing)
        self.assertEqual(self.out['onDemand'], {'draws': [1, 1, 1, 0, 0], 'calls': [1, 1, 1, 0, 0], 'pending': 0})


if __name__ == '__main__':
    unittest.main()
