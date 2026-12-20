# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.3, priokeep-1593 (GitHub #348): a Priority account whose GarlicSaves requests hang.

  * the last thing GarlicSaves said of the account's Priority (the account check's answer, or the sign-in's) is kept
    with the sign-in in config.json, as garlicSaves.priority {supporter, supporterUntil, checkedAt, username}: no key,
    nothing else of the answer. It stands while it is valid (supporterUntil to come, or checked in the last 7 days when
    there is no end date), a fresh answer replaces it, a sign-out, a new sign-in or an answer naming another account
    drops it;
  * routing: remembered Priority is Priority (garlic_route 'priority'); with Priority not known (never answered, nothing
    remembered) the backup no longer goes first after a long queue or an outage while GarlicSaves' workers are online:
    GarlicSaves keeps the job and the backup steps in after the usual waits; with no Priority, as before;
  * wording: with Priority not known, the card says "GarlicSaves is very busy right now", without the free queue as the
    reason and without claiming Priority; Show details says where what is known of Priority came from;
  * every new text is in all 14 languages.

Nothing goes to the network: curl and GarlicSaves are faked, and every wait of the race is scaled down."""
import calendar
import json
import os
import re
import shutil
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
import nodescript  # noqa: E402
import test_problem_cards as pc  # noqa: E402
import test_garlicacct_159 as ga  # noqa: E402
import test_garlicdone_1591 as gd  # noqa: E402
import test_prioroute_160 as pr  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
KEY = ga.KEY
DAY = 86400
NEW_TEXTS = (
    'GarlicSaves is up, but very busy right now, so this request didn’t go through. That is on its side: your PS5, your network and Save Garage are fine. Your saves are safe on this computer.',
    'Priority status: from this check',
    'Priority status: remembered from {0}',
    'Priority status: unknown',
)


def entry(supporter, until=None, at=None, username='someone'):
    return {'supporter': supporter, 'supporterUntil': until, 'checkedAt': int(time.time()) if at is None else at,
            'username': username}


class Base(ga.Signed):
    """A stored sign-in ('someone'), nothing known of its Priority yet: as just after a start."""

    def setUp(self):
        super().setUp()
        app.ACCOUNT_INFO.update(info=None, ok=False, check=None)
        self.lines = []
        p = patch.object(app, 'log', self.lines.append)
        p.start()
        self.addCleanup(p.stop)

    def check(self, fake):
        with patch.object(app.G, 'account', side_effect=fake):
            app.account_check()
            for _ in range(300):
                if not app.ACCOUNT_INFO['busy']:
                    break
                time.sleep(0.01)
        self.assertFalse(app.ACCOUNT_INFO['busy'])

    def kept_on_disk(self):
        return self.config().get('garlicSaves', {}).get('priority')

    def restart(self, keep=None):
        """As at a start: the sign-in read back from config.json (optionally with `keep` written into it first), and
        nothing heard from GarlicSaves yet."""
        if keep is not None:
            cfg = self.config()
            cfg['garlicSaves']['priority'] = keep
            (self.dir / 'config.json').write_text(json.dumps(cfg), 'utf-8')
            app.CFG.update(cfg)
        app.ACCOUNT['signin'] = app.stored_signin(self.config())
        app.ACCOUNT_INFO.update(info=None, ok=False, check=None, at=None)


class Persistence(Base):
    def test_a_fresh_answer_is_kept_with_the_sign_in(self):
        until = time.time() + 30 * DAY
        self.check(lambda report=None, now=None: {'username': 'someone', 'priority': True, 'until': until})
        kept = self.kept_on_disk()
        self.assertEqual(set(kept), {'supporter', 'supporterUntil', 'checkedAt', 'username'})
        self.assertEqual((kept['supporter'], kept['supporterUntil'], kept['username']), (True, int(until), 'someone'))
        self.assertLessEqual(abs(kept['checkedAt'] - time.time()), 5)
        cfg = self.config()
        self.assertEqual(cfg['garlicSaves']['workerKey'], KEY)                        # the sign-in itself as it was
        self.assertEqual(cfg['queueWait'], 30)                                       # other settings stay
        self.assertNotIn(KEY, json.dumps(kept))                                      # nothing secret in it
        if sys.platform != 'win32':
            self.assertEqual((self.dir / 'config.json').stat().st_mode & 0o777, 0o600)

    def test_reloaded_after_a_restart(self):
        self.check(lambda report=None, now=None: {'username': 'someone', 'priority': True})
        self.restart()
        self.assertIs(app.account_priority(), True)
        value, source, at = app.priority_status()
        self.assertEqual((value, source), (True, 'kept'))
        st = app.garlic_state()
        self.assertEqual((st['priority'], st['prioritySource']), (True, 'kept'))
        self.assertLessEqual(abs(st['priorityAt'] - time.time()), 5)
        # load_signin reads it back the same way
        app.ACCOUNT['signin'] = None
        self.assertEqual(app.load_signin()['kept']['supporter'], True)
        self.assertEqual(app.priority_status()[:2], (True, 'kept'))

    def test_validity(self):
        now = time.time()
        cases = (
            (entry(True, until=int(now + DAY), at=int(now - 60 * DAY)), True),      # an end date still to come: kept
            (entry(True, until=int(now - 60), at=int(now - DAY)), None),             # ended: not known
            (entry(True, at=int(now - 6 * DAY)), True),                               # no end date: 7 days
            (entry(True, at=int(now - 8 * DAY)), None),
            (entry(False, at=int(now - 6 * DAY)), False),
            (entry(False, until=int(now - 60), at=int(now - 6 * DAY)), False),
            (entry(False, at=int(now - 8 * DAY)), None),
            (entry(True, at=int(now + 3600)), None),                                  # checked "in the future": the clock moved
            (entry(True, username='other'), None),                                    # kept for another account
            ({'supporter': 'yes', 'supporterUntil': None, 'checkedAt': int(now), 'username': 'someone'}, None),
            ({'supporter': True, 'supporterUntil': 'soon', 'checkedAt': int(now), 'username': 'someone'}, None),
            ({'supporter': True, 'supporterUntil': None, 'username': 'someone'}, None),
            ({'supporter': True, 'supporterUntil': None, 'checkedAt': True, 'username': 'someone'}, None),
            ('true', None), (None, None),
        )
        for keep, want in cases:
            with self.subTest(keep=keep):
                self.restart(keep)
                self.assertIs(app.account_priority(), want)
                self.assertEqual(app.priority_status()[1], 'unknown' if want is None else 'kept')

    def test_cleared_on_sign_out(self):
        self.restart(entry(True))
        self.assertIs(app.account_priority(), True)
        app.sign_out()
        self.assertNotIn('garlicSaves', self.config())
        self.assertEqual(app.priority_status(), (None, None, None))
        self.assertIsNone(app.stored_signin(self.config()))
        g = app.garlic_state()
        self.assertEqual((g['priority'], g['prioritySource'], g['priorityAt']), (None, None, None))

    def test_a_new_sign_in_replaces_it(self):
        self.restart(entry(True))
        app.keep_signin({'worker_key': 'v' * 40, 'installation_id': 'inst-2', 'username': 'other', 'priority': None})
        self.assertNotIn('priority', self.config()['garlicSaves'])                   # another account: nothing kept
        self.assertEqual(app.priority_status()[:2], (None, 'unknown'))
        until = time.time() + 10 * DAY
        app.keep_signin({'worker_key': 'u' * 40, 'installation_id': 'inst-3', 'username': 'third', 'priority': True,
                         'until': until})
        kept = self.config()['garlicSaves']['priority']
        self.assertEqual((kept['supporter'], kept['supporterUntil'], kept['username']), (True, int(until), 'third'))
        self.assertEqual(app.priority_status()[:2], (True, 'check'))                 # the sign-in's own answer
        self.restart()
        self.assertEqual(app.priority_status()[:2], (True, 'kept'))

    def test_an_answer_naming_another_account_drops_it(self):
        self.restart(entry(True))
        self.check(lambda report=None, now=None: {'username': 'somebody-else', 'priority': None})
        self.assertNotIn('priority', self.config()['garlicSaves'])
        self.assertEqual(app.priority_status()[:2], (None, 'unknown'))

    def test_a_fresh_answer_replaces_it_and_no_answer_keeps_it(self):
        self.restart(entry(True))
        self.check(lambda report=None, now=None: None)                               # the check hangs: nothing said
        self.assertEqual(app.priority_status()[:2], (True, 'kept'))
        self.assertTrue(self.kept_on_disk()['supporter'])
        self.check(lambda report=None, now=None: {'username': 'someone', 'priority': None})   # says nothing of Priority
        self.assertEqual(app.priority_status()[:2], (True, 'kept'))
        self.check(lambda report=None, now=None: {'username': 'someone', 'priority': False})
        self.assertEqual(app.priority_status()[:2], (False, 'check'))
        self.assertIs(self.kept_on_disk()['supporter'], False)
        self.check(lambda report=None, now=None: {'username': 'someone', 'priority': True})
        self.assertIs(self.kept_on_disk()['supporter'], True)
        self.assertIsNone(self.kept_on_disk()['supporterUntil'])

    def test_a_refused_key_or_a_development_key_says_nothing(self):
        self.restart(entry(True))
        app.G.refused_key = KEY
        self.assertEqual(app.priority_status(), (None, None, None))
        app.G.refused_key = None
        with patch.object(app, 'DEV_KEY', 'd' * 40):
            self.assertEqual(app.priority_status(), (None, None, None))

    def test_the_job_log_says_where_it_came_from(self):
        at = calendar.timegm((2026, 12, 11, 22, 38, 0))
        with patch.object(time, 'time', return_value=at + DAY):
            self.restart(entry(True, at=at))
            self.assertEqual(app.account_line(), 'GarlicSaves account: Priority found, remembered from 2026-12-11 22:38 UTC '
                                                 'for this sign-in (no account check yet)')
        self.restart(entry(True, at=int(time.time()) - 8 * DAY))
        self.assertEqual(app.account_line(), 'GarlicSaves account: Priority not known for this sign-in (no account check yet)')


class Parsing(unittest.TestCase):
    def test_the_end_date_comes_with_priority_only(self):
        now = pr.NOW
        self.assertEqual(garlic.parse_account({'username': 'a', 'supporter': True, 'supporter_until': '2027-02-01T00:00:00Z'}, now),
                         {'username': 'a', 'priority': True, 'until': float(calendar.timegm((2027, 2, 1, 0, 0, 0)))})
        self.assertEqual(garlic.parse_account({'username': 'a', 'supporter': True, 'supporter_until': None}, now),
                         {'username': 'a', 'priority': True})
        self.assertEqual(garlic.parse_account({'username': 'a', 'supporter': False, 'supporter_until': '2099-01-01T00:00:00Z'}, now),
                         {'username': 'a', 'priority': False})
        self.assertEqual(garlic.parse_account({'username': 'a', 'supporter': True, 'supporter_until': '2001-01-01T00:00:00Z'}, now),
                         {'username': 'a', 'priority': False})
        base = {'status': 'authorized', 'worker_key': KEY, 'installation_id': 'inst-1', 'username': 'rv'}
        self.assertIsNone(garlic._credentials(base, 200)['until'])
        self.assertEqual(garlic._credentials(dict(base, supporter=True, supporter_until=4070908800), 200)['until'], 4070908800.0)


class Route(Base):
    STATS = {'ok': True, 'closed': True, 'cooldown': False, 'workers': 26, 'freeQueued': 53}

    def route(self, keep, stats=None):
        self.restart(keep)
        with patch.object(app.GARLIC_STATS, 'get', return_value=stats or self.STATS):
            return app.garlic_route(), app.garlic_usable()

    def test_routes(self):
        self.assertEqual(self.route(entry(True)), ('priority', True))               # remembered Priority: Priority
        self.assertEqual(self.route(entry(False)), (None, False))                   # remembered none: as before
        self.assertEqual(self.route(entry(True, at=int(time.time()) - 8 * DAY)), ('workers', False))   # not known
        self.assertEqual(self.route(entry(True), dict(self.STATS, workers=0)), (None, False))
        self.assertEqual(self.route(entry(True), dict(self.STATS, closed=False)), ('open', True))

    def test_the_line_and_the_race_use_it(self):
        self.restart(entry(True))
        self.assertIs(app.G.priority(), True)                                       # the Save Garage line's skip
        self.assertTrue(app.G._has_priority())


class First(unittest.TestCase):
    """FailoverGarlic._garlic_first: whether GarlicSaves gets the job first right after the backup did one."""

    def first(self, prio, up=None):
        calls = []

        def ask():
            calls.append(1)
            if isinstance(up, Exception):
                raise up
            return up
        r = garlic.FailoverGarlic(object(), object(), garlic_up=ask, priority=prio)
        return r._garlic_first(), len(calls)

    def test_who_goes_first(self):
        self.assertEqual(self.first(lambda: True, 'workers'), (True, 0))           # Priority: never asks the stats
        self.assertEqual(self.first(lambda: False, 'workers'), (False, 0))         # no Priority: as before
        self.assertEqual(self.first(lambda: False, 'open'), (False, 0))
        self.assertEqual(self.first(None, 'workers'), (False, 0))                  # an older caller: as before
        for up in ('workers', 'open', 'priority', True):
            self.assertEqual(self.first(lambda: None, up), (True, 1), up)          # not known, workers online
        for up in (None, False, 'nonsense', RuntimeError('stats')):
            self.assertEqual(self.first(lambda: None, up), (False, 1), up)         # not known, no workers or no stats
        self.assertEqual(self.first(lambda: 1 / 0, 'workers'), (False, 0))

    def test_its_answer_is_reused_for_up_every(self):
        calls = []
        r = garlic.FailoverGarlic(object(), object(), garlic_up=lambda: calls.append(1) or 'workers', priority=lambda: None)
        self.assertTrue(r._garlic_first())
        self.assertTrue(r._garlic_first())
        self.assertEqual(len(calls), 1)


K = gd.K


class Race(gd.Folder):
    """The race as 1.59.2's tests drive it (test_prioroute_160.Routing's helpers), right after the backup did a job
    (Garlic.queue_busy)."""
    router, run_encrypt, failed_first = pr.Routing.router, pr.Routing.run_encrypt, pr.Routing.failed_first

    def setUp(self):
        super().setUp()
        self.events = []

    def backup_first(self, priority, up):
        gs = gd.FakeGarlicSaves(lambda t: 'done')
        g = gd.fast(gs)
        g.set_queue_busy(True)
        relay = gd.BusyRelay(delay=30, state='idle')
        r = self.router(g, relay, up=up, priority=priority)
        self.assertIn(self.run_encrypt(r), (gd.IMAGE, gd.B_IMAGE))                # the first good result is used
        return relay.calls, gs.posts

    def test_who_goes_first(self):
        self.assertEqual(self.backup_first(lambda: True, lambda: 'priority'), (0, 1))     # Priority (fresh or remembered)
        self.assertEqual(self.backup_first(lambda: None, lambda: 'workers'), (0, 1))      # not known, workers online
        self.assertEqual(self.backup_first(lambda: None, lambda: 'open'), (0, 1))
        calls, _ = self.backup_first(lambda: None, lambda: None)                         # not known, no workers: as before
        self.assertEqual(calls, 1)
        calls, _ = self.backup_first(lambda: False, lambda: 'open')                      # no Priority: as before
        self.assertEqual(calls, 1)

    def test_not_known_still_falls_back_after_garlicsaves_fails(self):
        out, gs, r = self.failed_first(lambda: 'workers', 120 / K, priority=lambda: None)
        self.assertEqual(out, gd.B_IMAGE)                                            # the usual failover still works
        self.assertEqual(gs.posts, 1)
        self.assertNotIn('free queue', ' '.join(e for p, e in self.events))


class Page(unittest.TestCase):
    def test_every_new_text_in_14_languages(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in NEW_TEXTS:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn(chr(0x2014), d[k])
                self.assertNotIn(chr(0x2013), d[k])
                self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', d[k]), (code, k))
                self.assertNotRegex(d[k], re.compile(r'donate|buy|purchase|upgrade|https?:', re.I))
            self.assertNotIn(d['GarlicSaves is up, but very busy right now, so this request didn’t go through. Your account’s Priority still applies. That is on its side: your PS5, your network and Save Garage are fine. Your saves are safe on this computer.'],
                             d[NEW_TEXTS[0]], code)
        for k in NEW_TEXTS:
            self.assertIn(k.replace('{0}', '${when(g.priorityAt)}'), JS)
            self.assertNotIn(chr(0x2014), k)

    def test_wired(self):
        self.assertIn("const gsPrioUnknown = () => typeof S !== 'undefined' && S.state?.garlic?.prioritySource === 'unknown';", JS)
        self.assertIn("(gsPrio() ? 'prio' : gsPrioUnknown() ? 'up' : 'closed')", JS)       # the decrypting panel: no free queue
        self.assertIn('g.priority, g.prioritySource, g.priorityAt, g.inUse', JS)           # the Sign in step redraws for it

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_cards(self):
        stats = {'ok': True, 'closed': True, 'cooldown': False, 'reopenIn': 300, 'freeQueued': 53, 'workers': 26}
        out = pc.node("""const ST = %s;
          console.log(JSON.stringify([problemOf({code: 'garlic_unavailable'}, {garlicStats: ST, priority: null}),
            problemOf({code: 'garlic_unreachable'}, {garlicStats: {...ST, closed: false, cooldown: true}, priority: null}),
            problemOf({code: 'garlic_unavailable'}, {garlicStats: ST, priority: false}),
            problemOf({code: 'garlic_unavailable'}, {garlicStats: ST, priority: true}),
            problemOf({code: 'garlic_unavailable'}, {garlicStats: {...ST, closed: false}, priority: null}),
            problemOf({code: 'garlic_unavailable'}, {garlicStats: {...ST, workers: 0}, priority: null})]));""" % json.dumps(stats))
        unknown, paused, free, prio, open_, down = out
        for p in (unknown, paused):
            self.assertEqual(p['title'], 'GarlicSaves is very busy right now')
            self.assertEqual(p['why'], NEW_TEXTS[0])
            self.assertEqual(p['steps'], ['Wait a minute.', 'Try again.'])
            self.assertNotIn('free queue is closed', p['title'] + p['why'])
            self.assertNotIn('Priority', p['title'] + p['why'])
        self.assertEqual(free['title'], 'GarlicSaves is up, but its free queue is closed')      # no Priority: as before
        # Priority (pull request #357): the card for the request itself, never the free queue's state
        self.assertEqual(prio['title'], 'GarlicSaves is up, but this request failed')
        self.assertNotIn('free queue', prio['title'] + prio['why'])
        self.assertEqual(open_['title'], 'GarlicSaves is up, but this request failed')
        self.assertNotEqual(down['title'], 'GarlicSaves is very busy right now')

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_cards_from_the_state(self):
        stats = {'ok': True, 'closed': True, 'cooldown': False, 'freeQueued': 53, 'workers': 26}
        titles = []
        for g in ({'signedIn': True, 'priority': None, 'prioritySource': 'unknown'},
                  {'signedIn': True, 'priority': True, 'prioritySource': 'kept', 'priorityAt': 1797000000},
                  {'signedIn': True, 'priority': False, 'prioritySource': 'check'}):
            titles.append(pc.node("""const S = {state: {garlic: %s}};
              console.log(JSON.stringify(problemOf({code: 'garlic_unavailable'}, {garlicStats: %s}).title));""" % (json.dumps(g), json.dumps(stats))))
        self.assertEqual(titles, ['GarlicSaves is very busy right now', 'GarlicSaves is up, but this request failed',
                                  'GarlicSaves is up, but its free queue is closed'])     # Priority: pull request #357

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_show_details_says_where_it_came_from(self):
        fn = JS[JS.index('  function gsPrioFrom(g) {'):JS.index('  function viewSignin() {')]
        script = """const document = {documentElement: {lang: 'en-GB'}};
          %s
          console.log(JSON.stringify([gsPrioFrom({prioritySource: 'check'}), gsPrioFrom({prioritySource: 'kept', priorityAt: 1797028680}),
            gsPrioFrom({prioritySource: 'unknown'}), gsPrioFrom({prioritySource: null}), gsPrioFrom({})]));""" % fn
        res = nodescript.run(['node', '-e', script], capture_output=True, text=True, env=dict(os.environ, TZ='UTC'))
        self.assertEqual(res.returncode, 0, res.stderr)
        check, kept, unknown, none, empty = json.loads(res.stdout)
        self.assertEqual(check, NEW_TEXTS[1])
        self.assertTrue(kept.startswith('Priority status: remembered from '), kept)
        self.assertIn('2026', kept)
        self.assertEqual(unknown, NEW_TEXTS[3])
        self.assertEqual((none, empty), ('', ''))
        view = JS[JS.index('  function viewSignin() {'):JS.index('    const link = webLink(s.link);')]
        self.assertIn('${gsPrioFrom(g) ? `<p class="detail">${esc(gsPrioFrom(g))}</p>` : \'\'}', view)


if __name__ == '__main__':
    unittest.main()
