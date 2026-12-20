# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""An end-to-end simulation of a save's crypto job with its failover (1.51.0): a fake GarlicSaves and a fake backup
service (savegarage.dev's relay) as HTTP servers on 127.0.0.1, and the engine's own garlic.Garlic, relayworker.RelayCrypto
and garlic.FailoverGarlic talking to them through curl, as they do for real. Nothing goes to a network.

Time is scaled: every wait of the engine and of the fakes is divided by SCALE, so a scenario that takes four minutes for
a player takes seconds here; the times reported are the player's (real seconds times SCALE). curl's --speed-time is
whole seconds, so a stalled request is given up after 1 real second here (SCALE "seconds" rather than 30).

Run it as a script to print each scenario's outcome and time, for this engine or another (--engine path/to/engine, e.g.
the previous release's, which has no race, status endpoint or result check: what it lacks is left out):
    python3 tests/sendback_sim.py [--engine DIR] [--scale 20] [--only NAME ...]
With --ps5 it runs the send-back's network scenarios instead (1.57.0, PS5_SCENARIOS: a simulated PS5 against the real
dt_source over loopback, the IPv6 stall and the automatic IPv4 fallback):
    python3 tests/sendback_sim.py --ps5 [--scale 20] [--only NAME ...]
tests/test_sendback_sim.py runs every scenario and checks each ends with exactly one correct result, or a clear error,
within its time bound."""
import argparse
import http.server
import importlib
import inspect
import io
import json
import os
import struct
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

os.environ['no_proxy'] = os.environ['NO_PROXY'] = '*'      # curl must never go through a proxy here
for k in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(k, None)

PFS_MAGIC = struct.pack('<I', 20130315)
ACCOUNT = '0123456789abcdef'
TOKEN = 'c' * 64
G_IMAGE = b'\0' * 8 + PFS_MAGIC + b'G' * (0x20000 - 12)    # what GarlicSaves makes: a PFS image of two 64 KiB blocks
R_IMAGE = b'\0' * 8 + PFS_MAGIC + b'R' * (0x20000 - 12)    # what the backup makes (the same save, told apart here)


def image_check(path):
    """The app's check of a result (allocation_warning's): PFS magic at 0x08, whole 64 KiB blocks."""
    with open(path, 'rb') as f:
        head = f.read(16)
    if head[8:12] != PFS_MAGIC or os.path.getsize(path) % 0x10000:
        raise ValueError('not a save image')


def zipped(name, data):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr(name, data)
    return out.getvalue()


class Fake(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass                                    # a client that hung up (a try called off) is no news here

    def __init__(self, handler, sim):
        super().__init__(('127.0.0.1', 0), handler)
        self.sim = sim
        self.lock = threading.Lock()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return 'http://127.0.0.1:%d' % self.server_address[1]


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def answer(self, status, body=b'', headers=None, ctype='application/json'):
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def hang(self):
        self.server.sim.closing.wait()          # never answers while the scenario runs
        self.close_connection = True

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n)


class GarlicHandler(Handler):
    """GarlicSaves' worker API: POST /api/v1/jobs, GET /api/v1/jobs/<id> and /api/v1/jobs/<id>/result."""

    def do_POST(self):
        sim, sc = self.server.sim, self.server.sim.sc
        self.body()
        with self.server.lock:
            sim.g_posts += 1
            n = sim.g_posts
        g = sc.get('garlic', {})
        if g.get('submit') == 'hang':
            return self.hang()
        if g.get('submit') == '5xx' or (isinstance(g.get('submit'), int) and n <= g['submit']):
            return self.answer(503, b'<html>overloaded</html>', ctype='text/html')
        jid = 'job%d' % n
        with self.server.lock:
            sim.jobs[jid] = time.monotonic()
        self.answer(200, json.dumps({'job_id': jid, 'status': 'queued'}).encode())

    def do_GET(self):
        sim, sc = self.server.sim, self.server.sim.sc
        g = sc.get('garlic', {})
        parts = self.path.split('?')[0].strip('/').split('/')
        if len(parts) < 4 or parts[:3] != ['api', 'v1', 'jobs'] or parts[3] not in sim.jobs:
            return self.answer(404, b'{}')
        jid = parts[3]
        if len(parts) == 5 and parts[4] == 'result':
            with self.server.lock:
                sim.g_results += 1
            if g.get('result') == 'wrong':
                return self.answer(200, zipped('image', b'PK\3\4 not an image' * 300), ctype='application/zip')
            return self.answer(200, zipped('image', G_IMAGE), ctype='application/zip')
        with self.server.lock:
            sim.g_polls += 1
        if g.get('poll') == 'hang':
            return self.hang()
        if g.get('poll') == '5xx':
            return self.answer(502, b'bad gateway', ctype='text/html')
        waited = (time.monotonic() - sim.jobs[jid]) * sim.scale
        queue, run = g.get('queue', 2), g.get('run', 5)
        if queue is None or waited < queue:
            j = {'job_id': jid, 'status': 'queued'}
            if g.get('position') is not None:
                j['queue_position'] = g['position']
        elif waited < queue + run:
            j = {'job_id': jid, 'status': 'running'}
        else:
            j = {'job_id': jid, 'status': 'done'}
        self.answer(200, json.dumps(j).encode())


