# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Whole outfits in a clothes search (1.57.0, branch outfitsearch-157; Discord: a new player searched the wardrobe for
"costume party", saw only that costume's boots and gloves, and took the costume for broken). A search that names a
ready-made outfit, a story outfit or a costume look shows the whole outfit above the single pieces, with whose it is
and its usual action:
  * the classic page (ui/app.js wlHtml), in Clothing & style's search and the Outfit editor's picker: Saved outfits' own
    rows (ofStoryRow, mdRow), Add to a free slot (of-sadd, of-mdadd) for the outfit's own character;
  * the new Wardrobe (ui/wardrobe/browse.js lookHits): the story looks (the game's looks and ready-made outfits) with
    "Wear this look" (looks.wear).
Found by name only, in the page's language and in English, the whole phrase first, then the character being dressed.
The page's own code runs in Node on the engine's real outfit lists for a synthetic save."""
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401,E402  (puts engine/ on the path)
import moddedlooks  # noqa: E402
import outfits  # noqa: E402
import test_outfits as T  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
BROWSE = (ROOT / 'ui' / 'wardrobe' / 'browse.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
COSTUME_PARTY = 'j-fefd631d'                     # Jason's ready-made Costume Party (outfitdata, both saves)

# every new text of this change (the page translates them as they appear)
WORDS = ['Whole outfits', 'The whole outfit, every piece at once: it goes into a free outfit slot when you save.',
         'For Jason', 'For Lucia', '1 more whole outfit matches.', '{0} more whole outfits match.']
# texts it shows that were there already
REUSED = ['Wear this look', 'Open Saved outfits', 'Add to a free slot', '1 piece', '{0} pieces', 'Costume']

# the page's code: the Saved outfits draft helpers, then Saved outfits up to its actions (wlHtml is the end of it)
PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const cut = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); if (i < 0 || j < 0) throw new Error('not found: ' + a); return js.slice(i, j); };
const src = cut('  const ofWho = v =>', '  const ofCount = o =>') + cut('  // ---- Saved outfits (engine/outfits.py)', '  // Add these outfits (the character shown)');
const tr = R.de;
const ctx = {
  window: {SGSearch: require(process.argv[3])}, S: {items: {f: {outfits: R.outfits}}, wd: {}, slot: 'f', catalog: null},
  esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => (ctx.lang === 'de' ? tr[s] ?? s : s), nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`,
  expMark: () => '<exp>', sign: k => `<sign:${k}>`, D: {}, draftOf: () => ctx.D, oeChar: () => null, oshMenu: () => '<share>',
  oshPieceName: () => null, gnParts: () => null, WDX: null, w3eThumb: () => '', w3ePic: () => '', outfitPreviewHtml: () => '<preview>',
  outfitArtFor: () => null, dollAnalyze: () => null, DOLL_ZONES: [], wdDollSvg: () => '', wd3Fold: (k, s, b) => b, ERR: {},
  slotOf: () => ({file: 'f'}), $: () => null, wdRender() {}, toast() {}, stable: JSON.stringify,
  api: async p => { ctx.asked = p; return R.modded; }, JSON, Object, Array, Number, String, Math, Set, Map, Promise, console,
};
vm.runInNewContext(src + '\nthis.api_ = {wlHtml, wlFind, MD};', ctx);
const A = ctx.api_;
const rows = h => [...h.matchAll(/data-(?:sid|mdid)="([^"]+)"/g)].map(m => m[1]);
const run = (who, q) => { const h = A.wlHtml({file: 'f'}, who, q); return {rows: rows(h), html: h}; };
(async () => {
  const before = run('lucia', 'costume party');         // the costume looks aren't read yet: the ready-made ones are found
  await new Promise(r => setTimeout(r, 0));
  const out = {asked: ctx.asked, before: before.rows};
  for (const [k, who, q] of [['cpLucia', 'lucia', 'costume party'], ['cpJason', 'jason', 'Costume Party outfit'], ['boots', 'jason', 'boots'],
                             ['short', 'jason', 'co'], ['empty', 'jason', '  '], ['bunny', 'lucia', 'bunny onesie'], ['police', 'jason', 'police'],
                             ['typo', 'jason', 'costum party'], ['story', 'lucia', 'party hard']]) out[k] = run(who, q);
  ctx.lang = 'de';
  out.deBunny = run('jason', R.deBunny);
  out.deCp = run('jason', 'costume party');
  console.log(JSON.stringify(out));
})();
"""


def page():
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'r.json')
        de = LANGS['de']
        with open(f, 'w', encoding='utf-8') as fh:
            json.dump({'outfits': outfits.read(T.save()), 'modded': moddedlooks.read(), 'de': de, 'deBunny': de['Bunny onesie']}, fh)
        proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f, str(ROOT / 'ui' / 'garmentsearch.js')],
                              capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class ClassicPage(unittest.TestCase):
    """wlHtml, the page's own code, on the engine's outfit lists for a synthetic save and the real costume looks."""

    @classmethod
    def setUpClass(cls):
        cls.r = page()

    def test_costume_party_first_for_either_character(self):
        r = self.r
        for k in ('cpLucia', 'cpJason', 'typo'):
            with self.subTest(k):
                self.assertEqual(r[k]['rows'][0], COSTUME_PARTY)
                self.assertIn('Whole outfits', r[k]['html'])
        self.assertEqual(r['before'][0], COSTUME_PARTY, 'found before the costume looks are read')
        self.assertEqual(r['asked'], '/api/modded-looks', 'the costume looks are read once, quietly')

    def test_whose_and_its_usual_action(self):
        h = self.r['cpLucia']['html']
        first = h[h.index(f'data-sid="{COSTUME_PARTY}"'):]
        first = first[:first.index('</li>')]
        self.assertIn('For Jason', first)
        self.assertIn('<span data-no-i18n>Costume Party</span>', first, 'the game’s name, kept as it is')
        self.assertRegex(first, r'data-act="of-sadd" data-who="jason" data-id="j-fefd631d"')
        self.assertIn('data-act="of-preview"', first)
        self.assertIn('Found in 2 players’ saves', first, 'a ready-made outfit says where it was found, not Experimental')
        self.assertNotIn('<exp>', first)

    def test_by_name_only(self):
        for k in ('boots', 'short', 'empty'):
            with self.subTest(k):
                self.assertEqual(self.r[k]['rows'], [])
        self.assertNotIn('Whole outfits', self.r['boots']['html'])
        self.assertIn('hidden', self.r['boots']['html'], 'an empty block stays, hidden, for the costume looks to fill')
        self.assertEqual(self.r['empty']['html'], '')

    def test_costume_looks_character_first(self):
        r = self.r['bunny']['rows']
        self.assertEqual(r[:2], ['l-co-bunny', 'j-co-bunny'], 'the character being dressed first, then the other one')
        self.assertIn('data-act="of-mdadd" data-who="lucia" data-id="l-co-bunny"', self.r['bunny']['html'])
        self.assertIn('data-act="of-mdadd" data-who="jason" data-id="j-co-bunny"', self.r['bunny']['html'])

    def test_three_shown_and_the_rest_counted(self):
        p = self.r['police']
        self.assertEqual(len(p['rows']), 3)
        self.assertRegex(p['html'], r'\d+ more whole outfits? match')
        self.assertIn('data-act="wd-sub" data-sub="outfits"', p['html'])
        self.assertTrue(len(self.r['story']['rows']) >= 1, 'story outfits are found by their mission name')

    def test_page_language(self):
        """the page's own words (a costume look's title) are found in the page's language too; the game's names in
        English, as the game shows them"""
        self.assertEqual(self.r['deBunny']['rows'][0], 'j-co-bunny')
        self.assertEqual(self.r['deCp']['rows'][0], COSTUME_PARTY)


