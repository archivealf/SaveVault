"""Save Garage 1.55.0, the weapons gaps (dev_scratch/findings/vehicles-weapons.md items 1, 2 and 10):
* five shop guns on More guns, the Klose K17 MCD, AdB PD-90, Hillinger M306, Deever Tech GLR40 and Hauners H-AT RPG,
  and the Goodwin LMG 6 switched from Francisco's story kit to the shop's standard kit (gamekits.py);
* the Molotov and the Flash Grenade as thrown weapons (gundata.THROWN_155, THROWN_COLUMNS);
* grenade launcher, flare gun, Coil Shocker, RPG and speargun ammo on Missing ammo (ammo.SPECIAL);
* the 122 camos for any gun as Wardrobe and gear entries (tag anycamo, tools/gen_weaponcamos.py).
Each is written the way the saves hold it: checked here against the item database and the saves where the owner's
copies are (skipped elsewhere), and in a round trip on a game-written save that is read back."""
import collections
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import ammo
import challenges
import compendium
import featurelib as fl
import gamekits
import gundata
import guns
import gunvariants
import itemcatalog
import items
import money as M
import savedit
import weaponunlocks
from test_guns_copy_recipes import make_save
from test_guns_variants import all_weapons
from test_stash_bank_ammo import ammo_save

J = lambda x: (M.joaat(x) if isinstance(x, str) else x) & 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parent.parent
FIVE = {                                    # gun: (its name in the game, parts)
    'weaponspec_pistol_polymer_auto': ('Klose K17 MCD', 7),
    'weaponspec_smg_assault_default': ('AdB PD-90', 9),
    'weaponspec_tacrifle_marksman_default': ('Hillinger M306', 8),
    'weaponspec_launched_grenade_default': ('Deever Tech GLR40', 4),
    'weaponspec_launched_rpg_default': ('Hauners H-AT', 0),
}
GPMG = 'weaponspec_heavy_gpmg_default'
KORDELL = J('weaponkit_heavy_gpmg_character_kordell_01')
MOLOTOV, FLASH = 'weaponspec_thrown_molotov_default', 'weaponspec_thrown_flashbang_default'
CAMO_SLOT = 0x06ff21b4
CATALOG = '/home/helm/sandbox/gamefiles/work/itemdb/catalog_sp.json'
ITEMDB = pathlib.Path('/home/helm/sandbox/gamefiles/work/itemdb/catalog_sp.zmt')
TEXT = pathlib.Path('/home/helm/sandbox/gamefiles/out/text/data.rpf/data/lang/american_final.rpf')
# a player's game-written saves (20261206-175125): Jason's M306 (a loaned gun), Lucia's Molotov and Flash Grenade
GW = '/home/helm/sandbox/untrusted/gym/ex/20261206-175125/dec/sdimg_SAVEDATASARC000%d/SARC000%d'
GW1, GW2, GW0 = GW % (1, 1), GW % (2, 2), GW % (0, 0)
# saves of unknown origin, one console's GUIDs throughout, holding the five bought (weak support only)
BOUGHT = '/home/helm/projects/gta-6-save/saves/SARC0001'


def rows(b, who):
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    inv = invs[guns.NTH[who]]
    v = guns._view(inv, who)
    qty = guns._column(inv[M.K_MAIN][M.K_QTY], False)
    eq = guns._column(inv[M.K_MAIN][M.K_FLAG], True)
    kids = collections.defaultdict(list)
    for r in v['rows']:
        kids[r['parent_guid']].append(r)
    return inv, v, qty, eq, kids


def gun_tree(b, who, spec):
    """[(kit, kit slot, equipped, [(part, slot, qty, equipped)] in row order)] under the character's rows of that gun."""
    inv, v, qty, eq, kids = rows(b, who)
    out = []
    for r in v['rows']:
        if r['list'] == 3 and r['item'] == J(spec):
            for k in kids[r['guid']]:
                out.append((k['item'], k['slot'], eq[k['pos']], [(p['item'], p['slot'], qty[p['pos']], eq[p['pos']]) for p in kids[k['guid']]]))
    return out


