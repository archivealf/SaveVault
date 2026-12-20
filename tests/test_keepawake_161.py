# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""awake-161 (GitHub #380, Discord): players leave Save Garage waiting for hours, often overnight, while GarlicSaves' free
queue is paused, and the wait died when the computer slept. engine/keepawake.py keeps the computer from sleeping while a
job runs or saves are decrypted in the background, reference-counted, and lets it sleep again when the last one ends,
fails or is cancelled, and on exit. Every OS call is a stand-in here: nothing in these tests holds this computer awake."""
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
from keepawake import ES_CONTINUOUS, ES_SYSTEM_REQUIRED, KeepAwake  # noqa: E402


class FakeProc:
    """A Popen stand-in: running until terminated, killed, or (stdin_ends) its stdin is closed."""

    def __init__(self, args, stdin_ends=False, hangs=False, **kw):
        self.args, self.kw, self.rc = args, kw, None
        self.terminated = self.killed = False
        self.hangs = hangs
        self.stdin = FakePipe(self) if kw.get('stdin') == subprocess.PIPE else None
        self.stdin_ends = stdin_ends

    def poll(self):
        return self.rc

    def wait(self, timeout=None):
        if self.rc is None:
            raise subprocess.TimeoutExpired(self.args, timeout)
        return self.rc

    def terminate(self):
        self.terminated = True
        if not self.hangs:
            self.rc = -15

    def kill(self):
        self.killed = True
        self.rc = -9


class FakePipe:
    def __init__(self, proc):
        self.proc, self.closed = proc, False

    def close(self):
        self.closed = True
        if self.proc.stdin_ends:
            self.proc.rc = 0


class Popen:
    """Records each child started; procs[i] is the FakeProc."""

    def __init__(self, **opts):
        self.procs, self.opts = [], opts

    def __call__(self, args, **kw):
        p = FakeProc(args, **self.opts, **kw)
        self.procs.append(p)
        return p


class Kernel32:
    """SetThreadExecutionState stand-in: records (flags, thread id), answers `answer` (0 is a refusal)."""

    def __init__(self, answer=ES_CONTINUOUS):
        self.calls, self.answer = [], answer

    def SetThreadExecutionState(self, flags):   # noqa: N802 (the Windows name)
        self.calls.append((flags, threading.get_ident()))
        return self.answer


def mac(**kw):
    pop = Popen()
    logs = []
    return KeepAwake(platform='mac', log=logs.append, popen=pop, exists=lambda p: True, pid=4242, **kw), pop, logs


class RefCount(unittest.TestCase):
    def test_overlapping_holds_start_one_child_and_the_last_release_ends_it(self):
        k, pop, _ = mac()
        k.hold()
        k.hold()
        self.assertEqual(len(pop.procs), 1)
        self.assertEqual(k.count(), 2)
        self.assertTrue(k.active())
        k.release()
        self.assertFalse(pop.procs[0].terminated)
        self.assertTrue(k.active())
        k.release()
        self.assertTrue(pop.procs[0].terminated)
        self.assertFalse(k.active())
        self.assertEqual(k.count(), 0)

    def test_a_release_too_many_does_nothing(self):
        k, pop, _ = mac()
        k.release()
        self.assertEqual(k.count(), 0)
        k.hold()
        k.release()
        k.release()
        self.assertEqual(k.count(), 0)
        k.hold()                                # held again: a new child
        self.assertEqual(len(pop.procs), 2)
        self.assertTrue(k.active())

    def test_keep_releases_when_the_block_raises(self):
        k, pop, _ = mac()
        with self.assertRaises(ValueError):
            with k.keep():
                self.assertTrue(k.active())
                raise ValueError('the job failed')
        self.assertEqual(k.count(), 0)
        self.assertTrue(pop.procs[0].terminated)

    def test_shutdown_lets_go_of_every_hold(self):
        k, pop, _ = mac()
        k.hold()
        k.hold()
        k.shutdown()
        self.assertEqual(k.count(), 0)
        self.assertTrue(pop.procs[0].terminated)
        k.release()                             # a job ending after exit began changes nothing
        self.assertEqual(k.count(), 0)

    def test_disabled_counts_but_asks_the_os_for_nothing(self):
        k, pop, _ = mac(enabled=False)
        with k.keep():
            self.assertEqual(k.count(), 1)
            self.assertFalse(k.active())
        self.assertEqual(pop.procs, [])
        k.enable()
        with k.keep():
            self.assertTrue(k.active())
        self.assertEqual(len(pop.procs), 1)


class Mac(unittest.TestCase):
    def test_caffeinate_holds_system_sleep_off_for_the_engine_pid(self):
        k, pop, _ = mac()
        k.hold()
        p = pop.procs[0]
        self.assertEqual(p.args, ['/usr/bin/caffeinate', '-i', '-w', '4242'])
        self.assertNotIn('-d', p.args)          # the display may sleep
        self.assertEqual(p.kw.get('stdin'), subprocess.DEVNULL)

    def test_a_child_that_ignores_terminate_is_killed_by_its_handle(self):
        pop = Popen(hangs=True)
        k = KeepAwake(platform='mac', popen=pop, exists=lambda p: True)
        k.hold()
        k.release()
        self.assertTrue(pop.procs[0].terminated)
        self.assertTrue(pop.procs[0].killed)

    def test_no_caffeinate_is_logged_once_and_never_raises(self):
        logs = []
        pop = Popen()
        k = KeepAwake(platform='mac', log=logs.append, popen=pop, exists=lambda p: False)
        for _ in range(3):
            with k.keep():
                self.assertFalse(k.active())
        self.assertEqual(pop.procs, [])
        self.assertEqual(len(logs), 1)
        self.assertIn('caffeinate', logs[0])

    def test_popen_failing_is_logged_once_and_never_raises(self):
        logs = []

        def boom(*a, **kw):
            raise OSError(13, 'Permission denied')
        k = KeepAwake(platform='mac', log=logs.append, popen=boom, exists=lambda p: True)
        for _ in range(3):
            with k.keep():
                self.assertFalse(k.active())
            self.assertEqual(k.count(), 0)
        self.assertEqual(len(logs), 1)

    def test_a_child_that_ended_by_itself_reads_as_not_awake(self):
        k, pop, logs = mac()
        k.hold()
        pop.procs[0].rc = 1
        self.assertFalse(k.active())
        self.assertEqual(len(logs), 1)
        k.release()                             # nothing left to end, nothing raised


class StateNeverWaits(unittest.TestCase):
    """state.awake (active()) is read for every /api/state: it must not wait while a child takes seconds to end."""

    def test_active_answers_at_once_while_a_slow_child_ends(self):
        import threading
        import time
        gate = threading.Event()

        class Slow(FakeProc):
            def wait(self, timeout=None):
                gate.wait(5)                    # the child takes its time to end
                self.rc = 0
                return 0

        k = KeepAwake(platform='mac', popen=lambda args, **kw: Slow(args, **kw), exists=lambda p: True)
        k.hold()
        t = threading.Thread(target=k.release)
        t.start()
        time.sleep(0.1)                         # release() is now waiting on the child
        t0 = time.monotonic()
        self.assertFalse(k.active())
        self.assertLess(time.monotonic() - t0, 0.5)
        gate.set()
        t.join(5)
        self.assertFalse(t.is_alive())


class Linux(unittest.TestCase):
    def test_systemd_inhibit_holds_sleep_and_ends_when_its_pipe_closes(self):
        pop = Popen(stdin_ends=True)
        k = KeepAwake(platform='linux', popen=pop, which=lambda n: '/usr/bin/' + n)
        k.hold()
        p = pop.procs[0]
        self.assertEqual(p.args[0], '/usr/bin/systemd-inhibit')
        self.assertIn('--what=sleep', p.args)
        self.assertNotIn('idle', ' '.join(p.args))
        self.assertEqual(p.kw.get('stdin'), subprocess.PIPE)
        self.assertTrue(k.active())
        k.release()
        self.assertTrue(p.stdin.closed)
        self.assertFalse(p.terminated)          # it ended with its input: nothing to terminate
        self.assertFalse(k.active())

    def test_one_still_running_after_its_pipe_closed_is_terminated(self):
        pop = Popen()
        k = KeepAwake(platform='linux', popen=pop, which=lambda n: '/usr/bin/' + n)
        k.hold()
        with patch.object(FakeProc, 'wait', side_effect=[subprocess.TimeoutExpired('x', 2), -15]):
            k.release()
        self.assertTrue(pop.procs[0].stdin.closed)
        self.assertTrue(pop.procs[0].terminated)

    def test_without_systemd_inhibit_nothing_is_done(self):
        logs, pop = [], Popen()
        k = KeepAwake(platform='linux', log=logs.append, popen=pop, which=lambda n: None)
        with k.keep():
            self.assertFalse(k.active())
        self.assertEqual(pop.procs, [])
        self.assertEqual(logs, [])

    def test_other_systems_do_nothing(self):
        pop = Popen()
        k = KeepAwake(platform='other', popen=pop)
        with k.keep():
            self.assertFalse(k.active())
        self.assertEqual(pop.procs, [])


class Windows(unittest.TestCase):
    def test_one_thread_of_its_own_sets_and_clears_the_state(self):
        k32 = Kernel32()
        k = KeepAwake(platform='win', kernel32=lambda: k32)
        k.hold()
        k.hold()
        self.assertTrue(k.settle())
        self.assertTrue(k.active())
        k.release()
        self.assertTrue(k.settle())
        self.assertTrue(k.active())
        k.release()
        self.assertTrue(k.settle())
        self.assertFalse(k.active())
        flags = [f for f, _ in k32.calls]
        self.assertEqual(flags, [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS])
        threads = {t for _, t in k32.calls}
        self.assertEqual(len(threads), 1)
        self.assertNotIn(threading.get_ident(), threads)
        k.hold()                                # the same thread again
        self.assertTrue(k.settle())
        self.assertEqual({t for _, t in k32.calls}, threads)
        k.shutdown()
        self.assertTrue(k.settle())
        self.assertEqual(k32.calls[-1][0], ES_CONTINUOUS)
        k._thread.join(2)
        self.assertFalse(k._thread.is_alive())

    def test_no_display_flag(self):
        k32 = Kernel32()
        k = KeepAwake(platform='win', kernel32=lambda: k32)
        k.hold()
        k.settle()
        self.assertFalse(k32.calls[0][0] & 0x00000002)     # ES_DISPLAY_REQUIRED: the display may sleep
        k.shutdown()

    def test_a_refusal_is_logged_once_and_never_raises(self):
        logs = []
        k32 = Kernel32(answer=0)
        k = KeepAwake(platform='win', log=logs.append, kernel32=lambda: k32)
        for _ in range(3):
            with k.keep():
                k.settle()
                self.assertFalse(k.active())
            k.settle()
        self.assertEqual(len(logs), 1)
        k.shutdown()

    def test_no_kernel32_is_logged_once_and_never_raises(self):
        logs = []

        def none():
            raise OSError('no kernel32 here')
        k = KeepAwake(platform='win', log=logs.append, kernel32=none)
        with k.keep():
            k.settle()
            self.assertFalse(k.active())
        k.settle()
        self.assertEqual(len(logs), 1)
        k.shutdown()


class EngineHook(unittest.TestCase):
    """app.start_job and the background decrypt worker hold the computer awake while they run and let go when they end,
    whatever the ending."""

    @classmethod
    def setUpClass(cls):
        import app
        import garlic
        cls.app, cls.garlic = app, garlic

    def setUp(self):
        app = self.app
        self.pop = Popen()
        self.awake = KeepAwake(platform='mac', popen=self.pop, exists=lambda p: True)
        self.patches = [patch.object(app, 'AWAKE', self.awake), patch.dict(app.JOB), patch.object(app, 'kill_proc'),
                        patch.object(app, 'scans_changed'), patch.object(app, 'line_turn_end'),
                        patch.object(app, 'give_back_data')]
        for p in self.patches:
            p.start()
        app.JOB.update(status='idle')

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def run_job(self, fn):
        self.app.start_job('download', fn)
        deadline = time.time() + 10
        while (self.app.JOB['status'] == 'running' or self.awake.count()) and time.time() < deadline:
            time.sleep(0.01)
        return self.app.JOB

    def during(self, then):
        """A job body that records whether the computer was held awake while it ran, then does `then`."""
        seen = {}

        def fn():
            seen['count'], seen['active'] = self.awake.count(), self.awake.active()
            then()
        return fn, seen

    def check(self, then, status, code=None):
        fn, seen = self.during(then)
        job = self.run_job(fn)
        self.assertEqual(seen, {'count': 1, 'active': True})
        self.assertEqual(job['status'], status)
        if code:
            self.assertEqual(job['error']['code'], code)
        self.assertEqual(self.awake.count(), 0)
        self.assertEqual(len(self.pop.procs), 1)
        self.assertTrue(self.pop.procs[0].terminated)

    def test_released_on_success(self):
        self.check(lambda: None, 'done')

    def test_released_on_failure(self):
        def fail():
            raise self.app.Fail('garlic_unavailable', 'GarlicSaves gave up')
        self.check(fail, 'error', 'garlic_unavailable')

    def test_released_on_cancel(self):
        def cancel():
            raise self.garlic.Cancelled()
        self.check(cancel, 'error', 'cancelled')

    def test_released_on_an_unexpected_error(self):
        def boom():
            raise RuntimeError('unexpected')
        with patch.object(self.app, 'log_traceback'):
            self.check(boom, 'error', 'internal')

    def test_a_failing_os_call_never_fails_the_job(self):
        def boom(*a, **kw):
            raise OSError(13, 'Permission denied')
        self.awake._popen = boom
        job = self.run_job(lambda: None)
        self.assertEqual(job['status'], 'done')
        self.assertEqual(self.awake.count(), 0)

    def test_the_background_decrypt_worker_holds_and_releases(self):
        app = self.app
        seen = {}
        item = {'id': 'x', 'session': '/nowhere', 'file': 'SGTA60000', 'owner': 1, 'title': 't', 'prefetch': True}

        def decrypt(it):
            seen['count'], seen['active'] = self.awake.count(), self.awake.active()
            raise RuntimeError('GarlicSaves gave up')
        with patch.dict(app.DECRYPTS, {'queue': [], 'workers': 1, 'running': [], 'moved': {}}), \
                patch.object(app, '_decrypt_item', side_effect=decrypt), \
                patch.object(app, '_item_slot', return_value={'decrypt': 'queued'}):
            app.DECRYPTS['queue'].append(item)
            app._decrypt_worker()
            self.assertEqual(app.DECRYPTS['workers'], 0)
        self.assertEqual(seen, {'count': 1, 'active': True})
        self.assertEqual(self.awake.count(), 0)
        self.assertTrue(self.pop.procs[0].terminated)

    def test_state_says_awake_only_while_held(self):
        app = self.app
        self.assertFalse(app.AWAKE.active())
        with self.awake.keep():
            self.assertTrue(app.AWAKE.active())
        self.assertFalse(app.AWAKE.active())

    def test_the_engine_starts_disabled_and_main_enables_it(self):
        import importlib
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn('keepawake.KeepAwake(log=lambda m: log(m), enabled=False)', src)
        main = src[src.index('\ndef main():'):]
        self.assertLess(main.index('AWAKE.enable()'), main.index('srv.serve_forever()'))
        self.assertIn("s['awake'] = AWAKE.active()", src)
        self.assertTrue(importlib.import_module('app').AWAKE is self.awake)

    def test_every_exit_lets_go(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        for exit_at in [i for i in range(len(src)) if src.startswith('os._exit(0)', i)]:
            before = src[max(0, exit_at - 400):exit_at]
            if 'cleanup_session_pairings()' in before:
                self.assertIn('awake_off()', before, src[exit_at - 200:exit_at])
        self.assertIn('atexit.register(AWAKE.shutdown)', src)


class Source(unittest.TestCase):
    def test_never_ends_a_process_by_name(self):
        src = (ROOT / 'engine' / 'keepawake.py').read_text('utf-8')
        for bad in ('pkill', 'killall', 'taskkill', 'os.kill', 'killpg', 'shell=True'):
            self.assertNotIn(bad, src)

    def test_the_page_says_it_in_every_language(self):
        import json
        key = 'Save Garage keeps this computer awake while it waits.'
        self.assertIn(key, (ROOT / 'ui' / 'app.js').read_text('utf-8'))
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            v = json.loads(f.read_text('utf-8')).get(key)
            self.assertTrue(v and v != key, f.name)
            self.assertNotIn('—', v)
            self.assertIn('Save Garage', v)


if __name__ == '__main__':
    unittest.main()
