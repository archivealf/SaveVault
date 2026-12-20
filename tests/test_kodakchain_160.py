"""Kodak's chain (1.60.0, kodakchain). Discord ("Base Outfit", 1581155119725289502, and earlier reports): the Kodak look
on Jason works, but he keeps his own clothes and hair and Kodak's chain doesn't show. A generated look wrote the face,
hair and body only, so Jason's clothes in the outfit he wears stayed (the game overrides nothing), and the outfit's free
slot is off since npcslot: Kodak's pieces are his own ped data. The chain, 958612ae (necklacependant_mr1_069_large_ws03,
kit layer 4a2f7f1d), is in no item catalogue (NPC-only), but the three Kodak community saves wear it in Jason's worn
record with a render-cache entry that the game's data builds byte for byte. So the Kodak look's 'outfit' part now wears
the chain there (charlooks.LOOK_PIECES), with that entry, in place of a necklace of Jason's own; his other clothes stay.
Not tested on a console: the page says so. Synthetic saves (test_beardfix_158's), and the community saves and the
extracted game data when they are on this machine (read only)."""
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
import charlookscache as CC
import charlooksnpc as NPC
import featurelib as fl
import items
import test_beardfix_158 as BF
import test_mandysave_157 as MS
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
CHAIN, KODAK = '958612ae', 'tal_kb'
NECKLACE = '60dec023'                     # one of Jason's catalogue chains (garment_s01_necklacechain_mr1_008_002)
GARMENT = '%08x' % BF.GARMENT             # a garment of his: stays
ALL = ['face', 'hair', 'body', 'outfit']
LABEL = 'Kodak’s chain, in the outfit he wears'
NOTE = ('Kodak’s chain can go on with this look: tick it under What to change. It goes into the outfit Jason has on, in '
        'place of a necklace he wears there. His other clothes stay. Not tested on a PS5 yet.')
DEV = '/home/helm/projects/gta-6-save/research/swapsaves-159/'
SAVES = [DEV + '1580687118806679733-1580922548672143463/SARC0005',     # Kodak + Mandy
         DEV + '1580687118806679733-1580990288934211706/SARC0001',     # Kodak dreads + Andy
         DEV + 'general-1580993700836671680/SARC0006']                 # 1djj "kodak and sexyy red"
VARS = '/home/helm/sandbox/gamefiles/work/npcplay157/vars/cs_tal_kb.json'


def go(b, **c):
    return L.apply(b, {'experimental': True, 'jason': c})


def worn(b):
    return MS.kits(b, BF.WORN, 'jason')


def cache(b):
    return [x[L.P.K_KIT]['$data'][2:] for x in MS.ent(b, 'jason')[L.K_CACHE]]


