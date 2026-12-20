"""Gil's Kalinga .50 as a standout weapon (1.56.0, GitHub #194: "in the scene, Lucia picks up the Gil's Kalinga .50
pistol, but after finishing, I don't have it in my inventory"). The game's award catalogue gives the kit
(weaponkit_pistol_fiftycal_character_gil_01, 0x64572c77) its own award, 0xf02040be, of the standout shape: the Fairview
Kalinga .50 with the kit under it in slot 0xe21f83c8, for each character (tools/gen_weaponawards.py STORY KITS). So it
is written the way guns.py writes any standout weapon, and read() marks it 'story'. Checked here on a synthetic save
shaped like vyriith's pickup save, and on the owner's game-written saves where they are on this machine (read only)."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import featurelib as fl
import guns
import money as M
import weaponawards
from test_guns_copy_recipes import col, make_save
from test_guns_standout import (K_AW, K_CNT, K_IDS, OTHER_AWARDS, awards, check_pickup, inventories, kit_rows, player,
                                unlock_states)
from test_variant_unlock_states import A, B, C, D, unlock_section

ROOT = pathlib.Path(__file__).resolve().parents[1]
J = M.joaat
GIL, GIL_AWARD, KALINGA, KS = 0x64572c77, 0xf02040be, 0x29eb8ae0, 0xe21f83c8
BASE_KIT = J('weaponkit_pistol_fiftycal_001')                     # 0xf953c2db, the shop's kit (gundata)
CONVICT = 0x51d3a2e9                                               # the Convict Kalinga .50, another kit of the gun
# the owner's game-written saves (read only): a save early in the story without the Kalinga .50, and one holding the
# kit with its award for both characters
EARLY = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000'
HOLDS = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0001/SARC0001'


def kalinga_save(active='lucia', lucia_gun=True, jason_gun=True):
    """Both characters with the Kalinga .50 and its shop kit in use, AwardIds with other awards, the unlock lists with
    Gil's kit at 0, and PlayerPed naming the character the save was made as."""
    def w(who):
        return [(KALINGA, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID[who], [(-1, BASE_KIT, KS, 1, True)])]
    b = make_save(lucia_w=w('lucia') if lucia_gun else (), jason_w=w('jason') if jason_gun else (),
                  comp_weapons=[J('weaponspec_pistol_fiftycal_default'), BASE_KIT])
    s = fl.Save(b)
    out = []
    for e, t in zip(s.ents, s.secs):
        if e[0] == M.SEC_INV:
            pl = json.loads(t)
            for inv, ids in zip(pl[fl.CODE][fl.key(M.SEC_INV)][guns.K_INVS], (OTHER_AWARDS, OTHER_AWARDS[:2])):
                inv[K_AW] = {K_IDS: col('int_array', ids), K_CNT: col('int_array', [1] * len(ids))}
            t = json.dumps(pl, separators=(',', ':')).encode()
        out.append((e[0], t))
    out += [(A, unlock_section(A, 0, [(0x11111111, 15), (GIL, 0)])), (B, unlock_section(B, 1, [(0x33333333, 9)])),
            (C, unlock_section(C, 2, [])), (D, unlock_section(D, 3, []))]
    out += player(fl.joaat('player_' + active))
    return synth.container(out)


class Table(unittest.TestCase):
    def test_its_award_from_the_games_catalogue(self):
        self.assertEqual(weaponawards.AWARDS[GIL], (GIL_AWARD, KALINGA, KS))
        self.assertIs(guns.STANDOUT, weaponawards.AWARDS)
        self.assertEqual(guns.STORY_STANDOUT, {GIL})
        self.assertTrue(all(k in weaponawards.AWARDS for k in guns.STORY_STANDOUT))

    def test_the_generator_names_it_as_a_story_kit(self):
        src = (ROOT / 'tools' / 'gen_weaponawards.py').read_text('utf-8')
        self.assertIn("STORY_KITS = ('weaponkit_pistol_fiftycal_character_gil_01',)", src)
        self.assertEqual(J('weaponkit_pistol_fiftycal_character_gil_01'), GIL)

    def test_not_a_legendary_kit(self):
        self.assertNotIn(GIL, guns.LEGENDARY)                       # the per-character legendary list stays the reward/ex-con ones


