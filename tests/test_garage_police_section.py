"""The Garage's Police & emergency section and its 3D editor (1.51.0).

Engine: garage.police_looks() (read()'s policeLooks) lists every look the Garage adds with "police": true, in groups,
and the add each card sends is exactly the one Add a car's rows sent: the engine's rules and refusals don't change.
Page: the cards (ui/app.js gaPolice), the 3D editor's manifest reading and assembly (ui/garage3d.js, run under Node),
the showroom and the meshopt decoder (ui/viewer3d.js, ui/vendor/meshoptimizer), the page policy, the 14 languages."""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_police_variants as tpv
import featurelib as fl
import garage
import garagepolicevariants as gpv
import models3d
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
TESTED = {"Police '19 Buffalo", 'Police Tempesta', 'Police Lowline', 'Enforcer Coquette', 'Valiant Tempesta', "Police '19 Buffalo slicktop (config 7)",
          'Bison 1800 (police spec)'}         # 1.54.0: the police spec on a Bison 1800, ALT-F4-sudo's PS5 (#155)
MESHOPT = {   # npm meshoptimizer 1.3.0: its plain-JavaScript reference decoder (no WebAssembly)
    'LICENSE.md': 'f03037ca7bad1e3eb7f4a63fa6084a8baabd5ba30d3c239a9a7f35705d873e26',
    'meshopt_decoder_reference.js': '207f64595be3d5d0c0d728a981673c3fee8b4d9e671341831d556485d96de8dc',
}


class Looks(unittest.TestCase):
    def setUp(self):
        self.looks = garage.police_looks()

    def test_every_look_once(self):
        ids = [x['id'] for x in self.looks]
        self.assertEqual(len(ids), len(set(ids)))
        offered = {gpv.BY_KEY[int(x['variant'], 16)]['key'] for x in self.looks if x['variant']}
        self.assertEqual(offered, {v['key'] for v in gpv.VARIANTS if garage._police_build(v['model'], v['key']) is not None})
        plain = {int(x['model'], 16) for x in self.looks if not x['variant'] and not x['policeSpec']}
        self.assertEqual(plain, set(garage.police_models()))
        # 1.54.0: the police spec cards (POLICE SPEC, #155), one per model with a police spec and a record
        spec = {int(x['model'], 16) for x in self.looks if x['policeSpec']}
        self.assertEqual(spec, {mh for mh in garage.POLICE_SPEC if garage._donor(mh, False) is not None})
        self.assertEqual(len(self.looks), len(offered) + len(plain) + len(spec))

    def test_groups_tested_and_experimental(self):
        for x in self.looks:
            self.assertIn(x['group'], garage.POLICE_GROUPS)
            # every look without Experimental since 1.51.0, except the ones new in 1.54.0 (untested on a PS5) and the
            # police spec of every model but the PS5-tested Bison 1800
            v = gpv.BY_KEY.get(int(x['variant'], 16)) if x['variant'] else None
            self.assertEqual(x['experimental'], bool(v and v['experimental']) or (x['policeSpec'] and not x['tested']),
                             x['label'])
            if x['policeSpec']:
                self.assertEqual((x['group'], x['roofBar'], x['variant']), ('police_spec', [], None))
            elif x['kind'] in ('ambulance', 'fire'):
                self.assertEqual(x['group'], 'fire_ems')
            elif x['slicktop'] or x['unmarked']:
                self.assertEqual((x['group'], x['roofBar']), ('slicktop', []))
            else:
                self.assertTrue(x['roofBar'], x['label'])
        self.assertEqual({x['label'] for x in self.looks if x['tested']}, TESTED)
        self.assertEqual({x['label'] for x in self.looks if x['group'] == 'slicktop'},
                         {v['label'] for v in gpv.VARIANTS if v['slicktop'] or v['unmarked']})

    def test_configs(self):
        by = {x['label']: x for x in self.looks}
        self.assertEqual((by['Valiant Tempesta']['config'], by['Valiant Tempesta']['configExact']), (3, True))
        # the plain police looks (Neon Tide's patrol lists) are matched to the closest game configuration
        self.assertEqual((by['Police Tempesta']['config'], by['Police Tempesta']['configExact']), (3, False))
        self.assertEqual(by['Police Tempesta']['roofBar'], ['cmn_siren_roofbar1_01'])
        self.assertEqual(by["Police '19 Buffalo"]['roofBar'], ['cmn_siren_roofbar1_02'])
        self.assertEqual(by['Police Lowline']['roofBar'], ['cmn_siren_roofbar1_02'])
        self.assertEqual((by['Police Lowline']['model'], by['Police Lowline']['group'], by['Police Lowline']['tested']),
                         ('57a536c6', 'police', True))           # NexusRisen's PS5 (pull request #132)
        self.assertEqual(len(self.looks), 24 + 19 + len(self.spec_cards()))   # 1.54.0: 19 configurations, the spec cards
        # the Police Montagne: its own police list (montagne_police), written on the police spec
        pm = by['Police Montagne (police config 1)']
        self.assertEqual((pm['model'], pm['config'], pm['experimental'], pm['tested']), ('e1b7c320', 1, True, False))
        self.assertEqual(garage._police_build(0xe1b7c320, int(pm['variant'], 16))['spec'], garage.J('montagne_police_spec'))
        um = by['Unmarked Montagne (config 13)']
        self.assertEqual((um['group'], um['unmarked'], um['roofBar']), ('slicktop', True, []))
        self.assertEqual(garage._police_build(0xe1b7c320, int(um['variant'], 16))['spec'], garage.J('montagne_base_spec'))

    def spec_cards(self):
        return [x for x in self.looks if x['policeSpec']]

    @unittest.skipUnless(tpv.HAVE[tpv.GAME], 'the game-written save A6a is not on this machine')
    def test_read_has_them(self):
        self.assertEqual(garage.read(open(tpv.GAME, 'rb').read())['policeLooks'], self.looks)


