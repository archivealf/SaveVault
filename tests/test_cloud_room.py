"""Room for the re-pack (engine/encsave.roomy_chives, app.make_room; Helm board gta-main-50): an edited save uploaded to
PS Plus cloud storage wouldn't download back (CE-100028-1, "not enough free space"). GarlicSaves packs the edited JSAV
into the save file of the template in chives.dat, compressed when it fits that file and uncompressed (about 3.2 times
the game's size) when it doesn't, so any edit that grew a save inflated it. chives.dat now carries a file with room for
the edited save packed. Offline: synthetic saves, the test keys, no GarlicSaves, no PS5."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import struct
import unittest
import zipfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import encsave as E
import localworker
import xboxsave as X
from test_xboxsave import KEYS, template
from test_platforms import money_jsav
from test_encrypted_saves import Backend, ZERO, asav_of, image

WRAP = 12 + 4 + len('SARC0003') + 8                  # SLAYER1 header, name length, name, size: where the container starts


def slayer_size(chives):
    return struct.unpack_from('<Q', chives, WRAP - 8)[0]


def tight(jsav, inner='SARC0003', tail=0):
    """A chives.dat as GarlicSaves gives it: the game's container for jsav, with `tail` old bytes after its end."""
    asav = asav_of('x', jsav) + bytes((i * 13 + 1) & 0xff for i in range(tail))
    return localworker._slayer_wrap(inner, asav)


