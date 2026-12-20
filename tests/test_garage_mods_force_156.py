"""The Mod shop's FORCE override (engine/garage.py MODS; 1.56.0, EXPERIMENTAL and OFFLINE only, not tested on a PS5).

force lets the Mod shop write a part the model's own data does not list -- a slot the model has no entry for, a part
that is not an option of its slot, or the stock (null) on a slot every configuration fills -- so the whole shop is
editable. It bypasses only those "the model does not support this" refusals: it NEVER writes a tracker, keeps the CRC
right, never corrupts unrelated bytes, and _apply_mods' read-back still aborts on a genuine structural error. A forced
part the game has no data for may not show or may be dropped on load (the point of the keep-a-backup warning); that
console risk is not something a test can settle, so these tests check only what the editor writes into the save.

Checked here: the request shape (force opt-in, default off, type-checked, experimental-gated); and on a copy of a real
game-written save that a forced write lets a normally-refused part through and writes it (the forced word is in the
record and the CRC is right), that under force a part the model's data does not list is accepted (logged forcedNotRead)
instead of aborting the write while every normal refusal still applies with force off, that a tracker is still refused
even forced, and that the save reads back afterwards and re-applying is a no-op."""
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import garagemods as gm
import money

J = garage.J
M32 = 0xffffffff
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked '80 Impaler and Chavos XS
IMPALER = 0x6d5e8964                     # the Impaler's record id in A6a
HAVE_GAME = os.path.exists(GAME)


def view(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


def changed_sections(a, b):
    sa, sb = fl.Save(a), fl.Save(b)
    ta, tb = {e[0]: t for e, t in zip(sa.ents, sa.secs)}, {e[0]: t for e, t in zip(sb.ents, sb.secs)}
    return {k for k in set(ta) | set(tb) if ta.get(k) != tb.get(k)}


def rec_words(b, key):
    _v, recs = view(b)
    r = next(r for r in recs if r[garage.K_REC_ID] & M32 == key)
    return list(garage.record_words(garage._record_raw(r)))


class Requests(unittest.TestCase):
    def test_force_is_opt_in_and_off_by_default(self):
        # off by default: _choice does not carry force unless asked, and False is the same as omitting it
        req = garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}}], 'experimental': True})
        self.assertNotIn('force', req['mods'][0])
        req = garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}, 'force': False}], 'experimental': True})
        self.assertNotIn('force', req['mods'][0])
        # opt-in: force true is carried through
        req = garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}, 'force': True}], 'experimental': True})
        self.assertIs(req['mods'][0]['force'], True)

    def test_force_is_type_checked(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}, 'force': 'yes'}], 'experimental': True})
        self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError) as e:          # an unknown key beside force is still refused
            garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}, 'force': True, 'x': 1}], 'experimental': True})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_force_needs_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}, 'force': True}]})
        self.assertEqual(str(e.exception), 'experimental_only')


