"""A fake local worker for the tests of engine/localworker.py: a threaded TCP server on 127.0.0.1 that speaks
garlic-local-v1 as GarlicTransfer's electron/local_worker.cjs and its tests (tests/local_worker.test.cjs) expect, on a
job port and a key port of its own (ephemeral ports, never 9022 or 9023)."""
import hashlib
import io
import json
import socket
import struct
import sys
import threading
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import localworker

HELLO = {'type': 'hello', 'protocol': 'garlic-local-v1', 'platform': 'ps5'}


def frame(msg):
    """A frame as the helper sends it: a 4-byte big-endian length, then JSON (bytes go as they are)."""
    data = msg if isinstance(msg, bytes) else json.dumps(msg).encode()
    return struct.pack('>I', len(data)) + data


def zip_of(entries, method=zipfile.ZIP_STORED):
    """A ZIP in memory holding {name: bytes}."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', method) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def entries_of(data):
    """{name: (bytes, compression)} of a ZIP in memory."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {i.filename: (zf.read(i), i.compress_type) for i in zf.infolist()}


def keys_for(request):
    """The 40 bytes the fake key port answers a request with."""
    return hashlib.sha512(request).digest()[:40]


def closed_port():
    """A port on 127.0.0.1 that nothing listens on."""
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Peer:
    """The helper's end of one connection."""

    def __init__(self, sock):
        self.sock, self.buf = sock, b''

    def read(self, n):
        while len(self.buf) < n:
            data = self.sock.recv(65536)
            if not data:
                raise EOFError('the client closed the connection')
            self.buf += data
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def message(self):
        return json.loads(self.read(struct.unpack('>I', self.read(4))[0]))

    def write(self, data):
        self.sock.sendall(data)

    def send(self, msg):
        self.write(frame(msg))

    def wait_for_close(self):
        """Say nothing more until the client hangs up."""
        try:
            while self.sock.recv(65536):
                pass
        except OSError:
            pass

    def begin(self, hello=HELLO):
        """Greet, and take the job: its frame."""
        self.send(hello)
        return self.message()

    def input(self, job):
        """Ask for the input: its bytes."""
        self.send({'type': 'file_request', 'job_id': job['id']})
        header = self.message()
        if header != {'type': 'file_data', 'job_id': job['id'], 'size': header.get('size')}:
            raise AssertionError('not a file_data frame for the job: %r' % header)
        return self.read(header['size'])

    def result(self, job, data):
        """Send a result archive, and take its result_ok."""
        self.write(frame({'type': 'result_start', 'job_id': job['id'], 'size': len(data)}) + data)
        answer = self.message()
        if answer != {'type': 'result_ok', 'job_id': job['id']}:
            raise AssertionError('not a result_ok for the job: %r' % answer)

    def status(self, job, status, **more):
        self.send(dict({'type': 'status', 'job_id': job['id'], 'status': status}, **more))


class Helper:
    """A fake local worker on 127.0.0.1. Each connection to its job port runs script(peer) in a thread of its own; its key
    port reads a 32-byte request and answers keys(peer, request), keys_for(request) by default (None sends nothing).
    What goes wrong in a script (a failed assertion) is kept and fails the test when it ends, as GarlicTransfer's test
    fixture does. `worker` is a localworker.LocalWorker for it, with short timeouts."""

    def __init__(self, test, script=None, keys=None):
        self.script, self.keys = script, keys
        self.errors, self.servers, self.threads, self.requests, self.jobs = [], [], [], [], 0
        self.stopped = threading.Event()
        self.job_port, self.key_port = self._listen(self._job), self._listen(self._key)
        self.worker = localworker.LocalWorker('127.0.0.1', self.key_port, self.job_port)
        self.worker.connect_timeout, self.worker.job_timeout = 2, 5
        test.addCleanup(self.finish, test)

    def _listen(self, handle):
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(16)
        s.settimeout(0.05)
        server = threading.Thread(target=self._serve, args=(s, handle), daemon=True)
        server.start()
        self.servers.append(server)
        return s.getsockname()[1]

    def _serve(self, s, handle):
        with s:
            while not self.stopped.is_set():
                try:
                    c, _ = s.accept()
                except socket.timeout:
                    continue
                c.settimeout(10)
                t = threading.Thread(target=self._run, args=(c, handle), daemon=True)
                t.start()
                self.threads.append(t)

    def _run(self, c, handle):
        try:
            with c:
                handle(Peer(c))
        except (EOFError, ConnectionError):         # the client hung up, as it does when it refuses something
            pass
        except BaseException as e:
            self.errors.append(e)

    def _job(self, peer):
        self.jobs += 1
        if self.script:
            self.script(peer)

    def _key(self, peer):
        request = peer.read(32)
        self.requests.append(request)
        answer = self.keys(peer, request) if self.keys else keys_for(request)
        if answer is not None:
            peer.write(answer)

    def finish(self, test):
        """Stop taking connections, wait for every script to end, and fail the test if one went wrong."""
        self.stopped.set()
        for t in self.servers:                      # first, so no connection comes in after the scripts are waited for
            t.join(10)
        for t in self.threads:
            t.join(10)
        test.assertEqual(self.errors, [])