def weapon_row(b, who, spec):
    inv, v, *_ = rows(b, who)
    W = inv[guns.K_WEAPONS]
    for r in v['rows']:
        if r['list'] == 3 and r['item'] == J(spec):
            return r['slot'], {k: (c if isinstance(c, list) else c['$data'])[r['pos']] for k, c in W.items()}, r['item'] in v['history']
    return None


def recipe(spec):
    kit, slot, parts = guns.ALL_RECIPES[spec]
    return J(kit), J(slot), [(J(p), J(s)) for p, s in parts]


class Recipes(unittest.TestCase):
    def test_the_five_and_the_gpmg(self):
        for spec, (name, n) in list(FIVE.items()) + [(GPMG, ('Goodwin LMG 6', 10))]:
            kit, slot, parts = recipe(spec)
            self.assertEqual(guns.ALL_RECIPES[spec], gamekits.RECIPES[spec])
            self.assertEqual(len(parts), n, spec)
            self.assertEqual(slot, gunvariants.KIT_SLOT[J(spec)], spec)          # the slot every kit of that gun sits in
            self.assertEqual(len({s for _, s in parts}), len(parts))              # one part per slot
            cat = next(e for e in itemcatalog.ITEMS if e['id'] == '%08x' % kit)
            self.assertEqual(cat.get('b'), 1, spec)                               # the catalogue's base kit of that gun
            self.assertNotIn(kit, weaponunlocks.VARIANT_KITS)                     # so it isn't raised as a variant
            self.assertEqual(guns._label(spec)[0], name)
            self.assertEqual(guns.rows_of(spec), 2 + n)
            for who in ('lucia', 'jason'):
                self.assertIn(spec, guns.EXPERIMENTAL[who])
                self.assertNotIn(spec, guns.OFFERED[who])                         # More guns, experimental
            self.assertIn(spec, guns.NEW_155)
        self.assertEqual(J(gunvariants.RECIPES[GPMG][0]), KORDELL)               # what it was: the story's kit, no parts
        self.assertIn(KORDELL, gunvariants.VARIANTS[J(GPMG)][1])                  # now one of its finishes

    def test_thrown(self):
        for spec, ammo_name, n, label in ((MOLOTOV, 'ammo_molotov', 5, 'Molotov'), (FLASH, 'ammo_thrown_flashbang', 3, 'Flash Grenade')):
            self.assertEqual(gundata.THROWN[spec], (ammo_name, n))
            self.assertEqual(guns.ALL_RECIPES[spec], (None, None, ()))
            self.assertEqual(guns.rows_of(spec), 2)
            self.assertEqual(guns._label(spec), (label, ''))
            for who in ('lucia', 'jason'):
                self.assertIn(spec, guns.EXPERIMENTAL[who])
        self.assertEqual(J(MOLOTOV), 0x517ab3f0)
        self.assertEqual(J(FLASH), 0x82ace2d4)
        self.assertEqual((J('ammo_molotov'), J('ammo_thrown_flashbang')), (0x5633f9d5, 0x9aaa64ac))
        self.assertEqual(gundata.EXPERIMENTAL_RECIPES.keys() & gundata.THROWN_155.keys(), set())    # still the game-row recipes only

    @unittest.skipUnless(os.path.isfile(CATALOG), "the owner's decoded item database")
    def test_against_the_item_database(self):
        with open(CATALOG, encoding='utf-8') as f:
            j = json.load(f)
        table = {}
        for e in j['5b78db8f']:
            for k in e['063fa3f2'].get('c53812ff', []):
                table[k['e9806307'] & 0xffffffff] = (k['ac2f285c'] & 0xffffffff, k['eacc67fd'], k['9ea8b8f4'],
                                                     [(m['e9806307'] & 0xffffffff, m['ac2f285c'] & 0xffffffff) for m in k['c53812ff']],
                                                     {(m['eacc67fd'], m['9ea8b8f4'], len(m['c53812ff'])) for m in k['c53812ff']})
        for spec in list(FIVE) + [GPMG]:
            kit, slot, parts = recipe(spec)
            self.assertEqual(table[kit][:4], (slot, True, 1, parts), spec)        # kit, slot and parts in the table's order
            self.assertLessEqual(table[kit][4], {(True, 1, 0)})                   # every part equipped, 1 of it, nothing under it