class RelayHandler(Handler):
    """The backup service: POST /relay/crypt (one job at a time, as its one console runs them) and GET /relay/status."""

    def do_GET(self):
        sim, r = self.server.sim, self.server.sim.sc.get('relay', {})
        if not self.path.rstrip('/').endswith('/status'):
            return self.answer(404, b'')
        with self.server.lock:
            sim.r_status += 1
        if r.get('status') == 'none':           # a relay from before 1.51.0: no such endpoint
            return self.answer(404, b'')
        state = r.get('status') or ('busy' if r.get('crypt') == 'busy' else 'idle')     # 429 is per address: the service may be idle
        with self.server.lock:
            if sim.r_active and state == 'idle':
                state = 'queued'
        self.answer(200, json.dumps({'crypt': state}).encode())

    def do_POST(self):
        sim, r = self.server.sim, self.server.sim.sc.get('relay', {})
        body = self.body()
        with self.server.lock:
            sim.r_posts += 1
            sim.r_active += 1
            sim.r_max = max(sim.r_max, sim.r_active)
        try:
            mode = r.get('crypt', 'ok')
            if mode == 'busy':
                return self.answer(503, b'busy', {'Retry-After': '30', 'Connection': 'close'}, 'text/plain')
            if mode == '429':
                return self.answer(429, b'rate_limited', {'Retry-After': '12', 'Connection': 'close'}, 'text/plain')
            end = time.monotonic() + r.get('job', 7) / sim.scale
            while time.monotonic() < end:
                if sim.closing.wait(0.01):
                    return
            with self.server.lock:
                sim.r_done += 1
            self.answer(200, R_IMAGE, {'Connection': 'close'}, 'application/octet-stream')
        finally:
            with self.server.lock:
                sim.r_active -= 1


