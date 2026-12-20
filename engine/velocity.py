# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""VelocityCrypt: a crypt backend that runs the save decrypt and encrypt through the Velocity API (api.vty.dev). See
dev_scratch/velocity/API_SPEC.md and BUILD_NOTES.md. It serves in two ways:

  * As the crypt FAILOVER behind GarlicSaves (engine/app.py, ON BY DEFAULT): GarlicSaves stays primary; when it is
    busy or unavailable, a non-priority user's job fails over to Velocity before the Save Garage pool / maintainer
    backup. It slots into poolrouting.CryptChain as one Member. Turn the member off with SAVEGARAGE_VELOCITY=off.
    A Garlic Priority account is never failed over to Velocity (the member gate, velocity_allowed, says no for it).

  * As the full replacement for GarlicSaves (SAVEGARAGE_CRYPT=velocity): W is this object and there is NO failover, so
    a Velocity error is raised as it is and never falls back, letting the round trip be tested end to end on its own.

The HTTP flow (per API_SPEC.md):
  decrypt(image_path, out_dir) -> the extracted top folder, the SAME shape GarlicSaves' decrypt hands onward:
    POST /v1/jobs (NO bearer) -> {job_id, state:"holding", read_token}; the read_token is a one-time bearer for
    THAT job only. POST /v1/artifacts with the raw image bytes + Bearer read_token + X-Velocity-Job + X-Velocity-Name
    (+ X-Velocity-Sha256). Poll GET /v1/jobs/{id}/result until completed. GET /v1/jobs/{id}/outputs/save-tree is a ZIP
    of the folder (sce_sys, PS5IMAGE, chives.json, the save file); it is extracted into out_dir just as GarlicSaves'.
  encrypt(workspace_zip, account_id_hex, out_path) -> the sealed save-image bytes written to out_path:
    the given workspace zip is re-packed as a STORED zip (zipfile.ZIP_STORED, method 0, NOT deflated). POST /v1/jobs
    with options.account_id (16 hex). Attach, poll, GET /v1/jobs/{id}/outputs/save-image.

