"""1.58.0 (Discord "Data transfer not working", 1.57.0, lowgraphiics): on a PC with only Windows Firewall and Microsoft
Defender (Windows Security shows one firewall and one virus protection, network Private), the Pair step said another
firewall was installed. Windows is mocked here with PS_STATUS answers as Windows gives them (base64 of the UTF-8 JSON);
no PowerShell runs.

- productState is decoded as wscapi defines it: the state bits (0xF000) must be exactly on (0x1000), so an expired
  product (0x3000) or a snoozed one (0x2000) isn't on; the owner bits (0x0F00) say Microsoft (0x100) for Windows' own.
- A product whose name has Windows or Microsoft in it (any language), or whose program is Defender's, is Windows' own.
- A registration whose program is gone from disk (an uninstall left it) isn't a firewall that is on.
- A failed elevated add is 'refused', never blamed on another firewall.
- The card names the firewall it found, and "This isn't right" goes on with the Windows Firewall steps."""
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
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))
import winfirewall as W
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
from test_winfirewall import inner_of, added_rules, rule

PROG = 'C:\\Users\\lowg\\Downloads\\SaveGarage\\app\\python\\python.exe'
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

# productState values as Security Center gives them (decimal), and what they are
MS_ON = 397568          # 0x61100: Microsoft's own, on, up to date (Microsoft Defender)
MS_OFF = 393472         # 0x60100: Microsoft's own, off
ON = 266240             # 0x41000: another vendor's, on, up to date
ON_OLD_DEFS = 266256    # 0x41010: another vendor's, on, definitions out of date
OFF = 262144            # 0x40000: another vendor's, off
SNOOZED = 270336        # 0x42000
EXPIRED = 274432        # 0x43000: the 0x1000 bit is set, which until 1.58.0 read as on

DEFENDER_FW = {'name': 'Microsoft Defender Firewall', 'state': str(MS_ON), 'exe': 'windowsdefender://', 'found': ''}


def fw(name, state, exe='', found='True'):
    return {'name': name, 'state': str(state), 'exe': exe, 'found': found}


def b64(obj):
    return base64.b64encode(json.dumps(obj, ensure_ascii=False).encode('utf-8')).decode('ascii') + '\r\n'


class Windows:
    """run= for winfirewall: PS_STATUS answered as base64 with these FirewallProduct entries, and the elevated add with
    code (adding the rules when it is 0 and add is on)."""
    def __init__(self, third, rules=(), code=0, add=True):
        self.third, self.rules, self.code, self.add = third, list(rules), code, add

    def __call__(self, cmd, **kw):
        script = cmd[-1]
        if 'Start-Process' in script:
            if self.code == 0 and self.add:
                self.rules += added_rules(inner_of(script))
            return subprocess.CompletedProcess(cmd, self.code, '', '')
        raw = {'profiles': [{'alias': 'Ethernet', 'category': 'Private'}],
               'firewall': [{'name': n, 'enabled': 'True'} for n in ('Domain', 'Private', 'Public')],
               'rules': self.rules, 'thirdParty': self.third,
               'localRules': [{'name': n, 'allow': 'NotConfigured'} for n in ('Domain', 'Private', 'Public')], 'service': 'Running'}
        return subprocess.CompletedProcess(cmd, 0, b64(raw), '')


def status(third):
    return W.status(PROG, run=Windows(third))


