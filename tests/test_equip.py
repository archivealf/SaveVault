"""Equip by hash (engine/equip.py), on the vest test's small synthetic save (nothing here comes from a real save): hash
parsing and resolution (0xD63D6549 is Jason's gloves: the slot hash is joaat('slotid_wardrobe_gloves')), compatibility,
the unverified-slot refusal, equip / unequip / replacing a conflicting component, idempotence, and that nothing else in
the two sections changes."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest
from unittest import mock

import synth
import equip as E
import featurelib as fl
import money as M
import player as P
import test_vest_state as V

J = M.joaat
GLOVES, GLOVE_SLOT = 0xd63d6549, J('slotid_wardrobe_gloves')
LUCIA_GLOVES = 0x51a1206f
# a Jason clothing slot where every garment seen worn is BASE. lower_layer_02 was used until 1.47.0, when Jason's PS5-
# tested Bird in the Hand brought its tactical pants (9e2ff786) at another state, so BASE there would now be a guess.
LEG_SLOT = next(sl for sl in sorted({int(e['s'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and e['c'] == 'J'})
                if set(E.STATES_SEEN.get(sl, {})) == {'%08x' % E.BASE}
                and sum(1 for e in E.items.ITEMS.values() if e['k'] == 'clothing' and e['c'] == 'J' and int(e['s'], 16) == sl) >= 2)
LEGS = [e for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == LEG_SLOT and e['c'] == 'J'][:2]
LEG_A, LEG_B = (int(e['id'], 16) for e in LEGS)


def make(jason_rows, jason_outfit=(), lucia_rows=()):
    return V.save(V.character('lucia'), V.character('jason', outfit=jason_outfit), list(lucia_rows), list(jason_rows))


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


def parts(b):
    s = fl.Save(b)
    return s.text(P.LOOKS), s.text(M.SEC_INV)


class Resolve(unittest.TestCase):
    def test_hash_parsing(self):
        for x in ('0xD63D6549', 'd63d6549', ' 0xd63d6549 ', GLOVES):
            self.assertEqual(E.parse_hash(x), GLOVES)
        for bad in ('', '0x', 'xyz', '0x1FFFFFFFF', 0, -1, 1 << 32, None, True, 1.5, '0xd63d65490'):
            self.assertEqual(code(lambda: E.parse_hash(bad)), 'bad_hash', bad)

    def test_the_gloves(self):
        r = E.resolve(GLOVES)
        self.assertTrue(r['known'])
        self.assertEqual((r['slot'], r['slotName'], r['who'], r['cat']), ('f5da1b9e', 'slotid_wardrobe_gloves', ['jason'], 'bags'))
        self.assertIn('edited', r['tags'])                      # only seen in edited saves: no game-written save shows it
        self.assertEqual(r['name'], 'garment_s01_glovessports_mr1_001_002')   # joaat(name) == the hash
        self.assertEqual(E.resolve(LUCIA_GLOVES)['name'], 'garment_s01_glovessports_fr1_001_001')
        self.assertFalse(r['verified'])
        self.assertEqual(E.resolve(LUCIA_GLOVES)['who'], ['lucia'])

    def test_unknown_and_vest(self):
        self.assertFalse(E.resolve(0x12345678)['known'])
        v = E.resolve(P.VEST['jason'])
        self.assertTrue(v['verified'] and v['who'] == ['jason'])


class Inspect(unittest.TestCase):
    def test_status(self):
        b = make([(GLOVES, GLOVE_SLOT, False)])
        r = E.inspect(b, 'jason', '0xD63D6549')
        self.assertEqual((r['owned'], r['status'], r['compatible']), (True, 'owned', True))
        self.assertEqual(E.inspect(b, 'lucia', GLOVES)['compatible'], False)
        self.assertEqual(E.inspect(make([]), 'jason', GLOVES)['status'], 'not_owned')
        half = make([(GLOVES, GLOVE_SLOT, False)], jason_outfit=(GLOVES,))       # in the kits, row not flagged: one mark
        self.assertEqual(E.inspect(half, 'jason', GLOVES)['status'], 'half')
        # flagged with no kit: what a game-written save does for a slot it keeps elsewhere (Lucia's hat and glasses,
        # in $0xcabbe057): worn, and equip refuses the slot
        elsewhere = E.inspect(make([(GLOVES, GLOVE_SLOT, True)]), 'jason', GLOVES)
        self.assertEqual((elsewhere['status'], elsewhere['keptElsewhere']), ('worn', True))

    def test_a_save_it_cant_read(self):
        s = fl.Save(make([]))
        s.set_text(M.SEC_INV, synth.code_section(M.SEC_INV, {}))
        self.assertEqual(code(lambda: E.inspect(s.build(), 'jason', GLOVES)), 'equip_layout')


class HidesOutfit(unittest.TestCase):
    def test_a_piece_that_hid_an_outfit_on_a_ps5_is_never_equipped(self):
        """Jason's sports gloves hid a saved outfit, and didn't show when worn this way, on marczukmichal's PS5 (#104):
        refused even acknowledged; taking them off stays possible."""
        b = make([(GLOVES, GLOVE_SLOT, False)])
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})), 'hides_outfit')
        on = make([(GLOVES, GLOVE_SLOT, True)], jason_outfit=(GLOVES,))
        off, log = E.apply(on, {'jason': {'unequip': [GLOVES]}})
        self.assertEqual(E.inspect(off, 'jason', GLOVES)['status'], 'owned')
        self.assertEqual(set(E.HIDES), {'jason', 'lucia'})


class Apply(unittest.TestCase):
    """The mechanics, with Jason's sports gloves standing in for any catalogue garment at an unverified slot (the only
    gloves he has in the catalogue): HIDES is emptied for these tests, HidesOutfit checks the refusal itself."""
    ROWS = [(GLOVES, GLOVE_SLOT, False), (LEG_A, LEG_SLOT, True), (LEG_B, LEG_SLOT, False)]

    def setUp(self):
        patcher = mock.patch.object(E, 'HIDES', {'jason': {}, 'lucia': {}})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_unverified_slot_is_refused_by_default(self):
        b = make(self.ROWS)
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES]}})), 'unverified_slot')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': False}})), 'unverified_slot')

    def test_refusals(self):
        b = make(self.ROWS)
        ack = {'acknowledgeUnverified': True}
        self.assertEqual(code(lambda: E.apply(b, {'lucia': {'equip': [GLOVES], **ack}})), 'not_compatible')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [0x12345678], **ack}})), 'unknown_item')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': ['zz'], **ack}})), 'bad_hash')
        self.assertEqual(code(lambda: E.apply(make([]), {'jason': {'equip': [GLOVES], **ack}})), 'not_owned')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES], 'unequip': [GLOVES], **ack}})), 'bad_request')
        self.assertEqual(code(lambda: E.apply(b, {'bob': {}})), 'bad_request')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': GLOVES}})), 'bad_request')

    def test_equip_gloves_writes_both_marks_and_nothing_else(self):
        b = make(self.ROWS)
        out, log = E.apply(b, {'jason': {'equip': ['0xD63D6549'], 'acknowledgeUnverified': True}})
        self.assertEqual(len(log), 1)
        self.assertFalse(log[0]['verified'])
        r = E.inspect(out, 'jason', GLOVES)
        self.assertEqual((r['status'], r['equipped'], r['inOutfit']), ('worn', True, True))
        lt0, it0 = parts(b)
        lt, it = parts(out)
        # the other sections are byte for byte
        s0, s1 = fl.Save(b), fl.Save(out)
        self.assertEqual(s0.text(P.CHAR), s1.text(P.CHAR))
        # only EquippedFlags of the gloves row changed in the inventory
        a, z = json.loads(it0), json.loads(it)
        fa, fz = E._flags(a)['jason'], E._flags(z)['jason']
        self.assertEqual([(i, s) for i, s, _ in fa], [(i, s) for i, s, _ in fz])
        self.assertEqual([i for (i, s, f), (_, _, f2) in zip(fa, fz) if f != f2], [GLOVES])
        # Lucia's data and the top (other slot) untouched
        self.assertEqual(E._flags(a)['lucia'], E._flags(z)['lucia'])
        self.assertTrue(fz[1][2])
        # the kit was appended in the active outfit with the BASE state
        ka, kz = E._kitsjson(json.loads(lt0)), E._kitsjson(json.loads(lt))
        self.assertEqual(kz['jason'], ka['jason'] + [(GLOVES, '0x%08x' % E.BASE)])
        self.assertEqual(kz['lucia'], ka['lucia'])
        # same edit again: nothing changes
        again, log2 = E.apply(out, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})
        self.assertEqual((again, log2), (out, []))

    def test_equip_replaces_a_conflicting_component(self):
        b = make(self.ROWS, jason_outfit=(LEG_A,))
        self.assertEqual(E.inspect(b, 'jason', LEG_B)['conflicts'], {'rows': ['%08x' % LEG_A], 'kits': ['%08x' % LEG_A]})
        out, log = E.apply(b, {'jason': {'equip': [LEG_B], 'acknowledgeUnverified': True}})
        self.assertEqual(log[0]['replaced'], ['%08x' % LEG_A])
        self.assertEqual(E.inspect(out, 'jason', LEG_B)['status'], 'worn')
        self.assertEqual(E.inspect(out, 'jason', LEG_A)['status'], 'owned')
        kits = [k for k, _ in E._kitsjson(json.loads(parts(out)[0]))['jason']]
        self.assertEqual(kits, [V.SHIRT['jason'], LEG_B])

    def test_costume_kits_are_never_removed(self):
        b = make(self.ROWS, jason_outfit=(0x0badf00d,))               # a kit the catalogue doesn't know
        out, _ = E.apply(b, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})
        kits = [k for k, _ in E._kitsjson(json.loads(parts(out)[0]))['jason']]
        self.assertEqual(kits, [V.SHIRT['jason'], 0x0badf00d, GLOVES])

    def test_unequip_and_round_trip(self):
        b = make(self.ROWS)
        on, _ = E.apply(b, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})
        off, log = E.apply(on, {'jason': {'unequip': [GLOVES]}})
        self.assertEqual(log[0]['to'], 'off')
        self.assertEqual(parts(off), parts(b))                         # undo is exact: both sections byte for byte
        self.assertEqual(E.apply(b, {'jason': {'unequip': [GLOVES]}}), (b, []))

    def test_the_verified_vest_is_players_wear_the_vest(self):
        rows = [(P.VEST['jason'], P.VEST_SLOT, False)]
        b = V.save(V.character('lucia'), V.character('jason', **V.WORN), [], rows)
        out, log = E.apply(b, {'jason': {'equip': [P.VEST['jason']]}})
        self.assertEqual(V.vest_of(out, 'jason')['state'], 'worn')
        self.assertEqual(out, P.apply(b, {'jason': {'wearVest': True}})[0])         # byte for byte what player.py writes
        self.assertEqual(E.apply(out, {'jason': {'equip': [P.VEST['jason']]}}), (out, []))

    def test_a_bare_vest_gets_its_armour_record(self):
        rows = [(P.VEST['jason'], P.VEST_SLOT, False)]
        b = V.save(V.character('lucia'), V.character('jason'), [], rows)           # no armour record yet
        out, _ = E.apply(b, {'jason': {'equip': [P.VEST['jason']]}})
        self.assertEqual(V.vest_of(out, 'jason')['state'], 'worn')                 # not "worn with no armour record" (unknown)
        self.assertEqual(V.vest_of(out, 'jason')['armour'], 150.0)

    def test_a_locker_copy_is_not_a_wardrobe_row(self):
        b = V.save(V.character('lucia'), V.character('jason', **V.WORN), [], [(P.VEST['jason'], V.LOCKER, False)])
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [P.VEST['jason']]}})), 'no_wardrobe_row')
        # a catalogue item owned at another slot only: no row to flag, so nothing is written
        odd = make([(GLOVES, J('slotid_locker_armor_01'), False)])
        self.assertFalse(E.inspect(odd, 'jason', GLOVES)['wearable'])
        self.assertEqual(code(lambda: E.apply(odd, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})), 'no_wardrobe_row')
        self.assertEqual(code(lambda: E.apply(make([(P.VEST['jason'], P.VEST_SLOT, True)]), {'jason': {'unequip': [P.VEST['jason']]}})), 'unverified_slot')

    def test_through_the_save_pipeline(self):
        import savedit
        b = make(self.ROWS)
        out, log = savedit.apply(b, {'equip': {'jason': {'equip': ['0xD63D6549'], 'acknowledgeUnverified': True}}})
        self.assertEqual(E.inspect(out, 'jason', GLOVES)['status'], 'worn')
        self.assertEqual(log[0]['what'], 'equip')
        self.assertEqual(code(lambda: savedit.apply(b, {'equip': {'jason': {'equip': [GLOVES]}}})), 'unverified_slot')

    def test_add_if_missing_adds_the_catalogue_item_then_wears_it(self):
        import test_outfits as T                                   # a full inventory: the Wardrobe's add path needs one
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        self.assertEqual(E.inspect(b, 'jason', GLOVES)['status'], 'not_owned')
        out, log = E.apply(b, {'jason': {'equip': [GLOVES], 'addIfMissing': True, 'acknowledgeUnverified': True}})
        self.assertEqual([x['what'] for x in log], ['items', 'equip'])
        self.assertEqual(E.inspect(out, 'jason', GLOVES)['status'], 'worn')
        self.assertEqual(E.inspect(out, 'lucia', LUCIA_GLOVES)['status'], 'not_owned')     # the other character untouched
        self.assertEqual(E.apply(out, {'jason': {'equip': [GLOVES], 'addIfMissing': True, 'acknowledgeUnverified': True}}), (out, []))

    def test_state_name_comes_from_evidence(self):
        shoe_slot = J('slotid_wardrobe_footwear_02')
        shoe = next(int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == shoe_slot and e['c'] == 'J')
        self.assertIn('1e2f0834', E.STATES_SEEN[shoe_slot])                      # shoes are worn in another state than BASE
        b = make([(shoe, shoe_slot, False)])
        self.assertIsNone(E.inspect(b, 'jason', shoe)['state'])
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [shoe], 'acknowledgeUnverified': True}})), 'unknown_state')
        # the gloves: the bundled Jumpsuit outfits (game-written) wear chemical gloves in BASE, so BASE on evidence
        self.assertEqual(E.STATES_SEEN[GLOVE_SLOT], {'44e21c90': 2})
        g = E.inspect(make(self.ROWS), 'jason', GLOVES)
        self.assertEqual(g['state'], '%08x' % E.BASE)
        self.assertIn('every garment seen', g['stateWhy'])
        # a slot nobody has seen worn: BASE, and the page says it is a guess
        lone = J('slotid_wardrobe_upper_layer_07')
        item = next(int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == lone)
        self.assertNotIn(lone, E.STATES_SEEN)
        self.assertIn('guess', E.inspect(make([(item, lone, False)]), 'jason', item)['stateWhy'])
        # the garment's own state when another of the character's outfits holds it (here the other saved outfit)
        b = V.save(V.character('lucia'), V.character('jason', other=[shoe]), [], [(shoe, shoe_slot, False)])
        t = fl.Save(b).text(P.LOOKS).replace(b'"0x%08x"},"$0x3eaddcd7":{"$data":"0x%08x"' % (shoe, E.BASE),
                                              b'"0x%08x"},"$0x3eaddcd7":{"$data":"0x1e2f0834"' % shoe)
        s2 = fl.Save(b)
        s2.set_text(P.LOOKS, t)
        b = s2.build()
        self.assertEqual(E.inspect(b, 'jason', shoe)['state'], '1e2f0834')
        out, _ = E.apply(b, {'jason': {'equip': [shoe], 'acknowledgeUnverified': True}})
        self.assertIn((shoe, '0x1e2f0834'), E._kitsjson(json.loads(parts(out)[0]))['jason'])

    def test_a_kit_the_catalogue_lacks_is_replaced_by_its_wardrobe_rows_slot(self):
        hat_slot = J('slotid_wardrobe_headwear_02')
        odd = 0x0badf00d                                                         # not in the catalogue, but its row says gloves
        b = make(self.ROWS + [(odd, GLOVE_SLOT, True)], jason_outfit=(odd,))
        self.assertEqual(E.inspect(b, 'jason', GLOVES)['conflicts']['kits'], ['%08x' % odd])
        out, log = E.apply(b, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})
        self.assertEqual(log[0]['replaced'], ['%08x' % odd])
        self.assertNotIn(odd, [k for k, _ in E._kitsjson(json.loads(parts(out)[0]))['jason']])
        self.assertNotEqual(hat_slot, GLOVE_SLOT)

    def test_preview_writes_nothing_and_matches_apply(self):
        b = make(self.ROWS)
        edit = {'jason': {'equip': ['d63d6549'], 'acknowledgeUnverified': True}}
        before = bytes(b)
        self.assertEqual(E.preview(b, edit), E.apply(b, edit)[1])
        self.assertEqual(b, before)
        self.assertEqual(code(lambda: E.preview(b, {'jason': {'equip': ['d63d6549']}})), 'unverified_slot')

    def test_a_slot_the_game_keeps_elsewhere_is_refused(self):
        hat_slot = J('slotid_wardrobe_headwear_02')
        hats = [int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == hat_slot and 'J' in e['c']][:2]
        b = make([(hats[0], hat_slot, True), (hats[1], hat_slot, False), (GLOVES, GLOVE_SLOT, False)])   # hat 0 worn, not in the kits
        ack = {'acknowledgeUnverified': True}
        for edit in ({'equip': [hats[1]]}, {'equip': [hats[0]]}, {'unequip': [hats[0]]}):
            with self.subTest(edit=edit):
                self.assertEqual(code(lambda: E.apply(b, {'jason': {**edit, **ack}})), 'kept_elsewhere')
        out, _ = E.apply(b, {'jason': {'equip': [GLOVES], **ack}})                 # another slot is fine
        self.assertEqual(E.inspect(out, 'jason', GLOVES)['status'], 'worn')

    def test_a_slot_the_game_keeps_elsewhere_can_be_taken_off(self):
        hat_slot = J('slotid_wardrobe_headwear_02')
        hats = [int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == hat_slot and 'J' in e['c']][:2]
        b = make([(hats[0], hat_slot, True), (hats[1], hat_slot, False), (GLOVES, GLOVE_SLOT, False)])   # hat 0 worn, not in the kits
        out, log = E.apply(b, {'jason': {'unequip': [hats[0]], 'takeOffKept': True}})   # the Outfit editor's "Take off"
        self.assertFalse(E.inspect(out, 'jason', hats[0])['equipped'])
        self.assertEqual(log[0]['hash'], '%08x' % hats[0])
        # the flag only lets an unequip through: equipping the same row is still refused
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [hats[0]], 'takeOffKept': True}})), 'kept_elsewhere')

    def test_take_off_writes_only_that_rows_flag(self):
        hat_slot = J('slotid_wardrobe_headwear_02')
        hats = [int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == hat_slot and 'J' in e['c']][:2]
        b = make([(hats[0], hat_slot, True), (hats[1], hat_slot, False), (GLOVES, GLOVE_SLOT, True)], jason_outfit=(GLOVES,))
        out, log = E.apply(b, {'jason': {'unequip': [hats[0]], 'takeOffKept': True}})
        (l0, i0), (l1, i1) = parts(b), parts(out)
        self.assertEqual(l0, l1)                                            # PlayerAppearance (and $0xcabbe057) untouched
        self.assertEqual(E._flags(json.loads(i1))['jason'], [(hats[0], hat_slot, False), (hats[1], hat_slot, False), (GLOVES, GLOVE_SLOT, True)])
        self.assertEqual(E._flags(json.loads(i0))['lucia'], E._flags(json.loads(i1))['lucia'])
        nth, _ = E._wardrobes(i0)['jason']
        self.assertEqual(i1, E.je.put(i0, E._items_path(nth, 0), b'false'))   # the inventory: that one flag, nothing else
        self.assertEqual([x['savedOutfit'] for x in log], [False])
        self.assertEqual(E.apply(out, {'jason': {'unequip': [hats[0]], 'takeOffKept': True}})[0], out)    # again: nothing

    def test_take_off_is_only_for_the_also_worn_item_itself(self):
        hat_slot = J('slotid_wardrobe_headwear_02')
        hats = [int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == hat_slot and 'J' in e['c']][:3]
        # hat 0 worn and kept elsewhere; hat 1 in the outfit's kits, hat 2 owned and not worn: the slot is kept elsewhere
        b = make([(hats[0], hat_slot, True), (hats[1], hat_slot, True), (hats[2], hat_slot, False)], jason_outfit=(hats[1],))
        self.assertTrue(E.inspect(b, 'jason', hats[1])['keptElsewhere'])
        for h in (hats[1], hats[2]):
            with self.subTest(item=h):
                self.assertEqual(code(lambda: E.apply(b, {'jason': {'unequip': [h], 'takeOffKept': True}})), 'kept_elsewhere')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [hats[2]], 'takeOffKept': True, 'acknowledgeUnverified': True}})), 'kept_elsewhere')
        out, _ = E.apply(b, {'jason': {'unequip': [hats[0]], 'takeOffKept': True}})
        self.assertEqual(parts(out)[0], parts(b)[0])                        # the outfit's kits (hat 1 among them) untouched

    def test_take_off_flag_must_be_a_bool_and_never_takes_the_vest_off(self):
        hat_slot = J('slotid_wardrobe_headwear_02')
        hat = next(int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == hat_slot and 'J' in e['c'])
        b = make([(hat, hat_slot, True), V.vest_row('jason', equipped=True)])
        for bad in ('yes', 1, None, []):
            with self.subTest(flag=bad):
                self.assertEqual(code(lambda: E.apply(b, {'jason': {'unequip': [hat], 'takeOffKept': bad}})), 'bad_request')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'unequip': [P.VEST['jason']], 'takeOffKept': True}})), 'unverified_slot')

    def test_two_items_at_one_slot_are_refused(self):
        b = make(self.ROWS)
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [LEG_A, LEG_B], 'acknowledgeUnverified': True}})), 'same_slot')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES, GLOVES], 'acknowledgeUnverified': True}})), 'bad_request')

    def test_a_saved_outfit_slot_worn_directly_is_refused(self):
        b = make(self.ROWS)
        s = fl.Save(b)
        s.set_text(P.LOOKS, s.text(P.LOOKS).replace(b'0x%08x' % V.OUTFIT, b'0x563e915a'))   # Jason wears outfit slot 563e915a
        bad = s.build()
        self.assertEqual(code(lambda: E.inspect(bad, 'jason', GLOVES)), 'equip_layout')
        self.assertEqual(code(lambda: E.apply(bad, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})), 'equip_layout')

    def test_the_other_characters_missing_outfit_is_a_refusal_not_a_crash(self):
        b = V.save(V.character('lucia', active=0x12345678), V.character('jason'), [], list(self.ROWS))
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})), 'equip_layout')

    def test_state_evidence_is_the_save_before_the_patch(self):
        """An outfit-editor slot written with an unverified state in the same patch is not evidence for equip."""
        import savedit
        import test_outfits as T
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN, jason_owned=['d63d6549'])
        odd = 'cb0c56d7'
        patch = {'outfitEditor': {'jason': {'slots': {'563e915a': {'kits': [['d63d6549', odd]], 'label': 'cbe62f7c'}},
                                            'acknowledgeUnverified': True}},
                 'equip': {'jason': {'equip': ['d63d6549'], 'acknowledgeUnverified': True}}}
        out, log = savedit.apply(b, patch)
        worn = dict(E._kitsjson(json.loads(fl.Save(out).text(P.LOOKS)))['jason'])
        self.assertEqual(worn[GLOVES], '0x%08x' % E.BASE)                             # the GET preview's state, not cb0c56d7
        self.assertEqual(E.inspect(b, 'jason', GLOVES)['state'], '%08x' % E.BASE)

    def test_no_active_outfit_record_is_refused(self):
        b = V.save(V.character('lucia'), V.character('jason', active=0x12345678), [], list(self.ROWS))
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES], 'acknowledgeUnverified': True}})), 'equip_layout')


if __name__ == '__main__':
    unittest.main()
