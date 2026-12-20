# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (branch sendpick-160, GitHub #369): the Send your edited file to the PS5 card with nothing to choose.

1.59.5 on Windows: an edited Manual save 2 (SARC0001) waited to go back, the download had one save, Manual save 1
(SARC0000). The card said "Replaces: Choose a save above." but there was no save row (viewEdit shows it only with two
saves or more, and in a section folds it under Change save), and onState picks the save by itself only when one has the
file's own id (x.inner === returnFile.name). Use your file in this save stayed disabled, with nothing to click.

Now the card lists the download's saves itself, whatever the save row does; the save with the file's id is picked
already; a download of one save without it offers that save by name ("Replace Manual save 1 with your file?"). The
confirm before replacing (recoverIntoSlot) still asks, and a refusal leaves the file and its edits waiting. These run the
page's own code in Node; nothing goes to the network or a PS5."""
import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE)]
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
M0, M1, AUTO = 'sdimg_SAVEDATASARC0000', 'sdimg_SAVEDATASARC0001', 'sdimg_sce_sdmemory'

NEW = (
    'Choose the save your file replaces below. Your file takes that save’s place and keeps its mission title on the PS5. The other saves of this download go back as they are.',
    'This download has one save. Your file takes that save’s place and keeps its mission title on the PS5. The other saves of this download go back as they are.',
    'Choose a save below.',
    'Choose the save your file replaces',
    'Replace the Autosave with your file?',
    'Replace Manual save {0} with your file?',
)


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


# the page's code, as it is in ui/app.js: the Edit step, the card, the save picked on arrival, the clicks
PANEL = between(JS, '  function returnPanel(s) {', '\n  function viewConnect()')
VIEW = between(JS, '  function viewEdit() {', '\n  // the home of the Edit step')
RECOVER = between(JS, '  function recoverIntoSlot(file, slot, selectionId) {', '\n  // an earlier download')
WAIT = between(JS, '  function returnWait(file) {', '  function returnAwaited(st) {')
ARRIVE = between(JS, '    if (returnFile && !st.localEdit && sig !== S.returnSession) {', '    S.state = st;')
ATTACH = between(JS, "    if (a === 'attach-local' && returnFile) {", "    if (a === 'download')")
PICK = between(JS, "    if (a === 'return-pick' && returnFile) {", '\n')

HARNESS = r'''
const log = [];
let answer = true;                                    // what the player answers the confirm
const blank = () => ''; blank.toString = () => '';    // any helper the Edit step draws with and these cases don't need
const env = {
  S: {state: null, slot: null, tab: 'overview', keep: {}, mainKey: 'x', detail: {}},
  returnFile: null, returnTarget: null, returnFrom: null, returnAwait: null,
  SECTIONS: [['overview'], ['money'], ['complete']], WDC_HOST: '',
  running: () => false, mustSignIn: () => false, goSignIn: () => log.push(['signin']), otherPlatform: () => false,
  pendingDec: s => !!s?.decrypt, slotOf: f => (env.S.state?.slots || []).find(s => s.file === f),
  sortedSlots: st => [...(st.slots || [])].sort((a, b) => (b.file === 'sdimg_sce_sdmemory') - (a.file === 'sdimg_sce_sdmemory') || b.file.localeCompare(a.file)),
  slotLabel: n => n === 'memory.dat' ? 'Autosave' : `Manual save ${Number(n.slice(4)) + 1}`,
  isAuto: s => s.inner === 'memory.dat', label: s => s.inner,
  slotTag: s => `<span class="slot-tag">${env.slotLabel(s.inner)}</span>`, slotIdTag: s => `<span class="slot-id">${s.inner}</span>`,
  pickTag: s => env.slotTag(s), manualFirst: l => [...l.filter(x => !env.isAuto(x)), ...l.filter(x => env.isAuto(x))],   // 1.61.0's save row
  missionName: s => s.decrypt ? '' : (s.subtitle || ''), esc: s => String(s), T: s => s, saveFilename: () => true,
  draftOf: () => ({}), editCount: () => 0, overallOf: () => null, afterOf: () => null, sectionNav: () => '<nav class="sections"></nav>',
  decryptSlot: f => log.push(['decrypt', f]), renderMain: () => {}, renderPending: () => {},
  confirm: q => { log.push(['confirm', q]); return answer; },
  act: (url, file) => log.push(['act', url, file.name]), api: () => Promise.resolve(),
};
const scope = new Proxy(env, {
  has: (t, k) => k in t || !(k in globalThis),
  get: (t, k) => k in t ? t[k] : k === Symbol.unscopables ? undefined : blank,
  set: (t, k, v) => { t[k] = v; return true; },
});
// the source by a global name: inside with (scope) every name the page code doesn't find elsewhere is the scope's
globalThis.PAGE_SRC = SRC;
const api_ = (() => { with (scope) return eval(PAGE_SRC); })();
const save = (file, extra) => ({file, inner: file === 'sdimg_sce_sdmemory' ? 'memory.dat' : file.slice(-8), subtitle: 'Mission of ' + file.slice(-4), ...extra});
function open(slots, fileName, tab) {
  log.length = 0;
  Object.assign(env, {returnFile: {name: fileName}, returnTarget: null, returnAwait: null});
  env.S.state = {selectionId: 'sel1', hasSession: true, paired: true, localEdit: false, slots};
  env.S.slot = slots[0].file; env.S.tab = tab || 'overview'; env.S.returnSession = null;
  api_.arrive(env.S.state, 'sig' + Math.random());
  if (!env.returnTarget) env.S.slot = env.sortedSlots(env.S.state)[0].file;
  return {target: env.returnTarget, panel: api_.returnPanel(env.slotOf(env.S.slot)), view: api_.viewEdit()};
}
const btn = (attrs) => ({dataset: attrs || {}});
const out = {};
'''


