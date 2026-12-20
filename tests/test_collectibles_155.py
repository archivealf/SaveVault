"""1.55.0 collectibles (collectibles2 CARD ITEMS, CARD SETS, WYMAN'S SHELLS, HIDEOUT WATCHES): the 480 cards' items given
as a pickup writes them (GitHub #121), every card but one player per set (experimental), the 15 Wyman shell keys never
swept and an experimental undo of a sweep (#166), and the 8 gang hideout watch keys kept out of the watches pick, with
an experimental repair (#116, #138). Synthetic saves for the rules; the owner's saves, read only, for the round trips."""
import collections
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import carddata
import checklist
import collectibles2 as K
import featurelib as fl
import gangs
import items
import test_collectibles2_kenton as base

SWEEP = 1795833171                                   # one timestamp on many entries: a bulk edit's
GIVE = {'categories': ['cards'], 'card_items': 'give', 'card_character': 'lucia'}


def entries(b, table, keys):
    tabs = K._tables(fl.Save(b).text(K.SEC))
    return [K._entry(tabs, table, tabs[table]['pos'][k][0]) for k in keys]


def stat(b, base_, qual):
    return synth.stats_of(b).value(base_, qual)


def cat(b, key):
    return next(c for c in K.read(b)['categories'] if c['key'] == key)


def taken_rows(owners):
    """Stats rows of a hideout whose watch slot is taken (gangs.py: 0e3a164e under a slot labelled with a watch)."""
    return ([('bool', gangs.B_SLOT_TAKEN, gangs.SLOTS[0], o, True) for o in owners] +
            [('int32', gangs.B_SLOT_ITEM, gangs.SLOTS[0], o, 0x6a3946ae) for o in owners])


def swept(keys, extra=40):
    """keys found with a timestamp a bulk edit shared (padded with flamingos so SWEEP_MIN is passed)."""
    pad = list(K.FLAMINGOS.values())[:extra]
    return {k: (SWEEP, K.DONE) for k in list(keys) + pad}


class CardData(unittest.TestCase):
    def test_every_card_has_one_item_team_player_and_label(self):
        keys = [r[0] for r in carddata.CARDS]
        self.assertEqual(keys, K.CARDS)
        self.assertEqual(len({r[1] for r in carddata.CARDS}), 480)
        teams = collections.defaultdict(set)
        for _, _, team, player, label in carddata.CARDS:
            teams[team].add(player)
            self.assertTrue(label and '—' not in label)
        self.assertEqual(len(teams), 18)
        self.assertEqual({t: len(p) for t, p in teams.items() if len(p) != 12}, {'delights': 18})
        self.assertEqual(set(carddata.TEAM_NAMES), set(teams))

    def test_the_pairs_the_game_wrote_on_a_pickup(self):
        # dev_notes/cards_121.md: the game-written pickups
        for k, i in ((0xdacfae14, 0xaed8c9f4), (0xe33a6d7a, 0xdc2dcd96), (0x351ae1d5, 0x6eab07b0), (0x31934269, 0x78830409)):
            self.assertEqual(K.CARD_ITEM[k], i)
        self.assertEqual(K.CARD_LABEL[0xdacfae14], 'Duke King (Silver)')

    def test_key_pattern(self):
        self.assertEqual(fl.joaat('collectiblecardsswingerskingsilver'), 0xdacfae14)
        self.assertEqual(fl.joaat('collectiblecardsedunisurgeonpink'), 0xe33a6d7a)
        self.assertEqual((K.CARD_TEAM[0xdacfae14], K.CARD_PLAYER[0xdacfae14]), ('swingers', 'king'))


