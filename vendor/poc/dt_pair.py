#!/usr/bin/env python3
"""Pair once with a PS5 Data Transfer request, without starting a transfer.

The console sends its own 0x91 request when the user selects this advertised
source in Data Transfer. The console ID is checked and only the first 32 bytes
are retained. This listener never answers the encrypted request or opens the
data port.
"""

import ipaddress
import json
import os
import re
import select
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

from poc.dt_psk_client import recv_exact, recv_record


HOST_ID = b"020000000001"
HOST_NAME = b"Save Garage Pairing"
PREFIX_SIZE = 32
POWER_BODY_SIZE = 88
# Save Garage (GitHub #253): with the "keyRetry" option, a PS5 that gives up while its transfer keys are slow (GarlicSaves'
# queue) doesn't end the pairing: the listener stays, for KEY_RETRY_WINDOW seconds more each time, so the player can pick
# Save Garage Pairing on the PS5 again, for keyRetry seconds in all. Keys that took KEY_SLOW seconds or more were slow.
KEY_SLOW = 3.0
KEY_RETRY_WINDOW = 180
# The error line's last words: the PS5 asked where to connect but its TCP connection never came (GitHub #333), or any
# other end of a pairing
NOT_CONNECTED_HINT = ("Usually this computer's firewall or the network blocks it: allow Save Garage in the firewall for "
                      "the active network (on Windows, the Private profile), keep the PS5 and this computer on the same "
                      "router, and use no guest Wi-Fi or VPN.")
CHECK_HINT = "Check the PS5, your network, and this computer's firewall."


class KeysLate(Exception):
    """A pairing try that ended while, or after, its transfer keys were slow to come; `error` is how it ended."""

    def __init__(self, error):
        super().__init__(str(error))
        self.error = error


class DeadlineReader:
    """Keep a single absolute deadline across partial TCP reads."""

    def __init__(self, sock, deadline):
        self.sock = sock
        self.deadline = deadline

    def recv(self, size):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("pairing timed out while reading a connection")
        self.sock.settimeout(min(30, remaining))
        return self.sock.recv(size)


def emit(kind, **values):
    print(json.dumps({"type": kind, **values}), flush=True)


