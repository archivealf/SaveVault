# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
#
# The folder layout and the way a version is committed follow VODKA (skuza-oss/vodka, GPL-3.0), read as documentation
# only: crates/larp-hle/src/modules/xgamesave.rs and xgamesave/layout.rs, crates/larp-core/src/config.rs, the launcher's
# config.rs and save_import.rs, and linux/README.md. No VODKA code is used or run. See docs/API.md, "VODKA saves".
"""VODKA saves on this computer. EXPERIMENTAL: NOT TESTED WITH VODKA BY PLAYERS YET.

VODKA runs the Xbox Series build of GTA VI on a PC and keeps the game's saves as plain files, in the same layout as
VIctory's XGameSave (platforms.py), with nothing of its own around them:

  <data>/7952987A/saves/<user>/<config>/<container>~<hash>/v<N>/{0, 1, ..., blobs, manifest}

  <data>       LARP_DATA_DIR; with the launcher its launcher-config.json's paths.dataDir (%APPDATA%\\app.skuza.vodka\\
               data by default, or a data folder beside the game or the launcher); vodka.exe alone: data beside it, else
               %LOCALAPPDATA%\\larp\\data. On Linux $XDG_DATA_HOME/vodka/data (~/.local/share/vodka/data), or
               LARP_LINUX_DATA / LARP_DATA_DIR.
  <user>       0009000000000001, the one player. <config>: the game's service configuration, as a folder name.
  <container>  SARC0000 ... SARC0015 (the Autosave), Player, SettingsProfileSettings; <hash> its 64-bit FNV-1a.
  v<N>         a version; the highest complete one is the container. blob i is the file "i" ("0" Save Game Data,
               the ASAV container version 2; "1" Save Game Header), "blobs" the u32 count of blobs (VODKA writes it
               before the manifest), "manifest" the u32-length-prefixed name, display name and blob names.

Save Garage reads that without changing anything, and writes a save back the way VODKA commits one: a new version
v<highest+1>.new beside the old one, every file flushed, then one rename to v<highest+1>. The old version stays; VODKA
removes it itself at its next start, once the new one reads. Nothing of the player's is ever deleted or changed in
place, and a copy of the version replaced goes into Save Garage's data folder first. A save is written only while
VODKA's game (vodka.exe) is closed: its save worker could pick the same version number at the same moment.

A write that this computer refuses (vodkawrite-162, sentinel_lyons, Windows: the save "didn't apply" and only running
Save Garage as administrator wrote it) ends as a VodkaError that says why, with the folder: vodka_write_denied (Windows
refused it: a folder only an administrator may write, such as one under Program Files, or Controlled Folder Access),
vodka_write_denied_linux, vodka_write_readonly (a read-only file or drive), vodka_write_locked (another program has a
file open), vodka_disk_full or vodka_write_failed. Whatever stops it, VODKA's own files stay as they were and the folder
made for the try is taken out again. A version is reported written only once it reads back, file for file, as the save
it should be and as the list shows it (supported, its own slot), so it can never be the next open's problem; one that
doesn't is taken out again, or made incomplete (VODKA and Save Garage both skip a version without its manifest), and
vodka_not_removed names it when even that fails. A save of VODKA's that doesn't read is vodka_unreadable (unreadable()),
with what is wrong with it, its version folder and the newest copy Save Garage kept of that slot.
"""
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import platforms as P
import xboxsave as X

TITLE = P.TITLE_ID
LAUNCHER_ID = 'app.skuza.vodka'                 # the launcher's Tauri identifier: %APPDATA%\app.skuza.vodka
RUNTIME_EXES = ('vodka.exe', 'larp.exe')        # the game runtime (the launcher, vodka-launcher.exe, writes no save)
VERSION_RE = re.compile(r'v([1-9][0-9]{0,17})')
FOLDER_RE = re.compile(r'(.+)~([0-9a-fA-F]{16})')
COUNT = 'blobs'
MANIFEST = 'manifest'
MAX_MANIFEST = 64 * 1024
MAX_CONFIG = 1024 * 1024
MAX_BLOBS = 64
BACKUPS_KEPT = 60
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class VodkaError(X.XboxSaveError):
    """code: for the page to translate (docs/API.md, "VODKA saves"); detail: more, in English; info: what the page shows
    with it (the folder written to, the version that doesn't read, the copy Save Garage kept), sent as error.vodka."""

    def __init__(self, code, detail='', info=None):
        super().__init__(code, detail)
        self.info = dict(info or {})


