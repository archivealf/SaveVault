"""1.60.0, two Discord threads.

Pairing: a PS5 never listed Save Garage in Data Transfer, even on a phone hotspot, until the player turned "sharing" on:
Windows' Network discovery and File and printer sharing. The Pair step's checklist, a failed pairing's card (Windows
only), Help's CE-112025-1 and not-listed answers and docs/transfer-network.md say where to turn them on, in clicks, and
the Pair step's Windows check (winfirewall.status, read only) says when Network discovery is off for private networks,
from each built-in rule's Group, which is the same in every language.

Sign-in: signin_bad_answer with HTTP 303 on 1.59.5, while GarlicSaves itself answered without a redirect. A 3xx (but 304)
to any GarlicSaves request is garlic.Redirected, never followed (the key and the device code never go to another host):
the sign-in stops with 'redirected', a job with garlic_redirected, and Show details names the host it pointed to, never
its path or query. The sign-in tests run the real curl against a fake GarlicSaves on 127.0.0.1; nothing goes to the
network."""
import http.server
import json
import os
import re
import shutil
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app            # noqa: E402
import garlic         # noqa: E402
import winfirewall    # noqa: E402
import test_problem_cards as pc     # noqa: E402  (its node() runs the page's problem-card module)

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
DOC = (ROOT / 'docs' / 'transfer-network.md').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NO_PROXY_ENV = {n: '' for n in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY',
                                'no_proxy', 'NO_PROXY')}

# the new texts, as the page's translation keys (i18n.js: a number is {0})
KEYS = (
    'Network discovery and File and printer sharing are on for this network.',
    'Settings, then Network & internet, then Advanced network settings, then Advanced sharing settings. Turn both on under Private networks. On Windows {0}, it is in Control Panel, then Network and Sharing Center, then Change advanced sharing settings.',
    'Turn on Network discovery and File and printer sharing for this network.',
    'On Windows, turn on Network discovery and File and printer sharing.',
    'On Windows, also turn on Network discovery and File and printer sharing under Private networks: Settings, then Network & internet, then Advanced network settings, then Advanced sharing settings. A player’s PS5 listed Save Garage only after that.',
    'Network discovery is off for private networks',
    'Windows has Network discovery turned off for private networks, so it can keep the PS5 from finding Save Garage, even when the firewall rules are in place.',
    'Something on your network redirected the sign-in',
    'Something on your network redirected GarlicSaves',
    'Something on your network sent GarlicSaves’ sign-in somewhere else (HTTP {0}). Save Garage didn’t follow it, so nothing was sent there.',
    'Something on your network sent Save Garage’s requests to GarlicSaves somewhere else, so they never reached it. Save Garage didn’t follow them, so nothing was sent there. Your saves are safe on this computer.',
    'On Wi-Fi with a login page, such as at a hotel, school or café, open a web browser first and log in.',
    'Pause your antivirus’s web protection or HTTPS scanning, and any DNS or parental filter.',
    'Or connect this computer to your phone’s hotspot, then try again.',
)


