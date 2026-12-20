# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (GitHub #359, on 1.59.5): GarlicSaves answered HTTP 502, Save Garage's backup service said busy, and then the
job ended with "FAIL garlic_unreachable network: backup service: curl 55" while decrypting.

The relay answers busy (503 with Retry-After: 30), rate limited (429), switched off and its header refusals before it
reads the save, then closes the connection. With the save still being sent, curl prints that answer's status line and
headers and exits 16, 55, 56 or 92 (garlic.CUT_EXITS), which relayworker read as no answer at all. Now:

  * a cut answer from the backup is used as it is (relayworker.cut_answer), busy goes down the busy path (Retry-After,
    tried again) even when its one-word body never arrived (cut_code), and Show details notes it;
  * the key relay (RelayWorker) does the same for its 429 and 5xx;
  * GarlicSaves with a 5xx and the backup busy each time: the job ends as the backup being busy (BackupUnavailable,
    garlic_unavailable, and the page's backup_busy card), not as GarlicSaves unreachable; with the queue-wait setting on
    and GarlicSaves' free queue closed, it keeps waiting as the free wait does (1.59.4);
  * the backup with no answer at all while GarlicSaves answered: GarlicSaves' answer names the trouble.

curl is a fake that prints the relay's answer and exits as the reporter's did; GarlicSaves is faked in Garlic._curl's
place (test_freewait_1594). Nothing goes to a network; every wait is scaled down."""
import json
import math
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_freewait_1594 as fw  # noqa: E402  (imports app with the test data folder)
import test_problem_cards as pc  # noqa: E402
import app  # noqa: E402
import garlic  # noqa: E402
import relayworker  # noqa: E402

TOKEN = 'c' * 64
ACCOUNT = '0123456789abcdef'
NAME = 'sdimg_SAVEDATASARC0000'
IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'I' * (0x10000 - 12)

# The fake curl: each call takes the next answer of script.json (the last one again once they run out): its header
# block to standard output (-D -), its body to -o's file unless 'cut_body' (the connection was cut before the body came),
# then its exit code. /relay/status gets {"crypt": status.txt's word}. Every command line goes to calls.jsonl.
FAKE = r'''#!%s
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
if '-K' in args or '@-' in args:
    sys.stdin.buffer.read()
url = args[-1]
out = sys.stdout.buffer
if url.endswith('/status'):
    word = open(os.path.join(here, 'status.txt')).read().strip()
    body = json.dumps({'crypt': word}).encode()
    out.write(b'HTTP/2 200\r\ncontent-length: %%d\r\n\r\n' %% len(body) + body)
    sys.exit(0)
with open(os.path.join(here, 'calls.jsonl'), 'a') as f:
    f.write(json.dumps(args) + '\n')
script = json.load(open(os.path.join(here, 'script.json')))
n = sum(1 for _ in open(os.path.join(here, 'calls.jsonl'))) - 1
a = script[min(n, len(script) - 1)]
out.write(a['head'].encode('latin-1'))
body = a['body'].encode('latin-1')
dest = args[args.index('-o') + 1] if '-o' in args else '-'
if not a.get('cut_body'):
    if dest == '-':
        out.write(body)
    else:
        with open(dest, 'wb') as f:
            f.write(body)
out.flush()
if a.get('exit'):
    sys.stderr.write('curl: (%%d) Failed sending data to the peer\n' %% a['exit'])
sys.exit(a.get('exit', 0))
''' % sys.executable


def head(status, headers=(), version='HTTP/2'):
    return '\r\n'.join(['%s %d' % (version, status)] + ['%s: %s' % h for h in headers]) + '\r\n\r\n'


def answer(status, body=b'', headers=(), exit=0, cut_body=False):
    """One answer of the relay's. A cut answer is what curl printed before exit 55: the headers, maybe not the body."""
    headers = [('content-length', str(len(body)))] + list(headers)
    return {'head': head(status, headers), 'body': body.decode('latin-1'), 'exit': exit, 'cut_body': cut_body}


BUSY_CUT = answer(503, b'busy', [('retry-after', '30'), ('connection', 'close')], exit=55, cut_body=True)


class FakeCurl:
    def __init__(self, test, *script, status='busy'):
        self.dir = tempfile.mkdtemp()
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, 'curl')
        with open(self.path, 'w') as f:
            f.write(FAKE)
        os.chmod(self.path, os.stat(self.path).st_mode | stat.S_IEXEC)
        with open(os.path.join(self.dir, 'status.txt'), 'w') as f:
            f.write(status)
        self.script(*script)

    def script(self, *answers):
        with open(os.path.join(self.dir, 'script.json'), 'w') as f:
            json.dump(list(answers), f)
        try:
            os.remove(os.path.join(self.dir, 'calls.jsonl'))
        except FileNotFoundError:
            pass

    def calls(self):
        try:
            with open(os.path.join(self.dir, 'calls.jsonl')) as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []


