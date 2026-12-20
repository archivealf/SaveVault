"""GitHub #242 (real-geekfan, 1.55.0): WAiNK scan targets like "Peewees billboards" and "Vice Beach utility markings",
swept by Save Garage, still show UNSCANNED in game and can't be rescanned once the activity is over.

The scan family's write marks the collectibles table (UniqueCollectibles: the completion count and the WAiNK/underwater
lines), but the per-location scanned state the in-game map reads is the Discovery bitfield 0xa452f0bf (discovery.py:
"probably WAiNK scans and underwater discoveries", unconfirmed: which bit is which target is unknown). Save Garage
deliberately leaves that category alone, so a save edit cannot set the per-target scan state, unlike the Ahol
street-art category (0x570bff9c, confirmed) which collectibles2 does complete. This is a game-data limitation, not a
wrong-key/wrong-state bug, so no speculative write is made; these tests lock that in."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import collectibles2 as K
import discovery as D
import featurelib as fl
import test_collectibles2_kenton as base

WAINK_MAP = 0xa452f0bf     # discovery.py: likely WAiNK scans + underwater discoveries, unconfirmed, left alone
ALL5 = {k: (1795833664, K.DONE) for k in K.WYMAN.values()}


def record(hh, bits, found):
    words = ['0x%08X' % (((1 << found) - 1) if i == 0 else 0) for i in range((bits + 31) // 32)]
    return {D.K_NAME: {'$data': '0x%08x' % hh}, D.K_HASH: 0,
            D.K_BITS: {'$bits': bits, '$content': 'int_array', '$data': words}}


def save_with_discovery(unique, story_pct, records):
    """A collectibles save (base.save) with a Discovery section added, carrying records [(hash, bits, found)]."""
    secs = synth.sections(base.save(unique=unique, story_pct=story_pct))
    disc = synth.code_section(D.SEC, {D.K_DISCOVERED: [], D.K_RECORDS: [record(h, n, f) for h, n, f in records]})
    return synth.container(list(secs.items()) + [(D.SEC, disc)])


def scan_flags(b):
    tabs = K._tables(fl.Save(b).text(K.SEC))
    return [K._entry(tabs, 'U', tabs['U']['pos'][k][0]) for k in K.SCAN146]


class ScanMap242(unittest.TestCase):
    def test_the_waink_map_category_is_the_unconfirmed_one_left_alone(self):
        # the scan family's map category is 0xa452f0bf: named by no save, kind 'unknown' (unconfirmed)
        name, bits, label, kind = D.CATEGORIES[WAINK_MAP]
        self.assertIsNone(name)
        self.assertEqual(kind, 'unknown')
        # so even a plain Discovery sweep ('all' = the named 'place' categories) never fills it: it needs allow_unknown
        src = save_with_discovery(ALL5, 100.0, [(WAINK_MAP, 122, 28)])
        out, _ = D.apply(src, {'categories': 'all', 'mode': 'bits'})
        self.assertEqual(D.collectible_state(out, WAINK_MAP), (28, 122))
        # collectibles2 only ever completes the confirmed Ahol category (0x570bff9c), never the scan family's
        self.assertEqual(K.AHOL_MAP, 0x570bff9c)
        self.assertEqual(D.CATEGORIES[K.AHOL_MAP][3], 'collectible')
        self.assertNotEqual(K.AHOL_MAP, WAINK_MAP)

    def test_sweeping_the_family_leaves_the_map_category_untouched(self):
        src = save_with_discovery(ALL5, 100.0, [(WAINK_MAP, 122, 28)])
        self.assertEqual(D.collectible_state(src, WAINK_MAP), (28, 122))
        out, log = K.apply(src, {'categories': ['scantargets'], 'experimental': ['scantargets']})
        # the collectibles table is swept (the completion count is set)...
        self.assertTrue(all(e[1] == K.DONE for e in scan_flags(out)))
        # ...but the per-location scan state (the map category) is left exactly as it was (the #242 limitation)
        self.assertEqual(D.collectible_state(out, WAINK_MAP), (28, 122))
        self.assertFalse([x for x in log if x.get('what', '').startswith('discovery')])

    def test_everything_also_leaves_the_map_category_untouched(self):
        src = save_with_discovery(ALL5, 100.0, [(WAINK_MAP, 122, 28)])
        out, _ = K.apply(src, {'categories': ['everything'], 'card_items': 'skip', 'watch_items': 'skip'})
        self.assertTrue(all(e[1] == K.DONE for e in scan_flags(out)))   # swept by 'everything' (story complete)
        self.assertEqual(D.collectible_state(out, WAINK_MAP), (28, 122))


if __name__ == '__main__':
    unittest.main()
