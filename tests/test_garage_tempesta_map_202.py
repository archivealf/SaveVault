"""GitHub #202 (MartinXJason): a police Valiant Tempesta added in Police & emergency, registered to Jason, "arrives,
drives and can be called with ScooterBrothers but never shows on the map as a personal vehicle". The map's personal
vehicle blip is a runtime thing the game gives the one active personal vehicle (ScriptVehicleTracking), never a car
parked in a garage spot, and the game does not make a police or emergency vehicle one (garage.py MAP BLIP / PERSONAL
VEHICLE). So there is no save field to set: the fix is to not write a wrong value and to say so in the section.

These tests pin that the police Valiant Tempesta's vehicle row is, column for column, the same owned-car row a plain
Tempesta added to the same spot and registered to the same character gets (so nothing a mapped car has is missing from
it), that it carries no tracker word and no tracker row (so this does not re-add the tracker Remove tracker takes out),
and that the add writes nothing into ScriptVehicleTracking (so it does not fake a personal vehicle or re-add a serial
pull request #86 cleans out)."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import garagepolicevariants as gpv
import money

M32 = 0xffffffff
J = money.joaat
TEMPESTA = J('tempesta')
VALIANT = 0x1f500350                                    # the Valiant Tempesta's preset hash (Police & emergency)
JASON = J('player_jason') & M32                         # 0x072b3ff4, the owner value a mapped personal vehicle has
GAME = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A6a'   # game-written, end of story
FREE = '72254fb4:0'                                     # a free garage spot in A6a (Paradise Garage, as in the report)
# the columns that must match a plain owned car (everything but the per-car GUID, SerialNumber and SaveKey, which are
# fresh and unique by design): the row's own identity columns and both bool columns
SAME_COLS = (money.K_ITEM, money.K_SLOT, money.K_QTY, money.K_FLAG, garage.V_IMPOUND, garage.V_PARK, garage.V_B3,
             garage.V_A5, garage.V_BITS, garage.V_OWNER, garage.V_PROP, garage.V_REPAIR, garage.V_PRESET, garage.V_X95,
             garage.V_RADIO)


def _add(b, police):
    a = {'model': '%08x' % TEMPESTA, 'spot': FREE, 'record': 'donor', 'owner': 'jason'}
    if police:
        a.update({'police': True, 'variant': '%08x' % VALIANT})
    return garage.apply(b, {'add': [a], 'experimental': True})[0]


def _new_car(before, after):
    """The one vehicle row the add made (cols), its child rows, and its record's bytes."""
    s = fl.Save(after)
    v0 = garage._view(fl.Save(before).text(money.SEC_INV))
    v1 = garage._view(s.text(money.SEC_INV))
    old = {r['guid'] for r in v0['vehicles']}
    (r,) = [r for r in v1['vehicles'] if r['guid'] not in old]
    recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    (raw,) = [garage._record_raw(x) for x in recs if x[garage.K_REC_ID] & M32 == r['cols'][garage.V_KEY] & M32]
    kids = v1['kids'].get(r['guid'], [])
    return r, kids, raw


@unittest.skipUnless(os.path.exists(GAME), 'the game-written save A6a is not on this machine')
class TempestaMap(unittest.TestCase):
    def setUp(self):
        self.base = pathlib.Path(GAME).read_bytes()
        self.plain = _new_car(self.base, _add(self.base, police=False))
        self.police = _new_car(self.base, _add(self.base, police=True))

    def test_the_valiant_tempesta_is_a_land_standout_offered_in_police_and_emergency(self):
        v = gpv.BY_PRESET[VALIANT]
        self.assertEqual(v['model'], TEMPESTA)
        self.assertIsNotNone(v['preset'])               # a standout (a configuration has preset None)

    def test_the_row_is_the_same_owned_car_a_plain_tempesta_gets(self):
        # every structural column is identical to a plain Tempesta added to the same spot, registered to Jason: so the
        # police car is a personal vehicle no less than a plain one, and no map/blip field is missing from it
        pc, qc = self.plain[0]['cols'], self.police[0]['cols']
        for k in SAME_COLS:
            self.assertEqual(pc[k], qc[k], 'column %s differs' % k)
        # and the values a mapped owned car has
        self.assertEqual(qc[garage.V_BITS], garage.PARKED_BITS)         # 32, an owned garage car (not 0x820, not 0x10)
        self.assertEqual(qc[garage.V_OWNER] & M32, JASON)              # registered to Jason
        self.assertEqual(qc[garage.V_PRESET], 0)                       # OriginalPresets 0, as a plain add writes
        self.assertTrue(qc[garage.V_PROP])                             # parked in a garage (Properties set)
        self.assertEqual(qc[garage.V_PARK] & M32, qc[money.K_SLOT] & M32)   # ParkingSpots == SlotIds, a garage car

    def test_the_serial_is_fresh_nonzero_and_not_already_tracked(self):
        # a real per-car SerialNumber (never 0, never a model/config hash): the game keys a personal vehicle by it at
        # runtime, so the added car has one free to be named, not one already in use
        qser = self.police[0]['cols'][garage.V_SERIAL] & M32
        self.assertTrue(qser)
        self.assertNotEqual(qser, TEMPESTA & M32)
        self.assertNotIn(qser, garage._tracked_serials(json.loads(fl.Save(self.base).text(garage.SEC_TRACK))))

    def test_no_tracker_word_and_no_tracker_row(self):
        # distinct from the tracker Remove tracker takes out: the police variant carries none, and this does not add one
        words = set(garage.record_words(self.police[2]) or ())
        self.assertFalse(words & set(garage.TRACKER_WORDS), 'a tracker word was written')
        self.assertFalse(words & set(garage.OMITTED_PARTS), 'an omitted part (marker/tracker) was written')
        for kid in self.police[1]:
            self.assertNotIn(kid['item'] & M32, set(garage.TRACKER_ITEMS), 'a vehiclemod tracker row was written')

    def test_the_add_writes_nothing_into_scriptvehicletracking(self):
        # it does not fake a personal vehicle (no serial added to the personal/world/last lists) and does not re-add a
        # serial pull request #86 cleans out: the tracking section is byte-for-byte unchanged by the add
        after = _add(self.base, police=True)
        self.assertEqual(fl.Save(self.base).text(garage.SEC_TRACK), fl.Save(after).text(garage.SEC_TRACK))


if __name__ == '__main__':
    unittest.main()
