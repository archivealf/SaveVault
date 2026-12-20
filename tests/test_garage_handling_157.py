# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Car Editor Studio, 1.57.0 (garagefeel): HANDLING FROM OTHER CARS and the two READY-MADE PRESETS, after expcodes' My
Mods fork (github.com/expcodes/save-garage, my-mods 2740dc0, GPL-3.0), on Save Garage's own data:
ui/studio/studio-handling.json, built by tools/gen_studiohandling.py from the game's vehicle parts library and handling
records. Also the studio's look from the same comparison: the row notes on a second line, the lists with no name
folded, and the car views' background picker with the studio hall (viewer3d.js garageRoom, from the fork).

Checked here:
- the data: its format, the game's slots of each list, every option named and with a donor, the brakes left out (all
  of their options set 0), the steering option ae9699a7 in the steering list (the fork's [category, word] read the
  right way round), the special Elegy's carbon finishes each with its list and in it;
- the save: a handling option put on a parked car of a game-written save through mmSwaps (the Merge path) is in its
  record in place of the car's own option of that list, only the vehicle section changes, and doing it again changes
  nothing;
- in Node.js on the page's own code (the stubs of tests/test_garage_studiolists_157.py): the lists this car has none of
  in the Car tab, refused with Experimental off, put on as one Undo step with the car's own word of that list dropped,
  taken off when picked again; the ready-made presets (the carbon finishes through the Mod shop's list and in place of
  the car's own finish of a list it has no Mod shop slot for; tight turning as a handling option); the lists with no
  name folded under one row; the row notes on their own line;
- the studio hall: built in code, credited, a background choice beside the 3D quality, the game's room the default;
- the credit and the new strings in all 14 languages, with no em dash."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_garage_studiolists_157 as SL  # noqa: E402
import synth  # noqa: E402,F401  (adds engine/ to sys.path)
import featurelib as fl  # noqa: E402
import garage  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
DATA = ROOT / 'ui' / 'studio' / 'studio-handling.json'
LANGS = SL.LANGS
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked Comet S2 among others
COMET = 0xf01edcde
STEER = 'ae9699a7'

PREFIX = SL.SCRIPT[:SL.SCRIPT.index('eval(take("  // ---- EXPCODES\' FORK: CAR EDITOR STUDIO"')]
SCRIPT = PREFIX + r"""
eval(take("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO", '  function geEditor(s, plan) {') + `
  const s = {file: 'f'}, X = gaIndex();
  SD.state = 'ok';
  SD.d = {format: 'save-garage-studio-cars/1', slots: {}, names: {}, fit: {},
    cars: {aabbccdd: {o: {bumper_f: ['0000000a', '0000000b'], c0ffee01: ['00000f01'], c0ffee02: ['00000f02'], c0ffee03: ['00000f03']}, n: []},
      '11223344': {o: {bumper_f: ['0000000b', '0000000e']}, n: []}}};
  // the handling data: a steering list the car lacks, an "engine" list on a slot it has (bumper_f: left out), carbon
  HD.state = 'ok';
  HD.d = {format: 'save-garage-studio-handling/1', kinds: {steer: {cat: '4c41a65e', words: ['5eee0002', 'ae9699a7'], also: ['5eee0001']},
      engine: {cat: joaat('bumper_f'), words: ['0e000001'], also: []}},
    words: {'5eee0002': ['steer', '11223344', 'Steering angle 54°'], ae9699a7: ['steer', '11223344', 'Steering angle 75°'], '0e000001': ['engine', '11223344', 'Engine Upgrade Stage 1']},
    presets: {elegyFinishes: {model: '11223344', words: [['000000a1', 'ca700001'], ['0ca7b0d1', 'ca700002'], ['0ca7f001', 'ca700003']],
      cats: {ca700001: ['000000a1', '000000a3'], ca700002: ['0ca7b0d1', '0ca7b0d2'], ca700003: ['0ca7f001']}},
      tightTurning: {model: '11223344', kind: 'steer', word: 'ae9699a7', name: 'Steering angle 75°'}}};
  car.v.mods.words.push('5EEE0001', '0CA7B0D2');            // the car's own steering option and a finish of a list without a slot
  stAct({dataset: {act: 'st-enter'}});
  // the Car tab: only the lists the car has none of; with Experimental off, the note and nothing written
  EXP = false; ST.cat = 'car';
  let h = stEditor(s, {});
  assert.match(h, /Handling from other cars/);
  assert.match(h, /data-act="st-hmv" data-k="steer"/); assert.doesNotMatch(h, /data-k="engine"/);
  // the car's own steering option (one the list doesn't show) reads On
  assert.match(h, /class="st-row is-mod" data-act="st-hmv" data-k="steer"[^>]*><span class="st-row-n">Steering angle<\\/span><span class="st-row-v" data-no-i18n>On</);
  stAct({dataset: {act: 'st-hmv', k: 'steer'}});
  h = stEditor(s, {});
  assert.match(h, /data-act="st-hmv-pick" data-k="steer" data-w="ae9699a7"[^>]*disabled/);
  assert.match(h, /Turn on Experimental at the top/);
  stAct({dataset: {act: 'st-hmv-pick', k: 'steer', w: 'ae9699a7'}});
  assert.deepEqual(draft.mm, {});
  // on: the option in, the car's own steering word out; one Undo step; again: off
  EXP = true;
  const n0 = ST.hist.length;
  stAct({dataset: {act: 'st-hmv-pick', k: 'steer', w: 'ae9699a7'}});
  assert.deepEqual(draft.mm['00000001']['mg:h:steer'], {from: '11223344', slot: 'h:steer', part: 'ae9699a7', put: ['ae9699a7'], drop: ['5eee0001'], nodraw: true, mg: true, x: true, hand: 'steer'});
  assert.equal(ST.hist.length, n0 + 1); assert.equal(ST.toast.text, 'Steering angle: Steering angle 75°');
  h = stEditor(s, {}); assert.match(h, /class="st-opt is-on"[^>]*data-w="ae9699a7"/);
  ST.cat = 'merge'; h = stEditor(s, {}); assert.match(h, /On this car from other cars[\\s\\S]*?Steering angle 75°/); ST.cat = 'car';
  stAct({dataset: {act: 'st-hmv-pick', k: 'steer', w: 'ae9699a7'}});
  assert.deepEqual(draft.mm, {});
  stAct({dataset: {act: 'st-undo'}}); assert.ok(draft.mm['00000001']['mg:h:steer']);
  stAct({dataset: {act: 'st-undo'}}); assert.deepEqual(draft.mm, {});
  stAct({dataset: {act: 'st-hmv', k: ''}});
  // READY-MADE: carbon through the Mod shop's list (the hood finish has 000000a1) and in place of the car's own
  // finish of a list it has no slot for; a finish of a list the car carries nothing of is left out. Tight turning
  ST.cat = 'presets'; h = stEditor(s, {});
  assert.match(h, /Ready-made/); assert.match(h, /data-act="st-pre-apply" data-id="b-elegy-carbon"/); assert.match(h, /data-act="st-hmv-pick" data-k="steer" data-w="ae9699a7"/);
  stAct({dataset: {act: 'st-pre-apply', id: 'b-elegy-carbon'}});
  assert.equal(draft.mods['00000001'].respray_ext_bonnet, '000000a1');
  assert.deepEqual(draft.mm['00000001']['mg:f:ca700002'], {from: '11223344', slot: 'f:ca700002', part: '0ca7b0d1', put: ['0ca7b0d1'], drop: ['0ca7b0d2'], nodraw: true, mg: true, x: true});
  assert.equal(draft.mm['00000001']['mg:f:ca700003'], undefined);
  assert.match(ST.toast.text, /left out: 1/);
  stAct({dataset: {act: 'st-undo'}}); assert.deepEqual(draft.mm, {}); assert.equal(draft.mods['00000001'], undefined);
  // the lists with no name: folded under one row (three of them), open on a click
  let found = '';
  for (const c of ['body', 'more', 'lights', 'interior', 'wheels', 'paint']) { ST.cat = c; const x = stEditor(s, {}); if (x.includes('data-act="st-fold"')) { found = x; break; } }
  assert.ok(found, 'no fold row'); assert.match(found, /aria-expanded="false"/); assert.doesNotMatch(found, /data-slot="c0ffee02"/);
  assert.match(found, /<span>Lists with no name<\\/span><span class="st-only">3 · Experimental<\\/span>/);
  stAct({dataset: {act: 'st-fold'}});
  h = stEditor(s, {}); assert.match(h, /aria-expanded="true"/); assert.match(h, /data-slot="c0ffee02"/);
  assert.match(h, /<span class="st-row-t">Unnamed list c0ffee02<\\/span><span class="st-row-tags">/);
  console.log('ok');
`);
"""


class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATA.read_text('utf-8'))

    def test_shape(self):
        d = self.d
        self.assertEqual(d['format'], 'save-garage-studio-handling/1')
        cats = {'steer': '4c41a65e', 'profile': 'fb1f80ff', 'traction': '40665bb5', 'engine': '1324c9da', 'intake': 'ba5dedee',
                'induction': 'da2aa669', 'susp': 'e6de018f', 'suspFront': '5dabd1fe', 'suspRear': 'd2ba6a19'}
        self.assertEqual({k: v['cat'] for k, v in d['kinds'].items()}, cats)
        self.assertNotIn('brakes', d['kinds'])               # every brake option sets 0: nothing to show
        for k, v in d['kinds'].items():
            self.assertTrue(v['words'])
            self.assertFalse(set(v['words']) & set(v['also']))
            for w in v['words']:
                kind, donor, name = d['words'][w]
                self.assertEqual(kind, k)
                self.assertRegex(donor, r'^[0-9a-f]{8}$')
                self.assertTrue(name and '—' not in name, (w, name))
        self.assertEqual(sum(len(v['words']) for v in d['kinds'].values()), len(d['words']))

    def test_steering_option_the_right_way_round(self):
        # the fork's item was [category, word]: word 2929105319 = ae9699a7, category 1279370846 = 4c41a65e
        self.assertEqual('%08x' % 2929105319, STEER)
        self.assertEqual('%08x' % 1279370846, self.d['kinds']['steer']['cat'])
        self.assertIn(STEER, self.d['kinds']['steer']['words'])
        self.assertEqual(self.d['words'][STEER][2], 'Steering angle 75°')        # 1.31 radians
        t = self.d['presets']['tightTurning']
        self.assertEqual((t['kind'], t['word']), ('steer', STEER))

    def test_elegy_finishes(self):
        e = self.d['presets']['elegyFinishes']
        self.assertEqual(e['model'], '0bba2261')
        self.assertEqual(len(e['words']), 19)
        for w, c in e['words']:
            self.assertIn(w, e['cats'][c])
        # 15 of the fork's 21 words are the special Elegy's; the other six are on no Elegy configuration or are not
        # the carbon finish (tools/gen_studiohandling.py PRESETS)
        fork = {'%08x' % w for w in (1027133860, 1264666044, 1212404026, 431163199, 3537082657, 3930475215, 1834293344,
                                     3560464497, 2538600442, 71982189, 393277819, 2493820119, 2048855572, 330577455,
                                     4148090152, 3969143582, 4044264978, 2477838379, 3232034183, 3634653217, 3252214229)}
        self.assertEqual(len(fork & {w for w, _ in e['words']}), 15)

    def test_generator_documents_its_inputs(self):
        src = (ROOT / 'tools' / 'gen_studiohandling.py').read_text('utf-8')
        for word in ('INPUTS', 'data.rpf@1c396010', 'data.rpf@1c35b000', 'packs.rpf', 'expcodes', 'PRESETS', 'NAMING'):
            self.assertIn(word, src)


