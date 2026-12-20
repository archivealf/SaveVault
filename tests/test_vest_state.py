"""The vest on the World tab (engine/player.py), on a small synthetic save shaped as the game writes the two characters'
saved outfits and inventories (nothing here comes from a real save). The game records a worn vest twice: EquippedFlags
on the vest's wardrobe row and the vest among the kits of the outfit the character has on. Its armour is kept while the
vest is off too, and shows in the game only while the vest is worn. So: worn needs both marks, armour with neither is
stored, half a worn vest is unknown, and the vest edit gives a bare character's vest its armour without putting it on."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import re
import unittest

import synth
import featurelib as fl
import money as M
import player as P

J = M.joaat
OUTFIT, OTHER_OUTFIT = 0x9d26590d, 0x1116fccb               # the outfit a character has on, and another saved one
BASE = 0x44e21c90                                          # the state a worn garment's kit has
SHIRT = {'lucia': J('garment_s01_tanktopcasual_fr1_000_028'), 'jason': J('garment_s01_tanktopcasual_mr1_001_044')}
LOCKER = J('slotid_locker_armor_01')


def character(who, armour=0.0, top=0.0, cached=False, outfit=(), other=(), active=OUTFIT):
    """One PlayerSavedOutfits entry: armour on part 1, the kits of the outfit it has on and of one other saved outfit."""
    kits = lambda xs: [{'$0x65121749': {'$data': '0x%08x' % k}, '$0x3eaddcd7': {'$data': '0x%08x' % BASE}} for k in xs]
    parts = [{P.K_ARMOUR: '@%f' % (armour if i == P.VEST_PART else 0.0), P.K_MAX: '@%f' % (top if i == P.VEST_PART else 0.0),
              P.K_PART_FLAG: False} for i in range(P.N_PARTS)]
    return {'$key': '0x%08x' % P.OUTFIT_KEY[who],
            P.K_SAVED: [{'$key': '0x%08x' % OTHER_OUTFIT, P.K_KITS: kits(other), '$0x890aca98': [], '$0xce95106e': {'$data': '0x00000000'}, '$0xd690d968': 0},
                        {'$key': '0x%08x' % OUTFIT, P.K_KITS: kits((SHIRT[who],) + tuple(outfit)), '$0x890aca98': [], '$0xce95106e': {'$data': '0x00000000'}, '$0xd690d968': 0}],
            P.K_ACTIVE: {'$data': '0x%08x' % active}, '$0x8272bc03': {'$data': '0x%08x' % active},
            P.K_PARTS: parts, P.K_CACHED: cached, '$0xcabbe057': [], '$0xfb82c1d0': False}


def inventory(who, rows):
    """One character's inventory with its wardrobe list: rows [(item, slot, EquippedFlags)]."""
    col = lambda kind, vals: {'$content': kind, '$data': vals} if vals else {'$content': kind}
    wardrobe = {M.K_GUID: col('int64_array', [1000 + i for i in range(len(rows))]), M.K_PARENT: col('int_array', [0] * len(rows)),
                M.K_ITEM: col('int_array', [r[0] for r in rows]), M.K_SLOT: col('int_array', [r[1] for r in rows]),
                M.K_QTY: col('int64_array', [1] * len(rows)), M.K_FLAG: [r[2] for r in rows]}
    return {P.K_INVENTORY_ID: P.INVENTORY_ID[who] - (1 << 32), P.K_WARDROBE: wardrobe}


def save(lucia, jason, lucia_rows, jason_rows):
    """A save from each character's outfit entry (character()) and wardrobe rows (inventory()), Jason's entry first as
    in every game save; floats written as the game writes them, with six decimals."""
    looks = synth.code_section(P.LOOKS, {P.K_OUTFITS: [jason, lucia]})
    looks = re.sub(rb'"@(-?[0-9]+\.[0-9]+)"', rb'\1', looks)
    inv = synth.code_section(M.SEC_INV, {P.K_INVENTORIES: [inventory('lucia', lucia_rows), inventory('jason', jason_rows)]})
    return synth.container([(P.CHAR, synth.code_section(P.CHAR, {})), (P.LOOKS, looks), (M.SEC_INV, inv)])


def vest_row(who, equipped=False):
    return (P.VEST[who], P.VEST_SLOT, equipped)


WORN = dict(armour=150.0, top=150.0, cached=True)