class CardRules(unittest.TestCase):
    def test_give_needs_a_character(self):
        for who in (None, 'nobody'):
            with self.assertRaises(fl.FeatureError) as e:
                K.apply(base.save(), {'categories': ['cards'], 'card_items': 'give', **({'card_character': who} if who else {})})
            self.assertEqual(str(e.exception), 'bad_request')

    def test_card_items_still_required(self):
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(base.save(), {'categories': ['cards']})
        self.assertEqual(str(e.exception), 'card_items_unknown')

    def test_sets_need_the_opt_in_and_give(self):
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(base.save(), dict(GIVE, cards='sets_but_one'))
        self.assertEqual(str(e.exception), 'unproven_format')
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(base.save(), {'categories': ['cards'], 'card_items': 'skip', 'cards': 'sets_but_one', 'experimental': ['cardsets']})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_repairs_need_their_opt_in(self):
        for r, x in (('wyman_shells', 'wymanshells'), ('hideout_watches', 'hideoutwatches')):
            with self.assertRaises(fl.FeatureError) as e:
                K.apply(base.save(), {'categories': [], 'repair': [r]})
            self.assertEqual(str(e.exception), 'unproven_format', r)
            K.apply(base.save(), {'categories': [], 'repair': [r], 'experimental': [x]})
        with self.assertRaises(fl.FeatureError):
            K.apply(base.save(), {'categories': [], 'repair': ['everything']})

    def test_a_save_without_an_inventory_is_refused_not_damaged(self):
        with self.assertRaises(Exception):
            K.apply(base.save(), GIVE)
        self.assertIsNone(cat(base.save(), 'cards')['items'])

    def test_sets_plan_leaves_one_untouched_player_per_team(self):
        tabs = K._tables(fl.Save(base.save()).text(K.SEC))
        plan = K._sets_plan(tabs)
        self.assertEqual(len(plan), 18)
        for p in plan:
            self.assertTrue(p['player'])
            team = [k for k in K.CARDS if K.CARD_TEAM[k] == p['team']]
            self.assertEqual(sorted(p['leftOut'] + p['mark']), sorted(team))
            self.assertEqual({K.CARD_PLAYER[k] for k in p['leftOut']}, {p['player']})
        self.assertEqual(sum(len(p["leftOut"]) for p in plan), 13 + 5 * 3)   # 13 one-card players, 5 three-colour ones

    def test_a_player_with_a_card_found_is_never_left_out(self):
        found = {k: (1796000000, K.DONE, 1, 0) for k in K.CARDS if K.CARD_TEAM[k] == 'bywrestling' and K.CARD_PLAYER[k] != 'shovel'}
        tabs = K._tables(fl.Save(base.save(infinite=found)).text(K.SEC))
        p = next(p for p in K._sets_plan(tabs) if p['team'] == 'bywrestling')
        self.assertEqual(p['player'], 'shovel')
        every = {k: (1796000000, K.DONE, 1, 0) for k in K.CARDS if K.CARD_TEAM[k] == 'bywrestling'}
        tabs = K._tables(fl.Save(base.save(infinite=every)).text(K.SEC))
        self.assertIsNone(next(p for p in K._sets_plan(tabs) if p['team'] == 'bywrestling')['player'])