class Base(unittest.TestCase):
    def setUp(self):
        garlic._NOTES.clear()
        self.addCleanup(garlic._NOTES.clear)
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.image = self.dir / NAME
        self.image.write_bytes(IMAGE)
        self.slept = []

    def crypto(self, curl):
        c = relayworker.RelayCrypto(url='http://127.0.0.1:1/relay/crypt', token=TOKEN, version='1.60.0',
                                    sleep=self.slept.append)
        c.curl = curl.path
        c.rand = lambda: 0                      # 1.62.0: the backoff's gaps without their random stretch
        return c


class CutAnswer(Base):
    def test_which_cut_answers_count(self):
        out = head(503, [('retry-after', '30')]).encode()
        for rc in garlic.CUT_EXITS:
            self.assertEqual(relayworker.cut_answer(rc, out), 503, rc)
        self.assertEqual(relayworker.cut_answer(55, head(429).encode()), 429)
        self.assertEqual(relayworker.cut_answer(55, head(401).encode()), 401)        # a refusal before the save was read
        self.assertIsNone(relayworker.cut_answer(28, out))                           # a timeout is no answer
        self.assertIsNone(relayworker.cut_answer(7, out))
        self.assertIsNone(relayworker.cut_answer(55, b''))
        self.assertIsNone(relayworker.cut_answer(55, b'HTTP/2 503\r\nretry-after: 30\r\n'))   # headers cut short
        # a 2xx only when all of it came through
        self.assertIsNone(relayworker.cut_answer(55, head(200, [('content-length', '9')]).encode() + b'PK res'))
        self.assertEqual(relayworker.cut_answer(55, head(200, [('content-length', '9')]).encode() + b'PK result'), 200)
        self.assertTrue(any("curl exit 55 after Save Garage's backup service answered HTTP 503" in n
                            for n in garlic.http_notes()))

    def test_the_reason_of_a_cut_answer(self):
        h = {'retry-after': '30', 'content-length': '4'}
        self.assertEqual(relayworker.cut_code(503, h, b'busy'), b'busy')
        self.assertEqual(relayworker.cut_code(503, h, b''), b'busy')                  # the body never came
        self.assertEqual(relayworker.cut_code(503, h, b'bu'), b'busy')                # part of it
        self.assertEqual(relayworker.cut_code(429, {'retry-after': '12'}, b''), b'rate_limited')
        self.assertEqual(relayworker.cut_code(503, {'content-length': '3'}, b'off'), b'off')
        self.assertEqual(relayworker.cut_code(503, {}, b''), b'')                     # off or down: no Retry-After
        self.assertEqual(relayworker.cut_code(401, {}, b''), b'')


