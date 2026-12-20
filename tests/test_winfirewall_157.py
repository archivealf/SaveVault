"""1.57.0: "The firewall rules couldn't be added" stayed after the player said Yes to Windows' prompt, with python.exe also
added by hand, on a Private network, and from a moved folder (Discord case 1580175354507694151). Windows is mocked here:
no PowerShell, netsh or ctypes call reaches a real Windows.

- status() reads PowerShell's JSON as base64 of UTF-8, so a non-English letter in the program path (or in a localized
  rule name) arrives as it is; until 1.57.0 the OEM bytes PowerShell wrote were read as ANSI and no rule matched.
- allow() adds the rules with New-NetFirewallRule in an -EncodedCommand (UTF-16), not netsh with a UTF-8 file that netsh
  read in the ANSI code page.
- The program the rules name is this process's own image (a venv's python.exe is a launcher for another one), in its long
  form; rule paths compare with %VAR%, either slash, any case and . or .. taken out.
- Save Garage's rules for another program path (a moved or older copy) are named, and a failed add says so ('program').
- A third-party firewall in charge, and the card that names what was checked."""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))
import winfirewall as W
from test_winfirewall import inner_of, added_rules, rule

PROG = 'C:\\Users\\José Müller\\Downloads\\SaveGarage\\app\\python\\python.exe'
MOVED = 'C:\\Users\\José Müller\\Desktop\\SaveGarage\\app\\python\\python.exe'


def raw(rules=(), third=None):
    return {'rules': list(rules), 'profiles': [{'alias': 'WLAN', 'category': 'Private'}],
            'firewall': [{'name': n, 'enabled': 'True'} for n in ('Domain', 'Private', 'Public')], 'thirdParty': third,
            'localRules': [{'name': n, 'allow': 'NotConfigured'} for n in ('Domain', 'Private', 'Public')], 'service': 'Running'}


def b64(obj):
    """What PS_STATUS prints now: base64 of the UTF-8 JSON."""
    return base64.b64encode(json.dumps(obj, ensure_ascii=False).encode('utf-8')).decode('ascii') + '\r\n'


class Windows:
    """run= for winfirewall: answers the status PowerShell as base64 (or as given by out=), and the elevated add with
    code, adding what its New-NetFirewallRule lines say when code is 0 and add is on."""
    def __init__(self, rules=(), code=0, add=True, third=None, out=None):
        self.rules, self.code, self.add, self.third, self.out, self.calls = list(rules), code, add, third, out, []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        script = cmd[-1]
        if 'Start-Process' in script:
            if self.code == 0 and self.add:
                self.rules += added_rules(inner_of(script))
            return subprocess.CompletedProcess(cmd, self.code, '', '')
        out = self.out(self.rules) if self.out else b64(raw(self.rules, self.third))
        return subprocess.CompletedProcess(cmd, 0, out, '')


