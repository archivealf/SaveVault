# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (staff, kidsonyerks: "how do i know what the latest save is? the tool used to tell me the sarc"). Every list of
saves says which file each one is and which is newest:

  * the save's file id beside its slot badge: SARC0000 to SARC0014 for the manual saves (SARC0000 is Manual save 1),
    memory.dat for the PS5's Autosave (sdimg_sce_sdmemory), SARC0015 for the Xbox's; in the Edit step's save picker
    and its head, a download's saves under Open a save on this computer, the saves edited on this computer, Open a save
    file's picker (also the one for sending a save you have to your PS5), the encrypted save picker, the Send back
    step's list of every save and Send to PS5's "Replaces";
  * when the game saved it (the PS5's savedAt, an ASAV header's time) or else the file's own date ("File date"), and
    Newest on the newest of the list;
  * on the Edit home, a short Save info line with the time played, from the stats the page reads there anyway.

The page's own code runs under Node with its helpers stubbed; the rest are static checks on ui/app.js, the styles and
the 14 translations."""
import datetime
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE)]
import nodescript  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
EM = chr(0x2014)


def block(start, end):
    i = JS.index(start)
    return JS[i:JS.index(end, i)]


def line(start):
    i = JS.index(start)
    return JS[i:JS.index('\n', i)] + '\n'


ID_BLOCK = block('  // 1.60.0 (staff, kidsonyerks', '  const missionName')
SAVED_BLOCK = block('  function savedOf(iso) {', "  new MutationObserver(() => { for (const el of $$('[data-saved]'))")
INFO_BLOCK = block("  // 1.60.0: the open save's own facts", '  function moneySummary(s) {')
FOUND_BLOCK = block('  function foundBox() {', '  // a file chosen, or a folder made into one zip')
ENC_BLOCK = block('  function encBox() {', '  function encRedraw()')

STUBS = r"""
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const T = s => s, dateLang = () => 'en-GB', ymdhm = d => d.toISOString();
const nf = new Intl.NumberFormat('en'), nf2 = new Intl.NumberFormat('en', {maximumFractionDigits: 2});
const ic = id => `<svg data-i="${id}"></svg>`, problemCard = () => '<div class="pb"></div>';
const keysReady = () => true, running = () => false, platErr = c => c, kindText = () => 'kind', riskTag = () => '';
const platTag = p => `<span class="plat-tag">${p}</span>`, keysBody = () => '';
const XBOX_FORMAT = ['xbox', 'victory', 'whiplash', 'pcport'];
const pendingDec = s => !!s?.decrypt;
let S = {detail: {}, found: null, enc: null, sendIntent: false};
""" + line('  const slotLabel = name =>') + line('  const slotText = slot =>') + line('  const missionName = s =>') \
    + line('  const encName = n =>') + line('  const encState = () =>') + line('  const otherPlatform = p =>')


def node(body):
    script = STUBS + ID_BLOCK + SAVED_BLOCK + INFO_BLOCK + FOUND_BLOCK + ENC_BLOCK + body
    out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)


def text(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()


T1, T2 = 1796000000, 1796090000          # 30 Nov 2026 and a day later, Unix seconds


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class SlotId(unittest.TestCase):
    def test_ids(self):
        got = node(r"""console.log(JSON.stringify([
          slotIdOf({file: 'sdimg_SAVEDATASARC0003', inner: 'SARC0003'}), slotIdOf({file: 'sdimg_sce_sdmemory', inner: 'memory.dat'}),
          slotIdOf({file: 'sdimg_sce_sdmemory', decrypt: 'waiting'}), slotIdOf({file: 'sdimg_SAVEDATASARC0011', decrypt: 'waiting'}),
          slotIdOf({file: 'x', inner: 'SARC0015', xboxContainer: true}), slotIdOf('SARC0000'), slotIdOf('memory.dat'),
          slotIdOf('sdimg_SAVEDATASARC0014'), slotIdOf('sdimg_sce_sdmemory'), slotIdOf('sarc0002'), slotIdOf('notes.txt'),
          slotIdOf('rememory.dat'), slotIdOf(null), slotIdOf({})]))""")
        self.assertEqual(got, ['SARC0003', 'memory.dat', 'memory.dat', 'SARC0011', 'SARC0015', 'SARC0000', 'memory.dat',
                               'SARC0014', 'memory.dat', 'SARC0002', '', '', '', ''])

    def test_tag_is_quiet_and_never_translated(self):
        got = node(r"""console.log(JSON.stringify([slotIdTag('SARC0003'), slotIdTag('x'), slotIdTag('<b>SARC0001')]))""")
        self.assertEqual(got[0], '<span class="slot-id" title="Save file name"><span data-no-i18n>SARC0003</span></span>')
        self.assertEqual(got[1], '')
        self.assertNotIn('<b>', got[2])

    def test_unix_times(self):
        got = node(r"""console.log(JSON.stringify([unixIso(%d), unixIso(0), unixIso(4102444800), unixIso(null), unixIso(%d.7)]))""" % (T1, T1))
        self.assertEqual(got, [iso(T1), None, None, None, iso(T1)])
        self.assertEqual(iso(T1), '2026-11-30T00:53:20Z')

    def test_file_date_word(self):
        got = node(r"""const a = '2026-11-29T07:33:20Z', b = '2026-11-30T08:33:20Z';
          console.log(JSON.stringify([saved(a), saved(b, newestOf([{savedAt: a}, {savedAt: b}])), saved(a, null, 'File date'),
            saved(a, null, '<i>x'), saved(null), newestOf([{savedAt: a}])]))""")
        self.assertIn('Saved', text(got[0]))
        self.assertNotIn('data-word', got[0])
        self.assertIn('Newest', text(got[1]))
        self.assertIn('data-word="File date"', got[2])
        self.assertTrue(text(got[2]).startswith('File date'))
        self.assertTrue(text(got[3]).startswith('Saved'))       # an unknown word is never drawn
        self.assertNotIn('<i>', got[3])
        self.assertEqual(got[4], '')
        self.assertIsNone(got[5])                                  # Newest needs two saves with a time


class FoundPicker(unittest.TestCase):
    """Open a save file's picker, and the same picker for sending a save you have to your PS5 (S.sendIntent)."""

    def found(self, found, send=False):
        return node(r"""S.sendIntent = %s; S.found = %s; console.log(JSON.stringify(foundBox()))""" % ('true' if send else 'false', json.dumps(found)))

    def xbox(self):
        return {'kind': 'xbox-zip', 'platform': 'xbox', 'platforms': ['xbox'], 'fileName': 'saves.zip', 'saves': [
            {'id': 0, 'slot': 'SARC0015', 'name': 'memory.dat', 'title': '(Autosave) Day Release', 'time': T2, 'percent': 12.5, 'supported': True},
            {'id': 1, 'slot': 'SARC0003', 'name': 'SARC0003', 'title': 'Day Release', 'time': T1, 'percent': 12.0, 'supported': True}]}

    def test_xbox_saves_have_ids_times_and_newest(self):
        for send in (False, True):
            html = self.found(self.xbox(), send)
            chips = html.split('<button')[1:]
            self.assertEqual(len(chips), 2)
            self.assertIn('>SARC0015<', chips[0])                  # the Xbox's Autosave goes by its slot
            self.assertIn('Autosave', text(chips[0]))
            self.assertIn('Newest', text(chips[0]))
            self.assertIn('>SARC0003<', chips[1])
            self.assertIn('Manual save 4', text(chips[1]))
            self.assertNotIn('Newest', text(chips[1]))
            self.assertIn('data-saved="%s"' % iso(T1), chips[1])
            self.assertNotIn('File date', html)
            self.assertIn('plat-send' if send else 'plat-open', chips[0])

    def test_ps5_autosave_is_memory_dat_and_a_lone_file_has_its_date(self):
        html = self.found({'kind': 'jsav', 'platform': 'ps5', 'platforms': ['ps5'], 'fileTime': '2026-11-30T08:33:20Z', 'saves': [
            {'id': 0, 'slot': 'SARC0015', 'name': 'memory.dat', 'title': None, 'time': None, 'percent': None, 'supported': True}]})
        self.assertIn('>memory.dat<', html)
        self.assertNotIn('SARC0015', html)
        self.assertIn('data-word="File date"', html)
        self.assertNotIn('Newest', html)

    def test_a_zip_gives_no_file_date(self):
        f = {'kind': 'files', 'platform': 'ps5', 'platforms': ['ps5'], 'fileTime': '2026-11-30T08:33:20Z', 'saves': [
            {'id': 0, 'slot': 'SARC0001', 'name': 'SARC0001', 'title': None, 'time': None, 'percent': None, 'supported': True},
            {'id': 1, 'slot': 'SARC0002', 'name': 'SARC0002', 'title': None, 'time': None, 'percent': None, 'supported': True}]}
        html = self.found(f)
        self.assertIn('>SARC0001<', html)
        self.assertIn('>SARC0002<', html)
        self.assertNotIn('data-saved', html)

    def test_the_file_time_is_kept_for_one_file_only(self):
        body = block('      const ok = (info.saves || []).filter(x => x.supported);', '      if (!info.supported)')
        self.assertIn('blob instanceof File', body)
        self.assertIn(r'!/\.zip$/i.test(', body)
        self.assertIn('fileTime})', body)


