"""Dress an NPC look in both wardrobes (1.60.0, npcdress). The owner: "on the old wardrobe and the new one can you have it
so you can use the models from the npc swap so people can dress them on the wardrobe too".

What is checked here (engine/npcdress.py has the research):
* a look written, then the wardrobes' edits through the real Save edits path (savedit.apply, what app.patch_prepare
  runs), in the same Save edits and in a later one: the look records, the look's pieces in the outfit worn, the render
  cache and the two outfit pointers are kept byte for byte as the look written alone holds them;
* the guard: a part that took look pieces, their drawing entries or the pointers out has them put back;
* Wear it now (npcDress): the clothes of the outfit worn change, every look piece stays; its refusals;
* the model picker stages the same Character looks edit as NPC swap (the page's own handlers, run in Node), and the
  labels ("Dressing Lucia as Mandy") and words in both wardrobes and in all 14 languages.
The small synthetic saves of test_mandybatch_160 and test_charlooks_157; the owner's game-written saves too when they
are on this machine (read only)."""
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
import app
import charlooks as L
import equip
import featurelib as fl
import npcdress as N
import outfiteditor
import removeclothes as R
import savedit
import test_charlooks_157 as CL
import test_mandybatch_160 as MB
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
CONTRACT = (ROOT / 'ui' / 'wardrobe' / 'CONTRACT.md').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
MANDY = MB.MANDY                                     # Mandy on Lucia, face, hair, body and her clothes
BASE = '44e21c90'
REAL = [p for p in MB.REAL if os.path.exists(p)]
KEYS = [
    'Dressing Lucia as {0}', 'Dressing Jason as {0}', 'Dressing Lucia', 'Dressing Jason',
    'Dressing Lucia with a mix of looks', 'Dressing Jason with a mix of looks',
    'Model to dress', 'Lucia (her own look)', 'Jason (his own look)',
    'Turn on Experimental options to pick a model.', 'In the save as last written.',
    'The clothes here are the ones the character can buy in the game. Pieces only NPCs wear can’t go into a saved outfit: '
    'the game leaves that outfit empty. To wear the NPC’s own clothes, tick the look’s clothes option in NPC swap.',
    'A saved outfit can’t hold the NPC’s face, so wearing it at a wardrobe in the game may bring the own face back. Wear it '
    'now puts the clothes into the outfit the character has on, and keeps the NPC’s face, hair and body there.',
    'The 3D view keeps the player’s own model: there are no 3D models of the game’s other people yet.',
    'Wear it now with this look', 'Don’t wear it now', 'Pick or make an outfit first, then wear it now.',
    'Worn now when you save: {0} pieces, with the NPC look kept.',
    'These clothes go on over the NPC look when you save.', 'It won’t be worn now. The outfit stays in your edits.',
    'Wear it now needs an NPC look and Experimental options on.',
    'Lucia: clothes worn now over the NPC look', 'Jason: clothes worn now over the NPC look',
    'Wear it now is only for a character with an NPC look on. Pick the look in NPC swap first, or save it.',
    'A piece only NPCs wear can’t be worn this way. The NPC’s own clothes go on through the look’s clothes option in NPC swap.',
    'About dressing a model',
]


def look_bytes(b):
    """Each character's look as the save holds it, byte for byte: every record with a head (the look records), the
    look's pieces in the outfit worn (in order), the render cache and the two outfit pointers."""
    t = fl.Save(b).text(L.LOOKS)
    out = {}
    for who in L.WHO:
        st = L.worn_state(t, who)
        out[who] = {'records': {'%08x' % s: bytes(t[x:y]) for s, (x, y), _ in L.records(t, who)},
                    'pieces': N.pieces(who, st['kits'][1]) if st['kits'] else None,
                    'cache': bytes(t[slice(*st['cache'][0])]) if st['cache'] else None,
                    'ptr': {k: bytes(t[slice(*v[0])]) for k, v in st['ptr'].items()}}
    return out


def worn(b, who='lucia'):
    return L.worn_state(fl.Save(b).text(L.LOOKS), who)['kits'][1]


def clothes(b, who='lucia'):
    return [k for k, _ in worn(b, who) if N.is_clothes(who, k)]


