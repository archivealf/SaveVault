"""The Custom Outfit Editor (engine/outfiteditor.py) on the saved-outfits test's synthetic save (nothing from a real save):
reading the 11 slots and the outfit being worn, setting / clearing / duplicating a slot, the evidence rules (garments,
states, labels, the flag) and their refusals, export and import, missing catalogue garments added first, the same edit
again changing nothing, and only the edited records changing."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import money as M
import outfiteditor as X
import outfitdata as D
import outfits as O
import savedit
import test_outfits as T

GLOVES_J, GLOVES_L = 0xd63d6549, 0x51a1206f
SHADES_J = 0x020ebcbf                                             # a catalogue glasses item of Jason's (tag game)
TEES_J = ('fbb41b17', 'f8511dd0')                                 # two of Jason's T-shirts: one wardrobe slot (025dd593)
BASE = 0x44e21c90
EMPTY_J = 0x563e915a                                              # an outfit slot (empty in the fixture)
SPARE = 0x6d89bedc                                                # another one
WORN = 0x9d26590d                                                 # the game slot the characters wear (ActiveOutfitSlot)
LABEL_TITLE = next(h for h in X.gamelabels.OWNER_LABELS if h not in X.BUNDLED_LABELS)   # a game title no outfit uses


def code(fn):
    try:
        fn()
    except savedit.SaveError as e:                                         # FeatureError is one
        return str(e)
    return None


def chars(b):
    return {c['key']: c for c in X.read(b)['characters']}


def slot_of(b, who, slot):
    return next(s for s in chars(b)[who]['slots'] if s['slot'] == '%08x' % slot)


def bundled(who, name):
    return next(o for o in D.OUTFITS if o['who'] == who and o['name'] == name)


def wearing(kits):
    """An appearance where Jason wears `kits` (in the game slot ActiveOutfitSlot names)."""
    return T.appearance(jason={WORN: (kits, 0, 0)})


class Read(unittest.TestCase):
    def test_slots_and_current(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN, app=None)
        c = chars(b)
        self.assertEqual([s['slot'] for s in c['lucia']['slots']], ['%08x' % s for s in O.SLOTS if s in O.OUTFIT_SLOTS])
        own = next(s for s in c['lucia']['slots'] if s['slot'] == 'e251a9c6')
        self.assertEqual((own['empty'], own['label'], own['labelName'], len(own['kits'])), (False, 'cbe62f7c', 'Outfit', 2))
        self.assertTrue(all(k['owned'] for k in own['kits']))
        self.assertTrue(all(s['empty'] for s in c['jason']['slots']))
        self.assertEqual(c['jason']['current']['slot'], '%08x' % WORN)
        self.assertIn({'hash': 'cbe62f7c', 'name': 'Outfit'}, c['jason']['labels'])
        self.assertIsNone(c['jason']['problem'])

    def test_a_layout_it_cant_edit_says_why(self):
        bad = T.save(app=T.appearance(lucia={0x1116fccb: ([(1, 2)], T.OUTFIT, 0)}))     # a game slot named
        c = chars(bad)['lucia']
        self.assertEqual(c['problem'], 'outfits_layout')
        self.assertIn('game slot 1116fccb is named', c['problemDetail'])
        self.assertEqual(code(lambda: X.apply(bad, {'jason': {'slots': {'%08x' % EMPTY_J: None}}})), 'outfits_layout')


class TakeOff(unittest.TestCase):
    """'takeOff' (pull request #114): the also-worn items equip.py takes off with takeOffKept, and only those."""
    def test_the_also_worn_items_and_what_take_off_writes(self):
        import equip as E
        hat = next(int(e['id'], 16) for e in E.items.ITEMS.values() if e['k'] == 'clothing' and e['s'] == '%08x' % M.joaat('slotid_wardrobe_headwear_02') and 'J' in e['c'])
        b = T.save(jason_owned=['%08x' % hat, '%08x' % SHADES_J, TEES_J[0]], app=wearing([(int(TEES_J[0], 16), BASE)]))
        s = fl.Save(b)
        it = s.text(M.SEC_INV)
        nth, rows = E._wardrobes(it)['jason']
        for i in range(len(rows)):                                  # all three worn: the hat and the shades kept elsewhere
            it = E.je.put(it, E._items_path(nth, i), b'true')
        s.set_text(M.SEC_INV, it)
        b = s.build()
        cur = chars(b)['jason']['current']
        self.assertEqual(sorted(cur['wornElsewhere']), sorted(['%08x' % hat, '%08x' % SHADES_J]))
        self.assertEqual(sorted(cur['takeOff']), sorted(cur['wornElsewhere']))
        self.assertEqual(chars(b)['lucia']['current']['takeOff'], [])
        out, log = E.apply(b, {'jason': {'unequip': cur['takeOff'], 'takeOffKept': True}})
        self.assertEqual(len(log), 2)
        self.assertEqual(chars(out)['jason']['current']['wornElsewhere'], [])
        self.assertEqual(fl.Save(out).text(O.SEC), fl.Save(b).text(O.SEC))     # no outfit record changes
        self.assertEqual([f for _, _, f in E._wardrobes(fl.Save(out).text(M.SEC_INV))['jason'][1]], [False, False, True])


class Apply(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def set_(self, b, who, slot, target, ack=False):
        return X.apply(b, {who: {'slots': {'%08x' % slot: target}, 'acknowledgeUnverified': ack}})

    def test_sixty_garments_fit_one_outfit(self):
        """MAX_KITS (pull request #115): 60 garments the game wrote into one of Jason's game slots go into an outfit
        slot; 61 are too_many_kits (in the refusal cases)."""
        game = next(sl for sl in O.SLOTS if sl not in O.OUTFIT_SLOTS and sl != WORN)
        kits = [(0x1000 + i, BASE) for i in range(X.MAX_KITS)]
        b = T.save(app=T.appearance(jason={game: (kits, 0, 0)}))
        out, log = self.set_(b, 'jason', EMPTY_J, {'kits': [['%08x' % g, '%08x' % s] for g, s in kits], 'label': X._hex(X.GENERIC)})
        self.assertEqual(X.MAX_KITS, 60)
        self.assertEqual(len(slot_of(out, 'jason', EMPTY_J)['kits']), 60)
        self.assertEqual(log[-1]['garments'], 60)

    def test_create_from_the_outfit_being_worn_plus_shades(self):
        b = T.save(app=wearing([(0x5de8bb60, BASE)]))              # Jason wears the bundled Nudist garment (seen, BASE)
        cur = chars(b)['jason']['current']
        target = {'kits': [[k['id'], k['state']] for k in cur['kits']] + [['%08x' % SHADES_J, '44e21c90']], 'label': X._hex(X.GENERIC)}
        out, log = self.set_(b, 'jason', EMPTY_J, target)
        s = slot_of(out, 'jason', EMPTY_J)
        self.assertEqual([k['id'] for k in s['kits']], ['5de8bb60', '%08x' % SHADES_J])
        self.assertTrue(next(k for k in s['kits'] if k['id'] == '%08x' % SHADES_J)['owned'])   # the shades went into his wardrobe
        self.assertEqual([x['what'] for x in log], ['items', 'outfits'])
        self.assertEqual(self.set_(out, 'jason', EMPTY_J, target), (out, []))              # the same edit again: nothing

    def test_only_the_edited_record_changes(self):
        o = bundled('jason', 'Diver')
        target = {'kits': o['kits'], 'label': o['label'], 'flag': o['flag']}
        out, _ = self.set_(self.b, 'jason', EMPTY_J, target)
        t0, t1 = fl.Save(self.b).text(O.SEC), fl.Save(out).text(O.SEC)
        a, z = O._layout(t0)['jason'][EMPTY_J]
        rec = O.record_text(EMPTY_J, [(int(g, 16), int(s, 16)) for g, s in o['kits']], int(o['label'], 16), o['flag'])
        self.assertEqual(t1, t0[:a] + rec + t0[z:])                                           # byte for byte, one record
        for sec in (M.SEC_STAT,):
            self.assertEqual(fl.Save(self.b).text(sec), fl.Save(out).text(sec))

    def test_clear_duplicate_and_naked(self):
        own = slot_of(self.b, 'lucia', 0xe251a9c6)
        dup = {'kits': [[k['id'], k['state']] for k in own['kits']], 'label': own['label'], 'flag': own['flag']}
        out, log = self.set_(self.b, 'lucia', SPARE, dup)                                   # duplicate into another slot
        self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], [k['id'] for k in own['kits']])
        out2, _ = self.set_(out, 'lucia', 0xe251a9c6, None)                                 # clear the original
        self.assertTrue(slot_of(out2, 'lucia', 0xe251a9c6)['empty'])
        naked, _ = self.set_(self.b, 'jason', EMPTY_J, {'kits': [], 'label': 'cbe62f7c'})   # a named naked outfit
        s = slot_of(naked, 'jason', EMPTY_J)
        self.assertEqual((s['empty'], s['label']), (False, 'cbe62f7c'))
        self.assertEqual(self.set_(self.b, 'jason', EMPTY_J, None), (self.b, []))         # clearing an empty slot: nothing

    def test_evidence_rules(self):
        lucia_top = next(e['id'] for e in X.items.ITEMS.values() if e['l'] == 4 and e['c'] == 'L')
        cases = {
            'not_compatible': ('jason', {'kits': [[lucia_top, '44e21c90']], 'label': 'cbe62f7c'}),
            'unverified_garment': ('jason', {'kits': [['0badf00d', '44e21c90']], 'label': 'cbe62f7c'}),
            'bad_state': ('jason', {'kits': [['5de8bb60', '12345678']], 'label': 'cbe62f7c'}),
            'unknown_state': ('jason', {'kits': [['5de8bb60', 'cf0f312f']], 'label': 'cbe62f7c'}),     # a known word, not on it
            'bad_label': ('jason', {'kits': [['5de8bb60', '44e21c90']], 'label': '12345678'}),
            'unknown_label': ('jason', {'kits': [['5de8bb60', '44e21c90']], 'label': '%08x' % LABEL_TITLE}),
            'unverified_flag': ('jason', {'kits': [['5de8bb60', '44e21c90']], 'label': 'cbe62f7c', 'flag': 1}),
            'hides_outfit': ('jason', {'kits': [['%08x' % GLOVES_J, '44e21c90']], 'label': 'cbe62f7c'}),
            'slot_clash': ('jason', {'kits': [[TEES_J[0], 'cf0f312f'], [TEES_J[1], '7374b376']], 'label': 'cbe62f7c'}),
            'unnamed_outfit': ('jason', {'kits': [['5de8bb60', '44e21c90']], 'label': '0'}),
            'too_many_kits': ('jason', {'kits': [['%08x' % (0x1000 + i), '44e21c90'] for i in range(61)], 'label': 'cbe62f7c'}),
            'bad_hash': ('jason', {'kits': [['xyz', '44e21c90']], 'label': 'cbe62f7c'}),
            'bad_request': ('jason', {'kits': [['5de8bb60', '44e21c90'], ['5de8bb60', '44e21c90']], 'label': 'cbe62f7c'}),
        }
        for want, (who, target) in cases.items():
            with self.subTest(want):
                self.assertEqual(code(lambda: self.set_(self.b, who, EMPTY_J, target)), want)
        # the acknowledgement lets a known state or a game title through, never a value the game hasn't written
        for want in X.ACK_CODES:
            with self.subTest('ack ' + want):
                out, log = self.set_(self.b, 'jason', EMPTY_J, cases[want][1], ack=True)
                self.assertIn(want, log[-1]['unverified'])
        for want in ('not_compatible', 'unverified_garment', 'bad_state', 'bad_label', 'unverified_flag', 'hides_outfit', 'slot_clash'):
            with self.subTest('ack never ' + want):
                self.assertEqual(code(lambda: self.set_(self.b, 'jason', EMPTY_J, cases[want][1], ack=True)), want)
        # Lucia's two pieces that hid an outfit on the owner's PS5, even inside an otherwise fine outfit
        for g in ('39fc8baa', 'e54125f5'):
            with self.subTest(hides=g):
                self.assertEqual(code(lambda: self.set_(self.b, 'lucia', SPARE, {'kits': [['51a1206f', '44e21c90'], [g, '44e21c90']], 'label': 'cbe62f7c'}, ack=True)), 'hides_outfit')
        self.assertEqual(code(lambda: self.set_(self.b, 'jason', WORN, None)), 'not_offered')            # never a game slot
        self.assertEqual(code(lambda: self.set_(self.b, 'jason', EMPTY_J, {'kits': [], 'label': 'cbe62f7c', 'flag': 1})), 'bad_request')
        for flag in (-1, 1000, 1.0, True, '1'):                                                         # 0-999, an int
            with self.subTest(flag=flag):
                self.assertEqual(code(lambda: self.set_(self.b, 'jason', EMPTY_J, {'kits': [], 'label': 'cbe62f7c', 'flag': flag})), 'bad_request')
        # an exact copy of a bundled record with the flag is evidence for the flag
        o = next(o for o in D.OUTFITS if o['who'] == 'jason' and o['flag'] == 1)
        out, _ = self.set_(self.b, 'jason', EMPTY_J, {'kits': o['kits'], 'label': o['label'], 'flag': 1})
        self.assertEqual(slot_of(out, 'jason', EMPTY_J)['flag'], 1)

    def test_pairs_seen_on_a_ps5(self):
        """The pairs a PS5 showed in a saved outfit need no acknowledgement; the same garment in another state does."""
        for g, st in sorted(X.PS5_SEEN['jason']):          # one an outfit: the two T-shirts share a wardrobe slot (slot_clash)
            kits = [['%08x' % g, '%08x' % st]]
            out, log = self.set_(self.b, 'jason', EMPTY_J, {'kits': kits, 'label': 'cbe62f7c'})
            self.assertEqual([[k['id'], k['state']] for k in slot_of(out, 'jason', EMPTY_J)['kits']], kits)
            self.assertEqual(log[-1]['unverified'], [])
        tees = [['%08x' % g, '%08x' % st] for g, st in sorted(X.PS5_SEEN['jason']) if '%08x' % g in TEES_J]
        self.assertEqual(code(lambda: self.set_(self.b, 'jason', EMPTY_J, {'kits': tees, 'label': 'cbe62f7c'})), 'slot_clash')
        # 1.53.0: be0ca13f is in a story outfit (one of the game's own looks), so it is a known costume piece Jason doesn't own
        self.assertEqual(code(lambda: self.set_(self.b, 'jason', EMPTY_J, {'kits': [['be0ca13f', 'cf0f312f']], 'label': 'cbe62f7c'})), 'unowned_garment')
        # 6fa0a94b is in Jason's bundled VCIA Takedown (1.47.0), so it is a known garment: another state needs the tick box
        # (1.51.0: alone, outside VCIA Takedown, it is a costume piece Jason doesn't own, so allowed only per outfit)
        self.assertEqual(code(lambda: self.set_(self.b, 'jason', EMPTY_J, {'kits': [['6fa0a94b', 'cf0f312f']], 'label': 'cbe62f7c'})), 'unowned_garment')
        self.assertEqual(code(lambda: self.set_(self.b, 'jason', EMPTY_J, {'kits': [['6fa0a94b', 'cf0f312f']], 'label': 'cbe62f7c', 'allowUnwritten': True})), 'unknown_state')
        # 1.57.0: on Lucia it is a piece of Jason's body (its garment family's model is mr1), refused as such even with the
        # outfit's allowUnwritten (outfiteditor _body); it was refused as unverified_garment before
        self.assertEqual(code(lambda: self.set_(self.b, 'lucia', EMPTY_J, {'kits': [['6fa0a94b', '44e21c90']], 'label': 'cbe62f7c'})), 'not_compatible')
        self.assertEqual(code(lambda: self.set_(self.b, 'lucia', EMPTY_J, {'kits': [['6fa0a94b', '44e21c90']], 'label': 'cbe62f7c', 'allowUnwritten': True})), 'not_compatible')
        self.assertEqual(code(lambda: self.set_(self.b, 'lucia', EMPTY_J, {'kits': [['f8511dd0', '7374b376']], 'label': 'cbe62f7c'})), 'not_compatible')

    def test_states_for_the_page(self):
        c = chars(self.b)['jason']
        self.assertEqual(c['states'][0], {'hash': '44e21c90', 'name': 'base'})
        self.assertIn({'hash': 'cf0f312f', 'name': 'tucked_short_tshirt'}, c['states'])
        for s in c['states']:
            if s['name']:
                self.assertEqual('%08x' % fl.joaat(s['name']), s['hash'])
        self.assertEqual(c['shown']['f8511dd0'], ['7374b376'])
        for k in c['current']['kits'] + [k for s in c['slots'] for k in s['kits']]:
            self.assertIn(k['state'], c['shown'][k['id']])

    def test_game_written_flag_values_are_kept(self):
        """The game numbers player-saved outfits in the flag (1, 2, 3 seen): a slot keeps its value through an edit of its
        garments, and the same value elsewhere needs the acknowledgement."""
        b = T.save(app=T.appearance(lucia={0x9c0b9d3b: ([(int(T.OWN[0], 16), BASE)], T.OUTFIT, 2)}), lucia_owned=T.OWN)
        s = slot_of(b, 'lucia', 0x9c0b9d3b)
        self.assertEqual((s['flag'], chars(b)['lucia']['problem']), (2, None))
        more = {'kits': [[k['id'], k['state']] for k in s['kits']] + [['51a1206f', '44e21c90']], 'label': s['label'], 'flag': 2}
        out, log = X.apply(b, {'lucia': {'slots': {'9c0b9d3b': more}}})
        self.assertEqual((slot_of(out, 'lucia', 0x9c0b9d3b)['flag'], log[-1]['unverified']), (2, []))
        self.assertEqual(code(lambda: X.apply(b, {'lucia': {'slots': {'%08x' % SPARE: {**more, 'flag': 3}}}})), 'unverified_flag')

    def test_export_import_round_trip_between_saves(self):
        o = bundled('jason', 'Diver')
        src, _ = self.set_(self.b, 'jason', EMPTY_J, {'kits': o['kits'], 'label': o['label']})
        ex = X.export(src, 'jason', '%08x' % EMPTY_J)
        self.assertEqual((ex['format'], ex['labelName'], len(ex['kits'])), ('save-garage-outfit', 'Diver', len(o['kits'])))
        ex = json.loads(json.dumps(ex))                                                       # through a file
        who, slot, target = X.from_export(ex)
        other = T.save()                                                                      # another save
        out, _ = X.apply(other, {who: {'slots': {slot: target}}})
        self.assertEqual(X.export(out, 'jason', slot), X.export(src, 'jason', slot))
        for bad in ({}, {**ex, 'format': 'x'}, {**ex, 'version': 2}, {**ex, 'character': 'bob'}, {**ex, 'kits': [['zz', '1']]}):
            self.assertEqual(code(lambda: X.from_export(bad)), 'bad_export')

    def test_set_then_restore_is_byte_exact(self):
        """Editing a slot and then setting it back to its original record gives the original section byte for byte; the
        container rebuilds to the same size class and every other section is unchanged (the round trip a PS5 send needs)."""
        own = slot_of(self.b, 'lucia', 0xe251a9c6)
        orig = {'kits': [[k['id'], k['state']] for k in own['kits']], 'label': own['label'], 'flag': own['flag']}
        edited, _ = self.set_(self.b, 'lucia', 0xe251a9c6, {'kits': orig['kits'][:1], 'label': orig['label']})
        back, log = self.set_(edited, 'lucia', 0xe251a9c6, orig)
        self.assertEqual(log[-1]['to'], len(orig['kits']))
        s0, s1 = fl.Save(self.b), fl.Save(back)
        for sec in (O.SEC, M.SEC_INV, M.SEC_STAT):
            self.assertEqual(s0.text(sec), s1.text(sec))
        self.assertEqual(fl.Save(back).build(), back)                                         # rebuilding is stable

    def test_the_slot_being_worn_is_refused(self):
        t = fl.Save(self.b).text(O.SEC)
        s = fl.Save(self.b)                                                   # Jason wears his outfit slot 563e915a directly
        s.set_text(O.SEC, t.replace(b'"$0x6a7e136d":{"$data":"0x%08x"}' % WORN, b'"$0x6a7e136d":{"$data":"0x%08x"}' % EMPTY_J, 1))
        b = s.build()
        self.assertEqual(code(lambda: self.set_(b, 'jason', EMPTY_J, None)), 'slot_worn')
        self.assertEqual(self.set_(b, 'jason', SPARE, None), (b, []))                         # another slot: fine

    def test_with_saved_outfits_in_one_patch(self):
        o = bundled('jason', 'Diver')
        slot = o['slot']
        mine = {'kits': [], 'label': 'cbe62f7c'}
        # the editor's slot is in use when the Saved outfits copy runs: the copy goes elsewhere, the editor's record stays
        out, log = savedit.apply(self.b, {'outfitEditor': {'jason': {'slots': {slot: mine}}}, 'outfits': {'jason': [o['id']]}})
        s = slot_of(out, 'jason', int(slot, 16))
        self.assertEqual((s['kits'], s['label']), ([], 'cbe62f7c'))
        # a slot the editor empties is free for a copy (a copy goes into the first free outfit slot in the save's order)
        first, second = O.OUTFIT_ORDER[:2]
        other = next(x for x in X.BUNDLED['jason'] if x['id'] != o['id'])
        one, _ = savedit.apply(self.b, {'outfits': {'jason': [o['id']]}})
        self.assertFalse(slot_of(one, 'jason', first)['empty'])
        out, log = savedit.apply(one, {'outfitEditor': {'jason': {'slots': {'%08x' % first: None}}}, 'outfits': {'jason': [o['id'], other['id']]}})
        self.assertFalse(slot_of(out, 'jason', first)['empty'])
        self.assertFalse(slot_of(out, 'jason', second)['empty'])
        # the same slot set by the editor and cleared by Saved outfits: two answers, refused
        both = {'outfitEditor': {'jason': {'slots': {slot: mine}}}, 'outfits': {'jason': {'add': [], 'clear': [slot]}}}
        self.assertEqual(code(lambda: savedit.apply(self.b, both)), 'outfit_slot_twice')
        both['outfits'] = {'jason': {'add': [o['id']], 'clear': [slot], 'place': {o['id']: slot}}}
        self.assertEqual(code(lambda: savedit.apply(self.b, both)), 'outfit_slot_twice')

    def test_through_the_save_pipeline(self):
        out, log = savedit.apply(self.b, {'outfitEditor': {'jason': {'slots': {'%08x' % EMPTY_J: {'kits': [], 'label': 'cbe62f7c'}}}}})
        self.assertEqual(log[-1]['what'], 'outfits')
        self.assertFalse(slot_of(out, 'jason', EMPTY_J)['empty'])

    def test_bad_requests(self):
        for edit in ([], {'bob': {}}, {'jason': {'slots': []}}, {'jason': {'slots': {}, 'acknowledgeUnverified': 'yes'}},
                     {'jason': {'other': 1}}, {'jason': {'slots': {'%08x' % EMPTY_J: {'kits': [], 'label': 'cbe62f7c', 'x': 1}}}}):
            with self.subTest(edit=edit):
                self.assertEqual(code(lambda: X.apply(self.b, edit)), 'bad_request')


