# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0: the 3D models at savegarage.dev are for official releases (engine/assetgrant.py, engine/models3d.py index,
ui/app.js m3dLoad, m3dRenew and M3D_WHY_GATE; the site's side: savegarage-site relay/server.py POST /relay/grant and
docker/nginx.conf).

- An official build (relay token) asks the relay for the window's grant, signed as a key request is, and the page gets
  https://savegarage.dev/assets3d/g/<grant>/ as the assets address: the same origin (the CSP doesn't change), so every
  file under it carries the grant without the page doing anything.
- A build without a token asks nothing; a failed ask is a state, never an error, and the page gets the plain address
  and says why if savegarage.dev refuses it. After a failure the engine waits before asking again; Try again after a
  refusal asks at once (at most every 30 s).
- Another assets address (config.json, for testing) never asks for a grant.
- Every state has the page's words, in all 14 languages."""
import base64
import email.message
import hashlib
import hmac
import http.server
import io
import json
import os
import re
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app  # noqa: E402
import assetgrant as G  # noqa: E402
import models3d as M  # noqa: E402

TOKEN = 'c' * 64
DAY = 86400
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}


def relay_grant(key, now, window=DAY):
    """What the relay hands out (savegarage-site relay/server.py make_grant), for a made-up key."""
    expires = (int(now) // window + 2) * window
    sig = base64.urlsafe_b64encode(hashlib.md5(('%d sg-assets3d/1 %s' % (expires, key)).encode()).digest())
    return '%d.%s' % (expires, sig.decode().rstrip('=')), expires


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class Asker:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def __call__(self, token, version):
        self.calls.append((token, version))
        if self.fail:
            raise G.GrantError(self.fail)
        g, e = relay_grant('k' * 64, CLOCK_NOW[0])
        return g, e, DAY


CLOCK_NOW = [1_800_000_000]


def request(path):
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = 'GET %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, out = h.wfile.getvalue().partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    return int(lines[0].split()[1]), dict(x.split(': ', 1) for x in lines[1:] if ': ' in x), out


class Answers(unittest.TestCase):
    def test_the_relay_s_answers(self):
        g, e = relay_grant('k' * 64, CLOCK_NOW[0])
        self.assertRegex(g, G.GRANT_RE)
        self.assertEqual(G.answer(200, json.dumps({'grant': g, 'expires': e, 'window': DAY}).encode()), (g, e, DAY))
        for status, state in ((403, 'refused'), (401, 'clock'), (429, 'busy'), (503, 'unavailable'), (404, 'unavailable'),
                              (502, 'unavailable'), (0, 'unavailable')):
            with self.assertRaises(G.GrantError) as c:
                G.answer(status, b'')
            self.assertEqual(c.exception.state, state)
        for body in (b'<html>', b'{}', json.dumps({'grant': 'x/../y', 'expires': e}).encode(),
                     json.dumps({'grant': g, 'expires': e + 1}).encode(), b'[1]'):
            with self.assertRaises(G.GrantError):
                G.answer(200, body)


class Holding(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'SAVEGARAGE_ASSET_GRANT_URL': 'https://relay.invalid/relay/grant'})
        self.env.start()
        self.clock = Clock(CLOCK_NOW[0])

    def tearDown(self):
        self.env.stop()

    def test_no_token_asks_nothing(self):
        a = Asker()
        self.assertEqual(G.Grants(token='', asker=a, clock=self.clock).get(), {'state': 'no_token'})
        self.assertEqual(G.Grants(token='', asker=a, clock=self.clock).get(force=True), {'state': 'no_token'})
        self.assertEqual(a.calls, [])

    def test_one_ask_then_kept_until_half_way_through_the_window(self):
        a = Asker()
        gs = G.Grants(version='1.57.0', token=TOKEN, asker=a, clock=self.clock)
        g = gs.get()
        self.assertEqual(a.calls, [(TOKEN, '1.57.0')])
        self.assertEqual(g['renewAt'], g['expires'] - DAY // 2)
        self.assertTrue(DAY <= g['expires'] - self.clock.t <= 2 * DAY)
        self.clock.t += 3600
        self.assertEqual(gs.get(), g)
        self.assertEqual(len(a.calls), 1)
        self.clock.t = g['renewAt'] + 1                      # half way: the next window's grant
        CLOCK_NOW[0] = self.clock.t
        try:
            g2 = gs.get()
        finally:
            CLOCK_NOW[0] = 1_800_000_000
        self.assertEqual(len(a.calls), 2)
        self.assertGreater(g2['expires'], g['expires'])

    def test_a_failure_is_a_state_and_isn_t_asked_again_at_once(self):
        a = Asker(fail='network')
        gs = G.Grants(token=TOKEN, asker=a, clock=self.clock)
        self.assertEqual(gs.get(), {'state': 'network'})
        self.assertEqual(gs.get(), {'state': 'network'})
        self.assertEqual(len(a.calls), 1)
        self.clock.t += G.RETRY_AFTER + 1
        a.fail = None
        self.assertIn('grant', gs.get())
        self.assertEqual(len(a.calls), 2)

    def test_try_again_after_a_refusal_asks_at_once_but_not_in_a_loop(self):
        a = Asker()
        gs = G.Grants(token=TOKEN, asker=a, clock=self.clock)
        gs.get()
        gs.get(force=True)
        self.assertEqual(len(a.calls), 2)
        gs.get(force=True)                                   # within FORCE_EVERY: the grant it has
        self.assertEqual(len(a.calls), 2)
        self.clock.t += G.FORCE_EVERY
        gs.get(force=True)
        self.assertEqual(len(a.calls), 3)

    def test_a_held_grant_outlives_a_failed_renewal(self):
        a = Asker()
        gs = G.Grants(token=TOKEN, asker=a, clock=self.clock)
        g = gs.get()
        self.clock.t = g['renewAt'] + 10
        a.fail = 'unavailable'
        self.assertEqual(gs.get()['grant'], g['grant'])       # still hours left on it
        self.clock.t = g['expires']
        self.assertEqual(gs.get(), {'state': 'unavailable'})  # until it is over (and the retry wait has passed)

    def test_an_answer_already_over_is_the_clock(self):
        def old(token, version):
            g, e = relay_grant('k' * 64, CLOCK_NOW[0] - 5 * DAY)
            return g, e, DAY
        self.assertEqual(G.Grants(token=TOKEN, asker=old, clock=self.clock).get(), {'state': 'clock'})

    def test_an_asker_that_breaks_is_a_state(self):
        def broken(token, version):
            raise RuntimeError('boom')
        self.assertEqual(G.Grants(token=TOKEN, asker=broken, clock=self.clock).get(), {'state': 'unavailable'})

    def test_off(self):
        a = Asker()
        with patch.dict(os.environ, {'SAVEGARAGE_ASSET_GRANT_URL': 'off'}):
            self.assertIsNone(G.Grants(token=TOKEN, asker=a, clock=self.clock).get())
        self.assertEqual(a.calls, [])


class TheAsk(unittest.TestCase):
    """ask() against a stand-in relay on 127.0.0.1 that checks the signature as relay/server.py does."""

    def setUp(self):
        seen = self.seen = []
        g, e = relay_grant('k' * 64, __import__('time').time())

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n)
                when, auth = self.headers.get('X-SG-Time', ''), self.headers.get('X-SG-Auth', '')
                ok = hmac.compare_digest(auth, hmac.new(bytes.fromhex(TOKEN), b'sg-assets-grant-v1' + when.encode(),
                                                        hashlib.sha256).hexdigest())
                seen.append({'path': self.path, 'body': body, 'ver': self.headers.get('X-SG-Ver'), 'ok': ok})
                out = json.dumps({'grant': g, 'expires': e, 'window': DAY}).encode() if ok else b'forbidden'
                self.send_response(200 if ok else 403)
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = 'http://127.0.0.1:%d/relay/grant' % self.srv.server_address[1]
        self.grant = g

    def tearDown(self):
        if self.srv:
            self.srv.shutdown()
            self.srv.server_close()

    def test_signed_with_the_release_token_and_nothing_else_sent(self):
        g, e, w = G.ask(TOKEN, '1.57.0', url=self.url)
        self.assertEqual((g, w), (self.grant, DAY))
        self.assertEqual(self.seen, [{'path': '/relay/grant', 'body': b'', 'ver': '1.57.0', 'ok': True}])
        with self.assertRaises(G.GrantError) as c:
            G.ask('d' * 64, '1.57.0', url=self.url)
        self.assertEqual(c.exception.state, 'refused')

    def test_nobody_there_is_network(self):
        self.srv.shutdown()
        self.srv.server_close()
        with self.assertRaises(G.GrantError) as c:
            G.ask(TOKEN, '1.57.0', url=self.url)
        self.assertEqual(c.exception.state, 'network')
        self.srv = None