@unittest.skipUnless(os.path.isfile(GW2) and os.path.isfile(BOUGHT), "the saves on the owner's machine")
class GameSaves(unittest.TestCase):
    def test_m306_as_the_game_wrote_it(self):
        # Jason's M306 in the game-written save: a mission's loaned gun, but the kit and parts are the shop's
        kit, slot, parts = recipe('weaponspec_tacrifle_marksman_default')
        tree = gun_tree(open(GW2, 'rb').read(), 'jason', 'weaponspec_tacrifle_marksman_default')
        self.assertEqual(len(tree), 1)
        k, ks, keq, got = tree[0]
        self.assertEqual((k, ks, keq), (kit, slot, True))
        self.assertEqual(sorted((p, s) for p, s, _, _ in got), sorted(parts))
        self.assertTrue(all(q == 1 and e for _, _, q, e in got))

    def test_the_five_bought(self):
        b = open(BOUGHT, 'rb').read()
        for spec in FIVE:
            kit, slot, parts = recipe(spec)
            self.assertEqual(gun_tree(b, 'lucia', spec), [(kit, slot, True, [(p, s, 1, True) for p, s in parts])], spec)
            ws, cols, hist = weapon_row(b, 'lucia', spec)
            self.assertEqual((ws, cols[guns.LOCATIONS], cols[guns.SOURCES], cols[guns.ATTACH], hist),
                             (guns.OWNED_SLOT, 0, guns.INVENTORY_ID['lucia'], fl.M32, True))
        # the GPMG's standard kit beside Francisco's, with the table's 10 parts
        kit, slot, parts = recipe(GPMG)
        tree = {k: (ks, got) for k, ks, _, got in gun_tree(b, 'lucia', GPMG)}
        self.assertEqual(sorted((p, s) for p, s, _, _ in tree[kit][1]), sorted(parts))
        self.assertIn(KORDELL, tree)

    def test_thrown_as_the_game_wrote_them(self):
        b = open(GW0, 'rb').read()
        for spec in (MOLOTOV, FLASH):
            ws, cols, hist = weapon_row(b, 'lucia', spec)
            damage, x73 = gundata.THROWN_COLUMNS[spec]
            self.assertEqual((ws, cols[guns.DAMAGE], cols[guns.X73], cols[guns.LOCATIONS], cols[guns.SOURCES], hist),
                             (guns.UNOWNED_SLOT, damage, x73, guns.INVENTORY_ID['lucia'], 0, False), spec)
            self.assertEqual(gun_tree(b, 'lucia', spec), [])
        held = {a['type']: a['value'] for a in savedit.ammo(fl.Save(b).text(M.SEC_INV)) if a['inv'] == 0}
        self.assertEqual((held['molotov'], held['thrown_flashbang']), (4, 3))   # she has thrown one; the most a row holds is 5
        jason = {a['type']: a['value'] for a in savedit.ammo(fl.Save(b).text(M.SEC_INV)) if a['inv'] == 1}
        self.assertEqual(jason['molotov'], 5)
        ws, cols, hist = weapon_row(b, 'jason', MOLOTOV)
        self.assertEqual((cols[guns.DAMAGE], cols[guns.X73], cols[guns.LOCATIONS], hist), (*gundata.THROWN_COLUMNS[MOLOTOV], guns.INVENTORY_ID['jason'], False))


