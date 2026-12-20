"""A save's saved edits (pull request #38): saving them keeps the save's change list in mod/<file>.changes.json next to
its mod/<file>.edits.json, so a session restored after a restart has both, and putting one save's original back
(/api/restore with a slot) restores that save only and forgets only its edits."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
from test_recovery import CONSOLE, OWNER, SLOT, TITLE, make_session, stamp

EDITS = {'money': [{'inv': 0, 'idx': 7, 'value': 5000, 'newValue': 6000}], 'ammo': [], 'stats': []}
CHANGES = [{'kind': 'cash', 'from': 5000, 'to': 6000}]
EDIT_TIME = 1796558400
EDIT_DATE = app.savetimes.iso(EDIT_TIME)


def opened(sess, slots):
    """app.STATE with the download sess open (its PS5, account, title and entry as make_session makes them)."""
    return {'console': CONSOLE, 'session': str(sess), 'selectionId': 's' * 24, 'user': {'id': OWNER, 'name': 'Player'},
            'title': TITLE, 'entryId': 111, 'slots': slots, 'localEdit': False, 'readyToUpload': False}


class ChangesKept(unittest.TestCase):
    def test_saving_keeps_the_changes_next_to_the_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            sess = Path(folder) / stamp(60)
            make_session(sess)
            slot = {'file': SLOT, 'inner': 'SARC0001', 'dir': str(sess / 'dec' / SLOT), 'modified': False,
                    'changes': [], 'applied': None, 'account': 'a' * 16}
            log = [{'what': 'money', 'kind': 'cash', 'from': 5000, 'to': 6000}, {'what': 'stat_cash'}]
            with patch.dict(app.STATE, opened(sess, [slot])), patch.dict(app.JOB), patch.object(app, 'stage'), \
                    patch.object(app.savedit, 'apply', return_value=(b'JSAV edited', log)), \
                    patch.object(app, 'encrypt_and_import'), patch.object(app, 'date_edited', return_value=EDIT_TIME):
                app.job_patch(SLOT, EDITS)
            self.assertEqual(json.loads((sess / 'mod' / (SLOT + '.edits.json')).read_text('utf-8')), EDITS)
            self.assertEqual(json.loads((sess / 'mod' / (SLOT + '.changes.json')).read_text('utf-8')), CHANGES)
            self.assertEqual((slot['modified'], slot['applied'], slot['changes']), (True, EDITS, CHANGES))
            self.assertEqual(app.saved_edit_date(sess, SLOT), EDIT_DATE)

    def restored(self, changes_file):
        """The slot restore_session gives back for a download whose save was edited before a restart."""
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), patch.dict(app.JOB), \
                patch.object(app, 'damaged', return_value=None), \
                patch.object(app, 'read_slot', side_effect=lambda name, top: {'file': name, 'inner': 'SARC0001', 'dir': str(top),
                                                                              'modified': False, 'changes': [], 'applied': None}):
            name = stamp(60)
            sess = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / name
            make_session(sess)
            (sess / 'lib' / 'Saves' / OWNER / TITLE / SLOT).write_bytes(b'edited')       # the library holds the edited save
            (sess / 'mod').mkdir()
            (sess / 'mod' / (SLOT + '.edits.json')).write_text(json.dumps(EDITS), 'utf-8')
            if changes_file is not None:
                (sess / 'mod' / (SLOT + '.changes.json')).write_text(changes_file, 'utf-8')
            (sess / 'mod' / (SLOT + app.SAVED_EDIT_DATE)).write_text(EDIT_DATE, 'ascii')
            self.assertTrue(app.restore_session(name))
            return app.STATE['slots'][0]

    def test_a_restart_brings_the_changes_back(self):
        s = self.restored(json.dumps(CHANGES))
        self.assertEqual((s['modified'], s['applied'], s['changes']), (True, EDITS, CHANGES))
        self.assertEqual(s['editedAt'], EDIT_DATE)

    def test_without_a_readable_list_the_changes_are_empty(self):
        for broken in (None, '{not json', '{"kind": "cash"}'):
            s = self.restored(broken)
            self.assertEqual((s['applied'], s['changes']), (EDITS, []), broken)


SLOT2 = 'sdimg_SAVEDATASARC0002'


def two_saves(sess):
    """A download with two story saves, both edited and saved: (their slots, the files they need)."""
    make_session(sess, image=b'original 1')
    live = sess / 'lib' / 'Saves' / OWNER / TITLE
    (live / SLOT2).write_bytes(b'original 2')
    (sess / 'orig' / SLOT2).write_bytes(b'original 2')
    (sess / 'dec' / SLOT2).mkdir()
    (sess / 'mod').mkdir()
    slots = []
    for name, inner in ((SLOT, 'SARC0001'), (SLOT2, 'SARC0002')):
        (live / name).write_bytes(b'edited')
        for suffix, kept in (('.edits.json', EDITS), ('.changes.json', CHANGES)):
            (sess / 'mod' / (name + suffix)).write_text(json.dumps(kept), 'utf-8')
        slots.append({'file': name, 'inner': inner, 'dir': str(sess / 'dec' / name), 'modified': True,
                      'changes': list(CHANGES), 'applied': dict(EDITS)})
    return slots


def imported(calls):
    """Stands in for run_tool: an import puts the file it names into the library, as dt_local_saves does."""
    def run_tool(args, timeout=120):
        calls.append(args[4])
        lib, name, source = Path(args[2]), args[4], Path(args[5])
        (lib / 'Saves' / OWNER / TITLE / name).write_bytes(source.read_bytes())
        return '{}'
    return run_tool


class OneSaveRestored(unittest.TestCase):
    def restore(self, slot_file):
        with tempfile.TemporaryDirectory() as folder:
            sess = Path(folder) / stamp(60)
            slots, calls = two_saves(sess), []
            slots[0]['editedAt'] = EDIT_DATE
            (sess / 'mod' / (SLOT + app.SAVED_EDIT_DATE)).write_text(EDIT_DATE, 'ascii')
            with patch.dict(app.STATE, opened(sess, slots)), patch.dict(app.JOB), patch.object(app, 'log'), \
                    patch.object(app, 'backup_ready', return_value=True), patch.object(app, 'run_tool', side_effect=imported(calls)):
                app.job_restore(slot_file)
                job_slot, ready = app.JOB['slotFile'], app.STATE['readyToUpload']
            live = sess / 'lib' / 'Saves' / OWNER / TITLE
            files = {n: (live / n).read_bytes() for n in (SLOT, SLOT2)}
            kept = sorted(p.name for p in (sess / 'mod').iterdir())
        return slots, calls, files, kept, job_slot, ready

    def test_one_save(self):
        slots, calls, files, kept, job_slot, ready = self.restore(SLOT)
        self.assertEqual(calls, [SLOT])
        self.assertIsNone(slots[0]['editedAt'])
        self.assertEqual(files, {SLOT: b'original 1', SLOT2: b'edited'})
        self.assertEqual(kept, [SLOT2 + '.changes.json', SLOT2 + '.edits.json'])
        self.assertEqual([(s['modified'], s['changes'], s['applied']) for s in slots],
                         [(False, [], None), (True, CHANGES, EDITS)])
        self.assertEqual((job_slot, ready), (SLOT, True))

    def test_every_save(self):
        slots, calls, files, kept, job_slot, _ = self.restore(None)
        self.assertEqual(sorted(calls), [SLOT, SLOT2])
        self.assertEqual(files, {SLOT: b'original 1', SLOT2: b'original 2'})
        self.assertEqual((kept, job_slot), ([], None))
        self.assertFalse(any(s['modified'] for s in slots))

    def test_the_request(self):
        from test_api_guards import request
        with tempfile.TemporaryDirectory() as folder:
            sess = Path(folder) / stamp(60)
            state = opened(sess, two_saves(sess))
            with patch.dict(app.STATE, state), patch.object(app, 'job_restore') as job, \
                    patch.object(app, 'start_job', side_effect=lambda kind, fn, **kw: (fn(), 9)[1]):      # runs the job's function
                self.assertEqual(request('POST', '/api/restore', {'selectionId': 's' * 24, 'slot': SLOT2}), (200, {'job': 9}))
                job.assert_called_once_with(SLOT2)
                self.assertEqual(request('POST', '/api/restore', {'selectionId': 's' * 24}), (200, {'job': 9}))
                job.assert_called_with(None)
                for wrong in ('sdimg_SAVEDATASARC0009', 7, ['x']):
                    self.assertEqual(request('POST', '/api/restore', {'selectionId': 's' * 24, 'slot': wrong})[1]['error'], 'bad_slot')
                # a page that shows another download: its file names are this one's too
                self.assertEqual(request('POST', '/api/restore', {'selectionId': 'b' * 24, 'slot': SLOT})[1]['error'],
                                 'selection_changed')
                self.assertEqual(job.call_count, 2)


if __name__ == '__main__':
    unittest.main()