def system_name():
    return 'windows' if sys.platform.startswith('win') else 'linux' if sys.platform.startswith('linux') else 'other'


# ---------------------------------------------------------------- the folder
def _plain_dir(p):
    """A folder that is not a link or a junction (VODKA refuses linked records too)."""
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and not getattr(st, 'st_file_attributes', 0) & 0x400


def _plain_file(p):
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and not getattr(st, 'st_file_attributes', 0) & 0x400


def _child(d, name):
    """d/name, matched without case (Windows folders, and a copy on Linux, may differ in case only)."""
    p = Path(d) / name
    if p.exists():
        return p
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.name.lower() == name.lower():
                    return Path(e.path)
    except OSError:
        pass
    return p


def saves_dir(root):
    return _child(_child(root, TITLE), 'saves')


def launcher_config(path):
    """paths.dataDir and paths.gameDir of a VODKA launcher-config.json, or {}."""
    try:
        if os.path.getsize(path) > MAX_CONFIG:
            return {}
        raw = Path(path).read_bytes()
        cfg = json.loads(raw[3:] if raw.startswith(b'\xef\xbb\xbf') else raw)
    except (OSError, ValueError):
        return {}
    paths = cfg.get('paths') if isinstance(cfg, dict) else None
    if not isinstance(paths, dict):
        return {}
    return {k: paths[k] for k in ('dataDir', 'gameDir') if isinstance(paths.get(k), str) and paths[k].strip()}


def candidates(env=None, system=None):
    """Where VODKA may keep its data folder on this computer, in the order VODKA itself looks: [(path, how)]. Only
    folders that exist are VODKA's, and data_root() checks each."""
    env = os.environ if env is None else env
    system = system or system_name()
    get = lambda k: (env.get(k) or '').strip()
    out = []
    if system == 'windows':
        if get('LARP_DATA_DIR'):
            out.append((get('LARP_DATA_DIR'), 'env'))
        if get('APPDATA'):
            base = Path(get('APPDATA')) / LAUNCHER_ID
            cfg = launcher_config(base / 'launcher-config.json')
            if cfg.get('dataDir'):
                out.append((cfg['dataDir'], 'launcher'))
            if cfg.get('gameDir'):
                out.append((str(Path(cfg['gameDir']) / 'data'), 'launcher'))
            out.append((str(base / 'data'), 'launcher'))
        if get('LOCALAPPDATA'):
            out.append((str(Path(get('LOCALAPPDATA')) / 'larp' / 'data'), 'runtime'))
    elif system == 'linux':
        for k in ('LARP_LINUX_DATA', 'LARP_DATA_DIR'):
            if get(k).startswith('/'):
                out.append((get(k), 'env'))
        xdg = get('XDG_DATA_HOME')
        if xdg.startswith('/'):
            out.append((str(Path(xdg) / 'vodka' / 'data'), 'linux'))
        if get('HOME').startswith('/'):
            out.append((str(Path(get('HOME')) / '.local' / 'share' / 'vodka' / 'data'), 'linux'))
    seen, uniq = set(), []
    for p, how in out:
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen:
            seen.add(key)
            uniq.append((p, how))
    return uniq


def data_root(chosen):
    """The data folder (the one holding 7952987A) for a folder the player chose: the data folder itself, a folder with
    data in it (a portable VODKA), 7952987A, saves, or a folder inside saves. None when there is no VODKA save folder
    there."""
    try:
        chosen = Path(chosen).expanduser()
        if not chosen.is_absolute():
            return None
        chosen = Path(os.path.abspath(chosen))
    except (OSError, ValueError, RuntimeError):
        return None
    tries = [chosen, _child(chosen, 'data')]
    parts = [chosen] + list(chosen.parents)[:5]
    for p in parts:
        if p.name.lower() == TITLE.lower():
            tries.append(p.parent)
        if p.name.lower() == 'saves' and p.parent.name.lower() == TITLE.lower():
            tries.append(p.parent.parent)
    for root in tries:
        if _plain_dir(saves_dir(root)) and _plain_dir(_child(root, TITLE)):
            return root
    return None


