"""1.56.0: the pairing and power-step failures players hit on 1.55.0.

- The PS5's answers to the power request (0x91) are named from its SCE_DATA_TRANSFER_ERROR_PROTOCOL_* list (0x11 and
  0x17 match the two already proven); 0x12 is AUTH_TIMEOUT, the PS5's own wait for its power button (swetoon, 14.40),
  and gets a card of its own. It stays console_rejected in the engine, though its name has "timeout" in it.
- "EOFError: connection closed after 0/24 bytes" at need_power (lllsicxzerlll) is power_closed: the PS5 went into rest
  mode or turned off. No automatic second try (one straight away can't reach it); the card says restart it fully.
- A pairing that times out says whether the PS5's search reached this computer (vendor/poc/dt_pair.py).
- A failed pairing's firewall step is the computer's own: Windows, Mac (firewall and Local Network), Linux (a Mac was shown
  the Windows steps), with what helped on 7 Dec: Start pairing first, hotspot test, no guest/college Wi-Fi, pair again.
- Allow Save Garage through Windows Firewall says why it couldn't add the rules (winfirewall.allow reason) and how to
  add them by hand (manual), not just "the firewall rules couldn't be added" (0enj).
- The power step: clearer words, and after 90 s without progress, what to check (kingdesta, factory-reset PS5).
- Every new text in all 14 languages."""
import io
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(Path(__file__).resolve().parent)]
import app                                          # noqa: E402
import winfirewall as W                             # noqa: E402
from poc import dt_backend, dt_pair                 # noqa: E402
from test_problem_cards import JS, LANGS, between, card_texts, node, HEX   # noqa: E402

