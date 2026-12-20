# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (branch importsend-160): a decrypted save from the GarlicSaves website, opened from a file, edited, then Send to
PS5.

Discord #general, 12 Dec 2026: the player decrypted their PS5 save with GarlicSaves, downloaded the decrypted save from
the GarlicSaves website, opened it in Save Garage (Open a save on this computer), edited it and pressed Send. Save Garage
"takes me to download screen" and seemed to ask to decrypt the file again.

What a send-back needs (engine/app.py): the PS5 takes a save back only in its own Data Transfer copy of the saves (a
download's lib/ and entry, import_slot), and the file goes into that save's decrypted folder (sce_sys/param.sfo and
chives.dat, job_recover), which is encrypted again for the download's PS5 account (encrypt_slot). A decrypted file, even
a GarlicSaves zip with its sce_sys, brings no Data Transfer copy, so one download from the PS5 is always needed. Since
1.56.0 a download decrypts its saves on demand, so the save the file goes into was usually not decrypted yet: the page
showed "Decrypting this save…" for a save nothing was decrypting, and putting the file in was refused with bad_slot
("That save isn't there any more").

Now: the page says what the file lacks and that the download keeps the edits; after the download the save the file goes
into is decrypted first and the file goes in by itself; the engine refuses a save not decrypted yet with its own code,
recover_not_decrypted, and starts its decrypt. Nothing goes to the network or a PS5."""
import email.message
import io
import json
import re
import shutil
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import nodescript  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}
SEL = 'a' * 24
WAITING, READY = 'sdimg_SAVEDATASARC0001', 'sdimg_sce_sdmemory'

NEW = (
    'Your edited save is safe on this computer.',
    'To put it on your PS5, Save Garage needs one download from your PS5 first. A decrypted save file, such as one from the GarlicSaves website, has only the save: the PS5 takes a save back only inside its own copy of your saves, which a download gives. The download doesn’t change your edits.',
    'Download from your PS5 below, or open an earlier download. Your file then replaces the same save there, or one you choose.',
    'Find your PS5 below. A recent download from it that wasn’t sent back opens by itself, and your file then replaces the same save there.',
    'Save Garage decrypts the PS5’s copy of this save first: your file goes inside it, so the PS5 takes it back. Your file and its edits stay as they are.',
    'Your file goes in as soon as this save is decrypted.',
    'Sending needs one download from your PS5: the PS5 takes a save back only inside its own copy of your saves. Without one, the next step makes it, and your edits stay as they are.',
    'That save of the download isn’t decrypted yet. Save Garage is decrypting it now. Your file and its edits stay as they are.',
    'That save is still being decrypted',
    'Wait until the save shows its mission name.',
    'Choose Use your file in this save again.',
)


def recover(name, data=b'JSAV', source='SARC0001'):
    """POST /api/recover-slot from this computer, the file as application/octet-stream: (HTTP status, answer)."""
    h = app.H.__new__(app.H)
    path = '/api/recover-slot?file=%s&source=%s&selectionId=%s' % (name, source, SEL)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'POST', 'HTTP/1.1'
    h.requestline = 'POST %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.headers['Content-Type'], h.headers['Content-Length'] = 'application/octet-stream', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    h.do_POST()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


class Engine(unittest.TestCase):
    def open_download(self):
        ready = {'file': READY, 'inner': 'memory.dat', 'dir': '/nowhere', 'modified': False}
        return {'console': CONSOLE, 'session': '/nowhere', 'selectionId': SEL, 'localEdit': False,
                'slots': [ready, app.waiting_slot(WAITING)]}

    def test_a_save_not_decrypted_yet_is_decrypted_first_not_bad_slot(self):
        with patch.dict(app.STATE, self.open_download()), patch.object(app.G, 'key', 'k' * 32), \
                patch.object(app, 'request_decrypt') as dec, patch.object(app, 'start_job') as start:
            status, answer = recover(WAITING)
        self.assertEqual((status, answer['error']), (409, 'recover_not_decrypted'))
        dec.assert_called_once_with(WAITING)                # its decrypt starts, as opening it on the page starts it
        start.assert_not_called()                           # nothing is put into a save that isn't there yet

    def test_a_save_that_isnt_in_the_download_is_still_bad_slot(self):
        with patch.dict(app.STATE, self.open_download()), patch.object(app.G, 'key', 'k' * 32), \
                patch.object(app, 'request_decrypt') as dec, patch.object(app, 'start_job') as start:
            status, answer = recover('sdimg_SAVEDATASARC0007', source='SARC0007')
        self.assertEqual((status, answer['error']), (409, 'bad_slot'))
        dec.assert_not_called()
        start.assert_not_called()

    def test_a_decrypted_save_still_starts_the_recover_job(self):
        with patch.dict(app.STATE, self.open_download()), patch.object(app.G, 'key', 'k' * 32), \
                patch.object(app, 'request_decrypt') as dec, patch.object(app, 'start_job', return_value=5) as start:
            status, answer = recover(READY, source='memory.dat')
        self.assertEqual((status, answer), (200, {'job': 5}))
        dec.assert_not_called()
        start.assert_called_once()

    def test_the_send_back_needs_the_download_a_file_cant_bring(self):
        """What the card says the file lacks is what the send-back reads: the download's Data Transfer library and entry
        (import_slot), and the target save's decrypted folder, which job_recover writes the file into."""
        import inspect
        imp = inspect.getsource(app.import_slot)
        self.assertIn("'poc.dt_local_saves', 'import', str(sess / 'lib'), str(STATE['entryId'])", imp)
        rec = inspect.getsource(app.job_recover)
        self.assertIn("validate_recovery(data, slot_bytes(slot))", rec)
        self.assertIn("(folder / slot['inner']).write_bytes(data)", rec)


class Page(unittest.TestCase):
    def test_the_note_says_what_is_missing_and_that_edits_are_kept(self):
        note = between(JS, '  const returnNote = () =>', '\n\n')
        for k in NEW[:4]:
            self.assertIn(k, note)
        self.assertNotIn('Your save is ready to send to your PS5.', note)   # it wasn't: a download was still needed
        dest = between(JS, 'function destBody(where)', 'Jailbroken PS5 with Garlic Manager')
        self.assertIn(NEW[6], dest)

    def test_the_error_has_its_card(self):
        self.assertIn("recover_not_decrypted: '%s'" % NEW[7], JS)
        self.assertIn("recover_not_decrypted: {tone: 'warn', title: '%s', why: ERR.recover_not_decrypted, steps: ['%s', '%s']}"
                      % (NEW[8], NEW[9], NEW[10]), JS)

    def test_a_save_being_decrypted_still_shows_where_the_file_goes(self):
        pending = between(JS, 'if (pendingDec(s) && !st.localEdit) return', '</section>`;')
        self.assertIn('${returnFile ? returnPanel(s) : \'\'}', pending)

    def test_every_new_text_in_14_languages_without_dashes(self):
        self.assertEqual(len(LANGS), 15)
        for code, table in LANGS.items():
            for k in NEW:
                self.assertIn(k, table, (code, k[:40]))
                self.assertTrue(table[k].strip(), (code, k[:40]))
                self.assertNotIn('—', table[k], code)
                self.assertNotIn('–', table[k], code)
                for name in ('Save Garage', 'GarlicSaves', 'PS5'):
                    if name in k:
                        self.assertIn(name, table[k], (code, name, k[:40]))
        for k in NEW:
            self.assertNotIn('—', k)

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_after_the_download_the_save_is_decrypted_then_the_file_goes_in(self):
        flow = between(JS, '  function autoPackReturn(st) {', '  // a decrypted file open on its own (localEdit)')
        panel = between(JS, '  function returnPanel(s) {', '\n  function viewConnect()')
        script = r'''
const S = {state: null, mainKey: 'x'}; const log = [];
let returnFile = {name: 'SARC0001'}, returnTarget = null, returnFrom = null, returnAwait = null, busy = false;
const running = () => busy; const mustSignIn = () => false; const otherPlatform = () => false;
const pendingDec = s => !!s?.decrypt; const slotOf = f => (S.state?.slots || []).find(s => s.file === f);
const decryptSlot = f => log.push(['decrypt', f]); const recoverIntoSlot = (file, slot, sel) => log.push(['recover', file.name, slot.file, sel]);
const renderMain = () => {}; const draftOf = () => ({}); const editCount = () => 0; const slotLabel = n => n; const esc = s => String(s);
const slotIdTag = () => ''; const missionName = () => 'M'; const noteTag = () => ''; const ic = () => ''; const jobBox = () => '';
const platTag = () => ''; const riskTag = () => ''; const journey = () => '';
const sortedSlots = st => st.slots || []; const slotTag = () => '';   // the card's own list of saves (sendpick-160)
''' + flow + panel + r'''
const st = dec => ({selectionId: 'sel1', hasSession: true, paired: true, localEdit: false, job: {status: 'idle'},
  slots: [{file: 'sdimg_sce_sdmemory', inner: 'memory.dat'}, {file: 'sdimg_SAVEDATASARC0001', inner: 'SARC0001', ...(dec ? {decrypt: dec} : {})}]});
const out = {};
// the download is done, the save the file goes into still waits: decrypted first, nothing put in yet
S.state = st('waiting');
out.packed = autoPackReturn(S.state); out.afterDownload = log.slice(); out.await = returnAwait; out.target = returnTarget;
out.panel = returnPanel(slotOf('sdimg_SAVEDATASARC0001'));
// it is being decrypted: still waiting
S.state = st('running'); returnAwaited(S.state); out.whileRunning = log.slice();
// decrypted: the file goes in, once
S.state = st(null); returnAwaited(S.state);
setTimeout(() => { out.done = log.slice(); out.awaitAfter = returnAwait; returnAwaited(S.state);
  setTimeout(() => { out.once = log.length;
    // a decrypted save goes in at once, as before
    log.length = 0; S.state = st(null); out.direct = autoPackReturn(S.state); out.directLog = log.slice();
    // a save that can't be read (state.skipped) or a cancel forgets the wait
    returnAwait = 'sdimg_SAVEDATASARC0001'; S.state = {...st(null), slots: [{file: 'sdimg_sce_sdmemory', inner: 'memory.dat'}]};
    returnAwaited(S.state); out.gone = returnAwait;
    console.log(JSON.stringify(out)); }, 5); }, 5);
'''
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertTrue(o['packed'])
        self.assertEqual(o['afterDownload'], [['decrypt', 'sdimg_SAVEDATASARC0001']])
        self.assertEqual((o['await'], o['target']), ('sdimg_SAVEDATASARC0001', 'sdimg_SAVEDATASARC0001'))
        self.assertIn(NEW[4], o['panel'])
        self.assertIn(NEW[5], o['panel'])
        self.assertRegex(o['panel'], r'data-act="attach-local" disabled')
        self.assertEqual(o['whileRunning'], o['afterDownload'])
        self.assertEqual(o['done'][-1], ['recover', 'SARC0001', 'sdimg_SAVEDATASARC0001', 'sel1'])
        self.assertIsNone(o['awaitAfter'])
        self.assertEqual(o['once'], 2)
        self.assertTrue(o['direct'])
        self.assertEqual(o['directLog'], [['recover', 'SARC0001', 'sdimg_SAVEDATASARC0001', 'sel1']])
        self.assertIsNone(o['gone'])

    def test_choosing_a_save_not_decrypted_yet_decrypts_it_first(self):
        attach = between(JS, "if (a === 'attach-local' && returnFile) {", "if (a === 'download')")
        self.assertIn('if (target && pendingDec(target)) { returnWait(target.file); return; }', attach)
        shown = between(JS, 'if (returnFile && !st.localEdit && sig !== S.returnSession) {', 'S.state = st;')
        self.assertIn('setTimeout(() => decryptSlot(t.file), 0)', shown)
        self.assertRegex(JS, r"a === 'return-cancel'\) \{[^}]*returnAwait = null")

    def test_no_em_dash_in_the_new_code(self):
        flow = between(JS, '  function autoPackReturn(st) {', '  // a decrypted file open on its own (localEdit)')
        self.assertNotIn('—', flow)
        self.assertNotIn('—', between(JS, '  const returnNote = () =>', '\n\n'))


if __name__ == '__main__':
    unittest.main()