@unittest.skipUnless(HAVE_GAME, 'the game-written save A6a is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-forcemods-')
        p = os.path.join(cls.tmp, 'A6a')
        shutil.copyfile(GAME, p)
        cls.b = open(p, 'rb').read()
        cls.imp = car(cls.b, IMPALER)
        cls.cat = {x['slot']: x for x in garage.mod_catalogue([cls.imp['model']])['models'][cls.imp['model']]}
        # a real part of the Impaler's rear-bumper slot: a MODS part, so not a tracker, but not an option of bumper_f
        cls.wrong_slot_part = cls.cat['bumper_r']['options'][0]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def apply(self, set_, force, exp=True):
        req = {'mods': [{'key': fl.hexid(IMPALER), 'set': set_, **({'force': True} if force else {})}], 'experimental': exp}
        return garage.apply(self.b, req)

    def refused(self, set_, code, force=False):
        with self.assertRaises(fl.FeatureError) as e:
            self.apply(set_, force)
        self.assertEqual(str(e.exception), code)

    # ---- force off: every normal refusal still applies (default behaviour unchanged) ----
    def test_force_off_still_refuses(self):
        self.refused({'bumper_f': self.wrong_slot_part}, 'mod_wrong_slot')      # a part of another slot
        self.refused({'skirts': None}, 'mod_wrong_slot')                        # the Impaler has no skirts slot
        self.refused({'bumper_f': '12345678'}, 'mod_unknown_part')              # not a part of any model
        self.refused({'rims': None}, 'mod_no_stock')                           # rims has no stock to go back to
        # the same calls succeed only once force is set (checked below), so force is what makes the difference

    # ---- force on: the normally-refused part is let through and written, CRC right, nothing else touched ----
    def test_forced_wrong_slot_part_is_written(self):
        part = int(self.wrong_slot_part, 16)
        self.refused({'bumper_f': self.wrong_slot_part}, 'mod_wrong_slot')      # refused without force ...
        out, log = self.apply({'bumper_f': self.wrong_slot_part}, force=True)   # ... written with it
        self.assertEqual(changed_sections(self.b, out), {money.SEC_INV, garage.SEC_VEH})
        self.assertIs(log[0]['forced'], True)
        self.assertIn('bumper_f', [k for k in log[0]['mods']])
        # the forced word is in the record, and the Impaler's record still parses and reads back as a whole
        self.assertIn(part, rec_words(out, IMPALER))
        self.assertNotIn(part, rec_words(self.b, IMPALER))
        self.assertTrue(garage.read(out))
        # every other record is byte-for-byte unchanged (no unrelated corruption)
        _v0, r0 = view(self.b)
        _v1, r1 = view(out)
        idx = next(i for i, r in enumerate(r0) if r[garage.K_REC_ID] & M32 == IMPALER)
        self.assertEqual([r for i, r in enumerate(r0) if i != idx], [r for i, r in enumerate(r1) if i != idx])

    def test_crc_is_recomputed_right(self):
        # the record read back carries the CRC the editor wrote; record_set_words on the read-back words is a no-op,
        # which only holds when the stored CRC already matches the content (a wrong CRC would change here)
        out, _ = self.apply({'bumper_f': self.wrong_slot_part}, force=True)
        _v, recs = view(out)
        r = next(r for r in recs if r[garage.K_REC_ID] & M32 == IMPALER)
        raw = garage._record_raw(r)
        raw2, _crc = garage.record_set_words(raw, list(garage.record_words(raw)))
        self.assertEqual(raw2, raw)

    def test_forced_slot_the_model_lacks(self):
        # skirts: a slot the Impaler has no entry for. The word goes in and the shop's child row is kept under the car
        self.refused({'skirts': self.wrong_slot_part}, 'mod_wrong_slot')
        out, log = self.apply({'skirts': self.wrong_slot_part}, force=True)
        self.assertIn(int(self.wrong_slot_part, 16), rec_words(out, IMPALER))
        sh = J('slotid_vmod_impaler6_base_skirts')
        v1, _ = view(out)
        r = next(r for r in v1['vehicles'] if r['cols'][garage.V_KEY] & M32 == IMPALER)
        item = gm.ITEM.get(int(self.wrong_slot_part, 16), 0)
        self.assertEqual([k['item'] for k in v1['kids'].get(r['guid'], ()) if k['slot'] == sh],
                         [item] if item else [])
        self.assertTrue(garage.read(out))

    def test_read_back_mismatch_is_accepted_not_aborted(self):
        # a part the model's data does not list cannot be attributed to its slot on read-back; without force that is a
        # hard verify_failed, with force it is accepted and logged (forcedNotRead) rather than aborting the write
        out, log = self.apply({'bumper_f': self.wrong_slot_part}, force=True)
        self.assertIn('forcedNotRead', log[0])
        self.assertIn(gm.LABELS['bumper_f'], log[0]['forcedNotRead'])
        # the car reads back, the save is whole, and the forced word is really there
        self.assertIn(int(self.wrong_slot_part, 16), rec_words(out, IMPALER))

    def test_forced_stock_on_non_nullable_slot(self):
        self.refused({'rims': None}, 'mod_no_stock')                           # refused without force
        before = car(self.b, IMPALER)['mods']['slots']['rims']['part']
        self.assertIsNotNone(before)
        out, log = self.apply({'rims': None}, force=True)                      # forced: the rim word taken out
        self.assertIs(log[0]['forced'], True)
        self.assertNotIn(int(before, 16), rec_words(out, IMPALER))
        self.assertTrue(garage.read(out))

    def test_tracker_still_refused_even_forced(self):
        # force overrides model support, never the integrity rules: a tracker word is never written, forced or not
        self.refused({'bumper_f': '3a402c7e'}, 'mod_tracker', force=True)
        self.refused({'bumper_f': 'bcd8a25f'}, 'mod_tracker', force=True)
        self.refused({'skirts': '3a402c7e'}, 'mod_tracker', force=True)        # a slot the model lacks, too

    def test_forced_write_is_idempotent(self):
        out, _ = self.apply({'bumper_f': self.wrong_slot_part}, force=True)
        out2, log2 = garage.apply(out, {'mods': [{'key': fl.hexid(IMPALER), 'set': {'bumper_f': self.wrong_slot_part},
                                                  'force': True}], 'experimental': True})
        self.assertEqual((out2, log2), (out, []))


if __name__ == '__main__':
    unittest.main()
