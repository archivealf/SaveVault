"""GitHub #333 (jamjam915) and the #466 family: on Windows the PS5 pairing reaches "Pairing answered <IP>, TCP 1004"
and then times out on PCs that have WSL (vEthernet, 172.x) or VMware/Hyper-V adapters, because the address Save Garage
advertises for the console's connect-back is a virtual adapter's IP on a subnet the PS5 cannot reach.

The selection lives in choose_bind_ip (vendor/poc/dt_pair.py): the adapter whose own IPv4 network contains the console
wins; when none does, a virtual adapter is deprioritised in favour of a physical one; and a loopback (127.x) or
link-local/APIPA (169.254.x) address is never advertised. This complements PR #162's heuristic (which test_pairadapter_162
covers) by nailing down the never-advertise-loopback/link-local rule and the "prefer physical over virtual" preference
when the PS5's subnet is unknown. These tests drive the pure function and the psutil-backed enumeration; no network.
"""
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'vendor')]
from poc import dt_pair                                # noqa: E402

MASK24 = '255.255.255.0'
MASK20 = '255.255.240.0'
WIFI = ('Wi-Fi', '192.168.1.50', MASK24)
WSL = ('vEthernet (WSL)', '172.23.80.1', MASK20)
VMWARE = ('VMware Network Adapter VMnet8', '192.168.56.1', MASK24)
LOOPBACK = ('Loopback Pseudo-Interface 1', '127.0.0.1', '255.0.0.0')
LINKLOCAL = ('Ethernet 3', '169.254.10.20', '255.255.0.0')


class Address:
    """Stand-in for a psutil snicaddr / netifs.Address row."""
    def __init__(self, family, address, netmask):
        self.family, self.address, self.netmask, self.broadcast = family, address, netmask, None


def as_groups(rows):
    groups = {}
    for name, ip, mask in rows:
        groups.setdefault(name, []).append(Address(socket.AF_INET, ip, mask))
    return groups


class SubnetMatchWins(unittest.TestCase):
    def test_ps5_on_wifi_subnet_picks_the_wifi_address(self):
        # the classic #333 PC: Wi-Fi, WSL and VMware present; the PS5 is on the Wi-Fi /24, the route wrongly pointed at WSL
        ip, why = dt_pair.choose_bind_ip([WIFI, WSL, VMWARE], '192.168.1.42', routed_ip=WSL[1])
        self.assertEqual(ip, WIFI[1])
        self.assertIn('subnet', why)
        self.assertIn('Wi-Fi', why)

    def test_subnet_match_when_the_route_is_unknown(self):
        ip, why = dt_pair.choose_bind_ip([WIFI, WSL, VMWARE], '192.168.1.200', routed_ip=None)
        self.assertEqual(ip, WIFI[1])
        self.assertIn('subnet', why)


class UnknownSubnetPrefersPhysical(unittest.TestCase):
    def test_no_known_subnet_prefers_wifi_over_wsl_and_vmware(self):
        # the PS5's subnet is not known (route points at the WSL virtual adapter): the physical Wi-Fi wins
        ip, why = dt_pair.choose_bind_ip([WIFI, WSL, VMWARE], '203.0.113.9', routed_ip=WSL[1])
        self.assertEqual(ip, WIFI[1])
        self.assertIn('virtual adapter', why)

    def test_no_route_at_all_prefers_the_physical_adapter(self):
        ip, why = dt_pair.choose_bind_ip([WSL, VMWARE, WIFI], '203.0.113.9', routed_ip=None)
        self.assertEqual(ip, WIFI[1])
        self.assertIn('physical', why)


class NeverLoopbackOrLinkLocal(unittest.TestCase):
    def test_loopback_and_link_local_are_never_chosen(self):
        # even when the route (wrongly) points at loopback/link-local, a real adapter is used instead
        ip, _ = dt_pair.choose_bind_ip([LOOPBACK, LINKLOCAL, WIFI], '192.168.1.42', routed_ip=LINKLOCAL[1])
        self.assertEqual(ip, WIFI[1])

    def test_link_local_route_is_discarded_when_unknown_subnet(self):
        ip, _ = dt_pair.choose_bind_ip([LOOPBACK, LINKLOCAL, WIFI], '203.0.113.9', routed_ip='169.254.10.20')
        self.assertEqual(ip, WIFI[1])

    def test_only_loopback_and_link_local_with_no_route_raises(self):
        with self.assertRaises(OSError):
            dt_pair.choose_bind_ip([LOOPBACK, LINKLOCAL], '192.168.1.42', routed_ip=None)

    def test_advertisable_keeps_private_lan_rejects_loopback_and_link_local(self):
        for good in ('192.168.1.50', '10.0.0.5', '172.23.80.1', '172.17.0.1'):
            self.assertTrue(dt_pair._advertisable(good), good)
        for bad in ('127.0.0.1', '169.254.10.20', '0.0.0.0', '224.0.0.1', 'not-an-ip'):
            self.assertFalse(dt_pair._advertisable(bad), bad)


class SingleAdapterUnchanged(unittest.TestCase):
    def test_single_physical_adapter_with_ps5_on_its_subnet(self):
        ip, _ = dt_pair.choose_bind_ip([WIFI], '192.168.1.42', routed_ip=WIFI[1])
        self.assertEqual(ip, WIFI[1])

    def test_single_physical_adapter_unknown_subnet_keeps_the_route(self):
        ip, why = dt_pair.choose_bind_ip([WIFI], '10.9.9.9', routed_ip=WIFI[1])
        self.assertEqual(ip, WIFI[1])
        self.assertEqual(why, 'the route toward the PS5')

    def test_single_adapter_through_choose_local_ipv4(self):
        # end to end through the psutil-backed enumeration, no network: one Wi-Fi adapter, PS5 on its subnet
        groups = as_groups([WIFI])
        with patch.dict('os.environ', {'SAVEGARAGE_NETIFS': ''}, clear=False), \
                patch('psutil.net_if_addrs', return_value=groups, create=True), \
                patch.object(dt_pair, 'local_ipv4_for', return_value=WIFI[1]):
            ip, _ = dt_pair.choose_local_ipv4('192.168.1.42')
        self.assertEqual(ip, WIFI[1])


class EnumerationFiltersLoopbackAndLinkLocal(unittest.TestCase):
    def test_local_candidates_drops_loopback_and_link_local(self):
        groups = as_groups([WIFI, WSL, VMWARE, LOOPBACK, LINKLOCAL])
        with patch.dict('os.environ', {'SAVEGARAGE_NETIFS': ''}, clear=False), \
                patch('psutil.net_if_addrs', return_value=groups, create=True):
            found = dt_pair.local_candidates()
        ips = {ip for _, ip, _ in found}
        self.assertIn(WIFI[1], ips)
        self.assertIn(WSL[1], ips)
        self.assertNotIn('127.0.0.1', ips)
        self.assertNotIn('169.254.10.20', ips)

    def test_full_path_on_a_333_machine_picks_the_physical_lan(self):
        groups = as_groups([WIFI, WSL, VMWARE, LOOPBACK])
        with patch.dict('os.environ', {'SAVEGARAGE_NETIFS': ''}, clear=False), \
                patch('psutil.net_if_addrs', return_value=groups, create=True), \
                patch.object(dt_pair, 'local_ipv4_for', return_value=WSL[1]):
            ip, why = dt_pair.choose_local_ipv4('192.168.1.42')
        self.assertEqual(ip, WIFI[1])
        self.assertIn('subnet', why)


if __name__ == '__main__':
    unittest.main()
