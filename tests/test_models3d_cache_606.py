# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #606: the 3D models kept on this computer (engine/assetcache.py, models3d.index local_base, app.py
GET /assets3d-local/<file>).

- Off by default: config.json "models3d": {"cache": true} turns it on; off, /api/models3d and the page are as before.
- On, and only with a valid grant: the page gets this server's /assets3d-local/ address; each file is fetched once
  from savegarage.dev under the current grant, then served from disk.
- Without a grant (a build from source, a failed ask) nothing is served and the page gets the plain address, as without
  the cache: the cache never changes who can get the models.
- Only plain paths of known file types, inside the cache folder."""
import email.message
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app  # noqa: E402
import assetgrant as G  # noqa: E402
import models3d as M  # noqa: E402

try:
    import assetcache as C  # noqa: E402
except ImportError:                              # without the change: every test below fails, none errors at collection
    C = None

TOKEN = 'c' * 64
GRANT = '1800172800.' + 'A' * 22
NOW = 1_800_000_000


def request(path, host='localhost'):
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = 'GET %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = host
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, out = h.wfile.getvalue().partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    return int(lines[0].split()[1]), dict(x.split(': ', 1) for x in lines[1:] if ': ' in x), out


class Fetcher:
    def __init__(self, ok=True):
        self.urls, self.ok = [], ok

    def __call__(self, url, dest):
        self.urls.append(url)
        if self.ok:
            dest.write_bytes(b'glTF' + url.encode())
        return self.ok


class Cache(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(C, 'engine/assetcache.py is missing')
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def test_off_by_default(self):
        self.assertFalse(C.enabled({}))
        self.assertFalse(C.enabled({'models3d': {}}))
        self.assertFalse(C.enabled({'models3d': {'cache': 'yes'}}))
        self.assertTrue(C.enabled({'models3d': {'cache': True}}))

    def test_fetched_once_then_from_disk(self):
        f = Fetcher()
        up = 'https://savegarage.dev/assets3d/g/%s/' % GRANT
        a = C.get(self.root, 'chars/jason.glb', up, f)
        b = C.get(self.root, 'chars/jason.glb', 'https://savegarage.dev/assets3d/g/other/', f)
        self.assertEqual(a, b)
        self.assertEqual(a[1], 'model/gltf-binary')
        self.assertEqual(f.urls, [up + 'chars/jason.glb'])            # the second came from disk, under no grant
        self.assertTrue((self.root / 'chars' / 'jason.glb').is_file())

    def test_a_failed_fetch_keeps_nothing(self):
        self.assertIsNone(C.get(self.root, 'x.glb', 'https://u/', Fetcher(ok=False)))
        self.assertEqual(list(self.root.rglob('*.glb')), [])

    def test_lists_are_fetched_again_after_a_week(self):
        f = Fetcher()
        C.get(self.root, 'manifest.json', 'https://u/', f)
        C.get(self.root, 'manifest.json', 'https://u/', f)
        self.assertEqual(len(f.urls), 1)
        old = time.time() - C.REFRESH_LISTS - 10
        os.utime(self.root / 'manifest.json', (old, old))
        C.get(self.root, 'manifest.json', 'https://u/', f)
        self.assertEqual(len(f.urls), 2)

    def test_only_plain_paths_of_known_types(self):
        f = Fetcher()
        for bad in ('../x.glb', 'a/../../x.glb', '.hidden.glb', 'a/.b/x.glb', 'x.exe', 'x.html', '/etc/x.glb', 'a\\b.glb',
                    '', 'x.glb?y', 'x' * 300 + '.glb'):
            self.assertIsNone(C.get(self.root, bad, 'https://u/', f), bad)
        self.assertEqual(f.urls, [])


class Index(unittest.TestCase):
    def test_only_under_a_valid_grant(self):
        local = 'http://localhost:7283/assets3d-local/'
        ok = {'grant': GRANT, 'expires': 1800172800, 'renewAt': 1800086400}
        a = M.index({}, ok, local)['assets']
        self.assertEqual((a['base'], a.get('cache')), (local, True))
        self.assertEqual(a['gate']['state'], 'ok')
        for grant in ({'state': 'no_token'}, {'state': 'refused'}, None, {'grant': '../x'}):
            a = M.index({}, grant, local)['assets']
            self.assertNotEqual(a['base'], local, grant)
            self.assertNotIn('cache', a)
        a = M.index({'models3d': {'assetsBase': 'http://127.0.0.1:8907/'}}, None, local)['assets']
        self.assertEqual(a['base'], 'http://127.0.0.1:8907/')                 # another address: as it is
        for bad in ('https://evil.example/assets3d-local/', 'http://localhost/elsewhere/', 'javascript:x'):
            self.assertEqual(M.index({}, ok, bad)['assets']['base'], 'https://savegarage.dev/assets3d/g/%s/' % GRANT)


class Server(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(C, 'engine/assetcache.py is missing')
        self.cfg = dict(app.CFG)
        self.held = app.ASSET_GRANTS, app.DATA
        self.dir = tempfile.TemporaryDirectory()
        app.DATA = Path(self.dir.name)
        self.grants(lambda token, version: (GRANT, 1800172800, 86400))
        self.env = patch.dict(os.environ, {'SAVEGARAGE_ASSET_GRANT_URL': 'https://relay.invalid/relay/grant'})
        self.env.start()
        self.fetched = []

        def fetch(url, dest):
            self.fetched.append(url)
            dest.write_bytes(b'glTF-model')
            return True
        self.fetch = patch.object(C, 'fetch', fetch)
        self.fetch.start()

    def tearDown(self):
        self.fetch.stop()
        self.env.stop()
        app.ASSET_GRANTS, app.DATA = self.held
        app.CFG.clear()
        app.CFG.update(self.cfg)
        self.dir.cleanup()

    def grants(self, asker):
        app.ASSET_GRANTS = G.Grants(version=app.VERSION, token=TOKEN, asker=asker, clock=lambda: NOW)

    def test_off_nothing_changes(self):
        app.CFG.pop('models3d', None)
        a = json.loads(request('/api/models3d')[2])['assets']
        self.assertEqual(a['base'], 'https://savegarage.dev/assets3d/g/%s/' % GRANT)
        self.assertNotIn('cache', a)
        self.assertEqual(request('/assets3d-local/manifest.json')[0], 404)
        self.assertEqual(self.fetched, [])

    def test_on_the_page_reads_this_server(self):
        app.CFG['models3d'] = {'cache': True}
        a = json.loads(request('/api/models3d', host='localhost:7283')[2])['assets']
        self.assertEqual(a['base'], 'http://localhost:%d/assets3d-local/' % app.PORT)
        self.assertTrue(a['cache'])
        status, headers, body = request('/assets3d-local/chars/jason.glb')
        self.assertEqual((status, headers['Content-Type'], body), (200, 'model/gltf-binary', b'glTF-model'))
        self.assertEqual(self.fetched, ['https://savegarage.dev/assets3d/g/%s/chars/jason.glb' % GRANT])
        self.assertEqual(request('/assets3d-local/chars/jason.glb')[0], 200)
        self.assertEqual(len(self.fetched), 1)                             # from disk the second time
        self.assertTrue((app.DATA / 'assets3d-cache' / 'chars' / 'jason.glb').is_file())
        self.assertEqual(request('/assets3d-local/..%2F..%2Fconfig.json')[0], 404)

    def test_without_a_grant_nothing_is_served(self):
        app.CFG['models3d'] = {'cache': True}
        request('/assets3d-local/chars/jason.glb')                        # kept while there was a grant
        self.fetched.clear()

        def refused(token, version):
            raise G.GrantError('refused')
        app.ASSET_GRANTS = G.Grants(version=app.VERSION, token=TOKEN, asker=refused, clock=lambda: NOW)
        a = json.loads(request('/api/models3d')[2])['assets']
        self.assertEqual((a['base'], a['gate']), (M.DEFAULT_ASSETS, {'state': 'refused'}))
        self.assertNotIn('cache', a)
        self.assertEqual(request('/assets3d-local/chars/jason.glb')[0], 404)   # not even the copy on disk
        app.ASSET_GRANTS = G.Grants(token='', asker=refused)
        self.assertEqual(request('/assets3d-local/chars/jason.glb')[0], 404)
        self.assertEqual(self.fetched, [])

    def test_another_assets_address_is_never_cached(self):
        app.CFG['models3d'] = {'cache': True, 'assetsBase': 'http://127.0.0.1:8907/'}
        self.assertEqual(json.loads(request('/api/models3d')[2])['assets']['base'], 'http://127.0.0.1:8907/')
        self.assertEqual(request('/assets3d-local/manifest.json')[0], 404)


if __name__ == '__main__':
    unittest.main()
