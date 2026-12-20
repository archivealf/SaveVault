"""Editing a saved ready-made outfit (1.60.0, editpremade; Discord thread 1581164989178187916, lucabiack: "I'd love to
edit some outfits that I have saved that I got from the premade outfits such as Ratface or the SWAT outfit").

What the save holds: a ready-made outfit Saved outfits put in a slot is an ordinary SavedOutfits record (its pieces, its
name label and flag, outfits.outfit_text), no game outfit id, and the engine already lets that slot change: a costume
piece the slot holds stays writable there (outfiteditor.py KEPT PIECES). Nothing was locked; the page gave no way from
the outfit to the Outfit editor, and an outfit staged in Saved outfits isn't in its slot until you save. So the outfit is
changed in its own slot (Change it in the Outfit editor on Saved outfits, app.js oeOpen; the new Wardrobe through
host.takeEdit), never as a copy in another slot: there, taking one piece off leaves its other costume pieces outside
the whole game outfit, which the engine refuses (unowned_garment). The #312 rule holds: nothing new is offered, and a
piece only NPCs wear (charlooks.npc_only) put into such a slot is still refused.

On test_outfits' small synthetic save (nothing here comes from a real save; the outfits are outfitdata's)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import shutil
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import featurelib as fl
import items
import outfitdata as D
import outfiteditor as X
import outfits as O
import savedit
import test_outfits as T
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
CONTRACT_MD = (ROOT / 'ui' / 'wardrobe' / 'CONTRACT.md').read_text(encoding='utf-8')
NODE = shutil.which('node')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
BASE = '44e21c90'
WORN = 0x9d26590d                                               # the game slot the characters wear in the fixture
NPC_PIECE = '3ebf066c'                                          # Jason's Finalchapter boss outfit: his ped data only (#312)
SHADES_J = '020ebcbf'                                           # a catalogue glasses item of Jason's (test_outfit_editor)
TEXTS = (
    'Lucia is wearing this outfit, so it can’t be changed here. Wear something else in the game and save there first.',
    'Jason is wearing this outfit, so it can’t be changed here. Wear something else in the game and save there first.',
    'This is a ready-made outfit. Change it here like any other outfit: take pieces off, swap them or add more. Its costume pieces stay allowed in this outfit slot, but not in a copy of it in another slot.',
    'To change that outfit itself, save first, then pick it here.',
)
READY = [o for o in D.OUTFITS if not o.get('story')]
STORY = [o for o in D.OUTFITS if o.get('story')]


def named(who, name):
    return next(o for o in D.OUTFITS if o['who'] == who and o['name'] == name and not o.get('story'))


_ADDED = {}


def added(o):
    """The fixture with outfit o added through Saved outfits, as the player did -> (bytes, its slot hex, its slot as
    Saved outfits reads it: kits, label, flag, empty, unknown, leftover, worn, has). Kept per outfit: the tests only
    read it."""
    if o['id'] not in _ADDED:
        b, _ = savedit.apply(T.save(), {'outfits': {o['who']: [o['id']]}})
        c = next(c for c in O.read(b)['characters'] if c['key'] == o['who'])
        at = next(x['at'] for x in c['outfits'] if x['id'] == o['id'])
        _ADDED[o['id']] = (b, at, next(x for x in c['outfitSlots'] if x['slot'] == at), c)
    return _ADDED[o['id']][:3]


def free_slot(o):
    """A listed outfit slot that is empty in the fixture with outfit o added (another slot than its own)."""
    b, at, _ = added(o)
    return next(x['slot'] for x in _ADDED[o['id']][3]['outfitSlots'] if x['empty'] and x['listed'] and x['slot'] != at)


def kits_of(sl):
    return [[k['id'], k['state']] for k in sl['kits']]


def edit(who, slot, kits, label, flag=0, **kw):
    return {who: {'slots': {slot: {'kits': kits, 'label': label, 'flag': flag if kits else 0}}, **kw}}


def refused(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class SaveData(unittest.TestCase):
    """Why the outfit is changed where it is (choice (a)): what the slot holds, and what the engine accepts there."""

    def test_a_ready_made_outfit_is_an_ordinary_record(self):
        """Every ready-made outfit lands as a plain record: its own pieces (less a vest the character doesn't own,
        leftOut), its label and flag; Saved outfits knows it is there ('has'), and the Outfit editor reads the slot as
        any other (not unknown, not a leftover)."""
        for o in READY:
            b, at, sl = added(o)
            gone = next(x['leftOut'] for x in _ADDED[o['id']][3]['outfits'] if x['id'] == o['id'])
            self.assertEqual(kits_of(sl), [k for k in o['kits'] if k[0] not in gone], o['id'])
            self.assertEqual((sl['label'], sl['flag']), (o['label'], o['flag']), o['id'])
            self.assertFalse(sl['unknown'] or sl['leftover'] or sl['empty'], o['id'])
            self.assertEqual(sl['has'], o['id'])
        swat = named('jason', 'SWAT')                                  # the Outfit editor reads that slot the same way
        b, at, sl = added(swat)
        oe = next(s for s in next(c for c in X.read(b)['characters'] if c['key'] == 'jason')['slots'] if s['slot'] == at)
        self.assertEqual((kits_of(oe), oe['label'], oe['flag'], oe['unknown']), (kits_of(sl), sl['label'], sl['flag'], False))

    def test_every_ready_made_outfit_can_lose_any_piece_in_its_slot(self):
        """Taking any one piece off a ready-made outfit in its own slot passes the engine's check: the costume pieces
        left stay allowed there (KEPT PIECES). 50 outfits, every piece."""
        n = 0
        for o in READY:
            b, at, sl = added(o)
            kits = kits_of(sl)
            for i in range(len(kits)):
                rest = kits[:i] + kits[i + 1:]
                if not rest:
                    continue
                self.assertIsNone(refused(lambda: X.check(b, edit(o['who'], at, rest, sl['label'], sl['flag']))), (o['id'], kits[i][0]))
                n += 1
        self.assertGreater(n, 300)

    def test_every_story_outfit_can_lose_a_piece_in_its_slot(self):
        """The story outfits Saved outfits adds the same way (391): the last piece off, in their own slot. Ten at a time
        (the game lists ten a character), all ten slots in one check; a refusal names its slot."""
        n = 0
        for who in ('lucia', 'jason'):
            mine = [o for o in STORY if o['who'] == who]
            for i in range(0, len(mine), 10):
                group = mine[i:i + 10]
                b, _ = savedit.apply(T.save(), {'outfits': {who: [o['id'] for o in group]}})
                c = next(c for c in O.read(b)['characters'] if c['key'] == who)
                slots = {}
                for o in group:
                    sl = next(x for x in c['outfitSlots'] if x['slot'] == next(y['at'] for y in c['outfits'] if y['id'] == o['id']))
                    if len(sl['kits']) > 1:
                        slots[sl['slot']] = {'kits': kits_of(sl)[:-1], 'label': sl['label'], 'flag': sl['flag']}
                try:
                    X.check(b, {who: {'slots': slots}})
                except fl.FeatureError as e:
                    self.fail('%s %s %s' % (e, getattr(e, 'detail', ''), getattr(e, 'field', '')))
                n += len(slots)
        self.assertGreater(n, 300)

    def test_swat_changed_and_saved(self):
        """Jason's SWAT (the report's): a piece off and his own glasses added, saved; the slot holds that, keeps its
        name, Saved outfits no longer counts it as the bundled SWAT, and it can be changed again after the save."""
        swat = named('jason', 'SWAT')
        b, at, sl = added(swat)
        kits = kits_of(sl)
        target = kits[1:] + [[SHADES_J, BASE]]
        e = edit('jason', at, target, sl['label'], acknowledgeUnverified=True)
        self.assertIsNone(refused(lambda: X.check(b, e)))
        out, log = savedit.apply(b, {'outfitEditor': e})
        now = next(s for s in next(c for c in X.read(out)['characters'] if c['key'] == 'jason')['slots'] if s['slot'] == at)
        self.assertEqual([k[0] for k in kits_of(now)], [k[0] for k in target])
        self.assertEqual(now['label'], swat['label'])
        c = next(c for c in O.read(out)['characters'] if c['key'] == 'jason')
        self.assertIsNone(next(x for x in c['outfitSlots'] if x['slot'] == at)['has'])
        again = kits_of(now)[1:]                                        # another piece off, after the save
        self.assertIsNone(refused(lambda: X.check(out, edit('jason', at, again, now['label']))))

    def test_a_copy_in_another_slot_cannot_lose_a_piece(self):
        """Why not "Edit a copy" (choice (b)): the whole outfit copied into another slot is fine, but one piece off the
        copy leaves its other costume pieces outside the whole game outfit, and the engine refuses that copy
        (unowned_garment). It is so for SWAT and for most ready-made outfits."""
        swat = named('jason', 'SWAT')
        b, at, sl = added(swat)
        other = free_slot(swat)
        kits = kits_of(sl)
        self.assertIsNone(refused(lambda: X.check(b, edit('jason', other, kits, sl['label']))))
        self.assertEqual(refused(lambda: X.check(b, edit('jason', other, kits[1:], sl['label']))), 'unowned_garment')
        self.assertIsNone(refused(lambda: X.check(b, edit('jason', at, kits[1:], sl['label']))), 'in its own slot: fine')
        n = 0
        for o in READY:
            b, at, sl = added(o)
            n += refused(lambda: X.check(b, edit(o['who'], free_slot(o), kits_of(sl)[:-1], sl['label'], sl['flag']))) is not None
        self.assertGreaterEqual(n, 40, 'a copy that loses a piece is refused for most ready-made outfits')

    def test_the_outfit_being_worn_stays_refused(self):
        """The outfit the character wears can't be changed (slot_worn), ready-made or not: the page says so instead of
        offering the button."""
        swat = named('jason', 'SWAT')
        b, at, sl = added(swat)
        s = fl.Save(b)
        t = s.text(O.SEC)
        s.set_text(O.SEC, t.replace(b'"$0x6a7e136d":{"$data":"0x%08x"}' % WORN, b'"$0x6a7e136d":{"$data":"0x%s"}' % at.encode(), 1))
        b2 = s.build()
        self.assertEqual(refused(lambda: X.check(b2, edit('jason', at, kits_of(sl)[1:], sl['label']))), 'slot_worn')
        c = next(c for c in O.read(b2)['characters'] if c['key'] == 'jason')
        self.assertTrue(next(x for x in c['outfitSlots'] if x['slot'] == at)['worn'])


class NpcOnly(unittest.TestCase):
    """The #312 rule (npcslot-160): pieces only NPCs can wear aren't offered for a slot."""

    def test_an_npc_piece_stays_refused_in_a_ready_made_slot(self):
        """Opening a ready-made outfit offers nothing new; an NPC's own piece (Jason's Finalchapter boss outfit) put into
        the SWAT slot by hand is refused as before."""
        self.assertEqual(L.npc_only('jason', [[NPC_PIECE, BASE]]), [[NPC_PIECE, BASE]])
        swat = named('jason', 'SWAT')
        b, at, sl = added(swat)
        self.assertEqual(refused(lambda: X.check(b, edit('jason', at, kits_of(sl) + [[NPC_PIECE, BASE]], sl['label']))), 'unverified_garment')

    def test_the_ready_made_pieces_are_the_games_own(self):
        """The ready-made outfits' costume pieces have no wardrobe item (slot_wearable is false for them), but they are
        not NPC pieces: each is in a record the game wrote for that character (src 'both', 'mega', 'modded') or worn on
        a PS5 ('leonida', tested), and the engine counts them as written for that character. So the edit keeps them as
        the slot holds them, and leaves none out."""
        for o in READY:
            b, at, sl = added(o)
            costume = [k[0] for k in kits_of(sl) if not L.slot_wearable(o['who'], k[0])]
            p = X.check_pieces(b, edit(o['who'], at, kits_of(sl), sl['label'], sl['flag']))[o['who']][at]
            for g in costume:
                self.assertNotIn('unverified_garment', p[g], (o['id'], g))
                self.assertNotIn('unwritten_garment', p[g], (o['id'], g))