@unittest.skipUnless(tpv.HAVE[tpv.GAME], 'the game-written save A6a is not on this machine')
class TheAddsAreTheSame(unittest.TestCase):
    """Each card's Add sends what gaAdd sends: {model, spot, record donor, police true[, variant]}, with experimental
    for a variant. Refused without it exactly as before."""
    def setUp(self):
        self.base = open(tpv.GAME, 'rb').read()
        self.spot = tpv.FREE

    def add(self, x, exp):
        if x['policeSpec']:                             # POLICE SPEC (#155): the plain car on its police spec
            return dict({'add': [{'model': x['model'], 'spot': self.spot, 'record': 'donor', 'policeSpec': True}]},
                        **({'experimental': True} if exp else {}))
        a = {'model': x['model'], 'spot': self.spot, 'record': 'donor', 'police': True}
        if x['variant']:
            a['variant'] = x['variant']
        return dict({'add': [a]}, **({'experimental': True} if exp else {}))

    def test_each_card(self):
        for x in garage.police_looks():
            with self.subTest(x['label']):
                out, _ = garage.apply(self.base, self.add(x, x['experimental']))
                cars = [c for c in garage.read(out)['vehicles'] if c.get('spotId') == self.spot]
                self.assertEqual(len(cars), 1)
                self.assertTrue(cars[0]['policeSpec'] if x['policeSpec'] else cars[0]['policeLook'])
                if x['experimental']:
                    with self.assertRaises(fl.FeatureError) as e:
                        garage.apply(self.base, self.add(x, False))
                    self.assertEqual(str(e.exception), 'experimental_only')


class ThePolicy(unittest.TestCase):
    def test_no_wasm_or_eval_even_with_the_assets(self):
        # the meshopt decoder is plain JavaScript: the policy never needs 'wasm-unsafe-eval'
        html = (ROOT / 'ui' / 'index.html').read_bytes()
        off = dict(p.split(' ', 1) for p in models3d.page_csp(html, {'models3d': {'assetsBase': ''}}).split('; '))
        self.assertNotIn('wasm', off['script-src'])
        on = dict(p.split(' ', 1) for p in models3d.page_csp(html, {'models3d': {'assetsBase': 'https://savegarage.dev/web3d/'}}).split('; '))
        self.assertNotIn('wasm', on['script-src'])
        self.assertNotIn('eval', on['script-src'])
        self.assertEqual((on['worker-src'], on['connect-src']), ("'none'", "'self' blob: https://discord.com https://savegarage.dev"))
        # GTA VI Explorer's files still never pass with meshopt
        self.assertIn('EXT_meshopt_compression', models3d.NEEDS_DECODER)


