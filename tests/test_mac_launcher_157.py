"""The macOS zip's "Start Save Garage.command" (written by scripts/package_release.sh), run on Linux with stubs.

1.57.0: a player who unzipped the Mac zip to the Desktop saw pip crash at os.getcwd() with "PermissionError: [Errno 1]
Operation not permitted" (macOS privacy, TCC, keeps Terminal out of Desktop, Downloads and Documents), followed by
"Setup failed. Check your internet connection". The launcher now runs Python and pip from the data folder with absolute
paths to the app, checks that it can read its own folder first, and only blames the internet for a network error.
"""
import os
from pathlib import Path
import pty
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BLOCKED = ('macOS is blocking Terminal from reading the folder Save Garage is in (Desktop, Downloads or Documents). '
           'Move the Save Garage folder to your home folder or Applications, or allow Terminal in System Settings, '
           'Privacy & Security, Files and Folders (or Full Disk Access), then start it again.')
INTERNET = 'Setup failed. Check your internet connection and try again.'
PRESS = 'Press any key to close.'

# what pip printed in the report, from a venv whose working directory macOS wouldn't let it read
EPERM_TRACE = '''Traceback (most recent call last):
  File "<frozen runpy>", line 201, in _run_module_as_main
  File "<frozen runpy>", line 87, in _run_code
  File "/Users/x/Library/Application Support/SaveGarage/venv/lib/python3.15/site-packages/pip/__main__.py", line 8, in <module>
    if sys.path[0] in ("", os.getcwd()):
                           ~~~~~~~~~^^
PermissionError: [Errno 1] Operation not permitted'''
OFFLINE = '''WARNING: Retrying (Retry(total=4, connect=None, read=None, redirect=None, status=None)) after connection broken by 'NewConnectionError('<pip._vendor.urllib3.connection.HTTPSConnection object at 0x1>: Failed to establish a new connection: [Errno 8] nodename nor servname provided, or not known')': /simple/cryptography/
ERROR: Could not find a version that satisfies the requirement cryptography<45.0.0,>=41.0.0 (from versions: none)
ERROR: No matching distribution found for cryptography<45.0.0,>=41.0.0'''
# pip without its retry warnings (PIP_RETRIES=0): the index gave nothing, which is how pip says it couldn't reach it
NO_INDEX = '''ERROR: Could not find a version that satisfies the requirement cryptography<45.0.0,>=41.0.0 (from versions: none)
ERROR: No matching distribution found for cryptography<45.0.0,>=41.0.0'''
OTHER = '''ERROR: Could not install packages due to an OSError: [Errno 28] No space left on device
'''

# the Python found on PATH: "-c" checks pass, "-m venv DIR" makes a venv whose python is VENV_PY
SYS_PY = r'''#!/bin/bash
echo "sys $(pwd) $*" >> "$STUB_LOG"
if [ "$1" = -m ] && [ "$2" = venv ]; then
  [ "$STUB_VENV" = fail ] && { echo "Error: [Errno 28] No space left on device: '$3'" >&2; exit 1; }
  /bin/mkdir -p "$3/bin" && /bin/cp "$STUB_DIR/venv_python" "$3/bin/python" && /bin/chmod +x "$3/bin/python"
fi
exit 0
'''
# the venv's python: imports pass once "pip" installed them, pip does what STUB_PIP says, the app records how it started
VENV_PY = r'''#!/bin/bash
echo "venv $(pwd) $*" >> "$STUB_LOG"
here="$(/usr/bin/dirname "$0")"
if [ "$1" = -c ]; then
  case "$2" in
    *psutil*) [ -f "$here/../psutil" ] && [ -f "$here/../cryptography" ];;
    *) [ -f "$here/../cryptography" ];;
  esac
  exit
fi
if [ "$1" = -m ] && [ "$2" = pip ]; then
  case "$STUB_PIP" in
    ok) /usr/bin/touch "$here/../psutil" "$here/../cryptography"; exit 0;;
    *) /bin/cat "$STUB_DIR/pip_$STUB_PIP.txt" >&2; exit 1;;
  esac
fi
echo "app $(pwd) $*" >> "$STUB_LOG"
exit 0
'''
# cat and ls as macOS answers them in a folder Terminal may not read (TCC), or a plain permission problem
READ_STUB = r'''#!/bin/bash
for a in "$@"; do
  case "$a" in
    "$STUB_APP"*)
      case "$STUB_READ" in
        tcc) echo "%(tool)s: $a: Operation not permitted" >&2; exit 1;;
        denied) echo "%(tool)s: $a: Permission denied" >&2; exit 1;;
      esac;;
  esac
done
exec %(real)s "$@"
'''


