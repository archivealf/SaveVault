"""1.61.0 (pairhints-161, todo_161 item 7): pairing help and Windows or Mac/Linux honesty.

- Xbox needs Windows: on a Mac or Linux the Xbox transfer can't work (it goes through the Xbox app on Windows), and 12+
  players asked why Connect has no Xbox there (GitHub #310; itsgoobie on Linux: choosing Xbox went straight to PS5). The
  Connect step says so in one line, the PS5 and Open a save file ways unchanged; a choice of Xbox kept in the browser is
  never used there (SGPlatformChoice.wantedXbox) and gets the same line in a callout.
- A failed pairing's card (pair_failed, also the TimeoutError "no search from the PS5 reached this computer") names the
  pick in Data Transfer (Save Garage Pairing, not another PS5), CE-112069-9 and "can't transfer data", one router with the
  same Wi-Fi and no VPN; Help has a CE-112069-9 answer and the Pair step links to it. No command in any of it.
- No IPv6: a send-back that waits or ends (upload_no_ps5, upload_stalled) for a PS5 that asks for its data over IPv6, on
  a computer with no global IPv6 address (Show details says both, or state.console.ipv6Path), says to turn IPv6 on in the
  router, then Send over IPv4; with Send over IPv4 on already (sluvzzz), that IPv4 is the wrong switch for this PS5 and
  which switches to change instead (as the "PS5 connected" checklist's stallV6 says)."""
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nodescript                                      # noqa: E402
from test_problem_cards import JS, LANGS, I18N, between, node   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CHOICE = (ROOT / 'ui' / 'platform-choice.js').read_text('utf-8')
HAVE_NODE = shutil.which('node') is not None

# the Show details lines the engine writes (app.data_address_note, transfer_path_note, job_upload's log)
ASKED_V6 = 'The PS5 asked for the newer kind of answer: its data comes over IPv6.'
NO_GLOBAL = 'This computer has no global IPv6 address on the network the PS5 uses, only a link-local one.'
SLUVZZZ = ['IPv4 send-back is on (Experimental): the PS5 gets the older kind of answer, with its data over IPv4.',
           "This PS5 asked for the newer kind of answer before (its data over IPv6) and did not fetch the save from this "
           "computer's link-local IPv6 address, and this computer still has no global IPv6 address on the network adapter "
           "it uses for the PS5 (Wi-Fi). PS5s like this have turned the older IPv4 answer down too (NW-102265-6). What is "
           "known to work: IPv6 turned on in the router, or a phone hotspot that gives IPv6."]
IPV4_STEP = 'Turn on Send over IPv4 and send again.'

# every new English text, as app.js has it
NEW = (
    'Xbox saves need Save Garage on Windows (it uses the Xbox app).',
    'Xbox isn’t available on this computer.',
    'Here you can use a PS5, or open a save file from this computer.',
    'Click Start pairing first, then open Data Transfer on the PS5 within 5 minutes and pick “Save Garage Pairing”, not another PS5.',
    'Settings, then System, then System Software, then Data Transfer. If the PS5 shows CE-112025-1 or CE-112069-9, or says it can’t transfer data before Save Garage shows Paired, go back and open Data Transfer again.',
    'Connect the PS5 and this computer to the same router, with no VPN on this computer.',
    'Not guest, school, college or hotel Wi-Fi: those keep devices apart. On Wi-Fi, join the same network name on both, as some routers keep their 2.4 GHz and 5 GHz networks apart, and so can an extender. Quick test: connect both to your phone’s hotspot and try there.',
    'The PS5 says it can’t transfer data (CE-112069-9)',
    'Right after you pick Save Garage Pairing, this is expected once the Pair step shows Paired. At any other time, the PS5 couldn’t reach Save Garage on this computer. Check these, in this order:',
    'Pick Save Garage in Data Transfer, not another PS5.',
    'Save Garage Pairing on the Pair step, and Save Garage when you download or send back. Start the step in Save Garage first, so it waits for the PS5. Data Transfer also lists other PS5 consoles nearby.',
    'A Chromebook can’t do this.',
    'Its Linux runs on a network of its own inside the Chromebook, which the PS5 can’t reach. Use a Windows PC, a Mac or a Linux PC on the same network.',
    'The PS5 says it can’t transfer data, and this step doesn’t show Paired?',
    'What to check',
    'Turn on IPv6 in your router.',
    'This computer has no main IPv6 address on this network, and this PS5 asks for the save over IPv6. In the router’s settings, set IPv6 to Native, Auto or On, then restart the router, the PS5 and this computer.',
    'Send over IPv4 is already on, and this PS5 still didn’t take the save.',
    'This PS5 asks for the save over IPv6, so IPv4 is the wrong switch for it, and this computer has no main IPv6 address on this network. Turn on IPv6 in your router, or use a phone hotspot that gives IPv6. After that, choose Cancel if this send-back is still waiting. Turn Send over IPv4 off and Send over your main IPv6 address on under If sending fails, then send again.',
    'Open If sending fails',
)