The signatures match engine/garlic.Garlic.decrypt / .encrypt / .resign so this object can stand in for W directly.
A one-time read_token is kept only for the life of a single job and is never reused across jobs.
"""
import hashlib
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
import zipfile

try:                                            # Windows long-path support, matching garlic.Garlic's extraction
    import winpath
    _long = winpath.long_path
except Exception:                               # standalone use / non-Windows: paths as given
    def _long(p):
        return p

DEFAULT_BASE_URL = 'https://api.vty.dev'
ENV_FLAG = 'SAVEGARAGE_CRYPT'                    # set to ENV_VALUE to turn the full-replacement Velocity test path on
ENV_VALUE = 'velocity'
ENV_URL = 'SAVEGARAGE_VELOCITY_URL'             # optional base-URL override (tests point it at a local mock)
ENV_FAILOVER = 'SAVEGARAGE_VELOCITY'            # the crypt FAILOVER member (engine/app.py): ON by default, OFF with "off"
# values that turn the failover member off (ON by default, so no value and anything else leaves it on)
_OFF = ('off', '0', 'false', 'no', 'disable', 'disabled')

_NAME_BAD = re.compile(r'[^A-Za-z0-9._-]')
_ACCOUNT_RE = re.compile(r'\A[0-9a-fA-F]{16}\Z')

# result guards (a decrypt save-tree unpacked on disk), matching garlic's RESULT_MAX_*
RESULT_MAX_ENTRIES = 4096
RESULT_MAX_UNPACKED = 1 << 30
# the raw HTTP body is read into memory before it is unpacked, so it is capped here too: a hostile or broken server
# cannot make the app allocate an unbounded response. A real save tree or image is tens of MB; this is generous.
MAX_RESPONSE = 512 << 20
MAX_ERROR_BODY = 64 << 10                        # an error body is only read for its short message (_error_text trims to 200)

POLL_EVERY = 1.0                                # seconds between result polls
POLL_TIMEOUT = 600.0                            # seconds to wait for a job to finish
HTTP_TIMEOUT = 120.0


# ---- errors: plain, Velocity-named, so a failure never looks like a GarlicSaves one -------------------------------
class VelocityError(Exception):
    """Any Velocity test-path failure."""


class VelocityRateLimited(VelocityError):
    """HTTP 429: the API is rate limiting this address (600 submits / 180 uploads / 4000 requests per 60 s)."""


class VelocityAuthError(VelocityError):
    """HTTP 401: the one-time read token was refused (wrong job, already used, or the job does not exist)."""


class VelocityBadRequest(VelocityError):
    """HTTP 400: the API rejected the request body or headers."""


class VelocityJobFailed(VelocityError):
    """The worker finished with state failed or cancelled (a failed worker is HTTP 200 with the error in result)."""


class VelocityTimeout(VelocityError):
    """The job did not reach completed within POLL_TIMEOUT."""


def enabled(env=None):
    """Whether the full-replacement Velocity test path is switched on (SAVEGARAGE_CRYPT=velocity)."""
    env = os.environ if env is None else env
    return (env.get(ENV_FLAG, '') or '').strip().lower() == ENV_VALUE


def failover_on(env=None):
    """Whether the Velocity crypt FAILOVER member is on: ON BY DEFAULT, turned off only by SAVEGARAGE_VELOCITY set to
    one of _OFF ("off", "0", "false", ...). This is the default-on, no-consent-toggle switch engine/app.py reads to
    decide whether to slot VelocityCrypt into the crypt chain behind GarlicSaves; the priority guard is separate."""
    env = os.environ if env is None else env
    return (env.get(ENV_FAILOVER, '') or '').strip().lower() not in _OFF


def base_url(env=None):
    env = os.environ if env is None else env
    return (env.get(ENV_URL, '') or '').strip().rstrip('/') or DEFAULT_BASE_URL


def from_env(env=None, **kw):
    """Build a VelocityCrypt from the environment (the base URL override, if any)."""
    return VelocityCrypt(base_url=base_url(env), **kw)


def _safe_name(name):
    """A filename the API accepts for X-Velocity-Name: letters, numbers, . - _, at most 60 characters."""
    base = os.path.basename(str(name or '')).strip() or 'save'
    base = _NAME_BAD.sub('_', base)
    return base[-60:] if len(base) > 60 else base


def _account(account_id_hex):
    a = str(account_id_hex or '').strip()
    if not _ACCOUNT_RE.fullmatch(a):
        raise VelocityBadRequest('account_id must be 16 hex characters, got %r' % account_id_hex)
    return a.lower()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect, the way engine/garlic.Garlic does: a 3xx is returned as an HTTPError (so it surfaces as a
    clean VelocityError) rather than followed. This stops a hostile Velocity server from bouncing the request, with its
    one-time bearer token, to localhost or a LAN address (SSRF)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_capped(stream, cap):
    """Read at most `cap` bytes from the HTTP response; refuse a body larger than that so a hostile or broken server
    cannot make the app allocate an unbounded amount of memory (the size is also checked after unpacking, but that is
    too late once the whole compressed body is already resident)."""
    buf = bytearray()
    while len(buf) <= cap:
        chunk = stream.read(cap + 1 - len(buf))
        if not chunk:
            return bytes(buf)
        buf += chunk
    raise VelocityError('the Velocity API sent more than %d bytes' % cap)


class VelocityCrypt:
    """The Velocity crypt backend. Two roles, same object:
      * the full-replacement W (SAVEGARAGE_CRYPT=velocity): stands in for GarlicSaves, no failover race.
      * a crypt chain Member behind GarlicSaves (engine/app.py, default on): poolrouting.CryptChain calls decrypt /
        encrypt / resign on it just as it does the pool's PoolCrypto or a LocalWorker. SERVICE names it in the job log,
        STOPPABLE tells the chain its jobs take a stop= event (they do; the poll watches it), and it has no BUSY_TRIES
        (the chain drops busy_tries for it) and no available() (the chain's Member.ok() then rests on the gate alone).
    decrypt / encrypt / resign each talk only to the Velocity API; signatures match engine/garlic.Garlic."""

    SERVICE = 'the Velocity service'
    STOPPABLE = True                                # its jobs take a stop= threading.Event, watched in _poll

    def __init__(self, base_url=DEFAULT_BASE_URL, *, version=None, opener=None, poll_every=POLL_EVERY,
                 poll_timeout=POLL_TIMEOUT, http_timeout=HTTP_TIMEOUT, on_note=None):
        self.base_url = base_url.rstrip('/')
        self.user_agent = 'SaveGarage-Velocity/%s' % (version or 'test')
        self._opener = opener or urllib.request.build_opener(_NoRedirect)
        self.poll_every = poll_every
        self.poll_timeout = poll_timeout
        self.http_timeout = http_timeout
        self._on_note = on_note
        # the W interface app.py reads directly (no failover on this path)
        self.first = None
        self.fallback = None
        self.failovers = {'decrypt': 0, 'encrypt': 0, 'resign': 0}

    # ---- HTTP -----------------------------------------------------------------------------------------------------
    def _http(self, method, path, *, token=None, headers=None, data=None):
        req = urllib.request.Request(self.base_url + path, data=data, method=method)
        req.add_header('User-Agent', self.user_agent)
        if token is not None:
            req.add_header('Authorization', 'Bearer ' + token)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            resp = self._opener.open(req, timeout=self.http_timeout)
            return resp.getcode(), _read_capped(resp, MAX_RESPONSE), dict(resp.headers)
        except urllib.error.HTTPError as e:                 # 4xx / 5xx (and a refused 3xx) still carry a short body
            return e.code, _read_capped(e, MAX_ERROR_BODY), dict(e.headers or {})
        except urllib.error.URLError as e:
            raise VelocityError('could not reach the Velocity API at %s: %s' % (self.base_url, e.reason))
        except OSError as e:
            raise VelocityError('could not reach the Velocity API at %s: %s' % (self.base_url, e))

    @staticmethod
    def _error_text(body):
        try:
            j = json.loads(body.decode('utf-8'))
            m = j.get('error')
            if isinstance(m, dict):
                return str(m.get('message') or m)
            return str(m or j)
        except (ValueError, UnicodeDecodeError, AttributeError):
            return (body[:200].decode('utf-8', 'replace') if body else '') or 'no detail'

    def _check(self, status, body):
        if status == 200:
            return
        msg = self._error_text(body)
        if status == 429:
            raise VelocityRateLimited('Velocity is rate limiting requests (HTTP 429): %s' % msg)
        if status == 401:
            raise VelocityAuthError('Velocity refused the job token (HTTP 401): %s' % msg)
        if status == 400:
            raise VelocityBadRequest('Velocity rejected the request (HTTP 400): %s' % msg)
        raise VelocityError('Velocity returned HTTP %d: %s' % (status, msg))

    def _json(self, method, path, *, token=None, headers=None, data=None):
        status, body, _ = self._http(method, path, token=token, headers=headers, data=data)
        self._check(status, body)
        try:
            return json.loads(body.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            raise VelocityError('Velocity sent a reply that is not JSON to %s' % path)

    # ---- job state machine ----------------------------------------------------------------------------------------
    def _submit(self, operation, options=None):
        """POST /v1/jobs with NO bearer -> (job_id, read_token). The read_token is one-time, for this job only."""
        payload = {'platform': 'ps5', 'operation': operation,
                   'inputs': [{'id': 'save', 'artifact_id': 'pending'}]}
        if options:
            payload['options'] = options
        data = json.dumps(payload).encode('utf-8')
        j = self._json('POST', '/v1/jobs', headers={'Content-Type': 'application/json'}, data=data)
        job_id, token = j.get('job_id'), j.get('read_token')
        if not job_id or not token:
            raise VelocityError('Velocity accepted the %s job but gave no job_id or read_token' % operation)
        return job_id, token

    def _attach(self, job_id, token, name, raw):
        """POST /v1/artifacts with the raw bytes + the one-time read token + the job and name headers."""
        headers = {'Content-Type': 'application/octet-stream',
                   'X-Velocity-Job': job_id,
                   'X-Velocity-Name': _safe_name(name),
                   'X-Velocity-Sha256': hashlib.sha256(raw).hexdigest()}
        return self._json('POST', '/v1/artifacts', token=token, headers=headers, data=raw)

    def _poll(self, job_id, token, operation, on_status=None, stop=None):
        """Poll /v1/jobs/{id}/result until completed; clear errors on failed / cancelled / timeout / cancel."""
        deadline = time.monotonic() + self.poll_timeout
        last = None
        while True:
            if stop is not None and getattr(stop, 'is_set', lambda: False)():
                raise VelocityError('the Velocity %s job was cancelled' % operation)
            j = self._json('GET', '/v1/jobs/%s/result' % job_id, token=token)
            state = j.get('state')
            if state != last:
                self._note(on_status, 'Velocity %s job %s: %s' % (operation, job_id, state))
                last = state
            if state == 'completed':
                return j
            if state == 'failed':
                raise VelocityJobFailed('the Velocity %s worker failed: %s'
                                        % (operation, self._result_error(j)))
            if state == 'cancelled':
                raise VelocityJobFailed('the Velocity %s job was cancelled' % operation)
            if state not in ('holding', 'queued', 'claimed'):
                raise VelocityError('the Velocity %s job is in an unexpected state %r' % (operation, state))
            if time.monotonic() > deadline:
                raise VelocityTimeout('the Velocity %s job did not finish in %d s (last state: %s)'
                                      % (operation, self.poll_timeout, state))
            time.sleep(self.poll_every)

    @staticmethod
    def _result_error(j):
        r = j.get('result')
        if isinstance(r, dict):
            return str(r.get('error') or r.get('message') or r)
        return str(r) if r else 'no detail'

    def _download(self, job_id, token, output):
        status, body, _ = self._http('GET', '/v1/jobs/%s/outputs/%s' % (job_id, output), token=token)
        self._check(status, body)
        return body

    def _note(self, on_status, text):
        for fn in (on_status, self._on_note):
            if fn is not None:
                try:
                    fn(text)
                except Exception:               # a note must never change the job's outcome
                    pass

    # ---- the crypt interface (matches garlic.Garlic) --------------------------------------------------------------
    def decrypt(self, image_path, out_dir, on_status=None, *, stop=None, on_progress=None, on_trouble=None,
                hold_left=None, check=None, **_ignored):
        """Encrypted image -> extracted into out_dir; returns the top-level folder, the same shape GarlicSaves'
        decrypt hands onward. PS5IMAGE and chives.json come out in that folder, so the encrypt step reuses them."""
        raw = _read(image_path)
        self._note(on_status, 'Velocity test path: submitting the decrypt job')
        job_id, token = self._submit('decrypt')
        self._attach(job_id, token, os.path.basename(str(image_path)), raw)
        self._poll(job_id, token, 'decrypt', on_status, stop)
        z = self._download(job_id, token, 'save-tree')
        top = self._extract_tree(z, out_dir)
        if check is not None:                    # keep the caller's damaged-copy check when one is given
            check(top)
        return top

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, stop=None, on_progress=None,
                on_trouble=None, hold_left=None, check=None, **_ignored):
        """The edited folder's workspace zip -> the sealed save-image bytes written to out_path. The zip is re-packed
        as a STORED zip (method 0) before it is sent, as the API requires."""
        account = _account(account_id_hex)
        stored = self._stored_zip(workspace_zip)
        self._note(on_status, 'Velocity test path: submitting the encrypt job (account %s)' % account)
        job_id, token = self._submit('encrypt', options={'account_id': account})
        self._attach(job_id, token, 'workspace.zip', stored)
        self._poll(job_id, token, 'encrypt', on_status, stop)
        img = self._download(job_id, token, 'save-image')
        if len(img) < 0x1000 or img[:2] == b'PK':
            raise VelocityError('Velocity encrypt output is not a save image (%d bytes)' % len(img))
        _write(out_path, img)
        if check is not None:
            check(out_path)
        return out_path

    def resign(self, image_path, account_id_hex, out_path, on_status=None, *, stop=None, on_progress=None,
               on_trouble=None, hold_left=None, check=None, **_ignored):
        """An encrypted image -> the same save signed for another account, written to out_path (resign op with
        options.account_id + output_image). Provided so the one W.resign call site keeps working on this path."""
        account = _account(account_id_hex)
        raw = _read(image_path)
        self._note(on_status, 'Velocity test path: submitting the resign job (account %s)' % account)
        job_id, token = self._submit('resign', options={'account_id': account, 'output_image': 'true'})
        self._attach(job_id, token, os.path.basename(str(image_path)), raw)
        self._poll(job_id, token, 'resign', on_status, stop)
        img = self._download(job_id, token, 'save-image')
        if len(img) < 0x1000 or img[:2] == b'PK':
            raise VelocityError('Velocity resign output is not a save image (%d bytes)' % len(img))
        _write(out_path, img)
        if check is not None:
            check(out_path)
        return out_path

    # ---- zip helpers ----------------------------------------------------------------------------------------------
    def _extract_tree(self, data, out_dir):
        """Extract the save-tree zip into out_dir and return the top folder, with garlic.Garlic's guards."""
        os.makedirs(_long(str(out_dir)), exist_ok=True)
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                infos = zf.infolist()
                if not infos:
                    raise VelocityError('the Velocity decrypt result is empty')
                if len(infos) > RESULT_MAX_ENTRIES or sum(i.file_size for i in infos) > RESULT_MAX_UNPACKED:
                    raise VelocityError('the Velocity decrypt result is too big')
                for i in infos:                              # path-traversal guard, as garlic does
                    n = i.filename.replace('\\', '/')
                    if n.startswith('/') or '..' in n.split('/') or ':' in n:
                        raise VelocityError('the Velocity decrypt result has an unsafe path: %r' % i.filename)
                zf.extractall(_long(str(out_dir)))
                top = infos[0].filename.replace('\\', '/').split('/')[0]
        except zipfile.BadZipFile:
            raise VelocityError('the Velocity decrypt result is not a ZIP') from None
        if not top:
            raise VelocityError('the Velocity decrypt result has no top-level folder')
        return os.path.join(str(out_dir), top)

    @staticmethod
    def _stored_zip(src_zip):
        """Re-pack src_zip (encrypt_slot builds it deflated) as a STORED zip (method 0), keeping every entry. The
        API rejects a deflated encrypt zip, so this guarantees method 0 for the edited file, sce_sys, PS5IMAGE and
        chives.json."""
        buf = io.BytesIO()
        with zipfile.ZipFile(src_zip) as zin, zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as zout:
            for info in zin.infolist():
                zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                zi.compress_type = zipfile.ZIP_STORED
                zi.external_attr = info.external_attr
                if info.is_dir():
                    zout.writestr(zi, b'')
                else:
                    zout.writestr(zi, zin.read(info))
        return buf.getvalue()


def _read(path):
    with open(_long(str(path)), 'rb') as f:
        return f.read()


def _write(path, data):
    with open(_long(str(path)), 'wb') as f:
        f.write(data)
