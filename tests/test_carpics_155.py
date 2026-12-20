"""1.55.0 (carpics): the Garage's car pictures, rendered from the Save Garage 3D models by tools/carpics (every
configuration of every model, the standouts with their own parts, the police looks with their kit livery), listed in
<assets>/carpics/manifest.json. gaCarpics, gaCarKey and gaPic, from ui/app.js, run here: the manifest is checked (its
format, its set, no key that could leave the folder), each kind of row finds its own picture (a model, a police row, a
police look by its id, a standout, a parked car by the configuration its record is closest to, a parked police car by
its look), the picture is drawn with its 320 and 640 sizes, a standout with a PS5 photo keeps it, and a
car with no picture keeps its earlier one or its class icon. The rest: the page reads the pictures' manifest beside
the garment pictures', the CSS block, and the render tools."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui'
APP = (UI / 'app.js').read_text(encoding='utf-8')
CSS = (UI / 'styles.css').read_text(encoding='utf-8')


def fn_source(name):
    i = APP.index(f'  function {name}(')
    return APP[i:APP.index('\n  }\n', i) + 4]


def const_source(name, end='\n'):
    i = APP.index(f'  const {name} = ')
    return APP[i:APP.index(end, i) + len(end)]


SRC = (const_source('GA_CP_KEY') + fn_source('gaCarpics') + fn_source('gaCarKey') + const_source('GA_CP_SIZES')
       + const_source('gaCarImg', '\n  };\n') + const_source('gaPickModel') + const_source('gaPic', '\n  };\n'))

TEST = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
const T = s => s, ic = n => `<i>${n}</i>`, gaClass = c => c, gaIcon = m => (m?.class === 'Bikes' ? 'bike' : 'car');
const ART = {vehicles: {oldcar: ['Old car', 'oldcar-320.webp', 320, 180]}};
const gaArt = m => m && (ART.vehicles[m.name] || ART.vehicles[m.model]);
let G3D_MOD_SYNC = {closestConfig: (gv, words) => (words.includes('cafe0001') ? '3' : '0')};
const base = 'https://assets.test/a3d/';
const S = {models3d: {manifest: {garage: {'36f2d2cf': {configs: {}}}}}};
S.models3d.manifest.carpics = gaCarpics({format: 'save-garage-carpics/1', set: 'v1',
  configs: {'36f2d2cf': [0, 3, 7, 1000, '8'], 'zz': [1]},
  models: {'36f2d2cf': '36f2d2cf/0', 'aa11bb22': '36f2d2cf/7', bad: '../../x/0', '57a536c6': 'not a key'},
  standouts: {'d3be5f0c:9cf77514': 'd3be5f0c/s9cf77514', '1044926f:00000001': '1044926f/3'},
  police: {'36f2d2cf': '36f2d2cf/p36f2d2cf', 'f0c2ed76': 'd09e6bcd/4', 'spec:d09e6bcd': 'd09e6bcd/0'}}, base);
const C = S.models3d.manifest.carpics;
const so1 = {model: 'd3be5f0c', preset: '9cf77514', name: "'97 Penumbra FF", image: 'd3be5f0c-9cf77514.webp'};
const so2 = {model: '1044926f', preset: '00000001', name: 'Game look', image: null};
console.log(JSON.stringify({
  wrong: [gaCarpics({format: 'save-garage-thumbs/1', set: 'v1'}, base), gaCarpics({format: 'save-garage-carpics/1', set: '../x'}, base), gaCarpics(null, base)],
  dir: C.dir, configs: Object.fromEntries(Object.entries(C.configs).map(([k, v]) => [k, [...v]])), models: C.models,
  keys: {
    model: gaCarKey({model: '36f2d2cf'}),
    alias: gaCarKey({model: 'aa11bb22'}),
    none: gaCarKey({model: '57a536c6'}),
    policeRow: gaCarKey({model: '36f2d2cf', policeRow: true}),
    variant: gaCarKey({model: 'd09e6bcd', policeRow: true, variant: 'f0c2ed76'}),
    pid: gaCarKey({model: 'd09e6bcd', pid: 'spec:d09e6bcd'}),
    pidMissing: gaCarKey({model: '36f2d2cf', pid: 'nope'}),
    standout: gaCarKey({model: 'd3be5f0c'}, so1),
    standoutGame: gaCarKey({model: '1044926f'}, so2),
    parked: gaCarKey({model: '36f2d2cf'}, null, {model: '36f2d2cf', mods: {words: ['cafe0001']}}),
    parkedOther: gaCarKey({model: '36f2d2cf'}, null, {model: '36f2d2cf', mods: {words: ['beef0002']}}),
    parkedNoWords: gaCarKey(null, null, {model: '36f2d2cf', mods: null}),
    parkedPolice: gaCarKey({model: 'd09e6bcd'}, null, {model: 'd09e6bcd', policeVariant: 'f0c2ed76'}),
    parkedLook: gaCarKey({model: '36f2d2cf'}, null, {model: '36f2d2cf', policeLook: true}),
    pick: gaCarKey(gaPickModel({model: '36f2d2cf'}, {police: true})),
    pickVariant: gaCarKey(gaPickModel({model: 'd09e6bcd'}, {police: true, variant: 'f0c2ed76'})),
  },
  pics: {
    model: gaPic({model: '36f2d2cf', label: "'19 Buffalo", class: 'Muscle'}, 'ga-card-pic'),
    standout: gaPic({model: 'd3be5f0c', label: 'Penumbra'}, 'ga-card-pic', so1),
    standoutGame: gaPic({model: '1044926f', label: 'Tempesta'}, 'ga-card-pic', so2),
    old: gaPic({model: 'c0ffee00', name: 'oldcar', label: 'Old car'}, 'pic'),
    icon: gaPic({model: 'c0ffee01', label: 'Bike', class: 'Bikes'}, 'ga-thumb'),
  },
}));
S.models3d = null;
console.log(JSON.stringify({off: gaCarKey({model: '36f2d2cf'}), offPic: gaPic({model: 'c0ffee00', name: 'oldcar'}, 'pic')}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', SRC + TEST], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        a, b = r.stdout.strip().split('\n')
        cls.out, cls.off = json.loads(a), json.loads(b)

    def test_manifest_checked(self):
        o = self.out
        self.assertEqual(o['wrong'], [None, None, None])
        self.assertEqual(o['dir'], 'https://assets.test/a3d/carpics/v1/')
        self.assertEqual(o['configs'], {'36f2d2cf': ['0', '3', '7']})          # no 1000, no '8', no bad hash
        self.assertEqual(o['models'], {'36f2d2cf': '36f2d2cf/0', 'aa11bb22': '36f2d2cf/7'})   # no key out of the folder

    def test_each_row_finds_its_picture(self):
        k = self.out['keys']
        self.assertEqual(k['model'], '36f2d2cf/0')
        self.assertEqual(k['alias'], '36f2d2cf/7')
        self.assertEqual(k['none'], '')
        self.assertEqual(k['policeRow'], '36f2d2cf/p36f2d2cf')                 # the police look with its kit livery
        self.assertEqual(k['variant'], 'd09e6bcd/4')
        self.assertEqual(k['pid'], 'd09e6bcd/0')
        self.assertEqual(k['pidMissing'], '36f2d2cf/0')                        # a look not drawn yet: its model
        self.assertEqual(k['standout'], 'd3be5f0c/s9cf77514')
        self.assertEqual(k['standoutGame'], '1044926f/3')
        self.assertEqual(k['parked'], '36f2d2cf/3')                            # the configuration its record is closest to
        self.assertEqual(k['parkedOther'], '36f2d2cf/0')
        self.assertEqual(k['parkedNoWords'], '36f2d2cf/0')
        self.assertEqual(k['parkedPolice'], 'd09e6bcd/4')
        self.assertEqual(k['parkedLook'], '36f2d2cf/p36f2d2cf')
        self.assertEqual(k['pick'], '36f2d2cf/p36f2d2cf')
        self.assertEqual(k['pickVariant'], 'd09e6bcd/4')

    def test_drawn_with_both_sizes(self):
        p = self.out['pics']
        m = p['model']
        self.assertIn('class="ga-card-pic pic-btn is-render"', m)
        self.assertIn('src="https://assets.test/a3d/carpics/v1/36f2d2cf/0-320.webp"', m)
        self.assertIn('srcset="https://assets.test/a3d/carpics/v1/36f2d2cf/0-320.webp 320w, https://assets.test/a3d/carpics/v1/36f2d2cf/0-640.webp 640w"', m)
        self.assertIn('sizes="(max-width: 40rem) 46vw, 16rem"', m)
        self.assertIn('data-src="https://assets.test/a3d/carpics/v1/36f2d2cf/0-640.webp"', m)
        self.assertIn('width="320" height="180"', m)
        # a standout with a PS5 photo keeps it (the photo shows its paint; its record doesn't say); one without has its render
        s = p['standout']
        self.assertNotIn('carpics/', s)
        self.assertIn('src="art/standouts/d3be5f0c-9cf77514.webp"', s)
        self.assertIn('carpics/v1/1044926f/3-320.webp', p['standoutGame'])
        self.assertIn('data-title="\'97 Penumbra FF"', s)
        # no picture: the earlier one, or the class icon
        self.assertIn('src="art/vehicles/oldcar-320.webp"', p['old'])
        self.assertNotIn('is-render', p['old'])
        self.assertEqual(p['icon'], '<span class="ga-thumb is-fallback"><i>bike</i></span>')
        self.assertEqual(self.off['off'], '')                                   # 3D off: no pictures from the assets
        self.assertIn('art/vehicles/oldcar-320.webp', self.off['offPic'])


class Wiring(unittest.TestCase):
    def test_manifest_read_beside_the_garment_pictures(self):
        i = APP.index("out.carpics = null;")
        # (1.56.0: through side(), m3dFetchJson with one more try, as the garment pictures' list; nothing about the
        # player goes with it)
        self.assertIn("side('carpics/manifest.json', null)", APP[i:i + 400])
        self.assertIn("m3dFetchJson(new URL(path, base).href", APP[APP.index('const side = async (path, quiet)'):][:200])
        get = APP[APP.index('  async function m3dGetJson('):]
        self.assertIn("credentials: 'omit'", get[:2000])
        self.assertIn('G3D_MOD_SYNC ||= g3', APP)                               # a parked car's closest configuration

    def test_every_car_picture_goes_through_gaPic(self):
        # Your garages (with the parked car), Not in a garage, the picks, the standouts, the police looks, the Mod
        # shop's cards and the garage cards' first car
        self.assertIn("gaPic(c?.pick ? gaPickModel(m, c.pick) : m, 'ga-vcard-pic', so, c?.v)", APP)
        self.assertIn("gaPic(X.byId.get(v.model), 'ga-vcard-pic', null, v)", APP)
        self.assertIn("gaPic(gaPickModel(m, a), 'ga-thumb', so?.look || so?.game || so?.called || so?.mission ? null : so)", APP)
        self.assertIn("gaPic(m || {model: v.model}, 'ga-card-pic', v.look || v.game || v.called || v.mission ? null : v)", APP)
        self.assertIn("gaPic(m && {...m, pid: look.id}, 'ga-card-pic')", APP)
        self.assertIn("gaPicImg(c.kind === 'add' ? gaPickModel(X.byId.get(c.model), c.a) : X.byId.get(c.model), c.v)", APP)
        self.assertIn("gaCarImg(key, 'ga3-gcard-pic'", APP)
        self.assertNotIn("so?.look ? null : so", APP)

    def test_css(self):
        self.assertIn('1.55.0 (carpics)', CSS)
        self.assertRegex(CSS, r'\.pic-btn\.is-render, img\.is-render, \.ga3-gcard-pic:has\(> img\.is-render\) \{ background: radial-gradient\(75% 75% at 50% 40%, #f3f4f7, #d9dce3\); \}')


class Tools(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_render_tool_parses(self):
        r = subprocess.run(['node', '--check', str(ROOT / 'tools/carpics/render.mjs')], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        page = (ROOT / 'tools/carpics/render.html').read_text(encoding='utf-8')
        self.assertIn("import {readGarage, assemble} from '/ui/garage3d.js'", page)   # the Garage's own assembly
        self.assertIn("const BD = ['#f3f4f7', '#d9dce3']", page)                      # the garment pictures' backdrop
        self.assertIn("toLowerCase() !== '#ff00ff'", page)                            # the export's "no colour"

    def test_recipes(self):
        r = subprocess.run(['python3', '-I', str(ROOT / 'tools/carpics/recipes.py')], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        rec = json.loads(r.stdout)
        self.assertEqual(len(rec), 55)   # 1.57.0: the 2-Stroke Sanchez (pull request #222)
        self.assertTrue(all(re.fullmatch(r'[0-9a-f]{8}:[0-9a-f]{8}', k) and all(re.fullmatch(r'[0-9a-f]{8}', w) for w in v) for k, v in rec.items()))
        self.assertIn('d3be5f0c:9cf77514', rec)


if __name__ == '__main__':
    unittest.main()
