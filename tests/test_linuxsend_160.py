"""Linux send-back (Discord, 1.59.5, two Linux PCs, a PS5 on the latest system software): "The PS5 finds Save Garage at
the download part but won't find it at the send back part. It says waiting for PS5 but the PS5 doesn't find anything",
while Windows on the same network and PS5 sends back.

What was checked: from v1.58.0 to v1.59.5 the send-back's search listener (dt_source.discovery_server) only moved into
listen_socket (#333) with the same options (UDP 1006 on 0.0.0.0, SO_REUSEADDR off a Mac), and the 1.59.5 Linux build
answers a broadcast search. A download only sends to the PS5 and reads its answers (no inbound packet), while a
send-back needs the PS5's search broadcast to come in: a Linux firewall that keeps inbound UDP 1006 out, or another
program on UDP 1006, stops the send-back and leaves the download working. The job's details didn't say which.

Now, on Linux only, dt_source says what its search listener had and the app keeps it in Show details:
- the addresses UDP 1006 listens on (0.0.0.0: all) and this computer's addresses, the real adapters before docker and
  VM bridges, at most REPORT_ADDRESSES of them;
- the route toward the PS5 (DT_CONSOLE_HOST, which the app passes on Linux only and which nothing answers);
- any other socket on the same UDP port on this computer (/proc/net/udp), with its program when it is the user's;
- the firewall that is on, as far as a normal user can tell (ufw's settings, firewalld/OpenSnitch/Portmaster running);
- nothing from the PS5 on the search port 30 s and 120 s after the start, and how many datagrams came from others.
The PS5's address is "the PS5" in the details, as connection_note has it; Windows and a Mac get none of it.

A simulated PS5 on 127.0.0.1: nothing goes to the network."""
import io
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / 'vendor'), str(ROOT / 'engine' / 'workers'), str(ROOT / 'engine'), str(HERE)]
import test_mobile_engine as tm     # noqa: E402  (job_upload's runner, the console)
from poc import dt_source as dt     # noqa: E402

SEARCH = b'SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00030010\n'
LINUX = sys.platform.startswith('linux')


def free_udp_tcp(n=3):
    """n port numbers free for TCP and UDP on 127.0.0.1 (as tm.free_ports)."""
    out = []
    while len(out) < n:
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
                u.bind(('0.0.0.0', port))
        except OSError:
            continue
        if port not in out:
            out.append(port)
    return out


def fresh_seen():
    return {'console': 0, 'other': 0, 'others': set()}