class Sim:
    """One scenario: the two fakes, the engine pointed at them, one encrypt, and what came of it."""

    def __init__(self, engine, sc, scale):
        self.garlic, self.relayworker = engine
        self.sc, self.scale = sc, scale
        self.closing = threading.Event()
        self.jobs = {}
        self.g_posts = self.g_polls = self.g_results = 0
        self.r_posts = self.r_status = self.r_active = self.r_max = self.r_done = 0

    def build(self, tmp):
        garlic, relayworker, K = self.garlic, self.relayworker, self.scale
        self.gs = Fake(GarlicHandler, self)
        garlic_url = 'http://127.0.0.1:9' if self.sc.get('garlic', {}).get('down') else self.gs.url    # nothing listens there
        if self.sc.get('relay', {}).get('crypt') == 'down':
            self.rs = None                       # nothing listens there
            relay_url = 'http://127.0.0.1:9/relay/crypt'
        else:
            self.rs = Fake(RelayHandler, self)
            relay_url = self.rs.url + '/relay/crypt'
        g = garlic.Garlic(garlic_url, 'k' * 32, '')
        g.CHECK_EVERY = ((30 / K, 1.5 / K), (120 / K, 3.0 / K), (None, 5.0 / K))
        g.SAVE_JOB_TIMEOUT = garlic.Garlic.SAVE_JOB_TIMEOUT / K
        g.QUEUE_BACKOFF = garlic.Garlic.QUEUE_BACKOFF / K
        if 'OUTAGE_BACKOFF' in vars(garlic.Garlic):
            g.OUTAGE_BACKOFF = garlic.Garlic.OUTAGE_BACKOFF / K
        for name in ('RUNNING_EVERY', 'POLL_TIMEOUT', 'CONNECT_TIMEOUT'):
            if name in vars(garlic.Garlic):
                setattr(g, name, getattr(garlic.Garlic, name) / K)
        if 'STALL_TIME' in vars(garlic.Garlic):
            g.STALL_TIME = 1                     # curl's --speed-time is whole seconds
            g.SEND_TIMEOUT = 20
        if 'RESULT_STALL_TIME' in vars(garlic.Garlic):  # garlicdl-160: a result's download has a stall rule of its own
            g.RESULT_STALL_TIME = 1
            g.RESULT_TIMEOUT = 20
            g.DOWN_WAITS = tuple(w / K for w in garlic.Garlic.DOWN_WAITS)
        self.stop = g.stop = threading.Event()
        crypto = relayworker.RelayCrypto(url=relay_url, token=TOKEN, version='sim', sleep=lambda s: time.sleep(s / K))
        crypto.TIMEOUT = 20
        if 'STATUS_TIMEOUT' in vars(relayworker.RelayCrypto):
            crypto.STATUS_TIMEOUT = 2
        self.notes = []
        f = garlic.FailoverGarlic(g, crypto, allowed=lambda: self.sc.get('allowed', True),
                                  notify=lambda op, phase, e: self.notes.append((phase, type(e).__name__)))
        f.EARLY_HOLD = garlic.FailoverGarlic.EARLY_HOLD / K
        for name in ('HEDGE_AFTER', 'SEND_HEDGE', 'EARLY_AFTER', 'RUN_HEDGE', 'PRIMARY_DELAY', 'STATUS_EVERY'):
            if name in vars(garlic.FailoverGarlic):
                setattr(f, name, getattr(garlic.FailoverGarlic, name) / K)
        if 'TICK' in vars(garlic.FailoverGarlic):
            f.TICK = 0.01
        self.w, self.g = f, g
        self.ws = Path(tmp) / 'ws.zip'
        with zipfile.ZipFile(self.ws, 'w') as z:
            z.writestr('sdimg_SAVEDATASARC0000/SARC0000', b'JSAV' + b'j' * 200)
        self.out_dir = Path(tmp) / 'enc'
        self.out_dir.mkdir()
        self.out = self.out_dir / 'sdimg_SAVEDATASARC0000'

    def run(self):
        """{'outcome': 'garlic' | 'backup' | the error's type, 'seconds' (the player's), 'files' (what the folder holds
        after), the fakes' counts}."""
        garlic, K = self.garlic, self.scale
        legacy = 'on_progress' not in inspect.getsource(garlic.FailoverGarlic)
        with tempfile.TemporaryDirectory() as tmp:
            self.build(tmp)
            patches = []
            if legacy:                           # the previous engine's waits are time.sleep and Health.JOB_BUSY
                real = time
                patches.append((garlic, 'time', garlic.time))
                garlic.time = SimpleNamespace(monotonic=real.monotonic, time=real.time, sleep=lambda s: real.sleep(s / K))
                patches.append((garlic.Health, 'JOB_BUSY', garlic.Health.JOB_BUSY))
                garlic.Health.JOB_BUSY = garlic.Health.JOB_BUSY / K
            cancel_at = self.sc.get('cancel')
            if cancel_at is not None:
                threading.Timer(cancel_at / K, self.stop.set).start()
            kw = {} if legacy else {'check': image_check}
            def one():
                t0 = time.monotonic()
                try:
                    self.w.encrypt(str(self.ws), ACCOUNT, str(self.out), **kw)
                    data = self.out.read_bytes()
                    outcome = 'garlic' if data == G_IMAGE else 'backup' if data == R_IMAGE else 'WRONG'
                    if outcome != 'WRONG':
                        image_check(str(self.out))
                except BaseException as e:
                    outcome = type(e).__name__
                return outcome, (time.monotonic() - t0) * K
            outcome, seconds = one()
            again = None
            if self.sc.get('again'):             # the next save of the same session, 'again' seconds later (1.53.0)
                time.sleep(self.sc['again'] / K)
                self.out.unlink(missing_ok=True)
                again = one()
            time.sleep(0.3)                      # a try that was called off has its moment to clean up after itself
            files = sorted(os.listdir(self.out_dir))
            self.closing.set()
            for obj, name, value in patches:
                setattr(obj, name, value)
            for s in (self.gs, self.rs):
                if s is not None:
                    s.shutdown()
                    s.server_close()
        return {'outcome': outcome, 'seconds': round(seconds, 1), 'files': files, 'garlic_jobs': self.g_posts,
                'again': None if again is None else {'outcome': again[0], 'seconds': round(again[1], 1)},
                'garlic_results': self.g_results, 'relay_posts': self.r_posts, 'relay_max_at_once': self.r_max,
                'relay_status': self.r_status, 'notes': self.notes}