class Added(unittest.TestCase):
    def setUp(self):
        self.b = make_save(comp_weapons=all_weapons())

    def test_guns_added_like_bought_ones_to_the_trunk(self):
        ids = ['%08x' % J(s) for s in list(FIVE) + [GPMG]]
        before = {c['key']: {g['name']: g for g in c['experimental']} for c in guns.read(self.b)['characters']}
        for spec in list(FIVE) + [GPMG]:
            self.assertEqual((before['jason'][spec]['arrives'], before['jason'][spec]['new']), ('trunk', True), spec)
        out, log = guns.apply(self.b, {'experimental': {'jason': ids}})
        for spec in list(FIVE) + [GPMG]:
            kit, slot, parts = recipe(spec)
            self.assertEqual(gun_tree(out, 'jason', spec), [(kit, slot, True, [(p, s, 1, True) for p, s in parts])], spec)
            ws, cols, hist = weapon_row(out, 'jason', spec)
            self.assertEqual((ws, cols[guns.DAMAGE], cols[guns.X73], cols[guns.LOCATIONS], cols[guns.SOURCES], hist),
                             (guns.OWNED_SLOT, 0, 0, 0, guns.INVENTORY_ID['jason'], True))     # stored: the car's trunk
        self.assertEqual(log[0]['rows'], sum(guns.rows_of(s) for s in list(FIVE) + [GPMG]))
        again, log2 = guns.apply(out, {'experimental': {'jason': ids}})
        self.assertEqual((again, log2), (out, []))

    def test_thrown_added_carried_to_the_wheel(self):
        ids = ['%08x' % J(s) for s in (MOLOTOV, FLASH)]
        offered = {g['name']: g for g in guns.read(self.b)['characters'][0]['experimental']}
        self.assertEqual({s: (offered[s]['arrives'], offered[s]['ammo'], offered[s]['thrown']) for s in (MOLOTOV, FLASH)},
                         {MOLOTOV: ('wheel', 5, True), FLASH: ('wheel', 3, True)})
        out, log = guns.apply(self.b, {'experimental': {'lucia': ids, 'jason': ids}})
        for who in ('lucia', 'jason'):
            for spec in (MOLOTOV, FLASH):
                ws, cols, hist = weapon_row(out, who, spec)
                damage, x73 = gundata.THROWN_COLUMNS[spec]
                self.assertEqual((ws, cols[guns.DAMAGE], cols[guns.X73], cols[guns.ATTACH], cols[guns.LOCATIONS], cols[guns.SOURCES],
                                  cols[guns.FAVOURITE], hist),
                                 (guns.UNOWNED_SLOT, damage, x73, fl.M32, guns.INVENTORY_ID[who], 0, True, False))
                self.assertEqual(gun_tree(out, who, spec), [])
            held = {a['type']: a['value'] for a in savedit.ammo(fl.Save(out).text(M.SEC_INV)) if a['inv'] == guns.NTH[who]}
            self.assertEqual((held['molotov'], held['thrown_flashbang']), (5, 3))
        # the frag grenade keeps the 0 and 0 the PS5-tested 1.53.0 rows had
        out2, _ = guns.apply(self.b, {'experimental': {'jason': ['%08x' % J('weaponspec_thrown_grenade_default')]}})
        ws, cols, _ = weapon_row(out2, 'jason', 'weaponspec_thrown_grenade_default')
        self.assertEqual((cols[guns.DAMAGE], cols[guns.X73]), (0, 0))
        # copying a Molotov to the other character writes the same columns
        one, _ = guns.apply(self.b, {'experimental': {'lucia': [ids[0]]}})
        copied, _ = guns.apply(one, {'copy': {'jason': [ids[0]]}})
        self.assertEqual(weapon_row(copied, 'jason', MOLOTOV)[1][guns.DAMAGE], gundata.THROWN_COLUMNS[MOLOTOV][0])

    def test_story_gpmg_isnt_called_finish_only(self):
        tree = [(-1, KORDELL, gunvariants.KIT_SLOT[J(GPMG)], 1, True)]
        b = make_save(jason_w=[(J(GPMG), guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['jason'], tree)], comp_weapons=all_weapons())
        jason = guns.read(b)['characters'][1]
        self.assertEqual(jason['finishOnly'], [])
        self.assertIn(GPMG, [g['name'] for g in jason['experimentalOwned']])
        out, _ = guns.apply(b, {'experimental': {'jason': ['%08x' % J(GPMG)]}})
        self.assertEqual(out, b)                                                  # a gun the character has is never changed


