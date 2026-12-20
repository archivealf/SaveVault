# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.0, garlicacct-159: the GarlicSaves account on the Sign in step.

  * Sign out of GarlicSaves (POST /api/signout, this computer only) forgets the worker key, the installation ID
    GarlicSaves gave with it, the username and what Save Garage learnt of the account, keeps Save Garage's own install
    ID (install-token.json) and the other settings, sends nothing to GarlicSaves (it documents no revoke), and is
    refused while a task or a background decrypt needs the key; the page then offers to sign out once it is done;
  * the account's Priority comes from GET /api/v1/account (as GarlicTransfer reads it), shown only when GarlicSaves
    says so, asked by the engine, never by the page; Priority is account-based, so there is NO code field, only the
    line "Priority comes with the GarlicSaves account you sign in with.", and nothing pushes buying it;
  * a 429 to the code request (POST /api/v1/device/code): a Retry-After of at most 60 s (seconds or an HTTP date) is
    waited out with a countdown and the code asked for once more, never more; a longer one or none ends it with the
    sign-in's own card, and Sign in asks GarlicSaves nothing until the wait is over; only the user's press asks for a code;
  * every new text is in all 14 languages.

Nothing goes to the network: curl is faked."""
import email.message
import email.utils
import io
import ipaddress
import json
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
SIGNIN_VIEW = JS[JS.index('  function viewSignin() {'):JS.index('  // on a step whose task goes through GarlicSaves, while not signed in')]
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
KEY, INST = 'w' * 40, 'inst-1234'
NEW_TEXTS = (
    'GarlicSaves is limiting sign-ins from your network',
    'GarlicSaves is limiting sign-in requests from your network right now. If you’re on a VPN or shared Wi-Fi, others on it count too.',
    'Wait a few minutes, then press Sign in once.',
    'Pressing it again resets the wait.',
    'GarlicSaves is busy with sign-ins from your network',
    'GarlicSaves asked us to wait {0} s before asking for a new code.',
    'You can press Sign in again in {0} s.',
    'You can press Sign in again in about {0} min.',
    'Your GarlicSaves account',
    'Priority',
    'Sign out of GarlicSaves',
    'Save Garage signs out of GarlicSaves as soon as the task is done.',
    'Stay signed in',
    'You can sign out on the computer Save Garage runs on.',
    'Signing out forgets the key on this computer, so you can sign in with another GarlicSaves account. GarlicSaves gives apps no way to cancel a key, so Save Garage only forgets it.',
    'Priority comes with the GarlicSaves account you sign in with.',
    'A task is running and still needs your GarlicSaves sign-in, so Save Garage won’t sign out in the middle of it. Sign out as soon as it is done?',
)


def request(method, path, client='127.0.0.1', body=None):
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = (client, 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class Signed(unittest.TestCase):
    """A data folder with a stored sign-in, Save Garage's own install token, and another setting."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        cfg = {'garlicSaves': {'workerKey': KEY, 'installationId': INST, 'username': 'someone'}, 'queueWait': 30}
        (self.dir / 'config.json').write_text(json.dumps(cfg), 'utf-8')
        self.token = json.dumps({'token': 'a' * 64, 'token_for': 'x', 'install_id': 'sg-install-1'})
        (self.dir / 'install-token.json').write_text(self.token, 'utf-8')
        for p in (patch.object(app, 'DATA', self.dir), patch.dict(app.CFG, cfg, clear=True), patch.dict(app.ACCOUNT),
                  patch.dict(app.SIGNIN), patch.dict(app.ACCOUNT_INFO), patch.dict(app.JOB, status='idle'),
                  patch.dict(app.DECRYPTS, workers=0, queue=[]), patch.object(app, 'DEV_KEY', None),
                  patch.object(app.G, 'key', None), patch.object(app.G, 'install_id', None), patch.object(app.G, 'refused_key', None)):
            p.start()
            self.addCleanup(p.stop)
        app.ACCOUNT['signin'] = app.stored_signin(cfg)
        app.G.set_signin(KEY, INST)
        app.ACCOUNT_INFO.update(run=0, info={'username': 'someone', 'priority': True}, at=time.monotonic(), busy=False, live=False)

    def config(self):
        return json.loads((self.dir / 'config.json').read_text('utf-8'))


