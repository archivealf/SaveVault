# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""callcar-158 (Discord thread 1580912338524053585, 1.57.0, likely PS5): "some of the cars that I added into the game
can't be called through ScooterBros. They are normal cars. The car isn't there, another car is, and the registration
on that car has disappeared. The car that no longer had a registration was a car I already had."

garage.py RECORD NUMBERS: the 16-bit number in a record's bytes 24-25 is the vehicle's own (the game keeps it with the
car, in its street records too, and never writes two records with one nonzero number). Up to 1.57.0 an add copied a
donor record's number as it was (every added car of a donor model, the Comet S2, Toros, '70 Ganado, '72 Tulip and 35
more, carried the number of the car the donor came from, which other editors and shared saves spread to other players'
saves), and a built record took its record id's number unchecked. Since 1.58.0 every record an add writes gets a
number no record of the save has, and "renumber" (experimental) gives each added car of an existing clash its own.
These tests check that on synthetic saves (two cars of one donor model, a game car and a street record already holding
the donor's number, a replace in the same edit) and on corpus saves when present, the repair and its refusals, the
Your garages card and its 14 strings in 14 languages."""
import json
import pathlib
import shutil
import struct
import sys
import unittest
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401 (puts engine/ on the path)
import nodescript
import featurelib as fl
import garage as g
import money
import test_garage_plates as gpt
import test_garage_upgrades as tu
from test_garage_addcar_157 import with_compendium, pids

M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
COMET, TOROS, TULIP = '%08x' % g.J('comet7'), '%08x' % g.J('toros'), '%08x' % g.J('tulip')
SYNTH_NUMBER = 0x1234                                   # the number test_garage_plates.record writes in every record


def records(b):
    return fl.payload(fl.Save(b).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]


def numbers(b):
    """[(record id, number)] of every record, in the save's order."""
    return [(r[g.K_REC_ID] & M32, g._record_num(g._record_raw(r))) for r in records(b)]


def donor_number(model):
    d = g._donor(g.J(model), False)
    assert d.get('kind') != 'stock', model
    return g._record_num(bytes.fromhex(d['hex']))


def set_numbers(b, want):
    """b with record `key` numbered want[key] (bytes 24-25 and the CRC, as a game record would hold it)."""
    s = fl.Save(b)
    vt = s.text(g.SEC_VEH)
    recs = fl.payload(vt, g.SEC_VEH)[g.K_RECORDS]
    raws = [{'index': i, 'raw': g._with_number(g._record_raw(r), want[r[g.K_REC_ID] & M32])[0]}
            for i, r in enumerate(recs) if r[g.K_REC_ID] & M32 in want]
    vt2, _ = g._write_record_edits(vt, recs, [], [], raws=raws)
    s.set_text(g.SEC_VEH, vt2)
    return s.build()


def with_street_record(b, key, number, model='comet7', plate=b'BN8  21X'):
    """b with one more record that no row names, in the street form: the record the game keeps of a car out in the
    world (439 such records in the corpus saves), numbered `number`."""
    s = fl.Save(b)
    recs = list(records(b))
    raw = g._with_number(gpt.record(plate=plate, street=True, spec=model), number)[0]
    rows = [(r[g.K_REC_ID], r[g.K_REC_CRC], bytes(r[g.K_REC_BYTES]['$data'])) for r in recs] + [(key, zlib.crc32(raw) & M32, raw)]
    s.set_text(g.SEC_VEH, gpt.section(rows))
    return s.build()


def clash_free(b):
    """No two records of the save share a nonzero number."""
    ns = [n for _k, n in numbers(b) if n]
    return len(ns) == len(set(ns))


class Adds(unittest.TestCase):
    """Every record an add writes gets a number of its own (RECORD NUMBERS)."""

    def empty(self, cars=()):
        return with_compendium(tu._make_garage_save(list(cars)))

    def test_the_donor_number_is_what_157_copied(self):
        # the proven gap: a donor model's record carries the number of the car the donor came from
        self.assertEqual(donor_number('comet7'), 2251)
        self.assertEqual(donor_number('toros'), 7606)
        self.assertEqual(donor_number('ganado'), 42036)

    def test_two_cars_of_a_donor_model_get_two_numbers(self):
        b = self.empty()
        p2, _p1 = pids(b)
        out, log = g.apply(b, {'add': [{'model': COMET, 'spot': '%08x:0' % p2}, {'model': COMET, 'spot': '%08x:1' % p2}]})
        added = [n for k, n in numbers(out)[-2:]]
        self.assertEqual(len(added), 2)
        self.assertNotEqual(added[0], added[1])
        self.assertNotIn(2251, added)                   # 1.57.0 wrote 2251 in both
        self.assertTrue(all(added))
        self.assertTrue(clash_free(out))
        self.assertEqual(g.read(out)['numberClashes']['count'], 0)

    def test_the_number_of_a_game_car_already_there_is_never_taken(self):
        b = set_numbers(self.empty([{'model': 'comet7', 'spot': 0, 'key': 0x1001}]), {0x1001: 2251})
        out, log = g.apply(b, {'add': [{'model': COMET, 'spot': '%08x:1' % pids(b)[0]}]})
        self.assertEqual(numbers(out)[0], (0x1001, 2251))   # the player's own car keeps its number
        self.assertNotEqual(numbers(out)[-1][1], 2251)
        self.assertTrue(clash_free(out))

    def test_the_number_of_a_car_out_in_the_world_is_never_taken(self):
        b = with_street_record(self.empty(), 0x2002, 7606, model='toros', plate=b'HY1  97P')
        out, log = g.apply(b, {'add': [{'model': TOROS}]})
        self.assertNotEqual(numbers(out)[-1][1], 7606)
        self.assertEqual([n for k, n in numbers(out) if k == 0x2002], [7606])
        self.assertTrue(clash_free(out))

    def test_a_built_record_steps_off_a_number_in_use(self):
        taken = {g._record_number(0xdeadbeef)}
        n = g._fresh_number(0xdeadbeef, taken)
        self.assertNotEqual(n, g._record_number(0xdeadbeef))
        self.assertTrue(n and n in taken)
        self.assertEqual(n, g._fresh_number(0xdeadbeef, {g._record_number(0xdeadbeef)}))   # the same edit, the same number
        self.assertEqual(g._fresh_number(0xdeadbeef, set()), g._record_number(0xdeadbeef))  # free: the record id's own

    def test_a_built_record_takes_a_free_number_in_a_full_save(self):
        b = self.empty([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])
        out, log = g.apply(b, {'add': [{'model': TULIP}]})
        self.assertNotIn(numbers(out)[-1][1], {n for _k, n in numbers(b)})
        self.assertTrue(numbers(out)[-1][1])

    def test_a_replace_and_an_add_in_one_edit(self):
        b = set_numbers(self.empty([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}]), {0x1001: 2251})
        p2, _p1 = pids(b)
        out, log = g.apply(b, {'replace': [{'key': '00001001', 'model': COMET}], 'add': [{'model': COMET, 'spot': '%08x:1' % p2}]})
        ns = [n for _k, n in numbers(out)]
        self.assertEqual(len(ns), 2)
        self.assertNotIn(2251, ns)
        self.assertTrue(clash_free(out))

    def test_only_the_number_differs_from_the_donor(self):
        b = self.empty()
        out, log = g.apply(b, {'add': [{'model': COMET}]})
        raw = g._record_raw(records(out)[-1])
        d = g._donor(g.J('comet7'), False)
        want, _crc = g._record_raw_bytes(d, None, g._record_footer(records(b)), records(out)[-1][g.K_REC_ID] & M32)
        self.assertEqual(raw[:24] + raw[26:], want[:24] + want[26:])
        self.assertEqual(zlib.crc32(raw) & M32, records(out)[-1][g.K_REC_CRC] & M32)

    def test_the_rhino_tank_keeps_its_zero(self):
        # the PS5-tested Rhino Tank donor is numbered 0, no identity: it goes in byte for byte as before
        self.assertEqual(g._record_num(bytes.fromhex(g._donor(g.J('rhino'), False)['hex'])), 0)

    def test_applying_the_add_again_changes_nothing(self):
        b = self.empty()
        p2, _p1 = pids(b)
        out, _ = g.apply(b, {'add': [{'model': COMET, 'spot': '%08x:0' % p2}]})
        out2, _ = g.apply(out, {'add': [{'model': COMET, 'spot': '%08x:0' % p2}]})
        self.assertEqual(out2, out)