class Shells(unittest.TestCase):
    def test_fifteen_keys_with_the_known_cars(self):
        self.assertEqual(len(set(K.WYMAN_SHELLS_ALL)), 15)
        for ks in K.WYMAN_SHELLS.values():
            self.assertTrue(set(ks) <= set(K.WYMAN_SHELLS_ALL))
        self.assertEqual(K.WYMAN_SHELLS['mamba'], (0xd2637ee8, 0x50c8c888))
        self.assertFalse(set(K.WYMAN_SHELLS_ALL) & set(K.SCAN146))

    def test_never_in_unidentified_or_everything(self):
        src = base.save(unique={k: (1795833664, K.DONE) for k in K.WYMAN.values()}, story_pct=100.0)   # gate open
        tabs = K._tables(fl.Save(src).text(K.SEC))
        self.assertFalse(set(K._unnamed_unique(tabs)) & set(K.WYMAN_SHELLS_ALL))
        self.assertEqual(cat(src, 'unidentified')['entries'], K.N_ENTRIES['U'] - len(K._known_sets()[0] & set(tabs['U']['pos'])))
        out, _ = K.apply(src, {'categories': ['everything'], 'card_items': 'skip', 'watch_items': 'skip'})
        self.assertTrue(all(e == (0, 0) for e in entries(out, 'U', K.WYMAN_SHELLS_ALL)))
        out, _ = K.apply(src, {'categories': ['unidentified'], 'experimental': ['unidentified']})
        self.assertTrue(all(e == (0, 0) for e in entries(out, 'U', K.WYMAN_SHELLS_ALL)))
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(src, {'categories': ['unidentified'], 'unidentified': ['%08x' % K.WYMAN_SHELLS_ALL[0]], 'experimental': ['unidentified']})
        self.assertEqual(str(e.exception), 'unknown_collectible')

    def test_undo_resets_only_the_swept_shells(self):
        own = {K.WYMAN_SHELLS['transgressor'][0]: (1795732743, K.DONE)}                  # scanned in play
        src = base.save(unique={**swept(K.WYMAN_SHELLS_ALL[:10]), **own})
        r = K.read(src)
        self.assertEqual(r['other']['wymanShells']['swept'], 10 - (K.WYMAN_SHELLS['transgressor'][0] in K.WYMAN_SHELLS_ALL[:10]))
        out, log = K.apply(src, {'categories': [], 'repair': ['wyman_shells'], 'experimental': ['wymanshells']})
        after = dict(zip(K.WYMAN_SHELLS_ALL, entries(out, 'U', K.WYMAN_SHELLS_ALL)))
        for k in K.WYMAN_SHELLS_ALL:
            self.assertEqual(after[k], own.get(k, (0, 0)), fl.hexid(k))
        undo = next(x for x in log if x['what'] == 'wyman_shells_reset')
        self.assertEqual(undo['kept'], [fl.hexid(k) for k in own])
        # nothing else moves: the flamingos sharing the stamp stay, and no counter changes
        self.assertTrue(all(e == (SWEEP, K.DONE) for e in entries(out, 'U', list(K.FLAMINGOS.values())[:40])))
        self.assertEqual(stat(out, 'numcollected', 'collectibles'), stat(src, 'numcollected', 'collectibles'))
        again, log2 = K.apply(out, {'categories': [], 'repair': ['wyman_shells'], 'experimental': ['wymanshells']})
        self.assertEqual((again, log2), (out, []))

    def test_a_shell_stamp_shared_by_few_entries_is_kept(self):
        src = base.save(unique={K.WYMAN_SHELLS_ALL[0]: (1795700000, K.DONE), K.WYMAN_SHELLS_ALL[1]: (1795700000, K.DONE)})
        out, _ = K.apply(src, {'categories': [], 'repair': ['wyman_shells'], 'experimental': ['wymanshells']})
        self.assertEqual(out, src)


