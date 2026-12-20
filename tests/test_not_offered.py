"""A pick an older version offered and this one doesn't (Discord, 4 Dec 2026: 247 Wardrobe picks and a Garage add failed
with save_not_offered on 1.48.0). 1.48.0 took Lucia's "Officer XXX" saved outfit out (outfits.RETIRED), but a save's
saved edits keep the pick and the page sends it again with the next save: it is now left out with a note instead of
refusing the whole save. Refusals that remain say which item they were about (FeatureError.detail, shown under the
message). On the synthetic save of test_outfits.py."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import guns
import items
import outfitdata as D
import outfits as O
import savedit
import test_outfits as T

OFFICER = 'l-ca6379ea'                         # Lucia's "Officer XXX", offered up to 1.47.0
DIRT_BIKE = 'l-563e915a'


def refusal(fn):
    """(code, detail) of the refusal, or None when fn wasn't refused."""
    try:
        fn()
    except fl.FeatureError as e:
        return str(e), getattr(e, 'detail', None)
    return None


class RetiredOutfit(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        self.garment = next(e['id'] for e in items.itemcatalog.ITEMS if e['l'] == 4 and e['c'] == 'L' and e['id'] not in T.OWN)

    def test_retired_and_not_offered(self):
        self.assertNotIn(OFFICER, O.BY_ID)
        self.assertEqual(O.RETIRED[OFFICER][0], 'lucia')
        self.assertTrue(all(i not in O.BY_ID for i in O.RETIRED))

    def test_the_report(self):
        # Wardrobe picks with the old outfit pick kept from an earlier save: saved, the outfit left out with a note
        edits = {'items': {'add': [{'owner': 'lucia', 'item': self.garment}]}, 'outfits': {'lucia': [OFFICER]}}
        out, log = savedit.apply(self.b, edits)
        self.assertNotEqual(out, self.b)
        want, _ = savedit.apply(self.b, {'items': edits['items']})
        self.assertEqual(out, want)                                           # exactly as without the old pick
        note = [x for x in log if x.get('skippedPicks')]
        self.assertEqual(len(note), 1)
        self.assertEqual(note[0]['skippedPicks'], ['Officer XXX'])
        self.assertIn('Officer XXX', note[0]['label'])
        self.assertEqual(note[0]['what'], 'outfits')

    def test_next_to_outfits_still_offered(self):
        out, log = savedit.apply(self.b, {'outfits': {'lucia': [OFFICER, DIRT_BIKE]}})
        want, _ = savedit.apply(self.b, {'outfits': {'lucia': [DIRT_BIKE]}})
        self.assertEqual(out, want)
        self.assertEqual([x['outfits'] for x in log if x['what'] == 'outfits' and 'outfits' in x], [[DIRT_BIKE]])
        self.assertTrue(any(x.get('skippedPicks') == ['Officer XXX'] for x in log))
        # placed: the place goes with the pick
        out2, _ = savedit.apply(self.b, {'outfits': {'lucia': {'add': [OFFICER], 'clear': ['e251a9c6'], 'place': {OFFICER: 'e251a9c6'}}}})
        self.assertEqual(out2, savedit.apply(self.b, {'outfits': {'lucia': {'add': [], 'clear': ['e251a9c6']}}})[0])

    def test_alone_changes_nothing(self):
        self.assertEqual(O.apply(self.b, {'lucia': [OFFICER]}), (self.b, []))
        self.assertEqual(savedit.apply(self.b, {'outfits': {'lucia': [OFFICER]}}), (self.b, []))   # the job's no_change

    def test_other_character_still_refused_and_named(self):
        self.assertEqual(refusal(lambda: O.apply(self.b, {'jason': [OFFICER]}))[0], 'not_offered')   # never Jason's
        code, detail = refusal(lambda: O.apply(self.b, {'lucia': [T.by('jason', 'SWAT')['id']]}))
        self.assertEqual(code, 'not_offered')
        self.assertIn('SWAT', detail)
        self.assertIn('Lucia', detail)
        self.assertEqual(refusal(lambda: O.apply(self.b, {'jason': ['j-00000000']})), ('not_offered', "Saved outfit j-00000000 can't be given to Jason"))


class NamedRefusals(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def test_items(self):
        jason_only = next(e for e in items.itemcatalog.ITEMS if e['c'] == 'J' and e.get('t'))
        code, detail = refusal(lambda: savedit.apply(self.b, {'items': {'add': [{'owner': 'lucia', 'item': jason_only['id']}]}}))
        self.assertEqual(code, 'not_offered')
        self.assertIn(jason_only['t'], detail)
        self.assertIn('0x' + jason_only['id'].upper(), detail)
        self.assertIn('Lucia', detail)
        code, detail = refusal(lambda: items.apply(self.b, {'add': [{'owner': 'lucia', 'item': '12345678'}]}))
        self.assertEqual((code, detail), ('not_offered', 'Item 0x12345678 is not in the catalogue'))
        part = next(e for e in items.itemcatalog.ITEMS if e['k'] == 'attachment' and len(e['g']) == 1)
        other = next(w for w in items.itemcatalog.GUNS if w not in part['g'])
        code, detail = refusal(lambda: items.apply(self.b, {'add': [{'owner': 'lucia', 'item': part['id'], 'gun': other}]}))
        self.assertEqual(code, 'not_offered')
        self.assertIn('0x' + part['id'].upper(), detail)
        self.assertIn('0x' + other.upper(), detail)

    def test_guns(self):
        self.assertEqual(refusal(lambda: guns._parse_specs(['0x12345678'], [])), ('not_offered', 'Weapon 0x12345678 is not offered here'))
        self.assertIn("'Hillinger M306'", guns._what(0xacbf3e81))

    def test_code_is_still_the_code(self):
        e = fl.FeatureError('not_offered', 'something')
        self.assertEqual((str(e), e.detail), ('not_offered', 'something'))
        self.assertFalse(hasattr(fl.FeatureError('not_offered'), 'detail'))
        self.assertIsInstance(e, savedit.SaveError)


if __name__ == '__main__':
    unittest.main()
