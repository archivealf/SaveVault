"""The short share codes of 1.57.0 (engine/sharecode2.py, ui/sharecode2.js, tools/gen_sharecode2_data.py; the owner's
"a cleaner share code instead of it being so long but still support the old ones"): SG2-L-/SG2-J- outfit codes, SGV2-
vehicle codes, SGP3- Studio preset codes.

  * the tables are append-only: set 1 is pinned by CRC, the page's copy has the same values, the files are the
    generator's rendering of their tables, and when the data gains entries it appends them with a new set, keeping every
    old index (an old code reads the same) and writing codes with the oldest set that is as short;
  * the text: Crockford's base32 (any case, I and L as 1, O as 0, dashes and spaces anywhere) and base62, the checksum
    over the head, the bits and their number;
  * a corpus of real configurations from Save Garage's own data (every bundled, story and modded outfit and character
    look; every stock build, donor, standout recipe and game look as a car, with its rows; every recipe and look as a
    Studio preset of its Mod shop parts): each new code reads back exactly, and the report of lengths old against new
    (printed with -s) shows the new codes shorter;
  * Studio preset codes in the page (Node): SGP3 round trips, names in both modes, parts no table has, the refusals.
Synthetic and bundled data only: nothing from a real save."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import base64
import importlib.util
import json
import shutil
import statistics
import struct
import subprocess
import unittest
import zlib

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import garage as g
import garagelooks as gl
import garagemods as gm
import money
import outfitdata as od
import outfiteditor as oe
import outfitshare as osh
import sharecode2 as sc2
import sharecode2_data as D
import standoutdata as sd
import vehicleshare as vs

ROOT = pathlib.Path(__file__).resolve().parents[1]
NODE = shutil.which('node')
M32 = 0xffffffff
# set 1 as written on 10 Dec 2026: these never change (a changed table would read old codes wrongly)
SET1 = {'garments': 12072, 'states': 84, 'labels': 70, 'models': 334, 'presets': 282, 'words': 1736, 'items': 1737, 'suffixes': 7, 'rowitems': 7550, 'pslots': 58, 'parts': 9931}
SET1_CRC = {'garments': 0x70cd0d46, 'states': 0xffe9078d, 'labels': 0x54de4ba1, 'models': 0x12774e0a, 'presets': 0x957dbd50, 'words': 0x0dafdc21, 'items': 0x45ec207b, 'suffixes': 0x4bbe755f, 'rowitems': 0x5be8080b, 'pslots': 0x1e2b4431, 'parts': 0x7a4ae2d7}


def code_of(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


def node(script):
    r = subprocess.run([NODE, '-'], input=script, capture_output=True, text=True, encoding='utf-8', timeout=120, cwd=str(ROOT))
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------- the corpus (Save Garage's own data)
def outfit_corpus():
    """Every bundled and story outfit, modded look and character look as (who, kits, label, flag)."""
    import charlooksdata as cld
    import moddedlooks as ml
    out = [(o['who'], [list(k) for k in o['kits']], o['label'], o['flag']) for o in od.OUTFITS]
    out += [(who, [list(k) for k in o['kits']], o['label'], o.get('flag', 0)) for who in ('lucia', 'jason') for o in oe.STORY.get(who, ())
            if o.get('kits') and len(o['kits']) <= 60]
    hx = lambda x: x if isinstance(x, str) else '%08x' % x
    out += [(lk['who'], [list(k) for k in lk['kits']], hx(ml.GENERIC), 0) for lk in ml.LOOKS if lk.get('kits')]
    for p in cld.PRESETS:
        kits, seen = [], set()
        for k in p.get('outfit') or ():
            if k[0] not in seen:
                seen.add(k[0])
                kits.append(list(k))
        if kits:
            out.append((p['who'], kits[:60], hx(oe.GENERIC), 0))
    return out


def car_corpus():
    """Every build Save Garage has as a parked car: the stock builds, donors, standout recipes and game looks (with
    their rows), each as it is and with a name, a plate and a few parts changed (as a player's car would be)."""
    out = []
    for mh in sorted(g.MODELS):
        for kind, key, base in vs.bases(mh):
            ws = list(dict.fromkeys(base))
            if not ws:
                continue
            rows = []
            if kind == vs.BASE_BUILD:
                r = (sd.RECIPES.get((mh, key)) or gl.LOOKS.get((mh, key)))
                seen = set()
                for it, sl, eq in r['children']:
                    if sl not in seen and sl not in vs.NEVER_SLOTS:
                        seen.add(sl)
                        rows.append(['%08x' % it, '%08x' % sl, eq, 1])
            car = {'model': '%08x' % mh, 'preset': '%08x' % (key if kind == vs.BASE_BUILD else 0),
                   'name': ['00000000', '00000000'], 'plate': 'BOB  RU\x00', 'words': ['%08x' % w for w in ws], 'rows': rows}
            try:
                vs.check_car(car)
            except fl.FeatureError:
                continue
            out.append(car)
            if len(ws) > 10:
                w2 = ws[:3] + ws[5:]
                w2.insert(len(w2) // 2, 0x0f0f0f0f)
                out.append(dict(car, name=['18da80ad', 'f476ce8c'], plate='GT3  RSS', words=['%08x' % w for w in w2]))
    return out


def preset_corpus():
    """Every standout recipe and game look as a Studio preset: its Mod shop parts that aren't the stock ones, with the
    model's lists (the page's geSlots shape)."""
    out = []
    for (mh, key), r in sorted(list(sd.RECIPES.items()) + list(gl.LOOKS.items())):
        slots = gm.slots(mh)
        have = set(r['parts'])
        items = []
        for s, x in slots.items():
            pick = next((w for w in x['options'] if w in have), None)
            if pick is not None and pick not in x['stock']:
                items.append(['%08x' % money.joaat(s), '%08x' % pick])
            elif pick is None and x['stock'] and x['nullable']:
                items.append(['%08x' % money.joaat(s), ''])
        if items:
            lists = [{'slot': s, 'options': ['%08x' % w for w in x['options']]} for s, x in slots.items()]
            out.append(({'name': str(r.get('name') or 'My preset')[:40], 'model': '%08x' % mh, 'items': items[:255]}, lists))
    return out


def sgp_lengths(p, lists):
    """(SGP1, SGP2) lengths of a preset (ui/app.js layouts, base64url)."""
    name = len(p['name'].encode('utf-8')[:120])
    b64 = lambda n: 5 + (4 * n + 2) // 3
    one = 1 + 1 + name + 4 + 1 + 8 * len(p['items']) + 4
    cnt = {}
    for sl in lists:
        for o in sl['options']:
            cnt[o] = cnt.get(o, 0) + 1
    alone = sum(1 for h, w in p['items'] if w and cnt.get(w) == 1)
    stock = sum(1 for h, w in p['items'] if not w)
    pairs = len(p['items']) - alone - stock
    two = 1 + 1 + name + 4 + 1 + 4 * alone + 1 + 8 * pairs + 1 + 4 * stock + 4
    return b64(one), b64(two)


def stats(xs):
    return {'n': len(xs), 'median': statistics.median(xs), 'mean': round(statistics.mean(xs), 1), 'max': max(xs), 'min': min(xs)}


class Tables(unittest.TestCase):
    def test_set_one_is_pinned(self):
        self.assertEqual(D.VERSIONS[0], SET1)
        for t, n in SET1.items():
            self.assertEqual(len(D.TABLES[t]) >= n, True, t)
        gen = _gen()
        for t in SET1:
            v = D.TABLES[t][:SET1[t]]
            c = gen.crc(v) if t != 'suffixes' else zlib.crc32('\n'.join(v).encode()) & M32
            self.assertEqual(c, SET1_CRC[t], t)
            self.assertEqual(c, D.SET1_CRC[t], t)

    def test_every_set_only_grows(self):
        for a, b in zip(D.VERSIONS, D.VERSIONS[1:]):
            self.assertTrue(all(b[t] >= a[t] for t in a) and any(b[t] > a[t] for t in a))
        for t in D.TABLES:
            self.assertEqual(len(D.TABLES[t]), D.VERSIONS[-1][t], t)
        for t in ('garments', 'states', 'labels', 'models', 'presets', 'words', 'items', 'pslots', 'parts', 'suffixes'):
            self.assertEqual(len(set(D.TABLES[t])), len(D.TABLES[t]), t)            # each value once
            self.assertNotIn(0, D.TABLES[t])
        import vehicleshare_data as vd
        self.assertFalse(set(D.TABLES['words']) & set(vd.WORDS))                      # only what SGV1's frozen tables lack
        self.assertFalse(set(D.TABLES['items']) & set(vd.ITEMS))
        self.assertFalse(set(D.TABLES['suffixes']) & set(vd.SUFFIXES))
        self.assertLess(len(vd.WORDS) + len(D.TABLES['words']), 256 + 4096 + 32768)   # SGV1's word tiers hold them

    def test_the_page_has_the_same_values(self):
        js = (ROOT / 'ui' / 'sharecode2-data.js').read_text('utf-8')
        for t in ('garments', 'states', 'labels', 'models', 'pslots', 'parts'):
            self.assertIn("    %s: '%s'" % (t, ''.join('%08x' % v for v in D.TABLES[t])), js, t)
        self.assertIn(json.dumps([{t: v[t] for t in ('garments', 'states', 'labels', 'models', 'pslots', 'parts')} for v in D.VERSIONS]), js)

    def test_the_generator_wrote_these_files(self):
        # the two files are the generator's rendering of the tables they hold (the page's copy has the same values). Not
        # whether Save Garage's data has gained entries since: those go into a code whole until the generator is run
        # again and appends them as a new set (tools/gen_sharecode2_data.py --check says whether it would)
        gen = _gen()
        tables, versions = gen.current()
        self.assertEqual(gen.render_py(tables, versions), (ROOT / 'engine' / 'sharecode2_data.py').read_text('utf-8'))
        self.assertEqual(gen.render_js(tables, versions), (ROOT / 'ui' / 'sharecode2-data.js').read_text('utf-8'))
        merged, _ = gen.merged()
        for t in tables:
            self.assertEqual(merged[t][:len(tables[t])], list(tables[t]), t)          # a rebuild only appends

    def test_new_data_is_appended_as_a_new_set(self):
        gen = _gen()
        have, versions = gen.current()
        now = {t: list(v) for t, v in have.items()}
        now['garments'] = [0x12345678] + now['garments'][::-1]            # new data in another order, with a new garment
        now['parts'] = now['parts'][1:]                                     # and a part that went away
        old_fresh, old_current = gen.fresh, gen.current
        try:
            gen.fresh = lambda: now
            tables, vers = gen.merged()
        finally:
            gen.fresh, gen.current = old_fresh, old_current
        self.assertEqual(tables['garments'], list(have['garments']) + [0x12345678])    # old places kept, the new one last
        self.assertEqual(tables['parts'], list(have['parts']))                         # never removed
        self.assertEqual(len(vers), len(versions) + 1)
        self.assertEqual(vers[-1]['garments'], len(have['garments']) + 1)
        self.assertEqual(vers[:-1], versions)

    def test_a_grown_table_reads_old_codes_the_same(self):
        """A Save Garage with a set 2 (a garment appended) reads every set 1 code as before, writes set 1 when the new
        entry isn't used, and set 2 (shorter) when it is."""
        o = od.OUTFITS[0]
        old = osh.encode(o['who'], o['kits'], o['label'], o['flag'])
        new_g = 0x0badf00d
        self.assertNotIn(new_g, sc2.index('garments', 1))
        v2 = dict(D.VERSIONS[-1], garments=D.VERSIONS[-1]['garments'] + 1)
        saved = (D.VERSIONS, D.TABLES['garments'], sc2.SETS)
        try:
            D.VERSIONS = D.VERSIONS + (v2,)
            D.TABLES['garments'] = D.TABLES['garments'] + (new_g,)
            sc2.SETS = len(D.VERSIONS)
            sc2._IDX.clear()
            self.assertEqual(osh.decode(old)['kits'], [list(k) for k in o['kits']])
            self.assertEqual(osh.encode(o['who'], o['kits'], o['label'], o['flag']), old)        # nothing new used: set 1
            kits = [list(k) for k in o['kits']][:5] + [['%08x' % new_g, o['kits'][0][1]]]
            c = osh.encode(o['who'], kits, o['label'], o['flag'])
            self.assertEqual(osh.decode(c)['kits'], kits)
            newer = c
        finally:
            D.VERSIONS, D.TABLES['garments'], sc2.SETS = saved
            sc2._IDX.clear()
        # this Save Garage (no set 2) refuses the code that needs it as made by a newer version, not as another outfit
        if len(D.VERSIONS) == 1:
            self.assertEqual(code_of(lambda: osh.decode(newer)), 'share_version')


def _gen():
    spec = importlib.util.spec_from_file_location('gen_sharecode2_data', ROOT / 'tools' / 'gen_sharecode2_data.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Text(unittest.TestCase):
    def test_crockford(self):
        for n in (1, 4, 5, 6, 37, 200):
            v = (1 << n) - 3 if n > 2 else 1
            data = sc2.to_crockford('SG2L', v, n)
            self.assertRegex(data, r'^[0-9A-HJKMNP-TV-Z]{1,5}(-[0-9A-HJKMNP-TV-Z]{1,5})*$')
            want = sc2.from_crockford('SG2L', data)
            self.assertEqual(want[0] >> (want[1] - n), v)
            for x in (data.lower(), data.replace('-', ''), data.replace('0', 'o').replace('1', 'i'), data.replace('1', 'L')):
                self.assertEqual(sc2.from_crockford('SG2L', x), want)
            self.assertEqual(code_of(lambda: sc2.from_crockford('SG2J', data)), 'share_checksum')    # another head
            self.assertEqual(code_of(lambda: sc2.from_crockford('SG2L', data + '0')), 'share_checksum')
            self.assertEqual(code_of(lambda: sc2.from_crockford('SG2L', data + 'U')), 'share_checksum')

    def test_base62(self):
        for n in (1, 7, 64, 1000):
            v = (1 << n) // 3
            data = sc2.to_base62('SGV2', v, n)
            self.assertRegex(data, r'^[1-9A-Za-z][0-9A-Za-z]*$')
            self.assertEqual(sc2.from_base62('SGV2', data), (v, n))
            self.assertEqual(code_of(lambda: sc2.from_base62('SGP3', data)), 'share_checksum')
            self.assertEqual(code_of(lambda: sc2.from_base62('SGV2', '0' + data)), 'share_checksum')
            self.assertEqual(code_of(lambda: sc2.from_base62('SGV2', data + '0')), 'share_checksum')

    def test_nothing_a_chat_changes(self):
        for c in [osh.encode(o['who'], o['kits'], o['label'], o['flag']) for o in od.OUTFITS] + [vs.encode(c) for c in car_corpus()[:40]]:
            self.assertNotRegex(c, r'[_*~`|+/=]')


class Corpus(unittest.TestCase):
    """Real configurations from Save Garage's own data: every new code reads back exactly, and is shorter. The lengths
    old against new are printed (python3 -m pytest -s tests/test_sharecode2.py)."""
    report = {}

    @classmethod
    def tearDownClass(cls):
        if cls.report:
            print('\nshare code lengths, old -> new (characters):')
            for k, (a, b) in sorted(cls.report.items()):
                print('  %-8s n=%-4d median %s -> %s, mean %s -> %s, max %s -> %s' % (k, a['n'], a['median'], b['median'], a['mean'], b['mean'], a['max'], b['max']))

    def test_outfits(self):
        old, new = [], []
        for who, kits, label, flag in outfit_corpus():
            want = {'character': who, 'label': label, 'flag': flag, 'kits': kits}
            c = osh.encode(who, kits, label, flag)
            self.assertEqual(osh.decode(c), want)
            c1 = osh.encode_sg1(who, kits, label, flag)
            self.assertEqual(osh.decode(c1), want)                         # the SG1 code of the same outfit reads the same
            old.append(len(c1))
            new.append(len(c))
        self.assertGreater(len(new), 150)
        self.assertLess(statistics.median(new), 0.65 * statistics.median(old))
        type(self).report['outfit'] = (stats(old), stats(new))

    def test_cars(self):
        old, new = [], []
        for car in car_corpus():
            c = vs.encode(car)
            self.assertEqual(vs.decode(c), vs.check_car(car))
            c1 = vs.encode_v1(car)
            self.assertEqual(vs.decode(c1), vs.check_car(car))
            old.append(len(c1))
            new.append(len(c))
        self.assertGreater(len(new), 500)
        self.assertLess(statistics.mean(new), statistics.mean(old))
        self.assertLessEqual(max(n - o for o, n in zip(old, new)), 2)       # never more than a character or two longer
        type(self).report['vehicle'] = (stats(old), stats(new))

    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_presets(self):
        corpus = preset_corpus()
        self.assertGreater(len(corpus), 40)
        out = node('const C = require(%s);\nconst X = %s;\nconsole.log(JSON.stringify(X.map(([p, l]) => { const c = C.presetEncode(p, l); return [c, C.presetDecode(c.slice(5))]; })));'
                   % (json.dumps(str(ROOT / 'ui' / 'sharecode2.js')), json.dumps(corpus)))
        old1, old2, new = [], [], []
        for (p, lists), (c, back) in zip(corpus, out):
            self.assertRegex(c, r'^SGP3-[0-9A-HJKMNP-TV-Z-]+$')
            self.assertEqual(back['name'], p['name'])
            self.assertEqual(back['model'], p['model'])
            cnt = {}
            for sl in lists:
                for o in sl['options']:
                    cnt[o] = cnt.get(o, 0) + 1
            alone = [['', w] for h, w in p['items'] if w and cnt.get(w) == 1]
            pairs = [[h, w] for h, w in p['items'] if w and cnt.get(w) != 1]
            stock = [[h, ''] for h, w in p['items'] if not w]
            self.assertEqual(back['items'], alone + pairs + stock)                # SGP2's reading of the same parts
            a, b = sgp_lengths(p, lists)
            old1.append(a)
            old2.append(b)
            new.append(len(c))
        self.assertLess(statistics.median(new), statistics.median(old2))
        type(self).report['preset'] = (stats(old2), stats(new))
        type(self).report['preset1'] = (stats(old1), stats(new))


@unittest.skipUnless(NODE, 'Node.js is not installed')
class PresetCodes(unittest.TestCase):
    def test_round_trips_and_refusals(self):
        mh = '%08x' % sorted(g.MODELS)[0]
        part = '%08x' % D.TABLES['parts'][3]
        out = node(r'''
const C = require(%s);
const fail = f => { try { f(); return null; } catch (e) { return e.code || String(e); } };
const out = {};
const lists = [{options: ['%s', 'deadbeef']}, {options: ['deadbeef', 'cafef00d']}];
const p = {name: 'Street look 2', model: '%s', items: [['00000001', '%s'], ['00000002', 'deadbeef'], ['00000003', 'cafef00d'], ['00000004', '']]};
out.code = C.presetEncode(p, lists);
out.back = C.presetDecode(out.code.slice(5));
out.lower = C.presetDecode(out.code.slice(5).toLowerCase());
out.nodash = C.presetDecode(out.code.slice(5).replace(/-/g, ''));
out.utf = C.presetDecode(C.presetEncode({name: 'Für Lucía 🚗', model: 'f00dfeed', items: [['', '12345678']]}).slice(5));
out.long = C.presetDecode(C.presetEncode({name: 'é'.repeat(80), model: '%s', items: [['', '%s']]}).slice(5)).name;
out.empty = C.presetDecode(C.presetEncode({name: '', model: '%s', items: [['', '%s']]}).slice(5));
const d = out.code.slice(5).replace(/-/g, '');
out.typo = fail(() => C.presetDecode(d.slice(0, 7) + (d[7] === 'A' ? 'B' : 'A') + d.slice(8)));
out.cut = fail(() => C.presetDecode(d.slice(0, -1)));
out.added = fail(() => C.presetDecode(d + '0'));
out.badchar = fail(() => C.presetDecode(d.slice(0, 5) + 'U' + d.slice(6)));
out.outfitHead = fail(() => C.outfitDecode('L', d));
console.log(JSON.stringify(out));
''' % (json.dumps(str(ROOT / 'ui' / 'sharecode2.js')), part, mh, part, mh, part, mh, part))
        self.assertTrue(out['code'].startswith('SGP3-'))
        # SGP2's grouping: words in one list only go in alone (their list found again on apply), then pairs, then stock
        want = {'name': 'Street look 2', 'model': mh, 'items': [['', part], ['', 'cafef00d'], ['00000002', 'deadbeef'], ['00000004', '']]}
        self.assertEqual(out['back'], want)
        self.assertEqual(out['lower'], want)
        self.assertEqual(out['nodash'], want)
        self.assertEqual(out['utf'], {'name': 'Für Lucía 🚗', 'model': 'f00dfeed', 'items': [['', '12345678']]})
        self.assertEqual(out['long'], 'é' * 40)
        self.assertEqual(out['empty']['name'], '')
        for k in ('typo', 'cut', 'added', 'badchar', 'outfitHead'):
            self.assertEqual(out[k], 'share_checksum', k)


if __name__ == '__main__':
    unittest.main()
