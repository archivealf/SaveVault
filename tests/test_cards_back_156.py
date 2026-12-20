"""1.56.0 (collectibles2 CARDS BACK, GitHub #121): on a save where a bulk edit marked the cards found, one player per
chosen set goes back to never found, (0, 0, 0, 0), and its card item comes out of the pocket, so the player's own
pickup completes the set again. Synthetic saves (base tables + a two-character inventory shaped as the game writes it,
nothing from a real save) for the rules and the round trips; the owner's saves, read only, where they are on this
machine."""
import collections
import json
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
import guns
import items
import money as M
import test_collectibles2_kenton as base
import test_consumables as cons

SWEEP = 1795833171                                   # one timestamp on many entries: a bulk edit's
BULK = (SWEEP, K.DONE, 1, 0)
OWN = 1795700000                                     # a pickup's own time
BACK = {'categories': [], 'repair': ['cards_back'], 'experimental': ['cardsback']}
J = M.joaat


def back(sets):
    return dict(BACK, card_sets=sets)


def player_keys(team, player):
    return [k for k in K.CARDS if K.CARD_TEAM[k] == team and K.CARD_PLAYER[k] == player]


def card_save(infinite=None, lucia=(), jason=(), cards=480, coll=500, sets=0, allsets=None, pct=100.0, qty=None):
    """Tables with every card at infinite.get(key, BULK); lucia/jason: card keys whose item that character holds in a
    pocket row (qty: {key: quantity} for other quantities); the counters a sweep leaves."""
    inf = {k: BULK for k in K.CARDS}
    inf.update(infinite or {})
    spawn = json.dumps({K.SCRIPT_BLOCK: {'$0xec2a7ce9': {'$0x45a134ec': {'$0xdee94c27': {'$0xebeb1c7f': base.SAVE_TIME}}}}},
                       separators=(',', ':')).encode()
    rows = [('int32', 'numcollected', q, base.ST, v) for q, v in (('collectiblesetscompleted', 0), ('sportcardsetscompleted', sets),
                                                                  ('allsets', sets if allsets is None else allsets),
                                                                  ('collectiblecards', cards), ('collectibles', coll))]
    rows += [('int32', 'lifetimemoneyearned', q, base.ST, 0) for q in ('soldsportscards', 'soldkentontreasures')]
    rows += [('float', 'totalprogressmade', ln['qual'], base.ST, pct if ln['key'] == 'cardsets' else 0.0) for ln in checklist.LINES]
    rows += [('float', 'totalprogressmade', 0, base.ST, 0.0)]
    q = qty or {}
    invs = [cons.inventory('lucia', {K.CARD_ITEM[k]: q.get(k, 1) for k in lucia}),
            cons.inventory('jason', {K.CARD_ITEM[k]: q.get(k, 1) for k in jason})]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    return synth.container([(K.SEC, synth.code_section(K.SEC, base.tables(None, inf))), (K.SPAWN, spawn),
                            (fl.STATS, synth.stats_section(rows)), (M.SEC_INV, inv_txt)])


def entries(b, keys):
    tabs = K._tables(fl.Save(b).text(K.SEC))
    return {k: K._entry(tabs, 'I', tabs['I']['pos'][k][0]) for k in keys}


def cards(b):
    return next(c for c in K.read(b)['categories'] if c['key'] == 'cards')


def stat(b, q, base_='numcollected'):
    return synth.stats_of(b).value(base_, q)


def held(b):
    return items.held_items(b, K.CARD_ITEM.values())


class Evidence(unittest.TestCase):
    def test_the_set_counter_is_cracked(self):
        self.assertEqual(J('sportcardsetscompleted'), 0x3207163f)
        self.assertEqual(K.CARD_SETS_DONE, ('numcollected', 'sportcardsetscompleted'))
        self.assertEqual(fl.h(K.CARD_SETS_TURNED_IN[1]), 0x3207163f)

    def test_the_card_kinds(self):
        stamps = {SWEEP: 400, OWN: 1}
        self.assertEqual(K._card_kind((0, 0, 0, 0), stamps), 'zero')
        self.assertEqual(K._card_kind(BULK, stamps), 'bulk')
        self.assertEqual(K._card_kind((1796121736, K.DONE, 2, 0), stamps), 'again')     # the #121 duplicate pickup
        for e in ((OWN, K.DONE, 1, 0), (OWN, K.RETURNED, 1, 1), (OWN, K.RETURNED, 2, 1), (SWEEP, K.DONE, 1, 1)):
            self.assertEqual(K._card_kind(e, stamps), 'own', e)


