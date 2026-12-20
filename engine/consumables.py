# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Fill Lucia's and Jason's consumables to the most the game lets a character carry: Adrenaline, Zombix, Cigarettes and
the Macizo Cigar (Save Garage feature module, shown on the Ammo tab; GitHub issue #44, asked for by Cy9oz).

WHERE THEY ARE (inventory section d3f59a5e, Lucia's inventory 0 and Jason's inventory 1)
  A consumable a character carries is one main-list row at slotid_pocket under the character's own `character` row
  (list 5, slotid_character_0 or _1): ItemIds the item, Quantities how many, EquippedFlags false. Buying more raises that
  row's quantity in place (the game keeps its GUID: one of Lucia's rows went from 20 cigarettes to 40), and a consumable
  that is used up has no row. No game-written save has two rows of one consumable for a character, or a row holding 0.
  The same pocket slot holds collectible cards and other items, which this never touches.

THE MOST A CHARACTER CARRIES (CONSUMABLES below)
  The save keeps no limit for them: no column, no stat (only how many were used and what they cost), no upgrade, and
  growth.py's capacities are the health, stamina, melee and focus bars, not item counts. The limit is the game's own,
  like ammo's full load, and the same for both characters from the first story save on (Jason carries 40 cigarettes and
  3 cigars in the earliest one). Each figure is the highest the game wrote on any game-made row, never exceeded, in the
  owner's game-written saves and on two more consoles (the "100%" save, and the mega save shared by slaysohard on
  Discord): Adrenaline 3, Zombix 5, Cigarettes 40 (two packs of 20), Macizo Cigar 3, the Driip Vape 2, the Joint 1, the
  two Manifesticks 5 (the last three asked for in Discord) and the Coke Baggie 1 (1.57.0: Jason's game-written row in
  the owner's PS5 saves of 27 and 30 Nov 2026, and both characters' in the mega save; its item is 86c4f67d, the game's
  text for that id is "Coke Baggie", its internal name isn't known). Each is filled only to the most the game itself
  has been seen to write, so no row goes past a game-made value. The item database (catalog_sp, the pocket slot's stack
  limit) allows more of some (Vape 3, Joint 3, Coke Baggie 5, Manifesticks 10): those higher figures are only on
  editor-made rows, and are not used.

EXPERIMENTAL (1.57.0, EXPERIMENTAL below; Discord thread "Molly", dihhzillaa)
  Five more pocket consumables of the item database: the Trauma Kit, First Aid Kit, Energy Bar
  (consumable_pocket_health_bar_001), Veterinary Pills and Pet Snacks x10. Each is a consumable the database lets a
  character hold at slotid_pocket, with that slot's stack limit (10, 10, 10, 2 and 10), the most they are filled to.
  No game-written save holds a row of any of them (only the mega save, 1 each, on editor-made or copied rows), so they
  are written the same way as the rest but are never part of 'all' (Fill all), only picked one at a time, behind the
  page's Experimental switch, as never seen in a save. Left out: the Explosives Pack and Ammo Pack (the database gives
  them no pocket slot, so their pocket rows in edited saves aren't the game's), and the Acid Baggie (a commodity with a
  pocket slot but no use, in no save).

MOLLY (not offered, 1.57.0)
  The molly of Adventures in Babysitting (mny_escrt) is commodity_molly, f7e34c21, "Molly" in the game's commodity
  text: drug loot of the same class as Ecstasy (commodity_ecstasy), Pills, Cocaine and Crystal, which the database
  holds only in a stash bag (0xe2f17c38) or the shared slot, up to 99, never at slotid_pocket, and which has no use
  (none of the effects a consumable lists). No save of 150 checked holds a row of it. As a pocket item the game
  couldn't use it, so it isn't offered here; a stash bag in a car's trunk (garage.py, TRUNKS) is where the game would
  keep it.
  Food and drinks are kept at the safehouse (slotid_safehouse_storage), not carried, and are left alone.