class SignOut(Signed):
    def test_clears_key_installation_and_account_keeps_install_id_and_settings(self):
        with patch.object(app.G, '_curl', side_effect=AssertionError('nothing goes to GarlicSaves')):
            app.sign_out()
        cfg = self.config()
        self.assertNotIn('garlicSaves', cfg)
        self.assertEqual(cfg['queueWait'], 30)                                     # other settings stay
        self.assertNotIn(KEY, (self.dir / 'config.json').read_text('utf-8'))
        self.assertIsNone(app.ACCOUNT['signin'])
        self.assertEqual((app.G.key, app.G.install_id), (None, None))
        self.assertIsNone(app.ACCOUNT_INFO['info'])
        self.assertEqual((self.dir / 'install-token.json').read_text('utf-8'), self.token)   # Save Garage's own install ID
        g = app.garlic_state()
        self.assertEqual((g['signedIn'], g['stored'], g['username'], g['priority']), (False, False, None, None))

    def test_refused_during_a_task_or_a_background_decrypt(self):
        for job, dec in (({'status': 'running'}, {}), ({}, {'workers': 1}), ({}, {'queue': ['slot']})):
            with self.subTest(job=job, dec=dec), patch.dict(app.JOB, job), patch.dict(app.DECRYPTS, dec):
                self.assertTrue(app.garlic_state()['inUse'])
                with self.assertRaises(app.Fail) as e:
                    app.sign_out()
                self.assertEqual(e.exception.code, 'busy')
                self.assertIn('garlicSaves', self.config())
                self.assertEqual(app.G.key, KEY)

    def test_an_account_check_answering_after_sign_out_is_dropped(self):
        hold, done = threading.Event(), threading.Event()

        def slow(*a, **k):
            hold.wait(5)
            return {'username': 'someone', 'priority': True}
        app.ACCOUNT_INFO.update(at=None, info=None)
        with patch.object(app.G, 'account', side_effect=slow):
            app.account_check()
            app.sign_out()
            hold.set()
            for _ in range(50):
                if not app.ACCOUNT_INFO['busy']:
                    break
                time.sleep(0.02)
        self.assertIsNone(app.ACCOUNT_INFO['info'])

    def test_the_route_is_this_computer_only(self):
        with patch.object(app, 'ALLOW_NETS', app.ALLOW_NETS + [ipaddress.ip_network('192.168.0.0/16')]), \
                patch.object(app, 'TOKEN', ''):
            status, _ = request('POST', '/api/signout', client='192.168.1.20')
            self.assertEqual(status, 403)
            self.assertIn('garlicSaves', self.config())
            status, g = request('POST', '/api/signout')
            self.assertEqual(status, 200)
            self.assertFalse(g['stored'])
            self.assertTrue(g['here'])
            self.assertNotIn('garlicSaves', self.config())

    def test_busy_through_the_route(self):
        with patch.dict(app.JOB, status='running'), patch.object(app, 'TOKEN', ''):
            status, out = request('POST', '/api/signout')
        self.assertEqual((status, out.get('error')), (409, 'busy'))


