"""Windows Firewall and pairing (1.52.0, winfirewall.py), with Windows mocked: which inbound rules cover TCP 1004-1005 and
UDP 1006 for Save Garage on the Private profile, a Public network, third-party firewalls, and the elevated add that runs
only on request (cancelled, added, failed). 1.53.0: the block rules by name (a Python rule, a broad any-program rule, a
group-policy rule, a Public profile), turning them off elevated on request, the rules for Public networks when chosen, and
third-party firewall vendors. No PowerShell or netsh runs here."""
import base64
import re
import email.message
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import winfirewall as W

PROG = r'C:\Save Garage\app\python\python.exe'


def rule(name, protocol='TCP', port='Any', profile='Private', program='Any', action='Allow', **kw):
    return dict({'name': name, 'action': action, 'profile': profile, 'protocol': protocol, 'port': port, 'program': program}, **kw)


def raw(rules=(), profiles=None, firewall=None, third=None):
    return {'rules': list(rules), 'profiles': profiles if profiles is not None else [{'alias': 'Wi-Fi', 'category': 'Private'}],
            'firewall': firewall if firewall is not None else [{'name': 'Domain', 'enabled': 'True'}, {'name': 'Private', 'enabled': 'True'},
                                                                {'name': 'Public', 'enabled': 'True'}],
            'thirdParty': third}


def inner_of(script):
    """The PowerShell an elevated run hands over as -EncodedCommand."""
    m = re.search(r"'-EncodedCommand', '([A-Za-z0-9+/=]+)'", script)
    return base64.b64decode(m[1]).decode('utf-16-le') if m else ''


def added_rules(inner):
    """The rules an elevated add's New-NetFirewallRule lines make, as status() would read them back."""
    prog = re.match(r"\$p = '((?:[^']|'')*)';", inner)[1].replace("''", "'")
    return [rule(name.replace("''", "'"), proto, port, prof, prog) for name, prof, proto, port in
            re.findall(r"New-NetFirewallRule -DisplayName '((?:[^']|'')*)' .*?-Profile (\w+) -Protocol (\w+) -LocalPort ([\d-]+)", inner)]


class FakeWindows:
    """run= for winfirewall: answers the status PowerShell with the current rules, and the elevated add with a return
    code (adding the rules when it is 0). Records every command."""
    def __init__(self, rules=(), code=0, **kw):
        self.rules, self.code, self.kw, self.calls, self.disabled = list(rules), code, kw, [], []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        script = cmd[-1]
        if 'Start-Process' in script and 'New-NetFirewallRule' in inner_of(script):     # the elevated add
            if self.code == 0:
                self.rules += added_rules(inner_of(script))
            return subprocess.CompletedProcess(cmd, self.code, '', '')
        if 'Start-Process' in script:                      # the elevated Disable-NetFirewallRule run
            inner = inner_of(script)
            ids = [x.replace("''", "'") for x in re.findall(r"'((?:[^']|'')*)'", inner.split(');')[0])]
            self.disabled.append(ids)
            if self.code == 0:
                self.rules = [r for r in self.rules if r.get('id') not in ids]
            return subprocess.CompletedProcess(cmd, self.code, '', '')
        return subprocess.CompletedProcess(cmd, 0, json.dumps(raw(self.rules, **self.kw)), '')