WHAT IT CHANGES (the inventory section only: no stat, no money, no other row)
  Each chosen consumable a character has fewer of than the most is set to the most: its row's quantity, in place. A
  character without a row of it gets one, as the game writes one: a main-list row under the character's row at
  slotid_pocket, holding the most, not equipped, registered in Items as (row << 4) | 1, with a GUID of the console's
  (items.py's way: the console's high 32 bits, counting up from the highest GUID of that console). A consumable at the
  most, or above it (no game-written save holds more), is left as it is, so the same edit applied again changes nothing.
  'all' is every one of CONSUMABLES; an EXPERIMENTAL one is changed only when its id is picked.
  The quantities are changed in the section's text and the new rows appended column by column, never re-serialised.

EXACT COUNTS (1.58.x, Discord feature thread 1580979793636237472, red.john666: "remove their coke baggies")
  A character's choice may also be {id: count | 'max'}: 'max' is the fill above, a count (0 up to the most) is what the
  character carries after the edit, exactly. A count above the current one raises the row in place (or adds a row
  holding it, as above); one below lowers it in place. 0 takes the row out, as the game does when the last one is used:
  in 71 distinct saves of the owner's and players' consoles no consumable row ever holds 0, and a consumable the
  character carried in an earlier save of the same console and has none of in a later one has no row there, its GUID
  nowhere in the later save (no ParentGuids entry, no other section). The row comes out with items._drop_edit (each
  column of the main list loses that position, Items loses its entry and the main list's later entries close up by one,
  every kept token byte for byte, ParentGuids untouched: a consumable row is never a parent) and the inventory is
  checked with items._drop_verify. A count equal to the current one changes nothing, also for a row above the most; a
  count above the most is refused (bad_request), so no row goes past a game-made value. A removal frees an Items entry:
  the cap (money.item_cap, with savedit's edit_start floor) is checked on what the character has after the edit, adds
  less removals. Removing never touches another item, another slot's row of the same item (the safehouse's) or a stat.
  New rows' GUIDs count up from the highest of the console before the removal, so a GUID taken out is never reused.

CHECKED BEFORE AND AFTER (refused with FeatureError, nothing written)
  inventory_damaged (guns._view's rules), consumables_layout (the inventory isn't shaped as guns._view needs, or a
  consumable's pocket row isn't one main-list row under the character's row holding at least 1, or a row to take out is
  a parent), item_limit (Items would pass money.item_cap), not_offered (not one of CONSUMABLES), bad_request (also a
  count that isn't a whole number from 0 to the most), guid_overflow, verify_failed (the inventory isn't the old one with
  exactly those quantities and rows).

RISK: experimental. On a PS5 after title update 930.087.001 (30 Nov 2026) Lucia carried Adrenaline 3 and Zombix 5.
Jason's consumables, Lucia's Cigarettes and Macizo Cigars, the Coke Baggie and the EXPERIMENTAL five aren't tested yet.
Exact counts (a row lowered in place, a row taken out at 0) aren't tested on a PS5 yet.
"""
import featurelib as fl
import guns
import itemnames
import items
import money

FEATURE = 'consumables'
SEC = money.SEC_INV
J = money.joaat
M32 = fl.M32
Q = money.K_QTY
POCKET = J('slotid_pocket')
CHARACTERS, NTH, NAME = guns.CHARACTERS, guns.NTH, guns.NAME
ITEM_LIMIT, ITEM_MAX, ITEM_HEADROOM = money.ITEM_LIMIT, money.ITEM_MAX, money.ITEM_HEADROOM
NAMES = {}                                                       # item -> its internal name, where known


def _c(key, item, most):
    """One consumable: (key, item hash, the most), from its internal name, or its hash where the name isn't known."""
    h = item if isinstance(item, int) else J(item)
    if not isinstance(item, int):
        NAMES[h] = item
    return key, h, most


