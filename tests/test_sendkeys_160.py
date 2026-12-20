"""1.60.0 (sendkeys-160): a send-back waits for GarlicSaves BEFORE its PS5 step, and a PS5 that gave up on its keys gets a
card that says so.

Discord thread 1581188786333945888 (macOS, 1.59.x): the PS5 connected ("PS5 connected. Keep this page open."), Save
Garage waited in GarlicSaves' queue ("Your sign-in reached GarlicSaves' limit", "free queue closed · 26 workers online",
"Save Garage keeps waiting until you cancel"), the PS5 gave up on its Data Transfer screen after about 8 minutes
(NW-102254-4), and the send ended with a bare "key_rate_limited ... (no retry time given)". GarlicSaves finished a
ppr_derive job later, but a new try started over in the queue.

The facts these tests hold the code to:
  * transfer keys belong to one connection: each handshake brings 16 random bytes from the PS5 and 16 from this computer
    (vendor/poc/dt_source.py), so a job that finishes after its connection closed can't serve the next one, and no
    finished result can be loaded by hand;
  * the transfer code waits 30 s for each set of keys, the PS5 tries again by itself, and its Data Transfer screen gives
    up after about 8 minutes, while the queue-wait setting ("keeps waiting until you cancel") is Save Garage's own wait.

So, with fake GarlicSaves states (rate limited, free queue closed, free queue open, a job that finishes late):
  * key_service_state / key_service_check name a closed free queue (no Priority) and no workers online, so the Send back
    step keeps its delete step hidden then;
  * job_upload waits before the PS5 step (stage key_gate) while a key request couldn't go out at once, sends nothing
    meanwhile, starts the PS5 step once it can, and doesn't wait when a key fallback can give the keys;
  * a send whose key requests all came to nothing, or were rate limited, ends with send_keys_late, never the bare
    rate-limit card, and the next connection asks for its own keys.
Nothing goes to the network."""
import json
import os
import re
import shutil
import socket
import sys
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(HERE)]
import app  # noqa: E402
import garlic  # noqa: E402
import nodescript  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
CONSOLE = {'hostId': 'id', 'host': 'example', 'firmware': '0'}


def stats(closed=False, workers=26, age=3, reopen=None, ok=True, waiting=12):
    """GarlicSaves' public stats as garlicstats gives them (GARLIC_STATS.peek)."""
    return {'ok': ok, 'closed': closed, 'cooldown': False, 'reopenIn': reopen, 'freeQueued': waiting,
            'workers': workers, 'queued': None, 'decryptRate': None, 'encryptRate': None, 'age': age}


OPEN, CLOSED, DOWN = stats(), stats(closed=True, reopen=300), stats(workers=0)


class Base(unittest.TestCase):
    """GarlicSaves as nothing has been heard of it: no limit, no pause, no key timing, no stats, no fallback, waiting in
    its queue on (30 minutes), signed in. self.peek: the stats GARLIC_STATS.peek gives (one per call, the last kept)."""

    def setUp(self):
        self.peek = [stats(ok=False, age=None)]
        self.health = garlic.Health()
        self.ctx = [patch.object(app, 'LOCAL_WORKER', None), patch.object(app, 'OWN', None),
                    patch.dict(app.RELAY, {'r': None}), patch.object(app.G, 'health', self.health),
                    patch.object(app.G, 'limited_until', 0.0), patch.object(app.G, 'queue_wait', 30 * 60),
                    patch.object(app.G, 'reach_stats', None), patch.object(app.G, 'key', 'k' * 32),
                    patch.object(app.GARLIC_STATS, 'peek', self._peek),
                    patch.object(app, 'account_priority', lambda: False),
                    patch.object(app.G, 'reachable', side_effect=AssertionError('no probe expected'))]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])
        app.CANCEL.clear()
        self.addCleanup(app.CANCEL.clear)

    def _peek(self):
        return dict(self.peek.pop(0) if len(self.peek) > 1 else self.peek[0])


