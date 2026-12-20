# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.56.0 (skattygb, Discord, 1.55.0): in the Windows app the Wardrobe's pictures and 3D list didn't load ("The 3D view
isn't available here. The list shows what is worn.") while a browser on the same PC showed them.

The page reads https://savegarage.dev/assets3d/manifest.json itself, in the app's window (WebView2) as in a browser.
That file is about 3 MB over the wire (23 MB of JSON), and 1.55.0 gave the whole download 15 s (AbortSignal.timeout),
tried once and said nothing about why: a slow line cut it off in the app, whose web view starts with an empty cache,
while a browser that had it cached only checked it was the same. Other ways the app's window fails where a browser
doesn't: the process that connects is msedgewebview2.exe (a firewall or antivirus web shield may treat it apart), it
uses the system's DNS (a browser may use its own secure DNS), and antivirus that reads secure connections or a proxy
may change the answer so the page may not read it (CORS).

Now (ui/app.js m3dGetJson, m3dFetchJson, m3dErrInfo, m3dFailNote, run here in Node with a stand-in fetch):
- a body that keeps arriving is never cut off; one that stops for `stall` ms is ('stalled'), and so is one that takes
  longer than `cap` in all ('slow');
- three tries with pauses; none again for 401/403/404/410; a 503 that clears is read on a later try;
- a last 'network' failure is told apart with a plain HEAD request (no-cors): answered -> 'cors' (reached, but the
  answer was changed on the way), not answered -> 'network';
- an answer that isn't JSON is 'json' (a block page or a Wi-Fi sign-in page);
- the note names what failed (the address, the HTTP status or kind, the tries), says why in words, adds the
  msedgewebview2.exe hint in the Windows app only, and has Try again (data-act m3d-retry), in 14 languages."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
APP = (UI / 'app.js').read_text('utf-8')
NODE = shutil.which('node')


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


CODE = cut(APP, '  const M3D_WAITS = ', "  // the Save Garage assets' manifest.json")

HARNESS = r"""
const S = {state: {}, models3d: null};
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
const T = s => s, ic = n => `<i data-ic="${n}"></i>`;
%s
const sleep = ms => new Promise(f => setTimeout(f, ms));
const MANIFEST = JSON.stringify({format: 'save-garage-web3d/1', pad: 'x'.repeat(4000)});
// a stand-in fetch: plan(url, opts, n) says what the n-th request gets: {throw: true} (no connection), {status},
// {chunks: [...], every: ms} (a body that arrives in pieces), {stopAfter: k} (no more pieces after k)
function fake(plan) {
  const calls = [];
  const fn = async (url, opts = {}) => {
    const n = calls.push({url, method: opts.method || 'GET', mode: opts.mode, credentials: opts.credentials}) - 1;
    const p = plan(url, opts, n);
    if (p.throw) throw new TypeError('Failed to fetch');
    if (opts.mode === 'no-cors') return {ok: false, status: 0, type: 'opaque'};
    const chunks = p.chunks || [MANIFEST], every = p.every || 0, enc = new TextEncoder();
    let i = 0;
    const body = new ReadableStream({
      start(c) { opts.signal?.addEventListener('abort', () => { try { c.error(new DOMException('aborted', 'AbortError')); } catch {} }); },
      async pull(c) {
        if (p.stopAfter !== undefined && i >= p.stopAfter) return new Promise(() => {});
        if (every) await sleep(every);
        if (opts.signal?.aborted) return;
        if (i < chunks.length) c.enqueue(enc.encode(chunks[i++])); else c.close();
      }});
    return {ok: (p.status || 200) < 400, status: p.status || 200, body};
  };
  fn.calls = calls;
  return fn;
}
const split = (s, n) => Array.from({length: n}, (_, k) => s.slice(Math.floor(k * s.length / n), Math.floor((k + 1) * s.length / n)));
const run = async (plan, o = {}) => {
  const f = fake(plan);
  try {
    const j = await m3dFetchJson('https://savegarage.dev/assets3d/manifest.json', {fetchFn: f, waits: [5, 5], stall: 150, cap: 4000, ...o});
    return {ok: j.format, calls: f.calls.length, methods: f.calls.map(c => c.method + (c.mode === 'no-cors' ? '/no-cors' : ''))};
  } catch (e) { return {kind: e.kind, status: e.status || 0, tries: e.tries, calls: f.calls.length, methods: f.calls.map(c => c.method + (c.mode === 'no-cors' ? '/no-cors' : '')), creds: f.calls.map(c => c.credentials)}; }
};
"""


