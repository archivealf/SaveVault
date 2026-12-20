"""Weapon finishes (variants), extra parts, the guns the reference saves add, and discovery (gunvariants.py + guns.py),
on synthetic saves only:
- gunvariants holds hashes only (32-bit numbers, names of items and slots), every finish sits in its gun's kit slot, the
  named-only finishes are never also seen ones, extra parts sit under the gun's default kit and are not default parts;
- the new recipes add as the shapes the game writes (kit and parts, one finish, bare weapon row) and pass guns.py's own checks;
- variants / mods add exactly the missing kit and part rows under guns a character has (1, not equipped), nothing else
  changes, applying twice changes nothing, and a gun whose kit rows sit in another slot is left alone;
- discover marks the weapons and finishes the saves list (and, with 'named', the finishes only the game's text names), never
  the guns no compendium lists; a wrong row written is refused (verify_failed); the item limit is enforced."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import compendium
import featurelib as fl
import gundata
import gunvariants
import guns
import money as M
import savedit
from test_guns_copy_recipes import make_save

J = M.joaat
M32 = 0xffffffff
FINISH_GUN = 'weaponspec_pistol_polymer_default'            # has finishes and extra parts in the reference saves
COMBAT_MG = 'weaponspec_heavy_combatmg_default'
BARE = 'weaponspec_melee_knuckle_default'
STORY = 'weaponspec_melee_bat_metal'           # a story kit and no parts (the GPMG's, until 1.55.0 gave it the shop's kit)


def h(x):
    return J(x) if isinstance(x, str) else x


def all_weapons():
    return [J(sp) for sp in set(guns.ALL_RECIPES) | set(gundata.THROWN)] + [k for _, ks in gunvariants.VARIANTS.values() for k in ks]


def rows_under(out, who, weapon):
    """[(item, slot, qty, equipped, [children...])] of the kit rows under a weapon row and the parts under each kit."""
    s = fl.Save(out)
    inv = fl.payload(s.text(guns.SEC), guns.SEC)[guns.K_INVS][guns.NTH[who]]
    view = guns._view(inv, who)
    qty = guns._column(inv[M.K_MAIN][guns.Q], False)
    flag = guns._column(inv[M.K_MAIN][guns.F], True)
    by_parent = {}
    for r in view['rows']:
        by_parent.setdefault(r['parent_guid'], []).append(r)
    wr = next(r for r in view['rows'] if r['list'] == 3 and r['item'] == J(weapon) and r['slot'] == guns.OWNED_SLOT)

    def node(r):
        return (r['item'], r['slot'], qty[r['pos']], flag[r['pos']], sorted(node(c) for c in by_parent.get(r['guid'], ())))
    return sorted(node(c) for c in by_parent.get(wr['guid'], ()))


class Data(unittest.TestCase):
    def test_hashes_only(self):
        def ok(x):
            self.assertIsInstance(x, int)
            self.assertTrue(0 <= x <= M32, x)
        for sp, (kit, ks, mods) in gunvariants.RECIPES.items():
            self.assertTrue(sp.startswith('weaponspec_'), sp)
            self.assertNotIn(sp, gundata.ALL_RECIPES)
            if kit is None:
                self.assertEqual((ks, mods), (None, ()))
                continue
            ok(h(kit)), ok(h(ks))
            for m, s in mods:
                ok(h(m)), ok(h(s))
        for sp, ks in gunvariants.KIT_SLOT.items():
            ok(sp), ok(ks)
        for sp, (ks, kits) in gunvariants.VARIANTS.items():
            self.assertEqual(ks, gunvariants.KIT_SLOT[sp])
            self.assertEqual(len(set(kits)), len(kits))
            for k in kits:
                ok(k)
        for sp, kits in gunvariants.NAMED_VARIANTS.items():
            self.assertIn(sp, gunvariants.KIT_SLOT)
            self.assertFalse(set(kits) & set(gunvariants.VARIANTS.get(sp, (0, ()))[1]), 'named and seen overlap')
            for k in kits:
                ok(k)
        for sp, (kit, mods) in gunvariants.EXTRA_MODS.items():
            ok(sp), ok(kit)
            self.assertEqual(len(set(mods)), len(mods))
            for m, s in mods:
                ok(m), ok(s)
        for x in gunvariants.DISCOVERED:
            ok(x)

    def test_extra_mods_sit_under_the_default_kit_and_are_not_default_parts(self):
        for sp, (kit, mods) in gunvariants.EXTRA_MODS.items():
            kit_r, _, default = guns.ALL_RECIPES[next(n for n in guns.ALL_RECIPES if J(n) == sp)]
            self.assertEqual(kit, h(kit_r))
            self.assertFalse({m for m, _ in mods} & {h(m) for m, _ in default})

    def test_finishes_are_not_default_kits(self):
        for sp, (ks, kits) in gunvariants.VARIANTS.items():
            name = next((n for n in guns.ALL_RECIPES if J(n) == sp), None)
            if name and guns.ALL_RECIPES[name][0] is not None:
                default = h(guns.ALL_RECIPES[name][0])
                if default in kits:
                    # a story-given gun's one finish is its recipe kit
                    self.assertEqual(guns.ALL_RECIPES[name][2], ())

    def test_every_finish_count(self):
        seen = sum(len(k) for _, k in gunvariants.VARIANTS.values())
        named = sum(len(k) for k in gunvariants.NAMED_VARIANTS.values())
        self.assertGreaterEqual(seen, 80)
        self.assertGreaterEqual(seen + named, 120)

    def test_recipes_merge_into_guns(self):
        for sp in gunvariants.RECIPES:
            self.assertIn(sp, guns.EXPERIMENTAL['lucia'])
            self.assertIn(sp, guns.EXPERIMENTAL['jason'])
            self.assertNotIn(sp, guns.OFFERED['lucia'])
            self.assertEqual(guns.rows_of(sp), guns._recipe_plan(sp, 'experimental')['rows'])


class NewRecipes(unittest.TestCase):
    def setUp(self):
        self.b = make_save(comp_weapons=all_weapons())

    def test_new_recipe_shapes(self):
        ids = [fl.hexid(J(x)) for x in (COMBAT_MG, BARE, STORY)]
        out, log = guns.apply(self.b, {'experimental': {'lucia': ids}})
        self.assertEqual(log[0]['rows'], guns.rows_of(COMBAT_MG) + 1 + guns.rows_of(STORY))
        heavy = rows_under(out, 'lucia', COMBAT_MG)
        self.assertEqual(len(heavy), 1)                                    # the default kit, equipped, with its ten parts
        self.assertEqual(len(heavy[0][4]), 10)
        self.assertTrue(heavy[0][3] and all(c[3] for c in heavy[0][4]))
        self.assertEqual(rows_under(out, 'lucia', BARE), [])               # a bare weapon row
        story = rows_under(out, 'lucia', STORY)                            # one finish, equipped, no parts
        self.assertEqual([(len(s[4]), s[2], s[3]) for s in story], [(0, 1, True)])
        out2, log2 = guns.apply(out, {'experimental': {'lucia': ids}})
        self.assertEqual((out2, log2), (out, []))                          # idempotent

    def test_all_new_recipes_add_in_one_go(self):
        out, log = guns.apply(self.b, {'experimental': {'jason': 'all'}, 'lucia': 'all'})
        r = guns.read(out)
        self.assertEqual([c['experimental'] for c in r['characters']][1], [])


class Finishes(unittest.TestCase):
    def setUp(self):
        self.b = make_save(comp_weapons=all_weapons())
        self.b, _ = guns.apply(self.b, {'experimental': {'lucia': [fl.hexid(J(FINISH_GUN)), fl.hexid(J(COMBAT_MG)), fl.hexid(J(STORY))]}})

    def test_variants_and_mods_added_exactly(self):
        before = guns.read(self.b)['characters'][0]['items']
        out, log = guns.apply(self.b, {'variants': {'lucia': 'all'}, 'mods': {'lucia': 'all'}})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['character'], 'lucia')
        kits = [k for _, ks in [gunvariants.VARIANTS.get(J(FINISH_GUN), (0, ()))] for k in ks]
        under = rows_under(out, 'lucia', FINISH_GUN)
        got = {u[0]: u for u in under}
        for k in kits:
            self.assertEqual(got[k][1:4], (gunvariants.KIT_SLOT[J(FINISH_GUN)], 1, False), k)
            self.assertEqual(got[k][4], [])
        em = gunvariants.EXTRA_MODS[J(FINISH_GUN)]
        default_kit = [u for u in under if u[0] == h(em[0])][0]
        have = {(m[0], m[1]): m for m in default_kit[4]}
        fitted = {m[1] for m in default_kit[4] if m[3] and (m[0], m[1]) not in set(em[1])}   # the default parts' slots
        first = {}
        for m, s in em[1]:                       # 1.56.0 (GitHub #199): the first part for a slot with nothing fitted is fitted
            first.setdefault(s, m)
            self.assertEqual(have[(m, s)][2:4], (1, s not in fitted and first[s] == m), (m, s))
        self.assertEqual(len(default_kit[4]), len(guns.ALL_RECIPES[FINISH_GUN][2]) + len(em[1]))
        self.assertEqual(log[0]['rows'], log[0]['variants'] + log[0]['mods'])
        self.assertEqual(guns.read(out)['characters'][0]['items'], before + log[0]['rows'])
        self.assertEqual(log[0]['items'], [before, before + log[0]['rows']])
        # applying again adds nothing, and Jason (who has none of these guns) is untouched
        self.assertEqual(guns.apply(out, {'variants': {'lucia': 'all'}, 'mods': {'lucia': 'all'}}), (out, []))
        self.assertEqual(guns.apply(self.b, {'variants': {'jason': 'all'}, 'mods': {'jason': 'all'}}), (self.b, []))

    def test_variants_only_and_picked_guns(self):
        gun_id = fl.hexid(J(FINISH_GUN))
        out, log = guns.apply(self.b, {'variants': {'lucia': [gun_id]}})
        self.assertEqual(log[0]['mods'], 0)
        self.assertEqual(log[0]['guns'], [gun_id])
        under = rows_under(out, 'lucia', FINISH_GUN)
        self.assertEqual(len(under), 1 + len(gunvariants.VARIANTS[J(FINISH_GUN)][1]))
        # the kit's parts are unchanged
        default_kit = [u for u in under if u[0] == h(guns.ALL_RECIPES[FINISH_GUN][0])][0]
        self.assertEqual(len(default_kit[4]), len(guns.ALL_RECIPES[FINISH_GUN][2]))
        # other guns got none
        self.assertEqual(len(rows_under(out, 'lucia', COMBAT_MG)), 1)

    def test_story_gun_gets_finishes_but_no_parts(self):
        out, log = guns.apply(self.b, {'variants': {'lucia': 'all'}, 'mods': {'lucia': 'all'}})
        self.assertNotIn(J(STORY), gunvariants.EXTRA_MODS)
        story = rows_under(out, 'lucia', STORY)
        self.assertTrue(all(s[4] == [] for s in story))

    def test_other_kit_slot_left_alone(self):
        """A gun whose kit rows sit in a slot other than the gun's known kit slot isn't given finishes."""
        orig = dict(gunvariants.KIT_SLOT)
        try:
            gunvariants.KIT_SLOT[J(FINISH_GUN)] = 0x12345678
            out, log = guns.apply(self.b, {'variants': {'lucia': [fl.hexid(J(FINISH_GUN))]}})
            self.assertEqual((out, log), (self.b, []))
        finally:
            gunvariants.KIT_SLOT.clear()
            gunvariants.KIT_SLOT.update(orig)

    def test_bad_choices(self):
        for bad in ({'variants': 'all'}, {'variants': {'bob': 'all'}}, {'variants': {'lucia': 'nope'}},
                    {'mods': {'lucia': ['zz']}}, {'named': 'yes'}, {'complete': 1}, {'variants': {'lucia': [1]}}):
            with self.assertRaises(fl.FeatureError) as e:
                guns.apply(self.b, bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)

    def test_item_limit(self):
        n = guns.read(self.b)['characters'][0]['items']
        old = guns.ITEM_MAX, guns.ITEM_HEADROOM
        try:
            guns.ITEM_MAX, guns.ITEM_HEADROOM = n + 3, 0
            with self.assertRaises(fl.FeatureError) as e:
                guns.apply(self.b, {'variants': {'lucia': 'all'}})
            self.assertEqual(str(e.exception), 'item_limit')
        finally:
            guns.ITEM_MAX, guns.ITEM_HEADROOM = old

    def test_wrong_row_is_refused(self):
        real = M.RowBatch.add_row                       # 1.53.0: the rows go in through money.RowBatch

        def bad_add(batch, parent_idx, item, slot, qty, equipped=False):
            return real(batch, parent_idx, item, slot, 2, equipped=equipped)
        M.RowBatch.add_row = bad_add
        try:
            with self.assertRaises(fl.FeatureError) as e:
                guns.apply(self.b, {'variants': {'lucia': 'all'}})
            self.assertEqual(str(e.exception), 'verify_failed')
        finally:
            M.RowBatch.add_row = real

    def test_read_reports_what_is_left(self):
        c = guns.read(self.b)['characters'][0]
        self.assertGreater(c['finishes']['variants'], 0)
        self.assertGreater(c['finishes']['mods'], 0)
        self.assertEqual(c['finishes']['rows'], c['finishes']['variants'] + c['finishes']['mods'])
        out, _ = guns.apply(self.b, {'variants': {'lucia': 'all'}, 'mods': {'lucia': 'all'}})
        c2 = guns.read(out)['characters'][0]
        self.assertEqual((c2['finishes']['variants'], c2['finishes']['mods'], c2['finishes']['rows']), (0, 0, 0))
        self.assertEqual(c2['finishes']['named'], c['finishes']['named'])        # the named-only ones are still there


class Discovery(unittest.TestCase):
    def setUp(self):
        self.b = make_save(comp_weapons=[])

    def listed(self, out):
        return {x for x, _ in compendium._lists(fl.Save(out).text(compendium.SEC)).get(compendium.T_WEAPONS, [])}

    def test_discover_marks_every_listed_weapon_and_finish(self):
        out, log = guns.apply(self.b, {'discover': True})
        found = self.listed(out)
        self.assertTrue(found >= gunvariants.DISCOVERED & {c['hash'] for c in compendium.CANDIDATES[compendium.T_WEAPONS]})
        self.assertTrue(any(x['what'] == 'completion' and x.get('step') == 'compendium' for x in log))
        self.assertEqual(guns.apply(out, {'discover': True}), (out, []))           # again: nothing

    def test_named_only_finishes_need_named(self):
        unseen = {k for ks in gunvariants.NAMED_VARIANTS.values() for k in ks} - gunvariants.DISCOVERED   # in no save at all
        self.assertGreaterEqual(len(unseen), 30)
        out, _ = guns.apply(self.b, {'discover': True})
        self.assertFalse(unseen & self.listed(out))
        out2, _ = guns.apply(self.b, {'discover': True, 'named': True})
        self.assertTrue(unseen <= self.listed(out2))

    def test_never_lists_guns_no_compendium_lists(self):
        out, _ = guns.apply(self.b, {'experimental': {'lucia': [fl.hexid(J(BARE))]}, 'discover': True, 'named': True})
        for sp in gunvariants.RECIPES:
            if J(sp) in guns.UNLISTED:
                self.assertNotIn(J(sp), self.listed(out), sp)
        self.assertIn(J('weaponspec_special_stungun_default'), guns.UNLISTED)

    def test_added_gun_and_finishes_are_discovered(self):
        out, log = guns.apply(self.b, {'experimental': {'lucia': [fl.hexid(J(FINISH_GUN))]}, 'variants': {'lucia': 'all'}})
        found = self.listed(out)
        self.assertIn(J(FINISH_GUN), found)
        for k in gunvariants.VARIANTS[J(FINISH_GUN)][1]:
            if k in {c['hash'] for c in compendium.CANDIDATES[compendium.T_WEAPONS]}:
                self.assertIn(k, found)

    def test_read_reports_discovery(self):
        d = guns.read(self.b)['discover']
        self.assertGreater(d['missing'], 100)
        out, _ = guns.apply(self.b, {'discover': True})
        self.assertEqual(guns.read(out)['discover']['missing'], 0)


class Complete(unittest.TestCase):
    def test_complete_gives_every_gun_finish_and_part(self):
        b = make_save(comp_weapons=[])
        out, log = guns.apply(b, {'complete': True})
        r = guns.read(out)
        for c in r['characters']:
            self.assertEqual((c['offered'], c['experimental']), ([], []))
            self.assertEqual((c['finishes']['variants'], c['finishes']['mods']), (0, 0))
        self.assertEqual(r['discover']['missing'], 0)
        self.assertEqual(guns.apply(out, {'complete': True}), (out, []))
        # Lucia has the finishes of every gun she was given
        self.assertEqual(len(rows_under(out, 'lucia', FINISH_GUN)), 1 + len(gunvariants.VARIANTS[J(FINISH_GUN)][1]))

    def test_complete_through_savedit(self):
        b = make_save(comp_weapons=[])
        out, log = savedit.apply(b, {'guns': {'complete': True}})
        self.assertEqual(out, guns.apply(b, {'complete': True})[0])
        self.assertTrue(any(x['what'] == 'guns' for x in log))


if __name__ == '__main__':
    unittest.main()
