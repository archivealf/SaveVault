# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.61.0 (quebz, Discord, Windows, 1.60.1, a PC whose two networks were Public): "The firewall rules couldn't be added.
Windows said yes, but the rules still aren't there." With PowerShell mocked:
- not a 1.60.0 regression: the add script is the same as in 1.59.5 for a path without quotes, and the check finds the
  rules for private networks on a PC whose networks are Public;
- the check matches the program path in any case or form Windows writes, by the ports a rule covers whatever its name,
  and reads again when Windows said yes and the rules aren't seen yet;
- a rule listing that failed is unchecked, not "no rules"; an elevated run with no exit code is no yes by itself;
- on a Public network the failed card carries the "Also allow Save Garage on Public networks" option, and its one button
  adds the rules for private and Public networks, after which the check passes;
- the escaping of secapp-160 stays, and the new card text is in all 14 languages, with no em dash."""
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(Path(__file__).resolve().parent)]
import winfirewall as W                                                  # noqa: E402
from test_winfirewall import FakeWindows, added_rules, inner_of, rule, raw            # noqa: E402
from test_problem_cards import JS, LANGS, between                        # noqa: E402
from test_nops_help import ASKS, COMMANDS, run_node                      # noqa: E402

QUEBZ = r'C:\Users\Player\AppData\Local\Programs\Save Garage\app\python\python.exe'
PUBLIC = [{'alias': 'Ethernet 2', 'category': 'Public'}, {'alias': 'Wi-Fi 2', 'category': 'Public'}]

# the elevated add of 1.59.5 for the reporter's path (before secapp-160): 1.60.0 and 1.61.0 hand over the same script
ADD_1595 = ("$p = '%s'; try { New-NetFirewallRule -DisplayName 'Save Garage PS5 TCP 1004-1005' -Direction Inbound -Action "
            "Allow -Program $p -Profile Private -Protocol TCP -LocalPort 1004-1005 -RemoteAddress LocalSubnet -Enabled True "
            "-ErrorAction Stop | Out-Null; New-NetFirewallRule -DisplayName 'Save Garage PS5 UDP 1006' -Direction Inbound "
            "-Action Allow -Program $p -Profile Private -Protocol UDP -LocalPort 1006 -RemoteAddress LocalSubnet -Enabled "
            "True -ErrorAction Stop | Out-Null } catch { exit 4 }; exit 0") % QUEBZ


class Slow(FakeWindows):
    """Windows that shows the added rules only from the late-th status read after the add (or never: late=None), or whose
    rule listing fails (error=)."""
    def __init__(self, late=2, error='', **kw):
        super().__init__(**kw)
        self.late, self.error, self.hidden, self.reads = late, error, [], 0

    def __call__(self, cmd, **kw):
        script = cmd[-1]
        if 'Start-Process' in script and 'New-NetFirewallRule' in inner_of(script):
            before = list(self.rules)
            out = super().__call__(cmd, **kw)
            if self.code == W.NO_CODE:                     # the rules were added; Windows just gave no exit code
                self.rules += added_rules(inner_of(script))
            self.hidden, self.rules, self.reads = self.rules[len(before):], before, 0
            return out
        if 'Start-Process' not in script:
            self.calls.append(cmd)
            self.reads += 1
            if self.late is not None and self.reads >= self.late:
                self.rules, self.hidden = self.rules + self.hidden, []
            r = raw(self.rules, **self.kw)
            if self.error:
                r['rulesError'] = self.error
            return subprocess.CompletedProcess(cmd, 0, json.dumps(r), '')
        return super().__call__(cmd, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(W, 'supported', return_value=True)
        p.start()
        self.addCleanup(p.stop)


class TheReport(Base):
    def test_not_a_1_60_0_regression(self):
        self.assertEqual(W.add_script(QUEBZ), ADD_1595)
        with patch.object(W, 'powershell_exe', side_effect=lambda name='powershell', inner=False: name):
            self.assertEqual(inner_of(W.elevate_command(QUEBZ)), ADD_1595)

    def test_public_networks_private_rules_pass_the_check(self):
        win = FakeWindows(profiles=PUBLIC)
        before = W.status(QUEBZ, run=win)
        self.assertEqual((before['public'], before['missing']), (['Ethernet 2', 'Wi-Fi 2'], ['TCP 1004', 'TCP 1005', 'UDP 1006']))
        r = W.allow(self.tmp.name, QUEBZ, run=win)
        self.assertEqual((r['result'], r['status']['missing']), ('added', []))
        self.assertEqual(r['status']['publicMissing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])   # still Public: the card says so

    def test_one_click_adds_private_and_public_and_the_check_passes(self):
        win = FakeWindows(profiles=PUBLIC)
        r = W.allow(self.tmp.name, QUEBZ, run=win, public=True, private=True)
        self.assertEqual((r['result'], r['status']['missing'], r['status']['publicMissing']), ('added', [], []))
        self.assertEqual(sorted((x['name'], x['profile']) for x in win.rules),
                         [(W.RULE_TCP, 'Private'), (W.RULE_TCP_PUBLIC, 'Public'), (W.RULE_UDP, 'Private'), (W.RULE_UDP_PUBLIC, 'Public')])
        self.assertEqual(len(win.calls), 2)                      # one elevated run (one UAC prompt), one check

    def test_the_rules_named_in_the_details(self):
        r = W.status(QUEBZ, run=FakeWindows([rule(W.RULE_TCP, 'TCP', '1004-1005', 'Public', QUEBZ), rule('Other', 'UDP', '53', program=QUEBZ)]))
        self.assertEqual([(x['name'], x['profile'], x['port']) for x in r['ourRules']], [(W.RULE_TCP, 'Public', '1004-1005')])
        self.assertEqual(r['missing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])


class Matching(Base):
    def present(self, program, name='Save Garage PS5 TCP 1004-1005'):
        rules = [rule(name, 'TCP', '1004-1005', 'Private', program), rule(name + ' u', 'UDP', '1006', 'Private', program)]
        return W.status(QUEBZ, run=FakeWindows(rules))['missing']

    def test_any_case_or_form_of_the_path(self):
        for prog in (QUEBZ.upper(), QUEBZ.lower(), QUEBZ.replace('\\', '/'), '"%s"' % QUEBZ, '\\\\?\\' + QUEBZ,
                     '\\??\\' + QUEBZ, QUEBZ.replace('Programs', 'Programs\\.\\x\\..'), ' %s ' % QUEBZ):
            self.assertEqual(self.present(prog), [], prog)
        with patch.dict('os.environ', {'LOCALAPPDATA': r'C:\Users\Player\AppData\Local'}):
            self.assertEqual(self.present(r'%LOCALAPPDATA%\Programs\Save Garage\app\python\python.exe'), [])
        self.assertEqual(self.present(r'C:\Other\python.exe'), ['TCP 1004', 'TCP 1005', 'UDP 1006'])

    def test_the_same_file_by_another_path(self):
        other = r'D:\Users\Player\AppData\Local\Programs\Save Garage\app\python\python.exe'
        self.assertEqual(len(self.present(other)), 3)
        with patch.object(W.os.path, 'samefile', return_value=True) as same:
            self.assertEqual(self.present(other), [])
            self.assertEqual(self.present(r'D:\Other\pythonw.exe'), ['TCP 1004', 'TCP 1005', 'UDP 1006'])   # another file name: not asked
        self.assertTrue(all(c.args[0].endswith('python.exe') for c in same.call_args_list))

    def test_any_rule_that_covers_the_ports_whatever_its_name(self):
        for name in ('python.exe', 'Python', 'My PS5 rule', ''):
            self.assertEqual(self.present(QUEBZ, name), [], name)
        wide = [rule('Hand made', 'Any', '1000-2000', 'Private,Public', QUEBZ)]
        self.assertEqual(W.status(QUEBZ, run=FakeWindows(wide))['missing'], [])


class ReadAgain(Base):
    def test_rules_seen_on_a_later_read(self):
        waits = []
        win = Slow(late=2)
        r = W.allow(self.tmp.name, QUEBZ, run=win, wait=waits.append)
        self.assertEqual((r['result'], waits), ('added', [W.RECHECK[0]]))

    def test_rules_never_seen(self):
        waits = []
        win = Slow(late=None)
        r = W.allow(self.tmp.name, QUEBZ, run=win, wait=waits.append)
        self.assertEqual((r['result'], r['reason'], waits, win.reads), ('failed', 'missing', list(W.RECHECK), 1 + len(W.RECHECK)))

    def test_no_read_again_when_it_cant_help(self):
        for code, extra, want in ((W.CANCELLED, [], 'cancelled'), (4, [], 'refused'),
                                  (0, [rule('Block', 'TCP', 'Any', 'Private', 'Any', 'Block', id='b')], 'blocked')):
            waits = []
            win = Slow(late=None, rules=extra, code=code)
            r = W.allow(self.tmp.name, QUEBZ, run=win, wait=waits.append)
            self.assertEqual((r['result'], r.get('reason', r['result']), waits), (want if code == W.CANCELLED else 'failed', want, []))

    def test_no_sleep_with_a_mocked_run(self):
        with patch.object(W.time, 'sleep', side_effect=AssertionError('slept')):
            self.assertEqual(W.allow(self.tmp.name, QUEBZ, run=Slow(late=3))['result'], 'added')


class Unread(Base):
    def test_a_failed_rule_listing_is_unchecked(self):
        win = Slow(late=None, error='Get-NetFirewallRule : The service cannot be started')
        st = W.status(QUEBZ, run=win)
        self.assertEqual((st['checked'], st['rulesRead'], st['rulesError'][:19]), (True, False, 'Get-NetFirewallRule'))
        r = W.allow(self.tmp.name, QUEBZ, run=Slow(late=None, error='x'))
        self.assertEqual((r['result'], r['reason']), ('failed', 'unchecked'))

    def test_an_error_with_rules_still_counts_them(self):
        st = W.status(QUEBZ, run=Slow(late=None, error='one rule', rules=[rule('x', 'Any', program=QUEBZ)]))
        self.assertEqual((st['rulesRead'], st['missing']), (True, []))
        self.assertTrue(W.status(QUEBZ, run=FakeWindows())['rulesRead'])          # no rules and no error: there are none

    def test_the_status_script_keeps_the_error_and_stays_read_only(self):
        self.assertIn('-ErrorVariable fwErr', W.PS_STATUS)
        self.assertIn('$o.rulesError', W.PS_STATUS)
        for word in ('Start-Process', 'RunAs', 'New-NetFirewallRule', 'Set-Net', 'Remove-', 'Disable-'):
            self.assertNotIn(word, W.PS_STATUS)

    def test_no_exit_code_is_no_yes_by_itself(self):
        script = W.elevate_command(QUEBZ)
        self.assertIn('if ($null -eq $p.ExitCode) { exit %d }; exit $p.ExitCode' % W.NO_CODE, script)
        win = Slow(late=1, code=W.NO_CODE)
        self.assertEqual(W.allow(self.tmp.name, QUEBZ, run=win)['result'], 'added')     # the rules are there
        r = W.allow(self.tmp.name, QUEBZ, run=Slow(late=None, code=W.NO_CODE))
        self.assertEqual((r['result'], r['reason'], r['code']), ('failed', 'missing', W.NO_CODE))


class StaysSafe(unittest.TestCase):
    """secapp-160's escaping and full PowerShell path stay."""
    def test_quotes_doubled_in_the_elevated_script(self):
        prog = 'C:\\Users\\O\u2019Brien\\Save Garage\\app\\python\\python.exe'
        inner = inner_of(W.elevate_command(prog, True, True))
        self.assertIn("$p = 'C:\\Users\\O\u2019\u2019Brien\\Save Garage\\app\\python\\python.exe';", inner)
        self.assertEqual(inner.count('New-NetFirewallRule'), 4)
        self.assertIn("'\u2018\u2018'", W._ps_quote('\u2018'))

    def test_powershell_by_its_full_path(self):
        with patch.object(W, 'powershell_exe', return_value=r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'):
            self.assertIn(r"Start-Process -FilePath 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'", W.elevate_command(QUEBZ))


SHELL = ("const navigator = {platform: 'Win32', userAgent: ''};\n"
         "const store = {}; const localStorage = {getItem: k => store[k] ?? null, setItem: () => {}, removeItem: () => {}};\n"
         "const esc = v => String(v ?? '').replace(/[&<>\"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', \"'\": '&#39;'}[c]));\n"
         "const ic = id => '', sign = k => '';\n"
         "const problemCard = (p, o) => '<section data-pb=\"' + p.code + '\">' + [p.title, o.whyHtml || p.why || '', ...(p.steps || []).flat(), o.fixHtml || ''].join(' ') + '</section>';\n")


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class TheCard(unittest.TestCase):
    def run_cards(self, body):
        return run_node(SHELL + between(JS, '  const FW = {', '  function showFirewall(') + body)

    @staticmethod
    def card(html, code):
        m = re.search(r'<section data-pb="%s">(.*?)</section>' % code, html, re.S)
        return m[1] if m else ''

    def test_the_public_option_in_the_failed_card(self):
        out = self.run_cards("""
          const f = {supported: true, checked: true, program: 'C:/SG/app/python/python.exe', missing: ['TCP 1004'], blocked: [],
                     public: ['Ethernet 2', 'Wi-Fi 2'], publicMissing: ['TCP 1004'], thirdParty: [], elsewhere: [], ourRules: []};
          const shown = [];
          FW.data = f; FW.result = 'failed'; FW.reason = 'missing'; shown.push(firewallHTML());
          FW.publicToo = true; shown.push(firewallHTML());
          FW.data = {...f, askedPublic: true}; shown.push(firewallHTML());
          FW.reason = 'refused'; shown.push(firewallHTML());
          FW.reason = 'missing'; FW.data = {...f, public: [], publicMissing: []}; FW.publicToo = false; shown.push(firewallHTML());
          FW.result = null; FW.data = f; shown.push(firewallHTML());
          console.log(JSON.stringify(shown));""")
        off, on, asked, refused, private, before = out
        failed = self.card(off, 'firewall_failed')
        self.assertIn('Windows said yes, but the rules still aren’t there.', failed)
        self.assertIn('This computer’s network is also set to Public.', failed)
        self.assertIn('Turn on Also allow Save Garage on Public networks, then choose Add the rules again.', failed)
        self.assertIn('data-fw-public', failed)
        self.assertNotIn('data-act="fw-allow"', failed)                   # off unless the player turns it on
        self.assertEqual(off.count('data-fw-public'), 1)                  # once on the page: not in the Public card too
        self.assertNotIn('data-fw-public', self.card(off, 'firewall_public'))
        self.assertIn('To add the rules by hand', off)                    # the manual steps stay
        self.assertIn('tick Private', off)
        self.assertIn('data-act="fw-allow"', self.card(on, 'firewall_failed'))
        self.assertIn('Add the rules again', self.card(on, 'firewall_failed'))
        self.assertIn('on private networks for this program:', on)
        self.assertIn('on private and Public networks for this program:', asked)
        # a reason another try can't mend: the option stays in the Public card
        self.assertNotIn('data-fw-public', self.card(refused, 'firewall_failed'))
        self.assertIn('data-fw-public', self.card(refused, 'firewall_public'))
        self.assertNotIn('also set to Public', self.card(refused, 'firewall_failed'))
        # a Private network: the card as before
        self.assertNotIn('Public', self.card(private, 'firewall_failed'))
        # before any add, on a Public network: the no-rule box says that rules for private networks alone don't do
        self.assertIn('Your network is set to Public, so rules for private networks alone don’t let the PS5 in.', before)
        for html in out:
            text = '\n'.join(re.sub(r'\s+', ' ', t).strip() for t in re.split(r'<[^>]+>', html))
            self.assertEqual([rx.pattern for rx in ASKS if rx.search(text)] + COMMANDS.findall(text), [])
            self.assertNotIn('\u2014', text)

    def test_one_click_asks_for_both(self):
        out = run_node(SHELL + between(JS, '  const FW = {', '  function showFirewall(') + """
          const sent = []; const showFirewall = () => {}; const $ = () => null;
          const api = async (path, body) => { sent.push([path, body]); return {result: 'added', status: {...FW.data, missing: [], publicMissing: []}}; };
          """ + between(JS, '  async function firewallAllow() {', '  // turn off exactly the block rules') + """
          FW.data = {supported: true, checked: true, missing: ['TCP 1004'], publicMissing: ['TCP 1004'], public: ['Wi-Fi 2']};
          FW.result = 'failed'; FW.reason = 'missing'; FW.publicToo = true;
          firewallAllow().then(() => console.log(JSON.stringify({sent, result: FW.result, asked: FW.data.askedPublic, html: firewallHTML()})));""")
        self.assertEqual(out['sent'], [['/api/firewall/allow', {'public': True, 'private': True}]])
        self.assertEqual((out['result'], out['asked']), ('added', True))
        self.assertIn('The firewall rules were added.', out['html'])


class Languages(unittest.TestCase):
    NEW = ['This computer’s network is also set to Public. Rules for private networks don’t apply to it, so they can’t let the PS5 in on this network.',
           'Turn on Also allow Save Garage on Public networks, then choose Add the rules again.',
           'Or set the network to Private, as the next card shows. That is the better fix.',
           'Add the rules again',
           'Windows asks for your permission again. Save Garage then adds the missing rules for private and Public networks, for Save Garage only and from your home network only.',
           'Save Garage looked for inbound rules that allow TCP ports {0} and {1} and UDP port {2} on private and Public networks for this program:',
           'Your network is set to Public, so rules for private networks alone don’t let the PS5 in. Set it to Private, as shown below, or turn on Also allow Save Garage on Public networks.']

    def test_in_the_page_and_all_14_languages(self):
        fw = ' '.join(between(JS, '  const FW = {', '  function showFirewall(').split())
        for k in self.NEW:
            for part in re.split(r'\{\d\}', k):
                self.assertIn(part.strip(), fw, k)
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in self.NEW:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn('\u2014', d[k], (code, k))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[k])), sorted(re.findall(r'\{\d\}', k)), (code, k))
                self.assertTrue('PS5' in d[k] or 'PS5' not in k, (code, k))


if __name__ == '__main__':
    unittest.main()
