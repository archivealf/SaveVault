"""Applying a look over a save the game has already DRAWN a look on (1.63.1, lookredraw-163; GitHub #427/#442/#488,
dari.anis and "a lot of us": the Vicki look "still shows no tattoos / her own skin / own black hair" when applied over
an already-edited save).

The cause is the render cache's FIRST zone (entries 0..CACHE_A-1). Save Garage writes only the second zone
(CACHE_A.. ) and the overflow past entry 22; it never touches the first zone, because those are the game's own
resolved render entries (the NPC-swap render limit). A clean game-written OWN save carries no look entries in the first
zone, so a fresh-download apply works in one pass and the game, on load, resolves the look and (on its re-save) moves
the look's shape and hair-colour entries into the first zone. A save the game has drawn a look on therefore already
carries that look's shape/hair-colour entries in the first zone; applying a DIFFERENT look rewrites the second zone and
the overflow but leaves those first-zone entries in place, so the game keeps drawing the previous look's body shape and
hair colour and the new look does not fully take.

This pins:
  * over a save Save Garage edited but the game has NOT yet drawn, a reapply writes exactly what a fresh apply writes
    (no stale entries of Save Garage's own making; cache_for drops every look entry and rebuilds) - the invariant any
    fix MUST keep;
  * over a GAME-DRAWN look save, the previous look's first-zone entries survive a cross-look apply, and the result
    differs from a fresh-download apply - the known limit. If a future change clears or rebuilds the first zone this
    test MUST be revisited and the render re-confirmed on a PS5 before shipping.

On game-written saves when they are on this machine (read only); skips otherwise."""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import featurelib as fl

DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
OWN = [DEV / n for n in ('SARC0000', 'SARC0001', 'SARC0005', 'SARC0009')]   # clean game-written own saves
RESOLVED_VICKI = [DEV / n for n in ('SARC0007', 'Vicky full body')]          # game-drawn Vicki saves


def go(b, who, pid, parts=('face', 'hair', 'body')):
    return L.apply(b, {'experimental': True, who: {'preset': pid, 'parts': list(parts)}})


def looks(b):
    return fl.Save(b).text(L.LOOKS)


def zone1_looks(b, who='lucia'):
    """The render-cache first-zone (entries 0..CACHE_A-1) ids that are look entries (ALL_CACHE)."""
    st = L.worn_state(looks(b), who)
    ids = [L._kitid(e) for e in st['cache'][1]]
    return [k for k in ids[:L.CACHE_A] if k in L.ALL_CACHE]


def own_saves():
    return [p for p in OWN if os.path.exists(p) and L.read(p.read_bytes())['characters']['lucia'].get('now') == 'own']


@unittest.skipUnless(any(os.path.exists(p) for p in OWN), 'game-written saves not on this machine')
class ReapplyOverEdited(unittest.TestCase):
    def test_reapply_over_sg_edited_equals_fresh(self):
        """Over a save Save Garage edited (not yet drawn in-game), applying another look writes byte-for-byte what a
        fresh apply writes: no stale render-cache entries of the previous look survive."""
        for p in own_saves():
            b = p.read_bytes()
            fresh, _ = go(b, 'lucia', 'vicki')
            edited, _ = go(b, 'lucia', 'mandy')
            relook, _ = go(edited, 'lucia', 'vicki')
            self.assertEqual(looks(relook), looks(fresh), (p.name, 'reapply over SG-edited != fresh'))

    def test_reapply_same_look_is_noop(self):
        """Applying the same look again changes nothing."""
        for p in own_saves():
            fresh, _ = go(p.read_bytes(), 'lucia', 'vicki')
            again, log = go(fresh, 'lucia', 'vicki')
            self.assertEqual(again, fresh, p.name)
            self.assertEqual(log, [], p.name)


@unittest.skipUnless(any(os.path.exists(p) for p in RESOLVED_VICKI), 'game-drawn Vicki save not on this machine')
class GameDrawnFirstZone(unittest.TestCase):
    def _resolved(self):
        return next(p for p in RESOLVED_VICKI if os.path.exists(p))

    def test_game_drawn_save_has_look_entries_in_first_zone(self):
        b = self._resolved().read_bytes()
        self.assertEqual(L.read(b)['characters']['lucia'].get('now'), 'vicki')
        self.assertTrue(zone1_looks(b), 'expected Vicki look entries in the first cache zone')

    def test_applying_other_look_leaves_stale_first_zone(self):
        b = self._resolved().read_bytes()
        before = zone1_looks(b)
        mv, _ = go(b, 'lucia', 'mandy')
        after = zone1_looks(mv)
        self.assertEqual(before, after, 'Save Garage must not touch the first zone')
        self.assertTrue(after)
        worn_now = {k for k, _ in (L.worn_state(looks(mv), 'lucia')['kits'][1] or [])}
        self.assertTrue(set(after) - worn_now, 'stale first-zone entries are the previous look, not the new one')

    @unittest.skipUnless(any(os.path.exists(p) for p in OWN), 'clean own save not on this machine')
    def test_result_differs_from_fresh_apply(self):
        own = own_saves()
        if not own:
            self.skipTest('no clean own save')
        mv, _ = go(self._resolved().read_bytes(), 'lucia', 'mandy')
        fresh, _ = go(own[0].read_bytes(), 'lucia', 'mandy')
        self.assertEqual(zone1_looks(fresh), [], 'a fresh apply carries no look entries in the first zone')
        self.assertNotEqual(zone1_looks(mv), zone1_looks(fresh))


if __name__ == '__main__':
    unittest.main()