def equippable(b, a, own):
    """A garment of own that Equip item by hash puts on in both saves (its state known, its slot not kept elsewhere)."""
    for k in own[1:40]:
        try:
            for x in (b, a):
                equip.apply(x, {'lucia': {'equip': [k], 'acknowledgeUnverified': True}})
        except fl.FeatureError:
            continue
        return k
    raise AssertionError('no garment to equip')


def wardrobe_edits(b, own, eq=None):
    """The two wardrobes' edits a player makes with Mandy on (each one savedit part): the Outfit editor's and the new
    Wardrobe's saved outfit (outfitEditor), Remove owned clothing (41 pieces, and all), Equip item by hash, Wear it now."""
    rem = R.status(b)['lucia']['items']
    return {'outfitEditor': {'outfitEditor': MB.outfit_editor(b)},
            'removeClothing': {'removeClothing': {'remove': [{'owner': 'lucia', 'item': h} for h in rem[:41]]}},
            'removeAll': {'removeClothing': {'all': ['lucia']}},
            'equip': {'equip': {'lucia': {'equip': [eq or own[1]], 'acknowledgeUnverified': True}}},
            'npcDress': {'npcDress': {'experimental': True, 'lucia': {'kits': [[own[1], BASE], [own[2], BASE]]}}}}


class Keep:
    """The checks for a save b and its owned garments: the look written alone, then with each wardrobe edit (same
    Save edits), and the look in the save first, then each edit (a later Save edits)."""

    def keep(self, b, own):
        a, _ = savedit.apply(b, {'charLooks': MANDY})
        want = look_bytes(a)
        self.assertTrue(want['lucia']['pieces'])
        eq = equippable(b, a, own)
        for name, ed in wardrobe_edits(b, own, eq).items():
            with self.subTest(name, when='same Save edits'):
                x, _ = savedit.apply(b, dict(ed, charLooks=MANDY))
                self.assertEqual(look_bytes(x), want)
            with self.subTest(name, when='later Save edits'):
                x, log = savedit.apply(a, ed)
                self.assertEqual(look_bytes(x), want)
                self.assertFalse([y for y in log if y.get('step') == 'kept'])      # nothing dropped: the guard writes nothing
        x, _ = savedit.apply(a, wardrobe_edits(b, own)['npcDress'])
        self.assertEqual(clothes(x), [own[1], own[2]])                          # Mandy's clothes off, these on


class Synthetic(Keep, unittest.TestCase):
    def test_look_kept_through_wardrobe_edits(self):
        """On test_mandybatch_160's synthetic save (Lucia owns 45 garments)."""
        b, own = MB.synthetic()
        self.keep(b, own)


@unittest.skipUnless(REAL, "the owner's game-written saves aren't on this machine")
class RealSaves(Keep, unittest.TestCase):
    def test_look_kept_through_wardrobe_edits(self):
        for p in REAL:
            with self.subTest(os.path.basename(p)):
                b = open(p, 'rb').read()
                own = ['%08x' % i for i, sl, _ in equip._wardrobes(fl.Save(b).text(N.money.SEC_INV))['lucia'][1]
                       if N.L.slot_wearable('lucia', '%08x' % i) and int(N.items.ITEMS[i]['s'], 16) != 0]
                slots, pick = set(), []
                for k in own:                                   # one garment per wardrobe slot
                    sl = N.items.ITEMS[int(k, 16)]['s']
                    if sl not in slots and int(k, 16) not in equip.HIDES['lucia']:
                        slots.add(sl)
                        pick.append(k)
                self.keep(b, pick)


