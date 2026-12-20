# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Weapon parts' View in 3D (1.57.0): the picked gun from the Save Garage 3D assets with the attachments fitted to it in
the save and the ones picked on the page, kept in step with every pick.

Checked here: ui/guns3d.js reads the manifest's new "weapons" section (format save-garage-weapons/1; files only under
weapons/ and hd/weapons/ of the assets address, null without the section), builds a gun one part per slot (factory
mods, then the save's fitted mods, then the page's picks, a later one replacing an earlier one of its slot; a slot with
none shows its default piece; a mod with no model is listed as missing; the high-detail tier its hd files) and works
out an attachment swap (only the changed piece loads); viewer3d.js setPieces (three.js stubbed) keeps the pieces that
stay, loads only the new ones and leaves the gun as it was when a load fails; the 1.56.0 page (git tag v1.56.0) reads a
manifest with a weapons section exactly as it reads one without (its garage3d.js readGarage, and its app.js never
names the section), so only this version shows the button; and the page's wiring and its strings in all 14 languages."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_viewer3d_quality_172 import ADDONS, NAMES, THREE_STUB  # noqa: E402  (the three.js stub)

NODE = shutil.which('node')
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
GUN, GUN2 = '63701876', '12345678'            # Duke 1922 (weaponspec_pistol_service_default), a second gun on one model
MH = '64ba7c70'                               # w_pi_duke_01
SL_MAG, SL_MUZ, SL_FOL, SL_GRIP, SL_SF, SL_SR = 'da748070', '3af92b85', 'eb920a0a', '6fad1258', '3174ea58', 'e3b008eb'
SIGHT2 = 'e5c06049'                           # the improved sights: a front and a rear sight, in two slots
MAG1, MAG2, MUZ1, SUP1, GRIP1, GRIP2 = '08ac41c7', '6f27ddd5', '40fa16b8', '91f589df', '9b92b564', '8cff983e'
P = lambda k: {'name': 'w_' + k, 'file': 'weapons/%s/%s.glb' % (MH, k), 'bytes': 100, 'triangles': 10,
               'hd': {'file': 'hd/weapons/%s/p_%s.glb' % (MH, k), 'bytes': 1000, 'triangles': 40}}
SAMPLE = {
    'format': 'save-garage-web3d/1',
    'vehicles': {},
    'weapons': {
        'format': 'save-garage-weapons/1', 'tiers': {'web': 'w', 'hd': 'h'},
        'models': {'w_pi_duke_01': {
            'model': 'w_pi_duke_01', 'model_hash': MH,
            'pieces': {'3e136cb5': P('3e136cb5'), '4adf86b1': P('4adf86b1'), '01392598': P('01392598'), '2c3bb2e8': P('2c3bb2e8'),
                       '21e02dbb': P('21e02dbb'), '87cf91c9': P('87cf91c9'), '1e9caa3d': P('1e9caa3d'), '6e852498': P('6e852498'),
                       'aaaaaaaa': {'name': 'evil', 'file': '../../x.glb', 'bytes': 1},
                       'bbbbbbbb': {'name': 'elsewhere', 'file': 'garage/%s/x.glb' % MH, 'bytes': 1}},
            'slots': {SL_MAG: {'default': ['3e136cb5'], 'mods': {MAG1: ['3e136cb5'], MAG2: ['4adf86b1']}},
                      SL_MUZ: {'default': ['01392598'], 'mods': {MUZ1: ['01392598'], SUP1: ['2c3bb2e8'], 'cccccccc': ['aaaaaaaa']}},
                      SL_FOL: {'default': ['21e02dbb'], 'mods': {}},
                      SL_SF: {'default': [], 'mods': {SIGHT2: ['1e9caa3d']}},
                      SL_SR: {'default': [], 'mods': {SIGHT2: ['6e852498']}},
                      # one grip model in two finishes: two mods, one piece
                      SL_GRIP: {'default': ['87cf91c9'], 'mods': {GRIP1: ['87cf91c9'], GRIP2: ['87cf91c9']}}}}},
        'guns': {GUN: {'model': 'w_pi_duke_01', 'kit': '3ca840bd', 'factory': [MAG1, GRIP1]},
                 # a gun whose kit fits another barrel: its own copy of the suppressor (it hangs on the barrel's bones);
                 # a copy of a piece the model hasn't got, or outside the model's folder, is never read
                 GUN2: {'model': 'w_pi_duke_01', 'kit': None, 'factory': [],
                        'pieces': {'2c3bb2e8': {'file': 'weapons/%s/%s/2c3bb2e8.glb' % (MH, GUN2), 'bytes': 7,
                                                'hd': {'file': 'hd/weapons/%s/%s/p_2c3bb2e8.glb' % (MH, GUN2), 'bytes': 70}},
                                   'dddddddd': {'file': 'weapons/%s/%s/dddddddd.glb' % (MH, GUN2), 'bytes': 7},
                                   '01392598': {'file': 'garage/x/01392598.glb', 'bytes': 7}}},
                 'deadbeef': {'model': 'w_nope_01', 'factory': []}}}}


