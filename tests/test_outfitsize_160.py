# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (outfitsize-160), two player reports on 1.59.5.

1. The new Wardrobe (Discord 1581313397792833556, frogy0211, Lucia): Add to my edits ended with "The outfit couldn't go
   into your edits. The Outfit editor shows why", while the outfit's options said "Nothing in this outfit needs this"
   and Cyborg mask and Necktie, model 2 needed "Allow pieces the game hasn't given Lucia (this outfit only)". The engine
   lets both through with the outfit's allowUnwritten (checked here on the synthetic save). In the Wardrobe:
     * Write to save's own check was dropped when the check a change schedules (picking the slot in the Write sheet)
       started while it was on its way, so the strip and its options kept the estimate, which can say nothing is wrong,
       while the write refused from that check. A check of the same edit is kept now, whichever came last;
     * the refusal names the pieces and the switch that lets them through (builder.stage's ids, names and need), and
       "Problems and options" opens on them; the Write sheet offers "Allow them for this outfit" itself;
     * a switch turned on that covers nothing while another is needed no longer also says "Nothing in this outfit
       needs this", and names the pieces; an outfit name the game hasn't used is listed under the third switch.
2. The Autosave's size (Discord 1581316013629382729, slowlyhurting): the Stuck story missions fix on an Autosave, then
   removing outfits, refused each time as more bytes than the limit. An edit keeps a save as long as the file it began
   from (money._rebuild's min_len), so an Autosave already over savedit.AUTOSAVE_MAX stayed over it whatever was taken
   out. Only the JSON and the game's zero bytes after it count now, the Autosave is written without the rest, and a
   refusal says when the Autosave was over the limit before any edit and what to do.
Synthetic saves only."""
import json
import pathlib
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine/ on the path)
import app  # noqa: E402
import copyedits  # noqa: E402
import money  # noqa: E402
import nodescript  # noqa: E402
import outfiteditor as X  # noqa: E402
import savedit  # noqa: E402
import test_outfits as T  # noqa: E402
import test_wardrobe3d_builder as WB  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
AUTO, MANUAL = 'sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0003'
LOG = [{'what': 'items', 'label': 'Items added'}]
CYBORG, TIE2 = '739e9f8d', '0cb5a80f'                 # Cyborg mask (costume), Necktie, model 2 (black): Lucia's try-on pieces


class EngineLetsThemThrough(unittest.TestCase):
    """The engine side of the report: refused without the outfit's switch, written with it."""
    def test_cyborg_mask_and_necktie(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN, app=None)
        kits = [[CYBORG, '44e21c90'], [TIE2, '44e21c90']]
        edit = {'lucia': {'slots': {'6d89bedc': {'kits': kits, 'label': 'cbe62f7c', 'flag': 0}}}}
        self.assertEqual(X.check_pieces(b, edit)['lucia']['6d89bedc'], {CYBORG: ['unverified_garment'], TIE2: ['unverified_garment']})
        edit['lucia']['slots']['6d89bedc']['allowUnwritten'] = True
        self.assertEqual(X.check(b, edit), {'lucia': {'6d89bedc': ['unwritten_garment']}})
        _, log = X.apply(b, edit)
        self.assertEqual(log[0]['garments'], 2)


RACE = r'''
b.mount(el); await settle();
b.apply({type: 'clear'});
b.apply({type: 'wear', id: H1});
// the engine refuses H1 (a piece the estimate takes for her own) unless the outfit allows it, after a while
let wait = 0;
host.api = async (path, body) => {
  calls.push(path);
  if (path !== '/api/outfit-editor/check') return {item: null};
  const e = body.edit.lucia, [slot, t] = Object.entries(e.slots)[0], allow = !!t.allowUnwritten;
  await new Promise(r => setTimeout(r, wait));
  const pieces = Object.fromEntries(t.kits.map(([g]) => [g, g === H1 ? [allow ? 'unwritten_garment' : 'unverified_garment'] : []]));
  return {problems: {lucia: {[slot]: allow ? ['unwritten_garment'] : []}}, pieces: {lucia: {[slot]: pieces}},
    ...(allow ? {} : {refused: 'unverified_garment', detail: H1, field: 'lucia:' + slot})};
};
out.before = b.status(H1);
// Write to save picks the slot (a change: a check comes 350 ms later) and checks at once; its answer takes 500 ms, so
// the scheduled one starts while it is on its way
wait = 500;
b.apply({type: 'slot', slot: '22222222'});
const r = await b.stage();
out.r = r;
out.status = b.status(H1);
out.words = store.get().status.lucia;
const sw = k => (html.split('<div class="wdx-sw').slice(1).find(x => x.includes(`data-wdx-b="sw-${k}"`)) || '');
out.allowNeeded = /Needed for:[\s\S]*Piece 000000a7/.test(sw('allow'));
out.moreOpen = /id="wdx-more-p" >/.test(html) || /id="wdx-more-p"\s*>/.test(html);
out.blockers = b.blockers('lucia');
await new Promise(r => setTimeout(r, 1200));                 // the scheduled check ends too: the same answer
out.after = b.status(H1);
// the untested switch turned on instead covers nothing: no "Nothing in this outfit needs this" under it, the pieces named
wait = 0;
b.apply({type: 'untested', on: true}); await b.check();
out.untested = sw('untested');
b.apply({type: 'untested', on: false});
// the outfit's switch on: written, with allowUnwritten in the target
b.apply({type: 'allow', on: true});
out.ok = await b.stage();
out.target = staged.at(-1)?.[2];
out.allowSw = sw('allow');
// a name the game hasn't used here: listed under the third switch, and the refusal says so
host.api = async (path, body) => {
  if (path !== '/api/outfit-editor/check') return {item: null};
  const [slot, t] = Object.entries(body.edit.lucia.slots)[0];
  return {problems: {lucia: {[slot]: ['unwritten_garment', ...(body.edit.lucia.acknowledgeUnverified ? [] : ['unknown_label'])]}},
    pieces: {lucia: {[slot]: Object.fromEntries(t.kits.map(([g]) => [g, g === H1 ? ['unwritten_garment'] : []]))}}};
};
await b.check();
out.labelSw = sw('ack');
out.label = await b.stage();
b.dispose();
console.log(JSON.stringify(out));
'''


@unittest.skipUnless(WB.NODE, 'Node.js is not installed')
class WardrobeWrite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = WB.node(RACE)

    def test_the_write_checks_answer_is_kept(self):
        o = self.out
        self.assertEqual(o['before'], 'safe', 'the estimate alone takes it for her own piece')
        self.assertEqual({k: o['r'][k] for k in ('ok', 'code', 'need', 'ids', 'names')},
                         {'ok': False, 'code': 'unverified_garment', 'need': 'allow', 'ids': ['000000a7'], 'names': ['Piece 000000a7']})
        self.assertEqual(o['status'], 'refused', 'the strip shows what refused the write')
        self.assertEqual(o['words'], {'000000a7': 'refused'})
        self.assertTrue(o['allowNeeded'], 'the outfit\'s switch lists the piece the write needs it for')
        self.assertTrue(o['moreOpen'], 'Problems and options opens on it')
        self.assertEqual(o['blockers'], [{'code': 'unverified_garment', 'ids': ['000000a7'], 'need': 'allow'}])
        self.assertEqual(o['after'], 'refused')

    def test_the_wrong_switch_names_the_pieces(self):
        u = self.out['untested']
        self.assertNotIn('Nothing in this outfit needs this.', u)
        self.assertIn('need “Allow pieces the game hasn’t given Lucia (this outfit only)” instead.', u)
        self.assertIn('Piece 000000a7', u)

    def test_the_switch_lets_it_through(self):
        o = self.out
        self.assertEqual(o['ok'], {'ok': True, 'code': ''})
        self.assertTrue(o['target']['allowUnwritten'])
        self.assertIn('Needed for:', o['allowSw'])

    def test_a_name_the_game_hasnt_used(self):
        o = self.out
        self.assertIn('The outfit’s name', o['labelSw'])
        self.assertEqual((o['label']['code'], o['label']['need']), ('unknown_label', 'ack'))


class WriteSheetWords(unittest.TestCase):
    """index.js: the refusal says what stops it, by the pieces' names, never "The Outfit editor shows why" (nothing was
    put in the Outfit editor's draft), and the Write sheet turns the outfit's switch on itself."""
    def test_no_pointer_to_a_page_that_cant_show_it(self):
        self.assertNotIn('The Outfit editor shows why', INDEX)
        self.assertIn('const why = writeWhy(ctx, who, r);', INDEX)
        self.assertIn("if (t.closest?.('[data-wdx-write-allow]')) { writeAllow(ctx); return; }", INDEX)
        self.assertIn('${counts.refused ? refusedHtml(ctx, who, o) : \'\'}', INDEX)

    def strings(self):
        body = INDEX[INDEX.index('const ALLOW_NEED'):INDEX.index('function show(dlg)')]
        return {s for s in re.findall(r"'([A-Z][^'\n]*)'", body) if ' ' in s} | {s for s in re.findall(r'>([A-Z][^<>${}]*)<', body)}

    def test_every_new_word_has_all_languages(self):
        words = self.strings()
        words |= {'The outfit’s name'}
        ao = re.search(r"const AUTO_OVER = '([^']+)'", JS).group(1)
        words |= {ao, *re.split(r'(?<=\.) (?=[A-Z])', ao)}
        self.assertGreater(len(words), 20)
        self.assertEqual(len(LANGS), 15)
        for s in sorted(words):
            for code, d in LANGS.items():
                with self.subTest(code=code, text=s[:50]):
                    self.assertTrue(d.get(s), 'missing')
                    self.assertNotIn('—', d[s])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', s)), sorted(re.findall(r'\{\d+\}', d[s])))
        self.assertNotIn('—', INDEX + JS[JS.index('const AUTO_OVER'):JS.index('function autoBigText')])


def run_job(fn, slots=None):
    app.start_job('patch', fn, slots=slots)
    deadline = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < deadline:
        time.sleep(0.01)
    return json.loads(json.dumps(app.JOB))


class AutosaveSize(unittest.TestCase):
    """An edit that makes the Autosave smaller: the zero bytes it kept from a bigger original don't count."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sess = sess = Path(self.tmp.name) / 'sess'
        self.slots = []
        self.save = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN, app=None)
        self.meaningful = len(money.repad(self.save))
        for name in (AUTO, MANUAL):
            inner = app.inner_name(name)
            folder = sess / 'dec' / name
            folder.mkdir(parents=True)
            (folder / inner).write_bytes(b'JSAV')
            self.slots.append({'file': name, 'inner': inner, 'dir': str(folder), 'modified': False, 'changes': [], 'applied': None})
        self.ps = [patch.dict(app.STATE, {'session': str(sess), 'slots': self.slots, 'localEdit': False, 'readyToUpload': False}),
                   patch.dict(app.JOB), patch.object(app, 'kill_proc'), patch.object(app, 'need_room'), patch.object(app, 'encrypt_and_import')]
        for p in self.ps:
            p.start()

    def tearDown(self):
        for p in reversed(self.ps):
            p.stop()
        self.tmp.cleanup()

    def original(self, data):
        (Path(self.slots[0]['dir']) / self.slots[0]['inner']).write_bytes(data)

    def test_trim_and_size(self):
        padded = self.save + b'\0' * (savedit.AUTOSAVE_MAX + 100 - len(self.save))
        self.assertEqual(len(savedit.autosave_trim(padded)), self.meaningful)
        self.assertEqual(savedit.autosave_size(padded), self.meaningful)
        self.assertEqual(savedit.autosave_trim(b'J' * 10), b'J' * 10, 'unreadable: as it is')

    def test_a_smaller_edit_of_a_big_autosave_is_saved_without_the_kept_zero_bytes(self):
        # the original's length (over the limit) kept with zero bytes, as money._rebuild's min_len does
        padded = self.save + b'\0' * (savedit.AUTOSAVE_MAX + 5000 - len(self.save))
        self.original(padded)
        with patch.object(app.savedit, 'apply', return_value=(padded, LOG)):
            job = run_job(lambda: app.job_patch(AUTO, {'outfits': {}}), [AUTO])
        self.assertEqual((job['status'], job['error']), ('done', None))
        self.assertTrue(self.slots[0]['modified'])
        written = (self.sess / 'mod' / AUTO / self.slots[0]['inner']).read_bytes()
        self.assertEqual(len(written), self.meaningful)
        self.assertEqual(written, money.repad(padded))
        self.assertTrue(any('without the zero bytes kept' in x['m'] for x in job['log']))

    def test_a_fitting_autosave_is_written_as_before(self):
        out = self.save + b'\0' * 3000                 # under the limit: its length is left alone
        with patch.object(app.savedit, 'apply', return_value=(out, LOG)):
            job = run_job(lambda: app.job_patch(AUTO, {'outfits': {}}), [AUTO])
        self.assertEqual(job['status'], 'done')
        self.assertEqual((self.sess / 'mod' / AUTO / self.slots[0]['inner']).read_bytes(), out)

    def test_over_the_limit_before_the_edits_says_so(self):
        big = savedit.AUTOSAVE_MAX + 4321
        self.original(b'J' * big)
        with patch.object(app.savedit, 'apply', return_value=(b'J' * (big - 100), LOG)):
            for fn in (lambda: app.job_patch(AUTO, {'outfits': {}}), lambda: app.job_patch_many([(AUTO, {'outfits': {}})])):
                job = run_job(fn, [AUTO])
                self.assertEqual((job['status'], job['error']['code']), ('error', 'save_autosave_too_big'))
                self.assertEqual((job['error']['size'], job['error']['limit'], job['error']['before']), (big - 100, savedit.AUTOSAVE_MAX, big))
                self.assertIn('(already %d before the edits)' % big, job['error']['detail'])
        self.assertFalse(self.slots[0]['modified'])

    def test_all_saves_carries_before_in_skipped(self):
        big = savedit.AUTOSAVE_MAX + 10
        self.original(b'J' * big)
        with patch.object(app.savedit, 'apply', side_effect=lambda d, e: ((b'J' * big, LOG) if e.get('auto') else (b'J' * 100, LOG))):
            job = run_job(lambda: app.job_patch_many([(MANUAL, {'items': {}}), (AUTO, {'items': {}, 'auto': True})]), [MANUAL, AUTO])
        self.assertEqual(job['status'], 'done')
        self.assertEqual(job['skipped'][0]['before'], big)

    def test_copy_edits_counts_the_same(self):
        padded = self.save + b'\0' * (savedit.AUTOSAVE_MAX + 100 - len(self.save))
        with patch.object(copyedits.savedit, 'apply', return_value=(padded, LOG)):
            self.assertIsNone(copyedits._try(self.save, {}, savedit.AUTOSAVE_MAX))
        with patch.object(copyedits.savedit, 'apply', return_value=(b'J' * (savedit.AUTOSAVE_MAX + 1), LOG)):
            self.assertEqual(copyedits._try(self.save, {}, savedit.AUTOSAVE_MAX), 'autosave_too_big')


CARD = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(process.argv[1], 'utf8');
const AUTO = 'sdimg_sce_sdmemory';
const slots = [{file: AUTO, inner: 'memory.dat'}];
const ctx = {S: {state: {slots}}, AUTOSAVE: AUTO, tooBig: c => c === 'save_autosave_too_big' || c === 'autosave_too_big',
  nf: new Intl.NumberFormat('en-US'), esc: String, ic: n => `<i:${n}>`, xboxUI: () => false,
  slotOf: f => slots.find(x => x.file === f), dirtySlots: () => slots, label: () => 'Autosave', pbCtx: k => ({kind: k}),
  oeErrHtml: () => '', oeFixButton: () => '', problemCard: (err, opts) => JSON.stringify({err, opts})};
vm.runInNewContext(src + ';Object.assign(globalThis, {patchError, autoBigText})', ctx);
const over = JSON.parse(ctx.patchError({code: 'save_autosave_too_big', slot: AUTO, size: 2090000, limit: 2080000, before: 2100000}, slots[0], false));
const under = JSON.parse(ctx.patchError({code: 'save_autosave_too_big', slot: AUTO, size: 2090000, limit: 2080000, before: 2000000}, slots[0], false));
console.log(JSON.stringify({over: over.opts, under: under.opts,
  skipped: ctx.autoBigText(2090000, 2080000, true, 2100000)}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class AutosaveCard(unittest.TestCase):
    def test_the_card_says_it_was_over_already(self):
        src = JS[JS.index('  function patchError('):JS.index('  // Save edits refused before any job ran')]
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
            f.write(src)
        try:
            r = nodescript.run([shutil.which('node'), '-e', CARD, f.name], capture_output=True, text=True, timeout=60)
        finally:
            pathlib.Path(f.name).unlink()
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertIn('This Autosave was already over the limit before your edits (2,100,000 bytes)', o['over']['whyHtml'])
        self.assertIn('make a manual save (pause menu, Game, Save) in any slot, empty or not', o['over']['whyHtml'])
        self.assertEqual(o['over']['steps'], ['Make a manual save in the game and edit that instead: manual saves have more room.'])
        self.assertNotIn('already over', o['under']['whyHtml'])
        self.assertEqual(o['under']['steps'][1], 'Or pick fewer items or cars.')
        self.assertIn('Your other saves are saved and ready to send. This Autosave was already over', o['skipped'])


if __name__ == '__main__':
    unittest.main()