PROG = r'C:\Save Garage\app\python\python.exe'
CONSOLE = {'hostId': 'AABBCCDDEEFF', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14400005'}


# ---------------------------------------------------------------- the PS5's answer to the power request
class FakeChannel:
    """DtChannel for download(): answers the 0x91 request with the given results, in turn."""
    answers = []

    def __init__(self, *a, **kw):
        self.left = list(FakeChannel.answers)

    def request(self, cmd, body=b''):
        return 1

    def response(self, cmd, sub):
        r = self.left.pop(0)
        if isinstance(r, Exception):
            raise r
        return r, b''

    def close(self):
        pass


def run_power(answers):
    """dt_backend.download() up to the power request, with the PS5 answering `answers`. (error, emitted events)"""
    FakeChannel.answers = answers
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, redirect_stdout(out), \
            patch.object(dt_backend, 'launch_console', return_value={}), patch.object(dt_backend, 'channel_host', return_value='192.0.2.10'), \
            patch.object(dt_backend, 'discovery_versions', return_value=(0x140, 0x14400005)), \
            patch.object(dt_backend, 'discovery_host_id', return_value='AABBCCDDEEFF'), \
            patch.object(dt_backend, 'power_request_prefix', return_value=b'p' * 32), \
            patch.object(dt_backend, 'hardware_id', return_value=3), patch.object(dt_backend, 'build_power_request_body', return_value=b''), \
            patch.object(dt_backend, 'DtChannel', FakeChannel), \
            patch.object(dt_backend, 'open_data_channel', side_effect=AssertionError('approved')):
        opts = {'oracleHost': '127.0.0.1', 'clientHost': '192.0.2.10', 'output': folder, 'interface': '',
                'approvalPrefixPath': str(Path(folder) / 'prefix'), 'hostId': 'AABBCCDDEEFF', 'systemVersion': '14400005'}
        try:
            dt_backend.download(opts)
            err = None
        except Exception as exc:                       # what dl_worker reports: 'Type: message'
            err = '%s: %s' % (type(exc).__name__, exc)
    return err, [json.loads(line) for line in out.getvalue().splitlines() if line.startswith('{')]


class PowerResults(unittest.TestCase):
    def test_the_table_matches_the_two_proven_answers(self):
        self.assertEqual(dt_backend.POWER_RESULTS[0x11], 'AUTH_NO_ACCOUNT')       # "Request User is not exist."
        self.assertEqual(dt_backend.POWER_RESULTS[0x17], 'MISMATCH_HARDWARE')     # the hardware ID
        self.assertEqual(dt_backend.POWER_RESULTS[0x12], 'AUTH_TIMEOUT')
        self.assertEqual(dt_backend.power_result_name(0x12), ' (AUTH_TIMEOUT)')
        self.assertEqual(dt_backend.power_result_name(0x99), '')

    def test_0x12_after_the_power_prompt_is_named(self):
        err, events = run_power([33, 0x12])
        self.assertIn('powerRequired', [e['type'] for e in events])
        self.assertEqual(err, "RuntimeError: client rejected Data Transfer with result 0x12 (AUTH_TIMEOUT). "
                              "The PS5's wait for its power button ran out.")
        # what the engine makes of it: still the PS5's refusal, not the power button's own timeout
        self.assertEqual(app.download_error(err, 'need_power', []), 'console_rejected')

    def test_0x11_keeps_its_hint_and_the_page_still_finds_it(self):
        err, _ = run_power([0x11])
        self.assertTrue(err.startswith('RuntimeError: client rejected Data Transfer with result 0x11 (AUTH_NO_ACCOUNT). Stored pairing'), err)
        self.assertEqual(app.download_error(err, 'connecting', []), 'console_rejected')

    def test_an_unknown_result_has_no_name(self):
        err, _ = run_power([0x99])
        self.assertEqual(err, 'RuntimeError: client rejected Data Transfer with result 0x99.')

    def test_the_ps5_closing_at_the_power_prompt(self):
        err, _ = run_power([33, EOFError('connection closed after 0/24 bytes')])
        self.assertEqual(err, 'EOFError: connection closed after 0/24 bytes')
        self.assertEqual(app.download_error(err, 'need_power', []), 'power_closed')


class DownloadErrors(unittest.TestCase):
    def test_codes(self):
        cases = [('EOFError: connection closed after 0/24 bytes', 'need_power', 'power_closed'),
                 ('ConnectionResetError: [WinError 10054] An existing connection was forcibly closed by the remote host', 'need_power', 'power_closed'),
                 ('EOFError: connection closed after 0/24 bytes', 'connecting', 'download_failed'),       # before the prompt: as before
                 ('EOFError: connection closed after 0/24 bytes', 'downloading', 'download_failed'),
                 ('TimeoutError: timed out', 'need_power', 'power_timeout'),
                 ('TimeoutError: timed out', 'connecting', 'console_timeout'),
                 ('RuntimeError: client rejected Data Transfer with result 0x12 (AUTH_TIMEOUT).', 'need_power', 'console_rejected'),
                 ('RuntimeError: client rejected Data Transfer with a hardware mismatch (0x17).', 'connecting', 'console_rejected')]
        for err, reached, want in cases:
            self.assertEqual(app.download_error(err, reached, []), want, (err, reached))

    def run_job(self, err, stage):
        tries = []

        def tried(opts):
            tries.append(opts)
            return {'entries': [], 'users': [], 'nosave': False, 'err': err, 'files': 0, 'chosen': None, 'stage': stage}
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'paired': True}), patch.dict(app.JOB), \
                patch.object(app.G, 'reachable', return_value=True), patch.object(app, 'relay'), \
                patch.object(app, 'download_try', side_effect=tried), patch.object(app, 'pause', return_value=False):
            with self.assertRaises(app.Fail) as got:
                app.job_download()
        return got.exception, len(tries)

    def test_no_second_try_when_the_ps5_closed_at_the_power_prompt(self):
        # a try straight away reaches a PS5 going into rest mode: the card asks for a full restart instead
        fail, n = self.run_job('EOFError: connection closed after 0/24 bytes', 'need_power')
        self.assertEqual((fail.code, n), ('power_closed', 1))
        self.assertIn('0/24 bytes', fail.detail)
        fail, n = self.run_job('RuntimeError: client rejected Data Transfer with result 0x12 (AUTH_TIMEOUT).', 'need_power')
        self.assertEqual((fail.code, n), ('console_rejected', 1))


