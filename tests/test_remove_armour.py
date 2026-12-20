"""Remove body armour (issue #95, engine/player.py 'removeVest' with items.remove_vests), on the owner's own game-written
saves (skipped when they are not on this computer; nothing from a save is kept in the repository).

The game treats the vest as a permanent wardrobe item, so its colour can't be changed. Removing it must leave the
character exactly as a save from before its first vest: no vest row in the wardrobe or the locker, the locker's
ParentGuids entry gone with its last row (the container_locker row stays), armour 0 of 0 with bCachedArmourValues
false, and no vest in the outfit worn now. Everything else stays byte for byte, a second run changes nothing, and a
layout the game doesn't write is refused with nothing changed."""
import json
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import guns
import items
import jsonedit as je
import money as M
import player as P
import savedit

ROOT = '/home/helm/projects/gta-6-save/'
# both characters wearing the vest, three spares each in the locker
WORN = ROOT + 'research_scratch/timestamps/data/20261130-125040/dec/sdimg_sce_sdmemory/memory.dat'
# Lucia wearing it with one spare; Jason's only vest is in the locker (no wardrobe row)
EARLY = ROOT + 'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000'
# both vests off with armour kept for them (stored)
STORED = ROOT + 'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0001/SARC0001'
# second playthrough: no vest at all, as the game writes it
NO_VEST = ROOT + 'research_scratch/timestamps/data/20261127-131822/dec/sdimg_SAVEDATASARC0007/SARC0007'
# every distinct game-written save of the owner's the research for this feature looked at
ALL = [ROOT + p for p in (
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000',
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0001/SARC0001',
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0002/SARC0002',
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0003/SARC0003',
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0004/SARC0004',
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005',
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_sce_sdmemory/memory.dat',
    'dev_scratch/testdata/consoles/C0151B94DE35/sessions/20261125-074227/dec/sdimg_SAVEDATASARC0006/SARC0006',
    'dev_scratch/testdata/consoles/C0151B94DE35/sessions/20261125-074227/dec/sdimg_SAVEDATASARC0007/SARC0007',
    'dev_scratch/testdata/consoles/C0151B94DE35/sessions/20261125-074227/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/leonida/saves-0002/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/leonida/saves-2128/dec/sdimg_SAVEDATASARC0000/SARC0000',
    'research_scratch/leonida/saves-2240/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/leonida/saves-2256/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/leonida/saves-2315/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/leonida/saves-2326/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/timestamps/data/20261127-131822/dec/sdimg_SAVEDATASARC0006/SARC0006',
    'research_scratch/timestamps/data/20261127-131822/dec/sdimg_SAVEDATASARC0007/SARC0007',
    'research_scratch/timestamps/data/20261127-131822/dec/sdimg_SAVEDATASARC0008/SARC0008',
    'research_scratch/timestamps/data/20261127-131822/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0005/SARC0005',
    'research_scratch/timestamps/data/20261130-125040/dec/sdimg_sce_sdmemory/memory.dat')]
HAVE = all(os.path.isfile(p) for p in (WORN, EARLY, STORED, NO_VEST))
BOTH = {'world': {'lucia': {'removeVest': True}, 'jason': {'removeVest': True}}}
LOCKER = M.joaat('container_locker')


def _load(p):
    with open(p, 'rb') as f:
        return f.read()


def _code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


def _invs(b):
    return guns._inventories(fl.Save(b).text(M.SEC_INV))[1]


def _entry(b, who):
    """A character's PlayerSavedOutfits entry, parsed."""
    for e in fl.payload(fl.Save(b).text(P.LOOKS), P.LOOKS)[P.K_OUTFITS]:
        if P._parsed_hash(e['$key']) == P.OUTFIT_KEY[who]:
            return e
    raise AssertionError(who)