def run_cases(cases):
    src = ('(() => {\n' + PANEL + VIEW + RECOVER + WAIT + '\nfunction arrive(st, sig) {\n' + ARRIVE
           + '}\nfunction click(a, b) {\n' + ATTACH + PICK + '\n}\nreturn {returnPanel, viewEdit, arrive, click};\n})()')
    script = 'const SRC = %s;\n' % json.dumps(src) + HARNESS + cases + '\nconsole.log(JSON.stringify(out));\n'
    r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def attach_button(html):
    i = html.index('data-act="attach-local"')
    return html[html.rindex('<button', 0, i):html.index('>', i) + 1]


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class OneSave(unittest.TestCase):
    def test_one_save_with_another_id_is_offered_by_name_and_asks_first(self):
        """GitHub #369 itself: Manual save 2 (SARC0001) into a download of Manual save 1 (SARC0000) alone."""
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0000')], 'SARC0001');
answer = false; api_.click('attach-local', btn({file: 'sdimg_SAVEDATASARC0000'}));
out.refused = log.slice(); out.fileAfterNo = env.returnFile && env.returnFile.name;
log.length = 0; answer = true; api_.click('attach-local', btn({file: 'sdimg_SAVEDATASARC0000'}));
out.accepted = log.slice();
''')
        first = o['first']
        self.assertIsNone(first['target'])                                  # not picked by itself: offered
        panel = first['panel']
        self.assertNotIn('Choose a save above.', panel)
        self.assertNotIn('Choose a save below.', panel)
        self.assertIn('This download has one save.', panel)
        self.assertIn('<strong>Replace Manual save 1 with your file?</strong><span class="slot-id">SARC0000</span>', panel)
        self.assertIn('<dt>Replaces</dt><dd><span>Manual save 1</span><span class="slot-id">SARC0000</span>: ', panel)
        b = attach_button(panel)
        self.assertNotIn('disabled', b)
        self.assertIn('data-file="%s"' % M0, b)
        # the card is in the Edit step though there's no save row (one save)
        self.assertIn('class="panel return-file"', first['view'])
        self.assertNotIn('aria-label="Choose a save"', first['view'])
        # No in the confirm: nothing replaced, the file still waits with its edits
        self.assertEqual([x[0] for x in o['refused']], ['confirm'])
        self.assertIn('Manual save 2 (SARC0001) → Manual save 1: Mission of 0000', o['refused'][0][1])
        self.assertEqual(o['fileAfterNo'], 'SARC0001')
        # Yes: it goes into that save
        self.assertEqual([x[0] for x in o['accepted']], ['confirm', 'act'])
        self.assertIn('file=%s&source=SARC0001&selectionId=sel1' % M0, o['accepted'][1][1])

    def test_one_save_with_the_same_id_is_picked_and_still_asks(self):
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0001')], 'SARC0001');
api_.click('attach-local', btn()); out.log = log.slice();
''')
        self.assertEqual(o['first']['target'], M1)
        panel = o['first']['panel']
        self.assertNotIn('rf-offer', panel)
        self.assertIn('class="saves rf-saves"', panel)                     # its list, of the one save, picked
        self.assertEqual(panel.count('data-act="return-pick"'), 1)
        self.assertIn('data-file="%s" aria-pressed="true"' % M1, panel)
        self.assertNotIn('disabled', attach_button(panel))
        self.assertEqual([x[0] for x in o['log']], ['confirm', 'act'])

    def test_the_only_save_not_decrypted_yet_is_decrypted_first_then_asked(self):
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0000', {decrypt: 'waiting'})], 'SARC0001');
api_.click('attach-local', btn({file: 'sdimg_SAVEDATASARC0000'}));
out.log = log.slice(); out.await = env.returnAwait; out.target = env.returnTarget;
''')
        self.assertIn('Replace Manual save 1 with your file?', o['first']['panel'])
        self.assertEqual(o['log'], [['decrypt', M0]])                       # no confirm yet, nothing replaced yet
        self.assertEqual((o['await'], o['target']), (M0, M0))

    def test_the_offer_is_only_for_a_download_of_one_save(self):
        o = run_cases(r'''
