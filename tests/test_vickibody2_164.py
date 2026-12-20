"""The Vicki look writes Vicki's OWN body shape, not Mandy's (1.64.0, vickibody2; Discord thread 1581871338828603516,
dari.anis and others, GitHub #400/#424).

New tester diagnosis: the Vicki NPC-swap look seemed to load a Mandy-like FULL body (fuller thighs/rear) instead of
Vicki's slim shape, and her body tattoos "cut off at the body", suggesting the look-builder confused Mandy and Vicki.
Driven offline against the confirmed, genuinely game-drawn full-body Vicki save (saves/SARC0007), a fresh Save Garage
Vicki apply over a clean own save was proved to write Vicki's own body shape, byte-identical in resolution to SARC0007
and DISJOINT from Mandy's distinctive shape kits. So Save Garage is NOT writing Mandy's body; the base-record body-shape
write is correct. The wrong body / tattoo cut-off a tester can see in game is the render-cache FIRST-ZONE draw limit
(todo_164/vickifix.md, vicki-dari.md), addressed experimentally by the off-by-default first-zone redraw
(todo_164/vickiredraw2.md, charlooks.REDRAW_ZONE1), which needs a PS5 A/B - not a change to a correct write.

This pins (guards a future edit from making the Vicki look write Mandy's body or drop one of Vicki's shape kits):
  * the shape/build kit SET a fresh Vicki apply writes equals SARC0007's, over every clean own save;
  * the body-shape LAYER->kit resolution map equals SARC0007's (the game resolves body shape by control layer, one
    kit per layer, so the drawn shape is identical even though LOOK_BODY_EXTRA appends 4f23a9d1/dd500b66/1da907af at
    the end rather than SARC0007's mid-record position);
  * the Vicki shape set carries NONE of Mandy's distinctive shape kits, and differs from what the Mandy look writes;
  * Vicki's three own body-shape controls (4f23a9d1, dd500b66, 1da907af) are present;
  * a reapply is a no-op and the save still reads as Vicki.

On the game-written save when it is on this machine (read only); skips otherwise, like tests/test_vickibody_163.py."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksdata as C
import featurelib as fl

DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
SARC0007 = DEV / 'SARC0007'                                  # the confirmed full-body Vicki save (lucia now == 'vicki')
OWN = [DEV / n for n in ('SARC0000', 'SARC0001', 'SARC0005', 'SARC0009')]   # clean game-written own saves
OWNL = C.OWN['lucia']
SHAPE = frozenset({'shape', 'build'})                        # the body-shape/build roles that make the body shape


def _role(k):
    return OWNL.get(k) or L.ROLES.get(k)


def go(b, preset='vicki', parts=('face', 'hair', 'body')):
    return L.apply(b, {'experimental': True, 'lucia': {'preset': preset, 'parts': list(parts)}})


def rec_union(b, who='lucia'):
    """Every kit id in the base look records of `who` (records that hold a head), first-seen order."""
    t = fl.Save(b).text(L.LOOKS)
    u = []
    for _s, _sp, kl in L.records(t, who):
        if kl:
            for k, _ in kl:
                if k not in u:
                    u.append(k)
    return u


def shape_set(b, who='lucia'):
    return {k for k in rec_union(b, who) if _role(k) in SHAPE}


def layer_map(b, who='lucia'):
    """How the game resolves body shape: {control layer: the one kit on it}. Kits with no slider layer (Vicki's own
    whole-body controls) are keyed by their own id, since they are not layer-resolved but must still match."""
    m = {}
    for k in rec_union(b, who):
        if _role(k) in SHAPE:
            m[L.SHAPE_LAYER.get(k, 'own:' + k)] = k
    return m


@unittest.skipUnless(SARC0007.exists(), 'confirmed full-body Vicki save not on this machine')
class VickiBodyNotMandy(unittest.TestCase):
    def _own_saves(self):
        return [p for p in OWN if p.exists()
                and L.read(p.read_bytes())['characters']['lucia'].get('now') == 'own']

    def test_sarc0007_is_vicki(self):
        self.assertEqual(L.read(SARC0007.read_bytes())['characters']['lucia'].get('now'), 'vicki')

    def test_shape_set_matches_sarc0007(self):
        """A fresh Vicki apply writes exactly SARC0007's shape/build kit set (not Mandy's, not a fuller shape)."""
        want = shape_set(SARC0007.read_bytes())
        self.assertIn('4f23a9d1', want)
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            self.assertEqual(shape_set(fresh), want, (p.name, 'Vicki shape set != SARC0007'))

    def test_layer_resolution_matches_sarc0007(self):
        """The body-shape layer->kit resolution map equals SARC0007's: every control layer resolves to the same kit,
        so the drawn body shape is identical even though the extra kits are appended in a different record position."""
        want = layer_map(SARC0007.read_bytes())
        # no layer carries two kits (order could only matter on a collision; there is none)
        self.assertEqual(len(want), len(shape_set(SARC0007.read_bytes())))
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            self.assertEqual(layer_map(fresh), want, (p.name, 'layer->kit map != SARC0007'))

    def test_extra_controls_present(self):
        """Vicki's own three body-shape controls are written."""
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            s = shape_set(fresh)
            for k in ('4f23a9d1', 'dd500b66', '1da907af'):
                self.assertIn(k, s, (p.name, k))

    def test_not_mandys_body(self):
        """The Vicki shape set carries none of Mandy's distinctive shape kits and differs from the Mandy look's."""
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        b0 = own[0].read_bytes()
        vicki, _ = go(b0, 'vicki')
        mandy, _ = go(b0, 'mandy')
        sv, sm = shape_set(vicki), shape_set(mandy)
        self.assertNotEqual(sv, sm, 'Vicki shape set must not equal Mandy shape set')
        mandy_only = sm - shape_set(SARC0007.read_bytes())    # Mandy's distinctive shape kits (not in confirmed Vicki)
        self.assertTrue(mandy_only, 'sanity: Mandy has distinctive shape kits')
        self.assertFalse(mandy_only & sv, ('Vicki must carry no Mandy-only shape kit', sorted(mandy_only & sv)))

    def test_reapply_is_noop_and_reads_vicki(self):
        """A second apply changes nothing and the save still reads as Vicki (round-trip)."""
        for p in self._own_saves():
            fresh, _ = go(p.read_bytes())
            self.assertEqual(L.read(fresh)['characters']['lucia'].get('now'), 'vicki', p.name)
            again, log = go(fresh)
            self.assertEqual(again, fresh, p.name)
            self.assertEqual(log, [], p.name)


if __name__ == '__main__':
    unittest.main()
