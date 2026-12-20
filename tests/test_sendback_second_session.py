"""Issue #158 (Save Garage 1.53.0, base PS5 on 14.40, wired): the send-back reaches 99 % and the PS5 shows NW-102248-7.
On 14.40 the PS5 takes two data sessions: the transfer catalogue and the Echo (0x92) on the first, then a new control
connection (0x93) and the files on a second data connection. Its control connection is IPv4 and its data IPv6, so the
"a data connection opened, leave this console alone" check (DATA_SEEN, keyed by the data peer's IPv6 address) never
matched the control peer's IPv4 address, and the second answer switched to a global IPv6 address the PS5 had never been
given. Where that address can't be reached from the PS5, the second data connection never comes.

The first test plays the PS5 against the real dt_source command loop and data listener over loopback sockets, with the
real record encryption (fixed session keys instead of the key service): catalogue and Echo on the first data connection,
then the reconnect, and the files on the second. The simulated PS5 can only reach the address its first data connection
reached (an IPv6 loopback standing in for the PC's link-local address): any other address counts as unreachable, so
nothing goes to a network."""
import contextlib
import io
import ipaddress
import json
import os
import shutil
import socket
import sqlite3
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
from poc import dt_source  # noqa: E402
from poc.dt_psk_client import recv_exact, recv_record, send_record  # noqa: E402

# the session keys both channels use here (the key service derives them for real): the PS5 sends with C, Save Garage with S
C_KEY, S_KEY, C_NONCE, S_NONCE = b'c' * 16, b's' * 16, b'cnon', b'snon'
REACHABLE = ipaddress.IPv6Address('::1').packed              # stands in for the PC's link-local address
UNREACHABLE_GLOBAL = ipaddress.IPv6Address('2001:db8::abc').packed
ENTRY, OWNER, TITLE = 137, '138c0dbf', 'PPSA01289'
FILES = {'sdimg_SAVEDATA00': 0x50000, 'sdimg_SAVEDATA01': 0x30000}   # names and sizes of the save files sent back
ECHO = 4_000_000


def reset_state():
    dt_source.POWER_REQUESTS.clear()
    dt_source.DATA_SEEN.clear()
    dt_source.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
    dt_source.V4_FALLBACK.update(on=False, since=None, address=None)
    dt_source.DATA_REACHED.pop('listener', None)


def ipv6_loopback():
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.bind(('::1', 0))
        return True
    except OSError:
        return False


def gfp5_header(path, size):
    header = bytearray(1304)
    struct.pack_into('<I', header, 0, 0x35504647)
    struct.pack_into('<I', header, 4, ENTRY)
    struct.pack_into('<Q', header, 240, size)
    header[276:276 + len(path)] = path.encode()
    return bytes(header)


def power_request():
    body = bytearray(88)
    struct.pack_into('<I', body, 44, 3)                     # hardware 3
    struct.pack_into('<I', body, 48, 0x292)
    body[52:56] = dt_source.EXTENDED_FLAG                   # asks for the newer console info: data over IPv6
    struct.pack_into('<I', body, 76, 0x14400005)
    struct.pack_into('<I', body, 84, 1)
    return bytes(body)


class Channel:
    """The PS5's end of one control or data connection: the handshake, then numbered encrypted records."""

    def __init__(self, sock, data):
        self.sock, self.out, self.inn = sock, 0, 0
        if data:                                            # data: the PS5 speaks first
            sock.sendall(bytes(64))
            recv_exact(sock, 64)
        else:                                               # control: Save Garage speaks first
            recv_exact(sock, 64)
            sock.sendall(bytes(64))
        self.send(b'')                                      # the completion record

    def send(self, data):
        send_record(self.sock, C_KEY, C_NONCE, self.out, data)
        self.out += 1

    def recv(self):
        data = recv_record(self.sock, S_KEY, S_NONCE, self.inn)
        self.inn += 1
        return data

    def request(self, cmd, sub, body=b'', size=None):
        self.send(struct.pack('<BBHIQ', cmd, sub, 0x140, 0, len(body) if size is None else size))
        if body:
            self.send(body)

    def header(self):
        cmd, sub, version, result, size = struct.unpack('<BBHIQ', self.recv())
        return SimpleNamespace(cmd=cmd, sub=sub, result=result, size=size)


