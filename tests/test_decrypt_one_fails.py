"""One slot whose decrypt job fails ("No saves could be decrypted" for the Autosave while the five manual saves decrypt,
1.48.0) is left out with why 'decrypt' and the download goes on with the others; only when every slot fails does the
download end, with decrypt_failed. A refusal, a GarlicSaves that is down or no connection still ends the whole job.
GarlicSaves is faked; nothing goes to the network."""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import garlic
import localworker
from test_retry_decrypt import CONSOLE, make_download_session, make_jsav, write_decrypted_slot

MANUAL = ['sdimg_SAVEDATASARC000%d' % i for i in range(5)]
AUTO = 'sdimg_sce_sdmemory'


class OneSlotFails(unittest.TestCase):
    def run_download(self, fails):
        jsav = make_jsav()
        called = []

        def fake_decrypt(img_path, out_dir, on_status=None, **_kw):   # the failover passes stop/on_progress when a relay token is present
            p = Path(img_path)
            called.append(p.name)
            if p.name in fails:
                raise fails[p.name]
            dest = Path(out_dir) / p.name
            write_decrypted_slot(dest, p.name, jsav, 'Mission ' + p.name[-1])
            return str(dest)

        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        make_download_session(root, time.strftime('%Y%m%d-%H%M%S'),
                              accounts=[(44, '22222222', 'PlayerOne', 'PPSA01547', MANUAL + [AUTO])], chosen_entry=44)
        state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                 'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
        with patch.object(app, 'DATA', root), patch.dict(app.STATE, state), \
                patch.object(app.G, 'reachable', return_value=True), \
                patch.object(app.G, 'decrypt', side_effect=fake_decrypt), \
                patch.object(app, 'W', app.G):      # GarlicSaves alone, whether or not a relay token (the backup) is on this machine
            app.job_retry_decrypt()
            app.decrypts_idle(10)               # 1.56.0: the save likely opened next, decrypted in the background
            return called, list(app.STATE['slots']), list(app.STATE['skipped'])

    def test_failed_autosave_is_left_out_and_the_rest_load(self):
        called, slots, skipped = self.run_download({AUTO: garlic.JobFailed('No saves could be decrypted')})
        self.assertEqual(called.count(AUTO), 1)                      # not asked for again
        self.assertEqual([s['file'] for s in slots], MANUAL)
        self.assertEqual([(s['file'], s['why']) for s in skipped], [(AUTO, 'decrypt')])

    def test_the_local_worker_failing_a_job_is_the_same(self):
        _, slots, skipped = self.run_download({AUTO: localworker.LocalJobFailed('local worker: the job failed')})
        self.assertEqual(len(slots), 5)
        self.assertEqual(skipped[0]['why'], 'decrypt')

    def test_every_slot_failing_ends_the_download(self):
        with self.assertRaises(app.Fail) as ctx:
            self.run_download({n: garlic.JobFailed('No saves could be decrypted') for n in MANUAL + [AUTO]})
        self.assertEqual(ctx.exception.code, 'decrypt_failed')

    def test_problems_that_are_not_about_the_file_still_end_the_job(self):
        for e in (garlic.NetworkError('network: curl: (28) timed out'), garlic.Unavailable(503),
                  garlic.RateLimited(429, 60), garlic.GarlicError('job timed out')):
            with self.assertRaises(type(e)):
                self.run_download({AUTO: e})


class WaitRaisesJobFailed(unittest.TestCase):
    def test_a_failed_status_is_job_failed(self):
        g = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        with patch.object(g, '_json', return_value={'status': 'failed', 'error': 'No saves could be decrypted'}):
            with self.assertRaises(garlic.JobFailed) as ctx:
                g._wait('j1')
        self.assertEqual(str(ctx.exception), 'No saves could be decrypted')
        self.assertTrue(issubclass(garlic.JobFailed, garlic.GarlicError))       # anything catching GarlicError still does
        self.assertTrue(issubclass(localworker.LocalJobFailed, garlic.JobFailed))


if __name__ == '__main__':
    unittest.main()