class StatusEncoding(unittest.TestCase):
    def test_status_prints_base64_of_utf8(self):
        self.assertIn('[Text.Encoding]::UTF8.GetBytes', W.PS_STATUS)
        self.assertIn('ToBase64String', W.PS_STATUS)

    def test_a_non_english_path_matches(self):
        win = Windows([rule(W.RULE_TCP, 'TCP', '1004-1005', program=PROG), rule(W.RULE_UDP, 'UDP', '1006', program=PROG)])
        s = W.status(PROG, run=win)
        self.assertEqual((s['checked'], s['missing'], s['elsewhere']), (True, [], []))
        kw = win.calls[0][1]
        self.assertEqual((kw['encoding'], kw['errors']), ('utf-8', 'replace'))

    def test_the_old_mangled_read_is_what_went_wrong(self):
        # what 1.56.0 saw: PowerShell wrote the path in the OEM code page (850), Python read it as ANSI (1252)
        mangled = PROG.encode('cp850').decode('cp1252', errors='replace')
        self.assertNotEqual(mangled, PROG)
        s = W.evaluate(raw([rule('Python', 'Any', 'Any', program=mangled)]), PROG)
        self.assertEqual(s['missing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])
        # the same rule read as base64 matches
        win = Windows([rule('Python', 'Any', 'Any', program=PROG)])
        self.assertEqual(W.status(PROG, run=win)['missing'], [])

    def test_a_localized_rule_name_and_a_warning_line(self):
        rules = [rule('Python-Regel für Ünterhaltung', 'Any', 'Any', program=PROG), rule('Блокировать всё', action='Block', port='9999')]
        win = Windows(rules, out=lambda r: 'WARNUNG: Überprüfung\r\n' + b64(raw(r)))
        s = W.status(PROG, run=win)
        self.assertEqual((s['checked'], s['missing'], s['blocked']), (True, [], []))

    def test_plain_json_and_garbage(self):
        self.assertEqual(W.parse_status(json.dumps(raw())), raw())
        self.assertEqual(W.parse_status(''), {})
        with self.assertRaises(ValueError):
            W.parse_status('not json at all')
        s = W.status(PROG, run=lambda c, **k: subprocess.CompletedProcess(c, 0, '????', ''))
        self.assertEqual(s, {'supported': True, 'checked': False})


class TheAdd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_new_netfirewallrule_in_an_encoded_command(self):
        win = Windows()
        r = W.allow(self.tmp.name, PROG, run=win)
        self.assertEqual(r['result'], 'added')
        script = win.calls[0][0][-1]
        self.assertIn('-EncodedCommand', script)
        self.assertNotIn('netsh', script)
        inner = inner_of(script)
        self.assertIn("$p = '%s';" % PROG, inner)                    # UTF-16 keeps é and ü as they are
        self.assertEqual(sorted(x['program'] for x in win.rules), [PROG, PROG])
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])     # no script file

    def test_an_old_script_file_is_removed(self):
        (Path(self.tmp.name) / 'firewall_rules.txt').write_text('advfirewall', 'utf-8')
        W.allow(self.tmp.name, PROG, run=Windows())
        self.assertFalse((Path(self.tmp.name) / 'firewall_rules.txt').exists())

    def test_a_refused_add(self):
        r = W.allow(self.tmp.name, PROG, run=Windows(code=4))
        self.assertEqual((r['result'], r['reason']), ('failed', 'refused'))
        self.assertNotIn('manual', r)       # GitHub #345: the page shows the steps in clicks, no command


