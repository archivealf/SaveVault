"""Restore an older save on Xbox, 1.58.0 (Discord thread 1580834813580021770, Xbox).

A player wanted an older Xbox save back and couldn't find how (they found the PS5's earlier downloads). In the Xbox
download folder they found numbered folders and files (containers/0001, containers/0015, atoms/0000.bin: the cloud's
containers, one per save slot, not backups of different times), couldn't tell which was newest, and opening one gave
"That file can't be opened here". Now:
- the Download step has Restore an older save: every download of this account kept on this PC, and the backup each
  send or restore made of the cloud first, newest first ("Newest" on the first), each save with its slot (Manual save
  4, Autosave), mission title, completion, the time the game saved it and its own name and note; the folder and the
  cloud's container names only under Show details;
- the ticked saves of one go back on the Xbox as a restore (the backup checked again, a fresh backup first, read back);
- a part of an Xbox download opened as a file (a Save Game Header, manifest.raw.json, a settings container) says what
  it is (xbox_download_part) and points to Restore an older save.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
import io
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import test_problem_cards as PC                           # noqa: E402
import nodescript                                         # noqa: E402
import app                                                # noqa: E402
import platforms as P                                     # noqa: E402
import xboxsave as X                                      # noqa: E402
from xbox_cloud import backup                             # noqa: E402
from xbox_cloud.common import ToolError, write_json, read_json   # noqa: E402
from xbox_cloud.errors import CodedError                  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
XB = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
MOD = 'SARC0003,savedGame'


class Kept(unittest.TestCase):
    setUp, tearDown = TX.CloudRoundTrips.setUp, TX.CloudRoundTrips.tearDown
    change_moderate_save = TX.CloudRoundTrips.change_moderate_save

    def write_cloud(self, name, cash, percent):
        """The game saving the slot again on the Xbox: a new Save Game Data in the cloud."""
        st = self.c.storage
        raw = X.encode(TX.story_jsav(cash), TX.template(X.XBOX, slot=name.split(',')[0], percent=percent), TX.KEYS)
        st.add(name, {X.BLOB_DATA: raw, X.BLOB_HEADER: X.save_game_header(raw), 'unknown': b'untouched'})
        return raw

    def cloud_data(self, name):
        st = self.c.storage
        return st.objects[next(a['atom'] for a in st.entries[name]['atoms'] if a['name'] == X.BLOB_DATA)]

    def test_every_download_newest_first_with_its_saves(self):
        self.c.download(); old = self.c.batch
        self.write_cloud(MOD, 30, 61.5)
        self.c.download(); new = self.c.batch
        h = self.c.history()
        self.assertEqual(h['others'], 0)
        self.assertEqual([b['id'] for b in h['backups']], ['d-' + new.name, 'd-' + old.name])
        self.assertEqual([b['newest'] for b in h['backups']], [True, False])
        self.assertEqual([b['open'] for b in h['backups']], [True, False])
        first = h['backups'][0]
        self.assertEqual(first['kind'], 'download')
        self.assertEqual(first['folder'], str(new))
        self.assertEqual({s['slot'] for s in first['saves']}, {'SARC0003', 'SARC0015'})
        mod = next(s for s in first['saves'] if s['slot'] == 'SARC0003')
        self.assertEqual((mod['container'], mod['percent'], mod['note']), (MOD, 61.5, None))
        self.assertTrue(mod['title'] and mod['savedAt'])
        older = next(s for s in h['backups'][1]['saves'] if s['slot'] == 'SARC0003')
        self.assertEqual(older['percent'], 53.46)               # each backup's own save, as the game wrote it

    def test_the_saves_own_name_and_note(self):
        self.c.download()
        key = app.slotnotes.key_for('xbox', '1000', 'SARC0003')
        app.note_store().put(key, 'Before the heist', 'all cars kept')
        mod = next(s for s in self.c.history()['backups'][0]['saves'] if s['slot'] == 'SARC0003')
        self.assertEqual(mod['note'], {'name': 'Before the heist', 'note': 'all cars kept'})
        # the same key the editor gives the save (open_editor), so a name given there shows here
        self.c.open_editor()
        self.assertIn(key, [s['noteKey'] for s in app.STATE['slots']])

    def test_only_story_saves_and_complete_backups(self):
        self.c.storage.add('Settings,savedGame', {'settings': b'{"volume": 3}'})
        self.c.download()
        broken = self.c.root / 'downloads' / '2026-01-01_00-00-00_000000'
        (broken / 'containers').mkdir(parents=True)            # a download that never finished: no backup.json
        h = self.c.history()
        self.assertEqual(len(h['backups']), 1)
        self.assertNotIn('Settings,savedGame', [s['container'] for s in h['backups'][0]['saves']])

    def test_other_accounts_are_counted_not_listed(self):
        self.c.download()
        self.c.batch = None
        other = self.c.root / 'downloads' / '2026-01-01_00-00-00_000000'
        shutil.copytree(sorted((self.c.root / 'downloads').iterdir())[-1], other)
        b = read_json(other / 'backup.json')
        b['target']['xuid'] = '2000'
        (other / 'backup.json').write_text(json.dumps(b), 'utf-8')
        self.c.identity = {'gamertag': 'Tester', 'xuid': '1000'}
        h = self.c.history()
        self.assertEqual((len(h['backups']), h['others']), (1, 1))
        self.c.identity = {'gamertag': 'Other', 'xuid': '2000'}
        h = self.c.history()
        self.assertEqual((len(h['backups']), h['others']), (1, 1))
        self.assertEqual(h['backups'][0]['id'], 'd-' + other.name)

    def test_the_list_is_read_again_when_a_backup_changes(self):
        self.c.download()
        self.assertEqual(len(self.c.history()['backups'][0]['saves']), 2)
        b = read_json(self.c.batch / 'backup.json')
        b['containers'] = [c for c in b['containers'] if c['container']['fileName'] != MOD]
        (self.c.batch / 'backup.json').write_text(json.dumps(b, indent=1), 'utf-8')
        self.assertEqual([s['slot'] for s in self.c.history()['backups'][0]['saves']], ['SARC0015'])

    def test_sends_and_restores_keep_their_backup_in_the_list(self):
        self.change_moderate_save()
        self.c.upload()
        kinds = [b['kind'] for b in self.c.history()['backups']]
        self.assertIn('before-send', kinds)
        sent = next(b for b in self.c.history()['backups'] if b['kind'] == 'download' and b['open'])
        self.assertTrue(sent['sent'])
        self.assertFalse(sent['restore'])

    def test_an_older_save_goes_back(self):
        self.c.download(); old = self.c.batch
        original = self.cloud_data(MOD)
        self.write_cloud(MOD, 30, 61.5)                          # played on: a newer save in the slot
        self.c.download()
        untouched = self.cloud_data('SARC0015,savedGame')
        self.c.put_back('d-' + old.name, [MOD])
        self.assertEqual(self.c.transfer['status'], 'verified')
        self.assertEqual(self.c.transfer['putBack'], 'd-' + old.name)
        self.assertTrue(self.c.transfer['restore'])
        self.assertEqual(self.cloud_data(MOD), original)
        self.assertEqual(self.cloud_data('SARC0015,savedGame'), untouched)
        self.assertEqual(self.c.storage.writes, [MOD])
        self.assertFalse(self.c.storage.locked)
        self.assertTrue(self.c.public()['canRestore'])             # Restore backup undoes it
        h = self.c.history()['backups']
        self.assertEqual(h[0]['kind'], 'download')                 # the cloud read back is the download now
        self.assertTrue(h[0]['newest'] and h[0]['open'] and h[0]['restore'])
        self.assertIn('before-restore', [b['kind'] for b in h])
        # and Restore backup puts the newer save back
        newer = next(b for b in h if b['kind'] == 'before-restore')
        self.assertEqual(next(s for s in newer['saves'] if s['slot'] == 'SARC0003')['percent'], 61.5)
        self.c.upload(restore=True)
        self.assertEqual(X.parse_header(self.cloud_data(MOD)).percent, 61.5)

    def test_refusals_write_nothing(self):
        self.c.download(); folder = self.c.batch
        for ident, names, code in (('../downloads', [MOD], 'xbox_no_such_backup'), ('d-2026-01-01_00-00-00_000000', [MOD], 'xbox_no_such_backup'),
                                   ('t-' + '0' * 32, [MOD], 'xbox_no_such_backup'), (None, [MOD], 'xbox_no_such_backup'),
                                   ('d-' + folder.name, [], 'xbox_no_such_slot'), ('d-' + folder.name, ['Settings,savedGame'], 'xbox_no_such_slot'),
                                   ('d-' + folder.name, MOD, 'xbox_no_such_slot'), ('d-' + folder.name, [MOD, 3], 'xbox_no_such_slot')):
            with self.assertRaises(CodedError, msg=ident) as e:
                self.c.put_back(ident, names)
            self.assertEqual(e.exception.code, code, ident)
        self.c.storage.identity.xuid = '2000'
        with self.assertRaises(CodedError) as e:
            self.c.put_back('d-' + folder.name, [MOD])
        self.assertEqual(e.exception.code, 'xbox_backup_other_account')
        self.c.storage.identity.xuid = '1000'
        data = next(s for s in self.c.saves if s['container'] == MOD)['original']
        (folder / data).write_bytes((folder / data).read_bytes()[:-1] + b'\0')   # damaged since: checked before a send
        with self.assertRaises(ToolError):
            self.c.put_back('d-' + folder.name, [MOD])
        self.assertEqual(self.c.storage.writes, [])

    def test_the_route(self):
        self.c.download()
        listed = self.c.dispatch('backups', {})                  # read only, at once, on any system
        self.assertEqual(listed['backups'][0]['id'], 'd-' + self.c.batch.name)
        fake_os = SimpleNamespace(name='nt', startfile=lambda p: None)
        with patch('xbox_cloud.controller.os', fake_os):
            for body in ({'backup': 'd-x', 'containers': [MOD]}, {'confirmed': 'true'}):
                with self.assertRaises(app.Fail) as e:
                    self.c.dispatch('putback', body)
                self.assertEqual(e.exception.code, 'xbox_confirm_needed')


class Parts(unittest.TestCase):
    """A file of an Xbox download's folder that isn't a save says what it is (platforms.inspect)."""
    def setUp(self):
        self.raw = X.encode(TX.story_jsav(), TX.template(X.XBOX, slot='SARC0001', percent=50.0), TX.KEYS)

    def why(self, name, data):
        out = P.inspect(name, data)
        return out['supported'], out['why'], out.get('whyBefore')

    def test_the_parts(self):
        header = X.save_game_header(self.raw)
        self.assertEqual(self.why('0001.bin', header), (False, 'xbox_download_part', 'xbox_header_blob_only'))
        self.assertEqual(self.why('0001-Save Game Header', header), (False, 'xbox_download_part', 'xbox_header_blob_only'))
        self.assertEqual(self.why('manifest.raw.json', b'{"atoms": []}'), (False, 'xbox_download_part', 'platform_json_only'))
        self.assertEqual(self.why('backup.json', b'{"schema": 1}'), (False, 'xbox_download_part', 'platform_json_only'))
        z = io.BytesIO()
        with zipfile.ZipFile(z, 'w') as f:                       # a settings container's folder, chosen as a folder
            f.writestr('0002/manifest.raw.json', '{}')
            f.writestr('0002/atoms/0000.bin', b'\x01\x02settings' * 10)
        self.assertEqual(self.why('0002.zip', z.getvalue())[:2], (False, 'xbox_download_part'))

    def test_saves_and_other_files_are_as_before(self):
        self.assertEqual(self.why('0000.bin', self.raw), (True, None, None))        # its Save Game Data opens
        self.assertEqual(self.why('notes.txt', b'hello there')[1], 'file_web_page')
        self.assertEqual(self.why('random.bin', X.save_game_header(self.raw))[1], 'xbox_header_blob_only')
        self.assertEqual(self.why('settings.dat', b'\x01\x02\x03' * 40)[1], 'xbox_not_a_save')


SCRIPT = r"""
const handlers = {};
globalThis.window = {SGPlatformChoice: {getPlatform: () => 'xbox'}, confirm: m => { asked.push(m); return true; },
  SGProblem: {card: (e, o) => `<section class="pb-card" data-code="${e.code}"></section>`}};