# ---------------------------------------------------------------- pairing: did the PS5's search arrive
def free_port(kind):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class PairingSearch(unittest.TestCase):
    def pair(self, search, launch=False):
        udp, tcp = free_port(socket.SOCK_DGRAM), free_port(socket.SOCK_STREAM)
        with tempfile.TemporaryDirectory() as folder:
            opts = {'ps5Ip': '127.0.0.1', 'hostId': 'AABBCCDDEEFF', 'systemVersion': '14400005', 'oracleHost': '127.0.0.1',
                    'oraclePort': 9, 'prefixPath': str(Path(folder) / 'prefix'), 'duration': 2}
            answers = []
            if search:
                def ps5():
                    time.sleep(0.4)
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                        s.settimeout(2)
                        s.sendto(b'SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00030010\n', ('127.0.0.1', udp))
                        answers.append(s.recvfrom(4096)[0])
                        for _ in range(2 if launch else 0):     # "where do I connect", twice: one status line
                            s.sendto(b'LAUNCH4 * HTTP/1.1\ndevice-discovery-protocol-version:00030010\n', ('127.0.0.1', udp))
                            answers.append(s.recvfrom(4096)[0])
                threading.Thread(target=ps5, daemon=True).start()
            out = io.StringIO()
            with redirect_stdout(out), self.assertRaises(TimeoutError) as got:
                dt_pair.pair(opts, discovery_port=udp, command_port=tcp, bind_ip='127.0.0.1')
        return str(got.exception), [json.loads(x) for x in out.getvalue().splitlines()], answers

    def test_no_search_arrived(self):
        msg, events, _ = self.pair(False)
        self.assertEqual(msg, 'pairing timed out before the PS5 request arrived; no search from the PS5 reached this computer')
        self.assertNotIn('PS5 search received', json.dumps(events))

    def test_the_search_arrived_and_was_answered(self):
        msg, events, answers = self.pair(True)
        self.assertEqual(msg, "pairing timed out before the PS5 request arrived; the PS5's search reached this computer; "
                              "the PS5 never asked where to connect")
        self.assertEqual([e['message'] for e in events if 'search' in e.get('message', '')], ['PS5 search received; Save Garage Pairing answered.'])
        self.assertIn(b'host-name:Save Garage Pairing', answers[0])
        self.assertNotIn('asked where to connect', json.dumps(events))

    def test_the_ps5_asked_where_to_connect_and_never_connected(self):
        # GitHub #333: LAUNCH4 is answered with a status line for the Pair step's details, and the timeout says the PS5
        # asked but its TCP connection never came, so a lost LAUNCH4 and a blocked TCP port read differently
        msg, events, answers = self.pair(True, launch=True)
        tcp = re.search(r'on TCP (\d+)$', msg).group(1)
        self.assertEqual(msg, "pairing timed out before the PS5 request arrived; the PS5's search reached this computer; "
                              f"the PS5 asked where to connect but never connected to this computer on TCP {tcp}")
        asked = [e['message'] for e in events if 'asked where to connect' in e.get('message', '')]
        self.assertEqual(asked, [f'PS5 asked where to connect; Save Garage Pairing answered 127.0.0.1, TCP {tcp}. '
                                 f'Waiting for the PS5 to connect on TCP {tcp}.'])
        self.assertTrue(all(e['type'] == 'status' for e in events))
        self.assertNotIn('connected', asked[0])         # job_pair's pair_reading stage waits for the PS5's TCP connection
        self.assertIn(b'host-address:00000000000000000000ffff7f000001', answers[1])      # the answers are as before
        self.assertIn(f'host-request-port:{tcp}'.encode(), answers[2])

    def test_the_error_line_carries_how_far_the_ps5_got(self):
        out = io.StringIO()
        boom = TimeoutError('pairing timed out before the PS5 request arrived; no search from the PS5 reached this computer')
        with redirect_stdout(out), patch.object(sys, 'argv', ['dt_pair', '-']), patch.object(sys, 'stdin', io.StringIO('{}\n')), \
                patch.object(dt_pair, 'pair', side_effect=boom), self.assertRaises(SystemExit):
            dt_pair.main()
        self.assertEqual(json.loads(out.getvalue())['message'],
                         'Pairing stopped (TimeoutError: pairing timed out before the PS5 request arrived; no search from the PS5 '
                         "reached this computer). Check the PS5, your network, and this computer's firewall.")
        out = io.StringIO()                         # asked where to connect, never connected: the firewall and network hint
        boom = TimeoutError("pairing timed out before the PS5 request arrived; the PS5's search reached this computer; "
                            "the PS5 asked where to connect but never connected to this computer on TCP 1004")
        with redirect_stdout(out), patch.object(sys, 'argv', ['dt_pair', '-']), patch.object(sys, 'stdin', io.StringIO('{}\n')), \
                patch.object(dt_pair, 'pair', side_effect=boom), self.assertRaises(SystemExit):
            dt_pair.main()
        msg = json.loads(out.getvalue())['message']
        self.assertTrue(msg.endswith("on TCP 1004). Usually this computer's firewall or the network blocks it: allow Save Garage "
                                     "in the firewall for the active network (on Windows, the Private profile), keep the PS5 "
                                     "and this computer on the same router, and use no guest Wi-Fi or VPN."), msg)
        self.assertNotIn('oracle', msg)
        self.assertNotIn('\u2014', msg)
        out = io.StringIO()                         # any other error still says only its type (no console or account values)
        with redirect_stdout(out), patch.object(sys, 'argv', ['dt_pair', '-']), patch.object(sys, 'stdin', io.StringIO('{}\n')), \
                patch.object(dt_pair, 'pair', side_effect=ValueError('secret AABBCCDDEEFF')), self.assertRaises(SystemExit):
            dt_pair.main()
        self.assertNotIn('AABBCCDDEEFF', out.getvalue())

    def test_job_pair_reading_line_is_unchanged(self):
        # job_pair moves to pair_reading on a status line with "connected"; the search line must not
        self.assertNotIn('connected', 'PS5 search received; Save Garage Pairing answered.')


