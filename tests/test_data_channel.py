"""Data channel connection fallback and retry after PS5 Data Transfer approval (vendor/poc/dt_backend.py)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vendor'))
from poc import dt_backend


class DataChannel(unittest.TestCase):
    def test_falls_back_to_ipv4_when_ipv6_data_port_refuses(self):
        opened = object()

        def fake_channel(host, port, oracle_host, oracle_port, version):
            if ':' in host:
                raise ConnectionRefusedError(61, 'Connection refused')
            return opened

        with patch.object(dt_backend, 'DtChannel', side_effect=fake_channel) as channel, \
                patch.object(dt_backend, 'emit'):
            result = dt_backend.open_data_channel('fe80::1%14', '192.0.2.10', '192.0.2.20', 9022, 0x140)
        self.assertIs(result, opened)
        self.assertEqual([call.args[0] for call in channel.call_args_list], ['fe80::1%14', '192.0.2.10'])

    def test_retries_until_data_port_opens(self):
        opened = object()
        attempts = [ConnectionRefusedError(61, 'Connection refused'), opened]

        with patch.object(dt_backend, 'DtChannel', side_effect=attempts), \
                patch.object(dt_backend, 'emit'), patch.object(dt_backend.time, 'sleep') as sleep:
            result = dt_backend.open_data_channel('192.0.2.10', '192.0.2.10', '192.0.2.20', 9022, 0x140)
        self.assertIs(result, opened)
        sleep.assert_called_once_with(2)

    def test_gives_up_after_wait_expires(self):
        with patch.object(dt_backend, 'DtChannel', side_effect=ConnectionRefusedError(61, 'refused')), \
                patch.object(dt_backend, 'emit'), patch.object(dt_backend.time, 'sleep'):
            with self.assertRaises(ConnectionRefusedError):
                dt_backend.open_data_channel('192.0.2.10', '192.0.2.10', '192.0.2.20', 9022, 0x140, wait_seconds=0)


if __name__ == '__main__':
    unittest.main()
