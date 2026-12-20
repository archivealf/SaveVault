"""A failed Xbox download names the container and the piece (GitHub #421: Richardc9052, LotteWS; 13 Dec 2026).

"DownloadAtom: HTTP 500, service code=unknown" at xbox_downloading said which request the Xbox cloud refused, not which
save's. What cleared it was saving over that one slot again in the game, so the slot is what a player needs. The
request's own text stays first and unchanged (errors.classify reads the codes from it); the container's fileName, its
place in the list and the piece come after it. The exception is the same one, with its status and stage.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import xboxsave as X                                      # noqa: E402
from xbox_cloud import backup, errors                     # noqa: E402
from xbox_cloud.transport import ServiceError             # noqa: E402

NO_ANSWER = 'Native request failed: 0x8013153B / HttpSend / System.Threading.Tasks.TaskCanceledException / A task was canceled.'


class Storage(TX.MemoryStorage):
    """The fake cloud, refusing the nth manifest read or the nth piece with what `fail` makes."""
    def __init__(self, fail, manifest=0, piece=0):
        super().__init__()
        self.fail, self.left = fail, {'manifest': manifest, 'piece': piece}

    def turn(self, what):
        self.left[what] -= 1
        if self.left[what] == 0:
            raise self.fail()

    def manifest(self, name):
        self.turn('manifest')
        return super().manifest(name)

    def download(self, atom):
        self.turn('piece')
        return super().download(atom)


def http500(stage):
    return lambda: ServiceError(stage, 500)


def failed(**kw):
    with tempfile.TemporaryDirectory() as tmp:
        try:
            backup.backup(Storage(**kw), Path(tmp) / 'download')
        except Exception as exc:                          # noqa: BLE001  (the test looks at whatever came out)
            return exc
    raise AssertionError('the download went through')


class NamesThePiece(unittest.TestCase):
    def test_a_refused_piece_names_its_container(self):
        # the fake cloud holds SARC0003 and SARC0015, three pieces each: the 5th piece asked for is SARC0015's 2nd
        exc = failed(fail=http500('DownloadAtom'), piece=5)
        self.assertIsInstance(exc, ServiceError)
        self.assertEqual((exc.stage, exc.status), ('DownloadAtom', 500))
        self.assertEqual(str(exc), 'DownloadAtom: HTTP 500, service code=unknown; in SARC0015,savedGame (container 2 of 2), '
                                   'piece 2 of 3 (%s)' % X.BLOB_HEADER)
        self.assertEqual(errors.classify(exc), ('xbox_service_busy', str(exc)))

    def test_a_refused_file_list_names_its_container(self):
        exc = failed(fail=http500('ReadManifest'), manifest=1)
        self.assertEqual(str(exc), 'ReadManifest: HTTP 500, service code=unknown; in SARC0003,savedGame (container 1 of 2), its file list')
        # each container's file list is read again after its pieces: the 2nd read is SARC0003's check
        exc = failed(fail=http500('ReadManifest'), manifest=2)
        self.assertEqual(str(exc), 'ReadManifest: HTTP 500, service code=unknown; in SARC0003,savedGame (container 1 of 2), '
                                   'its file list, read again after its pieces')
        self.assertEqual(errors.classify(exc)[0], 'xbox_service_busy')

    def test_a_request_with_no_answer_keeps_its_code(self):
        # a NetFailure carries its own code and detail: both keep what they said, with the place after it
        exc = failed(fail=lambda: errors.NetFailure('timeout', 'DownloadAtom', 'TaskCanceledException', 3), piece=1)
        code, detail = errors.classify(exc)
        self.assertEqual(code, 'xbox_cloud_timeout')
        self.assertEqual(detail, 'DownloadAtom: no answer from Xbox cloud storage in time (TaskCanceledException); 3 tries'
                                 '; in SARC0003,savedGame (container 1 of 2), piece 1 of 3 (%s)' % X.BLOB_DATA)
        self.assertEqual(str(exc), detail)

    def test_the_lock_is_still_the_lock(self):
        # a 409 with the lock's service code is read from the request's text, which the place doesn't change
        exc = failed(fail=lambda: ServiceError('ReadManifest', 409, '2019'), manifest=1)
        self.assertEqual(errors.classify(exc)[0], 'xbox_cloud_locked')
        self.assertTrue(errors.lock_refusal(exc))

    def test_other_failures_are_left_alone(self):
        # only a request the cloud refused or didn't answer is named: anything else says what it said
        exc = failed(fail=lambda: TX.ToolError('xbox_not_connected'), piece=1)
        self.assertEqual(str(exc), 'xbox_not_connected')
        self.assertEqual(errors.classify(exc), ('xbox_not_connected', ''))

    def test_a_download_that_works_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = backup.backup(Storage(fail=None), Path(tmp) / 'download')
        self.assertEqual([c['container']['fileName'] for c in b['containers']], ['SARC0003,savedGame', 'SARC0015,savedGame'])


if __name__ == '__main__':
    unittest.main()
