"""Fix the inventory (engine/invrepair.py, Wardrobe and gear, 1.49.0): an inventory another tool left with a row written
twice, exactly alike, or an Items entry listed twice is repaired by keeping the first and taking out the copies; any
other broken rule is named and left alone. Synthetic saves (test_consumables' inventories, nothing from a real save),
plus, when the owner's save is on this computer, copies made in it and taken out again."""
import copy
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import featurelib as fl
import guns
import invrepair as R
import money as M
import savedit
import test_consumables as tc

REAL = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005'


def build(lucia_inv, jason_inv=None):
    invs = [lucia_inv, jason_inv or tc.inventory('jason', {tc.ADRENALINE: 1})]
    txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    return synth.container([(M.SEC_INV, txt), (M.SEC_STAT, synth.stats_section([('int32', 'numused', 'adrenaline', 'story000', 4)]))])


def clean():
    return tc.inventory('lucia', {tc.ZOMBIX: 2, tc.CIGARETTES: 40})


def copy_row(inv, pos, items=True):
    """The main list's row pos written again at the end, as a tool that copies a row would (Items listing it too)."""
    inv = copy.deepcopy(inv)
    m = inv[M.K_MAIN]
    for k, v in m.items():
        vals = v if isinstance(v, list) else v['$data']
        vals.append(vals[pos])
    if items:
        inv[M.K_ITEMS]['$data'].append(((len(m[M.K_GUID]['$data']) - 1) << 4) | 1)
    return inv


def repeat_item(inv, i):
    inv = copy.deepcopy(inv)
    inv[M.K_ITEMS]['$data'].insert(i + 1, inv[M.K_ITEMS]['$data'][i])
    return inv


def lucia(b):
    return fl.payload(fl.Save(b).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][0]


def state(b, who='lucia'):
    return next(c for c in R.read(b)['characters'] if c['key'] == who)


class Read(unittest.TestCase):
    def test_clean(self):
        c = state(build(clean()))
        self.assertEqual((c['state'], c['problems'], c['changes']), ('ok', {}, None))

    def test_a_row_written_twice(self):
        c = state(build(copy_row(clean(), 3)))
        self.assertEqual((c['state'], c['problems'], c['changes']),
                         ('repairable', {'duplicate_rows': 1}, {'rows': 1, 'items': 0, 'orphans': 0, 'reparented': 0}))

    def test_an_item_listed_twice(self):
        c = state(build(repeat_item(clean(), 2)))
        self.assertEqual((c['state'], c['problems']), ('repairable', {'items_listed_twice': 1}))

    def test_the_wardrobe_refuses_it_until_repaired(self):
        import items
        r = items.read(build(repeat_item(clean(), 2)))
        self.assertEqual(r['characters'][0]['problem'], 'inventory_damaged')

    def test_others_are_named_not_repaired(self):
        inv = copy_row(clean(), 3)
        inv[M.K_MAIN][M.K_QTY]['$data'][-1] += 1                    # the copy differs now: one GUID, two rows
        c = state(build(inv))
        self.assertEqual((c['state'], c['problems']), ('damaged', {'guid_twice': 1}))
        inv = clean()
        inv[M.K_ITEMS]['$data'].append((40 << 4) | 1)               # an entry with no row
        self.assertEqual(state(build(inv))['problems'], {'items_unknown': 1})
        inv = clean()
        inv[M.K_ITEMS]['$data'].pop(1)                              # a row Items doesn't list
        self.assertEqual(state(build(inv))['problems'], {'items_missing': 1})
        inv = clean()
        inv[M.K_PARENTS]['$data'].append(12345)                     # a parent entry with nothing under it
        self.assertEqual(state(build(inv))['problems'], {'parent_unused': 1})
        inv = clean()
        inv[M.K_MAIN][M.K_PARENT]['$data'][2] = 9                   # a parent index outside ParentGuids
        self.assertEqual(state(build(inv))['problems'], {'parent_dangling': 1})
        inv = clean()
        inv[M.K_PARENTS]['$data'][1] = 12345                        # a parent entry at a GUID no row has
        self.assertEqual(state(build(inv))['problems'], {'parent_dangling': 4})
        inv = clean()
        inv[M.K_PARENTS]['$data'].append(inv[M.K_PARENTS]['$data'][0])
        self.assertIn('parents_twice', state(build(inv))['problems'])


