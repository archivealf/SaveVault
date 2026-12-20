# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Force unlock (forceunlock-165): forcing a piece the game has not given the character (an NPC garment or an
arbitrary item code) no longer needs the Outfit editor's Experimental "allow pieces the game hasn't given" switch
turned on first. Both force surfaces now pass allowUnwritten by default: the Outfit editor's "Add any item" apply
(ui/app.js oeAddHash) and the new Wardrobe's "NPC clothes" try-on / add-any-item flow (ui/wardrobe
browse-other.js -> builder.js). A big red warning carries the risk in both places.

CRUCIAL: this only removes the UX gate, not the engine's real validity gates. The engine (engine/outfiteditor.py
garment()) still refuses an impossible or corrupt write, with the slot's allowUnwritten on or not: bad_state,
not_compatible (#312), not_shown on Xbox (#297), hides_outfit, garment_dropped. This pins that the default-on force
path writes an arbitrary valid-state garment as 'unwritten_garment' AND that every safety gate still fires. Synthetic
saves only (nothing from a real save)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import items
import savedit
import tryonpieces as TP
import outfiteditor as X
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
OTHER = (ROOT / 'ui' / 'wardrobe' / 'browse-other.js').read_text('utf-8')
BUILDER = (ROOT / 'ui' / 'wardrobe' / 'builder.js').read_text('utf-8')
OTHER_CSS = (ROOT / 'ui' / 'wardrobe' / 'browse-other.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

EMPTY = '563e915a'                                                # an outfit slot, empty in the fixture (both characters)
BASE = '44e21c90'                                                 # a worn state the game writes (equip.BASE)
BAD_STATE = '12345678'                                            # a value no record, bundled outfit or known word has
ANY = 'abcdef12'                                                  # an arbitrary code the catalogue does not hold
OTHER_BODY = '6fa0a94b'                                           # a catalogue garment of Jason's body (not_compatible on Lucia)
MASCOT = '408405aa'                                               # the orange Mascot suit (Jason), tryonpieces noshow='xbox'

WARN_HEAD = 'Warning: forcing a piece the game did not give you'
WARN_BODY = ('This can make the outfit not show in the game, load a default look or a wrong skin, not carry to a '
             'console, or in rare cases stop a save loading. It is best effort from community data, it changes the '
             'bytes in your save, and it is not tested on a console. Keep a backup first.')


def edit(allow, piece=ANY, state=BASE, who='jason', slot=EMPTY, xbox=None):
    target = {'kits': [[piece, state]], 'label': 'cbe62f7c'}      # cbe62f7c: the game's generic "Outfit" label
    if allow is not None:
        target['allowUnwritten'] = allow
    e = {who: {'slots': {slot: target}}}
    if xbox is not None:
        e['xbox'] = xbox
    return e


def code(fn):
    try:
        fn()
    except savedit.SaveError as e:                               # FeatureError is one
        return str(e)
    return None


class EngineDefaultOnForce(unittest.TestCase):
    """The default-on force path = a slot target that carries allowUnwritten, which both UI surfaces now set without
    the Experimental switch. The engine accepts an arbitrary valid-state garment as 'unwritten_garment' through it,
    and still refuses every impossible write."""

    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def test_the_hash_really_is_outside_the_catalogue(self):
        self.assertNotIn(int(ANY, 16), items.ITEMS)

    def test_arbitrary_valid_state_garment_is_accepted_as_unwritten_garment(self):
        # the whole point: with the force path's allowUnwritten, no bad_state, a code nothing holds is written
        self.assertEqual(X.check(self.b, edit(True))['jason'][EMPTY], ['unwritten_garment'])
        out, log = X.apply(self.b, edit(True))
        self.assertNotEqual(out, self.b)
        slot = next(s for s in {c['key']: c for c in X.read(out)['characters']}['jason']['slots'] if s['slot'] == EMPTY)
        self.assertEqual([(k['id'], k['state']) for k in slot['kits']], [(ANY, BASE)])

    # ---- the safety gates still fire, allowUnwritten on or not ----
    def test_bad_state_still_refuses(self):
        self.assertEqual(code(lambda: X.check(self.b, edit(True, state=BAD_STATE))), 'bad_state')
        self.assertEqual(code(lambda: X.apply(self.b, edit(True, state=BAD_STATE))), 'bad_state')

    def test_not_compatible_still_refuses(self):
        # Jason's body piece on Lucia: not_compatible (#312), with the force path's allowUnwritten on too
        self.assertEqual(code(lambda: X.check(self.b, edit(True, piece=OTHER_BODY, who='lucia'))), 'not_compatible')

    def test_not_shown_on_xbox_still_refuses(self):
        # #297: a piece a single Xbox player never showed stays refused on an Xbox save, force path or not
        self.assertIn(int(MASCOT, 16), TP.NO_SHOW_INT)
        self.assertEqual(code(lambda: X.check(self.b, edit(True, piece=MASCOT, xbox=True))), 'not_shown')

    def test_without_the_force_path_an_arbitrary_code_is_still_refused(self):
        # the gate only moves: with no allowUnwritten the engine refuses as before (the UI now sets it for force)
        self.assertEqual(code(lambda: X.check(self.b, edit(None))), 'unverified_garment')
        self.assertEqual(code(lambda: X.check(self.b, edit(False))), 'unverified_garment')


class OutfitEditorPage(unittest.TestCase):
    def test_force_apply_sets_allowUnwritten_by_default(self):
        self.assertIn('async function oeAddHash', APP)
        # force = an NPC / try-on / unknown code; the slot is written with allowUnwritten without the Experimental switch
        self.assertIn('const force = !!tr || !!np || (!known.name && !st)', APP)
        self.assertIn('oeSet(s.file, who, slot, {...t, kits:', APP)                 # the existing apply path, unchanged shape
        self.assertIn('...(force ? {allowUnwritten: true} : {})', APP)

    def test_big_red_warning_present_and_uses_the_danger_class(self):
        self.assertIn(WARN_HEAD, APP)
        self.assertIn(WARN_BODY, APP)
        self.assertIn('callout danger w3e-force-warn', APP)
        self.assertIn('role="alert"', APP)


class WardrobeOtherClothing(unittest.TestCase):
    def test_add_any_item_forces_by_default_through_the_builder(self):
        self.assertIn("emit('item:try'", OTHER)
        self.assertIn('force: true', OTHER)                                         # browse-other asks the builder to force
        self.assertIn('force: d?.force', BUILDER)                                   # the builder reads it off item:try
        # forcelocalscope-166: the builder no longer flips the whole outfit's switch on every forced tile. It turns on
        # allowUnwritten only when the forced piece actually needs it (an unverified / unowned / NPC piece), mirroring
        # ui/app.js oeAddHash; a plain catalogue piece reached through NPC clothes no longer flips the switch.
        self.assertIn('skin: d?.skin', BUILDER)                                     # the builder reads the skin/full flag too
        self.assertIn('const est = a.force ? estimate(a.id, w, o) : null', BUILDER)
        self.assertIn("['try_on', 'unverified_garment', 'unowned_garment', 'unwritten_garment'].includes(est.code)", BUILDER)
        self.assertIn('const force = needsAllow ? {allowUnwritten: true} : {}', BUILDER)

    def test_big_red_warning_present_and_uses_the_red_token(self):
        # the wardrobe contract forbids non-wdx- classes, so this surface uses a wdx- class styled with the project's
        # existing red token (--sg-sign-red), not a new colour, instead of the shared .callout.danger class
        self.assertIn(WARN_HEAD, OTHER)
        self.assertIn(WARN_BODY, OTHER)
        self.assertIn('wdx-oc-force-warn', OTHER)
        self.assertIn('role="alert"', OTHER)
        self.assertIn('.wdx-oc-force-warn', OTHER_CSS)
        self.assertIn('var(--sg-sign-red)', OTHER_CSS)


class SkinOrFullBehindExperimental(unittest.TestCase):
    """forcelocalscope-166: a body/skin, body-hair, legs-that-are-skin or "Full outfits" NPC piece is NOT forced by
    default like ordinary clothing (it carries its own body skin and resets the character's face and torso). It is
    soft-blocked until the outfit's Experimental "allow pieces the game hasn't given" switch is on. Both force surfaces
    gate it: the new Wardrobe (browse-other.js classifies and passes skin; builder.js refuses) and the classic Outfit
    editor (app.js oeAddHash re-classifies from the 3D manifest). Source-level pins; the engine is untouched."""

    def test_browse_other_classifies_body_and_full(self):
        self.assertIn('export function skinOrFull', OTHER)
        self.assertIn("slot === 'full'", OTHER)
        self.assertIn('item.body === true', OTHER)
        self.assertIn('/^body/i.test(slot)', OTHER)
        self.assertIn('skin: skinFull(id, w)', OTHER)                               # passed to the builder on item:try
        self.assertIn('body: g.body === true', OTHER)                              # catalogFrom carries the body/kind flag

    def test_builder_refuses_skin_or_full_without_the_switch(self):
        self.assertIn('needsAllow && a.skin && !o.allowUnwritten', BUILDER)

    def test_classic_editor_refuses_skin_or_full_without_the_switch(self):
        self.assertIn("m3slot === 'full' || /^body/i.test(m3slot)", APP)
        self.assertIn('!t.allowUnwritten', APP)

    def test_clothing_still_forces_by_default_both_surfaces(self):
        # ordinary clothing keeps the easy default: browse-other still emits force:true, and oeAddHash's force stays
        self.assertIn('force: true', OTHER)
        self.assertIn('const force = !!tr || !!np || (!known.name && !st)', APP)


class Words(unittest.TestCase):
    SKIN_WARN = ('A body, skin or full-outfit piece can reset the character’s face and body. Turn on '
                 '“Allow pieces the game hasn’t given” (Experimental) for this outfit first.')

    def test_warning_strings_in_every_language_no_dashes(self):
        for s in (WARN_HEAD, WARN_BODY, self.SKIN_WARN):
            for lang, d in LANGS.items():
                with self.subTest(lang=lang, s=s[:24]):
                    self.assertIn(s, d)
                    self.assertNotEqual(d[s], s, 'translated, not left in English')
                    for ch in ('—', '–'):
                        self.assertNotIn(ch, d[s])


if __name__ == '__main__':
    unittest.main()
