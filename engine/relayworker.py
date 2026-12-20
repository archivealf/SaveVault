# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save Garage's official key relay: a stand-in for GarlicSaves' transfer-key service when it is overloaded, hosted at
savegarage.dev and backed by a worker console the maintainer runs. Keys only: a request carries the two 16-byte
handshake values the Data Transfer session made and nothing else, and the answer is the 40-byte key material. No save,
account ID or sign-in ever goes to it, so it is a drop-in for Garlic.derive alone, used by OracleRelay as a failover.

It is for official Save Garage releases: each request is signed with a per-release token that only official builds
carry (ship.sh writes it into the release from the maintainer's own file; it is never in the source tree, so a build
from source or a fork has no token and the relay refuses it). The token keeps the maintainer's console from being used
by anything but official Save Garage. HMAC-SHA256 over the request bytes and a timestamp; the server checks the token
and a short time window. Uses curl, as garlic.py does, because Cloudflare blocks Python's own HTTP fingerprint.
"""
import hashlib
import hmac
import math
import os
import subprocess
import time
import uuid
from pathlib import Path

import garlic

# The official relay endpoint and the per-release token. The URL may be overridden for testing; the token is read from
# a file ship.sh places in the release (RELAY_TOKEN_ENV for tests), never committed. With no token the relay is off.
RELAY_URL = os.environ.get('SAVEGARAGE_RELAY_URL') or 'https://savegarage.dev/relay/keys'
RELAY_TOKEN_ENV = 'SAVEGARAGE_RELAY_TOKEN'
TOKEN_RE = __import__('re').compile(r'[0-9a-f]{64}\Z')          # a token is 32 bytes as 64 hex chars
TIME_WINDOW = 90                                               # seconds a signed request stays valid, server-side
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def load_token(path=None):
    """The per-release relay token (64 hex chars), from RELAY_TOKEN_ENV or the file ship.sh writes into the release
    (app/relay.token next to the engine), or None. Nothing in the file is run; it is read as text."""
    env = os.environ.get(RELAY_TOKEN_ENV)
    if env and TOKEN_RE.match(env.strip()):
        return env.strip()
    for p in ([Path(path)] if path else [Path(__file__).resolve().parent.parent / 'relay.token']):
        try:
            t = p.read_text('ascii').strip()
            if TOKEN_RE.match(t):
                return t
        except (OSError, ValueError):
            pass
    return None


def sign(token, body, when):
    """The hex HMAC-SHA256 an official request carries, over the request bytes and its timestamp. The shared-token
    scheme; installtoken.Signer wraps it (and, per install, folds in the install id). Kept for the key relay's default."""
    return hmac.new(bytes.fromhex(token), body + str(when).encode(), hashlib.sha256).hexdigest()


def _signer(token, signer):
    """The installtoken.Signer to use: the one given (per-install for the pool), else a shared-token signer built from
    `token` (today's signing exactly). None when there is no token at all."""
    if signer is not None:
        return signer
    if not token:
        return None
    import installtoken
    return installtoken.Signer(token)


class KeyServiceUnavailable(garlic.Unavailable):
    """HTTP 5xx from the key relay (/relay/keys): its worker is down or busy (503), or the web server in front of it
    answered with its own error (FRONT_STATUSES). An Unavailable, so the next key service is asked; named as Save Garage's
    key service, never as GarlicSaves."""

    def __init__(self, status):
        self.status = status
        garlic.GarlicError.__init__(self, "Save Garage's key service is unavailable (HTTP %d%s)"
                                    % (status, ' from the web server' if status in FRONT_STATUSES else ''))