# (key, item, the most a character carries: the highest the game wrote on a game-made row, see above)
CONSUMABLES = (_c('adrenaline', 'consumable_pocket_bullshark_001', 3),
               _c('zombix', 'consumable_pocket_pills_001', 5),
               _c('cigarettes', 'consumable_pocket_cigarettes_001', 40),
               _c('cigar', 'consumable_pocket_cigars_001', 3),
               _c('vape', 'consumable_pocket_vape_001', 2),
               _c('joint', 'consumable_pocket_weed_420', 1),
               _c('manifestick', 'consumable_pocket_manifestick_001', 5),
               _c('manifestick_pure', 'consumable_pocket_manifestick_002', 5),
               _c('coke', 0x86c4f67d, 1))                         # the Coke Baggie: its internal name isn't known
# (key, item, the most: the pocket slot's stack limit in the item database) never seen in a save, see EXPERIMENTAL above
EXPERIMENTAL = (_c('trauma_kit', 'consumable_pocket_trauma_kit_001', 10),
                _c('first_aid_kit', 'consumable_pocket_first_aid_kit_001', 10),
                _c('energy_bar', 'consumable_pocket_health_bar_001', 10),
                _c('vet_pills', 'consumable_pocket_vet_pills_001', 2),
                _c('pet_snacks', 'consumable_pocket_petsnack_001', 10))
ALL = CONSUMABLES + EXPERIMENTAL
ORDER = [h for _, h, _ in CONSUMABLES]                           # 'all'
EXP = frozenset(h for _, h, _ in EXPERIMENTAL)
MOST = {h: most for _, h, most in ALL}
# the game's names: its text keyed by the item id (itemnames.ITEM_LABELS, and idb_consumable's for those it lacks)
GAME_TEXT = {0x86c4f67d: 'Coke Baggie', 0x5d2bdb2e: 'Trauma Kit', 0xd2801c3f: 'First Aid Kit', 0x71368dcf: 'Energy Bar',
             0xa6d437af: 'Veterinary Pills', 0x98c9086d: 'Pet Snacks x10'}
LABEL = {h: itemnames.ITEM_LABELS.get(h) or GAME_TEXT[h] for _, h, _ in ALL}


class _State:
    """One character's inventory, checked with guns._view's rules, and the pocket rows of its consumables."""

    def __init__(self, inv, who):
        try:
            self.view = guns._view(inv, who)
        except fl.FeatureError as e:
            raise fl.FeatureError('consumables_layout' if str(e) == 'guns_layout' else str(e)) from e
        qty = guns._column(inv[money.K_MAIN][Q], False)
        self.parents = {g & items.U64 for g in guns._column(inv[money.K_PARENTS], False)}   # ParentGuids: rows with rows under them
        self.rows = {}                                           # item -> {'pos', 'guid', 'qty'}
        for r in self.view['rows']:
            if r['item'] not in MOST or r['slot'] != POCKET:
                continue                                         # other items, and a consumable kept elsewhere (the safehouse)
            if r['list'] != 1 or r['parent_guid'] != self.view['root'] or r['item'] in self.rows or qty[r['pos']] < 1:
                raise fl.FeatureError('consumables_layout')
            self.rows[r['item']] = {'pos': r['pos'], 'guid': r['guid'], 'qty': qty[r['pos']]}

    def value(self, h):
        row = self.rows.get(h)
        return row['qty'] if row else 0


