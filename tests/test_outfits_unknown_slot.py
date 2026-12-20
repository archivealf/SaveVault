"""One outfit slot Save Garage doesn't know (outfits.py UNKNOWN SLOTS, 1.53.0) no longer blocks every saved outfit: a
save where Lucia's a1205245 holds garments with no WardrobeName (unknown garment hashes, as another tool might write;
Discord, 1.52.0, "The End of the Road", manual save 12) lists that slot, leaves it byte for byte as it is, and lets
Saved outfits, the Story outfits and the Outfit editor work on every other slot of both characters. The slot can be
cleared (the game's empty record, verified). A structurally broken layout still refuses everything. Synthetic saves
only (test_outfits.py's fixture)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import outfiteditor as X
import outfits as O
import savedit
import test_outfits as T

ODD = 0xa1205245                                                  # the slot of the report (slot 6, HIDDEN)
ODD_LISTED = 0x9c0b9d3b                                           # a listed outfit slot, for the place tests
UNKNOWN_KITS = [(0xdeadbeef, 0x44e21c90), (0x0badf00d, 0x44e21c90), (0x12345678, 0x44e21c90)]   # no catalogue item, no name
EMPTY_J = 0x563e915a
BASE = 0x44e21c90


def code(fn):
    try:
        fn()
    except savedit.SaveError as e:
        return str(e)
    return None


def odd_save(slot=ODD, kits=UNKNOWN_KITS, flag=0):
    over = T.own_outfit()
    over[slot] = (kits, 0, flag)
    return T.save(lucia=over, lucia_owned=T.OWN)


def rec(b, who, slot):
    t = fl.Save(b).text(O.SEC)
    return t[slice(*O._layout(t)[who][slot])]


def chars(b):
    return {c['key']: c for c in O.read(b)['characters']}


class SavedOutfits(unittest.TestCase):
    def test_read_lists_the_slot_and_nothing_is_blocked(self):
        b = odd_save()
        c = chars(b)
        for who in ('lucia', 'jason'):
            self.assertIsNone(c[who]['problem'], who)
            self.assertIsNone(c[who]['problemDetail'], who)
            self.assertTrue(any(o['state'] == 'add' for o in c[who]['outfits']), who)
        self.assertEqual(c['lucia']['unknownSlots'], [{'slot': 'a1205245', 'number': 6, 'pieces': 3}])
        self.assertEqual(c['jason']['unknownSlots'], [])
        sl = next(x for x in c['lucia']['outfitSlots'] if x['slot'] == 'a1205245')
        self.assertEqual((sl['unknown'], sl['pieces'], sl['empty'], sl['leftover']), (True, 3, False, False))
        self.assertEqual(c['lucia']['inUse'], 2)                     # her own outfit and the unknown slot
        self.assertEqual(c['lucia']['free'], 8)

    def test_adds_go_elsewhere_and_leave_the_slot_alone(self):
        b = odd_save()
        before = rec(b, 'lucia', ODD)
        out, log = O.apply(b, {'lucia': 'all', 'jason': 'all'})
        self.assertEqual(rec(out, 'lucia', ODD), before)              # byte for byte
        added = {x['character']: x for x in log if x['label'].startswith('Saved outfits added')}
        self.assertNotIn('a1205245', added['lucia']['slots'])
        self.assertEqual(len(added['lucia']['slots']), 8)            # 10 the game lists, less her own and the unknown one
        self.assertEqual(len(added['jason']['slots']), 10)
        self.assertEqual(O.apply(out, {'lucia': 'all', 'jason': 'all'}), (out, []))   # the same edit again: nothing

    def test_a_story_outfit_can_be_added(self):
        b = odd_save()
        sid = next(i for i in O.ORDER['lucia'] if O.BY_ID[i].get('story'))
        out, log = O.apply(b, {'lucia': [sid]})
        self.assertEqual([x['outfits'] for x in log if x['label'].startswith('Saved outfits added')], [[sid]])
        self.assertEqual(rec(out, 'lucia', ODD), rec(b, 'lucia', ODD))

    def test_through_save_edits(self):
        b = odd_save()
        out, _ = savedit.apply(b, {'outfits': {'lucia': [O.ORDER['lucia'][0]]}})
        self.assertNotEqual(out, b)
        self.assertEqual(rec(out, 'lucia', ODD), rec(b, 'lucia', ODD))

    def test_no_outfit_is_placed_into_it(self):
        b = odd_save(slot=ODD_LISTED)
        o = O.ORDER['lucia'][0]
        out, log = O.apply(b, {'lucia': {'add': [o], 'place': {o: '%08x' % ODD_LISTED}}})       # not cleared: no room there
        self.assertEqual(rec(out, 'lucia', ODD_LISTED), rec(b, 'lucia', ODD_LISTED))
        out, log = O.apply(b, {'lucia': {'add': [o], 'clear': ['%08x' % ODD_LISTED], 'place': {o: '%08x' % ODD_LISTED}}})
        self.assertEqual(rec(out, 'lucia', ODD_LISTED), O.empty_text(ODD_LISTED))   # cleared, and the outfit not written there
        self.assertFalse([x for x in log if x['label'].startswith('Saved outfits added')])
        # an add without a place skips it too, even when it is cleared in the same edit
        out, log = O.apply(b, {'lucia': {'add': O.ORDER['lucia'][:9], 'clear': ['%08x' % ODD_LISTED]}})
        added = next(x for x in log if x['label'].startswith('Saved outfits added'))
        self.assertNotIn('%08x' % ODD_LISTED, added['slots'])

    def test_clear_this_slot(self):
        b = odd_save()
        out, log = O.apply(b, {'lucia': {'clear': ['a1205245']}})
        self.assertEqual(rec(out, 'lucia', ODD), O.empty_text(ODD))   # the game's own empty record, verified by apply
        x = next(x for x in log if x['label'] == 'Saved outfit slots cleared (Lucia)')
        self.assertEqual((x['cleared'], x['unknownCleared']), (['a1205245'], ['a1205245']))
        self.assertEqual(chars(out)['lucia']['unknownSlots'], [])
        t0, t1 = fl.Save(b).text(O.SEC), fl.Save(out).text(O.SEC)    # nothing else changed
        a, z = O._layout(t0)['lucia'][ODD]
        self.assertEqual(t1, t0[:a] + O.empty_text(ODD) + t0[z:])

    def test_an_empty_record_with_a_flag_is_one_too(self):
        b = odd_save(kits=(), flag=3)
        c = chars(b)['lucia']
        self.assertIsNone(c['problem'])
        self.assertEqual(c['unknownSlots'], [{'slot': 'a1205245', 'number': 6, 'pieces': 0}])
        out, _ = O.apply(b, {'lucia': {'clear': ['a1205245']}})
        self.assertEqual(rec(out, 'lucia', ODD), O.empty_text(ODD))

    def test_a_broken_layout_still_blocks_everything(self):
        b = odd_save()
        t = fl.Save(b).text(O.SEC)
        s = fl.Save(b)                                                # a record with one more key: not the game's shape
        s.set_text(O.SEC, t.replace(b'"$0xd690d968":0}', b'"$0xd690d968":0,"$0x00000001":0}', 1))
        bad = s.build()
        c = chars(bad)
        for who in ('lucia', 'jason'):
            self.assertEqual(c[who]['problem'], 'outfits_layout')
        self.assertIn('game slot 1116fccb is not a record of the expected shape', c['jason']['problemDetail'])
        self.assertEqual(code(lambda: O.apply(bad, {'jason': 'all'})), 'outfits_layout')
        self.assertEqual(code(lambda: X.apply(bad, {'jason': {'slots': {'%08x' % EMPTY_J: None}}})), 'outfits_layout')
        s = fl.Save(b)                                                # the same in an outfit slot names its number
        i = t.index(b'{"$key":"0x563e915a"')
        s.set_text(O.SEC, t[:i] + t[i:].replace(b'"$0xd690d968":0}', b'"$0xd690d968":0,"$0x00000001":0}', 1))
        self.assertIn('outfit slot 1 (563e915a) is not a record of the expected shape', chars(s.build())['jason']['problemDetail'])


class OutfitEditor(unittest.TestCase):
    def xchars(self, b):
        return {c['key']: c for c in X.read(b)['characters']}

    def test_read(self):
        c = self.xchars(odd_save())
        self.assertIsNone(c['lucia']['problem'])
        self.assertIsNone(c['jason']['problem'])
        sl = next(x for x in c['lucia']['slots'] if x['slot'] == 'a1205245')
        self.assertEqual((sl['unknown'], sl['pieces'], sl['empty']), (True, 3, False))
        self.assertEqual(c['lucia']['unknownSlots'], [{'slot': 'a1205245', 'number': 6, 'pieces': 3}])
        self.assertFalse(any(x['unknown'] for x in c['jason']['slots']))

    def test_other_slots_can_be_edited(self):
        b = odd_save()
        tgt = {'kits': [[g, '%08x' % BASE] for g in T.OWN], 'label': 'cbe62f7c', 'flag': 0}
        out, log = X.apply(b, {'lucia': {'slots': {'%08x' % EMPTY_J: tgt}}})
        self.assertEqual(rec(out, 'lucia', EMPTY_J), O.record_text(EMPTY_J, [(int(g, 16), BASE) for g in T.OWN], 0xcbe62f7c, 0))
        self.assertEqual(rec(out, 'lucia', ODD), rec(b, 'lucia', ODD))

    def test_the_slot_can_only_be_emptied(self):
        b = odd_save()
        tgt = {'kits': [[g, '%08x' % BASE] for g in T.OWN], 'label': 'cbe62f7c', 'flag': 0}
        try:
            X.apply(b, {'lucia': {'slots': {'a1205245': tgt}}})
            self.fail('written')
        except fl.FeatureError as e:
            self.assertEqual((str(e), e.part, e.field), ('slot_unknown', 'outfitEditor', 'lucia:a1205245'))
        out, log = X.apply(b, {'lucia': {'slots': {'a1205245': None}}})
        self.assertEqual(rec(out, 'lucia', ODD), O.empty_text(ODD))
        self.assertEqual([x['label'] for x in log], ['Outfit slot a1205245 cleared (Lucia)'])

    def test_its_garments_are_no_evidence(self):
        """A garment only the unknown slot holds isn't one 'the game wrote for this character'."""
        b = odd_save()
        tgt = {'kits': [['deadbeef', '%08x' % BASE]], 'label': 'cbe62f7c', 'flag': 0}
        self.assertEqual(code(lambda: X.apply(b, {'lucia': {'slots': {'%08x' % EMPTY_J: tgt}}})), 'unverified_garment')
        pieces = X.check_pieces(b, {'lucia': {'slots': {'%08x' % EMPTY_J: tgt}}})
        self.assertEqual(pieces['lucia']['%08x' % EMPTY_J]['deadbeef'], ['unverified_garment'])


if __name__ == '__main__':
    unittest.main()
