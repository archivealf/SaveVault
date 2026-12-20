"""Change eye colour (1.66.0, eyecolour, EXPERIMENTAL). engine/eyecolour.py has the research.

What is checked here:
* every eye-colour kit (the two own eye kits of each character, and the community-confirmed blue 56fa904d for Lucia) has
  a render-cache entry in charlookscache.py / charlooks.ALL_CACHE, built offline from the game's wardrobe records;
* read: the current worn eye kit and the per-character offer;
* apply: the chosen eye kit goes into every head-set look record where the old one was (its state kept), its 0xcabbe057
  entry into an EMPTY second-zone cache slot, with every one of the save's own cache entries kept byte for byte, every
  other kit of the records unchanged, only the Character looks section changed, and the same edit again doing nothing;
* THE HARD SAFETY LINE: a write that does not round-trip is refused as verify_failed and nothing is persisted; a second
  character's look records and cache are untouched; a placement that drops a save-owned entry is refused;
* the refusals (not_allowed, not_compatible, experimental_off, bad_request);
* the real Save edits path (savedit.apply with an 'eyeColour' edit).
Runs against copies of the local decrypted saves (read only); skipped when they are not on this machine."""
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine on sys.path)

import charlooks as L
import charlookscache as CC
import eyecolour as E
import featurelib as fl
import savedit

SAVES = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/'
LUCIA = SAVES + 'sdimg_SAVEDATASARC0000/SARC0000'
JASON = SAVES + 'sdimg_SAVEDATASARC0002/SARC0002'
BASE = E.BASE


def _looks(b):
    return fl.Save(b).text(L.LOOKS)


def _eyes(b, who):
    return {slot: [(k, s) for k, s in (kits or []) if L._role(who, k) == 'eyes']
            for slot, _, kits in L.records(_looks(b), who)}


def _cache_ids(b, who):
    return [L._kitid(e) for e in L.worn_state(_looks(b), who)['cache'][1]]


class Data(unittest.TestCase):
    def test_entries_built(self):
        ents = CC.entries()
        for h in ('9b098d4e', 'cd0b9b15', '56fa904d', '7e8e71e1', '90355d25'):
            self.assertIn(h, ents, '%s should have a built render-cache entry' % h)
            self.assertIn(h, L.ALL_CACHE)

    def test_catalogue_matches_kit_list(self):
        self.assertEqual(set(c['kit'] for cs in E.EYE_COLOURS.values() for c in cs), set(L.EYE_COLOUR_KITS))
        # the confirmed blue is Lucia's; it is not offered on Jason (eye kits are body-specific)
        self.assertIn('56fa904d', [c['kit'] for c in E.EYE_COLOURS['lucia']])
        self.assertNotIn('56fa904d', [c['kit'] for c in E.EYE_COLOURS['jason']])

    def test_eye_kits_are_role_eyes(self):
        for who, cs in E.EYE_COLOURS.items():
            for c in cs:
                self.assertEqual(L._role(who, c['kit']), 'eyes', c)


