"""The /api/xbox/ endpoints (EXPERIMENTAL Xbox-format saves): a real server on this computer, a data folder of its
own and made-up key values (the game's are never part of Save Garage)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py and test_xboxsave.py

import hashlib
import http.client
import io
import json
import os
import struct
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import money
import savedit
import xboxsave as X
from test_xboxsave import KEYS, sample_jsav, template, tool_text


class XboxApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jsav = sample_jsav()
        cls.ps5 = X.encode(cls.jsav, template(), KEYS)
        cls.xbox = X.convert(cls.ps5, KEYS, X.XBOX)

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (patch.object(app, 'DATA', pathlib.Path(self.tmp.name)),
                  patch.dict(app.STATE, {'session': None, 'slots': []}),
                  patch.dict(app.JOB, {'status': 'idle'})):
            p.start()
            self.addCleanup(p.stop)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def with_keys(self):
        p = patch.object(app, 'xbox_keys', return_value=KEYS)
        p.start()
        self.addCleanup(p.stop)

    def call(self, method, path, body=None, ctype='application/octet-stream', length=None):
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=120)
        headers = {}
        if body is not None:
            headers['Content-Type'] = ctype
        if length is not None:
            headers['Content-Length'] = str(length)
        c.request(method, path, body=body, headers=headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        if r.getheader('Content-Type', '').startswith('application/json'):
            return r.status, json.loads(data)
        return r.status, data

    def zipped(self, data):
        z = zipfile.ZipFile(io.BytesIO(data))
        return {n: z.read(n) for n in z.namelist()}

    def test_status_says_experimental_and_not_tested(self):
        code, s = self.call('GET', '/api/xbox/status')
        self.assertEqual(code, 200)
        self.assertEqual((s['experimental'], s['tested'], s['keys'], s['imports']), (True, False, False, []))
        self.assertEqual(s['maxBytes'], 32 * 1024 * 1024)

    def test_inspect_needs_no_key_and_keeps_nothing(self):
        code, d = self.call('POST', '/api/xbox/inspect', self.xbox)
        self.assertEqual((code, d['format'], d['platform'], d['slot'], d['supported']), (200, 'asav', 'xbox', 'SARC0003', True))
        self.assertEqual(self.call('POST', '/api/xbox/inspect', self.jsav)[1]['format'], 'jsav')
        self.assertFalse((pathlib.Path(self.tmp.name) / 'xbox').exists())

    def test_uploads_are_raw_bytes_within_the_limit(self):
        self.assertEqual(self.call('POST', '/api/xbox/inspect', self.xbox, ctype='application/json'),
                         (409, {'error': 'xbox_bad_upload', 'detail': 'application/octet-stream, 1 to 33554432 bytes'}))
        self.assertEqual(self.call('POST', '/api/xbox/inspect', b'')[1]['error'], 'xbox_bad_upload')
        self.assertEqual(self.call('POST', '/api/xbox/import', b'x', length=32 * 1024 * 1024 + 1)[1]['error'],
                         'xbox_bad_upload')

    def test_import_needs_the_key_values(self):
        self.assertEqual(self.call('POST', '/api/xbox/import', self.xbox)[1]['error'], 'xbox_keys_missing')

    def test_import_then_export_unchanged_and_edited(self):
        self.with_keys()
        code, info = self.call('POST', '/api/xbox/import', self.xbox)
        self.assertEqual(code, 200, info)
        self.assertEqual((info['name'], info['slot'], info['platform'], info['title'], info['experimental'], info['tested']),
                         ('SARC0003', 'SARC0003', 'xbox', '(Test) Slam Dunk', True, False))
        self.assertEqual(info['ps5'], {'subtitle': '(Test) Slam Dunk', 'listParam': struct.pack('<I', 0x001ca430).hex()})
        self.assertEqual(self.call('GET', '/api/xbox/jsav?id=' + info['id']), (200, self.jsav))
        self.assertEqual([i['id'] for i in self.call('GET', '/api/xbox/status')[1]['imports']], [info['id']])

        code, z = self.call('POST', '/api/xbox/export?id=' + info['id'])        # unchanged: the blob as it came
        files = self.zipped(z)
        self.assertEqual(sorted(files), ['README.txt', 'SARC0003/Save Game Data', 'SARC0003/Save Game Header'])
        self.assertEqual(files['SARC0003/Save Game Data'], self.xbox)
        self.assertTrue(X.check_save_game_header(files['SARC0003/Save Game Header'], self.xbox))
        self.assertIn(b'EXPERIMENTAL: NOT TESTED ON AN XBOX', files['README.txt'])

        groups, _ = savedit.stat_rows(savedit.section(self.jsav, money.SEC_STAT))
        G = groups['$0x085ee24c']
        edited, _ = savedit.apply(self.jsav, {'stats': [{'group': '$0x085ee24c', 'row': 0, 'base': G['base'][0],
                                                         'qual': G['qual'][0], 'owner': G['owner'][0],
                                                         'value': G['value'][0], 'newValue': 99}]})
        code, z = self.call('POST', '/api/xbox/export?id=' + info['id'], edited)
        files = self.zipped(z)
        data = files['SARC0003/Save Game Data']
        jsav, h = X.decode(data, KEYS)
        self.assertEqual((code, jsav, h.version, h.title, h.slot), (200, edited, X.XBOX, '(Test) Slam Dunk', 'SARC0003'))
        self.assertTrue(X.check_save_game_header(files['SARC0003/Save Game Header'], data))

    def test_a_ps5_container_or_chives_dat_imports_too(self):
        self.with_keys()
        wrapped = b'SLAYER1\0' + struct.pack('<II', 1, 8) + b'SARC0003' + struct.pack('<Q', len(self.ps5)) + self.ps5
        code, info = self.call('POST', '/api/xbox/import', wrapped)
        self.assertEqual((code, info['platform'], info['source']), (200, 'ps5', 'slayer'))
        code, z = self.call('POST', '/api/xbox/export?id=' + info['id'])         # converted 1 to 1
        self.assertEqual(self.zipped(z)['SARC0003/Save Game Data'], self.xbox)

    def test_what_it_refuses(self):
        self.with_keys()
        self.assertEqual(self.call('POST', '/api/xbox/import', self.jsav)[1]['error'], 'xbox_already_decoded')
        self.assertEqual(self.call('POST', '/api/xbox/import', bytes(range(256)))[1]['error'], 'xbox_not_a_save')
        self.assertEqual(self.call('POST', '/api/xbox/import', b'hello')[1]['error'], 'file_web_page')     # 1.57.1: text
        self.assertEqual(self.call('POST', '/api/xbox/import', X.save_game_header(self.xbox))[1]['error'],
                         'xbox_header_blob_only')
        flipped = bytearray(self.xbox)
        flipped[-1] ^= 1
        self.assertEqual(self.call('POST', '/api/xbox/import', bytes(flipped))[1]['error'], 'xbox_bad_tag')
        self.assertEqual(self.call('POST', '/api/xbox/export?id=0123456789abcdef01234567')[1]['error'], 'xbox_no_import')
        self.assertEqual(self.call('POST', '/api/xbox/export?id=../../x')[1]['error'], 'xbox_no_import')
        self.assertEqual(self.call('GET', '/api/xbox/jsav?id=')[1]['error'], 'xbox_no_import')
        self.assertEqual(self.call('POST', '/api/xbox/export')[1]['error'], 'bad_request')
        self.assertEqual(self.call('GET', '/api/xbox/nothing')[0], 404)

    def test_export_a_slot_of_the_ps5_download(self):
        self.with_keys()
        sess = pathlib.Path(self.tmp.name) / 'consoles' / 'C0151B94DE35' / 'sessions' / '20261129-120000'
        top = sess / 'dec' / 'sdimg_SAVEDATASARC0003'
        top.mkdir(parents=True)
        (top / 'SARC0003').write_bytes(self.jsav)
        (top / 'chives.dat').write_bytes(b'SLAYER1\0' + struct.pack('<II', 1, 8) + b'SARC0003' +
                                         struct.pack('<Q', len(self.ps5)) + self.ps5)
        slot = {'file': 'sdimg_SAVEDATASARC0003', 'inner': 'SARC0003', 'dir': str(top), 'modified': False}
        app.STATE.update(session=str(sess), slots=[slot])
        code, z = self.call('POST', '/api/xbox/export?slot=sdimg_SAVEDATASARC0003')
        self.assertEqual(code, 200)
        self.assertEqual(self.zipped(z)['SARC0003/Save Game Data'], self.xbox)      # the game's own bytes, 1 to 1

        edited = sample_jsav(extra=3)                                                  # Save Garage edited the slot
        mod = sess / 'mod' / 'sdimg_SAVEDATASARC0003'
        mod.mkdir(parents=True)
        (mod / 'SARC0003').write_bytes(edited)
        slot['modified'] = True
        code, z = self.call('POST', '/api/xbox/export?slot=sdimg_SAVEDATASARC0003')
        self.assertEqual(X.decode(self.zipped(z)['SARC0003/Save Game Data'], KEYS)[0], edited)

        (top / 'SARC0003').write_bytes(sample_jsav(extra=9))                           # chives.dat holds another save
        slot['modified'] = False
        self.assertEqual(self.call('POST', '/api/xbox/export?slot=sdimg_SAVEDATASARC0003')[1]['error'],
                         'xbox_container_mismatch')
        app.JOB['status'] = 'running'
        self.assertEqual(self.call('POST', '/api/xbox/export?slot=sdimg_SAVEDATASARC0003')[1]['error'], 'busy')
        app.JOB['status'] = 'idle'
        self.assertEqual(self.call('POST', '/api/xbox/export?slot=nope')[1]['error'], 'no_slot')

    def test_key_file_install_forget_and_fetch(self):
        text = tool_text(KEYS).encode()
        with patch.object(X, 'KEYS_FINGERPRINT', X.keys_fingerprint(KEYS)):
            code, s = self.call('POST', '/api/xbox/keys', text)
            self.assertEqual((code, s['keys']), (200, True))
            stored = pathlib.Path(self.tmp.name) / 'xbox' / 'keys.json'
            if os.name != 'nt':
                self.assertEqual(stored.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(text, stored.read_bytes())                    # only the four values are kept
            self.assertEqual(self.call('POST', '/api/xbox/keys', b'{"forget": true}', ctype='application/json')[1]['keys'],
                             False)
            with patch.object(X, 'KEYS_SOURCE_SHA256', hashlib.sha256(text).hexdigest()), \
                    patch.object(app.updater.Fetcher, 'get', return_value=text) as get:
                code, s = self.call('POST', '/api/xbox/keys', b'{"fetch": true}', ctype='application/json')
                self.assertEqual((code, s['keys']), (200, True))
                self.assertEqual(get.call_args[0][0], X.KEYS_SOURCE_URL)
            with patch.object(app.updater.Fetcher, 'get', return_value=text + b'#'):
                self.assertEqual(self.call('POST', '/api/xbox/keys', b'{"fetch": true}', ctype='application/json')[1]['error'],
                                 'xbox_keys_unknown')
        self.assertEqual(self.call('POST', '/api/xbox/keys', text)[1]['error'], 'xbox_keys_unknown')   # not the game's
        self.assertEqual(self.call('POST', '/api/xbox/keys', b'{}', ctype='application/json')[1]['error'], 'bad_request')

    def test_key_download_user_agent_retries_and_surfaces_the_error(self):
        """GitHub #209: the key-file download sends Save Garage's own User-Agent (so GitHub does not turn curl away),
        retries a transient network failure, and surfaces the exact underlying error for Show details."""
        text = tool_text(KEYS).encode()
        Err = app.updater.UpdateError
        ua, gets = [], []

        class FakeFetcher:
            script = []

            def __init__(self, proxy='', curl=None, user_agent=None):
                ua.append(user_agent)

            def get(self, url, limit, timeout, accept='*/*', **kw):
                gets.append((url, limit, accept))
                step = FakeFetcher.script.pop(0)
                if isinstance(step, Exception):
                    raise step
                return step

        def fetch():
            return self.call('POST', '/api/xbox/keys', b'{"fetch": true}', ctype='application/json')

        with patch.object(X, 'KEYS_FINGERPRINT', X.keys_fingerprint(KEYS)), \
                patch.object(X, 'KEYS_SOURCE_SHA256', hashlib.sha256(text).hexdigest()), \
                patch.object(app.updater, 'Fetcher', FakeFetcher), \
                patch.object(app, 'XBOX_KEYS_BACKOFF', 0):
            # a transient network failure is tried again, then the valid file is kept
            FakeFetcher.script = [Err('network', 'curl exit 7: connection refused'), text]
            code, s = fetch()
            self.assertEqual((code, s['keys']), (200, True))
            self.assertEqual(len(gets), 2)                                  # one retry after the transient failure
            self.assertEqual(gets[0][0], X.KEYS_SOURCE_URL)
            self.assertEqual(len(ua), 1)                                    # one fetcher, reused across the attempts
            self.assertTrue(ua[0].startswith('SaveGarage/') and app.VERSION in ua[0])   # a proper User-Agent (#190)
            self.call('POST', '/api/xbox/keys', b'{"forget": true}', ctype='application/json')
            # a persistent network failure: tried XBOX_KEYS_TRIES times, then the exact curl error is surfaced
            del gets[:]
            FakeFetcher.script = [Err('network', 'curl exit 6: could not resolve host') for _ in range(app.XBOX_KEYS_TRIES)]
            code, s = fetch()
            self.assertEqual((code, s['error'], s['detail']), (409, 'xbox_keys_download', 'curl exit 6: could not resolve host'))
            self.assertEqual(len(gets), app.XBOX_KEYS_TRIES)
            # an oversized download is not a transient failure: no retry, and its reason is surfaced
            del gets[:]
            FakeFetcher.script = [Err('too_large', 'over 262144 bytes')]
            code, s = fetch()
            self.assertEqual((s['error'], s['detail']), ('xbox_keys_download', 'over 262144 bytes'))
            self.assertEqual(len(gets), 1)
            # the right file after the earlier failures is still accepted
            del gets[:]
            FakeFetcher.script = [text]
            self.assertEqual(fetch()[1]['keys'], True)

    def test_other_computers_are_refused_even_when_allowed(self):
        h = app.H.__new__(app.H)                       # a request from the home network, which SAVEGARAGE_ALLOW may let in
        h.client_address = ('192.168.1.20', 50000)
        h.request_version, h.requestline, h.command = 'HTTP/1.0', 'GET /api/xbox/status HTTP/1.0', 'GET'
        h.wfile = io.BytesIO()
        h._xbox('GET', urlsplit('/api/xbox/status'))
        self.assertIn(b' 403 ', h.wfile.getvalue().split(b'\r\n', 1)[0] + b' ')


if __name__ == '__main__':
    unittest.main()