class Chain(unittest.TestCase):
    def test_in_kodaks_outfit(self):
        """The chain is a piece of the Kodak look's listed outfit (cs_tal_kb), in the base state."""
        row = next(x for x in NPC.LOOKS if x[0] == KODAK)
        self.assertEqual((row[1], row[2], row[4]), ('cs_tal_kb', 'jason', 'Kodak'))
        self.assertIn(CHAIN, row[9].split())

    def test_npc_only(self):
        """No catalogue item: not in items.ITEMS, never wearable in a saved-outfit slot, named by npc_only, and no
        "Worn by other characters" entry (that list is catalogue garments only)."""
        self.assertNotIn(int(CHAIN, 16), items.ITEMS)
        self.assertFalse(L.slot_wearable('jason', CHAIN))
        self.assertEqual(L.npc_only('jason', [[CHAIN, L.BASE]]), [[CHAIN, L.BASE]])
        import npcgarments
        self.assertNotIn(CHAIN, npcgarments.WORN_BY)
        self.assertNotIn(CHAIN, npcgarments.SAME_MODEL)

    def test_cache_entry(self):
        """Its render-cache entry is built from the game's data (charlookscache, the only entry this change added): one
        state, base, on the neck layer 4a2f7f1d, drawing a44390d5cdc8b891 (necklacependant_mr1_069_large_ws03_full in
        the game's drawable index), with no field the game fills at run time."""
        e = CC.entries()[CHAIN]
        self.assertEqual(L.ALL_CACHE[CHAIN], e.encode())
        self.assertNotIn(CHAIN, CC.SKIPPED)
        d = json.loads(e)
        self.assertEqual(d['$0x65121749']['$data'], '0x' + CHAIN)
        self.assertEqual(len(d['$0xebacf18c']), 1)
        st = d['$0xebacf18c'][0]
        self.assertEqual(st['$0x3eaddcd7']['$data'], '0x' + L.BASE)
        self.assertEqual(st['$0x1d52bc91']['$data'], '0x4a2f7f1d')
        self.assertEqual(st['$0xe7cb9e1b']['$0x41acf8eb']['$data'], '0xa44390d5cdc8b891')
        self.assertEqual(st['$0x3b7601de'], [])

    def test_look_pieces(self):
        """Every look piece is of its own look's outfit, NPC-only, with a cache entry; its look is a generated one."""
        for (who, pid), d in L.LOOK_PIECES.items():
            p = L.PRESETS[(who, pid)]
            self.assertTrue(p.get('gen'), pid)
            out = {k for k, _ in p['outfit']}
            for k, s in d['kits']:
                self.assertIn(k, out, pid)
                self.assertFalse(L.slot_wearable(who, k), k)
                self.assertIn(k, L.ALL_CACHE, k)
                self.assertIn(k, L.WORN_KITS, k)
            self.assertEqual(p['pieces'], [list(x) for x in d['kits']])
            self.assertNotIn(chr(0x2014), d['label'] + d['note'])
        self.assertEqual(set(L.LOOK_PIECES), {('jason', KODAK)})
        self.assertEqual(L.PIECE_KITS - {k for d in L.RECIPE_PIECES.values() for k, _ in d['kits']}, {CHAIN})   # 1.62.0: and Niko's raid pieces

    @unittest.skipUnless(os.path.exists(VARS), 'the extracted game data is not on this machine')
    def test_game_data(self):
        """In the game's ped data of cs_tal_kb the chain is in all four listed outfits, as the drawable above."""
        with open(VARS, encoding='utf-8') as f:
            vs = next(iter(json.load(f).values()))
        listed = [v for v in vs if v.get('listed')]
        self.assertEqual(len(listed), 4)
        for v in listed:
            it = next(x for x in v['items'] if x['item'] == CHAIN)
            self.assertEqual(it['drawable'], 'necklacependant_mr1_069_large_ws03_full')
            self.assertEqual(it['layer'], '4a2f7f1d')

    @unittest.skipUnless(all(os.path.exists(p) for p in SAVES), 'the Kodak community saves are not on this machine')
    def test_community_saves(self):
        """The three Kodak community saves wear the chain in Jason's worn record and cache it with the entry built
        here, byte for byte (read only)."""
        for p in SAVES:
            with open(p, 'rb') as f:
                st = L.worn_state(fl.Save(f.read()).text(L.LOOKS), 'jason')
            self.assertIn(CHAIN, [k for k, _ in st['kits'][1]], p)
            got = [e for e in st['cache'][1] if L._kitid(e) == CHAIN]
            self.assertEqual(got, [L.ALL_CACHE[CHAIN]], p)