class HideoutWatches(unittest.TestCase):
    OWNERS = [o for o, _ in K.HIDEOUT_WATCHES]
    KEYS = [K.WATCHES[w] for _, w in K.HIDEOUT_WATCHES]

    def test_the_eight_pairs(self):
        self.assertEqual(len(K.HIDEOUT_WATCHES), 8)
        for o, w in K.HIDEOUT_WATCHES:
            self.assertIn(o, gangs.MAP_NAMES)
            self.assertIn(w, K.WATCHES)
        self.assertEqual(dict(K.HIDEOUT_WATCHES)['compoundlapolillanegrasafehouse'], 'blancgiroux012')    # Watson Bay

    def test_the_watches_pick_leaves_an_unlooted_hideout_out(self):
        src = base.save(extra_rows=taken_rows(self.OWNERS[:3]))
        self.assertEqual(cat(src, 'watches')['hideoutHeld'], 5)
        out, log = K.apply(src, {'categories': ['watches'], 'watch_items': 'skip'})
        got = dict(zip(self.KEYS, entries(out, 'U', self.KEYS)))
        for n, k in enumerate(self.KEYS):
            self.assertEqual(got[k][1], K.DONE if n < 3 else 0)
        left = next(x for x in log if x['what'] == 'hideout_watches_left_out')
        self.assertEqual(sorted(left['watches']), sorted(w for _, w in K.HIDEOUT_WATCHES[3:]))
        self.assertEqual(next(x for x in log if x['what'] == 'watches')['marked'], 34 - 5)
        self.assertEqual(stat(out, 'numcollected', 'collectibles'), 29)
        # named one by one: left out too
        out2, _ = K.apply(src, {'categories': ['watches'], 'watch_items': 'skip', 'watches': [K.HIDEOUT_WATCHES[5][1]]})
        self.assertEqual(out2, src)

    def test_repair_resets_a_bulk_stamped_key_of_an_unlooted_hideout(self):
        keys = {k: (SWEEP, K.DONE) for k in K.WATCHES.values()}                            # all 34 by one edit
        rows = taken_rows(self.OWNERS[:2]) + [('int32', 'numcollected', 'collectibles', base.ST, 50)]
        src = base.save(unique={**swept([]), **keys}, extra_rows=rows)
        st = synth.stats_of(src)
        st.set('totalprogressmade', 'styles', fl.pct32(34, 70), 'styles')
        txt, _ = st.apply()
        s = fl.Save(src)
        s.set_text(fl.STATS, txt)
        src = s.build()
        stuck = K.read(src)['repairs']['hideoutWatches']['stuck']
        self.assertEqual([x['owner'] for x in stuck], self.OWNERS[2:])
        out, log = K.apply(src, {'categories': [], 'repair': ['hideout_watches'], 'experimental': ['hideoutwatches']})
        got = dict(zip(self.KEYS, entries(out, 'U', self.KEYS)))
        for n, k in enumerate(self.KEYS):
            self.assertEqual(got[k], (SWEEP, K.DONE) if n < 2 else (0, 0))
        others = [v for w, v in K.WATCHES.items() if v not in self.KEYS]
        self.assertTrue(all(e == (SWEEP, K.DONE) for e in entries(out, 'U', others)))
        self.assertEqual(stat(out, 'numcollected', 'collectibles') - stat(src, 'numcollected', 'collectibles'), -6)
        line = next(x for x in checklist.read(out)['lines'] if x['key'] == 'styles')
        self.assertAlmostEqual(stat(out, 'totalprogressmade', 'styles'), fl.pct32(34 - 6, 70), places=4)
        self.assertEqual(len(next(x for x in log if x['what'] == 'hideout_watches_reset')['hideouts']), 6)
        self.assertIsNotNone(line)
        self.assertEqual(K.read(out)['repairs']['hideoutWatches']['stuck'], [])

    def test_a_watch_picked_up_in_play_is_kept(self):
        own = {self.KEYS[0]: (1795527291, K.DONE)}                                         # its own time
        src = base.save(unique={**swept([]), **own})
        out, _ = K.apply(src, {'categories': [], 'repair': ['hideout_watches'], 'experimental': ['hideoutwatches']})
        self.assertEqual(out, src)


S = '/home/helm/projects/gta-6-save/saves/'
ISSUE116 = '/home/helm/sandbox/issue116/save/SARC0001'


def held(b):
    return items.held_items(b, K.CARD_ITEM.values())


