# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #345: Save Garage never asks a Windows or macOS player to open PowerShell or a terminal and run or paste a
command. Every release note says "Save Garage will never ask you to paste a command into PowerShell. If a comment tells
you to, it is malware", yet the Help page's sending-back checklist (step 5) said to run a PowerShell command "in the
folder with Start Save Garage.bat", which installer users don't have (and an administrator PowerShell starts in
System32: "Cannot find path '.\\app\\python\\python.exe'"). The Pair step's "by hand" box also showed a PowerShell box,
and the IPv6 data card sent Windows players to docs/transfer-network.md for one.

Now: the Pair step's Allow Save Garage through Windows Firewall button (it runs the elevated add itself, behind Windows'
UAC prompt), Windows Security and Settings in clicks, System Settings on a Mac. Linux keeps its terminal steps (sudo
sysctl), which are normal there. These tests fail when a Windows or macOS help text or card asks for a command again."""
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(Path(__file__).resolve().parent)]
import winfirewall as W                                          # noqa: E402
import nodescript                                                 # noqa: E402
from test_problem_cards import JS, LANGS, between, node          # noqa: E402


def run_node(script):
    """A script of its own (node() above adds the problem-card module and its stubs)."""
    out = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)

# what asks the player to run or paste a command in PowerShell, Command Prompt or a terminal, or is such a command
ASKS = [re.compile(p, re.I) for p in (
    r'\bPowerShell\b[^\'"`<]{0,80}\b(run|paste|type|enter)\b',
    r'\b(run|paste|type|open|start)\b[^\'"`<]{0,80}\bPowerShell\b',
    r'Terminal \(Admin\)|PowerShell \(Admin\)|Command Prompt|\bcmd\.exe\b',
    r'\b(run|paste|type)\b[^\'"`<]{0,60}\b(in|into)\s+(a\s+|the\s+)?(terminal|PowerShell)\b',
    r'\bopen\s+(a\s+|the\s+)?terminal\b',
    r'\b(run|paste)\b (this|these|the) commands?\b',
)]
# commands themselves: never in the page
COMMANDS = re.compile(r'New-NetFirewallRule|Remove-NetFirewallRule|Set-NetFirewall|Disable-NetFirewallRule|\bnetsh\b|'
                      r'Resolve-Path|-ErrorAction|\bxattr\b|\bchmod\b|\bdefaults write\b|\bsocketfilterfw\b')


def code_only(src):
    """app.js without its comments (a comment may tell a developer what PowerShell the engine runs)."""
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    return '\n'.join(re.sub(r'(?<![:\'"\\\w])//.*$', '', ln) for ln in src.splitlines() if not ln.lstrip().startswith('//'))


# the Linux-only texts, which may ask for a terminal: they are checked to stay Linux-only below
LINUX_ONLY = ("  const LINUX_PORT_STEPS = ", "  const LINUX_PORTS = ")
LINUX_HELP = "      ['permission', 'Pairing or sending fails at once with a permission error',"


def without_linux(src):
    for start in LINUX_ONLY:
        if start in src:
            i = src.index(start)
            src = src[:i] + src[src.index('\n', i):]
    if LINUX_HELP in src:
        i = src.index(LINUX_HELP)
        src = src[:i] + src[src.index("      ['ports',", i):]
    return src


class NoCommandToPaste(unittest.TestCase):
    """The page's own text, outside the Linux steps."""
    PAGE = without_linux(code_only(JS))

    def test_nothing_asks_for_powershell_or_a_terminal(self):
        hits = []
        for n, line in enumerate(self.PAGE.splitlines(), 1):
            for rx in ASKS:
                m = rx.search(line)
                if m:
                    hits.append(line.strip()[:160])
        self.assertEqual(hits, [])

    def test_no_command_in_the_page(self):
        self.assertEqual(COMMANDS.findall(code_only(JS)), [])

    def test_the_patterns_catch_what_345_was_about(self):
        # the texts #345 was about, and the Pair step's old PowerShell box, are caught by the check above
        for old in ('Or add this rule: open PowerShell as administrator in the Save Garage folder, the one with Start Save Garage.bat, and run:',
                    'Or right-click Start, choose Terminal (Admin) or Windows PowerShell (Admin), and run:',
                    'Only adding the firewall rule needs an administrator PowerShell.' + ' Open PowerShell and run it.',
                    'Open Terminal and paste this command:', 'Run this command in Terminal:'):
            self.assertTrue(any(rx.search(old) for rx in ASKS), old)
        # a reason the button couldn't run, or a Mac permission that names the Terminal app, is not a request
        for ok in ('Windows PowerShell couldn’t be started on this computer. It may be missing, or blocked by an administrator.',
                   'Turn on Save Garage. With the zip version, which starts in Terminal, turn on Terminal. This is on macOS 15 and later.',
                   'System Settings, then Privacy & Security, then Files and Folders: allow Save Garage (or Terminal, if you start it from the zip).'):
            self.assertFalse(any(rx.search(ok) for rx in ASKS), ok)

    def test_every_code_box_is_linux(self):
        boxes = re.findall(r"codeBox\('([^']+)', '([^']+)'", code_only(JS))
        self.assertEqual(boxes, [('linux-ports', 'Linux')])
        self.assertNotIn('PS_RULE', JS)
        self.assertNotIn('PS_UNDO', JS)
        self.assertNotIn('FW.manual', JS)

    def test_the_terminal_steps_stay_linux_only(self):
        uses = [ln.strip() for ln in code_only(JS).splitlines() if 'LINUX_PORT_STEPS' in ln and 'const LINUX_PORT_STEPS' not in ln]
        self.assertEqual(len(uses), 2, uses)
        self.assertIn("os === 'linux'", between(JS, "    else if (os === 'linux') {", '    } else p.steps'))
        self.assertIn('...(linuxPorts ? LINUX_PORT_STEPS : [])', between(JS, "    else if (os === 'linux') {", '    } else p.steps'))
        self.assertIn("why: 'Linux lets programs use the connection Save Garage needs only when you allow it.'",
                      between(JS, "if (!base && code === 'permission')", 'if (!base) fam'))
        self.assertIn('On Linux, ports below 1024 need permission.', between(JS, LINUX_HELP, "      ['ports',"))
        # 1.60.1 (signinsave-160): the signin_not_saved card's not_owner reason names sudo in plain words (why the file
        # belongs to another user); it is prose, not a command, so it is left out here and checked to stay prose.
        prose = [ln.strip() for ln in code_only(JS).splitlines() if 'sudo ' in ln and ln.strip().startswith('not_owner:')]
        self.assertTrue(all('`' not in ln and '<code' not in ln for ln in prose), prose)
        sudo = [ln.strip()[:60] for ln in code_only(JS).splitlines() if 'sudo ' in ln and not ln.strip().startswith('not_owner:')]
        # the two Linux constants, the card's check that shows one as code, and 1.62.0 (vodkawrite-162) the
        # vodka_write_denied_linux card's chown step (a Linux-only card, title "Linux didn't let Save Garage write...")
        self.assertEqual(len(sudo), 4, sudo)
        self.assertTrue(all(ln.startswith(('const LINUX_PORT', 'const sub = t => p.cmd', 'steps:')) for ln in sudo), sudo)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class TheHelpAndTheCards(unittest.TestCase):
    """Rendered: the sending-back checklist, the Pair step's by-hand box and failure reasons, and the cards by system."""

    def text(self, html):
        """The page's texts, each on its own line, as i18n.js and the player read them (one text node each)."""
        return '\n'.join(re.sub(r'\s+', ' ', t).strip() for t in re.split(r'<[^>]+>', html)).replace('&amp;', '&')

    def asks(self, text):
        return [(rx.pattern, ln) for ln in text.splitlines() for rx in ASKS if rx.search(ln)] + COMMANDS.findall(text)

    def test_the_sending_back_checklist(self):
        src = ("const ic = id => '', esc = s => String(s), IPV6_HOW = {win32: 'w', darwin: 'm', linux: 'l'};\n"
               + between(JS, '  const para = ', '  const AGAIN =')
               + 'console.log(JSON.stringify(NW_CHECKS.map(([lead, more]) => [lead, more || ""])));')
        checks = run_node(src)
        step = [c for c in checks if c[0].startswith('On Windows')]
        self.assertEqual(len(step), 1)
        lead, more = step[0]
        self.assertEqual(lead, 'On Windows, set the network to Private and let Save Garage through Windows Firewall.')
        # the in-app way first: the Pair step's button, with a way there
        self.assertIn('Allow Save Garage through Windows Firewall', more)
        self.assertIn('data-act="go" data-view="pair"', more)
        # then Windows Security and Settings in clicks
        for words in ('Open Windows Security, then Firewall &amp; network protection, then Allow an app through firewall.',
                      'Click Change settings, then Allow another app, then Browse.', 'Click Add, tick Private, then click OK.',
                      'set Network profile type to Private'):
            self.assertIn(words, more)
        self.assertNotIn('<pre', more)
        self.assertNotIn('Start Save Garage.bat', more)
        for lead, more in checks:
            self.assertEqual(self.asks(self.text(lead + '<br>' + more)), [], lead)

    def test_the_help_answers_say_no_powershell(self):
        nw = between(JS, "      ['nw', 'Sending back fails with", "      ['ipv6',")
        self.assertIn('Only Allow Save Garage through Windows Firewall asks for administrator rights, and Windows asks you first.', nw)
        # every Help answer, Linux's permission answer left out
        help_src = without_linux(between(JS, '  const HELP = [', '  // the online guide'))
        self.assertEqual(self.asks(help_src), [])

    def test_the_pair_steps_firewall_box(self):
        src = ("const navigator = {platform: 'Win32', userAgent: ''};\n"
               "const store = {}; const localStorage = {getItem: k => store[k] ?? null, setItem: () => {}, removeItem: () => {}};\n"
               "const esc = v => String(v ?? '').replace(/[&<>\"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', \"'\": '&#39;'}[c]));\n"
               "const ic = id => '', sign = k => '', codeBox = (id, l, t) => '<pre data-no-i18n>' + t + '</pre>';\n"
               "const problemCard = (p, o) => [p.title, p.why, ...(p.steps || []).flat(), o.whyHtml || '', o.fixHtml || ''].join(' ');\n"
               + between(JS, '  const FW = {', '  function showFirewall(') + """
          const out = [];
          const f = {supported: true, checked: true, program: 'C:/SG/app/python/python.exe', missing: ['TCP 1004'], blocked: [], public: ['Home'],
                     publicMissing: ['TCP 1004'], thirdParty: [], elsewhere: []};
          FW.data = f; out.push(firewallHTML());
          for (const reason of [...Object.keys(FW_FAIL), 'nope']) { FW.result = 'failed'; FW.reason = reason; out.push(firewallHTML()); }
          FW.data = {...f, blocked: ['TCP 1004'], blockRules: [{name: 'Block', id: 'x', local: true, protocol: 'TCP', port: '1004'}]};
          FW.result = 'disable_failed'; out.push(firewallHTML());
          out.push(fwManualHTML(f));
          console.log(JSON.stringify(out));""")
        out = run_node(src)
        self.assertIn('data-act="fw-allow"', out[0])
        self.assertIn('Allow Save Garage through Windows Firewall', out[0])
        self.assertIn('To add the rules by hand', out[-1])
        self.assertIn('C:/SG/app/python/python.exe', out[-1])
        for html in out:
            self.assertNotIn('<pre', html)
            self.assertEqual(self.asks(self.text(html)), [], html[:200])

    def test_the_cards_by_system(self):
        out = node("""
          const shown = [];
          for (const os of ['win', 'mac', '']) {
            const p = problemOf({code: 'pair_failed'}, {os});
            shown.push([p.title, p.why, ...(p.steps || []).flat()].join(' '));
          }
          for (const [k, v] of Object.entries(PAIR_FIREWALL)) if (k !== 'linux') shown.push(v.join(' '));
          console.log(JSON.stringify(shown));""")
        for text in out:
            self.assertEqual(self.asks(text), [], text)
        self.assertIn('Allow Save Garage through Windows Firewall', out[0])
        self.assertIn('System Settings, then Network, then Firewall', out[1])

    def test_the_ipv6_data_card(self):
        card = between(JS, "    if (hint?.code === 'ipv6_data_unreached') {", "    if (hint?.code !== 'local_ipv6')")
        self.assertNotIn('transfer-network.md', card)
        self.assertIn('choose Allow Save Garage through Windows Firewall on the Pair step', card)
        self.assertEqual(self.asks(card), [])


