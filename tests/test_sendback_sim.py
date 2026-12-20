"""The send-back's save crypto end to end (1.51.0): every scenario of tests/sendback_sim.py (a fake GarlicSaves and a fake
backup service as HTTP servers on 127.0.0.1, the engine's own Garlic, RelayCrypto and FailoverGarlic through curl) ends
with exactly one correct result, or a clear error, within its time bound, and the backup service is never sent more
than one request at a time, nor anything at all when the user switched it off. Nothing goes to a network."""
import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sendback_sim as sim

SCALE = 40
# Windows starts a process (each curl) several times slower than Linux or macOS, and every real millisecond counts SCALE
# times here, so its time bounds get half as much again (GitHub #280); the outcomes checked are the same everywhere
ALLOWANCE = 1.5 if os.name == 'nt' else 1
IMAGE = 'sdimg_SAVEDATASARC0000'


@unittest.skipUnless(shutil.which('curl'), 'needs curl, as the engine does')
class SendBack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = sim.load_engine(Path(__file__).resolve().parents[1] / 'engine')

    def scenario(self, name):
        what, sc, allowed, bound = sim.SCENARIOS[name]
        r = sim.Sim(self.engine, sc, SCALE).run()
        with self.subTest(name):
            self.assertIn(r['outcome'], allowed, '%s: %s' % (what, r))
            self.assertLessEqual(r['seconds'], bound * ALLOWANCE, '%s: %s' % (what, r))
            # exactly one result, the right one (sim.Sim checks it is one of the two images and a save image), or none
            self.assertEqual(r['files'], [IMAGE] if r['outcome'] in ('garlic', 'backup') else [], r)
            self.assertLessEqual(r['relay_max_at_once'], 1, r)
        return r

    def test_fast(self):
        r = self.scenario('fast')
        self.assertEqual((r['relay_posts'], r['relay_status']), (0, 0))       # the backup isn't even asked

    def test_slow_queue(self):
        r = self.scenario('slow_queue')
        self.assertEqual(r['garlic_results'], 0)                                # GarlicSaves' result is never fetched

    def test_long_queue_position(self):
        self.assertLess(self.scenario('long_queue_position')['seconds'], 25 * ALLOWANCE)

    def test_stuck(self):
        self.scenario('stuck')

    def test_5xx(self):
        self.scenario('5xx')

    def test_5xx_once(self):
        self.scenario('5xx_once')

    def test_timeout(self):
        self.scenario('timeout')

    def test_wrong_result(self):
        self.scenario('wrong_result')

    def test_relay_busy(self):
        self.assertEqual(self.scenario('relay_busy')['relay_posts'], 0)        # busy: nothing sent to it

    def test_relay_429(self):
        self.assertLessEqual(self.scenario('relay_429')['relay_posts'], 1)

    def test_relay_down(self):
        self.scenario('relay_down')

    def test_relay_without_status(self):
        self.scenario('relay_old')

    def test_opted_out(self):
        r = self.scenario('opted_out')
        self.assertEqual((r['relay_posts'], r['relay_status']), (0, 0))       # not even its status is asked

    def test_cancel(self):
        self.scenario('cancel')

    def test_submit_hang(self):
        self.scenario('submit_hang')

    def test_garlicsaves_down(self):
        self.scenario('garlic_down')

    def test_the_next_save_in_an_outage_goes_to_the_backup_first(self):
        r = self.scenario('outage_next_save')
        self.assertEqual(r['again']['outcome'], 'backup', r)
        self.assertLess(r['again']['seconds'], 15 * ALLOWANCE, r)             # no wait for GarlicSaves to fail again

    def test_both_at_once(self):
        for _ in range(3):
            self.scenario('both_at_once')


def ipv6_loopback():
    import socket
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.bind(('::1', 0))
        return True
    except OSError:
        return False


@unittest.skipUnless(ipv6_loopback(), 'needs an IPv6 loopback address')
class SendBackNetwork(unittest.TestCase):
    """1.57.0: sim.PS5_SCENARIOS, the real dt_source against a simulated PS5 over loopback: a PS5 that never opens the IPv6
    data connection stalls without the automatic IPv4 fallback, and gets every file over IPv4 with it. The engine's side
    of the same lines is in tests/test_sendback_v6stall_157.py."""
    SCALE = 20

    def scenario(self, name):
        what, policy, env, want = sim.PS5_SCENARIOS[name]
        r = sim.ps5_run(name, self.SCALE)
        self.assertEqual(r['outcome'], want, '%s: %s' % (what, '\n'.join(r['lines'][-30:])))
        return r

    def test_ipv6_reached(self):
        r = self.scenario('v6_ok')
        self.assertEqual(r['data_targets'], ['IPv6', 'IPv6'])
        self.assertEqual(r['files'], sorted(sim.PS5_FILES))
        self.assertFalse([l for l in r['lines'] if l.startswith('[fallback]')])

    def test_ipv6_stall_without_the_fallback(self):
        # 1.56.0: the PS5 sits on the IPv6 answer until it gives up by itself, and nothing arrives
        r = self.scenario('v6_stall')
        self.assertEqual(r['answers'], [('extended', '::1')])
        self.assertEqual((r['data_targets'], r['files'], r['closed_by_save_garage']), ([], [], 0))

    def test_ipv6_stall_falls_back_to_ipv4(self):
        r = self.scenario('v6_stall_fallback')
        self.assertEqual(r['answers'], [('extended', '::1'), ('legacy', '127.0.0.1'), ('legacy', '127.0.0.1')])
        self.assertEqual(r['data_targets'], ['IPv4', 'IPv4'])
        self.assertEqual(r['closed_by_save_garage'], 1)
        self.assertEqual(r['files'], sorted(sim.PS5_FILES))
        self.assertLess(r['seconds'], 120 * ALLOWANCE)  # the fallback's 20 s, the power waits, two data sessions

    def test_ipv6_stall_without_an_ipv4_path(self):
        r = self.scenario('v6_stall_no_ipv4')
        self.assertEqual((r['data_targets'], r['closed_by_save_garage']), ([], 0))
        self.assertEqual(len([l for l in r['lines'] if l.startswith('[fallback] ') and '"to": null' in l]), 1)

    def test_remembered_ipv4(self):
        r = self.scenario('v4_remembered')
        self.assertEqual([kind for kind, _ in r['answers']], ['legacy', 'legacy'])
        self.assertEqual(r['data_targets'], ['IPv4', 'IPv4'])


if __name__ == '__main__':
    unittest.main()