def providers(root):
    """The folders that hold containers: saves/<user>/<config>/, each plain."""
    out = []
    s = saves_dir(root)
    try:
        users = sorted(os.scandir(s), key=lambda e: e.name)
    except OSError:
        return out
    for u in users:
        if not _plain_dir(u.path):
            continue
        try:
            for c in sorted(os.scandir(u.path), key=lambda e: e.name):
                if _plain_dir(c.path):
                    out.append(Path(c.path))
        except OSError:
            continue
    return out


def provider_rel(root, provider):
    return '/'.join(Path(provider).relative_to(saves_dir(root)).parts)


def provider_at(root, rel):
    """A provider folder of root from its relative name (user/config), checked: one of providers(root)."""
    for p in providers(root):
        if provider_rel(root, p) == rel:
            return p
    raise VodkaError('vodka_no_save', 'no folder %r in the saves' % (rel,))


# ---------------------------------------------------------------- versions, read only
def _versions(cdir):
    """{number: name} of every v<N> entry of a container folder (folders or not, as VODKA counts them), and whether
    the v<N>.new names are in use."""
    nums, staged = {}, set()
    with os.scandir(cdir) as it:
        for e in it:
            m = VERSION_RE.fullmatch(e.name)
            if m:
                nums[int(m.group(1))] = e.name
            elif e.name.endswith('.new') and VERSION_RE.fullmatch(e.name[:-4]):
                staged.add(int(e.name[1:-4]))
    return nums, staged


def _read_small(p, limit):
    if not _plain_file(p) or os.path.getsize(p) > limit:
        return None
    return Path(p).read_bytes()


def complete(vdir, folder_name):
    """A version folder's manifest as VODKA's complete_manifest takes it: {'name', 'display', 'blobs', 'sizes',
    'count'}, or None when the version is torn (no manifest, a count that disagrees, another container's name, a
    missing blob)."""
    if not _plain_dir(vdir):
        return None
    raw = _read_small(Path(vdir) / MANIFEST, MAX_MANIFEST)
    names = P.parse_manifest(raw) if raw is not None else None
    if not names:
        return None
    name, display, blobs = names[0], names[1], names[2:]
    if len(blobs) > MAX_BLOBS:
        return None
    count = None
    cp = Path(vdir) / COUNT
    if os.path.lexists(cp):
        count = _read_small(cp, 16)
        if count != len(blobs).to_bytes(4, 'little'):
            return None
    if P.container_folder(name).lower() != str(folder_name).lower():
        return None
    sizes = []
    for i in range(len(blobs)):
        f = Path(vdir) / str(i)
        if not _plain_file(f):
            return None
        sizes.append(os.path.getsize(f))
    return {'name': name, 'display': display, 'blobs': blobs, 'sizes': sizes, 'count': count is not None}


def current(cdir):
    """The container in cdir as VODKA reads it: the highest complete version. {'dir', 'number', 'highest', 'name',
    'display', 'blobs', 'sizes', 'count'}; None for no version at all; VodkaError when versions exist and none reads
    (VODKA refuses to write there too)."""
    nums, _ = _versions(cdir)
    if not nums:
        return None
    highest = max(nums)
    for n in sorted(nums, reverse=True):
        m = complete(Path(cdir) / nums[n], Path(cdir).name)
        if m:
            return dict(m, dir=Path(cdir) / nums[n], number=n, highest=highest)
    raise VodkaError('vodka_damaged', 'no complete version in %s' % Path(cdir).name)


def blob(version, name):
    """A blob of a version by its name, or None."""
    if name not in version['blobs']:
        return None
    p = version['dir'] / str(version['blobs'].index(name))
    if not _plain_file(p) or os.path.getsize(p) > X.MAX_FILE:
        raise VodkaError('vodka_too_big', name)
    return p.read_bytes()


def _legacy_story(name):
    """A story slot's folder in VODKA's older one-file-per-blob layout (before it converts it at the next start)."""
    return bool(P.STORY_RE.fullmatch(name))


