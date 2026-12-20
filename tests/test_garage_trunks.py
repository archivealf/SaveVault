# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Unit tests for the Garage Trunk Editor (capacity, stash bags, items, and stack limits)."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage


class TrunkCatalogTests(unittest.TestCase):
    def test_catalog_limits_and_values(self):
        self.assertEqual(garage.TRUNK_QTY_MAX, 99)
        self.assertEqual(garage.TRUNK_CATALOG['qtyMax'], 99)
        self.assertEqual(garage.TRUNK_CATALOG['sizes'], [0, 2, 4, 6, 10])

        by_comm = {c['id']: c for c in garage.TRUNK_CATALOG['commodities']}
        t5 = by_comm['faef2a6a']
        coke = by_comm['e60d02f5']
        self.assertEqual(t5['label'], 'Marked Bills T5')
        self.assertEqual(t5['unitValue'], 180)                  # 1.57.0: what testers were paid (was 3600)
        self.assertEqual(t5['unitValue'] * garage.TRUNK_QTY_MAX, 17820)
        self.assertEqual(coke['label'], 'Cocaine')
        self.assertEqual(coke['unitValue'], 1200)               # 1.57.0: a brick at Tyrone's (was 1600)
        self.assertEqual(coke['unitValue'] * garage.TRUNK_QTY_MAX, 118800)

        by_preset = {p['id']: p for p in garage.TRUNK_CATALOG['presets']}
        self.assertIn('marked_t5_99', by_preset)
        self.assertIn('cocaine_99', by_preset)
        self.assertEqual(by_preset['marked_t5_99']['contents'][0]['qty'], 99)
        self.assertEqual(by_preset['cocaine_99']['contents'][0]['qty'], 99)

    def test_trunk_items_groups(self):
        items = garage._trunk_items()
        self.assertGreater(len(items), 0)
        groups = {x['group'] for x in items}
        self.assertTrue({'Stash Bags', 'Commodities'}.issubset(groups))
        for item in items:
            self.assertRegex(item['id'], r'^[0-9a-f]{8}$')


class TrunkRequestValidationTests(unittest.TestCase):
    def _parse(self, trunks):
        return garage._choice({'trunks': trunks})

    def test_valid_trunk_plan_parses(self):
        req = self._parse([
            {
                'guid': '0000000000001234',
                'size': 10,
                'slots': [
                    {
                        'slotIndex': 0,
                        'item': '0f8b3aa4',
                        'qty': 1,
                        'contents': [{'item': 'faef2a6a', 'qty': 99}],
                    },
                    {
                        'slotIndex': 1,
                        'item': '8c703474',
                        'qty': 1,
                        'contents': [{'item': 'e60d02f5', 'qty': 50}],
                    },
                ],
            }
        ])
        self.assertEqual(len(req['trunks']), 1)
        tr = req['trunks'][0]
        self.assertEqual(tr['guid'], 0x1234)
        self.assertEqual(tr['size'], 10)
        self.assertEqual(len(tr['slots']), 2)
        self.assertEqual(tr['slots'][0]['contents'][0]['qty'], 99)

    def test_valid_trunk_remove_size_zero(self):
        req = self._parse([{'guid': '0000000000001234', 'size': 0, 'slots': []}])
        self.assertEqual(req['trunks'][0]['size'], 0)
        self.assertEqual(req['trunks'][0]['slots'], [])

    def test_qty_over_max_parses_for_the_apply_check(self):
        # 1.60.0 (garagerefuse): a count the save itself holds may be over 99, so it parses; _apply_trunks writes it only
        # when the car's trunk holds that row already (tests/test_garagerefuse_160.py)
        req = self._parse([
            {
                'guid': '0000000000001234',
                'size': 6,
                'slots': [{
                    'slotIndex': 0,
                    'item': '0f8b3aa4',
                    'qty': 1,
                    'contents': [{'item': 'faef2a6a', 'qty': 100}],
                }],
            }
        ])
        row = req['trunks'][0]['slots'][0]['contents'][0]
        self.assertEqual(row['qty'], 100)
        self.assertTrue(garage._trunk_odd(row))

    def test_invalid_slot_qty_rejected(self):
        for bad in ('1', 1.5, True, None, 2 ** 31):
            with self.subTest(qty=bad):
                with self.assertRaises(fl.FeatureError) as ctx:
                    self._parse([
                        {
                            'guid': '0000000000001234',
                            'size': 6,
                            'slots': [{'slotIndex': 0, 'item': '8c703474', 'qty': bad, 'contents': []}],
                        }
                    ])
                self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_invalid_size_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{'guid': '0000000000001234', 'size': 8, 'slots': []}])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_invalid_guid_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{'guid': 'not-a-guid', 'size': 6, 'slots': []}])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_invalid_slot_index_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([
                {
                    'guid': '0000000000001234',
                    'size': 2,
                    'slots': [{'slotIndex': 10, 'item': '8c703474', 'qty': 1, 'contents': []}],
                }
            ])
        self.assertEqual(ctx.exception.args[0], 'bad_request')


class TrunkViewTests(unittest.TestCase):
    def test_trunk_view_reads_empty_and_populated_trunks(self):
        veh_row = {'guid': 10, 'slot': 0}
        empty_view = {'kids': {10: []}}
        self.assertEqual(
            garage._trunk_view(empty_view, veh_row),
            {'size': 0, 'item': None, 'guid': None, 'slots': [], 'value': 0},
        )

        bag_item = 0x0f8b3aa4
        bill_item = 0xfaef2a6a
        coke_item = 0xe60d02f5
        view = {
            'kids': {
                10: [{'guid': 20, 'slot': garage.S_TRUNK, 'item': garage.TRUNK_SIZES[10], 'qty': 1}],
                20: [{'guid': 30, 'slot': garage.TRUNK_SLOTS[0], 'item': bag_item, 'qty': 1}],
                30: [
                    {'guid': 40, 'slot': garage.S_STASH_CONTENT, 'item': bill_item, 'qty': 99},
                    {'guid': 41, 'slot': garage.S_STASH_CONTENT, 'item': coke_item, 'qty': 1},
                ],
            }
        }
        res = garage._trunk_view(view, veh_row)
        self.assertEqual(res['size'], 10)
        self.assertEqual(res['value'], 17820 + 1200)
        self.assertEqual(len(res['slots']), 1)
        self.assertEqual(res['slots'][0]['slotIndex'], 0)
        self.assertEqual(len(res['slots'][0]['contents']), 2)


if __name__ == '__main__':
    unittest.main()
