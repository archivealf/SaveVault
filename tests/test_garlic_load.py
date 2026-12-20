"""How much Save Garage asks of GarlicSaves (30 Nov: GarlicSaves overloaded, issues #48 and #49).

A set of transfer keys is one ppr_derive job, and at most one more: GarlicSaves gives its queued jobs to workers oldest
first and can't call a job off, so a second request while the first is still queued would only wait behind it and later
cost a worker for keys nobody waits for. A second request goes out only when the first is slow on its worker or ended
without keys. Asking stops when the transfer code stops waiting. A decrypt's status is checked less often the longer it
waits. After two busy derivations in a row the relay asks nothing for a while. The status pill's health comes from
these timings only.

GarlicSaves is faked in Garlic._curl's place; every wait is scaled down. Nothing goes to the network."""
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import garlic

KEYS = {'key1': '11' * 16, 'key2': '22' * 16, 'nonce1': '33' * 4, 'nonce2': '44' * 4}
SCALE = dict(HEDGE_AFTER=0.3, HEDGE_LAST=0.9, RETRY_AFTER=0.15, POLL=0.03, TICK=0.01, ANSWER=0.2, RESEND_AFTER=0.02)


def ok(obj, status=200):
    import json
    return status, {'content-type': 'application/json'}, json.dumps(obj).encode()


class FakeGarlicSaves:
    """Stands in for curl. plans: one per ppr_derive job in the order they are sent, a function of the seconds since that
    job was made giving its status, or 'down' (the request itself gets HTTP 503), or 'limit' (HTTP 429), or 'hang'
    (the request itself gets no answer: NetworkError, and its time limit is kept in self.limits), or ('slow', s, plan)
    (the request is answered after s seconds, then goes as plan). A status check that raises NetworkError is planned
    with the status 'silent'."""

    def __init__(self, *plans):
        self.plans, self.jobs, self.posts, self.checks, self.results = list(plans), {}, 0, 0, 0
        self.limits = []
        self.lock = threading.Lock()

    def __call__(self, args, timeout=320, key=True, data=None):
        url = args[-1] if not args[-1].startswith('-') else args[-2]
        if args[:2] == ['-X', 'POST']:
            with self.lock:
                self.posts += 1
                plan = self.plans.pop(0) if self.plans else (lambda t: 'queued')
                self.limits.append(timeout)
            if isinstance(plan, tuple):         # ('slow', seconds, plan): answered late
                time.sleep(plan[1])
                plan = plan[2]
        with self.lock:
            if args[:2] == ['-X', 'POST']:
                if plan == 'hang':
                    raise garlic.NetworkError('network: curl: (28) timed out')
                if plan == 'down':
                    return 503, {'content-type': 'text/html'}, b'<html>503</html>'
                if plan == 'limit':
                    return 429, {'retry-after': '60', 'content-type': 'application/json'}, b'{}'
                jid = 'j%d' % len(self.jobs)
                self.jobs[jid] = (time.monotonic(), plan)
                return ok({'job_id': jid, 'status': 'queued'}, 201)
            jid = url.split('/api/v1/jobs/')[1].split('/')[0]
            made, plan = self.jobs[jid]
            if url.endswith('/result'):
                self.results += 1
                return ok(KEYS)
            self.checks += 1
            status = plan(time.monotonic() - made)
        if status == 'silent':
            raise garlic.NetworkError('network: curl: (28) timed out')
        return ok({'status': status})


def after(seconds, then='done', before='queued'):
    return lambda t: then if t >= seconds else before


