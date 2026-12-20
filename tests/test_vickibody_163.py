"""The Vicki look writes Vicki's own body (1.63.1, vickibody; Discord thread 1581871338828603516, dari.anis and "a lot
of us", GitHub #400/#424). dari reported the Vicki look still loads with the wrong body shape (the previous, fuller
body) and a stray arm mark. The confirmed full-body Vicki save (saves/SARC0007, and the identical "Vicky full body")
holds three body kits in Lucia's base look record that charlooksworn lacks, because the game's data gives them no role,
no drawable and no render-cache entry, so tools/gen_charlooksworn.py cannot tag them: Vicki's own body shape control
4f23a9d1 (the body apply was stripping it, so the game kept drawing the previous shape) and her two further shape
controls dd500b66 and 1da907af. charlooks.LOOK_BODY_EXTRA adds them to the Vicki body group over the generated file.

This pins:
  * a fresh Vicki apply writes the body shape control 4f23a9d1 and the two body kits dd500b66, 1da907af;
  * the Vicki look's own body/skin kit set (its defined kits, less the player's own kits and the outfit's clothes,
    which carry the player's own and differ by base save) equals the one the confirmed save SARC0007 holds, over
    several clean own saves.

EXPERIMENTAL: this changes save bytes and is not console A/B confirmed yet (LOOK_NOTES[('lucia','vicki')] says so). On
the game-written saves when they are on this machine (read only); skips otherwise, like tests/test_lookredraw_163.py."""
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksdata as C
import charlooksworn as CW
import featurelib as fl
import player as P

DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
SARC0007 = DEV / 'SARC0007'                                  # the confirmed full-body Vicki save (lucia now == 'vicki')
OWN = [DEV / n for n in ('SARC0000', 'SARC0001', 'SARC0005', 'SARC0009')]   # clean game-written own saves
OWNL = C.OWN['lucia']
APPAREL = '{"$key":"0x2d497cdb","$0x063fa3f2":{"$data":"0x3aa5d196"}}'   # a render-cache entry's kit class tag: a garment
# body/skin kit roles the Vicki look defines (shape, skin, decals, the drawn head/hair pieces); clothing is excluded
RELEVANT = frozenset({'shape', 'build', 'hands', 'feet', 'complexion', 'skinset', 'bodydecal', 'decal', 'tattoo',
                      'head', 'eyes', 'lashes', 'hair', 'haircolour', 'overlay'})


def go(b, parts=('face', 'hair', 'body')):
    return L.apply(b, {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': list(parts)}})


def _role(k):
    return OWNL.get(k) or L.ROLES.get(k)


def rec_union(b, who='lucia'):
    """Every kit id in the base look records of `who` (records that hold a head)."""
    t = fl.Save(b).text(L.LOOKS)
    u = set()
    for _s, _sp, kl in L.records(t, who):
        if kl:
            u |= {k for k, _ in kl}
    return u


def garments(b, who='lucia'):
    """The kit ids a save's render cache marks as a garment (APPAREL): the clothes the look wears."""
    t = fl.Save(b).text(P.LOOKS)
    s, _ = fl.walk(t, fl.CODE, fl.key(P.LOOKS), P.K_OUTFITS)
    ent = None
    for a, _ in fl.elements(t, s):
        m = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
        if t[slice(*m['$key'])] == b'"0x%08x"' % P.OUTFIT_KEY[who]:
            ent = m
    out = set()
    for x, y in fl.elements(t, ent['$0xcabbe057'][0]):
        e = bytes(t[x:y]).decode()
        if APPAREL in e:
            out.add(json.loads(e)[P.K_KIT]['$data'][2:])
    return out


def vicki_own(kits, cloth):
    """The Vicki look's own body/skin kits in a kit set: a kit of a RELEVANT role or in the look's defined kits, less
    the player's own kits (kept, and different in every player's save) and the outfit's clothes (carried from the
    player's own on a body apply)."""
    defn = {k for g in ('face', 'hair', 'body') for k, _ in CW.LOOKS['vicki'][g]} | set(L.LOOK_BODY_EXTRA[('lucia', 'vicki')])
    return {k for k in kits if (_role(k) in RELEVANT or k in defn) and k not in OWNL and k not in cloth}


@unittest.skipUnless(SARC0007.exists(), 'confirmed full-body Vicki save not on this machine')
class VickiBody(unittest.TestCase):
    def _own_saves(self):
        return [p for p in OWN if p.exists() and L.read(p.read_bytes())['characters']['lucia'].get('now') == 'own']

    def test_sarc0007_is_vicki(self):
        self.assertEqual(L.read(SARC0007.read_bytes())['characters']['lucia'].get('now'), 'vicki')

    def test_body_kits_written(self):
        """A fresh Vicki apply writes the body shape control and the two further body kits the confirmed save holds."""
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            u = rec_union(fresh)
            for k in ('4f23a9d1', 'dd500b66', '1da907af'):
                self.assertIn(k, u, (p.name, k))

    def test_body_skin_kitset_matches_sarc0007(self):
        """The Vicki look's own body/skin kit set equals the confirmed save's, over every clean own save."""
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        b7 = SARC0007.read_bytes()
        cloth = garments(b7) | {k for k, _ in CW.LOOKS['vicki'].get('outfit', [])} | {'cb5ba5db', '4c8626cc'}
        want = vicki_own(rec_union(b7), cloth)
        self.assertIn('4f23a9d1', want)
        for p in own:
            fresh, _ = go(p.read_bytes())
            got = vicki_own(rec_union(fresh), cloth)
            self.assertEqual(got, want, (p.name, 'Vicki body/skin kit set != SARC0007'))

    def test_reapply_same_look_is_noop(self):
        """Adding the body kits must not break the reapply invariant: a second apply changes nothing (no duplicates)."""
        for p in self._own_saves():
            fresh, _ = go(p.read_bytes())
            again, log = go(fresh)
            self.assertEqual(again, fresh, p.name)
            self.assertEqual(log, [], p.name)


if __name__ == '__main__':
    unittest.main()