# name: (what it is, the scenario, what must come of it (outcomes allowed), the player's time bound in seconds)
SCENARIOS = {
    'fast': ('GarlicSaves queues 2 s, runs 5 s', {'garlic': {'queue': 2, 'run': 5}}, ('garlic',), 15),
    'slow_queue': ('GarlicSaves queues 4 min', {'garlic': {'queue': 240, 'run': 5}}, ('backup',), 40),
    'long_queue_position': ('GarlicSaves says number 9 in its queue',
                            {'garlic': {'queue': 240, 'run': 5, 'position': 9}}, ('backup',), 25),
    'stuck': ('GarlicSaves never starts the job', {'garlic': {'queue': None}}, ('backup',), 40),
    '5xx': ('GarlicSaves answers 503 to everything', {'garlic': {'submit': '5xx'}}, ('backup',), 25),
    '5xx_once': ('GarlicSaves answers 503 once, then works', {'garlic': {'submit': 1, 'queue': 2, 'run': 5}},
                 ('garlic', 'backup'), 25),
    'timeout': ('GarlicSaves takes the job, then its status checks hang', {'garlic': {'poll': 'hang'}}, ('backup',), 60),
    'wrong_result': ('GarlicSaves sends back something that is not a save image',
                     {'garlic': {'queue': 2, 'run': 5, 'result': 'wrong'}}, ('backup',), 30),
    'relay_busy': ('GarlicSaves queues 4 min, the backup is busy',
                   {'garlic': {'queue': 240, 'run': 5}, 'relay': {'crypt': 'busy'}}, ('garlic',), 260),
    'relay_429': ('GarlicSaves queues 2 min, the backup limits requests',
                  {'garlic': {'queue': 120, 'run': 5}, 'relay': {'crypt': '429'}}, ('garlic',), 140),
    'relay_down': ('GarlicSaves answers 503, the backup is unreachable',
                   {'garlic': {'submit': '5xx'}, 'relay': {'crypt': 'down'}},
                   ('Unavailable', 'BackupNetworkError', 'NetworkError'), 90),
    'relay_old': ('GarlicSaves queues 4 min, the backup has no status endpoint (before 1.51.0)',
                  {'garlic': {'queue': 240, 'run': 5}, 'relay': {'status': 'none'}}, ('backup',), 80),
    'opted_out': ('GarlicSaves queues 2 min, the user switched the backup off',
                  {'garlic': {'queue': 120, 'run': 5}, 'allowed': False}, ('garlic',), 140),
    'cancel': ('GarlicSaves never starts, the backup takes 60 s, Cancel at 30 s',
               {'garlic': {'queue': None}, 'relay': {'job': 60}, 'cancel': 30}, ('Cancelled',), 40),
    # 1.53.0: GarlicSaves down (it was, for about an hour, on 6 Dec 2026): the backup starts at the first sign of it, and
    # the next save of the session goes to the backup first (Garlic.OUTAGE_BACKOFF) instead of waiting for it again
    # (curl gives up on a request moving nothing after whole seconds only, so here the hang lasts 1 real second, SCALE
    # player seconds, rather than STALL_TIME)
    'submit_hang': ('GarlicSaves takes the connection and never answers', {'garlic': {'submit': 'hang'}}, ('backup',), 60),
    'garlic_down': ('Nothing answers at GarlicSaves (connection refused)', {'garlic': {'down': True}}, ('backup',), 20),
    'outage_next_save': ('GarlicSaves never answers, then the next save 3 min 20 s later',
                         {'garlic': {'submit': 'hang'}, 'again': 200}, ('backup',), 60),
    'both_at_once': ('Both finish within the same moment',
                     {'garlic': {'queue': 16, 'run': 6}, 'relay': {'job': 7}}, ('garlic', 'backup'), 40),
}