class FakePS5:
    """A PS5 on 14.40 sending back: the order of requests in nichtlegacy's, BGZ-1994's and chenyubo0629-design's
    working logs (#126) and in SaveTheKennies' log on #158."""

    def __init__(self, command_port):
        self.command_port = command_port
        self.advertised = []                                # the data address of each answer
        self.unreached = []
        self.files = {}                                     # path -> bytes received

    def connect_data(self, address):
        if address != REACHABLE:                            # anything but the address that worked can't be reached
            self.unreached.append(address)
            raise ConnectionRefusedError('the PS5 cannot reach %s' % ipaddress.ip_address(address))
        sock = socket.create_connection(('::1', dt_source.DATA_PORT), timeout=10)
        return Channel(sock, data=True)

    def answer(self, ctl, cmd, sub):
        ctl.request(cmd, sub, power_request())
        h = ctl.header()
        if h.result == 33:                                  # 0x91: "waiting for the power button" first
            h = ctl.header()
        assert (h.cmd, h.result, h.size) == (cmd, 0, 72), h
        info = ctl.recv()
        self.advertised.append(info[56:72])
        return info

    def run(self):
        # 1. control connection over IPv4: the power request, answered with the IPv6 data address
        ctl = Channel(socket.create_connection(('127.0.0.1', self.command_port), timeout=10), data=False)
        self.answer(ctl, 0x91, 0)
        # 2. first data connection: the catalogue, then the Echo
        data = self.connect_data(self.advertised[-1])
        data.request(0xa0, 2, bytes.fromhex('0b00000000000000'))
        assert [data.header().result for _ in range(7)] == [0x23] * 6 + [0]
        data.request(0xb2, 3, struct.pack('<II', 1, 1).ljust(96, b'\0'))
        h = data.header()
        got = 0
        while got < h.size:
            got += len(data.recv())
        self.catalogue = got
        data.request(0x92, 4, size=ECHO)
        assert data.header().size == ECHO
        data.send(b'e' * ECHO)
        assert len(data.recv()) == ECHO
        data.sock.close()
        # 3. still on the first control connection: 0xa1, then 0xb0 with the PS5's own IPv6 address
        ctl.request(0xa1, 5)
        assert ctl.header().cmd == 0xa1
        ctl.recv()                                          # 0xa1's extra record
        ctl.request(0xb0, 6, ipaddress.IPv6Address('fe80::5e96:66ff:fee3:4b58').packed.ljust(32, b'\0'))
        assert ctl.header().cmd == 0xb0
        ctl.sock.close()
        # 4. a new control connection: 0x93 asks again for the newer answer (data over IPv6)
        ctl = Channel(socket.create_connection(('127.0.0.1', self.command_port), timeout=10), data=False)
        self.answer(ctl, 0x93, 7)
        # 5. second data connection: the files. Where this one never came, the PS5 stopped at 99 % (NW-102248-7)
        data = self.connect_data(self.advertised[-1])
        data.request(0xb1, 8, bytes.fromhex('0800000000000000'))
        assert data.header().cmd == 0xb1
        data.request(0xb2, 9, struct.pack('<II', 2, ENTRY).ljust(96, b'\0'))
        assert data.header().size == 0
        for _ in FILES:
            header = data.recv()
            size = struct.unpack_from('<Q', header, 240)[0]
            path = header[276:1300].split(b'\0', 1)[0].decode()
            body = bytearray()
            while len(body) < size:
                body += data.recv()
            self.files[path] = bytes(body)
        self.final_header = data.recv()
        # 6. the end of the transfer on the second control connection
        ctl.request(0xb3, 10, bytes.fromhex('0200000000000000'))
        assert ctl.header().cmd == 0xb3
        ctl.request(0x94, 11, bytes.fromhex('0100000000000000'))
        assert ctl.header().cmd == 0x94
        data.sock.close()
        ctl.sock.close()


