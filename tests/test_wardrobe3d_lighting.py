# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's lighting, backdrops and Photo mode (lane B: ui/wardrobe/lighting.js, photo.js, lighting.css).
The moods are real three.js lights (checked against the vendored three.js in Node: the rig goes into the viewer's
scene, keeps the mood in force before every frame, and leaves the scene as it found it), the contract's names are all
there, extra lights stay in range and at most MAX_LIGHTS, Photo mode opens and closes through the bus, a photo falls
back to viewer.renderTo without a scene, the framing guide and photo sizes add up, the stylesheet keeps to wdx- and
logical properties, and every word shown has all 14 languages."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
NODE = shutil.which('node')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
URL = {n: json.dumps((WD / f'{n}.js').as_uri()) for n in ('lighting', 'photo', 'bus', 'store')}
THREE = json.dumps((ROOT / 'ui' / 'vendor' / 'three' / 'build' / 'three.module.min.js').as_uri())
EM = '—'
# the English the module shows (its DOM text, titles and labels, and what goes through ctx.t)
STRINGS = [
    'Neutral', 'Daylight', 'Sunset', 'Neon night', 'Spotlight', 'Monochrome', 'Overcast', 'Pastel morning', 'Storm light', 'Poolside',
    'Plain', 'Gradient', 'Walk-in wardrobe', 'Transparent', 'Lighting mood', 'Backdrop', 'Extra lights', 'Photo mode',
    'Lighting and backdrop', 'Real lights around the character.', 'Colour',
    'The walk-in wardrobe needs Normal or High 3D quality.', 'The walk-in wardrobe isn’t available here yet.',
    'Loading the walk-in wardrobe…', 'The walk-in wardrobe couldn’t load. The plain backdrop is shown instead.',
    'Light {0}', 'Strength', 'Angle', 'Height', 'Remove light {0}', 'Up to {0}, on top of the mood.',
    'No extra lights yet. A rim light draws the outline, a fill light softens the shadows.', 'Add rim light', 'Add fill light',
    'Photo mode is on.', 'Photo mode is off.', 'Taking your photo…', 'Rendering, {0} done.',
    'The photo couldn’t be made. Try a smaller size or turn Extra quality off.', 'Photo saved, {0} x {1} pixels.', 'Photo saved.',
    'Photo copied.', 'Your browser didn’t allow copying the picture. Use Save again instead.', 'Photo', 'Close Photo mode', 'Shape',
    'Square', 'Portrait', 'Story', 'Wide', 'Size', 'Small, {0} px', 'Large, {0} px', 'Huge, {0} px', 'Framing grid',
    'Transparent background', 'Extra quality',
    'Extra quality adds soft shadows, shading in the creases and smoother edges. It takes a few seconds longer.',
    'Take photo', 'Your last photo', 'Save again', 'Copy',
]


def node(script):
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


