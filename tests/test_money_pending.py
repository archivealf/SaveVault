"""money: BuckMe pending deposits account (0x72151ac3 under slotid_banks, holding currency_cash at slotid_currency)
paired with the pending queue ($0x92a8e532) in ScriptBankLedger (experimental; tested on a PS5 by NexusRisen)."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import copyedits
import money as M

BOXES = [box for box, _, _ in M.CHECKING_BOXES]
SLOTS = {box: slot for box, slot, _ in M.CHECKING_BOXES}
STAT_ROWS = 3300


def make_save(tier=2, bank_vals=None, pending_qty=None, pending_entries=None, with_ledger=True):
    """Build a synthetic JSAV save with checking boxes (tier 1..4) and the 0x72151ac3 pending account."""
    bank_vals = bank_vals if bank_vals is not None else {0: 5983, 1: 42626}
    rows = [
        (100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1),
        (101, 0, M.joaat('bank_checking'), M.BANKS_SLOT, 1),
    ]
    parents = [100, 101]
    guid = 200
    for i in range(tier):
        rows.append((102 + i, 1, BOXES[i], M.BOX_SLOT, 1))
    checking_total = 0
    for i in range(tier):
        if i in bank_vals:
            parents.append(102 + i)
            rows.append((guid, len(parents) - 1, M.MONEY_CAT, SLOTS[BOXES[i]], bank_vals[i]))
            checking_total += bank_vals[i]
            guid += 1

    # BuckMe pending account (0x72151ac3) under slotid_banks
    pend_root_guid = 150
    rows.append((pend_root_guid, 0, M.PENDING_ACCOUNT, M.BANKS_SLOT, 1))
    pend_total = 0
    if pending_qty is not None:
        parents.append(pend_root_guid)
        rows.append((guid, len(parents) - 1, M.MONEY_CAT, M.PENDING_SLOT, pending_qty))
        pend_total = pending_qty
        guid += 1

    def col(kind, vals):
        return {'$content': kind, '$data': vals}

    inv = {
        '$0x6e2ab3b8': -1073741822,
        M.K_MAIN: {
            M.K_GUID: col('int64_array', [r[0] for r in rows]),
            M.K_PARENT: col('int_array', [r[1] for r in rows]),
            M.K_ITEM: col('int_array', [r[2] for r in rows]),
            M.K_SLOT: col('int_array', [r[3] for r in rows]),
            M.K_QTY: col('int64_array', [r[4] for r in rows]),
            M.K_FLAG: [False] * len(rows),
        },
        M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]),
        M.K_PARENTS: col('int64_array', parents),
    }
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': [inv]}}}, separators=(',', ':')).encode()

    base, owner, vals = [0] * STAT_ROWS, [0] * STAT_ROWS, [0] * STAT_ROWS
    # As observed in real saves, moneyownednowbank (262) and moneyownednow (274) include pending alongside checking.
    base[10], owner[10], vals[10] = M.STAT_CHECKING, 1, checking_total + pend_total
    base[11], owner[11], vals[11] = M.STAT_CASH_PLUS_CHECKING, 1, checking_total + pend_total
    st = {
        '$0x92f37a48': col('int_array', base),
        '$0x4d20ff5b': col('int_array', [0] * STAT_ROWS),
        '$0x46be9d78': col('int_array', owner),
        '$0x450ce2f0': col('int64_array', vals),
    }
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': st}}}, separators=(',', ':')).encode()

    secs = [(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)]
    if with_ledger:
        if pending_entries is None:
            pend_list = [json.loads(M.PENDING_ZERO_ENTRY)]
        else:
            pend_list = pending_entries
        chk_entry = {
            M.K_ENTRY: 310,
            M.K_OWNER: 0xc0000002,
            '$0xf0e40798': {'$data': '0x00000000'},
            '$0x37f7ebed': {'$data': '0x00000000'},
            '$0xd876c338': {'$data': '0x00000000'},
            '$0xcfcdc72c': 0,
            '$0x706a1287': 0,
            M.K_DELTA: -156,
            M.K_BALANCE: checking_total,
        }
        led_doc = {
            '$0x24d043f2': {
                '$0x6296c122': {
                    '$0x45a134ec': {
                        M.LEDGER_PENDING: pend_list,
                        M.LEDGER_CHECKING: [chk_entry],
                        M.LEDGER_SAVINGS: [],
                    }
                }
            }
        }
        secs.append((M.SEC_LEDGER, json.dumps(led_doc, separators=(',', ':')).encode()))
    return synth.container(secs)


def item_of(b, kind):
    return next(x for x in M.scan(b)['items'] if x['kind'] == kind)


def ledger_pending(b):
    doc = json.loads(synth.sections(b)[M.SEC_LEDGER])
    return doc['$0x24d043f2']['$0x6296c122']['$0x45a134ec'][M.LEDGER_PENDING]


class PendingMoney(unittest.TestCase):
    def test_scan_empty_and_tier_chunk_limits(self):
        for tier, bank_max, chunk in ((1, 15000, 7500), (2, 100000, 50000), (3, 500000, 250000), (4, 2000000, 1000000)):
            b = make_save(tier=tier, bank_vals={0: 1000})
            p = item_of(b, 'pending')
            self.assertEqual(p['value'], 0)
            self.assertTrue(p['empty'])
            self.assertTrue(p['experimental'])
            self.assertEqual(p['chunkSize'], chunk)
            self.assertEqual(p['max'], chunk * M.PENDING_MAX_ENTRIES)
            self.assertEqual(p['entries'], 0)
            # Never leaks into kind='other'
            self.assertFalse(any(x['kind'] == 'other' for x in M.scan(b)['items']))

    def test_fill_from_empty_uses_single_inventory_row_and_chunks_ledger(self):
        b = make_save(tier=4, bank_vals={0: 15000, 1: 85000, 2: 400000, 3: 1500000})
        p = item_of(b, 'pending')
        before_items = M._inventory(synth.sections(b)[M.SEC_INV], 0)['items_n']

        out, log = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 0, 'newValue': 3500000}])
        after_items = M._inventory(synth.sections(out)[M.SEC_INV], 0)['items_n']
        self.assertEqual(after_items, before_items + 1)          # exactly 1 inventory slot added

        p2 = item_of(out, 'pending')
        self.assertEqual(p2['value'], 3500000)
        self.assertFalse(p2['empty'])
        self.assertEqual(p2['entries'], 4)                       # 3 x $1,000,000 + $500,000

        entries = ledger_pending(out)
        self.assertEqual([e[M.K_DELTA] for e in entries], [1000000, 1000000, 1000000, 500000])
        self.assertTrue(all(e[M.K_BALANCE] == -1 for e in entries))
        self.assertEqual([e[M.K_ENTRY] for e in entries], [311, 312, 313, 314])
        self.assertEqual(len({e[M.K_PENDING_UUID]['$data'] for e in entries}), 4)

        # Stats 262 and 274 move from 2,000,000 to 5,500,000
        st = M.scan(out)['stats']
        self.assertEqual((st[10], st[11]), (5500000, 5500000))
        self.assertTrue(any(e['what'] == 'pending_ledger' and e['entries'] == 4 for e in log))

        # Applying the same edit twice produces identical bytes (deterministic UUIDs)
        out2, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 0, 'newValue': 3500000}])
        self.assertEqual(out, out2)

    def test_preserves_existing_active_pending_entry_when_raising(self):
        existing = [{
            M.K_ENTRY: 260,
            M.K_OWNER: 0xc0000003,
            '$0xf0e40798': {'$data': '0x72835a4a'},
            '$0x37f7ebed': {'$data': '0x07ff023d'},
            '$0xd876c338': {'$data': '0x00000000'},
            '$0xcfcdc72c': 0,
            '$0x706a1287': 0,
            M.K_DELTA: 79200,
            M.K_BALANCE: -1,
            M.K_PENDING_UUID: {'$data': 'b8080dcc-8027-11dd-a594-719b49cfc845'},
        }]
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, pending_entries=existing)
        p = item_of(b, 'pending')
        self.assertEqual((p['value'], p['entries']), (79200, 1))

        out, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 200000}])
        entries = ledger_pending(out)
        self.assertEqual(entries[0], existing[0])                # real game entry kept verbatim
        self.assertEqual(sum(e[M.K_DELTA] for e in entries), 200000)
        self.assertEqual([e[M.K_DELTA] for e in entries], [79200, 50000, 50000, 20800])
        st = M.scan(out)['stats']
        self.assertEqual((st[10], st[11]), (48609 + 200000, 48609 + 200000))

    def test_preserves_completed_nonactive_entry_when_raising(self):
        completed = {   # a deposit that already cleared: balance isn't -1, so it is not an active pending entry
            M.K_ENTRY: 250, M.K_OWNER: 0xc0000002,
            '$0xf0e40798': {'$data': '0x11111111'}, '$0x37f7ebed': {'$data': '0x22222222'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 5000, M.K_BALANCE: 90000,
            M.K_PENDING_UUID: {'$data': 'aaaaaaaa-0000-0000-0000-000000000001'},
        }
        active = {
            M.K_ENTRY: 260, M.K_OWNER: 0xc0000003,
            '$0xf0e40798': {'$data': '0x72835a4a'}, '$0x37f7ebed': {'$data': '0x07ff023d'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 79200, M.K_BALANCE: -1,
            M.K_PENDING_UUID: {'$data': 'b8080dcc-8027-11dd-a594-719b49cfc845'},
        }
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, pending_entries=[completed, active])
        p = item_of(b, 'pending')
        self.assertEqual((p['value'], p['entries']), (79200, 1))      # only the active entry counts as pending

        out, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 200000}])
        entries = ledger_pending(out)
        self.assertIn(completed, entries)                            # the cleared deposit is kept verbatim, not dropped
        self.assertIn(active, entries)                               # the real active entry kept verbatim
        actives = [e for e in entries if e.get(M.K_BALANCE) == -1 and e.get(M.K_DELTA, 0) > 0]
        self.assertEqual(sum(e[M.K_DELTA] for e in actives), 200000)

        out2, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 200000}])
        self.assertEqual(out, out2)                                  # deterministic: byte-identical on re-apply

    def test_clear_to_zero_writes_zero_placeholder(self):
        existing = [{
            M.K_ENTRY: 260, M.K_OWNER: 0xc0000003,
            '$0xf0e40798': {'$data': '0x72835a4a'}, '$0x37f7ebed': {'$data': '0x07ff023d'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 79200, M.K_BALANCE: -1,
            M.K_PENDING_UUID: {'$data': 'b8080dcc-8027-11dd-a594-719b49cfc845'},
        }]
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, pending_entries=existing)
        p = item_of(b, 'pending')
        out, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 0}])
        self.assertEqual(item_of(out, 'pending')['value'], 0)
        self.assertEqual(item_of(out, 'pending')['entries'], 0)
        self.assertEqual(ledger_pending(out), [json.loads(M.PENDING_ZERO_ENTRY)])
        st = M.scan(out)['stats']
        self.assertEqual((st[10], st[11]), (48609, 48609))

    def test_bank_and_pending_stats_stay_in_sync_in_either_order(self):
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200)
        bank, pend = item_of(b, 'bank'), item_of(b, 'pending')

        # Edit bank alone while pending is active: stat 262 stays checking + pending
        out_bank, _ = M.patch(b, [{'inv': bank['inv'], 'idx': bank['idx'], 'value': 48609, 'newValue': 100000}])
        self.assertEqual(M.scan(out_bank)['stats'][10], 179200)
        self.assertEqual(M.scan(out_bank)['stats'][11], 179200)

        # Edit both bank and pending together in both orders
        c_bank = {'inv': bank['inv'], 'idx': bank['idx'], 'value': 48609, 'newValue': 100000}
        c_pend = {'inv': pend['inv'], 'idx': pend['idx'], 'value': 79200, 'newValue': 500000}
        out_ab, _ = M.patch(b, [c_bank, c_pend])
        out_ba, _ = M.patch(b, [c_pend, c_bank])
        for out in (out_ab, out_ba):
            self.assertEqual(item_of(out, 'bank')['value'], 100000)
            self.assertEqual(item_of(out, 'pending')['value'], 500000)
            self.assertEqual(M.scan(out)['stats'][10], 600000)
            self.assertEqual(M.scan(out)['stats'][11], 600000)

    def test_copyedits_matches_and_clamps_pending(self):
        src = make_save(tier=4, bank_vals={0: 15000, 1: 85000, 2: 400000, 3: 1500000})
        dst = make_save(tier=1, bank_vals={0: 5000})
        sp = item_of(src, 'pending')
        skipped = []
        copied = copyedits._money(src, dst, [{'inv': sp['inv'], 'idx': sp['idx'], 'value': 0, 'newValue': 10000000, 'label': 'BuckMe pending'}], skipped)
        self.assertEqual(skipped, [])
        self.assertEqual(len(copied), 1)
        self.assertEqual(copied[0]['newValue'], 750000)          # clamped to Standard tier max (100 x $7,500)

    def test_completed_entries_never_overflow_max_entries_and_survive_lower_and_clear(self):
        completed = [{
            M.K_ENTRY: 200 + i, M.K_OWNER: 0xc0000002,
            '$0xf0e40798': {'$data': '0x11111111'}, '$0x37f7ebed': {'$data': '0x22222222'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 5000, M.K_BALANCE: 90000,
            M.K_PENDING_UUID: {'$data': 'aaaaaaaa-0000-0000-0000-%012d' % i},
        } for i in range(10)]
        active = {
            M.K_ENTRY: 260, M.K_OWNER: 0xc0000003,
            '$0xf0e40798': {'$data': '0x72835a4a'}, '$0x37f7ebed': {'$data': '0x07ff023d'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 79200, M.K_BALANCE: -1,
            M.K_PENDING_UUID: {'$data': 'b8080dcc-8027-11dd-a594-719b49cfc845'},
        }
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, pending_entries=completed + [active])
        p = item_of(b, 'pending')

        # Raising to max ($5M = 100 x $50k) must never exceed PENDING_MAX_ENTRIES (100)
        out_max, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': p['max']}])
        ent_max = ledger_pending(out_max)
        self.assertEqual(len(ent_max), M.PENDING_MAX_ENTRIES)
        self.assertTrue(all(e[M.K_DELTA] <= p['chunkSize'] for e in ent_max))
        self.assertEqual(sum(e[M.K_DELTA] for e in ent_max if e[M.K_BALANCE] == -1), p['max'])
        out_max2, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': p['max']}])
        self.assertEqual(out_max, out_max2)

        # Raising to $4.75M (95 chunks, 11 + 94 = 105 > 100 on append) keeps newest 5 completed + 95 active = 100 total
        out_95, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 4750000}])
        ent_95 = ledger_pending(out_95)
        self.assertEqual(len(ent_95), M.PENDING_MAX_ENTRIES)
        self.assertEqual(ent_95[:5], completed[-5:])
        actives_95 = [e for e in ent_95 if e[M.K_BALANCE] == -1]
        self.assertEqual(len(actives_95), 95)
        self.assertEqual(sum(e[M.K_DELTA] for e in actives_95), 4750000)

        # Lowering keeps all 10 completed entries verbatim alongside the new active chunk
        out_low, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 50000}])
        ent_low = ledger_pending(out_low)
        self.assertEqual(ent_low[:10], completed)
        self.assertEqual([e[M.K_DELTA] for e in ent_low[10:]], [50000])

        # Clearing to 0 keeps completed entries verbatim (no active entries remain)
        out_zero, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 0}])
        self.assertEqual(ledger_pending(out_zero), completed)
        self.assertEqual((item_of(out_zero, 'pending')['value'], item_of(out_zero, 'pending')['entries']), (0, 0))

    def test_stuck_foreign_box_with_pending_keeps_stats_exact_in_either_order(self):
        def make_stuck_save(pending_qty):
            rows = [
                (100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1),
                (101, 0, M.joaat('bank_checking'), M.BANKS_SLOT, 1),
                (102, 1, M.CHECKING_BOXES[0][0], M.BOX_SLOT, 1),
                (103, 1, M.CHECKING_BOXES[1][0], M.BOX_SLOT, 1),
                (104, 1, M.BIG_BOXES[0][0], M.BOX_SLOT, 1),      # stuck Family Savings box under checking
                (200, 2, M.MONEY_CAT, M.CHECKING_BOXES[0][1], 15000),
                (201, 3, M.MONEY_CAT, M.CHECKING_BOXES[1][1], 85000),
                (202, 4, M.MONEY_CAT, M.BIG_BOXES[0][1], 200000),
                (150, 0, M.PENDING_ACCOUNT, M.BANKS_SLOT, 1),
                (203, 5, M.MONEY_CAT, M.PENDING_SLOT, pending_qty),
                (204, 0, M.MONEY_CAT, M.CASH_SLOT, 5000),
            ]
            col = lambda k, v: {'$content': k, '$data': v}
            inv = {
                '$0x6e2ab3b8': -1073741822,
                M.K_MAIN: {
                    M.K_GUID: col('int64_array', [r[0] for r in rows]),
                    M.K_PARENT: col('int_array', [r[1] for r in rows]),
                    M.K_ITEM: col('int_array', [r[2] for r in rows]),
                    M.K_SLOT: col('int_array', [r[3] for r in rows]),
                    M.K_QTY: col('int64_array', [r[4] for r in rows]),
                    M.K_FLAG: [False] * len(rows),
                },
                M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]),
                M.K_PARENTS: col('int64_array', [100, 101, 102, 103, 104, 150]),
            }
            inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': [inv]}}}, separators=(',', ':')).encode()
            # Game writes stat 262 = spendable (100k) + pending, stat 274 = stat 262 + cash (5k)
            stats = [(M.STAT_CHECKING, 1, 100000 + pending_qty),
                     (M.STAT_CASH, 1, 5000),
                     (M.STAT_CASH_PLUS_CHECKING, 1, 105000 + pending_qty)]
            st = {
                '$0x92f37a48': col('int_array', [x[0] for x in stats]),
                '$0x4d20ff5b': col('int_array', [0] * 3),
                '$0x46be9d78': col('int_array', [x[1] for x in stats]),
                '$0x450ce2f0': col('int64_array', [x[2] for x in stats]),
            }
            st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': st}}}, separators=(',', ':')).encode()
            led_doc = {'$0x24d043f2': {'$0x6296c122': {'$0x45a134ec': {
                M.LEDGER_PENDING: [json.loads(M.PENDING_ZERO_ENTRY)], M.LEDGER_CHECKING: [], M.LEDGER_SAVINGS: []}}}}
            return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt),
                                    (M.SEC_LEDGER, json.dumps(led_doc, separators=(',', ':')).encode())])

        # Moving stuck money + raising pending together must give identical stats in both orders
        b = make_stuck_save(50000)
        bk, pn = item_of(b, 'bank'), item_of(b, 'pending')
        cb = {'inv': 0, 'idx': bk['idx'], 'value': bk['value'], 'newValue': 100000}
        cp = {'inv': 0, 'idx': pn['idx'], 'value': pn['value'], 'newValue': 500000}
        for order in ([cb, cp], [cp, cb]):
            out, _ = M.patch(b, order)
            st = M.scan(out)['stats']
            self.assertEqual((st[0], st[2]), (600000, 605000))

        # Editing bank alone when spend + pending (100k + 200k) numerically equals old (300k) picks spend as basis
        b2 = make_stuck_save(200000)
        bk2 = item_of(b2, 'bank')
        out2, _ = M.patch(b2, [{'inv': 0, 'idx': bk2['idx'], 'value': bk2['value'], 'newValue': 80000}])
        st2 = M.scan(out2)['stats']
        self.assertEqual((st2[0], st2[2]), (280000, 285000))

    def test_lowering_pending_does_not_corrupt_stat_when_stat_omitted_pending(self):
        b = make_save(tier=2, bank_vals={0: 15000, 1: 85000}, pending_qty=50000)
        # Simulate a save where stat 262/274 only held checking (100,000), not pending
        secs = synth.sections(b)
        st_txt = secs[M.SEC_STAT].replace(b'150000', b'100000')
        b = synth.container([(M.SEC_INV, secs[M.SEC_INV]), (M.SEC_STAT, st_txt), (M.SEC_LEDGER, secs[M.SEC_LEDGER])])
        p = item_of(b, 'pending')
        out, log = M.patch(b, [{'inv': 0, 'idx': p['idx'], 'value': 50000, 'newValue': 0}])
        self.assertEqual(item_of(out, 'pending')['value'], 0)
        self.assertEqual((M.scan(out)['stats'][10], M.scan(out)['stats'][11]), (100000, 100000))
        self.assertNotIn('stat_pending', [e['what'] for e in log])

    def test_over_cap_pending_clamps_to_clearable_chunks(self):
        b = make_save(tier=2, bank_vals={0: 15000, 1: 85000}, pending_qty=20000000)
        p = item_of(b, 'pending')
        self.assertEqual((p['value'], p['max'], p['chunkSize']), (20000000, 5000000, 50000))
        out, _ = M.patch(b, [{'inv': 0, 'idx': p['idx'], 'value': 20000000, 'newValue': 15000000}])
        self.assertEqual(item_of(out, 'pending')['value'], 5000000)
        entries = ledger_pending(out)
        self.assertEqual(len(entries), M.PENDING_MAX_ENTRIES)
        self.assertTrue(all(e[M.K_DELTA] <= p['chunkSize'] for e in entries))

    def test_missing_pending_ledger_omitted_and_checking_error_isolated(self):
        # Without ScriptBankLedger, pending is omitted (not stranded, never leaks into 'other'),
        # while bank edits still account for pending_qty when syncing stat 262
        b_no_led = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, with_ledger=False)
        info = M.scan(b_no_led)
        self.assertFalse(any(x['kind'] in ('pending', 'other') for x in info['items']))
        bk = item_of(b_no_led, 'bank')
        out_bk, _ = M.patch(b_no_led, [{'inv': 0, 'idx': bk['idx'], 'value': 48609, 'newValue': 100000}])
        self.assertEqual(M.scan(out_bk)['stats'][10], 179200)

        # A malformed entry in LEDGER_CHECKING must not prevent LEDGER_PENDING from being read and patched
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626})
        secs = synth.sections(b)
        doc = json.loads(secs[M.SEC_LEDGER])
        doc['$0x24d043f2']['$0x6296c122']['$0x45a134ec'][M.LEDGER_CHECKING] = [{}]
        b_bad_chk = synth.container([(M.SEC_INV, secs[M.SEC_INV]), (M.SEC_STAT, secs[M.SEC_STAT]),
                                     (M.SEC_LEDGER, json.dumps(doc, separators=(',', ':')).encode())])
        p = item_of(b_bad_chk, 'pending')
        out, log = M.patch(b_bad_chk, [{'inv': 0, 'idx': p['idx'], 'value': 0, 'newValue': 100000}])
        self.assertEqual(item_of(out, 'pending')['value'], 100000)
        self.assertTrue(any(e['what'] == 'pending_ledger' and e['entries'] == 2 for e in log))


if __name__ == '__main__':
    unittest.main()
