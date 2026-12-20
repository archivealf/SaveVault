# Save Garage - Copyright (C) 2026 CoreyLyu76 (gta6-save-editor) and NotHGM - GNU GPL v3; NotHGM's parts also carry
# the additional terms in NOTICE. See LICENSE.
"""GarlicSaves client: decrypt, encrypt and transfer-key derivation, and the sign-in that gets this installation its
worker key. Uses curl because Cloudflare blocks Python's own HTTP fingerprint."""
import email.utils, errno, ipaddress, json, math, select, subprocess, sys, tempfile, time, urllib.request, urllib.parse, shutil, os, re, socket, threading, unicodedata, uuid, zipfile
from datetime import datetime, timezone
from pathlib import Path
import curlshim
import winpath
# With SAVEGARAGE_HTTP=python (Save Garage for Android and for iPhone, which have no curl to run) curl's command lines
# below are answered in this process by engine/curlshim.py, with the same output and exit codes; anywhere else this is
# the subprocess module itself.
subprocess = curlshim.subprocess_for_curl()

DEFAULT_SERVER = 'https://garlicsaves.com'
# No worker key is built in. GarlicSaves authorises each installation with the user's own account (Garlic.sign_in);
# engine/app.py keeps the key it gives in config.json in the data folder. For development and tests only, a key can
# come from this environment variable instead.
DEV_KEY_ENV = 'SAVEGARAGE_DEV_WORKER_KEY'
# The User-Agent of every request to GarlicSaves (GitHub #190: some networks get curl's own turned away). engine/app.py
# puts the version in (user_agent()). Nothing about the user or the computer.
PROJECT_URL = 'https://github.com/NotHGM/save-garage'
USER_AGENT = 'SaveGarage (+%s)' % PROJECT_URL
NOWIN = 0x08000000 if os.name == 'nt' else 0
# GarlicSaves takes at most so many jobs a minute from each worker key. A rate limit that comes without a Retry-After is
# taken to last this many seconds.
RATE_WINDOW = 60
# The installation ID GarlicSaves gives this installation at sign-in (_credentials) is sent back on every request that
# carries the worker key, in this header, beside X-Worker-Key, so GarlicSaves can tell its owner's installations apart
# and apply per-install budgets (garlicsaves.com/api/docs: "Install ID header: X-Installation-Id ... beside the key").
# It is sent only when we have one and is NOT required today: GarlicSaves logs a missing installation header "for
# compatibility" rather than rejecting it (docs). TODO: when GarlicSaves starts enforcing it (403 installation_required
# for worker keys), a sign-in must be made to carry one and a request without one must be treated as needing a new
# sign-in; today a key with no stored installation id still works exactly as before.
INSTALL_HEADER = 'X-Installation-Id'
# 1.59.4: names Save Garage on every request to GarlicSaves (its name and version, from the User-Agent), so GarlicSaves
# can spot the app's traffic in its logs and stats, asked for by GarlicSaves. Not a secret and not proof of anything:
# the app is open source. Nothing about the user or the computer.
CLIENT_HEADER = 'X-Client'

# The sign-in: GarlicSaves' device authorisation, adapted from GarlicTransfer 0.4.0 (electron/device_auth.cjs, GPL-3.0).
DEVICE_NAME = 'Save Garage'     # what GarlicSaves calls this installation: the app's name, nothing about the computer
SIGNIN_LIMIT = 600              # seconds a sign-in waits for the user at most (less when its code expires sooner)
SIGNIN_EVERY = 3                # the fewest seconds between two checks, whatever interval GarlicSaves asks for
SIGNIN_SLOWER = 5               # seconds added to the interval each time GarlicSaves asks to slow down (HTTP 429)
SIGNIN_MISSES = 3               # checks in a row that may get no answer, or a 5xx, before the sign-in gives up
# 1.59.0: a 429 to the code request (POST /api/v1/device/code: GarlicSaves allows 20 an hour per network, docs) with a
# Retry-After of at most this many seconds is waited out, with a countdown, and the code asked for once more; a longer
# wait, or none given, ends the sign-in (rate_limited) at once. Never more than one request again: each press of Sign in
# that GarlicSaves turns away counts against the network's allowance, and can keep the limit on.
SIGNIN_RETRY_MAX = 60
CODE_PATH = '/api/v1/device/code'
# 1.59.0: the signed-in account (GET /api/v1/account with the worker key, garlicsaves.com/api/docs, read as GarlicSaves'
# own GarlicTransfer reads it: electron/priority_queue.cjs, parseAccount). Only its username and whether it has Priority
# now are kept (account()); billing dates, the plan's kind and renewal are never kept or shown.
ACCOUNT_PATH = '/api/v1/account'
# What the sign-in accepts from GarlicSaves. A worker key or device code is printable ASCII without spaces, quotes or
# backslashes (it goes in a header, and to curl on its standard input); the code the user types is letters, digits,
# hyphens and spaces; an installation ID letters, digits and ._:-
TOKEN_RE = re.compile(r'[!#-\[\]-~]{16,512}')
DEVICE_CODE_RE = re.compile(r'[!#-\[\]-~]{1,512}')
USER_CODE_RE = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9 -]{0,30}[A-Za-z0-9])?')
INSTALL_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}')
# the words a device answer's "error" (or "status") may hold, lower-case: RFC 8628's and the obvious variants
PENDING = {'authorization_pending', 'pending'}
SLOW_DOWN = {'slow_down'}
EXPIRED = {'expired_token', 'expired', 'token_expired', 'code_expired', 'expired_code'}
DENIED = {'access_denied', 'denied', 'authorization_denied', 'rejected', 'declined'}


def valid_key(v):
    """Whether v can be a worker key."""
    return isinstance(v, str) and TOKEN_RE.fullmatch(v) is not None


def user_agent(version):
    """Save Garage's User-Agent for GarlicSaves: its name and version and where it comes from."""
    v = str(version or '')
    return 'SaveGarage/%s (+%s)' % (v, PROJECT_URL) if re.fullmatch(r'[0-9A-Za-z.+-]{1,32}', v) else USER_AGENT


_PROXY_BAD = re.compile(r'[\s\x00-\x1f\x7f]')   # what curl's -x can't hold: any whitespace (inner) or a control character


def clean_proxy(v):
    """A proxy string safe to hand curl's -x, or '' for one curl would reject with a bad argument. curl exit 43 (a
    libcurl function was given a bad argument) or 5 (unsupported proxy syntax) during the sign-in came down to a proxy
    value curl can't use reaching -x: an empty host (Windows' own proxy set on but blank, which getproxies() turns into
    'https://'), or whitespace or a control character in the value (a proxy pasted into config.json with a stray space
    or a trailing newline, or set in an environment variable the same way). The proxy is the one free-form argument on
    the sign-in curl line built from outside config or the environment; the User-Agent (user_agent()) and the URL are
    not. Surrounding whitespace is stripped and a real proxy (with or without a scheme or user:pass@) is kept unchanged;
    anything curl couldn't use becomes '' so Save Garage goes straight to GarlicSaves instead of handing curl a bad -x."""
    s = str(v or '').strip()
    if not s or _PROXY_BAD.search(s):
        return ''
    scheme, sep, rest = s.partition('://')
    if not sep:
        scheme, rest = '', s
    elif scheme.lower() not in PROXY_SCHEMES:   # 1.58.0: a PAC file's address (pac+http://), ftp://, socks6://: curl
        return ''                               # knows none of them as a proxy (exit 7 "Unsupported proxy scheme")
    user, at, where = rest.rpartition('@')      # a user:pass@ is fine (the last @ ends it); the host after it must not be empty
    host, slash, path = where.partition('/')
    if not host or host[0] == ':':              # 'https://', 'http://:3128', 'http:///path': no host for curl to use
        return ''
    if host.startswith('['):                    # an IPv6 address: [address] or [address]:port
        end = host.find(']')
        if end < 2 or host[end + 1:] and not host[end + 1:].startswith(':'):
            return ''
        port = host[end + 2:] if host[end + 1:] else None
    else:
        port = host.split(':', 1)[1] if ':' in host else None
        if '[' in host or ']' in host:
            return ''
    if port is not None and not (port.isdigit() and 0 < int(port) < 65536):
        return ''                               # 1.58.0: 'host:99999', 'host:', 'host:abc': curl exit 5
    if at:                                      # 1.58.0: a password with @, #, / or ? in it, as typed: curl would read the
        user = _USERINFO_ESC.sub(lambda m: urllib.parse.quote(m.group(0), safe=''), user)   # rest as its host (exit 5)
    return (scheme + '://' if sep else '') + user + at + host + slash + path


# The proxy schemes curl takes for -x (and in http_proxy and the like); anything else is refused (curl exit 7)
PROXY_SCHEMES = ('http', 'https', 'socks', 'socks4', 'socks4a', 'socks5', 'socks5h')
# In a proxy's user:pass, what has to be %-encoded for curl to find the host after it: '@', '#', '/', '?', and a '%'
# that doesn't start a %XX escape already there
_USERINFO_ESC = re.compile(r'[@#/?\[\]]|%(?![0-9A-Fa-f]{2})')
# The proxy variables curl reads itself when it isn't given -x (lower-case http_proxy only: curl ignores HTTP_PROXY)
PROXY_VARS = ('http_proxy', 'https_proxy', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY')


def proxy_env_problems(env=None):
    """{variable: cleaned value ('' when curl can't use it at all)} of the proxy variables curl would read itself whose
    value isn't one it takes as it is (clean_proxy). Names only ever leave this module, never the values."""
    env = os.environ if env is None else env
    out = {}
    for n in PROXY_VARS:
        if n in env and env[n]:
            v = clean_proxy(env[n])
            if v != env[n]:
                out[n] = v
    return out


def curl_env():
    """The environment curl runs with, or None for this process's own. The packaged Linux app (PyInstaller) runs with
    LD_LIBRARY_PATH pointing at its bundled libraries; a system curl that inherited it would load the bundled libssl
    instead of the one it was built for and fail before sending anything (as the browser opener did in 1.51.0, see
    engine/app.py open_browser). curl gets the library path the app was started with (LD_LIBRARY_PATH_ORIG), or none.
    1.58.0 (Discord #support, a 1.57.0 sign-in still failing with curl exit 43): curl reads http_proxy, https_proxy and
    ALL_PROXY itself when Save Garage gives it no -x. 1.57.0 cleaned the proxy it hands to -x, but a variable it had
    dropped as unusable (a blank or broken HTTPS_PROXY) still reached curl through its environment, and ALL_PROXY was
    never looked at: the same failure. Such a variable is now cleaned the same way (clean_proxy) in curl's environment,
    or left out when nothing in it is usable."""
    bad = proxy_env_problems()
    if not bad and not (sys.platform.startswith('linux') and getattr(sys, 'frozen', False)):
        return None
    e = dict(os.environ)
    if sys.platform.startswith('linux') and getattr(sys, 'frozen', False):
        orig = e.get('LD_LIBRARY_PATH_ORIG')
        if orig:
            e['LD_LIBRARY_PATH'] = orig
        else:
            e.pop('LD_LIBRARY_PATH', None)
    for n, v in bad.items():
        if v:
            e[n] = v
        else:
            e.pop(n, None)
    return e


# Windows' curl (System32, Schannel) checks a certificate's revocation and, by default, fails the whole connection when
# it can't reach the revocation server (CRL or OCSP): curl exit 35, "CRYPT_E_NO_REVOCATION_CHECK (0x80092012)" or
# "CRYPT_E_REVOCATION_OFFLINE (0x80092013)". A firewall, antivirus, proxy or a school, work or ISP network that blocks
# that server is enough (1.57.0: signin_unreachable for a user whose browser worked). --ssl-revoke-best-effort (curl
# 7.70+) keeps the certificate check and still refuses a certificate that IS revoked; it only lets the connection go on
# when the revocation server can't be asked. Never --ssl-no-revoke, never -k. macOS and Linux curl are left as they are.
REVOKE_FLAG = '--ssl-revoke-best-effort'
REVOKE_SINCE = (7, 70)
_REVOKE = {}                                    # curl path -> whether it takes REVOKE_FLAG, asked once (revoke_args)
_REVOKE_LOCK = threading.Lock()
_REVOKE_FAIL = re.compile(r'CRYPT_E_NO_REVOCATION_CHECK|CRYPT_E_REVOCATION_OFFLINE|0x8009201[23]', re.I)


def schannel():
    """Whether curl here is Windows' own (Schannel), the one that fails when a revocation server can't be reached."""
    return os.name == 'nt'


def _takes_revoke_flag(curl):
    """Whether this curl knows REVOKE_FLAG: its version (curl --version's first line) is REVOKE_SINCE or newer."""
    try:
        r = subprocess.run([curl, '--version'], stdin=subprocess.DEVNULL, capture_output=True, timeout=10, env=curl_env(),
                           creationflags=NOWIN)
    except (subprocess.SubprocessError, OSError):
        return False
    m = re.match(rb'\s*curl ([0-9]+)\.([0-9]+)', r.stdout or b'')
    return bool(m) and (int(m.group(1)), int(m.group(2))) >= REVOKE_SINCE


def revoke_args(curl):
    """The arguments every curl Save Garage runs gets for the revocation check: [REVOKE_FLAG] on Windows when its curl
    knows it (asked once per curl, then kept), else none. An older curl gets nothing it would refuse; when it then
    fails that way, revocation_failure() tells so and the page says what to do (tls_revocation_check)."""
    if not schannel():
        return []
    with _REVOKE_LOCK:
        ok = _REVOKE.get(curl)
        if ok is None:
            ok = _REVOKE[curl] = _takes_revoke_flag(curl)
    return [REVOKE_FLAG] if ok else []


def revocation_failure(exit, text):
    """Whether a curl failure is Windows not being able to check the certificate's revocation (exit 35 with
    CRYPT_E_NO_REVOCATION_CHECK or CRYPT_E_REVOCATION_OFFLINE in its words): the error code tls_revocation_check."""
    return exit == 35 and _REVOKE_FAIL.search(str(text or '')) is not None


def revocation_error(e):
    """Whether e is a NetworkError for that (revocation_failure)."""
    return isinstance(e, NetworkError) and revocation_failure(e.exit, e.stderr)


# How every curl Save Garage runs for an answer tells its HTTP status (1.58.0, GitHub #309): from the response headers
# curl prints with ANSWER_ARGS (-D -, before the body when the body comes to standard output too), read by
# parse_response(). Never -w: a Windows curl 8.8.0 (Schannel) in mainland China refused any -w at all with exit 43
# ("-w hello" as much as "-w %{http_code}"), so every sign-in failed with signin_unreachable while the same request
# without -w was answered 201.
ANSWER_ARGS = ('-D', '-')
HEAD = re.compile(rb'HTTP/[^\r\n]*\r?\n(?:[^\r\n]+\r?\n)*\r?\n')    # a response's status line and headers
_STATUS = re.compile(rb'HTTP/[0-9.]+[ \t]+([1-5][0-9][0-9])(?![0-9])')


def parse_response(out):
    """curl's standard output from a run with ANSWER_ARGS -> (HTTP status, headers, body). curl prints each response's
    header block in turn: a proxy's answer to CONNECT ("HTTP/1.1 200 Connection established") or a 100 Continue comes
    before the real one, so the LAST block's status line and headers count; HTTP/2's status line ("HTTP/2 201") reads
    as HTTP/1.1's. headers: a dict with lower-case names. body: what follows the blocks (b'' when -o sent the body to a
    file). Status 0 when there is no status line to read."""
    status, headers, m = 0, {}, HEAD.match(out)
    while m:
        lines = m.group(0).splitlines()
        s = _STATUS.match(lines[0])
        status, headers = (int(s.group(1)) if s else 0), {}
        for line in lines[1:]:
            name, colon, value = line.partition(b':')
            if colon:
                headers[name.strip().lower().decode('latin-1')] = value.strip().decode('latin-1')
        out = out[m.end():]
        m = HEAD.match(out)
    return status, headers, out


# 1.58.0 (GitHub #309, more from the reporter): their exit 43 came only through a VPN in TUN mode, and only after the
# transfer was done: curl had printed the whole answer (and the -w text) and then failed, on closing the connection. So
# an exit 43 whose output holds a whole answer is that answer (curl_exit), and Show details says so (http_notes).
EXIT43_USED = 'curl exit 43 after a complete response, used'
_NOTES, _NOTES_LOCK = [], threading.Lock()


def note_http(what):
    """Remember something about how this run's HTTP went, for Show details (http_notes). Each said once."""
    with _NOTES_LOCK:
        if what not in _NOTES:
            _NOTES.append(what)


def http_notes():
    with _NOTES_LOCK:
        return list(_NOTES)


def complete_response(out, body_file=None):
    """Whether curl's output from a run with ANSWER_ARGS holds a whole answer: a final status line and its headers to
    their blank line, and all of the body. The body is what follows the headers on standard output, or body_file's
    contents when -o sent it to a file (os.devnull: the body was not wanted, the headers are enough). All of it: as
    long as its Content-Length says; without one, a body that parses as JSON (a chunked answer, decoded by curl), or
    none at all for a 204 or 304."""
    status, headers, body = parse_response(out)
    if not 200 <= status <= 599 or not HEAD.search(out):
        return False
    if body_file is not None:
        if os.path.normcase(str(body_file)) == os.path.normcase(os.devnull):
            return True
        try:
            with open(body_file, 'rb') as f:
                body = f.read()
        except OSError:
            return False
    length = headers.get('content-length', '').strip()
    if length:
        return length.isdigit() and int(length) == len(body)
    if not body:
        return status in (204, 304)
    try:
        json.loads(body)
    except ValueError:
        return False
    return True


def curl_exit(returncode, out, cmd=(), cwd=None):
    """curl's exit code as the callers go by: 0 for an exit 43 after a complete response (complete_response), which is
    used as it is and noted for Show details (EXIT43_USED); any other code as it is. cmd: curl's command line, whose
    -o names the body's file (none, or -o -: standard output); cwd: the folder curl ran in, for a relative -o."""
    if returncode != 43:
        return returncode
    cmd = [str(a) for a in cmd]
    where = [i for i, a in enumerate(cmd[:-1]) if a in ('-o', '--output')]
    body_file = cmd[where[-1] + 1] if where else '-'
    body_file = None if body_file == '-' else os.path.join(cwd, body_file) if cwd else body_file
    if complete_response(out, body_file):
        note_http(EXIT43_USED)
        return 0
    return returncode


# 1.59.4 (live test, 12 Dec 2026): GarlicSaves (or Cloudflare in front of it) can answer a save job's upload with HTTP
# 429 or a 5xx before it has read the whole save, and then cut the connection. curl has printed that answer's status line
# and headers, but exits with a send or receive error (16 HTTP/2 framing, 55 send, 56 receive, 92 HTTP/2 stream), which
# read as "no answer": the job log said "no answer from it" while GarlicSaves was limiting requests. Such an answer is
# used as it is (its status and headers are all a 429 or a 5xx needs) and noted for Show details.
CUT_EXITS = (16, 55, 56, 92)
CUT_USED = 'curl exit %d after GarlicSaves answered HTTP %d before taking the whole request, used'


def cut_answer(returncode, out):
    """The HTTP status of a 429 or 5xx answer curl printed before a send or receive error cut the request (CUT_EXITS),
    or None (any other exit, or no such answer in out)."""
    if returncode not in CUT_EXITS or not HEAD.search(out or b''):
        return None
    status = parse_response(out)[0]
    return status if status == 429 or 500 <= status <= 599 else None


# What Show details may say about curl's own words: no address, host name (but GarlicSaves'), user name or token.
_IPV4 = re.compile(r'(?<![\w.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![\w.])')
_IPV6 = re.compile(r'(?<![\w:])(?=[0-9A-Fa-f:]*[0-9A-Fa-f])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?:%[\w.-]+)?(?![\w:])')
# A host name is never part of a path: not after '/' nor after a single backslash (C:\Windows\System32\curl.exe
# stays, GitHub #280), but still after two or after \UNC\, where a Windows path names its server (\\server.lan\share).
_HOST = re.compile(r'(?<![\w./-])(?:(?<!\\)|(?<=\\\\)|(?<=\\UNC\\)|(?<=\\unc\\))((?:[A-Za-z0-9-]+\.)+[A-Za-z][A-Za-z0-9-]*[A-Za-z])(?![\w-])')
_USERINFO = re.compile(r'(://)[^/\s@]*@')


def scrub_net(text, secrets=()):
    """curl's words for Show details: no worker key or device code (secrets), no user name or password in an address,
    no IP address, no host name other than GarlicSaves' (a proxy's or this computer's name), the home folder as ~."""
    s = str(text)
    for t in secrets:
        if t:
            s = s.replace(t, '<token>')
    s = _USERINFO.sub(r'\1<user>@', s)
    home = os.path.expanduser('~')
    if len(home) > 3:
        s = s.replace(home, '~')
    s = _IPV4.sub('<address>', s)
    s = _IPV6.sub('<address>', s)
    s = _HOST.sub(lambda m: m.group(1) if re.fullmatch(r'(?:[\w-]+\.)*garlicsaves\.com', m.group(1), re.I) else '<host>', s)
    return s


def clean_username(v):
    """A GarlicSaves username to show on the page: text without control or formatting characters, at most 64
    characters; '' for anything that isn't text."""
    if not isinstance(v, str):
        return ''
    return ''.join(c for c in v if c == ' ' or unicodedata.category(c)[0] not in 'CZ').strip()[:64]


def web_link(v):
    """Whether v is an http or https address with a host: plain ASCII, no spaces, no user name in front of the host."""
    if not isinstance(v, str) or not 0 < len(v) <= 2048 or any(not 0x21 <= ord(c) <= 0x7e for c in v) or '\\' in v:
        return False
    try:
        u = urllib.parse.urlsplit(v)
        host = u.hostname
    except ValueError:
        return False
    return u.scheme.lower() in ('http', 'https') and bool(host) and '@' not in u.netloc


class GarlicError(Exception):
    pass


class ClockRefused(GarlicError):
    """One of Save Garage's own services (relayworker: the backup key service or the backup service for the save crypto)
    refused a request because its time was too far from the service's own clock: this computer's date and time are wrong
    (HTTP 401 from the relay). Its text is fixed words and how far off the clock is. It is noted as it is raised
    (note_clock), so a job that then fails some other way, GarlicSaves' error or a timeout, can still name the clock,
    the cause the player can fix (clock_refused_since; engine/app.py)."""


_CLOCK = {'at': None, 'error': None}
_CLOCK_LOCK = threading.Lock()


def note_clock(error):
    """Remember a ClockRefused just raised, with when (time.monotonic(): the clock that is wrong doesn't move it)."""
    with _CLOCK_LOCK:
        _CLOCK['at'], _CLOCK['error'] = time.monotonic(), error
    return error


def clock_refused_since(t0):
    """The latest ClockRefused noted at or after t0 (a time.monotonic() value), or None."""
    with _CLOCK_LOCK:
        return _CLOCK['error'] if _CLOCK['at'] is not None and _CLOCK['at'] >= t0 else None


class NotSignedIn(GarlicError):
    """No worker key: Save Garage isn't signed in to GarlicSaves (and no development key is set)."""

    def __init__(self):
        super().__init__('not signed in to GarlicSaves')


class SignInError(GarlicError):
    """Why a sign-in stopped. code: unreachable (no answer from GarlicSaves), rate_limited (HTTP 429 to the first
    request), unavailable (a 5xx), expired (the code ran out first, or GarlicSaves said so), refused (GarlicSaves turned
    the sign-in down), tls_revocation_check (Windows couldn't check GarlicSaves' certificate's revocation: curl exit 35,
    revocation_failure), bad_link (a sign-in link that isn't an http or https address), redirected (1.60.0: a 3xx, from
    something on the network, never followed: Redirected), bad_answer (an answer Save Garage doesn't understand) or
    cancelled. status: the HTTP status of the answer it stopped at, if any. Its text is these two
    only, never GarlicSaves' words, which could quote a key. detail: for unreachable, redirected and tls_revocation_check, what
    curl did (Garlic.diagnose: its exit code and scrubbed words, which curl, whether a proxy was used), for Show
    details; never in the text. wait: for rate_limited, the seconds GarlicSaves' Retry-After asked for, when it gave one."""

    def __init__(self, code, status=None, detail=None, wait=None):
        self.code, self.status, self.detail, self.wait = code, status, detail, wait
        super().__init__('GarlicSaves sign-in: %s%s' % (code, ' (HTTP %d)' % status if status is not None else ''))


class GarlicRefused(GarlicError):
    """GarlicSaves answered and turned the request down; `reason` says why. Its text holds the HTTP status and the wait
    only, never the server's own words, which can quote what was sent."""
    reason = what = None

    def __init__(self, status, retry_after=None):
        self.status, self.retry_after = status, retry_after
        wait = ', retry after %d s' % retry_after if retry_after is not None else ''
        super().__init__('GarlicSaves %s (HTTP %d%s)' % (self.what, status, wait))


class RateLimited(GarlicRefused):
    """HTTP 429: the worker key sent more jobs in the last minute than GarlicSaves takes from one key. retry_after is the
    wait it asked for, in seconds, or None when it gave none."""
    reason, what = 'rate_limited', 'is limiting requests'


class KeyDisabled(GarlicRefused):
    """HTTP 401, or a 403 from GarlicSaves' API: the worker key isn't accepted (the sign-in was turned off or has
    expired) or this kind of job is turned off for it."""
    reason, what = 'key_disabled', 'turned the request down for this worker key'


class BadRequest(GarlicRefused):
    """HTTP 400: GarlicSaves found a value in the request invalid."""
    reason, what = 'bad_request', 'called the request invalid'


class Unavailable(GarlicError):
    """HTTP 5xx: GarlicSaves, or Cloudflare in front of it, couldn't take the request (down or overloaded). Not a
    refusal: nothing is wrong with the request or the key. Its text is the HTTP status only, never the server's words."""

    def __init__(self, status):
        self.status = status
        super().__init__('GarlicSaves is unavailable (HTTP %d)' % status)


class FrontDown(Unavailable):
    """1.61.0: the web server in front of Save Garage's backup service answered with an error of its own, not the
    service's (relayworker.FRONT_STATUSES: nginx's 500 when it ran out of connections, a 502 or 504, Cloudflare's 520 to
    527 when the connection behind it dropped or timed out), with none of the relay's one-word reasons. An Unavailable,
    so it is tried again like a busy backup (FailoverGarlic's free wait) and never ends a job as "internal". seconds: how
    long the answers went on when the job gave up (None: not known). engine/app.py ends a job with backup_unreachable."""

    def __init__(self, status, seconds=None):
        self.status, self.seconds = status, seconds
        minutes = round(seconds / 60) if seconds is not None and seconds >= 60 else 0
        GarlicError.__init__(self, "Save Garage's backup service couldn't be reached (HTTP %d from the web server)%s"
                             % (status, ' for %d minute%s' % (minutes, '' if minutes == 1 else 's') if minutes else ''))


# the backup's on_status words while it tries again after its web server's own error (relayworker.RelayCrypto._call)
FRONT_SAID = re.compile(r"backup service couldn't be reached \(HTTP (\d{3}) from the web server\)")


# 1.59.5: GarlicSaves' own verdict in its public stats (/api/v1/stats "health", added by GarlicSaves for apps to read).
# "online" is up; these mean it is not taking jobs. Any other value, or none, goes by its workers online (none given:
# up, as a 200 always was).
HEALTH_DOWN = frozenset(('offline', 'down', 'maintenance', 'outage', 'unavailable'))


def stats_health(body):
    """Whether GarlicSaves' stats answer (body: its bytes) says it is up: its "health" when it gives one, else its
    workers online, else True (a 200 with no stats in it, as before 1.59.5)."""
    try:
        d = json.loads((body or b'{}').decode('utf-8', 'replace'))
    except ValueError:
        return True
    if not isinstance(d, dict):
        return True
    h = d.get('health')
    if isinstance(h, str) and h.strip():
        h = h.strip().lower()
        if h == 'online':
            return True
        if h in HEALTH_DOWN:
            return False
    w = d.get('workers_online')
    return w > 0 if isinstance(w, (int, float)) and not isinstance(w, bool) else True


class Challenged(Unavailable):
    """1.59.3 (12 Dec 2026): Cloudflare in front of GarlicSaves answers with its browser check ("Just a moment...",
    HTTP 403 with cf-mitigated: challenge, an HTML page) instead of passing the request on. No app can pass that check,
    and it isn't about the key, the save or this computer: GarlicSaves is unavailable to apps until it is lifted. So it
    is an Unavailable (RETRYABLE: the backup service gets the job), never a sign-in refusal or "internal"."""

    def __init__(self, status):
        GarlicError.__init__(self, "GarlicSaves' Cloudflare protection is blocking apps right now (HTTP %d browser check)" % status)
        self.status = status


class UploadFailed(Unavailable):
    """GitHub #363 (1.59.6): GarlicSaves' upload API (a save in parts, Garlic._upload_chunks) didn't take the save: an
    answer it has no other meaning for (HTTP 400, 409 after a fresh start, any other 4xx), or no upload ID. That is
    GarlicSaves' side, not the save's, the key's or this computer's, so it is an Unavailable (RETRYABLE: the backup
    service gets the job; engine/app.py ends a job with garlic_unavailable), never "internal". Its text is the HTTP
    status (or what was missing) only, never the server's words."""

    def __init__(self, status, what=None):
        GarlicError.__init__(self, "GarlicSaves' upload didn't take the save (%s)" % (what or 'HTTP %d' % status))
        self.status = status


class UploadConflict(UploadFailed):
    """GitHub #363: GarlicSaves answered a request of a chunked upload with a 409 (the upload is in a state that conflicts
    with the request: its ID expired, or it already has the part) or a 404/410 (no such upload any more), and that
    request's own earlier try can't explain it. _upload_chunks starts the whole upload once more with a fresh init; a
    second one is raised as it is (an UploadFailed)."""


REACH_PATH = '/api/v1/stats'     # what reachable() asks (1.59.4): part of the API, public, no key


def _challenge(status, headers):
    """Whether an answer is Cloudflare's browser check rather than GarlicSaves' own answer."""
    h = headers or {}
    if str(h.get('cf-mitigated', '')).lower().strip() == 'challenge':
        return True
    return status == 403 and 'text/html' in str(h.get('content-type', '')).lower()


class JobFailed(GarlicError):
    """The job ran and its worker ended it as failed (GarlicSaves' status 'failed', e.g. 'No saves could be decrypted' for
    one Autosave of a download whose five manual saves decrypted fine). Nothing is wrong with the request, the key or
    the connection, so it is about this one file: a download leaves that slot out and goes on (app.load_slot). Its text
    is the worker's own error message."""


class JobTimedOut(GarlicError):
    """GarlicSaves accepted a save job but did not finish within the polling budget."""


# secapp-160: the most a save job's result archive may hold (as localworker.py's own results): entries, and bytes unpacked
# in all. A save folder is a few hundred megabytes at most.
RESULT_MAX_ENTRIES = 4096
RESULT_MAX_UNPACKED = 1 << 30


class BadResult(GarlicError):
    """A save job finished, but what came back isn't what the job makes (not a ZIP, not one save image, an empty
    archive), or the caller's own check of it (FailoverGarlic's check) turned it down. About the service that made it,
    not the save: FailoverGarlic has the other service do the job."""


class ResultRefused(BadResult):
    """FailoverGarlic's check (the caller's) turned down what a service sent back: service is 'garlic' or 'backup',
    error is what the check raised (for a decrypt, Save Garage's damaged-copy check: app.DamagedCopy). The reason the
    other service is asked, in FailoverGarlic's notify."""

    def __init__(self, service, error):
        super().__init__('%s: its result was refused (%s)' % (service, type(error).__name__))
        self.service, self.error = service, error


class QueueWaitOver(JobTimedOut):
    """GitHub #253: a request waited in GarlicSaves' queue for as long as the user lets Save Garage wait (Garlic.queue_wait,
    the queue-wait setting) and GarlicSaves still hadn't done it. A JobTimedOut, so the backup can still take the job
    (FailoverGarlic.RETRYABLE); engine/app.py ends a job with garlic_queue_cap for it. Its text is the wait only."""

    def __init__(self, seconds):
        self.seconds = seconds
        super().__init__("waited %d min in GarlicSaves' queue, the most Save Garage is set to wait" % max(1, round(seconds / 60)))


class QueueBusy(GarlicError):
    """A save job waited long enough in GarlicSaves' queue (or its queue is long, or GarlicSaves stopped answering for a
    moment) to have the backup try it too. Never raised: FailoverGarlic's notify gets it as the reason the fallback
    stepped in early."""


class FreeWait(QueueBusy):
    """1.59.4: FailoverGarlic's notify hears it while a save job waits for GarlicSaves (rate limited, or its free queue
    closed) and Save Garage's backup service (busy) at once, trying both: its text says what is waited for. Never raised."""


class FreeWaitOver(QueueWaitOver):
    """1.59.4: a save job waited as long as the queue-wait setting allows for GarlicSaves (limiting requests, or its free
    queue closed) and Save Garage's backup service (busy), and neither took it. A QueueWaitOver (garlic_queue_cap)."""

    def __init__(self, seconds, why='closed'):
        QueueWaitOver.__init__(self, seconds)
        what = "GarlicSaves' free queue to reopen" if why == 'closed' else "GarlicSaves' limit to pass"
        GarlicError.__init__(self, "waited %d min for %s and for Save Garage's backup service, which stayed busy, the most "
                                   "Save Garage is set to wait" % (max(1, round(seconds / 60)), what))
        self.why = why


class ResultPending(GarlicError):
    """1.59.1: GarlicSaves finished the job (status done), but its result didn't come through: every try of the download
    got no answer or a 5xx (curl 18, 28, 92; HTTP 502, 503). The job is kept (Garlic.kept_job), so the next try of the
    same save (Try again) fetches that job's result and sends no new job. job_id: the job; cause: the last download
    error. engine/app.py ends a job with garlic_result_pending for it."""

    def __init__(self, job_id, cause):
        super().__init__("GarlicSaves finished job %s, but its result didn't come through (%s)" % (job_text(job_id), cause))
        self.job_id, self.cause, self.garlic_job = job_id, cause, job_id


class JobGone(GarlicError):
    """A job kept from an earlier try is no longer at GarlicSaves (HTTP 404 or 410 to its status, or a status saying it
    was called off or expired): the save is sent as a new job. Never leaves Garlic."""


def _rate_text(per_second):
    """Bytes a second as Show details says them: '1 KB/s' for 1024, '300 bytes/s' under 1 KB/s."""
    return '%g KB/s' % round(per_second / 1024, 1) if per_second >= 1024 else '%d bytes/s' % per_second


def _span_text(seconds):
    """Seconds as Show details says them: '30 min' for 1800, '90 s' under 2 minutes."""
    return '%g min' % round(seconds / 60, 1) if seconds >= 120 else '%g s' % round(seconds)


def job_text(job_id):
    """A job ID as the log shows it: letters, digits and . _ - only, 64 at most."""
    return re.sub(r'[^A-Za-z0-9._-]', '', str(job_id or ''))[:64] or '?'


def _short_error(e):
    """A few words for the log about a request that failed: its HTTP status, or curl's error (the key is never in it)."""
    if isinstance(e, Unavailable):
        return 'HTTP %d' % e.status
    if isinstance(e, NetworkError) and e.exit is not None:
        return 'curl %d' % e.exit
    return str(e)[:80]


def _fingerprint(path, members=False):
    """What a save job's file holds, for telling the same request apart from another (Garlic.job_key): SHA-256 of the
    file, or with members (an encrypt's workspace ZIP, written again for each try) of its members' names, sizes and
    CRCs, so a ZIP rebuilt from the same folder has the same fingerprint. None when the file can't be read."""
    import hashlib
    h = hashlib.sha256()
    try:
        p = winpath.long_path(os.fspath(path))
        st = os.stat(p)
        seen = (os.path.abspath(p), st.st_size, st.st_mtime_ns, members)
        with _FP_LOCK:
            if seen in _FP_SEEN:
                return _FP_SEEN[seen]
        if members and zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as zf:
                for i in sorted(zf.infolist(), key=lambda i: i.filename):
                    h.update(('%s\0%d\0%08x\n' % (i.filename, i.file_size, i.CRC)).encode('utf-8', 'replace'))
        else:
            with open(p, 'rb') as f:
                for part in iter(lambda: f.read(1 << 20), b''):
                    h.update(part)
    except (OSError, ValueError, zipfile.BadZipFile, TypeError):
        return None
    with _FP_LOCK:
        if len(_FP_SEEN) >= 64:
            _FP_SEEN.clear()
        _FP_SEEN[seen] = h.hexdigest()
    return h.hexdigest()


_RESULT_NOTES = threading.local()   # on_status of the result being downloaded in this thread (Garlic._fetch)
_FP_SEEN = {}                   # (path, size, mtime, members) -> fingerprint: a file is read once per try, not twice
_FP_LOCK = threading.Lock()


class Cancelled(Exception):
    """The user cancelled the job (Garlic.stop was set) while a save job was being waited for. Not a GarlicError, so
    nothing that handles GarlicSaves' own errors turns it into one; engine/app.py ends the job as cancelled."""


class NetworkError(GarlicError):
    """No answer from GarlicSaves at all: curl failed (no connection, a timeout with nothing received, a DNS or proxy
    failure). Its text starts with 'network: ' and never holds the worker key. exit: curl's exit code, None when curl
    didn't run or didn't end (timeout); stderr: curl's own words, the key taken out."""

    def __init__(self, text, exit=None, stderr=''):
        super().__init__(text)
        self.exit, self.stderr = exit, stderr


class Redirected(NetworkError):
    """1.60.0 (Discord, "signin_bad_answer" with HTTP 303 on 1.59.5, while GarlicSaves itself answered our own requests 201
    and 400 with no redirect): something between this computer and GarlicSaves answered a request with a redirect (a 3xx
    but 304): a captive portal or Wi-Fi login page, a proxy, a VPN, an ISP or DNS filter, or a security suite's web
    protection. Save Garage never follows one (curl runs without -L, and -q keeps a ~/.curlrc out): the worker key and the
    device code must never go to another host. It is a NetworkError, because GarlicSaves never got the request, so it is
    tried again and handed to the backup like no answer at all. status: the HTTP status; where: redirect_target() of its
    Location, the host only (never its path or query)."""

    def __init__(self, status, where):
        self.status, self.where = status, where
        said = 'redirected (HTTP %d) to %s, not followed' % (status, where)
        super().__init__('network: something on this network ' + said, None, said)


def redirected(status):
    """Whether an HTTP status is a redirect Save Garage won't follow (any 3xx but 304, which isn't one)."""
    return 300 <= status <= 399 and status != 304


_PLAIN_HOST = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*')


def redirect_target(location):
    """Where a redirect pointed, for Show details: the host of its Location only, never its path, query, fragment, port or
    a user name or password in it. An IP address is not shown (as scrub_net): '<address> (local network)' or '<address>'.
    'no Location header' when there is none, 'the same host' for a relative one, '<host>' for anything that isn't a plain
    host name."""
    loc = str(location or '').strip()
    if not loc:
        return 'no Location header'
    if '://' not in loc and not loc.startswith('//'):
        return 'the same host'
    try:
        host = urllib.parse.urlsplit(loc).hostname
    except ValueError:
        return '<host>'
    if not host:
        return '<host>'
    host = host.rstrip('.').lower()
    try:
        ip = ipaddress.ip_address(host.split('%', 1)[0])
    except ValueError:
        ip = None
    if ip is not None:
        return '<address> (local network)' if ip.is_private or ip.is_link_local or ip.is_loopback else '<address>'
    return host if len(host) <= 253 and _PLAIN_HOST.fullmatch(host) else '<host>'


class LocalFileError(FileNotFoundError):
    """curl couldn't read the save it was to send (exit 26) or write the answer it got (exit 23): a file or folder on this
    computer, not GarlicSaves or the connection (1.57.0: these were NetworkErrors, so a missing folder or a path Windows
    couldn't open ended as "can't reach GarlicSaves", and was taken for an outage). Not a GarlicError: nothing retries it
    or sends it to the backup, which would only meet the same file. An OSError with the file's name (filename), so
    engine/app.py's path_fail names the folder; exit: curl's exit code; writing: whether curl was writing it (exit 23, which
    a full drive gives too)."""

    def __init__(self, exit, path, stderr=''):
        what = 'write' if exit == 23 else 'read'
        super().__init__(errno.ENOENT, "curl couldn't %s a file on this computer (curl exit %d)" % (what, exit), path)
        self.exit, self.stderr, self.writing = exit, stderr, exit == 23


LOCAL_FILE_EXITS = (23, 26)    # curl: write error (-o), read error (-F, --data-binary @): the local file it was given
# Windows' curl may be built without Unicode file names, and a folder past MAX_PATH can't be opened by it either: on
# Windows the file curl reads or writes is given by its name only, with its folder as curl's current folder (curl_file).
CURL_RELATIVE = os.name == 'nt' and not curlshim.wanted()
CWD_MAX = 258                  # the longest current folder Windows sets for a program (MAX_PATH less the closing \ and NUL)


def curl_file(path, cwd=None):
    """(the name to give curl for path, the current folder to run it in, or None): on Windows (CURL_RELATIVE) the file's
    path from its folder (or from cwd, curl's current folder already), when that is plain ASCII with nothing curl's -F
    reads as a separator, and the folder short enough; else path as it is, and None."""
    path = os.fspath(path)
    if not CURL_RELATIVE:
        return path, None
    full = os.path.abspath(winpath.strip(path))
    folder = cwd or os.path.dirname(full)
    try:
        name = os.path.relpath(full, folder)
    except ValueError:                          # another drive
        return path, None
    if not folder or name in ('', '.') or len(folder) > CWD_MAX or not all(32 < ord(c) < 127 for c in name) \
            or any(c in name for c in ';,"'):
        return path, None
    return name, folder


DOWN_TRIES = 4      # tries in a row of a job's request (_submit), status check (_wait) or result download (_result) that may
                    # get a 5xx, or no answer at all, before Unavailable or NetworkError ends it


def retry_after(value, dates=False, now=None):
    """The seconds a Retry-After header asks for (its number-of-seconds form), or None. dates: its HTTP-date form too
    (seconds from now, `now` a time.time(), 0 for a date already past), as the sign-in reads it (1.59.0)."""
    v = (value or '').strip()
    if re.fullmatch(r'[0-9]{1,7}', v):
        return int(v)
    if not dates or not v or len(v) > 64:
        return None
    try:
        t = email.utils.parsedate_to_datetime(v)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if t is None:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return max(0, math.ceil(t.timestamp() - (time.time() if now is None else now)))


# 1.62.0 (backoff-162; savegarage.dev's analytics for 30 minutes on 14 Dec 2026: 97,064 POST /relay/crypt answered 503
# "busy", 51 GB of saves sent only to be told busy, 44 jobs done). While GarlicSaves' free queue was closed and the backup
# service busy, every waiting copy of 1.61.0 sent its whole save (about 0.5 MB) to the backup every 30 s, about 240
# Mbit/s into the one home connection behind savegarage.dev. A save now goes to the backup service only when its status
# (GET /relay/status, a few bytes) shows a free place (relayworker.RelayCrypto.place); while it stays busy, it is asked
# again after a gap that grows (Backoff), and a Retry-After it gives is waited out in full.
class Backoff:
    """The gap before a busy service is asked again: `base` seconds, then twice that each time in a row, `cap` at most,
    each gap stretched by a random 0 to `jitter` of itself, so thousands of waiting copies of Save Garage don't ask at
    the same moment. Never shorter than the gap before 1.62.0 (base), so a waiting job never ends sooner. reset() after
    a success or a free place: the next gap is `base` again. rand: a function giving a number from 0 to 1 (tests)."""

    def __init__(self, base, cap, jitter=0.25, rand=None):
        import random
        self.base, self.cap, self.jitter = float(base), float(max(base, cap)), max(0.0, float(jitter))
        self.rand = rand or random.random
        self.n = 0

    def nominal(self):
        """The next gap before its jitter."""
        return min(self.cap, self.base * 2 ** min(self.n, 32))

    def next(self):
        """The next gap, in seconds (its jitter added); the one after it is longer, up to cap."""
        gap = self.nominal()
        self.n += 1
        return gap * (1 + self.jitter * min(1.0, max(0.0, float(self.rand()))))

    def reset(self):
        self.n = 0


def _json_object(body):
    try:
        return isinstance(json.loads(body), dict)
    except ValueError:
        return False


def _word(ans):
    """A device answer's "error", else its "status", lower-case ('' when it has neither), to compare with the words
    above. Only compared, never shown."""
    for k in ('error', 'status'):
        v = ans.get(k) if isinstance(ans, dict) else None
        if isinstance(v, str) and v.strip():
            return v.strip().lower()[:64]
    return ''


def _seconds(ans, key, low, high, default):
    """A number of seconds from a device answer: `default` when it is missing or null, None when it isn't a number from
    low to high."""
    v = ans.get(key)
    if v is None:
        return float(default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not low <= v <= high:
        return None
    return float(v)


def _credentials(ans, status):
    """What an authorised sign-in gives: the worker key, the installation ID and the username, checked."""
    key, inst = ans.get('worker_key'), ans.get('installation_id')
    if isinstance(inst, int) and not isinstance(inst, bool) and inst >= 0:
        inst = str(inst)
    if not valid_key(key) or not isinstance(inst, str) or not INSTALL_RE.fullmatch(inst):
        raise SignInError('bad_answer', status)
    # 1.60.0: the sign-in's answer may say whether the account has Priority (GarlicTransfer-iOS Credentials), None if not
    return {'worker_key': key, 'installation_id': inst, 'username': clean_username(ans.get('username')),
            'priority': account_priority(ans), 'until': account_until(ans)}


# 1.60.0 (GitHub #342, a Priority account with no Priority chip): GarlicSaves' docs show GET /api/v1/account only as a
# request (garlicsaves.com/api/docs, the Service example) and never describe its answer. GarlicSaves' own clients read it
# as one JSON object: GarlicTransfer (electron/priority_queue.cjs, parseAccount and membership) and its iOS port
# (ios/Sources/GarlicCore/SupporterMembership.swift, GarlicSavesAccount: username, supporter a boolean, supporter_until,
# subscription_type and next_renewal text or null, auto_renew a boolean or null). Priority is "supporter" true with
# "supporter_until" null or still to come. That answer has never been seen here on a real Priority account, so it is read
# leniently (parse_account): "supporter" as true/false, 1/0 or the words "true"/"false", "yes"/"no", "1"/"0";
# "supporter_until" as ISO 8601 (Z, an offset or none, any fraction, a space for the T, a date alone), an HTTP date
# (RFC 1123, which a Python web server's JSON gives for a date), or Unix seconds or milliseconds; the object at the top or
# under "account", "user" or "data". A "supporter_until" still to come with no "supporter" at all counts as Priority too.
# Nothing else (a plan, a tier) is documented, so nothing else is taken as Priority. The sign-in's own answer (POST
# /api/v1/device/token) may carry "supporter" and "supporter_until" too (GarlicTransfer-iOS Worker.swift, Credentials:
# "optional account metadata"): read the same way, with no request of its own.
ACCOUNT_FIELDS = ('username', 'supporter', 'supporter_until', 'subscription_type', 'auto_renew', 'next_renewal')
ACCOUNT_NESTS = ('account', 'user', 'data')
_YES, _NO = ('true', 'yes', '1'), ('false', 'no', '0')
_BAD = object()                                 # a value that is there but can't be read
_ISO_RE = re.compile(r'(\d{4})-(\d{2})-(\d{2})(?:[Tt ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d{1,9}))?)?)?\s*'
                     r'([Zz]|[+-]\d{2}(?::?\d{2})?|UTC|GMT)?')


def _account_flag(v):
    """"supporter": True or False; None when it isn't there (null too); _BAD when it is there but isn't a yes or a no."""
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    if isinstance(v, str) and len(v) <= 8:
        w = v.strip().lower()
        if w in _YES or w in _NO:
            return w in _YES
    return _BAD


def _account_time(v):
    """A date from GarlicSaves (see ACCOUNT_FIELDS) as a time.time() value; None for null or empty text; _BAD when it
    isn't one Save Garage can read. A date with no zone is taken as UTC. Python 3.9's own ISO reader takes less than
    this, so the ISO form is read here."""
    if v is None:
        return None
    if isinstance(v, bool):
        return _BAD
    if isinstance(v, str):
        v = v.strip()
        if not v:
            return None
        if len(v) > 64:
            return _BAD
        if re.fullmatch(r'\d{9,13}(\.\d+)?', v):
            v = float(v)
    if isinstance(v, (int, float)):
        if v != v or not 1e8 < v < 1e14:        # NaN, or nowhere near a date from 1973 to the year 5138 (ms: 1973 on)
            return _BAD
        return v / 1000.0 if v >= 1e11 else float(v)
    if not isinstance(v, str):
        return _BAD
    m = _ISO_RE.fullmatch(v)
    if m:
        y, mo, d, h, mi, sec, frac, zone = m.groups()
        try:
            t = datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0), int(sec or 0),
                         int((frac or '0')[:6].ljust(6, '0')), tzinfo=timezone.utc)
        except ValueError:
            return _BAD
        off = 0
        if zone and zone[0] in '+-':
            digits = zone[1:].replace(':', '')
            off = (int(digits[:2]) * 60 + int(digits[2:4] or 0)) * (1 if zone[0] == '+' else -1)
        return t.timestamp() - off * 60
    try:
        t = email.utils.parsedate_to_datetime(v)    # "Mon, 11 Jan 2027 00:00:00 GMT"
    except (TypeError, ValueError, IndexError):
        return _BAD
    if t is None:
        return _BAD
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def _account_object(ans):
    """The object that has the account's fields: the answer itself, or the one under ACCOUNT_NESTS when the answer has
    none of ACCOUNT_FIELDS at its top. None when there is none."""
    if not isinstance(ans, dict):
        return None
    if any(k in ans for k in ACCOUNT_FIELDS):
        return ans
    for k in ACCOUNT_NESTS:
        inner = ans.get(k)
        if isinstance(inner, dict) and any(f in inner for f in ACCOUNT_FIELDS):
            return inner
    return ans