# ---------------------------------------------------------------- read
def read(b):
    """Each character's consumables for the page (GET /api/slot's 'consumables'): how many it carries ('value', 0 without
    a row), the most ('max'), and what Max does ('state': 'add' without a row, 'raise' below the most, 'full' at it,
    'over' above it, left alone), and 'experimental' for the EXPERIMENTAL ones (never seen in a save). 'items' and
    'itemsFree': the inventory's Items entries, and those left under money.item_cap."""
    t = fl.Save(b).text(SEC)
    try:
        _, invs = guns._inventories(t)
    except (fl.FeatureError, ValueError, KeyError, TypeError):
        invs = None
    chars = []
    for who, name, nth in CHARACTERS:
        c = {'key': who, 'name': name, 'problem': None, 'items': None, 'itemsFree': None, 'consumables': []}
        try:
            if invs is None:
                raise fl.FeatureError('consumables_layout')
            st = _State(invs[nth], who)
        except fl.FeatureError as e:
            c['problem'] = str(e)
            chars.append(c)
            continue
        c['items'] = len(st.view['items'])
        c['itemsFree'] = money.item_cap(c['items'], ITEM_MAX, ITEM_HEADROOM) - c['items']
        for key, h, most in ALL:
            v = st.value(h)
            state = 'add' if h not in st.rows else 'raise' if v < most else 'full' if v == most else 'over'
            c['consumables'].append({'id': fl.hexid(h), 'key': key, 'name': NAMES.get(h), 'label': LABEL[h], 'value': v, 'max': most,
                                     'state': state, 'experimental': h in EXP})
        chars.append(c)
    return {'feature': FEATURE, 'characters': chars, 'itemLimit': ITEM_LIMIT, 'itemMax': ITEM_MAX, 'itemSeen': money.ITEM_SEEN,
            'itemHeadroom': ITEM_HEADROOM, 'risk': 'experimental'}


# ---------------------------------------------------------------- apply
def _target(v):
    """One consumable's wish: 'max', or a whole number of 0 or more (a bool isn't one). -> 'max' | int, or bad_request."""
    if v == 'max':
        return v
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise fl.FeatureError('bad_request')
    return v


def _choice(choice):
    """{who: {item: 'max' | count}, in ALL's order} from {'lucia': [ids (8 hex digits)] | 'all' | {id: 'max' | count},
    'jason': ...}: 'all' is CONSUMABLES, never an EXPERIMENTAL one, and a list of ids is each one to the most."""
    if not isinstance(choice, dict) or set(choice) - set(NTH):
        raise fl.FeatureError('bad_request')
    out = {}
    for who in NTH:
        want = choice.get(who)
        if want is None:
            continue
        if want == 'all':
            out[who] = {h: 'max' for h in ORDER}
            continue
        if isinstance(want, list):
            want = {x: 'max' for x in want} if all(isinstance(x, str) for x in want) else None
        if not isinstance(want, dict):
            raise fl.FeatureError('bad_request')
        wish = {}
        for x, v in want.items():
            wish[items._hex(x)] = _target(v)                    # bad_request for anything but 8 hex digits
        if set(wish) - set(MOST):
            raise fl.FeatureError('not_offered')
        out[who] = {h: wish[h] for _, h, _ in ALL if h in wish}
    return out


class _NewRows:
    """The rows a character gets, in the form items._layout takes: one pocket row per consumable it has none of,
    holding what it is set to (add: [(item, count)])."""

    def __init__(self, st, add):
        self.rows = [{'list': 1, 'item': h, 'slot': POCKET, 'parent': ('old', st.view['root']), 'qty': n, 'eq': False,
                      'extra': {}} for h, n in add]


def _guids(invs):
    """A function giving the next GUID of the console, as items.apply does: the console's high 32 bits (those of
    sp_player) and the low bits counting up from the highest of that console's GUIDs in any inventory, skipping any in use."""
    high, used, low = items._console(invs)
    at = [low]

    def next_guid():
        while True:
            at[0] += 1
            if at[0] > M32:
                raise fl.FeatureError('guid_overflow')
            u = (high << 32) | at[0]
            if u not in used:
                used.add(u)
                return items._signed(u)
    return next_guid