def run_node(script):
    out = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)


def cards(pairs):
    """problemOf for each [error, ctx], with the page's own module."""
    return node('console.log(JSON.stringify(%s.map(([e, c]) => problemOf(e, c))));' % json.dumps(pairs))


def texts(p):
    return json.dumps(p['steps'], ensure_ascii=False)


@unittest.skipUnless(HAVE_NODE, 'Node.js is not installed')
class XboxNeedsWindows(unittest.TestCase):
    def choice(self, stored, supported):
        """platform-choice.js in Node, with `stored` kept in the browser and the engine's xboxCloud.supported."""
        return run_node("""
          const store = {%s}; const window = {localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: k => { delete store[k]; }}};
          const document = {addEventListener: () => {}, dispatchEvent: () => {}}; globalThis.CustomEvent = class { constructor(t, o) { this.type = t; this.detail = o?.detail; } };
          %s
          const P = window.SGPlatformChoice; P.setSupported(%s);
          console.log(JSON.stringify({platform: P.getPlatform(), needs: P.needsChoice(), wanted: P.wantedXbox()}));"""
                        % ("'save-garage-platform': %s" % json.dumps(stored) if stored else '', CHOICE, json.dumps(supported)))

    def test_a_kept_xbox_choice_falls_back_to_the_ps5_and_is_named(self):
        self.assertEqual(self.choice('xbox', False), {'platform': 'playstation', 'needs': False, 'wanted': True})
        self.assertEqual(self.choice('playstation', False), {'platform': 'playstation', 'needs': False, 'wanted': False})
        self.assertEqual(self.choice(None, False), {'platform': 'playstation', 'needs': False, 'wanted': False})
        self.assertEqual(self.choice('xbox', True), {'platform': 'xbox', 'needs': False, 'wanted': False})     # Windows: as before
        self.assertEqual(self.choice(None, True), {'platform': None, 'needs': True, 'wanted': False})

    def note(self, mac, linux, supported, wanted):
        fn = between(JS, "  const XBOX_NEEDS_WIN =", "\n  function viewConnect()")
        return run_node("""const IS_MAC = %s, IS_LINUX = %s;
          const window = {SGPlatformChoice: {isSupported: () => %s, wantedXbox: () => %s}};
          %s
          console.log(JSON.stringify(xboxWinNote()));""" % (json.dumps(mac), json.dumps(linux), json.dumps(supported), json.dumps(wanted), fn))

    def test_the_line_on_a_mac_and_on_linux_only(self):
        line = 'Xbox saves need Save Garage on Windows (it uses the Xbox app).'
        mac, linux = self.note(True, False, False, False), self.note(False, True, False, False)
        for html in (mac, linux):
            self.assertIn(line, html)
            self.assertIn('class="note xbox-needs-win"', html)
            self.assertNotIn('data-act', html)                  # a line, nothing to click
        self.assertEqual(self.note(False, False, True, False), '')      # Windows on the PC: the choice screen has Xbox
        self.assertEqual(self.note(False, False, False, False), '')     # a phone or anything else: not this line
        kept = self.note(False, True, False, True)
        self.assertIn('Xbox isn’t available on this computer.', kept)
        self.assertIn(line, kept)
        self.assertIn('role="status"', kept)

    def test_connect_keeps_the_ps5_and_open_a_save_file(self):
        ps = between(JS, '  function viewPSConnect() {', '\n  const CAPS = [')
        self.assertIn('<div class="stack st3-body">\n        ${xboxWinNote()}', ps)
        self.assertIn('data-act="discover"', ps)
        self.assertIn('${localButton()}', ps)
        conn = between(JS, '  function viewConnect() {', '\n  function viewPSConnect()')
        self.assertIn('needsChoice()) return window.SGPlatformChoice.platformChoiceHTML(pcLocalChoice())', conn)
        self.assertIn("wantedXbox: () => !supported && platform === 'xbox',", CHOICE)
        self.assertIn("getPlatform: () => !supported ? 'playstation' : platform,", CHOICE)     # never Xbox off Windows


