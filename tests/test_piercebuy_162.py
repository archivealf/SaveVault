# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #400 again (XAgarthaX, PS5, 1.61.0): with the Vicki or Mandy look written on Lucia, piercings she then bought
in the game and took off again in the game's studio came back after every save and reload; with her own look they
stayed off, and "Remove Lucia's hair, make-up and tattoos" cleared them (engine/lookrepair.py PIERCINGS THAT COME BACK
UNDER ANOTHER CHARACTER'S FACE).

1.61.0 and 1.61.1 take her piercings out of the look records only when a look is written, so a piercing bought later
isn't touched. The game puts a bought piercing in each look record that holds her head; with another face on, the
outfit she has on holds that face too, and which record the studio clears then isn't known. So "Take the piercings out
of every look record" (lookrepair.take_piercings, the page's lookPiercings) takes every piercing out of the look
records and the shop's face piercings out of every record, whichever record kept one: hair, make-up, tattoos and her
rows stay; it works on a save written before; the same edit again changes nothing."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import shutil
import tempfile
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import lookrepair as R
import money
import nodescript
import savedit
import test_mandysave_157 as MS
import test_piercings_161 as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
SAVES = pathlib.Path('/home/helm/projects/gta-6-save/saves')
RESEARCH = pathlib.Path('/home/helm/projects/gta-6-save/research')
SHOP = ['%08x' % h for h in T.SHOP]
BOUGHT = ['906a3109', 'd9a99157']          # two more of the shop's face piercings, bought after the look was written
EAR = '%08x' % T.EAR                       # an ear piercing of the wardrobe list (4)
LOOK, LOOK2, WORN, SAVED = (('%08x' % x) for x in (T.LOOK, T.LOOK2, T.WORN, T.SAVED))
EDIT = {'experimental': True, 'lucia': True}


def put(b, slot, kits, who='lucia'):
    """The save with these kits (at the base state) after the first kit of the record `slot`, as the game writes a
    bought piercing among her kits; every other byte kept."""
    s = fl.Save(b)
    t = s.text(L.LOOKS)
    m = L._entry(t, who)
    for ra, _ in fl.elements(t, m[L.K_SAVED][0]):
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        if t[slice(*rm['$key'])] == b'"0x%s"' % slot.encode():
            first = next(iter(fl.elements(t, rm[L.K_KITS][0])))
            add = b''.join(b',{"$0x65121749":{"$data":"0x%s"},"$0x3eaddcd7":{"$data":"0x%08x"}}' % (k.encode(), T.BASE) for k in kits)
            s.set_text(L.LOOKS, t[:first[1]] + add + t[first[1]:])
            return s.build()
    raise KeyError(slot)


def kits(b, slot, who='lucia'):
    return MS.kits(b, int(slot, 16), who)


def secs(b):
    """The file's sections (adding kits makes the file longer and the build never makes it shorter again, so two saves
    with the same sections are the same save)."""
    return fl.Save(b).secs


def bought(b, slots=(LOOK, LOOK2, WORN)):
    """b after the game sold her BOUGHT: in each of these records."""
    for sl in slots:
        b = put(b, sl, BOUGHT)
    return b


def vicki_then_bought(slots=(LOOK, LOOK2, WORN)):
    """(the own save, its kept copy, the Vicki save as 1.61.1 writes it, then the piercings bought with Vicki on)."""
    b = T.save()
    own = L.read(b)['characters']['lucia']['own']
    out, _ = T.go(b, 'vicki')
    return b, own, out, bought(out, slots)


def pierced(b, who='lucia'):
    """{record: [piercings]} over every record of the character (outfits included)."""
    out = {}
    for r in MS.ent(b, who)[L.P.K_SAVED]:
        ks = [k[L.P.K_KIT]['$data'][2:] for k in r.get(L.P.K_KITS) or []]
        p = [k for k in ks if L.look_piercing(k)]
        if p:
            out[r['$key'][2:]] = p
    return out


class Engine(unittest.TestCase):
    def test_vicki_leaves_none_then_bought_ones_come_out(self):
        _, _, out, b = vicki_then_bought()
        self.assertEqual({k: v for k, v in pierced(out).items() if k != WORN}, {})     # 1.61.1's write: none in her looks
        self.assertEqual(L.read(b)['characters']['lucia']['now'], 'vicki')
        self.assertEqual(L.read(b)['characters']['lucia']['lookPiercings'], 6)
        self.assertEqual(R.pierce_count(b), 6)
        got, log = R.take_piercings(b)
        for sl in (LOOK, LOOK2, WORN):
            self.assertFalse(set(BOUGHT) & set(kits(got, sl)), sl)
        self.assertEqual(log[0]['label'], 'Piercings taken out of every look record (Lucia)')
        self.assertEqual((log[0]['from'], log[0]['to'], log[0]['kits'], log[0]['records']), (6, 0, sorted(BOUGHT), sorted([LOOK, LOOK2, WORN])))
        self.assertTrue(log[0]['experimental'])
        self.assertEqual(secs(got), secs(out))           # exactly the Vicki save as written, nothing else changed
        self.assertEqual(R.take_piercings(got), (got, []))
        self.assertNotIn('lookPiercings', L.read(got)['characters']['lucia'])
        self.assertEqual(L.read(got)['characters']['lucia']['now'], 'vicki')

    def test_whichever_record_kept_it(self):
        """Whatever record the studio cleared, the one that kept the piercing loses it."""
        for slots in ((LOOK,), (LOOK2,), (WORN,), (SAVED,), (LOOK2, WORN)):
            _, _, out, b = vicki_then_bought(slots)
            got, _ = R.take_piercings(b)
            self.assertEqual(secs(got), secs(out), slots)

    def test_own_look_save_written_before(self):
        """A save with her own look, piercings in her looks, an ear piercing in a look and in the outfit she has on, the
        shop's in that outfit: every piercing out of the looks, the shop's out of the outfit, the earring kept there."""
        b = T.save()
        got, log = R.take_piercings(b)
        for sl in (LOOK, LOOK2):
            self.assertEqual([k for k in kits(got, sl) if L.look_piercing(k)], [], sl)
            self.assertEqual([k for k in kits(got, sl) if not L.look_piercing(k)], [k for k in kits(b, sl) if not L.look_piercing(k)], sl)
        self.assertEqual(kits(got, WORN), [k for k in kits(b, WORN) if k not in SHOP])
        self.assertIn(EAR, kits(got, WORN))
        self.assertEqual(L.read(got)['characters']['lucia']['now'], 'own')
        self.assertEqual(R.take_piercings(got), (got, []))

    def test_only_the_looks_section_changes(self):
        _, _, _, b = vicki_then_bought()
        got, _ = R.take_piercings(b)
        s0, s1 = fl.Save(b), fl.Save(got)
        self.assertEqual(len(s0.secs), len(s1.secs))
        for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
            if i != s0.index(L.LOOKS):
                self.assertEqual(x, y, i)
        self.assertEqual(s1.text(money.SEC_INV), s0.text(money.SEC_INV))        # she still owns them

    def test_saved_outfit_keeps_its_earring(self):
        b = put(put(T.save(), SAVED, [SHOP[0]]), SAVED, [EAR])
        got, _ = R.take_piercings(b)
        self.assertNotIn(SHOP[0], kits(got, SAVED))
        self.assertIn(EAR, kits(got, SAVED))

    def test_put_back_still_works(self):
        """The kept copy of her own look still goes back after the repair (kept() never counts a piercing)."""
        b, own, _, after = vicki_then_bought()
        got, _ = R.take_piercings(after)
        back, _ = MS.go(got, restore=own)
        self.assertEqual(secs(back), secs(b))

    def test_nothing_to_take(self):
        b = T.go(T.save(pierce=()), 'vicki')[0]
        self.assertEqual(R.take_piercings(b), (b, []))
        self.assertEqual(R.pierce_count(b), 0)
        self.assertEqual(R.apply_piercings(b, EDIT), (b, []))

    def test_request_shape(self):
        b = T.save()
        for bad in (None, [], {'lucia': True, 'experimental': True, 'kenny': True}, {'experimental': True, 'lucia': 1},
                    {'experimental': True, 'lucia': 'yes'}):
            with self.assertRaises(fl.FeatureError) as e:
                R.apply_piercings(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)
        for off in ({'lucia': True}, {'experimental': 'true', 'lucia': True}):
            with self.assertRaises(fl.FeatureError) as e:
                R.apply_piercings(b, off)
            self.assertEqual(str(e.exception), 'experimental_off')
        out, log = R.apply_piercings(b, EDIT)
        self.assertEqual([x['character'] for x in log], ['lucia'])
        self.assertEqual(R.apply_piercings(out, EDIT), (out, []))

    def test_odd_record_refused(self):
        """A record to change holding a kit not written the game's way: refused, nothing written."""
        b = T.save()
        s = fl.Save(b)
        t = s.text(L.LOOKS)
        i = t.index(b'{"$0x65121749":{"$data":"0x%s"}' % SHOP[0].encode())
        s.set_text(L.LOOKS, t[:i] + b'{"$0x65121749":{"$data":"0x12345678"},"$0x3eaddcd7":{"$data":"0x44e21c90"},"x":1},' + t[i:])
        with self.assertRaises(fl.FeatureError) as e:
            R.take_piercings(s.build())
        self.assertEqual(str(e.exception), 'look_layout')

    def test_through_savedit(self):
        """The page's edit: after a look picked in the same edit too, and on its own."""
        _, _, out, b = vicki_then_bought()
        got, log = savedit.apply(b, {'lookPiercings': EDIT})
        self.assertEqual(secs(got), secs(out))
        self.assertIn('lookpiercings', [x.get('feature') for x in log])
        b2 = T.save()
        both, log = savedit.apply(b2, {'charLooks': {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': T.ALL}}, 'lookPiercings': EDIT})
        self.assertEqual(pierced(both), {})
        self.assertEqual(L.read(both)['characters']['lucia']['now'], 'vicki')

    def test_server_takes_the_part(self):
        import app
        self.assertEqual(app.patch_edits({'lookPiercings': EDIT})['lookPiercings'], EDIT)
        with self.assertRaises(ValueError):
            app.patch_edits({'lookPiercings': [1]})

    def test_no_em_dash(self):
        for f in (R.pierce_plan, R.take_piercings, R.apply_piercings, R.pierce_count):
            self.assertNotIn('—', f.__doc__)
        self.assertNotIn('—', R.__doc__)


def _load(p):
    if '::' in str(p):
        z, n = str(p).split('::', 1)
        with zipfile.ZipFile(z) as f:
            return f.read(n)
    return pathlib.Path(p).read_bytes()


GAME = [(SAVES / 'SARC0009', 'own', 9), (str(SAVES / 'Grand_Theft_Auto_VI_PPSA01547_dec_MANDY.zip') + '::sdimg_SAVEDATASARC0000/SARC0000', 'own', 10),
        (RESEARCH / 'swapsaves-159' / 'general-1580837695200960702' / 'SARC0001_1', 'tal_sr', 10)]


@unittest.skipUnless((SAVES / 'SARC0009').exists(), 'the saves are not on this machine')
class GameWritten(unittest.TestCase):
    def test_saves_on_hand(self):
        """A game-written save with three bought piercings in her three looks; the MANDY download's slot with five in two
        of them (13cbed55 is an older copy without them); a Sexyy Red look written before 1.61.0 over five."""
        for p, now, n in GAME:
            if not pathlib.Path(str(p).split('::')[0]).exists():
                continue
            b = _load(p)
            self.assertEqual(L.read(b)['characters']['lucia'].get('lookPiercings'), n, p)
            got, log = R.take_piercings(b)
            self.assertEqual(log[0]['from'], n, p)
            t = fl.Save(got).text(L.LOOKS)
            self.assertEqual([k for _, _, kits in L.records(t, 'lucia') for k, _ in kits if L.look_piercing(k)], [], p)
            self.assertEqual(fl.Save(got).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV), p)
            self.assertEqual(L.read(got)['characters']['lucia']['now'], now, p)
            self.assertEqual(R.take_piercings(got), (got, []), p)

    def test_owned_and_off_is_the_games_own_state(self):
        """The game's own take-off with her own face: five rows, no kit in any record (the state the repair leaves)."""
        z = SAVES / '20261206-175125.zip'
        if not z.exists():
            self.skipTest('the download is not on this machine')
        b = _load(str(z) + '::20261206-175125/dec/sdimg_SAVEDATASARC0000/SARC0000')
        self.assertEqual(L.shop_piercings(b, 'lucia'), 5)
        self.assertEqual(R.pierce_count(b), 0)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), O = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f', tab: 'wardrobe'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, sign: r => `<sign:${r}>`, EXP: true,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: (m) => { ctx.last = m; },
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  api: async () => null, setTimeout: f => { ctx.pending = f(); }, confirm: () => false,
  JSON, Object, Array, Number, console, Promise,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.EXPORTS = {wdCharLooksStage, onCharLooks, lpReview};', ctx);
const A = ctx.EXPORTS, out = {};
(async () => {
  out.card = A.wdCharLooksStage({file: 'f'}, 'lucia');
  await A.onCharLooks('cl-pierce', {dataset: {who: 'lucia'}});
  out.staged = JSON.stringify(ctx.D.lookPiercings || null);
  out.stagedCard = A.wdCharLooksStage({file: 'f'}, 'lucia');
  out.review = A.lpReview(ctx.D.lookPiercings);
  await A.onCharLooks('cl-pierce', {dataset: {who: 'lucia'}});
  out.undone = JSON.stringify(ctx.D.lookPiercings || null);
  ctx.EXP = false;
  out.offCard = A.wdCharLooksStage({file: 'f'}, 'lucia');
  await A.onCharLooks('cl-pierce', {dataset: {who: 'lucia'}});
  out.offStaged = JSON.stringify(ctx.D.lookPiercings || null);
  ctx.EXP = true;
  ctx.S.items.f.charLooks = O;
  out.ownCard = A.wdCharLooksStage({file: 'f'}, 'lucia');
  out.bad = [A.lpReview({lucia: 1, jason: true, kenny: true}).length, A.lpReview(null).length];
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b, _, _, after = vicki_then_bought()
        with tempfile.TemporaryDirectory() as d:
            f, o = os.path.join(d, 'read.json'), os.path.join(d, 'own.json')
            with open(f, 'w') as fh:
                json.dump(L.read(after), fh)
            with open(o, 'w') as fh:
                json.dump(L.read(b), fh)                        # her own look, piercings worn: nothing offered
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f, o], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_offered_under_another_face(self):
        h = self.r['card']
        self.assertIn('class="callout info cl-pierce-fix"', h)
        self.assertIn('Piercings come back after you take them off?', h)
        self.assertIn('Take the piercings out of every look record (6)', h)
        self.assertIn('data-act="cl-pierce" data-who="lucia"', h)
        self.assertNotIn('cl-pierce-fix', self.r['ownCard'])

    def test_staged_and_undone(self):
        self.assertEqual(json.loads(self.r['staged']), {'lucia': True})
        self.assertIn('The piercings come out of every look record when you save.', self.r['stagedCard'])
        self.assertIn('Keep the piercings', self.r['stagedCard'])
        self.assertEqual(self.r['review'], [{'label': 'Lucia’s piercings come out of every look record', 'plain': 'Experimental, not tested on a PS5 yet'}])
        self.assertEqual(self.r['undone'], 'null')
        self.assertEqual(self.r['bad'], [1, 0])

    def test_experimental_gate(self):
        self.assertRegex(self.r['offCard'], r'data-act="cl-pierce"[^>]*disabled')
        self.assertEqual(self.r['offStaged'], 'null')

    def test_wiring(self):
        self.assertIn("'ns-pierce': 'cl-pierce'", APP)
        self.assertIn("clPierceFixHtml(s, who, c, 'ns')", APP)
        self.assertIn('lookPiercings: {experimental: true, ...lpEdit(d.lookPiercings)}', APP)
        self.assertIn('lpCount(d.lookPiercings)', APP)
        # the draft's helpers sit beside draftOf: the draft code's tests run that part of the page alone
        part = APP[APP.index('  const draftOf = file =>'):APP.index('  const dirty = s =>')]
        self.assertIn('const lpEdit = ', part)
        self.assertIn('const lpCount = ', part)
        self.assertIn('.concat(lpReview(d.lookPiercings))', APP)
        self.assertIn("lookPiercings: 'Character looks'", APP)
        self.assertIn('!d.lookPiercings', APP)


class Words(unittest.TestCase):
    EN = ['Piercings come back after you take them off?',
          'With another character’s face on, a piercing bought in the game and taken off again in the game’s studio can come back after every save and reload.',
          'This takes every piercing out of the look records, and the shop’s face piercings out of the outfits too. Hair, make-up and tattoos stay. The piercings stay bought, so you can put one on again in the game.',
          'The piercings come out of every look record when you save.',
          'Keep the piercings',
          'Lucia’s piercings come out of every look record',
          'Jason’s piercings come out of every look record']
    KEYS = EN + ['Take the piercings out of every look record ({0})',
                 'Piercings taken out of every look record (Lucia)', 'Piercings taken out of every look record (Jason)']

    def test_on_the_page(self):
        for s in self.EN:
            self.assertIn(s, APP)
        self.assertIn('Take the piercings out of every look record (${nf.format(n)})', APP)
        self.assertIn("'Piercings taken out of every look record (%s)' % P.NAME[who]", (ROOT / 'engine' / 'lookrepair.py').read_text(encoding='utf-8'))

    def test_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.KEYS:
                self.assertTrue(d.get(s) and d[s] != s, (code, s))
                self.assertNotIn('—', d[s], (code, s))
                self.assertEqual(re.findall(r'\{\d+\}', s), re.findall(r'\{\d+\}', d[s]), (code, s))

    def test_no_em_dash(self):
        for s in self.KEYS:
            self.assertNotIn('—', s)


if __name__ == '__main__':
    unittest.main()
