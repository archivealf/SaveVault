"""money: a cash edit changes the edited protagonist's own cash stat (moneyownednowpocket, by owner, never by value:
Lucia and Jason can hold the same amount) and moves that protagonist's cash-plus-bank stat (moneyownednow, 274 = 262 +
cash) by as much; the money stats are found by their names in the save's base-name table, with the usual indexes
(265, 262, 274, 275) for a save that doesn't name them. Synthetic saves only (pull request #38)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import money as M
import savedit

LUCIA, JASON = 0, 1


def col(kind, vals):
    return {'$content': kind, '$data': list(vals)}


def inventory(cash, bank=None):
    """One protagonist: a wallet's cash row, and a checking account with one money row when bank is given."""
    rows = [(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1)]
    parents = [100]
    if bank is not None:
        box, slot, _ = M.CHECKING_BOXES[1]                  # the 85,000 box
        rows += [(101, 0, M.joaat('bank_checking'), M.joaat('slotid_banks'), 1), (102, 1, box, M.BOX_SLOT, 1),
                 (200, 2, M.MONEY_CAT, slot, bank)]
        parents += [101, 102]
    rows.append((201, 0, M.MONEY_CAT, M.CASH_SLOT, cash))
    return {M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
                       M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
                       M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
            M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: col('int64_array', parents)}


def save(cash, banks=(None, None), stats=(), names=None, rows=None):
    """cash: (Lucia's, Jason's) wallet; stats: [(base index, owner, value)] in the int64 group, in that order, or with
    rows (a number of rows) [(row, base index, owner, value)], the other rows empty; names: the base-name table, or None
    for a save without one."""
    invs = [inventory(c, b) for c, b in zip(cash, banks)]
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': invs}}}, separators=(',', ':')).encode()
    if rows is not None:
        table = [(0, 0, 0)] * rows
        for r, base, owner, value in stats:
            table[r] = (base, owner, value)
        stats = table
    group = {'$0x92f37a48': col('int_array', [s[0] for s in stats]), '$0x4d20ff5b': col('int_array', [0] * len(stats)),
             '$0x46be9d78': col('int_array', [s[1] for s in stats]), '$0x450ce2f0': col('int64_array', [s[2] for s in stats])}
    root = {'$0x97232209': group}
    if names is not None:
        root.update({M.K_STAT_NAMES: list(names), '$0x592f1d24': [0], '$0xe93457ea': [0, M.joaat('charlucia'), M.joaat('charjason')]})
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': root}}, separators=(',', ':')).encode()
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])


def money_stats(b):
    """{(base index, owner): value} of the int64 group."""
    info = M.scan(b)
    return {(sid, o): v for sid, o, v in zip(info['statIds'], info['statChars'], info['stats'])}


def item(b, inv, kind):
    return next(x for x in M.scan(b)['items'] if x['inv'] == inv and x['kind'] == kind)


def change(b, inv, kind, value, **kw):
    x = item(b, inv, kind)
    return dict({'inv': inv, 'idx': x['idx'], 'value': x['value'], 'newValue': value}, **kw)


CASH, BANK, BOTH = M.STAT_CASH, M.STAT_CHECKING, M.STAT_CASH_PLUS_CHECKING


class SameCash(unittest.TestCase):
    """Lucia and Jason with the same cash: editing one leaves the other's stats as they were. The cash stats sit where
    every game-written save has them: Jason's at row 552, Lucia's at row 3273."""
    def setUp(self):
        self.b = save((5000, 5000), rows=4967, stats=[(10, BANK, 1, 10000), (3273, CASH, 1, 5000), (11, BOTH, 1, 15000),
                                                      (20, BANK, 2, 20000), (552, CASH, 2, 5000), (21, BOTH, 2, 25000)])

    def test_lucia(self):
        out, _ = M.patch(self.b, [change(self.b, LUCIA, 'cash', 12345)])
        st = money_stats(out)
        self.assertEqual((st[(CASH, 1)], st[(BOTH, 1)], st[(BANK, 1)]), (12345, 22345, 10000))     # 274 = 262 + cash
        self.assertEqual((st[(CASH, 2)], st[(BOTH, 2)], st[(BANK, 2)]), (5000, 25000, 20000))      # Jason's as they were
        self.assertEqual((item(out, LUCIA, 'cash')['value'], item(out, JASON, 'cash')['value']), (12345, 5000))
        self.assertEqual(M.scan(out)['statCash'], [12345, 5000])

    def test_jason_lowered(self):
        out, _ = M.patch(self.b, [change(self.b, JASON, 'cash', 0)])
        st = money_stats(out)
        self.assertEqual((st[(CASH, 2)], st[(BOTH, 2)]), (0, 20000))
        self.assertEqual((st[(CASH, 1)], st[(BOTH, 1)]), (5000, 15000))

    def test_both_in_one_edit(self):
        out, _ = M.patch(self.b, [change(self.b, LUCIA, 'cash', 7000), change(self.b, JASON, 'cash', 9000)])
        st = money_stats(out)
        self.assertEqual((st[(CASH, 1)], st[(BOTH, 1)], st[(CASH, 2)], st[(BOTH, 2)]), (7000, 17000, 9000, 29000))


