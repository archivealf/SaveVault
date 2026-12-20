"""Guns tab and reward weapons (1.52.0, corepanic's report: "I lost some of the legendary ones I already found, like the
Little Friend SMG" after the Guns tab's every gun plus attachments). On synthetic saves shaped like game-written ones:
- a character holding the Little Friend W-10 (a reward kit beside the micro SMG's own kit, as the 100% save holds it)
  and the Cursed Knife keeps both, in place and equipped as they were, through every gun, every finish, every extra part
  and discovery, and the micro SMG is never added a second time (one weapon row per gun);
- held_weapons / check_kept refuse an edit that would lose, move or re-equip anything under the weapon container
  (weapons_lost), and guns.apply runs that check on its own result;
- Legendary weapons (back in 1.53.1): the reward and ex-con kits are offered per character, go under the gun as a kit
  row (1, the gun's kit slot) EQUIPPED, the kit in use on that gun put away (vyriith's PS5 test), with the award id where
  the save has AwardIds; they bring the gun along when the character has none, check_kept lets only the kits put away
  change (their equipped flag), and applying again changes nothing.
The same checks run on the 100% save where the owner's copy is (skipped elsewhere)."""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import money as M
import savedit
from test_guns_copy_recipes import make_save
from test_guns_variants import all_weapons, rows_under

J = M.joaat
MICRO, KNIFE = 'weaponspec_smg_micro_default', 'weaponspec_melee_knife_fixed'
LITTLE_FRIEND, CURSED = 0x555e2464, 0xb8c92e0f
MICRO_KS, KNIFE_KS = 0xfe5d2084, 0x4e4e82c8
VIC = '/home/helm/projects/gta-6-save/research_scratch/megasave/vic100/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/memory.dat'


def reward_save():
    """Lucia: the micro SMG with Tyrone's W-10 equipped and the Little Friend beside it (no _001 kit), the knife with
    the Cursed Knife equipped. Jason: nothing but what make_save gives."""
    micro = [(-1, 0x71ce2f14, MICRO_KS, 1, True), (-1, LITTLE_FRIEND, MICRO_KS, 1, False)]
    knife = [(-1, J('weaponkit_melee_knife_fixed_001'), KNIFE_KS, 1, False), (-1, CURSED, KNIFE_KS, 1, True)]
    lw = [(J(MICRO), guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], micro),
          (J(KNIFE), guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], knife)]
    return make_save(lucia_w=lw, comp_weapons=all_weapons())


def everything(b):
    """The Guns tab's Everything button, as ui/app.js sends it: every offered and More guns pick, finishes, extra parts
    and discovery for both characters."""
    choice = {'variants': {'lucia': 'all', 'jason': 'all'}, 'mods': {'lucia': 'all', 'jason': 'all'}, 'discover': True,
              'experimental': {}}
    for c in guns.read(b)['characters']:
        if c['offered']:
            choice[c['key']] = [g['id'] for g in c['offered']]
        if c['experimental']:
            choice['experimental'][c['key']] = [g['id'] for g in c['experimental']]
    return choice