def states(b):
    # the vest's state, armour and ownership; canWear (whether 'wear the vest' is offered) is checked on its own below, and
    # what 'remove body armour' reads (vests, canRemove, ...) in test_remove_armour.py
    return {c['key']: {k: v for k, v in c['vest'].items() if k in ('state', 'armour', 'max', 'owned')} for c in P.read(b)['characters']}


def vest_of(b, who):
    return next(c['vest'] for c in P.read(b)['characters'] if c['key'] == who)


class Read(unittest.TestCase):
    def test_worn_needs_both_marks(self):
        b = save(character('lucia', outfit=[P.VEST['lucia']], **WORN), character('jason', outfit=[P.VEST['jason']], armour=41.0, top=150.0, cached=True),
                 [vest_row('lucia', True)], [vest_row('jason', True)])
        self.assertEqual(states(b), {'lucia': {'state': 'worn', 'armour': 150.0, 'max': 150.0, 'owned': True},
                                     'jason': {'state': 'worn', 'armour': 41.0, 'max': 150.0, 'owned': True}})

    def test_armour_with_the_vest_off_is_stored(self):
        # the 30 Nov PS5 test: armour kept for the vest, the vest off (its row not equipped, not in the outfit)
        b = save(character('lucia', armour=129.286865, top=150.0, cached=True), character('jason', **WORN),
                 [vest_row('lucia'), (P.VEST['lucia'], LOCKER, False)], [vest_row('jason')])
        self.assertEqual(states(b), {'lucia': {'state': 'stored', 'armour': 129.286865, 'max': 150.0, 'owned': True},
                                     'jason': {'state': 'stored', 'armour': 150.0, 'max': 150.0, 'owned': True}})

    def test_the_vest_in_another_saved_outfit_is_not_worn(self):
        b = save(character('lucia', other=[P.VEST['lucia']], **WORN), character('jason'), [vest_row('lucia')], [vest_row('jason')])
        self.assertEqual(states(b)['lucia']['state'], 'stored')

    def test_bare(self):
        # a vest in the wardrobe, one kept only in the locker (the engine counts it as owned, as before), and none
        b = save(character('lucia'), character('jason'), [vest_row('lucia')], [(P.VEST['jason'], LOCKER, False)])
        self.assertEqual(states(b), {'lucia': {'state': 'can_add', 'armour': 0.0, 'max': 0.0, 'owned': True},
                                     'jason': {'state': 'can_add', 'armour': 0.0, 'max': 0.0, 'owned': True}})
        b = save(character('lucia'), character('jason'), [(SHIRT['lucia'], J('slotid_wardrobe'), True)], [])
        self.assertEqual({k: v['state'] for k, v in states(b).items()}, {'lucia': 'no_vest', 'jason': 'no_vest'})
        self.assertEqual(states(b)['jason']['owned'], False)

    def test_states_no_save_has_shown_are_unknown(self):
        cases = {
            'equipped, not in the outfit': (character('lucia', **WORN), [vest_row('lucia', True)]),
            'in the outfit, not equipped': (character('lucia', outfit=[P.VEST['lucia']], **WORN), [vest_row('lucia')]),
            'worn with no armour record': (character('lucia', outfit=[P.VEST['lucia']]), [vest_row('lucia', True)]),
            'bare with the cache flag': (character('lucia', cached=True), [vest_row('lucia')]),
            'no record for the outfit it has on': (character('lucia', active=0x12345678, **WORN), [vest_row('lucia')]),
            'an EquippedFlags it can’t read': (character('lucia', **WORN), [(P.VEST['lucia'], P.VEST_SLOT, 1)]),
        }
        for what, (lucia, rows) in cases.items():
            with self.subTest(what):
                b = save(lucia, character('jason'), rows, [vest_row('jason')])
                got = states(b)
                self.assertEqual(got['lucia']['state'], 'unknown')
                self.assertEqual(got['jason']['state'], 'can_add')         # the other character is read on its own

    def test_an_inventory_it_cant_read(self):
        b = save(character('lucia', **WORN), character('jason'), [vest_row('lucia')], [vest_row('jason')])
        s = fl.Save(b)
        s.set_text(M.SEC_INV, synth.code_section(M.SEC_INV, {}))
        self.assertEqual({c['key']: (c['vest']['state'], c['vest']['owned']) for c in P.read(s.build())['characters']},
                         {'lucia': ('unknown', None), 'jason': ('unknown', None)})