def _parts_text(b, who):
    """The bytes of a character's ArmourParts array and its bCachedArmourValues token."""
    lt = fl.Save(b).text(P.LOOKS)
    o = P._outfits(lt)[who]
    s, _ = fl.walk(lt, fl.CODE, fl.key(P.LOOKS), P.K_OUTFITS)
    for es, _ in fl.elements(lt, s):
        m = P._spans(lt, es)
        if P._hash_of(lt, m['$key']) == P.OUTFIT_KEY[who]:
            return lt[slice(*m[P.K_PARTS])], lt[slice(*o['cached'])]
    raise AssertionError(who)


def _vest(b, who):
    return next(c['vest'] for c in P.read(b)['characters'] if c['key'] == who)


@unittest.skipUnless(HAVE, "the owner's game-written saves are not on this computer")
class RemoveArmour(unittest.TestCase):
    def test_worn_vests_and_the_locker_spares_come_out(self):
        b = _load(WORN)
        for who in ('lucia', 'jason'):
            v = _vest(b, who)
            self.assertEqual((v['state'], v['vests'], v['locker'], v['worn'], v['canRemove']), ('worn', 4, 3, 1, True))
        out, log = savedit.apply(b, BOTH)
        self.assertEqual([(x['label'], x['vests'], x['worn'], x['armour']) for x in log],
                         [('Body armour removed (Lucia)', 4, True, 150.0), ('Body armour removed (Jason)', 4, True, 150.0)])
        st = items.vest_status(fl.Save(out).text(M.SEC_INV))
        for who in ('lucia', 'jason'):
            self.assertEqual(st[who]['vests'], 0)
            v = _vest(out, who)
            self.assertEqual((v['state'], v['armour'], v['max'], v['canRemove']), ('no_vest', 0.0, 0.0, False))
            e = _entry(out, who)
            active = P._parsed_hash(e[P.K_ACTIVE])
            kits = next(r[P.K_KITS] for r in e[P.K_SAVED] if P._parsed_hash(r['$key']) == active)
            self.assertFalse(any(P._parsed_hash(k[P.K_KIT]) in items.VEST_GARMENTS for k in kits))
            self.assertIs(e[P.K_CACHED], False)
            # the outfit worn now keeps every other kit, in order
            old = _entry(b, who)
            old_kits = next(r[P.K_KITS] for r in old[P.K_SAVED] if P._parsed_hash(r['$key']) == active)
            self.assertEqual(kits, [k for k in old_kits if P._parsed_hash(k[P.K_KIT]) not in items.VEST_GARMENTS])
        # only the Inventory and PlayerAppearance sections changed
        s1, s2 = fl.Save(b), fl.Save(out)
        changed = {s1.ents[i][0] for i in range(len(s1.secs)) if s1.secs[i] != s2.secs[i]}
        self.assertEqual(changed, {M.SEC_INV, P.LOOKS})

    def test_the_result_has_the_shape_of_a_game_save_without_a_vest(self):
        out, _ = savedit.apply(_load(WORN), BOTH)
        game = _load(NO_VEST)
        for who in ('lucia', 'jason'):
            self.assertEqual(_parts_text(out, who), _parts_text(game, who))      # ArmourParts byte for byte, cached false
            for b in (out, game):                                                # the locker row stays, its GUID leaves ParentGuids
                v = guns._view(_invs(b)[guns.NTH[who]], who)
                lk = [r for r in v['rows'] if r['item'] == LOCKER]
                self.assertEqual(len(lk), 1)
                self.assertNotIn(lk[0]['guid'], v['parents'])
                self.assertFalse(any(r['item'] in items.VEST_GARMENTS for r in v['rows']))

    def test_everything_but_the_vest_rows_stays(self):
        b = _load(WORN)
        out, _ = savedit.apply(b, BOTH)
        a, z = _invs(b), _invs(out)
        self.assertEqual(a[2:], z[2:])                                           # every other inventory
        for who in ('lucia', 'jason'):
            n = guns.NTH[who]
            va, vz = guns._view(a[n], who), guns._view(z[n], who)
            key = lambda v, r: (r['list'], r['guid'], v['parents'][r['parent']], r['item'], r['slot'])
            kept = sorted(key(va, r) for r in va['rows'] if r['item'] not in items.VEST_GARMENTS)
            self.assertEqual(sorted(key(vz, r) for r in vz['rows']), kept)
            self.assertEqual(len(vz['parents']), len(va['parents']) - 1)          # the locker's entry only
            self.assertEqual(a[n][guns.K_HISTORY], z[n][guns.K_HISTORY])

    def test_a_second_run_changes_nothing(self):
        out, _ = savedit.apply(_load(WORN), BOTH)
        self.assertEqual(savedit.apply(out, BOTH), (out, []))

    def test_one_character_only(self):
        b = _load(WORN)
        out, log = savedit.apply(b, {'world': {'jason': {'removeVest': True}}})
        self.assertEqual([x['character'] for x in log], ['jason'])
        self.assertEqual(_invs(out)[guns.NTH['lucia']], _invs(b)[guns.NTH['lucia']])
        self.assertEqual(_entry(out, 'lucia'), _entry(b, 'lucia'))
        self.assertEqual(_vest(out, 'lucia')['state'], 'worn')
        self.assertEqual(_vest(out, 'jason')['state'], 'no_vest')

    def test_a_vest_kept_only_in_the_locker(self):
        b = _load(EARLY)
        self.assertEqual((_vest(b, 'jason')['vests'], _vest(b, 'jason')['locker']), (1, 1))
        out, log = savedit.apply(b, BOTH)
        self.assertEqual([(x['character'], x['vests'], x['locker']) for x in log], [('lucia', 2, 1), ('jason', 1, 1)])
        for who in ('lucia', 'jason'):
            self.assertEqual(_vest(out, who)['state'], 'no_vest')

    def test_undoes_wear_the_vest(self):
        # wearing a stored vest in the save, then removing it, gives the same sections as removing it straight away
        b = _load(STORED)
        worn, _ = P.apply(b, {'lucia': {'wearVest': True}})
        self.assertEqual(_vest(worn, 'lucia')['state'], 'worn')
        a, z = P.apply(worn, {'lucia': {'removeVest': True}})[0], P.apply(b, {'lucia': {'removeVest': True}})[0]
        self.assertEqual(fl.Save(a).secs, fl.Save(z).secs)

    def test_a_save_without_a_vest_is_left_alone(self):
        b = _load(NO_VEST)
        for who in ('lucia', 'jason'):
            v = _vest(b, who)
            self.assertEqual((v['state'], v['vests'], v['canRemove'], v['removeProblem']), ('no_vest', 0, False, None))
        self.assertEqual(savedit.apply(b, BOTH), (b, []))

    def test_every_owner_save(self):
        n = 0
        for p in ALL:
            if not os.path.isfile(p):
                continue
            n += 1
            b = _load(p)
            out, log = savedit.apply(b, BOTH)
            for who in ('lucia', 'jason'):
                self.assertEqual(_vest(out, who)['state'], 'no_vest', p)
            self.assertEqual(savedit.apply(out, BOTH), (out, []), p)
        self.assertGreater(n, 0)

    def test_the_page_offers_it_as_tested(self):
        # tested on a PS5 on 3 Dec 2026: with Jason's vests removed, a new vest could be bought and its colour picked
        r = P.read(_load(WORN))
        self.assertEqual(r['risk']['removeVest'], 'tested')


