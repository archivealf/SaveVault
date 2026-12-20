"""EXPERIMENTAL first-zone render-cache redraw (1.64.0, vickiredraw2-164; Discord thread 1581871338828603516, dari.anis
and "a lot of us", GitHub #400/#424). The game reads a look's hair colour and body shape from the FIRST render-cache
zone (entries 0..11), which Save Garage's normal write never touches, so a fresh Vicki apply leaves the hair-colour
entry 103632d5 past the first zone and the game can draw black hair (todo_164/vickifix.md, vicki-dari.md). The owner
approved a SAFE, holes-only experiment, OFF by default: for a confirmed look (Vicki) the engine may copy the look's own
hair-colour and body/shape cache entries - the exact bytes the confirmed game-drawn save SARC0007 holds and Save Garage
already produces - into the EMPTY (hole) slots of the FIRST zone ONLY.

This pins every HARD INVARIANT the owner required:
  1. HOLES ONLY: it never overwrites a non-empty first-zone slot; only EMPTY_ENTRY holes are written; not enough holes
     => it writes nothing more (a crafted save with no first-zone holes is a safe no-op).
  2. FLAG OFF == a normal apply, byte for byte (the first zone is never touched).
  3. REVERSIBLE: Put own look back (and 'own', and another look) removes exactly the entries it placed.
  4. The read-back verify passes; the redrawn save reads as the look and round-trips (a second apply is a no-op), and
     every first-zone slot non-zero before the redraw is byte-identical after.
  5. A genuinely game-drawn first zone (SARC0007, which orders the entries differently) is NEVER touched by the reverse.

Guarded / read-only on the game-written saves when they are on this machine; skips otherwise, like
tests/test_vickifix_164.py and tests/test_lookredraw_163.py. EXPERIMENTAL and not console A/B confirmed: the write goes
into spare render-cache slots the game may or may not read, so it may change nothing in game (the look's row says so)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import featurelib as fl
import player as P

DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
SARC0007 = DEV / 'SARC0007'                                   # confirmed, genuinely game-drawn Vicki (now == 'vicki')
OWN = [DEV / n for n in ('SARC0000', 'SARC0001', 'SARC0005', 'SARC0009')]   # clean game-written own saves
PARTS = ['face', 'hair', 'body']
HAIRCOLOUR = '103632d5'


def apply_look(b, redraw=False):
    c = {'preset': 'vicki', 'parts': list(PARTS)}
    if redraw:
        c['redraw'] = True
    return L.apply(b, {'experimental': True, 'lucia': c})


def first_zone(b, who='lucia'):
    """(ids, entry bytes) of the first render-cache zone (entries 0..11)."""
    t = fl.Save(b).text(P.LOOKS)
    _, entries = L.worn_state(t, who)['cache']
    return [L._kitid(e) for e in entries[:L.CACHE_A]], list(entries[:L.CACHE_A])


class RedrawData(unittest.TestCase):
    """No save needed: the redraw set is grounded in the confirmed save and every entry has its game bytes."""

    def test_vicki_is_the_only_eligible_look(self):
        self.assertIn(('lucia', 'vicki'), L.REDRAW_ZONE1)
        self.assertEqual([k for k in L.REDRAW_ZONE1 if k[0] == 'lucia'], [('lucia', 'vicki')])

    def test_hair_colour_is_placed_first(self):
        # hair colour first, so it lands whenever any hole is free, and so the reverse recognises only our own layout
        self.assertEqual(L.REDRAW_ZONE1[('lucia', 'vicki')][0], HAIRCOLOUR)

    def test_every_redraw_entry_has_its_game_cache_bytes(self):
        for k in L.REDRAW_ZONE1[('lucia', 'vicki')]:
            self.assertIn(k, L.ALL_CACHE, (k, 'redraw entry must have its render-cache bytes'))


@unittest.skipUnless(SARC0007.exists(), 'confirmed game-drawn Vicki save not on this machine')
class RedrawConfirmedBytes(unittest.TestCase):
    """The redraw entries are the confirmed game-drawn save's own first-zone entries, byte for byte."""

    def test_redraw_entries_match_sarc0007_first_zone(self):
        ids7, ent7 = first_zone(SARC0007.read_bytes())
        by_kit = dict(zip(ids7, ent7))
        for k in L.REDRAW_ZONE1[('lucia', 'vicki')]:
            self.assertIn(k, by_kit, (k, 'redraw entry must be in SARC0007 first zone'))
            self.assertEqual(L.ALL_CACHE[k], by_kit[k], (k, 'redraw bytes must equal SARC0007 first-zone bytes'))

    def test_game_drawn_first_zone_is_never_reversed(self):
        # SARC0007 holds the hair-colour entry LAST; re-placing over a cleared zone (hair FIRST) cannot reproduce it,
        # so the reverse refuses to touch a genuinely game-drawn zone.
        _, ent7 = first_zone(SARC0007.read_bytes())
        R = L.REDRAW_ZONE1[('lucia', 'vicki')]
        self.assertNotEqual(L._fz_place(L._fz_clear(ent7, R), R), ent7)
        # taking the look off SARC0007 leaves its first zone byte-identical (reverse is a no-op there)
        off, _ = L.apply(SARC0007.read_bytes(), {'experimental': True, 'lucia': {'preset': 'own', 'parts': PARTS}})
        self.assertEqual(first_zone(off)[1], first_zone(SARC0007.read_bytes())[1])


