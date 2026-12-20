"""Shipped-anyway raw-worn experimental NPC looks (1.65.0, forcelooks-165): the owner's explicit decision to SHIP the
Alien and Mangrove NPC looks even though they are not perfect, WITH a prominent in-app warning. Both come from community
NPC-cache dumps (engine/forcelooksdata.py) shaped like a working save's look (face/hair/body/worn/outfit and the
render-cache entries), but they carry NO head kit and NO model, so the generated-look apply path cannot write them (it
reskins the head record and the read-back then finds no head: FeatureError('no_look')). They are carried as EXPERIMENTAL
'rawworn' looks: apply() writes the dump's worn record, render cache and outfit pointers directly, reusing the confirmed
community-save apply path (worn_for/cache_for), and leaves the look (head) records as they are (plan() returns []).

This test pins: both looks load and are offered; alien's shop-item hair kit 83675bce is dropped; all three experimental
looks (including redneck17b) carry the honest warning the UI shows, with no em or en dash; apply does NOT raise no_look;
mangrove writes its 11 worn pieces and round-trips byte for byte; and the write does NOT change any existing look. In
particular mangrove's brows kit cae6f4d1 is in the FACE group of 8 Jason looks and already in ALL_CACHE with different
bytes: the raw-worn cache is scoped to the look's own application and never re-registered globally, so those 8 looks
round-trip byte for byte and their worn_of() is unchanged. On test_charlooks_157's small synthetic save (nothing here is
a real save)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import test_charlooks_157 as TC

WHO = 'lucia'
ALIEN, MANG = 'alien_npc15', 'mangrove_npc15'
RAW = (ALIEN, MANG)
EXP_IDS = (ALIEN, MANG, 'redneck17b')          # the three looks the owner is shipping with a warning
SHARED_BROWS = 'cae6f4d1'                       # mangrove's brows kit, also in 8 Jason looks' FACE group (ALL_CACHE)
# the 8 existing Jason looks whose FACE group holds cae6f4d1: they must keep rendering and round-trip byte for byte
JASON_SHARERS = ['amb_race_organizer', 'dodo_steve', 'dumpster', 'hank', 'jimmy_speargunguy', 'terro',
                 'cuban_shopkeeper', 'joey']


def go(b, who=WHO, **c):
    return L.apply(b, {'experimental': True, who: c})


class Present(unittest.TestCase):
    def test_both_load_as_rawworn_lucia_looks(self):
        for pid in RAW:
            p = L.PRESETS[(WHO, pid)]
            self.assertEqual(p['who'], WHO)
            self.assertTrue(p.get('gen'))                      # served in the NPC list, marked never console-tested
            self.assertTrue(p.get('rawworn'))
            self.assertTrue(p.get('cw') and p.get('community'))
            self.assertIsNone(p['model'])                      # no model: the raw-worn path needs none
            self.assertFalse(L.proven(p))
            self.assertIn((WHO, pid), L.EXPERIMENTAL_IDS)
            self.assertIn((WHO, pid), L.RAWWORN_IDS)
            self.assertNotIn((('jason', pid)), L.PRESETS)       # Lucia only

    def test_alien_shop_hair_dropped(self):
        """Alien's hair kit 83675bce is a shop item (items.ITEMS); dropping it is legitimate. The rest is kept."""
        p = L.PRESETS[(WHO, ALIEN)]
        self.assertNotIn('83675bce', [k for k, _ in p['hair']])
        self.assertIn('cce8414e', [k for k, _ in p['hair']])   # its real hairstyle kit stays
        self.assertNotIn('83675bce', [k for g in ('face', 'hair', 'body', 'outfit') for k, _ in p[g]])

    def test_warning_reaches_the_catalogue_for_all_three(self):
        """The warning is engine LOOK_NOTES data (like redneck17b's), served to the UI as each look's 'lookNote'. All
        three shipped-anyway looks carry it, and it is honest and free of em and en dashes."""
        payload = {e['id']: e for e in L.read(TC.save())['presets'][WHO]}
        for pid in EXP_IDS:
            e = payload[pid]
            self.assertTrue(e.get('gen'))
            self.assertFalse(e.get('tested'))
            note = e.get('lookNote')
            self.assertTrue(note, pid)
            self.assertIn('experimental', note, pid)
            self.assertNotIn('—', note, pid)                   # no em dash
            self.assertNotIn('–', note, pid)                   # no en dash
        # the raw-worn looks' own note spells out the honest best-effort caveat the owner asked for
        for pid in RAW:
            note = payload[pid]['lookNote']
            self.assertIn('best effort', note)
            self.assertIn('not been tested on a console', note)
            self.assertIn('fall back to a default', note)
            self.assertIn('keep a backup', note.lower())
            self.assertIn('changes the save bytes', note)