class RelayWorker:
    """Derives transfer keys through the official relay. Its interface is the subset of Garlic that OracleRelay uses for
    failover: derive(client_hex, server_hex, ...) -> 40 bytes, plus check(). Needs a token (official build), else every
    call raises garlic.NotSignedIn and nothing is sent."""
    SERVICE = 'the Save Garage relay'
    CONNECT_TIMEOUT = 8
    KEY_TIMEOUT = 20
    # 1.61.0: after the web server in front of the relay answered with its own error (FRONT_STATUSES), the keys are asked
    # once more this many seconds later while they are still wanted; then KeyServiceUnavailable, and the next member of
    # the chain (poolrouting.KeyChain) or GarlicSaves (garlic.OracleRelay) gives them
    FRONT_WAIT = 2

    def __init__(self, url=None, token=None, version='', signer=None):
        self.url = (url or RELAY_URL).rstrip('/')
        self.token = token if token is not None else load_token()
        self.version = version
        self.signer = _signer(self.token, signer)      # installtoken.Signer: shared token, or per-install for the pool
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
                     if os.name == 'nt' else __import__('shutil').which('curl') or 'curl')

    def available(self):
        return bool(self.signer and self.signer.available())

    def _post(self, body, timeout):
        """POST the raw request bytes with the official signature; return the response bytes. Raises garlic.NetworkError
        when curl can't reach it, garlic.GarlicError on a non-200 (the body is never echoed)."""
        if not self.available():
            raise garlic.NotSignedIn()
        when = int(time.time())
        auth = self.signer.sign(body + str(when).encode())              # per-install folds in the install id; else today's
        inst = ['-H', 'X-SG-Install: ' + self.signer.headers()['X-SG-Install']] if self.signer.headers() else []
        # the request bytes go to curl on stdin (--data-binary @-), never on the command line
        cmd = [self.curl, '-q', '-sS'] + garlic.revoke_args(self.curl) + [
               '-m', str(timeout), '--connect-timeout', str(self.CONNECT_TIMEOUT),
               '-X', 'POST', '-H', 'Content-Type: application/octet-stream',
               '-H', 'X-SG-Time: %d' % when, '-H', 'X-SG-Auth: ' + auth,
               '-H', 'X-SG-Ver: ' + (self.version or '')[:16]] + inst + ['--data-binary', '@-'] + list(
               garlic.ANSWER_ARGS) + ['-o', '-', self.url]
        try:
            r = subprocess.run(cmd, input=body, capture_output=True, timeout=timeout + 10, creationflags=NOWIN,
                               env=garlic.curl_env())
        except (subprocess.SubprocessError, OSError) as e:
            raise garlic.NetworkError('relay: ' + type(e).__name__)
        rc = garlic.curl_exit(r.returncode, r.stdout, cmd)       # an exit 43 after a whole answer is that answer
        if cut_answer(rc, r.stdout) is not None:                 # an answer before the request was cut (CUT_EXITS)
            rc = 0
        if rc != 0:
            raise garlic.NetworkError('relay: curl %d' % r.returncode)
        status, headers, out = garlic.parse_response(r.stdout)    # the response's headers (-D -), then the key
        if status == 429:
            raise garlic.RateLimited(429, None)
        if status == 401:                       # the request's time was outside the relay's window: this computer's clock
            raise clock_error(headers.get('date'), 'key request')
        if status == 403:
            raise garlic.KeyDisabled(status)             # the relay refused this build's token
        if 500 <= status <= 599:                # the relay's worker down or busy, or the web server in front of it
            raise KeyServiceUnavailable(status)
        if status != 200:
            raise garlic.GarlicError('relay: HTTP %d' % status)
        return out

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None):
        """The 40-byte key material for one connection, from the relay. Matches Garlic.derive's signature; the extra
        arguments beyond the two handshake values are accepted and ignored (there is no job to poll)."""
        body = bytes.fromhex(client_hex) + bytes.fromhex(server_hex)
        if len(body) != 32:
            raise garlic.GarlicError('relay: a request is 32 bytes')
        if on_request:
            on_request()
        limit = self.KEY_TIMEOUT if timeout is None else max(5, int(timeout))
        try:
            key = self._post(body, limit)
        except KeyServiceUnavailable as e:
            if e.status not in FRONT_STATUSES or (wanted is not None and not wanted()):
                raise
            time.sleep(self.FRONT_WAIT)         # the web server's own error (1.61.0): once more, then the next service
            if wanted is not None and not wanted():
                raise
            key = self._post(body, limit)
        if len(key) != 40:
            raise garlic.GarlicError('relay: the key is the wrong length')
        return key

    def check(self):
        """Whether the relay answers for this build. A HEAD-like probe: derive with throwaway values. {'ok', 'error'}."""
        try:
            self.derive('00' * 16, '11' * 16, timeout=self.CONNECT_TIMEOUT)
            return {'ok': True, 'error': None}
        except garlic.NotSignedIn:
            return {'ok': False, 'error': 'no_token'}
        except Exception as e:
            return {'ok': False, 'error': type(e).__name__}


# ---------------------------------------------------------------- Save Garage's backup service for the save crypto
# When GarlicSaves can't decrypt, encrypt or re-sign a save (busy, down or unreachable), or the job has waited three
# minutes in its queue, an official build can have the same job done by savegarage.dev's relay instead (POST
# /relay/crypt), which runs it on the maintainer's worker console.
# Unlike the key relay above, this one carries the save: the encrypted image (decrypt, re-sign) or the edited save's
# folder (encrypt), and for encrypt and re-sign the PSN account ID the save is signed for, as GarlicSaves gets them.
# The relay keeps them in memory for the length of the request only. The user can switch it off (config.json
# "backupService": false); engine/app.py only uses it with a GarlicSaves sign-in, through garlic.FailoverGarlic, never on
# its own.
CRYPT_URL = os.environ.get('SAVEGARAGE_RELAY_CRYPT_URL') or 'https://savegarage.dev/relay/crypt'
# Whether the backup service is free (1.51.0): GET /relay/status, answered without a token and without anything of a
# save: {"crypt": "idle" | "queued" | "busy" | "down" | "off", "running", "waiting", "slots", "queue"}.
# garlic.FailoverGarlic asks it, at most every 10 s and only once a hedge is due, so a backup try goes out only while the
# service's one console is free; and from 1.62.0 RelayCrypto asks it before every save it sends (RelayCrypto.place), so
# a save goes only to a free place, never just to be told busy.
STATUS_URL = os.environ.get('SAVEGARAGE_RELAY_STATUS_URL')
STATES = ('idle', 'queued', 'busy', 'down', 'off')
NAME_RE = __import__('re').compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,63}\Z')    # an image's name, as the relay takes it
ACCOUNT_RE = __import__('re').compile(r'[0-9A-Fa-f]{16}\Z')
CODE_RE = __import__('re').compile(rb'[a-z_]{1,32}\Z')                     # the relay's one-word reason, if it gave one


