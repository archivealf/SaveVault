"""Play as another character on the Edit step's main view (ui/app.js paCard, 1.57.0 playas; 1.59.0: NPC swap's task
card, its sheet replaced by the NPC swap section, tests/test_npcswap_159.py): the card is
in the task hub without the new Wardrobe's preview switch and names the looks confirmed by working saves (Mandy, Vicki,
Sexyy Red, Valentina); the sheet stages a look through Character looks' own handler (onCharLooks), with or without her
clothes, behind the Experimental gate, says how to see it in the game, and puts Lucia back; the edit lists say "Lucia
will look like Mandy"; Find a feature, the Experimental options list and Help lead to it; every word is in all 14
languages. On test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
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
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')

PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {}, calls = [];
const ctx = {
  S: {items: {}, wd: {}, slot: 'f', tab: 'overview'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`, EXP: true,
  WD_EXP: 'sg-wardrobe-experimental', WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: m => { ctx.last = m; },
  wdRender() { calls.push('wdRender'); }, $: () => null, $$: () => [], CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  loading: t => `<loading ${t}>`, whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'),
  nsOpen: (w, adv) => calls.push('ns:' + w + ':' + !!adv), findGo: g => calls.push('findGo:' + JSON.stringify(g)), viewFor: () => 'edit',
  document: {activeElement: null, body: {}}, main: {querySelector: () => null}, JSON, Object, Array, Number, String, console, Promise,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api = {paCard, onPlayAs, onCharLooks, clSent, clReview, clEdit, PA_LOOKS};', ctx);
const A = ctx.api, out = {};
(async () => {
  out.cardStatic = A.paCard({file: 'f'});                                  // before the save's looks are read
  ctx.S.items.f = {charLooks: R};
  out.card = A.paCard({file: 'f'});
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'vicki'}});   // a pick made in NPC swap (Character looks' handler)
  out.cardPicked = A.paCard({file: 'f'});
  out.review = A.clReview(ctx.D.charLooks, 'f');
  await A.onCharLooks('cl-use', {dataset: {who: 'jason', id: 'cal'}});
  out.cardBoth = A.paCard({file: 'f'});
  A.onPlayAs('pa-open', {dataset: {}});                                    // Find a feature, Help, the Experimental options list
  A.onPlayAs('pa-go', {dataset: {place: 'modelswap'}});
  A.onPlayAs('pa-go', {dataset: {place: 'charlooks'}});
  out.sent = [A.clSent({feature: 'charlooks', character: 'lucia', label: 'Mandy look (Lucia)', look: 'mandy', parts: ['face', 'hair', 'body', 'outfit']}),
              A.clSent({feature: 'charlooks', character: 'lucia', label: 'Own look put back (Lucia)', look: 'restore', parts: []}),
              A.clSent({kind: 'bank', label: 'Bank account'})];
  out.calls = calls;
  out.looks = A.PA_LOOKS;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


def run_page():
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'read.json')
        with open(f, 'w') as fh:
            json.dump(L.read(CL.save()), fh)
        proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Sheet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_page()

    def test_card(self):
        """The card names the confirmed looks before and after the save's looks are read, and is NPC swap's task card
        (1.59.0, npcswap): its button opens that section."""
        for html in (self.r['cardStatic'], self.r['card']):
            names = re.findall(r'class="pa-face-n" data-no-i18n>([^<]+)<', html)
            self.assertEqual(names, ['Mandy', 'Vicki', 'Sexyy Red', 'Valentina'])
            self.assertIn('id="task-npcswap" data-act="tab" data-tab="npcswap"', html)
            self.assertIn('<span>NPC swap</span><span class="tag" data-count="npcswap"></span>', html)
            self.assertIn('Play as Mandy, Vicki and more', html)
            self.assertIn('Keep a backup of your save.', html)
            self.assertNotIn('pa-open', html)
        self.assertIn('Lucia will look like Vicki when you save your edits.', self.r['cardPicked'])
        self.assertIn('Change or undo', self.r['cardPicked'])
        self.assertIn('Lucia will look like Vicki when you save your edits. Jason will look like Cal when you save your edits.', self.r['cardBoth'])

    def test_old_ways_in_open_npc_swap(self):
        """'pa-open' (Find a feature, Help, the Experimental options list) and 'pa-go' open NPC swap, the model swap at
        its Advanced part; the sheet of four looks is gone."""
        self.assertEqual([c for c in self.r['calls'] if c.startswith('ns:')], ['ns:lucia:false', 'ns:lucia:true', 'ns:lucia:false'])
        self.assertNotIn('function paBody(', APP)
        self.assertNotIn('pa-dlg', APP)

    def test_edit_lists(self):
        """The Review list and What's being sent say who Lucia will look like."""
        self.assertEqual(self.r['review'], [{'label': 'Lucia will look like Vicki', 'plain': 'Experimental'}])
        a, b, c = self.r['sent']
        self.assertEqual(a, {'label': 'Lucia will look like Mandy', 'value': 'With her clothes'})
        self.assertEqual(b['label'], 'Lucia’s own look goes back')
        self.assertIsNone(c)

    def test_looks_are_the_confirmed_presets(self):
        """PA_LOOKS (the card before the save is read) is charlooks' confirmed looks for Lucia, in their order."""
        want = [[p['id'], p['name']] for (w, _), p in L.PRESETS.items() if w == 'lucia' and p.get('confirmed')]
        self.assertEqual(self.r['looks'], want)


