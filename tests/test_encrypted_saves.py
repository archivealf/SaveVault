"""Encrypted PS5 saves (engine/encsave.py and the /api/local-enc/ endpoints, EXPERIMENTAL): for a PS5 that can't use Data
Transfer, a save image copied off the console over FTP is decrypted, edited and encrypted again for the same account.
Offline: the decrypt and the encrypt are a fake backend that writes the folder GarlicSaves gives and records what it is
asked to encrypt, so nothing goes to GarlicSaves or a PS5 worker. Checks what a real PS5 showed on 2 Dec 2026: the
keystone and the rest of sce_sys go back in, the account comes from ACCOUNT_ID (zero for a user never activated for
PSN), and the save's header gets the current time and a checksum that checks out."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # test_xboxsave.py, test_platforms.py

import http.client
import io
import json
import os
import struct
import threading
import time
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import encsave as E
import localworker
import savedit
import xboxsave as X
from test_xboxsave import KEYS, template
from test_platforms import money_jsav

ZERO = '0' * 16
OTHER = 'a1b2c3d4e5f60718'
KEYSTONE = bytes(range(96))
ICON = b'\x89PNG\r\n\x1a\n' + bytes(200)
SMALL = 0x100000                       # a test image: 1 MiB, a whole number of 64 KiB blocks (a real one is 8 or 20 MiB)


def sfo(account=bytes(8), subtitle='(Test) Slam Dunk', title='PPSA38500', mtime=1795098000):
    """A param.sfo laid out as GTA VI's: the same 15 keys in the same order, so ACCOUNT_ID's value sits at 0x1B8 and the
    key name SAVEDATA_BLOCKS covers 0x15C, where app.sfo_fields' '_account' fallback looks when ACCOUNT_ID is zero."""
    params = bytearray(1024)
    struct.pack_into('<Q', params, 0x68, mtime)
    fields = [('ACCOUNT_ID', bytes(account)), ('ATTRIBUTE', bytes(4)), ('CATEGORY', 'sd'), ('DETAIL', ''), ('FORMAT', 'ppr'),
              ('LINEAGE_ID', bytes(16)), ('MAINTITLE', 'GTA VI'), ('PARAMS', bytes(params)), ('SAVEDATA_BLOCKS', bytes(8)),
              ('SAVEDATA_DIRECTORY', 'SAVEDATASARC0003'), ('SAVEDATA_LIST_PARAM', bytes(4)), ('SAVEDATA_REVISION', bytes(16)),
              ('SUBTITLE', subtitle), ('SYSTEM_BLOCKS', bytes(8)), ('TITLE_ID', title)]
    keys, data, index = b'', b'', []
    for k, v in fields:
        raw = v.encode() + b'\0' if isinstance(v, str) else v
        index.append((len(keys), 0x204 if isinstance(v, str) else 0x004, len(raw), len(raw), len(data)))
        keys += k.encode() + b'\0'
        data += raw
    keys += b'\0' * (-len(keys) % 4)
    kt = 20 + 16 * len(index)
    head = struct.pack('<4sIIII', b'\0PSF', 0x101, kt, kt + len(keys), len(index))
    return head + b''.join(struct.pack('<HHIII', *e) for e in index) + keys + data


def image(size=SMALL):
    """An encrypted PFS image as it comes off the PS5: version 2, the PFS magic; the rest stands for the ciphertext."""
    b = bytearray(size)
    struct.pack_into('<Q', b, 0, 2)
    b[8:12] = E.PFS_MAGIC
    b[64:] = bytes((i * 7) & 0xff for i in range(size - 64))
    return bytes(b)


def asav_of(name, jsav):
    """The save in the game's own container, as chives.dat carries it: the Autosave padded to its 2 MiB file."""
    if name == 'sdimg_sce_sdmemory':
        a = X.encode(jsav, template(slot='SARC0015', index=15, autosave=True, title='(Autosave) Gear Up'), KEYS)
        return X.to_ps5_autosave_file(a)
    return X.encode(jsav, template(), KEYS)