class Report(unittest.TestCase):
    def test_off_linux_nothing_is_said_or_started(self):
        sock = Mock()
        for platform in ('win32', 'darwin', 'ios', 'android'):
            self.assertEqual(dt.listener_report(sock, 1006, '0.0.0.0', '192.168.1.50', platform=platform), [])
            self.assertFalse(dt.listener_report_wanted(platform))
        self.assertTrue(dt.listener_report_wanted('linux'))
        with patch.object(dt.sys, 'platform', 'linux'), patch.dict(os.environ, {'SAVEGARAGE_NETIFS': '1'}):
            self.assertFalse(dt.listener_report_wanted())     # a phone: its send-back announces itself

    def test_discovery_server_on_windows_and_mac_is_unchanged(self):
        class Stop(BaseException):
            pass
        for platform in ('win32', 'darwin'):
            sock = Mock()
            sock.recvfrom.side_effect = [(SEARCH, ('192.168.1.50', 50001)), Stop()]
            out = io.StringIO()
            with ExitStack() as stack:
                stack.enter_context(patch.dict(os.environ, {'DT_CONSOLE_IP': '', 'DT_CONSOLE_HOST': '192.168.1.50'}))
                stack.enter_context(patch.object(dt.sys, 'platform', platform))
                stack.enter_context(patch.object(dt, 'listen_socket', return_value=sock))
                stack.enter_context(patch.object(dt, 'LAST_SEARCH', [None, 0.0]))
                stack.enter_context(patch.object(dt, 'ADDRESS_PINNED', True))
                watch = stack.enter_context(patch.object(dt, 'search_watch'))
                stack.enter_context(patch('sys.stdout', new=out))
                with self.assertRaises(Stop):
                    dt.discovery_server(1006)
            self.assertNotIn(dt.REPORT_TAG, out.getvalue(), platform)
            watch.assert_not_called()
            sock.sendto.assert_called_once_with(dt.srch_response(), ('192.168.1.50', 50001))

    def test_a_report_that_fails_never_stops_the_listener(self):
        class Stop(BaseException):
            pass
        sock = Mock()
        sock.recvfrom.side_effect = [(SEARCH, ('192.168.1.50', 50001)), Stop()]
        out = io.StringIO()
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {'DT_CONSOLE_IP': '', 'DT_CONSOLE_HOST': '192.168.1.50'}))
            stack.enter_context(patch.object(dt.sys, 'platform', 'linux'))
            stack.enter_context(patch.object(dt, 'listen_socket', return_value=sock))
            stack.enter_context(patch.object(dt, 'LAST_SEARCH', [None, 0.0]))
            stack.enter_context(patch.object(dt, 'ADDRESS_PINNED', True))
            stack.enter_context(patch.object(dt, 'SEARCH_SEEN', fresh_seen()))
            stack.enter_context(patch.object(dt, 'listener_report', side_effect=RuntimeError('boom')))
            stack.enter_context(patch.object(dt, 'search_watch'))
            stack.enter_context(patch('sys.stdout', new=out))
            with self.assertRaises(Stop):
                dt.discovery_server(1006)
            self.assertEqual(dt.SEARCH_SEEN['console'], 1)
        self.assertIn('[ddp] search port: no report (RuntimeError)', out.getvalue())
        sock.sendto.assert_called_once_with(dt.srch_response(), ('192.168.1.50', 50001))

    def test_quiet_lines(self):
        with patch.object(dt, 'SEARCH_SEEN', fresh_seen()):
            self.assertEqual(dt.quiet_line(1006, '192.168.1.50', 30.0),
                             '[ddp] search port: nothing from the PS5 at 192.168.1.50 on UDP 1006 in 30 s; '
                             'nothing from any other device either')
            dt.note_search('192.168.1.7', '192.168.1.50')
            dt.note_search('192.168.1.7', '192.168.1.50')
            self.assertEqual(dt.quiet_line(1006, '192.168.1.50', 120.0),
                             '[ddp] search port: nothing from the PS5 at 192.168.1.50 on UDP 1006 in 120 s; '
                             '2 datagrams from other devices (192.168.1.7)')
            dt.note_search('192.168.1.50', '192.168.1.50')
            self.assertIsNone(dt.quiet_line(1006, '192.168.1.50', 30.0))
        with patch.object(dt, 'SEARCH_SEEN', fresh_seen()):      # the PS5 unknown: anything that came counts
            self.assertIn('nothing from any device on UDP 1006', dt.quiet_line(1006, '', 30.0))
            dt.note_search('192.168.1.7', '')
            self.assertIsNone(dt.quiet_line(1006, '', 30.0))

    def test_search_watch_says_each_mark_until_the_ps5_searches(self):
        out = io.StringIO()
        seen = fresh_seen()

        def sleep(seconds):
            if len(out.getvalue().splitlines()) == 1:
                seen['console'] = 1         # the PS5's search arrives after the first line
        with patch.object(dt, 'SEARCH_SEEN', seen), patch('sys.stdout', new=out):
            dt.search_watch(1006, '192.168.1.50', marks=(30.0, 120.0, 300.0), sleep=sleep)
        self.assertEqual(out.getvalue().splitlines(),
                         ['[ddp] search port: nothing from the PS5 at 192.168.1.50 on UDP 1006 in 30 s; '
                          'nothing from any other device either'])

    def test_proc_udp_sockets_and_owners(self):
        with tempfile.TemporaryDirectory() as d:
            udp = Path(d) / 'udp'
            udp.write_text(
                '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'
                '  1: 00000000:03EE 00000000:0000 07 00000000:00000000 00:00000000 00000000  1000        0 4242 2\n'
                '  2: 0100007F:03EE 00000000:0000 07 00000000:00000000 00:00000000 00000000  1000        0 4343 2\n'
                '  3: 00000000:0035 00000000:0000 07 00000000:00000000 00:00000000 00000000     0        0 99 2\n')
            self.assertEqual(dt.proc_udp_sockets(1006, tables=(str(udp), str(Path(d) / 'missing'))), [4242, 4343])
            proc = Path(d) / 'proc'
            (proc / '77' / 'fd').mkdir(parents=True)
            (proc / '77' / 'comm').write_text('SaveGarage\n')
            os.symlink('socket:[4242]', proc / '77' / 'fd' / '5')
            os.symlink('/dev/null', proc / '77' / 'fd' / '0')
            self.assertEqual(dt.socket_owners([4242, 4343], proc=str(proc)), {4242: 'pid 77 SaveGarage'})

    def test_firewall_state(self):
        with tempfile.TemporaryDirectory() as d:
            proc = Path(d) / 'proc'
            proc.mkdir()
            conf = Path(d) / 'ufw.conf'
            self.assertEqual(dt.firewall_state(str(conf), str(proc)), 'none of ufw, firewalld, OpenSnitch or Portmaster on')
            conf.write_text('# ENABLED=yes\nENABLED=no\n')
            self.assertEqual(dt.firewall_state(str(conf), str(proc)), 'none of ufw, firewalld, OpenSnitch or Portmaster on')
            conf.write_text('ENABLED=yes\nLOGLEVEL=low\n')
            for pid, name in (('12', 'firewalld'), ('13', 'bash'), ('14', 'firewalld')):
                (proc / pid).mkdir()
                (proc / pid / 'comm').write_text(name + '\n')
            self.assertEqual(dt.firewall_state(str(conf), str(proc)), 'ufw on, firewalld running')

    def test_the_real_adapters_come_first(self):
        rows = {'docker0': ['172.17.0.1'], 'br-5201': ['172.22.0.1'], 'wlp2s0': ['192.168.1.20'], 'lo': ['127.0.0.1'],
                'enp3s0': ['10.0.0.4'], 'virbr0': ['192.168.122.1']}
        fake = SimpleNamespace(net_if_addrs=lambda: {name: [SimpleNamespace(family=socket.AF_INET, address=ip) for ip in ips]
                                                     for name, ips in rows.items()})
        with patch.dict(sys.modules, {'psutil': fake}), patch.object(dt, 'netifs_wanted', return_value=False):
            got = dt.interface_ipv4s()
        self.assertEqual(got[:2], [('enp3s0', '10.0.0.4'), ('wlp2s0', '192.168.1.20')])
        self.assertEqual({name for name, _ in got[2:]}, {'docker0', 'br-5201', 'virbr0'})