class SpecialAmmo(unittest.TestCase):
    def test_added_and_read_back(self):
        b = ammo_save({J('ammo_pistol'): 40}, {J('ammo_launched_rpg'): 2})
        lucia = {x['type']: x for x in ammo.read(b)['characters'][0]['missing']}
        self.assertEqual({t: (x['full'], x['special']) for t, x in lucia.items() if x['special']},
                         {'launched_grenade': (12, True), 'special_flare': (5, True), 'special_stun': (12, True),
                          'launched_rpg': (5, True), 'speargun': (10, True)})
        self.assertEqual(lucia['special_stun']['label'], 'Coil Shocker charge')
        want = [lucia[t]['id'] for t in ammo.SPECIAL]
        out, log = ammo.apply(b, {'lucia': want, 'jason': 'all'})
        held = collections.defaultdict(dict)
        for a in savedit.ammo(fl.Save(out).text(M.SEC_INV)):
            held[a['inv']][a['type']] = (a['value'], a['full'], a['max'])
        for t, n in ammo.SPECIAL.items():
            self.assertEqual(held[0][t], (n, None, savedit.AMMO_MAX))           # editable as before, full load unknown
        self.assertEqual(held[1]['launched_rpg'][0], 2)                           # carried already: left alone
        self.assertEqual(ammo.read(out)['characters'][0]['missing'], [x for x in ammo.read(b)['characters'][0]['missing'] if not x['special']])
        again, log2 = ammo.apply(out, {'lucia': want, 'jason': 'all'})
        self.assertEqual((again, log2), (out, []))
        inv0 = fl.payload(fl.Save(out).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][0]
        m = inv0[M.K_MAIN]
        i = m[M.K_ITEM]['$data'].index(0x785b097b)                                 # ammo_launched_spear
        self.assertEqual((m[M.K_SLOT]['$data'][i], m[M.K_QTY]['$data'][i], m[M.K_FLAG][i]), (J('slotid_ammo'), 10, False))


class Camos(unittest.TestCase):
    def test_catalogue_entries(self):
        camos = [e for e in itemcatalog.ITEMS if e['k'] == 'camo']
        new = [e for e in camos if 'anycamo' in e['tg']]
        self.assertEqual((len(camos), len(new)), (129, 122))
        og = next(e for e in camos if e['id'] == '60b03d92')
        for e in new:
            self.assertEqual((e['l'], e['c'], e['s'], e['cat'], e['g']), (1, 'LJ', '%08x' % CAMO_SLOT, 'gear', og['g']))
            self.assertIn(e['tg'], (['game', 'anycamo'], ['edited', 'anycamo'], ['anycamo']))
            self.assertTrue(e['t'])
        self.assertEqual({e['t'] for e in new if e['tg'][0] == 'game'}, {'Desert Camo', 'Urban Zebra'})
        self.assertEqual(len({e['t'] for e in camos}), 129)
        self.assertIn('anycamo', itemcatalog.TAGS)
        for spec in list(FIVE) + [GPMG]:
            self.assertIn('%08x' % J(spec), og['g'])

    @unittest.skipUnless(ITEMDB.is_file() and TEXT.is_dir(), "the owner's game files")
    def test_built_from_the_item_database(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('gen_weaponcamos', ROOT / 'tools' / 'gen_weaponcamos.py')
        gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen)
        found = gen.camos(ITEMDB, TEXT)
        self.assertEqual(len(found), 129)
        src = (ROOT / 'engine' / 'itemcatalog.py').read_text('utf-8')
        self.assertEqual(gen.build(src, found), (src, 122))                       # --check: the catalogue is what it builds

    def test_a_camo_goes_under_the_base_kit(self):
        b = make_save(comp_weapons=all_weapons())
        gun = '%08x' % J('weaponspec_pistol_polymer_auto')
        b, _ = guns.apply(b, {'experimental': {'lucia': [gun]}})
        desert = next(e for e in itemcatalog.ITEMS if e.get('t') == 'Desert Camo' and e['k'] == 'camo')
        out, log = items.apply(b, {'add': [{'owner': 'lucia', 'item': desert['id'], 'gun': gun}]})
        (kit, _, _, parts), = gun_tree(out, 'lucia', 'weaponspec_pistol_polymer_auto')
        # 1.56.0 (GitHub #199, items.py ONE FITTED PER SLOT): the gun has no camo, so the first one is fitted, as the
        # game holds one (a slot that has a part fitted keeps it, and a second camo goes in not fitted)
        self.assertIn((int(desert['id'], 16), CAMO_SLOT, 1, True), parts)
        again, _ = items.apply(out, {'add': [{'owner': 'lucia', 'item': desert['id'], 'gun': gun}]})
        self.assertEqual(again, out)


