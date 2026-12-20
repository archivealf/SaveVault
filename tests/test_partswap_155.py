# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Mod shop's Parts from other cars (engine/garage.py PARTS FROM OTHER CARS, 1.55.0; EXPERIMENTAL, not tested on a
PS5).

Checked here: the generated mount tables (engine/garagepartswap.py: one slot per word, rims on the wheel bone, every
model with slots has a skeleton); the grades (fits, may not show, unsupported, own); the refusals (Experimental off, a
tracker, a word that is no part, a part of another slot, a slot the car hasn't got, a slot named twice, the shop's
shared parts, null, a street record); a round trip on a copy of a real save (several slots at once, read back word by
word and row by row, applied again a no-op, the slot read with the other model's part in it so a second part replaces
it, read()'s "other", back to the stock and to an own part with MODS); that game-written saves read as before (no
slot of theirs holds another model's part); the catalogue the page reads; the 3D side (garage3d.js clear and
foreignFiles) and the page's request."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import garagemods as gm
import garagepartswap as gps
import money
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
J = garage.J
M32 = 0xffffffff
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked Comet S2, '80 Impaler, Chavos XS, '72 Tulip
COMET = 0xf01edcde                       # its record id in A6a
HAVE = os.path.exists(GAME)
GAMEFILES = pathlib.Path('/home/helm/sandbox/gamefiles')


def view(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


def parts(model, donor):
    return garage.partswap_catalogue(fl.hexid(J(model)), fl.hexid(J(donor)))['parts']


class Tables(unittest.TestCase):
    def test_slots(self):
        self.assertIn('bumper_f', gps.SLOTS)
        self.assertIn('rims', gps.SLOTS)
        self.assertIn('livery', gps.SLOTS)
        for s in gps.SLOTS:
            self.assertIn(s, gm.LABELS)
            self.assertNotIn(s, gm.SHARED)
            self.assertNotIn(s, gm.NOT_3D)
        self.assertNotIn('plate_position', gps.SLOTS)
        self.assertNotIn('engine', gps.SLOTS)

    def test_one_slot_per_word_and_no_tracker(self):
        slot_of, donor = garage._swap_index()
        self.assertGreater(len(slot_of), 5000)
        seen = {}
        for mh in gm.MODS:
            for s, d in gm.slots(mh).items():
                if s in gps.SLOTS:
                    for w in d['options']:
                        if w in slot_of:
                            self.assertEqual(seen.setdefault(w, s), s, hex(w))
                            self.assertEqual(slot_of[w], s)
        for w in garage.PARTSWAP_NEVER | {J('null'), 0}:
            self.assertNotIn(w, slot_of)
        self.assertFalse(set(slot_of) & set(gm.LOOSE_SLOT))           # the shop's shared parts are MODS'
        self.assertTrue(all(w in slot_of for w in gps.MOUNT))
        self.assertTrue(all(mh in gm.MODS for mh in donor.values()))

    def test_mounts(self):
        wheel = J('wheel_lf')
        for w, s in garage._swap_slot_of().items():
            if s == 'rims':
                self.assertEqual(gps.MOUNT[w], frozenset({wheel}))      # rims go on the wheels
        self.assertNotIn(0, gps.BONES)
        self.assertEqual(set(gps.SKELETON), set(gm.MODS))
        self.assertIn(wheel, gps.known(J('comet7')))
        self.assertIn(J('bumper_f'), gps.known(J('comet7')))
        self.assertEqual(gps.known(0x12345678), frozenset())

    @unittest.skipUnless((GAMEFILES / 'web3d' / 'manifest.json').exists(), 'the game files are not on this machine')
    def test_generated_file_is_current(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_garagepartswap.py'),
                            str(GAMEFILES / 'out/vehicles/vehicles/vehicles.json'), str(GAMEFILES / 'web3d/manifest.json'), '--check'],
                           capture_output=True, text=True, timeout=900)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Grades(unittest.TestCase):
    def test_grades(self):
        comet = J('comet7')
        g = {x['part']: x for x in parts('comet7', 'ganado')}
        self.assertEqual(garage.partswap_grade(comet, J('ganado_bumf_01')), ('fits', None))
        self.assertEqual(g[fl.hexid(J('ganado_bumf_01'))]['grade'], 'fits')
        own = gm.slots(comet)['bumper_f']['options'][0]
        self.assertEqual(garage.partswap_grade(comet, own), ('own', None))
        self.assertNotIn(fl.hexid(own), g)                                # the car's own parts are MODS'
        self.assertEqual(garage.partswap_grade(comet, 0x12345678), ('unsupported', 'not_a_part'))
        self.assertEqual(garage.partswap_grade(comet, J('advanced_tracker')), ('unsupported', 'not_a_part'))
        # every grade the page shows comes with its reason; a slot the Comet hasn't got is unsupported
        kinds = {(x['grade'], x['why']) for x in g.values()}
        self.assertTrue({('fits', None), ('mayNotShow', 'mount_unknown'), ('unsupported', 'no_slot')} <= kinds, kinds)
        for x in g.values():
            if x['grade'] == 'unsupported':
                self.assertNotIn(x['slot'], gm.slots(comet))
            else:
                self.assertIn(x['slot'], gm.slots(comet))
        # a livery made only of stickers has no known mount
        liv = [x for x in g.values() if x['slot'] == 'livery']
        self.assertTrue(liv and all(x['grade'] == 'mayNotShow' for x in liv))

    def test_mount_missing(self):
        hits = [(mh, w) for mh in sorted(gm.MODS)[:60] for w, s in list(garage._swap_slot_of().items())[:3000]
                if garage.partswap_grade(mh, w) == ('mayNotShow', 'mount_missing')]
        self.assertTrue(hits)
        mh, w = hits[0]
        self.assertFalse(gps.MOUNT[w] <= gps.known(mh))

    def test_catalogue(self):
        c = garage.partswap_catalogue(fl.hexid(J('comet7')))
        self.assertEqual((c['experimental'], c['tested']), (True, False))
        self.assertIn('not tested on a PS5', c['note'])
        self.assertIn('backup', c['note'].lower())
        self.assertTrue(all(x['slot'] in gps.SLOTS for x in c['slots']))
        d = {x['model']: x for x in c['donors']}
        self.assertNotIn(fl.hexid(J('comet7')), d)
        self.assertGreater(d[fl.hexid(J('ganado'))]['parts'], d[fl.hexid(J('ganado'))]['fits'] - 1)
        with self.assertRaises(fl.FeatureError):
            garage.partswap_catalogue('zz')
        with self.assertRaises(fl.FeatureError):
            garage.partswap_catalogue(fl.hexid(J('comet7')), fl.hexid(J('comet7')))


