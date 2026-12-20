# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.1 (branch filecard-157): a file that holds no save says what it is, and a save a download renamed still opens.

Discord, 11 Dec 2026 (threads 1580759420177227867 and 1580725620189565128): Windows players took community saves
from Discord in a browser and got "That file can't be opened here" (xbox_not_a_save). The browser had renamed them
(SARC0000.download, "SARC0000 1", SARC0000_1_1), and some were the page or a link rather than the file; another got a
raw "not an ASAV/SARC save (bad magic)" from a third-party tool on a community NPC save. Save Garage reads a file's
contents, never trusts its name, and now names what a file is instead (xboxsave.not_a_save): empty or cut short (the
download didn't finish), a web page or link, an archive, or an encrypted PS5 save image (Open an encrypted save).

Every file here is a small made-up fixture (synth.py and test_xboxsave.py's own); no corpus save is needed."""
import gzip
import io
import json
import shutil
import struct
import sys
import tarfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import quote
import http.client

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import synth  # noqa: E402,F401  (puts engine/ on the path)
import app  # noqa: E402
import encsave  # noqa: E402
import platforms as P  # noqa: E402
import xboxsave as X  # noqa: E402
from test_platforms import money_jsav  # noqa: E402
from test_xboxsave import KEYS, template  # noqa: E402

UI = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
CODES = ('file_empty', 'file_partial', 'file_web_page', 'file_archive', 'file_ps5_image')
# the names a browser or a copy gave the community saves (and the ones Windows, Chrome and Firefox give a second copy)
RENAMED = ('SARC0000.download', 'SARC0000 1', 'SARC0000_1_1', 'SARC0000 (1)', 'SARC0000-2', 'SARC0000.crdownload',
           'Downloads/SARC0000 (2).bin')


def image(blocks=2):
    """An encrypted PS5 save image as far as the outside shows: the PFS magic at 0x08, whole 64 KiB blocks."""
    b = bytearray(X.PFS_BLOCK * blocks)
    b[8:12] = X.PFS_MAGIC
    return bytes(b)


def zip_of(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def tar_of(name, data):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w') as t:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


HTML = b'<!DOCTYPE html>\n<html lang="en"><head><title>Discord</title></head><body></body></html>'
LINK = b'https://cdn.discordapp.com/attachments/1580759420177227867/1/SARC0000?ex=6759&is=6757'
OTHERS = {
    'empty': (b'', 'file_empty'),
    'html': (HTML, 'file_web_page'),
    'html, BOM and blank lines first': (b'\xef\xbb\xbf\r\n  <html><body>x</body></html>', 'file_web_page'),
    'html, a page in another code page': (b'<HTML><body>caf\xe9 \xe9t\xe9</body></HTML>', 'file_web_page'),
    'a saved link': (LINK, 'file_web_page'),
    'a Windows shortcut': (b'[InternetShortcut]\r\nURL=https://discord.com/channels/1/2\r\n', 'file_web_page'),
    'a single-file web page (mhtml)': (b'MIME-Version: 1.0\r\nContent-Type: multipart/related;', 'file_web_page'),
    'UTF-16 text': ('https://discord.com/x'.encode('utf-16'), 'file_web_page'),
    'plain text': (b'the save is in the next message', 'file_web_page'),
    'RAR': (b'Rar!\x1a\x07\x01\x00' + bytes(64), 'file_archive'),
    '7z': (b"7z\xbc\xaf'\x1c\x00\x04" + bytes(64), 'file_archive'),
    'gzip': (gzip.compress(b'JSAV' + bytes(64)), 'file_archive'),
    'xz': (b'\xfd7zXZ\x00' + bytes(64), 'file_archive'),
    'bzip2': (b'BZh91AY&SY' + bytes(64), 'file_archive'),
    'tar': (tar_of('SARC0000', b'JSAV' + bytes(64)), 'file_archive'),
    'an encrypted PS5 image': (image(), 'file_ps5_image'),
    'an encrypted PS5 image cut short': (image()[:70000], 'file_partial'),
    'the start of an ASAV header': (b'ASAV' + bytes(60), 'file_partial'),
    'the start of a JSAV': (b'JSAV\x03\x00', 'file_partial'),
    'three bytes of a zip': (b'PK\x03', 'file_partial'),
    'something else': (bytes(range(256)) * 4, 'xbox_not_a_save'),
    'JSON save data': (b'{"CodeSaveBlocks": []}', 'platform_json_only'),
}


class WhatItIs(unittest.TestCase):
    def test_each_kind_of_file_is_named_by_its_contents(self):
        for label, (data, code) in OTHERS.items():
            with self.subTest(label):
                self.assertEqual(X.not_a_save(data), code)
                self.assertEqual(X.not_a_save(data, 'SARC0000'), code)     # a save's name changes nothing

    def test_a_browsers_unfinished_download_holding_nothing_known(self):
        junk = bytes(range(256)) * 4
        for name in ('SARC0000.crdownload', 'SARC0000.part', 'C:\\Users\\x\\Downloads\\SARC0000.download', 'x.opdownload'):
            with self.subTest(name):
                self.assertEqual(X.not_a_save(junk, name), 'file_partial')
        self.assertEqual(X.not_a_save(junk, 'SARC0000'), 'xbox_not_a_save')
        self.assertEqual(X.not_a_save(HTML, 'SARC0000.crdownload'), 'file_web_page')   # the contents come first

    def test_detect_says_it_too(self):
        for label, (data, code) in OTHERS.items():
            with self.subTest(label):
                got = X.detect(data)
                self.assertEqual((got['format'], got['supported'], got['why']), ('unknown', False, code))


class Inspect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jsav = money_jsav()
        cls.ps5 = X.encode(cls.jsav, template(), KEYS)

    def test_a_single_file_that_holds_no_save(self):
        for label, (data, code) in OTHERS.items():
            if code == 'file_ps5_image':
                continue
            with self.subTest(label):
                info = P.inspect('SARC0000 1', data)
                self.assertEqual((info['supported'], info['why'], info['saves']), (False, code, []))

    def test_renamed_saves_still_open(self):
        for name in RENAMED:
            with self.subTest(name):
                info = P.inspect(name, self.jsav)
                self.assertEqual((info['kind'], info['supported'], info['why']), ('jsav', True, None))
                self.assertEqual((info['saves'][0]['name'], info['saves'][0]['slot']), ('SARC0000', 'SARC0000'))
                got = P.extract(name, self.jsav, 0, None)
                self.assertEqual((got['jsav'], got['name']), (self.jsav, 'SARC0000'))
                info = P.inspect(name, self.ps5)                    # a container's slot is in its header
                self.assertEqual((info['kind'], info['supported'], info['saves'][0]['slot']), ('asav', True, 'SARC0003'))
        for name in ('memory (1).dat', 'memory_1.dat', 'MEMORY.DAT'):
            with self.subTest(name):
                self.assertEqual(P.inspect(name, self.jsav)['saves'][0]['slot'], 'SARC0015')
        # a name that says no save stays refused (the page asks to rename it); only copy marks are let through
        for name in ('extracted.jsav', 'SARC0000 copy', 'SARC00001', 'my SARC0000'):
            with self.subTest(name):
                self.assertEqual(P.inspect(name, self.jsav)['why'], 'platform_jsav_name')

    def test_a_renamed_zip_opens_as_a_zip(self):
        data = zip_of({'SARC0003': self.jsav})
        for name in ('SARC0000.download', 'saves (1)', 'SARC0000_1_1'):
            with self.subTest(name):
                info = P.inspect(name, data)
                self.assertEqual((info['kind'], info['supported'], [s['slot'] for s in info['saves']]), ('files', True, ['SARC0003']))

    def test_a_download_cut_short(self):
        zipped = zip_of({'SARC0003': self.jsav})
        for label, data in (('ASAV', self.ps5[:len(self.ps5) // 2]), ('ASAV header', self.ps5[:X.HDR - 1]),
                            ('JSAV', self.jsav[:len(self.jsav) // 2]), ('zip', zipped[:len(zipped) // 2])):
            with self.subTest(label):
                info = P.inspect('SARC0000', data)
                self.assertEqual((info['supported'], info['why']), (False, 'file_partial'))
        # a zip that is whole but refused is still platform_bad_zip
        end = zipped[-22:]
        self.assertEqual(P.inspect('x.zip', zipped[:-22] + end[:16] + struct.pack('<I', 5) + end[20:])['why'], 'platform_bad_zip')

    def test_an_encrypted_image_goes_to_open_an_encrypted_save(self):
        for name, images in (('sdimg_SAVEDATASARC0001 (1)', ['sdimg_SAVEDATASARC0001']), ('sdimg_sce_sdmemory.download', ['sdimg_sce_sdmemory']),
                             ('SDIMG_SAVEDATASARC0004_1', ['sdimg_SAVEDATASARC0004']), ('SARC0000 1', [])):
            with self.subTest(name):
                info = P.inspect(name, image())
                self.assertEqual((info['kind'], info['platform'], info['supported'], info['why'], info['images']),
                                 ('enc-image', 'ps5', False, 'file_ps5_image', images))

    def test_open_an_encrypted_save_takes_the_renamed_image_and_names_the_rest(self):
        self.assertEqual(list(encsave.read_upload('sdimg_SAVEDATASARC0001 (1)', image())), ['sdimg_SAVEDATASARC0001'])
        self.assertEqual(list(encsave.read_upload('sdimg_SAVEDATASARC0001', image())), ['sdimg_SAVEDATASARC0001'])
        for data, code in ((HTML, 'file_web_page'), (image()[:70000], 'file_partial'), (OTHERS['RAR'][0], 'file_archive'),
                           (bytes(range(256)), 'enc_not_image')):
            with self.subTest(code):
                with self.assertRaises(encsave.EncSaveError) as e:
                    encsave.read_upload('sdimg_SAVEDATASARC0001', data)
                self.assertEqual(e.exception.code, code)
        with self.assertRaises(encsave.EncSaveError) as e:
            encsave.read_upload('SARC0000 1', image())
        self.assertEqual(e.exception.code, 'enc_bad_name')


class OverTheApi(unittest.TestCase):
    """Open a save file as the page does it: /api/platform/inspect, then /api/platform/open."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (patch.object(app, 'DATA', Path(self.tmp.name)),
                  patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None, 'console': None,
                                         'selectionId': 'x' * 24}),
                  patch.dict(app.JOB, {'status': 'idle'}),
                  patch.dict(app.LOCAL_PREVIOUS, {}, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def call(self, path, body, ctype='application/octet-stream'):
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=60)
        if not isinstance(body, bytes):
            body, ctype = json.dumps(body).encode(), 'application/json'
        c.request('POST', path, body=body, headers={'Content-Type': ctype})
        r = c.getresponse()
        out = r.status, json.loads(r.read())
        c.close()
        return out

    def test_sarc0000_download_with_a_real_save_in_it_opens(self):
        jsav = money_jsav()
        code, info = self.call('/api/platform/inspect?name=' + quote('SARC0000.download'), jsav)
        self.assertEqual((code, info['supported'], info['fileName']), (200, True, 'SARC0000.download'))
        code, st = self.call('/api/platform/open', {'id': info['id'], 'save': 0})
        self.assertEqual(code, 200, st)
        self.assertTrue(st['localEdit'])
        self.assertEqual(st['slots'][0]['file'], 'sdimg_SAVEDATASARC0000')

    def test_a_web_page_says_so(self):
        code, info = self.call('/api/platform/inspect?name=' + quote('SARC0000 1'), HTML)
        self.assertEqual((code, info['supported'], info['why']), (200, False, 'file_web_page'))
        code, e = self.call('/api/platform/open', {'id': info['id'], 'save': 0})
        self.assertEqual((code, e['error']), (409, 'platform_no_such_save'))


def node(body):
    from test_problem_cards import node as run
    return run(body)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Cards(unittest.TestCase):
    def test_each_code_has_its_own_card(self):
        out = node("""console.log(JSON.stringify(%s.map(c => problemOf({code: c}))));""" % json.dumps(list(CODES) + ['xbox_not_a_save']))
        titles = {c: p['title'] for c, p in zip(list(CODES) + ['xbox_not_a_save'], out)}
        self.assertEqual(titles, {'file_empty': 'The download didn’t finish', 'file_partial': 'The download didn’t finish',
                                  'file_web_page': 'This is a web page, not the save', 'file_archive': 'This is an archive, not the save',
                                  'file_ps5_image': 'This is an encrypted PS5 save', 'xbox_not_a_save': 'That file can’t be opened here'})
        for c, p in zip(list(CODES) + ['xbox_not_a_save'], out):
            with self.subTest(c):
                self.assertEqual(p['tone'], 'warn')
                self.assertTrue(p['why'])
                self.assertLessEqual(len(p['steps']), 5)
                text = json.dumps(p, ensure_ascii=False)
                self.assertNotIn('—', text)
                if c != 'file_archive' and c != 'file_ps5_image':
                    self.assertIn('Its name doesn’t matter', text)     # names don't matter, only contents
        self.assertIn('Open an encrypted save', json.dumps(out[CODES.index('file_ps5_image')]))
        self.assertIn('Download the file itself.', json.dumps(out[CODES.index('file_web_page')]))
        self.assertIn('Extract it first.', json.dumps(out[CODES.index('file_archive')]))

    def test_every_new_text_in_every_language(self):
        from test_problem_cards import I18N, between
        tpl = between(I18N, '  const NUM =', '  const SPLIT') + between(I18N, '  const norm =', '  // the units a text') + \
            between(I18N, '  // placeholders numbered', '\n  let lang')
        texts = node(tpl + """const t = new Set();
          const add = s => { if (typeof s === 'string') t.add(renumber(templateOf(s))); };   // as the page looks them up
          for (const c of %s) { add(ERR[c]); const p = PB[c]; add(p.title); for (const s of p.steps) (Array.isArray(s) ? s : [s]).forEach(add); }
          console.log(JSON.stringify([...t]));""" % json.dumps(list(CODES) + ['xbox_not_a_save']))
        self.assertGreater(len(texts), 20)
        self.assertIn('This file is empty: it has {0} bytes. The download didn’t finish, or saved nothing.', texts)
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            with self.subTest(code):
                self.assertEqual([t for t in texts if not d.get(t)], [])
                self.assertEqual([t for t in texts if '—' in d[t]], [])


class Wiring(unittest.TestCase):
    def test_the_page_sends_each_file_the_right_way(self):
        any_file = UI[UI.index('async function openAnyFile('):UI.index('// a folder: only the files a save is made of')]
        self.assertIn("blob ? 'file_empty' : 'platform_no_saves'", any_file)            # an empty file, before it goes up
        self.assertIn("info.kind === 'enc-image' && info.images?.length && !fromEnc", any_file)
        self.assertIn('encFile(blob, info.images[0], true)', any_file)                  # under the name the PS5 gave it


if __name__ == '__main__':
    unittest.main()