class Apply(unittest.TestCase):
    def test_copy_taken_out_the_first_kept(self):
        b = build(copy_row(clean(), 3))
        out, log = R.apply(b, {'characters': ['lucia']})
        self.assertEqual(lucia(out), lucia(build(clean())))         # exactly the inventory before the copy
        self.assertEqual(state(out)['state'], 'ok')
        self.assertEqual((log[0]['rows'], log[0]['items'], log[0]['experimental']), (1, 0, True))
        guns._view(lucia(out), 'lucia')                             # every rule kept

    def test_a_copy_in_the_middle_renumbers_items(self):
        inv = copy_row(clean(), 1)
        # move the copy's Items entry to the front, then repeat an entry: both repaired, the order of the rest kept
        it = inv[M.K_ITEMS]['$data']
        it.insert(0, it.pop())
        inv = repeat_item(inv, 3)
        b = build(inv)
        self.assertEqual(state(b)['problems'], {'duplicate_rows': 1, 'items_listed_twice': 1})
        out, _ = R.apply(b, {'characters': ['lucia']})
        self.assertEqual(lucia(out), lucia(build(clean())))

    def test_only_the_named_character_and_only_the_inventory(self):
        b = build(repeat_item(clean(), 2), repeat_item(tc.inventory('jason', {tc.ADRENALINE: 1}), 1))
        out, _ = R.apply(b, {'characters': ['lucia']})
        inv0, inv1 = (fl.payload(fl.Save(x).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS] for x in (b, out))
        self.assertEqual(inv1[1], inv0[1])
        self.assertEqual(state(out, 'jason')['state'], 'repairable')
        self.assertEqual(fl.Save(out).text(M.SEC_STAT), fl.Save(b).text(M.SEC_STAT))
        both, _ = R.apply(b, {'characters': ['jason', 'lucia']})
        self.assertEqual([c['state'] for c in R.read(both)['characters']], ['ok', 'ok'])

    def test_refused(self):
        def code(b, choice):
            with self.assertRaises(fl.FeatureError) as e:
                R.apply(b, choice)
            return str(e.exception)
        self.assertEqual(code(build(clean()), {'characters': ['lucia']}), 'inventory_ok')
        inv = copy_row(clean(), 3)
        inv[M.K_ITEMS]['$data'].append((40 << 4) | 1)               # a copied row and an entry with no row
        self.assertEqual(state(build(inv))['state'], 'damaged')
        self.assertEqual(code(build(inv), {'characters': ['lucia']}), 'not_repairable')
        for bad in ({}, {'characters': []}, {'characters': ['niko']}, {'characters': 'lucia'}, ['lucia']):
            self.assertEqual(code(build(clean()), bad), 'bad_request')

    def test_through_the_save_pipeline_with_another_edit(self):
        b = build(repeat_item(clean(), 2))
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(b, {'consumables': {'lucia': 'all'}})
        self.assertEqual(str(e.exception), 'inventory_damaged')
        out, log = savedit.apply(b, {'fixInventory': {'characters': ['lucia']}, 'consumables': {'lucia': 'all'}})
        self.assertEqual(log[0]['feature'], 'invrepair')
        self.assertEqual(state(out)['state'], 'ok')
        import app
        self.assertEqual(app.patch_edits({'fixInventory': {'characters': ['lucia']}})['fixInventory'], {'characters': ['lucia']})
        self.assertIn('Inventory fixed (Lucia)', [c['label'] for c in app.summarize(log)])


