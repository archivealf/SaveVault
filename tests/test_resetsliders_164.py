# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Reset body sliders to default (resetsliders-164, Discord svelchris999 "can i make lucia from bodybuilder back to
normal", s1lentvv, v1.ant): once the body is over-buffed players want the character's default body back.

The save keeps no copy of the body as it was before the first slider edit (the 'size'/restore copy a single apply hands
back is the page's, not written into the save), so there is no offline way to undo only Save Garage's slider edits back
to the player's original shape. Reset instead takes every body-slider control back to its base: it removes every kit on
a slider layer from the look records, the body-shape kits the sliders don't offer (non-opt kits on a slider layer) too.
The build (layer 1e047664) and the body layers the sliders don't govern stay, so the body is the base the character's
build gives with no shape control on top. This is reset-to-base; a true reset to the player's original body is not
possible offline."""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
import synth  # noqa: F401,E402  (puts engine on sys.path)
import charlooks as L          # noqa: E402
import featurelib as fl        # noqa: E402
import savedit                 # noqa: E402
import test_charlooks_157 as CL  # noqa: E402
import nodescript             # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')
BY = {s['name']: s for s in L.SLIDERS}


def kit(name, amount):
    return next(k for a, k in BY[name]['opts'] if abs(a - amount) < 1e-6)


def pick(**amounts):
    out = {}
    for n, a in amounts.items():
        name = n.replace('__', ' ').replace('_', ': ', 1)
        out[BY[name]['id']] = kit(name, a)
    return out


class Choice(unittest.TestCase):
    def test_takes_the_reset(self):
        self.assertEqual(L._choice('lucia', {'resetShape': True}), ('reset', None, None, None, None))
        self.assertEqual(L._choice('jason', {'resetShape': True}), ('reset', None, None, None, None))

    def test_refuses_bad(self):
        s = BY['Chest: volume']
        for bad in ({'resetShape': False}, {'resetShape': 1}, {'resetShape': 'yes'},
                    {'resetShape': True, 'shape': {s['id']: kit('Chest: volume', 1.0)}},
                    {'resetShape': True, 'preset': 'own'}, {'resetShape': True, 'size': 100}):
            with self.assertRaises(fl.FeatureError, msg=bad):
                L._choice('lucia', bad)


class Filter(unittest.TestCase):
    def test_removes_every_slider_layer_kit(self):
        """reset_shape takes out opt kits and the body-shape kits a slider layer holds that the sliders don't offer;
        the build and the body layers the sliders don't govern, and any other kit, stay in order."""
        # a non-opt body-shape kit on a slider layer, and a build-layer kit (layer 1e047664: the base body)
        stray, layer = next((k, v) for k, v in L.SHAPE_LAYER.items() if v in L.SLIDER_LAYERS and k not in L.SLIDER_KITS)
        build = next(k for k, v in L.SHAPE_LAYER.items() if v not in L.SLIDER_LAYERS)
        self.assertNotIn(layer, {None})
        opt = BY['Chest: volume']['opts'][-1][1]            # an opt kit of a slider
        base = [('343c3d48', L.BASE), ('1058a252', L.BASE), ('12345678', L.BASE)]   # body/face kits, and one no group holds
        kits = base[:2] + [(opt, L.BASE), (stray, L.BASE), (build, L.BASE)] + base[2:]
        new = L.reset_shape('lucia', kits)
        self.assertEqual(new, base[:2] + [(build, L.BASE)] + base[2:])   # every slider-layer kit gone, order kept
        self.assertNotIn(opt, [k for k, _ in new])
        self.assertNotIn(stray, [k for k, _ in new])
        self.assertIn(build, [k for k, _ in new])           # the build (base body) stays
        self.assertEqual(L.reset_shape('lucia', new), new)  # already default: a no-op

    def test_same_as_a_pick_of_every_slider_layer(self):
        """Reset is the removal body_shape does for a pick of {layer: ''} on every slider layer the record holds."""
        p = pick(Chest_volume=1.0, Weight_butt=-0.5, Muscle_biceps=0.6)
        kits = [('343c3d48', L.BASE)] + [(k, L.BASE) for k in p.values()] + [('1058a252', L.BASE)]
        out = {layer: '' for layer in {L.SHAPE_LAYER[k] for k, _ in kits if L.SHAPE_LAYER.get(k) in L.SLIDER_LAYERS}}
        self.assertEqual(L.reset_shape('lucia', kits), L.body_shape('lucia', kits, out))

    def test_no_slider_layer_kit_is_a_face_or_skin_kit(self):
        """reset_shape removes every kit on a slider layer by layer alone, not by role, so no kit a slider layer
        holds may be a head, eyes, skin, hands, feet, hair, brows, lashes, complexion, tattoo or decal kit of any
        character's data. If the body-shape table ever folded such a kit onto a slider layer, Reset would silently
        delete a face or skin, a save-breaker. This pins that it cannot (every slider-layer kit is a body-shape
        control: 'shape' or the game's build)."""
        import charlooksdata as C          # noqa: E402
        import charlooksnpc as NPC         # noqa: E402
        slider_kits = {k for k, v in L.SHAPE_LAYER.items() if v in L.SLIDER_LAYERS}
        self.assertTrue(slider_kits)
        npc = {k: r for r, ks in NPC.ROLES.items() for k in ks.split()}
        sources = [('NPC', npc), ('C.ROLES', C.ROLES), ('SAVE_ROLES', L.SAVE_ROLES), ('VICKI_BODY_ROLES', L.VICKI_BODY_ROLES),
                   ('OWN.lucia', C.OWN['lucia']), ('OWN.jason', C.OWN['jason'])]
        bad = []
        for k in slider_kits:
            for name, d in sources:
                r = d.get(k)
                if r is not None and r not in ('shape', 'build'):
                    bad.append((k, name, r))
        self.assertEqual(bad, [], 'a slider-layer kit is tagged as a non-body-shape role (Reset would delete it)')


class Apply(unittest.TestCase):
    def test_sliders_then_reset_is_base(self):
        """Set sliders, then Reset: every look record's body-slider layers are back to the base the save had, the save
        round-trips (it parses, no sliders are left), and resetting again changes nothing. Nothing else moves."""
        b = CL.save()
        p = pick(Chest_volume=1.0, Weight_butt=-0.5, Muscle_biceps=0.6, Hip_height=0.4)
        for who in L.WHO:
            other = 'jason' if who == 'lucia' else 'lucia'
            buffed, _ = CL.go(b, who, shape=p)
            self.assertTrue(L.read(buffed)['characters'][who]['shapeAny'])
            reset, log = CL.go(buffed, who, resetShape=True)
            # every look record is back to exactly what the save held before any slider
            for slot in (CL.LOOK, CL.LOOK2):
                self.assertEqual(CL.kits(reset, who, slot), CL.kits(b, who, slot), (who, slot))
            c = L.read(reset)['characters'][who]
            self.assertEqual(c['shape'], {})
            self.assertFalse(c['shapeAny'])
            self.assertEqual(c['now'], 'own')
            self.assertEqual(log[0]['look'], 'sliders')
            self.assertTrue(log[0]['reset'])
            self.assertEqual(log[0]['sliders'], 0)
            self.assertTrue(log[0]['experimental'])
            self.assertEqual(CL.go(reset, who, resetShape=True), (reset, []))     # already default: a no-op
            self.assertEqual(CL.kits(reset, other, CL.LOOK), CL.kits(b, other, CL.LOOK))   # the other character: never
            self.assertEqual(CL.kits(reset, who, CL.OUTFIT), CL.kits(b, who, CL.OUTFIT))   # a saved outfit: never

    def test_reset_on_default_is_a_noop(self):
        b = CL.save()
        for who in L.WHO:
            self.assertFalse(L.read(b)['characters'][who]['shapeAny'])
            self.assertEqual(CL.go(b, who, resetShape=True), (b, []))

    def test_reset_removes_a_non_opt_body_shape_kit(self):
        """A body-shape kit a slider layer holds that the sliders don't offer: shape_now (opt kits only) can't name it,
        so the save reads shape {} but shapeAny True, and Reset takes it out. This is what reset reaches that taking the
        sliders the save shows out cannot."""
        stray = next(k for k, v in L.SHAPE_LAYER.items() if v in L.SLIDER_LAYERS and k not in L.SLIDER_KITS)
        look = CL.her_look() + [(int(stray, 16), CL.BASE)]
        b = CL.save(extra={CL.LOOK: (look, 0, 0)})
        c = L.read(b)['characters']['lucia']
        self.assertEqual(c['shape'], {})                 # the sliders can't show it
        self.assertTrue(c['shapeAny'])                   # but a slider-layer kit is there
        self.assertIn(stray, [k for k, _ in CL.kits(b, 'lucia', CL.LOOK)])
        reset, log = CL.go(b, 'lucia', resetShape=True)
        self.assertNotIn(stray, [k for k, _ in CL.kits(reset, 'lucia', CL.LOOK)])
        self.assertFalse(L.read(reset)['characters']['lucia']['shapeAny'])
        self.assertTrue(log[0]['reset'])

    def test_through_savedit(self):
        b = CL.save()
        buffed, _ = savedit.apply(b, {'charLooks': {'experimental': True, 'jason': {'shape': pick(Weight_neck=0.3, Muscle_upper__arm=1.0)}}})
        self.assertNotEqual(buffed, b)
        reset, log = savedit.apply(buffed, {'charLooks': {'experimental': True, 'jason': {'resetShape': True}}})
        self.assertTrue(any(x.get('what') == 'charlooks' and x.get('look') == 'sliders' and x.get('reset') for x in log))
        self.assertEqual(L.read(reset)['characters']['jason']['shape'], {})
        self.assertEqual(CL.kits(reset, 'jason', CL.LOOK), CL.kits(b, 'jason', CL.LOOK))


class Strings(unittest.TestCase):
    def test_button_in_the_page(self):
        self.assertIn('data-act="cl-sl-reset"', APP)
        self.assertIn("esc('Reset to default')", APP)

    def test_reset_to_default_in_every_language(self):
        """The one string the control uses ('Reset to default') is already in all 15 languages (it is the Display and
        Colour vision reset too), so the reset control adds no untranslated string."""
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            self.assertTrue(d.get('Reset to default'), code)
            self.assertNotIn('—', d['Reset to default'], code)

    def test_no_dash_or_fork_name_in_the_engine_reset(self):
        src = (ROOT / 'engine' / 'charlooks.py').read_text('utf-8')
        a = src.index('def reset_shape(')
        block = src[src.rindex('\n\n\n', 0, a):src.index('\n\n\n', a)]
        self.assertIn('reset_shape', block)
        self.assertNotIn('—', block)
        self.assertNotRegex(block.lower(), r'my ?mods')


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def test_reset_stages_and_reviews(self):
        """The control stages {resetShape: true}, which clEdit keeps, bsCount counts as one, and clReview/clSent name
        as a reset. Rendered with the harness of test_bodysliders_1591."""
        b = CL.save()
        buffed, _ = CL.go(b, 'lucia', shape=pick(Chest_volume=1.0, Weight_butt=0.8))
        R = L.read(buffed)
        js = r"""
const fs = require('node:fs'), vm = require('node:vm');
const app = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = app.slice(app.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), app.indexOf('  // ---- salon safety'));
const D = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true}, slot: 'f', tab: 'body'},
  esc: v => String(v ?? ''), ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'),
  testedBadge: k => '', sign: k => '', whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'),
  draftOf: () => D, slotOf: () => ({file: 'f', applied: null}), clKeep() {}, clKept: () => null,
  wdRender() {}, renderPending() {}, renderCounts() {}, $: () => null, $$: () => [], CSS: {escape: s => s},
  toast() {}, setTimeout() {}, wdExp: () => true, main: {querySelector: () => null},
  document: {addEventListener() {}, activeElement: null, body: {}}, navigator: {},
  localStorage: {getItem: () => null, setItem() {}}, loading: t => '', mmJoaat: t => t, findGo() {}, api: async () => { throw new Error('no request'); },
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\nthis.api = {panelBodySliders, onCharLooks, clEdit, bsCount, clReview, clSent};', ctx);
const A = ctx.api, out = {}, s = {file: 'f', applied: null};
(async () => {
  out.panel = A.panelBodySliders(s);
  await A.onCharLooks('cl-sl-reset', {dataset: {who: 'lucia'}});
  out.staged = D.charLooks;
  out.edit = A.clEdit(D.charLooks);
  out.bs = A.bsCount(D);
  out.review = A.clReview(D.charLooks, 'f');
  out.sent = A.clSent({feature: 'charlooks', character: 'lucia', look: 'sliders', reset: true, sliders: 0, label: 'Body sliders reset (Lucia)'});
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""
        with tempfile.TemporaryDirectory() as dtmp:
            f = os.path.join(dtmp, 'read.json')
            with open(f, 'w') as fh:
                json.dump(R, fh)
            proc = nodescript.run(['node', '-e', js, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        self.assertIn('data-act="cl-sl-reset"', r['panel'])
        self.assertIn('Reset to default', r['panel'])
        self.assertEqual(r['staged'], {'lucia': {'resetShape': True}})
        self.assertEqual(r['edit'], {'lucia': {'resetShape': True}})
        self.assertEqual(r['bs'], 1)
        self.assertEqual(r['review'], [{'label': 'Lucia: Reset to default', 'plain': 'Experimental, tested on PS5 by players'}])
        self.assertEqual(r['sent'], {'label': 'Lucia: Reset to default', 'value': 'Experimental, tested on PS5 by players'})


if __name__ == '__main__':
    unittest.main()
