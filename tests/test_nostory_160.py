"""nostory-160 (Discord, 1.59.5, PS5: okarun67, palingkebal). Players deleted the GTA VI save on their PS5, then the Edit
step said "No story saves were found in this download" and Send back had nothing to send, so the PS5 had no save.

A download tried after the delete (the PS5 had no save left to give) left a folder newer than the download with the
edits: the restore after a restart picked that newest folder, found nothing and opened no download, and the list of
downloads called it the Latest download, which opened with no story save. A restart more than RESTORE_HOURS after the
download opened none either, though the Send back step had already said to delete the PS5's save.

Now: the restore after a restart takes only a download kept whole with a story save; a download whose saves were made
ready to send (SEND_MARK) comes back for SEND_RESTORE_DAYS; a download with no story save isn't opened (no_story_slot);
state.keptSend names the download to send instead, and the page shows it where nothing to send is open, warns on the
Download step while edits wait to be sent, and can send an open download back unchanged."""
import json
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app
from test_recovery import CONSOLE, OWNER, TITLE, SLOT, make_session, make_copy, stamp

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
HOUR = 3600


def no_story_download(sess):
    """What a download tried after the PS5's save was deleted can leave: a GTA VI folder with no story save in it."""
    make_session(sess)
    (sess / 'lib' / 'Saves' / OWNER / TITLE / SLOT).unlink()
    (sess / 'orig' / SLOT).unlink()
    (sess / 'orig' / 'hashes.json').write_text('{}')


def edited(sess):
    (sess / 'mod').mkdir(exist_ok=True)
    (sess / 'mod' / (SLOT + app.SAVED_EDITS[0])).write_text('{}')


class Restore(unittest.TestCase):
    """What the restore after a restart (restore_session, automatic) opens."""

    def restored(self, build):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), patch.dict(app.JOB), \
                patch.object(app, 'damaged', return_value=None), \
                patch.object(app, 'read_slot', side_effect=lambda name, top: {'file': name, 'inner': 'SARC0001', 'dir': str(top)}):
            sessions = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions'
            names = build(sessions)
            app.restore_session()
            return names.get(app.STATE['session'])

    def test_a_download_tried_after_the_delete_does_not_hide_the_edited_one(self):
        def build(sessions):
            mine = sessions / stamp(2 * HOUR)
            make_session(mine)
            edited(mine)
            (sessions / stamp(HOUR) / 'lib').mkdir(parents=True)        # no GTA VI save on the PS5: nothing kept
            empty = sessions / stamp(HOUR - 60)
            no_story_download(empty)                                    # a GTA VI folder without a story save
            return {str(mine): 'edited'}
        self.assertEqual(self.restored(build), 'edited')

    def test_a_download_made_ready_to_send_comes_back_for_days(self):
        def build(age, mark=True, sent=False):
            def make(sessions):
                mine = sessions / stamp(age)
                make_session(mine)
                if mark:
                    (mine / app.SEND_MARK).touch()
                if sent:
                    (mine / 'uploaded').touch()
                return {str(mine): 'mine'}
            return make
        self.assertEqual(self.restored(build(30 * HOUR)), 'mine')
        self.assertIsNone(self.restored(build(30 * HOUR, mark=False)))     # as before: six hours
        self.assertIsNone(self.restored(build(30 * HOUR, sent=True)))
        self.assertIsNone(self.restored(build(8 * 24 * HOUR)))

    def test_a_download_with_no_story_save_is_not_opened(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}):
            sess = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions' / stamp(60)
            no_story_download(sess)
            with self.assertRaises(app.Fail) as e:
                app.restore_session(sess.name)
            self.assertEqual(e.exception.code, 'no_story_slot')
            self.assertIsNone(app.STATE['session'])


class SendReadyMark(unittest.TestCase):
    def test_getting_the_saves_ready_marks_the_download(self):
        with tempfile.TemporaryDirectory() as folder:
            sess = Path(folder) / stamp(60)
            make_session(sess)
            copy = make_copy(sess, 'a' * 24, time.time())
            for open_now in (sess, copy):
                (sess / app.SEND_MARK).unlink(missing_ok=True)
                with patch.dict(app.STATE, {'session': str(open_now), 'user': {'id': OWNER, 'name': 'Player'}, 'entryId': 111}), \
                        patch.object(app, 'need_room'), patch.object(app, 'encrypt_for_send', return_value=0), \
                        patch.object(app, 'stage'):
                    app.job_send_prep()
                self.assertTrue((sess / app.SEND_MARK).is_file())     # on the download, a recovered copy's too

    def test_the_send_back_marks_it_too(self):
        import inspect
        src = inspect.getsource(app.job_upload)
        self.assertLess(src.index('encrypt_for_send(sess)'), src.index('mark_send_ready(sess)'))
        self.assertLess(src.index('mark_send_ready(sess)'), src.index("run_tool(['poc.dt_metadata'"))


