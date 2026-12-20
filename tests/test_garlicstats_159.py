# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.0: GarlicSaves' public stats (GET https://garlicsaves.com/api/v1/stats) in the waiting lines and the GarlicSaves
problem cards.

  * engine/garlicstats.py keeps only the fields the page uses, each checked (counts come as strings, fields may be
    missing), and never GarlicSaves' paid Priority queue;
  * it asks through Garlic._curl (curl, the app's User-Agent, no worker key, a 5 s limit), keeps an answer 30 s, sends
    one request at a time and backs off after a failure; a 429 there never becomes the sign-in's rate limit;
  * GET /api/garlic/stats answers the normalized subset;
  * the page says "GarlicSaves is up, but its free queue is closed" instead of "down" while workers are online, and down
    only with no worker online or no stats; it asks only from a waiting line or a GarlicSaves card, never on a timer;
  * every new text is in all 14 languages.

Nothing goes to the network: curl is faked."""
import json
import re
import shutil
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
import garlicstats  # noqa: E402
import test_problem_cards as pc  # noqa: E402
from test_retry_decrypt import request  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
GS_BLOCK = JS[JS.index('  // ---- GarlicSaves right now (1.59.0)'):JS.index('  function problemOf(err, ctx = {}) {')]
EM = chr(0x2014)     # the em dash
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

# GarlicSaves' answer of 11 Dec 2026, 19:23 UTC, as it came
SAMPLE = {"free_queue_closed": True, "free_queue_cooldown": False, "free_queue_reopen_in": 0, "free_queued": 12,
          "free_running": 0, "online_now": 945,
          "op_stats": [{"done": "1143987", "failed": "6073", "operation": "ppr_derive", "rate": "99%", "total": "1150118"},
                       {"done": "488358", "failed": "42330", "operation": "decrypt", "rate": "92%", "total": "533448"},
                       {"done": "345111", "failed": "22711", "operation": "encrypt", "rate": "93%", "total": "368936"},
                       {"done": "138980", "failed": "7288", "operation": "resign", "rate": "95%", "total": "147116"}],
          "priority_queued": 4, "priority_running": 3, "queued": 16,
          "stats": {"done": "2119261", "failed": "82517", "rate": "96%", "spm": 9.2, "total": "2206637", "total_display": "2.21M"},
          "timestamp": 1797017007, "total_users": 105462, "users_per_day": 7108.7, "wau": 49761, "weekly_jobs": 9695,
          "workers_online": 21}
FIELDS = {'ok', 'closed', 'cooldown', 'reopenIn', 'freeQueued', 'workers', 'queued', 'decryptRate', 'encryptRate', 'age'}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeG:
    """Garlic's curl: answers (status, headers, body) from `answers` in turn (an exception is raised), and notes each call."""
    server = 'https://garlic.invalid'

    def __init__(self, *answers, hold=None):
        self.answers, self.calls, self.hold = list(answers), [], hold

    def _curl(self, args, **kw):
        self.calls.append((args, kw))
        if self.hold is not None:
            self.hold.wait(5)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


def ok(body=SAMPLE):
    return 200, {'content-type': 'application/json'}, json.dumps(body).encode()


class Normalize(unittest.TestCase):
    def test_the_sample(self):
        self.assertEqual(garlicstats.normalize(SAMPLE), {
            'closed': True, 'cooldown': False, 'reopenIn': 0, 'freeQueued': 12, 'workers': 21, 'queued': 16,
            'decryptRate': 92, 'encryptRate': 93})

    def test_no_priority_and_nothing_else(self):
        out = garlicstats.normalize(SAMPLE)
        self.assertEqual(set(out), FIELDS - {'ok', 'age'})
        self.assertNotIn('riorit', json.dumps(out).lower())

    def test_missing_fields(self):
        out = garlicstats.normalize({'workers_online': 21})
        self.assertEqual(out['workers'], 21)
        self.assertEqual({k for k, v in out.items() if v is not None}, {'workers'})
        out = garlicstats.normalize({'free_queue_closed': False, 'op_stats': 'none'})
        self.assertIs(out['closed'], False)
        self.assertIsNone(out['decryptRate'])
        # nothing it can use: no answer at all
        for bad in ({}, [], 'up', None, {'online_now': 945}, {'free_queue_closed': 'yes', 'workers_online': 'many'}):
            self.assertIsNone(garlicstats.normalize(bad), bad)

    def test_strings_and_bad_values(self):
        out = garlicstats.normalize({'free_queue_closed': 1, 'workers_online': '21', 'free_queued': '1,204', 'queued': True,
                                     'free_queue_reopen_in': 172800, 'free_queue_cooldown': 'no',
                                     'op_stats': [{'operation': 'decrypt', 'done': '90', 'total': '100'},
                                                  {'operation': 'encrypt', 'rate': '140%'}, 'junk', {'rate': '5%'}]})
        self.assertEqual((out['closed'], out['workers'], out['freeQueued'], out['queued']), (True, 21, 1204, None))
        self.assertIsNone(out['reopenIn'])          # two days can't be seconds until it reopens
        self.assertIsNone(out['cooldown'])
        self.assertEqual(out['decryptRate'], 90)    # done / total when there is no rate
        self.assertIsNone(out['encryptRate'])       # over 100 %
        self.assertIsNone(garlicstats.normalize({'workers_online': -3, 'free_queue_closed': None}))


class CacheAndBackoff(unittest.TestCase):
    def test_kept_30_s(self):
        g, clock = FakeG(ok()), Clock()
        s = garlicstats.Stats(g, clock=clock)
        a = s.get()
        self.assertEqual(set(a), FIELDS)
        self.assertEqual((a['ok'], a['workers'], a['age']), (True, 21, 0))
        clock.t += 29
        b = s.get()
        self.assertEqual((len(g.calls), b['age']), (1, 29))
        clock.t += 2
        s.get()
        self.assertEqual(len(g.calls), 2)

    def test_the_request(self):
        g = FakeG(ok())
        garlicstats.Stats(g, clock=Clock()).get()
        args, kw = g.calls[0]
        self.assertEqual(args, ['https://garlic.invalid/api/v1/stats'])
        self.assertEqual((kw['key'], kw['timeout']), (False, 5))

    def test_one_request_at_a_time(self):
        hold = threading.Event()
        g = FakeG(ok(), hold=hold)
        s = garlicstats.Stats(g)
        got = []
        threads = [threading.Thread(target=lambda: got.append(s.get())) for _ in range(5)]
        for t in threads:
            t.start()
        hold.set()
        for t in threads:
            t.join(10)
        self.assertEqual(len(g.calls), 1)
        self.assertEqual([x['workers'] for x in got], [21] * 5)

    def test_backs_off_after_a_failure(self):
        g, clock = FakeG(garlic.NetworkError('network: no answer'), garlic.NetworkError('network: no answer'), ok()), Clock()
        s = garlicstats.Stats(g, clock=clock)
        self.assertEqual(s.get(), dict({k: None for k in FIELDS}, ok=False))
        clock.t += 29
        self.assertFalse(s.get()['ok'])
        self.assertEqual(len(g.calls), 1)               # still backing off: GarlicSaves isn't asked
        clock.t += 2
        self.assertFalse(s.get()['ok'])                 # the second failure
        self.assertEqual(len(g.calls), 2)
        clock.t += 59
        s.get()
        self.assertEqual(len(g.calls), 2)               # 60 s after a second failure
        clock.t += 2
        self.assertTrue(s.get()['ok'])
        self.assertEqual((len(g.calls), s.fails), (3, 0))

    def test_answers_that_fail(self):
        for a in ((503, {}, b'<html>'), (200, {}, b'not json'), (200, {}, b'{"online_now": 3}'), ValueError('boom')):
            s = garlicstats.Stats(FakeG(a), clock=Clock())
            self.assertFalse(s.get()['ok'], a)
            self.assertEqual(s.fails, 1)

    def test_a_429_isnt_the_sign_ins_limit(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        with patch.object(g, '_curl', return_value=(429, {'retry-after': '600'}, b'{}')):
            self.assertFalse(garlicstats.Stats(g).get()['ok'])
        self.assertFalse(g.limited())
        self.assertIsNone(g.health.state())

    def test_curl_as_every_garlicsaves_request(self):
        """Through Garlic._curl: the app's User-Agent, a 5 s limit, and never the worker key."""
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        g.user_agent = garlic.user_agent('1.59.0')
        seen = {}

        class R:
            returncode, stderr = 0, b''
            stdout = b'HTTP/2 200\r\ncontent-type: application/json\r\n\r\n' + json.dumps(SAMPLE).encode()

        def run(cmd, input=None, **kw):
            seen['cmd'], seen['input'], seen['timeout'] = cmd, input, kw.get('timeout')
            return R()
        with patch.object(garlic.subprocess, 'run', side_effect=run), patch.object(garlic, 'revoke_args', return_value=[]):
            out = garlicstats.Stats(g).get()
        self.assertEqual(out['workers'], 21)
        cmd = seen['cmd']
        self.assertEqual(cmd[cmd.index('-A') + 1], 'SaveGarage/1.59.0 (+https://github.com/NotHGM/save-garage)')
        self.assertEqual(cmd[cmd.index('-m') + 1], '5')
        self.assertEqual(cmd[-1], 'https://garlic.invalid/api/v1/stats')
        self.assertNotIn(b'X-Worker-Key', seen['input'])
        self.assertLessEqual(seen['timeout'], 10)


class Route(unittest.TestCase):
    def test_get_api_garlic_stats(self):
        s = garlicstats.Stats(FakeG(ok()), clock=Clock())
        with patch.object(app, 'GARLIC_STATS', s):
            code, body = request('GET', '/api/garlic/stats')
        self.assertEqual(code, 200)
        self.assertEqual(body, {'ok': True, 'closed': True, 'cooldown': False, 'reopenIn': 0, 'freeQueued': 12, 'workers': 21,
                                'queued': 16, 'decryptRate': 92, 'encryptRate': 93, 'age': 0})

    def test_failing(self):
        s = garlicstats.Stats(FakeG(garlic.NetworkError('network: no answer')), clock=Clock())
        with patch.object(app, 'GARLIC_STATS', s):
            code, body = request('GET', '/api/garlic/stats')
        self.assertEqual((code, body['ok'], body['workers']), (200, False, None))

    def test_documented(self):
        doc = (ROOT / 'docs' / 'API.md').read_text('utf-8')
        self.assertIn('GET /api/garlic/stats', doc)
        for f in FIELDS:
            self.assertIn('`%s`' % f, doc)


STATS = {'ok': True, 'closed': True, 'cooldown': False, 'reopenIn': 0, 'freeQueued': 12, 'workers': 21, 'queued': 16,
         'decryptRate': 92, 'encryptRate': 93, 'age': 0}


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Wording(unittest.TestCase):
    def cards(self, code, *stats, kind=None):
        return pc.node('const list = %s;\nconsole.log(JSON.stringify(list.map(g => problemOf({code: %s}, {garlicStats: g, kind: %s}))));'
                       % (json.dumps(stats), json.dumps(code), json.dumps(kind)))

    def test_closed_not_down(self):
        closed, open_, none, nostats = self.cards('garlic_unavailable', STATS, dict(STATS, closed=False), dict(STATS, workers=0), None)
        self.assertEqual(closed['title'], 'GarlicSaves is up, but its free queue is closed')
        self.assertIn('free queue isn’t taking new jobs', closed['why'])
        self.assertEqual(open_['title'], 'GarlicSaves is up, but this request failed')
        self.assertEqual(none['title'], 'GarlicSaves is down right now')         # down: no worker online
        self.assertEqual(none['live'], ['GarlicSaves right now:', 'no workers online'])
        self.assertEqual(nostats['title'], 'GarlicSaves is down right now')      # down: no stats, as before 1.59.0
        self.assertNotIn('live', nostats)
        self.assertEqual(closed['live'], ['GarlicSaves right now:', 'free queue closed', '12 waiting', '21 workers online'])

    def test_failed_stats_change_nothing(self):
        base, failed = self.cards('garlic_unavailable', None, dict({k: None for k in FIELDS}, ok=False))
        self.assertEqual(base, failed)
        signin, signin_failed = self.cards('signin_unreachable', None, {'ok': False}, kind='signin')
        self.assertEqual(signin, signin_failed)
        self.assertEqual(signin['title'], 'Can’t reach GarlicSaves')

    def test_no_answer(self):
        up, closed = self.cards('garlic_unreachable', dict(STATS, closed=False), STATS)
        self.assertEqual(up['title'], 'GarlicSaves is up, but this request got no answer')
        self.assertIn('this computer is online', up['why'])
        self.assertEqual(closed['title'], 'GarlicSaves is up, but its free queue is closed')

    def test_busy_cards_get_the_line_only(self):
        for code in ('key_service_busy', 'garlic_queue_cap', 'key_rate_limited', 'signin_unavailable'):
            base, live = self.cards(code, None, STATS)
            self.assertEqual(base['title'], live['title'], code)
            self.assertEqual(live['live'][1], 'free queue closed', code)
        other, = self.cards('pair_failed', STATS)
        self.assertNotIn('live', other)

    def test_the_line(self):
        out = pc.node("""const S = %s;
          console.log(JSON.stringify([gsParts({...S, reopenIn: 300}), gsParts({...S, reopenIn: 30}), gsParts({...S, closed: false, workers: 1}),
            gsParts({...S, closed: null, cooldown: true, freeQueued: null}), gsParts({ok: false}), gsParts(null),
            gsParts({...S, closed: false, reopenIn: 300}), problemCard({code: 'garlic_unavailable'}, {ctx: {garlicStats: S}})]));""" % json.dumps(STATS))
        self.assertEqual(out[0][-1], 'reopens in about 5 min')                       # seconds, as GarlicSaves gives them
        self.assertEqual(out[1][-1], 'reopens in under a minute')
        self.assertEqual(out[2], ['GarlicSaves right now:', 'free queue open', '12 waiting', '1 worker online'])
        self.assertEqual(out[3], ['GarlicSaves right now:', 'free queue paused', '21 workers online'])
        self.assertEqual((out[4], out[5]), ([], []))
        self.assertNotIn('reopens in about 5 min', out[6])                           # only while it is closed
        self.assertIn('<p class="pb-where gs-live"><span>GarlicSaves right now:</span> <span>free queue closed</span> · '
                      '<span>12 waiting</span> · <span>21 workers online</span></p>', out[7])


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageAsks(unittest.TestCase):
    def run_page(self, body):
        return pc.node("""let asked = [];
          globalThis.api = p => { asked.push(p); return globalThis.answer(); };
          const later = f => new Promise(r => setTimeout(() => r(f()), 5));
          """ + body)

    def test_once_per_30_s_and_shown(self):
        out = self.run_page("""globalThis.answer = () => Promise.resolve(%s);
          (async () => {
            const before = gsLine();
            gsWant(true); gsWant(false);
            const line = await later(() => gsLine());
            console.log(JSON.stringify({asked, before, line, card: problemOf({code: 'garlic_unavailable'}).title}));
          })();""" % json.dumps(STATS))
        self.assertEqual(out['asked'], ['/api/garlic/stats'])     # three wants, one request
        self.assertEqual(out['before'], '')                       # nothing until the answer is there
        self.assertIn('<span>21 workers online</span>', out['line'])
        self.assertEqual(out['card'], 'GarlicSaves is up, but its free queue is closed')

    def test_a_failure_shows_what_it_did_before(self):
        out = self.run_page("""globalThis.answer = () => Promise.reject(new Error('request_failed'));
          (async () => { gsWant(true); console.log(JSON.stringify({asked, line: await later(() => gsLine()),
            card: problemOf({code: 'garlic_unavailable'}).title})); })();""")
        self.assertEqual((out['line'], out['card']), ('', 'GarlicSaves is down right now'))

    def test_never_in_the_demo(self):
        out = self.run_page("""window.SG_DEMO = {note() {}}; globalThis.answer = () => Promise.resolve(%s);
          (async () => { gsWant(true); gsLine(); console.log(JSON.stringify({asked: await later(() => asked)})); })();""" % json.dumps(STATS))
        self.assertEqual(out['asked'], [])


class Load(unittest.TestCase):
    def test_asked_only_where_it_helps(self):
        self.assertEqual(len(re.findall(r"\(\s*'/api/garlic/stats", JS)), 1)   # gsWant is the only place that asks
        self.assertIn("api('/api/garlic/stats')", GS_BLOCK)
        self.assertNotRegex(GS_BLOCK, r'setInterval|setTimeout')         # never on a timer
        self.assertIn('if (window.SG_DEMO || GS.busy', GS_BLOCK)          # never in the savegarage.dev demo
        # a GarlicSaves problem card (problemCard, for GS_CODES only) ...
        self.assertEqual(JS.count('gsWant(true)'), 1)
        self.assertIn("if (GS_CODES.includes(p.code)) gsWant(true);", JS)
        # ... and the five waiting lines: GarlicSaves' queue, a save job queued 20 s or more, the Save Garage line, the
        # keys card of the Send back step (not for the user's own PS5), a save decrypting in the background (decinfo-159),
        # and a send-back waiting for GarlicSaves before its PS5 step (1.60.0, sendkeys-160)
        uses = [m.start() for m in re.finditer(r'gsLine\((?:\)|\'gs-live\'\))', JS)]
        self.assertEqual(len(uses), 6)
        where = [max(n for n in (JS.rfind(a, 0, u) for a in ('const queueBox = job =>', 'function cryptoLines(job)',
                                                              'const lineBox = job =>', 'function keyBusyCard(',
                                                              'function decDetails(s)', 'const keyGateBox = job =>')))
                 for u in uses]
        self.assertEqual(len(set(where)), 6)
        self.assertIn("const note = long ? `<div class=\"detail queue-note\">", JS)
        self.assertIn("${k.why === 'worker' ? '' : gsLine('gs-live')}", JS)
        # a view drawn once (the Sign in step's card, the Send back step's keys card) is drawn again when the line changes
        render = JS[JS.index('  function renderMain() {'):JS.index('    if (key === S.mainKey) return;')]
        self.assertIn("['signin', 'pair', 'download', 'send'].includes(view) ? gsParts(gsNow()).join('/') : ''", render)
        # an error card left open asks no longer than 10 minutes, and no more often than every 30 s
        self.assertIn('GS_EVERY = 30000, GS_ERROR_FOR = 600000', GS_BLOCK)

    def test_engine_never_asks_from_a_job(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        # 1.59.1: the page's route, and garlic_usable, asked only in the background while a save job waits on a busy
        # backup service (FailoverGarlic.garlic_up) or before a busy relay console is asked for keys: no job waits for it
        self.assertEqual(src.count('GARLIC_STATS.get()'), 2)
        # 1.60.0: garlic_route (its definition, garlic_usable's and two FailoverGarlics'); garlic_usable for the relay
        self.assertEqual(src.count('garlic_route()'), 2)
        self.assertEqual(src.count('garlic_up=garlic_route'), 2)
        self.assertEqual(src.count('garlic_usable'), 2)          # its definition and the relay'
        import garlic as g
        self.assertIn('threading.Thread(target=ask, daemon=True).start()',
                      Path(g.__file__).read_text('utf-8').split('def _garlic_looks_up(self):')[1].split('def _kept(')[0])
        self.assertEqual(garlicstats.CACHE_FOR, 30)
        self.assertEqual(garlicstats.TIMEOUT, 5)


def but_for_holders(src):
    """src without its comments and the words for an account that has Priority already (1.60.0, test_prioroute_160)."""
    import test_prioroute_160 as pr
    for t in sorted(pr.NEW_TEXTS + ('S.state?.garlic?.priority', "'priority': 'backPrio'"), key=len, reverse=True):
        # the texts, the flag they hang on, and the engine's stage for them
        src = src.replace(t, '')
    return '\n'.join(l for l in src.splitlines() if not l.lstrip().startswith(('//', '#')))


class NoPriority(unittest.TestCase):
    def test_never_named(self):
        # 1.60.0 (GitHub #344): only in the words for an account GarlicSaves says has Priority (gsPrio), never an offer
        self.assertNotIn('riorit', but_for_holders(GS_BLOCK).lower())
        self.assertNotIn('http', GS_BLOCK)                               # no link anywhere
        eng = (ROOT / 'engine' / 'garlicstats.py').read_text('utf-8')
        code = '\n'.join(l for l in eng.splitlines() if not l.lstrip().startswith('#'))
        self.assertNotIn("'priority", code)                              # only the docstring says it is left out
        import test_prioroute_160 as pr
        for d in LANGS.values():
            for k in TEXTS:
                if k not in pr.NEW_TEXTS:
                    self.assertNotIn('riorit', d[k].lower())


TEXTS = ['GarlicSaves right now:', 'free queue closed', 'free queue paused', 'free queue open', '{0} waiting',
         '{0} workers online', '{0} worker online', 'no workers online', 'reopens in under a minute', 'reopens in about {0} min']
TEXTS += re.findall(r"(?:title|why): '([^']+)'", GS_BLOCK) + re.findall(r"steps: \['([^']+)'", GS_BLOCK)


class Languages(unittest.TestCase):
    def test_every_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        self.assertGreaterEqual(len(TEXTS), 17)
        for code, d in LANGS.items():
            for t in TEXTS:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn(EM, d[t])
                self.assertEqual(sorted(re.findall(r'\{\d\}', t)), sorted(re.findall(r'\{\d\}', d[t])), (code, t))
                if 'GarlicSaves' in t:
                    self.assertIn('GarlicSaves', d[t], (code, t))

    def test_no_em_dash_in_the_code(self):
        self.assertNotIn(EM, GS_BLOCK)
        self.assertNotIn(EM, (ROOT / 'engine' / 'garlicstats.py').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