def account_priority(ans, now=None):
    """Whether an answer about the account (GET /api/v1/account, or the sign-in's own) says it has GarlicSaves Priority
    now: True, False, or None when it says nothing Save Garage can read (no "supporter" and no "supporter_until", or one
    that can't be read). Never guessed."""
    a = _account_object(ans)
    if a is None:
        return None
    flag, until = _account_flag(a.get('supporter')), _account_time(a.get('supporter_until'))
    now = time.time() if now is None else now
    if flag is _BAD:
        return None
    if flag is False:
        return False
    if flag is True:
        return None if until is _BAD else until is None or until > now
    # no "supporter": a "supporter_until" still to come is Priority; a past one is not; none says nothing
    if until is None or until is _BAD:
        return None
    return until > now


def account_until(ans, now=None):
    """1.59.3 (GitHub #348): when an answer says the account has Priority now (account_priority True), the time it ends
    (its "supporter_until", a time.time() value), so Save Garage can remember it until then; None when it gives none,
    or doesn't say the account has Priority."""
    a = _account_object(ans)
    if a is None or account_priority(a, now) is not True:
        return None
    until = _account_time(a.get('supporter_until'))
    return until if isinstance(until, float) else None


def parse_account(ans, now=None):
    """GET /api/v1/account's answer, read as GarlicSaves' own clients read it, leniently (see ACCOUNT_FIELDS):
    {'username', 'priority'}, priority True only while the account has GarlicSaves Priority, False when GarlicSaves says
    it hasn't, None when the answer doesn't say in a way Save Garage can read (then nothing is said, never guessed).
    With Priority and an end date ("supporter_until"), 'until' too (1.59.3, account_until): nothing else is kept.
    username '' when there is none. None when the answer isn't an object with the account's name or its Priority."""
    a = _account_object(ans)
    if a is None:
        return None
    name, prio = clean_username(a.get('username')), account_priority(a, now)
    if not name and prio is None:
        return None
    until = account_until(a, now)              # 1.59.3: only with Priority and an end date, to remember it until then
    return dict({'username': name, 'priority': prio}, **({'until': until} if until is not None else {}))


def account_report(status, ans=None, error=None, now=None):
    """One line for Show details about an account check, so a report settles whether GarlicSaves said Priority: the
    HTTP status (or why there was none), which of the account's fields were there and of what kind, and whether
    Priority was found. Never a value: no key, no username, no date (only whether it is still to come)."""
    if status is None:
        why = ''.join(c if c.isprintable() else ' ' for c in scrub_net(error or 'no reply'))
        return 'GarlicSaves account check: no answer (%s); Priority not known' % why[:120]
    head = 'GarlicSaves account check: HTTP %d' % status
    if status != 200:
        return head + ('; GarlicSaves refused the key' if status in (401, 403) else '') + '; Priority not known'
    a = _account_object(ans)
    if a is None:
        return head + "; the answer isn't a JSON object; Priority not known"
    where = next((' (under "%s")' % k for k in ACCOUNT_NESTS if a is not ans and ans.get(k) is a), '')
    now = time.time() if now is None else now
    parts = []
    for k in ACCOUNT_FIELDS:
        if k not in a:
            continue
        v = a[k]
        if k == 'username':
            parts.append('username' + ('' if clean_username(v) else ' (empty)'))
        elif k == 'supporter':
            f = _account_flag(v)
            parts.append('supporter %s' % ('unreadable (%s)' % type(v).__name__ if f is _BAD else
                                           'null' if f is None else str(f).lower()))
        elif k in ('supporter_until', 'next_renewal'):
            t = _account_time(v)
            parts.append('%s %s' % (k, 'unreadable' if t is _BAD else 'null' if t is None else
                                    'still to come' if t > now else 'past'))
        else:
            parts.append(k)
    others = sorted(k for k in a if k not in ACCOUNT_FIELDS and isinstance(k, str) and re.fullmatch(r'[A-Za-z0-9_]{1,32}', k))
    also = '; also %s%s' % (', '.join(others[:12]), ' and more' if len(others) > 12 else '') if others else ''
    found = {True: 'Priority found', False: 'no Priority', None: 'Priority not known'}[account_priority(a, now)]
    return '%s%s; fields: %s%s; %s' % (head, where, ', '.join(parts) or 'none', also, found)


class Derivation:
    """One transfer-key derivation as the transfer code sees it: when it started, how many requests went to GarlicSaves
    and what became of each, and whether it answered and after how long, or gave up and why. Timings, counts and reasons
    only, never a key, a client or server value, the worker key or an account ID, so its summary can go in a job's details."""

    def __init__(self):
        self._lock = threading.Lock()
        self.started = time.monotonic()
        self.requests = 0
        self.statuses = {}                      # request number -> the last thing seen of it (Garlic.derive's on_status)
        self.retry_after = None                 # the wait GarlicSaves asked for when it rate limited a request, in seconds
        self.held_for = None                    # seconds the relay was to hold it without asking (OracleRelay's pause)
        self.by_local = False                   # the local worker served this derivation (key failover)
        self.by_first = False                   # ... as the user's own worker, asked before GarlicSaves (1.56.0)
        self.local_name = None                  # who that was: 'the Save Garage relay' or 'the local worker' (its SERVICE)
        self.limited_at = None                  # when it did, a time.monotonic() value
        self.answered = None                    # True: answered, False: gave up, None: still waiting
        self.seconds = None                     # from the start until it answered or gave up
        self.reported = False                   # a job has already said it got no answer, so its end isn't logged again
        self.position = self.eta = None         # where its queued job stands, when GarlicSaves says (Garlic.derive's on_queue)

    def queue(self, n, position, eta):
        """Garlic.derive's on_queue: where request n's queued job stands, when GarlicSaves says."""
        with self._lock:
            self.position, self.eta = position, eta

    LIVE = ('running', 'queued', 'rate_limited', 'held')    # what a waiting derivation reads as, the first one seen

    def live(self):
        """While it is still waiting for GarlicSaves (GitHub #253, for the page's waiting state): {'status' (running,
        queued, rate_limited or held), 'started' (a time.monotonic() value), 'position', 'eta'}, or None once it has
        ended, when a fallback served it, or while none of its requests has an answer yet."""
        with self._lock:
            if self.answered is not None or self.by_local:
                return None
            seen = set(self.statuses.values())
            status = next((x for x in self.LIVE if x in seen), None)
            if status is None:
                return None
            return {'status': status, 'started': self.started, 'position': self.position, 'eta': self.eta}

    def sent(self):
        with self._lock:
            self.requests += 1

    def saw(self, n, status, retry_after=None):
        """What became of request n: Garlic.derive's on_status."""
        with self._lock:
            self.statuses[n] = status
            if status == 'rate_limited':
                self.retry_after, self.limited_at = retry_after, time.monotonic()
            elif status == 'held':
                self.held_for = retry_after
            elif status in ('local', 'first'):
                self.by_local = True
                self.by_first = self.by_first or status == 'first'
                if isinstance(retry_after, str):
                    self.local_name = retry_after

    # why a derivation gave no keys, from what its requests got, the first that applies: a refusal, a worker that took
    # the request and didn't finish it, a worker that failed it, requests nobody took, requests that got no answer, and
    # none sent at all, the relay holding it while GarlicSaves was too busy (OracleRelay's pause)
    WHY = (('key_disabled', 'key_disabled'), ('rate_limited', 'rate_limited'), ('bad_request', 'bad_request'),
           ('running', 'worker_slow'), ('failed', 'worker_failed'), ('queued', 'no_worker'), ('network', 'network'),
           ('held', 'held'))

    def reason(self, wait=None):
        """Why it gave the transfer code no keys: None when it answered (within `wait` seconds when that is given) or
        while nothing is known yet, 'late' when it answered after `wait`, else rate_limited, key_disabled, bad_request,
        worker_slow, worker_failed, no_worker, network or held (see WHY)."""
        with self._lock:
            return self._reason(wait)

    def _reason(self, wait=None):
        if self.answered:
            return 'late' if wait is not None and self.seconds >= wait else None
        seen = set(self.statuses.values())
        return next((why for status, why in self.WHY if status in seen), None)

    def limit_left(self, default):
        """Seconds until the rate limit GarlicSaves announced for it is over (`default` seconds from the refusal when it
        gave no Retry-After), or None when it wasn't rate limited."""
        with self._lock:
            if self.limited_at is None:
                return None
            wait = self.retry_after if self.retry_after is not None else default
            return max(0.0, self.limited_at + wait - time.monotonic())

    def end(self, answered):
        """Record how it ended. Returns False when a job has already reported it as unanswered."""
        with self._lock:
            if self.answered is None:
                self.answered, self.seconds = bool(answered), time.monotonic() - self.started
            return not self.reported

    def late(self, wait):
        """Whether it gave no keys within `wait` seconds: it gave up, is still waiting, or answered after that."""
        with self._lock:
            return self.answered is not True or self.seconds >= wait

    def report_unanswered(self):
        """For a job that stopped waiting: the summary if it is still waiting (marked as reported), else None."""
        with self._lock:
            if self.answered is not None or self.reported:
                return None
            self.reported = True
            return self._summary()

    def summary(self, wait=None):
        """One line for the details: its timing, its requests and, when it gave no keys, why. `wait` is how long the
        transfer code waits for keys, so an answer after it reads as too late."""
        with self._lock:
            return self._summary(wait)

    def _summary(self, wait=None):
        def count(k):
            return '%d request%s' % (k, '' if k == 1 else 's')
        n = count(self.requests)
        secs = self.seconds if self.seconds is not None else time.monotonic() - self.started
        if self.by_local and self.answered:
            if self.by_first:
                return 'Key service: your PS5 answered in %.1f s (asked first)' % secs
            if self.local_name == 'the Save Garage relay':
                return 'Key service: Save Garage\'s backup key service answered in %.1f s (GarlicSaves was busy or unreachable)' % secs
            if self.local_name and 'pool' in self.local_name:     # a volunteer console in the Save Garage pool
                return 'Key service: a community console in the Save Garage pool answered in %.1f s (GarlicSaves was busy or unreachable)' % secs
            return 'Key service: your PS5 answered in %.1f s (GarlicSaves was busy)' % secs
        why = self._reason(wait)
        if self.answered:
            return 'Key service: %s %.1f s (%s)' % ('answered too late, after' if why == 'late' else 'answered in', secs, n)
        if why == 'rate_limited':
            return 'Key service: rate limited by GarlicSaves (%s)' % (
                'retry after %d s' % self.retry_after if self.retry_after is not None else 'no retry time given')
        if why == 'key_disabled':
            return 'Key service: refused (key requests turned off for this key)'
        if why == 'bad_request':
            return 'Key service: refused (GarlicSaves called the request invalid)'
        if why == 'no_worker':
            q = sum(1 for s in self.statuses.values() if s == 'queued')
            return 'Key service: no worker free after %d s (%s queued)' % (round(secs), count(q) if q == self.requests else '%d of %s' % (q, n))
        if why == 'worker_slow':
            return 'Key service: worker took too long (running after %d s, %s)' % (round(secs), n)
        if why == 'worker_failed':
            return 'Key service: worker failed (no keys after %d s, %s)' % (round(secs), n)
        if why == 'network':
            return 'Key service: could not reach GarlicSaves (no keys after %d s, %s)' % (round(secs), n)
        if why == 'held':
            return ('Key service: not asked, GarlicSaves was too busy for the last tries (Save Garage pauses its key '
                    'requests for %d s)' % (self.held_for or 0))
        return 'Key service: no answer after %d s (%s)' % (round(secs), n)


