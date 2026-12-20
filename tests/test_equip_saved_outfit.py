"""Equip by hash when the character wears one of its saved outfits (ActiveOutfitSlot one of the 11 saved-outfit slots,
as the game writes after a saved outfit is picked at the wardrobe: Jason's e251a9c6 in a player's game-written save).
1.48.0 refused every lookup then with equip_layout, so Equip item by hash and the Outfit editor's add by hash said
"nothing can be equipped" (stoney9228, .pedro22.). Now the kit goes into that saved outfit, which keeps its name; a
saved outfit worn without a name is still refused. On the vest test's small synthetic save, the GET /api/equip handler,
and the real save when it is on this machine."""
import email.message
import io
import json
import os
import pathlib
import sys
import unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401
import equip as E
import featurelib as fl
import player as P
import test_vest_state as V
from test_equip import GLOVES, GLOVE_SLOT, LEG_A, LEG_SLOT, code

SAVED = 0xe251a9c6                                          # one of the 11 saved-outfit slots
NAME = 0xfdeffef1                                           # the WardrobeName the game-written save has there
REAL = '/home/helm/projects/gta-6-save/saves/SARC0005'      # a player's game-written save: Jason wears e251a9c6
SENATOR = 0x88da602e                                        # Masks Novelty 063 (garment_s01_masksnovelty_mr1_063_001), Jason's


def wearing_saved(label=NAME, outfit=()):
    """Jason with his worn outfit in saved-outfit slot e251a9c6, named `label`."""
    j = V.character('jason', outfit=outfit, active=SAVED)
    rec = next(r for r in j[P.K_SAVED] if r['$key'] == '0x%08x' % V.OUTFIT)
    rec['$key'], rec['$0xce95106e'] = '0x%08x' % SAVED, {'$data': '0x%08x' % label}
    return V.save(V.character('lucia'), j, [], [(GLOVES, GLOVE_SLOT, False), (LEG_A, LEG_SLOT, False)])


def worn_record(b):
    e = next(x for x in json.loads(fl.Save(b).text(P.LOOKS))[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS]
             if x['$key'] == '0x%08x' % P.OUTFIT_KEY['jason'])
    return next(r for r in e[P.K_SAVED] if r['$key'] == '0x%08x' % SAVED)


ACK = {'acknowledgeUnverified': True}


class WornSavedOutfit(unittest.TestCase):
    def test_lookup_works_and_says_so(self):
        r = E.inspect(wearing_saved(), 'jason', '0xD63D6549')
        self.assertEqual((r['known'], r['owned'], r['status']), (True, True, 'owned'))
        self.assertEqual(r['wornOutfit'], {'slot': 'e251a9c6', 'saved': True})
        self.assertEqual(E.inspect(V.save(V.character('lucia'), V.character('jason'), [], []), 'jason', GLOVES)['wornOutfit']['saved'], False)

    def test_equip_goes_into_the_saved_outfit_which_keeps_its_name(self):
        b = wearing_saved()
        out, log = E.apply(b, {'jason': {'equip': [LEG_A], **ACK}})
        rec = worn_record(out)
        self.assertEqual(rec['$0xce95106e'], {'$data': '0x%08x' % NAME})
        self.assertIn('0x%08x' % LEG_A, [k['$0x65121749']['$data'] for k in rec[P.K_KITS]])
        self.assertEqual(E.inspect(out, 'jason', LEG_A)['status'], 'worn')
        self.assertEqual([(x['savedOutfit'], x['label']) for x in log],
                         [(True, 'Garment put on (Jason, in the saved outfit worn): %s' % E.resolve(LEG_A)['name'])])
        self.assertEqual(E.apply(out, {'jason': {'equip': [LEG_A], **ACK}}), (out, []))      # again: nothing
        back, _ = E.apply(out, {'jason': {'unequip': [LEG_A]}})
        self.assertEqual(worn_record(back)[P.K_KITS], worn_record(b)[P.K_KITS])

    def test_the_other_refusals_still_hold(self):
        b = wearing_saved()
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [LEG_A]}})), 'unverified_slot')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES], **ACK}})), 'hides_outfit')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [SENATOR], **ACK}})), 'not_owned')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [0x0badf00d], **ACK}})), 'unknown_item')
        # 19755ec5 (the Senator mask) was unknown until names-149 put it in the catalogue: now refused as not owned
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [0x19755ec5], **ACK}})), 'not_owned')

    def test_an_unnamed_saved_outfit_worn_is_refused(self):
        b = wearing_saved(label=0)
        self.assertEqual(code(lambda: E.inspect(b, 'jason', GLOVES)), 'equip_layout')
        self.assertEqual(code(lambda: E.apply(b, {'jason': {'equip': [GLOVES], **ACK}})), 'equip_layout')