class Engine(unittest.TestCase):
    def test_change_label_is_what_the_page_reads(self):
        """The engine's change line for a look ("Mandy look (Lucia)", look id, parts) is the one clSent reads."""
        _, log = CL.go(CL.save(), preset='mandy')
        c = log[0]
        self.assertEqual((c['feature'], c['character'], c['look']), ('charlooks', 'lucia', 'mandy'))
        self.assertRegex(c['label'], r'^(.+) look \((?:Lucia|Jason)\)$')
        self.assertIn('outfit', c['parts'])


class Page(unittest.TestCase):
    EN = ['Characters you can play as', 'Play as Mandy, Vicki and more',
          'Give Lucia or Jason another character’s face, hair and body: Mandy, Vicki and the game’s other people. Keep a backup of your save.',
          'Lucia will look like {0} when you save your edits.', 'Jason will look like {0} when you save your edits.', 'Change or undo', 'Choose a character',
          'Turn on Experimental options to pick a character. The same switch is at the top of Wardrobe and gear.',
          'Look now', 'Save your edits, then send the save back.',
          'Jason’s own look goes back', 'Lucia’s own look goes back', 'Lucia will look like {0}', 'Jason will look like {0}',
          'Play as Mandy, Vicki, Sexyy Red or Valentina: Lucia takes on their face, hair, body and clothes:',
          'NPC swap, playing as Mandy, Vicki or another character, is one of them. It has the same switch, so you can turn it on there.',
          'How do I play as Mandy, Vicki or another character?',
          'Lucia can take the face, hair, body and clothes of Mandy, Vicki, Sexyy Red or Valentina. Each look matches a save that players confirmed working on PS5 and Xbox. It is experimental: keep a backup of your save.',
          'Open your save, then click Choose a character under Play as Mandy, Vicki and more.',
          'It is at the top of the Edit step, under What do you want to change?',
          'In NPC swap, pick Lucia or Jason, turn on Experimental options if it asks, then click Select on a character.',
          'Leave Her clothes, in the outfit she wears ticked to wear her outfit too.',
          'To undo it, open NPC swap again and click Put Lucia’s own look back, then save and send the save back.',
          # reused from Character looks and the new Wardrobe
          'Play as another character', 'Use this look', 'Remove pick', 'Picked', 'Look now:', 'Experimental options',
          'Open NPC swap', 'NPC swap', 'Player model swap', 'Reading this save…']
    NAMES = ('Lucia', 'Jason', 'Mandy', 'Vicki', 'Sexyy Red', 'Valentina', 'PS5', 'Xbox')

    def test_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s), (code, s))
                self.assertNotIn('—', d[s], (code, s))
                self.assertEqual(s.count('{0}'), d[s].count('{0}'), (code, s))
                for n in self.NAMES:                       # the game's names stay as the game writes them
                    if n in s:
                        self.assertIn(n, d[s], (code, s, n))

    def test_strings_are_the_pages(self):
        for s in self.EN:
            probe = s.split('{0}')[0] if '{0}' in s else s
            if s in ('Lucia will look like {0}', 'Jason will look like {0}'):   # ${whoName(who)} will look like ${name}
                probe = '} will look like ${'
            if s in ('Lucia will look like {0} when you save your edits.', 'Jason will look like {0} when you save your edits.'):
                probe = '} will look like ${name} when you save your edits.'   # paPicked, for either character
            self.assertTrue(probe[:60] in APP, s)
        self.assertFalse(any('—' in s for s in self.EN))

    def test_card_on_the_edit_home(self):
        """The card is in the task hub (no preview switch on the way), under the hub's heading."""
        i = APP.index('function taskHub(s)')
        hub = APP[i:APP.index('\n  }\n', i)]
        self.assertIn('${paCard(s)}', hub)
        self.assertLess(hub.index('id="hub-h"'), hub.index('${paCard(s)}'))
        self.assertLess(hub.index('${paCard(s)}'), hub.index('class="hub-grid"'))
        self.assertNotIn('nw3On', APP[APP.index('function paCard('):APP.index('function onPlayAs(')])

    def test_wired(self):
        self.assertIn("if (a.startsWith('pa-')) { onPlayAs(a, b); return; }", APP)
        self.assertNotIn('onPlayAsInput', APP)                  # 1.59.0: the sheet is NPC swap now
        self.assertNotIn('go.playas', APP)
        self.assertIn('.concat(clReview(d.charLooks, s.file))', APP)
        self.assertIn('const cl = clSent(c);', APP)
        self.assertIn('data-act="pa-open">Play as another character</button>', APP)   # the Experimental options list
        self.assertIn("['play-as', 'How do I play as Mandy, Vicki or another character?',", APP)

    def test_find_words(self):
        """Find a feature finds the sheet under the words players use."""
        m = re.search(r"\['Play as another character', \[W_EDIT\], '([^']+)', \{tab: 'npcswap'\}\]", APP)
        self.assertTrue(m)
        words = m.group(1)
        for w in ('play as', 'mandy', 'vicki', 'npc', 'character swap', 'model swap', 'sexy red', 'sexyy', 'valentina'):
            self.assertTrue(all(x in words for x in w.split()), w)
        self.assertIn("'Play as another character',", APP[APP.index('const FIND_START'):APP.index('\n', APP.index('const FIND_START'))])

    def test_model_swap_credit_kept(self):
        self.assertIn("['save-garage (fork)', 'https://github.com/expcodes/save-garage', 'expcodes',", APP)   # 11 Dec: Credits only


if __name__ == '__main__':
    unittest.main()
