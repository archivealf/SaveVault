"""1.63.0 (hairrecolour-162): the "purple hair" reports (Discord sirtribby_13 thread 1581855738656071822, dari.anis:
"it won't let me pick any colors... says npc hair can't be colored, but yours is colored").

Finding, from the save data and the working PS5/Xbox saves (barber.py HAIR FROM A CHARACTER LOOK, charlooks.py VICKI'S
HAIR COLOUR): recolouring NPC-swapped hair IS possible, and already works, WHEN the look carries a Barber hair colour
kit (Light Blonde 18661102, which Character looks writes for the confirmed Vicki/Mandy/Sexyy Red/Valentina looks since
1.61.0, with the render-cache tint fixed in 1.62.0). The Barber colour picker swaps that kit in place and keeps the NPC
hairstyle. The picker is disabled only for a look whose hair has NO Barber-sellable colour kit; inserting a Barber
colour beside the character's own (non-Barber) colour kit is a save shape no game-written save confirms, so it stays
refused (barber_look_hair). This test pins that behaviour and the corrected, now-accurate message."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import featurelib as fl
import test_charlooks_157 as TC

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
BUN, LIGHT_BLONDE = '49ac91c5', '18661102'
COLOUR = 'afa8b4c2'                                       # Lucia's barber 'Intense Dark Brown'
LOOK = '%08x' % TC.LOOK


def lucia(b):
    return B.read(b)['characters'][0]


def kits(b, slot):
    return [k for k, _ in TC.kits(b, 'lucia', int(slot, 16))]


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


class Recolour(unittest.TestCase):
    def test_recolour_keeps_npc_hairstyle_and_round_trips(self):
        """A look that carries a Barber hair colour: the picker is on, the chosen colour swaps the look's colour kit in
        place, the NPC hairstyle kit stays, and the same edit again changes nothing."""
        b, _ = TC.go(TC.save(), preset='vicki')
        c = lucia(b)
        self.assertIsNone(c['problem'])
        self.assertEqual(c['lookHair'], {'recolour': True})             # picker enabled: recolour supported
        self.assertEqual(c['current']['style']['id'], BUN)             # NPC hairstyle
        self.assertTrue(c['current']['style'].get('look'))
        out, log = B.apply(b, {'lucia': {'colour': COLOUR}})
        new = kits(out, LOOK)
        self.assertIn(BUN, new)                                        # the NPC hairstyle is kept
        self.assertIn(COLOUR, new)                                     # the chosen colour is written
        self.assertNotIn(LIGHT_BLONDE, new)                            # in place of the look's own Barber colour
        self.assertEqual(lucia(out)['current']['colour']['id'], COLOUR)
        self.assertEqual(B.apply(out, {'lucia': {'colour': COLOUR}}), (out, []))   # round-trips: no change again

    def test_no_barber_colour_still_refused(self):
        """A look whose hair has no Barber colour kit cannot be recoloured safely: picker off, colour refused, and the
        NPC hairstyle still goes on with a Barber hairstyle picked alongside (nothing regressed)."""
        b, _ = TC.go(TC.save(), preset='andrea')
        c = lucia(b)
        self.assertIsNone(c['problem'])
        self.assertEqual(c['lookHair'], {'recolour': False})            # picker disabled
        self.assertEqual(code(lambda: B.apply(b, {'lucia': {'colour': COLOUR}})), 'barber_look_hair')
        out, _ = B.apply(b, {'lucia': {'style': 'e5b081a3', 'colour': COLOUR}})    # a Barber style + colour: goes on
        self.assertEqual(lucia(out)['current']['colour']['id'], COLOUR)

    def test_message_is_accurate(self):
        """The corrected message no longer claims NPC hair can never be recoloured, and points to the working path."""
        msg = ("This hair comes with another character’s look from NPC swap, and this look has no hair colour the "
               "Barber can change. An NPC swap look that comes with its own hair colour can be recoloured here after "
               "you write it. To recolour this hair, put the character’s own look back in NPC swap, or pick a Barber "
               "hairstyle first.")
        self.assertIn("save_barber_look_hair: '%s'" % msg, APP)
        self.assertNotIn(chr(0x2014), msg)                             # no em dash
        self.assertNotIn('so the Barber can’t recolour it', APP)       # the old blanket claim is gone


if __name__ == '__main__':
    unittest.main()