class Api(unittest.TestCase):
    """GET /api/equip, as the Equip item by hash part and the Outfit editor's add by hash call it."""
    def get(self, b, query):
        import app
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), '/api/equip?' + query, 'GET', 'HTTP/1.1'
        h.requestline = 'GET %s HTTP/1.1' % h.path
        h.headers = email.message.Message()
        h.headers['Host'] = 'localhost'
        h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
        with mock.patch.dict(app.STATE, {'session': '/x'}), mock.patch.object(app, 'slot_by_file', return_value={'file': 'f'}), \
                mock.patch.object(app, 'slot_bytes', return_value=b):
            h.do_GET()
        head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
        return int(head.split()[1]), json.loads(answer)

    def test_lookup_and_preview(self):
        b = wearing_saved()
        st, r = self.get(b, 'file=f&who=jason&hash=0xD63D6549')
        self.assertEqual((st, r['item']['state'], r['item']['wornOutfit']['saved']), (200, '44e21c90', True))
        st, r = self.get(b, 'file=f&who=jason&hash=%08x&mode=equip&add=0&ack=1' % LEG_A)
        self.assertEqual((st, 'refused' in r, len(r['preview'])), (200, False, 1))
        st, r = self.get(b, 'file=f&who=jason&hash=%08x&mode=equip&add=0&ack=0' % LEG_A)
        self.assertEqual((st, r['refused']), (200, 'unverified_slot'))
        st, r = self.get(b, 'file=f&who=jason&hash=0x0BADF00D&mode=equip&add=1&ack=1')
        self.assertEqual((st, r['item']['known'], r['refused']), (200, False, 'unknown_item'))
        st, r = self.get(b, 'file=f&who=jason&hash=nothex')
        self.assertEqual((st, r['error']), (400, 'bad_hash'))

    @unittest.skipUnless(os.path.exists(REAL), 'the game-written save is not on this machine')
    def test_real_save_senator_mask(self):
        with open(REAL, 'rb') as f:
            b = f.read()
        self.assertEqual(E.worn_slot(fl.Save(b).text(P.LOOKS), 'jason'), SAVED)
        st, r = self.get(b, 'file=f&who=jason&hash=0x88DA602E')
        self.assertEqual((st, r['item']['status'], r['item']['compatible']), (200, 'not_owned', True))
        st, r = self.get(b, 'file=f&who=jason&hash=0x88DA602E&mode=equip&add=0&ack=1')
        self.assertEqual(r['refused'], 'not_owned')
        st, r = self.get(b, 'file=f&who=jason&hash=0x88DA602E&mode=equip&add=1&ack=1')
        self.assertNotIn('refused', r)
        out, log = E.apply(b, {'jason': {'equip': ['88da602e'], 'addIfMissing': True, **ACK}})
        self.assertEqual(E.inspect(out, 'jason', SENATOR)['status'], 'worn')
        import outfits as O
        O._layout(fl.Save(out).text(O.SEC))                                 # the saved outfits still read as before


if __name__ == '__main__':
    unittest.main()
