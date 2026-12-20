# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0, the Trunk Editor (pull request #227): a stash bag in a trunk slot goes in as it was console-tested; any other
item in a trunk slot (a weapon, a consumable, loose loot, a raw item hash) only with experimental (garage.py TRUNKS)."""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUID = '0000000000001234'


def trunk(item, contents=()):
    return [{'guid': GUID, 'size': 6, 'slots': [{'slotIndex': 0, 'item': item, 'qty': 1, 'contents': list(contents)}]}]


class TrunkExperimental(unittest.TestCase):
    def test_stash_bags_need_no_experimental(self):
        for bag in garage.TRUNK_BAGS:
            with self.subTest(bag=bag['label']):
                req = garage._choice({'trunks': trunk(bag['id'], [{'item': 'e60d02f5', 'qty': 99}])})
                self.assertEqual(req['trunks'][0]['slots'][0]['item'], int(bag['id'], 16))

    def test_size_only_needs_no_experimental(self):
        req = garage._choice({'trunks': [{'guid': GUID, 'size': 10}]})
        self.assertEqual(req['trunks'][0]['size'], 10)

    def test_other_items_need_experimental(self):
        for item in ('e60d02f5', '12345678'):              # loose loot, a raw item hash
            with self.subTest(item=item):
                with self.assertRaises(fl.FeatureError) as ctx:
                    garage._choice({'trunks': trunk(item)})
                self.assertEqual(ctx.exception.args[0], 'experimental_only')
                req = garage._choice({'trunks': trunk(item), 'experimental': True})
                self.assertEqual(req['trunks'][0]['slots'][0]['item'], int(item, 16))

    def test_bad_requests_stay_bad_without_experimental(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            garage._choice({'trunks': [{'guid': GUID, 'size': 6, 'slots': [{'slotIndex': 0, 'item': '12345678', 'qty': 'x'}]}]})
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_page_turns_experimental_on_for_them(self):
        js = (ROOT / 'ui/app.js').read_text(encoding='utf-8')
        need = js[js.index('function gaNeedsExp('):]
        need = need[:need.index('\n  }\n')]
        self.assertIn('gaTrunkExp(G, t)', need)
        self.assertRegex(js, re.compile(r'function gaTrunkExp\(G, t\) \{\n.*trunkCatalog\?\.bags', re.S))


if __name__ == '__main__':
    unittest.main()