class Detect(unittest.TestCase):
    def test_status_reads_the_product_program(self):
        for field in ('productState', 'pathToSignedProductExe', 'Test-Path -LiteralPath', 'ExpandEnvironmentVariables'):
            self.assertIn(field, W.PS_STATUS)

    def test_defender_only(self):
        # what lowgraphiics has: nothing registered, or Windows' own firewall registered under a name without "Windows"
        for third in ([], None, [DEFENDER_FW], DEFENDER_FW, [fw('Microsoft Defender Firewall', ON, 'windowsdefender://', '')]):
            s = status(third)
            self.assertTrue(s['checked'])
            self.assertEqual((s['thirdParty'], s['thirdPartyInfo']), ([], []), third)
        self.assertEqual(status([DEFENDER_FW])['thirdPartyIgnored'], [{'name': 'Microsoft Defender Firewall', 'why': 'microsoft'}])

    def test_microsoft_by_owner_bits_whatever_the_name(self):
        # a name with no Windows or Microsoft in it (a localised one), owned by Microsoft in productState
        s = status([fw('Защитник', MS_ON), fw('Defender', MS_OFF)])
        self.assertEqual(s['thirdParty'], [])
        # Defender for Endpoint, by its program
        s = status([fw('Sense', ON, '%ProgramFiles%\\Windows Defender Advanced Threat Protection\\MsSense.exe')])
        self.assertEqual(s['thirdParty'], [])

    def test_localised_windows_names(self):
        names = ('Pare-feu Windows Defender', 'Windows Defender-Firewall', 'Брандмауэр Защитника Windows', 'Microsoft Defender ファイアウォール',
                 'Windows Defender 防火墙', 'Firewall di Windows Defender', 'Zapora Windows Defender', 'Microsoft Defender Güvenlik Duvarı')
        s = status([fw(n, ON) for n in names])
        self.assertEqual(s['thirdParty'], [])
        self.assertEqual({x['why'] for x in s['thirdPartyIgnored']}, {'microsoft'})

    def test_defender_and_a_stale_uninstalled_av(self):
        # Windows Security shows one firewall: the McAfee trial the PC came with was removed, but its registration stayed,
        # still saying on (its program is gone), or expired, or off
        third = [DEFENDER_FW,
                 fw('McAfee Firewall', ON, 'C:\\Program Files\\McAfee\\MSC\\mcuihost.exe', 'False'),
                 fw('Avast Antivirus', EXPIRED, '%ProgramFiles%\\Avast Software\\Avast\\wsc_proxy.exe', 'True'),
                 fw('Kaspersky Plus', SNOOZED), fw('Norton 360', OFF, found='False')]
        s = status(third)
        self.assertEqual(s['thirdParty'], [])
        self.assertEqual({x['name']: x['why'] for x in s['thirdPartyIgnored']},
                         {'Microsoft Defender Firewall': 'microsoft', 'McAfee Firewall': 'missing', 'Avast Antivirus': 'off',
                          'Kaspersky Plus': 'off', 'Norton 360': 'off'})

    def test_a_real_third_party_firewall_is_named(self):
        third = [DEFENDER_FW, fw('Norton 360', ON, 'C:\\Program Files\\Norton Security\\Engine\\22.24.1.6\\wsc_proxy.exe'),
                 fw('Bitdefender Firewall', ON_OLD_DEFS, '%ProgramFiles%\\Bitdefender\\Bitdefender Security\\wsccommunicator.exe'),
                 fw('ESET Security', ON, 'C:\\Program Files\\ESET\\ESET Security\\ecmds.exe', '')]       # found unknown: still on
        s = status(third)
        self.assertEqual(s['thirdParty'], ['Bitdefender Firewall', 'ESET Security', 'Norton 360'])
        self.assertEqual({x['name']: x['vendor'] for x in s['thirdPartyInfo']},
                         {'Bitdefender Firewall': 'bitdefender', 'ESET Security': 'eset', 'Norton 360': 'norton'})
        # the card's info is the display name and vendor only
        self.assertEqual({k for x in s['thirdPartyInfo'] for k in x}, {'name', 'vendor'})

    def test_a_disabled_third_party_firewall_isnt(self):
        for state in (OFF, SNOOZED, EXPIRED, 0x40010, ''):
            self.assertEqual(status([fw('ZoneAlarm Free Firewall', state)])['thirdParty'], [], state)

    def test_localised_third_party_names(self):
        names = ('Pare-feu Norton', 'Брандмауэр ESET', 'Kaspersky ファイアウォール', 'Bitdefender Güvenlik Duvarı', 'Avast Firewall Premium')
        s = status([fw(n, ON) for n in names])
        self.assertEqual(s['thirdParty'], sorted(names))
        self.assertEqual({x['name']: x['vendor'] for x in s['thirdPartyInfo']},
                         {'Pare-feu Norton': 'norton', 'Брандмауэр ESET': 'eset', 'Kaspersky ファイアウォール': 'kaspersky',
                          'Bitdefender Güvenlik Duvarı': 'bitdefender', 'Avast Firewall Premium': 'avast'})

    def test_state_decoding(self):
        self.assertTrue(W._state_enabled(str(ON)) and W._state_enabled(str(MS_ON)) and W._state_enabled('0x41000'))
        for s in (OFF, SNOOZED, EXPIRED, '', None, 'x'):
            self.assertFalse(W._state_enabled(s), s)
        self.assertTrue(W._is_microsoft('anything', str(MS_ON)))
        self.assertFalse(W._is_microsoft('Bitdefender Firewall', str(ON), 'C:\\Program Files\\Bitdefender\\x.exe'))


class Allow(unittest.TestCase):
    def setUp(self):
        p = patch.object(W, 'supported', return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_a_refused_add_on_a_defender_pc_says_refused(self):
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows([DEFENDER_FW], code=4))
        self.assertEqual((r['result'], r['reason'], r['code']), ('failed', 'refused', 4))
        self.assertEqual(r['status']['thirdParty'], [])

    def test_a_refused_add_with_a_real_third_party_is_still_refused(self):
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows([fw('Norton 360', ON)], code=4))
        self.assertEqual(r['reason'], 'refused')
        self.assertEqual(r['status']['thirdParty'], ['Norton 360'])     # the other firewall's card still shows

    def test_rules_missing_after_a_yes_with_a_third_party_on(self):
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows([fw('Norton 360', ON)], add=False))
        self.assertEqual(r['reason'], 'third_party')
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows([DEFENDER_FW, fw('McAfee Firewall', ON, found='False')], add=False))
        self.assertEqual(r['reason'], 'missing')

    def test_defender_pc_adds(self):
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows([DEFENDER_FW]))
        self.assertEqual(r['result'], 'added')


def between(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]


