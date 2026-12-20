"""The PS5 may take minutes to build its list of saves (0xA0 answers 0x23 meanwhile): wait for it, say it's still
working, and give up only after A0_WAIT (1.53.1; 1.53.0 gave up after two minutes, "A0 did not complete")."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'vendor'))
from poc import dt_download as D


class FakeChannel:
    def __init__(self, busy, final=0):
        self.busy, self.final, self.asked = busy, final, []

    def request(self, cmd, body):
        self.asked.append(cmd)
        return len(self.asked)

    def response(self, cmd, sub):
        if cmd == 0xA0:
            if self.busy > 0:
                self.busy -= 1
                return 0x23, b''
            return self.final, b''
        return 0, b'META'


class A0Wait(unittest.TestCase):
    def test_waits_through_busy_answers(self):
        ch = FakeChannel(busy=5)
        out = Path(self.id().replace('.', '_'))
        with mock.patch.object(D.time, 'sleep'), mock.patch.object(D, 'metadata_file') as mf:
            mf.return_value = mock.MagicMock()
            D.download_metadata(ch, out)
        self.assertEqual(ch.asked, [0xA0, 0xB2])

    def test_wait_is_longer_than_two_minutes(self):
        self.assertGreaterEqual(D.A0_WAIT, 600)

    def test_gives_up_after_the_wait(self):
        ch = FakeChannel(busy=10 ** 9)
        clock = iter(range(0, 10 ** 6, 50))
        with mock.patch.object(D.time, 'sleep'), mock.patch.object(D.time, 'monotonic', lambda: next(clock)), \
                mock.patch('builtins.print'):
            with self.assertRaisesRegex(ValueError, 'A0 did not complete'):
                D.download_metadata(ch, Path('x'))

    def test_other_errors_still_fail_at_once(self):
        with self.assertRaisesRegex(ValueError, 'A0 failed: 0x8002000d'):
            D.download_metadata(FakeChannel(busy=0, final=0x8002000d), Path('x'))


if __name__ == '__main__':
    unittest.main()