# ---------------- the send-back's network: a simulated PS5 against the real dt_source (1.57.0) ----------------
# The real dt_source command loop and data listeners (as main() runs them), over loopback sockets with the real record
# encryption (fixed session keys instead of the key service), against a simulated PS5 on 14.40 (the order of requests in
# tests/test_sendback_second_session.py's FakePS5: the catalogue and the Echo on a first data connection, a new control
# connection with 0x93, the files on a second one). '::1' stands in for this computer's link-local IPv6 address and
# '127.0.0.1' for its IPv4 address on the PS5's network. What the PS5 does is a policy:
#   v6     'ok' it opens the data connection to the IPv6 address it was given; 'blocked' it never does (a network or a
#          firewall that drops IPv6, the Mac report on 1.56.0): it waits on the control connection, as a PS5 does
#   retry  after Save Garage closes the control connection, it connects again (the PS5's own retry, or the player
#          picking Save Garage again); otherwise it gives up there
#   ctl    'ipv4' its control connection is IPv4 (every PS5 seen); 'ipv6' it is IPv6, so there is no IPv4 path to fall
#          back to
#   wait   how long the PS5 waits for a data address it can't reach before it gives up by itself (its own ~30 s)
# Time is scaled as above: the fallback's 20 s and the PS5's wait are divided by the scale.
PS5_FILES = {'sdimg_SAVEDATA00': 0x50000, 'sdimg_SAVEDATA01': 0x30000}
PS5_ENTRY, PS5_OWNER, PS5_TITLE = 137, '138c0dbf', 'PPSA01289'
PS5_KEYS = (b'c' * 16, b's' * 16, b'cnon', b'snon')       # the PS5 sends with c, Save Garage with s


