"""The Xbox cloud lock, 1.57.0 (roxxiee.5oh, Discord thread 1580420316419719248, Save Garage 1.56.0 on Windows).

"AcquireLock: HTTP 409, service code=2019" at xbox_uploading, every time, after the Xbox system update of 9 Dec 2026;
a restart didn't help. Service code 2019 is only known from the service's own words in reports (jayeng12, 1.56.0): "The
requested context is locked by another client and the requestor didn't specify breakLock=true". What a send changed:
- the lock id (x-xbl-lock-ext) was new for every send and dropped on any failure, so a lock Save Garage may still hold
  was never given back: an AcquireLock with no answer (it may have been granted), a ReleaseLock that failed, Save Garage
  closed part way. The id is now kept on disk until a DELETE is answered; the next send gives it back first and asks
  with the same id.
- ReleaseLock is asked twice when its first answer never came.
- a send met by the lock waits and asks again (30 s, 30 s, 60 s, 60 s, or the answer's Retry-After), with a countdown
  and Stop waiting on the page, then ends with a card that says how long it waited and the ways out.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import test_xbox_save_153 as S                            # noqa: E402
import test_problem_cards as PC                           # noqa: E402
import app                                                # noqa: E402
from xbox_cloud import errors, storage as storage_mod, transport, uploads   # noqa: E402
from xbox_cloud.common import GTA6_TITLE_ID, ToolError    # noqa: E402
from xbox_cloud.storage import Storage                    # noqa: E402
from xbox_cloud.transport import ServiceError             # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOCK_TEXT = ("The requested context is locked by another client and the requestor didn't specify breakLock=true in "
             "the request.")
SCID = '00000000-0000-0000-0000-00007952987a'
NO_ANSWER = 'Native request failed: 0x8013153B / HttpSend / System.Threading.Tasks.TaskCanceledException / A task was canceled.'


def lock_error(retry_after=None):
    return ServiceError('AcquireLock', 409, '2019', LOCK_TEXT, retry_after)


class Cloud:
    """The lock requests a Storage sends, answered from a script: {stage: [answer, ...]} where an answer is a status, or
    an exception to raise (no answer). Anything unscripted is answered 200."""
    def __init__(self, script=None):
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.sent = []

    def request(self, method, url, *, stage, headers=None, data=None, expected=(200,), retry=False):
        self.sent.append((stage, method, (headers or {}).get('x-xbl-lock-ext'), url))
        answer = self.script.get(stage, []).pop(0) if self.script.get(stage) else 200
        if isinstance(answer, Exception):
            raise answer
        if answer in expected:
            return transport.Response(answer, {}, b'{}')
        if stage == 'AcquireLock' and answer == 409:
            raise lock_error()
        raise ServiceError(stage, answer, None, None)


def make_storage(lock_file, cloud):
    ident = SimpleNamespace(xuid='1000', validate=lambda: None, sandbox='RETAIL', relying_party='', signer=None,
                            device_present=None, token=SimpleNamespace(authorization_header=lambda: 'm'))
    target = {'xuid': '1000', 'title_id': GTA6_TITLE_ID, 'scid': SCID, 'pfn': 'P.Q_r'}
    s = Storage(transport.Transport(None), ident, target, lock_file=lock_file)
    s.http = cloud
    return s


class TheLockIdIsKeptUntilGivenBack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / 'xbox-cloud' / 'locks.json'
        self.sleep = patch.object(storage_mod.time, 'sleep', lambda s: None)
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()
        self.tmp.cleanup()

    def test_a_send_that_ends_well_keeps_nothing(self):
        cloud = Cloud()
        s = make_storage(self.file, cloud)
        s.acquire_lock()
        ext = s.lock_ext
        self.assertEqual(s.remembered_lock()['ext'], ext)              # kept from before the PUT
        s.release_lock(uploaded=True)
        self.assertIsNone(s.lock_ext)
        self.assertIsNone(s.remembered_lock())
        self.assertEqual([(x[0], x[2]) for x in cloud.sent], [('AcquireLock', ext), ('ReleaseLock', ext)])
        self.assertIn('newSavesUploaded=true', cloud.sent[1][3])

    def test_an_acquire_with_no_answer_is_given_back_with_its_own_id(self):
        cloud = Cloud({'AcquireLock': [ToolError(NO_ANSWER + ' (at AcquireLock)')]})
        s = make_storage(self.file, cloud)
        with self.assertRaises(ToolError):
            s.acquire_lock()
        ext = s.lock_ext
        self.assertTrue(ext)                                             # the cloud may have given it: still ours to release
        self.assertEqual(s.remembered_lock()['ext'], ext)
        s.release_lock()
        self.assertEqual(cloud.sent[-1][:3], ('ReleaseLock', 'DELETE', ext))
        self.assertIsNone(s.remembered_lock())

    def test_a_refusal_takes_no_lock_and_keeps_no_id(self):
        s = make_storage(self.file, Cloud({'AcquireLock': [409]}))
        with self.assertRaises(ServiceError) as e:
            s.acquire_lock()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_locked')
        self.assertIsNone(s.lock_ext)
        self.assertIsNone(s.remembered_lock())

    def test_a_failed_release_is_given_back_by_the_next_send_even_after_a_restart(self):
        no_answer = ToolError(NO_ANSWER + ' (at ReleaseLock)')
        first = Cloud({'ReleaseLock': [no_answer, no_answer]})
        s = make_storage(self.file, first)
        s.acquire_lock()
        ext = s.lock_ext
        with self.assertRaises(ToolError):
            s.release_lock(uploaded=True)
        self.assertEqual([x[0] for x in first.sent], ['AcquireLock', 'ReleaseLock', 'ReleaseLock'])   # asked twice
        self.assertEqual(s.remembered_lock()['ext'], ext)
        self.assertTrue(s.remembered_lock()['uploaded'])
        # Save Garage restarted: a new Storage, the same file
        second = Cloud()
        s2 = make_storage(self.file, second)
        self.assertEqual(s2.release_leftover(), 'released')
        self.assertEqual(second.sent[0][:3], ('ReleaseLock', 'DELETE', ext))
        self.assertIn('newSavesUploaded=true', second.sent[0][3])        # the earlier send did write
        self.assertIsNone(s2.remembered_lock())
        s2.acquire_lock()
        self.assertNotEqual(s2.lock_ext, ext)                            # given back: a new id

    def test_a_leftover_that_cant_be_given_back_is_asked_for_with_the_same_id(self):
        no_answer = ToolError(NO_ANSWER + ' (at ReleaseLock)')
        s = make_storage(self.file, Cloud({'AcquireLock': [ToolError(NO_ANSWER)]}))
        with self.assertRaises(ToolError):
            s.acquire_lock()
        ext = s.lock_ext
        cloud = Cloud({'ReleaseLock': [no_answer, no_answer]})
        s2 = make_storage(self.file, cloud)
        self.assertEqual(s2.release_leftover(), 'failed')
        s2.acquire_lock()
        self.assertEqual(s2.lock_ext, ext)                               # our own lock, asked for again
        self.assertEqual(cloud.sent[-1][:3], ('AcquireLock', 'PUT', ext))

    def test_a_release_the_cloud_refuses_is_forgotten(self):
        s = make_storage(self.file, Cloud({'ReleaseLock': [404]}))
        s.acquire_lock()
        with self.assertRaises(ServiceError):
            s.release_lock()
        self.assertIsNone(s.remembered_lock())

    def test_an_old_or_broken_memory_is_ignored(self):
        s = make_storage(self.file, Cloud())
        key = '1000/' + SCID
        self.file.parent.mkdir(parents=True)
        self.file.write_text(json.dumps({key: {'ext': 'A' * 22 + '==', 'since': 0}}), 'utf-8')
        self.assertIsNone(s.remembered_lock())                           # older than a week
        self.file.write_text(json.dumps({key: {'ext': 'x" -bad', 'since': 9e12}}), 'utf-8')
        self.assertIsNone(s.remembered_lock())
        self.file.write_text('not json', 'utf-8')
        self.assertIsNone(s.remembered_lock())
        s.acquire_lock()                                                 # and a send still works
        self.assertEqual(s.remembered_lock()['ext'], s.lock_ext)

    def test_other_accounts_keep_their_own(self):
        s = make_storage(self.file, Cloud())
        s.acquire_lock()
        data = json.loads(self.file.read_text('utf-8'))
        data['2000/' + SCID] = {'ext': 'B' * 22 + '==', 'since': 9e12, 'uploaded': False}
        self.file.write_text(json.dumps(data), 'utf-8')
        s.release_lock()
        self.assertEqual(list(json.loads(self.file.read_text('utf-8'))), ['2000/' + SCID])

    def test_retry_after_is_kept(self):
        t = transport.Transport(None, direct=lambda *a: transport.Response(409, {'Retry-After': '45'}, b'{"code":"2019"}'))
        with self.assertRaises(ServiceError) as e:
            t.request('PUT', 'https://abc123.blob.core.windows.net/c/x?sig=a', stage='AcquireLock', expected=(200,))
        self.assertEqual((e.exception.code, e.exception.retry_after), ('2019', 45.0))
        t = transport.Transport(None, direct=lambda *a: transport.Response(409, {'Retry-After': 'Wed, 1 Jan'}, b''))
        with self.assertRaises(ServiceError) as e:
            t.request('PUT', 'https://abc123.blob.core.windows.net/c/x?sig=a', stage='AcquireLock', expected=(200,))
        self.assertIsNone(e.exception.retry_after)


class Locks:
    """A storage whose lock is held by another device for the first `held` tries."""
    def __init__(self, held, retry_after=None, failure=None):
        self.held, self.tries, self.retry_after, self.failure = held, 0, retry_after, failure

    def acquire_lock(self):
        self.tries += 1
        if self.failure:
            raise self.failure
        if self.tries <= self.held:
            raise lock_error(self.retry_after)


class ASendWaitsForTheLock(unittest.TestCase):
    def run_take(self, storage, cancel_at=None):
        waits, records = [], []
        def wait(seconds, attempt, tries):
            waits.append((seconds, attempt, tries))
            return attempt == cancel_at
        try:
            uploads.take_lock(storage, lambda stage, **f: records.append((stage, f)), wait)
            return waits, records, None
        except Exception as exc:
            return waits, records, exc

    def test_the_game_closes_while_it_waits(self):
        waits, records, exc = self.run_take(Locks(held=2))
        self.assertIsNone(exc)
        self.assertEqual(waits, [(30, 1, 4), (30, 2, 4)])
        self.assertEqual([r[0] for r in records], ['LockWait', 'LockWait'])

    def test_it_stops_after_three_minutes_and_says_so(self):
        waits, _, exc = self.run_take(Locks(held=99))
        self.assertEqual([w[0] for w in waits], list(uploads.LOCK_WAITS))
        self.assertEqual(sum(uploads.LOCK_WAITS), 180)
        self.assertIsInstance(exc, ServiceError)
        exc.lock_waited = 180                                            # (no real waiting in the test)
        code, detail = errors.classify(exc)
        self.assertEqual(code, 'xbox_cloud_locked')
        self.assertTrue(detail.startswith('AcquireLock: HTTP 409, service code=2019'))
        self.assertTrue(detail.endswith('(still locked after waiting 3 min)'))

    def test_the_answers_retry_after_is_used_within_bounds(self):
        self.assertEqual(self.run_take(Locks(held=1, retry_after=45))[0], [(45, 1, 4)])
        self.assertEqual(self.run_take(Locks(held=1, retry_after=1))[0], [(5, 1, 4)])
        self.assertEqual(self.run_take(Locks(held=1, retry_after=3600))[0], [(120, 1, 4)])

    def test_stop_waiting(self):
        waits, _, exc = self.run_take(Locks(held=99), cancel_at=2)
        self.assertEqual(len(waits), 2)
        self.assertEqual(errors.classify(exc)[0], 'xbox_cloud_locked')

    def test_other_failures_are_not_waited_for(self):
        waits, _, exc = self.run_take(Locks(held=0, failure=ToolError(NO_ANSWER)))
        self.assertEqual(waits, [])
        self.assertIsInstance(exc, ToolError)
        waits, _, exc = self.run_take(Locks(held=0, failure=ServiceError('AcquireLock', 403, None)))
        self.assertEqual((waits, errors.classify(exc)[0]), ([], 'xbox_cloud_denied'))


class NoAnswerCloud(TX.MemoryStorage):
    """AcquireLock's answer never comes, though the cloud may have given the lock (lock_ext stays set)."""
    def __init__(self):
        super().__init__()
        self.lock_ext = None
        self.released = []

    def acquire_lock(self):
        self.lock_ext = 'A' * 22 + '=='
        self.locked = True
        raise ToolError(NO_ANSWER + ' (at AcquireLock)')

    def release_lock(self, uploaded=False):
        self.released.append(self.lock_ext)
        self.lock_ext = None
        self.locked = False