class Guard(unittest.TestCase):
    def setUp(self):
        b, self.own = MB.synthetic()
        self.a, _ = savedit.apply(b, {'charLooks': MANDY})
        self.eq = equippable(b, self.a, self.own)

    def strip(self, b, pieces=True, cache=True, ptr=True):
        """b with Mandy's pieces taken out of the outfit worn, her entries out of the cache, a pointer moved off it: what
        a part that rebuilt the outfit worn would leave."""
        s = fl.Save(b)
        t = s.text(L.LOOKS)
        st = L.worn_state(t, 'lucia')
        mine = {k for k, _ in N.pieces('lucia', st['kits'][1])}
        cuts = []
        if pieces:
            cuts.append((*st['kits'][0], L._text([x for x in st['kits'][1] if x[0] not in mine])))
        if cache:
            keep = [e for e in st['cache'][1] if L._kitid(e) not in mine]
            cuts.append((*st['cache'][0], b'[' + b','.join(keep + [L.EMPTY_ENTRY] * (len(st['cache'][1]) - len(keep))) + b']'))
        if ptr:
            cuts.append((*st['ptr'][L.K_ACTIVE][0], b'{"$data":"0x%08x"}' % CL.OUTFIT))
        for x, y, nb in sorted(cuts, key=lambda c: -c[0]):
            t = t[:x] + nb + t[y:]
        s.set_text(L.LOOKS, t)
        return s.build()

    def test_rekeep_puts_everything_back(self):
        """The pieces back in the outfit worn (in order, at the end), their drawing entries back, both pointers on it."""
        held = N.hold(self.a)
        self.assertEqual(set(held), {'lucia'})
        cut = self.strip(self.a)
        self.assertNotEqual(look_bytes(cut), look_bytes(self.a))
        back, log = N.rekeep(cut, held)
        self.assertEqual(look_bytes(back)['lucia']['pieces'], look_bytes(self.a)['lucia']['pieces'])
        self.assertEqual(look_bytes(back)['lucia']['ptr'], look_bytes(self.a)['lucia']['ptr'])
        st = L.worn_state(fl.Save(back).text(L.LOOKS), 'lucia')
        self.assertLessEqual({k for k, _ in held['lucia']['pieces'] if k in L.ALL_CACHE}, {L._kitid(e) for e in st['cache'][1]})
        self.assertEqual([y['step'] for y in log], ['kept'])
        self.assertEqual(N.rekeep(back, held), (back, []))                  # the same again changes nothing

    def test_nothing_lost_nothing_written(self):
        self.assertEqual(N.rekeep(self.a, N.hold(self.a)), (self.a, []))
        self.assertEqual(N.hold(MB.synthetic()[0]), {})                      # her own look: nothing to keep

    def test_savedit_runs_the_guard_after_the_wardrobe_parts(self):
        """A wardrobe part that dropped the look (Equip item by hash made to, here) has it put back by Save edits."""
        real = equip.apply
        def dropping(b, edit, evidence=None):
            out, log = real(b, edit, evidence)
            return self.strip(out), log
        with mock.patch.object(equip, 'apply', dropping):
            x, log = savedit.apply(self.a, {'equip': {'lucia': {'equip': [self.eq], 'acknowledgeUnverified': True}}})
        self.assertEqual(look_bytes(x)['lucia']['pieces'], look_bytes(self.a)['lucia']['pieces'])
        self.assertEqual(look_bytes(x)['lucia']['ptr'], look_bytes(self.a)['lucia']['ptr'])
        self.assertIn('kept', [y.get('step') for y in log if y.get('what') == 'npcdress'])
        self.assertIn(self.eq, [k for k, _ in worn(x)])                      # the equip itself stays

    def test_look_parts_come_after_the_guard(self):
        """The look parts (Story hairstyles, Barber, Tattoos, Character looks, Character glitches) change a look on
        purpose, so they run after the guard; Wear it now after Character looks."""
        src = (ROOT / 'engine' / 'savedit.py').read_text(encoding='utf-8')
        body = src[src.index('def _apply(b, edits, items0):'):src.index('def item_note(')]
        at = {k: body.index(k) for k in ("npcdress.hold(b)", "edits.get('removeItems')", "edits.get('outfitEditor')",
                                         "edits.get('equip')", "npcdress.rekeep", "edits.get('storyHair')",
                                         "edits.get('charLooks')", "edits.get('npcDress')", "edits.get('mmChar')")}
        order = sorted(at, key=at.get)
        self.assertEqual(order, ["npcdress.hold(b)", "edits.get('removeItems')", "edits.get('outfitEditor')",
                                 "edits.get('equip')", "npcdress.rekeep", "edits.get('storyHair')",
                                 "edits.get('charLooks')", "edits.get('npcDress')", "edits.get('mmChar')"])