class Backend:
    """Stands in for GarlicSaves (or the local worker): decrypt writes the folder GarlicSaves gives, with or without the
    keystone; encrypt keeps what it was given and gives back an image of `out_size` bytes."""

    def __init__(self, jsav, account=bytes(8), keystone=True, out_size=SMALL):
        self.jsav, self.account, self.keystone, self.out_size = jsav, account, keystone, out_size
        self.decrypts, self.encrypts = [], []

    def decrypt(self, image_path, out_dir, on_status=None):
        name = os.path.basename(image_path)
        size = os.path.getsize(image_path)
        self.decrypts.append(name)
        top = pathlib.Path(out_dir) / name
        (top / 'sce_sys').mkdir(parents=True)
        inner = E.inner_name(name)
        (top / inner).write_bytes(self.jsav)
        (top / 'chives.dat').write_bytes(localworker._slayer_wrap(inner, asav_of(name, self.jsav)))
        (top / 'chives.json').write_text(json.dumps({'encrypted_name': name, 'original_image_size_bytes': size}))
        (top / 'sce_sys' / 'param.sfo').write_bytes(sfo(self.account))
        if self.keystone:
            (top / 'sce_sys' / 'keystone').write_bytes(KEYSTONE)
        if name != 'sdimg_sce_sdmemory':
            (top / 'sce_sys' / 'icon0.png').write_bytes(ICON)
        return str(top)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None):
        with zipfile.ZipFile(workspace_zip) as z:
            self.encrypts.append({'account': account_id_hex, 'files': {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}})
        pathlib.Path(out_path).write_bytes(image(self.out_size))
        return out_path


# ---------------------------------------------------------------- the parts, on their own
class Account(unittest.TestCase):
    def test_zero_account_is_read_from_account_id(self):
        raw = sfo(bytes(8))
        self.assertEqual(E.account_of(raw), ZERO)
        with TemporaryDirectory() as d:                 # the fallback the old send-back reads: "SAVEDATA" for zero
            p = pathlib.Path(d, 'param.sfo')
            p.write_bytes(raw)
            self.assertEqual(app.sfo_fields(p)['_account'], '5341564544415441')
            self.assertEqual(app.sfo_fields(p)['ACCOUNT_ID'].hex(), ZERO)

    def test_an_activated_account_in_param_sfo_order(self):
        self.assertEqual(E.account_of(sfo(bytes.fromhex(OTHER))), OTHER)

    def test_no_account_id(self):
        raw = sfo().replace(b'ACCOUNT_ID', b'ACCOUNT_XX')
        with self.assertRaises(E.EncSaveError) as c:
            E.account_of(raw)
        self.assertEqual(c.exception.code, 'enc_no_account')
        with self.assertRaises(E.EncSaveError):
            E.account_of(b'not a param.sfo at all')

    def test_with_account_changes_only_that_field(self):
        raw = sfo(bytes(8))
        out = E.with_account(raw, OTHER.upper())
        self.assertEqual(E.account_of(out), OTHER)
        diff = [i for i in range(len(raw)) if raw[i] != out[i]]
        self.assertTrue(diff and min(diff) >= 0x1b8 and max(diff) < 0x1c0, diff)

    def test_checked_account(self):
        self.assertEqual(E.checked_account(' A1B2C3D4E5F60718 '), OTHER)
        for bad in ('', 'a1b2', 'zz' * 8, None, 12, OTHER + '00'):
            with self.assertRaises(E.EncSaveError):
                E.checked_account(bad)


