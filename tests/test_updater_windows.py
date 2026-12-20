"""Regression tests for Windows updater bugs: port_free() loopback timeout,
relay.token in build.json, staged_info() shellMin checks, and file-lock retries."""
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import bootstrap
import updater


class QuietHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class PortFreeTests(unittest.TestCase):
    def test_unused_loopback_port_is_free(self):
        port = _free_port()
        t0 = time.monotonic()
        self.assertTrue(bootstrap.port_free('127.0.0.1', port))
        # On Windows the old 1.5 s connect() timed out and returned False.
        self.assertLess(time.monotonic() - t0, 1.4)

    def test_listening_loopback_server_is_not_free(self):
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            self.assertFalse(bootstrap.port_free('127.0.0.1', port))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertTrue(bootstrap.port_free('127.0.0.1', port))

    def test_listening_wildcard_server_is_not_free(self):
        srv = http.server.ThreadingHTTPServer(('0.0.0.0', 0), QuietHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            self.assertFalse(bootstrap.port_free('127.0.0.1', port))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertTrue(bootstrap.port_free('127.0.0.1', port))

    def test_trial_reports_crash_instead_of_busy_on_free_port(self):
        port = _free_port()
        with mock.patch.dict(os.environ, {'SAVEGARAGE_HOST': '127.0.0.1', 'SAVEGARAGE_PORT': str(port)}):
            child, why = bootstrap.trial([sys.executable, '-c', 'import sys; sys.exit(1)'], '1.0.1', timeout=10)
        self.assertIsNone(child)
        self.assertEqual(why, 'it exited with code 1')


class StagedShellMinTests(unittest.TestCase):
    def _write_staged(self, upd, build):
        st_dir = upd / 'staged'
        st_dir.mkdir(parents=True, exist_ok=True)
        (st_dir / 'staged.json').write_text(json.dumps({
            'version': build['version'],
            'flavour': 'windows',
            'asset': 'SaveGarage-%s-windows-x64.zip' % build['version'],
            'sha256': '0' * 64,
            'build': build,
            'files': {'SaveGarage/app/engine/app.py': 'a' * 64},
            'staged': int(time.time()),
            'attempts': 0,
        }), encoding='utf-8')

    def test_desktop_shell_rejects_staged_update_with_higher_shell_min(self):
        with tempfile.TemporaryDirectory() as td:
            inst = Path(td) / 'SaveGarage'
            app_dir = inst / 'app'
            app_dir.mkdir(parents=True)
            (inst / 'Save Garage.exe').write_bytes(b'MZ')
            upd = Path(td) / 'update'
            old_build = {'flavour': 'windows', 'version': '1.37.2', 'runtime': 'rt1',
                         'files': ['engine'], 'top': ['Start Save Garage.bat']}
            layout = updater.Layout(app_dir, mode='install', why=None, flavour='windows',
                                    install=inst, build=old_build, desktop=True)

            # Staged build requiring a newer desktop shell must be ignored
            new_build = dict(old_build, version='1.38.1', shellMin='0.2.0')
            self._write_staged(upd, new_build)
            with mock.patch.dict(os.environ, {'SAVEGARAGE_SHELL': 'windows/0.1.0'}):
                self.assertIsNone(updater.staged_info(upd, layout))
            with mock.patch.dict(os.environ, {'SAVEGARAGE_SHELL': 'windows/0.2.0'}):
                st = updater.staged_info(upd, layout)
                self.assertIsNotNone(st)
                self.assertEqual(st['version'], '1.38.1')

            # Portable zip install (not a shell install) is unaffected by shellMin
            (inst / 'Save Garage.exe').unlink()
            (inst / 'Start Save Garage.bat').write_text('@echo off\r\n', encoding='utf-8')
            with mock.patch.dict(os.environ, {'SAVEGARAGE_SHELL': 'windows/0.1.0'}):
                st = updater.staged_info(upd, layout)
                self.assertIsNotNone(st)
                self.assertEqual(st['version'], '1.38.1')


@unittest.skipUnless(os.name == 'nt', 'exercises Windows os.replace/path retry behaviour; runs on Windows only')
class WindowsRetryTests(unittest.TestCase):
    def test_write_json_retries_transient_permission_error(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'state.json'
            real_replace = os.replace
            calls = {'n': 0}

            def flaky_replace(src, dst):
                calls['n'] += 1
                if calls['n'] < 3:
                    raise PermissionError(13, 'locked by AV')
                return real_replace(src, dst)

            with mock.patch.object(updater.os, 'name', 'nt'), \
                 mock.patch.object(updater.os, 'replace', side_effect=flaky_replace), \
                 mock.patch.object(updater.time, 'sleep'):
                updater.write_json(target, {'ok': True})

            self.assertEqual(calls['n'], 3)
            self.assertEqual(json.loads(target.read_text('utf-8')), {'ok': True})
            self.assertEqual(list(Path(td).glob('*.tmp')), [])

    def test_write_json_cleans_up_tmp_on_permanent_error(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'state.json'
            with mock.patch.object(updater.os, 'name', 'nt'), \
                 mock.patch.object(updater.os, 'replace', side_effect=PermissionError(13, 'locked')), \
                 mock.patch.object(updater.time, 'sleep'):
                with self.assertRaises(PermissionError):
                    updater.write_json(target, {'ok': True})
            self.assertFalse(target.exists())
            self.assertEqual(list(Path(td).glob('*.tmp')), [])

    def test_stage_restores_previous_staged_dir_when_rename_fails(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            inst = td / 'SaveGarage'
            app_dir = inst / 'app'
            app_dir.mkdir(parents=True)
            (inst / 'Save Garage.exe').write_bytes(b'MZ')
            upd = td / 'update'
            prev_staged = upd / 'staged'
            prev_staged.mkdir(parents=True)
            (prev_staged / 'marker.txt').write_text('keep-me', encoding='utf-8')

            old_build = {'flavour': 'windows', 'version': '1.37.2', 'runtime': 'rt1',
                         'files': ['engine'], 'top': ['Start Save Garage.bat']}
            new_build = dict(old_build, version='1.38.2')
            layout = updater.Layout(app_dir, mode='install', why=None, flavour='windows',
                                    install=inst, build=old_build, desktop=True)
            asset = 'SaveGarage-1.38.2-windows-x64.zip'
            rel = {'version': '1.38.2', 'assets': {updater.SUMS: 10, updater.SIG: 64, asset: 12}}
            asset_bytes = b'fake-zip-data'
            asset_sha = __import__('hashlib').sha256(asset_bytes).hexdigest()

            class FakeFetch:
                def get(self, url, limit, timeout, accept='*/*', sink=None, progress=None, stop=None):
                    if sink is not None:
                        sink(asset_bytes)
                        return b''
                    return b'x' * 64

            real_rename = os.rename

            def fail_tree_rename(src, dst):
                if Path(src).name == 'tree':
                    raise PermissionError(13, 'held by AV')
                return real_rename(src, dst)

            with mock.patch.object(updater, 'verified_sums', return_value={asset: asset_sha}), \
                 mock.patch.object(updater, 'unpack', return_value=({'SaveGarage/app/engine/app.py': 'a' * 64}, {})), \
                 mock.patch.object(updater, 'check_package', return_value=new_build), \
                 mock.patch.object(updater.os, 'name', 'nt'), \
                 mock.patch.object(updater.os, 'rename', side_effect=fail_tree_rename), \
                 mock.patch.object(updater.time, 'sleep'):
                with self.assertRaises(PermissionError):
                    updater.stage(FakeFetch(), updater.Source(), layout, rel, upd)

            # Previous staged directory must still be intact after the failed swap.
            self.assertEqual((prev_staged / 'marker.txt').read_text('utf-8'), 'keep-me')


class PackageBuildJsonTests(unittest.TestCase):
    def _run_build_json(self, app_dir, with_token):
        script = (ROOT / 'scripts' / 'package_release.sh').read_text('utf-8')
        m = re.search(r"build_json\(\).*?<<'PY'\n(.*?)\nPY\n\}", script, re.S)
        self.assertIsNotNone(m, 'build_json python block not found in package_release.sh')
        py_code = m.group(1)

        (app_dir / 'requirements.txt').write_text('cryptography\n', encoding='utf-8')
        if with_token:
            (app_dir / 'relay.token').write_text('a' * 64 + '\n', encoding='utf-8')
        build_path = app_dir / 'build.json'
        env = dict(os.environ, VERSION='1.38.2',
                   APP_LIST='engine vendor ui docs LICENSE NOTICE CREDITS.md README.md requirements.txt')
        r = subprocess.run(
            [sys.executable, '-c', py_code, str(build_path), 'macos',
             str(app_dir / 'requirements.txt'), 'Start Save Garage.command', 'README.txt'],
            env=env, capture_output=True, text=True, check=True,
        )
        self.assertEqual(r.returncode, 0)
        return json.loads(build_path.read_text('utf-8'))

    def test_build_json_includes_relay_token_only_when_present(self):
        with tempfile.TemporaryDirectory() as td:
            with_tok = Path(td) / 'official' / 'app'
            with_tok.mkdir(parents=True)
            b1 = self._run_build_json(with_tok, with_token=True)
            self.assertIn('relay.token', b1['files'])
            self.assertTrue(updater._names(b1['files']))

            without_tok = Path(td) / 'source' / 'app'
            without_tok.mkdir(parents=True)
            b2 = self._run_build_json(without_tok, with_token=False)
            self.assertNotIn('relay.token', b2['files'])
            self.assertTrue(updater._names(b2['files']))


class BootstrapEndToEndTests(unittest.TestCase):
    def _make_fake_install(self, td, port):
        inst = td / 'SaveGarage'
        app_dir = inst / 'app'
        eng_dir = app_dir / 'engine'
        (app_dir / 'python').mkdir(parents=True)
        eng_dir.mkdir(parents=True)
        (inst / 'Save Garage.exe').write_bytes(b'MZ')

        for fn in ('bootstrap.py', 'updater.py', 'ed25519.py', 'stdfds.py'):
            shutil.copy2(ROOT / 'engine' / fn, eng_dir / fn)

        main_src = (
            "import os, sys\n"
            "BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n"
            "sys.path.insert(0, os.path.join(BASE, 'engine'))\n"
            "import updater, bootstrap\n"
            "orig_same = updater._same\n"
            "updater._same = lambda a, b: True if str(b).endswith('python.exe') else orig_same(a, b)\n"
            "updater.PLATFORM = 'windows'\n"
            "bootstrap.run(BASE)\n"
            "import app\n"
            "app.main()\n"
        )
        app_tpl = (
            "import http.server, json, os\n"
            "VERSION = {ver!r}\n"
            "class H(http.server.BaseHTTPRequestHandler):\n"
            "    def log_message(self, *a): pass\n"
            "    def do_GET(self):\n"
            "        body = json.dumps({{'version': VERSION}}).encode()\n"
            "        self.send_response(200); self.send_header('Content-Type', 'application/json')\n"
            "        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)\n"
            "def main():\n"
            "    port = int(os.environ['SAVEGARAGE_PORT'])\n"
            "    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), H)\n"
            "    print('SERVING ' + VERSION, flush=True)\n"
            "    srv.serve_forever()\n"
        )
        (eng_dir / 'main.py').write_text(main_src, encoding='utf-8')
        (eng_dir / 'app.py').write_text(app_tpl.format(ver='1.0.0'), encoding='utf-8')
        b1 = {'flavour': 'windows', 'version': '1.0.0', 'runtime': 'rt1',
              'files': ['engine'], 'top': ['Start Save Garage.bat']}
        (app_dir / 'build.json').write_text(json.dumps(b1), encoding='utf-8')

        localapp = td / 'localapp'
        upd_dir = localapp / 'SaveGarage' / 'update'
        st_root = upd_dir / 'staged'
        st_app = st_root / 'SaveGarage' / 'app'
        st_eng = st_app / 'engine'
        st_eng.mkdir(parents=True)
        for fn in ('bootstrap.py', 'updater.py', 'ed25519.py', 'stdfds.py', 'main.py'):
            shutil.copy2(eng_dir / fn, st_eng / fn)
        (st_eng / 'app.py').write_text(app_tpl.format(ver='1.0.1'), encoding='utf-8')
        (st_app / 'relay.token').write_text('b' * 64 + '\n', encoding='utf-8')
        b2 = {'flavour': 'windows', 'version': '1.0.1', 'runtime': 'rt1',
              'files': ['engine', 'relay.token'], 'top': ['Start Save Garage.bat']}
        (st_app / 'build.json').write_text(json.dumps(b2), encoding='utf-8')
        (st_root / 'SaveGarage' / 'Start Save Garage.bat').write_text('@echo off\r\n', encoding='utf-8')

        files = {}
        for p in (st_root / 'SaveGarage').rglob('*'):
            if p.is_file():
                files[p.relative_to(st_root).as_posix()] = updater.hash_file(p)
        (st_root / 'staged.json').write_text(json.dumps({
            'version': '1.0.1', 'flavour': 'windows', 'asset': 'SaveGarage-1.0.1-windows-x64.zip',
            'sha256': '0' * 64, 'build': b2, 'files': files, 'staged': int(time.time()), 'attempts': 0,
        }), encoding='utf-8')

        env = dict(os.environ, LOCALAPPDATA=str(localapp), SAVEGARAGE_DESKTOP='1', SAVEGARAGE_PORT=str(port))
        return app_dir, upd_dir, env

    def test_staged_update_installs_and_copies_relay_token(self):
        with tempfile.TemporaryDirectory() as td:
            port = _free_port()
            app_dir, upd_dir, env = self._make_fake_install(Path(td), port)
            p = subprocess.Popen(
                [sys.executable, str(app_dir / 'engine' / 'main.py')],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            out = []
            try:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    line = p.stdout.readline()
                    if not line:
                        break
                    out.append(line.strip())
                    if 'is installed' in line:
                        break
            finally:
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True)
                else:
                    p.terminate()
                p.wait(10)
                p.stdout.close()
                p.stderr.close()

            self.assertEqual(updater.app_version(app_dir), '1.0.1', '\n'.join(out))
            self.assertTrue((app_dir / 'relay.token').is_file())
            self.assertEqual((app_dir / 'relay.token').read_text('utf-8').strip(), 'b' * 64)
            log_text = (upd_dir / 'update.log').read_text('utf-8')
            self.assertIn('installing 1.0.1 over 1.0.0', log_text)
            self.assertIn('1.0.1 installed over 1.0.0', log_text)

    def test_other_instance_lock_logs_waiting_reason(self):
        with tempfile.TemporaryDirectory() as td:
            port = _free_port()
            app_dir, upd_dir, env = self._make_fake_install(Path(td), port)
            holder_code = (
                "import sys, time\n"
                f"sys.path.insert(0, {str(app_dir / 'engine')!r})\n"
                "import updater\n"
                f"updater.hold_run_lock({str(upd_dir)!r})\n"
                "print('LOCKED', flush=True)\n"
                "time.sleep(30)\n"
            )
            holder = subprocess.Popen(
                [sys.executable, '-c', holder_code],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                self.assertEqual(holder.stdout.readline().strip(), 'LOCKED')
                runner = (
                    "import sys\n"
                    f"sys.path.insert(0, {str(app_dir / 'engine')!r})\n"
                    "import updater, bootstrap\n"
                    "orig_same = updater._same\n"
                    "updater._same = lambda a, b: True if str(b).endswith('python.exe') else orig_same(a, b)\n"
                    "updater.PLATFORM = 'windows'\n"
                    f"bootstrap.run({str(app_dir)!r})\n"
                )
                r = subprocess.run([sys.executable, '-c', runner], env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(updater.app_version(app_dir), '1.0.0')
                log_text = (upd_dir / 'update.log').read_text('utf-8')
                self.assertIn('1.0.1 waiting: another Save Garage is running', log_text)
            finally:
                holder.terminate()
                holder.wait(5)
                holder.stdout.close()
                holder.stderr.close()

    def test_busy_port_logs_waiting_reason(self):
        with tempfile.TemporaryDirectory() as td:
            srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                port = srv.server_address[1]
                app_dir, upd_dir, env = self._make_fake_install(Path(td), port)
                runner = (
                    "import sys\n"
                    f"sys.path.insert(0, {str(app_dir / 'engine')!r})\n"
                    "import updater, bootstrap\n"
                    "orig_same = updater._same\n"
                    "updater._same = lambda a, b: True if str(b).endswith('python.exe') else orig_same(a, b)\n"
                    "updater.PLATFORM = 'windows'\n"
                    f"bootstrap.run({str(app_dir)!r})\n"
                )
                r = subprocess.run([sys.executable, '-c', runner], env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn('installs when no other Save Garage is running', r.stdout)
                self.assertEqual(updater.app_version(app_dir), '1.0.0')
                log_text = (upd_dir / 'update.log').read_text('utf-8')
                self.assertIn('1.0.1 waiting: web UI port is busy', log_text)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == '__main__':
    unittest.main()