class Apply(unittest.TestCase):
    def test_the_vest_edit_gives_the_vest_its_armour_and_leaves_it_off(self):
        b = save(character('lucia'), character('jason', armour=60.0, top=150.0, cached=True), [vest_row('lucia')], [vest_row('jason')])
        out, log = P.apply(b, {'lucia': {'vest': True}, 'jason': {'vest': True}})
        self.assertEqual(log, [{'what': 'world', 'label': 'Vest (Lucia)', 'from': 0.0, 'to': 150.0}])   # Jason's vest has armour already
        before, after = synth.sections(b), synth.sections(out)
        self.assertEqual(before[M.SEC_INV], after[M.SEC_INV])                     # EquippedFlags as it was
        self.assertEqual(before[P.CHAR], after[P.CHAR])
        old, new = (fl.payload(x[P.LOOKS], P.LOOKS)[P.K_OUTFITS] for x in (before, after))
        old[1][P.K_PARTS][1][P.K_ARMOUR] = old[1][P.K_PARTS][1][P.K_MAX] = 150.0
        old[1][P.K_CACHED] = True
        self.assertEqual(new, old)                                                # part 1 and the flag only: the outfit as it was
        self.assertIn(b'"$0x45b925e3":150.000000,"$0x9f8e2fa0":150.000000', after[P.LOOKS])
        self.assertEqual(states(out), {'lucia': {'state': 'stored', 'armour': 150.0, 'max': 150.0, 'owned': True},
                                       'jason': {'state': 'stored', 'armour': 60.0, 'max': 150.0, 'owned': True}})
        self.assertEqual(P.apply(out, {'lucia': {'vest': True}}), (out, []))        # the same edit again: nothing to do

    def test_nothing_to_do_for_a_vest_with_armour(self):
        b = save(character('lucia', outfit=[P.VEST['lucia']], **WORN), character('jason', armour=12.5, top=150.0, cached=True),
                 [vest_row('lucia', True)], [vest_row('jason')])
        self.assertEqual({k: v['state'] for k, v in states(b).items()}, {'lucia': 'worn', 'jason': 'stored'})
        self.assertEqual(P.apply(b, {'lucia': {'vest': True}, 'jason': {'vest': True}}), (b, []))

    def test_refusals_leave_the_save_alone(self):
        b = save(character('lucia'), character('jason', **WORN), [], [vest_row('jason', True)])   # Jason: equipped, not in the outfit
        for edit, code in (({'lucia': {'vest': True}}, 'no_vest'), ({'jason': {'vest': True}}, 'layout_changed')):
            with self.subTest(code), self.assertRaises(fl.FeatureError) as e:
                P.apply(b, edit)
            self.assertEqual(str(e.exception), code)