class Write(unittest.TestCase):
    def test_kodak_with_chain(self):
        """Kodak with 'outfit': the chain goes into the worn record after his drawn pieces, his catalogue necklace comes
        out, his garment stays, the cache gets the chain's entry, the log names it, and the same edit again changes
        nothing."""
        b = BF.save([NECKLACE])
        self.assertEqual(worn(b), [GARMENT, NECKLACE])
        out, log = go(b, preset=KODAK, parts=ALL)
        w = worn(out)
        self.assertEqual(w[0], GARMENT)
        self.assertEqual(w[-1], CHAIN)
        self.assertNotIn(NECKLACE, w)
        self.assertEqual(w[1:-1], [k for k, _ in L.PRESETS[('jason', KODAK)]['worn']])
        self.assertIn(CHAIN, cache(out))
        self.assertEqual(log[0]['pieces'], [CHAIN])
        self.assertEqual(log[0]['parts'], ALL)
        self.assertFalse(log[0]['tested'])
        self.assertEqual(go(out, preset=KODAK, parts=ALL), (out, []))
        c = L.read(out)['characters']['jason']
        self.assertEqual(c['now'], KODAK)
        self.assertFalse(c['cacheMissing'])

    def test_kodak_without_chain(self):
        """Without 'outfit' (and without 'parts', the generated looks' default) no chain goes in and his necklace stays;
        written so over Kodak with the chain, the chain comes out again (his necklace doesn't come back: the kept copy
        has it)."""
        b = BF.save([NECKLACE])
        for parts in (['face', 'hair', 'body'], None):
            out, log = go(b, preset=KODAK, **({'parts': parts} if parts else {}))
            self.assertNotIn(CHAIN, worn(out), parts)
            self.assertIn(NECKLACE, worn(out), parts)
            self.assertNotIn(CHAIN, cache(out), parts)
            self.assertNotIn('pieces', log[0])
        on, _ = go(b, preset=KODAK, parts=ALL)
        off, _ = go(on, preset=KODAK, parts=['face', 'hair', 'body'])
        self.assertNotIn(CHAIN, worn(off))
        self.assertNotIn(CHAIN, cache(off))
        self.assertEqual(go(off, preset=KODAK, parts=['face', 'hair', 'body']), (off, []))

    def test_other_looks_take_it_off(self):
        """Another look (generated, hand-made, a community save's, his own) and 'own' without a copy take the chain out
        of the worn record and the cache; the kept copy puts the save back byte for byte, his necklace with it."""
        b = BF.save([NECKLACE])
        own = L.read(b)['characters']['jason']['own']
        on, _ = go(b, preset=KODAK, parts=ALL)
        others = [pid for (w, pid), p in L.PRESETS.items() if w == 'jason' and pid != KODAK
                  and (p.get('community') or p['src'] in ('game', 'own') or pid == 'raul')]
        self.assertIn('hitman', others)
        self.assertIn('raul', others)
        for pid in others:
            out, _ = go(on, preset=pid)
            self.assertNotIn(CHAIN, worn(out), pid)
            self.assertNotIn(CHAIN, cache(out), pid)
        out, _ = go(on, restore={'records': {k: v for k, v in own['records'].items() if k != '%08x' % BF.WORN}})
        self.assertNotIn(CHAIN, worn(out))
        back, _ = go(on, restore=own)
        self.assertEqual(back, b)
        self.assertIn(NECKLACE, worn(back))

    def test_no_necklace(self):
        """With no necklace of his own, only the chain goes in; his garment stays first."""
        b = BF.save()
        out, _ = go(b, preset=KODAK, parts=ALL)
        self.assertEqual(worn(out)[0], GARMENT)
        self.assertEqual(worn(out).count(CHAIN), 1)
        self.assertEqual(go(out, preset=KODAK, parts=ALL), (out, []))

    def test_outfit_part_elsewhere(self):
        """'outfit' is still no part of a generated look without pieces: alone it is refused, with others dropped."""
        with self.assertRaises(fl.FeatureError) as e:
            go(BF.save(), preset='raul', parts=['outfit'])
        self.assertEqual(str(e.exception), 'bad_request')
        b = BF.save([NECKLACE])
        out, log = go(b, preset='raul', parts=ALL)
        self.assertEqual(log[0]['parts'], ['face', 'hair', 'body'])
        self.assertIn(NECKLACE, worn(out))


