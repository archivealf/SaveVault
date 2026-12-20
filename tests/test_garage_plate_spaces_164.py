"""A licence plate with leading blanks (1.64.0; Discord thread 1582523016439664802: a player added the plate "      30",
six blanks then 30, and afterwards "can not change the plate anymore. The plate menu lost").

Such a plate has nothing left of the state emblem, so the two half-boxes of the plate editor can't show it (the left
half would be empty). The engine reads and re-edits it like any other plate (the 8 positions as typed, EXACT POSITIONS
in garage.py); the page's plate control must open in All-8-positions mode holding the current plate, the way a car being
added does (gaPickPlate), so the plate is loaded and editable instead of two empty boxes that look like a lost plate.
"""
import json
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  adds engine/ to sys.path
import featurelib as fl
import garage
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

M32 = 0xffffffff
PADDED = '      30'            # six blanks then 30: nothing left of the emblem, the right half is " 30"


class Engine(unittest.TestCase):
    def save(self):
        from test_garage_upgrades import _make_garage_save
        return _make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x6401, 'plate': PADDED.encode()},
            {'model': 'comet7', 'spot': 2, 'key': 0x6403, 'plate': b'AR2  28X'},
        ])

    def test_a_space_padded_plate_reads_and_can_be_changed(self):
        b = self.save()
        cars = {v['key']: v for v in garage.read(b)['vehicles']}
        c = cars['00006401']
        # it reads as the plate it is, set, editable (not disabled), PS5-tested (a garage-form record), last spot filled
        self.assertEqual((c['plate'], c['plateState'], c['plateEdit'], c['plateWhy'], c['plateReverts'], c['plateTested']),
                         (PADDED, 'set', True, None, False, True))
        # it can be changed to a new plate, and the new plate reads back
        out, log = garage.apply(b, {'plates': [{'key': '00006401', 'from': PADDED, 'to': 'AB CDE'}]})
        self.assertEqual([e['step'] for e in log], ['plate'])
        self.assertEqual({v['key']: v for v in garage.read(out)['vehicles']}['00006401']['plate'], 'AB   CDE')
        # and a space-padded plate round-trips: set one back, 8 positions as typed, still readable and editable
        out2, _ = garage.apply(out, {'plates': [{'key': '00006401', 'from': 'AB   CDE', 'to': PADDED}]}, )
        c2 = {v['key']: v for v in garage.read(out2)['vehicles']}['00006401']
        self.assertEqual((c2['plate'], c2['plateState'], c2['plateEdit']), (PADDED, 'set', True))
        # only the plate bytes and the CRC changed, nothing else of the record
        s0, s2 = fl.Save(b), fl.Save(out2)
        r0 = fl.payload(s0.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        r2 = fl.payload(s2.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        for a, c in zip(r0, r2):
            if a[garage.K_REC_ID] & M32 == 0x6401:
                raw0, raw2 = bytes(a[garage.K_REC_BYTES]['$data']), bytes(c[garage.K_REC_BYTES]['$data'])
                self.assertEqual(garage.record_plate(raw0)[2], garage.record_plate(raw2)[2])   # the same 8 bytes back
            else:
                self.assertEqual(a, c)

    def test_a_blank_padded_plate_written_as_eight_positions_round_trips(self):
        # garage.plate_bytes keeps the 8 positions as typed: "      30" stays its 8 bytes, re-readable as the same plate
        b8 = garage.plate_bytes(PADDED)
        self.assertEqual(b8, PADDED.encode())
        self.assertEqual(garage.plate_text(b8), PADDED)
        self.assertEqual(garage.plate_state(b8), 'set')


class PageControl(unittest.TestCase):
    """ui/app.js: the parked-car plate control (gaPlateCtl) opens in All-8-positions (exact) mode for a plate the halves
    can't show, holding the current plate, the same as the add path (gaPickPlate). Run under Node against the page's own
    plate helpers (gaParsePlate, gaHalves, gaLay), as PageBoxes does."""
    NODE = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const i = src.indexOf('  const GA_HALF = 3'), j = src.indexOf('  // the plate as the game lays it out');
eval(src.slice(i, j).replace(/^  const /gm, 'var ').replace(/^  function (\w+)/gm, 'var $1 = function'));
// gaPlateCtl's decision for a parked car's current plate with no draft (p is null): halves when gaHalves can show it,
// else exact (the All-8 box). This mirrors the one line in gaPlateCtl under test.
const ctl = plate => {
  const h = gaHalves(plate) || {l: '', r: ''};
  const x8 = plate ? String(plate).padEnd(GA_LEN) : '';
  const cur = plate ? gaParsePlate(String(plate).padEnd(GA_LEN)) : null;
  const exact = !!(cur && !cur.error && (cur.exact || cur.blank));
  return {l: h.l, r: h.r, x8, exact};
};
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(ctl)));
"""
    PLATES = ['      30', 'EN4  76T', '  AB  CD', '        ', 'ABC  DE', '2F    2F']

    def test_the_control_opens_in_exact_mode_for_a_plate_the_halves_cannot_show(self):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        ui = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
        out = json.loads(nodescript.run(['node', '-e', self.NODE, str(ui), json.dumps(self.PLATES)],
                                        capture_output=True, text=True, check=True).stdout)
        got = {p: o for p, o in zip(self.PLATES, out)}
        # a leading-blank plate: empty halves, but the All-8 box holds it and the control is in exact mode (not disabled)
        self.assertEqual(got['      30'], {'l': '', 'r': '', 'x8': '      30', 'exact': True})
        self.assertEqual(got['  AB  CD'], {'l': '', 'r': '', 'x8': '  AB  CD', 'exact': True})
        # a blank plate is exact too; a normal plate still fills the two halves and is not exact
        self.assertEqual(got['        '], {'l': '', 'r': '', 'x8': '        ', 'exact': True})
        self.assertEqual(got['EN4  76T'], {'l': 'EN4', 'r': '76T', 'x8': 'EN4  76T', 'exact': False})
        self.assertEqual(got['2F    2F'], {'l': '2F', 'r': '2F', 'x8': '2F    2F', 'exact': False})
        # a plate whose last spot is blank (reverts, #161) is left to its own warning path, not exact mode
        self.assertEqual(got['ABC  DE'], {'l': '', 'r': '', 'x8': 'ABC  DE ', 'exact': False})

    def test_gaPlateCtl_takes_exact_from_the_current_plate_not_only_a_draft(self):
        # guard the fix in source: the exact flag is computed from the car's current plate (cur), not just a draft (p)
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('cur = !p && v.plate ? gaParsePlate(String(v.plate).padEnd(GA_LEN))', js)
        self.assertIn('cur && !cur.error && (cur.exact || cur.blank)', js)


if __name__ == '__main__':
    unittest.main()
