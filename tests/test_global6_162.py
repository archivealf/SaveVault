"""Send over global IPv6 (issue #56) is only used when this computer actually has a global IPv6 address on the adapter
facing the PS5 (youri041202: with the switch on and no global IPv6 on Wi-Fi, the send was cancelled at 0 of 7 files).
With no global address, forcing 'global' points the PS5 at an address it can't reach; Save Garage falls back to its
normal (link-local) answer and says why in Show details instead of advertising a dead address."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app


class GlobalAdvertiseGate(unittest.TestCase):
    def test_known_global_address_advertises_global(self):
        self.assertTrue(app.global_advertise_ok({'adapter': 'Wi-Fi', 'global': True, 'linkLocal': True}))

    def test_known_no_global_address_does_not_advertise(self):
        self.assertFalse(app.global_advertise_ok({'adapter': 'Wi-Fi', 'global': False, 'linkLocal': True}))

    def test_unknown_adapters_still_try_as_before(self):
        # when the computer's adapters can't be read, keep the old behaviour (let the transfer tool try)
        self.assertTrue(app.global_advertise_ok(None))


class GlobalIpv6Upload(unittest.TestCase):
    SUCCESS = ['GFP5 file complete id=1 bytes=8 path=save0', 'response complete cmd=0xb3', 'response complete cmd=0x94']

    def run_upload(self, global_ipv6, net, dt_advertise=''):
        """Run job_upload with the global-IPv6 switch and a known local-IPv6 state, returning (env, log lines)."""
        with TemporaryDirectory() as directory, ExitStack() as stack:
            upload = Path(directory) / 'upload'
            upload.mkdir()
            records = [{'path': 'save0', 'size': 8}]
            (upload / 'generated-upload-manifest.json').write_text(json.dumps({'1': {'files': records}}))
            state = {'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'},
                     'title': 'game', 'slots': [], 'user': {'name': 'example', 'id': '1'}, 'entryId': 1}
            stack.enter_context(patch.dict(app.STATE, state))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'prefix_path', 'relay', 'refused_key_request'):
                stack.enter_context(patch.object(app, name))
            log = stack.enter_context(patch.object(app, 'log'))
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'computer_ipv6', return_value=net))
            stack.enter_context(patch.object(app, 'DT_ADVERTISE', dt_advertise))
            spawn = stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=self.SUCCESS)))
            app.job_upload(global_ipv6=global_ipv6)
            env = spawn.call_args.kwargs['env']
            lines = ' '.join(str(c.args[0]) for c in log.call_args_list if c.args)
        return env, lines

    def test_global_with_a_global_address_advertises_global(self):
        env, lines = self.run_upload(True, {'adapter': 'Wi-Fi', 'global': True, 'linkLocal': True})
        self.assertEqual(env.get('DT_ADVERTISE'), 'global')
        self.assertIn('Send over global IPv6 is on', lines)

    def test_global_without_a_global_address_falls_back_and_says_why(self):
        env, lines = self.run_upload(True, {'adapter': 'Wi-Fi', 'global': False, 'linkLocal': True})
        self.assertNotIn('DT_ADVERTISE', env)              # no dead 'global' address is advertised
        self.assertIn('has no main (global) IPv6 address', lines)
        self.assertIn('Wi-Fi', lines)

    def test_global_without_a_global_address_keeps_a_pinned_data_address(self):
        env, lines = self.run_upload(True, {'adapter': 'Wi-Fi', 'global': False, 'linkLocal': True}, dt_advertise='203.0.113.9')
        self.assertEqual(env.get('DT_ADVERTISE'), '203.0.113.9')
        self.assertIn('has no main (global) IPv6 address', lines)

    def test_global_when_adapters_unreadable_still_advertises_global(self):
        env, _ = self.run_upload(True, None)
        self.assertEqual(env.get('DT_ADVERTISE'), 'global')

    def test_switch_off_does_not_check_or_advertise(self):
        env, _ = self.run_upload(False, {'adapter': 'Wi-Fi', 'global': False, 'linkLocal': True})
        self.assertNotIn('DT_ADVERTISE', env)


if __name__ == '__main__':
    unittest.main()