class Repair(unittest.TestCase):
    """read() numberClashes and "renumber" (EXPERIMENTAL)."""

    def two(self, plates=(b'EN4  76T', b'EN4  76T')):
        # two parked cars of one record number, as two 1.57.0 adds of one donor model leave them
        b = with_compendium(tu._make_garage_save([{'model': 'comet7', 'spot': 0, 'key': 0x1001, 'plate': plates[0]},
                                                  {'model': 'comet7', 'spot': 1, 'key': 0x1002, 'plate': plates[1]}]))
        return set_numbers(b, {0x1001: 2251, 0x1002: 2251})

    def test_read_lists_the_clash(self):
        nc = g.read(self.two())['numberClashes']
        self.assertEqual(nc['count'], 1)
        self.assertTrue(nc['experimental'])
        self.assertFalse(nc['tested'])
        (c,) = nc['groups']
        self.assertEqual(c['number'], 2251)
        self.assertEqual([(m['key'], m['kind'], m['renumber']) for m in c['members']],
                         [('00001001', 'car', False), ('00001002', 'car', True)])
        self.assertEqual(c['members'][0]['label'], 'Comet S2')
        self.assertEqual(c['members'][0]['plate'], 'EN4  76T')

    def test_renumber_changes_only_the_number_and_the_crc(self):
        b = self.two()
        out, log = g.apply(b, {'renumber': 'all', 'experimental': True})
        before, after = records(b), records(out)
        self.assertEqual(before[0], after[0])
        r0, r1 = g._record_raw(before[1]), g._record_raw(after[1])
        self.assertEqual(r0[:24] + r0[26:], r1[:24] + r1[26:])
        self.assertNotEqual(g._record_num(r1), 2251)
        self.assertTrue(clash_free(out))
        self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV))
        self.assertEqual([x['step'] for x in log], ['renumber'])
        self.assertEqual((log[0]['key'], log[0]['from'], log[0]['experimental'], log[0]['tested']), ('00001002', 2251, True, False))
        self.assertEqual(g.read(out)['numberClashes'], {'groups': [], 'count': 0, 'experimental': True, 'tested': False})
        out2, log2 = g.apply(out, {'renumber': 'all', 'experimental': True})
        self.assertEqual((out2, log2), (out, []))          # again: nothing to change

    def test_renumber_needs_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.two(), {'renumber': 'all'})
        self.assertEqual(str(e.exception), 'experimental_only')

    def test_bad_requests(self):
        for bad in ('some', 7, {'x': 1}, [0], ['zz']):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.two(), {'renumber': bad, 'experimental': True})
            self.assertEqual(str(e.exception), 'bad_request', bad)

    def test_by_record_id(self):
        b = self.two()
        out, log = g.apply(b, {'renumber': ['00001002'], 'experimental': True})
        self.assertTrue(clash_free(out))
        with self.assertRaises(fl.FeatureError) as e:          # the car that keeps its number
            g.apply(b, {'renumber': ['00001001'], 'experimental': True})
        self.assertEqual(str(e.exception), 'read_only')
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(b, {'renumber': ['0000beef'], 'experimental': True})
        self.assertEqual(str(e.exception), 'stale_item')
        self.assertEqual(g.apply(out, {'renumber': ['00001002'], 'experimental': True})[0], out)   # no clash left

    def test_the_car_with_save_garages_plate_changes(self):
        b = self.two(plates=(g.DONOR_BYTES, b'BN8  21X'))
        (c,) = g.read(b)['numberClashes']['groups']
        self.assertEqual([(m['key'], m['renumber']) for m in c['members']], [('00001001', True), ('00001002', False)])

    def test_a_street_record_keeps_its_number(self):
        b = with_compendium(tu._make_garage_save([{'model': 'comet7', 'spot': 0, 'key': 0x1001}]))
        b = with_street_record(set_numbers(b, {0x1001: 2251}), 0x2002, 2251)
        (c,) = g.read(b)['numberClashes']['groups']
        self.assertEqual([(m['key'], m['kind'], m['renumber']) for m in c['members']],
                         [('00001001', 'car', True), ('00002002', 'unnamed', False)])
        out, log = g.apply(b, {'renumber': 'all', 'experimental': True})
        self.assertEqual([n for k, n in numbers(out) if k == 0x2002], [2251])
        self.assertNotEqual([n for k, n in numbers(out) if k == 0x1001], [2251])
        self.assertTrue(clash_free(out))

    def test_renumber_then_add_in_one_edit(self):
        b = self.two()
        out, log = g.apply(b, {'renumber': 'all', 'experimental': True, 'add': [{'model': TULIP}]})
        self.assertEqual([x['step'] for x in log if x.get('step') in ('renumber', 'vehicle')], ['renumber', 'vehicle'])
        self.assertTrue(clash_free(out))

    def test_synthetic_saves_number_every_record_alike(self):
        # tests elsewhere build records numbered 0x1234: they read as a clash, which nothing writes unless asked
        b = with_compendium(tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001},
                                                  {'model': 'tulip', 'spot': 1, 'key': 0x1002}]))
        self.assertEqual(g.read(b)['numberClashes']['groups'][0]['number'], SYNTH_NUMBER)
        out, _ = g.apply(b, {'add': [{'model': COMET}]})
        self.assertNotEqual(numbers(out)[-1][1], SYNTH_NUMBER)


