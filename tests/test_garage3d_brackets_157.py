# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Mount brackets and late configuration pieces in the 3D Garage (garage3d.js, 1.57.0).

The 1.57 3D gaps export adds mount brackets the way the game's data has them: a part (a bumper, a truck-bed rack) lists
them in mods[part].brackets and owns switches whose options are keyed; a fitted part that gives an option's key (a
light bar, a tow hitch) picks that bracket. The manifest has no table of the keys a part gives, so readGarage reads them
off the switches and pieces_with it already has (partKeys). Checked here, in Node.js on the page's own garage3d.js:

- a bracket is never one of its part's pieces (nor, for a part with no pieces, its fallback), so the part alone shows none;
- partKeys: a part's pieces_with for an owner all in one option of the owner's switches gives that option's key; pieces
  shared by two options give none; a part's keys count on every car (part words are the game's, the same everywhere);
- assemble: none on a configuration where nothing gives a key; one per switch where a fitted part (own, or from another
  car: words) gives one; off again when the part with the brackets or the part giving the key is swapped out; the
  switch options that are not brackets stay as they were (not shown);
- foreignFiles and mergeAssembly (parts from other cars, Merge Cars merges) pick brackets the same way, and a merge that
  takes off the part giving a key takes its bracket off too;
- a configuration piece a later export pass added (origin, the '90 Elegy's race seats) shows in high detail on top of
  the configuration's whole-car file, which was made before it;
- the released 1.56.0 garage3d.js (git tag v1.56.0) reads the same manifest without error and never shows a bracket,
  so the brackets can go live before this ships. That holds while every part with brackets has pieces of its own (1.56.0
  falls back to every piece marked with a part that has none), as all 9 cars of the 1.57 export's have: the export's
  viewercheck.mjs counts it on the real manifest (brackets.leaks);
- the page passes the parts from other cars to assemble and foreignFiles (geAsm)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
A, B = '5255a737', '49863e9c'
RACK, RACK2, EMPTY, HITCH, BUMPER = 'a0000001', 'a0000002', 'a0000003', 'a0000009', 'a0000005'
LIGHT, SHARED = 'b0000002', 'b0000003'
K_LIGHT, K_XSML, K_HITCH = '957cf3f9', '96882278', 'bf0e06b9'


def piece(car, k, part=None, role='part', hd=True, **x):
    p = {'file': 'garage/%s/%s.glb' % (car, k), 'bytes': 10, 'role': role, 'part': part, **x}
    if hd:
        p['hd'] = {'file': 'hd/garage/%s/p_%s.glb' % (car, k), 'bytes': 100}
    return p


