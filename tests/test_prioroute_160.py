# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, prioroute-160 (GitHub #344, #342): a GarlicSaves account with Priority while GarlicSaves' free queue is closed.

  * the account's answer (GET /api/v1/account, and the sign-in's own) is read leniently: "supporter" as true/1/"true",
    "supporter_until" as ISO 8601 in any common form, an HTTP date or Unix seconds or milliseconds, the object at the top
    or nested; a "supporter_until" still to come counts; what can't be read says nothing, never guessed;
  * Show details: each check's line (HTTP status, the fields there and their kind, whether Priority was found), never a
    key, a username or a date; a check that gets nothing keeps what was known and is asked again no sooner than before;
  * routing: for an account with Priority GarlicSaves counts as usable whenever its workers are online, whatever the
    free queue does, so a job on the busy backup service goes back to it, and the backup never goes first after a long
    queue; with Priority not known (no answer), workers online send it back only after SWITCH_UNKNOWN on the busy backup;
    without Priority, as before;
  * wording: for an account with Priority the free queue is never given as the reason; nothing offers Priority;
  * every new text is in all 14 languages.

Nothing goes to the network: curl and GarlicSaves are faked, and every wait of the race is scaled down."""
import email.utils
import json
import re
import shutil
import sys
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
import test_problem_cards as pc  # noqa: E402
import test_garlicacct_159 as ga  # noqa: E402
import test_garlicdone_1591 as gd  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NOW = 1_800_000_000                     # 15 Jan 2027
KEY = ga.KEY
NEW_TEXTS = (
    'very busy, your account’s Priority still applies',
    'GarlicSaves is very busy right now',
    'GarlicSaves is up, but very busy right now, so this request didn’t go through. Your account’s Priority still applies. That is on its side: your PS5, your network and Save Garage are fine. Your saves are safe on this computer.',
    'The backup service is busy, so Save Garage went back to GarlicSaves, where your account’s Priority still applies',
    'The backup service is busy, so Save Garage went back to GarlicSaves, whose workers are online',
    'GarlicSaves is very busy right now, so this save is still waiting for it. Your account’s Priority still applies. That is on its side: your PS5 and your network are fine.',
)


def prio(ans, now=NOW):
    return garlic.account_priority(ans, now)


class Parsing(unittest.TestCase):
    def test_supporter_variants(self):
        for v in (True, 1, 'true', 'True', ' yes ', '1'):
            self.assertIs(prio({'username': 'a', 'supporter': v}), True, v)
        for v in (False, 0, 'false', 'NO', '0'):
            self.assertIs(prio({'username': 'a', 'supporter': v, 'supporter_until': '2099-01-01T00:00:00Z'}), False, v)
        for v in ('maybe', 2, 1.5, [], {}, 'truthy'):
            self.assertIsNone(prio({'username': 'a', 'supporter': v}), v)
        self.assertIsNone(prio({'username': 'a'}))                                   # says nothing: never guessed
        self.assertIsNone(prio({'username': 'a', 'supporter': None}))

    def test_supporter_until_forms(self):
        later = NOW + 86400 * 20
        iso = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(later))
        for v in (iso + 'Z', iso + 'z', iso + '+00:00', iso + '+0000', iso + '+02:00', iso, iso + '.123Z', iso + '.123456+00:00',
                  iso + '.123456789Z', iso + '.1Z', iso.replace('T', ' '), iso.replace('T', ' ') + ' UTC', iso[:10], iso[:16],
                  email.utils.formatdate(later, usegmt=True), email.utils.formatdate(later), later, float(later),
                  later * 1000, str(later), str(later * 1000), '  ' + iso + 'Z  '):
            self.assertIs(prio({'username': 'a', 'supporter': True, 'supporter_until': v}), True, v)
            self.assertIs(prio({'username': 'a', 'supporter': 'true', 'supporter_until': v}), True, v)
        earlier = NOW - 86400 * 20
        old = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(earlier))
        for v in (old + 'Z', email.utils.formatdate(earlier, usegmt=True), earlier, earlier * 1000, old[:10]):
            self.assertIs(prio({'username': 'a', 'supporter': True, 'supporter_until': v}), False, v)
        for v in ('', None):
            self.assertIs(prio({'username': 'a', 'supporter': True, 'supporter_until': v}), True, v)   # no end date
        for v in ('soon', '2027-13-45T00:00:00Z', True, 12, -5, 'x' * 70, [], float('nan')):
            self.assertIsNone(prio({'username': 'a', 'supporter': True, 'supporter_until': v}), v)    # can't be read

    def test_the_offset_is_applied(self):
        # NOW is 08:00 UTC: 09:00 at +02:00 (07:00 UTC) is past, 09:00 at -02:00 (11:00 UTC) still to come
        at = time.strftime('%Y-%m-%dT', time.gmtime(NOW)) + '%02d:00:00' % (time.gmtime(NOW).tm_hour + 1)
        self.assertIs(prio({'supporter': True, 'supporter_until': at + '+02:00'}), False)
        self.assertIs(prio({'supporter': True, 'supporter_until': at + '-02:00'}), True)

    def test_supporter_until_alone(self):
        self.assertIs(prio({'username': 'a', 'supporter_until': '2099-01-01T00:00:00Z'}), True)
        self.assertIs(prio({'username': 'a', 'supporter_until': '2001-01-01T00:00:00Z'}), False)
        self.assertIsNone(prio({'username': 'a', 'supporter_until': 'soon'}))

    def test_nested_and_not_an_object(self):
        for k in ('account', 'user', 'data'):
            self.assertEqual(garlic.parse_account({k: {'username': 'rv', 'supporter': True, 'supporter_until': None}}, NOW),
                             {'username': 'rv', 'priority': True}, k)
        self.assertIsNone(garlic.parse_account({'ok': True}, NOW))
        for v in (None, [], 'supporter', 1, True):
            self.assertIsNone(garlic.parse_account(v, NOW))
        self.assertEqual(garlic.parse_account({'username': 'rv'}, NOW), {'username': 'rv', 'priority': None})

    def test_only_name_and_priority_are_kept(self):
        got = garlic.parse_account({'username': 'rv', 'supporter': True, 'supporter_until': '2099-01-01T00:00:00Z',
                                    'subscription_type': 'monthly', 'auto_renew': True, 'next_renewal': None, 'email': 'x@y'}, NOW)
        # 1.59.3 (GitHub #348): and when Priority ends, to remember it until then (tests/test_priokeep_1593.py)
        self.assertEqual(got, {'username': 'rv', 'priority': True, 'until': 4070908800.0})

    def test_the_sign_ins_own_answer(self):
        base = {'status': 'authorized', 'worker_key': KEY, 'installation_id': 'inst-1', 'username': 'rv'}
        self.assertIsNone(garlic._credentials(base, 200)['priority'])
        self.assertIs(garlic._credentials(dict(base, supporter=True, supporter_until='2099-01-01T00:00:00Z'), 200)['priority'], True)
        self.assertIs(garlic._credentials(dict(base, supporter=False), 200)['priority'], False)


class Report(unittest.TestCase):
    def test_the_line_for_show_details(self):
        ans = {'username': 'rvturn', 'supporter': True, 'supporter_until': '2027-02-11T00:00:00Z', 'subscription_type': 'monthly',
               'next_renewal': None, 'credits': 3}
        line = garlic.account_report(200, ans, now=NOW)
        self.assertEqual(line, 'GarlicSaves account check: HTTP 200; fields: username, supporter true, supporter_until still '
                               'to come, subscription_type, next_renewal null; also credits; Priority found')
        for secret in ('rvturn', '2027', 'monthly'):
            self.assertNotIn(secret, line)
        self.assertEqual(garlic.account_report(200, {'user': {'username': 'a', 'supporter': 'maybe'}}, now=NOW),
                         'GarlicSaves account check: HTTP 200 (under "user"); fields: username, supporter unreadable (str); '
                         'Priority not known')
        self.assertEqual(garlic.account_report(200, {'username': 'a', 'supporter': False}, now=NOW),
                         'GarlicSaves account check: HTTP 200; fields: username, supporter false; no Priority')
        self.assertEqual(garlic.account_report(200, [1], now=NOW),
                         "GarlicSaves account check: HTTP 200; the answer isn't a JSON object; Priority not known")
        self.assertEqual(garlic.account_report(401), 'GarlicSaves account check: HTTP 401; GarlicSaves refused the key; '
                                                     'Priority not known')
        self.assertEqual(garlic.account_report(503), 'GarlicSaves account check: HTTP 503; Priority not known')
        self.assertEqual(garlic.account_report(None, error=garlic.NetworkError('network: curl: (28) timed out at 10.0.0.2')),
                         'GarlicSaves account check: no answer (network: curl: (28) timed out at <address>); Priority not known')

    def test_garlic_account_fills_the_report(self):
        g = garlic.Garlic('http://127.0.0.1:9', key=KEY, install_id='inst-1')
        answers = [(200, {}, b'{"username": "rv", "supporter": 1, "supporter_until": "Mon, 11 Jan 2027 00:00:00 GMT"}'),
                   (200, {}, b'not json'), (500, {}, b''), garlic.NetworkError('network: curl: (28) timed out')]

        def curl(args, **kw):
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        lines = []
        with patch.object(g, '_curl', side_effect=curl):
            self.assertEqual(g.account(now=NOW - 86400 * 10, report=lines), {'username': 'rv', 'priority': True,
                                                                             'until': 1799625600.0})
            self.assertIsNone(g.account(report=lines))
            self.assertIsNone(g.account(report=lines))
            self.assertIsNone(g.account())                                           # no report: as before
        self.assertEqual(lines[0], 'GarlicSaves account check: HTTP 200; fields: username, supporter true, supporter_until '
                                   'still to come; Priority found')
        self.assertEqual(lines[1], "GarlicSaves account check: HTTP 200; the answer isn't a JSON object; Priority not known")
        self.assertEqual(lines[2], 'GarlicSaves account check: HTTP 500; Priority not known')
        self.assertFalse(any(KEY in l for l in lines))


class Checks(ga.Signed):
    def setUp(self):
        super().setUp()
        self.lines = []
        p = patch.object(app, 'log', self.lines.append)
        p.start()
        self.addCleanup(p.stop)

    def check(self, fake):
        with patch.object(app.G, 'account', side_effect=fake):
            app.account_check()
            for _ in range(200):
                if not app.ACCOUNT_INFO['busy']:
                    break
                time.sleep(0.01)
        self.assertFalse(app.ACCOUNT_INFO['busy'])

    def test_a_check_logs_its_line_and_the_state_has_it(self):
        def fake(report=None, now=None):
            report.append('GarlicSaves account check: HTTP 200; fields: username, supporter true; Priority found')
            return {'username': 'someone', 'priority': True}
        self.check(fake)
        self.assertEqual(self.lines, ['GarlicSaves account check: HTTP 200; fields: username, supporter true; Priority found'])
        st = app.garlic_state()
        self.assertIs(st['priority'], True)
        self.assertEqual(st['accountCheck'], self.lines[0])
        self.assertTrue(app.ACCOUNT_INFO['ok'])
        self.assertNotIn(KEY, json.dumps(st))

    def test_a_check_with_no_answer_keeps_what_was_known_and_retries_no_sooner(self):
        def fake(report=None, now=None):
            report.append('GarlicSaves account check: no answer (network: curl: (28) timed out); Priority not known')
            return None
        self.check(fake)
        self.assertIs(app.account_priority(), True)                                  # what the earlier answer said
        self.assertIs(app.garlic_state()['priority'], True)
        self.assertFalse(app.ACCOUNT_INFO['ok'])
        self.assertIn('no answer', app.garlic_state()['accountCheck'])
        # asked again ACCOUNT_RETRY after a miss (as in 1.59.0), never sooner
        app.ACCOUNT_INFO['live'] = True
        with patch.object(app.G, 'account', side_effect=AssertionError('asked too soon')):
            app.garlic_state()
        self.assertFalse(app.ACCOUNT_INFO['busy'])
        app.ACCOUNT_INFO['at'] = time.monotonic() - app.ACCOUNT_RETRY - 1
        self.check(lambda report=None, now=None: {'username': 'someone', 'priority': False})
        self.assertIs(app.account_priority(), False)
        app.ACCOUNT_INFO['at'] = time.monotonic() - app.ACCOUNT_RETRY - 1           # after an answer: 6 h
        with patch.object(app.G, 'account', side_effect=AssertionError('asked too soon')):
            app.garlic_state()
        self.assertEqual((app.ACCOUNT_EVERY, app.ACCOUNT_RETRY), (6 * 3600, 15 * 60))

    def test_a_check_that_raises_still_says_why(self):
        def fake(report=None, now=None):
            raise RuntimeError('boom')
        self.check(fake)
        self.assertEqual(self.lines, ['GarlicSaves account check: no answer (RuntimeError); Priority not known'])

    def test_priority_unknown_refused_or_signed_out(self):
        app.ACCOUNT_INFO['info'] = None
        self.assertIsNone(app.account_priority())
        app.ACCOUNT_INFO['info'] = {'username': 'someone', 'priority': None}
        self.assertIsNone(app.account_priority())
        app.ACCOUNT_INFO['info'] = {'username': 'someone', 'priority': True}
        app.G.refused_key = KEY
        self.assertIsNone(app.account_priority())
        app.G.refused_key = None
        app.sign_out()
        self.assertIsNone(app.account_priority())
        self.assertIsNone(app.ACCOUNT_INFO['check'])
        self.assertIsNone(app.garlic_state()['accountCheck'])

    def test_a_new_sign_in_starts_from_its_own_answer(self):
        app.ACCOUNT_INFO.update(info={'username': 'other', 'priority': False}, ok=True, check='old')
        app.keep_signin({'worker_key': 'v' * 40, 'installation_id': 'inst-2', 'username': 'rv', 'priority': True})
        self.assertIs(app.account_priority(), True)
        self.assertEqual(app.ACCOUNT_INFO['check'], 'GarlicSaves sign-in: its answer says Priority found')
        self.assertFalse(app.ACCOUNT_INFO['ok'])                                     # the check is still asked
        app.keep_signin({'worker_key': 'u' * 40, 'installation_id': 'inst-3', 'username': 'x', 'priority': None})
        self.assertIsNone(app.account_priority())
        self.assertIsNone(app.ACCOUNT_INFO['check'])

    def test_the_job_log_says_it_once_when_the_backup_steps_in(self):
        side = type('Side', (), {'fallback': type('B', (), {'SERVICE': "Save Garage's backup service"})()})()
        with patch.object(app, '_garlic_side', return_value=side), patch.dict(app.JOB, accountSaid=False):
            app.ACCOUNT_INFO['check'] = 'GarlicSaves account check: HTTP 200; fields: username, supporter true; Priority found'
            app.crypto_failover('decrypt', 'start', garlic.NetworkError('network: none'))
            app.crypto_failover('decrypt', 'back', garlic.QueueBusy('x'))
        said = [l for l in self.lines if l.startswith('GarlicSaves account:')]
        self.assertEqual(said, ['GarlicSaves account: Priority found for this sign-in (GarlicSaves account check: HTTP 200; '
                                'fields: username, supporter true; Priority found)'])


class Route(ga.Signed):
    STATS = {'ok': True, 'closed': True, 'cooldown': False, 'workers': 26, 'freeQueued': 53}

    def route(self, stats, priority):
        app.ACCOUNT_INFO['info'] = None if priority == 'none' else {'username': 'someone', 'priority': priority}
        with patch.object(app.GARLIC_STATS, 'get', return_value=stats):
            return app.garlic_route(), app.garlic_usable()

    def test_routes(self):
        open_ = dict(self.STATS, closed=False)
        self.assertEqual(self.route(open_, False), ('open', True))
        self.assertEqual(self.route(open_, True), ('open', True))
        self.assertEqual(self.route(self.STATS, True), ('priority', True))          # #344: free queue closed, Priority
        self.assertEqual(self.route(dict(self.STATS, closed=False, cooldown=True), True), ('priority', True))
        self.assertEqual(self.route(self.STATS, False), (None, False))              # no Priority: as in 1.59.1
        self.assertEqual(self.route(self.STATS, None), ('workers', False))          # not known: the long wait only
        self.assertEqual(self.route(self.STATS, 'none'), ('workers', False))
        self.assertEqual(self.route(dict(self.STATS, workers=0), True), (None, False))
        self.assertEqual(self.route({'ok': False}, True), (None, False))
        self.assertEqual(self.route(dict(self.STATS, closed=None), True), ('priority', True))

    def test_wired(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertEqual(src.count('garlic_up=garlic_route, priority=lambda: account_priority())'), 2)   # lazy: build_backends() runs at import, before account_priority is defined
        self.assertIn("RELAY['r'].garlic_up = garlic_usable", src)


K = gd.K


class Routing(gd.Folder):
    """FailoverGarlic as test_garlicdone_1591's BackToGarlic drives it (its waits scaled down by K), with a route."""

    def setUp(self):
        super().setUp()
        self.events = []

    def router(self, g, relay, up=lambda: 'open', priority=None):
        t0 = time.monotonic()
        self.at = []

        def heard(op, phase, e):
            self.at.append((phase, time.monotonic() - t0))
            self.events.append((phase, str(e or '')))
        r = garlic.FailoverGarlic(g, relay, notify=heard, garlic_up=up, priority=priority)
        for name in ('EARLY_HOLD', 'HEDGE_AFTER', 'SEND_HEDGE', 'EARLY_AFTER', 'RUN_HEDGE', 'PRIMARY_DELAY', 'STATUS_EVERY',
                     'SWITCH_AFTER', 'SWITCH_UNKNOWN', 'MIN_SIDE', 'UP_EVERY'):
            setattr(r, name, getattr(garlic.FailoverGarlic, name) / K)
        r.TICK = 0.002
        return r

    def run_encrypt(self, r, progress=None):
        out = self.dir / 'out.img'
        kw = {'on_progress': progress} if progress else {}
        return Path(r.encrypt(str(self.ws), 'aa' * 8, str(out), on_status=self.notes.append, **kw)).read_bytes()

    def failed_first(self, up, delay, priority=None, progress=None):
        gs = gd.FakeGarlicSaves(lambda t: 'failed', lambda t: 'done')
        g = gd.fast(gs)
        relay = gd.BusyRelay(delay=delay)
        r = self.router(g, relay, up=up, priority=priority)
        with patch.object(gd.FakeGarlicSaves, '__call__', gd.wraps_failed(gd.FakeGarlicSaves.__call__)):
            out = self.run_encrypt(r, progress)
        return out, gs, r

    def test_priority_goes_back_while_the_free_queue_is_closed(self):
        seen = []
        out, gs, r = self.failed_first(lambda: 'priority', 30, progress=seen.append)
        self.assertEqual(out, gd.IMAGE)                                              # GarlicSaves did it
        self.assertEqual(gs.posts, 2)
        self.assertIn(('back', "Save Garage's backup service is busy, so Save Garage went back to GarlicSaves, where your "
                               "account's Priority still applies (GarlicSaves' workers are online)"), self.events)
        self.assertTrue(any(x.get('back') and x.get('backWhy') == 'priority' for x in seen))
        back_at = next(t for p, t in self.at if p == 'back')
        self.assertLess(back_at, garlic.FailoverGarlic.SWITCH_UNKNOWN / K)        # at SWITCH_AFTER, not the long wait
        self.assertNotIn('free queue', ' '.join(e for p, e in self.events))

    def test_priority_not_known_goes_back_only_after_the_long_wait(self):
        out, gs, r = self.failed_first(lambda: 'workers', 30)
        self.assertEqual(out, gd.IMAGE)
        back_at = next(t for p, t in self.at if p == 'back')
        self.assertGreaterEqual(back_at, garlic.FailoverGarlic.SWITCH_UNKNOWN / K)
        self.assertIn(('back', "Save Garage's backup service is busy, so Save Garage went back to GarlicSaves, whose "
                               "workers are online (whether the account has Priority isn't known yet)"), self.events)   # 1.59.3
        self.assertNotIn('free queue', ' '.join(e for p, e in self.events))

    def test_priority_not_known_and_the_backup_done_before_the_long_wait(self):
        out, gs, r = self.failed_first(lambda: 'workers', 120 / K)
        self.assertEqual(out, gd.B_IMAGE)
        self.assertEqual(gs.posts, 1)
        self.assertNotIn('back', [p for p, e in self.events])

    def test_no_priority_and_the_free_queue_closed_stays_on_the_backup(self):
        out, gs, r = self.failed_first(lambda: None, 300 / K)
        self.assertEqual(out, gd.B_IMAGE)
        self.assertEqual(gs.posts, 1)
        self.assertNotIn('back', [p for p, e in self.events])

    def test_an_older_garlic_up_still_works(self):
        out, gs, r = self.failed_first(lambda: True, 30)
        self.assertEqual(out, gd.IMAGE)
        self.assertIn(('back', "Save Garage's backup service is busy, so Save Garage went back to GarlicSaves, which is "
                               "taking jobs again"), self.events)

    def backup_first(self, priority):
        gs = gd.FakeGarlicSaves(lambda t: 'done')
        g = gd.fast(gs)
        g.set_queue_busy(True)                                                       # the backup did the last job
        relay = gd.BusyRelay(delay=30, state='idle')
        r = self.router(g, relay, up=lambda: 'priority', priority=priority)
        self.assertEqual(self.run_encrypt(r), gd.IMAGE)
        return relay

    def test_with_priority_garlicsaves_goes_first(self):
        self.assertEqual(self.backup_first(lambda: True).calls, 0)
        self.assertEqual(self.backup_first(lambda: None).calls, 0)                  # 1.59.3: not known, workers online
        self.assertEqual(self.backup_first(lambda: False).calls, 1)                 # no Priority: as before
        self.assertEqual(self.backup_first(None).calls, 1)

    def test_the_decrypt_stage(self):
        for why, stage in (('priority', 'backPrio'), ('workers', 'backWorkers'), ('open', 'back'), (None, 'back')):
            info = {}
            app.decrypt_note(info, {'try': 1, 'tries': 3})
            app.decrypt_note(info, {'service': 'backup', 'status': None})
            app.decrypt_note(info, dict({'service': 'both', 'status': 'queued', 'back': True}, **({'backWhy': why} if why else {})))
            self.assertEqual(info['stage'], stage, why)


