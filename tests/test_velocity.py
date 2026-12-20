# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Offline tests for engine/velocity.py (the PRIVATE TEST Velocity crypt path) against a MOCK Velocity server.
Nothing here touches the real api.vty.dev. The mock implements /v1/jobs, /v1/artifacts, /v1/jobs/{id}/result and the
save-tree / save-image outputs, and drives the decrypt and encrypt state machine (holding -> queued -> completed, a
failed worker, and a 429)."""
import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import velocity


def _save_tree_zip():
    """A save-tree zip the way the spec describes it: one top folder with the save file, sce_sys, PS5IMAGE, chives.json."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('SAVEDATASARC0000/SARC0000', b'JSAV' + b'\0' * 2000)
        zf.writestr('SAVEDATASARC0000/sce_sys/param.sfo', b'\0' * 1024)
        zf.writestr('SAVEDATASARC0000/sce_sys/keystone', b'\0' * 96)
        zf.writestr('SAVEDATASARC0000/PS5IMAGE', b'\0' * 64)
        zf.writestr('SAVEDATASARC0000/chives.json', json.dumps({'original_image_size_bytes': 65536}).encode())
    return buf.getvalue()


class MockVelocity:
    """A minimal Velocity API. Records every request so the tests can assert the flow."""

    def __init__(self):
        self.jobs = {}                      # job_id -> {token, op, options, state, polls, attached, artifact, fail}
        self.calls = []                     # (method, path, had_bearer, headers, bodyinfo)
        self.submit_headers = []            # Authorization seen on POST /v1/jobs
        self.artifact_uploads = []          # {job, name, bearer, sha, body}
        self._n = 0
        self.force_429_on = set()           # paths that should answer 429 once
        self.n_submits = 0

    def new_job(self, op, options):
        self._n += 1
        jid = 'api-%d' % self._n
        tok = 'tok-%d-%s' % (self._n, os.urandom(4).hex())
        self.jobs[jid] = {'token': tok, 'op': op, 'options': options, 'state': 'holding',
                          'polls': 0, 'attached': False, 'artifact': None,
                          'fail': op == 'decrypt' and options and options.get('_fail')}
        return jid, tok