class HeldCloud(TX.MemoryStorage):
    """Another device holds the lock for the first `held` tries."""
    held = 2

    def __init__(self):
        super().__init__()
        self.tries = 0
        self.leftovers = 0

    def release_leftover(self):
        self.leftovers += 1
        return None

    def acquire_lock(self):
        self.tries += 1
        if self.tries <= self.held:
            raise lock_error()
        super().acquire_lock()


class TheSendGivesTheLockBack(S.Base):
    storage = NoAnswerCloud

    def test_an_acquire_with_no_answer_is_released(self):
        slot, save = self.open()
        app.job_patch(slot['file'], self.cash_edit(slot, 100))
        with self.assertRaises(ToolError) as e:
            self.c.upload()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_timeout')
        self.assertEqual(self.c.storage.released, ['A' * 22 + '=='])   # given back, with the id it asked with
        self.assertFalse(self.c.storage.locked)
        self.assertEqual(self.c.storage.writes, [])
        journal = json.loads(next((self.data / 'xbox-cloud' / 'transfers').glob('*/journal.json')).read_text('utf-8'))
        self.assertEqual([e['stage'] for e in journal['events']][-2:], ['Failed', 'ReleaseLock'])


class TheSendWaitsWithACountdown(S.Base):
    storage = HeldCloud

    def test_countdown_then_sent(self):
        slot, save = self.open()
        app.job_patch(slot['file'], self.cash_edit(slot, 100))
        seen = []
        def pause(seconds):
            seen.append((seconds, app.JOB.get('stage'), dict(self.c.transfer.get('lockWait') or {})))
            return False
        with patch.object(app, 'pause', pause):
            self.c.upload()
        self.assertEqual(seen, [(30, 'xbox_lock_wait', {'try': 1, 'tries': 4}), (30, 'xbox_lock_wait', {'try': 2, 'tries': 4})])
        self.assertEqual(self.c.storage.leftovers, 1)                   # a leftover lock is looked for first
        self.assertEqual(self.c.transfer['status'], 'verified')
        self.assertNotIn('lockWait', self.c.transfer)
        self.assertEqual(self.c.storage.writes, [save['container']])

    def test_stop_waiting_ends_with_the_lock_card(self):
        slot, save = self.open()
        app.job_patch(slot['file'], self.cash_edit(slot, 100))
        with patch.object(app, 'pause', lambda seconds: True):
            with self.assertRaises(ServiceError) as e:
                self.c.upload()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_locked')
        self.assertEqual(self.c.storage.tries, 1)
        self.assertEqual(self.c.storage.writes, [])
        self.assertEqual(self.c.public()['pending'], 1)                 # the edits wait in the same download