class FakeRedirector(http.server.ThreadingHTTPServer):
    """Answers every request with `status` and a Location of `location` (relative to itself when it starts with '/'),
    like a captive portal or a filter would, and keeps each request's method and path."""

    def __init__(self, status=303, location='/followed?session=secret'):
        self.seen = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def answer(self):
                n = int(self.headers.get('Content-Length') or 0)
                if n:
                    self.rfile.read(n)
                outer.seen.append((self.command, self.path))
                if self.path.startswith('/followed'):           # what a followed redirect would get: a valid code
                    out = json.dumps({'device_code': 'dc_' + 'x' * 20, 'user_code': 'ABCD-EFGH', 'interval': 3,
                                      'expires_in': 600, 'verification_uri': 'https://garlicsaves.com/device'}).encode()
                    self.send_response(201)
                else:
                    out = b'<html>Please log in to the Wi-Fi</html>'
                    self.send_response(status)
                    self.send_header('Location', outer.url + location if location.startswith('/') else location)
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)
            do_GET = do_POST = do_DELETE = answer

            def log_message(self, *a):
                pass
        super().__init__(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()


def sign_in(g):
    stop = threading.Event()
    return g.sign_in(lambda *a: stop.set(), stop)


class Target(unittest.TestCase):
    def test_host_only(self):
        for loc, want in (('https://portal.example.net/login?session=secret#x', 'portal.example.net'),
                          ('http://user:pw@Captive.Example.COM.:8080/a/b', 'captive.example.com'),
                          ('//filter.isp.example/block', 'filter.isp.example'),
                          ('http://192.168.1.1/login', '<address> (local network)'),
                          ('http://[fe80::1]/', '<address> (local network)'),
                          ('http://93.184.216.34/', '<address>'),
                          ('/login?next=/api', 'the same host'), ('login', 'the same host'),
                          ('', 'no Location header'), (None, 'no Location header'),
                          ('http://exa mple.com/', '<host>'), ('http://ex_ample.com/', '<host>'), ('http:///x', '<host>')):
            self.assertEqual(garlic.redirect_target(loc), want, loc)

    def test_what_is_a_redirect(self):
        self.assertEqual([s for s in range(100, 600) if garlic.redirected(s)], [s for s in range(300, 400) if s != 304])

    def test_it_is_a_network_error(self):
        e = garlic.Redirected(303, 'portal.example.net')
        self.assertIsInstance(e, garlic.NetworkError)
        self.assertIn(garlic.NetworkError, garlic.FailoverGarlic.RETRYABLE)     # tried again, then the backup
        self.assertEqual((e.status, e.where, e.exit), (303, 'portal.example.net', None))
        self.assertTrue(str(e).startswith('network: '))
        self.assertIn('HTTP 303', str(e))

    def test_never_follows(self):
        src = (ROOT / 'engine' / 'garlic.py').read_text('utf-8')
        self.assertNotIn("'-L'", src)
        self.assertNotIn('--location', src)
        self.assertNotIn("'-L',", (ROOT / 'engine' / 'garlicstats.py').read_text('utf-8'))


@unittest.skipUnless(shutil.which('curl'), 'needs curl')
class RealCurl(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, NO_PROXY_ENV)
        env.start()
        self.addCleanup(env.stop)

    def server(self, *a):
        srv = FakeRedirector(*a)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def test_sign_in_stops_at_the_redirect(self):
        srv = self.server(303, '/followed?session=secret')
        with self.assertRaises(garlic.SignInError) as c:
            sign_in(garlic.Garlic(srv.url))
        e = c.exception
        self.assertEqual((e.code, e.status), ('redirected', 303))
        self.assertEqual(srv.seen, [('POST', '/api/v1/device/code')])     # never followed
        self.assertTrue(e.detail.startswith('redirected to: <address> (local network)\n'), e.detail)
        self.assertIn('HTTP 303', e.detail)
        self.assertIn('proxy: none', e.detail)
        for gone in ('secret', '/followed', '127.0.0.1'):
            self.assertNotIn(gone, e.detail)
        self.assertIn('redirected (HTTP 303)', str(e))

    def test_details_name_the_host_only(self):
        for status in (301, 302, 307, 308):
            srv = self.server(status, 'https://portal.example.net/login?token=abc&mac=00:11:22:33:44:55')
            with self.assertRaises(garlic.SignInError) as c:
                sign_in(garlic.Garlic(srv.url))
            self.assertEqual((c.exception.code, c.exception.status), ('redirected', status))
            self.assertTrue(c.exception.detail.startswith('redirected to: portal.example.net\n'))
            for gone in ('token', 'abc', '/login', '00:11'):
                self.assertNotIn(gone, c.exception.detail)

    def test_a_job_request_with_the_key_stops_too(self):
        srv = self.server(302, 'https://filter.example.org/blocked?u=1')
        g = garlic.Garlic(srv.url, key='gsk_' + 'a' * 40)
        if not garlic.valid_key(g.key):
            self.skipTest('the key format changed')
        with self.assertRaises(garlic.Redirected) as c:
            g._json([srv.url + '/api/v1/jobs/abc'], timeout=20)
        self.assertEqual((c.exception.status, c.exception.where), (302, 'filter.example.org'))
        self.assertEqual(srv.seen, [('GET', '/api/v1/jobs/abc')])

    def test_the_reachability_probe_reads_it_as_unreachable(self):
        srv = self.server(302, 'https://portal.example.net/')
        g = garlic.Garlic(srv.url)
        self.assertFalse(g.reachable())
        self.assertTrue(any('redirected (HTTP 302)' in n for n in garlic.http_notes()))
        self.assertEqual(srv.seen, [('GET', garlic.REACH_PATH)])


class App(unittest.TestCase):
    def test_sign_in_state(self):
        err = garlic.SignInError('redirected', 303, detail='redirected to: portal.example.net\ncurl exit code: 0\nproxy: none')
        with patch.object(app.G, 'sign_in', side_effect=err), patch.dict(app.SIGNIN), patch('sys.stderr'):
            app.SIGNIN.update(run=7, status='starting')
            app.signin_run(7, threading.Event())
            s = app.garlic_state()['signin']
            self.assertEqual((s['status'], s['error'], s['http']), ('error', 'redirected', 303))
            self.assertTrue(s['detail'].startswith('redirected to: portal.example.net'))

    def test_a_job_ends_with_garlic_redirected(self):
        out = app.decrypt_error(garlic.Redirected(303, 'portal.example.net'))
        self.assertEqual(out['code'], 'garlic_redirected')
        self.assertIn('portal.example.net', out['detail'])
        self.assertEqual(app.decrypt_error(garlic.NetworkError('network: x', 7, 'x'))['code'], 'garlic_unreachable')
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        i = src.index("except garlic.Redirected as e:")
        self.assertLess(i, src.index("except garlic.NetworkError as e:        # no answer at all"))


def rule(grp, profile='Private', action='Allow', name='r'):
    return {'name': name, 'action': action, 'profile': profile, 'grp': grp, 'protocol': 'UDP', 'port': '137', 'program': 'System'}


CORE = rule('@FirewallAPI.dll,-25000', 'Any', name='Core Networking')
DISC = '@FirewallAPI.dll,-32752'
SHARE = '@FirewallAPI.dll,-28502'


def status(rules, category='Private', private_on='True', local_allow='True'):
    raw = {'profiles': [{'alias': 'Wi-Fi', 'category': category}],
           'firewall': [{'name': 'Domain', 'enabled': 'True'}, {'name': 'Private', 'enabled': private_on}, {'name': 'Public', 'enabled': 'True'}],
           'rules': rules, 'localRules': [{'name': 'Private', 'allow': local_allow}], 'service': 'Running'}
    return winfirewall.evaluate(raw, r'C:\SaveGarage\app\python\python.exe')


class Sharing(unittest.TestCase):
    def test_read_from_the_rules_group(self):
        self.assertIn('grp = [string]$_.Group', winfirewall.PS_STATUS)
        self.assertNotIn('RunAs', winfirewall.PS_STATUS)            # read only, no administrator rights

    def test_off_and_on(self):
        self.assertEqual(status([CORE])['sharingOff'], ['discovery', 'sharing'])
        self.assertEqual(status([CORE, rule(DISC)])['sharingOff'], ['sharing'])
        self.assertEqual(status([CORE, rule(DISC, 'Domain, Private'), rule(SHARE, 'Any')])['sharingOff'], [])
        self.assertEqual(status([CORE, rule('@FirewallAPI.dll,-28672'), rule(DISC.upper())])['sharingOff'], [])   # Restrictive, any case

    def test_only_an_allow_rule_on_private_networks_counts(self):
        self.assertEqual(status([CORE, rule(DISC, 'Public'), rule(DISC, 'Domain')])['sharingOff'], ['discovery', 'sharing'])
        self.assertEqual(status([CORE, rule(DISC, action='Block')])['sharingOff'], ['discovery', 'sharing'])

    def test_a_public_network_is_told_about_private_networks(self):
        out = status([CORE], category='Public')
        self.assertEqual(out['public'], ['Wi-Fi'])
        self.assertEqual(out['sharingOff'], ['discovery', 'sharing'])

    def test_said_only_when_sure(self):
        self.assertEqual(status([CORE], private_on='False')['sharingOff'], [])          # the firewall is off
        self.assertEqual(status([CORE], local_allow='False')['sharingOff'], [])         # an administrator's policy
        self.assertEqual(status([CORE], category='DomainAuthenticated')['sharingOff'], [])
        self.assertEqual(status([dict(CORE, grp='')])['sharingOff'], [])                # no Group came with the rules
        self.assertEqual(status([{k: v for k, v in CORE.items() if k != 'grp'}])['sharingOff'], [])
        raw = {'profiles': [], 'firewall': [], 'rules': [CORE]}
        self.assertEqual(winfirewall.evaluate(raw, 'C:\\x\\python.exe')['sharingOff'], [])

    def test_status_carries_it(self):
        out = {'profiles': [{'alias': 'Ethernet', 'category': 'Private'}], 'firewall': [{'name': 'Private', 'enabled': 'True'}],
               'rules': [CORE, rule(SHARE)], 'service': 'Running'}

        class Ran:
            stdout = json.dumps(out)
        got = winfirewall.status(r'C:\SaveGarage\app\python\python.exe', run=lambda *a, **k: Ran())
        self.assertEqual(got['sharingOff'], ['discovery'])


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Cards(unittest.TestCase):
    def test_failed_pairing_has_the_step_on_windows_only(self):
        out = pc.node("""console.log(JSON.stringify(['win', 'mac', 'linux', ''].map(os => problemOf({code: 'pair_failed'}, {os}).steps)));""")
        win, mac, linux, other = out
        step = ['Turn on Network discovery and File and printer sharing for this network.',
                'Settings, then Network & internet, then Advanced network settings, then Advanced sharing settings. Turn both on under Private networks. On Windows 10, it is in Control Panel, then Network and Sharing Center, then Change advanced sharing settings.']
        self.assertEqual(win.index(step), 2)                      # right after the firewall step
        self.assertEqual(win[1][0], 'Let Save Garage through Windows Firewall.')
        self.assertLessEqual(len(win), 5)
        for s in (mac, linux, other):
            self.assertNotIn(step, s)
            self.assertEqual(len(s), 4)

    def test_sign_in_redirect_card(self):
        p = pc.node("""console.log(JSON.stringify(problemOf({code: 'signin_redirected', detail: 'HTTP 303\\nredirected to: portal.example.net'},
          {kind: 'signin', errText: () => SIGNIN_ERR.redirected.replace('{0}', 303)})));""")
        self.assertEqual(p['title'], 'Something on your network redirected the sign-in')
        self.assertEqual(p['why'], 'Something on your network sent GarlicSaves’ sign-in somewhere else (HTTP 303). Save Garage didn’t follow it, so nothing was sent there.')
        self.assertEqual(p['tone'], 'bad')
        text = ' '.join(s if isinstance(s, str) else ' '.join(s) for s in p['steps'])
        for want in ('login page', 'open a web browser first', 'VPN or proxy', 'web protection or HTTPS scanning', 'DNS or parental filter', 'hotspot'):
            self.assertIn(want, text)
        self.assertEqual(p['fix']['act'], 'signin')
        self.assertIn('portal.example.net', p['raw'])

    def test_job_redirect_card(self):
        p = pc.node("""console.log(JSON.stringify(problemOf({code: 'garlic_redirected', detail: 'network: something on this network redirected (HTTP 302) to portal.example.net, not followed'}, {kind: 'download'})));""")
        self.assertEqual(p['title'], 'Something on your network redirected GarlicSaves')
        self.assertIn('somewhere else', p['why'])
        self.assertEqual(p['fix'], {'act': 'download', 'label': 'Download again'})     # retry: the action that failed
        self.assertEqual(len(p['steps']), 4)

    def test_pair_step_and_help(self):
        view = pc.between(JS, '  function viewPair() {', '  // Windows Firewall and pairing')
        self.assertIn('if (IS_WIN) ready.push(\'Windows calls this network Private, not Public.\',', view)
        self.assertIn('Network discovery and File and printer sharing are on for this network.<span class="path">${esc(WIN_SHARING_HOW)}</span>', view)
        self.assertIn('.st3-ready li .path {', CSS)
        fw = pc.between(JS, '  function firewallHTML() {', '  function showFirewall(')
        self.assertIn("off.includes('discovery')", fw)
        self.assertIn("code: 'firewall_sharing'", fw)
        self.assertIn('data-act="fw-recheck"', fw[fw.index('firewall_sharing'):])
        help_ = pc.between(JS, "      ['ce-112025', ", "      ['mac', ")
        self.assertIn("['On Windows, turn on Network discovery and File and printer sharing.', esc(WIN_SHARING_HOW)]", help_)
        self.assertLess(help_.index('Let Save Garage through this computer’s firewall.'), help_.index('On Windows, turn on Network discovery'))
        listed = pc.between(JS, "      ['not-listed', ", "      ['ce-112025', ")
        self.assertIn('On Windows, also turn on Network discovery and File and printer sharing under Private networks: Settings, then Network &amp; internet,', listed)
        # the Mac's own line (firewall and Local Network) is there already, and stays
        self.assertIn('The Mac’s firewall lets Save Garage in, and Local Network is on for it.', JS)

    def test_no_command_to_paste(self):
        new = JS[JS.index('const WIN_SHARING_HOW'):JS.index('const PB = {')]
        for word in ('PowerShell', 'Win + R', 'Windows+R', 'netsh', 'cmd', 'Terminal'):
            self.assertNotIn(word, new)


class Docs(unittest.TestCase):
    def test_docs(self):
        self.assertIn('Turn on **Network discovery** and **File and printer sharing**', DOC)
        self.assertIn('on Windows, turn on Network discovery and File and printer sharing (Settings, Network & internet, Advanced network settings, Advanced sharing settings', DOC)
        api = (ROOT / 'docs' / 'API.md').read_text('utf-8')
        self.assertIn('`redirected` (1.60.0', api)
        self.assertIn('garlic_redirected', api)


class Languages(unittest.TestCase):
    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in KEYS:
                v = d.get(k)
                self.assertTrue(v, (code, k[:50]))
                self.assertNotIn('—', v, (code, k[:40]))
                self.assertNotIn('–', v, (code, k[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', v)), (code, k[:40]))
                for name in ('PS5', 'Save Garage', 'GarlicSaves', 'HTTP'):
                    if name in k:
                        self.assertIn(name, v, (code, name, k[:40]))

    def test_the_keys_are_the_pages_texts(self):
        for k in KEYS:
            text = k.replace('{0}', '10' if 'Windows {0}' in k else '{0}')
            self.assertTrue(text in JS or text.replace('&', '&amp;') in JS, k[:60])

    def test_no_em_dash_in_english(self):
        for k in KEYS:
            self.assertNotIn('—', k)


if __name__ == '__main__':
    unittest.main()
