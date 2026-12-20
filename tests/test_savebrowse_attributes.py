"""The Save data browser and a character's 37 attributes (pull request #38): the capacity bars (slots 0-3 and their
copies 30-33, which the World tab sets together with their stats rows) and the two running meters (17 and 23) are
read-only there; the special meter (24) and the skills keep the World tab's limits."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))

import unittest

import growth
import player
import savebrowse
from test_growth import save_bytes

ATTRS = ['$0x7a47cb05', '$0x22a87829', '$0xdad204f6', 0, '$0x749dbb9e', '$data']        # Lucia's attributes


def items(b):
    return {x['key']: x for x in savebrowse.node(b, player.CHAR, ATTRS)['items']}


def edit(b, slot, new):
    return savebrowse.apply(b, [{'section': '%08x' % player.CHAR, 'path': ATTRS + [slot], 'value': items(b)[slot]['raw'],
                                 'newValue': new}])


class Attributes(unittest.TestCase):
    def setUp(self):
        self.b = save_bytes()

    def test_what_the_browser_shows(self):
        got = items(self.b)
        self.assertEqual(len(got), 37)
        capacity = sorted(i for i in growth.CAPACITY.values()) + sorted(i + 30 for i in growth.CAPACITY.values())
        for slot in capacity:
            self.assertEqual(got[slot].get('readOnly'), 'use the World tab', slot)
        for slot in (17, 23):
            self.assertEqual(got[slot].get('readOnly'), 'the game updates this as you play', slot)
        self.assertEqual((got[24]['min'], got[24]['max']), (0, player.METER_FULL))
        for slot in player.SKILL_SLOTS:
            self.assertEqual((got[slot]['min'], got[slot]['max'], got[slot].get('readOnly')), (0, player.SKILL_MAX, None))
        for slot in (14, 29):                       # BodyWeight and muscle: written with the body value (levels.py THE LOOK)
            self.assertEqual(got[slot].get('readOnly'), 'use the World tab', slot)
        for slot in set(range(37)) - set(capacity) - {14, 17, 23, 24, 29} - set(player.SKILL_SLOTS):
            self.assertFalse({'readOnly', 'min', 'max'} & set(got[slot]), slot)

    def test_a_capacity_or_a_meter_is_refused(self):
        for slot in (0, 3, 30, 33, 17, 23):
            with self.assertRaises(savebrowse.BrowseError) as e:
                edit(self.b, slot, 60)
            self.assertEqual(str(e.exception), 'read_only', slot)

    def test_the_special_meter_and_a_skill_still_change(self):
        out, log = edit(self.b, 24, 100)
        self.assertEqual((items(out)[24]['raw'], log[0]['to']), ('100', '100'))
        out, _ = edit(out, 9, 99)
        self.assertEqual(items(out)[9]['raw'], '99')
        with self.assertRaises(savebrowse.BrowseError):
            edit(out, 9, 100)                                           # past the skills' 99

    def test_the_world_tab_still_sets_the_bars(self):
        out, _ = growth.apply(self.b, {'lucia': {'healthmax': 100}})
        self.assertEqual((items(out)[0]['raw'], items(out)[30]['raw']), ('100', '100'))


if __name__ == '__main__':
    unittest.main()
