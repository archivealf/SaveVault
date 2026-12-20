"""Character looks' "Not tested yet" (1.59.0, testedbadge; GitHub #331: the Cal look on Jason had no badge in 1.58.0).
One list says which looks a console has shown (charlooks.PROVEN: Mandy, Vicki, Sexyy Red and Valentina on Lucia); read()
and the change log carry it as 'tested', and every other look, every Jason look and the hand-made ones among them,
says "Not tested yet" in Character looks (cards, a search, the groups), the new Wardrobe's sheet and the lists of
edits. What a look writes doesn't change. On test_charlooks_157's and test_mandysave_157's synthetic saves."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_charlooks_157 as CL
import test_mandysave_157 as MS
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
PROVEN = {('lucia', 'mandy'): 'Mandy', ('lucia', 'vicki'): 'Vicki', ('lucia', 'tal_sr'): 'Sexyy Red',
          ('lucia', 'valentina'): 'Valentina'}


class Engine(unittest.TestCase):
    def test_exactly_the_proven_looks(self):
        self.assertEqual(set(L.PROVEN), set(PROVEN))
        self.assertEqual({k for k, p in L.PRESETS.items() if L.proven(p)}, set(PROVEN))
        for k, name in PROVEN.items():
            self.assertEqual(L.PRESETS[k]['name'], name)
        # the page's "Confirmed by working saves" group is the same four
        self.assertEqual({k for k, p in L.PRESETS.items() if p.get('confirmed')}, set(PROVEN))
        full = L.read(CL.save())
        got = {(w, p['id']) for w in L.WHO for p in full['presets'][w] if p.get('tested')}
        self.assertEqual(got, set(PROVEN))
        for w in L.WHO:
            for p in full['presets'][w]:
                self.assertIs(p['tested'], (w, p['id']) in PROVEN, (w, p['id']))
        for w, g in L.generated().items():
            self.assertTrue(g and all(p['tested'] is False for p in g), w)

    def test_every_jason_look_untested(self):
        jason = [p for (w, _), p in L.PRESETS.items() if w == 'jason' and p['id'] != 'own']
        self.assertGreater(len(jason), 700)
        self.assertTrue(any(p['src'] == 'game' for p in jason) and any(p['src'] == 'story' for p in jason))
        for p in jason:
            self.assertFalse(L.proven(p), p['id'])
        self.assertTrue(all(p['tested'] is False for p in L.read(CL.save())['presets']['jason']))

    def test_hand_made_untested(self):
        for pid in ('cal', 'andres_deleon', 'drequan', 'story_76ecf0d2'):
            self.assertFalse(L.proven(L.PRESETS[('jason', pid)]), pid)
        for pid in ('andrea', 'andy', 'story_d5a7889f'):
            self.assertFalse(L.proven(L.PRESETS[('lucia', pid)]), pid)

    def test_change_log(self):
        """The change line says whether the look is proven (What's being sent reads it)."""
        out, log = CL.go(CL.save(), 'jason', preset='cal')
        self.assertEqual((log[0]['look'], log[0]['tested'], log[0]['confirmed']), ('cal', False, False))
        out, log = MS.go(MS.save(), preset='mandy')
        self.assertEqual((log[0]['look'], log[0]['tested'], log[0]['confirmed']), ('mandy', True, True))


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, testedBadge: k => `<tested:${k}>`, sign: r => `<sign:${r}>`, EXP: true,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: m => { ctx.last = m; },
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), JSON, Object, Array, Number, String, console, Promise,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api = {wdCharLooksStage, onCharLooks, clReview, clSent};', ctx);
const A = ctx.api, out = {rows: {}};
// each look's row: whether it has the "Not tested yet" tag
const rows = h => Object.fromEntries([...h.matchAll(/<li class="of-srow[^"]*" data-clid="([^"]+)">([\s\S]*?)<\/li>\s*(?=<li class="(?:of-srow|cl-group-h)|<\/ul>)/g)]
  .map(m => [m[1], m[2].includes('<risk:caution>')]));
(async () => {
  for (const [who, q] of [['jason', 'cal'], ['jason', ''], ['lucia', ''], ['lucia', 'andy'], ['lucia', 'andrea'], ['lucia', 'mandy']]) {
    ctx.S.wd.clQ = q;
    Object.assign(out.rows, rows(A.wdCharLooksStage({file: 'f'}, who)));
  }
  ctx.S.wd.clQ = '';
  await A.onCharLooks('cl-use', {dataset: {who: 'jason', id: 'cal'}});
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'vicki'}});
  out.review = A.clReview(ctx.D.charLooks, 'f');
  ctx.D = {};
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'andy'}});
  out.reviewAndy = A.clReview(ctx.D.charLooks, 'f');
  ctx.D = {};
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'andrea'}});
  out.reviewAndrea = A.clReview(ctx.D.charLooks, 'f');
  out.sent = [A.clSent({feature: 'charlooks', character: 'jason', label: 'Cal look (Jason)', look: 'cal', parts: ['face', 'hair', 'body'], tested: false}),
              A.clSent({feature: 'charlooks', character: 'jason', label: 'Cal look (Jason)', look: 'cal', parts: ['face', 'hair', 'body']}),
              A.clSent({feature: 'charlooks', character: 'lucia', label: 'Mandy look (Lucia)', look: 'mandy', parts: ['face', 'hair', 'body'], tested: true}),
              A.clSent({feature: 'charlooks', character: 'lucia', label: 'Own look put back (Lucia)', look: 'restore', parts: []})];
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(L.read(CL.save()), fh)                  # with the generated looks, as the page has them
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_cards(self):
        """A hand-made untested look (Cal, GitHub #331) has the tag, in a search and in the grouped list; the proven
        ones don't. 1.60.0 (testedflips): nor does a look players confirmed (Andrea on Lucia, charlooks.PLAYER_CONFIRMED),
        which says "Confirmed by players" instead."""
        rows = self.r['rows']
        self.assertIs(rows.get('cal'), True)
        self.assertIs(rows.get('andy'), True)
        self.assertIs(rows.get('andrea'), False)
        for pid in ('mandy', 'vicki', 'tal_sr', 'valentina'):
            self.assertIs(rows.get(pid), False, pid)
        self.assertGreater(len(rows), 60)
        players = {pid for pid, e in L.PLAYER_CONFIRMED.items() if e.get('who') in (None, 'lucia')}
        for pid, tagged in rows.items():
            self.assertIs(tagged, ('lucia', pid) not in PROVEN and pid not in players, pid)

    def test_lists_of_edits(self):
        self.assertEqual(self.r['review'], [{'label': 'Lucia will look like Vicki', 'plain': 'Experimental'},
                                            {'label': 'Jason will look like Cal', 'plain': 'Experimental, not tested yet'}])
        self.assertEqual(self.r['reviewAndy'], [{'label': 'Lucia will look like Andy', 'plain': 'Experimental, not tested yet'}])
        self.assertEqual(self.r['reviewAndrea'], [{'label': 'Lucia will look like Andrea', 'plain': 'Experimental, confirmed by players'}])
        self.assertEqual([x['value'] for x in self.r['sent']],
                         ['Experimental, not tested yet', 'Experimental, not tested yet', 'Experimental', 'Experimental'])