class Derive(unittest.TestCase):
    def setUp(self):
        self.g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        scale = patch.multiple(garlic.Garlic, **SCALE)
        scale.start()
        self.addCleanup(scale.stop)

    def derive(self, *plans, timeout=1.5, wanted=None):
        fake = FakeGarlicSaves(*plans)
        self.g._curl = fake
        seen = []
        t0 = time.monotonic()
        try:
            out = self.g.derive('00' * 16, '11' * 16, timeout=timeout, wanted=wanted,
                                on_status=lambda n, s, r: seen.append((n, s)))
        except garlic.GarlicError as e:
            out = e
        return out, fake, seen, time.monotonic() - t0

    def test_keys_that_come_quickly_take_one_job(self):
        out, fake, seen, secs = self.derive(after(0.05))
        self.assertEqual(out, bytes.fromhex(KEYS['key1'] + KEYS['key2'] + KEYS['nonce1'] + KEYS['nonce2']))
        self.assertEqual((fake.posts, fake.results), (1, 1))
        self.assertLess(secs, 0.5)

    def test_no_second_request_while_the_first_is_queued(self):
        out, fake, seen, secs = self.derive(lambda t: 'queued')     # no worker free for the whole wait
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertEqual(fake.posts, 1)                             # before 1.37.2: three, at 0, 7 and 14 s
        self.assertGreaterEqual(secs, 1.4)
        self.assertEqual({s for n, s in seen}, {'queued'})

    def test_a_slow_worker_gets_one_second_request(self):
        out, fake, seen, secs = self.derive(lambda t: 'running', after(0.05))
        self.assertIsInstance(out, bytes)
        self.assertEqual(fake.posts, 2)
        self.assertGreaterEqual(secs, SCALE['HEDGE_AFTER'])         # only after the first ran that long on its worker

    def test_never_more_than_two(self):
        out, fake, seen, secs = self.derive(lambda t: 'running', lambda t: 'running', lambda t: 'running')
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertEqual(fake.posts, 2)

    def test_no_second_request_once_it_could_not_come_in_time(self):
        out, fake, seen, secs = self.derive(after(1.0, 'running'))  # on a worker only after HEDGE_LAST
        self.assertEqual(fake.posts, 1)

    def test_a_request_without_an_answer_is_sent_once_more(self):
        out, fake, seen, secs = self.derive('down', after(0.05))
        self.assertIsInstance(out, bytes)
        self.assertEqual(fake.posts, 2)
        self.assertGreaterEqual(secs, SCALE['RETRY_AFTER'])

    def test_requests_without_any_answer_are_sent_again_and_do_not_use_up_the_two(self):
        # 6 Dec: GarlicSaves left about half of all requests unanswered; one silent request used to take the whole 30 s
        out, fake, seen, secs = self.derive('hang', 'hang', after(0.05))
        self.assertIsInstance(out, bytes)
        self.assertEqual(fake.posts, 3)                             # two silent, then one that is answered
        self.assertTrue(all(limit - 10 <= 1.5 for limit in fake.limits), fake.limits)  # never outlasts the derivation

    def test_a_request_answered_late_is_used_not_dropped(self):
        # a request slower than ANSWER may have made a job: it stays open, and its job gives the keys
        out, fake, seen, secs = self.derive(('slow', 0.35, after(0.0)), lambda t: 'queued')
        self.assertIsInstance(out, bytes)
        self.assertEqual(fake.posts, 2)                             # sent again after ANSWER, as for no answer at all
        self.assertIn((0, 'done'), seen)                            # the keys came from the first, late request
        self.assertGreaterEqual(secs, 0.35)

    def test_once_garlicsaves_answers_every_request_counts(self):
        # an open request may be in the queue: after an answer, silent requests are not replaced any more
        out, fake, seen, secs = self.derive(('slow', 1.4, lambda t: 'queued'), lambda t: 'running', after(0.05))
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertEqual(fake.posts, 2)                             # no hedge for the slow worker: that would be a third

    def test_no_request_is_sent_again_too_late_for_its_keys(self):
        for plan in (('slow', 1.0, lambda t: 'queued'), ('slow', 0.2, 'hang')):   # still open, or no answer at all
            out, fake, seen, secs = self.derive(plan, timeout=0.35)
            self.assertEqual(fake.posts, 1)                         # silent at 0.2 s, with 0.15 s left: not sent again

    def test_silent_requests_are_replaced_only_so_often(self):
        out, fake, seen, secs = self.derive(*['hang'] * 12)
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertEqual(fake.posts, garlic.Garlic.SILENT + garlic.Garlic.HEDGES)
        self.assertLess(secs, 1.0)

    def test_an_error_answer_still_counts_and_waits(self):
        out, fake, seen, secs = self.derive('down', 'down', after(0.05))
        self.assertIsInstance(out, garlic.GarlicError)              # HTTP 503 is an answer: two requests, as before
        self.assertEqual(fake.posts, 2)

    def test_it_ends_when_nothing_more_may_go_out(self):
        out, fake, seen, secs = self.derive('down', 'down')
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertEqual(fake.posts, 2)
        self.assertLess(secs, 1.0)                                  # not the whole 1.5 s

    def test_a_status_check_without_an_answer_does_not_end_the_request(self):
        plan = lambda t: 'silent' if t < 0.1 else 'done'
        out, fake, seen, secs = self.derive(plan)
        self.assertIsInstance(out, bytes)
        self.assertEqual(fake.posts, 1)
        self.assertIn((0, 'network'), seen)

    def test_asking_stops_when_nobody_waits(self):
        gone = time.monotonic() + 0.2
        out, fake, seen, secs = self.derive(lambda t: 'queued', wanted=lambda: time.monotonic() < gone)
        self.assertIsInstance(out, garlic.GarlicError)
        self.assertLess(secs, 0.5)
        checks = fake.checks
        time.sleep(0.15)
        self.assertEqual(fake.checks, checks)                       # no request goes on asking

    def test_a_refusal_ends_it_at_once(self):
        out, fake, seen, secs = self.derive('limit')
        self.assertIsInstance(out, garlic.RateLimited)
        self.assertEqual(fake.posts, 1)
        self.assertTrue(self.g.limited())
        self.assertLess(secs, 0.5)

    def test_checks_are_no_faster_than_poll(self):
        out, fake, seen, secs = self.derive(lambda t: 'queued', timeout=0.6)
        self.assertLessEqual(fake.checks, 0.6 / SCALE['POLL'] + 2)


