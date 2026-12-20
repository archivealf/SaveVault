# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Standard input, output and error a child process can start with (macstdio-160).

Discord, 12 Dec 2026 (macOS 10.12, the browser zip, 1.59.5 after an automatic update): Send back stopped at once with
"Fatal Python error: init_sys_streams: can't initialize sys standard streams / OSError: [Errno 9] Bad file descriptor".
A tool Save Garage runs in a new Python process (app.run_tool, the send-back's dt_metadata) was given no standard input
of its own, so it got Save Garage's. When that one is no longer usable (closed, or the Terminal it belonged to gone, a
descriptor macOS keeps but answers EBADF for), the new Python stops before it runs a line: it can't set up sys.stdin.

Two halves fix it. Every child gets its standard input explicitly (subprocess.DEVNULL, or a pipe), and its output a
pipe or os.devnull. And repair() below, run when Save Garage starts (main.py) and again before it starts its next
version (bootstrap.py, updater.py), points each of descriptors 0, 1 and 2 that is closed or answers EBADF at os.devnull,
so what a child inherits on purpose (the new version's output in the Terminal) is always a descriptor it can use.

Windows: nothing to do. Its children get handles, not these descriptors, and subprocess gives them working ones."""
import os

STD_FDS = (0, 1, 2)


def broken(fd):
    """Whether descriptor fd is closed or unusable: fstat fails, as it does for a closed descriptor and, on macOS, for
    one whose terminal has gone (the check a new Python makes when it sets up its standard streams)."""
    try:
        os.fstat(fd)
        return False
    except OSError:
        return True


def repair(fds=STD_FDS):
    """Point each of `fds` that is broken() at os.devnull, inheritable, so a child started afterwards can use it.
    Returns the descriptors repaired; never raises (nothing to repair with is left as it was)."""
    if os.name == 'nt':
        return []
    fixed = []
    for fd in fds:
        try:
            if not broken(fd):
                continue
            null = os.open(os.devnull, os.O_RDWR)
            if null != fd:                      # fd was open but unusable, or a lower one was closed too
                os.dup2(null, fd)               # inheritable by default
                os.close(null)
            os.set_inheritable(fd, True)        # os.open made it close-on-exec when it landed on fd itself
            fixed.append(fd)
        except OSError:
            pass
    return fixed