@unittest.skipUnless(os.path.exists(S + 'SARC0001') and os.path.exists(S + 'SARC0000'), 'the owner\'s saves are not on this machine')
class RealSaves(unittest.TestCase):
    """Round trips on the owner's saves (read only; nothing of them is in the repository)."""

    def test_bulk_edited_save_gets_every_card_item(self):
        b = open(S + 'SARC0000', 'rb').read()                       # 479 found, 4 card items: the #121 state
        c0 = cat(b, 'cards')
        self.assertEqual((c0['items']['held'], c0['items']['missing']), (4, 475))
        out, log = K.apply(b, GIVE)
        self.assertEqual(cat(out, 'cards')['items']['missing'], 0)
        g = next(x for x in log if x['what'] == 'card_items')
        self.assertEqual((g['items'], g['character']), (475, 'lucia'))
        found = [k for k, e in zip(K.CARDS, entries(out, 'I', K.CARDS)) if e[1] == K.DONE]
        self.assertTrue({K.CARD_ITEM[k] for k in found} <= held(out))
        self.assertEqual(fl.Save(out).text(K.SEC), fl.Save(b).text(K.SEC))    # every card was found already
        again, log2 = K.apply(out, GIVE)
        self.assertEqual((again, log2), (out, []))

    def test_card_item_repair_alone(self):
        b = open(S + 'SARC0001', 'rb').read()                       # game-written: one card found without its item
        out, log = K.apply(b, {'categories': [], 'repair': ['card_items'], 'card_character': 'jason'})
        g = next(x for x in log if x['what'] == 'card_items')
        self.assertEqual(g['cards'], ['2703387e'])
        self.assertEqual(held(out) - held(b), {K.CARD_ITEM[0x2703387e]})
        for sec in (K.SEC, fl.STATS):
            self.assertEqual(fl.Save(out).text(sec), fl.Save(b).text(sec))

    def test_sets_but_one_on_a_played_save(self):
        b = open(S + 'SARC0001', 'rb').read()
        out, log = K.apply(b, dict(GIVE, cards='sets_but_one', experimental=['cardsets']))
        left = next(x for x in log if x['what'] == 'card_sets_left_open')['teams']
        self.assertEqual(sum(1 for t in left if t['player']), 18)
        after = dict(zip(K.CARDS, entries(out, 'I', K.CARDS)))
        before = dict(zip(K.CARDS, entries(b, 'I', K.CARDS)))
        for t in left:
            keys = [k for k in K.CARDS if K.CARD_TEAM[k] == t['team']]
            for k in keys:
                if K.CARD_PLAYER[k] == t['player']:
                    self.assertEqual(after[k], (0, 0, 0, 0))
                elif before[k][1] == K.RETURNED:
                    self.assertEqual(after[k], before[k])                        # sold: stays sold
                else:
                    self.assertEqual(after[k][1], K.DONE)
        found = [k for k in K.CARDS if after[k][1] == K.DONE]
        self.assertTrue({K.CARD_ITEM[k] for k in found} <= held(out))
        marked = next(x for x in log if x['what'] == 'cards')['marked']
        self.assertEqual(stat(out, 'numcollected', 'collectiblecards') - stat(b, 'numcollected', 'collectiblecards'), marked)

    def test_watches_pick_leaves_the_unlooted_hideout(self):
        b = open(S + 'SARC0001', 'rb').read()
        out, log = K.apply(b, {'categories': ['watches'], 'watch_items': 'skip'})
        self.assertEqual(next(x for x in log if x['what'] == 'hideout_watches_left_out')['watches'], ['blancgiroux011'])
        self.assertEqual(entries(out, 'U', [K.WATCHES['blancgiroux011']]), [(0, 0)])

    @unittest.skipUnless(os.path.exists(S + 'SARC0009'), 'save not on this machine')
    def test_shell_undo_on_a_save_another_tool_swept(self):
        b = open(S + 'SARC0009', 'rb').read()
        self.assertEqual(K.read(b)['other']['wymanShells']['swept'], 15)
        out, _ = K.apply(b, {'categories': [], 'repair': ['wyman_shells'], 'experimental': ['wymanshells']})
        tb, ta = K._tables(fl.Save(b).text(K.SEC)), K._tables(fl.Save(out).text(K.SEC))
        shells = {tb['U']['pos'][k][0] for k in K.WYMAN_SHELLS_ALL}
        for i in range(K.N_ENTRIES['U']):
            self.assertEqual(K._entry(ta, 'U', i), (0, 0) if i in shells else K._entry(tb, 'U', i))
        self.assertEqual(fl.Save(out).text(K.SEC).count(b','), fl.Save(b).text(K.SEC).count(b','))

    @unittest.skipUnless(os.path.exists(ISSUE116), 'the #116 save is not on this machine')
    def test_hideout_repair_on_the_116_save(self):
        b = open(ISSUE116, 'rb').read()
        stuck = [x['name'] for x in K.read(b)['repairs']['hideoutWatches']['stuck']]
        for name in ('Casa Guardia', 'Saber Shipping Facility', 'Watson Bay Safehouse'):
            self.assertIn(name, stuck)
        out, _ = K.apply(b, {'categories': [], 'repair': ['hideout_watches'], 'experimental': ['hideoutwatches']})
        self.assertEqual(stat(b, 'numcollected', 'collectibles') - stat(out, 'numcollected', 'collectibles'), len(stuck))
        self.assertEqual(cat(b, 'watches')['line']['value'] - cat(out, 'watches')['line']['value'], len(stuck))
        self.assertEqual(K.read(out)['repairs']['hideoutWatches']['stuck'], [])


if __name__ == '__main__':
    unittest.main()