def run_node(body):
    src = (UI / 'guns3d.js').as_uri()
    script = ("const G = await import(%s);\nconst M = %s;\nconst base = 'https://a.example/w/';\nconst W = G.readWeapons(M, base);\n"
              "const urls = a => a.files.map(f => f.src.url.replace(base, ''));\n%s") % (json.dumps(src), json.dumps(SAMPLE), body)
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Assembly(unittest.TestCase):
    def test_read(self):
        out = run_node("""const g = W.guns['%s'];
console.log(JSON.stringify({guns: Object.keys(W.guns).sort(), pieces: Object.keys(g.pieces).sort(), muz: g.slots['%s'].mods,
  modSlot: g.modSlot, none: G.readWeapons({format: 'save-garage-web3d/1'}, base), other: G.readWeapons({weapons: {format: 'x/2', models: {}, guns: {}}}, base),
  hd: g.pieces['2c3bb2e8'].hd.url.replace(base, '')}));""" % (GUN, SL_MUZ))
        self.assertEqual(out['guns'], sorted([GUN, GUN2]))                       # a gun of a model not in the section: out
        self.assertNotIn('aaaaaaaa', out['pieces'])                              # a file outside weapons/: never read
        self.assertNotIn('bbbbbbbb', out['pieces'])
        self.assertEqual(out['muz'], {MUZ1: ['01392598'], SUP1: ['2c3bb2e8']})   # a mod whose piece was refused: out
        self.assertEqual(out['modSlot'][SUP1], [SL_MUZ])
        self.assertIsNone(out['none'])                                           # an assets copy without the section
        self.assertIsNone(out['other'])
        self.assertEqual(out['hd'], 'hd/weapons/%s/p_2c3bb2e8.glb' % MH)

    def test_factory_build(self):
        out = run_node("""const a = G.build(W, '%s');
console.log(JSON.stringify({urls: urls(a), mods: a.mods, missing: a.missing, bytes: a.bytes, none: G.build(W, 'ffffffff')}));""" % GUN)
        self.assertEqual(sorted(out['urls']), sorted('weapons/%s/%s.glb' % (MH, k) for k in ('3e136cb5', '01392598', '21e02dbb', '87cf91c9')))
        self.assertEqual(out['mods'], {SL_MAG: MAG1, SL_GRIP: GRIP1})            # the standard kit's mods
        self.assertEqual(out['missing'], [])
        self.assertEqual(out['bytes'], 400)
        self.assertIsNone(out['none'])

    def test_fitted_then_picked_one_per_slot(self):
        out = run_node("""const a = G.build(W, '%s', 'web', {fitted: ['%s', '%s'], picks: ['%s']});
const b = G.build(W, '%s', 'web', {fitted: ['%s'], picks: ['%s', '%s']});
console.log(JSON.stringify({a: urls(a), am: a.mods, b: b.mods, bmiss: b.missing}));""" % (GUN, MAG2, MUZ1, SUP1, GUN, MAG2, MAG1, 'eeeeeeee'))
        self.assertIn('weapons/%s/4adf86b1.glb' % MH, out['a'])                  # the save's mag replaces the factory one
        self.assertIn('weapons/%s/2c3bb2e8.glb' % MH, out['a'])                  # the picked suppressor replaces the fitted muzzle
        self.assertNotIn('weapons/%s/01392598.glb' % MH, out['a'])
        self.assertNotIn('weapons/%s/3e136cb5.glb' % MH, out['a'])
        self.assertEqual(out['am'][SL_MUZ], SUP1)
        self.assertEqual(out['b'][SL_MAG], MAG1)                                 # a pick of the factory mag puts it back
        self.assertEqual(out['bmiss'], ['eeeeeeee'])                             # a part with no model: listed, gun shown

    def test_shared_piece_once_and_hd(self):
        out = run_node("""const a = G.build(W, '%s', 'hd', {picks: ['%s']});
console.log(JSON.stringify({urls: urls(a), tier: a.tier}));""" % (GUN, GRIP2))
        self.assertEqual(out['tier'], 'hd')
        self.assertEqual(len(out['urls']), len(set(out['urls'])))
        self.assertIn('hd/weapons/%s/p_87cf91c9.glb' % MH, out['urls'])
        self.assertTrue(all(u.startswith('hd/weapons/') for u in out['urls']))

    def test_a_mod_in_two_slots(self):
        out = run_node("const a = G.build(W, '%s', 'web', {picks: ['%s']});\n"
                       "console.log(JSON.stringify({urls: urls(a), mods: a.mods, slots: W.guns['%s'].modSlot['%s']}));" % (GUN, SIGHT2, GUN, SIGHT2))
        self.assertEqual(out['slots'], [SL_SF, SL_SR])
        self.assertIn('weapons/%s/1e9caa3d.glb' % MH, out['urls'])
        self.assertIn('weapons/%s/6e852498.glb' % MH, out['urls'])
        self.assertEqual((out['mods'][SL_SF], out['mods'][SL_SR]), (SIGHT2, SIGHT2))

    def test_a_guns_own_pieces(self):
        out = run_node("const a = G.build(W, '%s', 'web', {picks: ['%s']}), b = G.build(W, '%s', 'hd', {picks: ['%s']}), c = G.build(W, '%s', 'web', {picks: ['%s']});\n"
                       "console.log(JSON.stringify({a: urls(a), b: urls(b), c: urls(c), d: urls(G.build(W, '%s')), keys: Object.keys(W.guns['%s'].pieces).sort()}));"
                       % (GUN2, SUP1, GUN2, SUP1, GUN, SUP1, GUN2, GUN2))
        self.assertIn('weapons/%s/%s/2c3bb2e8.glb' % (MH, GUN2), out['a'])
        self.assertIn('hd/weapons/%s/%s/p_2c3bb2e8.glb' % (MH, GUN2), out['b'])
        self.assertIn('weapons/%s/2c3bb2e8.glb' % MH, out['c'])                   # the other gun keeps the model's
        self.assertNotIn('dddddddd', out['keys'])
        self.assertIn('weapons/%s/01392598.glb' % MH, out['d'])                   # a copy outside the folder: the model's

    def test_attachment_swap(self):
        out = run_node("""const a = G.build(W, '%s'), b = G.build(W, '%s', 'web', {picks: ['%s']}), c = G.build(W, '%s', 'web', {picks: ['%s']});
const s = G.swap(a, b), back = G.swap(b, a), same = G.swap(a, a), first = G.swap(null, a), q = G.swap(a, G.build(W, '%s', 'hd'));
console.log(JSON.stringify({add: s.add.map(f => f.key), remove: s.remove, keep: s.keep.sort(), back: [back.add.map(f => f.key), back.remove],
  same: [same.add.length, same.remove.length], first: first.add.length, hd: [q.add.length, q.remove.length], c: G.swap(a, c).add.map(f => f.key)}));""" % (GUN, GUN, SUP1, GUN, GRIP2, GUN))
        self.assertEqual(out['add'], ['2c3bb2e8'])                               # the suppressor in
        self.assertEqual(out['remove'], ['01392598'])                            # the muzzle out
        self.assertEqual(out['keep'], sorted(['3e136cb5', '21e02dbb', '87cf91c9']))
        self.assertEqual(out['back'], [['01392598'], ['2c3bb2e8']])
        self.assertEqual(out['same'], [0, 0])
        self.assertEqual(out['first'], 4)
        self.assertEqual(out['hd'], [4, 4])                                      # another tier: every file again
        self.assertEqual(out['c'], [])                                           # a grip in another finish: same model


