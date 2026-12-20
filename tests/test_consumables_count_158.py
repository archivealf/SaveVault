"""Consumables, exact counts (1.58.x; Discord feature thread 1580979793636237472, red.john666: users want to set how many
of each consumable a character carries, 0 included, to "remove their coke baggies"). Checked here:
  * a count raises or lowers the character's row in place (its GUID kept), adds a row holding it where there is none,
    and 0 takes the row out as the game leaves a used-up consumable: no row, its Items entry gone and the main list's
    later entries closed up, every other row, every other inventory and the stats as they were;
  * 'max' (and the old list of ids, and 'all') still fills to the most; a count equal to what it holds changes nothing,
    above the most is refused, and a row above the most can be lowered;
  * the item cap counts adds less removals; a GUID taken out is never handed out again in the same edit;
  * a row of the same item kept elsewhere (the safehouse) is never touched;
  * copying edits to another save keeps a count only where it changes something there; the change list names it;
  * on the development machine's game-written saves (skipped elsewhere): each consumable a character carries taken
    out and put back, and a lowered count, read back with no problem; no game-written save holds a row of 0;
  * the page under Node: the count box, Max, Remove and Undo, the slot a removal frees, the draft's shape (old drafts
    of [ids] read as 'max'), the edit count and the saved-edit comparison; the new text in all 14 languages."""
import json
import os
import pathlib
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import nodescript  # noqa: E402
import synth  # noqa: F401
import test_consumables as TC
import consumables as C
import copyedits
import featurelib as fl
import guns
import items
import money as M
import savedit

J = M.joaat
ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'
ADRENALINE, ZOMBIX, CIGARETTES, CIGAR, CARD = TC.ADRENALINE, TC.ZOMBIX, TC.CIGARETTES, TC.CIGAR, TC.CARD
COKE = 0x86c4f67d
H = fl.hexid
U64 = (1 << 64) - 1
GAME = pathlib.Path('/home/helm/projects/gta-6-save')
STORY_SAVE = GAME / 'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000'
COKE_SAVE = GAME / 'research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0007/SARC0007'
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


def inv(b, n):
    return fl.payload(fl.Save(b).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][n]


def data(x):
    return x if isinstance(x, list) else x.get('$data', [])