CORPUS = [
    # the owner's game-written save (Comet S2 2251, story Ganado 42036, '72 Tulip 49110: the donors' own cars)
    pathlib.Path('/home/helm/projects/gta-6-save/research_scratch/features/saves/A6a'),
    # a game-written save holding 1.5x adds that share numbers with the cars and street records they were copied from
    pathlib.Path('/home/helm/projects/gta-6-save/save-garage/data/consoles/C0151B94DE35/sessions/20261201-234123/dec/'
                 'sdimg_SAVEDATASARC0006/SARC0006'),
    pathlib.Path('/home/helm/sandbox/release-153-ps5-r2/work/after/sdimg_SAVEDATASARC0002/dec/sdimg_SAVEDATASARC0002/SARC0002'),
]


class Corpus(unittest.TestCase):
    def saves(self):
        got = [p for p in CORPUS if p.is_file()]
        if not got:
            self.skipTest('no corpus saves on this machine')
        return [(p, p.read_bytes()) for p in got]

    def test_adds_into_a_save_that_owns_the_donors_cars(self):
        for p, b in self.saves():
            r = g.read(b)
            if r.get('problem'):
                continue
            free = [x['id'] for x in r['spots'] if x['free'] and not x['experimental']]
            models = [COMET, COMET, '%08x' % g.J('ganado'), '%08x' % g.J('tulip2'), TOROS][:len(free)]
            if not models:
                continue
            before = {n for _k, n in numbers(b)}
            out, log = g.apply(b, {'add': [{'model': m, 'spot': free[i]} for i, m in enumerate(models)]})
            added = [n for _k, n in numbers(out)[len(numbers(b)):]]
            self.assertEqual(len(added), len(models), p)
            self.assertFalse(set(added) & before, p)
            self.assertEqual(len(set(added)), len(added), p)

    def test_the_repair_leaves_no_clash_it_can_fix(self):
        for p, b in self.saves():
            r = g.read(b)
            if not r.get('numberClashes', {}).get('count'):
                continue
            out, log = g.apply(b, {'renumber': 'all', 'experimental': True})
            self.assertEqual(len(log), r['numberClashes']['count'], p)
            self.assertEqual(g.read(out)['numberClashes']['count'], 0, p)
            self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV), p)
            kept = {m['key'] for c in r['numberClashes']['groups'] for m in c['members'] if not m['renumber']}
            old, new = dict(numbers(b)), dict(numbers(out))
            self.assertTrue(all(old[int(k, 16)] == new[int(k, 16)] for k in kept), p)


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const block = (a, b) => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf(b, i)); };
const esc = s => String(s), T = s => s, nf = {format: n => String(n)}, ic = () => '', riskTag = r => `[${r}]`;
let EXP = false;
const gaExpOn = () => EXP;
const D = {};
const gaDraft = () => D;
const S = {garage: {f: {numberClashes: {count: 0, groups: []}}}};
eval(block('  const GA_NUM = {', '  function gaNumberClash(').replace(/^  const /gm, 'var ') + grab('gaNumberClash'));
const out = {};
out.none = gaNumberClash({file: 'f'});
S.garage.f.numberClashes = {count: 1, experimental: true, tested: false, groups: [{number: 2251, members: [
  {key: '00001001', label: 'Comet S2', plate: 'BN8  21X', kind: 'car', renumber: false},
  {key: '00001002', label: 'Comet S2', plate: 'SAV  GAR', kind: 'car', renumber: true},
  {key: '00002002', label: 'Comet S2', plate: null, kind: 'unnamed', renumber: false}]}]};
