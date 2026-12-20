"""The clothes part for the Kodak look on Jason (1.60.0, kodakoutfit). Discord, 1.59.5 on PS5 (_woozii, thread
1581342451942166562; dattboymarr and schemebully, 1581155119725289502): in NPC swap every part of the Kodak look can be
picked but "His clothes, in the outfit he wears" is greyed out, while it can be ticked for Lucia's confirmed looks.

Why: the clothes part is only offered for a look a working save shows how to dress (a confirmed or community save's
look) or whose own pieces have a checked drawing entry (charlooks.LOOK_PIECES, kodakchain: since 1.60.0 Kodak's chain).
Every generated look's outfit holds pieces only NPCs wear (npc_only), and Kodak's five other pieces (T-shirt, cargo
shorts, sneakers, watch, rings) have no entry the game's data gives byte for byte, so they stay out on purpose. Before
1.60.0 the box was off with no word why; now the part says why, under the boxes and on the box, and points to Wear it
now with this look (npcdress), which now keeps Kodak's chain on unless the clothes put on hold a necklace of Jason's."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksnpc as NPC
import featurelib as fl
import items
import npcdress as N
import test_beardfix_158 as BF
import test_mandysave_157 as MS
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
CHAIN, KODAK = '958612ae', 'tal_kb'
NECKLACE = '60dec023'                     # one of Jason's catalogue chains, at the necklace place a94cdcc3
GARMENT = '%08x' % BF.GARMENT             # a garment of his (track pants), at another place
ALL = ['face', 'hair', 'body', 'outfit']
WHY = {
    'jason': 'Not for this look: its clothes are pieces only NPCs wear, and Save Garage puts those on only for looks a '
             'working save shows how to write. Jason keeps the clothes he has on. To change them with this look, use '
             'Wear it now with this look in the Outfit editor.',
    'lucia': 'Not for this look: its clothes are pieces only NPCs wear, and Save Garage puts those on only for looks a '
             'working save shows how to write. Lucia keeps the clothes she has on. To change them with this look, use '
             'Wear it now with this look in the Outfit editor.',
    'none': 'Not for this look: it has no clothes of its own in the game’s data.'}
REST = ('Only the chain: Kodak’s T-shirt, shorts, sneakers, watch and rings are pieces only he wears, and Save Garage '
        'can’t check the game’s drawing data for them, so Jason keeps his own clothes. To change those with this look, '
        'use Wear it now with this look in the Outfit editor.')
KEYS = (WHY['jason'], WHY['lucia'], WHY['none'], REST)


def worn(b):
    return MS.kits(b, BF.WORN, 'jason')


def kodak(b):
    return L.apply(b, {'experimental': True, 'jason': {'preset': KODAK, 'parts': ALL}})[0]


def wear(b, kits):
    return N.apply(b, {'experimental': True, 'jason': {'kits': [[k, L.BASE] for k in kits]}})


class Data(unittest.TestCase):
    def test_kodaks_outfit_is_npc_only(self):
        """cs_tal_kb's outfit: six pieces, none in an item catalogue; only the chain is one of the look's pieces."""
        row = next(x for x in NPC.LOOKS if x[0] == KODAK)
        kits = [k.split('.')[0] for k in row[9].split()]
        self.assertEqual(len(kits), 6)
        for k in kits:
            self.assertNotIn(int(k, 16), items.ITEMS, k)
            self.assertFalse(L.slot_wearable('jason', k), k)
        self.assertEqual([k for k, _ in L.LOOK_PIECES[('jason', KODAK)]['kits']], [CHAIN])
        self.assertEqual(L.PIECE_KITS - {k for d in L.RECIPE_PIECES.values() for k, _ in d['kits']}, frozenset({CHAIN}))   # 1.62.0: and Niko's

    def test_rest_in_read(self):
        """The Kodak look's pieces say why the rest of his outfit stays out ('rest'), in generated() and read()."""
        k = next(e for e in L.generated()['jason'] if e['id'] == KODAK)
        self.assertEqual(k['pieces']['rest'], REST)
        self.assertEqual(k['parts'], ALL)
        r = L.read(BF.save())
        self.assertEqual(next(e for e in r['presets']['jason'] if e['id'] == KODAK)['pieces']['rest'], REST)

    def test_every_generated_outfit_has_npc_only_pieces(self):
        """What the page's reason says: every generated look with an outfit holds pieces only NPCs wear, and none but
        Kodak has a clothes part."""
        for who, lst in L.generated().items():
            for e in lst:
                if e['outfit']:
                    self.assertGreater(e['npcOnly'], 0, (who, e['id']))
                self.assertEqual('outfit' in e['parts'], e['id'] == KODAK and who == 'jason', (who, e['id']))