def crypt_message(op, name, account, when, digest):
    """What a crypt request's signature covers (the relay's crypt_message): the operation, the image's name, the account,
    the time and the SHA-256 of the body."""
    return ('sg-crypt-v1\n%s\n%s\n%s\n%s\n%s' % (op, name, account, when, digest)).encode('ascii')


class BackupError(garlic.GarlicError):
    """Save Garage's backup service turned the request down or couldn't finish it. Its text is fixed words, the HTTP
    status and the relay's one-word reason only (and, for BackupClockError, how far off this computer's clock is). The
    page names the 401 and the 403 from these words (ui/app.js pbCode: backup_clock, backup_refused)."""


class BackupJobFailed(BackupError, garlic.JobFailed):
    """The worker ran the job and it failed: about this one file, as garlic.JobFailed is."""


class BackupRefused(BackupError):
    """HTTP 403: the backup service didn't take this build's token. It takes the tokens of the current and the previous
    official release only, so a build from source or an older release gets this (relay/server.py on savegarage.dev)."""


class BackupClockError(BackupError, garlic.ClockRefused):
    """HTTP 401 from either relay endpoint (the save crypto's /relay/crypt, or the key relay's /relay/keys, what='key
    request'): the relay found the request's time (X-SG-Time) more than TIME_WINDOW seconds from its own, which an
    official build only gets when this computer's date and time are wrong. skew: seconds this computer's clock is behind
    the relay's (negative: ahead), read from the answer's Date header, or None when the answer had none. Not a
    garlic.KeyDisabled: nothing is wrong with the GarlicSaves sign-in."""

    def __init__(self, status=401, skew=None, what='request'):
        self.status, self.skew = status, skew
        off = describe_skew(skew)
        garlic.GarlicError.__init__(self, "backup service: this computer's date and time look wrong, so it refused the "
                                    '%s (HTTP %d%s)' % (what, status, ', the clock is about ' + off if off else ''))


def clock_error(date, what='request'):
    """The BackupClockError for a relay's 401 whose answer had this Date header, noted for the job (garlic.note_clock)."""
    return garlic.note_clock(BackupClockError(401, clock_skew(date), what))


def clock_skew(date, now=None):
    """Seconds this computer's clock is behind the clock that wrote an HTTP Date header (negative: ahead), or None when
    the header is missing or isn't a date. The header has whole seconds, so this is good to a second or two."""
    if not date:
        return None
    import datetime
    import email.utils
    try:
        when = email.utils.parsedate_to_datetime(date)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:                     # "-0000": UTC, as HTTP dates always are
        when = when.replace(tzinfo=datetime.timezone.utc)
    return when.timestamp() - (time.time() if now is None else now)


def describe_skew(skew):
    """'7 minutes behind', '3 hours ahead', '12 days behind' for a clock_skew past TIME_WINDOW, else None (a smaller
    difference isn't what the relay refused, so it isn't named). Always 2 or more of the unit, so the words stay plural."""
    if skew is None or abs(skew) <= TIME_WINDOW:
        return None
    a, way = abs(skew), 'behind' if skew > 0 else 'ahead'
    minutes = max(2, int(a / 60 + .5))
    if minutes < 120:
        return '%d minutes %s' % (minutes, way)
    hours = int(a / 3600 + .5)
    if hours < 48:
        return '%d hours %s' % (hours, way)
    return '%d days %s' % (int(a / 86400 + .5), way)


class BackupUnavailable(BackupError, garlic.Unavailable):
    """The backup service is busy (its queue is full, or this computer has asked too often) or its worker is down."""

    # retry_after (1.62.0): the Retry-After it gave, in seconds, or None; FailoverGarlic's free wait waits at least that
    # long before it asks again. after_free: the try was sent because the status showed a free place (the backoff starts
    # again from its shortest gap).
    retry_after = None
    after_free = False

    def __init__(self, status, why='unavailable', retry_after=None):
        garlic.GarlicError.__init__(self, "Save Garage's backup service is %s (HTTP %d)" % (why, status))
        self.status, self.retry_after = status, retry_after


class BackupBusy(BackupUnavailable):
    """1.62.0: the service's status said it has no free place (busy, a full queue, its worker down, or the status itself
    asking to slow down), so the save wasn't sent. Read as the busy answer it stands for (HTTP 503 busy): the page's
    words for it are the same, and a free wait asks again later."""

    def __init__(self, retry_after=None):
        garlic.GarlicError.__init__(self, "Save Garage's backup service is busy (its status said so, nothing was sent)")
        self.status, self.retry_after = 503, retry_after


# 1.61.0 (players on 1.60.0 and 1.60.1, 13 Dec 2026: "BackupError('backup service: refused the request (HTTP 500)')",
# the job ended as "internal" after 30 to 50 minutes; another got HTTP 520): answers the web servers in front of the relay
# give of their own, never the relay itself, which always says why in its one-word body (CODE_RE): nginx's 500 when it
# ran out of connections, its 502 or 504 when it couldn't reach the relay or waited too long for it, and Cloudflare's
# 520 to 527 (the connection behind it dropped, was refused or timed out, or its certificate failed). Such an answer
# with no reason in it is BackupFrontError, tried again (FRONT_WAITS, then FailoverGarlic's free wait), never a refusal.
# 1.62.0 (GitHub #426, 14 Dec 2026, during the owner's router restart: HTTP 522, 502, then 530): Cloudflare's 530 (it
# can't find or reach the origin, for example right after the home connection's address changed) is the same kind of
# answer, so it is tried again too.
FRONT_STATUSES = frozenset((500, 502, 504) + tuple(range(520, 528)) + (530,))