class Index(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(app.CFG)
        self.held = app.ASSET_GRANTS
        self.asker = Asker()
        app.ASSET_GRANTS = G.Grants(version=app.VERSION, token=TOKEN, asker=self.asker, clock=Clock(CLOCK_NOW[0]))
        self.env = patch.dict(os.environ, {'SAVEGARAGE_ASSET_GRANT_URL': 'https://relay.invalid/relay/grant'})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        app.ASSET_GRANTS = self.held
        app.CFG.clear()
        app.CFG.update(self.cfg)

    def test_the_address_is_under_the_grant(self):
        status, _, body = request('/api/models3d')
        a = json.loads(body)['assets']
        g = relay_grant('k' * 64, CLOCK_NOW[0])[0]
        self.assertEqual(status, 200)
        self.assertEqual(a['base'], 'https://savegarage.dev/assets3d/g/%s/' % g)
        self.assertEqual(a['default'], M.DEFAULT_ASSETS)
        self.assertEqual(a['gate']['state'], 'ok')
        self.assertEqual(a['wardrobe'], {'lucia': 'wardrobe/lucia.json', 'jason': 'wardrobe/jason.json'})
        self.assertTrue(M.ASSETS_BASE.match(a['base']))       # a valid assets address as it is
        self.assertEqual(self.asker.calls, [(TOKEN, app.VERSION)])
        # the page's policy: the same one origin
        csp = request('/')[1]['Content-Security-Policy']
        parts = dict(p.split(' ', 1) for p in csp.split('; '))
        self.assertEqual(parts['connect-src'], "'self' blob: https://discord.com https://savegarage.dev")
        self.assertEqual(parts['img-src'], "'self' data: blob: https://savegarage.dev")

    def test_renew_asks_again(self):
        request('/api/models3d')
        request('/api/models3d?renew=1')
        self.assertEqual(len(self.asker.calls), 2)

    def test_without_a_grant_the_plain_address_and_why(self):
        app.ASSET_GRANTS = G.Grants(token='', asker=self.asker)
        a = json.loads(request('/api/models3d')[2])['assets']
        self.assertEqual((a['base'], a['gate']), (M.DEFAULT_ASSETS, {'state': 'no_token'}))
        app.ASSET_GRANTS = G.Grants(token=TOKEN, asker=Asker(fail='refused'))
        a = json.loads(request('/api/models3d')[2])['assets']
        self.assertEqual((a['base'], a['gate']), (M.DEFAULT_ASSETS, {'state': 'refused'}))

    def test_another_address_asks_nothing(self):
        app.CFG['models3d'] = {'assetsBase': 'http://127.0.0.1:8907/'}
        a = json.loads(request('/api/models3d')[2])['assets']
        self.assertEqual(a['base'], 'http://127.0.0.1:8907/')
        self.assertNotIn('gate', a)
        app.CFG['models3d'] = {'assetsBase': ''}
        a = json.loads(request('/api/models3d')[2])['assets']
        self.assertEqual(a['base'], '')
        self.assertEqual(self.asker.calls, [])

    def test_index_takes_only_a_grant_that_looks_like_one(self):
        for bad in ({'grant': '../../x'}, {'grant': 7}, {}, {'state': 'x' * 100}):
            a = M.index({}, bad)['assets']
            self.assertEqual(a['base'], M.DEFAULT_ASSETS)
            self.assertLessEqual(len(a['gate']['state']), 20)
        self.assertNotIn('gate', M.index({}, None)['assets'])


class Page(unittest.TestCase):
    def gate_words(self):
        m = re.search(r'const M3D_WHY_GATE = \{(.*?)\};', JS, re.S)
        self.assertIsNotNone(m)
        return dict(re.findall(r"(\w+): '((?:[^'\\]|\\.)*)'", m.group(1)))

    def test_every_state_has_words_in_every_language(self):
        words = self.gate_words()
        self.assertEqual(set(words), {'no_token', 'refused', 'clock', 'ok', 'other'})
        self.assertTrue(set(G.STATES) - {'no_token', 'refused', 'clock'} <= {'busy', 'unavailable', 'network'})  # 'other'
        help_ = re.search(r"para\('(The models are for official Save Garage releases:[^']*)'\)", JS).group(1)
        for text in list(words.values()) + [help_]:
            self.assertNotIn('\u2014', text)
            for code, d in LANGS.items():
                self.assertIn(text, d, '%s: %s' % (code, text[:50]))
                self.assertNotIn('\u2014', d[text])
        self.assertEqual(len(LANGS), 15)

    def test_the_page_words_a_refusal_by_the_gate_and_renews(self):
        self.assertIn("const gated = G && !E.offline && ((E.kind === 'http' && [401, 403].includes(E.status)) || (G !== 'ok' && E.kind === 'cors'));", JS)
        self.assertIn("const why = gated ? (M3D_WHY_GATE[G] || M3D_WHY_GATE.other)", JS)
        self.assertIn("[401, 403].includes(S.models3d?.error?.status) ? '?renew=1' : ''", JS)
        self.assertIn("r = await api('/api/models3d' + renew);", JS)
        self.assertIn("u.pathname.replace(/\\/g\\/[^/]+\\//, '/')", JS)    # the grant isn't shown in a failure's detail
        self.assertIn('async function m3dRenew()', JS)
        self.assertIn("if (!m3dRefused(S.models3d) || Date.now() - (S.models3d.error.at || 0) < M3D_REASK) { m3dRenew(); return; }", JS)   # 1.58.0
        self.assertIn("models3d: () => { m3dRenew(); return S.models3d || null; }", JS)
        self.assertNotIn('setInterval', JS)                    # no timer: checked when the page reaches for 3D
        self.assertIn("if (S.models3d === M) { S.models3d = {...r, manifest}; M3X = null; }", JS)