class Page(unittest.TestCase):
    XB = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')

    def test_countdown_and_stop_waiting(self):
        self.assertIn("job.stage==='xbox_lock_wait'", self.XB)
        self.assertIn('Save Garage asks again in ${esc(job.wait ?? 0)} s (try ${esc(t.lockWait.try)} of ${esc(t.lockWait.tries)}).', self.XB)
        self.assertIn("button('stop-wait','Stop waiting')", self.XB)
        self.assertIn("if(action==='stop-wait'){await bridge.request('/api/cancel',{})", self.XB)
        self.assertIn("st.job?.stage==='xbox_lock_wait'?st.job?.wait:null", self.XB)   # the countdown re-renders

    @unittest.skipUnless(PC.shutil.which('node'), 'Node.js is not installed')
    def test_card(self):
        detail = 'AcquireLock: HTTP 409, service code=2019; ' + LOCK_TEXT
        out = PC.node("""const x = d => problemOf({code: 'xbox_cloud_locked', detail: d}, {kind: 'xbox', retry: ['upload', 'Try again']});
          console.log(JSON.stringify({now: x(%s), waited: x(%s)}));""" % (json.dumps(detail), json.dumps(detail + ' (still locked after waiting 3 min)')))
        steps = json.dumps(out['now']['steps'])
        for text in ('If it stays locked, start GTA VI once on the Xbox, let your story load, then quit it as above.',
                     'Or send to another slot: open another story save in the editor, make your edits there, then send.',
                     'Or wait 10 minutes, then send again.'):
            self.assertIn(text, steps)
        self.assertNotIn('waited', out['now']['why'])
        self.assertTrue(out['waited']['why'].endswith(' Save Garage waited 3 minutes for it, and it stayed locked.'))
        self.assertEqual(out['now']['fix'], {'xboxAct': 'upload', 'label': 'Try again'})


class Translations(unittest.TestCase):
    KEYS = ('If it stays locked, start GTA VI once on the Xbox, let your story load, then quit it as above.',
            'The game gives the save back when it closes properly.',
            'Or send to another slot: open another story save in the editor, make your edits there, then send.',
            'Or wait {0} minutes, then send again.', 'Save Garage waited {0} minutes for it, and it stayed locked.',
            'Another device is using this save.', 'Save Garage asks again in {0} s (try {1} of {2}).',
            'Close GTA VI on your Xbox and on any PC now, and the send goes on by itself.', 'Stop waiting',
            'It isn’t a newer save.', 'Xbox cloud storage says another device has this save open.')

    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in self.KEYS:
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('—', d[k])
                for ph in ('{0}', '{1}', '{2}'):
                    self.assertEqual(ph in k, ph in d[k], (f.stem, k))


if __name__ == '__main__':
    unittest.main()
