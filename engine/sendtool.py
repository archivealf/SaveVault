# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save Garage's own send tool left running after its send-back ended (portleft-160).

Discord, Windows, 1.59.5: a send-back stayed "running" after the PS5 had taken the save and restarted, Save Garage was
restarted, and the next send-back ended with port_in_use ("another program is using the PS5 connection"). The send tool
(vendor/poc/dt_source.py, which app.job_upload starts as `<program> [main.py] --mod poc.dt_source`, with Save Garage's
data folder as its working folder) holds TCP 1004 and 1005 and UDP 1006 while it runs. Started without a window on
Windows, it outlived an engine that was closed or ended from outside, and kept those ports.

This module finds such a tool and ends it, only when it is provably Save Garage's own and left over:
- it is a process that holds one of the send-back's ports (psutil.net_connections), or the one this data folder's
  record (RECORD, written when the tool starts) names;
- its command line is `--mod poc.dt_source`, its program is this engine's own program (and, from source, its main.py
  this engine's), and its working folder is this data folder (or, when that can't be read, it is the recorded process,
  same PID and same start time);
- nothing alive started it but this engine: its parent is gone, or isn't a Save Garage engine at all (an orphan adopted
  by the system), or is this engine (a tool of an earlier job that didn't end). A tool a second running copy of Save
  Garage started is that copy's send, and is never touched.
It is ended by its PID through psutil, which checks the process's start time first, so a PID Windows gave to another
program since can't be hit. Nothing is ever ended by name. Without psutil (or where the system won't say), nothing is
found and nothing is ended."""
import json
import os
import socket
import time

MOD = 'poc.dt_source'
RECORD = 'send-tool.json'
END_WAIT = 5.0


def _psutil():
    try:
        import psutil
        return psutil
    except Exception:                           # a build without it: nothing is found, nothing is ended
        return None


def _same(a, b):
    try:
        return os.path.normcase(os.path.realpath(str(a))) == os.path.normcase(os.path.realpath(str(b)))
    except (OSError, ValueError, TypeError):
        return False


def is_tool_cmd(cmd):
    """Whether a command line (a list) runs the send tool: `--mod poc.dt_source` in it."""
    cmd = list(cmd or [])
    return any(a == '--mod' and cmd[i + 1:i + 2] == [MOD] for i, a in enumerate(cmd))


class Owner:
    """What makes a send tool this engine's: its programs (this engine's executable, its launcher's), main.py from
    source (None packaged), the data folder (the tool's working folder) and this engine's PID."""

    def __init__(self, programs, script, data, engine=None):
        self.programs = [p for p in programs if p]
        self.script = script
        self.data = data
        self.engine = os.getpid() if engine is None else engine

    def program(self, exe):
        return bool(exe) and any(_same(exe, p) for p in self.programs)


def remember(data, proc):
    """Note the send tool just started (a Popen) in the data folder, so a later start can find it if it is left over."""
    pid = getattr(proc, 'pid', None)
    if not isinstance(pid, int) or pid <= 0:
        return
    rec = {'pid': pid}
    ps = _psutil()
    if ps is not None:
        try:
            rec['created'] = ps.Process(pid).create_time()
        except Exception:
            pass
    try:
        (data / RECORD).write_text(json.dumps(rec), 'utf-8')
    except OSError:
        pass


def recorded(data):
    try:
        rec = json.loads((data / RECORD).read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and isinstance(rec.get('pid'), int) else None


def forget(data, pid=None):
    """Drop the record (when pid is given, only if it names that process)."""
    rec = recorded(data)
    if rec is None or (pid is not None and rec['pid'] != pid):
        return
    try:
        (data / RECORD).unlink()
    except OSError:
        pass


def holders(ports):
    """The PIDs that hold the send-back's ports: {'tcp': [command, data], 'udp': [discovery]}. Empty where the
    system won't say (a Mac without root, a build without psutil)."""
    ps = _psutil()
    if ps is None:
        return set()
    try:
        conns = ps.net_connections(kind='inet')
    except Exception:
        return set()
    tcp, udp = set(ports.get('tcp') or ()), set(ports.get('udp') or ())
    out = set()
    for c in conns:
        port = getattr(c.laddr, 'port', None) if c.laddr else None
        if not c.pid or port is None:
            continue
        stream = c.type == socket.SOCK_STREAM
        if (stream and port in tcp and c.status == ps.CONN_LISTEN) or (not stream and port in udp):
            out.add(c.pid)
    return out


def _script_of(cmd):
    i = list(cmd).index('--mod')
    return cmd[i - 1] if i >= 1 else None


def ours(proc, owner, record=None):
    """Whether psutil Process proc is this engine's send tool for this data folder (see the module's notes)."""
    try:
        cmd = proc.cmdline()
        if not is_tool_cmd(cmd) or not owner.program(proc.exe()):
            return False
        if owner.script is not None:
            script = _script_of(cmd)
            if not script:
                return False
            if not os.path.isabs(script):
                script = os.path.join(proc.cwd(), script)
            if not _same(script, owner.script):
                return False
        try:
            return _same(proc.cwd(), owner.data)
        except Exception as e:                  # the working folder can't be read: only the recorded process then
            if type(e).__name__ != 'AccessDenied':
                raise
            return bool(record) and record.get('pid') == proc.pid and record.get('created') is not None \
                and abs(proc.create_time() - record['created']) < 0.01
    except Exception:
        return False


def _gone(e):
    """Whether a psutil error says the process is gone (not: the system won't say)."""
    return type(e).__name__ in ('NoSuchProcess', 'ZombieProcess')


def _engine(proc, owner):
    """Whether proc may be a Save Garage engine: not a send tool, and this program (its executable, or its command
    line's program or main.py where the executable can't be read). review2-160: a process that can't be checked counts
    as one, and so does this program running main.py by another path (`.venv/bin/python engine/main.py` from another
    folder, a short Windows path): before, such a running copy's send tool was taken for an orphan and ended."""
    try:
        cmd = list(proc.cmdline())
    except Exception as e:
        return not _gone(e)
    if is_tool_cmd(cmd):
        return False
    try:
        exe = proc.exe()
    except Exception as e:
        if _gone(e):
            return False
        exe = None
    if exe and owner.program(exe):
        return True
    if not exe and (not cmd or owner.program(cmd[0])):
        return True
    name = os.path.basename(str(owner.script)) if owner.script is not None else None
    return bool(name) and any(os.path.basename(a) == name for a in cmd[1:] if a.endswith('.py'))


UNKNOWN = object()      # what started a tool, when the system won't say (review2-160): never taken for gone


def _top(proc):
    """The outermost send-tool process of proc's chain (a venv launcher above the Python that listens), and what
    started it (None when gone, UNKNOWN when the system won't say)."""
    top, parent = proc, None
    for _ in range(8):
        try:
            parent = top.parent()
        except Exception as e:
            return top, (None if _gone(e) else UNKNOWN)
        if parent is None:
            return top, None
        try:
            if not is_tool_cmd(parent.cmdline()):
                return top, parent
        except Exception:
            return top, parent
        top = parent
    return top, UNKNOWN


def left_over(proc, owner, current=()):
    """Whether this send tool of ours is left over: not the current job's (current: its PIDs), and nothing alive
    started it but this engine. A tool another running copy of Save Garage started is never left over."""
    top, parent = _top(proc)
    if proc.pid in current or top.pid in current:
        return False
    if parent is None:
        return True
    if parent is UNKNOWN:
        return False
    if parent.pid == owner.engine:
        return True                             # this engine's, from a job that ended without ending it
    return not _engine(parent, owner)           # an orphan the system adopted (init, a subreaper), not another copy's


def leftovers(owner, ports, current=()):
    """This engine's send tools that are left over, outermost first, each once: [psutil.Process]."""
    ps = _psutil()
    if ps is None:
        return []
    record = recorded(owner.data)
    pids = set(holders(ports))
    if record:
        pids.add(record['pid'])
    found, seen = [], set()
    for pid in sorted(pids):
        if pid == owner.engine:
            continue
        try:
            proc = ps.Process(pid)
        except Exception:
            continue
        if not ours(proc, owner, record) or not left_over(proc, owner, current):
            continue
        top, _ = _top(proc)
        if top.pid not in seen:
            seen.add(top.pid)
            found.append(top)
    return found


def _chain(top):
    """top and every send tool under it (a venv launcher's Python), deepest first."""
    try:
        kids = [k for k in top.children(recursive=True) if is_tool_cmd(k.cmdline())]
    except Exception:
        kids = []
    return kids[::-1] + [top]


def end(procs, owner, current=()):
    """End these left-over send tools by PID (each checked again first: still ours, still left over, the same process),
    and wait up to END_WAIT s for them to go. Returns the PIDs that are gone."""
    ps = _psutil()
    if ps is None:
        return []
    record = recorded(owner.data)
    gone = []
    for top in procs:
        try:
            if not top.is_running() or not ours(top, owner, record) or not left_over(top, owner, current):
                continue
        except Exception:
            continue
        chain = _chain(top)
        for p in chain:
            try:
                if p.is_running():              # psutil compares its start time: a reused PID is not this process
                    p.kill()
            except Exception:
                pass
        try:
            ps.wait_procs(chain, timeout=END_WAIT)
        except Exception:
            pass
        if not any(_alive(p) for p in chain):
            gone.append(top.pid)
            forget(owner.data, top.pid)
            for p in chain:
                forget(owner.data, p.pid)
    return gone


def _alive(p):
    try:
        return p.is_running() and p.status() != 'zombie'
    except Exception:
        return False


def wait_gone(proc, seconds=END_WAIT):
    """Wait for a Popen that was just killed to end, so its ports are free when this returns (at most seconds)."""
    deadline = time.monotonic() + seconds
    while proc is not None and time.monotonic() < deadline:
        try:
            if proc.poll() is not None:
                return True
        except Exception:
            return True
        time.sleep(0.05)
    return False
