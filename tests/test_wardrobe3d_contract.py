# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's foundation (ui/wardrobe/CONTRACT.md, contract 1): the modules the nine lanes build exist and export
the API the contract's machine-readable block names (checked by importing them in Node and creating each one), the
shared bus and store work (undo and redo per character, the session draft), the modules keep to the page's rules (no
imports between them, no workers, no WebAssembly, no eval, wdx- classes, no em dashes), and ui/app.js has the one hook:
"Try the new Wardrobe (preview)", off by default, which mounts ui/wardrobe/index.js in the Outfit editor's place, with
its words in all 14 languages."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CONTRACT_MD = (WD / 'CONTRACT.md').read_text('utf-8')
CONTRACT = json.loads(re.search(r'## 14\. Machine-readable API.*?```json\n(.*?)\n```', CONTRACT_MD, re.S).group(1))
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
EM = '—'


def node(script):
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


class Files(unittest.TestCase):
    def test_every_module_exists(self):
        for name in CONTRACT['modules']:
            self.assertTrue((WD / f'{name}.js').is_file(), name)
        self.assertTrue((WD / 'shell.css').is_file())
        self.assertEqual(CONTRACT['contract'], 1)
        self.assertEqual(CONTRACT['prefix'], 'wdx-')

    def test_page_rules(self):
        for f in sorted(WD.glob('*.js')):
            src = f.read_text('utf-8')
            with self.subTest(f.name):
                self.assertTrue(src.startswith('// Save Garage - Copyright (C) 2026 NotHGM'), 'licence line')
                self.assertNotRegex(src, r'(?m)^\s*import\s', 'no static imports: modules reach each other through ctx')
                self.assertNotRegex(src, r'\bnew\s+(Shared)?Worker\b|serviceWorker|WebAssembly|\beval\s*\(|new\s+Function\b')
                self.assertNotIn(EM, src)
                for cls in re.findall(r'class="([^"$]*)"', src):
                    for c in cls.split():
                        self.assertTrue(c.startswith('wdx-') or c in {'btn', 'small', 'quiet', 'primary', 'vh', 'icon', 'toggle'}, (f.name, c))
        self.assertNotIn(EM, CONTRACT_MD)
        self.assertNotIn(EM, (WD / 'shell.css').read_text('utf-8'))

    def test_contract_names_the_lanes(self):
        lanes = {m['lane'] for m in CONTRACT['modules'].values()}
        self.assertEqual(lanes, set('ABCDEFGH'))
        for lane in 'ABCDEFGHI':
            self.assertIn(f'| {lane}. ', CONTRACT_MD)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Api(unittest.TestCase):
    def test_exports_and_instances(self):
        """each module imports in Node with no DOM, exports what the contract names, and create(ctx) answers an instance
        with every method the contract names"""
        mods = {n: (WD / f'{n}.js').as_uri() for n in CONTRACT['modules']}
        out = node('''
const mods = %s, order = ['bus', 'store', 'data', 'viewer', 'lighting', 'builder', 'browse', 'looks', 'share'];
const res = {}, ctx = {host: {}, t: s => s, esc: s => s, css() {}, region() { return null; }, announce() {}, prefs: {get: (k, d) => d, set() {}}};
for (const [n, url] of Object.entries(mods)) {
  const m = await import(url);
  res[n] = {exports: Object.keys(m).sort(), instance: []};
}
for (const n of order) {
  const m = await import(mods[n]);
  const inst = n === 'store' ? m.create({bus: ctx.bus, session: null}) : m.create(ctx);
  ctx[n] = inst;
  res[n].instance = Object.keys(inst).filter(k => typeof inst[k] === 'function').sort();
  res[n].lane = m.LANE; res[n].name = m.NAME;
}
console.log(JSON.stringify(res));''' % json.dumps(mods))
        for name, spec in CONTRACT['modules'].items():
            with self.subTest(name):
                missing = set(spec['exports']) - set(out[name]['exports'])
                self.assertFalse(missing, f'{name} lacks exports {missing}')
                if name != 'index':
                    self.assertEqual(out[name]['lane'], spec['lane'])
                    self.assertEqual(out[name]['name'], name)
                    missing = set(spec['instance']) - set(out[name]['instance'])
                    self.assertFalse(missing, f'{name} instance lacks {missing}')

    def test_constants_agree(self):
        out = node('''
const I = await import(%s), B = await import(%s), S = await import(%s), V = await import(%s);
console.log(JSON.stringify({modules: I.MODULES, regions: I.REGIONS, prefix: I.PREFIX, version: I.CONTRACT_VERSION,
  events: Object.keys(B.EVENTS), cams: [S.CAMERAS, V.CAMERAS], budgets: I.BUDGETS}));''' % tuple(json.dumps((WD / f).as_uri()) for f in ('index.js', 'bus.js', 'store.js', 'viewer.js')))
        self.assertEqual(out['version'], CONTRACT['contract'])
        self.assertEqual(out['prefix'], CONTRACT['prefix'])
        self.assertEqual(sorted(out['modules']), sorted(n for n in CONTRACT['modules'] if n != 'index'))
        self.assertEqual(sorted(out['events']), sorted(CONTRACT['events']))
        self.assertEqual(out['cams'][0], out['cams'][1])
        self.assertEqual(set(out['regions']), {'bar', 'looks', 'stage', 'browse', 'wearing', 'footer', 'overlay', 'live'})
        self.assertEqual(out['budgets']['drawCalls'], 150)
        self.assertEqual(out['budgets']['frameMs'], {'desktop': 16.7, 'phone': 33})

    def test_bus_and_store(self):
        out = node('''
const B = await import(%s), S = await import(%s), Bu = await import(%s);
const bus = B.create(), seen = [], mem = new Map();
const session = {getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v))};
bus.on('outfit:change', d => seen.push([d.who, d.outfit.pieces.map(p => p.id), d.canUndo, d.canRedo]));
bus.on('boom', () => { throw new Error('a lane bug'); });
let after = 0; bus.on('boom', () => after++);
const quiet = console.error; console.error = () => {}; bus.emit('boom'); console.error = quiet;
const store = S.create({bus, session, initial: {who: 'lucia', file: 'SAVE1'}});
const ctx = {bus, store, host: {}};
const builder = Bu.create(ctx);
builder.apply({type: 'wear', id: '0008a1ae'});
builder.apply({type: 'wear', id: '11111111'});
builder.apply({type: 'wear', id: 'nothex'});
builder.apply({type: 'wear', id: '22222222', who: 'jason'});
const a = store.outfit('lucia').pieces.map(p => p.id);
builder.undo();
const b = store.outfit('lucia').pieces.map(p => p.id), jason = store.outfit('jason').pieces.map(p => p.id);
builder.redo(); builder.undo();
const saved = JSON.parse(mem.get('sg-wdx-draft:SAVE1'));
const again = S.create({session, initial: {file: 'SAVE1'}});
const restored = again.restore();
console.log(JSON.stringify({after, a, b, jason, hist: store.history('lucia'), canRedo: store.canRedo('lucia'), seen: seen.length,
  saved: saved.outfits.lucia.pieces.length, restored, again: again.outfit('lucia').pieces.map(p => p.id), againUndo: again.canUndo('lucia'),
  target: builder.target('lucia'), demo: await builder.stage('lucia'), set: store.set({outfits: {}}).outfits.lucia.pieces.length}));
''' % tuple(json.dumps((WD / f).as_uri()) for f in ('bus.js', 'store.js', 'builder.js')))
        self.assertEqual(out['after'], 1, 'one throwing handler does not stop the others')
        self.assertEqual(out['a'], ['0008a1ae', '11111111'])
        self.assertEqual(out['b'], ['0008a1ae'])
        self.assertEqual(out['jason'], ['22222222'], 'each character has its own draft')
        self.assertEqual(out['hist'], {'undo': ['Put on'], 'redo': ['Put on']})
        self.assertTrue(out['canRedo'])
        self.assertEqual(out['seen'], 6)
        self.assertEqual(out['saved'], 1)
        self.assertTrue(out['restored'])
        self.assertEqual(out['again'], ['0008a1ae'])
        self.assertTrue(out['againUndo'], 'the undo history survives a reload')
        self.assertEqual(out['target'], {'kits': [], 'label': '00000000', 'flag': 0})
        self.assertEqual(out['demo'], {'ok': False, 'code': 'no_engine'})
        self.assertEqual(out['set'], 1, 'set() never replaces the outfits (only commit does)')