class EncPicker(unittest.TestCase):
    def test_folder_pick_has_ids_dates_and_newest(self):
        saves = [{'name': 'sdimg_SAVEDATASARC0000', 'savedAt': '2026-11-29T07:33:20Z'},
                 {'name': 'sdimg_SAVEDATASARC0004', 'savedAt': '2026-11-30T08:33:20Z'},
                 {'name': 'sdimg_sce_sdmemory', 'savedAt': None}]
        html = node(r"""encState().saves = %s; console.log(JSON.stringify(encBox()))""" % json.dumps(saves))
        rows = html.split('<button')[1:]
        self.assertEqual([re.search(r'data-no-i18n>([^<]+)<', r).group(1) for r in rows], ['SARC0000', 'SARC0004', 'memory.dat'])
        self.assertIn('Manual save 1', text(rows[0]))
        self.assertIn('Newest', text(rows[1]))
        self.assertNotIn('Newest', text(rows[0]))
        self.assertIn('File date', text(rows[0]))
        self.assertNotIn('data-saved', rows[2])

    def test_folder_files_carry_their_dates(self):
        body = block('  function encFolder(files) {', '  async function encOpen(name)')
        self.assertIn('savedAt: found[name].lastModified ? unixIso(found[name].lastModified / 1000) : null', body)