@unittest.skipUnless(ipv6_loopback(), 'needs an IPv6 loopback address')
class SecondDataSession(unittest.TestCase):
    def setUp(self):
        reset_state()
        self.addCleanup(reset_state)
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        lib = self.dir / 'lib'
        saves = lib / 'Saves' / OWNER / TITLE
        saves.mkdir(parents=True)
        files, self.payload = [], {}
        for i, (name, size) in enumerate(FILES.items()):
            path = '/user/home/%s/savedata_prospero/%s/%s' % (OWNER, TITLE, name)
            content = bytes([0x41 + i]) * size
            (saves / name).write_bytes(content)
            self.payload[path] = content
            files.append({'file': name, 'path': path, 'size': size, 'header': gfp5_header(path, size).hex()})
        final = bytearray(1304)
        struct.pack_into('<II', final, 0, 0x35504647, ENTRY)
        self.manifest = self.dir / 'manifest.json'
        self.manifest.write_text(json.dumps({str(ENTRY): {'files': files, 'final_header': bytes(final).hex()}}))
        self.metadata = self.dir / 'metadata.db'
        shutil.copyfile(ROOT / 'vendor/poc/templates/single-save.db', self.metadata)

    def send_back(self):
        """The dt_source command loop and IPv6 data listener as main() runs them, against FakePS5. Returns the PS5, the
        lines dt_source printed, and the error the PS5 stopped with (None when the transfer finished)."""
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.bind(('::1', 0))
            data_port = self.data_port = probe.getsockname()[1]
        command = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        command.bind(('127.0.0.1', 0))
        command.listen(1)
        listeners = [command]
        out = io.StringIO()
        args = SimpleNamespace(oracle_host='oracle', oracle_port=0)
        ipv6 = []

        def prepare_ipv6():                                 # main()'s, bound to the loopback only
            if not ipv6:
                ipv6.append(dt_source.open_data_listener(socket.AF_INET6, '::1', args))
                listeners.append(ipv6[0])
                print('[compat] IPv6 data listener ready', flush=True)
            dt_source.DATA_REACHED['listener'] = ipv6[0]

        def command_loop():                                 # main()'s accept loop
            attempts = {}
            while True:
                try:
                    client, address = command.accept()
                except OSError:
                    return
                print(f'[tcp] connection from {address}', flush=True)
                with client:
                    client.settimeout(30)
                    try:
                        dt_source.serve_command(client, 'oracle', 0, prepare_ipv6, attempts)
                    except (EOFError, OSError, ValueError) as exc:
                        print(f'[cmd] session ended: {exc}', flush=True)
                print('[tcp] waiting for the next command connection', flush=True)

        env = {'DT_AUTO_POWER': '1', 'DT_ASSETS': str(self.dir / 'lib'), 'DT_MANIFEST': str(self.manifest),
               'DT_METADATA': str(self.metadata), 'DT_UPLOAD_KIND': 'save'}
        ps5 = FakePS5(command.getsockname()[1])
        error = None
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env))
            for k in ('DT_ADVERTISE', 'DT_FORCE_LEGACY', 'DT_NO_AUTO_GLOBAL', 'DT_PAIRING_PREFIX'):
                stack.enter_context(patch.dict(os.environ, {k: ''}))
                os.environ.pop(k)
            stack.enter_context(patch.object(dt_source, 'DATA_PORT', data_port))
            stack.enter_context(patch.object(dt_source, 'METADATA_PATH', str(self.metadata)))
            stack.enter_context(patch.object(dt_source, 'derive_session',
                                             return_value=(C_KEY, S_KEY, C_NONCE, S_NONCE)))
            stack.enter_context(patch.object(dt_source, 'select_link_local', return_value=REACHABLE))
            stack.enter_context(patch.object(dt_source, 'local_global_ipv6', return_value=UNREACHABLE_GLOBAL))
            # this computer has a global IPv6 address there (1.57.0: note_no_global_ipv6 reads the adapters itself)
            stack.enter_context(patch.object(dt_source, 'adapter_global_ipv6',
                                             return_value=('eth0', [ipaddress.ip_address(UNREACHABLE_GLOBAL)])))
            stack.enter_context(contextlib.redirect_stdout(out))
            threading.Thread(target=command_loop, daemon=True).start()
            try:
                ps5.run()
            except ConnectionRefusedError as exc:
                error = exc
            time.sleep(0.2)
            for listener in listeners:
                listener.close()
        return ps5, out.getvalue().splitlines(), error

    def test_the_files_come_on_the_second_data_connection(self):
        ps5, lines, error = self.send_back()
        self.assertIsNone(error, '\n'.join(lines))
        self.assertEqual(ps5.unreached, [])
        self.assertEqual(ps5.advertised, [REACHABLE, REACHABLE])   # the second answer: the address that worked
        self.assertGreater(ps5.catalogue, 0)
        self.assertEqual(ps5.files, self.payload)                  # every file, whole
        self.assertEqual(struct.unpack_from('<II', ps5.final_header), (0x35504647, ENTRY))
        self.assertEqual(sum(l.startswith('[data] connection from') for l in lines), 2)
        self.assertIn("[compat] advertising the IPv6 data address the PS5's last data connection reached (global)", lines)
        self.assertFalse([l for l in lines if 'advertising a global IPv6 data address' in l])
        for path in FILES:
            self.assertTrue(any(l.startswith('[data] GFP5 file complete id=%d' % ENTRY) and l.endswith(path)
                                for l in lines), path)
        # what Show details says about the two answers and the two data connections, without any address
        notes = [n for n in map(app.data_address_note, lines) if n]
        self.assertEqual(notes, [
            "The answer points the PS5 at this computer's global IPv6 address, port %d." % self.data_port,
            "The data connection reached this computer's global IPv6 address.",
            'The PS5 gets the same global IPv6 address its last data connection reached.',
            "The answer points the PS5 at this computer's global IPv6 address, port %d." % self.data_port,
            "The data connection reached this computer's global IPv6 address.",
        ])
        self.assertFalse([n for n in notes if '::' in n])

    def test_before_the_fix_the_second_answer_went_to_another_address(self):
        # 1.53.0's behaviour, for the record: without the address the first data connection reached, the second answer
        # (the PS5's 2nd power request) crossed AUTO_GLOBAL_AFTER and, as the data peer (IPv6) never matched the
        # control peer (IPv4), switched to a global address the PS5 couldn't reach: no second data connection.
        with patch.object(dt_source, 'note_data_reached', return_value=None), \
                patch.object(dt_source, 'should_advertise_global',
                             side_effect=lambda ip: (dt_source.POWER_REQUESTS.get(ip, 0) >= dt_source.AUTO_GLOBAL_AFTER,
                                                     'old check')):
            ps5, lines, error = self.send_back()
        self.assertIsInstance(error, ConnectionRefusedError)
        self.assertEqual(ps5.advertised, [REACHABLE, UNREACHABLE_GLOBAL])
        self.assertEqual(ps5.files, {})


