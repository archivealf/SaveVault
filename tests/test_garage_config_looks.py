# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Game configuration looks (garage.py GAME CONFIGURATION LOOKS; 1.52.0, EXPERIMENTAL, NOT TESTED ON A PS5): the '88
Comet's widebody configurations (the street racer's Comet), whose wide fenders are a body_kit part the Mod shop doesn't
fit, added whole the way the standouts are. Synthetic saves only."""

from pathlib import Path
import json
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import synth  # noqa: E402
import featurelib as fl  # noqa: E402
import garage as g  # noqa: E402
import garagelooks  # noqa: E402
import garagevariants  # noqa: E402
import garagemods  # noqa: E402
import garagepolicevariants as gpv  # noqa: E402
import garagestock as gs  # noqa: E402
import standout  # noqa: E402
import standoutdata  # noqa: E402
from money import joaat as J  # noqa: E402
from test_garage_upgrades import _make_garage_save  # noqa: E402
from test_vehicles_all_discovered import veh_save  # noqa: E402

COMET = J('cometretro')
WIDEARCH = J('cometretro_body_kit_widearch_01')       # 6840fec1, slot body_kit
WING = J('cometretro_whaletail_wing_01')              # 67e3c6a3, slot spoiler (the Mod shop has it)
KEYS = {n: J('cometretro_config_%d' % n) for n in (5, 6, 7)}


class ConfigLooks(unittest.TestCase):
    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        compendium = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
        self.garage = g.read(self.base)
        self.spot = next(o['id'] for o in self.garage['spots'] if o['free'] and not o['experimental'])

    def test_the_three_widebody_comets(self):
        self.assertEqual(set(garagelooks.LOOKS), {(COMET, k) for k in KEYS.values()})
        self.assertEqual({garagelooks.CONFIG[COMET, k] for k in KEYS.values()}, set(KEYS))
        self.assertEqual(J('body_kit'), 0x9bbfb64c)
        self.assertEqual(WIDEARCH, 0x6840fec1)
        for n, key in KEYS.items():
            with self.subTest(config=n):
                r = garagelooks.LOOKS[COMET, key]
                self.assertIn(WIDEARCH, r['parts'])
                self.assertIn(WING, r['parts'])
                self.assertEqual(garagelooks.BODY_KIT[COMET, key], (WIDEARCH,))
                self.assertEqual(r['spec'], J('cometretro_base_spec'))
                self.assertEqual(r['spec'], gs.STOCK[COMET]['spec'])
                self.assertEqual(r['item'], g.MODELS[COMET]['item'])
                self.assertEqual(r['saved_preset'], 0)
                self.assertEqual(r['children'], ())                # the model's stock build has no rows either
                self.assertEqual(len(set(r['parts'])), len(r['parts']))
                self.assertFalse(g.OMITTED_PARTS.intersection(r['parts']))
                self.assertFalse(standout.TRACKER_PARTS.intersection(r['parts']))
                self.assertIn('(configuration %d)' % n, r['name'])
                self.assertEqual(standout.config(COMET, key), n)
                self.assertEqual(g._standout_build(COMET, key, r)['parts'], r['parts'])

    def test_no_key_shared_with_a_standout_or_police_look(self):
        for _, key in garagelooks.LOOKS:
            self.assertNotIn(key, {p for _, p in standoutdata.RECIPES})
            self.assertNotIn(key, gpv.BY_KEY)
            self.assertNotIn(key, gpv.BY_PRESET)
        # 1.54.0: the game variants' looks and standouts too (garagevariants; test_garage_game_variants.py)
        self.assertEqual(len(standout.ALL), len(standoutdata.RECIPES) + len(garagelooks.LOOKS) + len(garagevariants.LOOKS)
                         + len(garagevariants.STANDOUTS) + len(garagevariants.CALLED) + len(garagevariants.MISSION))   # 1.55.0
        self.assertEqual(len(standout.BY_PRESET), len(standout.ALL))

    def test_the_mod_shop_still_has_no_body_kit_slot(self):
        # no game-written save holds a body_kit part in a car's record as a bought mod (GAME CONFIGURATION LOOKS), so
        # the slot is not offered; the wing is (spoiler)
        self.assertNotIn('body_kit', dict(garagemods.SLOTS))
        self.assertNotIn('body_kit', garagemods.MODS[COMET])
        self.assertIn(WING, garagemods.words(garagemods.MODS[COMET]['spoiler'][0]))
        self.assertFalse(any(WIDEARCH in garagemods.words(x[0]) for x in garagemods.MODS[COMET].values()))

    def test_read_offers_them_with_their_configuration(self):
        rows = {(r['model'], r['preset']): r for r in self.garage['standouts']}
        for n, key in KEYS.items():
            r = rows['%08x' % COMET, '%08x' % key]
            self.assertTrue(r['look'])
            self.assertEqual(r['config'], n)
            self.assertIsNone(r['image'])
        self.assertEqual(sum(1 for r in rows.values() if r['look']), 3 + len(garagevariants.LOOKS))   # 1.54.0: 3 more
        self.assertTrue(all(r['config'] is None and not r['look'] for r in rows.values()
                            if (int(r['model'], 16), int(r['preset'], 16)) in standoutdata.RECIPES))

    def test_added_as_the_game_lists_it(self):
        for n, key in KEYS.items():
            with self.subTest(config=n):
                recipe = garagelooks.LOOKS[COMET, key]
                choice = {'experimental': True, 'add': [{'model': fl.hexid(COMET), 'standout': fl.hexid(key), 'spot': self.spot}]}
                out, log = g.apply(self.base, choice)
                save = fl.Save(out)
                view = g._view(save.text(g.SEC_INV))
                car, = view['vehicles']
                self.assertEqual(car['item'], recipe['item'])
                self.assertEqual(car['cols'][g.V_PRESET] & g.M32, 0)
                # no rows but the model's trunk (1.57.0, garage.py TRUNKS OF ADDED CARS: game-made '88 Comets have size 2)
                self.assertEqual([(k['item'], k['slot'], k['eq']) for k in view['kids'].get(car['guid'], ())],
                                 [(g.TRUNK_ITEM[2], g.S_TRUNK, False)])
                record, = fl.payload(save.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
                raw = g._record_raw(record)
                self.assertEqual(struct.unpack_from('<II', raw, 16), (recipe['spec'], COMET))
                self.assertEqual(g.record_words(raw), recipe['parts'])
                self.assertIn(WIDEARCH, g.record_words(raw))
                self.assertTrue(next(e for e in log if e.get('step') == 'vehicle')['experimental'])
                self.assertEqual(g.apply(out, choice), (out, []))
                with self.assertRaisesRegex(fl.FeatureError, '^experimental_only$'):
                    g.apply(self.base, {'add': choice['add']})

    def test_a_changed_look_is_refused(self):
        key = KEYS[7]
        bad = dict(garagelooks.LOOKS[COMET, key], parts=garagelooks.LOOKS[COMET, key]['parts'] + (0xbcd8a25f,))
        with self.assertRaisesRegex(fl.FeatureError, '^invalid_standout$'):
            g._standout_build(COMET, key, bad)
        with self.assertRaisesRegex(fl.FeatureError, '^invalid_standout$'):
            g._standout_build(COMET, key, dict(garagelooks.LOOKS[COMET, key], saved_preset=key))

    def test_page_shows_them_in_3d_and_in_every_language(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('data-config', app)
        self.assertRegex(app, r'info\.config')
        en = [
            'Game configuration looks',
            'The game’s own versions of a car with parts the Mod shop can’t fit, such as the wide fenders of the street racer’s ’88 Comet. Each one is added with the part list the game uses for it, without a tracker, into a free spot of a garage you already own.',
            'Not tested on a PS5 yet.',
            'Game look',
        ]
        for s in en:
            self.assertIn(s, app)
            self.assertNotIn('—', s)
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
        self.assertFalse(re.search(r'—', (ROOT / 'engine' / 'garagelooks.py').read_text('utf-8')))


if __name__ == '__main__':
    unittest.main()