class StepWithTheBank(unittest.TestCase):
    def test_cash_and_bank_of_one_protagonist_in_one_edit(self):
        # both move 274: each from what the other left, so it ends at 262 + cash
        b = save((5000, 100), banks=(10000, None), stats=[(BANK, 1, 10000), (CASH, 1, 5000), (BOTH, 1, 15000)])
        for order in (1, -1):
            out, _ = M.patch(b, [change(b, LUCIA, 'cash', 6000), change(b, LUCIA, 'bank', 12000)][::order])
            st = money_stats(out)
            self.assertEqual((st[(BANK, 1)], st[(CASH, 1)], st[(BOTH, 1)]), (12000, 6000, 18000))

    def test_a_cash_stat_behind_the_wallet_moves_nothing(self):
        # A2's Lucia: 17,250 in the wallet, 7,250 in the stat (274 = 262 + 7,250): the stats stay as the game left them
        b = save((17250, 0), stats=[(BANK, 1, 49135), (CASH, 1, 7250), (BOTH, 1, 56385)])
        out, log = M.patch(b, [change(b, LUCIA, 'cash', 20000)])
        self.assertEqual(money_stats(out), money_stats(b))
        self.assertEqual(item(out, LUCIA, 'cash')['value'], 20000)
        self.assertNotIn('stat_cash', [x['what'] for x in log])


class ByName(unittest.TestCase):
    """The base-name table says where each money stat is; the usual indexes are only for a save that doesn't say."""
    WHERE = {'moneyownednowsavings': 10, 'moneyownednowbank': 11, 'moneyownednow': 12, 'moneyownednowpocket': 13}

    def names(self, money=True):
        table = [M.joaat('other_stat_%d' % i) for i in range(300)]     # 262, 265, 274 and 275 name other stats
        if money:
            for name, i in self.WHERE.items():
                table[i] = M.joaat(name)
        return table

    def test_bases(self):
        self.assertEqual(M.money_bases(self.names()), {'cash': 13, 'checking': 11, 'combined': 12, 'savings': 10})
        self.assertEqual(M.money_bases(None), {'cash': 265, 'checking': 262, 'combined': 274, 'savings': 275})
        self.assertEqual(M.money_bases(self.names(money=False)), dict.fromkeys(('cash', 'checking', 'combined', 'savings')))
        short = [M.joaat('moneyownednowpocket'), M.joaat('other')]       # names only the cash stat: the rest as usual
        self.assertEqual(M.money_bases(short), {'cash': 0, 'checking': 262, 'combined': 274, 'savings': 275})

    def test_named_rows_change_and_the_stats_at_the_usual_indexes_do_not(self):
        b = save((5000, 5000), names=self.names(),
                 stats=[(13, 1, 5000), (12, 1, 9000), (11, 1, 4000), (13, 2, 5000), (12, 2, 5000),
                        (CASH, 1, 5000), (BOTH, 1, 9000), (CASH, 2, 5000)])      # other stats holding the same values
        self.assertEqual(M.scan(b)['statCash'], [5000, 5000])
        out, _ = M.patch(b, [change(b, LUCIA, 'cash', 6000)])
        st = money_stats(out)
        self.assertEqual((st[(13, 1)], st[(12, 1)], st[(13, 2)], st[(12, 2)]), (6000, 10000, 5000, 5000))
        self.assertEqual((st[(CASH, 1)], st[(BOTH, 1)], st[(CASH, 2)]), (5000, 9000, 5000))

    def test_a_save_that_names_other_stats_there_has_no_money_stats(self):
        b = save((5000, 0), names=self.names(money=False), stats=[(CASH, 1, 5000), (BOTH, 1, 9000)])
        self.assertEqual(M.scan(b)['statCash'], [None, None])
        out, _ = M.patch(b, [change(b, LUCIA, 'cash', 6000)])
        self.assertEqual(money_stats(out), money_stats(b))
        self.assertEqual(item(out, LUCIA, 'cash')['value'], 6000)

    def test_a_short_stats_group_reads(self):
        # the cash stats used to be read at fixed rows 552 and 3273, which a save with fewer rows doesn't have
        b = save((5000, 300), stats=[(CASH, 2, 300)])
        self.assertEqual(M.scan(b)['statCash'], [None, 300])

    def test_the_stats_editor_protects_the_named_rows(self):
        stats = [(13, 1, 5000), (12, 1, 9000), (CASH, 1, 5000)]
        b = save((5000, 0), names=self.names(), stats=stats)
        sec = synth.sections(b)[M.SEC_STAT]
        self.assertEqual(sorted(savedit.stats_table(sec)['protected'][savedit.MONEY_GROUP]), [10, 11, 12, 13])

        def edit(row):
            base, owner, value = stats[row]
            return {'group': savedit.MONEY_GROUP, 'row': row, 'base': base, 'qual': 0, 'owner': owner, 'value': value,
                    'newValue': value + 1}
        for row in (0, 1):
            with self.assertRaises(savedit.SaveError) as e:
                savedit.apply(b, {'stats': [edit(row)]})
            self.assertEqual(str(e.exception), 'protected_stat')
        out, _ = savedit.apply(b, {'stats': [edit(2)]})                  # another stat at index 265 here
        self.assertEqual(money_stats(out)[(CASH, 1)], 5001)


