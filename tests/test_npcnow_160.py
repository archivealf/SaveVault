"""NPC swap's and Character looks' "now" line after Save edits (1.60.0, npcnow, GitHub #337). Each character's row
said "Lucia now: her own look" from GET /api/items, which reads the save as downloaded (the edits are always applied to
the original, patch_prepare). So after a player picked Mandy and pressed Save edits it still said her own look, and
players took the write as failed. Now the engine reads the save as last written (app.written_path, slot_looks_now,
GET /api/charlooks/now), the page says that look, and while a pick is staged but not saved the row says it goes in with
Save edits. The render-cache warning ("written without the game's drawing data") comes from the written save too. How
looks are written is unchanged. On test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import synth  # noqa: F401  (puts engine on sys.path)
import app
import charlooks as L
import test_charlooks_157 as CL
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
WAIT = 'Not in the save yet: it goes in when you press Save edits.'
IN_SAVE = 'In the save:'
LOOK = ['face', 'hair', 'body']
SLOT = 'sdimg_SAVEDATASARC0001'


def mandy():
    """The synthetic save with Mandy's look written on Lucia, as Save edits writes it (charlooks.apply)."""
    out, _ = CL.go(CL.save(), 'lucia', preset='mandy', parts=LOOK)
    return out


class Engine(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix='npcnow_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sess = self.tmp / 'session'
        (self.sess / 'dec' / SLOT).mkdir(parents=True)
        (self.sess / 'dec' / SLOT / 'SARC0001').write_bytes(CL.save())      # the save as downloaded: her own look
        self.slot = {'file': SLOT, 'inner': 'SARC0001', 'dir': str(self.sess / 'dec' / SLOT), 'modified': False, 'applied': None}
        for p in (patch.dict(app.CACHE, clear=True), patch.dict(app.STATE, {'session': str(self.sess), 'localEdit': False, 'slots': [self.slot]})):
            p.start()
            self.addCleanup(p.stop)

    def mod(self, data):
        p = self.sess / 'mod' / SLOT / 'SARC0001'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def test_written_path(self):
        """The original without saved edits; a download's mod/<folder>/<inner> once saved; a file opened on this
        computer, edited/<inner>; the original again when the edited copy is gone."""
        orig = pathlib.Path(self.slot['dir']) / 'SARC0001'
        self.assertEqual(app.written_path(self.slot), (orig, False))
        p = self.mod(mandy())
        self.assertEqual(app.written_path(self.slot), (orig, False))           # not saved: the mod copy isn't the save's
        self.slot['modified'] = True
        self.assertEqual(app.written_path(self.slot), (p, True))
        with patch.dict(app.STATE, {'localEdit': True}):
            self.assertEqual(app.written_path(self.slot), (orig, False))       # no edited/ copy yet
            q = self.sess / 'edited' / 'SARC0001'
            q.parent.mkdir()
            q.write_bytes(mandy())
            self.assertEqual(app.written_path(self.slot), (q, True))
        p.unlink()
        self.assertEqual(app.written_path(self.slot), (orig, False))

    def test_looks_now_reads_the_written_save(self):
        """Before Save edits: her own look, from the download. After: Mandy, from the edited copy, while GET /api/items'
        read (the download) still says her own look, as the edits need it. A second Save edits is read again."""
        self.assertEqual(app.slot_looks_now(self.slot), {'written': False, 'characters': {
            'lucia': {'now': 'own', 'cacheMissing': False, 'problem': None, 'shape': {}, 'shapeAny': False},
            'jason': {'now': 'own', 'cacheMissing': False, 'problem': None, 'shape': {}, 'shapeAny': False}}})
        self.mod(mandy())
        self.slot.update(modified=True, applied={'charLooks': {'lucia': {'preset': 'mandy', 'parts': LOOK}}})
        got = app.slot_looks_now(self.slot)
        self.assertTrue(got['written'])
        luc = got['characters']['lucia']
        self.assertEqual({k: luc[k] for k in ('now', 'cacheMissing', 'problem')}, {'now': 'mandy', 'cacheMissing': False, 'problem': None})
        self.assertTrue(luc['shapeAny'] and luc['shape'])                        # shapesync-164 (#506): Mandy writes a body shape
        self.assertEqual(got['characters']['jason']['now'], 'own')
        self.assertEqual(app.slot_items(self.slot)['charLooks']['characters']['lucia']['now'], 'own')
        out, _ = CL.go(CL.save(), 'lucia', preset='vicki', parts=LOOK)         # saved again, another look
        p = self.mod(out)
        os.utime(p, ns=(1, 1))                                                  # whatever the clock: another key
        self.assertEqual(app.slot_looks_now(self.slot)['characters']['lucia']['now'], 'vicki')

    def test_route(self):
        """GET /api/charlooks/now answers slot_looks_now for the save named, and no_slot for any other."""
        src = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        i = src.index("if path == '/api/charlooks/now':")
        self.assertIn('return self._send(200, slot_looks_now(slot))', src[i:i + 600])
        self.assertIn("return self._send(404, {'error': 'no_slot'})", src[i:i + 600])

    def test_write_unchanged(self):
        """How a look is written is not this change's: the same pick writes the same bytes the engine wrote before,
        and only reading was added (no write in slot_looks_now)."""
        self.assertEqual(mandy(), mandy())
        self.assertEqual(L.read(mandy())['characters']['lucia']['now'], 'mandy')
        src = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        body = src[src.index('def slot_looks_now'):src.index('def slot_garage')]
        for w in ('write_bytes', 'write_text', 'write_whole', 'apply('):
            self.assertNotIn(w, body)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const W = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));          // GET /api/charlooks/now of the written save