class Derivations:
    """The latest derivations, oldest first, for a job that needs to know whether the key service let it down."""

    def __init__(self, keep=50):
        self._lock = threading.Lock(); self._items = []; self.keep = keep

    def start(self):
        d = Derivation()
        with self._lock:
            self._items.append(d)
            del self._items[:-self.keep]
        return d

    def since(self, t):
        """The derivations started at or after t, a time.monotonic() value."""
        with self._lock:
            return [d for d in self._items if d.started >= t]


class Health:
    """How GarlicSaves has been answering this installation lately, measured on Save Garage's own requests only (nothing
    is sent to find out): the newest set of transfer keys and the newest decrypt, encrypt or re-sign job. For the status
    pill, so a player can see when GarlicSaves is slow or busy, which isn't Save Garage's doing. Timings only."""
    WINDOW = 900                # seconds an observation counts for
    KEYS_SLOW = 10              # keys that took this many seconds or more: slow (the transfer code waits 30 s for them)
    JOB_SLOW, JOB_BUSY = 60, 180    # a job that waited in GarlicSaves' queue this many seconds: slow, busy
    ORDER = ('ok', 'slow', 'busy')

    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock(); self._clock = clock; self._newest = {}

    def _note(self, kind, state, seconds):
        with self._lock:
            self._newest[kind] = (self._clock(), state, float(seconds))

    def keys(self, seconds, in_time):
        """A derivation that ended after `seconds`: with keys in time for the transfer code, or not (too late, no worker
        free, no answer)."""
        self._note('keys', 'busy' if not in_time else 'slow' if seconds >= self.KEYS_SLOW else 'ok', seconds)

    def job(self, queued, left_queue=True):
        """A decrypt, encrypt or re-sign job that left GarlicSaves' queue after `queued` seconds, or (left_queue False)
        one given up after that long while still queued or while GarlicSaves didn't answer."""
        state = 'busy' if not left_queue or queued >= self.JOB_BUSY else 'slow' if queued >= self.JOB_SLOW else 'ok'
        self._note('job', state, queued)

    def recent(self, kind):
        """The newest observation of one kind ('keys' or 'job'): {'state', 'seconds', 'ago'}, or None (none within WINDOW)."""
        now = self._clock()
        with self._lock:
            got = self._newest.get(kind)
        if not got or now - got[0] > self.WINDOW:
            return None
        return {'state': got[1], 'seconds': int(round(got[2])), 'ago': int(now - got[0])}

    def state(self):
        """The worst of the newest observations within WINDOW: {'state': 'ok', 'slow' or 'busy', 'kind': 'keys' or
        'job', 'seconds': how long it took, 'ago': seconds since}, or None when there is none."""
        now = self._clock()
        with self._lock:
            seen = [(self.ORDER.index(st), k, s, now - t) for k, (t, st, s) in self._newest.items() if now - t <= self.WINDOW]
        if not seen:
            return None
        rank, kind, secs, ago = max(seen)
        return {'state': self.ORDER[rank], 'kind': kind, 'seconds': int(round(secs)), 'ago': int(ago)}


class LimitStore:
    """GarlicSaves' rate limit and Save Garage's pauses for it, kept in a file in the data folder (1.56.0), so a restart
    doesn't forget them and ask GarlicSaves again at once: on 30 Nov GarlicSaves asked for an hour (Retry-After 3600,
    issue #49), and a restart of Save Garage asked again straight away. Each is kept as the wall-clock time it ends:
      limited     a rate limit GarlicSaves announced (Garlic.limited_until)
      queueBusy   the backup goes first after a long queue or an outage (Garlic.queue_busy_until)
      relayPause  the key relay asks GarlicSaves nothing after it was too busy twice in a row (OracleRelay.PAUSE)
    Read back, each is cut to at most MAX seconds from now (each one's own longest span), so a wrong clock, or one set
    back, can never keep Save Garage from GarlicSaves for longer than GarlicSaves itself could ask. Only times are kept:
    nothing about the user, the sign-in or a save. A file that can't be read or written is the same as none."""
    MAX = {'limited': 3600, 'queueBusy': 600, 'relayPause': 30}     # relayPause: OracleRelay.PAUSE

    def __init__(self, path, wall=time.time, mono=time.monotonic):
        self.path = Path(path)
        self.wall, self.mono = wall, mono
        self._lock = threading.Lock()

    def _read(self):
        """{name: wall-clock end} from the file, the known names with a number only."""
        try:
            got = json.loads(self.path.read_text('utf-8'))
        except (OSError, ValueError):
            return {}
        if not isinstance(got, dict):
            return {}
        return {k: float(v) for k, v in got.items() if k in self.MAX and not isinstance(v, bool)
                and isinstance(v, (int, float)) and math.isfinite(v)}

    def load(self):
        """{name: time.monotonic() it ends} for each one still on, at most MAX[name] seconds from now."""
        with self._lock:
            kept = self._read()
        now_w, now_m, out = self.wall(), self.mono(), {}
        for k, end in kept.items():
            left = min(end - now_w, self.MAX[k])
            if left > 0:
                out[k] = now_m + left
        return out

    def put(self, name, until):
        """Keep that `name` is on until `until` (a time.monotonic() value), or forget it when that has passed. False
        when the file couldn't be written."""
        if name not in self.MAX:
            raise KeyError(name)
        with self._lock:
            kept = self._read()
            now_w = self.wall()
            kept = {k: v for k, v in kept.items() if v > now_w}            # the ones over are left out
            left = until - self.mono()
            if left > 0:
                kept[name] = round(now_w + min(left, self.MAX[name]), 1)
            else:
                kept.pop(name, None)
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_name(self.path.name + '.tmp')
                fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                    fh.write(json.dumps(kept, sort_keys=True))
                os.replace(tmp, self.path)
                return True
            except OSError:
                return False