def front_answer(status, code):
    """Whether an answer is the web server's own error in front of the relay (see FRONT_STATUSES), not the relay's."""
    return status in FRONT_STATUSES and not code


class BackupFrontError(BackupUnavailable, garlic.FrontDown):
    """The web server in front of the backup service answered with an error of its own (front_answer): unavailable, so
    tried again, and named as such. seconds: how long such answers went on in a row (None: one answer)."""

    def __init__(self, status, seconds=None):
        garlic.FrontDown.__init__(self, status, seconds)


class BackupNetworkError(BackupError, garlic.NetworkError):
    """No answer from the backup service at all. Its text starts with 'network: '."""


class RelayCrypto:
    """decrypt, encrypt and resign through savegarage.dev's backup service, with the signatures and answers of
    localworker.LocalWorker and garlic.Garlic, so garlic.FailoverGarlic can use it as its fallback. Needs the official
    build's relay token; without it every call raises garlic.NotSignedIn and nothing is sent. Uses curl, as garlic.py
    does; the headers (the account ID among them) go to curl on its standard input, never on its command line."""
    SERVICE = "Save Garage's backup service"
    STOPPABLE = True                # its jobs take stop= (a threading.Event): set, the request is cut at once
    STATUS_TIMEOUT = 5
    CONNECT_TIMEOUT = 10
    # 1.60.0 (curl 28 after the 13:58Z relay deploy, on 1.59.5): one request is the upload, the wait for a work place,
    # the job and the answer's download, under one curl --max-time. It was 300 s, which the relay's own limits could
    # fill before its answer started (210 s to send the body, then up to 90 s for the wait and the job); the relay now
    # starts every answer within 240 s of the request's arrival (SG_RELAY_CRYPT_TOTAL) and gives its write 180 s, so
    # 420 s covers both, and a 32 MiB save on a slow line has its download too. A request that moves no byte for
    # STALL_TIME seconds is given up at once (curl --speed-limit/--speed-time, as garlic.Garlic's): longer than the
    # relay is ever silent while it works (its job deadline is 90 s once the body is in), so only a dead connection
    # trips it, instead of waiting out the whole 420 s.
    TIMEOUT = 420                   # seconds for one whole request: sending the save, the job and the answer
    STALL_TIME = 150                # seconds with no byte sent or received before a request is given up
    BUSY_TRIES = 4                  # tries in all while the service says it is busy (with a Retry-After it can wait for)
    # 1.62.0 (backoff-162, see garlic.Backoff): before each save is sent, the service's status is asked (place); while it
    # shows no free place nothing is sent, and it is asked again after BUSY_EVERY seconds, then twice that each time, up
    # to BUSY_EVERY_MAX, each gap stretched by up to JITTER of itself. A busy answer to a save that was sent (a status
    # that can't be read, or another copy of Save Garage was quicker) waits its Retry-After, or the backoff's gap when
    # that is longer. A Retry-After of up to BUSY_WAIT seconds is waited out within the request (it was 60, and a longer
    # one ended the try at once); a longer one ends this try, and FailoverGarlic's free wait waits it out in full.
    BUSY_WAIT = 600                 # the longest Retry-After waited out within one request
    BUSY_EVERY = 30
    BUSY_EVERY_MAX = 240
    JITTER = 0.25
    # seconds a status() answer is used for by a request's first look (place): FailoverGarlic asks status() just before
    # it starts a hedge, so that answer is used instead of asking again at once
    PLACE_FRESH = 1.0
    # 1.61.0: seconds before each new try after the web server in front of the service answered with its own error
    # (front_answer); after the last one the request ends with BackupFrontError, and FailoverGarlic's free wait goes on
    # trying within the queue-wait setting. No new try with busy_tries=1 (a hedge: it ends at once).
    FRONT_WAITS = (15, 30, 60)

    def __init__(self, url=None, token=None, version='', sleep=time.sleep, signer=None):
        self.url = (url or CRYPT_URL).rstrip('/')
        self.token = token if token is not None else load_token()
        self.version = version
        self.sleep = sleep
        self.rand = None                                # the backoff's jitter source (garlic.Backoff), None: random
        self._heard = None                              # (time.monotonic(), status_info's answer) as status() last heard it
        self.signer = _signer(self.token, signer)      # installtoken.Signer: shared token, or per-install for the pool
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
                     if os.name == 'nt' else __import__('shutil').which('curl') or 'curl')

    def available(self):
        return bool(self.signer and self.signer.available())

    def reachable(self):
        """Whether it can be used (an official build). Nothing is sent to find out."""
        return self.available()

    def status_url(self):
        if STATUS_URL:
            return STATUS_URL
        base = self.url[:-len('/crypt')] if self.url.endswith('/crypt') else self.url.rsplit('/', 1)[0]
        return base + '/status'

    def status(self):
        """The service's state now: 'idle' (a job would start at once), 'queued' (a job is running, one would wait),
        'busy' (its queue is full), 'down' (its worker isn't answering), 'off', or 'unknown' when it can't be told (no
        token, no answer, an older relay without the endpoint, too many asks). Sends no token and nothing of a save."""
        if not self.token:
            return 'unknown'
        info = self.status_info()
        self._heard = (time.monotonic(), info)          # for the first look of a hedge that starts now (place)
        return 'unknown' if info is None or info.get('limited') else info['crypt']

    def status_info(self):
        """GET /relay/status as {'crypt': one of STATES or 'unknown', 'running', 'waiting', 'slots', 'queue'} (each count an
        int, or None when it gave none), {'crypt': 'unknown', 'limited': True, 'retry_after': seconds or None} when it
        asked to be asked less often (HTTP 429), or None when it can't be read (no answer, another status, not JSON, an
        older relay without it). Sends no token and nothing of a save: a few hundred bytes either way."""
        cmd = [self.curl, '-q', '-sS'] + garlic.revoke_args(self.curl) + [
               '-m', str(self.STATUS_TIMEOUT), '--connect-timeout', str(self.STATUS_TIMEOUT),
               '-H', 'Accept: application/json'] + list(garlic.ANSWER_ARGS) + ['-o', '-', self.status_url()]
        return self._status_info(cmd)

    def _status_info(self, cmd):
        try:
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=self.STATUS_TIMEOUT + 5,
                               creationflags=NOWIN, env=garlic.curl_env())
        except (subprocess.SubprocessError, OSError):
            return None
        code, headers, out = garlic.parse_response(r.stdout)
        if garlic.curl_exit(r.returncode, r.stdout, cmd) != 0:
            return None
        if code == 429:
            return {'crypt': 'unknown', 'limited': True, 'retry_after': retry_after(headers.get('retry-after'))}
        if code != 200:
            return None
        try:
            d = __import__('json').loads(out[:4096])
        except ValueError:
            return None
        if not isinstance(d, dict):
            return None

        def count(k):
            v = d.get(k)
            return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
        v = d.get('crypt')
        out = {'crypt': v if v in STATES else 'unknown', 'running': count('running'), 'waiting': count('waiting'),
               'slots': count('slots'), 'queue': count('queue')}
        if count('free') is not None:           # a newer relay: the job slots free now, said outright
            out['free'] = count('free')
        return out

    @staticmethod
    def free_place(info):
        """What a status_info answer says of sending a save now: 'free' (a job would start at once: 'idle', or, from a
        status without a state it knows, fewer jobs running and waiting than it has slots), 'wait' (busy, a full queue,
        queued behind a job, its worker down, or the status asking to slow down), 'off', or 'unknown' (it can't be told:
        the save is sent, as before 1.62.0). 'queued' is a wait: the relay then gives the next free slot to the request
        already waiting, so a save sent now would mostly be told busy once it is all sent. A newer relay's 'free' (the
        job slots free now), when it gives one, decides, unless the state is off or down; without it, the state does."""
        if info is None:
            return 'unknown'
        if info.get('limited'):
            return 'wait'
        state = info.get('crypt')
        free = info.get('free')
        if isinstance(free, int) and not isinstance(free, bool) and state not in ('off', 'down'):
            return 'free' if free > 0 else 'wait'
        if state == 'idle':
            return 'free'
        if state == 'off':
            return 'off'
        if state in STATES:
            return 'wait'
        running, waiting, slots = info.get('running'), info.get('waiting'), info.get('slots')
        if running is None or slots is None:
            return 'unknown'
        return 'free' if running + (waiting or 0) < slots else 'wait'

    def place(self, fresh=False):
        """(free_place's answer, status_info's) now: asked before each save is sent (1.62.0). fresh: an answer heard
        less than PLACE_FRESH seconds ago is used (a request's first look, just after FailoverGarlic asked)."""
        heard = self._heard
        if fresh and heard is not None and time.monotonic() - heard[0] < self.PLACE_FRESH:
            info = heard[1]
        else:
            try:
                info = self.status_info()
            except Exception:
                info = None
        return self.free_place(info), info or {}

    # ---- the three jobs
    # busy_tries: tries in all while the service says it is busy, BUSY_TRIES unless given. garlic.FailoverGarlic gives 1
    # when it tries the service early, while GarlicSaves still has the job queued: a busy answer then ends the try at once.
    def decrypt(self, image_path, out_dir, on_status=None, *, busy_tries=None, stop=None):
        """Encrypted image -> extracted into out_dir; returns the top-level folder (as Garlic.decrypt)."""
        import localworker
        name = self._name(image_path)
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.join(out_dir, '.%s.backup-%s' % (name, uuid.uuid4().hex))
        result, staged = base + '.zip', base + '.d'
        try:
            self._call('decrypt', image_path, 'application/octet-stream', name, '', result, on_status, busy_tries, stop)
            try:
                return localworker._extract(result, out_dir, staged)
            except localworker.LocalWorkerError as e:
                raise BackupError(str(e).replace('local worker', 'backup service')) from None
        finally:
            localworker._remove(result, staged)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, busy_tries=None, stop=None):
        """The workspace ZIP of a decrypted save's folder -> the encrypted image for account_id_hex, at out_path."""
        return self._image('encrypt', workspace_zip, 'application/zip', '', account_id_hex, out_path, on_status, busy_tries,
                           stop)

    def resign(self, image_path, account_id_hex, out_path, on_status=None, *, busy_tries=None, stop=None):
        """An encrypted image -> the same save signed for another PSN account, at out_path."""
        return self._image('resign', image_path, 'application/octet-stream', self._name(image_path), account_id_hex,
                           out_path, on_status, busy_tries, stop)

    @staticmethod
    def _name(path):
        name = os.path.basename(path)
        if not NAME_RE.match(name):
            raise BackupError("backup service: the save's file name isn't one it takes")
        return name

    def _image(self, op, src, ctype, name, account, out_path, on_status, busy_tries=None, stop=None):
        if not isinstance(account, str) or not ACCOUNT_RE.match(account):
            raise BackupError('backup service: the account ID must be 16 hex digits')
        folder = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(folder, exist_ok=True)
        base = os.path.join(folder, '.%s.backup-%s' % (os.path.basename(out_path), uuid.uuid4().hex))
        result = base + '.bin'
        try:
            self._call(op, src, ctype, name, account, result, on_status, busy_tries, stop)
            with open(result, 'rb') as f:
                head = f.read(2)
            if os.path.getsize(result) < 0x1000 or head == b'PK':
                raise BackupError('backup service: the %s result is not a save image' % op)
            os.replace(result, out_path)
            return out_path
        finally:
            try:
                os.remove(result)
            except OSError:
                pass

    # ---- the request
    def _call(self, op, src, ctype, name, account, dest, on_status, busy_tries=None, stop=None):
        """POST the file src to the relay, signed, and leave a 200's body at dest. Before each try the service's status
        is asked (place, 1.62.0): while it shows no free place nothing is sent; it is asked again after a growing gap
        (garlic.Backoff), and that counts as a busy answer. Waits and tries again while the relay says it is busy (up to
        busy_tries or BUSY_TRIES busy answers or statuses in all; its Retry-After, up to BUSY_WAIT seconds, or the
        backoff's gap when longer), and after each FRONT_WAITS gap while the web server in front of it answers with its
        own error (front_answer: BackupFrontError after the last); raises the Backup* errors otherwise (a busy one with
        the Retry-After it gave). A status that can't be read sends the save, as before 1.62.0, with the same backoff.
        stop, when set, cuts the request or the wait at once (garlic.Cancelled)."""
        tries = max(1, busy_tries or self.BUSY_TRIES)
        front_waits = () if busy_tries == 1 else self.FRONT_WAITS
        if not self.available():
            raise garlic.NotSignedIn()
        h = hashlib.sha256()
        with open(src, 'rb') as f:
            for part in iter(lambda: f.read(1024 * 1024), b''):
                h.update(part)
        digest = h.hexdigest()
        busy, fronts, front_since = 0, 0, None
        backoff = garlic.Backoff(self.BUSY_EVERY, self.BUSY_EVERY_MAX, self.JITTER, self.rand)
        while True:
            if stop is not None and stop.is_set():
                raise garlic.Cancelled()
            place, info = self.place(fresh=busy == 0 and fronts == 0)
            if stop is not None and stop.is_set():
                raise garlic.Cancelled()
            if place == 'off':                  # what the relay answers a save sent now (503 "off"), without sending it
                raise BackupUnavailable(503, 'switched off')
            if place == 'wait':
                busy += 1
                least = info.get('retry_after') or 0
                if busy >= tries:
                    raise BackupBusy(least or None)
                wait = max(backoff.next(), least)
                if on_status:
                    on_status("Save Garage's backup service is busy, checking again in %d s" % math.ceil(wait))
                self._pause(wait, stop)
                continue
            if place == 'free':
                backoff.reset()
            if on_status:
                on_status("sent to Save Garage's backup service")
            status, headers, body = self._post(op, src, ctype, name, account, digest, dest, stop)
            if status == 200:
                if on_status:
                    on_status("done by Save Garage's backup service")
                return
            try:
                os.remove(dest)
            except OSError:
                pass
            code = body.strip() if CODE_RE.match(body.strip()) else b''
            wait = retry_after(headers.get('retry-after'))
            if status in (429, 503) and code in (b'busy', b'rate_limited') and wait is not None:
                busy += 1
                if busy < tries and wait <= self.BUSY_WAIT:
                    wait = max(wait, backoff.next())
                    if on_status:
                        on_status("Save Garage's backup service is busy, checking again in %d s" % math.ceil(wait))
                    self._pause(wait, stop)
                    continue
                e = self._error(status, code.decode('ascii'), headers.get('date'))
                e.retry_after, e.after_free = wait, place == 'free'
                raise e
            if front_answer(status, code):      # 1.61.0: the web server's own error in front of the service
                front_since = time.monotonic() if front_since is None else front_since
                if fronts < len(front_waits):
                    wait = front_waits[fronts]
                    fronts += 1
                    if on_status:
                        on_status("Save Garage's backup service couldn't be reached (HTTP %d from the web server), "
                                  'trying again in %d s' % (status, wait))
                    self._pause(wait, stop)
                    continue
                raise BackupFrontError(status, time.monotonic() - front_since if fronts else None)
            raise self._error(status, code.decode('ascii'), headers.get('date'))

    def _pause(self, wait, stop):
        """Wait `wait` seconds before the next try; stop, when set, ends the wait at once (garlic.Cancelled)."""
        if stop is None or self.sleep is not time.sleep:
            self.sleep(wait)
        elif stop.wait(wait):
            raise garlic.Cancelled()
        if stop is not None and stop.is_set():
            raise garlic.Cancelled()

    @staticmethod
    def _error(status, code, date=None):
        if front_answer(status, code):          # 1.61.0: the web server in front of it, not the service (FRONT_STATUSES)
            return BackupFrontError(status)
        if status == 429:
            return BackupUnavailable(status, 'busy (too many requests from this computer)')
        if status == 503:
            return BackupUnavailable(status, 'busy' if code == 'busy' else 'switched off' if code == 'off' else 'unavailable')
        if status in (502, 504):
            return BackupUnavailable(status, "unavailable (its worker didn't finish the job)")
        if status == 422:
            return BackupJobFailed('backup service: the job failed (%s)' % (code or 'HTTP 422'))
        if status == 401:                       # the request's time was outside the relay's window: this computer's clock
            return clock_error(date)
        if status == 403:                       # the token: a build from source, or a release older than the previous one
            return BackupRefused("backup service: it doesn't take requests from this copy of Save Garage, which isn't an "
                                 'official release or is too old (HTTP 403)')
        return BackupError('backup service: refused the request (HTTP %d%s)' % (status, ', ' + code if code else ''))

    def _post(self, op, src, ctype, name, account, digest, dest, stop=None):
        """One signed POST. Returns (status, headers with lower-case names, body of a non-200, at most 64 bytes)."""
        when = int(time.time())
        auth = self.signer.sign(crypt_message(op, name, account, when, digest))    # per-install folds in the install id
        conf = ['header = "Content-Type: %s"' % ctype, 'header = "Expect:"', 'header = "X-SG-Op: %s"' % op,
                'header = "X-SG-Time: %d"' % when, 'header = "X-SG-Auth: %s"' % auth,
                'header = "X-SG-Ver: %s"' % ''.join(c for c in (self.version or '')[:16] if c.isalnum() or c in '.-')]
        iid = self.signer.headers().get('X-SG-Install')
        if iid:
            conf.append('header = "X-SG-Install: %s"' % iid)
        if name:
            conf.append('header = "X-SG-Name: %s"' % name)
        if account:
            conf.append('header = "X-SG-Account: %s"' % account)
        # on Windows curl runs in the result's folder and gets both files from there (garlic.curl_file), so a folder name
        # Windows' curl can't take never reaches it (1.57.0)
        got, cwd = garlic.curl_file(dest)
        sent = garlic.curl_file(src, cwd)[0] if cwd else str(src)
        got = got if cwd else str(dest)
        cmd = [self.curl, '-q', '-sS'] + garlic.revoke_args(self.curl) + [
               '-m', str(self.TIMEOUT), '--connect-timeout', str(self.CONNECT_TIMEOUT),
               '--speed-limit', '1', '--speed-time', str(self.STALL_TIME),
               '-X', 'POST', '--data-binary', '@' + sent] + list(garlic.ANSWER_ARGS) + ['-o', got,
               '-K', '-', self.url]
        try:
            out, err, returncode = run_stoppable(cmd, ''.join(c + '\n' for c in conf).encode('ascii'), self.TIMEOUT + 15, stop,
                                                 cwd=cwd)
        except (subprocess.SubprocessError, OSError) as e:
            raise BackupNetworkError('network: backup service: ' + type(e).__name__) from None
        returncode = garlic.curl_exit(returncode, out, cmd, cwd)  # an exit 43 after a whole answer is that answer
        cut = cut_answer(returncode, out, dest)
        if cut is not None:                     # answered before it took the whole save, then cut (CUT_EXITS): that answer
            returncode = 0
        if returncode in garlic.LOCAL_FILE_EXITS:   # the save or the result's file on this computer, not the service
            raise garlic.LocalFileError(returncode, str(dest if returncode == 23 else src))
        if returncode != 0:
            raise BackupNetworkError('network: backup service: curl %d' % returncode)
        status, headers, _out = garlic.parse_response(out)
        body = b''
        if status != 200:
            try:
                with open(dest, 'rb') as f:
                    body = f.read(64)
            except OSError:
                pass
            if cut is not None:
                body = cut_code(status, headers, body)
        return status, headers, body