class HeaderTime(unittest.TestCase):
    def test_time_and_checksum(self):
        asav = X.encode(money_jsav(), template(when=1795098284), KEYS)
        out, when = E.newer_header(asav, now=1800000000)
        self.assertEqual(when, 1800000000)
        h = X.parse_header(out)
        self.assertTrue(h.checksum_ok)
        self.assertEqual(h.time, 1800000000)
        self.assertEqual(len(out), len(asav))
        changed = {i for i in range(len(asav)) if asav[i] != out[i]}
        self.assertTrue(changed <= set(range(X.OFF_TIME, X.OFF_TIME + 8)) | set(range(X.OFF_CHECKSUM, X.OFF_CHECKSUM + 4)), changed)
        self.assertEqual(X.decode(out, KEYS, check_tag=False)[0], money_jsav())     # only the header moved

    def test_never_back_in_time(self):
        asav = X.encode(money_jsav(), template(when=1795098284), KEYS)
        _, when = E.newer_header(asav, now=1700000000)          # this computer's clock behind the save's own time
        self.assertEqual(when, 1795098285)

    def test_a_bad_checksum_is_refused(self):
        asav = bytearray(X.encode(money_jsav(), template(), KEYS))
        asav[X.OFF_CHECKSUM] ^= 1
        with self.assertRaises(E.EncSaveError) as c:
            E.newer_header(bytes(asav))
        self.assertEqual(c.exception.code, 'enc_bad_checksum')

    def test_chives_changes_in_place(self):
        for name in ('sdimg_SAVEDATASARC0003', 'sdimg_sce_sdmemory'):
            inner = E.inner_name(name)
            chives = localworker._slayer_wrap(inner, asav_of(name, money_jsav()))
            out, when = E.newer_chives(chives, now=1800000001)
            self.assertEqual(len(out), len(chives))
            inside = X.unwrap_slayer(out)
            self.assertEqual((X.parse_header(inside).time, X.parse_header(inside).checksum_ok), (1800000001, True))
            self.assertEqual(out[:12 + 4 + len(inner) + 8], chives[:12 + 4 + len(inner) + 8])     # the wrapper as it was
        with self.assertRaises(E.EncSaveError) as c:
            E.newer_chives(b'SLAYER1\0' + bytes(40))
        self.assertEqual(c.exception.code, 'enc_no_template')


class Upload(unittest.TestCase):
    def test_one_image(self):
        got = E.read_upload('PPSA38500/sdimg_SAVEDATASARC0003', image())
        self.assertEqual(list(got), ['sdimg_SAVEDATASARC0003'])

    def test_refusals(self):
        # 1.57.1: text and an image cut short say what they are (file_web_page, file_partial; test_filecard_157)
        for name, data, code in (('save.bin', image(), 'enc_bad_name'), ('sdimg_SAVEDATASARC0003', b'\x01' * SMALL, 'enc_not_image'),
                                 ('sdimg_SAVEDATASARC0003', b'x' * SMALL, 'file_web_page'),
                                 ('sdimg_SAVEDATASARC0003', image()[:SMALL - 1], 'file_partial'),
                                 ('SARC0003', money_jsav(), 'enc_decrypted'),
                                 ('memory.dat', asav_of('sdimg_sce_sdmemory', money_jsav()), 'enc_decrypted'),
                                 ('sdimg_SAVEDATASARC0003', b'', 'enc_too_big')):
            with self.subTest(name=name, code=code), self.assertRaises(E.EncSaveError) as c:
                E.read_upload(name, data)
            self.assertEqual(c.exception.code, code)

    def zip_of(self, files):
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            for n, d in files.items():
                z.writestr(n, d)
        return b.getvalue()

    def test_a_zip_of_the_title_folder(self):
        got = E.read_upload('PPSA38500.zip', self.zip_of({
            'PPSA38500/sdimg_sce_sdmemory': image(), 'PPSA38500/sdimg_SAVEDATASARC0001': image(),
            'PPSA38500/sdimg_SAVEDATAPlayer': image(), 'PPSA38500/sdimg_SAVEDATASARC0000': image()}))
        self.assertEqual(list(got), ['sdimg_SAVEDATASARC0000', 'sdimg_SAVEDATASARC0001', 'sdimg_sce_sdmemory'])

    def test_zip_refusals(self):
        for files, code in (({'a/sdimg_SAVEDATAPlayer': image()}, 'enc_none'),
                            ({'x/SARC0003': money_jsav(), 'x/sce_sys/param.sfo': sfo()}, 'enc_decrypted'),
                            ({'a/sdimg_SAVEDATASARC0001': image(), 'b/sdimg_SAVEDATASARC0001': image()}, 'enc_two_copies'),
                            ({'a/sdimg_SAVEDATASARC0001': b'not an image'}, 'enc_not_image')):
            with self.subTest(code=code), self.assertRaises(E.EncSaveError) as c:
                E.read_upload('saves.zip', self.zip_of(files))
            self.assertEqual(c.exception.code, code)


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.backend = Backend(money_jsav())

    def source(self, name='sdimg_SAVEDATASARC0003'):
        return pathlib.Path(self.backend.decrypt(str(self.write(name)), str(self.root / 'dec')))

    def write(self, name):
        p = self.root / name
        p.write_bytes(image())
        return p

    def test_sce_sys_and_layout_kept(self):
        src = self.source()
        edited = money_jsav(cash=999)
        z, made = E.build_workspace(str(src), 'sdimg_SAVEDATASARC0003', edited, ZERO, str(self.root / 'work'), now=1800000000)
        with zipfile.ZipFile(z) as zf:
            files = {i.filename: zf.read(i) for i in zf.infolist()}
        top = 'sdimg_SAVEDATASARC0003/'
        self.assertEqual(sorted(files), [top + n for n in ('SARC0003', 'chives.dat', 'chives.json', 'sce_sys/icon0.png',
                                                           'sce_sys/keystone', 'sce_sys/param.sfo')])
        self.assertEqual(files[top + 'sce_sys/keystone'], KEYSTONE)
        self.assertEqual(files[top + 'sce_sys/param.sfo'], (src / 'sce_sys' / 'param.sfo').read_bytes())
        self.assertEqual(files[top + 'sce_sys/icon0.png'], ICON)
        self.assertEqual(files[top + 'chives.json'], (src / 'chives.json').read_bytes())
        self.assertEqual(files[top + 'SARC0003'], edited)
        h = X.parse_header(X.unwrap_slayer(files[top + 'chives.dat']))
        self.assertEqual((h.time, h.checksum_ok), (1800000000, True))
        self.assertEqual(made, {'time': 1800000000, 'account': ZERO, 'accountChanged': False,
                                'allocation': {'status': 'unchecked', 'why': 'param.sfo gives no block counts'}})
        self.assertEqual((src / 'SARC0003').read_bytes(), money_jsav())          # the kept source is left as it was

    def test_another_account_goes_into_param_sfo(self):
        src = self.source()
        z, made = E.build_workspace(str(src), 'sdimg_SAVEDATASARC0003', money_jsav(), OTHER, str(self.root / 'work'))
        with zipfile.ZipFile(z) as zf:
            self.assertEqual(E.account_of(zf.read('sdimg_SAVEDATASARC0003/sce_sys/param.sfo')), OTHER)
        self.assertTrue(made['accountChanged'])

    def test_no_keystone_no_workspace(self):
        self.backend.keystone = False
        src = self.source()
        with self.assertRaises(E.EncSaveError) as c:
            E.build_workspace(str(src), 'sdimg_SAVEDATASARC0003', money_jsav(), ZERO, str(self.root / 'work'))
        self.assertEqual(c.exception.code, 'enc_no_keystone')
        (src / 'sce_sys' / 'keystone').write_bytes(bytes(95))                     # a keystone is 96 bytes
        self.assertEqual(E.sce_sys_problem(str(src)), 'enc_no_keystone')

    def test_result_size(self):
        p = self.root / 'out'
        p.write_bytes(image())
        E.check_result(str(p), SMALL)
        with self.assertRaises(E.EncSaveError) as c:
            E.check_result(str(p), 2 * SMALL)
        self.assertEqual(c.exception.code, 'enc_size_changed')