class Plan(unittest.TestCase):
    def test_a_swept_save_has_every_set_ready(self):
        sb = cards(card_save())['setsBack']
        self.assertEqual(len(sb['ready']), 18)
        teams = {t['team']: t for t in sb['teams']}
        self.assertEqual(sum(len(t['keys']) for t in teams.values()), 13 + 5 * 3)   # 13 one-card players, 5 three-colour
        for t in teams.values():
            self.assertEqual({K.CARD_PLAYER[int(k, 16)] for k in t['keys']}, {t['player']})
            self.assertEqual(t['cards'], [K.CARD_SHOWN[int(k, 16)] for k in t['keys']])   # #403: the game's names
        self.assertEqual(K.read(card_save())['repairs']['cardsBack']['ready'], list(K.CARD_TEAMS))

    def test_a_player_with_a_card_of_their_own_is_never_put_back(self):
        own = {k: (OWN + n, K.DONE, 1, 0) for n, k in enumerate(player_keys('bywrestling', 'lukex'))}
        t = next(x for x in cards(card_save(own))['setsBack']['teams'] if x['team'] == 'bywrestling')
        self.assertEqual(t['status'], 'ready')
        self.assertNotEqual(t['player'], 'lukex')

    def test_a_set_completed_in_play_is_counted_and_never_reopened(self):
        own = {k: (OWN + n, K.DONE, 1, 1) for n, k in enumerate(K.CARDS) if K.CARD_TEAM[k] == 'hooker'}
        own[next(k for k in K.CARDS if K.CARD_TEAM[k] == 'hooker')] = BULK          # a colour the sweep added
        src = card_save(own, sets=1)
        sb = cards(src)['setsBack']
        self.assertIn('hooker', sb['counted'])
        self.assertNotIn('hooker', sb['ready'])
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(src, back(['hooker']))
        self.assertEqual(str(e.exception), 'card_set_not_offered')
        out, log = K.apply(src, back('all'))
        done = next(x for x in log if x['what'] == 'card_sets_back')
        self.assertEqual(len(done['sets']), 17)
        self.assertEqual(stat(out, 'sportcardsetscompleted'), 1)                       # never lowered
        self.assertEqual(entries(out, own), entries(src, own))

    def test_a_set_with_a_player_never_found_is_open(self):
        zero = {k: (0, 0, 0, 0) for k in player_keys('swingers', 'king')}
        t = next(x for x in cards(card_save(zero))['setsBack']['teams'] if x['team'] == 'swingers')
        self.assertEqual((t['status'], t['player']), ('open', 'king'))
        src = card_save(zero, pct=0.0)                          # the 100% figure as the checklist works it out
        self.assertEqual(K.apply(src, back(['swingers'])), (src, []))

    def test_a_card_in_a_row_of_another_shape_is_left(self):
        keys = [k for k in K.CARDS if K.CARD_TEAM[k] == 'bywrestling']                  # one colour per player
        src = card_save(jason=keys, qty={k: 2 for k in keys})
        t = next(x for x in cards(src)['setsBack']['teams'] if x['team'] == 'bywrestling')
        self.assertEqual(t['status'], 'stuck')
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(src, back(['bywrestling']))
        self.assertEqual(str(e.exception), 'card_set_not_offered')
        src2 = card_save(jason=keys[:11], qty={k: 2 for k in keys[:11]})               # the twelfth is still free
        t2 = next(x for x in cards(src2)['setsBack']['teams'] if x['team'] == 'bywrestling')
        self.assertEqual((t2['status'], t2['keys']), ('ready', [fl.hexid(keys[11])]))


class Rules(unittest.TestCase):
    def test_needs_the_opt_in(self):
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(card_save(), {'categories': [], 'repair': ['cards_back'], 'card_sets': ['panic']})
        self.assertEqual(str(e.exception), 'unproven_format')

    def test_needs_the_sets(self):
        for sets in (None, [], 'panic', 7):
            with self.assertRaises(fl.FeatureError) as e:
                K.apply(card_save(), dict(BACK, **({} if sets is None else {'card_sets': sets})))
            self.assertEqual(str(e.exception), 'bad_request', sets)
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(card_save(), back(['panic', 'nosuchteam']))
        self.assertEqual(str(e.exception), 'unknown_card_set')

    def test_not_with_marking_cards_found(self):
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(card_save(), dict(back(['panic']), categories=['cards'], card_items='skip'))
        self.assertEqual(str(e.exception), 'bad_request')


