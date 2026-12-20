"""PS5 pairing status, persistent vs session-only storage, GarlicTransfer import, and forget endpoint."""
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app

CONSOLE = {'hostId': 'AABBCCDDEEFF', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}


def post(path, body=None):
    data = json.dumps(body or {}).encode()
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'POST', 'HTTP/1.1'
    h.requestline = 'POST %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    h.do_POST()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class PairingPersistence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / 'data'
        self.gt = self.root / 'garlic-transfer'
        self.data.mkdir()
        self.gt.mkdir()
        self.patches = [
            patch.object(app, 'DATA', self.data),
            patch.object(app, 'GT_DIR', self.gt),
            patch.dict(app.CFG, {'rememberPairing': True}, clear=False),
            patch.dict(app.STATE, {'console': dict(CONSOLE), 'paired': False, 'pairingStatus': 'unpaired', 'localEdit': False}),
            patch.dict(app.JOB, {'status': 'idle'}),
            patch.dict(app.PAIRING_TMP, {'dir': None}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        app.cleanup_session_pairings()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_status_unpaired_previous_and_paired(self):
        app.refresh_paired()
        self.assertFalse(app.STATE['paired'])
        self.assertEqual(app.STATE['pairingStatus'], 'unpaired')

        # An older firmware pairing in Save Garage reports 'previous'
        old_fw = self.data / 'consoles' / CONSOLE['hostId'] / 'pairing-13600000.bin'
        old_fw.parent.mkdir(parents=True)
        old_fw.write_bytes(b'\x11' * 32)
        app.refresh_paired()
        self.assertFalse(app.STATE['paired'])
        self.assertEqual(app.STATE['pairingStatus'], 'previous')

        # Wrong-size file for current firmware is ignored
        cur_fw = self.data / 'consoles' / CONSOLE['hostId'] / ('pairing-%s.bin' % CONSOLE['firmware'])
        cur_fw.write_bytes(b'\x22' * 16)
        app.refresh_paired()
        self.assertFalse(app.STATE['paired'])
        self.assertEqual(app.STATE['pairingStatus'], 'previous')

        # Valid 32-byte file for current firmware reports 'paired'
        cur_fw.write_bytes(b'\x33' * 32)
        app.refresh_paired()
        self.assertTrue(app.STATE['paired'])
        self.assertEqual(app.STATE['pairingStatus'], 'paired')

    def test_imports_from_garlic_transfer_and_detects_previous_firmware(self):
        gt_old = self.gt / 'pairings' / ('%s-13600000' % CONSOLE['hostId']) / 'pairing-prefix.bin'
        gt_old.parent.mkdir(parents=True)
        gt_old.write_bytes(b'\xaa' * 32)
        app.refresh_paired()
        self.assertEqual((app.STATE['paired'], app.STATE['pairingStatus']), (False, 'previous'))

        gt_cur = self.gt / 'pairings' / ('%s-%s' % (CONSOLE['hostId'], CONSOLE['firmware'])) / 'pairing-prefix.bin'
        gt_cur.parent.mkdir(parents=True)
        gt_cur.write_bytes(b'\xbb' * 32)
        app.refresh_paired()
        self.assertEqual((app.STATE['paired'], app.STATE['pairingStatus']), (True, 'paired'))
        imported = self.data / 'consoles' / CONSOLE['hostId'] / ('pairing-%s.bin' % CONSOLE['firmware'])
        self.assertEqual(imported.read_bytes(), b'\xbb' * 32)

    def test_session_only_mode_uses_temp_dir_and_cleans_up(self):
        # Put a persistent pairing on disk; switching rememberPairing off stops using it without deleting it
        pers = self.data / 'consoles' / CONSOLE['hostId'] / ('pairing-%s.bin' % CONSOLE['firmware'])
        pers.parent.mkdir(parents=True)
        pers.write_bytes(b'\x44' * 32)
        app.refresh_paired()
        self.assertTrue(app.STATE['paired'])

        status, body = post('/api/pair/settings', {'remember': False})
        self.assertEqual(status, 200)
        self.assertFalse(body['rememberPairing'])
        self.assertFalse(body['paired'])
        self.assertEqual(body['pairingStatus'], 'unpaired')
        self.assertTrue(pers.is_file())
        self.assertIsNone(app.PAIRING_TMP['dir'])  # no empty temp dir created until pairing actually runs

        # Write a session-only pairing and verify cleanup removes it
        sess_path = app.prefix_path()
        sess_path.parent.mkdir(parents=True, exist_ok=True)
        sess_path.write_bytes(b'\x55' * 32)
        app.refresh_paired()
        self.assertTrue(app.STATE['paired'])
        tmp_dir = app.PAIRING_TMP['dir']
        self.assertTrue(tmp_dir.is_dir())
        app.cleanup_session_pairings()
        self.assertFalse(tmp_dir.exists())

        # Switching rememberPairing back on sees the saved persistent pairing again
        status, body = post('/api/pair/settings', {'remember': True})
        self.assertEqual(status, 200)
        self.assertTrue(body['rememberPairing'])
        self.assertTrue(body['paired'])
        self.assertEqual(body['pairingStatus'], 'paired')
        cfg = json.loads((self.data / 'config.json').read_text('utf-8'))
        self.assertTrue(cfg['rememberPairing'])

    def test_forget_removes_pairing_without_reimporting_from_garlic_transfer(self):
        gt_cur = self.gt / 'pairings' / ('%s-%s' % (CONSOLE['hostId'], CONSOLE['firmware'])) / 'pairing-prefix.bin'
        gt_cur.parent.mkdir(parents=True)
        gt_cur.write_bytes(b'\x66' * 32)
        app.refresh_paired()
        self.assertTrue(app.STATE['paired'])

        status, body = post('/api/pair/forget')
        self.assertEqual(status, 200)
        self.assertFalse(body['paired'])
        self.assertEqual(body['pairingStatus'], 'unpaired')
        self.assertFalse((self.data / 'consoles' / CONSOLE['hostId'] / ('pairing-%s.bin' % CONSOLE['firmware'])).exists())
        self.assertTrue(gt_cur.is_file())  # GarlicTransfer's own file stays untouched

    def test_guards_busy_no_console_and_bad_request(self):
        status, body = post('/api/pair/settings', {'remember': 'yes'})
        self.assertEqual((status, body['error']), (400, 'bad_request'))
        with patch.dict(app.JOB, {'status': 'running'}):
            self.assertEqual(post('/api/pair/settings', {'remember': False})[1]['error'], 'busy')
            self.assertEqual(post('/api/pair/forget')[1]['error'], 'busy')
        with patch.dict(app.STATE, {'console': None}):
            self.assertEqual(post('/api/pair/forget')[1]['error'], 'no_console')


if __name__ == '__main__':
    unittest.main()