class Hooks(unittest.TestCase):
    def test_both_classic_searches_show_it(self):
        self.assertIn('return icFur(who, W.q) + wlHtml(s, who, W.q) + gg3SearchAll(s);', APP)   # Clothing & style
        self.assertIn("${words.length ? wlHtml(slotOf(S.slot), who, W3E.q) : ''}", APP)          # the Outfit editor
        i, j = APP.index('function w3ePicker('), APP.index('function w3eHtml(')
        body = APP[i:j]
        self.assertLess(body.index('wlHtml('), body.index('class="w3e-tiles"'), 'above the pieces')

    def test_words_in_every_language(self):
        for w in WORDS + REUSED:
            for code, d in LANGS.items():
                with self.subTest(code=code, w=w):
                    self.assertIn(w, d)
                    self.assertNotIn('—', d[w])
                    self.assertEqual('{0}' in w, '{0}' in d[w])
        for w in WORDS[:4] + ['Wear this look']:
            self.assertIn(w, BROWSE if w != WORDS[1] else APP)
        self.assertNotIn('—', APP[APP.index('// ---- Whole outfits in a clothes search'):APP.index('function wlRefresh')])


def browse(body):
    pre = '''
import {createRequire} from 'node:module';
const require = createRequire(%s);
globalThis.SGSearch = require(%s);
const B = await import(%s);
''' % tuple(json.dumps(x) for x in (str(ROOT / 'tests') + '/', str(ROOT / 'ui' / 'garmentsearch.js'), (ROOT / 'ui' / 'wardrobe' / 'browse.js').as_uri()))
    r = nodescript.run([NODE, '--input-type=module', '-e', pre + body], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class NewWardrobe(unittest.TestCase):
    """browse.js lookHits on Looks shaped as data.storyLooks gives them (the game's names, game: true)."""

    def test_look_hits(self):
        out = browse('''
const piece = id => ({id, state: null, hidden: false, pinned: false});
const look = (id, who, name, n = 3, game = true) => ({id, who, source: 'story', name, game, tags: ['story'], outfit: {who, pieces: Array.from({length: n}, (_, i) => piece(String(i).padStart(8, '0')))}});
const looks = [look('story:j-fefd631d', 'jason', 'Costume Party', 7), look('story:l-x', 'lucia', 'Party Hard', 5), look('story:j-y', 'jason', 'Party Hard', 4),
  look('story:l-z', 'lucia', '', 3), look('story:j-e', 'jason', 'Costume Party', 0), look('mine:1', 'lucia', 'Fiesta de disfraces', 3, false),
  look('story:l-d', 'lucia', 'Story look 41: Sports bodysuit, Motocross Boots', 4), look('story:j-d', 'jason', 'Chapter 2 look 01: Slim Fit Tank, Swim briefs', 2)];
const S = globalThis.SGSearch, ids = r => r.map(l => l.id);
console.log(JSON.stringify({
  cp: ids(B.lookHits(looks, 'costume party', {search: S, who: 'lucia'})),
  typo: ids(B.lookHits(looks, 'costum party', {search: S, who: 'lucia'})),
  party: ids(B.lookHits(looks, 'party', {search: S, who: 'lucia'})),
  partyJ: ids(B.lookHits(looks, 'party', {search: S, who: 'jason'})),
  boots: ids(B.lookHits(looks, 'boots', {search: S})), tank: ids(B.lookHits(looks, 'slim fit tank', {search: S})), short: ids(B.lookHits(looks, 'co', {search: S})), none: ids(B.lookHits(looks, '', {search: S})),
  nosearch: ids(B.lookHits(looks, 'costume party', {})),
  tr: ids(B.lookHits(looks, 'kostuemfest', {search: S, tr: s => (s === 'Fiesta de disfraces' ? 'Kostümfest' : s)})),
  trGame: ids(B.lookHits(looks, 'kostuemfest', {search: S, tr: s => (s === 'Costume Party' ? 'Kostümfest' : s)})),
  shown: B.LOOKS_SHOWN}));''')
        self.assertEqual(out['cp'], ['story:j-fefd631d'], 'a look without pieces is never found')
        self.assertEqual(out['typo'], ['story:j-fefd631d'])
        self.assertEqual(out['party'], ['story:l-x', 'story:j-fefd631d', 'story:j-y'], 'the character being dressed first, then by name')
        self.assertEqual(out['partyJ'], ['story:j-fefd631d', 'story:j-y', 'story:l-x'])
        for k in ('boots', 'tank', 'short', 'none', 'nosearch', 'trGame'):
            self.assertEqual(out[k], [], k)
        self.assertEqual(out['tr'], ['mine:1'], 'a name that isn’t game text is found in the page’s language')
        self.assertEqual(out['shown'], 3)

    def test_wired_to_the_contract(self):
        """only the contract's ways in: looks.list('story'), looks.wear, ctx.setWho; no event of its own"""
        self.assertIn("ctx.looks?.list?.('story', w)", BROWSE)
        self.assertIn('ctx.looks.wear(l)', BROWSE)
        self.assertIn('await ctx.setWho(l.who)', BROWSE)
        self.assertIn('data-wdx-br-look=', BROWSE)
        self.assertNotIn('look:wear', BROWSE)
        i = BROWSE.index('<div class="wdx-br-looks"')
        self.assertLess(i, BROWSE.index('<div class="wdx-br-scroll"'), 'above the pieces')


if __name__ == '__main__':
    unittest.main()
