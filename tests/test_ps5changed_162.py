# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""ps5changed-162 (GitHub #445, wilksyae): players play GTA VI on the PS5 during a long decrypt wait.

  * A PS5 send-back can't tell that the game saved after the download. Unlike Xbox (xbox_cloud_changed, from the
    cloud's own list), on a send-back the PS5 only asks Save Garage for its catalogue, the save files and their headers
    (vendor/poc/dt_source.py serve_data: 0xB2 types 1, 2 and 3, 0xB5 registry reads) and sends nothing about the save it
    holds now. So the waiting and decrypting cards and the Send back step say not to play GTA VI on the PS5 until the
    edited save is back, and Send back says when the download was made (state.snapshot.date). No step to tick.
  * "You can close Save Garage" on a waiting card read as "nothing to lose by closing": closing gives up the place in
    the wait. Waiting cards say so (the Save Garage line keeps it 5 minutes, saveline.RESUME_FOR); failure cards, which
    wait on nothing, keep the old line. All in 14 languages."""
import json
import pathlib
import re
import shutil
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
CLOSE = 'You can close Save Garage. Your PS5 save is untouched, and your download stays on this PC.'
CLOSE_WAIT = ('You can close Save Garage safely, nothing is lost: your PS5 save is untouched and your download stays on '
              'this PC. But you’ll lose your place in the wait and have to start it again.')
CLOSE_LINE = ('You can close Save Garage safely, nothing is lost: your PS5 save is untouched and your download stays on '
              'this PC. Your place in the line is kept for {0} minutes after you close it, then you have to start the wait '
              'again.')
NO_PLAY = ('Don’t play GTA VI on the PS5 until your edited save is back: anything you save in the game meanwhile gets '
           'replaced.')
FROM = 'Your save is from the download of'
SINCE = 'If you played GTA VI on the PS5 since then, that progress will be replaced.'
KEYS = (CLOSE_WAIT, CLOSE_LINE, NO_PLAY, FROM, SINCE)


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


def node(script):
    if not shutil.which('node'):
        raise unittest.SkipTest('node not installed')
    out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)


STUBS = r"""
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
let S = {state: null}, XBOX = false, HERE = true;
const xboxUI = () => XBOX, onThisComputer = () => HERE;
const when = id => `<span class="when" data-no-i18n data-when="${esc(id)}">D</span>`;
"""
BLOCK = between('  const CLOSE_OK =', '\n  // Save edits under way, in the bar')


class WaitingCards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = node(STUBS + BLOCK + r"""
const st = (more) => ({hasSession: true, localEdit: false, ...more});
const both = (job, failed, state) => { S.state = state || st(); return {close: closeOk(job, failed), play: failed ? '' : noPlay(job)}; };
const out = {
  decrypting: both({kind: 'download', stage: 'decrypting'}),
  crypto: both({kind: 'download', stage: 'decrypting', crypto: {f: {status: 'queued'}}}),
  decryptLine: both({kind: 'download', stage: 'line_wait', line: {lane: 'crypto', state: 'waiting'}}),
  lineAdmitted: both({kind: 'download', stage: 'decrypting', line: {lane: 'crypto', state: 'admitted'}, crypto: {f: {}}}),
  transferLine: both({kind: 'download', stage: 'line_wait', line: {lane: 'transfer'}}),
  downloading: both({kind: 'download', stage: 'downloading'}),
  decryptFailed: both({kind: 'download', error: {code: 'decrypt_failed'}}, true),
  saveQueue: both({kind: 'patch', queue: {}}),
  saveLine: both({kind: 'patch', line: {lane: 'crypto', state: 'waiting'}}),
  saveFailed: both({kind: 'patch', error: {code: 'garlic_unavailable'}}, true),
  prep: both({kind: 'send-prep', crypto: {f: {}}}),
  sendBack: both({kind: 'upload', crypto: {f: {}}, line: {lane: 'transfer'}}),
  pairing: both({kind: 'pair', queue: {}}),
  fileOnItsOwn: both({kind: 'patch', crypto: {f: {}}}, false, st({localEdit: true})),
  xboxCloud: both({kind: 'patch', crypto: {f: {}}}, false, st({xboxCloudSession: true})),
};
XBOX = true; out.xbox = both({kind: 'patch', crypto: {f: {}}}); XBOX = false;
HERE = false; out.phone = both({kind: 'patch', crypto: {f: {}}}); HERE = true;
S.state = st();
out.slotWait = {close: closeOkSlot({file: 'a', decrypt: 'running'}), play: noPlaySlot({file: 'a', decrypt: 'running'})};
out.slotFailed = {close: closeOkSlot({file: 'a', decrypt: 'failed'}), play: noPlaySlot({file: 'a', decrypt: 'failed'})};
out.slotXbox = {close: closeOkSlot({file: 'a', xboxContainer: 'c'}), play: noPlaySlot({file: 'a', xboxContainer: 'c'})};
HERE = false; out.slotPhone = {close: closeOkSlot({file: 'a'}), play: noPlaySlot({file: 'a'})}; HERE = true;
console.log(JSON.stringify(out));""")

    def line(self, text, cls='close-ok'):
        return '<p class="note %s">%s</p>' % (cls, text.replace('{0}', '5'))

    def test_a_waiting_card_says_the_place_goes(self):
        for k in ('decrypting', 'crypto', 'lineAdmitted', 'saveQueue', 'prep'):
            self.assertEqual(self.out[k]['close'], self.line(CLOSE_WAIT), k)
        self.assertEqual(self.out['slotWait']['close'], self.line(CLOSE_WAIT))

    def test_the_line_keeps_it_five_minutes(self):
        for k in ('decryptLine', 'saveLine'):
            self.assertEqual(self.out[k]['close'], self.line(CLOSE_LINE), k)
        import saveline
        self.assertEqual(saveline.RESUME_FOR, 300)          # 5 minutes, as the line's own card says too
        self.assertIn('  const LINE_KEEPS = 5; ', JS)
        self.assertIn('Your place is kept, even if you restart Save Garage within 5 minutes.', JS)

    def test_a_failure_card_keeps_the_old_line(self):
        for k in ('decryptFailed', 'saveFailed'):
            self.assertEqual(self.out[k]['close'], self.line(CLOSE), k)
        self.assertEqual(self.out['slotFailed']['close'], self.line(CLOSE))

    def test_dont_play_on_every_waiting_card(self):
        for k in ('decrypting', 'crypto', 'decryptLine', 'lineAdmitted', 'saveQueue', 'saveLine', 'prep', 'phone'):
            self.assertEqual(self.out[k]['play'], self.line(NO_PLAY, 'no-play'), k)
        self.assertEqual(self.out['slotWait']['play'], self.line(NO_PLAY, 'no-play'))
        self.assertEqual(self.out['slotPhone']['play'], self.line(NO_PLAY, 'no-play'))    # on the phone too

    def test_neither_where_it_isnt_so(self):
        for k in ('transferLine', 'downloading', 'sendBack', 'pairing', 'fileOnItsOwn', 'xboxCloud', 'xbox'):
            self.assertEqual(self.out[k], {'close': '', 'play': ''}, k)
        self.assertEqual(self.out['phone']['close'], '')                  # closing is about this computer only
        self.assertEqual(self.out['slotPhone']['close'], '')
        self.assertEqual(self.out['slotFailed']['play'], '')
        self.assertEqual(self.out['slotXbox'], {'close': '', 'play': ''})

    def test_wired(self):
        for s in ('            ${cryptoLines(job)}\n            ${closeOk(job)}\n            ${noPlay(job)}\n',     # the job box
                  '${cryptoLines(job)}${closeOk(job)}<div class="detail">${stageList(job)}</div>${noPlay(job)}`;',   # Save edits, in the bar
                  "${s.decryptStale ? `<div class=\"row\">${retry}</div>` : ''}${closeOkSlot(s)}${noPlaySlot(s)}`;",
                  '      ${retry}</p>${closeOkSlot(s)}${noPlaySlot(s)}`;',
                  "    return loading('Decrypting this save…') + closeOkSlot(s) + noPlaySlot(s);",
                  "|' + (job.error?.code || ''))\n            + closeOk(job, true);",
                  "      + closeOk({kind: 'patch', error: err}, true);"):
            self.assertIn(s, JS)


class SendBack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = node(STUBS + BLOCK + between('  function sendSinceNote(', '  function snapshotNote(') + r"""
const st = (more) => ({hasSession: true, localEdit: false, snapshot: {date: '20261214-140215'}, ...more});
const out = {dated: sendSinceNote(st()), undated: sendSinceNote(st({snapshot: null})), file: sendSinceNote(st({localEdit: true})),
  none: sendSinceNote(st({hasSession: false})), cloud: sendSinceNote(st({xboxCloudSession: true}))};