class Handler(BaseHTTPRequestHandler):
    mock = None                             # set per server

    def log_message(self, *a):
        pass

    def _send(self, status, obj=None, raw=None):
        self.send_response(status)
        if raw is not None:
            self.send_header('Content-Type', 'application/octet-stream')
            self.end_headers()
            self.wfile.write(raw)
            return
        body = json.dumps(obj or {}).encode('utf-8')
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(body)

    def _bearer(self):
        h = self.headers.get('Authorization', '')
        return h[7:] if h.startswith('Bearer ') else None

    def do_POST(self):
        m = self.mock
        if self.path == '/v1/jobs':
            length = int(self.headers.get('Content-Length', 0))
            payload = json.loads(self.rfile.read(length) or b'{}')
            m.submit_headers.append(self.headers.get('Authorization'))
            m.n_submits += 1
            op = payload.get('operation')
            options = dict(payload.get('options') or {})
            if m.pending_fail.get(op):
                options['_fail'] = m.pending_fail[op]
            jid, tok = m.new_job(op, options)
            return self._send(200, {'job_id': jid, 'state': 'holding', 'read_token': tok})

        if self.path == '/v1/artifacts':
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length)
            bearer = self._bearer()
            job = self.headers.get('X-Velocity-Job')
            name = self.headers.get('X-Velocity-Name')
            sha = self.headers.get('X-Velocity-Sha256')
            m.artifact_uploads.append({'job': job, 'name': name, 'bearer': bearer, 'sha': sha, 'body': body})
            j = m.jobs.get(job)
            if j is None or bearer != j['token']:
                return self._send(401, {'error': {'message': 'bad job token'}})
            if sha and sha != hashlib.sha256(body).hexdigest():
                return self._send(400, {'error': {'message': 'sha mismatch'}})
            j['attached'] = True
            j['artifact'] = body
            j['state'] = 'queued'
            return self._send(200, {'artifact_id': 'art-1', 'size': len(body),
                                    'sha256': hashlib.sha256(body).hexdigest()})
        return self._send(404, {'error': {'message': 'no'}})

    def do_GET(self):
        m = self.mock
        parts = self.path.strip('/').split('/')
        # /v1/jobs/{id}/result  or  /v1/jobs/{id}/outputs/{name}
        if len(parts) >= 4 and parts[0] == 'v1' and parts[1] == 'jobs':
            jid = parts[2]
            j = m.jobs.get(jid)
            bearer = self._bearer()
            if j is None or bearer != j['token']:
                return self._send(401, {'error': {'message': 'bad job token'}})
            if parts[3] == 'result':
                if self.path in m.force_429_on:
                    m.force_429_on.discard(self.path)
                    return self._send(429, {'error': {'message': 'rate limited'}})
                j['polls'] += 1
                if j['fail']:
                    j['state'] = 'failed'
                    return self._send(200, {'job_id': jid, 'state': 'failed',
                                            'result': {'error': 'worker could not decrypt this image'}})
                # holding -> queued (on attach) -> claimed -> completed
                if j['state'] == 'queued' and j['polls'] >= 1:
                    j['state'] = 'claimed'
                elif j['state'] == 'claimed':
                    j['state'] = 'completed'
                return self._send(200, {'job_id': jid, 'state': j['state'], 'result':
                                        ({'ok': True} if j['state'] == 'completed' else None)})
            if parts[3] == 'outputs':
                out = parts[4]
                if out == 'save-tree':
                    return self._send(200, raw=_save_tree_zip())
                if out == 'save-image':
                    return self._send(200, raw=b'PS5I' + b'\0' * 0x2000)
        return self._send(404, {'error': {'message': 'no'}})


def start_mock():
    mock = MockVelocity()
    mock.pending_fail = {}
    Handler.mock = mock
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    url = 'http://127.0.0.1:%d' % srv.server_address[1]
    return mock, srv, url