class Garlic:
    SAVE_JOB_TIMEOUT = 20 * 60      # seconds to wait for an accepted decrypt, encrypt or resign job
    QUEUE_BACKOFF = 120             # seconds to prefer the backup after observing a backed-up save queue
    # seconds to prefer the backup after GarlicSaves gave no answer or a 5xx and the backup did the job
    # (1.53.0: GarlicSaves was down for about an hour; each save waited for it to fail again before the backup started).
    # GarlicSaves still gets each job too after FailoverGarlic.PRIMARY_DELAY, and one it takes ends this at once.
    OUTAGE_BACKOFF = 600
    # GitHub #253, waiting in GarlicSaves' queue: how long a request may wait there for its turn, in seconds. 0: off, the
    # waits before 1.57.0 (a save job SAVE_JOB_TIMEOUT, a set of transfer keys DERIVE_LIMIT, a 429 ends it); None: no
    # limit. engine/app.py sets it from config.json "queueWait" (on, 30 minutes, unless the user changes it). While it is
    # on, a request holds its place: the same job is checked until it is done, never sent again, so it never goes to the
    # back of the queue. A 429 (GarlicSaves asking to slow down) is waited out for as long as its Retry-After asks before
    # the next request, and a 503 while a job is queued is GarlicSaves being busy, not down. A refusal (400, 401/403) and
    # no answer at all still end it as before.
    queue_wait = 0
    HOLD_DOWN = (5, 10, 20, 30)     # seconds between status checks of a held job after a 503 (busy), the last one on and on

    def holds(self):
        """Whether requests wait in GarlicSaves' queue (queue_wait on)."""
        return self.queue_wait != 0

    def hold_limit(self):
        """Seconds a request may wait in GarlicSaves' queue: math.inf for no limit, 0 when waiting is off."""
        return math.inf if self.queue_wait is None else max(0.0, float(self.queue_wait))

    def __init__(self, server=None, key=None, proxy=None, install_id=None):
        self.server = (server or DEFAULT_SERVER).rstrip('/')
        self.key = key or None                  # the worker key: from the sign-in (engine/app.py), None while signed out
        # the installation ID GarlicSaves gave at sign-in, sent as INSTALL_HEADER beside the key when there is one (safe
        # today, not required). None, or when it isn't a value GarlicSaves could have given (INSTALL_RE), so none goes out.
        self.install_id = install_id if (install_id and INSTALL_RE.fullmatch(install_id)) else None
        # the proxy: config.json's "proxy" (engine/app.py), else the one the environment sets for the server's scheme.
        # Either way it is cleaned (clean_proxy) before it can reach curl's -x: a proxy curl can't use (an empty host,
        # whitespace or a control character) is dropped rather than handed over as a bad argument (curl exit 43/5).
        if proxy is None:
            proxy, self.proxy_from = self.detect_proxy(self.server, with_source=True)
        else:
            proxy = clean_proxy(proxy)
            self.proxy_from = 'config.json' if proxy else None
        self.proxy = proxy
        self.user_agent = USER_AGENT            # engine/app.py puts the version in (user_agent())
        self._curl_version = None               # curl --version's first line, read once when a sign-in got no answer
        self.tls_revocation = False             # the latest reachable() failed on Windows' revocation check (revocation_failure)
        self.reach_stats = None                 # (time.monotonic(), body) of the latest stats reachable() read (1.60.0)
        # on Windows the curl Windows ships: a curl.exe in the current folder, which Windows would look in first, must never run
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe') if os.name == 'nt'
                     else shutil.which('curl') or 'curl')
        self.limited_until = 0.0                # time.monotonic() until which GarlicSaves said it is limiting requests
        self.queue_busy_until = 0.0             # time.monotonic() until which the backup goes first (a job stayed queued)
        self._queue_lock = threading.Lock()     # queue_busy_until is shared by every job that uses this sign-in
        self.stop = None                        # a threading.Event that cancels a wait for a save job (engine/app.py CANCEL)
        self.refused_key = None                 # the key GarlicSaves turned down in its latest answer (KeyDisabled)
        self.health = Health()                  # how it has been answering lately, from these requests' timings
        self.limits = None                      # a LimitStore once keep_limits() is called (engine/app.py: the data folder)
        # The Save Garage line (engine/saveline.py, off by default): when set and on, a save job waits for its turn there
        # before it is sent here, and says how it went. line_lane: 'normal', 'quick' for a short check (never behind big
        # jobs), or 'low' for a bulk task. None: as before.
        self.line = None
        self.line_lane = 'normal'
        # 1.59.2 (GitHub #344): whether the signed-in account has GarlicSaves Priority (engine/app.py account_priority:
        # True, False or None when not known). GarlicSaves gives a job its account's Priority by the worker key alone:
        # its own GarlicTransfer sends no priority field (electron/save_editor.cjs postMultipart: operation,
        # include_sce_sys or account_id, platform; electron/remote_oracle.cjs: ppr_derive; only X-Worker-Key), and its
        # docs name none. So every job here goes as GarlicTransfer's do, with this sign-in's key (and the installation
        # ID the docs ask for); what this changes is Save Garage's own handling: a save job of a Priority account never
        # waits in the Save Garage line (whose red light is about GarlicSaves' free queue), and Show details says how
        # each job went out (priority_note).
        self.priority = None
        self._kept = {}                         # job_key -> the GarlicSaves job of an earlier try of it (kept_job)
        self._kept_lock = threading.Lock()

    # ---- jobs kept for the next try (1.59.1, "done on GarlicSaves, failed in Save Garage"): a save job GarlicSaves took
    # is remembered by what it is for (job_key: the operation, its fields, the file's fingerprint, this sign-in) until its
    # result is downloaded or it fails. A try that ends without the result (the status checks or the download got no
    # answer, the wait ran out, Cancel) leaves it kept, and the next try of the same save (Try again, the line's next
    # turn, FailoverGarlic going back to GarlicSaves) checks that job first and downloads its result, sending no new job.
    # A job GarlicSaves no longer has, or that failed, is forgotten and the save is sent again. Kept in memory only.
    KEEP_FOR = 6 * 3600         # seconds a kept job is checked again at most
    KEEP_MAX = 64               # jobs kept at most (the oldest go first)

    def job_key(self, fields, src):
        """What identifies one request (a str), or None when its file can't be read (nothing is kept then)."""
        fp = _fingerprint(src, members=fields.get('operation') == 'encrypt')
        if fp is None or not self.key:
            return None
        import hashlib
        who = hashlib.sha256(str(self.key).encode('utf-8', 'replace')).hexdigest()[:16]   # never the key itself
        return '%s|%s|%s|%s' % (who, fields.get('operation'), ','.join('%s=%s' % kv for kv in sorted(fields.items())), fp)

    def kept_job(self, key):
        """{'job', 'state' ('sent', 'waiting' or 'done'), 'status' (GarlicSaves' last), 'at'} for key, or None."""
        if key is None:
            return None
        with self._kept_lock:
            k = self._kept.get(key)
            if k is not None and time.monotonic() - k['at'] > self.KEEP_FOR:
                self._kept.pop(key, None)
                k = None
            return dict(k) if k else None

    def _keep_job(self, key, job_id, state, status=None):
        if key is None:
            return
        with self._kept_lock:
            old = self._kept.get(key)
            at = old['at'] if old and old['job'] == job_id else time.monotonic()
            self._kept[key] = {'job': job_id, 'state': state, 'status': status or (old or {}).get('status'), 'at': at}
            while len(self._kept) > self.KEEP_MAX:
                self._kept.pop(min(self._kept, key=lambda k: self._kept[k]['at']), None)

    def _forget_job(self, key, job_id=None):
        if key is None:
            return
        with self._kept_lock:
            k = self._kept.get(key)
            if k is not None and (job_id is None or k['job'] == job_id):
                self._kept.pop(key, None)

    def holds_job(self, job_id):
        """Whether job_id is kept for the next try (engine/app.py: the error card says Try again picks it up)."""
        now = time.monotonic()
        with self._kept_lock:
            return any(k['job'] == job_id and now - k['at'] <= self.KEEP_FOR for k in self._kept.values())

    def _request(self, op, args):
        """(fields, file) of a decrypt, encrypt or resign with these positional arguments (as FailoverGarlic has them)."""
        if op == 'decrypt':
            return {'operation': 'decrypt', 'include_sce_sys': 'true', 'platform': 'ps5'}, args[0]
        return {'operation': op, 'account_id': args[1], 'platform': 'ps5'}, args[0]

    def kept_for(self, op, args):
        """The kept job of a decrypt, encrypt or resign with these positional arguments, or None (FailoverGarlic)."""
        try:
            fields, src = self._request(op, args)
            return self.kept_job(self.job_key(fields, src))
        except Exception:
            return None

    def drop_kept(self, op, args):
        """Forget the kept job of this request (another service's result was used). Its job is left alone."""
        try:
            fields, src = self._request(op, args)
            self._forget_job(self.job_key(fields, src))
        except Exception:
            pass

    def keep_limits(self, store):
        """Keep the rate limit and the backup-first span in store (a LimitStore) from now on, and take up the ones it
        holds from before a restart (1.56.0)."""
        self.limits = store
        got = store.load()
        self.limited_until = max(self.limited_until, got.get('limited', 0.0))
        with self._queue_lock:
            self.queue_busy_until = max(self.queue_busy_until, got.get('queueBusy', 0.0))
        return got

    def _keep(self, name, until):
        """Write a limit or span that just changed to the LimitStore, when there is one. Never raises."""
        store = self.limits
        if store is not None:
            try:
                store.put(name, until)
            except Exception:
                pass

    def set_signin(self, key, install_id=None):
        """Use this worker key, and the installation ID GarlicSaves gave with it, from now on. The two are set together
        so the installation header (INSTALL_HEADER) a request carries always belongs to the key it carries: a key with no
        installation id (a development key, or a sign-in from before installation ids) sends none, exactly as before."""
        self.key = key or None
        self.install_id = install_id if (self.key and install_id and INSTALL_RE.fullmatch(install_id)) else None

    def _note_limit(self, wait):
        """Record that GarlicSaves answered 429: it is limiting this sign-in's requests until limited_until (its
        Retry-After `wait` in seconds, or RATE_WINDOW when it gave none), kept across a restart (LimitStore)."""
        self.limited_until = time.monotonic() + (RATE_WINDOW if wait is None else wait)
        self._keep('limited', self.limited_until)

    @staticmethod
    def detect_proxy(server=DEFAULT_SERVER, with_source=False):
        """The proxy the environment sets for the server's scheme, as curl picks it: https_proxy (or HTTPS_PROXY) for an
        https:// server, http_proxy for an http:// one. Before 1.56.0 an https:// server fell back to http_proxy, which
        curl itself never uses for HTTPS: with only http_proxy set (to a proxy that is off, or one that can't do HTTPS),
        Save Garage went to the proxy while curl in a terminal went straight to GarlicSaves (GitHub #190). curl still
        honours NO_PROXY for a proxy given with -x. with_source: (proxy, the variable's name or None)."""
        scheme = 'http' if str(server).lower().startswith('http://') else 'https'
        v = clean_proxy(urllib.request.getproxies().get(scheme) or '')
        if v and '://' not in v:
            v = 'http://' + v
        src = next((n for n in (scheme + '_proxy', scheme.upper() + '_PROXY') if os.environ.get(n)), scheme + '_proxy') if v else None
        return (v, src) if with_source else v

    def _curl(self, args, timeout=320, key=True, data=None, stall=None, cwd=None, floor=1, stop=None):
        """Run curl. Returns (HTTP status, headers, body), the headers a dict with lower-case names. curl prints each
        response's headers (-D -; a proxy's CONNECT answer or a 100 Continue comes before the real one), then the body
        unless -o sends it to a file; the status is the last header block's (parse_response; never -w, GitHub #309).
        Without -f an HTTP error comes back like any other answer.
        The worker key (sent unless key is False: the sign-in's own requests) and a request body (data) go to curl on its
        standard input (-K -), never on its command line, which other users of the computer can read; -q keeps a
        ~/.curlrc out. Without a key NotSignedIn is raised before anything is sent. A curl failure raises
        NetworkError('network: ...'); a redirect (any 3xx but 304) raises Redirected, never followed. stall: seconds with no byte moving before curl gives up (save jobs), with a
        CONNECT_TIMEOUT to connect. cwd: the folder curl runs in (curl_file), given only when there is one.
        floor: with stall, the bytes a second below which those stall seconds count (curl --speed-limit; 1, nothing
        moving, unless a caller asks for more: a result's download, RESULT_FLOOR). stop: events (Garlic.stop, a job's
        own) that end curl at once when set, raising Cancelled, for a request that may run for many minutes (a result's
        download): curl then runs with Popen, checked every CANCEL_TICK seconds. A failed run's NetworkError also
        carries .headers, the answer's headers curl had printed before it failed ({} when none)."""
        conf, k = [], None
        if key:
            k = self.key
            if not valid_key(k):
                raise NotSignedIn()
            conf.append('header = "X-Worker-Key: %s"' % k)
            if self.install_id:                 # beside the key, so GarlicSaves can tell this install apart (INSTALL_HEADER)
                conf.append('header = "%s: %s"' % (INSTALL_HEADER, self.install_id))
        if data is not None:
            conf.append('data-raw = "%s"' % data.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n'))
        cmd = [self.curl, '-q', '-sS'] + revoke_args(self.curl) + ['-m', str(timeout if stall else timeout - 10)] + list(
               ANSWER_ARGS) + ['-K', '-', '-A', self.user_agent, '-H', self.client_header()]
        if stall:
            cmd += ['--connect-timeout', str(min(self.CONNECT_TIMEOUT, timeout)), '--speed-limit', str(max(1, int(floor))),
                    '--speed-time', str(int(stall))]
        if self.proxy:
            cmd += ['-x', self.proxy]
        cmd += args
        given = ''.join(c + '\n' for c in conf).encode('utf-8')
        kw = dict(env=curl_env(), creationflags=NOWIN, **({'cwd': cwd} if cwd else {}))
        stop = tuple(ev for ev in (stop or ()) if ev is not None)
        try:
            if stop:
                r = self._run_stoppable(cmd, given, timeout + 5, stop, kw)
            else:
                r = subprocess.run(cmd, input=given, capture_output=True, timeout=timeout + 5, **kw)
        except subprocess.TimeoutExpired:
            raise NetworkError('network: no answer in %g s' % timeout, stderr='no answer in %g s' % timeout) from None
        rc = curl_exit(r.returncode, r.stdout, cmd, cwd)
        cut = cut_answer(rc, r.stdout)
        if cut is not None:                     # a 429 or 5xx answered before the upload was read (CUT_EXITS): that answer
            note_http(CUT_USED % (rc, cut))
            rc = 0
        if rc != 0:
            err = r.stderr.decode('utf-8', 'replace').strip()
            err = (err.replace(k, '<worker key>') if k else err)[:400]
            e = NetworkError('network: ' + err[:200], rc, err)
            e.headers = parse_response(r.stdout or b'')[1]
            raise e
        status, headers, body = parse_response(r.stdout)
        if redirected(status):                  # 1.60.0: never followed (no -L), so the key stays with GarlicSaves
            raise Redirected(status, redirect_target(headers.get('location')))
        return status, headers, body

    CANCEL_TICK = 0.5               # seconds between looks at Cancel while a stoppable curl runs (_run_stoppable)

    def _run_stoppable(self, cmd, given, timeout, stop, kw):
        """subprocess.run(cmd, input=given, capture_output=True, timeout=timeout, **kw), but curl is ended at once
        (killed, and Cancelled raised) when one of the stop events is set: a result's download may run for many minutes
        (RESULT_TIMEOUT), and Cancel must not wait for it."""
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
        end, feed = time.monotonic() + timeout, given
        while True:
            try:
                out, err = p.communicate(feed, timeout=max(0.01, min(self.CANCEL_TICK, end - time.monotonic())))
                return subprocess.CompletedProcess(cmd, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                feed = None                     # sent with the first call; never again
            cancelled = any(ev.is_set() for ev in stop)
            if cancelled or time.monotonic() >= end:
                p.kill()
                try:
                    p.communicate(timeout=10)   # curl is gone (and has let go of its -o file) before this returns
                except Exception:
                    pass
                if cancelled:
                    raise Cancelled()
                raise subprocess.TimeoutExpired(cmd, timeout)

    def _refusal(self, status, headers, body):
        """Raise the GarlicRefused an answer stands for: RateLimited (429, which also starts limited()), KeyDisabled (401,
        or a 403 from GarlicSaves' API, which answers in JSON; a Cloudflare 403 page isn't about the key; it also marks
        the key refused()) or BadRequest (400). Any other answer returns; a 2xx clears refused()."""
        if status == 429:
            wait = retry_after(headers.get('retry-after'))
            self._note_limit(wait)
            raise RateLimited(status, wait)
        if status == 401 or status == 403 and _json_object(body):
            self.refused_key = self.key
            raise KeyDisabled(status)
        if status == 400:
            raise BadRequest(status)
        if 200 <= status < 300:
            self.refused_key = None

    def limited(self):
        """Whether a rate limit GarlicSaves announced is still on."""
        return time.monotonic() < self.limited_until

    def limit_left(self):
        """Whole seconds until that rate limit is over (at least 1), or 0 when none is on."""
        left = self.limited_until - time.monotonic()
        return max(1, int(left + 0.999)) if left > 0 else 0

    def refused(self):
        """Whether GarlicSaves turned down the worker key in use (HTTP 401, or a 403 from its API) in its latest answer
        to a request that carried it: the sign-in was turned off or has expired, or that job is turned off for it."""
        return self.key is not None and self.refused_key == self.key

    def _json(self, args, gone=False, **kw):
        """An answer's JSON. gone: a 404 or 410 raises JobGone (the status of a job kept from an earlier try)."""
        status, headers, body = self._curl(args, **kw)
        if gone and status in (404, 410):
            raise JobGone('HTTP %d' % status)
        if _challenge(status, headers):
            raise Challenged(status)
        self._refusal(status, headers, body)
        if 500 <= status <= 599:
            raise Unavailable(status)
        try:
            return json.loads(body)
        except ValueError:                      # only the status and type: a page from a proxy can quote this computer's address
            raise GarlicError('bad response: HTTP %d, %s' % (status, headers.get('content-type', 'no content type')[:40]))

    def client_header(self):
        """The CLIENT_HEADER line: 'X-Client: SaveGarage/<version>', taken from the User-Agent (user_agent()), or plain
        'SaveGarage' when the User-Agent carries no version."""
        name = str(self.user_agent or '').split(' ', 1)[0]
        return '%s: %s' % (CLIENT_HEADER, name if re.fullmatch(r'SaveGarage/[0-9A-Za-z.+-]{1,32}', name) else 'SaveGarage')

    def reachable(self):
        """Whether GarlicSaves answers at all, for key_service_check and backend_reachable: a direct GET of its public
        stats (REACH_PATH; its home page before 1.59.4), with no worker key, no job and no key request. True when it
        answers 200 and its stats don't say it is down (stats_health, 1.59.5: its "health"), and also when it answers 429: a
        429 means GarlicSaves is up but busy (it is applying backpressure to drain its queue), not down, so it must never
        read as unreachable. A 429 here is recorded as the rate limit GarlicSaves announced (_note_limit, honouring its
        Retry-After), so the key service then reads busy with the wait left, not unreachable. Any other answer, or none
        at all (no connection, a timeout, a 5xx), is not reachable. tls_revocation: whether this probe failed because
        Windows couldn't check the certificate's revocation (revocation_failure), so the page can say tls_revocation_check."""
        self.tls_revocation = False
        try:
            cmd = [self.curl, '-q', '-sS'] + revoke_args(self.curl) + ['-m', '10'] + list(
                   ANSWER_ARGS) + ['-A', self.user_agent, '-H', self.client_header()]
            if self.proxy:
                cmd += ['-x', self.proxy]
            # 1.59.4 (12 Dec 2026): the public stats, not the home page. Cloudflare kept its browser check on the home
            # page (403, "Just a moment...") for hours after the API answered apps again, so a home-page probe said
            # "unreachable" and blocked pairing and Try again while GarlicSaves worked. /api/v1/stats is part of the API
            # apps use, needs no key and is cached at the edge (max-age=5).
            cmd += [self.server + REACH_PATH]
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=15, env=curl_env(), creationflags=NOWIN)
        except Exception:
            return False
        rc = curl_exit(r.returncode, r.stdout, cmd)
        if rc == 43 and complete_response(r.stdout, os.devnull):
            # 1.59.5: the body is read now (stats_health), but only GarlicSaves' own words on it are wanted: a whole
            # status and headers are enough here, as when the body went to os.devnull (a VPN's exit 43, test_curlw_158)
            note_http(EXIT43_USED)
            rc = 0
        if rc != 0:
            self.tls_revocation = revocation_failure(r.returncode, (r.stderr or b'').decode('utf-8', 'replace'))
            return False
        status, headers, body = parse_response(r.stdout)
        if _challenge(status, headers):         # Cloudflare's browser check on the API itself: unavailable to apps
            return False
        if status == 429:
            self._note_limit(retry_after(headers.get('retry-after')))
            return True
        if redirected(status):                  # 1.60.0: not GarlicSaves' answer, and never followed (Show details says so)
            note_http('a request to GarlicSaves was redirected (HTTP %d) by something on this network, not followed' % status)
            return False
        if status == 200:
            # 1.60.0 (sendkeys-160): the stats this probe read, kept with when, so the send-back's key gate can tell
            # whether a key request would only wait in a closed free queue without asking GarlicSaves again
            self.reach_stats = (time.monotonic(), body)
        return status == 200 and stats_health(body)

    # How often a job's status is checked: every 1.5 s at first, then less often the longer it has waited in the queue,
    # since a long wait means a long queue at GarlicSaves, where every check is one more request to answer. At most every
    # 5 s. Once a worker has the job (running) it is checked every RUNNING_EVERY seconds whatever it waited: an encrypt
    # takes seconds on a worker, so a slow check there only adds to the wait (1.51.0: up to 5 s more).
    CHECK_EVERY = ((30, 1.5), (120, 3.0), (None, 5.0))     # (while it has waited less than so many seconds, check every)
    RUNNING_EVERY = 1.5
    # How long one request of a save job may take (1.51.0; before, a status check could hang for 60 s and sending a save
    # for 310 s, four times each, before the backup was asked). A request that moves no byte for STALL_TIME seconds is
    # given up (curl --speed-limit/--speed-time), so a slow upload of a big save still goes through, a hung one doesn't.
    # 1.53.0 (speed): a status check gets 10 s (it answers in well under one; 20 before) and a request moving nothing is
    # given up after 15 s (30 before), so a GarlicSaves that hangs hands the job to the backup sooner.
    CONNECT_TIMEOUT = 10        # seconds to connect
    POLL_TIMEOUT = 10           # seconds for a status check in all
    SEND_TIMEOUT = 320          # seconds for sending a save (the job's request) in all
    STALL_TIME = 15             # seconds with nothing moving before a request is given up
    # GitHub #389 (1.59.5): a finished job's result coming down at about 9 KB/s was cut at SEND_TIMEOUT with 2.9 of its
    # 8.4 MB received, every try, and each try started from zero. A result's download has no fixed time of its own: it
    # goes on while it moves, and is given up only when it stalls, slower than RESULT_FLOOR bytes a second for
    # RESULT_STALL_TIME seconds (curl --speed-limit/--speed-time), or once its tries together have taken RESULT_TIMEOUT
    # seconds, so it can't hang for ever. Not resumed from where a try stopped: GarlicSaves' result endpoint isn't known
    # to answer a Range request, so each try downloads the whole result.
    RESULT_TIMEOUT = 30 * 60    # seconds a result's download may take in all, its tries together
    RESULT_FLOOR = 1024         # bytes a second: slower than this ...
    RESULT_STALL_TIME = 60      # ... for this many seconds, and the download has stalled
    DOWN_WAITS = (3, 6, 9)      # seconds between the tries after a 5xx or no answer (DOWN_TRIES tries in all)

    def check_every(self, waited, running=False):
        """Seconds until the next status check of a job that has waited `waited` seconds (CHECK_EVERY), or RUNNING_EVERY
        once a worker has it."""
        if running:
            return self.RUNNING_EVERY
        return next(every for until, every in self.CHECK_EVERY if until is None or waited < until)

    def queue_busy(self):
        """Whether recent save jobs suggest asking the backup first, while this sign-in is usable."""
        with self._queue_lock:
            until = self.queue_busy_until
        return valid_key(self.key) and not self.refused() and time.monotonic() < until

    def set_queue_busy(self, busy, seconds=None):
        """Prefer the backup for QUEUE_BACKOFF seconds from now (a job stayed queued and the backup did it; `seconds`
        for another span, OUTAGE_BACKOFF after GarlicSaves didn't answer), or not."""
        with self._queue_lock:
            self.queue_busy_until = time.monotonic() + (self.QUEUE_BACKOFF if seconds is None else seconds) if busy else 0.0
            until = self.queue_busy_until
        self._keep('queueBusy', until)

    def _stopped(self, stop=None):
        """Raise Cancelled when the user cancelled (self.stop) or this one job was called off (stop: FailoverGarlic's
        race, once the other service's result is used)."""
        for ev in (self.stop, stop):
            if ev is not None and ev.is_set():
                raise Cancelled()

    def _pause(self, seconds, stop=None):
        """Sleep between status checks or tries; raises Cancelled at once when stop or self.stop is set."""
        if stop is None:
            if self.stop is None:
                time.sleep(seconds)
            elif self.stop.wait(seconds):
                raise Cancelled()
            return
        end = time.monotonic() + seconds
        while True:
            self._stopped(stop)
            left = end - time.monotonic()
            if left <= 0:
                return
            stop.wait(min(left, 0.25))  # both events are looked at, at least four times a second

    @staticmethod
    def _queue_info(j):
        """Where a queued job stands, when GarlicSaves says: (position, ETA in seconds), each None when it doesn't. Its
        worker API (/api/v1/jobs/<id>) gave neither as of 1.51.0 (GarlicTransfer reads only status, error and logs); a
        later one may, under any of these names. Only whole numbers from 0 and up are taken."""
        def num(*keys, high):
            for k in keys:
                v = j.get(k)
                if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not 0 <= v <= high:
                    continue
                return int(v)
            return None
        return (num('queue_position', 'position', 'queuePosition', high=100000),
                num('eta_seconds', 'eta', 'etaSeconds', 'estimated_wait', high=86400))

    GONE_STATUSES = ('cancelled', 'canceled', 'expired', 'deleted')

    def _wait(self, job_id, timeout=None, on_status=None, stop=None, on_progress=None, on_trouble=None, known=False):
        """Return the completed job. known: the job is one kept from an earlier try (kept_job), which GarlicSaves may no
        longer have: a 404 or 410, or a status in GONE_STATUSES, raises JobGone. A GarlicError it raises carries the job
        (garlic_job) and its last status (garlic_status, None when none came), for the log. stop: this job is called off (Cancelled). on_progress(info), when given, hears each
        answer: {'job', 'status', 'waited' (seconds since it was sent), 'running' (seconds on a worker, or None),
        'position', 'eta'}. on_trouble(error) hears each 5xx or missing answer before it is asked again.
        While requests wait in the queue (holds(), GitHub #253) the wait is hold_limit() (QueueWaitOver when it runs out),
        a 429 to a status check is waited out (its Retry-After) and a 503 is GarlicSaves being busy: the same job is
        checked again, less often, for as long as the wait allows."""
        seen = {'last': None}
        try:
            return self._wait_on(job_id, timeout, on_status, stop, on_progress, on_trouble, known, seen)
        except GarlicError as e:
            if getattr(e, 'garlic_job', None) is None:
                e.garlic_job = job_id
            e.garlic_status = seen['last']
            raise

    def _wait_on(self, job_id, timeout, on_status, stop, on_progress, on_trouble, known, seen):
        hold = self.holds()
        if timeout is None:
            timeout = self.hold_limit() if hold else self.SAVE_JOB_TIMEOUT
        t0 = time.monotonic()
        deadline = t0 + timeout
        last, down, queued, ran, busy = None, 0, True, None, 0

        def given_up():                         # for the status pill: a job that never left the queue, or got no answer
            if queued:
                self.health.job(time.monotonic() - t0, left_queue=False)

        def tell_waiting(status, **more):
            if on_progress:
                on_progress(dict({'job': job_id, 'status': status, 'waited': time.monotonic() - t0, 'running': None,
                                  'position': None, 'eta': None}, **more))

        while (remaining := deadline - time.monotonic()) > 0:
            self._stopped(stop)
            try:
                j = self._json([self.server + '/api/v1/jobs/' + job_id], timeout=min(self.POLL_TIMEOUT, max(1, remaining)),
                               stall=self.STALL_TIME, **({'gone': True} if known else {}))
                # an answer about another job (a cache or proxy mixing answers up) is no answer about this one
                other = j.get('job_id') if isinstance(j, dict) else None
                if not isinstance(j, dict) or isinstance(other, str) and other and other != job_id:
                    raise NetworkError('network: an answer about another job')
            except RateLimited as e:            # GarlicSaves asks to slow down: the job keeps its place, checked later
                if not hold:
                    raise
                wait = RATE_WINDOW if e.retry_after is None else e.retry_after
                if on_trouble:                  # the backup, when there is one, may step in meanwhile (FailoverGarlic)
                    on_trouble(e)
                if on_status:
                    on_status('GarlicSaves is limiting requests, checking again in %d s' % wait)
                tell_waiting(last or 'queued', limited=wait)
                self._pause(min(max(1, wait), max(0, deadline - time.monotonic())), stop)
                continue
            except Unavailable as e:
                if not (hold and e.status == 503):
                    down += 1
                    if down == DOWN_TRIES:
                        given_up()
                        raise
                    if on_trouble:
                        on_trouble(e)
                    self._pause(min(self.DOWN_WAITS[min(down, len(self.DOWN_WAITS)) - 1], max(0, deadline - time.monotonic())), stop)
                    continue
                busy += 1                       # 503 while holding: busy, not down; the job is still in its queue
                if on_trouble:
                    on_trouble(e)
                if on_status and busy == 1:
                    on_status('GarlicSaves is busy (HTTP 503), still waiting in its queue')
                tell_waiting(last or 'queued')
                self._pause(min(self.HOLD_DOWN[min(busy, len(self.HOLD_DOWN)) - 1], max(0, deadline - time.monotonic())), stop)
                continue
            except NetworkError as e:           # the job may still be running: asked again, as _submit asks
                down += 1
                if down == DOWN_TRIES:
                    given_up()
                    raise
                if on_trouble:
                    on_trouble(e)
                if on_status and isinstance(e, NetworkError):
                    on_status('no answer from GarlicSaves, asking again')
                self._pause(min(self.DOWN_WAITS[min(down, len(self.DOWN_WAITS)) - 1], max(0, deadline - time.monotonic())), stop)
                continue
            down = busy = 0
            if j.get('status') != last and on_status:
                on_status(j.get('status'))
            last = seen['last'] = j.get('status')
            if known and last in self.GONE_STATUSES:
                raise JobGone('status %s' % job_text(last))
            now = time.monotonic()
            waited = now - t0
            if queued and last not in (None, 'queued', 'pending'):
                queued = False                  # a worker has it: how long it waited in the queue
                ran = now
                self.set_queue_busy(False)
                self.health.job(waited)
            if on_progress:
                pos, eta = self._queue_info(j) if queued else (None, None)
                on_progress({'job': job_id, 'status': last, 'waited': waited, 'running': None if ran is None else now - ran,
                             'position': pos, 'eta': eta})
            if last == 'done':
                return j
            if last == 'failed':
                raise JobFailed(j.get('error') or 'job failed')
            self._pause(min(self.check_every(waited, not queued), max(0, deadline - time.monotonic())), stop)
        given_up()
        if hold:
            raise QueueWaitOver(timeout)
        raise JobTimedOut('the save job timed out after %g s' % timeout)

    def _wait_limit(self, t0, stop=None, on_trouble=None, on_progress=None, limit=None):
        """A rate limit GarlicSaves announced is on (limited()). Holding (holds(), GitHub #253): wait until it is over,
        then go on, so the request goes out once, when GarlicSaves takes it. RateLimited at once when not holding, or
        when the limit lasts past the wait the user allows (counted from t0; limit: what is left of it, when less than
        hold_limit()): GarlicSaves can ask for an hour."""
        left = self.limit_left()
        if not self.holds() or time.monotonic() - t0 + left > (self.hold_limit() if limit is None else limit):
            raise RateLimited(429, left)
        if on_trouble:                          # the backup, when there is one, may step in meanwhile (FailoverGarlic)
            on_trouble(RateLimited(429, left))
        if on_progress:
            on_progress({'job': None, 'status': 'limited', 'waited': time.monotonic() - t0, 'running': None,
                         'position': None, 'eta': None, 'limited': left})
        self._pause(left, stop)

    # Pull request #357 (earthonion, GarlicSaves, 1.60.0): a save bigger than CHUNK_SIZE goes to GarlicSaves in parts
    # through its upload API (POST /api/upload/init, then /api/upload/<id>/chunk/<n> for each part, then
    # /api/upload/<id>/complete), and the job's request then names the upload (upload_ids, a JSON list) instead of
    # carrying the file. A save of CHUNK_SIZE or less (every manual save) goes in the job's request as before.
    CHUNK_SIZE = 10 * 1024 * 1024
    # the upload's ID, as GarlicSaves gives it, before it goes into a request's path: letters, digits, '_', '-' and '.',
    # never starting with '.' (so never '.' or '..', which curl would fold into the path)
    UPLOAD_ID = re.compile(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}')

    def _upload_step(self, args, t0, stop=None, on_trouble=None, on_progress=None, data=None, cwd=None, part=None, limit=None):
        """One request of a chunked upload (_upload_chunks), tried as _submit tries the job's request: a 5xx, Cloudflare's
        browser check, an answer that isn't a 2xx and no answer at all are tried again, DOWN_TRIES tries in all with
        DOWN_WAITS between (on_trouble hears a 5xx or no answer, so FailoverGarlic's backup may step in); a 429 while
        holding (holds()) is waited out and doesn't count as a try, else it raises RateLimited; any other refusal
        (GarlicRefused) raises at once. curl exit 26 (it couldn't read the part, `part`) is a LocalFileError, never sent
        again. Returns the answer's JSON object ({} for a 2xx with none).
        GitHub #363 (1.59.6): a 409 to a part (`part`) whose earlier try got no answer, was cut or got a 5xx means
        GarlicSaves has that part already (that try reached it; its answer was lost): it counts as sent ({}). Any other
        409, or a 404 or 410 (no such upload), raises UploadConflict at once (_upload_chunks starts again once). A 400
        and any other answer that isn't a 2xx are UploadFailed (an Unavailable, so the backup can take the job), the
        400 at once, the rest after DOWN_TRIES tries: no upload error is ever "internal"."""
        attempt, last, unanswered = 0, None, False
        while True:
            self._stopped(stop)
            while self.limited():
                self._wait_limit(t0, stop, on_trouble, on_progress, limit)
            try:
                status, headers, body = self._curl(args, timeout=self.SEND_TIMEOUT, stall=self.STALL_TIME,
                                                   **({'data': data} if data is not None else {}), **({'cwd': cwd} if cwd else {}))
                if _challenge(status, headers):
                    raise Challenged(status)
                if status == 409 and part is not None and unanswered:
                    return {}                   # this part's earlier try reached GarlicSaves; its answer was lost
                if status in (404, 409, 410):
                    raise UploadConflict(status)
                try:
                    self._refusal(status, headers, body)
                except BadRequest:
                    raise UploadFailed(status) from None
                if 500 <= status <= 599:
                    raise Unavailable(status)
                if not 200 <= status < 300:
                    raise UploadFailed(status)
                try:
                    j = json.loads(body) if body.strip() else {}
                except ValueError:
                    j = {}
                return j if isinstance(j, dict) else {}
            except NetworkError as e:
                if e.exit == 26 and part is not None:
                    raise LocalFileError(26, os.fspath(part), e.stderr) from None
                last, unanswered = e, True
            except RateLimited:
                if not self.holds():
                    raise
                self._wait_limit(t0, stop, on_trouble, on_progress, limit)
                continue
            except (GarlicRefused, UploadConflict):
                raise
            except UploadFailed as e:
                if e.status == 400:             # the same request would only be refused again
                    raise
                last = e
            except Challenged as e:             # Cloudflare's check: the request never reached GarlicSaves
                last = e
            except Unavailable as e:            # a 5xx: GarlicSaves may have taken the part all the same
                last, unanswered = e, True
            except GarlicError as e:
                last = e
            attempt += 1
            if attempt == DOWN_TRIES:
                raise last
            if on_trouble and isinstance(last, (Unavailable, NetworkError)):
                on_trouble(last)
            self._pause(self.DOWN_WAITS[min(attempt - 1, len(self.DOWN_WAITS) - 1)], stop)

    def _upload_chunks(self, file_path, filename, size, t0, stop=None, on_trouble=None, on_progress=None, limit=None):
        """Send the save at file_path (size bytes) to GarlicSaves in CHUNK_SIZE parts; returns the upload's ID for the
        job's upload_ids. Each request is tried as _upload_step says; t0 is _submit's, so a rate limit's wait counts
        towards the same wait the user allows. Each part is written to a folder of its own in the temporary folder and
        given to curl as curl_file says (on Windows by its plain ASCII name, from that folder, so a user folder with
        other letters can't stop curl reading it); the folder is removed when the upload ends, however it ends (Cancel
        too). on_progress hears 'sending' after each part, with the bytes sent so far (sent) and the save's size.
        This is one go (init, every part, complete); _upload_chunks after _submit (GitHub #363) starts it again once
        on a conflict."""
        init = self._upload_step(
            ['-X', 'POST', self.server + '/api/upload/init',
             '-H', 'Content-Type: application/json', '-H', 'Accept: application/json'],
            t0, stop, on_trouble, on_progress,
            data=json.dumps({'filename': filename, 'total_size': size, 'chunk_size': self.CHUNK_SIZE}), limit=limit)
        upload_id = init.get('upload_id')
        if not isinstance(upload_id, str) or not self.UPLOAD_ID.fullmatch(upload_id):
            raise UploadFailed(200, 'no upload ID')
        base = self.server + '/api/upload/' + upload_id
        folder = tempfile.mkdtemp(prefix='sg-upload-')
        try:
            part = os.path.join(folder, 'part.bin')
            sent = 0
            with open(file_path, 'rb') as source:
                index = 0
                while True:
                    self._stopped(stop)
                    chunk = source.read(self.CHUNK_SIZE)
                    if not chunk:
                        break
                    with open(part, 'wb') as out:
                        out.write(chunk)
                    given, cwd = curl_file(part)
                    given = given if cwd else Path(part).as_posix()
                    self._upload_step(['-X', 'POST', '%s/chunk/%d' % (base, index),
                                       '-H', 'Content-Type: application/octet-stream', '--data-binary', '@' + given],
                                      t0, stop, on_trouble, on_progress, cwd=cwd, part=part, limit=limit)
                    sent += len(chunk)
                    index += 1
                    if on_progress:
                        on_progress({'job': None, 'status': 'sending', 'waited': time.monotonic() - t0, 'running': None,
                                     'position': None, 'eta': None, 'sent': sent, 'size': size})
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        self._upload_step(['-X', 'POST', base + '/complete'], t0, stop, on_trouble, on_progress, limit=limit)
        return upload_id

    def _submit(self, fields, file_path, filename, stop=None, on_trouble=None, on_progress=None, limit=None):
        t0 = time.monotonic()
        while self.limited():                   # a rate limit GarlicSaves announced is still on: nothing goes out (issue #49)
            self._wait_limit(t0, stop, on_trouble, on_progress, limit)
        try:
            size = os.path.getsize(file_path)
        except OSError:                         # a save that isn't there goes as before: curl's exit 26, a LocalFileError
            size = None
        fields = dict(fields)
        if size is not None and size > self.CHUNK_SIZE:
            fields['upload_ids'] = json.dumps([self._upload_chunks(file_path, filename, size, t0, stop, on_trouble, on_progress, limit)])
            given = cwd = None
        else:
            given, cwd = curl_file(file_path)
            given = given if cwd else Path(file_path).as_posix()
        args = ['-X', 'POST', self.server + '/api/v1/jobs']
        for k, v in fields.items():
            args += ['--form-string', '%s=%s' % (k, v)]
        if given is not None:
            args += ['-F', 'files=@%s;filename=%s;type=application/octet-stream' % (given, filename)]
        last = None
        # Cloudflare sometimes answers 5xx: retry. Not a refusal, which would only be refused again and count against the
        # key's limit. A 5xx to the last try too ends it with Unavailable. A 429 makes no job: while holding (GitHub #253)
        # its Retry-After is waited out and the save sent once more, which doesn't count as one of the tries.
        attempt = 0
        while True:
            self._stopped(stop)
            try:
                j = self._json(args, timeout=self.SEND_TIMEOUT, stall=self.STALL_TIME, **({'cwd': cwd} if cwd else {}))
                if j.get('job_id'):
                    return j['job_id']
                last = GarlicError(j.get('error') or 'no job id')
            except NetworkError as e:
                if e.exit == 26:                # curl couldn't read the save: this computer's file, never sent again
                    raise LocalFileError(26, os.fspath(file_path), e.stderr) from None
                last = e
            except RateLimited:
                if not self.holds():
                    raise
                if on_progress:
                    on_progress({'job': None, 'status': 'sending', 'waited': time.monotonic() - t0, 'running': None,
                                 'position': None, 'eta': None})
                self._wait_limit(t0, stop, on_trouble, on_progress, limit)
                continue
            except GarlicRefused:
                raise
            except GarlicError as e:
                last = e
            attempt += 1
            if attempt == DOWN_TRIES:
                break
            if on_trouble and isinstance(last, (Unavailable, NetworkError)):
                on_trouble(last)
            self._pause(self.DOWN_WAITS[min(attempt - 1, len(self.DOWN_WAITS) - 1)], stop)
        raise last

    _upload_go = _upload_chunks

    def _upload_chunks(self, file_path, filename, size, t0, stop=None, on_trouble=None, on_progress=None, *more, **kw):
        """GitHub #363 (1.59.6): the upload as _upload_go (the first _upload_chunks, above) sends it, started again once,
        with a fresh init, when GarlicSaves answers one of its requests with a conflict (UploadConflict: a 409 that the
        request's own earlier try can't explain, or no such upload); on_trouble hears it, so the backup may step in
        meanwhile. A second one is raised: an Unavailable, so the backup service gets the job. Any further arguments go
        to _upload_go as given."""
        go = (file_path, filename, size, t0, stop, on_trouble, on_progress) + more
        try:
            return self._upload_go(*go, **kw)
        except UploadConflict as e:
            if on_trouble:
                on_trouble(e)
            return self._upload_go(*go, **kw)

    # 1.59.1: a finished job's download is tried more often, and waited for longer, than a status check: GarlicSaves has
    # done the job, so giving up on the download throws away a result that is there (players saw "done" on GarlicSaves'
    # site while Save Garage said the job failed, after curl 18, 28 or 92 or a 502 on the download).
    RESULT_TRIES = 6
    RESULT_WAITS = (3, 6, 10, 15, 20)   # seconds between those tries, about a minute in all

    def _result(self, job_id, path, stop=None, on_status=None):
        """Download a finished job's result to path. A 5xx or no answer at all is tried again, up to RESULT_TRIES tries in
        all, within RESULT_TIMEOUT for the tries together; then, or at any other HTTP error, it raises (a refusal as its
        GarlicRefused, a 5xx as Unavailable, no answer or a stalled download as NetworkError) and leaves no file. Cancel
        (self.stop or stop) ends a download at once. on_status (or _fetch's) hears each try again."""
        on_status = on_status or getattr(_RESULT_NOTES, 'on_status', None)
        end = time.monotonic() + self.RESULT_TIMEOUT
        for attempt in range(1, self.RESULT_TRIES + 1):
            self._stopped(stop)
            try:
                return self._fetch_result(job_id, path, max(1, int(end - time.monotonic())), stop)
            except (Unavailable, NetworkError) as e:
                if attempt == self.RESULT_TRIES:
                    raise
                wait = self.RESULT_WAITS[min(attempt, len(self.RESULT_WAITS)) - 1]
                if end - time.monotonic() - wait < self.RESULT_STALL_TIME:
                    raise                       # no time left for a try that could come through: RESULT_TIMEOUT
                if on_status:
                    on_status("GarlicSaves finished job %s, but its result didn't come through (%s), downloading it again "
                              "in %g s (try %d of %d)" % (job_text(job_id), _short_error(e), wait, attempt + 1, self.RESULT_TRIES))
                self._pause(wait, stop)

    def _fetch_result(self, job_id, path, timeout=None, stop=None):
        """One try of _result, given timeout seconds in all (RESULT_TIMEOUT when None). The folder it goes in is made
        first: curl -o doesn't make one (1.57.0). A download slower than RESULT_FLOOR for RESULT_STALL_TIME seconds is
        given up, with the bytes that came in its error (stalled_error); anything else that moves goes on."""
        timeout = self.RESULT_TIMEOUT if timeout is None else timeout
        folder = os.path.dirname(os.path.abspath(path))
        if folder:
            os.makedirs(winpath.long_path(folder), exist_ok=True)
        given, cwd = curl_file(path)
        t0 = time.monotonic()
        try:
            status, headers, _ = self._curl([self.server + '/api/v1/jobs/%s/result' % job_id, '-o', given],
                                            timeout=timeout, stall=self.RESULT_STALL_TIME, floor=self.RESULT_FLOOR,
                                            stop=(self.stop, stop), **({'cwd': cwd} if cwd else {}))
        except NetworkError as e:
            try:
                got = os.path.getsize(path)     # what came in before it stopped
            except OSError:
                got = 0
            try:
                os.remove(path)                 # a part of the file curl had written
            except OSError:
                pass
            if e.exit == 23:                    # curl couldn't write it: this computer's folder, not GarlicSaves
                raise LocalFileError(23, os.fspath(path), e.stderr) from None
            late = self.stalled_error(e, got, time.monotonic() - t0, timeout)
            if late is not None:
                raise late from None
            raise
        except BaseException:                   # Cancel: curl is gone, and so is the part it had written
            try:
                os.remove(path)
            except OSError:
                pass
            raise
        if 200 <= status < 300:
            self.refused_key = None
            return
        body = b''
        try:
            with open(path, 'rb') as f:
                body = f.read(4096)
            os.remove(path)
        except OSError:
            pass
        if _challenge(status, headers):
            raise Challenged(status)
        self._refusal(status, headers, body)
        if 500 <= status <= 599:
            raise Unavailable(status)
        raise GarlicError('result: HTTP %d' % status)

    def stalled_error(self, e, got, took, timeout):
        """For a result's download that curl gave up on as too slow (exit 28 "Operation too slow": under RESULT_FLOOR
        for RESULT_STALL_TIME seconds) or for running out of its time (exit 28 at timeout, or no end at all), a
        NetworkError that says so and how much came in ('network: the download stalled (under 1 KB/s for 60 s) with
        2,932,377 of 8,388,768 bytes received'), keeping curl's exit code and words; None for any other failure. got:
        the bytes written; took: the seconds the try ran; the size is the answer's Content-Length, when curl printed it."""
        words = (e.stderr or '').lower()
        if e.exit == 28 and 'too slow' in words:
            what = 'the download stalled (under %s for %g s)' % (_rate_text(self.RESULT_FLOOR), self.RESULT_STALL_TIME)
        elif (e.exit == 28 or e.exit is None) and took >= timeout - 1:
            what = 'the download ran out of time after %s (%s at most for a result, its tries together)' % (
                _span_text(took), _span_text(self.RESULT_TIMEOUT))
        else:
            return None
        size = str(getattr(e, 'headers', {}).get('content-length', '')).strip()
        of = ' of {:,}'.format(int(size)) if size.isdigit() else ''
        late = NetworkError('network: %s with %s%s bytes received' % (what, '{:,}'.format(got), of), e.exit, e.stderr)
        late.headers = getattr(e, 'headers', {})
        return late

    def _job(self, fields, src, filename, on_status, stop, on_progress, on_trouble, hold_left=None):
        """Send one save job and wait for it to finish; its job ID. With the Save Garage line on (self.line, and only
        while requests wait in GarlicSaves' queue, holds()), the job first waits for its turn in the line; once
        admitted it goes to GarlicSaves exactly as below. A job that an outage or a busy GarlicSaves ends (5xx, no
        answer) goes back into the line at its place and waits again, within hold_limit(), instead of failing: the
        player sees "waiting", not an error, and GarlicSaves isn't asked again until the line says so. on_progress
        hears {'status': 'sending', 'line': {...}} while it waits in the line, so FailoverGarlic's hedge to an idle
        backup (SEND_HEDGE) works as before. hold_left: the seconds left of the user's queue wait when less than a fresh
        hold_limit() (1.59.4, FailoverGarlic asking again within one wait); None for a fresh one."""
        key = self.job_key(fields, src)
        kept = self.kept_job(key)
        limit = self.hold_limit() if hold_left is None or not self.holds() else min(self.hold_limit(), max(0.0, hold_left))
        left0 = None if math.isinf(limit) or hold_left is None or not self.holds() else limit
        if kept is not None:                    # an earlier try's job: checked first, outside the line (it sends nothing)
            jid = self._resume(key, kept, left0, on_status, stop, on_progress, on_trouble)
            if jid is not None:
                return jid
        gate = self.line
        if gate is not None and self._has_priority():
            gate = None                         # 1.59.2: a Priority account's jobs don't wait on the free queue's line
        if gate is None or not self.holds() or not gate.usable():
            return self._job_direct(fields, src, filename, on_status, stop, on_progress, on_trouble, hold_left=left0,
                                    key=key)
        t0 = time.monotonic()
        stop = stop if stop is not None else self.stop

        def waiting(view):
            if on_progress:
                on_progress({'job': None, 'status': 'sending', 'waited': time.monotonic() - t0, 'running': None,
                             'position': None, 'eta': None, 'line': view})
        while True:
            left = limit - (time.monotonic() - t0)
            if left <= 0:                       # the wait the player allows is used up: say so, never a fresh hold
                raise QueueWaitOver(limit)
            turn = gate.wait_turn(self.line_lane if self.line_lane in ('quick', 'normal', 'low') else 'normal',
                                  fields.get('operation') or 'decrypt', stop=stop, on_wait=waiting,
                                  limit=None if math.isinf(left) else max(0.0, left))
            left = limit - (time.monotonic() - t0)
            if left <= 0:                       # the line used up the wait (02-research 2.7.1): end with "still busy",
                turn.done('unused')             # don't go to GarlicSaves for another full hold
                raise QueueWaitOver(limit)

            def progress(info, turn=turn):
                turn.progress(info)
                if on_progress:
                    on_progress(info)
            try:
                try:
                    # only what is LEFT of the player's wait goes to GarlicSaves' queue, also after an `again`
                    jid = self._job_direct(fields, src, filename, on_status, stop, progress, on_trouble,
                                           hold_left=None if math.isinf(left) else left, key=key)
                except QueueWaitOver:
                    raise QueueWaitOver(limit) from None
            except BaseException as e:
                outcome = gate.outcome_of(e)
                again = (turn.real and outcome in ('down', 'busy') and not isinstance(e, JobTimedOut)
                         and time.monotonic() - t0 < limit and not self._stopped_now(stop))
                turn.done(outcome, retry_after=getattr(e, 'retry_after', None), again=again)
                if not again:
                    raise
                if on_trouble:
                    on_trouble(e)               # FailoverGarlic hears it as before (a hedge to an idle backup)
                if on_status:
                    on_status('GarlicSaves did not take the job (%s): back in the Save Garage line, keeping its place'
                              % outcome)
                continue
            turn.done('ok')
            return jid

    def _has_priority(self):
        """Whether the signed-in account is known to have Priority (self.priority). Never raises."""
        try:
            return self.priority is not None and self.priority() is True
        except Exception:
            return False

    def priority_note(self):
        """Show details' line about how a job went out (1.59.2): with this sign-in's own key, and what GarlicSaves last
        said of the account's Priority, which it applies by that key. Never the key."""
        try:
            said = self.priority() if self.priority is not None else None
        except Exception:
            said = None
        head = ("sent with this sign-in's own GarlicSaves key" + (' and installation ID' if self.install_id else '') +
                ', as GarlicSaves\' own app sends jobs (GarlicSaves gives no priority field)')
        if said is True:
            return head + ': the account has Priority, so GarlicSaves runs it as a Priority job'
        if said is False:
            return head + ': GarlicSaves says this account has no Priority'
        return head + ": whether the account has Priority isn't known (no answer from the account check yet), " \
                      "GarlicSaves still applies it by the key"

    def _stopped_now(self, stop):
        return (stop is not None and stop.is_set()) or (self.stop is not None and self.stop.is_set())

    def _job_direct(self, fields, src, filename, on_status, stop, on_progress, on_trouble, hold_left=None, key=None):
        """One save job straight to GarlicSaves (_job without the line). hold_left: the seconds left of the player's
        wait (the line's own wait counts towards it), instead of a fresh hold_limit(). key: job_key's, so a job kept
        from an earlier try (the line's next turn after an outage) is checked again instead of sending a new one, and
        the job sent is kept until its result is downloaded (see KEEP_FOR above)."""
        timeout = hold_left if (hold_left is not None and self.holds()) else None
        kept = self.kept_job(key)
        if kept is not None:
            jid = self._resume(key, kept, timeout, on_status, stop, on_progress, on_trouble)
            if jid is not None:
                return jid
        if on_progress:
            on_progress({'job': None, 'status': 'sending', 'waited': 0.0, 'running': None, 'position': None, 'eta': None})
        jid = self._submit(fields, src, filename, stop=stop, on_trouble=on_trouble, on_progress=on_progress, limit=timeout)
        self._keep_job(key, jid, 'sent')
        if on_status:
            on_status('sent to GarlicSaves as job %s' % job_text(jid))
            on_status(self.priority_note())
        self._watch(key, jid, timeout, on_status, stop, on_progress, on_trouble)
        return jid

    def _watch(self, key, jid, timeout, on_status, stop, on_progress, on_trouble, known=False):
        """Wait for job jid (_wait) and keep or forget it as it ends: done, it stays kept until its result is downloaded;
        failed (or gone, for a kept one), it is forgotten; any other end (no answer, a 5xx, the wait ran out, Cancel)
        leaves it kept for the next try, never cancelled at GarlicSaves (it may still give the result wanted), except
        when another service's result was used (_abandon)."""
        try:
            self._wait(jid, timeout=timeout, on_status=on_status, stop=stop, on_progress=on_progress,
                       on_trouble=on_trouble, **({'known': True} if known else {}))
        except Cancelled:
            self._abandon(key, jid, on_status)
            raise
        except (JobFailed, JobGone):
            self._forget_job(key, jid)
            raise
        except BaseException as e:
            status = getattr(e, 'garlic_status', None)
            self._keep_job(key, jid, 'waiting', status)
            if key is not None and on_status:
                on_status('GarlicSaves job %s kept (last status: %s): the next try checks it first, no new job'
                          % (job_text(jid), job_text(status) if status else 'none yet'))
            raise
        self._keep_job(key, jid, 'done', 'done')
        try:
            self._stopped(stop)                 # called off meanwhile: its result is never downloaded
        except Cancelled:
            self._abandon(key, jid, on_status)
            raise

    def _resume(self, key, kept, timeout, on_status, stop, on_progress, on_trouble):
        """Check the job kept from an earlier try of this request and wait for it (_watch): its ID once it is done, or
        None when GarlicSaves no longer has it or it failed (then forgotten: the save is sent as a new job)."""
        jid = kept['job']
        if on_status:
            on_status('GarlicSaves job %s from an earlier try (last status: %s): checking it first, no new job'
                      % (job_text(jid), job_text(kept.get('status')) if kept.get('status') else 'none yet'))
        try:
            self._watch(key, jid, timeout, on_status, stop, on_progress, on_trouble, known=True)
        except JobGone:
            if on_status:
                on_status('GarlicSaves no longer has job %s, so the save is sent again' % job_text(jid))
            return None
        except JobFailed as e:
            if on_status:
                on_status('GarlicSaves job %s had failed (%s), so the save is sent again' % (job_text(jid), str(e)[:120]))
            return None
        return jid

    def _abandon(self, key, jid, on_status=None):
        """A job's wait was called off. Cancel (the user's, self.stop): the job stays kept, so Try again picks it up;
        nothing is cancelled at GarlicSaves. Called off by FailoverGarlic because the backup's result was used: it is
        forgotten and, unless it is done already, cancelled at GarlicSaves (cancel_job), so it doesn't hold a worker
        and one of the sign-in's active jobs for a result nobody takes."""
        if self.stop is not None and self.stop.is_set():
            if key is not None and on_status:
                on_status('GarlicSaves job %s kept after Cancel: Try again checks it first, no new job' % job_text(jid))
            return
        kept = self.kept_job(key)
        self._forget_job(key, jid)
        if not (kept and kept['state'] == 'done'):
            self.cancel_job(jid)

    def _fetch(self, key, jid, path, stop, on_status):
        """Download job jid's result to path (_result) and forget the job once it is here. When it doesn't come through
        (no answer, a 5xx, every try), the job stays kept as done and ResultPending is raised: the next try fetches it."""
        try:
            _RESULT_NOTES.on_status = on_status  # _result's notes, without a new argument (a stand-in _result needn't take it)
            try:
                self._result(jid, path, stop)
            finally:
                _RESULT_NOTES.on_status = None
        except Cancelled:
            self._abandon(key, jid, on_status)
            raise
        except (Unavailable, NetworkError) as e:
            self._keep_job(key, jid, 'done', 'done')
            if on_status:
                on_status("GarlicSaves finished job %s, but its result didn't come through (%s): kept, so Try again fetches "
                          "it with no new job" % (job_text(jid), _short_error(e)))
            raise ResultPending(jid, e) from None
        except RateLimited:
            self._keep_job(key, jid, 'done', 'done')
            raise
        except BaseException:
            self._forget_job(key, jid)
            raise
        self._forget_job(key, jid)
        if on_status:
            on_status('result of GarlicSaves job %s downloaded' % job_text(jid))

    # ---- orphaned jobs (02-research 2.7.2): a job nobody waits for any more still takes a GarlicSaves worker when it
    # reaches the front of the queue. GarlicSaves' API documents no cancel call (as of 1.57.x), so this tries the REST
    # form (DELETE /api/v1/jobs/<id>) in the background, once per job, and stops trying for good after an answer that
    # says there is no such call (404, 405, 501). SAVEGARAGE_GARLIC_CANCEL=0 turns it off. Never raises, never waits.
    cancel_supported = os.environ.get('SAVEGARAGE_GARLIC_CANCEL', '1') != '0'
    CANCEL_UNSUPPORTED = (404, 405, 501)

    def cancel_job(self, job_id):
        if not job_id or not self.key or not Garlic.cancel_supported:
            return

        def run():
            try:
                status, _, _ = self._curl(['-X', 'DELETE', self.server + '/api/v1/jobs/%s' % job_id], timeout=15)
            except Exception:
                return
            if status in self.CANCEL_UNSUPPORTED:
                Garlic.cancel_supported = False  # no such call: never asked again this run
            elif 200 <= status < 300:
                self.cancelled_jobs = getattr(self, 'cancelled_jobs', 0) + 1
        threading.Thread(target=run, daemon=True).start()

    def decrypt(self, image_path, out_dir, on_status=None, *, stop=None, on_progress=None, on_trouble=None, hold_left=None):
        """Encrypted image -> extracted into out_dir; returns the top-level folder. stop, on_progress and on_trouble: see
        _wait (FailoverGarlic's race passes them). hold_left (1.59.4): the seconds left of the user's queue wait, when
        less than a fresh hold_limit() (FailoverGarlic asking again while a job waits for the free queue)."""
        fields, _src = self._request('decrypt', (image_path,))
        jid = self._job(fields, image_path, os.path.basename(image_path), on_status, stop, on_progress, on_trouble,
                        **({'hold_left': hold_left} if hold_left is not None else {}))
        z = os.path.join(out_dir, os.path.basename(image_path) + '.zip')
        os.makedirs(winpath.long_path(out_dir), exist_ok=True)
        self._fetch(self.job_key(fields, image_path), jid, z, stop, on_status)
        try:
            with zipfile.ZipFile(winpath.long_path(z)) as zf:
                infos = zf.infolist()
                if not infos:
                    raise BadResult('decrypt result is empty')
                # secapp-160: a result that would unpack to more than any save folder (a zip bomb) fills no disk
                if len(infos) > RESULT_MAX_ENTRIES or sum(i.file_size for i in infos) > RESULT_MAX_UNPACKED:
                    raise BadResult('decrypt result is too big')
                for i in infos:                             # guard against path traversal
                    n = i.filename.replace('\\', '/')
                    if n.startswith('/') or '..' in n.split('/') or ':' in n:
                        raise GarlicError('unsafe archive')
                zf.extractall(winpath.long_path(out_dir))   # however long the folder's path (winpath, 1.57.0)
                top = infos[0].filename.split('/')[0]
        except zipfile.BadZipFile:
            raise BadResult('decrypt result is not a ZIP') from None
        finally:
            try:
                os.remove(winpath.long_path(z))
            except OSError:
                pass
        return os.path.join(out_dir, top)

    def _image_result(self, op, z, out_path):
        """An encrypt or resign result (a ZIP of one file, the image) -> the image at out_path. BadResult when it is
        anything else."""
        try:
            with zipfile.ZipFile(z) as zf:
                files = [i for i in zf.infolist() if not i.is_dir()]
                if len(files) != 1:
                    raise BadResult('unexpected %s result' % op)
                if files[0].file_size > RESULT_MAX_UNPACKED:       # secapp-160: held in memory, so no zip bomb
                    raise BadResult('%s result is too big' % op)
                data = zf.read(files[0])
        except zipfile.BadZipFile:
            raise BadResult('%s result is not a ZIP' % op) from None
        finally:
            try:
                os.remove(z)
            except OSError:
                pass
        if len(data) < 0x1000 or data[:2] == b'PK':
            raise BadResult('%s result is not a save image' % op)
        with open(out_path, 'wb') as f:
            f.write(data)
        return out_path

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, stop=None, on_progress=None,
                on_trouble=None, hold_left=None):
        fields, _src = self._request('encrypt', (workspace_zip, account_id_hex))
        jid = self._job(fields, workspace_zip, 'workspace.zip', on_status, stop, on_progress, on_trouble,
                        **({'hold_left': hold_left} if hold_left is not None else {}))
        z = out_path + '.zip'
        self._fetch(self.job_key(fields, workspace_zip), jid, z, stop, on_status)
        return self._image_result('encrypt', z, out_path)

    def resign(self, image_path, account_id_hex, out_path, on_status=None, *, stop=None, on_progress=None, on_trouble=None,
               hold_left=None):
        """An encrypted save image -> the same save signed for another PSN account (GarlicSaves' resign job), written to
        out_path. account_id_hex is in the order param.sfo stores it, the same as encrypt takes."""
        fields, _src = self._request('resign', (image_path, account_id_hex))
        jid = self._job(fields, image_path, os.path.basename(image_path), on_status, stop, on_progress, on_trouble,
                        **({'hold_left': hold_left} if hold_left is not None else {}))
        z = out_path + '.zip'
        self._fetch(self.job_key(fields, image_path), jid, z, stop, on_status)
        return self._image_result('resign', z, out_path)

    # ---- the sign-in: GarlicSaves' device authorisation ----
    def curl_version(self):
        """curl --version's first line (version, libcurl, TLS library), '' when curl can't tell. Read once."""
        if self._curl_version is None:
            try:
                r = subprocess.run([self.curl, '--version'], stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
                                   env=curl_env(), creationflags=NOWIN)
                line = r.stdout.decode('utf-8', 'replace').strip().splitlines()[0] if r.stdout.strip() else ''
                self._curl_version = line if len(line) <= 240 else line[:240].rsplit(' ', 1)[0] + ' ...'
            except (subprocess.SubprocessError, OSError, IndexError):
                self._curl_version = ''
        return self._curl_version

    def diagnose(self, e, secrets=()):
        """Show details for a sign-in request that got no answer (GitHub #190: "Error code: signin_unreachable" and
        nothing else told nobody why): curl's exit code and its words, which curl and its version, and whether a proxy
        was used and where it was set. Plain English lines, scrubbed (scrub_net): no address, host name but GarlicSaves',
        token, nor the proxy's address itself."""
        if isinstance(e, Redirected):           # 1.60.0: an answer, but not GarlicSaves': host only, outside scrub_net
            said = 'curl exit code: 0, answer HTTP %d: a redirect, not followed (Save Garage never follows one)' % e.status
        elif isinstance(e, NetworkError) and e.exit is not None:
            said = 'curl exit code: %d' % e.exit
        elif isinstance(e, NetworkError):
            said = 'curl exit code: none (curl did not finish)'
        elif isinstance(e, OSError):
            said = 'curl exit code: none (curl could not be started: %s)' % (e.strerror or type(e).__name__)
        elif isinstance(e, subprocess.TimeoutExpired):
            said = 'curl exit code: none (curl did not finish in time)'
        elif e is None:
            said = 'curl exit code: 0, but no HTTP status in what it printed'
        else:
            said = 'curl exit code: none (%s)' % type(e).__name__
        lines = [said]
        err = '' if isinstance(e, Redirected) else (getattr(e, 'stderr', '') or '').strip()
        if err:
            lines.append('curl said: ' + ' / '.join(x.strip() for x in err.splitlines() if x.strip()))
        if isinstance(e, NetworkError) and e.exit == 43:    # 1.58.0: which of its arguments curl turned down
            lines.append('curl refused: ' + self.rejected_argument())
        ver = self.curl_version()
        lines.append('curl: %s (%s)' % (self.curl, ver or 'curl --version gave nothing'))
        lines += ['http: ' + n for n in http_notes()]     # 1.58.0: how earlier requests went (EXIT43_USED)
        said = scrub_net('\n'.join(x[:300] for x in lines), (self.key,) + tuple(secrets))
        if isinstance(e, Redirected):           # the host it pointed to, already cut to the host (redirect_target)
            said = 'redirected to: %s\n%s' % (e.where, said)
        if self.proxy:                          # never the proxy's address, which can hold a user name and password
            scheme = self.proxy.split('://', 1)[0].lower() if '://' in self.proxy else 'http'
            how = 'yes, %s, from %s' % (re.sub(r'[^a-z0-9]', '', scheme)[:10] or '?', self.proxy_from or 'the environment')
        else:
            how = 'none' + (', ALL_PROXY is set (curl uses it)' if os.environ.get('ALL_PROXY') or os.environ.get('all_proxy') else '')
        bad = proxy_env_problems()                  # 1.58.0: the variables curl would read itself, by name only
        if bad:
            how += '; ' + ', '.join('%s %s' % (n, 'cleaned for curl' if v else 'unusable, left out for curl') for n, v in sorted(bad.items()))
        return said + '\nproxy: ' + how

    def rejected_argument(self):
        """Which of the sign-in's arguments curl turns down with exit 43 (a libcurl function was given a bad argument),
        found by running curl again with them added one at a time to a GET of GarlicSaves' home page (the request
        reachable() makes; the request body goes to '/', never to a device endpoint): curl itself with its
        environment (and the revocation option every curl here has, revoke_args), the User-Agent, the proxy (-x), the
        output options, the request's headers and body (-K). The first that brings exit 43 back is named, never its value; asked once per curl, User-Agent and
        proxy. 1.58.0, Discord #support: a 1.57.0 sign-in still failed with exit 43 and nothing said which argument."""
        key = (self.curl, self.user_agent, self.proxy)
        if getattr(self, '_rejected', (None,))[0] == key:
            return self._rejected[1]
        url = self.server + '/'
        rv = ' '.join(revoke_args(self.curl))
        stages = [('curl itself, before any option of Save Garage\'s%s' % (' but %s, which every request has' % rv if rv else ''), [], None),
                  ('the User-Agent (-A)', ['-A', self.user_agent], None)]
        if self.proxy:
            stages.append(('the proxy (-x; where it is set: the proxy line below)', ['-x', self.proxy], None))
        stages += [('the output options (-D)', list(ANSWER_ARGS), None),
                   ('the request headers (-X, -H)', ['-X', 'POST', '-H', 'Content-Type: application/json', '-H', 'Accept: application/json'], None),
                   ('the request body (-K)', ['-K', '-'], 'data-raw = "%s"\n' % json.dumps({'name': DEVICE_NAME}).replace('"', '\\"'))]
        args, conf, said = [], None, None
        for i, (what, more, c) in enumerate(stages):
            if i and not more:
                continue
            args, conf = args + more, c or conf
            if self._exit(args, url, conf) == 43:
                said = what
                if i == 0:                              # curl alone: is it a proxy variable it reads itself?
                    names = [n for n in PROXY_VARS if os.environ.get(n)]
                    env = dict(curl_env() or os.environ)
                    for n in names:
                        env.pop(n, None)
                    if names and self._exit(args, url, conf, env) != 43:
                        said = 'a proxy variable curl reads itself (%s)' % ', '.join(names)
                break
        said = said or 'none of the sign-in\'s arguments alone (exit 43 did not come back when they were tried again)'
        self._rejected = (key, said)
        return said

    def _exit(self, args, url, conf=None, env=None):
        """curl's exit code for one rejected_argument() try (None when it couldn't run or didn't end)."""
        cmd = [self.curl, '-q', '-sS'] + revoke_args(self.curl) + ['-o', os.devnull, '-m', '8', '--connect-timeout', '5'] + args + [url]
        try:
            return subprocess.run(cmd, input=(conf or '').encode('utf-8'), capture_output=True, timeout=12,
                                  env=env if env is not None else curl_env(), creationflags=NOWIN).returncode
        except (subprocess.SubprocessError, OSError):
            return None

    def _device(self, path, obj):
        """POST obj as JSON to one of GarlicSaves' device endpoints, without the worker key. Returns (HTTP status,
        headers, the answer when it is a JSON object, else None). No answer at all raises SignInError('unreachable'),
        its detail what curl did (diagnose), or SignInError('tls_revocation_check') when Windows couldn't check the
        certificate's revocation (revocation_error). A redirect (1.60.0) raises SignInError('redirected', its status), its
        detail where it pointed (the host only) and the proxy line: it is never followed."""
        secrets = [v for v in obj.values() if isinstance(v, str) and v != DEVICE_NAME]
        try:
            status, headers, body = self._curl(['-X', 'POST', '-H', 'Content-Type: application/json', '-H', 'Accept: application/json',
                                                self.server + path], timeout=40, key=False, data=json.dumps(obj))
        except Redirected as e:                 # 1.60.0: something on the network answered for GarlicSaves; not followed
            raise SignInError('redirected', e.status, detail=self.diagnose(e, secrets)) from None
        except (GarlicError, subprocess.SubprocessError, OSError) as e:   # curl's own words are scrubbed (diagnose)
            why = 'tls_revocation_check' if revocation_error(e) else 'unreachable'
            raise SignInError(why, detail=self.diagnose(e, secrets)) from None
        if not 100 <= status <= 599:
            raise SignInError('unreachable', detail=self.diagnose(None, secrets))
        try:
            ans = json.loads(body)
        except ValueError:
            ans = None
        return status, headers, ans if isinstance(ans, dict) else None

    def sign_in(self, on_code, stop, name=DEVICE_NAME, limit=None, clock=time.monotonic, on_wait=None):
        """Sign this installation in to GarlicSaves, as GarlicTransfer 0.4.0 does (electron/device_auth.cjs): ask for a
        code (POST /api/v1/device/code with the installation's name), hand it to on_code(user_code, verification_uri,
        seconds left) for the user to enter on GarlicSaves, then check (POST /api/v1/device/token) every
        max(SIGNIN_EVERY, interval) seconds until they approve it: authorization_pending (HTTP 202) waits on, HTTP 429
        slows down. Gives up after `limit` seconds (SIGNIN_LIMIT) or when the code expires, whichever is sooner.
        stop: a threading.Event that cancels it. Returns {'worker_key', 'installation_id', 'username', 'priority'}, every
        field checked (priority: account_priority() of the answer, None when it doesn't say); anything else raises
        SignInError. Of GarlicSaves' answers nothing but those fields is kept or shown.
        A 429 to the code request (1.59.0): a Retry-After of at most SIGNIN_RETRY_MAX seconds is waited out (on_wait(seconds)
        is told first, for the countdown; stop cancels the wait) and the code asked for ONCE more; a longer one, none, or
        a second 429 raises SignInError('rate_limited', 429, wait=its Retry-After or None)."""
        limit = SIGNIN_LIMIT if limit is None else limit
        body = {'name': str(name)[:64]}
        status, headers, ans = self._device(CODE_PATH, body)
        if status == 429:
            wait = retry_after(headers.get('retry-after'), dates=True)
            if wait is None or wait > SIGNIN_RETRY_MAX:
                raise SignInError('rate_limited', status, wait=wait)
            if on_wait is not None:
                on_wait(wait)
            if stop.wait(wait):
                raise SignInError('cancelled')
            status, headers, ans = self._device(CODE_PATH, body)          # the one try again, never more
            if status == 429:
                raise SignInError('rate_limited', status, wait=retry_after(headers.get('retry-after'), dates=True))
        start = clock()
        if not 200 <= status < 300:
            raise SignInError('rate_limited' if status == 429 else 'unavailable' if status >= 500 or _challenge(status, headers)
                              else 'bad_answer', status)
        a = ans or {}
        dc, uc, link = a.get('device_code'), a.get('user_code'), a.get('verification_uri')
        expires, interval = _seconds(a, 'expires_in', 1, 86400, SIGNIN_LIMIT), _seconds(a, 'interval', 0, 3600, SIGNIN_EVERY)
        if (ans is None or not isinstance(dc, str) or not DEVICE_CODE_RE.fullmatch(dc) or not isinstance(uc, str)
                or not USER_CODE_RE.fullmatch(uc) or not isinstance(link, str) or not link or expires is None or interval is None):
            raise SignInError('bad_answer', status)
        if not web_link(link):                  # never opened, never shown: javascript:, file:, a user name before the host...
            raise SignInError('bad_link', status)
        deadline = min(start + limit, clock() + expires)
        on_code(uc, link, max(0.0, deadline - clock()))
        interval, misses = max(SIGNIN_EVERY, interval), 0
        while True:
            if stop.wait(max(0.0, min(interval, deadline - clock()))):
                raise SignInError('cancelled')
            if clock() >= deadline:
                raise SignInError('expired')
            try:
                status, headers, ans = self._device('/api/v1/device/token', {'device_code': dc})
            except SignInError:                 # no answer this time
                misses += 1
                if misses >= SIGNIN_MISSES:
                    raise
                continue
            if stop.is_set():
                raise SignInError('cancelled')
            word = _word(ans)
            if status == 429 or word in SLOW_DOWN:  # wait longer from now on: 5 s more (RFC 8628), or what Retry-After asks
                interval, misses = max(interval + SIGNIN_SLOWER, retry_after(headers.get('retry-after')) or 0), 0
                continue
            if status >= 500:
                misses += 1
                if misses >= SIGNIN_MISSES:
                    raise SignInError('unavailable', status)
                continue
            misses = 0
            if word in PENDING:
                continue
            if 200 <= status < 300 and word == 'authorized':
                return _credentials(ans, status)
            if word in EXPIRED or status == 410:
                raise SignInError('expired', status)
            if word in DENIED or status == 403 and ans is not None:
                raise SignInError('refused', status)
            raise SignInError('bad_answer', status)

    def account(self, now=None, report=None):
        """The signed-in account (1.59.0): GET /api/v1/account with the worker key and the installation ID, as
        GarlicSaves' own GarlicTransfer asks for it. Returns parse_account()'s {'username', 'priority'}, or None for any
        answer but a 200 Save Garage understands, or none at all. Read only: it changes nothing at GarlicSaves, and its
        answer never marks the key refused (refused()), never starts a rate limit and never counts in health: a check of
        the account isn't a job. NotSignedIn without a key. report (1.60.0), a list when given, gets account_report()'s
        line about this check, for Show details: the status, the fields there and whether Priority was found."""
        def tell(*a):
            if report is not None:
                try:
                    report.append(account_report(*a, now=now))
                except Exception:               # a line for Show details must never change what the check says
                    pass
        try:
            status, _headers, body = self._curl(['-H', 'Accept: application/json', self.server + ACCOUNT_PATH], timeout=30)
        except NotSignedIn:
            raise
        except (GarlicError, subprocess.SubprocessError, OSError) as e:
            tell(None, None, e)
            return None
        if status != 200:
            tell(status)
            return None
        if len(body) > 65536:
            tell(None, None, 'an answer of %d bytes, more than an account takes' % len(body))
            return None
        try:
            ans = json.loads(body)
        except ValueError:
            tell(status, None)
            return None
        tell(status, ans)
        return parse_account(ans, now)

    # ---- transfer key derivation ----
    # GarlicSaves hands its queued jobs to worker consoles oldest first, and has no way to call a job off. So a second
    # request for the same keys can't be answered before a first one that is still queued: it only waits behind it, and
    # later a worker derives keys nobody waits for, while the queue is at its longest. A second request therefore goes out
    # only when the first has been on a worker (running) for HEDGE_AFTER seconds, a slow console, or ended without keys
    # (failed, or its request got no answer: then RETRY_AFTER seconds later), and never once HEDGE_LAST seconds have gone,
    # when its keys couldn't come in time. Before 1.37.2 a second request went out at 7 s and a third at 14 s, queued or not.
    HEDGES, HEDGE_AFTER, HEDGE_LAST, RETRY_AFTER = 2, 7, 20, 3
    # A request or a status check that GarlicSaves doesn't answer at all (the connection opens and nothing comes back)
    # is another matter. It used to be waited on for 30 s, which is as long as the PS5 waits for its keys, so one silent
    # request lost the whole try: "could not reach GarlicSaves (no keys after 30 s, 1 request)" and NW-102254-4 on the
    # PS5, while the next request would have had keys in a second (PR #173). Now a request with no answer after ANSWER
    # seconds is sent again RESEND_AFTER seconds later, and up to SILENT such silent requests don't count towards HEDGES.
    # A silent request stays open, though: it may have made a job all the same (a slow link, a slow GarlicSaves), and if
    # its answer comes late that job is checked like any other, not left in the queue for nobody. Once GarlicSaves has
    # answered any request of the derivation, every request counts again (an open one may be in its queue), so silent
    # requests are only replaced while nothing at all comes back. No request is sent again with less than ANSWER seconds
    # left, when its keys couldn't come in time. At most HEDGES + SILENT requests in all. An HTTP error (5xx) is an
    # answer: it counts and waits RETRY_AFTER, as before. A status check is given up after ANSWER seconds and asked again
    # at the next POLL: its job goes on at GarlicSaves.
    ANSWER, RESEND_AFTER, SILENT = 5, 0.5, 2
    POLL = 1.0                  # seconds between two status checks of one request (GarlicTransfer checks every second)
    TICK = 0.25                 # seconds between two looks at how the requests are doing
    DERIVE_LIMIT = 42           # seconds a derivation goes on at most, while its asker still waits (the pairing can)
    STATUSES = ('queued', 'running', 'done', 'failed')     # a job's statuses on GarlicSaves, in order
    # GitHub #253: while requests wait in the queue (holds()), a derivation goes on for as long as its asker waits (at
    # most hold_limit()), on the job it has: a queued job is checked every POLL seconds for its first HOLD_FAST seconds,
    # then as a queued save job is (check_every), a 429 to a check is waited out (its Retry-After) and a 429 to the request
    # itself is waited out and the request made once more (a 429 makes no job). A request whose checks get no answer at
    # all for HOLD_SILENT seconds in a row ends (the connection is down, not GarlicSaves busy).
    HOLD_FAST, HOLD_SILENT = 30, 45

    def key_poll(self, waited):
        """Seconds until the next status check of a held ppr_derive job queued for `waited` seconds."""
        return self.POLL if waited < self.HOLD_FAST else max(self.POLL, self.check_every(waited))

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None, hedges=None,
               on_queue=None):
        """The transfer keys for one connection: a ppr_derive job on GarlicSaves, and at most one more when the first is
        slow on its worker or ends without keys (see HEDGES above). hedges: how many requests that GarlicSaves answered may
        go out (HEDGES unless given). OracleRelay._race gives 1 when a fallback is asked as well (1.56.0): GarlicSaves
        can't call a job off, so a second job there while it is slow would only add to its queue, and the fallback is the
        hedge. Silent requests (see ANSWER above) are still sent again, SILENT times at most, either way. While GarlicSaves answers none of them, a request with
        no answer after ANSWER seconds is sent again, up to SILENT times, without counting as one of those two, and stays
        open: a late answer's job is checked too (see ANSWER above). Gives up after `timeout` seconds in all (DERIVE_LIMIT),
        or as soon as wanted() says nobody waits for the keys any more (the transfer code stopped waiting): then no
        request goes on asking. A status check that gets no answer doesn't end its request: the job goes on at GarlicSaves,
        so it is asked about again. Once a request is refused no other goes out, and while a rate limit is known
        (limited()) none does; the refusal is raised once no other request is waited on.
        on_request() is called as each request goes out. on_status(n, status, retry_after) is told what became of
        request n (0, 1, ...): each job status seen ('queued', 'running', 'done', 'failed'), 'network' when a request or a
        check got no usable answer, or the refusal's reason ('rate_limited' with the seconds GarlicSaves asked to wait or
        None, 'key_disabled', 'bad_request'). Without a worker key it raises NotSignedIn and sends nothing.
        While requests wait in the queue (holds(), GitHub #253; see HOLD_FAST above) `timeout` is hold_limit() unless
        given, and on_queue(n, position, eta), when given, hears where a queued job stands when GarlicSaves says."""
        if not self.key:
            raise NotSignedIn()
        turn = self.line.current('transfer') if self.line is not None else None
        if turn is not None:                    # a transfer turn reserved in the Save Garage line: Data Transfer began
            turn.mark_started()
        hold = self.holds()
        hedges = self.HEDGES if hedges is None else max(1, int(hedges))
        if self.limited():                      # a rate limit GarlicSaves announced is still on: nothing goes out (issue #49)
            left = self.limit_left()
            if on_status:
                on_status(0, 'rate_limited', left)
            raise RateLimited(429, left)
        start = time.monotonic()
        deadline = start + ((self.hold_limit() if hold else self.DERIVE_LIMIT) if timeout is None else timeout)
        result = {}; done = threading.Event(); stop = threading.Event(); lock = threading.Lock()
        reqs = []                               # per request: when it went out, its last status and since when, whether it ended

        def tell(n, status, retry_after=None):
            with lock:
                r, now = reqs[n], time.monotonic()
                if status != r['status']:
                    r['status'], r['since'] = status, now
                if status == 'running' and r['running'] is None:
                    r['running'] = now
                elif status == 'queued':        # back in the queue (a worker failed it and GarlicSaves gave it to another)
                    r['running'] = None
            if on_status:
                on_status(n, status, retry_after)

        def check(args):
            # a check doesn't outlast the derivation: curl's limit is the time left, at most ANSWER seconds (at least 1):
            # a check that gets no answer is asked again at the next POLL
            return self._json(args, timeout=min(self.ANSWER + 10, max(11, deadline - time.monotonic() + 10)))

        def post(n):
            """The request itself. Holding, a 429 makes no job: its Retry-After is waited out and it is made once more,
            while the derivation goes on; None when the derivation ended meanwhile."""
            while True:
                try:
                    # waited on until the derivation ends (curl's limit is the time left plus a little, at most 30 s):
                    # after ANSWER seconds another may go out in its place, but a late answer's job is still used
                    return self._json(['-X', 'POST', self.server + '/api/v1/jobs', '-F', 'operation=ppr_derive',
                                       '-F', 'client_value=' + client_hex, '-F', 'server_value=' + server_hex],
                                      timeout=min(40, max(11, deadline - time.monotonic() + 10)))
                except RateLimited as e:
                    wait = RATE_WINDOW if e.retry_after is None else e.retry_after
                    if not hold or time.monotonic() + wait >= deadline:
                        raise
                    with lock:
                        reqs[n]['answered'] = True      # answered: never counted as a silent request meanwhile
                    tell(n, 'rate_limited', e.retry_after)
                    if stop.wait(max(1, wait)):
                        return None

        def one(n):
            try:
                answered = False
                try:
                    j = post(n)
                    answered = True
                except NetworkError:            # no answer at all
                    raise
                except Exception:               # an HTTP error or a refusal is an answer
                    answered = True
                    raise
                finally:
                    with lock:
                        reqs[n]['answered'] = answered
                if j is None or stop.is_set():  # answered after the derivation ended: nobody waits for this job
                    return
                jid = j['job_id']
                tell(n, j.get('status') if j.get('status') in self.STATUSES else 'queued')
                made = heard = time.monotonic()
                every = self.POLL
                while not stop.wait(every):
                    every = self.POLL
                    try:
                        j = check([self.server + '/api/v1/jobs/' + jid])
                        s = j.get('status')
                        heard = time.monotonic()
                        if s == 'done':
                            tell(n, s)
                            if stop.is_set():   # the derivation has ended meanwhile: nobody takes these keys
                                return
                            r = check([self.server + '/api/v1/jobs/%s/result' % jid])
                            out = bytes.fromhex(r['key1'] + r['key2'] + r['nonce1'] + r['nonce2'])
                            if len(out) != 40:
                                raise GarlicError('derive: keys of the wrong length')
                            with lock:
                                result.setdefault('v', out)
                            done.set()
                            return
                    except RateLimited as e:    # holding: GarlicSaves asks to slow down; the job keeps its place
                        if not hold:
                            raise
                        every = max(self.POLL, RATE_WINDOW if e.retry_after is None else e.retry_after)
                        continue
                    except (Unavailable, NetworkError) as e:     # no answer this time: the job goes on, ask again
                        if hold and isinstance(e, Unavailable):
                            heard = time.monotonic()            # GarlicSaves answered: busy, not down
                            every = max(self.POLL, self.HOLD_DOWN[0])
                            continue
                        tell(n, 'network')
                        if hold and time.monotonic() - heard >= self.HOLD_SILENT:
                            return              # no answer at all for a long while: the connection, not the queue
                        continue
                    if s in self.STATUSES:
                        tell(n, s)
                    if s == 'failed':
                        return
                    if hold and s == 'queued':
                        if on_queue:
                            pos, eta = self._queue_info(j)
                            if pos is not None or eta is not None:
                                on_queue(n, pos, eta)
                        every = self.key_poll(time.monotonic() - made)
            except GarlicRefused as e:
                with lock:
                    result.setdefault('refused', e)
                tell(n, e.reason, e.retry_after)
            except Exception as e:
                with lock:
                    result.setdefault('err', repr(e))
                tell(n, 'network')
            finally:
                with lock:
                    reqs[n]['over'] = time.monotonic()
                    if 'refused' in result and all(r['over'] for r in reqs):
                        done.set()              # refused, and no other request left to wait for

        def send():
            with lock:
                n = len(reqs)
                now = time.monotonic()
                reqs.append({'sent': now, 'status': None, 'since': now, 'running': None, 'over': None, 'answered': None})
            if on_request:
                on_request()
            threading.Thread(target=one, args=(n,), daemon=True).start()

        def silent_since(r):
            """Since when request r has been silent (see ANSWER above): no answer after ANSWER seconds, or it ended without
            one. None when it was answered or may still be in time."""
            if r['answered']:
                return None
            since = r['sent'] + self.ANSWER
            return min(since, r['over']) if r['over'] else since

        def another(now):
            """'now' when a second request should go out now (see HEDGES above), 'later' while one still may, else None."""
            with lock:
                heard = any(r['answered'] for r in reqs)
                quiet = [] if heard else [s for s in map(silent_since, reqs) if s is not None and s <= now]
                if (len(reqs) - min(len(quiet), self.SILENT) >= hedges or now - start > self.HEDGE_LAST
                        or 'refused' in result or 'v' in result or self.limited()):
                    return None
                last = reqs[-1]
                since = silent_since(last) if not heard else None
                if since is not None and since <= now:  # nothing back from GarlicSaves at all: send it again
                    if deadline - now < self.ANSWER:
                        return None             # its keys couldn't come in time
                    return 'now' if now - since >= self.RESEND_AFTER else 'later'
                if last['over']:                # ended without keys (failed, or no usable answer to the request itself)
                    return 'now' if now - last['over'] >= self.RETRY_AFTER else 'later'
                return 'now' if last['running'] is not None and now - last['running'] >= self.HEDGE_AFTER else 'later'
        send()
        try:
            while not done.is_set():
                now = time.monotonic()
                if now >= deadline or (wanted is not None and not wanted()):
                    break
                more = another(now)
                if more == 'now':
                    send()
                else:
                    with lock:
                        over = all(r['over'] for r in reqs)
                    if over and more is None:   # every request ended without keys and none more may go out
                        break
                done.wait(min(self.TICK, max(0.01, deadline - now)))
        finally:
            stop.set()                          # the requests stop asking
        with lock:
            keys, refused, err = result.get('v'), result.get('refused'), result.get('err')
        if keys:
            return keys
        if refused:
            raise refused
        raise GarlicError('derive failed: ' + (err or 'timeout'))