class Counts(unittest.TestCase):
    def setUp(self):
        self.b = TC.save({ZOMBIX: 2, CARD: 1, CIGARETTES: 40}, {ADRENALINE: 1, CIGAR: 3})

    def test_raise_and_lower_in_place(self):
        out, log = C.apply(self.b, {'lucia': {H(ZOMBIX): 4, H(CIGARETTES): 10}})
        old, _ = TC.main_rows(self.b, 0)
        new, _ = TC.main_rows(out, 0)
        self.assertEqual(len(new), len(old))                         # no row added or taken out
        want = {ZOMBIX: 4, CIGARETTES: 10}
        for o, n in zip(old, new):                                   # GUID, parent, item, slot kept; only the quantity
            self.assertEqual(n, o[:4] + (want[o[2]],) + o[5:] if o[2] in want else o)
        self.assertEqual([(x['label'], x['from'], x['to'], x['added'], x['removed']) for x in log],
                         [('Zombix (Lucia)', 2, 4, False, False), ('Cigarettes (Lucia)', 40, 10, False, False)])
        self.assertEqual(TC.main_rows(out, 1), TC.main_rows(self.b, 1))

    def test_zero_takes_the_row_out(self):
        out, log = C.apply(self.b, {'lucia': {H(ZOMBIX): 0}})
        old, oinv = TC.main_rows(self.b, 0)
        new, ninv = TC.main_rows(out, 0)
        gone = next(i for i, r in enumerate(old) if r[2] == ZOMBIX)
        self.assertEqual(new, old[:gone] + old[gone + 1:])            # that row out, every other row as it was
        self.assertNotIn(ZOMBIX, [r[2] for r in new])
        # Items: the row's entry gone, the main list's later entries one down, the other lists' as they were
        exp = [e if e & 0xf != 1 else ((e >> 4) - ((e >> 4) > gone)) << 4 | 1 for e in data(oinv[M.K_ITEMS]) if e != (gone << 4) | 1]
        self.assertEqual(data(ninv[M.K_ITEMS]), exp)
        self.assertEqual(ninv[M.K_PARENTS], oinv[M.K_PARENTS])
        for k in M.K_SUBLISTS:
            self.assertEqual(ninv[k], oinv[k])
        self.assertEqual(TC.main_rows(out, 1), TC.main_rows(self.b, 1))
        s0, s1 = synth.sections(self.b), synth.sections(out)
        self.assertEqual(s0[M.SEC_STAT], s1[M.SEC_STAT])              # no stat changes
        self.assertEqual(TC.state(out)['lucia']['zombix'], (0, 'add'))
        self.assertEqual(log, [{'what': 'consumables', 'label': 'Zombix (Lucia)', 'from': 2, 'to': 0, 'character': 'lucia',
                                'item': H(ZOMBIX), 'added': False, 'removed': True, 'items': [7, 6], 'experimental': False}])
        self.assertEqual(C.read(out)['characters'][0]['items'], 6)
        self.assertIsNone(C.read(out)['characters'][0]['problem'])

    def test_add_with_a_count(self):
        out, log = C.apply(self.b, {'lucia': {H(ADRENALINE): 2, H(COKE): 0}})   # Coke: has none, stays none
        rows, _ = TC.main_rows(out, 0)
        self.assertEqual(rows[-1][2:], (ADRENALINE, J('slotid_pocket'), 2, False))
        self.assertEqual([(x['label'], x['from'], x['to'], x['added']) for x in log], [('Adrenaline (Lucia)', 0, 2, True)])

    def test_everything_at_once_and_again(self):
        choice = {'lucia': {H(ZOMBIX): 0, H(CIGARETTES): 10, H(CIGAR): 1, H(ADRENALINE): 'max'},
                  'jason': {H(ADRENALINE): 0, H(CIGAR): 'max', H(COKE): 1}}
        out, log = savedit.apply(self.b, {'consumables': choice})
        st = TC.state(out)
        self.assertEqual({k: st['lucia'][k][0] for k in ('zombix', 'cigarettes', 'cigar', 'adrenaline')},
                         {'zombix': 0, 'cigarettes': 10, 'cigar': 1, 'adrenaline': 3})
        self.assertEqual({k: st['jason'][k][0] for k in ('adrenaline', 'cigar', 'coke')}, {'adrenaline': 0, 'cigar': 3, 'coke': 1})
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log],
                         [('Adrenaline (Lucia)', 0, 3), ('Zombix (Lucia)', 2, 0), ('Cigarettes (Lucia)', 40, 10), ('Macizo Cigar (Lucia)', 0, 1),
                          ('Adrenaline (Jason)', 1, 0), ('Coke Baggie (Jason)', 0, 1)])
        self.assertEqual(rows_of(out, 0, CARD), rows_of(self.b, 0, CARD))   # the card in the same pocket: untouched
        self.assertEqual(savedit.apply(out, {'consumables': choice}), (out, []))   # the same edit again: nothing
        self.assertEqual(savedit.apply(self.b, {'consumables': choice})[0], out)   # always the same bytes
        for c in C.read(out)['characters']:
            self.assertIsNone(c['problem'])

    def test_put_back_after_removing(self):
        out, _ = C.apply(self.b, {'lucia': {H(ZOMBIX): 0}})
        back, log = C.apply(out, {'lucia': {H(ZOMBIX): 2}})
        self.assertEqual(TC.state(back)['lucia']['zombix'], (2, 'raise'))
        self.assertTrue(log[0]['added'])

    def test_a_guid_taken_out_is_not_handed_out_again(self):
        b = TC.save({}, {ADRENALINE: 1, ZOMBIX: 2})                    # Jason's Zombix row: the highest GUID of the console
        rows, _ = TC.main_rows(b, 1)
        top = max(r[0] & U64 for r in rows)
        self.assertEqual(next(r[0] & U64 for r in rows if r[2] == ZOMBIX), top)
        out, _ = C.apply(b, {'jason': {H(ZOMBIX): 0, H(CIGAR): 2}})
        new, _ = TC.main_rows(out, 1)
        self.assertNotIn(ZOMBIX, [r[2] for r in new])
        self.assertGreater(next(r[0] & U64 for r in new if r[2] == CIGAR), top)     # counted on from the one taken out

    def test_the_safehouse_row_is_left(self):
        b = TC.save({ZOMBIX: 2}, {}, lucia_extra=[(ZOMBIX, J('slotid_safehouse_storage'), 4, 'sp')])
        out, _ = C.apply(b, {'lucia': {H(ZOMBIX): 0}})
        self.assertEqual(rows_of(out, 0, ZOMBIX), [r for r in rows_of(b, 0, ZOMBIX) if r[3] != J('slotid_pocket')])
        self.assertEqual(rows_of(out, 0, ZOMBIX)[0][3:5], (J('slotid_safehouse_storage'), 4))

    def test_max_and_the_old_shapes(self):
        a = C.apply(self.b, {'lucia': [H(ZOMBIX)], 'jason': 'all'})
        z = C.apply(self.b, {'lucia': {H(ZOMBIX): 'max'}, 'jason': {H(h): 'max' for h in C.ORDER}})
        self.assertEqual(a, z)
        self.assertEqual(TC.state(a[0])['lucia']['zombix'], (5, 'full'))

    def test_counts_that_change_nothing_or_are_refused(self):
        b = TC.save({ZOMBIX: 2, CIGAR: 9}, {})                         # a Macizo Cigar row above the most (an editor's)
        self.assertEqual(C.apply(b, {'lucia': {H(ZOMBIX): 2, H(CIGAR): 9, H(ADRENALINE): 0}}), (b, []))
        self.assertEqual(C.apply(b, {'lucia': {H(CIGAR): 'max'}}), (b, []))    # above the most: Max leaves it
        out, log = C.apply(b, {'lucia': {H(CIGAR): 2}})                  # but it can be lowered
        self.assertEqual((log[0]['from'], log[0]['to']), (9, 2))
        for v in (6, -1, True, '3', 2.0, None, [1]):
            self.assertEqual(code(lambda: C.apply(b, {'lucia': {H(ZOMBIX): v}})), 'bad_request', v)
        self.assertEqual(code(lambda: C.apply(b, {'lucia': {'xyz': 1}})), 'bad_request')
        self.assertEqual(code(lambda: C.apply(b, {'lucia': {H(CARD): 0}})), 'not_offered')   # not a consumable: never taken out
        self.assertEqual(code(lambda: C.apply(b, {'lucia': {H(J('commodity_molly')): 0}})), 'not_offered')
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(b, {'consumables': {'lucia': {H(ZOMBIX): 99}}})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_a_row_with_rows_under_it_is_not_taken_out(self):
        st = C._State(inv(self.b, 0), 'lucia')
        st.parents.add(st.rows[ZOMBIX]['guid'] & U64)
        self.assertEqual(code(lambda: C._plan(st, {ZOMBIX: 0})), 'consumables_layout')
        self.assertEqual(C._plan(st, {ZOMBIX: 1})[1], {st.rows[ZOMBIX]['pos']: (2, 1)})   # lowered in place: fine

    def test_the_item_cap_counts_adds_less_removals(self):
        n = C.read(self.b)['characters'][0]['items']
        with mock.patch.object(C, 'ITEM_MAX', n), mock.patch.object(C, 'ITEM_HEADROOM', 0):   # Lucia full
            self.assertEqual(code(lambda: C.apply(self.b, {'lucia': {H(ADRENALINE): 1}})), 'item_limit')
            out, log = C.apply(self.b, {'lucia': {H(ADRENALINE): 1, H(ZOMBIX): 0}})   # one out, one in
            self.assertEqual(log[0]['items'], [n, n])
            self.assertEqual(code(lambda: C.apply(self.b, {'lucia': {H(ADRENALINE): 1, H(CIGAR): 1, H(ZOMBIX): 0}})), 'item_limit')
            self.assertEqual(C.apply(self.b, {'lucia': {H(ZOMBIX): 0}})[1][0]['items'], [n, n - 1])


