# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.64.0 (branch draftscope-164, GitHub #517, DoGMaTiiC): an unsaved-edit draft must not come back in a different
download of the same save, nor surface another user's unsaved draft on a shared computer.

The draftKey used to be content only (a hash of the slot file name and the exact save bytes), so two separate downloads
of the same save, or two users on a shared computer, collided on one key and a stale or another user's draft resurfaced.
The key now folds in the save's scope (engine/app.py draft_scope): the very download or opened file it is being edited
in, and the console and user. So:

- editing the same downloaded save within the same download keeps the same key: the player's own unsaved edits resume;
- a fresh download of the same save, or another user or console on a shared computer, is a different scope and so a
  different key: a stale or another user's draft does not come back;
- a file opened on its own is scoped to the decrypted-edits/<id> folder it was opened into, so opening the same bytes
  again starts clean.

The drafts store's own safety (the SECRETISH scrub, the size and age and count caps, DraftError) is unchanged and still
pinned here. Made-up fixtures only (test_platforms' money_jsav); no corpus save is needed."""
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import synth  # noqa: E402,F401  (puts engine/ on the path)
import app  # noqa: E402
import drafts  # noqa: E402
from test_platforms import money_jsav  # noqa: E402

HOST, OTHER_HOST = 'C0151B94DE35', '0123456789AB'
OWNER, OTHER_OWNER, TITLE = '1447854c', '2bcd0001', 'PPSA01547'
SLOT = 'sdimg_SAVEDATASARC0001'


def make_download(data, date, host=HOST, slots=('SARC0001',)):
    """A download's decrypted saves, enough for read_slot to read a slot (the library is not needed: draft_scope keys on
    the download folder, the console and the user from STATE, not on reading the library)."""
    sess = data / 'consoles' / host / 'sessions' / date
    for name in slots:
        folder = 'sdimg_sce_sdmemory' if name == 'memory.dat' else 'sdimg_SAVEDATA' + name
        (sess / 'dec' / folder).mkdir(parents=True)
        (sess / 'dec' / folder / name).write_bytes(money_jsav())
    return sess


def read(sess, name=SLOT):
    folder = 'sdimg_sce_sdmemory' if name in ('memory.dat', 'sdimg_sce_sdmemory') else name
    return app.read_slot(name, sess / 'dec' / folder, standalone=True)


def request(method, path, body=None):
    """The app's request handler, without a server, from this computer: (HTTP status, answer)."""
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class KeyScheme(unittest.TestCase):
    """The hash, in engine/drafts.py."""

    def test_base_key_is_the_slot_name_and_the_bytes(self):
        k = drafts.base_key(SLOT, b'save-bytes')
        self.assertRegex(k, '^[0-9a-f]{32}$')
        self.assertEqual(drafts.base_key(SLOT, b'save-bytes'), k)
        self.assertNotEqual(drafts.base_key(SLOT, b'other-bytes'), k)
        self.assertNotEqual(drafts.base_key('sdimg_SAVEDATASARC0002', b'save-bytes'), k)

    def test_key_for_folds_in_the_scope(self):
        base = drafts.base_key(SLOT, b'save-bytes')
        a = drafts.key_for('ps5|HOST|OWNER|download-1', base)
        self.assertRegex(a, '^[0-9a-f]{32}$')
        self.assertEqual(drafts.key_for('ps5|HOST|OWNER|download-1', base), a)        # same scope, same bytes: same key
        self.assertNotEqual(drafts.key_for('ps5|HOST|OWNER|download-2', base), a)     # a fresh download: another key
        self.assertNotEqual(drafts.key_for('ps5|HOST|OTHER|download-1', base), a)     # another user: another key
        self.assertNotEqual(drafts.key_for('ps5|OTHER|OWNER|download-1', base), a)    # another console: another key
        self.assertNotEqual(a, base)                                                 # a scoped key is not the bare bytes

    def test_without_a_scope_it_is_the_content_key(self):
        base = drafts.base_key(SLOT, b'save-bytes')
        self.assertEqual(drafts.key_for(None, base), base)
        self.assertEqual(drafts.key_for('', base), base)


class Scope(unittest.TestCase):
    """draft_scope and scoped_draft_key, in engine/app.py, over the downloads kept on this computer."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        for p in (patch.object(app, 'DATA', self.data),
                  patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None,
                                         'console': None, 'user': None, 'selectionId': 'x' * 24}),
                  patch.dict(app.JOB, {'status': 'idle'}),
                  patch.dict(app.LOCAL_PREVIOUS, {}, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def open_download(self, sess):
        app.STATE.update(session=str(sess), slots=[read(sess)], localEdit=False,
                         user={'id': OWNER, 'name': 'Player'}, console={'hostId': HOST, 'host': '192.0.2.10', 'name': 'PS5'})
        return app.STATE['slots'][0]

    def test_the_same_download_keeps_the_same_key_so_my_edits_resume(self):
        sess = make_download(self.data, '20261201-100000')
        slot = self.open_download(sess)
        k = app.scoped_draft_key(slot)
        self.assertRegex(k, '^[0-9a-f]{32}$')
        # read the very same save again (a restart, an update restart or a reload): the same key, so the draft resumes
        again = self.open_download(sess)
        self.assertEqual(app.scoped_draft_key(again), k)
        self.assertEqual(app.draft_keys(), {k})

    def test_a_fresh_download_of_the_same_save_does_not_resurrect_the_draft(self):
        first = make_download(self.data, '20261201-100000')
        later = make_download(self.data, '20261205-100000')           # identical bytes, same slot, same account
        k1 = app.scoped_draft_key(self.open_download(first))
        base_first = app.STATE['slots'][0]['draftBase']
        k2 = app.scoped_draft_key(self.open_download(later))
        self.assertEqual(base_first, app.STATE['slots'][0]['draftBase'])  # same content: the content key is the same
        self.assertNotEqual(k1, k2)                                      # but a fresh download is a different draftKey

    def test_another_user_or_console_on_a_shared_computer_is_another_key(self):
        sess = make_download(self.data, '20261201-100000')
        mine = app.scoped_draft_key(self.open_download(sess))
        app.STATE.update(user={'id': OTHER_OWNER, 'name': 'Housemate'})
        self.assertNotEqual(app.scoped_draft_key(app.STATE['slots'][0]), mine)
        app.STATE.update(user={'id': OWNER, 'name': 'Player'}, console={'hostId': OTHER_HOST, 'name': 'PS5'})
        self.assertNotEqual(app.scoped_draft_key(app.STATE['slots'][0]), mine)

    def test_a_file_opened_on_its_own_keys_by_its_bytes_so_my_edits_resume(self):
        # A file opened on its own (localEdit) has no download scope: it keeps the content key alone, so the player's own
        # unsaved edits on it come back when they open it again (the 1.53.0 resume, not a download of a stranger's save).
        app.open_decrypted('SARC0001', money_jsav(), 'A friend’s save')
        self.assertIsNone(app.draft_scope())
        k = app.scoped_draft_key(app.STATE['slots'][0])
        self.assertEqual(k, app.STATE['slots'][0]['draftBase'])        # the content key itself
        self.assertEqual(app.draft_keys(), {k})
        app.close_decrypted(app.STATE['selectionId'])
        app.open_decrypted('SARC0001', money_jsav(), 'The same bytes, opened again')
        self.assertEqual(app.scoped_draft_key(app.STATE['slots'][0]), k)               # same bytes: the draft resumes
        app.close_decrypted(app.STATE['selectionId'])
        app.open_decrypted('SARC0001', money_jsav(cash=777), 'Different bytes')
        self.assertNotEqual(app.scoped_draft_key(app.STATE['slots'][0]), k)            # a changed save is a new key

    def test_no_save_open_has_no_scope_and_no_keys(self):
        self.assertIsNone(app.draft_scope())
        self.assertEqual(app.draft_keys(), set())

    def test_the_api_only_reads_and_writes_the_open_saves_scoped_key(self):
        first = make_download(self.data, '20261201-100000')
        later = make_download(self.data, '20261205-100000')
        mine = app.scoped_draft_key(self.open_download(first))
        # a draft of a fresh download of the same save: its key is not of the save open now, so it is refused
        stale = app.scoped_draft_key(self.open_download(later))
        self.open_download(first)                                       # back on the first download
        self.assertEqual(request('POST', '/api/drafts', {'key': stale, 'draft': {'cash': 1}})[1]['error'], 'bad_slot')
        self.assertEqual(request('GET', '/api/drafts?keys=' + stale)[1], {'drafts': {}})
        # the save open now: its draft is kept and read back, and its key is not the bare content key (the bug)
        self.assertNotEqual(mine, app.STATE['slots'][0]['draftBase'])
        self.assertEqual(request('POST', '/api/drafts', {'key': mine, 'file': 'SARC0001', 'draft': {'cash': 7}}), (200, {'ok': True}))
        got = request('GET', '/api/drafts?keys=%s,%s' % (mine, stale))[1]['drafts']
        self.assertEqual(set(got), {mine})
        self.assertEqual(got[mine]['draft'], {'cash': 7})
        # now a fresh download of the same save is open: the old key is not offered and its draft does not come back
        self.open_download(later)
        self.assertNotIn(mine, app.draft_keys())
        self.assertEqual(request('GET', '/api/drafts?keys=' + mine)[1], {'drafts': {}})


class StoreSafety(unittest.TestCase):
    """The drafts store's own guards are unchanged by the re-scope."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.key = drafts.key_for('ps5|HOST|OWNER|download-1', drafts.base_key(SLOT, b'bytes'))

    def test_a_credential_like_key_is_scrubbed_from_the_draft(self):
        store = drafts.Store(self.dir)
        store.put(self.key, 'SARC0001', {'cash': 5, 'authToken': 'secret', 'nest': {'password': 'p', 'ok': 1}})
        rec = store.get([self.key])[self.key]
        self.assertEqual(rec['draft'], {'cash': 5, 'nest': {'ok': 1}})
        self.assertNotIn('secret', json.dumps(rec))

    def test_too_big_a_draft_is_refused(self):
        store = drafts.Store(self.dir)
        with self.assertRaises(drafts.DraftError):
            store.put(self.key, 'SARC0001', {'blob': 'x' * (drafts.MAX_DRAFT + 1)})

    def test_a_bad_key_is_refused(self):
        store = drafts.Store(self.dir)
        for bad in ('', 'x' * 32, self.key.upper(), self.key + '0', '../' + self.key[3:]):
            with self.assertRaises(drafts.DraftError):
                store.put(bad, 'SARC0001', {'cash': 1})

    def test_old_and_over_the_count_cap_are_pruned_never_the_one_just_kept(self):
        store = drafts.Store(self.dir)
        keys = [drafts.key_for('ps5|HOST|OWNER|d%d' % n, drafts.base_key(SLOT, b'bytes')) for n in range(5)]
        with patch.object(drafts, 'MAX_FILES', 3):
            for n, k in enumerate(keys[:4]):
                store.put(k, 'SARC0001', {'cash': n}, now=1000 + n)
            kept = {p.stem for p in self.dir.glob('*.json')}
            self.assertEqual(len(kept), 3)
            store.put(keys[4], 'SARC0001', {'cash': 9}, now=10)        # a clock gone back: still the one just kept
            self.assertIn(keys[4], {p.stem for p in self.dir.glob('*.json')})
        old = drafts.key_for('ps5|HOST|OWNER|ancient', drafts.base_key(SLOT, b'bytes'))
        with patch.object(drafts, 'MAX_AGE', 10):
            store.put(old, 'SARC0001', {'cash': 1}, now=0)
            store.prune(now=1000)
            self.assertNotIn(old, {p.stem for p in self.dir.glob('*.json')})


if __name__ == '__main__':
    unittest.main()