class TheFacts(unittest.TestCase):
    """What the send-back's keys are made from (vendor/poc), and how long each side waits."""
    SRC = (ROOT / 'vendor' / 'poc' / 'dt_source.py').read_text('utf-8')

    def test_each_connection_brings_fresh_values_from_both_ends(self):
        for fn in ('def serve_command(', 'def serve_data('):
            body = self.SRC[self.SRC.index(fn):self.SRC.index('derive_session(', self.SRC.index(fn))]
            self.assertIn('server_value = os.urandom(16)', body)         # this computer's half: new every connection
            self.assertIn('client_value = recv_exact(', body)            # the PS5's half: read from the connection
        client = (ROOT / 'vendor' / 'poc' / 'dt_ppr_client.py').read_text('utf-8')
        self.assertIn('sock.sendall(client_value + server_value)', client)    # both go to the oracle, the relay, GarlicSaves
        self.assertIn("'-F', 'client_value=' + client_hex, '-F', 'server_value=' + server_hex",
                      (ROOT / 'engine' / 'garlic.py').read_text('utf-8'))

    def test_the_transfer_code_waits_30_s_and_the_send_back_keeps_that(self):
        import poc.dt_ppr_client as ppr
        self.assertEqual(ppr.ORACLE_WAIT, 30)
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        upload = src[src.index('def job_upload('):src.index('# ---------------- HTTP ----------------')]
        self.assertNotIn('oracle_env()', upload)                           # DT_ORACLE_WAIT is a download's and a pairing's
        self.assertEqual(app.PS5_KEY_MINUTES, 8)
        self.assertIn('const PS5_KEY_MINUTES = 8;', JS)


class FakeGarlic:
    """GarlicSaves' side of the key relay. late: a job is still queued when its asker gives up and finishes after
    (as the player saw on GarlicSaves' site); otherwise the keys come at once. keys are made from the values asked
    for, so a key set can only fit the connection it was asked for."""

    def __init__(self, late=False):
        self.late, self.asked, self.finished_late = late, [], []
        self.health, self.limits = garlic.Health(), None

    def holds(self):
        return True

    def limited(self):
        return False

    def limit_left(self):
        return None

    @staticmethod
    def keys(client, server):
        import hashlib
        return hashlib.sha256((client + server).encode()).digest()[:40].ljust(40, b'\0')

    def derive(self, client, server, wanted=None, on_request=None, on_status=None, **kw):
        self.asked.append((client, server))
        if on_request:
            on_request()
        if self.late and len(self.asked) == 1:
            on_status(0, 'queued')
            while wanted():                      # queued until the transfer code stops waiting
                time.sleep(0.02)
            self.finished_late.append(self.keys(client, server))   # GarlicSaves finishes it anyway, later
            raise garlic.GarlicError('derive failed: timeout')
        on_status(0, 'done')
        return self.keys(client, server)


class ALateFinishIsForAClosedConnection(unittest.TestCase):
    def ask(self, relay, value, give_up=None):
        c = socket.create_connection(('127.0.0.1', relay.port), timeout=5)
        try:
            c.sendall(value)
            if give_up:
                time.sleep(give_up)
                return None
            got = b''
            while len(got) < 40:
                x = c.recv(40 - len(got))
                if not x:
                    break
                got += x
            return got
        finally:
            c.close()

    def test_the_next_connection_asks_for_its_own_keys(self):
        g = FakeGarlic(late=True)
        relay = garlic.OracleRelay(g)
        first, second = os.urandom(32), os.urandom(32)
        self.assertIsNone(self.ask(relay, first, give_up=0.3))           # the PS5 gave up: its connection closed
        deadline = time.monotonic() + 5
        while not g.finished_late and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(len(g.finished_late), 1)                          # GarlicSaves finished that job later
        got = self.ask(relay, second)
        while any(x.answered is None for x in relay.derivations.since(0)) and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(g.asked, [(first[:16].hex(), first[16:].hex()), (second[:16].hex(), second[16:].hex())])
        self.assertEqual(got, FakeGarlic.keys(second[:16].hex(), second[16:].hex()))
        self.assertNotEqual(got, g.finished_late[0])                       # the late keys fit only the closed connection
        d = relay.derivations.since(0)
        self.assertEqual([x.answered for x in d], [False, True])