class Vendored(unittest.TestCase):
    def test_meshopt_decoder_is_the_npm_release(self):
        base = ROOT / 'ui' / 'vendor' / 'meshoptimizer'
        got = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in base.iterdir() if p.is_file()}
        self.assertEqual(got, MESHOPT)

    def test_viewer_decodes_only_assets(self):
        js = (ROOT / 'ui' / 'viewer3d.js').read_text('utf-8')
        self.assertIn("from './vendor/meshoptimizer/meshopt_decoder_reference.js'", js)
        self.assertIn('checkGlb(buf, {meshopt})', js)
        self.assertIn("{meshopt: !!src?.meshopt}", js)
        self.assertNotIn('useWorkers', js)
        g3 = (ROOT / 'ui' / 'garage3d.js').read_text('utf-8')
        self.assertIn('meshopt: true', g3)                       # set only on sources under the assets address
        app = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("'.mjs': 'text/javascript'", app)


SAMPLE = {
    'format': 'save-garage-web3d/1',
    'vehicles': {
        '1044926f': {
            'display_name': 'Tempesta', 'make': 'Pegassi',
            'body': [{'file': 'garage/1044926f/body.glb', 'bytes': 749516}],
            'pieces': {'e5558467': {'file': 'garage/1044926f/e5558467.glb', 'bytes': 334404, 'role': 'switch'},
                       'c3713c79@lf_lr_rf_rr': {'file': 'garage/1044926f/c3713c79@lf_lr_rf_rr.glb', 'bytes': 63424, 'role': 'wheel'},
                       'aaaa0001': {'file': 'garage/1044926f/aaaa0001.glb', 'bytes': 1000, 'role': 'part'},
                       'evil': {'file': '../../etc/passwd.glb', 'bytes': 1},
                       'evil2': {'file': 'https://evil.example/x.glb', 'bytes': 1}},
            'palettes': [['#030303'], ['#b16100', '#00178d', 'red', '#030303']],
            'configurations': {
                '0': {'colour_rgb': '#000000', 'paint_linear': [0, 0, 0], 'pieces': ['c3713c79@lf_lr_rf_rr', 'aaaa0001'], 'body_hidden': ['body/geom1'], 'emergency': False, 'exact': True},
                '3': {'colour_rgb': '#030303', 'paint_linear': [0.0118, 0.0118, 0.0118], 'pieces': ['c3713c79@lf_lr_rf_rr', 'e5558467', 'evil', 'gone'], 'body_hidden': [], 'emergency': True, 'exact': True},
                'x': {'pieces': []}},
            'hd': {'body': [{'file': 'garage-hd/1044926f/body.glb', 'bytes': 9000000}],
                   'pieces': {'e5558467': {'file': 'garage-hd/1044926f/e5558467.glb', 'bytes': 2000000}}}},
        'nothex': {'body': [{'file': 'a.glb'}]},
        '36f2d2cf': {'body': [{'file': 'https://evil.example/body.glb'}], 'configurations': {}}}}