@unittest.skipUnless(HAVE, 'the game-written save A6a is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-partswap155-')
        p = os.path.join(cls.tmp, 'A6a')
        shutil.copyfile(GAME, p)
        cls.b = open(p, 'rb').read()
        g = parts('comet7', 'ganado')
        cls.before = car(cls.b, COMET)
        pick = {}
        for x in g:                                       # one part of each grade it can take, in slots it has
            if x['grade'] != 'unsupported':
                pick.setdefault(x['slot'], x['part'])
        # and a rim of another model in place of the Comet's own (its row goes, as a bought rim's would)
        rim = next(w for w, s in garage._swap_slot_of().items()
                   if s == 'rims' and w not in gm.slots(J('comet7'))['rims']['options'])
        pick['rims'] = fl.hexid(rim)
        cls.pick = pick
        cls.unsupported = next(x for x in g if x['grade'] == 'unsupported')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def swap(self, set_, exp=True, key=COMET, **more):
        return dict({'partSwaps': [{'key': fl.hexid(key), 'set': set_}], 'experimental': exp}, **more)

    def refused(self, choice, code):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, choice)
        self.assertEqual(str(e.exception), code)

    def test_refusals(self):
        bump = fl.hexid(J('ganado_bumf_01'))
        self.refused(self.swap({'bumper_f': bump}, exp=False), 'experimental_only')
        self.refused(self.swap({'bumper_f': 'bcd8a25f'}), 'mod_tracker')                 # advanced tracker
        self.refused(self.swap({'bumper_f': '41c9fac3'}), 'mod_tracker')                 # the marker
        self.refused(self.swap({'bumper_f': '12345678'}), 'mod_unknown_part')            # any word: no
        self.refused(self.swap({'bumper_f': fl.hexid(J('null'))}), 'mod_unknown_part')
        self.refused(self.swap({'bumper_r': bump}), 'mod_wrong_slot')                    # a front bumper at the back
        self.refused(self.swap({'engine': fl.hexid(J('sport_statmod_engine4'))}), 'mod_wrong_slot')
        self.refused(self.swap({'bumper_f': None}), 'bad_request')                       # the stock is MODS'
        self.refused(self.swap({self.unsupported['slot']: self.unsupported['part']}), 'partswap_unsupported')
        # the shop's shared parts are MODS': a bike's shared rim on the Comet is refused here as it is there
        bike = next(w for w in gm.slots(J('sanchez'))['rims']['options'] if w in gm.LOOSE_SLOT)
        self.refused(self.swap({'rims': fl.hexid(bike)}), 'mod_unknown_part')
        self.refused(self.swap({'bumper_f': bump}, mods=[{'key': fl.hexid(COMET), 'set': {'bumper_f': None}}]), 'mod_slot_twice')
        self.refused({'partSwaps': [{'key': fl.hexid(COMET), 'set': {'bumper_f': bump}}, {'key': fl.hexid(COMET), 'set': {'spoiler': bump}}],
                      'experimental': True}, 'bad_request')
        self.refused({'partSwaps': [{'key': fl.hexid(COMET), 'set': {'bumper_f': bump}, 'from': 'x'}], 'experimental': True}, 'bad_request')
        self.refused(self.swap({'bumper_f': bump}, key=0x12345678), 'stale_item')
        # a car whose mods can't be changed (a street record, a car not parked ...) is left alone
        ro = next((c for c in garage.read(self.b)['vehicles'] if c.get('key') and not c.get('modEdit')), None)
        if ro:
            self.refused(self.swap({'bumper_f': bump}, key=int(ro['key'], 16)), 'read_only')

    def test_round_trip(self):
        v0, recs0 = view(self.b)
        out, log = garage.apply(self.b, self.swap(self.pick))
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['experimental'], log[0]['tested']), (True, False))
        self.assertTrue(log[0]['label'].startswith('Mods and parts from other cars (experimental)'))
        self.assertEqual(set(log[0]['partSwaps']), set(self.pick))
        s0, s1 = fl.Save(self.b), fl.Save(out)
        self.assertEqual({e[0] for e, a, b in zip(s0.ents, s0.secs, s1.secs) if a != b}, {money.SEC_INV, garage.SEC_VEH})
        # word by word: each slot's old word swapped in place or the part added at the end, nothing else
        v1, recs1 = view(out)
        idx = next(i for i, r in enumerate(recs0) if r[garage.K_REC_ID] & M32 == COMET)
        wa = list(garage.record_words(garage._record_raw(recs0[idx])))
        wb = list(garage.record_words(garage._record_raw(recs1[idx])))
        exp = list(wa)
        for s, w in self.pick.items():
            old = self.before['mods']['slots'][s]['part']
            if old is None:
                exp.append(int(w, 16))
            else:
                exp[exp.index(int(old, 16))] = int(w, 16)
        self.assertEqual(wb, exp)
        self.assertFalse(set(wb) & set(garage.TRACKER_WORDS) - set(wa))
        self.assertEqual([r for i, r in enumerate(recs0) if i != idx], [r for i, r in enumerate(recs1) if i != idx])
        # row by row: the changed slots' old rows out, no new row (another model's item names its own slot only)
        r = next(r for r in v0['vehicles'] if r['cols'][garage.V_KEY] & M32 == COMET)
        k0 = {(k['guid'], k['item'], k['slot']) for k in v0['kids'][r['guid']]}
        k1 = {(k['guid'], k['item'], k['slot']) for k in v1['kids'][r['guid']]}
        self.assertEqual(k1 - k0, set())
        gone = {(i, sl) for _, i, sl in k0 - k1}
        self.assertEqual(gone, {(int(x['item'], 16), J('slotid_vmod_comet7_base_%s' % s)) for s, x in self.before['mods']['slots'].items()
                                if s in self.pick and x['item']})
        self.assertTrue(gone)                                              # the Comet's own rim row
        self.assertEqual(len(v1['rows']), len(v0['rows']) - len(gone))
        # read back: each slot holds the part, unlocked, marked as another model's (the first model with it)
        after = car(out, COMET)
        self.assertTrue(after['modEdit'])
        donor = garage._swap_index()[1]
        for s, w in self.pick.items():
            self.assertEqual(after['mods']['slots'][s], {'part': w, 'item': None, 'locked': False, 'other': fl.hexid(donor[int(w, 16)])}, s)
        self.assertEqual(after['plate'], self.before['plate'])
        # applied again: nothing
        self.assertEqual(garage.apply(out, self.swap(self.pick)), (out, []))
        # another part from another car in the same slot replaces it (one word per slot, never two)
        bump2 = next(x['part'] for x in parts('comet7', 'impaler6') if x['slot'] == 'bumper_f' and x['grade'] != 'unsupported')
        out2, _ = garage.apply(out, self.swap({'bumper_f': bump2}))
        c2 = car(out2, COMET)
        self.assertEqual(c2['mods']['slots']['bumper_f']['part'], bump2)
        self.assertNotIn(self.pick['bumper_f'], c2['mods']['words'])
        self.assertEqual(len(c2['mods']['words']), len(after['mods']['words']))
        # back with MODS: the stock where some configuration leaves the slot empty, else one of the car's own parts
        sl = gm.slots(J('comet7'))
        back = {s: None for s in self.pick if sl[s]['nullable']}
        own = {s: fl.hexid(sl[s]['stock'][0] if sl[s]['stock'] else sl[s]['options'][0]) for s in self.pick if not sl[s]['nullable']}
        out3, _ = garage.apply(out, {'mods': [{'key': fl.hexid(COMET), 'set': {**back, **own}}], 'experimental': True})
        c3 = car(out3, COMET)
        for s in back:
            self.assertEqual(c3['mods']['slots'][s], {'part': None, 'item': None, 'locked': False})
        for s, w in own.items():
            self.assertEqual(c3['mods']['slots'][s]['part'], w)
            self.assertNotIn('other', c3['mods']['slots'][s])
        self.assertFalse(set(self.pick.values()) & set(c3['mods']['words']))

    def test_with_mods_in_one_edit(self):
        # a mod and a part from another car on the same car: one plan, one write
        sl = gm.slots(J('comet7'))
        spoiler = fl.hexid(sl['spoiler']['options'][-1])
        out, log = garage.apply(self.b, self.swap({'bumper_f': self.pick['bumper_f']}, mods=[{'key': fl.hexid(COMET), 'set': {'spoiler': spoiler}}]))
        self.assertEqual(len(log), 1)
        c = car(out, COMET)
        self.assertEqual(c['mods']['slots']['spoiler']['part'], spoiler)
        self.assertEqual(c['mods']['slots']['bumper_f']['part'], self.pick['bumper_f'])
        self.assertEqual(c['mods']['slots']['spoiler']['item'], fl.hexid(gm.ITEM[int(spoiler, 16)]))

    def test_an_own_part_is_a_mod(self):
        own = gm.slots(J('comet7'))['spoiler']['options'][-1]
        a, _ = garage.apply(self.b, self.swap({'spoiler': fl.hexid(own)}))
        b, _ = garage.apply(self.b, {'mods': [{'key': fl.hexid(COMET), 'set': {'spoiler': fl.hexid(own)}}], 'experimental': True})
        self.assertEqual(a, b)


