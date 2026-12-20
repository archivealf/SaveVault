# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""sharelivery-158 (Discord thread 1580456614287122503 "Police sultan", 1.57.0): a shared Police Sultan code with a police
livery imports, but the car doesn't keep the livery.

engine/vehicleshare.py LIVERIES AND THE POLICE SPEC: a code carries every part word and the import writes them exactly,
so a livery word goes in as it was shared. A police livery on a Sultan is another model's part (the Sultan has no
police spec and no police livery of its own): it is put there with Parts from other cars, and the import card now names
it (notes, 'livery_other') instead of saying nothing. What a code did not carry up to 1.57.0 is the record's spec: a car
on its model's police spec went in on the base spec. Since 1.58.0 the car dict has 'spec': 'police', SGV2 writes one
1 bit after the rows for it, and the import writes and reads back the police spec. Codes without it read as before.
Synthetic saves, and corpus saves when they are on this machine."""
import json
import pathlib
import struct
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401 (puts engine/ on the path)
import featurelib as fl
import garage as g
import garagepolicekit as gpk
import vehicleshare as vs
import test_garage_upgrades as tu
from test_vehicle_share import car_save, with_compendium, err

M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
SULTAN, BISON, BUFFALO = g.J('sultan'), g.J('bison1800'), g.J('buffalo6')
VCPD = 0x888559ca                                        # the '19 Buffalo's Vice City Police livery (garagepolicekit)
STRINGS = ('Its livery is another model’s:',
           'It goes in exactly as it was shared, but the game may not show another model’s livery on this car. If it '
           'doesn’t, pick one of its own liveries in the Mod shop.',
           'It was shared on its police spec and goes in on it: the game treats it as a police car, and on the police '
           'spec it takes no fuel and no mods.',
           'Police spec on this model hasn’t been tested on a PS5 yet.')


def spec_of(b, key):
    recs = fl.payload(fl.Save(b).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    rec = next(r for r in recs if r[g.K_REC_ID] & M32 == int(key, 16))
    return struct.unpack_from('<I', g._record_raw(rec), 16)[0]


def words_of(b, key):
    recs = fl.payload(fl.Save(b).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    rec = next(r for r in recs if r[g.K_REC_ID] & M32 == int(key, 16))
    return ['%08x' % w for w in g.record_words(g._record_raw(rec))]


def one_car_save(model, words):
    return with_compendium(tu._make_garage_save([{'model': model, 'spot': 0, 'key': 0x1001, 'words': tuple(words)},
                                                 {'model': 'comet7', 'spot': 1, 'key': 0x1002}]))


def police_sultan():
    """A Sultan with the Vice City Police livery put on with Parts from other cars, as the reporter's car can be made."""
    b = one_car_save('sultan', vs.bases(SULTAN)[0][2])
    out, log = g.apply(b, {'partSwaps': [{'key': '00001001', 'set': {'livery': '%08x' % VCPD}}], 'experimental': True})
    return out


def police_bison():
    """A Bison 1800 with its own police livery, switched to its police spec (POLICE SPEC, PS5-tested on this model)."""
    mh = BISON
    liv = [w for w, _ in gpk.MODELS[mh]['liveries']]
    ws = [w for w in vs.bases(mh)[0][2] if w not in g._livery_words(mh)] + [liv[0]]
    b = one_car_save('bison1800', ws)
    out, _ = g.apply(b, {'specs': [{'key': '00001001', 'police': True}], 'experimental': True})
    assert spec_of(out, '00001001') == g.POLICE_SPEC[mh] & M32
    return out, '%08x' % liv[0]


def new_key(before, out):
    old = {c['key'] for c in g.read(before)['vehicles']}
    return next(c['key'] for c in g.read(out)['vehicles'] if c['key'] not in old)


def with_trunk(car):
    """The car as an import writes it: a code with no trunk row gets its model's (POLICE TRUNKS, garage.py, 1.59.1)."""
    size = g.MODELS[int(car['model'], 16)]['trunk']
    if not size or any(int(r[1], 16) == g.S_TRUNK for r in car['rows']):
        return car
    return dict(car, rows=car['rows'] + [['%08x' % g.TRUNK_ITEM[size], '%08x' % g.S_TRUNK, False, 1]])


def free_spot(b):
    return next(s['id'] for s in g.read(b)['spots'] if s['free'])


