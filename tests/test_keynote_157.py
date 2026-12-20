# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.0 (branch keynote-157, GitHub #295 and #290, lilhooka, the Mac zip of 1.56.0): the send-back page kept saying
"GarlicSaves' key service is slow or busy" while Show details said Save Garage's backup key service had answered in
1.2 s; the PS5 then read the save list and stopped at File 0 of 8 because a GTA VI save was still on it (CE-120064-3),
and the card that said so went again when the PS5 connected once more. The player and support read it as a GarlicSaves
outage.

- job.keyBusy is set by any key line that isn't GarlicSaves' own answer in time (app.key_line), the backup's or the
  pool's answer too, and only a file that moves clears it. The page now reads where the keys came from in the relay's
  lines (garlic.Derivation's summary): once they are in, the busy note goes (a backup or pool source says so), and none
  of it shows after the PS5 has moved past connecting. Show details says the key source in plain words.
- The PS5's refusal after it read the save list (a GTA VI save still on it) stays the current problem when the PS5
  connects again (the engine clears job.hint then), until a file moves, a newer hint takes over or another job starts;
  when the send then ends waiting, it stays above the error.

The page's logic runs in node with the rest of the page stubbed; the key lines come from the real garlic.Derivation."""
import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import garlic  # noqa: E402
import nodescript  # noqa: E402

UI = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
WORDS = ('The PS5 stopped like this earlier in this send, and nothing has been sent since, so this is most likely still the problem.',
         'Keys came from Save Garage’s backup service, so GarlicSaves being busy doesn’t hold up this send.',
         'Keys came from a community console in the Save Garage pool, so GarlicSaves being busy doesn’t hold up this send.',
         'Transfer keys came from GarlicSaves in {0} s.', 'Transfer keys came from Save Garage’s backup service in {0} s.',
         'Transfer keys came from a community console in the Save Garage pool in {0} s.',
         'Transfer keys came from your own PS5 in {0} s.', 'No transfer keys yet for this try.')
SLOW = 'GarlicSaves’ key service is slow or busy right now'


def block(start, end):
    a = UI.index(start)
    return UI[a:UI.index(end, a)]


def page_block():
    """NO_FILES, uploadNoFilesHelp and the key and refusal helpers after it."""
    return block('  const NO_FILES = [', '  // the upload has sat at "PS5 connected"')


def key_line(by=None, secs=1.2, answered=True, first=False, late=None):
    """A real key line of the relay's (garlic.Derivation's summary)."""
    d = garlic.Derivation()
    d.requests = 1
    if by:
        d.by_local, d.by_first = True, first
        d.local_name = {'backup': 'the Save Garage relay', 'pool': 'a community console in the Save Garage pool',
                        'own': 'the local worker'}[by]
    if answered is not None:
        d.answered, d.seconds = answered, secs
    else:
        d.statuses = {1: 'queued'}
        d.seconds = secs
    return d.summary(late)


class Page(unittest.TestCase):

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_in_node(self):
        lines = {
            'hedge': 'Key service: no keys from GarlicSaves after 6 s, so the Save Garage relay is asked too',
            'backup': key_line('backup', 1.2), 'pool': key_line('pool', 2.4), 'own': key_line('own', 0.4, first=True),
            'garlic': key_line(None, 1.8), 'late': key_line(None, 31.0, late=30),
            'noWorker': key_line(None, 30.0, answered=None),
        }
        self.assertTrue(lines['backup'].startswith("Key service: Save Garage's backup key service answered in 1.2 s"), lines['backup'])
        self.assertTrue(lines['late'].startswith('Key service: answered too late'), lines['late'])
        script = r'''
const S = {}; const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'); const ic = n => `<i data-ic="${n}"></i>`;
const AFTER_DELETE = 'after delete'; const PS5_TRANSFER = 'transfer path';
const helpLink = () => '<a>More help</a>'; const guideLink = () => '';
const L = JSON.parse(process.argv[1]);
''' + page_block() + r'''
const out = {};
const log = (...ks) => ks.map(k => ({t: 0, m: L[k] || k}));
const up = (extra) => ({id: 7, kind: 'upload', status: 'running', stage: 'console_connected', keyBusy: true, log: log('Starting', 'hedge'), ...extra});
// GarlicSaves slow, the backup asked too, no keys yet: the busy note, and Show details says none yet
out.waiting = sendKeyNotes(up(), null); out.waitingLine = keySourceLine(up());
// lilhooka: the backup answered in 1.2 s, keyBusy still set by the engine: no busy note, the source instead
let j = up({log: log('Starting', 'hedge', 'backup')});
out.backup = sendKeyNotes(j, null); out.backupLine = keySourceLine(j); out.backupKeys = sendKeys(j);
j = up({log: log('hedge', 'pool')}); out.pool = sendKeyNotes(j, null); out.poolLine = keySourceLine(j);
j = up({log: log('own'), keyBusy: false}); out.own = sendKeyNotes(j, null); out.ownLine = keySourceLine(j);
j = up({log: log('garlic'), keyBusy: false}); out.garlic = sendKeyNotes(j, null); out.garlicLine = keySourceLine(j);
// GarlicSaves' late answer is no answer; a newer try that hasn't got keys brings the note back
j = up({log: log('late')}); out.late = sendKeyNotes(j, null); out.lateKeys = sendKeys(j);
j = up({log: log('backup', 'Later line', 'noWorker')}); out.again = sendKeyNotes(j, null);
// later stages never show it, nor while a refusal is the problem
out.transferring = sendKeyNotes(up({stage: 'transferring', progress: {files: 0, total: 8}}), null);
out.receipts = sendKeyNotes(up({stage: 'waiting_receipts'}), null);
out.underRefusal = sendKeyNotes(up(), {hint: 'upload_save_on_ps5'});
// a download's "other key sources" note is as before; no key line for other jobs
out.download = sendKeyNotes({kind: 'download', status: 'running', stage: 'downloading', keyNote: 'sources', log: log('backup')}, null);
out.downloadLine = keySourceLine({kind: 'download', log: log('backup')});
out.noKeysYet = keySourceLine(up({log: log('Starting')}));

// the refusal: the PS5 read the save list and stopped (hint), then connected again (hint cleared by the engine)
const seq = [];
const step = job => { trackRefusal(job); const r = sendRefusal(job); seq.push(r ? {hint: r.hint, again: !!r.again, ended: !!r.ended,
  html: uploadNoFilesHelp(r.hint, r)} : null); };
step(up({stage: 'waiting_console'}));
step(up({stage: 'waiting_console', hint: 'upload_save_on_ps5', log: log('backup')}));
step(up({stage: 'console_connected', hint: null, log: log('backup')}));          // the PS5 connects again
step(up({stage: 'waiting_console', hint: null, progress: {files: 0, total: 8}}));
out.reconnect = seq.slice();
// it ends waiting: the card stays above the error, without "it waits for the PS5"
step({id: 7, kind: 'upload', status: 'error', stage: 'waiting_console', error: {code: 'upload_stalled'}});
out.ended = seq[seq.length - 1];
// a new send starts: gone
step({id: 8, kind: 'upload', status: 'running', stage: 'waiting_console', hint: null});
out.newSend = seq[seq.length - 1];
// a refusal, then the save was deleted and files move: gone
seq.length = 0;
step({id: 9, kind: 'upload', status: 'running', stage: 'waiting_console', hint: 'upload_overwrite_rejected'});
step({id: 9, kind: 'upload', status: 'running', stage: 'console_connected', hint: null});
step({id: 9, kind: 'upload', status: 'running', stage: 'transferring', hint: null, progress: {files: 1, total: 8}});
step({id: 9, kind: 'upload', status: 'running', stage: 'console_connected', hint: null});
out.moved = seq.slice();
// a close before the save list says less: it goes with its hint, as before
seq.length = 0;
step({id: 13, kind: 'upload', status: 'running', stage: 'waiting_console', hint: 'upload_no_files_yet'});
step({id: 13, kind: 'upload', status: 'running', stage: 'console_connected', hint: null});
out.weak = seq.slice();
// a newer (network) hint takes over from a kept refusal
seq.length = 0;
step({id: 14, kind: 'upload', status: 'running', stage: 'waiting_console', hint: 'upload_save_on_ps5'});
step({id: 14, kind: 'upload', status: 'running', stage: 'waiting_console', hint: {code: 'ipv6_data_unreached'}});
step({id: 14, kind: 'upload', status: 'running', stage: 'console_connected', hint: null});
out.network = seq.slice();
// a cancelled send doesn't keep it
step({id: 10, kind: 'upload', status: 'running', stage: 'waiting_console', hint: 'upload_save_on_ps5'});
step({id: 10, kind: 'upload', status: 'error', stage: 'waiting_console', error: {code: 'cancelled'}});
out.cancelled = seq[seq.length - 1];
// another job kind clears the memory
step({id: 11, kind: 'upload', status: 'running', stage: 'waiting_console', hint: 'upload_save_on_ps5'});
step({id: 12, kind: 'patch', status: 'running', stage: 'patching'});
out.otherJob = [seq[seq.length - 1], S.noFiles];
console.log(JSON.stringify(out));
'''
        r = nodescript.run(['node', '-e', script, json.dumps(lines)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        # the keys
        self.assertIn(SLOW, o['waiting'])
        self.assertIn('No transfer keys yet for this try.', o['waitingLine'])
        self.assertNotIn(SLOW, o['backup'])
        self.assertIn('Keys came from Save Garage’s backup service, so GarlicSaves being busy doesn’t hold up this send.', o['backup'])
        self.assertIn('Transfer keys came from Save Garage’s backup service in 1.2 s.', o['backupLine'])
        self.assertEqual(o['backupKeys'], {'by': 'backup', 'secs': 1.2})
        self.assertNotIn(SLOW, o['pool'])
        self.assertIn('Keys came from a community console in the Save Garage pool', o['pool'])
        self.assertIn('Transfer keys came from a community console in the Save Garage pool in 2.4 s.', o['poolLine'])
        self.assertEqual(o['own'], '')
        self.assertIn('Transfer keys came from your own PS5 in 0.4 s.', o['ownLine'])
        self.assertEqual(o['garlic'], '')
        self.assertIn('Transfer keys came from GarlicSaves in 1.8 s.', o['garlicLine'])
        self.assertIn(SLOW, o['late'])
        self.assertEqual(o['lateKeys'], {'by': None})
        self.assertIn(SLOW, o['again'])
        for k in ('transferring', 'receipts', 'underRefusal'):
            self.assertEqual(o[k].strip(), '', k)
        self.assertIn('other key sources first', o['download'])
        self.assertEqual(o['downloadLine'], '')
        self.assertEqual(o['noKeysYet'], '')
        # the refusal stays after the PS5 connects again
        first, kept, kept2 = o['reconnect'][1:]
        self.assertIsNone(o['reconnect'][0])
        self.assertEqual((first['hint'], first['again']), ('upload_save_on_ps5', False))
        for c in (kept, kept2):
            self.assertEqual((c['hint'], c['again'], c['ended']), ('upload_save_on_ps5', True, False))
            for w in ('The PS5 didn’t take the save', 'CE-120064-3', 'Delete the GTA VI save on the PS5.',
                      'Start Data Transfer on the PS5 again and pick Save Garage.', 'Keep this page open: it waits for the PS5.', WORDS[0]):
                self.assertIn(w, c['html'])
        self.assertNotIn(WORDS[0], first['html'])
        self.assertEqual((o['ended']['ended'], o['ended']['again']), (True, True))
        self.assertIn('Delete the GTA VI save on the PS5.', o['ended']['html'])
        self.assertNotIn('Keep this page open: it waits for the PS5.', o['ended']['html'])
        self.assertIsNone(o['newSend'])
        self.assertEqual([x and x['hint'] for x in o['moved']], ['upload_overwrite_rejected', 'upload_overwrite_rejected', None, None])
        self.assertIn('Turn off “Try replacing without deleting the save on the PS5”', o['moved'][1]['html'])
        self.assertEqual([x and x['hint'] for x in o['weak']], ['upload_no_files_yet', None])
        self.assertEqual(o['network'][1:], [None, None])
        self.assertIsNone(o['cancelled'])
        self.assertEqual(o['otherJob'], [None, None])

    def test_the_page_uses_them(self):
        render = block('  function renderJob() {', '\n  }\n')
        self.assertIn('const refusal = sendRefusal(job), noFiles = !!refusal;', render)
        self.assertIn("${noFiles ? uploadNoFilesHelp(refusal.hint, refusal) : ''}", render)
        self.assertIn('${sendKeyNotes(job, refusal)}', render)
        self.assertNotIn('job.keyBusy', render)                                  # only through sendKeyNotes
        self.assertIn('uploadNoFilesHelp(refusal.hint, refusal)}</div>` : \'\')\n            + jobProblem(', render)
        self.assertIn('${keySourceLine(job)}<pre', block('  const logBlock = job =>', '\n'))
        self.assertIn('trackRefusal(job);\n    trackStall(job);', UI)
        self.assertIn('S.noFiles?.id === job.id) S.stall = null', UI)         # the network checklist waits behind it
        self.assertIn('keyBusyCard(keyBlock(st), true)', UI)
        # 1.60.0 (sendkeys-160): not while the send-back waits before its PS5 step, whose own box says why
        self.assertIn("uploading && job.stage !== 'key_gate' && keyBlock(st) && !sendKeys(job)?.by && !sendRefusal(job) ? keyBusyCard(keyBlock(st), true)", UI)
        self.assertEqual(UI.count(SLOW), 1)

    def test_words_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for w in WORDS:
            self.assertIn(w, UI)
            for code, d in LANGS.items():
                self.assertTrue(d.get(w), (code, w))
                self.assertNotIn('—', d[w], code)
                self.assertEqual('{0}' in w, '{0}' in d[w], (code, w))
        self.assertNotIn('—', page_block())


if __name__ == '__main__':
    unittest.main()
