"""1.52.0 (TPlatt, Discord: Remove done twice and Lucia's hair and nails still can't be changed): the Remove button now
also takes out rows at the hair, make-up and nail slots that the catalogue doesn't list (the game's own story hair,
item-database cosmetics Save Garage never offers, items another tool wrote), and salon_report says what is left and
why the salon may be stuck."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401
import featurelib as fl
import guns
import hairdata
import itemcatalog
import items
import money as M
import savedit
import test_outfits as T


def _first(kind, slot):
    return next(e['id'] for e in itemcatalog.ITEMS if e['k'] == kind and 'L' in e['c'] and e['s'] == slot)


def _swap_item(b, old_hex, new_hex):
    """The save with the inventory row of item old_hex holding new_hex instead (an item the catalogue doesn't list, as
    the game or another tool writes one): the decimal token in the inventory section, same slot, same parent."""
    s = fl.Save(b)
    t = s.text(M.SEC_INV)
    old, new = str(int(old_hex, 16)).encode(), str(int(new_hex, 16)).encode()
    assert t.count(old) == 1, old_hex
    s.set_text(M.SEC_INV, t.replace(old, new))
    return s.build()


# an uncatalogued hair style (the game's own story ponytail) and two item ids no table names, used at the nail slot
STORY_STYLE = 'a6beb8f3'
assert int(STORY_STYLE, 16) in hairdata.STYLES and int(STORY_STYLE, 16) not in items.ITEMS
NAIL_A, NAIL_B = '5ee1a001', '5ee1a002'
assert int(NAIL_A, 16) not in items.ITEMS and int(NAIL_B, 16) not in items.ITEMS


class Unlisted(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia_owned=T.OWN)
        style = _first('hair', '68146fbf')
        nails = [e['id'] for e in itemcatalog.ITEMS if e['k'] == 'nail_polish' and 'L' in e['c']][:3]
        b = savedit.apply(self.b, {'items': {'add': [{'owner': 'lucia', 'item': i} for i in [style] + nails]}})[0]
        b = _swap_item(b, style, STORY_STYLE)              # her own story hair, not in the catalogue
        b = _swap_item(b, nails[0], NAIL_A)                # two nail items the catalogue doesn't list
        self.b2 = _swap_item(b, nails[1], NAIL_B)
        self.listed_nail = nails[2]

    def test_status_counts_unlisted_rows_at_shop_slots(self):
        st = items.removable_status(self.b2)['lucia']
        self.assertEqual(st['count'], 4)
        self.assertEqual(st['unlisted'], 3)
        self.assertEqual(st['byKind'], {'hair': 1, 'nail_polish': 3})
        self.assertEqual(set(st['items']), {STORY_STYLE, NAIL_A, NAIL_B, self.listed_nail})

    def test_remove_takes_them_all_out_and_restores_the_inventory(self):
        out, log = savedit.apply(self.b2, {'removeItems': items.remove_choice(self.b2, 'lucia')})
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(self.b)[M.SEC_INV])
        self.assertEqual(items.removable_status(out)['lucia']['count'], 0)
        rm = next(l for l in log if l.get('what') == 'items' and l.get('removed'))
        self.assertEqual(rm['removed'], {'hair': 1, 'nail_polish': 3})
        guns._view(guns._inventories(fl.Save(out).text(items.SEC))[1][0], 'lucia')

    def test_old_behaviour_would_have_left_the_unlisted_rows(self):
        # the catalogue-only choice (what 1.51.0 staged) leaves the three unlisted rows: two nail rows at one slot
        out, _ = items.remove(self.b2, {'remove': [{'owner': 'lucia', 'item': self.listed_nail}]})
        rep = items.salon_report(out)['characters']['lucia']
        self.assertIn({'flag': 'several', 'slot': '908ce235', 'count': 2}, rep['flags'])
        self.assertEqual(items.removable_status(out)['lucia']['unlisted'], 3)

    def test_report_flags(self):
        rep = items.salon_report(self.b2)
        self.assertIsNone(rep['problem'])
        flags = rep['characters']['lucia']['flags']
        self.assertIn({'flag': 'several', 'slot': '908ce235', 'count': 3}, flags)
        unl = {f['item'] for f in flags if f['flag'] == 'unlisted'}
        self.assertEqual(unl, {STORY_STYLE, NAIL_A, NAIL_B})
        rows = rep['characters']['lucia']['slots']['908ce235']
        self.assertTrue(all(r['removable'] and r['list'] == 1 for r in rows))

    def test_report_on_a_clean_save_has_no_inventory_flags(self):
        rep = items.salon_report(self.b)
        for who, c in rep['characters'].items():
            self.assertFalse([f for f in c.get('flags', []) if f['flag'] in ('several', 'unlisted', 'kept')], who)

    def test_a_catalogue_garment_is_still_refused(self):
        g = next(e['id'] for e in itemcatalog.ITEMS if e['k'] == 'clothing' and 'L' in e['c'])
        with self.assertRaises(fl.FeatureError) as cm:
            items.remove(self.b2, {'remove': [{'owner': 'lucia', 'item': g}]})
        self.assertEqual(str(cm.exception), 'not_offered')

    def test_an_unlisted_item_outside_the_shop_slots_is_left(self):
        # an id no table knows, asked for by hand, only goes where it is a row at a shop slot: elsewhere nothing changes
        out, log = items.remove(self.b2, {'remove': [{'owner': 'lucia', 'item': 'deadbeef'}]})
        self.assertEqual(out, self.b2)
        self.assertEqual(log, [])

    def test_real_saves_hold_one_row_per_single_choice_slot(self):
        # the rule the fix rests on, kept in code: SHOP_SLOTS has every single-choice slot and never the tattoo slot
        self.assertNotIn(items.TATTOO_SLOT, items.SHOP_SLOTS)
        for s in ('68146fbf', 'c428c925', 'd1845892', '908ce235', '6d815602'):
            self.assertIn(int(s, 16), items.SHOP_SLOTS)


if __name__ == '__main__':
    unittest.main()