def _first_why(e):
    """Why the user's own worker gave no keys, in a few words for the details: its own text when it is the local
    worker's (which never names its address), else only the error's type."""
    text = str(e)
    if type(e).__module__ == 'localworker' and text:
        return text[len('network: '):] if text.startswith('network: ') else text
    return type(e).__name__


def still_waiting(c):
    """Whether the other end of the relay connection c still waits for its keys: False once it has closed it (the
    transfer code stopped waiting, after 30 s) or the connection failed."""
    try:
        ready, _, _ = select.select([c], [], [], 0)
        return not ready or c.recv(1, socket.MSG_PEEK) != b''
    except (OSError, ValueError):
        return False


# Derivations that ended without keys for one of these reasons are about the sign-in, not about how busy GarlicSaves is
NOT_CAPACITY = ('rate_limited', 'key_disabled', 'bad_request')


class OracleRelay:
    """Local port: receives 32 bytes, returns 40. The transfer code in vendor/poc uses it as its local key oracle.
    Each derivation is kept in self.derivations and summed up in the log (timings, counts and reasons only). `wait` is
    how long the transfer code waits for its keys, so an answer after that is logged as too late. A derivation stops
    once the transfer code has stopped waiting for it (still_waiting), and its timing goes to the client's health.

    When GarlicSaves gave no keys in time BUSY_IN_A_ROW times in a row (no worker free, a slow worker, no answer), the
    relay asks it nothing for PAUSE seconds: the PS5 tries again by itself every half minute or so, and while
    GarlicSaves is that busy each try would only add a job to its queue that comes too late. A request that arrives
    meanwhile is held, unsent, until the pause is over (then asked for, if its asker still waits) or its asker gives up.
    A refusal (rate limit, key turned off) is handled by the client itself, and keys in time end the streak."""
    # 1.56.0: PAUSE was 120 s. The PS5 waits about 30 s for its keys and tries again by itself about every half minute,
    # so a 120 s pause left about four of its tries unasked, and the send-back failed (NW-102254-4, "can't transfer
    # data") for players who had already deleted the save on the PS5. 30 s is one of those tries: the next one is asked.
    # The requests of one derivation follow PR #173 as before (Garlic.derive: at most HEDGES + SILENT, 4).
    BUSY_IN_A_ROW, PAUSE = 2, 30
    FAILOVER_PRIMARY_WAIT = 12       # with a local worker set, how long to wait on GarlicSaves before the local one takes over
    # 1.52.0: with a fallback set, how long GarlicSaves has alone before the fallback is asked too, in parallel. Pairing's
    # PS5 gives up within seconds (a pairing failed with "could not reach GarlicSaves (no keys after 4 s, 2 requests)",
    # then EOFError), so the fallback starts at once when GarlicSaves' first request fails or is refused, and after
    # KEY_HEDGE_AFTER seconds when it is merely slow. The first keys to come are used.
    KEY_HEDGE_AFTER = 4
    # 1.56.0: with a fallback asked as well (_race), the requests GarlicSaves answers for one derivation, at most: one job.
    # Without a fallback (or while the user keeps it off) Garlic.HEDGES, as before.
    HEDGES_WITH_FALLBACK = 1
    TICK = 0.05
    # 1.59.1: the fallback (Save Garage's relay, one console) is not asked merely because GarlicSaves is slow (the
    # KEY_HEDGE_AFTER hedge) while it was busy on a request in the last LOCAL_BUSY_FOR seconds and GarlicSaves clearly
    # works (garlic_up: its stats say workers online, free queue open). GarlicSaves' request failing, or GarlicSaves
    # giving up, still asks it at once, so the PS5's key window is kept as before.
    LOCAL_BUSY_FOR = 60
    garlic_up = None                            # engine/app.py sets it (FailoverGarlic's, from GarlicSaves' stats)

    def __init__(self, garlic, log=lambda m: None, wait=None, local=None, local_allowed=None, first=None,
                 first_allowed=None):
        self.g = garlic; self.log = log; self.wait = wait
        self.local = local                      # a localworker.LocalWorker or relayworker.RelayWorker for key failover, or None
        self.local_allowed = local_allowed      # asked before each use of it (the user's backup setting), None: always
        # 1.56.0: the user's own worker (localworker.LocalWorker) asked before GarlicSaves, or None; first_allowed, when
        # given, is asked before each request ("Use it first", or no GarlicSaves sign-in). When it gives no keys the
        # request goes on as without it: GarlicSaves, and `local` as GarlicSaves' fallback.
        self.first, self.first_allowed = first, first_allowed
        self.first_keys = 0                     # key requests the user's own worker served when asked first
        self.derivations = Derivations()
        self._lock = threading.Lock(); self._busy = 0; self._paused_until = 0.0
        self._local_busy_until = 0.0            # the fallback said it was busy (5xx, 429) until then (LOCAL_BUSY_FOR)
        self.local_keys = 0                     # key requests the local worker served (for the usage view)
        self.limits = getattr(garlic, 'limits', None)     # where the pause is kept across a restart (LimitStore, 1.56.0)
        if self.limits is not None:
            try:
                self._paused_until = self.limits.load().get('relayPause', 0.0)
            except Exception:
                pass
        self.sock = socket.socket(); self.sock.bind(('127.0.0.1', 0)); self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            c, _ = self.sock.accept()
            threading.Thread(target=self._handle, args=(c,), daemon=True).start()

    def paused(self):
        """Seconds left of the pause after GarlicSaves was too busy (see above), 0 when there is none."""
        with self._lock:
            return max(0.0, self._paused_until - time.monotonic())

    def _holds(self):
        """Whether GarlicSaves' requests wait in its queue (Garlic.holds, GitHub #253)."""
        try:
            return bool(self.g.holds())
        except Exception:                       # a stand-in for GarlicSaves without the setting
            return False

    def _asker_wait(self):
        """How long the transfer code waits for its keys (`wait`, a number or a callable), None when not known."""
        w = self.wait
        return w() if callable(w) else w

    def _held(self, limit_only=False):
        """Why a request must wait, unsent, now: ('held', seconds) while the relay pauses (unless limit_only),
        ('rate_limited', seconds) while GarlicSaves' rate limit is on and requests wait in its queue (GitHub #253: the
        request goes out once it is over, if its asker still waits, instead of being refused at once), else (None, 0)."""
        left = 0 if limit_only else self.paused()
        if left:
            return 'held', left
        if self._holds() and self.g.limited():
            return 'rate_limited', self.g.limit_left()
        return None, 0

    def _hold(self, c, rec, limit_only=False):
        """While the relay pauses (or GarlicSaves' rate limit is on, when requests wait in its queue): hold this request,
        unsent. True when its asker still waits once that is over."""
        why, left = self._held(limit_only)
        if not why:
            return True
        rec.saw(0, why, math.ceil(left))
        while self._held(limit_only)[0]:
            if not still_waiting(c):
                return False
            time.sleep(Garlic.TICK)
        return still_waiting(c)

    def _queue_kw(self, rec):
        """Garlic.derive's on_queue for rec, only while requests wait in the queue (a stand-in derive needn't take it)."""
        return {'on_queue': rec.queue} if self._holds() else {}

    def live(self, since):
        """The oldest derivation started at or after `since` (a time.monotonic() value) still waiting for GarlicSaves
        (Derivation.live), or None: for the page's "Waiting in the GarlicSaves queue" (GitHub #253)."""
        waiting = [x for x in (d.live() for d in self.derivations.since(since)) if x]
        return min(waiting, key=lambda x: x['started']) if waiting else None

    def _handle(self, c):
        try:
            d = b''
            while len(d) < 32:
                x = c.recv(32 - len(d))
                if not x:
                    return
                d += x
            rec = self.derivations.start()
            try:
                key = self._keys(c, d, rec)
            except Exception:
                if rec.end(False):
                    self.log(rec.summary())
                self._after(rec, False)
                return
            if rec.end(True):
                self.log(rec.summary(self._asker_wait()))
            self._after(rec, True)
            c.sendall(key)
        except Exception as e:                  # only the type: the text of a failure can quote a server answer
            self.log('key relay: %s' % type(e).__name__)
        finally:
            c.close()

    def _degraded(self):
        """Whether the primary (GarlicSaves) is in no state to serve keys in time: it has a rate limit on, or its latest
        requests have been busy/slow. Used only to decide to go to the local worker first, when one is set."""
        g = self.g
        if g.limited():
            return True
        health = getattr(g, 'health', None)
        state = health.state() if health is not None else None
        return bool(state and state['state'] == 'busy')

    def _local_ok(self):
        """Whether the fallback may be asked now: one is set and the user lets it step in."""
        if self.local is None:
            return False
        try:
            return self.local_allowed is None or bool(self.local_allowed())
        except Exception:
            return False

    def _keep_pause(self, until):
        """The pause written to the LimitStore, when there is one. Never raises."""
        if self.limits is not None:
            try:
                self.limits.put('relayPause', until)
            except Exception:
                pass

    def _served_by_local(self, rec):
        rec.saw(0, 'local', getattr(self.local, 'SERVICE', None))
        with self._lock:
            self.local_keys += 1
            was = self._paused_until
            self._busy = 0; self._paused_until = 0.0     # the local worker served it: GarlicSaves' streak is moot
        if was:
            self._keep_pause(0.0)

    def _derive_local(self, c, d, rec, wanted=None):
        """Keys from the local worker (used when GarlicSaves can't). Its timings don't feed GarlicSaves' health; counted
        for the usage view."""
        key = self.local.derive(d[:16].hex(), d[16:].hex(), wanted=wanted or (lambda: still_waiting(c)))
        self._served_by_local(rec)
        return key

    def _mark_busy(self, start):
        """Tell GarlicSaves' health a key attempt took this long without keys, so _degraded() sends the next request to
        the local worker first, instead of waiting FAILOVER_PRIMARY_WAIT on GarlicSaves again."""
        health = getattr(self.g, 'health', None)
        if health is not None:
            health.keys(max(Health.KEYS_SLOW, time.monotonic() - start), in_time=False)

    def _first_ok(self):
        """Whether the user's own worker is to be asked before GarlicSaves now."""
        if self.first is None:
            return False
        try:
            return self.first_allowed is None or bool(self.first_allowed())
        except Exception:
            return False

    def _derive_first(self, c, d, rec):
        """Keys from the user's own worker, asked before GarlicSaves (1.56.0). Its timings don't feed GarlicSaves' health
        (rec.by_local), and it leaves GarlicSaves' busy streak and pause as they are: GarlicSaves wasn't asked."""
        key = self.first.derive(d[:16].hex(), d[16:].hex(), wanted=lambda: still_waiting(c))
        rec.saw(0, 'first', getattr(self.first, 'SERVICE', None))
        with self._lock:
            self.first_keys += 1
        return key

    def _keys(self, c, d, rec):
        """Transfer keys for one request. With the user's own worker to be asked first (1.56.0): that worker, and when it
        gives no keys while the asker still waits, what follows. Without a local worker: GarlicSaves, holding while it
        is paused (1.37.2). With one: the local worker when GarlicSaves is degraded (rate limited, busy, or the pause is
        on) or when a GarlicSaves try gives no keys and the asker still waits; otherwise GarlicSaves, as normal. A
        fallback that is the worker asked first already isn't asked again for the same request."""
        if self._first_ok():
            try:
                return self._derive_first(c, d, rec)
            except Exception as e:
                self.log('Your PS5 gave no keys (%s), so %s' % (
                    _first_why(e), 'GarlicSaves is asked' if still_waiting(c) else 'the request ends'))
                if not still_waiting(c):
                    raise
                if self.local is self.first:
                    if not self._hold(c, rec):
                        raise GarlicError('held while GarlicSaves was busy')
                    return self.g.derive(d[:16].hex(), d[16:].hex(), on_request=rec.sent, on_status=rec.saw,
                                         wanted=lambda: still_waiting(c), **self._queue_kw(rec))
        if not self._local_ok():
            if not self._hold(c, rec):
                raise GarlicError('held while GarlicSaves was busy')
            return self.g.derive(d[:16].hex(), d[16:].hex(), on_request=rec.sent, on_status=rec.saw,
                                 wanted=lambda: still_waiting(c), **self._queue_kw(rec))
        if self.paused() or self._degraded():
            try:
                return self._derive_local(c, d, rec)
            except Exception as e:
                self._local_failed(e)
                if not still_waiting(c):
                    raise
        if self._holds() and self.g.limited():  # GitHub #253: the fallback gave none; GarlicSaves' limit is waited out
            if not self._hold(c, rec, limit_only=True):
                raise GarlicError('held while GarlicSaves was busy')
        return self._race(c, d, rec)

    def _local_failed(self, error):
        """The fallback gave no keys. Its failures are left out of the details (their text could quote a server), except
        a refusal for this computer's clock, which is fixed words and the one the player can fix (ClockRefused)."""
        if isinstance(error, (Unavailable, RateLimited)):
            with self._lock:
                self._local_busy_until = time.monotonic() + self.LOCAL_BUSY_FOR
        if isinstance(error, ClockRefused):
            self.log('Key service: %s' % error)

    def _skip_busy_local(self):
        """Whether the slow-GarlicSaves hedge leaves the fallback out (see LOCAL_BUSY_FOR). Never raises."""
        with self._lock:
            busy = time.monotonic() < self._local_busy_until
        if not busy or self.garlic_up is None:
            return False
        try:
            return bool(self.garlic_up())
        except Exception:
            return False

    def _race(self, c, d, rec):
        """GarlicSaves first; the fallback too, in parallel, as soon as GarlicSaves' first request fails or is refused,
        GarlicSaves gives up, or KEY_HEDGE_AFTER seconds pass without keys (1.52.0). The first keys are used; the other
        try is called off (GarlicSaves through wanted(); the fallback's answer, if any, is dropped). When neither gives
        keys, GarlicSaves' error is raised (the fallback's when GarlicSaves gave none)."""
        start = time.monotonic()
        lock = threading.Lock()
        box = {}                                # 'key', 'by' ('garlic'|'local'), 'gerr', 'lerr', 'gdone', 'ldone'
        hedge = threading.Event()

        def wanted():
            with lock:
                return 'key' not in box and still_waiting(c)

        def saw(n, status, retry_after=None):
            rec.saw(n, status, retry_after)
            if status in ('network', 'failed') + NOT_CAPACITY:
                hedge.set()

        def run(which, fn):
            try:
                k = fn()
                with lock:
                    if 'key' not in box:
                        box['key'], box['by'] = k, which
            except BaseException as e:          # noqa: B036 - kept to raise later
                with lock:
                    box[which[0] + 'err'] = e
            finally:
                with lock:
                    box[which[0] + 'done'] = True

        # one ppr_derive job at GarlicSaves for this derivation (1.56.0): the fallback is the hedge, not a second job
        # there (Garlic.derive's hedges). A request GarlicSaves doesn't answer at all is still sent again (PR #173).
        # GitHub #253: while requests wait in GarlicSaves' queue, its job goes on for as long as the asker waits (its own
        # limit), not FAILOVER_PRIMARY_WAIT: the fallback still starts beside it as before, and the first keys are used
        hold = self._holds()
        threading.Thread(target=run, daemon=True, args=('garlic', lambda: self.g.derive(
            d[:16].hex(), d[16:].hex(), timeout=None if hold else self.FAILOVER_PRIMARY_WAIT, on_request=rec.sent,
            on_status=saw, wanted=wanted, hedges=self.HEDGES_WITH_FALLBACK,
            **self._queue_kw(rec)))).start()
        local_started = skipped = False
        while True:
            with lock:
                got, gdone, ldone = 'key' in box, box.get('gdone'), box.get('ldone')
            if got or (gdone and (ldone or not local_started and not self._local_ok())) or (local_started and gdone and ldone):
                break
            if not still_waiting(c):
                break
            slow_only = not gdone and not hedge.is_set()
            if (not local_started and (gdone or hedge.is_set() or time.monotonic() - start >= self.KEY_HEDGE_AFTER)
                    and slow_only and not skipped and self._local_ok() and self._skip_busy_local()):
                skipped = True
                self.log('Key service: no keys from GarlicSaves after %d s, but %s was busy a moment ago and GarlicSaves '
                         'is taking jobs, so only GarlicSaves is asked unless it fails'
                         % (self.KEY_HEDGE_AFTER, getattr(self.local, 'SERVICE', 'the fallback')))
            if (not local_started and (gdone or hedge.is_set() or time.monotonic() - start >= self.KEY_HEDGE_AFTER)
                    and not (slow_only and skipped) and self._local_ok()):
                local_started = True
                why = ('GarlicSaves gave no keys' if gdone else "GarlicSaves' request failed" if hedge.is_set()
                       else 'no keys from GarlicSaves after %d s' % self.KEY_HEDGE_AFTER)
                self.log('Key service: %s, so %s is asked too' % (why, getattr(self.local, 'SERVICE', 'the fallback')))
                threading.Thread(target=run, daemon=True, args=('local', lambda: self.local.derive(
                    d[:16].hex(), d[16:].hex(), wanted=wanted))).start()
            time.sleep(self.TICK)
        with lock:
            key, by, gerr, lerr = box.get('key'), box.get('by'), box.get('gerr'), box.get('lerr')
        if lerr is not None:
            self._local_failed(lerr)
        if key is not None and by == 'garlic':
            return key
        self._mark_busy(start)                  # GarlicSaves was too slow, failed or refused: the next goes local first
        if key is not None:
            self._served_by_local(rec)
            return key
        raise gerr or lerr or GarlicError('derive: no keys before the asker gave up')

    def _after(self, rec, answered):
        """Note how this derivation went, in the client's health and in the busy streak (see above): keys in time or not.
        A refusal is about the sign-in, not how busy GarlicSaves is; neither is a derivation that sent nothing (held) or
        that was given up within seconds (a cancelled job)."""
        if rec.by_local:
            return                              # the local worker served it: not a GarlicSaves health or busy signal
        wait = self._asker_wait()
        in_time = answered and (wait is None or rec.seconds < wait)
        busy = not in_time and (answered or rec.reason() not in NOT_CAPACITY + ('held',)) and rec.seconds >= Health.KEYS_SLOW
        health = getattr(self.g, 'health', None)
        if health is not None and (in_time or busy):
            health.keys(rec.seconds, in_time)
        paused = None
        with self._lock:
            if in_time:
                self._busy = 0
            elif busy:
                self._busy += 1
                if self._busy >= self.BUSY_IN_A_ROW:
                    self._busy, self._paused_until = 0, time.monotonic() + self.PAUSE
                    paused = self._paused_until
        if paused is not None:
            self._keep_pause(paused)
            self.log('Key service: GarlicSaves was too busy for %d tries in a row, so Save Garage asks it nothing '
                     'for %d s' % (self.BUSY_IN_A_ROW, self.PAUSE))


