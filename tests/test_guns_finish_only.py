"""More guns that came with only a finish (1.53.0). PS5 test of 6 Dec 2026 on the owner's "Garage and guns" save: the
Kozlov KVGA-12 and the Hillinger Heathen added by the Guns tab's Everything were not in the game ("the guns didnt work
i didnt see them"), while the garage edits of the same save were. Their recipe (and that of five more) was one reward,
ex-con, import or featured finish equipped under the gun, no parts: a shape no game-written save shows for a gun the
shop sells. They now get the shop's default kit and its parts from the game's item database (gamekits.py), the shape a
player's game-written saves hold the Girardi ES18 and Scorpio Akulus in, and guns.read() names a gun a save still holds
the old way (finishOnly). The item database and the saves are only read where the owner's copies are (skipped
elsewhere)."""
import collections
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import gamekits
import gunvariants
import guns
import itemcatalog
import money as M
import savedit
from test_guns_copy_recipes import make_save
from test_guns_keep_rewards import everything
from test_guns_variants import all_weapons

J = lambda x: (M.joaat(x) if isinstance(x, str) else x) & 0xffffffff
SEVEN = {                      # gun: its name in the game
    'weaponspec_shotgun_auto_default': 'Kozlov KVGA-12',
    'weaponspec_autorifle_bullpup_default': 'Hillinger Heathen',
    'weaponspec_pistol_military_burst': 'Girardi ES18',
    'weaponspec_revolver_heavy_default': 'Scorpio Akulus',
    'weaponspec_shotgun_assault_default': 'Goodwin Comshot 12',
    'weaponspec_sniper_heavy_default': 'Fairview FF-50',
    'weaponspec_sniper_hunter_adv': 'Shrewsbury SMS-01',
}
KOZLOV, HEATHEN = 'weaponspec_shotgun_auto_default', 'weaponspec_autorifle_bullpup_default'
CATALOG = '/home/helm/sandbox/gamefiles/work/itemdb/catalog_sp.json'
# a player's game-written saves (one console's GUIDs throughout) holding the Girardi ES18 and the Scorpio Akulus bought
PLAYER = '/home/helm/sandbox/untrusted/gym/ex/20261206-175125/dec/sdimg_SAVEDATASARC0002/SARC0002'
# the owner's PS5 test of 6 Dec 2026: the console's save before the edit, the edit as the page sent it, and the save as sent
R2 = '/home/helm/sandbox/release-153-ps5-r2/work'
ORIGINAL = R2 + '/orig/sdimg_SAVEDATASARC0002/dec/sdimg_SAVEDATASARC0002/SARC0002'
TESTED = R2 + '/console/sdimg_SAVEDATASARC0002/dec/sdimg_SAVEDATASARC0002/SARC0002'
EDIT = '/home/helm/sandbox/release-153-ps5/upload/sdimg_SAVEDATASARC0002.edit.json'


def tree(b, who, spec):
    """[(kit, equipped, [(part, equipped)])] under the character's rows of that gun."""
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    inv = invs[guns.NTH[who]]
    v = guns._view(inv, who)
    eq = guns._column(inv[M.K_MAIN][M.K_FLAG], True)
    kids = collections.defaultdict(list)
    for r in v['rows']:
        kids[r['parent_guid']].append(r)
    out = []
    for r in v['rows']:
        if r['list'] == 3 and r['item'] == J(spec):
            for k in kids[r['guid']]:
                out.append((k['item'], eq[k['pos']], sorted((p['item'], eq[p['pos']]) for p in kids[k['guid']])))
    return out


def old_shape_save():
    """Jason holding the Kozlov the way 1.40 to 1.53.0 added it: the Final Chapter kit equipped, nothing else."""
    kozlov = [(-1, gamekits.FINISH_ONLY_BEFORE[J(KOZLOV)], gunvariants.KIT_SLOT[J(KOZLOV)], 1, True)]
    jw = [(J(KOZLOV), guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['jason'], kozlov)]
    return make_save(jason_w=jw, comp_weapons=all_weapons())