def rows_of(b, n, item):
    return [r for r in TC.main_rows(b, n)[0] if r[2] == item]


class CopyAndList(unittest.TestCase):
    def test_copy_keeps_a_count_where_it_changes_something(self):
        dst = TC.save({ZOMBIX: 2}, {COKE: 1})
        skipped = []
        out = copyedits._consumables(dst, {'lucia': {H(ZOMBIX): 2, H(CIGAR): 1, H(ADRENALINE): 'max'},
                                           'jason': {H(COKE): 0, H(ZOMBIX): 0}}, skipped)
        self.assertEqual(out, {'lucia': {H(ADRENALINE): 'max', H(CIGAR): 1}, 'jason': {H(COKE): 0}})
        self.assertEqual(skipped, [])
        self.assertEqual(copyedits._consumables(dst, {'lucia': [H(ZOMBIX)]}, []), {'lucia': [H(ZOMBIX)]})   # the old shape

    def test_the_change_list_names_it(self):
        import app
        _, log = C.apply(TC.save({}, {COKE: 1}), {'jason': {H(COKE): 0}})
        self.assertEqual(app.summarize(log), [{'kind': 'stat', 'label': 'Coke Baggie (Jason)', 'from': 1, 'to': 0}])


@unittest.skipUnless(STORY_SAVE.is_file() and COKE_SAVE.is_file(), "the development machine's saves are not here")
class GameSaves(unittest.TestCase):
    def test_each_one_out_and_back(self):
        for path in (STORY_SAVE, COKE_SAVE):
            b = path.read_bytes()
            r = {c['key']: c for c in C.read(b)['characters']}
            for who, n in (('lucia', 0), ('jason', 1)):
                for x in r[who]['consumables']:
                    if not x['value']:
                        continue
                    out, log = savedit.apply(b, {'consumables': {who: {x['id']: 0}}})
                    self.assertEqual([(e['from'], e['to'], e['removed']) for e in log], [(x['value'], 0, True)], (path.name, x['key']))
                    after = {c['key']: c for c in C.read(out)['characters']}
                    self.assertIsNone(after[who]['problem'])
                    self.assertEqual(after[who]['items'], r[who]['items'] - 1)
                    self.assertEqual([(y['key'], y['value']) for y in after[who]['consumables']],
                                     [(y['key'], 0 if y['id'] == x['id'] else y['value']) for y in r[who]['consumables']])
                    self.assertEqual(inv(out, 1 - n), inv(b, 1 - n))          # the other character as it was
                    item = int(x['id'], 16)
                    o_rows = [(g, p, i, s, q, e) for g, p, i, s, q, e in TC.main_rows(b, n)[0] if not (i & fl.M32 == item and s == C.POCKET)]
                    self.assertEqual(TC.main_rows(out, n)[0], o_rows)           # every other row of the main list as it was
                    back, blog = savedit.apply(out, {'consumables': {who: {x['id']: x['value']}}})
                    self.assertTrue(blog[0]['added'])
                    self.assertEqual({c['key']: [(y['key'], y['value']) for y in c['consumables']] for c in C.read(back)['characters']},
                                     {c['key']: [(y['key'], y['value']) for y in c['consumables']] for c in r.values()})

    def test_lowered_in_place(self):
        b = STORY_SAVE.read_bytes()
        out, log = savedit.apply(b, {'consumables': {'jason': {H(CIGARETTES): 7}, 'lucia': {H(CIGARETTES): 0}}})
        self.assertEqual([(e['label'], e['from'], e['to']) for e in log], [('Cigarettes (Lucia)', 20, 0), ('Cigarettes (Jason)', 40, 7)])
        self.assertEqual(len(TC.main_rows(out, 1)[0]), len(TC.main_rows(b, 1)[0]))
        self.assertEqual(TC.state(out)['jason']['cigarettes'], (7, 'raise'))

    def test_no_game_written_row_of_zero(self):
        seen = 0
        for path in [STORY_SAVE, COKE_SAVE] + sorted((GAME / 'saves').glob('SARC000[0-9]')):
            try:
                b = path.read_bytes()
                _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
            except Exception:                                              # not a decrypted save
                continue
            for who, _, n in C.CHARACTERS:
                try:
                    v = guns._view(invs[n], who)
                except fl.FeatureError:
                    continue
                qty = guns._column(invs[n][M.K_MAIN][M.K_QTY], False)
                for r in v['rows']:
                    if r['item'] in C.MOST and r['slot'] == C.POCKET:
                        seen += 1
                        self.assertGreater(qty[r['pos']], 0, (path.name, who))
        self.assertGreater(seen, 5)


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
const esc = s => String(s), T = s => s, ic = () => '', riskTag = () => '', sign = () => '', nf = {format: n => String(n)}, ERR = {};
const person = (k, n) => n, missingAmmoRows = () => 0, slotOf = () => ({file: 'f'});
const S = {keep: {}, consExp: false, drafts: {}, detail: {}};
const draftOf = f => S.drafts[f] || (S.drafts[f] = {consumables: {}});
let redraws = 0, focused = null;
const renderMain = () => { redraws++; }, renderPending = () => {}, renderCounts = () => {};
const $ = sel => ({focus: () => { focused = sel; }});
const C = {characters: [{key: 'lucia', name: 'Lucia', problem: null, itemsFree: 0, consumables: [
  {id: '86c4f67d', key: 'coke', label: 'Coke Baggie', value: 1, max: 1, state: 'full', experimental: false},
  {id: 'aaaaaaaa', key: 'zombix', label: 'Zombix', value: 2, max: 5, state: 'raise', experimental: false},
  {id: 'bbbbbbbb', key: 'adrenaline', label: 'Adrenaline', value: 0, max: 3, state: 'add', experimental: false}]}]};
