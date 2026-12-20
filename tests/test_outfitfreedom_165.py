"""Outfit editor freedom (outfitfreedom-165): the legacy Outfit editor's "Add any item" control gets the same creative
freedom the new Wardrobe's "NPC clothes" just did. The engine side is the existing allowUnwritten override
(engine/outfiteditor.py): an arbitrary HEX8 the catalogue does not hold, at a valid worn state, is written as
'unwritten_garment' when the slot allows it, refused as 'unverified_garment' without the switch, and refused as
'bad_state' when the state is not one the game writes, override or not. The page side is checked by the add-any-item
control and its apply wiring in ui/app.js. Synthetic saves only (nothing from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import items
import outfiteditor as X
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')

EMPTY = '563e915a'                                                # an outfit slot, empty in the fixture
BASE = '44e21c90'                                                 # a worn state the game writes (equip.BASE)
BAD_STATE = '12345678'                                            # a value no record, bundled outfit or known word has
ANY = 'abcdef12'                                                  # an arbitrary code the catalogue does not hold


def edit(allow, state=BASE, who='jason'):
    target = {'kits': [[ANY, state]], 'label': 'cbe62f7c'}        # cbe62f7c: the game's generic "Outfit" label
    if allow is not None:
        target['allowUnwritten'] = allow
    return {who: {'slots': {EMPTY: target}}}


def code(fn):
    try:
        fn()
    except savedit.SaveError as e:                               # FeatureError is one
        return str(e)
    return None


class Engine(unittest.TestCase):
    def setUp(self):
        self.b = T.save()

    def test_the_hash_really_is_outside_the_catalogue(self):
        # the whole point: this must work for a code nothing in the catalogue holds
        self.assertNotIn(int(ANY, 16), items.ITEMS)

    def test_arbitrary_hash_is_written_as_unwritten_garment_with_the_switch(self):
        self.assertEqual(X.check(self.b, edit(True))['jason'][EMPTY], ['unwritten_garment'])

    def test_arbitrary_hash_is_refused_without_the_switch(self):
        self.assertEqual(code(lambda: X.check(self.b, edit(False))), 'unverified_garment')
        self.assertEqual(code(lambda: X.check(self.b, edit(None))), 'unverified_garment')

    def test_a_bad_state_is_refused_as_bad_state_even_with_the_switch(self):
        self.assertEqual(code(lambda: X.check(self.b, edit(True, BAD_STATE))), 'bad_state')

    def test_apply_writes_the_arbitrary_hash_into_the_chosen_slot(self):
        out, log = X.apply(self.b, edit(True))
        self.assertNotEqual(out, self.b)
        self.assertIn('outfits', [x.get('what') for x in log])
        chars = {c['key']: c for c in X.read(out)['characters']}
        slot = next(s for s in chars['jason']['slots'] if s['slot'] == EMPTY)
        self.assertEqual([(k['id'], k['state']) for k in slot['kits']], [(ANY, BASE)])

    def test_apply_refuses_a_bad_state(self):
        self.assertEqual(code(lambda: X.apply(self.b, edit(True, BAD_STATE))), 'bad_state')


class Page(unittest.TestCase):
    def test_the_add_any_item_control_exists(self):
        self.assertIn('Add any item', APP)
        self.assertIn('data-oe-anyitem', APP)
        self.assertIn('data-oe-addinfo', APP)                    # the live 3D preview box
        self.assertIn('Type or paste an item code (8 hex)', APP)

    def test_the_preview_reuses_the_catalogue_model_or_a_placeholder(self):
        self.assertIn('oeAnyModel', APP)                         # manifest has a 3D model for this character
        self.assertIn('oeAnyPreview', APP)
        self.assertIn('w3ePic(who, id', APP)                     # the picker's own thumbnail (reused, no parallel stack)
        self.assertIn("'Previewed on the model.'", APP)
        self.assertIn("'No 3D model'", APP)

    def test_apply_is_wired_through_the_existing_allowUnwritten_path(self):
        self.assertIn('data-act="oe-add-hash"', APP)
        self.assertIn('async function oeAddHash', APP)
        # Add goes through oeAddHash, which stages the piece with the editor's own oeSet (the allowUnwritten slot target)
        self.assertIn("await oeAddHash(s, who, sel, v)", APP)
        self.assertIn('oeSet(s.file, who, slot, {...t, kits:', APP)


if __name__ == '__main__':
    unittest.main()