SAMPLE = {
    'format': 'save-garage-web3d/1',
    'mod_slots': {'86795afc': 'truckbed_acc', '050257b2': 'towing', '8d48fd33': 'bumper_r', 'f0f0f0f0': 'lights_truckbed'},
    'vehicles': {
        # the car with the brackets: a rack whose two switches take a light's key and a hitch's key
        A: {'display_name': 'Sandking XT', 'body': [{'file': 'garage/%s/body.glb' % A, 'bytes': 1000}],
            'pieces': {'rack': piece(A, 'rack', RACK), 'rack2': piece(A, 'rack2', RACK2), 'hitch': piece(A, 'hitch', HITCH),
                       'bumr': piece(A, 'bumr', BUMPER), 'dangle': piece(A, 'dangle', BUMPER, 'switch'),
                       'm1': piece(A, 'm1', RACK, 'switch', origin='gaps157'), 'm2': piece(A, 'm2', RACK, 'switch', origin='gaps157'),
                       'm3': piece(A, 'm3', RACK, 'switch', origin='gaps157'), 'm4': piece(A, 'm4', EMPTY, 'switch', origin='gaps157'),
                       'seat': piece(A, 'seat', '624f38ae', origin='gaps157')},
            'mods': {RACK: {'slot': '86795afc', 'pieces': ['rack'], 'hides': [], 'brackets': ['m1', 'm2', 'm3'],
                            'switches': [{'default': [], 'options': {K_LIGHT: ['m1'], K_XSML: ['m2']}},
                                         {'default': [], 'options': {K_HITCH: ['m3']}}]},
                     RACK2: {'slot': '86795afc', 'pieces': ['rack2'], 'hides': []},
                     # a part with no pieces of its own: its bracket must not stand in for them
                     EMPTY: {'slot': '86795afc', 'pieces': [], 'hides': [], 'brackets': ['m4'],
                             'switches': [{'default': [], 'options': {K_LIGHT: ['m4']}}]},
                     # a switch option that is not a bracket (the live manifest's own): the hitch's key read off it
                     BUMPER: {'slot': '8d48fd33', 'pieces': ['bumr'], 'hides': [],
                              'switches': [{'default': [], 'options': {K_HITCH: ['dangle']}}]},
                     HITCH: {'slot': '050257b2', 'pieces': ['hitch'], 'hides': [], 'pieces_with': {BUMPER: ['dangle']}},
                     '0000aaaa': {'slot': '050257b2', 'pieces': [], 'hides': []}},
            'configurations': {
                '0': {'colour_rgb': '#5b5a5c', 'parts': [RACK, BUMPER, '11111111'], 'pieces': ['rack', 'bumr', 'seat'], 'body_hidden': [],
                      'emergency': False, 'exact': True, 'hd': {'file': 'hd/garage/%s/0.glb' % A, 'bytes': 5000}},
                '1': {'colour_rgb': '#5b5a5c', 'parts': [RACK, BUMPER, HITCH], 'pieces': ['rack', 'bumr', 'hitch'], 'body_hidden': [],
                      'emergency': False, 'exact': True}}},
        # another car: its truck-bed light gives the light's key (read off its rack's switch); a part whose pieces two
        # options share gives none
        B: {'display_name': 'Marshall', 'body': [{'file': 'garage/%s/body.glb' % B, 'bytes': 1000}],
            'pieces': {'brack': piece(B, 'brack', 'b0000001'), 'blight': piece(B, 'blight', 'b0000001', 'switch'),
                       'bx': piece(B, 'bx', 'b0000001', 'switch'), 'lamp': piece(B, 'lamp', LIGHT), 'lamp2': piece(B, 'lamp2', SHARED)},
            'mods': {'b0000001': {'slot': '86795afc', 'pieces': ['brack'], 'hides': [],
                                  'switches': [{'default': [], 'options': {K_LIGHT: ['blight']}},
                                               {'default': [], 'options': {'11111110': ['bx'], '22222220': ['bx']}}]},
                     LIGHT: {'slot': 'f0f0f0f0', 'pieces': ['lamp'], 'hides': [], 'pieces_with': {'b0000001': ['blight']}},
                     SHARED: {'slot': 'f0f0f0f0', 'pieces': ['lamp2'], 'hides': [], 'pieces_with': {'b0000001': ['bx']}}},
            'configurations': {'0': {'colour_rgb': '#5b5a5c', 'parts': ['b0000001', LIGHT], 'pieces': ['brack', 'lamp'], 'body_hidden': [],
                                     'emergency': False, 'exact': True}}}}}

PRELUDE = """const base = 'https://a.example/w/';
const R = G.readGarage(M, base), V = R['%s'], D = R['%s'];
const names = a => (a?.files || a || []).map(f => f.src.url.replace(base, '').replace(/^(hd\\/)?garage\\/[0-9a-f]+\\//, '$1'));
""" % (A, B)