class VelocityRoundTrip(unittest.TestCase):
    def setUp(self):
        self.mock, self.srv, self.url = start_mock()
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.vc = velocity.VelocityCrypt(base_url=self.url, poll_every=0.001, poll_timeout=10)

    def _image(self):
        p = os.path.join(self.tmp, 'sdimg_SAVEDATASARC0000')
        with open(p, 'wb') as f:
            f.write(b'ENC' + os.urandom(4096))
        return p

    def test_submit_carries_no_bearer(self):
        self.vc.decrypt(self._image(), os.path.join(self.tmp, 'dec'))
        self.assertEqual(self.mock.submit_headers, [None], 'the job submit must carry no Authorization header')

    def test_artifact_upload_carries_token_job_and_name(self):
        self.vc.decrypt(self._image(), os.path.join(self.tmp, 'dec'))
        up = self.mock.artifact_uploads[0]
        job = self.mock.jobs[up['job']]
        self.assertEqual(up['bearer'], job['token'])            # the one-time read token
        self.assertEqual(up['job'], 'api-1')                    # X-Velocity-Job
        self.assertTrue(up['name'] and ' ' not in up['name'])   # X-Velocity-Name, sanitised
        self.assertEqual(up['sha'], hashlib.sha256(up['body']).hexdigest())   # X-Velocity-Sha256

    def test_decrypt_returns_the_extracted_top_folder(self):
        top = self.vc.decrypt(self._image(), os.path.join(self.tmp, 'dec'))
        self.assertTrue(os.path.isdir(top))
        self.assertTrue(os.path.isfile(os.path.join(top, 'SARC0000')))
        self.assertTrue(os.path.isfile(os.path.join(top, 'sce_sys', 'param.sfo')))
        self.assertTrue(os.path.isfile(os.path.join(top, 'PS5IMAGE')))        # kept for encrypt
        self.assertTrue(os.path.isfile(os.path.join(top, 'chives.json')))     # kept for encrypt

    def _workspace_zip(self):
        """A deflated workspace zip, as app.encrypt_slot builds it, with the files the spec lists."""
        z = os.path.join(self.tmp, 'workspace.zip')
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.writestr('SAVEDATASARC0000/SARC0000', b'JSAV' + b'\0' * 3000)
            zf.writestr('SAVEDATASARC0000/sce_sys/param.sfo', b'\0' * 1024)
            zf.writestr('SAVEDATASARC0000/PS5IMAGE', b'\0' * 64)
            zf.writestr('SAVEDATASARC0000/chives.json', b'{}')
        return z

    def test_encrypt_zip_is_stored_and_has_the_files(self):
        out = os.path.join(self.tmp, 'out.img')
        self.vc.encrypt(self._workspace_zip(), '0123456789abcdef', out)
        enc_job = [j for j in self.mock.jobs.values() if j['op'] == 'encrypt'][0]
        with zipfile.ZipFile(io.BytesIO(enc_job['artifact'])) as zf:
            names = zf.namelist()
            for info in zf.infolist():
                self.assertEqual(info.compress_type, zipfile.ZIP_STORED,
                                 '%s must be STORED (method 0), not deflated' % info.filename)
        self.assertIn('SAVEDATASARC0000/sce_sys/param.sfo', names)
        self.assertIn('SAVEDATASARC0000/PS5IMAGE', names)
        self.assertIn('SAVEDATASARC0000/chives.json', names)
        self.assertTrue(os.path.getsize(out) >= 0x1000)

    def test_account_id_is_passed_on_encrypt(self):
        self.vc.encrypt(self._workspace_zip(), 'ABCDEF0123456789', os.path.join(self.tmp, 'o.img'))
        enc_job = [j for j in self.mock.jobs.values() if j['op'] == 'encrypt'][0]
        self.assertEqual(enc_job['options'].get('account_id'), 'abcdef0123456789')

    def test_bad_account_id_is_rejected_before_any_request(self):
        with self.assertRaises(velocity.VelocityBadRequest):
            self.vc.encrypt(self._workspace_zip(), 'nothex', os.path.join(self.tmp, 'o.img'))
        self.assertEqual(self.mock.n_submits, 0)                # nothing was sent

    def test_read_token_is_not_reused_across_jobs(self):
        self.vc.decrypt(self._image(), os.path.join(self.tmp, 'dec'))
        self.vc.encrypt(self._workspace_zip(), '0123456789abcdef', os.path.join(self.tmp, 'o.img'))
        tokens = [j['token'] for j in self.mock.jobs.values()]
        self.assertEqual(len(tokens), len(set(tokens)), 'each job gets its own one-time read token')
        # every artifact upload used the token of the job named in its X-Velocity-Job header
        for up in self.mock.artifact_uploads:
            self.assertEqual(up['bearer'], self.mock.jobs[up['job']]['token'])

    def test_failed_worker_raises_a_clear_error(self):
        self.mock.pending_fail['decrypt'] = True
        with self.assertRaises(velocity.VelocityJobFailed) as cm:
            self.vc.decrypt(self._image(), os.path.join(self.tmp, 'dec'))
        self.assertIn('could not decrypt', str(cm.exception))

    def test_rate_limit_raises_velocity_rate_limited(self):
        # make the first result poll of job api-1 answer 429
        self.mock.force_429_on.add('/v1/jobs/api-1/result')
        with self.assertRaises(velocity.VelocityRateLimited):
            self.vc.decrypt(self._image(), os.path.join(self.tmp, 'dec'))

    def test_cancel_stops_the_job(self):
        ev = threading.Event()
        ev.set()
        with self.assertRaises(velocity.VelocityError):
            self.vc.decrypt(self._image(), os.path.join(self.tmp, 'dec'), stop=ev)


if __name__ == '__main__':
    unittest.main()
