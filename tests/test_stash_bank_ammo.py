"""Empty bank, safehouse bed stash and missing ordinary ammo (experimental), on synthetic saves only:
- empty checking account ($0 with own boxes) read, filled, repaired and copied between saves;
- safehouse bed stash under property_storage read separately from Lucia's wallet, filled/lowered, stat-synced
  (moneyownednowstash + moneyownednow), protected in the stats editor, and copied between saves;
- missing ordinary ammo types added at a full load under each character's root row with console-prefixed GUIDs,
  idempotency, refusals, copy-edits and app.py wiring."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import ammo as A
import app
import copyedits
import featurelib as fl
import guns
import money as M
import savedit

J = M.joaat
HIGH = 0x5eed0001
SP = (HIGH << 32) | 1
BOXES = [box for box, _, _ in M.CHECKING_BOXES]
SLOTS = {box: slot for box, slot, _ in M.CHECKING_BOXES}
STASH_BOXES = (0x10cbefec, 0x1bc8da6f, 0x48e6d5c4, 0x6785fcb1, 0x809f0363,
               0xab3d0d94, 0xf03af3b9, 0xf18f47a8, 0xf8a15633, 0xfc1a7563)


def col(kind, vals):
    return {'$content': kind, '$data': list(vals)} if vals else {'$content': kind}


def money_save(tier=2, bank_money=None, foreign=False, stash_boxes=(), wallet=None,
               ledger=None, stats=None, names=None):
    """Minimal synthetic save for empty bank and bed stash tests.
    bank_money: {box_index: [amounts]}; stash_boxes: [(box_hash, qty_or_None)];
    wallet: (lucia_cash_or_None, jason_cash_or_None)."""
    bank_money = bank_money or {}
    wallet = wallet or (None, None)
    rows = [(100, 0, J('sp_player'), J('slotid_none'), 1)]
    parents = [100]
    guid = 200
    if tier is not None:
        rows.append((101, 0, J('bank_checking'), J('slotid_banks'), 1))
        parents.append(101)
        bank_p = len(parents) - 1
        box_guids = []
        for i in range(tier):
            g = 110 + i
            rows.append((g, bank_p, BOXES[i], M.BOX_SLOT, 1))
            box_guids.append((i, g))
        if foreign:
            rows.append((130, bank_p, M.BIG_BOXES[0][0], M.BOX_SLOT, 1))
        for i, bg in box_guids:
            amounts = bank_money.get(i, [])
            if amounts:
                parents.append(bg)
                bp = len(parents) - 1
                for q in amounts:
                    rows.append((guid, bp, M.MONEY_CAT, SLOTS[BOXES[i]], q))
                    guid += 1
    if stash_boxes:
        rows.append((140, 0, M.PROPERTY_STORAGE, J('slotid_property_storage'), 1))
        parents.append(140)
        ps_p = len(parents) - 1
        for k, (bh, qty) in enumerate(stash_boxes):
            bg = 150 + k
            rows.append((bg, ps_p, bh, M.BOX_SLOT, 1))
            if qty is not None:
                parents.append(bg)
                rows.append((guid, len(parents) - 1, M.MONEY_CAT, M.CASH_SLOT, qty))
                guid += 1
    if wallet[0] is not None:
        rows.append((180, 0, J('currency_container_wallet'), 0xc83ae766, 1))
        parents.append(180)
        rows.append((181, len(parents) - 1, J('currency_container_wallet_001'), M.BOX_SLOT, 1))
        parents.append(181)
        rows.append((guid, len(parents) - 1, M.MONEY_CAT, M.CASH_SLOT, wallet[0]))
        guid += 1
    inv0 = {M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
                       M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
                       M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
            M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: col('int64_array', parents)}
    invs = [inv0]
    if wallet[1] is not None:
        r1 = [(300, 0, J('sp_player'), J('slotid_none'), 1),
              (301, 0, J('currency_container_wallet'), 0xc83ae766, 1),
              (302, 1, J('currency_container_wallet_001'), M.BOX_SLOT, 1),
              (303, 2, M.MONEY_CAT, M.CASH_SLOT, wallet[1])]
        invs.append({M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in r1]), M.K_PARENT: col('int_array', [r[1] for r in r1]),
                                M.K_ITEM: col('int_array', [r[2] for r in r1]), M.K_SLOT: col('int_array', [r[3] for r in r1]),
                                M.K_QTY: col('int64_array', [r[4] for r in r1]), M.K_FLAG: [False] * len(r1)},
                     M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(r1))]), M.K_PARENTS: col('int64_array', [300, 301, 302])})
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': invs}}}, separators=(',', ':')).encode()
    if stats is None:
        btot = sum(sum(v) for v in bank_money.values())
        stot = sum(q for _, q in stash_boxes if q is not None)
        lc = wallet[0] or 0
        jc = wallet[1] or 0
        stats = [(M.STAT_CHECKING, 1, btot), (M.STAT_CASH, 1, lc), (M.STAT_STASH, 1, stot),
                 (M.STAT_CASH_PLUS_CHECKING, 1, btot + lc + stot),
                 (M.STAT_CHECKING, 2, btot), (M.STAT_CASH, 2, jc), (M.STAT_STASH, 2, stot),
                 (M.STAT_CASH_PLUS_CHECKING, 2, btot + jc + stot)]
    group = {'$0x92f37a48': col('int_array', [s[0] for s in stats]), '$0x4d20ff5b': col('int_array', [0] * len(stats)),
             '$0x46be9d78': col('int_array', [s[1] for s in stats]), '$0x450ce2f0': col('int64_array', [s[2] for s in stats])}
    root = {'$0x97232209': group}
    if names is not None:
        root.update({M.K_STAT_NAMES: list(names), '$0x592f1d24': [0], '$0xe93457ea': [0, J('charlucia'), J('charjason')]})
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': root}}, separators=(',', ':')).encode()
    secs = [(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)]
    if ledger is not None:
        led_doc = {'$0x24d043f2': {'$0x6296c122': {'$0x45a134ec': {M.LEDGER_CHECKING: ledger, M.LEDGER_SAVINGS: []}}}}
        secs.append((M.SEC_LEDGER, json.dumps(led_doc, separators=(',', ':')).encode()))
    return synth.container(secs)


def ammo_inventory(who, ammo_map, extra=()):
    """Full 5-list character inventory for ammo.py tests, shaped like consumables tests."""
    n = 0 if who == 'lucia' else 1
    root = (HIGH << 32) | (10 + n)
    base = 100 + 50 * n
    parents = [SP, root]
    main = [(SP, 0, J('sp_player'), J('slotid_none'), 1),
            ((HIGH << 32) | base, 1, J('weapon_container'), J('slotid_weapon_container'), 1)]
    for k, (item, qty) in enumerate(ammo_map.items()):
        main.append(((HIGH << 32) | (base + 1 + k), 1, item, J('slotid_ammo'), qty))
    for k, (item, slot, qty, under) in enumerate(extra):
        main.append(((HIGH << 32) | (base + 30 + k), 0 if under == 'sp' else 1, item, slot, qty))
    chars = [(root, 0, J('character'), J('slotid_character_%d' % n), 1)]

    def lst(rows, cols):
        g = [r[0] - (1 << 64) if r[0] >= 1 << 63 else r[0] for r in rows]
        out = {M.K_GUID: col('int64_array', g), M.K_PARENT: col('int_array', [r[1] for r in rows]),
               M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
               M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)}
        for k in cols:
            out[k] = col('int_array', []) if k not in guns.BOOL_COLUMNS else []
        return out
    weapons = lst([], guns.WEAPON_COLUMNS[6:])
    return {guns.K_INV_ID: guns.INVENTORY_ID[who] - (1 << 32), M.K_MAIN: lst(main, ()), M.K_SUBLISTS[0]: lst([], ()),
            M.K_SUBLISTS[1]: weapons, M.K_SUBLISTS[2]: lst([], ('$0x9dac6294',)), M.K_SUBLISTS[3]: lst(chars, ()),
            M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(main))] + [5]),
            M.K_PARENTS: col('int64_array', [p - (1 << 64) if p >= 1 << 63 else p for p in parents]), guns.K_HISTORY: []}


def ammo_save(lucia, jason, lucia_extra=(), jason_extra=()):
    invs = [ammo_inventory('lucia', lucia, lucia_extra), ammo_inventory('jason', jason, jason_extra)]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    st_group = {'$0x92f37a48': col('int_array', [0]), '$0x4d20ff5b': col('int_array', [0]),
                '$0x46be9d78': col('int_array', [1]), '$0x450ce2f0': col('int64_array', [0])}
    st_txt = synth.code_section(M.SEC_STAT, {'$0x97232209': st_group})
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])


def by_kind(b, kind, inv=0):
    return [x for x in M.scan(b)['items'] if x['kind'] == kind and x['inv'] == inv]


def money_stats(b):
    info = M.scan(b)
    return {(sid, o): v for sid, o, v in zip(info['statIds'], info['statChars'], info['stats'])}


class EmptyBank(unittest.TestCase):
    def test_scan_empty_bank_by_tier_and_skip_without_own_boxes(self):
        for tier, name, limit in ((1, 'standard', 15000), (2, 'silver', 100000), (3, 'gold', 500000), (4, 'black', 2000000)):
            b = money_save(tier=tier, bank_money={})
            banks = by_kind(b, 'bank')
            self.assertEqual(len(banks), 1)
            x = banks[0]
            self.assertEqual((x['value'], x['max'], x['tier'], x['empty'], x['experimental']), (0, limit, name, True, True))
        # bank_checking with 0 own boxes (not unlocked yet) is not listed
        self.assertEqual(by_kind(money_save(tier=0, bank_money={}), 'bank'), [])

    def test_fill_empty_bank_updates_boxes_stats_and_ledger(self):
        led = [{M.K_ENTRY: 7, M.K_OWNER: 0xc0000002, M.K_DELTA: -500, M.K_BALANCE: 0}]
        b = money_save(tier=4, bank_money={}, wallet=(2500, None), ledger=led)
        x = by_kind(b, 'bank')[0]
        out, log = M.patch(b, [{'inv': 0, 'idx': x['idx'], 'value': 0, 'newValue': 2000000}])
        after = by_kind(out, 'bank')[0]
        self.assertEqual(after['value'], 2000000)
        self.assertNotIn('empty', after)
        v = M._inventory(synth.sections(out)[M.SEC_INV], 0)
        filled = {BOXES.index(box['box']): box['qty'] for box in M._account(v, 'bank')}
        self.assertEqual(filled, {0: 15000, 1: 85000, 2: 400000, 3: 1500000})
        st = money_stats(out)
        self.assertEqual((st[(M.STAT_CHECKING, 1)], st[(M.STAT_CASH_PLUS_CHECKING, 1)]), (2000000, 2002500))
        self.assertEqual(M.scan(out)['ledger_last']['balance'], 2000000)
        self.assertEqual(M.scan(out)['ledger_last']['amount'], 1999500)
        self.assertIn('ledger', [e['what'] for e in log])

    def test_fill_empty_bank_without_ledger_and_with_stacks(self):
        b = money_save(tier=2, bank_money={}, ledger=[])
        x = by_kind(b, 'bank')[0]
        out, log = M.patch(b, [{'inv': 0, 'idx': x['idx'], 'value': 0, 'newValue': 185000, 'stacks': True}])
        self.assertEqual(by_kind(out, 'bank')[0]['value'], 185000)
        self.assertIn('ledger_skipped', [e['what'] for e in log])

    def test_repair_empty_bank_removes_foreign_box(self):
        b = money_save(tier=2, bank_money={}, foreign=True)
        x = by_kind(b, 'bank')[0]
        self.assertEqual(x['foreignBoxes'], 1)
        out, log = M.patch(b, [{'inv': 0, 'idx': x['idx'], 'value': 0, 'newValue': 0, 'repair': True}])
        self.assertEqual(by_kind(out, 'bank')[0]['foreignBoxes'], 0)
        self.assertIn('bank_repair', [e.get('kind') for e in log])

    def test_copy_between_non_empty_and_empty_bank(self):
        src = money_save(tier=3, bank_money={0: [15000], 1: [5000]})
        dst = money_save(tier=2, bank_money={})
        sx = by_kind(src, 'bank')[0]
        edits = {'money': [{'inv': 0, 'idx': sx['idx'], 'value': sx['value'], 'newValue': 300000, 'label': 'Bank account'}]}
        copied, skipped = copyedits.translate(src, dst, edits)
        self.assertEqual(skipped, [])
        self.assertEqual(copied['money'][0]['newValue'], 100000)   # capped to destination's Silver limit
        out, _ = savedit.apply(dst, copied)
        self.assertEqual(by_kind(out, 'bank')[0]['value'], 100000)


SAFE = 0xf03af3b9                      # property_jason_safehouse_cash_storage: the real bed stash
BRIAN = 0x809f0363                     # property_jason_mailbox_cash_storage_from_brian: uncollected fence payout
DONNIE = 0xfc1a7563                    # property_jason_mailbox_cash_storage_from_donnie


def ps_boxes(b, inv=0):
    """{box hash: total cash} for every property_storage box in the save (safehouse + mailboxes + other properties)."""
    v = M._inventory(synth.sections(b)[M.SEC_INV], inv)
    out = {}
    for r in M._children(v, v['item'].index(M.PROPERTY_STORAGE)):
        if v['slot'][r] != M.BOX_SLOT:
            continue
        out[v['item'][r]] = sum(v['qty'][c] for c in M._children(v, r) if v['item'][c] == M.MONEY_CAT)
    return out


class BedStash(unittest.TestCase):
    def test_scan_reads_only_safehouse_box_not_mailboxes(self):
        # Day-1-like save: safehouse box empty (no money row), Brian's $120 and Donnie's $100 uncollected in mailboxes,
        # plus Lucia's $20,000 wallet. The game's stash stat counts only the safehouse box.
        boxes = [(SAFE, None), (BRIAN, 120), (DONNIE, 100)] + [(h, None) for h in STASH_BOXES if h not in (SAFE, BRIAN, DONNIE)]
        stats = [(M.STAT_STASH, 1, 0), (M.STAT_STASH, 2, 0)]
        b0 = money_save(tier=2, bank_money={0: [5000]}, stash_boxes=boxes, wallet=(20000, None), stats=stats)
        stashes = by_kind(b0, 'stash')
        self.assertEqual(len(stashes), 1)
        self.assertEqual((stashes[0]['value'], stashes[0]['max'], stashes[0]['empty'], stashes[0]['experimental']),
                         (0, 20000, True, True))
        self.assertNotIn('boxes', stashes[0])                      # no longer a ten-box total
        # the mailbox cash is never offered as an editable 'other' money row
        self.assertEqual(by_kind(b0, 'other', inv=0), [])
        # Lucia's wallet still reads separately
        self.assertEqual([x['value'] for x in by_kind(b0, 'cash', inv=0)], [20000])

    def test_regression_619_stash_write_never_eats_mailbox_cash(self):
        # The data-loss bug (GitHub #619, PS5-confirmed by StackTheFennec): safehouse box empty, uncollected mailbox
        # cash waiting. The old editor filled the first box that already had a row (Brian's mailbox) and left the
        # safehouse at 0, so the money moved into a box the game never shows.
        boxes = [(SAFE, None), (BRIAN, 120), (DONNIE, 100)] + [(h, None) for h in STASH_BOXES if h not in (SAFE, BRIAN, DONNIE)]
        stats = [(M.STAT_STASH, 1, 0), (M.STAT_STASH, 2, 0),
                 (M.STAT_CASH_PLUS_CHECKING, 1, 0), (M.STAT_CASH_PLUS_CHECKING, 2, 0)]
        b = money_save(tier=1, stash_boxes=boxes, stats=stats)
        before = ps_boxes(b)
        self.assertNotIn(SAFE, {h: q for h, q in before.items() if q})   # safehouse starts with no cash row
        sx = by_kind(b, 'stash')[0]
        self.assertEqual((sx['value'], sx['empty']), (0, True))
        out, log = M.patch(b, [{'inv': 0, 'idx': sx['idx'], 'value': 0, 'newValue': 5000}])
        after = ps_boxes(out)
        # the stash went into the safehouse box, and the mailbox cash is byte-for-byte untouched
        self.assertEqual(after[SAFE], 5000)
        self.assertEqual(after[BRIAN], 120)
        self.assertEqual(after[DONNIE], 100)
        self.assertEqual(by_kind(out, 'stash')[0]['value'], 5000)
        # not a single dollar moved out of a mailbox or any other box
        self.assertEqual({h: q for h, q in after.items() if h != SAFE}, {h: q for h, q in before.items() if h != SAFE})
        # the stash stat (safehouse only) moved, and the mailbox rows stay off the 'other' list
        st = money_stats(out)
        self.assertEqual(st[(M.STAT_STASH, 2)], 5000)
        self.assertEqual(by_kind(out, 'other', inv=0), [])
        self.assertIn('stat_stash', [e['what'] for e in log])

    def test_cap_20000_spill_does_not_reach_mailboxes(self):
        # The over-$20k case: the old editor spilled the excess into the generic mailbox / Kenton's / the motel.
        boxes = [(SAFE, None), (BRIAN, 120), (DONNIE, 100)] + [(h, None) for h in STASH_BOXES if h not in (SAFE, BRIAN, DONNIE)]
        b = money_save(tier=1, stash_boxes=boxes, stats=[(M.STAT_STASH, 2, 0)])
        sx = by_kind(b, 'stash')[0]
        out, _ = M.patch(b, [{'inv': 0, 'idx': sx['idx'], 'value': 0, 'newValue': 30000}])
        after = ps_boxes(out)
        self.assertEqual(after[SAFE], 20000)                       # capped at the game's $20,000 stash cap
        self.assertEqual((after[BRIAN], after[DONNIE]), (120, 100))
        self.assertEqual(by_kind(out, 'stash')[0]['value'], 20000)
        # direct call past the cap is refused cleanly rather than spilling
        with self.assertRaises(M.SaveError) as e:
            M._set_stash(synth.sections(b)[M.SEC_INV], 0, 25000)
        self.assertEqual(str(e.exception), 'out_of_range')

    def test_raise_lower_in_place_and_stash_stat(self):
        # Jason stashed $20,000 in the safehouse box (Lucia stash stat 0, Jason 20,000); mailbox cash also waiting.
        boxes = [(SAFE, 20000), (BRIAN, 120)] + [(h, None) for h in STASH_BOXES if h not in (SAFE, BRIAN)]
        stats = [(M.STAT_CHECKING, 1, 10000), (M.STAT_CASH, 1, 5000), (M.STAT_STASH, 1, 0), (M.STAT_CASH_PLUS_CHECKING, 1, 15000),
                 (M.STAT_CHECKING, 2, 10000), (M.STAT_CASH, 2, 5000), (M.STAT_STASH, 2, 20000), (M.STAT_CASH_PLUS_CHECKING, 2, 35000)]
        b = money_save(tier=2, bank_money={0: [10000]}, stash_boxes=boxes, wallet=(5000, 5000), stats=stats)
        sx = by_kind(b, 'stash')[0]
        self.assertEqual(sx['value'], 20000)
        before_items = len(M._inventory(synth.sections(b)[M.SEC_INV], 0)['item'])
        # Lower to $0 in place (the money row stays at 0, no rows added or removed), mailbox untouched
        down, _ = M.patch(b, [{'inv': 0, 'idx': sx['idx'], 'value': 20000, 'newValue': 0}])
        self.assertEqual(by_kind(down, 'stash')[0]['value'], 0)
        self.assertEqual(ps_boxes(down)[BRIAN], 120)
        self.assertEqual(len(M._inventory(synth.sections(down)[M.SEC_INV], 0)['item']), before_items)
        st_down = money_stats(down)
        # Only Jason matched old=20,000, so only Jason's stash and combined stats moved
        self.assertEqual((st_down[(M.STAT_STASH, 2)], st_down[(M.STAT_CASH_PLUS_CHECKING, 2)]), (0, 15000))
        self.assertEqual((st_down[(M.STAT_STASH, 1)], st_down[(M.STAT_CASH_PLUS_CHECKING, 1)]), (0, 15000))

    def test_stash_stat_protected_when_named_and_copy_edits(self):
        names = [J('other_%d' % i) for i in range(300)]
        names[10], names[11], names[12], names[13], names[14] = (
            J('moneyownednowsavings'), J('moneyownednowbank'), J('moneyownednow'), J('moneyownednowpocket'), J('moneyownednowstash'))
        self.assertEqual(M.money_bases(names), {'cash': 13, 'checking': 11, 'combined': 12, 'savings': 10})
        self.assertEqual(M.stash_base(names), 14)
        b = money_save(tier=1, bank_money={0: [1000]}, stash_boxes=[(h, None) for h in STASH_BOXES],
                       stats=[(14, 1, 0), (12, 1, 1000)], names=names)
        self.assertIn(14, savedit.stats_table(synth.sections(b)[M.SEC_STAT])['protected'][savedit.MONEY_GROUP])
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(b, {'stats': [{'group': savedit.MONEY_GROUP, 'row': 0, 'base': 14, 'qual': 0, 'owner': 1, 'value': 0, 'newValue': 5}]})
        self.assertEqual(str(e.exception), 'protected_stat')
        # Copy stash edit to another save with a safehouse box, capped at the single-box $20,000; skip when absent
        dst_with = money_save(tier=1, bank_money={0: [1000]}, stash_boxes=[(SAFE, None), (BRIAN, None)])
        dst_none = money_save(tier=1, bank_money={0: [1000]})
        sx = by_kind(b, 'stash')[0]
        edits = {'money': [{'inv': 0, 'idx': sx['idx'], 'value': 0, 'newValue': 100000, 'label': 'Bed stash'}]}
        c1, sk1 = copyedits.translate(b, dst_with, edits)
        self.assertEqual(sk1, [])
        self.assertEqual(c1['money'][0]['newValue'], 20000)        # capped to the safehouse box's $20,000
        c2, sk2 = copyedits.translate(b, dst_none, edits)
        self.assertEqual(c2['money'], [])
        self.assertEqual(sk2[0]['why'], 'not_in_save')

    def test_stash_with_bank_repair_and_cash_in_one_edit(self):
        b = money_save(tier=2, bank_money={0: [5000]}, foreign=True, stash_boxes=[(h, None) for h in STASH_BOXES], wallet=(3000, None))
        bx, sx, cx = by_kind(b, 'bank')[0], by_kind(b, 'stash')[0], by_kind(b, 'cash', inv=0)[0]
        out, _ = M.patch(b, [{'inv': 0, 'idx': bx['idx'], 'value': 5000, 'newValue': 10000, 'repair': True},
                             {'inv': 0, 'idx': sx['idx'], 'value': 0, 'newValue': 15000},
                             {'inv': 0, 'idx': cx['idx'], 'value': 3000, 'newValue': 7000}])
        self.assertEqual((by_kind(out, 'bank')[0]['value'], by_kind(out, 'stash')[0]['value'], by_kind(out, 'cash', inv=0)[0]['value']),
                         (10000, 15000, 7000))
        self.assertEqual(by_kind(out, 'bank')[0]['foreignBoxes'], 0)

    def test_item_limit_refusal(self):
        b = money_save(tier=2, bank_money={}, stash_boxes=[(h, None) for h in STASH_BOXES])
        old_max = M.ITEM_MAX, M.ITEM_HEADROOM
        try:
            M.ITEM_MAX, M.ITEM_HEADROOM = len(M._inventory(synth.sections(b)[M.SEC_INV], 0)['item']), 0
            with self.assertRaises(M.SaveError) as e1:
                M.patch(b, [{'inv': 0, 'idx': by_kind(b, 'bank')[0]['idx'], 'value': 0, 'newValue': 1000}])
            self.assertEqual(str(e1.exception), 'item_limit')
            with self.assertRaises(M.SaveError) as e2:
                M.patch(b, [{'inv': 0, 'idx': by_kind(b, 'stash')[0]['idx'], 'value': 0, 'newValue': 1000}])
            self.assertEqual(str(e2.exception), 'item_limit')
        finally:
            M.ITEM_MAX, M.ITEM_HEADROOM = old_max


class MissingAmmo(unittest.TestCase):
    def setUp(self):
        self.b = ammo_save({J('ammo_pistol'): 40, J('ammo_shotgun'): 100, J('ammo_thrown_grenade'): 3},
                           {J('ammo_sniper'): 50, J('ammo_launched_rpg'): 2})

    def test_read_only_lists_missing_standard_types(self):
        r = A.read(self.b)
        self.assertEqual(r['risk'], 'experimental')
        lucia_types = [x['type'] for x in r['characters'][0]['missing']]
        jason_types = [x['type'] for x in r['characters'][1]['missing']]
        self.assertNotIn('pistol', lucia_types)
        self.assertNotIn('shotgun', lucia_types)
        self.assertIn('rifle', lucia_types)
        self.assertIn('sporting', lucia_types)
        self.assertNotIn('sniper', jason_types)
        self.assertIn('pistol', jason_types)
        for bad in ('thrown_grenade', 'thrown_bomb', 'molotov', 'thrown_flashbang'):   # they come with their weapons
            self.assertNotIn(bad, lucia_types)
            self.assertNotIn(bad, jason_types)
        # 1.55.0: the special types, at the most a save holds (ammo.SPECIAL), marked special; Jason carries RPG ammo
        special = {x['type']: (x['full'], x['special'], x['name']) for x in r['characters'][0]['missing'] if x['special']}
        self.assertEqual(special, {'launched_grenade': (12, True, 'ammo_launched_grenade'), 'special_flare': (5, True, 'ammo_special_flare'),
                                   'special_stun': (12, True, 'ammo_special_stun'), 'launched_rpg': (5, True, 'ammo_launched_rpg'),
                                   'speargun': (10, True, 'ammo_launched_spear')})
        self.assertNotIn('launched_rpg', jason_types)
        self.assertIn('speargun', jason_types)
        self.assertFalse(any(x['special'] for x in r['characters'][0]['missing'] if x['type'] == 'rifle'))

    def test_apply_adds_rows_under_character_and_is_idempotent(self):
        out, log = savedit.apply(self.b, {'missingAmmo': {'lucia': [fl.hexid(J('ammo_rifle')), fl.hexid(J('ammo_sporting'))],
                                                          'jason': 'all'}})
        self.assertEqual([(x['what'], x['type'], x['from'], x['to']) for x in log[:2]],
                         [('missing_ammo', 'rifle', 0, 300), ('missing_ammo', 'sporting', 0, 200)])
        self.assertEqual(len(log), 2 + 9 + 4)                      # Lucia +2, Jason +9 (already had sniper) and 4 special (had RPG ammo)
        # Existing ammo rows stay untouched
        after_ammo = {(a['inv'], a['type']): a['value'] for a in savedit.ammo(synth.sections(out)[M.SEC_INV])}
        self.assertEqual(after_ammo[(0, 'pistol')], 40)
        self.assertEqual(after_ammo[(0, 'rifle')], 300)
        self.assertEqual(after_ammo[(0, 'sporting')], 200)
        self.assertEqual(after_ammo[(1, 'sniper')], 50)
        self.assertEqual(after_ammo[(1, 'rifle')], 300)
        # 1.57.0: 'all' leaves the non-lethal types out (ammo.NONLETHAL), so only they are still missing
        self.assertEqual([x['type'] for x in A.read(out)['characters'][1]['missing']], list(A.NONLETHAL))
        # Console-prefixed GUID, EquippedFlags False, under character root
        inv0 = fl.payload(fl.Save(out).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][0]
        m = inv0[M.K_MAIN]
        r_idx = m[M.K_ITEM]['$data'].index(J('ammo_rifle'))
        self.assertEqual((m[M.K_SLOT]['$data'][r_idx], m[M.K_QTY]['$data'][r_idx], m[M.K_FLAG][r_idx]),
                         (J('slotid_ammo'), 300, False))
        self.assertEqual((m[M.K_GUID]['$data'][r_idx] & ((1 << 64) - 1)) >> 32, HIGH)
        # Idempotent: applying again changes nothing
        again, log2 = savedit.apply(out, {'missingAmmo': {'lucia': [fl.hexid(J('ammo_rifle'))], 'jason': 'all'}})
        self.assertEqual((again, log2), (out, []))

    def test_refusals(self):
        def code(fn):
            with self.assertRaises(fl.FeatureError) as e:
                fn()
            return str(e.exception)
        b = self.b
        for not_ok in (J('ammo_thrown_grenade'), J('ammo_thrown_bomb'), J('ammo_molotov'), J('ammo_thrown_flashbang')):
            self.assertEqual(code(lambda h=not_ok: A.apply(b, {'lucia': [fl.hexid(h)]})), 'not_offered')
        for bad in ({'lucia': 'some'}, {'lucia': ['xyz']}, {'trevor': 'all'}, ['lucia'], {'lucia': [11]}):
            self.assertEqual(code(lambda x=bad: A.apply(b, x)), 'bad_request')
        dup = ammo_save({J('ammo_pistol'): 10}, {}, lucia_extra=[(J('ammo_pistol'), J('slotid_ammo'), 5, 'root')])
        self.assertEqual(code(lambda: A.apply(dup, {'lucia': 'all'})), 'ammo_layout')
        self.assertEqual(A.read(dup)['characters'][0]['problem'], 'ammo_layout')
        wrong_parent = ammo_save({}, {}, lucia_extra=[(J('ammo_pistol'), J('slotid_ammo'), 10, 'sp')])
        self.assertEqual(code(lambda: A.apply(wrong_parent, {'lucia': 'all'})), 'ammo_layout')
        zero = ammo_save({J('ammo_pistol'): 0}, {})
        self.assertEqual(code(lambda: A.apply(zero, {'lucia': 'all'})), 'ammo_layout')
        saved_max = A.ITEM_MAX, A.ITEM_HEADROOM
        try:
            A.ITEM_MAX, A.ITEM_HEADROOM = A.read(b)['characters'][0]['items'], 0
            self.assertEqual(code(lambda: A.apply(b, {'lucia': [fl.hexid(J('ammo_rifle'))]})), 'item_limit')
        finally:
            A.ITEM_MAX, A.ITEM_HEADROOM = saved_max
        s = fl.Save(b)
        t = s.text(M.SEC_INV)
        i = t.index(b'"$data":[1,', t.index(b'"%s":' % M.K_ITEMS.encode()))
        s.set_text(M.SEC_INV, t[:i] + b'"$data":[513,' + t[i + len(b'"$data":[1,'):])
        self.assertEqual(code(lambda: A.apply(s.build(), {'lucia': 'all'})), 'inventory_damaged')

    def test_copy_edits_and_app_helpers(self):
        dst = ammo_save({J('ammo_rifle'): 150}, {J('ammo_pistol'): 50})
        edits = {'missingAmmo': {'lucia': [fl.hexid(J('ammo_rifle')), fl.hexid(J('ammo_sporting'))], 'jason': 'all'}}
        copied, skipped = copyedits.translate(self.b, dst, edits)
        self.assertEqual(skipped, [])
        self.assertEqual(copied['missingAmmo']['lucia'], [fl.hexid(J('ammo_sporting'))])   # rifle dropped: dst carries it
        self.assertNotIn(fl.hexid(J('ammo_pistol')), copied['missingAmmo']['jason'])
        self.assertEqual(copyedits.count(copied), 1 + 9 + 5)       # Jason 'all': nine ordinary types and the five special ones
        self.assertEqual(app.patch_edits({'missingAmmo': {'lucia': 'all'}})['missingAmmo'], {'lucia': 'all'})
        with self.assertRaises(ValueError):
            app.patch_edits({'missingAmmo': ['bad']})
        summary = app.summarize([{'what': 'money', 'kind': 'stash', 'from': 0, 'to': 20000},
                                 {'what': 'missing_ammo', 'label': 'Assault rifle ammo (Jason)', 'from': 0, 'to': 300}])
        self.assertEqual(summary, [{'kind': 'stash', 'from': 0, 'to': 20000},
                                   {'kind': 'stat', 'label': 'Assault rifle ammo (Jason)', 'from': 0, 'to': 300}])


if __name__ == '__main__':
    unittest.main()