class BackupClient(Base):
    # 1.62.0 (backoff-162): a save goes only once /relay/status shows a free place, so these answers to a save that was
    # sent come with a status that says idle (another copy of Save Garage was quicker to the free place)
    def test_the_reported_case_a_cut_busy_is_tried_again_in_30_s(self):
        curl = FakeCurl(self, BUSY_CUT, answer(200, b'E' * 0x10000), status='idle')
        out = self.dir / 'res'
        self.crypto(curl).resign(str(self.image), ACCOUNT, str(out))
        self.assertEqual(out.read_bytes(), b'E' * 0x10000)
        self.assertEqual(self.slept, [30])
        self.assertEqual(len(curl.calls()), 2)
        self.assertTrue(any('curl exit 55' in n and 'backup service' in n for n in garlic.http_notes()))

    def test_a_cut_busy_with_its_body_is_busy_too(self):
        curl = FakeCurl(self, answer(503, b'busy', [('retry-after', '30')], exit=56), answer(200, b'E' * 0x10000), status='idle')
        self.crypto(curl).resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertEqual(self.slept, [30])

    def test_busy_every_time_ends_as_busy_not_as_no_answer(self):
        curl = FakeCurl(self, BUSY_CUT, status='idle')
        notes = []
        with self.assertRaises(relayworker.BackupUnavailable) as got:
            self.crypto(curl).decrypt(str(self.image), str(self.dir / 'dec'), on_status=notes.append)
        self.assertNotIsInstance(got.exception, garlic.NetworkError)
        self.assertEqual(got.exception.status, 503)
        self.assertEqual(str(got.exception), "Save Garage's backup service is busy (HTTP 503)")
        self.assertEqual(len(curl.calls()), relayworker.RelayCrypto.BUSY_TRIES)
        self.assertEqual(self.slept, [30] * (relayworker.RelayCrypto.BUSY_TRIES - 1))
        self.assertIn("Save Garage's backup service is busy, checking again in 30 s", notes)
        self.assertEqual(os.listdir(self.dir / 'dec'), [])                           # nothing left behind

    def test_a_cut_rate_limit_waits_for_its_retry_after(self):
        curl = FakeCurl(self, answer(429, b'rate_limited', [('retry-after', '12')], exit=92, cut_body=True),
                        answer(200, b'E' * 0x10000), status='idle')
        self.crypto(curl).resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertEqual(self.slept, [30])          # 1.62.0: at least its Retry-After, and the backoff's 30 s at least

    def test_other_cut_answers_are_what_they_say(self):
        curl = FakeCurl(self, answer(503, b'off', [('connection', 'close')], exit=55), status='idle')
        with self.assertRaises(relayworker.BackupUnavailable) as got:
            self.crypto(curl).resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertIn('switched off', str(got.exception))
        curl.script(answer(503, b'', [('connection', 'close')], exit=55, cut_body=True))      # no reason, no Retry-After
        with self.assertRaises(relayworker.BackupUnavailable) as got:
            self.crypto(curl).resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertIn('is unavailable', str(got.exception))
        self.assertEqual(len(curl.calls()), 1)
        curl.script(answer(401, b'unauthorized', [('date', 'Sat, 12 Dec 2026 10:00:00 GMT')], exit=55, cut_body=True))
        with self.assertRaises(relayworker.BackupClockError):
            self.crypto(curl).resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertEqual(self.slept, [])

    def test_no_answer_is_still_a_network_error(self):
        curl = FakeCurl(self, {'head': '', 'body': '', 'exit': 55}, status='idle')
        with self.assertRaises(relayworker.BackupNetworkError) as got:
            self.crypto(curl).resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertEqual(str(got.exception), 'network: backup service: curl 55')
        curl.script({'head': head(200, [('content-length', '65536')]), 'body': 'E' * 100, 'exit': 55})
        with self.assertRaises(relayworker.BackupNetworkError):                      # a 2xx cut short is no result
            self.crypto(curl).resign(str(self.image), ACCOUNT, str(self.dir / 'res'))
        self.assertFalse((self.dir / 'res').exists())

    def test_the_key_relay_too(self):
        curl = FakeCurl(self, answer(429, b'', [('retry-after', '20')], exit=55))
        w = relayworker.RelayWorker(url='http://127.0.0.1:1/relay/keys', token=TOKEN, version='1.60.0')
        w.curl = curl.path
        with self.assertRaises(garlic.RateLimited):
            w.derive('00' * 16, '11' * 16)
        curl.script(answer(503, b'', exit=16))
        with self.assertRaises(garlic.Unavailable):
            w.derive('00' * 16, '11' * 16)
        curl.script({'head': '', 'body': '', 'exit': 55})
        with self.assertRaises(garlic.NetworkError):
            w.derive('00' * 16, '11' * 16)


