"""Add with free spots refused (woodstret, 1.51.0): the Garage says exactly why.

Two cases leave spots showing Free while no car can go in. The phone's 40 vehicles (garage.py vehicle_limit): every
vehicle of the save counts, impounded, stored and undelivered edition cars too, so a save at 40 refuses with garage
spots free (the mega save: 40 vehicles, 2 free spots). The page greyed out Add with no reason, and the Police &
emergency section said "No free spot". And a story safehouse's parking: its spots take a car only with Experimental on,
so with no free garage spot the engine said no_free_spot while the page showed them Free; it says parking_only now.
The page's gaAddBlock names the reason in every section that adds a car (run here under Node)."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import featurelib as fl
import garage
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'
P = '/home/helm/projects/gta-6-save/research_scratch/'
REAL = P + 'local_save_structure/data/decrypted-original/sdimg_sce_sdmemory/memory.dat'
PARKING = P + 'local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0004/SARC0004'   # garages full, parking free
MEGA = P + 'megasave/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/memory.dat'                      # 40 vehicles, 2 spots free
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')


def model(b):
    """A garage_seen model with a record the save doesn't own."""
    r = garage.read(b)
    return next(c['model'] for c in r['catalogue'] if not c['owned'] and c['tag'] == 'garage_seen' and not c['noRecord']
                and not c['special'])


class Engine(unittest.TestCase):
    @unittest.skipUnless(os.path.isfile(REAL), 'the playthrough save is not on this computer')
    def test_the_vehicle_limit_refuses_with_spots_free(self):
        b = open(REAL, 'rb').read()
        r = garage.read(b)
        self.assertGreater(r['freeSpots'], 0)
        gone = next(v for v in r['vehicles'] if v['where'] == 'garage' and v['spotId'])
        with mock.patch.object(garage, 'MAX_VEHICLES', len(r['vehicles'])):
            with self.assertRaisesRegex(fl.FeatureError, 'vehicle_limit'):
                garage.apply(b, {'add': [{'model': model(b)}]})
            # a car out first makes room: remove and add in one edit goes through
            out, _ = garage.apply(b, {'remove': [gone['spotId']], 'add': [{'model': model(b)}]})
        self.assertEqual(len(garage.read(out)['vehicles']), len(r['vehicles']))

    @unittest.skipUnless(os.path.isfile(PARKING), 'the playthrough save is not on this computer')
    def test_only_parking_free_says_so(self):
        b = open(PARKING, 'rb').read()
        r = garage.read(b)
        self.assertEqual(r['freeSpots'], 0)
        park = [s['id'] for s in r['spots'] if s['free'] and s['experimental']]
        self.assertTrue(park)
        with self.assertRaisesRegex(fl.FeatureError, 'parking_only'):
            garage.apply(b, {'add': [{'model': model(b)}]})
        out, log = garage.apply(b, {'add': [{'model': model(b)}], 'experimental': True})       # with it, the parking takes it
        self.assertEqual(sum(1 for s in garage.read(out)['spots'] if s['free'] and s['experimental']), len(park) - 1)

    def test_no_spot_at_all_is_still_no_free_spot(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}, {'model': 'tulip', 'spot': 1, 'key': 0x1002},
                                  {'model': 'comet7', 'spot': 2, 'key': 0x1003}])
        with self.assertRaisesRegex(fl.FeatureError, 'no_free_spot'):
            garage.apply(b, {'add': [{'model': model(b)}]})

    @unittest.skipUnless(os.path.isfile(MEGA), 'the mega save is not on this computer')
    def test_the_mega_save(self):
        b = open(MEGA, 'rb').read()
        r = garage.read(b)
        self.assertEqual((len(r['vehicles']), r['maxVehicles']), (40, 40))
        self.assertGreater(r['freeSpots'], 0)
        with self.assertRaisesRegex(fl.FeatureError, 'vehicle_limit'):
            garage.apply(b, {'add': [{'model': model(b), 'spot': next(s['id'] for s in r['spots'] if s['free'] and not s['experimental'])}]})