class KeyServiceNamesTheFreeQueue(Base):
    def test_open_queue_is_ready(self):
        self.peek = [OPEN]
        self.assertEqual(app.key_service_state(), {'ready': True, 'why': None, 'seconds': None})

    def test_closed_queue_without_priority(self):
        self.peek = [CLOSED]
        self.assertEqual(app.key_service_state(), {'ready': False, 'why': 'closed', 'seconds': 297})

    def test_closed_queue_with_priority_not_known_is_busy_without_naming_the_queue(self):
        self.peek = [CLOSED]
        with patch.object(app, 'account_priority', lambda: None):
            self.assertEqual(app.key_service_state()['why'], 'busy')

    def test_an_account_with_priority_isnt_held_by_the_free_queue(self):
        self.peek = [CLOSED]
        with patch.object(app, 'account_priority', lambda: True):
            self.assertTrue(app.key_service_state()['ready'])

    def test_no_workers_online(self):
        self.peek = [DOWN]
        self.assertEqual(app.key_service_state()['why'], 'down')

    def test_old_or_missing_stats_say_nothing(self):
        for d in (stats(closed=True, age=app.KEY_STATS_FRESH + 1), stats(ok=False, age=None)):
            self.peek = [d]
            self.assertTrue(app.key_service_state()['ready'])

    def test_a_fallback_that_can_give_keys_is_ready(self):
        self.peek = [CLOSED]
        with patch.object(app, 'key_fallback_ready', return_value=True):
            self.assertTrue(app.key_service_state()['ready'])

    def test_the_rate_limit_comes_first(self):
        self.peek = [CLOSED]
        with patch.object(app.G, 'limited_until', time.monotonic() + 60):
            self.assertEqual(app.key_service_state()['why'], 'limited')

    def test_the_key_check_reads_the_stats_its_probe_got(self):
        body = json.dumps({'free_queue_closed': True, 'free_queue_cooldown': False, 'workers_online': 26,
                           'free_queue_reopen_in': 120}).encode()

        def probe():
            app.G.reach_stats = (time.monotonic(), body)
            return True
        with patch.object(app.G, 'reachable', side_effect=probe):
            st = app.key_service_check()
        self.assertEqual((st['ready'], st['why']), (False, 'closed'))
        self.assertEqual(app.garlic_stats_known()['workers'], 26)
        with patch.object(app.G, 'reachable', side_effect=probe), patch.object(app, 'account_priority', lambda: True):
            self.assertTrue(app.key_service_check()['ready'])

    def test_the_page_hides_the_delete_step_then(self):
        self.peek = [CLOSED]
        with patch.object(app, 'same_subnet', return_value=True):
            self.assertEqual(app.public_state()['keyService']['why'], 'closed')
        self.assertIn("uploading || keyBlock(st) || !S.keyCheck?.done || st.backupReady !== true || !prepReady(st) ? '' : sendSafeNotice()", JS)