def srgb(h):
    """A colour the game stores ('#rrggbb' read as linear RGB) as sRGB hex, as garage3d.js gameColour() gives it."""
    def s(v):
        v = int(v, 16) / 255
        return round(255 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))
    return '#' + ''.join('%02x' % s(h[i:i + 2]) for i in (1, 3, 5))


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class TheEditor(unittest.TestCase):
    def node(self, body):
        src = (ROOT / 'ui' / 'garage3d.js').as_uri()
        script = "const G = await import(%s);\nconst M = %s;\n%s" % (json.dumps(src), json.dumps(SAMPLE), body)
        r = nodescript.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_read_and_assemble(self):
        out = self.node("""
const base = 'https://assets.example/web3d/';
const V = G.readGarage(M, base);
const t = V['1044926f'];
const urls = f => f.files.map(x => [x.src.url.replace(base, ''), x.siren, x.src.meshopt]);
console.log(JSON.stringify({keys: Object.keys(V), pieces: Object.keys(t.tiers.web.pieces), configs: Object.keys(t.configs),
  web: urls(G.assemble(t, 3, 'web')), hd: urls(G.assemble(t, '3', 'hd')), civil: urls(G.assemble(t, 0)),
  hidden: G.assemble(t, 0).hidden, paint: G.assemble(t, 3).paint, none: G.assemble(t, 9), sw: G.swatches(t, 3),
  siren: [...G.sirenPieces(t, '3')], other: G.readGarage({vehicles: M.vehicles}, base)}));
""")
        self.assertEqual(out['keys'], ['1044926f'])                       # bad keys and outside files dropped
        self.assertEqual(out['pieces'], ['e5558467', 'c3713c79@lf_lr_rf_rr', 'aaaa0001'])
        self.assertEqual(out['configs'], ['0', '3'])
        self.assertEqual(out['web'], [['garage/1044926f/body.glb', False, True], ['garage/1044926f/c3713c79@lf_lr_rf_rr.glb', False, True],
                                      ['garage/1044926f/e5558467.glb', True, True]])
        # the high-detail tier where it has the file, the web tier where it doesn't
        self.assertEqual(out['hd'], [['garage-hd/1044926f/body.glb', False, True], ['garage/1044926f/c3713c79@lf_lr_rf_rr.glb', False, True],
                                     ['garage-hd/1044926f/e5558467.glb', True, True]])
        self.assertEqual([u for u, _, _ in out['civil']], ['garage/1044926f/body.glb', 'garage/1044926f/c3713c79@lf_lr_rf_rr.glb', 'garage/1044926f/aaaa0001.glb'])
        self.assertEqual(out['hidden'], ['body/geom1'])
        # the game's colours are linear: the Showroom gets them as sRGB (paint_linear 0.0118 is #1c1c1c)
        self.assertEqual(out['paint'], '#1c1c1c')
        self.assertIsNone(out['none'])
        self.assertEqual(out['sw'], [srgb('#030303'), srgb('#b16100'), srgb('#00178d')])
        self.assertEqual(out['siren'], ['e5558467'])
        self.assertEqual(out['other'], {})                                # not the web3d format

    def test_default_tier(self):
        out = self.node("""
const env = (coarse, wide, conn) => ({navigator: {connection: conn}, matchMedia: q => ({matches: q.includes('coarse') ? coarse : wide})});
console.log(JSON.stringify([G.defaultTier(env(false, true)), G.defaultTier(env(true, true)), G.defaultTier(env(false, false)),
  G.defaultTier(env(false, true, {saveData: true})), G.defaultTier(env(false, true, {effectiveType: '3g'})), G.defaultTier(env(false, true, {effectiveType: '4g'}))]));
""")
        # 1.54.0 (issue #172): never high detail by itself, not even on a desktop with a fast connection (the Windows
        # app's page ran out of memory in the Mod shop); the player picks High (ui/quality3d.js)
        self.assertEqual(out, ['web', 'web', 'web', 'web', 'web', 'web'])


