import pathlib
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # test_platforms.py and test_xboxsave.py
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))
import money

# What follows the JSON in the game-written saves checked (22 PS5 saves, by how far past a 16-byte boundary their JSON
# ends): zero bytes only, this many. The other alignments (3, 7, 8, 11, 12) weren't among them.
GAME_ENDS = {0: 16, 1: 15, 2: 14, 4: 12, 5: 11, 6: 10, 9: 7, 10: 6, 13: 3, 14: 2, 15: 17}


def game_padding(end):
    return 2 + (-(end + 2)) % 16


class JsavPaddingTest(unittest.TestCase):
    def test_every_final_json_offset_keeps_a_terminator(self):
        start = 48
        for spaces in range(16):
            with self.subTest(spaces=spaces):
                head = bytearray(start)
                struct.pack_into('<4sIII', head, 0, b'JSAV', 3, 1, 0)
                text = b'{}' + b' ' * spaces
                tail = b']\r\n}'
                end = start + len(text) + len(tail)
                for minimum in (0, 96):
                    out = money._rebuild(head, [[1, 1, 0, start, 0]], [text], [], tail, minimum)
                    self.assertEqual(len(out), max(minimum, end + game_padding(end)))
                    self.assertEqual(out[start:end], text + tail)
                    self.assertEqual(out[end:], bytes(len(out) - end))
                    self.assertEqual(money._load(out)[4], tail)

    def test_the_padding_the_game_writes(self):
        for at, n in GAME_ENDS.items():
            with self.subTest(at=at):
                self.assertEqual(money.jsav_padding(16 * 81000 + at), bytes(n))
        self.assertEqual(money.jsav_padding(1601056), bytes(16))      # on a 16-byte boundary: a whole block of zeros
        self.assertEqual(money.jsav_padding(1703663), bytes(17))      # one byte before one: a zero, then a whole block
        for end in range(1000, 1032):
            pad = money.jsav_padding(end)
            self.assertTrue(2 <= len(pad) <= 17 and (end + len(pad)) % 16 == 0 and not any(pad), end)

    def test_repad(self):
        head = bytearray(48)
        struct.pack_into('<4sIII', head, 0, b'JSAV', 3, 1, 0)
        for spaces in range(16):
            text = b'{}' + b' ' * spaces
            body = money._rebuild(bytes(head), [[1, 1, 0, 48, 0]], [text], [], b']\r\n}', 0)
            end = 48 + len(text) + 4
            with self.subTest(spaces=spaces):
                self.assertEqual(money.repad(body), body)                     # what the game writes stays as it is
                self.assertEqual(money.repad(body[:end]), body)               # none after the JSON
                self.assertEqual(money.repad(body[:end] + bytes(40)), body)   # what a minimum length left


def money_save(at):
    """A story save with money (test_platforms.money_jsav) whose JSON ends at bytes past a 16-byte boundary, with
    nothing after it."""
    import test_platforms
    import test_xboxsave as T
    base = test_platforms.money_jsav()
    ents, secs, _, _, _ = money._load(base)
    n_code = struct.unpack_from('<I', base, 8)[0]
    parts = [(e[0], s) for e, s in zip(ents, secs)]
    for extra in range(16):
        filler = T.section(T.CODE, 0x3000010e, {'$0x00000001': 'x' * extra})
        b = T.jsav_like(parts[:n_code] + [(0x3000010e, filler)], parts[n_code:])
        end = len(b.rstrip(b'\0'))
        if end % 16 == at:
            return b[:end]


class FileOnThisComputerTest(unittest.TestCase):
    """A save edited as a file on this computer (pull request #34) is written by job_patch, which cuts what a minimum
    length left after the JSON: it must still end the way the game ends a save."""

    def test_a_dollar_edit_keeps_the_game_padding(self):
        import app
        for at in range(16):
            data = money_save(at)
            end = len(data)
            cash = next(i for i in money.scan(data)['items'] if i['kind'] == 'cash')
            edit = {'money': [{'inv': cash['inv'], 'idx': cash['idx'], 'kind': 'cash', 'value': cash['value'],
                               'newValue': cash['value'] + 1}]}
            with self.subTest(at=at), tempfile.TemporaryDirectory() as folder, \
                    patch.object(app, 'DATA', pathlib.Path(folder)), patch.dict(app.JOB, {'status': 'idle'}), \
                    patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None,
                                           'selectionId': 'x' * 24}), \
                    patch.dict(app.LOCAL_PREVIOUS, {}, clear=True), patch.object(app, 'stage'), \
                    patch.object(app, 'log'):
                app.open_decrypted('SARC0003', data)
                slot = app.STATE['slots'][0]
                app.job_patch(slot['file'], edit)
                out = app.local_result(slot).read_bytes()
                self.assertEqual(len(str(cash['value'] + 1)), len(str(cash['value'])))
                self.assertEqual(out[end - 4:end], b']\r\n}')
                self.assertEqual(out[end:], bytes(game_padding(end)))
                if at in GAME_ENDS:
                    self.assertEqual(len(out) - end, GAME_ENDS[at])


class GarlicWebsiteDecryptTest(unittest.TestCase):
    """The GarlicSaves website pads a decrypted save with thousands of zero bytes after its JSON (5,137 in one checked):
    /api/local-open refused it as invalid_recovery_file. Zero bytes only, of any length, are taken now, and the save goes
    on with the game's own padding (money.repad); anything else after the JSON is still refused."""

    def open(self, data):
        import app
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', pathlib.Path(folder)), \
                patch.dict(app.JOB, {'status': 'idle'}), \
                patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None}), \
                patch.dict(app.LOCAL_PREVIOUS, {}, clear=True):
            app.open_decrypted('SARC0005', data)
            slot = app.STATE['slots'][0]
            return (pathlib.Path(slot['dir']) / slot['inner']).read_bytes()

    def test_zero_padding_of_any_length_is_taken_and_repadded(self):
        for at in (0, 7, 15):
            body = money_save(at)
            game = body + money.jsav_padding(len(body))
            for zeros in (18, 5137, 70000):
                with self.subTest(at=at, zeros=zeros):
                    self.assertEqual(self.open(body + bytes(zeros)), game)
            with self.subTest(at=at, game=True):
                self.assertEqual(self.open(game), game)               # what the game wrote stays byte for byte

    def test_anything_but_zero_bytes_is_still_refused(self):
        import app
        body = money_save(3)
        for tail in (bytes(5137) + b'\x01', b'\x01' + bytes(5137), bytes(40) + b'{}' + bytes(40)):
            with self.subTest(n=len(tail)), self.assertRaises(app.Fail) as failure:
                self.open(body + tail)
            self.assertEqual(failure.exception.code, 'invalid_recovery_file')

    def test_past_the_recovery_limit_is_refused(self):
        import app
        body = money_save(3)
        with patch.object(app, 'MAX_RECOVERY', len(body) + 100), self.assertRaises(app.Fail):
            self.open(body + bytes(101))


if __name__ == '__main__':
    unittest.main()
