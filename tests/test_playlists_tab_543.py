"""GitHub #543 (reporter on 1.63.1, Xbox Series experimental save): unlocking the Unique Playlists line in Save Garage
does not unlock the Unique Playlists tab in the game's Collections menu, while WAiNK scans and book swaps did unlock
theirs.

The diff between the writes (tests here and collectibles2 UNIQUE PLAYLISTS): the Unique Playlists pick ('flamingoplaylists')
sets the two shared completion rows (66d7b9dd / 69ed6abb) to 100, the same stat the WAiNK pick sets for its own line.
So the completion row is not what unlocks a Collections tab: the game unlocks the Unique Playlists tab only once a
poster is scanned in the game, and that per-poster record is not identified in any save here. Save Garage never guesses
an unidentified key, so it tells the player plainly instead of silently leaving the tab locked: the write now carries a
'playlists_tab_in_game' note whenever the Unique Playlists line is completed.

Synthetic saves only (tests/synth.py), as in test_completion_100."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine/ on sys.path)
import collectibles2 as K
import test_completion_100 as C


def whats(log):
    return [x.get('what') for x in log]


class PlaylistsTab(unittest.TestCase):
    def setUp(self):
        self.src = C.done_save()   # gate open (Wyman's five cars done, story 100): the unnamed keys may be swept

    def test_flamingoplaylists_warns_the_tab_stays_locked(self):
        out, log = K.apply(self.src, {'categories': ['flamingoplaylists'], 'experimental': ['flamingoplaylists']})
        # the completion row is still written (unchanged behaviour): both shared rows reach 100
        self.assertEqual((C.pct(out, 'flamingos_or_playlists_1'), C.pct(out, 'flamingos_or_playlists_2')), (100.0, 100.0))
        # and the write now carries the in-game-tab caveat exactly once
        note = [x for x in log if x.get('what') == 'playlists_tab_in_game']
        self.assertEqual(len(note), 1, whats(log))
        self.assertTrue(note[0].get('experimental'))
        self.assertIn('scanned in the game', note[0]['note'])

    def test_everything_carries_the_caveat_too(self):
        out, log = K.apply(C.done_save(), C.ARGS)
        self.assertIn('playlists_tab_in_game', whats(log))

    def test_waink_pick_does_not_claim_playlists(self):
        # a WAiNK-only pick never completes the unnamed keys, so it must not carry the playlists caveat
        out, log = K.apply(self.src, {'categories': ['waink'], 'experimental': ['waink']})
        self.assertNotIn('playlists_tab_in_game', whats(log))


if __name__ == '__main__':
    unittest.main()