class SimPS5:
    def __init__(self, dt, command, data_port, policy, scale):
        from poc.dt_psk_client import recv_exact, recv_record, send_record
        self.dt, self.command, self.data_port, self.policy, self.scale = dt, command, data_port, policy, scale
        self.io = (recv_exact, recv_record, send_record)
        self.answers = []                                   # (layout, address) of each console-info answer
        self.data_targets = []
        self.files = {}
        self.closed_by_save_garage = 0

    class Channel:
        def __init__(self, ps5, sock, data):
            recv_exact, self._recv, self._send = ps5.io
            self.sock, self.out, self.inn = sock, 0, 0
            if data:
                sock.sendall(bytes(64))
                recv_exact(sock, 64)
            else:
                recv_exact(sock, 64)
                sock.sendall(bytes(64))
            self.send(b'')

        def send(self, data):
            self._send(self.sock, PS5_KEYS[0], PS5_KEYS[2], self.out, data)
            self.out += 1

        def recv(self):
            data = self._recv(self.sock, PS5_KEYS[1], PS5_KEYS[3], self.inn)
            self.inn += 1
            return data

        def request(self, cmd, sub, body=b'', size=None):
            self.send(struct.pack('<BBHIQ', cmd, sub, 0x140, 0, len(body) if size is None else size))
            if body:
                self.send(body)

        def header(self):
            cmd, sub, version, result, size = struct.unpack('<BBHIQ', self.recv())
            return SimpleNamespace(cmd=cmd, sub=sub, result=result, size=size)

    def power_request(self):
        body = bytearray(88)
        struct.pack_into('<I', body, 44, 3)                 # hardware 3
        struct.pack_into('<I', body, 48, 0x292)
        body[52:56] = self.dt.EXTENDED_FLAG                 # it asks for the newer console info: data over IPv6
        struct.pack_into('<I', body, 76, 0x14400005)
        struct.pack_into('<I', body, 84, 1)
        return bytes(body)

    def control(self):
        import socket
        host = '::1' if self.policy.get('ctl') == 'ipv6' else '127.0.0.1'
        return self.Channel(self, socket.create_connection((host, self.command), timeout=10), data=False)

    def answer(self, ctl, cmd, sub):
        import ipaddress
        ctl.request(cmd, sub, self.power_request())
        h = ctl.header()
        if h.result == 33:                                  # 0x91: "waiting for the power button" first
            h = ctl.header()
        assert (h.cmd, h.result, h.size) == (cmd, 0, 72), h
        info = ctl.recv()
        legacy = struct.unpack_from('<H', info, 16)[0] == 1
        addr = ipaddress.ip_address(info[48:64] if legacy else info[56:72])
        addr = getattr(addr, 'ipv4_mapped', None) or addr
        self.answers.append(('legacy' if legacy else 'extended', str(addr)))
        return addr

    def data(self, ctl, addr):
        """The data connection to addr, or None when this PS5 can't reach it: it then waits on the control connection
        until Save Garage closes it (None) or its own wait runs out (TimeoutError)."""
        import socket
        if addr.version == 6 and self.policy.get('v6') == 'blocked':
            ctl.sock.settimeout(self.policy.get('wait', 30) / self.scale)
            try:
                ctl.recv()
            except socket.timeout:
                ctl.sock.close()
                raise TimeoutError('the PS5 gave up waiting for its data connection to %s' % addr)
            except (EOFError, OSError):
                ctl.sock.close()
                self.closed_by_save_garage += 1
                return None
            raise AssertionError('Save Garage sent something unexpected while the PS5 waited')
        sock = socket.create_connection((str(addr), self.data_port), timeout=10)
        self.data_targets.append('IPv%d' % addr.version)
        return self.Channel(self, sock, data=True)

    def try_once(self):
        """One go at the transfer, from the first control connection. True: done; None: Save Garage ended it."""
        import ipaddress
        ctl = self.control()
        data = self.data(ctl, self.answer(ctl, 0x91, 0))
        if data is None:
            return None
        data.request(0xa0, 2, bytes.fromhex('0b00000000000000'))
        assert [data.header().result for _ in range(7)] == [0x23] * 6 + [0]
        data.request(0xb2, 3, struct.pack('<II', 1, 1).ljust(96, b'\0'))
        h, got = data.header(), 0
        while got < h.size:
            got += len(data.recv())
        data.request(0x92, 4, size=4_000_000)
        assert data.header().size == 4_000_000
        data.send(b'e' * 4_000_000)
        assert len(data.recv()) == 4_000_000
        data.sock.close()
        ctl.request(0xa1, 5)
        assert ctl.header().cmd == 0xa1
        ctl.recv()
        ctl.request(0xb0, 6, ipaddress.IPv6Address('fe80::5e96:66ff:fee3:4b58').packed.ljust(32, b'\0'))
        assert ctl.header().cmd == 0xb0
        ctl.sock.close()
        ctl = self.control()                                # 14.40: a new control connection, 0x93, the files
        data = self.data(ctl, self.answer(ctl, 0x93, 7))
        if data is None:
            return None
        data.request(0xb1, 8, bytes.fromhex('0800000000000000'))
        assert data.header().cmd == 0xb1
        data.request(0xb2, 9, struct.pack('<II', 2, PS5_ENTRY).ljust(96, b'\0'))
        assert data.header().size == 0
        for _ in PS5_FILES:
            header = data.recv()
            size = struct.unpack_from('<Q', header, 240)[0]
            path = header[276:1300].split(b'\0', 1)[0].decode()
            body = bytearray()
            while len(body) < size:
                body += data.recv()
            self.files[path.rsplit('/', 1)[-1]] = bytes(body)
        data.recv()                                         # the final header
        ctl.request(0xb3, 10, bytes.fromhex('0200000000000000'))
        assert ctl.header().cmd == 0xb3
        ctl.request(0x94, 11, bytes.fromhex('0100000000000000'))
        assert ctl.header().cmd == 0x94
        data.sock.close()
        ctl.sock.close()
        return True

    def run(self):
        for _ in range(3):
            done = self.try_once()
            if done:
                return 'done'
            if not self.policy.get('retry'):
                return 'ended'
        return 'ended'


# name: (what it is, the PS5's policy, dt_source's environment, what must come of it)
PS5_SCENARIOS = {
    'v6_ok': ('The PS5 reaches the IPv6 address: files over IPv6, no fallback',
              {'v6': 'ok'}, {}, 'done'),
    'v6_stall': ('The PS5 never opens the IPv6 data connection, no fallback (1.56.0): it gives up, nothing arrives',
                 {'v6': 'blocked', 'retry': True}, {'DT_NO_V4_FALLBACK': '1'}, 'stalled'),
    'v6_stall_fallback': ('The PS5 never opens the IPv6 data connection: 20 s later Save Garage ends the try, the PS5 '
                          'connects again and gets the IPv4 address, the files come over IPv4',
                          {'v6': 'blocked', 'retry': True}, {}, 'done'),
    'v6_stall_no_ipv4': ('The same, with the PS5 on IPv6 only: no IPv4 path, so no switch; the PS5 gives up',
                         {'v6': 'blocked', 'retry': True, 'ctl': 'ipv6'}, {}, 'stalled'),
    'v4_remembered': ('Send over IPv4 (remembered for this PS5): the IPv4 answer from the start',
                      {'v6': 'blocked'}, {'DT_FORCE_LEGACY': '1'}, 'done'),
}