const src = js.slice(js.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), js.indexOf('  // ---- salon safety'));
const store = {}, calls = [], timers = [];
let answer = W;
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true}, slot: 'f', tab: 'npcswap'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`,
  wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`, ERR: {}, D: {}, draftOf: f => ctx.D,
  mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ctx.SLOT, toast: m => { ctx.last = m; },
  wdRender() { calls.push('wdRender'); }, renderPending() {}, renderCounts() {}, $: () => null, $$: () => [], CSS: {escape: s => s},
  localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }}, loading: t => `<loading ${t}>`,
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), findGo: g => calls.push('findGo:' + JSON.stringify(g)),
  api: async u => { calls.push('api:' + u); if (answer instanceof Error) throw answer; return JSON.parse(JSON.stringify(answer)); },
  setTimeout: f => { timers.push(f); },
  document: {addEventListener() {}, activeElement: null, body: {}}, main: {querySelector: () => null}, mmJoaat: t => t,
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\nthis.exported = {panelNpcSwap, wdCharLooksStage, CLN, MC};', ctx);   // not this.api: the page's api() stays
const A = ctx.exported, out = {};
A.MC.data.f = {characters: {lucia: {kits: []}, jason: {kits: []}}, models: [], model: 'd058819f', modelName: 'Lucia'};
const tick = async () => { while (timers.length) timers.shift()(); for (let i = 0; i < 5; i++) await new Promise(r => setImmediate(r)); };
const card = (h, who) => { const i = h.indexOf(`class="ns-who-card is-${who}`); return h.slice(i, h.indexOf('</button>', i)); };
const view = s => { ctx.SLOT = s; A.MC.ref.f = s.applied; const h = A.panelNpcSwap(s), c = A.wdCharLooksStage(s, 'lucia');
  return {lucia: card(h, 'lucia'), jason: card(h, 'jason'), skip: (h.match(/cl-skip/g) || []).length, mandyNow: /data-nsid="mandy">[\s\S]*?ns-card-now/.test(h.split('</li>').find(x => x.includes('data-nsid="mandy"')) || ''),
    cl: c.slice(c.indexOf('<div class="bb-head">'), c.indexOf('<fieldset')), clSkip: (c.match(/cl-skip/g) || []).length}; };