@unittest.skipUnless(os.path.isfile(GW2), "a player's game-written saves")
class RoundTrip(unittest.TestCase):
    """The whole 1.55.0 set on a game-written save, through savedit.apply as the page sends it, then read back."""

    def test_round_trip(self):
        b = open(GW2, 'rb').read()
        r = guns.read(b)
        new = {c['key']: [g['id'] for g in c['experimental'] if g['new']] for c in r['characters']}
        self.assertTrue(new['lucia'] and new['jason'])
        miss = {c['key']: [x['id'] for x in c['missing'] if x['special']] for c in ammo.read(b)['characters']}
        gun = '%08x' % J('weaponspec_smg_assault_default')
        camo = next(e['id'] for e in itemcatalog.ITEMS if e.get('t') == 'Urban Zebra')
        edits = {'guns': {'experimental': new}, 'missingAmmo': miss,
                 'items': {'add': [{'owner': 'jason', 'item': camo, 'gun': gun}]}}
        before = guns.held_weapons(b)
        out, log = savedit.apply(b, edits)
        self.assertNotEqual(out, b)
        guns.check_kept(before, guns.held_weapons(out))                           # nothing the characters held changed
        # read back
        s0, s1 = fl.Save(b), fl.Save(out)
        self.assertEqual(len(s0.secs), len(s1.secs))
        unlock = {i for i, t in enumerate(s0.secs) if any(k in t for k in challenges._UNLOCK_KEYS)}
        allowed = {s0.index(M.SEC_INV), s0.index(M.SEC_STAT), s0.index(compendium.SEC)} | unlock
        changed = {i for i, (t0, t1) in enumerate(zip(s0.secs, s1.secs)) if t0 != t1}
        self.assertIn(s0.index(M.SEC_INV), changed)
        self.assertLessEqual(changed, allowed)                                    # inventory, compendium, 100%, unlock lists
        r2 = guns.read(out)
        for c in r2['characters']:
            owned = {g['id'] for g in c['experimentalOwned']}
            self.assertLessEqual(set(new[c['key']]), owned, c['key'])
            self.assertFalse([g for g in c['experimental'] if g['new']])
            self.assertIsNone(c['problem'])
        for c in ammo.read(out)['characters']:
            self.assertFalse([x for x in c['missing'] if x['special']])
        for who in ('lucia', 'jason'):
            for spec in list(FIVE) + [GPMG]:
                if '%08x' % J(spec) in new[who]:
                    kit, slot, parts = recipe(spec)
                    self.assertEqual(gun_tree(out, who, spec)[0][:3], (kit, slot, True), (who, spec))
                    self.assertEqual([(p, s) for p, s, q, e in gun_tree(out, who, spec)[0][3] if q == 1 and e][:len(parts)], parts)
            for spec in (MOLOTOV, FLASH):
                if '%08x' % J(spec) in new[who]:
                    self.assertEqual(weapon_row(out, who, spec)[1][guns.DAMAGE], gundata.THROWN_COLUMNS[spec][0])
        self.assertIn((int(camo, 16), CAMO_SLOT, 1, True), gun_tree(out, 'jason', 'weaponspec_smg_assault_default')[0][3])   # fitted: no camo before (1.56.0)
        # the edit again changes nothing
        again, log2 = savedit.apply(out, edits)
        self.assertEqual(again, out)


class Page(unittest.TestCase):
    def setUp(self):
        self.js = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def test_page(self):
        self.assertIn("&& !e.tg.includes('anycamo')\n", self.js)                 # Add everything leaves the new camos out
        self.assertIn('${gunNew(g)}', self.js)
        self.assertIn("g.arrives === 'wheel'", self.js)
        self.assertIn('x.special || x.nonLethal ?', self.js)                      # 1.57.0: the non-lethal types are New too

    def test_translated(self):
        texts = ['New, not tested on a PS5. Goes to the weapon wheel.', 'New, not tested on a PS5. Goes to the car’s trunk.',
                 'New camo', 'Grenade launcher ammo', 'Coil Shocker charge']
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for t in texts:
                self.assertTrue(d.get(t), (f.name, t))
                self.assertNotIn('—', d[t])


if __name__ == '__main__':
    unittest.main()
