# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's outfit builder (lane E: ui/wardrobe/builder.js and store.js, CONTRACT.md "builder.js" and
"Store"), run in Node with the engine's data as /api/outfit-editor gives it and a fake page: the starting draft is what
the save shows the character wearing (no undo step), putting a piece on takes off what shares its wardrobe slot or part
of the body and keeps the pairs the game wears together (the engine's layers and pieceLayers, underwear, a record's two
tops), a one-piece takes off tops and bottoms, wear styles come only from the game's own states, the diff compares with
the save, the engine's codes become a status per piece, the right experimental switch is offered for each problem
(GitHub #263), writing hands the target and the character's options to the page, and every word has 14 languages."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
SRC = (WD / 'builder.js').read_text('utf-8')
CSS = (WD / 'builder.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
EM = '—'

FAKE = r'''
const [B, S, Bu] = await Promise.all([import(%s), import(%s), import(%s)]);
const BASE = '44e21c90', TUCK = 'cf0f312f', LOWER = '7b3af719', UNDERL = '75eb6957', UNDERU = '3edc3c10', UP2 = '025dd593', UP5 = '106d71ba', HEAD = 'a037e99f';
const id = n => n.padStart(8, '0');
const J = id('a1'), T = id('a2'), V = id('a3'), SK = id('a4'), F = '5d61ba5b', U1 = 'b31b16de', U2 = 'a0bb721b', D = id('a5'), BR = id('a6'),
  H1 = id('a7'), H2 = id('a8'), G1 = id('a9'), G2 = id('aa'), E1 = id('ab'), T2 = id('ac'), KIT = id('b1'), AD = id('b2'), UT = id('b3'), C1 = id('c1'), C2 = id('c2');
const ITEMS = {[J]: ['bottom', LOWER], [T]: ['top', UP2], [V]: ['top', UP5], [SK]: ['bottom', LOWER], [F]: ['bottom', UNDERL], [U1]: ['bottom', UNDERL],
  [U2]: ['bottom', UNDERL], [D]: ['full', LOWER], [BR]: ['top', UNDERU], [H1]: ['hat', HEAD], [H2]: ['hat', HEAD], [G1]: ['accessory', null, 'm1'],
  [G2]: ['accessory', null, 'm1'], [E1]: ['accessory', null, 'm2'], [T2]: ['top', UP2], [KIT]: ['feet', null, null, 'kit'], [AD]: ['neck', null],
  [UT]: ['gloves', null], [C1]: ['neck', null, null, 'story'], [C2]: ['gloves', null, null, 'story']};
const data = {item: (x, w) => ITEMS[x] && w === 'lucia' ? {id: x, who: w, name: 'Piece ' + x, part: ITEMS[x][0], slot: ITEMS[x][1], model: ITEMS[x][2] || x,
  fits: ITEMS[x][3] || 'own', states: []} : null, names: async () => ({}), thumb: () => null, group: () => null};
const OE = {characters: [
  {key: 'lucia', current: {slot: '3db5f65a', kits: [{id: J, state: BASE, slot: LOWER}, {id: T, state: TUCK, slot: UP2}]},
   slots: [{slot: '11111111', empty: false, listed: true, label: 'cbe62f7c', labelName: 'Outfit', flag: 0, kits: [{id: T, state: BASE, slot: UP2}, {id: V, state: BASE, slot: UP5}, {id: C1, state: BASE, slot: null}]},
           {slot: '22222222', empty: true, listed: true, label: '00000000', flag: 0, kits: []},
           {slot: '33333333', empty: true, listed: false, label: '00000000', flag: 0, kits: []}],
   owned: [J, T, V, SK, F, U1, U2, D, BR, H1, H2, G1, G2, E1, T2, UT],
   shown: {[J]: [BASE], [T]: [BASE, TUCK], [V]: [BASE], [C1]: [BASE]},
   untested: [UT], guessStates: {[UT]: BASE}, modelStates: {[AD]: '9c783318'}, wholeOutfits: [[C1, C2]],
   states: [{hash: BASE, name: 'base'}, {hash: TUCK, name: 'tucked_short_tshirt'}], labels: [{hash: 'cbe62f7c', name: 'Outfit'}]},
  {key: 'jason', current: {slot: '3db5f65a', kits: []}, slots: [], owned: [], shown: {}}],
  layers: [[UNDERL, LOWER], ['74b680fb', LOWER]], pieceLayers: [[F], [U1, U2]], maxKits: 60, generic: 'cbe62f7c'};
// the engine's check, as check_pieces would answer for these pieces
function engineCheck(body) {
  const e = body.edit.lucia, [slot, t] = Object.entries(e.slots)[0], pieces = {};
  for (const [g, st] of t.kits) pieces[g] = g === KIT ? [t.allowUnwritten ? 'unwritten_garment' : 'unverified_garment']
    : g === UT ? [e.allowUntested && st === BASE ? 'untested_state' : 'unknown_state'] : [];
  const hard = Object.entries(pieces).find(([, c]) => c.includes('unverified_garment'));
  return {problems: {lucia: {[slot]: hard ? [] : Object.values(pieces).flat().filter(c => c === 'unknown_state')}}, pieces: {lucia: {[slot]: pieces}},
    ...(hard ? {refused: 'unverified_garment', detail: hard[0], field: 'lucia:' + slot} : {})};
}
const mem = new Map(), session = {getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v))};
const bus = B.create(), store = S.create({bus, session, initial: {who: 'lucia', file: 'SAVE1'}});
const ev = {toast: [], announce: [], check: [], write: [], select: []};
bus.on('toast', d => ev.toast.push(d)); bus.on('announce', d => ev.announce.push(d.text)); bus.on('check:result', d => ev.check.push(d));
bus.on('write:done', d => ev.write.push(d)); bus.on('item:select', d => ev.select.push(d.id));
let exp = true, pageOpts = {};
const calls = [], staged = [];
const host = {demo: false, file: () => 'SAVE1', T: s => s, experimental: () => exp, outfitEditor: async () => OE, models3d: () => null,
  api: async (path, body) => { calls.push(path); if (path === '/api/outfit-editor/check') return engineCheck(body); return {item: null}; },
  stageSlot: (w, slot, t, o) => { staged.push([w, slot, t, o]); pageOpts = o || {}; }, editorDraft: () => ({slots: {}, ...pageOpts})};
const ctx = {bus, store, data, host, esc: s => String(s), css() {}};
const b = Bu.create(ctx);
let html = '';
const box = {set innerHTML(v) { html = v; }, get innerHTML() { return html; }, querySelector() { return null; }, contains() { return false; }, remove() {}};
const el = {insertAdjacentHTML() {}, querySelector: s => (s === '[data-wdx-wear]' ? box : null), addEventListener() {}, removeEventListener() {}, contains: () => false};
const settle = async () => { for (let i = 0; i < 8; i++) await new Promise(r => setTimeout(r, 0)); };
const ids = () => store.outfit('lucia').pieces.map(p => p.id);
const out = {};
'''


def node(body):
    script = FAKE % tuple(json.dumps((WD / f).as_uri()) for f in ('bus.js', 'store.js', 'builder.js')) + body
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = node(r'''
b.mount(el); await settle();
out.seed = ids(); out.seedUndo = store.canUndo('lucia'); out.saved = store.get().saved.lucia.pieces.map(p => p.id);
const step = (x, st) => { b.apply({type: 'wear', id: x, ...(st ? {state: st} : {})}); return ids(); };
out.skirt = step(SK); out.skirtToast = ev.toast.at(-1);
out.fishnets = step(F); out.fishAnn = ev.announce.at(-1);
out.thong = step(U1); out.thong2 = step(U2);
out.dress = step(D); out.bra = step(BR); out.tee = step(T); out.vest = step(V); out.tee2 = step(T2);
out.hats = [step(H1), step(H2)].map(a => a.filter(x => x === H1 || x === H2));
out.glasses = [step(G1), step(E1), step(G2)].map(a => a.filter(x => [G1, G2, E1].includes(x)));
b.undo(); out.undo = ids().filter(x => [G1, G2, E1].includes(x)); b.redo();
out.again = b.apply({type: 'wear', id: G2});
out.hist = store.history('lucia').undo.length;
bus.emit('item:try', {id: T, who: 'lucia'});
out.teeState = b.target().kits.find(k => k[0] === T)?.[1];
// the strip's chip says the way it is worn; the toggle is in the selected piece's details (1.60.0)
out.chipWay = /class="wdx-chip-way">Tucked in</.test(html);
store.set({selected: T});
out.seg = /data-wdx-state="44e21c90"/.test(html) && /data-wdx-state="cf0f312f"/.test(html) && html.includes('Tucked in') && html.includes('Standard');
out.oneStop = (html.match(/data-wdx-b="select"[^>]*tabindex="0"/g) || []).length;
out.noRawCode = !/>0x[0-9A-F]{8}</.test(html.replace(/<span class="wdx-chip-code"[^>]*>0x[0-9A-F]{8}<\/span>/g, ''));
store.set({selected: null});
b.apply({type: 'state', id: T, state: BASE});
out.teeBase = b.target().kits.find(k => k[0] === T)?.[1];
out.diff = b.diff();
out.three = html.includes('Usual way in 3D');
// a tile clicked twice fast: on, then off (item:try with off, 1.60.0); a double hide toggle ends where it began
bus.emit('item:try', {id: H1, who: 'lucia'}); bus.emit('item:try', {id: H1, who: 'lucia', off: true});
out.toggled = ids().includes(H1);
b.apply({type: 'hide', id: T, hidden: true}); b.apply({type: 'hide', id: T, hidden: false});
out.hiddenAfter = store.outfit('lucia').pieces.find(p => p.id === T)?.hidden;
b.apply({type: 'pin', id: T, pinned: true}); b.apply({type: 'clear', keepPinned: true});
out.cleared = ids(); out.clearToast = ev.toast.at(-1)?.undo;
b.apply({type: 'clear'}); out.empty = ids();
out.persisted = JSON.parse(mem.get('sg-wdx-draft:SAVE1')).hist.lucia.undo.length > 3;
const s2 = S.create({session, initial: {file: 'SAVE1'}}); s2.restore();
out.reseed = s2.seed('lucia', {pieces: [{id: J, state: null, hidden: false, pinned: false}]});
console.log(JSON.stringify(out));''')

    def test_starting_draft_is_what_she_wears(self):
        o = self.out
        self.assertEqual(o['seed'], ['000000a1', '000000a2'])
        self.assertFalse(o['seedUndo'], 'the starting draft is no undo step')
        self.assertEqual(o['saved'], o['seed'], 'compared with what she wears now while no slot is picked')
        self.assertFalse(o['reseed'], 'a session draft with history is never replaced by the starting one')

    def test_same_wardrobe_slot_comes_off(self):
        o = self.out
        self.assertEqual(o['skirt'], ['000000a2', '000000a4'], 'the skirt replaces the jeans (one lower_layer_02 piece)')
        self.assertTrue(o['skirtToast']['undo'])
        self.assertIn('Took off', o['skirtToast']['text'])
        self.assertEqual(o['hats'], [['000000a7'], ['000000a8']])

    def test_pairs_the_game_wears_together_stay(self):
        o = self.out
        self.assertEqual(o['fishnets'], ['000000a2', '000000a4', '5d61ba5b'], 'fishnets under a skirt (layers)')
        self.assertIn('Kept', o['fishAnn'])
        self.assertEqual(o['thong'], ['000000a2', '000000a4', '5d61ba5b', 'b31b16de'], 'tights with a thong (pieceLayers)')
        self.assertEqual(o['thong2'], ['000000a2', '000000a4', '5d61ba5b', 'a0bb721b'], 'two pairs of briefs: one comes off')

    def test_one_piece(self):
        o = self.out
        self.assertEqual(o['dress'], ['5d61ba5b', 'a0bb721b', '000000a5'], 'a dress takes off the skirt and the top, not the underwear')
        self.assertEqual(o['bra'], ['5d61ba5b', 'a0bb721b', '000000a5', '000000a6'], 'a bra stays under a dress')
        self.assertEqual(o['tee'], ['5d61ba5b', 'a0bb721b', '000000a6', '000000a2'], 'a top takes the dress off, the bra stays')

    def test_record_pairs_and_accessories(self):
        o = self.out
        self.assertIn('000000a3', o['vest'])
        self.assertIn('000000a2', o['vest'], 'a record of the save holds both tops, so both stay')
        self.assertNotIn('000000a2', o['tee2'], 'another piece at the same slot replaces it')
        self.assertIn('000000a3', o['tee2'])
        self.assertEqual(o['glasses'], [['000000a9'], ['000000a9', '000000ab'], ['000000ab', '000000aa']], 'one colour of a model replaces another')
        self.assertEqual(sorted(o['undo']), ['000000a9', '000000ab'])
        self.assertFalse(o['again'], 'wearing what is worn is no step')

    def test_wear_styles_and_diff(self):
        o = self.out
        self.assertEqual(o['teeState'], 'cf0f312f', 'the way the save wears it')
        self.assertTrue(o['seg'], 'a toggle with the game\'s own states, in words')
        self.assertTrue(o['chipWay'], 'the chip says how it is worn')
        self.assertFalse(o['toggled'], 'a worn tile clicked again takes it off')
        self.assertIs(o['hiddenAfter'], False)
        self.assertEqual(o['oneStop'], 1, 'the strip is one Tab stop (roving tabindex)')
        self.assertTrue(o['noRawCode'], 'no raw code on screen outside the details')
        self.assertEqual(o['teeBase'], '44e21c90')
        self.assertTrue(o['three'])
        self.assertEqual(o['diff']['removed'], ['000000a1'])
        self.assertEqual(o['diff']['changed'], [{'id': '000000a2', 'from': 'cf0f312f', 'to': '44e21c90'}])
        self.assertNotIn('000000a2', o['diff']['added'])

    def test_clear_and_persist(self):
        o = self.out
        self.assertEqual(o['cleared'], ['000000a2'], 'pinned pieces stay through Clear with keepPinned')
        self.assertTrue(o['clearToast'])
        self.assertEqual(o['empty'], [])
        self.assertTrue(o['persisted'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Status(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = node(r'''
b.mount(el); await settle();
b.apply({type: 'clear'});
out.tiles = {added: b.status(AD), kit: b.status(KIT), untested: b.status(UT), own: b.status(H1), costume: b.status(C1)};
b.apply({type: 'wear', id: KIT});
await b.check();
const row = h => (h.match(/<li class="wdx-prob[\s\S]*?<\/li>/g) || []).join('\n');
out.kit = {status: b.status(KIT), allowBtn: row(html).includes('data-wdx-b="sw-allow"'), untestedBtn: row(html).includes('data-wdx-b="sw-untested"'),
  text: row(html).includes('The game hasn’t given this piece to Lucia'), panel: html.includes('Experimental options for this outfit'),
  needed: /data-wdx-b="sw-allow"[\s\S]*?Needed for:/.test(html), blocking: ev.check.at(-1).blocking, words: store.get().status.lucia};
b.apply({type: 'untested', on: true}); await b.check();
out.wrong = html.includes('The pieces that can’t be saved need “Allow pieces the game hasn’t given Lucia (this outfit only)” instead.');
b.apply({type: 'untested', on: false});
b.apply({type: 'allow', on: true}); await b.check();
out.allowed = b.status(KIT);
b.apply({type: 'wear', id: UT}); await b.check();
out.ut = {status: b.status(UT), btn: row(html).includes('data-wdx-b="sw-untested"'), allowBtnForIt: /Save Garage doesn’t know yet[\s\S]*?sw-allow/.test(row(html))};
exp = false; b.apply({type: 'hide', id: UT, hidden: true}); await b.check();
out.gated = {btn: row(html).includes('data-wdx-b="sw-untested"'), words: row(html).includes('turn on Experimental options at the top of Wardrobe and gear')};
exp = true;
out.noSlot = await b.stage();
b.apply({type: 'slot', slot: '22222222'});
out.savedNow = store.get().saved.lucia.slot;
out.refused = await b.stage();
b.apply({type: 'untested', on: true}); await b.check();
out.utOn = b.status(UT);
out.ok = await b.stage();
out.staged = staged.at(-1);
out.writes = ev.write.map(w => w.code);
b.apply({type: 'clear'}); b.apply({type: 'wear', id: AD}); await b.check(); out.added = b.status(AD);
b.apply({type: 'allow', on: false}); b.apply({type: 'wear', id: C1}); out.c1 = b.status(C1);
b.apply({type: 'wear', id: C2}); out.c12 = [b.status(C1), b.status(C2)];
bus.emit('look:wear', {look: {who: 'lucia', outfit: {who: 'lucia', slot: null, label: 'cbe62f7c', flag: 0, allowUnwritten: false, pieces: [{id: KIT, state: null}, {id: KIT}, {id: 'nothex'}]}}});
out.look = {ids: ids(), allow: store.outfit().allowUnwritten, untested: store.outfit().allowUntested, slot: store.outfit().slot};
bus.emit('viewer:pick', {id: KIT}); out.picked = [store.get().selected, ev.select.at(-1)];
out.checks = calls.filter(c => c === '/api/outfit-editor/check').length;
b.dispose();
console.log(JSON.stringify(out));''')

    def test_tiles_before_wearing(self):
        self.assertEqual(self.out['tiles'], {'added': 'added', 'kit': 'refused', 'untested': 'refused', 'own': 'safe', 'costume': 'refused'})

    def test_piece_the_game_hasnt_given_offers_the_per_outfit_switch(self):
        k = self.out['kit']
        self.assertEqual(k['status'], 'refused')
        self.assertTrue(k['allowBtn'] and k['text'] and k['panel'] and k['needed'])
        self.assertFalse(k['untestedBtn'], '#263: never the untested switch for a piece the game hasn\'t given')
        self.assertIn('unverified_garment', k['blocking'])
        self.assertEqual(k['words'], {'000000b1': 'refused'})
        self.assertTrue(self.out['wrong'], '#263: the switch turned on covers nothing and says which one is needed')
        self.assertEqual(self.out['allowed'], 'experimental')

    def test_untested_piece_offers_the_untested_switch(self):
        u = self.out['ut']
        self.assertEqual(u['status'], 'refused')
        self.assertTrue(u['btn'])
        self.assertFalse(u['allowBtnForIt'])
        self.assertEqual(self.out['gated'], {'btn': False, 'words': True}, 'without Experimental, the way to it instead of the switch')
        self.assertEqual(self.out['utOn'], 'experimental')

    def test_writing(self):
        o = self.out
        self.assertEqual(o['noSlot'], {'ok': False, 'code': 'no_slot'})
        self.assertEqual(o['savedNow'], '22222222')
        self.assertEqual({k: o['refused'][k] for k in ('ok', 'code', 'ids', 'need')}, {'ok': False, 'code': 'unknown_state', 'ids': ['000000b3'], 'need': 'untested'})
        self.assertEqual(o['refused']['names'], ['Piece 000000b3'], '1.60.0: the refusal names the pieces')
        self.assertEqual(o['ok'], {'ok': True, 'code': ''})
        who, slot, target, opts = o['staged']
        self.assertEqual((who, slot), ('lucia', '22222222'))
        self.assertEqual(target, {'kits': [['000000b1', '44e21c90'], ['000000b3', '44e21c90']], 'label': 'cbe62f7c', 'flag': 0, 'allowUnwritten': True})
        self.assertEqual(opts, {'allowUntested': True, 'acknowledgeUnverified': False})
        self.assertEqual(o['writes'], ['no_slot', 'unknown_state', ''])

    def test_other_statuses(self):
        o = self.out
        self.assertEqual(o['added'], 'added')
        self.assertEqual(o['c1'], 'refused', 'a costume piece outside its game outfit')
        self.assertEqual(o['c12'], ['safe', 'safe'], 'the whole game outfit')
        self.assertEqual(o['look'], {'ids': ['000000b1'], 'allow': False, 'untested': True, 'slot': '22222222'})
        self.assertEqual(o['picked'], ['000000b1', '000000b1'])
        self.assertGreater(o['checks'], 3)


class Words(unittest.TestCase):
    def strings(self):
        out = set()
        out |= set(re.findall(r"\b(?:L|tt|fill)\('((?:[^'\\]|\\.)+)'", SRC))
        out |= {s for s in re.findall(r"'([A-Z“][^'<>${}\n]*)'", SRC)
                if ' ' in s or s in {'Standard', 'Backwards', 'Experimental', 'Hid', 'Showed', 'Pinned', 'Unpinned', 'Cleared'}}
        out |= set(re.findall(r"'([A-Z{][^'<>$\n]*\{\d\}[^'<>$\n]*)'", SRC))
        out |= {s.strip() for s in re.findall(r'>([^<>${}`]*[A-Za-z]{2}[^<>${}`]*)<', SRC)}
        out |= set(re.findall(r'(?:title|aria-label)="([^"$]+)"', SRC))
        code = re.compile(r"[=;\\]|\?\?|\.replace|\bchip\(|\n")
        return {s for s in out if s and not code.search(s) and not s.startswith(('Arrow', 'Save Garage - Copyright'))}

    def test_every_word_has_all_languages(self):
        self.assertEqual(len(LANGS), 15)
        words = self.strings()
        self.assertGreater(len(words), 60)
        for s in sorted(words):
            for code, d in LANGS.items():
                with self.subTest(code=code, text=s[:40]):
                    self.assertTrue(d.get(s), 'missing')
                    self.assertNotIn(EM, d[s])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', s)), sorted(re.findall(r'\{\d+\}', d[s])))

    def test_page_rules(self):
        self.assertNotIn(EM, SRC + CSS)
        for sel in re.findall(r'(?m)^([^{}/@\n][^{}\n]*)\{', CSS):
            for one in sel.split(','):
                one = one.strip()
                with self.subTest(one):
                    self.assertTrue(one.startswith('.wdx') or one.startswith('[dir="rtl"] .wdx'), one)
        self.assertNotRegex(CSS, r'\b(margin|padding)-(left|right)\b|\b(left|right)\s*:', 'logical properties only')
        self.assertIn("ctx.css?.('builder.css')", SRC)

    def test_contract_names(self):
        for k in ('wear', 'remove', 'state', 'hide', 'pin', 'clear', 'load', 'slot', 'label', 'allow'):
            self.assertIn(f"'{k}'", re.search(r'export const ACTIONS = Object.freeze\(\[(.*?)\]\)', SRC).group(1))
        self.assertIn("export const STATUS = Object.freeze(['safe', 'added', 'experimental', 'refused', 'unknown']);", SRC)


if __name__ == '__main__':
    unittest.main()
