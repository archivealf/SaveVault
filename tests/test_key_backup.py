"""Pairing keys fall back to Save Garage's backup key service (1.52.0): a pairing failed with "Key service: could not
reach GarlicSaves (no keys after 4 s, 2 requests)", then EOFError, because the PS5's window is short. With a fallback
set, OracleRelay asks it in parallel as soon as GarlicSaves' first request fails or is refused, or after
KEY_HEDGE_AFTER seconds without keys; the first keys are used. The user's backup setting is respected for Save Garage's
relay. GarlicSaves and the relay are stubbed; nothing goes to a network."""
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic

LOCAL = b'L' * 40
REMOTE = b'R' * 40


class FakeRelayKeys:
    """Stands in for relayworker.RelayWorker (POST /relay/keys): answers after `delay` seconds, or raises."""
    SERVICE = 'the Save Garage relay'

    def __init__(self, delay=0.0, error=None):
        self.delay, self.error, self.calls, self.at = delay, error, 0, None

    def derive(self, c, s, wanted=None, **kw):
        self.calls += 1
        self.at = time.monotonic()
        time.sleep(self.delay)
        if self.error:
            raise self.error
        return LOCAL


def slow_garlic(after=None, key=REMOTE, fail_first=False, error=None):
    """A Garlic.derive stub: tells 'network' for its first request at once when fail_first, then answers `key` after
    `after` seconds, or raises `error` then, or (after None) waits until nobody wants the keys."""
    def derive(c, s, timeout=None, on_request=None, on_status=None, wanted=None, hedges=None):
        if on_request:
            on_request()
        if fail_first and on_status:
            on_status(0, 'network')
        t0 = time.monotonic()
        while after is None or time.monotonic() - t0 < after:
            if wanted is not None and not wanted():
                raise garlic.GarlicError('derive: nobody waits')
            if timeout is not None and time.monotonic() - t0 > timeout:
                raise garlic.GarlicError('derive: timeout')
            time.sleep(0.01)
        if error:
            raise error
        return key
    return derive


def ask(relay, keep=5.0):
    c = socket.create_connection(('127.0.0.1', relay.port), timeout=keep)
    c.sendall(b'\0' * 32)
    out = b''
    try:
        while len(out) < 40:
            b = c.recv(40 - len(out))
            if not b:
                break
            out += b
    except socket.timeout:
        pass
    c.close()
    return out


class KeyBackup(unittest.TestCase):
    def make(self, local, allowed=None):
        self.lines = []
        g = garlic.Garlic('https://x', 'k' * 32, '')
        r = garlic.OracleRelay(g, self.lines.append, wait=30, local=local, local_allowed=allowed)
        r.KEY_HEDGE_AFTER = 0.5
        r.TICK = 0.01
        return g, r

    def test_garlicsaves_unreachable_the_relay_answers_at_once(self):
        relay = FakeRelayKeys()
        g, r = self.make(relay)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=None, fail_first=True)):
            t0 = time.monotonic()
            self.assertEqual(ask(r), LOCAL)
            self.assertLess(relay.at - t0, 0.4)          # on the first failure, not after KEY_HEDGE_AFTER
        self.assertEqual((relay.calls, r.local_keys), (1, 1))
        time.sleep(0.1)
        self.assertTrue(any("backup key service answered" in l for l in self.lines), self.lines)
        self.assertTrue(any('is asked too' in l for l in self.lines))

    def test_garlicsaves_gives_up_quickly_the_relay_still_answers(self):
        relay = FakeRelayKeys()
        g, r = self.make(relay)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.1, error=garlic.NetworkError('network: none'))):
            self.assertEqual(ask(r), LOCAL)
        self.assertEqual(relay.calls, 1)

    def test_garlicsaves_slow_the_relay_is_asked_in_parallel(self):
        relay = FakeRelayKeys(delay=0.1)
        g, r = self.make(relay)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=None)):
            t0 = time.monotonic()
            self.assertEqual(ask(r), LOCAL)
            self.assertLess(time.monotonic() - t0, 3)    # long before FAILOVER_PRIMARY_WAIT (12 s)
        self.assertGreaterEqual(relay.at - t0, 0.45)

    def test_garlicsaves_first_wins_and_the_relay_answer_is_dropped(self):
        relay = FakeRelayKeys(delay=1.0)
        g, r = self.make(relay)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.7)):
            self.assertEqual(ask(r), REMOTE)
        self.assertEqual((relay.calls, r.local_keys), (1, 0))
        self.assertFalse(r.derivations.since(0)[-1].by_local)

    def test_garlicsaves_in_time_never_asks_the_relay(self):
        relay = FakeRelayKeys()
        g, r = self.make(relay)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.05)):
            self.assertEqual(ask(r), REMOTE)
        self.assertEqual(relay.calls, 0)

    def test_switched_off_the_relay_is_never_asked(self):
        relay = FakeRelayKeys()
        g, r = self.make(relay, allowed=lambda: False)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.2, fail_first=True, error=garlic.NetworkError('network: none'))):
            self.assertEqual(ask(r), b'')                 # no keys: the asker's connection is closed
        g.limited_until = time.monotonic() + 3600       # even when GarlicSaves is rate limited
        with patch.object(g, 'derive', side_effect=garlic.RateLimited(429, 60)):
            self.assertEqual(ask(r), b'')
        self.assertEqual(relay.calls, 0)

    def test_both_fail_no_keys(self):
        relay = FakeRelayKeys(error=garlic.Unavailable(503))
        g, r = self.make(relay)
        with patch.object(g, 'derive', side_effect=slow_garlic(after=0.2, error=garlic.NetworkError('network: none'))):
            self.assertEqual(ask(r), b'')
        self.assertEqual(relay.calls, 1)


class Setting(unittest.TestCase):
    def test_the_backup_setting_gates_savegarage_relay_only(self):
        import app

        class Own:
            SERVICE = 'the local worker'
        with patch.object(app, 'LOCAL_WORKER', FakeRelayKeys()), patch.dict(app.CFG, {app.BACKUP_SETTING: False}):
            self.assertFalse(app.key_backup_allowed())
        with patch.object(app, 'LOCAL_WORKER', FakeRelayKeys()), patch.dict(app.CFG, {app.BACKUP_SETTING: True}):
            self.assertTrue(app.key_backup_allowed())
        with patch.object(app, 'LOCAL_WORKER', Own()), patch.dict(app.CFG, {app.BACKUP_SETTING: False}):
            self.assertTrue(app.key_backup_allowed())


if __name__ == '__main__':
    unittest.main()