# a scene like ui/viewer3d.js's Viewer has (its own studio lights, a floor shadow, the game room), and a renderer stand-in
SETUP = '''
const L = await import(%(lighting)s), THREE = await import(%(three)s);
const Bm = await import(%(bus)s), Sm = await import(%(store)s);
const bus = Bm.create(), store = Sm.create({bus, initial: {who: 'lucia'}});
const scene = new THREE.Scene(), body = new THREE.Mesh(new THREE.BoxGeometry(0.5, 1.8, 0.3));
body.position.y = 0.9; scene.add(body);
const vlights = new THREE.Group(); scene.add(vlights);
const room = new THREE.Group(); room.visible = true; scene.add(room);
scene.background = new THREE.Color(0x0c0806); scene.environmentIntensity = 0.7;
const renderer = {toneMappingExposure: 1, shadowMap: {enabled: true}, capabilities: {maxTextureSize: 4096}, domElement: {style: {filter: ''}}};
const viewer = {lights: vlights, ground: {material: {opacity: 0.32}}, quality: 'hd', root: scene, bd: {kind: 'wardrobe', on: true, root: room, state: 'ready'},
  simple: [], setSimple(s, byUser) { this.simple.push([s, byUser]); }, renders: 0, render() { this.renders++; }};
const events = []; bus.on('*', (n, d) => events.push(n));
let staged = null, three = () => ({THREE, scene, camera: new THREE.PerspectiveCamera(), renderer, viewer});
const ctx = {bus, store, viewer: {setStage(s) { staged = s; }, three: () => three(), renderTo: async (w, h, o) => null}};
''' % {'lighting': URL['lighting'], 'three': THREE, 'bus': URL['bus'], 'store': URL['store']}


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Moods(unittest.TestCase):
    def test_names_and_rigs(self):
        out = node('''const L = await import(%s);
console.log(JSON.stringify({moods: L.MOODS, bds: L.BACKDROPS, aspects: L.ASPECTS, max: L.MAX_LIGHTS, pmax: L.PHOTO_MAX, rigs: L.RIGS, sizes: L.PHOTO_SIZES,
  dirs: [[0, 0], [90, 0], [180, 0], [0, 90], [37, 21]].map(([a, e]) => L.direction(a, e))}));''' % URL['lighting'])
        keys = [k for k, _ in out['moods']]
        self.assertEqual(keys[0], 'neutral', 'the default first')
        self.assertTrue({'neutral', 'daylight', 'sunset', 'neon', 'spotlight', 'mono'} <= set(keys), 'every mood the contract names')
        self.assertTrue({'overcast', 'pastel', 'storm', 'poolside'} <= set(keys))
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual([k for k, _ in out['bds']], ['plain', 'gradient', 'room', 'transparent'])
        self.assertEqual([a[0] for a in out['aspects']], ['1:1', '4:5', '9:16', '16:9'])
        self.assertEqual((out['max'], out['pmax']), (3, 4096))
        self.assertTrue(all(n <= 4096 for n, _ in out['sizes']))
        hexre = re.compile(r'^#[0-9a-f]{6}$')
        for k in keys:
            with self.subTest(k):
                r = out['rigs'][k]
                self.assertGreaterEqual(len(r['lights']), 3, 'a key, a fill and a rim at least')
                for l in r['lights']:
                    self.assertRegex(l['c'], hexre)
                    self.assertTrue(0 <= l['i'] <= 6 and -90 <= l['el'] <= 90 and -180 <= l['az'] <= 180, l)
                self.assertGreater(r['lights'][0]['i'], 0, 'the key is lit')
                # exposure up to 2: Neutral tone mapping (the studio) needs more than ACES
                self.assertTrue(0 <= r['env'] <= 2 and 0.5 <= r['exposure'] <= 2 and 0 <= r['ground'] <= 1)
                self.assertRegex(r['tint'], hexre)
                if r['hemi']:
                    self.assertRegex(r['hemi'][0], hexre); self.assertRegex(r['hemi'][1], hexre)
        self.assertTrue(out['rigs']['mono'].get('mono'))
        for d in out['dirs']:
            self.assertAlmostEqual(sum(x * x for x in d), 1, places=6)
        self.assertAlmostEqual(out['dirs'][0][2], 1, places=6)          # 0 degrees: the camera's side
        self.assertAlmostEqual(out['dirs'][1][0], 1, places=6)
        self.assertAlmostEqual(out['dirs'][3][1], 1, places=6)          # straight overhead

    def test_clean_and_paint(self):
        out = node('''const L = await import(%s);
console.log(JSON.stringify({a: L.cleanLight({colour: 'red', intensity: 99, angle: 540, height: -7}), b: L.cleanLight({colour: '#ABCDEF', intensity: '2.5', angle: -200}),
  s: L.cleanState({mood: 'nope', backdrop: 'room', colour: 'x', lights: [{}, {}, {}, {}, {}]}),
  plain: L.backdropPaint({backdrop: 'plain', colour: '#336699'}), grad: L.backdropPaint({backdrop: 'gradient', colour: '#336699'}),
  mono: L.backdropPaint({backdrop: 'plain', colour: '#ff0000', mood: 'mono'}), room: L.backdropPaint({backdrop: 'room'}), tr: L.backdropPaint({backdrop: 'transparent'}),
  css: ['plain', 'gradient', 'transparent'].map(b => L.cssBackground(L.backdropPaint({backdrop: b, colour: '#336699'}))),
  rl: L.rigLight({colour: '#ffffff', intensity: 10, angle: 90, height: 1}), args: [L.stageArgs({scene: 1}).scene, L.stageArgs({Scene: 1}, 's', 'r', 'c').camera, L.stageArgs('s', 'r', 'c').renderer]}));''' % URL['lighting'])
        self.assertEqual(out['a'], {'colour': '#ffffff', 'intensity': 10, 'angle': 180, 'height': -1})
        self.assertEqual(out['b'], {'colour': '#abcdef', 'intensity': 2.5, 'angle': 160, 'height': 0.3})
        self.assertEqual((out['s']['mood'], out['s']['backdrop'], out['s']['colour'], len(out['s']['lights'])), ('neutral', 'room', '#1b222b', 3))
        self.assertEqual(out['plain'], {'kind': 'solid', 'colour': '#336699'})
        self.assertEqual(out['grad']['kind'], 'radial')
        self.assertNotEqual(out['grad']['inner'], out['grad']['outer'])
        c = out['mono']['colour']
        self.assertTrue(c[1:3] == c[3:5] == c[5:7], 'Monochrome greys the backdrop too')
        self.assertEqual(out['room']['kind'], 'room')
        self.assertEqual(out['tr']['kind'], 'checker')
        self.assertEqual(out['css'][0], '#336699')
        self.assertTrue(out['css'][1].startswith('radial-gradient('))
        self.assertIn('conic-gradient', out['css'][2])
        self.assertEqual(out['rl'], {'c': '#ffffff', 'i': 5, 'az': 90, 'el': 70})
        self.assertEqual(out['args'], [1, 'c', 'r'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Stage(unittest.TestCase):
    def test_rig_in_the_scene_and_back(self):
        out = node(SETUP + '''
const lt = L.create(ctx);
lt.mount(null);                                   // no DOM: hands the stage over, attaches to the viewer's scene
const had = !!staged && typeof staged.apply === 'function';
const grp = scene.getObjectByName('wdx-lighting');
lt.apply('neon');
scene.onBeforeRender(renderer, scene);
const neon = {lights: grp.children.filter(c => c.isLight).map(l => [l.name, '#' + l.color.getHexString(), l.castShadow]), exp: renderer.toneMappingExposure,
  env: scene.environmentIntensity, vl: vlights.visible, ground: viewer.ground.material.opacity, bg: scene.background, room: room.visible,
  key: grp.getObjectByName('wdx-key').position.toArray(), target: grp.getObjectByName('wdx-key').target.position.toArray()};
lt.backdrop('room');
scene.background = new THREE.Color(0x0c0806);
scene.onBeforeRender(renderer, scene);
const inRoom = {room: room.visible, bg: !!scene.background, simple: viewer.simple, env: scene.environmentIntensity};
lt.apply('spotlight'); scene.onBeforeRender(renderer, scene);
const spot = grp.getObjectByName('wdx-key').isSpotLight;
lt.apply('mono');
const filter = renderer.domElement.style.filter;
lt.apply('daylight');
const hemi = !!grp.getObjectByName('wdx-bounce'), unfilter = renderer.domElement.style.filter;
lt.addLight({colour: '#ff0000'}); lt.addLight({});
const extra = grp.children.filter(c => c.name === 'wdx-extra').length;
const renders = viewer.renders;
lt.dispose();
console.log(JSON.stringify({staged: had, unstaged: staged === null, neon, inRoom, spot, filter, unfilter, hemi, extra, renders,
  after: {kids: scene.children.map(c => c.name), vl: vlights.visible, exp: renderer.toneMappingExposure, own: Object.prototype.hasOwnProperty.call(scene, 'onBeforeRender'),
    ground: viewer.ground.material.opacity, env: scene.environmentIntensity, room: room.visible}, events}));''')
        self.assertTrue(out['staged'], 'the viewer gets a stage object')
        self.assertTrue(out['unstaged'], 'and is told when it goes')
        n = out['neon']
        self.assertEqual([x[1] for x in n['lights']], ['#ff3fb4', '#22d3ee', '#8b5cf6'])
        self.assertEqual([x[2] for x in n['lights']], [True, False, False], 'only the key casts the floor shadow')
        self.assertEqual((n['exp'], n['env'], n['vl'], n['ground']), (1, 0.15, False, 0.45))
        self.assertIsNone(n['bg'], 'plain: the canvas is clear and the CSS backdrop shows')
        self.assertFalse(n['room'], 'the game room hides unless it is the backdrop')
        self.assertAlmostEqual(n['target'][1], 0.9, places=3, msg='the lights aim at the character')
        self.assertGreater(n['key'][0], 1, 'neon key from the right')
        self.assertTrue(out['inRoom']['room'] and out['inRoom']['bg'])
        self.assertEqual(out['inRoom']['simple'], [], 'the room was on already: no reload')
        self.assertTrue(out['spot'], 'Spotlight is a real spot light')
        self.assertIn('grayscale(1)', out['filter'])
        self.assertEqual(out['unfilter'], '')
        self.assertTrue(out['hemi'])
        self.assertEqual(out['extra'], 2)
        self.assertGreater(out['renders'], 3, 'every change asks the viewer to draw')
        a = out['after']
        self.assertEqual(a['kids'], ['', '', ''], 'our group leaves the scene')
        self.assertEqual((a['vl'], a['exp'], a['own'], a['ground'], a['env']), (True, 1, False, 0.32, 0.7))
        self.assertTrue(a['room'], 'the room as the viewer had it')
        self.assertIn('light:change', out['events'])

    def test_api(self):
        out = node(SETUP + '''
three = () => null;
let rt = null; ctx.viewer.renderTo = async (w, h, o) => { rt = [w, h, o]; return 'png'; };
const lt = L.create(ctx);
const r = [lt.addLight({}), lt.addLight({}), lt.addLight({}), lt.addLight({}), store.get().lighting.lights.length];
lt.updateLight(1, {intensity: -4, angle: 200});
const l1 = store.get().lighting.lights[1], bad = lt.updateLight(9, {intensity: 1});
lt.removeLight(0);
lt.apply('nope'); lt.backdrop('nope');
const st = store.get().lighting;
lt.apply('sunset'); lt.backdrop('gradient', {colour: '#123456'});
const st2 = store.get().lighting;
await lt.openPhoto(); const on = store.get().ui.photo; lt.closePhoto(); const off = store.get().ui.photo;
const cap = await lt.capture({aspect: '9:16', long: 1080}), rt1 = rt;
await lt.capture({aspect: '16:9', long: 99999});
lt.dispose();
console.log(JSON.stringify({r, l1, bad, n: st.lights.length, mood: st.mood, st2, on, off, cap, rt1, rt2: rt, events}));''')
        self.assertEqual(out['r'], [0, 1, 2, -1, 3])
        self.assertEqual((out['l1']['intensity'], out['l1']['angle']), (0, -160))
        self.assertFalse(out['bad'])
        self.assertEqual((out['n'], out['mood']), (2, 'neutral'))
        self.assertEqual((out['st2']['mood'], out['st2']['backdrop'], out['st2']['colour']), ('sunset', 'gradient', '#123456'))
        self.assertEqual((out['on'], out['off']), (True, False))
        self.assertIn('photo:open', out['events'])
        self.assertIn('photo:close', out['events'])
        self.assertEqual(out['cap'], 'png', 'no scene to draw: the viewer renders the photo')
        self.assertEqual(out['rt1'][:2], [608, 1080])
        self.assertEqual(out['rt2'][:2], [4096, 2304], 'never past PHOTO_MAX')


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Photo(unittest.TestCase):
    def test_maths_and_panel(self):
        out = node('''const P = await import(%s), L = await import(%s);
const fr = [P.frameRect(1000, 500, 4 / 5), P.frameRect(400, 900, 16 / 9), P.frameRect(800, 800, 1, 1)];
const t = P.tiles(2500, 1100, 1024);
const area = t.reduce((s, x) => s + x.w * x.h, 0);
const html = P.panelHtml({aspect: '9:16', long: 4096, grid: true, hq: false, transparent: false}, {ASPECTS: L.ASPECTS, PHOTO_SIZES: L.PHOTO_SIZES, T: (s, ...a) => '<' + s.replace('{0}', a[0]) + '>'});
console.log(JSON.stringify({fr, n: t.length, area, sizes: L.ASPECTS.map(a => P.photoSize(a, 2048)), h: [1, 2, 3, 4].map(i => P.halton(i, 2)),
  name: P.fileName('jason', '9:16', new Date(2026, 0, 2, 3, 4, 5)), odd: P.fileName('../x', '', new Date(2026, 0, 2, 3, 4, 5)), html}));''' % (URL['photo'], URL['lighting']))
        a, b, c = out['fr']
        self.assertAlmostEqual(a['w'] / a['h'], 0.8)
        self.assertAlmostEqual(a['h'], 460)
        self.assertAlmostEqual(a['x'] * 2 + a['w'], 1000)
        self.assertAlmostEqual(b['w'], 368)
        self.assertEqual(c, {'x': 0, 'y': 0, 'w': 800, 'h': 800})
        self.assertEqual((out['n'], out['area']), (6, 2500 * 1100))
        self.assertEqual(out['sizes'], [{'w': 2048, 'h': 2048}, {'w': 1638, 'h': 2048}, {'w': 1152, 'h': 2048}, {'w': 2048, 'h': 1152}])
        self.assertEqual(out['h'], [0.5, 0.25, 0.75, 0.125])
        self.assertEqual(out['name'], 'save-garage-jason-9x16-20260102-030405.png')
        self.assertEqual(out['odd'], 'save-garage-outfit-photo-20260102-030405.png')
        h = out['html']
        self.assertIn('value="9:16" checked', h)
        self.assertIn('<option value="4096" selected><Huge, 4096 px></option>', h, 'the size menu goes through ctx.t')
        self.assertIn('data-wdx-lt-shoot', h)
        self.assertNotIn('data-wdx-lt-hq checked', h)
        for cls in re.findall(r'class="([^"$]*)"', h):
            for c in cls.split():
                self.assertTrue(c.startswith('wdx-') or c in {'btn', 'small', 'quiet', 'primary', 'icon'}, c)

    def test_shoot_needs_a_page(self):
        out = node('''const P = await import(%s); console.log(JSON.stringify({a: await P.shoot({}, {}), b: await P.shoot({THREE: {}, scene: {}, camera: {}, renderer: {}}, {w: 10, h: 10})}));''' % URL['photo'])
        self.assertEqual(out, {'a': None, 'b': None})


class Files(unittest.TestCase):
    def test_css(self):
        css = (WD / 'lighting.css').read_text('utf-8')
        self.assertNotIn(EM, css)
        body = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
        for sel in re.findall(r'(?m)^([^@{}\n][^{}]*)\{', body):
            for part in sel.split(','):
                part = part.strip()
                if part and not part[0].isdigit() and part not in ('from', 'to'):
                    self.assertTrue(part.startswith('.wdx') or part.startswith('[dir="rtl"] .wdx'), part)
        self.assertNotRegex(body, r'(?<![-\w])(margin|padding|border)-(left|right)\s*:|(?<![-\w])(left|right)\s*:|text-align:\s*(left|right)', 'logical properties only')
        self.assertIn('prefers-reduced-motion', css)

    def test_sources(self):
        for f in ('lighting.js', 'photo.js'):
            src = (WD / f).read_text('utf-8')
            with self.subTest(f):
                self.assertTrue(src.startswith('// Save Garage - Copyright (C) 2026 NotHGM'))
                self.assertNotIn(EM, src)
                self.assertNotRegex(src, r'(?m)^\s*import\s')
                self.assertNotRegex(src, r'\bnew\s+(Shared)?Worker\b|serviceWorker|WebAssembly|\beval\s*\(|new\s+Function\b|localStorage|sessionStorage')
                self.assertNotRegex(src, r'data-act\b')
        self.assertIn("import(`./photo.js${query()}`)", (WD / 'lighting.js').read_text('utf-8'), 'photo.js with the version query')

    def test_every_word_in_every_language(self):
        src = (WD / 'lighting.js').read_text('utf-8') + (WD / 'photo.js').read_text('utf-8')
        for s in STRINGS:
            probe = s.split('{0}')[0].rstrip(', ') or s
            self.assertIn(probe[:20], src, s)
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            if code == 'en':
                continue
            for s in STRINGS:
                with self.subTest(lang=code, s=s):
                    self.assertIn(s, d)
                    self.assertNotIn(EM, d[s])
                    for n in ('{0}', '{1}'):
                        self.assertEqual(n in s, n in d[s])


if __name__ == '__main__':
    unittest.main()