@unittest.skipUnless(HAVE_NODE, 'Node.js is not installed')
class PairingFixIt(unittest.TestCase):
    TIMEOUT = ('Pairing stopped (TimeoutError: pairing timed out before the PS5 request arrived; no search from the PS5 '
               "reached this computer). Check the PS5, your network, and this computer's firewall.")

    def test_the_card_names_the_pick_the_codes_and_the_network(self):
        out = cards([[{'code': 'pair_failed', 'detail': self.TIMEOUT}, {'kind': 'pair', 'os': os}] for os in ('win', 'mac', 'linux', '')])
        for p, os in zip(out, ('win', 'mac', 'linux', '')):
            t = texts(p)
            self.assertIn('never reached this computer', p['why'])
            for words in ('not another PS5', 'CE-112069-9', 'can’t transfer data', 'Paired', 'same router', 'no VPN',
                          'same network name', 'GHz', 'guest', 'hotspot', 'Start pairing first', 'Forget pairing'):
                self.assertIn(words, t, (os, words))
            self.assertLessEqual(len(p['steps']), 5, os)
            self.assertNotIn('sudo', t)                         # no command: Linux gets its ports, in words
            self.assertEqual(p['help'], ['connect', 'ce-112025'])
        self.assertIn('Allow Save Garage through Windows Firewall', texts(out[0]))
        self.assertIn('Local Network', texts(out[1]))
        self.assertIn('TCP ports 1004 and 1005 and UDP port 1006', texts(out[2]))
        self.assertIn('ufw', texts(out[2]))
        self.assertNotIn('Windows', texts(out[2]))

    def test_help_has_a_ce_112069_answer_and_the_pair_step_links_it(self):
        ans = between(JS, "      ['ce-112069',", "      ['mac',")
        for words in ('CE-112069-9', 'Pick Save Garage in Data Transfer, not another PS5.', 'PAIR_NETWORK', 'Chromebook',
                      'Linux: allow TCP ports 1004 and 1005 and UDP port 1006.', 'WIN_SHARING_HOW'):
            self.assertIn(words, ans)
        self.assertNotIn('sudo', ans)
        self.assertNotIn('codeBox', ans)
        pair = between(JS, '  function viewPair() {', '\n  // Windows Firewall and pairing')
        self.assertIn("helpLink('connect', 'ce-112069', 'What to check')", pair)
        self.assertLess(pair.index("'not-listed'"), pair.index("'ce-112069'"))