class RoundTrip(unittest.TestCase):
    def setUp(self):
        self.again = player_keys('amhero', 'flamer')[0]
        self.src = card_save({self.again: (1796121736, K.DONE, 2, 0)},                 # picked up again after the sweep
                             lucia=[k for k in K.CARDS if K.CARD_TEAM[k] == 'panic'],
                             jason=[k for k in K.CARDS if K.CARD_TEAM[k] in ('amhero', 'swingers')], cards=481, coll=600)

    def test_put_back_and_again(self):
        src = self.src
        sb = {t['team']: t for t in cards(src)['setsBack']['teams']}
        want = ['panic', 'amhero', 'swingers']
        reset = [int(k, 16) for t in want for k in sb[t]['keys']]
        self.assertEqual(sb['amhero']['player'], 'flamer')                              # three colours, fewest first
        out, log = K.apply(src, back(want))
        done = next(x for x in log if x['what'] == 'card_sets_back')
        self.assertTrue(done['experimental'])
        self.assertEqual([x['team'] for x in done['sets']], want)
        self.assertEqual(done['sets'][1]['pockets'], {'jason': 3})
        self.assertEqual(done['itemsTakenOut'], {'lucia': 1, 'jason': 4})
        # the entries: exactly the reset ones go to (0, 0, 0, 0)
        before, after = entries(src, K.CARDS), entries(out, K.CARDS)
        for k in K.CARDS:
            self.assertEqual(after[k], (0, 0, 0, 0) if k in reset else before[k], fl.hexid(k))
        # the items: exactly theirs come out of the pockets
        self.assertEqual(held(src) - held(out), {K.CARD_ITEM[k] for k in reset})
        # the counters a pickup raises go down by the foundCounts that went (Flamer's again entry counts 2)
        gone = sum(before[k][2] for k in reset)
        self.assertEqual(gone, len(reset) + 1)
        self.assertEqual(stat(src, 'collectiblecards') - stat(out, 'collectiblecards'), gone)
        self.assertEqual(stat(src, 'collectibles') - stat(out, 'collectibles'), gone)
        for q in ('sportcardsetscompleted', 'allsets', 'collectiblesetscompleted'):
            self.assertEqual(stat(out, q), stat(src, q), q)
        self.assertEqual(stat(out, 'soldsportscards', 'totalprogressmade'), 100.0)       # left as it is
        # only the three sections the repair owns change, and the inventories stay readable by the game's rules
        a, z = synth.sections(src), synth.sections(out)
        self.assertEqual({h for h in a if a[h] != z[h]}, {K.SEC, fl.STATS, M.SEC_INV})
        _, invs = guns._inventories(fl.Save(out).text(M.SEC_INV))
        for who, _, n in guns.CHARACTERS:
            guns._view(invs[n], who)
        # the sets read open now, the others still ready; the same edit again changes nothing
        sb2 = cards(out)['setsBack']
        self.assertEqual(sorted(sb2['open']), sorted(want))
        self.assertEqual(len(sb2['ready']), 15)
        self.assertEqual(K.apply(out, back(want)), (out, []))
        # giving the missing cards afterwards leaves the reopened ones on the map
        given, _ = K.apply(out, {'categories': [], 'repair': ['card_items'], 'card_character': 'lucia'})
        self.assertFalse(held(given) & {K.CARD_ITEM[k] for k in reset})

    def test_all(self):
        out, log = K.apply(self.src, back('all'))
        self.assertEqual(len(next(x for x in log if x['what'] == 'card_sets_back')['sets']), 18)
        self.assertEqual(cards(out)['setsBack']['ready'], [])
        self.assertEqual(K.apply(out, back('all')), (out, []))

    def test_counters_never_below_the_cards_found_in_play(self):
        own = {k: (OWN + n, K.DONE, 1, 0) for n, k in enumerate(player_keys('delights', 'fvicki') + player_keys('eduni', 'surgeon'))}
        src = card_save(own, cards=4, coll=16)                                          # a tool that raised neither
        out, log = K.apply(src, back('all'))
        self.assertEqual(next(x for x in log if x['what'] == 'card_sets_back')['counterLowered'], 0)
        self.assertEqual((stat(out, 'collectiblecards'), stat(out, 'collectibles')), (4, 16))

    def test_drop_pocket_rows_takes_only_those_rows(self):
        src = self.src
        ids = [K.CARD_ITEM[k] for k in K.CARDS if K.CARD_TEAM[k] == 'swingers'][:2]
        out, gone = items.drop_pocket_rows(src, ids)
        self.assertEqual(gone, {'jason': ids})
        self.assertEqual(held(src) - held(out), set(ids))
        a, z = synth.sections(src), synth.sections(out)
        self.assertEqual({h for h in a if a[h] != z[h]}, {M.SEC_INV})
        _, i0 = guns._inventories(fl.Save(src).text(M.SEC_INV))
        _, i1 = guns._inventories(fl.Save(out).text(M.SEC_INV))
        self.assertEqual(i0[0], i1[0])                                                  # Lucia's untouched
        self.assertEqual(items.drop_pocket_rows(out, ids), (out, {}))
        with self.assertRaises(fl.FeatureError) as e:
            items.drop_pocket_rows(card_save(lucia=[K.CARDS[0]], qty={K.CARDS[0]: 3}), [K.CARD_ITEM[K.CARDS[0]]])
        self.assertEqual(str(e.exception), 'items_layout')


