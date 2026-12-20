# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""secapp-160, the security review's fixes: a console's discovery answer never names a folder outside the data folder,
only this server's own page may call the API (Origin with this port), every answer says nosniff and same-origin, a
request body has a length the engine takes, the data folder is the user's own, PowerShell strings hold any quote, and a
GarlicSaves result archive can't unpack without end."""
import email.message
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import garlic
import winfirewall

CONSOLE = {'host': '192.0.2.10', 'name': 'PS5', 'hostId': 'C0151B94DE35', 'firmware': '14230000'}


class ConsoleAnswer(unittest.TestCase):
    def test_a_console(self):
        self.assertEqual(app.console_answer(dict(CONSOLE, type='PS5', address='')), CONSOLE)

    def test_folder_names_refused(self):
        for k, v in (('hostId', '../../../tmp/x'), ('hostId', '/tmp/evil'), ('hostId', 'C:\\Users\\x'), ('hostId', ''),
                     ('hostId', 'C0151B94DE3'), ('hostId', 'C0151B94DE35/..'), ('firmware', '../../x'),
                     ('firmware', '1423000'), ('host', 'not an address'), ('host', None)):
            self.assertIsNone(app.console_answer(dict(CONSOLE, **{k: v})), (k, v))
        self.assertIsNone(app.console_answer(None))

    def test_name_cleaned(self):
        got = app.console_answer(dict(CONSOLE, name='\u202eSP\x00' + 'x' * 100))
        self.assertEqual(got['name'], 'SP' + 'x' * 62)
        self.assertEqual(app.console_answer(dict(CONSOLE, name=None))['name'], 'PS5')

    def test_discover_drops_bad_answers(self):
        bad = dict(CONSOLE, host='192.0.2.11', hostId='../../../../tmp/sg')
        out = json.dumps({'consoles': [dict(CONSOLE), bad]})
        with patch.object(app, 'run_tool', return_value=out), patch.object(app, 'local_ipv4s', return_value=[]), \
                patch.object(app, 'DATA', Path(tempfile.mkdtemp())):
            self.assertEqual(app.discover(), [CONSOLE])

    def test_probe_host_drops_bad_answer(self):
        out = json.dumps({'consoles': [dict(CONSOLE, hostId='/tmp/sg')]})
        with patch.object(app, 'run_tool', return_value=out):
            self.assertIsNone(app.probe_host('192.0.2.10'))

    def test_select_refuses_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data'
            data.mkdir()
            with patch.object(app, 'DATA', data), patch.dict(app.STATE, {'console': None}):
                with self.assertRaises(app.Fail) as e:
                    app._select_console(dict(CONSOLE, hostId='../escaped'))
                self.assertEqual(e.exception.code, 'console_not_found')
                self.assertIsNone(app.STATE['console'])
            self.assertEqual(sorted(os.listdir(tmp)), ['data'])
            self.assertEqual(os.listdir(data), [])


def request(method, path, headers=(), body=b'', port=app.PORT):
    """A request to the app's handler, without a socket, from this computer: (HTTP status, headers, answer bytes)."""
    h = app.H.__new__(app.H)
    h.server = type('S', (), {'server_address': ('127.0.0.1', port)})()
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = '127.0.0.1:%d' % port
    for k, v in headers:
        h.headers[k] = v
    h.rfile, h.wfile = io.BytesIO(body), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    return int(lines[0].split()[1]), dict(x.split(': ', 1) for x in lines[1:]), answer