class KeptSend(unittest.TestCase):
    """state.keptSend: the download to send instead."""

    def kept(self, build, open_name=None):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DATA', Path(folder)), \
                patch.dict(app.STATE, {'console': CONSOLE, 'session': None, 'localEdit': False}), \
                patch.object(app, 'SCANS', {'gen': 0, 'entries': {}, 'busy': set()}):
            sessions = Path(folder) / 'consoles' / CONSOLE['hostId'] / 'sessions'
            build(sessions)
            if open_name:
                app.STATE['session'] = str(sessions / open_name)
            return app.kept_send()

    def test_the_edited_download_before_one_with_no_story_save(self):
        a, b, c = stamp(3 * HOUR), stamp(2 * HOUR), stamp(HOUR)

        def build(sessions):
            make_session(sessions / a)
            make_session(sessions / b)
            edited(sessions / b)
            no_story_download(sessions / c)
        self.assertEqual(self.kept(build), {'id': b, 'date': b, 'edited': True, 'sent': False})
        # the edited download open now: never offered (the page has it), the older one as it was downloaded
        self.assertEqual(self.kept(build, open_name=b), {'id': a, 'date': a, 'edited': False, 'sent': False})

    def test_a_recovered_copy_and_a_download_sent_back(self):
        a, b = stamp(3 * HOUR), stamp(2 * HOUR)
        made = {}

        def build(sessions):
            make_session(sessions / a)
            edited(sessions / a)
            make_session(sessions / b)
            made['copy'] = make_copy(sessions / b, 'c' * 24, time.time())
        self.assertEqual(self.kept(build), {'id': b + '/' + 'c' * 24, 'date': b, 'edited': True, 'sent': False})

        def build_sent(sessions):
            make_session(sessions / a)
            edited(sessions / a)                    # edits older than a download sent back since: not offered
            make_session(sessions / b)
            (sessions / b / 'uploaded').touch()
        self.assertEqual(self.kept(build_sent), {'id': b, 'date': b, 'edited': False, 'sent': True})

    def test_none_without_a_download_with_a_story_save(self):
        self.assertIsNone(self.kept(lambda sessions: no_story_download(sessions / stamp(60))))

    def test_the_state_has_it_only_when_nothing_to_send_is_open(self):
        with patch.object(app, 'kept_send', return_value={'id': 'x'}), patch.dict(app.STATE, {'session': None}):
            self.assertEqual(app.public_state()['keptSend'], {'id': 'x'})
        with patch.object(app, 'kept_send', return_value={'id': 'x'}), \
                patch.dict(app.STATE, {'session': None, 'localEdit': True}):
            self.assertIsNone(app.public_state()['keptSend'])


def body(start, end):
    i = JS.index(start)
    return JS[i:JS.index(end, i)]


NEW = ['Already deleted the GTA VI save on your PS5?',
       'Your edits are still on this computer, in an earlier download. Open it, then send it back to the PS5.',
       'Save Garage keeps every download on this computer. Open your last download and send it back: the PS5 gets your saves as they were when you downloaded them.',
       'Don’t download again until the PS5 has a GTA VI save: a download now finds nothing to edit.',
       'Open it to send',
       'Send this download back unchanged: the PS5 gets your saves as they were when you downloaded them. Or edit a save first, then send it.',
       'Send it back unchanged',
       'Your saved edits haven’t been sent to the PS5 yet.',
       'Already deleted the GTA VI save on your PS5? Don’t download: the PS5 has no save left to give. Send your edits from Send back.',
       'Go to Send back',
       'Your saved edits haven’t been sent to the PS5 yet. If you already deleted the GTA VI save on your PS5, don’t download: send your edits from Send back. Download anyway?']


class Page(unittest.TestCase):
    def test_no_story_saves_points_to_the_download_to_send(self):
        edit = body('function viewEdit()', 'const sel =')
        self.assertIn("empty('No story saves were found in this download.', 'save') + keptCard(st)", edit)
        nothing = body('if (!st.readyToUpload && !target) {', '\n    }\n')
        self.assertIn('sendUnchangedCard(st)', nothing)
        self.assertIn('keptCard(st)', nothing)

    def test_the_card_opens_the_download_on_send_back(self):
        card = body('function keptCard(st)', '\n  }\n')
        self.assertIn('data-act="open-kept" data-id="${esc(k.id)}"', card)
        self.assertIn('folderButton(k.id)', card)
        handler = body("if (a === 'open-kept')", 'return;\n    }')
        self.assertIn("api('/api/open-history', {session: b.dataset.id})", handler)
        self.assertIn("S.manualView = returnFile ? 'edit' : 'send'", handler)
        unchanged = body("if (a === 'send-unchanged')", 'return;\n    }')
        self.assertIn("act('/api/restore', {selectionId: S.state.selectionId})", unchanged)

    def test_the_download_step_warns_while_edits_wait(self):
        view = body('function viewDownload()', '\n  }\n')
        self.assertIn('const unsent = again && st.readyToUpload && !st.localEdit', view)
        self.assertIn('data-act="go" data-view="send"', view)
        self.assertIn('NOTHING_ON_PS5.includes(job.error?.code)', view)
        click = body("if (a === 'download') {", "act('/api/download'")
        self.assertIn('S.state.readyToUpload', click)
        self.assertIn(NEW[-1], click)
        for code in ('no_gta_save', 'no_story_slot', 'story_slots_empty'):
            self.assertIn(f"'{code}'", body('const NOTHING_ON_PS5', ';'))

    def test_the_page_redraws_when_it_changes(self):
        self.assertIn("['edit', 'send', 'download'].includes(view) ? JSON.stringify(st.keptSend || null) : ''", JS)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            self.assertIn(text, JS)
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), (code, text))
                self.assertNotIn('—', d[text], code)
                self.assertNotIn('—', text)


if __name__ == '__main__':
    unittest.main()
