"""1.60.0, GitHub #376 (Windows, 1.59.5, Xbox) and #375.

#376: Save Garage said "The Xbox app is missing" (xbox_app_missing) whenever the helper it starts inside the Xbox app
didn't start, with the Xbox app installed and signed in, and threw away what the launcher said (Windows had shown an
access error naming PowerShell: something blocked it). Now:
- xbox_app_missing only when Windows says the Xbox app isn't installed for this Windows user (GetPackagesByPackageFamily);
- any other failed start is xbox_helper_failed, with its own card (security software or a policy, what to try), and the
  launcher's own words, scrubbed of the user's name and folders, in Show details;
- Windows refusing to start PowerShell at all (PermissionError) is xbox_helper_failed too, never an internal error, and
  no Xbox screen shows the Linux steps for the PS5 connection for a PermissionError.
#375: the Done card says the percentage in the game's save list is the game's own title, updated only when it saves.

Fakes only: never starts PowerShell or contacts Xbox."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import test_problem_cards as PC                           # noqa: E402
import test_xbox_errors as XE                             # noqa: E402
from xbox_cloud import errors, native_bridge as nb        # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
XB = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
PS1 = (ROOT / 'engine' / 'xbox_cloud' / 'windows' / 'launch_xbox_app_broker.ps1').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

STDERR = (b"Invoke-CommandInDesktopPackage : Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\r\n"
          b"At C:\\Users\\Jane Doe\\AppData\\Local\\SaveGarage\\engine\\xbox_cloud\\windows\\launch_xbox_app_broker.ps1:12 char:5\r\n"
          b"+     Invoke-CommandInDesktopPackage -PackageFamilyName 'Microsoft.GamingAp ...\r\n"
          b"+     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\r\n"
          b"    + CategoryInfo          : NotSpecified: (:) [Invoke-CommandInDesktopPackage], UnauthorizedAccessException\r\n"
          b"    + FullyQualifiedErrorId : System.UnauthorizedAccessException,Microsoft.Windows.Appx.PackageManager.Commands.InvokeCommandInDesktopPackageCommand\r\n")
PCT_NOTE = ('The percentage in a save’s title in the game’s save list, such as (71%), comes from the game. It changes only '
            'when the game saves again, so check your progress in the pause menu after you load.')


def launch(machine='AMD64', installed=True, returncode=1, stderr=b'', record=None, plain_error=None, arm=None):
    """NativeBroker whose launcher fails: (CodedError, leftover session folders). record: what the launcher wrote into the
    state file; plain_error: what subprocess.run raises (Windows refusing to start PowerShell)."""
    seen = {}

    def command(script, metadata, ready, pipe):
        seen['ready'] = Path(ready)
        return ['x']

    def run(*a, **k):
        if plain_error:
            raise plain_error
        if record is not None:
            seen['ready'].write_text(json.dumps(record), encoding='utf-8')
        return SimpleNamespace(returncode=returncode, stdout=b'', stderr=stderr)

    def run_arm(*a):
        if isinstance(arm, BaseException):
            raise arm
        return SimpleNamespace(returncode=returncode)

    with tempfile.TemporaryDirectory() as d:
        scripts = Path(d) / 'scripts'
        scripts.mkdir()
        (scripts / 'launch_xbox_app_broker.ps1').write_text('')
        with patch.object(nb, 'os', SimpleNamespace(name='nt', environ={'USERNAME': 'Jane Doe'})), \
             patch.object(nb, 'native_machine_info', lambda: (machine, 'registry')), \
             patch.object(nb, 'native_machine', lambda: machine), \
             patch.object(nb, 'xbox_app_installed', lambda: installed), \
             patch.object(nb, 'broker_command', command), \
             patch.object(nb, 'run_as_arm64', run_arm), \
             patch.object(nb.subprocess, 'run', run):
            try:
                nb.NativeBroker(data_dir=Path(d) / 'data', scripts_dir=scripts)
            except errors.CodedError as e:
                return e, list((Path(d) / 'data' / 'broker').iterdir())
    raise AssertionError('the broker started')


class Engine(unittest.TestCase):
    def test_installed_app_is_never_called_missing(self):
        e, left = launch(installed=True, stderr=STDERR)
        self.assertEqual(e.code, 'xbox_helper_failed')
        self.assertIn('Xbox app installed: yes', e.detail)
        self.assertIn('Access is denied', e.detail)                    # the launcher's own words, for Show details
        self.assertIn('error id System.UnauthorizedAccessException', e.detail)
        self.assertIn('PC AMD64 via registry; plain start', e.detail)
        self.assertNotIn('Jane', e.detail)                             # never the user's name or folders
        self.assertNotIn('char:', e.detail)                            # nor PowerShell's position lines
        self.assertEqual(left, [])
        self.assertLess(e.detail.index('Access is denied'), 200)       # early: the job's error keeps 300 characters

    def test_missing_only_when_windows_says_so(self):
        self.assertEqual(launch(installed=False)[0].code, 'xbox_app_missing')
        self.assertIn('Xbox app installed: no', launch(installed=False)[0].detail)
        e = launch(installed=None)[0]                                  # Windows wouldn't say: not "missing"
        self.assertEqual(e.code, 'xbox_helper_failed')
        self.assertIn('Xbox app installed: unknown', e.detail)

    def test_the_launchers_record_comes_first(self):
        record = {'launcherError': 'Access is denied to C:\\Users\\Jane Doe\\AppData\\Local\\SaveGarage', 'errorType':
                  'System.UnauthorizedAccessException', 'hresult': '0x80070005', 'errorId': 'System.UnauthorizedAccessException'}
        e = launch(record=record, stderr=b'something else')[0]
        self.assertIn('Access is denied to C:\\Users\\<user>\\AppData', e.detail)
        self.assertIn('0x80070005', e.detail)
        self.assertNotIn('something else', e.detail)
        self.assertNotIn('Jane', e.detail)

    def test_a_long_windows_message_keeps_the_error_code(self):
        # GitHub #376: Show details stopped at "Additional detail: T..." and the HRESULT was cut off the end
        msg = 'Deployment failed with HRESULT. Additional detail: ' + 'The package could not be registered. ' * 12
        record = {'launcherError': msg, 'hresult': '0x80073CF6', 'errorId': 'DeploymentError'}
        e = launch(record=record)[0]
        self.assertIn('[0x80073CF6, DeploymentError] Deployment failed', e.detail)
        self.assertIn('Additional detail: The package', e.detail)

    def test_windows_refusing_powershell_is_the_helper(self):
        e = launch(plain_error=PermissionError(13, 'Access is denied'))[0]
        self.assertEqual(e.code, 'xbox_helper_failed')                 # never internal, never a PermissionError
        self.assertIn('Windows did not start the Xbox app helper (PermissionError, errno 13)', e.detail)
        self.assertIn('Access is denied', e.detail)
        self.assertNotIn('PermissionError(', e.detail)
        # on an ARM PC too: a blocked start is not the processor
        e = launch('ARM64', arm=OSError(22, 'refused'), plain_error=PermissionError(13, 'Access is denied'))[0]
        self.assertEqual(e.code, 'xbox_helper_failed')
        self.assertEqual(launch(installed=False, plain_error=PermissionError(13, 'Access is denied'))[0].code, 'xbox_app_missing')

    def test_arm_keeps_its_own_card_for_a_failed_launcher(self):
        e = launch('ARM64', installed=True, arm=None)[0]
        self.assertEqual(e.code, 'xbox_windows_arm')
        self.assertIn('xbox_helper_failed', e.detail)

    def test_not_retried(self):
        self.assertNotIn('xbox_helper_failed', nb.RETRY_START)     # the person has to act

    def test_scrub(self):
        with patch.dict(os.environ, {'USERNAME': 'JohnSmith', 'USERPROFILE': 'C:\\Users\\JohnSmith'}):
            got = nb.scrub_helper(STDERR.decode() + ' C:\\Users\\JohnSmith\\x johnsmith ' + 'A' * 60 + ' https://example.test/a?b=c')
        for gone in ('JohnSmith', 'johnsmith', 'Jane', 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', 'example.test', '~~~', '\n'):
            self.assertNotIn(gone, got)
        self.assertLessEqual(len(nb.scrub_helper('x ' * 500)), nb.HELPER_TEXT)
        clixml = '#< CLIXML\r\n<Objs Version="1.1.0.1"><S S="Error">Access is denied._x000D__x000A_</S></Objs>'
        self.assertEqual(nb.scrub_helper(clixml), 'Access is denied.')
        self.assertEqual(nb.decode_output(b''), '')
        self.assertEqual(nb.decode_output('caf\u00e9'.encode('utf-8')), 'caf\u00e9')

    def test_installed_check_off_windows(self):
        with patch.object(nb, 'os', SimpleNamespace(name='posix', environ={})):
            self.assertIsNone(nb.xbox_app_installed())
        self.assertEqual(nb.XBOX_APP_FAMILY, 'Microsoft.GamingApp_8wekyb3d8bbwe')

    def test_the_launcher_writes_what_it_caught(self):
        self.assertIn('launcherError = [string]$_.Exception.Message', PS1)
        self.assertIn('[IO.File]::WriteAllText($Output', PS1)
        catch = PS1[PS1.index('} catch {'):]
        self.assertIn('    throw\n', catch)                         # still fails: Save Garage reads the record then

    def test_the_controller_keeps_the_code(self):
        self.assertEqual(errors.classify(errors.CodedError('xbox_helper_failed', 'x')), ('xbox_helper_failed', 'x'))


@unittest.skipUnless(PC.shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    def cards(self):
        return PC.node("""const d = 'The Xbox app helper did not start (exit 1); Xbox app installed: yes: Access is denied.';
          console.log(JSON.stringify([
            problemOf({code: 'xbox_helper_failed', detail: d}, {kind: 'xbox', os: 'win'}),
            problemOf({code: 'xbox_helper_failed', detail: d, log: [{m: 'Save Garage as administrator: yes'}]}, {kind: 'xbox', os: 'win'}),
            problemOf({code: 'xbox_app_missing', detail: 'Xbox app installed: no'}, {kind: 'xbox', os: 'win'}),
            problemOf({code: 'internal', detail: "PermissionError(13, 'Access is denied')"}, {kind: 'xbox', os: 'win'}),
            problemOf({code: 'xbox_helper_failed', detail: "PermissionError(13, 'Access is denied')"}, {perm: true}),
            problemOf({code: 'pair_failed', detail: 'PermissionError: [Errno 13] Permission denied'}, {kind: 'pair'})]));""")

    def test_the_helper_card(self):
        helper, admin, missing, internal, named, pair = self.cards()
        self.assertEqual(helper['title'], 'Save Garage’s helper couldn’t start in the Xbox app')
        self.assertIn('The Xbox app is installed', helper['why'])
        for words in ('antivirus', 'Controlled Folder Access', 'PowerShell'):
            self.assertIn(words, helper['why'])
        steps = json.dumps(helper['steps'], ensure_ascii=False)
        for words in ('antivirus', 'Controlled Folder Access', 'Run as administrator', 'work or school PC'):
            self.assertIn(words, steps)
        self.assertIn('Access is denied.', helper['raw'])             # the helper's own words under Show details
        self.assertNotIn('Run as administrator', json.dumps(admin['steps']))   # already runs that way
        self.assertEqual(missing['title'], 'The Xbox app is missing')
        self.assertIn('isn’t installed', missing['why'])

    def test_no_linux_or_ps5_steps_on_an_xbox_screen(self):
        _, _, _, internal, named, pair = self.cards()
        for p in (internal, named):
            self.assertNotEqual(p['key'], 'permission')
            text = json.dumps(p, ensure_ascii=False)
            for words in ('sysctl', 'Linux', 'PS5'):
                self.assertNotIn(words, text)
        self.assertEqual(named['key'], 'xbox_helper_failed')
        self.assertEqual(pair['key'], 'permission')                    # the PS5 pairing card is as it was

    def test_never_asks_to_paste_powershell(self):
        block = JS[JS.index('    xbox_helper_failed: {'):JS.index('    xbox_gaming_services: {')]
        message = XE.ui_errors()['xbox_helper_failed']
        for text in (block, message):
            self.assertNotRegex(text, r'(?i)paste|run this command|Set-ExecutionPolicy|powershell\.exe')
            self.assertNotIn('\u2014', text)


class Texts(unittest.TestCase):
    def test_messages(self):
        table = XE.ui_errors()
        self.assertIn('installed', table['xbox_helper_failed'])
        self.assertIn('isn’t installed', table['xbox_app_missing'])
        self.assertNotIn('couldn’t start inside the Xbox app', table['xbox_app_missing'])

    def test_every_new_text_in_every_language(self):
        block = JS[JS.index('    xbox_app_missing: {'):JS.index('    xbox_gaming_services: {')]
        keys = {k for k in re.findall(r"'([^']+)'", block) if ' ' in k}
        table = XE.ui_errors()
        keys |= {table['xbox_helper_failed'], table['xbox_app_missing'], PCT_NOTE.replace('(71%)', '({0})')}
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in keys:
                self.assertTrue(d.get(k), (code, k[:60]))
                self.assertNotIn('\u2014', d[k])
                self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', d[k]), (code, k[:60]))


class Percentage(unittest.TestCase):
    """#375: the game's save list shows a percentage in a save's title that Save Garage never rewrites."""
    def test_on_the_done_cards(self):
        self.assertIn("const PCT_NOTE = '%s';" % PCT_NOTE, JS)
        self.assertIn("const PCT_NOTE = '%s';" % PCT_NOTE, XB)
        guide = JS[JS.index('  function loadGuide(st) {'):JS.index('  // turning IPv6 on')]
        self.assertIn('${PCT_NOTE}', guide)
        sent = XB[XB.index("t?.status==='verified'"):XB.index("t?.status==='error'")]
        self.assertIn('${esc(PCT_NOTE)}', sent)
        self.assertNotIn('\u2014', PCT_NOTE)


if __name__ == '__main__':
    unittest.main()