class Wiring(unittest.TestCase):
    def test_one_rule_everywhere(self):
        self.assertIn('const clProven = p => p?.tested === true;', APP)
        # Character looks' cards: "Not tested yet", or (1.59.0, npcswap) "Confirmed by players" for a look players reported
        self.assertIn("${clProven(p) ? '' : ` ${CL_TAG[clStatus(p)](p)}`}", APP)
        self.assertIn("const clStatus = p => (clProven(p) ? 'proven' : clPlayers(p) ? 'players' : 'untested');", APP)
        self.assertIn("untested: () => riskTag('caution')", APP)
        self.assertIn('confirmed: !!p.confirmed, tested: clProven(p), players: clPlayers(p), gen: !!p.gen,', APP)   # the new Wardrobe's sheet
        self.assertIn("const gen = p.tested === true ? '' : p.players ? ", INDEX)
        self.assertIn(": `<span class=\"wdx-ch-sub wdx-ch-gen\">${icon('sign-caution')}<span>Not tested yet</span></span>`;", INDEX)
        self.assertNotIn("p.gen ? ` ${riskTag('caution')}`", APP)
        self.assertNotRegex(INDEX, r'const gen = p\.gen \?')

    def test_words_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in ('Not tested yet', 'Experimental, not tested yet', 'Experimental'):
                self.assertTrue(d.get(s) and '\u2014' not in d[s], (code, s))


if __name__ == '__main__':
    unittest.main()
