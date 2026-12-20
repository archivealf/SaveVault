# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""3D models kept on this computer (GitHub #606; GET /assets3d-local/<file>). Off unless config.json says
"models3d": {"cache": true}. READ ONLY as far as saves go: nothing here reads or writes a save.

With it on, and only while this build holds a valid grant for savegarage.dev's models (engine/assetgrant.py,
models3d.index), the page reads the models through this server instead of savegarage.dev. Each file is fetched under
the grant the first time the page asks for it (the one request the page would have made itself, never a bulk
download) and kept in the data folder (DATA/assets3d-cache). After that it is served from disk: it opens faster, and
again without the network. The .json lists (manifest, wardrobe) are fetched again after a week, so new models show up.

Without a grant (a build from source, or the ask failed) nothing is served, and the page reads savegarage.dev as it
does without the cache: the cache never changes who can get the models. Nothing is uploaded or shared.
"""
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

PREFIX = '/assets3d-local/'
TIMEOUT = 120
REFRESH_LISTS = 7 * 86400          # the .json lists are fetched again after a week
MAX_BYTES = 128 * 1024 * 1024      # one models file is never this big: a size cap so a bad answer can't fill the disk
TYPES = {'.glb': 'model/gltf-binary', '.json': 'application/json', '.webp': 'image/webp', '.png': 'image/png',
         '.jpg': 'image/jpeg', '.bin': 'application/octet-stream', '.ktx2': 'image/ktx2'}
# a path under the assets: plain names in at most 10 folders, no '..', no hidden files, a known file type
SAFE = re.compile(r'^(?:[A-Za-z0-9_][A-Za-z0-9._~-]{0,120}/){0,10}[A-Za-z0-9_][A-Za-z0-9._~-]{0,160}$')
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
_LOCKS, _LOCKS_LOCK = {}, threading.Lock()


def enabled(cfg):
    """Whether config.json turns the cache on ("models3d": {"cache": true}); off by default."""
    m = cfg.get('models3d') if isinstance(cfg, dict) else None
    return isinstance(m, dict) and m.get('cache') is True


def safe_rel(rel):
    """The cache-relative path if it is one this cache serves, else None."""
    if not isinstance(rel, str) or not SAFE.match(rel) or '..' in rel.split('/'):
        return None
    return rel if Path(rel).suffix.lower() in TYPES else None


def _lock(rel):
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(rel, threading.Lock())


def _curl():
    if os.name == 'nt':
        return os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
    return shutil.which('curl') or 'curl'


def fetch(url, dest, curl=None):
    """Download url into dest (through a .part file). True when a whole file came back with HTTP 200."""
    import garlic
    curl = curl or _curl()
    part = dest.with_name(dest.name + '.part')
    # The asset fetch is always https://savegarage.dev/..., so pin the scheme for both the request and any redirect:
    # a 3xx that tried to bounce the download to http, or to localhost or a LAN or cloud-metadata address, is refused.
    cmd = [curl, '-q', '-sS', '-f', '-L', '--max-redirs', '2', '--proto', '=https', '--proto-redir', '=https',
           '-m', str(TIMEOUT), '--connect-timeout', '15', '--max-filesize', str(MAX_BYTES)] \
        + garlic.revoke_args(curl) + ['-o', str(part), url]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT + 10, creationflags=NOWIN, env=garlic.curl_env())
    except (subprocess.SubprocessError, OSError):
        r = None
    if r is None or r.returncode != 0 or not part.is_file() or part.stat().st_size == 0:
        part.unlink(missing_ok=True)
        return False
    os.replace(part, dest)
    return True


def get(root, rel, upstream, fetcher=None):
    """(bytes, content type) of an assets file, from the cache or fetched into it from upstream (the address under
    the current grant); None when it can't be had."""
    fetcher = fetcher or fetch
    rel = safe_rel(rel)
    if rel is None:
        return None
    root = Path(root)
    dest = (root / rel).resolve()
    if root.resolve() not in dest.parents:
        return None
    with _lock(rel):
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not fetcher(upstream + rel, dest):
                return None
        elif dest.suffix.lower() == '.json' and time.time() - dest.stat().st_mtime > REFRESH_LISTS:
            fetcher(upstream + rel, dest)            # the lists may grow: try a fresh copy, keep the old one if not
    try:
        return dest.read_bytes(), TYPES[dest.suffix.lower()]
    except OSError:
        return None