# ---------------------------------------------------------------- rows whose parent is gone (parent_dangling, 1.52.0)
J = M.joaat
GAUNTLET, TEMPESTA = 0x981cf7ea, 0x30261540                        # Gauntlet Hellfire, Tempesta (garage.MODELS items)
CAR, CAR2, WARDROBE = (tc.HIGH << 32) | 900, (tc.HIGH << 32) | 1000, (tc.HIGH << 32) | 1100
PARTS = ((0x37055c7c, J('slotid_trunk')), (0x7521f812, J('slotid_vmod_gauntlet4_base_wear_bodywork')),
         (0x11112222, J('slotid_vmod_gauntlet4_base_bumper_f')))

def add_row(inv, li, guid, parent, item, slot, qty=1):
    """A row at the end of list li (1 to 5), its Items entry at the end."""
    obj = inv[guns.LISTS[li - 1]]
    vals = {M.K_GUID: guid, M.K_PARENT: parent, M.K_ITEM: item, M.K_SLOT: slot, M.K_QTY: qty}
    n = len(R._values(obj[M.K_GUID]))
    for k, v in obj.items():
        x = vals.get(k, False if isinstance(v, list) or k in guns.BOOL_COLUMNS else 0)
        if isinstance(v, list):
            v.append(x)
        else:
            v.setdefault('$data', []).append(x)
    inv[M.K_ITEMS]['$data'].append((n << 4) | li)
    return inv


def add_parent(inv, guid):
    inv[M.K_PARENTS]['$data'].append(guid)
    return len(inv[M.K_PARENTS]['$data']) - 1


def with_car(model=GAUNTLET, parts=PARTS):
    """clean() with a car (vehicles list, under the character) and its parts under it, as the game keeps them."""
    inv = add_row(clean(), 2, CAR, 1, model, J('slotid_vehicle_0'))
    at = add_parent(inv, CAR)
    for k, (item, slot) in enumerate(parts):
        add_row(inv, 1, CAR + 10 + k, at, item, slot)
    return inv


def car_parts_left_behind(parts=PARTS, index=None):
    """What another tool left: the car's parts, at a parent index one past ParentGuids, with no car and no entry."""
    inv = clean()
    at = len(inv[M.K_PARENTS]['$data']) if index is None else index
    for k, (item, slot) in enumerate(parts):
        add_row(inv, 1, CAR + 10 + k, at, item, slot)
    return inv


def with_wardrobe():
    inv = clean()
    add_row(inv, 1, WARDROBE, 1, J('wardrobe'), J('slotid_wardrobe'))
    at = add_parent(inv, WARDROBE)
    add_row(inv, 4, WARDROBE + 10, at, 0x00663c84, J('slotid_wardrobe_footwear_02'))
    return inv, at


def norm(inv):
    """An inventory with empty columns written either way ({'$content'} or with '$data': [])."""
    inv = copy.deepcopy(inv)
    for v in [inv[L] for L in guns.LISTS]:
        for c in v.values():
            if isinstance(c, dict) and not c.get('$data', True):
                del c['$data']
    return inv