class WearNow(unittest.TestCase):
    """Wear it now over the Kodak look (npcdress): his chain stays on, unless a necklace of Jason's is put on."""

    def setUp(self):
        self.a = kodak(BF.save([NECKLACE]))
        self.assertEqual(worn(self.a)[-1], CHAIN)
        self.assertNotIn(NECKLACE, worn(self.a))

    def test_chain_stays(self):
        x, log = wear(self.a, [GARMENT])
        self.assertEqual(worn(x), worn(self.a))                   # the garment was on already: nothing else moves
        self.assertEqual(N.kept_pieces('jason', [(k, L.BASE) for k in worn(self.a)], [(GARMENT, L.BASE)]), {CHAIN})
        self.assertEqual(wear(x, [GARMENT]), (x, []))             # the same again: nothing
        self.assertEqual(log[-1]['what'], 'npcdress')

    def test_necklace_takes_its_place(self):
        x, _ = wear(self.a, [GARMENT, NECKLACE])
        w = worn(x)
        self.assertIn(NECKLACE, w)
        self.assertNotIn(CHAIN, w)
        self.assertEqual(wear(x, [GARMENT, NECKLACE]), (x, []))

    def test_look_pieces_stay(self):
        """The look's drawn pieces, its cache and pointers stay as they are either way."""
        for kits in ([GARMENT], [GARMENT, NECKLACE]):
            x, _ = wear(self.a, kits)
            self.assertEqual(N.read(x)['jason']['pieces'], N.read(self.a)['jason']['pieces'], kits)
            self.assertTrue(N.read(x)['jason']['on'], kits)

    def test_chain_alone_is_still_npc_only(self):
        """Without the chain on, sending it is refused as before (it isn't a garment Jason can be given)."""
        b, _ = L.apply(BF.save([NECKLACE]), {'experimental': True, 'jason': {'preset': KODAK, 'parts': ['face', 'hair', 'body']}})
        with self.assertRaises(fl.FeatureError) as e:
            wear(b, [CHAIN])
        self.assertEqual(str(e.exception), 'npc_only')


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, sign: r => `<sign:${r}>`, EXP: true,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: (m) => { ctx.last = m; },
  oeChar: () => ({slots: []}), oeLoad: async () => {}, oeErr: {}, OE: {sel: {}}, oeSet: () => {},
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  JSON, Object, Array, Number, console,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api = {wdCharLooksStage, onCharLooks};', ctx);
const A = ctx.api, out = {};
(async () => {
  for (const [who, id] of JSON.parse(process.argv[3])) {
    ctx.D = {}; ctx.S.wd = {};
    await A.onCharLooks('cl-use', {dataset: {who, id}});
    const html = A.wdCharLooksStage({file: 'f'}, who);
    const fs0 = html.indexOf('<fieldset class="cl-parts">'), parts = fs0 < 0 ? '' : html.slice(fs0, html.indexOf('</fieldset>', fs0));
    const box = (parts.match(/<input type="checkbox" data-cl-part="outfit"[^>]*>/) || [''])[0];
    const note = (parts.match(/<p class="note cl-outfit-why"[^>]*>[\s\S]*?<\/p>/) || [''])[0];
    out[`${who}/${id}`] = {box, note};
  }
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    def test_parts(self):
        """A generated look: the clothes box is off and says why (on the box and under the boxes), with Open the Outfit
        editor; Kodak: on, and the note says only the chain goes on and why; a look without clothes says that; a
        confirmed look: on, no note."""
        r = L.read(BF.save(), lazy=True)
        g = {w: {e['id']: e for e in lst} for w, lst in L.generated().items()}
        r['presets']['jason'] = [g['jason'][KODAK], g['jason']['raul'], g['jason']['lucky_the_dancer']] + r['presets']['jason']
        r['presets']['lucia'] = [g['lucia']['alicia']] + r['presets']['lucia']
        picks = [['jason', KODAK], ['jason', 'raul'], ['jason', 'lucky_the_dancer'], ['lucia', 'alicia'], ['lucia', 'mandy']]
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(r, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f, json.dumps(picks)],
                                  capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        o = json.loads(proc.stdout)
        esc = lambda s: s.replace('&', '&amp;').replace("'", '&#39;')   # noqa: E731
        k = o['jason/' + KODAK]
        self.assertNotIn('disabled', k['box'])
        self.assertIn('aria-describedby="cl-outfit-why-jason"', k['box'])
        self.assertNotIn('title=', k['box'])
        self.assertIn(esc(REST), k['note'])
        self.assertIn('data-act="ns-dress"', k['note'])
        raul = o['jason/raul']
        self.assertIn('disabled', raul['box'])
        self.assertIn('aria-describedby="cl-outfit-why-jason"', raul['box'])
        self.assertIn(f'title="{esc(WHY["jason"])}"', raul['box'])
        self.assertIn(esc(WHY['jason']), raul['note'])
        self.assertIn('Open the Outfit editor', raul['note'])
        bare = o['jason/lucky_the_dancer']
        self.assertIn('disabled', bare['box'])
        self.assertIn(esc(WHY['none']), bare['note'])
        self.assertNotIn('ns-dress', bare['note'])
        alicia = o['lucia/alicia']
        self.assertIn('disabled', alicia['box'])
        self.assertIn(esc(WHY['lucia']), alicia['note'])
        mandy = o['lucia/mandy']
        self.assertNotIn('disabled', mandy['box'])
        self.assertEqual(mandy['note'], '')
        self.assertNotIn('aria-describedby', mandy['box'])


class Page(unittest.TestCase):
    def test_source(self):
        """The reasons live in one place, and the note's button opens the Outfit editor (Wear it now's card)."""
        self.assertEqual(APP.count('const CL_OUTFIT_WHY = {'), 1)
        for k in KEYS[:3]:
            self.assertIn(k, APP)
        self.assertIn("if (a === 'ns-dress') { if (who) W.who = who; findGo({tab: 'wardrobe', wd: 'editor'}); return; }", APP)

    def test_i18n(self):
        """All four in the 14 languages, without an em or en dash, the names kept."""
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            for i, k in enumerate(KEYS):
                v = d.get(k)
                self.assertTrue(v, (code, k[:30]))
                self.assertNotIn(chr(0x2014), v, code)
                self.assertNotIn(chr(0x2013), v, code)
                if i != 2:
                    self.assertIn('Save Garage', v, code)
                    self.assertIn('Lucia' if i == 1 else 'Jason', v, code)
            self.assertIn('Kodak', d[REST], code)
        for k in KEYS:
            self.assertNotIn(chr(0x2014), k)


if __name__ == '__main__':
    unittest.main()