# ---------------------------------------------------------------- Windows Firewall: why the rules couldn't be added
def win(code=0, local_allow='NotConfigured', service='Running', third=None, add=True, raise_on_add=None):
    """run= for winfirewall: the status PowerShell, and the elevated add (adding the rules when code is 0 and add)."""
    rules = []

    def run(cmd, **kw):
        script = cmd[-1]
        if 'Start-Process' in script:
            if raise_on_add:
                raise raise_on_add
            if code == 0 and add:
                rules.extend([{'name': W.RULE_TCP, 'action': 'Allow', 'profile': 'Private', 'protocol': 'TCP', 'port': '1004-1005', 'program': PROG},
                              {'name': W.RULE_UDP, 'action': 'Allow', 'profile': 'Private', 'protocol': 'UDP', 'port': '1006', 'program': PROG}])
            return subprocess.CompletedProcess(cmd, code, '', '')
        raw = {'rules': rules, 'profiles': [{'alias': 'Wi-Fi', 'category': 'Private'}],
               'firewall': [{'name': n, 'enabled': 'True'} for n in ('Domain', 'Private', 'Public')], 'thirdParty': third,
               'localRules': [{'name': n, 'allow': local_allow} for n in ('Domain', 'Private', 'Public')], 'service': service}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(raw), '')
    return run


