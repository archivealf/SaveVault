"""fog: Save Garage knows all 889 map regions (52 named, 837 cells: the 670 of the owner's saves and 167 from two
game-written saves that reveal the whole map). A reveal only appends, named regions first, then cells by id."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import fog
import fogdata


def save(entries):
    return synth.container([(fog.SEC, synth.code_section(fog.SEC, {fog.K_VERSION: fog.VERSION,
                                                                   fog.K_LIST: [{fog.K_ID: i, fog.K_TYPE: t} for i, t in entries]}))])


def regions(b):
    return fog._regions(synth.sections(b)[fog.SEC])[1]


class FullMap(unittest.TestCase):
    def test_tables(self):
        self.assertEqual((len(fogdata.NAMED), len(fogdata.CELLS)), (52, 837))
        self.assertEqual(list(fogdata.CELLS), sorted(set(fogdata.CELLS)))
        self.assertEqual(len(fog.KNOWN), fog.MAP_TOTAL)
        self.assertFalse(set(fog.NAMED_IDS) & set(fogdata.CELLS))

    def test_reveal_appends_in_order(self):
        have = [(fogdata.CELLS[500], 1), (fog.NAMED_IDS[3], 2), (fogdata.CELLS[7], 1)]     # as a game list holds them
        b = save(have)
        out, log = fog.apply(b, 'known')
        after = regions(out)
        self.assertEqual(after[:3], have)                                               # untouched, in place
        ids = {i for i, _ in have}
        self.assertEqual(after[3:], [(i, fog.KNOWN[i]) for i in fog.ORDER if i not in ids])
        self.assertEqual(len(after), 889)
        self.assertEqual(fog.read(out)['missing'], 0)
        self.assertEqual(log, [{'what': 'world', 'label': 'Map regions revealed', 'from': 3, 'to': 889}])
        self.assertEqual(fog.apply(out, 'known'), (out, []))

    def test_a_full_map_has_nothing_to_add(self):
        b = save([(i, fog.KNOWN[i]) for i in reversed(fog.ORDER)])                     # any order the game writes
        self.assertEqual(fog.apply(b, 'known'), (b, []))
        r = fog.read(b)
        self.assertEqual((r['regions'], r['unknown'], r['missing']), (889, 0, 0))


if __name__ == '__main__':
    unittest.main()