XBOX = true; out.xbox = sendSinceNote(st()); XBOX = false;
console.log(JSON.stringify(out));""")

    def test_says_not_to_play_and_when_the_download_was(self):
        h = self.out['dated']
        self.assertIn('class="callout warn ps5-since" role="note"', h)
        self.assertIn('<strong>%s</strong>' % NO_PLAY, h)
        self.assertIn('<p><span>%s</span> <span class="when" data-no-i18n data-when="20261214-140215">D</span></p>' % FROM, h)
        self.assertIn('<p>%s</p>' % SINCE, h)

    def test_without_a_date_only_the_line(self):
        h = self.out['undated']
        self.assertIn(NO_PLAY, h)
        self.assertNotIn(FROM, h)
        self.assertNotIn(SINCE, h)

    def test_only_for_a_ps5_download(self):
        for k in ('file', 'none', 'cloud', 'xbox'):
            self.assertEqual(self.out[k], '', k)

    def test_on_the_step_before_the_delete_step_and_nothing_to_tick(self):
        view = between('  function viewSend() {', '  // under the job box: the network checklist')
        self.assertIn("        ${uploading ? '' : sendSinceNote(st)}\n        ${uploading ? '' : prepCard(st, job, target)}\n", view)
        self.assertLess(view.index('sendSinceNote(st)'), view.index('I deleted the GTA VI save on my PS5'))
        note = between('  function sendSinceNote(', '  function snapshotNote(')
        self.assertNotIn('<input', note)                    # a note, not a step: sendReady is unchanged

    def test_the_date_is_the_download_folder(self):
        # state.snapshot.date is the open download's folder name, made when the download starts (job_download)
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("s['snapshot'] = {'date': snapshot.name,", src)
        self.assertIn("sess = (console_dir() / 'sessions') / time.strftime('%Y%m%d-%H%M%S', time.localtime(timestamp))", src)


class Ps5SaysNothing(unittest.TestCase):
    """Why there is no PS5 check like xbox_cloud_changed: on a send-back the PS5 asks, Save Garage answers."""

    def test_the_send_tool_only_answers_requests(self):
        src = (ROOT / 'vendor' / 'poc' / 'dt_source.py').read_text('utf-8')
        data = src[src.index('def serve_data('):src.index('def open_data_listener(')]
        # what the PS5 sends on the data connection: requests with a small body (a file type and id, a registry key)
        self.assertIn('file_type = struct.unpack_from("<I", body, 0)[0]', data)
        self.assertIn('metadata = Path(METADATA_PATH).read_bytes()', data)     # the catalogue goes TO the PS5
        self.assertNotIn('write_bytes', data)
        self.assertNotIn('open(', data)


class Words(unittest.TestCase):
    def test_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text('utf-8'))
            for k in KEYS:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn('—', d[k], (code, k))
                self.assertNotIn('–', d[k], (code, k))
                self.assertEqual(sorted(re.findall(r'\{\d\}', k)), sorted(re.findall(r'\{\d\}', d[k])), (code, k))
                for name in ('Save Garage', 'PS5', 'GTA VI'):
                    self.assertLessEqual(name in k, name in d[k], (code, name, k))
            self.assertTrue(d.get(CLOSE), code)                 # the failure cards' line stays translated
        self.assertEqual(len(list((ROOT / 'ui' / 'i18n').glob('*.json'))), 15)

    def test_the_page_says_them(self):
        page = JS.replace('kept for ${LINE_KEEPS} minutes', 'kept for {0} minutes')
        for k in KEYS:
            self.assertIn(k, page)

    def test_no_em_dash_in_the_new_code(self):
        for a, b in (('  const CLOSE_OK =', '  // Save edits under way'), ('  // ps5changed-162', '  function snapshotNote(')):
            self.assertNotIn('—', between(a, b))


if __name__ == '__main__':
    unittest.main()