class AllowUnwritten(unittest.TestCase):
    """1.51.0 (presidentsdaughter): a per-outfit override writes garments the game hasn't written for this character, as
    'unwritten_garment'; pieces a PS5 showed hiding an outfit or dropped, and the other body's catalogue items, stay
    refused. The default (no override) is as before."""
    UNKNOWN = '0badf00d'                                           # no catalogue item, never written for either

    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def edit(self, kits, allow=True, slot=None, who='lucia', ack=False):
        slot = slot or (SPARE if who == 'lucia' else EMPTY_J)
        t = {'kits': kits, 'label': 'cbe62f7c'}
        if allow is not None:
            t['allowUnwritten'] = allow
        return {who: {'slots': {'%08x' % slot: t}, 'acknowledgeUnverified': ack}}

    def test_default_still_refused(self):
        for allow in (None, False):
            with self.subTest(allow=allow):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit([[self.UNKNOWN, '44e21c90']], allow))), 'unverified_garment')

    def test_override_writes_it(self):
        e = self.edit([['51a1206f', '44e21c90'], [self.UNKNOWN, '44e21c90']])
        self.assertEqual(X.check(self.b, e), {'lucia': {'%08x' % SPARE: ['unwritten_garment']}})
        out, log = X.apply(self.b, e)                               # no acknowledgeUnverified needed: the override is it
        self.assertEqual(log[-1]['unverified'], ['unwritten_garment'])
        self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], ['51a1206f', self.UNKNOWN])
        self.assertEqual(X.apply(out, e), (out, []))               # the same edit again changes nothing

    def test_override_is_per_outfit(self):
        e = self.edit([[self.UNKNOWN, '44e21c90']])
        e['lucia']['slots']['%08x' % EMPTY_J] = {'kits': [['0badf00e', '44e21c90']], 'label': 'cbe62f7c'}
        self.assertEqual(code(lambda: X.apply(self.b, e)), 'unverified_garment')

    def test_state_must_still_be_one_the_game_writes(self):
        self.assertEqual(code(lambda: X.apply(self.b, self.edit([[self.UNKNOWN, '12345678']]))), 'bad_state')

    def test_proven_pieces_stay_refused(self):
        dropped = sorted(X.garmentdrops.DROPPED)[0]
        self.assertNotIn(dropped, X.items.ITEMS)
        cases = {'garment_dropped': ('%08x' % dropped, 'lucia'),
                 'hides_outfit': ('e54125f5', 'jason'),                 # the work boots that hid Lucia's outfit, on Jason too
                 'not_compatible': ('f8511dd0', 'lucia')}                # a catalogue garment of Jason's
        for want, (g, who) in cases.items():
            with self.subTest(want):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit([[g, '44e21c90']], who=who, ack=True))), want)
        for g in ('39fc8baa', 'e54125f5'):                              # Lucia's own (equip.HIDES)
            self.assertEqual(code(lambda: X.apply(self.b, self.edit([[g, '44e21c90']], ack=True))), 'hides_outfit')

    def test_the_drop_list_is_the_notes(self):
        self.assertEqual(len(X.garmentdrops.DROPPED), 934)
        for g in ('eaba8bc0', '82677fe6', '010dc4ee'):                  # test_items_ps5_garments.REJECTED
            self.assertIn(int(g, 16), X.garmentdrops.DROPPED)

    def test_bad_override_value(self):
        self.assertEqual(code(lambda: X.apply(self.b, self.edit([[self.UNKNOWN, '44e21c90']], allow='yes'))), 'bad_request')

    def test_through_the_save_pipeline(self):
        out, log = savedit.apply(self.b, {'outfitEditor': self.edit([[self.UNKNOWN, '44e21c90']])})
        self.assertIn(self.UNKNOWN, [k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']])


class UnownedPieces(unittest.TestCase):
    """1.51.0 (Emmy on Discord, 1.50.0): a 7-garment Lucia outfit was hidden in the game. Three pieces were costume pieces
    she didn't own and can't be given (no wardrobe item): the Cartel Heist neck gaiter, the black gloves and the police
    duty belt. Such a piece is now refused ('unowned_garment', naming it) unless the outfit holds the whole game outfit it
    comes from, or the outfit allows it (experimental); catalogue pieces she lacks are added to her wardrobe first."""
    GAITER, SLEEVES, TIGHTS, GLOVES, BELT, CROP, SKIRT = '796bab68', '11a1bdcf', '5d61ba5b', 'e91b96f1', 'ccffceef', 'eb28698f', '94a5a47a'

    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def edit(self, kits, allow=None):
        t = {'kits': [[g, '44e21c90'] for g in kits], 'label': 'cbe62f7c'}
        if allow is not None:
            t['allowUnwritten'] = allow
        return {'lucia': {'slots': {'%08x' % SPARE: t}, 'acknowledgeUnverified': True}}     # BASE isn't each piece's state here

    def test_her_seven_pieces(self):
        kits = [self.GAITER, self.SLEEVES, self.TIGHTS, self.GLOVES, self.BELT, self.CROP, self.SKIRT]
        for g in (self.GAITER, self.GLOVES, self.BELT):                 # none of them has a wardrobe item
            self.assertNotIn(int(g, 16), X.items.ITEMS)
        try:
            X.apply(self.b, self.edit(kits))
            self.fail('written without the pieces she can’t own')
        except fl.FeatureError as e:
            self.assertEqual(str(e), 'unowned_garment')
            self.assertIn(e.detail, (self.GAITER, self.SLEEVES, self.GLOVES, self.BELT))   # the page names the piece
        # without the costume pieces: written, and the catalogue pieces she lacks go into her wardrobe first
        mine = [self.TIGHTS, self.CROP, self.SKIRT]
        out, log = X.apply(self.b, self.edit(mine))
        s = slot_of(out, 'lucia', SPARE)
        self.assertEqual([k['id'] for k in s['kits']], mine)
        self.assertTrue(all(k['owned'] for k in s['kits']))
        self.assertEqual([x['what'] for x in log], ['items', 'outfits'])

    def test_allowed_per_outfit(self):
        kits = [self.GAITER, self.TIGHTS, self.GLOVES, self.BELT, self.CROP, self.SKIRT]
        e = self.edit(kits, allow=True)
        self.assertIn('unwritten_garment', X.check(self.b, e)['lucia']['%08x' % SPARE])
        out, log = X.apply(self.b, e)
        self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], kits)

    def test_a_whole_game_outfit_keeps_its_costume_pieces(self):
        o = bundled('lucia', 'Police')                                  # holds the gloves and the belt
        target = {'kits': o['kits'], 'label': o['label']}
        out, _ = X.apply(self.b, {'lucia': {'slots': {'%08x' % SPARE: target}}})
        self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], [g for g, _ in o['kits']])
        # with a piece more of hers it is still whole; without one of its pieces it isn't
        out, _ = X.apply(self.b, {'lucia': {'slots': {'%08x' % SPARE: {**target, 'kits': o['kits'] + [[self.SKIRT, '44e21c90']]}}}})
        self.assertEqual(code(lambda: X.apply(self.b, {'lucia': {'slots': {'%08x' % SPARE: {**target, 'kits': o['kits'][1:]}}}})), 'unowned_garment')


