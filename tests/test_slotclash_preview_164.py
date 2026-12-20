# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The live Outfit editor preview (POST /api/outfit-editor/check) must read the top-level 'allowSlotClash' flag the UI
sends, exactly as the real write (/api/patch -> patch_edits) does, 1.64.0 (slotclash-164).

Before this was fixed the preview endpoint rebuilt the edit as {only WHO keys} + server xbox, which dropped the
top-level 'allowSlotClash' sibling. Because oeGate (ui/app.js) runs that same preview check as a HARD pre-save gate and
stops the save on any 'refused', a user who turned the experimental switch on could never save a slot-clash outfit at
all: the preview kept refusing 'slot_clash' while the real write would have gone through. This pins that the preview now
reflects the write."""
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))

import synth  # noqa: F401  (puts engine/ on the path)
import app
import outfiteditor as X
import test_outfits as T
import test_outfit_editor as OE

TEES_J = OE.TEES_J
EMPTY_J = OE.EMPTY_J
SLOT = 'sdimg_SAVEDATASARC0001'
CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}


def request(method, path, body=None):
    """A request to the app's handler, without a server (as test_api_guards does): (HTTP status, answer)."""
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


def clashing_tees():
    """Jason's two T-shirts at one wardrobe slot, in the states a PS5 showed them (so each piece verifies alone)."""
    return [['%08x' % g, '%08x' % st] for g, st in sorted(X.PS5_SEEN['jason']) if '%08x' % g in TEES_J]


class PreviewReadsTheFlag(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        sess = Path(self.tmp.name) / 'sess'
        inner = app.inner_name(SLOT)
        folder = sess / 'dec' / SLOT
        folder.mkdir(parents=True)
        (folder / inner).write_bytes(T.save(lucia=T.own_outfit(), lucia_owned=T.OWN, app=None))
        self.slots = [{'file': SLOT, 'inner': inner, 'dir': str(folder), 'modified': False}]
        # no 'platform' key -> is_ps5_session() is True -> xbox False (the slot-clash gate is not an Xbox matter here)
        self.p = patch.dict(app.STATE, {'session': str(sess), 'slots': self.slots, 'localEdit': False, 'console': CONSOLE})
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def edit(self, clash=None):
        e = {'jason': {'slots': {'%08x' % EMPTY_J: {'kits': clashing_tees(), 'label': 'cbe62f7c'}}}}
        if clash is not None:
            e['allowSlotClash'] = clash
        return e

    def test_flag_off_or_absent_preview_refuses_slot_clash(self):
        for clash in (None, False):
            with self.subTest(clash=clash):
                st, ans = request('POST', '/api/outfit-editor/check', {'file': SLOT, 'edit': self.edit(clash)})
                self.assertEqual(st, 200)
                self.assertEqual(ans.get('refused'), 'slot_clash')

    def test_flag_on_preview_does_not_refuse_and_matches_the_write(self):
        st, ans = request('POST', '/api/outfit-editor/check', {'file': SLOT, 'edit': self.edit(True)})
        self.assertEqual(st, 200)
        self.assertIsNone(ans.get('refused'), 'the preview must reflect the write, which allows the clash')
        # the slot's problems come back (no slot_clash raise), both tees previewed written at the shared slot
        self.assertEqual(ans['problems']['jason']['%08x' % EMPTY_J], [])
        self.assertTrue(ans['preview'], 'a non-empty write preview')

    def test_forged_non_bool_flag_is_refused_bad_request_like_the_write(self):
        for bad in (1, 0, 'true'):
            with self.subTest(bad=bad):
                st, ans = request('POST', '/api/outfit-editor/check', {'file': SLOT, 'edit': self.edit(bad)})
                self.assertEqual(st, 200)
                self.assertEqual(ans.get('refused'), 'bad_request')


if __name__ == '__main__':
    unittest.main()
