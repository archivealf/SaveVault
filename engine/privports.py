# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Ports below 1024 on an older Mac, and the files a run with sudo leaves behind (oldmacports-161, GitHub #374).

The PS5's Data Transfer needs TCP 1004 and 1005 and UDP 1006 on this computer, for pairing and for the send-back.
macOS before 10.14 (Mojave) lets only root bind a port below 1024; from 10.14 on, any user can (Linux keeps them for
root unless net.ipv4.ip_unprivileged_port_start says otherwise, which the Linux card's steps cover). #374 (macOS
10.12.6, 1.60.1): the send-back ended with send_permission, "[Errno 13] Permission denied" on TCP 1004, and only a
start with sudo got the save across. That start left config.json owned by root, and sign-in broke on the next normal
start (1.60.1 explains that; it can't undo it, as a normal user can't change a file root owns).

- old_mac_ports(): this is such a Mac, and Save Garage doesn't run as root: the page's card says why and what to do
  (state.oldMacPorts).
- sudo_owner() and give_back(): Save Garage started with sudo, as root, by a user (SUDO_UID and SUDO_GID): what it made
  in its data folder is given back to that user, so a normal start later can read and write it all again. Only paths
  inside the data folder, only what root owns (never another user's file), and never through a symbolic link: each
  entry is looked at with lstat, a link is left as it is and never followed, and chown itself doesn't follow one.
  A file with hard links is given back only when all its names are inside the data folder: a hard link put there
  to a file of root's elsewhere (a system file) is that file, and stays root's.
"""
import os
import platform
import stat
import sys

# the first macOS that lets any user bind a port below 1024 (Mojave)
FREE_PORTS_FROM = (10, 14)


def mac_version(mac_ver=None):
    """This Mac's macOS version as a tuple of ints, (10, 12, 6), or None when it isn't known (not a Mac, or an answer
    that isn't a version). mac_ver: platform.mac_ver's stand-in, for the tests."""
    try:
        text = (mac_ver or platform.mac_ver)()[0]
    except Exception:
        return None
    parts = []
    for p in str(text or '').strip().split('.'):
        if not p.isdigit():
            return None
        parts.append(int(p))
    return tuple(parts) if parts else None


def old_mac_ports(sys_platform=None, mac_ver=None, geteuid=None):
    """Whether this computer is a Mac whose macOS is older than 10.14, where only root may bind the PS5's ports
    (1004 to 1006), and Save Garage doesn't run as root. False on any other system, and when the version isn't known."""
    if (sys_platform or sys.platform) != 'darwin':
        return False
    version = mac_version(mac_ver)
    if version is None or version >= FREE_PORTS_FROM:
        return False
    try:
        return (geteuid or os.geteuid)() != 0
    except (AttributeError, OSError):
        return True


def sudo_owner(environ=None, geteuid=None, sys_platform=None):
    """(uid, gid) of the user who started Save Garage with sudo, when it runs as root on macOS or Linux and sudo said
    who that was (SUDO_UID, SUDO_GID); else None. None too when SUDO_UID is missing, not a number, or 0 (root itself).
    A SUDO_GID of 0 or missing leaves the group as it is (-1)."""
    plat = sys_platform or sys.platform
    if plat != 'darwin' and not plat.startswith('linux'):
        return None
    try:
        if (geteuid or os.geteuid)() != 0:
            return None
    except (AttributeError, OSError):
        return None
    env = os.environ if environ is None else environ
    try:
        uid = int(str(env.get('SUDO_UID', '')).strip())
    except ValueError:
        return None
    if uid <= 0:
        return None
    try:
        gid = int(str(env.get('SUDO_GID', '')).strip())
    except ValueError:
        gid = -1
    return uid, gid if gid > 0 else -1


def _inside(data, path):
    """Whether path is the data folder or inside it, reached without a symbolic link on the way (each folder between
    them is looked at with lstat)."""
    try:
        if os.path.commonpath([data, path]) != data:
            return False
    except ValueError:
        return False
    rel = os.path.relpath(path, data)
    cur = data
    for part in ([] if rel == '.' else rel.split(os.sep)[:-1]):
        if part in ('', '.', '..'):
            return False
        cur = os.path.join(cur, part)
        try:
            if not stat.S_ISDIR(os.lstat(cur).st_mode):
                return False
        except OSError:
            return False
    return True


def give_back(data, paths=None, owner=None, recurse=True, chown=None):
    """Give what root owns in the data folder back to the user who started Save Garage with sudo (sudo_owner(), or
    owner). paths: those paths only (each inside data), else the data folder itself; recurse: their contents too.
    Returns how many entries changed owner. Does nothing (0) when Save Garage doesn't run with sudo, and when the data
    folder is itself a symbolic link. chown: os.chown's stand-in, for the tests."""
    owner = owner if owner is not None else sudo_owner()
    if not owner:
        return 0
    uid, gid = owner
    chown = chown or os.chown
    data = os.path.abspath(str(data))
    try:
        if stat.S_ISLNK(os.lstat(data).st_mode):
            return 0
    except OSError:
        return 0
    changed = [0]
    names = {}

    def names_inside(st):
        """How many names the data folder has for this file (its hard links there), counted once per call."""
        if not names:
            names[None] = 0
            for folder, dirs, files in os.walk(data, followlinks=False):
                for name in files:
                    try:
                        s = os.lstat(os.path.join(folder, name))
                    except OSError:
                        continue
                    if stat.S_ISREG(s.st_mode) and s.st_nlink > 1:
                        names[s.st_dev, s.st_ino] = names.get((s.st_dev, s.st_ino), 0) + 1
        return names.get((st.st_dev, st.st_ino), 0)

    def fix(path):
        try:
            st = os.lstat(path)
        except OSError:
            return None
        if stat.S_ISLNK(st.st_mode):            # a link is never followed nor changed
            return None
        # a hard link to a file outside the data folder (root's /etc/sudoers, put there before this run) is that file:
        # it is given back only when every name it has is in the data folder (Save Garage's own links, mmhq, removedsaves)
        if not stat.S_ISDIR(st.st_mode) and st.st_nlink > 1 and names_inside(st) < st.st_nlink:
            return st
        if st.st_uid == 0:                      # what root made; another user's file stays theirs
            try:
                chown(path, uid, gid, follow_symlinks=False)
                changed[0] += 1
            except (OSError, NotImplementedError):
                pass
        return st

    for target in (paths if paths is not None else [data]):
        target = os.path.abspath(str(target))
        if not _inside(data, target):
            continue
        st = fix(target)
        if st is None or not recurse or not stat.S_ISDIR(st.st_mode):
            continue
        for folder, dirs, files in os.walk(target, followlinks=False):
            if not _inside(data, folder):
                dirs[:] = []
                continue
            for name in dirs + files:
                fix(os.path.join(folder, name))
    return changed[0]