def ps5_run(name, scale=20, dir=None):
    """Run one of PS5_SCENARIOS: {'outcome': 'done' | 'stalled' | 'ended' | an error, 'seconds' (the player's),
    'answers', 'data_targets', 'files', 'closed_by_save_garage', 'lines' (what dt_source printed)}."""
    import contextlib, socket, shutil
    from unittest.mock import patch
    vendor = str(Path(__file__).resolve().parents[1] / 'vendor')
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    from poc import dt_source as dt
    what, policy, env, _ = PS5_SCENARIOS[name]
    tmp = Path(tempfile.mkdtemp(dir=dir))
    saves = tmp / 'lib' / 'Saves' / PS5_OWNER / PS5_TITLE
    saves.mkdir(parents=True)
    files = []
    for i, (fname, size) in enumerate(PS5_FILES.items()):
        path = '/user/home/%s/savedata_prospero/%s/%s' % (PS5_OWNER, PS5_TITLE, fname)
        (saves / fname).write_bytes(bytes([0x41 + i]) * size)
        header = bytearray(1304)
        struct.pack_into('<IIQ', header, 0, 0x35504647, PS5_ENTRY, 0)
        struct.pack_into('<Q', header, 240, size)
        header[276:276 + len(path)] = path.encode()
        files.append({'file': fname, 'path': path, 'size': size, 'header': bytes(header).hex()})
    final = bytearray(1304)
    struct.pack_into('<II', final, 0, 0x35504647, PS5_ENTRY)
    manifest = tmp / 'manifest.json'
    manifest.write_text(json.dumps({str(PS5_ENTRY): {'files': files, 'final_header': bytes(final).hex()}}))
    metadata = tmp / 'metadata.db'
    shutil.copyfile(Path(vendor) / 'poc/templates/single-save.db', metadata)

    def reset():
        dt.POWER_REQUESTS.clear()
        dt.DATA_SEEN.clear()
        dt.DATA_REACHED.update(ipv6=None, answered=None, connections=0)
        dt.DATA_REACHED.pop('listener', None)
        dt.V4_FALLBACK.update(on=False, since=None, address=None)

    reset()
    with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
        probe.bind(('::1', 0))
        data_port = probe.getsockname()[1]
    fam = socket.AF_INET6 if policy.get('ctl') == 'ipv6' else socket.AF_INET
    command = socket.socket(fam, socket.SOCK_STREAM)
    command.bind(('::1' if fam == socket.AF_INET6 else '127.0.0.1', 0))
    command.listen(1)
    listeners = [command]
    args = SimpleNamespace(oracle_host='oracle', oracle_port=0)
    out = io.StringIO()
    ipv6 = []

    def prepare_ipv6():                                     # main()'s, bound to the loopback only
        if not ipv6:
            ipv6.append(dt.open_data_listener(socket.AF_INET6, '::1', args))
            listeners.append(ipv6[0])
            print('[compat] IPv6 data listener ready', flush=True)
        dt.DATA_REACHED['listener'] = ipv6[0]

    def command_loop():                                     # main()'s accept loop
        attempts = {}
        while True:
            try:
                client, address = command.accept()
            except OSError:
                return
            print(f'[tcp] connection from {address}', flush=True)
            with client:
                client.settimeout(30)
                try:
                    dt.serve_command(client, 'oracle', 0, prepare_ipv6, attempts)
                except (EOFError, OSError, ValueError) as exc:
                    print(f'[cmd] session ended: {exc}', flush=True)
            print('[tcp] waiting for the next command connection', flush=True)

    environ = {k: v for k, v in os.environ.items()
               if k not in ('DT_ADVERTISE', 'DT_FORCE_LEGACY', 'DT_NO_V4_FALLBACK', 'DT_NO_AUTO_GLOBAL', 'DT_PAIRING_PREFIX')}
    environ.update({'DT_AUTO_POWER': '1', 'DT_ASSETS': str(tmp / 'lib'), 'DT_MANIFEST': str(manifest),
                    'DT_METADATA': str(metadata), 'DT_UPLOAD_KIND': 'save', **env})
    ps5 = SimPS5(dt, command.getsockname()[1], data_port, policy, scale)
    t0 = time.monotonic()
    with contextlib.ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, environ, clear=True))
        stack.enter_context(patch.object(dt, 'DATA_PORT', data_port))
        stack.enter_context(patch.object(dt, 'METADATA_PATH', str(metadata)))
        stack.enter_context(patch.object(dt, 'V4_FALLBACK_SECONDS', 20 / scale))
        stack.enter_context(patch.object(dt, 'derive_session', return_value=PS5_KEYS))
        stack.enter_context(patch.object(dt, 'select_link_local', return_value=bytes(15) + b'\1'))     # '::1'
        stack.enter_context(patch.object(dt, 'local_global_ipv6', return_value=bytes(15) + b'\1'))
        # 1.57.0: and the adapter's own global IPv6 (note_no_global_ipv6), so no "no global IPv6" line
        stack.enter_context(patch.object(dt, 'adapter_global_ipv6', return_value=('lo', ['::1'])))
        stack.enter_context(contextlib.redirect_stdout(out))
        if policy.get('ctl') != 'ipv6':                     # main()'s IPv4 data listener, open from the start
            listeners.append(dt.open_data_listener(socket.AF_INET, '127.0.0.1', args))
        threading.Thread(target=command_loop, daemon=True).start()
        try:
            outcome = ps5.run()
        except TimeoutError:
            outcome = 'stalled'
        except Exception as e:                              # noqa: BLE001 what stopped the PS5 is the outcome
            outcome = '%s: %s' % (type(e).__name__, e)
        seconds = (time.monotonic() - t0) * scale
        time.sleep(0.1)
        for listener in listeners:
            listener.close()
    reset()
    whole = {n: bytes([0x41 + i]) * s for i, (n, s) in enumerate(PS5_FILES.items())}
    if outcome == 'done' and ps5.files != whole:
        outcome = 'files differ'
    shutil.rmtree(tmp, ignore_errors=True)
    return {'outcome': outcome, 'seconds': round(seconds, 1), 'answers': ps5.answers, 'data_targets': ps5.data_targets,
            'files': sorted(ps5.files), 'closed_by_save_garage': ps5.closed_by_save_garage,
            'lines': out.getvalue().splitlines()}


