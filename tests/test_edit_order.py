"""The order edits go in (pull request #38): edits that name an inventory row by its index (an ammo edit, and a cash
edit inside money.patch) go in before an account edit, which can take rows out of the inventory (the bank's BuckMe
limit fix, money._remove_foreign) and so move the rows after them. Synthetic saves only."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import money as M
import savedit

FOREIGN = M.BIG_BOXES[0][0]                     # a Family Savings box an old version put under the bank
STACK_BOX, STACK_SLOT, _ = M.CHECKING_BOXES[1]
AMMO, SLOT_AMMO = M.joaat('ammo_pistol'), M.joaat('slotid_ammo')


def col(kind, vals):
    return {'$content': kind, '$data': list(vals)}


def save(bank=20000, stuck=0, cash=5000, ammo=50):
    """Lucia: checking with its 85,000 box and a Family Savings box under it (holding stuck), then her cash and her
    pistol ammo, the rows after the boxes."""
    rows = [(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1),
            (101, 0, M.joaat('bank_checking'), M.joaat('slotid_banks'), 1),
            (102, 1, STACK_BOX, M.BOX_SLOT, 1), (200, 2, M.MONEY_CAT, STACK_SLOT, bank),
            (103, 1, FOREIGN, M.BOX_SLOT, 1), (201, 3, M.MONEY_CAT, M.BIG_BOXES[0][1], stuck),
            (202, 0, M.MONEY_CAT, M.CASH_SLOT, cash), (203, 0, AMMO, SLOT_AMMO, ammo)]
    inv = {M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
                      M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
                      M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
           M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: col('int64_array', [100, 101, 102, 103])}
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': [inv]}}}, separators=(',', ':')).encode()
    stats = [(M.STAT_CHECKING, 1, bank + stuck), (M.STAT_CASH, 1, cash), (M.STAT_CASH_PLUS_CHECKING, 1, bank + stuck + cash)]
    group = {'$0x92f37a48': col('int_array', [s[0] for s in stats]), '$0x4d20ff5b': col('int_array', [0] * len(stats)),
             '$0x46be9d78': col('int_array', [s[1] for s in stats]), '$0x450ce2f0': col('int64_array', [s[2] for s in stats])}
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': group}}}, separators=(',', ':')).encode()
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])


def items(b):
    return {x['kind']: x for x in M.scan(b)['items']}


def edits(b, cash=6000, ammo=80, bank=None):
    """The bank's limit fix (the same amount, or bank), a cash edit and an ammo edit, as the page sends them: the bank
    first, the rows named as the original save has them."""
    x = items(b)
    a = savedit.ammo(synth.sections(b)[M.SEC_INV])[0]
    return {'money': [{'inv': 0, 'idx': x['bank']['idx'], 'value': x['bank']['value'],
                       'newValue': x['bank']['value'] if bank is None else bank, 'repair': True},
                      {'inv': 0, 'idx': x['cash']['idx'], 'value': x['cash']['value'], 'newValue': cash}],
            'ammo': [{'inv': 0, 'idx': a['idx'], 'value': a['value'], 'newValue': ammo}]}


class RowsMovedByTheBank(unittest.TestCase):
    def check(self, b, out, cash=6000, ammo=80):
        x = items(out)
        self.assertEqual(x['cash']['value'], cash)
        self.assertEqual(savedit.ammo(synth.sections(out)[M.SEC_INV])[0]['value'], ammo)
        v = M._inventory(synth.sections(out)[M.SEC_INV], 0)
        self.assertNotIn(FOREIGN, v['item'])                            # the Family Savings box is out of the bank
        self.assertEqual(len(v['item']), len(M._inventory(synth.sections(b)[M.SEC_INV], 0)['item']) - 2)
        return x

    def test_the_limit_fix_with_cash_and_ammo(self):
        b = save()
        out, log = savedit.apply(b, edits(b))
        self.assertEqual(self.check(b, out)['bank']['value'], 20000)
        self.assertIn('bank_repair', [x.get('kind') for x in log])
        # the changes are listed as before: money, then ammo
        self.assertEqual([x['what'] for x in log if x['what'] in ('money', 'ammo')], ['money', 'money', 'ammo'])

    def test_stuck_money_moved_and_the_box_taken_out(self):
        b = save(bank=20000, stuck=3000)
        out, _ = savedit.apply(b, edits(b, bank=30000))
        self.assertEqual(self.check(b, out)['bank']['value'], 30000)

    def test_the_order_of_the_money_changes_makes_no_difference(self):
        b = save()
        e = edits(b)
        out, _ = M.patch(b, e['money'])
        again, _ = M.patch(b, e['money'][::-1])
        self.assertEqual(out, again)
        self.assertEqual(items(out)['cash']['value'], 6000)
        self.assertEqual(M.scan(out)['statCash'], [6000, None])

    def test_ammo_alone(self):
        b = save()
        out, log = savedit.apply(b, {'ammo': edits(b)['ammo']})
        self.assertEqual(savedit.ammo(synth.sections(out)[M.SEC_INV])[0]['value'], 80)
        self.assertEqual(items(out)['cash']['value'], 5000)
        self.assertEqual([x['what'] for x in log], ['ammo'])


if __name__ == '__main__':
    unittest.main()