class Evaluate(unittest.TestCase):
    def test_no_rules_means_all_three_missing(self):
        r = W.evaluate(raw(), PROG)
        self.assertEqual(r['missing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])
        self.assertTrue(r['needsRules'])

    def test_save_garage_rules_cover_everything(self):
        r = W.evaluate(raw([rule('a', 'TCP', '1004-1005', 'Private', PROG), rule('b', 'UDP', '1006', 'Private', PROG.upper())]), PROG)
        self.assertEqual((r['missing'], r['blocked'], r['needsRules']), ([], [], False))

    def test_the_old_help_rule_covers_tcp_only(self):
        r = W.evaluate(raw([rule(W.RULE_TCP, 'TCP', '1004-1005', 'Private', PROG)]), PROG)
        self.assertEqual(r['missing'], ['UDP 1006'])

    def test_windows_prompt_rule_for_the_program_any_port(self):
        r = W.evaluate(raw([rule('python', 'TCP', 'Any', 'Private, Public', PROG), rule('python', 'UDP', 'Any', 'Private, Public', PROG)]), PROG)
        self.assertEqual(r['missing'], [])

    def test_rules_for_another_program_profile_or_port_dont_count(self):
        r = W.evaluate(raw([rule('x', 'TCP', '1004-1005', 'Private', r'C:\other.exe'), rule('y', 'UDP', '1006', 'Public', PROG),
                            rule('z', 'TCP', '80,443,RPC', 'Any', 'Any'), rule('w', 'UDP', '1007-2000', 'Any', 'Any')]), PROG)
        self.assertEqual(r['missing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])

    def test_protocol_numbers_and_comma_lists(self):
        r = W.evaluate(raw([rule('a', '6', '1000,1004-1005', 'Domain, Private', 'Any'), rule('b', 'Any', '1006', 'Any', 'Any')]), PROG)
        self.assertEqual(r['missing'], [])

    def test_a_block_rule_wins(self):
        r = W.evaluate(raw([rule('a', 'TCP', 'Any', 'Any', PROG), rule('b', 'UDP', 'Any', 'Any', PROG),
                            rule('python', 'TCP', 'Any', 'Private', PROG, 'Block')]), PROG)
        self.assertEqual(r['blocked'], ['TCP 1004', 'TCP 1005'])
        self.assertTrue(r['needsRules'])

    def test_firewall_off_for_private_needs_nothing(self):
        r = W.evaluate(raw(firewall=[{'name': 'Private', 'enabled': 'False'}]), PROG)
        self.assertEqual((r['firewallOn'], r['missing'], r['needsRules']), (False, [], False))

    def test_public_network_and_third_party_firewalls(self):
        r = W.evaluate(raw(profiles=[{'alias': 'Ethernet', 'category': 'Public'}, {'alias': 'Wi-Fi', 'category': 'Private'}],
                           third=['Avast Antivirus', 'Windows Defender Firewall', 'Norton 360']), PROG)
        self.assertEqual(r['public'], ['Ethernet'])
        self.assertEqual(r['thirdParty'], ['Avast Antivirus', 'Norton 360'])

    def test_single_objects_from_convertto_json(self):
        r = W.evaluate({'rules': rule('a', 'Any', 'Any', 'Any', 'Any'), 'profiles': {'alias': 'Wi-Fi', 'category': 'Public'},
                        'firewall': None, 'thirdParty': 'Norton 360'}, PROG)
        self.assertEqual((r['missing'], r['public'], r['thirdParty']), ([], ['Wi-Fi'], ['Norton 360']))


class StatusAndAllow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        p = patch.object(W, 'supported', return_value=True)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_status_is_read_only(self):
        win = FakeWindows()
        r = W.status(PROG, run=win)
        self.assertTrue(r['checked'])
        self.assertEqual(len(win.calls), 1)
        script = win.calls[0][-1]
        for word in ('Start-Process', 'RunAs', 'netsh', 'New-NetFirewallRule', 'Set-Net', 'Remove-'):
            self.assertNotIn(word, script)
        self.assertIn('Get-NetFirewallRule', script)
        self.assertIn('SecurityCenter2', script)

    def test_status_when_powershell_fails(self):
        def boom(cmd, **kw):
            raise OSError('no powershell')
        self.assertEqual(W.status(PROG, run=boom), {'supported': True, 'checked': False})
        self.assertFalse(W.status(PROG, run=lambda c, **k: subprocess.CompletedProcess(c, 1, 'not json', ''))['checked'])

    def test_allow_adds_both_rules_elevated(self):
        win = FakeWindows()
        r = W.allow(self.data, PROG, run=win)
        self.assertEqual(r['result'], 'added')
        self.assertEqual(r['status']['missing'], [])
        elevate = win.calls[0][-1]
        self.assertIn("Start-Process -FilePath 'powershell.exe'", elevate)
        self.assertIn('-Verb RunAs', elevate)
        self.assertNotIn('netsh', elevate + inner_of(elevate))
        self.assertFalse((self.data / 'firewall_rules.txt').exists())      # no script file

    def test_the_add_script(self):
        s = W.add_script(PROG)
        self.assertTrue(s.startswith("$p = '%s';" % PROG))
        lines = re.findall(r'New-NetFirewallRule [^;]+', s)
        self.assertEqual(len(lines), 2)
        for line, proto, port in zip(lines, ('TCP', 'UDP'), ('1004-1005', '1006')):
            self.assertTrue(line.startswith("New-NetFirewallRule -DisplayName 'Save Garage PS5 "))
            for part in ('-Direction Inbound', '-Action Allow', '-Program $p', '-Profile Private', '-RemoteAddress LocalSubnet',
                         '-Protocol ' + proto, '-LocalPort ' + port, '-ErrorAction Stop'):
                self.assertIn(part, line)
        self.assertIn('catch { exit 4 }', s)

    def test_cancelled_uac_prompt(self):
        win = FakeWindows(code=W.CANCELLED)
        r = W.allow(self.data, PROG, run=win)
        self.assertEqual(r['result'], 'cancelled')
        self.assertTrue(r['status']['needsRules'])

    def test_failed_add(self):
        self.assertEqual(W.allow(self.data, PROG, run=FakeWindows(code=1))['result'], 'failed')

    def test_a_quote_in_the_path_is_refused(self):
        win = FakeWindows()
        self.assertEqual(W.allow(self.data, 'C:\\a"b\\python.exe', run=win)['result'], 'failed')
        self.assertFalse(any('Start-Process' in c[-1] for c in win.calls))

    def test_single_quote_in_the_program_path_is_escaped(self):
        inner = inner_of(W.elevate_command("C:/Users/O'Neil/SaveGarage/app/python/python.exe"))
        self.assertIn("$p = 'C:/Users/O''Neil/SaveGarage/app/python/python.exe';", inner)


class Api(unittest.TestCase):
    def call(self, method, path, body=None):
        import app
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
        h.requestline = '%s %s HTTP/1.1' % (method, path)
        h.headers = email.message.Message()
        h.headers['Host'] = 'localhost'
        data = json.dumps(body if body is not None else {}).encode()
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
        h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
        getattr(h, 'do_' + method)()
        head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
        return int(head.split()[1]), json.loads(answer)

    def test_off_windows(self):
        with patch.object(W, 'supported', return_value=False):
            self.assertEqual(self.call('GET', '/api/firewall'), (200, {'supported': False}))
            code, out = self.call('POST', '/api/firewall/allow')
            self.assertNotEqual(code, 200)

    def test_on_windows_mocked(self):
        import app
        with patch.object(W, 'supported', return_value=True), patch.object(W, 'status', return_value={'supported': True, 'checked': True, 'missing': []}) as st, \
                patch.object(W, 'allow', return_value={'result': 'added', 'status': {}}) as al:
            self.assertEqual(self.call('GET', '/api/firewall')[1]['missing'], [])
            self.assertEqual(self.call('POST', '/api/firewall/allow')[1]['result'], 'added')
            st.assert_called_once_with(app.FW_PROGRAM)
            al.assert_called_once_with(app.DATA, app.FW_PROGRAM, public=False, private=True)

    def test_allow_public_only_when_asked(self):
        import app
        with patch.object(W, 'supported', return_value=True), patch.object(W, 'allow', return_value={'result': 'added', 'status': {}}) as al:
            self.call('POST', '/api/firewall/allow', {'public': True, 'private': False})
            al.assert_called_once_with(app.DATA, app.FW_PROGRAM, public=True, private=False)
            al.reset_mock()
            self.call('POST', '/api/firewall/allow', {'public': 'yes', 'private': False})      # only a real true counts
            al.assert_called_once_with(app.DATA, app.FW_PROGRAM, public=False, private=True)

    def test_disable_endpoint(self):
        import app
        with patch.object(W, 'supported', return_value=True), \
                patch.object(W, 'disable_blocks', return_value={'result': 'disabled', 'status': {}, 'skipped': []}) as dis:
            self.assertEqual(self.call('POST', '/api/firewall/disable', {'ids': ['{A}', '{B}']})[1]['result'], 'disabled')
            dis.assert_called_once_with(['{A}', '{B}'], app.FW_PROGRAM)
            for bad in ({}, {'ids': []}, {'ids': 'x'}, {'ids': [1]}, {'ids': ['x'] * 65}):
                self.assertNotEqual(self.call('POST', '/api/firewall/disable', bad)[0], 200)
            self.assertEqual(dis.call_count, 1)
        with patch.object(W, 'supported', return_value=False):
            self.assertNotEqual(self.call('POST', '/api/firewall/disable', {'ids': ['{A}']})[0], 200)


# 1.53.0: which rule blocks, by name, and turning it off on request
PY_BLOCK = dict(id='TCP Query User{6A1B}C:\\save garage\\app\\python\\python.exe', sourceType='Local', source='PersistentStore', group='')


class BlockRules(unittest.TestCase):
    def test_a_named_python_block_rule(self):
        """What Windows adds when its first-run prompt is answered Cancel: python.exe, Block, for that program."""
        r = W.evaluate(raw([rule('python.exe', 'TCP', 'Any', 'Private', PROG, 'Block', **PY_BLOCK),
                            rule('python.exe', 'UDP', 'Any', 'Private', PROG, 'Block', **dict(PY_BLOCK, id='UDP Query User{6A1C}'))]), PROG)
        self.assertEqual(r['blocked'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])
        self.assertEqual([b['name'] for b in r['blockRules']], ['python.exe', 'python.exe'])
        tcp = r['blockRules'][0]
        self.assertEqual((tcp['id'], tcp['program'], tcp['protocol'], tcp['port'], tcp['profile'], tcp['from'], tcp['local'], tcp['anyProgram']),
                         (PY_BLOCK['id'], PROG, 'TCP', 'Any', 'Private', 'local', True, False))
        self.assertEqual(tcp['ports'], ['TCP 1004', 'TCP 1005'])
        self.assertEqual(r['blockRules'][1]['ports'], ['UDP 1006'])

    def test_a_broad_any_program_block_rule(self):
        """A rule for every program and every port (a security suite, a "block all inbound" rule): nothing under Python in wf.msc."""
        r = W.evaluate(raw([rule(W.RULE_TCP, 'TCP', '1004-1005', 'Private', PROG), rule(W.RULE_UDP, 'UDP', '1006', 'Private', PROG),
                            rule('Block all inbound', 'Any', 'Any', 'Any', 'Any', 'Block', id='{B10C}', group='Contoso VPN', sourceType='Local'),
                            rule('Game ports', 'TCP', '1000-1010', 'Private', 'Any', 'Block', id='{GAME}', sourceType='Local'),
                            rule('Not ours', 'TCP', '1007-2000', 'Any', 'Any', 'Block', id='{NO}', sourceType='Local')]), PROG)
        self.assertEqual(r['blocked'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])
        self.assertEqual(r['missing'], [])
        rules = {b['name']: b for b in r['blockRules']}
        self.assertEqual(set(rules), {'Block all inbound', 'Game ports'})
        self.assertEqual((rules['Block all inbound']['anyProgram'], rules['Block all inbound']['group'], rules['Block all inbound']['ports']),
                         (True, 'Contoso VPN', ['TCP 1004', 'TCP 1005', 'UDP 1006']))
        self.assertEqual(rules['Game ports']['ports'], ['TCP 1004', 'TCP 1005'])
        self.assertTrue(r['needsRules'])

    def test_a_group_policy_rule_cant_be_changed_here(self):
        r = W.evaluate(raw([rule('Block inbound (IT)', 'Any', 'Any', 'Any', 'Any', 'Block', id='{GPO1}', sourceType='GroupPolicy',
                                 source='contoso.local\\Workstations'),
                            rule('Intune block', 'TCP', '1004', 'Private', 'Any', 'Block', id='{MDM1}', sourceType='MDM'),
                            rule('Store app', 'TCP', '1005', 'Private', 'Any', 'Block', id='{DYN}', sourceType='Dynamic')]), PROG)
        got = {b['name']: (b['from'], b['local']) for b in r['blockRules']}
        self.assertEqual(got, {'Block inbound (IT)': ('policy', False), 'Intune block': ('policy', False), 'Store app': ('system', False)})
        self.assertEqual(r['blockRules'][0]['source'], 'contoso.local\\Workstations')

    def test_public_profile(self):
        """A block rule on the Public profile counts only while a network is Public; the Private allow rules don't help it."""
        rules = [rule(W.RULE_TCP, 'TCP', '1004-1005', 'Private', PROG), rule(W.RULE_UDP, 'UDP', '1006', 'Private', PROG),
                 rule('python.exe', 'Any', 'Any', 'Public', PROG, 'Block', id='{PUB}', sourceType='Local')]
        home = W.evaluate(raw(rules), PROG)
        self.assertEqual((home['blocked'], home['blockRules'], home['public'], home['publicMissing']), ([], [], [], []))
        public = [{'alias': 'Wi-Fi', 'category': 'Public'}]
        cafe = W.evaluate(raw(rules, profiles=public), PROG)
        self.assertEqual(cafe['public'], ['Wi-Fi'])
        self.assertEqual(cafe['blocked'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])
        self.assertEqual([b['id'] for b in cafe['blockRules']], ['{PUB}'])
        # without the block rule: the Private rules are there, but nothing covers Public
        nob = W.evaluate(raw(rules[:2], profiles=public), PROG)
        self.assertEqual((nob['missing'], nob['blocked'], nob['publicMissing']), ([], [], ['TCP 1004', 'TCP 1005', 'UDP 1006']))
        both = W.evaluate(raw(rules[:2] + [rule(W.RULE_TCP_PUBLIC, 'TCP', '1004-1005', 'Public', PROG), rule(W.RULE_UDP_PUBLIC, 'UDP', '1006', 'Public', PROG)],
                              profiles=public), PROG)
        self.assertEqual(both['publicMissing'], [])
        # the firewall off for Public: its block rules don't count
        off = W.evaluate(raw(rules, profiles=public, firewall=[{'name': 'Private', 'enabled': 'True'}, {'name': 'Public', 'enabled': 'False'}]), PROG)
        self.assertEqual((off['blocked'], off['publicMissing']), ([], []))

    def test_third_party_vendors(self):
        r = W.evaluate(raw(third=['Avast Premium Security', 'Norton 360', 'AVG Internet Security', 'ESET Security', 'Bitdefender Firewall',
                                  'Kaspersky Plus', 'McAfee Firewall', 'COMODO Firewall', 'ZoneAlarm Free Firewall', 'Reset Shield', 'Windows Firewall']), PROG)
        got = {x['name']: x['vendor'] for x in r['thirdPartyInfo']}
        self.assertEqual(got, {'Avast Premium Security': 'avast', 'Norton 360': 'norton', 'AVG Internet Security': 'avg', 'ESET Security': 'eset',
                               'Bitdefender Firewall': 'bitdefender', 'Kaspersky Plus': 'kaspersky', 'McAfee Firewall': 'mcafee',
                               'COMODO Firewall': 'comodo', 'ZoneAlarm Free Firewall': 'zonealarm', 'Reset Shield': ''})

    def test_status_asks_for_the_rule_details(self):
        for field in ('DisplayName', 'DisplayGroup', 'PolicyStoreSource', 'PolicyStoreSourceType', '$_.Name', 'productState'):
            self.assertIn(field, W.PS_STATUS)

    # productState (wscapi): state bits 0xF000 (0x1000 on, 0 off, 0x2000 snoozed, 0x3000 expired), owner bits 0x0F00
    # (0x100 Microsoft), definitions 0x00F0 (0x10 out of date). 1.58.0: 0x61100 is Microsoft's own, not stale definitions.
    ON = str(0x41000)                                  # another vendor's, on, definitions up to date
    ON_STALE_DEFS = str(0x41010)                       # on, definitions out of date (still on)
    OFF = str(0x40000)                                 # listed but switched off
    SNOOZED = str(0x42000)                             # snoozed

    def test_only_firewalls_reported_on_are_named(self):
        # the 1.56.0 false positive: a product that is listed but switched off, expired or half-removed (a leftover OEM
        # McAfee trial on a Malwarebytes-only PC, a half-removed Kaspersky) must not be named as an active firewall.
        r = W.evaluate(raw(third=[{'name': 'McAfee Firewall', 'state': self.OFF},
                                  {'name': 'Kaspersky Plus', 'state': self.SNOOZED},
                                  {'name': 'Malwarebytes', 'state': self.OFF}]), PROG)
        self.assertEqual(r['thirdParty'], [])
        self.assertEqual(r['thirdPartyInfo'], [])

    def test_no_third_party_av_names_nothing(self):
        self.assertEqual(W.evaluate(raw(third=[]), PROG)['thirdParty'], [])
        self.assertEqual(W.evaluate(raw(third=None), PROG)['thirdParty'], [])

    def test_a_firewall_reported_on_is_still_named(self):
        # detection must keep working when the product really is on (both the up-to-date and out-of-date status bytes).
        r = W.evaluate(raw(third=[{'name': 'McAfee Firewall', 'state': self.ON},
                                  {'name': 'Norton 360', 'state': self.ON_STALE_DEFS},
                                  {'name': 'Avast Antivirus', 'state': self.OFF}]), PROG)
        self.assertEqual(r['thirdParty'], ['McAfee Firewall', 'Norton 360'])
        self.assertEqual({x['name']: x['vendor'] for x in r['thirdPartyInfo']}, {'McAfee Firewall': 'mcafee', 'Norton 360': 'norton'})

    def test_unreadable_or_absent_state(self):
        # plain strings (old cached status, the other tests) keep the product named: no state, no reason to drop it. 1.58.0:
        # a product PS_STATUS read with a blank or garbage state can't show it is on, so it isn't named.
        r = W.evaluate(raw(third=['Norton 360', {'name': 'ESET Security', 'state': ''}, {'name': 'Comodo', 'state': 'x'}]), PROG)
        self.assertEqual(r['thirdParty'], ['Norton 360'])
        self.assertEqual(r['thirdPartyIgnored'], [{'name': 'Comodo', 'why': 'off'}, {'name': 'ESET Security', 'why': 'off'}])

    def test_failed_add_doesnt_blame_a_switched_off_firewall(self):
        # with only a switched-off McAfee listed, a refused add must not be reported as a third-party firewall in charge
        # (which would name McAfee); it falls back to the plain refused reason.
        off = {'checked': True, 'thirdParty': []}
        self.assertEqual(W.fail_reason(None, 1, off), 'refused')
        on = {'checked': True, 'thirdParty': ['McAfee Firewall']}
        # 1.58.0: nor by one that is on: the elevated add failing is Windows refusing the rules (lowgraphiics)
        self.assertEqual(W.fail_reason(None, 1, on), 'refused')
        self.assertEqual(W.fail_reason(None, 0, dict(on, missing=['TCP 1004'])), 'third_party')


class DisableBlocks(unittest.TestCase):
    def setUp(self):
        p = patch.object(W, 'supported', return_value=True)
        p.start()
        self.addCleanup(p.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.allows = [rule(W.RULE_TCP, 'TCP', '1004-1005', 'Private', PROG), rule(W.RULE_UDP, 'UDP', '1006', 'Private', PROG)]

    def test_turns_off_exactly_the_local_rules_shown(self):
        odd = "Block all [VPN] it's"                                  # brackets and a quote, taken as they are
        win = FakeWindows(self.allows + [rule('Block all', 'Any', 'Any', 'Any', 'Any', 'Block', id=odd, sourceType='Local'),
                                         rule('python.exe', 'TCP', 'Any', 'Private', PROG, 'Block', **PY_BLOCK),
                                         rule('Other block', 'TCP', '80', 'Any', 'Any', 'Block', id='{80}', sourceType='Local')])
        r = W.disable_blocks([odd, PY_BLOCK['id'], '{80}', '{NOT-SHOWN}'], PROG, run=win)
        self.assertEqual(r['result'], 'disabled')
        self.assertEqual(win.disabled, [[odd, PY_BLOCK['id']]])           # not the rule that doesn't cover our ports
        self.assertEqual((r['status']['blocked'], r['status']['blockRules']), ([], []))
        self.assertIn('{80}', [x.get('id') for x in win.rules])
        elevate = [c[-1] for c in win.calls if 'Start-Process' in c[-1]][0]
        self.assertIn("-FilePath 'powershell.exe'", elevate)
        self.assertIn('-Verb RunAs', elevate)
        inner = base64.b64decode(re.search(r"'-EncodedCommand', '([^']+)'", elevate)[1]).decode('utf-16-le')
        self.assertIn('Disable-NetFirewallRule', inner)
        for word in ('Remove-NetFirewallRule', 'delete', 'New-NetFirewallRule', '-Name '):
            self.assertNotIn(word, inner)

    def test_group_policy_rules_are_skipped(self):
        win = FakeWindows(self.allows + [rule('Block inbound (IT)', 'Any', 'Any', 'Any', 'Any', 'Block', id='{GPO1}', sourceType='GroupPolicy')])
        r = W.disable_blocks(['{GPO1}'], PROG, run=win)
        self.assertEqual((r['result'], r['skipped']), ('failed', ['Block inbound (IT)']))
        self.assertFalse(any('Start-Process' in c[-1] for c in win.calls))           # no UAC prompt for nothing
        win = FakeWindows(self.allows + [rule('Block inbound (IT)', 'Any', 'Any', 'Any', 'Any', 'Block', id='{GPO1}', sourceType='GroupPolicy'),
                                         rule('python.exe', 'TCP', 'Any', 'Private', PROG, 'Block', **PY_BLOCK)])
        r = W.disable_blocks(['{GPO1}', PY_BLOCK['id']], PROG, run=win)
        self.assertEqual(win.disabled, [[PY_BLOCK['id']]])
        self.assertEqual((r['result'], r['skipped'], [b['id'] for b in r['status']['blockRules']]), ('disabled', ['Block inbound (IT)'], ['{GPO1}']))

    def test_cancelled_and_failed(self):
        for code, want in ((W.CANCELLED, 'cancelled'), (3, 'failed'), (2, 'failed')):
            win = FakeWindows(self.allows + [rule('python.exe', 'TCP', 'Any', 'Private', PROG, 'Block', **PY_BLOCK)], code=code)
            r = W.disable_blocks([PY_BLOCK['id']], PROG, run=win)
            self.assertEqual(r['result'], want)
            self.assertEqual(r['status']['blocked'], ['TCP 1004', 'TCP 1005'])

    def test_allow_for_public_networks_when_chosen(self):
        win = FakeWindows(self.allows, profiles=[{'alias': 'Wi-Fi', 'category': 'Public'}])
        self.assertEqual(W.status(PROG, run=win)['publicMissing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])
        r = W.allow(self.tmp.name, PROG, run=win, public=True, private=False)
        self.assertEqual((r['result'], r['status']['publicMissing']), ('added', []))
        self.assertEqual(sorted(x['name'] for x in win.rules if x['profile'] == 'Public'), [W.RULE_TCP_PUBLIC, W.RULE_UDP_PUBLIC])
        self.assertEqual(len(win.rules), 4)                                   # the private pair isn't added twice
        lines = re.findall(r'New-NetFirewallRule [^;]+', W.add_script(PROG, True, True))
        self.assertEqual([re.search('-Profile (\\w+)', x)[1] for x in lines], ['Private', 'Private', 'Public', 'Public'])
        self.assertTrue(all('-RemoteAddress LocalSubnet' in x for x in lines))
        self.assertEqual(W.allow(self.tmp.name, PROG, run=win, public=False, private=False)['result'], 'failed')


class PageText(unittest.TestCase):
    """The new firewall card text (1.53.0) is on the page and in all 14 languages, with no em dash."""
    ROOT = Path(__file__).resolve().parents[1]
    NEW = ['A rule in Windows Firewall blocks the PS5’s connections to Save Garage, so pairing and sending back can fail with CE-{0}-{1}.',
           'Open Windows Security, then Firewall & network protection, then Allow an app through firewall, and allow Python or Save Garage on private networks. Then check again.',
           'This rule blocks it, by the name Windows Firewall shows:', 'These rules block it, by the names Windows Firewall shows:',
           'Program:', 'Ports:', 'Profile:', 'Group:',
           'This rule covers every program, so wf.msc doesn’t list it under Python or Save Garage.',
           'Set by group policy: an administrator or your IT department controls this rule, so Save Garage can’t turn it off. Ask them to allow TCP ports {0} and {1} and UDP port {2} from the PS5.',
           'Windows or another program manages this rule, so Save Garage can’t turn it off.',
           'To turn a rule off by hand: press Windows+R, type wf.msc and press Enter. In wf.msc, click Inbound Rules, find the rule by its name above, right-click it and pick Disable Rule. Then check again.',
           'Turn off this block rule', 'Turn off these block rules',
           'Windows asks for your permission first. Save Garage then turns off only the rules listed here that this computer controls. It doesn’t delete them, so you can turn them back on in wf.msc. Nothing changes if you say no.',
           'Also allow Save Garage on Public networks',
           'Off unless you turn it on. Only for a network you trust, such as your home network when Windows calls it Public. Setting the network to Private is the better fix.',
           'Add the rules for Public networks', 'As you chose below, it also adds the same two rules for Public networks.',
           'The block rules were turned off. Start pairing again.',
           'Save Garage couldn’t turn off the block rules. Turn them off by hand in wf.msc, as shown above, then check again.',
           'Menu names can differ between versions. Save Garage’s python.exe is here:']

    def test_in_every_language(self):
        js = (self.ROOT / 'ui' / 'app.js').read_text('utf-8')
        block = ' '.join(js[js.index('const FW_VENDOR'):js.index('function showFirewall')].replace('&amp;', '&').split())
        vendors = re.findall(r"^\s*\w+: '([^']+)'", js[js.index('const FW_VENDOR'):js.index('function fwRulesHTML')], re.M)
        self.assertEqual(len(vendors), len({v for _, v in W.VENDORS}))
        for k in self.NEW:
            for part in re.split(r'\{\d\}', k):
                self.assertIn(part, block, k)
        files = sorted((self.ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in self.NEW + vendors:
                self.assertTrue(d.get(k), (f.name, k))
                self.assertNotIn('—', d[k], (f.name, k))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[k])), sorted(re.findall(r'\{\d\}', k)), (f.name, k))


if __name__ == '__main__':
    unittest.main()