@unittest.skipUnless(LINUX, 'the search listener report is Linux only')
class SimulatedPS5(unittest.TestCase):
    """The send tool as the app starts it, with a PS5 on 127.0.0.1 searching it (no network)."""

    def run_tool(self, ports, extra_socket=False):
        command, data, search = ports
        held = None
        if extra_socket:            # another program on the search port (as a stale tool would hold it)
            held = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            held.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            held.bind(('0.0.0.0', search))
            self.addCleanup(held.close)
        d = tempfile.mkdtemp()
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / 'vendor'), str(ROOT / 'engine')]),
                   DT_PORT=str(command), DT_DATA_PORT=str(data), DT_DISCOVERY_PORT=str(search),
                   DT_LOG=os.path.join(d, 'dt-source.log'), DT_ORACLE_HOST='127.0.0.1', DT_ORACLE_PORT='9',
                   DT_SYSTEM_VERSION='14400001', DT_CONSOLE_HOST='127.0.0.1')
        env.pop('DT_CONSOLE_IP', None)
        p = subprocess.Popen([sys.executable, '-u', '-m', 'poc.dt_source'], cwd=d, env=env, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close(), p.stdin.close()))
        log = Path(d) / 'dt-source.log'
        until = time.monotonic() + 20
        while time.monotonic() < until and 'firewall:' not in (log.read_text() if log.exists() else ''):
            time.sleep(0.05)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as ps5:
            ps5.settimeout(3)
            ps5.sendto(SEARCH, ('127.0.0.1', search))
            answer = ps5.recvfrom(4096)[0]
        time.sleep(0.2)
        return answer, log.read_text()

    def test_the_search_is_answered_and_the_report_says_where_it_listens(self):
        answer, out = self.run_tool(free_udp_tcp())
        self.assertTrue(answer.startswith(b'HTTP/1.1 200 Ok\nhost-id:020000000001\n'), answer)
        lines = [l for l in out.splitlines() if dt.REPORT_TAG in l]
        self.assertRegex(lines[0], r'search port UDP \d+ open on 0\.0\.0\.0 \(every address of this computer\); this computer: ')
        self.assertIn('the route toward the PS5 at 127.0.0.1 leaves from 127.0.0.1', out)
        self.assertRegex(out, r'search port: firewall: ')
        self.assertNotIn('more socket', out)
        self.assertIn('[ddp] 127.0.0.1: SRCH', out)

    def test_another_socket_on_the_search_port_is_named(self):
        answer, out = self.run_tool(free_udp_tcp(), extra_socket=True)
        self.assertRegex(out, r'search port: 1 more socket on UDP \d+ on this computer \(pid %d [^)]*\): the PS5\'s '
                              r'search can go to it instead' % os.getpid())


