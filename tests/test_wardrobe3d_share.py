# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's Share sheet (lane G, ui/wardrobe/share.js; CONTRACT.md "share.js"): the look as an SG2 code (SG1 before 1.57.0), an
.sgoutfit.json file and a web demo link that read back to the same look; Import of a code, file or link checked before
anything is worn (another character's code refused with its reason, pieces for the other body or unknown to Save
Garage left out and listed, the engine's reading and check counting when there is one); wearing it as one undo step;
ui/outfitshare.js only extended (fromLink, toLink), its API kept; every word in all 14 languages. Runs the module in
Node with the real bus, store and builder and a stand-in catalogue and engine (no DOM)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
SHARE = (WD / 'share.js').read_text('utf-8')
CSS = (WD / 'share.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
EM = '\u2014'
NUM = re.compile(r'(?<![A-Za-z0-9.])[-+]?\$?\d(?:[\d,]*\d)?(?:\.\d+)?%?(?![A-Za-z0-9])')

# a small world: Lucia's catalogue, Jason's, and a fake engine (the check calls the other body's pieces not_compatible)
PRELUDE = r'''
import {createRequire} from 'module';
const require = createRequire(import.meta.url);
globalThis.SGOutfitShare = require(%(osh)s);
const B = await import(%(bus)s), St = await import(%(store)s), Bu = await import(%(builder)s), Sh = await import(%(share)s);
const L = ['0008a1ae', '1a2b3c4d', '2b3c4d5e'], J = ['c5d6e7f8', 'd6e7f809'];
const BASE = '44e21c90', ST2 = '9f00aa11';
function world({engine = false, catalogue = true, who = 'lucia', labels = ['cbe62f7c'], refuse = null} = {}) {
  const bus = B.create(), store = St.create({bus, session: null, initial: {who, file: engine ? 'SAVE1' : ''}});
  const items = {lucia: new Set(catalogue ? L : []), jason: new Set(catalogue ? J : [])}, loaded = {lucia: false, jason: false}, calls = [];
  const data = {
    async load(w) { loaded[w] = true; return {who: w, count: items[w].size, source: 'manifest'}; },
    ready: w => loaded[w],
    query: ({who: w}) => ({ids: [...items[w]], total: items[w].size, counts: {}}),
    item: (id, w) => (items[w].has(id) ? {id, who: w, name: 'Piece ' + id.slice(0, 4), cat: 'tops'} : null),
    categories: () => [{id: 'tops', label: 'Tops', count: 0, subs: []}],
    names: async () => ({}),
  };
  const host = {demo: !engine, file: () => (engine ? 'SAVE1' : ''),
    async api(path, body) {
      calls.push(path);
      if (refuse) return {refused: refuse};
      if (path === '/api/outfit-editor/import') return body.code ? {outfits: [SGOutfitShare.decode(body.code)]} : {outfits: SGOutfitShare.parseFile(body.file)};
      if (path === '/api/outfit-editor/check') {
        const [w] = Object.keys(body.edit), [slot] = Object.keys(body.edit[w].slots), t = body.edit[w].slots[slot];
        calls.push('label:' + t.label + ':flag:' + t.flag + ':slot:' + slot);
        return {problems: {}, pieces: {[w]: {[slot]: Object.fromEntries(t.kits.map(([g]) => [g, (w === 'lucia' ? J : L).includes(g) ? ['not_compatible'] : g === 'deadbeef' ? ['unverified_garment'] : []]))}}};
      }
      throw Object.assign(new Error('x'), {code: 'no'});
    },
    outfitEditor: async () => ({characters: [
      {key: 'lucia', labels: labels.map(hash => ({hash})), slots: [{slot: '6d89bedc', flag: 0, empty: true}, {slot: 'aaaaaaaa', flag: 2}], current: {slot: 'aaaaaaaa'},
       modelStates: {'1a2b3c4d': ST2}, guessStates: {}},
      {key: 'jason', labels: [], slots: [{slot: '563e915a', flag: 0, empty: true}], current: {slot: 'bbbbbbbb'}}]}),
    editorDraft: () => ({slots: {}})};
  const ctx = {bus, store, data, host, t: s => s, esc: s => s};
  ctx.builder = Bu.create(ctx);
  ctx.share = Sh.create(ctx);
  return {ctx, bus, store, share: ctx.share, builder: ctx.builder, calls};
}
const out = {};
'''


def run(body):
    uris = {k: json.dumps((WD / f'{k}.js').as_uri()) for k in ('bus', 'store', 'builder', 'share')}
    script = PRELUDE % {'osh': json.dumps(str(ROOT / 'ui' / 'outfitshare.js')), **uris} + body + '\nconsole.log(JSON.stringify(out));'
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60, cwd=str(ROOT))
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Export(unittest.TestCase):
    def test_code_file_link_round_trip(self):
        out = run(r'''
const w = world();
out.empty = [w.share.code(), w.share.file(), w.share.link()];
w.builder.apply({type: 'wear', id: '0008a1ae', state: ST2});
w.builder.apply({type: 'wear', id: '2b3c4d5e'});                 // no state picked yet
const c = w.share.code();
out.code = c;
out.decoded = SGOutfitShare.decode(c);
out.link = w.share.link();
out.url = w.share.url();
const f = w.share.file();
out.file = SGOutfitShare.parseFile(f);
out.back = w.share.readLink('https://savegarage.dev/demo/' + out.link);
out.notOurs = [w.share.readLink('#usage'), w.share.readLink(''), w.share.readLink('#wdx=SG1-L-AAAA')];
// a link made by 1.52.0 to 1.56.0 (an SG1 code) still opens the look
out.old = w.share.readLink('https://savegarage.dev/demo/#wdx=' + SGOutfitShare.encodeSG1('lucia', [['0008a1ae', ST2], ['2b3c4d5e', BASE]], 'cbe62f7c', 0));
out.card = await w.share.card();
out.kind = [Sh.textKind(f), Sh.textKind('x ' + out.link), Sh.textKind(c)];
''')
        self.assertEqual(out['empty'], ['', '', ''], 'nothing worn, nothing to share')
        self.assertTrue(out['code'].startswith('SG2-L-'))                     # 1.57.0: the shorter SG2 code
        self.assertEqual(out['decoded']['character'], 'lucia')
        self.assertEqual(out['decoded']['kits'], [['0008a1ae', '9f00aa11'], ['2b3c4d5e', '44e21c90']], 'a piece with no state goes as the usual way of wearing')
        self.assertEqual(out['decoded']['label'], 'cbe62f7c', 'a look with no name is the game’s "Outfit"')
        self.assertEqual(out['link'], '#wdx=' + out['code'])
        self.assertEqual(out['url'], 'https://savegarage.dev/demo/#wdx=' + out['code'], 'outside the demo the link opens the public demo')
        self.assertEqual(out['file'][0]['kits'], out['decoded']['kits'])
        self.assertEqual(out['file'][0]['pieces'], {'0008a1ae': 'Piece 0008', '2b3c4d5e': 'Piece 2b3c'})
        self.assertEqual(out['back']['outfit']['who'], 'lucia')
        self.assertEqual([p['id'] for p in out['back']['outfit']['pieces']], ['0008a1ae', '2b3c4d5e'])
        self.assertEqual(out['notOurs'], [None, None, None])
        self.assertEqual([p['id'] for p in out['old']['outfit']['pieces']], ['0008a1ae', '2b3c4d5e'])
        self.assertIsNone(out['card'], 'no DOM, no card')
        self.assertEqual(out['kind'], ['file', 'link', 'code'])

    def test_states_from_the_save(self):
        """with an engine, a piece with no state picked goes in the state the save's editor data gives it"""
        out = run(r'''
const w = world({engine: true});
w.builder.apply({type: 'wear', id: '1a2b3c4d'});
const before = SGOutfitShare.decode(w.share.code()).kits;
w.share.mount(null);                                               // reads the save's editor data
await new Promise(r => setTimeout(r, 0));
out.before = before; out.after = SGOutfitShare.decode(w.share.code()).kits;
''')
        self.assertEqual(out['before'], [['1a2b3c4d', '44e21c90']])
        self.assertEqual(out['after'], [['1a2b3c4d', '9f00aa11']])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Import(unittest.TestCase):
    def test_own_code_reads_back_and_wears_as_one_step(self):
        out = run(r'''
const w = world();
const c = SGOutfitShare.encode('lucia', [['0008a1ae', ST2], ['1a2b3c4d', BASE]], '5a23b5d0', 2);
const r = await w.share.importText('look: ' + c + ' nice');
out.r = r;
w.builder.apply({type: 'wear', id: '2b3c4d5e'});
const steps = w.store.history('lucia').undo.length;
out.worn = w.share.wear(r);
out.now = w.store.outfit('lucia').pieces.map(p => [p.id, p.state]);
out.steps = w.store.history('lucia').undo.length - steps;
w.builder.undo();
out.undone = w.store.outfit('lucia').pieces.map(p => p.id);
''')
        r = out['r']
        self.assertNotIn('error', r)
        self.assertEqual(r['source'], 'code')
        self.assertEqual(r['checked'], 'catalogue')
        self.assertEqual(r['skipped'], [])
        self.assertEqual(r['outfit']['who'], 'lucia')
        self.assertEqual(r['outfit']['label'], '5a23b5d0', 'in the demo nothing is written, the name stays')
        self.assertTrue(out['worn'])
        self.assertEqual(out['now'], [['0008a1ae', '9f00aa11'], ['1a2b3c4d', '44e21c90']])
        self.assertEqual(out['steps'], 1)
        self.assertEqual(out['undone'], ['2b3c4d5e'])

    def test_other_character_is_refused_with_the_reason(self):
        out = run(r'''
const w = world();
out.code = await w.share.importText(SGOutfitShare.encode('jason', [['c5d6e7f8', BASE]], 'cbe62f7c', 0));
const file = SGOutfitShare.buildFile([{character: 'jason', label: 'cbe62f7c', kits: [['c5d6e7f8', BASE]]}, {character: 'lucia', label: 'cbe62f7c', kits: [['0008a1ae', BASE]]}]);
out.file = await w.share.importText(file);
out.onlyJason = await w.share.importText(SGOutfitShare.buildFile([{character: 'jason', label: 'cbe62f7c', kits: [['c5d6e7f8', BASE]]}]));
out.asJason = await w.share.importText(SGOutfitShare.encode('jason', [['c5d6e7f8', BASE]], 'cbe62f7c', 0), {who: 'jason'});
out.read = w.share.readLink('#wdx=' + SGOutfitShare.encode('jason', [['c5d6e7f8', BASE]], 'cbe62f7c', 0));
''')
        self.assertEqual(out['code']['error'], 'share_other_character')
        self.assertEqual(out['code']['character'], 'jason')
        self.assertEqual(out['file']['outfit']['pieces'][0]['id'], '0008a1ae', 'a file with both picks the character being dressed')
        self.assertEqual(out['file']['source'], 'file')
        self.assertEqual(out['onlyJason']['error'], 'share_other_character')
        self.assertEqual(out['asJason']['outfit']['who'], 'jason')
        self.assertEqual(out['read']['outfit']['who'], 'jason', 'readLink answers the link’s own character')

    def test_unknown_and_other_body_pieces_are_left_out(self):
        out = run(r'''
const w = world();
const c = SGOutfitShare.encode('lucia', [['0008a1ae', BASE], ['deadbeef', BASE], ['c5d6e7f8', BASE]], 'cbe62f7c', 0);
out.r = await w.share.importText(c);
out.none = await w.share.importText(SGOutfitShare.encode('lucia', [['deadbeef', BASE], ['c5d6e7f8', BASE]], 'cbe62f7c', 0));
const bare = world({catalogue: false});
out.unchecked = await bare.share.importText(c);
''')
        r = out['r']
        self.assertEqual([p['id'] for p in r['outfit']['pieces']], ['0008a1ae'])
        self.assertEqual(r['skipped'], [{'id': 'deadbeef', 'why': 'unknown'}, {'id': 'c5d6e7f8', 'why': 'other'}])
        self.assertEqual(out['none']['error'], 'share_nothing_fits')
        self.assertEqual(len(out['none']['skipped']), 2)
        self.assertEqual(out['unchecked']['checked'], 'none', 'no catalogue: kept, and said so')
        self.assertEqual(len(out['unchecked']['outfit']['pieces']), 3)

    def test_bad_input_says_why(self):
        out = run(r'''
const w = world();
const c = SGOutfitShare.encode('lucia', [['0008a1ae', BASE]], 'cbe62f7c', 0);
const typo = c.slice(0, -2) + (c.endsWith('A') ? 'BB' : 'AA');
out.errs = [];
for (const t of ['', 'hello there', typo, 'SG3-L-AAAA', '{"format": "save-garage-outfits", "version": 1, "outfits": []}', '{nope', 'x'.repeat(5000), '#wdx=' + typo])
  out.errs.push((await w.share.importText(t)).error);
out.linkSource = (await w.share.importText('https://savegarage.dev/demo/#wdx=' + typo)).source;
''')
        self.assertEqual(out['errs'], ['share_empty', 'share_not_code', 'share_checksum', 'share_version', 'share_bad_file', 'share_bad_file',
                                       'share_too_long', 'share_checksum'])
        self.assertEqual(out['linkSource'], 'link')

    def test_engine_reads_and_checks(self):
        out = run(r'''
const w = world({engine: true});
const c = SGOutfitShare.encode('lucia', [['0008a1ae', BASE], ['deadbeef', BASE], ['c5d6e7f8', BASE]], '5a23b5d0', 2);
out.r = await w.share.importText(c);
out.calls = w.calls;
const no = world({engine: true, refuse: 'share_checksum'});
out.refused = await no.share.importText(c);
''')
        r = out['r']
        self.assertEqual(r['checked'], 'engine')
        self.assertEqual(r['skipped'], [{'id': 'c5d6e7f8', 'why': 'other'}], 'only the other body’s piece is left out')
        self.assertEqual([p['id'] for p in r['outfit']['pieces']], ['0008a1ae', 'deadbeef'], 'the rest keeps its status for the Wearing strip')
        self.assertEqual(r['noModel'], ['deadbeef'])
        self.assertEqual(r['outfit']['label'], 'cbe62f7c', 'a name this save doesn’t use becomes the game’s "Outfit"')
        self.assertEqual(r['outfit']['flag'], 0, 'the sharer’s slot flag is not this slot’s')
        self.assertEqual({n['what'] for n in r['notes']}, {'label', 'flag'})
        self.assertIn('/api/outfit-editor/import', out['calls'])
        self.assertIn('label:cbe62f7c:flag:0:slot:6d89bedc', out['calls'], 'checked in an empty listed slot, not the worn one')
        self.assertEqual(out['refused']['error'], 'share_checksum', 'the engine’s answer counts')


@unittest.skipUnless(NODE, 'Node.js is not installed')
class OutfitShareKept(unittest.TestCase):
    def test_links_and_api(self):
        out = run(r'''
const X = SGOutfitShare;
const c = X.encode('lucia', [['0008a1ae', BASE]], 'cbe62f7c', 0);
out.keys = Object.keys(X).sort();
out.from = [X.fromLink('https://savegarage.dev/demo/#wdx=' + c), X.fromLink('#wdx=' + c + '&x=1'), X.fromLink('see #wdx=' + c + ' now'),
  X.fromLink('#wdx=' + encodeURIComponent(c)), X.fromLink('#usage'), X.fromLink('#wdx='), X.fromLink(null), X.fromLink('#wdx=%E0%A4%A')];
out.to = [X.toLink('https://savegarage.dev/demo/#old', c), X.toLink('', c)];
out.prefix = X.LINK_PREFIX === Sh.LINK_PREFIX;
out.decodesLink = X.decode('https://savegarage.dev/demo/#wdx=' + c).kits;
out.code = c;
''')
        for k in ('encode', 'decode', 'clean', 'candidates', 'fit', 'parseFile', 'buildFile', 'fileName', 'crc32', 'MAX_KITS', 'MAX_CODE',
                  'MAX_FILE', 'MAX_OUTFITS', 'FILE_EXT', 'fromLink', 'toLink', 'LINK_PREFIX'):
            self.assertIn(k, out['keys'])
        c = out['code']
        self.assertEqual(out['from'], [c, c, c, c, None, None, None, None])
        self.assertEqual(out['to'], ['https://savegarage.dev/demo/#wdx=' + c, '#wdx=' + c])
        self.assertTrue(out['prefix'])
        self.assertEqual(out['decodesLink'], [['0008a1ae', '44e21c90']])


class Words(unittest.TestCase):
    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_all_languages(self):
        r = nodescript.run([NODE, '--input-type=module', '-e', 'const m = await import(%s); console.log(JSON.stringify(m.WORDS));'
                            % json.dumps((WD / 'share.js').as_uri())], capture_output=True, text=True, timeout=60)
        words = json.loads(r.stdout)
        self.assertGreater(len(words), 30)
        for code, d in LANGS.items():
            if code == 'en':
                continue
            for wd in words:
                n = iter(range(9))
                tpl = NUM.sub(lambda _m: '{%d}' % next(n), wd)
                with self.subTest(code=code, word=wd[:40]):
                    self.assertTrue(wd in d or tpl in d, 'missing translation')
                    v = d.get(wd) or d.get(tpl)
                    self.assertTrue(v)
                    self.assertNotIn(EM, v)

    def test_page_rules(self):
        self.assertNotIn(EM, SHARE)
        self.assertNotIn(EM, CSS)
        self.assertNotRegex(SHARE, r'\bfetch\s*\(', 'the engine only through host.api')
        self.assertNotRegex(SHARE, r'data-act\b')
        for line in CSS.splitlines():
            line = line.strip()
            if line.startswith(('/*', '*', '@')) or not line:
                continue
            self.assertNotRegex(line, r'(?<![-\w])(margin|padding|border)-(left|right)\b|(?<![-\w])(left|right)\s*:|text-align:\s*(left|right)', 'logical properties only')
            for sel in re.findall(r'(?m)^([^{}@/][^{]*)\{', line):
                for part in sel.split(','):
                    part = part.strip()
                    if part and not part.startswith(('from', 'to')):
                        self.assertTrue(part.startswith('.wdx'), part)


if __name__ == '__main__':
    unittest.main()