S.detail.f = {consumables: C};
eval(take('  const consWho = v =>', '  // Equip item by hash') + take('  const consCount = c =>', '  // ---- guns: add the guns') + grab('mg3Problem') + `
const out = {};
const render = () => consumablesSection({file: 'f'}, {consumables: C});
out.plain = render();
const btn = (who, id) => ({dataset: {who, id}});
onCons('cons-zero', btn('lucia', '86c4f67d'));
out.afterRemove = JSON.parse(JSON.stringify(draftOf('f').consumables));
out.focusRemove = focused;
out.removed = render();
onCons('cons-max', btn('lucia', 'aaaaaaaa'));
onCons('cons-undo', btn('lucia', '86c4f67d'));
out.afterUndo = JSON.parse(JSON.stringify(draftOf('f').consumables));
out.full = render();
const box = (id, value) => ({dataset: {who: 'lucia', id}, value: String(value), attrs: {}, setAttribute(k, v) { this.attrs[k] = v; },
  removeAttribute(k) { delete this.attrs[k]; }, closest: () => null});
let el = box('aaaaaaaa', 3); onConsCount(el, false); out.typed = JSON.parse(JSON.stringify(draftOf('f').consumables));
el = box('aaaaaaaa', 9); onConsCount(el, false); out.tooMany = [el.attrs['aria-invalid'], JSON.parse(JSON.stringify(draftOf('f').consumables))];
onConsCount(el, true); out.backOnCommit = el.value;
el = box('aaaaaaaa', 2); onConsCount(el, true); out.sameAsSave = JSON.parse(JSON.stringify(draftOf('f').consumables));
el = box('bbbbbbbb', 2); onConsCount(el, false); out.noRoom = [el.attrs['aria-invalid'], JSON.parse(JSON.stringify(draftOf('f').consumables))];
el = box('86c4f67d', 0); onConsCount(el, true, true); out.enter = [JSON.parse(JSON.stringify(draftOf('f').consumables)), focused];
el = box('bbbbbbbb', 2); onConsCount(el, false); out.roomFreed = JSON.parse(JSON.stringify(draftOf('f').consumables));
onCons('cons-none', btn());
draftOf('f').consumables = {lucia: {'86c4f67d': 0}};
onCons('cons-all', btn());
out.fillAll = JSON.parse(JSON.stringify(draftOf('f').consumables));
out.shapes = [consWho(['aaaaaaaa']), consWho({aaaaaaaa: 3, bbbbbbbb: 'max', cccccccc: -1, dddddddd: 'x'}), ccCount({lucia: ['a', 'b'], jason: {c: 0}}),
  ccEdit({lucia: [], jason: ['aaaaaaaa']})];
console.log(JSON.stringify(out));
`);
"""

DRAFT = r"""
const app = require('fs').readFileSync(process.argv[1], 'utf8');
const start = app.indexOf('  const draftOf = file =>'), end = app.indexOf('\n', app.indexOf('  const dirty = s =>'));
const wdKey = (who, id, gun) => `${who}|${id}|${gun || ''}`, wdCount = i => Object.keys(i || {}).length, rmCount = r => Object.keys(r || {}).length;
const shCount = () => 0, shEdit = () => ({}), gaCount = () => 0, gaEdit = () => ({}), gaSig = () => '', fiCount = f => (Array.isArray(f) ? f.length : 0);
const gtCount = f => (Array.isArray(f) ? f.length : 0);   // give tools early (#499): same shape the app uses
const consCount = c => Object.values(c || {}).reduce((n, v) => n + (Array.isArray(v) ? v.length : 0), 0);
const rcCount = () => 0, rcEdit = () => ({}), ggCount = () => 0, ggEdit = () => ({}), ggKey = () => '', ggRmKey = () => '';
const ttCount = () => 0, ttKey = () => '', bbCount = () => 0, bbEdit = () => ({}), nlCount = () => 0, nlEdit = () => ({});
const clCount = () => 0, clEdit = () => ({}), mcCount = () => 0, mcEdit = () => ({}), mcKey = () => '';
const ndCount = () => 0, ndEdit = () => ({});   // clothes worn over an NPC look (1.60.0, npcdress.py), not staged here
const scCount = c => (Array.isArray(c?.bankRows) ? c.bankRows.length : 0);
const S = {drafts: {}, comp: {}};
eval(app.slice(start, end) + `
const d = draftOf('F');
d.consumables = {lucia: {'86c4f67d': 0, aaaaaaaa: 'max'}, jason: {}};
const s = {file: 'F', applied: {consumables: {lucia: ['aaaaaaaa']}}};
const out = {count: editCount(d, 'F'), sent: draftList(d).consumables, dirty: dirty(s)};
s.applied = draftList(d);
out.clean = dirty(s);
d.consumables = {lucia: {aaaaaaaa: 'max'}};
out.oldShapeSame = dirty({file: 'F', applied: {consumables: {lucia: ['aaaaaaaa']}}});
console.log(JSON.stringify(out));
`);
"""


def run(script):
    r = nodescript.run(['node', '-e', script, str(UI)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(NODE)

    def test_each_item_has_a_count_and_remove(self):
        html = self.out['plain']
        for id_, value, most in (('86c4f67d', 1, 1), ('aaaaaaaa', 2, 5), ('bbbbbbbb', 0, 3)):
            self.assertIn(f'id="cons-lucia-{id_}-q" inputmode="numeric" min="0" max="{most}" step="1" value="{value}" data-cons-q', html)
            self.assertIn(f'aria-labelledby="cons-lucia-{id_}-ql cons-lucia-{id_}-n cons-who-lucia"', html)
        self.assertIn('id="cons-lucia-86c4f67d-r" data-act="cons-zero"', html)       # Remove where it carries some
        self.assertIn('id="cons-lucia-aaaaaaaa-r" data-act="cons-zero"', html)
        self.assertNotIn('cons-lucia-bbbbbbbb-r', html)                              # none carried: nothing to remove
        self.assertIn('<span class="cons-done">Maxed out</span>', html)               # the Coke Baggie at its most
        self.assertIn('data-act="cons-all"', html)                                    # Fill all kept
        # Lucia has no free slot: the Adrenaline she has none of can't be added (count box and Max off), and says why
        self.assertIn('id="cons-lucia-bbbbbbbb-q" inputmode="numeric" min="0" max="3" step="1" value="0" data-cons-q data-who="lucia" data-id="bbbbbbbb" aria-labelledby="cons-lucia-bbbbbbbb-ql cons-lucia-bbbbbbbb-n cons-who-lucia" disabled', html)
        self.assertIn('data-problem="cons-room"', html)
        self.assertIn('Or set an exact count for each one. Remove takes an item out of the character’s pockets.', html)

    def test_remove_then_undo(self):
        self.assertEqual(self.out['afterRemove'], {'lucia': {'86c4f67d': 0}})
        self.assertEqual(self.out['focusRemove'], '#cons-lucia-86c4f67d-r:not(:disabled)')
        html = self.out['removed']
        self.assertIn('<li class="on gone">', html)
        self.assertIn('<span class="n">0 of 1</span><span class="was">was 1</span>', html)
        self.assertIn('id="cons-lucia-86c4f67d-u" data-act="cons-undo"', html)
        self.assertNotIn('data-problem="cons-room"', html)                            # the slot it frees: Adrenaline can come in
        self.assertNotIn('data-id="bbbbbbbb" aria-labelledby="cons-lucia-bbbbbbbb-ql cons-lucia-bbbbbbbb-n cons-who-lucia" disabled', html)
        self.assertEqual(self.out['afterUndo'], {'lucia': {'aaaaaaaa': 'max'}})
        self.assertIn('<span class="n">5 of 5</span><span class="was">was 2</span>', self.out['full'])

    def test_typed_counts(self):
        self.assertEqual(self.out['typed'], {'lucia': {'aaaaaaaa': 3}})
        self.assertEqual(self.out['tooMany'], ['true', {'lucia': {'aaaaaaaa': 3}}])   # past the most: marked, the draft kept
        self.assertEqual(self.out['backOnCommit'], '3')
        self.assertEqual(self.out['sameAsSave'], {})                                 # what the save holds: no change
        self.assertEqual(self.out['noRoom'], ['true', {}])                           # no free slot for a new row
        self.assertEqual(self.out['enter'], [{'lucia': {'86c4f67d': 0}}, '#cons-lucia-86c4f67d-q'])
        self.assertEqual(self.out['roomFreed'], {'lucia': {'86c4f67d': 0, 'bbbbbbbb': 2}})

    def test_fill_all_keeps_a_count_set_by_hand(self):
        self.assertEqual(self.out['fillAll'], {'lucia': {'86c4f67d': 0, 'aaaaaaaa': 'max', 'bbbbbbbb': 'max'}})

    def test_draft_shapes(self):
        self.assertEqual(self.out['shapes'], [{'aaaaaaaa': 'max'}, {'aaaaaaaa': 3, 'bbbbbbbb': 'max'}, 3, {'jason': {'aaaaaaaa': 'max'}}])

    def test_draft_sent_counted_and_compared(self):
        out = run(DRAFT)
        self.assertEqual(out, {'count': 2, 'sent': {'lucia': {'86c4f67d': 0, 'aaaaaaaa': 'max'}}, 'dirty': True, 'clean': False,
                               'oldShapeSame': False})


class Wiring(unittest.TestCase):
    def test_handlers(self):
        js = UI.read_text(encoding='utf-8')
        self.assertIn("if (el.dataset?.consQ !== undefined) { onConsCount(el, false); return; }", js)
        self.assertIn("if (el.dataset.consQ !== undefined) { onConsCount(el, true); return; }", js)
        self.assertIn("if (e.key === 'Enter' && e.target.dataset?.consQ !== undefined) { e.preventDefault(); onConsCount(e.target, true, true); return; }", js)
        self.assertIn("for (const [who, v] of Object.entries(a.consumables || {})) { const m = consWho(v);", js)   # a saved edit seeds the draft
        self.assertIn("...(ccCount(d.consumables) ? {consumables: ccEdit(d.consumables)} : {}),", js)
        self.assertIn("stable(ccEdit(e?.consumables))", js)

    def test_text_in_every_language(self):
        keys = ['Or set an exact count for each one.', 'Remove takes an item out of the character’s pockets.',
                'Or set an exact count for each one. Remove takes an item out of the character’s pockets.',
                'A count can be anything from none up to the most.',
                'Remove sets it to none: the item is taken out of the character’s pockets, the way the game leaves it once the last one is used, and its inventory slot is free again.',
                'Nothing else in the inventory changes.', 'Lowering a count or removing an item hasn’t been tested on a PS5 yet.']
        js = UI.read_text(encoding='utf-8')
        whole = ' '.join(keys[3:])
        self.assertIn(whole, js)
        keys.append(whole)
        files = {c: json.loads((ROOT / 'ui' / 'i18n' / (c + '.json')).read_text(encoding='utf-8')) for c in LANGS}
        self.assertEqual(len(list((ROOT / 'ui' / 'i18n').glob('*.json'))), 15)
        for c, d in files.items():
            for k in keys + ['How many', 'Remove', 'Max', 'Undo', 'Maxed out']:
                self.assertTrue(d.get(k) and (d[k] != k or k == 'Max'), (c, k))
                self.assertNotIn('\u2014', d[k], (c, k))
        base = set(files['de'])                                       # merge_i18n3.py's parity: the same keys everywhere
        for c, d in files.items():                                    # (zh-CN has three Windows network keys of its own)
            self.assertFalse(base - set(d), c)
            self.assertLessEqual(len(set(d) - base), 3 if c == 'zh-CN' else 0, c)

    def test_no_em_dash(self):
        for p in (ROOT / 'engine' / 'consumables.py', pathlib.Path(__file__)):
            self.assertNotIn('\u2014', p.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
