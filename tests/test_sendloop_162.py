# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.62.0 (branch sendloop-162, GitHub #444, chardied, 1.61.0 macOS app, PS5 14.40, step Send back).

The player deleted the GTA VI save on the PS5, had a glitch and restarted Save Garage. No download opened by itself, so
the Download step showed. There, under "A save from somewhere else, or an earlier download?", he opened his save file,
edited it and pressed Send: back on the Download step. A download found nothing (the PS5's save was deleted), so he
opened the file again, pressed Send again, and was back on Download: a loop.

Why: Send to PS5 on a file open on its own (localEdit) closes it and keeps it in the page (returnFile). A send-back needs
a PS5 Data Transfer copy of the saves (a download's lib/, its entry and the save's own folder), which a file never brings,
so with no download open the page went to the Download step (flowView) with "Save Garage needs one download from your PS5
first". Opening the file again from that step's picker forgot the waiting file and opened it alone, so Send went round.
Nothing said that a download Save Garage kept on this computer could take the file, or that any GTA VI save on the PS5,
even a fresh new-game one, would do when there is none.

Now:
- a file that is a save of a download kept on this computer (opened from it, or a file edited here that was) remembers
  it (from-download.txt, state.localFrom), and Send to PS5 opens that download and puts the file in the same save, with
  no new download (when the download is this PS5's);
- with a file waiting and a download of this PS5 kept on this computer (state.keptSend), the Download step's card puts
  the file in that download in one click (open-kept, then the file goes into the same save);
- with none, the card says the PS5 needs one GTA VI save for the file to take the place of, that any save works, even a
  fresh new-game save, and the steps;
- the picker says the file is already waiting, instead of offering to open it again.
Made-up fixtures only (test_recovery's download layout, test_platforms' money_jsav). Nothing goes to a network or PS5."""
import email.message
import io
import json
import re
import shutil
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
from test_platforms import money_jsav  # noqa: E402
from test_recovery import OWNER, SLOT, make_session  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
HOST, OTHER_HOST = 'C0151B94DE35', '0123456789AB'
CONSOLE = {'hostId': HOST, 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}
DATE = '20261212-101500'

NEW = (
    'Don’t download: the PS5 has no save left to give, so a download finds nothing. Your file can go into a download Save Garage kept on this computer instead.',
    'Your file replaces the same save in it. The other saves go back as they are in that download.',
    'Put your file in this download',
    'No GTA VI save left on your PS5?',
    'To send your file, the PS5 needs one GTA VI save that your file can take the place of. Any save works, even a fresh new-game save.',
    'Start GTA VI. Start a new game, or load any save.',
    'Save to a manual slot: pause menu, then Game, then Save.',
    'Close GTA VI, then click Download save below.',
    'Your file then goes into that save. Send it from Send back.',
    'This save is from a download kept on this computer. Send to PS5 puts it back in that download, so no new download is needed.',
    'Your file is already waiting to go to your PS5, so you don’t need to open it again. Open a download from the list below to put your file in it.',
)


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


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i + len(start))]


class Engine(unittest.TestCase):
    """What a download kept on this computer gives a file opened from it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        for p in (patch.object(app, 'DATA', self.data),
                  patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None, 'console': None,
                                         'user': None, 'selectionId': 'x' * 24, 'localFrom': None, 'readyToUpload': False}),
                  patch.dict(app.JOB, {'status': 'idle'}),
                  patch.dict(app.LOCAL_PREVIOUS, {}, clear=True),
                  patch.object(app, 'SCANS', {'gen': 0, 'entries': {}, 'busy': set()})):
            p.start()
            self.addCleanup(p.stop)

    def download(self, host=HOST, date=DATE):
        """A download kept on this computer (test_recovery's layout), its save decrypted so it opens as a file."""
        sess = self.data / 'consoles' / host / 'sessions' / date
        make_session(sess)
        (sess / 'dec' / SLOT / 'SARC0001').write_bytes(money_jsav())
        return sess

    def test_the_key_is_checked(self):
        self.assertEqual(app.local_from(HOST + '/' + DATE), {'host': HOST, 'session': DATE})
        self.assertEqual(app.local_from(HOST.lower() + '/' + DATE + '/' + 'c' * 24), {'host': HOST, 'session': DATE + '/' + 'c' * 24})
        for bad in (None, 5, DATE, HOST, HOST + '/../x', HOST + '/' + DATE + '/x', 'zz' * 6 + '/' + DATE, HOST + '/' + DATE + '\n'):
            self.assertIsNone(app.local_from(bad), bad)

    def test_a_save_opened_from_a_download_remembers_it_and_the_library_copy_too(self):
        self.download()
        code, st = request('POST', '/api/open-backup-slot', {'backup': HOST + '/' + DATE, 'name': 'SARC0001'})
        self.assertEqual(code, 200, st)
        self.assertTrue(st['localEdit'])
        self.assertEqual(st['localFrom'], {'host': HOST, 'session': DATE})
        self.assertEqual((Path(app.STATE['session']) / app.FROM_DOWNLOAD).read_text('ascii'), HOST + '/' + DATE)
        # Save edits made its edited copy: Saves edited on this computer opens it again, still from that download
        (Path(app.STATE['session']) / 'edited').mkdir()
        (Path(app.STATE['session']) / 'edited' / 'SARC0001').write_bytes(money_jsav())
        lib = request('GET', '/api/local-library')[1]['files']
        self.assertEqual(len(lib), 1)
        app.close_decrypted(st['selectionId'])
        self.assertIsNone(app.STATE['localFrom'])              # closed: what was open before (nothing) is back
        code, again = request('POST', '/api/local-reopen', {'id': lib[0]['id']})
        self.assertEqual(code, 200, again)
        self.assertEqual(again['localFrom'], {'host': HOST, 'session': DATE})

    def test_a_file_from_elsewhere_has_none(self):
        app.open_decrypted('SARC0001', money_jsav(), 'A friend’s save')
        with patch.object(app, 'kept_send', return_value=None):
            self.assertIsNone(app.public_state()['localFrom'])
        self.assertFalse((Path(app.STATE['session']) / app.FROM_DOWNLOAD).exists())
        self.assertIsNone(app.read_from_download(app.STATE['session']))
        # a library folder whose from-download.txt was tampered with gives nothing
        (Path(app.STATE['session']) / app.FROM_DOWNLOAD).write_text('../../etc', 'ascii')
        self.assertIsNone(app.read_from_download(app.STATE['session']))

    def test_only_with_a_file_open(self):
        with patch.dict(app.STATE, {'localFrom': {'host': HOST, 'session': DATE}, 'localEdit': False}), \
                patch.object(app, 'kept_send', return_value=None):
            self.assertIsNone(app.public_state()['localFrom'])

    def test_the_download_it_names_opens_ready_for_the_file_with_no_ps5(self):
        """Everything a send-back reads is kept in the download: POST /api/open-history opens it (the Data Transfer
        library and entry, the account, the save's folder) with no PS5 asked, and the file can go into its save."""
        self.download()
        app.STATE['console'] = CONSOLE
        with patch.object(app, 'damaged', return_value=None), patch.object(app, 'empty_copy', return_value=False), \
                patch.object(app, 'read_slot', side_effect=lambda name, top: {'file': name, 'inner': 'SARC0001', 'dir': str(top), 'items': []}):
            code, st = request('POST', '/api/open-history', {'session': DATE})   # test_recovery's save is made up
        self.assertEqual(code, 200, st)
        self.assertTrue(st['hasSession'])
        self.assertFalse(st.get('localEdit'))
        self.assertEqual(st['user']['id'], OWNER)
        self.assertEqual([s['file'] for s in st['slots']], [SLOT])
        self.assertEqual(st['slots'][0]['inner'], 'SARC0001')   # the file (SARC0001) goes into this save by itself

    def test_kept_send_names_a_download_for_the_card(self):
        self.download()
        app.STATE['console'] = CONSOLE
        self.assertEqual(app.kept_send(), {'id': DATE, 'date': DATE, 'edited': False, 'sent': False})


