"""consumables (issue #44): Adrenaline, Zombix, Cigarettes and the Macizo Cigar to the most a character carries, on a
small synthetic save shaped as the game writes the two characters' inventories (nothing here comes from a real save):
a row raised in place, a row added where a character has none, nothing else touched, the same edit again changing
nothing, and the refusals."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import consumables as C
import featurelib as fl
import guns
import money as M
import savedit

J = M.joaat
ADRENALINE, ZOMBIX, CIGARETTES, CIGAR = (J(n) for n in ('consumable_pocket_bullshark_001', 'consumable_pocket_pills_001',
                                                         'consumable_pocket_cigarettes_001', 'consumable_pocket_cigars_001'))
CARD = 0xafe9dbaa                                                 # a pocket item that isn't a consumable (the Acid Baggie: not offered)
HIGH = 0x5eed0001                                                  # the console's high 32 bits
SP = (HIGH << 32) | 1


def col(kind, vals):
    return {'$content': kind, '$data': vals} if vals else {'$content': kind}


def inventory(who, pocket, extra=()):
    """One character's inventory: sp_player, the character's row (list 5), its weapon container, ammo, and pocket rows
    {item: quantity} under the character; extra: more (item, slot, quantity, parent 'root' | 'sp') main-list rows."""
    n = 0 if who == 'lucia' else 1
    root = (HIGH << 32) | (10 + n)
    base = 100 + 50 * n
    parents = [SP, root]
    main = [(SP, 0, J('sp_player'), J('slotid_none'), 1), ((HIGH << 32) | base, 1, J('weapon_container'), J('slotid_weapon_container'), 1),
            ((HIGH << 32) | (base + 1), 1, J('ammo_pistol'), J('slotid_ammo'), 40)]
    for k, (item, qty) in enumerate(pocket.items()):
        main.append(((HIGH << 32) | (base + 2 + k), 1, item, J('slotid_pocket'), qty))
    for k, (item, slot, qty, under) in enumerate(extra):
        main.append(((HIGH << 32) | (base + 20 + k), 0 if under == 'sp' else 1, item, slot, qty))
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
    inv = {guns.K_INV_ID: guns.INVENTORY_ID[who] - (1 << 32), M.K_MAIN: lst(main, ()), M.K_SUBLISTS[0]: lst([], ()),
           M.K_SUBLISTS[1]: weapons, M.K_SUBLISTS[2]: lst([], ('$0x9dac6294',)), M.K_SUBLISTS[3]: lst(chars, ()),
           M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(main))] + [5]),
           M.K_PARENTS: col('int64_array', [p - (1 << 64) if p >= 1 << 63 else p for p in parents]), guns.K_HISTORY: []}
    return inv


def save(lucia, jason, lucia_extra=(), jason_extra=()):
    invs = [inventory('lucia', lucia, lucia_extra), inventory('jason', jason, jason_extra)]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, synth.stats_section([('int32', 'numused', 'adrenaline', 'story000', 4)]))])


def state(b):
    return {c['key']: {x['key']: (x['value'], x['state']) for x in c['consumables']} for c in C.read(b)['characters']}


def main_rows(b, n):
    inv = fl.payload(fl.Save(b).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][n]
    m = inv[M.K_MAIN]
    data = lambda k: m[k] if isinstance(m[k], list) else m[k].get('$data', [])
    return list(zip(*(data(k) for k in guns.MAIN_COLUMNS))), inv


class Read(unittest.TestCase):
    def test_states(self):
        b = save({ZOMBIX: 2, CIGARETTES: 40, CIGAR: 9}, {ADRENALINE: 3})
        new = {'vape': (0, 'add'), 'joint': (0, 'add'), 'manifestick': (0, 'add'), 'manifestick_pure': (0, 'add'), 'coke': (0, 'add'),
               **{k: (0, 'add') for k, _, _ in C.EXPERIMENTAL}}
        self.assertEqual(state(b), {'lucia': {'adrenaline': (0, 'add'), 'zombix': (2, 'raise'), 'cigarettes': (40, 'full'), 'cigar': (9, 'over'), **new},
                                    'jason': {'adrenaline': (3, 'full'), 'zombix': (0, 'add'), 'cigarettes': (0, 'add'), 'cigar': (0, 'add'), **new}})
        r = C.read(b)
        self.assertEqual([x['max'] for x in r['characters'][0]['consumables']], [3, 5, 40, 3, 2, 1, 5, 5, 1, 10, 10, 10, 2, 10])
        self.assertEqual([x['label'] for x in r['characters'][0]['consumables']],
                         ['Adrenaline', 'Zombix', 'Cigarettes', 'Macizo Cigar', 'Driip Vape', 'Joint', 'Vitality Manifestick', 'Pure Manifestick',
                          'Coke Baggie', 'Trauma Kit', 'First Aid Kit', 'Energy Bar', 'Veterinary Pills', 'Pet Snacks x10'])
        self.assertEqual([x['experimental'] for x in r['characters'][0]['consumables']], [False] * 9 + [True] * 5)
        self.assertEqual(r['characters'][0]['items'], 7)                # 6 main rows and the character's row
        self.assertEqual((r['itemMax'], r['itemSeen'], r['itemHeadroom']), (5492, 5492, 300))   # 1.55.1: heraizen's fresh PS5 save


class Apply(unittest.TestCase):
    def setUp(self):
        self.b = save({ZOMBIX: 2, CARD: 1}, {ADRENALINE: 1, CIGARETTES: 40})

    def test_all(self):
        out, log = savedit.apply(self.b, {'consumables': {'lucia': 'all', 'jason': 'all'}})
        most = {key: m for key, _, m in C.CONSUMABLES}
        exp = {key: (0, 'add') for key, _, _ in C.EXPERIMENTAL}       # 'all' never takes an experimental one
        self.assertEqual(state(out), {w: {**{k: (m, 'full') for k, m in most.items()}, **exp} for w in ('lucia', 'jason')})
        self.assertEqual([(x['label'], x['from'], x['to'], x['added']) for x in log],
                         [('Adrenaline (Lucia)', 0, 3, True), ('Zombix (Lucia)', 2, 5, False), ('Cigarettes (Lucia)', 0, 40, True),
                          ('Macizo Cigar (Lucia)', 0, 3, True), ('Driip Vape (Lucia)', 0, 2, True), ('Joint (Lucia)', 0, 1, True),
                          ('Vitality Manifestick (Lucia)', 0, 5, True), ('Pure Manifestick (Lucia)', 0, 5, True), ('Coke Baggie (Lucia)', 0, 1, True),
                          ('Adrenaline (Jason)', 1, 3, False), ('Zombix (Jason)', 0, 5, True), ('Macizo Cigar (Jason)', 0, 3, True),
                          ('Driip Vape (Jason)', 0, 2, True), ('Joint (Jason)', 0, 1, True), ('Vitality Manifestick (Jason)', 0, 5, True),
                          ('Pure Manifestick (Jason)', 0, 5, True), ('Coke Baggie (Jason)', 0, 1, True)])
        again, log2 = savedit.apply(out, {'consumables': {'lucia': 'all', 'jason': 'all'}})
        self.assertEqual((again, log2), (out, []))                    # the same edit again changes nothing
        self.assertEqual(savedit.apply(self.b, {'consumables': {'lucia': 'all', 'jason': 'all'}})[0], out)

    def test_rows(self):
        out, _ = C.apply(self.b, {'lucia': [fl.hexid(ZOMBIX), fl.hexid(CIGARETTES)]})
        old, oinv = main_rows(self.b, 0)
        new, ninv = main_rows(out, 0)
        self.assertEqual(len(new), len(old) + 1)
        for o, n in zip(old, new):                                    # every old row as it was, but Zombix's quantity
            self.assertEqual(n, o[:4] + (5,) + o[5:] if o[2] == ZOMBIX else o)
        g, p, item, slot, qty, eq = new[-1]                            # the new row: under the character, at the pocket
        parents = ninv[M.K_PARENTS]['$data']
        self.assertEqual((item, slot, qty, eq), (CIGARETTES, J('slotid_pocket'), 40, False))
        self.assertEqual(parents[p] & ((1 << 64) - 1), (HIGH << 32) | 10)
        self.assertEqual((g & ((1 << 64) - 1)) >> 32, HIGH)          # a GUID of the console's
        self.assertEqual(ninv[M.K_ITEMS]['$data'], oinv[M.K_ITEMS]['$data'] + [(len(old) << 4) | 1])
        self.assertEqual(ninv[M.K_PARENTS], oinv[M.K_PARENTS])
        self.assertEqual(main_rows(out, 1), main_rows(self.b, 1))     # Jason's inventory as it was
        s0, s1 = synth.sections(self.b), synth.sections(out)
        self.assertEqual(s0[M.SEC_STAT], s1[M.SEC_STAT])              # no stat changes
        self.assertEqual(state(out)['lucia']['adrenaline'], (0, 'add'))   # not chosen: left alone

    def test_nothing_to_do(self):
        b = save({ADRENALINE: 3, ZOMBIX: 7}, {})
        self.assertEqual(C.apply(b, {'lucia': [fl.hexid(ADRENALINE), fl.hexid(ZOMBIX)]}), (b, []))   # at the most, and above it
        self.assertEqual(C.apply(b, {'lucia': [], 'jason': []}), (b, []))

    def test_refusals(self):
        def code(fn):
            with self.assertRaises(fl.FeatureError) as e:
                fn()
            return str(e.exception)
        b = self.b
        self.assertEqual(code(lambda: C.apply(b, {'lucia': [fl.hexid(CARD)]})), 'not_offered')
        for bad in ({'lucia': 'some'}, {'lucia': ['xyz']}, {'franklin': 'all'}, ['lucia'], {'lucia': [11]}):
            self.assertEqual(code(lambda: C.apply(b, bad)), 'bad_request', bad)
        two = save({ZOMBIX: 2}, {}, lucia_extra=[(ZOMBIX, J('slotid_pocket'), 1, 'root')])
        self.assertEqual(code(lambda: C.apply(two, {'lucia': 'all'})), 'consumables_layout')    # two rows of one consumable
        self.assertEqual(C.read(two)['characters'][0]['problem'], 'consumables_layout')
        other = save({}, {}, lucia_extra=[(ZOMBIX, J('slotid_pocket'), 1, 'sp')])
        self.assertEqual(code(lambda: C.apply(other, {'lucia': 'all'})), 'consumables_layout')  # under another parent
        zero = save({ZOMBIX: 0}, {})
        self.assertEqual(code(lambda: C.apply(zero, {'lucia': 'all'})), 'consumables_layout')   # a row holding 0
        kept = save({}, {}, lucia_extra=[(ZOMBIX, J('slotid_safehouse_storage'), 4, 'sp')])   # kept elsewhere: not the pocket's
        self.assertEqual(state(kept)['lucia']['zombix'], (0, 'add'))
        saved = C.ITEM_MAX, C.ITEM_HEADROOM
        try:
            C.ITEM_MAX, C.ITEM_HEADROOM = C.read(b)['characters'][0]['items'], 0   # Lucia's inventory full: room for no new row
            self.assertEqual(code(lambda: C.apply(b, {'lucia': [fl.hexid(ADRENALINE)]})), 'item_limit')
            self.assertEqual(C.apply(b, {'lucia': [fl.hexid(ZOMBIX)]})[1][0]['to'], 5)  # raising a row takes no entry
        finally:
            C.ITEM_MAX, C.ITEM_HEADROOM = saved
        s = fl.Save(b)
        t = s.text(M.SEC_INV)
        i = t.index(b'"$data":[1,', t.index(b'"%s":' % M.K_ITEMS.encode()))      # Lucia's first Items entry, row 0 of the main list
        s.set_text(M.SEC_INV, t[:i] + b'"$data":[513,' + t[i + len(b'"$data":[1,'):])  # now a row that doesn't exist
        self.assertEqual(code(lambda: C.apply(s.build(), {'lucia': 'all'})), 'inventory_damaged')
        with self.assertRaises(savedit.SaveError):
            savedit.apply(b, {'consumables': {'lucia': [fl.hexid(CARD)]}})


if __name__ == '__main__':
    unittest.main()