@unittest.skipUnless(SARC0007.exists(), 'reference saves not on this machine')
class Redraw(unittest.TestCase):
    def _own_saves(self):
        return [p for p in OWN if p.exists()
                and L.read(p.read_bytes())['characters']['lucia'].get('now') == 'own']

    def test_presets_mark_vicki_redraw_eligible(self):
        for p in self._own_saves() or [OWN[0]]:
            if not p.exists():
                continue
            pres = L.read(p.read_bytes())['presets']['lucia']
            vicki = next(x for x in pres if x['id'] == 'vicki')
            self.assertTrue(vicki.get('redraw'), 'Vicki must be offered the redraw toggle')
            # an untested generated look is not eligible
            self.assertFalse(any(x.get('redraw') for x in pres if x['id'] != 'vicki'),
                             'only confirmed REDRAW_ZONE1 looks are eligible')
            break

    def test_flag_off_is_byte_identical_to_normal_apply(self):
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            b = p.read_bytes()
            a, _ = apply_look(b, redraw=False)
            a2, _ = apply_look(b, redraw=False)
            self.assertEqual(a, a2, (p.name, 'a normal apply is deterministic'))
            # with the flag off the first zone is exactly the base save's (never touched)
            self.assertEqual(first_zone(a)[1], first_zone(b)[1], (p.name, 'flag off must not touch the first zone'))

    def test_flag_on_places_entries_in_holes_only(self):
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            b = p.read_bytes()
            base_ids, base_ent = first_zone(b)
            on, _ = apply_look(b, redraw=True)
            on_ids, on_ent = first_zone(on)
            # every slot non-zero before is byte-identical after (holes only)
            for i in range(L.CACHE_A):
                if base_ids[i] != '00000000':
                    self.assertEqual(on_ent[i], base_ent[i], (p.name, i, 'a non-empty slot must not change'))
            # every changed slot was a hole, and now holds a redraw entry
            R = set(L.REDRAW_ZONE1[('lucia', 'vicki')])
            for i in range(L.CACHE_A):
                if on_ent[i] != base_ent[i]:
                    self.assertEqual(base_ent[i], L.EMPTY_ENTRY, (p.name, i, 'only holes may be written'))
                    self.assertIn(on_ids[i], R, (p.name, i, 'a written slot holds a redraw entry'))
            # the hair-colour entry reached the first zone (the whole point)
            self.assertIn(HAIRCOLOUR, on_ids, (p.name, 'the hair-colour entry must reach the first zone'))

    def test_redraw_reads_as_vicki_and_reapply_is_noop(self):
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            on, _ = apply_look(p.read_bytes(), redraw=True)
            self.assertEqual(L.read(on)['characters']['lucia'].get('now'), 'vicki', p.name)
            again, log = apply_look(on, redraw=True)
            self.assertEqual(again, on, (p.name, 'a second redraw apply is a byte-exact no-op'))
            self.assertEqual(log, [], p.name)

    def test_put_own_look_back_restores_byte_identical(self):
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            b = p.read_bytes()
            copy = L.read(b)['characters']['lucia'].get('own')
            self.assertTrue(copy, (p.name, 'need the kept own copy'))
            on, _ = apply_look(b, redraw=True)
            self.assertNotEqual(first_zone(on)[1], first_zone(b)[1], (p.name, 'redraw changed the first zone'))
            back, _ = L.apply(on, {'experimental': True, 'lucia': {'restore': copy}})
            self.assertEqual(L.read(back)['characters']['lucia'].get('now'), 'own', p.name)
            self.assertEqual(first_zone(back)[1], first_zone(b)[1], (p.name, 'the first zone must be restored'))
            self.assertEqual(back, b, (p.name, 'Put own look back must restore the whole save byte for byte'))

    def test_own_preset_also_reverses_the_first_zone(self):
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            b = p.read_bytes()
            on, _ = apply_look(b, redraw=True)
            off, _ = L.apply(on, {'experimental': True, 'lucia': {'preset': 'own', 'parts': PARTS}})
            self.assertEqual(first_zone(off)[1], first_zone(b)[1], (p.name, "'own' must take the redraw entries out"))

    def test_no_first_zone_holes_writes_nothing(self):
        """A save with no first-zone holes: the redraw writes nothing to the first zone (no overwrite) and no error."""
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            b = p.read_bytes()
            # craft a first zone with no EMPTY_ENTRY holes (fill them with a nonzero game-owned entry)
            t = fl.Save(b).text(P.LOOKS)
            span, entries = L.worn_state(t, 'lucia')['cache']
            filler = entries[0]
            self.assertNotEqual(L._kitid(filler), '00000000', 'need a nonzero filler')
            new = [(filler if i < L.CACHE_A and e == L.EMPTY_ENTRY else e) for i, e in enumerate(entries)]
            t2 = t[:span[0]] + b'[' + b','.join(new) + b']' + t[span[1]:]
            s = fl.Save(b)
            s.set_text(P.LOOKS, t2)
            crafted = s.build()
            self.assertEqual(first_zone(crafted)[0].count('00000000'), 0, 'crafted save has no first-zone holes')
            on, _ = apply_look(crafted, redraw=True)
            off, _ = apply_look(crafted, redraw=False)
            self.assertEqual(first_zone(on)[1], first_zone(off)[1], (p.name, 'no holes => first zone must be untouched'))
            self.assertNotIn(HAIRCOLOUR, first_zone(on)[0], (p.name, 'nothing is forced into a full first zone'))
            self.assertEqual(L.read(on)['characters']['lucia'].get('now'), 'vicki', (p.name, 'still applies the look'))
            break

    def test_redraw_refused_for_an_ineligible_look(self):
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        b = own[0].read_bytes()
        pres = L.read(b)['presets']['lucia']
        other = next((x['id'] for x in pres if x['id'] != 'vicki' and not x.get('redraw')), None)
        if other is None:
            self.skipTest('no ineligible look to test')
        with self.assertRaises(fl.FeatureError) as cm:
            L.apply(b, {'experimental': True, 'lucia': {'preset': other, 'parts': PARTS, 'redraw': True}})
        self.assertEqual(str(cm.exception), 'bad_request')


if __name__ == '__main__':
    unittest.main()
