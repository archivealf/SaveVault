# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""NPC swap, PUT BACK THE OWN LOOK WITH HAIR, ONE HAIRSTYLE IN THE OUTFIT SHE WEARS (1.62.0, ownhair; the gap swaphair
left, GitHub #427): the preset 'own' (Put back the look the game gives Lucia) with Hair put her own hairstyle into the
look records but left a hairstyle another feature had put into the outfit she wears (charlooks.WORN 9d26590d: the
Barber's NPC style 1e21faa6 "like Vicki's", a Story hairstyle, a Character glitches hairstyle 4582082d, a community
save's) and its render-cache entry, so in the game she kept that style. Now 'own' with Hair takes it out like every
other look with hair (charlooks.swaps_style). Checked here:

- after a Story hairstyle, the NPC style or a Character glitches hairstyle, the worn record holds no hairstyle but her
  own (c3705dc9, where it was), the look records hold her own alone, and the same write again changes nothing;
- the foreign style's cache entry comes out once the cache holds a look's entry; on a first write over a cache that
  holds none it stays (the game's entry for an NPC style can't be rebuilt), so the own look's kept copy still gives the
  file back byte for byte; a look written after it keeps that guarantee too;
- grooming kits are never hairstyles: Jason's look beard worn as his brows (860f28c2) stays, and his own look with
  Hair over it writes exactly what it wrote before 1.62.0 (review161b's Character glitches cache rule unchanged);
- Jason's own look with Hair after a Character glitches hairstyle: his own hairstyle alone;
- on the game-written Hulk & Vicki Xbox save and on SARC0000 (4) (both wear 1e21faa6 with the game's entry), and on
  SARC0009 after a Character glitches hairstyle, where they are on this machine."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import os
import unittest
from unittest import mock

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import storyhair as SH
import test_jasonlook_159 as J
import test_mandysave_157 as MS
import test_mmchar_157 as MM
import test_swaphair_161 as S

NPC, DREADS, DEBORA, BEARD_BROWS = S.NPC, S.DREADS, S.DEBORA, S.BEARD_BROWS
OWN = {'lucia': 'c3705dc9', 'jason': 'cce8414e'}      # the own look's hairstyle (OWN_LOOK)
STORY = '9bd7726a'                                    # a Story hairstyle (no entry of ours)
LATE = MM.SAVES + 'SARC0009'
NPC_GAME = MM.SAVES + 'SARC0000 (4)'                  # game-written: Lucia wears 1e21faa6 with the game's entry
ws, worn_kits, cache_ids, styles, look, glitch = S.ws, S.worn_kits, S.cache_ids, S.styles, S.look, S.glitch


def old_swaps_style(who, p, groups):
    """swaps_style as 1.61.0 had it ('own' left the worn record as it was), to show what didn't change."""
    return 'hair' in groups and p.get('id') != 'own' and bool(L.look_styles(who, p))


def own_copy(b, who='lucia'):
    return L.read(b)['characters'][who]['own']


def restore(b, copy, who='lucia'):
    return L.apply(b, {'experimental': True, who: {'restore': copy}})[0]


def story_save():
    """The synthetic save with her own ponytail in the outfit she wears, after Story hairstyles put STORY on her."""
    b = MS.save(worn=((MS.OWNGARMENT, MS.BASE), (0x49b92d9f, MS.BASE), (int(OWN['lucia'], 16), MS.BASE)))
    return SH.apply(b, {'lucia': {'style': STORY, 'colour': 'keep'}})[0]


class Lucia(unittest.TestCase):
    def assertOwnHair(self, out, who='lucia'):
        self.assertTrue(set(styles(worn_kits(out, who), who)) <= {OWN[who]}, styles(worn_kits(out, who), who))
        self.assertTrue(S.one_style(out, OWN[who], who), S.record_styles(out, who))
        self.assertEqual(look(out, who, 'own'), (out, []))                     # again: nothing to do

    def test_after_a_story_hairstyle(self):
        b = story_save()
        self.assertEqual(styles(worn_kits(b)), [STORY])
        self.assertEqual(L.read(b)['characters']['lucia']['now'], 'own')
        out, _ = look(b, 'lucia', 'own')
        self.assertEqual(styles(worn_kits(out)), [])
        self.assertEqual([k for k in worn_kits(out)], [k for k in worn_kits(b) if k != STORY])
        self.assertOwnHair(out)
        self.assertEqual(restore(out, own_copy(b)), b)                         # the kept copy: byte for byte

    def test_her_own_hairstyle_in_the_worn_record_stays(self):
        worn = ((MS.OWNGARMENT, MS.BASE), (int(OWN['lucia'], 16), MS.BASE), (int(NPC, 16), MS.BASE))
        b = MS.save(worn=worn, cache_entries=MS.cache((MS.HAT, int(NPC, 16))))
        out, _ = look(b, 'lucia', 'own')
        self.assertEqual(styles(worn_kits(out)), [OWN['lucia']])
        self.assertOwnHair(out)

    def test_npc_style_first_write_keeps_the_way_back(self):
        """No look's entry in the cache: the worn record loses the NPC style, the game's entry for it stays, and the
        own look's kept copy gives the file back byte for byte (swaphair's first-write rule)."""
        b = S.npc_save()
        out, _ = look(b, 'lucia', 'own')
        self.assertNotIn(NPC, worn_kits(out))
        self.assertOwnHair(out)
        self.assertIn(NPC, cache_ids(out))
        self.assertEqual(cache_ids(out), cache_ids(b))
        self.assertEqual(restore(out, own_copy(b)), b)
        # a look written after it: its own kept copy still gives that file back
        d, _ = look(out, 'lucia', 'debora', ['hair'])
        self.assertEqual(restore(d, own_copy(out)), out)

    def test_npc_style_entry_comes_out_once_the_cache_holds_a_looks(self):
        f, _ = look(S.npc_save(), 'lucia', 'debora', ['face'])
        self.assertIn(NPC, worn_kits(f))
        self.assertIn(NPC, cache_ids(f))
        out, _ = look(f, 'lucia', 'own')
        self.assertNotIn(NPC, worn_kits(out))
        self.assertNotIn(NPC, cache_ids(out))
        self.assertFalse(any(k in L.ALL_CACHE for k in cache_ids(out)))       # Debora's entries out too, as before
        self.assertEqual(len(cache_ids(out)), len(cache_ids(f)))
        self.assertOwnHair(out)
        # the own look the page keeps before the next look gives this file back
        d, _ = look(out, 'lucia', 'debora', ['hair'])
        self.assertEqual(restore(d, own_copy(out)), out)

    def test_own_without_hair_is_as_before(self):
        f, _ = look(S.npc_save(), 'lucia', 'debora', ['face'])
        for parts in (['face'], ['body'], ['face', 'body']):
            out, _ = look(f, 'lucia', 'own', parts)
            self.assertIn(NPC, worn_kits(out), parts)
            with mock.patch.object(L, 'swaps_style', old_swaps_style):
                self.assertEqual(look(f, 'lucia', 'own', parts)[0], out, parts)

    def test_after_a_character_glitches_hairstyle(self):
        for kit in (NPC, DREADS):
            g = glitch(MS.save(), 'lucia', kit)
            self.assertEqual(styles(worn_kits(g)), [kit])
            out, _ = look(g, 'lucia', 'own')
            self.assertEqual(styles(worn_kits(out)), [], kit)
            self.assertNotIn(kit, cache_ids(out), kit)
            self.assertOwnHair(out)
            self.assertEqual(restore(out, own_copy(g)), g, kit)

    def test_glitch_over_a_look_then_own(self):
        f, _ = look(MS.save(), 'lucia', 'debora', ['face'])
        g = glitch(f, 'lucia', DREADS)
        out, _ = look(g, 'lucia', 'own')
        self.assertNotIn(DREADS, worn_kits(out))
        self.assertNotIn(DREADS, cache_ids(out))
        self.assertOwnHair(out)

    def test_jason_untouched_by_her_own_look(self):
        g = glitch(S.npc_save(), 'jason', DREADS)
        out, _ = look(g, 'lucia', 'own')
        self.assertEqual(worn_kits(out, 'jason'), worn_kits(g, 'jason'))
        self.assertEqual(cache_ids(out, 'jason'), cache_ids(g, 'jason'))


class Jason(unittest.TestCase):
    def test_own_after_a_glitch_hairstyle(self):
        g = glitch(MS.save(), 'jason', DREADS)
        out, _ = look(g, 'jason', 'own', ['hair'])
        self.assertNotIn(DREADS, worn_kits(out, 'jason'))
        self.assertTrue(set(styles(worn_kits(out, 'jason'), 'jason')) <= {OWN['jason']})
        self.assertTrue(S.one_style(out, OWN['jason'], 'jason'), S.record_styles(out, 'jason'))
        self.assertEqual(worn_kits(out), worn_kits(g))                        # Lucia's untouched
        self.assertEqual(look(out, 'jason', 'own', ['hair']), (out, []))
        self.assertEqual(restore(out, own_copy(g, 'jason'), 'jason'), g)

    def test_beard_as_brows_unaffected(self):
        a, _ = look(MS.save(), 'jason', 'andres_deleon')
        self.assertIn(BEARD_BROWS, worn_kits(a, 'jason'))
        self.assertIn(BEARD_BROWS, cache_ids(a, 'jason'))
        self.assertFalse(L.is_style_kit('jason', BEARD_BROWS))
        for parts in (['hair'], None):
            out, _ = look(a, 'jason', 'own', parts)
            with mock.patch.object(L, 'swaps_style', old_swaps_style):
                self.assertEqual(look(a, 'jason', 'own', parts)[0], out, parts)        # as 1.61.0 wrote it
        out, _ = look(a, 'jason', 'own', ['hair'])
        self.assertIn(BEARD_BROWS, worn_kits(out, 'jason'))                    # a kit of the look's face, not a style

    def test_beard_as_brows_after_a_glitch_then_own_hair(self):
        a, _ = look(MS.save(), 'jason', 'andres_deleon')
        g = glitch(a, 'jason', DREADS)
        self.assertIn(BEARD_BROWS, cache_ids(g, 'jason'))                     # review161b: worn_hair keeps its entry
        out, _ = look(g, 'jason', 'own', ['hair'])
        self.assertNotIn(DREADS, worn_kits(out, 'jason'))
        self.assertIn(BEARD_BROWS, worn_kits(out, 'jason'))
        # every kit but the glitch hairstyle as 1.61.0 left it, the cache too
        with mock.patch.object(L, 'swaps_style', old_swaps_style):
            before, _ = look(g, 'jason', 'own', ['hair'])
        self.assertEqual(worn_kits(out, 'jason'), [k for k in worn_kits(before, 'jason') if k != DREADS])
        self.assertEqual(cache_ids(out, 'jason'), cache_ids(before, 'jason'))


@unittest.skipUnless(J.HULK.exists() and J.KEYS.exists(), 'the Hulk & Vicki save or the Xbox keys are not on this machine')
class Hulk(unittest.TestCase):
    """The game-written Hulk & Vicki Xbox save: Lucia wears the NPC style 1e21faa6 with the game's entry for it."""
    @classmethod
    def setUpClass(cls):
        cls.b = J._hulk()

    def test_own_takes_the_npc_style_and_its_entry_out(self):
        self.assertEqual(styles(worn_kits(self.b)), [NPC])
        self.assertIn(NPC, cache_ids(self.b))
        out, _ = look(self.b, 'lucia', 'own')
        self.assertEqual(styles(worn_kits(out)), [])
        self.assertNotIn(NPC, cache_ids(out))
        self.assertEqual(len(cache_ids(out)), len(cache_ids(self.b)))
        self.assertTrue(S.one_style(out, OWN['lucia']))
        self.assertEqual(look(out, 'lucia', 'own'), (out, []))
        self.assertEqual(worn_kits(out, 'jason'), worn_kits(self.b, 'jason'))
        self.assertEqual(cache_ids(out, 'jason'), cache_ids(self.b, 'jason'))


class GameSaves(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(NPC_GAME), "the players' saves aren't on this machine")
    def test_npc_style_save(self):
        with open(NPC_GAME, 'rb') as f:
            b = f.read()
        self.assertEqual(styles(worn_kits(b)), [NPC])
        self.assertIn(NPC, cache_ids(b))
        out, _ = look(b, 'lucia', 'own')
        self.assertEqual(styles(worn_kits(out)), [])
        self.assertNotIn(NPC, cache_ids(out))
        self.assertTrue(S.one_style(out, OWN['lucia']))
        self.assertEqual(look(out, 'lucia', 'own'), (out, []))

    @unittest.skipUnless(os.path.exists(LATE), "the players' saves aren't on this machine")
    def test_sarc0009_after_a_glitch_hairstyle(self):
        with open(LATE, 'rb') as f:
            g = glitch(f.read(), 'lucia', DREADS)
        out, _ = look(g, 'lucia', 'own')
        self.assertEqual(styles(worn_kits(out)), [])
        self.assertNotIn(DREADS, cache_ids(out))
        self.assertTrue(S.one_style(out, OWN['lucia']))
        self.assertEqual(restore(out, own_copy(g)), g)


if __name__ == '__main__':
    unittest.main()