S = '/home/helm/projects/gta-6-save/saves/'
VIC = S + 'test vicos/sdimg_SAVEDATASARC0000/SARC0000'


def real(name):
    return open(name if name.startswith('/') else S + name, 'rb').read()


@unittest.skipUnless(os.path.exists(S + 'SARC0000') and os.path.exists(S + 'SARC0001'), 'the owner\'s saves are not on this machine')
class RealSaves(unittest.TestCase):
    """Round trips on the owner's saves (read only; nothing of them is in the repository)."""

    def test_a_played_save_is_never_offered(self):
        sb = cards(real('SARC0001'))['setsBack']                                        # game-written, 152 cards
        self.assertEqual((sb['ready'], len(sb['open'])), ([], 18))
        c = cards(real('SARC0001'))
        self.assertEqual((c['setsCompleted'], c['allSets']), (0, 8))                    # 8 Kenton sets + 0 card sets

    def test_the_121_save_given_and_put_back(self):
        b = real('SARC0000')                                                            # swept, one card picked up again
        c = cards(b)
        self.assertEqual((len(c['setsBack']['ready']), c['setsCompleted']), (18, 0))
        given, _ = K.apply(b, {'categories': [], 'repair': ['card_items'], 'card_character': 'jason'})
        out, log = K.apply(given, back(['swingers', 'panic', 'amhero']))
        done = next(x for x in log if x['what'] == 'card_sets_back')
        reset = [int(k, 16) for t in cards(given)['setsBack']['teams'] if t['team'] in ('swingers', 'panic', 'amhero') for k in t['keys']]
        self.assertEqual(done['reset'], len(reset))
        self.assertEqual(sum(done['itemsTakenOut'].values()), len(reset))
        self.assertTrue(all(e == (0, 0, 0, 0) for e in entries(out, reset).values()))
        self.assertFalse(held(out) & {K.CARD_ITEM[k] for k in reset})
        self.assertEqual(stat(given, 'collectiblecards') - stat(out, 'collectiblecards'), len(reset))
        a, z = synth.sections(given), synth.sections(out)
        self.assertEqual({h for h in a if a[h] != z[h]}, {K.SEC, fl.STATS, M.SEC_INV})
        self.assertEqual(K.apply(out, back(['swingers', 'panic', 'amhero'])), (out, []))

    @unittest.skipUnless(os.path.exists(VIC), 'the VIC save is not on this machine')
    def test_vic_its_three_own_sets_are_counted(self):
        b = real(VIC)
        c = cards(b)
        self.assertEqual(sorted(c['setsBack']['counted']), ['bywrestling', 'delights', 'hooker'])
        self.assertEqual((c['setsCompleted'], c['allSets']), (3, 9))                    # 6 Kenton sets + 3 card sets
        out, _ = K.apply(b, back('all'))
        self.assertEqual(stat(out, 'sportcardsetscompleted'), 3)
        self.assertEqual(sorted(cards(out)['setsBack']['counted']), ['bywrestling', 'delights', 'hooker'])

    @unittest.skipUnless(os.path.exists(S + 'SARC0009'), 'save not on this machine')
    def test_a_tool_that_raised_no_counter(self):
        b = real('SARC0009')
        out, log = K.apply(b, back('all'))
        self.assertEqual(next(x for x in log if x['what'] == 'card_sets_back')['counterLowered'], 0)
        self.assertEqual(stat(out, 'collectiblecards'), stat(b, 'collectiblecards'))


if __name__ == '__main__':
    unittest.main()