open([save('sdimg_SAVEDATASARC0000'), save('sdimg_SAVEDATASARC0002')], 'SARC0001');
api_.click('attach-local', btn({file: 'sdimg_SAVEDATASARC0000'})); out.log = log.slice();
''')
        self.assertEqual(o['log'], [])                                     # a stray data-file never picks a save


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class SeveralSaves(unittest.TestCase):
    def test_no_match_lists_every_save_and_a_pick_enables_the_button(self):
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0000'), save('sdimg_sce_sdmemory'), save('sdimg_SAVEDATASARC0002')], 'SARC0001');
api_.click('return-pick', btn({file: 'sdimg_SAVEDATASARC0002'}));
out.target = env.returnTarget; out.slot = env.S.slot; out.picked = api_.returnPanel(env.slotOf(env.S.slot)); out.pickLog = log.slice();
log.length = 0; api_.click('attach-local', btn()); out.log = log.slice();
''')
        panel = o['first']['panel']
        self.assertIsNone(o['first']['target'])
        self.assertIn('Choose the save your file replaces below.', panel)
        self.assertIn('<span>Choose a save below.</span>', panel)
        self.assertIn('aria-label="Choose the save your file replaces"', panel)
        self.assertEqual(panel.count('data-act="return-pick"'), 3)
        self.assertNotIn('aria-pressed="true"', panel)
        self.assertNotIn('rf-offer', panel)
        self.assertIn('disabled', attach_button(panel))
        # the Autosave first, then the manual saves, as the save row orders them
        self.assertLess(panel.index('data-file="%s"' % AUTO), panel.index('data-file="sdimg_SAVEDATASARC0002"'))
        self.assertEqual((o['target'], o['slot']), ('sdimg_SAVEDATASARC0002', 'sdimg_SAVEDATASARC0002'))
        self.assertIn('data-file="sdimg_SAVEDATASARC0002" aria-pressed="true"', o['picked'])
        self.assertNotIn('disabled', attach_button(o['picked']))
        self.assertIn(['decrypt', 'sdimg_SAVEDATASARC0002'], o['pickLog'])
        self.assertEqual([x[0] for x in o['log']], ['confirm', 'act'])
        self.assertIn('file=sdimg_SAVEDATASARC0002&source=SARC0001', o['log'][1][1])

    def test_the_save_with_the_files_id_is_picked_already(self):
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0000'), save('sdimg_SAVEDATASARC0001')], 'SARC0001');
''')
        self.assertEqual(o['first']['target'], M1)
        panel = o['first']['panel']
        self.assertIn('data-file="%s" aria-pressed="true"' % M1, panel)
        self.assertIn('data-file="%s" aria-pressed="false"' % M0, panel)
        self.assertNotIn('disabled', attach_button(panel))


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class FoldedRow(unittest.TestCase):
    def test_in_a_section_the_card_has_its_own_list_outside_change_save(self):
        """In a section the save row is folded under Change save: the card doesn't send the player there."""
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0000'), save('sdimg_SAVEDATASARC0002')], 'SARC0001', 'money');
''')
        view = o['first']['view']
        fold = between(view, '<details class="other-save change-save"', '</details>')
        self.assertIn('data-act="slot"', fold)                              # the row, folded
        self.assertNotIn('return-file', fold)
        card = view[view.index('class="panel return-file"'):]
        self.assertEqual(card.count('data-act="return-pick"'), 2)          # the card's own list, never folded
        self.assertNotIn('above', card)

    def test_in_a_section_one_save_is_still_offered(self):
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0000')], 'SARC0001', 'money');
''')
        view = o['first']['view']
        self.assertNotIn('change-save', view)
        self.assertIn('Replace Manual save 1 with your file?', view)

    def test_a_save_being_decrypted_shows_the_card_with_its_list(self):
        o = run_cases(r'''
out.first = open([save('sdimg_SAVEDATASARC0000'), save('sdimg_SAVEDATASARC0002', {decrypt: 'running'})], 'SARC0001', 'money');
''')
        view = o['first']['view']
        self.assertIn('<section id="panel" class="dec-panel"', view)       # the save open is the one being decrypted
        self.assertEqual(view.count('data-act="return-pick"'), 2)
        self.assertIn('name shows once decrypted', view[view.index('class="panel return-file"'):])


class Texts(unittest.TestCase):
    def test_no_text_points_at_a_save_row_above(self):
        self.assertNotIn("'<span>Choose a save above.</span>'", JS)
        self.assertNotIn('Choose the save it replaces above.', PANEL)
        self.assertNotIn('\u2014', PANEL)

    def test_the_autosave_offer(self):
        self.assertIn("'Replace the Autosave with your file?'", PANEL)

    def test_every_new_text_in_14_languages_without_dashes(self):
        self.assertEqual(len(LANGS), 15)
        for code, table in LANGS.items():
            for k in NEW:
                self.assertIn(k, table, (code, k[:40]))
                self.assertTrue(table[k].strip(), (code, k[:40]))
                self.assertNotIn('\u2014', table[k], code)
                self.assertNotIn('\u2013', table[k], code)
                self.assertEqual('{0}' in k, '{0}' in table[k], (code, k[:40]))
                if 'PS5' in k:
                    self.assertIn('PS5', table[k], (code, k[:40]))
        for k in NEW:
            self.assertNotIn('\u2014', k)


if __name__ == '__main__':
    unittest.main()
