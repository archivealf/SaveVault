"""1.61.0 (lookback; Discord thread 1581567596443213937, chcow1: "Why does Mandy keep spawning in"; dari.anis with a
Vicki body, luniipaws with body scaling): the kept copy of the own look stops matching once the game rewrites the look
records after a swap, and "Put back" refused (restore_mismatch) with no way back but the game's start look.

* restore_check() (POST /api/charlooks/check) tells the page before Save edits whether the copy still matches and
  whether PUT IT BACK ANYWAY can write it; nothing is written.
* {'restore': {..., 'anyway': True}} writes the copy's own face, hair and body over each look record as it is now (the
  'own' write, with the player's kits): every kit of the records the game added since stays; the result reads as the
  own look; the same edit again changes nothing; body sliders go with the rest of the body; the kept barber row goes
  back where it fits. Refused (restore_invalid) for a copy that isn't the player's own look.
* On game-written saves when they are on this machine: an own copy from one slot over the working Mandy saves of the
  same PS5 (the game's own rewrite of a swapped look): refused exactly, written anyway, read back as her own.
* The card says why and offers the ways back (Put it back anyway with a confirm, the look the game gives, an earlier
  download, the Barber, body sliders and Character looks); "Take every slider out of the save" shows with the sliders
  closed; the words are in all 14 languages."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import tempfile
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import money
import nodescript
import test_charlooks_157 as CL
import test_bodysliders_1591 as BS

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
SRV = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
SAVES = pathlib.Path('/home/helm/projects/gta-6-save/saves')
PS5_ZIP = SAVES / 'Grand_Theft_Auto_VI_PPSA01547_dec_MANDY.zip'
EARLY = SAVES / 'SARC0005'
GARMENT = 0x2d1479a3                       # a kit outside the three groups: something she got after the copy was kept


def swapped(pid='mandy', **extra):
    """(the save the copy was kept from, its copy, the save as the game wrote it after the swap: one more kit in her
    base look record, then the look)."""
    b = CL.save()
    own = L.read(b)['characters']['lucia']['own']
    later = CL.save({CL.LOOK: (CL.her_look() + [(GARMENT, CL.BASE)], 0, 0)})
    out, _ = CL.go(later, preset=pid, **extra)
    return b, own, later, out


class Engine(unittest.TestCase):
    def test_exact_put_back_refused_then_anyway(self):
        for pid in ('mandy', 'vicki', 'andrea'):
            _, own, later, out = swapped(pid)
            with self.assertRaises(fl.FeatureError) as e:
                CL.go(out, restore=own)
            self.assertEqual(str(e.exception), 'restore_mismatch', pid)
            self.assertEqual(L.restore_check(out, 'lucia', own), {'match': False, 'anyway': True, 'problem': 'restore_mismatch'})
            back, log = CL.go(out, restore={**own, 'anyway': True})
            self.assertEqual((log[0]['look'], log[0]['anyway'], log[0]['label']), ('restore', True, 'Own look put back anyway (Lucia)'))
            for slot in (CL.LOOK, CL.LOOK2):        # each record: its own kits from the copy, the garment got since kept
                self.assertEqual(sorted(CL.kits(back, 'lucia', slot)), sorted(CL.kits(later, 'lucia', slot)), (pid, hex(slot)))
            self.assertIn(('%08x' % GARMENT, '%08x' % CL.BASE), CL.kits(back, 'lucia', CL.LOOK))
            self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own', pid)
            self.assertEqual(CL.go(back, restore={**own, 'anyway': True}), (back, []), pid)     # the same edit again
            # the save as it is now: nothing but the look section changed
            s0, s1 = fl.Save(out), fl.Save(back)
            self.assertEqual([x for i, x in enumerate(s0.secs) if i != s0.index(L.LOOKS)],
                             [x for i, x in enumerate(s1.secs) if i != s1.index(L.LOOKS)])

    def test_check_when_it_matches(self):
        b = CL.save()
        own = L.read(b)['characters']['lucia']['own']
        out, _ = CL.go(b, preset='mandy')
        self.assertEqual(L.restore_check(out, 'lucia', own), {'match': True, 'anyway': False, 'problem': None})
        self.assertEqual(L.restore_check(out, 'lucia', {**own, 'anyway': True})['match'], True)   # the exact way first

    def test_not_the_own_look(self):
        """A copy without the player's own head, or with another character's head, is refused (restore_invalid)."""
        _, own, _, out = swapped()
        mandy = L.records(fl.Save(out).text(L.LOOKS), 'lucia')
        theirs = {'%08x' % s: [list(x) for x in k] for s, _, k in mandy}
        for bad in (theirs, {k: v + [[L.PRESETS[('lucia', 'mandy')]['face'][0][0], '44e21c90']] for k, v in own['records'].items()}):
            with self.assertRaises(fl.FeatureError) as e:
                CL.go(out, restore={'records': bad, 'anyway': True})
            self.assertEqual(str(e.exception), 'restore_invalid')
            self.assertFalse(L.restore_check(out, 'lucia', {'records': bad})['anyway'])

    def test_requests(self):
        _, own, _, out = swapped()
        for c in ({'restore': {**own, 'anyway': False}}, {'restore': {**own, 'anyway': 1}},
                  {'restore': {**own, 'anyway': True}, 'shape': BS.pick(Chest_volume=1.0)}):
            with self.assertRaises(fl.FeatureError) as e:
                L.apply(out, {'experimental': True, 'lucia': c})
            self.assertEqual(str(e.exception), 'bad_request', c)
        with self.assertRaises(fl.FeatureError) as e:
            L.apply(out, {'lucia': {'restore': {**own, 'anyway': True}}})
        self.assertEqual(str(e.exception), 'experimental_off')
        for who, r in (('nobody', own), ('lucia', [])):
            with self.assertRaises(fl.FeatureError):
                L.restore_check(out, who, r)

    def test_body_sliders_go_with_it(self):
        """luniipaws: the sliders written after the copy was kept come out with the rest of the body."""
        b = CL.save()
        own = L.read(b)['characters']['lucia']['own']
        later = CL.save({CL.LOOK: (CL.her_look() + [(GARMENT, CL.BASE)], 0, 0)})
        out, _ = CL.go(later, shape=BS.pick(Chest_volume=1.0, Weight_butt=0.8))
        out, _ = CL.go(out, preset='vicki', shape=BS.pick(Chest_volume=0.5))
        self.assertTrue(L.read(out)['characters']['lucia']['shape'])
        back, _ = CL.go(out, restore={**own, 'anyway': True})
        self.assertEqual(L.read(back)['characters']['lucia']['shape'], {})
        self.assertEqual(sorted(CL.kits(back, 'lucia', CL.LOOK)), sorted(CL.kits(later, 'lucia', CL.LOOK)))

    def test_jason(self):
        b = CL.save()
        own = L.read(b)['characters']['jason']['own']
        jp = next(p for (w, p), x in L.PRESETS.items() if w == 'jason' and x.get('src') == 'game')
        out, _ = CL.go(b, 'jason', preset=jp)
        recs = {k: v + [['%08x' % GARMENT, '44e21c90']] for k, v in own['records'].items() if k != '9d26590d'}
        self.assertEqual(L.restore_check(out, 'jason', {'records': recs})['anyway'], True)
        back, log = CL.go(out, 'jason', restore={'records': recs, 'anyway': True})
        self.assertEqual(log[0]['label'], 'Own look put back anyway (Jason)')
        self.assertEqual(sorted(CL.kits(back, 'jason', CL.LOOK)), sorted(CL.kits(b, 'jason', CL.LOOK)))
        self.assertEqual(L.read(back)['characters']['jason']['now'], 'own')

    @unittest.skipUnless(EARLY.exists(), 'the saves are not on this machine')
    def test_barber_row_back(self):
        """A game-written save with her barber row: a look with hair takes it out, Put it back anyway returns it."""
        b = EARLY.read_bytes()
        own = L.read(b)['characters']['lucia']['own']
        self.assertEqual(own['barber']['item'], 'a6beb8f3')
        bad = {**own, 'records': {k: v + [['%08x' % GARMENT, '44e21c90']] if k == '3db5f65a' else v for k, v in own['records'].items()}}
        out, _ = CL.go(b, preset='mandy')
        back, log = CL.go(out, restore={**bad, 'anyway': True})
        self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('back', 'a6beb8f3'))
        self.assertEqual(fl.Save(back).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV))
        self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own')
        self.assertEqual(CL.go(back, restore={**bad, 'anyway': True}), (back, []))


@unittest.skipUnless(PS5_ZIP.exists(), 'the saves are not on this machine')
class GameWritten(unittest.TestCase):
    def test_own_copy_over_the_games_mandy_saves(self):
        """The same PS5's slots: her own look in SARC0000, the working Mandy saves SARC0005 and SARC0012 as the game
        rewrote them. The copy doesn't match them (chcow1's refusal); anyway, it reads back as her own look."""
        with zipfile.ZipFile(PS5_ZIP) as z:
            own = L.read(z.read('sdimg_SAVEDATASARC0000/SARC0000'))['characters']['lucia']['own']
            for n in ('0005', '0012'):
                b = z.read('sdimg_SAVEDATASARC%s/SARC%s' % (n, n))
                self.assertEqual(L.read(b)['characters']['lucia']['now'], 'mandy')
                self.assertEqual(L.restore_check(b, 'lucia', own), {'match': False, 'anyway': True, 'problem': 'restore_mismatch'}, n)
                back, log = CL.go(b, restore={**own, 'anyway': True})
                self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own', n)
                self.assertTrue(log[0]['anyway'])
                self.assertEqual(CL.go(back, restore={**own, 'anyway': True}), (back, []), n)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), own = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {'sg-charlooks-own': JSON.stringify({'f|lucia': {...own, at: 1}})}, sent = [];
let answer = {match: false, anyway: true, problem: 'restore_mismatch'}, sure = false;
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f', tab: 'wardrobe'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, sign: r => `<sign:${r}>`, EXP: true,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: (m) => { ctx.last = m; },
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  api: async (u, body) => { sent.push([u, body]); return answer; }, setTimeout: f => { ctx.pending = f(); }, confirm: m => { ctx.asked = m; return sure; },
  JSON, Object, Array, Number, console, Promise,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.EXPORTS = {wdCharLooksStage, onCharLooks, clEdit, clKept};', ctx);
const A = ctx.EXPORTS, out = {};
(async () => {
  out.first = A.wdCharLooksStage({file: 'f'}, 'lucia');
  await ctx.pending;
  out.sent = sent.map(([u, b]) => [u, b.who, Object.keys(b.restore).sort(), b.file]);
  out.card = A.wdCharLooksStage({file: 'f'}, 'lucia');
  out.again = sent.length;                                       // checked once per copy
  await A.onCharLooks('cl-anyway', {dataset: {who: 'lucia'}});
  out.notSure = JSON.stringify(ctx.D.charLooks || null);
  out.asked = ctx.asked;
  sure = true;
  await A.onCharLooks('cl-anyway', {dataset: {who: 'lucia'}});
  out.staged = A.clEdit(ctx.D.charLooks);
  out.stagedCard = A.wdCharLooksStage({file: 'f'}, 'lucia');
  ctx.D = {};
  // no answer from the engine: Put back is offered as before
  R.kb = null; answer = null;
  A.wdCharLooksStage({file: 'f'}, 'lucia'); await ctx.pending;
  out.noAnswer = A.wdCharLooksStage({file: 'f'}, 'lucia');
  // the copy matches: Put back as before
  R.kb = null; answer = {match: true, anyway: false, problem: null};
  A.wdCharLooksStage({file: 'f'}, 'lucia'); await ctx.pending;
  out.match = A.wdCharLooksStage({file: 'f'}, 'lucia');
  // anyway not possible: the look the game gives, the earlier download and the rebuild
  R.kb = null; answer = {match: false, anyway: false, problem: 'restore_mismatch'};
  A.wdCharLooksStage({file: 'f'}, 'lucia'); await ctx.pending;
  out.noAnyway = A.wdCharLooksStage({file: 'f'}, 'lucia');
  // sliders in the save: the way to take them out shows with the sliders closed
  R.characters.lucia.shape = {[R.sliders[0].id]: R.sliders[0].opts[0][1]};
  out.sliders = A.wdCharLooksStage({file: 'f'}, 'lucia');
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b, cls.own, _, cls.out = swapped()
        with tempfile.TemporaryDirectory() as d:
            f, o = os.path.join(d, 'read.json'), os.path.join(d, 'own.json')
            with open(f, 'w') as fh:
                json.dump(L.read(cls.out), fh)
            with open(o, 'w') as fh:
                json.dump(cls.own, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f, o], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_checked_before_offered(self):
        self.assertEqual(self.r['sent'], [['/api/charlooks/check', 'lucia', ['records', 'size', 'worn'], 'f']])
        self.assertEqual(self.r['again'], 1)
        self.assertIn('data-act="cl-restore"', self.r['first'])          # while the check runs: as before

    def test_the_card_says_the_ways_back(self):
        h = self.r['card']
        self.assertIn('class="callout warn cl-lookback"', h)
        self.assertNotIn('data-act="cl-restore"', h)
        for s in ('The kept copy of Lucia’s own look doesn’t match this save any more.', 'Put Lucia’s own look back anyway',
                  'Put back the look the game gives Lucia', 'Earlier downloads', 'Take every slider out of the save under Body sliders'):
            self.assertIn(s, h)
        self.assertIn('data-act="cl-anyway"', h)
        self.assertIn('data-act="cl-own"', h)
        h = self.r['noAnyway']
        self.assertIn('class="callout warn cl-lookback"', h)
        self.assertNotIn('cl-anyway', h)
        self.assertIn('data-act="cl-own"', h)
        for k in ('match', 'noAnswer'):
            self.assertNotIn('cl-lookback', self.r[k], k)
            self.assertIn('data-act="cl-restore"', self.r[k], k)

    def test_anyway_after_a_confirm(self):
        self.assertEqual(self.r['notSure'], 'null')
        self.assertTrue(self.r['asked'].startswith('Put Lucia’s own look back anyway?'))
        st = self.r['staged']['lucia']['restore']
        self.assertTrue(st['anyway'])
        self.assertNotIn('size', st)                                      # not byte for byte
        self.assertNotIn('worn', st)
        self.assertIn('Lucia’s own look goes back when you save.', self.r['stagedCard'])
        back, log = L.apply(self.out, {'experimental': True, **self.r['staged']})    # what the page sends is taken
        self.assertTrue(log[0]['anyway'])
        self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own')

    def test_slider_reset_easy_to_find(self):
        h = self.r['sliders']
        self.assertIn('data-act="ns-body"', h)                             # 1.62.0: a link to Body sliders
        self.assertIn('data-act="cl-sl-clear" data-all="save"', h)

    def test_wiring(self):
        self.assertIn("'ns-anyway': 'cl-anyway'", APP)
        self.assertIn("'/api/charlooks/check'", SRV)
        self.assertIn('save_restore_invalid:', APP)


class Words(unittest.TestCase):
    EN = ['The kept copy of Lucia’s own look doesn’t match this save any more.',
          'The kept copy of Jason’s own look doesn’t match this save any more.',
          'The game rewrote the look records when it saved after the swap (clothes, tattoos or make-up got since count too), so the copy can’t go back exactly. Ways back:',
          'Put Lucia’s own look back anyway', 'Put Jason’s own look back anyway',
          'The face, hair and body from the kept copy replace the look on now. Clothes and what was bought since stay as they are.',
          'Or the face, hair and body the game gives the character at the start.',
          'Or open a download from before the swap under Earlier downloads and send that save back. Anything played since then isn’t in it.',
          'Or rebuild the look by hand: the Barber for hair and beard, Take every slider out of the save under Body sliders for the body, and Character looks.',
          'Put Lucia’s own look back anyway? The face, hair and body from the kept copy replace the look she has now. Her clothes and what she got since stay. Experimental: keep a backup of your save.',
          'Put Jason’s own look back anyway? The face, hair and body from the kept copy replace the look he has now. His clothes and what he got since stay. Experimental: keep a backup of your save.',
          'The kept copy of the own look can’t be put back: it doesn’t hold the character’s own face. Use “Put back the look the game gives” instead.']

    def test_on_the_page(self):
        for s in self.EN:
            self.assertIn(s, APP)

    def test_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s) and d[s] != s, (code, s))
                self.assertNotIn('—', d[s], (code, s))

    def test_no_em_dash(self):
        for s in self.EN:
            self.assertNotIn('—', s)
        self.assertNotIn('—', L.kept_look.__doc__ + L.restore_check.__doc__)


if __name__ == '__main__':
    unittest.main()