# 1.60.0 (GitHub #359, on 1.59.5): GarlicSaves answered 502, the backup service said busy, and then the job ended with
# "garlic_unreachable network: backup service: curl 55". The relay answers busy (503, Retry-After: 30), rate limited
# (429), switched off, or a refusal of the request's headers (401, 403, 411, 413, ...) before it reads the save, and then
# closes the connection; with the save still being sent (HTTP/2 through Cloudflare) curl prints that answer's status line
# and headers and exits with a send or receive error (garlic.CUT_EXITS: 16, 55, 56, 92), as GarlicSaves' cut answers did
# (garlic.cut_answer, 1.59.4). That read as "no answer at all", so a busy backup ended the job as GarlicSaves unreachable
# instead of being tried again in 30 s. Such an answer is now used as it is, and noted for Show details.
CUT_USED = "curl exit %d after Save Garage's backup service answered HTTP %d before taking the whole request, used"


def cut_answer(returncode, out, body_file=None):
    """The HTTP status of the answer the relay gave before a send or receive error cut the request (garlic.CUT_EXITS),
    or None (any other exit, or no such answer in curl's output). A 4xx or 5xx counts from its status line and headers
    alone (the relay's few-letter reason may not have arrived: cut_code); a 2xx only when all of it came through
    (garlic.complete_response: body_file is where -o put the body, None for standard output). Noted for Show details."""
    if returncode not in garlic.CUT_EXITS or not garlic.HEAD.search(out or b''):
        return None
    status = garlic.parse_response(out)[0]
    if not (400 <= status <= 599 or 200 <= status <= 299 and garlic.complete_response(out, body_file)):
        return None
    garlic.note_http(CUT_USED % (returncode, status))
    return status