def load_engine(path):
    sys.path.insert(0, str(Path(path).resolve()))
    for m in ('garlic', 'relayworker', 'localworker'):
        sys.modules.pop(m, None)
    return importlib.import_module('garlic'), importlib.import_module('relayworker')


def run(engine, name, scale=20):
    return Sim(engine, SCENARIOS[name][1], scale).run()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', default=str(Path(__file__).resolve().parents[1] / 'engine'))
    ap.add_argument('--scale', type=float, default=20)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--ps5', action='store_true', help='run the send-back network scenarios (PS5_SCENARIOS) instead')
    a = ap.parse_args()
    if a.ps5:
        for name in a.only or PS5_SCENARIOS:
            r = ps5_run(name, a.scale)
            ok = r['outcome'] == PS5_SCENARIOS[name][3]
            print('%-18s %-7s %-10s %6.1f s  answers %s; data over %s; tries ended by Save Garage %d; files %s'
                  % (name, 'ok' if ok else 'MISSED', r['outcome'], r['seconds'], [a for a, _ in r['answers']],
                     r['data_targets'] or 'nothing', r['closed_by_save_garage'], len(r['files'])), flush=True)
        return
    engine = load_engine(a.engine)
    for name in a.only or SCENARIOS:
        what, _, allowed, bound = SCENARIOS[name]
        r = run(engine, name, a.scale)
        ok = r['outcome'] in allowed and r['seconds'] <= bound
        print('%-20s %-7s %-20s %7.1f s  garlic jobs %d, results %d; backup requests %d (at once %d), status %d  %s%s'
              % (name, 'ok' if ok else 'MISSED', r['outcome'], r['seconds'], r['garlic_jobs'], r['garlic_results'],
                 r['relay_posts'], r['relay_max_at_once'], r['relay_status'], r['files'],
                 '  next save: %s %.1f s' % (r['again']['outcome'], r['again']['seconds']) if r.get('again') else ''), flush=True)


if __name__ == '__main__':
    main()
