# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #499 (Discord, heavily requested): restore Jason's Key Lento house as an owned safehouse after Chapter 1.

safehouse.apply makes a post-Chapter-1 / burnt save look like a Chapter 1 save for that house, changing only the two
things that differ between the owner's own clean Chapter 1 saves and post-Chapter-1 saves on the development machine:
  1. ownership of property 0x85e736e9 (its parking container 0x29a5f3a0 / slot 0xbbaa729f and garage 0xb614395b),
     added through garage.apply's give machinery; and
  2. the estate entry 0x4fdf20e8 ("Jason's Keys House") in section e576e2f2, its flag 0x67d26872 switched 0 -> 1.

Synthetic saves (nothing from a real save) cover the estate flip in isolation, the read-back gate that refuses a bad
write with nothing written, and the clean refusals. The owner's corpus saves, when present on this machine, cover the
full restore end to end and that a restored post-Chapter-1 save matches a genuine Chapter 1 owner's ownership and
estate state."""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import safehouse

ESTATE = 0x4fdf20e8
K_ELIST, K_EKEY, K_EFLAG, K_EOWNER = '$0xb75e2e50', '$key', '$0x67d26872', '$0x8c060170'

# the owner's own decrypted saves on the development machine (skipUnless: absent on a fresh clone)
POST = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000'
CH1 = ('/home/helm/projects/gta-6-save/save-garage/data/consoles/C0151B94DE35/sessions/20261202-142816/dec/'
       'sdimg_SAVEDATASARC0007/SARC0007')


def estate_section(rows):
    """A synthetic e576e2f2 place-list section from [(key hash, flag, owner)]."""
    payload = {K_ELIST: [{K_EKEY: '0x%08x' % k, K_EFLAG: f, K_EOWNER: o} for k, f, o in rows]}
    return synth.code_section(safehouse.SEC_ESTATE, payload)


def save_with_estate(rows):
    return synth.container([(safehouse.SEC_ESTATE, estate_section(rows))])


class EstateFlip(unittest.TestCase):
    def test_switches_off_to_on_in_place(self):
        b = save_with_estate([(0x11111111, 1, 2), (ESTATE, 0, 1), (0x22222222, 0, 2)])
        out, changed = safehouse._switch_estate_on(b)
        self.assertTrue(changed)
        self.assertEqual(safehouse._estate_row(fl.Save(out).text(safehouse.SEC_ESTATE))[0], 1)
        # only the house's flag changed: the other two rows are byte for byte the same
        d0 = fl.payload(fl.Save(b).text(safehouse.SEC_ESTATE), safehouse.SEC_ESTATE)[K_ELIST]
        d1 = fl.payload(fl.Save(out).text(safehouse.SEC_ESTATE), safehouse.SEC_ESTATE)[K_ELIST]
        self.assertEqual([r for r in d0 if r[K_EKEY] != '0x%08x' % ESTATE],
                         [r for r in d1 if r[K_EKEY] != '0x%08x' % ESTATE])
        self.assertEqual(len(out), len(b))                      # the flip is byte-length neutral

    def test_idempotent(self):
        b = save_with_estate([(ESTATE, 0, 1)])
        out, changed = safehouse._switch_estate_on(b)
        self.assertTrue(changed)
        out2, changed2 = safehouse._switch_estate_on(out)
        self.assertFalse(changed2)
        self.assertEqual(out2, out)                             # the same edit twice gives the same bytes

    def test_already_on_is_noop(self):
        b = save_with_estate([(ESTATE, 1, 1)])
        out, changed = safehouse._switch_estate_on(b)
        self.assertFalse(changed)
        self.assertEqual(out, b)

    def test_missing_row_refused_nothing_written(self):
        b = save_with_estate([(0x11111111, 0, 2), (0x22222222, 1, 2)])
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse._switch_estate_on(b)
        self.assertEqual(str(cm.exception), 'safehouse_not_restorable')

    def test_malformed_flag_refused_nothing_written(self):
        # a flag that is not 0 or 1 is an unexpected shape: refused, nothing written
        b = save_with_estate([(ESTATE, 2, 1)])
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse._switch_estate_on(b)
        self.assertEqual(str(cm.exception), 'layout_changed')

    def test_bad_write_is_caught_by_readback(self):
        # if the write came out wrong, the read-back gate refuses it (verify_failed) and nothing is kept
        b = save_with_estate([(ESTATE, 0, 1)])

        def corrupt(self):
            good = synth.container([(safehouse.SEC_ESTATE, estate_section([(ESTATE, 0, 1)]))])
            return good                                         # "build" returns a save where the flag never changed
        with mock.patch.object(fl.Save, 'build', corrupt):
            with self.assertRaises(fl.FeatureError) as cm:
                safehouse._switch_estate_on(b)
        self.assertEqual(str(cm.exception), 'verify_failed')


class Refusals(unittest.TestCase):
    def test_experimental_required(self):
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse.apply(save_with_estate([(ESTATE, 0, 1)]), {})
        self.assertEqual(str(cm.exception), 'experimental_only')

    def test_bad_request_shape(self):
        for bad in ({'experimental': True, 'x': 1}, [], 'nope', {'experimental': False}):
            with self.assertRaises(fl.FeatureError):
                safehouse.apply(save_with_estate([(ESTATE, 0, 1)]), bad)

    def test_wrong_shape_save_refused(self):
        # a save with no property_storage (nor the inventory section) cannot be restored, nothing written
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse.apply(save_with_estate([(ESTATE, 0, 1)]), {'experimental': True})
        self.assertEqual(str(cm.exception), 'safehouse_not_restorable')

    def test_junk_bytes_refused(self):
        with self.assertRaises(fl.FeatureError):
            safehouse.apply(b'not a save at all', {'experimental': True})


class ReadSynthetic(unittest.TestCase):
    def test_read_reports_estate_and_shape(self):
        r = safehouse.read(save_with_estate([(ESTATE, 1, 1)]))
        self.assertTrue(r['estateOn'])
        self.assertFalse(r['owned'])                            # no property_storage in the synthetic save
        self.assertFalse(r['restorable'])                       # wrong shape to restore (no property_storage)


@unittest.skipUnless(os.path.exists(POST), 'owner corpus save absent')
class ReferenceSaves(unittest.TestCase):
    def setUp(self):
        with open(POST, 'rb') as fh:
            self.post = fh.read()

    def test_restore_owns_property_and_switches_estate_on(self):
        self.assertEqual(safehouse.read(self.post), {'owned': False, 'estateOn': False, 'restorable': True, 'alreadyRestored': False})
        out, log = safehouse.apply(self.post, {'experimental': True})
        self.assertEqual(safehouse.read(out), {'owned': True, 'estateOn': True, 'restorable': True, 'alreadyRestored': True})
        # the give reports the property and the estate switch, and warns it is experimental with the exterior caveat
        steps = [x['step'] for x in log]
        self.assertIn('estate', steps)
        self.assertIn('note', steps)
        self.assertTrue(any('burnt' in x['label'] for x in log))

    def test_no_corruption_round_trip_and_problem_none(self):
        import garage
        out, _ = safehouse.apply(self.post, {'experimental': True})
        self.assertIsNone(garage.read(out)['problem'])          # read() sees a clean save after the restore
        self.assertEqual(fl.Save(out).build(), out)             # round-trip stable

    def test_idempotent_on_reference(self):
        out, _ = safehouse.apply(self.post, {'experimental': True})
        out2, log2 = safehouse.apply(out, {'experimental': True})
        self.assertEqual(log2, [])
        self.assertEqual(out2, out)

    @unittest.skipUnless(os.path.exists(CH1), 'genuine Chapter 1 owner save absent')
    def test_matches_genuine_chapter1_state(self):
        with open(CH1, 'rb') as fh:
            ch1 = fh.read()
        self.assertEqual(safehouse.read(ch1)['owned'], True)
        self.assertEqual(safehouse.estate_on(ch1), True)        # a genuine Chapter 1 owner has the estate on (flag 1)
        out, _ = safehouse.apply(self.post, {'experimental': True})
        # restored post-Chapter-1 save reaches the same ownership + estate state the genuine Chapter 1 save holds
        self.assertEqual(safehouse.read(out)['owned'], safehouse.read(ch1)['owned'])
        self.assertEqual(safehouse.estate_on(out), safehouse.estate_on(ch1))
        # a genuine Chapter 1 save is already restored: applying is a clean no-op
        o, log = safehouse.apply(ch1, {'experimental': True})
        self.assertEqual(log, [])
        self.assertEqual(o, ch1)


if __name__ == '__main__':
    unittest.main()