class LocalWorkerCodec(unittest.TestCase):
    """The local worker turns the edited JSAV back into the game's container: an Autosave is padded to its 2 MiB file."""

    def test_autosave_padded_to_2_mib(self):
        jsav = money_jsav()
        with TemporaryDirectory() as d:
            raw = asav_of('sdimg_sce_sdmemory', jsav)
            pathlib.Path(d, 'memory.dat').write_bytes(money_jsav(cash=42))
            pathlib.Path(d, 'chives.dat').write_bytes(localworker._slayer_wrap('memory.dat', raw))
            localworker._encode_dir(d, KEYS)
            out = pathlib.Path(d, 'memory.dat').read_bytes()
            self.assertEqual(len(out), X.PS5_AUTOSAVE_SIZE)
            self.assertEqual(X.decode(out, KEYS)[0], money_jsav(cash=42))
            self.assertFalse(pathlib.Path(d, 'chives.dat').exists())

    def test_manual_save_not_padded(self):
        with TemporaryDirectory() as d:
            pathlib.Path(d, 'SARC0003').write_bytes(money_jsav(cash=42))
            pathlib.Path(d, 'chives.dat').write_bytes(localworker._slayer_wrap('SARC0003', asav_of('x', money_jsav())))
            localworker._encode_dir(d, KEYS)
            out = pathlib.Path(d, 'SARC0003').read_bytes()
            self.assertEqual(X.parse_header(out).end, len(out))

    def test_decrypt_params(self):
        self.assertEqual(localworker.DECRYPT_PARAMS, {'include_sce_sys': True})