class _Runner:
    """One service's try at a save job in FailoverGarlic's race: its own output path, its own stop, and how it ended."""

    def __init__(self, name, private, reason=None, early=False):
        self.name, self.private, self.reason, self.early = name, private, reason, early
        self.stop = threading.Event()
        self.started = time.monotonic()
        self.outcome = None                     # ('ok', value) or ('err', exception), once it has ended
        self.checked = None                     # the caller's check refused its result: that error
        self.handled = False
        self.parked = False                     # 1.59.4: called off in a free wait before it had a job (asked again later)


def _discard(path):
    """Remove a file or a folder that a try left, if it is there."""
    if not path:
        return
    for p in (path, path + '.zip'):
        try:
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)
        except OSError:
            pass


# 1.60.0: why Save Garage went back to GarlicSaves while the backup service was busy (FailoverGarlic.back_reason), the end
# of the job log's line. For a Priority account the free queue is never given as the reason (GitHub #344).
BACK_WHY = {'kept': 'to check its job from before (no new job)',
            'open': 'which is taking jobs again',
            'priority': "where your account's Priority still applies (GarlicSaves' workers are online)",
            'workers': "whose workers are online (whether the account has Priority isn't known yet)"}


# 1.59.4: why GarlicSaves is asked again during a free wait (FailoverGarlic._garlic_again), for the job log
AGAIN_WHY = {'priority': "asking GarlicSaves again: its limit is over and the account has Priority",
             'open': 'asking GarlicSaves again: its limit is over and its free queue is open',
             'reopening': 'asking GarlicSaves again: its limit is over and its free queue is due to reopen',
             'closed': "asking GarlicSaves again: its free queue still reads closed, but it hasn't been asked for %d min",
             'unknown': "asking GarlicSaves again: its limit is over (its stats can't be read right now)"}