class Pickup(unittest.TestCase):
    def test_read_lists_it_as_a_story_weapon(self):
        st = guns.read(kalinga_save())['standout']
        self.assertEqual((st['active'], st['problem']), ('lucia', None))
        g = next(w for w in st['weapons'] if w['id'] == '64572c77')
        self.assertEqual((g['state'], g['label'], g['award'], g['gun'], g['story'], g['rows']),
                         ('ready', "Gil's Kalinga .50", 'f02040be', '29eb8ae0', True, 2))
        self.assertFalse(any(w['story'] for w in st['weapons'] if w['id'] != '64572c77'))

    def test_written_as_a_pickup_for_both(self):
        b = kalinga_save('lucia')
        out, log = guns.apply(b, {'standout': ['64572c77']})
        check_pickup(self, b, out, GIL, GIL_AWARD, KS, 'lucia')
        self.assertEqual(kit_rows(out, 'lucia', KALINGA), {BASE_KIT: (KS, 1, False), GIL: (KS, 1, True)})
        self.assertEqual(kit_rows(out, 'jason', KALINGA), {BASE_KIT: (KS, 1, True), GIL: (KS, 1, False)})
        self.assertEqual(awards(inventories(out)[0]), (OTHER_AWARDS + [GIL_AWARD], [1, 1, 1, 1]))
        self.assertEqual(awards(inventories(out)[1]), (OTHER_AWARDS[:2] + [GIL_AWARD], [1, 1, 1]))
        self.assertEqual(unlock_states(out)[GIL], 15)
        st = guns.read(out)['standout']
        self.assertEqual(st['owned'], 1)
        self.assertNotIn('64572c77', [w['id'] for w in st['weapons']])
        again, log2 = guns.apply(out, {'standout': ['64572c77']})
        self.assertEqual(again, out)                                # owned: nothing written twice

    def test_needs_the_gun_first(self):
        st = guns.read(kalinga_save(lucia_gun=False))['standout']
        g = next(w for w in st['weapons'] if w['id'] == '64572c77')
        self.assertEqual((g['state'], g['needs']), ('needs_gun', ['Lucia']))
        with self.assertRaises(fl.FeatureError) as e:
            guns.apply(kalinga_save(lucia_gun=False), {'standout': ['64572c77']})
        self.assertEqual(str(e.exception), 'not_offered')


@unittest.skipUnless(os.path.isfile(EARLY) and os.path.isfile(HOLDS), "the owner's game-written saves")
class RealSaves(unittest.TestCase):
    def test_a_save_that_holds_it_reads_owned(self):
        b = open(HOLDS, 'rb').read()
        st = guns.read(b)['standout']
        self.assertIsNone(st['problem'])
        self.assertNotIn('64572c77', [w['id'] for w in st['weapons']])
        for inv in inventories(b)[:2]:
            self.assertIn(GIL_AWARD, awards(inv)[0])

    def test_early_save_gets_the_gun_and_the_kit_in_one_edit(self):
        b = open(EARLY, 'rb').read()
        g = next(w for w in guns.read(b)['standout']['weapons'] if w['id'] == '64572c77')
        self.assertEqual((g['state'], g['needs'], g['story']), ('needs_gun', ['Lucia', 'Jason'], True))
        spec = 'weaponspec_pistol_fiftycal_default'
        self.assertIn(spec, guns.EXPERIMENTAL['lucia'])               # Add guns > More guns (experimental)
        self.assertIn(spec, guns.EXPERIMENTAL['jason'])
        out, log = guns.apply(b, {'experimental': {'lucia': ['29eb8ae0'], 'jason': ['29eb8ae0']}, 'standout': ['64572c77']})
        st = guns.read(out)['standout']
        self.assertNotIn('64572c77', [w['id'] for w in st['weapons']])
        for who in ('lucia', 'jason'):
            rows = kit_rows(out, who, KALINGA)
            self.assertEqual(rows[GIL], (KS, 1, who == st['active']), who)
            self.assertEqual(awards(inventories(out)[guns.NTH[who]])[0].count(GIL_AWARD), 1, who)
        guns.check_kept(guns.held_weapons(b), guns.held_weapons(out))   # nothing the characters held is changed


if __name__ == '__main__':
    unittest.main()
