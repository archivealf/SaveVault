# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Keep the computer from sleeping while Save Garage waits for a save job (awake-161, GitHub #380 and Discord: players
leave Save Garage waiting for hours, often overnight, while GarlicSaves' free queue is paused, and the wait died when the
computer went to sleep). Only system sleep is held off; the display may still sleep.

KeepAwake is reference-counted: each job or background decrypt holds it (keep(), a context manager) and the computer is
let sleep again once the last one lets go, and on engine exit (shutdown). It never raises into a job: a failing OS call
is logged once and the job goes on as it would have.

  * Windows: SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED) from one long-lived thread of its own (the
    state belongs to the thread that set it), ES_CONTINUOUS alone to clear it. The state ends with the process.
  * macOS: /usr/bin/caffeinate -i -w <engine pid>, ended through its own Popen handle; -w ends it with the engine too.
  * Linux: systemd-inhibit --what=sleep when it is there, running `cat` on a pipe Save Garage holds: closing the pipe ends
    it, and so does the engine ending in any way (the pipe closes with it, and it is not inherited across an exec).
    Ended through its own Popen handle. Without systemd-inhibit nothing is done.

Processes are only ever ended through the Popen handle this module started them with, never by name or pattern."""
import contextlib
import os
import shutil
import subprocess
import sys
import threading

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
CAFFEINATE = '/usr/bin/caffeinate'
WHY = 'Save Garage is waiting for a save job'


def _platform():
    if os.name == 'nt':
        return 'win'
    if sys.platform == 'darwin':
        return 'mac'
    if sys.platform.startswith('linux'):
        return 'linux'
    return 'other'


def _kernel32():
    import ctypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
    k.SetThreadExecutionState.restype = ctypes.c_uint32
    return k


class KeepAwake:
    """platform: 'win', 'mac', 'linux' or 'other' (this computer's when None). log: one line of text, for the job log.
    enabled: False counts holds but asks the OS for nothing (the engine's own until main() serves the page, so a test
    that imports it never holds this computer awake). kernel32, popen, which, exists and pid stand in for the OS in tests."""

    def __init__(self, platform=None, log=None, enabled=True, kernel32=None, popen=None, which=None, exists=None, pid=None):
        self.platform = platform or _platform()
        self.enabled = enabled
        self._log = log
        self._kernel32 = kernel32
        self._popen = popen or subprocess.Popen
        self._which = which or shutil.which
        self._exists = exists or os.path.exists
        self._pid = pid or os.getpid()
        self._lock = threading.Lock()
        self._count = 0
        self._proc = None                   # macOS, Linux: the child holding the computer awake
        self._failed = False                # an OS call failed once: said once in the log, then quiet
        self._said = None                   # that failure, until it is said (_say)
        # Windows: the thread that owns the execution state, and what it was asked for and has done
        self._cv = threading.Condition()
        self._want = False
        self._applied = False
        self._win_ok = False
        self._stop = False
        self._thread = None

    # ---------------- the reference count ----------------
    def hold(self, why=WHY):
        """One more job wants the computer awake. Never raises."""
        try:
            with self._lock:
                self._count += 1
                if self._count == 1:
                    self._on(why)
        except Exception as e:              # noqa: BLE001 never into the job
            self._fail('could not keep the computer awake (%s)' % e)
        self._say()

    def release(self):
        """That job is done (finished, failed or cancelled). The last one lets the computer sleep again. Never raises."""
        try:
            done = None
            with self._lock:
                if self._count > 0:
                    self._count -= 1
                    if self._count == 0:
                        done = self._off()
            self._finish(done)              # the child's ending waits outside the lock: state.awake never waits on it
        except Exception as e:              # noqa: BLE001
            self._fail('could not let the computer sleep again (%s)' % e)
        self._say()

    @contextlib.contextmanager
    def keep(self, why=WHY):
        """with KEEP.keep(): ... holds the computer awake for the block, released however it ends."""
        self.hold(why)
        try:
            yield
        finally:
            self.release()

    def shutdown(self):
        """Engine exit: let go of everything, whatever still holds it. Never raises."""
        try:
            done = None
            with self._lock:
                held, self._count = self._count, 0
                if held:
                    done = self._off()
            self._finish(done)
            if self.platform == 'win':
                with self._cv:
                    self._stop = True
                    self._cv.notify_all()
        except Exception as e:              # noqa: BLE001
            self._fail('could not let the computer sleep again (%s)' % e)
        self._say()

    def count(self):
        with self._lock:
            return self._count

    def active(self):
        """Whether the computer is being kept awake right now (state.awake): something holds it and the OS took it."""
        with self._lock:
            if self._count <= 0:
                return False
            if self.platform == 'win':
                with self._cv:
                    return self._want and self._win_ok
            p = self._proc
        if p is None:
            return False
        try:
            rc = p.poll()
        except Exception:                   # noqa: BLE001
            return False
        if rc is not None:
            self._fail('the sleep inhibitor ended by itself (exit %s)' % rc)
            self._say()
            return False
        return True

    # ---------------- per platform ----------------
    def enable(self):
        """Ask the OS from now on (main(), once Save Garage serves the page). Holds taken before stay counted only."""
        self.enabled = True

    def _on(self, why):
        if not self.enabled:
            return None
        if self.platform == 'win':
            self._win_set(True)
        elif self.platform == 'mac':
            if not self._exists(CAFFEINATE):
                return self._fail('%s is not there' % CAFFEINATE)
            self._proc = self._popen([CAFFEINATE, '-i', '-w', str(self._pid)], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif self.platform == 'linux':
            tool = self._which('systemd-inhibit')
            if not tool:
                return None                 # nothing to hold it with: as before
            self._proc = self._popen([tool, '--what=sleep', '--who=Save Garage', '--why=' + why, '--mode=block', 'cat'],
                                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return None

    def _off(self):
        """Under the lock: let go. macOS and Linux hand back the child, ended by _finish outside the lock."""
        if self.platform == 'win':
            self._win_set(False)
            return None
        p, self._proc = self._proc, None
        return p

    def _finish(self, p):
        """End a child _off let go of (outside the lock: it can take a few seconds)."""
        if p is None:
            return
        try:
            if p.stdin is not None:         # Linux: cat ends with its input, and systemd-inhibit with it
                p.stdin.close()
        except Exception:                   # noqa: BLE001
            pass
        try:
            if p.poll() is None:
                if self.platform == 'linux':
                    try:
                        p.wait(timeout=2)
                        return
                    except subprocess.TimeoutExpired:
                        pass
                p.terminate()
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=3)

    # Windows: the execution state is per thread, so one thread of its own sets and clears it
    def _win_set(self, want):
        with self._cv:
            self._want = want
            if self._thread is None or not self._thread.is_alive():
                self._stop = False
                self._thread = threading.Thread(target=self._win_loop, name='keepawake', daemon=True)
                self._thread.start()
            self._cv.notify_all()

    def _win_loop(self):
        k = None
        while True:
            with self._cv:
                while self._want == self._applied and not self._stop:
                    self._cv.wait()
                want, stop = self._want and not self._stop, self._stop
            if want != self._applied:
                ok = False
                try:
                    if k is None:
                        k = self._kernel32() if self._kernel32 else _kernel32()
                    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED if want else ES_CONTINUOUS
                    ok = bool(k.SetThreadExecutionState(flags))
                    if not ok:
                        self._fail('SetThreadExecutionState refused')
                except Exception as e:      # noqa: BLE001
                    self._fail('SetThreadExecutionState failed (%s)' % e)
                with self._cv:
                    self._applied = want
                    self._win_ok = ok and want
                    self._cv.notify_all()
                self._say()
            if stop:
                return

    def settle(self, timeout=5):
        """Windows: wait until the thread did what it was last asked (tests). True when it did."""
        with self._cv:
            return self._cv.wait_for(lambda: self._applied == (self._want and not self._stop), timeout)

    def _fail(self, msg):
        """Note a failure, said once (_say, never under the lock: the log takes the engine's own lock)."""
        if self._failed:
            return
        self._failed = True
        self._said = msg

    def _say(self):
        msg, self._said = self._said, None
        if not msg:
            return
        try:
            if self._log:
                self._log('Keeping the computer awake: ' + msg)
        except Exception:                   # noqa: BLE001
            pass