class TheGate(Base):
    """key_gate_wait on its own: what it waits for, what it sends (nothing), and when it lets the PS5 step start."""

    def setUp(self):
        super().setUp()
        self.ctx2 = [patch.object(app, 'KEY_GATE_EVERY', 0.01), patch.object(app, 'KEY_GATE_PROBE', 3600),
                     patch.dict(app.JOB, {'log': [], 'stage': None}), patch.object(app, 'stage', wraps=app.stage)]
        for c in self.ctx2:
            c.__enter__()
        self.stage = app.stage
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx2)])

    def logs(self):
        return [x['m'] for x in app.JOB['log']]

    def test_open_queue_goes_at_once(self):
        self.peek = [OPEN]
        self.assertEqual(app.key_gate_wait(), 0.0)
        self.stage.assert_not_called()

    def test_closed_queue_waits_until_it_opens(self):
        self.peek = [CLOSED] * 5 + [OPEN]
        waited = app.key_gate_wait()
        self.assertGreater(waited, 0)
        self.assertEqual([c.args for c in self.stage.call_args_list], [('key_gate',), ('preparing',)])
        self.assertNotIn('keyGate', app.JOB)
        self.assertTrue(any("GarlicSaves' free queue is closed" in m and 'about 8 minutes' in m for m in self.logs()))
        self.assertTrue(any(m.startswith('GarlicSaves can take a key request at once now') for m in self.logs()))

    def test_the_page_sees_why_and_how_long(self):
        self.peek = [CLOSED]
        seen = {}

        def look():
            with patch.object(app, 'same_subnet', return_value=True):
                job = app.public_state()['job']
            seen.update(stage=job['stage'], gate=job.get('keyGate'))
            app.CANCEL.set()
        threading.Timer(0.2, look).start()
        with self.assertRaises(app.Fail) as ctx:
            app.key_gate_wait()
        self.assertEqual(ctx.exception.code, 'cancelled')
        self.assertEqual(seen['stage'], 'key_gate')
        self.assertEqual((seen['gate']['why'], seen['gate']['seconds'], seen['gate']['limit']), ('closed', 297, None))   # no limit, the default (nolimit-161)
        self.assertIsInstance(seen['gate']['waited'], int)
        self.assertNotIn('since', seen['gate'])

    def test_a_rate_limit_is_waited_out(self):
        self.peek = [OPEN]
        with patch.object(app.G, 'limited_until', time.monotonic() + 0.3):
            t0 = time.monotonic()
            app.key_gate_wait()
            self.assertGreaterEqual(time.monotonic() - t0, 0.25)
        self.assertTrue(any("this sign-in reached GarlicSaves' limit" in m for m in self.logs()))

    def test_a_fallback_means_no_wait(self):
        self.peek = [CLOSED]
        with patch.object(app, 'key_fallback_ready', return_value=True):
            self.assertEqual(app.key_gate_wait(), 0.0)
        self.stage.assert_not_called()

    def test_with_waiting_off_it_refuses_as_before(self):
        self.peek = [CLOSED]
        with patch.object(app.G, 'queue_wait', 0), self.assertRaises(app.Fail) as ctx:
            app.key_gate_wait()
        self.assertEqual((ctx.exception.code, ctx.exception.detail), ('key_service_busy', 'closed 297 s'))

    def test_the_queue_wait_setting_caps_it(self):
        self.peek = [CLOSED]
        with patch.object(app.G, 'queue_wait', 0.1), self.assertRaises(app.Fail) as ctx:
            app.key_gate_wait()
        self.assertEqual(ctx.exception.code, 'key_gate_cap')
        self.assertIn("the PS5 step didn't start", ctx.exception.detail)

    def test_old_stats_are_read_once_first_and_then_every_probe(self):
        self.peek = [stats(ok=False, age=None)]
        calls = []

        def probe():
            calls.append(1)
            body = {'free_queue_closed': len(calls) < 3, 'workers_online': 26}
            app.G.reach_stats = (time.monotonic(), json.dumps(body).encode())
            return True
        with patch.object(app.G, 'reachable', side_effect=probe), patch.object(app, 'KEY_GATE_PROBE', 0.05):
            app.key_gate_wait()
        self.assertEqual(len(calls), 3)                     # once before, then until it read the queue open

    def test_an_unreachable_garlicsaves_is_waited_out_too(self):
        self.peek = [CLOSED]
        answers = iter([False, False])

        def probe():
            ok = next(answers, True)
            if ok:
                app.G.reach_stats = (time.monotonic(), json.dumps({'free_queue_closed': False, 'workers_online': 3}).encode())
            return ok
        self.peek = [stats(closed=True, age=app.KEY_STATS_FRESH + 5)]
        with patch.object(app.G, 'reachable', side_effect=probe), patch.object(app, 'KEY_GATE_PROBE', 0.02):
            app.key_gate_wait()
        self.assertTrue(any("GarlicSaves can't be reached" in m for m in self.logs()))


def blocking(lines, release):
    """The transfer tool's output: these lines, then nothing until release is set (the PS5 stopped trying)."""
    yield from lines
    release.wait(10)