class Wear(unittest.TestCase):
    """'Wear the vest' puts the vest on in the save, so a can_add or stored vest reads 'worn'. It writes the two marks the
    game sets for a worn vest - the vest appended to the outfit's IncludedKits, and its wardrobe row's EquippedFlags true -
    and fills a bare vest's armour first. The marks here are compared byte for byte with a save the synth shapes the way the
    game writes a worn vest; the one thing a real worn save also holds and this does not is $0xcabbe057 (the resolved
    per-component render cache), which the synth leaves empty for worn and stored alike, so matching it here does not prove
    the game shows the armour without a wardrobe visit - that is the experimental part the owner must test on a PS5."""

    def test_the_vest_kit_is_the_exact_entry_a_worn_save_holds(self):
        # the KitName is the vest garment and the StateName is BASE; the bytes are what every game-written worn save holds
        self.assertEqual(P._vest_kit('lucia'), b'{"$0x65121749":{"$data":"0xaa9decef"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}')
        self.assertEqual(P._vest_kit('jason'), b'{"$0x65121749":{"$data":"0x63eebfa8"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}')
        self.assertEqual(J('garment_s01_armortorsomilitary_fr1_000_001'), P.VEST['lucia'])

    def test_can_wear_is_offered_only_when_the_vest_can_be_put_on(self):
        # stored and can_add with a wardrobe row can be worn; worn cannot (already on)
        b = save(character('lucia', armour=150.0, top=150.0, cached=True), character('jason'), [vest_row('lucia')], [vest_row('jason')])
        self.assertEqual({who: vest_of(b, who)['canWear'] for who in ('lucia', 'jason')}, {'lucia': True, 'jason': True})
        self.assertEqual({who: vest_of(b, who)['state'] for who in ('lucia', 'jason')}, {'lucia': 'stored', 'jason': 'can_add'})
        b = save(character('lucia', outfit=[P.VEST['lucia']], **WORN), character('jason'), [vest_row('lucia', True)], [vest_row('jason')])
        self.assertIs(vest_of(b, 'lucia')['canWear'], False)
        # a vest kept only in the locker is owned (can_add) but has no wardrobe row to equip
        b = save(character('lucia'), character('jason'), [(P.VEST['lucia'], LOCKER, False)], [vest_row('jason')])
        self.assertEqual((vest_of(b, 'lucia')['state'], vest_of(b, 'lucia')['owned'], vest_of(b, 'lucia')['canWear']), ('can_add', True, False))
        # no vest at all
        b = save(character('lucia'), character('jason'), [(SHIRT['lucia'], J('slotid_wardrobe'), True)], [])
        self.assertIs(vest_of(b, 'lucia')['canWear'], False)

    def test_wearing_a_stored_vest_matches_a_game_written_worn_save(self):
        # a stored vest and the same save with the vest worn differ only by the two marks; wearing writes exactly those
        stored = save(character('lucia', armour=150.0, top=150.0, cached=True), character('jason'), [vest_row('lucia')], [vest_row('jason')])
        worn = save(character('lucia', outfit=[P.VEST['lucia']], armour=150.0, top=150.0, cached=True), character('jason'),
                    [vest_row('lucia', True)], [vest_row('jason')])
        out, log = P.apply(stored, {'lucia': {'wearVest': True}})
        self.assertEqual(log, [{'what': 'world', 'label': 'Wear the vest (Lucia)', 'from': 'stored', 'to': 'worn'}])
        got, ref = synth.sections(out), synth.sections(worn)
        self.assertEqual(got[P.LOOKS], ref[P.LOOKS])          # the vest appended to the outfit, byte for byte
        self.assertEqual(got[M.SEC_INV], ref[M.SEC_INV])      # EquippedFlags true on the vest's wardrobe row
        self.assertEqual(got[P.CHAR], ref[P.CHAR])
        self.assertEqual(states(out)['lucia'], {'state': 'worn', 'armour': 150.0, 'max': 150.0, 'owned': True})
        self.assertEqual(P.apply(out, {'lucia': {'wearVest': True}}), (out, []))     # the same edit again: nothing to do

    def test_wearing_a_bare_vest_fills_its_armour_and_puts_it_on(self):
        base = save(character('lucia'), character('jason'), [vest_row('lucia')], [vest_row('jason')])
        out, log = P.apply(base, {'lucia': {'wearVest': True}})
        self.assertEqual(log, [{'what': 'world', 'label': 'Vest (Lucia)', 'from': 0.0, 'to': 150.0},
                               {'what': 'world', 'label': 'Wear the vest (Lucia)', 'from': 'can_add', 'to': 'worn'}])
        self.assertEqual(states(out)['lucia'], {'state': 'worn', 'armour': 150.0, 'max': 150.0, 'owned': True})
        worn = save(character('lucia', outfit=[P.VEST['lucia']], **WORN), character('jason'), [vest_row('lucia', True)], [vest_row('jason')])
        self.assertEqual(synth.sections(out)[P.LOOKS], synth.sections(worn)[P.LOOKS])   # armour filled and the vest put on
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(worn)[M.SEC_INV])

    def test_wearing_both_characters_at_once(self):
        base = save(character('lucia'), character('jason', armour=150.0, top=150.0, cached=True), [vest_row('lucia')], [vest_row('jason')])
        out, _ = P.apply(base, {'lucia': {'wearVest': True}, 'jason': {'wearVest': True}})
        self.assertEqual({k: v['state'] for k, v in states(out).items()}, {'lucia': 'worn', 'jason': 'worn'})

    def test_wear_refuses_a_vest_it_cannot_put_on(self):
        # no vest at all, and a vest kept only in the locker (owned but no wardrobe row): both refused, save untouched
        for rows in ([(SHIRT['lucia'], J('slotid_wardrobe'), True)], [(P.VEST['lucia'], LOCKER, False)]):
            b = save(character('lucia'), character('jason'), rows, [vest_row('jason')])
            with self.subTest(rows=rows[0][1]), self.assertRaises(fl.FeatureError) as e:
                P.apply(b, {'lucia': {'wearVest': True}})
            self.assertEqual(str(e.exception), 'no_vest')

    def test_wearing_a_worn_vest_does_nothing(self):
        b = save(character('lucia', outfit=[P.VEST['lucia']], **WORN), character('jason'), [vest_row('lucia', True)], [vest_row('jason')])
        self.assertEqual(P.apply(b, {'lucia': {'wearVest': True}}), (b, []))


if __name__ == '__main__':
    unittest.main()
