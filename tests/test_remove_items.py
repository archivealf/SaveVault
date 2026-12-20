"""Removing the shop cosmetics (hair, make-up, nail polish, grillz, tattoos) that "Add everything" used to pile into a save
and break the barber, salon and tattoo shops (items.remove / removable_status / remove_choice, routed through savedit as
'removeItems'). On the small synthetic save: adding those rows and removing them again restores the inventory byte for byte,
removing nothing changes nothing, a removal that would leave the wardrobe container with no rows under it is refused rather
than written, and only the shop-cosmetic kinds can be removed."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import guns
import itemcatalog
import items
import money as M
import savedit
import test_outfits as T


def _kind_ids(kind, code, n):
    return [e['id'] for e in itemcatalog.ITEMS if e.get('k') == kind and code in e['c']][:n]


def _code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class Remove(unittest.TestCase):
    def setUp(self):
        # Lucia owns some garments, so her wardrobe container keeps rows after her cosmetics go.
        self.b = T.save(lucia_owned=T.OWN)
        self.hair = _kind_ids('hair', 'L', 3)
        self.makeup = _kind_ids('makeup', 'L', 1)
        self.added = self.hair + self.makeup
        # several hair rows, as an older Add everything left them (1.60.0: the Wardrobe's own adds no longer put a second
        # hair row in, items.py ONE HAIR ROW, so the fixture is written with items.apply itself)
        self.with_cos = items.apply(self.b, {'add': [{'owner': 'lucia', 'item': i} for i in self.added]})[0]

    def test_removable_status_lists_only_shop_cosmetics(self):
        st = items.removable_status(self.with_cos)
        self.assertEqual(st['lucia']['count'], len(self.added))
        self.assertEqual(set(st['lucia']['items']), set(self.added))
        self.assertEqual(st['lucia']['byKind'], {'hair': 3, 'makeup': 1})
        for i in st['lucia']['items']:
            self.assertIn(items.ITEMS[int(i, 16)]['k'], items.REMOVABLE_KINDS)

    def test_add_then_remove_restores_the_inventory_byte_for_byte(self):
        out, log = savedit.apply(self.with_cos, {'removeItems': items.remove_choice(self.with_cos)})
        self.assertTrue(any(l.get('what') == 'items' and l.get('removed') for l in log))
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(self.b)[M.SEC_INV])
        self.assertEqual(items.removable_status(out)['lucia']['count'], 0)
        guns._view(guns._inventories(fl.Save(out).text(items.SEC))[1][0], 'lucia')   # layout still valid

    def test_removing_nothing_changes_nothing(self):
        out, log = savedit.apply(self.b, {'removeItems': items.remove_choice(self.b)})
        self.assertEqual(out, self.b)
        self.assertEqual(log, [])

    def test_a_second_removal_is_a_no_op(self):
        out, _ = savedit.apply(self.with_cos, {'removeItems': items.remove_choice(self.with_cos)})
        again, log = savedit.apply(out, {'removeItems': items.remove_choice(out)})
        self.assertEqual(again, out)
        self.assertEqual(log, [])

    def test_a_removal_that_would_orphan_the_container_is_refused(self):
        # Jason owns no garments here, so his added hair are the only rows under his wardrobe container: removing them
        # would leave that ParentGuids entry with nothing under it, which must be refused, not written.
        jhair = _kind_ids('hair', 'J', 2)
        bj = savedit.apply(self.b, {'items': {'add': [{'owner': 'jason', 'item': i} for i in jhair]}})[0]
        self.assertEqual(_code(lambda: items.remove(bj, {'remove': [{'owner': 'jason', 'item': i} for i in jhair]})), 'items_layout')

    def test_only_shop_cosmetics_can_be_removed(self):
        garment = items.clothing_ids('lucia')[0]                  # a list-4 garment, not a shop cosmetic
        self.assertEqual(_code(lambda: items.remove(self.with_cos, {'remove': [{'owner': 'lucia', 'item': garment}]})), 'not_offered')
        self.assertEqual(_code(lambda: items.remove(self.with_cos, {'remove': [{'owner': 'nobody', 'item': self.hair[0]}]})), 'bad_request')
        self.assertEqual(_code(lambda: items.remove(self.with_cos, {'wrong': []})), 'bad_request')


if __name__ == '__main__':
    unittest.main()