def run(src, body, sample=SAMPLE):
    script = "const G = await import(%s);\nconst M = %s;\n%s%s" % (json.dumps(src), json.dumps(sample), PRELUDE, body)
    r = nodescript.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Brackets(unittest.TestCase):
    def node(self, body):
        return run((ROOT / 'ui' / 'garage3d.js').as_uri(), body)

    def test_read(self):
        out = self.node("""console.log(JSON.stringify({rack: V.mods.%s, empty: V.mods.%s, keys: V.partKeys, same: V.partKeys === D.partKeys,
  has: [G.hasModel(V, '%s'), G.hasModel(V, '%s')], files: names(G.partFiles(V, '%s').map(src => ({src})))}));""" % (RACK, EMPTY, RACK, EMPTY, RACK))
        self.assertEqual(out['rack']['pieces'], ['rack'])                     # the brackets are not pieces of the rack
        self.assertEqual(out['rack']['brackets'], [{K_LIGHT: ['m1'], K_XSML: ['m2']}, {K_HITCH: ['m3']}])
        self.assertEqual(out['empty']['pieces'], [])
        self.assertEqual(out['has'], [True, False])                           # a bracket is no model of its part
        self.assertEqual(out['files'], ['rack.glb'])
        # the light's key off the other car's rack, the hitch's off this car's bumper; the shared option gives nothing
        self.assertEqual(out['keys'], {HITCH: [K_HITCH], LIGHT: [K_LIGHT]})
        self.assertTrue(out['same'])

    def test_none_when_nothing_needs_one(self):
        out = self.node("""const a = G.assemble(V, 0, 'web');
console.log(JSON.stringify({a: names(a), b: a.brackets, changed: a.changed, hd: names(G.assemble(V, 0, 'hd')),
  empty: G.assemble(V, 0, 'web', {mods: {'86795afc': '%s'}}), d: names(G.assemble(D, 0, 'web'))}));""" % EMPTY)
        self.assertEqual(out['a'], ['body.glb', 'rack.glb', 'bumr.glb', 'seat.glb'])
        self.assertEqual(out['b'], [])
        self.assertFalse(out['changed'])
        self.assertEqual(out['hd'][0], 'hd/0.glb')
        self.assertEqual(out['empty']['missing'], [EMPTY])                    # picked, no model: its bracket not drawn
        self.assertNotIn('m4.glb', names_of(out['empty']))
        self.assertNotIn('blight.glb', out['d'])                              # options that are not brackets: as before

    def test_own_part_picks_its_bracket(self):
        out = self.node("""const a = G.assemble(V, 1, 'web'), off = G.assemble(V, 1, 'web', {mods: {'050257b2': '0000aaaa'}}),
  rack2 = G.assemble(V, 1, 'web', {mods: {'86795afc': '%s'}});
console.log(JSON.stringify({a: names(a), b: a.brackets, hd: names(G.assemble(V, 1, 'hd')), off: names(off), rack2: names(rack2)}));""" % RACK2)
        self.assertEqual(out['a'], ['body.glb', 'rack.glb', 'bumr.glb', 'hitch.glb', 'm3.glb'])
        self.assertEqual(out['b'], ['m3'])
        self.assertIn('hd/p_m3.glb', out['hd'])
        self.assertNotIn('m3.glb', out['off'])                                # the hitch off: its bracket goes too
        self.assertEqual(out['rack2'], ['body.glb', 'bumr.glb', 'hitch.glb', 'rack2.glb'])

    def test_part_from_another_car_picks_one_per_switch(self):
        out = self.node("""const a = G.assemble(V, 0, 'web', {words: ['%s']}), both = G.assemble(V, 1, 'web', {words: ['%s', 'zz', '%s']});
console.log(JSON.stringify({a: names(a), changed: a.changed, hd: names(G.assemble(V, 0, 'hd', {words: ['%s']})), both: names(both),
  shared: names(G.assemble(V, 0, 'web', {words: ['%s']})), f: names(G.foreignFiles(V, '%s', 'web', ['%s'])),
  fhd: names(G.foreignFiles(V, '%s', 'hd', ['%s'])), fnone: names(G.foreignFiles(V, '%s', 'web'))}));"""
                        % (LIGHT, LIGHT, SHARED, LIGHT, SHARED, RACK, LIGHT, RACK, LIGHT, RACK))
        self.assertEqual(out['a'], ['body.glb', 'rack.glb', 'bumr.glb', 'seat.glb', 'm1.glb'])
        self.assertTrue(out['changed'])                                       # the whole-car file hasn't got it
        self.assertIn('hd/p_m1.glb', out['hd'])
        self.assertNotIn('hd/0.glb', out['hd'])
        self.assertEqual(out['both'], ['body.glb', 'rack.glb', 'bumr.glb', 'hitch.glb', 'm1.glb', 'm3.glb'])
        self.assertEqual(out['shared'], ['body.glb', 'rack.glb', 'bumr.glb', 'seat.glb'])
        self.assertEqual(out['f'], ['rack.glb', 'm1.glb'])
        self.assertEqual(out['fhd'], ['hd/p_rack.glb', 'hd/p_m1.glb'])
        self.assertEqual(out['fnone'], ['rack.glb'])

    def test_merges(self):
        out = self.node("""const asm0 = G.assemble(V, 0, 'web'), asm1 = G.assemble(V, 1, 'web');
const on = G.mergeAssembly(asm0, V, 0, {}, [{from: '%s', slot: 'f0f0f0f0', part: '%s'}], R, 'web');
const off = G.mergeAssembly(asm1, V, 1, {}, [{from: '%s', slot: '050257b2', part: '%s'}], R, 'web');
const own = on.files.find(f => f.src.url.endsWith('/m1.glb'));
console.log(JSON.stringify({on: names(on), b: on.brackets, fit: !!own?.fit, off: names(off), ob: off.brackets}));""" % (B, LIGHT, B, LIGHT))
        self.assertEqual(out['on'], ['body.glb', 'rack.glb', 'bumr.glb', 'seat.glb', 'lamp.glb', 'm1.glb'])
        self.assertEqual(out['b'], ['m1'])
        self.assertFalse(out['fit'])                                          # this car's own bracket: in its own place
        # the light goes in the towing slot over the hitch: the hitch's bracket off, the light's on
        self.assertNotIn('hitch.glb', out['off'])
        self.assertNotIn('m3.glb', out['off'])
        self.assertIn('m1.glb', out['off'])
        self.assertEqual(out['ob'], ['m1'])

    def test_late_piece_on_the_whole_car_file(self):
        out = self.node("console.log(JSON.stringify({hd: names(G.assemble(V, 0, 'hd')), web: names(G.assemble(V, 0, 'web'))}));")
        self.assertEqual(out['hd'], ['hd/0.glb', 'hd/p_seat.glb'])
        self.assertIn('seat.glb', out['web'])