class Orphans(unittest.TestCase):
    def fixed(self, inv):
        b = build(inv)
        out, log = R.apply(b, {'characters': ['lucia']})
        self.assertEqual(state(out)['state'], 'ok')
        guns._view(lucia(out), 'lucia')                             # every rule kept
        import items
        self.assertIsNone(items.read(out)['characters'][0].get('problem'))
        return out, log

    def test_a_cars_parts_left_behind_are_taken_out(self):
        inv = car_parts_left_behind()
        c = state(build(inv))
        self.assertEqual((c['state'], c['problems'], c['changes']),
                         ('repairable', {'parent_dangling': 3}, {'rows': 0, 'items': 0, 'orphans': 3, 'reparented': 0}))
        out, log = self.fixed(inv)
        self.assertEqual(lucia(out), lucia(build(clean())))
        self.assertEqual(fl.Save(out).text(M.SEC_INV), fl.Save(build(clean())).text(M.SEC_INV))     # byte for byte
        self.assertEqual((log[0]['orphans'], log[0]['reparented'], log[0]['to']), (3, 0, '3 rows whose container is gone taken out'))

    def test_two_gone_cars_and_rows_after_them(self):
        """Two cars' parts at two indices past the end, in the middle of the list: the rows after them numbered down."""
        inv = car_parts_left_behind()
        n = len(inv[M.K_PARENTS]['$data'])
        for k, (item, slot) in enumerate(((0x37055c7c, J('slotid_trunk')), (0x2222, J('slotid_vmod_tempesta_base_rims')))):
            add_row(inv, 1, CAR2 + 10 + k, n + 1, item, slot)
        add_row(inv, 1, CAR2 + 50, 1, tc.CARD, J('slotid_pocket'))   # a good row after them
        it = inv[M.K_ITEMS]['$data']
        it.insert(0, it.pop())                                      # its Items entry first
        out, _ = self.fixed(inv)
        rows = R._rows(lucia(out))
        self.assertEqual([r['guid'] for r in rows if r['list'] == 1][-1], CAR2 + 50)
        self.assertEqual(lucia(out)[M.K_ITEMS]['$data'][0], ((len([r for r in rows if r['list'] == 1]) - 1) << 4) | 1)

    def test_parent_entry_lost_but_the_car_is_there_reparented(self):
        good = with_car()
        inv = copy.deepcopy(good)
        inv[M.K_PARENTS]['$data'].pop()                             # the car's entry gone, the car and its parts kept
        c = state(build(inv))
        self.assertEqual(c['changes'], {'rows': 0, 'items': 0, 'orphans': 0, 'reparented': 3})
        out, log = self.fixed(inv)
        self.assertEqual(norm(lucia(out)), norm(lucia(build(good))))
        self.assertEqual(log[0]['to'], '3 rows put back under their container')

    def test_parent_entry_at_a_wrong_guid_set_back(self):
        good = with_car()
        inv = copy.deepcopy(good)
        inv[M.K_PARENTS]['$data'][-1] = 4242                        # inside ParentGuids, at a GUID no row has
        out, _ = self.fixed(inv)
        self.assertEqual(norm(lucia(out)), norm(lucia(build(good))))

    def test_a_garment_goes_back_under_the_wardrobe(self):
        good, at = with_wardrobe()
        inv = copy.deepcopy(good)
        inv[guns.LISTS[3]][M.K_PARENT]['$data'][-1] = 40            # the wardrobe row's index outside ParentGuids
        self.assertEqual(state(build(inv))['changes']['reparented'], 1)
        out, _ = self.fixed(inv)
        self.assertEqual(norm(lucia(out)), norm(lucia(build(good))))

    def test_guesses_refused(self):
        def damaged(inv):
            c = state(build(inv))
            self.assertEqual(c['state'], 'damaged', c)
            with self.assertRaises(fl.FeatureError) as e:
                R.apply(build(inv), {'characters': ['lucia']})
            self.assertEqual(str(e.exception), 'not_repairable')
        # two cars of the model, neither with parts: which one can't be told
        inv = with_car()
        inv[M.K_PARENTS]['$data'].pop()
        add_row(inv, 2, CAR2, 1, GAUNTLET, J('slotid_vehicle_1'))
        damaged(inv)
        # two parents' rows that would both go under the one car
        inv = with_car()
        inv[M.K_PARENTS]['$data'].pop()
        add_row(inv, 1, CAR + 30, 8, *PARTS[1])
        damaged(inv)
        # the car is there but has its own parts already: a second trunk would be a guess
        inv = with_car()
        for k, (item, slot) in enumerate(PARTS):
            add_row(inv, 1, CAR + 30 + k, 9, item, slot)
        damaged(inv)
        # a story item among the rows left behind is never taken out
        story = next(int(e['id'], 16) for e in __import__('itemcatalog').ITEMS if 'story' in e['tg'] and e['l'] == 1)
        damaged(car_parts_left_behind(PARTS + ((story, J('slotid_pocket')),)))
        # a garment whose wardrobe is gone is never taken out
        inv = clean()
        add_row(inv, 4, WARDROBE + 10, 7, 0x00663c84, J('slotid_wardrobe_footwear_02'))
        damaged(inv)
        # a row left behind that has rows under it
        inv = car_parts_left_behind()
        add_parent(inv, CAR + 10)
        add_row(inv, 1, CAR + 40, len(inv[M.K_PARENTS]['$data']) - 1, tc.CARD, J('slotid_pocket'))
        inv[M.K_MAIN][M.K_PARENT]['$data'][-4:-1] = [9, 9, 9]
        damaged(inv)
        # one index, two containers named (a garment and a car part)
        inv, at = with_wardrobe()
        inv[guns.LISTS[3]][M.K_PARENT]['$data'][-1] = 9
        add_row(inv, 2, CAR, 1, GAUNTLET, J('slotid_vehicle_0'))
        add_row(inv, 1, CAR + 10, 9, *PARTS[1])
        damaged(inv)
        # inside ParentGuids at a GUID no row has, and no container to name: taking the rows out would leave the entry empty
        inv = clean()
        at = add_parent(inv, 4242)
        add_row(inv, 1, CAR + 10, at, *PARTS[0])
        damaged(inv)

    def test_through_the_save_pipeline(self):
        b = build(car_parts_left_behind())
        out, log = savedit.apply(b, {'fixInventory': {'characters': ['lucia']}, 'consumables': {'lucia': 'all'}})
        self.assertEqual(log[0]['feature'], 'invrepair')
        self.assertEqual(state(out)['state'], 'ok')

    def test_the_page_offers_it(self):
        app = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        body = app.split('  function wdFixInventory(s, who) {\n', 1)[1].split('\n  }\n', 1)[0]
        self.assertIn('fiHow(R.changes)', body)
        how = app.split('  function fiHow(c) {', 1)[1].split('\n  }\n', 1)[0]
        self.assertIn('c?.orphans', how)
        self.assertIn('c?.reparented', how)


