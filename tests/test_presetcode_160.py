# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""presetcode-160 (Discord thread 1581183661271678986, 12 Dec 2026): a player's Yosemite 1500 build, shared three ways
in the thread, and the replies "Preset code gives an error that it's not a Save Garage code, on both the modded and
official release. Share code gives me a regular Yosemite with huge offroad wheels". The three codes are fixtures here,
as posted (public in the thread).

- SGP3 (the preset code of Save Garage's own studio, 8 parts): the studio reads it, but on a car with high-quality 3D
  models the studio is the high-quality one (stHqWay), and its reader took only its own SGT codes, so the code was
  "not a Save Garage share code" there. That studio now reads SGP1, SGP2 and SGP3 as well (stPreReadHq, stPreToHq).
- SGT3 (the high-quality studio's code, the whole build: 103 options of the car and 12 parts of 9 other cars, 2 lists
  set to none): Save Garage's own studio said "not a preset code"; it now says it is that studio's code and where to
  import it (its parts need that studio's car files, so it is not read there).
- SGV2 (the vehicle code): the whole record, 179 part words and 47 rows; an import writes every one of them as shared.
- A code a chat wrapped reads as the code: line breaks, zero-width characters, typographic dashes, curly quotes and
  backticks (both preset readers, vehicleshare.clean).
- A preset applied says how many parts it left out and why (not in this car's lists, or a list the car can't leave
  empty), in both studios; the high-quality studio said nothing before."""
import json
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))
import featurelib as fl  # noqa: E402
import garage as g  # noqa: E402
import vehicleshare as vs  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
YOSEMITE = '8ef5e388'

# the codes as posted in the thread
SGV2 = ('SGV2-2buRU0Wja061V0lX7BGBNFG1O2nKXakRuLdCA098Csgr4F2TnjifnuI0UhVLGhLhcIobXIion2u8TG65qyz26rzGuSmA1gL'
        '7MG65hrMTPy6WVsBdKcPt5293RJvrIT75KemIbBWtBeGuB7hMOZVzbYvZFEO3wj2hHDKg1x3O3FtVoMEvmwvZda2jXpPhX01Rn2M'
        'IqwvTbmPv0Yy7EMB5rheN0lcyaL4bzgpxs8mFNoSFR3PE7ZKcmsa906ZK8CsIVMAgHxaFjFkhCZWKWXdLc5dMa9SjA6EbF0cHE5D'
        'ajGXQGDoRWNKL2Y6pfovACV9VhHnOb0QWFBph0sVDOz6J0E5DmgGHqiKONlXiyTFRGxGaWILvzkVxpoz43VBAyOCCwfxMfhdlPpo'
        's1hOgxXVEUhJrAqU9Oob7xvNGWV5MRBDUQL58wlDc1Z4U1sufQVffvmJDmYgaXoStQxTLlon5qixRdyX9OSNXjhEv6Xq2f126WoS'
        'mcy4VzoEnlAAyJForKsrHnYzgwKgab8Fd8iBOq8NmfC9TNi7UhgAu7aa5zJ0q80OCbKHP5JD8ftfhp2bH56w3ZxNXiDn9EV7sHyi'
        'jOZ1KSP1CRkTvgI5Rz8Kpghc9WNwq18pnZSSxSrmlnHHi6uCNM9vjuq9I55x0zFlZMCQUuFXWM6p1vmNfGJVO5eK')
SGP3 = 'SGP3-SP4JX-CG2MX-J084G-N65A1-022G0-PG2M0-0W0Q4-82GNJ-409XF'
SGT3 = ('SGT3.AwlNeSBwcmVzZXSO9eOICo7144gAZyDU3Qrf_EFAsM6IPPpi41-0aoKi9m4IcMymYZU6Xn8M3OxcYN5VNEExm_4Z_N-qnM9'
        'f2vwWy7cZp-rkssWaA6uUtLS8gns5V_ClsR5vGq5ufns6Jch8qzTq0kvwZyWEAGcNFAo3VKVluA50Z1N5bmgFpMOXQS9f0W5I5_v'
        'iep40BYJNrMgIZZ3-MFPgd-CdoY4VbS6SGqtKoDuLTmSB0tv6EwuvZwufjQGiN4ZhXdBXYw9Np0yNv-fgCqKVSKpRNyyi8v6B7Zk'
        '2jJN1CmWgnFCoaxcgZw5zq2XCAftOgOOjeWOy0DM8rCAXr_Ad12ptD07JZC_dWfwChDb7cAgXnx80KMctpDVyFusHO1wk1BV58s2'
        'OPvoRg9IDsNvX0PFm3nRnCGLngOVBNgYWZy3D-iJUdXXe6OcY220J6LTBiNF7pVXozQaOvHcBctDukdascfcgvw7D-G8uf1d3phF'
        'oJSJkKmjK3i-agV8xIAjHlilXXjWiVYCLAXfuDO8QzQivRsIQYWJHQ7rs8emCj88r8Nl1jwFGLS471jxO0vMLbNekAATqIMX8WHs'
        'g9HVGMOY19qoM_a6_JwAB-loQiUQIUdgAATIwN0dvlGJ5AAEiNgjQwekI0gABXevDz_Ol8gAAATW2qHcljJNkAAF3JhZez_mG6wA'
        'BaOJLH8yKMFwAAYRiB1kAAl6RVUmAXY8Q')


def wrapped(code, width=40):
    """The code as a chat may hand it on: broken over lines, a zero-width space and a soft hyphen in it, the first dash
    typographic, in curly quotes."""
    lines = [code[i:i + width] for i in range(0, len(code), width)]
    t = '\n'.join(lines)
    t = t[:7] + '\u200b' + t[7:20] + '\u00ad' + t[20:]
    return '\u201c' + t.replace('-', '\u2013', 1) + '\u201d'


class VehicleCode(unittest.TestCase):
    def test_the_whole_record(self):
        car = vs.decode(SGV2)
        self.assertEqual(car['model'], YOSEMITE)
        self.assertEqual((len(car['words']), len(car['rows'])), (179, 47))
        self.assertEqual(vs.catalogue_check(car)['label'], 'Yosemite 1500')
        self.assertEqual(vs.notes(car), [])

    def test_an_import_writes_every_word_and_row(self):
        car = vs.decode(SGV2)
        e = vs.prepare({'code': SGV2})
        self.assertEqual(e['build']['parts'], tuple(int(x, 16) for x in car['words']))
        rows = [(int(a, 16), int(b, 16), eq, q) for a, b, eq, q in car['rows']]
        self.assertEqual(e['rows'][:len(rows)], rows)
        self.assertEqual(e['plate'], b'BOB  RU ')

    def test_a_wrapped_code_reads(self):
        car = vs.decode(SGV2)
        for t in (wrapped(SGV2), '```\n' + SGV2 + '\n```', '`' + SGV2 + '`', '\ufeff' + SGV2 + '\u2060', SGV2.replace('-', '\u2212', 1),
                  '\u2018' + SGV2 + '\u2019', ' \u00a0' + SGV2 + '\r\n'):
            self.assertEqual(vs.decode(t), car, repr(t[:12]))

    def test_still_refused(self):
        for t, code in (('', 'share_empty'), ('\u200b\u200b', 'share_empty'), (SGP3, 'share_not_code'), (SGT3, 'share_not_code'),
                        (SGV2[:-3], 'share_checksum')):
            with self.assertRaises(fl.FeatureError) as cm:
                vs.decode(t)
            self.assertEqual(str(cm.exception), code, t[:12])


SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const [SGP3, SGT3] = JSON.parse(process.argv[2]);
globalThis.SGShareCode = require(require('node:path').join(require('node:path').dirname(process.argv[1]), 'sharecode2.js'));
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); assert.ok(i > 0 && j > i, a); return js.slice(i, j); };
const T = x => x, nf = new Intl.NumberFormat('en');
const joaat = t => { let h = 0; for (const ch of String(t).toLowerCase()) { h = (h + ch.charCodeAt(0)) >>> 0; h = (h + (h << 10)) >>> 0; h = (h ^ (h >>> 6)) >>> 0; }
  h = (h + (h << 3)) >>> 0; h = (h ^ (h >>> 11)) >>> 0; h = (h + (h << 15)) >>> 0; return h.toString(16).padStart(8, '0'); };
const wrapped = (code, width = 40) => {
  let t = code.match(new RegExp(`.{1,${width}}`, 'g')).join('\n');
  t = t.slice(0, 7) + '\u200b' + t.slice(7, 20) + '\u00ad' + t.slice(20);
  return '\u201c' + t.replace('-', '\u2013') + '\u201d';
};
// Save Garage's studio: the presets and their codes (stPreRead, stPreApply, stPreLeft); the Mod shop is stubbed
let SLOTS = [], selects = [];
const geSlots = () => SLOTS, geSelect = el => selects.push([el.dataset.geSlot, el.value]);
// the high-quality studio's presets (stPreApplyHq, its codes, stPreReadHq); its car model is stubbed
const MMHQ = {data: {}, fitWords: {}}, mmHqCar = () => null, stLightKind = () => null, stFitClashHq = () => [];
const stMgKey = (from, cat, w) => 'mg:' + from + ':' + cat, mmKeep = () => {}, pmDropEmpty = () => {}, gaTidy = () => {};
const store = {}, pmStore = () => store;
let STATE = {};
const OPTS = {10: [1, 2], 11: [3, 4]}, NULLABLE = {10: false, 11: true}, optCat = new Map([[1, 10], [2, 10], [3, 11], [4, 11]]);
const stChModel = () => ({d: {optCat}, words: Object.values(STATE).filter(Boolean),
  cats: Object.keys(OPTS).map(Number).map(id => ({id, opts: OPTS[id], cur: STATE[id] ?? null, fac: null, slot: {nullable: NULLABLE[id]}}))});
const stChPutHq = (s, car, M, cat, w) => { STATE[cat] = w; return true; };

async function body() {
  // SGP3, as posted and as a chat may wrap it: the 8 parts, in both studios
  const want = [['', '05824dac'], ['', 'f0a5b11e'], ['', '17aff01d'], ['', 'e780e541'], ['', '319bfe19'], ['', '808b0177'], ['', 'b46a82a2'], ['805d8f10', '66f85e39']];
  for (const t of [SGP3, wrapped(SGP3, 9), '\u0060' + SGP3 + '\u0060', SGP3.toLowerCase(), SGP3.replace(/-/g, '\u2010')]) {
    const r = stPreRead(t);
    assert.ok(r.p, t); assert.equal(r.p.model, '8ef5e388'); assert.deepEqual(r.p.items, want);
    const h = await stPreReadHq(t);
    assert.ok(h.p, t); assert.equal(h.p.model, '8ef5e388'); assert.equal(h.p.shared, true);
    assert.deepEqual(h.p.items, want.map(([l, w]) => [l ? parseInt(l, 16) : null, parseInt(w, 16), '8ef5e388']));
  }
  // SGT3: the high-quality studio's whole build; Save Garage's studio says whose code it is
  for (const t of [SGT3, wrapped(SGT3), '\u0060\u0060\u0060' + SGT3 + '\u0060\u0060\u0060']) {
    assert.deepEqual(stPreRead(t), {err: 'hq'});
    const h = await stPreReadHq(t);
    assert.ok(h.p, t); assert.equal(h.p.model, '8ef5e388');
    assert.equal(h.p.items.length, 117);
    assert.equal(h.p.items.filter(x => x[2] === '8ef5e388' && x[1]).length, 103);
    assert.equal(new Set(h.p.items.filter(x => x[2] !== '8ef5e388').map(x => x[2])).size, 9);
    assert.deepEqual(h.p.items.filter(x => !x[1]).map(x => x[0]), [0x5e915549, 0x805d8f10]);
  }
  assert.ok(ST_PRE_ERR.hq.includes('Import 3D models') && ST_PRE_ERR.hq.includes('Use high-quality models'));
  // the high-quality studio's refusals, said by name now (it said "not a Save Garage share code" to every one)
  assert.deepEqual(await stPreReadHq(''), {err: 'empty'});
  assert.deepEqual(await stPreReadHq('SGV2-2buRU0Wja061V0lX7BGBNFG1O2nKXakRuLdCA098Csgr4F2Tnji'), {err: 'vehicle'});
  assert.deepEqual(await stPreReadHq('SG2-L-0AB12-CDE34'), {err: 'outfit'});
  assert.deepEqual(await stPreReadHq('hello there'), {err: 'notHq'});
  assert.deepEqual(await stPreReadHq('SGT9.' + SGT3.slice(5)), {err: 'version'});
  assert.deepEqual(await stPreReadHq(SGT3.slice(0, -6)), {err: 'bad'});
  assert.deepEqual(await stPreReadHq(SGP3.slice(0, -2)), {err: 'bad'});
  assert.deepEqual(await stPreReadHq('SGP9-' + SGP3.slice(5)), {err: 'version'});
  for (const k of ['empty', 'vehicle', 'outfit', 'notHq', 'version', 'bad', 'hq']) assert.equal(typeof ST_PRE_ERR[k], 'string', k);

  // Save Garage's studio: the SGP3 preset on a car whose lists have the rims and the size only; the rest named by why
  SLOTS = [{slot: 'rims', options: ['05824dac'], nullable: true}, {slot: 'wheel_rim_size', options: ['f0a5b11e'], nullable: false}];
  const p = stPreRead(SGP3).p;
  let r = stPreApply({file: 'f'}, {model: '8ef5e388'}, p);
  assert.deepEqual(selects, [['rims', '05824dac'], ['wheel_rim_size', 'f0a5b11e']]);
  assert.deepEqual(r, {n: 2, skip: 6, why: {list: 6, keep: 0}});
  assert.equal(stPreLeft(r.why), 'left out: 6 not in this car’s lists');
  r = stPreApply({file: 'f'}, {model: '8ef5e388'}, {...p, items: [[joaat('wheel_rim_size'), ''], [joaat('rims'), '']]});
  assert.deepEqual(r, {n: 1, skip: 1, why: {list: 0, keep: 1}});
  assert.equal(stPreLeft(r.why), 'left out: 1 in lists this car can’t leave empty');
  assert.equal(stPreLeft({list: 0, keep: 0}), '');

  // the high-quality studio: a part of its list put on, a part of another car merged, an unknown word of this model
  // and a none on a list that can't be empty left out, and said so
  STATE = {10: 1};
  const q = {model: 'aabbccdd', items: [[null, 2, 'aabbccdd'], [null, 99, 'aabbccdd'], [10, 0, 'aabbccdd'], [11, 0, 'aabbccdd'], [null, 98, 'deadbeef']]};
  const out = stPreApplyHq({file: 'f'}, {model: 'aabbccdd'}, q);
  assert.deepEqual(out, {n: 2, skip: 2, why: {list: 1, keep: 1}});
  assert.equal(STATE[10], 2);
  assert.deepEqual(Object.keys(store), ['mg:w00000062']);
  assert.equal(stPreLeft(out.why), 'left out: 1 not in this car’s lists, 1 in lists this car can’t leave empty');
  // the toast of the high-quality studio's Apply carries it
  assert.ok(js.includes("const {n, skip, why} = stPreApplyHq(s, car, p); say(`${p.name}: ${nf.format(n)} ${T('parts put on')}${skip ? ` · ${stPreLeft(why)}` : ''}`"));
  assert.ok(js.includes("else say(T(ST_PRE_ERR[r.err] || ST_PRE_ERR.bad), true)"));
  assert.ok(!js.includes("T('That is not a Save Garage share code')"));
  console.log('ok');
}
// the page's code, and the checks above run in its scope (body's text is evaluated there)
eval(take("  const ST_PRE_KEY = 'sg-studio-presets'", '  const ST_PRE_NOTE =') + take("  // -> {n: parts put on, skip, why: {list, keep}} as stPreApply's", "  // EXPCODES' FORK: READY-MADE PRESETS, read from")
  + '\n(' + body.toString() + ')().catch(e => { console.error(e); process.exit(1); });');
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PresetCodes(unittest.TestCase):
    def test_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI), json.dumps([SGP3, SGT3])], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], 'ok')


class Strings(unittest.TestCase):
    def test_in_all_14_languages(self):
        keys = ('That is a code of the high-quality studio. Import it on a car with high-quality 3D models: Import 3D '
                'models, at the top, then turn on Use high-quality models.',
                'That isn’t a preset code. Preset codes start with SGP or SGT.',
                'not in this car’s lists', 'in lists this car can’t leave empty')
        app = UI.read_text('utf-8')
        for k in keys:
            self.assertIn("'%s'" % k, app)
            self.assertNotIn('\u2014', k)
        for lang in ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW'):
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (lang, k[:40]))
                self.assertNotIn('\u2014', d[k])


if __name__ == '__main__':
    unittest.main()