class Account(Signed):
    def test_priority_only_when_garlicsaves_says_so(self):
        self.assertIs(app.garlic_state()['priority'], True)
        app.ACCOUNT_INFO['info'] = {'username': 'someone', 'priority': False}
        self.assertIs(app.garlic_state()['priority'], False)
        app.ACCOUNT_INFO['info'] = None
        self.assertIsNone(app.garlic_state()['priority'])
        app.ACCOUNT_INFO['info'] = {'username': 'someone', 'priority': True}
        app.G.refused_key = KEY                                                    # a refused key says nothing
        self.assertIsNone(app.garlic_state()['priority'])

    def test_state_never_asks_unless_the_app_runs(self):
        app.ACCOUNT_INFO.update(at=None, info=None)
        with patch.object(app.G, 'account', side_effect=AssertionError('no request from a state read')):
            app.garlic_state()
        self.assertFalse(app.ACCOUNT_INFO['busy'])

    def test_parse_account(self):
        now = 1_800_000_000
        later = email.utils.formatdate(now + 86400, usegmt=True)
        # 1.60.0 (GitHub #342): read leniently; the variants are in test_prioroute_160
        self.assertEqual(garlic.parse_account({'supporter': True}, now), {'username': '', 'priority': True})   # no username
        self.assertIsNone(garlic.parse_account({'username': 'a', 'supporter': 'maybe'}, now)['priority'])
        self.assertIsNone(garlic.parse_account({'supporter': 'maybe'}, now))                  # nothing it can show
        self.assertTrue(garlic.parse_account({'username': 'a', 'supporter': True, 'supporter_until': later}, now)['priority'])
        self.assertEqual(garlic.parse_account({'username': 'a', 'supporter': True, 'supporter_until': None}, now),
                         {'username': 'a', 'priority': True})
        self.assertTrue(garlic.parse_account({'username': 'a', 'supporter': True, 'supporter_until': '2027-03-01T00:00:00Z'}, now)['priority'])
        self.assertFalse(garlic.parse_account({'username': 'a', 'supporter': True, 'supporter_until': '2026-01-01T00:00:00+00:00'}, now)['priority'])
        self.assertFalse(garlic.parse_account({'username': 'a', 'supporter': False, 'next_renewal': None}, now)['priority'])
        self.assertEqual(set(garlic.parse_account({'username': 'a', 'supporter': True, 'auto_renew': True,
                                                   'subscription_type': 'monthly'}, now)), {'username', 'priority'})

    def test_account_request_carries_key_and_installation_and_never_marks_refused(self):
        g = garlic.Garlic('http://127.0.0.1:9', key=KEY, install_id=INST)
        seen = []

        class R:
            def __init__(self, status, body):
                self.returncode, self.stderr = 0, b''
                self.stdout = b'HTTP/1.1 %d X\r\nContent-Type: application/json\r\n\r\n' % status + body

        def run(cmd, input=b'', **kw):
            seen.append((cmd, input.decode()))
            return answers.pop(0)
        answers = [R(200, b'{"username": "someone", "supporter": true, "supporter_until": null}'), R(401, b'{"error": "bad key"}')]
        with patch.object(garlic.subprocess, 'run', side_effect=run), patch.object(garlic, 'revoke_args', return_value=[]):
            self.assertEqual(g.account(), {'username': 'someone', 'priority': True})
            self.assertIsNone(g.account())
        self.assertTrue(seen[0][0][-1].endswith('/api/v1/account'))
        self.assertIn('X-Worker-Key: ' + KEY, seen[0][1])                         # on standard input, not the command line
        self.assertIn('X-Installation-Id: ' + INST, seen[0][1])
        self.assertNotIn(KEY, ' '.join(seen[0][0]))
        self.assertFalse(g.refused())
        self.assertFalse(g.limited())


class Stop(threading.Event):
    """A stop event whose waits end at once (and are noted), unless it is set."""

    def __init__(self):
        super().__init__()
        self.waits = []

    def wait(self, timeout=None):
        self.waits.append(timeout)
        return self.is_set()


CODE = {'device_code': 'dc_' + 'x' * 20, 'user_code': 'ABCD-EFGH', 'verification_uri': 'https://garlicsaves.com/device',
        'expires_in': 600, 'interval': 3}