@unittest.skipUnless(HAVE, "the owner's game-written saves are not on this computer")
class Refused(unittest.TestCase):
    def setUp(self):
        self.b = _load(WORN)

    def _inv_put(self, who, column, idx, value):
        s = fl.Save(self.b)
        t = s.text(M.SEC_INV)
        col = [fl.CODE, fl.key(M.SEC_INV), guns.K_INVS, guns.NTH[who], items.K_WARDROBE, column]
        path = col + (['$data'] if column != M.K_FLAG else []) + [idx]
        s.set_text(M.SEC_INV, je.put(t, path, value))
        return s.build()

    def _vest_pos(self, who, slot):
        inv = _invs(self.b)[guns.NTH[who]]
        v = guns._view(inv, who)
        return next(r['pos'] for r in v['rows'] if r['list'] == 4 and r['item'] in items.VEST_GARMENTS and r['slot'] == slot)

    def test_something_else_at_a_vest_slot(self):
        pos = self._vest_pos('lucia', M.joaat('slotid_locker_armor_02'))
        b = self._inv_put('lucia', M.K_ITEM, pos, b'%d' % M.joaat('garment_s01_tanktopcasual_fr1_000_028'))
        self.assertEqual(_code(lambda: P.apply(b, {'lucia': {'removeVest': True}})), 'armour_layout')
        self.assertEqual(_vest(b, 'lucia')['removeProblem'], 'armour_layout')
        self.assertFalse(_vest(b, 'lucia')['canRemove'])

    def test_a_vest_under_something_other_than_the_wardrobe_or_the_locker(self):
        inv = _invs(self.b)[guns.NTH['lucia']]
        v = guns._view(inv, 'lucia')
        weapon_idx = v['parents'].index(v['container'])                       # under the weapon container instead
        pos = self._vest_pos('lucia', M.joaat('slotid_locker_armor_01'))
        b = self._inv_put('lucia', M.K_PARENT, pos, b'%d' % weapon_idx)
        self.assertEqual(_code(lambda: P.apply(b, {'lucia': {'removeVest': True}})), 'armour_layout')

    def test_an_armour_part_flag_no_game_save_has(self):
        s = fl.Save(self.b)
        lt = s.text(P.LOOKS)
        pm = P._outfits(lt)['jason']['parts'][3]
        vs, ve = pm[P.K_PART_FLAG]
        s.set_text(P.LOOKS, lt[:vs] + b'true' + lt[ve:])
        b = s.build()
        self.assertEqual(_code(lambda: P.apply(b, {'jason': {'removeVest': True}})), 'armour_layout')

    def test_contradicting_edits(self):
        for c in ({'removeVest': True, 'wearVest': True}, {'removeVest': True, 'vest': True}, {'removeVest': 'yes'}):
            self.assertEqual(_code(lambda: P.apply(self.b, {'lucia': c})), 'bad_request')