def list_saves(root):
    """The story saves in a data folder, as the page lists them (docs/API.md): {'saves': [...], 'other': n,
    'legacy': [slots], 'damaged': [names]}. Read only: nothing is converted, pruned or removed."""
    saves, other, legacy, damaged = [], 0, [], []
    for prov in providers(root):
        rel = provider_rel(root, prov)
        try:
            entries = sorted(os.scandir(prov), key=lambda e: e.name)
        except OSError:
            continue
        for e in entries:
            m = FOLDER_RE.fullmatch(e.name)
            if not m:
                if _legacy_story(e.name) and _plain_dir(e.path):
                    legacy.append(e.name)
                continue
            if not _plain_dir(e.path):
                continue
            try:
                v = current(e.path)
            except VodkaError:
                damaged.append(P._unescape(m.group(1)) or e.name)
                continue
            except OSError:
                continue
            if v is None:
                continue
            if not P.STORY_RE.fullmatch(v['name']):
                other += 1
                continue
            row = {'slot': v['name'], 'provider': rel, 'folder': e.name, 'version': v['number'], 'display': v['display'],
                   'blobs': v['blobs'], 'supported': False, 'why': None, 'title': None, 'time': None, 'percent': None}
            try:
                data = blob(v, X.BLOB_DATA)
                if data is None:
                    raise VodkaError('platform_missing_blob', 'no Save Game Data')
                d = X.describe(X.parse_header(data), len(data))
                row.update(title=d['title'], time=d['time'], percent=d['percent'], size=len(data),
                           supported=d['supported'] and d['slot'] == v['name'] and d['platform'] == 'xbox',
                           why=d['why'] or (None if d['slot'] == v['name'] else 'platform_slot_mismatch'))
            except (X.XboxSaveError, OSError) as err:
                row['why'] = getattr(err, 'code', 'vodka_unreadable')
            saves.append(row)
    saves.sort(key=lambda r: (r['slot'], r['provider']))
    return {'saves': saves, 'other': other, 'legacy': sorted(set(legacy) - {s['slot'] for s in saves}), 'damaged': damaged}


def read_slot(root, rel, slot):
    """(asav, header, version) of a story slot: its Save Game Data, checked as platforms.read_version checks a slot
    folder (the manifest names it, the Save Game Header goes with it, the folder is the slot's)."""
    if not P.STORY_RE.fullmatch(slot or ''):
        raise VodkaError('platform_bad_slot', 'slot %r' % (slot,))
    cdir = provider_at(root, rel) / P.container_folder(slot)
    if not _plain_dir(cdir):
        raise VodkaError('vodka_no_save', slot)
    v = current(cdir)
    if v is None:
        raise VodkaError('vodka_no_save', slot)
    files = {MANIFEST: (v['dir'] / MANIFEST).read_bytes()}
    for i, name in enumerate(v['blobs']):
        if name in (X.BLOB_DATA, X.BLOB_HEADER):
            files[str(i)] = blob(v, name)
    asav, h = P.read_version(files, cdir.name)
    return asav, h, v


# ---------------------------------------------------------------- is the game running
def running(system=None, proc='/proc'):
    """True while VODKA's game runtime runs on this computer, False when it doesn't, None when that can't be told."""
    system = system or system_name()
    try:
        if system == 'windows':
            r = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, timeout=15, creationflags=NOWIN)
            if r.returncode != 0:
                return None
            names = {line.split('","', 1)[0].strip('"').lower() for line in r.stdout.decode('utf-8', 'replace').splitlines() if line}
            if not names:                            # no process listed at all: the check told nothing
                return None
            return any(n in names for n in RUNTIME_EXES)
        if system == 'linux':
            with os.scandir(proc) as it:
                pids = [d.path for d in it if d.name.isdigit()]
            if not pids:                             # no process seen at all (not /proc, or hidden): unknown
                return None
            for d in pids:
                try:
                    with open(os.path.join(d, 'cmdline'), 'rb') as fh:
                        args = fh.read(4096).split(b'\0')[:3]
                except OSError:
                    continue
                for a in args:                       # under Wine/Proton the exe is an argument, as a Windows or Linux path
                    base = a.decode('utf-8', 'replace').replace('\\', '/').rsplit('/', 1)[-1].lower()
                    if base in RUNTIME_EXES:
                        return True
            return False
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return None


# ---------------------------------------------------------------- writing
def _write_flushed(path, data):
    with open(path, 'xb') as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def _fsync_dir(d):
    if os.name != 'posix':
        return
    try:
        fd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