class Origin(unittest.TestCase):
    def test_same_origin(self):
        self.assertTrue(app.same_origin('http://127.0.0.1:7283', 7283))
        self.assertTrue(app.same_origin('http://localhost:7283', 7283))
        self.assertTrue(app.same_origin('http://localhost', 80))
        for o in ('http://127.0.0.1:8080', 'http://localhost', 'https://127.0.0.1:7283', 'null', 'http://evil.example:7283',
                  'http://127.0.0.1.evil.example:7283', 'http://127.0.0.1:7283/', '', 'http://127.0.0.1:07283x'):
            self.assertFalse(app.same_origin(o, 7283), o)

    def test_other_local_port_refused(self):
        with patch.object(app, 'TOKEN', ''):
            code, _, _ = request('GET', '/api/update/notes', [('Origin', 'http://127.0.0.1:3000')], port=41234)
            self.assertEqual(code, 403)
            code, _, _ = request('POST', '/api/network', [('Origin', 'http://localhost:3000'), ('Content-Type', 'application/json'),
                                                          ('Content-Length', '2')], b'{}', port=41234)
            self.assertEqual(code, 403)

    def test_own_page_allowed(self):
        with patch.object(app, 'TOKEN', ''), patch.object(app.G, 'reachable', return_value=True):
            code, _, _ = request('POST', '/api/network', [('Origin', 'http://127.0.0.1:41234'), ('Content-Type', 'application/json'),
                                                          ('Content-Length', '2')], b'{}', port=41234)
            self.assertEqual(code, 200)

    def test_every_answer_nosniff_and_same_origin(self):
        with patch.object(app, 'TOKEN', ''):
            for method, path in (('GET', '/api/nothing-here'), ('GET', '/index.html')):
                _, headers, _ = request(method, path)
                self.assertEqual(headers.get('X-Content-Type-Options'), 'nosniff', path)
                self.assertEqual(headers.get('Cross-Origin-Resource-Policy'), 'same-origin', path)
            _, headers, _ = request('GET', '/api/nothing-here', [('Origin', 'http://evil.example')])
            self.assertEqual(headers.get('Cross-Origin-Resource-Policy'), 'same-origin')
            self.assertNotIn('Access-Control-Allow-Origin', headers)


class BodyLength(unittest.TestCase):
    def test_negative_length_answered_at_once(self):
        with patch.object(app, 'TOKEN', ''):
            code, _, answer = request('POST', '/api/network', [('Content-Type', 'application/json'), ('Content-Length', '-1')],
                                      b'{}')
        self.assertIn(code, (400, 409))
        self.assertEqual(json.loads(answer)['error'], 'bad_request')

    def test_huge_length_not_read(self):
        with patch.object(app, 'TOKEN', ''):
            code, _, answer = request('POST', '/api/network', [('Content-Type', 'application/json'),
                                                               ('Content-Length', str(app.MAX_BODY + 1))], b'{}')
            self.assertEqual(json.loads(answer)['error'], 'bad_request')
            code, _, answer = request('POST', '/api/network', [('Content-Type', 'application/json'),
                                                               ('Content-Length', str(app.MAX_JSON_BODY + 1))], b'{}')
            self.assertEqual(json.loads(answer)['error'], 'bad_request')


@unittest.skipIf(os.name == 'nt', 'POSIX modes')
class DataFolder(unittest.TestCase):
    def test_made_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / 'SaveGarage'
            d.mkdir(mode=0o755)
            os.chmod(d, 0o755)
            self.assertTrue(app.private_data_folder(d))
            self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700)
            self.assertFalse(app.private_data_folder(d))          # already private: left as it is

    def test_link_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / 'real'
            real.mkdir()
            os.chmod(real, 0o755)
            link = Path(tmp) / 'link'
            link.symlink_to(real)
            self.assertFalse(app.private_data_folder(link))
            self.assertEqual(stat.S_IMODE(real.stat().st_mode), 0o755)


