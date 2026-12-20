# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.61.0 (players on 1.60.0 and 1.60.1, 13 Dec 2026): a download's decrypt ended with "Problem: internal",
BackupError('backup service: refused the request (HTTP 500)'), after 30 to 50 minutes of waiting; another player got the
same with HTTP 520. Those answers came from the web servers in front of the backup service (nginx out of connections,
Cloudflare when the connection behind it dropped), never from the relay, which always says why in its one-word body.

  * relayworker: a 500, 502, 504 or 520 to 527 with no reason in it is BackupFrontError (an Unavailable), tried again
    after RelayCrypto.FRONT_WAITS; the relay's own refusals (401 clock, 403 token, 422 job failed) are as they were;
  * FailoverGarlic's free wait tries the backup again after such an answer, the gap growing, and when the queue-wait
    setting is used up ends with garlic.FrontDown, which says for how long; engine/app.py names it backup_unreachable,
    a card of its own in 14 languages, never "internal";
  * the key relay: a 5xx from the web server is asked once more, then KeyServiceUnavailable (named as Save Garage's key
    service), and the next key service gives the keys.

A fake relay on 127.0.0.1 stands in for savegarage.dev; the race's waits are scaled down. Nothing goes to a network."""
import http.server
import json
import math
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_backup_service as bs  # noqa: E402
import test_freewait_1594 as fw  # noqa: E402  (imports app with the test data folder)
import test_relayworker as rw  # noqa: E402
import app  # noqa: E402
import garlic  # noqa: E402
import poolrouting  # noqa: E402
import relayworker  # noqa: E402

NGINX_500 = b'<html>\r\n<head><title>500 Internal Server Error</title></head>\r\n<body>\r\n<center><h1>500 Internal'
CF_520 = b'<!DOCTYPE html>\n<html lang="en-US"><head><title>savegarage.dev | 520: Web server is returning an unknown'