def cut_code(status, headers, body):
    """The relay's reason for a cut answer (cut_answer): its body when all of it came through (as long as its
    Content-Length says), else what the answer itself says: a 503 or 429 with a Retry-After is the relay's busy or
    rate_limited (its "off" and a worker that is down come without one), anything else has no reason."""
    length = headers.get('content-length', '').strip()
    if body and CODE_RE.match(body.strip()) and (not length.isdigit() or int(length) == len(body)):
        return body
    if retry_after(headers.get('retry-after')) is not None:
        return {503: b'busy', 429: b'rate_limited'}.get(status, b'')
    return b''


def retry_after(value):
    return garlic.retry_after(value)


def run_stoppable(cmd, stdin, timeout, stop=None, cwd=None):
    """subprocess.run(cmd) with stdin, its output captured, ended at `timeout` seconds (subprocess.TimeoutExpired) or as
    soon as stop is set (the process is killed, garlic.Cancelled). Returns (stdout, stderr, return code). cwd: the
    folder it runs in, when given."""
    where = dict({'cwd': cwd} if cwd else {}, env=garlic.curl_env())     # cmd is curl: its environment as garlic.py's
    if stop is None:
        r = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout, creationflags=NOWIN, **where)
        return r.stdout, r.stderr, r.returncode
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN,
                         **where)
    box = {}

    def talk():
        try:
            box['out'] = p.communicate(stdin)
        except Exception as e:                  # the process was killed under it
            box['error'] = e
    t = __import__('threading').Thread(target=talk, daemon=True)
    t.start()
    end = time.monotonic() + timeout
    while t.is_alive():
        if stop.wait(0.1):
            p.kill(); t.join(5)
            raise garlic.Cancelled()
        if time.monotonic() > end:
            p.kill(); t.join(5)
            raise subprocess.TimeoutExpired(cmd, timeout)
    if 'out' not in box:
        raise subprocess.SubprocessError('curl ended without its output')
    return box['out'][0], box['out'][1], p.returncode


