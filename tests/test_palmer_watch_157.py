"""The Palmer Fishing Warehouse watch (gangs.py PALMER, hideoutwatches.py PALMER; Discord 'crowex octane elite', PS5,
Save Garage 1.56.0): the Crowex Octane 'Elite' a player picked up never registered, the hideout watch page said it
wasn't in the wardrobe, and 'Clear gang operations already found' didn't offer the hideout.

The tables are right (owner, slot, garment 147077f4, key crowex009). What was missing: a basis for a mapped hideout whose
garment isn't owned and whose key isn't found ('give': the clear gives the garment and marks the key, the way the
pickup records them, and only when picked on its own), and accurate advice when the watch isn't the only item left (the
safe there, which most saves leave). Synthetic saves, and a stuck copy made in memory from the owner's game-written A5
(the save right after the pickup) when it is on this computer; nothing from a save is kept here."""
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine on sys.path)
import checklist
import collectibles2 as K
import featurelib as fl
import gangs as G
import garmentnames
import hideoutwatches as HW
import items
import money
from test_gang_clear import PALMER, build, loc

ELITE = 0x147077f4                     # garment_s01_watchcrowex_fr1_002_001, Lucia
NONE = ({'lucia': set(), 'jason': set()}, {'lucia': set(), 'jason': set()})
A5 = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A5'
WATCH_SLOT, SAFE_SLOT = 0x28c1baf5, 0x1a4b1e08


class Tables(unittest.TestCase):
    def test_palmer_is_mapped_to_the_elite_and_its_key(self):
        self.assertEqual(G.MAP_NAMES[PALMER][1], 'Palmer Fishing Warehouse')
        self.assertEqual(HW.LOCATION_GARMENT[PALMER], ('lucia', 'garment_s01_watchcrowex_fr1_002_001'))
        self.assertEqual(HW.J(HW.LOCATION_GARMENT[PALMER][1]), ELITE)
        self.assertEqual(garmentnames.parts(ELITE)[0], "Crowex Octane 'Elite' (Gold & Black)")
        self.assertEqual(items.ITEMS[ELITE]['c'], 'L')
        self.assertEqual(dict(K.HIDEOUT_WATCHES)[PALMER], 'crowex009')
        self.assertEqual(G.ITEM_LABELS[0x0368ccbe], 'Crowex Watch')


class Synthetic(unittest.TestCase):
    def read(self, safe, keys):
        b, _ = build(palmer={'safe': safe})
        with mock.patch.object(HW, '_owned', return_value=NONE), mock.patch.object(G, '_watch_keys', return_value=keys):
            return b, loc(G.read(b), PALMER)

    def test_only_the_watch_left_and_nothing_owned_or_found_is_give(self):
        _, x = self.read(True, {PALMER: False})
        self.assertEqual((x['clearWhy'], x['watch116'], x['watch116Basis'], x['watchMapped']),
                         (None, [fl.hexid(WATCH_SLOT)], 'give', True))

    def test_its_key_found_is_key(self):
        _, x = self.read(True, {PALMER: True})
        self.assertEqual(x['watch116Basis'], 'key')

    def test_no_key_in_the_save_is_not_offered(self):
        _, x = self.read(True, {})
        self.assertEqual(x['clearWhy'], 'items_left')

    def test_the_safe_left_too_says_what_it_will_be(self):
        for keys, after in (({PALMER: False}, 'give'), ({PALMER: True}, 'key')):
            _, x = self.read(False, keys)
            self.assertEqual((x['clearWhy'], x.get('watch116'), x['watchAfter'], x['watchMapped']), ('items_left', None, after, True))

    def test_all_leaves_a_give_hideout_out(self):
        b, x = self.read(True, {PALMER: False})
        with mock.patch.object(HW, '_owned', return_value=NONE), \
                mock.patch.object(G, '_watch_keys', return_value={PALMER: False}):
            _, log = G.apply(b, {'clear_found': 'all', 'experimental': True})
        self.assertNotIn(x['id'], [e['id'] for e in log if e['what'] == 'gang_clear'])
        self.assertTrue(log)                                            # the others still cleared