def inv_cols(rows, parents):
    return {M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
                       M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
                       M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
            M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: col('int64_array', parents)}


def inv_wallet(cash):
    rows = [(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1), (201, 0, M.MONEY_CAT, M.CASH_SLOT, cash)]
    return inv_cols(rows, [100])


def inv_no_wallet():
    """A protagonist early in the story: a wallet item but no currency_cash row (the game stores no $0 balance)."""
    return inv_cols([(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1)], [100])


def save_invs(invs, stats=()):
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': invs}}}, separators=(',', ':')).encode()
    group = {'$0x92f37a48': col('int_array', [s[0] for s in stats]), '$0x4d20ff5b': col('int_array', [0] * len(stats)),
             '$0x46be9d78': col('int_array', [s[1] for s in stats]), '$0x450ce2f0': col('int64_array', [s[2] for s in stats])}
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': group}}}, separators=(',', ':')).encode()
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])


class WalletPresence(unittest.TestCase):
    """.silenthate. (Discord): only Jason's cash field showed, Lucia's was missing. When a protagonist's wallet holds no
    cash, the game stores no currency_cash row, so scan lists no 'cash' item for them: expected, not a bug, and the
    editor must not fabricate or create a money box. The page (Lucia inv 0, Jason inv 1) sees one cash item and not the
    other and names the one with no cash. This matches a real PS5 save seen on Discord (Jason 15,244, Lucia none)."""

    def test_both_wallets_show_both_cash(self):
        info = M.scan(save_invs([inv_wallet(5000), inv_wallet(7000)]))
        self.assertEqual({x['inv']: x['value'] for x in info['items'] if x['kind'] == 'cash'}, {LUCIA: 5000, JASON: 7000})

    def test_only_jason_has_a_wallet(self):
        info = M.scan(save_invs([inv_no_wallet(), inv_wallet(7000)]))
        cash = [(x['inv'], x['value']) for x in info['items'] if x['kind'] == 'cash']
        self.assertEqual(cash, [(JASON, 7000)])                                 # Lucia: no cash item, nothing fabricated

    def test_only_lucia_has_a_wallet(self):
        info = M.scan(save_invs([inv_wallet(5000), inv_no_wallet()]))
        self.assertEqual([(x['inv'], x['value']) for x in info['items'] if x['kind'] == 'cash'], [(LUCIA, 5000)])

    def test_lucia_cash_round_trips_when_her_wallet_exists(self):
        b = save_invs([inv_wallet(5000), inv_wallet(5000)])
        out, _ = M.patch(b, [change(b, LUCIA, 'cash', 12345)])
        self.assertEqual(item(out, LUCIA, 'cash')['value'], 12345)
        self.assertEqual(item(out, JASON, 'cash')['value'], 5000)               # the other protagonist is untouched


if __name__ == '__main__':
    unittest.main()