const pick = id => ({lucia: {preset: id, parts: ['face', 'hair', 'body']}});
(async () => {
  out.plain = view({file: 'f', applied: null});                           // nothing picked
  ctx.D = {charLooks: pick('mandy')};
  out.staged = view({file: 'f', applied: null});                          // Mandy picked, not saved
  const saved = {file: 'f', modified: true, revision: 'r1', editedAt: '2026-12-12T10:00:00Z', applied: {charLooks: pick('mandy')}};
  out.reading = view(saved);                                              // Save edits pressed: the written save is read
  await tick();
  out.saved = view(saved);
  out.callsSaved = calls.filter(c => c.startsWith('api:'));
  out.renders = calls.filter(c => c === 'wdRender').length;
  ctx.D = {charLooks: pick('vicki')};
  out.next = view(saved);                                                 // saved Mandy, Vicki picked now
  const again = {...saved, editedAt: '2026-12-12T10:05:00Z', applied: {charLooks: pick('vicki')}};
  answer = JSON.parse(JSON.stringify(W)); answer.characters.lucia = {now: 'vicki', cacheMissing: true, problem: null};
  view(again); await tick();
  out.again = view(again);                                                // saved again: read again, and its warning
  out.callsAgain = calls.filter(c => c.startsWith('api:')).length;
  answer = new Error('down');
  const third = {...again, editedAt: '2026-12-12T10:09:00Z'};
  view(third); await tick();
  out.failed = view(third);                                               // can't be read: the download's, as before
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = L.read(CL.save(), lazy=True)
        r['characters']['lucia']['cacheMissing'] = True          # the download's: never said once the save is read as written
        w = {'written': True, 'characters': {w: {'now': c['now'], 'cacheMissing': bool(c.get('cacheMissing')), 'problem': c['problem']}
                                             for w, c in L.read(mandy())['characters'].items()}}
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, 'read.json'), os.path.join(d, 'now.json')
            with open(a, 'w') as fh:
                json.dump(r, fh)
            with open(b, 'w') as fh:
                json.dump(w, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), a, b], capture_output=True, text=True, timeout=180)
        if proc.returncode:
            raise AssertionError(proc.stderr)
        cls.o = json.loads(proc.stdout)

    def test_nothing_picked(self):
        """Nothing picked, nothing saved: the download's look, no pending line, no request."""
        o = self.o['plain']
        self.assertIn('Lucia now: her own look', o['lucia'])
        self.assertIn('Jason now: his own look', o['jason'])
        self.assertNotIn(WAIT, o['lucia'] + o['cl'])
        self.assertIn('Lucia’s look now: her own.', o['cl'])

    def test_staged_not_saved(self):
        """Mandy picked, Save edits not pressed: still her own look (true: the save holds it), Picked: Mandy, and that it
        goes in with Save edits, in NPC swap's row and in Character looks."""
        o = self.o['staged']
        self.assertIn('Lucia now: her own look', o['lucia'])
        self.assertIn('<span>Picked:</span> <b data-no-i18n>Mandy</b>', o['lucia'])
        self.assertIn(f'<span class="ns-who-wait">{WAIT}</span>', o['lucia'])
        self.assertNotIn(WAIT, o['jason'])
        self.assertIn('Lucia’s look now: her own.', o['cl'])
        self.assertIn(WAIT, o['cl'])

    def test_after_save_edits(self):
        """Save edits pressed: "Reading this save…" while the written save is read (one request), then "Lucia now:
        Mandy", "In the save: Mandy", no pending line, the Look now badge on Mandy's card; Character looks the same."""
        self.assertIn('Reading this save…', self.o['reading']['lucia'])
        self.assertIn('Reading this save…', self.o['reading']['cl'])
        o = self.o['saved']
        self.assertIn('<span>Lucia now:</span> <b data-no-i18n>Mandy</b>', o['lucia'])
        self.assertNotIn('her own look', o['lucia'])
        self.assertIn(f'<span>{IN_SAVE}</span> <b data-no-i18n>Mandy</b>', o['lucia'])
        self.assertNotIn(WAIT, o['lucia'] + o['cl'])
        self.assertTrue(o['mandyNow'])
        self.assertIn('<span>Look now:</span> <b data-no-i18n>Mandy</b>', o['cl'])
        self.assertEqual(self.o['callsSaved'], ['api:/api/charlooks/now?file=f'])
        self.assertGreaterEqual(self.o['renders'], 1)

    def test_warning_follows_the_written_save(self):
        """The render-cache warning: the download's 'cacheMissing' isn't said once the written save is read (it has the
        data); the written save's is, in NPC swap and in Character looks."""
        self.assertEqual((self.o['saved']['skip'], self.o['saved']['clSkip']), (0, 0))
        self.assertEqual((self.o['again']['skip'], self.o['again']['clSkip']), (1, 1))
        self.assertIn('Written without the game’s drawing data', self.o['again']['lucia'])

    def test_new_pick_after_a_save(self):
        """Mandy saved, Vicki picked: the save holds Mandy, Vicki goes in with Save edits."""
        o = self.o['next']
        self.assertIn('<b data-no-i18n>Mandy</b>', o['lucia'].split('ns-who-pick')[0])
        self.assertIn('<span>Picked:</span> <b data-no-i18n>Vicki</b>', o['lucia'])
        self.assertIn(WAIT, o['lucia'])
        self.assertIn(WAIT, o['cl'])

    def test_saved_again_and_unreadable(self):
        """A second Save edits is read again (Vicki now); a read that fails says the download's look, as before 1.60.0."""
        self.assertEqual(self.o['callsAgain'], 2)
        self.assertIn('<span>Lucia now:</span> <b data-no-i18n>Vicki</b>', self.o['again']['lucia'])
        self.assertNotIn(WAIT, self.o['again']['lucia'])
        self.assertIn('Lucia now: her own look', self.o['failed']['lucia'])


class Page(unittest.TestCase):
    def test_source(self):
        """The now line, the badge, the warning and the new Wardrobe's 'now' read the save as written (clNowOf); what
        a put-back offers still goes by the download, as the edits do."""
        self.assertIn("api('/api/charlooks/now?file=' + encodeURIComponent(f))", APP)
        self.assertIn('const c = clNowOf(s, R, who);', APP)
        self.assertIn('nsList(s, who, list, pick, cw?.now, on)', APP)
        self.assertIn('cw?.cacheMissing && CL_SKIP[who]', APP)
        self.assertIn('c = (s && clNowOf(s, R, who)) || c0', APP)
        self.assertIn("const back = clBackHtml(s, who, c, pick, on || !!pick, 'ns');", APP)
        self.assertEqual(APP.count(f"const CL_WAIT = '{WAIT}';"), 1)

    def test_i18n(self):
        """Both new texts in all 14 languages, without an em or en dash; the label stays a label."""
        for k in (WAIT, IN_SAVE):
            self.assertNotIn('\u2014', k)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            for k in (WAIT, IN_SAVE, 'Reading this save…'):
                v = d.get(k)
                self.assertTrue(v, (code, k))
                self.assertNotEqual(v, k, (code, k))
                self.assertNotIn('\u2014', v, code)
                self.assertNotIn('\u2013', v, code)
            self.assertTrue(d[IN_SAVE].rstrip().endswith((':', '：')), code)


if __name__ == '__main__':
    unittest.main()