class PreviewSwitch(unittest.TestCase):
    def test_hook_in_app(self):
        self.assertIn("const NW3_KEY = 'sg-wdx-preview';", APP)
        self.assertEqual(CONTRACT['previewKey'], 'sg-wdx-preview')
        self.assertIn("import('./wardrobe/index.js' + m3dVer())", APP)
        self.assertIn('m.mount(root, nw3Host())', APP)
        self.assertIn("${nw3Switch()}${nw3On() ? nw3Html() : oeMain(s, who)}", APP)
        self.assertIn('    nw3Mount();', cut(APP, '  function renderMain() {', '\n  }\n'))
        self.assertIn('if (el.dataset.wdxPreview !== undefined) {', APP)
        self.assertIn('Try the new Wardrobe (preview)', APP)
        # One shell hook mounts the new Wardrobe: only index.js. Since 1.64.0 (slideranim-164) the editor's Body sliders
        # 3D preview also shares lane A's two pure animation leaves - the idle (viewer-idle.js) and the standing poses
        # (viewer-stances.js), both THREE-injected, no DOM, Node-tested - so the preview breathes like the Wardrobe over
        # the same viewer3d Viewer. Since 1.66.0 (npcclothesoe-166) the classic Outfit editor also lazily imports lane
        # D's NPC-clothes catalogue (browse-other.js) to mount the same "NPC clothes" grid inside the classic picker;
        # it is the same module the new Wardrobe uses, driven through a small adapter. Nothing else of the wardrobe is
        # reached from app.js.
        self.assertEqual(APP.count("import('./wardrobe/index.js'"), 1, 'one shell hook (index.js)')
        self.assertEqual(APP.count("import('./wardrobe/browse-other.js'"), 1, 'one classic-editor hook (browse-other.js)')
        self.assertEqual(sorted(set(re.findall(r"import\('\./wardrobe/([\w.-]+?)'", APP))),
                         ['browse-other.js', 'index.js', 'viewer-idle.js', 'viewer-stances.js'],
                         'app.js reaches the wardrobe through the shell hook, the classic NPC-clothes hook and the two shared animation leaves')

    def test_host_bridge_has_the_contract_members(self):
        body = cut(APP, '  function nw3Host() {', '\n  }\n')
        for k in CONTRACT['host']:
            self.assertRegex(body, r'[{\s,]%s[:,]' % re.escape(k), k)

    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_off_by_default(self):
        code = cut(APP, "  const NW3_KEY = 'sg-wdx-preview';", '  const nw3Switch = ')
        out = node('''
const mem = new Map(); globalThis.localStorage = {getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v))};
const make = () => new Function(%s + '; return {nw3On, nw3Set, NW3};')();
const a = make(); const fresh = a.nw3On();
a.nw3Set(true); const stored = mem.get('sg-wdx-preview');
const b = make(); const later = b.nw3On();
b.nw3Set(false); const c = make();
mem.set('sg-wdx-preview', 'yes'); const d = make();
globalThis.localStorage = {getItem() { throw new Error('storage off'); }, setItem() { throw new Error('storage off'); }};
const e = make();
console.log(JSON.stringify({fresh, stored, later, off: c.nw3On(), junk: d.nw3On(), blocked: e.nw3On()}));''' % json.dumps(code))
        self.assertEqual(out, {'fresh': False, 'stored': '1', 'later': True, 'off': False, 'junk': False, 'blocked': False})

    def test_declutter_skips_the_editor(self):
        self.assertIn(".wdx-root", cut(APP, '  const CLAMP_SKIP = ', '\n'))
        self.assertIn(".wdx-root", cut(APP, '  function foldWarnings() {', '\n    if (list.length'))


class Translations(unittest.TestCase):
    def test_all_languages(self):
        self.assertEqual(len(LANGS), 15)
        for text in CONTRACT['strings']:
            self.assertTrue(text in APP or any(text in f.read_text('utf-8') for f in WD.glob('*.js')), text)
            for code, d in LANGS.items():
                with self.subTest(code=code, text=text[:30]):
                    self.assertTrue(d.get(text), 'missing')
                    self.assertNotIn(EM, d[text])


if __name__ == '__main__':
    unittest.main()