class Recipes(unittest.TestCase):
    def test_the_seven_have_the_shops_kit(self):
        for spec, name in SEVEN.items():
            kit, slot, parts = guns.ALL_RECIPES[spec]
            self.assertEqual((kit, slot, parts), gamekits.RECIPES[spec])
            self.assertEqual(slot, gunvariants.KIT_SLOT[J(spec)], spec)          # the slot every kit of that gun sits in
            cat = next(e for e in itemcatalog.ITEMS if e['id'] == '%08x' % kit)
            self.assertEqual(cat.get('b'), 1, spec)                               # the catalogue's base kit of that gun
            self.assertIn('%08x' % J(spec), cat['g'])
            self.assertNotIn(kit, gunvariants.VARIANTS[J(spec)][1])               # not one of its finishes
            self.assertGreaterEqual(len(parts), 5)
            self.assertEqual(len({s for _, s in parts}), len(parts))              # one part per slot
            self.assertEqual(gamekits.LABELS[J(spec)], name)
            self.assertEqual(guns._label(spec)[0], name)
            self.assertEqual(guns.rows_of(spec), 2 + len(parts))
            for who in ('lucia', 'jason'):
                self.assertIn(spec, guns.EXPERIMENTAL[who])

    def test_the_old_recipe_was_the_finish(self):
        for spec in SEVEN:
            old = gunvariants.RECIPES[spec]
            self.assertEqual((J(old[0]), old[2]), (gamekits.FINISH_ONLY_BEFORE[J(spec)], ()))

    def test_five_match_the_catalogue(self):
        # the Wardrobe and gear catalogue took the same kit and parts from saves for five; for the ES18 and the SMS-01 it
        # has an editor's rows (the item database, and the player's game-written ES18, have the parts gamekits has)
        for spec in SEVEN:
            kit, slot, parts = gamekits.RECIPES[spec]
            g = itemcatalog.GUNS['%08x' % J(spec)]
            self.assertEqual((g['kit'], g['ks']), ('%08x' % kit, '%08x' % slot))
            same = sorted(tuple(p) for p in g['p']) == sorted(('%08x' % a, '%08x' % b) for a, b in parts)
            self.assertEqual(same, spec not in ('weaponspec_pistol_military_burst', 'weaponspec_sniper_hunter_adv'), spec)

    @unittest.skipUnless(os.path.isfile(CATALOG), "the owner's decoded item database")
    def test_against_the_item_database(self):
        with open(CATALOG, encoding='utf-8') as f:
            j = json.load(f)
        table = {}
        for e in j['5b78db8f']:
            for k in e['063fa3f2'].get('c53812ff', []):
                table[k['e9806307'] & 0xffffffff] = (k['ac2f285c'] & 0xffffffff, k['eacc67fd'],
                                                     [(m['e9806307'] & 0xffffffff, m['ac2f285c'] & 0xffffffff) for m in k['c53812ff']],
                                                     {(m['eacc67fd'], m['9ea8b8f4']) for m in k['c53812ff']})
        for spec in SEVEN:
            kit, slot, parts = gamekits.RECIPES[spec]
            self.assertEqual(table[kit][:3], (slot, True, list(parts)), spec)
            self.assertEqual(table[kit][3], {(True, 1)})                         # every part equipped, 1 of it

    @unittest.skipUnless(os.path.isfile(PLAYER), "a player's game-written saves")
    def test_a_game_written_save_holds_two_of_them_so(self):
        b = open(PLAYER, 'rb').read()
        for spec in ('weaponspec_pistol_military_burst', 'weaponspec_revolver_heavy_default'):
            kit, _, parts = gamekits.RECIPES[spec]
            for who in ('lucia', 'jason'):
                self.assertEqual(tree(b, who, spec), [(kit, True, sorted((p, True) for p, _ in parts))], (spec, who))


class Added(unittest.TestCase):
    def setUp(self):
        self.b = make_save(comp_weapons=all_weapons())

    def test_added_like_a_bought_gun(self):
        out, log = guns.apply(self.b, {'experimental': {'jason': ['%08x' % J(s) for s in SEVEN]}})
        for spec in SEVEN:
            kit, _, parts = gamekits.RECIPES[spec]
            self.assertEqual(tree(out, 'jason', spec), [(kit, True, sorted((p, True) for p, _ in parts))], spec)
        c = next(x for x in guns.read(out)['characters'] if x['key'] == 'jason')
        self.assertEqual(c['finishOnly'], [])
        self.assertTrue({'%08x' % J(s) for s in SEVEN} <= {g['id'] for g in c['experimentalOwned']})

    def test_every_finish_goes_beside_it_not_in_use(self):
        out, _ = savedit.apply(self.b, {'guns': everything(self.b)})
        for who in ('lucia', 'jason'):
            for spec in SEVEN:
                kit = gamekits.RECIPES[spec][0]
                t = tree(out, who, spec)
                self.assertEqual([k for k, on, _ in t if on], [kit], (who, spec))  # the shop's kit is the one in use
                finish = gamekits.FINISH_ONLY_BEFORE[J(spec)]
                self.assertIn((finish, False, []), t, (who, spec))

    def test_their_parts_fit_now(self):
        # the 1.53.0 PS5 edit: Everything plus every attachment of every gun it adds; 1.52.1 had to leave these out
        gch = everything(self.b)
        add = []
        for who in ('lucia', 'jason'):
            for spec in SEVEN:
                g = '%08x' % J(spec)
                factory = {p[0] for p in itemcatalog.GUNS[g]['p']}
                add += [{'owner': who, 'item': e['id'], 'gun': g} for e in itemcatalog.ITEMS
                        if g in (e.get('g') or []) and e['k'] in ('attachment', 'camo', 'finish') and e['id'] not in factory
                        and ('L' if who == 'lucia' else 'J') in e['c']]
        self.assertGreater(len(add), 100)
        out, log = savedit.apply(self.b, {'guns': gch, 'items': {'add': add}})
        self.assertFalse([x for x in log if x.get('step') == 'no_base_kit'])
        for x in add[:20]:
            spec = next(s for s in SEVEN if '%08x' % J(s) == x['gun'])
            under = {p for k, on, ps in tree(out, x['owner'], spec) if on for p, _ in ps}
            self.assertIn(int(x['item'], 16), under, x)