@unittest.skipUnless(os.path.isfile(REAL), "the owner's decrypted save is not on this computer")
class RealSave(unittest.TestCase):
    def test_copies_made_in_a_game_save_are_taken_out_again(self):
        import garage
        b = open(REAL, 'rb').read()
        for nth, who in ((0, 'lucia'), (1, 'jason')):
            s = fl.Save(b)
            t = s.text(M.SEC_INV)
            a_invs, _ = fl.walk(t, fl.CODE, fl.key(M.SEC_INV), guns.K_INVS)
            mem = {k: (vs, ve) for k, vs, ve in fl.members(t, fl.elements(t, a_invs)[nth][0])}
            edits = []
            for _k, cvs, cve in fl.members(t, mem[guns.LISTS[3]][0]):     # the wardrobe list's first row, written again
                (s0, s1), toks, _ = garage._col_span(t, cvs, cve)
                n = len(toks)
                edits.append((s0, s1, b','.join(toks + [toks[0]])))
            (s0, s1), toks, _ = garage._col_span(t, *mem[M.K_ITEMS])
            edits.append((s0, s1, b','.join(list(toks[:5]) + [toks[4]] + list(toks[5:]) + [b'%d' % ((n << 4) | 4)])))
            for s0, s1, new in sorted(edits, key=lambda e: -e[0]):
                t = t[:s0] + new + t[s1:]
            s.set_text(M.SEC_INV, t)
            bad = s.build()
            self.assertEqual(state(bad, who)['problems'], {'duplicate_rows': 1, 'items_listed_twice': 1})
            out, _ = R.apply(bad, {'characters': [who]})
            self.assertEqual(fl.Save(out).text(M.SEC_INV), fl.Save(b).text(M.SEC_INV))   # the game's text, byte for byte



class PageSavesAFixAlone(unittest.TestCase):
    """The page's Save edits: "Fix the inventory" staged on its own is an edit to save, not "no edits" (the button did
    nothing on a save whose only edit was the fix: the release-1.49.0 UI pass)."""

    def test_save_does_not_treat_a_fix_as_no_edits(self):
        app = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        body = app.split('  function saveSlot(file, opts = {}) {\n', 1)[1].split('\n  }\n', 1)[0]
        none = next(line for line in body.split('\n') if 'const none =' in line)
        self.assertIn('!d.fixInventory', none)


if __name__ == '__main__':
    unittest.main()