class JobChecks(unittest.TestCase):
    def test_less_often_the_longer_a_job_waits(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.assertEqual([g.check_every(s) for s in (0, 29, 30, 119, 120, 599)], [1.5, 1.5, 3.0, 3.0, 5.0, 5.0])

    def test_a_long_wait_checks_far_less_than_before(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        clock = [0.0]
        waits = []

        def sleep(s):
            waits.append(s)
            clock[0] += s
        g._curl = lambda args, **kw: ok({'status': 'queued' if clock[0] < 300 else 'done'})
        fake_time = SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)
        with patch.object(garlic, 'time', fake_time):
            self.assertEqual(g._wait('j1')['status'], 'done')
        self.assertLess(len(waits), 90)                             # every 1.5 s for 5 minutes: 200
        self.assertEqual(g.health.state()['state'], 'busy')         # it waited 300 s in the queue


class Health(unittest.TestCase):
    def test_states(self):
        clock = [1000.0]
        h = garlic.Health(clock=lambda: clock[0])
        self.assertIsNone(h.state())
        h.keys(2.0, True)
        self.assertEqual(h.state()['state'], 'ok')
        h.keys(12.0, True)
        self.assertEqual(h.state()['state'], 'slow')
        h.keys(30.0, False)
        self.assertEqual((h.state()['state'], h.state()['kind'], h.state()['seconds']), ('busy', 'keys', 30))
        h.keys(3.0, True)                                           # the newest set of keys counts
        self.assertEqual(h.state()['state'], 'ok')
        h.job(200)
        self.assertEqual((h.state()['state'], h.state()['kind']), ('busy', 'job'))
        clock[0] += garlic.Health.WINDOW + 1
        self.assertIsNone(h.state())                                # too old to say anything

    def test_the_page_gets_timings_only(self):
        with patch.object(app.G, 'health', garlic.Health()), patch.object(app.G, 'limited_until', 0.0):
            self.assertIsNone(app.garlic_health())
            app.G.health.keys(35.0, False)
            self.assertEqual(app.garlic_health(), {'state': 'busy', 'kind': 'keys', 'seconds': 35, 'minutes': 0})
        with patch.object(app.G, 'limited_until', time.monotonic() + 3600):
            self.assertEqual(app.garlic_health(), {'state': 'limited', 'minutes': 60})
        self.assertIn('garlicHealth', app.public_state())


class Relay(unittest.TestCase):
    def test_still_waiting(self):
        a, b = socket.socketpair()
        try:
            self.assertTrue(garlic.still_waiting(a))
            b.close()
            self.assertFalse(garlic.still_waiting(a))
        finally:
            a.close()

    def ask(self, relay, wait=2.0):
        with socket.create_connection(('127.0.0.1', relay.port), timeout=1) as s:
            s.settimeout(wait)
            s.sendall(bytes(32))
            try:
                return s.recv(40)
            except socket.timeout:
                return None

    def test_after_two_busy_tries_it_asks_nothing_for_a_while(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        lines = []
        derived = []

        def derive(c, s, on_request=None, on_status=None, wanted=None):
            derived.append(1)
            on_request(); on_status(0, 'queued', None)
            while wanted():                                     # no worker free: waits as long as the asker does
                time.sleep(0.01)
            raise garlic.GarlicError('derive failed: timeout')
        g.derive = derive
        with patch.multiple(garlic.Garlic, TICK=0.01), patch.object(garlic.Health, 'KEYS_SLOW', 0.1), \
                patch.multiple(garlic.OracleRelay, PAUSE=1.0):
            relay = garlic.OracleRelay(g, lines.append, wait=0.3)
            for _ in range(2):
                self.assertIsNone(self.ask(relay, wait=0.3))    # the transfer code gives up after its wait
            time.sleep(0.1)
            self.assertEqual(len(derived), 2)
            self.assertTrue(relay.paused())
            self.assertIn('asks it nothing', lines[-1])
            self.assertIsNone(self.ask(relay, wait=0.3))        # held, unsent, until its asker gave up
            time.sleep(0.1)
            self.assertEqual(len(derived), 2)
            self.assertTrue(lines[-1].startswith('Key service: not asked'), lines[-1])
            self.assertEqual(g.health.state()['state'], 'busy')


if __name__ == '__main__':
    unittest.main()