class GameSavesReadAsBefore(unittest.TestCase):
    """Game-written saves hold no part of another model in a slot: reading a slot with the other models' parts too
    (_slot_words) changes nothing in them (checked over 34 decrypted saves, 330 cars, on the development machine)."""
    @unittest.skipUnless(os.path.isdir(SAVES), 'the saves are not on this machine')
    def test_no_other_parts(self):
        n = 0
        for f in sorted(os.listdir(SAVES)):
            p = os.path.join(SAVES, f)
            if not os.path.isfile(p) or f.endswith('_mod'):
                continue
            try:
                r = garage.read(open(p, 'rb').read())
            except Exception:
                continue
            for c in r.get('vehicles', ()):
                for s, x in ((c.get('mods') or {}).get('slots') or {}).items():
                    self.assertNotIn('other', x, (f, c['key'], s))
                    n += 1
        self.assertGreater(n, 100)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class ThreeD(unittest.TestCase):
    def node(self, body):
        src = (ROOT / 'ui' / 'garage3d.js').as_uri()
        sample = {'format': 'save-garage-web3d/1', 'mod_slots': {'e7a4b1f5': 'bumper_f', '5fbd8e4d': 'rims'}, 'vehicles': {
            'aaaaaaaa': {'body': [{'file': 'garage/a/body.glb', 'bytes': 100}],
                         'pieces': {'bf': {'file': 'garage/a/bf.glb', 'bytes': 10, 'role': 'part', 'part': '11110000'},
                                    'w@lf_lr': {'file': 'garage/a/w.glb', 'bytes': 20, 'role': 'wheel', 'part': '22220000'}},
                         'mods': {'11110000': {'slot': 'e7a4b1f5', 'pieces': ['bf'], 'hides': ['body/g1']},
                                  '22220000': {'slot': '5fbd8e4d', 'pieces': ['w@lf_lr'], 'hides': []}},
                         'configurations': {'0': {'parts': ['11110000', '22220000'], 'pieces': ['bf', 'w@lf_lr'], 'body_hidden': ['body/g1']}}},
            'bbbbbbbb': {'body': [{'file': 'garage/b/body.glb', 'bytes': 100}],
                         'pieces': {'xb': {'file': 'garage/b/xb.glb', 'bytes': 30, 'role': 'part', 'part': '33330000',
                                           'hd': {'file': 'hd/garage/b/xb.glb', 'bytes': 300}}},
                         'mods': {'33330000': {'slot': 'e7a4b1f5', 'pieces': ['xb'], 'hides': []}},
                         'decals': {'44440000': {'file': 'garage/b/d.glb', 'bytes': 5, 'slot': '805d8f10'}},
                         'configurations': {'0': {'parts': ['33330000'], 'pieces': ['xb']}}}}}
        script = ("const G = await import(%s);\nconst R = G.readGarage(%s, 'https://a.example/w/');\n"
                  "const urls = a => a.map(f => [f.src.url.replace('https://a.example/w/', ''), f.role, !!f.foreign, !!f.ref]);\n%s"
                  % (json.dumps(src), json.dumps(sample), body))
        r = nodescript.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_clear_and_foreign_files(self):
        out = self.node("""const A = R.aaaaaaaa, B = R.bbbbbbbb;
const a = G.assemble(A, 0, 'web', {clear: ['e7a4b1f5']}), w = G.assemble(A, 0, 'web', {clear: ['5fbd8e4d']});
console.log(JSON.stringify({a: urls(a.files), hidden: a.hidden, changed: a.changed, w: urls(w.files),
  f: urls(G.foreignFiles(B, '33330000', 'web')), hd: urls(G.foreignFiles(B, '33330000', 'hd')), d: urls(G.foreignFiles(B, '44440000')),
  none: G.foreignFiles(null, '33330000'), bad: G.foreignFiles(B, 'zz')}));""")
        # the car's own bumper comes off (its hidden body node back), nothing else changes
        self.assertEqual(out['a'], [['garage/a/body.glb', 'body', False, False], ['garage/a/w.glb', 'wheel', False, False]])
        self.assertEqual(out['hidden'], [])
        self.assertTrue(out['changed'])
        # wheels taken off stay as hidden references, so the other car's wheels go on their bones
        self.assertEqual(out['w'], [['garage/a/body.glb', 'body', False, False], ['garage/a/bf.glb', 'part', False, False], ['garage/a/w.glb', 'wheel', False, True]])
        self.assertEqual(out['f'], [['garage/b/xb.glb', 'part', True, False]])
        self.assertEqual(out['hd'], [['hd/garage/b/xb.glb', 'part', True, False]])
        self.assertEqual(out['d'], [['garage/b/d.glb', 'decal', True, False]])
        self.assertEqual((out['none'], out['bad']), ([], []))


