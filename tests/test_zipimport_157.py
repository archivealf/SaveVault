"""1.57.0: importing a .zip said "no story save" (minijar) and nothing more. Every zip layout a player may have, made
here from synthetic saves (no real save in any test):

- a nested top folder, Windows backslash paths, a Mac's __MACOSX/ and ._ files, names in another case (SDIMG_, sarc0003);
- a PS5 save folder export (sdimg_SAVEDATASARCnnnn/SARCnnnn with sce_sys/param.sfo and chives.dat, sdimg_sce_sdmemory/
  memory.dat), and the same under a PS5/SAVEDATA/<user>/<title>/ USB-style folder;
- a zip of the encrypted images instead (Open a save file hands it to Open an encrypted save), and a zip of decrypted
  saves given to Open an encrypted save (it goes the other way);
- a zip with no story save says how many files it found and their names, and what a story save is called."""
import email.message
import io
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from test_platforms import money_jsav, profile_entries, xbox_of, raw_zip   # noqa: E402  (synthetic saves; engine/ on the path)
from test_encrypted_saves import image                                    # noqa: E402
import platforms as P                                                     # noqa: E402
import encsave as E                                                       # noqa: E402

JSAV = money_jsav()


def zip_of(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in entries:
            z.writestr(k, v)
    return buf.getvalue()


def backslash_zip(entries):
    """A zip as some Windows tools write it: folder\\file names, kept as they are (ZipInfo's constructor would not)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in entries:
            info = zipfile.ZipInfo('placeholder')
            info.filename = k
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, v)
    return buf.getvalue()


def ps5_folder(top='PPSA01547/'):
    """A decrypted PS5 save folder as Garlic Save Manager exports it: a manual save and the Autosave."""
    return [(top + 'sdimg_SAVEDATASARC0003/SARC0003', JSAV),
            (top + 'sdimg_SAVEDATASARC0003/sce_sys/param.sfo', b'not an sfo'),
            (top + 'sdimg_sce_sdmemory/memory.dat', JSAV)]


class DecryptedLayouts(unittest.TestCase):
    def opens(self, zb, want=('SARC0003', 'memory.dat'), kind='ps5-zip'):
        info = P.inspect('saves.zip', zb)
        self.assertEqual((info['kind'], info['why']), (kind, None), info)
        names = [s['name'] for s in info['saves']]
        self.assertEqual(sorted(names), sorted(want))
        for i in range(len(names)):
            self.assertEqual(P.extract('saves.zip', zb, i, None)['jsav'], JSAV)
        return info

    def test_the_export_as_it_comes(self):
        self.opens(zip_of(ps5_folder()))

    def test_a_nested_top_folder(self):
        self.opens(zip_of(ps5_folder('My GTA saves/backup 2026-12-01/PPSA01547/')))

    def test_windows_backslash_paths(self):
        entries = [(k.replace('/', '\\'), v) for k, v in ps5_folder('Saves/PPSA01547/')] + [('Saves\\', b'')]
        zb = backslash_zip(entries)
        self.assertIn('\\', zipfile.ZipFile(io.BytesIO(zb)).infolist()[0].orig_filename)     # the fixture kept them
        self.opens(zb)

    def test_backslash_cant_leave_the_folder(self):
        for name in ('PPSA01547\\..\\..\\evil', 'a\\CON\\SARC0003'):
            with self.subTest(name=name):
                self.assertEqual(P.inspect('x.zip', raw_zip(name, JSAV))['why'], 'platform_bad_zip')

    def test_a_usb_style_folder(self):
        self.opens(zip_of(ps5_folder('PS5/SAVEDATA/1a2b3c4d5e6f7a8b/PPSA01547/')))

    def test_mac_junk_is_left_out(self):
        junk = [('__MACOSX/PPSA01547/sdimg_SAVEDATASARC0003/._SARC0003', b'\0\x05\x16\x07' + bytes(60)),
                ('__MACOSX/PPSA01547/sdimg_sce_sdmemory/._memory.dat', b'\0\x05\x16\x07' + bytes(60)),
                ('PPSA01547/.DS_Store', b'\0\0\0\1Bud1' + bytes(32))]
        self.opens(zip_of(ps5_folder() + junk))

    def test_a_mac_zip_of_a_victory_profile(self):
        # until 1.57.0 __MACOSX/ made it "saves in two places" (platform_bad_zip)
        entries = profile_entries({'SARC0003': xbox_of(JSAV, 'SARC0003')})
        zb = zip_of([(k, v) for k, v in entries.items()]
                    + [('__MACOSX/' + k.rsplit('/', 1)[0] + '/._' + k.rsplit('/', 1)[1], b'\0\x05\x16\x07')
                       for k in entries if not k.endswith('/')])
        info = P.inspect('export.zip', zb)
        self.assertEqual((info['kind'], info['why'], [s['slot'] for s in info['saves']]), ('profile', None, ['SARC0003']))

    def test_other_case(self):
        info = self.opens(zip_of([('ppsa01547/SDIMG_SAVEDATASARC0003/sarc0003', JSAV), ('ppsa01547/SDIMG_SCE_SDMEMORY/MEMORY.DAT', JSAV)]))
        self.assertEqual(sorted(s['slot'] for s in info['saves']), ['SARC0003', 'SARC0015'])

    def test_loose_files_and_no_sdimg_folders(self):
        self.opens(zip_of([('GTA/SARC0003', JSAV), ('GTA/memory.dat', JSAV)]), kind='files')

    def test_an_sdimg_folder_without_its_files_falls_back_to_the_files(self):
        # sdimg_ in the path, but the save file isn't where the PS5 keeps it: read by content, not refused
        self.opens(zip_of([('sdimg_SAVEDATASARC0003/SARC0003.bak', JSAV)]), want=('SARC0003',), kind='files')


class EncryptedLayouts(unittest.TestCase):
    def test_a_zip_of_images_goes_to_open_an_encrypted_save(self):
        zb = zip_of([('PS5/SAVEDATA/1a2b3c4d5e6f7a8b/PPSA01547/sdimg_SAVEDATASARC0003', image()),
                     ('PS5/SAVEDATA/1a2b3c4d5e6f7a8b/PPSA01547/sdimg_SAVEDATAPlayer', image())])
        info = P.inspect('usb.zip', zb)
        self.assertEqual((info['kind'], info['why'], info['images']), ('enc-zip', 'platform_encrypted', ['sdimg_SAVEDATASARC0003']))
        self.assertEqual(list(E.read_upload('usb.zip', zb)), ['sdimg_SAVEDATASARC0003'])

    def test_images_in_another_case_and_with_backslashes(self):
        zb = backslash_zip([('PPSA01547\\SDIMG_SAVEDATASARC0003', image()), ('PPSA01547\\Sdimg_Sce_SdMemory', image()),
                            ('__MACOSX\\PPSA01547\\._SDIMG_SAVEDATASARC0003', b'\0\x05\x16\x07')])
        self.assertEqual(P.inspect('x.zip', zb)['images'], ['sdimg_SAVEDATASARC0003', 'sdimg_sce_sdmemory'])
        self.assertEqual(list(E.read_upload('x.zip', zb)), ['sdimg_SAVEDATASARC0003', 'sdimg_sce_sdmemory'])
        self.assertEqual(list(E.read_upload('SDIMG_SAVEDATASARC0007', image())), ['sdimg_SAVEDATASARC0007'])
        self.assertEqual(E.canon_image('PPSA01547/sdimg_savedatasarc0012'), 'sdimg_SAVEDATASARC0012')
        self.assertIsNone(E.canon_image('sdimg_SAVEDATAPlayer'))

    def test_decrypted_saves_given_to_open_an_encrypted_save(self):
        with self.assertRaises(E.EncSaveError) as e:
            E.read_upload('x.zip', zip_of(ps5_folder()))
        self.assertEqual((e.exception.code, e.exception.found), ('enc_decrypted', None))
        with self.assertRaises(E.EncSaveError) as e:
            E.read_upload('x.zip', zip_of([('A/SDIMG_SAVEDATASARC0003/SARC0003', JSAV)]))
        self.assertEqual(e.exception.code, 'enc_decrypted')

    def test_decrypted_saves_win_over_images(self):
        # a zip of both: Open a save file opens the decrypted ones
        info = P.inspect('x.zip', zip_of(ps5_folder() + [('encrypted/sdimg_SAVEDATASARC0003', image())]))
        self.assertEqual(info['kind'], 'ps5-zip')


class WhatWasFound(unittest.TestCase):
    OTHER = [('stuff/readme.txt', b'hello there, this is a readme'), ('stuff/photo.png', b'\x89PNG' + bytes(40)),
             ('stuff/notes.json', b'{"a": 1}' + bytes(20)), ('__MACOSX/stuff/._photo.png', b'\0\x05\x16\x07')]

    def test_open_a_save_file(self):
        info = P.inspect('mystery.zip', zip_of(self.OTHER))
        self.assertEqual((info['why'], info['supported']), ('platform_no_saves', False))
        self.assertEqual(info['found'], {'files': 3, 'names': ['notes.json', 'photo.png', 'readme.txt']})

    def test_open_an_encrypted_save(self):
        with self.assertRaises(E.EncSaveError) as e:
            E.read_upload('mystery.zip', zip_of(self.OTHER))
        self.assertEqual((e.exception.code, e.exception.found), ('enc_none', {'files': 3, 'names': ['notes.json', 'photo.png', 'readme.txt']}))

    def test_an_empty_zip_and_many_names(self):
        self.assertEqual(P.inspect('e.zip', zip_of([('empty/', b'')]))['found'], {'files': 0, 'names': []})
        many = P.inspect('m.zip', zip_of([('f%02d.txt' % i, b'x' * 20) for i in range(30)]))['found']
        self.assertEqual((many['files'], len(many['names'])), (30, P.FOUND_NAMES))

    def test_the_api_says_it(self):
        import app
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.object(app, 'DATA', Path(tmp.name))
        p.start()
        self.addCleanup(p.stop)
        code, out = call(app, 'POST', '/api/local-enc/inspect?name=mystery.zip', zip_of(self.OTHER))
        self.assertEqual(code, 409)
        self.assertEqual((out['error'], out['found']['files']), ('enc_none', 3))
        code, out = call(app, 'POST', '/api/platform/inspect?name=mystery.zip', zip_of(self.OTHER))
        self.assertEqual((code, out['why'], out['found']['names'][0]), (200, 'platform_no_saves', 'notes.json'))


class DamagedZip(unittest.TestCase):
    """A zip whose list of files reads but whose packed data doesn't unpack (a download or a drive that damaged it):
    zipfile raises zlib.error for it, which is none of the errors caught until now, so the page got "internal"."""

    @staticmethod
    def damaged(zb):
        b = bytearray(zb)
        name, extra = struct.unpack_from('<HH', b, 26)          # the first file: its packed data follows its name
        at = 30 + name + extra
        b[at:at + 4] = b'\xff' * 4
        return bytes(b)

    def test_open_a_save_file(self):
        info = P.inspect('saves.zip', self.damaged(zip_of(ps5_folder())))
        self.assertEqual((info['why'], info['supported']), ('platform_bad_zip', False))

    def test_open_an_encrypted_save(self):
        with self.assertRaises(E.EncSaveError) as e:
            E.read_upload('saves.zip', self.damaged(zip_of([('PPSA01547/sdimg_SAVEDATASARC0003', image())])))
        self.assertEqual(e.exception.code, 'enc_not_image')

    def test_the_api_says_it(self):
        import app
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.object(app, 'DATA', Path(tmp.name))
        p.start()
        self.addCleanup(p.stop)
        code, out = call(app, 'POST', '/api/platform/inspect?name=saves.zip', self.damaged(zip_of(ps5_folder())))
        self.assertEqual((code, out['why']), (200, 'platform_bad_zip'))
        code, out = call(app, 'POST', '/api/local-enc/inspect?name=saves.zip',
                         self.damaged(zip_of([('PPSA01547/sdimg_SAVEDATASARC0003', image())])))
        self.assertEqual((code, out['error']), (409, 'enc_not_image'))


def call(app, method, path, data):
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.headers['Content-Type'], h.headers['Content-Length'] = 'application/octet-stream', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    getattr(h, 'do_' + method)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


def between(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def node(self, src):
        out = nodescript.run(['node', '-e', src], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_card_says_what_was_found(self):
        fn = between(self.JS, '  function pbFound(f) {', '  const pbHash')
        out = self.node("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\n" + fn
                        + 'console.log(JSON.stringify([pbFound({files: 3, names: ["a.txt", "b.png", "c.json"]}), pbFound({files: 1, names: ["x"]}),'
                          ' pbFound({files: 0, names: []}), pbFound({files: 20, names: ["a"]}), pbFound(null)]));')
        self.assertIn('Save Garage found 3 files, and none looks like a GTA VI story save:', out[0])
        self.assertIn('a.txt, b.png, c.json</code>', out[0])
        self.assertIn('SARC0001 or memory.dat (decrypted), or sdimg_SAVEDATASARC0001', out[0])
        self.assertIn('found 1 file, and it doesn’t look like', out[1])
        self.assertIn('found no files in it', out[2])
        self.assertIn('a, …</code>', out[3])
        self.assertEqual(out[4], '')

    def test_the_card_gets_it(self):
        self.assertIn('if (e.found && typeof e.found === \'object\' && Number.isFinite(e.found.files)) p.found = e.found;', self.JS)
        self.assertIn('+ pbFound(p.found)', self.JS)
        self.assertIn("if (data && data.found && typeof data.found === 'object') e.found = data.found;", self.JS)
        self.assertIn('problemCard(f.found ? {code: f.error, found: f.found} : f.error', self.JS)

    def test_encrypted_and_decrypted_go_their_own_way(self):
        open_any = between(self.JS, '  async function openAnyFile(', '  // a folder: only the files')
        self.assertIn("if (info.kind === 'enc-zip' && !fromEnc)", open_any)
        self.assertIn('encFile(blob, name, true)', open_any)
        enc = between(self.JS, '  async function encFile(', '  // a folder (the title folder')
        self.assertIn("if (e.code === 'enc_decrypted' && !fromPlat)", enc)
        self.assertIn('openAnyFile(blob, name, true)', enc)
        self.assertIn('if (got.enc) {', self.JS)
        out = self.node(between(self.JS, '  const ENC_IMAGE =', '  const ENC_MAX') + 'console.log(JSON.stringify(['
                        'encCanon("SDIMG_SAVEDATASARC0003"), encCanon("sdimg_SCE_SDMEMORY"), encCanon("sdimg_SAVEDATAPlayer"), ENC_IMAGE.test("Sdimg_savedatasarc0001")]));')
        self.assertEqual(out, ['sdimg_SAVEDATASARC0003', 'sdimg_sce_sdmemory', None, True])


class EveryLanguage(unittest.TestCase):
    # the page's texts as the translation looks them up (numbers are {0})
    KEYS = ('Save Garage found no files in it.',
            'Save Garage found {0} file, and it doesn’t look like a GTA VI story save:',
            'Save Garage found {0} files, and none looks like a GTA VI story save:',
            'A GTA VI story save is a file named like SARC0001 or memory.dat (decrypted), or sdimg_SAVEDATASARC0001 or sdimg_sce_sdmemory (encrypted).',
            'These are encrypted PS5 save images (sdimg_…). Open them with Open an encrypted save, below.')

    def test_translated(self):
        js = Page.JS
        for k in self.KEYS:
            self.assertIn(k.replace('{0} files', '${f.files} files').replace('{0} file,', '1 file,'), js)
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for f in langs:
            d = json.loads(f.read_text('utf-8'))
            for k in self.KEYS:
                self.assertTrue(d.get(k), (f.name, k))
                self.assertNotIn('—', d[k])
                self.assertEqual(d[k].count('{0}'), k.count('{0}'), (f.name, k))


if __name__ == '__main__':
    unittest.main()