class Page(unittest.TestCase):
    def test_every_new_text_in_14_languages(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in NEW_TEXTS:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn(chr(0x2014), d[k])
                self.assertNotIn(chr(0x2013), d[k])
                self.assertIn('GarlicSaves', d[k]) if 'GarlicSaves' in k else None
                self.assertNotRegex(d[k], re.compile(r'donate|buy|purchase|upgrade|https?:', re.I))
        for k in NEW_TEXTS:
            self.assertIn(k, JS)
            self.assertNotIn(chr(0x2014), k)

    def test_never_offered(self):
        self.assertNotRegex(JS, re.compile(r'donate/priority|gift-priority|get priority|buy priority|upgrade to priority', re.I))
        # every word about Priority on the stats, cards and decrypting panel is behind the account's own Priority
        self.assertIn("const gsPrio = () => typeof S !== 'undefined' && S.state?.garlic?.priority === true;", JS)
        self.assertIn("(prio === true ? GS_UP[code] : (gs.closed || gs.cooldown ? (prio === null ? GS_BUSY : GS_CLOSED) : GS_UP[code]))", JS)
        self.assertIn("(gsPrio() ? 'prio' : gsPrioUnknown() ? 'up' : 'closed')", JS)          # 1.59.3: not known, 'up'

    def test_show_details_on_the_sign_in_step(self):
        view = JS[JS.index('  function viewSignin() {'):JS.index('    const link = webLink(s.link);')]
        # 1.59.3: with where what is known of Priority came from (tests/test_priokeep_1593.py)
        # 1.60.1 (GitHub #374): and the line saying an unreadable config.json was set aside (tests/test_signinsave_1601.py)
        self.assertIn('${g.accountCheck || gsPrioFrom(g) || g.configNote ? `<details class="sh-details gs-check"><summary>Show details</summary>'
                      '${gsPrioFrom(g) ? `<p class="detail">${esc(gsPrioFrom(g))}</p>` : \'\'}'
                      '${g.accountCheck ? `<pre data-no-i18n>${esc(g.accountCheck)}</pre>` : \'\'}'
                      '${g.configNote ? `<pre data-no-i18n>${esc(g.configNote)}</pre>` : \'\'}</details>` : \'\'}', view)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_cards_and_line(self):
        stats = {'ok': True, 'closed': True, 'cooldown': False, 'reopenIn': 300, 'freeQueued': 53, 'workers': 26}
        out = pc.node("""const ST = %s;
          console.log(JSON.stringify([problemOf({code: 'garlic_unavailable'}, {garlicStats: ST, priority: true}),
            problemOf({code: 'garlic_unavailable'}, {garlicStats: ST, priority: false}),
            problemOf({code: 'garlic_unavailable'}, {garlicStats: ST}),
            problemOf({code: 'garlic_unreachable'}, {garlicStats: ST, priority: true}),
            problemOf({code: 'garlic_unavailable'}, {garlicStats: {...ST, closed: false}, priority: true}),
            gsParts(ST, true), gsParts(ST, false), gsParts({...ST, closed: false}, true)]));""" % json.dumps(stats))
        mine, free, plain, silent, open_, line, freeline, openline = out
        self.assertEqual(mine['title'], 'GarlicSaves is up, but this request failed')
        self.assertEqual(mine['why'], 'GarlicSaves answered this request with a server error, but it is up and its workers are online, so this was most likely a short problem on its side. Your PS5, your network and Save Garage are fine. Your saves are safe on this computer.')
        self.assertEqual(mine['steps'], ['Wait a few minutes.', 'Try again.'])
        self.assertNotIn('free queue', json.dumps(mine))
        self.assertEqual(silent['title'], 'GarlicSaves is up, but this request got no answer')
        self.assertEqual(free['title'], 'GarlicSaves is up, but its free queue is closed')          # without Priority: as before
        self.assertEqual(plain['title'], 'GarlicSaves is up, but its free queue is closed')
        self.assertEqual(open_['title'], 'GarlicSaves is up, but this request failed')
        self.assertEqual(line, ['GarlicSaves right now:', 'very busy, your account’s Priority still applies', '26 workers online'])
        self.assertEqual(freeline[1:3], ['free queue closed', '53 waiting'])
        self.assertEqual(openline, ['GarlicSaves right now:', 'free queue open', '53 waiting', '26 workers online'])

    def test_decrypt_words(self):
        self.assertIn("backPrio: ['" + NEW_TEXTS[3] + "', 'back at GarlicSaves'],", JS)
        self.assertIn("backWorkers: ['" + NEW_TEXTS[4] + "', 'back at GarlicSaves'],", JS)
        self.assertIn("prio: '" + NEW_TEXTS[5] + "',", JS)
        self.assertIn("'back', 'backPrio', 'backWorkers'];", JS)


class JobRequest(gd.Folder):
    """1.59.2: how a job goes to GarlicSaves. GarlicSaves' own GarlicTransfer sends no priority field (save_editor.cjs
    postMultipart, remote_oracle.cjs): Priority comes with the key. Save Garage's request is the same for a Priority
    account, one without and one not known: this sign-in's own key and installation ID, on curl's standard input."""

    def send(self, op, priority):
        g = garlic.Garlic('https://garlic.invalid', KEY, '', install_id='inst-1')
        g.priority = priority
        seen = []

        class R:
            returncode, stderr = 0, b''
            stdout = b'HTTP/1.1 201 X\r\nContent-Type: application/json\r\n\r\n{"job_id": "j1", "status": "queued"}'

        def run(cmd, input=b'', **kw):
            seen.append((cmd, input.decode()))
            return R()
        args = (str(self.ws),) if op == 'decrypt' else (str(self.ws), 'aa' * 8)
        fields, src = g._request(op, args)
        with patch.object(garlic.subprocess, 'run', side_effect=run), patch.object(garlic, 'revoke_args', return_value=[]):
            self.assertEqual(g._submit(fields, src, 'save'), 'j1')
        return seen[0]

    def test_same_request_with_or_without_priority(self):
        for op in ('decrypt', 'encrypt', 'resign'):
            got = {}
            for name, fn in (('yes', lambda: True), ('no', lambda: False), ('unknown', lambda: None), ('unset', None)):
                cmd, conf = self.send(op, fn)
                self.assertIn('X-Worker-Key: ' + KEY, conf, (op, name))             # the account's own key, every time
                self.assertIn('X-Installation-Id: inst-1', conf, (op, name))
                self.assertNotIn(KEY, ' '.join(cmd))
                forms = [cmd[i + 1] for i, a in enumerate(cmd) if a == '--form-string']
                self.assertNotRegex(' '.join(forms), re.compile('priorit|queue|lane|tier', re.I))
                got[name] = forms
            self.assertEqual(len({json.dumps(v) for v in got.values()}), 1, op)      # one request, whatever is known
            want = ['operation=decrypt', 'include_sce_sys=true', 'platform=ps5'] if op == 'decrypt' else \
                ['operation=%s' % op, 'account_id=' + 'aa' * 8, 'platform=ps5']
            self.assertEqual(got['yes'], want)                                       # GarlicTransfer's fields

    def test_key_requests_carry_the_key_too(self):
        src = (ROOT / 'engine' / 'garlic.py').read_text('utf-8')
        self.assertIn("self._json(['-X', 'POST', self.server + '/api/v1/jobs', '-F', 'operation=ppr_derive',", src)
        self.assertNotIn('key=False', src[src.index("'operation=ppr_derive'"):][:400])
        self.assertEqual(src.count("'/api/v1/jobs'"), 2)                             # save jobs and key jobs, no other

    def test_show_details_says_how_it_went(self):
        g = garlic.Garlic('https://garlic.invalid', KEY, '', install_id='inst-1')
        g.priority = lambda: True
        self.assertEqual(g.priority_note(), "sent with this sign-in's own GarlicSaves key and installation ID, as GarlicSaves' "
                                            "own app sends jobs (GarlicSaves gives no priority field): the account has "
                                            "Priority, so GarlicSaves runs it as a Priority job")
        g.priority = lambda: False
        self.assertTrue(g.priority_note().endswith('GarlicSaves says this account has no Priority'))
        g.priority = lambda: 1 / 0
        self.assertIn("isn't known", g.priority_note())
        g.priority = None
        self.assertIn("isn't known", g.priority_note())
        self.assertNotIn(KEY, g.priority_note())


class Line(unittest.TestCase):
    """1.59.2: a Priority account's save job never waits in the Save Garage line (its red light is the free queue)."""

    class Gate:
        def __init__(self):
            self.turns = 0

        def usable(self):
            return True

        def wait_turn(self, *a, **k):
            self.turns += 1
            raise AssertionError('waited in the line')

    def job(self, priority):
        g = garlic.Garlic('https://garlic.invalid', KEY, '')
        g.line, g.priority = self.Gate(), priority
        with patch.object(g, 'holds', return_value=True), patch.object(g, 'hold_limit', return_value=600.0), \
                patch.object(g, '_job_direct', return_value='j1') as direct:
            try:
                g._job({'operation': 'decrypt'}, __file__, 'save', None, None, None, None)
            except AssertionError:
                pass
        return g.line.turns, direct.called

    def test_priority_goes_direct(self):
        self.assertEqual(self.job(lambda: True), (0, True))
        self.assertEqual(self.job(lambda: None)[0], 1)                               # not known: the line, as before
        self.assertEqual(self.job(lambda: False)[0], 1)
        self.assertEqual(self.job(None)[0], 1)

    def test_wired(self):
        self.assertIn('G.priority = lambda: account_priority()', (ROOT / 'engine' / 'app.py').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
