# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Body sliders in 1.59.1 (GitHub #332, from expcodes' fork; charlooks.py BODY SLIDERS, experimental): on top of
test_bodysliders_158 (the table, the pick's checks, what a pick does to a record's kits):
- the engine writes a slider pick into every look record, read() reports it, the same edit again changes nothing,
  nothing else in the save moves, and taking the sliders out with the kept copy's size gives the file back byte for
  byte (on the small synthetic save, and on game-written saves when they are on this machine);
- a request is checked strictly (the pick, the size, what may go with what) and the Experimental gate holds;
- the page's body code reader takes a real code only (length, prefix, known kits, one per control) and never throws;
- the page shows the sliders in their own Body sliders section (1.62.0; Character looks and NPC swap link there,
  test_bodysliders_162), behind the Experimental gate, says "Experimental" and
  "Tested on PS5" (1.60.0: confirmed by players, test_bodysliders_tested_160),
  names no fork, stages a pick and a take-out with the kept size, and every new string is in all 14 languages."""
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
import featurelib as fl
import player as P
import savedit
import test_charlooks_157 as CL
import nodescript  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
BY = {s['name']: s for s in L.SLIDERS}


def kit(name, amount):
    return next(k for a, k in BY[name]['opts'] if abs(a - amount) < 1e-6)


def pick(**amounts):
    """{layer: kit} from name=amount, names with '_' for ': ' and spaces (Chest_volume=1.0)."""
    out = {}
    for n, a in amounts.items():
        name = n.replace('__', ' ').replace('_', ': ', 1)
        out[BY[name]['id']] = kit(name, a) if a is not None else ''
    return out


def out_of(p):
    return {k: '' for k in p}


def others_same(test, b, out):
    s0, s1 = fl.Save(b), fl.Save(out)
    test.assertEqual(len(s0.secs), len(s1.secs))
    for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
        if i != s0.index(P.LOOKS):
            test.assertEqual(x, y, i)


class Write(unittest.TestCase):
    def test_write_read(self):
        b = CL.save()
        p = pick(Chest_volume=1.0, Weight_butt=-0.5, Muscle_biceps=0.6)
        for who in L.WHO:
            out, log = CL.go(b, who, shape=p)
            self.assertNotEqual(out, b)
            others_same(self, b, out)
            c = L.read(out)['characters'][who]
            self.assertEqual(c['shape'], p)
            self.assertEqual(c['now'], 'own')                                  # sliders alone are not a look
            for slot in [int(r, 16) for r in log[0]['records']]:              # every look record holds them
                ks = [k for k, _ in CL.kits(out, who, slot)]
                for k in p.values():
                    self.assertEqual(ks.count(k), 1, (who, slot, k))
            self.assertEqual(log[0]['look'], 'sliders')
            self.assertEqual(log[0]['sliders'], 3)
            self.assertTrue(log[0]['experimental'])
            self.assertEqual(CL.go(out, who, shape=p), (out, []))              # the same edit again: nothing
            other = 'jason' if who == 'lucia' else 'lucia'
            self.assertEqual(CL.kits(out, other, CL.LOOK), CL.kits(b, other, CL.LOOK))   # the other character: never
            self.assertEqual(CL.kits(out, 'lucia', CL.OUTFIT), CL.kits(b, 'lucia', CL.OUTFIT))   # a saved outfit: never

    def test_move_one(self):
        b = CL.save()
        out, _ = CL.go(b, shape=pick(Chest_volume=1.0, Weight_butt=0.8))
        out2, _ = CL.go(out, shape=pick(Weight_butt=0.4))
        c = L.read(out2)['characters']['lucia']['shape']
        self.assertEqual(c, {**pick(Chest_volume=1.0), **pick(Weight_butt=0.4)})

    def test_take_out_byte_exact(self):
        """Sliders in, then out with the kept copy's size: the original file, byte for byte. Without the size the
        content is the same and only the zero padding at the end is longer, as any edit."""
        b = CL.save()
        own = L.read(b)['characters']['lucia']['own']
        p = pick(Chest_volume=1.0, Weight_butt=-0.5, Muscle_biceps=0.6, Hip_height=0.4)
        out, _ = CL.go(b, shape=p)
        self.assertGreater(len(out), len(b))
        back, log = CL.go(out, shape=out_of(p), size=own['size'])
        self.assertEqual(back, b)
        self.assertEqual(log[0]['look'], 'sliders')
        loose, _ = CL.go(out, shape=out_of(p))
        self.assertEqual(loose[:len(b)], b)
        self.assertFalse(loose[len(b):].strip(b'\0'))
        self.assertEqual(L.read(back)['characters']['lucia']['shape'], {})

    def test_restore_own_takes_them_out(self):
        """The kept copy of the own look put back: the sliders go with the rest, the file is the original."""
        b = CL.save()
        own = L.read(b)['characters']['lucia']['own']
        out, _ = CL.go(b, shape=pick(Chest_volume=1.0))
        out, _ = CL.go(out, preset='andrea', shape=pick(Weight_belly=0.5))
        back, log = CL.go(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(log[0]['sliders'], 0)                               # a restore's 5th field is not a pick

    def test_with_a_look(self):
        b = CL.save()
        p = pick(Weight_thigh=1.0)
        out, log = CL.go(b, preset='andrea', shape=p)
        self.assertEqual(log[0]['look'], 'andrea')
        self.assertEqual(log[0]['sliders'], 1)
        c = L.read(out)['characters']['lucia']
        self.assertEqual(c['now'], 'andrea')
        self.assertEqual(c['shape'].get(BY['Weight: thigh']['id']), p[BY['Weight: thigh']['id']])
        self.assertEqual(CL.go(out, preset='andrea', shape=p), (out, []))

    def test_one_kit_per_control(self):
        """A body-shape kit the sliders don't offer, on a picked control's layer, goes: one kit per control."""
        ids = {s['id']: s for s in L.SLIDERS}
        stray, layer = next((k, v) for k, v in L.SHAPE_LAYER.items() if v in ids and k not in L.SLIDER_KITS)
        s = ids[layer]
        kits = [(k, L.BASE) for k in L.OWN_LOOK['lucia']['face'] + L.OWN_LOOK['lucia']['body']] + [(stray, L.BASE)]
        new = L.body_shape('lucia', kits, {layer: s['opts'][1][1]})
        self.assertNotIn(stray, [k for k, _ in new])
        self.assertEqual([k for k, _ in new if L.SHAPE_LAYER.get(k) == layer], [s['opts'][1][1]])

    def test_through_savedit(self):
        b = CL.save()
        own = L.read(b)['characters']['jason']['own']
        p = pick(Weight_neck=0.3, Muscle_upper__arm=1.0)
        out, log = savedit.apply(b, {'charLooks': {'experimental': True, 'jason': {'shape': p}}})
        self.assertTrue(any(x.get('what') == 'charlooks' and x.get('look') == 'sliders' for x in log))
        back, _ = savedit.apply(out, {'charLooks': {'experimental': True, 'jason': {'shape': out_of(p), 'size': own['size']}}})
        self.assertEqual(back, b)

    def test_real_saves(self):
        """Game-written saves (when on this machine): in and out, byte for byte, for both characters."""
        seen = 0
        p = pick(Chest_volume=0.7, Weight_belly=-1.0, Muscle_calf=0.4, Butt_shape=0.9)
        for path in CL.REAL:
            if not os.path.exists(path):
                continue
            with open(path, 'rb') as fh:
                b = fh.read()
            for who in L.WHO:
                c = L.read(b)['characters'][who]
                if c['problem'] or c['shape']:
                    continue
                out, _ = CL.go(b, who, shape=p)
                others_same(self, b, out)
                self.assertEqual(L.read(out)['characters'][who]['shape'], p)
                back, _ = CL.go(out, who, shape=out_of(p), size=len(b))
                self.assertEqual(back, b, (path, who))
                seen += 1
        if not seen:
            self.skipTest('no game-written saves on this machine')


class Refused(unittest.TestCase):
    def test_bad_requests(self):
        b = CL.save()
        good = pick(Chest_volume=1.0)
        layer = next(iter(good))
        bad = [
            {'shape': {}}, {'shape': None}, {'shape': []}, {'shape': 'SGBODY1-' + good[layer]},
            {'shape': {'zzzzzzzz': ''}}, {'shape': {layer: kit('Weight: butt', 1.0)}}, {'shape': {layer: 5}},
            {'shape': {layer: None}}, {'shape': {layer: good[layer].upper()}}, {'shape': {layer.upper(): good[layer]}},
            {'shape': {**{s['id']: '' for s in L.SLIDERS}, 'deadbeef': ''}},
            {'shape': good, 'parts': ['body']}, {'shape': good, 'size': True}, {'shape': good, 'size': -1},
            {'shape': good, 'size': 0}, {'shape': good, 'size': 1 << 31}, {'shape': good, 'size': '31392'},
            {'shape': good, 'size': 1.5}, {'preset': 'andrea', 'size': 100}, {'size': 100},
            {'shape': good, 'restore': {'records': {'3db5f65a': [['00000001', L.BASE]]}}}, {'shape': good, 'extra': 1}, {},
        ]
        for c in bad:
            with self.assertRaises(fl.FeatureError, msg=c):
                L.apply(b, {'experimental': True, 'lucia': c})
        with self.assertRaises(fl.FeatureError) as e:
            L.apply(b, {'lucia': {'shape': good}})                             # the Experimental gate
        self.assertEqual(e.exception.args[0], 'experimental_off')
        with self.assertRaises(fl.FeatureError):
            savedit.apply(b, {'charLooks': {'lucia': {'shape': good}}})
        every = {s['id']: s['opts'][-1][1] for s in L.SLIDERS}              # all 35 at once is a pick
        self.assertEqual(L._choice('lucia', {'shape': every})[4], every)


CODE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = {sliders: JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).sliders};
const grab = (start, end) => js.slice(js.indexOf(start), js.indexOf(end, js.indexOf(start)));
const src = grab('  const clHex = ', '\n', 0) + '\n' + grab('  const clAmt = ', '  function clSliders(');
const ctx = {JSON, Object, Array, Map, String, Number, Math};
vm.runInNewContext(src + '\nthis.api = {clShapeRead, clShapeCode, CL_CODE_MAX};', ctx);
const A = ctx.api, cases = JSON.parse(fs.readFileSync(process.argv[3], 'utf8')), out = [];
for (const c of cases) { try { out.push(A.clShapeRead(R, c)); } catch (e) { out.push('THREW ' + e.message); } }
out.push(A.clShapeRead(R, undefined), A.clShapeRead(R, null), A.clShapeRead(R, 12345), A.clShapeRead(R, {}), A.clShapeRead({}, 'SGBODY1-00000000'), A.clShapeRead(null, 'x'));
const every = Object.fromEntries(R.sliders.map(x => [x.id, x.opts[x.opts.length - 1][1]]));
const code = A.clShapeCode(R, every);
console.log(JSON.stringify({out, code, back: A.clShapeRead(R, code), max: A.CL_CODE_MAX, empty: A.clShapeCode(R, {})}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Code(unittest.TestCase):
    def test_reader(self):
        cv, wb = kit('Chest: volume', 1.0), kit('Weight: butt', -0.5)
        other = kit('Chest: volume', 0.5)
        cases = [
            'SGBODY1-%s.%s' % (cv, wb),                                      # 0 good
            '  sgbody1-%s.%s \n' % (cv.upper(), wb),                          # 1 good: case and spaces
            'SGBODY1-%s.%s' % (cv, other),                                   # 2 the same control twice
            'SGBODY1-%s.12345678' % cv,                                      # 3 a kit no slider offers
            'SGBODY1-', 'SGBODY1', 'SGBODY2-%s' % cv, 'SGBODY1-%s.' % cv, 'SGBODY1-%s..%s' % (cv, wb),
            'SGBODY1-%s,%s' % (cv, wb), 'SGBODY1-%s' % cv[:7], 'SGBODY1-%sz' % cv, 'x' * 100000,
            'SGBODY1-' + '.'.join([cv] * 40), 'SGBODY1-' + '.'.join([cv] * 2000), '', '<script>', 'SGBODY1-__proto__',
            'SGBODY1-%s' % L.SLIDERS[0]['id'],                               # a layer id is not a kit
        ]
        with tempfile.TemporaryDirectory() as d:
            f, g = os.path.join(d, 'sl.json'), os.path.join(d, 'cases.json')
            with open(f, 'w') as fh:
                json.dump({'sliders': L.SLIDERS}, fh)
            with open(g, 'w') as fh:
                json.dump(cases, fh)
            proc = nodescript.run(['node', '-e', CODE_JS, str(ROOT / 'ui' / 'app.js'), f, g], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        want = {BY['Chest: volume']['id']: cv, BY['Weight: butt']['id']: wb}
        self.assertEqual(r['out'][0], want)
        self.assertEqual(r['out'][1], want)
        self.assertFalse([x for x in r['out'] if isinstance(x, str) and x.startswith('THREW')])
        self.assertTrue(all(x is None for x in r['out'][2:]), r['out'][2:])
        self.assertEqual(r['back'], {s['id']: s['opts'][-1][1] for s in L.SLIDERS})     # every slider: a code, and back
        self.assertLessEqual(len(r['code']), r['max'])
        self.assertEqual(r['empty'], '')
        self.assertIn('maxlength="${CL_CODE_MAX}"', APP)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), js.indexOf('  // ---- salon safety'));
const store = {}, calls = [];
const box = {value: ''};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: false}, slot: 'f', tab: 'npcswap'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`,
  wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`, ERR: {}, D: {}, draftOf: f => ctx.D,
  mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f', applied: null}), toast: m => { ctx.last = m; },
  wdRender() { calls.push('wdRender'); }, renderPending() {}, renderCounts() {}, $: q => (/cl-sl-code/.test(q) ? box : null), $$: () => [], CSS: {escape: s => s},
  localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }}, loading: t => `<loading ${t}>`,
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), findGo: g => calls.push('findGo:' + JSON.stringify(g)),
  api: async u => { throw new Error('no request in this test'); }, setTimeout: f => calls.push('timer'),
  document: {addEventListener() {}, activeElement: null, body: {}}, main: {querySelector: () => null}, mmJoaat: t => t, navigator: {},
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\nthis.api = {panelNpcSwap, panelBodySliders, wdCharLooksStage, onCharLooks, onCharLooksSlider, clReview, clSent, clEdit};', ctx);
const A = ctx.api, out = {}, s = {file: 'f', applied: null};
const SL = R.sliders, cv = SL.find(x => x.name === 'Chest: volume'), wb = SL.find(x => x.name === 'Weight: butt');
const slider = (x, i) => ({dataset: {who: 'lucia', clSlider: x.id}, value: String(i), parentElement: {querySelector: () => ({})}});
(async () => {
  ctx.S.wd.clSl = {lucia: true};
  out.offNs = A.panelNpcSwap(s);
  out.offCl = A.wdCharLooksStage(s, 'lucia');
  out.offBody = A.panelBodySliders(s);
  A.onCharLooksSlider(slider(cv, cv.opts.length - 1), true);                 // Experimental options off: nothing staged
  box.value = 'SGBODY1-' + cv.opts[0][1];
  await A.onCharLooks('cl-sl-paste', {dataset: {who: 'lucia'}});
  out.offStaged = JSON.stringify(ctx.D.charLooks || null);
  ctx.S.wd.exp = true;
  A.onCharLooksSlider(slider(cv, cv.opts.length - 1), true);
  A.onCharLooksSlider(slider(wb, 0), true);
  out.staged = ctx.D.charLooks;
  out.kept = Object.keys(JSON.parse(store['sg-charlooks-own'] || '{}'));
  out.edit = A.clEdit(ctx.D.charLooks);
  out.review = A.clReview(ctx.D.charLooks, 'f');
  out.ns = A.panelNpcSwap(s);
  out.cl = A.wdCharLooksStage(s, 'lucia');
  out.body = A.panelBodySliders(s);
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'andrea'}});   // a look picked keeps the sliders
  out.withLook = A.clEdit(ctx.D.charLooks);
  await A.onCharLooks('cl-unpick', {dataset: {who: 'lucia'}});
  out.unpicked = A.clEdit(ctx.D.charLooks);
  await A.onCharLooks('cl-sl-clear', {dataset: {who: 'lucia'}});
  out.cleared = JSON.stringify(ctx.D.charLooks || null);
  // the save holds two sliders: "Take every slider out of the save" stages '' for each, with the kept copy's size
  R.characters.lucia.shape = {[cv.id]: cv.opts[3][1], [wb.id]: wb.opts[3][1]};
  ctx.S.wd.exp = false;
  await A.onCharLooks('cl-sl-clear', {dataset: {who: 'lucia', all: 'save'}});
  out.wipeOff = JSON.stringify(ctx.D.charLooks || null);
  ctx.S.wd.exp = true;
  await A.onCharLooks('cl-sl-clear', {dataset: {who: 'lucia', all: 'save'}});
  out.wipe = A.clEdit(ctx.D.charLooks);
  box.value = 'nonsense';
  await A.onCharLooks('cl-sl-paste', {dataset: {who: 'lucia'}});
  out.badToast = ctx.last;
  out.sent = A.clSent({feature: 'charlooks', character: 'lucia', look: 'sliders', sliders: 2, label: 'Body sliders (Lucia)'});
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = CL.save()
        cls.read = L.read(b)
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(cls.read, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)
        cls.size = cls.read['characters']['lucia']['own']['size']

    def test_in_their_section_and_linked(self):
        for k in ('ns', 'cl'):                                                    # 1.62.0: the old places link there
            self.assertNotIn('class="cl-sliders"', self.r[k], k)
            self.assertIn('data-act="ns-body" data-who="lucia"', self.r[k], k)
        for k in ('body',):
            h = self.r[k]
            self.assertIn('class="cl-sliders"', h, k)
            self.assertIn('<span class="risk caution"><sign:caution>Experimental</span><tested:bodySliders></div>', h, k)
            card = h[h.index('class="cl-sliders"'):]
            self.assertNotIn('<risk:', card[:card.index('</section>')], k)          # 1.60.0: tested on PS5, no caution tag
            self.assertIn('data-cl-slider="%s"' % self.read['sliders'][0]['id'], h, k)
            self.assertIn('Copy my body code', h, k)
            self.assertNotIn('My Mods', h, k)
            self.assertNotIn('expcodes', h, k)
        ns = self.r['ns']
        self.assertLess(ns.index('Who should Lucia look like?'), ns.index('class="callout info bs-link"'))
        self.assertLess(ns.index('class="callout info bs-link"'), ns.index('id="ns-adv"'))   # Advanced stays last
        self.assertIn('2 body sliders set', ns)                                      # who is changing says so
        self.assertNotIn('Lucia’s own look goes back when you save.', ns[:ns.index('Who should Lucia look like?')])

    def test_gate(self):
        for k in ('offBody',):
            sl = self.r[k][self.r[k].index('class="cl-sliders"'):]
            self.assertIn('type="range"', sl)
            self.assertIn('disabled', sl.split('<input type="range"')[1].split('>')[0])
        self.assertEqual(self.r['offStaged'], 'null')
        self.assertEqual(self.r['wipeOff'], 'null')

    def test_staging(self):
        cv = next(x for x in self.read['sliders'] if x['name'] == 'Chest: volume')
        wb = next(x for x in self.read['sliders'] if x['name'] == 'Weight: butt')
        want = {cv['id']: cv['opts'][-1][1], wb['id']: wb['opts'][0][1]}
        self.assertEqual(self.r['edit'], {'lucia': {'shape': want}})
        self.assertEqual(self.r['kept'], ['f|lucia'])                                # the own look kept before the first
        self.assertEqual(self.r['review'], [{'label': 'Lucia: 2 body sliders', 'plain': 'Experimental, tested on PS5 by players'}])
        self.assertEqual(self.r['withLook']['lucia']['shape'], want)
        self.assertEqual(self.r['withLook']['lucia']['preset'], 'andrea')
        self.assertEqual(self.r['unpicked'], {'lucia': {'shape': want}})
        self.assertEqual(self.r['cleared'], 'null')
        self.assertEqual(self.r['wipe'], {'lucia': {'shape': {cv['id']: '', wb['id']: ''}, 'size': self.size}})
        self.assertIn('SGBODY1', self.r['badToast'])
        self.assertEqual(self.r['sent'], {'label': 'Lucia: 2 body sliders', 'value': 'Experimental, tested on PS5 by players'})

    def test_engine_takes_the_staged_wipe(self):
        """What the page stages for "Take every slider out" is a request the engine takes."""
        self.assertEqual(L._choice('lucia', self.r['wipe']['lucia'])[:3], ('shape', None, self.size))


class Strings(unittest.TestCase):
    EN = ['Body sliders', 'Body code', 'Control', 'Copy my body code', 'Show the sliders', 'Take every slider out of the save',
          'Undo all sliders', 'Use this code', 'Undo this slider', 'Take this out of the save',
          'No sliders are set, so there is no code to copy.', 'That isn’t a body code. A code starts with SGBODY1.',
          '{0} sliders set. Written when you save.', 'Lucia: {0} body sliders', 'Jason: {0} body slider', '{0} body sliders set',
          'Body code used: {0} sliders. They are written when you save.']

    def test_every_language(self):
        names = [s['name'] for s in L.SLIDERS if not s['name'].startswith('Other: ')]
        self.assertEqual(len(names), 35)
        intro = [k for k in json.loads((ROOT / 'ui' / 'i18n' / 'de.json').read_text('utf-8')) if k.startswith('The game’s own body controls for ')]
        self.assertEqual(len(intro), 2)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for k in self.EN + names + intro + ['Other', 'taken out', 'in the save', 'Experimental, tested on PS5 by players',
                                                   'Tested on a PS5 by players: the body changed in the game with no problems. Not tested on an Xbox yet. Keep a backup of your save.']:
                self.assertTrue(d.get(k), (code, k))
                self.assertEqual(k.count('{0}'), d[k].count('{0}'), (code, k))
                self.assertNotIn('—', d[k], (code, k))
                self.assertNotRegex(d[k].lower(), r'my ?mods', (code, k))
            for n in names:
                self.assertEqual(len(d[n].split(': ')), 2, (code, n))                 # the page splits it at ': '

    def test_no_fork_name_or_dash(self):
        a, z = APP.index('  // BODY SLIDERS (from'), APP.index('  // 1.57.0 (wardrobeux)')
        block = APP[a:z]
        self.assertNotIn('My Mods', block)
        self.assertNotIn('—', block)
        self.assertNotIn('—', (ROOT / 'engine' / 'charlooks.py').read_text('utf-8'))
        self.assertNotIn('My Mods', (ROOT / 'engine' / 'charlooks.py').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
