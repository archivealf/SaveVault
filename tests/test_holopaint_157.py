"""The Garage's paint finish (engine/garage.py PAINT FINISH, engine/garagepaint.py, tools/gen_garagepaint.py; 1.57.0,
EXPERIMENTAL, not tested on a PS5). Discord #feature-requests 1580658372708016258: the "holographic rainbow" finish of a
car on other cars.

Checked here: the generated table (the 40 Paint Type items of the game, three type words each, one per paint layer; the
colour shift ones are the coats with a thin film; Flip is the Chameleon Elegy's finish; what the page offers and in what
order); the shape the write rests on, read from game-written saves (a paint type row names the item whose three words the
record holds); a round trip on a copy of a real save (a finish set, read back, applied again a no-op, an unnamed one
written without a row, the car's own finish put back); the Experimental gate and the refusals (paint_unknown,
paint_layout, paint_pns, bad shapes); read()'s view for the page; the page's picker, its Find entry and the new strings
in all 14 languages."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import garagepaint as gpaint
import garagevariants as gvar
import money

J = garage.J
M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked Chavos XS, '72 Tulip, '80 Impaler, Comet S2
VIC = ('/home/helm/projects/gta-6-save/research_scratch/megasave/vic100/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/'
       'memory.dat')                     # the 100% save, game-written: 15 parked cars
CHAVOS, IMPALER, COMET = 0x958e300a, 0x6d5e8964, 0xf01edcde
HAVE, HAVE_VIC = os.path.exists(GAME), os.path.exists(VIC)
GAMEFILES = '/home/helm/sandbox/gamefiles'
GEN_ARGS = (GAMEFILES + '/out/handling_meta/meta/data/1c396010.json', GAMEFILES + '/work/itemdb/catalog_sp.json',
            GAMEFILES + '/out/text/data.rpf/data/lang/american_final.rpf', GAMEFILES + '/out/vehicles/vehicles/vehicles.json')
FLIP = 0x6bf3ff46
NAMED_SHIFT = ('Flip', 'Fine Flake Glitter Flip', 'Medium Flake Glitter Flip', 'Large Flake Glitter Flip', 'Pearlescent')
NEW_KEYS = ('Paint finish', 'Colour shift', 'Other finishes', 'As on', 'A finish the game doesn’t name')


def view(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


def words_of(b, key):
    _v, recs = view(b)
    r = next(r for r in recs if r[garage.K_REC_ID] & M32 == key)
    return list(garage.record_words(garage._record_raw(r)))


def kids_of(b, key):
    v, _ = view(b)
    r = next(r for r in v['vehicles'] if r['cols'][garage.V_KEY] & M32 == key)
    return v['kids'][r['guid']]


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


def finish(key, item):
    return {'finishes': [{'key': fl.hexid(key), 'finish': fl.hexid(item)}], 'experimental': True}


class Table(unittest.TestCase):
    def test_layers_and_items(self):
        self.assertEqual(gpaint.LAYERS, (J('paint1_type'), J('paint2_type'), J('paint3_type')))
        self.assertEqual(len(gpaint.FINISHES), 40)
        for it, f in gpaint.FINISHES.items():
            self.assertEqual(len(f['parts']), 3, hex(it))
            self.assertEqual(f['shift'], f['film'] > 0, hex(it))
            self.assertEqual(f['shop'], bool(f['name']), hex(it))
            for p in f['parts']:
                self.assertIn(p, gpaint.PART_ITEM)
        self.assertEqual({f['name'] for f in gpaint.FINISHES.values() if f['shift'] and f['shop']}, set(NAMED_SHIFT))
        self.assertEqual(sum(1 for f in gpaint.FINISHES.values() if f['shift']), 15)

    def test_flip_is_the_chameleon_elegys(self):
        cham = next(r for (mh, _p), r in gvar.STANDOUTS.items() if r['name'] == 'Chameleon Elegy')
        flip = gpaint.FINISHES[FLIP]
        self.assertEqual(flip['name'], 'Flip')
        self.assertTrue(set(flip['parts']) <= set(cham['parts']))
        self.assertEqual(flip['film'], 2.0)
        held = [gpaint.PART_ITEM[w] for w in cham['parts'] if w in gpaint.PART_ITEM]
        self.assertEqual(held, [FLIP] * 3)

    def test_offer(self):
        offer = gpaint.OFFER
        self.assertEqual(len(offer), len(set(offer)))
        self.assertEqual([gpaint.FINISHES[i]['name'] for i in offer[:5]], list(NAMED_SHIFT))
        shift = [i for i in offer if gpaint.FINISHES[i]['shift']]
        self.assertEqual(offer[:len(shift)], tuple(shift))           # the colour shift ones first
        self.assertEqual(len(shift), 14)                              # 15 less Flip's unnamed twin
        unnamed = [i for i in shift if not gpaint.FINISHES[i]['shop']]
        films = [gpaint.FINISHES[i]['film'] for i in unnamed]
        self.assertEqual(films, sorted(films))
        for i in offer:                                               # every offered finish is the one its words read as
            self.assertTrue(all(gpaint.PART_ITEM[p] == i for p in gpaint.FINISHES[i]['parts']))
        plain = [gpaint.FINISHES[i]['name'] for i in offer if not gpaint.FINISHES[i]['shift']]
        self.assertTrue(all(plain))                                   # only the shop's named plain finishes
        self.assertIn('Gloss', plain)
        self.assertIn('Chrome', plain)
        self.assertTrue(set(gpaint.SEEN) <= set(unnamed))
        self.assertIn('Purple Drank Emerus', gpaint.SEEN[0xd97f8340])

    def test_page_list(self):
        items = garage.paint_finishes()
        self.assertEqual([x['item'] for x in items], [fl.hexid(i) for i in gpaint.OFFER])
        self.assertEqual(items[0], {'item': fl.hexid(FLIP), 'name': 'Flip', 'shift': True, 'shop': True, 'film': 2.0,
                                    'flakes': True, 'seenOn': []})

    @unittest.skipUnless(os.path.exists(GEN_ARGS[0]), 'the game files are not on this machine')
    def test_generator_up_to_date(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_garagepaint.py'), *GEN_ARGS, '--check'],
                           capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


@unittest.skipUnless(HAVE and HAVE_VIC, 'the game-written test saves are not on this machine')
class GameShape(unittest.TestCase):
    def test_row_names_the_records_words(self):
        """Every paint type row of a car without a Pay 'n' Spray row names the finish its record's three words are."""
        n = 0
        for path in (GAME, VIC):
            b = open(path, 'rb').read()
            v, recs = view(b)
            by_id = {r[garage.K_REC_ID] & M32: garage._record_raw(r) for r in recs}
            by_item = {m['item']: m['name'] for m in garage.MODELS.values()}
            for r in v['vehicles']:
                name, raw = by_item.get(r['item']), by_id.get(r['cols'][garage.V_KEY] & M32)
                if not name or raw is None:
                    continue
                kids = v['kids'].get(r['guid'], ())
                if any(k['slot'] == J('slotid_vmod_%s_base_paynspray_paint' % name) for k in kids):
                    continue
                words = garage.record_words(raw)
                for k in kids:
                    if k['slot'] == J('slotid_vmod_%s_base_manufacturer_paint_type' % name):
                        self.assertTrue(set(gpaint.FINISHES[k['item']]['parts']) <= set(words), name)
                        n += 1
                self.assertEqual(sorted(gpaint.FINISHES[gpaint.PART_ITEM[w]]['parts'].index(w)
                                        for w in words if w in gpaint.PART_ITEM), [0, 1, 2], name)
        self.assertGreater(n, 10)


