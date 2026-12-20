"""Xbox cloud send errors, 1.56.0 (Discord, 8 Dec 2026, Save Garage 1.55.0 on Windows).

- jayeng12: "xbox_cloud_changed: AcquireLock: HTTP 409, service code=2019; The requested context is locked by another
  client and the requestor didn't specify breakLock=true". AcquireLock is a send's first request: the cloud keeps the
  save locked while GTA VI runs on an Xbox or a PC. Any 409 was xbox_cloud_changed ("Your Xbox save changed since you
  downloaded it", Go to Download), so people downloaded and redid their edits, and met it again while the game was
  still open (denis_2_: "it keeps popping up"). It is xbox_cloud_locked now: another device is using the save, close
  GTA VI, wait a minute, send again (Try again), and the edits stay. A real change (a newer save, the version or the
  index moved) is still xbox_cloud_changed. Save Garage never sends breakLock=true.
- qo30: "Save Garage got no answer from Xbox cloud storage" said neither what happened nor what to do. A request with
  no answer in time is xbox_cloud_timeout, one that couldn't connect is xbox_network, each with its own card.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import test_xbox_save_153 as S                            # noqa: E402
import test_problem_cards as PC                           # noqa: E402
import app                                                # noqa: E402
from xbox_cloud import errors, uploads                    # noqa: E402
from xbox_cloud.common import ToolError                   # noqa: E402
from xbox_cloud.controller import Controller              # noqa: E402
from xbox_cloud.transport import ServiceError, Transport  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOCK_TEXT = ("The requested context is locked by another client and the requestor didn't specify breakLock=true in "
             "the request.")
REPORT = 'AcquireLock: HTTP 409, service code=2019; ' + LOCK_TEXT          # jayeng12's FAIL line
BLOB = 'https://abcdef.blob.core.windows.net/c/x?sig=1'
STORE = 'https://titlestorage.xboxlive.com/connectedstorage/users/xuid(1000)/scids/x/lock'


def lock_error():
    return ServiceError('AcquireLock', 409, '2019', LOCK_TEXT)


class Classify(unittest.TestCase):
    def test_the_lock_is_not_a_change(self):
        self.assertEqual(str(lock_error()), REPORT)
        self.assertEqual(errors.classify(lock_error()), ('xbox_cloud_locked', REPORT))
        self.assertEqual(errors.classify(ToolError(REPORT))[0], 'xbox_cloud_locked')          # the text alone
        self.assertEqual(errors.classify(ServiceError('AcquireLock', 409))[0], 'xbox_cloud_locked')
        # the lock taken by another device during a send (service code 2019 at a later request)
        self.assertEqual(errors.classify(ServiceError('CommitAtom', 409, '2019'))[0], 'xbox_cloud_locked')
        self.assertEqual(errors.classify(ServiceError('GetBlobUri', 409, None, LOCK_TEXT))[0], 'xbox_cloud_locked')

    def test_a_real_change_is_still_a_change(self):
        for e in (ServiceError('UpdateSavedGame', 412, 'PreconditionFailed'), ServiceError('UpdateSavedGame', 409, 'Conflict'),
                  ToolError('Cloud save changed since download; download a fresh copy before editing'),
                  ToolError('Concurrent cloud modification; no further save will be written'),
                  ToolError('Cloud changed while preparing files; no index update performed')):
            self.assertEqual(errors.classify(e)[0], 'xbox_cloud_changed', e)
        # a 2019 that isn't a 409 isn't the lock
        self.assertEqual(errors.classify(ServiceError('ReadManifest', 404, '2019'))[0], 'xbox_cloud_not_found')

    def test_no_answer_in_time_and_no_connection_are_told_apart(self):
        for text, code in (
                ('Native request failed: 0x8013153B / HttpSend / System.Threading.Tasks.TaskCanceledException / A task was canceled. (at AcquireLock)', 'xbox_cloud_timeout'),
                ('Native request failed: 0x80131505 / HttpSend / System.TimeoutException / The request was canceled due to the configured HttpClient.Timeout of 30 seconds elapsing. (at ReadManifest)', 'xbox_cloud_timeout'),
                ('Native request failed: 0x80131509 / HttpSend / System.Net.WebException / The operation has timed out (at ListContainers)', 'xbox_cloud_timeout'),
                ('Native request failed: 0x80072EE7 / HttpSend / HttpRequestException / x', 'xbox_network'),
                ('Native request failed: 0x80131509 / HttpSend / System.Net.WebException / The remote name could not be resolved: titlestorage.xboxlive.com', 'xbox_network'),
                # 1.57.0: connected, then broken off, is its own card (not "can't reach")
                ('Native request failed: 0x80004005 / HttpSend / System.Net.Sockets.SocketException / An existing connection was forcibly closed by the remote host', 'xbox_connection_dropped'),
                # the Xbox app's own sign-in timing out is still a sign-in problem
                ('Native request failed: 0x80131501 / GetNativeCredentials / RuntimeException / Native authentication timed out', 'xbox_signin_expired'),
                ('UploadBlocks: network failure (TimeoutError, timed out)', 'xbox_cloud_timeout'),
                ('UploadBlocks: network failure (URLError/TimeoutError, timed out)', 'xbox_cloud_timeout'),
                ('UploadBlocks: network failure (URLError/gaierror)', 'xbox_network'),
                ('List containers: network failure (ConnectionResetError)', 'xbox_network')):
            self.assertEqual(errors.classify(ToolError(text)), (code, text))

    def test_the_profile_check_says_which_too(self):
        base = {'stage': 'ProfileCheck', 'requestStage': 'HttpSend', 'hresult': '0x80131509', 'errorType': 'System.Net.WebException'}
        self.assertEqual(errors.broker_init(base), 'xbox_network')
        self.assertEqual(errors.broker_init(dict(base, errorType='System.Threading.Tasks.TaskCanceledException', hresult='0x8013153B')),
                         'xbox_cloud_timeout')
        self.assertEqual(errors.broker_init(dict(base, errorType='System.TimeoutException', hresult='0x80131505')), 'xbox_cloud_timeout')


class FakeBroker:
    def __init__(self, failure):
        self.failure = failure

    def exchange(self, payload):
        raise ToolError(self.failure)


class TransportSaysWhich(unittest.TestCase):
    def failing(self, exc):
        def direct(*a):
            raise exc
        t = Transport(None, direct=direct)
        t.sleep = lambda s: None
        return t

    def test_upload_address_failures(self):
        # 1.57.0: the message says what happened and how many tries; one that couldn't connect was tried again
        for exc, kind, code, tries in ((socket.timeout('timed out'), 'TimeoutError, timed out', 'xbox_cloud_timeout', 1),
                                       (urllib.error.URLError(TimeoutError('timed out')), 'URLError/TimeoutError, timed out', 'xbox_cloud_timeout', 1),
                                       (urllib.error.URLError('timed out'), 'URLError, timed out', 'xbox_cloud_timeout', 1),
                                       (urllib.error.URLError(socket.gaierror(11001, 'getaddrinfo failed')), 'URLError/gaierror, errno 11001', 'xbox_network', 3),
                                       (ConnectionResetError(10054, 'reset'), 'ConnectionResetError, errno 10054', 'xbox_connection_dropped', 1)):
            with self.assertRaises(ToolError) as e:
                self.failing(exc).request('PUT', BLOB, stage='UploadBlocks', data=b'x', expected=(201,))
            self.assertTrue(str(e.exception).startswith('UploadBlocks: '), str(e.exception))
            self.assertIn('(' + kind + '); %d tr' % tries, str(e.exception))
            self.assertEqual(errors.classify(e.exception)[0], code, kind)
            self.assertNotIn('getaddrinfo', str(e.exception))                # the message itself stays out

    def test_a_broker_failure_names_its_request(self):
        t = Transport(FakeBroker('Native request failed: 0x8013153B / HttpSend / System.Threading.Tasks.TaskCanceledException / A task was canceled.'))
        with self.assertRaises(ToolError) as e:
            t.request('PUT', STORE, stage='AcquireLock', expected=(200,))
        self.assertTrue(str(e.exception).startswith('AcquireLock: no answer from Xbox cloud storage in time'))
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_timeout')
        t = Transport(FakeBroker('Native broker disconnected; inspect the upload journal before retrying'))
        with self.assertRaises(ToolError) as e:
            t.request('PUT', STORE, stage='AcquireLock', expected=(200,))
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_broker_closed')

    def test_never_breaks_the_lock(self):
        for f in ('engine/xbox_cloud/storage.py', 'engine/xbox_cloud/uploads.py', 'engine/xbox_cloud/transport.py',
                  'engine/xbox_cloud/windows/native_storage_broker.ps1'):
            self.assertNotIn('breaklock', (ROOT / f).read_text('utf-8').lower(), f)


class LockedCloud(TX.MemoryStorage):
    """GTA VI open on the Xbox: the cloud answers AcquireLock with 409 / 2019 until the game closes."""
    def __init__(self):
        super().__init__()
        self.game_running = True

    def acquire_lock(self):
        if self.game_running:
            raise lock_error()
        super().acquire_lock()


class ASendWhileTheGameRuns(S.Base):
    storage = LockedCloud

    def setUp(self):
        super().setUp()
        # 1.57.0: a send waits for the lock between tries (uploads.take_lock); no real waiting here
        self.patches.append(patch.object(app, 'pause', lambda seconds: False))
        self.patches[-1].start()

    def test_locked_then_sent_without_a_new_download(self):
        slot, save = self.open()
        app.job_patch(slot['file'], self.cash_edit(slot, 100))
        first = self.c.batch
        with self.assertRaises(ServiceError) as e:
            self.c.upload()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_locked')
        self.assertEqual(self.c.storage.writes, [])                     # nothing written
        self.assertFalse(self.c.storage.locked)
        self.assertEqual(self.c.public()['pending'], 1)                 # the edits wait in the same download
        self.assertEqual(self.c.batch, first)
        self.c.storage.game_running = False                             # GTA VI closed: Try again
        self.c.upload()
        self.assertEqual(self.c.transfer['status'], 'verified')
        self.assertEqual(self.c.storage.writes, [save['container']])

    def test_a_newer_save_is_still_refused_as_changed(self):
        slot, save = self.open()
        app.job_patch(slot['file'], self.cash_edit(slot, 100))
        self.c.storage.game_running = False
        self.c.storage.versions[save['container']] += 1                 # the game saved after the download
        with self.assertRaises(ToolError) as e:
            self.c.upload()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_changed')
        self.assertEqual(self.c.storage.writes, [])

    def test_the_job_fails_with_the_lock_code(self):
        c = Controller(app)
        fake_os = SimpleNamespace(name='nt', startfile=lambda p: None)
        def upload():
            raise lock_error()
        with patch('xbox_cloud.controller.os', fake_os), patch.object(app, 'start_job', lambda kind, fn: fn()), \
                patch.object(c, 'upload', upload):
            with self.assertRaises(app.Fail) as e:
                c.dispatch('upload', {'confirmed': True})
        self.assertEqual((e.exception.code, e.exception.detail), ('xbox_cloud_locked', REPORT))


class Cards(unittest.TestCase):
    @unittest.skipUnless(PC.shutil.which('node'), 'Node.js is not installed')
    def test_cards(self):
        out = PC.node("""const x = (code, detail, retry) => problemOf({code, detail}, {kind: 'xbox', retry});
          const up = ['upload', 'Try again'];
          console.log(JSON.stringify({locked: x('xbox_cloud_locked', %s, up), midway: x('xbox_cloud_locked', 'CommitAtom: HTTP 409, service code=2019', up),
            noRetry: x('xbox_cloud_locked', '', null), changed: x('xbox_cloud_changed', 'Cloud save changed since download', up),
            net: x('xbox_network', 'x', ['download', 'Try again']), slow: x('xbox_cloud_timeout', 'x', up),
            ps5: problemOf({code: 'upload_failed'}, {kind: 'upload'}).fix,
            html: problemCard({code: 'xbox_cloud_locked', detail: %s}, {ctx: {kind: 'xbox', retry: up}})}));""" % (json.dumps(REPORT), json.dumps(REPORT)))
        locked = out['locked']
        self.assertEqual(locked['title'], 'Another device is using this save right now')
        self.assertEqual(locked['tone'], 'warn')
        self.assertEqual(locked['steps'][0], 'Nothing was sent, and no save was changed.')   # met at AcquireLock
        self.assertIn('Close GTA VI on your Xbox (and any PC running it).', json.dumps(locked['steps']))
        # 1.57.0: the ways out of a lock that stays (start the game once, another slot, wait)
        self.assertIn('Or wait 10 minutes, then send again.', locked['steps'])
        self.assertEqual(locked['fix'], {'xboxAct': 'upload', 'label': 'Try again'})
        self.assertNotIn('Download', json.dumps(locked['steps']))       # nothing to download again
        self.assertIn('breakLock', locked['raw'])                        # the service's words, under Show details
        self.assertNotIn('Nothing was sent', json.dumps(out['midway']['steps']))
        self.assertIsNone(out['noRetry']['fix'])
        self.assertEqual(out['changed']['fix'], {'xbox': 'download', 'label': 'Go to Download'})
        self.assertNotEqual(out['changed']['title'], locked['title'])
        self.assertEqual(out['net']['title'], 'Can’t reach Xbox cloud storage')
        self.assertEqual(out['slow']['title'], 'Xbox cloud storage didn’t answer in time')
        self.assertNotIn('no answer', out['net']['why'].lower())         # no connection is not "no answer"
        self.assertIn('no answer came back in time', out['slow']['why'])
        self.assertEqual(out['net']['fix'], {'xboxAct': 'download', 'label': 'Try again'})
        self.assertEqual(out['slow']['fix'], {'xboxAct': 'upload', 'label': 'Try again'})
        self.assertEqual(out['ps5'], {'act': 'upload', 'label': 'Send again'})            # the PS5 flow's as before
        self.assertIn('data-xbox-action="upload"', out['html'])          # the Xbox flow's click handler runs it

    def test_the_xbox_flow_says_which_action_to_try_again(self):
        xb = PC.XB
        self.assertIn("lastAction=restore?'restore':'upload'", xb)
        self.assertIn("ctx:{kind:'xbox',retry,", xb)
        self.assertIn('[data-xbox-action]', xb)
        table = dict(PC.re.findall(r"\n\s*(xbox_[a-z_]+):'([^']*)'", xb[xb.index('const errors={'):]))
        self.assertEqual(table['xbox_cloud_locked'], 'Another device is using this save right now. Close GTA VI on your '
                         'Xbox (and any PC running it). If it stays locked, start GTA VI once on the Xbox and quit it '
                         'properly, send to another slot, or wait 10 minutes, then send again.')


if __name__ == '__main__':
    unittest.main()