class OnceDown(fw.FreeQueue):
    """GarlicSaves answering its first job request with `answer` (a 502), and taking the job after that."""

    def closed(self):
        return len(self.posts) <= 1


class EndState(fw.gd.Folder):
    """GarlicSaves with a 5xx and the backup service (relayworker.RelayCrypto through the fake curl) busy each time. The
    race as test_freewait_1594 runs it (its helpers, not its tests)."""
    garlic = fw.FreeWaitRace.garlic
    router = fw.FreeWaitRace.router
    run_encrypt = fw.FreeWaitRace.run_encrypt
    phases = fw.FreeWaitRace.phases

    def backup(self, *script, status='busy'):
        self.curl = FakeCurl(self, *script, status=status)
        self.slept = []
        c = relayworker.RelayCrypto(url='http://127.0.0.1:1/relay/crypt', token=TOKEN, version='1.60.0',
                                    sleep=lambda s: (self.slept.append(s), time.sleep(0.01)))
        c.curl = self.curl.path
        return c

    def setUp(self):
        super().setUp()
        self.events, self.seen = [], []
        p = fw.patch.object(garlic, 'RATE_WINDOW', 0.3)   # as FreeWaitRace: a 429 without Retry-After is 0.3 s here
        p.start()
        self.addCleanup(p.stop)
        garlic._NOTES.clear()
        self.addCleanup(garlic._NOTES.clear)

    def test_both_failing_ends_as_the_backup_busy_not_garlicsaves_unreachable(self):
        gs = fw.FreeQueue(opens=math.inf, answer=502)
        backup = self.backup(BUSY_CUT)
        backup.rand = lambda: 0
        r = self.router(self.garlic(gs, wait=0), backup, None)
        with self.assertRaises(garlic.Unavailable) as got:
            self.run_encrypt(r)
        e = got.exception
        self.assertIsInstance(e, relayworker.BackupUnavailable)
        self.assertNotIsInstance(e, garlic.NetworkError)
        # 1.62.0 (backoff-162): its status says busy each time, so the save is never sent; the busy path's gaps grow
        self.assertEqual(self.slept, [30, 60, 120])
        self.assertEqual(len(self.curl.calls()), 0)
        self.assertIn('start', self.phases())                                           # it went to the backup
        failed = [x for p, x in self.events if p == 'failed']
        self.assertTrue(failed)
        self.assertFalse(any(isinstance(x, garlic.NetworkError) for x in failed))
        err = app.decrypt_error(e)
        self.assertEqual(err['code'], 'garlic_unavailable')
        self.assertNotEqual(err['code'], 'garlic_unreachable')
        self.assertIn("backup service is busy", err['detail'])

    def test_the_backup_unreachable_while_garlicsaves_answered_names_garlicsaves(self):
        gs = fw.FreeQueue(opens=math.inf, answer=502)
        backup = self.backup({'head': '', 'body': '', 'exit': 7})
        backup.place = lambda fresh=False: ('unknown', {})     # 1.62.0: the save is sent (its status can't be read), as before
        r = self.router(self.garlic(gs, wait=0), backup, None)
        with self.assertRaises(garlic.Unavailable) as got:
            self.run_encrypt(r)
        self.assertNotIsInstance(got.exception, relayworker.BackupError)
        self.assertEqual(got.exception.status, 502)
        self.assertEqual(app.decrypt_error(got.exception)['code'], 'garlic_unavailable')

    def test_with_the_queue_wait_on_it_keeps_waiting_as_the_free_wait_does(self):
        # GarlicSaves' free queue closed (its 503s), the backup busy with its answers cut: the free wait (1.59.4) goes on,
        # trying both, and GarlicSaves takes the job once its queue opens
        gs = fw.FreeQueue(opens=2.0, answer=503)
        backup = self.backup(BUSY_CUT)
        backup.BUSY_TRIES = 1                       # each try ends at its busy answer; the race's own rhythm tries again
        r = self.router(self.garlic(gs), backup, gs.stats)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)
        self.assertIn('wait', self.phases())
        self.assertNotIn('waitover', self.phases())
        busy = [x for p, x in self.events if p in ('busy', 'failed')]
        self.assertTrue(busy)
        self.assertTrue(all(isinstance(x, relayworker.BackupUnavailable) for x in busy), busy)

    def test_a_cut_busy_hedge_ends_at_once_and_garlicsaves_finishes(self):
        # the backup says it is idle, so it is tried early (one try): its cut busy answer ends that try as busy
        gs = OnceDown(opens=math.inf, answer=502)
        g = self.garlic(gs)
        g.DOWN_WAITS = (2.0,) * 3                   # GarlicSaves asked again after 2 s: time for the early try
        backup = self.backup(BUSY_CUT, status='idle')   # its status says it is free
        r = self.router(g, backup, None)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)
        self.assertEqual(self.slept, [])                                    # one try: a busy answer ends it at once
        self.assertEqual(len(self.curl.calls()), 1)
        failed = [x for p, x in self.events if p == 'failed']
        self.assertEqual(len(failed), 1, self.events)
        self.assertIsInstance(failed[0], relayworker.BackupUnavailable)
        self.assertIn('resume', self.phases())