VIEWER_TEST = r"""
globalThis.window = globalThis; globalThis.devicePixelRatio = 1;
globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};
globalThis.matchMedia = () => ({matches: false});
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
globalThis.requestAnimationFrame = f => setTimeout(() => f(performance.now()), 0); globalThis.cancelAnimationFrame = id => clearTimeout(id);
const el = () => ({style: {}, classList: {toggle() {}, add() {}}, setAttribute() {}, append() {}, addEventListener() {}, remove() {},
  getContext: () => ({drawImage() {}, createRadialGradient: () => ({addColorStop() {}}), createLinearGradient: () => ({addColorStop() {}}), fillRect() {}})});
globalThis.document = {createElement: el, createElementNS: el, addEventListener() {}, removeEventListener() {}, visibilityState: 'visible'};
globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
globalThis.fetch = () => Promise.reject(new TypeError('offline'));
const G = await import(GPATH);
const V = await import('./viewer3d.mjs');
const host = () => { const h = new EventTarget(); h.clientWidth = 800; h.clientHeight = 600; h.append = () => {}; return h; };
const v = new V.Viewer(host(), {quality: 'web'});
const kids = [];
v.root = {children: kids, add(o) { o.parent = this; kids.push(o); }, remove(o) { kids.splice(kids.indexOf(o), 1); o.parent = null; }};
let opened = [], disposed = 0, framed = 0, fail = '';
v.frame = () => { framed++; };
v.openKept = async src => { opened.push(src.url); if (fail && src.url.includes(fail)) throw Object.assign(new Error('x'), {code: 'offline'});
  return {userData: {}, parent: null, traverse(f) { disposed++; } }; };
const W = G.readWeapons(M, 'https://a.example/w/');
const out = {};
await v.setPieces(G.build(W, GUN).files);
out.first = [opened.length, kids.length, framed];
opened = [];
await v.setPieces(G.build(W, GUN, 'web', {picks: [SUP]}).files);
out.swap = [opened.map(u => u.split('/').pop()), kids.length, framed, [...v.pieces.keys()].sort()];
opened = []; fail = '01392598';
try { await v.setPieces(G.build(W, GUN).files); out.failed = 'no'; } catch (e) { out.failed = e.code; }
out.after = [[...v.pieces.keys()].sort(), kids.length];
fail = '';
v.clear();
out.cleared = v.pieces.size;
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(NODE, 'Node.js is not installed')
class ViewerSwap(unittest.TestCase):
    """viewer3d.js setPieces with three.js stubbed: the first build loads every piece and is framed; a swap loads only
    the new piece and takes off the old one; a failed load leaves the gun as it was."""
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
            test = VIEWER_TEST.replace('GPATH', json.dumps((UI / 'guns3d.js').as_uri()))
            head = 'const M = %s, GUN = %s, SUP = %s;\n' % (json.dumps(SAMPLE), json.dumps(GUN), json.dumps(SUP1))
            (p / 'test.mjs').write_text(head + test, 'utf-8')
            r = subprocess.run([NODE, str(p / 'test.mjs')], capture_output=True, text=True, encoding='utf-8', timeout=60, cwd=d)
            if r.returncode:
                raise AssertionError(r.stderr or r.stdout)
            cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_first_build(self):
        self.assertEqual(self.out['first'], [4, 4, 1])

    def test_swap_loads_one(self):
        loaded, n, framed, keys = self.out['swap']
        self.assertEqual(loaded, ['2c3bb2e8.glb'])
        self.assertEqual(n, 4)
        self.assertEqual(framed, 1)                       # the camera stays where the player put it
        self.assertIn('2c3bb2e8', keys)
        self.assertNotIn('01392598', keys)

    def test_failed_load_keeps_the_gun(self):
        self.assertEqual(self.out['failed'], 'offline')
        self.assertIn('2c3bb2e8', self.out['after'][0])
        self.assertEqual(self.out['after'][1], 4)
        self.assertEqual(self.out['cleared'], 0)


def git_show(path):
    r = subprocess.run(['git', 'show', 'v1.56.0:' + path], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.stdout if r.returncode == 0 else None


class OlderPage(unittest.TestCase):
    """The 1.56.0 page and a manifest with the weapons section: nothing it reads changes."""
    @classmethod
    def setUpClass(cls):
        cls.app = git_show('ui/app.js')
        cls.g3d = git_show('ui/garage3d.js')
        cls.v3d = git_show('ui/viewer3d.js')
        if cls.app is None:
            raise unittest.SkipTest('the v1.56.0 tag is not in this clone')

    def test_never_names_the_section(self):
        for name, js in (('garage3d.js', self.g3d), ('viewer3d.js', self.v3d)):
            self.assertNotIn('weapons', js, name)
        # its manifest reader (m3dManifest) never names it, and takes named keys only, never every key of the manifest;
        # nothing else of the page reads the manifest's weapons (its .weapons are the art list, the save's and the catalogue's)
        block = self.app[self.app.index('async function m3dManifest(base)'):self.app.index('// the 3D quality (ui/quality3d.js')]
        self.assertNotIn('weapons', block)
        self.assertIsNone(re.search(r'(manifest|models3d|\bj)\??\.weapons', self.app))
        self.assertNotRegex(block, r'Object\.(keys|entries|values)\(j\)')
        self.assertNotRegex(block, r'for \(const \w+ in j\)')

    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_readgarage_the_same(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'garage3d156.mjs'
            p.write_text(self.g3d, 'utf-8')
            veh = {'36f2d2cf': {'body': [{'file': 'garage/36f2d2cf/body.glb', 'bytes': 10}], 'pieces': {},
                                'configurations': {'0': {'parts': [], 'pieces': [], 'colour_rgb': '#5b5a5c'}}}}
            a = {'format': 'save-garage-web3d/1', 'vehicles': veh}
            b = dict(SAMPLE, vehicles=veh)
            script = ("const G = await import(%s);\nconst base = 'https://a.example/w/';\n"
                      "console.log(JSON.stringify([G.readGarage(%s, base), G.readGarage(%s, base)]));") % (json.dumps(p.as_uri()), json.dumps(a), json.dumps(b))
            r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            x, y = json.loads(r.stdout)
            self.assertEqual(x, y)
            self.assertIn('36f2d2cf', x)


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (UI / 'app.js').read_text('utf-8')

    def test_reads_the_section(self):
        self.assertIn("out.weapons = gn.readWeapons(j, base); GN3_SYNC ||= gn;", self.app)
        self.assertIn("import('./guns3d.js' + m3dVer())", self.app)

    def test_button_only_with_a_model(self):
        self.assertIn("const gn3Has = gun => !!(gun && S.models3d?.manifest?.weapons?.guns?.[gun]);", self.app)
        self.assertIn("const gn3Button = gun => !gn3Has(gun) ? '' :", self.app)
        self.assertIn('${gn3Button(W.gun)}', self.app)
        self.assertIn("if (a === 'wd-gn3d') {", self.app)

    def test_kept_in_step(self):
        self.assertIn('gn3dMount();                                 // Weapon parts\' gun in 3D', self.app)
        self.assertIn('gn3dMount();                               // the gun in 3D with the parts picked now', self.app)
        self.assertIn('GN3_SYNC.build(W, gun,', self.app)
        self.assertIn('await GN.viewer.setPieces(want.asm?.files || [], {signal: ctl.signal});', self.app)
        self.assertIn('if (GN.viewer) { GN.ctl?.abort(); GN.viewer.dispose();', self.app)    # a quality pick

    def test_syntax(self):
        if not NODE:
            self.skipTest('Node.js is not installed')
        for f in ('app.js', 'guns3d.js', 'viewer3d.js'):
            r = subprocess.run([NODE, '--check', str(UI / f)], capture_output=True, text=True, encoding='utf-8', errors='replace')
            self.assertEqual(r.returncode, 0, (f, r.stderr))

    def test_strings_in_all_thirteen_languages(self):
        new = ['Close the 3D view',
               'Shown with the parts fitted in this save and the parts picked here, one per slot as the game fits them. Camos and finishes aren’t shown.',
               '{0} part has no 3D model yet, so the gun is shown without it.',
               '{0} parts have no 3D model yet, so the gun is shown without them.']
        self.assertIn(new[0], self.app)
        self.assertIn(new[1], self.app)
        self.assertIn("'1 part has no 3D model yet, so the gun is shown without it.'", self.app)
        self.assertIn('parts have no 3D model yet, so the gun is shown without them.`', self.app)
        for s in new:
            self.assertNotIn('—', s)
        for lang in LANGS:
            d = json.loads((UI / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (lang, s[:40]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))


if __name__ == '__main__':
    unittest.main()
