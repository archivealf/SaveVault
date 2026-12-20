"""Issue #126 (PS5 14.40.00.05): the data channel's 0x92 (Echo) asks for 4,000,000 bytes and then the console sends
nothing, so the read waited out the socket timeout. dt_source.echo_body still echoes what comes (each record at its own
sequence number, which the old loop didn't advance), and now says what was asked and how far it got; the upload job puts
those lines in Show details. Records are stubbed; nothing goes to a network."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vendor'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from poc import dt_source


class Echo(unittest.TestCase):
    def run_echo(self, records, size):
        it = iter(records)
        seen, sent = [], []

        def recv(sock, key, nonce, seq):
            seen.append(seq)
            x = next(it)
            if isinstance(x, BaseException):
                raise x
            return x

        def send(sock, key, nonce, seq, data):
            sent.append((seq, len(data)))
        out = io.StringIO()
        with patch.object(dt_source, 'recv_record', side_effect=recv), patch.object(dt_source, 'send_record', side_effect=send), \
                contextlib.redirect_stdout(out):
            try:
                r = dt_source.echo_body(None, b'k', b'n', 5, b'K', b'N', 9, size, 0x40)
            except Exception as e:
                r = e
        return r, seen, sent, out.getvalue()

    def test_every_record_is_echoed_at_its_own_sequence(self):
        r, seen, sent, out = self.run_echo([b'a' * 3_000_000, b'b' * 1_000_000], 4_000_000)
        self.assertEqual(r, (7, 11))
        self.assertEqual(seen, [5, 6])
        self.assertEqual(sent, [(9, 3_000_000), (10, 1_000_000)])
        self.assertIn('[data] echo request: 4000000 bytes, flags=0x40', out)
        self.assertIn('[data] echo done: 4000000 bytes in 2 records', out)

    def test_nothing_comes_says_so_and_raises(self):
        r, seen, sent, out = self.run_echo([TimeoutError('timed out')], 4_000_000)
        self.assertIsInstance(r, TimeoutError)
        self.assertEqual(sent, [])
        self.assertIn('[data] echo stopped: 0 of 4000000 bytes in 0 records (nothing came)', out)
        self.assertIn('TimeoutError', out)

    def test_the_job_keeps_the_summary_lines_only(self):
        import app
        self.assertTrue('[data] echo request: 4000000 bytes, flags=0x0'.startswith(app.ECHO_LINES))
        self.assertTrue('[data] echo stopped: 0 of 4000000 bytes'.startswith(app.ECHO_LINES))
        self.assertFalse('[data] echo record 1: 4000000 bytes'.startswith(app.ECHO_LINES))


if __name__ == '__main__':
    unittest.main()