class WhichProgram(unittest.TestCase):
    def test_a_moved_folder_names_the_old_rules(self):
        old = [rule(W.RULE_TCP, 'TCP', '1004-1005', program=MOVED), rule(W.RULE_UDP, 'UDP', '1006', program=MOVED)]
        s = W.evaluate(raw(old), PROG)
        self.assertEqual((s['missing'], s['elsewhere']), (['TCP 1004', 'TCP 1005', 'UDP 1006'], [MOVED]))
        self.assertEqual(s['program'], PROG)
        self.assertEqual(s['needed'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])

    def test_yes_but_the_rules_name_another_program(self):
        # the add said yes, but what Windows lists is for another path (the 1.56.0 netsh file read in ANSI did this)
        old = [rule(W.RULE_TCP, 'TCP', '1004-1005', program=MOVED)]
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows(old, add=False))
        self.assertEqual((r['result'], r['reason']), ('failed', 'program'))
        self.assertEqual(r['status']['elsewhere'], [MOVED])

    def test_python_added_by_hand_for_another_python(self):
        other = 'C:\\Program Files\\Python312\\python.exe'
        s = W.evaluate(raw([rule('python.exe', 'Any', 'Any', program=other), rule('Steam', 'Any', 'Any', program='C:\\Steam\\steam.exe')]), PROG)
        self.assertEqual(s['elsewhere'], [other])                     # Steam isn't Save Garage's
        self.assertEqual(len(s['missing']), 3)

    def test_block_rules_and_any_program_rules_are_not_elsewhere(self):
        s = W.evaluate(raw([rule('Python', 'Any', 'Any', program=MOVED, action='Block'), rule('Any', 'Any', 'Any')]), PROG)
        self.assertEqual(s['elsewhere'], [])

    def test_paths_compare_like_windows(self):
        with patch.dict(os.environ, {'USERPROFILE': 'C:\\Users\\José Müller'}):
            self.assertTrue(W._program_ok('%USERPROFILE%\\Downloads\\SaveGarage\\app\\python\\python.exe', PROG))
        self.assertTrue(W._program_ok('"c:/users/josé müller/downloads/savegarage/app/python/python.exe"', PROG))
        self.assertTrue(W._program_ok('C:\\Users\\José Müller\\Downloads\\SaveGarage\\app\\.\\engine\\..\\python\\\\python.exe', PROG))
        self.assertFalse(W._program_ok(MOVED, PROG))

    def test_short_names_are_made_long(self):
        short = 'C:\\Users\\JOSMLL~1\\Downloads\\SAVEGA~1\\app\\python\\python.exe'

        def long_name(path, buf, size):
            buf.value = PROG if path == short else path
            return len(buf.value)
        k32 = MagicMock()
        k32.GetLongPathNameW.side_effect = long_name
        with patch.object(sys, 'platform', 'win32'), patch('ctypes.windll', MagicMock(kernel32=k32), create=True):
            self.assertTrue(W._program_ok(short, PROG))
            self.assertFalse(W._program_ok(short, MOVED))

    def test_this_program_is_the_image_not_the_launcher(self):
        venv = 'C:\\Users\\x\\sg\\.venv\\Scripts\\python.exe'
        base = 'C:\\Python314\\python.exe'

        def module_name(handle, buf, size):
            buf.value = '\\\\?\\' + base
            return len(buf.value)
        k32 = MagicMock()
        k32.GetModuleFileNameW.side_effect = module_name
        k32.GetLongPathNameW.side_effect = lambda p, b, n: 0
        with patch.object(sys, 'platform', 'win32'), patch.object(sys, 'executable', venv), \
                patch('ctypes.windll', MagicMock(kernel32=k32), create=True), patch.object(W.os.path, 'abspath', lambda p: p):
            self.assertEqual(W.this_program(), base)
        # off Windows (and when ctypes fails) it is sys.executable
        self.assertEqual(W.this_program(), os.path.abspath(sys.executable))


class ThirdParty(unittest.TestCase):
    def test_another_firewall_in_charge(self):
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows(add=False, third=[{'name': 'Norton 360', 'state': '266240'}]))
        self.assertEqual((r['result'], r['reason']), ('failed', 'third_party'))

    def test_rules_added_with_another_firewall_on(self):
        r = W.allow(tempfile.gettempdir(), PROG, run=Windows(third=[{'name': 'Norton 360', 'state': '266240'}]))
        self.assertEqual(r['result'], 'added')
        self.assertEqual(r['status']['thirdParty'], ['Norton 360'])     # the page still shows the other firewall's card


def between(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def node(self, src):
        out = nodescript.run(['node', '-e', src], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_card_says_what_was_checked(self):
        block = ("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\n"
                 + between(self.JS, '  const FW_MANUAL =', '  // adding the rules by hand'))
        out = self.node(block + 'console.log(JSON.stringify([fwCheckedHTML(%s), fwCheckedHTML({program: "x"}), FW_FAIL.program, FW_FAIL.refused]));'
                        % json.dumps({'program': PROG, 'elsewhere': [MOVED]}))
        self.assertIn(PROG, out[0])
        self.assertIn(MOVED, out[0])
        self.assertIn('TCP ports 1004 and 1005 and UDP port 1006 on private networks', out[0])
        self.assertIn('another program path', out[0])
        self.assertNotIn('another program path', out[1])
        self.assertIn('another copy of Save Garage', out[2][0])
        self.assertTrue(out[3][0])

    def test_the_failed_card_uses_it(self):
        fw = between(self.JS, '  function firewallHTML()', '  function showFirewall(')
        self.assertIn('whyHtml: `<span>${esc(why)}</span>${fwCheckedHTML(f)}`', fw)
        self.assertIn('f.elsewhere?.length ? fwCheckedHTML(f)', fw)
        self.assertNotIn('folder:', between(self.JS, '  const FW_FAIL = {', '  function fwCheckedHTML'))


if __name__ == '__main__':
    unittest.main()