globalThis.document = {addEventListener: (k, f) => { handlers[k] = f; }, documentElement: {lang: 'en'}, getElementById: () => null};
const asked = [];
%(xb)s
const F = window.SGXboxFlow;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let connected = true, requests = [], job = {};
const save = (slot, percent, extra = {}) => ({container: slot + ',savedGame', slot, title: 'Slam Dunk', percent, savedAt: '2026-12-10T19:22:00+00:00', cloudAt: null, note: null, ...extra});
const backups = [
  {id: 'd-2026-12-10_20-00-00_000001', kind: 'download', createdAt: '2026-12-10T20:00:00+00:00', newest: true, open: true, sent: false, restore: false, folder: 'C:/Data/xbox-cloud/downloads/2026-12-10_20-00-00_000001',
   saves: [save('SARC0003', 61.5, {note: {name: 'Before <heist>', note: 'all cars kept'}}), save('SARC0015', 99)]},
  {id: 't-' + 'a'.repeat(32), kind: 'before-send', createdAt: '2026-12-09T20:00:00+00:00', newest: false, open: false, sent: false, restore: false, folder: 'C:/x/before-upload', saves: [save('SARC0001', 12)]},
  ...Array.from({length: 5}, (_, i) => ({id: 'd-2026-12-0' + (i + 1) + '_20-00-00_000001', kind: 'download', createdAt: '2026-12-0' + (i + 1) + 'T20:00:00+00:00', newest: false, open: false, sent: i === 0, restore: false, folder: 'f' + i, saves: []}))];
