"""NPC outfits into a free saved-outfit slot (1.60.0, npcslot, GitHub #312). On a PS5 (1.59.3) "Add the outfit to a
free slot" in NPC swap / Character looks saved fine, but the slot was empty in the game for Jason's Finalchapter boss
and guard outfits. Their pieces are the NPC's own (its ped data only, not a catalogue item for the player:
dev_scratch/research/npcreskin/01-decode.md "none (NPC-only)"), and such pieces haven't stayed on a player in a saved
outfit. So the engine names an outfit's pieces only NPCs can wear (charlooks.slot_wearable, npc_only, read()'s and
generated()'s 'npcOnly'), and the page turns the button off for such a look and says why; the look itself (Use this
look) is unchanged. On test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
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
import items
import test_charlooks_157 as CL
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
REASON = 'This outfit uses pieces only NPCs can wear, so the game leaves a saved outfit slot empty. Use the NPC look instead.'
BOSS, GUARD = 'ped_a701323b', 'ped_62e3ca83'           # Jason's "Finalchapter - boss (M)" and "Finalchapter - guard (M)"


def catalogue(code, other):
    """A catalogue wardrobe item of one character only (hex), not owner-only."""
    return next('%08x' % g for g, e in items.ITEMS.items()
                if e['l'] == 4 and code in e['c'] and other not in e['c'] and g not in items.OWNER_ONLY)


class Engine(unittest.TestCase):
    def test_slot_wearable(self):
        """A catalogue wardrobe item of the character is wearable in a slot; the other character's, an owner-only piece
        (the shop's vest), an NPC's own piece and a malformed id aren't."""
        jason, lucia = catalogue('J', 'L'), catalogue('L', 'J')
        self.assertTrue(L.slot_wearable('jason', jason))
        self.assertTrue(L.slot_wearable('lucia', lucia))
        self.assertFalse(L.slot_wearable('lucia', jason))
        self.assertFalse(L.slot_wearable('jason', lucia))
        vest = next(g for g in items.OWNER_ONLY if 'J' in items.ITEMS[g]['c'])
        self.assertFalse(L.slot_wearable('jason', '%08x' % vest))
        self.assertFalse(L.slot_wearable('jason', '3ebf066c'))             # the boss's outfit: his ped data only
        for bad in (None, '', 'zz', 42):
            self.assertFalse(L.slot_wearable('jason', bad))

    def test_npc_only(self):
        """npc_only keeps the order and the states of the pieces it names, and leaves the wearable ones out."""
        jason = catalogue('J', 'L')
        kits = [['3ebf066c', L.BASE], [jason, L.BASE], ['2e31debb', 'ebfd59b5']]
        self.assertEqual(L.npc_only('jason', kits), [['3ebf066c', L.BASE], ['2e31debb', 'ebfd59b5']])
        self.assertEqual(L.npc_only('jason', [[jason, L.BASE]]), [])

    def test_finalchapter_reported(self):
        """The outfits of the report: every piece of the boss's and the guard's outfit is NPC-only."""
        g = {e['id']: e for e in L.generated()['jason']}
        for pid in (BOSS, GUARD):
            e = g[pid]
            self.assertIsNotNone(e['outfit'], pid)
            n = len(e['outfit']['kits'].split())
            self.assertGreater(n, 0)
            self.assertEqual(e['npcOnly'], n, pid)

    def test_every_look_has_the_field(self):
        """Every look with an outfit says how many pieces only NPCs can wear (read()'s list, generated()'s count), and
        the outfit itself is the same as before (the count of its pieces, its label, allowUnwritten)."""
        r = L.read(CL.save())
        for who, lst in r['presets'].items():
            for p in lst:
                if p.get('gen'):                                                # a generated look's short entry: below
                    continue
                self.assertIsInstance(p['npcOnly'], list, p['id'])
                if p['outfit']:
                    self.assertEqual(p['npcOnly'], L.npc_only(who, p['outfit']['kits']))
                    self.assertTrue(p['outfit']['allowUnwritten'])
                else:
                    self.assertEqual(p['npcOnly'], [])
        vicki = next(p for p in r['presets']['lucia'] if p['id'] == 'vicki')
        self.assertEqual(len(vicki['npcOnly']), len(vicki['outfit']['kits']))     # her pieces are hers (the decode)
        for who, lst in L.generated().items():
            for e in lst:
                self.assertIsInstance(e['npcOnly'], int, e['id'])
                self.assertEqual(e['npcOnly'], len(L.npc_only(who, [[x[:8], x[9:] or L.BASE] for x in e['outfit']['kits'].split()])) if e['outfit'] else 0)

    def test_write_unchanged(self):
        """The look itself is written as before: a Finalchapter look on Jason still changes his look records."""
        out, log = CL.go(CL.save(), 'jason', preset=BOSS, parts=['face', 'hair', 'body'])
        self.assertNotEqual(out, CL.save())
        self.assertEqual(L.read(out)['characters']['jason']['now'], BOSS)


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
  oeChar: () => ({slots: [{slot: '11111111'}, {slot: '9dc7a0b3'}]}), oeLoad: async () => {}, oeErr: {}, OE: {sel: {}},
  oeSet: (f, who, slot, o) => { ctx.set = {who, slot, o}; },
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  JSON, Object, Array, Number, console,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api = {wdCharLooksStage, onCharLooks};', ctx);
const A = ctx.api;
const html = A.wdCharLooksStage({file: 'f'}, process.argv[3]);
const row = id => { const i = html.indexOf(`data-clid="${id}"`); return i < 0 ? '' : html.slice(i, html.indexOf('</span></li>', i) + 12); };   // to the row's own end
const btn = id => (row(id).match(/<button[^>]*data-act="cl-outfit"[^>]*>/) || [''])[0];
const use = id => (row(id).match(/<button[^>]*data-act="cl-use"[^>]*>/) || [''])[0];
(async () => {
  const ids = JSON.parse(process.argv[4]), out = {};
  for (const id of ids) {
    ctx.set = null; ctx.last = null;
    await A.onCharLooks('cl-outfit', {dataset: {who: process.argv[3], id}});
    out[id] = {btn: btn(id), use: use(id), row: row(id), set: ctx.set, toast: ctx.last};
  }
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    def run_page(self, r, who, ids):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(r, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f, who, json.dumps(ids)],
                                  capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_npc_outfit_off_with_reason(self):
        """Vicki's outfit (all her own pieces) and the Finalchapter boss's and guard's: the button is off, its title and
        a line in the row give the reason, a click adds nothing and says why; Use this look is on as before."""
        r = L.read(CL.save(), lazy=True)
        g = {e['id']: e for e in L.generated()['jason']}
        r['presets']['jason'] = [g[BOSS], g[GUARD]] + r['presets']['jason']
        for who, ids in (('lucia', ['vicki']), ('jason', [BOSS, GUARD])):
            out = self.run_page(r, who, ids)
            for pid in ids:
                o = out[pid]
                self.assertIn('disabled', o['btn'], pid)
                self.assertIn(f'title="{REASON}"', o['btn'], pid)
                self.assertIn(REASON, o['row'].replace(o['btn'], ''), pid)
                self.assertNotIn('disabled', o['use'], pid)
                self.assertIsNone(o['set'], pid)
                self.assertEqual(o['toast'], REASON, pid)
                self.assertNotIn('pieces of the outfit are left out', o['row'], pid)   # nothing is added, so nothing left out

    def test_wearable_outfit_still_added(self):
        """A look whose outfit is all catalogue pieces of the character (none such today; made here) is offered as
        before: the button is on and a click puts the whole outfit, allowUnwritten as before, into the free slot."""
        r = L.read(CL.save(), lazy=True)
        kit = catalogue('L', 'J')
        fake = dict(next(p for p in r['presets']['lucia'] if p['id'] == 'vicki'), id='wearable_test', name='Wearable test',
                    outfit={'kits': [[kit, L.BASE]], 'label': 'cbe62f7c', 'flag': 0, 'allowUnwritten': True},
                    left=[], npcOnly=L.npc_only('lucia', [[kit, L.BASE]]))
        self.assertEqual(fake['npcOnly'], [])
        r['presets']['lucia'].insert(0, fake)
        o = self.run_page(r, 'lucia', ['wearable_test'])['wearable_test']
        self.assertTrue(o['btn'])
        self.assertNotIn('disabled', o['btn'])
        self.assertNotIn(REASON, o['row'])
        self.assertEqual(o['set'], {'who': 'lucia', 'slot': '9dc7a0b3', 'o': fake['outfit']})


class Page(unittest.TestCase):
    def test_source(self):
        """The page reads 'npcOnly' (a list from read(), a count from generated()) and the reason is one string."""
        self.assertIn("const clNpcN = p => (Array.isArray(p?.npcOnly) ? p.npcOnly.length : Number(p?.npcOnly) | 0);", APP)
        self.assertEqual(APP.count(f"const CL_NPC_SLOT = '{REASON}';"), 1)
        self.assertIn('if (clNpcN(p)) { toast(T(CL_NPC_SLOT)); return; }', APP)

    def test_i18n(self):
        """The reason is in all 14 languages, without an em or en dash, and keeps the word NPC (PNJ in French)."""
        self.assertNotIn('\u2014', REASON)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(REASON)
            self.assertTrue(v, code)
            self.assertNotIn('\u2014', v, code)
            self.assertNotIn('\u2013', v, code)
            self.assertTrue('NPC' in v or 'PNJ' in v, code)


if __name__ == '__main__':
    unittest.main()