class ThePage(unittest.TestCase):
    def test_request_and_labels(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        viewer = (ROOT / 'ui' / 'viewer3d.js').read_text('utf-8')
        # the request: partSwaps beside mods, a slot the mods name left to them, Experimental with them
        self.assertIn("...(partSwaps.length ? {partSwaps} : {})", app)
        self.assertIn("!(sl in (g.mods?.[key] || {}))", app)
        self.assertIn("Object.keys(g.swaps || {}).length ||", app)
        self.assertIn("/api/garage/partswap?model=", app)
        # every part shows its grade in words; the section says experimental, not tested on a PS5, keep a backup
        for t in ("fits: 'Fits'", "mayNotShow: 'May not show'", "unsupported: 'Can’t be fitted'",
                  'Experimental, not tested on a PS5: keep a backup of your save. A part made for another car may not show',
                  "save_partswap_unsupported"):
            self.assertIn(t, app)
        # an unsupported part has no Fit button
        self.assertIn("${x.grade === 'unsupported' ? '' : `<button", app)
        # the 3D view puts another car's part on this car's own bones
        self.assertIn('export function fitForeign(car)', viewer)
        self.assertIn('fitForeign(car);', viewer)
        for f in ('app.js', 'garage3d.js', 'viewer3d.js'):
            r = subprocess.run(['node', '--check', str(ROOT / 'ui' / f)], capture_output=True, text=True, encoding='utf-8', errors='replace') if shutil.which('node') else None
            if r:
                self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