def local_ipv4_for(ps5_ip):
    """Ask the routing table which local address reaches the selected console."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect((ps5_ip, 1006))
        address = route.getsockname()[0]
    if address == "0.0.0.0":
        raise OSError("no local IPv4 route to the selected PS5")
    return address


# Container, VM and VPN adapter names, the Windows friendly names (substrings) and the Linux interface names (prefixes;
# the same set dt_source.VIRTUAL_ADAPTERS lists). The PS5 is never reached through one of these (GitHub #333: a Windows
# PC with WSL's vEthernet and VMware adapters had the routing table hand back a virtual adapter on another subnet, which
# the console could not reach), so its address is not advertised to the console when a physical LAN or Wi-Fi adapter can.
_VIRTUAL_ADAPTER_WORDS = ("vethernet", "wsl", "hyper-v", "hyperv", "vmware", "virtualbox", "virtual machine", "vbox",
                          "loopback pseudo", "bluetooth network", "tailscale", "zerotier", "wireguard")
_VIRTUAL_ADAPTER_PREFIXES = ("docker", "br-", "virbr", "veth", "vmnet", "vboxnet", "lxcbr", "lxdbr", "podman", "cni",
                             "tun", "tap", "wg", "zt")


def is_virtual_adapter(name):
    """Whether an adapter name looks like a container, VM or VPN adapter the PS5 cannot be reached through."""
    low = (name or "").lower()
    return low.startswith(_VIRTUAL_ADAPTER_PREFIXES) or any(word in low for word in _VIRTUAL_ADAPTER_WORDS)


def _advertisable(ip):
    """Whether an IPv4 address can be given to the PS5 to connect back to: a real LAN address, not loopback (127.x),
    link-local/APIPA (169.254.x), the unspecified 0.0.0.0, a multicast or a reserved one. A private LAN address
    (192.168.x, 10.x, 172.16-31.x) is advertisable: that is the normal case, the address the PS5 is told to dial."""
    try:
        addr = ipaddress.IPv4Address(ip)
    except (ipaddress.AddressValueError, ValueError):
        return False
    return not (addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast or addr.is_reserved)


def local_candidates():
    """[(adapter name, IPv4 address, netmask)] this computer has, loopback left out; [] when the interfaces can't be
    read. The same getifaddrs()/psutil source the send-back uses (vendor/poc/dt_source.py)."""
    try:
        if os.environ.get("SAVEGARAGE_NETIFS") == "1" or sys.platform in ("android", "ios"):
            import netifs
            groups = netifs.addresses()
        else:
            import psutil
            groups = psutil.net_if_addrs()
    except (ImportError, OSError, ValueError):
        return []
    found = []
    for name, rows in groups.items():
        for a in rows:
            if a.family == socket.AF_INET and a.address and _advertisable(a.address):
                found.append((name, a.address, a.netmask))
    return found


def choose_bind_ip(candidates, ps5_ip, routed_ip):
    """Pick the local IPv4 address to advertise to the PS5 for its connect-back, and say why. Pure and offline-testable.

    candidates: [(adapter name, IPv4, netmask)] this computer has (loopback left out). routed_ip: the address the
    routing table would send toward ps5_ip (local_ipv4_for), or None when it is not known.

    The PS5 reaches this computer only on an adapter whose own IPv4 network contains the console, so an adapter on the
    console's subnet wins (GitHub #333). Otherwise the routing table's answer stands, as before, unless that answer is a
    clearly virtual adapter and a physical LAN or Wi-Fi adapter is there to use instead. Returns (address, reason)."""
    try:
        console = ipaddress.IPv4Address(ps5_ip)
    except (ipaddress.AddressValueError, ValueError):
        console = None
    # Never advertise a loopback/link-local address to a PS5 that is itself on a real LAN (GitHub #333/#466: a real
    # console is never at 127.x or 169.254.x, so such an address can only be an unreachable virtual/APIPA one). When the
    # console IS loopback/link-local (a same-machine test or a direct-cable APIPA link) that family is how it is reached,
    # so the guard stands down and the routing table's answer is kept.
    real_console = _advertisable(ps5_ip)
    if routed_ip and real_console and not _advertisable(routed_ip):
        routed_ip = None
    if real_console:
        candidates = [row for row in candidates if _advertisable(row[1])]
    on_subnet = []
    if console is not None:
        for name, ip, mask in candidates:
            if not mask:
                continue
            try:
                network = ipaddress.ip_network("%s/%s" % (ip, mask), strict=False)
            except ValueError:
                continue
            if console in network:
                on_subnet.append((name, ip))
    if on_subnet:
        physical = [row for row in on_subnet if not is_virtual_adapter(row[0])]
        pool = physical or on_subnet
        for name, ip in pool:                   # keep the routing table's own answer when it too is on the subnet
            if ip == routed_ip:
                return ip, "on the PS5's subnet, via %s" % name
        name, ip = pool[0]
        return ip, "on the PS5's subnet, via %s" % name
    # no adapter is on the console's subnet: the routing table's answer stands, unless it is a virtual adapter and a
    # physical adapter can be used instead
    if routed_ip:
        routed_name = next((name for name, ip, _ in candidates if ip == routed_ip), None)
        if routed_name is None or not is_virtual_adapter(routed_name):
            return routed_ip, "the route toward the PS5"
        physical = [(name, ip) for name, ip, _ in candidates if not is_virtual_adapter(name)]
        if physical:
            name, ip = physical[0]
            return ip, "the route toward the PS5 was the virtual adapter %s, used %s instead" % (routed_name, name)
        return routed_ip, "the route toward the PS5"
    physical = [(name, ip) for name, ip, _ in candidates if not is_virtual_adapter(name)]
    if physical:
        name, ip = physical[0]
        return ip, "the only physical adapter, %s" % name
    if candidates:
        return candidates[0][1], "the only adapter, %s" % candidates[0][0]
    raise OSError("no local IPv4 address to advertise to the PS5")


def choose_local_ipv4(ps5_ip):
    """The local IPv4 address advertised to the PS5 for its connect-back, with the reason, from this computer's adapters
    and the routing table (choose_bind_ip)."""
    try:
        routed = local_ipv4_for(ps5_ip)
    except OSError:
        routed = None
    return choose_bind_ip(local_candidates(), ps5_ip, routed)


def discovery_reply(command, bind_ip, system_version, command_port):
    common = (
        b"HTTP/1.1 200 Ok\n"
        + b"host-id:" + HOST_ID + b"\n"
        + b"host-request-port:" + str(command_port).encode("ascii") + b"\n"
        + b"device-discovery-protocol-version:00030010\n"
    )
    if command == b"SRCH":
        return (
            common + b"host-type:PS5\n"
            + b"host-name:" + HOST_NAME + b"\n"
            + b"system-version:" + system_version.encode("ascii") + b"\n"
        )
    if command == b"LAUNCH4":
        address = ipaddress.IPv6Address(f"::ffff:{bind_ip}").packed.hex().encode("ascii")
        return common + b"host-network:0\n" + b"host-address:" + address + b"\n"
    return None


def derive_receive_key(oracle_host, oracle_port, client_value, server_value, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("pairing timed out before key derivation")
    with socket.create_connection((oracle_host, oracle_port), timeout=min(5, remaining)) as oracle:
        oracle.sendall(client_value + server_value)
        derived = recv_exact(DeadlineReader(oracle, deadline), 40)
    return derived[:16], derived[32:36]


def receive_prefix(client, oracle_host, oracle_port, deadline):
    """Read and validate one encrypted 0x91; send no encrypted response."""
    reader = DeadlineReader(client, deadline)
    server_value = os.urandom(16)
    client.sendall(server_value + bytes(48))
    client_value = recv_exact(reader, 64)[:16]
    asked = time.monotonic()
    try:
        recv_key, recv_nonce = derive_receive_key(
            oracle_host, oracle_port, client_value, server_value, deadline
        )
    except (EOFError, OSError) as exc:          # no keys (in time): TimeoutError is an OSError
        raise KeysLate(exc) from exc
    if time.monotonic() - asked >= KEY_SLOW:
        try:
            return _read_request(reader, recv_key, recv_nonce, deadline)
        except (EOFError, OSError) as exc:      # the PS5 gave up while its keys were slow
            raise KeysLate(exc) from exc
    return _read_request(reader, recv_key, recv_nonce, deadline)


def _read_request(reader, recv_key, recv_nonce, deadline):
    if recv_record(reader, recv_key, recv_nonce, 0):
        raise ValueError("unexpected handshake completion")
    header = recv_record(reader, recv_key, recv_nonce, 1)
    if len(header) != 16:
        raise ValueError("unexpected command header length")
    command, _sub, _version, _flags, size = struct.unpack("<BBHIQ", header)
    if command != 0x91 or size != POWER_BODY_SIZE:
        raise ValueError("expected an 88-byte Data Transfer power request")
    body = bytearray()
    sequence = 2
    while len(body) < POWER_BODY_SIZE:
        if time.monotonic() >= deadline:
            raise TimeoutError("pairing timed out while reading the request")
        chunk = recv_record(reader, recv_key, recv_nonce, sequence)
        if not chunk or len(body) + len(chunk) > POWER_BODY_SIZE:
            raise ValueError("invalid Data Transfer request length")
        body.extend(chunk)
        sequence += 1
    return bytes(body[:PREFIX_SIZE]), bytes(body[32:38])


def save_prefix(prefix, destination):
    if len(prefix) != PREFIX_SIZE:
        raise ValueError("pairing prefix must contain 32 bytes")
    path = Path(destination).expanduser()
    missing = []
    ancestor = path.parent
    while not ancestor.exists():
        missing.append(ancestor)
        ancestor = ancestor.parent
    for directory in reversed(missing):
        directory.mkdir(mode=0o700, exist_ok=True)
        if os.name != "nt":
            directory.chmod(0o700)
    fd, temporary = tempfile.mkstemp(prefix=".pairing-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            os.chmod(temporary, 0o600)
            output.write(prefix)
        os.replace(temporary, path)
        if os.name == "posix" and os.geteuid() == 0:
            uid = os.environ.get("DT_PAIRING_UID")
            gid = os.environ.get("DT_PAIRING_GID")
            if uid is not None and gid is not None:
                os.chown(path, int(uid), int(gid))
    finally:
        Path(temporary).unlink(missing_ok=True)


def validate_options(options):
    if not isinstance(options, dict):
        raise ValueError("pairing options must be a JSON object")
    ps5_ip = str(ipaddress.IPv4Address(options["ps5Ip"]))
    host_id = options["hostId"]
    if not isinstance(host_id, str) or not re.fullmatch(r"[0-9a-fA-F]{12}", host_id):
        raise ValueError("hostId must be 12 hexadecimal digits from discovery")
    system_version = str(options["systemVersion"])
    if not re.fullmatch(r"[0-9a-fA-F]{8}", system_version):
        raise ValueError("systemVersion must be eight hexadecimal digits from discovery")
    oracle_host = options["oracleHost"]
    oracle_port = int(options["oraclePort"])
    if not isinstance(oracle_host, str) or not oracle_host.strip() or not 1 <= oracle_port <= 65535:
        raise ValueError("invalid oracle address or port")
    destination = options["prefixPath"]
    if not isinstance(destination, str) or not Path(destination).is_absolute():
        raise ValueError("prefixPath must be an absolute private file path")
    duration = int(options.get("duration", 180))
    if not 1 <= duration <= 600:
        raise ValueError("duration must be between 1 and 600 seconds")
    return ps5_ip, host_id.lower(), system_version.upper(), oracle_host, oracle_port, destination, duration


def drop_privileges_from_environment():
    if os.name != "posix" or os.geteuid() != 0:
        return
    uid = os.environ.get("DT_PAIRING_UID")
    gid = os.environ.get("DT_PAIRING_GID")
    if uid is None or gid is None:
        return
    os.setgroups([])
    os.setgid(int(gid))
    os.setuid(int(uid))


def listen_ports(options, discovery_port, command_port):
    """The ports this pairing listens on: the defaults (UDP 1006, TCP 1004) unless the options name others
    (discoveryPort, commandPort). Save Garage for Android can't listen below 1024 and names ports above it; the PS5 is
    told the command port in the discovery answer (host-request-port)."""
    ports = []
    for key, default in (("discoveryPort", discovery_port), ("commandPort", command_port)):
        value = int(options.get(key) or default)
        if not 1 <= value <= 65535:
            raise ValueError(f"{key} must be a port number")
        ports.append(value)
    return ports


def send_past_resets(sock, data, address):
    """sock.sendto, past ConnectionResetError: on Windows an ICMP "port unreachable" for an earlier datagram (the PS5's
    answer to an announcement on a port it doesn't search from) is reported on the socket's next send or receive as
    WSAECONNRESET; macOS and Linux don't report it on a socket that isn't connected. Tried once more, then left."""
    for _ in range(2):
        try:
            sock.sendto(data, address)
            return
        except ConnectionResetError:
            continue


def announce(sock, ps5_ip, reply, stop):
    """Keep sending the discovery answer to the PS5 without waiting for its search (options "announce"), as
    dt_source.advertise does for a send-back: to every port the PS5 could be searching from, every other second, until
    stop is set. For a listener that can't hear the PS5's search broadcast to UDP 1006 (a phone, which can't listen on
    ports below 1024), or for a Windows PC whose pairing heard no search (options "announceAfter", announce_after())."""
    rounds = 0
    while not stop.wait(1.0):
        rounds += 1
        if rounds % 2:
            continue
        try:
            for port in range(49152, 65536):
                if stop.is_set():
                    return
                send_past_resets(sock, reply, (ps5_ip, port))
                if port % 512 == 0:
                    time.sleep(0.002)
        except OSError as exc:
            if rounds % 30 == 2:
                emit("status", message=f"Announcing to the PS5 failed: {exc}")


def announce_after(options):
    """Options "announceAfter" (GitHub #333, Windows): seconds the pairing waits for the PS5's search before it announces
    itself as "announce" does, or None (never). On some Windows PCs the PS5's search broadcast to UDP 1006 never arrives
    (sharing on, a Private network, firewall rules in place, virtual adapters off) while everything else gets through,
    as on a Mac on Wi-Fi, for which dt_source.advertise answers the send-back's search unasked."""
    value = options.get("announceAfter")
    if value is None or value is False:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError("announceAfter must be a number of seconds") from None
    if not 0 <= value <= 600:
        raise ValueError("announceAfter must be between 0 and 600 seconds")
    return value


def pair(options, discovery_port=1006, command_port=1004, bind_ip=None):
    ps5_ip, host_id, system_version, oracle_host, oracle_port, destination, duration = validate_options(options)
    discovery_port, command_port = listen_ports(options, discovery_port, command_port)
    fallback_after = None if options.get("announce") else announce_after(options)
    bind_reason = None
    if not bind_ip:                             # a pinned bind_ip (a helper or a test) still wins; otherwise choose it
        bind_ip, bind_reason = choose_local_ipv4(ps5_ip)
    started = time.monotonic()
    deadline = started + duration
    try:
        key_retry = max(0.0, float(options.get("keyRetry") or 0))
    except (TypeError, ValueError):
        key_retry = 0.0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as discovery, \
         socket.socket(socket.AF_INET, socket.SOCK_STREAM) as command:
        discovery.bind(("0.0.0.0", discovery_port))
        # macOS lets a normal user bind ports below 1024 only on the wildcard
        # address. The accept loop below already drops non-PS5 peers.
        command.bind(("0.0.0.0" if sys.platform == "darwin" else bind_ip, command_port))
        command.listen(1)
        drop_privileges_from_environment()
        announcers = []

        def start_announcing():
            stop = threading.Event()
            thread = threading.Thread(target=announce, daemon=True, args=(
                discovery, ps5_ip, discovery_reply(b"SRCH", bind_ip, system_version, command_port), stop))
            announcers.append((stop, thread))
            thread.start()
        try:
            if options.get("announce"):
                start_announcing()
                emit("status", message=f"Announcing Save Garage Pairing to the PS5 (TCP {command_port}, UDP {discovery_port}).")
            emit("status", message="Pairing listener ready. Select Save Garage Pairing on the PS5.")
            if bind_reason:
                emit("status", message=f"Save Garage will tell the PS5 to connect back to {bind_ip} ({bind_reason}).")
            searched = False
            fallback_said = False
            # GitHub #333: the PS5's "where do I connect" request (LAUNCH4) and its TCP connection, for the Pair step's
            # details and the timeout's text: LAUNCH4 lost, or answered with the TCP connection never arriving
            asked = asked_said = reached = False
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                if (fallback_after is not None and not searched and time.monotonic() - started >= fallback_after
                        and all(stop.is_set() for stop, _ in announcers)):
                    # no search from the PS5 yet (announceAfter): answer it unasked, from the route toward it (the
                    # adapter whose network has the PS5, also with Hyper-V, VMware or VPN adapters), as a Mac's
                    # send-back does; also again after the PS5 gave up on slow keys
                    start_announcing()
                    if not fallback_said:
                        fallback_said = True
                        emit("status", message=f"No search from the PS5 reached this computer in {fallback_after:g} s: "
                                               f"announcing Save Garage Pairing to the PS5 at {ps5_ip} from {bind_ip} "
                                               f"(TCP {command_port}, UDP {discovery_port}).")
                readable, _, _ = select.select(
                    [discovery, command], [], [], min(0.5, remaining)
                )
                for ready in readable:
                    if ready is discovery:
                        try:
                            packet, address = discovery.recvfrom(4096)
                        except ConnectionResetError:    # Windows: an announcement's "port unreachable" (send_past_resets)
                            continue
                        if address[0] != ps5_ip:
                            continue
                        request = packet.split(b" ", 1)[0]
                        reply = discovery_reply(request, bind_ip, system_version, command_port)
                        if reply is not None:
                            send_past_resets(discovery, reply, address)
                            if not searched:
                                # the PS5's search got here and was answered: a pairing that still times out was
                                # stopped on the way back or on TCP 1004, not by a network that keeps devices apart
                                searched = True
                                emit("status", message="PS5 search received; Save Garage Pairing answered.")
                                if fallback_after is not None:
                                    # its searches arrive: they are answered as before, the announcing isn't needed
                                    for stop, _ in announcers:
                                        stop.set()
                            if request == b"LAUNCH4":
                                asked = True
                                if not asked_said:      # once a try: the PS5 may ask more than once
                                    asked_said = True
                                    # no "connected" here: job_pair moves to pair_reading on a status line with it
                                    emit("status", message=f"PS5 asked where to connect; Save Garage Pairing answered "
                                                           f"{bind_ip}, TCP {command_port}. Waiting for the PS5 to "
                                                           f"connect on TCP {command_port}.")
                    else:
                        client, address = command.accept()
                        if address[0] == ps5_ip:
                            reached, asked_said = True, False
                            for stop, _ in announcers:  # the PS5 found us: no more answers to its ports while it talks
                                stop.set()
                        try:
                            with client:
                                if address[0] != ps5_ip:
                                    continue
                                emit("status", message="PS5 connected; reading its Data Transfer request.")
                                prefix, observed_host_id = receive_prefix(client, oracle_host, oracle_port, deadline)
                        except KeysLate as late:
                            now = time.monotonic()
                            if not key_retry or now - started >= key_retry:
                                raise late.error from None
                            emit("keywait", message="The PS5 stopped waiting for its transfer keys while the key "
                                                    "service was busy. Select Save Garage Pairing on the PS5 again.")
                            deadline = max(deadline, min(now + KEY_RETRY_WINDOW, started + key_retry))
                            if options.get("announce"):     # announce again for the PS5's next search
                                start_announcing()
                            continue
                        if observed_host_id != bytes.fromhex(host_id):
                            raise ValueError("Data Transfer request did not match the selected console")
                        save_prefix(prefix, destination)
                        emit("paired")
                        return
        finally:
            # before the sockets close: the announcing stops here, also when the pairing runs as a thread of a longer
            # process (the engine's process-free mode, engine/inproc.py), where a closed socket's number is soon reused
            for stop, thread in announcers:
                stop.set()
            for stop, thread in announcers:
                thread.join(2)
    raise TimeoutError("pairing timed out before the PS5 request arrived; "
                       + ("the PS5's search reached this computer" if searched
                          else "no search from the PS5 reached this computer")
                       + (f"; the PS5 connected to this computer on TCP {command_port}" if reached
                          else f"; the PS5 asked where to connect but never connected to this computer on TCP {command_port}"
                          if asked else "; the PS5 never asked where to connect" if searched else "")
                       + (f"; Save Garage announced itself to the PS5 at {ps5_ip} from {bind_ip}" if announcers else ""))


def main():
    if len(sys.argv) != 2 or sys.argv[1] != "-":
        raise SystemExit("usage: python -m poc.dt_pair - (JSON options on standard input)")
    try:
        pair(json.loads(sys.stdin.readline()))
    except (EOFError, KeyError, OSError, TimeoutError, TypeError, ValueError) as exc:
        # Do not print the console request, pairing prefix, or account identifier.
        # A timeout's own text says only how far the PS5 got (1.56.0), so it goes in the details.
        why = f": {exc}" if isinstance(exc, TimeoutError) and str(exc).startswith("pairing timed out") else ""
        emit("error", message=f"Pairing stopped ({type(exc).__name__}{why}). "
                              + (NOT_CONNECTED_HINT if "never connected to this computer" in why else CHECK_HINT))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