class WearNow(unittest.TestCase):
    def setUp(self):
        b, self.own = MB.synthetic()
        self.b = b
        self.a, _ = savedit.apply(b, {'charLooks': MANDY})

    def go(self, b, kits, who='lucia', **more):
        return N.apply(b, {'experimental': True, who: {'kits': kits}, **more})

    def test_clothes_change_look_stays(self):
        x, log = self.go(self.a, [[self.own[1], BASE], [self.own[2], BASE]])
        self.assertEqual(clothes(x), [self.own[1], self.own[2]])
        self.assertEqual(look_bytes(x), look_bytes(self.a))
        self.assertEqual(log[-1]['what'], 'npcdress')
        self.assertEqual(self.go(x, [[self.own[1], BASE], [self.own[2], BASE]]), (x, []))     # the same again: nothing
        # the look's own pieces sent with the clothes (the Wardrobe's Wearing now holds them) are kept, not doubled
        y, _ = self.go(self.a, [[k, s] for k, s in N.pieces('lucia', worn(self.a))] + [[self.own[1], BASE]])
        self.assertEqual(clothes(y), [self.own[1]])
        self.assertEqual(look_bytes(y), look_bytes(self.a))

    def test_the_looks_own_clothes_can_stay_on(self):
        mandy = clothes(self.a)
        self.assertTrue(mandy)
        x, _ = self.go(self.a, [[mandy[0], BASE], [self.own[1], BASE]])
        self.assertEqual(clothes(x), [mandy[0], self.own[1]])

    def test_with_the_look_in_one_save_edits(self):
        """A look picked and not saved yet goes in first (Character looks before Wear it now)."""
        x, _ = savedit.apply(self.b, {'charLooks': MANDY, 'npcDress': {'experimental': True, 'lucia': {'kits': [[self.own[1], BASE]]}}})
        self.assertEqual(clothes(x), [self.own[1]])
        self.assertEqual(look_bytes(x), look_bytes(self.a))

    def test_refusals(self):
        def code(b, edit):
            with self.assertRaises(fl.FeatureError) as e:
                N.apply(b, edit)
            return str(e.exception)
        k = [[self.own[1], BASE]]
        self.assertEqual(code(self.a, {'lucia': {'kits': k}}), 'experimental_off')
        self.assertEqual(code(self.b, {'experimental': True, 'lucia': {'kits': k}}), 'no_npc_look')       # her own look
        self.assertEqual(code(self.a, {'experimental': True, 'lucia': {'kits': [['958612ae', BASE]]}}), 'npc_only')   # Kodak's chain
        jason = next(i for i, e in N.items.ITEMS.items() if e.get('l') == 4 and e.get('c') == 'J' and e.get('k') == 'clothing'
                     and i not in N.items.OWNER_ONLY)
        self.assertEqual(code(self.a, {'experimental': True, 'lucia': {'kits': [['%08x' % jason, BASE]]}}), 'not_compatible')
        self.assertEqual(code(self.a, {'experimental': True, 'lucia': {'kits': [[self.own[1], '12345678']]}}), 'bad_state')
        hides = '%08x' % next(iter(equip.HIDES['lucia']))
        self.assertEqual(code(self.a, {'experimental': True, 'lucia': {'kits': [[hides, BASE]]}}), 'hides_outfit')
        for bad in ({'experimental': True}, {'experimental': True, 'lucia': {'kits': 'x'}},
                    {'experimental': True, 'lucia': {'kits': [[self.own[1], BASE], [self.own[1], BASE]]}},
                    {'experimental': True, 'lucia': {'kits': [], 'more': 1}}):
            self.assertEqual(code(self.a, bad), 'bad_request')

    def test_read_and_the_outfit_editor(self):
        self.assertEqual(N.read(self.b)['lucia'], {'on': False, 'pieces': [], 'clothes': []})
        r = N.read(self.a)['lucia']
        self.assertTrue(r['on'])
        self.assertEqual(r['pieces'], [k for k, _ in N.pieces('lucia', worn(self.a))])
        cur = next(c for c in outfiteditor.read(self.a)['characters'] if c['key'] == 'lucia')['current']
        self.assertEqual(cur['lookPieces'], r['pieces'])
        self.assertEqual(next(c for c in outfiteditor.read(self.b)['characters'] if c['key'] == 'lucia')['current'].get('lookPieces', []), [])

    def test_request_reaches_savedit(self):
        # 1.64.0 (noshow-164): patch_edits stamps the save's platform onto the npcDress edit (xbox from the session)
        self.assertEqual(app.patch_edits({'npcDress': {'experimental': True}})['npcDress'], {'experimental': True, 'xbox': False})
        with self.assertRaises(ValueError):
            app.patch_edits({'npcDress': [1]})


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const cut = (a, z) => js.slice(js.indexOf(a), js.indexOf(z, js.indexOf(a)));
const src = cut("  // ---- EXPCODES' FORK: CHARACTER GLITCHES", '  // ---- salon safety') + cut('  function nw3CharLooks(f) {', '  function nw3GoTo(');
const store = {}, calls = [];
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true}, slot: 'f', tab: 'wardrobe'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`,
  wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`, ERR: {}, D: {}, draftOf: f => ctx.D,
  mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ctx.SLOT, toast: m => { ctx.last = m; },
  wdRender() { calls.push('wdRender'); }, renderPending() {}, renderCounts() {}, $: () => null, $$: () => [], CSS: {escape: s => s},
  localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }}, loading: t => `<loading ${t}>`,
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), findGo: g => calls.push('findGo:' + JSON.stringify(g)), nsOpen() {},
  api: async u => { calls.push('api:' + u); return {written: true, characters: ctx.NOW}; },
  setTimeout: f => f(), OE: {sel: {}}, oeChar: () => ctx.OEC, oeNow: (f, who, c, sel) => ctx.OEC.slots.find(x => x.slot === sel)?.t || null,
  document: {addEventListener() {}, activeElement: null, body: {}}, main: {querySelector: () => null}, mmJoaat: t => t,
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\nthis.exported = {onNpcSwap, ndPick, ndActs, ndLook, ndLabel, ndCard, ndWear, ndEdit, ndReview, nw3CharLooks, onNpcDress, CLN};', ctx);
const A = ctx.exported, out = {};
const fresh = () => { ctx.D = {}; ctx.SLOT = {file: 'f', applied: null}; };
const tick = async () => { for (let i = 0; i < 5; i++) await new Promise(r => setImmediate(r)); };
(async () => {
  // the model picker and NPC swap's "Use this look": the same edit in the draft
  fresh(); await A.onNpcSwap('ns-use', {dataset: {who: 'lucia', id: 'mandy'}}); out.swap = JSON.parse(JSON.stringify(ctx.D));
  fresh(); out.acts = await A.ndPick('lucia', 'mandy'); out.pick = JSON.parse(JSON.stringify(ctx.D));
  fresh(); await A.onNpcSwap('ns-use', {dataset: {who: 'jason', id: 'tal_kb'}}); out.swapJ = JSON.parse(JSON.stringify(ctx.D));
  fresh(); await A.ndPick('jason', 'tal_kb'); out.pickJ = JSON.parse(JSON.stringify(ctx.D));
  // labels: picked, not saved
  fresh(); await A.ndPick('lucia', 'mandy'); out.look = A.ndLook('f', 'lucia'); out.label = A.ndLabel('lucia', out.look);
  ctx.D = {charLooks: {lucia: {preset: 'mandy', parts: ['face', 'hair', 'body', 'outfit']}, jason: {preset: 'tal_kb', parts: ['face', 'hair', 'body']}}};
  out.labelL = A.ndLabel('lucia', A.ndLook('f', 'lucia')); out.labelJ = A.ndLabel('jason', A.ndLook('f', 'jason'));
  ctx.OEC = {current: {lookPieces: ['da41b1ae']}, slots: [{slot: '9dc7a0b3', t: {kits: [['da41b1ae', '44e21c90'], ['239be3cc', '44e21c90']]}}]};
  out.card = A.ndCard(ctx.SLOT, 'lucia', '9dc7a0b3');
  out.cardCurrent = A.ndCard(ctx.SLOT, 'lucia', 'current');
  // Wear it now: the outfit's clothes, the look's own pieces left out
  ctx.OE.sel.f = {lucia: '9dc7a0b3'};
  A.onNpcDress('nd-wear', {dataset: {who: 'lucia'}}); out.dress = JSON.parse(JSON.stringify(ctx.D.npcDress || null));
  out.cardStaged = A.ndCard(ctx.SLOT, 'lucia', '9dc7a0b3'); out.review = A.ndReview(ctx.D.npcDress);
  // the own look back through the picker: the pick goes, and Wear it now with it, as NPC swap's Remove pick
  const both = () => ({charLooks: {lucia: {preset: 'mandy', parts: ['face', 'hair', 'body', 'outfit']}, jason: {preset: 'tal_kb', parts: ['face', 'hair', 'body']}}});
  ctx.D = {...both(), npcDress: ctx.D.npcDress};
  out.ownActs = await A.ndPick('lucia', ''); out.afterOwn = JSON.parse(JSON.stringify(ctx.D));
  ctx.D = both();
  await A.onNpcSwap('ns-unpick', {dataset: {who: 'lucia'}}); out.swapUnpick = JSON.parse(JSON.stringify(ctx.D));
  // a save with Mandy written (as last written): the label says so with nothing picked; own puts her own look back
  ctx.NOW = {lucia: {now: 'mandy', cacheMissing: false, problem: null}, jason: {now: 'own', cacheMissing: false, problem: null}};
  ctx.D = {}; ctx.SLOT = {file: 'f', modified: true, revision: 'r', editedAt: 't', applied: {charLooks: {lucia: {preset: 'mandy', parts: ['face']}}}};
  ctx.D = {charLooks: {lucia: {preset: 'mandy', parts: ['face']}}};
  A.nw3CharLooks('f'); await tick();
  out.saved = A.ndLook('f', 'lucia'); out.savedLabel = A.ndLabel('lucia', out.saved);
  out.actsOwn = A.ndActs('', null, true, false); out.actsKept = A.ndActs('', {preset: 'vicki'}, true, true); out.actsSame = A.ndActs('mandy', {preset: 'mandy'}, true, true);
  // Experimental options off: the picker is off and Wear it now too
  ctx.S.wd.exp = false; fresh(); out.offActs = await A.ndPick('lucia', 'mandy'); out.offCard = A.ndCard(ctx.SLOT, 'lucia', '9dc7a0b3');
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = L.read(CL.save())                                  # every look, the generated ones too (Kodak among them)
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, 'read.json')
            with open(a, 'w') as fh:
                json.dump(r, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), a], capture_output=True, text=True, timeout=180)
        if proc.returncode:
            raise AssertionError(proc.stderr)
        cls.o = json.loads(proc.stdout)

    def test_picker_stages_the_npc_swap_edit(self):
        """Picking Mandy (Lucia) or Kodak (Jason) in the model picker stages exactly what NPC swap's Use this look does,
        through the same handler (onCharLooks 'cl-use')."""
        o = self.o
        self.assertEqual(o['acts'], ['cl-use'])
        self.assertEqual(o['pick'], o['swap'])
        self.assertEqual(o['pick']['charLooks']['lucia']['preset'], 'mandy')
        self.assertEqual(o['pickJ'], o['swapJ'])
        self.assertEqual(o['pickJ']['charLooks']['jason']['preset'], 'tal_kb')
        # and the own look: the pick taken back as NPC swap's Remove pick does, Wear it now with it
        self.assertEqual(o['ownActs'], ['cl-unpick'])
        self.assertEqual(o['afterOwn'], o['swapUnpick'])
        self.assertEqual(o['actsOwn'], ['cl-own'])
        self.assertEqual(o['actsKept'], ['cl-unpick', 'cl-restore'])
        self.assertEqual(o['actsSame'], [])
        self.assertEqual(o['offActs'], [])

    def test_labels(self):
        o = self.o
        self.assertEqual(o['label'], 'Dressing Lucia as Mandy')
        self.assertTrue(o['look']['staged'])
        self.assertEqual(o['labelL'], 'Dressing Lucia as Mandy')
        self.assertEqual(o['labelJ'], 'Dressing Jason as Kodak')
        self.assertEqual(o['savedLabel'], 'Dressing Lucia as Mandy')            # in the save as last written
        self.assertFalse(o['saved']['staged'])
        c = o['card']
        self.assertIn('Dressing Lucia as Mandy', c)
        self.assertIn('Experimental, not tested on a PS5 yet', c)
        self.assertIn('Model to dress', c)
        self.assertIn('<option value="mandy" selected>Mandy</option>', c)
        self.assertIn('Lucia (her own look)', c)
        self.assertIn('Not in the save yet: it goes in when you press Save edits.', c)
        self.assertIn(KEYS[11], c)
        self.assertIn('data-act="nd-wear"', c)
        self.assertIn('Pick or make an outfit first, then wear it now.', o['cardCurrent'])

    def test_wear_now_from_the_outfit_editor(self):
        o = self.o
        self.assertEqual(o['dress'], {'lucia': {'kits': [['239be3cc', '44e21c90']]}})     # Mandy's head left out
        self.assertIn('Worn now when you save: 1 pieces, with the NPC look kept.', o['cardStaged'])
        self.assertIn('data-act="nd-unwear"', o['cardStaged'])
        self.assertEqual(o['review'][0]['label'], 'Lucia: clothes worn now over the NPC look')
        self.assertNotIn('npcDress', o['afterOwn'])
        self.assertIn('disabled', o['offCard'].split('data-nd-model')[1].split('>')[0])

    def test_draft_and_send(self):
        """The draft part goes with Save edits (experimental: true), counts as an edit, comes back after a save."""
        self.assertIn("...(ndCount(d.npcDress) ? {npcDress: {experimental: true, ...(d.npcDress?.force ? {force: true} : {}), ...ndEdit(d.npcDress)}} : {}),", APP)
        self.assertIn("d.npcDress = ndEdit(a.npcDress);", APP)
        self.assertIn("+ clCount(d.charLooks) + ndCount(d.npcDress) +", APP)
        self.assertIn("&& !d.npcDress &&", APP)
        self.assertIn("'npcDress', 'slotsCleanup'", APP)