# ---------------------------------------------------------------- the endpoints, end to end
class Api(unittest.TestCase):
    NAME = 'sdimg_SAVEDATASARC0003'

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.backend = Backend(money_jsav())
        for p in (patch.object(app, 'DATA', pathlib.Path(self.tmp.name)),
                  patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None, 'encrypted': None,
                                         'console': None, 'selectionId': 'x' * 24}),
                  patch.dict(app.JOB, {'status': 'idle', 'id': 0, 'log': []}),
                  patch.dict(app.LOCAL_PREVIOUS, {}, clear=True),
                  patch.object(app, 'enc_backend', lambda: self.backend)):
            p.start()
            self.addCleanup(p.stop)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=60)
        headers = {}
        if body is not None:
            if isinstance(body, bytes):
                headers['Content-Type'] = 'application/octet-stream'
            else:
                body, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
        c.request(method, path, body=body, headers=headers)
        r = c.getresponse()
        data = r.read()
        self.headers = dict(r.getheaders())
        c.close()
        return r.status, (json.loads(data) if r.getheader('Content-Type', '').startswith('application/json') else data)

    def wait(self):
        end = time.time() + 30
        while app.JOB['status'] == 'running' and time.time() < end:
            time.sleep(0.02)
        return dict(app.JOB)

    def opened(self, name=None, data=None):
        name = name or self.NAME
        code, up = self.call('POST', '/api/local-enc/inspect?name=PPSA38500%2F' + name, data or image())
        self.assertEqual(code, 200, up)
        self.assertEqual([s['name'] for s in up['saves']], [name])
        code, out = self.call('POST', '/api/local-enc/open', {'id': up['id'], 'name': name})
        self.assertEqual(code, 200, out)
        return self.wait()

    def export(self, **body):
        code, out = self.call('POST', '/api/local-enc/export', dict(body, selectionId=app.STATE['selectionId']))
        if code != 200:
            return code, out
        return code, self.wait()

    def test_round_trip(self):
        job = self.opened()
        self.assertEqual((job['status'], job['stage']), ('done', 'enc_opened'), job.get('error'))
        st = self.call('GET', '/api/state')[1]
        self.assertTrue(st['localEdit'])
        self.assertEqual({k: st['encrypted'][k] for k in ('name', 'inner', 'size', 'account', 'titleId', 'export')},
                         {'name': self.NAME, 'inner': 'SARC0003', 'size': SMALL, 'account': ZERO, 'titleId': 'PPSA38500', 'export': None})
        self.assertEqual(st['slots'][0]['subtitle'], '(Test) Slam Dunk')
        self.assertEqual(st['slots'][0]['savedAt'], time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(1795098000)))   # param.sfo's
        sess = pathlib.Path(app.STATE['session'])
        (sess / 'edited').mkdir()
        edited = money_jsav(cash=999)
        (sess / 'edited' / 'SARC0003').write_bytes(edited)          # the edits as job_patch saves them for a local file
        before = int(time.time())
        code, job = self.export()
        self.assertEqual((code, job['status'], job['stage']), (200, 'done', 'enc_exported'), job.get('error'))
        sent = self.backend.encrypts[-1]
        self.assertEqual(sent['account'], ZERO)                     # param.sfo's ACCOUNT_ID, never "SAVEDATA"
        top = self.NAME + '/'
        self.assertEqual(sent['files'][top + 'sce_sys/keystone'], KEYSTONE)
        self.assertEqual(sent['files'][top + 'sce_sys/icon0.png'], ICON)
        self.assertEqual(sent['files'][top + 'sce_sys/param.sfo'], sfo())
        self.assertEqual(sent['files'][top + 'SARC0003'], edited)
        h = X.parse_header(X.unwrap_slayer(sent['files'][top + 'chives.dat']))
        self.assertTrue(h.checksum_ok)
        self.assertGreaterEqual(h.time, before)
        exp = app.STATE['encrypted']['export']
        self.assertEqual((exp['size'], exp['account'], exp['upToDate']), (SMALL, ZERO, True))
        code, data = self.call('GET', '/api/local-enc/download?selectionId=' + app.STATE['selectionId'])
        self.assertEqual((code, data), (200, image()))
        self.assertIn('filename="%s"' % self.NAME, self.headers['Content-Disposition'])
        (sess / 'edited' / 'SARC0003').write_bytes(money_jsav(cash=1000))     # saved again: the export is out of date
        with app.LOCK:
            app.enc_refresh()
        self.assertFalse(app.STATE['encrypted']['export']['upToDate'])

    def test_account_given(self):
        self.opened()
        code, out = self.export(account='nope')
        self.assertEqual((code, out['error']), (409, 'enc_bad_account'))
        code, job = self.export(account=OTHER.upper())
        self.assertEqual(job['status'], 'done', job.get('error'))
        sent = self.backend.encrypts[-1]
        self.assertEqual(sent['account'], OTHER)
        self.assertEqual(E.account_of(sent['files'][self.NAME + '/sce_sys/param.sfo']), OTHER)

    def test_no_keystone_is_refused_at_open(self):
        self.backend.keystone = False
        job = self.opened()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_no_keystone'))
        self.assertFalse(app.STATE['localEdit'])

    def test_wrong_size_back_is_refused(self):
        self.opened()
        self.backend.out_size = 2 * SMALL
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_size_changed'))
        code, out = self.call('GET', '/api/local-enc/download?selectionId=' + app.STATE['selectionId'])
        self.assertEqual((code, out['error']), (409, 'enc_no_export'))

    def test_autosave_too_big(self):
        job = self.opened('sdimg_sce_sdmemory')
        self.assertEqual(job['status'], 'done', job.get('error'))
        sess = pathlib.Path(app.STATE['session'])
        (sess / 'edited').mkdir()
        (sess / 'edited' / 'memory.dat').write_bytes(bytes(savedit.AUTOSAVE_MAX + 1))
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'save_autosave_too_big'))
        self.assertEqual(self.backend.encrypts, [])

    def test_reopened_from_the_list_can_still_export(self):
        self.opened()
        sess = pathlib.Path(app.STATE['session'])
        (sess / 'edited').mkdir()
        (sess / 'edited' / 'SARC0003').write_bytes(money_jsav(cash=5))
        self.call('POST', '/api/local-close', {'selectionId': app.STATE['selectionId']})
        self.assertFalse(app.STATE['localEdit'])
        self.assertIsNone(app.STATE['encrypted'])
        files = self.call('GET', '/api/local-library')[1]['files']
        self.assertEqual([(f['name'], f['encrypted']) for f in files], [('SARC0003', True)])
        code, st = self.call('POST', '/api/local-reopen', {'id': files[0]['id']})
        self.assertEqual(code, 200, st)
        self.assertEqual(st['encrypted']['account'], ZERO)
        _, job = self.export()
        self.assertEqual(job['status'], 'done', job.get('error'))
        self.assertEqual(self.backend.encrypts[-1]['files'][self.NAME + '/SARC0003'], money_jsav(cash=5))

    def test_upload_refusals(self):
        code, out = self.call('POST', '/api/local-enc/inspect?name=renamed.bin', image())
        self.assertEqual((code, out['error']), (409, 'enc_bad_name'))
        code, out = self.call('POST', '/api/local-enc/inspect?name=SARC0003', money_jsav())
        self.assertEqual((code, out['error']), (409, 'enc_decrypted'))
        code, out = self.call('POST', '/api/local-enc/open', {'id': 'f' * 24, 'name': self.NAME})
        self.assertEqual((code, out['error']), (409, 'enc_no_upload'))
        code, out = self.call('POST', '/api/local-enc/export', {'selectionId': 'x' * 24})
        self.assertEqual((code, out['error']), (409, 'selection_changed'))


class NeedsSignIn(unittest.TestCase):
    def test_no_sign_in_and_no_worker(self):
        with patch.object(app.G, 'key', None), patch.object(app, '_CRYPTO_FALLBACK', None):
            self.assertFalse(app.enc_crypto_ready())
            with self.assertRaises(app.Fail) as c:
                app.enc_backend()
            self.assertEqual(c.exception.code, 'not_signed_in')

    def test_worker_alone(self):
        w = object()
        with patch.object(app.G, 'key', None), patch.object(app, '_CRYPTO_FALLBACK', w):
            self.assertTrue(app.enc_crypto_ready())
            self.assertIs(app.enc_backend(), w)


if __name__ == '__main__':
    unittest.main()