class FrontAnswers(bs.Base):
    """RelayCrypto against a fake relay that answers first with the web server's own errors (bs.FakeCrypt's script)."""

    def resign(self, crypto=None, **kw):
        notes = []
        out = self.dir / 'res'
        (crypto or self.crypto()).resign(str(self.image), bs.ACCOUNT, str(out), on_status=notes.append, **kw)
        return out.read_bytes(), notes

    def test_a_500_without_a_reason_then_200_succeeds(self):
        bs.FakeCrypt.script = [(500, NGINX_500, {'Content-Type': 'text/html'})]
        got, notes = self.resign()
        self.assertEqual(got, bs.RESULT_IMAGE)
        self.assertEqual(len(bs.FakeCrypt.seen), 2)
        self.assertEqual(self.slept, [relayworker.RelayCrypto.FRONT_WAITS[0]])
        self.assertIn("Save Garage's backup service couldn't be reached (HTTP 500 from the web server), trying again "
                      "in 15 s", notes)
        self.assertFalse(any('busy' in n for n in notes))       # not the busy path's words

    def test_a_cloudflare_520_then_200_succeeds(self):
        bs.FakeCrypt.script = [(520, CF_520, {'Content-Type': 'text/html'})]
        got, notes = self.resign()
        self.assertEqual(got, bs.RESULT_IMAGE)
        self.assertEqual(self.slept, [15])
        self.assertTrue(any('(HTTP 520 from the web server)' in n for n in notes))

    def test_every_status_of_the_front_is_tried_again(self):
        for status in (500, 502, 504, 520, 521, 522, 523, 524, 525, 526, 527, 530):   # 530: #426 (1.62.0)
            with self.subTest(status=status):
                bs.FakeCrypt.script, bs.FakeCrypt.seen, self.slept[:] = [(status, b'', {})] * 2, [], []
                self.assertEqual(self.resign()[0], bs.RESULT_IMAGE)
                self.assertEqual(self.slept, [15, 30])          # backing off
                self.assertEqual(len(bs.FakeCrypt.seen), 3)

    def test_the_front_kept_failing_ends_unavailable_never_internal(self):
        bs.FakeCrypt.script = [(500, NGINX_500, {})] * 10
        with self.assertRaises(relayworker.BackupFrontError) as got:
            self.resign()
        e = got.exception
        self.assertIsInstance(e, relayworker.BackupUnavailable)
        self.assertIsInstance(e, garlic.Unavailable)
        self.assertIsInstance(e, garlic.FrontDown)
        self.assertEqual(e.status, 500)
        self.assertEqual(self.slept, list(relayworker.RelayCrypto.FRONT_WAITS))
        self.assertEqual(len(bs.FakeCrypt.seen), len(relayworker.RelayCrypto.FRONT_WAITS) + 1)
        self.assertTrue(str(e).startswith("Save Garage's backup service couldn't be reached (HTTP 500 from the web "
                                          "server)"), str(e))
        self.assertNotIn('refused', str(e))
        self.assertFalse((self.dir / 'res').exists())
        err = app.decrypt_error(e)
        self.assertEqual(err['code'], 'backup_unreachable')
        self.assertNotEqual(err['code'], 'internal')

    def test_a_hedge_is_not_held_up(self):
        bs.FakeCrypt.script = [(520, b'', {})]
        with self.assertRaises(relayworker.BackupFrontError):
            self.resign(busy_tries=1)
        self.assertEqual(self.slept, [])
        self.assertEqual(len(bs.FakeCrypt.seen), 1)

    def test_front_and_busy_answers_mixed_each_keep_their_own_count(self):
        busy = (503, b'busy', {'Retry-After': '30'})
        bs.FakeCrypt.script = [(500, b'', {}), busy, (522, b'', {}), busy]
        self.assertEqual(self.resign()[0], bs.RESULT_IMAGE)
        self.assertEqual(self.slept, [15, 30, 30, 60])     # 1.62.0: the second busy wait is the backoff's 60 s
        self.assertEqual(len(bs.FakeCrypt.seen), 5)

    def test_the_relays_own_answers_are_as_they_were(self):
        for status, body, kind in ((403, b'forbidden', relayworker.BackupRefused),
                                   (422, b'job_failed', relayworker.BackupJobFailed),
                                   (500, b'oops', relayworker.BackupError)):     # a 500 with a reason is the relay's
            with self.subTest(status=status):
                bs.FakeCrypt.script, bs.FakeCrypt.seen, self.slept[:] = [(status, body, {})], [], []
                with self.assertRaises(kind) as got:
                    self.resign()
                self.assertNotIsInstance(got.exception, garlic.FrontDown)
                self.assertEqual(self.slept, [])
                self.assertEqual(len(bs.FakeCrypt.seen), 1)
        self.assertNotIsInstance(got.exception, garlic.Unavailable)
        self.assertIn('refused the request (HTTP 500, oops)', str(got.exception))
        # the relay's own 502 and 504 say why: its worker, not the web server, so not tried again here
        for status, code in ((502, b'worker_error'), (504, b'worker_timeout')):
            with self.subTest(status=status):
                bs.FakeCrypt.script, bs.FakeCrypt.seen, self.slept[:] = [(status, code, {})], [], []
                with self.assertRaises(relayworker.BackupUnavailable) as got:
                    self.resign()
                self.assertNotIsInstance(got.exception, garlic.FrontDown)
                self.assertIn("its worker didn't finish the job", str(got.exception))
                self.assertEqual(len(bs.FakeCrypt.seen), 1)

    def test_a_clock_refusal_is_as_it_was(self):
        e = relayworker.RelayCrypto._error(401, 'unauthorized')
        self.assertIsInstance(e, relayworker.BackupClockError)
        self.assertIsInstance(relayworker.RelayCrypto._error(500, ''), relayworker.BackupFrontError)
        self.assertIsInstance(relayworker.RelayCrypto._error(527, ''), relayworker.BackupFrontError)
        self.assertNotIsInstance(relayworker.RelayCrypto._error(501, ''), garlic.Unavailable)
        self.assertNotIsInstance(relayworker.RelayCrypto._error(528, ''), garlic.Unavailable)

    def test_cancel_ends_a_front_wait_at_once(self):
        bs.FakeCrypt.script = [(500, b'', {})] * 5
        c = relayworker.RelayCrypto(url=self.url, token=bs.TOKEN, version='1.61.0')        # the real sleep
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        t0 = time.monotonic()
        with self.assertRaises(garlic.Cancelled):
            c.resign(str(self.image), bs.ACCOUNT, str(self.dir / 'res'), stop=stop)
        self.assertLess(time.monotonic() - t0, 5)


