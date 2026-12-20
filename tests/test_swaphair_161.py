# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""NPC swap, Hair only, ONE HAIRSTYLE IN THE OUTFIT SHE WEARS (1.61.0, swaphair; GitHub #427, TBradshaww, Xbox): when
the outfit Lucia wears (charlooks.WORN 9d26590d) already held a hairstyle that isn't a look's own (Story hairstyles'
NPC style 1e21faa6 "like Vicki's", a Character glitches hairstyle, a community save's), a look with hair of its own
written with only Hair ticked left that hairstyle there beside the new one, and its render-cache entry in the cache.
The look records got the new style alone, so in the game the colour changed and the style didn't. Checked here:

- a generated look (Debora, Cecilia Richardson) leaves exactly one hairstyle in the worn record, its own, and the
  old one's cache entry comes out (on a first write over a cache that holds no look's entry it stays, so that putting
  the own look back still gives the file back byte for byte);
- a confirmed look (Mandy, Valentina, Vicki) already took the old hairstyle out of the worn record; its entry now
  comes out too; their writes on the synthetic save are byte for byte as before (test_jasonlook_159.CONFIRMED);
- 'own' (Put Lucia's own look back) left the worn record as before (1.62.0, ownhair: it takes the style out too);
- Jason: the same for a look with hair, and a look's barber beard worn as his brows (860f28c2) keeps its kit and, for
  Character glitches, its cache entry (review161b);
- on the game-written Hulk & Vicki Xbox save and on SARC0009 after a Character glitches hairstyle, where they are on
  this machine."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import hashlib
import os
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import featurelib as fl
import mmchar as M
import player as P
import test_jasonlook_159 as J
import test_mandysave_157 as MS
import test_mmchar_157 as MM

NPC = '1e21faa6'                     # Story hairstyles' NPC style "like Vicki's" (no entry of ours; the game writes one)
DREADS = '4582082d'                  # Character glitches' search hair of GitHub #408 (no entry)
DEBORA, CECILIA = '9b192bf8', '64478c1f'    # the generated looks' hairstyles, each with an entry
BEARD_BROWS = '860f28c2'             # Andres De Leon's brows: a barber beard kit, which grooming() calls his own
LATE = MM.SAVES + 'SARC0009'


def ws(b, who='lucia'):
    return L.worn_state(fl.Save(b).text(P.LOOKS), who)


def worn_kits(b, who='lucia'):
    return [k for k, _ in ws(b, who)['kits'][1]]


def cache_ids(b, who='lucia'):
    return [L._kitid(e) for e in ws(b, who)['cache'][1]]


def styles(kits, who='lucia'):
    return [k for k in kits if L.is_style_kit(who, k)]


def record_styles(b, who='lucia'):
    """{slot: [hairstyles]} of every look record (saved outfits left out)."""
    return {s: styles([k for k, _ in kits], who) for s, _, kits in L.records(fl.Save(b).text(P.LOOKS), who)}


def one_style(b, style, who='lucia'):
    """Every look record holds this hairstyle alone (or none: the synthetic save's second record has no hair)."""
    got = record_styles(b, who)
    return any(v == [style] for v in got.values()) and all(v in ([], [style]) for v in got.values())


def look(b, who, pid, parts=None):
    return L.apply(b, {'experimental': True, who: {'preset': pid, **({'parts': parts} if parts else {})}})


def glitch(b, who, kit):
    return M.apply(b, {'experimental': True, who: {'add': [kit], 'drop': []}})[0]


def npc_save(entry=True):
    """The synthetic save with the NPC style in the outfit she wears and, with entry, the game's entry for it."""
    worn = ((MS.OWNGARMENT, MS.BASE), (0x49b92d9f, MS.BASE), (int(NPC, 16), MS.BASE))
    return MS.save(worn=worn, cache_entries=MS.cache((MS.HAT, int(NPC, 16)) if entry else (MS.HAT,)))


class Kinds(unittest.TestCase):
    def test_what_counts_as_a_hairstyle(self):
        for k in (NPC, DREADS, DEBORA, CECILIA, 'c3705dc9', '49ac91c5'):
            self.assertTrue(L.is_style_kit('lucia', k), k)
        self.assertNotIn(NPC, L.ALL_CACHE)
        self.assertFalse(L.is_style_kit('lucia', 'b9691420'))                 # her story hair colour
        self.assertFalse(L.is_style_kit('jason', BEARD_BROWS))                # a beard worn as brows: grooming
        self.assertFalse(L.is_style_kit('jason', '1f9f4954'))                 # his own stubble
        self.assertFalse(L.is_style_kit('lucia', ''))


class Synthetic(unittest.TestCase):
    def test_debora_hair_only_leaves_one_hairstyle(self):
        b = npc_save()
        for pid, style in (('debora', DEBORA), ('cecilia_richardson', CECILIA)):
            out, log = look(b, 'lucia', pid, ['hair'])
            self.assertEqual(styles(worn_kits(out)), [style], pid)
            self.assertTrue(one_style(out, style), pid)
            self.assertIn(style, cache_ids(out))
            # a first write over a cache with no look's entry: the game's entry for the NPC style stays, so that the
            # own look's kept copy still gives the file back byte for byte
            self.assertIn(NPC, cache_ids(out))
            self.assertEqual(look(out, 'lucia', pid, ['hair']), (out, []))         # again: nothing to do
            back, _ = MS.go(out, restore=L.read(b)['characters']['lucia']['own'])
            self.assertEqual(back, b, pid)

    def test_its_entry_comes_out_once_the_cache_holds_a_looks(self):
        f, _ = look(npc_save(), 'lucia', 'debora', ['face'])
        self.assertEqual(styles(worn_kits(f)), [NPC])                         # Face only: the hair stays
        self.assertIn(NPC, cache_ids(f))
        out, log = look(f, 'lucia', 'debora', ['hair'])
        self.assertEqual(styles(worn_kits(out)), [DEBORA])
        self.assertNotIn(NPC, cache_ids(out))
        self.assertIn(DEBORA, cache_ids(out))
        self.assertEqual(len(cache_ids(out)), len(cache_ids(f)))
        self.assertEqual([k for k in worn_kits(out) if k != DEBORA], [k for k in worn_kits(f) if k != NPC])
        self.assertEqual(look(out, 'lucia', 'debora', ['hair']), (out, []))

    def test_after_a_character_glitches_hairstyle(self):
        g = glitch(MS.save(), 'lucia', NPC)
        self.assertEqual(styles(worn_kits(g)), [NPC])
        out, _ = look(g, 'lucia', 'debora', ['hair'])
        self.assertEqual(styles(worn_kits(out)), [DEBORA])
        self.assertTrue(one_style(out, DEBORA))
        self.assertNotIn(NPC, cache_ids(out))

    def test_own_is_as_before(self):
        b = npc_save()
        out, _ = look(b, 'lucia', 'own')
        # 1.62.0 (ownhair, test_ownhair_162): 'own' with Hair takes the NPC style out of the worn record too; on this
        # first write its entry stays, so the kept copy still gives the file back byte for byte
        self.assertEqual(worn_kits(out), [k for k in worn_kits(b) if k != NPC])
        self.assertEqual(cache_ids(out), cache_ids(b))
        d, _ = look(b, 'lucia', 'debora', ['hair'])
        back, _ = look(d, 'lucia', 'own')
        self.assertEqual(styles(worn_kits(back)), [])                         # Debora's hair out, as before

    def test_confirmed_looks_byte_for_byte(self):
        b = MS.save()
        for pid in ('mandy', 'valentina'):
            for part in (None, 'hair'):
                out, _ = look(b, 'lucia', pid, [part] if part else None)
                self.assertEqual(hashlib.sha256(out).hexdigest()[:16], J.CONFIRMED[(pid, part)], (pid, part))

    def test_confirmed_looks_take_the_old_entry_out(self):
        f, _ = look(npc_save(), 'lucia', 'debora', ['face'])
        for pid in ('mandy', 'valentina', 'vicki'):
            out, _ = look(f, 'lucia', pid, ['hair'])
            self.assertEqual(len(styles(worn_kits(out))), 1, pid)
            self.assertNotIn(NPC, worn_kits(out), pid)
            self.assertNotIn(NPC, cache_ids(out), pid)

    def test_jason(self):
        b = MS.save()
        g = glitch(b, 'jason', DREADS)
        self.assertEqual(styles(worn_kits(g, 'jason'), 'jason'), [DREADS])
        p = L.PRESETS[('jason', 'abe_gonzales')]
        own = L.look_styles('jason', p)
        out, _ = look(g, 'jason', 'abe_gonzales', ['hair'])
        self.assertEqual(set(styles(worn_kits(out, 'jason'), 'jason')), own)
        self.assertNotIn(DREADS, worn_kits(out, 'jason'))
        self.assertEqual(worn_kits(out), worn_kits(g))                        # Lucia's untouched

    def test_jason_a_looks_beard_as_brows_stays(self):
        a, _ = look(MS.save(), 'jason', 'andres_deleon')
        self.assertIn(BEARD_BROWS, worn_kits(a, 'jason'))
        self.assertIn(BEARD_BROWS, cache_ids(a, 'jason'))
        out, _ = look(a, 'jason', 'abe_gonzales', ['hair'])                   # another look's Hair: a kit, not a style
        self.assertIn(BEARD_BROWS, worn_kits(out, 'jason'))
        self.assertEqual(set(styles(worn_kits(out, 'jason'), 'jason')),
                         L.look_styles('jason', L.PRESETS[('jason', 'abe_gonzales')]))
        g = glitch(a, 'jason', DREADS)                                        # review161b: worn_hair keeps its entry
        self.assertIn(BEARD_BROWS, worn_kits(g, 'jason'))
        self.assertIn(BEARD_BROWS, cache_ids(g, 'jason'))


@unittest.skipUnless(J.HULK.exists() and J.KEYS.exists(), 'the Hulk & Vicki save or the Xbox keys are not on this machine')
class Hulk(unittest.TestCase):
    """The game-written Hulk & Vicki Xbox save: Lucia wears the NPC style 1e21faa6 with the game's entry for it."""
    @classmethod
    def setUpClass(cls):
        cls.b = J._hulk()

    def test_preconditions(self):
        self.assertEqual(styles(worn_kits(self.b)), [NPC])
        self.assertIn(NPC, cache_ids(self.b))

    def test_generated_looks_hair_only(self):
        for pid, style in (('debora', DEBORA), ('cecilia_richardson', CECILIA)):
            out, _ = look(self.b, 'lucia', pid, ['hair'])
            self.assertEqual(styles(worn_kits(out)), [style], pid)
            self.assertNotIn(NPC, cache_ids(out), pid)
            self.assertIn(style, cache_ids(out), pid)
            self.assertEqual(len(cache_ids(out)), len(cache_ids(self.b)), pid)
            self.assertTrue(one_style(out, style), pid)
            self.assertEqual(look(out, 'lucia', pid, ['hair']), (out, []), pid)

    def test_confirmed_looks(self):
        for pid in ('mandy', 'valentina'):
            for parts in (None, ['hair']):
                out, _ = look(self.b, 'lucia', pid, parts)
                self.assertEqual(len(styles(worn_kits(out))), 1, (pid, parts))
                self.assertNotIn(NPC, cache_ids(out), (pid, parts))

    def test_jason_untouched_by_her_hair(self):
        out, _ = look(self.b, 'lucia', 'debora', ['hair'])
        self.assertEqual(worn_kits(out, 'jason'), worn_kits(self.b, 'jason'))
        self.assertEqual(cache_ids(out, 'jason'), cache_ids(self.b, 'jason'))


@unittest.skipUnless(os.path.exists(LATE), "the players' saves aren't on this machine")
class GameSave(unittest.TestCase):
    """SARC0009 after a Character glitches hairstyle (the search's dreadlocks, no entry)."""
    @classmethod
    def setUpClass(cls):
        with open(LATE, 'rb') as f:
            cls.b = glitch(f.read(), 'lucia', DREADS)

    def test_debora_hair_only(self):
        self.assertEqual(styles(worn_kits(self.b)), [DREADS])
        for pid, style in (('debora', DEBORA), ('cecilia_richardson', CECILIA)):
            out, _ = look(self.b, 'lucia', pid, ['hair'])
            self.assertEqual(styles(worn_kits(out)), [style], pid)
            self.assertNotIn(DREADS, cache_ids(out), pid)
            self.assertTrue(one_style(out, style), pid)

    def test_full_confirmed_looks(self):
        for pid in ('mandy', 'valentina'):
            out, _ = look(self.b, 'lucia', pid)
            self.assertEqual(len(styles(worn_kits(out))), 1, pid)
            self.assertNotIn(DREADS, worn_kits(out), pid)


if __name__ == '__main__':
    unittest.main()