class AnswerAddress(unittest.TestCase):
    """serve_command's choice of data address for an IPv6 answer, with the record layer stubbed."""
    LINK_LOCAL = ipaddress.IPv6Address('fe80::1').packed
    GLOBAL = ipaddress.IPv6Address('2001:db8::e63').packed

    def setUp(self):
        reset_state()
        self.addCleanup(reset_state)

    def serve(self):
        records = [b'', struct.pack('<BBHIQ', 0x93, 7, 0x140, 0, 88), power_request(),
                   struct.pack('<BBHIQ', 0x92, 8, 0x140, 0, 0)]
        sent, out = [], io.StringIO()
        environ = {k: v for k, v in os.environ.items() if k not in ('DT_FORCE_LEGACY', 'DT_ADVERTISE', 'DT_NO_AUTO_GLOBAL')}
        with patch.dict(os.environ, environ, clear=True), \
                patch.object(dt_source, 'recv_exact', return_value=bytes(64)), \
                patch.object(dt_source, 'derive_session', return_value=(b'k', b'k', b'n', b'n')), \
                patch.object(dt_source, 'recv_record', side_effect=lambda *a: records.pop(0)), \
                patch.object(dt_source, 'send_command_record', side_effect=lambda s, k, n, q, d: sent.append(d)), \
                patch.object(dt_source, 'watch_data_connection'), \
                patch.object(dt_source, 'select_link_local', return_value=self.LINK_LOCAL) as pick, \
                patch.object(dt_source, 'local_global_ipv6', return_value=self.GLOBAL) as glob, \
                contextlib.redirect_stdout(out):
            sock = unittest.mock.Mock()
            sock.getpeername.return_value = ('192.168.124.27', 57888)       # the control connection: IPv4
            sock.getsockname.return_value = ('192.168.124.25', 1004)
            dt_source.serve_command(sock, 'oracle', 0, lambda: None, {})
        return sent[1][56:72], out.getvalue().splitlines(), pick, glob

    def test_ipv4_control_with_an_ipv6_data_connection_is_not_switched_to_global(self):
        # SaveTheKennies' send-back: the 2nd power request from the IPv4 control peer, after an IPv6 data connection
        dt_source.POWER_REQUESTS['192.168.124.27'] = dt_source.AUTO_GLOBAL_AFTER - 1
        dt_source.DATA_SEEN.add('fe80::5e96:66ff:fee3:4b58%4')
        address, lines, pick, glob = self.serve()
        self.assertEqual(address, self.LINK_LOCAL)
        glob.assert_not_called()

    def test_the_address_the_data_connection_reached_is_given_again(self):
        dt_source.POWER_REQUESTS['192.168.124.27'] = 5
        dt_source.DATA_SEEN.add('fe80::5e96:66ff:fee3:4b58%4')
        dt_source.note_data_reached('fe80::1%4')
        address, lines, pick, glob = self.serve()
        self.assertEqual(address, self.LINK_LOCAL)
        self.assertIn("[compat] advertising the IPv6 data address the PS5's last data connection reached (link-local)",
                      lines)

    def test_a_global_address_that_worked_stays(self):
        # chenyubo0629-design's send-back (#126): link-local got no data connection, the global one did; keep it
        dt_source.POWER_REQUESTS['192.168.124.27'] = 2
        dt_source.DATA_SEEN.add('240e:b8f:25d8:ba01::274')
        dt_source.note_data_reached('240e:b8f:25d8:ba01::e63')
        address, lines, pick, glob = self.serve()
        self.assertEqual(address, ipaddress.IPv6Address('240e:b8f:25d8:ba01::e63').packed)
        pick.assert_not_called()
        glob.assert_not_called()

    def test_no_data_connection_yet_still_falls_back_to_global(self):
        # issue #56's fallback is unchanged for a console that never opened a data connection
        dt_source.POWER_REQUESTS['192.168.124.27'] = dt_source.AUTO_GLOBAL_AFTER - 1
        address, lines, pick, glob = self.serve()
        self.assertEqual(address, self.GLOBAL)
        self.assertTrue(any('advertising a global IPv6 data address' in l for l in lines))

    def test_ipv4_data_connections_are_not_recorded(self):
        self.assertIsNone(dt_source.note_data_reached('192.168.124.25'))
        self.assertIsNone(dt_source.note_data_reached('::ffff:192.168.124.25'))
        self.assertIsNone(dt_source.DATA_REACHED['ipv6'])