class RateLimitedSignIn(unittest.TestCase):
    def run_sign_in(self, *answers):
        g = garlic.Garlic('http://127.0.0.1:9')
        calls, waited, codes = [], [], []
        stop = Stop()
        answers = list(answers)

        def device(path, obj):
            calls.append(path)
            if path == garlic.CODE_PATH:
                return answers.pop(0)
            return 200, {}, {'status': 'authorized', 'worker_key': KEY, 'installation_id': INST, 'username': 'u'}
        with patch.object(g, '_device', side_effect=device):
            try:
                out = g.sign_in(lambda *a: codes.append(a[0]), stop, on_wait=waited.append)
            except garlic.SignInError as e:
                out = e
        return out, calls.count(garlic.CODE_PATH), waited, codes, stop

    def test_a_short_wait_is_waited_out_and_the_code_asked_for_once_more(self):
        out, n, waited, codes, stop = self.run_sign_in((429, {'retry-after': '20'}, None), (201, {}, CODE))
        self.assertEqual((n, waited, codes), (2, [20], ['ABCD-EFGH']))
        self.assertEqual(stop.waits[0], 20)
        self.assertEqual(out['worker_key'], KEY)

    def test_at_most_one_automatic_retry(self):
        out, n, waited, codes, _ = self.run_sign_in((429, {'retry-after': '5'}, None), (429, {'retry-after': '5'}, None),
                                                    (201, {}, CODE))
        self.assertIsInstance(out, garlic.SignInError)
        self.assertEqual((out.code, out.status, out.wait, n, codes), ('rate_limited', 429, 5, 2, []))

    def test_a_long_or_missing_wait_stops_at_once(self):
        for headers, wait in (({'retry-after': '600'}, 600), ({}, None), ({'retry-after': 'soon'}, None)):
            with self.subTest(headers=headers):
                out, n, waited, _, _ = self.run_sign_in((429, headers, None), (201, {}, CODE))
                self.assertEqual((out.code, out.wait, n, waited), ('rate_limited', wait, 1, []))

    def test_an_http_date(self):
        now = time.time()
        self.assertEqual(garlic.retry_after(email.utils.formatdate(now + 30, usegmt=True), dates=True, now=now), 30)
        self.assertEqual(garlic.retry_after(email.utils.formatdate(now - 30, usegmt=True), dates=True, now=now), 0)
        self.assertIsNone(garlic.retry_after(email.utils.formatdate(now + 30, usegmt=True)))   # the jobs' own reading is unchanged
        out, n, waited, _, _ = self.run_sign_in((429, {'retry-after': email.utils.formatdate(time.time() + 10, usegmt=True)}, None),
                                                (201, {}, CODE))
        self.assertEqual(n, 2)
        self.assertTrue(1 <= waited[0] <= 11)

    def test_cancel_during_the_wait(self):
        g = garlic.Garlic('http://127.0.0.1:9')
        stop = Stop()
        stop.set()
        with patch.object(g, '_device', return_value=(429, {'retry-after': '10'}, None)) as dev, \
                self.assertRaises(garlic.SignInError) as e:
            g.sign_in(lambda *a: None, stop)
        self.assertEqual((e.exception.code, dev.call_count), ('cancelled', 1))


class SignInGuard(unittest.TestCase):
    def setUp(self):
        for p in (patch.dict(app.SIGNIN), patch.object(app, 'DEV_KEY', None)):
            p.start()
            self.addCleanup(p.stop)

    def test_rate_limited_keeps_sign_in_from_asking_until_the_wait_is_over(self):
        app.SIGNIN.update(run=7, status='starting')
        app.signin_end(7, 'error', 'rate_limited', 429, wait=300)
        s = app.garlic_state()['signin']
        self.assertTrue(295 <= s['retryIn'] <= 300)
        with patch.object(app.G, 'sign_in', side_effect=AssertionError('no code request')), \
                patch.object(app.threading, 'Thread', side_effect=AssertionError('no sign-in started')):
            app.signin_start()
        self.assertEqual(app.SIGNIN['status'], 'error')
        app.signin_end(7, 'error', 'rate_limited', 429)                            # none given: a minute
        self.assertTrue(55 <= app.garlic_state()['signin']['retryIn'] <= 60)
        app.SIGNIN['retryAt'] = time.monotonic() - 1                               # over: the next press asks again
        self.assertIsNone(app.garlic_state()['signin']['retryIn'])
        started = []
        real = threading.Thread
        with patch.object(app.threading, 'Thread', side_effect=lambda **k: started.append(k) or real(target=lambda: None)):
            app.signin_start()
        self.assertEqual((len(started), app.SIGNIN['status'], app.SIGNIN['retryAt']), (1, 'starting', None))

    def test_cooling_shows_the_seconds_left(self):
        app.SIGNIN.update(status='cooling', until=time.monotonic() + 20)
        s = app.garlic_state()['signin']
        self.assertEqual(s['status'], 'cooling')
        self.assertTrue(19 <= s['waitLeft'] <= 20)
        with patch.object(app.threading, 'Thread', side_effect=AssertionError('not twice')):
            app.signin_start()                                                     # a press while it waits asks nothing