class Page(unittest.TestCase):
    NEW = ('GarlicSaves and the backup service are both busy',
           'GarlicSaves couldn’t do this job, and Save Garage’s backup service was busy with other saves each time Save '
           'Garage tried it, so nothing was done. That is on their side: your PS5, your network and Save Garage are '
           'fine. Your saves are safe on this computer.')

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_card(self):
        busy, kept, down, limited = pc.node(
            "console.log(JSON.stringify(["
            "problemOf({code: 'garlic_unavailable', detail: \"Save Garage's backup service is busy (HTTP 503)\"}, {garlicStats: null}), "
            "problemOf({code: 'garlic_unavailable', kept: true, detail: \"Save Garage's backup service is busy (HTTP 503)\"}, {garlicStats: null}), "
            "problemOf({code: 'garlic_unavailable', detail: 'GarlicSaves answered HTTP 502'}, {garlicStats: null}), "
            "problemOf({code: 'garlic_unavailable', detail: \"Save Garage's backup service is busy (too many requests from this computer) (HTTP 429)\"}, {garlicStats: null})]));")
        self.assertEqual(busy['title'], self.NEW[0])
        self.assertEqual(busy['why'], self.NEW[1])
        self.assertEqual(busy['code'], 'garlic_unavailable')
        self.assertEqual(busy['steps'], ['Wait a few minutes.', 'Try again.'])
        self.assertEqual(kept['title'], self.NEW[0])
        self.assertNotIn('Try again.', kept['steps'])
        self.assertEqual(down['title'], 'GarlicSaves is down right now')
        self.assertEqual(limited['title'], self.NEW[0])

    def test_in_14_languages(self):
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for k in self.NEW:
            self.assertIn(k, js)
            self.assertNotIn('—', k)
        for p in langs:
            d = json.loads(p.read_text('utf-8'))
            for k in self.NEW:
                self.assertIn(k, d, (p.name, k))
                self.assertNotIn('—', d[k])
                self.assertNotIn('–', d[k])
                self.assertIn('GarlicSaves', d[k])


if __name__ == '__main__':
    unittest.main()
