"""1.57.0 PLATES: every plate design the game has in the Mod shop's plate design slot (engine/garageplatedesigns.py,
tools/gen_garageplates.py; garage.py MODS 1.57.0 PLATES, EXPERIMENTAL), with the game's names, groups and a picture
each, and the Garage's bulk plate tool (one plate text, design or frame for many cars, each car written by the same
per-car edit: PLATES for the text, MODS for the design and the frame).

Checked here: the design table (94 designs, a car word and a bike word each, the shop's 38 named as the game names
them, the rest named, grouped and pictured; every picture a small WebP under ui/art/plates); the Mod shop's options (a
model is offered every design of its own plate kind, a record's design word is read as the slot's); what is written
on a copy of a real save (a shop design with its shop row, a design the shop doesn't sell as its word alone, as the
game's own configurations hold theirs); the Experimental gate; the bulk path (text and design on every car that can
take them, in one edit, as the per-car edits write them; a car whose plate can't be changed is refused, which is why
the page skips it); the page (the picture picker and the bulk tool) and its texts in all 14 languages."""
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import garagemods as gm
import garageplatedesigns as gpd

ROOT = pathlib.Path(__file__).resolve().parents[1]
J = garage.J
M32 = 0xffffffff
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: four cars parked in garage spots
COMET = 0xf01edcde                       # the Comet S2, parked, plate BN8  21X, Leonida Oranges
HAVE = os.path.exists(GAME)
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
DESIGN = {d[2]: d for d in gpd.DESIGNS}


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


class Designs(unittest.TestCase):
    def test_the_table(self):
        self.assertEqual(len(gpd.DESIGNS), 94)
        words = [w for d in gpd.DESIGNS for w in (d[3], d[4])]
        self.assertEqual(len(set(words)), 188)
        self.assertEqual(len({d[0] for d in gpd.DESIGNS}), 94)
        self.assertEqual(len({d[2] for d in gpd.DESIGNS}), 94)          # one name per design
        self.assertEqual(sum(1 for d in gpd.DESIGNS if d[5]), 38)       # the shop's
        self.assertEqual({d[1] for d in gpd.DESIGNS}, {g for g, _ in gpd.GROUPS})
        self.assertTrue(gpd.SEEN <= set(gpd.WORD))
        # the game's plate words the saves hold, by what each one shows
        self.assertEqual(gpd.WORD[0xf6f10845], ('333e05a7', 'car'))      # Leonida Oranges on a car
        self.assertEqual(gpd.WORD[0xc56e03b4], ('333e05a7', 'bike'))     # and on a bike
        self.assertEqual(DESIGN['U.S. Government'][3], 0x8b99f1d5)
        self.assertEqual(DESIGN['New Austin'][3], 0xf37e8423)

    def test_names_resolve(self):
        for d, g, name, car_w, bike_w, shop in gpd.DESIGNS:
            self.assertTrue(name and name == name.strip(), d)
            self.assertNotIn('\u2014', name)
            if shop:                                                    # the game's own text names the shop's designs
                self.assertEqual({gm.NAME.get(car_w), gm.NAME.get(bike_w)}, {name}, d)
            else:                                                       # the game names the others nowhere
                self.assertIsNone(gm.NAME.get(car_w), d)
        for n, g in (('Leonida Oranges', 'leonida'), ('U.S. Government', 'service'), ('State Trooper', 'service'),
                     ('U.S. Army', 'military'), ('North Yankton', 'states'), ('Giorgio Gallo Red', 'dealer'),
                     ('Gas Saver', 'dealer'), ('Vice City Narcos', 'schools'), ('Leonida Bass', 'specialty')):
            self.assertEqual(DESIGN[n][1], g, n)

    def test_a_picture_for_every_design(self):
        art = ROOT / 'ui' / 'art' / 'plates'
        self.assertEqual({p.stem for p in art.glob('*.webp')}, {d[0] for d in gpd.DESIGNS})
        total = 0
        for d in gpd.DESIGNS:
            b = (art / ('%s.webp' % d[0])).read_bytes()
            self.assertEqual((b[:4], b[8:12]), (b'RIFF', b'WEBP'), d[0])
            self.assertLess(len(b), 8000, d[0])
            total += len(b)
        self.assertLess(total, 500_000)

    def test_kinds(self):
        self.assertEqual(gpd.kind_of(gm.slots(J('comet7'))['plate_front_rear']['stock']), 'car')
        self.assertEqual(gpd.kind_of(gm.slots(J('sanchez'))['plate_front_rear']['stock']), 'bike')
        self.assertIsNone(gpd.kind_of([0xf6f10845, 0xc56e03b4]))


