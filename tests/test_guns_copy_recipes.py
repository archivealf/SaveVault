"""Guns: experimental recipes (game-written default parts) and copying a gun between Lucia and Jason (experimental),
on synthetic saves only:
- gundata.LUCIA / gundata.JASON strictly match gundata.EVIDENCE; EXPERIMENTAL_RECIPES strictly match game-sourced
  entries in itemcatalog.GUNS (zero editor rows);
- experimental recipes require explicit opt-in ('experimental') and never mix into verified 'lucia'/'jason' picks;
- copying between Lucia and Jason preserves custom kits, parts, quantities and equipped flags, handles multi-kit guns
  and thrown weapons, excludes tools/unarmed/unidentified weapons, normalizes trunk/locker weapons into the target's
  owned slot, works bidirectionally in one call, stays idempotent, and passes copyedits."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import compendium
import copyedits
import featurelib as fl
import gundata
import guns
import itemcatalog
import money as M
import savedit

J = M.joaat
HIGH = 0x5eed0002
SP = (HIGH << 32) | 1
TRUNK_SLOT = 0xb0d77466
TOOL_SLOT = J('slotid_tool')


def col(kind, vals):
    return {'$content': kind, '$data': list(vals)} if vals else {'$content': kind}


def build_inventory(who, weapons=(), extra_ammo=()):
    """Full 5-list character inventory for guns.py tests.
    weapons: [(item_hash, slot_hash, under ('container' | 'root'), loc, src, tree)]
      where tree is [(parent_idx (-1=weapon, >=0=tree[parent_idx]), item_hash, slot_hash, qty, eq)]."""
    n = 0 if who == 'lucia' else 1
    inv_id = guns.INVENTORY_ID[who]
    root = (HIGH << 32) | (10 + n)
    cont = (HIGH << 32) | (20 + n)
    guid_seq = 100 + 200 * n

    def next_g():
        nonlocal guid_seq
        guid_seq += 1
        return (HIGH << 32) | guid_seq

    parents = [SP, root]

    def p_idx(g):
        if g not in parents:
            parents.append(g)
        return parents.index(g)

    main = [(SP, 0, J('sp_player'), J('slotid_none'), 1, False),
            (cont, p_idx(root), guns.CONTAINER, guns.CONTAINER_SLOT, 1, False)]
    for ammo_h, qty in extra_ammo:
        main.append((next_g(), p_idx(root), ammo_h, guns.AMMO_SLOT, qty, False))

    wrows = []
    history = set()
    for w_item, w_slot, under, loc, src, tree in weapons:
        wg = next_g()
        wp = p_idx(cont if under == 'container' else root)
        wrows.append((wg, wp, w_item, w_slot, 1, False, 0, fl.M32, 0, loc, src, True, True, False))
        if w_slot != guns.UNOWNED_SLOT and under == 'container' and w_item != guns.UNARMED:
            history.add(w_item)
        tguids = []
        for tp, ti, ts, tq, teq in tree:
            tg = next_g()
            parent_g = wg if tp < 0 else tguids[tp]
            main.append((tg, p_idx(parent_g), ti, ts, tq, teq))
            tguids.append(tg)

    chars = [(root, 0, guns.ROOT_ITEM, guns.ROOT_SLOT[who], 1, False)]

    def s64(x):
        return x - (1 << 64) if x >= 1 << 63 else x

    def make_main(rows):
        return {M.K_GUID: col('int64_array', [s64(r[0]) for r in rows]),
                M.K_PARENT: col('int_array', [r[1] for r in rows]),
                M.K_ITEM: col('int_array', [r[2] for r in rows]),
                M.K_SLOT: col('int_array', [r[3] for r in rows]),
                M.K_QTY: col('int64_array', [r[4] for r in rows]),
                M.K_FLAG: [r[5] for r in rows]}

    def make_empty(extra_cols=()):
        out = make_main([])
        for k in extra_cols:
            out[k] = [] if k in guns.BOOL_COLUMNS else col('int_array', [])
        return out

    def make_weapons(rows):
        out = make_main([r[:6] for r in rows])
        out[guns.DAMAGE] = col('int_array', [r[6] for r in rows])
        out[guns.ATTACH] = col('int_array', [r[7] for r in rows])
        out[guns.X73] = col('int_array', [r[8] for r in rows])
        out[guns.LOCATIONS] = col('int_array', [r[9] for r in rows])
        out[guns.SOURCES] = col('int_array', [r[10] for r in rows])
        out[guns.FAVOURITE] = [r[11] for r in rows]
        out[guns.X08] = [r[12] for r in rows]
        out[guns.X59] = [r[13] for r in rows]
        return out

    items_arr = [(i << 4) | 1 for i in range(len(main))] + [(i << 4) | 3 for i in range(len(wrows))] + [5]
    return {
        guns.K_INV_ID: inv_id - (1 << 32),
        M.K_MAIN: make_main(main),
        M.K_SUBLISTS[0]: make_empty(),
        M.K_SUBLISTS[1]: make_weapons(wrows),
        M.K_SUBLISTS[2]: make_empty(('$0x9dac6294',)),
        M.K_SUBLISTS[3]: make_main(chars),
        M.K_ITEMS: col('int_array', items_arr),
        M.K_PARENTS: col('int64_array', [s64(p) for p in parents]),
        guns.K_HISTORY: [{'$data': '0x%08x' % h} for h in sorted(history)],
    }


def make_save(lucia_w=(), jason_w=(), lucia_ammo=(), jason_ammo=(), comp_weapons=()):
    invs = [build_inventory('lucia', lucia_w, lucia_ammo), build_inventory('jason', jason_w, jason_ammo)]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    # Include the compendium weapons list and its counters so compendium.apply and checklist.apply succeed cleanly.
    c_hashes = [h for h in comp_weapons]
    comp_txt = synth.code_section(compendium.SEC, {compendium.K_LIST: [
        {compendium.K_TYPE: compendium.T_WEAPONS,
         compendium.K_NAMES: col('int_array', c_hashes),
         compendium.K_FLAGS: col('int_array', [1] * len(c_hashes))}]})
    # Stats section: typed int64 group for money.scan + int32/float rows for compendium & checklist.
    st_i64 = {'$0x92f37a48': col('int_array', [0]), '$0x4d20ff5b': col('int_array', [0]),
              '$0x46be9d78': col('int_array', [1]), '$0x450ce2f0': col('int64_array', [0])}
    # Build minimal stats with base/qual/owner tables containing studied/weapons/0x8dc8c123 and totalprogressmade.
    base_names = [J('other'), J('studied'), J('totalprogressmade')]
    qual_names = [0, J('weapons'), 0x8dc8c123, J('weaponsdiscovered')]
    owner_names = [J('story000'), J('charlucia'), J('charjason')]
    st_i32 = {'$0x92f37a48': col('int_array', [1, 1]), '$0x4d20ff5b': col('int_array', [1, 2]),
              '$0x46be9d78': col('int_array', [0, 0]), '$0x450ce2f0': col('int_array', [len(c_hashes), len(c_hashes)])}
    st_f = {'$0x92f37a48': col('int_array', [2, 2]), '$0x4d20ff5b': col('int_array', [0, 3]),
            '$0x46be9d78': col('int_array', [0, 0]), '$0x450ce2f0': col('float_array', [0.0, 0.0])}
    st_txt = synth.code_section(M.SEC_STAT, {
        '$0x085ee24c': st_i32, '$0x0d49085d': st_f, '$0x97232209': st_i64,
        '$0x50983a95': col('int_array', base_names), '$0x592f1d24': col('int_array', qual_names),
        '$0xe93457ea': col('int_array', owner_names),
    })
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt), (compendium.SEC, comp_txt)])


def h(x):
    return J(x) if isinstance(x, str) else x


class GundataEvidence(unittest.TestCase):
    def test_verified_lists_match_evidence_strictly(self):
        for sp in gundata.LUCIA:
            ev = gundata.EVIDENCE[sp]
            self.assertTrue(ev.startswith('L ') or '; L ' in ev, f'{sp} in LUCIA without L evidence: {ev}')
        for sp in gundata.JASON:
            ev = gundata.EVIDENCE[sp]
            self.assertTrue(ev.startswith('J ') or '; J ' in ev, f'{sp} in JASON without J evidence: {ev}')
        # Cross-character verified guns appear in EXPERIMENTAL for the other character, never verified
        self.assertNotIn('weaponspec_pistol_civilian_default', gundata.LUCIA)
        self.assertIn('weaponspec_pistol_civilian_default', gundata.EXPERIMENTAL['lucia'])
        for thrown in ('weaponspec_thrown_grenade_default', 'weaponspec_thrown_bomb_default'):
            self.assertNotIn(thrown, gundata.JASON)
            self.assertIn(thrown, gundata.EXPERIMENTAL['jason'])

    def test_experimental_recipes_match_game_catalog_only(self):
        self.assertEqual(set(gundata.RECIPES) & set(gundata.EXPERIMENTAL_RECIPES), set())
        self.assertEqual(len(gundata.EXPERIMENTAL_RECIPES), 23)
        for sp, (kit, ks, mods) in gundata.EXPERIMENTAL_RECIPES.items():
            hx = fl.hexid(J(sp))
            rec = itemcatalog.GUNS[hx]
            self.assertEqual(rec['src'], 'game', sp)              # never src == 'editor'
            self.assertEqual(h(kit), int(rec['kit'], 16), sp)
            self.assertEqual(h(ks), int(rec['ks'], 16), sp)
            self.assertEqual([(h(m), h(s)) for m, s in mods],
                             [(int(p, 16), int(s, 16)) for p, s in rec['p']], sp)


class ExperimentalRecipes(unittest.TestCase):
    def setUp(self):
        # Put every experimental weapon already in compendium so checklist.apply doesn't need full checklist sections
        all_w = [J(sp) for sp in set(gundata.ALL_RECIPES) | set(gundata.THROWN)]
        self.b = make_save(comp_weapons=all_w)

    def test_verified_choice_refuses_experimental_guns(self):
        assault_id = fl.hexid(J('weaponspec_autorifle_assault_default'))
        civ_id = fl.hexid(J('weaponspec_pistol_civilian_default'))
        grenade_id = fl.hexid(J('weaponspec_thrown_grenade_default'))
        for bad in ({'lucia': [assault_id]}, {'lucia': [civ_id]}, {'jason': [grenade_id]}):
            with self.assertRaises(fl.FeatureError) as e:
                guns.apply(self.b, bad)
            self.assertEqual(str(e.exception), 'not_offered', bad)
        # Verified 'all' adds ONLY verified guns
        out, _ = guns.apply(self.b, {'lucia': 'all', 'jason': 'all'})
        r = guns.read(out)
        self.assertEqual(r['characters'][0]['offered'], [])
        self.assertEqual(r['characters'][1]['offered'], [])
        self.assertEqual(len(r['characters'][0]['experimental']), len(guns.EXPERIMENTAL['lucia']))
        self.assertEqual(len(r['characters'][1]['experimental']), len(guns.EXPERIMENTAL['jason']))

    def test_apply_experimental_recipes_and_idempotency(self):
        choice = {'experimental': {
            'lucia': [fl.hexid(J('weaponspec_autorifle_assault_default')),
                      fl.hexid(J('weaponspec_pistol_civilian_default')),
                      fl.hexid(J('weaponspec_pistol_fiftycal_default'))],
            'jason': [fl.hexid(J('weaponspec_thrown_grenade_default')),
                      fl.hexid(J('weaponspec_tacrifle_sporting_default'))],
        }}
        out, log = savedit.apply(self.b, {'guns': choice})
        self.assertEqual([(x['character'], x['to']) for x in log], [('lucia', 3), ('jason', 2)])
        # Verify Jason received the grenade ammo row (5 grenades)
        j_ammo = {(a['inv'], a['type']): a['value'] for a in savedit.ammo(synth.sections(out)[M.SEC_INV])}
        self.assertEqual(j_ammo[(1, 'thrown_grenade')], 5)
        # Re-applying changes nothing
        again, log2 = savedit.apply(out, {'guns': choice})
        self.assertEqual((again, log2), (out, []))


class CopyBetweenCharacters(unittest.TestCase):
    def setUp(self):
        self.rifle = J('weaponspec_autorifle_assault_default')
        self.combatmg = J('weaponspec_heavy_combatmg_default')
        self.shotgun = J('weaponspec_shotgun_combat_default')
        self.grenade = J('weaponspec_thrown_grenade_default')
        self.flashlight = J('weaponspec_tool_flashlight_default')
        self.unnamed = 0x1cdd313e
        # Lucia: custom multi-kit rifle (reward kit eq=False with 0 parts + _001 kit eq=True with custom parts),
        # Frag Grenade, tool flashlight (under root, must be excluded), unarmed (excluded), unnamed hex weapon (excluded)
        lucia_tree = [
            (-1, J('weaponkit_autorifle_assault_reward_lpn_01'), 0x055baf0c, 1, False),
            (-1, J('weaponkit_autorifle_assault_001'), 0x055baf0c, 1, True),
            (1, J('weaponmod_autorifle_assault_barrel_regular_01'), 0xfa402287, 1, True),
            (1, J('weaponmod_autorifle_assault_sight_regular_01'), 0x2015fc8a, 1, True),
            (1, 0x12345678, 0x87654321, 1, False),              # extra unequipped custom mod/camo preserved!
        ]
        lucia_w = [
            (self.rifle, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], lucia_tree),
            (self.grenade, guns.UNOWNED_SLOT, 'container', guns.INVENTORY_ID['lucia'], 0, ()),
            (self.flashlight, TOOL_SLOT, 'root', guns.INVENTORY_ID['lucia'], 0, ()),
            (guns.UNARMED, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], ()),
            (self.unnamed, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], ()),
        ]
        # Jason: Combat MG (in NOT_OFFERED!) with custom kit + 2 parts, and a shotgun stored in trunk/locker slot
        jason_mg_tree = [
            (-1, J('weaponkit_heavy_combatmg_001'), 0x1783a519, 1, True),
            (0, J('weaponmod_heavy_combatmg_barrel_regular_01'), 0x893952cc, 1, True),
            (0, J('weaponmod_heavy_combatmg_mag_regular_01'), 0x5bf461bd, 1, True),
        ]
        jason_sg_tree = [
            (-1, J('weaponkit_shotgun_combat_001'), J('slotid_weaponkit_shotgun_combat'), 1, True),
            (0, J('weaponmod_shotgun_combat_barrel_regular_01'), J('slotid_weaponmod_shotgun_combat_barrel'), 1, True),
        ]
        jason_w = [
            (self.combatmg, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['jason'], jason_mg_tree),
            (self.shotgun, TRUNK_SLOT, 'container', 0xc0000103, 0, jason_sg_tree),
        ]
        self.b = make_save(
            lucia_w=lucia_w, jason_w=jason_w,
            lucia_ammo=[(J('ammo_thrown_grenade'), 5)],
            comp_weapons=[self.rifle, self.combatmg, self.shotgun, self.grenade],
        )

    def test_read_copyable_filters_tools_unarmed_and_unnamed(self):
        r = guns.read(self.b)
        l_copy = {x['id']: x for x in r['characters'][0]['copyable']}
        j_copy = {x['id']: x for x in r['characters'][1]['copyable']}
        self.assertEqual(set(l_copy), {fl.hexid(self.combatmg), fl.hexid(self.shotgun)})
        self.assertEqual(set(j_copy), {fl.hexid(self.rifle), fl.hexid(self.grenade)})
        self.assertEqual(j_copy[fl.hexid(self.rifle)]['parts'], 3)
        self.assertEqual(j_copy[fl.hexid(self.rifle)]['rows'], 6)  # weapon + 2 kits + 3 mods
        self.assertEqual(j_copy[fl.hexid(self.rifle)]['from'], 'lucia')
        self.assertTrue(j_copy[fl.hexid(self.rifle)]['experimental'])
        self.assertEqual(l_copy[fl.hexid(self.combatmg)]['from'], 'jason')

    def test_bidirectional_copy_preserves_custom_tree_and_normalizes_slot(self):
        out, log = savedit.apply(self.b, {'guns': {'copy': {'lucia': 'all', 'jason': 'all'}}})
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log],
                         [('Guns copied to Lucia', 'Jason', 2), ('Guns copied to Jason', 'Lucia', 2)])
        r = guns.read(out)
        self.assertEqual(r['characters'][0]['copyable'], [])
        self.assertEqual(r['characters'][1]['copyable'], [])
        # Verify Jason's copied rifle kept both kits (reward kit eq=False, _001 kit eq=True) and the unequipped custom mod!
        _, invs = guns._inventories(synth.sections(out)[M.SEC_INV])
        jv = guns._view(invs[1], 'jason')
        lv = guns._view(invs[0], 'lucia')
        j_rifle = next(x for x in jv['rows'] if x['list'] == 3 and x['item'] == self.rifle)
        self.assertEqual(j_rifle['slot'], guns.OWNED_SLOT)
        j_kits = [x for x in jv['rows'] if x['parent_guid'] == j_rifle['guid']]
        self.assertEqual(len(j_kits), 2)
        m_flag = invs[1][M.K_MAIN][guns.F]
        kit_eq = {x['item']: m_flag[x['pos']] for x in j_kits}
        self.assertEqual(kit_eq, {J('weaponkit_autorifle_assault_reward_lpn_01'): False,
                                  J('weaponkit_autorifle_assault_001'): True})
        std_kit = next(x for x in j_kits if x['item'] == J('weaponkit_autorifle_assault_001'))
        j_mods = [x for x in jv['rows'] if x['parent_guid'] == std_kit['guid']]
        self.assertEqual({x['item']: m_flag[x['pos']] for x in j_mods},
                         {J('weaponmod_autorifle_assault_barrel_regular_01'): True,
                          J('weaponmod_autorifle_assault_sight_regular_01'): True,
                          0x12345678: False})
        # Verify Lucia's copied locker shotgun was normalized to owned slot under Lucia's weapon container
        l_sg = next(x for x in lv['rows'] if x['list'] == 3 and x['item'] == self.shotgun)
        self.assertEqual(l_sg['slot'], guns.OWNED_SLOT)
        # Idempotent on re-apply
        again, log2 = savedit.apply(out, {'guns': {'copy': {'lucia': 'all', 'jason': 'all'}}})
        self.assertEqual((again, log2), (out, []))

    def test_refusals_and_copyedits(self):
        # Copying a gun the other character doesn't carry -> not_offered
        with self.assertRaises(fl.FeatureError) as e:
            guns.apply(self.b, {'copy': {'jason': [fl.hexid(J('weaponspec_pistol_service_default'))]}})
        self.assertEqual(str(e.exception), 'not_offered')
        # Requesting the same gun explicitly in both copy and experimental for the same character -> bad_request
        with self.assertRaises(fl.FeatureError) as e2:
            guns.apply(self.b, {'experimental': {'jason': [fl.hexid(self.rifle)]},
                                'copy': {'jason': [fl.hexid(self.rifle)]}})
        self.assertEqual(str(e2.exception), 'bad_request')
        # Unknown key -> bad_request
        with self.assertRaises(fl.FeatureError) as e3:
            guns.apply(self.b, {'bogus': {}})
        self.assertEqual(str(e3.exception), 'bad_request')
        # ITEM_MAX refusal
        saved_max = guns.ITEM_MAX, guns.ITEM_HEADROOM
        try:
            guns.ITEM_MAX, guns.ITEM_HEADROOM = guns.read(self.b)['characters'][1]['items'] + 1, 0
            with self.assertRaises(fl.FeatureError) as e4:
                guns.apply(self.b, {'copy': {'jason': [fl.hexid(self.rifle)]}})
            self.assertEqual(str(e4.exception), 'item_limit')
        finally:
            guns.ITEM_MAX, guns.ITEM_HEADROOM = saved_max
        # copyedits translates verified + experimental + copy cleanly between saves
        dst = make_save(lucia_w=[], jason_w=[], comp_weapons=[self.rifle, self.combatmg, self.shotgun, self.grenade])
        edits = {'guns': {
            'lucia': [fl.hexid(J('weaponspec_pistol_service_default'))],
            'experimental': {'jason': [fl.hexid(self.rifle)]},
            'copy': {'jason': [fl.hexid(self.rifle)]},         # dst Lucia lacks rifle -> skipped with not_in_save
        }}
        copied, skipped = copyedits.translate(self.b, dst, edits)
        self.assertEqual(copied['guns']['lucia'], [fl.hexid(J('weaponspec_pistol_service_default'))])
        self.assertEqual(copied['guns']['experimental']['jason'], [fl.hexid(self.rifle)])
        self.assertNotIn('copy', copied['guns'])
        self.assertEqual(skipped[0]['why'], 'not_in_save')
        self.assertEqual(copyedits.count(copied), 2)
        # When both 'copy': 'all' and 'experimental': 'all' overlap in destination, copyedits deduplicates cleanly
        copied2, skipped2 = copyedits.translate(self.b, self.b, {'guns': {'copy': {'jason': 'all'}, 'experimental': {'jason': 'all'}}})
        self.assertEqual(skipped2, [])
        self.assertEqual(set(copied2['guns']['copy']['jason']) & set(copied2['guns']['experimental']['jason']), set())


if __name__ == '__main__':
    unittest.main()