const cloud = () => ({connected, batch: 'b1', supported: true, identity: {gamertag: 'Tester', xuid: '1000'}, saves: [save('SARC0003', 61.5)], keys: true, transfer: job.kind === 'xbox-putback' && job.status === 'done' ? {status: 'verified', restore: true, putBack: 'd-x'} : null});
const bridge = {refresh() {}, errText: c => c,
  request: async (path, body) => {
    requests.push([path, body]);
    if (path === '/api/state') return {xboxCloud: cloud(), job};
    if (path === '/api/xbox-cloud/backups') return {backups, others: 2};
    if (path === '/api/xbox-cloud/putback') { job = {id: 'j1', kind: 'xbox-putback', status: 'done'}; return {job: 'j1'}; }
    return {};
  }};
F.bind(bridge);
handlers.change({target: {id: '', matches: s => s === '[data-xbox-ack]', checked: true}});
const render = () => { const main = {dataset: {}, innerHTML: '', querySelector: () => null}; F.update({xboxCloud: cloud(), job}); F.renderInto(main); return main.innerHTML; };
const click = (action, data = {}) => handlers.click({target: {closest: s => s.includes('data-xbox-action') ? {dataset: {xboxAction: action, ...data}, disabled: false} : null},
  preventDefault() {}, stopImmediatePropagation() {}});