@unittest.skipUnless(os.path.exists(GAME), 'the research saves are not on this machine')
class SaveWrite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = open(GAME, 'rb').read()
        cls.before = next(c for c in garage.read(cls.b)['vehicles'] if c['key'] == fl.hexid(COMET))
        d = json.loads(DATA.read_text('utf-8'))
        kw = set(d['kinds']['steer']['words']) | set(d['kinds']['steer']['also'])
        cls.drop = [w for w in cls.before['mods']['words'] if w.lower() in kw]

    def choice(self):
        return {'mmSwaps': [{'key': fl.hexid(COMET), 'put': [STEER], 'drop': self.drop}], 'experimental': True}

    def test_put_on_through_merge(self):
        self.assertTrue(self.before['modEdit'])
        out, log = garage.apply(self.b, self.choice())
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['experimental'], log[0]['tested']), (True, False))
        s0, s1 = fl.Save(self.b), fl.Save(out)
        self.assertEqual({e[0] for e, a, c in zip(s0.ents, s0.secs, s1.secs) if a != c}, {garage.SEC_VEH})
        after = next(c for c in garage.read(out)['vehicles'] if c['key'] == fl.hexid(COMET))
        words = [w.lower() for w in after['mods']['words']]
        self.assertIn(STEER, words)
        for w in self.drop:
            self.assertNotIn(w.lower(), words)
        # the rest of the record's words stay
        self.assertEqual(set(words) - {STEER}, {w.lower() for w in self.before['mods']['words']} - {w.lower() for w in self.drop})

    def test_again_is_a_no_op(self):
        out, _ = garage.apply(self.b, self.choice())
        self.assertEqual(garage.apply(out, self.choice()), (out, []))


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Behaviour(unittest.TestCase):
    def test_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:] + r.stdout[-2000:])
        self.assertEqual(r.stdout.strip().splitlines()[-1], 'ok')


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')
        cls.viewer = (ROOT / 'ui' / 'viewer3d.js').read_text('utf-8')

    def test_studio_hall(self):
        v = self.viewer
        self.assertIn('function garageRoom(', v)
        self.assertIn("expcodes' fork", v[v.index('THE STUDIO HALL'):v.index('function garageRoom(')])
        self.assertIn("const HALL_SRC = {url: 'built:hall'", v)
        self.assertIn('export function backdropStyle()', v)
        # the game's room stays the default; the hall has its own light
        self.assertIn("localStorage.getItem(BD_KIND) === 'hall' ? 'hall' : 'room'", v)
        self.assertIn('const HALL_LOOK = {', v)
        self.assertIn("get bdL() { return this.bdSrc === HALL_SRC ? HALL_LOOK : super.bdL; }", v)
        # nothing fetched for it
        hall = v[v.index('function garageRoom('):v.index('export class Showroom')]
        self.assertNotIn('fetch(', hall)

    def test_background_picker(self):
        a = self.app
        self.assertIn("const M3D_BDS = [['room', 'Game garage'], ['hall', 'Studio hall'], ['plain', 'Plain']];", a)
        self.assertIn('${m3dQualitySel()}${m3dBackdropSel()}', a)
        self.assertIn("if (el.dataset.m3bd !== undefined) { m3dBackdropPick(el.value); return; }", a)

    def test_credit(self):
        credits = (ROOT / 'CREDITS.md').read_text('utf-8')
        self.assertIn('studio hall', credits)
        self.assertIn('Handling from other cars', credits)
        self.assertIn("expcodes' fork", self.app[self.app.index('HANDLING FROM OTHER CARS, from'):][:300])

    def test_strings_in_all_thirteen_languages(self):
        new = {'Background', 'Game garage', 'Studio hall', 'Plain', 'Lists with no name', 'Handling from other cars', 'Ready-made',
               'Steering angle', 'Grip and drag', 'Tyre grip type', 'Engine upgrade', 'Air intake', 'Turbo and supercharger',
               'Ride height, whole car', 'Ride height, front', 'Ride height, rear', 'Tight turning', 'Carbon like the game’s special Elegy',
               'Pick the one that is on again to go back to factory.', 'That is a vehicle code. Preset codes start with SGP.'}
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (lang, s))
                self.assertNotIn('—', d[s])


if __name__ == '__main__':
    unittest.main()