def names_of(a):
    return [f['src']['url'].rsplit('/', 1)[-1] for f in a['files']]


@unittest.skipUnless(shutil.which('node') and shutil.which('git'), 'Node.js or git is not installed')
class ReleasedViewer(unittest.TestCase):
    """The live 3D assets are read by the released app: the 1.56.0 garage3d.js must ignore the bracket entries."""
    def test_156_ignores_brackets(self):
        r = subprocess.run(['git', '-C', str(ROOT), 'show', 'v1.56.0:ui/garage3d.js'], capture_output=True, text=True, encoding='utf-8')
        if r.returncode:
            self.skipTest('no v1.56.0 tag here')
        import copy
        import tempfile
        sample = copy.deepcopy(SAMPLE)                 # as the export has them: every part with brackets has pieces
        del sample['vehicles'][A]['mods'][EMPTY], sample['vehicles'][A]['pieces']['m4']
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'garage3d.mjs'
            p.write_text(r.stdout, 'utf-8')
            out = run(p.as_uri(), """const all = [];
for (const h of [V, D]) for (const n of Object.keys(h.configs)) for (const t of ['web', 'hd']) {
  all.push(...names(G.assemble(h, n, t)));
  for (const [p, m] of Object.entries(h.mods)) all.push(...names(G.assemble(h, n, t, {mods: {[m.slot]: p}})));
}
for (const p of Object.keys(V.mods)) all.push(...names(G.foreignFiles(V, p, 'web')), ...names(G.partFiles(V, p).map(src => ({src}))));
console.log(JSON.stringify({all: [...new Set(all)], web: names(G.assemble(V, 0, 'web'))}));""", sample)
        self.assertFalse({'m1.glb', 'm2.glb', 'm3.glb', 'hd/p_m1.glb', 'hd/p_m2.glb', 'hd/p_m3.glb'} & set(out['all']))
        self.assertIn('seat.glb', out['web'])


class ThePage(unittest.TestCase):
    def test_parts_from_other_cars_pass_their_words(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        body = app[app.index('function geAsm('):app.index('const GE_PS_GRADE')]
        self.assertRegex(body, r"assemble\(src\.gv, src\.cfg, tier, \{mods: view, clear: [^}]*\), words\}\)")
        self.assertRegex(body, r"foreignFiles\([^;]*x\.part, asm\.tier, all\)")
        g3d = (ROOT / 'ui' / 'garage3d.js').read_text('utf-8')
        self.assertNotIn('—', g3d)
        self.assertTrue(re.search(r'export function bracketsFor\(v, owners, words\)', g3d))


if __name__ == '__main__':
    unittest.main()