const tick = (id, value, checked = true) => handlers.change({target: {id: '', dataset: {xboxKept: id}, value, checked, matches: s => s === '[data-xbox-kept]'}});
(async () => {
  const out = {};
  F.update({xboxCloud: cloud(), job}); F.go('download');
  out.loading = render();
  await sleep(10);
  out.list = render();
  click('kept-more'); out.more = render();
  tick(backups[0].id, 'SARC0003,savedGame'); out.ticked = render();
  connected = false; out.signedOut = render(); connected = true; render();
  click('put-back', {keptId: backups[0].id}); await sleep(400);
  out.asked = asked;
  out.requests = requests.filter(r => r[0] === '/api/xbox-cloud/putback');
  out.step = F.getStep();
  out.send = render();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = nodescript.run(['node', '-e', SCRIPT % {'xb': XB}], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr[-3000:])
        cls.out = json.loads(out.stdout)

    def test_the_list(self):
        self.assertIn('Reading the backups on this PC…', self.out['loading'])
        html = self.out['list']
        self.assertIn('<h2 id="sgxb-kept-h">Restore an older save</h2>', html)
        self.assertIn('<span class="dl-tag now">Newest</span>', html)
        self.assertEqual(html.count('class="dl-tag now"'), 1)
        self.assertIn('<small class="sgxb-kept-slot">Manual save 4</small>', html)
        self.assertIn('<small class="sgxb-kept-slot">Autosave</small>', html)
        self.assertIn('<strong data-no-i18n>61.5%</strong>', html)
        self.assertIn('<span class="sn-name" data-no-i18n>Before &lt;heist&gt;</span>', html)
        self.assertIn('<span class="sn-note" data-no-i18n>all cars kept</span>', html)
        self.assertIn('Saved in the game:', html)
        self.assertIn('Backup made before a send', html)
        self.assertIn('Downloads of your other Xbox accounts stay on this PC too', html)
        # five shown, then Show older backups; the rest after it
        self.assertEqual(html.count('class="sgxb-kept-item"'), 5)
        self.assertIn('data-xbox-action="kept-more"', html)
        self.assertEqual(self.out['more'].count('class="sgxb-kept-item"'), 7)
        self.assertNotIn('data-xbox-action="kept-more"', self.out['more'])
        self.assertIn('Read back after a send', self.out['more'])
        self.assertIn('No story save Save Garage can read is in this one.', self.out['more'])

    def test_container_names_only_under_show_details(self):
        html = self.out['list']
        outside = html
        while '<details class="log">' in outside:                 # take every Show details out
            i = outside.index('<details class="log">')
            outside = outside[:i] + outside[outside.index('</details>', i) + len('</details>'):]
        self.assertIn('SARC0003: SARC0003,savedGame', html)
        self.assertIn('C:/Data/xbox-cloud/downloads/2026-12-10_20-00-00_000001', html)
        for raw in ('SARC0003', 'savedGame', 'downloads/2026', 'before-upload'):
            self.assertNotIn('>' + raw, outside)
            self.assertNotIn(raw + '<', outside)
        # the download step's own save cards name the slot as the game does, too
        self.assertIn('<small>Manual save 4</small>', html)

    def test_ticked_saves_go_back(self):
        button = lambda h: h[h.index('data-xbox-action="put-back" data-kept-id="d-2026-12-10_20-00-00_000001"'):].split('>', 1)[0]
        self.assertIn('disabled', button(self.out['list']))            # nothing ticked
        self.assertNotIn('disabled', button(self.out['ticked']))
        self.assertIn('disabled', button(self.out['signedOut']))       # not signed in: can't write
        self.assertIn('To put a save back, sign in first', self.out['signedOut'])
        self.assertEqual(self.out['requests'], [['/api/xbox-cloud/putback', {'confirmed': True, 'backup': 'd-2026-12-10_20-00-00_000001', 'containers': ['SARC0003,savedGame']}]])
        asked = self.out['asked'][0]
        self.assertIn('These saves go back on your Xbox, in place of the saves in the same slots there:', asked)
        self.assertIn('Manual save 4: Before <heist> (61.5%)', asked)
        self.assertIn('Save and close the game first.', asked)
        self.assertEqual(self.out['step'], 'send')
        self.assertIn('Put back and checked: the cloud has the saves you chose.', self.out['send'])
        self.assertIn('data-xbox-action="kept-open"', self.out['send'])

    def test_no_em_dash(self):
        for src in (XB, between(JS, "    xbox_download_part: 'This file", '\n'), between(JS, '    xbox_download_part: {', "fix: {act: 'xbox-restore'")):
            self.assertNotIn('\u2014', src)


def between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    def test_the_card(self):
        out = PC.node("""const ctx = {kind: 'xbox', errText: () => ''};
          const elsewhere = problemOf({code: 'xbox_download_part', detail: ''});
          window.SGPlatformChoice = {isSupported: () => true};
          const windows = problemOf({code: 'xbox_download_part'});
          const inXbox = problemOf({code: 'xbox_download_part'}, ctx);
          console.log(JSON.stringify({elsewhere, windows, inXbox, card: problemCard({code: 'xbox_download_part'})}));""")
        w = out['windows']
        self.assertEqual(w['title'], 'This is part of an Xbox download')
        self.assertEqual(w['tone'], 'warn')
        self.assertIn('numbered folders, such as 0001 and 0015, are your cloud’s save slots, not backups', w['why'])
        self.assertEqual(w['fix'], {'act': 'xbox-restore', 'label': 'Restore an older save'})
        self.assertIn('Choose your console, then Xbox Series X|S. It is on the Download step.', json.dumps(w['steps'], ensure_ascii=False))
        self.assertIsNone(out['elsewhere']['fix'])                     # no Xbox steps here (not Windows)
        x = out['inXbox']
        self.assertEqual(x['fix'], {'xboxAct': 'kept-open', 'label': 'Restore an older save'})
        self.assertNotIn('Choose your console', json.dumps(x['steps']))
        self.assertIn('data-act="xbox-restore"', out['card'])
        self.assertNotIn('That file can’t be opened here', out['card'])

    def test_the_button_opens_the_xbox_list(self):
        handler = between(JS, "    if (a === 'xbox-restore') {", "    if (a === 'pb-go') {")
        self.assertIn('window.SGXboxFlow.openKept();', handler)
        self.assertIn("window.SGPlatformChoice.selectPlatform('xbox');", handler)
        self.assertIn('openKept});', XB)


class Languages(unittest.TestCase):
    TEXTS = ('Restore an older save', 'Download of your cloud saves', 'Backup made before a send', 'Backup made before a restore',
             'Read back after a send', 'Read back after a restore', 'Put the ticked saves back on Xbox',
             'No story save Save Garage can read is in this one.', 'Reading the backups on this PC…',
             'No download of this account on this PC yet. Choose Download saves: every download stays here.',
             'No Xbox download on this PC yet.', 'Show older backups',
             'Every download stays on this PC, and so does the backup Save Garage makes of your cloud saves before each send. Tick the saves to put back, in place of the saves in the same slots on your Xbox. Newest first.',
             'To put a save back, sign in first: Check Xbox account, then Use this account (step {0}).',
             'Downloads of your other Xbox accounts stay on this PC too: sign in with that account to see them.',
             'These saves go back on your Xbox, in place of the saves in the same slots there:',
             'This is experimental. Save Garage backs up your cloud saves first, so Restore backup can undo it.',
             'Put back and checked: the cloud has the saves you chose. Start GTA VI on the Xbox to load them.',
             'That backup isn’t on this PC any more. Its list is read again now: choose the saves again.',
             'That backup is of another Xbox account. Sign in with that account to put its saves back.',
             'This file is part of an Xbox download Save Garage made. Its numbered folders, such as {0} and {1}, are your cloud’s save slots, not backups of different times, and their files don’t open one by one.',
             'This is part of an Xbox download',
             'To put an older save back on your Xbox, use Restore an older save.',
             'It lists every Xbox download on this PC with its date and time, and each save’s slot, mission and completion, newest first.',
             'Choose your console, then Xbox Series X|S. It is on the Download step.',
             'To edit an Xbox save, use the Xbox steps: Download, then Edit.')

    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in self.TEXTS:
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('\u2014', d[k])
                self.assertEqual(sorted(__import__('re').findall(r'\{\d+\}', k)), sorted(__import__('re').findall(r'\{\d+\}', d[k])), (f.stem, k))

    def test_the_texts_are_the_pages(self):
        import re
        for k in self.TEXTS:
            plain = re.sub(r'\{0\}', '2', k) if 'step {0}' in k else k.replace('{0} and {1}', '0001 and 0015')
            self.assertTrue(plain in XB or plain in JS, k)


if __name__ == '__main__':
    unittest.main()