class NewWardrobe(unittest.TestCase):
    def test_host_members(self):
        body = APP[APP.index('  function nw3Host() {'):APP.index('  function nw3CharLooks(f) {')]
        for k in ('npcLook', 'pickModel', 'wearNow', 'wornNow'):
            self.assertRegex(body, r'[{\s,]%s:' % k)
            self.assertIn('"%s"' % k, CONTRACT)
        self.assertIn('pickModel: (who, id) => ndPick(who, id || \'\')', body)     # the classic picker's own path
        self.assertIn('label: ndLabel(who, x)', body)

    def test_shell_draws_the_label_picker_and_wear_now(self):
        self.assertIn('data-wdx-npc-tag', INDEX)
        self.assertIn('data-wdx-model', INDEX)
        self.assertIn("ctx.host.pickModel?.(ctx.store.get().who, e.target.value || null)", INDEX)
        self.assertIn("ctx.host.wearNow?.(who, kits)", INDEX)
        self.assertIn("ctx.builder.target(who)?.kits", INDEX)
        self.assertIn('Experimental, not tested on a PS5 yet', INDEX)
        for k in ('Model to dress', 'Wear it now with this look', 'Don’t wear it now', KEYS[11], KEYS[12], KEYS[13]):
            self.assertIn(k, INDEX)

    def test_no_npc_models_in_3d(self):
        """The 3D assets hold Lucia's and Jason's models only, so the view keeps the player's model and says so."""
        self.assertIn("NPC_3D", INDEX)
        self.assertIn('manifest `characters` holds\n  lucia and jason only', CONTRACT)


class Words(unittest.TestCase):
    def test_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in KEYS:
                with self.subTest(code, key=k[:40]):
                    self.assertIn(k, d)
                    self.assertTrue(d[k])
                    self.assertNotIn('\u2014', d[k])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])))
                    for name in ('Lucia', 'Jason', 'PS5'):
                        self.assertTrue(name[:4] in d[k] or name not in k, name)   # Polish declines them

    def test_no_em_dash_in_the_new_words(self):
        for k in KEYS:
            self.assertNotIn('\u2014', k)
        for src in (APP[APP.index('  // ---- Dress an NPC look'):APP.index('  // ---- Experimental options: one switch')],
                    (ROOT / 'engine' / 'npcdress.py').read_text(encoding='utf-8')):
            self.assertNotIn('\u2014', src)

    def test_page_errors(self):
        for code in ('no_npc_look', 'npc_only'):
            self.assertIn('save_%s:' % code, APP)


if __name__ == '__main__':
    unittest.main()