@unittest.skipUnless(HAVE_NODE, 'Node.js is not installed')
class NoIpv6(unittest.TestCase):
    def test_ipv4_off_router_first_then_ipv4(self):
        for code in ('upload_no_ps5', 'upload_stalled'):
            p, = cards([[{'code': code, 'detail': 'nothing from the PS5 for 20 min', 'log': [{'m': ASKED_V6}, {'m': NO_GLOBAL}]},
                         {'kind': 'upload', 'os': 'linux'}]])
            leads = [s[0] if isinstance(s, list) else s for s in p['steps']]
            self.assertIn('Turn on IPv6 in your router.', leads, code)
            self.assertEqual(leads.index('Turn on IPv6 in your router.') + 1, leads.index(IPV4_STEP), code)
            self.assertEqual(p['fix'], {'act': 'upload-ipv4', 'label': 'Send again over IPv4'})
            self.assertIn('no main IPv6 address', texts(p))

    def test_ipv4_on_says_it_is_the_wrong_switch(self):
        log = [{'m': m} for m in SLUVZZZ]
        out = cards([[{'code': 'upload_no_ps5', 'detail': 'nothing from the PS5 for 20 min; no PS5 connected', 'log': log}, {'kind': 'upload', 'os': 'win'}],
                     [{'code': 'upload_stalled', 'detail': 'x', 'log': log}, {'kind': 'upload', 'os': 'mac'}],
                     [{'code': 'upload_no_ps5', 'detail': 'x'}, {'kind': 'upload', 'os': 'win', 'ipv6Path': True, 'ipv4': True}],
                     [{'code': 'upload_no_ps5', 'detail': 'x', 'log': [ASKED_V6, NO_GLOBAL,
                       'The PS5 asked for the newer kind of answer and got the older one (the IPv4 fallback): its data comes over IPv4.']}, {'kind': 'upload'}]])
        for p in out:
            t = texts(p)
            self.assertNotIn(IPV4_STEP, t)
            self.assertIn('Send over IPv4 is already on, and this PS5 still didn’t take the save.', t)
            self.assertIn('IPv4 is the wrong switch', t)
            self.assertIn('Turn Send over IPv4 off and Send over your main IPv6 address on under If sending fails', t)
            self.assertIn('Turn on IPv6 in your router', t)
            self.assertEqual(p['fix'], {'go': {'view': 'send', 'open': 'sendAdvanced', 'find': 'If sending fails'}, 'label': 'Open If sending fails'})
            self.assertNotIn('upload-ipv4', json.dumps(p.get('fix2')))

    def test_the_state_alone_and_nothing_else_changes(self):
        on, off, plain, other = cards([
            [{'code': 'upload_no_ps5', 'detail': 'x'}, {'kind': 'upload', 'ipv6Path': True, 'ipv4': True}],
            [{'code': 'upload_no_ps5', 'detail': 'x'}, {'kind': 'upload', 'ipv6Path': True}],
            [{'code': 'upload_no_ps5', 'detail': 'x', 'log': [ASKED_V6]}, {'kind': 'upload'}],      # IPv6 asked, global there
            [{'code': 'upload_failed', 'detail': 'x', 'log': [ASKED_V6, NO_GLOBAL]}, {'kind': 'upload', 'ipv6Path': True}]])
        self.assertIn('wrong switch', texts(on))
        self.assertIn('Turn on IPv6 in your router.', texts(off))
        self.assertNotIn('router', texts(plain))
        self.assertEqual(plain['fix'], {'act': 'upload-ipv4', 'label': 'Send again over IPv4'})
        self.assertNotIn('router', texts(other))

    def wait_help(self, log, ipv4=False, ipv6_path=False):
        block = between(JS, '  const IPV4_WHERE =', '  function uploadNetworkHelp(') + between(JS, '  const WAIT_HELP_AFTER', '\n  // the PS5 stopped before any file')
        return node("""const S = {ipv4: %s}, IS_MAC = false;
          const pbCtx = kind => ({kind, os: 'linux', reachOut: null, ipv6Path: %s, ipv4: S.ipv4});
          %s
          console.log(JSON.stringify(uploadWaitHelp({kind: 'upload', stage: 'waiting_console', stageElapsed: 60, ps5: null, log: %s})));"""
                    % (json.dumps(ipv4), json.dumps(ipv6_path), block, json.dumps([{'m': m} for m in log])))

    def test_the_wait_help_while_it_waits(self):
        plain = self.wait_help([])
        self.assertIn('<strong>IPv6.</strong>', plain)
        self.assertIn('data-act="upload-ipv4"', plain)
        off = self.wait_help([ASKED_V6, NO_GLOBAL])
        self.assertIn('Turn on IPv6 in your router.', off)
        self.assertIn('data-act="upload-ipv4"', off)                   # then Send over IPv4, one click
        self.assertLess(off.index('Turn on IPv6 in your router.'), off.index('data-act="upload-ipv4"'))
        self.assertNotIn('<strong>IPv6.</strong>', off)
        on = self.wait_help(SLUVZZZ)
        self.assertIn('Send over IPv4 is already on, and this PS5 still didn’t take the save.', on)
        self.assertIn('choose Cancel', on)
        self.assertNotIn('data-act="upload-ipv4"', on)
        self.assertIn('Send over IPv4 is already on', self.wait_help([], ipv4=True, ipv6_path=True))
        self.assertIn('${ipv6}</ol>', between(JS, '  function uploadWaitHelp(job) {', '\n  // the PS5 stopped before any file'))

    def test_the_live_no_global_card_is_as_before(self):
        fn = between(JS, "    if (hint?.code === 'ipv6_no_global') {", "    if (hint?.code === 'ipv6_data_unreached') {")
        self.assertNotIn('ipv4Step', fn)                                # #286: that card doesn't steer to IPv4
        self.assertIn('ipv6Ways()', fn)


class EveryTextInEveryLanguage(unittest.TestCase):
    def test_the_texts_are_in_the_page(self):
        for t in NEW:      # the first step's PS5 menu path is PS5_TRANSFER in the page
            self.assertTrue(t.replace('Settings, then System, then System Software, then Data Transfer.', '${PS5_TRANSFER}.') in JS, t[:60])
            self.assertNotIn('—', t)
            self.assertNotIn('–', t)

    @unittest.skipUnless(HAVE_NODE, 'Node.js is not installed')
    def test_translated(self):
        tpl = between(I18N, '  const NUM =', '  const SPLIT') + between(I18N, '  const norm =', '  // the units a text') + between(I18N, '  // placeholders numbered', '\n  let lang')
        keys = run_node(tpl + 'console.log(JSON.stringify(%s.map(t => renumber(templateOf(t)))));' % json.dumps(NEW))
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in keys:
                v = d.get(k)
                self.assertTrue(v and v != k, (code, k[:50]))
                self.assertNotIn('—', v, (code, k[:40]))
                self.assertNotIn('–', v, (code, k[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d\}', k)), sorted(re.findall(r'\{\d\}', v)), (code, k[:40]))
                for name in ('PS5', 'Xbox', 'Windows', 'IPv4', 'IPv6', 'Save Garage', 'Chromebook'):
                    if name in k:
                        self.assertIn(name, v, (code, name, k[:40]))


if __name__ == '__main__':
    unittest.main()