def launcher_source():
    script = (ROOT / 'scripts' / 'package_release.sh').read_text('utf-8')
    m = re.search(r"cat > \"\$MAC/Start Save Garage\.command\" <<'SH'\n(.*?)\nSH\n", script, re.S)
    assert m, 'the macOS launcher heredoc is not in package_release.sh'
    return m.group(1) + '\n'


class MacLauncherTests(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix='sg-maclaunch-'))
        self.addCleanup(shutil.rmtree, self.td, True)
        self.home = self.td / 'home'
        self.here = self.home / 'Desktop' / 'SaveGarage'
        self.app = self.here / 'app'
        (self.app / 'engine').mkdir(parents=True)
        (self.app / 'engine' / 'main.py').write_text('print("hi")\n', encoding='utf-8')
        (self.app / 'requirements.txt').write_text('cryptography>=41.0.0,<45.0.0\npsutil>=7.0.0,<8.0.0\n', encoding='utf-8')
        self.launcher = self.here / 'Start Save Garage.command'
        self.launcher.write_text(launcher_source(), encoding='utf-8')
        self.launcher.chmod(0o755)
        self.support = self.home / 'Library' / 'Application Support' / 'SaveGarage'
        self.venv = self.support / 'venv'

        self.stubs = self.td / 'stubs'
        self.bin = self.td / 'bin'                 # PATH holds only this: no real python can be found
        self.bin.mkdir()
        self.stubs.mkdir()
        for tool in ('mkdir', 'rm', 'mv', 'grep', 'sed', 'tail', 'dirname'):
            real = shutil.which(tool)
            self.assertIsNotNone(real, tool)
            (self.bin / tool).symlink_to(real)
        for tool in ('ls', 'cat'):
            (self.bin / tool).write_text(READ_STUB % {'tool': tool, 'real': shutil.which(tool)}, encoding='utf-8')
            (self.bin / tool).chmod(0o755)
        (self.bin / 'python3').write_text(SYS_PY, encoding='utf-8')
        (self.bin / 'python3').chmod(0o755)
        (self.stubs / 'venv_python').write_text(VENV_PY, encoding='utf-8')
        for name, text in (('network', OFFLINE), ('noindex', NO_INDEX), ('eperm', EPERM_TRACE), ('other', OTHER)):
            (self.stubs / ('pip_%s.txt' % name)).write_text(text + '\n', encoding='utf-8')
        self.log = self.td / 'calls.log'

    def run_launcher(self, pip='ok', read='', venv='', cwd=None, argv0=None):
        env = {'HOME': str(self.home), 'PATH': str(self.bin), 'STUB_LOG': str(self.log), 'STUB_DIR': str(self.stubs),
               'STUB_PIP': pip, 'STUB_READ': read, 'STUB_VENV': venv, 'STUB_APP': str(self.app)}
        # stdin is a terminal, as in Terminal: bash shows read's "Press any key" prompt only then. A key is waiting.
        master, slave = pty.openpty()
        try:
            os.write(master, b'x')
            r = subprocess.run(['/bin/bash', argv0 or str(self.launcher)], cwd=str(cwd or self.td), env=env,
                               stdin=slave, capture_output=True, text=True, timeout=60)
        finally:
            os.close(slave)
            os.close(master)
        calls = self.log.read_text('utf-8').splitlines() if self.log.exists() else []
        return r, r.stdout + r.stderr, calls

    def installed_venv(self, psutil=False):
        (self.venv / 'bin').mkdir(parents=True)
        shutil.copy(self.stubs / 'venv_python', self.venv / 'bin' / 'python')
        (self.venv / 'bin' / 'python').chmod(0o755)
        (self.venv / 'cryptography').touch()
        if psutil:
            (self.venv / 'psutil').touch()

    def test_setup_and_start_run_from_the_data_folder_with_absolute_paths(self):
        r, out, calls = self.run_launcher()
        self.assertEqual(r.returncode, 0, out)
        sup = str(self.support)
        pip = [c for c in calls if ' -m pip ' in c]
        self.assertEqual(pip, ['venv %s -m pip install -q -r %s' % (sup, self.app / 'requirements.txt')])
        self.assertIn('sys %s -m venv %s' % (sup, self.venv), calls)
        self.assertEqual([c for c in calls if c.startswith('app ')], ['app %s %s --open' % (sup, self.app / 'engine' / 'main.py')])
        self.assertTrue(all(c.split(' ', 1)[1].startswith(sup + ' ') for c in calls), calls)   # never in the unzipped folder
        self.assertIn('Save Garage is running', out)
        self.assertNotIn(PRESS, out)

    def test_started_from_inside_its_folder_by_a_relative_path(self):
        r, out, calls = self.run_launcher(cwd=self.here, argv0='./Start Save Garage.command')
        self.assertEqual(r.returncode, 0, out)
        self.assertTrue(all(c.split(' ', 1)[1].startswith('%s ' % self.support) for c in calls), calls)
        self.assertIn('app %s %s/./app/engine/main.py --open' % (self.support, self.here), calls)

    def test_pip_permission_error_says_macos_is_blocking_not_the_internet(self):
        r, out, calls = self.run_launcher(pip='eperm')
        self.assertEqual(r.returncode, 1)
        self.assertIn(BLOCKED, out)
        self.assertNotIn('internet', out)
        self.assertIn(PRESS, out)
        self.assertFalse([c for c in calls if c.startswith('app ')])

    def test_network_error_says_check_your_internet(self):
        r, out, calls = self.run_launcher(pip='network')
        self.assertEqual(r.returncode, 1)
        self.assertIn(INTERNET, out)
        self.assertNotIn(BLOCKED, out)
        self.assertIn(PRESS, out)
        self.assertFalse(self.venv.exists())          # a first setup that failed starts over next time

    def test_empty_index_without_retry_warnings_says_check_your_internet(self):
        r, out, _ = self.run_launcher(pip='noindex')
        self.assertEqual(r.returncode, 1)
        self.assertIn(INTERNET, out)
        self.assertIn(PRESS, out)

    def test_other_error_shows_its_last_error_line(self):
        r, out, _ = self.run_launcher(pip='other')
        self.assertEqual(r.returncode, 1)
        self.assertIn('Setup failed: ERROR: Could not install packages due to an OSError: [Errno 28] No space left on device', out)
        self.assertNotIn('internet', out)
        self.assertIn(PRESS, out)

    def test_venv_failure_is_not_blamed_on_the_internet(self):
        r, out, _ = self.run_launcher(venv='fail')
        self.assertEqual(r.returncode, 1)
        self.assertIn('Setup failed: Error: [Errno 28] No space left on device', out)
        self.assertNotIn('internet', out)
        self.assertIn(PRESS, out)

    def test_unreadable_folder_tcc_stops_before_python_with_the_clear_message(self):
        r, out, calls = self.run_launcher(read='tcc')
        self.assertEqual(r.returncode, 1)
        self.assertIn(BLOCKED, out)
        self.assertNotIn('internet', out)
        self.assertIn(PRESS, out)
        self.assertEqual(calls, [])                   # neither Python nor pip ran

    def test_unreadable_folder_other_reason_says_to_unzip_again(self):
        r, out, calls = self.run_launcher(read='denied')
        self.assertEqual(r.returncode, 1)
        self.assertIn('Permission denied', out)
        self.assertIn("Save Garage can't read its files in %s. Unzip the download again" % self.app, out)
        self.assertNotIn(BLOCKED, out)
        self.assertIn(PRESS, out)
        self.assertEqual(calls, [])

    def test_existing_setup_missing_psutil_offline_still_starts(self):
        self.installed_venv()
        r, out, calls = self.run_launcher(pip='network')
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("couldn't add a package it needs (check your internet connection). It starts anyway", out)
        self.assertTrue([c for c in calls if c.startswith('app ')])
        self.assertTrue(self.venv.exists())

    def test_existing_setup_missing_psutil_other_error_names_it(self):
        self.installed_venv()
        r, out, _ = self.run_launcher(pip='other')
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("couldn't add a package it needs (ERROR: Could not install packages due to an OSError", out)
        self.assertNotIn('internet', out)

    def test_existing_setup_permission_error_stops_with_the_clear_message(self):
        self.installed_venv()
        r, out, calls = self.run_launcher(pip='eperm')
        self.assertEqual(r.returncode, 1)
        self.assertIn(BLOCKED, out)
        self.assertTrue(self.venv.exists())          # the working setup is kept
        self.assertFalse([c for c in calls if c.startswith('app ')])

    def test_ready_setup_starts_without_pip(self):
        self.installed_venv(psutil=True)
        r, out, calls = self.run_launcher()
        self.assertEqual(r.returncode, 0, out)
        self.assertFalse([c for c in calls if ' -m pip ' in c])
        self.assertIn('app %s %s --open' % (self.support, self.app / 'engine' / 'main.py'), calls)

    def test_python_315_is_looked_for(self):
        src = launcher_source()
        self.assertRegex(src, r'for c in python3\.15 python3\.14 ')

    def test_launcher_has_no_relative_app_paths(self):
        src = launcher_source()
        self.assertNotRegex(src, r'(?<![/"])engine/main\.py')
        self.assertNotRegex(src, r'-r requirements\.txt')
        self.assertNotIn('\u2014', src)                # no em dashes in what players read


if __name__ == '__main__':
    unittest.main()