class ThePage(unittest.TestCase):
    def test_section(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("['police', 'Police & emergency', 'wanted'", app)
        self.assertIn("sub === 'police' ? gaPolice(s, plan)", app)
        # the Add button is the Add a car one (same handler, same adds), disabled for a variant until Experimental is on
        self.assertIn('data-act="ga-add" data-id="${esc(look.model)}" data-police="1"', app)
        self.assertIn('const held = look.experimental && !expOn', app)
        # the editor's canvas is kept across redraws and closed with the section
        self.assertIn("if (main.querySelector('[data-gp3d-host]')) gpMount(); else if (GP.viewer || S.ga.pol.want) gpClose();", app)
        self.assertIn('new mod.Showroom(GP.el', app)
        for g in garage.POLICE_GROUPS:
            self.assertIn("['%s', " % g, app)
        self.assertIn('data-act="ga-pol-add-all"', app)
        self.assertIn('data-act="ga-pol-clear"', app)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_bulk_add_helpers(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        start = app.index('  const gpLooks = ')
        end = app.index('  function gpCard(', start)
        code = app[start:end]
        script = r"""
const gaPickKey = a => a.model + (a.police ? ':police' : '') + (a.police && a.variant ? ':' + a.variant : '');
const G = {
  maxVehicles: 40,
  vehicles: [{model: '1044926f', policeLook: true, policeVariant: null}],
  policeLooks: [
    {id: '1044926f', model: '1044926f', variant: null, kind: 'police', group: 'police', experimental: false},
    {id: '57a536c6', model: '57a536c6', variant: null, kind: 'police', group: 'police', experimental: false},
    {id: '28a11052', model: '36f2d2cf', variant: '28a11052', kind: 'police', group: 'slicktop', experimental: false},
    {id: 'f0c2ed76', model: '45d56ada', variant: 'f0c2ed76', kind: 'ambulance', group: 'fire_ems', experimental: false},
  ],
};
const g = {add: {}};
const S = {garage: {F: G}};
let freeSpots = 2;
const gaDraft = () => g;
const gaExpOn = () => false;
const gaIndex = () => ({police: G.policeLooks.map(x => ({model: x.model, variant: x.variant || ''}))});
const gaPlan = () => ({free: freeSpots});
const gaAddBlock = () => freeSpots > 0 ? null : 'nospot';
const gaAdd = (f, model, police, variant) => {
  if (freeSpots <= 0) return false;
  freeSpots--;
  g.add['k' + Object.keys(g.add).length] = {model, police, variant: variant || undefined};
  return true;
};
""" + code + r"""
const mPol = gpMissing('F', 'police').map(x => x.id);
const mAll = gpMissing('F', 'all').map(x => x.id);
const mSlick = gpMissing('F', 'group', 'slicktop').map(x => x.id);
const r1 = gpAddAll('F', 'all');
const mAfter = gpMissing('F', 'all').map(x => x.id);
freeSpots = 5;
const r2 = gpAddAll('F', 'all');
console.log(JSON.stringify({mPol, mAll, mSlick, r1, mAfter, r2, picked: Object.keys(g.add).length}));
"""
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        # owned Police Tempesta is skipped; only Lowline + slicktop are missing for 'police', plus Ambulance for 'all'
        self.assertEqual(out['mPol'], ['57a536c6', '28a11052'])
        self.assertEqual(out['mAll'], ['57a536c6', '28a11052', 'f0c2ed76'])
        self.assertEqual(out['mSlick'], ['28a11052'])
        # first click fills 2 free spots and reports 1 left with 'nospot'
        self.assertEqual(out['r1'], {'added': 2, 'left': 1, 'why': 'nospot'})
        self.assertEqual(out['mAfter'], ['f0c2ed76'])
        # second click after freeing spots adds only the 1 remaining car
        self.assertEqual(out['r2'], {'added': 1, 'left': 0, 'why': None})
        self.assertEqual(out['picked'], 3)

    def test_every_language_has_the_sentences(self):
        en = ['Police & emergency', 'Police and emergency vehicles', 'Sheriff and highway patrol', 'Slicktops (unmarked)',
              'Fire and EMS', 'Tested on a PS5', 'Not tested yet', '3D preview', 'Load the 3D preview', 'Turntable', 'Light bar',
              '3D quality', 'Simple', 'Normal', 'High', 'Paint colour, from the car’s palette', 'Game configuration {0}',
              'Closest game configuration {0}', 'Police and emergency vehicles have their own section, with every police look and a 3D preview.',
              'Tested on a PS5: the Police ’{0} Buffalo and Police Tempesta, the Enforcer Coquette, the Valiant Tempesta and the ’{1} Buffalo slicktop (config {2}) are delivered and work, and Remove tracker works on them. The other looks are not tested yet.']
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in en:
            self.assertIn(s.split('{')[0], app)
            self.assertNotIn('—', s)
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                self.assertEqual(sorted(re.findall(r'\{\d\}', s)), sorted(re.findall(r'\{\d\}', d[s])), (f.name, s))

    def test_readme(self):
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        row = next(l for l in readme.splitlines() if l.startswith('| **Garage** |'))
        self.assertIn('**Police & emergency**', row)
        self.assertIn('3D', row)
        self.assertNotIn('—', row)


if __name__ == '__main__':
    unittest.main()
