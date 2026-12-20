# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GarlicSaves' public stats (1.59.0): GET <server>/api/v1/stats, no sign-in, JSON, behind Cloudflare.

The page asks for them (GET /api/garlic/stats, docs/API.md) only while a GarlicSaves job waits or is slow, or while a
GarlicSaves problem card is up, so it can say what GarlicSaves is doing right now ("free queue closed, 12 waiting, 21
workers online") and not call GarlicSaves down while its workers are online. About a thousand people run Save Garage at
once, so this asks GarlicSaves as little as it can:

  * an answer is kept CACHE_FOR seconds, and every request in that time gets it;
  * one request at a time goes to GarlicSaves: a request that comes while one is out waits for that one's answer;
  * a request gives up after TIMEOUT seconds (it never holds up a job: a job never waits for it);
  * after a failure GarlicSaves isn't asked again for BACKOFF seconds (longer after each failure in a row).

The request is made the way every other GarlicSaves request is (garlic.Garlic._curl: curl, the app's User-Agent, the
proxy; Cloudflare turns other fingerprints away), without the worker key. Its answer never touches the sign-in's rate
limit or GarlicSaves' health (garlic.Garlic._refusal, Health): a 429 here is only a failed stats request.

Only the fields below are kept. GarlicSaves' paid Priority queue is never passed on (no priority counts): the page must
not show or promote it."""
import json
import math
import threading
import time

STATS_PATH = '/api/v1/stats'
CACHE_FOR = 30          # seconds an answer is kept (GarlicSaves itself says max-age=5)
TIMEOUT = 5             # seconds a request to GarlicSaves may take in all
BACKOFF = (30, 60, 120, 300)    # seconds before asking again after 1, 2, 3, then 4 or more failures in a row
WAIT_FOR = TIMEOUT + 7  # seconds a request waits for the one already out (curl's own limit, and a little for curl to end)
# free_queue_reopen_in: GarlicSaves doesn't document its unit. It is taken as seconds, as the answer's timestamp is Unix
# seconds and its other durations are too. A value over a day can't be seconds until the queue reopens, so it is dropped.
REOPEN_MAX = 86400
FIELDS = ('closed', 'cooldown', 'reopenIn', 'freeQueued', 'workers', 'queued', 'decryptRate', 'encryptRate')


def _count(v, high=10 ** 9):
    """A whole number from 0 to high: an int, a float or a numeric string ("488356"); None for anything else (a bool,
    a negative number, NaN, text)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        v = v.strip().replace(',', '')
        try:
            v = float(v)
        except ValueError:
            return None
    if not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 or v > high:
        return None
    return int(v)


def _flag(v):
    """True or False from a JSON bool (or 0/1); None when it isn't one."""
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    return None


def _rate(op):
    """An operation's success rate in whole percent (0 to 100) from op_stats: its "rate" ("92%", 92 or "92"), else
    done / total when both are there; None when neither is."""
    if not isinstance(op, dict):
        return None
    r = op.get('rate')
    if isinstance(r, str):
        r = r.strip().rstrip('%').strip()
    r = _count(r, 100)
    if r is not None:
        return r
    done, total = _count(op.get('done')), _count(op.get('total'))
    if done is None or not total or done > total:
        return None
    return int(round(100.0 * done / total))


def normalize(ans):
    """The subset of a stats answer the page uses, every field checked: {closed, cooldown, reopenIn, freeQueued,
    workers, queued, decryptRate, encryptRate}, each None when it is missing or not what it should be. None when the
    answer isn't a JSON object, or says neither whether the free queue is closed nor how many workers are online
    (nothing worth showing)."""
    if not isinstance(ans, dict):
        return None
    ops = {}
    for op in ans.get('op_stats') if isinstance(ans.get('op_stats'), list) else ():
        if isinstance(op, dict) and isinstance(op.get('operation'), str):
            ops.setdefault(op['operation'], op)
    reopen = _count(ans.get('free_queue_reopen_in'), REOPEN_MAX)
    out = {'closed': _flag(ans.get('free_queue_closed')), 'cooldown': _flag(ans.get('free_queue_cooldown')),
           'reopenIn': reopen, 'freeQueued': _count(ans.get('free_queued')), 'workers': _count(ans.get('workers_online')),
           'queued': _count(ans.get('queued')), 'decryptRate': _rate(ops.get('decrypt')), 'encryptRate': _rate(ops.get('encrypt'))}
    if out['closed'] is None and out['workers'] is None:
        return None
    return out


def failed():
    """The answer when there are no stats to give: the page then shows what it shows without them."""
    return dict({'ok': False, 'age': None}, **{k: None for k in FIELDS})


class Stats:
    """GarlicSaves' stats for the page, cached and rate-kept as the module says. g: the garlic.Garlic whose curl, proxy,
    User-Agent and server are used (or a function that gives it, so a test's or a new one is used). clock: time.monotonic, or a test's."""

    def __init__(self, g, clock=time.monotonic):
        self.g = g
        self.clock = clock
        self.lock = threading.Lock()
        self.data = None            # the latest normalized answer
        self.at = None              # clock() when it came
        self.fails = 0              # failures in a row
        self.next_try = 0.0         # clock() before which GarlicSaves isn't asked (after a failure)
        self.out = None             # a threading.Event while a request is out
        self.asked = 0              # requests sent to GarlicSaves (for tests and the log)

    def _fresh(self, now):
        return self.data is not None and self.at is not None and now - self.at < CACHE_FOR

    def _answer(self, now):
        if self.data is None or self.fails:
            return failed()
        return dict(self.data, ok=True, age=max(0, int(now - self.at)))

    def peek(self):
        """The stats as get() would give them from what is kept, never asking GarlicSaves (1.59.4: for a job log line)."""
        with self.lock:
            return self._answer(self.clock())

    def get(self):
        """The stats as the page gets them: {ok, closed, cooldown, reopenIn, freeQueued, workers, queued, decryptRate,
        encryptRate, age} (age: seconds since GarlicSaves gave them), or ok False with every field None. Never raises."""
        with self.lock:
            now = self.clock()
            if self._fresh(now) and not self.fails:
                return self._answer(now)
            if now < self.next_try:                 # backing off after a failure
                return failed()
            ev = self.out
            mine = ev is None
            if mine:
                ev = self.out = threading.Event()
        if not mine:
            ev.wait(WAIT_FOR)
            with self.lock:
                return self._answer(self.clock())
        got = None
        try:
            got = self._fetch()
        except Exception:
            got = None
        with self.lock:
            now = self.clock()
            if got is None:
                self.fails += 1
                self.next_try = now + BACKOFF[min(self.fails, len(BACKOFF)) - 1]
            else:
                self.data, self.at, self.fails, self.next_try = got, now, 0, 0.0
            self.out = None
            ev.set()
            return self._answer(now)

    def _fetch(self):
        """One request to GarlicSaves: the normalized answer, or None (no answer, not 200, not the JSON expected)."""
        self.asked += 1
        g = self.g() if callable(self.g) else self.g
        status, _headers, body = g._curl([g.server + STATS_PATH], timeout=TIMEOUT, stall=TIMEOUT, key=False)
        if status != 200:
            return None
        try:
            ans = json.loads(body)
        except ValueError:
            return None
        return normalize(ans)