NODE = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); const j = src.indexOf('\n  }\n', i); return src.slice(i, j + 4); };
const S = {garage: {}, ga: {exp: false, target: null}};
let EXP = false, VEH = 0, MAIN = null, PARK = null;
const line = a => { const i = src.indexOf(a); return src.slice(i, src.indexOf('\n', i) + 1); };
const gaVehicles = () => VEH, gaTarget = () => null, gaExpOn = () => EXP;
const esc = s => String(s), nf = {format: n => String(n)};
const gaDraft = () => ({add: {}, remove: {}}), gaLooseId = v => v?.guid ? `guid:${v.guid}` : (v?.key || '');   // garagelimit-157: gaOffSpot
eval(line('  const gaSpotFor =') + grab('gaAddBlock') + grab('gaOffSpot') + grab('gaBlockNote'));
const plan = {firstFree: withParking => MAIN || (withParking ? PARK : null)};
S.garage.f = {maxVehicles: 40};
const out = {};
VEH = 40; MAIN = {id: 'a:0'}; out.limit = [gaAddBlock('f', plan), gaBlockNote('f', plan)];
VEH = 10; MAIN = null; PARK = {id: 'b:ambient:0'}; out.parking = [gaAddBlock('f', plan), gaBlockNote('f', plan)];
EXP = true; out.parkingExp = [gaAddBlock('f', plan), gaBlockNote('f', plan)];   // GitHub #343: Add fills no parking by itself
EXP = false; PARK = null; out.nospot = [gaAddBlock('f', plan), gaBlockNote('f', plan)];
MAIN = {id: 'a:0'}; out.ok = [gaAddBlock('f', plan), gaBlockNote('f', plan)];
console.log(JSON.stringify(out));
"""


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    @unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
    def test_the_reason_named(self):
        out = json.loads(nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out['limit'][0], 'limit')
        self.assertIn('The phone lists at most 40 vehicles, and this save has 40 with your picks.', out['limit'][1])
        self.assertIn('even with spots free', out['limit'][1])
        self.assertNotIn('No free spot', out['limit'][1])
        self.assertEqual(out['parking'][0], 'parking')
        self.assertIn('story safehouse’s parking', out['parking'][1])
        self.assertEqual(out['parkingExp'][0], 'parkpick')
        self.assertIn('The only free spots left are outside parking.', out['parkingExp'][1])
        self.assertIn('Add a car here', out['parkingExp'][1])
        self.assertEqual(out['nospot'][0], 'nospot')
        self.assertIn('No free spot.', out['nospot'][1])
        self.assertEqual(out['ok'], [None, ''])

    def test_every_add_section_uses_it(self):
        js = self.js
        for fn in ('gaAddCar', 'gaSpecials', 'gaPolice'):
            body = js[js.index('  function %s(' % fn):]
            body = body[:body.index('\n  }\n')]
            self.assertIn('gaBlockNote(', body, fn)
            self.assertNotIn("'<div class=\"callout ga-target\"><span>No free spot.", body, fn)
        self.assertIn('const gaCanAdd = (file, plan) => !gaAddBlock(file, plan);', js)
        self.assertIn("save_parking_only:", js)
        self.assertIn('Only with Experimental on', js)

    def test_thirteen_languages(self):
        keys = ['The phone lists at most {0} vehicles, and this edit would go past that.',
                'Impounded cars, cars in storage and edition cars waiting for delivery count too.',
                'Remove a car under Your garages to add another.',
                'The only free spots are in a story safehouse’s parking, which takes a car only with Experimental on.',
                'Turn on Experimental at the top of this tab, or give a garage under Garages and properties.',
                'The phone lists at most {0} vehicles, and this save has {1} with your picks.',
                'Impounded cars, cars in storage and edition cars waiting for delivery count too, so no car can be added even with spots free.',
                'Only with Experimental on']
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for k in keys:
                self.assertIn(k, d, lang)
                self.assertNotIn('—', d[k])
                self.assertEqual(sorted(x for x in ('{0}', '{1}') if x in k), sorted(x for x in ('{0}', '{1}') if x in d[k]), (lang, k))


if __name__ == '__main__':
    unittest.main()