class PoliceSultanLivery(unittest.TestCase):
    """The report's car: the livery word goes from one save into another exactly, and the card says it is another model's."""

    def test_the_livery_goes_in_exactly(self):
        src = police_sultan()
        x = vs.export(src, '00001001')
        self.assertIn('%08x' % VCPD, x['car']['words'])
        self.assertNotIn('spec', x['car'])                 # a Sultan has no police spec: nothing more to carry
        self.assertEqual(vs.decode(x['code']), x['car'])
        other = car_save(second='tulip', tracker=False, cargo=False)
        for target in ({'spot': free_spot(other)}, {'replace': '00001002'}):
            out, log = g.apply(other, {'shared': [dict(target, code=x['code'])], 'experimental': True})
            key = next(e for e in log if e.get('step') == 'shared')['key']
            self.assertEqual(words_of(out, key), words_of(src, '00001001'), target)
            self.assertEqual(spec_of(out, key), g.J('sultan_base_spec') & M32)
            self.assertEqual(vs.export(out, key)['car'], with_trunk(x['car']))

    def test_the_card_names_another_models_livery(self):
        x = vs.export(police_sultan(), '00001001')
        p = vs.preview(car_save(), x['car'])
        self.assertIsNone(p['refused'])
        self.assertEqual(p['notes'], [{'kind': 'livery_other', 'word': '%08x' % VCPD, 'name': 'Vice City Police',
                                       'from': ["'19 Buffalo"]}])
        self.assertIn('Livery', p['summary']['parts'])

    def test_no_note_for_a_livery_of_its_own(self):
        import garagemods as gm
        base = list(vs.bases(SULTAN)[0][2])
        own = gm.words(gm.MODS[SULTAN]['livery'][0])[0]
        loose = next(w for w in sorted(gm.words(gm.LOOSE['livery'])) if not vs._livery_owners()[w])   # the shop's shared
        for w in (own, loose):
            car = {'model': '%08x' % SULTAN, 'preset': '00000000', 'name': ['00000000', '00000000'], 'plate': 'BOB  RU ',
                   'words': ['%08x' % x for x in base + [w]], 'rows': []}
            self.assertEqual(vs.notes(car), [], '%08x' % w)
        # the '19 Buffalo's own police livery on a '19 Buffalo: its own
        car = {'model': '%08x' % BUFFALO, 'words': ['%08x' % VCPD]}
        self.assertEqual(vs.notes(car), [])


class PoliceSpec(unittest.TestCase):
    """A car on its police spec keeps it through a code, a file and an import (up to 1.57.0 it went in on the base spec)."""

    def test_round_trip_into_another_save(self):
        src, liv = police_bison()
        x = vs.export(src, '00001001')
        self.assertEqual(x['car']['spec'], 'police')
        self.assertEqual(x['dropped']['spec'], 0)
        self.assertEqual(vs.decode(x['code']), x['car'])
        other = car_save(second='tulip', tracker=False, cargo=False)
        for target in ({'spot': free_spot(other)}, {'replace': '00001002'}):
            out, log = g.apply(other, {'shared': [dict(target, code=x['code'])], 'experimental': True})
            key = next(e for e in log if e.get('step') == 'shared')['key']
            self.assertEqual(spec_of(out, key), g.POLICE_SPEC[BISON] & M32, target)
            self.assertIn(liv, words_of(out, key))
            self.assertEqual(words_of(out, key), words_of(src, '00001001'))
            self.assertEqual(vs.export(out, key)['car'], with_trunk(x['car']))
            car = next(c for c in g.read(out)['vehicles'] if c['key'] == key)
            self.assertTrue(car['policeSpec'])
        # the same import again with the spot it took changes nothing
        spot = free_spot(other)
        out, _ = g.apply(other, {'shared': [{'code': x['code'], 'spot': spot}], 'experimental': True})
        again, _ = g.apply(out, {'shared': [{'code': x['code'], 'spot': spot}], 'experimental': True})
        self.assertEqual(again, out)

    def test_the_file_carries_it(self):
        src, _ = police_bison()
        x = vs.export(src, '00001001')
        cars = vs.parse_file(vs.build_file([dict(x['car'], label='Bison 1800')]))
        self.assertEqual(cars[0]['spec'], 'police')
        out, log = g.apply(car_save(), {'shared': [{'car': {k: v for k, v in cars[0].items() if k != 'label'}}],
                                        'experimental': True})
        key = next(e for e in log if e.get('step') == 'shared')['key']
        self.assertEqual(spec_of(out, key), g.POLICE_SPEC[BISON] & M32)

    def test_the_card_says_so(self):
        src, _ = police_bison()
        x = vs.export(src, '00001001')
        self.assertEqual(vs.preview(car_save(), x['car'])['notes'], [{'kind': 'police_spec', 'tested': True, 'crash': False}])
        riot = {'model': '%08x' % g.J('riot'), 'words': ['11111111'], 'spec': 'police'}
        self.assertEqual(vs.notes(riot), [{'kind': 'police_spec', 'tested': False, 'crash': True}])

    def test_old_codes_and_base_spec_cars_read_as_before(self):
        src, _ = police_bison()
        car = vs.export(src, '00001001')['car']
        base = {k: v for k, v in car.items() if k != 'spec'}
        c_base, c_pol = vs.encode(base), vs.encode(car)
        self.assertNotIn('spec', vs.decode(c_base))        # no trailing bit: the base spec, as every 1.57.0 code
        v0, n0 = vs.sc2.from_base62('SGV2', c_base.split('-', 1)[1])
        v1, n1 = vs.sc2.from_base62('SGV2', c_pol.split('-', 1)[1])
        self.assertEqual((n1, v1 >> 1, v1 & 1), (n0 + 1, v0, 1))   # the same code with one 1 bit after the rows
        # the docs' 1.57.0 example and the SGV1 code still read, with no spec
        doc = (ROOT / 'docs' / 'vehicle-share.md').read_text('utf-8')
        for code in ('SGV2-2ZAbMvKe0grHj068jSPNDSQ4YBNuPns',):
            self.assertIn(code, doc)
            self.assertNotIn('spec', vs.decode(code))
        self.assertNotIn('spec', vs.decode(vs.encode_v1(base)))
        # base-spec imports still write the base spec
        out, log = g.apply(car_save(), {'shared': [{'code': c_base}], 'experimental': True})
        key = next(e for e in log if e.get('step') == 'shared')['key']
        self.assertEqual(spec_of(out, key), g.J('bison1800_base_spec') & M32)

    def test_refused(self):
        src, _ = police_bison()
        car = vs.export(src, '00001001')['car']
        base = {k: v for k, v in car.items() if k != 'spec'}
        v0, n0 = vs.sc2.from_base62('SGV2', vs.encode(base).split('-', 1)[1])
        for v, n in ((v0 << 1, n0 + 1), ((v0 << 2) | 3, n0 + 2)):  # a 0 bit after the rows, or two bits
            self.assertEqual(err(vs.decode, 'SGV2-' + vs.sc2.to_base62('SGV2', v, n)), 'share_bad_code')
        # a police spec bit on a model that has no police spec (a Sultan)
        sultan = vs.export(police_sultan(), '00001001')['car']
        v, n = vs.sc2.from_base62('SGV2', vs.encode(sultan).split('-', 1)[1])
        self.assertEqual(err(vs.decode, 'SGV2-' + vs.sc2.to_base62('SGV2', (v << 1) | 1, n + 1)), 'share_bad_code')
        self.assertEqual(err(vs.check_car, dict(sultan, spec='police')), 'share_bad_code')
        self.assertEqual(err(vs.check_car, dict(car, spec='base')), 'share_bad_code')
        self.assertEqual(err(vs.encode_v1, car), 'share_unsupported')    # SGV1 has no place for it
        text = vs.build_file([car]).replace('"police"', '"swat"')
        self.assertEqual(err(vs.parse_file, text), 'share_bad_file')