class PowerShellQuotes(unittest.TestCase):
    def test_every_single_quote_doubled(self):
        self.assertEqual(winfirewall._ps_quote("C:\\Users\\O'Brien"), "'C:\\Users\\O''Brien'")
        for q in '\u2018\u2019\u201a\u201b':
            self.assertEqual(winfirewall._ps_quote('a%sb' % q), "'a%s%sb'" % (q, q))
        script = winfirewall.add_script('C:\\Users\\O\u2019Brien\\Save Garage\\python.exe')
        self.assertIn("$p = 'C:\\Users\\O\u2019\u2019Brien\\Save Garage\\python.exe';", script)
        dis = winfirewall.disable_script(["x\u2019; Remove-Item C:\\ -Recurse; \u2019"])
        self.assertIn("'x\u2019\u2019; Remove-Item C:\\ -Recurse; \u2019\u2019'", dis)

    def test_powershell_by_full_path_on_windows(self):
        if os.name != 'nt':
            self.assertEqual(winfirewall.powershell_exe(), 'powershell')
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b'')
            none = str(Path(tmp) / 'none')            # made before os.name says nt (pathlib reads it)
            with patch.object(winfirewall.os, 'name', 'nt'), patch.dict(os.environ, {'SystemRoot': tmp}):
                self.assertEqual(winfirewall.powershell_exe(), str(exe))
                self.assertEqual(winfirewall.powershell_exe('powershell.exe', inner=True), str(exe))
            with patch.object(winfirewall.os, 'name', 'nt'), patch.dict(os.environ, {'SystemRoot': none}):
                self.assertEqual(winfirewall.powershell_exe(), 'powershell')
        seen = []
        with patch.object(winfirewall, 'powershell_exe', return_value='X:\\ps.exe'):
            winfirewall._powershell('exit 0', lambda cmd, **kw: seen.append(cmd) or type('R', (), {'returncode': 0})(), 5)
        self.assertEqual(seen[0][0], 'X:\\ps.exe')


class ResultArchive(unittest.TestCase):
    def garlic_with(self, zbytes):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g._request = lambda op, args: ({}, None)
        g._job = lambda *a, **k: 'job1'
        g.job_key = lambda *a, **k: 'key'

        def fetch(key, jid, path, stop, on_status):
            Path(path).write_bytes(zbytes)
        g._fetch = fetch
        return g

    @staticmethod
    def zip_of(files):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, b in files.items():
                z.writestr(n, b)
        return buf.getvalue()

    def test_decrypt_refuses_a_bomb(self):
        z = self.zip_of({'sdimg_x/memory.dat': b'\0' * 4096, 'sdimg_x/other': b'\0' * 4096})
        with tempfile.TemporaryDirectory() as tmp, patch.object(garlic, 'RESULT_MAX_UNPACKED', 6000):
            img = Path(tmp) / 'img'
            img.write_bytes(b'x')
            with self.assertRaises(garlic.BadResult):
                self.garlic_with(z).decrypt(str(img), str(Path(tmp) / 'out'))
            self.assertFalse((Path(tmp) / 'out' / 'sdimg_x').exists())

    def test_decrypt_refuses_too_many_entries(self):
        z = self.zip_of({'sdimg_x/f%d' % i: b'' for i in range(5)})
        with tempfile.TemporaryDirectory() as tmp, patch.object(garlic, 'RESULT_MAX_ENTRIES', 4):
            img = Path(tmp) / 'img'
            img.write_bytes(b'x')
            with self.assertRaises(garlic.BadResult):
                self.garlic_with(z).decrypt(str(img), str(Path(tmp) / 'out'))

    def test_decrypt_still_unpacks_a_save(self):
        z = self.zip_of({'sdimg_x/memory.dat': b'\1' * 4096})
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / 'img'
            img.write_bytes(b'x')
            top = self.garlic_with(z).decrypt(str(img), str(Path(tmp) / 'out'))
            self.assertEqual((Path(top) / 'memory.dat').read_bytes(), b'\1' * 4096)

    def test_image_result_refuses_a_bomb(self):
        z = self.zip_of({'img': b'\0' * 8192})
        with tempfile.TemporaryDirectory() as tmp, patch.object(garlic, 'RESULT_MAX_UNPACKED', 8000):
            p = Path(tmp) / 'r.zip'
            p.write_bytes(z)
            g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
            with self.assertRaises(garlic.BadResult):
                g._image_result('encrypt', str(p), str(Path(tmp) / 'out'))


if __name__ == '__main__':
    unittest.main()


class ConsoleAnswerUnknownFirmware(unittest.TestCase):
    def test_unknown_firmware_is_still_a_console(self):
        # dt_discovery says 'unknown' when a console's answer has no system-version; that is safe in a file name
        c = app.console_answer({'host': '192.0.2.10', 'hostId': 'C0151B94DE35', 'firmware': 'unknown', 'name': 'PS5'})
        self.assertEqual(c['firmware'], 'unknown')