class Apply(unittest.TestCase):
    """The raw-worn apply path on the synthetic save."""

    def test_apply_does_not_raise_no_look(self):
        b = TC.save()
        for pid in RAW:
            out, log = go(b, preset=pid)                       # must not raise FeatureError('no_look')
            self.assertEqual(L.read(out)['characters'][WHO].get('problem'), None, pid)

    def test_plan_leaves_the_look_records_alone(self):
        """A raw-worn look has no head of its own, so it never reskins a look (head) record: plan() returns nothing to
        change there, which is why the read-back does not raise no_look."""
        t = fl.Save(TC.save()).text(L.LOOKS)
        for pid in RAW:
            ch = L._choice(WHO, {'preset': pid})
            self.assertEqual(L.plan(t, WHO, ch), [], pid)

    def test_mangrove_writes_its_worn_pieces_and_round_trips(self):
        b = TC.save()
        own = L.read(b)['characters'][WHO]['own']
        out, log = go(b, preset=MANG)
        self.assertNotEqual(out, b)                            # it changes the save bytes, as the warning says
        self.assertEqual(log[0]['look'], MANG)
        self.assertTrue(log[0]['experimental'])
        self.assertFalse(log[0]['tested'] or log[0]['confirmed'])
        self.assertTrue(log[0]['worn'])
        # the dump's 11 worn pieces are the tail of the worn record, in order
        want = [k for k, _ in L.PRESETS[(WHO, MANG)]['worn']]
        st = L.worn_state(fl.Save(out).text(L.LOOKS), WHO)
        worn = [k for k, _ in (st['kits'][1] or [])]
        self.assertEqual(worn[-len(want):], want)
        # the kept copy puts the save back byte for byte, and a reapply is a no-op
        back, blog = go(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(go(out, preset=MANG), (out, []))

    def test_alien_applies_and_round_trips(self):
        """Alien's dump carries no worn pieces and no kit with a built render-cache entry, so on a clean save its
        best-effort write adds little, but it applies with no no_look and the kept copy still gives the save back."""
        b = TC.save()
        own = L.read(b)['characters'][WHO]['own']
        out, _ = go(b, preset=ALIEN)
        back, _ = go(out, restore=own)
        self.assertEqual(back, b)


class Safety(unittest.TestCase):
    """The raw-worn looks never alter an existing look."""

    def test_shared_brows_cache_is_scoped_not_global(self):
        """cae6f4d1 is already in ALL_CACHE (the 8 Jason looks use it). The dump's entry for it has different bytes; it
        is stored only on mangrove's own preset (used for mangrove's write alone), never re-registered globally."""
        self.assertIn(SHARED_BROWS, L.ALL_CACHE)
        scoped = L.FLD.LOOKS[MANG]['cache'][SHARED_BROWS].encode()
        self.assertNotEqual(scoped, L.ALL_CACHE[SHARED_BROWS])        # the global bytes are untouched
        self.assertEqual(L.PRESETS[(WHO, MANG)]['cache'][SHARED_BROWS], scoped)   # mangrove carries its own, scoped

    def test_eight_jason_looks_still_round_trip_byte_exact(self):
        b = TC.save()
        r = L.read(b)
        for pid in JASON_SHARERS:
            who = 'jason'
            self.assertIn('cae6f4d1', [k for k, _ in L.PRESETS[(who, pid)]['face']], pid)
            own = r['characters'][who]['own']
            out, _ = go(b, who, preset=pid)
            self.assertNotEqual(out, b, pid)
            back, _ = go(out, who, restore=own)
            self.assertEqual(back, b, pid)

    def test_worn_of_of_the_sharers_is_unchanged(self):
        """worn_of() reads ALL_CACHE; the raw-worn looks never add to it, so no existing look's worn_of() can change.
        None of the sharers' worn_of() holds a kit that only the raw-worn looks' scoped cache carries."""
        scoped_only = {k for pid in RAW for k in L.PRESETS[(WHO, pid)].get('cache', {}) if k not in
                       {c for p in L.PRESETS.values() if not p.get('rawworn') for c in
                        (p.get('cache') or {})} and k != SHARED_BROWS}
        self.assertTrue(scoped_only)                                  # there are such kits (the body/outfit entries)
        for pid in JASON_SHARERS:
            worn = {k for k, _ in L.worn_of(L.PRESETS[('jason', pid)])}
            self.assertFalse(worn & scoped_only, pid)
            # cae6f4d1 is a worn drawable for these looks; it stays in worn_of with the unchanged ALL_CACHE bytes
            self.assertIn(SHARED_BROWS, worn, pid)


if __name__ == '__main__':
    unittest.main()
