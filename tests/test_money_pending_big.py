"""money: BuckMe pending deposits past 100 chunks of half the BuckMe limit (1.52.0, experimental, not tested on a PS5;
adam3735 couldn't queue more than 8.6 million). A pending change with 'stacks': True may queue up to BANK_CEILING in
larger chunks, still at most PENDING_MAX_ENTRIES of them; without it nothing changes."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_money_pending import item_of, ledger_pending, make_save   # first: synth puts engine/ on the path
import copyedits
import money as M


def ch(p, new, **kw):
    return dict({'inv': p['inv'], 'idx': p['idx'], 'value': p['value'], 'newValue': new}, **kw)


class BigPendingQueue(unittest.TestCase):
    def test_scan_offers_the_ceiling_as_maxstacks(self):
        p = item_of(make_save(tier=2, bank_vals={0: 15000, 1: 85000}), 'pending')
        self.assertEqual(p['max'], 50000 * M.PENDING_MAX_ENTRIES)
        self.assertEqual(p['maxStacks'], M.BANK_CEILING)

    def test_default_unchanged_without_the_option(self):
        b = make_save(tier=2, bank_vals={0: 15000, 1: 85000})
        p = item_of(b, 'pending')
        plain, _ = M.patch(b, [ch(p, 50000000)])
        off, _ = M.patch(b, [ch(p, 50000000, stacks=False)])
        self.assertEqual(plain, off)
        self.assertEqual(item_of(plain, 'pending')['value'], p['max'])        # clamped to 100 x half the limit
        self.assertTrue(all(e[M.K_DELTA] <= p['chunkSize'] for e in ledger_pending(plain)))

    def test_option_lifts_the_cap_with_larger_chunks(self):
        b = make_save(tier=2, bank_vals={0: 15000, 1: 85000})
        p = item_of(b, 'pending')
        out, log = M.patch(b, [ch(p, 50000000, stacks=True)])
        entries = ledger_pending(out)
        self.assertEqual(len(entries), M.PENDING_MAX_ENTRIES)
        self.assertEqual(sum(e[M.K_DELTA] for e in entries), 50000000)
        self.assertTrue(all(e[M.K_DELTA] == 500000 and e[M.K_BALANCE] == -1 for e in entries))
        again = item_of(out, 'pending')                                      # the written save reads back
        self.assertEqual((again['value'], again['entries']), (50000000, M.PENDING_MAX_ENTRIES))
        self.assertEqual(M.scan(out)['stats'][10:12], [50100000, 50100000])
        self.assertTrue(any(e['what'] == 'pending_ledger' and e['entries'] == 100 for e in log))

    def test_respects_bank_ceiling(self):
        b = make_save(tier=4, bank_vals={0: 15000, 1: 85000, 2: 400000, 3: 1500000})
        p = item_of(b, 'pending')
        out, _ = M.patch(b, [ch(p, 2000000000, stacks=True)])
        self.assertEqual(item_of(out, 'pending')['value'], M.BANK_CEILING)
        entries = ledger_pending(out)
        self.assertLessEqual(len(entries), M.PENDING_MAX_ENTRIES)
        self.assertEqual(sum(e[M.K_DELTA] for e in entries), M.BANK_CEILING)

    def test_lowering_a_big_queue_without_the_option_returns_to_the_cap(self):
        b = make_save(tier=2, bank_vals={0: 15000, 1: 85000})
        p = item_of(b, 'pending')
        big, _ = M.patch(b, [ch(p, 50000000, stacks=True)])
        q = item_of(big, 'pending')
        out, _ = M.patch(big, [ch(q, 40000000)])
        self.assertEqual(item_of(out, 'pending')['value'], q['max'])
        self.assertTrue(all(e[M.K_DELTA] <= q['chunkSize'] for e in ledger_pending(out) if e[M.K_BALANCE] == -1))

    def test_copy_to_other_saves_keeps_the_option(self):
        src = make_save(tier=2, bank_vals={0: 15000, 1: 85000})
        dst = make_save(tier=2, bank_vals={0: 1000, 1: 2000})
        p = item_of(src, 'pending')
        out = copyedits._money(src, dst, [ch(p, 50000000, stacks=True)], [])
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].get('stacks'))
        self.assertEqual(out[0]['newValue'], 50000000)


if __name__ == '__main__':
    unittest.main()
