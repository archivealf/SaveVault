"""GitHub #333 (jamjam915, Windows app 1.62.0): on a PC with extra virtual network adapters (WSL's vEthernet, VMware),
pairing reached "PS5 asked where to connect; Save Garage Pairing answered <IP>" and then timed out, because the IP the
app advertised to the PS5 was a virtual adapter's address on a different subnet than the real Wi-Fi/LAN, so the PS5
could not reach it. On a single-adapter PC it worked.

choose_bind_ip (vendor/poc/dt_pair.py) now prefers the adapter whose own IPv4 network contains the console, and when no
adapter is on the console's subnet it keeps the routing table's answer unless that is a virtual adapter and a physical
adapter can be used instead. A pinned bind_ip still wins. These tests drive it with synthetic adapter lists; no network.
"""
import io
import json
import socket
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'vendor')]
from poc import dt_pair                                # noqa: E402

MASK24 = '255.255.255.0'
WIFI = ('Wi-Fi', '192.168.1.20', MASK24)
ETH = ('Ethernet', '10.0.0.5', MASK24)
WSL = ('vEthernet (WSL)', '172.23.80.1', '255.255.240.0')
VMWARE = ('VMware Network Adapter VMnet8', '192.168.153.1', MASK24)
DOCKER = ('docker0', '172.17.0.1', MASK24)


class VirtualAdapter(unittest.TestCase):
    def test_virtual_names_are_recognised(self):
        for name in ('vEthernet (WSL)', 'vEthernet (Default Switch)', 'VMware Network Adapter VMnet8',
                     'VirtualBox Host-Only Network', 'docker0', 'veth9a1b2c', 'tun0', 'tap0', 'br-abc123',
                     'Tailscale', 'ZeroTier One'):
            self.assertTrue(dt_pair.is_virtual_adapter(name), name)

    def test_physical_names_are_not(self):
        for name in ('Wi-Fi', 'Ethernet', 'Ethernet 2', 'en0', 'eth0', 'wlan0', 'Wireless Network Connection'):
            self.assertFalse(dt_pair.is_virtual_adapter(name), name)


class ChooseBindIp(unittest.TestCase):
    def test_multi_adapter_with_virtual_picks_the_subnet_physical(self):
        # the PS5 is on the Wi-Fi subnet; the routing table wrongly handed back the WSL virtual adapter (#333)
        ip, why = dt_pair.choose_bind_ip([WIFI, WSL, VMWARE], '192.168.1.50', routed_ip=WSL[1])
        self.assertEqual(ip, WIFI[1])
        self.assertIn('subnet', why)
        self.assertIn('Wi-Fi', why)

    def test_same_subnet_match_when_routed_is_already_right(self):
        ip, why = dt_pair.choose_bind_ip([WIFI, DOCKER], '192.168.1.77', routed_ip=WIFI[1])
        self.assertEqual(ip, WIFI[1])
        self.assertIn('subnet', why)

    def test_single_adapter_is_unchanged(self):
        ip, why = dt_pair.choose_bind_ip([WIFI], '192.168.1.50', routed_ip=WIFI[1])
        self.assertEqual(ip, WIFI[1])

    def test_single_adapter_unknown_subnet_keeps_the_route(self):
        # one physical adapter, the PS5 is not on its /24: behave exactly as before, use the routed address
        ip, why = dt_pair.choose_bind_ip([WIFI], '10.9.9.9', routed_ip=WIFI[1])
        self.assertEqual(ip, WIFI[1])
        self.assertEqual(why, 'the route toward the PS5')

    def test_unknown_subnet_routed_physical_stands(self):
        ip, why = dt_pair.choose_bind_ip([WIFI, ETH, DOCKER], '8.8.8.8', routed_ip=ETH[1])
        self.assertEqual(ip, ETH[1])
        self.assertEqual(why, 'the route toward the PS5')

    def test_unknown_subnet_routed_virtual_uses_a_physical(self):
        # no adapter on the console's subnet and the route points at a virtual adapter: prefer a physical one
        ip, why = dt_pair.choose_bind_ip([WIFI, WSL, DOCKER], '203.0.113.9', routed_ip=WSL[1])
        self.assertEqual(ip, WIFI[1])
        self.assertIn('virtual adapter', why)

    def test_unknown_subnet_routed_virtual_but_no_physical_keeps_the_route(self):
        ip, why = dt_pair.choose_bind_ip([WSL, DOCKER], '203.0.113.9', routed_ip=WSL[1])
        self.assertEqual(ip, WSL[1])
        self.assertEqual(why, 'the route toward the PS5')

    def test_no_candidates_falls_back_to_the_route(self):
        ip, why = dt_pair.choose_bind_ip([], '192.168.1.50', routed_ip='192.168.1.20')
        self.assertEqual(ip, '192.168.1.20')
        self.assertEqual(why, 'the route toward the PS5')

    def test_no_candidates_and_no_route_raises(self):
        with self.assertRaises(OSError):
            dt_pair.choose_bind_ip([], '192.168.1.50', routed_ip=None)

    def test_subnet_wins_even_when_the_route_is_unknown(self):
        ip, why = dt_pair.choose_bind_ip([DOCKER, ETH], '10.0.0.200', routed_ip=None)
        self.assertEqual(ip, ETH[1])
        self.assertIn('subnet', why)


class PinnedOverride(unittest.TestCase):
    def free_port(self, kind):
        with socket.socket(socket.AF_INET, kind) as s:
            s.bind(('127.0.0.1', 0))
            return s.getsockname()[1]

    def test_a_pinned_bind_ip_wins_and_selection_is_not_run(self):
        udp, tcp = self.free_port(socket.SOCK_DGRAM), self.free_port(socket.SOCK_STREAM)
        with tempfile.TemporaryDirectory() as folder:
            opts = {'ps5Ip': '127.0.0.1', 'hostId': 'AABBCCDDEEFF', 'systemVersion': '14400005',
                    'oracleHost': '127.0.0.1', 'oraclePort': 9, 'prefixPath': str(Path(folder) / 'prefix'),
                    'duration': 1}
            out = io.StringIO()
            with patch.object(dt_pair, 'choose_local_ipv4', side_effect=AssertionError('selection must not run')):
                with redirect_stdout(out), self.assertRaises(TimeoutError):
                    dt_pair.pair(opts, discovery_port=udp, command_port=tcp, bind_ip='127.0.0.1')
            events = [json.loads(x) for x in out.getvalue().splitlines()]
            # the pinned address is used and no "connect back to ..." selection line is emitted
            self.assertFalse([e for e in events if 'connect back to' in e.get('message', '')])


if __name__ == '__main__':
    unittest.main()