def stuck(b, safe=True):
    """A5 with Palmer's pickup undone, as the player's save holds it: the watch slot not taken, Lucia without the Elite,
    the key crowex009 back to not found (with the two counters it raised), and the safe taken or not."""
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    o = fl.joaat(PALMER)
    st.set(G.B_SLOT_TAKEN, WATCH_SLOT, False, 'watch', o)
    if safe:
        st.set(G.B_SLOT_TAKEN, SAFE_SLOT, True, 'safe', o)            # one item for another: the counters still agree
    else:
        for q, own in ((0, o), (fl.joaat('lapolillanegra'), G.STORY), ('allgangs', G.STORY)):
            st.set('uniqueitemsfound', q, st.value('uniqueitemsfound', q, own) - 1, 'items', own)
    st.set(K.NC, 'collectibles', st.value(K.NC, 'collectibles') - 1, 'collectibles')
    ln = K._line(st, 'styles')
    st.set(K.TP, checklist.BY_KEY['styles']['qual'], fl.pct32(ln['value'] - 1, ln['of']), 'styles')
    s.set_text(fl.STATS, st.apply()[0])
    t = s.text(K.SEC)
    tabs, edits = K._tables(t), {}
    K._reset(tabs, 'U', tabs['U']['pos'][K.WATCHES['crowex009'] & fl.M32][0], edits)
    s.set_text(K.SEC, K._write(t, tabs, edits))
    t2, removed = items.remove_garments(s.text(money.SEC_INV), {'lucia': {ELITE}, 'jason': set()})
    assert removed
    s.set_text(money.SEC_INV, t2)
    return s.build()


@unittest.skipUnless(os.path.exists(A5), "the owner's game-written saves are not on this computer")
class StuckCopyOfA5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(A5, 'rb') as f:
            cls.a5 = f.read()                    # a copy in memory: the file is never written
        cls.b = stuck(cls.a5)

    def test_a5_as_the_game_wrote_it(self):
        x = loc(G.read(self.a5), PALMER)
        self.assertEqual([(s['item'], s['taken']) for s in x['items']], [('Safe', False), ('Crowex Watch', True), ('Custom weapon', True)])
        self.assertIn(ELITE, HW._owned(self.a5)[0]['lucia'])
        self.assertIs(G._watch_keys(self.a5)[PALMER], True)
        self.assertNotIn(PALMER, [h['owner'] for h in HW.read(self.a5)['locations']])

    def test_the_hideout_watch_card_names_the_watch(self):
        h = next(x for x in HW.read(self.b)['locations'] if x['owner'] == PALMER)
        self.assertEqual((h['canRepair'], h['why'], h['keyFound'], h['othersLeft']), (False, 'not_owned', False, []))
        self.assertEqual((h['expected']['who'], h['expected']['id'], h['expected']['owned']), ('lucia', '147077f4', False))
        self.assertEqual(h['expected']['label'], "Crowex Octane 'Elite' (Gold & Black)")
        h2 = next(x for x in HW.read(stuck(self.a5, safe=False))['locations'] if x['owner'] == PALMER)
        self.assertEqual(h2['othersLeft'], ['Safe'])
        x = loc(G.read(stuck(self.a5, safe=False)), PALMER)
        self.assertEqual((x['clearWhy'], x['watchAfter']), ('items_left', 'give'))

    def test_the_clear_gives_the_watch_and_marks_its_key(self):
        x = loc(G.read(self.b), PALMER)
        self.assertEqual(x['watch116Basis'], 'give')
        st0 = fl.Stats(fl.Save(self.b).text(fl.STATS))
        out, log = G.apply(self.b, {'clear_found': [x['id']], 'experimental': True})
        e = next(e for e in log if e['what'] == 'gang_clear')
        self.assertEqual((e['id'], e['watchGiven'], e['watchKeyMarked']), (x['id'], ('lucia', 'garment_s01_watchcrowex_fr1_002_001'), 'crowex009'))
        self.assertNotIn('watch_items_not_added', [e['what'] for e in log])
        y = loc(G.read(out), PALMER)
        self.assertTrue(y['cleared'] and y['inSync'] and all(s['taken'] for s in y['items']))
        self.assertIn(ELITE, HW._owned(out)[0]['lucia'])
        self.assertIs(G._watch_keys(out)[PALMER], True)
        st1 = fl.Stats(fl.Save(out).text(fl.STATS))
        self.assertEqual(st1.value(K.NC, 'collectibles'), st0.value(K.NC, 'collectibles') + 1)
        r = G.read(out)
        self.assertTrue(r['sectionsInSync'] and r['allGangs']['countersMatchLocations'])
        self.assertNotIn(PALMER, [h['owner'] for h in HW.read(out)['locations']])
        self.assertEqual(G.apply(out, {'clear_found': [x['id']], 'experimental': True}), (out, []))   # twice: nothing

    def test_all_leaves_it_and_the_watches_pick_still_waits(self):
        _, log = G.apply(self.b, {'clear_found': 'all', 'experimental': True})
        self.assertNotIn(fl.hexid(fl.joaat(PALMER)), [e['id'] for e in log if e['what'] == 'gang_clear'])
        self.assertIn('crowex009', K._held_out_watches(K._tables(fl.Save(self.b).text(K.SEC)), fl.Stats(fl.Save(self.b).text(fl.STATS))))


if __name__ == '__main__':
    unittest.main()