@unittest.skipUnless(os.path.exists(LUCIA) and os.path.exists(JASON), 'the local decrypted saves are not on this machine')
class Apply(unittest.TestCase):
    def setUp(self):
        with open(LUCIA, 'rb') as f:
            self.lb = f.read()
        with open(JASON, 'rb') as f:
            self.jb = f.read()

    def test_read_offers_per_character(self):
        r = E.read(self.lb)
        self.assertTrue(r['lucia']['on'])
        self.assertEqual(r['lucia']['current'], '9b098d4e')
        self.assertEqual({o['hash'] for o in r['lucia']['offer']}, {'9b098d4e', 'cd0b9b15', '56fa904d'})
        self.assertEqual({o['hash'] for o in E.read(self.jb)['jason']['offer']}, {'7e8e71e1', '90355d25'})

    def test_blue_on_lucia(self):
        before = _eyes(self.lb, 'lucia')
        out, log = E.apply(self.lb, {'experimental': True, 'lucia': {'kit': '56fa904d'}})
        self.assertNotEqual(out, self.lb)
        # every head record that held an eye kit now holds blue, state kept
        for slot, es in _eyes(out, 'lucia').items():
            if before[slot]:
                self.assertEqual(es, [('56fa904d', BASE)])
        self.assertIn('56fa904d', _cache_ids(out, 'lucia'))
        idx = _cache_ids(out, 'lucia').index('56fa904d')
        self.assertTrue(L.CACHE_A <= idx < L.CACHE_A + L.CACHE_B)          # second-zone hole
        for e in L.worn_state(_looks(self.lb), 'lucia')['cache'][1]:       # save's own entries kept byte for byte
            if e != L.EMPTY_ENTRY:
                self.assertIn(e, L.worn_state(_looks(out), 'lucia')['cache'][1])
        self.assertTrue(log and log[0]['experimental'] and log[0]['kit'] == '56fa904d' and log[0]['from'] == '9b098d4e')

    def test_jason_swaps_every_head_record(self):
        out, _ = E.apply(self.jb, {'experimental': True, 'jason': {'kit': '7e8e71e1'}})
        eyes = _eyes(out, 'jason')
        self.assertTrue(len(eyes) >= 2)                                   # Jason's save keeps two head records
        for es in eyes.values():
            self.assertEqual(es, [('7e8e71e1', BASE)])
        self.assertIn('7e8e71e1', _cache_ids(out, 'jason'))

    def test_only_looks_section_changes(self):
        out, _ = E.apply(self.lb, {'experimental': True, 'lucia': {'kit': '56fa904d'}})
        s0, s2 = fl.Save(self.lb), fl.Save(out)
        ei = s0.index(L.LOOKS)
        self.assertEqual(len(s0.secs), len(s2.secs))
        for i, (x, y) in enumerate(zip(s0.secs, s2.secs)):
            if i != ei:
                self.assertEqual(x, y, 'section %d must be untouched' % i)

    def test_other_kits_of_the_record_unchanged(self):
        before = {slot: kits for slot, _, kits in L.records(_looks(self.lb), 'lucia')}
        out, _ = E.apply(self.lb, {'experimental': True, 'lucia': {'kit': '56fa904d'}})
        after = {slot: kits for slot, _, kits in L.records(_looks(out), 'lucia')}
        self.assertEqual(set(before), set(after))
        for slot in before:
            want = [('56fa904d' if k == '9b098d4e' and L._role('lucia', k) == 'eyes' else k, s)
                    for k, s in before[slot]]
            self.assertEqual(after[slot], want)

    def test_second_character_untouched(self):
        out, _ = E.apply(self.jb, {'experimental': True, 'jason': {'kit': '7e8e71e1'}})
        self.assertEqual(_eyes(self.jb, 'lucia'), _eyes(out, 'lucia'))
        self.assertEqual(_cache_ids(self.jb, 'lucia'), _cache_ids(out, 'lucia'))

    def test_idempotent_and_noop_on_current(self):
        edit = {'experimental': True, 'lucia': {'kit': '56fa904d'}}
        out, _ = E.apply(self.lb, edit)
        out2, log2 = E.apply(out, edit)
        self.assertEqual(out2, out)
        self.assertEqual(log2, [])
        # choosing the colour already worn changes nothing
        cur = E.read(self.lb)['lucia']['current']
        o3, l3 = E.apply(self.lb, {'experimental': True, 'lucia': {'kit': cur}})
        self.assertEqual(o3, self.lb)
        self.assertEqual(l3, [])

    def test_bad_write_refused_nothing_persisted(self):
        edit = {'experimental': True, 'lucia': {'kit': '56fa904d'}}
        with mock.patch.object(E, '_swap_record', lambda t, span, old, new: b'[]'):
            with self.assertRaises(fl.FeatureError) as cm:
                E.apply(self.lb, edit)
        self.assertEqual(cm.exception.args[0], 'verify_failed')

    def test_cache_drop_refused(self):
        real = E._place_cache

        def bad(cache, entry):
            got = real(cache, entry)
            got[0] = L.EMPTY_ENTRY                                        # pretend we clobbered a save-owned entry
            return got
        with mock.patch.object(E, '_place_cache', bad):
            with self.assertRaises(fl.FeatureError) as cm:
                E.apply(self.lb, {'experimental': True, 'lucia': {'kit': '56fa904d'}})
        self.assertEqual(cm.exception.args[0], 'verify_failed')

    def test_refusals(self):
        cases = [
            ({'experimental': True, 'jason': {'kit': '56fa904d'}}, 'not_compatible'),     # blue is Lucia's body
            ({'experimental': True, 'lucia': {'kit': 'deadbeef'}}, 'not_allowed'),
            ({'lucia': {'kit': '56fa904d'}}, 'experimental_off'),
            ({'experimental': True, 'lucia': {'kit': 'nothex'}}, 'bad_request'),
        ]
        for edit, code in cases:
            b = self.jb if 'jason' in edit else self.lb
            with self.assertRaises(fl.FeatureError) as cm:
                E.apply(b, edit)
            self.assertEqual(cm.exception.args[0], code, edit)

    def test_through_savedit(self):
        out, log = savedit.apply(self.lb, {'eyeColour': {'experimental': True, 'lucia': {'kit': '56fa904d'}}})
        self.assertIn('56fa904d', _cache_ids(out, 'lucia'))
        self.assertEqual(_eyes(out, 'lucia')[0x3db5f65a], [('56fa904d', BASE)])
        self.assertTrue(any(e.get('feature') == 'eyecolour' for e in log))


if __name__ == '__main__':
    unittest.main()
