# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Regression guard for the neck body sliders against the 1.63.1 Vicki body change (vickibody; Discord thread
1581871338828603516, dari.anis, GitHub #400/#424). That change gave two of Vicki's own body kits (dd500b66, 1da907af)
the body role 'shape' (VICKI_BODY_ROLES) and folded three (4f23a9d1, dd500b66, 1da907af) into the Vicki look's body
group (LOOK_BODY_EXTRA). A Discord report (guineakrautsob0882) worried the neck body slider stopped working with the
new Vicki write path.

The neck controls live on their own slider layers (Muscle: neck 0d1e1e17, Weight: neck 455c2057). None of the three
Vicki body kits sits on a slider layer at all (4f23a9d1 is on the game's build layer 1e047664, which is not a slider;
dd500b66 and 1da907af are on no layer in bodysliders.json), so charlooks.body_shape never removes, reorders or
reports them when a slider is picked. This pins that a neck slider edit writes its kit and round-trips byte for byte
both with a Vicki-style body in the record and without one, so a future Vicki or ROLES change cannot silently break
the neck sliders. Pure and offline: synthetic kit lists through charlooks.body_shape, no save, console or network."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
import charlooks as L          # noqa: E402
import charlooksdata as C      # noqa: E402

BY = {s['name']: s for s in L.SLIDERS}
# the three body kits 1.63.1 folded into the Vicki look's body; the game gives them no slider layer
VICKI_BODY = ('4f23a9d1', 'dd500b66', '1da907af')


def kit(name, amount):
    return next(k for a, k in BY[name]['opts'] if abs(a - amount) < 1e-6)


class NeckSlider(unittest.TestCase):
    def setUp(self):
        self.muscle = BY['Muscle: neck']['id']
        self.weight = BY['Weight: neck']['id']
        own = C.OWN['lucia']
        self.body = [(k, L.BASE) for k, r in own.items() if L.GROUP.get(r) == 'body']
        # no own body kit is a slider amount, so a neck pick only ever adds the neck kits (as test_bodysliders_158 assumes)
        self.assertFalse([k for k, _ in self.body if k in L.SLIDER_KITS])

    def test_neck_layers_distinct_from_vicki_kits(self):
        """The two neck controls are their own layers, and the three Vicki body kits are on none of them."""
        self.assertNotEqual(self.muscle, self.weight)
        for k in VICKI_BODY:
            self.assertNotIn(k, L.SLIDER_KITS)                           # never offered as any slider amount
            self.assertNotIn(L.SHAPE_LAYER.get(k), {self.muscle, self.weight})
        self.assertNotIn('1e047664', L.SLIDER_LAYERS)                    # 4f23a9d1's build layer is not a slider
        # the three carry the body role 'shape' (VICKI_BODY_ROLES / the SHAPE_LAYER default) yet are never read back
        # as slider amounts, so the UI's neck value does not change because a Vicki body is present
        recs = [(0x3db5f65a, (0, 0), [(k, L.BASE) for k in VICKI_BODY])]
        self.assertEqual(L.shape_now('lucia', recs), {})

    def _pick(self):
        return {self.muscle: kit('Muscle: neck', 0.6), self.weight: kit('Weight: neck', 0.8)}

    def test_neck_edit_without_vicki(self):
        kits = self.body + [('12345678', L.BASE)]                        # a plain own body, plus a kit no group holds
        pick = self._pick()
        a = L.body_shape('lucia', kits, pick)
        self.assertEqual({x[0] for x in a} - {x[0] for x in kits}, set(pick.values()))   # only the neck kits are new
        self.assertEqual([x for x in a if x[0] not in L.SLIDER_KITS], kits)              # nothing else moves or goes
        self.assertEqual(L.body_shape('lucia', a, pick), a)                              # same pick again: no change
        self.assertEqual(L.body_shape('lucia', a, {self.muscle: '', self.weight: ''}), kits)   # taken out: as it was

    def test_neck_edit_with_vicki_body(self):
        """A body like the Vicki look's (the three kits the generator cannot tag) takes a neck edit the same way."""
        kits = self.body + [(k, L.BASE) for k in VICKI_BODY] + [('12345678', L.BASE)]
        pick = self._pick()
        a = L.body_shape('lucia', kits, pick)
        for k in VICKI_BODY:                                             # the Vicki body kits are untouched
            self.assertIn((k, L.BASE), a)
        self.assertEqual({x[0] for x in a} - {x[0] for x in kits}, set(pick.values()))   # only the neck kits are new
        self.assertEqual([x for x in a if x[0] not in L.SLIDER_KITS], kits)              # order of all else is kept
        self.assertEqual(L.body_shape('lucia', a, pick), a)                              # reapply: no change
        self.assertEqual(L.body_shape('lucia', a, {self.muscle: '', self.weight: ''}), kits)   # round-trips byte for byte


if __name__ == '__main__':
    unittest.main()