class App(unittest.TestCase):
    def test_listener_note(self):
        import app
        self.assertIsNone(app.listener_note('[ddp] 192.168.1.50: SRCH', '192.168.1.50'))
        self.assertIsNone(app.listener_note('[tcp] source listening on 1004', '192.168.1.50'))
        self.assertEqual(app.listener_note('[dt] [ddp] search port: the route toward the PS5 at 192.168.1.50 leaves from '
                                           '192.168.1.20 (wlp2s0)\n', '192.168.1.50'),
                         'search port: the route toward the PS5 leaves from 192.168.1.20 (wlp2s0)')
        self.assertEqual(app.listener_note('[ddp] search port: nothing from the PS5 at 192.168.1.50 on UDP 1006 in 30 s; '
                                           '1 datagram from other devices (192.168.1.7)', '192.168.1.50'),
                         'search port: nothing from the PS5 on UDP 1006 in 30 s; 1 datagram from other devices '
                         '(192.168.1.7)')
        self.assertEqual(app.listener_note('[ddp] search port UDP 1006 open on 0.0.0.0 (every address of this computer); '
                                           'this computer: 81.2.69.160 (eth0), 172.17.0.1 (docker0)', '192.168.1.50'),
                         'search port UDP 1006 open on 0.0.0.0 (every address of this computer); this computer: '
                         'a public address (eth0), 172.17.0.1 (docker0)')

    def upload(self, platform, lines=()):
        """job_upload with the send tool's output `lines`: (its environment, the job's log lines)."""
        import app
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            session = Path(d) / 'session'
            (session / 'upload').mkdir(parents=True)
            (session / 'upload' / 'generated-upload-manifest.json').write_text(
                '{"1": {"files": [{"path": "a", "size": 8}]}}')
            stack.enter_context(patch.dict(app.STATE, {
                'session': str(session), 'console': dict(tm.CONSOLE), 'title': 'game', 'slots': [],
                'user': {'name': 'Player', 'id': '10000001'}, 'entryId': 1}))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request', 'stage'):
                stack.enter_context(patch.object(app, name))
            log = stack.enter_context(patch.object(app, 'log'))
            stack.enter_context(patch.object(app.slotreuse, 'invalidate_group'))
            for name, value in dict(DT_PORTS={'command': 1004, 'data': 1005, 'discovery': 1006}, DT_ANNOUNCE=False,
                                    DT_ANNOUNCE_AFTER=0, DT_ADVERTISE='', CFG={}).items():
                stack.enter_context(patch.object(app, name, value))
            stack.enter_context(patch.object(app.sys, 'platform', platform))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=list(lines))))
            with self.assertRaises(app.Fail):
                app.job_upload()
        return spawn.call_args.kwargs['env'], [c.args[0] for c in log.call_args_list if c.args]

    def test_linux_names_the_ps5_for_the_report_only(self):
        env, _ = self.upload('linux')
        self.assertEqual(env['DT_CONSOLE_HOST'], tm.CONSOLE['host'])
        self.assertFalse({'DT_CONSOLE_IP', 'DT_ANNOUNCE_AFTER'} & set(env))     # nothing is announced on Linux

    def test_windows_and_mac_are_unchanged(self):
        for platform in ('win32', 'darwin'):
            env, _ = self.upload(platform)
            self.assertNotIn('DT_CONSOLE_HOST', env, platform)

    def test_the_report_goes_in_the_details_without_the_ps5s_address(self):
        host = tm.CONSOLE['host']
        _, logged = self.upload('linux', [
            '[dt] [ddp] listening on UDP 1006\n',
            '[ddp] search port UDP 1006 open on 0.0.0.0 (every address of this computer); this computer: '
            '192.168.1.20 (wlp2s0)\n',
            '[ddp] search port: the route toward the PS5 at %s leaves from 192.168.1.20 (wlp2s0)\n' % host,
            '[ddp] search port: firewall: ufw on (it has to let the PS5 in on UDP 1006 and TCP 1004 and 1005)\n',
            '[ddp] search port: nothing from the PS5 at %s on UDP 1006 in 30 s; nothing from any other device '
            'either\n' % host])
        self.assertIn('search port UDP 1006 open on 0.0.0.0 (every address of this computer); this computer: '
                      '192.168.1.20 (wlp2s0)', logged)
        self.assertIn('search port: the route toward the PS5 leaves from 192.168.1.20 (wlp2s0)', logged)
        self.assertIn('search port: firewall: ufw on (it has to let the PS5 in on UDP 1006 and TCP 1004 and 1005)', logged)
        self.assertIn('search port: nothing from the PS5 on UDP 1006 in 30 s; nothing from any other device either', logged)
        self.assertFalse([l for l in logged if host in l])


if __name__ == '__main__':
    unittest.main()
