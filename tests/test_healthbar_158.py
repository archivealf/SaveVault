# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""healthbar-158 (red.john666 on Discord, Xbox, 1.57.0): "Health bar for Lucia disappeared from the World tab: I can only
modify her stamina, melee and focus, whereas for Jason I can also modify his health."

growth.py offered a capacity only when all four copies (attribute slots 0-3 and 30-33, the stats points and rank) were
whole numbers from 0 to 100, and left any other out of read() without a word. One of the 110 distinct saves checked holds
Lucia's health at 110 and 110 in the attributes and 100 and 100 in the stats. Now such a capacity is read with outOfStep,
its copies and canLineUp; the World tab shows it with its copies and Line them up (all four to a value picked from 0 to
100). Synthetic saves only: all copies agree, one out of step in range, out of range, a stats row missing."""
import json
import pathlib
import re
import shutil
import struct
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import featurelib as fl                                                            # noqa: E402
import growth                                                                      # noqa: E402
import nodescript                                                                  # noqa: E402

UI = ROOT / 'ui' / 'app.js'
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')
OWNERS = {'lucia': 1, 'jason': 2}


def save(attrs=None, stats=None, drop=()):
    """Both characters with every capacity at 50 in all four copies. attrs: {(who, slot): value}; stats:
    {(who, 'points' | 'rank', capacity): value}; drop: (who, base, capacity) rows left out of the stats."""
    attrs, stats = attrs or {}, stats or {}
    players = []
    for who in ('lucia', 'jason'):
        a = [50] * 37
        for (w, slot), v in attrs.items():
            if w == who:
                a[slot] = v
        players.append({'$0xacec22be': {'$data': '0x%08x' % fl.h(who)}, '$0x749dbb9e': {'$content': 'int_array', '$data': a}})
    character = {'$0x7a47cb05': {'$0x22a87829': {'$0xdad204f6': players}}}
    quals = [0] + [fl.h(q) for q in growth.CAPACITY]
    base, qual, owner, values = [], [], [], []
    for who, o in OWNERS.items():
        for qi, q in enumerate(growth.CAPACITY, 1):
            for bi, b in enumerate(('points', 'rank')):
                if (who, b, q) in drop:
                    continue
                base.append(bi); qual.append(qi); owner.append(o)
                values.append(stats.get((who, b, q), 50))
    st = {'$0x7a47cb05': {'$0x0635cbd9': {
        '$0x085ee24c': {'$0x92f37a48': base, '$0x4d20ff5b': qual, '$0x46be9d78': owner, '$0x450ce2f0': values},
        '$0x50983a95': [fl.h('points'), fl.h('rank')], '$0x592f1d24': quals,
        '$0xe93457ea': [0, fl.h('charlucia'), fl.h('charjason')]}}}
    sections = [(growth.SEC, json.dumps(character, separators=(',', ':')).encode()),
                (fl.STATS, json.dumps(st, separators=(',', ':')).encode())]
    head = bytearray(b'JSAV' + struct.pack('<III', 3, len(sections), 0) + b'\0' * (20 * len(sections)))
    entries = []
    for h, text in sections:
        entries.append([h, 1, 0, len(head), len(text)])
        head += text
    out = bytearray(head)
    for i, e in enumerate(entries):
        struct.pack_into('<IIIII', out, 16 + 20 * i, *e)
    return bytes(out)


# the save in the corpus: Lucia's health 110 and 110 in the attributes, 100 and 100 in the stats
LUCIA_110 = dict(attrs={('lucia', 0): 110, ('lucia', 30): 110},
                 stats={('lucia', 'points', 'healthmax'): 100, ('lucia', 'rank', 'healthmax'): 100})


def caps(b, who):
    r = growth.read(b)
    assert r['problem'] is None, r['problem']
    return next(c for c in r['characters'] if c['key'] == who)['capacities']


def four(b, who, q):
    _, chars, st = growth._inspect(b)
    c = chars[who]['capacities'][q]
    return [c['value'], c['mirror'], st.value('points', q, growth.OWNER[who]), st.value('rank', q, growth.OWNER[who])]


class Engine(unittest.TestCase):
    def test_all_agree(self):
        c = caps(save(), 'lucia')
        self.assertEqual(set(c), set(growth.CAPACITY))
        for x in c.values():
            self.assertEqual((x['value'], x['consistent']), (50, True))
            self.assertNotIn('outOfStep', x)

    def test_one_out_of_step_in_range_is_a_plain_bar(self):
        b = save(stats={('jason', 'points', 'healthmax'): 95, ('jason', 'rank', 'healthmax'): 95})   # Jason's 65 vs 95 kind
        x = caps(b, 'jason')['healthmax']
        self.assertEqual((x['value'], x['consistent']), (50, False))
        self.assertNotIn('outOfStep', x)
        out, log = growth.apply(b, {'jason': {'healthmax': 50}})                    # its own value still repairs it
        self.assertEqual(four(out, 'jason', 'healthmax'), [50] * 4)
        self.assertEqual(len(log), 1)

    def test_out_of_range_is_shown_with_its_copies(self):
        b = save(**LUCIA_110)
        c = caps(b, 'lucia')
        self.assertEqual(set(c), set(growth.CAPACITY))                             # up to 1.57.0 healthmax was missing
        x = c['healthmax']
        self.assertEqual(x, {'value': 110, 'label': 'Health capacity', 'max': 100, 'consistent': False,
                             'outOfStep': True, 'copies': [110, 110, 100, 100], 'canLineUp': True})
        self.assertTrue(all('outOfStep' not in c[q] for q in ('staminamax', 'meleestaminamax', 'specialabilitymax')))
        self.assertNotIn('outOfStep', caps(b, 'jason')['healthmax'])
        json.dumps(growth.read(b))

    def test_every_capacity_of_both_characters(self):
        # the reporter's other save lacked Stamina instead of Health: any of the four, for Lucia or Jason, is shown
        for who in OWNERS:
            for q, slot in growth.CAPACITY.items():
                for kind, b in (('above', save(attrs={(who, slot): 110, (who, slot + 30): 110},
                                               stats={(who, 'points', q): 100, (who, 'rank', q): 100})),
                                ('stats above', save(stats={(who, 'rank', q): 130})),
                                ('missing row', save(drop=[(who, 'points', q)]))):
                    for w in OWNERS:
                        c = caps(b, w)
                        self.assertEqual(set(c), set(growth.CAPACITY), (who, q, kind, w))     # never 3 of 4
                        odd = [k for k, x in c.items() if x.get('outOfStep')]
                        self.assertEqual(odd, [q] if w == who else [], (who, q, kind, w))
                    x = caps(b, who)[q]
                    self.assertEqual(x['canLineUp'], kind != 'missing row', (who, q, kind))
                    if x['canLineUp']:
                        out, _ = growth.apply(b, {who: {q: 100}})
                        self.assertEqual(four(out, who, q), [100] * 4, (who, q, kind))
                        self.assertTrue(all('outOfStep' not in y for y in caps(out, who).values()))
                    else:
                        with self.assertRaises(fl.FeatureError):
                            growth.apply(b, {who: {q: 100}})

    def test_line_up_writes_all_four(self):
        b = save(**LUCIA_110)
        for v in (100, 70, 0):
            out, log = growth.apply(b, {'lucia': {'healthmax': v}})
            self.assertEqual(four(out, 'lucia', 'healthmax'), [v] * 4)
            self.assertEqual(log, [{'what': 'world', 'label': 'Health capacity (Lucia)', 'from': 110, 'to': v}])
            x = caps(out, 'lucia')['healthmax']
            self.assertTrue(x['consistent'])
            self.assertNotIn('outOfStep', x)
            self.assertEqual(growth.apply(out, {'lucia': {'healthmax': v}}), (out, []))   # nothing left to do
            for q in ('staminamax', 'meleestaminamax', 'specialabilitymax'):          # the others are left alone
                self.assertEqual(four(out, 'lucia', q), [50] * 4)
            self.assertEqual(four(out, 'jason', 'healthmax'), [50] * 4)

    def test_only_the_attribute_slots_change(self):
        b = save(**LUCIA_110)
        out, _ = growth.apply(b, {'lucia': {'healthmax': 100}})
        before = json.loads(fl.Save(b).text(growth.SEC))[fl.CODE][fl.key(growth.SEC)]['$0xdad204f6']
        after = json.loads(fl.Save(out).text(growth.SEC))[fl.CODE][fl.key(growth.SEC)]['$0xdad204f6']
        diff = [(i, x, y) for i, (x, y) in enumerate(zip(before[0]['$0x749dbb9e']['$data'], after[0]['$0x749dbb9e']['$data'])) if x != y]
        self.assertEqual(diff, [(0, 110, 100), (30, 110, 100)])
        self.assertEqual(before[1], after[1])

    def test_one_copy_out_of_range_and_below_zero(self):
        b = save(attrs={('lucia', 30): 120})                                        # only the mirror
        x = caps(b, 'lucia')['healthmax']
        self.assertEqual((x['value'], x['copies'], x['canLineUp']), (50, [50, 120, 50, 50], True))
        out, _ = growth.apply(b, {'lucia': {'healthmax': 50}})                       # the first copy's value: the mirror too
        self.assertEqual(four(out, 'lucia', 'healthmax'), [50] * 4)
        b = save(stats={('jason', 'rank', 'staminamax'): -5})
        x = caps(b, 'jason')['staminamax']
        self.assertEqual((x['copies'], x['outOfStep'], x['canLineUp']), ([50, 50, 50, -5], True, True))
        out, _ = growth.apply(b, {'jason': {'staminamax': 100}})
        self.assertEqual(four(out, 'jason', 'staminamax'), [100] * 4)

    def test_a_missing_stats_row_is_shown_and_left_alone(self):
        b = save(drop=[('lucia', 'rank', 'healthmax')])
        x = caps(b, 'lucia')['healthmax']
        self.assertEqual((x['copies'], x['outOfStep'], x['canLineUp']), ([50, 50, 50, None], True, False))
        with self.assertRaises(fl.FeatureError) as e:
            growth.apply(b, {'lucia': {'healthmax': 100}})
        self.assertEqual(str(e.exception), 'growth_layout')
        out, _ = growth.apply(b, {'lucia': {'staminamax': 100}})                     # the other bars still edit
        self.assertEqual(four(out, 'lucia', 'staminamax'), [100] * 4)

    def test_a_value_outside_the_range_is_refused(self):
        b = save(**LUCIA_110)
        for v in (110, 101, -1, 99.5, True):
            with self.assertRaises(fl.FeatureError) as e:
                growth.apply(b, {'lucia': {'healthmax': v}})
            self.assertEqual(str(e.exception), 'out_of_range')

    def test_every_capacity_edit_writes_all_four_copies(self):
        # no Save Garage version wrote only some copies: each write sets both attribute copies and both stats rows
        for start in ([40, 40, 40, 40], [40, 70, 40, 40], [40, 40, 95, 95], [100, 100, 40, 100]):
            b = save(attrs={('jason', 1): start[0], ('jason', 31): start[1]},
                     stats={('jason', 'points', 'staminamax'): start[2], ('jason', 'rank', 'staminamax'): start[3]})
            for v in (start[0], 100, 0):
                out, _ = growth.apply(b, {'jason': {'staminamax': v}})
                self.assertEqual(four(out, 'jason', 'staminamax'), [v] * 4, (start, v))


NODE = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const js = fs.readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); return js.slice(i, js.indexOf(b, i)); };
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const nf = new Intl.NumberFormat('en'), ERR = {save_growth_layout: 'layout'};
const riskTag = r => `<span class="risk ${r}"></span>`;
const worldField = (name, risk, help, ctl, line = '') => `<field risk="${risk}">${help}|${ctl}|${line}</field>`;
const worldCell = o => `<cell what="${o.what}" value="${o.value}">`;
const barPct = (v, max) => String(v / max * 100);
eval(take('  const CAPACITIES =', '  const CAPACITY_REVIEW').replace(/^  const /gm, 'var '));
eval(take('  function capacityField(', '  function characterGroup('));
const bar = v => ({value: v, label: 'x', max: 100, consistent: true});
const G = (h, more = {}) => ({max: 100, problem: null, characters: [{key: 'lucia', name: 'Lucia', capacities: {
  healthmax: h, staminamax: bar(100), meleestaminamax: bar(100), specialabilitymax: bar(100), ...more}}]});
const OUT = {value: 110, label: 'Health capacity', max: 100, consistent: false, outOfStep: true, copies: [110, 110, 100, 100], canLineUp: true};
const out = {};

// all agree: four cells, no line-up
let h = capacityField(G(bar(80)), 'lucia', {});
assert.equal((h.match(/<cell /g) || []).length, 4);
assert.ok(!h.includes('caps-step') && !h.includes('disabled'));

// out of step: three cells, the health bar on its own with its copies and Line them up
h = capacityField(G(OUT), 'lucia', {});
assert.equal((h.match(/<cell /g) || []).length, 3);
assert.ok(!h.includes('what="healthmax"'));
assert.ok(h.includes('data-cap-step="healthmax"') && h.includes('<strong>Health bar</strong>') && h.includes('risk experimental'));
assert.ok(h.includes('The save holds different values for this: 110 and 110 in the character’s attributes, 100 and 100 in the stats.'));
assert.ok(h.includes('Save Garage edits a bar from 0 to 100, so it can’t edit this one as it is. Save Garage can line them up: all four are set to the value you pick.'));
assert.ok(h.includes('A value below 110 makes the longer copies shorter.'));
assert.ok(h.includes('<label for="w-healthmax-lucia">Line them up at</label> <input id="w-healthmax-lucia" type="number" min="0" max="100" step="1" value="100">'));
assert.ok(h.includes('data-act="world-fill" data-what="capLine" data-q="healthmax" data-who="lucia">Line them up</button>'));
assert.ok(/data-what="capacities" data-who="lucia" disabled>Max all/.test(h));          // the rest at 100: Max all leaves it out
out.texts = [...h.matchAll(/<p class="note">([^<]*)<\/p>/g)].map(m => m[1]);

// any of the four bars, for either character: that one on its own, the other three as cells
for (const k of CAPACITIES) for (const who of ['lucia', 'jason']) {
  const all = Object.fromEntries(CAPACITIES.map(q => [q, q === k ? OUT : bar(60)]));
  const g = {max: 100, problem: null, characters: [{key: who, name: who, capacities: all}]};
  const t = capacityField(g, who, {});
  assert.equal((t.match(/<cell /g) || []).length, 3, k);
  assert.ok(!t.includes(`what="${k}"`) && t.includes(`data-cap-step="${k}"`) && t.includes(`<strong>${CAPACITY_LABEL[k]}</strong>`), k);
  assert.ok(t.includes(`data-q="${k}" data-who="${who}">Line them up</button>`), k);
  assert.ok(!/data-what="capacities" data-who="[a-z]+" disabled>Max all/.test(t), k);   // the other three at 60
}

// picked: what will happen and Undo
h = capacityField(G(OUT), 'lucia', {healthmax: 70});
assert.ok(h.includes('Will be lined up at 70. Save edits to apply it.'));
assert.ok(h.includes('data-act="world-undo" data-what="capLine" data-q="healthmax" data-who="lucia">Undo</button>'));
assert.ok(!h.includes('Line them up</button>'));
out.texts.push('Will be lined up at 70. Save edits to apply it.');

// in range but below: no "shorter" line; a stats row missing: said, and nothing to press
h = capacityField(G({...OUT, value: 50, copies: [50, 50, 50, -5]}), 'lucia', {});
assert.ok(!h.includes('makes the longer copies shorter') && h.includes('Line them up</button>'));
h = capacityField(G({...OUT, value: 50, copies: [50, 50, 50, null], canLineUp: false}), 'lucia', {});
assert.ok(h.includes('The save holds different values for this: 50 and 50 in the character’s attributes, and the stats don’t hold it the way Save Garage expects.'));
assert.ok(h.includes('Save Garage can’t line them up in this save, so it is left as it is.'));
assert.ok(!h.includes('data-what="capLine"') && !h.includes('Line them up at'));
out.texts.push(...[...h.matchAll(/<p class="note">([^<]*)<\/p>/g)].map(m => m[1]));
// a stats copy that isn't a whole number is said the same way
h = capacityField(G({...OUT, value: 50, copies: [50, 50, 50.5, 50], canLineUp: false}), 'lucia', {});
assert.ok(h.includes('the stats don’t hold it the way Save Garage expects'));

// the Line them up click (the page's handler branch): the picked value, nothing for an empty or wrong box, Undo
const body = take("      } else if (what === 'capLine') {", "      } else if (who) {").replace("} else if (what === 'capLine') {", '');
const capLine = new Function('a', 'b', 'w', 'd', 'who', 'what', 'CAPACITIES', body);
const W = {growth: G(OUT)}, D = {growth: {lucia: {staminamax: 90}}};
const input = {value: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, focus() {}};
const btn = {dataset: {q: 'healthmax'}, closest: () => ({querySelector: () => input})};
for (const bad of ['', '  ', '101', '-1', '50.5', 'x']) {
  input.value = bad; input.attrs = {};
  capLine('world-fill', btn, W, D, 'lucia', 'capLine', CAPACITIES);
  assert.deepEqual(D.growth, {lucia: {staminamax: 90}}, bad);
  assert.equal(input.attrs['aria-invalid'], 'true');
}
input.value = '100';
capLine('world-fill', btn, W, D, 'lucia', 'capLine', CAPACITIES);
assert.deepEqual(D.growth, {lucia: {staminamax: 90, healthmax: 100}});
input.value = '0';
capLine('world-fill', btn, W, D, 'lucia', 'capLine', CAPACITIES);
assert.equal(D.growth.lucia.healthmax, 0);
capLine('world-undo', btn, W, D, 'lucia', 'capLine', CAPACITIES);
assert.deepEqual(D.growth, {lucia: {staminamax: 90}});
input.value = '80';                                                       // a bar that isn't out of step: its pick is left
capLine('world-fill', {...btn, dataset: {q: 'staminamax'}}, W, D, 'lucia', 'capLine', CAPACITIES);
capLine('world-undo', {...btn, dataset: {q: 'staminamax'}}, W, D, 'lucia', 'capLine', CAPACITIES);
assert.deepEqual(D.growth, {lucia: {staminamax: 90}});
const W2 = {growth: G({...OUT, canLineUp: false})}, D2 = {};             // can't line up: nothing is picked
input.value = '100';
capLine('world-fill', btn, W2, D2, 'lucia', 'capLine', CAPACITIES);
assert.deepEqual(D2, {});
console.log(JSON.stringify(out));
"""