class Options(unittest.TestCase):
    def test_every_design_of_the_models_kind(self):
        n = 0
        for mh in gm.MODS:
            sl = gm.slots(mh).get('plate_front_rear')
            if not sl:
                continue
            kind = gpd.kind_of(sl['stock'])
            self.assertIn(kind, ('car', 'bike'), hex(mh))
            opts = set(sl['options'])
            self.assertTrue(set(gpd.words(kind)) <= opts, hex(mh))
            # the other kind's words only where the model's own configurations hold them
            other = {w for w in opts if gpd.WORD.get(w, (0, kind))[1] != kind}
            self.assertTrue(other <= set(sl['stock']), hex(mh))
            n += 1
        self.assertEqual(n, 231)

    def test_read_as_the_slot(self):
        for w in gpd.WORD:
            self.assertEqual(gm.LOOSE_SLOT.get(w), 'plate_front_rear', hex(w))

    def test_rows_only_for_the_shops_designs(self):
        for d in gpd.DESIGNS:
            if d[5]:
                self.assertTrue(gm.ITEM.get(d[3]) and gm.ITEM.get(d[4]), d[0])
            elif d[3] in gm.ITEM:                                       # a bike word the catalogue lists unnamed
                self.fail('car word of %s has an item' % d[0])

    def test_the_page_gets_names_groups_and_pictures(self):
        cat = garage.mod_catalogue([fl.hexid(J('comet7'))])
        self.assertEqual(len(cat['plates']), 94)
        self.assertEqual([g['key'] for g in cat['plateGroups']], [g for g, _ in gpd.GROUPS])
        gov = cat['plates'][fl.hexid(DESIGN['U.S. Government'][3])]
        self.assertEqual((gov['name'], gov['group'], gov['kind'], gov['shop'], gov['seen']),
                         ('U.S. Government', 'service', 'car', False, True))
        self.assertEqual(cat['names'][fl.hexid(DESIGN['U.S. Government'][3])], 'U.S. Government')
        self.assertEqual(cat['names'][fl.hexid(0xf6f10845)], 'Leonida Oranges')
        for x in cat['plates'].values():
            self.assertTrue((ROOT / 'ui' / x['img']).exists(), x)
        self.assertIsNone(garage.plate_design(J('comet7')))


@unittest.skipUnless(HAVE, 'the game-written save A6a is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-plates157-')
        p = os.path.join(cls.tmp, 'A6a')
        shutil.copyfile(GAME, p)
        cls.b = open(p, 'rb').read()
        cls.cars = garage.read(cls.b)['vehicles']

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def mods(self, key, set_, exp=True):
        return {'mods': [{'key': fl.hexid(key), 'set': set_}], 'experimental': exp}

    def test_behind_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, self.mods(COMET, {'plate_front_rear': fl.hexid(DESIGN['U.S. Government'][3])}, exp=False))
        self.assertEqual(str(e.exception), 'experimental_only')

    def test_a_bike_word_on_a_car_is_refused(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, self.mods(COMET, {'plate_front_rear': fl.hexid(DESIGN['U.S. Government'][4])}))
        self.assertEqual(str(e.exception), 'mod_unknown_part')

    def test_a_design_the_shop_does_not_sell(self):
        w = DESIGN['U.S. Government'][3]
        before = car(self.b, COMET)
        out, log = garage.apply(self.b, self.mods(COMET, {'plate_front_rear': fl.hexid(w)}))
        self.assertEqual((log[0]['experimental'], log[0]['tested']), (True, False))
        after = car(out, COMET)
        # the word in place of the Oranges' word, the Oranges' row gone and no row for this word: the game's own shape
        self.assertEqual(after['mods']['slots']['plate_front_rear'], {'part': fl.hexid(w), 'item': None, 'locked': False})
        self.assertEqual(after['plate'], before['plate'])
        self.assertEqual(garage.apply(out, self.mods(COMET, {'plate_front_rear': fl.hexid(w)})), (out, []))

    def test_a_design_the_shop_sells(self):
        w = DESIGN['Vice City Narcos'][3]
        out, _ = garage.apply(self.b, self.mods(COMET, {'plate_front_rear': fl.hexid(w)}))
        self.assertEqual(car(out, COMET)['mods']['slots']['plate_front_rear'],
                         {'part': fl.hexid(w), 'item': fl.hexid(gm.ITEM[w]), 'locked': False})

    def test_bulk(self):
        """The bulk tool's edit: the same plate text on every car whose plate can be changed and the same design on
        every car whose parts can be changed, in one edit, each written as its per-car edit writes it."""
        text, design = 'HGM  157', DESIGN['State Trooper']        # as the page lays it out (gaPlateText)
        plates = [{'key': c['key'], 'from': c['plate'] or '', 'to': text} for c in self.cars if c.get('plateEdit')]
        mods = []
        for c in self.cars:
            if not c.get('modEdit'):
                continue
            opts = gm.slots(int(c['model'], 16))['plate_front_rear']['options']
            w = next(x for x in (design[3], design[4]) if x in opts)        # the design's word for this model's kind
            mods.append({'key': c['key'], 'set': {'plate_front_rear': fl.hexid(w)}})
        self.assertGreaterEqual(len(plates), 4)
        self.assertEqual(len(mods), 5)                               # PR #329: + the personal car
        out, log = garage.apply(self.b, {'plates': plates, 'mods': mods, 'experimental': True})
        by = {c['key']: c for c in garage.read(out)['vehicles']}
        for p in plates:
            self.assertEqual(by[p['key']]['plate'], text)
            self.assertEqual(by[p['key']].get('plateWord'), None)
        for m in mods:
            self.assertEqual(by[m['key']]['mods']['slots']['plate_front_rear']['part'], m['set']['plate_front_rear'])
        # each car exactly as its own edit writes it
        for p in plates[:2]:
            one, _ = garage.apply(self.b, {'plates': [p]})
            self.assertEqual(car(one, int(p['key'], 16))['plate'], by[p['key']]['plate'])
        # the page skips a car whose plate can't be changed: the engine refuses it
        stuck = next(c for c in self.cars if not c.get('plateEdit') and c.get('key'))
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'plates': [{'key': stuck['key'], 'from': stuck['plate'] or '', 'to': text}]})
        self.assertIn(str(e.exception), ('read_only', 'stale_item'))
        # without Experimental the text still goes (tested on a PS5), the designs don't
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'plates': plates, 'mods': mods})
        self.assertEqual(str(e.exception), 'experimental_only')
        out2, _ = garage.apply(self.b, {'plates': plates})
        self.assertTrue(all(c['plate'] == text for c in garage.read(out2)['vehicles'] if c['key'] in {p['key'] for p in plates}))