class KeepsRewards(unittest.TestCase):
    def setUp(self):
        self.b = reward_save()

    def test_everything_keeps_the_little_friend_and_the_cursed_knife(self):
        before = guns.held_weapons(self.b)
        out, log = guns.apply(self.b, everything(self.b))
        self.assertTrue(any(x.get('label') == 'Guns added (Lucia)' for x in log))
        after = guns.held_weapons(out)
        for who, rows in before.items():
            for guid, row in rows.items():
                self.assertEqual(after[who].get(guid), row)
        micro = rows_under(out, 'lucia', MICRO)
        self.assertIn((LITTLE_FRIEND, MICRO_KS, 1, False, []), micro)
        self.assertIn((0x71ce2f14, MICRO_KS, 1, True, []), micro)           # the kit in use stays the one in use
        self.assertEqual(sum(1 for r in micro if r[3]), 1)
        self.assertIn((CURSED, KNIFE_KS, 1, True, []), rows_under(out, 'lucia', KNIFE))
        inv = fl.payload(fl.Save(out).text(guns.SEC), guns.SEC)[guns.K_INVS][0]
        view = guns._view(inv, 'lucia')
        self.assertEqual(sum(1 for r in view['rows'] if r['list'] == 3 and r['item'] == J(MICRO)), 1)   # never a second micro SMG

    def test_through_savedit_too(self):
        out, _ = savedit.apply(self.b, {'guns': everything(self.b)})
        self.assertIn((LITTLE_FRIEND, MICRO_KS, 1, False, []), rows_under(out, 'lucia', MICRO))

    def test_a_lost_kit_is_refused(self):
        before = guns.held_weapons(self.b)
        lost = {w: dict(r) for w, r in before.items()}
        guid = next(g for g, r in lost['lucia'].items() if r[1] == LITTLE_FRIEND)
        del lost['lucia'][guid]
        with self.assertRaises(fl.FeatureError) as e:
            guns.check_kept(before, lost)
        self.assertEqual(str(e.exception), 'weapons_lost')
        self.assertIn('Little Friend', e.exception.detail)
        swapped = {w: dict(r) for w, r in before.items()}
        g2 = next(g for g, r in swapped['lucia'].items() if r[1] == CURSED)
        swapped['lucia'][g2] = swapped['lucia'][g2][:5] + (False,)               # unequipped: refused when strict
        with self.assertRaises(fl.FeatureError):
            guns.check_kept(before, swapped)
        guns.check_kept(before, swapped, strict=False)
        with self.assertRaises(fl.FeatureError):
            guns.check_kept(before, {})

    def test_apply_refuses_when_its_result_loses_a_weapon(self):
        real = guns.held_weapons
        calls = []

        def fake(b):
            out = real(b)
            calls.append(1)
            if len(calls) == 2:                                            # the check after the edit
                out['lucia'] = {g: r for g, r in out['lucia'].items() if r[1] != LITTLE_FRIEND}
            return out
        guns.held_weapons = fake
        try:
            with self.assertRaises(fl.FeatureError) as e:
                guns.apply(self.b, {'variants': {'lucia': 'all'}})
            self.assertEqual(str(e.exception), 'weapons_lost')
        finally:
            guns.held_weapons = real


def with_awards(b, ids=()):
    """b with AwardIds in Lucia's and Jason's inventories, as every game-written save has them."""
    import json
    s = fl.Save(b)
    pl = json.loads(s.text(M.SEC_INV))
    for inv in pl[fl.CODE][fl.key(M.SEC_INV)][guns.K_INVS]:
        inv[guns.K_AWARDS] = {guns.K_AWARD_IDS: {'$content': 'int_array', **({'$data': list(ids)} if ids else {})},
                              guns.K_AWARD_COUNTS: {'$content': 'int_array', **({'$data': [1] * len(ids)} if ids else {})}}
    s.set_text(M.SEC_INV, json.dumps(pl, separators=(',', ':')).encode())
    return s.build()


def flags_changed(before, after):
    """{who: {guid: (old row, new row)}} for the rows held before whose row changed."""
    return {w: {g: (r, after[w].get(g)) for g, r in rows.items() if after[w].get(g) != r} for w, rows in before.items()}


