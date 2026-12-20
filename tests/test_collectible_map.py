"""discovery / hoops / collectibles2 (pull request #96, Flailes): the hoop and Ahol map categories are completed the way
the game ends a category once all their items are done, are never touched by the Discovery part, and a county category
whose name no save has shown (Kelly, Leonard, Lummox) is only completed once the game has made its record."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import discovery as D
import featurelib as fl
import hoops

VICEDALE, MARIANA, KELLY, AHOL = 0x7cb6fc16, 0x3b81b871, 0x007b0d05, 0x570bff9c


def record(hh, bits, found=1):
    words = ['0x%08X' % (((1 << found) - 1) if i == 0 else 0) for i in range((bits + 31) // 32)]
    return {D.K_NAME: {'$data': '0x%08x' % hh}, D.K_HASH: 0,
            D.K_BITS: {'$bits': bits, '$content': 'int_array', '$data': words}}


def save(records=(), names=()):
    """A Discovery section with these records ({hash: bits}) and Discovered names."""
    disc = synth.code_section(D.SEC, {D.K_DISCOVERED: [{'$data': '0x%08x' % h} for h in names],
                                      D.K_RECORDS: [record(h, n) for h, n in records]})
    return synth.container([(D.SEC, disc)])


def state(b, hh):
    return D.collectible_state(b, hh)


class CollectibleMap(unittest.TestCase):
    def test_names_hash_to_ids(self):
        for hh in (VICEDALE, MARIANA, KELLY, AHOL, 0xd6327067, 0x08957af2):
            self.assertEqual(fl.joaat(D.CATEGORIES[hh][0]), hh)
            self.assertEqual(D.CATEGORIES[hh][3], 'collectible')
        self.assertEqual(sum(D.CATEGORIES[h][1] for h in hoops.MAP_CATEGORY.values()), 100)

    def test_discovery_part_never_touches_them(self):
        b = save([(VICEDALE, 49)])
        with self.assertRaises(fl.FeatureError) as e:
            D.apply(b, {'categories': [fl.hexid(VICEDALE)]})
        self.assertEqual(str(e.exception), 'blocked_collectible')
        out, _ = D.apply(b, {'categories': 'all'})
        self.assertEqual(state(out, VICEDALE), (1, 49))

    def test_move_and_add(self):
        out, log = D.complete_collectible(save([(VICEDALE, 49)]), [VICEDALE, MARIANA])
        self.assertEqual((state(out, VICEDALE), state(out, MARIANA)), ('complete', 'complete'))
        self.assertEqual(sorted(x['what'] for x in log), ['discovery_add', 'discovery_move'])
        self.assertEqual(D.complete_collectible(out, [VICEDALE, MARIANA]), (out, []))

    def test_unconfirmed_name_needs_the_games_record(self):
        with self.assertRaises(fl.FeatureError) as e:
            D.complete_collectible(save(), [KELLY])
        self.assertEqual(str(e.exception), 'not_offered')
        self.assertFalse(D.writable_collectible('not_started', KELLY))
        self.assertTrue(D.writable_collectible('not_started', VICEDALE))
        out, _ = D.complete_collectible(save([(KELLY, 14)]), [KELLY])      # the game made it: the name is proven
        self.assertEqual(state(out, KELLY), 'complete')

    def test_hoops_only_complete_whole_counties(self):
        everything = set(range(hoops.N_HOOPS))
        mp = {q: 'not_started' for q in hoops.MAP_CATEGORY}
        todo = hoops._map_to_complete(mp, everything)
        self.assertEqual(set(todo), {VICEDALE, MARIANA})                      # Kelly, Leonard, Lummox: no record
        mp[[q for q, h in hoops.MAP_CATEGORY.items() if h == KELLY][0]] = (1, 14)
        self.assertIn(KELLY, hoops._map_to_complete(mp, everything))
        one_short = everything - {hoops._BY_COUNTY['basketballhoopsmarianacounty'][0]}
        self.assertNotIn(MARIANA, hoops._map_to_complete(mp, one_short))


if __name__ == '__main__':
    unittest.main()