class SaveInfo(unittest.TestCase):
    def info(self, featured, slot=None):
        slot = slot or {'file': 'sdimg_SAVEDATASARC0003'}
        return node(r"""S.detail[%s] = {featured: %s}; console.log(JSON.stringify(saveInfo(%s)))"""
                    % (json.dumps(slot['file']), json.dumps(featured), json.dumps(slot)))

    def test_time_played(self):
        f = [{'id': 'time_played', 'entries': [{'owner': 0, 'value': 148320000}, {'owner': 1, 'value': 100000000}, {'owner': 2, 'value': 48320000}]}]
        html = self.info(f)
        self.assertEqual(text(html), 'Save info Time played 41 h 12 min')
        self.assertIn('class="save-info"', html)

    def test_sum_without_a_total_and_under_an_hour(self):
        f = [{'id': 'time_played', 'entries': [{'owner': 1, 'value': 600000}, {'owner': 2, 'value': 1200000}]}]
        self.assertEqual(text(self.info(f)), 'Save info Time played 30 min')

    def test_nothing_when_not_read_or_not_decrypted(self):
        self.assertEqual(self.info([]), '')
        self.assertEqual(self.info([{'id': 'time_played', 'entries': [{'owner': 0, 'value': 0}]}]), '')
        f = [{'id': 'time_played', 'entries': [{'owner': 0, 'value': 148320000}]}]
        self.assertEqual(self.info(f, {'file': 'sdimg_SAVEDATASARC0001', 'decrypt': 'waiting'}), '')

    def test_it_reads_nothing_new(self):
        self.assertNotIn('api(', INFO_BLOCK)
        self.assertIn("${home ? saveInfo(s) : ''}", block('  function viewEdit() {', '  function taskHub(s)'))