class TheEngine(unittest.TestCase):
    def test_no_command_for_the_page(self):
        # the button's own elevated add stays; the command the page used to show by hand is gone
        self.assertFalse(hasattr(W, 'manual_command'))
        self.assertTrue(callable(W.elevate_command) and callable(W.allow))
        self.assertIn('-Verb RunAs', W.elevate_command('C:/SG/app/python/python.exe'))      # Windows' UAC prompt
        self.assertNotIn("'manual'", (ROOT / 'engine' / 'winfirewall.py').read_text('utf-8'))   # allow() hands no command over


class EveryLanguage(unittest.TestCase):
    NEW = ('On Windows, set the network to Private and let Save Garage through Windows Firewall.',
           'Or go to the Pair step and choose Allow Save Garage through Windows Firewall. Windows asks for your permission, then Save Garage adds its rules for private networks. The button shows when the rules are missing.',
           'Or allow it by hand in Windows Security:',
           'Pick Save Garage’s python.exe: in the folder Save Garage is installed in, open app, then python.',
           'To set the network to Private, open Settings, then Network & internet. Choose Wi-Fi or Ethernet, pick your network, and set Network profile type to Private.',
           'Running Save Garage as administrator isn’t needed. Only Allow Save Garage through Windows Firewall asks for administrator rights, and Windows asks you first.',
           'On Windows, set your home network to Private, and choose Allow Save Garage through Windows Firewall on the Pair step.')
    GONE = ('Or add this rule: open PowerShell as administrator in the Save Garage folder, the one with Start Save Garage.bat, and run:',
            'To remove the rule later, run:', 'Only adding the firewall rule needs an administrator PowerShell.',
            'Or right-click Start, choose Terminal (Admin) or Windows PowerShell (Admin), and run:',
            'On Windows, see app/docs/transfer-network.md for the private-network firewall repair.')

    def test_new_in_all_14_and_the_old_gone(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in self.NEW:
                self.assertIn(k, JS.replace('&amp;', '&'), k[:40])
                v = d.get(k)
                self.assertTrue(v, (code, k[:40]))
                self.assertNotIn('\u2014', v)
                self.assertNotIn('PowerShell', v)
            for k in self.GONE:
                self.assertNotIn(k, d, (code, k[:40]))


if __name__ == '__main__':
    unittest.main()
