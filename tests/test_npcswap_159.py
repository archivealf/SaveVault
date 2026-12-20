"""NPC swap (1.59.0, npcswap; owner: "a section called npc swap and have all the npc swap stuff in there so its easy to
navigate etc and select who you want to swap too"). One Edit section, 'npcswap', for every look swap: who is changing
(Lucia or Jason, with the look on now), a search, the filters All, Proven on console, Confirmed by players, Story
characters and Other people, the looks as cards with their status ("Proven on PS5/Xbox" for charlooks.PROVEN, "Confirmed
by players" for the new charlooks.PLAYER_CONFIRMED, else "Not tested yet") and Select, which stages the pick through
Character looks' own handler (onCharLooks), and the player model swap as its Advanced part. The hub's Play as card and
the old places lead to it; the page asks no new /api route. PLAYER_CONFIRMED starts empty, so the "Confirmed by players"
paths are checked with a fixture entry. On test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_charlooks_157 as CL
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
PROVEN = {'mandy', 'vicki', 'tal_sr', 'valentina'}
# the fixture: a hand-made Lucia look, a generated Lucia look and Jason's Cal, as players might report them
FIXTURE = {'andrea': {'platform': 'PS5', 'note': 'Face and hair showed after two loads', 'source': 'Discord #looks'},
           'alicia': {'platform': 'Xbox', 'note': '', 'source': 'Discord'},
           'cal': {'platform': 'PS5 and Xbox', 'note': 'Worked on both', 'source': 'GitHub', 'who': 'jason'}}


def block(start, end):
    i = APP.index(start)
    return APP[i:APP.index(end, i)]


NS = block('  // ---- NPC swap (1.59.0', '  // ---- salon safety')
NS_CODE = re.sub(r'^\s*//.*$', '', NS, flags=re.M)              # the code, without its comments


class Engine(unittest.TestCase):
    def test_the_table(self):
        """PLAYER_CONFIRMED is {look id: {platform, note, source}} of real looks, apart from PROVEN (starts empty)."""
        self.assertIsInstance(L.PLAYER_CONFIRMED, dict)
        ids = {pid for _, pid in L.PRESETS}
        for pid, e in L.PLAYER_CONFIRMED.items():
            self.assertIn(pid, ids, pid)
            self.assertTrue(isinstance(e, dict) and isinstance(e.get('platform'), str) and e['platform'], pid)
            for k in ('note', 'source'):
                self.assertIsInstance(e.get(k, ''), str, (pid, k))
            self.assertNotIn(pid, PROVEN, 'a proven look is already "Proven on PS5/Xbox"')

    def test_without_reports_nothing_says_it(self):
        with mock.patch.dict(L.PLAYER_CONFIRMED, clear=True):
            full = L.read(CL.save())
            self.assertFalse(any('playerConfirmed' in p for w in L.WHO for p in full['presets'][w]))
            self.assertIs(L.generated(), L._GEN)                    # the cached list as it is: nothing added
            _, log = CL.go(CL.save(), 'jason', preset='cal')
            self.assertIs(log[0]['players'], False)

    def test_fixture_entry_is_read(self):
        """An entry shows as 'playerConfirmed' in read() (both ways GET /api/items and the full read give it) and in
        generated() (GET /api/charlooks/presets), on that character only; the change log says 'players'."""
        with mock.patch.dict(L.PLAYER_CONFIRMED, FIXTURE, clear=True):
            for lazy in (False, True):
                r = L.read(CL.save(), lazy=lazy)
                got = {(w, p['id']): p['playerConfirmed'] for w in L.WHO for p in r['presets'][w] if 'playerConfirmed' in p}
                want = {('lucia', 'andrea'): {'platform': 'PS5', 'note': 'Face and hair showed after two loads', 'source': 'Discord #looks'},
                        ('jason', 'cal'): {'platform': 'PS5 and Xbox', 'note': 'Worked on both', 'source': 'GitHub'}}
                if not lazy:
                    want[('lucia', 'alicia')] = {'platform': 'Xbox', 'note': '', 'source': 'Discord'}
                self.assertEqual(got, want, lazy)
            gen = {(w, p['id']) for w, g in L.generated().items() for p in g if p.get('playerConfirmed')}
            self.assertEqual(gen, {('lucia', 'alicia')})
            self.assertTrue(all('playerConfirmed' not in p for p in L._GEN['lucia']))   # the cache stays clean
            _, log = CL.go(CL.save(), 'jason', preset='cal')
            self.assertEqual((log[0]['players'], log[0]['tested']), (True, False))
        with mock.patch.dict(L.PLAYER_CONFIRMED, {'cal': dict(FIXTURE['cal'], who='lucia')}, clear=True):
            self.assertIsNone(L.player_confirmed(L.PRESETS[('jason', 'cal')]))    # reported for the other character
        with mock.patch.dict(L.PLAYER_CONFIRMED, {'own': {'platform': 'PS5'}}, clear=True):
            self.assertIsNone(L.player_confirmed(L.PRESETS[('lucia', 'own')]))

    def test_what_a_look_writes_does_not_change(self):
        out0, _ = CL.go(CL.save(), 'jason', preset='cal')
        with mock.patch.dict(L.PLAYER_CONFIRMED, FIXTURE, clear=True):
            out1, _ = CL.go(CL.save(), 'jason', preset='cal')
        self.assertEqual(out0, out1)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
// Character glitches (the model swap), Character looks, Experimental options and NPC swap, as the page has them
const src = js.slice(js.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), js.indexOf('  // ---- salon safety'));
const store = {}, calls = [];
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: false}, slot: 'f', tab: 'npcswap'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`,
  wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`, ERR: {}, D: {}, draftOf: f => ctx.D,
  mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f', applied: null}), toast: m => { ctx.last = m; },
  wdRender() { calls.push('wdRender'); }, renderPending() {}, renderCounts() {}, $: () => null, $$: () => [], CSS: {escape: s => s},
  localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }}, loading: t => `<loading ${t}>`,
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), findGo: g => calls.push('findGo:' + JSON.stringify(g)),
  api: async u => { calls.push('api:' + u); throw new Error('no request in this test'); }, setTimeout: f => calls.push('timer'),
  document: {addEventListener() {}, activeElement: null, body: {}}, main: {querySelector: () => null}, mmJoaat: t => t,
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date, CSS_: null,
};
vm.runInNewContext(src + '\nthis.api = {panelNpcSwap, onNpcSwap, onCharLooks, nsShown, nsCount, nsOpen, clReview, clSent, clEdit, MC, NS_FILTERS};', ctx);
const A = ctx.api, out = {};
const ids = h => [...h.matchAll(/<li class="ns-card ([^"]*)" data-nsid="([^"]+)">([\s\S]*?)<\/li>/g)].map(m => ({id: m[2], cls: m[1], body: m[3]}));
const chips = h => Object.fromEntries([...h.matchAll(/data-act="ns-f" data-f="([a-z]+)"[^>]*><span>([^<]+)<\/span><span class="n" data-no-i18n>([\d,]+)</g)].map(m => [m[1], [m[2], +m[3].replace(/,/g, '')]]));
(async () => {
  // Experimental options off: the switch, the warning, the cards, Select disabled, nothing staged
  out.off = A.panelNpcSwap({file: 'f', applied: null});
  await A.onNpcSwap('ns-use', {dataset: {who: 'lucia', id: 'andrea'}});
  out.offStaged = JSON.stringify(ctx.D.charLooks || null);
  ctx.S.wd.exp = true;
  out.on = A.panelNpcSwap({file: 'f', applied: null});
  out.chips = chips(out.on);
  out.cards = {};
  for (const [f] of A.NS_FILTERS) { ctx.S.wd.nsF = f; ctx.S.wd.nsLimit = 5000; out.cards[f] = ids(A.panelNpcSwap({file: 'f', applied: null})).map(c => [c.id, c.cls, /Proven on PS5\/Xbox/.test(c.body), /Confirmed by players/.test(c.body), /<risk:caution>/.test(c.body), /disabled/.test(c.body)]); }
  ctx.S.wd.nsF = 'all'; ctx.S.wd.nsQ = 'andrea'; ctx.S.wd.nsLimit = 0;
  out.search = ids(A.panelNpcSwap({file: 'f', applied: null})).map(c => c.id);
  ctx.S.wd.nsQ = ''; ctx.S.wd.nsLimit = 0;
  out.page = A.panelNpcSwap({file: 'f', applied: null});
  // Select: through Character looks' handler, exactly the draft onCharLooks makes
  await A.onNpcSwap('ns-use', {dataset: {who: 'lucia', id: 'andrea'}});
  out.viaNs = ctx.D.charLooks; out.toast = ctx.last; out.kept = !!store['sg-charlooks-own'];
  out.count = A.nsCount(ctx.D);
  out.review = A.clReview(ctx.D.charLooks, 'f');
  out.picked = A.panelNpcSwap({file: 'f', applied: null});
  ctx.D = {};
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'andrea'}});
  out.viaCl = ctx.D.charLooks;
  await A.onNpcSwap('ns-unpick', {dataset: {who: 'lucia', id: 'andrea'}});
  out.unpicked = JSON.stringify(ctx.D.charLooks || null);
  await A.onNpcSwap('ns-use', {dataset: {who: 'jason', id: 'cal'}});
  out.jason = ctx.D.charLooks;
  out.reviewCal = A.clReview(ctx.D.charLooks, 'f');
  await A.onNpcSwap('ns-own', {dataset: {who: 'jason'}});
  out.own = ctx.D.charLooks;
  await A.onNpcSwap('ns-restore', {dataset: {who: 'jason'}});            // the copy of his own look kept on the first pick
  out.restore = Object.keys(ctx.D.charLooks?.jason || {});
  // Jason's side: his heading, the look now, the filter counts
  await A.onNpcSwap('ns-who', {dataset: {who: 'jason'}});
  out.who = ctx.S.wd.who;
  out.jasonPage = A.panelNpcSwap({file: 'f', applied: null});
  out.jasonChips = chips(out.jasonPage);
  // the model swap: the models read with Character glitches' own route, its controls
  A.MC.data.f = {characters: {lucia: {kits: []}, jason: {kits: []}}, models: [{id: '072b3ff4', name: 'Jason', model: 'player_jason'}], model: 'd058819f', modelName: 'Lucia'};
  A.MC.ref.f = null;
  out.adv = A.panelNpcSwap({file: 'f', applied: null});
  ctx.D = {mmChar: {model: {id: '072b3ff4', name: 'Jason'}}};          // a model swap staged (Character glitches' draft)
  out.countModel = A.nsCount(ctx.D);
  ctx.S.wd.exp = false;
  out.advOff = A.panelNpcSwap({file: 'f', applied: null});
  out.sent = [A.clSent({feature: 'charlooks', character: 'jason', label: 'Cal look (Jason)', look: 'cal', parts: ['face', 'hair', 'body'], tested: false, players: true}),
              A.clSent({feature: 'charlooks', character: 'jason', label: 'Cal look (Jason)', look: 'cal', parts: ['face', 'hair', 'body'], tested: false, players: false})];
  A.nsOpen('jason', true);
  out.calls = calls;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.dict(L.PLAYER_CONFIRMED, FIXTURE, clear=True):
            read = L.read(CL.save())                       # with the generated looks, as the page has them
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(read, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)
        cls.read = read

    def test_section_parts(self):
        h = self.r['on']
        for s in ('<h2>NPC swap</h2>', 'data-wd-exp', 'Experimental, not tested on a PS5.', 'Keep a backup of your save.',
                  'Who are you changing?', 'data-act="ns-who" data-who="lucia" aria-pressed="true"', 'data-act="ns-who" data-who="jason" aria-pressed="false"',
                  'Lucia now: her own look', 'Jason now: his own look', 'Who should Lucia look like?', 'data-ns-q', 'data-cl-part="face"',
                  '<fold How it works>', 'id="ns-adv"', 'Advanced: Player model swap'):
            self.assertIn(s, h, s)
        self.assertLess(h.index('Who should Lucia look like?'), h.index('id="ns-adv"'))   # Advanced is its own part, last
        self.assertNotIn('My Mods', h)
        self.assertIn('Who should Jason look like?', self.r['jasonPage'])
        self.assertEqual(self.r['who'], 'jason')

    def test_gate(self):
        """Experimental options off: Select is disabled on every card and a click stages nothing."""
        off = self.r['off']
        self.assertIn('Turn on Experimental options to pick a character.', off)
        self.assertTrue(re.search(r'data-act="ns-use"[^>]*disabled', off))
        self.assertFalse(re.search(r'data-act="ns-use"(?![^>]*disabled)[^>]*>', off))
        self.assertEqual(self.r['offStaged'], 'null')
        self.assertFalse(re.search(r'data-act="ns-use"[^>]*disabled', self.r['on']))

    def test_filters_and_counts(self):
        lucia = [p for p in self.read['presets']['lucia'] if p['id'] != 'own']
        c = self.r['chips']
        self.assertEqual(list(c), ['all', 'proven', 'players', 'story', 'people'])
        self.assertEqual([v[0] for v in c.values()], ['All', 'Proven on console', 'Confirmed by players', 'Story characters', 'Other people'])
        self.assertEqual(c['all'][1], len(lucia))
        self.assertEqual(c['proven'][1], 4)
        self.assertEqual(c['players'][1], 2)
        self.assertEqual(c['people'][1], sum(1 for p in lucia if p.get('kind') == 'people'))
        self.assertEqual(c['story'][1] + c['people'][1], c['all'][1])
        self.assertEqual(self.r['jasonChips']['players'][1], 1)
        self.assertEqual(self.r['jasonChips']['proven'][1], 0)

    def test_statuses(self):
        """Each card says one status: Proven on PS5/Xbox (PROVEN), Confirmed by players (the fixture), else Not tested
        yet; the filters show exactly their looks."""
        cards = self.r['cards']
        by = {x[0]: x for x in cards['all']}
        self.assertEqual(len(by), self.r['chips']['all'][1])
        for pid, cls, proven, players, untested, _ in cards['all']:
            want = 'proven' if pid in PROVEN else 'players' if pid in ('andrea', 'alicia') else 'untested'
            self.assertEqual((proven, players, untested), (want == 'proven', want == 'players', want == 'untested'), pid)
            self.assertIn('is-' + want, cls, pid)
        self.assertEqual({x[0] for x in cards['proven']}, PROVEN)
        self.assertEqual({x[0] for x in cards['players']}, {'andrea', 'alicia'})
        order = [x[0] for x in cards['all']]
        self.assertEqual(set(order[:4]), PROVEN)                  # the groups: proven, then players', then the rest
        self.assertEqual(set(order[4:6]), {'andrea', 'alicia'})
        people = {p['id'] for p in self.read['presets']['lucia'] if p.get('kind') == 'people'}
        self.assertEqual({x[0] for x in cards['people']}, people)
        self.assertTrue(people and not people & {x[0] for x in cards['story']})

    def test_groups_search_and_page(self):
        p = self.r['page']
        heads = re.findall(r'<h4 class="ns-group-h">([^<]+)</h4>', p)
        self.assertEqual(heads[:3], ['Proven on console', 'Confirmed by players', 'Story characters'])
        self.assertEqual(len(re.findall(r'class="ns-card ', p)), 48)
        self.assertIn('data-act="ns-more"', p)
        self.assertEqual(self.r['search'], ['andrea'])
        self.assertIn('class="pa-av" data-pa-av="mandy"', p)       # the hub card's round initial
        self.assertIn('From a save players confirmed working', p)
        self.assertIn('PS5: Face and hair showed after two loads', self.r['on'] + p)

    def test_select_is_character_looks(self):
        """Select stages exactly what Character looks' own handler stages (the same draft, the own look kept first, its
        toast); Remove pick and the own look back go through it too, for Lucia and Jason."""
        self.assertEqual(self.r['viaNs'], self.r['viaCl'])
        self.assertEqual(self.r['viaNs'], {'lucia': {'preset': 'andrea', 'parts': ['face', 'hair', 'body']}})
        self.assertEqual(self.r['toast'], 'Look picked. It is written when you save.')
        self.assertTrue(self.r['kept'])
        self.assertEqual(self.r['count'], 1)
        self.assertEqual(self.r['unpicked'], 'null')
        self.assertEqual(self.r['jason'], {'jason': {'preset': 'cal', 'parts': ['face', 'hair', 'body']}})
        self.assertEqual(self.r['own'], {'jason': {'preset': 'own', 'parts': ['face', 'hair', 'body']}})
        self.assertEqual(self.r['restore'], ['restore'])
        self.assertIn('wdRender', self.r['calls'])
        picked = self.r['picked']
        self.assertRegex(picked, r'data-nsid="andrea">[\s\S]*?Picked[\s\S]*?data-act="ns-unpick"')
        self.assertIn('Picked:</span> <b data-no-i18n>Andrea</b>', picked)
        self.assertIn('data-act="ns-own" data-who="lucia"', picked)    # put back her own look
        self.assertIn('data-act="ns-restore" data-who="lucia"', picked)

    def test_lists_of_edits(self):
        self.assertEqual(self.r['review'], [{'label': 'Lucia will look like Andrea', 'plain': 'Experimental, confirmed by players'}])
        self.assertEqual(self.r['reviewCal'], [{'label': 'Jason will look like Cal', 'plain': 'Experimental, confirmed by players'}])
        self.assertEqual([x['value'] for x in self.r['sent']], ['Experimental, confirmed by players', 'Experimental, not tested yet'])

    def test_advanced_model_swap(self):
        """The model swap is Character glitches' own control (data-mc-model, d.mmChar.model), with its warning, behind
        the same gate; the models come with its own route (GET /api/mymods/char, mcLoad), asked for no sooner."""
        adv = self.r['adv'][self.r['adv'].index('id="ns-adv"'):]
        for s in ('Advanced: Player model swap', 'The game can drop pieces when the save loads', 'data-mc-model',
                  '<option value="072b3ff4">Jason (player_jason)</option>', 'data-act="mc-model"', 'data-act="ns-tools"'):
            self.assertIn(s, adv, s)
        self.assertNotIn('My Mods', adv)
        off = self.r['advOff'][self.r['advOff'].index('id="ns-adv"'):]
        self.assertNotIn('data-mc-model', off)
        self.assertIn('data-act="mc-unmodel"', off)               # a staged swap stays in view, and can be taken back
        self.assertEqual(self.r['countModel'], 1)
        self.assertFalse([c for c in self.r['calls'] if c.startswith('api:')])
        self.assertIn('findGo:{"tab":"npcswap","find":"Advanced: Player model swap"}', self.r['calls'])


class Wiring(unittest.TestCase):
    def test_section_registered(self):
        self.assertIn("['wardrobe', 'Wardrobe and gear', 'shirt'], ['npcswap', 'NPC swap', 'user'],", APP)
        self.assertIn("if (S.tab === 'npcswap') return S.items[s.file]?.failed ? failed(S.items[s.file].failed) : S.items[s.file] ? panelNpcSwap(s) : loading('Reading this save…');", APP)
        after = block('  async function afterEdit() {', "    if (S.tab === 'garage') m3dLoad();")
        self.assertIn("if ((S.tab === 'npcswap' || S.tab === 'body') && !S.items[file]) {", after)   # Body sliders too (1.62.0)
        self.assertIn('S.items[file] = await itemsGet(file);', after[after.index("S.tab === 'npcswap'"):])
        self.assertIn('n.npcswap = nsCount(d);', APP)
        self.assertIn("if (a.startsWith('ns-')) { onNpcSwap(a, b); return; }", APP)
        self.assertIn('if (el.dataset?.nsQ !== undefined) {', APP)
        self.assertIn("if (S.tab === 'wardrobe' || S.tab === 'npcswap') wdRender(true);", APP)   # mcLoad
        card = block('  function paCard(s) {', '\n  }\n')
        self.assertIn('id="task-npcswap" data-act="tab" data-tab="npcswap"', card)
        self.assertIn("was === 'npcswap' ? $('#task-npcswap')", APP)

    def test_old_places_lead_here(self):
        self.assertIn("if (place === 'charlooks' || place === 'modelswap') nsOpen(who, place === 'modelswap');", APP)   # nw3GoTo (the new Wardrobe)
        self.assertIn("if (a === 'pa-open') nsOpen('lucia');", APP)
        self.assertIn('nsLink(who) + warn', APP)                                    # Barber & salon's Character looks
        promo = block('  function clPromo(s, who, where) {', '\n  }\n')
        self.assertIn('data-act="ns-open" data-who="${who}"', promo)
        self.assertNotIn('cl-go', promo)
        mc = block('  function mcBlock(s, who) {', '\n  }\n')
        self.assertIn('${mcModelSwap(s, R, st)}', mc)
        self.assertIn('data-act="ns-open" data-who="${who}" data-adv="1"', mc)
        self.assertIn('data-act="ns-open">NPC swap</button>', APP)                  # the Experimental options list
        self.assertIn("{tab: 'npcswap'}]", APP)                                     # Find a feature
        self.assertIn("{tab: 'npcswap', find: 'Advanced: Player model swap'}]", APP)
        self.assertIn('<span>Open NPC swap</span>', INDEX)

    def test_no_new_route_and_no_write_logic(self):
        """The section asks no /api route of its own (savegarage.dev/demo answers only recorded routes) and writes
        through Character looks and Character glitches only."""
        self.assertNotIn('/api/', NS_CODE)
        self.assertNotRegex(NS_CODE, r'\bapi\(')
        self.assertNotIn('d.charLooks =', NS_CODE)
        self.assertNotIn('charLooks[', NS_CODE)
        self.assertIn("await onCharLooks(cl, {dataset: {who, id: b.dataset.id || ''}});", NS)
        self.assertIn('mcModelSwap(s, R, st)', NS)

    def test_rules(self):
        for txt in (NS, block('  function paCard(s) {', '\n  }\n')):
            self.assertNotIn('—', txt)
            self.assertNotIn('My Mods', txt)
            self.assertNotIn('MC_BADGE', txt)
        self.assertIn('.ns-grid {', CSS)
        self.assertRegex(CSS, r'@media \(max-width: 600px\) \{\n  \.ns-who \{ grid-template-columns: minmax\(0, 1fr\); \}')


class Words(unittest.TestCase):
    EN = ['NPC swap', 'Proven on PS5/Xbox', 'Confirmed by players', 'Experimental, confirmed by players',
          'Every look swap, for Lucia and Jason, is in one place now: NPC swap.', 'Open NPC swap',
          'The player model swap is also in NPC swap, under Advanced, with every look swap.',
          'Jason will look like {0} when you save your edits.',
          'Give Lucia or Jason another character’s face, hair and body: Mandy, Vicki and the game’s other people. Keep a backup of your save.',
          'Proven on console', 'From a save players confirmed working', 'From a community outfit file',
          'A story disguise of Jason’s own pieces', 'A story disguise of Lucia’s own pieces', 'One of the game’s other people',
          'Made from the game’s data for this character', 'From the game’s data for this character', 'Face and hair only',
          'Lucia now:', 'Jason now:', 'Jason now: his own look', 'Lucia now: her own look', 'Jason now: a mix of looks',
          'Lucia now: a mix of looks', 'Picked:', 'Who are you changing?', 'Select',
          'No player reports yet. Looks players confirm working in the game show here.', '{0} characters',
          'Advanced: Player model swap',
          'Changes the model the save loads the player in as, in place of the looks above. It is not a look: the game may not show it at all.',
          'More character glitches, any look piece, NPC hair and tattoos, are in Wardrobe and gear, Tools & hair.',
          'Play as another character: give Lucia or Jason the face, hair and body of Mandy, Vicki or one of the game’s other people. Nothing changes in your save until you save your edits.',
          'Experimental options are on: you can select a character.', 'Who should Jason look like?', 'Who should Lucia look like?',
          'Put another character’s face, hair and body on Lucia or Jason, or swap the player model:',
          'NPC swap, playing as Mandy, Vicki or another character, is one of them. It has the same switch, so you can turn it on there.',
          'In NPC swap, pick Lucia or Jason, turn on Experimental options if it asks, then click Select on a character.',
          'Leave Her clothes, in the outfit she wears ticked to wear her outfit too.',
          'To undo it, open NPC swap again and click Put Lucia’s own look back, then save and send the save back.',
          'Which parts change, putting the own look back and the player model swap are in NPC swap, with every look swap.',
          # reused
          'All', 'Story characters', 'Other people', 'Look now', 'Picked', 'Remove pick', 'Open Tools & hair', 'Search characters',
          'Turn on Experimental options to pick a character. The same switch is at the top of Wardrobe and gear.']
    NAMES = ('Lucia', 'Jason', 'Mandy', 'Vicki', 'PS5', 'Xbox')
    TEMPLATED = {'Lucia now:', 'Jason now:', 'Jason will look like {0} when you save your edits.', '{0} characters'}

    def test_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s), (code, s))
                self.assertNotIn('—', d[s], (code, s))
                self.assertNotIn('My Mods', d[s], (code, s))
                self.assertEqual(s.count('{0}'), d[s].count('{0}'), (code, s))
                for n in self.NAMES:
                    if n in s:
                        self.assertIn(n, d[s], (code, s, n))

    def test_strings_are_the_pages(self):
        page = APP + INDEX
        for s in self.EN:
            if s in self.TEMPLATED:
                continue
            self.assertIn(s, page, s)
        self.assertIn('${whoName(who)} now:', NS)
        self.assertIn('${nf.format(total)} characters', NS)
        self.assertFalse(any('—' in s for s in self.EN))


if __name__ == '__main__':
    unittest.main()