def node(body):
    r = nodescript.run([NODE, '-e', HARNESS % CODE + '\n(async () => {\n' + body + '\n})().catch(e => { console.error(e); process.exit(1); });'],
                       capture_output=True, text=True, timeout=90)
    if r.returncode:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Fetching(unittest.TestCase):
    def test_a_slow_steady_download_is_not_cut_off(self):
        # 20 pieces 60 ms apart: 1.2 s in all, eight times the stall limit, never 150 ms without data
        out = node("console.log(JSON.stringify(await run(() => ({chunks: split(MANIFEST, 20), every: 60}))));")
        self.assertEqual(out, {'ok': 'save-garage-web3d/1', 'calls': 1, 'methods': ['GET']})

    def test_a_download_that_stops_is_stalled_and_tried_three_times(self):
        out = node("console.log(JSON.stringify(await run(() => ({chunks: split(MANIFEST, 4), stopAfter: 1}))));")
        self.assertEqual((out['kind'], out['tries'], out['methods']), ('stalled', 3, ['GET', 'GET', 'GET']))

    def test_a_download_longer_than_the_cap_is_slow(self):
        out = node("console.log(JSON.stringify(await run(() => ({chunks: split(MANIFEST, 40), every: 50}), {cap: 400, waits: []})));")
        self.assertEqual((out['kind'], out['tries']), ('slow', 1))

    def test_a_failure_that_clears_is_read_on_a_later_try(self):
        out = node("""console.log(JSON.stringify([
          await run((u, o, n) => (n < 2 ? {status: 503} : {})),
          await run((u, o, n) => (n === 0 ? {throw: true} : {})),
          await run((u, o, n) => (n === 0 ? {chunks: ['{"form'], stopAfter: 1} : {}))]));""")
        self.assertEqual([o['ok'] for o in out], ['save-garage-web3d/1'] * 3)
        self.assertEqual([o['calls'] for o in out], [3, 2, 2])

    def test_no_second_try_for_an_answer_that_will_not_change(self):
        out = node("""console.log(JSON.stringify(await Promise.all([401, 403, 404, 410, 500].map(s => run(() => ({status: s}))))));""")
        self.assertEqual([(o['kind'], o['status'], o['tries']) for o in out],
                         [('http', 401, 1), ('http', 403, 1), ('http', 404, 1), ('http', 410, 1), ('http', 500, 3)])

    def test_no_connection_is_told_apart_from_a_changed_answer(self):
        out = node("""console.log(JSON.stringify([
          await run(() => ({throw: true})),
          await run((u, o) => (o.mode === 'no-cors' ? {} : {throw: true}))]));""")
        blocked, cors = out
        self.assertEqual((blocked['kind'], blocked['tries']), ('network', 3))
        self.assertEqual(blocked['methods'], ['GET', 'GET', 'GET', 'HEAD/no-cors'])   # the check asks for no body
        self.assertEqual((cors['kind'], cors['tries']), ('cors', 3))
        self.assertEqual(set(blocked['creds']), {'omit'})                             # nothing about the player goes

    def test_an_answer_that_is_not_json(self):
        out = node("""console.log(JSON.stringify(await run(() => ({chunks: ['<html><title>Blocked by your network</title></html>']}))));""")
        self.assertEqual((out['kind'], out['tries']), ('json', 3))


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Note(unittest.TestCase):
    def notes(self):
        return node(r"""
const base = 'https://savegarage.dev/assets3d/';
const info = (e, shell) => { S.models3d = {error: m3dErrInfo(e, base)}; S.state = {shell}; return m3dFailNote(); };
console.log(JSON.stringify({
  win: info(m3dErr('network', {tries: 3}), 'windows/0.4.0'),
  browser: info(m3dErr('network', {tries: 3}), null),
  http: info(m3dErr('http', {status: 503, tries: 3}), 'windows/0.4.0'),
  cors: info(m3dErr('cors', {tries: 3}), null),
  odd: info(new Error('x'), null),
  none: (S.models3d = {manifest: {}}, m3dFailNote()),
  infoShape: m3dErrInfo(m3dErr('stalled', {tries: 2}), base)}));
""")

    def test_the_note_names_what_failed(self):
        out = self.notes()
        self.assertIn('savegarage.dev/assets3d/manifest.json · network · 3×', out['win'])
        self.assertIn('savegarage.dev/assets3d/manifest.json · HTTP 503 · 3×', out['http'])
        self.assertIn('Save Garage couldn’t connect to savegarage.dev', out['win'])
        self.assertIn('savegarage.dev answered, but something between this PC and the site changed the answer', out['cors'])
        self.assertIn('savegarage.dev answered with an error', out['http'])
        self.assertIn('didn’t load', out['odd'])
        for k in ('win', 'browser', 'http', 'cors', 'odd'):
            self.assertIn('data-act="m3d-retry"', out[k])
            self.assertIn('data-no-i18n', out[k])                     # the address and status stay as they are
        self.assertEqual(out['none'], '')
        self.assertEqual(out['infoShape'], {'kind': 'stalled', 'status': 0, 'tries': 2, 'where': 'savegarage.dev/assets3d/manifest.json', 'offline': False})

    def test_the_web_view_hint_only_in_the_windows_app(self):
        out = self.notes()
        self.assertIn('msedgewebview2.exe', out['win'])
        self.assertNotIn('msedgewebview2.exe', out['browser'])
        self.assertNotIn('msedgewebview2.exe', out['http'])           # an error answer isn't a blocked program