# ---------------------------------------------------------------- The volunteer PS5 pool (ps5-pool/01, 03; 05 step C)
# The pool is savegarage.dev's own worker pool: the same relay endpoints as above (keys, crypt, status), but a request
# is routed by the coordinator to a VOLUNTEER's jailbroken PS5, not the maintainer's one console. That is a materially
# different privacy fact for a save (it is decrypted/encrypted on a community member's console, held in memory only, not
# stored or logged), so the client only ever uses it with the player's explicit consent (engine/app.py pool_* gates, and
# ui/app.js). Transport is identical, so PoolWorker and PoolCrypto are RelayWorker and RelayCrypto pointed at the pool
# base URL and signing with a per-install token (installtoken), with a SERVICE the UI can name as a community console.
POOL_BASE = (os.environ.get('SAVEGARAGE_POOL_URL') or 'https://pool.savegarage.dev').rstrip('/')
POOL_KEYS_URL = os.environ.get('SAVEGARAGE_POOL_KEYS_URL') or POOL_BASE + '/relay/keys'
POOL_CRYPT_URL = os.environ.get('SAVEGARAGE_POOL_CRYPT_URL') or POOL_BASE + '/relay/crypt'
POOL_STATUS_URL = os.environ.get('SAVEGARAGE_POOL_STATUS_URL')     # else PoolCrypto.status_url derives it from the crypt URL
# How the UI names the pool. "A community console" is the honest, player-facing fact (03-admin.md: a volunteer console).
POOL_SERVICE = 'a community console in the Save Garage pool'


class PoolWorker(RelayWorker):
    """Transfer keys (ppr_derive) through the pool. Keys only: the 32-byte handshake in, 40 bytes out, no save, no
    account ID, no sign-in, exactly as the maintainer key relay. Routed to a volunteer console by the coordinator."""
    SERVICE = POOL_SERVICE

    def __init__(self, url=None, token=None, version='', signer=None):
        super().__init__(url=url or POOL_KEYS_URL, token=token, version=version, signer=signer)


class PoolCrypto(RelayCrypto):
    """decrypt, encrypt and resign through the pool. Unlike PoolWorker this carries the save and (for encrypt/resign)
    the PSN account ID to a volunteer's console, so the client sends to it only under the player's crypt consent. Same
    wire as the maintainer backup service; the coordinator routes it to a community worker."""
    SERVICE = POOL_SERVICE

    def __init__(self, url=None, token=None, version='', sleep=time.sleep, signer=None):
        super().__init__(url=url or POOL_CRYPT_URL, token=token, version=version, sleep=sleep, signer=signer)

    def status_url(self):
        if POOL_STATUS_URL:
            return POOL_STATUS_URL
        return super().status_url()