NEW = ('Windows Security Center reports this firewall as on:', 'Windows Security Center reports these firewalls as on:',
       'Don’t have this firewall, or only Windows Security (Microsoft Defender)? Choose This isn’t right, and Save Garage goes on with the Windows Firewall steps.',
       'This isn’t right', 'Going on with Windows Firewall only',
       'You said the other firewall isn’t on this computer, so only Windows Firewall’s steps are shown.',
       'You said the other firewall isn’t on this computer. Windows Firewall already lets Save Garage in on private networks, so start pairing again.',
       'Show the other firewall again')


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    STUBS = r"""
const store = {}; const localStorage = {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; }};
const navigator = {platform: 'Win32', userAgent: ''};
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = id => '', sign = k => '', codeBox = (id, l, t) => '<pre data-no-i18n>' + t + '</pre>';
const problemCard = (p, o) => `<section data-pb="${p.code}"><h3>${esc(p.title)}</h3><p>${o.whyHtml || esc(p.why)}</p>${(p.steps || []).flat().map(s => `<li>${esc(s)}</li>`).join('')}${o.fixHtml || ''}<pre data-no-i18n>${esc(p.raw)}</pre></section>`;
"""

    def node(self, body):
        src = self.STUBS + between(JS, '  const FW = {', '  function showFirewall(') + body
        out = nodescript.run(['node', '-e', src], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_card_names_the_firewall_and_has_a_way_out(self):
        f = {'supported': True, 'checked': True, 'program': PROG, 'missing': ['TCP 1004', 'TCP 1005', 'UDP 1006'], 'blocked': [],
             'thirdParty': ['Trend Micro Firewall'], 'thirdPartyInfo': [{'name': 'Trend Micro Firewall', 'vendor': ''}],
             'thirdPartyIgnored': [{'name': 'McAfee Firewall', 'why': 'missing'}]}
        out = self.node("""
          FW.data = %s;
          const shown = firewallHTML();
          const names = FW.data.thirdParty;
          fwSetNotThird([...new Set([...fwNotThird(), ...names])]);          // what fw-not-third does
          const off = firewallHTML();
          FW.result = 'failed'; FW.reason = 'third_party'; FW.code = 0;
          const failed = firewallHTML();
          fwSetNotThird(fwNotThird().filter(n => !names.includes(n)));       // what fw-yes-third does
          const back = firewallHTML();
          console.log(JSON.stringify([shown, off, failed, back, store]));""" % json.dumps(f))
        shown, off, failed, back, store = out
        # named, outside translation, with the way out, and the left-out ones in the details
        self.assertIn('data-pb="firewall_third_party"', shown)
        self.assertIn('Windows Security Center reports this firewall as on:', shown)
        self.assertIn('<strong data-no-i18n>Trend Micro Firewall</strong>', shown)
        self.assertIn('data-act="fw-not-third"', shown)
        self.assertIn('Left out: McAfee Firewall (missing)', shown)
        self.assertIn('data-act="fw-allow"', shown)
        # "This isn't right": no third-party card, the Windows Firewall steps (the add button) stay, and a way back
        self.assertNotIn('firewall_third_party', off)
        self.assertIn('Going on with Windows Firewall only', off)
        self.assertIn('data-act="fw-allow"', off)
        self.assertIn('data-act="fw-yes-third"', off)
        # a failed add the engine put down to the other firewall shows the Windows steps by hand instead
        self.assertIn('Windows said yes, but the rules still aren’t there.', failed)
        self.assertIn('To add the rules by hand', failed)
        self.assertIn('Exit code: 0', failed)
        self.assertNotIn('Another firewall on this computer is in charge', failed)
        self.assertIn('firewall_third_party', back)
        self.assertEqual(store, {})

    def test_known_vendor_and_plural(self):
        f = {'supported': True, 'checked': True, 'program': PROG, 'missing': [], 'blocked': [],
             'thirdParty': ['Norton 360', 'ESET Security'], 'thirdPartyInfo': [{'name': 'Norton 360', 'vendor': 'norton'}, {'name': 'ESET Security', 'vendor': 'eset'}]}
        out = self.node("""FW.data = %s; const a = firewallHTML(); fwSetNotThird(['Norton 360', 'ESET Security']);
          console.log(JSON.stringify([a, firewallHTML()]));""" % json.dumps(f))
        self.assertIn('Windows Security Center reports these firewalls as on:', out[0])
        self.assertIn('Open Norton, then Settings', out[0])
        self.assertIn('data-act="fw-not-third"', out[0])
        self.assertIn('Windows Firewall already lets Save Garage in on private networks', out[1])

    def test_actions_are_wired(self):
        self.assertIn("a === 'fw-not-third' || a === 'fw-yes-third'", JS)


class Words(unittest.TestCase):
    def test_new_texts_in_app_and_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for t in NEW:
            self.assertIn(t, JS)
            self.assertNotIn('\u2014', t)
            for code, d in LANGS.items():
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('\u2014', d[t], (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', t)), sorted(re.findall(r'\{\d+\}', d[t])), (code, t))


if __name__ == '__main__':
    unittest.main()
