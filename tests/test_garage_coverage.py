"""Garage coverage (1.51.0): no vehicle of the game is missed by the garage editor or Add a car.

Every vehicle model of the game is either one Add a car adds as it is (a record to write: a garagedata donor, a
garagestock build, a special vehicle or an edition car) or one with a documented reason it isn't: held back, a
garage_unseen model (aircraft, boats, trains, trailers, military, emergency, trucks, utility ...: Experimental only),
a garage_seen model with no record anywhere (Experimental only: since 1.54.0 a build of the game's configuration,
GAME_BUILD below; the Kit Car still without one, NO_RECORD), the GTA+ Elegy
(Experimental only) or a game model that isn't in the catalogue at all (NOT_IN_CATALOGUE below: story and mission
variants, resolved by joaat of their names where a name is known). And nothing Add a car writes carries a tracker:
no tracker word or the marker 0x41c9fac3 in a record, no vehiclemod_*_tracker row under a car.

The game's list is the vehicle data SixNG reads from the owner's copy of the game (vehicles.json, 365 entries: 341
models, 24 of them twice, once more under the hash of a short label key); where it is on this machine the last class
checks that every one of its entries is a catalogue model or in NOT_IN_CATALOGUE. The Esskey's build is the Thicc
Esskey standout someasshole (the TwistIt handoff) confirmed on a PS5 (tools/gen_garagestock_ps5.py)."""
import json
import os
import pathlib
import struct
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import garage
import garagedata as gd
import garagestock as gs
import money

J = money.joaat
M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parent.parent
VEHICLES_JSON = os.environ.get('SG_VEHICLES_JSON', '/home/helm/sandbox/gamefiles/out/vehicles/vehicles/vehicles.json')
RECIPES = os.environ.get('SG_STANDOUT_RECIPES', '/home/helm/projects/gta-6-save/twistit-Handoff-main/'
                         'gta-vi-standout-native-269-recipes-2026-11-24.json')
NOT_ROAD = {'Aircraft', 'Watercraft', 'Trains', 'Trailers'}
MARKER = 0x41c9fac3

# garage_seen (and edition) models no game-written save and no PS5-tested build has a record for: Add a car takes them
# only with Experimental (no_parts_record), as without a record they spawn on their brake discs (CARS WITHOUT A RECORD
# in garage.py). The game's vehicle data has configurations for every one of them (untested on a PS5).
NO_RECORD = {
    'wymankitcar': 'Kit Car',
}
# 1.54.0 (GAME VARIANTS): the garage_seen models that had no record now take a build of the game's own configuration
# (garagevariants.GAME_STOCK), Experimental only (experimental_only), untested on a PS5. The Kit Car (Ultimate Edition
# content) stays without one.
GAME_BUILD = {
    'asterope2': 'Asterope GZ', 'blazer4': 'Street Blazer', 'eboost': 'FAN-E', 'emperor': "'85 Emperor",
    'journey': "'78 Journey", 'jugular': 'Jugular', 'minivan': 'Sojourn', 'nimbe': 'Nimbe', 'ragno': 'Ragno',
    'rancher': "'86 Rancher", 'reclaimerclassic': "'70 Reclaimer", 'ruiner': "'82 Ruiner", 'willard': 'Transient',
}
# vehicles.json model hashes that are no catalogue model: (name where joaat(name) is the hash, or the family its parts
# name, why it isn't offered). None of them is a model a player can own in story mode.
NOT_IN_CATALOGUE = {
    0x00000000: (None, 'empty entry of the export: no model'),
    0x0d84c659: ('bison3800_mission', 'mission variant of the Bison 3800'),
    0x85e85c24: ('bison3800_tow', 'tow variant of the Bison 3800'),
    0x42bd8f69: ('mobilityscooter_race', 'race variant of the Boomazoom ("Speedy Boomazoom")'),
    0x74b7bc25: ('reclaimerclassiccargo', "cargo variant of the '70 Reclaimer"),
    0xee6d0531: ('reclaimerflatbed', "flatbed variant of the '70 Reclaimer"),
    0x9370b19f: ('mb210_delivery', 'delivery variant of the MB2-10'),
    0xb460ae42: ('mule_delivery', 'delivery variant of the Mule'),
    0xdd9ae4f2: ('brigade_finale', 'story finale variant of the Brigade'),
    0x9260426b: ('enclosedtrailer', 'trailer'),
    0x88093e1b: (None, "the GTA+ Elegy's variant model, which the game delivers itself (an edition car)"),
    0x5b653ef6: (None, 'Sugoi variant (its parts are sugoi_*); name unknown'),
    0x88790415: (None, 'SUV variant with siren light patterns; name unknown'),
    0xb0fa08f4: (None, 'van variant (parts closest to the Taco Van); name unknown'),
}