class FailoverGarlic:
    """GarlicSaves with a fallback for the save crypto: a worker on the user's own console, or Save Garage's backup
    service (relayworker.RelayCrypto). Every other attribute is GarlicSaves' own. .failovers counts the backup's tries.

    With a fallback the user lets step in (allowed), decrypt, encrypt and resign are a race of at most two tries, one per
    service, each writing to a path of its own (1.51.0):
      * GarlicSaves goes first. The backup starts too (a "hedge") as soon as one of these holds, and then whichever
        finishes first with a good result is used: GarlicSaves answered a 5xx or nothing (once is enough; GarlicSaves
        is asked again meanwhile), its queue is long by its own numbers (LONG_QUEUE, LONG_ETA, when it gives them), the
        job is still queued after HEDGE_AFTER seconds, still being sent after SEND_HEDGE, or on a worker for RUN_HEDGE,
        and the backup says it is idle (its status, asked at most every STATUS_EVERY seconds). When the backup can't say
        (an older relay, a worker on the user's own console) it is tried once after EARLY_AFTER seconds queued. A
        backup that is busy, has a queue, is down or off gets no hedge.
      * When GarlicSaves fails in a way that isn't about the save or the sign-in (RETRYABLE, or its worker's CoW step,
        WORKER_FAILED), the backup does the job, waiting out its busy answers; once a hedge has failed for being busy,
        it gets this one more try. A 400 (BadRequest) or a job that failed on the save itself never goes to it.
        1.61.0 (keydis-161): nor did a 401/403 key refusal (KeyDisabled) before; signing in again didn't help a player
        whose account GarlicSaves kept refusing, and the backup doesn't use the GarlicSaves key, so it now does the job
        the same way (waiting out its busy answers like a job GarlicSaves' worker failed, GarlicSaves not asked again).
        When the backup isn't allowed or fails too, GarlicSaves' KeyDisabled ends the job (garlic_key_disabled).
      * Right after a job the backup did because GarlicSaves' queue was long (Garlic.queue_busy), the backup goes first,
        and GarlicSaves gets the job too after PRIMARY_DELAY seconds, or at once if the backup fails.
    Exactly one result is used: the first try to end with a result that passes the caller's check (check=, a callable
    given the result's path; a result it refuses is a ResultRefused, so the other service is asked: 1.52.0, a damaged
    decrypted copy from GarlicSaves goes to the backup at once) wins, under a lock; only its output is moved to the path asked for, the other try is called
    off (GarlicSaves' job is never downloaded; the backup's request is cut) and whatever it wrote is removed. A hedge
    takes the backup's one place at a time (the relay takes one request per address), so two saves at once never send
    it two. Cancel (primary.stop) stops both at once.

    allowed, when given, is asked before the backup starts (the user's "use the backup service" setting); while it says
    no, nothing goes to the backup and GarlicSaves does the job alone, as before 1.51.0, in the paths asked for.
    notify(op, phase, error) hears about the backup: 'start' (error: QueueBusy for a hedge, or what GarlicSaves raised),
    then 'done', 'failed' (error: what it raised), 'superseded' (GarlicSaves finished first; it was called off), and
    'resume' after a hedge failed (GarlicSaves carries on). progress(op, info), passed per call as on_progress, hears
    which service is working: {'service': 'garlic', 'backup' or 'both', 'status', 'position', 'eta', 'waited'}.

    first (1.56.0, "Use it first"): the primary is the user's own worker (localworker.LocalWorker) and the fallback is
    GarlicSaves' side (a FailoverGarlic of GarlicSaves and its backup, or GarlicSaves alone), which keeps its own race.
    True, or a callable asked before each job; while it says no, the job goes to the fallback as if this layer weren't
    there. Each job goes to the worker alone, into a path of its own; a result that passes the check is moved into place
    and used ('own' to notify), and any failure (no connection, a timeout, a failed job, a refused result) sends the job
    to the fallback ('start', then 'done' or 'failed'). progress hears {'service': 'worker'} while the worker has it.
    Cancel (the fallback's stop) ends the wait at once; whatever the worker still sends is thrown away. Every other
    attribute is the fallback's."""
    RETRYABLE = (RateLimited, Unavailable, NetworkError, JobTimedOut, BadResult, ResultPending)
    # a job GarlicSaves' worker ran and failed in a way that is about its own console, not the save: tried once on the
    # fallback (another console) too. 'Cannot finalize the populated CoW image' is the encrypt worker's last step (the
    # kernel's CoW conversion of the filled image); what Save Garage sends is checked for it first (encsave.check_cow,
    # and from 1.57.0 a data region the worker can't finish, which failed the same on every console: cow_unaligned).
    # When the fallback fails as well, GarlicSaves' own error is the one raised, so the page names it (enc_cow_failed).
    WORKER_FAILED = ('populated CoW image',)
    EARLY_HOLD = 300        # seconds with no hedge after the fallback was busy, limiting or unreachable on one
    HEDGE_AFTER = 15        # seconds queued at GarlicSaves before an idle backup starts too
    SEND_HEDGE = 30         # seconds of sending the save to GarlicSaves, with no job ID yet, before an idle backup starts
    EARLY_AFTER = 60        # seconds queued before a backup that can't tell its state is tried once
    LONG_QUEUE = 3          # GarlicSaves puts the job this far back in its queue (when it says): the backup starts now
    LONG_ETA = 45           # or says it starts in this many seconds or more
    RUN_HEDGE = 120         # seconds on a GarlicSaves worker before an idle backup starts too
    PRIMARY_DELAY = 30      # backup first: seconds before GarlicSaves gets the job too
    STATUS_EVERY = 10       # seconds the backup's status is used for before it is asked again
    TICK = 0.1              # seconds between two looks at the race
    BACKUP_TRIES = 2        # tries of the backup per job at most: a hedge, then one after GarlicSaves failed
    NOT_FREE = ('busy', 'queued', 'down', 'off')
    # 1.59.1, back to GarlicSaves: the backup service is one console, so a job that went to it after GarlicSaves failed
    # could wait there a long time ("busy, trying again in 30 s") while GarlicSaves was fine again. While the backup has
    # the job alone, looks busy (it said so, or its status does) and has had it SWITCH_AFTER seconds, GarlicSaves gets it
    # again too when it looks usable: this request's job from before is still kept there (it is checked, no new job), or
    # GarlicSaves' public stats (garlic_up) say its workers are online and its free queue is open. The backup carries on
    # meanwhile and the first good result is used, as in every race. Never more than one try per service at a time, at
    # most BACKS times per job, and GarlicSaves not again within MIN_SIDE seconds of its last try ending (no flapping).
    # 1.60.0 (GitHub #344): a Priority account's jobs don't wait on GarlicSaves' free queue, so garlic_up says how usable
    # GarlicSaves is for this account: 'open' (workers online, free queue open), 'priority' (workers online and the
    # signed-in account has Priority, whatever the free queue does), 'workers' (workers online, the free queue closed,
    # and whether the account has Priority isn't known: its check got no answer), or None. 'open' and 'priority' send
    # the job back after SWITCH_AFTER; 'workers' only after SWITCH_UNKNOWN, as the job may run there all the same. True
    # and False (an older garlic_up) stand for 'open' and None. With priority (a callable: True when the account is
    # known to have Priority), the backup never goes first after a long queue at GarlicSaves: GarlicSaves gets the job.
    # 1.59.3 (GitHub #348): nor when whether it has Priority isn't known (the callable says None: the account check never
    # answered, nothing remembered) while GarlicSaves' workers are online (garlic_up gives any of ROUTES, asked then and
    # there when its last answer is older than UP_EVERY): GarlicSaves keeps the job, and the backup steps in only after
    # the usual waits (a hedge, a failure, SWITCH_UNKNOWN to go back). Known to have no Priority (False): as before.
    SWITCH_AFTER = 45
    SWITCH_UNKNOWN = 180
    MIN_SIDE = 30
    BACKS = 2
    UP_EVERY = 30           # seconds garlic_up's answer is used for before it is asked again
    ROUTES = ('open', 'priority', 'workers')
    # 1.59.4 (a live test on 12 Dec 2026 with a free account: GarlicSaves up with 27 workers, its free queue closed with 308
    # waiting): GarlicSaves answered 429, the backup service was busy ("trying again in 30 s" four times), and the job
    # failed after about 4 minutes, so a free account got nothing done until the free queue reopened and had to keep
    # pressing Try again. Now, while requests wait in GarlicSaves' queue (Garlic.holds(), the queue-wait setting), a job
    # whose GarlicSaves try ended because it is limiting requests or its free queue is closed (garlic_stats: its public
    # stats, cached 30 s), with the backup busy as well, keeps waiting, trying both ("a free wait"):
    #   * the backup again BACKUP_EVERY seconds after each busy answer (its own rhythm), one request at a time;
    #   * GarlicSaves again once its rate limit is over (Garlic.limited(): Retry-After, kept in garlic-limits.json) and at
    #     least LIMIT_GAP seconds after its last try ended (one request per limit window), when its free queue is open,
    #     due to reopen (free_queue_reopen_in), or the account has Priority; while the queue reads closed with no reopen
    #     time, every CLOSED_EVERY seconds, and every UNKNOWN_EVERY when the stats can't be read;
    #   * the first good result is used, as in every race; the wait ends with FreeWaitOver (garlic_queue_cap) only once
    #     the queue-wait setting is used up (counted from when the job started), never earlier.
    # 1.60.0 (enc_cow_failed, 27 times on 1.59.3 to 1.59.5 for one Priority account): GarlicSaves' worker failed the job's
    # last step (WORKER_FAILED), the backup was busy four times and the job failed there and then. Such a job now waits for
    # the backup the same way ("worker"): the backup again BACKUP_EVERY seconds after each busy answer, GarlicSaves not
    # asked again (its worker failed the job, not its queue), and once the queue-wait setting is used up GarlicSaves' own
    # error ends the job (enc_cow_failed), as it did before.
    # 1.61.0 (players on 1.60.0 and 1.60.1, 13 Dec 2026): in a free wait the backup service's web server answered HTTP
    # 500 (nginx out of connections) or Cloudflare's 520, and the job ended as "internal" after 30 to 50 minutes. Such an
    # answer (FrontDown) is now tried again like a busy one, the gap growing each time it comes again (BACKUP_EVERY, then
    # twice that, up to FRONT_EVERY_MAX); once the queue-wait setting is used up the job ends with a FrontDown that says
    # for how long (backup_unreachable), not FreeWaitOver, as it was the backup service that couldn't be reached.
    # 1.62.0 (backoff-162, see Backoff): in a free wait each try of the backup asks its status first and sends the save
    # only when the status shows a free place (relayworker.RelayCrypto.place; one look per try: busy_tries=1). While it
    # stays busy the gap before the next look grows: BACKUP_EVERY, then twice that each time, up to BACKUP_CAP times
    # BACKUP_EVERY (4 min), each gap stretched by a random 0 to BACKUP_JITTER of itself; a Retry-After the backup gave is
    # waited out in full, however long. A try sent because a place was free starts the gaps again from BACKUP_EVERY.
    # The page says "busy, checking again in N s" (progress: backupIn). GarlicSaves' side of the wait is as it was.
    FRONT_EVERY_MAX = 300
    BACKUP_EVERY = 30
    BACKUP_CAP = 8
    BACKUP_JITTER = 0.25
    LIMIT_GAP = RATE_WINDOW
    CLOSED_EVERY = 300
    UNKNOWN_EVERY = 120

    def __init__(self, primary, fallback, allowed=None, notify=None, first=None, garlic_up=None, priority=None,
                 garlic_stats=None):
        self.primary, self.fallback = primary, fallback
        self.garlic_stats = garlic_stats        # 1.59.4: GarlicSaves' public stats (garlicstats.Stats.get), or None
        self._stats = {'value': None, 'at': None, 'busy': False}
        self.allowed, self.notify = allowed, notify
        self.first = first                      # the user's own worker first (see above), None: GarlicSaves first
        self.garlic_up = garlic_up              # how usable GarlicSaves is now (ROUTES; engine/app.py: its stats), or None
        self.priority = priority                # True when the signed-in account has Priority (engine/app.py), or None
        self._up = {'value': None, 'at': None, 'busy': False}
        self.failovers = {'decrypt': 0, 'encrypt': 0, 'resign': 0}
        self.early_hold_until = 0.0
        self._lock = threading.Lock()
        self._gate = threading.Semaphore(1)     # one backup request at a time from this installation
        self._status = {'value': None, 'at': None, 'busy': False}

    def _tell(self, op, phase, error):
        if self.notify is not None:
            try:
                self.notify(op, phase, error)
            except Exception:                                   # a log line must never change the job's outcome
                pass

    def _can_failover(self):
        return self.fallback is not None and (self.allowed is None or self.allowed())

    def _early_ok(self):
        """Whether a hedge may go to the fallback now: allowed, and not just after it was busy on one."""
        with self._lock:
            held = time.monotonic() < self.early_hold_until
        return not held and self._can_failover()

    def _hold_early(self):
        with self._lock:
            self.early_hold_until = time.monotonic() + self.EARLY_HOLD

    def backup_state(self):
        """The backup's state as last heard: 'idle', 'queued', 'busy', 'down', 'off' or 'unknown' (it can't say), or
        None while the first answer is awaited. Asks again in the background once STATUS_EVERY seconds have passed."""
        fn = getattr(self.fallback, 'status', None)
        if fn is None:
            return 'unknown'
        now = time.monotonic()
        with self._lock:
            st = self._status
            fresh = st['at'] is not None and now - st['at'] < self.STATUS_EVERY
            if fresh or st['busy']:
                return st['value']
            st['busy'] = True

        def ask():
            try:
                v = fn()
            except Exception:
                v = 'unknown'
            with self._lock:
                self._status.update(value=v if v in self.NOT_FREE + ('idle', 'unknown') else 'unknown',
                                    at=time.monotonic(), busy=False)
        threading.Thread(target=ask, daemon=True).start()
        return st['value']

    @classmethod
    def _route(cls, v):
        """garlic_up's answer as one of ROUTES, or None (True and False from an older garlic_up: 'open' and None)."""
        if v is True:
            return 'open'
        return v if isinstance(v, str) and v in cls.ROUTES else None

    def _garlic_looks_up(self):
        """How usable garlic_up said GarlicSaves is, as last heard: one of ROUTES, or None (also until it has said).
        Asked again in the background once UP_EVERY seconds have passed, so the race never waits for it."""
        fn = self.garlic_up
        if fn is None:
            return None
        now = time.monotonic()
        with self._lock:
            st = self._up
            if st['busy'] or (st['at'] is not None and now - st['at'] < self.UP_EVERY):
                return st['value']
            st['busy'] = True

        def ask():
            try:
                v = self._route(fn())
            except Exception:
                v = None
            with self._lock:
                self._up.update(value=v, at=time.monotonic(), busy=False)
        threading.Thread(target=ask, daemon=True).start()
        return st['value']

    def _garlic_route_now(self):
        """How usable garlic_up says GarlicSaves is (one of ROUTES, or None), asked now unless its last answer is younger
        than UP_EVERY. For the one choice a job makes before it starts; never raises."""
        fn = self.garlic_up
        if fn is None:
            return None
        with self._lock:
            st = dict(self._up)
        if st['at'] is not None and time.monotonic() - st['at'] < self.UP_EVERY:
            return st['value']
        try:
            v = self._route(fn())
        except Exception:
            v = None
        with self._lock:
            self._up.update(value=v, at=time.monotonic())
        return v

    def _garlic_first(self):
        """Whether GarlicSaves gets a job first even right after the backup did one for its long queue: the account has
        Priority, or (1.59.3, GitHub #348) whether it has isn't known and GarlicSaves' workers are online. Without a
        priority callable, or with an account known to have none: no, as before. Never raises."""
        fn = self.priority
        if fn is None:
            return False
        try:
            p = fn()
        except Exception:
            return False
        if p is True:
            return True
        return p is None and self._garlic_route_now() is not None

    # ---- 1.59.4: the free wait (see BACKUP_EVERY above)
    def _has_priority(self):
        """Whether the signed-in account is known to have Priority (the priority callable says True). Never raises."""
        try:
            return self.priority is not None and self.priority() is True
        except Exception:
            return False

    def _holds(self):
        """Whether GarlicSaves' requests wait in its queue (Garlic.holds(), the queue-wait setting on). Never raises."""
        try:
            return isinstance(self.primary, Garlic) and bool(self.primary.holds())
        except Exception:
            return False

    def _limited(self):
        try:
            return bool(self.primary.limited())
        except Exception:
            return False

    @staticmethod
    def _queue_view(d, at):
        """garlic_stats' answer d (read at time.monotonic() `at`) as {'closed', 'waiting', 'reopen_at'}, or None when it
        says nothing of the free queue. closed: closed or paused (cooldown); waiting: free_queued; reopen_at: when it
        said the free queue reopens (time.monotonic()), or None."""
        if not isinstance(d, dict) or not d.get('ok') or d.get('closed') is None:
            return None
        closed = d.get('closed') is True or d.get('cooldown') is True
        reopen = d.get('reopenIn')
        age = d.get('age') if isinstance(d.get('age'), (int, float)) else 0
        return {'closed': closed, 'waiting': d.get('freeQueued') if isinstance(d.get('freeQueued'), int) else None,
                'reopen_at': at - age + reopen if closed and isinstance(reopen, (int, float)) else None}

    def free_queue(self, now=False):
        """GarlicSaves' free queue by its stats (_queue_view), or None when they can't tell. now: ask garlic_stats here
        and now (its own 30 s cache) when the last answer is older than UP_EVERY; else, as the race's ticks do, the last
        answer, asked again in the background so the race never waits for it. Never raises."""
        fn = self.garlic_stats
        if fn is None:
            return None
        t = time.monotonic()
        with self._lock:
            st = dict(self._stats)
            fresh = st['at'] is not None and t - st['at'] < self.UP_EVERY
            go = not fresh and not st['busy']
            if go and not now:
                self._stats['busy'] = True
        if fresh or (not go and not now):
            return self._queue_view(st['value'], st['at']) if st['at'] is not None else None

        def ask():
            try:
                v = fn()
            except Exception:
                v = None
            with self._lock:
                self._stats.update(value=v, at=time.monotonic(), busy=False)
            return v
        if now:
            v = ask()
            return self._queue_view(v, time.monotonic())
        threading.Thread(target=ask, daemon=True).start()
        return self._queue_view(st['value'], st['at']) if st['at'] is not None else None

    def _garlic_again(self, now, last_end, fq):
        """While a job waits (the free wait): why GarlicSaves may be asked again now ('priority', 'open', 'reopening',
        'closed' after CLOSED_EVERY, 'unknown' after UNKNOWN_EVERY), or None. Never while its rate limit is on, nor
        within LIMIT_GAP seconds of its last try ending."""
        if self._limited():
            return None
        since = math.inf if last_end is None else now - last_end
        if since < self.LIMIT_GAP:
            return None
        if self._has_priority():
            return 'priority'
        if fq is None:
            return 'unknown' if since >= self.UNKNOWN_EVERY else None
        if not fq['closed']:
            return 'open'
        if fq['reopen_at'] is not None and now >= fq['reopen_at']:
            return 'reopening'
        return 'closed' if since >= self.CLOSED_EVERY else None

    def _kept(self, op, args):
        """GarlicSaves' job kept from an earlier try of this request (Garlic.kept_for), or None."""
        fn = getattr(self.primary, 'kept_for', None) if isinstance(self.primary, Garlic) else None
        try:
            return fn(op, args) if fn is not None else None
        except Exception:
            return None

    def _prefer_backup(self, outage):
        """The next jobs go to the backup first for a while (Garlic.set_queue_busy): QUEUE_BACKOFF after a long queue,
        OUTAGE_BACKOFF when GarlicSaves didn't answer."""
        seconds = getattr(self.primary, 'OUTAGE_BACKOFF', None) if outage else None
        if seconds is not None:
            try:
                return self.primary.set_queue_busy(True, seconds)
            except TypeError:                   # a stand-in for GarlicSaves without the span
                pass
        self.primary.set_queue_busy(True)

    def _worker_failed(self, e):
        """Whether e is a job GarlicSaves' worker failed in a way about its own console (WORKER_FAILED)."""
        return isinstance(e, JobFailed) and any(t in str(e) for t in self.WORKER_FAILED)

    @staticmethod
    def _key_refused(e):
        """1.61.0 (keydis-161): whether GarlicSaves turned the worker key down (KeyDisabled: a 401, or a 403 from its API;
        a Cloudflare challenge page is Challenged and a 400 BadRequest, neither of them this). The backup doesn't use that
        key, so it may do the job."""
        return isinstance(e, KeyDisabled)

    def _failover_error(self, e):
        """Whether GarlicSaves' error e may send the job to the backup."""
        return isinstance(e, self.RETRYABLE) or self._worker_failed(e) or self._key_refused(e)

    # 1.63.0 (priobackup-162): the "GarlicSaves is only busy, slow, rate-limited or not answering" errors, where an
    # account with Priority keeps to GarlicSaves (it waits the busy queue out within the player's wait) and never takes
    # a place on Save Garage's one thin backup service, so that free pool is kept for players without Priority. Every
    # OTHER failover case (a job GarlicSaves' worker couldn't finish, WORKER_FAILED; a key it refused, keydis-161; a bad
    # or damaged result, BadResult/ResultRefused) is a failure waiting on GarlicSaves can't clear but the backup (another
    # console, its own key) still can, so those go to the backup for a Priority account too, as before.
    GARLIC_WAIT = (RateLimited, Unavailable, NetworkError, JobTimedOut, ResultPending)

    def _garlic_only(self, e):
        """Whether GarlicSaves' error e (None for a hedge, where GarlicSaves is only slow or busy) is a busy/slow case
        an account with Priority must keep on GarlicSaves rather than send to the backup (see GARLIC_WAIT)."""
        return self._has_priority() and (e is None or isinstance(e, self.GARLIC_WAIT))

    def _backup_for(self, e):
        """Whether Save Garage's backup service may take a job now, given GarlicSaves' error e (None for a hedge while
        GarlicSaves is merely slow or busy). The backup must be allowed (allowed()), and for a Priority account only
        when GarlicSaves gave a failure waiting can't clear (see _garlic_only)."""
        return self._can_failover() and not self._garlic_only(e)

    # ---- without GarlicSaves' job details (a primary that isn't a Garlic): one try, then the fallback once
    def _run_simple(self, op, args, kw):
        try:
            return getattr(self.primary, op)(*args, **kw)
        except self.RETRYABLE as e:
            if not self._can_failover():
                raise
            return self._run_fallback(op, args, kw, e)
        except (JobFailed, KeyDisabled) as e:
            if not self._can_failover() or not (self._key_refused(e) or any(t in str(e) for t in self.WORKER_FAILED)):
                raise
            try:
                return self._run_fallback(op, args, kw, e)
            except Cancelled:
                raise
            except Exception:
                raise e from None

    def _run_fallback(self, op, args, kw, reason):
        with self._lock:
            self.failovers[op] += 1
        self._tell(op, 'start', reason)
        try:
            out = getattr(self.fallback, op)(*args, **kw)
        except Exception as e:
            self._tell(op, 'failed', e)
            raise
        self._tell(op, 'done', None)
        return out

    def _run(self, op, args, kw):
        kw = dict(kw)
        check = kw.pop('check', None)
        progress = kw.pop('on_progress', None)
        if self.first:
            return self._run_first(op, list(args), kw, check, progress)
        if not isinstance(self.primary, Garlic):
            return self._run_simple(op, args, kw)
        if not self._can_failover():            # GarlicSaves alone, in the paths asked for, as before 1.51.0
            if progress is not None:
                kw['on_progress'] = lambda info: self._report(progress, 'garlic', info)
            out = getattr(self.primary, op)(*args, **kw)
            if check is not None:
                check(out)
            return out
        return self._race(op, list(args), kw, check, progress)

    # ---- the user's own worker first (first, 1.56.0)
    def _first_now(self):
        if self.first is True:
            return True
        try:
            return callable(self.first) and bool(self.first())
        except Exception:
            return False

    def _to_fallback(self, op, args, kw, check, progress):
        """The job on the fallback, GarlicSaves' side: a FailoverGarlic takes the check and the progress itself (its race);
        GarlicSaves alone takes the progress, and the check is made here."""
        kw = dict(kw)
        fb = self.fallback
        if isinstance(fb, FailoverGarlic):
            if check is not None:
                kw['check'] = check
            if progress is not None:
                kw['on_progress'] = progress
            return getattr(fb, op)(*args, **kw)
        if isinstance(fb, Garlic) and progress is not None:
            kw['on_progress'] = lambda info: self._report(progress, 'garlic', info)
        out = getattr(fb, op)(*args, **kw)
        if check is not None:
            check(out)
        return out

    def _run_first(self, op, args, kw, check, progress):
        at = 1 if op == 'decrypt' else 2
        name = 'out_dir' if op == 'decrypt' else 'out_path'
        if len(args) <= at:
            args += [None] * (at + 1 - len(args))
            args[at] = kw.pop(name)
        if not self._first_now():
            return self._to_fallback(op, args, kw, check, progress)
        final = str(args[at])
        tag = uuid.uuid4().hex[:12]
        if op == 'decrypt':
            private = os.path.join(final, '.sg-own-%s' % tag)
        else:
            folder, base = os.path.split(final)
            private = os.path.join(folder, '.%s.sg-own-%s' % (base, tag))
        a = list(args); a[at] = private
        own_kw = {k: v for k, v in kw.items() if k == 'on_status'}
        if progress is not None:
            self._report(progress, 'worker', {'status': 'running'})
        box, lock, done = {'gone': False}, threading.Lock(), threading.Event()

        def run():
            try:
                box['val'] = getattr(self.primary, op)(*a, **own_kw)
            except BaseException as e:          # noqa: B036 - raised or handed to the fallback below
                box['err'] = e
            finally:
                with lock:
                    done.set()
                    gone = box['gone']
                if gone:
                    _discard(private)           # cancelled meanwhile: its output is never used
        threading.Thread(target=run, daemon=True).start()
        stop = getattr(self.fallback, 'stop', None)
        while not done.wait(self.TICK):
            if isinstance(stop, threading.Event) and stop.is_set():
                with lock:
                    box['gone'] = True
                    finished = done.is_set()
                if finished:
                    _discard(private)
                raise Cancelled()
        error, checked = box.get('err'), None
        if error is None:
            val = box['val']
            try:
                if check is not None:
                    check(val)
            except Cancelled:
                _discard(private)
                raise
            except BaseException as e:          # noqa: B036 - the worker's result was turned down: GarlicSaves may do better
                checked, error = e, ResultRefused('worker', e)
            else:
                try:
                    val = self._place(op, val, final)
                finally:
                    _discard(private)
                self._tell(op, 'own', None)
                return val
        _discard(private)
        if not isinstance(error, Exception) or isinstance(error, Cancelled):
            raise error
        if not self._can_failover():
            raise checked if checked is not None else error
        with self._lock:
            self.failovers[op] += 1
        self._tell(op, 'start', error)
        try:
            out = self._to_fallback(op, args, kw, check, progress)
        except Exception as e:
            self._tell(op, 'failed', e)
            raise
        self._tell(op, 'done', None)
        return out

    @staticmethod
    def _place(op, val, final):
        """A try's result, written to a path of its own, moved to the path asked for: a decrypted folder into the folder
        asked for (over what is there, as an unzip would), an image to its path. Returns where it is now."""
        if op == 'decrypt':
            top = os.path.basename(os.path.normpath(val))
            dest = os.path.join(final, top)
            if os.path.isdir(dest):             # a folder already there: the result goes over it, as an unzip would
                shutil.copytree(val, dest, dirs_exist_ok=True)
            else:
                os.replace(val, dest)
            return dest
        os.replace(val, final)
        return final

    @staticmethod
    def _report(progress, service, info, backup=False, back=False, wait=None, again=None):
        """progress hears which service has the job; wait (1.59.4), during a free wait: {'why': 'closed' or 'limited',
        'waiting': the free queue's count or None} (1.60.0: 'worker' while only the backup is waited for, which the page
        shows as the backup having the job); again (1.62.0, 'backupIn'): in a free wait, the seconds before the busy
        backup is asked again."""
        try:
            progress(dict({'service': service, 'status': (info or {}).get('status'), 'position': (info or {}).get('position'),
                           'eta': (info or {}).get('eta'), 'waited': (info or {}).get('waited'), 'backup': backup},
                          **({'back': True} if back else {}),
                          **({'backWhy': back} if back in ('priority', 'workers') else {}),
                          **({'wait': dict(wait)} if wait else {}),
                          **({'backupIn': again} if wait and again is not None else {})))
        except Exception:
            pass

    def _race(self, op, args, kw, check, progress):
        at = 1 if op == 'decrypt' else 2
        name = 'out_dir' if op == 'decrypt' else 'out_path'
        if len(args) <= at:
            args += [None] * (at + 1 - len(args))
            args[at] = kw.pop(name)
        final = str(args[at])
        tag = uuid.uuid4().hex[:12]

        def private(who):
            if op == 'decrypt':
                return os.path.join(final, '.sg-%s-%s' % (who, tag))
            folder, base = os.path.split(final)
            return os.path.join(folder, '.%s.sg-%s-%s' % (base, who, tag))

        lock, changed = threading.Lock(), threading.Event()
        race = {'closed': False, 'winner': None, 'progress': {}, 'trouble': None, 'order': [], 'tries': 0, 'all': [],
                'backs': 0, 'primary_end': None, 'backup_busy': False, 'back_why': None, 'wait': None, 'front': None,
                'prio_said': False,
                'backoff': Backoff(self.BACKUP_EVERY, self.BACKUP_EVERY * self.BACKUP_CAP, self.BACKUP_JITTER)}
        runners = {}
        user_stop = getattr(self.primary, 'stop', None)
        backup_kw = {k: v for k, v in kw.items() if k == 'on_status'}
        say = kw.get('on_status')

        def prio_kept():
            """1.63.0 (priobackup-162): Show details, once, when a Priority account is kept on GarlicSaves instead of
            using Save Garage's backup service while GarlicSaves is busy, slow, rate-limited or not answering."""
            if say is not None and not race['prio_said']:
                race['prio_said'] = True
                say("your account has GarlicSaves Priority, so this %s stays on GarlicSaves and does not use Save "
                    "Garage's backup service (that backup pool is kept for players without Priority); GarlicSaves "
                    "waits out a busy or slow queue within the wait you allow" % op)

        def backup_status(text):                # the backup's own words: "busy, trying again in 30 s" marks it busy
            if 'busy' in str(text):
                race['backup_busy'] = True
            m = FRONT_SAID.search(str(text))    # 1.61.0: its web server's own error, tried again by the backup itself
            if m:
                race['backup_busy'] = True
                front_seen(int(m.group(1)))
            if say is not None:
                say(text)

        def front_seen(status):
            """The backup's web server answered with an error of its own (FrontDown): noted with when it started."""
            with lock:
                f = race['front']
                race['front'] = {'status': status, 'since': f['since'] if f else time.monotonic(), 'n': f['n'] if f else 0}

        def front_over(now):
            """The FrontDown that ends a wait whose backup's last answer was its web server's own error, else None."""
            with lock:
                f = race['front']
            return FrontDown(f['status'], now - f['since']) if f else None

        backup_kw['on_status'] = backup_status
        stoppable = getattr(self.fallback, 'STOPPABLE', False)

        def finish(r, outcome):
            with lock:
                r.outcome = outcome
                race['order'].append(r)
                closed = race['closed']
                if r.name == 'garlic':
                    race['primary_end'] = time.monotonic()
            if closed:
                _discard(r.private)             # the race is over: this try's output is never used
            changed.set()

        def run(r, call):
            try:
                val = call()
            except BaseException as e:
                return finish(r, ('err', e))
            if check is not None:
                try:
                    check(val)
                except Cancelled:
                    return finish(r, ('err', Cancelled()))
                except BaseException as e:      # the caller turned this result down: the other service may do better
                    r.checked = e
                    return finish(r, ('err', ResultRefused(r.name, e)))
            finish(r, ('ok', val))

        def start_primary(hold_left=None):
            r = runners['primary'] = _Runner('garlic', private('garlic'))
            race['all'].append(r)
            a = list(args); a[at] = r.private
            with lock:
                race['progress'], race['trouble'] = {}, None

            def prog(info):
                with lock:
                    race['progress'] = dict(info)
                changed.set()

            def trouble(e):
                with lock:
                    race['trouble'] = e
                changed.set()
            pkw = dict(kw, stop=r.stop, on_progress=prog, on_trouble=trouble)
            if hold_left is not None and not math.isinf(hold_left):
                pkw['hold_left'] = max(1.0, hold_left)      # a try within a free wait: only what is left of it
            threading.Thread(target=run, args=(r, lambda: getattr(self.primary, op)(*a, **pkw)), daemon=True).start()

        def start_backup(reason, early, once=False):
            """Start the backup (the gate is held already). early: a hedge, which asks the backup once only. once (1.62.0):
            a try within a free wait, which asks once too; the wait itself spaces the tries (BACKUP_EVERY, growing)."""
            race['tries'] += 1
            r = runners['backup'] = _Runner('backup', private('backup') + '-%d' % race['tries'], reason, early)
            race['all'].append(r)
            with self._lock:
                self.failovers[op] += 1
            self._tell(op, 'start', reason)
            a = list(args); a[at] = r.private
            bkw = dict(backup_kw)
            if (early or once) and getattr(self.fallback, 'BUSY_TRIES', None):
                bkw['busy_tries'] = 1
            if stoppable:
                bkw['stop'] = r.stop

            def call():
                try:
                    return getattr(self.fallback, op)(*a, **bkw)
                finally:
                    self._gate.release()
            threading.Thread(target=run, args=(r, call), daemon=True).start()

        def gate(blocking):
            """The backup's one place: at once (a hedge), or waiting for it while watching for Cancel."""
            if not blocking:
                return self._gate.acquire(blocking=False)
            while not self._gate.acquire(timeout=self.TICK):
                if user_stop is not None and user_stop.is_set():
                    raise Cancelled()
            return True

        def win(r):
            with lock:
                race['closed'], race['winner'] = True, r
                done = [x for x in runners.values() if x is not r and x.outcome is not None]
                still = [x for x in runners.values() if x is not r and x.outcome is None]
            for x in runners.values():
                if x is not r:
                    x.stop.set()
            for x in done:
                _discard(x.private)
            val = r.outcome[1]
            try:
                val = self._place(op, val, final)
            finally:
                _discard(r.private)
            if r.name == 'backup':
                self._tell(op, 'done', None)
                primary = runners.get('primary')
                if primary is None or primary.outcome is not None:
                    drop = getattr(self.primary, 'drop_kept', None)     # GarlicSaves' job from before isn't wanted now
                    if drop is not None and isinstance(self.primary, Garlic):
                        drop(op, args)
                down = race['trouble'] is not None or (primary is not None and primary.outcome is not None and
                                                        isinstance(primary.outcome[1], (Unavailable, NetworkError, ResultPending)))
                if r.early and primary is not None and race['progress'].get('status') in ('queued', 'pending', 'sending', None):
                    # from when the backup finished; longer when GarlicSaves wasn't answering or never took the save
                    self._prefer_backup(down or race['progress'].get('status') in ('sending', None))
                elif not r.early and down:
                    self._prefer_backup(True)   # GarlicSaves failed this one for want of an answer: the next goes to the backup first
            elif any(x.name == 'backup' for x in still):
                self._tell(op, 'superseded', None)
            return val

        def hedge_reason(now, t0):
            """Why the backup should start too, now, or None. Each reason needs an idle backup, or ('free') one that is
            idle or can't tell its state; its state is asked only once a reason holds."""
            with lock:
                prog, trouble = dict(race['progress']), race['trouble']
            st, waited = prog.get('status'), prog.get('waited') or 0
            found = []
            if trouble is not None:
                why = ('GarlicSaves answered HTTP %d' % trouble.status if isinstance(trouble, Unavailable)
                       else 'GarlicSaves is limiting requests' if isinstance(trouble, RateLimited)
                       else 'no answer from GarlicSaves')
                found.append((QueueBusy(why + ', asking it again meanwhile'), 'free'))
            if st in (None, 'sending'):
                sending = now - t0
                if sending >= self.SEND_HEDGE:
                    found.append((QueueBusy('no job ID from GarlicSaves after %d s' % round(sending)),
                                  'free' if sending >= self.EARLY_AFTER else 'idle'))
            elif st in ('queued', 'pending'):
                pos, eta = prog.get('position'), prog.get('eta')
                if pos is not None and pos >= self.LONG_QUEUE:
                    found.append((QueueBusy('number %d in its queue' % pos), 'free'))
                elif eta is not None and eta >= self.LONG_ETA:
                    found.append((QueueBusy('about %d s before it starts' % eta), 'free'))
                if waited >= self.HEDGE_AFTER:
                    found.append((QueueBusy('still queued after %d s' % round(waited)),
                                  'free' if waited >= self.EARLY_AFTER else 'idle'))
            elif st == 'running' and (prog.get('running') or 0) >= self.RUN_HEDGE:
                found.append((QueueBusy('still on its worker after %d s' % round(prog['running'])), 'idle'))
            if not found:
                return None
            state = self.backup_state()
            return next((why for why, need in found if state == 'idle' or (need == 'free' and state == 'unknown')), None)

        def failure(r):
            e = r.outcome[1]
            return r.checked if r.checked is not None else e

        def lost(e):
            """GarlicSaves lost touch with its job (no answer, a 5xx, the result didn't come through): it may still be
            there, kept for the next try."""
            return isinstance(e, (NetworkError, Unavailable, ResultPending)) and not isinstance(e, RateLimited)

        def key_off():
            """keydis-161: whether GarlicSaves' latest try ended with the worker key turned down (KeyDisabled)."""
            primary = runners.get('primary')
            return primary is not None and primary.outcome is not None and self._key_refused(primary.outcome[1])

        def back_reason(now):
            """Why GarlicSaves should get the job again now while the backup has it (see SWITCH_AFTER), or None."""
            backup, primary = runners.get('backup'), runners.get('primary')
            if backup is None or backup.outcome is not None or backup.early or race['backs'] >= self.BACKS:
                return None
            if primary is not None and primary.outcome is None:
                return None                     # GarlicSaves has it already
            if key_off():
                return None                     # keydis-161: it turned the key down; asking again won't help
            if now - backup.started < self.SWITCH_AFTER:
                return None
            if primary is not None and race['primary_end'] is not None and now - race['primary_end'] < self.MIN_SIDE:
                return None
            if not (race['backup_busy'] or self.backup_state() in ('busy', 'queued', 'down')):
                return None
            if self._kept(op, args) is not None:
                return 'kept'
            route = self._garlic_looks_up()
            if route in ('open', 'priority'):
                return route
            if route == 'workers' and now - backup.started >= self.SWITCH_UNKNOWN:
                return 'workers'                # Priority not known: the job may run there all the same
            return None

        # ---- 1.59.4: the free wait (FailoverGarlic.BACKUP_EVERY)
        def held_why(e, fq):
            """Why GarlicSaves' try (that ended with e, or None while it waits on a 429) can't take the job now in a way
            worth waiting for: 'closed' (its free queue, for an account without Priority), 'limited', 'worker' (1.60.0:
            its worker failed the job's last step, so only the backup is waited for), or None."""
            if not hold or isinstance(e, (ResultPending, JobTimedOut)):
                return None
            if self._worker_failed(e) or self._key_refused(e):
                return 'worker'                 # keydis-161: a refused key too; asking GarlicSaves again won't help
            if e is not None and not isinstance(e, (RateLimited, Unavailable, NetworkError)):
                return None
            if fq is not None and fq['closed'] and not self._has_priority():
                return 'closed'
            if isinstance(e, RateLimited) or self._limited():
                return 'limited'
            return None

        def backup_busy(r, e):
            """Whether the backup's try r ended busy (or unreachable) in a way worth trying again later."""
            return (isinstance(e, (Unavailable, NetworkError)) and r.checked is None and 'switched off' not in str(e)
                    and self._can_failover())

        def waited_for(why, fq):
            """What the job waits for, after "still waiting for": the free queue to reopen, or the limit to pass."""
            if why == 'closed':
                n = fq.get('waiting') if fq else None
                return "GarlicSaves' free queue to reopen" + (', %d waiting in it' % n if n is not None else '')
            if why == 'worker':
                if key_off():
                    return "the backup service to be free, as GarlicSaves turned down the sign-in for this %s" % op
                return "the backup service to be free, as GarlicSaves' worker couldn't finish this %s" % op
            return "GarlicSaves' limit to pass"

        def wait_words(why, fq):
            if why == 'closed':
                n = fq.get('waiting') if fq else None
                return "GarlicSaves' free queue is closed" + (' (%d waiting)' % n if n is not None else '')
            left = self.primary.limit_left() if self._limited() else 0
            return 'GarlicSaves is limiting requests' + (' (for about %d s more)' % left if left else '')

        def start_wait(why, fq, now):
            """Keep the job waiting, trying both (see BACKUP_EVERY), instead of failing."""
            gap = backup_gap(runners.get('backup'))
            if race['wait'] is None:
                race['wait'] = {'why': why, 'since': now, 'backup_next': now + gap,
                                'waiting': (fq or {}).get('waiting')}
                until = ('until you cancel (the queue-wait setting has no limit)' if math.isinf(limit) else
                         'for up to %d min in all (the queue-wait setting)' % max(1, round(limit / 60)))
                every = ('checking its status every %d s at first, then less often while it stays busy, and sending '
                         'the save only once it has a free place' % self.BACKUP_EVERY)
                if why == 'worker':
                    first = ("GarlicSaves turned down the sign-in for this %s (HTTP %d)" % (op, failure(
                        runners['primary']).status) if key_off() else
                        "GarlicSaves' worker couldn't finish this %s (its last step)" % op)
                    return self._tell(op, 'wait', FreeWait(
                        "%s and Save Garage's backup service is busy, so this %s keeps waiting for the backup service "
                        "%s, %s" % (first, op, until, every)))
                self._tell(op, 'wait', FreeWait(
                    "%s and Save Garage's backup service is busy too, so this %s keeps waiting and Save Garage tries both "
                    "%s: GarlicSaves again once its limit is over and its free queue is open, the backup service %s; "
                    "the first good result is used" % (wait_words(why, fq), op, until, every)))
            else:
                race['wait'].update(why=why, backup_next=now + gap)

        def backup_gap(r):
            """1.62.0: seconds before the backup is tried again in a free wait (see BACKUP_CAP): the backoff's next gap,
            from its shortest again when the last try was sent to a free place, and at least the Retry-After it gave."""
            e = r.outcome[1] if r is not None and r.outcome is not None else None
            if getattr(e, 'after_free', False):
                race['backoff'].reset()
            gap = race['backoff'].next()
            least = getattr(e, 'retry_after', None)
            return max(gap, least) if isinstance(least, (int, float)) and not isinstance(least, bool) else gap

        def go_back(why):
            race['backs'] += 1
            race['back_why'] = why
            text = "Save Garage's backup service is busy, so Save Garage went back to GarlicSaves, " + BACK_WHY[why]
            self._tell(op, 'back', QueueBusy(text))
            start_primary()

        t0 = time.monotonic()
        hold = self._holds()
        limit = self.primary.hold_limit() if hold else 0.0
        deadline = t0 + limit
        last_emit = (None, 0.0)
        if self._kept(op, args) is None and self.primary.queue_busy() and self._early_ok() and not self._garlic_first() \
                and self.backup_state() not in self.NOT_FREE and gate(False):
            # backup first, right after it did a job because GarlicSaves' queue was long (its state, when not yet known,
            # doesn't hold it up)
            start_backup(QueueBusy('its queue was backed up a moment ago'), early=True)
        else:
            start_primary()
        try:
            while True:
                if user_stop is not None and user_stop.is_set():
                    raise Cancelled()
                with lock:                      # a backup's end first, so two ends at once are taken in a fixed order
                    ended = sorted((r for r in race['order'] if not r.handled), key=lambda r: r.name != 'backup')
                for r in ended:
                    r.handled = True
                    kind, e = r.outcome
                    if kind == 'ok':
                        return win(r)
                    backup, primary = runners.get('backup'), runners.get('primary')
                    if isinstance(e, Cancelled) and (user_stop is not None and user_stop.is_set()):
                        raise Cancelled()
                    if r is primary and r.parked and isinstance(e, Cancelled):
                        continue                    # parked in a free wait: GarlicSaves is asked again when it may be
                    if r is primary:
                        if not self._failover_error(e):
                            raise failure(r)        # about the save or the sign-in: never the backup's to do
                        if race['wait'] is not None:
                            self._tell(op, 'held', e)
                            continue                # waiting: GarlicSaves is asked again later, the backup at its rhythm
                        if backup is not None:
                            outcome = backup.outcome
                            if outcome is None:
                                continue            # the backup is at it already
                            if outcome[0] == 'ok':
                                return win(backup)  # completed since this pass took its snapshot
                        if (backup is None or (isinstance(outcome[1], self.RETRYABLE) and backup.checked is None
                                                and race['tries'] < self.BACKUP_TRIES)) \
                                and self._can_failover():
                            if not self._backup_for(e):     # a Priority account stays on GarlicSaves (reserve the pool)
                                prio_kept()
                            else:
                                gate(True)
                                start_backup(e, early=False)
                                continue
                        # (no backup try yet: only when the backup was switched off during the job, so GarlicSaves'
                        # own error ends it; 1.60.0: this read an unset outcome and threw UnboundLocalError)
                        if hold and backup is not None and backup_busy(backup, outcome[1]) and time.monotonic() < deadline:
                            fq = self.free_queue(now=True)
                            why = held_why(e, fq)
                            if why is not None:
                                start_wait(why, fq, time.monotonic())
                                continue
                        raise failure(r)
                    # the backup ended without a result
                    if r is backup:
                        if isinstance(e, FrontDown):    # 1.61.0: its web server's own error, noted for the wait's end
                            front_seen(e.status)
                        elif r.checked is None and not isinstance(e, Cancelled):
                            race['front'] = None    # it answered for itself: not unreachable now
                    if r is backup and race['wait'] is not None and backup_busy(r, e):
                        if isinstance(e, FrontDown):
                            # 1.61.0: tried again after a gap that grows each time in a row (FRONT_EVERY_MAX at most)
                            with lock:
                                race['front']['n'] += 1
                                n = race['front']['n']
                            gap = min(self.FRONT_EVERY_MAX, self.BACKUP_EVERY * 2 ** min(n - 1, 16))
                            race['wait']['backup_next'] = time.monotonic() + gap
                            self._tell(op, 'unreachable', FreeWait('%s, trying it again in %d s' % (e, round(gap))))
                        else:
                            gap = backup_gap(r)     # 1.62.0: a growing gap, at least its Retry-After
                            race['wait']['backup_next'] = time.monotonic() + gap
                            try:
                                e.again_in = math.ceil(gap)     # for the job log's line
                            except Exception:
                                pass
                            self._tell(op, 'busy', e)   # waiting: tried again at its rhythm
                        if primary is not None and primary.outcome is not None and primary.outcome[0] == 'ok':
                            return win(primary)
                        continue
                    if r is backup and hold and primary is not None and primary.outcome is None and backup_busy(r, e) \
                            and time.monotonic() < deadline:
                        with lock:
                            trouble, st = race['trouble'], race['progress'].get('status')
                        lim = isinstance(trouble, RateLimited) or st == 'limited'
                        if lim or st in (None, 'sending'):      # GarlicSaves hasn't taken the job into its queue
                            fq = self.free_queue(now=True)
                            why = held_why(RateLimited(429) if lim else None, fq) if lim or (fq and fq['closed']) else None
                            if why is not None:     # GarlicSaves waits on its limit or its closed free queue: both tried
                                self._tell(op, 'failed', e)
                                start_wait(why, fq, time.monotonic())
                                continue
                    self._tell(op, 'failed', e)
                    if r is not backup:
                        continue                    # an earlier try; a later one is under way already
                    if r.early and isinstance(e, self.RETRYABLE) and r.checked is None:
                        self._hold_early()          # busy, limiting or unreachable: no hedge for a while
                    if primary is None:
                        self._tell(op, 'resume', None)
                        start_primary()
                        continue
                    outcome = primary.outcome
                    if outcome is None:
                        self._tell(op, 'resume', None)
                    elif outcome[0] == 'ok':
                        return win(primary)
                    else:                           # both failed
                        pe = failure(primary)
                        if lost(primary.outcome[1]) and race['backs'] < self.BACKS and self._kept(op, args) is not None:
                            go_back('kept')         # GarlicSaves' job may have finished meanwhile: checked, no new job
                            continue
                        if isinstance(primary.outcome[1], ResultPending):
                            raise pe                # GarlicSaves finished it: Try again fetches it
                        if r.early and isinstance(e, self.RETRYABLE) and r.checked is None \
                                and self._failover_error(primary.outcome[1]) and race['tries'] < self.BACKUP_TRIES \
                                and self._backup_for(primary.outcome[1]):
                            gate(True)
                            start_backup(primary.outcome[1], early=False)
                            continue
                        if hold and backup_busy(r, e) and primary.checked is None and time.monotonic() < deadline:
                            fq = self.free_queue(now=True)
                            why = held_why(primary.outcome[1], fq)
                            if why is not None:     # both busy: keep waiting, trying both, instead of failing
                                start_wait(why, fq, time.monotonic())
                                continue
                        # 1.60.0 (GitHub #359): the backup got no answer at all while GarlicSaves gave one (a 5xx, a 429,
                        # a job that timed out): GarlicSaves' answer names the trouble, not "can't reach GarlicSaves"
                        answered = isinstance(e, NetworkError) and not isinstance(primary.outcome[1], NetworkError)
                        # keydis-161: GarlicSaves turned the key down: its KeyDisabled ends the job (garlic_key_disabled)
                        if isinstance(primary.outcome[1], (JobFailed, KeyDisabled)) or r.early or answered or \
                                (primary.checked is not None and r.checked is None):
                            raise pe                # GarlicSaves' own error (or its refused result) names the trouble
                        raise failure(r)
                now = time.monotonic()
                backup, primary = runners.get('backup'), runners.get('primary')
                # a hedge that finished busy (the backup-first case: it ended before GarlicSaves' try even started), left
                # in runners: GarlicSaves must not be waited on alone, so a free wait may re-enter the backup (below)
                backup_stuck = (backup is not None and backup.outcome is not None
                                and backup_busy(backup, backup.outcome[1]))
                wait = race['wait']
                if wait is not None:
                    p_on = primary is not None and primary.outcome is None
                    b_on = backup is not None and backup.outcome is None
                    with lock:
                        st = race['progress'].get('status')
                    fq = self.free_queue() if wait['why'] != 'worker' else None
                    if fq is not None:
                        if fq['closed'] and not self._has_priority():
                            wait['why'] = 'closed'
                        elif self._limited() or wait['why'] == 'closed':
                            wait['why'] = 'limited'     # open again: what is left to wait for is its limit, or the next try
                        wait['waiting'] = fq['waiting']
                    if now >= deadline and wait['why'] == 'worker':
                        # the queue-wait setting is used up: GarlicSaves' own error names the trouble (enc_cow_failed)
                        self._tell(op, 'waitover', FreeWait(
                            "waited %d min for Save Garage's backup service, which stayed busy, the most Save Garage is "
                            "set to wait" % max(1, round(limit / 60))))
                        raise failure(primary)
                    if now >= deadline and not (p_on and st in ('queued', 'pending', 'running')):
                        # the queue-wait setting is used up (a job GarlicSaves has in its queue ends by its own wait);
                        # 1.61.0: the backup's web server answering with its own error is named, with for how long
                        over = front_over(now) or FreeWaitOver(limit, wait['why'])
                        self._tell(op, 'waitover', over)
                        raise over
                    if p_on and st == 'limited' and wait['why'] == 'closed' and not primary.parked:
                        # GarlicSaves' try waits out a 429 with no job yet while its free queue reads closed: it is
                        # called off (nothing is sent meanwhile; it has no job to cancel) and asked again only when its
                        # limit is over and the queue is open or due to reopen (_garlic_again), never on each 429 alone
                        primary.parked = True
                        primary.stop.set()
                        self._tell(op, 'park', FreeWait(
                            "GarlicSaves' free queue is closed, so Save Garage stops asking it until its stats say it is "
                            "open or due to reopen (or %d min have passed)" % max(1, round(self.CLOSED_EVERY / 60))))
                    if now < deadline:
                        # a Priority account only ever waits for the backup after a worker failure it can't clear
                        # (why 'worker'); it is never kept waiting on the backup while GarlicSaves is merely busy
                        if not b_on and now >= wait['backup_next'] and self._can_failover() \
                                and (wait['why'] == 'worker' or not self._has_priority()) and gate(False):
                            start_backup(FreeWait('still waiting for %s' % waited_for(wait['why'], fq or wait)), early=False,
                                         once=True)
                            backup = runners.get('backup')
                        if not p_on and wait['why'] != 'worker':     # 1.60.0: its worker failed it: the backup alone
                            again = self._garlic_again(now, race['primary_end'], fq)
                            if again is not None:
                                text = AGAIN_WHY[again]
                                self._tell(op, 'again', FreeWait(text % max(1, round(self.CLOSED_EVERY / 60))
                                                                 if '%d' in text else text))
                                start_primary(deadline - now)
                                primary = runners.get('primary')
                elif hold and (backup is None or backup_stuck) and primary is not None and primary.outcome is None \
                        and not self._has_priority() and now < deadline:
                    # a Priority account is never put into this "both busy" free wait: GarlicSaves waits its own limit
                    # out within the player's wait and the backup pool stays free for players without Priority
                    with lock:
                        trouble, st = race['trouble'], race['progress'].get('status')
                    # GarlicSaves waits out its limit and the backup is busy (no hedge of its own, or a hedge that
                    # finished busy): both are tried. backup_stuck already knows the backup is busy and may have set an
                    # early hold, so it does not wait on _early_ok()/backup_state() the way the no-hedge-yet case does.
                    if (isinstance(trouble, RateLimited) or st == 'limited') and (
                            backup_stuck or (self._early_ok() and self.backup_state() in ('busy', 'queued'))):
                        fq = self.free_queue(now=True)
                        why = held_why(RateLimited(429), fq)
                        if why is not None:
                            start_wait(why, fq, now)
                            race['wait']['backup_next'] = now
                why = back_reason(now) if (primary is None or primary.outcome is not None) and wait is None else None
                if why is not None:
                    go_back(why)                # the backup is busy and GarlicSaves looks usable: it gets the job again
                    backup, primary = runners.get('backup'), runners.get('primary')
                elif primary is None and now - t0 >= self.PRIMARY_DELAY:
                    start_primary()             # the backup is slow too: GarlicSaves gets the job as well
                elif backup is None and primary is not None and primary.outcome is None and self._early_ok():
                    if self._has_priority():                # a Priority account is never hedged to the backup pool
                        with lock:
                            trouble = race['trouble']
                        if trouble is not None:             # GarlicSaves busy/slow/limited: it stays on GarlicSaves
                            prio_kept()
                    else:
                        reason = hedge_reason(now, t0)
                        if reason is not None and gate(False):
                            start_backup(reason, early=True)
                if progress is not None:
                    b_on = backup is not None and backup.outcome is None
                    p_on = primary is not None and primary.outcome is None
                    w = race['wait']
                    # 1.60.0: waiting for the backup alone after GarlicSaves' worker failed the job: the backup has it
                    service = 'both' if b_on and p_on else 'backup' if b_on or (w and w['why'] == 'worker') else 'garlic'
                    with lock:
                        info = dict(race['progress'])
                    # a free wait shows as one, unless GarlicSaves has taken the job into its queue meanwhile
                    # 1.62.0: in a free wait, between two tries of the backup: in how many seconds it is asked again
                    again = (max(0, math.ceil(race['wait']['backup_next'] - now)) if w is not None and not b_on
                             and now < deadline else None)
                    w = {'why': w['why'], 'waiting': w.get('waiting')} if w is not None and not (
                        p_on and info.get('status') in ('queued', 'pending', 'running')) else None
                    again = again if w is not None else None
                    key = (service, info.get('status'), info.get('position'), info.get('eta'), w and tuple(sorted(w.items())),
                           again)
                    if key != last_emit[0] or now - last_emit[1] >= 1:
                        last_emit = (key, now)
                        self._report(progress, service, info, b_on,
                                     back=(race['back_why'] or True) if p_on and race['backs'] > 0 else False, wait=w,
                                     again=again)
                changed.wait(self.TICK)
                changed.clear()
        except GarlicError as e:
            kept = self._kept(op, args)         # GarlicSaves still has this request's job: the page says Try again picks it up
            if kept is not None and getattr(e, 'garlic_job', None) is None:
                try:
                    e.garlic_job = kept['job']
                except Exception:
                    pass
            raise
        finally:
            with lock:
                race['closed'] = True
                left = [r for r in race['all'] if r.outcome is not None and r is not race['winner']]
            for r in race['all']:
                r.stop.set()
            for r in left:
                _discard(r.private)

    def decrypt(self, *a, **k):
        return self._run('decrypt', a, k)

    def encrypt(self, *a, **k):
        return self._run('encrypt', a, k)

    def resign(self, *a, **k):
        return self._run('resign', a, k)

    def __getattr__(self, name):                               # everything else (sign_in, health, reachable, key, ...)
        if name in ('primary', 'fallback', 'first'):           # not set yet (a copy being made): never a loop
            raise AttributeError(name)
        return getattr(self.fallback if self.first else self.primary, name)