def _set_quantities(t, nth, changes):
    """Set Quantities of the nth inventory's main list in place: changes {row: (old, new)}, each old value checked."""
    s0, _ = fl.walk(t, fl.CODE, fl.key(SEC), guns.K_INVS)
    a, _ = fl.elements(t, s0)[nth]
    ms, _ = fl.member(t, a, money.K_MAIN)
    qs, _ = fl.member(t, ms, Q)
    span, toks = fl.typed_values(t, qs)
    if span is None:
        raise fl.FeatureError('consumables_layout')
    for pos, (old, new) in changes.items():
        if not 0 <= pos < len(toks) or toks[pos] != b'%d' % old:
            raise fl.FeatureError('verify_failed')
        toks[pos] = b'%d' % new
    return t[:span[0]] + b','.join(toks) + t[span[1]:]


def _only_quantities(old_inv, new_inv, changes):
    """The inventory after the quantities are set: the old one with exactly those Quantities changed."""
    if list(new_inv) != list(old_inv) or any(new_inv[k] != old_inv[k] for k in old_inv if k != money.K_MAIN):
        raise fl.FeatureError('verify_failed')
    om, nm = old_inv[money.K_MAIN], new_inv[money.K_MAIN]
    if list(nm) != list(om) or any(nm[k] != om[k] for k in om if k != Q) or nm[Q].get('$content') != om[Q].get('$content'):
        raise fl.FeatureError('verify_failed')
    ov, nv = guns._column(om[Q], False), guns._column(nm[Q], False)
    if len(nv) != len(ov) or any(nv[i] != (changes[i][1] if i in changes else ov[i]) for i in range(len(ov))):
        raise fl.FeatureError('verify_failed')


def _plan(st, wish):
    """What one character's wish changes: {item: (from, to)}, the rows set in place {row: (old, new)}, the rows to add
    [(item, count)] and the rows to take out [row]. 'max' raises to the most (a row at it or above it is left); a count
    equal to what it carries changes nothing; a count above the most is refused."""
    change, set_, add, drop = {}, {}, [], []
    for h, t in wish.items():
        cur = st.value(h)
        new = (MOST[h] if cur < MOST[h] else cur) if t == 'max' else t
        if new == cur:
            continue
        if new > MOST[h]:
            raise fl.FeatureError('bad_request', '%s: %d asked, at most %d' % (LABEL[h], new, MOST[h]))
        row = st.rows.get(h)
        if row is None:
            add.append((h, new))
        elif new == 0:
            if row['guid'] & items.U64 in st.parents:
                raise fl.FeatureError('consumables_layout')     # a row with rows under it: never seen, never taken out
            drop.append(row['pos'])
        else:
            set_[row['pos']] = (cur, new)
        change[h] = (cur, new)
    return change, set_, add, sorted(drop)


def _same_outside(top, invs, top2, invs2, edited):
    """Every inventory but the edited ones (and the rest of the section) as it was."""
    if len(invs2) != len(invs) or {k: v for k, v in top2.items() if k != guns.K_INVS} != {k: v for k, v in top.items() if k != guns.K_INVS}:
        raise fl.FeatureError('verify_failed')
    for i, (a, z) in enumerate(zip(invs, invs2)):
        if i not in edited and a != z:
            raise fl.FeatureError('verify_failed')