class Harness(Base):
    """job_upload over the transfer tool's lines with GarlicSaves faked (tests/test_sendback_success.py's way)."""

    def send(self, lines, relay=None, extra=()):
        manifest = {'1': {'files': [{'path': 'save0', 'size': 8}, {'path': 'save1', 'size': 8}]}}
        with TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            (upload / 'generated-upload-manifest.json').write_text(json.dumps(manifest))
            state = {'session': directory, 'console': CONSOLE, 'title': 'game', 'slots': [],
                     'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB, {'log': [], 'kind': 'upload', 'status': 'running'}))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'remember_recovery'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'relay', return_value=relay or MagicMock()))
            stack.enter_context(patch.object(app, 'source_snapshot', return_value=Path(directory)))
            stack.enter_context(patch.object(app, 'KEY_GATE_EVERY', 0.01))
            for c in extra:
                stack.enter_context(c)
            self.spawned = []

            def spawn(*a, **kw):
                self.spawned.append(dict(app.JOB))
                return SimpleNamespace(stdout=lines)
            stack.enter_context(patch.object(app, 'spawn', side_effect=spawn))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            error = None
            try:
                app.job_upload()
            except app.Fail as e:
                error = e
            logs = [x['m'] for x in app.JOB['log']]
        return [c.args[0] for c in stages.call_args_list], logs, error


class TheSendBackWaitsBeforeThePS5Step(Harness):
    def test_closed_queue_then_open(self):
        self.peek = [CLOSED] * 6 + [OPEN]
        stages, logs, error = self.send(['[tcp] connection from (\'192.0.2.2\', 50000)'])
        self.assertEqual(error.code, 'upload_failed')                        # the lines end there: not this test's point
        self.assertLess(stages.index('key_gate'), stages.index('waiting_console'))
        self.assertEqual(len(self.spawned), 1)
        self.assertEqual(self.spawned[0]['stage'], 'preparing')             # the PS5 step began after the wait
        self.assertNotIn('keyGate', self.spawned[0])

    def test_nothing_is_started_on_the_ps5_side_while_it_waits(self):
        self.peek = [CLOSED]
        threading.Timer(0.3, app.CANCEL.set).start()
        stages, logs, error = self.send([])
        self.assertEqual(error.code, 'cancelled')
        self.assertEqual(self.spawned, [])
        self.assertNotIn('waiting_console', stages)

    def test_a_rate_limited_sign_in_isnt_refused_at_the_start_any_more(self):
        self.peek = [OPEN]
        with patch.object(app.G, 'limited_until', time.monotonic() + 0.2):
            stages, logs, error = self.send([])
        self.assertIn('key_gate', stages)
        self.assertEqual(len(self.spawned), 1)

    def test_open_queue_doesnt_wait(self):
        self.peek = [OPEN]
        stages, logs, error = self.send([])
        self.assertNotIn('key_gate', stages)
        self.assertEqual(len(self.spawned), 1)

    def test_the_backup_service_means_no_wait(self):
        self.peek = [CLOSED]
        with patch.object(app, 'key_fallback_ready', return_value=True):
            stages, logs, error = self.send([])
        self.assertNotIn('key_gate', stages)
        self.assertEqual(len(self.spawned), 1)


class FakeRelay:
    """The key relay as job_upload reads it: its port and its derivations."""

    def __init__(self):
        self.port = 1
        self.derivations = garlic.Derivations()

    def asked(self, *statuses, answered=False, retry_after=None):
        d = self.derivations.start()
        for n, s in enumerate(statuses):
            d.sent()
            d.saw(n, s, retry_after)
        d.end(answered)
        return d


class APS5ThatGaveUpOnItsKeys(Harness):
    TRY = ["[tcp] connection from ('192.0.2.2', 50000)", '[cmd] session ended: connection closed']

    def test_keys_that_never_came_end_with_the_clear_card(self):
        r = FakeRelay()
        release = threading.Event()
        self.addCleanup(release.set)
        self.peek = [OPEN]

        def lines():
            for _ in range(3):                      # three tries of the PS5, each a new job that only queued
                r.asked('queued')
                yield from self.TRY
            release.wait(10)                        # then the PS5 gave up: nothing more comes from it
        stages, logs, error = self.send(lines(), relay=r, extra=[patch.object(app, 'KEYS_GAVE_UP', 0.3)])
        self.assertEqual(error.code, 'send_keys_late')
        self.assertIn('no worker free', error.detail)
        self.assertTrue(any("no transfer keys came for any of the PS5's 3 tries" in m for m in logs))

    def test_a_rate_limit_is_the_clear_card_not_the_bare_one(self):
        r = FakeRelay()
        self.peek = [OPEN]

        def lines():
            r.asked('queued')
            yield self.TRY[0]
            r.asked('rate_limited')                 # "Key service: rate limited by GarlicSaves (no retry time given)"
            yield self.TRY[1]
        stages, logs, error = self.send(lines(), relay=r)
        self.assertEqual(error.code, 'send_keys_late')
        self.assertEqual(error.detail, 'Key service: rate limited by GarlicSaves (no retry time given)')

    def test_keys_that_came_once_are_no_give_up(self):
        r = FakeRelay()
        release = threading.Event()
        self.addCleanup(release.set)
        self.peek = [OPEN]

        def lines():
            r.asked('done', answered=True)
            yield self.TRY[0]
            r.asked('queued')
            yield self.TRY[1]
            release.wait(0.6)
        stages, logs, error = self.send(lines(), relay=r, extra=[patch.object(app, 'KEYS_GAVE_UP', 0.2)])
        self.assertNotEqual(error.code, 'send_keys_late')

    def test_pairing_keeps_its_own_code(self):
        r = FakeRelay()
        r.asked('rate_limited')
        with patch.object(app, 'relay', return_value=r), self.assertRaises(app.Fail) as ctx:
            app.refused_key_request(0)
        self.assertEqual(ctx.exception.code, 'key_rate_limited')
        with patch.object(app, 'relay', return_value=r), self.assertRaises(app.Fail) as ctx:
            app.refused_key_request(0, upload=True)
        self.assertEqual(ctx.exception.code, 'send_keys_late')
        self.assertEqual(app.TURN_OUTCOMES['send_keys_late'], 'timeout')


STUBS = r"""
const window = {}, document = {};
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = id => `<svg data-i="${id}"></svg>`, sign = k => `<svg data-sign="${k}"></svg>`, $$ = () => [], toast = () => {}, motionOK = () => false;
const PS5_TRANSFER = 'Settings, then System, then System Software, then Data Transfer';
const helpLink = (g, e, t) => `<button>${t}</button>`;
const guideLink = (topic, text = 'Read more on savegarage.dev') => `<a>${text}</a>`;
const HELP_ERR = {}, GUIDE_ERR = {};
const badRequestMessage = (part, field) => '';
"""


def between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class TheCards(unittest.TestCase):
    def node(self, body):
        script = STUBS + between(JS, '  // GarlicSaves limits the jobs it takes', '  const IPV4_KEY') + '\n' + body
        out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr[-2000:])
        return json.loads(out.stdout)

    def test_send_keys_late_says_what_happened_and_never_to_delete(self):
        p = self.node("console.log(JSON.stringify(problemOf({code: 'send_keys_late'}, {kind: 'upload', garlicStats: null})));")
        self.assertEqual(p['title'], 'GarlicSaves couldn’t send the keys in time')
        self.assertIn('about 8 minutes', p['why'])
        self.assertIn('every connection with the PS5 needs keys of its own', p['why'])
        self.assertIn('Your save is safe on this computer.', p['why'])
        self.assertEqual(p['steps'][0], 'Don’t delete anything more on your PS5.')
        flat = json.dumps(p)
        self.assertNotRegex(flat, r'Delete (it|the|your)')
        self.assertNotIn('Priority', flat)
        self.assertEqual(p['fix'], {'act': 'upload', 'label': 'Send again'})     # a send-back's Try again

    def test_the_gate_cap_card(self):
        p = self.node("console.log(JSON.stringify(problemOf({code: 'key_gate_cap'}, {kind: 'upload', garlicStats: null})));")
        self.assertIn("the PS5 step didn’t start", p['why'])
        self.assertEqual(p['steps'][0], 'Don’t delete anything more on your PS5.')

    def test_the_page_parts(self):
        self.assertIn("key_gate: 'Waiting for GarlicSaves before we start the PS5 step'", JS)
        why = between(JS, '  const KEY_GATE_WHY = {', '};')
        for w in app.KEY_GATE_WAITS:
            self.assertIn(w + ':', why)
        self.assertIn("'line_wait', 'key_gate'].includes(job.stage)", JS)          # Cancel while it waits
        self.assertIn('${keyGateBox(job)}', JS)
        queue = between(JS, '  const queueBox = job => {', '  };')
        self.assertIn("job.kind === 'upload' ? `<div class=\"detail\">Your PS5 waits only about ${PS5_KEY_MINUTES} minutes", queue)
        # the engine waits these out by itself, so Send it again after a failed send isn't greyed out by them
        self.assertEqual(set(re.findall(r"'(\w+)'", between(JS, 'const KEY_GATE_WAITS = [', '];'))),
                         set(app.KEY_GATE_WAITS) - {'unreachable'})

    # the page's new words (dev_scratch/i18n/delta_160_sendkeys.py puts them in every language)
    NEW = ('Waiting for GarlicSaves before we start the PS5 step',
           'GarlicSaves couldn’t send the transfer keys while your PS5 waited for them: it is very busy, or your sign-in reached its limit. A PS5 waits only about {0} minutes on its Data Transfer screen, and keys that come later can’t be used, because every connection with the PS5 needs keys of its own. Your save is safe on this computer.',
           'Save Garage waited for GarlicSaves for as long as your setting allows, and GarlicSaves still couldn’t send transfer keys right away, so the PS5 step didn’t start. Your save is safe on this computer.',
           'GarlicSaves couldn’t send the keys in time', 'Don’t delete anything more on your PS5.', 'Send it again when you’re ready.',
           'Save Garage now waits until GarlicSaves can send the keys right away, and only then tells you to start Data Transfer on the PS5.',
           'If GarlicSaves stays busy, try again later, when its free queue is open.', 'GarlicSaves didn’t free up in time',
           'GarlicSaves’ free queue is closed right now', 'GarlicSaves has no workers online',
           'A PS5 waits only about {0} minutes for its transfer keys, and GarlicSaves can’t send them right away now. Save Garage shows the delete step once it can.',
           'Your sign-in reached GarlicSaves’ limit for now. It lifts by itself.',
           'GarlicSaves’ free queue is closed right now, so a key request would only wait in it.',
           'GarlicSaves is very busy right now, so a key request would only wait in its queue.',
           'GarlicSaves has no workers online right now.', 'Save Garage can’t reach GarlicSaves right now.',
           'Don’t start Data Transfer on your PS5 yet.',
           'Your PS5 waits only about {0} minutes for its transfer keys, so Save Garage starts the PS5 step once GarlicSaves can send them right away. It tells you when.',
           'Your saves are safe on this computer. Don’t delete anything more on your PS5 while you wait.',
           'Your PS5 waits only about {0} minutes on its Data Transfer screen. If GarlicSaves can’t send the keys by then, the PS5 stops, and Save Garage then tells you what to do next.')

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for k in self.NEW:
            self.assertIn(k.replace('{0}', '${PS5_KEY_MINUTES}'), JS)
            self.assertNotIn('\u2014', k)
            for code, d in LANGS.items():
                self.assertTrue(d.get(k, '').strip(), (code, k[:50]))
                self.assertNotIn('\u2014', d[k])
                self.assertEqual(sorted(re.findall(r'\{\d\}', k)), sorted(re.findall(r'\{\d\}', d[k])), (code, k[:50]))
                self.assertNotRegex(d[k], r'(?i)priorit')


if __name__ == '__main__':
    unittest.main()