class FrontBackup(fw.BusyBackup):
    """The backup service whose web server answers with its own error (BackupFrontError, HTTP `status`) until `frees`
    seconds have gone, then does the job; busy (503) instead from `busy_after` seconds, when given."""

    def __init__(self, status=500, frees=math.inf, busy_after=math.inf, delay=0.02):
        super().__init__(delay=delay, frees=frees)
        self.status, self.busy_after = status, busy_after

    def encrypt(self, ws, account, out, on_status=None, *, busy_tries=None, stop=None):
        with self.lock:
            self.calls.append(time.monotonic() - self.t0)
        if stop.wait(self.delay):
            raise garlic.Cancelled()
        t = time.monotonic() - self.t0
        if t >= self.frees:
            Path(out).write_bytes(fw.gd.B_IMAGE)
            return out
        if t >= self.busy_after:
            raise relayworker.BackupUnavailable(503, 'busy')
        raise relayworker.BackupFrontError(self.status)


class FreeWaitFront(fw.gd.Folder):
    # fw.FreeWaitRace's set-up, without its tests
    def setUp(self):
        super().setUp()
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)
        p.start()
        self.addCleanup(p.stop)

    garlic = fw.FreeWaitRace.garlic
    router = fw.FreeWaitRace.router
    run_encrypt = fw.FreeWaitRace.run_encrypt
    phases = fw.FreeWaitRace.phases

    def test_the_reported_case_ends_with_its_own_card_once_the_wait_is_used_up(self):
        # GarlicSaves' free queue closed, the backup's web server answering 500 each time: before 1.61.0 the first 500
        # ended the job as "internal"; now it is tried again, further apart each time, until the queue-wait setting is
        # used up, and the job ends naming the backup service that couldn't be reached
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        backup = FrontBackup()
        r = self.router(self.garlic(gs, wait=2.0), backup, gs.stats)
        t0 = time.monotonic()
        with self.assertRaises(garlic.FrontDown) as got:
            self.run_encrypt(r)
        took = time.monotonic() - t0
        self.assertGreaterEqual(took, 1.95)
        self.assertLess(took, 4.0)
        e = got.exception
        self.assertNotIsInstance(e, garlic.QueueWaitOver)
        self.assertEqual(e.status, 500)
        self.assertGreater(e.seconds, 1.0)
        self.assertIn("Save Garage's backup service couldn't be reached (HTTP 500 from the web server)", str(e))
        self.assertEqual(self.phases().count('waitover'), 1)
        self.assertGreaterEqual(len(backup.calls), 3)                   # tried again, not ended at the first 500
        gaps = [b - a for a, b in zip(backup.calls, backup.calls[1:])]
        every = garlic.FailoverGarlic.BACKUP_EVERY / fw.K
        self.assertTrue(all(g >= every * 0.9 for g in gaps), gaps)      # never faster than its rhythm
        self.assertGreater(gaps[-1], gaps[0] * 1.5, gaps)               # backing off
        said = [str(x) for p, x in self.events if p == 'unreachable']
        self.assertTrue(said and all('trying it again in' in s for s in said), said)
        err = app.decrypt_error(e)
        self.assertEqual(err['code'], 'backup_unreachable')
        self.assertIn('backup_unreachable', app.KEPT_CODES)

    def test_a_520_then_the_backup_answering_wins(self):
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        backup = FrontBackup(status=520, frees=0.6)
        r = self.router(self.garlic(gs, wait=5.0), backup, gs.stats)
        self.assertEqual(self.run_encrypt(r), fw.gd.B_IMAGE)
        self.assertIn('unreachable', self.phases())
        self.assertNotIn('waitover', self.phases())

    def test_a_busy_answer_after_the_front_errors_ends_as_the_busy_wait_did(self):
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        backup = FrontBackup(busy_after=0.5)
        r = self.router(self.garlic(gs, wait=1.5), backup, gs.stats)
        with self.assertRaises(garlic.FreeWaitOver):
            self.run_encrypt(r)

    def test_the_minutes_are_said(self):
        self.assertEqual(str(garlic.FrontDown(500, 34 * 60 + 10)), "Save Garage's backup service couldn't be reached "
                         "(HTTP 500 from the web server) for 34 minutes")
        self.assertTrue(str(garlic.FrontDown(520, 70)).endswith('for 1 minute'))
        self.assertTrue(str(garlic.FrontDown(520, 20)).endswith('from the web server)'))
        self.assertTrue(str(garlic.FrontDown(520)).endswith('from the web server)'))