class ModelColours(unittest.TestCase):
    """1.51.0: the picker puts any colour of a model on. A colour never worn anywhere has no state of its own, so the one
    state the model's other colours have is the evidence (dc09f658, worn 1e2f0834 in Mall Rats and others; 02c049ac is
    another colour of that model)."""

    def test_another_colour_takes_the_models_state(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        self.assertIn(0x02c049ac, X._family(0xdc09f658))
        ok = {'lucia': {'slots': {'%08x' % SPARE: {'kits': [['02c049ac', '1e2f0834']], 'label': 'cbe62f7c'}}}}
        self.assertEqual(X.check(b, ok), {'lucia': {'%08x' % SPARE: []}})
        other = {'lucia': {'slots': {'%08x' % SPARE: {'kits': [['02c049ac', '44e21c90']], 'label': 'cbe62f7c'}}}}
        self.assertEqual(X.check(b, other), {'lucia': {'%08x' % SPARE: ['unknown_state']}})
        self.assertEqual(X.check_pieces(b, other), {'lucia': {'%08x' % SPARE: {'02c049ac': ['unknown_state']}}})


    def test_the_page_knows_what_is_untested(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        c = chars(b)['lucia']
        self.assertTrue(c['untested'] and isinstance(c['owned'], list) and c['wholeOutfits'])
        self.assertNotIn('02c049ac', c['untested'])                     # its model's other colour is worn: not untested
        self.assertEqual(c['modelStates']['02c049ac'], '1e2f0834')        # and the page writes that colour's state
        for h in c['untested'][:40]:
            e = {'lucia': {'slots': {'%08x' % SPARE: {'kits': [[h, '44e21c90']], 'label': 'cbe62f7c'}}}}
            self.assertIn('unknown_state', X.check(b, e)['lucia']['%08x' % SPARE], h)


class Untested(unittest.TestCase):
    """UNTESTED (1.51.0): states from the game's own outfit definitions (wearstates) count as evidence, and a
    character's allowUntested writes a catalogue piece whose way of wearing nothing shows, in its guess or BASE."""
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        self.c = chars(self.b)['lucia']

    def edit(self, kits, untested=None, ack=False):
        c = {'slots': {'%08x' % SPARE: {'kits': kits, 'label': 'cbe62f7c'}}, 'acknowledgeUnverified': ack}
        if untested is not None:
            c['allowUntested'] = untested
        return {'lucia': c}

    def test_game_data_states_are_evidence(self):
        for h, (kind, sts) in sorted(X.wearstates.GAME['lucia'].items()):
            if kind == 'mixed' or '%08x' % h in self.c['shown'] or any('%08x' % x in self.c['shown'] for x in X._family(h)):
                continue
            hx = '%08x' % h
            self.assertNotIn(hx, self.c['untested'])
            self.assertEqual(self.c['modelStates'][hx], '%08x' % sts[0])
            self.assertEqual(X.check(self.b, self.edit([[hx, '%08x' % sts[0]]]))['lucia']['%08x' % SPARE], [], hx)
        self.assertEqual(X.wearstates.GAME['lucia'][0x0ded0891][0], 'item')         # a zipped hoodie the game itself wears

    def test_every_untested_piece_has_a_guess(self):
        self.assertEqual(sorted(self.c['guessStates']), self.c['untested'])
        self.assertTrue(all(v in {s['hash'] for s in self.c['states']} | {'%08x' % x for _, v in X.wearstates.GAME['lucia'].values() for x in v}
                            for v in self.c['guessStates'].values()))

    def test_allow_untested_writes_the_guess_or_base(self):
        h = self.c['untested'][0]
        guess = next(x for x in self.c['untested'] if self.c['guessStates'][x] != '44e21c90')
        self.assertEqual(code(lambda: X.apply(self.b, self.edit([[h, '44e21c90']]))), 'unknown_state')
        self.assertEqual(code(lambda: X.apply(self.b, self.edit([[h, '44e21c90']], False))), 'unknown_state')
        for g, st in ((h, '44e21c90'), (guess, self.c['guessStates'][guess]), (guess, '44e21c90')):
            e = self.edit([[g, st]], True)
            self.assertEqual(X.check(self.b, e)['lucia']['%08x' % SPARE], ['untested_state'])
            self.assertEqual(X.check_pieces(self.b, e)['lucia']['%08x' % SPARE], {g: ['untested_state']})
            out, log = X.apply(self.b, e)                               # no acknowledgeUnverified needed
            self.assertEqual([(k['id'], k['state']) for k in slot_of(out, 'lucia', SPARE)['kits']], [(g, st)])
            self.assertEqual(log[-1]['unverified'], ['untested_state'])

    def test_other_states_and_hiding_pieces_stay_refused(self):
        h = next(x for x in self.c['untested'] if self.c['guessStates'][x] == '44e21c90')
        e = self.edit([[h, '9c783318']], True)                            # 'open': a known word, not its guess
        self.assertEqual(X.check(self.b, e)['lucia']['%08x' % SPARE], ['unknown_state'])
        self.assertEqual(code(lambda: X.apply(self.b, e)), 'unknown_state')
        for g in X.equip.HIDES['lucia']:
            self.assertEqual(code(lambda: X.apply(self.b, self.edit([['%08x' % g, '44e21c90']], True))), 'hides_outfit')
        j = {'jason': {'slots': {'%08x' % EMPTY_J: {'kits': [['%08x' % GLOVES_J, '44e21c90']], 'label': 'cbe62f7c'}}, 'allowUntested': True}}
        self.assertEqual(code(lambda: X.apply(self.b, j)), 'hides_outfit')

    def test_the_switch_is_a_bool(self):
        self.assertEqual(code(lambda: X.apply(self.b, self.edit([], 'yes'))), 'bad_request')


class BareOutfit(unittest.TestCase):
    """"Remove all clothing" (1.56.0, outfiteditor.BARE): the page's one-click preset sets an outfit slot to the game's
    own Nudist look for the character (the closest valid bare state the game stores; no true "nothing equipped" exists).
    It writes a valid record with no unverified findings, and the character can be dressed again afterwards. Synthetic
    saves only."""
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def bare_edit(self, who, slot):
        p = X.BARE[who]
        return {who: {'slots': {'%08x' % slot: {'kits': p['kits'], 'label': p['label'], 'flag': 0}}}}

    def test_the_preset_is_the_games_flag0_nudist_look(self):
        self.assertEqual(X.BARE['jason'], {'kits': [['5de8bb60', '44e21c90']], 'label': 'e4cdbfa1'})
        self.assertEqual(X.BARE['lucia'], {'kits': [['c0c41438', '44e21c90'], ['cea5ad51', '44e21c90']], 'label': 'e4cdbfa1'})
        # it comes from a bundled Nudist outfit (a whole game outfit) with flag 0, so no piece is unowned and the label is known
        for who in X.WHO:
            o = next(o for o in D.OUTFITS if o['who'] == who and o['name'] == 'Nudist' and not o['flag'])
            self.assertEqual(X.BARE[who], {'kits': [[g, s] for g, s in o['kits']], 'label': o['label']})

    def test_read_exposes_the_preset_per_character(self):
        c = chars(self.b)
        self.assertEqual(c['lucia']['barePreset'], X.BARE['lucia'])
        self.assertEqual(c['jason']['barePreset'], X.BARE['jason'])

    def test_remove_all_writes_the_base_slot_values(self):
        for who in X.WHO:
            with self.subTest(who):
                out, log = X.apply(self.b, self.bare_edit(who, EMPTY_J))
                s = slot_of(out, who, EMPTY_J)
                self.assertEqual([[k['id'], k['state']] for k in s['kits']], X.BARE[who]['kits'])
                self.assertEqual((s['empty'], s['label'], s['labelName']), (False, X.BARE[who]['label'], 'Nudist'))
                self.assertEqual(log[-1]['unverified'], [])                    # a clean, valid record: nothing to acknowledge
                self.assertEqual(X.check(self.b, self.bare_edit(who, EMPTY_J))[who]['%08x' % EMPTY_J], [])
                self.assertEqual(X.apply(out, self.bare_edit(who, EMPTY_J)), (out, []))   # the same edit again: nothing

    def test_it_is_reversible_by_redressing(self):
        bare, _ = X.apply(self.b, self.bare_edit('lucia', EMPTY_J))
        self.assertEqual([k['id'] for k in slot_of(bare, 'lucia', EMPTY_J)['kits']], ['c0c41438', 'cea5ad51'])
        # pick clothing again: the slot holds the new garments, the bare pieces gone, and the preset need not be the wearer
        dressed, _ = X.apply(bare, {'lucia': {'slots': {'%08x' % EMPTY_J: {'kits': [[g, '44e21c90'] for g in T.OWN], 'label': 'cbe62f7c', 'flag': 0}}}})
        self.assertEqual([k['id'] for k in slot_of(dressed, 'lucia', EMPTY_J)['kits']], T.OWN)

    def test_through_savedit(self):
        out, log = savedit.apply(self.b, {'outfitEditor': self.bare_edit('jason', EMPTY_J)})
        self.assertEqual([k['id'] for k in slot_of(out, 'jason', EMPTY_J)['kits']], ['5de8bb60'])
        self.assertTrue(any(e.get('what') == 'outfits' for e in log))

    def test_the_page_has_the_button_and_handler(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('data-act="oe-bare"', js)
        self.assertIn("a === 'oe-bare'", js)
        self.assertIn('c.barePreset', js)


BARE_UPDATE_NOTE = ('A recent GTA VI update, the one that fixed invisible character models, can stop a bare or '
                    'no-clothing look from showing in the game, or drop it from the wardrobe. A few players have '
                    'reported this since the update. Keep a backup, and avoid relying on bare or invisible pieces '
                    'until it is confirmed.')


class GameUpdateWarning(unittest.TestCase):
    """1.56.0 (several reports since a GTA VI update whose note says it fixed invisible player character models): a bare
    or no-clothing look can stop showing in the game or drop from the wardrobe. read() lists every bare garment
    ('barePieces', BARE_PIECES) so the page can warn on "Remove all clothing" and on any outfit holding one; a normal
    outfit (no bare piece) is untouched. Synthetic saves and static checks only; not tested on a PS5 on the updated game."""
    UI = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
    I18N = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'i18n'

    def test_read_lists_every_bare_garment(self):
        # both characters, both Nudist flags; it is exactly what the presets and the flag-1 Nudist use
        self.assertEqual(X.BARE_PIECES, ['5de8bb60', 'c0c41438', 'cea5ad51', 'de83cfed'])
        self.assertTrue(X.BARE_PIECES)
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        self.assertEqual(X.read(b)['barePieces'], X.BARE_PIECES)
        # every garment the presets write is in the list; a normal catalogue garment is not
        for who in X.WHO:
            for g, _ in X.BARE[who]['kits']:
                self.assertIn(g, X.BARE_PIECES)
        self.assertFalse(set(T.OWN) & set(X.BARE_PIECES))

    def test_the_page_warns_on_the_bare_preset_and_bare_outfits(self):
        js = self.UI.read_text('utf-8')
        self.assertIn('BARE_UPDATE_NOTE', js)
        self.assertIn(BARE_UPDATE_NOTE, js)                         # the calm warning text itself
        self.assertIn("OE.data[file]?.barePieces", js)             # it reads the engine's list
        self.assertIn('bareHit', js)                               # shown on an outfit that holds a bare piece
        # shown next to "Remove all clothing": the note is guarded by the same barePreset as the button
        self.assertEqual(js.count('esc(BARE_UPDATE_NOTE)'), 2)     # the bare-outfit note and the Remove all clothing note
        self.assertNotIn('—', BARE_UPDATE_NOTE)                    # no em dash in user-facing text

    def test_warning_in_all_thirteen_languages(self):
        files = sorted(self.I18N.glob('*.json'))
        self.assertEqual(len(files), 15)
        for p in files:
            d = json.loads(p.read_text('utf-8'))
            self.assertIn(BARE_UPDATE_NOTE, d, p.stem)
            self.assertTrue(d[BARE_UPDATE_NOTE].strip(), p.stem)
            self.assertNotIn('—', d[BARE_UPDATE_NOTE], p.stem)


if __name__ == '__main__':
    unittest.main()