@unittest.skipUnless(HAVE, 'the game-written test save is not on this machine')
class Write(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = open(GAME, 'rb').read()

    def test_read_view(self):
        out = garage.read(self.b)
        self.assertEqual(out['paintFinishes']['items'], garage.paint_finishes())
        self.assertTrue(out['paintFinishes']['experimental'])
        self.assertFalse(out['paintFinishes']['tested'])
        self.assertEqual(car(self.b, COMET)['paintFinish'], {'item': 'f78ca205', 'name': 'Gloss', 'shift': False, 'edit': True, 'why': None})
        self.assertEqual(car(self.b, IMPALER)['paintFinish']['name'], 'Solid Metallic')
        self.assertEqual(car(self.b, CHAVOS)['paintFinish']['item'], 'ab65883b')       # an unnamed plain finish
        for c in out['vehicles']:
            if c['where'] != 'garage':
                self.assertFalse(c['paintFinish']['edit'])

    def test_round_trip(self):
        w0, k0 = words_of(self.b, CHAVOS), kids_of(self.b, CHAVOS)
        slot = J('slotid_vmod_chavosxs_base_manufacturer_paint_type')
        self.assertFalse([k for k in k0 if k['slot'] == slot])             # a configuration's finish: no row
        out, log = garage.apply(self.b, finish(CHAVOS, FLIP))
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['to'], log[0]['finish'], log[0]['shift'], log[0]['experimental'], log[0]['tested']),
                         ('Flip', '6bf3ff46', True, True, False))
        w1, k1 = words_of(out, CHAVOS), kids_of(out, CHAVOS)
        diff = [i for i, (a, b) in enumerate(zip(w0, w1)) if a != b]
        self.assertEqual(len(w0), len(w1))
        self.assertEqual(len(diff), 3)                                      # only the three type words, in place
        self.assertEqual([w1[i] for i in diff], list(gpaint.FINISHES[FLIP]['parts']))
        rows = [k for k in k1 if k['slot'] == slot]
        self.assertEqual([k['item'] for k in rows], [FLIP])                 # the row the shop writes for it
        self.assertEqual(len(k1), len(k0) + 1)
        self.assertEqual(car(out, CHAVOS)['paintFinish']['name'], 'Flip')
        self.assertEqual(garage.apply(out, finish(CHAVOS, FLIP)), (out, []))   # again: nothing to do
        # a colour shift the shop doesn't sell: its words alone, the Flip row out
        out2, log2 = garage.apply(out, finish(CHAVOS, 0xfb08c65a))
        self.assertEqual(log2[0]['rows'], {'added': 0, 'removed': 1})
        self.assertFalse([k for k in kids_of(out2, CHAVOS) if k['slot'] == slot])
        self.assertEqual(car(out2, CHAVOS)['paintFinish'], {'item': 'fb08c65a', 'name': None, 'shift': True, 'edit': True, 'why': None})
        # the car's own unnamed finish back: the record as it was
        out3, _ = garage.apply(out2, finish(CHAVOS, 0xab65883b))
        self.assertEqual(words_of(out3, CHAVOS), w0)
        self.assertEqual(sorted((k['item'], k['slot']) for k in kids_of(out3, CHAVOS)), sorted((k['item'], k['slot']) for k in k0))
        # a shop car's own row swapped: Gloss out, Flip in, nothing else of the car's
        o4, log4 = garage.apply(self.b, finish(COMET, FLIP))
        comet = J('slotid_vmod_%s_base_manufacturer_paint_type' % garage.MODELS[0x440851d8]['name'])
        had = [k for k in kids_of(self.b, COMET) if k['slot'] == comet]
        self.assertEqual(log4[0]['rows'], {'added': 1, 'removed': len(had)})
        self.assertEqual((log4[0]['from'], log4[0]['to']), ('Gloss', 'Flip'))
        self.assertEqual([k['item'] for k in kids_of(o4, COMET) if k['slot'] == comet], [FLIP])
        self.assertEqual(len(kids_of(o4, COMET)), len(kids_of(self.b, COMET)) - len(had) + 1)

    def test_with_mods_in_one_edit(self):
        """A finish goes with a Mod shop edit of the same car in one Save edits."""
        import garagemods as gm
        now = car(self.b, IMPALER)['mods']['slots']
        slot, part = next((sl, o) for sl, d in gm.slots(0xf55d2f7a).items() if sl in now and not now[sl]['locked']
                          for o in d['options'] if fl.hexid(o) != now[sl]['part'])
        out, log = garage.apply(self.b, {'mods': [{'key': fl.hexid(IMPALER), 'set': {slot: fl.hexid(part)}}], **finish(IMPALER, FLIP)})
        self.assertEqual([x['step'] for x in log], ['mods', 'paint'])
        after = car(out, IMPALER)
        self.assertEqual(after['paintFinish']['name'], 'Flip')
        self.assertEqual(after['mods']['slots'][slot]['part'], fl.hexid(part))

    def test_refusals(self):
        b = self.b
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'finishes': [{'key': fl.hexid(CHAVOS), 'finish': fl.hexid(FLIP)}]})
        self.assertEqual(str(e.exception), 'experimental_only')
        for bad in ({'key': fl.hexid(CHAVOS)}, {'key': fl.hexid(CHAVOS), 'finish': fl.hexid(FLIP), 'x': 1}, 'x'):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(b, {'finishes': [bad], 'experimental': True})
            self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, finish(CHAVOS, 0x12345678))
        self.assertEqual(str(e.exception), 'paint_unknown')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, finish(0x01020304, FLIP))
        self.assertEqual(str(e.exception), 'stale_item')
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'finishes': [{'key': fl.hexid(CHAVOS), 'finish': fl.hexid(FLIP)}] * 2, 'experimental': True})
        self.assertEqual(str(e.exception), 'bad_request')
        # a car not in a garage spot
        off = next(c for c in garage.read(b)['vehicles'] if c['where'] != 'garage' and c['key'])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, finish(int(off['key'], 16), FLIP))
        self.assertIn(str(e.exception), ('read_only', 'paint_pns'))   # PR #329: a personal car gets past read_only, its record has no paint

    def test_pns_and_layout_states(self):
        """A Pay 'n' Spray row, or a record without one type word per layer, leaves the finish alone."""
        v, recs = view(self.b)
        state = garage._car_mods(v, recs)
        r = next(r for r in v['vehicles'] if r['cols'][garage.V_KEY] & M32 == CHAVOS)
        st = state[r['guid']]
        self.assertIsNone(garage._finish_state(st, v, r)['why'])
        pns = {'guid': 1, 'item': 0x61c64cae, 'slot': J('slotid_vmod_chavosxs_base_paynspray_paint'), 'list': 1}
        kids = dict(v['kids'])
        kids[r['guid']] = list(v['kids'][r['guid']]) + [pns]
        v2 = dict(v, kids=kids)
        fs = garage._finish_state(st, v2, r)
        self.assertEqual(fs['why'], 'paint_pns')
        with self.assertRaises(fl.FeatureError) as e:
            garage._finish_changes(fs, st, v2, FLIP)
        self.assertEqual(str(e.exception), 'paint_pns')
        self.assertEqual(garage._finish_view(fs)['edit'], False)
        one = gpaint.FINISHES[FLIP]['parts'][0]
        for words in ([w for w in st['words'] if w not in gpaint.PART_ITEM],              # no type word
                      list(st['words']) + [one]):                                        # two in a layer
            fs = garage._finish_state(dict(st, words=words), v, r)
            self.assertEqual(fs['why'], 'paint_layout')