class RowRemoval(unittest.TestCase):
    """items._drop_edit on its own: a ParentGuids entry freed by the removal goes, and the indices above it move down."""

    def test_expected_after_drop_closes_up_parent_indices(self):
        inv = {M.K_ITEMS: {'$content': 'int_array', '$data': [(0 << 4) | 1, (1 << 4) | 1, (2 << 4) | 1]},
               M.K_PARENTS: {'$content': 'int64_array', '$data': [10, 11, 12]}}
        for L in guns.LISTS:
            inv[L] = {M.K_PARENT: {'$content': 'int_array'}}
        inv[guns.LISTS[0]] = {M.K_PARENT: {'$content': 'int_array', '$data': [0, 1, 2]}, M.K_FLAG: [True, False, True]}
        exp = items._expected_after_drop(inv, {1: {1}}, {1})
        self.assertEqual(exp[guns.LISTS[0]][M.K_PARENT]['$data'], [0, 1])
        self.assertEqual(exp[guns.LISTS[0]][M.K_FLAG], [True, True])
        self.assertEqual(exp[M.K_PARENTS]['$data'], [10, 12])
        self.assertEqual(exp[M.K_ITEMS]['$data'], [(0 << 4) | 1, (1 << 4) | 1])
        self.assertEqual(exp[guns.LISTS[1]], {M.K_PARENT: {'$content': 'int_array'}})   # an empty list stays as written


if __name__ == '__main__':
    unittest.main()