class Read(unittest.TestCase):
    def test_entries(self):
        """generated() and read() give the Kodak look its pieces (kits, label, note) and 'outfit' among its parts; no
        other look has either."""
        g = {e['id']: e for e in L.generated()['jason']}
        k = g[KODAK]
        self.assertEqual({x: k['pieces'][x] for x in ('kits', 'label', 'note')}, {'kits': CHAIN, 'label': LABEL, 'note': NOTE})
        self.assertIn('rest', k['pieces'])                         # kodakoutfit: why the rest of his outfit stays out
        self.assertEqual(k['parts'], ALL)
        self.assertGreater(k['npcOnly'], 0)                       # the free slot stays off (npcslot)
        for who, lst in L.generated().items():
            for e in lst:
                if e['id'] != KODAK:
                    self.assertNotIn('pieces', e, e['id'])
                    self.assertNotIn('outfit', e['parts'], e['id'])
        r = L.read(BF.save())                                     # with the generated looks in it
        for who, lst in r['presets'].items():
            for e in lst:
                if (who, e['id']) != ('jason', KODAK):
                    self.assertNotIn('pieces', e, e['id'])
        self.assertEqual(next(e for e in r['presets']['jason'] if e['id'] == KODAK)['pieces'], k['pieces'])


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
  for (const id of JSON.parse(process.argv[3])) {
    ctx.D = {}; ctx.S.wd = {};
    await A.onCharLooks('cl-use', {dataset: {who: 'jason', id}});
    const html = A.wdCharLooksStage({file: 'f'}, 'jason');
    const i = html.indexOf(`data-clid="${id}"`), row = i < 0 ? '' : html.slice(i, html.indexOf('</span></li>', i) + 12);
    const part = (html.match(/<label class="check"><input type="checkbox" data-cl-part="outfit"[^>]*><span>[^<]*<\/span>/) || [''])[0];
    out[id] = {pick: ctx.D.charLooks?.jason || null, part, row};
  }
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    def test_pick_and_part(self):
        """Picking Kodak sends 'outfit' with the other parts; the part reads "Kodak's chain, in the outfit he wears" and
        is on; the row says how the chain goes on and that it isn't tested on a PS5. Another generated look sends no
        'outfit', and its clothes part stays off under Jason's own words."""
        r = L.read(BF.save(), lazy=True)
        g = {e['id']: e for e in L.generated()['jason']}
        r['presets']['jason'] = [g[KODAK], g['raul']] + r['presets']['jason']
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(r, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f, json.dumps([KODAK, 'raul'])],
                                  capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        o = json.loads(proc.stdout)
        k, raul = o[KODAK], o['raul']
        self.assertEqual(k['pick'], {'preset': KODAK, 'parts': ALL})
        self.assertIn(LABEL, k['part'])
        self.assertNotIn('disabled', k['part'])
        self.assertIn('checked', k['part'])
        self.assertIn(NOTE, k['row'])
        self.assertEqual(raul['pick'], {'preset': 'raul', 'parts': ['face', 'hair', 'body']})
        self.assertIn('His clothes, in the outfit he wears', raul['part'])
        self.assertIn('disabled', raul['part'])
        self.assertNotIn(NOTE, raul['row'])


class Page(unittest.TestCase):
    def test_source(self):
        """The page knows a look's pieces in one place (clPieces) and lets 'outfit' through for such a look."""
        self.assertEqual(APP.count('const clPieces = p =>'), 1)
        self.assertIn("(g !== 'outfit' || clCw(p) || clPieces(p))", APP)

    def test_i18n(self):
        """The part's name and the row's note in all 14 languages, without an em or en dash, Kodak kept."""
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            for k in (LABEL, NOTE):
                v = d.get(k)
                self.assertTrue(v, (code, k[:30]))
                self.assertNotIn(chr(0x2014), v, code)
                self.assertNotIn(chr(0x2013), v, code)
                self.assertIn('Kodak', v, code)
            self.assertIn('PS5', d[NOTE], code)


if __name__ == '__main__':
    unittest.main()
