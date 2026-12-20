"""Vicki NPC-swap after a fresh PS5 download + apply (1.64.0, vickifix; Discord thread 1581871338828603516, dari.anis).
dari did a fresh download + apply and still saw three things: (1) a stray Mandy tattoo, (2) black hair, (3) Vicki's own
tattoos (the designs she posted) not coming through. She confirmed "mesh is apart of the file".

This pins what Save Garage's Vicki look writes against the confirmed, genuinely game-drawn Vicki save (saves/SARC0007,
lucia now == 'vicki') and nails each of the three to its real cause, so none is mistaken for a dropped/leaked kit:

  (1) STRAY MANDY TAT - the make-up decals bdee046e / a28df068 are NOT a leak: the confirmed game-drawn Vicki save
      SARC0007 carries them too, so they are genuinely part of how Vicki looks and the look must keep writing them.
      They are already in LOOK_TATTOOS (surfaced in the Tattoos list, removable), which this pins. NOT dropped.

  (2) VICKI'S OWN TATTOOS - the look's decal/tattoo kit set is byte-identical to SARC0007's (her tattoo kit 4ddc4266,
      the make-up decals, the face decals), and it writes her own upper-body skin 0e906361 (which carries her baked-in
      body tattoos) exactly as SARC0007 holds it. Nothing of Vicki's own tattoo/skin kits is being dropped, so there is
      nothing to add: the look already carries everything the confirmed save does.

  (3) HAIR - 1.64.0 (vickihair-164): dari's PS5 breakthrough showed the 1.62.0 Light Blonde direction was wrong. Vicki's
      real hair is her bun 49ac91c5's own MAGENTA/BLACK two-tone. The bun is now written at its confirmed-save tint 0
      (byte-identical to SARC0007), so its two-tone palette draws and her tattoos show; forcing 255 (the reverted-away
      1.62.0 write) made the game override it with the external Light Blonde 18661102, giving sunburnt + blonde + no tats.
      18661102 stays in the look records exactly as SARC0007 holds it, but it has no render-cache entry, so it is never
      the drawn colour. Getting the full two-tone to DRAW on a fresh (not game-drawn) save also wants the hair-colour
      entry 103632d5 in the first render-cache zone (entries 0..11, where the game reads it), which only the
      off-by-default first-zone redraw does (vickiredraw2); the tint-0 bun restores her tattoos regardless. This test
      pins the tint-0 write and documents the first-zone boundary rather than crossing it.

EXPERIMENTAL / read-only on the game-written saves when they are on this machine; skips otherwise, like
tests/test_vickibody_163.py and tests/test_lookredraw_163.py. No engine change is warranted (nothing is dropped or
leaked offline); this is a guard so a future edit cannot silently drop one of Vicki's own kits or start leaking a
Mandy-only one."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksdata as C
import featurelib as fl
import player as P

DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
SARC0007 = DEV / 'SARC0007'                                   # confirmed, genuinely game-drawn Vicki (now == 'vicki')
OWN = [DEV / n for n in ('SARC0000', 'SARC0001', 'SARC0005', 'SARC0009')]   # clean game-written own saves
OWNL = C.OWN['lucia']
TAT_ROLES = frozenset({'decal', 'tattoo', 'bodydecal'})


def go(b, parts=('face', 'hair', 'body')):
    return L.apply(b, {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': list(parts)}})


def role(k):
    return OWNL.get(k) or L.ROLES.get(k)


def rec_kits(b, who='lucia'):
    """Every kit id held in the base look records (records that hold a head) of `who`."""
    t = fl.Save(b).text(L.LOOKS)
    u = set()
    for _s, _sp, kl in L.records(t, who):
        if kl:
            u |= {k for k, _ in kl}
    return u


def tat_kits(b):
    """The decal/tattoo kits of a look: kits whose role is decal/tattoo, plus the known make-up and body decals the
    look is built on (MAKEUP_DECALS / BODY_DECALS carry no role in the game's data)."""
    u = rec_kits(b)
    s = {k for k in u if role(k) in TAT_ROLES}
    s |= (set(L.MAKEUP_DECALS) | set(L.BODY_DECALS)) & u
    return s


def cache_ids(b, who='lucia'):
    """Ordered kit ids of `who`'s render-cache entries (index 0.. in the game's layout)."""
    t = fl.Save(b).text(P.LOOKS)
    st = L.worn_state(t, who)
    span, entries = st['cache']
    return [L._kitid(e) for e in entries]


def bun_tints(b, who='lucia'):
    """The three tints of the bun 49ac91c5's render-cache entry, or None if it has no entry."""
    import json
    t = fl.Save(b).text(P.LOOKS)
    st = L.worn_state(t, who)
    span, entries = st['cache']
    for e in entries:
        if L._kitid(e) == '49ac91c5':
            d = json.loads(bytes(e).decode())
            return (d.get('$0xc4d75d79'), d.get('$0xf4fb3dec'), d.get('$0xab5d2a85'))
    return None


@unittest.skipUnless(SARC0007.exists(), 'confirmed game-drawn Vicki save not on this machine')
class VickiFix(unittest.TestCase):
    def _own_saves(self):
        return [p for p in OWN if p.exists()
                and L.read(p.read_bytes())['characters']['lucia'].get('now') == 'own']

    def test_sarc0007_is_vicki(self):
        self.assertEqual(L.read(SARC0007.read_bytes())['characters']['lucia'].get('now'), 'vicki')

    # (1) STRAY MANDY TAT: the make-up decals are in the confirmed save too, so they are genuine, not a leak; and they
    # are surfaced in the Tattoos list (removable). The look keeps writing them.
    def test_makeup_decals_are_genuine_and_removable(self):
        s7 = rec_kits(SARC0007.read_bytes())
        for k in ('bdee046e', 'a28df068'):
            self.assertIn(k, s7, (k, 'confirmed Vicki save carries this make-up decal - it is genuine, not a leak'))
            self.assertIn(k, L.LOOK_TATTOOS, (k, 'must be in the Tattoos list so the player can remove it'))
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            u = rec_kits(fresh)
            for k in ('bdee046e', 'a28df068'):
                self.assertIn(k, u, (p.name, k, 'look must still write the genuine make-up decal'))

    # (2) VICKI'S OWN TATTOOS: the decal/tattoo kit set equals the confirmed save's (nothing dropped, nothing leaked),
    # and the look writes her own upper-body skin 0e906361 which carries her baked-in body tattoos.
    def test_tattoo_kitset_matches_confirmed_and_skin_written(self):
        want = tat_kits(SARC0007.read_bytes())
        self.assertIn('4ddc4266', want)                              # Vicki's own tattoo kit
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            got = tat_kits(fresh)
            self.assertEqual(got, want, (p.name, 'Vicki decal/tattoo kit set != confirmed SARC0007'))
            u = rec_kits(fresh)
            self.assertIn('0e906361', u, (p.name, 'must write Vicki own upper-body skin (carries her body tattoos)'))

    # (3) HAIR: 1.64.0 - the bun is written at its confirmed-save tint 0 (its own magenta/black two-tone), byte-matching
    # SARC0007, NOT forced to 255 (which made the game override it with the external Light Blonde). 18661102 stays in the
    # records as SARC0007 holds it but has no render entry (never the drawn colour); c4a50ff5 is dropped.
    def test_hair_write_matches_confirmed_tint0(self):
        self.assertEqual(bun_tints(SARC0007.read_bytes()), (0, 0, 0),
                         'the confirmed save holds the bun at tint 0 (its own two-tone)')
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            u = rec_kits(fresh)
            self.assertIn('18661102', u, (p.name, 'Light Blonde kit stays in the records, as SARC0007 holds it'))
            self.assertIn('49ac91c5', u, (p.name, 'bun must be written'))
            self.assertNotIn('c4a50ff5', u, (p.name, "Lucia's own upper-body skin must be dropped for Vicki"))
            self.assertEqual(bun_tints(fresh), (0, 0, 0), (p.name, 'bun must be written at its confirmed tint 0'))

    def test_no_conflicting_black_hair_colour_entry(self):
        """No render-cache hair-colour entry forces black: the hair-colour entry that draws the colour (103632d5) is
        written at full tint, as in the confirmed save."""
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        import json
        for p in own:
            fresh, _ = go(p.read_bytes())
            t = fl.Save(fresh).text(P.LOOKS)
            st = L.worn_state(t, 'lucia')
            _, entries = st['cache']
            for e in entries:
                if L._kitid(e) == '103632d5':
                    d = json.loads(bytes(e).decode())
                    self.assertEqual((d['$0xc4d75d79'], d['$0xf4fb3dec'], d['$0xab5d2a85']), (255, 255, 255),
                                     (p.name, 'hair-colour entry must not be a black (0) tint'))

    def test_hair_colour_entry_needs_first_zone_ps5(self):
        """Documents the NEEDS-PS5-A/B boundary: in the confirmed save the hair-colour cache entry 103632d5 is in the
        first zone (entries 0..11); a fresh Save Garage apply cannot place it there (the first zone is never rewritten
        blind), so it lands past the first zone. This is why the colour can still draw black on a fresh apply."""
        ids7 = cache_ids(SARC0007.read_bytes())
        self.assertIn('103632d5', ids7)
        self.assertLess(ids7.index('103632d5'), 12, 'confirmed save keeps the hair-colour entry in the first zone')
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            ids = cache_ids(fresh)
            if '103632d5' in ids:
                self.assertGreaterEqual(ids.index('103632d5'), 12,
                                        (p.name, 'offline apply cannot put the hair-colour entry in the first zone'))

    def test_roundtrip_and_reapply_noop(self):
        """Apply over a clean own save reads as Vicki; a second apply is a byte-exact no-op (nothing else changed)."""
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            self.assertEqual(L.read(fresh)['characters']['lucia'].get('now'), 'vicki', p.name)
            again, log = go(fresh)
            self.assertEqual(again, fresh, p.name)
            self.assertEqual(log, [], p.name)


if __name__ == '__main__':
    unittest.main()
