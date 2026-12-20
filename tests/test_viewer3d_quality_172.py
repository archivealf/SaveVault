# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Issue #172 (1.54.0): on the 1.53.1 Windows app the Mod shop loaded the high-detail car by itself, its Detail menu was
disabled while it loaded, and the page ran out of memory and was reloaded, losing the edits not kept yet. Now:
- one remembered 3D quality, Simple / Normal / High (ui/quality3d.js), never High unless picked, Simple on a device with
  little memory, a phone or a slow connection, and Simple after a 3D load the page didn't come back from (a mark in
  localStorage) or after a lost WebGL context;
- the 3D views (ui/viewer3d.js) take Simple (no smoothing, pixel ratio 1, smaller pictures, no game room), prevent the
  default of a lost WebGL context and tell the page ('sg-3d-lost'), which shows the view again on Simple;
- the page keeps its unsaved edits before every 3D load (and the game room's), and keeps edits made while the
  "You have N unsaved changes" banner waits;
- the quality menu is never disabled, sits beside every 3D view and in Help, in every language."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import nodescript  # node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
APP = (UI / 'app.js').read_text('utf-8')
NODE = shutil.which('node')
Q3 = UI / 'quality3d.js'


def node(script, cwd=None, module=False, path=None):
    args = [NODE, str(path)] if path else [NODE, '--input-type=module', '-e', script] if module else [NODE, '-e', script]
    r = (subprocess.run if path else nodescript.run)(args, capture_output=True, text=True, timeout=60, cwd=cwd)
    if r.returncode:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


STORE = r"""
const mem = {};
const store = {getItem: k => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }, removeItem: k => { delete mem[k]; }};
"""


# ------------------------------------------------------------------ ui/quality3d.js
@unittest.skipUnless(NODE, 'Node.js is not installed')
class Quality(unittest.TestCase):
    def run_js(self, body):
        return node(f"const Q = require({json.dumps(str(Q3))});\n{STORE}\n{body}")

    def test_never_high_unless_picked(self):
        out = self.run_js(r"""
const env = (mem, coarse = false, conn = {}) => ({navigator: {deviceMemory: mem, connection: conn}, matchMedia: q => ({matches: coarse})});
console.log(JSON.stringify([
  Q.current({store, env: env(8)}), Q.current({store, env: env(undefined)}),          // a desktop: Normal, never High
  Q.current({store, env: env(4)}), Q.current({store, env: env(2)}),                  // 4 GB or less: Simple
  Q.current({store, env: env(8, true)}),                                             // a phone or small screen
  Q.current({store, env: env(8, false, {saveData: true})}), Q.current({store, env: env(8, false, {effectiveType: '3g'})}),
  Q.choose('hd', store), Q.current({store, env: env(2)}),                            // a pick wins
  Q.choose('ultra', store), Q.picked(store), Q.tier('hd'), Q.tier('web'), Q.tier('simple')]));
""")
        self.assertEqual(out, ['web', 'web', 'simple', 'simple', 'simple', 'simple', 'simple', 'hd', 'hd', 'hd', 'hd', 'hd', 'web', 'web'])

    def test_a_load_the_page_did_not_come_back_from(self):
        out = self.run_js(r"""
const o = {};
o.noMark = Q.recover(store);
const done = Q.begin('hd', 'mod-shop', store);
o.marked = JSON.parse(mem[Q.LOADING]);
done(); done();                                                     // twice: harmless
o.cleared = Q.LOADING in mem;
Q.begin('simple', 'x', store); o.simpleMarks = Q.LOADING in mem;    // Simple is the floor: nothing to fall back from
const a = Q.begin('web', 'backdrop', store), b = Q.begin('hd', 'wardrobe', store);
a(); o.oneLeft = Q.LOADING in mem; b(); o.noneLeft = Q.LOADING in mem;
// the page ended during a High load: the mark is still there when it starts again
Q.choose('hd', store); Q.begin('hd', 'mod-shop', store);
Q._reset();                                                         // a new page
o.rec = Q.recover(store); o.after = [Q.current({store}), Q.why(store), Q.LOADING in mem, Q.recover(store)];
Q.choose('web', store); o.picked = [Q.current({store}), Q.why(store)];
console.log(JSON.stringify(o));
""")
        self.assertIsNone(out['noMark'])
        self.assertEqual((out['marked']['q'], out['marked']['kind']), ('hd', 'mod-shop'))
        self.assertFalse(out['cleared'])
        self.assertFalse(out['simpleMarks'])
        self.assertTrue(out['oneLeft'])
        self.assertFalse(out['noneLeft'])
        self.assertEqual((out['rec']['q'], out['rec']['kind']), ('hd', 'mod-shop'))
        self.assertEqual(out['after'], ['simple', 'crash', False, None])
        self.assertEqual(out['picked'], ['web', None])                 # a pick takes the note away

    def test_lost_context_and_software_drivers(self):
        out = self.run_js(r"""
console.log(JSON.stringify([Q.lost('hd', store), Q.current({store}), Q.why(store), Q.lost('simple', store),
  ['Google SwiftShader', 'llvmpipe (LLVM 15.0.7, 256 bits)', 'Microsoft Basic Render Driver', 'ANGLE (NVIDIA GeForce RTX 3060 Direct3D11)', ''].map(Q.softwareGpu)]));
""")
        self.assertEqual(out, [True, 'simple', 'lost', False, [True, True, True, False, False]])

    def test_storage_off(self):
        out = self.run_js(r"""
const off = {getItem: () => { throw new Error('denied'); }, setItem: () => { throw new Error('denied'); }, removeItem: () => { throw new Error('denied'); }};
const d = Q.begin('hd', 'x', off); d();
console.log(JSON.stringify([Q.current({store: off, env: {navigator: {deviceMemory: 8}, matchMedia: () => ({matches: false})}}), Q.recover(off), Q.lost('web', off)]));
""")
        self.assertEqual(out, ['web', None, True])


# ------------------------------------------------------------------ ui/viewer3d.js, with three.js stubbed
THREE_STUB = r"""
export const any = () => { const f = function () {}; return new Proxy(f, {
  get(t, k) { if (k === Symbol.toPrimitive) return () => 1; if (k === 'then') return undefined; if (k === Symbol.iterator) return function* () {};
    if (!(k in t)) t[k] = any(); return t[k]; },
  apply() { return any(); }, construct() { return any(); }, set(t, k, v) { t[k] = v; return true; } }); };
export const renderers = [];
export class WebGLRenderer {
  constructor(o) { this.opts = o; this.renders = 0; this.capabilities = {getMaxAnisotropy: () => 16}; this.shadowMap = {};
    this.domElement = new EventTarget(); this.domElement.setAttribute = () => {}; this.domElement.remove = () => {}; renderers.push(this); }
  getContext() { return {RENDERER: 7937, getExtension: () => null, getParameter: () => globalThis.GPU_NAME || 'ANGLE (Test GPU)'}; }
  setPixelRatio(r) { this.pr = r; } setSize() {} render() { this.renders++; } dispose() { this.disposed = true; }
  forceContextLoss() { this.domElement.dispatchEvent(new Event('webglcontextlost', {cancelable: true})); }
}
"""
NAMES = ('ACESFilmicToneMapping Bone Box3 BufferAttribute CanvasTexture CircleGeometry Color DirectionalLight DoubleSide FrontSide '
         'Group LinearSRGBColorSpace LoadingManager MathUtils Mesh MeshBasicMaterial MeshPhysicalMaterial MeshStandardMaterial '
         'PCFSoftShadowMap PerspectiveCamera PlaneGeometry PMREMGenerator PointLight PropertyBinding Quaternion Scene '
         'ShadowMaterial Skeleton Spherical SRGBColorSpace TextureLoader Vector3').split()
ADDONS = 'OrbitControls GLTFLoader RoomEnvironment LineSegments2 LineSegmentsGeometry LineMaterial MeshoptDecoder'.split()

VIEWER_TEST = r"""
const mem = {};
globalThis.localStorage = {getItem: k => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }, removeItem: k => { delete mem[k]; }};
globalThis.window = globalThis; globalThis.devicePixelRatio = 2;
globalThis.matchMedia = () => ({matches: false});
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
globalThis.requestAnimationFrame = f => setTimeout(() => f(performance.now()), 0); globalThis.cancelAnimationFrame = id => clearTimeout(id);
const el = () => ({style: {}, classList: {toggle() {}, add() {}}, setAttribute() {}, append() {}, addEventListener() {}, remove() {},
  getContext: () => ({drawImage() {}, createRadialGradient: () => ({addColorStop() {}}), createLinearGradient: () => ({addColorStop() {}}), fillRect() {}})});
globalThis.document = {createElement: el, createElementNS: el, addEventListener() {}, removeEventListener() {}, visibilityState: 'visible'};
globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
let fetched = 0;
globalThis.fetch = () => { fetched++; return Promise.reject(new TypeError('offline')); };
const Q = (await import(QPATH)).default; window.SGQuality3D = Q;
const T = await import('./three.mjs');
const V = await import('./viewer3d.mjs');
const host = () => { const h = new EventTarget(); h.clientWidth = 800; h.clientHeight = 600; h.append = () => {}; return h; };
const out = {};
const last = () => T.renderers[T.renderers.length - 1];
// the qualities
let v = new V.Viewer(host(), {quality: 'simple'});
out.simple = [v.quality, last().opts.antialias, last().pr, v.anisotropy];
v = new V.Viewer(host(), {quality: 'web'});
out.web = [v.quality, last().opts.antialias, last().pr];
v = new V.Viewer(host(), {quality: 'hd'});
out.hd = [v.quality, last().pr];
// a driver that draws in software: Simple, unless the player picked
globalThis.GPU_NAME = 'Google SwiftShader';
out.soft = [new V.Viewer(host(), {quality: 'web'}).quality, new V.Showroom(host(), {quality: 'web'}).quality];
Q.choose('web', localStorage);
out.softPicked = new V.Viewer(host(), {quality: 'web'}).quality;
delete mem[Q.KEY]; globalThis.GPU_NAME = '';
// the context lost
const h = host(); let said = [];
h.addEventListener('sg-3d-lost', e => said.push(e.detail.quality));
v = new V.Viewer(h, {quality: 'web'});
const r = last(), before = r.renders;
const ev = new Event('webglcontextlost', {cancelable: true});
r.domElement.dispatchEvent(ev);
v.render();
r.domElement.dispatchEvent(new Event('webglcontextlost', {cancelable: true}));   // once is enough
out.lost = [ev.defaultPrevented, said, v.lost, r.renders - before];
// dispose's own forceContextLoss is not a lost context
const h2 = host(); let said2 = 0; h2.addEventListener('sg-3d-lost', () => said2++);
const v2 = new V.Viewer(h2, {quality: 'web'}); v2.dispose();
out.disposed = [said2, v2.renderer];
// Simple: no game room behind the car; Normal: the room, after the page's guard (edits kept, the load marked)
let guarded = [], over = 0;
V.setBackdrops(() => ({garage: {url: 'https://assets.example/bd/garage.glb', size: 10}}));
V.setGuard(async (kind, q) => { guarded.push([kind, q]); return () => { over++; }; });
const s1 = new V.Showroom(host(), {quality: 'simple'}); s1.vehicle = {root: T.any()}; s1.bdSync();
const s2 = new V.Showroom(host(), {quality: 'web'}); s2.vehicle = {root: T.any()}; s2.bdSync();
out.room = [s1.quality, s1.bd.state, s2.bd.state];
await new Promise(r => setTimeout(r, 600));
out.roomAfter = [s2.bd.state, guarded, over, fetched];
s2.setQuality('simple'); out.toSimple = s2.quality;
// a picture made smaller for Simple, its shape kept
const tex = {image: {width: 2048, height: 1024}};
out.shrink = [V.shrinkTexture(tex, 512), tex.image.width, tex.image.height, tex.needsUpdate, V.shrinkTexture({image: {width: 256, height: 256}}, 512)];
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = (UI / 'viewer3d.js').read_text('utf-8')
        src = src.replace("from 'three';", "from './three.mjs';")
        src = re.sub(r"from 'three/addons/[^']+'", "from './addons.mjs'", src)
        src = src.replace("from './vendor/meshoptimizer/meshopt_decoder_reference.js'", "from './addons.mjs'")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'viewer3d.mjs').write_text(src, 'utf-8')
            (p / 'three.mjs').write_text(THREE_STUB + ''.join(f'export const {n} = any();\n' for n in NAMES), 'utf-8')
            (p / 'addons.mjs').write_text(THREE_STUB.split('export const renderers')[0] + ''.join(f'export const {n} = any();\n' for n in ADDONS), 'utf-8')
            (p / 'quality.cjs').write_text(Q3.read_text('utf-8'), 'utf-8')
            (p / 'test.mjs').write_text(VIEWER_TEST.replace('QPATH', json.dumps('./quality.cjs')), 'utf-8')
            cls.out = node('', cwd=d, path=p / 'test.mjs')

    def test_qualities(self):
        self.assertEqual(self.out['simple'], ['simple', False, 1, 1])      # no smoothing, pixel ratio 1, no anisotropy
        self.assertEqual(self.out['web'], ['web', True, 1.5])
        self.assertEqual(self.out['hd'], ['hd', 2])

    def test_software_driver(self):
        self.assertEqual(self.out['soft'], ['simple', 'simple'])
        self.assertEqual(self.out['softPicked'], 'web')

    def test_context_loss(self):
        prevented, said, lost, drawn = self.out['lost']
        self.assertTrue(prevented)                                        # the page can get it back: no "Aw, Snap"
        self.assertEqual(said, ['web'])                                   # the page told, once
        self.assertTrue(lost)
        self.assertEqual(drawn, 0)                                        # nothing drawn on a lost context
        self.assertEqual(self.out['disposed'], [0, None])

    def test_simple_has_no_room_and_the_room_is_guarded(self):
        self.assertEqual(self.out['room'], ['simple', 'idle', 'loading'])
        state, guarded, over, fetched = self.out['roomAfter']
        self.assertEqual(state, 'failed')                                 # offline here: the plain background stays
        self.assertEqual(guarded, [['backdrop', 'web']])
        self.assertEqual(over, 1)                                         # the mark taken away again
        self.assertEqual(fetched, 1)
        self.assertEqual(self.out['toSimple'], 'simple')

    def test_smaller_pictures(self):
        self.assertEqual(self.out['shrink'], [True, 512, 256, True, False])


# ------------------------------------------------------------------ ui/app.js: the guard, the menu, the fallback
APP_HARNESS = r"""
const mem = {};
globalThis.localStorage = {getItem: k => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }, removeItem: k => { delete mem[k]; }};
globalThis.window = globalThis; globalThis.navigator = {deviceMemory: 8}; globalThis.matchMedia = () => ({matches: false});
const Qm = require(QPATH);
mem[Qm.LOADING] = JSON.stringify({q: 'hd', kind: 'mod-shop', at: 1});     // the page before ended during a High load
window.SGQuality3D = Qm;
globalThis.requestAnimationFrame = f => f();
const esc = s => String(s), T = s => s, order = [];
const dkFlush = () => { order.push(['flush', Qm.LOADING in mem]); return Promise.resolve(); };
const M3D_ERR = {lost: 'The 3D view ran out of memory. Close other programs or browser tabs, then load it again.'};
%s
(async () => {
  const out = {};
  out.start = [m3dQuality(), Qm.why(), m3dWhyNote()];
  out.menu = m3dQualitySel();
  Qm.choose('hd');
  const done = await m3dGuard('mod-shop');
  order.push(['marked', Qm.LOADING in mem]);
  done(); order.push(['drawn', Qm.LOADING in mem]);
  out.order = order;
  out.lost = [m3dLost('hd'), m3dQuality(), m3dLost('simple')];
  console.log(JSON.stringify(out));
})();
"""

DRAFT_HARNESS = r"""
const out = {}, store = {};
globalThis.localStorage = {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); }};
globalThis.addEventListener = () => {}; globalThis.document = {addEventListener: () => {}, visibilityState: 'visible'};
const S = {drafts: {}, stuntKeys: {}, state: null};
const norm = x => JSON.stringify(x && x.money && Object.keys(x.money).length ? x.money : {});
const draftList = d => ({money: d.money});
const editCount = d => Object.keys(d.money).length;
const dirty = s => norm(draftList(S.drafts[s.file])) !== norm(s.applied);
const safely = (w, f) => f(); const renderKeep = () => {};
let server = {ka: {key: 'ka', at: 100, count: 1, draft: {money: {x: 1}}}}, posts = [];
const api = (p, b) => {
  if (b === undefined) return Promise.resolve({drafts: Object.fromEntries(Object.entries(server).filter(([k]) => p.includes(k)))});
  posts.push(JSON.parse(JSON.stringify(b))); return Promise.resolve({ok: true});
};
const tick = () => new Promise(r => setTimeout(r, 0));
%s
(async () => {
  S.state = {slots: [{file: 'A', draftKey: 'ka', applied: null}]};
  S.drafts.A = {money: {}};                                    // the page after a reload: the save as saved
  dkState(S.state); await tick(); await tick(); await tick();
  out.offers = Object.keys(DK.offers);
  dkFlush(false); out.untouched = posts.length;                // the kept draft stays until this save is edited here
  S.drafts.A = {money: {n: 5}};                                // edited while the banner waits (#172)
  dkFlush(false);
  out.kept = posts.map(b => [b.key, b.draft && b.draft.money]);
  out.local = JSON.parse(store['save-garage-drafts']).ka.draft.money;
  out.stillOffered = Object.keys(DK.offers);                   // Keep them still brings back the older ones here
  out.hook = typeof globalThis.SGKeepDrafts;
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(NODE, 'Node.js is not installed')
class ThePage(unittest.TestCase):
    def test_guard_keeps_edits_before_marking_and_falls_back(self):
        code = cut(APP, '  const Q3 = window.SGQuality3D', '  // a pick from a 3D quality menu')
        out = node(APP_HARNESS.replace('QPATH', json.dumps(str(Q3))) % code)
        q, why, note = out['start']
        self.assertEqual((q, why), ('simple', 'crash'))               # the page before didn't come back from High
        self.assertIn('didn’t finish loading last time', note)
        self.assertIn('data-m3q', out['menu'])
        self.assertNotIn('disabled', out['menu'])                     # never disabled, even while a view loads
        self.assertIn('<option value="simple" selected>Simple</option>', out['menu'])
        self.assertIn('<option value="web">Normal</option><option value="hd">High</option>', out['menu'])
        # the edits kept first, then the load marked, then the mark gone once drawn
        self.assertEqual(out['order'], [['flush', False], ['marked', True], ['drawn', False]])
        again, now, floor = out['lost']
        self.assertTrue(again['again'])
        self.assertIn('ran out of memory, so Save Garage switched it to Simple', again['msg'])
        self.assertEqual(now, 'simple')
        self.assertEqual(floor, {'again': False, 'msg': 'The 3D view ran out of memory. Close other programs or browser tabs, then load it again.'})

    def test_edits_made_while_the_banner_waits_are_kept(self):
        code = cut(APP, '  const DRAFT_PARTS = ', '  // the calm banner over the Edit step')
        out = node(DRAFT_HARNESS % code)
        self.assertEqual(out['offers'], ['ka'])
        self.assertEqual(out['untouched'], 0)
        self.assertEqual(out['kept'], [['ka', {'n': 5}]])
        self.assertEqual(out['local'], {'n': 5})
        self.assertEqual(out['stillOffered'], ['ka'])
        self.assertEqual(out['hook'], 'function')                     # the Windows app's call when the page answers again

    def test_wiring(self):
        html = (UI / 'index.html').read_text('utf-8')
        self.assertLess(html.index('src="quality3d.js"'), html.index('src="app.js"'))
        # High never by itself: no defaultTier() pick, no section tier of its own, no auto-load on High
        self.assertNotIn('defaultTier()', APP)
        self.assertNotIn('data-ge-sel="tier"', APP)
        self.assertNotIn('data-gp-sel="tier"', APP)
        self.assertNotIn('data-w3d="quality"', APP)
        auto = cut(APP, '  const gpAuto = ', '\n  // what the editor shows')
        self.assertIn("m3dQuality() !== 'hd'", auto)
        # every 3D load is guarded (edits kept, load marked) and each view handles a lost context
        for fn, guard, lost in (('async function geLoad(', "m3dGuard(tier === 'hd' && !src.hq ? 'studio-hd' : 'mod-shop'", "addEventListener('sg-3d-lost', e => geLost("),
                                ('async function gpLoad(', "m3dGuard('police'", "addEventListener('sg-3d-lost', e => gpLost(")):
            body = cut(APP, fn, '\n  }\n')
            self.assertIn(guard, body)
            self.assertIn(lost, body)
            self.assertLess(body.index(guard), body.index('loadAssembly('))
        self.assertIn("m3dGuard('view'", APP)
        self.assertIn("m3dGuard('wardrobe')", APP)
        self.assertIn("host.addEventListener('sg-3d-lost', e => w3dLost(", APP)
        self.assertIn("m.setGuard?.(m3dGuard)", APP)
        self.assertEqual(APP.count('${m3dQualitySel('), 9)           # Police, two Wardrobe views, View in 3D, Help, Merge Cars, Car Editor Studio (its 3D viewer settings menu in the top bar, both views), Weapon parts' gun, Body sliders' approximate preview
        self.assertIn("['3d-quality', 'The 3D view is slow, or the page reloads when a 3D view opens'", APP)
        js = (UI / 'viewer3d.js').read_text('utf-8')
        self.assertIn("addEventListener('webglcontextlost', this.onLost)", js)
        self.assertIn('e.preventDefault();', cut(js, 'this.onLost = e => {', '};'))
        for f in ('app.js', 'viewer3d.js', 'quality3d.js', 'garage3d.js'):
            subprocess.run([NODE, '--check', str(UI / f)], check=True)

    def test_every_language(self):
        new = ['3D quality', 'Simple', 'Normal', 'High',
               'The 3D view didn’t finish loading last time, so Save Garage switched it to Simple. You can pick another 3D quality here.',
               'The 3D view ran out of memory, so Save Garage switched it to Simple. You can pick another 3D quality here.',
               'The 3D view ran out of memory. Close other programs or browser tabs, then load it again.',
               'The 3D view is slow, or the page reloads when a 3D view opens',
               'They weren’t saved before Save Garage closed or the page reloaded. Keep them to carry on where you left off.']
        for s in new:
            self.assertIn(s, APP)
            self.assertNotIn('—', s)
        files = sorted((UI / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in new + [k for k in d if k.startswith('Pick a lighter 3D quality.') or k.startswith('Save Garage keeps your choice in this browser')]:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
            self.assertEqual(sum(1 for k in d if k.startswith('Pick a lighter 3D quality.') or k.startswith('Save Garage keeps your choice in this browser, and switches')), 2, f.name)


if __name__ == '__main__':
    unittest.main()