# ---------------------------------------------------------------- the page
def cut(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i + len(start)) + len(end)]


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const cut = (a, b) => { const i = js.indexOf(a); if (i < 0) throw new Error('missing ' + a); return js.slice(i, js.indexOf(b, i + a.length) + b.length); };
const src = [cut('  const OF_EDIT_WORN = ', '\n  }\n'), cut('  const OE_PREMADE = ', '\n  }\n'), cut('  function nw3Host() {', '\n  }\n')].join('\n');
const focused = [];
const ctx = {
  S: {wd: {who: 'lucia', sub: 'outfits'}, slot: 'f'}, OE: {sel: {}, q: 'x'}, W3: {hidden: new Set(['a'])}, NW3: {edit: null}, WD_PAGE: 120,
  esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, api: () => null, PAGE_VERSION: '1.60.0', window: {}, motionOK: () => false,
  CSS: {escape: s => s}, $: s => ({scrollIntoView() {}, focus() { focused.push(s); }}), wdRender() {}, oeLoad: async () => { ctx.loaded = true; },
  slotOf: () => ({file: 'f'}), JSON, Object, Array, Number, console, Set,
};
const SLOTS = [{slot: '563e915a', unknown: false}, {slot: '6d89bedc', unknown: true}];
const NOW = {'563e915a': {kits: [['5599fb5b', '44e21c90'], ['c3cfb786', 'eb7ff01d']], label: 'd54c587f', flag: 0}};
ctx.oeChar = (f, who) => (f === 'f' && who === 'jason' ? {slots: SLOTS} : null);
ctx.oeNow = (f, who, c, slot) => NOW[slot] || null;
ctx.nw3On = () => ctx.on;
vm.runInNewContext(src + '\nthis.api_ = {ofEditBtn, oeOpen, nw3Host};', ctx);
const A = ctx.api_;
(async () => {
  const out = {};
  const c = {key: 'jason', outfitSlots: [{slot: '563e915a', worn: false}, {slot: '880274e1', worn: true}, {slot: '6d89bedc', unknown: true}]};
  out.btn = A.ofEditBtn(c, '563e915a'); out.worn = A.ofEditBtn(c, '880274e1'); out.unknown = A.ofEditBtn(c, '6d89bedc');
  out.none = A.ofEditBtn(c, null); out.lucia = A.ofEditBtn({key: 'lucia', outfitSlots: [{slot: '880274e1', worn: true}]}, '880274e1');
  ctx.on = false;
  await A.oeOpen('f', 'jason', '563e915a');
  out.classic = {who: ctx.S.wd.who, sub: ctx.S.wd.sub, sel: ctx.OE.sel, q: ctx.OE.q, hidden: ctx.W3.hidden.size, edit: ctx.NW3.edit, focused: [...focused]};
  await A.oeOpen('f', 'mike', '563e915a'); await A.oeOpen('f', 'jason', 'zz');
  out.bad = ctx.NW3.edit;
  ctx.on = true;
  await A.oeOpen('f', 'jason', '563e915a');
  out.nw3edit = ctx.NW3.edit;
  const h = A.nw3Host();
  out.take = h.takeEdit(); out.again = h.takeEdit();
  ctx.NW3.edit = {file: 'other', who: 'jason', slot: '563e915a'}; out.otherFile = h.takeEdit();
  ctx.NW3.edit = {file: 'f', who: 'jason', slot: '6d89bedc'}; out.unknownSlot = h.takeEdit();
  ctx.NW3.edit = {file: 'f', who: 'lucia', slot: '563e915a'}; out.noChar = h.takeEdit();
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(NODE, 'Node.js is not installed')
class PageRun(unittest.TestCase):
    def test_button_open_and_hand_over(self):
        """ofEditBtn: a button on an outfit this save holds, the reason on the one worn, nothing on a slot Save Garage
        doesn't know. oeOpen: the Outfit editor on that slot (Wardrobe and gear's character and part, the slot picked
        and focused); with the new Wardrobe on, the request for it too. takeEdit: the slot as the Outfit editor shows
        it, once, and nothing for another save, a slot Save Garage doesn't know or a character not read."""
        proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertIn('data-act="of-edit"', out['btn'])
        self.assertIn('data-who="jason"', out['btn'])
        self.assertIn('data-slot="563e915a"', out['btn'])
        self.assertIn('Change it in the Outfit editor', out['btn'])
        self.assertNotIn('<button', out['worn'])
        self.assertIn(TEXTS[1], out['worn'])
        self.assertIn(TEXTS[0], out['lucia'])
        self.assertEqual((out['unknown'], out['none']), ('', ''))
        self.assertEqual(out['classic'], {'who': 'jason', 'sub': 'editor', 'sel': {'f': {'jason': '563e915a'}}, 'q': '', 'hidden': 0, 'edit': None,
                                          'focused': ['[data-act="oe-pick"][data-slot="563e915a"]']})
        self.assertIsNone(out['bad'])
        self.assertEqual(out['nw3edit'], {'file': 'f', 'who': 'jason', 'slot': '563e915a'})
        self.assertEqual(out['take'], {'who': 'jason', 'slot': '563e915a', 'label': 'd54c587f', 'flag': 0, 'allowUnwritten': False,
                                       'kits': [['5599fb5b', '44e21c90'], ['c3cfb786', 'eb7ff01d']]})
        for k in ('again', 'otherFile', 'unknownSlot', 'noChar'):
            self.assertIsNone(out[k], k)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class NewWardrobe(unittest.TestCase):
    def test_take_edit_becomes_the_draft_in_its_slot(self):
        """The new Wardrobe asks host.takeEdit() at mount: the outfit becomes Jason's draft in its own slot (one undo
        step), and Write to save picks that slot. Asked again after update(), nothing more comes."""
        import test_wardrobe3d_shell as SH
        out = SH.node(SH.FAKE_DOM + '''
globalThis.window = {innerWidth: 1280, innerHeight: 900, addEventListener() {}};
const I = await import(%s);
const SLOTS = [{slot: '00001001', number: 1, listed: true, name: 'SWAT', empty: false, pieces: 2, free: false, edited: false, staged: null},
  {slot: '00001002', number: 2, listed: true, name: '', empty: true, pieces: 0, free: true, edited: false, staged: null}];
let asked = 0, edit = {who: 'jason', slot: '00001001', label: 'd54c587f', flag: 0, allowUnwritten: false, kits: [['5599fb5b', '44e21c90'], ['c3cfb786', 'eb7ff01d']]};
const host = {contract: 1, demo: false, file: () => 'SAVE1', who: () => 'lucia', T: s => s, quality: () => 'web', setQuality() {},
  models3d: () => ({manifest: {}}), toast() {}, outfitSlots: () => SLOTS, editorDraft: () => ({slots: {}}),
  takeEdit: () => { asked++; const e = edit; edit = null; return e; },
  outfitEditor: async () => ({characters: [{key: 'jason', current: {slot: '00001009', kits: []}, labels: [], states: [], shown: {}, owned: [], untested: [],
    modelStates: {}, guessStates: {}, slots: SLOTS.map(x => ({slot: x.slot, empty: x.empty, kits: [], label: '00000000', flag: 0}))}]}),
  api: async p => { if (p.startsWith('/api/outfit-editor/check')) return {problems: {}, pieces: {}}; throw Object.assign(new Error('no'), {code: 'not_here'}); },
  stageSlot() {}};
const root = new El('div');
const h = await I.mount(root, host);
const {ctx} = h, q = s => root.querySelector(s), sleep = ms => new Promise(r => setTimeout(r, ms));
const out = {};
const o = ctx.store.outfit('jason');
out.who = ctx.store.get().who; out.slot = o.slot; out.label = o.label; out.pieces = o.pieces.map(p => [p.id, p.state]); out.undo = ctx.store.canUndo('jason');
I.update(); await sleep(20);
out.asked = asked; out.still = ctx.store.outfit('jason').pieces.length;
fire(root, 'click', q('[data-wdx-write]')); await sleep(30);
out.pick = q('[data-wdx-write-dlg]').querySelector('[data-wdx-slot]').children.filter(x => 'selected' in x.attrs).map(x => x.attrs.value);
I.unmount();
console.log(JSON.stringify(out));''' % json.dumps((SH.WD / 'index.js').as_uri()))
        self.assertEqual(out['who'], 'jason')
        self.assertEqual((out['slot'], out['label']), ('00001001', 'd54c587f'))
        self.assertEqual(out['pieces'], [['5599fb5b', '44e21c90'], ['c3cfb786', 'eb7ff01d']])
        self.assertTrue(out['undo'], 'one undo step')
        self.assertEqual((out['asked'], out['still']), (2, 2), 'asked at mount and after update(); handed over once')
        self.assertEqual(out['pick'], ['00001001'], 'Write to save picks the outfit’s own slot')


class Page(unittest.TestCase):
    def test_wired_in(self):
        """The button is on a ready-made card and a story row this save holds, and on Your outfit slots' rows (an outfit
        changed in the Outfit editor opens its own slot); the action goes to oeOpen; the Outfit editor has its two lines;
        the new Wardrobe asks for the outfit at mount and after each update."""
        card = cut(APP, '  function ofCard(c, o, title, on, replacing, room, lim, selected = false) {', '\n  }\n')
        self.assertIn('${ofHas(c, o) && o.at ? ofEditBtn(c, o.at) : \'\'}', card)
        self.assertIn("const ctl = has ? `<span class=\"of-srow-state\">In this save</span>${o.at ? ofEditBtn(c, o.at) : ''}`", APP)
        row = cut(APP, '  function ofSlotRow(c, file, r, titleDisp, titleOf) {', '\n  }\n')
        self.assertIn("${!r.by && !r.empty ? ofEditBtn(c, r.slot) : ''}", row)
        self.assertIn('data-act="of-edit" data-who="${who}" data-slot="${esc(r.slot)}">Change it in the Outfit editor</button>', row)
        self.assertIn("if (a === 'of-edit') { await oeOpen(s.file, b.dataset.who, b.dataset.slot); return; }", APP)
        main = cut(APP, '  function oeMain(s, who) {', '\n  }\n')
        self.assertIn('${heldOutfit && !staged && !c.slots[i].unknown ?', main)
        self.assertIn("${staged.by === 'clear' ? '' : ` ${esc(OE_STAGED_EDIT)}`}", main)
        for k, v in (('OE_PREMADE', TEXTS[2]), ('OE_STAGED_EDIT', TEXTS[3])):
            self.assertEqual(APP.count(f"const {k} = '{v}';"), 1, k)
        self.assertIn('takeEdit: () => {', cut(APP, '  function nw3Host() {', '\n  }\n'))
        self.assertIn('  await openEdit(ctx);\n  return {ctx, update, unmount};', INDEX)
        self.assertIn("  ctx.bus.emit('host:update', {});\n  openEdit(ctx).catch(() => {});\n}", INDEX)
        self.assertIn('| `takeEdit()` |', CONTRACT_MD)
        self.assertIn('"takeEdit"]', CONTRACT_MD)

    def test_texts(self):
        """The four new texts in all 14 languages, without an em or en dash; Lucia and Jason keep their names. The
        button's own text was translated already."""
        for k in TEXTS + ('Change it in the Outfit editor',):
            self.assertNotIn('\u2014', k)
            self.assertIn(k, APP)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            for i, k in enumerate(TEXTS + ('Change it in the Outfit editor',)):
                v = d.get(k)
                self.assertTrue(v, (code, k[:40]))
                self.assertNotIn('\u2014', v, code)
                self.assertNotIn('–', v, code)
                if i < 2:
                    self.assertIn(('Lucia', 'Jason')[i], v, code)
                self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', v), code)


if __name__ == '__main__':
    unittest.main()