class FirewallReasons(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def allow(self, run, program=PROG, data=None):
        return W.allow(data or self.data, program, run=run)

    def test_status_reads_the_policy_and_the_service(self):
        self.assertIn('AllowLocalFirewallRules', W.PS_STATUS)
        self.assertIn('-PolicyStore ActiveStore', W.PS_STATUS)
        self.assertIn('mpssvc', W.PS_STATUS)
        s = W.status(PROG, run=win(local_allow='False', service='Stopped'))
        self.assertTrue(s['localRulesOff'] and s['serviceOff'])
        s = W.status(PROG, run=win())
        self.assertFalse(s['localRulesOff'] or s['serviceOff'])
        # an older status without those (or a PowerShell that gave nothing for them) says neither
        s = W.evaluate({'rules': []}, PROG)
        self.assertFalse(s['localRulesOff'] or s['serviceOff'])

    def test_added(self):
        r = self.allow(win())
        self.assertEqual(r['result'], 'added')
        self.assertNotIn('reason', r)

    def test_each_reason(self):
        cases = [(win(code=2), 'elevation'),                                   # Start-Process -Verb RunAs itself failed
                 (win(code=1), 'refused'),
                 (win(code=1, third=['McAfee Firewall']), 'refused'),              # 0enj had McAfee; 1.58.0: a failed add is Windows refusing
                 (win(code=0, add=False, third=['McAfee Firewall']), 'third_party'),
                 (win(code=0, add=False), 'missing'),
                 (win(code=0, local_allow='False'), 'policy'),                     # rules added, but Windows ignores them
                 (win(code=1, local_allow='False'), 'policy'),
                 (win(code=1, service='Stopped'), 'service'),
                 (win(raise_on_add=subprocess.TimeoutExpired('powershell', 300)), 'timeout'),
                 (win(raise_on_add=FileNotFoundError('powershell')), 'powershell')]
        for run, want in cases:
            r = self.allow(run)
            self.assertEqual((r['result'], r.get('reason')), ('failed', want), want)
            self.assertNotIn('manual', r)       # GitHub #345: no command to paste; the page shows the steps in clicks

    def test_cancelled_stays_cancelled(self):
        r = self.allow(win(code=W.CANCELLED))
        self.assertEqual(r['result'], 'cancelled')
        self.assertNotIn('reason', r)

    def test_a_quote_in_the_path(self):
        self.assertEqual(self.allow(win(), program='C:\\a"b\\python.exe')['reason'], 'path')
        # 1.57.0: no script file any more, so a data folder that can't be written doesn't matter
        self.assertEqual(self.allow(win(), data=self.data / 'missing' / 'folder')['result'], 'added')

    def test_no_command_to_paste(self):
        # GitHub #345: Save Garage never asks the player to paste PowerShell, so allow() hands none to the page
        self.assertFalse(hasattr(W, 'manual_command'))
        self.assertNotIn('manual', self.allow(win(), program='C:\\a"b\\python.exe'))


# ---------------------------------------------------------------- the page
@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Cards(unittest.TestCase):
    def test_0x12_and_the_closed_connection(self):
        out = node("""console.log(JSON.stringify([
          problemOf({code: 'console_rejected', detail: "client rejected Data Transfer with result 0x12 (AUTH_TIMEOUT). The PS5's wait for its power button ran out."}, {kind: 'download'}),
          problemOf({code: 'console_rejected', detail: 'client rejected Data Transfer with result 0x12.'}, {kind: 'download'}),
          problemOf({code: 'power_closed', detail: 'EOFError: connection closed after 0/24 bytes'}, {kind: 'download'}),
          problemOf({code: 'console_rejected', detail: 'client rejected Data Transfer with result 0x11 (AUTH_NO_ACCOUNT). Stored pairing may be for a different PSN user; pair this PS5 again.'}),
          problemOf({code: 'console_rejected', detail: 'client rejected Data Transfer with result 0x13 (AUTH_FAILED).'})]));""")
        self.assertEqual([p['key'] for p in out], ['ps5_auth_timeout', 'ps5_auth_timeout', 'power_closed', 'ps5_user_unknown', 'console_rejected'])
        auth, _, closed = out[:3]
        self.assertEqual(auth['title'], 'Your PS5 didn’t count the power button press')
        self.assertEqual(auth['fix'], {'act': 'download', 'label': 'Download again'})
        self.assertIn('Restart PS5', json.dumps(auth['steps']))
        self.assertIn('Forget pairing', json.dumps(auth['steps']))
        self.assertIn('AUTH_TIMEOUT', auth['raw'])                      # the PS5's own words stay, under Show details
        self.assertEqual(closed['title'], 'Your PS5 closed the connection at the power button step')
        self.assertIn('rest mode', closed['why'])
        self.assertIn('Restart PS5', json.dumps(closed['steps']))
        self.assertEqual(closed['fix'], {'act': 'download', 'label': 'Download again'})
        self.assertEqual(closed['help'], ['download', 'power'])
        for p in out:
            self.assertNotRegex(p['title'], HEX)
            for t in [p['title'], p['why']] + [x for s in p['steps'] for x in (s if isinstance(s, list) else [s])]:
                self.assertNotIn('—', t)

    def test_pairing_steps_are_this_computers(self):
        out = node("""const f = os => problemOf({code: 'pair_failed', detail: 'Pairing stopped (TimeoutError).'}, {kind: 'pair', os});
          console.log(JSON.stringify({win: f('win'), mac: f('mac'), linux: f('linux'), none: f('')}));""")
        txt = {k: json.dumps(v['steps']) for k, v in out.items()}
        self.assertIn('Allow Save Garage through Windows Firewall', txt['win'])
        self.assertEqual(out['win']['fix2']['act'], 'fw-allow')
        for os in ('mac', 'linux', 'none'):
            self.assertNotIn('Windows', txt[os], os)                    # a Mac was shown the Windows steps (isothereal_)
            self.assertNotIn('fix2', out[os])
        self.assertIn('Local Network', txt['mac'])
        self.assertIn('Firewall', txt['mac'])
        self.assertIn('ufw', txt['linux'])
        for k, p in out.items():
            self.assertLessEqual(len(p['steps']), 5)
            self.assertIn('hotspot', txt[k])                           # what helped on 7 Dec
            self.assertIn('college', txt[k])
            self.assertIn('Start pairing first', txt[k])
            self.assertIn('Forget pairing', txt[k])
            self.assertEqual(p['fix'], {'act': 'pair', 'label': 'Start pairing again'})
            self.assertEqual(p['help'], ['connect', 'ce-112025'])

    def test_pairing_says_how_far_the_ps5_got(self):
        out = node("""const f = d => problemOf({code: 'pair_failed', detail: d}, {kind: 'pair', os: 'win'}).why;
          console.log(JSON.stringify([f("Pairing stopped (TimeoutError: pairing timed out before the PS5 request arrived; no search from the PS5 reached this computer). Check the PS5, your network, and this computer's firewall."),
            f("Pairing stopped (TimeoutError: pairing timed out before the PS5 request arrived; the PS5's search reached this computer). Check the PS5, your network, and this computer's firewall."),
            f("Pairing stopped (TimeoutError). Check the PS5, your network, and this computer's firewall."),
            f("Pairing stopped (TimeoutError: pairing timed out before the PS5 request arrived; the PS5's search reached this computer; the PS5 asked where to connect but never connected to this computer on TCP 1004). Usually this computer's firewall or the network blocks it.")]));""")
        self.assertIn('never reached this computer', out[0])
        self.assertIn('found Save Garage', out[1])
        self.assertIn('asked where to connect, but its connection never reached this computer', out[3])
        self.assertEqual(out[2], 'Your PS5 didn’t pair with Save Garage in time. A firewall on this computer, or a network that keeps devices apart, is the most common cause.')

    def test_the_power_step(self):
        hint = between(JS, '  const POWER_STUCK_AFTER', '  function renderJob()')
        out = node(hint + """
          console.log(JSON.stringify([powerStuckHint({stage: 'need_power', stageElapsed: 30}), powerStuckHint({stage: 'need_power', stageElapsed: 95}),
            powerStuckHint({stage: 'connecting', stageElapsed: 300}), powerStuckHint({stage: 'need_power', stageElapsed: null})]));""")
        self.assertEqual(out[0], '')
        self.assertIn('Nothing happening after you pressed it?', out[1])
        self.assertIn('Restart PS5', out[1])
        self.assertIn('just reset', out[1])
        self.assertIn('data-help="download" data-entry="power">More help', out[1])
        self.assertEqual(out[2:], ['', ''])
        job = between(JS, 'function renderJob()', '// for an error a sign-in fixes')
        self.assertIn('${powerStuckHint(job)}', job)
        self.assertIn('not the PS button on the controller', job)
        self.assertNotIn('Hold the PS5 power button', JS)

    def test_firewall_failure_reasons_all_have_words(self):
        engine = set(re.findall(r'^#   ([a-z_]+) ', (ROOT / 'engine' / 'winfirewall.py').read_text('utf-8'), re.M))
        self.assertGreaterEqual(len(engine), 12)
        block = between(JS, '  const FW_MANUAL =', '  // adding the rules by hand')
        out = node(block + 'console.log(JSON.stringify(FW_FAIL));')
        self.assertEqual(set(out), engine)
        for reason, (why, steps) in out.items():
            self.assertTrue(why and steps, reason)
        fw = between(JS, '  function firewallHTML()', '  function showFirewall(')
        self.assertIn('FW_FAIL[reason]', fw)     # 1.58.0: FW.reason, less a third-party firewall the player said isn't there
        self.assertIn('fwManualHTML(f)', fw)
        self.assertIn("FW.reason = r.reason || null; FW.code", JS)
        self.assertNotIn('FW.manual', JS)

    def test_help_and_the_pair_step(self):
        self.assertIn("['mac', 'On a Mac, the PS5 doesn’t find Save Garage'", JS)
        self.assertIn("helpLink('connect', 'mac'", JS)
        ce = between(JS, "      ['ce-112025',", "      ['mac',")
        for words in ('hotspot', 'college', 'Forget pairing', 'Start pairing first', 'Mac'):
            self.assertIn(words, ce)
        self.assertIn('Impostazioni della console', between(JS, "      ['user-data',", "      ['wont-load',"))


def new_texts():
    """The English texts this change adds outside the card table (which card_texts() walks): the power step, the
    firewall failures and the manual steps, the pair step and the Help answers, as the page's text nodes give them."""
    hint = between(JS, '  const POWER_STUCK_AFTER', '  function renderJob()')
    texts = node("const navigator = {platform: ''};\n"
                 "const codeBox = (id, l, t) => '<pre data-no-i18n>' + t + '</pre>'; const FW = {busy: false};\n"
                 + between(JS, '  const FW_MANUAL =', '  function firewallHTML()') + hint + """
      const out = new Set();
      const html = s => s.replace(/<(pre|code)[^>]*data-no-i18n[^>]*>[\\s\\S]*?<\\/\\1>/g, '').replace(/<[^>]+>/g, '\\n').replace(/&amp;/g, '&')
        .split('\\n').map(x => x.replace(/\\s+/g, ' ').trim()).filter(x => /[A-Za-z]{2}/.test(x));
      for (const [why, steps] of Object.values(FW_FAIL)) { out.add(why); for (const s of steps) (Array.isArray(s) ? s : [s]).forEach(x => out.add(x)); }
      html(fwManualHTML({program: 'C:/x/python.exe'})).forEach(x => out.add(x));
      html(powerStuckHint({stage: 'need_power', stageElapsed: 99})).forEach(x => out.add(x));
      for (const st of Object.values(PAIR_FIREWALL)) st.forEach(x => out.add(x));
      for (const d of ['no search from the PS5 reached this computer', "the PS5's search reached this computer",
                       'the PS5 asked where to connect but never connected to this computer on TCP 1004'])
        out.add(problemOf({code: 'pair_failed', detail: d}).why);
      console.log(JSON.stringify([...out]));""")
    return texts + [
        'Press the power button on the PS5 for about one second',
        'Use the button on the console itself, not the PS button on the controller. Then let go: the PS5 beeps after you let go and restarts into transfer mode by itself. Holding it longer turns the PS5 off. You have about 5 minutes.',
        'When this page asks, press the power button on the PS5 for about one second, then let go. It beeps after you let go.',
        'Nothing was changed, because Windows’ permission prompt was declined. To add the rules, choose the button again and answer Yes.',
        'Windows didn’t let Save Garage add its two rules.', 'Start pairing again.', 'Check again',
        'The Mac’s firewall lets Save Garage in, and Local Network is on for it.',
        'On a Mac, the PS5 doesn’t find Save Garage?', 'The Mac’s firewall and Local Network',
        'The power button step times out, does nothing or ends the download',
        'Download again. When this page asks, press the power button on the PS5 itself (not the PS button on the controller) for about one second, then let go. It beeps after you let go. Holding it longer turns the PS5 off. You have about 5 minutes.',
        'If nothing happens after you press it, check that the PS5 is on its home screen, not in rest mode, with GTA VI closed. Then choose Cancel, restart the PS5 from its Power menu (Control Center, then Power, then Restart PS5) and download again.',
        'If the PS5 went into rest mode or turned off, the download stops with “Your PS5 closed the connection at the power button step”. Turn it on, restart it from its Power menu, then download again.',
        'On a PS5 that was just reset or set up, sign in with the account that has the GTA VI save first, then pair again on the Pair step.',
        'The PS5 looked for Save Garage on the network and didn’t find it. These helped other players, in this order:',
        'Click Start pairing first, then open Data Transfer on the PS5 within 5 minutes.',
        'The PS5 only finds Save Garage while the Pair step waits for it. If the PS5 already shows the error, go back and open Data Transfer again.',
        'Let Save Garage through this computer’s firewall.',
        'Windows: set the network to Private, then use Allow Save Garage through Windows Firewall on the Pair step. Mac: see the answer below about the Mac’s firewall and Local Network. Linux: allow TCP ports 1004 and 1005 and UDP port 1006.',
        'Use your home network, not guest, school, college or hotel Wi-Fi.',
        'Those networks, and routers with client isolation or AP isolation on, keep devices apart, so the PS5 can’t see this computer. Turn off any VPN on this computer too.',
        'Test with your phone’s hotspot.',
        'Connect the PS5 and this computer to it and pair there. If that works, the router or the network is the cause. Pairing only has to work once.',
        'Pair again from the start.',
        'If the Pair step shows Forget pairing, choose it. Restart the PS5 and Save Garage, then click Start pairing.',
        'On a Mac, the PS5 doesn’t find Save Garage',
        'macOS has two settings that can keep the PS5 away from Save Garage. Check both, then click Start pairing again:',
        'Firewall: open System Settings, then Network, then Firewall.',
        'If it is on, click Options. Turn off Block all incoming connections, and set Save Garage to Allow incoming connections. With the zip version, allow Python. If it isn’t listed, add it with the + button. On macOS 12 and older this is in System Preferences, Security & Privacy, Firewall.',
        'Local Network: open System Settings, then Privacy & Security, then Local Network.',
        'Turn on Save Garage. With the zip version, which starts in Terminal, turn on Terminal. This is on macOS 15 and later.',
        'Close Save Garage and open it again.', 'macOS applies these settings to programs it starts after the change.',
        'Still not found? Use a cable, or test with your phone’s hotspot.', 'Some Wi-Fi networks don’t pass the PS5’s search on to a Mac.',
        'Tick User data only, and leave Console Settings unticked. It’s the right option for sending your saves back. On a PS5 in Italian, leave Impostazioni della console unticked.',
        'The PS5 closed the connection while Save Garage waited for its power button. Restart the PS5 fully, then try again.']


class EveryNewTextInEveryLanguage(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_translated(self):
        tpl = between((ROOT / 'ui' / 'i18n.js').read_text('utf-8'), '  const NUM =', '  const SPLIT') \
            + between((ROOT / 'ui' / 'i18n.js').read_text('utf-8'), '  const norm =', '  // the units a text') \
            + between((ROOT / 'ui' / 'i18n.js').read_text('utf-8'), '  // placeholders numbered', '\n  let lang')
        keys = node(tpl + 'console.log(JSON.stringify(%s.map(t => renumber(templateOf(t)))));' % json.dumps(new_texts()))
        keys = sorted(set(keys) | set(card_texts()))
        self.assertEqual(len(LANGS), 15)
        missing = {code: [k for k in keys if not d.get(k)] for code, d in LANGS.items()}
        self.assertEqual({c: m for c, m in missing.items() if m}, {})
        for code, d in LANGS.items():
            for k in keys:
                self.assertNotIn('—', d[k], (code, k))
                self.assertEqual(d[k].count('{'), k.count('{'), (code, k))


if __name__ == '__main__':
    unittest.main()