def template(text):
    """i18n.js's key for a text: each number becomes {0}, {1}, ..."""
    k = iter(range(99))
    return re.sub(r'(?<![A-Za-z0-9.])[-+]?\$?\d(?:[\d,]*\d)?(?:\.\d+)?%?(?![A-Za-z0-9])', lambda m: '{%d}' % next(k), text)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr[-3000:]
        cls.texts = json.loads(r.stdout.strip().splitlines()[-1])['texts']

    def test_rendered_texts_in_every_language(self):
        self.assertEqual(len(self.texts), 6)
        keys = {template(t.replace('&amp;', '&')) for t in self.texts} | {'Line them up at', 'Line them up'}
        for t in keys:
            self.assertNotIn('—', t)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (lang, k[:50]))
                self.assertNotIn('—', d[k], (lang, k[:40]))
                self.assertNotIn('–', d[k], (lang, k[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[k])), sorted(re.findall(r'\{\d\}', k)), (lang, k[:40]))

    def test_wiring(self):
        js = UI.read_text('utf-8')
        # Max all and Max everything leave a bar out of step out, and keep a line-up already picked
        self.assertEqual(js.count("if (x && !x.outOfStep && (x.value !== x.max || x.consistent === false)) ch[q] = x.max;"), 2)
        self.assertEqual(js.count("if (c?.capacities?.[q]?.outOfStep && all[who][q] != null) ch[q] = all[who][q];   // a line-up stays"), 2)
        self.assertIn("} else if (what === 'capLine') {", js)
        # an empty or out-of-range pick writes nothing (an empty box isn't 0)
        self.assertIn("raw = (inp?.value || '').trim(), v = raw ? Number(raw) : NaN;", js)
        self.assertIn("if (a === 'world-fill' && !(Number.isInteger(v) && v >= 0 && v <= w.growth.max)) { inp?.setAttribute('aria-invalid', 'true'); inp?.focus(); return; }", js)
        self.assertIn('.caps-step {', (ROOT / 'ui' / 'styles.css').read_text('utf-8'))

    def test_thirteen_languages(self):
        self.assertEqual(sorted(p.stem for p in (ROOT / 'ui' / 'i18n').glob('*.json')), sorted(LANGS))


if __name__ == '__main__':
    unittest.main()