class Room(unittest.TestCase):
    def test_the_slot_fits_the_edited_save_packed(self):
        jsav = money_jsav()
        need = E.packed_size(jsav)
        self.assertEqual(need, len(X.encode(jsav, template(), KEYS)))          # what xboxsave.encode really writes
        slot = E.slot_for(jsav)
        self.assertEqual(slot % 16, 0)
        self.assertGreaterEqual(slot - need, E.SLOT_SLACK)
        big = b''.join(b'{"$0x%08x":{"$data":[%d,%d,"%s"]}},' % (i * 2654435761 & 0xffffffff, i % 97, i * 7, b'y' * (i % 13))
                       for i in range(60000))                                   # about 2 MB of save-like JSON
        self.assertGreater(len(big), 2000000)
        self.assertLess(E.slot_for(big), len(big) // 2)                         # far under an uncompressed re-pack

    def test_a_tight_template_gets_room(self):
        old, edited = money_jsav(), money_jsav(cash=123456789)
        chives = tight(old)
        out, before, after = E.roomy_chives(chives, edited, 'SARC0003')
        end = X.parse_header(X.unwrap_slayer(chives)).end
        self.assertEqual((before, after), (end, E.slot_for(edited)))
        self.assertEqual(slayer_size(out), after)
        self.assertEqual(len(out), WRAP + after)
        self.assertEqual(out[:WRAP - 8], chives[:WRAP - 8])                    # the wrapper's name and version as they were
        self.assertEqual(out[WRAP:WRAP + end], chives[WRAP:WRAP + end])        # the container byte for byte
        self.assertFalse(any(out[WRAP + end:]))                                 # zeros past it
        a = X.unwrap_slayer(out)
        self.assertEqual(X.decode(a, KEYS)[0], old)                            # the game reads it to its end, as before
        self.assertEqual(E.roomy_chives(out, edited, 'SARC0003')[0], out)      # once is enough

    def test_too_much_room_is_cut_back_but_never_into_the_container(self):
        jsav = money_jsav()
        chives = tight(jsav, tail=3 * 1024 * 1024)                              # an older send-back left it this big
        end = X.parse_header(X.unwrap_slayer(chives)).end
        out, before, after = E.roomy_chives(chives, jsav, 'SARC0003')
        self.assertEqual((before, after), (end + 3 * 1024 * 1024, E.slot_for(jsav)))
        self.assertEqual(out[WRAP:WRAP + after], chives[WRAP:WRAP + after])    # the old bytes it keeps are as they were
        bigger = tight(jsav, tail=10)
        with patch.object(E, 'slot_for', return_value=16):                     # a slot under the container's own end
            out, before, after = E.roomy_chives(bigger, jsav, 'SARC0003')
        self.assertEqual(after, X.parse_header(X.unwrap_slayer(bigger)).end)
        self.assertEqual(X.unwrap_slayer(out), X.unwrap_slayer(bigger)[:after])

    def test_the_autosave_is_left_alone(self):
        jsav = money_jsav()
        chives = localworker._slayer_wrap('memory.dat', asav_of('sdimg_sce_sdmemory', jsav))
        self.assertEqual(E.roomy_chives(chives, money_jsav(cash=9), 'memory.dat'), (chives, None, None))
        marked = localworker._slayer_wrap('SARC0015', asav_of('sdimg_sce_sdmemory', jsav))  # its header marks it too
        self.assertIs(E.roomy_chives(marked, money_jsav(cash=9), 'SARC0015')[0], marked)

    def test_anything_else_comes_back_as_it_was(self):
        jsav = money_jsav()
        for chives in (b'', b'SLAYER1\0' + bytes(40), localworker._slayer_wrap('SARC0003', b'ASAV' + bytes(20)),
                       localworker._slayer_wrap('SARC0003', b'not a container at all' * 30)):
            self.assertIs(E.roomy_chives(chives, jsav, 'SARC0003')[0], chives)
        broken = bytearray(asav_of('x', jsav))
        struct.pack_into('<I', broken, X.OFF_END, len(broken) + 64)             # an end past the file
        chives = localworker._slayer_wrap('SARC0003', bytes(broken))
        self.assertIs(E.roomy_chives(chives, jsav, 'SARC0003')[0], chives)

    def test_newer_chives_and_the_local_worker_take_it(self):
        jsav, edited = money_jsav(), money_jsav(cash=42)
        out = E.roomy_chives(tight(jsav), edited, 'SARC0003')[0]
        newer, when = E.newer_chives(out, now=1800000000)
        self.assertEqual((len(newer), X.parse_header(X.unwrap_slayer(newer)).time), (len(out), 1800000000))
        with TemporaryDirectory() as d:                                         # the local worker packs it exactly
            pathlib.Path(d, 'SARC0003').write_bytes(edited)
            pathlib.Path(d, 'chives.dat').write_bytes(newer)
            localworker._encode_dir(d, KEYS)
            packed = pathlib.Path(d, 'SARC0003').read_bytes()
            self.assertEqual(X.parse_header(packed).end, len(packed))
            self.assertEqual(X.decode(packed, KEYS)[0], edited)


class Workspace(unittest.TestCase):
    """The encrypted-save export (encsave.build_workspace) sends the roomy chives.dat."""

    def test_the_export_workspace_has_room(self):
        with TemporaryDirectory() as d:
            root = pathlib.Path(d)
            backend = Backend(money_jsav())
            (root / 'sdimg_SAVEDATASARC0003').write_bytes(image())
            src = pathlib.Path(backend.decrypt(str(root / 'sdimg_SAVEDATASARC0003'), str(root / 'dec')))
            edited = money_jsav(cash=999)
            z, _ = E.build_workspace(str(src), 'sdimg_SAVEDATASARC0003', edited, ZERO, str(root / 'work'), now=1800000000)
            with zipfile.ZipFile(z) as zf:
                chives = zf.read('sdimg_SAVEDATASARC0003/chives.dat')
            self.assertEqual(len(X.unwrap_slayer(chives)), E.slot_for(edited))
            self.assertEqual(X.parse_header(X.unwrap_slayer(chives)).time, 1800000000)

    def test_the_autosave_export_is_unchanged(self):
        with TemporaryDirectory() as d:
            root = pathlib.Path(d)
            backend = Backend(money_jsav())
            (root / 'sdimg_sce_sdmemory').write_bytes(image())
            src = pathlib.Path(backend.decrypt(str(root / 'sdimg_sce_sdmemory'), str(root / 'dec')))
            z, _ = E.build_workspace(str(src), 'sdimg_sce_sdmemory', money_jsav(cash=5), ZERO, str(root / 'work'))
            with zipfile.ZipFile(z) as zf:
                self.assertEqual(len(X.unwrap_slayer(zf.read('sdimg_sce_sdmemory/chives.dat'))), X.PS5_AUTOSAVE_SIZE)


class SendBack(unittest.TestCase):
    """The Data Transfer send-back (app.encrypt_and_import): room before the slot cache is asked and the encrypt."""

    def mod(self, root, jsav, edited):
        mod = root / 'mod' / 'sdimg_SAVEDATASARC0003'
        mod.mkdir(parents=True)
        (mod / 'SARC0003').write_bytes(edited)
        (mod / 'chives.dat').write_bytes(tight(jsav))
        return mod

    def test_make_room(self):
        with TemporaryDirectory() as d:
            edited = money_jsav(cash=77)
            mod = self.mod(pathlib.Path(d), money_jsav(), edited)
            with patch.object(app, 'log') as log:
                app.make_room(mod, 'SARC0003')
                app.make_room(mod, 'SARC0003')                                 # nothing more to do the second time
            self.assertEqual(len(X.unwrap_slayer((mod / 'chives.dat').read_bytes())), E.slot_for(edited))
            self.assertEqual(log.call_count, 1)
            self.assertIn('Re-pack room', log.call_args[0][0])
            (mod / 'SARC0003').unlink()                                         # unreadable: left alone, no error
            app.make_room(mod, 'SARC0003')

    def test_encrypt_and_import_sends_the_room(self):
        with TemporaryDirectory() as d:
            root = pathlib.Path(d)
            edited = money_jsav(cash=77)
            mod = self.mod(root, money_jsav(), edited)
            (root / 'orig').mkdir()
            (root / 'orig' / 'sdimg_SAVEDATASARC0003').write_bytes(image())
            sent = {}

            def encrypt(z, account, out, on_status=None):
                with zipfile.ZipFile(z) as zf:
                    sent.update({i.filename: zf.read(i) for i in zf.infolist()})
                pathlib.Path(out).write_bytes(image(2 * 0x100000))              # bigger than the downloaded image
                return out
            slot = {'file': 'sdimg_SAVEDATASARC0003', 'inner': 'SARC0003', 'account': ZERO}
            with patch.dict(app.STATE, {'user': {'id': '1447854d'}, 'title': 'PPSA01547', 'entryId': 118,
                                        'console': {'hostId': 'TEST'}}), \
                    patch.object(app, 'DATA', root / 'data'), patch.object(app, 'W') as w, \
                    patch.object(app, 'run_tool'), patch.object(app, 'stage'), patch.object(app, 'log') as log:
                w.encrypt.side_effect = encrypt
                app.encrypt_and_import(root, slot, mod)
            chives = sent['sdimg_SAVEDATASARC0003/chives.dat']
            self.assertEqual(len(X.unwrap_slayer(chives)), E.slot_for(edited))
            lines = [c[0][0] for c in log.call_args_list]
            self.assertTrue(any('Encrypted image size: sdimg_SAVEDATASARC0003 is %d bytes' % (2 * 0x100000) in l
                                and 'say %d' % 0x100000 in l for l in lines), lines)

    def test_same_size_says_nothing(self):
        with TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / 'orig').mkdir()
            (root / 'orig' / 'x').write_bytes(image())
            (root / 'out').write_bytes(image())
            with patch.object(app, 'log') as log:
                app.image_size_note(root, 'x', root / 'out')
                app.image_size_note(root, 'missing', root / 'out')
            log.assert_not_called()


if __name__ == '__main__':
    unittest.main()