class EveryList(unittest.TestCase):
    def test_edit_picker_and_head(self):
        view = block('  function viewEdit() {', '  function taskHub(s)')
        self.assertIn('<div class="sh-meta">${slotTag(s)}${slotIdTag(s)}${saved(s.savedAt, newest)}', view)
        self.assertIn('<span class="k">${pickTag(x)}${slotIdTag(x)}</span>', view)      # 1.61.0: the Autosave's badge says Continue
        self.assertIn('saved(x.savedAt, newest)', view)

    def test_a_downloads_saves(self):
        self.assertIn('backupSaves(box, id);', block("    if (a === 'choose-backup') {", "    if (a === 'backup-slot')"))
        h = block('  function backupSaves(box, id) {', '  function retryBackup(b) {')     # retrydec-161: its own function
        self.assertIn('({slots, notes, savedAt, waiting})', h)
        self.assertIn("${name === 'memory.dat' ? `<span class=\"slot-tag is-auto\">${AUTO_TAG}</span>` : slotLabel(name)}${slotIdTag(name)}", h)
        self.assertIn('saved(times[name], newest)', h)
        self.assertIn('newestOf([...names.map(name => ({savedAt: times[name]})), ...later.map(name => ({savedAt: left[name]}))])', h)

    def test_saves_edited_on_this_computer(self):
        h = block('  function recentList(st, history, files) {', '  // permanently delete a download')
        self.assertIn("title: `${slotLabel(f.name)}${slotIdTag(f.name)}`", h)
        self.assertIn("!i && files.length > 1 && '<span class=\"dl-tag newest\">Newest</span>'", h)
        self.assertIn('files.map(edited)', h)

    def test_send_back_list_and_replaces(self):
        view = block('  function viewSend() {', '  const stallSlot')
        self.assertIn('const all = sortedSlots(st), newest = newestOf(all);', view)
        self.assertIn('${esc(label(x))}${slotIdTag(x)}', view)
        self.assertIn('saved(x.savedAt, newest)', view)
        panel = block('  function returnPanel(s) {', '  function viewConnect()')
        # sendpick-160: Replaces names the save picked or the only one offered (saveLine), and the card's own list has ids
        self.assertIn('const saveLine = x => `<span>${slotLabel(x.inner)}</span>${slotIdTag(x)}', panel)
        self.assertIn('<span class="k">${slotTag(x)}${slotIdTag(x)}</span>', panel)

    def test_styles(self):
        for sel in ('.slot-id {', '.save .k {', '.dl-tag.newest {', '.enc-save .saved {', '.save-head .save-info {'):
            self.assertIn(sel, CSS)

    def test_translations(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in ('Save info', 'Save file name', 'File date', 'Time played', 'Newest', 'Saved', '{0} h {1} min', '{0} min'):
                v = d.get(k)
                self.assertTrue(v, (code, k))
                self.assertNotIn(EM, v, (code, k))

    def test_no_em_dash_or_old_name_in_the_new_code(self):
        new = ID_BLOCK + INFO_BLOCK
        self.assertNotIn(EM, new)
        self.assertNotIn('My Mods', new)


if __name__ == '__main__':
    unittest.main()
