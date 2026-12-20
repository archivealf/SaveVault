# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.58.0 (branch slotnotes-158, GitHub #306, FloyyMP): a save slot's own name and note, kept only in Save Garage on this
computer (engine/slotnotes.py, <DATA>/slot-notes.json), never written into the save.

- the key follows the PS5 console, the PS5 user and the slot, so Manual save 2 keeps its name in the next download of
  that account and the same slot of another account or PS5 never shows it; a recovered copy is its download's; a
  download whose user can't be told keys its notes to itself; a file opened on its own has its own key, and a save of a
  download opened as a file keeps the download's (also after Saves edited on this computer opens it again);
- plain text only, cut to 40 and 200 characters; both empty remove it; only a save open now can be written;
- the page shows it next to the mission title (the save picker, Open a save on this computer, the Send back step),
  edits it on the save's card (the pencil), escapes everything, and in the website demo keeps it in the page.

Made-up fixtures only (test_recovery's download layout, test_platforms' money_jsav); no corpus save is needed."""
import email.message
import io
import json
import shutil
import sqlite3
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
import nodescript  # noqa: E402
import slotnotes  # noqa: E402
from test_platforms import money_jsav  # noqa: E402

UI = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
HTML = (ROOT / 'ui' / 'index.html').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
WORDS = ('Name and note for this save', 'Name', 'Note', 'Save', 'Cancel',
         'Kept only in Save Garage on this computer, never in the save. The game’s load menu still shows the mission name. Leave both empty to remove them.',
         'Edit name and note', 'Name this save', 'Name and note saved.', 'Name and note removed.')
HOST, OTHER_HOST = 'C0151B94DE35', '0123456789AB'
OWNER, OTHER_OWNER, TITLE = '1447854c', '2bcd0001', 'PPSA01547'
SLOT = 'sdimg_SAVEDATASARC0001'


def make_download(data, date, host=HOST, owners=(OWNER,), entry=None, slots=('SARC0001',)):
    """A download kept on this computer, as test_recovery makes them: the library with each owner's GTA VI folder, the
    transfer data, the originals and the decrypted saves (money_jsav, so they open as files)."""
    sess = data / 'consoles' / host / 'sessions' / date
    for owner in owners:
        (sess / 'lib' / 'Saves' / owner / TITLE).mkdir(parents=True)
    (sess / 'lib' / 'Transfer-Metadata').mkdir(parents=True)
    db = sqlite3.connect(str(sess / 'lib' / 'Transfer-Metadata' / 'metadata.db'))
    db.execute('CREATE TABLE dir_entry_info_tbl (id INTEGER, path TEXT)')
    for n, owner in enumerate(owners):
        db.execute('INSERT INTO dir_entry_info_tbl VALUES (?, ?)', (111 + n, '/user/home/%s/savedata_prospero/%s/' % (owner, TITLE)))
    db.commit()
    db.close()
    if entry is not None:
        (sess / 'download-entry.txt').write_text(str(entry), 'utf-8')
    (sess / 'orig').mkdir()
    for name in slots:
        folder = 'sdimg_sce_sdmemory' if name == 'memory.dat' else 'sdimg_SAVEDATA' + name
        (sess / 'dec' / folder).mkdir(parents=True)
        (sess / 'dec' / folder / name).write_bytes(money_jsav())
        (sess / 'orig' / folder).write_bytes(b'image')
    return sess


def saved(session, name):
    """What Save edits leaves of a file opened on its own: its edited copy, which Saves edited on this computer lists."""
    (Path(session) / 'edited').mkdir(exist_ok=True)
    (Path(session) / 'edited' / name).write_bytes(money_jsav())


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


class Keys(unittest.TestCase):
    def test_a_slot_is_the_same_whatever_its_name(self):
        k = slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001')
        self.assertRegex(k, '^[0-9a-f]{32}$')
        self.assertEqual(slotnotes.key_for('ps5', HOST.lower() + '/' + OWNER.upper(), SLOT), k)
        self.assertEqual(slotnotes.key_for('ps5', 'h/o', 'memory.dat'), slotnotes.key_for('ps5', 'h/o', 'sdimg_sce_sdmemory'))

    def test_another_slot_owner_console_or_kind_is_another_key(self):
        k = slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001')
        others = {slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0002'), slotnotes.key_for('ps5', HOST + '/' + OTHER_OWNER, 'SARC0001'),
                  slotnotes.key_for('ps5', OTHER_HOST + '/' + OWNER, 'SARC0001'), slotnotes.key_for('xbox', HOST + '/' + OWNER, 'SARC0001'),
                  slotnotes.key_for('file', HOST + '/' + OWNER, 'SARC0001'), slotnotes.key_for('ps5', HOST + '/' + OWNER, 'memory.dat')}
        self.assertEqual(len(others), 6)
        self.assertNotIn(k, others)

    def test_nothing_to_key(self):
        for args in (('ps5', '', 'SARC0001'), ('ps5', 'o', 'SARC12345'), ('ps5', 'o', 'notes.txt'), ('other', 'o', 'SARC0001'),
                     ('ps5', None, 'SARC0001'), ('ps5', 'o', None)):
            self.assertIsNone(slotnotes.key_for(*args), args)


class Text(unittest.TestCase):
    def test_plain_text_on_one_line_cut_to_its_length(self):
        self.assertEqual(slotnotes.clean('  My\t100%\r\nrun\x00 ', 40), 'My 100% run')
        self.assertEqual(slotnotes.clean('a' + chr(0x2028) + 'b' + chr(0x202e) + 'c' + chr(0x85) + 'd', 40), 'a b c d')
        self.assertEqual(slotnotes.clean('x' * 50, slotnotes.NAME_MAX), 'x' * 40)
        self.assertEqual(slotnotes.clean('y ' * 150, slotnotes.NOTE_MAX), ('y ' * 100).strip())
        self.assertEqual(slotnotes.clean(None, 40), '')
        self.assertEqual(slotnotes.clean('<b>"Tom" & Jerry</b>', 40), '<b>"Tom" & Jerry</b>')    # kept as typed, escaped where shown
        with self.assertRaises(slotnotes.NoteError):
            slotnotes.clean(5, 40)


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.key = slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001')

    def test_kept_read_again_and_removed(self):
        store = slotnotes.Store(self.dir)
        self.assertIsNone(store.get(self.key))
        self.assertEqual(store.put(self.key, ' 100% run ', 'Before the heist\nkeep'), {'name': '100% run', 'note': 'Before the heist keep'})
        self.assertEqual(slotnotes.Store(self.dir).get(self.key), {'name': '100% run', 'note': 'Before the heist keep'})
        doc = json.loads((self.dir / 'slot-notes.json').read_text('utf-8'))
        self.assertEqual(set(doc['notes']), {self.key})
        self.assertNotIn(OWNER, json.dumps(doc))                    # no account or console ID in the file
        self.assertEqual(store.put(self.key, '', 'only a note'), {'name': '', 'note': 'only a note'})
        self.assertIsNone(store.put(self.key, '  ', ''))            # both empty: gone
        self.assertIsNone(store.get(self.key))
        self.assertIsNone(store.put(self.key, '', ''))               # nothing to remove: nothing written
        self.assertEqual(json.loads((self.dir / 'slot-notes.json').read_text('utf-8'))['notes'], {})

    def test_another_store_on_the_same_folder_sees_a_change(self):
        a, b = slotnotes.Store(self.dir), slotnotes.Store(self.dir)
        a.put(self.key, 'One', '')
        self.assertEqual(b.get(self.key), {'name': 'One', 'note': ''})
        a.put(self.key, 'Two longer name', '')
        self.assertEqual(b.get(self.key)['name'], 'Two longer name')

    def test_bad_keys_and_text(self):
        store = slotnotes.Store(self.dir)
        for key in ('', 'x' * 32, self.key.upper(), self.key + '0', '../' + self.key[3:], None, 5):
            with self.assertRaises(slotnotes.NoteError):
                store.put(key, 'a', '')
            self.assertIsNone(store.get(key))
        with self.assertRaises(slotnotes.NoteError):
            store.put(self.key, ['a'], '')

    def test_a_damaged_file_reads_as_none_and_is_written_again(self):
        (self.dir / 'slot-notes.json').write_text('{not json', 'utf-8')
        store = slotnotes.Store(self.dir)
        self.assertEqual(store.all(), {})
        store.put(self.key, 'Fine', '')
        self.assertEqual(slotnotes.Store(self.dir).all(), {self.key: {'name': 'Fine', 'note': ''}})
        (self.dir / 'slot-notes.json').write_text(json.dumps({'notes': {self.key: {'name': 'x' * 99, 'note': 7}, 'bad': {'name': 'n'}}}), 'utf-8')
        self.assertEqual(slotnotes.Store(self.dir).all(), {self.key: {'name': 'x' * 40, 'note': ''}})

    def test_the_oldest_go_past_the_limit_never_the_one_just_kept(self):
        store = slotnotes.Store(self.dir)
        keys = [slotnotes.key_for('file', 'f%d' % n, 'SARC0001') for n in range(5)]
        with patch.object(slotnotes, 'MAX_NOTES', 3):
            for n, k in enumerate(keys[:4]):
                store.put(k, 'n%d' % n, '', now=1000 + n)
            self.assertEqual(set(store.all()), set(keys[1:4]))
            store.put(keys[4], 'last', '', now=10)                   # a clock gone back: still kept
            self.assertIn(keys[4], store.all())
            self.assertEqual(len(store.all()), 3)


class Downloads(unittest.TestCase):
    """Which save a note belongs to, in the downloads kept on this computer."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        for p in (patch.object(app, 'DATA', self.data),
                  patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None, 'console': None,
                                         'user': None, 'selectionId': 'x' * 24}),
                  patch.dict(app.JOB, {'status': 'idle'}),
                  patch.dict(app.LOCAL_PREVIOUS, {}, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def test_the_user_of_a_download(self):
        self.assertEqual(app.download_owner(make_download(self.data, '20261201-100000')), OWNER)
        two = make_download(self.data, '20261202-100000', owners=(OWNER, OTHER_OWNER))
        self.assertIsNone(app.download_owner(two))                  # two accounts, no download-entry.txt: never a guess
        (two / 'download-entry.txt').write_text('112', 'utf-8')
        self.assertEqual(app.download_owner(two), OTHER_OWNER)
        (two / 'download-entry.txt').write_text('999', 'utf-8')
        self.assertIsNone(app.download_owner(two))
        self.assertIsNone(app.download_owner(self.data / 'nowhere'))

    def test_the_next_download_of_the_same_account_keeps_the_note_others_never_show_it(self):
        first = make_download(self.data, '20261201-100000')
        later = make_download(self.data, '20261205-100000')
        other_account = make_download(self.data, '20261206-100000', owners=(OTHER_OWNER,))
        other_ps5 = make_download(self.data, '20261207-100000', host=OTHER_HOST)
        k = app.download_note_key(first, SLOT)
        self.assertEqual(k, slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001'))
        self.assertEqual(app.download_note_key(later, 'SARC0001'), k)
        self.assertNotEqual(app.download_note_key(first, 'sdimg_SAVEDATASARC0002'), k)
        self.assertNotEqual(app.download_note_key(other_account, SLOT), k)
        self.assertNotEqual(app.download_note_key(other_ps5, SLOT), k)
        copy = first / 'recoveries' / ('a' * 24)                    # a recovered copy is its download's
        copy.mkdir(parents=True)
        self.assertEqual(app.download_note_key(copy, SLOT), k)

    def test_a_download_whose_user_cant_be_told_keys_its_notes_to_itself(self):
        a = make_download(self.data, '20261201-100000', owners=(OWNER, OTHER_OWNER))
        b = make_download(self.data, '20261202-100000', owners=(OWNER, OTHER_OWNER))
        ka, kb = app.download_note_key(a, SLOT), app.download_note_key(b, SLOT)
        self.assertTrue(ka and kb)
        self.assertNotEqual(ka, kb)
        self.assertNotEqual(ka, slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001'))

    def test_the_state_says_each_save_s_key_and_note_and_only_those_can_be_written(self):
        sess = make_download(self.data, '20261201-100000', slots=('SARC0001', 'memory.dat'))
        slots = [app.read_slot(SLOT, sess / 'dec' / SLOT, standalone=True), app.waiting_slot('sdimg_sce_sdmemory')]
        app.STATE.update(session=str(sess), slots=slots, user={'id': OWNER, 'name': 'Player'},
                         console={'hostId': HOST, 'host': '192.0.2.10', 'name': 'PS5'})
        k1 = slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001')
        auto = slotnotes.key_for('ps5', HOST + '/' + OWNER, 'memory.dat')
        self.assertEqual([app.slot_note_key(s) for s in slots], [k1, auto])     # a save not decrypted yet too
        self.assertEqual(request('POST', '/api/slot-note', {'key': k1, 'name': '<i>Heist</i> run', 'note': 'before\nthe bank'}),
                         (200, {'ok': True, 'key': k1, 'note': {'name': '<i>Heist</i> run', 'note': 'before the bank'}}))
        other = slotnotes.key_for('ps5', HOST + '/' + OTHER_OWNER, 'SARC0001')
        self.assertEqual(request('POST', '/api/slot-note', {'key': other, 'name': 'x'})[1]['error'], 'selection_changed')
        self.assertEqual(request('POST', '/api/slot-note', {'key': k1, 'name': {'a': 1}})[1]['error'], 'bad_request')
        self.assertEqual(request('POST', '/api/slot-note', ['x'])[1]['error'], 'bad_request')
        with patch.object(app, 'same_subnet', return_value=True), patch.object(app, 'ipv4_remembered', return_value=None), \
                patch.object(app, 'ipv6_path', return_value=None):
            st = app.public_state()
        by = {s['file']: s for s in st['slots']}
        self.assertEqual((by[SLOT]['noteKey'], by[SLOT]['note']), (k1, {'name': '<i>Heist</i> run', 'note': 'before the bank'}))
        self.assertEqual((by['sdimg_sce_sdmemory']['noteKey'], by['sdimg_sce_sdmemory']['note']), (auto, None))
        self.assertNotIn('noteKey', app.STATE['slots'][0])         # worked out for the page, never kept in the save's state
        # the note was never written into the save or anything of the download
        self.assertEqual((sess / 'dec' / SLOT / 'SARC0001').read_bytes(), money_jsav())
        self.assertNotIn(b'Heist', b''.join(p.read_bytes() for p in sess.rglob('*') if p.is_file()))
        self.assertEqual(request('POST', '/api/slot-note', {'key': k1, 'name': '', 'note': ''}), (200, {'ok': True, 'key': k1, 'note': None}))
        self.assertIsNone(app.note_store().get(k1))

    def test_open_a_save_on_this_computer_lists_it_and_the_file_opened_keeps_it(self):
        make_download(self.data, '20261201-100000')
        later = make_download(self.data, '20261205-100000', slots=('SARC0001', 'SARC0002'))
        k1 = slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001')
        app.note_store().put(k1, 'Main story', 'Chapter 3, before the bank')
        code, out = request('GET', '/api/offline-backups?backup=' + HOST + '/' + later.name)
        self.assertEqual(code, 200, out)
        self.assertEqual(out['notes']['SARC0001'], {'key': k1, 'name': 'Main story', 'note': 'Chapter 3, before the bank'})
        self.assertEqual(out['notes']['SARC0002'], {'key': slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0002')})
        # opened as a file: the download's key, so the note shows and is edited there
        code, st = request('POST', '/api/open-backup-slot', {'backup': HOST + '/' + later.name, 'name': 'SARC0001'})
        self.assertEqual(code, 200, st)
        self.assertTrue(st['localEdit'])
        self.assertEqual((st['slots'][0]['noteKey'], st['slots'][0]['note']), (k1, {'name': 'Main story', 'note': 'Chapter 3, before the bank'}))
        self.assertEqual(request('POST', '/api/slot-note', {'key': k1, 'name': 'Main story 2', 'note': ''})[0], 200)
        # Saves edited on this computer (once Save edits wrote it): the same note, and opened again it is still the download's
        saved(app.STATE['session'], 'SARC0001')
        lib = request('GET', '/api/local-library')[1]['files']
        self.assertEqual([(f['noteKey'], f['note']) for f in lib], [(k1, {'name': 'Main story 2', 'note': ''})])
        app.close_decrypted(st['selectionId'])
        code, again = request('POST', '/api/local-reopen', {'id': lib[0]['id']})
        self.assertEqual(code, 200, again)
        self.assertEqual(again['slots'][0]['noteKey'], k1)

    def test_a_file_opened_on_its_own_has_its_own_key(self):
        app.open_decrypted('SARC0001', money_jsav(), 'A friend’s save')
        k = app.slot_note_key(app.STATE['slots'][0])
        own = Path(app.STATE['session']).name
        self.assertEqual(k, slotnotes.key_for('file', own, 'SARC0001'))
        self.assertNotEqual(k, slotnotes.key_for('ps5', HOST + '/' + OWNER, 'SARC0001'))
        self.assertEqual(request('POST', '/api/slot-note', {'key': k, 'name': 'From Discord'})[0], 200)
        saved(app.STATE['session'], 'SARC0001')
        self.assertEqual(request('GET', '/api/local-library')[1]['files'][0]['note'], {'name': 'From Discord', 'note': ''})

    def test_an_xbox_cloud_save_is_keyed_to_its_account(self):
        self.assertIn("noteKey=self.app.slotnotes.key_for('xbox', xuid, save['slot'])",
                      (ROOT / 'engine' / 'xbox_cloud' / 'controller.py').read_text('utf-8'))
        app.STATE.update(session=str(self.data), localEdit=True,
                         slots=[{'file': SLOT, 'inner': 'SARC0001', 'noteKey': slotnotes.key_for('xbox', '2533274800000000', 'SARC0001')}])
        self.assertEqual(app.slot_note_key(app.STATE['slots'][0]), slotnotes.key_for('xbox', '2533274800000000', 'SARC0001'))


def page_block():
    a = UI.index("  // ---- a save's own name and note (1.58.0")
    return UI[a:UI.index('  // the steps: a Save Garage from before 1.30.0', a)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def run_node(self, body, demo=False):
        script = r'''
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = n => `<i data-ic="${n}"></i>`; const T = s => s;
const handlers = {}; const document = {addEventListener: (t, f) => { (handlers[t] ||= []).push(f); }};
const window = {SG_DEMO: ''' + ('{note() {}}' if demo else 'undefined') + r'''};
const CSS = {escape: s => s}; const requestAnimationFrame = f => f();
const calls = [], toasts = [], problems = []; let draws = 0;
const S = {state: null, mainKey: 'k'};
const main = {querySelector: () => null};
const renderMain = () => { draws++; }; const renderPending = () => {};
const toast = (m, k) => toasts.push([m, k]); const problemNear = (el, e) => problems.push(e.code);
let answer = null;
const api = async (path, body) => { calls.push([path, body]); if (answer instanceof Error) throw answer; return answer; };
''' + page_block() + r'''
const out = {};
(async () => {
''' + body + r'''
console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
'''
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_shown_escaped_next_to_the_title(self):
        o = self.run_node(r'''
const x = {noteKey: 'k1', note: {name: '<img src=x onerror=alert(1)>', note: 'a "quoted" & <b>bold</b>\nline'}};
out.tag = noteTag(x); out.full = noteTag(x, true);
out.none = noteTag({noteKey: 'k2', note: null}) + noteTag({noteKey: 'k3', note: {name: '', note: ''}}) + noteTag(null);
out.onlyNote = noteTag({note: {name: '', note: 'just a note'}}, true);
out.block = noteBlock(x, 'head'); out.empty = noteBlock({noteKey: 'k2', note: null}, 'head'); out.nokey = noteBlock({note: x.note}, 'head');
out.long = noteOf({note: {name: 'n'.repeat(60), note: 'm'.repeat(300)}});
''')
        self.assertEqual(o['tag'], '<span class="sn-name" data-no-i18n>&lt;img src=x onerror=alert(1)&gt;</span>')
        self.assertIn('<span class="sn-note" data-no-i18n>a &quot;quoted&quot; &amp; &lt;b&gt;bold&lt;/b&gt; line</span>', o['full'])
        self.assertEqual(o['none'], '')
        self.assertEqual(o['onlyNote'], '<span class="sn-note" data-no-i18n>just a note</span>')
        for html in (o['tag'], o['full'], o['block']):
            self.assertNotIn('<img', html)
            self.assertNotIn('<b>', html)
        self.assertIn('data-act="sn-edit" data-key="k1" data-where="head"', o['block'])
        self.assertIn('<i data-ic="pencil"></i>Edit name and note</button>', o['block'])
        self.assertIn('<i data-ic="pencil"></i>Name this save</button>', o['empty'])
        self.assertEqual(o['nokey'], '')                     # nothing to key it to (the website demo's recorded state): no pencil
        self.assertEqual((len(o['long']['name']), len(o['long']['note'])), (40, 200))

    def test_edit_save_clear_and_a_refusal(self):
        o = self.run_node(r'''
const x = {file: 'sdimg_SAVEDATASARC0001', noteKey: 'k1', note: {name: 'Old <name>', note: ''}};
const y = {file: 'sdimg_SAVEDATASARC0002', noteKey: 'k2', note: null};
S.state = {slots: [x, y]};
out.sig0 = noteSig(S.state);
snOpen({dataset: {key: 'k1', where: 'head'}});
out.edit = {...SN.edit}; out.sig1 = noteSig(S.state); out.form = noteBlock(x, 'head'); out.other = noteBlock(x, 'send');
for (const f of handlers.input) f({target: {value: 'Typed', closest: () => true, matches: s => s === '[data-sn-name]'}});
out.typed = SN.edit.name; out.sigTyped = noteSig(S.state);
const form = (name, note, key = 'k1') => ({dataset: {key}, querySelector: s => s === '[data-sn-name]' ? {value: name} : s === '[data-sn-note]' ? {value: note} : null});
answer = {ok: true, key: 'k1', note: {name: 'My run', note: 'chapter 3'}};
await snSave(form('  My\trun ', 'chapter 3'));
out.saved = {calls: calls.slice(), note: x.note, edit: SN.edit, toasts: toasts.slice(), draws};
snOpen({dataset: {key: 'k1', where: 'head'}});
answer = {ok: true, key: 'k1', note: null};
await snSave(form('', ''));
out.cleared = {call: calls[calls.length - 1], note: x.note, toast: toasts[toasts.length - 1]};
snOpen({dataset: {key: 'k2', where: 'head'}});
answer = Object.assign(new Error('selection_changed'), {code: 'selection_changed'});
await snSave(form('n', '', 'k2'));
out.refused = {edit: !!SN.edit, busy: SN.busy, problems, note: y.note};
let prevented = false;
for (const f of handlers.keydown) f({key: 'Escape', target: {closest: () => true}, preventDefault() { prevented = true; }});
out.escaped = {edit: SN.edit, prevented};
snOpen({dataset: {key: 'nope', where: 'head'}}); out.unknown = SN.edit;
''')
        self.assertEqual(o['edit'], {'key': 'k1', 'where': 'head', 'name': 'Old <name>', 'note': ''})
        self.assertNotEqual(o['sig0'], o['sig1'])
        self.assertEqual(o['sig1'], o['sigTyped'])               # typing doesn't redraw the page
        self.assertIn('<form class="sn-form" data-sn-form data-key="k1" data-where="head"', o['form'])
        self.assertIn('maxlength="40" value="Old &lt;name&gt;"', o['form'])
        self.assertIn('maxlength="200" rows="2" dir="auto"></textarea>', o['form'])
        self.assertIn('The game’s load menu still shows the mission name.', o['form'])
        self.assertNotIn('<form', o['other'])                     # the form opens where its pencil was only
        self.assertEqual(o['typed'], 'Typed')
        self.assertEqual(o['saved']['calls'], [['/api/slot-note', {'key': 'k1', 'name': 'My run', 'note': 'chapter 3'}]])
        self.assertEqual(o['saved']['note'], {'name': 'My run', 'note': 'chapter 3'})
        self.assertIsNone(o['saved']['edit'])
        self.assertEqual(o['saved']['toasts'], [['Name and note saved.', 'ok']])
        self.assertGreater(o['saved']['draws'], 0)
        self.assertEqual(o['cleared']['call'], ['/api/slot-note', {'key': 'k1', 'name': '', 'note': ''}])
        self.assertIsNone(o['cleared']['note'])
        self.assertEqual(o['cleared']['toast'], ['Name and note removed.', 'ok'])
        self.assertEqual(o['refused'], {'edit': True, 'busy': False, 'problems': ['selection_changed'], 'note': None})
        self.assertEqual(o['escaped'], {'edit': None, 'prevented': True})
        self.assertIsNone(o['unknown'])

    def test_the_website_demo_keeps_it_in_the_page(self):
        o = self.run_node(r'''
const x = {file: 'sdimg_SAVEDATASARC0001', noteKey: 'k1', note: null};
S.state = {slots: [x]};
snOpen({dataset: {key: 'k1', where: 'head'}});
await snSave({dataset: {key: 'k1'}, querySelector: s => ({value: s === '[data-sn-name]' ? 'Demo name' : ''})});
S.state = {slots: [{file: 'sdimg_SAVEDATASARC0001', noteKey: 'k1', note: null}]};     // the recorded state, polled again
out.after = noteTag(S.state.slots[0]); out.calls = calls.length;
''', demo=True)
        self.assertEqual(o['calls'], 0)
        self.assertEqual(o['after'], '<span class="sn-name" data-no-i18n>Demo name</span>')

    def test_the_page_shows_it_in_each_list(self):
        uses = {
            'the save picker': '`<span class="t" data-no-i18n>${esc(missionName(x))}</span>`}${noteTag(x, true)}',   # 1.59.0: a decrypting save shows "name shows once decrypted" instead
            'the save on its card': "${noteBlock(s, 'head')}",
            'the section bar': '${esc(missionName(s))}</h1>`}${noteTag(s)}',
            'a download’s saves': "${noteTag({note: notes?.[name]}, true)}${saved(times[name], newest)}</button>",
            'saves edited on this computer': 'sub: noteOf(f) ? `<span class="dl-sub sn-sub">${noteTag(f, true)}</span>`',
            'the Send back list': "${missionName(x) ? `: ${esc(missionName(x))}` : ''}${noteTag(x)}${saved(x.savedAt, newest)}",
            'sent with edits, and the save bar': '<span data-no-i18n>${esc(missionName(s))}</span>${noteTag(s)}</span>`;',
            'Copy to other saves': '<span data-no-i18n>${esc(missionName(x))}</span>${noteTag(x)}${x.modified',
            'Send to PS5 replaces': "${esc(missionName(x))}</span>` : ''}${noteTag(x)}`",   # 1.60.0 sendpick: the card's own save list
            'the redraw': "['edit', 'send'].includes(view) ? noteSig(st) : ''",
            'a new download closes the form': 'SN.edit = null;                          // 1.58.0 (#306)',
        }
        for where, text in uses.items():
            self.assertIn(text, UI, where)
        self.assertEqual(UI.count('${noteTag(s)}</span>`;'), 2)
        self.assertIn('<symbol id="i-pencil" ', HTML)
        for sel in ('.sn-name', '.sn-note', '.sn-form', '.sn-field input'):
            self.assertIn(sel, CSS)


class Words(unittest.TestCase):
    def test_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        block = page_block()
        for w in WORDS:
            self.assertIn(w, UI)
            for code, d in LANGS.items():
                self.assertTrue(d.get(w), (code, w))
                self.assertNotIn('—', d[w], code)
        for text in (block, (ROOT / 'engine' / 'slotnotes.py').read_text('utf-8')):
            self.assertNotIn('—', text)


if __name__ == '__main__':
    unittest.main()