class Wiring(unittest.TestCase):
    def test_load_keeps_the_failure_and_the_views_show_it(self):
        load = cut(APP, '  async function m3dLoad(', '  // ---- fetching the Save Garage assets')
        self.assertIn('S.models3d.error = {...m3dErrInfo(e, base), at: Date.now()}', load)   # 1.58.0: when, for the re-ask
        man = cut(APP, '  async function m3dManifest(base)', '  // the 3D quality (ui/quality3d.js')
        self.assertIn("await m3dFetchJson(new URL('manifest.json', base).href)", man)
        self.assertNotIn('AbortSignal.timeout', man)                 # the 15 s limit for the whole download is gone
        self.assertNotIn("catch { return null; }", man)
        self.assertIn('${m3dFailNote()}</div>', APP)                   # the Outfit editor's flat stage
        self.assertEqual(APP.count("`<p class=\"note m3d-fail\">${m3dFailNote('m3d-fail-line')}</p>`"), 2)   # Story hairstyles, Help
        self.assertIn("if (a === 'm3d-retry') { b.disabled = true; m3dLoad(true); return; }", APP)
        self.assertNotIn('Set a Save Garage 3D assets address under Help', APP)   # there is no such setting
        subprocess.run([NODE, '--check', str(UI / 'app.js')], check=True) if NODE else None

    def test_every_language(self):
        why = dict(re.findall(r"^    (\w+): '([^']+)',?$", cut(APP, '  const M3D_WHY_LOAD = {', '};'), re.M))
        self.assertEqual(set(why), {'network', 'cors', 'stalled', 'slow', 'http', 'json', 'format', 'other', 'offline'})
        new = sorted(set(why.values())) + ['Try again', 'If savegarage.dev opens in your browser, allow Save Garage and msedgewebview2.exe (the Windows app’s web view) in your firewall or antivirus.']
        files = sorted((UI / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for s in new:
            self.assertNotIn('—', s)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                self.assertIn('savegarage.dev', d[s]) if 'savegarage.dev' in s else None
                self.assertIn('msedgewebview2.exe', d[s]) if 'msedgewebview2.exe' in s else None


if __name__ == '__main__':
    unittest.main()