# the page's new texts (T() and the literal ones the page translator reads), each in all 14 languages
TEXTS = (
    'Never seen in a save', 'Plate designs', 'Search plates', 'Plate group', 'All plates', 'No plate matches.',
    'Every plate design the game has, not only the ones its shop sells. Plates marked “Never seen in a save” are ones no save was seen holding: they are written the way the game holds its own plates, but may not show. Experimental: keep a backup of your save.',
    'Leonida', 'Leonida specialty', 'Schools and teams', 'Other states', 'Military and veterans', 'Government and emergency',
    'Dealer and novelty',
    'Change plates on many cars',
    'Pick a plate text, a plate design or a frame once, then apply it to all your cars or the ones you tick. Each car gets the same change its own plate controls make. Nothing is written until you save, and Undo puts the plates back.',
    'Plate text is tested on a PS5. A plate design or frame is a Mod shop part: experimental, only with Experimental on.',
    'Plate text', 'Leave empty to keep each car’s text', 'Plate design', 'Plate frame',
    'Turn on Experimental at the top of the Garage tab to change plate designs and frames.',
    'Keep each car’s design', 'Keep each car’s frame', 'Class', 'All classes', 'Select all', 'Select none',
    '{0} of {1} cars ticked', 'Pick a plate text, design or frame', 'Changes the plate on 1 car', 'Changes the plate on {0} cars',
    'Undo', 'Changed on 1 car', 'Changed on {0} cars', 'Not saved yet.', 'Applies', 'plate text', 'plate design', 'plate frame',
    '1 car skipped', '{0} cars skipped', 'Its plate text can’t be changed here.', 'A plate design needs Experimental on.',
    'Its parts can’t be changed here, so its plate design stays.', 'This plate design isn’t offered for this vehicle.',
    'A plate frame needs Experimental on.', 'Its parts can’t be changed here, so its plate frame stays.',
    'This plate frame isn’t offered for this vehicle.',
)


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_picker(self):
        self.assertIn('function gePlateGrid(file, sl, cur, on, act = \'ge-plate\')', self.js)
        self.assertIn("if (a === 'ge-plate') { geSelect({dataset: {geSlot: b.dataset.slot}, value: b.dataset.p || ''}); return; }", self.js)
        self.assertEqual(self.js.count("sl.slot === 'plate_front_rear' ? gePlateGrid("), 1)       # Merge Cars' Workbench
        self.assertIn('class="st-opt-pl"', self.js)                                                  # the studio's list (the Mod shop's, 1.57.0)

    def test_bulk_writes_the_per_car_edits(self):
        self.assertIn('${gaBulkPlates(s)}', self.js)
        body = self.js[self.js.index('function gbApply(file)'):self.js.index('function gbUndo(file)')]
        # the text as the per-car plate edit, the design and frame as the per-car Mod shop picks
        self.assertIn("g.plates[v.key] = {key: v.key, from: v.plate || '', to: p.text}", body)
        self.assertIn("[['plate_front_rear', p.design], ['plate_base', p.frame]]", body)
        self.assertIn('B.undo = n ? undo : null', body)
        plan = self.js[self.js.index('function gbPlan('):self.js.index('function gbCars(')]
        self.assertIn("if (a ? a.record === 'donor' : v.plateEdit && v.key) out.text", plan)
        self.assertIn('mods = v.modEdit && v.key && gaExpOn(file)', plan)

    def test_translated_in_every_language(self):
        for t in TEXTS:
            self.assertTrue(t in self.js or any(t == g for _, g in gpd.GROUPS), t)
            self.assertNotIn('\u2014', t)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            self.assertEqual([t for t in TEXTS if t not in d], [], code)
            for t in TEXTS:
                self.assertNotIn('\u2014', d[t], (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[t])), sorted(re.findall(r'\{\d\}', t)), (code, t))


if __name__ == '__main__':
    unittest.main()