class Legendary(unittest.TestCase):
    """1.53.1: back (LEGENDARY_WORKING), each kit written equipped, the kit in use on that gun unequipped (vyriith's PS5
    test: the Little Friend W-10 and Lyle's H&L .38 showed in the game written that way, not when written unequipped)."""
    def setUp(self):
        self.b = reward_save()

    def chars(self, b):
        return {c['key']: c for c in guns.read(b)['characters']}

    def test_on_in_this_release(self):
        self.assertTrue(guns.LEGENDARY_WORKING)
        self.assertIs(guns.read(self.b)['legendaryWorking'], True)
        self.assertEqual(guns.PS5_TESTED, {LITTLE_FRIEND: 'vyriith', 0xb45b016e: 'vyriith'})

    def test_offered_and_owned(self):
        c = self.chars(self.b)
        lucia_owned = {x['id'] for x in c['lucia']['legendaryOwned']}
        self.assertEqual(lucia_owned & {'555e2464', 'b8c92e0f'}, {'555e2464', 'b8c92e0f'})
        jason = {x['id']: x for x in c['jason']['legendary']}
        self.assertIn('555e2464', jason)
        self.assertTrue(jason['555e2464']['withGun'])                      # Jason has no micro SMG: it comes with one
        self.assertGreater(jason['555e2464']['rows'], 1)
        self.assertTrue(jason['b8c92e0f']['edition'])
        self.assertFalse(jason['555e2464']['edition'])
        self.assertTrue(jason['555e2464']['ps5Tested'])                    # tested on a PS5 by vyriith
        self.assertFalse(jason['555e2464']['experimental'])
        self.assertTrue(all(x['experimental'] and not x['ps5Tested'] for k, x in jason.items() if k not in ('555e2464', 'b45b016e')))

    def test_added_equipped_with_the_gun(self):
        out, log = guns.apply(self.b, {'legendary': {'jason': ['555e2464', 'b8c92e0f']}})
        micro = rows_under(out, 'jason', MICRO)
        self.assertIn((LITTLE_FRIEND, MICRO_KS, 1, True, []), micro)          # in use: what makes it show on a PS5
        self.assertEqual(sum(1 for r in micro if r[3]), 1)                    # the gun's own kit put away
        self.assertGreater(len(micro), 1)
        self.assertIn((CURSED, KNIFE_KS, 1, True, []), rows_under(out, 'jason', KNIFE))
        entry = next(x for x in log if x.get('legendary'))
        self.assertEqual(sorted(entry['names']), ['Cursed Knife', 'Little Friend W-10'])
        self.assertTrue(entry['equipped'])
        c = self.chars(out)
        self.assertTrue({'555e2464', 'b8c92e0f'} <= {x['id'] for x in c['jason']['legendaryOwned']})
        again, log2 = guns.apply(out, {'legendary': {'jason': ['555e2464', 'b8c92e0f']}})
        self.assertEqual(again, out)
        self.assertFalse([x for x in log2 if x.get('what') == 'guns'])

    def test_in_place_of_the_kit_in_use_and_nothing_else(self):
        # Lucia: the micro SMG with Tyrone's W-10 in use and the Little Friend beside it; the Chromium W-10 (0x38065d83)
        # goes on in place of Tyrone's, and only Tyrone's equipped flag changes of what she held
        before = guns.held_weapons(self.b)
        out, log = guns.apply(self.b, {'legendary': {'lucia': ['38065d83']}})
        micro = rows_under(out, 'lucia', MICRO)
        self.assertIn((0x38065d83, MICRO_KS, 1, True, []), micro)
        self.assertIn((0x71ce2f14, MICRO_KS, 1, False, []), micro)
        self.assertIn((LITTLE_FRIEND, MICRO_KS, 1, False, []), micro)
        self.assertEqual(sum(1 for r in micro if r[3]), 1)
        changed = flags_changed(before, guns.held_weapons(out))
        self.assertEqual(changed['jason'], {})
        (old, new), = changed['lucia'].values()
        self.assertEqual((old[1], old[5], new[5]), (0x71ce2f14, True, False))
        self.assertEqual(old[:5], new[:5])
        self.assertIn((CURSED, KNIFE_KS, 1, True, []), rows_under(out, 'lucia', KNIFE))   # another gun's kit untouched

    def test_several_for_one_gun_the_last_is_in_use(self):
        out, _ = guns.apply(self.b, {'legendary': {'lucia': ['38065d83', '555e2464']}})   # the Little Friend she has
        micro = rows_under(out, 'lucia', MICRO)
        self.assertIn((0x38065d83, MICRO_KS, 1, True, []), micro)
        out, _ = guns.apply(self.b, {'legendary': {'jason': 'all'}})
        for gun in (MICRO, KNIFE):
            self.assertEqual(sum(1 for r in rows_under(out, 'jason', gun) if r[3]), 1, gun)

    def test_check_kept_still_refuses_any_other_change(self):
        real = guns.held_weapons
        calls = []

        def fake(b):                                                       # the check after the edit sees Lucia's
            out = real(b)                                                  # Cursed Knife put away as well
            calls.append(1)
            if len(calls) == 2:
                g = next(g for g, r in out['lucia'].items() if r[1] == CURSED)
                out['lucia'][g] = out['lucia'][g][:5] + (False,)
            return out
        guns.held_weapons = fake
        try:
            with self.assertRaises(fl.FeatureError) as e:
                guns.apply(self.b, {'legendary': {'lucia': ['38065d83']}})
            self.assertEqual(str(e.exception), 'weapons_lost')
        finally:
            guns.held_weapons = real

    def test_award_id_where_known(self):
        b = with_awards(self.b, [0x11111111])
        out, log = guns.apply(b, {'legendary': {'jason': ['555e2464']}})
        import json
        invs = json.loads(fl.Save(out).text(M.SEC_INV))[fl.CODE][fl.key(M.SEC_INV)][guns.K_INVS]
        award = guns.STANDOUT[LITTLE_FRIEND][0]
        self.assertEqual(guns._award_ids(invs[1]), ([0x11111111, award], [1, 1]))    # Jason's, once
        self.assertEqual(guns._award_ids(invs[0]), ([0x11111111], [1]))              # not Lucia's
        again, _ = guns.apply(out, {'legendary': {'jason': ['555e2464']}})
        self.assertEqual(again, out)
        # a save without AwardIds (as these synthetic ones): the kit is written, the award left out (not needed on a PS5)
        out2, _ = guns.apply(self.b, {'legendary': {'jason': ['555e2464']}})
        self.assertIn((LITTLE_FRIEND, MICRO_KS, 1, True, []), rows_under(out2, 'jason', MICRO))

    def test_all_and_refusals(self):
        out, _ = guns.apply(self.b, {'legendary': {'lucia': 'all'}})
        self.assertFalse(self.chars(out)['lucia']['legendary'])
        with self.assertRaises(fl.FeatureError) as e:
            guns.apply(self.b, {'legendary': {'lucia': ['12345678']}})
        self.assertEqual(str(e.exception), 'not_offered')
        with self.assertRaises(fl.FeatureError):
            guns.apply(self.b, {'legendary': {'lucia': 'some'}})
        with self.assertRaises(fl.FeatureError) as e:                     # the award catalogue's gun disagrees
            guns.apply(self.b, {'legendary': {'jason': ['6e8770ba']}})
        self.assertEqual(str(e.exception), 'not_offered')

    def test_through_savedit(self):
        out, _ = savedit.apply(self.b, {'guns': {'legendary': {'jason': ['555e2464']}}})
        self.assertIn((LITTLE_FRIEND, MICRO_KS, 1, True, []), rows_under(out, 'jason', MICRO))

    def test_every_kit_is_a_reward_or_excon_kit_in_its_guns_slot(self):
        self.assertIn(LITTLE_FRIEND, guns.LEGENDARY)
        self.assertIn(CURSED, guns.LEGENDARY)
        self.assertNotIn(0x6e8770ba, guns.LEGENDARY)                        # Soldier's Combat Knife: another gun's
        for k, e in guns.LEGENDARY.items():
            self.assertEqual(e['slot'], guns.gunvariants.KIT_SLOT[e['gun']])
            self.assertTrue(e['label'])
            if k in guns.STANDOUT:
                self.assertEqual(guns.STANDOUT[k][1:], (e['gun'], e['slot']))


@unittest.skipUnless(os.path.isfile(VIC), "the owner's copy of the 100% save")
class HundredPercentSave(unittest.TestCase):
    def test_everything_keeps_every_weapon(self):
        b = open(VIC, 'rb').read()
        before = guns.held_weapons(b)
        self.assertTrue(any(r[1] == LITTLE_FRIEND for r in before['lucia'].values()))
        out, _ = guns.apply(b, everything(b))
        after = guns.held_weapons(out)
        for who, rows in before.items():
            self.assertFalse([g for g, r in rows.items() if after[who].get(g) != r], who)


if __name__ == '__main__':
    unittest.main()