class HeldTheOldWay(unittest.TestCase):
    def setUp(self):
        self.b = old_shape_save()

    def test_read_names_it(self):
        c = next(x for x in guns.read(self.b)['characters'] if x['key'] == 'jason')
        self.assertEqual([(g['id'], g['label'], g['finish']) for g in c['finishOnly']],
                         [('62315124', 'Kozlov KVGA-12', '79e5735b')])
        self.assertNotIn('62315124', [g['id'] for g in c['experimental']])        # held, so not offered again
        self.assertIn('62315124', [g['id'] for g in c['experimentalOwned']])
        self.assertEqual(next(x for x in guns.read(self.b)['characters'] if x['key'] == 'lucia')['finishOnly'], [])

    def test_everything_leaves_it_as_it_is(self):
        before = guns.held_weapons(self.b)
        out, _ = savedit.apply(self.b, {'guns': everything(self.b)})
        guns.check_kept(before, guns.held_weapons(out))                          # strict: the row and its finish unchanged
        self.assertEqual(tree(out, 'jason', KOZLOV), tree(self.b, 'jason', KOZLOV))


class Page(unittest.TestCase):
    ROOT = pathlib.Path(__file__).resolve().parents[1]
    TEXTS = ['Lucia: these guns may not work in the game', 'Jason: these guns may not work in the game',
             'An earlier version of Save Garage added them with only a finish and no standard kit, a way the game never '
             'writes a gun. Look for them in your car’s trunk first. Save Garage never changes a gun a character already has, '
             'so if they aren’t there, open a download from before that edit under Earlier downloads and add them again there.',
             'The Kozlov KVGA-{0}, Hillinger Heathen, Girardi ES18, Scorpio Akulus, Goodwin Comshot {1}, Fairview FF-{2} and '
             'Shrewsbury SMS-{3} now come with the gun shop’s standard kit and parts, as the game sells them. Earlier versions '
             'gave them only a finish. Not confirmed on a PS5 yet: in a test, a Kozlov KVGA-{4} added for Lucia wasn’t found '
             'in her car’s trunk.']

    def test_the_page_names_them(self):
        js = (self.ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('c.finishOnly', js)
        self.assertIn(': these guns may not work in the game', js)
        self.assertIn(self.TEXTS[2], js)

    def test_translated(self):
        for f in sorted((self.ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (f.name, t[:40]))
                self.assertNotIn('\u2014', d[t])


@unittest.skipUnless(all(os.path.isfile(p) for p in (ORIGINAL, TESTED, EDIT)), "the owner's PS5 test saves")
class OwnersTest(unittest.TestCase):
    def test_the_save_that_was_tested_holds_them_the_old_way(self):
        G = guns.read(open(TESTED, 'rb').read())
        for c in G['characters']:
            self.assertEqual(sorted(g['label'] for g in c['finishOnly']), sorted(SEVEN.values()), c['key'])

    def test_the_same_edit_now(self):
        b = open(ORIGINAL, 'rb').read()
        edit = json.load(open(EDIT, encoding='utf-8'))
        before = guns.held_weapons(b)
        out, log = savedit.apply(b, edit)
        guns.check_kept(before, guns.held_weapons(out))
        self.assertFalse([x for x in log if x.get('step') == 'no_base_kit'])     # 1.53.0 left 170 parts out per character
        for c in guns.read(out)['characters']:
            self.assertEqual(c['finishOnly'], [], c['key'])
            self.assertLessEqual(c['items'], M.ITEM_LIMIT)
        for who in ('lucia', 'jason'):
            for spec in (KOZLOV, HEATHEN):
                kit = gamekits.RECIPES[spec][0]
                inuse = [(k, len(ps)) for k, on, ps in tree(out, who, spec) if on]
                self.assertEqual(len(inuse), 1)
                self.assertEqual(inuse[0][0], kit)
                self.assertGreater(inuse[0][1], len(gamekits.RECIPES[spec][2]))   # its parts and the picked attachments


if __name__ == '__main__':
    unittest.main()