class FlakyKeys(rw.FakeRelay):
    """The key relay behind a web server that answers with its own error first (script: statuses, then the keys)."""
    script = []
    hits = 0

    def do_POST(self):
        type(self).hits += 1
        if type(self).script:
            self.rfile.read(int(self.headers.get('Content-Length', 0)))
            status = type(self).script.pop(0)
            self.send_response(status)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        return super().do_POST()


class KeyService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FlakyKeys)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d/relay/keys' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        FlakyKeys.script, FlakyKeys.hits = [], 0
        p = patch.object(relayworker.RelayWorker, 'FRONT_WAIT', 0.01)
        p.start()
        self.addCleanup(p.stop)

    def worker(self):
        return relayworker.RelayWorker(url=self.url, token=rw.TOKEN, version='1.61.0')

    def test_a_front_error_is_asked_once_more(self):
        for status in (500, 520, 524):
            with self.subTest(status=status):
                FlakyKeys.script, FlakyKeys.hits = [status], 0
                self.assertEqual(self.worker().derive('00' * 16, '11' * 16), rw.KEY)
                self.assertEqual(FlakyKeys.hits, 2)

    def test_still_failing_hands_on_named_as_the_key_service(self):
        FlakyKeys.script = [520, 520]
        with self.assertRaises(relayworker.KeyServiceUnavailable) as got:
            self.worker().derive('00' * 16, '11' * 16)
        self.assertIsInstance(got.exception, garlic.Unavailable)
        self.assertEqual(got.exception.status, 520)
        self.assertIn("Save Garage's key service is unavailable (HTTP 520 from the web server)", str(got.exception))
        self.assertNotIn('GarlicSaves', str(got.exception))

    def test_the_relays_own_503_is_not_asked_again(self):
        FlakyKeys.script = [503]
        with self.assertRaises(garlic.Unavailable):
            self.worker().derive('00' * 16, '11' * 16)
        self.assertEqual(FlakyKeys.hits, 1)

    def test_no_longer_wanted_is_not_asked_again(self):
        FlakyKeys.script = [500]
        with self.assertRaises(relayworker.KeyServiceUnavailable):
            self.worker().derive('00' * 16, '11' * 16, wanted=lambda: False)
        self.assertEqual(FlakyKeys.hits, 1)

    def test_the_next_key_service_gives_the_keys(self):
        FlakyKeys.script = [500, 500]

        class Next:
            SERVICE = 'a community console in the Save Garage pool'

            def derive(self, *a, **k):
                return b'P' * 40
        chain = poolrouting.KeyChain([poolrouting.Member(self.worker()), poolrouting.Member(Next())])
        self.assertEqual(chain.derive('00' * 16, '11' * 16), b'P' * 40)
        self.assertEqual(chain.SERVICE, Next.SERVICE)


class Card(unittest.TestCase):
    def test_the_card_is_on_the_page_in_every_language(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("backup_unreachable: {tone: 'warn', title: 'Save Garage’s backup service couldn’t be reached'", js)
        keys = ['Save Garage’s backup service couldn’t be reached',
                'GarlicSaves couldn’t do this job, and the web server in front of Save Garage’s backup service answered '
                'with a server error each time Save Garage tried it, so nothing was done. That is on the servers’ side: '
                'your PS5, your network and Save Garage are fine. Your saves are safe on this computer.']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (f.name, k[:30]))
                self.assertNotIn('—', d[k])


if __name__ == '__main__':
    unittest.main()