out.off = gaNumberClash({file: 'f'});
EXP = true;
out.on = gaNumberClash({file: 'f'});
D.renumber = true;
out.staged = gaNumberClash({file: 'f'});
console.log(JSON.stringify(out));
"""

NEW_KEYS = [
    'Cars that share a record number',
    'Every vehicle in a save has a record number of its own. These added cars have the same number as another vehicle, '
    'the way earlier Save Garage versions and other editors added some cars. A player reports that ScooterBrothers then '
    'delivered the other car instead, and that car lost its plate.',
    'Give each its own number changes only that number in the added car’s record. The other vehicle keeps its number. '
    'Not tested on a PS5 yet: keep a backup, then call one of these cars once to check.',
    'Each added car listed here gets a number of its own when you save.',
    'Turn on Experimental at the top to use this.',
    'Gets its own number',
    'Keeps its number',
    'A car out in the world',
    'Shares its record with another car',
    '1 added car shares its record number with another vehicle.',
    '{0} added cars share their record number with another vehicle.',
    'Number {0}',
    'Leave the numbers',
    'Give each its own number',
]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_no_card_without_a_clash(self):
        self.assertEqual(self.out['none'], '')

    def test_the_card_says_what_and_shows_details(self):
        h = self.out['off']
        for k in (NEW_KEYS[0], NEW_KEYS[1], NEW_KEYS[2], NEW_KEYS[9], 'Show details', 'Number 2251', 'Comet S2 (SAV  GAR)',
                  'Gets its own number', 'Keeps its number', 'A car out in the world', '[experimental]'):
            self.assertIn(k, h)

    def test_the_button_needs_experimental(self):
        self.assertIn('data-act="ga-renumber"', self.out['off'])
        self.assertIn('disabled', self.out['off'])
        self.assertIn(NEW_KEYS[4], self.out['off'])
        self.assertNotIn('disabled', self.out['on'])
        self.assertNotIn(NEW_KEYS[4], self.out['on'])
        self.assertIn('Give each its own number', self.out['on'])

    def test_staged(self):
        self.assertIn(NEW_KEYS[3], self.out['staged'])
        self.assertIn('Leave the numbers', self.out['staged'])
        self.assertIn('aria-pressed="true"', self.out['staged'])


class PageSource(unittest.TestCase):
    app = UI.read_text(encoding='utf-8')

    def test_the_request_and_its_parts(self):
        self.assertIn("...(g.renumber ? {renumber: 'all'} : {})", self.app)
        self.assertIn('g.exp || unown.length || recover.length || giveStory.length || g.renumber ? {experimental: true}', self.app)
        self.assertIn("if (a === 'ga-renumber')", self.app)
        self.assertIn('gaGarages(s, plan) + gaNumberClash(s) + gaTracker(s)', self.app)
        self.assertIn('(g?.renumber ? 1 : 0)', self.app)
        self.assertIn("String(e.renumber || '')", self.app)
        self.assertIn('if (g.renumber && (!(S.garage[file]?.numberClashes?.count > 0) || !gaExpOn(file))) delete g.renumber;', self.app)


class Translations(unittest.TestCase):
    def test_every_new_string_in_every_language(self):
        for code in LANGS:
            d = json.loads((I18N / f'{code}.json').read_text(encoding='utf-8'))
            for k in NEW_KEYS:
                self.assertIn(k, d, (code, k[:50]))
                self.assertTrue(d[k] and d[k] != k, (code, k[:50]))
                self.assertNotIn('—', d[k], (code, k[:50]))
                self.assertEqual('ScooterBrothers' in k, 'ScooterBrothers' in d[k], (code, k[:50]))
                self.assertEqual('{0}' in k, '{0}' in d[k], (code, k[:50]))

    def test_the_strings_are_the_pages(self):
        app = UI.read_text(encoding='utf-8')
        for k in NEW_KEYS:
            self.assertIn(k, app)


if __name__ == '__main__':
    unittest.main()
