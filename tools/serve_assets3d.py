# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A tiny static server for a local copy of the Save Garage 3D assets (the folder with manifest.json, characters/ and
wardrobe/), for testing the 3D wardrobe and taking screenshots without savegarage.dev:

    python3 -I tools/serve_assets3d.py <folder> [--port 8907] [--manifest <file>] [--mount <name>=<folder>]...
        [--origin <page origin>]...

It listens on 127.0.0.1 only, serves files under <folder> and nothing else (no listing, no '..', no symlink out), with
the headers savegarage.dev sends for /assets3d/ (docs/hosting: long cache, CORS for the page's origin, GLBs not
compressed again). --manifest serves that file as manifest.json instead of the folder's own (a test manifest).
--mount thumbs=<folder> serves another folder as <name>/ (the garment pictures of tools/thumbs3d/render.mjs, say).
--origin: an origin allowed by CORS, as many times as needed; default any (it's this computer only).
Then set the app's "Save Garage 3D assets address" to http://127.0.0.1:<port>/ (Help, View in 3D).
No model file is part of Save Garage: they stay in <folder>.
"""
import argparse
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

TYPES = {'.glb': 'model/gltf-binary', '.json': 'application/json', '.png': 'image/png', '.webp': 'image/webp'}


def make_handler(root, manifest, origins, mounts=None):
    root = os.path.realpath(root)
    mounts = {k: os.path.realpath(v) for k, v in (mounts or {}).items()}

    class H(BaseHTTPRequestHandler):
        server_version = 'sg-assets3d'
        sys_version = ''

        def log_message(self, fmt, *args):
            if os.environ.get('SG_ASSETS3D_LOG'):
                sys.stderr.write('%s\n' % (fmt % args))

        def cors(self):
            o = self.headers.get('Origin')
            if not origins:
                self.send_header('Access-Control-Allow-Origin', '*')
            elif o in origins:
                self.send_header('Access-Control-Allow-Origin', o)
                self.send_header('Vary', 'Origin')

        def do_OPTIONS(self):
            self.send_response(204)
            self.cors()
            self.send_header('Access-Control-Allow-Methods', 'GET, HEAD')
            self.send_header('Access-Control-Max-Age', '86400')
            self.end_headers()

        def do_HEAD(self):
            self.do_GET(body=False)

        def do_GET(self, body=True):
            path = unquote(urlsplit(self.path).path)
            rel = path.lstrip('/')
            top, _, sub = rel.partition('/')
            base = mounts.get(top, root)
            f = manifest if rel == 'manifest.json' and manifest else os.path.realpath(os.path.join(base, sub if top in mounts else rel))
            ext = os.path.splitext(f)[1].lower()
            ok = ext in TYPES and '..' not in rel.split('/') and (f == manifest or f.startswith(base + os.sep)) and os.path.isfile(f)
            if not ok:
                self.send_response(404)
                self.cors()
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            data = open(f, 'rb').read()
            self.send_response(200)
            self.cors()
            self.send_header('Content-Type', TYPES[ext])
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'public, max-age=300' if ext == '.json' else 'public, max-age=31536000, immutable')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            if body:
                self.wfile.write(data)

    return H


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    a.add_argument('folder')
    a.add_argument('--port', type=int, default=8907)
    a.add_argument('--manifest')
    a.add_argument('--origin', action='append', default=[])
    a.add_argument('--mount', action='append', default=[])
    o = a.parse_args(argv)
    if not os.path.isdir(o.folder):
        a.error('no such folder: %s' % o.folder)
    srv = ThreadingHTTPServer(('127.0.0.1', o.port), make_handler(o.folder, o.manifest and os.path.realpath(o.manifest), set(o.origin),
                                                                     dict(m.split('=', 1) for m in o.mount)))
    print('serving %s on http://127.0.0.1:%d/' % (o.folder, srv.server_address[1]), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