def apply(b, choice):
    """choice: {'lucia': [consumable ids] | 'all' | {id: 'max' | count}, 'jason': ...} -> (new bytes, log). 'max' (and
    each id of a list) sets a consumable a character has fewer of than the most to the most; a count sets it to exactly
    that (0 takes its row out); what the choice doesn't name, and every other row, is left as it is."""
    want = _choice(choice)
    if not any(want.values()):
        return b, []
    s = fl.Save(b)
    t = s.text(SEC)
    top, invs = guns._inventories(t)
    plans = {}
    for who, wish in want.items():
        st = _State(invs[NTH[who]], who)                         # a damaged inventory or another layout: refused, nothing written
        change, set_, add, drop = _plan(st, wish)
        if change:
            n = len(st.view['items'])
            if money.item_over(n, len(add) - len(drop), ITEM_MAX, ITEM_HEADROOM, who):   # what it has after: adds less removals
                raise fl.FeatureError('item_limit', money.item_detail(who, n - len(drop), len(add), ITEM_MAX, ITEM_HEADROOM))
            plans[who] = (st, change, set_, add, drop)
    if not plans:
        return b, []
    edited = {NTH[w] for w in plans}
    order = sorted(plans, key=lambda w: -NTH[w])                 # Jason's inventory comes later in the text: it goes first
    # 1. the quantities of the rows the characters keep, in place
    t1 = t
    for who in order:
        if plans[who][2]:
            t1 = _set_quantities(t1, NTH[who], plans[who][2])
    top1, invs1 = guns._inventories(t1)
    _same_outside(top, invs, top1, invs1, edited)
    for who in plans:
        _only_quantities(invs[NTH[who]], invs1[NTH[who]], plans[who][2])
    next_guid = _guids(invs1)                                    # before any row goes: a GUID taken out is never handed out again
    # 2. the rows set to 0 taken out, as the game leaves a consumable used up (items._drop_edit: every kept token as written)
    t2 = t1
    for who in order:
        if plans[who][4]:
            t2 = items._drop_edit(t2, NTH[who], invs1[NTH[who]], {1: set(plans[who][4])})
    top2, invs2 = guns._inventories(t2)
    _same_outside(top, invs, top2, invs2, edited)
    for who in plans:
        if plans[who][4]:
            items._drop_verify(invs1[NTH[who]], invs2[NTH[who]], who, {1: set(plans[who][4])})
        elif invs1[NTH[who]] != invs2[NTH[who]]:
            raise fl.FeatureError('verify_failed')
    # 3. the new rows, appended column by column as items.py appends its rows (Lucia's GUIDs first, then Jason's)
    laid, t3 = {}, t2
    try:
        for who in sorted(plans, key=lambda w: NTH[w]):
            st, _, _, add, _ = plans[who]
            if add:
                laid[who] = items._layout(_NewRows(st, add), invs2[NTH[who]], next_guid)
        for who in sorted(laid, key=lambda w: -NTH[w]):
            values, new_parents, new_items, _ = laid[who]
            t3 = items._edit(t3, NTH[who], invs2[NTH[who]], values, new_parents, new_items, [])
    except fl.FeatureError as e:
        raise fl.FeatureError('consumables_layout' if str(e) == 'items_layout' else str(e)) from e
    # 4. read back: every inventory but the edited ones as it was, those exactly as planned, the rest of the section too
    top3, invs3 = guns._inventories(t3)
    _same_outside(top, invs, top3, invs3, edited)
    log = []
    for who in sorted(plans, key=lambda w: NTH[w]):
        a, z = invs2[NTH[who]], invs3[NTH[who]]
        st, change, _, add, drop = plans[who]
        if who in laid:
            values, new_parents, new_items, _ = laid[who]
            items._verify(a, z, who, values, new_parents, new_items, [], None)
        elif a != z:
            raise fl.FeatureError('verify_failed')
        after = _State(z, who)
        for _, h, _ in ALL:                                      # each chosen consumable at what it was set to, the rest as they were
            if after.value(h) != change.get(h, (None, st.value(h)))[1]:
                raise fl.FeatureError('verify_failed')
        n_items = len(st.view['items'])
        for h, (cur, new) in change.items():
            log.append({'what': 'consumables', 'label': '%s (%s)' % (LABEL[h], NAME[who]), 'from': cur, 'to': new,
                        'character': who, 'item': fl.hexid(h), 'added': cur == 0, 'removed': new == 0,
                        'items': [n_items, n_items + len(add) - len(drop)], 'experimental': h in EXP})
    s.set_text(SEC, t3)
    return s.build(), log