# why this computer refused a write in VODKA's folder (vodkawrite-162)
WIN_DENIED = 5                          # ERROR_ACCESS_DENIED: a folder only an administrator may write, Controlled Folder Access
WIN_IN_USE = {32, 33}                   # ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION: another program has the file open
WIN_FULL = {39, 112}                    # ERROR_HANDLE_DISK_FULL, ERROR_DISK_FULL
FULL_ERRNO = {errno.ENOSPC} | ({errno.EDQUOT} if hasattr(errno, 'EDQUOT') else set())
READ_ONLY_ATTR = 0x1                    # FILE_ATTRIBUTE_READONLY


def _read_only(p):
    """Whether p is a file Windows marks read-only, or (elsewhere) a file or folder of this user it may not write."""
    if not p:
        return False
    try:
        st = os.stat(p)
    except (OSError, ValueError, TypeError):
        return False
    attrs = getattr(st, 'st_file_attributes', None)
    if attrs is not None:               # a folder's own read-only mark is one Windows ignores for writing in it
        return bool(attrs & READ_ONLY_ATTR) and not stat.S_ISDIR(st.st_mode)
    if hasattr(os, 'getuid') and st.st_uid == os.getuid():
        return not st.st_mode & stat.S_IWUSR
    return False


def _program_files(path, env=None):
    """Whether path is under Program Files, where only an administrator may write."""
    env = os.environ if env is None else env
    p = os.path.normcase(os.path.abspath(str(path)))
    for k in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432'):
        base = (env.get(k) or '').strip()
        if base and (p + os.sep).startswith(os.path.normcase(os.path.abspath(base)).rstrip(os.sep) + os.sep):
            return True
    return False


def write_error(e, folder, left=None, system=None):
    """The VodkaError an OSError of a write in VODKA's folder is, saying why in words the page can say: the folder (and,
    for a refused write, whether it is under Program Files) in info."""
    system = system or system_name()
    win = getattr(e, 'winerror', None)
    info = {'path': str(folder)}
    if left:
        info['left'] = str(left)        # a v<N>.new folder that couldn't be taken out; VODKA skips it and removes it
    if e.errno in FULL_ERRNO or win in WIN_FULL:
        code = 'vodka_disk_full'
    elif win in WIN_IN_USE:
        code = 'vodka_write_locked'
    elif e.errno == errno.EROFS:
        code = 'vodka_write_readonly'
    elif isinstance(e, PermissionError) or e.errno in (errno.EACCES, errno.EPERM) or win == WIN_DENIED:
        near = [e.filename, getattr(e, 'filename2', None), folder]
        if not os.path.lexists(folder):
            near.append(Path(folder).parent)          # the slot's folder was being made: the folder it goes in
        if any(_read_only(p) for p in near):
            code = 'vodka_write_readonly'
        else:
            code = 'vodka_write_denied' if system == 'windows' else 'vodka_write_denied_linux'
            if system == 'windows' and _program_files(folder):
                info['programFiles'] = True
    else:
        code = 'vodka_write_failed'
    return VodkaError(code, '%r in %s' % (e, folder), info)


def _undo(tmp, cdir, made):
    """Take out what a write that stopped made: its v<N>.new folder, and the slot's folder when it was made for it.
    Returns the v<N>.new folder when it is still there (a folder this computer lets Save Garage make but not remove)."""
    shutil.rmtree(tmp, ignore_errors=True)            # only the folders made here, never one of VODKA's
    if made:
        try:
            cdir.rmdir()                              # empty again: the slot's folder made for this save
        except OSError:
            pass
    return tmp if os.path.lexists(tmp) else None


def _take_out(final, tmp, cdir, made):
    """A version written here that doesn't read back: renamed back to v<N>.new (one VODKA skips and removes) and removed,
    else made incomplete (its manifest taken out: VODKA and Save Garage both skip a version without one). False when
    neither could be done, and it stays as the newest version."""
    try:
        os.replace(final, tmp)
    except OSError:
        try:
            os.unlink(final / MANIFEST)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True
    _undo(tmp, cdir, made)
    return True