def _catalogue():
    b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])
    return {int(c['model'], 16): c for c in garage.read(b)['catalogue']}


def why_not(mh, c):
    """None when Add a car adds the model as it is, else the reason it doesn't (c: its read() catalogue row or None)."""
    if mh in garage.HELD_BACK:
        return 'held_back'
    if c is None:
        return 'not_in_catalogue'
    if mh in garage.EDITIONS and mh in garage.EDITION_EXPERIMENTAL:
        return None if not c['noRecord'] else 'edition_experimental'
    if c['tag'] == 'garage_unseen' and not c['special']:
        return 'garage_unseen'
    if c['noRecord']:
        return 'no_record'
    if c.get('gameBuild') and not c['special']:
        return 'game_build'                              # a game-config build (GAME VARIANTS): experimental-only
    return None                                          # a curated special keeps its own opt-in path (the Ridgway)


def _words(entry):
    """The part words of a build as Save Garage writes it."""
    if entry.get('kind') == 'stock' or 'parts_hex' in entry:
        raw, _crc = garage._stock_record_raw(entry)
    else:
        raw = bytes.fromhex(entry['hex'])
    return list(garage.record_words(raw) or ())


class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = _catalogue()

    def test_every_model_is_addable_or_has_a_reason(self):
        for mh, m in garage.MODELS.items():
            reason = why_not(mh, self.cat.get(mh))
            label = '%s %08x' % (m['name'] or m['label'], mh)
            if reason is None:
                self.assertIsNotNone(garage._donor(mh, False) or (mh in garage.EDITIONS), label)
            elif reason == 'held_back':
                self.assertTrue(garage.HELD_BACK[mh], label)
                self.assertNotIn(mh, self.cat, label)
            elif reason == 'garage_unseen':
                self.assertTrue(m['reason'], label)        # the catalogue's note says why
            elif reason == 'no_record':
                self.assertEqual(NO_RECORD.get(m['name']), m['label'], label)
                self.assertIsNone(garage._donor(mh, False), label)
            elif reason == 'game_build':
                self.assertEqual(GAME_BUILD.get(m['name']), m['label'], label)
                self.assertEqual(garage._donor(mh, False)['source'], 'gamedata', label)
            else:
                self.fail('%s: %s' % (label, reason))

    def test_road_vehicles(self):
        """A road vehicle (not an aircraft, boat, train or trailer) that Add a car doesn't take as it is: garage_unseen
        with its reason, one of NO_RECORD, or held back."""
        for mh, m in garage.MODELS.items():
            if m['class'] in NOT_ROAD:
                continue
            reason = why_not(mh, self.cat.get(mh))
            self.assertIn(reason, (None, 'garage_unseen', 'no_record', 'game_build', 'held_back'), m['name'] or m['label'])

    def test_no_record_list_is_exact(self):
        flagged = {self.cat[mh]['name'] for mh in self.cat if why_not(mh, self.cat[mh]) == 'no_record'}
        self.assertEqual(flagged, set(NO_RECORD))
        built = {self.cat[mh]['name'] for mh in self.cat if why_not(mh, self.cat[mh]) == 'game_build'}
        self.assertEqual(built, set(GAME_BUILD))

    def test_esskey_has_the_ps5_tested_build(self):
        e = gs.STOCK[J('esskey')]
        self.assertEqual(e['source'], 'ps5standout')
        self.assertEqual((e['spec'], e['preset'], e['upgrades']), (J('esskey_base_spec'), 0, ()))
        self.assertIsNone(why_not(J('esskey'), self.cat[J('esskey')]))
        self.assertEqual(garage._record_mode({'model': J('esskey'), 'edition': False, 'record': 'auto'}), 'donor')

    def test_ps5_builds_only_fill_gaps(self):
        for mh, e in gs.STOCK.items():
            if e['source'] == 'ps5standout':
                self.assertEqual(garage.MODELS[mh]['tag'], 'garage_seen')
                self.assertNotIn(mh, gd.DONORS)
                self.assertNotIn(mh, garage.SPECIAL_VEHICLES)

    def test_not_in_catalogue_names(self):
        for h, (name, why) in NOT_IN_CATALOGUE.items():
            self.assertNotIn(h, garage.MODELS)
            self.assertTrue(why)
            if name:
                self.assertEqual(J(name), h, name)