PICKER = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, ic = n => `<i data-ic="${n}"></i>`, riskTag = () => '<span class="risk"></span>';
const ST_NO_WRITE = 'Turn on Experimental';
let EXP = true;
const gaExpOn = () => EXP, draft = {finish: {}}, gaDraft = () => draft;
const S = {garage: {f: {paintFinishes: {items: [
  {item: '6bf3ff46', name: 'Flip', shift: true, shop: true, seenOn: []},
  {item: 'fb08c65a', name: null, shift: true, shop: false, seenOn: ['Tempesta', 'Cypher']},
  {item: 'f78ca205', name: 'Gloss', shift: false, shop: true, seenOn: []}]}}}};
eval(take('  const GE_FINISH_NOTE', '  // FORCE override (garage.py MODS FORCE'));
const car = {kind: 'car', v: {key: '00000001', paintFinish: {item: 'ab65883b', name: null, shift: false, edit: true, why: null}}};
let h = geFinishUi('f', car, false);
assert.ok(h.includes('Colour shift 1') && h.includes('title="As on Tempesta, Cypher"'));     // an unnamed one: a number, a car
assert.ok(h.includes('In your save: <b data-no-i18n>A finish the game doesn’t name</b>'));
assert.ok(h.indexOf('data-item="6bf3ff46"') < h.indexOf('data-item="fb08c65a"') && h.indexOf('data-item="fb08c65a"') < h.indexOf('data-item="f78ca205"'));
assert.ok(h.includes('holographic, chameleon'));
draft.finish['00000001'] = '6bf3ff46';
h = geFinishUi('f', car, true);                                                              // the studio's look
assert.match(h, /st-chip is-on" role="radio" aria-checked="true" data-act="ge-finish" data-item="6bf3ff46"/);
assert.match(h, /data-act="ge-finish" data-item="ab65883b">.*Reset/);                        // the car's own back
EXP = false; h = geFinishUi('f', car, false);
assert.ok(h.includes('Turn on Experimental') && h.includes('disabled'));
car.v.paintFinish = {item: 'f78ca205', edit: false, why: 'paint_pns'}; h = geFinishUi('f', car, false);
assert.ok(h.includes('Pay ’n’ Spray respray'));
assert.equal(geFinishUi('f', {kind: 'add', v: {}}, false), '');                              // a car being added: none
console.log('ok');
"""


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_picker_and_request(self):
        js = self.js
        self.assertIn('function geFinishUi(file, car, st)', js)
        self.assertEqual(js.count('${geFinishUi(s.file, car, false)}'), 1)    # the Workbench's paint tab (1.57.0: the Mod shop is the studio)
        self.assertIn('geFinishUi(s.file, car, true)', js)                     # the Car Editor Studio's Paint section
        self.assertIn("finishes.length ? {finishes, experimental: true} : {}", js)
        self.assertIn("if (a === 'ge-finish')", js)
        self.assertIn('g.finish ||= {}', js)
        for code in ('save_paint_unknown', 'save_paint_layout', 'save_paint_pns'):
            self.assertIn(code + ':', js)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_picker_in_node(self):
        r = nodescript.run(['node', '-e', PICKER, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn('ok', r.stdout)

    def test_find_entry(self):
        line = next(x for x in self.js.splitlines() if x.strip().startswith("['Paint finish',"))
        for w in ('holographic', 'rainbow', 'chameleon', 'colour', 'shift', 'flip', 'pearlescent'):
            self.assertIn(w, line)

    def test_strings_in_every_language(self):
        keys = set(NEW_KEYS)
        for m in re.finditer(r"const GE_FINISH_NOTE = '([^']+)'", self.js):
            keys.add(m.group(1))
        for m in re.finditer(r"save_paint_\w+: '([^']+)'", self.js):
            keys.add(m.group(1))
        self.assertGreaterEqual(len(keys), 9)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in keys:
                self.assertIn(k, d, (code, k[:50]))
                self.assertNotIn('\u2014', d[k], (code, k[:50]))
                self.assertNotIn('\u2014', k)


if __name__ == '__main__':
    unittest.main()
