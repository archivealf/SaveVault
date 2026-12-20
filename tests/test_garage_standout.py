# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Standout adds through the normal Garage path, using synthetic saves (garage.py STANDOUT VEHICLES; pull request #92
by DKSus17). Since 1.51.0: no tracker in any recipe or anything written, and no police standout (the Valiant Tempesta
is in the Police & emergency section)."""

from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

import synth
import copyedits
import featurelib as fl
import garage as g
import garagepolicevariants as gpv
import standout
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save


VALIANT = 0x1044926f, 0x1f500350          # the Valiant Tempesta: a police standout, offered in Police & emergency
GOLD = 0x1044926f, 0x6a3806d9             # the Gold Rush Tempesta
ROOT = Path(__file__).resolve().parents[1]
DUBSTA = 0x462fe277, 0x25520c8f


class Standout(unittest.TestCase):
    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        compendium = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
        self.garage = g.read(self.base)
        self.spot = next(o['id'] for o in self.garage['spots'] if o['free'] and not o['experimental'])

    def pick(self, model, preset):
        return {'model': fl.hexid(model), 'standout': fl.hexid(preset), 'spot': self.spot}

    def test_all_recipes_round_trip(self):
        # and the game configuration looks (1.52.0), the game's standouts (1.54.0, test_garage_game_variants.py), the
        # aircraft standouts and the mission looks (1.55.0, test_garage_standouts_155.py)
        self.assertEqual(len([r for r in self.garage['standouts'] if not (r['look'] or r['game'] or r['called'] or r['mission'])]), 55)
        self.assertEqual(len(standout.RECIPES), 55)
        self.assertTrue(all('status' not in row for row in self.garage['standouts']))
        for (model, preset), recipe in standout.RECIPES.items():
            with self.subTest(vehicle=recipe['name']):
                choice = {'experimental': True, 'add': [self.pick(model, preset)]}
                out, log = g.apply(self.base, choice)
                save = fl.Save(out)
                view = g._view(save.text(g.SEC_INV))
                car, = view['vehicles']
                self.assertEqual(car['item'], recipe['item'])
                self.assertEqual(car['cols'][g.V_PRESET] & g.M32, recipe['saved_preset'])
                self.assertEqual(car['cols'][g.V_BITS], g.PARKED_BITS)
                children = tuple((r['item'], r['slot'], r['eq']) for r in view['kids'].get(car['guid'], ()))
                expected = recipe['children']
                # the model's trunk when the recipe has none (#136; 1.57.0 for every model with a known size)
                if not any(slot == g.S_TRUNK for _i, slot, _e in expected) and g.MODELS[model]['trunk']:
                    expected += ((g.TRUNK_ITEM[g.MODELS[model]['trunk']], g.S_TRUNK, False),)
                if recipe['name'] in ('Gunrunner Kamacho', 'Black Moth Kamacho', 'Truth & Justice Caracara'):
                    self.assertEqual(expected[-1], (g.TRUNK_ITEM[6], g.S_TRUNK, False))
                self.assertEqual(children, expected)
                record, = fl.payload(save.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
                key = car['cols'][g.V_KEY] & g.M32
                self.assertEqual(record[g.K_REC_ID], key)
                raw = g._record_raw(record)
                self.assertEqual(struct.unpack_from('<IIH', raw, 16), (recipe['spec'], model, g._record_number(key)))
                self.assertEqual(g.record_words(raw), recipe['parts'])
                self.assertFalse(standout.TRACKER_PARTS.intersection(recipe['parts']))
                self.assertFalse(standout.TRACKER_ITEMS.intersection(item for item, _, _ in children))
                self.assertTrue(all(slot != standout.tracker_slot(g.MODELS[model]['name']) for _, slot, _ in children))
                self.assertFalse(set(g.TRACKER_WORDS).intersection(g.record_words(raw)))
                self.assertFalse(g.OMITTED_PARTS.intersection(g.record_words(raw)))
                self.assertFalse(set(g.TRACKER_ITEMS).intersection(item for item, _, _ in children))
                self.assertEqual(g.record_plate(raw)[2], g.DONOR_BYTES)
                self.assertTrue(next(e for e in log if e.get('step') == 'vehicle')['experimental'])
                self.assertEqual(g.apply(out, choice), (out, []))
        self.assertEqual(standout.RECIPES[DUBSTA]['saved_preset'], DUBSTA[1])
        self.assertIn((0x4f10b237, 0xe5dea054, False), standout.RECIPES[DUBSTA]['children'])

    def test_experimental_and_explicit_spot_are_required(self):
        pick = self.pick(*GOLD)
        with self.assertRaisesRegex(fl.FeatureError, '^experimental_only$'):
            g.apply(self.base, {'add': [pick]})
        for spot in (None, self.spot.rsplit(':', 1)[0], self.spot.replace(':', ':ambient:')):
            with self.subTest(spot=spot), self.assertRaisesRegex(fl.FeatureError, '^bad_spot$'):
                g.apply(self.base, {'experimental': True, 'add': [dict(pick, spot=spot)]})
        for extra in ({'record': 'none'}, {'police': True}):
            with self.subTest(extra=extra), self.assertRaisesRegex(fl.FeatureError, '^bad_request$'):
                g.apply(self.base, {'experimental': True, 'add': [dict(pick, **extra)]})

    def test_occupied_spot_requires_same_variant(self):
        pick = self.pick(*GOLD)
        normal = {'model': pick['model'], 'spot': pick['spot']}
        out, _ = g.apply(self.base, {'add': [normal]})
        with self.assertRaisesRegex(fl.FeatureError, '^spot_taken$'):
            g.apply(out, {'experimental': True, 'add': [pick]})
        out, _ = g.apply(self.base, {'experimental': True, 'add': [pick]})
        self.assertEqual(g.apply(out, {'add': [normal]}), (out, []))
        # another standout of the same model (the Emerus has two) doesn't take a spot its sibling stands in
        purple, royal = self.pick(0x4ee74355, 0xc40c688d), self.pick(0x4ee74355, 0xa5871f08)
        out, _ = g.apply(self.base, {'experimental': True, 'add': [purple]})
        with self.assertRaisesRegex(fl.FeatureError, '^spot_taken$'):
            g.apply(out, {'experimental': True, 'add': [royal]})

    def test_only_ordinary_garages_already_in_the_save_are_eligible(self):
        ordinary = next(p for p in self.garage['properties'] if p['kind'] == 'garage' and not p['owned'])
        edition = next(p for p in self.garage['properties'] if p['kind'] == 'edition' and not p['owned'])
        opts = {'experimental': True}
        grant = {'give': [ordinary['id']]}
        pick = dict(self.pick(*GOLD), spot=ordinary['id'] + ':0')
        with self.assertRaisesRegex(fl.FeatureError, '^bad_spot$'):
            g.apply(self.base, dict(opts, properties=grant, add=[pick]))
        owned, _ = g.apply(self.base, dict(opts, properties=grant))
        self.assertNotEqual(g.apply(owned, dict(opts, add=[pick]))[0], owned)

        owned, _ = g.apply(self.base, dict(opts, properties={'give': [edition['id']]}))
        spot = next(s['id'] for s in g.read(owned)['spots'] if s['property'] == edition['id'] and not s['ambient'])
        with self.assertRaisesRegex(fl.FeatureError, '^bad_spot$'):
            g.apply(owned, dict(opts, add=[dict(pick, spot=spot)]))
        self.assertNotEqual(g.apply(owned, dict(opts, add=[{'model': pick['model'], 'spot': spot}]))[0], owned)

    def test_invalid_recipe_fails_before_edits(self):
        recipe = standout.RECIPES[GOLD]
        invalid = (
            {'item': 0}, {'spec': 0x11112222}, {'saved_preset': True},
            {'parts': ()}, {'parts': (-1,)}, {'parts': (0x100000000,)}, {'parts': (0xbcd8a25f,)},
            {'children': (recipe['children'][0],) * 2}, {'children': ((1, g.S_TRUNK, 0),)},
            {'children': ((1, g.S_PROPERTY, False),)}, {'children': ((0x24532939, 1, False),)},
            {'children': recipe['children'] + ((1, 2, False),)}, {'hex': ''},
        )
        with patch.object(g, '_apply_removes') as remove, patch.object(g, '_write_inventory') as write:
            for changes in invalid:
                with self.subTest(changes=changes):
                    with patch.dict(standout.RECIPES, {GOLD: dict(recipe, **changes)}):
                        with self.assertRaisesRegex(fl.FeatureError, '^invalid_standout$'):
                            g.apply(self.base, {'experimental': True, 'add': [self.pick(*DUBSTA), self.pick(*GOLD)],
                                                'remove': ['12345678']})
            remove.assert_not_called()
            write.assert_not_called()

    def test_copy_edits_leaves_the_standout_spot_for_the_player(self):
        normal = {'model': fl.hexid(DUBSTA[0]), 'spot': self.spot}
        skipped = []
        copied = copyedits._garage(self.base, {'experimental': True, 'add': [self.pick(*GOLD), normal]}, skipped)
        self.assertEqual(copied, {'add': [{'model': normal['model']}]})
        self.assertEqual(skipped, [{'part': 'garage', 'label': 'Standout vehicles', 'why': 'standout_needs_spot'}])

    # ---- 1.51.0: no police standout here, no tracker anywhere, and the generated module is what its generator gives
    def test_no_police_standout_is_offered_here(self):
        for model, preset in standout.RECIPES:
            self.assertNotIn(preset, gpv.BY_PRESET)
            self.assertNotIn(preset, gpv.BY_KEY)
        self.assertNotIn(VALIANT, standout.RECIPES)
        self.assertNotIn(VALIANT[1], standout.BY_PRESET)
        self.assertFalse({row['preset'] for row in self.garage['standouts']} & {fl.hexid(p) for p in gpv.BY_PRESET})
        with self.assertRaisesRegex(fl.FeatureError, '^unknown_standout$'):
            g.apply(self.base, {'experimental': True, 'add': [self.pick(*VALIANT)]})
        # the police section still adds it, as a police variant
        out, _ = g.apply(self.base, {'experimental': True, 'add': [
            {'model': fl.hexid(VALIANT[0]), 'police': True, 'variant': fl.hexid(VALIANT[1]), 'spot': self.spot}]})
        self.assertNotEqual(out, self.base)
        # a police standout slipped into the catalogue is refused before anything is written
        with patch.dict(standout.RECIPES, {VALIANT: standout.RECIPES[GOLD]}):
            with self.assertRaisesRegex(fl.FeatureError, '^invalid_standout$'):
                g._standout_build(*VALIANT, standout.RECIPES[GOLD])

    def test_a_standout_and_a_police_variant_are_one_or_the_other(self):
        with self.assertRaisesRegex(fl.FeatureError, '^bad_request$'):
            g.apply(self.base, {'experimental': True, 'add': [dict(self.pick(*GOLD), police=True, variant=fl.hexid(VALIANT[1]))]})

    def test_no_recipe_holds_a_tracker(self):
        for (model, preset), recipe in standout.RECIPES.items():
            with self.subTest(vehicle=recipe['name']):
                self.assertFalse(set(g.TRACKER_WORDS) & set(recipe['parts']))
                self.assertFalse(g.OMITTED_PARTS & set(recipe['parts']))
                self.assertFalse(standout.TRACKER_PARTS & set(recipe['parts']))
                tslot = standout.tracker_slot(g.MODELS[model]['name'])
                for item, slot, _ in recipe['children']:
                    self.assertNotIn(item, g.TRACKER_ITEMS)
                    self.assertNotEqual(slot, tslot)
        recipe = standout.RECIPES[GOLD]
        tslot = standout.tracker_slot(g.MODELS[GOLD[0]]['name'])
        for changes in ({'parts': recipe['parts'] + (g.INTEGRATED_TRACKER,)}, {'parts': recipe['parts'] + (0x41c9fac3,)},
                        {'children': recipe['children'] + ((0x2650b00f, 0x12345678, False),)},
                        {'children': recipe['children'] + ((0x12345678, tslot, False),)}):
            with self.subTest(changes=changes):
                bad = dict(recipe, **changes)
                bad['checksum'] = standout.checksum(*GOLD, bad)       # even with a matching checksum
                with self.assertRaisesRegex(fl.FeatureError, '^invalid_standout$'):
                    g._standout_build(*GOLD, bad)

    def test_the_generator_gives_the_module(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'scripts' / 'gen_standoutdata.py'), '--refresh', '--check'],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = (ROOT / 'engine' / 'standoutdata.py').read_text(encoding='utf-8')
        self.assertNotIn("'hex'", text)                               # hashes only, no raw record bytes

    def test_captures(self):
        art = ROOT / 'ui' / 'art' / 'standouts'
        names = {'%08x-%08x.webp' % k for k in standout.RECIPES}
        files = {f.name for f in art.iterdir()}
        self.assertLessEqual(files, names)                            # no capture without a recipe
        self.assertEqual(len(files), 53)                              # the Firebug Dominator has none yet
        rows = {(r['model'], r['preset']): r['image'] for r in self.garage['standouts']}
        # 53 captures on disk, less the two wrong-facing ones that are not offered (GitHub #228)
        self.assertEqual(sum(1 for x in rows.values() if x), 53 - len(standout.WRONG_FACING_CAPTURES))

    def test_wrong_facing_captures_fall_back_to_the_render(self):
        # The two captures shot from the car's right (GitHub #228): their files are on disk, but picture() returns None
        # so the Garage shows the correctly oriented carpics render instead of the mirrored photo.
        art = ROOT / 'ui' / 'art' / 'standouts'
        for model, preset in standout.WRONG_FACING_CAPTURES:
            self.assertIn((model, preset), standout.RECIPES)
            self.assertTrue((art / ('%08x-%08x.webp' % (model, preset))).is_file())
            self.assertIsNone(standout.picture(model, preset))


    def test_page_text_in_every_language(self):
        import json
        import re
        en = [
            'Standout vehicles',
            'The game’s standout looks of ordinary cars, each with its own parts and wheels, from DKSus17’s research.',
            'Each recipe is checked before anything is written, and each car goes in without a tracker, into a free spot of a garage you already own.',
            'The police standouts (Law & Order) are under Police & emergency.',
            'Tested on a PS5 by DKSus17 ({0} December {1}, firmware {2}): all of these loaded, worked and stayed after saving and reloading, added by an earlier Save Garage.',
            'This version adds them the same way but without a tracker, which a PS5 has not shown yet.',
            'Photos by DKSus17.',
            'Standout vehicles are added only with Experimental on.',
            'Turn on Experimental at the top of this tab.',
            'No free spot in a garage you own.',
            'Search standout vehicles',
            'No standard garage with a free spot',
            'No free spot',
            'No photo yet',
            'That standout vehicle isn’t in Save Garage’s catalogue.',
            'That standout vehicle’s recipe failed its checks, so nothing was written.',
            'the Standout vehicles: their recipes, the PS5 tests and his own photos of them.',
            'the original donor save for Dre’Quan’s Widebody Dubsta.',
            'Standout vehicle photos: DKSus17’s own, taken on his PS5.',
            '{0} vehicles',
            '{0} vehicle',
        ]
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in en[:-2]:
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


if __name__ == '__main__':
    unittest.main()