CORPUS = [
    pathlib.Path('/home/helm/projects/gta-6-save/save-garage/data/consoles/C0151B94DE35/sessions/20261201-234123/dec/'
                 'sdimg_SAVEDATASARC0006/SARC0006'),
    pathlib.Path('/home/helm/projects/gta-6-save/save-garage/data/decrypted-edits/813dedc19dac56d658f1bf19/edited/SARC0000'),
    pathlib.Path('/home/helm/projects/gta-6-save/research_scratch/features/saves/A6a'),
]


class Corpus(unittest.TestCase):
    """Every shareable car of the corpus saves: its code reads back as the car, the cars with a livery go into another
    save and come back with the same words, and no game-written car gets a livery note."""

    def test_liveries_round_trip(self):
        got = [p for p in CORPUS if p.is_file()]
        if len(got) < 2:
            self.skipTest('no corpus saves on this machine')
        saves = [(p, p.read_bytes()) for p in got]
        target = saves[1][1]
        free = [x['id'] for x in g.read(target)['spots'] if x['free'] and not x['experimental']]
        liveried = 0
        for p, b in saves:
            for c in g.read(b)['vehicles']:
                if not (c.get('shareable') and c.get('key')):
                    continue
                try:
                    x = vs.export(b, c['key'])
                except fl.FeatureError:
                    continue
                self.assertEqual(vs.decode(x['code']), x['car'], (p, c['key']))
                self.assertEqual([n for n in vs.notes(x['car']) if n['kind'] == 'livery_other'], [], (p, c['key']))
                mh = int(x['model'], 16)
                if not free or not set(int(w, 16) for w in x['car']['words']) & g._livery_words(mh):
                    continue
                liveried += 1
                out, log = g.apply(target, {'shared': [{'code': x['code'], 'spot': free[0]}], 'experimental': True})
                key = next(e for e in log if e.get('step') == 'shared')['key']
                self.assertEqual(vs.export(out, key)['car'], with_trunk(x['car']), (p, c['key']))
        self.assertGreater(liveried, 0)


class Page(unittest.TestCase):
    def test_card_and_strings(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('function vshNotes(G, x)', app)
        self.assertIn('${notes}${park}', app)
        for s in STRINGS:
            self.assertIn(s, app)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text('utf-8'))
            for s in STRINGS:
                self.assertTrue(d.get(s), (code, s[:40]))
                self.assertNotIn('—', d[s])


if __name__ == '__main__':
    unittest.main()