def backup(version, root, rel, dest_root, now=None):
    """A copy of a version folder in Save Garage's data folder (dest_root/<time>-<slot>/<container>/v<N>/), checked
    byte for byte, with info.json saying where it was. Returns its folder."""
    stamp = time.strftime('%Y%m%d-%H%M%S', time.gmtime(now or time.time()))
    d = Path(dest_root) / ('%s-%s-v%d' % (stamp, version['name'], version['number']))
    n = 1
    while d.exists():
        n += 1
        d = Path(dest_root) / ('%s-%s-v%d-%d' % (stamp, version['name'], version['number'], n))
    vd = d / version['dir'].parent.name / version['dir'].name
    vd.mkdir(parents=True)
    with os.scandir(version['dir']) as it:
        entries = list(it)
    for e in entries:
        if _plain_file(e.path):
            shutil.copyfile(e.path, vd / e.name)
            if (vd / e.name).read_bytes() != Path(e.path).read_bytes():
                raise VodkaError('vodka_backup_failed', e.name)
    (d / 'info.json').write_text(json.dumps({'root': str(root), 'provider': rel, 'slot': version['name'],
                                             'version': version['number'], 'from': str(version['dir']),
                                             'made': int(now or time.time())}), 'utf-8')
    kept = sorted((p for p in Path(dest_root).iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)
    for old in kept[BACKUPS_KEPT:]:                   # Save Garage's own copies only, never VODKA's folder
        shutil.rmtree(old, ignore_errors=True)
    return d


def latest_backup(backup_root, root, rel, slot):
    """The version folder of the newest copy Save Garage kept of this slot of this VODKA folder, or None."""
    try:
        kept = sorted((p for p in Path(backup_root).iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)
    except OSError:
        return None
    for d in kept:
        try:
            info = json.loads((d / 'info.json').read_text('utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(info, dict) or info.get('slot') != slot or info.get('provider') != rel or \
                os.path.normcase(str(info.get('root'))) != os.path.normcase(str(root)):
            continue
        vd = d / P.container_folder(slot) / ('v%s' % info.get('version'))
        if _plain_dir(vd):
            return vd
    return None


def unreadable(err, root, rel, slot, backup_root):
    """vodka_unreadable for a VODKA save that doesn't read (err: what read_slot or the decode said): info has why (that
    code, which the page says in words), the version folder, and the newest copy Save Garage kept of the slot."""
    info = {'why': getattr(err, 'code', None) or 'vodka_read_failed', 'path': str(root)}   # an OSError: its files don't read
    try:
        cdir = provider_at(root, rel) / P.container_folder(slot)
        info['folder'] = str(cdir)
        nums, _ = _versions(cdir)
        if nums:
            info['folder'] = str(cdir / nums[max(nums)])
    except (VodkaError, OSError):
        pass
    kept = latest_backup(backup_root, root, rel, slot)
    if kept is not None:
        info['backup'] = str(kept)
    return VodkaError('vodka_unreadable', '%s: %s' % (slot, err), info)


def _written_ok(root, rel, slot, cdir, number, final, asav, files):
    """Whether the version just written is the slot as the next open and the list will read it: the newest complete
    version, every file as written, the save itself, and a story save of this slot the list offers to open."""
    try:
        back = current(cdir)
        if back is None or back['number'] != number:
            return None
        for name, b in files:
            if not _plain_file(final / name) or (final / name).read_bytes() != b:
                return None
        got, gh, _ = read_slot(root, rel, slot)
        d = X.describe(gh, len(got))
        if got != bytes(asav) or not d['supported'] or d['slot'] != slot or d['platform'] != 'xbox':
            return None
        return got, gh
    except (X.XboxSaveError, OSError):
        return None


def write_slot(root, rel, slot, asav, backup_root, is_running=None, now=None):
    """Put a story save (an Xbox ASAV container) into VODKA's slot as a new version, as VODKA commits one. The other
    blobs of the slot (if any) and its display name stay as they are. Returns what the page shows (docs/API.md)."""
    if not P.STORY_RE.fullmatch(slot or ''):
        raise VodkaError('platform_bad_slot', 'slot %r' % (slot,))
    files = P.slot_files(asav)                        # checks: an Xbox container of this length, made into its blobs
    h = X.parse_header(asav)
    if h.slot != slot:
        raise VodkaError('platform_slot_mismatch', 'the save is %s, the slot %s' % (h.slot, slot))
    state = running() if is_running is None else is_running
    if state is not False:                            # running, or it can't be told (the check failed): never write
        raise VodkaError('vodka_running', 'close VODKA first' if state else 'cannot tell whether VODKA runs')
    prov = provider_at(root, rel)
    cdir = prov / P.container_folder(slot)
    old, existed = None, os.path.lexists(cdir)
    if existed:
        if not _plain_dir(cdir):
            raise VodkaError('vodka_damaged', 'the slot folder is not a plain folder')
        old = current(cdir)                           # VodkaError when it has versions and none reads
    if old is None and _plain_dir(prov / P.file_name(slot)):
        # the older layout, which VODKA converts at its next start: a new version beside it would hide that save
        raise VodkaError('vodka_legacy', slot)
    new = {X.BLOB_DATA: files['0'], X.BLOB_HEADER: files['1']}
    if old is not None:
        if X.BLOB_DATA not in old['blobs']:
            raise VodkaError('platform_bad_manifest', 'no Save Game Data blob')
        names, display = list(old['blobs']), old['display']
        if X.BLOB_HEADER not in names:
            names = sorted(names + [X.BLOB_HEADER])
        data = [new[n] if n in new else (old['dir'] / str(old['blobs'].index(n))).read_bytes() for n in names]
    else:
        names, display, data = [X.BLOB_DATA, X.BLOB_HEADER], slot, [files['0'], files['1']]
    made = not existed
    nums, staged = _versions(cdir) if existed else ({}, set())
    number = max(nums, default=0) + 1
    while number in nums or number in staged:
        number += 1
    tmp = cdir / ('v%d.new' % number)
    final = cdir / ('v%d' % number)
    written = [(str(i), b) for i, b in enumerate(data)] + [(COUNT, len(names).to_bytes(4, 'little')),
                                                          (MANIFEST, P.manifest(slot, display, names))]
    # 1. the folder for the new version, first: a folder this computer won't let Save Garage write in says so before
    # anything else is done (vodkawrite-162)
    try:
        if made:
            cdir.mkdir()
        tmp.mkdir()
    except OSError as e:
        raise write_error(e, cdir, _undo(tmp, cdir, made)) from e
    # 2. a copy of the version it replaces, in Save Garage's data folder
    try:
        saved = backup(old, root, rel, backup_root, now) if old is not None else None
    except BaseException:
        _undo(tmp, cdir, made)
        raise
    # 3. every file written and flushed, then one rename makes it the newest version
    try:
        for name, b in written:
            _write_flushed(tmp / name, b)
        _fsync_dir(tmp)
        os.replace(tmp, final)                        # a name no version has: never one of VODKA's folders replaced
        _fsync_dir(cdir)
    except OSError as e:
        raise write_error(e, cdir, _undo(tmp, cdir, made)) from e
    except BaseException:
        _undo(tmp, cdir, made)
        raise
    # 4. read back as the next open will read it: never reported written when it isn't
    ok = _written_ok(root, rel, slot, cdir, number, final, asav, written)
    if ok is None:                                    # never leave a version that isn't the save as the newest one
        if not _take_out(final, tmp, cdir, made):
            raise VodkaError('vodka_not_removed', 'v%d does not read back as written and could not be taken out' % number,
                             {'path': str(cdir), 'folder': str(final)})
        raise VodkaError('xbox_verify_failed', 'the new version does not read back as written')
    got, gh = ok
    return {'slot': slot, 'version': number, 'previous': old['number'] if old else None, 'provider': rel,
            'folder': cdir.name, 'backup': str(saved) if saved else None, 'title': gh.title, 'time': gh.time,
            'new': old is None, 'running': state, 'sha256': hashlib.sha256(got).hexdigest(), 'verified': True}


def default_provider(root, slot):
    """Where a save for slot goes: the folder that has that slot, else the one with the most story saves. None when
    there is no story save at all (the game's own folder names are taken from what VODKA made, never guessed)."""
    best, most = None, 0
    for prov in providers(root):
        if os.path.lexists(prov / P.container_folder(slot)):
            return provider_rel(root, prov)
        try:
            with os.scandir(prov) as it:
                n = sum(1 for e in it if FOLDER_RE.fullmatch(e.name) and P.STORY_RE.fullmatch(P._unescape(FOLDER_RE.fullmatch(e.name).group(1)) or ''))
        except OSError:
            n = 0
        if n > most:
            best, most = provider_rel(root, prov), n
    return best