class DataWatch(unittest.TestCase):
    """A send-back that stops after an answer: the details say whether a data connection came, what was advertised and
    whether the listener is open."""

    def setUp(self):
        reset_state()
        self.addCleanup(reset_state)

    def watch(self, then=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            timer = dt_source.watch_data_connection(ipaddress.IPv6Address('fe80::1').packed, seconds=0.05)
            if then:
                then()
            timer.join(2)
        return out.getvalue().strip()

    def test_says_when_no_data_connection_came(self):
        dt_source.note_data_reached('fe80::1%4')
        dt_source.DATA_REACHED['connections'] = 1
        line = self.watch()
        self.assertEqual(line, '[compat] no data connection 0.05 s after the answer: it advertised a link-local IPv6 '
                               'address (the address the last data connection reached), port %d; IPv6 data listener '
                               'not open; 1 data connections so far' % dt_source.DATA_PORT)
        self.assertEqual(app.data_address_note(line),
                         'No data connection 0.05 s after the answer: it advertised a link-local IPv6 address (the '
                         'address the last data connection reached), port %d; IPv6 data listener not open; 1 data '
                         'connections so far.' % dt_source.DATA_PORT)

    def test_quiet_when_the_data_connection_came(self):
        self.assertEqual(self.watch(lambda: dt_source.DATA_REACHED.update(connections=1)), '')


class DetailsNotes(unittest.TestCase):
    def test_the_answers_address_kind_without_the_address(self):
        note = app.data_address_note
        self.assertEqual(note('[compat] console info advertises data address IPv6 link-local fe80::d0ef:4686:7602:6a95 '
                              'port 1005'), "The answer points the PS5 at this computer's link-local IPv6 address, port 1005.")
        self.assertEqual(note('[compat] console info advertises data address IPv6 240e:b8f:25d8:ba01::e63 port 1005'),
                         "The answer points the PS5 at this computer's global IPv6 address, port 1005.")
        self.assertEqual(note('[compat] console info advertises data address IPv4 192.168.124.25 port 1005'),
                         "The answer points the PS5 at this computer's IPv4 address, port 1005.")
        self.assertEqual(note("[compat] the data connection reached this PC's link-local IPv6 address"),
                         "The data connection reached this computer's link-local IPv6 address.")
        self.assertEqual(note("[compat] advertising the IPv6 data address the PS5's last data connection reached "
                              "(link-local)"), 'The PS5 gets the same link-local IPv6 address its last data connection reached.')
        self.assertEqual(note("[compat] advertising a global IPv6 data address (the console hasn't opened the data "
                              "connection after 2 tries)"),
                         "The PS5 gets this computer's global IPv6 address (the PS5 hasn't opened the data connection "
                         "after 2 tries).")
        self.assertEqual(note('[compat] advertising a global IPv6 data address (DT_ADVERTISE=global)'),
                         "The PS5 gets this computer's global IPv6 address (Send over global IPv6 is on).")
        self.assertEqual(note('[compat] wanted a global IPv6 data address but found none; using link-local'),
                         'This computer has no global IPv6 address, so the PS5 gets its link-local one.')
        for other in ('[compat] the PS5 asked for the newer console info: IPv6 data, oracle keys',
                      "[data] connection from ('fe80::1%4', 5, 0, 4)", ''):
            self.assertIsNone(note(other))


class DataServerShutdown(unittest.TestCase):
    """data_server's accept loop when its listener is closed. Windows wakes a blocked accept() with WinError 10038 when
    the socket closes; Linux leaves it blocked, so a real socket can't show this the same way everywhere. A stand-in
    listener raises what Windows raises instead."""
    class Listener:
        def __init__(self, fd):
            self.fd = fd

        def accept(self):
            raise OSError(10038, 'An operation was attempted on something that is not a socket')

        def fileno(self):
            return self.fd

    def test_closed_listener_exits_cleanly(self):
        self.assertIsNone(dt_source.data_server(self.Listener(-1), '127.0.0.1', 0))

    def test_error_on_an_open_listener_is_raised(self):
        with self.assertRaises(OSError):
            dt_source.data_server(self.Listener(7), '127.0.0.1', 0)


if __name__ == '__main__':
    unittest.main()