class NoTracker(unittest.TestCase):
    """Nothing Add a car writes carries a tracker word, a tracker item or the marker."""
    BAD_WORDS = garage.OMITTED_PARTS | frozenset(garage.TRACKER_WORDS) | frozenset(garage.TRACKER_ITEMS) | {MARKER}

    def test_the_tracker_constants(self):
        self.assertIn(MARKER, garage.OMITTED_PARTS)
        self.assertTrue(set(garage.TRACKER_WORDS) <= garage.OMITTED_PARTS)

    def test_every_model_record_and_rows(self):
        for mh, m in garage.MODELS.items():
            if mh in garage.HELD_BACK:
                continue
            d = garage._donor(mh, False)
            if d is not None:
                self.assertFalse(set(_words(d)) & self.BAD_WORDS, m['name'] or '%08x' % mh)
            items = {r[0] for r in garage._written_child_rows(mh)}
            self.assertFalse(items & set(garage.TRACKER_ITEMS), m['name'] or '%08x' % mh)

    def test_edition_records(self):
        for mh in garage.EDITIONS:
            d = garage._donor(mh, True)
            if d is not None:
                self.assertFalse(set(_words(d)) & self.BAD_WORDS, garage.EDITIONS[mh]['model'])

    def test_ps5_builds_hold_no_tracker_as_stored(self):
        for mh, e in gs.STOCK.items():
            if e['source'] == 'ps5standout':
                words = struct.unpack('<%dI' % (len(e['parts_hex']) // 8), bytes.fromhex(e['parts_hex']))
                self.assertFalse(set(words) & self.BAD_WORDS, garage.MODELS[mh]['name'])

    def test_police_looks(self):
        for mh in garage.police_models():
            b = garage._police_build(mh)
            if b is not None:
                self.assertFalse(set(_words(b)) & self.BAD_WORDS, garage.MODELS[mh]['name'])


@unittest.skipUnless(os.path.exists(VEHICLES_JSON), "the game's vehicle data is not on this machine")
class GameList(unittest.TestCase):
    def test_every_game_model_is_catalogued_or_documented(self):
        data = json.load(open(VEHICLES_JSON, encoding='utf-8'))
        for v in data['vehicles']:
            h = int(v['model_hash'], 16)
            alt = (v.get('model_info') or {}).get('modelName')
            mh = h if h in garage.MODELS else J(alt.lower()) if alt else None
            if mh in garage.MODELS:
                continue
            self.assertIn(h, NOT_IN_CATALOGUE, '%08x %s' % (h, v.get('display_name')))

    @unittest.skipUnless(os.path.exists(RECIPES), "someasshole's standout recipes are not on this machine")
    def test_garagestock_matches_its_generator(self):
        import subprocess
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_garagestock_ps5.py'), RECIPES, VEHICLES_JSON,
                            '--check'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