NODE_PRELUDE = r'''
const S = {state: null, mainKey: 'x', manualView: null}; const log = [];
let returnFile = null, returnTarget = null, returnFrom = null, returnAwait = null, pendingReturnAfterSave = false;
const running = () => false, dirty = () => false, saveGuard = () => false, T = s => s, pickSay = () => {};
const slotOf = f => (S.state?.slots || []).find(s => s.file === f) || (S.state?.slots || [])[0];
const toast = m => log.push(['toast', m]); const pickError = e => log.push(['error', e.code || String(e)]);
const mustSignIn = () => false; globalThis.window = {scrollTo() {}};
const autoPackReturn = st => { log.push(['pack', !!st.hasSession, returnFile && returnFile.name]); return !!st.hasSession; };
const onState = st => { S.state = st; log.push(['state', st.hasSession ? 'download open' : st.localEdit ? 'file' : 'nothing']); };
globalThis.fetch = async () => ({ok: true, blob: async () => 'JSAV'});
class File { constructor(parts, name) { this.name = name; } }
let NEXT = {};
const api = async (path, body) => { log.push(['api', path, body]);
  if (NEXT[path] instanceof Error) throw NEXT[path];
  return NEXT[path]; };
'''


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class Page(unittest.TestCase):
    def run_node(self, script):
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def send(self, local_from, console=CONSOLE, history_fails=False):
        """Send to PS5 on a file open on its own after a restart (no download open): the page's calls and where it ends."""
        flow = between(JS, '  const fromHere = (st, from) =>', '  // the Edit step for a file open on its own')
        closed = {'hasSession': False, 'localEdit': False, 'console': console, 'paired': True, 'slots': []}
        opened = {'hasSession': True, 'localEdit': False, 'console': console, 'paired': True,
                  'slots': [{'file': SLOT, 'inner': 'SARC0001'}]}
        script = NODE_PRELUDE + flow + r'''
const args = JSON.parse(process.argv[1]);
NEXT = {'/api/local-close': args.closed, '/api/open-history': args.fails ? Object.assign(new Error('x'), {code: 'incomplete_backup'}) : args.opened};
S.state = {localEdit: true, selectionId: 'sel', console: args.closed.console, localFrom: args.from,
  slots: [{file: 'sdimg_SAVEDATASARC0001', inner: 'SARC0001'}]};
S.slot = 'sdimg_SAVEDATASARC0001';
localFileAction('local-return').then(() => console.log(JSON.stringify({log, view: S.manualView, file: returnFile && returnFile.name})));
'''
        return self.run_node(script.replace('process.argv[1]', json.dumps(json.dumps(
            {'closed': closed, 'opened': opened, 'from': local_from, 'fails': history_fails}))))

    def test_before_the_fix_send_ended_on_download_with_nothing_to_send(self):
        """The loop: a file with no download it came from, no download open, sends the page to Download (flowView)."""
        o = self.send(None)
        calls = [x[1] for x in o['log'] if x[0] == 'api']
        self.assertEqual(calls, ['/api/local-close'])
        self.assertIn(['state', 'nothing'], o['log'])
        self.assertEqual(o['file'], 'SARC0001')                 # the file waits in the page
        self.assertIsNone(o['view'])                            # flowView: console, paired, no download open -> download
        fv = between(JS, '  function flowView(st) {', '\n  }\n')
        self.assertIn("if (!st.hasSession) return 'download';", fv)

    def test_a_save_of_a_download_kept_here_goes_back_in_it(self):
        o = self.send({'host': HOST.lower(), 'session': DATE})
        calls = [x[1:] for x in o['log'] if x[0] == 'api']
        self.assertEqual(calls, [['/api/local-close', {'selectionId': 'sel'}], ['/api/open-history', {'session': DATE}]])
        self.assertIn(['state', 'download open'], o['log'])
        self.assertEqual(o['log'][-1], ['pack', True, 'SARC0001'])   # the file goes into the same save, then Send back
        self.assertEqual(o['view'], 'edit')

    def test_another_ps5s_download_or_a_failed_open_falls_back_to_the_cards(self):
        for kw in ({'local_from': {'host': OTHER_HOST, 'session': DATE}}, {'local_from': {'host': HOST, 'session': DATE}, 'console': None}):
            o = self.send(**kw)
            self.assertEqual([x[1] for x in o['log'] if x[0] == 'api' and x[1] != '/api/console/last'], ['/api/local-close'], kw)
        o = self.send({'host': HOST, 'session': DATE}, history_fails=True)
        self.assertEqual([x[1] for x in o['log'] if x[0] == 'api'], ['/api/local-close', '/api/open-history'])
        self.assertIn(['state', 'nothing'], o['log'])           # the Download step and its cards, never an error alone
        self.assertEqual(o['file'], 'SARC0001')

    def cards(self, st, waiting):
        kept = between(JS, '  function keptCard(st) {', '\n  }\n') + '\n  }\n'
        extra = between(JS, '  const keptFileCard = k =>', '  // the open download has saves but no edits saved')
        script = r'''
const esc = s => String(s), ic = () => '', when = d => `<span>${d}</span>`, running = () => false, onThisComputer = () => true,
  folderButton = () => '';
let returnFile = ''' + ('{name: "SARC0001"}' if waiting else 'null') + ''';
''' + kept + extra + r'''
const st = ''' + json.dumps(st) + r''';
console.log(JSON.stringify({kept: keptCard(st), any: anySaveCard(st)}));
'''
        return self.run_node(script)

    def test_the_download_step_says_what_to_do_with_the_file_waiting(self):
        k = {'id': DATE, 'date': DATE, 'edited': False, 'sent': False}
        o = self.cards({'console': CONSOLE, 'hasSession': False, 'keptSend': k}, True)
        for text in NEW[:3]:
            self.assertIn(text, o['kept'])
        self.assertIn('data-act="open-kept" data-id="%s"' % DATE, o['kept'])
        self.assertEqual(o['any'], '')
        # no download of this PS5 kept here: the PS5 has to give one, and any save works
        o = self.cards({'console': CONSOLE, 'hasSession': False, 'keptSend': None}, True)
        self.assertEqual(o['kept'], '')
        for text in NEW[3:9]:
            self.assertIn(text, o['any'])
        # no file waiting: the cards as before
        o = self.cards({'console': CONSOLE, 'hasSession': False, 'keptSend': k}, False)
        self.assertNotIn(NEW[2], o['kept'])
        self.assertIn('Open it to send', o['kept'])
        self.assertEqual(o['any'], '')

    def test_the_cards_are_on_the_download_step_and_the_file_goes_in_after_opening(self):
        view = between(JS, '  function viewDownload() {', '\n  }\n')
        self.assertIn('${kept}${anySaveCard(st)}', view)
        self.assertIn('nothing || returnFile ||', view)          # the kept card shows whenever a file waits
        kept = between(JS, "if (a === 'open-kept') {", 'return;\n    }')
        self.assertIn('if (returnFile) autoPackReturn(next);', kept)
        choose = between(JS, "if (a === 'choose-backup') {", "if (a === 'backup-slot')")
        self.assertIn('if (returnFile) autoPackReturn(next);', choose)

    def test_the_picker_doesnt_offer_to_open_the_waiting_file_again(self):
        pick = between(JS, '  function openLocal(titled = true) {', '<div class="local-recent"')
        self.assertIn(NEW[10], pick)
        dest = between(JS, 'function destBody(where)', 'Jailbroken PS5 with Garlic Manager')
        self.assertIn(NEW[9], dest)
        self.assertIn('fromHere({console: st.console}, st.localFrom)', dest)

    def test_every_new_text_in_14_languages_without_dashes(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            self.assertIn(text, JS)
            self.assertNotIn('—', text)
            for code, table in LANGS.items():
                self.assertTrue(table.get(text, '').strip(), (code, text[:40]))
                self.assertNotIn('—', table[text], code)
                self.assertNotIn('–', table[text], code)
                for name in ('Save Garage', 'PS5', 'GTA VI'):
                    if name in text:
                        self.assertIn(name, table[text], (code, name, text[:40]))

    def test_no_em_dash_in_the_new_code(self):
        for start, end in (('  const fromHere', '  // the Edit step for a file open on its own'),
                           ('  const keptFileCard', '  // the open download has saves but no edits saved')):
            self.assertNotIn('—', between(JS, start, end))
        self.assertNotIn('—', between((ROOT / 'engine' / 'app.py').read_text('utf-8'), 'FROM_DOWNLOAD =', 'def open_decrypted('))


if __name__ == '__main__':
    unittest.main()