class Page(unittest.TestCase):
    def test_no_priority_code_field(self):
        # GarlicSaves gives no code for an app to send (research/garlicacct-159): Priority is the account's
        self.assertNotRegex(JS, re.compile(r'priority[ -]?code|\bredeem|license key|data-act="priority', re.I))
        self.assertNotIn('<input', SIGNIN_VIEW[:SIGNIN_VIEW.index('const link = webLink')])
        self.assertIn('Priority comes with the GarlicSaves account you sign in with.', JS)

    def test_no_priority_upsell(self):
        self.assertNotRegex(JS, re.compile(r'donate/priority|/donate\b|gift-priority|get priority|buy priority|upgrade to priority|'
                                           r'renew priority|skip the (free )?queue', re.I))
        # 1.60.0 (GitHub #344): the words for an account GarlicSaves says has Priority already, never an offer
        import test_prioroute_160 as pr
        import test_priokeep_1593 as pk                                          # 1.59.3: where what is known came from
        for text in re.findall(r"'([^'\n]*Priority[^'\n]*)'", JS):
            self.assertIn(text, (' <span class="chip gs-priority">Priority</span>',
                                 '<p class="note">Priority comes with the GarlicSaves account you sign in with.</p>') + pr.NEW_TEXTS
                          + pk.NEW_TEXTS, text)
        self.assertIn("g.priority === true ? ' <span class=\"chip gs-priority\">Priority</span>'", JS)

    def test_sign_out_button_and_waiting_for_a_task(self):
        self.assertIn('data-act="signout"', SIGNIN_VIEW)
        self.assertIn('>Sign out of GarlicSaves</button>', SIGNIN_VIEW)
        self.assertIn('data-act="go" data-view="signin"', JS)                    # the status pill opens the account
        h = JS[JS.index("    if (a === 'signout') {"):JS.index("    if (a === 'signout-keep')")]
        self.assertIn('running() || S.state?.garlic?.inUse', h)
        self.assertIn('S.signoutAfter = true', h)

    def test_only_the_users_press_asks_for_a_code(self):
        self.assertEqual(JS.count("'/api/signin'"), 1)
        self.assertEqual(len(re.findall(r'goSignIn\([^)]*, true\)', JS)), 1)
        self.assertIn("if (a === 'signin') { goSignIn(b.dataset.back, true); return; }", JS)
        engine = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertEqual(re.findall(r'(?<!def )signin_start\(\)', engine), ['signin_start()'])   # the route only
        self.assertEqual(re.findall(r'G\.sign_in\(', engine), ['G.sign_in('])

    def test_sign_in_rate_limit_has_its_own_card(self):
        card = JS[JS.index('    signin_rate_limited: {'):]
        card = card[:card.index('}') + 1]
        self.assertIn('GarlicSaves is limiting sign-ins from your network', card)
        self.assertNotIn('signin_rate_limited: PB.key_rate_limited', JS)
        self.assertIn('data-act="signin" ${s.retryIn ? \'disabled\' : \'\'}', SIGNIN_VIEW)

    def test_new_texts_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for t in NEW_TEXTS:
            self.assertIn(t.replace('{0}', '${') if '{0}' in t else t, JS.replace('${s.waitLeft}', '${').replace('${Math.max(1, n)}', '${')
                          .replace('${Math.ceil(n / 60)}', '${'), t)
            for code, d in LANGS.items():
                with self.subTest(code=code, text=t[:30]):
                    self.assertIn(t, d)
                    v = d[t]
                    self.assertTrue(v.strip())
                    self.assertEqual(re.findall(r'\{\d\}', v), re.findall(r'\{\d\}', t))
                    self.assertNotIn(chr(0x2014), v)


if __name__ == '__main__':
    unittest.main()
